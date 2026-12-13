import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lint_woodpecker import check_text  # noqa: E402


class CheckTextTest(unittest.TestCase):
    def test_escaped_shell_variables_pass(self):
        self.assertEqual(check_text('echo "$${HOME}" $$PACK $$(date)'), [])

    def test_ci_variables_pass(self):
        self.assertEqual(check_text("pipeline: '${CI_PIPELINE_NUMBER}' $CI_COMMIT_TAG"), [])

    def test_single_dollar_shell_variable_fails(self):
        (problem,) = check_text("x\necho ${HOME}")
        self.assertEqual(problem[0], 2)

    def test_bare_name_fails(self):
        self.assertEqual(len(check_text("echo $PACK")), 1)

    def test_brace_without_name_fails_even_in_comment(self):
        (problem,) = check_text("# see ${...} below")
        self.assertIn("no variable name", problem[1])

    def test_odd_run_substitutes(self):
        self.assertEqual(len(check_text("echo $$$HOME")), 1)

    def test_lone_dollar_and_command_substitution_pass(self):
        self.assertEqual(check_text("cost: 5$ and $$(pwd)"), [])

    def test_repository_pipelines_pass(self):
        root = Path(__file__).resolve().parents[2] / ".woodpecker"
        for path in sorted(root.glob("*.yaml")):
            with self.subTest(path=path.name):
                self.assertEqual(check_text(path.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
