import tempfile
import unittest
from pathlib import Path

from quests import Book, SnbtError, loads

CHAPTER = '''{
\tautofocus_id: "A1"
\tdefault_quest_shape: ""
\tfilename: "c1"
\tgroup: "G1"
\ticon: { components: { "ftbquests:icon": "ns:textures/i.png" }, id: "ftbquests:custom_icon" }
\tid: "C1"
\timages: [{ height: 70.0d, image: "ns:textures/bg.png", order: -3, rotation: 0.0d, width: 100.0d, x: 0.0d, y: 0.0d }]
\torder_index: 1
\tquests: [
\t\t{
\t\t\ticon: { id: "minecraft:grass_block" }
\t\t\tid: "A1"
\t\t\trewards: [{ id: "R1", type: "xp", xp: 50 }]
\t\t\tshape: "gear"
\t\t\tsize: 2.0d
\t\t\ttasks: [{ advancement: "ns:a", criterion: "", id: "T1", type: "advancement" }]
\t\t\tx: 0.0d
\t\t\ty: 0.0d
\t\t}
\t\t{
\t\t\tdependencies: ["A1"]
\t\t\tid: "A2"
\t\t\toptional: true
\t\t\ttasks: [{ count: 4L, id: "T2", item: { count: 1, id: "minecraft:oak_planks" }, type: "item" }]
\t\t\tx: 2.5d
\t\t\ty: -1.0d
\t\t}
\t]
}'''
LANG = '''{
\tchapter_group.G1.title: "Group One"
\tchapter.C1.title: "Chapter One"
\tquest.A1.quest_desc: [
\t\t"Line one"
\t\t"Line two"
\t]
\tquest.A1.title: "First"
\ttask.T1.title: "Do it"
}'''
GROUPS = '{\n\tchapter_groups: [\n\t\t{ id: "G1" }\n\t\t{ id: "G0" }\n\t]\n}'


class SnbtTests(unittest.TestCase):
    def test_values(self):
        v = loads('{a: 1, b: 2.5d, c: 3L, d: true, e: "x\\"y", f: [1 2, 3], g: {h: bare}, "q:r": 0b, i: [I; 1, 2]}')
        self.assertEqual(v, {"a": 1, "b": 2.5, "c": 3, "d": True, "e": 'x"y', "f": [1, 2, 3],
                             "g": {"h": "bare"}, "q:r": 0, "i": [1, 2]})
        self.assertIsInstance(v["b"], float)

    def test_newline_separated_and_comments(self):
        self.assertEqual(loads("{\n a: 1 # note\n b: [\n  \"x\"\n  \"y\"\n ]\n}"), {"a": 1, "b": ["x", "y"]})

    def test_errors(self):
        for bad in ('{a 1}', '{a: [1}', '{a: "x}', '{a: 1} extra', ''):
            with self.assertRaises(SnbtError):
                loads(bad)


class BookTests(unittest.TestCase):
    def make(self, d: Path):
        (d / "chapters").mkdir(parents=True)
        (d / "lang").mkdir()
        (d / "chapters" / "c1.snbt").write_text(CHAPTER)
        (d / "lang" / "en_us.snbt").write_text(LANG)
        (d / "chapter_groups.snbt").write_text(GROUPS)
        return Book(d)

    def test_tree_and_titles(self):
        with tempfile.TemporaryDirectory() as d:
            b = self.make(Path(d))
            self.assertEqual(b.errors, [])
            t = b.tree()
            self.assertEqual([g["title"] for g in t["groups"]], ["Group One", "G0"])   # empty group G0 listed, to be flagged
            self.assertEqual(t["groups"][1]["chapters"], [])
            self.assertEqual(t["groups"][0]["chapters"][0]["title"], "Chapter One")
            self.assertEqual(t["groups"][0]["chapters"][0]["quest_count"], 2)
            self.assertEqual(t["groups"][0]["chapters"][0]["icon"], {"image": "ns:textures/i.png"})

    def test_chapter_detail(self):
        with tempfile.TemporaryDirectory() as d:
            ch = self.make(Path(d)).chapter("C1")
            a1, a2 = ch["quests"]
            self.assertEqual((a1["title"], a1["description"], a1["shape"], a1["size"]), ("First", ["Line one", "Line two"], "gear", 2.0))
            self.assertEqual(a1["tasks"][0]["title"], "Do it")
            self.assertEqual(a1["rewards"][0]["xp"], 50)
            self.assertIsNone(a2["title"])
            self.assertEqual((a2["shape"], a2["optional"], a2["dependencies"], a2["x"], a2["y"]),
                             ("circle", True, ["A1"], 2.5, -1.0))
            self.assertEqual((a2["tasks"][0]["item"], a2["tasks"][0]["item_count"]), ("minecraft:oak_planks", 4))
            self.assertEqual(ch["images"][0]["width"], 100.0)

    def test_bad_file_reported_not_fatal(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.make(d)
            (d / "chapters" / "broken.snbt").write_text("{oops")
            b = Book(d)
            self.assertEqual(len(b.errors), 1)
            self.assertIn("C1", b.chapters)


if __name__ == "__main__":
    unittest.main()
