"""Mechanics of the original HKsop controls. No geometry generators or stock substitution.

A preset describes a review pose, never a released installation. Frames are board XY,
Z up. A zero-clock upright S5 faces +Y. A horizontal AI21 turns about local +X.
"""

from copy import deepcopy
from fractions import Fraction as Q
from functools import lru_cache
from math import dist
from pathlib import Path

from hksop_language import core

from hksop_library import adjustments, mounts

WISH = "HKSOP-MountWish/2"
REVIEW = "HKSOP-PresetReview/1"
H12, H25, DIRECT = "H12.5-B4-R3", "H25-B6-R2", "M6-grid-25"
POST12, POST25 = "custom-post-metric-12p5mm-m1", "custom-post-metric-25mm-m1"
LX, INDEX = "LX7-R0", "AI21-R2-M1"
C0, D0, C1, D1 = "AI21-C-R0", "AI21-D-R0", "AI21-C-R1", "AI21-D-R1"
L50, UP = "L50-AI21C-S5-R1", "L50-UP-C-R1"
PITCH = Q(25, 2)
HOLES = [[x, y] for x in (-PITCH, PITCH) for y in (-PITCH, PITCH)]
# Conservative reservation in board axes. Includes the L50 arm at any clock.
ENVELOPE = [148, 148]
CARDINAL = (0, 90, 180, 270)


@lru_cache(maxsize=1)
def _data():
    doc = core.loads(Path(__file__).with_name("controls.json").read_text(encoding="utf-8"))
    core.check(doc["format"] == "HKSOP-OriginalControls/1", "Wrong control definitions")
    for sku in (C1, D1, UP):
        row = adjustments.get(sku)
        pin = doc["parts"][sku]
        identity = doc["records"][pin["record_id"]]
        core.check(
            pin["range"] == row["fine_range_deg"]
            and pin["record_id"] == row["record_id"]
            and identity["assets"]["step"]["sha256"] == row["step_sha256"],
            "Preset and original assembly disagree",
        )
    return doc


def catalog():
    data = _data()
    blocks = deepcopy(data["parts"])
    for sku, item in blocks.items():
        pin = data["records"][item["record_id"]]
        item.update(
            revision=pin["revision"],
            status=pin["status"],
            step_sha256=pin["assets"]["step"]["sha256"],
        )
        if sku in (C1, D1, UP):
            row = adjustments.get(sku)
            item["coarse_deg"] = row["coarse_deg"]
            item["limitations"] = row["limitations"]
    blocks[LX].update(
        feed_mm_per_turn=Q(1, 2),
        division_mm=Q(1, 4),
        sweep_mm=68,
        reverse_needs_adjacent_sites=True,
        reverse_pitch_mm=PITCH,
    )
    return dict(
        format="HKSOP-MountBlocks/2",
        blocks=blocks,
        anchor_holes_mm=deepcopy(HOLES),
        live=False,
        placement_allowed=False,
        manufacturing_released=False,
        scope="Original Library STEP only. Unloaded manual presets. A loaded review retains all holds.",
    )


def _wrap(a):
    return (a + 180) % 360 - 180


def _require(test, message):
    if not test:
        raise core.Unknown(message)


def _specified(w):
    parts = _data()["parts"]
    result = {}
    for axis, key in w.get("blocks", {}).items():
        matches = [sku for sku, item in parts.items() if key in (sku, item["record_id"])]
        _require(len(matches) == 1, "Unknown original control " + key)
        sku = matches[0]
        _require(
            parts[sku]["axis"] == ("translation" if axis in ("x", "y") else axis),
            "Wrong axis for " + sku,
        )
        result[axis] = sku
    return result


def _possible_zeros(sku, slide):
    if slide:
        # LX7-U has one pin pair, along the translation axis, and two opposite taps.
        return (0, 180) if slide == "x" else (90, 270)
    if sku == D0:
        return CARDINAL
    return tuple(range(0, 360, 45))


def _yaw(sku, angle, margin, slide, base):
    """Enumerate real mechanical datums, including the unclocked alternate pin pair."""
    item = _data()["parts"][sku]
    if slide and item["mount"] == "board":
        return
    lo, hi = item["range"]
    if sku in (C1, D1):
        req = dict(axis="yaw", value=angle, base=base)
        options = adjustments.adjustment_map(dict(sku=sku, requirements=req))["settings"]
        for s in options:
            if s["coarse_deg"] not in _possible_zeros(sku, slide):
                continue
            fine = s["fine_deg"]
            if lo + margin <= fine <= hi - margin:
                yield {
                    k: v
                    for k, v in s.items()
                    if k
                    in (
                        "coarse_deg",
                        "fine_deg",
                        "side_port_deg",
                        "lock_hole",
                        "slot_azimuth_deg",
                        "post_clock_deg",
                        "post_pair_deg",
                    )
                }
        return
    for zero in _possible_zeros(sku, slide):
        fine = _wrap(angle - zero)
        if not lo + margin <= fine <= hi - margin:
            continue
        cfg = dict(coarse_deg=zero, fine_deg=fine)
        if sku != D0:
            pair = 0 if zero % 90 == 0 else 135
            cfg.update(post_clock_deg=(zero - pair) % 360, post_pair_deg=pair)
        if sku == INDEX:
            if fine % 1:
                continue
            lower, upper = item["settings"][str(int(fine))]
            cfg.update(lower_hole=lower, upper_hole=upper)
        yield cfg


def _translation(w, axis, delta, clock):
    item = _data()["parts"][LX]
    sign = 1 if clock in (0, 90) else -1
    reading = abs(delta)
    margin = w["reserve"].get(axis, 0)
    lo, hi = item["range"]
    _require(
        lo + margin <= reading <= hi - margin,
        "LX7 needs a single 0..7 mm reading with the requested reserve",
    )
    reverse = delta * sign < 0
    if reverse:
        _require(
            w.get("board_pitch_mm") == PITCH,
            "Reversed LX7 needs the 12.5 mm orthogonal grid and both adjacent sites",
        )
    drive = (clock + (180 if reverse else 0)) % 360
    other = list(w["anchor_mm"])
    other[0 if axis == "x" else 1] += (-sign if reverse else sign) * PITCH
    return dict(
        axis=axis,
        reading_mm=reading,
        reversed=reverse,
        drive_clock_deg=drive,
        carrier_clock_deg=clock,
        turns_from_zero=reading * 2,
        feed_mm_per_turn=Q(1, 2),
        division_mm=Q(1, 4),
        sweep_mm=68,
        adjacent_site_mm=other if reverse else None,
        headroom_mm=[reading - lo, hi - reading],
    )


def _choose(w, settings, active, selected):
    slide = next((k for k in ("x", "y") if k in active), None)
    tilt = selected.get("pitch", UP) if "pitch" in active else None
    pitch = settings["pitch"]
    if tilt:
        margin = w["reserve"].get("pitch", 0)
        lo, hi = _data()["parts"][tilt]["range"]
        _require(lo + margin <= pitch <= hi - margin, tilt + " pitch travel or reserve exceeded")
    # A pitch carrier above an AI21 yaw plate uses its opposite eccentric tap.
    clock = (w["normal_az_deg"] + settings["yaw"] - 90) % 360
    yaw_needed = "yaw" in active
    target = w["target_mm"][2]
    if yaw_needed:
        options = [selected["yaw"]] if "yaw" in selected else [C0, D0, C1, D1]
    else:
        options = [None]
    matches = []
    for sku in options:
        direct = sku in (D0, D1)
        if direct and slide:
            continue
        bases = [(DIRECT, 0)] if direct else [(H12, PITCH)]
        if sku and not direct and not slide:
            bases.append((H25, 25))
        for base, h in bases:
            z = h + PITCH * (bool(slide) + bool(sku)) + (50 if tilt else Q(75, 2))
            if sku:
                angle = (clock - (180 if tilt else 0)) % 360
                choices = _yaw(sku, angle, w["reserve"].get("yaw", 0), slide, base)
            else:
                # Never rotate a board foot into a made-up diagonal bolt pattern.
                choices = (
                    [{}] if clock in (_possible_zeros(None, slide) if slide else CARDINAL) else []
                )
            for datum in choices:
                cost = (abs(z - target), sku in (C1, D1), abs(datum.get("fine_deg", 0)), h)
                matches.append(
                    (
                        cost,
                        dict(
                            slide=slide,
                            yaw=sku,
                            pitch=tilt,
                            base=base,
                            post_mm=h,
                            clock_deg=clock,
                            center_height_mm=z,
                            datum=datum,
                        ),
                    )
                )
    _require(matches, "No compatible Library datum, angle, reserve or mounting interface")
    return min(matches, key=lambda x: x[0])[1]


def sources(config):
    """Which registered poses supply the actual bodies. Never fetch or invent a substitute."""
    slide, yaw, tilt = (config[k] for k in ("slide", "yaw", "pitch"))
    result = {}

    def put(sku, pose="step"):
        result[_data()["parts"][sku]["record_id"]] = pose

    if slide:
        put(LX, "reverse" if config["translation"]["reversed"] else "forward")
    if yaw:
        put(yaw, "mounted" if yaw in (C0, D0) else "step")
    if tilt:
        put(tilt)
    elif yaw not in (C1, D1):
        # Only the registered S5, its screws and the nominal blank come from this
        # loaded reference. Neither AI21 plate is taken from it.
        put(C1)
    if yaw == INDEX:
        # The indexed assembly contains only the two original discs.
        put(C0, "mounted")
    if config["base"] == H25:
        result[POST25] = "step"
    return result


def identities(config):
    """List assembly sources and their exact, transitive BOM. Include review holds."""
    selected = sources(config)
    data = _data()["records"]
    keys = set(selected)
    pending = list(keys)
    while pending:
        for dep in data[pending.pop()]["requires"]:
            if dep not in keys:
                keys.add(dep)
                pending.append(dep)
    rows = []
    for key in sorted(keys):
        pin = data[key]
        row = dict(
            record_id=key,
            revision=pin["revision"],
            status=pin["status"],
            definition_sha256=pin["definition_sha256"],
        )
        if key in selected:
            row.update(pose=selected[key], asset=deepcopy(pin["assets"][selected[key]]))
        rows.append(row)
    return rows


def _block(sku, axis, **values):
    item = _data()["parts"][sku]
    pin = _data()["records"][item["record_id"]]
    return dict(
        id=sku,
        axis=axis,
        record_id=item["record_id"],
        revision=pin["revision"],
        status=pin["status"],
        range=list(item["range"]),
        **values,
    )


def _plan(w, s):
    selected = _specified(w)
    active = set(w["axes"]) | set(selected) | {k for k, v in s.items() if v or w["reserve"].get(k)}
    _require(w["kind"] == "mirror", "Original S5 presets require a registered reflecting payload")
    # A physical blank cannot pass an ellipse larger than its outer diameter.
    # A smaller footprint still needs the actual clear-aperture check.
    incident = mounts.direction(w["incident"])
    reflected = mounts.direction(w["outgoing"])
    cosine = dist(incident, reflected) / 2
    _require(
        float(w["radius_mm"]) <= 12.7 * cosine + 1e-8,
        "Projected ray envelope exceeds the original mirror",
    )
    _require(not w["live"], "Original controls are unloaded manual presets")
    _require(not w["stock_only"], "These review mechanisms are not approved stock assemblies")
    _require(active, "No preset requested. Retain a compatible standard kit")
    _require(not {"x", "y"} <= active, "LX7 translates on one axis. No registered crossed pair")
    if "board_hole_diameter_mm" in w:
        d = core.number(w["board_hole_diameter_mm"])
        _require(6 <= d <= Q(32, 5), "Four nominal M6 sites and 6.4 mm clearance bores required")
    if "board_pitch_mm" in w:
        p = core.number(w["board_pitch_mm"])
        _require(p > 0 and 25 % p == 0, "25 mm square M6 pattern is off this grid")
        if "board_origin_mm" in w:
            o = w["board_origin_mm"]
            mounts.vector(o, 2)
            _require(
                all((a - PITCH - b) % p == 0 for a, b in zip(w["anchor_mm"], o, strict=True)),
                "Four-hole foot does not coincide with the board grid",
            )
    cfg = _choose(w, s, active, selected)
    blocks = []
    if axis := cfg["slide"]:
        clock = cfg["datum"].get("coarse_deg", cfg["clock_deg"])
        trans = _translation(w, axis, s[axis], clock)
        cfg["translation"] = trans
        blocks.append(_block(LX, **trans))
    if yaw := cfg["yaw"]:
        blocks.append(_block(yaw, "yaw", **cfg["datum"]))
    if tilt := cfg["pitch"]:
        blocks.append(
            _block(tilt, "pitch", fine_deg=s["pitch"], pivot_mm=[0, 0, cfg["center_height_mm"]])
        )
    cfg["tilt_deg"] = s["pitch"]
    return cfg, blocks


def solve(wish):
    """Recover the optical demand, then fit only original parts. Never move the goal."""
    w = mounts.exact(wish)
    outcome = dict(state="unknown", placement_allowed=False, manufacturing_released=False)
    core.check(w["format"] in (WISH, mounts.WISH), "Expected a Layer mount wish")
    if "missing" in w:
        return dict(outcome, reason=core.label(w["missing"]))
    try:
        settings = mounts.demand(w)
        outcome["settings"] = settings
        cfg, blocks = _plan(w, settings)
    except core.Unknown as exc:
        return dict(outcome, reason=str(exc), issues=[str(exc)])
    delta = cfg["center_height_mm"] - w["target_mm"][2]
    center = [*w["target_mm"][:2], cfg["center_height_mm"]]
    n = mounts.surface(cfg["clock_deg"] + 90, cfg["tilt_deg"])
    ray = mounts.reflect(mounts.direction(w["incident"]), n)
    core.check(
        dist(ray, w["outgoing"]) < mounts.EPS,
        "Control angle does not recover the reflected direction",
    )
    issues = [
        "S5-21 / nominal D25.4 x 6 mirror interference. Loaded model held for review.",
        "Check lock access, engagement, installed optics and alignment before any placement.",
    ]
    if delta:
        issues.append("Stack height differs from target. Do not move the optical interface.")
    if len(blocks) > 1:
        issues.append(
            "Unqualified stack. Verify the shared pins, screw paths, travel and clearance."
        )
    if cfg["slide"] and cfg["translation"]["reversed"]:
        issues.append("Check both adjacent orthogonal post sites and access to the travel screws.")
    if cfg["slide"] and cfg["yaw"]:
        # M4x30 is from the original post assembly. The head bears 8.4 mm
        # above the L50 foot or 8.1 mm above the UMA seat. LX7-U is 6.5 mm thick.
        depth = 30 - PITCH - (Q(84, 10) if cfg["pitch"] else Q(81, 10))
        cfg["screw_check"] = dict(
            screw="M4x30",
            engagement_path_mm=depth,
            slide_thickness_mm=Q(13, 2),
            projection_below_slide_mm=depth - Q(13, 2),
        )
        issues.append(
            "The original M4x30 extends below LX7-U. Check the fixed base and pins. Do not install."
        )
    if cfg["base"] == H25:
        issues.append("H25 is interface-only. Confirm the alternate post and board screws.")
    if cfg["yaw"] == INDEX:
        issues.append(
            "Index pin and fastening hardware require separate confirmation. Disc STEP only."
        )
    if cfg["pitch"]:
        issues.append("Unload the mirror holder and remove UMA1 before changing pitch.")
    # These are analytical directions only. The Creator measures the actual STEP again.
    return mounts.exact(
        dict(
            outcome,
            state="blocked",
            configuration=cfg,
            blocks=blocks,
            source_records=identities(cfg),
            issues=issues,
            center_mm=center,
            target_mm=w["target_mm"],
            height_error_mm=delta,
            normal=[mounts.rounded(v) for v in n],
            outgoing=[mounts.rounded(v) for v in ray],
            holes_mm=deepcopy(HOLES),
            scope="Review geometry only. Optical target retained, no automatic installation.",
        )
    )
