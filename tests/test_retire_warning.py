"""Retire on the item page warns about what it strands."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "static" / "index.html"

# Runs the page's own retireRecipe() and warning against a stubbed server and item page.
SCRIPT = """
eval(process.argv[1]);
const esc = s => String(s), _ic = () => '', _craftImg = () => '';
let _thRec, reply, shown;
const alert = m => { throw new Error(m); };
const document = {getElementById: () => ({dataset: {}})};
const _post = async () => reply;
const thRecipes = (id, warn) => { shown = _thRecWarnHtml(warn); };
const run = async (edited, count) => {
  _thRec = {id: 'm:item', cache: {'m:r': {_view: {edited}}}};
  reply = {impact: {lost_count: count, lost: [{item: 'm:ingot', name: 'Ingot'}].slice(0, count)}};
  await retireRecipe('m:r');
  return shown;
};
(async () => console.log(JSON.stringify([await run(null, 1), await run(null, 3), await run('add', 1), await run(null, 0)])))();
"""


def function_source(page: str, name: str) -> str:
    found = re.search(r"^(?:async )?function %s\(.*?\}$" % name, page, re.M | re.S)
    assert found, name
    return found.group(0)


@unittest.skipUnless(shutil.which("node"), "needs node")
class RetireWarning(unittest.TestCase):
    def test_item_page_warns_with_the_count(self):
        page = PAGE.read_text(encoding="utf-8")
        src = "\n".join(function_source(page, n) for n in ("_afterEdit", "retireRecipe", "_thRecWarnHtml"))
        done = subprocess.run(["node", "-e", SCRIPT, src], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        one, three, mine, none = json.loads(done.stdout)
        self.assertIn("1 item can no longer be made", one)
        self.assertIn("Ingot", one)
        self.assertIn("restoreRecipe('m:r')", one)
        self.assertIn("3 items can no longer be made", three)
        self.assertIn("and 2 more", three)
        self.assertNotIn("restoreRecipe", mine)          # a recipe of yours cannot be restored
        self.assertEqual(none, "")


if __name__ == "__main__":
    unittest.main()
