"""Tests for tier computation, tier-violations and tiers propose."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graph import SnapshotGraph  # noqa: E402
from tiers import Milestones, compute_tiers, depths, ingredient_slots, mods_needed, propose, quest_items, tier_violations  # noqa: E402

FX = Path(__file__).parent / "fixtures" / "tiers"


class TestTiers(unittest.TestCase):
    def setUp(self):
        self.g = SnapshotGraph.from_path(FX / "snapshot.json")
        self.ms = Milestones.load(FX / "milestones.json")
        self.tiers = compute_tiers(self.g, self.ms)

    def test_raw_items_are_tier_zero(self):
        self.assertEqual(self.tiers["test:planks"], (0, None))
        self.assertEqual(self.tiers["test:wood_pick"][0], 0)

    def test_milestone_sets_tier_and_propagates(self):
        self.assertEqual(self.tiers["test:furnace"], (1, "test:furnace"))
        self.assertEqual(self.tiers["test:ingot"], (1, "test:furnace"))
        self.assertEqual(self.tiers["test:plate"], (2, "test:press"))
        self.assertEqual(self.tiers["test:circuit"], (2, "test:press"))

    def test_tag_takes_earliest_alternative(self):
        # c:gems = gem_a (loot, tier 0) or gem_b (needs a plate, tier 2)
        self.assertEqual(self.tiers["test:gadget"][0], 0)

    def test_unobtainable_item_is_absent(self):
        self.assertNotIn("test:island", self.tiers)

    def test_chapter_tier_mapping(self):
        self.assertEqual(self.ms.chapter_tier("c2_furnace"), 1)
        self.assertIsNone(self.ms.chapter_tier("zz_side"))

    def test_cycle_does_not_hang(self):
        snap = json.loads((FX / "snapshot.json").read_text())
        snap["recipes"]["test:cyc_a"] = {"ingredients": [{"item": "test:cyc_b"}], "result": {"id": "test:cyc_a"}}
        snap["recipes"]["test:cyc_b"] = {"ingredients": [{"item": "test:cyc_a"}], "result": {"id": "test:cyc_b"}}
        g = SnapshotGraph(snap)
        t = compute_tiers(g, self.ms)
        self.assertNotIn("test:cyc_a", t)

    def test_mods_needed_takes_the_route_with_fewest_mods(self):
        snap = json.loads((FX / "snapshot.json").read_text())
        snap["recipes"]["a:widget"] = {"type": "a:press", "ingredients": [{"item": "test:planks"}], "result": {"id": "a:widget"}}
        snap["recipes"]["b:gear_milled"] = {"type": "c:mill", "ingredients": [{"item": "a:widget"}], "result": {"id": "b:gear"}}
        snap["recipes"]["b:gear"] = {"type": "minecraft:crafting_shapeless", "ingredients": [{"item": "test:planks"}], "result": {"id": "b:gear"}}
        snap["items"].update({"a:widget": {}, "b:gear": {}})          # a capture lists every item its recipes make
        need = mods_needed(SnapshotGraph(snap))
        self.assertEqual(need["a:widget"], {"a", "minecraft", "test"})  # its own mod, its machine, and the planks (crafted)
        self.assertEqual(need["b:gear"], {"b", "minecraft", "test"})    # the crafting route beats the mill (a, b, c, test)
        self.assertNotIn("test:island", need)                           # unreachable stays out

    def test_shaped_key_slots(self):
        r = {"pattern": ["II"], "key": {"I": {"tag": "c:ingots"}}, "result": {"id": "x:y"}}
        self.assertEqual(ingredient_slots(r), [["#c:ingots"]])


from verdant import has_quest_reader  # noqa: E402


@unittest.skipUnless(has_quest_reader(), "needs the FTB Quests reader from cp-verdant: set CP_VERDANT_ROOT")
class TestViolations(unittest.TestCase):
    def setUp(self):
        self.g = SnapshotGraph.from_path(FX / "snapshot.json")
        self.ms = Milestones.load(FX / "milestones.json")
        self.rep = tier_violations(self.g, self.ms, FX / "chapters")

    def test_quest_items_read_tasks_and_rewards(self):
        rows = quest_items(FX / "chapters")
        self.assertIn(
            {"chapter": "c1_start", "quest": "0000000000000A02", "role": "reward", "item": "test:plate"}, rows
        )

    def test_flags_reward_needing_later_tier(self):
        hit = [v for v in self.rep["violations"] if v["quest"] == "0000000000000A02"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["item"], "test:plate")
        self.assertEqual(hit[0]["role"], "reward")
        self.assertEqual((hit[0]["chapter_tier"], hit[0]["item_tier"]), (0, 2))
        self.assertEqual(hit[0]["milestone"], "test:press")

    def test_flags_task_needing_later_tier(self):
        hit = [v for v in self.rep["violations"] if v["quest"] == "0000000000000B02"]
        self.assertEqual([(v["chapter_tier"], v["item_tier"]) for v in hit], [(1, 2)])

    def test_no_false_positives(self):
        quests = {v["quest"] for v in self.rep["violations"]}
        self.assertEqual(quests, {"0000000000000A02", "0000000000000B02"})

    def test_unresolved_and_skipped(self):
        self.assertEqual([u["item"] for u in self.rep["unresolved"]], ["test:island"])
        self.assertEqual(self.rep["skipped_unmapped_chapters"], 1)
        self.assertEqual(self.rep["milestones_status"], "proposed")


class TestPropose(unittest.TestCase):
    def setUp(self):
        self.g = SnapshotGraph.from_path(FX / "snapshot.json")

    def test_depths(self):
        d = depths(self.g)
        self.assertEqual(d["test:log"], 0)
        self.assertEqual(d["test:planks"], 1)
        self.assertGreater(d["test:plate"], d["test:ingot"])

    def test_propose_shape(self):
        out = propose(self.g, "test", bands=2, per_band=2)
        self.assertEqual(out["status"], "proposed")
        self.assertEqual(len(out["tiers"]), 3)
        self.assertEqual(out["tiers"][0]["milestones"], [])
        picked = [m for t in out["tiers"] for m in t["milestones"]]
        self.assertTrue(picked)
        self.assertNotIn("test:island", picked)
        self.assertLessEqual(max(len(t["milestones"]) for t in out["tiers"]), 2)


if __name__ == "__main__":
    unittest.main()


class TestModRecipeShapes(unittest.TestCase):
    """PF-87: outputs and item inputs are read whichever key the mod uses; fluids and chemicals are not items."""
    CRUSH = {"type": "create:crushing", "ingredients": [{"item": "m:ore"}],
             "results": [{"count": 2, "id": "m:crushed"}, {"chance": 0.75, "id": "m:xp"}]}
    INFUSE = {"type": "mekanism:metallurgic_infusing", "chemical_input": {"amount": 10, "tag": "mekanism:redstone"},
              "item_input": {"count": 1, "tag": "c:ingots/copper"}, "output": {"count": 1, "id": "m:alloy"}}
    MI = {"type": "modern_industrialization:macerator", "item_inputs": [{"item": "m:ore", "amount": 1}],
          "fluid_inputs": [{"fluid": "m:water", "amount": 100}], "item_outputs": [{"item": "m:dust", "amount": 2}]}
    PRESS = {"type": "ae2:inscriber", "ingredients": {"top": {"item": "m:press"}, "middle": {"item": "m:gem"}},
             "result": {"id": "m:circuit"}}
    COMPOUND = {"type": "create:crushing", "results": [{"id": "m:plate"}],
                "ingredients": [{"type": "neoforge:compound", "ingredients": [{"item": "m:a"}, {"item": "m:b"}]}]}

    def test_outputs(self):
        from graph import _result_id
        self.assertEqual([_result_id(r) for r in (self.CRUSH, self.INFUSE, self.MI, self.PRESS)],
                         ["m:crushed", "m:alloy", "m:dust", "m:circuit"])
        self.assertIsNone(_result_id({"type": "x:melt", "result": {"fluid": "m:lava", "amount": 100}}))
        reaction = {"type": "mekanism:reaction", "chemical_output": {"amount": 1000, "id": "m:waste"},
                    "item_input": {"tag": "c:dusts/fluorite"}, "item_output": {"count": 1, "id": "m:pellet"}}
        self.assertEqual(_result_id(reaction), "m:pellet")          # the chemical output is not the item

    def test_inputs(self):
        self.assertEqual(ingredient_slots(self.INFUSE), [["#c:ingots/copper"]])   # the chemical is not a slot
        self.assertEqual(ingredient_slots(self.MI), [["m:ore"]])                  # nor the fluid
        self.assertEqual(ingredient_slots(self.PRESS), [["m:press"], ["m:gem"]])
        self.assertEqual(ingredient_slots(self.COMPOUND), [["m:a", "m:b"]])

    def test_unreadable_inputs_are_not_free(self):
        snap = {"items": {"m:ore": {}, "m:crushed": {}, "m:thing": {}}, "recipes": {
            "a": self.CRUSH, "b": {"type": "x:odd", "mystery": {"item": "m:ore"}, "result": {"id": "m:thing"}}},
            "sources": {"blocks": {"t": {"pools": [{"entries": [{"type": "minecraft:item", "name": "m:ore"}]}]}}}}
        t = compute_tiers(SnapshotGraph(snap), Milestones({"tiers": [{"name": "0"}]}))
        self.assertIn("m:crushed", t)
        self.assertNotIn("m:thing", t)


class TestWorldMade(unittest.TestCase):
    """A recipe done to a block in the world is obtainable; items given from the start seed the ages."""
    def test_crook_on_leaves_and_given_items(self):
        snap = {"items": {"m:worm": {}, "m:thing": {}}, "recipes": {
            "crook": {"type": "x:crook", "block_predicate": {"block_tag": "minecraft:leaves"}, "result": {"id": "m:worm"}},
            "hand": {"type": "packforge:by_hand", "ingredients": [{"item": "packforge:world"}], "result": {"id": "m:thing"}}}}
        g = SnapshotGraph(snap)
        ms = Milestones({"tiers": [{"name": "0"}]})
        self.assertIn("m:worm", compute_tiers(g, ms))
        self.assertNotIn("m:thing", compute_tiers(g, ms))
        self.assertIn("m:thing", compute_tiers(g, ms, given={"packforge:world"}))
