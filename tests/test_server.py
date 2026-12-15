"""The web server's own logic: recipe wording, machine-recipe inputs, the modpack page profile."""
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


if __name__ == "__main__":
    unittest.main()
