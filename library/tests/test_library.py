import tempfile
import unittest
from pathlib import Path

import library as lib


class T(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def test_mod_fields_and_links(self):
        lib.update(self.root, "createcobblestone", {"license": "CC0", "links": {"github": " https://x ", "bogus": "y"}})
        d = lib.load(self.root, "createcobblestone")
        self.assertEqual((d["license"], d["links"]), ("CC0", {"github": "https://x"}))
        lib.update(self.root, "createcobblestone", {"license": "", "links": {"github": ""}})
        d = lib.load(self.root, "createcobblestone")
        self.assertNotIn("license", d)
        self.assertEqual(d["links"], {})

    def test_item_facts(self):
        lib.update(self.root, "m", item="m:gen", facts={"setup": "self-contained", "footprint": "1", "animated": "yes", "junk": 1})
        f = lib.item_facts(self.root, "m:gen")
        self.assertEqual(f, {"setup": "self-contained", "footprint": 1, "animated": True})
        lib.update(self.root, "m", item="m:gen", facts={"setup": "", "footprint": "", "animated": ""})
        self.assertEqual(lib.item_facts(self.root, "m:gen"), {})
        self.assertEqual(lib.known(self.root), ["m"])

    def test_rejects_paths(self):
        with self.assertRaises(ValueError):
            lib.update(self.root, "../evil", {"notes": "x"})


if __name__ == "__main__":
    unittest.main()
