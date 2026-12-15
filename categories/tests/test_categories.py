import unittest

import categories as c


class T(unittest.TestCase):
    def test_items(self):
        cats, units = c.item_categories({"id": "mekanism:energy_cube", "comps": {"mekanism:energy"}, "block_entity": True})
        self.assertIn("Energy", cats)
        self.assertEqual(units, ["J"])
        self.assertEqual(c.item_categories({"id": "cobblegengalore:block_gen_iron", "machine_types": 1})[0], ["Processing", "Resource generation"])
        self.assertEqual(c.item_categories({"id": "minecraft:oak_stairs", "tags": {"minecraft:stairs"}})[0], ["Decoration"])
        self.assertEqual(c.item_categories({"id": "x:board", "tips": ["Total Energy Stored: 4000 EU"]}), ([], []))
        self.assertEqual(c.item_categories({"id": "x:gen", "tips": ["Generates: 40 FE/t"]}), (["Energy"], ["FE"]))

    def test_storage_means_bulk(self):
        self.assertIn("Storage", c.item_categories({"id": "x:oak_drawer", "block": True, "block_entity": True})[0])
        self.assertNotIn("Storage", c.item_categories({"id": "rechiseled:chisel", "comps": {"minecraft:container"}})[0])
        self.assertIn("Storage", c.item_categories({"id": "sophisticatedbackpacks:backpack"})[0])

    def test_names_that_only_look_like_it(self):
        self.assertNotIn("Genetics", c.item_categories({"id": "x:cloud_of_regeneration"})[0])
        self.assertNotIn("Energy, Fluid, and Item Transport", c.item_categories({"id": "rechiseled:iron_block_pipes", "block": True})[0])
        self.assertIn("Energy, Fluid, and Item Transport", c.item_categories({"id": "create:fluid_pipe", "block": True, "block_entity": True})[0])
        self.assertNotIn("Redstone", c.item_categories({"id": "x:alder_pressure_plate", "block": True})[0])

    def test_purpose_and_parent(self):
        self.assertEqual(c.purpose({"machine_types": 3}), "multi-purpose")
        self.assertIsNone(c.purpose({}))
        self.assertEqual(c.parent("Processing"), "Technology")
        self.assertEqual(c.parent("Food"), "Food")
        self.assertTrue(all(k in c.DEFINITIONS for k in c.TREE["Technology"] + c.TREE["World Gen"]))

    def test_mod(self):
        m = c.mod_categories([["Energy", "Processing"]] * 10 + [["Decoration"]], items=11, entities=4, requires=["create"], magic_items=0)
        self.assertEqual([x["name"] for x in m["adds"]], ["Energy", "Processing", "Mobs", "Addons"])
        self.assertEqual(m["adds"][-1]["of"], "Create")
        self.assertEqual(m["theme_hints"], ["Tech"])
        deco = c.mod_categories([["Decoration"]] * 40 + [["Armor, Tools, and Weapons"]], items=41)
        self.assertTrue(deco["decorative_only"])
        lib = c.mod_categories([], items=0, addons=5, description="Shared code")
        self.assertEqual(lib["adds"][0]["name"], "API and Library")


class Tunes(unittest.TestCase):
    def test_tunes(self):
        from categories import tunes
        self.assertEqual(tunes("w.wooden_cobble_gen_speed", "100", "Speed of the Wooden Cobblestone Generator (ticks per cobblestone)"), "Speed")
        self.assertEqual(tunes("w.wooden_cobble_gen_output", "8", "The storage capacity of the Wooden Cobblestone Generator"), "Storage")
        self.assertEqual(tunes("general.enableThing", "true"), "On/off")
        self.assertEqual(tunes("x.maxRange", "16"), "Reach")

if __name__ == "__main__":
    unittest.main()
