"""Public allow-listed records and separately scoped teaching calculations."""

from copy import deepcopy
from functools import lru_cache
from importlib.resources import files

from hksop_language import api, core

from hksop_library import catalog, models, objectives

TABLES = ("records", "components", "kits", "boards")


@lru_cache
def _data(name):
    return core.loads(files("hksop_library").joinpath(name + ".json").read_text(encoding="utf-8"))


def summary():
    direct = catalog.catalog()
    return {
        "objectives": objectives.summary(),
        "directory": {k: len(_data("directory")[k]) for k in TABLES},
        "kit_tiers": {
            str(i): sum(x.get("tier") == i for x in _data("directory")["kits"].values())
            for i in (1, 2)
        },
        "kits_with_holes": sum(
            bool(x.get("layout", {}).get("mountingHoleOffsetsMm"))
            for x in _data("directory")["kits"].values()
        ),
        "selection_skus": len(direct),
        "selection_lbtek": sum(x["brand"] == "LBTEK" for x in direct.values()),
        "additional_candidates": len(_data("lbtek_candidates")),
        "kit_poses": len(_data("standard_kits")["parts"]),
        "ideal_models": len(_data("ideal")),
        "families": len(_data("families")),
        "teaching_cases": len(_data("teaching")),
        "registered_operators": {k: sorted(v.OPS) for k, v in models.MODELS.items()},
        "scope": "Overlapping indices. Entries do not establish calibration or availability.",
        "manufacturing_released": False,
    }


def _inputs_and_outputs(d):
    m = d["maps"][d["root"]]
    return {"in": m["in"], "out": m["out"], "fields": sorted(d.get("units", {}))}


def _mount_order(row):
    """Rank complete assemblies after matching their physical constraints."""
    mount = row["mount"]
    return (
        not mount["multifunction"],
        mount["brand"] != "LBTEK",
        row.get("apertureInch") != 1,
        row["tier"],
        mount["model"] == "LOUC1-DR",
        row["layout"].get("opticalSurfaceAngleDeg", 0) % 90 != 45,
        mount.get("motorPosition") == "front",
        row["id"],
    )


def mirror_mounts(
    *,
    actuation=None,
    motor_position=None,
    diameter_mm=None,
    height_mm=None,
    surface_deg=None,
    normal_deg=None,
    thickness_mm=None,
    brand=None,
    model=None,
    board=None,
    role="mirror",
):
    """Find current complete mirror seats. Angles describe the local optical plane.

    Filter the glass, pose, actuation and explicit choices before applying either
    preference. An absent size means that the caller permits any registered size.
    Never infer the mounting plate from a kit's name or an optic's brand.
    """
    core.check(motor_position in (None, "front", "rear"), "Unknown motor position")
    if actuation is None:
        actuation = "fixed" if role == "dichroic" else "motorized" if motor_position else "manual"
    core.check(actuation in ("manual", "fixed", "motorized"), "Unknown actuation")
    core.check(role in ("mirror", "dichroic"), "Unknown reflecting interface")
    labels = {
        k: core.label(v).casefold()
        for k, v in (("brand", brand), ("model", model), ("board", board))
        if v is not None
    }
    if labels.get("model") in {"ll", "dr"}:
        labels["model"] = "louc1-" + labels["model"]
    limits = {
        "diameterMm": diameter_mm,
        "thicknessMm": thickness_mm,
        "opticalAxisHeightMm": height_mm,
        "opticalSurfaceAngleDeg": surface_deg,
        "opticalFrontNormalDeg": normal_deg,
    }
    periods = {"opticalSurfaceAngleDeg": 180, "opticalFrontNormalDeg": 360}
    requested = {}
    for key, value in limits.items():
        if value is not None:
            n = catalog._number(value)
            core.check(n is not None and (key in periods or n > 0), f"Invalid {key}")
            requested[key] = n

    def matches(key, value):
        if value is None:
            return False
        diff = value - requested[key]
        return diff % periods[key] == 0 if key in periods else diff == 0

    result = []
    for key, row in _data("directory")["kits"].items():
        seat = row.get("mount")
        layout = row.get("layout", {})
        if (
            not seat
            or row.get("tier") not in (1, 2)
            or row.get("actuation") != actuation
            or (motor_position is not None and seat.get("motorPosition") != motor_position)
            or row.get("family") != role
            or layout.get("opticalType") != role
            or layout.get("placementAllowed") is not True
            or any((seat.get(k) or "").casefold() != v for k, v in labels.items())
        ):
            continue
        if any(
            all(matches(k, slot.get(k, layout.get(k, row.get(k)))) for k in requested)
            for slot in row.get("opticalSlots", ())
        ):
            result.append(dict(id=key, **row))
    return deepcopy(sorted(result, key=_mount_order))


def search(term="", *, table=None, field=None, include_legacy=False):
    """Match names and filter ideal models by actual input/output field names."""
    if table == "objectives":
        core.check(field is None, "--field filters ideal models only")
        return list(objectives.search(term))
    if table is not None:
        core.check(table in TABLES, "Unknown directory section")
    if field is not None:
        core.ident(field)
    matches = []
    query = term.casefold()
    if query in {"ll", "dr"}:
        query = "louc1-" + query
    for key in TABLES if table is None else [table]:
        for name, row in _data("directory")[key].items():
            archived = row.get("supersededBy") or "--history-" in name
            if archived and not include_legacy and term.casefold() != name.casefold():
                continue
            if query not in " ".join([name, *map(str, row.values())]).casefold():
                continue
            data = dict(table=key, id=name, **row)
            if key == "records" and name in _data("ideal"):
                ports = _inputs_and_outputs(_data("ideal")[name])
                data["ideal"] = ports
            if field and field not in data.get("ideal", {}).get("fields", ()):
                continue
            matches.append(data)
    if table is None and term and field is None:
        matches.extend(objectives.search(term))
    # Reorder just the matched seat positions, keeping unrelated results stable.
    positions = [i for i, v in enumerate(matches) if v.get("table") == "kits" and "mount" in v]
    seats = sorted((matches[i] for i in positions), key=_mount_order)
    for i, seat in zip(positions, seats, strict=True):
        matches[i] = seat
    return deepcopy(matches)


def lookup(name):
    """Preserve distinct index entries when the same ID occurs in several lists."""
    data = {k: _data("directory")[k][name] for k in TABLES if name in _data("directory")[k]}
    if item := objectives.lookup(name):
        data["objectives"] = item
    if item := catalog.lookup(name):
        data["selection"] = item
    for key, table in (
        ("candidate", "lbtek_candidates"),
        ("ideal", "ideal"),
        ("teaching", "teaching"),
    ):
        if name in _data(table):
            if key == "teaching":
                case = _data(table)[name]
                data[key] = {k: v for k, v in case.items() if k not in {"trace", "solve"}}
                data["family"] = _data("families")[case["family"]]
            elif key == "ideal":
                data[key] = _inputs_and_outputs(_data(table)[name])
            else:
                data[key] = _data(table)[name]
    if name in _data("standard_kits")["parts"]:
        data["standard_kit"] = _data("standard_kits")["parts"][name]
    if not data:
        raise core.Unknown("No public record for " + name)
    return deepcopy(dict(id=name, entries=data, manufacturing_released=False))


def request(name, action="trace"):
    """Export a vanilla HKSOP trace/solve request for an explicitly chosen example."""
    core.check(action in ("trace", "solve"), "Expected trace or solve")
    if name in _data("ideal"):
        doc = _data("ideal")[name]
    elif name in _data("teaching"):
        doc = _data("teaching")[name][action]
    elif action == "trace":
        doc = objectives.example(name)
    else:
        raise core.Unknown("This directory entry has no public example")
    ids = ["bench@1"] if any(m["op"].startswith("bench_") for m in doc["maps"].values()) else []
    return dict(document=deepcopy(doc), models=ids)


def demonstrate(name, action="trace"):
    req = request(name, action)
    result = api.run(action, req["document"], models=[models.MODELS[k] for k in req["models"]])
    return dict(
        id=name,
        scope="teaching_only",
        calibrated=False,
        manufacturing_released=False,
        result=result,
    )


def route(name, incident):
    """Classify a supported nominal cardinal incidence before linearized tracing."""
    core.check(incident in ("+X", "-X", "+Y", "-Y", "+Z", "-Z"), "Use a signed cardinal axis")
    axis = _data("teaching").get(name, {}).get("axis", {})
    source = dict(id=name, incident=incident, scope="nominal_front_face_only", calibrated=False)
    for direction, output in axis.get("front_pairs", []):
        if direction == incident:
            return dict(source, state="pass", output=output)
    reason = axis.get("excluded", {}).get(incident)
    if reason == "back":
        return dict(source, state="blocked", reason="back", output=None)
    return dict(source, state="unknown", reason=reason or "no nominal pair", output=None)
