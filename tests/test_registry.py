"""Keep the executable illustrations and the published mapping index in sync."""

import re
import unittest
from pathlib import Path

from hksop_library.models import MODELS

LANGUAGE = Path(__file__).resolve().parents[1] / "docs"


class LanguageFoundations(unittest.TestCase):
    def test_optical_dictionary_covers_registry(self):
        text = (LANGUAGE / "maps.zh-CN.md").read_text(encoding="utf-8")
        indexed = set(re.findall(r"`([^\n`]+)`", text))
        for model in MODELS.values():
            with self.subTest(model=model.ID):
                self.assertIn(model.ID, indexed)
                self.assertFalse(set(model.OPS) - indexed)
