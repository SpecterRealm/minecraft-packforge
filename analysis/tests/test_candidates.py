"""Tests for the candidates command."""
from __future__ import annotations

import http.client
import io
import json
import subprocess
import sys
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from candidates import (  # noqa: E402
    build_report, curseforge_check, flagged_lanes, http_fetch, installed_keys, is_candidate_row, lane_for, modrinth_check,
    norm, pack_versions, parse_database,
)
from lanes import Assignment, coverage  # noqa: E402
from tiers import Milestones  # noqa: E402

FX = Path(__file__).parent / "fixtures"
CX = FX / "candidates"
LANES = FX / "lanes"


def load_rows():
    return parse_database((CX / "database.md").read_text(encoding="utf-8"))


def lane_map():
    return json.loads((CX / "lane_map.json").read_text(encoding="utf-8"))["rules"]


def grid_flags():
    ms = Milestones.load(LANES / "milestones.json")
    asg = Assignment.load(LANES / "assignment.json")
    return flagged_lanes(coverage(ms, asg, 3, None), "u")


class TestParse(unittest.TestCase):
    def test_every_table_row_is_read_with_its_section_and_marks(self):
        rows = {r["name"]: r for r in load_rows()}
        self.assertEqual(set(rows), {"Alpha Press", "Beta Boiler", "Gamma Gear", "Delta Rune", "Epsilon Orb", "Zeta Zoom", "Eta Engine", "Theta Track", "Iota Item"})
        self.assertEqual(rows["Beta Boiler"]["slug"], "beta-boiler")
        self.assertEqual(rows["Beta Boiler"]["packs"], {"P1": "🔄", "P2": "—", "P3": "—"})
        self.assertEqual(rows["Theta Track"]["section"], "Extras")
        self.assertEqual(rows["Theta Track"]["parent_section"], "⚙️ Core Tech")
        self.assertTrue(rows["Iota Item"]["pending"])
        self.assertEqual(rows["Iota Item"]["category"], "Create ecosystem")

    def test_candidate_rule(self):
        rows = {r["name"]: r for r in load_rows()}
        yes = {n for n, r in rows.items() if is_candidate_row(r)}
        # planned or optional in some pack; confirmed-only, rejected and verdict-rejected rows are not candidates
        self.assertEqual(yes, {"Beta Boiler", "Gamma Gear", "Delta Rune", "Zeta Zoom", "Theta Track", "Iota Item"})


class TestInstalled(unittest.TestCase):
    def test_pack_mods_match_by_name_and_stem(self):
        keys = installed_keys(CX / "mods")
        self.assertIn(norm("Alpha Press"), keys)
        self.assertIn("alphapress", keys)


class TestRanking(unittest.TestCase):
    def setUp(self):
        self.flags = grid_flags()
        self.report = build_report(load_rows(), installed_keys(CX / "mods"), lane_map(), self.flags)

    def test_installed_and_rejected_mods_are_left_out(self):
        names = [c["name"] for c in self.report]
        self.assertNotIn("Alpha Press", names)
        self.assertNotIn("Epsilon Orb", names)
        self.assertNotIn("Eta Engine", names)

    def test_candidates_for_an_empty_or_thin_cell_come_first(self):
        # fixture grid: lanes x and y have flagged cells, lane c is a shared lane; QoL has no lane
        names = [c["name"] for c in self.report]
        self.assertEqual(names[-1], "Zeta Zoom")
        self.assertIsNone(self.report[-1]["lane"])
        self.assertEqual(self.report[-1]["score"], 0)
        self.assertTrue(all(c["score"] > 0 for c in self.report[:-1]))
        self.assertEqual([c["score"] for c in self.report], sorted((c["score"] for c in self.report), reverse=True))

    def test_each_candidate_names_the_lane_and_the_cells_it_would_fill(self):
        by = {c["name"]: c for c in self.report}
        self.assertEqual(by["Beta Boiler"]["lane"], "x")
        self.assertEqual(by["Theta Track"]["lane"], "x")  # parent section rule applies to a ### table
        self.assertEqual(by["Iota Item"]["lane"], "x")  # a pending row takes its lane from its category
        self.assertEqual(by["Delta Rune"]["lane"], "y")
        self.assertTrue(by["Beta Boiler"]["fills"])
        self.assertTrue(all("EMPTY" in f or "THIN" in f for f in by["Beta Boiler"]["fills"]))

    def test_curseforge_is_not_checked_without_availability(self):
        self.assertTrue(all(c["curseforge"] == {"status": "not checked"} for c in self.report))

    def test_a_candidate_for_an_empty_cell_outranks_one_for_a_thin_cell(self):
        flags = {"p": [{"tier": 1, "tier_name": "t", "status": "thin", "lane": "p"}],
                 "q": [{"tier": 2, "tier_name": "u", "status": "empty", "lane": "q"}]}
        rows = [
            {"name": "ForP", "slug": None, "section": "S P", "parent_section": "", "packs": {"P1": "🔄"}, "verdict": "", "pending": False, "category": "", "target": "", "note": ""},
            {"name": "ForQ", "slug": None, "section": "S Q", "parent_section": "", "packs": {"P1": "🔄"}, "verdict": "", "pending": False, "category": "", "target": "", "note": ""},
        ]
        rep = build_report(rows, set(), [{"match": "S P", "lane": "p"}, {"match": "S Q", "lane": "q"}], flags)
        self.assertEqual([c["name"] for c in rep], ["ForQ", "ForP"])
        self.assertEqual([c["score"] for c in rep], [2, 1])

    def test_lane_for_first_rule_wins(self):
        row = {"section": "Magic Create", "parent_section": "", "category": ""}
        self.assertEqual(lane_for(row, lane_map()), "y")


class FakeModrinth:
    """Stands in for the Modrinth API: slug -> versions for 1.21.1 NeoForge."""

    def __init__(self, projects, versions, hits=None):
        self.projects, self.versions, self.hits, self.calls = projects, versions, hits or [], []

    def __call__(self, url):
        self.calls.append(url)
        if "/search?" in url:
            return {"hits": self.hits}
        if "/version?" in url:
            slug = url.split("/project/")[1].split("/")[0]
            assert "1.21.1" in url and "neoforge" in url
            return self.versions.get(slug, [])
        slug = url.rsplit("/", 1)[1]
        return self.projects.get(slug)


class TestAvailability(unittest.TestCase):
    def cand(self, name="Beta Boiler", slug="beta-boiler"):
        return {"name": name, "slug": slug}

    def test_a_build_is_reported_with_its_version(self):
        f = FakeModrinth({"beta-boiler": {"slug": "beta-boiler"}}, {"beta-boiler": [
            {"version_number": "1.0", "date_published": "2026-01-01"}, {"version_number": "1.1", "date_published": "2026-03-01"}]})
        r = modrinth_check(self.cand(), f)
        self.assertEqual((r["status"], r["detail"]), ("available", "1.1"))

    def test_a_project_without_a_build_says_so(self):
        f = FakeModrinth({"beta-boiler": {"slug": "beta-boiler"}}, {})
        self.assertEqual(modrinth_check(self.cand(), f)["status"], "no-build")

    def test_an_unknown_slug_falls_back_to_a_name_search(self):
        hits = [{"title": "Beta Boiler", "slug": "beta-boiler-neo"}]
        f = FakeModrinth({}, {"beta-boiler-neo": [{"version_number": "2", "date_published": "2026-01-01"}]}, hits)
        r = modrinth_check(self.cand(), f)
        self.assertEqual((r["status"], r["project"]), ("available", "beta-boiler-neo"))

    def test_no_project_is_not_a_guess(self):
        f = FakeModrinth({}, {}, [{"title": "Something Else", "slug": "other"}])
        self.assertEqual(modrinth_check(self.cand(), f)["status"], "no-project")


class FakePackwiz:
    """Stands in for `packwiz -y curseforge add <slug>`: slug -> (exit code, output, file-id or None)."""

    def __init__(self, results):
        self.results, self.calls = results, []

    def __call__(self, cmd, cwd):
        self.calls.append((cmd, (Path(cwd) / "pack.toml").read_text(encoding="utf-8")))
        code, out, file_id = self.results.get(cmd[-1], (1, "No projects found!", None))
        if file_id is not None:
            m = out.rsplit("(", 1)[1].rstrip(")")
            (Path(cwd) / "mods").mkdir(exist_ok=True)
            (Path(cwd) / "mods" / f"{cmd[-1]}.pw.toml").write_text(
                f'name = "x"\nfilename = "{m}"\n\n[update.curseforge]\nfile-id = {file_id}\nproject-id = 1\n', encoding="utf-8")
        return subprocess.CompletedProcess(cmd, code, out, "")


PV = {"versions": {"minecraft": "1.21.1", "neoforge": "21.1.268"}, "acceptable": ["1.21"]}
ADDED = 'Project "Beta Boiler" successfully added! (beta-boiler-1.21.1-neoforge-2.0.jar)'
NO_BUILD = ("Failed to get file for project: mod not available for the configured Minecraft version(s) "
            "(use the 'packwiz settings acceptable-versions' command to accept more) or loader")


class TestCurseForge(unittest.TestCase):
    def cand(self, slug="beta-boiler"):
        return {"name": "Beta Boiler", "slug": slug}

    def test_a_file_is_reported_with_its_name_and_file_id(self):
        pw = FakePackwiz({"beta-boiler": (0, 'Dependency "Lib" successfully added! (lib.jar)\n' + ADDED, 123)})
        r = curseforge_check(self.cand(), PV, pw)
        self.assertEqual((r["status"], r["detail"], r["file_id"]), ("available", "beta-boiler-1.21.1-neoforge-2.0.jar", 123))
        cmd, pack_toml = pw.calls[0]
        self.assertEqual(cmd, ["packwiz", "-y", "curseforge", "add", "beta-boiler"])
        self.assertIn('minecraft = "1.21.1"', pack_toml)
        self.assertIn('neoforge = "21.1.268"', pack_toml)
        self.assertIn('acceptable-game-versions = ["1.21"]', pack_toml)

    def test_a_project_without_a_file_for_the_version_says_so(self):
        pw = FakePackwiz({"beta-boiler": (1, "Looking up CurseForge slug...\n" + NO_BUILD, None)})
        self.assertEqual(curseforge_check(self.cand(), PV, pw)["status"], "no-build")

    def test_an_unknown_slug_is_no_project(self):
        self.assertEqual(curseforge_check(self.cand(), PV, FakePackwiz({}))["status"], "no-project")

    def test_a_row_without_a_slug_is_not_looked_up(self):
        pw = FakePackwiz({})
        self.assertEqual(curseforge_check(self.cand(None), PV, pw)["status"], "not checked")
        self.assertEqual(pw.calls, [])

    def test_any_other_failure_is_an_error_with_the_last_line(self):
        pw = FakePackwiz({"beta-boiler": (1, "Looking up CurseForge slug...\nFailed to request: 500", None)})
        self.assertEqual(curseforge_check(self.cand(), PV, pw), {"status": "error", "detail": "Failed to request: 500"})

    def test_pack_versions_reads_the_pack_toml(self):
        self.assertEqual(pack_versions(CX / "pack.toml"), PV)


class TestHttpFetch(unittest.TestCase):
    def test_a_404_is_none(self):
        err = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            self.assertIsNone(http_fetch("https://example.invalid/x"))

    def test_other_http_errors_raise(self):
        err = urllib.error.HTTPError("u", 500, "Server Error", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(urllib.error.HTTPError):
                http_fetch("https://example.invalid/x")


def _load_package():
    """Register tools/cp-analysis as tools.cp_analysis (what conftest.py does for pytest)."""
    import importlib.util
    import types

    if "tools.cp_analysis" in sys.modules:
        return
    pkg = Path(__file__).resolve().parent.parent
    if "tools" not in sys.modules:
        t = types.ModuleType("tools")
        t.__path__ = [str(pkg.parent)]
        sys.modules["tools"] = t
    spec = importlib.util.spec_from_file_location("tools.cp_analysis", pkg / "__init__.py", submodule_search_locations=[str(pkg)])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tools.cp_analysis"] = mod
    spec.loader.exec_module(mod)


class TestCommand(unittest.TestCase):
    def run_cmd(self, availability, fetch=None, run_cmd=None, output_format="json"):
        _load_package()
        from tools.cp_analysis.commands.candidates import run
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run(str(CX / "database.md"), str(CX / "mods"), str(LANES / "milestones.json"), str(LANES / "assignment.json"),
                     str(CX / "lane_map.json"), 3, availability, output_format, fetch, run_cmd or FakePackwiz({}))
        return rc, (json.loads(buf.getvalue()) if output_format == "json" else buf.getvalue())

    def test_report_without_availability_makes_no_network_call(self):
        calls = []
        rc, rep = self.run_cmd(False, lambda url: calls.append(url))
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [])
        self.assertNotIn("modrinth", rep["candidates"][0])

    def test_availability_adds_a_curseforge_and_a_modrinth_result(self):
        f = FakeModrinth({"beta-boiler": {"slug": "beta-boiler"}}, {"beta-boiler": [{"version_number": "1", "date_published": "2026-01-01"}]})
        pw = FakePackwiz({"beta-boiler": (0, ADDED, 123)})
        rc, rep = self.run_cmd(True, f, pw)
        self.assertEqual(rc, 0)
        by = {c["name"]: c for c in rep["candidates"]}
        self.assertEqual(by["Beta Boiler"]["modrinth"]["status"], "available")
        self.assertEqual(by["Beta Boiler"]["curseforge"]["status"], "available")
        self.assertEqual(rep["availability"], len(rep["candidates"]))

    def test_text_output_shows_both_sources(self):
        pw = FakePackwiz({"beta-boiler": (0, ADDED, 123)})
        rc, text = self.run_cmd(True, FakeModrinth({}, {}), pw, "text")
        self.assertEqual(rc, 0)
        self.assertIn("CurseForge: available beta-boiler-1.21.1-neoforge-2.0.jar; Modrinth: no-project", text)

    def test_a_bad_modrinth_answer_is_an_error_for_that_candidate_only(self):
        def bad(url):
            if "beta-boiler" in url:
                raise json.JSONDecodeError("Expecting value", "", 0)
            if "gamma" in url.lower():
                raise http.client.RemoteDisconnected("closed")
            return None
        rc, rep = self.run_cmd(True, bad)
        self.assertEqual(rc, 0)
        statuses = {c["name"]: c["modrinth"]["status"] for c in rep["candidates"]}
        self.assertEqual(statuses["Beta Boiler"], "error")
        self.assertEqual(statuses["Gamma Gear"], "error")
        self.assertEqual(statuses["Delta Rune"], "no-project")

    def test_a_missing_packwiz_leaves_curseforge_not_checked(self):
        calls = []

        def missing(cmd, cwd):
            calls.append(cmd)
            raise FileNotFoundError(cmd[0])
        rc, rep = self.run_cmd(True, FakeModrinth({}, {}), missing)
        self.assertEqual(rc, 0)
        self.assertEqual(len(calls), 1)
        self.assertTrue(all(c["curseforge"]["status"] == "not checked" for c in rep["candidates"]))


if __name__ == "__main__":
    unittest.main()
