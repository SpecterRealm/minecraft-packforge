"""candidates command: database mods not in the pack, ranked by the grid cells they could fill."""
from __future__ import annotations

import http.client
import json
import subprocess
import sys
from pathlib import Path

from ..candidates import (
    NOT_CHECKED, Fetch, Run, build_report, curseforge_check, flagged_lanes, http_fetch, installed_keys, modrinth_check,
    pack_versions, parse_database, subprocess_run,
)
from ..lanes import Assignment, AssignmentError, coverage, mod_slugs
from ..tiers import Milestones

def default_lane_map() -> Path:
    """cp-verdant tools/series/candidate-lanes.json (pack data, stays in cp-verdant)."""
    try:
        from ..verdant import verdant_root
    except ImportError:  # pragma: no cover
        from verdant import verdant_root  # type: ignore[no-redef]
    return verdant_root() / "tools" / "series" / "candidate-lanes.json"


def render_text(rep: dict) -> str:
    lines = [f"candidates for {rep['pack']}: {len(rep['candidates'])} database mods that are not in the pack",
             "ranked by the empty (2) and thin (1) cells of their lane in the pack's grid; no lane means the section has no rule in the lane map"]
    if rep["availability"]:
        lines.append(f"availability: CurseForge (packwiz) and Modrinth checked for {rep['availability']} candidates")
    for c in rep["candidates"]:
        lane = c["lane"] or "no lane"
        fills = f"; fills {', '.join(c['fills'])}" if c["fills"] else ""
        lines.append(f"- {c['name']} [{lane}, score {c['score']}] ({c['section']}){fills}")
        if "modrinth" in c:
            cf, m = c["curseforge"], c["modrinth"]
            lines.append(f"    CurseForge: {cf['status']}" + (f" {cf['detail']}" if cf.get("detail") else "")
                         + f"; Modrinth: {m['status']}" + (f" {m['detail']}" if m.get("detail") else ""))
    return "\n".join(lines)


def run(database: str, mods_dir: str, milestones: str, assignment: str, lane_map: str | None, thin: int,
        availability: bool, output_format: str, fetch: Fetch | None = None, run_cmd: Run | None = None,
        packwiz: str = "packwiz") -> int:
    try:
        ms = Milestones.load(milestones)
        asg = Assignment.load(assignment)
        text = Path(database).read_text(encoding="utf-8")
        lmap = json.loads(Path(lane_map or default_lane_map()).read_text(encoding="utf-8"))["rules"]
    except FileNotFoundError as e:
        print(f"error: not found: {e.filename}", file=sys.stderr)
        return 2
    except (ValueError, KeyError, AssignmentError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if not Path(mods_dir).is_dir():
        print(f"error: mods dir not found: {mods_dir}", file=sys.stderr)
        return 2
    try:
        cov = coverage(ms, asg, thin, mod_slugs(mods_dir))
    except AssignmentError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    pack = ms.data.get("pack", "liminal")
    ids = {ln["id"] for ln in ms.lanes}
    bad = [r["lane"] for r in lmap if r["lane"] not in ids]
    if bad:
        print(f"error: lane map names lanes not in the grid: {', '.join(sorted(set(bad)))}", file=sys.stderr)
        return 2
    cands = build_report(parse_database(text), installed_keys(mods_dir, asg.data), lmap, flagged_lanes(cov, pack))
    checked = 0
    if availability:
        pack_toml = Path(mods_dir).resolve().parent / "pack.toml"
        try:
            pv = pack_versions(pack_toml)
        except FileNotFoundError:
            print(f"error: --availability needs the pack's pack.toml next to the mods dir: {pack_toml}", file=sys.stderr)
            return 2
        f = fetch or http_fetch
        r = run_cmd or subprocess_run
        packwiz_missing = False
        for c in cands:
            if packwiz_missing:
                c["curseforge"] = {"status": NOT_CHECKED, "detail": f"{packwiz} not found"}
            else:
                try:
                    c["curseforge"] = curseforge_check(c, pv, r, packwiz)
                except FileNotFoundError:
                    packwiz_missing = True
                    c["curseforge"] = {"status": NOT_CHECKED, "detail": f"{packwiz} not found"}
                except (OSError, subprocess.SubprocessError, ValueError) as e:
                    c["curseforge"] = {"status": "error", "detail": str(e)}
            try:
                c["modrinth"] = modrinth_check(c, f)
            except (OSError, ValueError, http.client.HTTPException) as e:
                c["modrinth"] = {"status": "error", "detail": str(e)}
            checked += 1
    rep = {"pack": pack, "candidates": cands, "availability": checked}
    print(json.dumps(rep, indent=2) if output_format == "json" else render_text(rep))
    return 0
