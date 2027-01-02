#!/usr/bin/env bash
# Python unit tests (PF-3). Runs every tests/ folder in the repository that git does not ignore with stdlib unittest, so a new
# module's tests run in CI as soon as its tests/ folder exists. Tests that need a cp-verdant checkout skip
# unless CP_VERDANT_ROOT (or CP_TOOLS_DIR) is set.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1

list="$(mktemp)"
trap 'rm -f "$list"' EXIT
python3 scripts/list_files.py .py > "$list"

dirs=()
while IFS= read -r d; do dirs+=("$d"); done < <(
  while IFS= read -r -d '' f; do
    case "/$f" in */tests/test_*.py) dirname "./$f" ;; esac
  done < "$list" | sort -u
)
[ "${#dirs[@]}" -gt 0 ] || { echo "no tests/ folders found" >&2; exit 1; }

fail=0
for d in "${dirs[@]}"; do
  echo "== $d"
  python3 -m unittest discover -s "$d" -t "$d" -p 'test_*.py' || fail=1
done
exit "$fail"
