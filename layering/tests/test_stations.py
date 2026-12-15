import unittest

from layering.depth import compute_depths
from layering.stations import StationMap, is_free

ITEMS = {"m:ore", "m:crusher", "m:bronze_mixer", "m:dust", "m:plate", "m:log", "m:planks", "x:pedestal_a"}


class StationTests(unittest.TestCase):
    def sm(self, table=None):
        sm = StationMap(ITEMS, {}, None, None)
        sm.table = table or {}
        return sm

    def test_vanilla_and_bare_types_need_no_station(self):
        self.assertTrue(is_free("minecraft:smelting"))
        self.assertTrue(is_free("crafting_shaped"))
        self.assertFalse(is_free("m:crusher"))

    def test_guess_finds_the_machine_by_name_or_suffix(self):
        sm = self.sm()
        self.assertEqual(sm.slots("m:crusher"), [["m:crusher"]])
        self.assertEqual(sm.slots("m:mixer"), [["m:bronze_mixer"]])
        self.assertEqual(sm.slots("m:nothing"), [])
        self.assertIn("m:mixer", sm.guessed)

    def test_explicit_table_wins_and_globs_and_all_of_work(self):
        sm = self.sm({"m:crusher": ["m:bronze_mixer"], "m:combo": [["m:crusher", "m:bronze_mixer"]], "m:gone": ["z:*"]})
        self.assertEqual(sm.slots("m:crusher"), [["m:bronze_mixer"]])
        self.assertEqual(sm.slots("m:combo"), [["m:crusher"], ["m:bronze_mixer"]])
        self.assertEqual(sm.slots("m:gone"), [])

    def test_a_machine_made_item_is_no_shallower_than_its_machine(self):
        press = {"type": "m:crusher", "ingredient": {"item": "m:ore"}, "result": {"id": "m:dust"}}
        build = {"type": "crafting_shaped", "key": {"a": {"item": "m:planks"}}, "result": {"id": "m:crusher"}}
        plank = {"type": "crafting_shaped", "key": {"a": {"item": "m:log"}}, "result": {"id": "m:planks"}}
        d = compute_depths([press, build, plank], {}, {"m:ore", "m:log"}, stations=self.sm())
        self.assertEqual((d["m:planks"], d["m:crusher"], d["m:dust"]), (1, 2, 3))
        d2 = compute_depths([press], {}, {"m:ore"}, stations=self.sm())
        self.assertNotIn("m:dust", d2)                 # the machine exists but cannot be obtained
        loose = dict(press, type="m:unknown_type")
        self.assertIn("m:dust", compute_depths([loose], {}, {"m:ore"}, stations=self.sm()))   # no machine known: free


class JeiTests(unittest.TestCase):
    def test_jei_catalysts_become_stations_and_yield_to_the_pack_file(self):
        import json, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            j = Path(d) / "jei.json"
            j.write_text(json.dumps({"data": {"categories": [
                {"uid": "m:crusher", "catalysts": ["m:bronze_mixer", "fluid:x", "gone:y"]}, {"uid": "m:none", "catalysts": []}]}}))
            sm = StationMap(ITEMS, {}, None, None, j)
            self.assertEqual(sm.describe("m:crusher")[0], "jei")
            self.assertEqual(sm.slots("m:crusher"), [["m:bronze_mixer"]])
            self.assertEqual(sm.describe("m:none")[0], "none")
            sm2 = StationMap(ITEMS, {}, None, None, j)
            sm2.pack = {"m:crusher": ["m:crusher"]}; sm2.table = {**sm2.jei, **sm2.pack}
            self.assertEqual(sm2.describe("m:crusher")[0], "pack")


if __name__ == "__main__":
    unittest.main()
