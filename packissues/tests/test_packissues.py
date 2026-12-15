import unittest

import packissues as p


class T(unittest.TestCase):
    def test_recipe_failures_per_mod(self):
        r = p.recipe_failures({"a": ["a:x", "a:y"], "b": []})
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["severity"], r[0]["count"], r[0]["link"]["q"]), ("high", 2, "a"))

    def test_quest_items_split_missing_and_unmade(self):
        rows = [{"item": "a:x", "quest": "Q1", "chapter": "c", "state": "missing"},
                {"item": "a:x", "quest": "Q2", "chapter": "c", "state": "missing"},
                {"item": "b:y", "quest": "Q3", "chapter": "c", "state": "unmade"}]
        r = {i["kind"]: i for i in p.quest_items(rows, {"b:y": "Why"})}
        self.assertEqual(r["quest_item_missing"]["count"], 2)
        self.assertEqual(r["quest_item_unmade"]["severity"], "medium")
        self.assertIn("Why", r["quest_item_unmade"]["title"])

    def test_key_conflict_is_low_and_names_the_mods(self):
        g = [{"key": "key.keyboard.b", "modifier": "NONE", "ids": ["1", "2"]}]
        r = p.key_conflicts(g, {"1": "m", "2": "n"}, {"1": "One"})[0]
        self.assertEqual((r["severity"], r["detail"], r["sample"]), ("low", "Mods: m, n.", ["One", "2"]))

    def test_runs(self):
        runs = [{"ok": False, "mods": ["z"], "problem": "boom"}, {"ok": False, "mods": ["a", "b"], "problem": "x"},
                {"ok": True, "mods": ["n"], "log": {"errors": 30, "samples": ["e"]}}, {"ok": True, "mods": ["q"], "log": {"errors": 2}}]
        self.assertEqual([i["mod"] for i in p.failed_starts(runs)], ["z"])
        self.assertEqual([i["mod"] for i in p.noisy_mods(runs)], ["n"])

    def test_rank_orders_severity_then_count(self):
        a = p.recipe_failures({"m": ["1"]})[0]
        b = p.recipe_failures({"n": ["1", "2", "3"]})[0]
        c = p.noisy_mods([{"ok": True, "mods": ["z"], "log": {"errors": 99}}])[0]
        self.assertEqual([i["mod"] for i in p.rank([c, a, b])], ["n", "m", "z"])
        self.assertEqual(p.summary([a, b, c])["high"], 2)


if __name__ == "__main__":
    unittest.main()
