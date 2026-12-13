"""Tests for the load-report command (CP-535)."""
from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

FIX = Path(__file__).parent / "fixtures" / "load_report"


def _lr():
    import conftest  # noqa: F401  registers tools.cp_analysis, so this file also runs on its own under unittest
    import tools.cp_analysis.commands.load_report as lr
    return lr


class TestLoadReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lr = _lr()
        cls.rep = cls.lr.report(cls.lr.parse(cls.lr.read_file(str(FIX / "session_a.log"))))
        cls.mods = {m["mod"]: m for m in cls.rep["mods"]}

    def test_stack_trace_lines_are_not_entries(self):
        self.assertEqual(self.rep["lines_parsed"], 13)

    def test_total_and_phases(self):
        st = self.rep["startup"]
        self.assertEqual(st["end_marker"], "ready marker")
        self.assertAlmostEqual(st["total_s"], 119.361, places=2)  # 21:56:16.639 -> 21:58:16.000
        names = [p["phase"] for p in st["phases"]]
        self.assertEqual(names, ["launch", "mod discovery", "mod loading", "client init"])
        self.assertAlmostEqual(sum(p["seconds"] for p in st["phases"]), st["total_s"], places=2)

    def test_errors_and_warnings_per_mod(self):
        mek = self.mods["Mekanism"]
        self.assertEqual((mek["errors"], mek["warnings"]), (1, 2))
        self.assertEqual(self.mods["Create"]["errors"], 1)
        # numbers are folded so two warnings differing only by 12 / 99 are one message
        warn = [m for m in mek["top_messages"] if m["level"] == "WARN"]
        self.assertEqual(warn[0]["count"], 2)

    def test_reported_time_and_span(self):
        self.assertEqual(self.mods["Applied Energistics 2"]["reported_ms"], 3500.0)
        self.assertEqual(self.mods["KubeJS"]["reported_ms"], 58.2)  # 58.16 rounded
        self.assertEqual(self.mods["Applied Energistics 2"]["span_ms"], 4000.0)
        self.assertIsNone(self.mods["Mekanism"]["reported_ms"])

    def test_ranking_uses_the_larger_of_reported_and_span(self):
        order = [m["mod"] for m in self.rep["mods"]]
        # Mekanism reports nothing but spans 10 s; KubeJS reports 58 ms.
        self.assertEqual(order[:3], ["Mekanism", "Applied Energistics 2", "KubeJS"])

    def test_platform_loggers_are_flagged(self):
        self.assertTrue(self.mods["net.minecraft.client.Minecraft"]["platform"])
        self.assertFalse(self.mods["Mekanism"]["platform"])

    def test_assignment_maps_logger_to_mod_id(self):
        ids = {"appliedenergistics2": "ae2"}
        rep = self.lr.report(self.lr.parse(self.lr.read_file(str(FIX / "session_a.log"))), ids)
        self.assertIn("ae2", {m["mod"] for m in rep["mods"]})

    def test_a_launch_across_midnight_needs_no_special_case(self):
        lines = [
            "[11Dec2026 23:59:59.000] [main/INFO] [A/]: x",
            "[12Dec2026 00:00:01.000] [main/INFO] [A/]: y",
        ]
        e = self.lr.parse(lines)
        self.assertAlmostEqual(e[1].t - e[0].t, 2.0, places=2)

    def test_loki_window_is_bounded_from_the_session_label(self):
        start, end = self.lr.session_window_ns("20261211T215616")
        self.assertLess(end - start, 5 * 86400 * 10**9)
        self.assertTrue(start < 1797051378 * 10**9 < end)
        with self.assertRaises(ValueError):
            self.lr.session_window_ns("latest")

    def test_labels_stay_distinct_for_real_prism_paths(self):
        paths = [
            "/x/CP-Liminal-Dev/20261211T200923/latest.log",
            "/x/CP-Liminal-Dev/20261211T220035/latest.log",
        ]
        self.assertEqual(self.lr.file_labels(paths), ["20261211T200923", "20261211T220035"])
        inst = ["/a/i1/logs/latest.log", "/a/i2/logs/latest.log", "/a/i1/logs/latest.log"]
        labels = self.lr.file_labels(inst)
        self.assertEqual(len(set(labels)), 3)

    def test_two_instance_logs_keep_two_json_sessions_and_two_columns(self):
        import shutil
        import tempfile
        _lr()
        import tools.cp_analysis.cli as cli
        with tempfile.TemporaryDirectory() as d:
            paths = []
            for name in ("i1", "i2"):
                dest = Path(d) / name / "logs"
                dest.mkdir(parents=True)
                shutil.copy(FIX / "session_a.log", dest / "latest.log")
                paths.append(str(dest / "latest.log"))
            args = ["load-report"] + [x for p in paths for x in ("--file", p)]
            buf = io.StringIO()
            with redirect_stdout(buf):
                cli.main(["--json"] + args)
            self.assertEqual(len(json.loads(buf.getvalue())["sessions"]), 2)
            buf = io.StringIO()
            with redirect_stdout(buf):
                cli.main(args)
            head = next(l for l in buf.getvalue().splitlines() if l.startswith("mod / logger"))
            self.assertIn("S1 errors", head)
            self.assertIn("S2 errors", head)

    def test_loki_fetch_pages_forward_and_is_get_only(self):
        calls = []
        pages = [
            {"data": {"result": [{"values": [["1", "l1"], ["2", "l2"]]}]}},
            {"data": {"result": [{"values": [["3", "l3"]]}]}},
        ]

        def get(url):
            calls.append(url)
            return pages[len(calls) - 1]

        out = self.lr.fetch_loki("http://loki:3100/", "liminal", "20261211T215616", get=get, page=2)
        self.assertEqual(out, ["l1", "l2", "l3"])
        self.assertIn("query_range", calls[0])
        self.assertIn("session%3D%2220261211T215616%22", calls[0])
        self.assertIn("start=3", calls[1])
        first = dict(p.split("=") for p in calls[0].split("?")[1].split("&"))
        self.assertGreater(int(first["start"]), 0)
        self.assertLess(int(first["end"]) - int(first["start"]), 5 * 86400 * 10**9)

    def test_cli_compares_two_files_and_json(self):
        _lr()
        import tools.cp_analysis.cli as cli
        a, b = str(FIX / "session_a.log"), str(FIX / "session_b.log")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["load-report", "--file", a, "--file", b])
        self.assertEqual(rc, 0)
        text = buf.getvalue()
        for needle in ("Phases", "Per-mod timing", "Errors and warnings", "Stability across sessions", "Mekanism"):
            self.assertIn(needle, text)
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--json", "load-report", "--file", a])
        self.assertIn("startup", next(iter(json.loads(buf.getvalue())["sessions"].values())))

    def test_cli_needs_a_source(self):
        _lr()
        import tools.cp_analysis.cli as cli
        with redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["load-report"]), 2)
            self.assertEqual(cli.main(["load-report", "--session", "x"]), 2)
            err = io.StringIO()
            with redirect_stderr(err):
                rc = cli.main(["load-report", "--loki-url", "http://x", "--session", "latest"])
            self.assertEqual(rc, 2)
            self.assertIn("YYYYMMDDTHHMMSS", err.getvalue())


if __name__ == "__main__":
    unittest.main()
