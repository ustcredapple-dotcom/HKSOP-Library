"""Assembly defaults, pose equivalence and the two actual 1-inch drive parts."""

import json
import subprocess
import sys
import unittest
from collections import Counter
from fractions import Fraction

from hksop_library import catalog, directory

LONG = "custom-motor-h2d1-l-r2"
SHORT = "motor-adapter-m3"
PREFIX = "uma1-r10-mt-am1s5-"


class MirrorMounts(unittest.TestCase):
    def test_complete_seats_take_constraints_first(self):
        for opts, expected in [
            ({}, PREFIX + "45"),
            (dict(actuation="motorized"), PREFIX + "h2-45"),
            (dict(motor_position="front"), PREFIX + "h2-flip-45"),
            (dict(motor_position="rear", surface_deg=0), PREFIX + "h2-0"),
            (dict(diameter_mm=50.8, height_mm=62.5), "uma2-r3-mt-am2s5-45"),
            (dict(diameter_mm=12.7), "adjustable-05-45"),
            (dict(model="LL", motor_position="front"), "uma1-r10-louc1-ll-motor-front-45"),
            (dict(model="DR", actuation="motorized"), "uma1-r10-louc1-dr-motor-45"),
        ]:
            with self.subTest(opts=opts):
                self.assertEqual(directory.mirror_mounts(**opts)[0]["id"], expected)
        self.assertEqual(catalog.select_mounts()[0], "MT-AM1S5")
        self.assertEqual(catalog.select_mounts(diameter_mm=25.4)[0], "MT-AM1S5")
        self.assertEqual(
            catalog.select("mount", None, diameter_mm=25.4), ["LOUC1-DR", "LOUC1-LL", "MT-AM1S5"]
        )
        self.assertEqual(
            catalog.select_mounts(brand="kungshu", diameter_mm=25.4),
            ["LOUC1-LL", "LOUC1-DR"],
        )
        for opts in (
            dict(model="LL", brand="LBTEK"),
            dict(diameter_mm=25.5),
            dict(model="DR", motor_position="front"),
            dict(board="UMA1-R8", model="LL"),
            dict(actuation="manual", motor_position="front"),
            dict(height_mm=62.5, diameter_mm=12.7, thickness_mm=87),
        ):
            self.assertFalse(directory.mirror_mounts(**opts))
        for value in (True, 0, -1, "25.4", float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                directory.mirror_mounts(diameter_mm=value)

    def test_current_mirror_families(self):
        all_seats = []
        for mode in ("manual", "fixed", "motorized"):
            all_seats.extend(directory.mirror_mounts(actuation=mode))
        all_seats.extend(directory.mirror_mounts(role="dichroic"))
        self.assertEqual(len({r["id"] for r in all_seats}), 51)
        for item in all_seats:
            mount = item["mount"]
            self.assertNotIn("supersededBy", item)
            if mount["multifunction"]:
                self.assertEqual(item["layout"]["minimumAlignedMountingHoles"], 4)
                self.assertFalse(item["layout"]["opticalClearApertureVerified"])
                self.assertEqual(
                    item["layout"]["opticalBackfaceBlocking"], item["family"] == "mirror"
                )
            self.assertEqual(mount["multifunction"], item["apertureInch"] in (1, 2))
            if mount["multifunction"]:
                self.assertTrue(mount["board"].startswith(f"UMA{item['apertureInch']}-"))
            self.assertEqual(len(item["layout"]["mountingHoleOffsetsMm"]), 4)
        self.assertEqual(len(directory.search("LL", table="kits")), 9)
        self.assertEqual(len(directory.search("DR", table="kits")), 4)
        self.assertTrue(all("louc1-ll" in r["id"] for r in directory.mirror_mounts(model="LL")))
        self.assertTrue(
            all(r["family"] == "dichroic" for r in directory.mirror_mounts(role="dichroic"))
        )

    def test_one_pair_on_every_current_one_inch_drive_only(self):
        drives = directory.mirror_mounts(diameter_mm=25.4, actuation="motorized")
        registered = {
            r["id"]
            for r in directory.search(table="kits")
            if r.get("actuation") == "motorized" and r.get("apertureInch") == 1
        }
        self.assertEqual({r["id"] for r in drives}, registered)
        self.assertEqual(
            Counter(r["mount"]["model"] for r in drives),
            {"MT-AM1S5": 4, "LOUC1-LL": 4, "LOUC1-DR": 2},
        )
        for r in drives:
            m = r["mount"]
            self.assertEqual(m["driveRodIds"], dict(long=LONG, short=SHORT))
            self.assertEqual(m["driveRodLengthsMm"], dict(long=Fraction("46.731689"), short=11))
            self.assertEqual(
                m["lowRailOffsetMm"], 0 if m["brand"] == "LBTEK" else Fraction("2.711689")
            )
            self.assertEqual(m, directory.lookup(r["id"])["entries"]["records"]["mount"])
            if m["brand"] == "Kungshu" and m["motorPosition"] == "rear":
                self.assertEqual(m["bridgeId"], "ks1-m01-h2d1-r1")
                self.assertEqual(m["supportId"], "ks1-m02-uma1-r1")
                self.assertEqual(m["bridgeYawDeg"], 180 if m["model"] == "LOUC1-DR" else 0)
        for sku, length in ((LONG, Fraction("46.731689")), (SHORT, 11)):
            row = directory.lookup(sku)["entries"]
            ref = row["components"]["driveRod"]
            self.assertEqual(row["records"]["driveRod"], ref)
            self.assertEqual(ref["totalLengthMm"], length)
            self.assertEqual(ref["hexAFmm"], Fraction("1.98"))
            self.assertEqual(ref["thread"], "M3x0.5")
        for r in directory.search(table="kits", include_legacy=True):
            if r["id"] not in registered:
                self.assertNotIn("driveRodIds", r.get("mount", {}))
        drives[0]["mount"]["driveRodIds"].clear()
        self.assertEqual(
            directory.mirror_mounts(actuation="motorized")[0]["mount"]["driveRodIds"]["long"], LONG
        )

    def test_normal_polarity_and_nonzero_centers_survive_selection(self):
        def match(**opts):
            return directory.mirror_mounts(
                diameter_mm=25.4, surface_deg=-135, thickness_mm=6, motor_position="front", **opts
            )

        self.assertEqual([r["id"] for r in match(normal_deg=315)], [PREFIX + "h2-flip-45"])
        (ll,) = match(normal_deg=135)
        self.assertEqual(ll["driveModule"], "LLFrontDrive45")
        self.assertEqual(ll["mount"]["supportId"], "llf1-uma1-r1")
        self.assertFalse(ll["smallOffsetRequiresCompensator"])
        self.assertTrue(ll["apertureReview"]["sectionHitsHolder"])
        self.assertEqual(directory.route(ll["id"], "+X")["output"], "+Y")
        self.assertEqual(directory.route(ll["id"], "+Y")["state"], "blocked")
        for k, d in (("LL", "0.09340593"), ("DR", "-1.80600346"), ("MT-AM1S5", "0.2")):
            item = directory.mirror_mounts(surface_deg=0, model=k)[0]
            self.assertEqual(item["layout"]["opticalCenterMm"]["yMm"], Fraction(d))

    def test_history_is_inspectable_and_not_a_current_candidate(self):
        rows = directory.search(table="kits", include_legacy=True)
        hidden = {r["id"]: r for r in rows if "supersededBy" in r}
        self.assertEqual(len(hidden), 45)
        self.assertFalse({r["id"] for r in directory.search(table="kits")} & hidden.keys())
        for key, row in hidden.items():
            via = row["supersededBy"]
            target = directory.lookup(via["id"])["entries"]["kits"]
            self.assertTrue(target["mount"]["multifunction"])
            self.assertNotIn("supersededBy", target)
            self.assertTrue(via["recheckAnchor"])
            before = row.get("layout", {}).get("opticalFrontNormalDeg")
            if before is not None:
                after = target["layout"]["opticalFrontNormalDeg"]
                self.assertEqual((before - after - via["yawCorrectionDeg"]) % 360, 0)
            self.assertEqual(directory.lookup(key)["entries"]["kits"]["supersededBy"], via)
        for part in ("custom-kungshu-33-dr-m03-r1", "custom-kungshu-34-ll-m03-r1"):
            replacement = directory.lookup(part)["entries"]["components"]["supersededBy"]
            self.assertEqual(replacement["id"], LONG)
            self.assertTrue(replacement["requiresMatchedSupport"])
            self.assertEqual(directory.search(part, table="components")[0]["id"], part)

    def test_cli_model_and_empty_match(self):
        def read(*args):
            cli = [sys.executable, "-B", "-m", "hksop_library", "mirror", *args]
            return json.loads(subprocess.check_output(cli, text=True))

        result = read(
            "--motor-position",
            "front",
            "--model",
            "ll",
            "--diameter-mm",
            "25.4",
            "--surface-deg",
            "45",
        )
        self.assertEqual(result["selected"], "uma1-r10-louc1-ll-motor-front-45")
        self.assertFalse(result["manufacturing_released"])
        self.assertIsNone(read("--model", "LL", "--diameter-mm", "50.8")["selected"])
