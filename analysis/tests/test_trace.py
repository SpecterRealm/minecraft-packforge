"""Tests for item trace using the tiny fixture snapshot."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graph import SnapshotGraph  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "tiny_snapshot.json"


class TestTrace(unittest.TestCase):
    def setUp(self):
        self.g = SnapshotGraph.from_path(FIXTURE)

    def test_trace_loot_item_is_raw_source(self):
        paths = self.g.trace("test:raw_ore")
        self.assertGreaterEqual(len(paths), 1)
        for p in paths:
            self.assertEqual(p["path"][0], "test:raw_ore")
            self.assertEqual(p["source"], "loot")

    def test_trace_ingot_reaches_ore(self):
        paths = self.g.trace("test:ingot")
        self.assertTrue(any("test:raw_ore" in p["path"] for p in paths))

    def test_trace_block_reaches_ore(self):
        paths = self.g.trace("test:block")
        all_items = {item for p in paths for item in p["path"]}
        self.assertIn("test:ingot", all_items)
        self.assertIn("test:raw_ore", all_items)

    def test_trace_block_terminal_at_ore(self):
        paths = self.g.trace("test:block")
        raws = {p["raw"] for p in paths}
        self.assertIn("test:raw_ore", raws)

    def test_trace_unknown_item_returns_empty(self):
        paths = self.g.trace("test:nonexistent_item_xyz")
        self.assertEqual(paths, [])

    def test_trace_orphan_has_no_path(self):
        paths = self.g.trace("test:orphan")
        for p in paths:
            self.assertIn(p["source"], ("loot", "unknown", "cycle", "recipe_no_ingredients"))


if __name__ == "__main__":
    unittest.main()
