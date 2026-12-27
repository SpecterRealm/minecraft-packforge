import unittest

from quests import snbt
from quests.draft import lay_out

CHAPTER = """{
\tautofocus_id: "B"
\tid: "C1"
\timages: [
\t\t{
\t\t\timage: "p:canvas.png"
\t\t\tx: 0.0d
\t\t\ty: 0.0d
\t\t}
\t\t{
\t\t\timage: "p:sigil_a.png"
\t\t\tx: 1.0d
\t\t\ty: 2.0d
\t\t}
\t]
\tquests: [
\t\t{
\t\t\tid: "A"
\t\t\tx: 1.0d
\t\t\ty: 1.0d
\t\t}
\t\t{
\t\t\tid: "B"
\t\t\tx: 5.0d
\t\t\ty: 5.0d
\t\t}
\t]
}
"""


class LayOutTests(unittest.TestCase):
    def test_moves_quests_and_badge_and_leaves_the_rest(self):
        new = lay_out(CHAPTER, {"positions": {"A": [-2.5, 3]}, "sigil": [-10.5, -7], "autofocus": None})
        c = snbt.loads(new)
        self.assertEqual([(q["x"], q["y"]) for q in c["quests"]], [(-2.5, 3), (5, 5)])      # B is not in the layout
        self.assertEqual([(i["x"], i["y"]) for i in c["images"]], [(0, 0), (-10.5, -7)])
        self.assertNotIn("autofocus_id", c)
        self.assertIn("x: -2.5d", new)

    def test_is_the_same_the_second_time(self):
        lay = {"positions": {"A": [0, 0], "B": [2, 0]}, "sigil": None, "autofocus": "A"}
        once = lay_out(CHAPTER, lay)
        self.assertEqual(lay_out(once, lay), once)
        self.assertEqual(snbt.loads(once)["autofocus_id"], "A")


if __name__ == "__main__":
    unittest.main()
