"""The web server's own logic: recipe wording, machine-recipe inputs, the modpack page profile."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402


class RecipeAmount(unittest.TestCase):
    def test_binomial_rolls(self):
        r = {"result_amount": {"type": "minecraft:binomial", "n": 7, "p": 0.06}}
        self.assertEqual(server._recipe_amount(r), "7 rolls at 6% each (about 0.4)")

    def test_single_roll_is_a_chance(self):
        r = {"result_amount": {"type": "minecraft:binomial", "n": 1, "p": 0.1}}
        self.assertEqual(server._recipe_amount(r), "10% chance")

    def test_uniform_range(self):
        self.assertEqual(server._recipe_amount({"result_amount": {"type": "minecraft:uniform", "min": 1, "max": 3}}), "1–3")

    def test_count_and_nothing(self):
        self.assertEqual(server._recipe_amount({"result": {"id": "x:y", "count": 4}}), "×4")
        self.assertEqual(server._recipe_amount({"result": {"id": "x:y"}}), "")


class RecipeInputs(unittest.TestCase):
    def test_sieve_names_ingredient_and_mesh(self):
        r = {"type": "exdeorum:sieve", "ingredient": {"tag": "c:sands"}, "mesh": {"item": "exdeorum:diamond_mesh"},
             "result": {"id": "minecraft:ender_pearl"}, "result_amount": {"type": "minecraft:binomial", "n": 1, "p": 0.1}}
        self.assertEqual(server._recipe_inputs(r), [{"item": None, "tag": "c:sands", "role": "ingredient"},
                                                    {"item": "exdeorum:diamond_mesh", "tag": None, "role": "mesh"}])

    def test_crafting_grid_keys_are_not_inputs_here(self):
        r = {"type": "minecraft:crafting_shaped", "key": {"#": {"item": "minecraft:stick"}}, "pattern": ["#"],
             "result": {"id": "minecraft:ladder"}}
        self.assertEqual(server._recipe_inputs(r), [])


class MadeBy(unittest.TestCase):
    RECIPES = {
        "c:cut": {"type": "create:cutting", "ingredients": [{"item": "m:log"}], "results": [{"id": "m:plank", "count": 4}]},
        "mi:mac": {"type": "modern_industrialization:macerator", "item_inputs": [{"item": "m:log", "amount": 1}],
                   "item_outputs": [{"item": "m:plank", "amount": 2}]},
    }

    def _pack(self):
        ns = SimpleNamespace(recipes=self.RECIPES, tags={"item": {}}, items={}, name_of=lambda i: i)
        server.PackData._build_indexes(ns)
        return ns

    def test_results_lists_and_item_outputs_are_made_by(self):
        self.assertEqual(self._pack().recipes_by_result["m:plank"], ["c:cut", "mi:mac"])

    def test_an_output_is_not_one_of_its_own_inputs(self):
        r = self.RECIPES["mi:mac"]
        self.assertEqual([i["item"] for i in server._recipe_inputs(r)], ["m:log"])
        self.assertNotIn(("m:plank", "mi:mac"), self._pack().recipe_roles)


class CheckRecipe(unittest.TestCase):
    def _pack(self, recipes=None, layers=None):
        recipes = recipes or {}
        by_result = {}
        for rid, r in recipes.items():
            by_result.setdefault(r["result"]["id"], []).append(rid)
        ns = SimpleNamespace(recipes=recipes, recipes_by_result=by_result, item_to_layer=layers or {"m:gem": 0},
                             tag_to_items={}, tags={"item": {}}, given_items={"m:gem"}, name_of=lambda i: i,
                             stations=None, layer_to_tier={0: "t0", 3: "t1"}, layers=[[]] * 6)
        ns._recipe_reach = lambda r, without=None: server.PackData._recipe_reach(ns, r, without)
        ns.recipe_layer = lambda r, i: server.PackData.recipe_layer(ns, r, i)
        return ns

    def test_layer_follows_the_latest_input(self):
        shaped = lambda res, **key: {"type": "minecraft:crafting_shaped", "pattern": ["".join(key)],
                                     "key": {k: {"item": v} for k, v in key.items()}, "result": {"id": res}}
        pack = self._pack({"m:pick_r": shaped("m:pick", A="m:gem", B="m:stick")},
                          {"m:gem": 0, "m:stick": 1, "m:pick": 2, "m:plate": 4})
        gated = server.PackData.recipe_layer(pack, shaped("m:pick", A="m:gem", B="m:plate"), "m:pick_r")
        self.assertEqual((gated["before"], gated["after"], gated["tier_before"], gated["tier_after"]), (2, 5, "t0", "t1"))
        self.assertEqual(gated["set_by"], [{"item": "m:plate", "kind": "input", "layer": 4}])
        second = server.PackData.recipe_layer(pack, shaped("m:pick", A="m:gem", B="m:plate"), None)
        self.assertEqual((second["this"], second["others"], second["after"]), (5, 2, 2))   # the easy recipe still exists
        loop = server.PackData.recipe_layer(pack, shaped("m:pick", A="m:gem", B="m:pick"), "m:pick_r")
        self.assertEqual((loop["this"], loop["after"]), (None, None))                     # needs itself: never

    def test_invalid_recipe_reports_the_error(self):
        got = server.PackData.check_recipe(self._pack(), {"type": "minecraft:crafting_shaped"}, None)
        self.assertEqual(got["problems"], [])
        self.assertIn("result", got["error"])

    def test_problems_come_back(self):
        r = {"type": "minecraft:crafting_shaped", "pattern": ["AB"], "key": {"A": {"item": "m:gem"}, "B": {"item": "m:pick"}},
             "result": {"id": "m:pick"}}
        got = server.PackData.check_recipe(self._pack(), r, None)
        self.assertEqual([p["code"] for p in got["problems"]], ["needs_itself"])


class LayerImpact(unittest.TestCase):
    def test_moved_lost_and_found(self):
        pack = SimpleNamespace(item_to_layer={"m:a": 0, "m:b": 4, "m:d": 2}, name_of=lambda i: i.upper())
        got = server.PackData.layer_impact(pack, {"m:a": 0, "m:b": 2, "m:c": 3, "m:d": 5})
        self.assertEqual((got["moved_count"], got["later"], got["earlier"]), (2, 1, 1))
        self.assertEqual(got["moved"][0], {"item": "m:b", "from": 2, "to": 4, "name": "M:B"})     # latest move first
        self.assertEqual([x["item"] for x in got["lost"]], ["m:c"])
        self.assertEqual(got["found_count"], 0)


class PackProfile(unittest.TestCase):
    def _pack(self, readme: str, toml: str = 'name = "Test Pack"\nauthor = "Someone"\nversion = "1.0"\n', art=()):
        d = Path(tempfile.mkdtemp())
        (d / "pack.toml").write_text(toml)
        (d / "README.md").write_text(readme)
        (d / "site" / "assets").mkdir(parents=True)
        for f in art:
            (d / "site" / "assets" / f).write_bytes(b"\x89PNG")
        return SimpleNamespace(pack_dir=d, pack="test", _read=server.PackData._read)

    def test_reads_name_links_blurb_and_art(self):
        readme = ("# Test Pack\n\n**A short tagline.**\n\n**CurseForge:** [x](https://www.curseforge.com/minecraft/modpacks/test-pack)\n\n"
                  "## What this is\n\nFirst paragraph.\n\nSecond [linked](https://example.org) paragraph.\n\n## Install\n\nSteps.\n"
                  "Mods: https://www.curseforge.com/minecraft/mc-mods/some-mod https://fonts.googleapis.com\n")
        p = server.PackData.pack_profile(self._pack(readme, art=("logo.png", "hero-test.png")))
        self.assertEqual((p["name"], p["author"], p["version"]), ("Test Pack", "Someone", "1.0"))
        self.assertEqual(p["tagline"], "A short tagline.")
        self.assertEqual(p["about"], ["First paragraph.", "Second linked paragraph."])
        self.assertEqual([l["kind"] for l in p["links"]], ["curseforge"])       # mod pages and fonts are not the pack's links
        self.assertEqual(p["art"], {"logo": "/packart/logo.png", "hero": "/packart/hero-test.png"})

    def test_missing_files_give_an_empty_profile(self):
        d = Path(tempfile.mkdtemp())
        p = server.PackData.pack_profile(SimpleNamespace(pack_dir=d, pack="none", _read=server.PackData._read))
        self.assertEqual((p["name"], p["links"], p["art"], p["about"]), ("none", [], {}, []))


class TagEdits(unittest.TestCase):
    """A tiny real pack: tag edits reach the indexes, the layers and the file, and revert cleanly."""
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        ws = Path(self.dir.name) / "ws"
        (ws / "capture").mkdir(parents=True)
        snap = {"meta": {}, "items": {i: {} for i in ("m:ore", "m:ingot", "m:gem", "m:tool")},
                "recipes": {"m:tool_r": {"type": "minecraft:crafting_shapeless", "ingredients": [{"tag": "packforge:shiny"}],
                                         "result": {"id": "m:tool"}},
                            "m:ingot_r": {"type": "minecraft:smelting", "ingredient": {"item": "m:ore"},
                                          "result": {"id": "m:ingot"}}},
                "tags": {"item": {"c:gems": ["m:gem"], "c:ores": ["m:ore"]}}}
        (ws / "capture" / "current.json").write_text(json.dumps(snap))
        (ws / "layers.json").write_text(json.dumps({"raw_items": ["m:ore", "m:gem"]}))
        self.ref = server.PackRef(name="t", repo=Path(self.dir.name), pack_dir=Path(self.dir.name) / "pack", workspace_dir=ws)
        self.pd = self._load()

    def _load(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return server.PackData(self.ref)

    def tearDown(self):
        self.dir.cleanup()

    def test_used_in_follows_tags(self):
        pd = self.pd
        self.assertEqual(pd.get_item_detail("m:ingot")["used_in_total"], 0)
        pd.tag_add("packforge:shiny", ["m:gem"])
        pd.tag_add("packforge:shiny", ["m:ingot"])                                 # not the tag's first member
        d = pd.get_item_detail("m:ingot")
        self.assertEqual([r["id"] for r in d["used_in"]], ["m:tool_r"])
        self.assertEqual(d["used_in_total"], 1)
        pd.tag_revert("packforge:shiny")
        self.assertEqual(pd.get_item_detail("m:ingot")["used_in_total"], 0)

    def test_pack_lean_splits_each_mods_vote_by_share(self):
        pd = self.pd
        for item, label in (("m:ore", "Raw materials"), ("m:gem", "Raw materials"), ("m:ingot", "Raw materials"), ("m:tool", "Storage")):
            self.assertIsNone(pd.label_items([item], [label])[1])
        lean = pd.pack_lean()
        self.assertEqual(lean["mods"], 1)
        self.assertGreater(len(lean["groups"]), 1)                                   # one mod, its vote split
        self.assertAlmostEqual(sum(g["mods"] for g in lean["groups"]), 1.0, delta=0.05 * len(lean["groups"]))
        self.assertTrue(all(0 < g["mods"] < 1 for g in lean["groups"]))
        self.assertEqual(lean["groups"][0]["group"], server._cat.label_group("Raw materials"))   # 3 of 4 items lead

    def test_reports(self):
        pd = self.pd
        counts = {r["id"]: r["count"] for r in pd.reports()}
        self.assertEqual(counts["items-no-tags"], 2)                                   # m:ingot, m:tool
        self.assertEqual([r["id"] for r in pd.report("items-no-tags")["rows"]], ["m:ingot", "m:tool"])
        pd.tag_add("c:ingots", ["m:ingot"])
        self.assertEqual(pd.report("items-no-tags")["total"], 1)                       # tag edits refresh it
        self.assertEqual(pd.report("items-no-tags", q="TOOL")["total"], 1)

    def test_bulk_labels_clear_the_report(self):
        pd = self.pd                                           # library lives beside the temp workspace
        before = pd.report("items-no-cats")["total"]
        reply, err = pd.label_items(["m:ore", "m:gem"], ["Raw materials"])
        self.assertIsNone(err)
        self.assertEqual(reply["labelled"], 2)
        self.assertEqual(pd.categories()["items"]["m:ore"]["categories"], ["Raw materials"])
        self.assertLessEqual(pd.report("items-no-cats")["total"], max(0, before - 0))
        self.assertNotIn("m:ore", [r["id"] for r in pd.report("items-no-cats")["rows"]])
        self.assertIsNotNone(pd.label_items(["m:ore"], ["Not a thing"])[1])

    def test_bulk_mod_labels(self):
        pd = self.pd
        reply, err = pd.label_mods(["m"], ["API and Library"])
        self.assertIsNone(err)
        self.assertEqual(server._lib.load(pd.library_dir, "m")["categories"], ["API and Library"])
        pd.label_mods(["m"], ["Storage"])                                             # adds, keeps the earlier label
        self.assertEqual(server._lib.load(pd.library_dir, "m")["categories"], ["API and Library", "Storage"])
        self.assertNotIn("m", [r["id"] for r in pd.report("mods-no-cats")["rows"]])
        self.assertIsNotNone(pd.label_mods(["m"], ["Nope"])[1])
        self.assertIsNotNone(pd.label_mods(["../x"], ["Storage"])[1])

    def test_mod_tags(self):
        pd = self.pd
        pd.tag_add("m:shiny", ["m:gem"])
        got = pd.mod_tags("m")
        self.assertEqual([t["id"] for t in got["named"]], ["m:shiny"])               # named by the mod
        self.assertEqual([(t["id"], t["mine"]) for t in got["member_of"]], [("c:gems", 1), ("c:ores", 1)])
        self.assertEqual(pd.tag_mods(), {"m": server._mod_display("m")})              # c: is no mod in this pack

    def test_retiring_a_recipe_reports_what_it_strands(self):
        before = dict(self.pd.item_to_layer)
        self.assertIsNone(self.pd.delete_recipe("m:ingot_r"))
        got = self.pd.layer_impact(before)
        self.assertEqual((got["lost_count"], [x["item"] for x in got["lost"]]), (1, ["m:ingot"]))

    def test_add_remove_revert(self):
        pd = self.pd
        self.assertNotIn("m:tool", pd.item_to_layer)                   # nothing fills packforge:shiny yet
        reply, err = pd.tag_add("packforge:shiny", ["m:ingot", "m:gem", "m:ingot"])
        self.assertIsNone(err)
        self.assertEqual(reply, {"ok": True, "tag": "packforge:shiny", "count": 2, "added": 2, "new": True, "edited": True})
        self.assertEqual(pd.tag_to_items["packforge:shiny"], ["m:ingot", "m:gem"])
        self.assertIn("packforge:shiny", pd.item_to_tags["m:gem"])
        self.assertIn("m:tool_r", pd.recipes_using_item["m:ingot"])        # a tag slot indexes its first member
        self.assertIn("m:tool", pd.item_to_layer)                      # the layers see the edited tag
        self.assertIn("packforge:shiny", pd.get_item_detail("m:gem")["tags"])
        self.assertEqual({t["id"]: (t["edited"], t["new"]) for t in pd.tag_list()}["packforge:shiny"], (True, True))
        self.assertEqual([i["id"] for i in pd.search_items("", "", "packforge:shiny", "", 50)[0]], ["m:ingot", "m:gem"])
        self.assertEqual(json.loads(self.ref.tag_edits_path.read_text())["tags"],
                         {"packforge:shiny": {"add": ["m:ingot", "m:gem"], "remove": []}})

        reply, err = pd.tag_remove("c:gems", ["m:gem"])
        self.assertEqual((reply["removed"], reply["count"], reply["new"]), (1, 0, False))
        self.assertNotIn("c:gems", pd.item_to_tags["m:gem"])
        self.assertEqual(pd.original_item_tags["c:gems"], ["m:gem"])     # the pack's own data is untouched

        self.assertIsNone(pd.tag_revert("c:gems")[1])
        self.assertIsNone(pd.tag_revert("packforge:shiny")[1])
        self.assertEqual(pd.tag_to_items["c:gems"], ["m:gem"])
        self.assertNotIn("packforge:shiny", pd.tag_to_items)
        self.assertNotIn("m:tool", pd.item_to_layer)
        self.assertEqual(json.loads(self.ref.tag_edits_path.read_text())["tags"], {})
        self.assertEqual(self._load().tag_to_items["c:gems"], ["m:gem"])   # reload agrees

    def test_edits_load_with_the_pack(self):
        self.pd.tag_add("c:ores", ["m:gem"])
        pd = self._load()
        self.assertEqual(pd.tag_to_items["c:ores"], ["m:ore", "m:gem"])
        self.assertEqual(pd.original_item_tags["c:ores"], ["m:ore"])

    def test_refusals(self):
        pd = self.pd
        self.assertIn("m:nope", pd.tag_add("c:gems", ["m:gem", "m:nope"])[1])
        self.assertIsNotNone(pd.tag_add("#c:gems", ["m:gem"])[1])
        self.assertIsNotNone(pd.tag_add("Bad Tag", ["m:gem"])[1])
        self.assertIsNotNone(pd.tag_add("c:gems", [])[1])
        self.assertIsNotNone(pd.tag_add("c:gems", "m:gem")[1])
        self.assertIsNotNone(pd.tag_remove("c:nothing", ["m:gem"])[1])
        self.assertIsNotNone(pd.tag_revert("c:gems")[1])                 # no edit to revert
        self.assertFalse(self.ref.tag_edits_path.exists())               # refusals write nothing

    def test_export_writes_the_tags_script(self):
        pd = self.pd
        pd.tag_add("packforge:shiny", ["m:gem"])
        pd._loot_export_files = lambda: {}
        r = pd.export_action("build", {})
        self.assertEqual(r["counts"]["tags"], 1)
        self.assertIn('event.add("packforge:shiny", ["m:gem"]);',
                      (self.ref.export_dir / server.packexport.TAGS_REL).read_text())
        pd._repo_target = lambda: None
        st = pd.export_status()
        self.assertEqual((st["edit_count"], st["tag_edit_count"], st["package_current"]), (0, 1, True))


if __name__ == "__main__":
    unittest.main()


class QuestMissingTests(unittest.TestCase):
    """A quest is a draft, kept out of export, until it has a chapter and at least one task."""

    def test_needs_chapter_and_task(self):
        from server import PackData
        self.assertEqual(PackData.quest_missing({"chapter": ""}, {"tasks": []}), ["chapter", "task"])
        self.assertEqual(PackData.quest_missing({"chapter": "0000000000000100"}, {"tasks": []}), ["task"])
        self.assertEqual(PackData.quest_missing({"chapter": "0000000000000100"}, {"tasks": [{"type": "checkmark"}]}), [])


class QuestRemoveTests(unittest.TestCase):
    """PF-85: taking a quest out never leaves a quest needing one that is gone, and export says if one does."""
    CH = """{
\tid: "0000000000000100"
\tfilename: "c"
\ttitle: "C"
\tquests: [
\t\t{ id: "0000000000000001", title: "A", x: 0.0d, y: 0.0d, tasks: [{ id: "0000000000000011", type: "checkmark" }] }
\t\t{ id: "0000000000000002", title: "B", x: 1.0d, y: 0.0d, dependencies: ["0000000000000001"], tasks: [{ id: "0000000000000012", type: "checkmark" }] }
\t\t{ id: "0000000000000003", title: "C", x: 2.0d, y: 0.0d, dependencies: ["0000000000000002"], tasks: [{ id: "0000000000000013", type: "checkmark" }] }
\t\t{ id: "0000000000000004", title: "K", x: 3.0d, y: 0.0d, tasks: [{ id: "0000000000000014", type: "checkmark" }] }
\t]
}
"""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        ws = Path(self.dir.name) / "ws"
        (ws / "capture").mkdir(parents=True)
        (ws / "capture" / "current.json").write_text(json.dumps({"meta": {}, "items": {}, "recipes": {}, "tags": {}}))
        (ws / "quests" / "chapters").mkdir(parents=True)
        (ws / "quests" / "chapters" / "c.snbt").write_text(self.CH)
        ref = server.PackRef(name="t", repo=Path(self.dir.name), pack_dir=Path(self.dir.name) / "pack", workspace_dir=ws)
        with contextlib.redirect_stdout(io.StringIO()):
            self.pd = server.PackData(ref)

    def tearDown(self):
        self.dir.cleanup()

    def deps(self, qid):
        return self.pd.quest_edit(qid)["quest"].get("dependencies", [])

    def test_dependents_get_what_it_needed(self):
        r = self.pd.quest_remove("0000000000000002")
        self.assertEqual(r["repointed"], ["0000000000000003"])
        self.assertEqual(self.deps("0000000000000003"), ["0000000000000001"])
        self.assertEqual(self.pd.export_quest_problems(), [])

    def test_replace_with_keeps_the_chain(self):
        self.pd.quest_remove("0000000000000002", keep="0000000000000004")
        self.assertEqual(self.deps("0000000000000003"), ["0000000000000004", "0000000000000001"])

    def test_keep_must_be_another_quest(self):
        with self.assertRaises(ValueError):
            self.pd.quest_remove("0000000000000002", keep="0000000000000002")

    def test_export_check_sees_untouched_quests(self):
        self.pd._quest_cut("0000000000000002")          # taken out the old way: C still needs B
        got = self.pd.export_quest_problems()
        self.assertEqual([(x["id"], x["kinds"]) for x in got], [("0000000000000003", ["needs_missing"])])


class ChapterDeleteTests(unittest.TestCase):
    """PF-84: chapters and empty chapter groups from the game can be deleted; export takes them out."""
    CH = QuestRemoveTests.CH
    setUp0 = QuestRemoveTests.setUp
    tearDown = QuestRemoveTests.tearDown

    def setUp(self):
        self.setUp0()
        q = Path(self.dir.name) / "ws" / "quests"
        (q / "chapters" / "c.snbt").write_text(self.CH.replace('\tfilename: "c"', '\tfilename: "c"\n\tgroup: "00000000000000A1"'))
        (q / "chapter_groups.snbt").write_text('{\n\tchapter_groups: [\n\t\t{ id: "00000000000000A1" }\n\t\t{ id: "00000000000000A2" }\n\t]\n}\n')
        (q / "lang").mkdir()
        (q / "lang" / "en_us.snbt").write_text('{\n\tchapter.0000000000000100.title: "C"\n\tchapter_group.00000000000000A2.title: "Empty"\n}\n')
        ref = self.pd.ref
        with contextlib.redirect_stdout(io.StringIO()):
            self.pd = server.PackData(ref)

    def test_live_chapter_goes_and_its_quests_wait(self):
        self.pd.chapter_delete("0000000000000100")
        self.assertNotIn("0000000000000100", self.pd.book().chapters)
        self.assertEqual(self.pd.draft_gone(), ["chapters/c.snbt"])
        self.assertEqual(self.pd.quest_export_removed(), ["config/ftbquests/quests/chapters/c.snbt"])
        self.assertEqual(self.pd.quest_edit("0000000000000001")["chapter"], "")
        self.assertNotIn("chapter.0000000000000100.title", self.pd.draft_files()["lang/en_us.snbt"])

    def test_group_with_chapters_is_kept(self):
        with self.assertRaises(ValueError):
            self.pd.group_delete("00000000000000A1")

    def test_empty_live_group_goes(self):
        self.pd.group_delete("00000000000000A2")
        files = self.pd.draft_files()
        self.assertNotIn("00000000000000A2", files["chapter_groups.snbt"])
        self.assertIn("00000000000000A1", files["chapter_groups.snbt"])
        self.assertNotIn("chapter_group.00000000000000A2.title", files["lang/en_us.snbt"])
        self.assertEqual([g["id"] for g in self.pd.book().tree()["groups"]], ["00000000000000A1"])


class RepeatOkTests(unittest.TestCase):
    """PF-86: a quest can be marked a repeat on purpose; the mark stays in the draft."""
    CH = QuestRemoveTests.CH
    setUp = QuestRemoveTests.setUp
    tearDown = QuestRemoveTests.tearDown

    def test_task_count_is_a_plain_number(self):
        self.assertEqual([server._task_count({"item_count": c}) for c in (8, "16L", "2.0d", None)], ["8", "16", "2", "1"])

    def test_mark_and_unmark(self):
        self.pd.quest_repeat_ok("0000000000000002", True)
        self.assertTrue(self.pd.quest_edit("0000000000000002")["repeat_ok"])
        self.assertEqual(self.pd.draft_files(), {})                          # never exported
        self.pd.quest_repeat_ok("0000000000000002", False)
        self.assertFalse(self.pd.quest_edit("0000000000000002")["repeat_ok"])
