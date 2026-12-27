import unittest

from quests import loads
from quests.cleanup import CleanupError, apply_book, apply_files, plan


def chapter(cid, quests):
    body = "\n".join(
        "\t\t{\n" + (f'\t\t\tdependencies: {deps}\n' if deps else "") + f'\t\t\tid: "{qid}"\n'
        f'\t\t\ttasks: [{{ id: "T{qid}", item: "{item}", type: "item" }}]\n\t\t\tx: {x}d\n\t\t\ty: {y}d\n\t\t}}'
        for qid, item, x, y, deps in quests)
    return (f'{{\n\tfilename: "{cid.lower()}"\n\tid: "{cid}"\n\timages: [{{ x: 0.0d, y: 0.0d }}]\n'
            f'\torder_index: 0\n\tquests: [\n{body}\n\t]\n\ttitle: "{cid}"\n}}\n')


FILES = {
    "a": chapter("A", [("A1", "minecraft:log", 0, 0, None), ("A2", "minecraft:planks", 1, 1, '["A1"]')]),
    "b": chapter("B", [("B1", "minecraft:log", 0, 0, None), ("B2", "minecraft:stick", 0, 3, '["B1"]')]),
    "c": chapter("C", [("C1", "minecraft:stone", 0, 0, '["B2"]')]),
}
IDS = {"a": "A", "b": "B", "c": "C"}


def quests_of(text):
    return {q["id"]: q for q in loads(text)["quests"]}


class CleanupTests(unittest.TestCase):
    def test_merge_moves_every_quest_and_drops_the_chapter(self):
        out, removed = apply_files(FILES, IDS, {"merges": {"A": "B"}, "moves": {}})
        self.assertEqual((sorted(out), removed), (["b"], ["a"]))
        b = quests_of(out["b"])
        self.assertEqual(sorted(b), ["A1", "A2", "B1", "B2"])
        self.assertEqual(b["A2"]["dependencies"], ["A1"])                      # links follow the quest
        self.assertEqual((b["A1"]["y"], b["A2"]["y"]), (5.0, 6.0))              # below B, layout kept
        self.assertEqual(loads(out["b"])["images"], [{"x": 0.0, "y": 0.0}])     # the rest of B untouched

    def test_move_one_quest_keeps_its_links_both_ways(self):
        out, removed = apply_files(FILES, IDS, {"merges": {}, "moves": {"B2": "C"}})
        self.assertEqual((sorted(out), removed), (["b", "c"], []))
        self.assertEqual(sorted(quests_of(out["b"])), ["B1"])
        c = quests_of(out["c"])
        self.assertEqual((c["B2"]["dependencies"], c["C1"]["dependencies"]), (["B1"], ["B2"]))

    def test_a_quest_moved_into_a_merged_chapter_lands_where_it_went(self):
        dest, dropped = plan({"merges": {"A": "B"}, "moves": {"C1": "A"}}, {"A1": "A", "C1": "C", "B1": "B"})
        self.assertEqual((dest, dropped), ({"A1": "B", "C1": "B"}, {"A"}))

    def test_merging_round_in_a_circle_is_refused(self):
        with self.assertRaises(CleanupError):
            plan({"merges": {"A": "B", "B": "A"}, "moves": {}}, {})

    def test_text_untouched_by_the_edits_is_kept_byte_for_byte(self):
        out, _ = apply_files(FILES, IDS, {"merges": {}, "moves": {"B2": "C"}})
        self.assertTrue(out["b"].startswith(FILES["b"][:FILES["b"].index("quests:")]))
        self.assertTrue(out["b"].endswith('\ttitle: "B"\n}\n'))

    def test_the_book_and_the_files_agree(self):
        book = {cid: loads(t) for cid, t in zip(("A", "B", "C"), FILES.values())}
        edits = {"merges": {"A": "B"}, "moves": {"B2": "C"}}
        apply_book(book, edits)
        out, removed = apply_files(FILES, IDS, edits)
        for fn, cid in (("b", "B"), ("c", "C")):
            self.assertEqual(quests_of(out[fn]), {q["id"]: q for q in book[cid]["quests"]})
        self.assertNotIn("A", book)


if __name__ == "__main__":
    unittest.main()
