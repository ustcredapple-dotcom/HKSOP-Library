"""Every teaching request must be replayable without reading a private pack."""

import unittest
from pathlib import Path

from hksop_language import core

from hksop_library import directory, module

MIRROR = "motor-1-45-flip-3dp-r1"


class Directory(unittest.TestCase):
    def test_indices_do_not_become_inventory(self):
        stats = directory.summary()
        self.assertEqual(stats["directory"], dict(boards=33, components=560, records=298, kits=352))
        self.assertEqual(stats["kit_tiers"], {"1": 144, "2": 75})
        self.assertEqual(stats["selection_lbtek"], 89)
        self.assertEqual(stats["selection_skus"], 92)
        self.assertEqual(stats["families"], 28)
        self.assertFalse(stats["manufacturing_released"])
        for filename in ["directory", "families", "ideal", "teaching"]:
            text = (
                (Path(__file__).parents[1] / "hksop_library" / (filename + ".json"))
                .read_text()
                .lower()
            )
            for term in (
                "http:",
                "https:",
                "file:",
                ".step",
                ".stp",
                ".dxf",
                ".png",
                ".pdf",
                "sourceurl",
                "cloudreference",
            ):
                self.assertNotIn(term, text)

    def test_nominal_mounts_keep_distinct_optical_and_mechanical_datums(self):
        def kit(k):
            return directory.lookup(k)["entries"]["kits"]

        self.assertEqual(directory.summary()["kits_with_holes"], 252)
        primary = [r for r in directory.search(table="kits") if r.get("tier") == 1]
        self.assertEqual(
            sum(bool(r.get("layout", {}).get("mountingHoleOffsetsMm")) for r in primary), 137
        )
        for k in (MIRROR, "uma1-r8-mt-am1s5-45"):
            part = kit(k)
            layout = part["layout"]
            self.assertEqual(part["opticalAxisHeightMm"], 62.5)
            self.assertEqual(layout["opticalCenterMm"], {"xMm": 0, "yMm": 0})
            holes = {(h["xMm"], h["yMm"]) for h in layout["mountingHoleOffsetsMm"]}
            self.assertEqual(holes, {(x, y) for x in (-12.5, 12.5) for y in (-12.5, 12.5)})
            self.assertTrue(layout["placementAllowed"])
            layout["mountingHoleOffsetsMm"].clear()
            self.assertEqual(len(kit(k)["layout"]["mountingHoleOffsetsMm"]), 4)
        self.assertEqual(
            str(kit("fiber-coupling-mft-rear-r3")["layout"]["opticalCenterMm"]["yMm"]), "191/20"
        )
        self.assertFalse(kit("uvfc46-uma1-r1")["layout"]["placementAllowed"])
        self.assertEqual(
            kit("waveplate-motorized-yxra40-r1")["opticalSlots"][0]["clearApertureMm"], 8
        )

    def test_optical_axes_can_differ_from_the_mechanical_reference(self):
        cubes = [
            r["layout"]
            for r in directory.search(table="kits")
            if r.get("layout", {}).get("opticalType") == "pbs"
        ]
        self.assertTrue(all("pbsDiagonalAngleLocalDeg" in c for c in cubes))
        self.assertTrue(
            any((c["pbsDiagonalAngleLocalDeg"] - c["opticalSurfaceAngleDeg"]) % 180 for c in cubes)
        )
        kit = directory.lookup("compact-beam-dump-bd1-r2")["entries"]["kits"]
        self.assertEqual(kit["layout"]["opticalGeometryEvidence"]["incomingAxis"], [1, 0, 0])

    def test_all_projections_and_replays_including_legacy(self):
        rows = directory.search(table="kits", include_legacy=True)
        names = {r["id"] for r in rows if "teaching" in directory.lookup(r["id"])["entries"]}
        self.assertEqual(len(names), 183)
        self.assertEqual(len(names), directory.summary()["teaching_cases"])
        self.assertTrue({r["id"] for r in rows if r.get("tier") == 1} <= names)
        for name in names:
            with self.subTest(name=name):
                item = directory.lookup(name)["entries"]
                self.assertIn("family", item)
                self.assertFalse(item["teaching"]["calibrated"])
                check = directory.demonstrate(name)
                self.assertTrue(check["result"]["inside_domain_and_windows"])
                solved = directory.demonstrate(name, "solve")
                self.assertEqual(solved["result"]["targets"], "pass")
                replay = solved["result"]["replay"]
                self.assertTrue(replay["inside_domain_and_windows"])
                self.assertTrue(
                    all(r["satisfied"] for r in replay["comparisons"] if r["use"] == "target")
                )
                self.assertFalse(solved["manufacturing_released"])

    def test_ideal_and_tg(self):
        names = [x["id"] for x in directory.search(table="records") if x.get("ideal")]
        self.assertEqual(len(names), 23)
        for k in names:
            self.assertTrue(directory.demonstrate(k)["result"]["inside_domain_and_windows"])
        self.assertIn("ideal-delay", [x["id"] for x in directory.search(field="tg")])
        t = directory.demonstrate("ideal-delay")["result"]["outputs"]["O"]["tg"]
        self.assertAlmostEqual(float(t), 6.6712819, places=6)

    def test_never_imply_valid_transmission_from_back(self):
        self.assertEqual(directory.route(MIRROR, "+Y")["output"], "+X")
        self.assertEqual(directory.route(MIRROR, "+X")["state"], "blocked")
        self.assertEqual(directory.route(MIRROR, "+Z")["state"], "unknown")
        self.assertEqual(directory.route("not-a-mirror", "+X")["state"], "unknown")
        d = directory.request(MIRROR)
        d["document"]["maps"].clear()
        self.assertTrue(directory.request(MIRROR)["document"]["maps"])

    def test_protect_declared_ports(self):
        doc = directory.request(MIRROR)["document"]
        port = dict(offset_mm=[0, 0], direction=[1, 0])
        data = dict(height_mm=75, size_mm=[40, 40], motorized=1, ports={"I": port, "O": port})
        module.validate_layout(doc, data)
        for bad in (
            dict(ports={"I": port}),
            dict(height_mm=0),
            dict(motorized=True),
            dict(holes_mm=[[21, 0]]),
            dict(holes_mm=[[0, 0], [0, 0]]),
        ):
            with self.assertRaises(ValueError):
                module.validate_layout(doc, data | bad)

    def test_directory_only_has_no_model(self):
        with self.assertRaises(core.Unknown):
            directory.request("unregistered")
