"""Tests for the purpose command."""
from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from graph import SnapshotGraph  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
SNAP = FIXTURES / "purpose_snapshot.json"
RULES = FIXTURES / "purpose_rules.json"


def _purpose():
    import tools.cp_analysis.commands.purpose as p  # conftest / __main__ register the alias
    return p


class TestPurpose(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = _purpose()
        cls.rules = cls.p.load_rules(RULES)
        cls.g = SnapshotGraph.from_path(SNAP)
        cls.rows = {r["item"]: r for r in cls.p.compute(cls.g, cls.rules)}

    def test_one_row_per_item(self):
        self.assertEqual(len(self.rows), len(self.g.items))
        self.assertEqual(set(self.rows), set(self.g.items))

    def test_rule_named_on_row(self):
        r = self.rows["alpha:iron_pick"]
        self.assertEqual((r["purpose"], r["rule"]), ("tool/pickaxe", "t-pick"))
        self.assertEqual(r["name"], "Iron Pick")

    def test_tag_beats_id_beats_mod(self):
        self.assertEqual(self.rows["alpha:oak_stairs"]["rule"], "i-stairs")
        self.assertEqual(self.rows["beta:widget"]["rule"], "m-beta")
        self.assertEqual(self.rows["beta:bread_loaf"]["rule"], "t-food")

    def test_purpose_2_is_next_different_purpose(self):
        r = self.rows["alpha:steel_ingot"]
        # tag ingot and id ingot give the same purpose, so no second purpose
        self.assertEqual((r["purpose"], r["purpose_2"]), ("material/ingot", ""))
        g = self.rows["beta:copper_gear"]
        self.assertEqual((g["purpose"], g["rule"], g["purpose_2"], g["rule_2"]),
                         ("material/gear", "t-gear", "machine/misc", "m-beta"))

    def test_unmatched_is_unflagged(self):
        r = self.rows["gamma:unknown_thing"]
        self.assertEqual((r["purpose"], r["rule"]), ("unflagged", ""))
        self.assertEqual(self.rows["alpha:mystery"]["purpose"], "unflagged")

    def test_recipe_and_loot_counts(self):
        steel = self.rows["alpha:steel_ingot"]
        self.assertEqual((steel["recipes_making"], steel["recipes_using"]), (1, 1))
        # beta:gear_use uses tag c:gears, which nests c:gears/nested -> alpha:mystery
        mystery = self.rows["alpha:mystery"]
        self.assertEqual((mystery["recipes_making"], mystery["recipes_using"]), (0, 2))
        self.assertEqual((mystery["loot_count"], mystery["loot_sources"]), (1, ["alpha:blocks/mystery"]))

    def test_run_writes_files_and_proves_completeness(self):
        with tempfile.TemporaryDirectory() as d:
            buf = StringIO()
            with redirect_stdout(buf):
                code = self.p.run(str(SNAP), str(RULES), d, "json")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(buf.getvalue()), {"items": 8, "rows": 8, "unflagged": 2, "out": d})
            with open(Path(d) / "purpose.csv", encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), len(self.g.items))
            md = (Path(d) / "purpose-summary.md").read_text(encoding="utf-8")
            lines = md.splitlines()
            self.assertIn("- Items in snapshot: 8", lines[2:6])
            self.assertIn("- Rows written: 8 (OK: rows equal items)", lines[2:6])
            self.assertIn("- Unflagged (no rule matched): 2", lines[2:6])

    def test_summary_sections(self):
        md = self.p.summary_md(list(self.rows.values()), len(self.g.items), "x.json")
        self.assertIn("## Items per purpose", md)
        self.assertIn("## Items per mod per purpose", md)
        self.assertIn("## Overlap: mods that provide each purpose", md)
        self.assertIn("| material/ingot | 1 | 1 |", md)
        self.assertIn("| unflagged | 2 | 2 |", md)
        self.assertIn("- **alpha** (4): decor/stairs 1, material/ingot 1, tool/pickaxe 1, unflagged 1", md)
        self.assertIn("- **material/gear** (1 mods): beta (1)", md)

    def test_default_rules_load(self):
        rules = self.p.load_rules(self.p.DEFAULT_RULES)
        self.assertEqual(len({r["id"] for r in rules}), len(rules))

    def test_duplicate_rule_id_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "r.json"
            bad.write_text(json.dumps({"tag_rules": [
                {"id": "x", "tag": ["a"], "purpose": "p"}, {"id": "x", "tag": ["b"], "purpose": "q"}]}))
            with self.assertRaises(ValueError):
                self.p.load_rules(bad)

    def _assert_rule_rejected(self, rules: dict, rule_id: str) -> None:
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "r.json"
            bad.write_text(json.dumps(rules))
            with self.assertRaisesRegex(ValueError, f"rule {rule_id}:"):
                self.p.load_rules(bad)

    def test_tag_given_as_string_rejected(self):
        self._assert_rule_rejected({"tag_rules": [{"id": "a", "tag": "c:foods", "purpose": "food"}]}, "a")

    def test_tag_list_with_non_string_rejected(self):
        self._assert_rule_rejected({"tag_rules": [{"id": "a", "tag": ["c:foods", 3], "purpose": "food"}]}, "a")

    def test_id_rule_without_regex_rejected(self):
        self._assert_rule_rejected({"id_rules": [{"id": "b", "purpose": "decor"}]}, "b")

    def test_id_rule_with_bad_regex_rejected(self):
        self._assert_rule_rejected({"id_rules": [{"id": "b", "id_regex": "(", "purpose": "decor"}]}, "b")

    def test_mods_given_as_string_rejected(self):
        self._assert_rule_rejected(
            {"id_rules": [{"id": "c", "id_regex": "_stairs$", "mods": "create", "purpose": "decor"}]}, "c")

    def test_mod_default_with_non_string_mod_rejected(self):
        self._assert_rule_rejected({"mod_defaults": [{"id": "d", "mod": ["create"], "purpose": "tech"}]}, "d")


class TestShippedRuleOrder(unittest.TestCase):
    """Order checks against the rules file the command ships with."""

    @classmethod
    def setUpClass(cls):
        cls.p = _purpose()
        cls.rules = cls.p.load_rules(cls.p.DEFAULT_RULES)

    def classify(self, item, tags=()):
        return self.p.classify(item, item.split(":")[0], list(tags), self.rules)

    def test_stages_run_tag_then_id_then_mod(self):
        stages = [r["stage"] for r in self.rules]
        self.assertEqual(stages, sorted(stages, key=["tag", "id", "mod"].index))

    def test_specific_id_rule_beats_mod_default(self):
        purpose, rule, purpose_2, rule_2 = self.classify("rechiseled:chisel")
        self.assertEqual((purpose, rule), ("tool/chisel", "id-rechiseled-chisel"))
        self.assertEqual((purpose_2, rule_2), ("decor/chiseled", "mod-rechiseled"))
        purpose, rule, _, _ = self.classify("rechiseled:oak_planks")
        self.assertEqual((purpose, rule), ("material/wood", "id-planks"))
        purpose, rule, _, _ = self.classify("rechiseled:some_block")
        self.assertEqual((purpose, rule), ("decor/chiseled", "mod-rechiseled"))

    def test_ars_armor_beats_spellcasting_default(self):
        purpose, rule, purpose_2, _ = self.classify("ars_elemental:air_hat")
        self.assertEqual((purpose, rule, purpose_2), ("armor", "id-ars-armor", "magic/spellcasting"))
        purpose, rule, _, _ = self.classify("ars_elemental:air_focus")
        self.assertEqual((purpose, rule), ("magic/spellcasting", "mod-ars-elemental"))

    def test_tag_rule_beats_id_rule_and_default(self):
        purpose, rule, _, _ = self.classify("modern_industrialization:steel_block", ["c:storage_blocks/steel"])
        self.assertEqual((purpose, rule), ("material/storage_block", "tag-storage-blocks"))
        purpose, rule, _, _ = self.classify("modern_industrialization:odd_machine")
        self.assertEqual((purpose, rule), ("machine/processing", "mod-modern-industrialization"))

    def test_mod_restricted_id_rule_stays_in_its_mod(self):
        self.assertEqual(self.classify("minecraft:iron_block")[1], "")  # no tag, id-mi-block is MI only
        self.assertEqual(self.classify("modern_industrialization:tin_block")[1], "id-mi-block")

    def test_productivetrees_items_split_by_id_then_default(self):
        self.assertEqual(self.classify("productivetrees:alder_sign")[1], "id-sign")
        self.assertEqual(self.classify("productivetrees:advanced_alder_beehive")[1], "id-beehive")
        self.assertEqual(self.classify("productivetrees:alder_fruit")[1], "mod-productivetrees")

    def test_butchery_food_id_beats_default(self):
        self.assertEqual(self.classify("butchery:pork_chop_raw")[1], "id-butchery-meat")
        self.assertEqual(self.classify("butchery:meat_hook")[1], "mod-butchery")

    def test_pressure_plate_beats_material_plate(self):
        for item in ("minecraft:oak_pressure_plate", "productivetrees:alder_pressure_plate"):
            purpose, rule, _, _ = self.classify(item)
            self.assertEqual((purpose, rule), ("decor/pressure_plate", "id-pressure-plate"), item)
        self.assertEqual(self.classify("modern_industrialization:steel_plate")[1], "id-plate")

    def test_doors_and_trapdoors_use_id_door(self):
        for item in ("minecraft:oak_door", "productivetrees:alder_trapdoor"):
            self.assertEqual(self.classify(item)[:2], ("decor/door", "id-door"), item)
        self.assertNotIn("id-trapdoor-door", [r["id"] for r in self.rules])

    def test_mc_stone_matches_whole_ids_only(self):
        self.assertEqual(self.classify("minecraft:stone")[:2], ("decor/block", "id-mc-stone"))
        self.assertEqual(self.classify("minecraft:prismarine")[:2], ("decor/block", "id-mc-stone"))
        for item in ("minecraft:clay_ball", "minecraft:prismarine_shard", "minecraft:prismarine_crystals"):
            self.assertNotEqual(self.classify(item)[1], "id-mc-stone", item)

    def test_unknown_mod_still_unflagged(self):
        self.assertEqual(self.classify("nosuchmod:thing"), ("unflagged", "", "", ""))


if __name__ == "__main__":
    unittest.main()
