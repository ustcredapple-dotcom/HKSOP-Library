"""Data-only contract between Creator, Library and Layer. No plugin loading."""

import re
from hashlib import sha256
from pathlib import Path

from hksop_language import api, core

from hksop_library import mounts
from hksop_library.models import MODELS

FORMAT = "HKSOP-Module/1"
STEP_NAME = "module.step"
MAP_NAME = "mapping.json"


def _pair(value):
    core.check(isinstance(value, list) and len(value) == 2, "Two planar coordinates required")
    return tuple(map(core.number, value))


def validate_layout(doc, layout):
    """Port directions follow light propagation in the local board frame."""
    core.keys(layout, "size_mm height_mm ports motorized", "holes_mm")
    w, h = _pair(layout["size_mm"])
    core.check(
        min(w, h, core.number(layout["height_mm"])) > 0, "Nonpositive envelope or axis height"
    )
    core.check(
        type(layout["motorized"]) is int and layout["motorized"] in (0, 1),
        "Expected motorized=0 or 1",
    )
    root = doc["maps"][doc["root"]]
    ports = layout["ports"]
    core.check(
        isinstance(ports, dict) and ports.keys() == set(root["in"] + root["out"]),
        "One physical datum per named boundary port",
    )

    def inside(xy):
        x, y = _pair(xy)
        core.check(2 * abs(x) <= w and 2 * abs(y) <= h, "Offset beyond declared envelope")

    for port in ports.values():
        core.keys(port, "offset_mm direction")
        inside(port["offset_mm"])
        if mounts.is_mount(doc.get("meta", {})):
            mounts.direction(port["direction"])
            continue
        x, y = _pair(port["direction"])
        core.check(x * x + y * y == 1, "Expected a unit propagation direction")
    holes = layout.get("holes_mm", [])
    core.check(isinstance(holes, list), "Expected a list of mounting holes")
    for point in holes:
        inside(point)
    core.check(len({tuple(p) for p in holes}) == len(holes), "Repeated mounting hole")


def validate(request):
    """Validate the mathematical boundary and the declarations, independent of STEP."""
    core.keys(request, "document models")
    doc = request["document"]
    core.validate(doc)
    core.check(doc["mode"] in ("candidate", "record"), "Module must be concrete")
    selected = request["models"]
    core.check(
        isinstance(selected, list) and all(k in MODELS for k in selected), "Unsupported model"
    )
    meta = doc.get("meta", {})
    for k in ("module", "layout", "step"):
        core.check(k in meta, "Missing metadata " + k)
    module = meta["module"]
    core.keys(module, "format id revision evidence")
    core.check(
        module["format"] == FORMAT and module["id"] == doc["id"], "Conflicting module identity"
    )
    core.label(module["revision"])
    core.check(module["evidence"] in ("teaching", "nominal", "measured"), "Unknown evidence label")
    step = meta["step"]
    core.keys(step, "file sha256 bytes")
    core.check(
        step["file"] == STEP_NAME
        and re.fullmatch("[0-9a-f]{64}", step["sha256"])
        and type(step["bytes"]) is int
        and step["bytes"] > 0,
        "Invalid STEP binding",
    )
    core.check(
        meta.get("manufacturing_released") is False, "No manufacturing release via this contract"
    )
    validate_layout(doc, meta["layout"])
    if mounts.is_mount(meta):
        mounts.validate(request)
    api.run("compile", doc, models=[MODELS[k] for k in selected])
    return request


def step_info(file):
    """Check file identity and exchange envelope. Geometric review is separate."""
    file = Path(file)
    core.check(file.is_file() and not file.is_symlink(), "Expected regular STEP file")
    digest = sha256()
    count = 0
    tail = b""
    with file.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            if not count:
                core.check(
                    block.lstrip().startswith(b"ISO-10303-21;") and b"HEADER;" in block,
                    "Expected ISO 10303-21 STEP header",
                )
            count += len(block)
            digest.update(block)
            tail = block[-128:] if len(block) > 128 else (tail + block)[-128:]
    core.check(tail.rstrip().endswith(b"END-ISO-10303-21;"), "Truncated STEP exchange")
    return dict(file=STEP_NAME, bytes=count, sha256=digest.hexdigest())


def read(folder, *, mapping_sha256=None):
    """Read a paired package and return the native mapping for Layer."""
    root = Path(folder)
    core.check(root.is_dir() and not root.is_symlink(), "Expected a local module folder")
    core.check(
        {p.name for p in root.iterdir()} == {STEP_NAME, MAP_NAME},
        "Expected exactly one STEP and one mapping",
    )
    mapping = root / MAP_NAME
    core.check(mapping.is_file() and not mapping.is_symlink(), "Expected regular JSON file")
    raw = mapping.read_bytes()
    if mapping_sha256 is not None:
        core.check(sha256(raw).hexdigest() == mapping_sha256, "Unexpected mapping digest")
    req = validate(core.loads(raw.decode("utf-8")))
    core.check(
        step_info(root / STEP_NAME) == req["document"]["meta"]["step"], "STEP binding mismatch"
    )
    return req
