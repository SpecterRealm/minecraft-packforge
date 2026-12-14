import json
import tempfile
import unittest
from pathlib import Path

from layering import DEFAULTS, load_config, raw_items


def table(*names):
    return {"pools": [{"entries": [{"type": "minecraft:item", "name": n} for n in names]}]}


ZOMBIE = {"pools": [
    {"entries": [{"type": "minecraft:item", "name": "minecraft:rotten_flesh"}]},
    {"conditions": [{"condition": "minecraft:killed_by_player"}, {"condition": "minecraft:random_chance_with_enchanted_bonus", "unenchanted_chance": 0.025}],
     "entries": [{"type": "minecraft:item", "name": "minecraft:iron_ingot"}]}]}

ITEMS = {"minecraft:iron_ingot", "minecraft:oak_log", "modded:fake_log", "minecraft:gravel", "minecraft:flint", "minecraft:redstone_ore",
         "minecraft:redstone", "create:mechanical_press", "minecraft:rotten_flesh", "minecraft:stick", "minecraft:oak_leaves",
         "minecraft:dirt", "minecraft:diamond", "minecraft:diamond_ore"}
TAGS = {"minecraft:logs": ["minecraft:oak_log", "modded:fake_log"], "minecraft:leaves": ["minecraft:oak_leaves"],
        "c:ores": ["minecraft:redstone_ore", "minecraft:diamond_ore"]}
SOURCES = {"block": {"minecraft:blocks/gravel": table("minecraft:gravel", "minecraft:flint"),
                     "minecraft:blocks/oak_leaves": table("minecraft:stick"),
                     "minecraft:blocks/redstone_ore": table("minecraft:redstone"),
                     "create:blocks/mechanical_press": table("create:mechanical_press")},
           "entity": {"minecraft:entities/zombie": ZOMBIE},
           "chest": {"minecraft:chests/simple_dungeon": table("minecraft:diamond")}}


class RawTests(unittest.TestCase):
    def raw(self, **over):
        cfg = load_config(None)
        cfg.update(over)
        return raw_items(ITEMS, TAGS, SOURCES, cfg)

    def test_natural_vanilla_items_and_their_drops_are_raw(self):
        r = self.raw()
        for i in ("minecraft:oak_log", "minecraft:dirt", "minecraft:gravel", "minecraft:flint", "minecraft:stick", "minecraft:rotten_flesh"):
            self.assertIn(i, r)

    def test_a_placed_machine_is_not_raw_just_because_it_drops_itself(self):
        self.assertNotIn("create:mechanical_press", self.raw())

    def test_modded_items_are_raw_only_when_the_pack_says_so(self):
        self.assertNotIn("modded:fake_log", self.raw())
        self.assertIn("modded:fake_log", self.raw(namespaces=["minecraft", "modded"]))

    def test_chest_loot_never_counts(self):
        self.assertNotIn("minecraft:diamond", self.raw(ores_generate=True))
        self.assertNotIn("minecraft:diamond", self.raw())

    def test_ores_are_raw_only_when_the_pack_generates_them(self):
        off, on = self.raw(), self.raw(ores_generate=True)
        self.assertNotIn("minecraft:redstone_ore", off)
        self.assertNotIn("minecraft:redstone", off)
        self.assertIn("minecraft:redstone_ore", on)
        self.assertIn("minecraft:redstone", on)

    def test_a_rare_drop_is_not_raw(self):
        r = self.raw()
        self.assertIn("minecraft:rotten_flesh", r)
        self.assertNotIn("minecraft:iron_ingot", r)       # a zombie carries one 2.5% of the time

    def test_exclude_wins(self):
        self.assertNotIn("minecraft:gravel", self.raw(exclude_items=["minecraft:gravel"]))

    def test_config_file_overrides_defaults_and_ignores_bad_values(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "layers.json"
            p.write_text(json.dumps({"ores_generate": True, "namespaces": "oops", "bogus": 1}))
            cfg = load_config(p)
        self.assertTrue(cfg["ores_generate"])
        self.assertEqual(cfg["namespaces"], DEFAULTS["namespaces"])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "layers.json"
            p.write_text(json.dumps({"namespaces": ["ars_nouveau"], "raw_items": ["a:b"]}))
            cfg = load_config(p)
        self.assertEqual(cfg["namespaces"], DEFAULTS["namespaces"] + ["ars_nouveau"])      # added to, not replaced
        self.assertIn("minecraft:dirt", cfg["raw_items"])
        self.assertIn("a:b", cfg["raw_items"])
        self.assertNotIn("bogus", cfg)
        self.assertEqual(load_config(Path("/nonexistent/layers.json")), load_config(None))


if __name__ == "__main__":
    unittest.main()
