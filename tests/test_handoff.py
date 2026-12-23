"""Work orders are bound to one original project and one station."""

import unittest
from copy import deepcopy

from test_controls import wish

from hksop_library import controls, handoff, review


class Exchange(unittest.TestCase):
    def setUp(self):
        self.w = wish(az=2.5, pitch=-1.5, x=-4.25, z=87.5)
        self.other = dict(
            format=controls.WISH,
            project_sha256=self.w["project_sha256"],
            station="../port",
            kind="camera",
            missing="Unknown seat",
        )
        self.batch = handoff.batch(self.w["project_sha256"], {"M": self.w, "../port": self.other})
        self.doc = review.document(
            self.w, "fixture", dict(file=review.STEP, bytes=1, sha256="a" * 64)
        )

    def test_exact_coverage_including_unsupported_and_no_paths(self):
        answer = handoff.receipt(
            self.batch,
            {
                "M": handoff.outcome(self.w, report=self.doc, solid_count=66),
                "../port": handoff.outcome(self.other),
            },
        )
        self.assertEqual(handoff.check_receipt(self.batch, answer, {"M": self.doc}), answer)
        self.assertEqual(answer["jobs"]["../port"]["state"], "needs_design")
        self.assertTrue(all("/" not in k for k in handoff.names(self.other)))
        self.assertEqual(answer["jobs"]["M"]["controls"], [controls.LX, controls.C0, controls.UP])
        for bad in (
            dict(installed=True),
            dict(manufacturing_released=True),
            dict(controls=[]),
            dict(model="foreign.step"),
            dict(station="X"),
        ):
            changed = deepcopy(answer)
            changed["jobs"]["M"].update(bad)
            with self.assertRaises(ValueError):
                handoff.check_receipt(self.batch, changed, {"M": self.doc})
        with self.assertRaises(ValueError):
            handoff.check_receipt(self.batch, answer, {})
        del answer["jobs"]["../port"]
        with self.assertRaises(ValueError):
            handoff.check_receipt(self.batch, answer, {"M": self.doc})

    def test_project_slot_and_policy(self):
        with self.assertRaises(ValueError):
            handoff.batch("f" * 64, {"M": self.w})
        with self.assertRaises(ValueError):
            handoff.batch("a" * 64, {"X": self.w})
        with self.assertRaises(ValueError):
            handoff.validate(dict(self.batch, policy="override"))
        with self.assertRaises(ValueError):
            handoff.outcome(dict(self.w, station="Other"), report=self.doc, solid_count=66)

    def test_reject_oversized_footprint(self):
        large = dict(self.w, radius_mm=13)
        self.assertIn("Projected", controls.solve(large)["reason"])
        self.assertEqual(handoff.outcome(large)["state"], "needs_design")
