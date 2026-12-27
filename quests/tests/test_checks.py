import unittest

from quests.checks import check

PACK = {"minecraft:stick", "minecraft:oak_log"}


def run(q, chapter="c1", known=("q0", "q1")):
    return [p["kind"] for p in check(q, in_pack=PACK.__contains__, filter_readable=lambda e: "durability" not in (e or ""),
                                     known=set(known), chapter=chapter)]


def item(i):
    return {"type": "item", "item": {"count": 1, "id": i}}


def flt(expr):
    return {"type": "item", "item": {"count": 1, "id": "ftbfiltersystem:smart_filter",
                                     "components": {"ftbfiltersystem:filter": expr}}}


class CheckTests(unittest.TestCase):
    def test_a_clean_quest(self):
        self.assertEqual(run({"id": "q1", "tasks": [item("minecraft:stick")], "dependencies": ["q0"]}), [])

    def test_each_problem(self):
        self.assertEqual(run({"id": "q1", "tasks": []}), ["no_tasks"])
        self.assertEqual(run({"id": "q1", "tasks": [item("")]}), ["empty_task"])
        self.assertEqual(run({"id": "q1", "tasks": [{"type": "advancement", "advancement": ""}]}), ["empty_task"])
        self.assertEqual(run({"id": "q1", "tasks": [item("nope:thing")]}), ["not_in_pack"])
        self.assertEqual(run({"id": "q1", "tasks": [flt("durability(>1)")]}), ["unreadable_filter"])
        self.assertEqual(run({"id": "q1", "tasks": [flt("mod(create)")]}), [])
        self.assertEqual(run({"id": "q1", "tasks": [{"type": "biome", "biome": "minecraft:plains"}]}), ["not_checked"])
        self.assertEqual(run({"id": "q1", "tasks": [item("minecraft:stick")], "dependencies": ["q1", "gone"]}),
                         ["needs_itself", "needs_missing"])
        self.assertEqual(run({"id": "q1", "tasks": [item("minecraft:stick")]}, chapter=""), ["no_chapter"])
        self.assertEqual(run({"id": "q1", "tasks": [item("minecraft:stick")],
                              "rewards": [{"type": "item", "item": {"count": 1, "id": "nope:x"}}]}), ["not_in_pack"])
