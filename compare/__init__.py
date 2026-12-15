"""Compare: put the items that do one job side by side (all the cobble generators, all the power generators), ordered by the
layer they arrive at, so ties and tiers that add nothing stand out.

Pure functions. Groups and hand-entered values live in workspace/<pack>/compare.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

SYSTEM_BY_MOD = {"powah": "FE", "oritech": "FE", "ars_mekanica": "FE", "mekanismgenerators": "J", "mekanism": "J",
                 "modern_industrialization": "EU", "extended_industrialization": "EU", "create": "SU", "createcobblestone": "SU",
                 "draconicevolution": "FE", "botania": "mana", "ars_nouveau": "source", "thaumaturge": "vis"}
_MULT = {"": 1, "k": 1e3, "M": 1e6, "G": 1e9}
_TIP = re.compile(r"(?:generates?|output|produces?)[^:\d]*:?\s*([\d.,]+)\s*([kMG]?)\s*(FE|RF|EU|J)\s*/\s*t", re.I)


def from_tooltip(lines: list[str]) -> dict | None:
    """An output per tick that a tooltip states, such as 'Generates: 400 FE/t'."""
    for l in lines:
        m = _TIP.search(l)
        if m:
            unit = m.group(3).upper().replace("RF", "FE")
            return {"output": float(m.group(1).replace(",", "")) * _MULT[m.group(2)], "unit": unit + "/t", "system": unit, "source": "tooltip"}
    return None


def system_of(mod: str) -> str:
    return SYSTEM_BY_MOD.get(mod, "")


def load(path: Path) -> dict:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return {"groups": d.get("groups", []), "values": d.get("values", {})}


def save(path: Path, data: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def merge(auto: dict | None, hand: dict | None, lib: dict | None = None) -> dict:
    """Output, unit and system for a row: this pack's hand-entered value, else the mod library's default, else the data."""
    a, h, l = auto or {}, hand or {}, lib or {}
    if _num(h.get("output")) is not None:
        out, src = _num(h["output"]), "pack"
    elif _num(l.get("output")) is not None:
        out, src = _num(l["output"]), "library"
    else:
        out, src = a.get("output"), a.get("source") or ""
    return {"output": out, "source": src, "unit": h.get("unit") or l.get("unit") or a.get("unit") or "",
            "system": h.get("system") or l.get("system") or a.get("system") or "", "note": h.get("note") or l.get("note") or ""}


def flags(rows: list[dict]) -> None:
    """Mark ties, tiers that add nothing over an earlier one, and big jumps over everything earlier. Edits rows in place.

    Only rows with the same system and unit are compared; a row with no layer or no output gets no flag."""
    for r in rows:
        r["flags"] = []
        if r["layer"] is None or r["output"] is None:
            continue
        same = [o for o in rows if o is not r and o["layer"] is not None and o["output"] is not None
                and (o["system"], o["unit"]) == (r["system"], r["unit"])]
        for o in same:
            if o["layer"] == r["layer"] and o["output"] == r["output"]:
                r["flags"].append({"kind": "tie", "with": o["id"], "text": f"same layer and same output as {o['name']}"})
        earlier = [o for o in same if o["layer"] < r["layer"]]
        best = max(earlier, key=lambda o: o["output"], default=None)
        if best is not None and best["output"] >= r["output"]:
            r["flags"].append({"kind": "no_gain", "with": best["id"], "text": f"no more output than {best['name']}, which arrives earlier"})
        if earlier:
            base = max(o["output"] for o in earlier)
            if base > 0 and r["output"] > 4 * base and (best is None or best["output"] < r["output"]):
                r["flags"].append({"kind": "jump", "with": "", "text": f"{r['output'] / base:.0f}× the best output that arrives earlier"})

def plan_flags(rows: list[dict], plan: list[str]) -> None:
    """Check rows against the order you want players to meet them in. Edits rows in place.

    early: arrives at an earlier layer than something your plan puts before it.
    no_step: something earlier in your plan already makes as much.
    unused: no recipe uses it and something earlier does as much, so it is a candidate to hide."""
    pos = {i: n for n, i in enumerate(plan)}
    planned = sorted((r for r in rows if r["id"] in pos), key=lambda r: pos[r["id"]])
    for j, r in enumerate(planned):
        for o in planned[:j]:
            if o["layer"] is not None and r["layer"] is not None and r["layer"] < o["layer"]:
                r["flags"].append({"kind": "early", "with": o["id"], "text": f"arrives before {o['name']}, which your plan puts first"})
            if (o["system"], o["unit"]) == (r["system"], r["unit"]) and o["output"] is not None and r["output"] is not None \
                    and o["output"] >= r["output"]:
                r["flags"].append({"kind": "no_step", "with": o["id"], "text": f"{o['name']}, earlier in your plan, makes as much"})
    for r in rows:
        if r.get("used_in") == 0 and any(f["kind"] in ("no_gain", "no_step") for f in r["flags"]):
            r["flags"].append({"kind": "unused", "with": "", "text": "no recipe uses it and something earlier does as much: a candidate to hide"})


def order(rows: list[dict], plan: list[str] | None = None) -> list[dict]:
    pos = {i: n for n, i in enumerate(plan or [])}
    return sorted(rows, key=lambda r: (r["id"] not in pos, pos.get(r["id"], 0), r["layer"] is None, r["layer"] or 0,
                                       (r["system"], r["unit"]), r["output"] or 0, r["name"]))


# ---- review: is each step in the plan worth moving to, and on what grounds?
SETUP_RANK = {"self-contained": 0, "adjacent blocks": 1, "piped input": 2, "needs a network": 2, "multiblock": 3}
UPKEEP_RANK = {"passive": 0, "rotation": 1, "power": 1, "fuel": 2, "manual": 3}
LEVELS = {"wooden": 0, "gold": 0, "golden": 0, "stone": 1, "iron": 2, "diamond": 3, "netherite": 4}

# kind -> [(axis, label, +1 when higher is better / -1 when lower is better, tip, (better word, worse word), best tag)]
KINDS = {
    "producer": [
        ("output", "Output", 1, "How much it makes", ("more output", "less output"), "most output"),
        ("space", "Space", -1, "Blocks one working setup takes", ("smaller", "bigger"), "smallest"),
        ("moving", "Moving parts", -1, "Animated parts (more render and server load)", ("no moving parts", "has moving parts"), "no moving parts"),
        ("setup", "Setup", -1, "self-contained → adjacent blocks → piped input or needs a network → multiblock", ("simpler to set up", "harder to set up"), "simplest setup"),
        ("upkeep", "Upkeep", -1, "passive → rotation or power → fuel → manual", ("less to look after", "more to look after"), "set and forget"),
    ],
    "tool": [
        ("level", "Level", 1, "What it can mine: wood/gold → stone → iron → diamond → netherite", ("mines harder blocks", "mines softer blocks"), "mines the most"),
        ("speed", "Speed", 1, "Mining speed", ("faster", "slower"), "fastest"),
        ("durability", "Durability", 1, "Uses before it breaks", ("lasts longer", "wears out sooner"), "lasts longest"),
        ("area", "Area", 1, "Blocks per swing (1, or 9 for 3x3)", ("bigger area", "smaller area"), "biggest area"),
        ("upkeep", "Upkeep", -1, "passive (never breaks) → power (recharge) → manual (repair)", ("less to look after", "more to look after"), "least upkeep"),
    ],
}


def axis_list(kind: str) -> list[dict]:
    return [{"key": k, "label": l, "tip": t} for k, l, _, t, _, _ in KINDS.get(kind, KINDS["producer"])]


def _value(r: dict, key: str):
    if key == "output":
        return r.get("output")
    if key == "space":
        return r.get("footprint")
    if key == "moving":
        return None if r.get("animated") is None else (1 if r["animated"] else 0)
    if key == "setup":
        return SETUP_RANK.get(r.get("setup") or "")
    if key == "upkeep":
        return UPKEEP_RANK.get(r.get("upkeep") or "")
    if key == "level":
        return LEVELS.get(str(r.get("level") or "").lower())
    v = r.get(key)
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def axes(r: dict, kind: str = "producer") -> dict:
    """Each axis as a number where lower is better, or None when unknown."""
    out = {}
    for k, _, sign, *_ in KINDS.get(kind, KINDS["producer"]):
        v = _value(r, k)
        out[k] = None if v is None else -v if sign > 0 else v
    return out


def review(rows: list[dict], plan: list[str], kind: str = "producer") -> None:
    """Add to each row: grade (rank per axis within the group: good, mid, bad), best (what it leads the group on), and notes
    on its place in the plan (level warn or info). Edits rows in place."""
    spec = KINDS.get(kind, KINDS["producer"])
    word = {k: w for k, _, _, _, w, _ in spec}
    tag = {k: t for k, _, _, _, _, t in spec}
    keys = [k for k, *_ in spec]
    ax = {r["id"]: axes(r, kind) for r in rows}
    for r in rows:
        r["grade"], r["best"], r["notes"] = {}, [], []
    for k in keys:
        groups: dict = {}
        for r in rows:
            if ax[r["id"]][k] is not None:
                groups.setdefault((r["system"], r["unit"]) if k == "output" else "", []).append(r)
        for rs in groups.values():
            vals = sorted({ax[r["id"]][k] for r in rs})
            for r in rs:
                v = ax[r["id"]][k]
                r["grade"][k] = "good" if v == vals[0] and len(vals) > 1 else "bad" if v == vals[-1] and len(vals) > 1 else "mid"
                if v == vals[0] and len(vals) > 1:
                    r["best"].append(tag[k])
    pos = {i: n for n, i in enumerate(plan)}
    planned = sorted((r for r in rows if r["id"] in pos), key=lambda r: pos[r["id"]])
    for r in rows:
        r["step"] = pos.get(r["id"])
    for j, r in enumerate(planned):
        for o in planned[:j]:
            same = (o["system"], o["unit"]) == (r["system"], r["unit"])
            known = [k for k in keys if ax[r["id"]][k] is not None and ax[o["id"]][k] is not None and (k != "output" or same)]
            better = [k for k in known if ax[r["id"]][k] < ax[o["id"]][k]]
            worse = [k for k in known if ax[r["id"]][k] > ax[o["id"]][k]]
            if known and not better:
                r["notes"].append({"level": "warn", "with": o["id"], "text": f"No reason to move on from {o['name']}: it is not "
                                   + ", ".join(word[k][0] for k in known) + "."})
            elif better and worse:
                r["notes"].append({"level": "info", "with": o["id"], "text": f"Against {o['name']}: "
                                   + ", ".join(word[k][0] for k in better) + "; but " + ", ".join(word[k][1] for k in worse) + "."})
            if o["layer"] is not None and r["layer"] is not None and r["layer"] < o["layer"]:
                r["notes"].append({"level": "warn", "with": o["id"], "text": f"Players can build it before {o['name']} (layer {r['layer']} vs {o['layer']}). "
                                   "Gate it later if this order matters."})
        if r.get("used_in") == 0 and any(n["level"] == "warn" and n["text"].startswith("No reason") for n in r["notes"]):
            r["notes"].append({"level": "warn", "with": "", "text": "Nothing uses it in a recipe either: a candidate to hide."})
    for r in rows:
        r["missing"] = [k for k in keys if ax[r["id"]][k] is None]
        r["verdict"] = ("warn" if any(n["level"] == "warn" for n in r["notes"]) else "info" if r["notes"] else
                        "ok" if r["step"] is not None else "none")


def tool_stats(tool: dict | None) -> dict:
    """Mining level and speed from the game mod's "tool" export (rules plus probe blocks). Empty when there is none.

    Level comes from what the item can actually harvest: stone → wooden, iron ore → stone, diamond ore → iron,
    obsidian → diamond; a rule that excludes only netherite-tier blocks makes it netherite. Speed is its speed on stone.
    Jobs: what it works on faster than a hand (stone, dirt, wood); more than one makes it a multi-tool (paxel, mattock)."""
    if not tool:
        return {}
    pr = tool.get("probes", {})
    drops = lambda b: bool(pr.get(b, {}).get("drops"))
    level = None
    for block, lvl in (("stone", "wooden"), ("iron_ore", "stone"), ("diamond_ore", "iron"), ("obsidian", "diamond")):
        if drops(block):
            level = lvl
    if level == "diamond" and any(r.get("blocks") == "#minecraft:incorrect_for_netherite_tool" and r.get("drops") is False
                                  for r in tool.get("rules", [])):
        level = "netherite"
    fast = lambda b: (pr.get(b, {}).get("speed") or 0) > 1
    jobs = [j for j, b in (("stone", "stone"), ("dirt", "dirt"), ("wood", "oak_log")) if fast(b) or (j == "stone" and drops(b))]
    out = {"level": level, "jobs": jobs}
    s = pr.get("stone", {}).get("speed")
    if isinstance(s, (int, float)) and s > 0 and (s > 1 or drops("stone")):   # 0: an empty battery or an example item
        out["speed"] = s
    return out
