"""Local assembly recipes and explicitly requested, digest-checked manufacturer files."""

import hashlib
import json
import re
from pathlib import Path

from hksop_language.core import check

from hksop_library import supplier_files


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _read(path):
    check(path.is_file() and not path.is_symlink(), f"Missing or linked file {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def select(root, ids):
    """Select frozen poses and their files. No file path comes from the part ID."""
    root = Path(root)
    folder = root / "assemblies"
    index = _read(folder / "index.json")
    check(index["format"] == "HKSOP-AssemblyIndex/1", "Wrong assembly index")
    check(index["manufacturing_released"] is False, "Unsupported release")
    definitions = _read(folder / "sources.json")
    check(digest(folder / "sources.json") == index["sources_sha256"], "Source mismatch")
    entries = {}
    for key in ids or sorted(index["kits"]):
        check(
            key in index["kits"] and re.fullmatch(r"[a-zA-Z0-9_.-]+", key),
            f"Unknown assembly {key}",
        )
        item = index["kits"][key]
        path = folder / "recipes" / (key + ".json")
        doc = _read(path)
        check(digest(path) == item["sha256"], f"Recipe mismatch {key}")
        check(doc["id"] == key and doc["manufacturing_released"] is False, f"Wrong assembly {key}")
        entries[key] = doc
    sources = {}
    for doc in entries.values():
        for row in doc["occurrences"] + list(doc.get("substitutions", {}).values()):
            h = row["sha256"]
            check(re.fullmatch("[0-9a-f]{64}", h), "Invalid part digest")
            options = [v for v in definitions[row["id"]] if v["sha256"] == h]
            check(len(options) == 1, f"Unknown or ambiguous source {row['id']}")
            sources[h] = options[0]
    return entries, sources


def resolve(root, sources, cache, *, offline=False, workers=4, supplied=None):
    """The caller owns the cache. Never search other locations or substitute reference STEP."""
    root, cache = Path(root), Path(cache)
    paths, pending, errors = {}, {}, {}
    for h, info in sources.items():
        check(re.fullmatch("[0-9a-f]{64}", h) and info["sha256"] == h, "Invalid part")
        if info["kind"] == "supplied":
            candidate = Path(supplied) / (h + ".step") if supplied else None
            if (
                candidate
                and candidate.is_file()
                and not candidate.is_symlink()
                and digest(candidate) == h
            ):
                paths[h] = candidate
            else:
                errors[h] = "No verified public file. Needs the exact user-supplied original"
            continue
        if info["kind"] == "vendor":
            pending[h] = (info["url"], h)
            continue
        check(info["kind"] in ("part", "revision", "hardware", "design"), "Unknown source")
        parent = root / "assets"
        if info["kind"] in ("revision", "design"):
            parent = root / "assemblies" / "parts"
        p = parent / (h + ".step")
        if parent.is_symlink() or p.is_symlink() or not p.is_file() or digest(p) != h:
            errors[h] = "Missing or mismatched design file"
        else:
            paths[h] = p
    found, failed = supplier_files.fetch_many(pending, cache, workers=workers, offline=offline)
    return {**paths, **found}, {**errors, **failed}


def warnings(doc, sources):
    result = {}
    for item in doc["occurrences"]:
        src = sources[item["sha256"]]
        if src.get("basis") and src["basis"] not in ("reused_custom", "nominal"):
            result[item["id"]] = src.get("scope", src["basis"])
        if src.get("caveat"):
            result[item["id"]] = src["caveat"]
    for diff in doc.get("revision_changes", []):
        result[diff["id"]] = diff["reason"]
    return result


def labels(doc, missing):
    found = {}
    for part in doc["occurrences"]:
        if part["sha256"] in missing:
            continue
        for group in part["poses"]:
            for i, j in group["pairs"]:
                name = f"{j:04d}_{part['id']}_{part['instance']}_{i}"
                check(name not in found, "Repeated occurrence")
                found[name] = j
    for k in doc["cylinders"]:
        found[f"{int(k):04d}_nominal"] = int(k)
    for k, part in doc.get("substitutions", {}).items():
        if part["sha256"] not in missing:
            for i in range(part["source_solids"]):
                found[f"{int(k):04d}_review_{part['id']}_{i}"] = None
    return found


def verify(root, folder):
    """Verify references, transforms, counts and bytes. Does not recalculate CAD topology."""
    from collections import Counter

    folder = Path(folder)
    check(not folder.is_symlink(), "Linked result")
    run = _read(folder / "index.json")
    check(
        run["format"] == "HKSOP-KitBuild/1" and run["manufacturing_released"] is False,
        "Invalid kit build",
    )
    check(run["kits"], "Empty build")
    docs, sources = select(root, list(run["kits"]))
    check(run["index_sha256"] == digest(Path(root) / "assemblies" / "index.json"), "Wrong revision")
    check(set(run["unavailable"]) <= set(sources), "Unknown missing source")
    check(run["files"] + len(run["unavailable"]) == len(sources), "Unexpected source count")
    if run["all_kits"]:
        check(set(docs) == set(select(root, [])[0]), "Incomplete batch")
    check(
        {f.name for f in folder.iterdir() if f.name != ".DS_Store"} == set(docs) | {"index.json"},
        "Unexpected entries",
    )
    names = {"reproduced": "assembly.step", "review": "review.step", "partial": "partial.step"}
    revised = {}
    if "fittings_index" in run:
        from hksop_library import fittings

        revised, index = fittings.read(root, docs)
        check(index == run["fittings_index"], "Hardware revision mismatch")
    counts = Counter()
    for key, doc in docs.items():
        sub = folder / key
        check(not sub.is_symlink(), "Linked kit")
        r = _read(sub / "report.json")
        refs = labels(doc, run["unavailable"])
        unregistered = doc["unregistered_bom"]
        if revised:
            refs = fittings.names(doc, revised[key], refs)
            actual, unregistered = fittings.summary(doc, revised[key], refs)
            check(r.get("fittings") == actual, "Changed fittings")
        check(
            run["kits"][key]
            == {k: v for k, v in r.items() if k not in ("bindings", "replacements")},
            "Different summary",
        )
        check(
            r["id"] == key
            and r["source_sha256"] == doc["source_sha256"]
            and r["manufacturing_released"] is False
            and r["placement_allowed"] is False
            and r["replacements"] == doc["substitutions"]
            and r["warnings"] == warnings(doc, sources)
            and r["expected_solids"] == len(doc["targets"])
            and r["free_faces"] == doc["free_faces"]
            and r["unregistered_bom"] == unregistered,
            f"Changed assembly {key}",
        )
        status = r["status"]
        counts[status] += 1
        check(status in names or status == "missing", f"CAD build failed at {key}")
        members = {f.name for f in sub.iterdir() if f.name != ".DS_Store"}
        if status == "missing":
            check(
                members == {"report.json"} and not labels(doc, run["unavailable"]),
                "Missing available geometry",
            )
            continue
        member = names[status]
        compressed = run.get("compress_step", False)
        filename = member + ".zip" if compressed else member
        p = sub / filename
        check(
            members == {"report.json", filename} and not p.is_symlink() and r["file"] == filename,
            f"Invalid STEP entry {key}",
        )
        if compressed:
            import zipfile

            check(digest(p) == r["archive_sha256"], "Changed ZIP")
            with zipfile.ZipFile(p) as z:
                check(
                    z.namelist() == [member]
                    and z.getinfo(member).file_size == r["uncompressed_bytes"] <= 1024**3,
                    "Unexpected STEP archive",
                )
                with z.open(member) as stream:
                    actual = hashlib.file_digest(stream, "sha256").hexdigest()
        else:
            actual = digest(p)
        check(actual == r["step_sha256"], f"Changed STEP {key}")
        check(r["bindings"] == refs and len(refs) == r["readback_solids"], "Invalid bindings")
        missing = set(range(len(doc["targets"]))) - set(refs.values())
        check(
            sorted(missing - set(map(int, doc["substitutions"]))) == r["unmapped"]
            and r["matched_solids"] == len(doc["targets"]) - len(missing),
            "Wrong coverage",
        )
        if r["unavailable"] or r["unmapped"] or doc["free_faces"]:
            expected = "partial"
        elif (
            r.get("fittings", {}).get("issues")
            or r["replacements"]
            or r["warnings"]
            or r["deviations"]
            or r["invalid"]
        ):
            expected = "review"
        else:
            expected = "reproduced"
        check(expected == status, "Status disagrees with coverage")
    check(dict(counts) == run["counts"], "Incorrect totals")
    return dict(
        state="pass",
        verified=True,
        kits=len(docs),
        counts=dict(counts),
        scope="Recipe identity, occurrence bindings, coverage and STEP file integrity",
        all_geometry_reproduced=counts["reproduced"] == len(docs),
        manufacturing_released=False,
    )
