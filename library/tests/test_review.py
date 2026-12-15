import unittest

from library import review


class T(unittest.TestCase):
    def test_layers_follow_the_chain(self):
        rec = {"h:wooden": {"type": "minecraft:crafting_shaped", "key": {"I": {"item": "minecraft:oak_log"}, "G": {"item": "minecraft:glass"}},
                            "pattern": ["IGI"], "result": {"id": "h:wooden_gen"}},
               "h:stone": {"type": "minecraft:crafting_shaped", "key": {"I": {"item": "minecraft:cobblestone"}, "C": {"item": "h:wooden_gen"}},
                           "pattern": ["ICI"], "result": {"id": "h:stone_gen"}}}
        got = review.layers(rec, {"minecraft:oak_log": 0, "minecraft:glass": 2, "minecraft:cobblestone": 1}, {})
        self.assertEqual(got, {"h:wooden_gen": 3, "h:stone_gen": 4})

    def test_links(self):
        rec = {"h:a": {"type": "x", "ingredients": [{"item": "create:shaft"}, {"item": "minecraft:stone"}, {"item": "create:cog"}], "result": {"id": "h:a"}}}
        self.assertEqual(review.links(rec, "h", {"create", "mekanism", "minecraft"}, {}), [("create", 2)])


if __name__ == "__main__":
    unittest.main()
