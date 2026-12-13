"""Tests for orphan detection using the tiny fixture snapshot."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graph import SnapshotGraph  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "tiny_snapshot.json"


class TestOrphans(unittest.TestCase):
    def setUp(self):
        self.g = SnapshotGraph.from_path(FIXTURE)

    def test_recipe_outputs(self):
        self.assertIn("test:ingot", self.g.recipe_outputs)
        self.assertIn("test:block", self.g.recipe_outputs)
        self.assertNotIn("test:raw_ore", self.g.recipe_outputs)
        self.assertNotIn("test:orphan", self.g.recipe_outputs)

    def test_loot_drops(self):
        self.assertIn("test:raw_ore", self.g.loot_drops)
        self.assertNotIn("test:ingot", self.g.loot_drops)
        self.assertNotIn("test:orphan", self.g.loot_drops)

    def test_orphan_detected(self):
        ids = [o["id"] for o in self.g.orphans()]
        self.assertIn("test:orphan", ids)

    def test_non_orphans_excluded(self):
        ids = [o["id"] for o in self.g.orphans()]
        self.assertNotIn("test:raw_ore", ids)
        self.assertNotIn("test:ingot", ids)
        self.assertNotIn("test:block", ids)

    def test_start_items_excluded(self):
        ids = [o["id"] for o in self.g.orphans(start_items={"test:orphan"})]
        self.assertNotIn("test:orphan", ids)

    def test_orphan_has_expected_fields(self):
        orphans = self.g.orphans()
        orphan = next(o for o in orphans if o["id"] == "test:orphan")
        self.assertEqual(orphan["mod"], "test")
        self.assertIsInstance(orphan["tags"], list)


if __name__ == "__main__":
    unittest.main()
