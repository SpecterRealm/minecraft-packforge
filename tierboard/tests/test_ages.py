import unittest

from tierboard import MoveError, add_age, coverage, edit_age, remove_age, set_entry


def grid():
    return {
        "lanes": [{"id": "mech"}, {"id": "magic"}, {"id": "lab"}, {"id": "combat", "all_packs": True}],
        "tiers": [
            {"id": "t0", "name": "Hand", "lane_neutral": True},
            {"id": "t1", "name": "Stone", "shared": [{"item": "a:furnace", "kind": "gate"}], "cells": {}},
            {"id": "t2", "name": "Machine", "opens_after": 2,
             "cells": {"mech": [{"item": "a:press", "kind": "gate"}], "magic": [{"item": "a:gem", "kind": "activity"}],
                       "combat": [{"item": "a:sword", "kind": "gate"}]}},
        ]}


class AgeTests(unittest.TestCase):
    def test_coverage_counts_paths_with_an_opener(self):
        c = coverage(grid())
        self.assertFalse(c["t0"]["short"])                       # bare hands is never flagged
        self.assertEqual(c["t1"]["paths"], ["mech", "magic", "lab"])  # a shared opener counts for every path
        self.assertEqual(c["t2"]["paths"], ["mech"])              # an activity is not an opener; combat is not a path
        self.assertTrue(c["t2"]["short"])

    def test_edit_age_sets_name_meaning_and_opens_after(self):
        m = grid()
        edit_age(m, "t1", name=" Stone Age ", meaning="First tools", opens_after=3)
        self.assertEqual((m["tiers"][1]["name"], m["tiers"][1]["meaning"], m["tiers"][1]["opens_after"]),
                         ("Stone Age", "First tools", 3))
        with self.assertRaises(MoveError):
            edit_age(m, "t1", opens_after=4)                      # only three paths
        with self.assertRaises(MoveError):
            edit_age(m, "t1", name="  ")

    def test_add_age_after_another_gets_a_new_id(self):
        m = grid()
        a = add_age(m, "t1", "Metal Age")
        self.assertEqual([t["id"] for t in m["tiers"]], ["t0", "t1", "a1", "t2"])
        self.assertEqual(add_age(m, None, "Before")["id"], "a2")
        self.assertEqual(m["tiers"][0]["name"], "Before")
        self.assertEqual(a["cells"], {})

    def test_only_an_empty_age_can_be_removed(self):
        m = grid()
        with self.assertRaises(MoveError):
            remove_age(m, "t1")
        add_age(m, "t1", "Empty")
        remove_age(m, "a1")
        self.assertEqual([t["id"] for t in m["tiers"]], ["t0", "t1", "t2"])

    def test_set_entry_adds_replaces_and_removes(self):
        m = grid()
        set_entry(m, "t2", "a:wand", "magic")
        self.assertIn({"item": "a:wand", "kind": "gate"}, m["tiers"][2]["cells"]["magic"])
        self.assertFalse(coverage(m)["t2"]["short"])
        set_entry(m, "t2", "a:gem", "magic", kind="gate")         # an activity turned into an opener, listed once
        self.assertEqual([e for e in m["tiers"][2]["cells"]["magic"] if e["item"] == "a:gem"], [{"item": "a:gem", "kind": "gate"}])
        set_entry(m, "t2", "a:wand", "magic", remove=True)
        self.assertNotIn("a:wand", [e["item"] for e in m["tiers"][2]["cells"]["magic"]])
        with self.assertRaises(MoveError):
            set_entry(m, "t2", "a:x", "nowhere")
        with self.assertRaises(MoveError):
            set_entry(m, "t2", "a:x", "mech", remove=True)


if __name__ == "__main__":
    unittest.main()
