"""Keep procurement evidence separate from the optical and installation checks."""

import json
import subprocess
import sys
import unittest
from fractions import Fraction

from hksop_library import directory


class MirrorDrive(unittest.TestCase):
    def test_current_five_configurations_and_both_poses_only(self):
        expected = {
            f"uma1-r10-{suffix}-{angle}"
            for suffix in (
                "mt-am1s5-h2", "mt-am1s5-h2-flip", "louc1-ll-motor",
                "louc1-ll-motor-front", "louc1-dr-motor",
            )
            for angle in (0, 45)
        }
        for table in ("kits", "records"):
            with_drive = {
                r["id"] for r in directory.search(table=table, include_legacy=True)
                if "motorDrive" in r.get("mount", {})
            }
            self.assertEqual(with_drive, expected)
        rows = directory.mirror_mounts(diameter_mm=25.4, actuation="motorized")
        self.assertEqual({r["id"] for r in rows}, expected)
        for row in rows:
            with self.subTest(kit=row["id"]):
                mount = row["mount"]
                drive = mount["motorDrive"]
                self.assertEqual(mount["boardId"], "custom-uma1-r10")
                self.assertEqual(drive["motorCount"], 2)
                self.assertEqual(drive["motorId"], "hiwonder-hx-30hm")
                self.assertEqual(drive["controllerId"], "hiwonder-buslinker-v3")
                self.assertEqual(drive["controllerAllocation"], "per_bus")
                self.assertEqual(drive["selectionBasis"], "design_confirmed")
                self.assertEqual(drive["motorBracketProcess"], "3d_printing")
                for field in ("loadedValidation", "opticalCalibration"):
                    self.assertEqual(drive[field], "unknown")
                result = directory.lookup(row["id"])
                self.assertFalse(result["manufacturing_released"])
                for table in ("records", "kits"):
                    self.assertEqual(result["entries"][table]["mount"], mount)

    def test_searchable_bus_components_and_separate_voltage_limits(self):
        def part(query, expected_id):
            matches = {r["id"] for r in directory.search(query, table="components")}
            self.assertIn(expected_id, matches)
            rows = directory.lookup(expected_id)["entries"]
            for key, value in rows["components"].items():
                self.assertEqual(rows["records"][key], value)
            return rows["components"]

        motor = part("HX-30HM", "hiwonder-hx-30hm")
        board = part("BusLinker", "hiwonder-buslinker-v3")
        self.assertEqual(board["testedServoId"], "hiwonder-hx-30hm")
        self.assertEqual(motor["testedControllerId"], "hiwonder-buslinker-v3")
        self.assertEqual(board["testedBaud"], motor["manufacturerSpecs"]["factoryBaud"])
        self.assertTrue(board["uniqueIdsPerBus"])
        self.assertEqual(board["validatedCapacity"], "unknown")
        self.assertEqual(board["manufacturerSpecs"]["boardInputVoltageV"], [5, 14])
        self.assertEqual(motor["manufacturerSpecs"]["operatingVoltageV"], [9, Fraction("12.6")])
        self.assertEqual(directory.lookup("encoder-servo")["entries"]["components"]["model"], "")

    def test_rod_drawing_is_not_as_built_material(self):
        for name, axis, material in (
            ("custom-motor-h2d1-l-r2", "low", "316L"),
            ("motor-adapter-m3", "high", "6061"),
        ):
            data = directory.lookup(name)["entries"]
            spec = data["components"]["oneInchDrive"]
            self.assertEqual(data["records"]["oneInchDrive"], spec)
            self.assertEqual(spec["quantity"], 1)
            self.assertEqual(spec["originalAxis"], axis)
            self.assertEqual(spec["drawing"]["material"], material)
            self.assertEqual(spec["asBuiltMaterial"], "unknown")

    def test_cli_uses_physical_board_and_separate_controller(self):
        result = json.loads(subprocess.check_output([
            sys.executable, "-B", "-m", "hksop_library", "mirror", "--actuation", "motorized",
            "--diameter-mm", "25.4", "--surface-deg", "45",
        ], text=True))
        self.assertEqual(result["selected"], "uma1-r10-mt-am1s5-h2-45")
        self.assertFalse(result["manufacturing_released"])
        self.assertEqual(len(result["candidates"]), 5)
        for item in result["candidates"]:
            self.assertEqual(item["mount"]["board"], "UMA1-R10")
            drive = item["mount"]["motorDrive"]
            self.assertEqual(drive["controllerId"], "hiwonder-buslinker-v3")
