"""Mount geometry and direction math shared by Library, Creator and Layer.

New plans use the registered controls. The v1 parametric construction is retained
only to validate old paired modules. It is never a fallback for a missing asset.
"""

import hashlib
import math
import re
from copy import deepcopy
from fractions import Fraction as Q

from hksop_language import core, matrix

from hksop_library import adjustments

WISH = "HKSOP-MountWish/1"
MOUNT = "HKSOP-Mount/1"
EPS = 1e-8
TRANSMISSION = {"lens", "hwp", "qwp", "window", "filter"}
# Retained exclusively for validating archived v1 packages.
LEGACY_BLOCKS = {
    "x": dict(id="SlideX7", unit="mm", limit=7, height_mm=8, bottom="Deck", top="Deck"),
    "y": dict(id="SlideY7", unit="mm", limit=7, height_mm=8, bottom="Deck", top="Deck"),
    "yaw": dict(id="Turn10", unit="deg", limit=10, height_mm=12, bottom="Deck", top="RotatedDeck"),
    "pitch": dict(id="Tilt8", unit="deg", limit=8, height_mm=0, bottom="Fork", top="MirrorSeat"),
}
# Grid pitch and the static footprint are design constraints, not proof of dynamic clearance.
HOLES = [[x, y] for x in (-25, 25) for y in (-25, 25)]
SIZE = [80, 80]
# The interface is a straight nominal 6 mm mounting envelope. Boards
# with another hole family need their own adapter or separate evidence.
BOARD_SHANK = 6
FOOT_BORE = Q(33, 5)
CHECKS = [
    "thread engagement and backlash",
    "loaded travel",
    "repeatability after locking",
    "retention and tools",
    "payload and coatings",
]

# One compatible, new family. A nominal spindle pitch is a design dimension,
# not a claim about available hardware or resolution. No loaded actuation.
DRIVE_PITCH = Q(1, 2)
LEVER = 12
CARRIERS = {"Deck": "fixed", "RotatedDeck": "rotor"}


def _drive(axis, value):
    """Right-hand screw, viewed from its head. Positive turns are counterclockwise.

    Slides carry the screw past a fixed nut. On each pivot the screw is
    axially fixed, so the captive nut moves in the opposite direction.
    """
    angular = axis in {"yaw", "pitch"}
    if angular:
        movement = rounded(
            ((-1 if axis == "yaw" else 1) * LEVER * math.tan(math.radians(float(value)))), 10
        )
    else:
        movement = value
    return dict(
        pitch_mm_per_turn=DRIVE_PITCH,
        lever_mm=LEVER if angular else None,
        feed_mm=movement,
        turns=(-1 if angular else 1) * movement / DRIVE_PITCH,
        type="pin_in_radial_slot" if angular else "captive_spindle",
        reference="from zero, positive counterclockwise looking at head",
        evidence="nominal thread envelopes only",
    )


def _blocked():
    return {r["sku"]: r["status"] for r in adjustments.select({}) if r["status"] == "blocked"}


def is_mount(meta):
    """Unrelated metadata on existing planar modules has no new interpretation."""
    obj = meta.get("mount")
    return isinstance(obj, dict) and obj.get("format") == MOUNT


def part_names(solution):
    """STEP occurrence identity is part of this revision of the block contract."""
    ids = {row["id"] for row in solution["blocks"]}
    parts = ids | {"Fork_clamp0"}
    for name in ("SlideX7", "SlideY7"):
        if name in ids:
            parts.update([name + "_clamp0", name + "_clamp1"])
    parts.update(
        key + "_feed" for key in ids.intersection({"SlideX7", "SlideY7", "Turn10", "Tilt8"})
    )
    if "Tilt8" in ids:
        parts.add("Tilt8_nut")
        parts.update(["Tilt8_pin0", "Tilt8_pin1", "Tilt8_shim0", "Tilt8_shim1"])
    if "Turn10" in ids:
        parts.update(["Turn10_clamp", "Fork_clamp1", "Turn10_base", "Turn10_nut"])
    return parts


def exact(obj):
    """Normalize all numeric literals to the same types as the transport."""
    return core.loads(core.dumps(obj))


def fingerprint(data):
    def ordered(x):
        if isinstance(x, dict):
            return {k: ordered(x[k]) for k in sorted(x)}
        if isinstance(x, list):
            return [ordered(v) for v in x]
        return x

    return hashlib.sha256(core.dumps(ordered(exact(data))).encode()).hexdigest()


def number(x):
    v = float(core.number(x))
    core.check(math.isfinite(v) and abs(v) <= 1e6, "Invalid mount coordinate")
    return v


def vector(x, n=3):
    core.check(isinstance(x, list) and len(x) == n, f"Expected {n} coordinates")
    return list(map(number, x))


def unit(x):
    length = math.hypot(*x)
    core.check(length > 1e-10, "Degenerate optical direction")
    return [v / length for v in x]


def direction(x):
    v = vector(x)
    core.check(abs(math.hypot(*v) - 1) < EPS, "Expected unit propagation vector")
    return unit(v)


def dot(a, b):
    return sum(i * j for i, j in zip(a, b, strict=True))


def reflect(k, n):
    return [a - 2 * dot(k, n) * b for a, b in zip(k, n, strict=True)]


def surface(azimuth, pitch):
    a, p = map(math.radians, (azimuth, pitch))
    return [math.cos(a) * math.cos(p), math.sin(a) * math.cos(p), math.sin(p)]


def rounded(v, digits=12):
    # Stable round trips through exact JSON, including libm across platforms.
    return Q(str(round(v, digits)))


def demand(wish):
    """Recover the mechanical settings without assuming an available set of blocks."""
    core.keys(
        wish,
        "format station project_sha256 reference kind anchor_mm target_mm normal_az_deg "
        "incident outgoing radius_mm axes live stock_only reserve",
        "blocks board_hole_diameter_mm board_pitch_mm board_origin_mm",
    )
    core.check(
        wish["format"] in (WISH, "HKSOP-MountWish/2")
        and re.fullmatch("[0-9a-f]{64}", wish["project_sha256"]),
        "Expected a project-bound mount wish",
    )
    for k in ("station", "reference", "kind"):
        core.label(wish[k])
    for k in ("live", "stock_only"):
        core.check(type(wish[k]) is bool, f"Expected boolean {k}")
    core.check(core.ids(wish["axes"]) <= {"x", "y", "yaw", "pitch"}, "Unknown required axis")
    core.keys(wish["reserve"], "", "x y yaw pitch")
    core.keys(wish.get("blocks", {}), "", "x y yaw pitch")
    for sku in wish.get("blocks", {}).values():
        core.label(sku)
    for t in wish["reserve"].values():
        core.check(number(t) >= 0, "Negative range reserve")
    core.check(abs(number(wish["normal_az_deg"])) <= 360, "Use a datum within one turn")
    q = vector(wish["target_mm"])
    p = vector(wish["anchor_mm"], 2)
    core.check(q[2] > 0 and number(wish["radius_mm"]) > 0, "Nonpositive height or beam radius")
    az = number(wish["normal_az_deg"])
    k = direction(wish["incident"])
    v = direction(wish["outgoing"])
    if wish["kind"] == "mirror":
        if math.dist(v, k) < 1e-7:
            raise core.Unknown("No unique reflective normal for a straight ray")
        n = unit([b - a for a, b in zip(k, v, strict=True)])
    elif wish["kind"] in TRANSMISSION:
        if math.dist(v, k) > EPS:
            raise core.Unknown("A centred transmitting seat requires the undeviated chief ray")
        n = [-a for a in k]
    else:
        raise core.Unknown("Optical payload needs its own transfer and registered seat")
    if math.hypot(*n[:2]) < EPS:
        raise core.Unknown("Vertical mirror normal needs a different carrier")
    angle = math.degrees(math.atan2(n[1], n[0]))
    yaw = (angle - az + 180) % 360 - 180
    pitch = math.degrees(math.atan2(n[2], math.hypot(*n[:2])))
    return exact(
        dict(
            x=rounded(q[0] - p[0]),
            y=rounded(q[1] - p[1]),
            yaw=rounded(yaw, 8),
            pitch=rounded(pitch, 8),
        )
    )


def legacy_catalog():
    return dict(
        format="HKSOP-MountBlocks/1",
        blocks=deepcopy(LEGACY_BLOCKS),
        revision="1",
        scope="Creator parametric candidates, not registered hardware",
        live=False,
        blocked=_blocked(),
        upper_adapters=CARRIERS.copy(),
        lever_mm=LEVER,
        pitch_mm_per_turn=DRIVE_PITCH,
        range_after_stacking_mm=[25, 120],
        base="Foot50",
        carriers=["Trunnion", "RigidSeat"],
        optics=["Front25", "Blank25"],
        anchor_holes_mm=deepcopy(HOLES),
        board_bore_range_mm=[BOARD_SHANK, FOOT_BORE],
        size_mm=SIZE.copy(),
        manufacturing_released=False,
    )


def _element(key, base, top, height, **kw):
    return dict(id=key, revision="1", bottom=base, top=top, height_mm=height, **kw)


def legacy_solve(wish):
    """Select compatible blocks, verify remaining travel and independently trace the face."""
    w = exact(wish)
    core.check(w.get("format") == WISH, "Legacy replay requires an archived v1 wish")
    if "missing" in w:
        return dict(state="unknown", reason=core.label(w["missing"]), manufacturing_released=False)
    try:
        settings = demand(w)
    except core.Unknown as exc:
        return dict(state="unknown", reason=str(exc), manufacturing_released=False)
    problems = []
    if "board_hole_diameter_mm" in w:
        diameter = number(w["board_hole_diameter_mm"])
        core.check(diameter > 0, "Nonpositive board bore")
        if not BOARD_SHANK <= diameter <= float(FOOT_BORE):
            problems.append("Foot50 needs a nominal board bore from 6 to 6.6 mm or a new adapter")
    if w["live"]:
        problems.append("Only unloaded, manually locked presets are supported")
    if w["stock_only"]:
        problems.append("No verified stock stack. Custom blocks are disabled")
    needs = set(w["axes"]) | set(w.get("blocks", {}))
    for axis, sku in w.get("blocks", {}).items():
        if sku in _blocked():
            problems.append(f"{sku} is blocked in Library")
        elif sku != LEGACY_BLOCKS[axis]["id"]:
            problems.append(f"No compatible {axis} interface for {sku}")
    active = {}
    for axis, item in LEGACY_BLOCKS.items():
        value = settings[axis]
        reserve = w["reserve"].get(axis, 0)
        if axis not in needs and not value and not reserve:
            continue
        remaining = item["limit"] - abs(value)
        if remaining < reserve:
            problems.append(f"{axis} exceeds {item['id']} stroke or requested reserve")
        active[axis] = dict(
            **item,
            axis=axis,
            revision="1",
            setting=value,
            remaining=remaining,
            reserve=reserve,
            drive=_drive(axis, value),
        )
    stack = [_element("Foot50", "Board", "Deck", 8, bore_mm=FOOT_BORE, shank_mm=BOARD_SHANK)]
    stack.extend(active[k] for k in ("x", "y", "yaw") if k in active)
    z = sum(b["height_mm"] for b in stack)
    h = w["target_mm"][2] - z
    if not 25 <= h <= 120:
        problems.append("Height outside the 25 to 120 mm fork range after stacking")
    interface = "RotatedDeck" if "yaw" in active else "Deck"
    stack.append(
        _element(
            "Trunnion" if "pitch" in active else "RigidSeat",
            interface,
            "Fork" if "pitch" in active else "MirrorSeat",
            h,
            adapter=CARRIERS[interface],
        )
    )
    if "pitch" in active:
        stack.append(active["pitch"])
    stack.append(
        _element(
            "Front25" if w["kind"] == "mirror" else "Blank25", "MirrorSeat", "OpticalSurface", 0
        )
    )
    for prev, following in zip(stack, stack[1:]):
        core.check(prev["top"] == following["bottom"], "Mount interface mismatch")
    if problems:
        return dict(
            state="unknown", settings=settings, issues=problems, manufacturing_released=False
        )
    # Read the angle back from linear nut travel, not the demanded angle.
    actual = dict.fromkeys(LEGACY_BLOCKS, 0.0)
    for key, item in active.items():
        travel = float(item["drive"]["feed_mm"])
        actual[key] = (
            math.degrees(math.atan((-1 if key == "yaw" else 1) * travel / LEVER))
            if key in ("yaw", "pitch")
            else travel
        )
        core.check(abs(actual[key] - float(settings[key])) < EPS, "Drive conversion error")
    az = number(w["normal_az_deg"]) + actual["yaw"]
    normal = surface(az, actual["pitch"])
    ki = direction(w["incident"])
    ko = reflect(ki, normal) if w["kind"] == "mirror" else ki
    cosine = -dot(ki, normal)
    clear = 11.5 if w["kind"] == "mirror" else 10.5
    if cosine <= EPS or number(w["radius_mm"]) >= clear * cosine:
        problems.append("Front aperture insufficient for the projected footprint")
    if math.dist(ko, direction(w["outgoing"])) > EPS:
        problems.append("Requested exit direction not recovered")
    ctr = [
        *map(sum, zip(w["anchor_mm"], [settings["x"], settings["y"]], strict=True)),
        sum(it["height_mm"] for it in stack),
    ]
    if math.dist(ctr, w["target_mm"]) > EPS:
        problems.append("Requested center not recovered")
    answer = dict(
        state="unknown" if problems else "candidate",
        settings=settings,
        issues=problems,
        manufacturing_released=False,
    )
    if problems:
        return answer
    return exact(
        dict(
            **answer,
            blocks=stack,
            center_mm=ctr,
            normal=list(map(rounded, normal)),
            outgoing=list(map(rounded, ko)),
            support_mm=z,
            holes_mm=[[x + a, y + b] for x, y in HOLES for a, b in [w["anchor_mm"]]],
            evidence="nominal",
            unverified=CHECKS.copy(),
            transfer="front reflection" if w["kind"] == "mirror" else "centred thin chief ray only",
            payload="nominal 25.4 x 6 mm blank, no coating, focusing or polarization claim",
        )
    )


def legacy_recipe(wish):
    """Produce a direction-cosine mapping at the installed reflective surface, in board axes."""
    w = exact(wish)
    s = legacy_solve(w)
    if s["state"] != "candidate":
        raise core.Unknown("; ".join(s.get("issues", [])) or s["reason"])
    normal = s["normal"]
    ctr = s["center_mm"]
    identity = fingerprint(w)
    fields = ["kx", "ky", "kz"]
    required = [
        dict(use="target", lhs="O." + key, cmp="==", rhs=value, tol=Q(1, 10**8))
        for key, value in zip(fields, w["outgoing"], strict=True)
    ]
    origin = [n - a for n, a in zip(ctr[:2], w["anchor_mm"], strict=True)]
    ports = {
        name: dict(offset_mm=origin.copy(), direction=w[key])
        for name, key in (("I", "incident"), ("O", "outgoing"))
    }
    layout = dict(
        size_mm=SIZE.copy(), height_mm=ctr[2], ports=ports, motorized=0, holes_mm=deepcopy(HOLES)
    )
    # The installed normal belongs to the whole station, not to a particular incident ray.
    data = dict(format=MOUNT, wish=w, wish_sha256=identity, solution=s)
    factor = 2 if w["kind"] == "mirror" else 0
    transform = [
        [int(i == j) - factor * a * b for j, b in enumerate(normal)] for i, a in enumerate(normal)
    ]
    m = dict(
        format=matrix.FORMAT,
        id="Mount_" + identity[:20],
        meta=dict(mount=data),
        units={k: "1" for k in fields},
        inputs=dict(I=dict(zip(fields, w["incident"], strict=True))),
        columns=["I." + k for k in fields],
        rows=["O." + k for k in fields],
        A=transform,
        constraints=required,
    )
    return dict(mapping=m, layout=layout, revision="1", evidence="nominal", models=[])


def validate(request):
    """Reconstruct all binding and transfer data, without trusting a claimed solution."""
    doc = deepcopy(request["document"])
    meta = doc["meta"]
    core.keys(meta, "mount layout module step manufacturing_released")
    payload = meta["mount"]
    core.keys(payload, "format wish wish_sha256 solution")
    canonical = legacy_recipe(payload["wish"])
    info = meta.pop("module")
    meta.pop("step")
    core.check(
        meta.pop("manufacturing_released") is False
        and info["evidence"] == "nominal"
        and info["revision"] == canonical["revision"],
        "Unrecognized mount revision or evidence",
    )
    core.check(
        not request["models"]
        and fingerprint(meta.pop("layout")) == fingerprint(canonical["layout"]),
        "Mount port or footprint mismatch",
    )
    core.check(
        fingerprint(doc) == fingerprint(matrix.document(canonical["mapping"])),
        "Mount setting, identity or transfer mismatch",
    )
    return payload


def solve(wish):
    from hksop_library import controls

    return controls.solve(wish)


def catalog():
    from hksop_library import controls

    return controls.catalog()
