import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # capture/
# CP_VERDANT_ROOT enables tests that reach into the cp-verdant scripts/ and tools/ directories.
_CP_VERDANT_ROOT = Path(os.environ["CP_VERDANT_ROOT"]) if os.environ.get("CP_VERDANT_ROOT") else None
sys.path.insert(0, str(HERE))
import capture  # noqa: E402
from test_capture import make_pack  # noqa: E402

RAW = {
    "recipes": {"a:plank": {"type": "minecraft:crafting_shapeless", "result": {"id": "a:plank"}},
                "m:press": {"type": "mymod:pressing", "input": {"item": "a:ingot"}, "output": "a:plate"}},
    "tags": {"item": {"c:ingots": ["a:ingot"], "c:plates": ["a:plate"]},
             "block": {"minecraft:mineable/pickaxe": ["a:ore"]}, "fluid": {"c:water": ["minecraft:water"]}},
    "items": {"a:ingot": 64, "a:plate": 64, "a:plank": 64, "a:no_recipe_item": 1},
    "loot": {"a:blocks/ore": {"pools": []}, "minecraft:entities/zombie": {}, "minecraft:chests/x": {},
             "minecraft:gameplay/fishing/fish": {}, "minecraft:archaeology/y": {}, "a:gameplay/other": {}},
    "done": {"recipes": 2, "items": 4},
}


class Schema3Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pack = make_pack(self.root)
        self.cap = self.root / "capture"

    def tearDown(self):
        self.tmp.cleanup()

    def run_finalize(self, raw, **kw):
        path = self.root / "raw.json"
        path.write_text(json.dumps(raw))
        self.assertEqual(capture.finalize(self.pack, self.cap, path, [], baseline=False, kubejs_off=False, **kw), 0)
        return json.loads((self.cap / "current.json").read_text())

    def test_all_sections_present(self):
        out = self.run_finalize(RAW)
        for key in ("meta", "items", "tags", "recipes", "sources", "gaps"):
            self.assertIn(key, out)
        self.assertEqual(out["schema"], 3)
        self.assertEqual(sorted(out["tags"]), ["block", "fluid", "item"])

    def test_items_include_items_with_no_recipe(self):
        out = self.run_finalize(RAW)
        outputs = {"a:plank", "a:plate"}
        self.assertGreater(len(out["items"]), len(outputs))
        self.assertEqual(out["items"]["a:no_recipe_item"], {"mod": "a", "stack": 1, "tags": []})
        self.assertEqual(out["items"]["a:ingot"]["tags"], ["c:ingots"])

    def test_mod_added_recipe_type_is_kept_raw(self):
        out = self.run_finalize(RAW)
        self.assertEqual(out["recipes"]["m:press"]["type"], "mymod:pressing")
        self.assertEqual(out["recipes"]["m:press"]["input"], {"item": "a:ingot"})

    def test_loot_tables_sorted_by_kind(self):
        out = self.run_finalize(RAW)
        s = out["sources"]
        self.assertEqual(list(s["block"]), ["a:blocks/ore"])
        self.assertEqual(list(s["entity"]), ["minecraft:entities/zombie"])
        self.assertEqual(list(s["chest"]), ["minecraft:chests/x"])
        self.assertEqual(list(s["fishing"]), ["minecraft:gameplay/fishing/fish"])
        self.assertEqual(list(s["archaeology"]), ["minecraft:archaeology/y"])
        self.assertEqual(list(s["other"]), ["a:gameplay/other"])
        self.assertEqual(out["meta"]["loot_method"], "server")

    def test_gaps_listed(self):
        out = self.run_finalize(RAW)
        self.assertEqual(out["gaps"], ["worldgen features", "villager trades", "global loot modifiers"])

    def test_flat_schema2_tags_become_item_tags(self):
        raw = dict(RAW, tags={"c:ingots": ["a:ingot"]})
        out = self.run_finalize(raw)
        self.assertEqual(out["tags"], {"item": {"c:ingots": ["a:ingot"]}, "block": {}, "fluid": {}})

    def test_loot_read_from_jars_when_the_exporter_has_none(self):
        server = self.root / "server"
        (server / "mods").mkdir(parents=True)
        with zipfile.ZipFile(server / "mods" / "m.jar", "w") as z:
            z.writestr("data/m/loot_table/blocks/ore.json", '{"pools": []}')
            z.writestr("data/m/loot_table/entities/bad.json", "not json")
            z.writestr("data/m/recipe/x.json", "{}")
        (server / "kubejs/data/k/loot_table/chests").mkdir(parents=True)
        (server / "kubejs/data/k/loot_table/chests/c.json").write_text("{}")
        out = self.run_finalize(dict(RAW, loot={}), server=server)
        self.assertEqual(out["meta"]["loot_method"], "jar-scan")
        self.assertEqual(list(out["sources"]["block"]), ["m:blocks/ore"])
        self.assertEqual(list(out["sources"]["chest"]), ["k:chests/c"])
        self.assertEqual(out["sources"]["entity"], {})

    def test_no_loot_anywhere_says_none(self):
        out = self.run_finalize(dict(RAW, loot={}), server=self.root / "nothing")
        self.assertEqual(out["meta"]["loot_method"], "none")

    def test_log_fallback_keeps_every_section_but_empty(self):
        log = self.root / "s.log"
        log.write_text('[LABDUMP] recipe a:r {"type":"x"}\n[LABDUMP] tag c:t ["a:i"]\n'
                       '[LABDUMP] done recipes=1 tags=1 errors=0\n')
        self.assertEqual(capture.finalize(self.pack, self.cap, None, [str(log)], baseline=False, kubejs_off=False), 0)
        out = json.loads((self.cap / "current.json").read_text())
        self.assertEqual(out["items"], {})
        self.assertEqual(out["tags"]["item"], {"c:t": ["a:i"]})
        self.assertEqual(out["sources"]["block"], {})
        self.assertEqual(out["meta"]["capture_method"], "log-fallback")

    @unittest.skipUnless(os.environ.get("CP_VERDANT_ROOT"), "CP_VERDANT_ROOT not set; skipping converter integration test")
    def test_converter_reads_item_tags_from_schema3(self):
        import importlib.util
        sys.path.insert(0, str(_CP_VERDANT_ROOT / "tools" / "recipe-wiki"))
        spec = importlib.util.spec_from_file_location(
            "s2d", _CP_VERDANT_ROOT / "packs" / "liminal" / "scripts" / "snapshot-to-dump.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out = self.run_finalize(RAW)
        dump = mod.convert(out, {})
        self.assertEqual(dump["tags"], {"c:ingots": ["a:ingot"], "c:plates": ["a:plate"]})


MOCK = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const mode = process.argv[3];
const written = {}; const handlers = {recipes: null, loaded: null}; const logs = [];
const list = (a) => ({toArray: () => a, forEach: (f) => a.forEach(f)});
const named = (name, members) => ({key: () => ({location: () => name}),
  stream: () => ({toArray: () => members.map((m) => ({unwrapKey: () => ({get: () => ({location: () => m})})}))})});
const reg = (tags) => ({keySet: () => list(['a:ingot', 'a:ore_item']), getTags: () => ({toArray: () => tags})});
const BuiltIn = {ITEM: reg([named('c:ingots', ['a:ingot'])]), BLOCK: reg([named('minecraft:mineable/pickaxe', ['a:ore'])]),
  FLUID: reg([named('c:water', ['minecraft:water'])])};
if (mode === 'bad-registry') { BuiltIn.BLOCK = {getTags: () => { throw new Error('nope'); }}; }
const server = {
  reloadableRegistries: () => ({getKeys: () => list(['a:blocks/ore']), getLootTable: () => ({})}),
  registryAccess: () => ({createSerializationContext: () => ({})}),
};
const classes = {
  'com.google.gson.JsonParser': {parseString: (t) => t},
  'net.minecraft.core.registries.BuiltInRegistries': BuiltIn,
  'net.minecraft.core.registries.Registries': {LOOT_TABLE: 'LT'},
  'net.minecraft.resources.ResourceKey': {create: (r, id) => id},
  'net.minecraft.world.level.storage.loot.LootTable': {DIRECT_CODEC: {encodeStart: () =>
    ({result: () => ({get: () => ({toString: () => '{"pools":[]}'})})})}},
  'com.mojang.serialization.JsonOps': {INSTANCE: {}},
};
global.Java = {loadClass: (n) => { if (!classes[n]) throw new Error('blocked ' + n); return classes[n]; }};
global.JsonIO = {write: (p, t) => { written[p] = t; }};
global.Item = {of: (id) => ({maxStackSize: id === 'a:ore_item' ? 1 : 64})};
global.Ingredient = {all: {itemIds: list(['a:ingot'])}, of: () => ({itemIds: list(['a:ingot'])})};
global.Utils = {getServer: () => (mode === 'late-server' ? null : server)};
global.console = {log: (m) => logs.push(String(m))};
global.ServerEvents = {recipes: (f) => { handlers.recipes = f; }, loaded: (f) => { handlers.loaded = f; }};
eval(src);
handlers.recipes({forEachRecipe: (_f, cb) => {
  cb({id: 'a:r1', json: {toString: () => '{"type":"minecraft:smelting","ingredient":{"tag":"c:ingots"}}'}});
  cb({id: 'm:r2', json: {toString: () => '{"type":"mymod:pressing","input":{"item":"a:ingot"}}'}});
}});
if (mode === 'late-server') { if (Object.keys(written).length) throw new Error('finished too early'); handlers.loaded({server}); }
console = {log: console.log};
process.stdout.write(JSON.stringify({written, logs}));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ExporterScriptTest(unittest.TestCase):
    """Runs the real exporter against a stand-in for the KubeJS globals (the real calls are CP-439's hand run)."""

    def run_js(self, mode):
        mock = Path(tempfile.mkdtemp()) / "mock.js"
        mock.write_text(MOCK)
        r = subprocess.run(["node", str(mock), str(HERE / "export" / "zz_lab_export.js"), mode],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads(r.stdout)
        return json.loads(res["written"]["kubejs/lab_export/raw.json"]), res["logs"]

    def test_writes_every_section(self):
        raw, logs = self.run_js("ok")
        self.assertEqual(sorted(raw["tags"]), ["block", "fluid", "item"])
        self.assertEqual(raw["tags"]["item"], {"c:ingots": ["a:ingot"]})
        self.assertEqual(raw["tags"]["block"], {"minecraft:mineable/pickaxe": ["a:ore"]})
        self.assertEqual(raw["items"], {"a:ingot": 64, "a:ore_item": 1})
        self.assertEqual(sorted(raw["recipes"]), ["a:r1", "m:r2"])
        self.assertEqual(raw["loot"], {"a:blocks/ore": {"pools": []}})
        self.assertEqual(raw["done"]["methods"]["loot"], "reloadableRegistries")
        self.assertEqual(raw["done"]["loot_tables"], 1)
        self.assertTrue(any(line.startswith("[LABDUMP] done ") for line in logs))

    def test_loot_retried_when_the_server_is_not_there_yet(self):
        raw, _ = self.run_js("late-server")
        self.assertEqual(raw["loot"], {"a:blocks/ore": {"pools": []}})

    def test_one_failing_registry_does_not_stop_the_dump(self):
        raw, _ = self.run_js("bad-registry")
        self.assertEqual(raw["tags"]["block"], {})
        self.assertEqual(raw["done"]["methods"]["block_tags"], "none")
        self.assertGreater(raw["done"]["errors"], 0)
        self.assertEqual(len(raw["recipes"]), 2)


if __name__ == "__main__":
    unittest.main()
