#!/usr/bin/env bash
# Lint gate (PF-3). Runs in CI (.woodpecker/checks.yaml) and locally (make lint).
# Needs only bash and python3 (stdlib): the CI image installs nothing.
#   - every Python file compiles
#   - every shell script parses (bash -n)
#   - Woodpecker pipeline files escape shell dollar signs (scripts/lint_woodpecker.py, LAB-1749)
set -euo pipefail
cd "$(dirname "$0")/.."

fail=0

echo "== python: compile"
# Compiled in memory, so the checkout gets no __pycache__.
python3 - <<'PY' || fail=1
import pathlib, sys
bad = 0
for p in sorted(pathlib.Path(".").rglob("*.py")):
    if {".git", "dist", "node_modules"} & set(p.parts):
        continue
    try:
        compile(p.read_bytes(), str(p), "exec")
    except SyntaxError as e:
        print(f"{p}:{e.lineno}: {e.msg}", file=sys.stderr)
        bad = 1
sys.exit(bad)
PY

echo "== shell: syntax"
while IFS= read -r -d '' f; do
  bash -n "$f" || fail=1
done < <(find . -path ./.git -prune -o -name '*.sh' -type f -print0)

echo "== woodpecker: dollar escaping"
python3 scripts/lint_woodpecker.py || fail=1

if [ "$fail" -ne 0 ]; then
  echo "lint: FAILED" >&2
  exit 1
fi
echo "lint: ok"
