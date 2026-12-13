"""layers command: capability layers from hand-collected items up."""
from __future__ import annotations

import json
import sys

from ..graph import SnapshotGraph
from ..layers import Stations, compute_layers, explain, load_cuts


def _capability(c: dict) -> str:
    if c["kind"] == "tool":
        return f"tool {c['level']} ({c['item']})"
    return f"station {c['item']} (opens {', '.join(c['opens'])})"


def _explain_text(e: dict) -> list[str]:
    tier = f", tier {e['tier']}" if e.get("tier") else ""
    lines = [f"{e['item']}: layer {e['layer']}{tier}"]
    if e["via"] == "block":
        tool = f"with a {e['tool']} pickaxe ({e['tool_item']}, layer {e['tool_layer']})" if e["tool"] else "by hand"
        lines.append(f"  mined from {e['block']} {tool}")
    else:
        lines.append(f"  recipe {e['recipe']} ({e['type']})")
        if e["station"]:
            lines.append(f"  station {e['station_item']} (layer {e['station_layer']})")
        else:
            lines.append("  no station (2x2 or a type that needs none)")
        for i in e["inputs"]:
            lines.append(f"  input {i['item']} (layer {i['layer']})")
    return lines


def run(snapshot_path: str, stations_path: str | None, milestones_path: str | None, item: str | None,
        sample: int, output_format: str) -> int:
    try:
        g = SnapshotGraph.from_path(snapshot_path)
        stations = Stations.load(stations_path)
        cuts = load_cuts(milestones_path) if milestones_path else []
    except FileNotFoundError as e:
        print(f"error: not found: {e.filename}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    rep = compute_layers(g, stations, cuts, sample)

    if item:
        e = explain(rep, item)
        if e is None:
            known = item in g.items
            print(f"{item}: {'unreachable' if known else 'not in the snapshot'}", file=sys.stderr)
            return 1
        print(json.dumps(e, indent=2) if output_format == "json" else "\n".join(_explain_text(e)))
        return 0

    if output_format == "json":
        print(json.dumps({k: v for k, v in rep.items() if k != "why"}, indent=2))
        return 0

    reached = len(rep["items"])
    print(f"layers: {rep['pack'] or snapshot_path}: {reached} items reached in {len(rep['layers'])} layers, "
          f"{len(rep['unreachable'])} unreachable")
    for layer in rep["layers"]:
        tier = f" [{layer['tier']}]" if layer["tier"] else ""
        print(f"layer {layer['layer']}{tier}: {layer['count']} items")
        for c in layer["capabilities"]:
            print(f"  + {_capability(c)}")
        if layer["sample"]:
            more = f", ... {layer['count'] - len(layer['sample'])} more" if layer["count"] > len(layer["sample"]) else ""
            print(f"  e.g. {', '.join(layer['sample'])}{more}")
    if rep["unreachable"]:
        shown = rep["unreachable"][:sample]
        more = f", ... {len(rep['unreachable']) - len(shown)} more" if len(rep["unreachable"]) > len(shown) else ""
        print(f"unreachable: {len(rep['unreachable'])}: {', '.join(shown)}{more}")
    if rep["unmapped_types"]:
        print("recipe types with no station mapping (recipes not used):")
        for t, n in rep["unmapped_types"].items():
            print(f"  {n:6d}  {t}")
    if rep["unreadable_recipes"]:
        print("recipes with no readable ingredients (not used):")
        for t, n in rep["unreadable_recipes"].items():
            print(f"  {n:6d}  {t}")
    return 0
