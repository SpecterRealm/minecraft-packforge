import unittest

from layering.depth import compute_depths, conditions_ok, ingredient_slots, outputs


def shaped(result, **key):
    return {"type": "minecraft:crafting_shaped", "key": {k: ({"item": v} if not v.startswith("#") else {"tag": v[1:]}) for k, v in key.items()},
            "pattern": ["#"], "result": {"id": result}}


class DepthTests(unittest.TestCase):
    def test_depth_is_one_more_than_the_deepest_ingredient_of_the_easiest_recipe(self):
        recipes = [
            shaped("m:planks", a="m:log"),
            shaped("m:stick", a="m:planks"),
            shaped("m:pick", a="m:stick", b="m:planks"),
            shaped("m:pick", a="m:log"),            # an easier recipe wins: depth 1, not 3
        ]
        d = compute_depths(recipes, {}, {"m:log"})
        self.assertEqual((d["m:log"], d["m:planks"], d["m:stick"], d["m:pick"]), (0, 1, 2, 1))

    def test_a_tag_slot_is_met_by_any_member_not_the_first(self):
        tags = {"m:planks": ["a:first_never_reached", "m:oak_planks"]}
        d = compute_depths([shaped("m:hammer", p="#m:planks")], tags, {"m:oak_planks"})
        self.assertEqual(d["m:hammer"], 1)

    def test_nothing_is_reached_when_one_slot_cannot_be_filled(self):
        d = compute_depths([shaped("m:thing", a="m:log", b="m:missing")], {}, {"m:log"})
        self.assertNotIn("m:thing", d)

    def test_machine_recipes_and_multiple_results_count_as_steps(self):
        sieve = {"type": "exdeorum:sieve", "ingredient": {"item": "m:dust"}, "result": {"id": "m:ore_chunk"}}
        crush = {"type": "x:crusher", "ingredients": [{"item": "m:ore_chunk"}], "results": [{"id": "m:ground"}, {"item": "m:slag"}]}
        d = compute_depths([sieve, crush], {}, {"m:dust"})
        self.assertEqual((d["m:ore_chunk"], d["m:ground"], d["m:slag"]), (1, 2, 2))

    def test_fluid_slots_and_loops_do_not_stop_or_hang_it(self):
        brew = {"type": "x:mix", "ingredients": [{"item": "m:log"}, {"fluid_tag": "m:water", "amount": 1000}], "result": {"id": "m:planks"}}
        loop = shaped("m:log2", a="m:planks")
        back = shaped("m:planks", a="m:log2")
        d = compute_depths([brew, loop, back], {}, {"m:log"})
        self.assertEqual((d["m:planks"], d["m:log2"]), (1, 2))

    def test_named_slots_and_unknown_shapes(self):
        ins = {"type": "ae2:inscriber", "ingredients": {"top": {"item": "m:a"}, "middle": {"item": "m:b"}}, "result": {"id": "m:c"}}
        self.assertEqual(ingredient_slots(ins, {}), [["m:a"], ["m:b"]])
        odd = {"type": "x:y", "ingredients": [{"item": "m:a"}, {"weird": 1}], "result": {"id": "m:c"}}
        self.assertEqual(compute_depths([odd], {}, {"m:a"})["m:c"], 1)

    def test_fluids_are_tracked_like_items(self):
        melt = {"type": "x:melting", "ingredient": {"item": "m:ore"}, "result": {"fluid": "m:molten_iron", "amount": 90}}
        cast = {"type": "x:casting", "ingredients": [{"fluid": "m:molten_iron", "amount": 90}], "result": {"id": "m:ingot"}}
        d = compute_depths([melt, cast], {}, {"m:ore"})
        self.assertEqual((d["fluid:m:molten_iron"], d["m:ingot"]), (1, 2))
        d2 = compute_depths([cast], {}, {"fluid:m:molten_iron"})
        self.assertEqual(d2["m:ingot"], 1)

    def test_recipes_that_cannot_load_are_ignored(self):
        absent = dict(shaped("m:a", x="m:log"), **{"neoforge:conditions": [{"type": "neoforge:mod_loaded", "modid": "gone"}]})
        empty = dict(shaped("m:b", x="m:log"), **{"neoforge:conditions": [{"type": "neoforge:not", "value": {"type": "neoforge:tag_empty", "tag": "c:nothing"}}]})
        fine = dict(shaped("m:c", x="m:log"), **{"neoforge:conditions": [{"type": "neoforge:mod_loaded", "modid": "m"}]})
        d = compute_depths([absent, empty, fine], {}, {"m:log"}, mods={"m"})
        self.assertEqual(sorted(k for k in d if k != "m:log"), ["m:c"])
        self.assertTrue(conditions_ok({}, {}, set()))

    def test_slots_and_outputs_read_common_shapes(self):
        self.assertEqual(ingredient_slots({"ingredient": [{"item": "a"}, {"tag": "t"}]}, {"t": ["b"]}), [["a", "b"]])
        self.assertEqual(ingredient_slots({"ingredients": [{"item": "a"}, {"item": "b"}]}, {}), [["a"], ["b"]])
        self.assertEqual(outputs({"result": "x"}), ["x"])
        self.assertEqual(outputs({"result": {"item": "y"}}), ["y"])

    def test_modern_industrialization_inputs_and_outputs(self):
        mac = {"type": "modern_industrialization:macerator", "item_inputs": [{"item": "m:stone", "amount": 1}],
               "item_outputs": [{"item": "m:dust", "amount": 1}, {"item": "m:slag", "amount": 1, "probability": 0.5}]}
        self.assertEqual(ingredient_slots(mac, {}), [["m:stone"]])
        self.assertEqual(outputs(mac), ["m:dust", "m:slag"])
        self.assertEqual(compute_depths([mac], {}, {"m:stone"})["m:dust"], 1)

    def test_single_slot_keys_other_mods_use(self):
        for key in ("item_input", "main_input"):
            self.assertEqual(ingredient_slots({key: {"item": "a"}}, {}), [["a"]], key)
        self.assertEqual(ingredient_slots({"input_items": [{"item": "a"}]}, {}), [["a"]])
        self.assertEqual(ingredient_slots({"cast": [], "ingredient": {"item": "a"}}, {}), [["a"]])

    def test_nested_output_shapes(self):
        self.assertEqual(outputs({"results": [{"item": {"id": "a", "count": 4}}]}), ["a"])
        self.assertEqual(outputs({"outputs": [{"stack": {"id": "b"}}]}), ["b"])
        self.assertEqual(outputs({"output": {"drops": [{"id": "c"}]}}), ["c"])


if __name__ == "__main__":
    unittest.main()
