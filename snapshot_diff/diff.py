#!/usr/bin/env python3
"""Diff two schema 3 modpack snapshots.

Usage:
  diff.py <a.json> <b.json> [--format text|json] [--label STR]

Compares items, recipes, tags and sources between two snapshot files and
reports added, removed and changed entries.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import diff_snapshots, format_text  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Diff two schema 3 modpack snapshots")
    parser.add_argument("a", help="Snapshot A (older/base)")
    parser.add_argument("b", help="Snapshot B (newer)")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--label", default="", help="Heading for text output")
    args = parser.parse_args()

    a_path, b_path = Path(args.a), Path(args.b)
    for p in (a_path, b_path):
        if not p.exists():
            sys.exit(f"error: file not found: {p}")

    a = json.loads(a_path.read_text())
    b = json.loads(b_path.read_text())

    for name, snap in (("A", a), ("B", b)):
        if snap.get("schema") != 3:
            sys.exit(f"error: snapshot {name} is not schema 3 (got schema={snap.get('schema')})")

    result = diff_snapshots(a, b)

    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        label = args.label or f"{a_path.name} → {b_path.name}"
        print(format_text(result, label=label))


if __name__ == "__main__":
    main()
