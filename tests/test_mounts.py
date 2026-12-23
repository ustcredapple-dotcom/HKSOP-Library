"""Original, deterministic board data. No external device pack or CAD kernel."""

import math
import unittest
from copy import deepcopy
from fractions import Fraction

from hksop_language import api, core, matrix

from hksop_library import module, mounts


def request(yaw=0, pitch=0, **changes):
    a, p = map(math.radians, (yaw - 45, pitch))
    n = [math.cos(a) * math.cos(p), math.sin(a) * math.cos(p), math.sin(p)]
    fields = dict(
        format=mounts.WISH,
        project_sha256="a" * 64,
        reference="custom",
        station="M",
        kind="mirror",
        normal_az_deg=-45,
        anchor_mm=[100, 100],
        target_mm=[100, 100, 62.5],
        incident=[0, 1, 0],
        outgoing=[-2 * n[0] * n[1], 1 - 2 * n[1] ** 2, -2 * n[2] * n[1]],
        radius_mm=1.5,
        axes=[],
        live=False,
        stock_only=False,
        reserve={},
    )
    return mounts.exact({**fields, **changes})


def mapping(w):
    r = mounts.legacy_recipe(w)
    doc = matrix.document(r["mapping"])
    doc["meta"].update(
        module=dict(format=module.FORMAT, id=doc["id"], revision="1", evidence="nominal"),
        layout=r["layout"],
        manufacturing_released=False,
        step=dict(file="module.step", bytes=1, sha256="0" * 64),
    )
    return dict(document=doc, models=[])


class Mounts(unittest.TestCase):
    def test_board_bore_uses_declared_mounting_interface(self):
        for diameter in (6, 6.4, 6.6):
            w = request(board_hole_diameter_mm=diameter)
            self.assertEqual(mounts.legacy_solve(w)["state"], "candidate")
        for diameter in (5, 7):
            w = request(board_hole_diameter_mm=diameter)
            self.assertEqual(mounts.legacy_solve(w)["state"], "unknown")
            with self.assertRaises(core.Unknown):
                mounts.legacy_recipe(w)

    def test_all_stacks_have_contiguous_datums(self):
        for mask in range(16):
            axes = [k for j, k in enumerate(("x", "y", "yaw", "pitch")) if mask & 2**j]
            r = mounts.legacy_solve(request(axes=axes))
            self.assertEqual(r["state"], "candidate")
            chain = r["blocks"]
            self.assertEqual([b["axis"] for b in chain if "axis" in b], axes)
            self.assertEqual(chain[0]["bottom"], "Board")
            self.assertEqual(chain[-1]["top"], "OpticalSurface")
            self.assertEqual(sum(t["height_mm"] for t in chain), Fraction(125, 2))
            self.assertTrue(all(a["top"] == b["bottom"] for a, b in zip(chain, chain[1:])))
            self.assertFalse(r["manufacturing_released"])

    def test_inverse_forward_and_linear_feed_are_consistent(self):
        w = request(2.5, -1.5, target_mm=[95.75, 104.75, 62.5], reserve={"x": 2.75})
        solution = mounts.legacy_solve(w)
        self.assertEqual(solution["settings"], dict(x=-4.25, y=4.75, yaw=2.5, pitch=-1.5))
        self.assertLess(math.dist(solution["outgoing"], w["outgoing"]), 1e-8)
        self.assertEqual(solution["center_mm"], w["target_mm"])
        for item in solution["blocks"]:
            if "axis" not in item:
                continue
            driver = item["drive"]
            linear = driver["turns"] * driver["pitch_mm_per_turn"]
            if item["axis"] in ("x", "y"):
                self.assertEqual(item["setting"], linear)
            else:
                sign = 1 if item["axis"] == "yaw" else -1
                angle = math.degrees(math.atan(sign * linear / 12))
                self.assertAlmostEqual(angle, float(item["setting"]), places=7)

    def test_only_required_axes_including_reserved_motion(self):
        r = mounts.legacy_solve(request(reserve={"pitch": 1}, blocks={"y": "SlideY7"}))
        self.assertEqual(
            [t["id"] for t in r["blocks"]], ["Foot50", "SlideY7", "Trunnion", "Tilt8", "Front25"]
        )
        self.assertTrue(mounts.legacy_catalog()["blocked"])

    def test_unavailable_solutions_fail_closed(self):
        for w in [
            request(10.1),
            request(pitch=-8.1),
            request(normal_az_deg=135),
            request(outgoing=[0, 1, 0]),
            request(target_mm=[92, 100, 62.5]),
            request(target_mm=[100, 100, 32]),
            request(reserve={"y": 7.1}),
            request(2, 3, target_mm=[104, 107, 62.5], reserve={"y": 0.1}),
            request(live=True),
            request(stock_only=True),
            request(radius_mm=9),
            request(kind="pbs"),
            request(kind="lens"),
            request(blocks={"x": "LX7"}),
            *(request(blocks={"yaw": k}) for k in mounts.legacy_catalog()["blocked"]),
        ]:
            with self.subTest(case=w):
                r = mounts.legacy_solve(w)
                self.assertEqual(r["state"], "unknown")
                self.assertNotIn("blocks", r)
                with self.assertRaises(core.Unknown):
                    mounts.legacy_recipe(w)

    def test_bad_datums_and_units_are_rejected(self):
        for changes in (
            {"axes": ["roll"]},
            {"axes": ["x", "x"]},
            {"reserve": {"pitch": -1}},
            {"normal_az_deg": True},
            {"live": 1},
            {"project_sha256": "missing"},
            {"incident": [1, 1, 0]},
            {"target_mm": [0, 0]},
            {"radius_mm": 0},
        ):
            with self.assertRaises(ValueError):
                mounts.legacy_solve(request(**changes))

    def test_mapping_validates_source_settings_and_port_direction(self):
        w = request(-1, 2, target_mm=[105, 100, 75])
        original = mapping(w)
        self.assertEqual(module.validate(original), original)
        response = api.run("trace", original["document"])
        self.assertEqual([c["satisfied"] for c in response["comparisons"]], [True] * 3)
        for path, value in [
            (("meta", "mount", "solution", "settings", "x"), 4),
            (("meta", "mount", "solution", "blocks", 1, "id"), "other"),
            (("meta", "mount", "wish", "station"), "foreign"),
            (("meta", "mount", "wish_sha256"), "0" * 64),
            (("meta", "layout", "ports", "I", "direction"), [1, 0, 0]),
            (("meta", "module", "evidence"), "measured"),
            (("meta", "layout", "holes_mm", 0), [15, 15]),
            (("constraints", 0, "rhs"), 0),
        ]:
            mod = deepcopy(original)
            item = mod["document"]
            for key in path[:-1]:
                item = item[key]
            item[path[-1]] = value
            with self.assertRaises(ValueError):
                module.validate(mod)

    def test_transmission_and_vertical_singularity(self):
        r = mounts.legacy_solve(
            request(kind="lens", incident=[1, 0, 0], outgoing=[1, 0, 0], normal_az_deg=180)
        )
        self.assertEqual(r["blocks"][-1]["id"], "Blank25")
        self.assertIn("chief ray", r["transfer"])
        r = mounts.legacy_solve(request(incident=[0, 0, -1], outgoing=[0, 0, 1]))
        self.assertEqual(r["state"], "unknown")

    def test_interface_mismatch_and_project_binding(self):
        from unittest.mock import patch

        w = request(axes=["x"])
        with patch.dict(mounts.LEGACY_BLOCKS["x"], top="other"):
            with self.assertRaisesRegex(ValueError, "interface"):
                mounts.legacy_solve(w)
        self.assertEqual(mounts.fingerprint(w), mounts.fingerprint(dict(reversed(list(w.items())))))
        self.assertNotEqual(mounts.fingerprint(w), mounts.fingerprint(dict(w, station="M2")))
