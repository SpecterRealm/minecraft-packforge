"""Tests for the tier x lane grid, the mod assignment file and the coverage command (CP-474)."""
from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graph import SnapshotGraph  # noqa: E402
from lanes import Assignment, AssignmentError, coverage, mod_slugs  # noqa: E402
from tiers import Milestones, tier_violations  # noqa: E402

TESTS = Path(__file__).parent
FX = TESTS / "fixtures"
REPO = TESTS.parent.parent.parent


def cell(rep, pack, tier, lane):
    p = next(x for x in rep["packs"] if x["pack"] == pack)
    return p["rows"][tier]["cells"][lane]


class TestGridMilestones(unittest.TestCase):
    def setUp(self):
        self.ms = Milestones.load(FX / "tiers" / "milestones_grid.json")

    def ids(self, idx, lane):
        return [e["item"] for e in self.ms.cell_entries(idx, lane)]

    def test_cell_is_shared_plus_lane_entries(self):
        self.assertEqual(self.ids(1, "x"), ["test:furnace"])
        self.assertEqual(self.ids(2, "x"), ["test:press"])
        self.assertEqual(self.ids(2, "y"), ["test:arena_loot"])

    def test_only_gates_set_item_tiers(self):
        # the activity entry fills lane y's cell but is not a progression requirement
        self.assertEqual(self.ms.item_tier, {"test:furnace": 1, "test:press": 2})
        self.assertEqual(self.ms.tier_items(2), ["test:press"])

    def test_a_bare_item_id_is_a_gate(self):
        ms = Milestones({"tiers": [{"id": "t0", "milestones": ["a:b"], "shared": ["a:c"]}]})
        self.assertEqual(ms.item_tier, {"a:b": 0, "a:c": 0})

    def test_unknown_kind_is_refused(self):
        with self.assertRaises(ValueError):
            Milestones({"tiers": [{"id": "t0", "milestones": [{"item": "a:b", "kind": "boss"}]}]})

    def test_item_in_two_lanes_counts_once(self):
        data = json.loads((FX / "tiers" / "milestones_grid.json").read_text())
        data["tiers"][2]["cells"]["y"] = [{"item": "test:press", "kind": "gate"}]
        ms = Milestones(data)
        self.assertEqual(ms.item_tier["test:press"], 2)
        self.assertEqual(ms.tier_items(2), ["test:press"])

    def test_gate_wins_over_activity_for_the_same_item(self):
        data = json.loads((FX / "tiers" / "milestones_grid.json").read_text())
        data["tiers"][2]["cells"]["y"] = [{"item": "test:press", "kind": "activity"}]
        ms = Milestones(data)
        self.assertEqual(ms.item_tier["test:press"], 2)

    def test_lane_can_opt_out_of_shared_entries(self):
        data = json.loads((FX / "tiers" / "milestones_grid.json").read_text())
        data["lanes"][1]["shared"] = False
        ms = Milestones(data)
        self.assertEqual([e["item"] for e in ms.cell_entries(1, "y")], [])
        self.assertEqual([e["item"] for e in ms.cell_entries(1, "x")], ["test:furnace"])

    def test_undeclared_lane_is_refused(self):
        data = json.loads((FX / "tiers" / "milestones_grid.json").read_text())
        data["tiers"][2]["cells"]["z"] = ["test:press"]
        with self.assertRaises(ValueError):
            Milestones(data)

    def test_tier_violations_run_on_the_grid(self):
        g = SnapshotGraph.from_path(FX / "tiers" / "snapshot.json")
        flat = tier_violations(g, Milestones.load(FX / "tiers" / "milestones.json"), FX / "tiers" / "chapters")
        grid = tier_violations(g, self.ms, FX / "tiers" / "chapters")
        self.assertEqual(grid["violations"], flat["violations"])
        self.assertEqual({v["quest"] for v in grid["violations"]}, {"0000000000000A02", "0000000000000B02"})
        # an activity item in a quest is not checked as a requirement of the milestones
        self.assertNotIn("test:arena_loot", {v["item"] for v in grid["violations"]})
        self.assertEqual(grid["skipped_unmapped_chapters"], 1)


class TestCoverage(unittest.TestCase):
    def setUp(self):
        self.ms = Milestones.load(FX / "lanes" / "milestones.json")
        self.asg = Assignment.load(FX / "lanes" / "assignment.json")
        self.rep = coverage(self.ms, self.asg, thin=2)

    def test_known_gap_is_empty_in_every_pack_that_owns_the_lane(self):
        flags = {(f["pack"], f["tier"], f["lane"]): f["status"] for f in self.rep["flags"]}
        self.assertEqual(flags[("pa", 4, "x")], "empty")
        self.assertEqual(flags[("pb", 4, "y")], "empty")
        self.assertEqual(flags[("u", 4, "x")], "empty")
        self.assertEqual(flags[("u", 4, "y")], "empty")

    def test_thin_cell(self):
        # pa x t1: only the shared furnace, no mods
        self.assertEqual(cell(self.rep, "pa", 1, "x")["status"], "thin")
        # pb y t2: no milestone, one candidate (m2, sub-pack undecided, lane y feeds pb)
        c = cell(self.rep, "pb", 2, "y")
        self.assertEqual((len(c["entries"]), c["mods"], c["candidates"], c["status"]), (0, [], ["m2"], "thin"))

    def test_assigned_mod_and_milestones_fill_a_cell(self):
        c = cell(self.rep, "pa", 2, "x")
        self.assertEqual(([e["item"] for e in c["entries"]], c["mods"], c["count"], c["status"]), (["test:press", "test:plate"], ["m1"], 3, "ok"))
        self.assertEqual((c["gates"], c["activities"]), (2, 0))

    def test_liminal_counts_every_mod(self):
        self.assertEqual(cell(self.rep, "u", 2, "y")["mods"], ["m2"])
        self.assertEqual(cell(self.rep, "u", 3, "y")["mods"], ["m3", "m5"])

    def test_decided_pack_list_excludes_the_mod_from_other_subpacks(self):
        # m3 goes to Liminal only (packs []): neither assigned nor a candidate in pb
        c = cell(self.rep, "pb", 3, "y")
        self.assertEqual((c["mods"], c["candidates"]), ([], ["m5"]))

    def test_sub_pack_is_not_flagged_outside_its_own_lane(self):
        self.assertEqual(cell(self.rep, "pa", 2, "y")["status"], "off-lane")
        self.assertFalse([f for f in self.rep["flags"] if f["pack"] == "pa" and f["lane"] == "y"])

    def test_lane_neutral_tier_is_never_flagged(self):
        self.assertEqual(cell(self.rep, "u", 0, "x")["status"], "neutral")
        self.assertFalse([f for f in self.rep["flags"] if f["tier"] == 0])

    def test_activity_entry_fills_a_combat_cell_for_coverage(self):
        c = cell(self.rep, "u", 2, "c")
        self.assertEqual((c["gates"], c["activities"], c["mods"], c["count"], c["status"]), (0, 1, ["m7"], 2, "ok"))

    def test_mod_entries_place_a_mod_per_feature_in_several_tiers(self):
        self.assertEqual(cell(self.rep, "u", 2, "c")["mods"], ["m7"])
        self.assertEqual(cell(self.rep, "u", 4, "c")["mods"], ["m7"])
        self.assertEqual(cell(self.rep, "u", 3, "c")["mods"], [])

    def test_lane_without_a_sub_pack_is_flagged_in_the_union_only(self):
        flagged = {(f["pack"], f["tier"]) for f in self.rep["flags"] if f["lane"] == "c"}
        self.assertEqual({p for p, _ in flagged}, {"u"})
        self.assertIn(("u", 1), flagged)  # shared entries do not fill the combat lane
        self.assertEqual(cell(self.rep, "pa", 2, "c")["status"], "off-lane")

    def test_shared_activity_lane_is_in_every_packs_grid_and_flagged_there(self):
        data = json.loads((FX / "lanes" / "milestones.json").read_text())
        data["lanes"][2]["all_packs"] = True
        rep = coverage(Milestones(data), self.asg, thin=2)
        for pack in ("pa", "pb", "u"):
            self.assertNotEqual(cell(rep, pack, 2, "c")["status"], "off-lane", pack)
        self.assertEqual(cell(rep, "pa", 1, "c")["status"], "empty")
        flagged = {f["pack"] for f in rep["flags"] if f["lane"] == "c"}
        self.assertEqual(flagged, {"pa", "pb", "u"})
        packs = {p["pack"]: p["home_lane"] for p in rep["packs"]}
        self.assertEqual(packs["pa"], ["x", "c"])
        self.assertEqual(packs["pb"], ["y", "c"])
        self.assertTrue([ln for ln in rep["lanes"] if ln["id"] == "c"][0]["all_packs"])
        # the other lanes are unchanged: pa is still not flagged in lane y
        self.assertFalse([f for f in rep["flags"] if f["pack"] == "pa" and f["lane"] == "y"])

    def test_lane_without_all_packs_flag_stays_off_lane_for_sub_packs(self):
        self.assertFalse([ln for ln in self.rep["lanes"] if ln["all_packs"]])

    def test_confirmed_grid_prints_no_provisional_line(self):
        data = json.loads((FX / "lanes" / "milestones.json").read_text())
        data["status"] = "confirmed"
        tmp = TESTS / "fixtures" / "lanes" / "_confirmed_tmp.json"
        tmp.write_text(json.dumps(data))
        try:
            code, text = TestCoverageCommand.run_cmd(self, str(tmp), str(FX / "lanes" / "assignment.json"), None, 2, False, "text")
        finally:
            tmp.unlink()
        self.assertEqual(code, 0)
        self.assertNotIn("PROVISIONAL", text)

    def test_unplaced_mods(self):
        self.assertEqual(self.rep["mods"], {"total": 7, "placed": 5, "unplaced": {"lane_only": 0, "tier_only": 1, "neither": 1}})

    def test_drift_against_the_mods_folder(self):
        rep = coverage(self.ms, self.asg, mod_files=["m1", "m2", "m3", "m4", "m5", "m7", "extra"])
        self.assertEqual(rep["drift"], {"not_in_assignment": ["extra"], "not_in_mods": ["m6"]})

    def test_problem_for_unknown_lane_or_tier(self):
        data = json.loads((FX / "lanes" / "assignment.json").read_text())
        data["mods"]["m1"]["lanes"] = ["nope"]
        data["mods"]["m2"]["tiers"] = [9]
        data["mods"]["m7"]["entries"][0]["lane"] = "zzz"
        rep = coverage(self.ms, Assignment(data))
        self.assertEqual(rep["problems"], ["m1: unknown lane 'nope'", "m2: unknown tier 9", "m7: unknown lane 'zzz'"])

    def test_bad_entry_kind_is_refused(self):
        with self.assertRaises(AssignmentError):
            Assignment({"mods": {"m": {"entries": [{"lane": "x", "tier": 1, "kind": "boss"}]}}})

    def test_bad_role_is_refused(self):
        with self.assertRaises(AssignmentError):
            Assignment({"mods": {"m": {"role": "boss"}}})

    def test_flat_milestones_file_is_not_a_grid(self):
        with self.assertRaises(AssignmentError):
            coverage(Milestones.load(FX / "tiers" / "milestones.json"), self.asg)


def _load_package():
    """Register tools/cp-analysis as tools.cp_analysis (what conftest.py does for pytest)."""
    import importlib.util
    import types

    if "tools.cp_analysis" in sys.modules:
        return
    pkg = TESTS.parent
    if "tools" not in sys.modules:
        t = types.ModuleType("tools")
        t.__path__ = [str(pkg.parent)]
        sys.modules["tools"] = t
    spec = importlib.util.spec_from_file_location("tools.cp_analysis", pkg / "__init__.py", submodule_search_locations=[str(pkg)])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tools.cp_analysis"] = mod
    spec.loader.exec_module(mod)


class TestCoverageCommand(unittest.TestCase):
    def run_cmd(self, *argv):
        _load_package()
        from tools.cp_analysis.commands.coverage import run as run_coverage

        buf = io.StringIO()
        with redirect_stdout(buf):
            code = run_coverage(*argv)
        return code, buf.getvalue()

    def test_text_and_json(self):
        m, a = str(FX / "lanes" / "milestones.json"), str(FX / "lanes" / "assignment.json")
        code, text = self.run_cmd(m, a, None, 2, False, "text")
        self.assertEqual(code, 0)
        self.assertIn("PROVISIONAL", text)
        self.assertIn("0+0+0 EMPTY", text)
        self.assertIn("pa: T4 Late / x is EMPTY (0)", text)
        self.assertIn("1(1act)+1+0", text)
        code, js = self.run_cmd(m, a, None, 2, False, "json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(js)["thin_below"], 2)

    def test_strict_fails_on_a_flag_and_drift_fails_by_default(self):
        m, a = str(FX / "lanes" / "milestones.json"), str(FX / "lanes" / "assignment.json")
        self.assertEqual(self.run_cmd(m, a, None, 2, True, "text")[0], 1)
        mods = FX / "lanes" / "mods"
        self.assertEqual(self.run_cmd(m, a, str(mods), 2, False, "text")[0], 1)

    def test_missing_file(self):
        self.assertEqual(self.run_cmd("nope.json", "nope2.json", None, 2, False, "text")[0], 2)


@unittest.skipUnless((REPO / "packs" / "liminal" / "mods").is_dir(), "no Liminal pack in this checkout")
class TestShippedData(unittest.TestCase):
    """The committed grid and assignment match each other and Liminal's mods folder."""

    def setUp(self):
        self.ms = Milestones.load(REPO / "tools" / "cp-analysis" / "milestones" / "liminal.json")
        self.asg = Assignment.load(REPO / "tools" / "series" / "mod-assignment.json")

    def test_every_liminal_mod_has_one_entry(self):
        self.assertEqual(sorted(self.asg.mods), mod_slugs(REPO / "packs" / "liminal" / "mods"))

    def test_assignment_uses_only_lanes_and_tiers_of_the_grid(self):
        rep = coverage(self.ms, self.asg)
        self.assertEqual(rep["problems"], [])

    def test_every_grid_entry_is_in_a_lane_or_shared_and_tagged(self):
        for t in self.ms.tiers:
            self.assertFalse(t.get("milestones"), f"{t['id']} has a flat milestones list; use shared or cells")
            for raw in t.get("shared", []) + [e for cell_ in t.get("cells", {}).values() for e in cell_]:
                self.assertIsInstance(raw, dict, f"{t['id']}: {raw!r} is not tagged")
                self.assertIn(raw.get("kind"), ("gate", "activity"))

    def test_grid_lanes_and_the_sub_packs_they_feed(self):
        self.assertEqual(
            [(ln["id"], ln["pack"]) for ln in self.ms.lanes],
            [("mechanical", "verdant"), ("magic", "elysian"), ("lab", "influx"), ("combat", None)],
        )

    def test_grid_is_confirmed_and_combat_is_a_shared_lane(self):
        self.assertEqual(self.ms.status, "confirmed")
        self.assertTrue(self.ms.confirmed)
        self.assertEqual([ln["id"] for ln in self.ms.lanes if ln.get("all_packs")], ["combat"])

    def test_shipped_coverage_shows_combat_in_every_pack_with_no_provisional(self):
        rep = coverage(self.ms, self.asg)
        for p in rep["packs"]:
            for row in p["rows"]:
                if not row["lane_neutral"]:
                    self.assertNotEqual(row["cells"]["combat"]["status"], "off-lane", (p["pack"], row["tier"]))
        code, text = TestCoverageCommand.run_cmd(
            self, str(REPO / "tools/cp-analysis/milestones/liminal.json"), str(REPO / "tools/series/mod-assignment.json"), None, 3, False, "text"
        )
        self.assertNotIn("PROVISIONAL", text)

    def test_combat_entries_are_activities_until_the_data_shows_a_gate(self):
        for t in self.ms.tiers:
            for raw in t.get("cells", {}).get("combat", []):
                self.assertEqual(raw["kind"], "activity", raw["item"])

    def test_ironwood_ingot_is_not_a_milestone(self):
        self.assertNotIn("twilightforest:ironwood_ingot", [e["item"] for i in range(len(self.ms.tiers)) for e in self.ms.tier_entries(i)])


if __name__ == "__main__":
    unittest.main()
