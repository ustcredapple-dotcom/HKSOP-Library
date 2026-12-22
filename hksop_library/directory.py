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


def search(term="", *, table=None, field=None):
    """Match names and filter ideal models by actual input/output field names."""
    if table == "objectives":
        core.check(field is None, "--field filters ideal models only")
        return list(objectives.search(term))
    if table is not None:
        core.check(table in TABLES, "Unknown directory section")
    if field is not None:
        core.ident(field)
    matches = []
    for key in TABLES if table is None else [table]:
        for name, row in _data("directory")[key].items():
            if term.casefold() not in " ".join([name, *map(str, row.values())]).casefold():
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
