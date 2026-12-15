import unittest
from collections import defaultdict

from edits.check import Pack, check


def shaped(result, **key):
    return {"type": "minecraft:crafting_shaped", "pattern": ["".join(key)], "key": key, "result": {"id": result}}


def pack(recipes, layers, tags=None, given=()):
    by_result = defaultdict(list)
    for rid, r in recipes.items():
        by_result[r["result"]["id"]].append(rid)
    return Pack(dict(recipes), by_result, dict(layers), tags or {}, set(given),
                lambda i: i.split(":")[1].replace("_", " ").title())


class Check(unittest.TestCase):
    def setUp(self):
        self.recipes = {"m:stick": shaped("m:stick", A={"item": "m:planks"})}
        self.layers = {"m:planks": 0, "m:stick": 1, "m:gem": 0}
        self.tags = {"c:gems": ["m:gem"], "c:pickaxes": ["m:pickaxe", "m:iron_pickaxe"]}

    def run_check(self, recipe, rid=None, recipes=None, layers=None):
        return check(recipe, rid, pack(recipes or self.recipes, layers or self.layers, self.tags, given={"m:planks", "m:gem"}))

    def test_normal_recipe_has_no_problems(self):
        self.assertEqual(self.run_check(shaped("m:pickaxe", A={"tag": "c:gems"}, B={"item": "m:stick"})), [])

    def test_result_as_its_own_input(self):
        got = self.run_check(shaped("m:pickaxe", A={"tag": "c:gems"}, B={"item": "m:pickaxe"}))
        self.assertEqual([(p["level"], p["code"]) for p in got], [("block", "needs_itself")])
        self.assertIn("Pickaxe needs a Pickaxe", got[0]["text"])
        self.assertEqual(got[0]["items"], ["m:pickaxe"])

    def test_self_use_is_fine_when_another_recipe_makes_the_first(self):
        recipes = {**self.recipes, "m:pick_easy": shaped("m:pickaxe", A={"tag": "c:gems"}, B={"item": "m:stick"})}
        got = self.run_check(shaped("m:pickaxe", A={"item": "m:pickaxe"}, B={"item": "m:gem"}), recipes=recipes)
        self.assertEqual([(p["level"], p["code"]) for p in got], [("loop", "needs_itself")])
        self.assertIn("m:pick_easy", got[0]["text"])

    def test_replacing_the_only_recipe_with_a_self_loop_is_blocked(self):
        recipes = {**self.recipes, "m:pick": shaped("m:pickaxe", A={"tag": "c:gems"}, B={"item": "m:stick"})}
        got = self.run_check(shaped("m:pickaxe", A={"item": "m:pickaxe"}), rid="m:pick", recipes=recipes)
        self.assertEqual([p["level"] for p in got], ["block"])

    def test_result_through_a_tag(self):
        got = self.run_check({"type": "minecraft:crafting_shapeless", "ingredients": [{"tag": "c:pickaxes"}, {"item": "m:gem"}],
                              "result": {"id": "m:pickaxe"}})
        self.assertEqual([p["code"] for p in got], ["needs_itself"])
        self.assertIn("#c:pickaxes", got[0]["text"])

    def test_two_recipe_loop(self):
        recipes = {**self.recipes, "m:widget": shaped("m:widget", A={"item": "m:gear"})}
        got = self.run_check(shaped("m:gear", A={"item": "m:widget"}), recipes=recipes)
        self.assertEqual([(p["level"], p["code"]) for p in got], [("block", "loop_through")])
        self.assertEqual(got[0]["items"], ["m:widget", "m:gear"])
        self.assertIn("Gear needs Widget, and the only ways to make Widget need Gear", got[0]["text"])

    def test_loop_with_old_layers_from_the_edited_recipe(self):
        # gear used to be made from planks (so it and widget have layers); the edit makes it need widget instead
        recipes = {**self.recipes, "m:widget": shaped("m:widget", A={"item": "m:gear"}),
                   "m:gear": shaped("m:gear", A={"item": "m:planks"})}
        layers = {**self.layers, "m:gear": 1, "m:widget": 2}
        got = self.run_check(shaped("m:gear", A={"item": "m:widget"}), rid="m:gear", recipes=recipes, layers=layers)
        self.assertEqual([p["code"] for p in got], ["loop_through"])

    def test_block_and_ingot_pair_is_not_a_loop(self):
        # ingot <- block <- ingot, but the ingot is also smelted from ore, so the pair is harmless
        recipes = {**self.recipes, "m:block": shaped("m:block", A={"item": "m:ingot"}),
                   "m:ingot_from_ore": {"type": "minecraft:smelting", "ingredient": {"item": "m:gem"}, "result": {"id": "m:ingot"}}}
        layers = {**self.layers, "m:ingot": 1, "m:block": 2}
        self.assertEqual(self.run_check(shaped("m:ingot", A={"item": "m:block"}), recipes=recipes, layers=layers), [])

    def test_alternative_that_is_fine_is_not_a_loop(self):
        recipes = {**self.recipes, "m:widget": shaped("m:widget", A={"item": "m:gear"})}
        recipe = {"type": "minecraft:crafting_shapeless", "ingredients": [[{"item": "m:widget"}, {"item": "m:stick"}]],
                  "result": {"id": "m:gear"}}
        self.assertEqual(self.run_check(recipe, recipes=recipes), [])

    def test_unobtainable_input(self):
        got = self.run_check(shaped("m:pickaxe", A={"item": "m:unobtainium"}, B={"item": "m:stick"}))
        self.assertEqual([(p["level"], p["code"], p["items"]) for p in got], [("warn", "unobtainable", ["m:unobtainium"])])
        self.assertIn("Nothing in the pack makes or gives Unobtainium", got[0]["text"])

    def test_edited_recipes_old_version_does_not_make_its_own_input(self):
        # m:dust's only recipe is the one being edited into something that now takes m:dust
        recipes = {**self.recipes, "m:dust": shaped("m:dust", A={"item": "m:planks"})}
        layers = {**self.layers, "m:dust": 1}
        got = self.run_check(shaped("m:paste", A={"item": "m:dust"}), rid="m:dust", recipes=recipes, layers=layers)
        self.assertEqual([p["code"] for p in got], ["unobtainable"])

    def test_sieve_mesh_counts_as_an_input(self):
        sieve = {"type": "exdeorum:sieve", "ingredient": {"item": "m:planks"}, "mesh": {"item": "m:flint"},
                 "result": {"id": "m:flint"}}
        self.assertEqual([p["code"] for p in self.run_check(sieve)], ["needs_itself"])


if __name__ == "__main__":
    unittest.main()


class SameAs(unittest.TestCase):
    def setUp(self):
        self.r = {"type": "minecraft:crafting_shaped", "pattern": ["AAA", " B ", " B "], "key": {"A": {"tag": "c:gems"}, "B": {"item": "m:stick"}},
                  "result": {"id": "m:pickaxe", "count": 1}, "group": "tools", "category": "equipment"}
        self.p = pack({"m:pick": self.r, "m:other": shaped("m:pickaxe", A={"item": "m:gem"})}, {})

    def test_unchanged_recipe_matches_itself(self):
        from edits.check import same_as
        self.assertEqual(same_as(self.r, self.p, "m:pick"), ["m:pick"])

    def test_same_recipe_spelled_differently(self):
        from edits.check import same_as
        built = {"type": "minecraft:crafting_shaped", "pattern": ["XXX", " Y ", " Y "], "key": {"X": "#c:gems", "Y": "m:stick"},
                 "result": {"id": "m:pickaxe"}}
        self.assertEqual(same_as(built, self.p), ["m:pick"])

    def test_moved_pattern_is_the_same(self):
        from edits.check import same_as
        a = shaped("m:pickaxe", A={"item": "m:gem"})
        b = {**a, "pattern": ["   ", " A "]}
        self.assertEqual(same_as(b, self.p), ["m:other"])

    def test_a_change_is_not_the_same(self):
        from edits.check import same_as
        self.assertEqual(same_as({**self.r, "result": {"id": "m:pickaxe", "count": 2}}, self.p, "m:pick"), [])
        self.assertEqual(same_as({**self.r, "type": "minecraft:crafting_shapeless", "ingredients": [{"tag": "c:gems"}]}, self.p), [])

    def test_shapeless_order_does_not_matter(self):
        from edits.check import same_as
        a = {"type": "minecraft:crafting_shapeless", "ingredients": [{"item": "m:a"}, {"tag": "c:b"}], "result": {"id": "m:r"}}
        p = pack({"m:x": a}, {})
        self.assertEqual(same_as({**a, "ingredients": ["#c:b", "m:a"]}, p), ["m:x"])
