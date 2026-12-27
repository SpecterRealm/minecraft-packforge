import unittest

from quests.order import quest_order


def q(i, deps=(), x=0, y=0):
    return {"id": i, "dependencies": list(deps), "x": x, "y": y}


class OrderTests(unittest.TestCase):
    def test_each_quest_after_what_it_needs_higher_up_first(self):
        out = quest_order([q("c", ["a", "b"], y=2), q("b", y=1), q("a", y=0), q("d", ["c"], y=-5)])
        self.assertEqual([(o["id"], o["step"]) for o in out], [("a", 0), ("b", 0), ("c", 1), ("d", 2)])

    def test_lines_from_other_chapters_mark_an_entry_and_hold_nothing_back(self):
        out = quest_order([q("a", ["elsewhere"]), q("b", ["a"], y=1)])
        self.assertEqual([(o["id"], o["step"], o["entry"]) for o in out], [("a", 0, True), ("b", 1, False)])

    def test_a_loop_comes_last_marked(self):
        out = quest_order([q("a", ["b"]), q("b", ["a"], y=1), q("c", y=2)])
        self.assertEqual([(o["id"], o["loop"]) for o in out], [("c", False), ("a", True), ("b", True)])
