"""The Claude Code hook blocks a push or a new pull request while the lint gate fails."""
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "needs git and bash")
class PrePushHook(unittest.TestCase):
    def run_hook(self, command: str, lint: str) -> subprocess.CompletedProcess:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(LINT_CMD=lint, CLAUDE_PROJECT_DIR=str(ROOT))
        return subprocess.run(["bash", str(ROOT / ".claude" / "hooks" / "pre-push-lint.sh")], env=env, text=True,
                              input=json.dumps({"tool_input": {"command": command}}), capture_output=True)

    def test_failing_lint_blocks_push_and_pr(self):
        for command in ("git push -u origin x", "git -C /a push", "cd x && gh pr create --fill"):
            self.assertEqual(self.run_hook(command, "false").returncode, 2, command)

    def test_passing_lint_allows(self):
        self.assertEqual(self.run_hook("git push", "true").returncode, 0)

    def test_other_commands_pass_without_lint(self):
        self.assertEqual(self.run_hook("git status", "false").returncode, 0)


if __name__ == "__main__":
    unittest.main()
