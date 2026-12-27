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

    def test_item_categories(self):
        lib.update(self.root, "ae2", item="ae2:crystal", facts={"categories": ["Technology", " Ores and Resources ", "Technology"]})
        self.assertEqual(lib.item_facts(self.root, "ae2:crystal"), {"categories": ["Ores and Resources", "Technology"]})
        lib.update(self.root, "ae2", item="ae2:crystal", facts={"categories": []})
        self.assertEqual(lib.item_facts(self.root, "ae2:crystal"), {})

    def test_rejects_paths(self):
        with self.assertRaises(ValueError):
            lib.update(self.root, "../evil", {"notes": "x"})


if __name__ == "__main__":
    unittest.main()


class ModrinthDescribe(unittest.TestCase):
    def test_matches_by_hash_and_skips_unknown(self):
        from unittest import mock

        from library import modrinth
        calls = []

        def fake(path, body=None):
            calls.append(path)
            if path == "/version_files":
                return {"h-a": {"project_id": "P1"}}
            return [{"id": "P1", "slug": "alpha", "title": "Alpha", "description": "Does a thing.",
                     "source_url": "https://github.com/x/alpha"}]
        with mock.patch.object(modrinth, "_call", fake), mock.patch.object(modrinth, "sha1", lambda p: "h-" + str(p)):
            out = modrinth.describe({"alpha": Path("a"), "beta": Path("b")})
        self.assertEqual(out, {"alpha": {"title": "Alpha", "description": "Does a thing.", "url": "https://modrinth.com/mod/alpha",
                                         "source": "https://github.com/x/alpha"}})
        self.assertTrue(calls[1].startswith("/projects?ids="))


class ModrinthUpdates(unittest.TestCase):
    def test_updates_list_only_jars_with_a_newer_build_on_the_current_version(self):
        from unittest import mock

        from library import modrinth

        def fake(path, body=None):
            if path == "/version_files":
                return {"h-a.jar": {"id": "V1", "project_id": "P1", "version_number": "1.0"},
                        "h-b.jar": {"id": "W1", "project_id": "P2", "version_number": "2.0"}}
            if path == "/tag/game_version":
                return [{"version": "1.21.1", "version_type": "release"}]
            if path == "/version_files/update" and body["game_versions"] == ["1.21.1"]:
                return {"h-a.jar": {"id": "V2", "version_number": "1.1"}, "h-b.jar": {"id": "W1", "version_number": "2.0"}}
            return {}
        with mock.patch.object(modrinth, "_call", fake), mock.patch.object(modrinth, "sha1", lambda p: "h-" + Path(p).name):
            out = modrinth.check(Path("."), {"a.jar": ["a"], "b.jar": ["b"]}, "1.21.1")
        self.assertEqual(out["updates"], {"a.jar": "1.1"})
