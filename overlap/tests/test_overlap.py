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


if __name__ == "__main__":
    unittest.main()
