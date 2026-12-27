import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import modlist
from modlist import sources

PAGE = """<a href="/minecraft/mc-mods/base">Base</a><a href="https://www.curseforge.com/minecraft/mc-mods/new-one"><img></a>
<a href="https://www.curseforge.com/minecraft/mc-mods/new-one">New One</a>
<a href="https://www.curseforge.com/minecraft/mc-mods/new-one/files">Files</a>
<a href="https://www.curseforge.com/minecraft/mc-mods/known">Other name</a><a href="https://www.curseforge.com/members/me">me</a>"""
TOML = """[[mods]]
modId="${mod_id}"
displayName="Big Add-on"
[[dependencies.${mod_id}]]
    modId="create" # needed
    type="required"
    versionRange="[6,)"
[[dependencies."x"]]
modId='ae2'
type='optional'
[[dependencies.x]]
modId="old"
mandatory=false
[[dependencies.x]]
modId="minecraft"
type="required"
[[dependencies.x]]
modId="${other}"
type="required"
[[dependencies.x]]
modId="bad"
type="incompatible"
"""


class SourcesTest(unittest.TestCase):
    def test_label(self):
        for url, want in (("https://github.com/A/B.git", ("github", "https://github.com/A/B")),
                          ("https://github.com/A/B/issues", ("github", "https://github.com/A/B")),
                          ("https://www.curseforge.com/minecraft/mc-mods/x/files/12", ("curseforge", modlist.CF + "x")),
                          ("https://modrinth.com/mod/x/versions", ("modrinth", "https://modrinth.com/mod/x")),
                          ("https://example.org/mod", ("site", "https://example.org/mod")),
                          ("https://www.curseforge.com/members/x", None), ("https://github.com/A", None),
                          ("https://discord.gg/x", None), ("javascript:x", None), ("not a link", None)):
            self.assertEqual(sources.label(url), want, url)

    def test_paste_adds_only_new_mods_and_keeps_known_names(self):
        mods = {"known": {"slug": "known", "name": "Known"}}
        new = modlist.add_page(mods, PAGE, "base")
        self.assertEqual([(r["slug"], r["name"], r["builds_on"]) for r in new], [("new-one", "New One", ["base"])])
        self.assertEqual(mods["known"]["name"], "Known")
        self.assertNotIn("base", mods)
        self.assertEqual(modlist.add_page(mods, PAGE, "base"), [])

    def test_paste_reads_plain_links(self):
        self.assertEqual(set(sources.page_mods("see https://www.curseforge.com/minecraft/mc-mods/a-b, and\nhttps://modrinth.com/mod/c.")), {"a-b", "c"})

    def test_clipboard_html(self):
        self.assertEqual(sources.decode_clipboard("«data HTML" + "<a>é</a>".encode().hex().upper() + "»\n"), "<a>é</a>")
        self.assertEqual(sources.decode_clipboard("nothing"), "")

    def test_read_toml_from_source(self):
        got = sources.read_toml(TOML)
        self.assertEqual(got, {"name": "Big Add-on", "needs": {"create"}, "supports": {"ae2", "old"}, "clashes": {"bad"}})

    def test_github_reads_each_project_once_and_waits_between_pages(self):
        item = lambda n, fork=False: {"url": "https://api.github.com/" + n, "repository": {"full_name": n, "fork": fork, "description": None}}
        pages = [[item("o/a"), item("o/a"), item("o/f", True)], [item("o/b")]]
        calls, waits = [], []

        def call(args):
            calls.append(args)
            if "search/code" in args:
                return json.dumps({"total_count": 4, "items": pages[int(args[-1].split("=")[1]) - 1]})
            return TOML
        repos = {}
        self.assertEqual(sources.github(repos, "create", call, waits.append), 2)
        self.assertEqual((len(calls), waits), (4, [7]))
        self.assertEqual(repos["o/a"]["needs"], ["create"])
        self.assertEqual([r["id"] for r in modlist.works_with(repos, ["create", "ae2"])], ["o/a", "o/b"])
        self.assertEqual(sources.github(repos, "create", call, waits.append), 0)

    def test_github_refuses_odd_ids(self):
        with self.assertRaises(ValueError):
            sources.github({}, 'x" repo:private')


if __name__ == "__main__":
    unittest.main()
