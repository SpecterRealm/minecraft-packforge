import tempfile
import unittest
from pathlib import Path

from edits import EditStore, new_recipe_id, validate_recipe

SHAPED = {"type": "minecraft:crafting_shaped", "pattern": ["AA", "A "], "key": {"A": {"item": "m:a"}},
          "result": {"id": "m:r", "count": 1}}
SHAPELESS = {"type": "minecraft:crafting_shapeless", "ingredients": [{"item": "m:a"}, {"tag": "c:b"}],
             "result": {"id": "m:r", "count": 2}}


class ValidateTests(unittest.TestCase):
    def test_valid(self):
        self.assertIsNone(validate_recipe(SHAPED))
        self.assertIsNone(validate_recipe(SHAPELESS))
        self.assertIsNone(validate_recipe({**SHAPED, "type": "crafting_shaped"}))

    def test_invalid(self):
        bad = [
            "x", {**SHAPED, "type": "minecraft:smelting"},
            {**SHAPED, "result": {"id": "nope"}},
            {**SHAPED, "result": {"id": "m:r", "count": 0}},
            {**SHAPED, "pattern": ["AA", "A"]},
            {**SHAPED, "pattern": ["AAAA"]},
            {**SHAPED, "pattern": ["  "]},
            {**SHAPED, "key": {"A": {"item": "m:a"}, "B": {"item": "m:b"}}},
            {**SHAPED, "key": {"A": {"item": "m:a", "tag": "c:x"}}},
            {**SHAPELESS, "ingredients": []},
            {**SHAPELESS, "ingredients": [{"item": "m:a"}] * 10},
            {**SHAPELESS, "ingredients": [{"item": "bad"}]},
        ]
        for r in bad:
            self.assertIsNotNone(validate_recipe(r), r)


class StoreTests(unittest.TestCase):
    def test_apply_roundtrip_and_revert(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "forge" / "recipe-edits.json"
            s = EditStore(p)
            s.set("m:old", "replace", SHAPED)
            s.set("packforge:x", "add", SHAPELESS)
            s.set("m:gone", "delete")
            s.save()
            recipes = {"m:old": {}, "m:gone": {}, "m:keep": {}}
            EditStore(p).apply(recipes)
            self.assertEqual(recipes, {"m:old": SHAPED, "packforge:x": SHAPELESS, "m:keep": {}})
            s2 = EditStore(p)
            self.assertEqual(s2.op("m:gone"), "delete")
            self.assertTrue(s2.revert("m:gone"))
            self.assertFalse(s2.revert("m:gone"))

    def test_new_id_unique(self):
        self.assertEqual(new_recipe_id("m:a/b", {}), "packforge:m_a_b")
        self.assertEqual(new_recipe_id("m:a", {"packforge:m_a"}), "packforge:m_a_2")


if __name__ == "__main__":
    unittest.main()
