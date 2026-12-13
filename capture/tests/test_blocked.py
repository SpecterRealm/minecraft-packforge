import hashlib
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # capture/
sys.path.insert(0, str(HERE))
import packtool  # noqa: E402

# When CP_VERDANT_ROOT is set, integration tests that read the real pack files are enabled.
_CP_VERDANT_ROOT = Path(os.environ["CP_VERDANT_ROOT"]) if os.environ.get("CP_VERDANT_ROOT") else None

JAR = b"PK-fake-jar-bytes"


class Cdn(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/files/9174/59/good.jar":
            body = JAR
        elif self.path == "/files/1234/5/tampered.jar":
            body = b"something else"
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def pw(filename, file_id, data=JAR):
    return (f'name = "x"\nfilename = "{filename}"\nside = "both"\n\n[download]\nhash-format = "sha1"\n'
            f'hash = "{hashlib.sha1(data).hexdigest()}"\nmode = "metadata:curseforge"\n\n'
            f'[update]\n[update.curseforge]\nfile-id = {file_id}\nproject-id = 1\n')


@unittest.skipUnless(os.environ.get("CP_TOOLS_DIR") or os.environ.get("CP_VERDANT_ROOT"),
                     "CP_TOOLS_DIR (or CP_VERDANT_ROOT) not set; skipping blocked-mod fetch tests")
class FetchBlockedTest(unittest.TestCase):
    def setUp(self):
        self.srv = HTTPServer(("127.0.0.1", 0), Cdn)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.pack = root / "pack"
        (self.pack / "mods").mkdir(parents=True)
        (self.pack / "mods" / "good.pw.toml").write_text(pw("good.jar", 9174059))
        (self.pack / "mods" / "tampered.pw.toml").write_text(pw("tampered.jar", 1234005))  # pinned hash is JAR's
        (self.pack / "mods" / "gone.pw.toml").write_text(pw("gone.jar", 1))
        self.listing = root / "blocked.txt"
        self.listing.write_text("# comment\ngood\ntampered   # why\ngone\nnot-in-pack\n")
        self.excl = root / "exclude.txt"
        self.dest = root / "extra"
        self.env = {"LAB_CDN_URL": f"http://127.0.0.1:{self.srv.server_port}"}

    def tearDown(self):
        self.srv.shutdown()
        self.tmp.cleanup()

    def run_fetch(self):
        import os
        old = dict(os.environ)
        os.environ.update(self.env)
        try:
            return packtool.fetch_blocked(self.pack, self.listing, self.dest, self.excl)
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_good_mod_is_downloaded_verified_and_excluded_from_the_served_pack(self):
        r = self.run_fetch()
        self.assertTrue(r["good"].startswith("ok"))
        self.assertEqual((self.dest / "good.jar").read_bytes(), JAR)
        self.assertEqual(self.excl.read_text().split(), ["good"])

    def test_wrong_hash_is_refused_and_the_mod_stays_in_the_pack(self):
        r = self.run_fetch()
        self.assertIn("is not the pinned", r["tampered"])
        self.assertFalse((self.dest / "tampered.jar").exists())
        self.assertNotIn("tampered", self.excl.read_text())

    def test_cdn_error_and_missing_mod_are_reported_not_fatal(self):
        r = self.run_fetch()
        self.assertIn("404", r["gone"])
        self.assertIn("not in this pack", r["not-in-pack"])

    def test_client_side_blocked_mod_is_not_fetched_for_the_server(self):
        (self.pack / "mods" / "clientmod.pw.toml").write_text(pw("clientmod.jar", 9174059).replace('side = "both"', 'side = "client"'))
        self.listing.write_text("good\nclientmod\n")
        r = self.run_fetch()
        self.assertEqual(r["clientmod"], packtool.CLIENT_SKIPPED)
        self.assertFalse((self.dest / "clientmod.jar").exists())
        self.assertEqual(self.excl.read_text().split(), ["good"])
        self.assertTrue(r["good"].startswith("ok"))

    def test_client_side_jar_left_by_an_earlier_run_is_deleted(self):
        (self.pack / "mods" / "clientmod.pw.toml").write_text(pw("clientmod.jar", 9174059).replace('side = "both"', 'side = "client"'))
        self.listing.write_text("clientmod\n")
        server_mods = Path(self.tmp.name) / "server-mods"
        for folder in (self.dest, server_mods):
            folder.mkdir()
            (folder / "clientmod.jar").write_bytes(JAR)
            (folder / "dropped-by-hand.jar").write_bytes(JAR)
        import os
        old = dict(os.environ)
        os.environ.update(self.env)
        try:
            packtool.fetch_blocked(self.pack, self.listing, self.dest, self.excl, (server_mods,))
        finally:
            os.environ.clear()
            os.environ.update(old)
        for folder in (self.dest, server_mods):
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["dropped-by-hand.jar"])

    def test_second_run_does_not_duplicate_exclude_lines(self):
        self.run_fetch()
        self.run_fetch()
        self.assertEqual(self.excl.read_text().split(), ["good"])

    @unittest.skipUnless(os.environ.get("CP_VERDANT_ROOT"), "CP_VERDANT_ROOT not set; skipping real pack file check")
    def test_the_real_list_names_only_mods_that_exist_or_are_known_gone(self):
        blocked_file = _CP_VERDANT_ROOT / "packs" / "liminal" / "blocked-mods.txt"
        names = packtool.blocked_names(blocked_file)
        self.assertIn("ae2-import-card", names)
        self.assertEqual(len(names), len(set(names)))


class ReportTest(unittest.TestCase):
    """The end-of-run message names the real reason per mod."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.excl, self.log = root / "excl", root / "log"
        self.mods = root / "mods"
        self.mods.mkdir()
        for name in ("enhanced-genetics", "ae2-import-card", "holo-inventory-modern", "jei-recipe-pins",
                     "guideme-recipe-compat", "server-crasher"):
            (self.mods / f"{name}.pw.toml").write_text('name = "x"\n')

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, excl="", log=""):
        self.excl.write_text(excl)
        self.log.write_text(log)
        return packtool.report(self.excl, self.log, self.mods)

    def test_blocked_mods_that_were_fetched_are_not_called_client_only(self):
        text = self.write(excl="enhanced-genetics\nae2-import-card\n",
                          log="  blocked mod enhanced-genetics: ok (x.jar)\n  blocked mod ae2-import-card: ok (y.jar)\n")
        self.assertIn("fetched from the CDN and loaded on the server (2)", text)
        self.assertNotIn("NOT in the capture", text)
        self.assertNotIn("client-only", text)

    def test_mod_the_server_could_not_load_is_listed_apart_from_the_blocked_ones(self):
        text = self.write(excl="enhanced-genetics\nserver-crasher\n",
                          log="  blocked mod enhanced-genetics: ok (x.jar)\n")
        self.assertIn("loaded on the server (1): enhanced-genetics", text)
        self.assertIn("the server could not load them (1):\n  server-crasher", text)
        self.assertIn("invalid dist", text)

    def test_failed_fetch_is_named_with_its_reason(self):
        text = self.write(log="  blocked mod oritech-harvesters: https://x/y.jar: HTTP Error 404\n"
                              "  blocked mod gone: not in this pack (nothing to do)\n")
        self.assertIn("oritech-harvesters (https://x/y.jar: HTTP Error 404)", text)
        self.assertNotIn("gone", text)

    def test_client_side_blocked_mods_are_named_apart_from_failures(self):
        text = self.write(log=f"  blocked mod jei-recipe-pins: {packtool.CLIENT_SKIPPED}\n")
        self.assertIn("client side, so the server does not install them (1): jei-recipe-pins", text)
        self.assertNotIn("NOT in the capture", text)

    def test_exclude_file_left_by_earlier_runs_does_not_count_as_loaded(self):
        # Mike's first capture left these six in .lab/exclude-mods.txt; this run fetched three and skipped two client mods.
        text = self.write(
            excl="ae2-import-card\nenhanced-genetics\nguideme-recipe-compat\nholo-inventory-modern\njei-recipe-pins\n"
                 "mek-create-turbine\n",
            log="  blocked mod ae2-import-card: ok (a.jar)\n  blocked mod enhanced-genetics: ok (e.jar)\n"
                "  blocked mod holo-inventory-modern: ok (h.jar)\n"
                f"  blocked mod jei-recipe-pins: {packtool.CLIENT_SKIPPED}\n"
                f"  blocked mod guideme-recipe-compat: {packtool.CLIENT_SKIPPED}\n")
        self.assertIn("loaded on the server (3): ae2-import-card, enhanced-genetics, holo-inventory-modern", text)
        self.assertIn("client side, so the server does not install them (2): jei-recipe-pins, guideme-recipe-compat", text)
        self.assertNotIn("NOT in the capture", text)
        self.assertNotIn("mek-create-turbine", text, "a mod no longer in the pack is not reported")

    def test_nothing_to_report_is_empty(self):
        self.assertEqual(self.write(), "")


if __name__ == "__main__":
    unittest.main()
