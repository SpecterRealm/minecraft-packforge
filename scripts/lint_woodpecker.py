#!/usr/bin/env python3
"""Fail on a Woodpecker pipeline file that Woodpecker would rewrite or refuse to parse.

Woodpecker substitutes a dollar sign followed by a name or a brace in the whole file, comments
included, before any shell sees it (LAB-1749). A shell variable must therefore be written with
two dollar signs. A single dollar sign is allowed only for Woodpecker's own CI_* variables, which
are meant to be substituted (for example the pipeline number on a pod label).

Usage: lint_woodpecker.py [FILE ...]   (default: .woodpecker/*.yaml and *.yml)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# A run of dollar signs, then what follows it. An even run is escaped; an odd run substitutes.
DOLLARS = re.compile(r"(\$+)(\{[^}\n]*\}?|[A-Za-z_][A-Za-z0-9_]*)?")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def check_text(text: str) -> list[tuple[int, str]]:
    """Return (line number, message) for every substitution Woodpecker would make that is not CI_*."""
    problems: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for m in DOLLARS.finditer(line):
            run, rest = m.group(1), m.group(2)
            if len(run) % 2 == 0 or not rest:
                continue
            if rest.startswith("{"):
                if not rest.endswith("}"):
                    problems.append((lineno, f"unclosed '${rest}': Woodpecker stops the pipeline at parse"))
                    continue
                inner = rest[1:-1]
                name = NAME.match(inner)
                if not name:
                    problems.append((lineno, f"'${rest}' has no variable name: Woodpecker stops the pipeline at parse"))
                    continue
                var = name.group(0)
            else:
                var = rest
            if not var.startswith("CI_"):
                problems.append((lineno, f"'${rest}' is substituted by Woodpecker; write '$${rest}' for the shell"))
    return problems


def main(argv: list[str]) -> int:
    files = [Path(a) for a in argv] or sorted(
        p for pattern in ("*.yaml", "*.yml") for p in Path(".woodpecker").glob(pattern)
    )
    failed = False
    for path in files:
        for lineno, msg in check_text(path.read_text(encoding="utf-8")):
            print(f"{path}:{lineno}: {msg}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
