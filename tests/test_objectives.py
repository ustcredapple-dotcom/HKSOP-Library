"""Public objective references and their offline, forward-only examples."""

import unittest
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hksop_language import core

from hksop_library import directory, module, objectives, records


class Objectives(unittest.TestCase):
    def test_public_metadata_only(self):
        text = files("hksop_library").joinpath("objectives.json").read_text(encoding="utf-8")
        for private in ("file:", "/users/", "/volumes/", ".step", ".stp", ".pdf", ".png"):
            self.assertNotIn(private, text.lower())

    def test_sales_and_assembly_ids(self):
        sales = directory.search(table="objectives")
        self.assertEqual(len(sales), 471)
        self.assertEqual(Counter(r["id"].split("_")[0] for r in sales), {"EO": 358, "TL": 113})
        self.assertEqual(len({r["id"] for r in sales}), len(sales))
        self.assertEqual(len({(r["brand"], r["model"]) for r in sales}), len(sales))
        found = directory.search("43-904", table="objectives")
        self.assertEqual([r["id"] for r in found], ["EO_43_904"])
        statuses = Counter((bool(r.get("assembly")), r["status"]) for r in sales)
        expected = {(False, "blocked"): 16, (True, "blocked"): 52, (True, "reference"): 403}
        self.assertEqual(statuses, expected)
        index = objectives.index()
        for row in sales:
            key = row["id"]
            self.assertEqual(row["model"], index[key]["model"])
            self.assertEqual(row["status"], index[key]["status"])
            if row.get("assembly"):
                self.assertEqual(row["assembly"], "ASM_" + key)
                self.assertEqual(index[row["assembly"]]["type"], "kit")
            else:
                self.assertNotIn("ASM_" + key, index)

    def test_native_records_and_replays(self):
        index = objectives.index()
        self.assertEqual(len(index), 952)
        self.assertEqual(sum(k.startswith("AD_") for k in index), 24)
        self.assertEqual({k for k in index if k.startswith("P3_")}, {"P3_MT_AM1T", "P3_MT_AM2T"})
        outputs = {}
        layouts = 0
        for key, record in index.items():
            with self.subTest(key=key):
                records.validate(record)
                self.assertEqual(record["id"], key)
                self.assertIs(record["geometry"]["placementAllowed"], False)
                self.assertIs(record["manufacturing_released"], False)
                if layout := record["geometry"].get("layout"):
                    module.validate_layout(directory.request(key)["document"], layout)
                    layouts += 1
                self.assertEqual(directory.lookup(key)["entries"]["objectives"], record)
                demo = directory.demonstrate(key)
                self.assertIs(demo["manufacturing_released"], False)
                self.assertTrue(demo["result"]["inside_domain_and_windows"])
                outputs[key] = demo["result"]["outputs"]["O"]
        self.assertEqual(layouts, 936)
        for key in index:
            if key.startswith("ASM_"):
                self.assertEqual(outputs[key], outputs[key[4:]], key)
                interfaces = index[key]["interfaces"]
                self.assertEqual(interfaces["actuator"]["quantity"], 3)
                self.assertEqual(interfaces["actuator"]["model"], "PTP09D")
                self.assertEqual(index[key]["status"], index[key[4:]]["status"])
        self.assertEqual(outputs["TL_RMS10X"]["da"], Fraction(-473, 9))
        self.assertEqual(outputs["EO_55_402"]["extent"], 20)
        self.assertEqual(outputs["EO_16_086"], {"minimum": 0, "maximum": 40})
        self.assertEqual(outputs["EO_19_498"]["marginNA"], Fraction(37, 100))
        self.assertEqual(outputs["AD_RMS_SM1"]["margin"], Fraction(468, 25))
        self.assertEqual(outputs["P3_MT_AM1T"]["piston"], Fraction(3, 2))
        self.assertNotEqual(outputs["P3_MT_AM1T"]["slopeY"], outputs["P3_MT_AM2T"]["slopeY"])

    def test_pack_identity_and_pair_integrity(self):
        key = "ASM_TL_RMS10X"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "mounted/TL_RMS10X/module"
            folder.mkdir(parents=True)
            step = folder / module.STEP_NAME
            step.write_bytes(b"ISO-10303-21;\nHEADER;\nEND-ISO-10303-21;")
            req = directory.request(key)
            req["document"]["meta"].update(
                module=dict(format=module.FORMAT, id=key, revision="R1", evidence="nominal"),
                layout=objectives.lookup(key)["geometry"]["layout"],
                step=module.step_info(step),
            )
            mapping = folder / module.MAP_NAME
            raw = core.dumps(req).encode()
            mapping.write_bytes(raw)
            line = f"{sha256(raw).hexdigest()}  {mapping.relative_to(root).as_posix()}\n".encode()
            manifest = root / "SHA256SUMS.txt"
            manifest.write_bytes(line)
            with self.assertRaisesRegex(ValueError, "pack revision"):
                objectives.read(root, key)
            with patch.dict(objectives._data(), mappings_sha256=sha256(line).hexdigest()):
                self.assertEqual(objectives.read(root, key), module.read(folder))
                mapping.write_bytes(raw + b" ")
                with self.assertRaisesRegex(ValueError, "mapping digest"):
                    objectives.read(root, key)
                mapping.write_bytes(raw)
                step.write_bytes(step.read_bytes() + b"\n")
                with self.assertRaisesRegex(ValueError, "STEP binding"):
                    objectives.read(root, key)
            with self.assertRaises(core.Unknown):
                objectives.read(root, "EO_59_934")

    def test_no_mutable_cache_or_invented_models(self):
        key = "TL_RMS10X"
        objectives.index()[key]["geometry"]["placementAllowed"] = True
        self.assertIs(objectives.index()[key]["geometry"]["placementAllowed"], False)
        directory.lookup(key)["entries"]["objectives"]["physics"].clear()
        self.assertTrue(directory.lookup(key)["entries"]["objectives"]["physics"])
        directory.request(key)["document"]["maps"].clear()
        self.assertTrue(directory.request(key)["document"]["maps"])
        for name in (key, "ASM_" + key, "AD_RMS_SM1", "P3_MT_AM2T"):
            with self.assertRaises(core.Unknown):
                directory.request(name, "solve")
        for name in ("ASM_EO_59_934", "TL_NO_SUCH_OBJECTIVE"):
            with self.assertRaises(core.Unknown):
                directory.lookup(name)
            with self.assertRaises(core.Unknown):
                directory.request(name)
