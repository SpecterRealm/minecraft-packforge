import json
import tempfile
import unittest
from pathlib import Path

from layering.depth import compute_depths
from layering.jei import runtime_recipes

ITEMS = {"m:cast", "m:ingot", "m:part", "m:bad", "m:junk"}


class JeiTests(unittest.TestCase):
    def load(self, runtime):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "jei.json"
            p.write_text(json.dumps({"data": {"runtime": runtime}}))
            return runtime_recipes(p, ITEMS)

    def test_runtime_recipes_give_items_a_depth_with_fluids_as_inputs(self):
        recs = self.load([{"category": "m:casting", "inputs": [["fluid:m:molten_iron"], ["m:cast", "gone:x"]], "outputs": [["m:part"]]}])
        d = compute_depths(recs, {}, {"m:cast", "fluid:m:molten_iron"})
        self.assertEqual(d["m:part"], 1)

    def test_describing_and_taking_apart_categories_are_skipped(self):
        recs = self.load([{"category": "minecraft:anvil", "inputs": [["m:cast"]], "outputs": [["m:bad"]]},
                          {"category": "twilightforest:uncrafting", "inputs": [["m:cast"]], "outputs": [["m:junk"]]},
                          {"category": "m:fuel", "inputs": [["m:cast"]], "outputs": []}])
        self.assertEqual(recs, [])

    def test_missing_file_gives_nothing(self):
        self.assertEqual(runtime_recipes(Path("/nonexistent/jei.json"), ITEMS), [])


if __name__ == "__main__":
    unittest.main()
