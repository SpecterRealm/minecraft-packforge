import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from library import scan


def jar(path, toml, files):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/neoforge.mods.toml", toml)
        for n, d in files.items():
            z.writestr(n, json.dumps(d))


class T(unittest.TestCase):
    def test_config_options(self):
        text = "#Number of ticks between production cycles\n# Default: 20\n# Range: > 0\ntickRate = 20\n[common]\n\t#. Enables it\n\ton = true\n"
        o = scan.config_options(text)
        self.assertEqual(o[0], {"key": "tickRate", "value": "20", "default": "20", "range": "> 0", "comment": "Number of ticks between production cycles"})
        self.assertEqual(o[1]["key"], "common.on")
        self.assertEqual(o[1]["comment"], "Enables it")

    def test_pack(self):
        with tempfile.TemporaryDirectory() as d:
            mc = Path(d)
            (mc / "mods").mkdir()
            (mc / "config").mkdir()
            (mc / "config" / "gen-common.toml").write_text("# Default: 20\nrate = 20\n")
            jar(mc / "mods" / "gen.jar", 'license="MIT"\n[[mods]]\nmodId="gen"\nversion="1.0"\n',
                {"data/gen/recipe/a.json": {"type": "gen:blockgen", "result": {"id": "create:limestone"},
                                            "neoforge:conditions": [{"type": "neoforge:mod_loaded", "modid": "create"}]},
                 "data/gen/generator_types/x.json": {"block": "minecraft:stone"}})
            jar(mc / "mods" / "addon.jar", '[[mods]]\nmodId="addon"\nversion="2"\n[[dependencies.addon]]\nmodId="gen"\ntype="required"\n', {})
            r = scan.scan_pack(mc)
            self.assertEqual(r["gen"]["recipe_types"], {"gen:blockgen": 1})
            self.assertEqual(r["gen"]["data_folders"], {"generator_types": 1})
            self.assertIn("create", r["gen"]["works_with"])
            self.assertEqual(r["gen"]["addons"], ["addon"])
            self.assertEqual(r["gen"]["loader"], "NeoForge")
            self.assertEqual(r["gen"]["configs"][0]["options"][0]["key"], "rate")
            lib = mc / "lib"
            scan.record(lib, r["gen"], "p1")
            d2 = scan.record(lib, r["gen"], "p2")
            self.assertEqual(d2["versions"]["1.0"]["packs"], ["p1", "p2"])
            d3 = scan.record(lib, {**r["gen"], "configs": []}, "p3")
            self.assertEqual(d3["versions"]["1.0"]["configs"][0]["options"][0]["key"], "rate")
            self.assertEqual(d2["license"], "MIT")


if __name__ == "__main__":
    unittest.main()
