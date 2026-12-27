import unittest

from tierboard.agemap import build

AGES = [{"id": "hand", "name": "Hand"}, {"id": "stone", "name": "Stone"}, {"id": "iron", "name": "Iron"}]


def ch(cid, tasks=(), deps=(), filename=None, rule=None, min_req=None, quests=None):
    qs = quests or [{"id": cid + "_q", "dependencies": list(deps), "dependency_requirement": rule,
                     "min_required_dependencies": min_req, "tasks": list(tasks)}]
    return {"id": cid, "filename": filename or cid, "title": cid.title(), "quests": qs}


def q(cid):
    return cid + "_q"


ITEMS = {"log": 0, "pick": 1, "cobble": 1, "ingot": 2, "press": 2}


class AgeMapTests(unittest.TestCase):
    def by(self, m):
        return {c["id"]: c for c in m["chapters"]}

    def test_age_is_the_latest_item_or_needed_chapter(self):
        m = self.by(build(AGES, [], [
            ch("start", ["log"]),
            ch("tools", ["pick"], [q("start")]),
            ch("colony", ["log"], [q("tools")]),          # only hand-age items, but it needs a stone-age chapter
            ch("smelt", ["ingot", "cobble"], [q("tools")]),
        ], ITEMS))
        self.assertEqual([m[c]["age"] for c in ("start", "tools", "colony", "smelt")], [0, 1, 1, 2])
        self.assertEqual((m["colony"]["why"], m["smelt"]["why"], m["smelt"]["driver"]), ("needs", "items", "ingot"))

    def test_an_item_that_cant_be_made_is_reported(self):
        m = self.by(build(AGES, [], [ch("a", ["log", "quartz_pick"])], ITEMS))
        self.assertEqual(m["a"]["unreachable"], ["quartz_pick"])

    def test_opener_is_the_chapter_teaching_the_opener_item(self):
        m = self.by(build(AGES, [], [
            ch("start", ["log"]),
            ch("tools", ["pick"], [q("start")]),
            ch("garden", ["cobble"], [q("start")]),      # stone age by its items, but doesn't teach the pickaxe
        ], ITEMS, gates={"pick": 1}))
        self.assertTrue(m["tools"]["opener"])
        self.assertFalse(m["garden"]["opener"])
        self.assertTrue(m["start"]["opener"])           # where everyone starts

    def test_suggests_linking_off_the_chapter_that_opens_the_age(self):
        m = self.by(build(AGES, [], [
            ch("start", ["log"]),
            ch("tools", ["pick"], [q("start")]),
            ch("garden", ["cobble"], [q("start")]),      # asks for stone-age items, needs only a hand-age chapter
        ], ITEMS, gates={"pick": 1}, item_gate={"cobble": "pick", "pick": "pick"}))
        self.assertEqual(m["garden"]["suggest"], ["tools"])
        self.assertEqual(m["tools"]["suggest"], [])                   # it teaches the opener itself
        chained = self.by(build(AGES, [], [ch("start", ["log"]), ch("tools", ["pick"], [q("start")]),
                                           ch("x", ["log"], [q("tools")]), ch("y", ["cobble"], [q("x")])],
                                ITEMS, gates={"pick": 1}, item_gate={"cobble": "pick"}))
        self.assertEqual(chained["y"]["suggest"], [])                 # already needs it further back
        both = self.by(build(AGES, [], [ch("start", ["log"]), ch("tools", ["pick"], [q("start")]),
                                        ch("smithy", ["pick"], [q("start")])],
                             ITEMS, gates={"pick": 1}, item_gate={"pick": "pick"}))
        self.assertEqual(both["smithy"]["suggest"], [])               # another chapter teaches it too: still its own

    def test_rule_comes_from_the_quest_that_carries_the_lines(self):
        base = [ch("a", ["log"]), ch("b", ["log"]), ch("c", ["log"])]
        anyof = self.by(build(AGES, [], base + [ch("x", [], [q("a"), q("b")], rule="one_completed")], ITEMS))
        self.assertEqual(anyof["x"]["rule"], {"kind": "any", "of": 2})
        two = self.by(build(AGES, [], base + [ch("x", [], [q("a"), q("b"), q("c")], min_req=2)], ITEMS))
        self.assertEqual(two["x"]["rule"], {"kind": "min", "min": 2, "of": 3})
        split = self.by(build(AGES, [], base + [ch("x", quests=[
            {"id": "x1", "dependencies": [q("a")], "tasks": []},
            {"id": "x2", "dependencies": [q("b")], "tasks": []}])], ITEMS))
        self.assertEqual(split["x"]["rule"], {"kind": "split", "quests": 2})

    def test_a_loop_is_reported_and_does_not_break_placement(self):
        r = build(AGES, [], [ch("a", ["log"], [q("b")]), ch("b", ["pick"], [q("a")])], ITEMS)
        self.assertEqual(len(r["loops"]), 1)
        self.assertEqual(r["loops"], [{"from": "a", "to": "b"}])     # the line that closes the cycle
        ages = {c["id"]: c["age"] for c in r["chapters"]}
        self.assertEqual(ages, {"a": 1, "b": 1})                      # a still needs b; b ignores the looping line

    def test_paths_and_rows(self):
        lanes = [{"id": "mech", "chapters": ["mech_*"]}, {"id": "magic", "chapters": ["magic_*"]}]
        m = self.by(build(AGES, lanes, [
            ch("start", ["log"]),
            ch("tools", ["pick"], [q("start")]),
            ch("mech_1", ["cobble"], [q("tools")]),
            ch("magic_1", ["cobble"], [q("tools")]),
            ch("camp", ["cobble"], [q("tools")]),
        ], ITEMS, gates={"pick": 1}))
        self.assertEqual((m["mech_1"]["path"], m["camp"]["path"]), ("mech", "main"))
        # chapters running side by side share a row, below the age's opener
        self.assertEqual(m["mech_1"]["row"], m["magic_1"]["row"])
        self.assertEqual(m["camp"]["row"], m["mech_1"]["row"])
        self.assertEqual(m["mech_1"]["row"], m["tools"]["row"] + 1)

    def test_a_quest_asking_for_an_item_nobody_has_taught_yet_is_early(self):
        # the pickaxe opens stone; "camp" asks for cobble without needing the chapter that teaches the pickaxe
        gate = {"cobble": "pick", "pick": "pick"}
        m = self.by(build(AGES, [], [ch("start", ["log"]), ch("tools", ["pick"], [q("start")]),
                                     ch("camp", ["cobble"], [q("start")]), ch("mine", ["cobble"], [q("tools")])],
                          ITEMS, None, gate))
        self.assertEqual(m["camp"]["early"], [{"quest": "camp_q", "item": "cobble", "item_age": 1, "gate": "pick",
                                               "reach": 0, "teachers": ["tools"]}])
        self.assertEqual((m["mine"]["early"], m["tools"]["early"]), ([], []))   # taught on the way, or right here

    def test_one_chapter_per_path_per_row(self):
        m = self.by(build(AGES, [], [ch("start", ["log"]), ch("a", ["log"], [q("start")]), ch("b", ["log"], [q("start")])], ITEMS))
        self.assertEqual(len({m[c]["row"] for c in ("start", "a", "b")}), 3)


if __name__ == "__main__":
    unittest.main()


class MapRuleTests(unittest.TestCase):
    def by(self, m):
        return {c["id"]: c for c in m["chapters"]}

    def test_same_title_or_mostly_the_same_items_is_a_duplicate_chapter(self):
        m = self.by(build(AGES, [], [ch("a", ["log"], filename="l_welcome"), ch("b", ["log"], filename="m_welcome"),
                                     ch("c", ["pick", "cobble", "ingot"]), ch("d", ["pick", "cobble", "press"])],
                          ITEMS))
        same = self.by(build(AGES, [], [dict(ch("a", ["log"]), title="Welcome"), dict(ch("b", ["pick"]), title="welcome ")],
                             ITEMS))
        self.assertEqual((same["a"]["dupes"], same["b"]["dupes"]), (["b"], ["a"]))
        self.assertEqual((m["c"]["dupes"], m["a"]["dupes"]), (["d"], []))   # 2 of 4 items shared; one item is too few

    def test_a_quest_asking_for_the_same_items_in_another_chapter_repeats(self):
        m = self.by(build(AGES, [], [ch("a", ["log", "pick"]), ch("b", ["pick", "log"]), ch("c", ["log"])], ITEMS))
        self.assertEqual(m["a"]["repeats"], [{"quest": "a_q", "items": ["log", "pick"], "also": ["b"]}])
        self.assertEqual(m["c"]["repeats"], [])

    def test_every_age_counts_its_main_path_chapters(self):
        lanes = [{"id": "magic", "chapters": ["m*"]}]
        m = build(AGES, lanes, [ch("start", ["log"]), ch("mx", ["pick"], [q("start")], filename="mx")], ITEMS)
        self.assertEqual([a["main"] for a in m["ages"]], [1, 0, 0])

    def test_teach_before_you_assign(self):
        ways = {"planks": [[]], "chest": [[["table"]]], "ingot": [[["furnace", "blast"]], [["forge"]]]}
        quests = [
            {"id": "q1", "dependencies": [], "tasks": ["planks"], "rewards": []},
            {"id": "q2", "dependencies": ["q1"], "tasks": ["chest"], "rewards": []},            # no table shown
            {"id": "q3", "dependencies": ["q1"], "tasks": ["table"], "rewards": ["furnace"]},
            {"id": "q4", "dependencies": ["q3"], "tasks": ["chest", "ingot"], "rewards": []},   # table and furnace shown
            {"id": "q5", "dependencies": [], "tasks": ["ingot", "table"], "rewards": []},       # no furnace or forge
        ]
        m = self.by(build(AGES, [], [ch("a", quests=quests)], {"planks": 0, "chest": 0, "table": 0, "ingot": 0,
                                                                  "furnace": 0}, ways=ways))
        self.assertEqual(m["a"]["untaught"], [{"quest": "q2", "item": "chest", "stations": ["table"], "others": [0]},
                                              {"quest": "q5", "item": "ingot", "stations": ["forge"], "others": [0]}])
        # neither way is shown: the plainest one is named


class QuestViewTests(unittest.TestCase):
    """The quest page's checks: each judged by the quests before it on its quest lines."""
    def build(self):
        ways = {"chest": [[["table"]]], "ingot": [[["furnace"]]]}
        a = ch("a", quests=[
            {"id": "q1", "dependencies": [], "tasks": ["log"], "rewards": []},
            {"id": "q2", "dependencies": ["q1"], "tasks": ["chest"], "rewards": []},             # no table yet
            {"id": "q3", "dependencies": ["q1"], "tasks": ["table"], "rewards": ["furnace"]},
            {"id": "q4", "dependencies": ["q3"], "tasks": ["chest", "ingot"], "rewards": []},    # both shown by q3
            {"id": "q5", "dependencies": ["q1"], "tasks": ["cobble"], "rewards": []},            # pick not shown
            {"id": "q6", "dependencies": [], "tasks": ["quartz_pick"], "rewards": []},           # can't be traced
        ])
        b = ch("b", quests=[{"id": "b1", "dependencies": ["q4"], "tasks": ["chest", "ingot"], "rewards": []}])
        items = {"log": 0, "chest": 0, "table": 0, "ingot": 0, "furnace": 0, "cobble": 1, "pick": 1}
        return build(AGES, [], [a, b], items, None, {"cobble": "pick", "pick": "pick"}, ways)["quests"]

    def kinds(self, qv):
        return [(p["kind"], p.get("needs")) for p in qv["problems"]]

    def test_each_problem_kind(self):
        q = self.build()
        self.assertEqual(self.kinds(q["q2"]), [("untaught", "table")])
        self.assertEqual(self.kinds(q["q5"]), [("early", "pick")])
        self.assertEqual(self.kinds(q["q6"]), [("untraced", None)])
        self.assertEqual(self.kinds(q["b1"]), [("repeat", None)])
        self.assertEqual(q["b1"]["problems"][0]["quest"], "q4")

    def test_what_it_relies_on_and_who_shows_it(self):
        q = self.build()
        self.assertEqual(q["q4"]["relies"][0]["stations"], [{"item": "table", "others": 0, "shown_by": "q3"}])
        self.assertEqual(q["q4"]["relies"][1]["stations"], [{"item": "furnace", "others": 0, "shown_by": "q3"}])
        self.assertEqual((q["q4"]["needs"], q["q4"]["needed_by"], q["q4"]["before"]), (["q3"], ["b1"], 2))
        self.assertEqual(q["q5"]["age"], 1)

    def test_a_repeat_needs_every_task_the_same(self):
        a = ch("a", quests=[{"id": "a1", "dependencies": [], "tasks": ["log"], "rewards": [], "sig": ["log"]}])
        b = ch("b", quests=[{"id": "b1", "dependencies": [], "tasks": ["log"], "rewards": [], "sig": ["log", "~advancement:x"]},
                            {"id": "b2", "dependencies": [], "tasks": ["log"], "rewards": []}])
        q = build(AGES, [], [a, b], {"log": 0}, None, {}, {})["quests"]
        self.assertEqual([p["quest"] for p in q["a1"]["problems"] if p["kind"] == "repeat"], ["b2"])
        self.assertEqual([p for p in q["b1"]["problems"] if p["kind"] == "repeat"], [])

    def test_a_bigger_count_is_not_a_repeat(self):
        """PF-86: the server's sig carries each item's count; 8 then 16 of the same item is progress."""
        a = ch("a", quests=[{"id": "a1", "dependencies": [], "tasks": ["quartz"], "rewards": [], "sig": ["quartz#8"]}])
        b = ch("b", quests=[{"id": "b1", "dependencies": [], "tasks": ["quartz"], "rewards": [], "sig": ["quartz#16"]},
                            {"id": "b2", "dependencies": [], "tasks": ["quartz"], "rewards": [], "sig": ["quartz#8"]}])
        m = build(AGES, [], [a, b], {"quartz": 0}, None, {}, {})
        self.assertEqual([p["quest"] for p in m["quests"]["a1"]["problems"] if p["kind"] == "repeat"], ["b2"])
        self.assertEqual([p for p in m["quests"]["b1"]["problems"] if p["kind"] == "repeat"], [])
        self.assertEqual({c["id"]: c["repeats"] for c in m["chapters"]}["a"],
                         [{"quest": "a1", "items": ["quartz"], "also": ["b"]}])

    def test_a_pack_with_no_ages_still_places_every_chapter(self):
        a = ch("a", quests=[{"id": "a1", "dependencies": [], "tasks": ["log"], "rewards": []}])
        m = build([], [], [a], {"log": 0}, None, {}, {})
        self.assertEqual([c["row"] for c in m["chapters"]], [0])
        self.assertEqual(len(m["ages"]), 1)

