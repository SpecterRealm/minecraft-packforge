"""lab.sh in direct mode (no Docker): the server runs as a child process inside the server image.

A fake /start stands in for the image's entrypoint, so the real lab.sh loop, the pack served on 127.0.0.1,
the stop on TERM and the capture rotation are all exercised without Java, Docker or Minecraft.
"""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # capture/

FAKE_START = """#!/usr/bin/env bash
# Fake itzg /start: fetch the pack the way the image would, "export", then wait for TERM.
set -u
python3 -c 'import sys,urllib.request; open(sys.argv[2],"wb").write(urllib.request.urlopen(sys.argv[1]).read())' \\
  "$PACKWIZ_URL" "$LAB_DATA_DIR/fetched-pack.toml" || exit 3
env | grep -E '^(EULA|TYPE|VERSION|NEOFORGE_VERSION|MEMORY)=' > "$LAB_DATA_DIR/seen-env.txt"
if [[ "${FAKE_MODE:-ok}" == "crash" ]]; then echo "boom" ; exit 1; fi
mkdir -p "$LAB_DATA_DIR/logs" "$LAB_DATA_DIR/kubejs/lab_export"
echo '{"done":{"recipes":1},"recipes":{"minecraft:stick":{"type":"x"}},"tags":{}}' > "$LAB_DATA_DIR/kubejs/lab_export/raw.json"
echo "[LABDUMP] done" >> "$LAB_DATA_DIR/logs/latest.log"
trap 'touch "$LAB_DATA_DIR/stopped-gracefully"; exit 0' TERM
while :; do sleep 0.2; done
"""


def make_pack(root: Path) -> Path:
    pack = root / "pack"
    (pack / "mods").mkdir(parents=True)
    (pack / "mods" / "kubejs.pw.toml").write_text('name = "KubeJS"\n')
    (pack / "index.toml").write_text('hash-format = "sha256"\n')
    (pack / "pack.toml").write_text(
        'name = "Fake"\nversion = "1.2.3"\n\n[index]\nfile = "index.toml"\nhash-format = "sha256"\nhash = "00"\n\n'
        '[versions]\nminecraft = "1.21.1"\nneoforge = "21.1.1"\n'
    )
    return pack


class DirectModeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.pack = make_pack(root)
        self.data = root / "data"
        self.data.mkdir()
        (self.data / "stale-file").write_text("left from an earlier run")
        bindir = root / "bin"
        bindir.mkdir()
        start = bindir / "start"
        start.write_text(FAKE_START)
        for f, body in ((start, None), (bindir / "java", "#!/bin/sh\nexit 0\n")):
            if body:
                f.write_text(body)
            f.chmod(f.stat().st_mode | stat.S_IXUSR)
        self.start = start
        env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "LAB_DATA_DIR": str(self.data),
               "LAB_START_CMD": str(start), "LAB_POLL": "1"}
        # Pass CP_TOOLS_DIR so lab.sh -> packtool.py can find fetch_blocked.py when running integration tests.
        if os.environ.get("CP_TOOLS_DIR"):
            env["CP_TOOLS_DIR"] = os.environ["CP_TOOLS_DIR"]
        elif os.environ.get("CP_VERDANT_ROOT"):
            env["CP_TOOLS_DIR"] = str(Path(os.environ["CP_VERDANT_ROOT"]) / "tools")
        self.env = env

    def tearDown(self):
        self.tmp.cleanup()

    def run_lab(self, *extra, env=None):
        return subprocess.run(
            ["bash", str(HERE / "lab.sh"), "snapshot", "--direct", "--accept-eula", "--pack", str(self.pack),
             "--out", str(Path(self.tmp.name) / "out"), "--capture", str(Path(self.tmp.name) / "capture"),
             "--port", "18099", "--timeout", "60", *extra],
            env={**self.env, **(env or {})}, capture_output=True, text=True, timeout=120,
        )

    def test_direct_run_writes_snapshot_and_stops_server_gracefully(self):
        r = self.run_lab()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        cur = json.loads((Path(self.tmp.name) / "capture" / "current.json").read_text())
        self.assertEqual(cur["meta"]["pack_version"], "1.2.3")
        self.assertEqual(cur["meta"]["capture_method"], "file")
        self.assertEqual(sorted(p.name for p in (Path(self.tmp.name) / "capture").iterdir()), ["current.json"])
        self.assertTrue((self.data / "stopped-gracefully").exists(), "the server must get TERM, not KILL")
        self.assertFalse((self.data / "stale-file").exists(), "/data is emptied before the run")

    def test_server_gets_the_pack_over_localhost_and_the_same_settings_as_docker(self):
        r = self.run_lab()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Fake", (self.data / "fetched-pack.toml").read_text())
        seen = (self.data / "seen-env.txt").read_text()
        for want in ("EULA=TRUE", "TYPE=NEOFORGE", "VERSION=1.21.1", "NEOFORGE_VERSION=21.1.1", "MEMORY=8G"):
            self.assertIn(want, seen)

    def test_server_that_dies_before_the_dump_fails_and_leaves_capture_alone(self):
        r = self.run_lab(env={"FAKE_MODE": "crash"})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("stopped", r.stderr)
        self.assertEqual(list((Path(self.tmp.name) / "capture").glob("*.json")), [])

    @unittest.skipUnless(os.environ.get("CP_TOOLS_DIR") or os.environ.get("CP_VERDANT_ROOT"),
                         "CP_TOOLS_DIR (or CP_VERDANT_ROOT) not set; skipping blocked-mod fetch integration test")
    def test_blocked_mods_are_fetched_put_in_the_server_mods_and_reported_as_loaded(self):
        # A CurseForge-blocked jar must reach the server's mods folder, and the end message must not call it client-only.
        import hashlib
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        jar = b"PK-fake-blocked-jar"

        class Cdn(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200 if self.path == "/files/9174/59/blocked.jar" else 404)
                self.end_headers()
                if self.path == "/files/9174/59/blocked.jar":
                    self.wfile.write(jar)

        srv = HTTPServer(("127.0.0.1", 0), Cdn)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        (self.pack / "mods" / "blocked.pw.toml").write_text(
            'name = "B"\nfilename = "blocked.jar"\nside = "both"\n\n[download]\nhash-format = "sha1"\n'
            f'hash = "{hashlib.sha1(jar).hexdigest()}"\nmode = "metadata:curseforge"\n\n'
            '[update]\n[update.curseforge]\nfile-id = 9174059\nproject-id = 1\n')
        (self.pack / "blocked-mods.txt").write_text("blocked\n")
        extra = Path(self.tmp.name) / "image-mods"
        r = self.run_lab(env={"LAB_CDN_URL": f"http://127.0.0.1:{srv.server_port}", "LAB_MODS_DIR": str(extra)})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.data / "mods" / "blocked.jar").read_bytes(), jar, "the jar is in the server's own mods folder")
        self.assertEqual((extra / "blocked.jar").read_bytes(), jar)
        self.assertIn("fetched from the CDN and loaded on the server (1): blocked", r.stdout)
        self.assertNotIn("client-only", r.stdout)
        self.assertNotIn("NOT in the capture", r.stdout)

    @unittest.skipUnless(os.environ.get("CP_TOOLS_DIR") or os.environ.get("CP_VERDANT_ROOT"),
                         "CP_TOOLS_DIR (or CP_VERDANT_ROOT) not set; skipping blocked-mod fetch integration test")
    def test_second_run_with_leftovers_reports_only_this_run(self):
        # .lab is kept between runs: an old exclude file and a client mod's jar from an earlier fetch must not be
        # reported as loaded, and the jar must not reach the server again.
        (self.pack / "mods" / "clientmod.pw.toml").write_text(
            'name = "C"\nfilename = "clientmod.jar"\nside = "client"\n\n[download]\nhash-format = "sha1"\nhash = "00"\n')
        (self.pack / "blocked-mods.txt").write_text("clientmod\n")
        out = Path(self.tmp.name) / "out"
        extra = Path(self.tmp.name) / "image-mods"
        for folder in (out / "extra-mods", self.data / "mods", extra):
            folder.mkdir(parents=True)
            (folder / "clientmod.jar").write_bytes(b"old")
        (out / "exclude-mods.txt").write_text("clientmod\nremoved-mod\n")
        for _ in range(2):
            r = self.run_lab(env={"LAB_MODS_DIR": str(extra)})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("client side, so the server does not install them (1): clientmod", r.stdout)
            self.assertNotIn("loaded on the server", r.stdout)
            self.assertNotIn("NOT in the capture", r.stdout)
            for folder in (out / "extra-mods", self.data / "mods", extra):
                self.assertFalse((folder / "clientmod.jar").exists(), folder)

    def test_doctor_in_direct_mode_needs_the_entrypoint_not_docker(self):
        r = subprocess.run(
            ["bash", str(HERE / "lab.sh"), "doctor", "--direct", "--pack", str(self.pack),
             "--out", str(Path(self.tmp.name) / "out"), "--capture", str(Path(self.tmp.name) / "capture")],
            env={**self.env, "LAB_START_CMD": str(self.tmp.name) + "/missing"}, capture_output=True, text=True,
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not found or not executable", r.stdout)
        self.assertNotIn("docker", r.stdout)


if __name__ == "__main__":
    unittest.main()
