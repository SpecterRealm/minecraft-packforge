import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import modlist


class ModListTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def pack(self, name, *slugs):
        d = self.root / name / "mods"
        d.mkdir(parents=True, exist_ok=True)
        for f in d.iterdir():
            f.unlink()
        for s in slugs:
            (d / f"{s}.pw.toml").write_text(f'name = "{s.title()}"\nfilename = "{s}.jar"\n[update.curseforge]\nfile-id = 1\nproject-id = 7\n')

    def jar(self, mod, deps=(), files=None, folder="jars"):
        d = self.root / folder
        d.mkdir(exist_ok=True)
        toml = f'license = "MIT"\n[[mods]]\nmodId = "{mod}"\nversion = "1"\ndisplayName = "The {mod}"\n'
        for i, kind in deps:
            toml += f'[[dependencies.{mod}]]\nmodId = "{i}"\ntype = "{kind}"\n'
        with zipfile.ZipFile(d / f"{mod}-1.jar", "w") as z:
            z.writestr("META-INF/neoforge.mods.toml", toml)
            for name, data in (files or {}).items():
                z.writestr(name, json.dumps(data))
        return d

    def test_dropped_mod_stays_listed_without_the_pack(self):
        mods = {}
        self.pack("a", "one", "two")
        self.pack("b", "one")
        modlist.add_packs(mods, self.root, ["a", "b"])
        self.assertEqual(mods["one"]["packs"], ["a", "b"])
        self.pack("a", "one")
        modlist.add_packs(mods, self.root, ["a", "b"])
        self.assertNotIn("packs", mods["two"])
        self.assertEqual(mods["two"]["was_in"], ["a"])
        self.assertNotIn("was_in", mods["one"])

    def test_missing_pack_is_an_error(self):
        with self.assertRaises(FileNotFoundError):
            modlist.add_packs({}, self.root, ["nope"])

    def test_public_list_holds_only_names_and_links_of_mods_we_run(self):
        mods = {}
        self.pack("a", "one")
        modlist.add_packs(mods, self.root, ["a"])
        modlist.merge(mods, "one", note="private", builds_on=["x"])
        modlist.merge(mods, "seen", name="Seen", urls={"site": "u"})
        self.assertEqual(modlist.public(mods), {"one": {"slug": "one", "name": "One", "urls": {"curseforge": modlist.CF + "one"}}})

    def test_shipped_public_list_has_no_other_fields(self):
        for row in modlist.load(modlist.PUBLIC).values():
            self.assertLessEqual(set(row), set(modlist.PUBLIC_FIELDS))

    def test_works_with_needs_every_mod(self):
        self.jar("both", [("a", "required"), ("b", "optional")])
        self.jar("one", [("a", "required")])
        self.jar("hates", [("a", "required"), ("b", "incompatible")])
        d = self.jar("data", [], {"data/data/recipe/x.json": {"type": "a:press", "input": {"item": "a:gear"}, "result": {"id": "b:cog"}}})
        jars = {}
        self.assertEqual(modlist.add_jars(jars, [d]), 4)
        self.assertEqual(modlist.add_jars(jars, [d]), 0)
        rows = modlist.works_with(jars, ["a", "b"])
        self.assertEqual([r["id"] for r in rows], ["both", "data"])
        self.assertEqual(rows[0]["how"], {"a": ["needs"], "b": ["supports"]})
        self.assertEqual(rows[1]["how"], {"a": ["recipes"], "b": ["recipes"]})

    def test_resolve_by_id_name_slug_or_mention(self):
        jars = {}
        modlist.add_jars(jars, [self.jar("one", [("other_mod", "optional")])])
        mods = {"the-one-mod": {"slug": "the-one-mod", "jar": "one-1.jar"}}
        for text in ("one", "The One", "the-one-mod"):
            self.assertEqual(modlist.resolve(jars, mods, text), "one")
        self.assertEqual(modlist.resolve(jars, mods, "other-mod"), "other_mod")
        with self.assertRaises(LookupError):
            modlist.resolve(jars, mods, "nothing")

    def test_links_from_the_file_and_modrinth_fill_the_gap(self):
        mods = {"a": {"slug": "a", "jar": "a.jar", "urls": {"curseforge": "c"}}, "b": {"slug": "b", "jar": "b.jar", "urls": {"curseforge": "c"}}}
        self.assertEqual(modlist.only_curseforge(mods), ["a", "b"])
        jars = {"a": {"id": "a", "jars": ["a.jar"], "urls": {"github": "https://github.com/x/a", "curseforge": "other"}}}
        modlist.add_links(mods, jars, {"b.jar": {"url": "https://modrinth.com/mod/b", "source": ""}})
        self.assertEqual(mods["a"]["urls"], {"curseforge": "c", "github": "https://github.com/x/a"})
        self.assertEqual(modlist.only_curseforge(mods), [])

    def test_round_trip_keeps_odd_line_breaks(self):
        p = self.root / "m.jsonl"
        modlist.save({"b": {"slug": "b", "name": "B\u2028x"}}, p)
        self.assertEqual(modlist.load(p)["b"]["name"], "B\u2028x")


if __name__ == "__main__":
    unittest.main()
