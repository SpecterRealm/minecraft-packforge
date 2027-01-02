import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from list_files import git_files, list_files, walk_files  # noqa: E402

SCRIPTS = Path(__file__).resolve().parents[1]

TREE = {
    ".gitignore": "# scratch\nworkspace/\n*.pyc\nsettings.toml\n/top.py\n",
    "sub/.gitignore": "build/\n/local.py\nout/*.sh\n",
    "a.py": "",
    "top.py": "",
    "settings.toml": "",
    "sub/top.py": "",
    "sub/local.py": "",
    "sub/deeper/local.py": "",
    "sub/build/gen.py": "",
    "sub/out/run.sh": "",
    "sub/out/deeper/run.sh": "",
    "sub/a.pyc": "",
    "build/kept.py": "",
    "workspace/scratch/broken.py": "def (:\n",
}
KEPT = [".gitignore", "a.py", "build/kept.py", "sub/.gitignore", "sub/deeper/local.py", "sub/out/deeper/run.sh", "sub/top.py"]


def make_tree(root: Path, tree: dict[str, str]) -> None:
    for name, text in tree.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


class ListFilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        make_tree(self.root, TREE)

    def test_without_git_ignored_files_are_left_out(self):
        self.assertEqual(sorted(walk_files(self.root)), KEPT)

    @unittest.skipUnless(shutil.which("git"), "no git")
    def test_git_gives_the_same_list_and_keeps_tracked_files(self):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, env=env, check=True, capture_output=True)

        git("init", "-q")
        self.assertEqual(sorted(git_files(self.root)), KEPT)
        git("add", "-f", "top.py")
        self.assertIn("top.py", list_files(self.root))

    def test_unsupported_pattern_stops(self):
        (self.root / ".gitignore").write_text("!keep.py\n", encoding="utf-8")
        with self.assertRaises(SystemExit):
            walk_files(self.root)


class LintTest(unittest.TestCase):
    """lint.sh on a copy of itself with a few files around it."""

    def lint(self, extra: dict[str, str]) -> int:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_tree(root, {".gitignore": "workspace/\n", "static/index.html": "", **extra})
            shutil.copytree(SCRIPTS, root / "scripts", ignore=shutil.ignore_patterns("tests", "__pycache__"))
            return subprocess.run(["bash", str(root / "scripts" / "lint.sh")], capture_output=True).returncode

    def test_broken_ignored_files_pass(self):
        self.assertEqual(self.lint({"workspace/bad.py": "def (:\n", "workspace/bad.sh": "if\n"}), 0)

    def test_broken_files_that_are_not_ignored_fail(self):
        self.assertNotEqual(self.lint({"pkg/bad.py": "def (:\n"}), 0)
        self.assertNotEqual(self.lint({"pkg/bad.sh": "if\n"}), 0)


if __name__ == "__main__":
    unittest.main()
