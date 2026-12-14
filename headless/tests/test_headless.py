import json
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
