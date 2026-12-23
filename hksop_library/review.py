"""A two-file review with original controls cannot be imported as released stock.

Paths are supplied by the host. Only selected digest-named assets are opened.
Never follow a path from a wish or execute content from a library.
"""

import math
import os
from fractions import Fraction as Q
from hashlib import file_digest
from pathlib import Path

from hksop_language import api, core, matrix

from hksop_library import controls, module, mounts, records

REPORT = "review.json"
STEP = "review.step"


# Original S5 reference pairs whose common changes with operand order or a
# rigid change of frame. Keep both measurements even when this pose agrees.
_SENSITIVE_S5 = {frozenset(("S5-12", "S5-29")), frozenset(("S5-15", "S5-16"))}


def intersection_issue(left, right, forward, reverse):
    """Classify bidirectional STEP intersections in mm³ for a held review."""
    core.check(
        all(math.isfinite(v) and v >= 0 for v in (forward, reverse)),
        "Invalid intersection volume",
    )
    if (forward > 1e-6) != (reverse > 1e-6) or not math.isclose(
        forward, reverse, rel_tol=1e-5, abs_tol=1e-6
    ):
        return "order_dependent"
    a, _, x = left.rpartition("/")
    b, _, y = right.rpartition("/")
    if a == b and frozenset((x, y)) in _SENSITIVE_S5:
        return "unstable_in_original_s5"
    return None


def attached(root=None):
    if root is None:
        root = os.environ.get("HKSOP_LIBRARY")
    if root is None:
        home = Path(os.environ.get("HKSOP_HOME", Path.home() / ".hksop-optics"))
        core.check(home.is_absolute(), "HKSOP_HOME must be absolute")
        p = home / "library.path"
        if p.is_file() and not p.is_symlink():
            root = p.read_text(encoding="utf-8").strip()
    if not root:
        raise core.Unknown(
            "Attach the original Library or set HKSOP_LIBRARY. No substitute generated"
        )
    root = Path(root)
    core.check(
        root.is_absolute() and root.is_dir() and not root.is_symlink(),
        "Expected an absolute, attached original Library directory",
    )
    return root


def _load(p):
    core.check(p.is_file() and not p.is_symlink(), "Missing or linked " + p.name)
    return core.loads(p.read_text(encoding="utf-8"))


def assets(plan, root=None):
    """Check every selected control and its dependencies before OCCT sees a STEP."""
    root = attached(root)
    folder = root / "assets"
    core.check(folder.is_dir() and not folder.is_symlink(), "Missing or linked assets directory")
    doc = _load(root / "library.json")
    data = records.index(doc)
    expected = controls.identities(plan["configuration"])
    core.check(plan["source_records"] == expected, "Invalid source list")
    paths = {}
    for pin in expected:
        key = pin["record_id"]
        if key not in data:
            raise core.Unknown("Missing original record " + key)
        record = data[key]
        core.check(
            mounts.fingerprint(record) == pin["definition_sha256"],
            "Wrong original revision, evidence or interface: " + key,
        )
        if "asset" not in pin:
            continue
        asset = pin["asset"]
        core.check(asset in record["assets"], "Unregistered pose: " + key)
        p = folder / records.filename(asset)
        core.check(
            p.is_file() and not p.is_symlink() and p.stat().st_size == asset["bytes"],
            "Missing, linked or truncated STEP: " + key,
        )
        with p.open("rb") as f:
            core.check(
                file_digest(f, "sha256").hexdigest() == asset["sha256"], "Wrong STEP: " + key
            )
        paths[key] = p
    return doc["revision"], paths


def mapping(wish, solution):
    """HKSOP direction-cosine transfer at the measured plane, independent of seat approval."""
    fields = ["kx", "ky", "kz"]
    n = solution["normal"]
    m = matrix.document(
        dict(
            format=matrix.FORMAT,
            id="Preset_" + mounts.fingerprint(wish)[:20],
            units={k: "1" for k in fields},
            inputs=dict(I=dict(zip(fields, wish["incident"], strict=True))),
            columns=["I." + k for k in fields],
            rows=["O." + k for k in fields],
            A=[[int(i == j) - 2 * a * b for j, b in enumerate(n)] for i, a in enumerate(n)],
            constraints=[
                dict(use="target", lhs="O." + k, cmp="==", rhs=v, tol=Q(1, 10**8))
                for k, v in zip(fields, wish["outgoing"], strict=True)
            ],
        )
    )
    proof = api.run("trace", m)
    core.check(
        len(proof["comparisons"]) == 3 and all(t["satisfied"] for t in proof["comparisons"]),
        "HKSOP reflection transfer failed",
    )
    return m


def document(wish, revision, step):
    """Reproducible mapping with target and actual poses. No claimed pass field."""
    solution = controls.solve(wish)
    core.check(
        solution["state"] == "blocked" and solution.get("blocks"), "No reviewable control set"
    )
    core.keys(step, "file bytes sha256")
    core.check(
        step["file"] == STEP
        and type(step["bytes"]) is int
        and step["bytes"] > 0
        and isinstance(step["sha256"], str)
        and len(step["sha256"]) == 64
        and set(step["sha256"]) <= set("0123456789abcdef"),
        "Invalid review STEP binding",
    )
    return dict(
        format=controls.REVIEW,
        wish=wish,
        wish_sha256=mounts.fingerprint(wish),
        library_revision=core.label(revision),
        solution=solution,
        step=step,
        mapping=mapping(wish, solution),
        placement_allowed=False,
        manufacturing_released=False,
    )


def validate(doc):
    expected = document(doc["wish"], doc["library_revision"], doc["step"])
    core.check(
        mounts.fingerprint(doc) == mounts.fingerprint(expected),
        "Changed control pose, binding or hold",
    )
    return expected


def step_info(path):
    return dict(module.step_info(path), file=STEP)


def read(folder):
    root = Path(folder)
    core.check(
        root.is_dir()
        and not root.is_symlink()
        and {q.name for q in root.iterdir()} == {REPORT, STEP},
        "Expected review.json and review.step only",
    )
    doc = validate(_load(root / REPORT))
    core.check(step_info(root / STEP) == doc["step"], "Review STEP binding mismatch")
    return doc
