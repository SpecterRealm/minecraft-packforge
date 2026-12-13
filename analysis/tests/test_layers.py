"""Tests for the layers command: capability layers from hand-collected items up."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graph import SnapshotGraph  # noqa: E402
from layers import Stations, block_levels, compute_layers, explain, fits_2x2, load_cuts, tier_of, world_blocks  # noqa: E402

FX = Path(__file__).parent / "fixtures" / "layers"
CLI = Path(__file__).resolve().parent.parent / "__main__.py"
M = "minecraft:"


def _cli(*args: str) -> tuple[int, str]:
    import runpy

    out = io.StringIO()
    argv = sys.argv
    sys.argv = [str(CLI), *args]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                runpy.run_path(str(CLI), run_name="__main__")
                code = 0
            except SystemExit as e:
                code = int(e.code or 0)
    finally:
        sys.argv = argv
    return code, out.getvalue()


class TestLayers(unittest.TestCase):
    def setUp(self):
        self.g = SnapshotGraph.from_path(FX / "snapshot.json")
        self.rep = compute_layers(self.g, Stations.load())
        self.layer = {i: v["layer"] for i, v in self.rep["items"].items()}

    def test_layer_zero_is_hand_collected(self):
        self.assertEqual(sorted(i for i, n in self.layer.items() if n == 0), [M + "clay", M + "clay_ball", M + "dirt", M + "oak_log"])

    def test_crafted_block_loot_is_not_a_world_source(self):
        self.assertEqual(self.layer[M + "crafting_table"], 2)
        self.assertEqual(self.layer[M + "furnace"], 5)

    def test_listed_natural_block_with_silk_touch_table_is_a_world_source_even_when_crafted(self):
        self.assertEqual(self.layer[M + "clay_ball"], 0)
        self.assertEqual(self.why_block(M + "clay_ball"), M + "clay")

    def test_natural_block_tag_makes_a_crafted_self_dropping_block_a_world_source(self):
        self.assertEqual(self.layer[M + "andesite"], self.layer[M + "cobblestone"])
        self.assertEqual(self.why_block(M + "andesite"), M + "andesite")

    def why_block(self, item):
        return self.rep["why"][item].get("block")

    def test_capabilities_reported_in_the_layer_they_are_gained(self):
        caps = {layer["layer"]: layer["capabilities"] for layer in self.rep["layers"]}
        self.assertEqual([c["item"] for c in caps[2]], [M + "crafting_table"])
        self.assertEqual(caps[2][0]["opens"], [M + "crafting_shaped", M + "crafting_shapeless"])
        self.assertEqual([(c["kind"], c["level"]) for c in caps[3]], [("tool", "wood")])
        self.assertEqual(caps[3][0]["item"], M + "wooden_pickaxe")

    def test_cobblestone_needs_a_wooden_pickaxe(self):
        self.assertGreater(self.layer[M + "cobblestone"], 0)
        self.assertGreater(self.layer[M + "cobblestone"], self.layer[M + "wooden_pickaxe"])

    def test_higher_tool_levels_open_their_blocks(self):
        self.assertGreater(self.layer[M + "raw_iron"], self.layer[M + "stone_pickaxe"])
        self.assertGreater(self.layer[M + "diamond"], self.layer[M + "iron_pickaxe"])

    def test_2x2_needs_no_station_and_3x3_needs_a_crafting_table(self):
        self.assertEqual(self.layer[M + "oak_planks"], 1)
        self.assertEqual(self.layer[M + "stick"], 2)
        self.assertGreater(self.layer[M + "chest"], self.layer[M + "crafting_table"])

    def test_unmapped_type_is_reported_and_its_recipes_unused(self):
        self.assertEqual(self.rep["unmapped_types"], {"test:press": 1})
        self.assertIn(M + "press_widget", self.rep["unreachable"])
        self.assertIn(M + "mystery", self.rep["unreachable"])

    def test_no_cuts_means_no_tiers(self):
        self.assertTrue(all(v["tier"] is None for v in self.rep["items"].values()))

    def test_explain_recipe(self):
        e = explain(self.rep, M + "wooden_pickaxe")
        self.assertEqual(e["recipe"], M + "wooden_pickaxe")
        self.assertEqual((e["station_item"], e["station_layer"]), (M + "crafting_table", 2))
        self.assertEqual({i["item"] for i in e["inputs"]}, {M + "oak_planks", M + "stick"})

    def test_explain_mined_block(self):
        e = explain(self.rep, M + "cobblestone")
        self.assertEqual((e["via"], e["tool"], e["tool_item"]), ("block", "wood", M + "wooden_pickaxe"))

    def test_explain_unreachable(self):
        self.assertIsNone(explain(self.rep, M + "mystery"))


class TestCuts(unittest.TestCase):
    def test_cuts_assign_tiers(self):
        g = SnapshotGraph.from_path(FX / "snapshot.json")
        rep = compute_layers(g, Stations.load(), load_cuts(FX / "milestones.json"))
        self.assertEqual(rep["items"][M + "wooden_pickaxe"], {"layer": 3, "tier": "t0"})
        self.assertEqual(rep["items"][M + "cobblestone"], {"layer": 4, "tier": "t1"})
        self.assertEqual([layer["tier"] for layer in rep["layers"]][:5], ["t0", "t0", "t0", "t0", "t1"])

    def test_before_first_cut_has_no_tier(self):
        self.assertIsNone(tier_of(0, [{"tier": "t1", "layer": 2}]))

    def test_bad_cuts_are_refused(self):
        for cuts in ([{"tier": "nope", "layer": 0}], [{"tier": "t0", "layer": -1}],
                     [{"tier": "t0", "layer": 1}, {"tier": "t1", "layer": 1}]):
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump({"tiers": [{"id": "t0"}, {"id": "t1"}], "cuts": cuts}, f)
            with self.subTest(cuts=cuts), self.assertRaises(ValueError):
                load_cuts(f.name)
            Path(f.name).unlink()

    def test_no_cuts_key_is_empty(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"tiers": [{"id": "t0"}, {"id": "t1"}]}, f)
        try:
            self.assertEqual(load_cuts(f.name), [])
        finally:
            Path(f.name).unlink()


class TestPieces(unittest.TestCase):
    def test_fits_2x2(self):
        self.assertTrue(fits_2x2({"pattern": ["##", "##"]}))
        self.assertFalse(fits_2x2({"pattern": ["###"]}))
        self.assertTrue(fits_2x2({"ingredients": [1, 2, 3, 4]}))
        self.assertFalse(fits_2x2({"ingredients": [1, 2, 3, 4, 5]}))

    def test_block_levels(self):
        levels = block_levels(SnapshotGraph.from_path(FX / "snapshot.json").block_tags)
        self.assertEqual(levels[M + "stone"], 0)
        self.assertEqual(levels[M + "iron_ore"], 1)
        self.assertEqual(levels[M + "diamond_ore"], 2)
        self.assertNotIn(M + "oak_log", levels)

    def test_incorrect_for_tag_alone_sets_level(self):
        self.assertEqual(block_levels({"minecraft:incorrect_for_iron_tool": ["x:ore"]})["x:ore"], 3)

    def test_station_glob_tag_and_all_of(self):
        snap = json.loads((FX / "snapshot.json").read_text())
        snap["recipes"]["t:glob"] = {"type": "t:glob", "ingredients": [{"item": M + "oak_log"}], "result": {"id": "t:a"}}
        snap["recipes"]["t:both"] = {"type": "t:both", "ingredients": [{"item": M + "oak_log"}], "result": {"id": "t:b"}}
        data = json.loads((Path(__file__).resolve().parent.parent / "stations.json").read_text())
        data["recipe_types"].update({"t:glob": ["minecraft:*_pickaxe"], "t:both": [["#minecraft:planks", M + "furnace"]]})
        rep = compute_layers(SnapshotGraph(snap), Stations(data))
        self.assertEqual(rep["items"]["t:a"]["layer"], rep["items"][M + "wooden_pickaxe"]["layer"] + 1)
        self.assertEqual(rep["items"]["t:b"]["layer"], rep["items"][M + "furnace"]["layer"] + 1)
        self.assertEqual(rep["why"]["t:b"]["station_item"], M + "oak_planks + " + M + "furnace")

    def test_world_blocks_rule(self):
        g = SnapshotGraph.from_path(FX / "snapshot.json")
        blocks = world_blocks(g, ["minecraft:base_stone_overworld"], [M + "clay"])
        self.assertEqual(blocks[M + "clay"], [M + "clay", M + "clay_ball"])
        self.assertIn(M + "andesite", blocks)
        self.assertIn(M + "stone", blocks)
        self.assertNotIn(M + "crafting_table", blocks)
        self.assertNotIn(M + "furnace", blocks)
        self.assertNotIn(M + "andesite", world_blocks(g, [], [M + "clay"]))
        self.assertNotIn(M + "clay", world_blocks(g, ["minecraft:base_stone_overworld"], []))

    def test_world_block_tags_and_ids_must_be_lists(self):
        with self.assertRaises(ValueError):
            Stations({"world_block_tags": "minecraft:dirt"})
        with self.assertRaises(ValueError):
            Stations({"world_block_ids": "minecraft:clay"})

    def test_unknown_tool_level_is_refused(self):
        with self.assertRaises(ValueError):
            Stations({"tool_levels": {"copper": []}})

    def test_shipped_stations_file_loads(self):
        s = Stations.load()
        self.assertIn("minecraft:smelting", s.recipe_types)
        self.assertEqual(set(s.tool_levels), {"wood", "stone", "iron", "diamond", "netherite"})
        self.assertIn("minecraft:base_stone_overworld", s.world_block_tags)
        self.assertIn("minecraft:clay", s.world_block_ids)


class TestCommand(unittest.TestCase):
    def test_text_report(self):
        code, out = _cli("layers", str(FX / "snapshot.json"))
        self.assertEqual(code, 0)
        self.assertIn("layer 0: 4 items", out)
        self.assertIn("+ station minecraft:crafting_table", out)
        self.assertIn("+ tool wood (minecraft:wooden_pickaxe)", out)
        self.assertIn("unreachable: 2: minecraft:mystery, minecraft:press_widget", out)
        self.assertIn("test:press", out)

    def test_json_report_with_cuts(self):
        code, out = _cli("--json", "layers", str(FX / "snapshot.json"), "--milestones", str(FX / "milestones.json"))
        self.assertEqual(code, 0)
        rep = json.loads(out)
        self.assertEqual(rep["items"][M + "diamond"], {"layer": 9, "tier": "t1"})
        self.assertNotIn("why", rep)

    def test_json_flag_after_the_command(self):
        code, out = _cli("layers", str(FX / "snapshot.json"), "--json")
        self.assertEqual(code, 0)
        self.assertIn("layers", json.loads(out))

    def test_item_explain(self):
        code, out = _cli("layers", str(FX / "snapshot.json"), "--item", M + "chest")
        self.assertEqual(code, 0)
        self.assertIn("recipe minecraft:chest (minecraft:crafting_shaped)", out)
        self.assertIn("station minecraft:crafting_table (layer 2)", out)

    def test_item_unreachable_exits_1(self):
        self.assertEqual(_cli("layers", str(FX / "snapshot.json"), "--item", M + "mystery")[0], 1)


if __name__ == "__main__":
    unittest.main()
