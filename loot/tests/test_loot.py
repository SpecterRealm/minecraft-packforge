import unittest

from loot import index, natural

TABLES = {
    "m:blocks/gravel": {"type": "minecraft:block", "pools": [{"rolls": 1, "entries": [{"type": "minecraft:alternatives", "children": [
        {"type": "minecraft:item", "name": "m:gravel", "conditions": [{"condition": "minecraft:match_tool", "predicate": {"enchantments": "minecraft:silk_touch"}}]},
        {"type": "minecraft:item", "name": "m:flint", "conditions": [{"condition": "minecraft:table_bonus", "chances": [0.1, 0.14]}]},
        {"type": "minecraft:item", "name": "m:gravel"}]}]}]},
    "m:entities/zombie": {"type": "minecraft:entity", "pools": [
        {"rolls": 1, "entries": [{"type": "minecraft:item", "name": "m:flesh", "functions": [{"function": "minecraft:set_count", "count": {"min": 0, "max": 2, "type": "minecraft:uniform"}}]}]},
        {"rolls": 1, "entries": [{"type": "minecraft:item", "name": "m:iron"}, {"type": "minecraft:item", "name": "m:carrot"}, {"type": "minecraft:item", "name": "m:potato"}],
         "conditions": [{"condition": "minecraft:random_chance", "chance": 0.025}]}]},
    "m:chests/dungeon": {"type": "minecraft:chest", "pools": [{"rolls": {"min": 1, "max": 3}, "entries": [
        {"type": "minecraft:item", "name": "m:saddle", "weight": 20}, {"type": "minecraft:item", "name": "m:apple", "weight": 15},
        {"type": "minecraft:loot_table", "value": "m:chests/extra", "weight": 5}]}]},
    "m:chests/extra": {"type": "minecraft:chest", "pools": [{"rolls": 1, "entries": [{"type": "minecraft:item", "name": "m:gem"}]}]},
}


class LootTests(unittest.TestCase):
    def setUp(self):
        self.ix = index(TABLES)

    def test_block_source_and_self_drop(self):
        g = self.ix["m:gravel"]
        self.assertTrue(all(e["kind"] == "block" and e["source"] == "m:gravel" for e in g))
        self.assertEqual({e["note"] for e in g}, {"self"})
        self.assertEqual(natural(g), [])

    def test_table_bonus_chance(self):
        f = self.ix["m:flint"][0]
        self.assertEqual((f["kind"], f["chance"]), ("block", 0.1))

    def test_entity_counts_and_pool_conditions(self):
        flesh = self.ix["m:flesh"][0]
        self.assertEqual((flesh["kind"], flesh["source"], flesh["min"], flesh["max"]), ("entity", "m:zombie", 0.0, 2.0))
        self.assertAlmostEqual(self.ix["m:iron"][0]["chance"], 0.025 / 3, places=3)

    def test_chest_weights_and_nested_table(self):
        saddle = self.ix["m:saddle"][0]
        self.assertEqual(saddle["kind"], "chest")
        self.assertAlmostEqual(saddle["chance"], 20 / 40 * 2, places=3)        # weight share x average 2 rolls
        self.assertIn("m:chests/dungeon", {e["source"] for e in self.ix["m:gem"]})      # the nested table is followed


if __name__ == "__main__":
    unittest.main()


class TrimTests(unittest.TestCase):
    TABLE = {"type": "minecraft:chest", "random_sequence": "x", "pools": [
        {"rolls": 1, "entries": [{"type": "minecraft:item", "name": "m:a"}, {"type": "minecraft:item", "name": "m:b"}]},
        {"rolls": 1, "entries": [{"type": "minecraft:alternatives", "children": [{"type": "minecraft:item", "name": "m:a"}]}]}]}

    def test_trim_removes_entries_empty_groups_and_empty_pools(self):
        from loot import trim
        t = trim(self.TABLE, {"m:a"})
        self.assertEqual(t["pools"], [{"rolls": 1, "entries": [{"type": "minecraft:item", "name": "m:b"}]}])
        self.assertEqual(t["random_sequence"], "x")
        self.assertEqual(len(self.TABLE["pools"]), 2)                      # the original is untouched

    def test_override_files_use_the_datapack_path(self):
        from loot import override_files
        f = override_files({"m:chests/c": self.TABLE}, {"m:chests/c": {"remove": ["m:a"]}, "m:chests/none": {"remove": ["m:a"]}, "m:chests/c2": {"remove": []}})
        self.assertEqual(list(f), ["kubejs/data/m/loot_table/chests/c.json"])

    def test_modifiers_list_mentions(self):
        import json, tempfile
        from pathlib import Path
        from loot import modifiers
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "lootmods.json"
            p.write_text(json.dumps({"data": {"files": {
                "m:loot_modifiers/x.json": json.dumps({"type": "neoforge:add_table", "table": "m:chests/extra",
                                                       "conditions": [{"condition": "neoforge:loot_table_id", "loot_table_id": "minecraft:chests/simple_dungeon"}]}),
                "neoforge:loot_modifiers/global_loot_modifiers.json": "{}"}}}))
            m = modifiers(p)
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0]["type"], "neoforge:add_table")
        self.assertIn("minecraft:chests/simple_dungeon", m[0]["mentions"])
