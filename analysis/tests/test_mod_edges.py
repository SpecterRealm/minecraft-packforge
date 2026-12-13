"""Tests for the mod-edges command (CP-507)."""
from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graph import SnapshotGraph  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
EDGES = FIXTURES / "mod_edges_snapshot.json"
TINY = FIXTURES / "tiny_snapshot.json"


def _load():
    # commands use relative imports, so load them through the registered package.
    import tools.cp_analysis.commands.mod_edges as me  # noqa: E402  (conftest registers the alias)
    return me


class TestModEdges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.me = _load()
        cls.data = cls.me.compute(SnapshotGraph.from_path(EDGES))

    def test_owned_by_id_or_type_namespace(self):
        d = self.data
        # crush, gear_from_beta, steel_tag by id (the alpha:crushing type is crush again)
        self.assertEqual(d["alpha"]["recipes_owned"], 3)
        # beta owns its own recipe plus kubejs:bridge through the beta:pressing type
        self.assertEqual(d["beta"]["recipes_owned"], 2)
        # kubejs owns the bridge by id
        self.assertEqual(d["kubejs"]["recipes_owned"], 1)
        self.assertEqual(d["gamma"]["recipes_owned"], 2)

    def test_edges_in_and_out(self):
        d = self.data
        self.assertEqual(d["alpha"]["edges_in"]["beta"], 2)  # gear_from_beta + steel_tag (via tag)
        self.assertEqual(d["beta"]["edges_in"]["alpha"], 2)  # machine_part + bridge
        self.assertEqual(d["alpha"]["edges_out"]["beta"], 2)
        self.assertEqual(d["alpha"]["edges_out"]["gamma"], 1)
        self.assertEqual(d["beta"]["edges_out"].get("gamma"), 1)  # gamma:assemble via c:gears tag

    def test_one_recipe_counts_once_per_pair(self):
        # machine_part takes two alpha items but is one recipe
        self.assertEqual(self.data["beta"]["edges_in"]["alpha"], 2)

    def test_via_tag_flagged(self):
        d = self.data
        self.assertEqual(d["alpha"]["in_via_tag"]["beta"], 1)  # steel_tag only
        self.assertNotIn("alpha", d["gamma"]["in_via_tag"])  # dust is a direct item
        self.assertEqual(d["gamma"]["in_via_tag"]["beta"], 1)  # c:gears -> beta:gear

    def test_nested_tag_resolved(self):
        # c:gears holds gamma:machine through #c:gears/nested; gamma is the owner, so no self edge
        self.assertNotIn("gamma", self.data["gamma"]["edges_in"])

    def test_results_not_read_as_ingredients(self):
        # alpha:crush makes alpha:dust but only uses alpha:ingot: no edge to anyone
        self.assertNotIn("kubejs", self.data["alpha"]["edges_in"])
        self.assertEqual(self.data["alpha"]["edges_in"].get("minecraft"), None)

    def test_vanilla_counted_not_ranked(self):
        self.assertEqual(self.data["alpha"]["vanilla_in"], 1)
        self.assertNotIn("minecraft", self.data["alpha"]["edges_in"])

    def test_shared_c_tags(self):
        d = self.data
        self.assertIn("c:ingots/steel", d["alpha"]["shared_tags"])
        self.assertIn("c:gears", d["beta"]["shared_tags"])
        self.assertEqual(d["alpha"]["shared_tag_partners"]["beta"], 1)
        self.assertNotIn("c:dusts", d["alpha"]["shared_tags"])  # one mod only
        self.assertNotIn("alpha:private", d["alpha"]["shared_tags"])  # not a c: tag

    def test_loot_tables_owned(self):
        d = self.data
        self.assertEqual(d["alpha"]["loot_tables"], 2)
        self.assertEqual(d["alpha"]["loot_by_kind"], {"block": 1, "entity": 1})
        self.assertEqual(d["beta"]["loot_tables"], 1)

    def test_pair_table(self):
        rows = {(r["from"], r["to"]): r for r in self.me.pair_table(self.data, ["alpha", "beta"])}
        self.assertEqual(rows[("alpha", "beta")]["recipes_using"], 2)
        self.assertEqual(rows[("alpha", "beta")]["via_tag"], 1)
        self.assertEqual(rows[("beta", "alpha")]["recipes_using"], 2)
        self.assertEqual(rows[("alpha", "beta")]["shared_tags"], 1)
        self.assertEqual(len(rows), 2)

    def test_tiny_snapshot_single_mod(self):
        d = self.me.compute(SnapshotGraph.from_path(TINY))
        self.assertEqual(d["test"]["recipes_owned"], 2)
        self.assertEqual(d["test"]["edges_in"], {})
        self.assertEqual(d["test"]["loot_tables"], 1)


class TestRecipeRefsRealShapes(unittest.TestCase):
    """recipe_refs on the recipe shapes of the three CP-443 mods.

    The Modern Industrialization and Mekanism recipes are copied from
    packs/liminal/docs/recipe_data.json (``unparsed``, files named in each test).
    That dump holds no Oritech recipe, so the Oritech one follows Oritech's
    data/oritech/recipe JSON keys (ingredients, results, fluidInput, fluidOutputs).
    """

    @classmethod
    def setUpClass(cls):
        cls.me = _load()

    def test_mi_reviewer_macerator(self):
        recipe = {
            "type": "modern_industrialization:macerator",
            "item_inputs": {"items": "modern_industrialization:x_ore"},
            "item_outputs": [{"item": "mekanism:dust_osmium"}],
            "fluid_outputs": [{"fluid": "oritech:oil"}],
        }
        self.assertEqual(self.me.recipe_refs(recipe), ({"modern_industrialization:x_ore"}, set()))

    def test_mi_centrifuge_from_recipe_data(self):
        # data/modern_industrialization/recipe/materials/centrifuge/chromium_bee.json
        recipe = {
            "type": "modern_industrialization:centrifuge", "eu": 8, "duration": 1200,
            "item_inputs": {
                "items": "productivebees:spawn_egg_configurable_bee",
                "type": "productivebees:component",
                "components": {"minecraft:entity_data": {"type": "productivebees:ruby", "id": "productivebees:configurable_bee"}},
                "amount": 6,
            },
            "item_outputs": [{
                "type": "productivebees:component",
                "components": {"minecraft:entity_data": {"type": "productivebees:chromium", "id": "productivebees:configurable_bee"}},
                "item": "productivebees:spawn_egg_configurable_bee",
                "amount": 1,
            }],
        }
        # the entity id inside components is item data, not an ingredient
        self.assertEqual(self.me.recipe_refs(recipe), ({"productivebees:spawn_egg_configurable_bee"}, set()))

    def test_mi_fluid_inputs_read(self):
        recipe = {
            "type": "modern_industrialization:chemical_reactor",
            "fluid_inputs": [{"fluid": "mekanism:sulfuric_acid", "amount": 100}],
            "fluid_outputs": [{"fluid": "modern_industrialization:sulfuric_acid", "amount": 100}],
        }
        self.assertEqual(self.me.recipe_refs(recipe), ({"mekanism:sulfuric_acid"}, set()))

    def test_mekanism_reaction_from_recipe_data(self):
        # data/mekanism/recipe/processing/lategame/plutonium_pellet/from_reaction.json
        recipe = {
            "type": "mekanism:reaction",
            "chemical_input": {"amount": 1000, "chemical": "mekanism:plutonium"},
            "chemical_output": {"amount": 1000, "id": "mekanism:spent_nuclear_waste"},
            "duration": 100,
            "fluid_input": {"amount": 1000, "tag": "minecraft:water"},
            "item_input": {"count": 1, "tag": "c:dusts/fluorite"},
            "item_output": {"count": 1, "id": "mekanism:pellet_plutonium"},
        }
        # the consumed chemical counts like a fluid; both outputs are skipped
        self.assertEqual(
            self.me.recipe_refs(recipe),
            ({"mekanism:plutonium"}, {"minecraft:water", "c:dusts/fluorite"}),
        )

    def test_mekanism_main_and_secondary_output_skipped(self):
        recipe = {
            "type": "mekanism:enriching",
            "input": {"count": 1, "item": "oritech:raw_platinum"},
            "main_output": {"count": 2, "item": "mekanism:dust_platinum"},
            "secondary_output": {"count": 1, "item": "modern_industrialization:platinum_tiny_dust"},
        }
        self.assertEqual(self.me.recipe_refs(recipe), ({"oritech:raw_platinum"}, set()))

    def test_oritech_pulverizer(self):
        recipe = {
            "type": "oritech:pulverizer",
            "ingredients": [{"item": "mekanism:raw_osmium"}],
            "results": [{"id": "oritech:osmium_dust", "count": 2}],
            "fluidInput": {"fluid": "minecraft:water", "amount": 81000},
            "fluidOutputs": [{"fluid": "modern_industrialization:steam", "amount": 81000}],
            "time": 60,
        }
        self.assertEqual(self.me.recipe_refs(recipe), ({"mekanism:raw_osmium", "minecraft:water"}, set()))


class TestModEdgesCli(unittest.TestCase):
    def _run(self, argv):
        from tools.cp_analysis.cli import main
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_text_with_pairs(self):
        code, out, _ = self._run(["mod-edges", str(EDGES), "--mod", "alpha", "--mod", "beta"])
        self.assertEqual(code, 0)
        self.assertIn("alpha: 3 recipes owned", out)
        self.assertIn("alpha -> beta: 2 (1 via tag) / 1 tags", out)

    def test_json(self):
        code, out, _ = self._run(["--json", "mod-edges", str(EDGES), "--mod", "alpha", "--mod", "beta"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(set(payload["mods"]), {"alpha", "beta"})
        self.assertEqual(len(payload["pairs"]), 2)

    def test_no_mod_lists_top_by_recipes(self):
        code, out, _ = self._run(["mod-edges", str(EDGES), "--top", "1"])
        self.assertEqual(code, 0)
        self.assertEqual(out.count("recipes use vanilla"), 1)
        self.assertIn("alpha:", out)

    def test_unknown_mod_exit_1(self):
        code, _, err = self._run(["mod-edges", str(EDGES), "--mod", "nope"])
        self.assertEqual(code, 1)
        self.assertIn("nope", err)

    def test_missing_snapshot_exit_2(self):
        code, _, err = self._run(["mod-edges", str(FIXTURES / "absent.json")])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
