import unittest

from generators import build, crafting_cost

TIERS = [{"id": "g:one", "modifier": 1}, {"id": "g:two", "modifier": 2}, {"id": "g:big", "modifier": 64}]
RECIPES = {
    "g:blockgen/a": {"type": "cobblegengalore:blockgen", "result": {"id": "m:cobble", "count": 1},
                     "left": {"Name": "minecraft:water"}, "right": {"Name": "minecraft:lava"}},
    "g:blockgen/b": {"type": "cobblegengalore:blockgen", "result": {"id": "m:x", "count": 3}, "speed": 2,
                     "left": {"Name": "minecraft:water"}, "modifier": {"Name": "m:y"}, "right": {"Name": "minecraft:lava"}},
    "g:crafting/two": {"type": "minecraft:crafting_shaped", "pattern": ["RRR", "G G"], "key": {"R": {"tag": "c:ingots/iron"}, "G": {"item": "minecraft:glass"}},
                       "result": {"id": "g:two"}},
}


class GenTests(unittest.TestCase):
    def test_rate_is_count_times_modifier_times_speed_per_second_capped_at_a_stack(self):
        v = build(RECIPES, TIERS)
        a, b = v["rows"][0], v["rows"][1]
        self.assertEqual(a["rates"], [1, 2, 64])          # 1 item x modifier, 64 capped
        self.assertEqual(b["rates"], [6, 12, 64])         # 3 x 1 x 2, then capped
        self.assertEqual(b["needs"], ["minecraft:water", "m:y", "minecraft:lava"])

    def test_slower_cycle_scales_rate(self):
        self.assertEqual(build(RECIPES, TIERS, tick_rate=40)["rows"][0]["rates"][:2], [0.5, 1.0])

    def test_tier_cost_comes_from_its_crafting_recipe(self):
        cols = build(RECIPES, TIERS, emc={"g:two": 770})["tiers"]
        self.assertEqual(cols[1]["cost"], [{"what": "#c:ingots/iron", "count": 3}, {"what": "minecraft:glass", "count": 2}])
        self.assertEqual(cols[1]["emc"], 770)

    def test_cost_of_shapeless(self):
        self.assertEqual(crafting_cost({"ingredients": [{"item": "a"}, {"item": "a"}]}), [{"what": "a", "count": 2}])


if __name__ == "__main__":
    unittest.main()
