import unittest

from questlayout import auto_pick, plan_chapter


def chapter(deps, size=1.0):
    """deps: {quest id: [dependency ids]} in file order; every quest starts stacked at 0, 0."""
    return {"autofocus_id": None, "quests": [
        {"id": i, "x": 0.0, "y": 0.0, "size": size, "dependencies": d} for i, d in deps.items()]}


CHAIN = chapter({"a": [], "b": ["a"], "c": ["b"], "d": ["c"], "e": ["d"]})
HUB = chapter({"hub": [], **{f"k{i}": ["hub"] for i in range(8)}})


class PlanTests(unittest.TestCase):
    def test_every_template_is_laid_out_without_overlaps(self):
        for ch in (CHAIN, HUB):
            plan = plan_chapter(ch)
            self.assertEqual({t["pattern"] for t in plan["templates"]}, {"ltr", "centre", "cluster", "rings"})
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

    def test_empty_chapter(self):
        plan = plan_chapter({"quests": []})
        self.assertEqual((plan["count"], plan["templates"], auto_pick(plan)), (0, [], None))


if __name__ == "__main__":
    unittest.main()
