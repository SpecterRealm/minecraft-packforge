import json
import tempfile
import unittest
from pathlib import Path

from edits import TagEditStore, validate_tag_id

PACK = {"c:ingots": ["m:iron", "m:gold"], "c:gems": ["m:ruby"]}


class ValidateTagTests(unittest.TestCase):
    def test_valid(self):
        for t in ("c:ingots", "packforge:test", "my-mod.x:tools/mining_tool", "a_1:b.c-d/e"):
            self.assertIsNone(validate_tag_id(t), t)

    def test_invalid(self):
        for t in (None, "", "#c:ingots", "ingots", "C:ingots", "c:Ingots", "c/x:y", "c:a b", "c:", ":a", "a:b:c"):
            self.assertIsNotNone(validate_tag_id(t), t)


class TagStoreTests(unittest.TestCase):
    def _store(self, d):
        return TagEditStore(Path(d) / "edits" / "tag-edits.json")

    def test_add_new_tag_and_apply(self):
        with tempfile.TemporaryDirectory() as d:
            s = self._store(d)
            self.assertEqual(s.add("packforge:test", ["m:a", "m:b", "m:a"]), 2)       # duplicates ignored
            self.assertEqual(s.add("packforge:test", ["m:b"]), 0)
            got = s.apply(PACK)
            self.assertEqual(got["packforge:test"], ["m:a", "m:b"])
            self.assertEqual(got["c:ingots"], PACK["c:ingots"])

    def test_add_existing_member_is_a_no_op(self):
        with tempfile.TemporaryDirectory() as d:
            s = self._store(d)
            self.assertEqual(s.add("c:ingots", ["m:iron"], PACK["c:ingots"]), 0)
            self.assertEqual(s.tags, {})

    def test_remove_pack_member_and_user_added(self):
        with tempfile.TemporaryDirectory() as d:
            s = self._store(d)
            s.add("c:ingots", ["m:tin"], PACK["c:ingots"])
            self.assertEqual(s.remove("c:ingots", ["m:tin", "m:gold", "m:nope"], PACK["c:ingots"]), 2)
            self.assertEqual(s.tags["c:ingots"], {"add": [], "remove": ["m:gold"]})   # m:tin just dropped from add
            self.assertEqual(s.apply(PACK)["c:ingots"], ["m:iron"])
            # adding a removed pack member back clears the edit entirely
            self.assertEqual(s.add("c:ingots", ["m:gold"], PACK["c:ingots"]), 1)
            self.assertEqual(s.tags, {})

    def test_apply_does_not_change_its_input(self):
        with tempfile.TemporaryDirectory() as d:
            s = self._store(d)
            before = json.loads(json.dumps(PACK))
            s.add("c:ingots", ["m:tin"], PACK["c:ingots"])
            s.remove("c:ingots", ["m:iron"], PACK["c:ingots"])
            got = s.apply(PACK)
            self.assertEqual(got["c:ingots"], ["m:gold", "m:tin"])
            self.assertEqual(PACK, before)
            self.assertIsNot(got["c:ingots"], PACK["c:ingots"])

    def test_save_load_revert(self):
        with tempfile.TemporaryDirectory() as d:
            s = self._store(d)
            s.add("packforge:test", ["m:a"])
            s.remove("c:gems", ["m:ruby"], PACK["c:gems"])
            s.save()
            data = json.loads(s.path.read_text())
            self.assertEqual(data, {"version": 1, "tags": {"c:gems": {"add": [], "remove": ["m:ruby"]},
                                                           "packforge:test": {"add": ["m:a"], "remove": []}}})
            s2 = self._store(d)
            self.assertEqual(s2.apply(PACK)["c:gems"], [])
            self.assertTrue(s2.revert("c:gems"))
            self.assertFalse(s2.revert("c:gems"))
            self.assertTrue(s2.edited("packforge:test"))
            self.assertEqual(s2.apply(PACK)["c:gems"], ["m:ruby"])


if __name__ == "__main__":
    unittest.main()
