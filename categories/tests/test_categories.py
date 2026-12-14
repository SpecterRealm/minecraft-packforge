import unittest

import categories as c


class T(unittest.TestCase):
    def test_items(self):
        cats, units = c.item_categories({"id": "mekanism:energy_cube", "comps": {"mekanism:energy"}, "machine_types": 0})
        self.assertIn(c.ENERGY, cats)
        self.assertEqual(units, ["J"])
        cats, _ = c.item_categories({"id": "cobblegengalore:block_gen_iron", "machine_types": 1})
        self.assertEqual(cats, [c.PROCESSING, c.BLOCKGEN])
        cats, _ = c.item_categories({"id": "minecraft:oak_stairs", "tags": {"minecraft:stairs"}})
        self.assertEqual(cats, [c.DECOR])
        self.assertEqual(c.item_categories({"id": "x:board", "tips": ["Total Energy Stored: 4000 EU"]}), ([], []))
        cats, units = c.item_categories({"id": "x:gen", "tips": ["Generates: 40 FE/t"]})
        self.assertEqual((cats, units), ([c.ENERGY], ["FE"]))

    def test_purpose(self):
        self.assertEqual(c.purpose({"machine_types": 3}), "multi-purpose")
        self.assertEqual(c.purpose({"jobs": ["stone"]}), "single-purpose")
        self.assertIsNone(c.purpose({}))

    def test_mod(self):
        cats = [[c.ENERGY, c.PROCESSING]] * 10 + [[c.DECOR]]
        m = c.mod_categories(cats, items=11, entities=4, addon_of=["create"])
        self.assertEqual([x["name"] for x in m], [c.ENERGY, c.PROCESSING, c.MOBS, "Add-on: create"])
        lib = c.mod_categories([], items=0, addons=5, description="Shared code")
        self.assertEqual(lib[0]["name"], c.API)
        perf = c.mod_categories([], items=0, description="Improves performance and FPS")
        self.assertEqual(perf[0]["name"], c.PERFORMANCE)


if __name__ == "__main__":
    unittest.main()
