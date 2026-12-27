import unittest

from modcards import cascade, lose, needed_by, requires, slots

MODS = [
    {"id": "lib", "dependencies": [{"id": "minecraft", "type": "REQUIRED"}]},
    {"id": "addon", "dependencies": [{"id": "lib", "type": "REQUIRED"}, {"id": "opt", "type": "OPTIONAL"}, {"id": "neoforge", "type": "REQUIRED"}]},
    {"id": "opt", "dependencies": []},
]


class DependencyTests(unittest.TestCase):
    def test_requires_only_installed_required_non_platform_mods(self):
        req = requires(MODS)
        self.assertEqual(req, {"lib": set(), "addon": {"lib"}, "opt": set()})

    def test_cascade_pulls_in_dependents(self):
        users = needed_by(requires(MODS))
        self.assertEqual(cascade("lib", users), {"lib", "addon"})
        self.assertEqual(cascade("addon", users), {"addon"})


class LoseTests(unittest.TestCase):
    def setUp(self):
        self.items = {"a:gear": {"mod": "a"}, "b:machine": {"mod": "b"}, "b:ingot": {"mod": "b"}, "c:thing": {"mod": "c"}, "c:wild": {"mod": "c"}}
        self.recipes = {
            "b:machine": {"result": {"id": "b:machine"}, "key": {"g": {"item": "a:gear"}}},     # b's recipe needs a's gear
            "b:ingot": {"result": {"id": "b:ingot"}, "ingredients": [{"item": "minecraft:iron_ingot"}]},
            "c:thing": {"result": "c:thing", "ingredients": [{"tag": "c:plates"}]},             # a tag with a surviving member
            "c:wild": {"result": "c:wild", "ingredients": [{"item": "a:gear"}]},
            "a:gear": {"result": {"id": "a:gear"}, "ingredients": [{"item": "minecraft:iron_ingot"}]},
        }
        self.tags = {"c:plates": ["a:gear", "b:ingot"]}

    def test_counts_what_goes_breaks_and_gets_stranded(self):
        r = lose({"a"}, self.items, self.recipes, self.tags, loot_items={"c:wild"},
                 quest_items={"a:gear": [{"id": "q1", "title": "Make gears"}]})
        self.assertEqual((r["items"], r["recipes_own"], r["recipes_broken"]), (1, 1, 2))      # a's own recipe; b:machine and c:wild
        self.assertEqual(r["stranded"], 1)
        self.assertEqual(r["stranded_sample"], ["b:machine"])                                   # c:wild still drops from loot
        self.assertEqual(r["quests"], 1)

    def test_a_tag_with_another_member_does_not_break_the_recipe(self):
        r = lose({"a"}, self.items, self.recipes, self.tags, set(), {})
        self.assertNotIn("c:thing", r["stranded_sample"])

    def test_slots_expand_tags(self):
        self.assertEqual(slots({"ingredients": [{"tag": "c:plates"}]}, self.tags), [["a:gear", "b:ingot"]])


if __name__ == "__main__":
    unittest.main()


class RoleTests(unittest.TestCase):
    def test_pillars_add_ons_and_libraries(self):
        from modcards import roles
        req = {"mek": set(), "mekgen": {"mek"}, "lib": set(), "small": {"lib"}, "ae2": {"guide"}, "guide": set(),
               "a1": {"ae2"}, "a2": {"ae2"}, "a3": {"ae2"}}
        items = {"mek": 400, "mekgen": 20, "small": 12, "ae2": 90, "guide": 1, "a1": 15, "a2": 15, "a3": 15}
        req["deco"] = set()
        items["deco"] = 300
        r = roles(req, items, {"mek": 4})
        self.assertEqual(r["mek"], "pillar")       # many items, and the quests use them
        self.assertEqual(r["deco"], "mod")         # many blocks no quest uses
        self.assertEqual(r["ae2"], "pillar")       # three add-ons build on it; needing a smaller mod is fine
        self.assertEqual(r["mekgen"], "add-on")
        self.assertEqual(r["lib"], "library")
        self.assertEqual(r["small"], "mod")        # needs only a library
