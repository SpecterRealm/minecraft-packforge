"""trace command: trace an item back to its raw sources through recipes."""
from __future__ import annotations

import json
import sys

from ..graph import SnapshotGraph


def run(snapshot_path: str, item_id: str, output_format: str = "text") -> int:
    """Print recipe chain paths; return exit code."""
    try:
        g = SnapshotGraph.from_path(snapshot_path)
    except FileNotFoundError:
        print(f"error: snapshot not found: {snapshot_path}", file=sys.stderr)
        return 2

    paths = g.trace(item_id)

    if not paths and item_id not in g._items and item_id not in g.recipe_outputs:
        print(f"error: item not found in snapshot: {item_id}", file=sys.stderr)
        return 2

    if output_format == "json":
        print(json.dumps({"item": item_id, "paths": paths, "count": len(paths)}, indent=2))
        return 0

    if not paths:
        print(f"no paths found for {item_id}")
        return 0

    # Deduplicate paths by their string representation
    seen: set[str] = set()
    unique: list = []
    for p in paths:
        key = " → ".join(p["path"]) + f" [{p.get('source', '')}]"
        if key not in seen:
            seen.add(key)
            unique.append(p)

    print(f"trace: {item_id}  ({len(unique)} path(s))")
    for p in unique:
        chain = " → ".join(p["path"])
        source = p.get("source", "")
        raw = p.get("raw", "")
        suffix = f"  [{source}]" if source not in ("loot", "") else ""
        if raw == p["path"][-1] and source == "loot":
            suffix = "  [loot drop]"
        elif raw == p["path"][-1] and source == "unknown":
            suffix = "  [unknown source]"
        print(f"  {chain}{suffix}")

    return 0
