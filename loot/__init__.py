"""Where items drop, from the game mod's loot.json (every loot table as loaded, after datapacks and scripts).

index(tables) -> {item: [{"table", "kind", "source", "chance", "min", "max", "note"}]}
  kind    block | entity | chest | other (from the table's type)
  source  the block or mob the table belongs to (ns:name), or the table id for chests and the rest
  chance  0..1, the chance per roll that this entry is what drops (weights, random_chance and the like)
  note    "silk touch", "conditional" or "" ; "self" when a block drops itself
Nested loot_table entries are followed (so a mob that rolls another table shows those items too).
"""
from __future__ import annotations

import json
from pathlib import Path

KINDS = {"minecraft:block": "block", "minecraft:entity": "entity", "minecraft:chest": "chest", "minecraft:fishing": "fishing",
         "minecraft:archaeology": "archaeology", "minecraft:gift": "gift", "minecraft:barter": "barter"}


def _num(v, default=1.0) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dict):
        if "min" in v and "max" in v:
            return (_num(v["min"]) + _num(v["max"])) / 2
        if "value" in v:
            return _num(v["value"])
    return default


def _range(v) -> tuple[float, float]:
    if isinstance(v, (int, float)):
        return float(v), float(v)
    if isinstance(v, dict) and "min" in v and "max" in v:
        return _num(v["min"]), _num(v["max"])
    if isinstance(v, dict) and "value" in v:
        return _range(v["value"])
    return 1.0, 1.0


def _conditions(conds) -> tuple[float, str]:
    chance, note = 1.0, ""
    for c in conds or []:
        t = c.get("condition", "")
        if t == "minecraft:random_chance":
            chance *= _num(c.get("chance"), 1.0)
        elif t == "minecraft:random_chance_with_enchanted_bonus":
            chance *= _num(c.get("unenchanted_chance"), 1.0)
        elif t == "minecraft:table_bonus":
            ch = c.get("chances") or [1.0]
            chance *= float(ch[0])
        elif t == "minecraft:match_tool" and "silk_touch" in json.dumps(c):
            note = "silk touch"
        elif t in ("minecraft:survives_explosion",):
            pass
        elif t == "minecraft:inverted" and "silk_touch" in json.dumps(c):
            pass
        else:
            note = note or "conditional"
    return chance, note


def _count(functions) -> tuple[float, float]:
    lo, hi = 1.0, 1.0
    for f in functions or []:
        if f.get("function") == "minecraft:set_count":
            lo, hi = _range(f.get("count"))
    return lo, hi


def _walk(entries, base: float, note: str, tables: dict, out: list, depth: int, exclusive: bool = False):
    # exclusive: the entries are the ways one thing can drop (alternatives, group), so none of them shares a roll with the others
    weights = [1.0 if exclusive else max(_num(e.get("weight"), 1.0), 0.0) for e in entries]
    total = sum(weights) or 1.0
    for e, w in zip(entries, weights):
        c, n = _conditions(e.get("conditions"))
        kind = e.get("type", "")
        if kind in ("minecraft:alternatives", "minecraft:group", "minecraft:sequence"):
            share = base * c
            _walk(e.get("children", []), share, n or note, tables, out, depth, True)      # each child is a way it can drop
            continue
        share = base * c * (1.0 if exclusive else w / total)
        lo, hi = _count(e.get("functions"))
        if kind == "minecraft:item" and e.get("name"):
            out.append((e["name"], share, lo, hi, n or note))
        elif kind == "minecraft:loot_table" and depth < 3:
            ref = e.get("value")
            sub = tables.get(ref) if isinstance(ref, str) else None
            if sub:
                for item, ch, l2, h2, nn in _table_items(sub, tables, depth + 1):
                    out.append((item, share * ch, l2 * lo, h2 * hi, n or nn or note))
        elif kind == "minecraft:tag" and e.get("name"):
            out.append(("#" + e["name"], share, lo, hi, n or note))


def _table_items(table: dict, tables: dict, depth: int = 0) -> list:
    out: list = []
    for pool in table.get("pools", []):
        pc, pn = _conditions(pool.get("conditions"))
        rolls = _num(pool.get("rolls"), 1.0)
        entries = pool.get("entries", [])
        if not entries:
            continue
        # chance that an entry is what one roll gives; several rolls make it that much likelier (capped at 1)
        tmp: list = []
        _walk(entries, pc, pn, tables, tmp, depth)
        out.extend((i, min(ch * max(rolls, 1.0), 1.0), lo, hi, n) for i, ch, lo, hi, n in tmp)
    return out


def _source(table_id: str, ttype: str) -> tuple[str, str]:
    kind = KINDS.get(ttype, "other")
    ns, _, path = table_id.partition(":")
    head, _, rest = path.partition("/")
    if kind == "block" and head == "blocks" and rest:
        return kind, f"{ns}:{rest}"
    if kind == "entity" and head == "entities" and rest:
        return kind, f"{ns}:{rest}"
    if kind == "other" and head == "chests":
        return "chest", table_id
    return kind, table_id


def index(tables: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for tid, t in tables.items():
        try:
            kind, source = _source(tid, t.get("type", ""))
            for item, ch, lo, hi, note in _table_items(t, tables):
                if item.startswith("#") or ch <= 0:
                    continue
                n = "self" if kind == "block" and item == source else note
                out.setdefault(item, []).append({"table": tid, "kind": kind, "source": source, "chance": round(ch, 4),
                                                 "min": lo, "max": hi, "note": n})
        except (AttributeError, TypeError, ValueError):
            continue
    return out


def load(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("data", {}).get("tables", {})
    except (OSError, ValueError):
        return {}


def natural(entries: list[dict]) -> list[dict]:
    """Drops that make a new item: not a block dropping itself, not a silk-touch copy."""
    return [e for e in entries if e["note"] not in ("self", "silk touch")]
