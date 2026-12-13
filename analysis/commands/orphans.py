"""orphans command: list items with no recipe output and no loot source."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from ..graph import SnapshotGraph


def run(snapshot_path: str, start_items: set[str], output_format: str = "text") -> int:
    """Print orphaned items; return exit code (0 = ok, 1 = orphans found)."""
    try:
        g = SnapshotGraph.from_path(snapshot_path)
    except FileNotFoundError:
        print(f"error: snapshot not found: {snapshot_path}", file=sys.stderr)
        return 2

    result = g.orphans(start_items=start_items or None)

    if output_format == "json":
        print(json.dumps({"orphans": result, "count": len(result)}, indent=2))
    else:
        if not result:
            total = len(g._items)
            print(f"no orphans found ({total} items checked)")
        else:
            print(f"orphans: {len(result)} items have no recipe output and no loot source")
            print()
            by_mod: dict[str, list[dict[str, Any]]] = {}
            for item in result:
                by_mod.setdefault(item["mod"] or "unknown", []).append(item)
            for mod in sorted(by_mod):
                print(f"  {mod}:")
                for item in by_mod[mod]:
                    print(f"    {item['id']}")

    return 1 if result else 0
