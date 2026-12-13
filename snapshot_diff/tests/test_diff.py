"""Unit tests for snapshot diff logic using small fixture dicts."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import (  # noqa: E402
    diff_items,
    diff_recipes,
    diff_tag_registry,
    diff_tags,
    diff_source_kind,
    diff_sources,
    diff_snapshots,
    format_text,
)


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------

SNAP_A = {
    "schema": 3,
    "meta": {"run": "current", "date": "2026-12-01T10:00:00Z", "pack_version": "0.1.0"},
    "items": {
        "minecraft:stone":    {"mod": "minecraft", "stack": 64, "tags": ["#minecraft:stone"]},
        "minecraft:oak_log":  {"mod": "minecraft", "stack": 64, "tags": []},
        "minecraft:iron_ore": {"mod": "minecraft", "stack": 64, "tags": ["#minecraft:iron_ores"]},
    },
    "recipes": {
        "minecraft:stone_slab": {"type": "minecraft:crafting_shaped", "result": {"id": "minecraft:stone_slab"}},
        "minecraft:bread":      {"type": "minecraft:crafting_shaped", "result": {"id": "minecraft:bread"}},
        "minecraft:stick":      {"type": "minecraft:crafting_shaped", "result": {"id": "minecraft:stick"}},
    },
    "tags": {
        "item": {
            "#minecraft:logs":   ["minecraft:oak_log", "minecraft:birch_log"],
            "#minecraft:planks": ["minecraft:oak_planks"],
        },
        "block": {
            "#minecraft:stone": ["minecraft:stone"],
        },
        "fluid": {},
    },
    "sources": {
        "block": {
            "blocks/stone": {"pools": [{"rolls": 1}]},
            "blocks/oak_log": {"pools": [{"rolls": 1}]},
        },
        "entity": {
            "entities/zombie": {"pools": []},
        },
    },
}

SNAP_B = {
    "schema": 3,
    "meta": {"run": "current", "date": "2026-12-02T10:00:00Z", "pack_version": "0.1.1"},
    "items": {
        # minecraft:stone stays identical
        "minecraft:stone":      {"mod": "minecraft", "stack": 64, "tags": ["#minecraft:stone"]},
        # minecraft:oak_log gains a tag (changed)
        "minecraft:oak_log":    {"mod": "minecraft", "stack": 64, "tags": ["#minecraft:logs"]},
        # minecraft:iron_ore removed
        # new item added
        "minecraft:copper_ore": {"mod": "minecraft", "stack": 64, "tags": []},
    },
    "recipes": {
        # stone_slab stays
        "minecraft:stone_slab": {"type": "minecraft:crafting_shaped", "result": {"id": "minecraft:stone_slab"}},
        # bread removed
        # stick gets new result (changed)
        "minecraft:stick":      {"type": "minecraft:crafting_shaped", "result": {"id": "minecraft:stick", "count": 4}},
        # new recipe added
        "minecraft:copper_ingot": {"type": "minecraft:smelting", "result": {"id": "minecraft:copper_ingot"}},
    },
    "tags": {
        "item": {
            # logs gains a member
            "#minecraft:logs":   ["minecraft:oak_log", "minecraft:birch_log", "minecraft:spruce_log"],
            # planks removed
            # new tag
            "#minecraft:ores":   ["minecraft:copper_ore"],
        },
        "block": {
            "#minecraft:stone": ["minecraft:stone"],
        },
        "fluid": {},
    },
    "sources": {
        "block": {
            # stone stays
            "blocks/stone": {"pools": [{"rolls": 1}]},
            # oak_log changed
            "blocks/oak_log": {"pools": [{"rolls": 2}]},
            # new
            "blocks/copper_ore": {"pools": [{"rolls": 1}]},
        },
        "entity": {
            # zombie removed
            # new
            "entities/skeleton": {"pools": []},
        },
    },
}


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------

class TestDiffItems(unittest.TestCase):
    def setUp(self):
        self.d = diff_items(SNAP_A["items"], SNAP_B["items"])

    def test_added(self):
        ids = [e["id"] for e in self.d["added"]]
        self.assertIn("minecraft:copper_ore", ids)
        self.assertEqual(len(self.d["added"]), 1)

    def test_removed(self):
        ids = [e["id"] for e in self.d["removed"]]
        self.assertIn("minecraft:iron_ore", ids)
        self.assertEqual(len(self.d["removed"]), 1)

    def test_changed(self):
        ids = [e["id"] for e in self.d["changed"]]
        self.assertIn("minecraft:oak_log", ids)
        entry = next(e for e in self.d["changed"] if e["id"] == "minecraft:oak_log")
        self.assertIn("tags", entry["changed_fields"])

    def test_unchanged_not_in_changed(self):
        ids = [e["id"] for e in self.d["changed"]]
        self.assertNotIn("minecraft:stone", ids)


class TestDiffRecipes(unittest.TestCase):
    def setUp(self):
        self.d = diff_recipes(SNAP_A["recipes"], SNAP_B["recipes"])

    def test_added(self):
        ids = [e["id"] for e in self.d["added"]]
        self.assertIn("minecraft:copper_ingot", ids)

    def test_removed(self):
        ids = [e["id"] for e in self.d["removed"]]
        self.assertIn("minecraft:bread", ids)

    def test_changed(self):
        ids = [e["id"] for e in self.d["changed"]]
        self.assertIn("minecraft:stick", ids)

    def test_unchanged(self):
        ids = [e["id"] for e in self.d["changed"]]
        self.assertNotIn("minecraft:stone_slab", ids)


class TestDiffTagRegistry(unittest.TestCase):
    def setUp(self):
        self.d = diff_tag_registry(SNAP_A["tags"]["item"], SNAP_B["tags"]["item"])

    def test_added_tag(self):
        tags = [e["tag"] for e in self.d["added"]]
        self.assertIn("#minecraft:ores", tags)

    def test_removed_tag(self):
        tags = [e["tag"] for e in self.d["removed"]]
        self.assertIn("#minecraft:planks", tags)

    def test_changed_members(self):
        tags = [e["tag"] for e in self.d["changed"]]
        self.assertIn("#minecraft:logs", tags)
        entry = next(e for e in self.d["changed"] if e["tag"] == "#minecraft:logs")
        self.assertIn("minecraft:spruce_log", entry["members_added"])
        self.assertEqual(entry["members_removed"], [])


class TestDiffTags(unittest.TestCase):
    def test_all_registries_present(self):
        d = diff_tags(SNAP_A["tags"], SNAP_B["tags"])
        self.assertIn("item", d)
        self.assertIn("block", d)
        self.assertIn("fluid", d)

    def test_block_no_change(self):
        d = diff_tags(SNAP_A["tags"], SNAP_B["tags"])
        bd = d["block"]
        self.assertEqual(bd["added"], [])
        self.assertEqual(bd["removed"], [])
        self.assertEqual(bd["changed"], [])


class TestDiffSources(unittest.TestCase):
    def setUp(self):
        self.d = diff_sources(SNAP_A["sources"], SNAP_B["sources"])

    def test_block_added(self):
        self.assertIn("blocks/copper_ore", self.d["block"]["added"])

    def test_block_changed(self):
        self.assertIn("blocks/oak_log", self.d["block"]["changed"])

    def test_entity_added(self):
        self.assertIn("entities/skeleton", self.d["entity"]["added"])

    def test_entity_removed(self):
        self.assertIn("entities/zombie", self.d["entity"]["removed"])


class TestDiffSnapshots(unittest.TestCase):
    def test_top_level_keys(self):
        d = diff_snapshots(SNAP_A, SNAP_B)
        for key in ("meta", "items", "recipes", "tags", "sources"):
            self.assertIn(key, d)

    def test_meta_preserved(self):
        d = diff_snapshots(SNAP_A, SNAP_B)
        self.assertEqual(d["meta"]["a"]["pack_version"], "0.1.0")
        self.assertEqual(d["meta"]["b"]["pack_version"], "0.1.1")


class TestFormatText(unittest.TestCase):
    def test_produces_string(self):
        d = diff_snapshots(SNAP_A, SNAP_B)
        out = format_text(d, label="test run")
        self.assertIsInstance(out, str)
        self.assertIn("=== test run ===", out)

    def test_shows_added_item(self):
        d = diff_snapshots(SNAP_A, SNAP_B)
        out = format_text(d)
        self.assertIn("minecraft:copper_ore", out)

    def test_shows_removed_recipe(self):
        d = diff_snapshots(SNAP_A, SNAP_B)
        out = format_text(d)
        self.assertIn("minecraft:bread", out)

    def test_no_change_label_when_identical(self):
        d = diff_snapshots(SNAP_A, SNAP_A)
        out = format_text(d)
        self.assertIn("no change", out)


if __name__ == "__main__":
    unittest.main()
