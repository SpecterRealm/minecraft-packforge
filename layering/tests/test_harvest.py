import unittest

from layering import harvest as h
from layering.depth import compute_depths


class T(unittest.TestCase):
    def setUp(self):
        self.block_tags = {"minecraft:mineable/pickaxe": ["minecraft:stone", "minecraft:cobblestone", "minecraft:iron_ore"],
                           "minecraft:needs_stone_tool": ["minecraft:iron_ore"]}
        self.requires = {"minecraft:stone": True, "minecraft:cobblestone": True, "minecraft:iron_ore": True, "minecraft:dirt": False}
        self.loot = {"minecraft:cobblestone": [{"kind": "block", "source": "minecraft:stone", "note": ""},
                                               {"kind": "block", "source": "minecraft:cobblestone", "note": "self"}],
                     "minecraft:raw_iron": [{"kind": "block", "source": "minecraft:iron_ore", "note": ""}],
                     "minecraft:dirt": [{"kind": "block", "source": "minecraft:dirt", "note": "self"}],
                     "minecraft:bone": [{"kind": "entity", "source": "minecraft:skeleton", "note": ""}]}
        tags = {"minecraft:pickaxes": ["minecraft:wooden_pickaxe", "minecraft:stone_pickaxe"]}
        self.tools = h.tools_for(tags, {"minecraft:wooden_pickaxe": 0, "minecraft:stone_pickaxe": 1})

    def test_level(self):
        self.assertEqual(h.tool_level("Tool[rules=[Rule[blocks=NamedSet(TagKey[minecraft:block / minecraft:incorrect_for_iron_tool])"), 2)
        self.assertEqual(h.tool_level("incorrect_for_gold_tool"), 0)
        self.assertIsNone(h.tool_level(""))

    def test_gated_items(self):
        raw = {"minecraft:cobblestone", "minecraft:raw_iron", "minecraft:dirt", "minecraft:bone", "minecraft:oak_log",
               "minecraft:stone", "minecraft:iron_ore"}
        recs, gated = h.recipes(raw, {"minecraft:cobblestone", "minecraft:dirt"}, self.requires, self.block_tags, self.loot, self.tools)
        self.assertEqual(gated, {"minecraft:cobblestone", "minecraft:raw_iron"})
        iron = next(r for r in recs if r["result"]["id"] == "minecraft:raw_iron")
        self.assertEqual(iron["ingredients"], [[{"item": "minecraft:stone_pickaxe"}]])

    def test_block_not_in_the_world_is_no_way_round(self):
        loot = {"minecraft:andesite": [{"kind": "block", "source": "occultism:otherstone_natural", "note": ""},
                                       {"kind": "block", "source": "minecraft:andesite", "note": "self"}]}
        req = {"minecraft:andesite": True, "occultism:otherstone_natural": False}
        tags = {"minecraft:mineable/pickaxe": ["minecraft:andesite"]}
        _, gated = h.recipes({"minecraft:andesite"}, {"minecraft:andesite"}, req, tags, loot, self.tools)
        self.assertEqual(gated, {"minecraft:andesite"})

    def test_stone_pickaxe_needs_a_wooden_one_first(self):
        raw = {"minecraft:cobblestone", "minecraft:oak_planks", "minecraft:stick", "minecraft:stone"}
        recs, gated = h.recipes(raw, {"minecraft:cobblestone"}, self.requires, self.block_tags, self.loot, self.tools)
        craft = [{"type": "minecraft:crafting_shaped", "ingredients": ["minecraft:oak_planks", "minecraft:stick"], "result": {"id": "minecraft:wooden_pickaxe"}},
                 {"type": "minecraft:crafting_shaped", "ingredients": ["minecraft:cobblestone", "minecraft:stick"], "result": {"id": "minecraft:stone_pickaxe"}}]
        d = compute_depths(craft + recs, {}, raw - gated)
        self.assertEqual((d["minecraft:wooden_pickaxe"], d["minecraft:cobblestone"], d["minecraft:stone_pickaxe"]), (1, 2, 3))


if __name__ == "__main__":
    unittest.main()
