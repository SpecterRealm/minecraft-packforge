"""coverage command: tier x lane grid per pack with empty and thin cells flagged (CP-474)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from ..lanes import Assignment, AssignmentError, coverage, mod_slugs
from ..tiers import Milestones

_MARK = {"empty": "EMPTY", "thin": "THIN", "neutral": "", "off-lane": "", "ok": ""}


def _cell_text(c: dict) -> str:
    if c["status"] == "neutral":
        return "-"
    act = f"({c['activities']}act)" if c["activities"] else ""
    base = f"{len(c['entries'])}{act}+{len(c['mods'])}+{len(c['candidates'])}"
    mark = _MARK[c["status"]]
    return f"{base} {mark}".rstrip()


def render_text(rep: dict) -> str:
    lines: list[str] = []
    if rep["milestones_status"] != "confirmed":
        lines.append(f"PROVISIONAL: milestones status is '{rep['milestones_status']}'; Mike has not signed off the grid")
    lines.append("cell = entries(activities among them)+mods+candidates; an entry is a gate (progression needs it) or an activity (fills the cell, never required); "
                 "candidates are mods whose sub-pack is undecided and whose lane feeds this pack")
    lines.append(f"EMPTY = 0 in total, THIN = under {rep['thin_below']}; a sub-pack is flagged in its own lane only, * marks it")
    lane_ids = [ln["id"] for ln in rep["lanes"]]
    for p in rep["packs"]:
        home = f" (own lane: {', '.join(p['home_lane'])})" if p["home_lane"] else " (all lanes)"
        lines.append("")
        lines.append(f"{p['pack']}{home}")
        header = ["tier"] + [f"{ln['id']}{'*' if ln['pack'] == p['pack'] or ln['all_packs'] else ''}" for ln in rep["lanes"]]
        table = [header]
        for row in p["rows"]:
            table.append([f"T{row['tier']} {row['name']}"] + [_cell_text(row["cells"][lid]) for lid in lane_ids])
        widths = [max(len(r[i]) for r in table) for i in range(len(header))]
        for r in table:
            lines.append("  " + "  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip())
    lines.append("")
    n = len(rep["flags"])
    lines.append(f"{n} flagged cell(s):")
    for f in rep["flags"]:
        lines.append(f"  {f['pack']}: T{f['tier']} {f['tier_name']} / {f['lane']} is {f['status'].upper()} ({f['count']})")
    m = rep["mods"]
    lines.append("")
    lines.append(f"mods: {m['total']} in the assignment, {m['placed']} placed in a lane and tier, {m['total'] - m['placed']} unplaced")
    u = m["unplaced"]
    lines.append(f"  unplaced: {u['tier_only']} with a tier but no lane, {u['lane_only']} with a lane but no tier, {u['neither']} with neither")
    d = rep["drift"]
    for key, label in (("not_in_assignment", "in the mods folder but not in the assignment file"), ("not_in_mods", "in the assignment file but not in the mods folder")):
        if d[key]:
            lines.append(f"drift: {len(d[key])} {label}: {', '.join(d[key])}")
    for prob in rep["problems"]:
        lines.append(f"problem: {prob}")
    return "\n".join(lines)


def run(milestones_path: str, assignment_path: str, mods_dir: str | None, thin: int, strict: bool, output_format: str) -> int:
    try:
        ms = Milestones.load(milestones_path)
        asg = Assignment.load(assignment_path)
    except FileNotFoundError as e:
        print(f"error: not found: {e.filename}", file=sys.stderr)
        return 2
    except (ValueError, AssignmentError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if mods_dir is not None and not Path(mods_dir).is_dir():
        print(f"error: mods dir not found: {mods_dir}", file=sys.stderr)
        return 2
    try:
        rep = coverage(ms, asg, thin, mod_slugs(mods_dir) if mods_dir else None)
    except AssignmentError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if output_format == "json":
        print(json.dumps(rep, indent=2))
    else:
        print(render_text(rep))
    bad = rep["problems"] or rep["drift"]["not_in_assignment"] or rep["drift"]["not_in_mods"]
    if bad:
        return 1
    return 1 if strict and rep["flags"] else 0
