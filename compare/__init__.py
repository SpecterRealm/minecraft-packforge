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


def merge(auto: dict | None, hand: dict | None) -> dict:
    """Hand-entered values win over what the data gives; each field on its own."""
    a, h = auto or {}, hand or {}
    out = {"output": _num(h.get("output")) if _num(h.get("output")) is not None else a.get("output"),
           "unit": h.get("unit") or a.get("unit") or "", "system": h.get("system") or a.get("system") or "",
           "note": h.get("note", "")}
    out["source"] = "hand" if _num(h.get("output")) is not None else (a.get("source") or "")
    return out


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

def order(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: (r["layer"] is None, r["layer"] or 0, (r["system"], r["unit"]), r["output"] or 0, r["name"]))
