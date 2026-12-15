"""Mods under review: what a headless run captured about a mod that is not in the pack, and where it would land in it.

A review mod's items, recipes and tags come from the newest headless run that loaded it. Its layer in this pack is
estimated from its recipes: one more than the latest ingredient, using the pack's own layers for the pack's items."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from layering.depth import ingredient_slots, outputs


def _data(run: Path, name: str) -> dict:
    try:
        return json.loads((run / f"{name}.json").read_text(encoding="utf-8")).get("data", {})
    except (OSError, ValueError):
        return {}


def find_run(mod: str, headless: Path) -> Path | None:
    """The newest run whose items include this mod's."""
    runs = sorted((p for p in Path(headless).glob("*/items.json")), key=lambda p: p.stat().st_mtime, reverse=True)
    for f in runs:
        try:
            if f'"{mod}:' in f.read_text(encoding="utf-8"):
                return f.parent
        except OSError:
            continue
    return None


def load(mod: str, headless: Path) -> dict | None:
    """{run, items: [capture entries], recipes: {id: recipe} made by or for the mod, tags, blocks} or None."""
    run = find_run(mod, headless)
    if run is None:
        return None
    items = [i for i in _data(run, "items").get("items", []) if i["id"].startswith(mod + ":")]
    ids = {i["id"] for i in items}
    recipes = {rid: r for rid, r in (_data(run, "recipes").get("recipes") or {}).items()
               if rid.startswith(mod + ":") or any(o in ids for o in outputs(r))}
    return {"run": run.name, "items": items, "recipes": recipes, "tags": _data(run, "tags"),
            "blocks": {b["id"]: b for b in _data(run, "blocks").get("blocks", []) if b["id"] in ids}}


def layers(recipes: dict, pack_layer: dict, item_tags: dict, rounds: int = 30) -> dict[str, int]:
    """{item: layer} for the outputs of ``recipes``: one more than the latest ingredient (pack layers for pack items)."""
    known = dict(pack_layer)
    out: dict[str, int] = {}
    todo = [(outputs(r), ingredient_slots(r, item_tags)) for r in recipes.values()]
    for _ in range(rounds):
        moved = False
        for outs, slots in todo:
            best = []
            for alts in slots:
                ls = [known[a] for a in alts if a in known]
                if not ls:
                    best = None
                    break
                best.append(min(ls))
            if best is None:
                continue
            lv = (max(best) if best else 0) + 1
            for o in outs:
                if o not in pack_layer and (o not in out or lv < out[o]):
                    out[o] = known[o] = lv
                    moved = True
        if not moved:
            break
    return out


def links(recipes: dict, mod: str, pack_mods: set, item_tags: dict) -> list[tuple[str, int]]:
    """Pack mods whose items its recipes use, with counts: the first sign of how it would tie into the pack."""
    c: Counter = Counter()
    for r in recipes.values():
        for alts in ingredient_slots(r, item_tags):
            ns = {a.split(":")[0] for a in alts if ":" in a}
            for m in ns & pack_mods - {mod, "minecraft"}:
                c[m] += 1
    return c.most_common(15)
