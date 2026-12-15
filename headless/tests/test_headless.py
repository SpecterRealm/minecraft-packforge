import json
import os
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from headless import impact, jars, runner

TOML = """
modLoader = "javafml"
[[mods]]
modId = "{id}"
version = "1.0"
{deps}
"""


def make_jar(d: Path, name: str, mod_id: str, deps=()):
    body = "".join(f'[[dependencies.{mod_id}]]\nmodId = "{i}"\ntype = "{t}"\nside = "{s}"\n' for i, t, s in deps)
    with zipfile.ZipFile(d / name, "w") as z:
        z.writestr("META-INF/neoforge.mods.toml", TOML.format(id=mod_id, deps=body))
    return d / name


class JarTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        make_jar(d, "lib.jar", "lib")
        make_jar(d, "a.jar", "a", [("lib", "required", "BOTH"), ("minecraft", "required", "BOTH"), ("opt", "optional", "BOTH"), ("clientonly", "required", "CLIENT")])
        make_jar(d, "b.jar", "b", [("ghost", "required", "BOTH")])
        (d / "junk.jar").write_bytes(b"not a zip")
        self.idx = jars.index(d)
        self.d = d

    def tearDown(self):
        self.tmp.cleanup()

    def test_index_reads_mods_and_skips_junk(self):
        self.assertEqual(sorted(self.idx), ["a", "b", "lib"])
        self.assertEqual(self.idx["a"]["deps"][0], {"id": "lib", "required": True, "side": "BOTH"})

    def test_closure_pulls_required_deps_only_and_skips_platform_and_other_side(self):
        j, ids, missing = jars.closure(["a"], self.idx)
        self.assertEqual(ids, ["a", "lib"])
        self.assertEqual([Path(x).name for x in j], ["a.jar", "lib.jar"])
        self.assertEqual(missing, [])

    def test_closure_reports_missing_required_mods(self):
        self.assertEqual(jars.closure(["b"], self.idx)[2], ["ghost"])
        self.assertEqual(jars.closure(["nope"], self.idx)[2], ["nope"])


class ImpactTests(unittest.TestCase):
    def write(self, d: Path, items, recipes, meta):
        d.mkdir(parents=True)
        (d / "items.json").write_text(json.dumps({"data": {"items": [{"id": i} for i in items]}}))
        (d / "recipes.json").write_text(json.dumps({"data": {"recipes": {r: {} for r in recipes}}}))
        (d / "run.json").write_text(json.dumps(meta))

    def test_added_and_only_together(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            self.write(t / "baseline", ["v:stone"], ["v:r"], {"requested": [], "ok": True})
            self.write(t / "a", ["v:stone", "a:x"], ["v:r", "a:r"], {"requested": ["a"], "ok": True})
            self.write(t / "b", ["v:stone", "b:y"], ["v:r", "b:r"], {"requested": ["b"], "ok": True})
            self.write(t / "a+b", ["v:stone", "a:x", "b:y"], ["v:r", "a:r", "b:r", "ab:compat"], {"requested": ["a", "b"], "ok": True, "parts": ["a", "b"]})
            s = impact.summarize(t)
        rows = {r["name"]: r for r in s["runs"]}
        self.assertEqual(rows["a"]["added"]["items"], 1)
        self.assertEqual(rows["a"]["added"]["recipes"], 1)
        self.assertEqual(s["interactions"][0]["only_together"], {"recipes": 1})
        self.assertEqual(s["interactions"][0]["examples"]["recipes"], ["ab:compat"])

    def test_summarize_cached_reuses_until_a_run_changes(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            runs, cache = t / "runs", t / "cache" / "impact.json"
            self.write(runs / "baseline", ["v:stone"], ["v:r"], {"requested": [], "ok": True})
            self.write(runs / "a", ["v:stone", "a:x"], ["v:r"], {"requested": ["a"], "ok": True})
            first = impact.summarize_cached(runs, cache)
            self.assertTrue(cache.exists())
            self.assertEqual(first, json.loads(json.dumps(impact.summarize(runs))))
            with mock.patch.object(impact, "summarize", side_effect=AssertionError("should come from the cache")):
                self.assertEqual(impact.summarize_cached(runs, cache), first)
            (runs / "a" / "items.json").write_text(json.dumps({"data": {"items": [{"id": "a:x"}, {"id": "a:y"}]}}))
            os.utime(runs / "a" / "items.json", ns=(1, 1))
            rows = {r["name"]: r for r in impact.summarize_cached(runs, cache)["runs"]}
            self.assertEqual(rows["a"]["total"]["items"], 2)


class RunnerTests(unittest.TestCase):
    def test_run_server_waits_for_done_file_and_collect_copies_files(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            run = t / "run"
            (run / "packforge").mkdir(parents=True)
            script = t / "fake.sh"
            script.write_text("#!/bin/sh\nmkdir -p packforge\necho '{}' > packforge/items.json\necho '{}' > packforge/done.json\nsleep 1\n")
            script.chmod(script.stat().st_mode | stat.S_IEXEC)
            res = runner.run_server(run, [str(script)], timeout=30, grace=10)
            self.assertTrue(res["ok"], res)
            runner.collect(run, t / "out" / "x", {"name": "x", "ok": True})
            self.assertTrue((t / "out" / "x" / "items.json").is_file())
            self.assertEqual(json.loads((t / "out" / "x" / "run.json").read_text())["name"], "x")

    def test_server_that_dies_without_capture_is_reported(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            run = t / "run"
            run.mkdir()
            script = t / "dies.sh"
            script.write_text("#!/bin/sh\nexit 3\n")
            script.chmod(script.stat().st_mode | stat.S_IEXEC)
            res = runner.run_server(run, [str(script)], timeout=30)
            self.assertFalse(res["ok"])
            self.assertIn("exited (3)", res["problem"])

    def test_prepare_writes_config_and_eula_only_when_accepted(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            base = t / "server"
            (base / "libraries").mkdir(parents=True)
            (base / "user_jvm_args.txt").write_text("-Xmx2G\n")
            j = make_jar(t, "a.jar", "a")
            pf = make_jar(t, "packforge.jar", "packforge")
            runner.prepare(t / "r1", base, [str(j)], pf, None, accept_eula=False)
            self.assertFalse((t / "r1" / "eula.txt").exists())
            self.assertIn("exit=true", (t / "r1" / "config" / "packforge.properties").read_text())
            self.assertEqual(sorted(p.name for p in (t / "r1" / "mods").iterdir()), ["a.jar", "packforge.jar"])
            runner.prepare(t / "r2", base, [str(j)], pf, None, accept_eula=True)
            self.assertEqual((t / "r2" / "eula.txt").read_text().strip(), "eula=true")

    def test_missing_mods_fail_the_run_without_starting_a_server(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            j = make_jar(t, "b.jar", "b", [("ghost", "required", "BOTH")])
            idx = jars.index(t)
            meta = runner.one_run("b", ["b"], idx, base=t / "s", runs_dir=t / "runs", out_dir=t / "out", packforge_jar=j, java="java",
                                  config_from=None, accept_eula=False)
            self.assertFalse(meta["ok"])
            self.assertIn("ghost", meta["problem"])

    def test_one_run_removes_its_scratch_folder_only_when_it_worked(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "s" / "libraries").mkdir(parents=True)
            j = make_jar(t, "a.jar", "a")
            idx = jars.index(t)
            ok = t / "ok.sh"
            ok.write_text("#!/bin/sh\nmkdir -p packforge\necho '{}' > packforge/items.json\necho '{}' > packforge/done.json\n")
            bad = t / "bad.sh"
            bad.write_text("#!/bin/sh\nmkdir -p crash-reports\necho boom > crash-reports/crash-1.txt\nexit 1\n")
            for f in (ok, bad):
                f.chmod(f.stat().st_mode | stat.S_IEXEC)
            kw = dict(base=t / "s", runs_dir=t / "runs", out_dir=t / "out", packforge_jar=j, java="java", config_from=None,
                      accept_eula=True, timeout=30)
            self.assertTrue(runner.one_run("good", ["a"], idx, command=[str(ok)], **kw)["ok"])
            self.assertFalse((t / "runs" / "good").exists())
            self.assertTrue((t / "out" / "good" / "items.json").is_file())
            self.assertFalse(runner.one_run("broken", ["a"], idx, command=[str(bad)], **kw)["ok"])
            self.assertTrue((t / "runs" / "broken" / "server.log").is_file())
            self.assertEqual((t / "out" / "broken" / "crash-reports" / "crash-1.txt").read_text().strip(), "boom")


if __name__ == "__main__":
    unittest.main()


class OverrideTests(unittest.TestCase):
    def test_set_toml_replaces_in_section_or_adds(self):
        from headless import overrides as o
        text = "tickRate = 20\n[common]\n\tstress = 8\n[other]\n\tstress = 1\n"
        new, found = o.set_toml(text, "common.stress", "16")
        self.assertTrue(found)
        self.assertEqual(new, "tickRate = 20\n[common]\n\tstress = 16\n[other]\n\tstress = 1\n")        # the other section is untouched
        new, found = o.set_toml(text, "tickRate", "40")
        self.assertEqual(new.split("\n")[0], "tickRate = 40")
        new, found = o.set_toml(text, "newone.flag", "true")
        self.assertFalse(found)
        self.assertIn("[newone]\nflag = true", new)
        self.assertEqual(o.set_toml("a = 1\n", "mode", "fast")[0].split("\n")[-2], 'mode = "fast"')

    def test_apply_json_and_toml_and_bad_spec(self):
        from headless import overrides as o
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "config").mkdir()
            (t / "config" / "x.json").write_text('{"a": {"b": 1}}')
            (t / "config" / "y.toml").write_text("k = 1\n")
            out = o.apply(t, ["config/x.json:a.b=5", "config/y.toml:k=2", "config/z.toml:s.new=3"])
            self.assertEqual(json.loads((t / "config" / "x.json").read_text()), {"a": {"b": 5}})
            self.assertEqual((t / "config" / "y.toml").read_text(), "k = 2\n")
            self.assertIn("added", out[2])
            with self.assertRaises(ValueError):
                o.parse_spec("nonsense")

    def test_versus_counts_added_and_removed(self):
        run = {"recipes": {"a", "b"}, "items": {"x"}}
        control = {"recipes": {"b", "c"}, "items": {"x"}}
        self.assertEqual(impact.versus(run, control), {"recipes": {"added": 1, "removed": 1}})


class LogTests(unittest.TestCase):
    def test_analyze_counts_startup_errors_and_recipe_failures_per_mod(self):
        from headless import logs
        text = "\n".join([
            "[10:00:00] [Server thread/INFO] [minecraft/DedicatedServer]: Done (12.5s)! For help, type \"help\"",
            "[10:00:01] [main/WARN] [minecraft/DedicatedServer]: **** SERVER IS RUNNING IN OFFLINE/INSECURE MODE!",
            "[10:00:02] [main/WARN] [create/Foo]: something odd",
            "[10:00:03] [main/ERROR] [minecraft/RecipeManager]: Parsing error loading recipe ae2:network/cables: bad ingredient",
            "[10:00:04] [main/ERROR] [mekanism/Bar]: broke",
            "    at java.base/Foo.bar(Foo.java:1)",
        ])
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "server.log"
            f.write_text(text)
            r = logs.analyze(f, {"create", "ae2", "mekanism", "minecraft"})
        self.assertEqual((r["startup_s"], r["warnings"], r["errors"]), (12.5, 1, 2))
        self.assertEqual(r["by_mod"]["create"], {"warnings": 1, "errors": 0})
        self.assertEqual(r["by_mod"]["ae2"]["errors"], 1)
        self.assertEqual(r["recipe_errors"], {"ae2": 1})
        self.assertEqual(logs.analyze(Path("/nonexistent/x.log")), {})


class RelatedTests(unittest.TestCase):
    def test_pairs_come_from_recipes_that_use_another_mods_items(self):
        from headless import related
        recipes = {
            "a:x": {"ingredients": [{"item": "b:gear"}, {"item": "minecraft:stick"}]},
            "a:y": {"key": {"i": {"tag": "b:plates/iron"}}, "result": {"id": "a:y"}},
            "b:z": {"ingredients": [{"item": "b:gear"}]},          # its own item: no link
            "d:w": {"ingredients": [{"item": "a:thing"}]},          # one link only
            "ghost:q": {"ingredients": [{"item": "a:thing"}]},      # not a mod in the set
        }
        self.assertEqual(related.pairs(recipes, {"a", "b", "d"}, min_links=2), [("a", "b", 2)])
        self.assertEqual({(x, y) for x, y, _ in related.pairs(recipes, {"a", "b", "d"}, min_links=1)}, {("a", "b"), ("a", "d")})


class PortTests(unittest.TestCase):
    def test_prepare_sets_port_and_trades(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            base = t / "s"
            base.mkdir()
            j = make_jar(t, "a.jar", "a")
            runner.prepare(t / "r", base, [str(j)], j, None, False, port=25601, trades=True)
            self.assertIn("server-port=25601", (t / "r" / "server.properties").read_text())
            self.assertIn("trades=true", (t / "r" / "config" / "packforge.properties").read_text())


class RetryTests(unittest.TestCase):
    def test_needed_from_log_reads_missing_mandatory_mods(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            log = t / "server.log"
            log.write_text("Missing or unsupported mandatory dependencies:\n\tMod ID: 'patchouli', Requested by: 'ars_caelum', Expected range: '[1.21,)', Actual version: '[MISSING]'\n"
                           "[FATAL] Mod ars_caelum requires ghost 1.0 or above\n")
            self.assertEqual(runner.needed_from_log(log, {"patchouli": {}, "ars_caelum": {}}, ["ars_caelum"]), ["patchouli"])


class OwnTests(unittest.TestCase):
    def test_own_contribution_subtracts_what_dependencies_add_alone(self):
        keys = lambda items: {"items": set(items), "recipes": set()}
        runs = {
            "lib": {"meta": {"requested": ["lib"], "mods": ["lib"], "ok": True}, "keys": keys(["lib:a", "lib:b"])},
            "addon": {"meta": {"requested": ["addon"], "mods": ["addon", "lib"], "ok": True}, "keys": keys(["lib:a", "lib:b", "addon:x"])},
        }
        own, deps, missing = impact.own_contribution(runs["addon"], runs, keys([]))
        self.assertEqual((own["items"], deps, missing), (1, ["lib"], []))
        self.assertEqual(impact.own_contribution(runs["lib"], runs, keys([])), (None, [], []))
        runs.pop("lib")
        self.assertEqual(impact.own_contribution(runs["addon"], runs, keys([]))[2], ["lib"])


class ClassRetryTests(unittest.TestCase):
    def test_missing_class_maps_to_the_jar_that_holds_it(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            j = make_jar(t, "lib.jar", "lib")
            with zipfile.ZipFile(j, "a") as z:
                z.writestr("dev/lib/api/Thing.class", b"x")
            idx = jars.index(t)
            self.assertEqual(jars.mod_with_class(idx, "dev.lib.api.Thing"), "lib")
            self.assertIsNone(jars.mod_with_class(idx, "dev.other.Missing"))
            log = t / "server.log"
            log.write_text("Caused by: java.lang.ClassNotFoundException: dev.lib.api.Thing\n")
            self.assertEqual(runner.needed_from_log(log, idx, ["addon"]), ["lib"])


class IssuesTests(unittest.TestCase):
    def test_recipe_failures_merge_game_and_kubejs_and_other_lines_group(self):
        from headless import logs
        text = "\n".join([
            "[13Dec2026 21:51:37.912] [Render thread/WARN] [KubeJS Server/]: KubeRecipe.java#90: Failed to parse recipe 'dm:cell[minecraft:crafting_shaped]'! Falling back to vanilla: bad result",
            "[13Dec2026 21:51:40.483] [Render thread/ERROR] [net.minecraft.world.item.crafting.RecipeManager/]: Parsing error loading recipe dm:cell: JsonParseException: stack size of 2 was larger than maximum: 1",
            "[13Dec2026 21:51:41.000] [Render thread/ERROR] [malum/Foo]: could not load 12 things",
            "[13Dec2026 21:51:42.000] [Render thread/ERROR] [malum/Foo]: could not load 30 things",
        ])
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "latest.log"
            f.write_text(text)
            d = logs.issues(f, {"dm", "malum"})
        self.assertEqual([(r["id"], sorted(r["sources"])) for r in d["recipes"]], [("dm:cell", ["game", "kubejs"])])
        self.assertEqual((d["counts"]["recipes"], d["counts"]["kubejs"]), (1, 0))
        self.assertEqual(d["other"][0]["count"], 2)
        self.assertEqual(d["other"][0]["mod"], "malum")
        self.assertFalse(logs.issues(Path("/nonexistent"), set())["has_data"])


class SourcesTests(unittest.TestCase):
    def make(self, d: Path, name: str, recipes: dict, meta: dict):
        (d / name).mkdir(parents=True)
        (d / name / "recipes.json").write_text(json.dumps({"data": {"recipes": recipes}}))
        (d / name / "run.json").write_text(json.dumps({"ok": True, **meta}))

    def test_item_sources_alone_together_and_dependencies_are_not_credited(self):
        from headless import sources
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            self.make(t, "baseline", {"minecraft:stick": {"result": {"id": "minecraft:stick"}}}, {"requested": [], "mods": []})
            self.make(t, "lib", {"lib:a": {"result": {"id": "lib:gear"}}}, {"requested": ["lib"], "mods": ["lib"]})
            self.make(t, "addon", {"lib:a": {"result": {"id": "lib:gear"}}, "addon:b": {"results": [{"item": "addon:widget"}]}},
                      {"requested": ["addon"], "mods": ["addon", "lib"]})
            self.make(t, "x", {"x:1": {"output": "x:thing"}}, {"requested": ["x"], "mods": ["x"]})
            self.make(t, "x+y", {"x:1": {"output": "x:thing"}, "y:c": {"result": {"id": "y:compat"}}}, {"requested": ["x", "y"], "mods": ["x", "y"], "parts": ["x", "y"]})
            self.make(t, "y", {}, {"requested": ["y"], "mods": ["y"]})
            s = sources.Sources(t)
        self.assertTrue(s.get("minecraft:stick")["base_game"])
        self.assertEqual([e["mod"] for e in s.get("lib:gear")["alone"]], ["lib"])               # addon only has it through lib
        self.assertEqual(s.get("addon:widget")["alone"], [{"run": "addon", "mod": "addon", "needs": ["lib"]}])
        self.assertEqual(s.get("y:compat")["together"], [{"run": "x+y", "mods": ["x", "y"]}])
        self.assertEqual(s.get("x:thing")["together"], [])                                      # x makes it alone
        self.assertEqual(len(s.get("x:thing")["alone"]), 1)
