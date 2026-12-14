import json
import tempfile
import unittest
from pathlib import Path

from layering.depth import compute_depths, recipe_index
from layering.mapping import WORLD, load_sources, roots, save_sources, source_recipes, usage_counts


def craft(result, *ings):
    return {"type": "crafting_shapeless", "ingredients": [{"item": i} for i in ings], "result": {"id": result}}


class MappingTests(unittest.TestCase):
    def test_a_hand_written_source_gives_the_item_and_its_dependants_a_depth(self):
        recipes = [craft("m:ring", "m:singularity", "m:plate")]
        raw = {"m:plate", WORLD}
        self.assertNotIn("m:ring", compute_depths(recipes, {}, raw))
        src = {"m:singularity": {"how": "blow it up", "needs": []}}
        d = compute_depths(recipes + source_recipes(src), {}, raw)
        self.assertEqual((d["m:singularity"], d["m:ring"]), (1, 2))
        src = {"m:singularity": {"how": "x", "needs": ["m:plate"]}}
        self.assertEqual(compute_depths(recipes + source_recipes(src), {}, raw)["m:singularity"], 1)

    def test_roots_point_at_the_dead_end_and_count_what_waits_on_it(self):
        recipes = [craft("m:b", "m:a"), craft("m:c", "m:b"), craft("m:d", "m:c", "m:plate")]
        depth = compute_depths(recipes, {}, {"m:plate"})
        idx = recipe_index(recipes, {}, {"m"})
        r = roots(["m:a", "m:b", "m:c", "m:d"], idx, {}, depth)
        self.assertEqual({v[0] for v in r.values()}, {"m:a"})
        self.assertEqual(r["m:d"][1][-1], "m:a")

    def test_usage_counts_recipes_not_slots(self):
        u = usage_counts([craft("m:x", "m:a", "m:a"), craft("m:y", "m:a", "m:b")], {}, {"m"})
        self.assertEqual((u["m:a"], u["m:b"]), (2, 1))

    def test_sources_file_round_trips_and_ignores_junk(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "w" / "sources.json"
            save_sources(p, {"m:a": {"how": "h", "needs": ["m:b"]}})
            self.assertEqual(load_sources(p), {"m:a": {"how": "h", "needs": ["m:b"]}})
            p.write_text(json.dumps({"m:a": 5, "m:b": {"needs": [1, "m:c"]}}))
            self.assertEqual(load_sources(p), {"m:b": {"how": "", "needs": ["m:c"]}})
            self.assertEqual(load_sources(Path(d) / "none.json"), {})


if __name__ == "__main__":
    unittest.main()
