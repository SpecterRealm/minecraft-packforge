"""Recipes that mods build in code, as the game mod's jei.json recorded them, turned into recipes the depth calculation reads.

Each one becomes {"type": <JEI category>, ingredients: [...], results: [...]}; its machine comes from the category's catalysts
through StationMap, like any other recipe type. Categories that take things apart or only describe items (anvil repairs,
fuel values, uncrafting, information pages) are left out, since they would give every item a cheaper false route.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

SKIP = re.compile(r"(^|[:/])(anvil|grindstone|fuel|compostable|information|uncrafting|aspect_from_stacks|knowledge|"
                  r"salvag|disassembl|deconstruct|decompos|recycl|repair|arcane_anvil|brewing|plugin)", re.I)


def _slot(alts: list, items: set):
    out = []
    for a in alts:
        if a.startswith("?"):
            continue
        if ":" in a and a.split(":", 1)[0] in ("fluid", "chemical", "gas", "slurry", "infuse", "pigment") and a.count(":") >= 2:
            kind, rest = a.split(":", 1)
            out.append({"fluid": rest} if kind == "fluid" else {"item": a})
        elif a in items:
            out.append({"item": a})
    return out


def runtime_recipes(path: Path | None, items: set) -> list[dict]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8")).get("data", {}) if path else {}
    except (OSError, ValueError):
        return []
    out = []
    for r in data.get("runtime", []):
        cat = r.get("category", "")
        if not cat or SKIP.search(cat):
            continue
        ins = [s for s in (_slot(x, items) for x in r.get("inputs", [])) if s]
        outs = [s[0] for s in (_slot(x[:1], items) for x in r.get("outputs", [])) if s]
        if ins and outs:
            out.append({"type": cat, "ingredients": ins, "results": [{"id": o.get("item") or "fluid:" + o["fluid"]} for o in outs]})
    return out
