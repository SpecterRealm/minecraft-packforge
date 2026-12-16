import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from registry import RegistryError, discover, load_registry, pack_status
from registry.config import parse
from registry.lang import build_names, extract_names, item_name, load_lang


def make_jar(path: Path, lang: dict, ns: str = "m", inner: dict | None = None):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"assets/{ns}/lang/en_us.json", json.dumps(lang))
        if inner:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as iz:
                iz.writestr("assets/inner/lang/en_us.json", json.dumps(inner))
            z.writestr("META-INF/jarjar/inner.jar", buf.getvalue())


class ConfigTests(unittest.TestCase):
    def test_parse_resolves_paths_and_instance(self):
        reg = parse({"prism": {"root": "/p"},
                     "pack": [{"name": "a", "repo": "/r", "instance": "I"},
                              {"name": "b", "repo": "/r", "path": "x/b", "mc_dir": "/mc"}]}, Path("/cfg"), "t")
        a, b = reg.packs
        self.assertEqual(a.pack_dir, Path("/r/packs/a"))
        self.assertEqual(a.mc_dir, Path("/p/instances/I/minecraft"))
        self.assertEqual(a.mods_dir, Path("/p/instances/I/minecraft/mods"))
        self.assertEqual(b.pack_dir, Path("/r/x/b"))
        self.assertEqual(b.mc_dir, Path("/mc"))
        self.assertEqual(a.snapshot_path, a.workspace_dir / "capture" / "current.json")
        self.assertEqual(a.repo_snapshot_path, Path("/r/packs/a/capture/current.json"))
        self.assertEqual(a.edits_path, a.workspace_dir / "edits" / "recipe-edits.json")
        self.assertEqual(a.workspace_dir.name, "a")

    def test_errors(self):
        with self.assertRaises(RegistryError):
            parse({"pack": [{"name": "a"}]}, Path("/"), "t")
        with self.assertRaises(RegistryError):
            parse({"pack": [{"name": "a", "repo": "/r"}, {"name": "a", "repo": "/r"}]}, Path("/"), "t")
        with self.assertRaises(RegistryError):
            parse({}, Path("/"), "t").get("nope")

    def test_discover_and_status(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "repo/packs/liminal").mkdir(parents=True)
            (d / "repo/packs/liminal/pack.toml").write_text("")
            (d / "repo/packs/notapack").mkdir()
            (d / "prism/instances/CP-Liminal-Dev/minecraft/mods").mkdir(parents=True)
            (d / "prism/instances/CP-Liminal-Dev/minecraft/mods/a.jar").write_bytes(b"")
            reg = discover(d / "repo", d / "prism", d / "ws")
            self.assertEqual([p.name for p in reg.packs], ["liminal"])
            s = pack_status(reg.packs[0])
            self.assertTrue(s["instance_exists"])
            self.assertEqual(s["mod_jars"], 1)
            self.assertFalse(s["has_snapshot"])
            self.assertFalse(s["has_repo_snapshot"])

    def test_has_edits_counts_tag_edits(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "repo/packs/liminal").mkdir(parents=True)
            (d / "repo/packs/liminal/pack.toml").write_text("")
            ref = discover(d / "repo", d / "prism", d / "ws").packs[0]
            self.assertFalse(pack_status(ref)["has_edits"])
            ref.tag_edits_path.parent.mkdir(parents=True)
            ref.tag_edits_path.write_text(json.dumps({"version": 1, "tags": {"c:x": {"add": [], "remove": []}}}))
            self.assertFalse(pack_status(ref)["has_edits"])                       # left empty by reverts
            ref.tag_edits_path.write_text(json.dumps({"version": 1, "tags": {"c:x": {"add": ["m:a"], "remove": []}}}))
            self.assertTrue(pack_status(ref)["has_edits"])                        # only tag edits, no recipe edits

    def test_load_toml_file(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "packforge.toml"
            cfg.write_text('[[pack]]\nname="x"\nrepo="."\n')
            reg = load_registry(str(cfg))
            self.assertEqual(reg.packs[0].repo, Path(d) / ".")
            cfg.write_text("[[pack")
            with self.assertRaises(RegistryError):
                load_registry(str(cfg))


class LangTests(unittest.TestCase):
    def test_names_from_jars(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            mods = d / "mods"
            mods.mkdir()
            make_jar(mods / "a.jar", {"item.m.gear": "Gear", "block.m.ore": "Ore", "item.m.a.b": "Slashed"},
                     inner={"item.inner.x": "Inner X"})
            make_jar(mods / "b.jar", {"item.m.gear": "Better Gear"})
            lang = load_lang(mods)
            self.assertEqual(item_name("m:gear", lang), "Better Gear")
            self.assertEqual(item_name("m:ore", lang), "Ore")
            self.assertEqual(item_name("m:a/b", lang), "Slashed")
            self.assertEqual(item_name("inner:x", lang), "Inner X")
            self.assertIsNone(item_name("m:missing", lang))
            self.assertEqual(build_names(["m:gear", "m:zzz"], lang), {"m:gear": "Better Gear"})

    def test_extract_names_writes_file(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "mods").mkdir()
            make_jar(d / "mods/a.jar", {"item.m.gear": "Gear"})
            (d / "snap.json").write_text(json.dumps({"items": {"m:gear": {}, "m:other": {}}}))
            self.assertEqual(extract_names(d / "snap.json", d / "mods", d / "out/names.json"), (1, 2))
            self.assertEqual(json.loads((d / "out/names.json").read_text()), {"m:gear": "Gear"})

    def test_bad_jar_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "x.jar").write_bytes(b"not a zip")
            self.assertEqual(load_lang(Path(d)), {})


if __name__ == "__main__":
    unittest.main()
