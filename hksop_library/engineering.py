"""Read checked engineering records and export the parts of a selected design."""

import csv
import json
import shutil
from collections import Counter
from graphlib import TopologicalSorter
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

from hksop_language import core

from hksop_library import fittings, records

DEFAULT = Path(__file__).resolve().parent.parent / "engineering"


def _read(path):
    core.check(path.is_file() and not path.is_symlink(), f"Missing or linked {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _bundle(folder):
    result = _read(folder / "result.json")
    layout = result.get("design", {}).get("views", {}).get("layout", {}).get("payload", result)
    placement = layout.get("placement")
    core.check(isinstance(placement, dict), "Expected layout or propose result")
    stations = placement.get("stations")
    core.check(isinstance(stations, dict) and stations, "No placed stations")
    core.check(not placement.get("missing"), "Incomplete placement. Select explicit IDs to review")
    selected = []
    for key, station in stations.items():
        record = station.get("record")
        core.check(record, f"No mechanical record at {key}")
        selected.append(record)
    selections = result.get("design", {}).get("views", {}).get("parts", {}).get("payload")
    return selected, stations, placement.get("board"), placement.get("state"), selections


def _selections(root, folder, raw):
    """Keep the optical order separate. Never add mount SKUs to a mechanical BOM twice."""
    if raw is None:
        bom = folder / "bom.csv"
        if not bom.exists():
            return []
        core.check(bom.is_file() and not bom.is_symlink(), "Invalid Layer BOM")
        with bom.open(encoding="utf-8-sig", newline="") as f:
            raw = list(csv.DictReader(f))
    core.check(isinstance(raw, list), "Invalid Layer parts")
    rows = []
    sources = _read(root / "suppliers.json")
    for row in raw:
        item = {k: row[k] for k in ("instance", "sku", "kind", "status")}
        item["record"] = row.get("record")
        item["options"] = row.get("options", [])
        item["brand"] = row.get("brand")
        if item["brand"] == "LBTEK" and item["sku"]:
            sku = item["sku"]
            item["supplier"] = sources["lbtek"].get(sku) or sources["lbtek_candidates"].get(sku)
        rows.append(item)
    return rows


def _expand(index, requested, buses):
    counts = Counter(requested)
    missing = set(counts) - index.keys()
    core.check(not missing, f"Unknown engineering IDs {sorted(missing)}")
    graph = {k: [b["id"] for b in v["bom"]] for k, v in index.items()}
    for key in reversed(tuple(TopologicalSorter(graph).static_order())):
        if counts[key]:
            for line in index[key]["bom"]:
                counts[line["id"]] += counts[key] * line["quantity"]
    bus_kits = sum(n for k, n in counts.items() if index[k]["interfaces"].get("per_bus"))
    if buses is not None:
        core.check(bus_kits and buses > 0, "Specify positive bus count for a motor kit")
        counts["hiwonder-buslinker-v3"] += buses
    return counts, bus_kits


def _copy(source, out, rows):
    assets = source / "assets"
    core.check(not assets.is_symlink(), "Linked assets folder")
    (out / "assets").mkdir()
    for row in rows:
        for ref in row["assets"]:
            name = records.filename(ref)
            src, dst = assets / name, out / "assets" / name
            core.check(src.is_file() and not src.is_symlink(), f"Missing or linked asset {name}")
            if not dst.exists():
                shutil.copyfile(src, dst)
            core.check(dst.stat().st_size == ref["bytes"], f"Size mismatch {name}")
            with dst.open("rb") as f:
                core.check(
                    file_digest(f, "sha256").hexdigest() == ref["sha256"], f"Digest mismatch {name}"
                )


def _cell(value):
    if value is None:
        return ""
    text = str(value)
    return "'" + text if text.lstrip().startswith(("=", "-", "+", "@")) else text


def _write(folder, summary, doc):
    for name, contents in (("order.json", summary), ("library.json", doc)):
        (folder / name).write_text(
            json.dumps(contents, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    with (folder / "bom.csv").open("w", encoding="utf-8-sig", newline="") as f:
        table = csv.writer(f)
        table.writerow(
            [
                "用途",
                "ID",
                "名称",
                "数量",
                "修订",
                "品牌",
                "型号",
                "状态",
                "详情页",
                "链接类别",
                "厂家CAD",
                "厂家图纸",
                "选型依据",
                "占位模型",
                "自制STEP",
                "主图PDF",
                "发布页码",
                "投影法",
                "限制",
            ]
        )
        for r in doc["records"]:
            key = r["id"]
            info = r["source"].get("supplier", {})
            m = r["manufacturing"]
            files = {a["role"]: "assets/" + records.filename(a) for a in r["assets"]}
            role = "装配汇总" if r["bom"] else ("装配缺清单" if r["type"] == "kit" else r["kind"])
            models = [
                "assets/" + records.filename(a)
                for a in r["assets"]
                if a["role"] == "reference" and a["extension"] in ("step", "stp")
            ]
            revisions = [
                a["file"]
                for entries in summary.get("fittings", {}).get("changes", {}).values()
                for a in entries
                if a["base_id"] == key
            ]
            if revisions:
                role = "HX1 改制件"
                files["step"] = " | ".join(revisions)
                files["drawing"] = "HX1/HX1-drive-and-slots.pdf"
                m = {}
            if key == "mop50-end-m3x8":
                role = "随杆供应，勿重购"
            row = [
                role,
                key,
                r["name"],
                summary["quantities"][key],
                "HX1" if revisions else r["revision"],
                r["brand"],
                r["model"],
                r["status"],
                info.get("url", ""),
                info.get("kind", ""),
                info.get("cad_url", ""),
                info.get("drawing_url", ""),
                info.get("evidence", ""),
                " | ".join(models),
                files.get("step", ""),
                files.get("drawing", ""),
                ",".join(map(str, m.get("drawing_pages", []))),
                m.get("projection", ""),
                " / ".join(r["limitations"]),
            ]
            table.writerow([_cell(v) for v in row])
    if summary["layer_selections"]:
        with (folder / "selections.csv").open("w", encoding="utf-8-sig", newline="") as f:
            table = csv.writer(f)
            table.writerow(
                [
                    "工位",
                    "类别",
                    "候选型号",
                    "状态",
                    "套件",
                    "链接",
                    "厂家CAD",
                    "厂家图纸",
                    "自建占位",
                ]
            )
            for row in summary["layer_selections"]:
                info = row.get("supplier") or {}
                data = [row[k] for k in ("instance", "kind", "sku", "status", "record")]
                data.extend(info.get(k, "") for k in ("url", "cad_url", "drawing_url"))
                data.append(info.get("reference", {}).get("file", ""))
                table.writerow([_cell(v) for v in data])
    (folder / "README.md").write_text(
        "# 工程审阅包\n\n有 HX1 子目录时，按 order.json 的改件清单和 HX1/placements.json 分工位取件。assets 下的旧结构只供原始设计追溯，不能与新杆和支架混装。\n\n请先核对 order.json 的缺项和范围，再查 bom.csv。"
        "装配汇总行不能与下级零件重复采购。若有 selections.csv，请按工位复核光学选件，勿把已计入套件的镜架再加一次。控制板按总线计。"
        "原排板包的光学选型、图纸和光路需一并保留。\n\n"
        "library.json 按 ID 列出用料、链接、打标面与图纸版本。"
        "reference 文件限占位或查阅。标记 DXF 不能用于切削。"
        "所有资料均待工程复核，禁止据此直接制造。\n",
        encoding="utf-8",
    )


def select(root, ids, *, bundle=None, buses=None, export=None):
    """Select components, not a manufacturing approval. No network or stateful attachment."""
    root = Path(root)
    core.check(
        (root / "library.json").is_file(),
        "Use --root /path/to/HKSOP-Library/engineering from the GitHub checkout",
    )
    doc = _read(root / "library.json")
    # Keep source numbers for export. Validate with the same exact-number reader as Layer.
    index = records.index(core.loads(json.dumps(doc)))
    stations = {}
    selections = []
    board = state = None
    picks = list(ids)
    if bundle is not None:
        extra, stations, board, state, raw = _bundle(Path(bundle))
        picks.extend(extra)
        selections = _selections(root, Path(bundle), raw)
    core.check(picks, "Specify IDs or a Layer bundle")
    counts, bus_kits = _expand(index, picks, buses)
    rows = [r for r in doc["records"] if r["id"] in counts]
    issues = {r["id"]: r["limitations"] for r in rows if r["limitations"]}
    report = dict(
        board=board,
        placement_state=state,
        layer_selections=selections,
        revision=doc["revision"],
        requested=picks,
        stations=stations,
        quantities=dict(sorted(counts.items())),
        limitations=issues,
        stations_using_bus=bus_kits,
        independent_buses=buses,
        bus_count_required=bool(bus_kits and buses is None),
        scope="Mechanical records only. Check optional optics, board, hardware, "
        "wiring and operating limits separately. No physical acceptance.",
        manufacturing_released=False,
    )
    if export is None:
        report["fittings"] = fittings.export_selection(root, counts)
    sub = dict(format=doc["format"], revision=doc["revision"], records=rows)
    records.index(core.loads(json.dumps(sub)))
    if export is None:
        return dict(report, records=rows)
    target = Path(export)
    core.check(not target.exists() and not target.is_symlink(), "Choose a new export directory")
    with TemporaryDirectory(dir=target.parent) as path:
        out = Path(path) / "package"
        out.mkdir()
        extras = []
        for item in selections:
            model = (item.get("supplier") or {}).get("reference")
            if model:
                ref = dict(role="reference", sha256=model["sha256"], extension="step", bytes=1)
                path = records.filename(ref)
                core.check(model["file"] == "assets/" + path, "Unexpected selection model")
                ref["bytes"] = (root / "assets" / path).stat().st_size
                extras.append(ref)
        _copy(root, out, [*rows, {"assets": extras}])
        report["fittings"] = fittings.export_selection(root, counts, out)
        _write(out, report, sub)
        core.check(not target.exists() and not target.is_symlink(), "Export directory exists")
        out.rename(target)
    return report
