import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # capture/
sys.path.insert(0, str(HERE))
import capture  # noqa: E402
import packtool  # noqa: E402


def snap(tag, done=True):
    return {"schema": 2, "recipes": {"a:r": {"type": "x"}}, "tags": {}, "tag": tag, "done": {"recipes": 1} if done else None}


def names(folder):
    return sorted(p.name for p in folder.iterdir())


class RotationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cap = Path(self.tmp.name) / "capture"

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, name):
        return json.loads((self.cap / name).read_text())["tag"]

    def test_first_run_writes_current_only(self):
        capture.rotate(self.cap, snap("one"), baseline=False)
        self.assertEqual(names(self.cap), ["current.json"])

    def test_normal_runs_move_current_to_previous_and_drop_old_previous(self):
        for tag in ("one", "two", "three"):
            capture.rotate(self.cap, snap(tag), baseline=False)
        self.assertEqual(names(self.cap), ["current.json", "previous.json"])
        self.assertEqual(self.read("current.json"), "three")
        self.assertEqual(self.read("previous.json"), "two")

    def test_baseline_replaces_baseline_only(self):
        capture.rotate(self.cap, snap("one"), baseline=False)
        capture.rotate(self.cap, snap("two"), baseline=False)
        capture.rotate(self.cap, snap("base1"), baseline=True)
        capture.rotate(self.cap, snap("base2"), baseline=True)
        self.assertEqual(names(self.cap), ["baseline.json", "current.json", "previous.json"])
        self.assertEqual(self.read("baseline.json"), "base2")
        self.assertEqual(self.read("current.json"), "two")
        self.assertEqual(self.read("previous.json"), "one")

    def test_normal_run_never_touches_baseline(self):
        capture.rotate(self.cap, snap("base"), baseline=True)
        for tag in ("one", "two", "three"):
            capture.rotate(self.cap, snap(tag), baseline=False)
        self.assertEqual(self.read("baseline.json"), "base")

    def test_never_more_than_three_files(self):
        for i in range(6):
            capture.rotate(self.cap, snap(f"n{i}"), baseline=False)
            capture.rotate(self.cap, snap(f"b{i}"), baseline=i % 2 == 0)
        self.assertLessEqual(len(names(self.cap)), 3)
        self.assertTrue(set(names(self.cap)) <= set(capture.NAMES))

    def test_incomplete_snapshot_is_refused_and_nothing_rotates(self):
        capture.rotate(self.cap, snap("one"), baseline=False)
        with self.assertRaises(ValueError):
            capture.rotate(self.cap, snap("bad", done=False), baseline=False)
        self.assertEqual(names(self.cap), ["current.json"])
        self.assertEqual(self.read("current.json"), "one")


def make_pack(root: Path) -> Path:
    pack = root / "pack"
    (pack / "mods").mkdir(parents=True)
    (pack / "kubejs/server_scripts").mkdir(parents=True)
    (pack / "mods/a.pw.toml").write_text('name = "A"\n')
    (pack / "mods/kubejs.pw.toml").write_text('name = "KubeJS"\n')
    (pack / "kubejs/server_scripts/x.js").write_text("// pack script\n")
    (pack / "config.txt").write_text("c\n")
    files = ["config.txt", "kubejs/server_scripts/x.js", "mods/a.pw.toml", "mods/kubejs.pw.toml"]
    index = 'hash-format = "sha256"\n' + "".join(
        f'\n[[files]]\nfile = "{f}"\nhash = "{hashlib.sha256((pack / f).read_bytes()).hexdigest()}"\n' for f in files)
    (pack / "index.toml").write_text(index)
    digest = hashlib.sha256((pack / "index.toml").read_bytes()).hexdigest()
    (pack / "pack.toml").write_text(
        'name = "Test Pack"\nversion = "1.2.3"\n\n[index]\nfile = "index.toml"\nhash-format = "sha256"\n'
        f'hash = "{digest}"\n\n[versions]\nminecraft = "1.21.1"\nneoforge = "21.1.1"\n')
    return pack


class MetaAndPruneTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pack = make_pack(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_meta_block(self):
        meta = capture.build_meta(self.pack, baseline=False, kubejs_off=False, method="file")
        self.assertEqual(meta["pack_version"], "1.2.3")
        self.assertEqual(meta["minecraft"], "1.21.1")
        self.assertEqual(meta["neoforge"], "21.1.1")
        self.assertEqual(meta["mod_count"], 2)
        self.assertEqual(len(meta["mod_list_hash"]), 64)
        self.assertEqual(meta["kubejs"], "enabled")
        for key in ("tool", "tool_version", "date", "run", "capture_method"):
            self.assertIn(key, meta)

    def test_mod_list_hash_changes_with_mods(self):
        before = capture.mod_list_hash(self.pack)[0]
        (self.pack / "mods/b.pw.toml").write_text('name = "B"\n')
        self.assertNotEqual(before, capture.mod_list_hash(self.pack)[0])

    def test_baseline_meta_says_kubejs_disabled(self):
        meta = capture.build_meta(self.pack, baseline=True, kubejs_off=True, method="file")
        self.assertEqual((meta["run"], meta["kubejs"]), ("baseline", "disabled"))

    def test_finalize_from_file_writes_current_with_meta(self):
        raw = self.root / "raw.json"
        raw.write_text(json.dumps({"recipes": {"a:r": {"type": "x"}}, "tags": {}, "done": {"recipes": 1}}))
        cap = self.root / "capture"
        self.assertEqual(capture.finalize(self.pack, cap, raw, [], baseline=False, kubejs_off=False), 0)
        out = json.loads((cap / "current.json").read_text())
        self.assertEqual(out["schema"], 3)
        self.assertEqual(out["meta"]["capture_method"], "file")

    def test_finalize_falls_back_to_log_lines(self):
        log = self.root / "server.log"
        log.write_text('[LABDUMP] recipe a:r {"type":"x"}\n[LABDUMP] done recipes=1 tags=0 errors=0\n')
        cap = self.root / "capture"
        self.assertEqual(capture.finalize(self.pack, cap, self.root / "missing.json", [str(log)],
                                          baseline=True, kubejs_off=True), 0)
        out = json.loads((cap / "baseline.json").read_text())
        self.assertEqual(out["meta"]["capture_method"], "log-fallback")
        self.assertEqual(out["meta"]["kubejs"], "disabled")

    def test_finalize_refuses_when_nothing_finished(self):
        cap = self.root / "capture"
        self.assertEqual(capture.finalize(self.pack, cap, None, [], baseline=False, kubejs_off=False), 2)
        self.assertFalse(cap.exists() and any(cap.iterdir()))

    def test_prune_no_kubejs_removes_pack_scripts_and_keeps_the_mod(self):
        dst = self.root / "served"
        packtool.prune(self.pack, dst, set(), no_kubejs=True)
        self.assertFalse((dst / "kubejs/server_scripts/x.js").exists())
        index = (dst / "index.toml").read_text()
        self.assertNotIn("kubejs/server_scripts", index)
        self.assertIn("mods/kubejs.pw.toml", index)
        digest = hashlib.sha256((dst / "index.toml").read_bytes()).hexdigest()
        self.assertIn(digest, (dst / "pack.toml").read_text())

    def test_prune_default_keeps_pack_scripts(self):
        dst = self.root / "served"
        packtool.prune(self.pack, dst, set())
        self.assertTrue((dst / "kubejs/server_scripts/x.js").exists())

    def test_prune_skips_the_capture_folder(self):
        (self.pack / "capture").mkdir()
        (self.pack / "capture/current.json").write_text("{}")
        dst = self.root / "served"
        packtool.prune(self.pack, dst, set())
        self.assertFalse((dst / "capture").exists())


@unittest.skipUnless(os.environ.get("CP_VERDANT_ROOT"), "CP_VERDANT_ROOT not set; skipping pack .gitignore check")
class GitIgnoreTest(unittest.TestCase):
    def test_capture_folder_is_git_ignored(self):
        # The pack's snapshot output folder must be git-ignored; check the liminal pack in cp-verdant.
        pack = Path(os.environ["CP_VERDANT_ROOT"]) / "packs" / "liminal"
        (pack / "capture").mkdir(exist_ok=True)
        for path in ("capture", "capture/baseline.json", "capture/current.json", "capture/previous.json"):
            r = subprocess.run(["git", "-C", str(pack), "check-ignore", "-q", path])
            self.assertEqual(r.returncode, 0, f"{path} is not git-ignored")


if __name__ == "__main__":
    unittest.main()


class DoubleLoadTest(unittest.TestCase):
    """A new world loads the scripts twice: the file holds loot and items but no recipes; the log has the recipes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pack = make_pack(self.root)
        self.raw = self.root / "raw.json"
        self.log = self.root / "latest.log"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, recipes, items, log_lines):
        self.raw.write_text(json.dumps({"schema": 3, "recipes": recipes, "tags": {"item": {}, "block": {}, "fluid": {}},
                                        "items": items, "loot": {}, "done": {"recipes": len(recipes)}}))
        self.log.write_text("".join(f"[12:00] [INFO] [LABDUMP] {x}\n" for x in log_lines))

    def test_recipes_and_tags_come_from_the_log_when_the_file_has_none(self):
        self.write({}, {"a:b": {}}, ['recipe a:r {"type":"x"}', 'tag c:t ["a:b"]'])
        cap = self.root / "capture"
        rc = capture.finalize(self.pack, cap, self.raw, [str(self.log)], baseline=False, kubejs_off=False)
        self.assertEqual(rc, 0)
        out = json.loads((cap / "current.json").read_text())
        self.assertEqual(list(out["recipes"]), ["a:r"])
        self.assertIn("c:t", out["tags"]["item"])

    def test_an_empty_capture_is_refused(self):
        self.write({}, {}, [])
        cap = self.root / "capture"
        rc = capture.finalize(self.pack, cap, self.raw, [str(self.log)], baseline=False, kubejs_off=False)
        self.assertNotEqual(rc, 0)
        self.assertFalse((cap / "current.json").exists())
