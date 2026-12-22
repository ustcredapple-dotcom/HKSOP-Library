"""Commercial objectives. The public projections require neither CAD nor a private pack."""

from copy import deepcopy
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

from hksop_language import core, matrix

from hksop_library import module, records

_VENDORS = {"EO": "Edmund Optics", "TL": "Thorlabs"}
_PREFIXES = ("EO_", "TL_", "ASM_", "AD_", "P3_")


@lru_cache(maxsize=1)
def _data():
    data = core.loads(files("hksop_library").joinpath("objectives.json").read_text("utf-8"))
    core.check(data["format"] == "HKSOP-Objectives/1", "Unsupported objective catalog")
    return data


def summary():
    data = _data()
    parts = data["parts"].values()
    return {
        "as_of": data["as_of"],
        "sales_ids": len(parts),
        "assembly_references": sum("adapter" in p for p in parts),
        "optics_only": sum("adapter" not in p for p in parts),
        "review_flags": sum("review" in p for p in parts),
        "adapters": len(data["adapters"]),
        "mounts": len(data["mounts"]),
    }


def _record(
    key,
    kind,
    name,
    brand,
    model,
    physics,
    interfaces,
    geometry,
    *,
    url=None,
    bom=(),
    hold=None,
    limits=(),
):
    data = _data()
    source = {"id": key, "as_of": data["as_of"]}
    if url:
        source["url"] = url
    return dict(
        id=key,
        name=name,
        kind=kind,
        brand=brand,
        model=model,
        source=source,
        revision=data["revision"] + ("-3PZT" if bom else ""),
        type="kit" if bom else "part",
        physics=physics,
        interfaces=interfaces,
        geometry=dict(geometry, placementAllowed=False),
        bom=[{"id": child, "quantity": 1} for child in bom],
        assets=[],
        status="blocked" if hold else "reference",
        limitations=([hold] if hold else []) + list(limits),
        manufacturing={"fit": "unknown"},
        manufacturing_released=False,
    )


def _layout(values, motorized=False):
    # Identical I/O datums; X/Y spans, axis height, X offset (mm) and propagation sign.
    x, y, height, offset, sign = values
    ports = {port: dict(direction=[sign, 0], offset_mm=[offset, 0]) for port in "IO"}
    return dict(
        size_mm=[x, y], height_mm=height, ports=ports, motorized=int(motorized), holes_mm=[]
    )


def _rows(data):
    for key, spec in data["mounts"].items():
        yield _record(
            key,
            "mount",
            spec["base"] + " 三点压电改型",
            "Custom",
            key,
            {"calculation": "piston_tilt", "pitch_mm": spec["pitch_mm"]},
            {"base": spec["base"], "thread": spec["thread"], "actuator": data["actuator"]},
            {"basis": "modified_back_plate", "layout": _layout(spec["layout"], True)},
            url=spec["url"],
            limits=["改制后板，非原厂三驱配置。仅算三点小位移，预压、承载和同步待验。"],
        )
    for key, spec in data["adapters"].items():
        mount = data["mounts"][spec["mount"]]
        yield _record(
            key,
            "adapter",
            spec["objective_side"] + " → " + mount["thread"],
            "Custom",
            key,
            {"calculation": "diameter_margin", "throat_mm": spec["throat_mm"]},
            {"objective_side": spec["objective_side"], "frame_side": mount["thread"]},
            {
                "outer_mm": spec["outer_mm"],
                "layout": _layout(spec["layout"]),
                "basis": "sleeve" if spec["sleeve"] else "ring",
            },
            limits=["光滑包络的直径余量。牙型、夹持和实际通光待验。"],
        )
    for key, spec in data["parts"].items():
        prefix, sku = key.split("_", 1)
        sku = sku.replace("_", "-")
        brand = _VENDORS[prefix]
        adapter = spec.get("adapter")
        hold = spec.get("review") if adapter else "缺可核实的机械尺寸，仅有光学计算。"
        physics = spec["physics"]
        geometry = {"basis": spec.get("geometry", "unknown")}
        interfaces = {"thread": spec.get("thread")}
        if adapter:
            geometry["layout"] = _layout(spec["layout"])
            mount = data["adapters"][adapter]["mount"]
            interfaces.update(assembly="ASM_" + key, adapter=adapter, mount=mount)
        yield _record(
            key,
            "objective",
            spec["name"],
            brand,
            sku,
            physics,
            interfaces,
            geometry,
            url=spec["url"],
            hold=hold,
            limits=["标称算例，非实测光学性能。"],
        )
        if adapter:
            yield _record(
                "ASM_" + key,
                "objective",
                sku + " 三压电物镜",
                "Assembly",
                sku,
                physics,
                {
                    "objective": key,
                    "adapter": adapter,
                    "mount": mount,
                    "actuator": data["actuator"],
                },
                {
                    "basis": "nominal_retrofit",
                    "objective_basis": spec["geometry"],
                    "layout": _layout(spec["kit_layout"], True),
                },
                bom=(key, adapter, mount),
                hold=hold,
                limits=["算例只覆盖物镜。机械配合、通光与驱动标定待验。"],
            )


@lru_cache(maxsize=1)
def _index():
    data = _data()
    return records.index(
        dict(format=records.FORMAT, revision=data["revision"], records=list(_rows(data)))
    )


def index():
    """Return an isolated HKSOP-Library/1 index including shared dependencies."""
    return deepcopy(_index())


def lookup(key):
    return deepcopy(_index().get(key)) if key.startswith(_PREFIXES) else None


def search(term):
    """One result per sales ID, never a second row for a mounted variant."""
    term = term.casefold()
    entries = _index()
    for key in _data()["parts"]:
        part = entries[key]
        item = {k: part[k] for k in ("id", "brand", "model", "name", "status")}
        item.update(part["interfaces"])
        if term in " ".join(str(x) for x in item.values() if x is not None).casefold():
            yield dict(table="objectives", **item)


def _affine(key, inputs, units, outputs, coefficients, offset):
    return matrix.document(
        dict(
            format=matrix.FORMAT,
            id=key,
            inputs={"I": inputs},
            units=units,
            columns=["I." + name for name in inputs],
            rows=["O." + name for name in outputs],
            A=coefficients,
            b=offset,
        )
    )


def _example(key, p):
    calculation = p["calculation"]
    if calculation == "paraxial":
        ray = dict(dx=1, da=3, dh=-2, db=-5, qRe=0, qIm=100)
        return dict(
            format=core.FORMAT,
            id=key,
            root="Objective",
            mode="candidate",
            vectors={"I": {"v": ray}, "O": {}},
            units=dict(dx="um", da="urad", dh="um", db="urad", qRe="mm", qIm="mm"),
            maps={
                "Objective": {
                    "op": "bench_lens",
                    "in": ["I"],
                    "out": ["O"],
                    "params": {"fields": list(ray), "focal": p["efl_mm"]},
                }
            },
        )
    if calculation == "piston_tilt":
        # A=(-s/2,s/2), B=(s/2,-s/2), C=(-s/2,-s/2). Match R1 precision.
        k = round(Fraction(1) / p["pitch_mm"], 12)
        half = Fraction(1, 2)
        return _affine(
            key,
            dict(a=1, b=2, c=3),
            dict(a="um", b="um", c="um", piston="um", slopeY="mrad", slopeZ="mrad"),
            ["piston", "slopeY", "slopeZ"],
            [[half, half, 0], [0, k, -k], [k, 0, -k]],
            [0, 0, 0],
        )
    if calculation == "diameter_margin":
        return _affine(
            key,
            {"diameter": 2},
            dict(diameter="mm", margin="mm"),
            ["margin"],
            [[-1]],
            [p["throat_mm"]],
        )
    if calculation == "na":
        return _affine(
            key,
            {"requiredNA": Fraction(1, 100)},
            dict(requiredNA="1", marginNA="1"),
            ["marginNA"],
            [[-1]],
            [p["na"]],
        )
    if calculation == "range":
        return _affine(
            key,
            {"extent": 10},
            dict(extent="um", minimum="um", maximum="um"),
            ["minimum", "maximum"],
            [[x] for x in p["mag_range"]],
            [0, 0],
        )
    core.check(calculation == "magnification", "Unknown objective calculation")
    return _affine(key, {"extent": 10}, {"extent": "um"}, ["extent"], [[p["mag"]]], [0])


def example(key):
    record = lookup(key)
    if record is None:
        raise core.Unknown("This directory entry has no public example")
    doc = _example(key, record["physics"])
    doc["meta"] = dict(
        calculation=record["physics"]["calculation"],
        status=record["status"],
        limitations=record["limitations"],
        calibrated=False,
        manufacturing_released=False,
    )
    return doc


def read(root, key):
    """Bind a public ID to its original pair in a separately obtained R1 pack."""
    record = lookup(key)
    if record is None or record["geometry"]["basis"] == "unknown":
        raise core.Unknown("No objective module for " + key)
    root = Path(root)
    lines = (root / "SHA256SUMS.txt").read_bytes().splitlines()
    mappings = sorted(line for line in lines if line.endswith(b"/mapping.json"))
    digest = sha256(b"".join(line + b"\n" for line in mappings)).hexdigest()
    core.check(digest == _data()["mappings_sha256"], "Unexpected objective pack revision")
    folder = f"mounted/{key[4:]}/module" if key.startswith("ASM_") else f"library/{key}"
    checksums = {}
    for line in mappings:
        checksum, path = line.decode().split("  ", 1)
        checksums[path] = checksum
    request = module.read(root / folder, mapping_sha256=checksums[folder + "/mapping.json"])
    core.check(request["document"]["id"] == key, "Objective identity mismatch")
    return request
