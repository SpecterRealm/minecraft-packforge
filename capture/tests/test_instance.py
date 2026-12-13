import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # capture/
# CP_VERDANT_ROOT is set when running from cp-verdant; enables root Makefile integration tests.
_CP_VERDANT_ROOT = os.environ.get("CP_VERDANT_ROOT")
ROOT = Path(_CP_VERDANT_ROOT) if _CP_VERDANT_ROOT else None
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import instance  # noqa: E402
from test_capture import make_pack  # noqa: E402

RAW = {"recipes": {"a:r": {"type": "x"}}, "tags": {"item": {"c:t": ["a:i"]}, "block": {}, "fluid": {}},
       "items": {"a:i": 64}, "loot": {"a:blocks/b": {"pools": []}}, "done": {"recipes": 1}}


def root_make(*args):
    if ROOT is None:
        raise unittest.SkipTest("CP_VERDANT_ROOT not set; skipping root Makefile integration test")
    return subprocess.run(["make", "-C", str(ROOT), *args], capture_output=True, text=True)


class InstanceCaptureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pack = make_pack(self.root)
        self.mc = self.root / "instances" / "CP-Liminal-Dev" / "minecraft"
        self.mc.mkdir(parents=True)
        self.cap = self.root / "capture"

    def tearDown(self):
        self.tmp.cleanup()

    def write_raw(self):
        instance.raw_path(self.mc).parent.mkdir(parents=True, exist_ok=True)
        instance.raw_path(self.mc).write_text(json.dumps(RAW))

    def test_install_copies_the_docker_runs_exporter(self):
        self.assertEqual(instance.install(self.mc), 0)
        installed = self.mc / "kubejs" / "server_scripts" / "zz_lab_export.js"
        self.assertEqual(installed.read_bytes(), (HERE / "export" / "zz_lab_export.js").read_bytes())

    def test_install_drops_an_old_dump(self):
        self.write_raw()
        instance.install(self.mc)
        self.assertFalse(instance.raw_path(self.mc).exists())

    def test_install_refuses_a_missing_instance(self):
        self.assertEqual(instance.install(self.root / "nope"), 1)

    def test_finish_writes_current_and_removes_the_exporter(self):
        instance.install(self.mc)
        self.write_raw()
        self.assertEqual(instance.finish(self.mc, self.pack, self.cap), 0)
        out = json.loads((self.cap / "current.json").read_text())
        self.assertEqual(out["schema"], 3)
        self.assertEqual(out["meta"]["capture_method"], "instance")
        self.assertEqual(out["meta"]["run"], "current")
        self.assertEqual(out["items"]["a:i"], {"mod": "a", "stack": 64, "tags": ["c:t"]})
        self.assertIn("a:blocks/b", out["sources"]["block"])
        self.assertFalse(instance.exporter_path(self.mc).exists())

    def test_finish_rotates_like_the_docker_run(self):
        for _ in range(2):
            instance.install(self.mc)
            self.write_raw()
            instance.finish(self.mc, self.pack, self.cap)
        self.assertEqual(sorted(p.name for p in self.cap.iterdir()), ["current.json", "previous.json"])

    def test_finish_reads_the_log_lines_written_after_install(self):
        log = self.mc / "logs" / "kubejs" / "server.log"
        log.parent.mkdir(parents=True)
        instance.install(self.mc)
        log.write_text('[LABDUMP] recipe a:r {"type":"x"}\n[LABDUMP] done recipes=1 tags=0 errors=0\n')
        self.assertEqual(instance.finish(self.mc, self.pack, self.cap), 0)
        out = json.loads((self.cap / "current.json").read_text())
        self.assertEqual(out["meta"]["capture_method"], "log-fallback")

    def test_finish_ignores_a_log_from_before_install(self):
        log = self.mc / "logs" / "kubejs" / "server.log"
        log.parent.mkdir(parents=True)
        log.write_text('[LABDUMP] recipe a:r {"type":"x"}\n[LABDUMP] done recipes=1 tags=0 errors=0\n')
        instance.install(self.mc)
        os.utime(log, (0, 0))
        self.assertEqual(instance.finish(self.mc, self.pack, self.cap), 2)
        self.assertFalse(self.cap.exists() and any(self.cap.iterdir()))

    def test_finish_twice_does_not_finalize_the_old_dump_again(self):
        instance.install(self.mc)
        self.write_raw()
        instance.finish(self.mc, self.pack, self.cap)
        self.assertEqual(instance.finish(self.mc, self.pack, self.cap), 1)
        self.assertEqual(sorted(p.name for p in self.cap.iterdir()), ["current.json"])

    def test_finish_without_a_dump_keeps_the_exporter_and_writes_nothing(self):
        instance.install(self.mc)
        self.assertEqual(instance.finish(self.mc, self.pack, self.cap), 2)
        self.assertTrue(instance.exporter_path(self.mc).exists())
        self.assertFalse(self.cap.exists() and any(self.cap.iterdir()))


@unittest.skipUnless(os.environ.get("CP_VERDANT_ROOT"), "CP_VERDANT_ROOT not set; skipping root Makefile integration tests")
class RootTargetTest(unittest.TestCase):
    def test_root_targets_reach_the_instance_tool(self):
        for target, cmd in (("capture-install", "instance.py install"), ("capture-finish", "instance.py finish")):
            r = root_make("-n", target, "PACK=liminal", "LAB_INSTANCE=/x/minecraft")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(f'{cmd} --instance "/x/minecraft"', r.stdout)

    def test_default_instance_is_the_packs_prism_dev_instance(self):
        r = root_make("-n", "capture-install", "PACK=liminal")
        self.assertIn("/instances/CP-Liminal-Dev/minecraft", r.stdout)

    def test_root_install_copies_into_a_given_instance(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = root_make("-s", "capture-install", "PACK=liminal", f"LAB_INSTANCE={tmp}")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue((Path(tmp) / "kubejs" / "server_scripts" / "zz_lab_export.js").is_file())
            self.assertIn("make capture-finish PACK=liminal", r.stdout)

    def test_a_pack_without_the_tool_is_refused(self):
        r = root_make("-s", "capture-install", "PACK=verdant")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no capture tool", r.stderr)


if __name__ == "__main__":
    unittest.main()
