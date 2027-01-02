#!/usr/bin/env bash
# Claude Code PreToolUse hook (registered in .claude/settings.json). Before an agent runs `git push`
# or `gh pr create`, run the lint gate (scripts/lint.sh) and block the command (exit 2, output on stderr) while it
# fails. Every other command passes. When the clone already has the git pre-push hook (core.hooksPath=.githooks),
# `git push` runs the gate there, so this hook only covers `gh pr create`, which git hooks never see.
# LINT_CMD overrides the gate for tests.
set -uo pipefail

input="$(cat)"
command="$(printf '%s' "${input}" | python3 -c 'import json, sys
try:
    print(json.load(sys.stdin).get("tool_input", {}).get("command", ""))
except Exception:
    print("")')"

is_push=0
is_pr_create=0
if grep -Eq '(^|[;&|[:space:]])git([[:space:]]+-C[[:space:]]+[^[:space:]]+)?[[:space:]]+push([[:space:]]|$)' <<<"${command}"; then
  is_push=1
fi
if grep -Eq '(^|[;&|[:space:]])gh[[:space:]]+pr[[:space:]]+create([[:space:]]|$)' <<<"${command}"; then
  is_pr_create=1
fi
[ "${is_push}" = 1 ] || [ "${is_pr_create}" = 1 ] || exit 0

# shellcheck disable=SC2046
unset $(git rev-parse --local-env-vars) # never act on a repo a git hook named

root="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
# An agent working in a linked worktree of this repo pushes that checkout, so lint that one.
cwd="$(printf '%s' "${input}" | python3 -c 'import json, sys
try:
    print(json.load(sys.stdin).get("cwd") or "")
except Exception:
    print("")')"
common_dir() { git -C "$1" rev-parse --path-format=absolute --git-common-dir 2>/dev/null; }
if [ -d "${cwd}" ] && [ -n "$(common_dir "${cwd}")" ] && [ "$(common_dir "${cwd}")" = "$(common_dir "${root}")" ]; then
  root="$(git -C "${cwd}" rev-parse --show-toplevel)"
fi
cd "${root}" || exit 0

if [ "${is_pr_create}" = 0 ] && [ "$(git config --get core.hooksPath 2>/dev/null)" = ".githooks" ] && [ -z "${LINT_CMD:-}" ]; then
  exit 0 # the git pre-push hook runs the same gate
fi

if output="$(${LINT_CMD:-bash scripts/lint.sh} 2>&1)"; then
  exit 0
fi
{
  echo "Blocked by the lint gate: fix these before pushing or opening the PR."
  printf '%s\n' "${output}" | tail -60
} >&2
exit 2
