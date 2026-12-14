"""Key bindings from the game mod's keybindings.json: which mod each belongs to, and where two want the same key."""
from __future__ import annotations

import json
import re
from pathlib import Path

VANILLA = {"movement", "gameplay", "inventory", "multiplayer", "ui", "misc", "creative", "spectator", "stream"}
# Categories that name their mod in words, not by id.
NAMED = {"jei": "jei", "iris.keybinds": "iris", "modmenu.nameTranslation.jade": "jade", "constants.mekanism": "mekanism",
         "misc.projecte": "projecte", "key.categories.wands": "wands", "keybind.name": "essential"}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.replace("'s", "").lower())


def owner(key: dict, mod_ids: set, overrides: dict) -> str:
    """The mod a binding belongs to: your override for its category, else the longest mod id found in its category,
    category name or id; vanilla categories are minecraft; "" when nothing matches."""
    cat, kid, cname = key.get("category", ""), key.get("id", ""), key.get("categoryName", "")
    if cat in overrides:
        return overrides[cat]
    m = re.match(r"key\.categories\.(\w+)$", cat)
    if m and m.group(1) in VANILLA:
        return "minecraft"
    if kid.startswith("key.") and kid.count(".") == 1 and cat.startswith("key.categories."):
        return "minecraft" if m and m.group(1) in VANILLA else (m.group(1) if m and m.group(1) in mod_ids else "")
    for prefix, mod in NAMED.items():
        if cat.startswith(prefix) or kid.startswith(prefix):
            return mod
    haystack = [_norm(cat), _norm(cname), _norm(kid)]
    tokens = set(re.split(r"[^a-z0-9]+", f"{cat} {kid}".lower().replace("'s", "")))
    best = ""
    for mid in mod_ids:
        n = _norm(mid)
        hit = mid in tokens or (len(n) >= 5 and any(n in h for h in haystack))
        if hit and len(n) > len(_norm(best)):
            best = mid
    if best:
        return best
    # No mod with items matches (some mods add no items): read the name out of the category itself.
    m = re.match(r"key\.categories\.(\w+?)(\.\w+)?$", cat) or re.match(r"key\.(\w+?)\.category$", cat) or re.match(r"key\.category\.(\w+?)\.", cat)
    if m:
        return m.group(1)
    if "'s " in cat:
        return _norm(cat)
    return ""


def _clash(a: str, b: str) -> bool:
    if a == b:
        return True
    return "UNIVERSAL" in (a, b)


def conflicts(keys: list[dict]) -> list[dict]:
    """Groups of two or more bound keys on the same key and modifier whose contexts can overlap."""
    by_key: dict[tuple, list[dict]] = {}
    for k in keys:
        if k.get("unbound") or k.get("key") in (None, "", "key.keyboard.unknown"):
            continue
        by_key.setdefault((k["key"], k.get("modifier", "NONE")), []).append(k)
    out = []
    for (key, mod), ks in by_key.items():
        if len(ks) < 2:
            continue
        ctx = lambda x: x.get("context", "").split("@")[0]
        clashing = [k for k in ks if any(_clash(ctx(k), ctx(o)) for o in ks if o is not k)]
        if len(clashing) >= 2:
            out.append({"key": key, "modifier": mod, "ids": [k["id"] for k in clashing]})
    return out


def load(path: Path) -> list[dict]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("data", {}).get("keys", [])
    except (OSError, ValueError):
        return []


def view(keys: list[dict], mod_ids: set, overrides: dict) -> dict:
    groups = conflicts(keys)
    clash_ids = {i for g in groups for i in g["ids"]}
    rows = []
    for k in keys:
        rows.append({**k, "owner": owner(k, mod_ids, overrides), "conflict": k["id"] in clash_ids,
                     "ctx": k.get("context", "").split("@")[0].split(".")[-1].split("$")[-1]})
    return {"rows": rows, "conflicts": groups, "total": len(rows)}
