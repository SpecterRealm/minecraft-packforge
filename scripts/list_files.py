#!/usr/bin/env python3
"""List the repository's files that git does not ignore, for lint.sh and test.sh.

The CI image has no git, and a git worktree mounted into a container cannot reach its repository, so
where `git ls-files` does not work this reads the .gitignore files itself. It knows names, globs,
"dir/" and "/anchored" patterns, and stops on a "!" or "**" pattern rather than guess.

Usage: list_files.py [SUFFIX ...]   (paths relative to the current directory, NUL separated)
"""

from __future__ import annotations

import fnmatch
import os
import subprocess
import sys
from pathlib import Path


def git_files(root: Path) -> list[str] | None:
    """Tracked files and untracked files that are not ignored, or None when git cannot say."""
    if not (root / ".git").exists():
        return None
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root, capture_output=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    names = {os.fsdecode(n) for n in out.split(b"\0") if n}
    return [n for n in names if (root / n).is_file()]


def read_rules(folder: Path, rel: str) -> list[tuple[str, str, bool]]:
    """(folder of the .gitignore, pattern, folders only) for each pattern in folder/.gitignore."""
    path = folder / ".gitignore"
    if not path.is_file():
        return []
    rules = []
    for line in path.read_text(encoding="utf-8").splitlines():
        pattern = line.rstrip()
        if not pattern or pattern.startswith("#"):
            continue
        if pattern.startswith("!") or "**" in pattern:
            raise SystemExit(f"{rel}.gitignore: list_files.py does not support the pattern {pattern!r}")
        rules.append((rel, pattern.rstrip("/"), pattern.endswith("/")))
    return rules


def is_ignored(path: str, is_dir: bool, rules: list[tuple[str, str, bool]]) -> bool:
    for base, pattern, dirs_only in rules:
        if dirs_only and not is_dir:
            continue
        below = path[len(base):].split("/")
        if "/" not in pattern:
            below = below[-1:]
        parts = pattern.lstrip("/").split("/")
        # part by part, so that "*" does not cross a "/"
        if len(parts) == len(below) and all(map(fnmatch.fnmatchcase, below, parts)):
            return True
    return False


def walk_files(root: Path) -> list[str]:
    found: list[str] = []

    def walk(folder: Path, rel: str, rules: list[tuple[str, str, bool]]) -> None:
        rules = rules + read_rules(folder, rel)
        for entry in os.scandir(folder):
            path = rel + entry.name
            is_dir = entry.is_dir(follow_symlinks=False)
            if entry.name == ".git" or is_ignored(path, is_dir, rules):
                continue
            if is_dir:
                walk(Path(entry.path), path + "/", rules)
            elif entry.is_file():
                found.append(path)

    walk(root, "", [])
    return found


def list_files(root: Path) -> list[str]:
    files = git_files(root)
    return sorted(walk_files(root) if files is None else files)


def main(argv: list[str]) -> int:
    for name in list_files(Path(".")):
        if not argv or name.endswith(tuple(argv)):
            sys.stdout.buffer.write(os.fsencode(name) + b"\0")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
