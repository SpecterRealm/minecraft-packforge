"""mod-edges command: integration edges in and out of each mod (CP-507).

For every mod namespace the command counts

* recipes it owns (recipe id namespace or recipe type namespace),
* edges in: its recipes that use other mods' items, by partner mod,
* edges out: other mods' recipes that use its items, by partner mod,
* shared c: item tags it participates in (tags holding items from another mod),
* loot tables it owns.

One recipe counts once per (owner, partner) pair, however many ingredients it
takes from the partner. A recipe owned by two namespaces (id ``kubejs:``, type
``mekanism:``) counts for both. Tag ingredients resolve through the snapshot's
item tags; a partner reached only through a tag also counts in ``via_tag``.
Vanilla (``minecraft``) is left out of the partner rankings and shows as a
count on each mod's summary line.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from typing import Any

from ..graph import SnapshotGraph

VANILLA = "minecraft"

# Keys that hold what a recipe makes; never read as ingredients. Mods name
# outputs freely (item_outputs, main_output, fluidOutputs), so any key whose
# lowercased name contains "output" or "result" counts too.
_RESULT_KEYS = frozenset({"byproduct", "byproducts", "secondary"})
# Keys whose bare strings are item ids (shapeless lists, smithing parts, ...).
# Any key whose lowercased name contains "input" or "ingredient" also counts.
_INGREDIENT_KEYS = frozenset({
    "key", "base", "addition", "template", "catalyst", "fuel", "pattern_items",
    "items",  # Modern Industrialization item_inputs: {"items": "<id>"}
})
# Keys that hold bookkeeping text, not ingredients. "components" is item data
# (NBT): its ids name entities or effects, not consumed items.
_SKIP_KEYS = frozenset({
    "type", "group", "category", "pattern", "conditions", "neoforge:conditions", "components",
})


def _is_result_key(k: str) -> bool:
    low = k.lower()
    return k in _RESULT_KEYS or "output" in low or "result" in low


def _is_ingredient_key(k: str) -> bool:
    low = k.lower()
    return k in _INGREDIENT_KEYS or "input" in low or "ingredient" in low


def _ns(ident: str) -> str:
    return ident.split(":", 1)[0] if ":" in ident else VANILLA


def _clean(ident: str) -> str:
    return ident[1:] if ident.startswith("#") else ident


def recipe_refs(recipe: Any) -> tuple[set[str], set[str]]:
    """Return (item/fluid ids, tag ids) a recipe consumes. Results are skipped."""
    items: set[str] = set()
    tags: set[str] = set()

    def walk(v: Any, in_ingredient: bool) -> None:
        if isinstance(v, str):
            if in_ingredient and ":" in v:
                (tags if v.startswith("#") else items).add(_clean(v))
        elif isinstance(v, list):
            for e in v:
                walk(e, in_ingredient)
        elif isinstance(v, dict):
            for k in ("item", "fluid"):
                if isinstance(v.get(k), str):
                    items.add(_clean(v[k]))
            for k in ("tag", "fluid_tag"):
                if isinstance(v.get(k), str):
                    tags.add(_clean(v[k]))
            if in_ingredient and isinstance(v.get("id"), str) and ":" in v["id"]:
                items.add(_clean(v["id"]))
            for k, sub in v.items():
                if _is_result_key(k) or k in _SKIP_KEYS or k in ("item", "fluid", "tag", "fluid_tag"):
                    continue
                walk(sub, in_ingredient or _is_ingredient_key(k))

    if isinstance(recipe, dict):
        walk(recipe, False)
    return items, tags


def _tag_namespaces(tag_members: dict[str, list[str]]) -> dict[str, frozenset[str]]:
    """Tag id -> set of namespaces among its members (nested #tags followed).

    Not SnapshotGraph.tag_members: that one does not follow nested #tags and
    falls back to name guesses for tags the dump lacks, which would invent
    partners here. Only tags the snapshot actually holds count as edges.
    """
    cache: dict[str, frozenset[str]] = {}

    def resolve(tag: str, seen: frozenset[str]) -> frozenset[str]:
        if tag in cache:
            return cache[tag]
        out: set[str] = set()
        for m in tag_members.get(tag, []):
            if m.startswith("#"):
                nested = _clean(m)
                if nested not in seen:
                    out |= resolve(nested, seen | {tag})
            else:
                out.add(_ns(m))
        cache[tag] = frozenset(out)
        return cache[tag]

    return {t: resolve(t, frozenset()) for t in tag_members}


def compute(g: SnapshotGraph) -> dict[str, Any]:
    """Build per-mod edge data from the snapshot. Pure; no printing."""
    raw_tags: dict[str, list[str]] = {_clean(k): v for k, v in g.item_tags.items()}
    tag_ns = _tag_namespaces(raw_tags)

    owned: dict[str, int] = defaultdict(int)
    edges_in: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    edges_out: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    via_tag_in: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    vanilla_in: dict[str, int] = defaultdict(int)

    for rid, recipe in g.recipes.items():
        owners = {_ns(rid)}
        rtype = recipe.get("type") if isinstance(recipe, dict) else None
        if isinstance(rtype, str):
            owners.add(_ns(rtype))
        items, tags = recipe_refs(recipe)
        direct = {_ns(i) for i in items}
        tagged: set[str] = set()
        for t in tags:
            tagged |= tag_ns.get(t, frozenset())
        for o in owners:
            owned[o] += 1
            if VANILLA in (direct | tagged) and o != VANILLA:
                vanilla_in[o] += 1
            for p in (direct | tagged) - {o, VANILLA}:
                edges_in[o][p] += 1
                edges_out[p][o] += 1
                if p not in direct:
                    via_tag_in[o][p] += 1

    # Shared c: tags: a tag counts for a mod when another mod also has members.
    shared_tags: dict[str, dict[str, Any]] = defaultdict(lambda: {"tags": [], "partners": defaultdict(int)})
    for tag, nss in tag_ns.items():
        if _ns(tag) != "c" or len(nss) < 2:
            continue
        for m in nss:
            shared_tags[m]["tags"].append(tag)
            for p in nss - {m}:
                shared_tags[m]["partners"][p] += 1

    loot: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for kind, tables in g.sources.items():
        if isinstance(tables, dict):
            for tid in tables:
                loot[_ns(tid)][kind] += 1

    mods = set(owned) | set(shared_tags) | set(loot) | set(edges_out)
    out: dict[str, Any] = {}
    for m in sorted(mods):
        out[m] = {
            "recipes_owned": owned.get(m, 0),
            "edges_in": dict(sorted(edges_in[m].items(), key=lambda kv: (-kv[1], kv[0]))) if m in edges_in else {},
            "edges_out": dict(sorted(edges_out[m].items(), key=lambda kv: (-kv[1], kv[0]))) if m in edges_out else {},
            "in_via_tag": dict(via_tag_in[m]) if m in via_tag_in else {},
            "vanilla_in": vanilla_in.get(m, 0),
            "shared_tags": sorted(shared_tags[m]["tags"]) if m in shared_tags else [],
            "shared_tag_partners": (
                dict(sorted(shared_tags[m]["partners"].items(), key=lambda kv: (-kv[1], kv[0])))
                if m in shared_tags else {}
            ),
            "loot_tables": sum(loot[m].values()) if m in loot else 0,
            "loot_by_kind": dict(sorted(loot[m].items())) if m in loot else {},
        }
    return out


def pair_table(data: dict[str, Any], mods: list[str]) -> list[dict[str, Any]]:
    """One row per ordered pair in ``mods``: recipes of A using B, and shared c: tags."""
    rows = []
    for a in mods:
        for b in mods:
            if a == b:
                continue
            da = data.get(a, {})
            rows.append({
                "from": a,
                "to": b,
                "recipes_using": da.get("edges_in", {}).get(b, 0),
                "via_tag": da.get("in_via_tag", {}).get(b, 0),
                "shared_tags": da.get("shared_tag_partners", {}).get(b, 0),
            })
    return rows


def _top(d: dict[str, int], n: int, skip: set[str]) -> list[tuple[str, int]]:
    return [(k, v) for k, v in d.items() if k not in skip][:n]


def _summary(m: str, d: dict[str, Any]) -> str:
    return (
        f"{m}: {d['recipes_owned']} recipes owned, "
        f"in from {len(set(d['edges_in']) - {VANILLA})} mods, "
        f"out to {len(set(d['edges_out']) - {VANILLA})} mods, "
        f"{len(d['shared_tags'])} shared c: tags, {d['loot_tables']} loot tables, "
        f"{d['vanilla_in']} recipes use vanilla"
    )


def _fmt(pairs: list[tuple[str, int]]) -> str:
    return ", ".join(f"{k} {v}" for k, v in pairs) or "none"


def run(
    snapshot_path: str,
    mods: list[str],
    top: int = 10,
    output_format: str = "text",
) -> int:
    """Print edges; return 0 ok, 1 when a requested mod is absent, 2 on a missing snapshot."""
    try:
        g = SnapshotGraph.from_path(snapshot_path)
    except FileNotFoundError:
        print(f"error: snapshot not found: {snapshot_path}", file=sys.stderr)
        return 2

    data = compute(g)
    skip = {VANILLA}
    missing = [m for m in mods if m not in data]
    selected = mods if mods else sorted((m for m in data if m != VANILLA), key=lambda m: (-data[m]["recipes_owned"], m))

    if output_format == "json":
        payload: dict[str, Any] = {"mods": {m: data[m] for m in (selected if mods else sorted(data)) if m in data}}
        if mods:
            payload["pairs"] = pair_table(data, [m for m in mods if m in data])
        if missing:
            payload["missing"] = missing
        print(json.dumps(payload, indent=2))
        return 1 if missing else 0

    if missing:
        print("not in snapshot: " + ", ".join(missing), file=sys.stderr)

    if not mods:
        print(f"mod-edges: {len(data)} mods; top {top} by recipes owned, vanilla left out (use --mod for detail, --json for all)")
        print()
        for m in selected[:top]:
            print(_summary(m, data[m]))
        return 0

    found = [m for m in mods if m in data]
    for m in found:
        d = data[m]
        print(_summary(m, d))
        print(f"  in  (uses): {_fmt(_top(d['edges_in'], top, skip))}")
        print(f"  out (used by): {_fmt(_top(d['edges_out'], top, skip))}")
        print(f"  shared tag partners: {_fmt(_top(d['shared_tag_partners'], top, skip))}")
        if d["loot_by_kind"]:
            print(f"  loot tables: {_fmt(list(d['loot_by_kind'].items()))}")
        print()

    if len(found) > 1:
        print("pairs (recipes of FROM that use items of TO / of those, via tag / shared c: tags):")
        for r in pair_table(data, found):
            print(f"  {r['from']} -> {r['to']}: {r['recipes_using']} ({r['via_tag']} via tag) / {r['shared_tags']} tags")
    return 1 if missing else 0
