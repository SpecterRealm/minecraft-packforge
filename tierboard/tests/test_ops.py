import unittest

from tierboard import MoveError, move_item


def grid():
    return {"tiers": [
        {"id": "t1", "name": "One", "shared": [{"item": "a:shared", "kind": "gate"}], "cells": {"mech": ["a:plain", {"item": "a:both", "kind": "gate"}]}},
        {"id": "t2", "name": "Two", "shared": [], "cells": {"mech": [], "magic": [{"item": "a:both", "kind": "gate"}]}},
        {"id": "t3", "name": "Three", "cells": {}},
    ]}


class MoveTests(unittest.TestCase):
    def test_item_keeps_its_lane_and_entry_when_moved(self):
        m = grid()
        self.assertEqual(move_item(m, "a:plain", "t3"), 1)
        self.assertEqual(m["tiers"][0]["cells"]["mech"], [{"item": "a:both", "kind": "gate"}])
        self.assertEqual(m["tiers"][2]["cells"], {"mech": ["a:plain"]})

    def test_shared_item_stays_shared_and_keeps_its_kind(self):
        m = grid()
        move_item(m, "a:shared", "t2")
        self.assertEqual(m["tiers"][0]["shared"], [])
        self.assertEqual(m["tiers"][1]["shared"], [{"item": "a:shared", "kind": "gate"}])

    def test_bridge_item_in_two_lanes_moves_from_both(self):
        m = grid()
        self.assertEqual(move_item(m, "a:both", "t3"), 2)
        self.assertEqual(sorted(m["tiers"][2]["cells"]), ["magic", "mech"])
        self.assertFalse(m["tiers"][1]["cells"]["magic"])

    def test_moving_to_the_tier_it_is_in_changes_nothing(self):
        m = grid()
        self.assertEqual(move_item(m, "a:plain", "t1"), 0)
        self.assertEqual(m, grid())

    def test_unknown_tier_or_item_is_an_error_and_leaves_the_data_alone(self):
        m = grid()
        with self.assertRaises(MoveError):
            move_item(m, "a:plain", "t9")
        with self.assertRaises(MoveError):
            move_item(m, "a:nothing", "t2")
        self.assertEqual(m, grid())

    def test_old_override_entries_are_dropped(self):
        m = grid()
        m["tiers"][1]["overrides"] = [{"item": "a:plain", "kind": "override"}]
        move_item(m, "a:plain", "t3")
        self.assertNotIn("overrides", m["tiers"][1])


if __name__ == "__main__":
    unittest.main()
