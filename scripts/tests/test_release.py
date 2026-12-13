import hashlib
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build_release  # noqa: E402
import publish_release  # noqa: E402


class FakeGitHub:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, body=None, content_type="application/json"):
        self.calls.append((method, url))
        return self.responses.pop(0)


class BuildReleaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "src"
        (self.root / "capture" / "__pycache__").mkdir(parents=True)
        (self.root / ".git").mkdir()
        (self.root / "server.py").write_text("print('hi')\n")
        (self.root / "capture" / "lab.sh").write_text("#!/bin/sh\n")
        (self.root / "capture" / "lab.sh").chmod(0o755)
        (self.root / "capture" / "__pycache__" / "x.pyc").write_bytes(b"x")
        (self.root / ".git" / "HEAD").write_text("ref\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_tarball_contents_and_checksum(self):
        out = Path(self.tmp.name) / "dist"
        tarball = build_release.build("0.1.0", self.root, out)
        self.assertEqual(tarball.name, "packforge-0.1.0.tar.gz")
        with tarfile.open(tarball) as tar:
            members = {m.name: m for m in tar.getmembers()}
        self.assertEqual(set(members), {"packforge-0.1.0/server.py", "packforge-0.1.0/capture/lab.sh"})
        self.assertEqual(members["packforge-0.1.0/capture/lab.sh"].mode, 0o755)
        digest = hashlib.sha256(tarball.read_bytes()).hexdigest()
        self.assertEqual((out / "SHA256SUMS").read_text(), f"{digest}  packforge-0.1.0.tar.gz\n")

    def test_reproducible(self):
        a = build_release.build("0.1.0", self.root, Path(self.tmp.name) / "a").read_bytes()
        b = build_release.build("0.1.0", self.root, Path(self.tmp.name) / "b").read_bytes()
        self.assertEqual(a, b)

    def test_rejects_non_semver(self):
        with self.assertRaises(ValueError):
            build_release.build("v0.1", self.root, Path(self.tmp.name) / "dist")


class PublishReleaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "packforge-0.1.0.tar.gz"
        self.file.write_bytes(b"data")

    def tearDown(self):
        self.tmp.cleanup()

    def test_creates_missing_release_and_uploads(self):
        gh = FakeGitHub([
            (404, {}),
            (201, {"id": 7, "assets": [], "html_url": "https://example/r"}),
            (201, {}),
        ])
        url = publish_release.publish(gh, "o/r", "v0.1.0", [self.file])
        self.assertEqual(url, "https://example/r")
        self.assertEqual([c[0] for c in gh.calls], ["GET", "POST", "POST"])
        self.assertIn("/releases/7/assets?name=packforge-0.1.0.tar.gz", gh.calls[2][1])

    def test_replaces_existing_asset(self):
        gh = FakeGitHub([
            (200, {"id": 7, "assets": [{"name": self.file.name, "id": 99}], "html_url": "u"}),
            (204, None),
            (201, {}),
        ])
        publish_release.publish(gh, "o/r", "v0.1.0", [self.file])
        self.assertEqual(gh.calls[1], ("DELETE", "https://api.github.com/repos/o/r/releases/assets/99"))

    def test_upload_failure_raises(self):
        gh = FakeGitHub([(200, {"id": 7, "assets": [], "html_url": "u"}), (422, {"error": "bad"})])
        with self.assertRaises(RuntimeError):
            publish_release.publish(gh, "o/r", "v0.1.0", [self.file])

    def test_prerelease_from_suffix(self):
        self.assertTrue(publish_release.is_prerelease("v0.2.0-rc.1"))
        self.assertFalse(publish_release.is_prerelease("v0.2.0"))

    def test_dry_run_needs_no_token(self):
        self.assertEqual(publish_release.main(["--repo", "o/r", "--tag", "v0.1.0", "--dry-run", str(self.file)]), 0)


if __name__ == "__main__":
    unittest.main()
