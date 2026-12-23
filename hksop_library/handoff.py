"""Data-only exchange for a complete set of Layer station requests.

One project per batch. A receipt is a review or an explicit open engineering
task. Neither outcome is authority to install a model. File names are derived
locally from the complete wish, never from a station label or a supplied path.
"""

import re

from hksop_language import core

from hksop_library import controls, mounts, review

REQUEST = "HKSOP-CreatorBatch/1"
RECEIPT = "HKSOP-CreatorReceipt/1"
POLICY = "registered_controls_first"
QUEUE = "creator-request.json"
ANSWER = "creator-receipt.json"


def batch(project, wishes):
    core.check(isinstance(project, str) and re.fullmatch("[a-f0-9]{64}", project), "Bad project")
    core.check(isinstance(wishes, dict) and wishes, "Expected outstanding stations")
    for key, wish in wishes.items():
        core.check(
            isinstance(wish, dict)
            and wish.get("format") == controls.WISH
            and wish.get("project_sha256") == project
            and wish.get("station") == core.label(key),
            "Wrong station, format or project in Creator batch",
        )
        if "missing" in wish:
            core.label(wish["missing"])
        else:
            controls.solve(wish)
    return mounts.exact(
        dict(
            format=REQUEST,
            project_sha256=project,
            policy=POLICY,
            wishes={k: wishes[k] for k in sorted(wishes)},
        )
    )


def validate(doc):
    core.keys(doc, "format project_sha256 wishes policy")
    expected = batch(doc["project_sha256"], doc["wishes"])
    core.check(doc == expected, "Unknown Creator contract or policy")
    return expected


def names(wish):
    prefix = "review-" + mounts.fingerprint(wish)
    return prefix + ".json", prefix + ".step"


def outcome(wish, *, report=None, solid_count=None, unavailable=None):
    plan = controls.solve(wish)
    row = dict(
        station=wish["station"],
        wish_sha256=mounts.fingerprint(wish),
        solution_sha256=mounts.fingerprint(plan),
        controls=[b["id"] for b in plan.get("blocks", [])],
        installed=False,
        placement_allowed=False,
        manufacturing_released=False,
    )
    if "settings" in plan:
        row["settings"] = plan["settings"]
    if "configuration" not in plan:
        core.check(report is solid_count is unavailable is None, "Unexpected model")
        return dict(row, state="needs_design", reason=plan["reason"])
    if report is None:
        core.check(solid_count is None, "Unexpected body count")
        return dict(row, state="model_unavailable", reason=core.label(unavailable))
    doc = review.validate(report)
    core.check(
        unavailable is None
        and doc["wish_sha256"] == row["wish_sha256"]
        and type(solid_count) is int
        and solid_count > 0,
        "Foreign or incomplete Creator model",
    )
    mapping, step = names(wish)
    return dict(
        row,
        state="review_blocked",
        report=mapping,
        model=step,
        solid_count=solid_count,
        report_sha256=mounts.fingerprint(doc),
        step_sha256=doc["step"]["sha256"],
        library_revision=doc["library_revision"],
        center_mm=plan["center_mm"],
        height_error_mm=plan["height_error_mm"],
        issues=plan["issues"],
    )


def receipt(request, jobs):
    request = validate(request)
    core.check(
        isinstance(jobs, dict) and jobs.keys() == request["wishes"].keys(),
        "Creator must answer every station exactly once",
    )
    return dict(
        format=RECEIPT,
        request_sha256=mounts.fingerprint(request),
        project_sha256=request["project_sha256"],
        policy=POLICY,
        jobs=jobs,
        manufacturing_released=False,
    )


def check_receipt(request, answer, reports):
    """Recompute decisions and file identities. CAD inspection is separate."""
    rows = answer["jobs"]
    core.check(isinstance(rows, dict) and isinstance(reports, dict), "Invalid Creator answers")
    expected = {}
    seen = set()
    for key, wish in validate(request)["wishes"].items():
        row = rows.get(key)
        core.check(isinstance(row, dict), "Missing Creator answer for " + key)
        if row.get("state") == "review_blocked":
            core.check(key in reports, "Missing original model for " + key)
            seen.add(key)
            expected[key] = outcome(wish, report=reports[key], solid_count=row.get("solid_count"))
        elif row.get("state") == "model_unavailable":
            expected[key] = outcome(wish, unavailable=row.get("reason"))
        else:
            expected[key] = outcome(wish)
    core.check(seen == reports.keys(), "Unexpected original models")
    result = receipt(request, expected)
    core.check(mounts.fingerprint(answer) == mounts.fingerprint(result), "Creator receipt mismatch")
    return result
