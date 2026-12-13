"""tiers propose / tier-violations commands."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from ..graph import SnapshotGraph
from ..tiers import Milestones, propose, tier_violations


def run_propose(snapshot_path: str, pack: str, out: str | None, bands: int, per_band: int, output_format: str) -> int:
    try:
        g = SnapshotGraph.from_path(snapshot_path)
    except FileNotFoundError:
        print(f"error: snapshot not found: {snapshot_path}", file=sys.stderr)
        return 2
    data = propose(g, pack, bands, per_band)
    if out:
        Path(out).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if output_format == "json":
        print(json.dumps(data, indent=2))
    else:
        print(f"proposed milestones for {pack} (status: proposed, not signed off)")
        for t in data["tiers"]:
            print(f"  {t['id']} {t['name']}")
            for m in t["milestones"]:
                print(f"    {m}")
        if out:
            print(f"written: {out}")
    return 0


def run_violations(snapshot_path: str, milestones_path: str, chapters_dir: str, output_format: str) -> int:
    try:
        g = SnapshotGraph.from_path(snapshot_path)
        ms = Milestones.load(milestones_path)
    except FileNotFoundError as e:
        print(f"error: not found: {e.filename}", file=sys.stderr)
        return 2
    if not Path(chapters_dir).is_dir():
        print(f"error: chapters dir not found: {chapters_dir}", file=sys.stderr)
        return 2
    rep = tier_violations(g, ms, chapters_dir)
    if output_format == "json":
        print(json.dumps(rep, indent=2))
    else:
        if not ms.confirmed:
            print(f"PROVISIONAL: milestones status is '{ms.status}'; Mike has not signed them off")
        v = rep["violations"]
        print(f"tier-violations: {len(v)} violation(s), {rep['checked']} items checked, "
              f"{len(rep['unresolved'])} unresolved, {rep['skipped_unmapped_chapters']} in unmapped chapters")
        for x in v:
            print(f"  {x['chapter']} quest {x['quest']} {x['role']} {x['item']}: "
                  f"needs {x['item_tier_name']} (via {x['milestone']}), chapter is {x['chapter_tier_name']}")
        if rep["unresolved"]:
            print("  unresolved (item not obtainable in the snapshot graph):")
            for x in rep["unresolved"]:
                print(f"    {x['chapter']} quest {x['quest']} {x['role']} {x['item']}")
    return 1 if rep["violations"] else 0
