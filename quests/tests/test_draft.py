import unittest

from quests import draft, snbt
from quests.snbt import Num

CHAPTER = """{
\tfilename: "a"
\tid: "0000000000000100"
\tquests: [
\t\t{
\t\t\tid: "0000000000000001"
\t\t\ttasks: [{
\t\t\t\tcount: 2L
\t\t\t\tid: "0000000000000002"
\t\t\t\titem: { count: 1, id: "minecraft:oak_log" }
\t\t\t\ttype: "item"
\t\t\t}]
\t\t\tx: 0.0d
\t\t\ty: 0.0d
\t\t}
\t\t{
\t\t\tdependencies: ["0000000000000001"]
\t\t\tid: "0000000000000003"
\t\t\tsize: 1.5d
\t\t\ttasks: [{
\t\t\t\tid: "0000000000000004"
\t\t\t\ttype: "checkmark"
\t\t\t}]
\t\t\tx: 2.0d
\t\t\ty: 0.0d
\t\t}
\t]
}
"""
OTHER = '{\n\tid: "0000000000000200"\n\tquests: [ ]\n}\n'
LANG = '{\n\tchapter.0000000000000100.title: "A"\n\tquest.0000000000000001.title: "Logs"\n}\n'
IDS = {"a": "0000000000000100", "b": "0000000000000200"}


def quest(text, qid):
    return next(q for q in snbt.loads(text, typed=True)["quests"] if q["id"] == qid)


class SnbtTests(unittest.TestCase):
    def test_numbers_keep_their_type(self):
        t = snbt.loads("{ a: 2.0d, b: 2L, c: 1, d: 0.5f, e: true }", typed=True)
        self.assertEqual(t, {"a": Num(2.0, "d"), "b": Num(2, "L"), "c": Num(1, ""), "d": Num(0.5, "f"), "e": True})
        self.assertEqual(snbt.loads(snbt.dumps(t), typed=True), t)

    def test_writes_a_quest_the_way_ftb_does(self):
        s, e = CHAPTER.index("\t\t{") + 2, CHAPTER.index("\n\t\t}") + 4
        self.assertEqual(snbt.dumps(snbt.loads(CHAPTER[s:e], typed=True), 2), CHAPTER[s:e])


class DraftTests(unittest.TestCase):
    def test_untouched_files_and_quests_stay_as_they_are(self):
        live = quest(CHAPTER, "0000000000000003")
        plain = draft.to_plain(live)
        plain["size"] = 2
        d = draft.empty()
        d["quests"]["0000000000000003"] = {"chapter": IDS["a"], "snbt": draft.quest_snbt(plain, live), "text": {}}
        files, lang = draft.apply({"a": CHAPTER, "b": OTHER}, IDS, LANG, d)
        self.assertEqual(set(files), {"a"})
        self.assertIsNone(lang)
        self.assertIn(CHAPTER[CHAPTER.index("\t\t{"):CHAPTER.index("\n\t\t}") + 4], files["a"])   # the first quest, byte for byte
        self.assertEqual(quest(files["a"], "0000000000000003")["size"], Num(2.0, "d"))       # keeps its d

    def test_new_moved_removed_and_text(self):
        d = draft.empty()
        taken = draft.taken_ids([CHAPTER, OTHER])
        nid = draft.new_id(taken)
        self.assertIn(nid[0], "01234567")
        new = {"id": nid, "tasks": [{"id": draft.new_id(taken), "type": "item", "count": 3,
                                     "item": {"count": 1, "id": "minecraft:stick"}}], "x": 0, "y": 2}
        d["quests"][nid] = {"chapter": IDS["b"], "snbt": draft.quest_snbt(new, None), "text": {"title": "Sticks"}}
        moved = quest(CHAPTER, "0000000000000003")
        d["quests"]["0000000000000003"] = {"chapter": IDS["b"], "snbt": snbt.dumps(moved, 2), "text": {}}
        d["removed"] = ["0000000000000001"]
        files, lang = draft.apply({"a": CHAPTER, "b": OTHER}, IDS, LANG, d)
        self.assertEqual(snbt.loads(files["a"])["quests"], [])
        b = {q["id"]: q for q in snbt.loads(files["b"], typed=True)["quests"]}
        self.assertEqual(set(b), {nid, "0000000000000003"})
        self.assertEqual(b[nid]["tasks"][0]["count"], Num(3, "L"))        # a task's count is a long
        self.assertEqual(b[nid]["y"], Num(2.0, "d"))
        self.assertEqual(snbt.loads(lang), {"chapter.0000000000000100.title": "A", f"quest.{nid}.title": "Sticks"})

    def test_a_quest_with_no_chapter_stays_out_of_the_files(self):
        d = draft.empty()
        d["quests"]["1000000000000001"] = {"chapter": "", "snbt": '{\n\t\t\tid: "1000000000000001"\n\t\t}', "text": {}}
        files, _ = draft.apply({"a": CHAPTER, "b": OTHER}, IDS, None, d)
        self.assertEqual(files, {})


class NewChapterTests(unittest.TestCase):
    """A chapter made in the draft: the file export writes for it, and quests going into it."""

    def test_empty_chapter_file_reads_back_and_takes_quests(self):
        ch = {"title": "Ore Works", "group": "41000000000000A1", "filename": "ore_works", "order_index": 3}
        text = draft.new_chapter_text("1A00000000000001", ch, inline_title=False)
        top = snbt.loads(text)
        self.assertEqual((top["id"], top["group"], top["order_index"], top["quests"]), ("1A00000000000001", "41000000000000A1", 3, []))
        self.assertNotIn("title", top)                  # with a lang file the title goes there
        d = {"quests": {"1B00000000000001": {"chapter": "1A00000000000001", "snbt": '{ id: "1B00000000000001" tasks: [ ] }', "text": {}}},
             "removed": [], "chapters": {}}
        files, _ = draft.apply({"ore_works": text}, {"ore_works": "1A00000000000001"}, None, d)
        self.assertEqual([q["id"] for q in snbt.loads(files["ore_works"])["quests"]], ["1B00000000000001"])

    def test_inline_title_without_lang(self):
        top = snbt.loads(draft.new_chapter_text("1A00000000000001", {"title": 'A "B"', "filename": "a_b"}, inline_title=True))
        self.assertEqual(top["title"], 'A "B"')

    def test_filename_from_title_is_unique(self):
        self.assertEqual(draft.filename_for("Ore Works!", set()), "ore_works")
        self.assertEqual(draft.filename_for("Ore Works", {"ore_works"}), "ore_works_2")
        self.assertEqual(draft.filename_for("???", set()), "chapter")


class NewGroupTests(unittest.TestCase):
    """Chapter groups made in the draft go last in chapter_groups.snbt; the lines before stay as they were."""

    LIVE = '{\n\tchapter_groups: [\n\t\t{ id: "41000000000000A1" }\n\t]\n}\n'

    def test_added_last_and_the_rest_kept(self):
        out = draft.with_groups(self.LIVE, {"1C00000000000001": {"title": "Ore"}}, inline_title=False)
        self.assertTrue(out.startswith('{\n\tchapter_groups: [\n\t\t{ id: "41000000000000A1" }\n'))
        self.assertEqual([g["id"] for g in snbt.loads(out)["chapter_groups"]], ["41000000000000A1", "1C00000000000001"])

    def test_empty_or_missing_file_with_inline_title(self):
        for live in ('{\n\tchapter_groups: [ ]\n}\n', None):
            gs = snbt.loads(draft.with_groups(live, {"1C00000000000001": {"title": "Ore"}}, inline_title=True))["chapter_groups"]
            self.assertEqual(gs, [{"id": "1C00000000000001", "title": "Ore"}])


class ChapterEditTests(unittest.TestCase):
    """Settings changed on a chapter from the game: written into its file, every other line kept."""

    LIVE = ('{\n\tfilename: "a"\n\tgroup: "41000000000000A1"\n\ticon: {\n\t\tid: "minecraft:clock"\n\t}\n'
            '\tid: "1A00000000000001"\n\torder_index: 0\n\tquests: [ ]\n}\n')

    def test_settings_go_into_the_file(self):
        d = {"quests": {}, "removed": [], "chapter_edits": {"1A00000000000001": {
            "title": "Ore", "icon": {"image": "p:textures/i.png"}, "group": "41000000000000A2", "order_index": 4}}}
        files, lang = draft.apply({"a": self.LIVE}, {"a": "1A00000000000001"}, None, d)
        top = snbt.loads(files["a"])
        self.assertEqual((top["title"], top["group"], top["order_index"]), ("Ore", "41000000000000A2", 4))
        self.assertEqual(top["icon"]["components"]["ftbquests:icon"], "p:textures/i.png")
        self.assertIn('\tfilename: "a"\n', files["a"])
        self.assertIsNone(lang)

    def test_title_goes_to_lang_when_there_is_one(self):
        d = {"quests": {}, "removed": [], "chapter_edits": {"1A00000000000001": {"title": "Ore"}}}
        files, lang = draft.apply({"a": self.LIVE}, {"a": "1A00000000000001"}, "{\n}\n", d)
        self.assertNotIn("a", files)
        self.assertIn('chapter.1A00000000000001.title: "Ore"', lang)

    def test_icon_removed(self):
        self.assertNotIn("icon", snbt.loads(draft.set_top(self.LIVE, "icon", None)))


class AutofocusTests(unittest.TestCase):
    A, B = "1B00000000000001", "1B00000000000002"
    LIVE = ('{\n\tautofocus_id: "' + A + '"\n\tid: "1A00000000000001"\n\tquests: [\n\t\t{\n\t\t\tid: "' + A
            + '"\n\t\t}\n\t\t{\n\t\t\tid: "' + B + '"\n\t\t}\n\t]\n}\n')

    def _after(self, gone):
        files, _ = draft.apply({"a": self.LIVE}, {"a": "1A00000000000001"}, None, {"quests": {}, "removed": [gone]})
        return snbt.loads(files["a"])

    def test_dropped_when_its_quest_leaves(self):
        self.assertNotIn("autofocus_id", self._after(self.A))

    def test_kept_when_another_quest_leaves(self):
        self.assertEqual(self._after(self.B)["autofocus_id"], self.A)


class WithoutGroupsTests(unittest.TestCase):
    def test_drops_only_the_named_groups(self):
        from quests.draft import without_groups
        t = '{\n\tchapter_groups: [\n\t\t{ id: "00000000000000A1" }\n\t\t{ id: "00000000000000A2" title: "X" }\n\t]\n}\n'
        self.assertEqual(without_groups(t, {"00000000000000A2"}), '{\n\tchapter_groups: [\n\t\t{ id: "00000000000000A1" }\n\t]\n}\n')
        self.assertEqual(without_groups(t, set()), t)
