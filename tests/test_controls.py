"""Registered mechanics with no external STEP pack or geometry kernel."""

import math
import unittest
from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hksop_language import api, core

from hksop_library import controls as c
from hksop_library import mounts, review


def wish(az=0, pitch=0, x=0, y=0, z=62.5, datum=0, **args):
    incident = [-v for v in mounts.surface(az + 90 - 35, 0)]
    normal = mounts.surface(az + 90, pitch)
    data = dict(
        format=c.WISH,
        project_sha256="a" * 64,
        station="M",
        kind="mirror",
        reference="custom",
        anchor_mm=[100, 100],
        target_mm=[100 + x, 100 + y, z],
        normal_az_deg=90 + datum,
        incident=incident,
        outgoing=mounts.reflect(incident, normal),
        axes=[],
        reserve={},
        radius_mm=1.5,
        stock_only=False,
        live=False,
        board_pitch_mm=12.5,
        board_origin_mm=[12.5] * 2,
    )
    return mounts.exact(dict(data, **args))


class Original(unittest.TestCase):
    def test_ambiguous_common_is_not_a_confirmed_hit_or_clearance(self):
        check = review.intersection_issue
        self.assertIsNone(check("A", "B", 0, 0))
        self.assertIsNone(check("A", "B", 0.54705939, 0.54705938))
        self.assertEqual(check("A", "B", 0, 2.238), "order_dependent")
        self.assertEqual(check("A", "B", 1.01e-6, 0.99e-6), "order_dependent")
        self.assertEqual(check("A", "B", 2.0, 4.0), "order_dependent")
        self.assertEqual(check("S5-29", "S5-12", 0, 0), "unstable_in_original_s5")
        self.assertEqual(check("M/S5-15", "M/S5-16", 0, 0), "unstable_in_original_s5")
        self.assertIsNone(check("M/S5-15", "N/S5-16", 1, 1))
        with self.assertRaisesRegex(ValueError, "volume"):
            check("A", "B", math.nan, 0)

    def test_pins(self):
        data = mounts.catalog()
        self.assertEqual(set(data["blocks"]), {c.C0, c.D0, c.C1, c.D1, c.L50, c.UP, c.LX, c.INDEX})
        self.assertEqual(data["blocks"][c.INDEX]["revision"], "R2-M1")
        self.assertFalse(data["placement_allowed"])
        for key, row in data["blocks"].items():
            control = {"translation": "x"}.get(row["axis"], row["axis"])
            for value in (row["record_id"], key):
                r = mounts.solve(wish(blocks={control: value}))
                self.assertEqual([k["id"] for k in r["blocks"]], [key])
                self.assertFalse(r["placement_allowed"] or r["manufacturing_released"])
                self.assertEqual(r["state"], "blocked")
                self.assertIn(row["record_id"], {s["record_id"] for s in r["source_records"]})
        data["blocks"][c.LX]["range"][1] = 8
        self.assertEqual(mounts.catalog()["blocks"][c.LX]["range"], [0, 7])

    def test_travel_and_reversal(self):
        for delta in (-7, -4.5, 2, 7):
            p = mounts.solve(wish(x=delta))
            (item,) = p["blocks"]
            self.assertEqual(item["turns_from_zero"], abs(delta) * 2)
            self.assertEqual(item["reversed"], delta < 0)
            self.assertEqual(item["adjacent_site_mm"], [87.5, 100] if delta < 0 else None)
            self.assertEqual(p["center_mm"], [100 + delta, 100, 62.5])
        p = mounts.solve(wish(az=90, datum=90, y=5))
        self.assertEqual(p["configuration"]["translation"]["drive_clock_deg"], 90)

    def test_clocking_and_discrete_indices(self):
        for a in range(-10, 11):
            row = mounts.solve(wish(az=a, blocks=dict(yaw=c.INDEX)))["blocks"][0]
            self.assertEqual(11 * row["lower_hole"] - 10 * row["upper_hole"], a)
        for sku, z in ((c.C1, 62.5), (c.D1, 50)):
            for clock in range(0, 360, 45):
                for d in (-22.5, -10, 0, 7, 22.5):
                    angle = clock + d
                    p = mounts.solve(wish(az=angle, z=z, blocks=dict(yaw=sku)))
                    (b,) = p["blocks"]
                    self.assertAlmostEqual((b["coarse_deg"] + b["fine_deg"] - angle) % 360, 0)
                    self.assertLessEqual(abs(b["fine_deg"]), 22.5)
                    if sku == c.C1:
                        self.assertEqual(
                            (b["post_clock_deg"] + b["post_pair_deg"]) % 360, b["coarse_deg"]
                        )
                    else:
                        self.assertEqual(b["lock_hole"], f"M4-{b['coarse_deg'] // 45 + 1}")

    def test_yaw_and_pitch_select_physical_base(self):
        for z, sku in ((50, c.D0), (62.5, c.C0), (75, c.C0)):
            p = mounts.solve(wish(az=3.5, z=z))
            self.assertEqual((p["blocks"][0]["id"], p["height_error_mm"]), (sku, 0))
        for a in [-22.5, 22.5]:
            p = mounts.solve(wish(pitch=a))
            self.assertEqual(p["blocks"][0]["id"], c.UP)
            self.assertAlmostEqual(p["normal"][2], math.sin(math.radians(a)))
        pair = mounts.solve(wish(az=2.5, pitch=-1.5))
        self.assertEqual([r["id"] for r in pair["blocks"]], [c.D0, c.UP])
        self.assertEqual(pair["height_error_mm"], 0)

    def test_three_originals_preserve_wrong_height_and_direction(self):
        raw = wish(az=2.5, pitch=-1.5, x=-4.25)
        r = mounts.solve(raw)
        self.assertEqual([b["id"] for b in r["blocks"]], [c.LX, c.C0, c.UP])
        self.assertEqual(r["center_mm"], [95.75, 100, 87.5])
        self.assertEqual(r["target_mm"], raw["target_mm"])
        self.assertEqual(r["height_error_mm"], 25)
        self.assertEqual(r["configuration"]["screw_check"]["projection_below_slide_mm"], Q(13, 5))
        self.assertLess(math.dist(r["outgoing"], raw["outgoing"]), 1e-8)
        self.assertEqual(r["state"], "blocked")
        self.assertNotIn(c.D1, {q["id"] for q in r["blocks"]})

    def test_do_not_swap_for_fake_or_incompatible_parts(self):
        for w in (
            wish(),
            wish(x=8),
            wish(x=1, y=2),
            wish(x=0.25, reserve={"x": 0.5}),
            wish(az=3.5, blocks=dict(yaw=c.INDEX)),
            wish(az=12, blocks=dict(yaw=c.C0)),
            wish(az=23, blocks=dict(yaw=c.D0)),
            wish(pitch=10.01, blocks=dict(pitch=c.L50)),
            wish(x=-4, board_pitch_mm=25, board_origin_mm=[12.5, 12.5]),
            wish(x=3, board_hole_diameter_mm=7),
            wish(az=3, live=True),
            wish(az=3, stock_only=True),
            wish(az=3, x=2, blocks=dict(yaw=c.D1)),
            wish(x=3, blocks=dict(x="SlideX7")),
            wish(az=3, blocks=dict(yaw="Turn10")),
            wish(pitch=3, blocks=dict(pitch="Tilt8")),
            wish(az=3, blocks=dict(yaw=c.LX)),
            wish(az=3, board_origin_mm=[1, 1]),
            wish(az=3, board_pitch_mm=10),
            wish(az=0, pitch=22.5001),
            wish(x=4, az=45, datum=45),
        ):
            with self.subTest(w=w):
                self.assertEqual(mounts.solve(w)["state"], "unknown")
        with self.assertRaises(ValueError):
            mounts.legacy_solve(wish(x=3))

    def test_review_does_not_trust_a_stored_result(self):
        w = wish(x=-4.25, az=2.5, pitch=-1.5)
        doc = review.document(w, "r", dict(file=review.STEP, sha256="0" * 64, bytes=1))
        self.assertEqual(review.validate(doc), doc)
        self.assertTrue(
            all(v["satisfied"] for v in api.run("trace", doc["mapping"])["comparisons"])
        )
        for key, value in (
            ("placement_allowed", True),
            ("step", dict(doc["step"], file="../bad.step")),
            ("solution", dict(doc["solution"], height_error_mm=0)),
            ("manufacturing_released", True),
        ):
            with self.assertRaises(ValueError):
                review.validate(dict(doc, **{key: value}))
        altered = deepcopy(doc)
        altered["solution"]["blocks"][0]["reading_mm"] += Q(1, 4)
        with self.assertRaises(ValueError):
            review.validate(altered)

    def test_unconfigured_missing_or_wrong_library(self):
        with TemporaryDirectory() as tmp, patch.dict("os.environ", {"HKSOP_HOME": tmp}, clear=True):
            with self.assertRaises(core.Unknown):
                review.attached()
            d = Path(tmp)
            (d / "assets").mkdir()
            (d / "library.json").write_text("{}")
            with self.assertRaises(ValueError):
                review.assets(mounts.solve(wish(x=3)), d)
            (d / "library.path").write_text(str(d))
            self.assertEqual(review.attached(), d)
