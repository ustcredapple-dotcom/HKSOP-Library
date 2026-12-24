import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from hksop_library import engineering as eng
from hksop_library import records

ROOT = Path(__file__).resolve().parents[1] / "engineering"
M = "uma1-r10-mt-am1s5-h2-45"


class Engineering(unittest.TestCase):
    def test_shared_controller(self):
        result = eng.select(ROOT, [M, M], buses=1)
        qty = result["quantities"]
        self.assertEqual(qty["hiwonder-hx-30hm"], 4)
        self.assertEqual(qty["hiwonder-buslinker-v3"], 1)
        self.assertEqual(qty["custom-motor-h2d1-l-r2"], 2)
        self.assertTrue(eng.select(ROOT, [M])["bus_count_required"])
        self.assertFalse(result["manufacturing_released"])

    def test_layout_and_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            station = {"record": M}
            placement = dict(board={"size_mm": [200, 300]}, stations={"M": station}, state="pass")
            part = dict(brand="LBTEK", instance="H", kind="hwp", sku="SAHWP13-325-1200-M",
                        record="waveplate-single-05-m1", status="candidate")
            mount = dict(brand="LBTEK", instance="MMount", kind="mount", sku="MT-AM1S5",
                         status="candidate")
            views = dict(layout={"payload": {"placement": placement}},
                         parts={"payload": [part, mount]})
            (bundle / "result.json").write_text(json.dumps({"design": {"views": views}}))
            out = bundle / "chosen"
            r = eng.select(ROOT, [], bundle=bundle, export=out)
            self.assertEqual(r["board"], placement["board"])
            self.assertIsNone(r["layer_selections"][1]["record"])
            self.assertTrue(r["layer_selections"][0]["supplier"]["url"].startswith("https://"))
            self.assertTrue((out / r["layer_selections"][0]["supplier"]["reference"]["file"]).is_file())
            self.assertIn("candidate", (out / "selections.csv").read_text(encoding="utf-8-sig"))
            with self.assertRaises(ValueError):
                eng.select(ROOT, [M], export=out)
            with self.assertRaises(ValueError):
                eng.select(ROOT, ["not-a-device"])
            with self.assertRaises(ValueError):
                eng.select(ROOT, [M], buses=0)

    def test_binding_and_missing_files(self):
        select = eng.select(ROOT, ["motor-adapter-m3"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            records_in = select["records"]
            doc = dict(format=records.FORMAT, revision="test", records=records_in)
            (root / "library.json").write_text(json.dumps(doc))
            (root / "assets").mkdir()
            ref = records_in[0]["assets"][0]
            (root / "assets" / records.filename(ref)).write_bytes(bytes(ref["bytes"]))
            with self.assertRaises(ValueError):
                eng.select(root, ["motor-adapter-m3"], export=root / "check")
            self.assertFalse((root / "check").exists())

    def test_primary_inventory(self):
        tables = eng._read(ROOT.parent / "hksop_library" / "directory.json")
        rows = records.index(eng._read(ROOT / "library.json"))
        for k, part in tables["components"].items():
            if part["kind"] == "custom":
                self.assertTrue(any(a["role"] == "step" for a in rows[k]["assets"]), k)
                self.assertTrue(any(a["role"] == "drawing" for a in rows[k]["assets"]), k)
        for k in tables["kits"]:
            self.assertEqual(rows[k]["type"], "kit")
        for k in tables["boards"]:
            self.assertTrue(any(a["role"] == "evidence" for a in rows[k]["assets"]), k)

    def test_model_hashes(self):
        doc = eng._read(ROOT / "library.json")
        rows = records.index(doc)
        for row in rows.values():
            self.assertFalse(row["manufacturing_released"])
            refs = {a["sha256"] for a in row["assets"] if a["role"] == "step"}
            if "planning_model" in row["geometry"]:
                model = row["geometry"]["planning_model"]
                self.assertFalse(model["placement_allowed"])
                self.assertNotIn(model["sha256"], refs)
            if "drawing" in row["manufacturing"]:
                self.assertIn(row["manufacturing"]["step_sha256"], refs)
        folder = ROOT / "objectives"
        manifest = eng._read(folder / "manifest.json")
        for item in manifest["modules"].values():
            for file, key in (("module.step", "step_sha256"), ("mapping.json", "mapping_sha256")):
                data = (folder / item["directory"] / file).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), item[key])
