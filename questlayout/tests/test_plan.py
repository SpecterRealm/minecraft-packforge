import os
import subprocess
import sys
import unittest
from pathlib import Path

from questlayout import auto_layout, auto_pick, offered, plan_chapter, rank, sigil_centre
from questlayout.compact import branch, compact
from questlayout.lint import extent, find_backwards, find_overlaps, find_too_close
from questlayout.patterns import layout
from questlayout.plan import graph_of, pick_focus


ROOT = Path(__file__).resolve().parents[2]


def chapter(deps, size=1.0):
    """deps: {quest id: [dependency ids]} in file order; every quest starts stacked at 0, 0."""
    return {"autofocus_id": None, "quests": [
        {"id": i, "x": 0.0, "y": 0.0, "size": size, "dependencies": d} for i, d in deps.items()]}


CHAIN = chapter({"a": [], "b": ["a"], "c": ["b"], "d": ["c"], "e": ["d"]})
HUB = chapter({"hub": [], **{f"k{i}": ["hub"] for i in range(8)}})


def tangled(n):
    """Two chains with a join every third quest: the shape the fixed templates draw with crossed lines."""
    deps = {"s": [], "a0": ["s"], "b0": ["s"]}
    for i in range(1, n):
        deps[f"a{i}"] = [f"a{i - 1}"]
        deps[f"b{i}"] = [f"b{i - 1}"] + ([f"a{i}"] if i % 3 == 0 else [])
    return chapter(deps)


class FlowTests(unittest.TestCase):
    def test_auto_is_clean_and_on_one_screen(self):
        for ch in (CHAIN, HUB, tangled(9), chapter({str(i): ([str(i - 1)] if i else []) for i in range(30)})):
            r = auto_layout(ch)
            self.assertFalse(r["split"], r["score"])
            self.assertTrue(r["score"]["fits"])
            self.assertTrue(all(v % 0.5 == 0 for p in r["positions"].values() for v in p))
            self.assertIsNone(r["autofocus"])          # drawn round 0, 0, where the game opens by itself

    def test_the_same_chapter_always_gets_the_same_drawing(self):
        code = "from questlayout.tests.test_plan import *; print(auto_layout(tangled(9)))"
        runs = {subprocess.run([sys.executable, "-c", code], env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(ROOT)},
                               capture_output=True, text=True, check=True).stdout for seed in ("1", "2", "3")}
        self.assertEqual(len(runs), 1)

    def test_most_lines_run_to_the_right(self):
        ch = tangled(6)
        g = graph_of(ch)
        pos = {i: tuple(p) for i, p in auto_layout(ch)["positions"].items()}
        self.assertLess(len(find_backwards(g, pos, "ltr")), len(g.edges()) / 3)

    def test_quests_without_lines_share_a_row_under_the_rest(self):
        ch = chapter({"a": [], "b": ["a"], "x": [], "y": [], "z": []})
        pos = auto_layout(ch)["positions"]
        self.assertEqual(len({pos[i][1] for i in "xyz"}), 1)
        self.assertGreater(pos["x"][1], max(pos["a"][1], pos["b"][1]))

    def test_nothing_sits_under_the_badge(self):
        r = auto_layout(tangled(12))
        sx, sy = r["sigil"]
        for x, y in r["positions"].values():
            self.assertFalse(abs(x - sx) < 1.75 and abs(y - sy) < 1.75)

    def test_a_chapter_no_drawing_can_untangle_is_marked_for_splitting(self):
        mesh = chapter({f"a{i}": [] for i in range(4)} | {f"b{i}": [f"a{k}" for k in range(4)] for i in range(4)})
        self.assertTrue(auto_layout(mesh)["split"])


class PlanTests(unittest.TestCase):
    def test_every_template_is_laid_out_without_overlaps(self):
        for ch in (CHAIN, HUB):
            plan = plan_chapter(ch)
            self.assertEqual({t["pattern"] for t in plan["templates"]}, {"flow", "ltr", "centre", "cluster", "rings"})
            for t in plan["templates"]:
                self.assertEqual(set(t["positions"]), {q["id"] for q in ch["quests"]})
                self.assertEqual(t["score"]["defects"], 0, t["pattern"])

    def test_chain_suggests_left_to_right_and_hub_suggests_centre(self):
        self.assertEqual(plan_chapter(CHAIN)["suggested"], "ltr")
        self.assertEqual(plan_chapter(HUB)["suggested"], "centre")

    def test_auto_prefers_a_template_that_fits(self):
        plan = plan_chapter(HUB, 28, 18)
        self.assertTrue(auto_pick(plan)["score"]["fits"])

    def test_screen_size_changes_fit_not_positions(self):
        big, small = plan_chapter(CHAIN, 28, 18), plan_chapter(CHAIN, 3, 3)
        self.assertTrue(all(t["score"]["fits"] for t in big["templates"]))
        self.assertFalse(any(t["score"]["fits"] for t in small["templates"]))
        pos = lambda p: {t["pattern"]: t["positions"] for t in p["templates"]}
        self.assertEqual(pos(big), pos(small))

    def test_auto_does_nothing_when_no_template_beats_the_current_layout(self):
        plan = plan_chapter(CHAIN, 28, 18)
        plan["current"] = dict(plan["templates"][0]["score"])      # the chapter is already as good as the best template
        self.assertIsNone(auto_pick(plan))

    def test_rank_puts_a_layout_that_fits_before_one_that_runs_far_off_screen(self):
        fits = {"fits": True, "overflow": 0, "defects": 1, "crossings": 9, "long_lines": 3, "longest_line": 20}
        huge = {"fits": False, "overflow": 80, "defects": 0, "crossings": 0, "long_lines": 0, "longest_line": 5}
        near = {"fits": False, "overflow": 4, "defects": 3, "crossings": 3, "long_lines": 0, "longest_line": 5}
        self.assertLess(rank(fits), rank(near))
        self.assertLess(rank(near), rank(huge))

    def test_sigil_sits_in_the_top_left_corner_of_the_screen_frame(self):
        g = graph_of(CHAIN)
        left = {i: (float(n * 2), 0.0) for n, i in enumerate("abcde")}
        moved = {i: (x + 10, y + 4) for i, (x, y) in left.items()}
        sx, sy = sigil_centre(g, left)
        mx, my = sigil_centre(g, moved)
        self.assertEqual((mx - sx, my - sy), (10.0, 4.0))          # follows the chapter, so it keeps its place on screen

    def test_focus_moves_to_the_middle_when_the_autofocus_quest_would_cut_the_chapter_off(self):
        g = graph_of(chapter({str(i): ([str(i - 1)] if i else []) for i in range(9)}))   # a row of 9 quests, 20 wide
        pos = {str(i): (i * 2.5, 0.0) for i in range(9)}
        g.autofocus = "0"                                  # the game would open on the left end: the right half is off screen
        self.assertEqual(pick_focus(g, pos, 28, 18), ("4", True))
        g.autofocus = "3"                                  # an autofocus quest that already shows everything is kept
        self.assertEqual(pick_focus(g, pos, 28, 18), ("3", True))
        self.assertFalse(pick_focus(g, pos, 14, 18)[1])    # too wide for any focus

    def test_branch_is_a_quest_and_what_can_only_be_reached_through_it(self):
        g = graph_of(chapter({"a": [], "b": ["a"], "c": ["b"], "d": ["b"], "e": ["c", "x"], "x": []}))
        self.assertEqual(branch(g, "b"), {"b", "c", "d"})           # e also needs x, so it stays out

    def test_compaction_never_makes_a_layout_worse(self):
        for ch in (CHAIN, HUB, chapter({"r": [], "a": ["r"], "b": ["r"], **{f"a{i}": ["a"] for i in range(5)}, **{f"b{i}": ["b"] for i in range(5)}})):
            g = graph_of(ch)
            for pattern in ("ltr", "centre", "cluster"):
                pos = layout(g, pattern)
                tight = compact(g, pos, pattern)
                self.assertEqual(set(tight), set(pos))
                self.assertEqual(find_overlaps(g, tight) + find_too_close(g, tight), [])
                w0, h0 = extent(g, pos)
                w1, h1 = extent(g, tight)
                self.assertLessEqual(w1 + h1, w0 + h0 + 1e-9)
                self.assertTrue(all(abs(x * 2 - round(x * 2)) < 1e-9 and abs(y * 2 - round(y * 2)) < 1e-9 for x, y in tight.values()))

    def test_shapes_are_clean_and_only_offered_when_the_chapter_suits_them(self):
        long = {"quests": [{"id": f"q{n}", "x": 0, "y": 0, "dependencies": [f"q{n - 1}"] if n else []} for n in range(16)]
                + [{"id": f"s{n}", "x": 0, "y": 0, "dependencies": [f"q{n * 3}"]} for n in range(5)]}
        self.assertEqual(offered(graph_of(CHAIN))[:2], ["flow", "ltr"])
        shapes = offered(graph_of(long))[2:]
        self.assertEqual(set(shapes), {"ring", "gear", "spiral", "spiral_in", "snake", "wave"})
        for s in ("ring", "gear", "spiral", "spiral_in", "snake"):
            r = auto_layout(long, shape=s)
            self.assertEqual((r["pattern"], r["split"]), (s, False), s)

    def test_a_shape_the_chapter_does_not_suit_falls_back_to_auto(self):
        self.assertEqual(auto_layout(tangled(4), shape="snake")["pattern"], "flow")

    def test_empty_chapter(self):
        plan = plan_chapter({"quests": []})
        self.assertEqual((plan["count"], plan["templates"], auto_pick(plan)), (0, [], None))


if __name__ == "__main__":
    unittest.main()
