"""The onerror handler _craftImg() puts on an item icon: a text node after the image must not make it throw (PF-75)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "static" / "index.html"

# Runs the real handler against stand-ins for the three things that can follow the image.
SCRIPT = """
const src = JSON.parse(process.argv[1]);
eval(src);
const handler = new Function(_craftImg('mod:item', 16).match(/onerror="([^"]*)"/)[1]);
const run = next => { const img = {style: {}, nextSibling: next}; handler.call(img); return [img.style.display, next]; };
console.log(JSON.stringify([
  run(null),
  run({nodeType: 3, textContent: 'Item name'}),
  run({nodeType: 1, style: {display: 'none'}}),
]));
"""


def function_source(page: str, name: str) -> str:
    found = re.search(r"^function %s\(.*?^}" % name, page, re.M | re.S)
    assert found, name
    return found.group(0)


@unittest.skipUnless(shutil.which("node"), "needs node")
class IconFallback(unittest.TestCase):
    def test_missing_texture_handler(self):
        page = PAGE.read_text(encoding="utf-8")
        src = function_source(page, "_texUrl") + "\n" + function_source(page, "_craftImg")
        done = subprocess.run(["node", "-e", SCRIPT, json.dumps(src)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        alone, before_text, before_element = json.loads(done.stdout)
        self.assertEqual(alone, ["none", None])
        self.assertEqual(before_text[0], "none")
        self.assertEqual(before_element, ["none", {"nodeType": 1, "style": {"display": ""}}])


if __name__ == "__main__":
    unittest.main()
