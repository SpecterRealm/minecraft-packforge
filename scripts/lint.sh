#!/usr/bin/env bash
# Lint gate (PF-3). Runs in CI (.woodpecker/checks.yaml) and locally (make lint).
# Needs only bash and python3 (stdlib): the CI image installs nothing.
# Files that git ignores are not checked (scripts/list_files.py).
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
sys.path.insert(0, "scripts")
sys.dont_write_bytecode = True
from list_files import list_files
bad = 0
for p in map(pathlib.Path, list_files(pathlib.Path("."))):
    if p.suffix != ".py":
        continue
    try:
        compile(p.read_bytes(), str(p), "exec")
    except SyntaxError as e:
        print(f"{p}:{e.lineno}: {e.msg}", file=sys.stderr)
        bad = 1
sys.exit(bad)
PY

echo "== shell: syntax"
# Through a file, so that a failing list stops lint instead of checking nothing.
list="$(mktemp)"
trap 'rm -f "$list"' EXIT
PYTHONDONTWRITEBYTECODE=1 python3 scripts/list_files.py .sh > "$list"
while IFS= read -r -d '' f; do
  bash -n "$f" || fail=1
done < "$list"

echo "== web: static/index.html script syntax (when node is installed)"
if command -v node >/dev/null 2>&1; then
  python3 - <<'PY' > "${TMPDIR:-/tmp}/packforge-page.js"
import re
print("\n".join(re.findall(r"<script>(.*?)</script>", open("static/index.html").read(), re.S)))
PY
  node --check "${TMPDIR:-/tmp}/packforge-page.js" || fail=1
else
  echo "(node not found, skipped)"
fi

echo "== woodpecker: dollar escaping"
python3 scripts/lint_woodpecker.py || fail=1

if [ "$fail" -ne 0 ]; then
  echo "lint: FAILED" >&2
  exit 1
fi
echo "lint: ok"
