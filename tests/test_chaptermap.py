"""The chapters map's layout (static/chaptermap.js), run under node: which links are left out, and a clean drawing."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "static" / "chaptermap.js"
RUN = """
const {cmGraph, cmLayout} = require(process.argv[1]), {map, o} = JSON.parse(require('fs').readFileSync(0));
const g = cmGraph(map);
process.stdout.write(JSON.stringify({links: g.links, loose: g.loose.map(c => c.id), few: g.drawn(false), layout: cmLayout(map, o)}));
"""


def book(groups: dict, links: str) -> dict:
    """{"Start": "a b"} and "a>b b>c" as the server's chapter map."""
    chapters = [{"id": c, "title": f"Chapter {c}", "group": g, "group_id": g, "quests": 3} for g, cs in groups.items() for c in cs.split()]
    return {"chapters": chapters, "links": [dict(zip(("from", "to"), k.split(">")), lines=[]) for k in links.split()],
            "groups": [{"id": g, "title": g, "chapters": len(cs.split())} for g, cs in groups.items()]}


# n, p and l need each other in a ring, and n and l also straight both ways; z opens part of an earlier group
BOOK = book({"Start": "a b c", "Middle": "n p l m", "Empty": "", "End": "x y z", "Alone": "q"},
            "a>b b>c a>c b>n n>p p>l l>n n>l c>m m>x l>x n>x p>x a>x x>y a>y z>m c>z")


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ChapterMap(unittest.TestCase):
    def run_js(self, m: dict, **o) -> dict:
        r = subprocess.run(["node", "-e", RUN, str(SCRIPT)], input=json.dumps({"map": m, "o": o}), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_left_out_links_are_covered_by_drawn_ones(self):
        r = self.run_js(BOOK, width=900)
        self.assertEqual([(k["from"], k["to"]) for k in r["links"] if k["back"]], [("l", "n")])
        drawn = {(k["from"], k["to"]) for k in r["few"]}
        self.assertIn(("n", "l"), drawn)                       # the two-way pair always shows, as one line
        self.assertNotIn(("l", "n"), drawn)

        def reaches(a, z):
            return any(p == a and (q == z or reaches(q, z)) for p, q in drawn)
        for k in r["links"]:
            if not k["back"]:
                self.assertTrue(reaches(k["from"], k["to"]), k)
        self.assertNotIn(("a", "c"), drawn)
        self.assertEqual(r["loose"], ["q"])

    def test_same_picture_every_time_inside_the_width(self):
        one, two = self.run_js(BOOK, width=900, all=True), self.run_js(BOOK, width=900, all=True)
        self.assertEqual(one, two)
        lay = one["layout"]
        self.assertEqual(lay["W"], 900)
        self.assertEqual([b["id"] for b in lay["bands"]], ["Start", "Middle", "End"])
        for b in lay["boxes"]:
            self.assertTrue(0 <= b["x"] and b["x"] + b["w"] <= 900, b)

    def test_no_line_runs_under_a_chapter(self):
        for width in (560, 900):
            lay = self.run_js(BOOK, width=width, all=True)["layout"]
            self.assertEqual(len(lay["lines"]), len(BOOK["links"]) - 1)
            for k in lay["lines"]:
                for (x0, y0), (x1, y1) in zip(k["pts"], k["pts"][1:]):
                    self.assertTrue(x0 == x1 or y0 == y1)
                    for b in lay["boxes"]:
                        self.assertFalse(max(x0, x1) > b["x"] and min(x0, x1) < b["x"] + b["w"] and max(y0, y1) > b["y"] and min(y0, y1) < b["y"] + b["h"],
                                         (k["from"], k["to"], b["id"]))

    def test_nothing_linked_and_no_book(self):
        self.assertEqual(self.run_js(book({"Start": "a b"}, ""), width=900)["layout"]["boxes"], [])
        self.assertEqual(self.run_js({"chapters": [], "links": []}, width=900)["layout"]["lines"], [])


if __name__ == "__main__":
    unittest.main()
