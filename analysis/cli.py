"""Entry point: python3 -m analysis <command> [args]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _make_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="analysis",
        description="Colony Protocol item graph analysis",
    )
    p.add_argument("--json", action="store_true", help="output as JSON")
    sub = p.add_subparsers(dest="command", required=True)

    # orphans
    po = sub.add_parser("orphans", help="list items with no recipe output and no loot source")
    po.add_argument("snapshot", help="path to schema 3 snapshot JSON")
    po.add_argument(
        "--start", metavar="ITEM_ID", action="append", default=[],
        help="item ids considered obtainable from the start (repeatable)",
    )

    # trace
    pt = sub.add_parser("trace", help="trace an item back to raw sources")
    pt.add_argument("snapshot", help="path to schema 3 snapshot JSON")
    pt.add_argument("item", help="item id to trace (e.g. minecraft:iron_ingot)")

    # tiers propose
    pp = sub.add_parser("tiers-propose", help="suggest tier milestones from the item graph layers")
    pp.add_argument("snapshot", help="path to schema 3 snapshot JSON")
    pp.add_argument("--pack", default="pack", help="pack name for the milestones file")
    pp.add_argument("--out", help="write the milestones file here")
    pp.add_argument("--bands", type=int, default=4, help="number of depth bands (default 4)")
    pp.add_argument("--per-band", type=int, default=5, help="milestones per band (default 5)")

    # tier-violations
    pv = sub.add_parser("tier-violations", help="flag quests whose items need a later tier than their chapter")
    pv.add_argument("snapshot", help="path to schema 3 snapshot JSON")
    pv.add_argument("milestones", help="per-pack milestones JSON")
    pv.add_argument("chapters", help="FTB Quests chapters directory")

    # coverage
    pc = sub.add_parser("coverage", help="print each pack's tier x lane grid with empty and thin cells flagged")
    pc.add_argument("milestones", help="per-pack milestones JSON (a tier x lane grid)")
    pc.add_argument("assignment", help="mod assignment JSON (cp-verdant tools/series/mod-assignment.json)")
    pc.add_argument("--mods-dir", help="the pack's mods folder; reports mods missing from or extra in the assignment")
    pc.add_argument("--thin", type=int, default=3, help="a cell with fewer than this many entries is THIN (default 3)")
    pc.add_argument("--strict", action="store_true", help="exit 1 when any cell is flagged (default: only on drift or bad data)")

    # mod-edges
    pm = sub.add_parser("mod-edges", help="integration edges in and out of each mod (CP-507)")
    pm.add_argument("snapshot", help="path to schema 3 snapshot JSON")
    pm.add_argument("--mod", action="append", default=[], metavar="NAMESPACE",
                    help="mod namespace to detail, with a pair table when several (repeatable)")
    pm.add_argument("--top", type=int, default=10, help="partners shown per mod in text output (default 10)")

    # candidates
    pd = sub.add_parser("candidates", help="list database mods that are not in the pack, ranked by the empty and thin grid cells they could fill")
    pd.add_argument("database", help="the mod database Markdown (tables with Mod, CurseForge, P1 to P3 columns)")
    pd.add_argument("mods_dir", help="the pack's mods folder")
    pd.add_argument("--milestones", required=True, help="per-pack milestones JSON (a tier x lane grid)")
    pd.add_argument("--assignment", required=True, help="mod assignment JSON (cp-verdant tools/series/mod-assignment.json)")
    pd.add_argument("--lane-map", help="section to lane rules (default $CP_VERDANT_ROOT/tools/series/candidate-lanes.json)")
    pd.add_argument("--thin", type=int, default=3, help="a cell with fewer than this many entries is THIN (default 3)")
    pd.add_argument("--availability", action="store_true", help="look each candidate up on CurseForge (packwiz curseforge add in a scratch pack with the pack's versions) and on Modrinth (1.21.1 NeoForge)")
    pd.add_argument("--packwiz", default="packwiz", help="packwiz binary for the CurseForge lookup (default: packwiz on PATH)")

    # purpose
    pu = sub.add_parser("purpose", help="one row per captured item with a rule-based purpose; writes purpose.csv and purpose-summary.md")
    pu.add_argument("snapshot", nargs="?", default="packs/liminal/capture/current.json", help="path to schema 3 snapshot JSON (default packs/liminal/capture/current.json, relative to the current directory: run from the cp-verdant root)")
    pu.add_argument("--rules", help="rules file (default analysis/purpose_rules.json)")
    pu.add_argument("--out", help="output folder (default: beside the snapshot)")

    # load-report
    pl = sub.add_parser("load-report", help="startup time, errors and warnings per mod from a session's latest.log (CP-535)")
    pl.add_argument("--file", action="append", default=[], metavar="LATEST_LOG", help="a latest.log (repeatable; several are compared)")
    pl.add_argument("--loki-url", help="Loki base URL; reads job=mac source=prism with GET query_range only")
    pl.add_argument("--pack", default="liminal", help="pack label for the Loki query (default liminal)")
    pl.add_argument("--session", action="append", default=[], help="session label to fetch from Loki, e.g. 20261211T215616 (repeatable)")
    pl.add_argument("--assignment", help="cp-verdant tools/series/mod-assignment.json, to name rows by mod id so they join with the purpose table")
    pl.add_argument("--top", type=int, default=25, help="rows shown (default 25)")

    # layers
    py = sub.add_parser("layers", help="capability layers from hand-collected items up: stations and tool levels open each next layer")
    py.add_argument("snapshot", help="path to schema 3 snapshot JSON")
    py.add_argument("--stations", help="recipe type to station map (default analysis/stations.json)")
    py.add_argument("--milestones", help="per-pack milestones JSON; its optional cuts assign tiers to layers")
    py.add_argument("--item", metavar="ITEM_ID", help="explain why one item is in its layer")
    py.add_argument("--sample", type=int, default=8, help="sample items shown per layer (default 8)")
    py.add_argument("--json", dest="layers_json", action="store_true", help="output as JSON")

    return p


def main(argv: list[str] | None = None) -> int:
    p = _make_parser()
    args = p.parse_args(argv)
    fmt = "json" if args.json else "text"

    if args.command == "orphans":
        from .commands.orphans import run
        return run(args.snapshot, set(args.start), fmt)

    if args.command == "trace":
        from .commands.trace import run
        return run(args.snapshot, args.item, fmt)

    if args.command == "tiers-propose":
        from .commands.tiers import run_propose
        return run_propose(args.snapshot, args.pack, args.out, args.bands, args.per_band, fmt)

    if args.command == "tier-violations":
        from .commands.tiers import run_violations
        return run_violations(args.snapshot, args.milestones, args.chapters, fmt)

    if args.command == "coverage":
        from .commands.coverage import run as run_coverage
        return run_coverage(args.milestones, args.assignment, args.mods_dir, args.thin, args.strict, fmt)

    if args.command == "mod-edges":
        from .commands.mod_edges import run as run_mod_edges
        return run_mod_edges(args.snapshot, args.mod, args.top, fmt)

    if args.command == "candidates":
        from .commands.candidates import run as run_candidates
        return run_candidates(args.database, args.mods_dir, args.milestones, args.assignment, args.lane_map, args.thin, args.availability, fmt,
                              packwiz=args.packwiz)

    if args.command == "purpose":
        from .commands.purpose import run as run_purpose
        return run_purpose(args.snapshot, args.rules, args.out, fmt)

    if args.command == "load-report":
        from .commands.load_report import run as run_load_report
        return run_load_report(args.file, args.loki_url, args.pack, args.session, args.assignment, args.top, fmt)

    if args.command == "layers":
        from .commands.layers import run as run_layers
        return run_layers(args.snapshot, args.stations, args.milestones, args.item, args.sample,
                          "json" if args.layers_json else fmt)

    p.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
