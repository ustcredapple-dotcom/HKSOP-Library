"""Versioned link between nominal hardware, item quantities and assembly solids."""

import json
import math
import re
from collections import Counter
from pathlib import Path

from hksop_language.core import check

from hksop_library.kit_files import digest

FORMAT = "HKSOP-Fittings/1"
# Existing geometry is counted once, including older nominal screw heads.
ALIASES = {
    "PIN-D2x6": "Dowel-D2x6",
    "M4x14": "Cap-M4x14",
    "M4x12": "Cap-M4x12",
    "M4x30": "Cap-M4x30",
    "precool-m6x20-clamp": "Cap-M6x20",
    "precool-m6x25-board": "Cap-M6x25",
    "v7-source-m2x10": "Cap-M2x10",
}
OPTIONS = {
    "hardware-m4x16-low-head": ("DIN7984-M4x8", 16),
    "v7-source-m4x20-thin": ("Cap-M4x20", 20),
    "hx1-motor-m2x12": ("Cap-M2x10", 12),
    "hardware-pbs-mv05-m2x12": ("Cap-M2x10", 12),
}
OLD_HEADS = {
    (1.0, 1.9, 2.0, 12.0): "v7-source-m2x10",
    (2.0, 3.5, 2.0, 22.0): "v7-source-m4x20-thin",
    (2.0, 3.5, 4.0, 12.0): "metric-m1-post-m4x8",
    (1.5, 2.75, 3.0, 8.0): "hardware-iso4762-m3x5",
}


BOARD_TRIAL = {
    "M6-board": 4,
    "hardware-m6-board-length-select": 4,
    "servo-pd-board-m6-pending": 4,
    "hardware-post-b4-board-m6-select": 4,
    "hardware-pcf-base-m6-length-unconfirmed": 6,
}


def stock(root):
    folder = Path(root) / "fasteners"
    data = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    models = data["models"]
    items = {key: info["geometry"] for key, info in data["components"].items()}
    items.update(ALIASES)
    items["hx1-motor-m2x12"] = None
    items["M6-board"] = None
    items["mop50-end-m3x8"] = None
    items.update(dict.fromkeys(set(data["unknown"]) - set(items)))
    specs = {}
    for key, model in items.items():
        if key in OPTIONS:
            model, length = OPTIONS[key]
            dims = dict(models[model]["dimensions_mm"], length=length)
            if key == "v7-source-m4x20-thin":
                dims.update(head_height=2.0)
            specs[key] = dict(dim=dims, basis="head_candidate")
        elif model:
            m = models[model]
            check(
                re.fullmatch(r"models/[a-zA-Z0-9._-]+\.step", m["file"]), "Unexpected hardware path"
            )
            specs[key] = dict(
                dim=m["dimensions_mm"],
                file=m["file"],
                sha256=m["sha256"],
                basis=data["components"].get(key, {}).get("scope", "dimension_alias"),
            )
        else:
            reason = data["unknown"].get(key, {}).get("reason") or "须先确定板件、孔型和有效牙深。"
            specs[key] = dict(reason=reason)
    for k, grip in BOARD_TRIAL.items():
        m = models[f"Cap-M6x{grip + 6}"]
        specs[k] = dict(
            dim=m["dimensions_mm"],
            file=m["file"],
            sha256=m["sha256"],
            basis="board_trial",
            grip=grip,
        )
    return specs


def bom_lines(root, catalog):
    rows = json.loads((Path(root) / "library.json").read_text(encoding="utf-8"))["records"]
    return {
        r["id"]: {b["id"]: b["quantity"] for b in r["bom"] if b["id"] in catalog}
        for r in rows
        if r["type"] == "kit"
    }


def existing(doc, counts):
    """Bind exact old IDs first. Only documented matching primitives count as hardware."""
    assigned = {}
    remaining = Counter(counts)

    def bind(key, label):
        if key in counts and remaining[key] > 0:
            remaining[key] -= 1
            assigned[label] = key

    for row in doc["occurrences"]:
        key = row["id"]
        if (
            key == "right532-pcaod-r1-3"
            and row["sha256"] == "7a39750e38ba40f2228cb5fa5479b06956cce7ae9428a0fe50d35c6a7702686d"
        ):
            for group in row["poses"]:
                for i, j in group["pairs"]:
                    if (i, j) in ((15, 14), (16, 15)):
                        bind("right532-pcaod-r1-6", f"{j:04d}_{key}_{row['instance']}_{i}")
        if (
            key == "mop-50"
            and row["sha256"] == "79e934d275de2e7dbf155257a827db7b4a15621cabb1ff9635b7376d3170e234"
        ):
            for group in row["poses"]:
                for i, j in group["pairs"]:
                    if i in (1, 2):
                        bind("mop50-end-m3x8", f"{j:04d}_{key}_{row['instance']}_{i}")
        if key in counts:
            i, j = row["poses"][0]["pairs"][0]
            bind(key, f"{j:04d}_{key}_{row['instance']}_{i}")
    for idx, c in doc["cylinders"].items():
        label = f"{int(idx):04d}_nominal"
        if "stem_radius_mm" in c:
            dims = tuple(c[k] for k in ("stem_radius_mm", "radius_mm", "length_mm", "total_mm"))
            bind(OLD_HEADS.get(dims), label)
        elif (
            doc["id"].startswith("LL-UMA1-")
            and int(idx) in (12, 13)
            and c.get("radius_mm") == 1
            and c.get("length_mm") == 6
        ):
            bind("PIN-D2x6", label)
    return assigned, dict(+remaining)


def totals(doc, plan, available):
    start = Counter(plan["bom"])
    linked = {name: i for name, i in plan["existing"].items() if name in available}
    before = Counter(linked.values())
    added = Counter(item["id"] for item in plan["added"] if item["label"] in available)
    check(before + added <= start, "Too many parts for the BOM")
    pending = start - before - added
    rest = dict(doc["unregistered_bom"])
    for k in start:
        rest.pop(k, None)
    rest.update(pending)
    # Keep unconfirmed original servo SKUs in the unresolved list.
    if doc.get("substitutions") and all(
        v.get("scope") == "design_confirmed" for v in doc["substitutions"].values()
    ):
        count = sum(
            1
            for k, v in doc["substitutions"].items()
            if all(
                f"{int(k):04d}_review_{v['id']}_{i}" in available for i in range(v["source_solids"])
            )
        )
        if rest.get("hiwonder-hx-30hm") == count:
            rest.pop("hiwonder-hx-30hm", None)
    return dict(
        expected=start.total(),
        existing=before.total(),
        added=added.total(),
        pending=pending.total(),
        unplaced=dict(pending),
        board_trial=sum(a["id"] in BOARD_TRIAL and a["label"] in available for a in plan["added"]),
    ), rest


def validate(plan, doc, counts):
    check(
        plan["format"] == FORMAT
        and plan["id"] == doc["id"]
        and plan["assembly_sha256"] == doc["source_sha256"]
        and plan["manufacturing_released"] is False,
        "Invalid fitting revision",
    )
    check(plan["bom"] == counts and plan["existing"] == existing(doc, counts)[0], "Invalid BOM")
    used = Counter(plan["existing"].values())
    names = set()
    for req in plan["added"]:
        check(
            req["id"] in counts
            and req["label"] not in names
            and re.fullmatch(r"HW_[A-Za-z0-9_.-]+", req["label"]),
            "Invalid hardware label",
        )
        used[req["id"]] += 1
        names.add(req["label"])
        check(req["hosts"] and all(isinstance(v, str) and v for v in req["hosts"]), "Missing seat")
        check(
            len(req["base"]) == len(req["axis"]) == 3
            and all(math.isfinite(v) for v in req["base"] + req["axis"])
            and abs(math.hypot(*req["axis"]) - 1) < 1e-6,
            "Invalid hardware axis",
        )
    check(used <= Counter(counts), "Overdrawn assembly BOM")
    check(dict(Counter(counts) - used) == plan["pending"], "Wrong unplaced quantities")
    return plan


def read(root, docs):
    """The approved hardware plan is distinct from a historical assembly recipe."""
    from hksop_library import kit_files

    folder = Path(root) / "fittings"
    main = folder / "index.json"
    idx = kit_files._read(main)
    check(idx["format"] == FORMAT and idx["manufacturing_released"] is False, "Invalid index")
    for name, h in idx["bindings"].items():
        check(
            name
            in (
                "fasteners/manifest.json",
                "fasteners/fixed-joints.json",
                "assemblies/index.json",
                "library.json",
            )
            and digest(Path(root) / name) == h,
            "Changed fitting source",
        )
    catalog = stock(root)
    counts = bom_lines(root, catalog)
    result = {}
    for k, doc in docs.items():
        check(re.fullmatch(r"[a-zA-Z0-9_.-]+", k) and k in idx["kits"], "Unknown kit")
        path = folder / "plans" / (k + ".json")
        check(digest(path) == idx["kits"][k]["sha256"], f"Changed plan {k}")
        plan = validate(kit_files._read(path), doc, counts[k])
        from hksop_library.kit_files import labels

        known = set(labels(doc, {}))
        for spec in plan["added"]:
            check(set(spec["hosts"]) <= known, "Unknown fastener seat")
            known.add(spec["label"])
        check(set(plan["changes"]) <= known, "Unknown revision target")
        for spec in plan["changes"].values():
            if spec["kind"] == "design":
                h = spec["sha256"]
                check(re.fullmatch("[0-9a-f]{64}", h), "Bad revision digest")
                file = folder / "parts" / (h + ".step")
                check(not file.is_symlink() and digest(file) == h, "Changed custom part")
            else:
                check(spec["kind"] == "move", "Unexpected revision")
        result[k] = plan
    return result, digest(main)


def names(doc, plan, refs):
    """Apply the plan only when all of its anchors have been returned."""
    for item in plan["added"]:
        if all(name in refs for name in item["hosts"]):
            refs[item["label"]] = None
    return refs


def summary(doc, plan, refs):
    accounting, rest = totals(doc, plan, refs)
    active = [a for a in plan["added"] if a["label"] in refs]
    updated = [name for name in plan["changes"] if name in refs]
    return dict(
        counts=accounting,
        hardware=active,
        existing=plan["existing"],
        changes=updated,
        drive=plan["steps"].get("drive"),
        issues=plan.get("issues", []),
        constraints=plan["steps"].get("constraints", {}),
        manufacturing_released=False,
    ), rest


def export_selection(root, counts, out=None):
    """Group HX1 changes by kit and occurrence, never by the former purchase ID."""
    import csv
    import shutil

    from hksop_library import kit_files

    folder = Path(root) / "fittings"
    if not (folder / "index.json").is_file():
        return {}
    kits = kit_files._read(folder / "index.json")["kits"]
    keys = sorted(k for k in counts if k in kits)
    if not keys:
        return {}
    docs, _ = kit_files.select(root, keys)
    plans, version = read(root, docs)
    changes, bolts = {}, []
    for k, plan in plans.items():
        for req in plan["added"]:
            bolts.append(
                [
                    k,
                    counts[k],
                    req["id"],
                    req["label"],
                    *req["base"],
                    *req["axis"],
                    req["basis"],
                    req["note"],
                ]
            )
        for name, c in plan["changes"].items():
            if c["kind"] != "design":
                continue
            changes.setdefault(k, []).append(
                dict(
                    label=name,
                    base_id=c["id"],
                    quantity=counts[k],
                    file=f"HX1/{k}/{name}.step",
                    sha256=c["sha256"],
                )
            )
    if out:
        dest = out / "HX1"
        dest.mkdir()
        with (dest / "hardware.csv").open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                [
                    "套件",
                    "套数",
                    "五金ID",
                    "实例",
                    "杆尾X",
                    "杆尾Y",
                    "杆尾Z",
                    "朝向X",
                    "朝向Y",
                    "朝向Z",
                    "依据",
                    "说明",
                ]
            )
            writer.writerows(bolts)
        if changes:
            name = "HX1-drive-and-slots.pdf"
            src = folder / name
            check(
                not src.is_symlink()
                and digest(src) == kit_files._read(folder / "index.json")["drawing_sha256"],
                "Drawing revision mismatch",
            )
            shutil.copyfile(src, dest / name)
            if any(
                row["base_id"] == "custom-lc2m-s-r1" for rows in changes.values() for row in rows
            ):
                name = "LC2M-side.pdf"
                src = folder / name
                check(
                    not src.is_symlink()
                    and digest(src) == kit_files._read(folder / "index.json")["side_sha256"],
                    "Side plate drawing revision mismatch",
                )
                shutil.copyfile(src, dest / name)
            for k, rows in changes.items():
                (dest / k).mkdir()
                for row in rows:
                    target = out / row["file"]
                    check(target.parent == dest / k, "Unsafe fitting name")
                    shutil.copyfile(folder / "parts" / (row["sha256"] + ".step"), target)
                    check(digest(target) == row["sha256"], "Invalid design export")
        (dest / "placements.json").write_text(
            json.dumps(plans, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return dict(
        index_sha256=version,
        changes=changes,
        pending={k: r["pending"] for k, r in plans.items() if r["pending"]},
        manufacturing_released=False,
    )
