import json
import tempfile
import unittest
from pathlib import Path

import packexport as px

EDITS = {
    "m:old": {"op": "replace", "recipe": {"type": "minecraft:crafting_shapeless", "ingredients": [{"item": "m:a"}],
                                          "result": {"id": "m:r", "count": 1}}},
    "m:gone": {"op": "delete"},
    "packforge:m_new": {"op": "add", "recipe": {"type": "minecraft:crafting_shapeless", "ingredients": [{"tag": "c:x"}],
                                                "result": {"id": "m:n", "count": 2}}},
}


class ExportTests(unittest.TestCase):
    def test_script_content(self):
        js = px.render_script(EDITS)
        self.assertIn('event.remove({ id: "m:gone" });', js)
        self.assertIn('.id("m:old");', js)
        self.assertIn('.id("packforge:m_new");', js)
        self.assertEqual(js, px.render_script(dict(reversed(list(EDITS.items())))))  # stable order

    def test_build_manifest_and_status(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ex, mc = d / "export", d / "mc"
            mc.mkdir()
            self.assertFalse(px.status(EDITS, ex, mc, None)["built"])
            m = px.build_export("p", EDITS, ex, {"date": "x"})
            self.assertEqual(m["counts"], {"replace": 1, "add": 1, "delete": 1})
            self.assertEqual(json.loads((ex / "recipes.json").read_text()), EDITS)
            st = px.status(EDITS, ex, mc, None)
            self.assertTrue(st["package_current"])
            self.assertEqual(st["instance"], "absent")
            self.assertFalse(px.status({**EDITS, "m:x": {"op": "delete"}}, ex, mc, None)["package_current"])

            dest = px.deploy(ex, mc)
            self.assertEqual(px.status(EDITS, ex, mc, None)["instance"], "current")
            dest.write_text("changed")
            self.assertEqual(px.status(EDITS, ex, mc, None)["instance"], "stale")
            self.assertTrue(px.undeploy(mc))
            self.assertFalse(px.undeploy(mc))

    def test_repo_import_dry_run_then_apply(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            px.build_export("p", EDITS, d / "export")
            pack = d / "repo" / "packs" / "p"
            plan = px.repo_import(d / "export", "cp-verdant", pack, confirm=False)
            self.assertFalse(plan["applied"])
            self.assertFalse(Path(plan["target"]).exists())
            plan = px.repo_import(d / "export", "cp-verdant", pack, confirm=True)
            self.assertTrue(Path(plan["target"]).is_file())
            self.assertTrue(plan["target"].endswith("server_scripts/tweaks/packforge_recipes.js"))

    def test_errors(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(px.ExportError):
                px.deploy(Path(d) / "none", Path(d))
            with self.assertRaises(px.ExportError):
                px.repo_target("nope", Path(d))


    def test_data_files_travel_with_the_package(self):
        extra = {"kubejs/data/m/loot_table/chests/c.json": b"{}\n"}
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ex, mc, repo = d / "export", d / "mc", d / "repo"
            mc.mkdir(); repo.mkdir()
            m = px.build_export("p", EDITS, ex, None, extra)
            self.assertEqual(m["data_files"], list(extra))
            self.assertTrue(px.status(EDITS, ex, mc, None, extra)["package_current"])
            self.assertFalse(px.status(EDITS, ex, mc, None, {})["package_current"])               # a removed override makes it stale
            self.assertFalse(px.status(EDITS, ex, mc, None, {**extra, "kubejs/data/m/loot_table/x.json": b"1"})["package_current"])
            px.deploy(ex, mc)
            self.assertTrue((mc / "kubejs/data/m/loot_table/chests/c.json").is_file())
            px.repo_import(ex, "cp-verdant", repo, confirm=True)
            self.assertTrue((repo / "kubejs/data/m/loot_table/chests/c.json").is_file())
            self.assertTrue(px.undeploy(mc, ex))
            self.assertFalse((mc / "kubejs/data/m/loot_table/chests/c.json").exists())


if __name__ == "__main__":
    unittest.main()
