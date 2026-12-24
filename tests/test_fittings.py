"""Every new position binds to one physical item and remains review-only."""

import copy
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from hksop_library import engineering, fittings, kit_files

ROOT = Path(__file__).resolve().parents[1] / "engineering"
M = "uma1-r10-mt-am1s5-h2-45"


class Fittings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs, _ = kit_files.select(ROOT, [])
        cls.plans, _ = fittings.read(ROOT, cls.docs)

    def test_all(self):
        self.assertEqual(len(self.plans), 302)
        for k, p in self.plans.items():
            available = kit_files.labels(self.docs[k], {})
            names = fittings.names(self.docs[k], p, available)
            info, _ = fittings.totals(self.docs[k], p, names)
            self.assertEqual(info["existing"] + info["added"] + info["pending"], info["expected"])
            self.assertEqual(info["pending"], sum(p["pending"].values()))
            self.assertFalse(p["manufacturing_released"])

    def test_motor_slots(self):
        total = Counter()
        for k, p in self.plans.items():
            d = p["steps"].get("drive")
            if not d:
                continue
            total["kits"] += 1
            self.assertEqual(d["status"], "review", k)
            self.assertFalse(d["manufacturing_released"])
            if k.startswith("uma1-r10-"):
                self.assertEqual(p["pending"], {})
            for motor in d["motors"].values():
                total["motors"] += 1
                self.assertTrue(motor["slots"])
                self.assertEqual(motor["drive"]["hex_endpoint_change_mm"], 0)
                for slot in motor["slots"]:
                    total["slots"] += 1
                    self.assertGreater(slot["slot_length_mm"], slot["slot_width_mm"])
                    self.assertGreater(slot["edge_web_mm"], 0)
                    self.assertTrue(slot.get("moved_screw") or slot.get("screw") in p["bom"])
                for pair in motor["contacts"]:
                    self.assertLessEqual(pair["outside_thread_mm3"], 1e-6)
                    self.assertFalse(pair["blocked"])
        self.assertEqual(total, dict(kits=63, motors=136, slots=288))

    def test_corruption(self):
        d = self.docs[M]
        p = copy.deepcopy(self.plans[M])
        p["added"].append(p["added"][0])
        with self.assertRaises(ValueError):
            fittings.validate(p, d, p["bom"])

    def test_reviewed_seats(self):
        plates = screws = reliefs = 0
        for key, plan in self.plans.items():
            for req in plan["added"]:
                if req["category"] == "holder" and "肩距" in req["note"]:
                    # All 28 frozen pilot axes here point up from the plate.
                    self.assertGreater(req["axis"][2], 0.99999, key)
                    plates += 1
            drive = plan["steps"].get("drive") or {}
            for motor in drive.get("motors", {}).values():
                for slot in motor["slots"]:
                    part = plan["changes"][slot["part"]]["id"]
                    if part in ("custom-motor-h2d2-b-r4", "custom-lc2m-b-r1"):
                        self.assertEqual(slot["clamp_mm"], 5.0)
                        self.assertEqual(slot["local_seat_z_mm"], -0.5)
                        screws += 1
                    if "side_relief" in slot:
                        relief = slot["side_relief"]
                        self.assertGreater(relief["head_clearance_mm"], 0.55)
                        self.assertEqual(plan["changes"][relief["part"]]["id"], "custom-lc2m-s-r1")
                        reliefs += 1
        self.assertEqual((plates, screws, reliefs), (28, 44, 3))

    def test_design_export(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp) / "example"
            r = engineering.select(ROOT, [M], export=folder)
            self.assertEqual(len(r["fittings"]["changes"][M]), 3)
            for change in r["fittings"]["changes"][M]:
                self.assertEqual(kit_files.digest(folder / change["file"]), change["sha256"])
            self.assertTrue((folder / "HX1" / "HX1-drive-and-slots.pdf").exists())
