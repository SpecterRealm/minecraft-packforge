import unittest

import overlap as o


def res(r):
    return [r["out"]]


class T(unittest.TestCase):
    def setUp(self):
        self.recipes = {"a:x": {"type": "a:press", "out": "i:1"}, "b:y": {"type": "b:mill", "out": "i:1"},
                        "b:z": {"type": "b:mill", "out": "i:2"}, "minecraft:s": {"type": "minecraft:crafting_shaped", "out": "i:3"},
                        "c:w": {"type": "minecraft:crafting_shaped", "out": "i:1"}}
        self.rt = o.routes(self.recipes, res)

    def test_owner_uses_type_namespace_unless_vanilla(self):
        self.assertEqual(o.owner("c:w", "minecraft:crafting_shaped"), "c")
        self.assertEqual(o.owner("c:w", "b:mill"), "b")
        self.assertEqual(o.owner("c:w", "crafting_shaped"), "c")

    def test_shared_lists_contested_items(self):
        s = o.shared(self.rt)
        self.assertEqual([r["item"] for r in s], ["i:1"])
        self.assertEqual(s[0]["n"], 3)
        self.assertEqual(o.shared(self.rt, skip={"a", "c"}), [])

    def test_coverage(self):
        cov = {r["mod"]: r for r in o.coverage(self.rt)}
        self.assertEqual((cov["b"]["only"], cov["b"]["shared"], cov["b"]["pct_shared"]), (1, 1, 50))
        self.assertEqual((cov["a"]["only"], cov["a"]["pct_shared"]), (0, 100))
        self.assertEqual(cov["minecraft"]["only"], 1)

    def test_depths_spread_and_tier(self):
        d = o.depths(self.recipes, res, lambda r: {"a:press": 3, "b:mill": 7}.get(r["type"], 1))
        self.assertEqual(d["i:1"], {"a": 3, "b": 7, "c": 1})
        self.assertEqual(o.spread(d["i:1"]), 6)
        self.assertIsNone(o.spread(d["i:2"]))
        tiers = [{"name": "Early", "layer_range": [1, 3]}, {"name": "Late", "layer_range": [4, 9]}, {"name": "None", "layer_range": None}]
        self.assertEqual((o.tier_name(2, tiers), o.tier_name(7, tiers), o.tier_name(None, tiers), o.tier_name(20, tiers)), ("Early", "Late", "", ""))

    def test_details_prefers_real_sources_and_fast_routes(self):
        rec = {"a:slow": {"type": "a:press", "result": {"id": "i:1", "count": 2}, "processing_time": 200, "eu": 5},
               "a:fast": {"type": "a:press", "result": {"id": "i:1"}, "processing_time": 100},
               "b:by": {"type": "b:crush", "results": [{"id": "i:9"}, {"id": "i:1", "chance": 0.1}]},
               "c:gen": {"type": "c:blockgen", "result": {"id": "i:1", "count": 1}, "speed": 2.0}}
        d = o.details(rec)["i:1"]
        self.assertEqual((d["a"]["n"], d["a"]["ticks"], d["a"]["main"]), (2, 100, True))
        self.assertFalse(d["b"]["main"])
        self.assertEqual(d["c"]["per_s"], 2.0)
        self.assertEqual(o.details(rec)["i:9"]["b"]["main"], True)
        self.assertEqual(o.details({"x:y": rec["a:slow"]})["i:1"]["a"]["cost"], {"EU": 5})


if __name__ == "__main__":
    unittest.main()
