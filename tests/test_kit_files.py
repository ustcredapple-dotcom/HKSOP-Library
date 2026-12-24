import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hksop_library import kit_files

ROOT = Path(__file__).resolve().parents[1] / "engineering"


class Poses(unittest.TestCase):
    def test_coverage_and_links(self):
        directory = json.loads((ROOT.parent / "hksop_library/directory.json").read_text())
        rows = json.loads((ROOT / "library.json").read_text())["records"]
        targets = {
            r["id"]: r["geometry"]["planning_model"]["source_sha256"]
            for r in rows
            if r["id"] in directory["kits"] and "planning_model" in r["geometry"]
        }
        self.assertEqual(len(targets), 302)
        docs, sources = kit_files.select(ROOT, [])
        self.assertEqual(set(docs), set(targets))
        for key, doc in docs.items():
            self.assertEqual(targets[key], doc["source_sha256"])
            missing = set(doc["unmapped"]) - set(map(int, doc["substitutions"]))
            bindings = kit_files.labels(doc, {})
            got = [i for i in bindings.values() if i is not None]
            self.assertEqual(len(got), len(set(got)))
            self.assertEqual(set(got) | set(doc["unmapped"]), set(range(len(doc["targets"]))))
            self.assertFalse(set(got) & missing)
            self.assertTrue(set(map(int, doc["substitutions"])) <= set(doc["unmapped"]))
        with (
            TemporaryDirectory() as folder,
            patch("socket.getaddrinfo", side_effect=AssertionError),
        ):
            files, errors = kit_files.resolve(ROOT, sources, Path(folder) / "cache", offline=True)
            expected = {k for k, v in sources.items() if v["kind"] in ("vendor", "supplied")}
            self.assertEqual(set(errors), expected)
            self.assertEqual(set(files), set(sources) - expected)
            self.assertFalse((Path(folder) / "cache").exists())

    def test_unknown_id(self):
        with self.assertRaises(ValueError):
            kit_files.select(ROOT, ["../../tmp"])

    def test_servo_block(self):
        kits, _ = kit_files.select(ROOT, ["uma1-r10-mt-am1s5-h2-45"])
        subs = next(iter(kits.values()))["substitutions"]
        self.assertEqual(len(subs), 2)
        self.assertTrue(all(a["bracket_fit"] == "blocked" for a in subs.values()))
