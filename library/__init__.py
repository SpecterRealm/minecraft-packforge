"""The mod library: what you know about a mod, kept across every pack you build (workspace/library/mods/<mod>.json).

Links, license, a summary and notes for the mod, and facts about its items that no capture can give: how an item is set
up, what keeps it running, how many blocks it takes, whether it animates, and its default output. A pack can still
override an output for itself; the library holds the mod's own defaults."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

LINKS = ("curseforge", "modrinth", "github", "wiki", "issues")
MOD_FIELDS = ("name", "license", "summary", "notes", "status", "loaders")
STATUS = ("in a pack", "to review", "rejected", "keep for later")
SETUP = ("self-contained", "adjacent blocks", "piped input", "needs a network", "multiblock")
UPKEEP = ("passive", "fuel", "power", "rotation", "manual")
ITEM_FIELDS = ("setup", "upkeep", "footprint", "animated", "output", "unit", "system", "note", "level", "speed", "durability", "area", "customizable")
NUMERIC = ("footprint", "speed", "durability", "area")
_ID = re.compile(r"^[a-z0-9_.-]+$")


def _path(root: Path, mod: str) -> Path:
    if not _ID.match(mod or ""):
        raise ValueError(f"not a mod id: {mod!r}")
    return Path(root) / "mods" / f"{mod}.json"


def load(root: Path, mod: str) -> dict:
    try:
        d = json.loads(_path(root, mod).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d.setdefault("id", mod)
    d.setdefault("links", {})
    d.setdefault("items", {})
    return d


def _clean(v):
    return v.strip() if isinstance(v, str) else v


def update(root: Path, mod: str, fields: dict | None = None, item: str | None = None, facts: dict | None = None) -> dict:
    """Merge mod fields ({name, license, summary, notes, links: {...}}) or one item's facts into the record; blank values remove."""
    d = load(root, mod)
    for k, v in (fields or {}).items():
        if k == "links" and isinstance(v, dict):
            for lk, lv in v.items():
                if lk in LINKS or lk in d["links"] or str(lv or "").startswith(("http://", "https://")):     # any labelled web link
                    if _clean(lv):
                        d["links"][lk] = _clean(lv)
                    else:
                        d["links"].pop(lk, None)
        elif k == "categories":                          # what the mod is for, labelled by hand (for mods whose items say nothing)
            vals = sorted({str(x).strip() for x in (v or []) if str(x).strip()})
            if vals:
                d["categories"] = vals
            else:
                d.pop("categories", None)
        elif k == "themes":
            vals = [t.strip() for t in (v if isinstance(v, list) else str(v or "").split(",")) if t and t.strip()]
            if vals:
                d["themes"] = sorted(set(vals))
            else:
                d.pop("themes", None)
        elif k in MOD_FIELDS:
            if _clean(v):
                d[k] = _clean(v)
            else:
                d.pop(k, None)
    if item:
        cur = d["items"].get(item, {})
        for k, v in (facts or {}).items():
            if k == "categories":                        # what the item is for, labelled by hand; feeds the mod's categories
                vals = sorted({str(x).strip() for x in (v or []) if str(x).strip()})
                if vals:
                    cur["categories"] = vals
                else:
                    cur.pop("categories", None)
                continue
            if k not in ITEM_FIELDS:
                continue
            v = _clean(v)
            if v in (None, "", False) and k not in ("animated", "customizable"):
                cur.pop(k, None)
            elif k in ("animated", "customizable"):
                if v in (None, ""):
                    cur.pop(k, None)
                else:
                    cur[k] = v in (True, "true", "yes", "1", 1)
            elif k in NUMERIC:
                try:
                    cur[k] = float(v) if "." in str(v) else int(v)
                except (TypeError, ValueError):
                    cur.pop(k, None)
            else:
                cur[k] = v
        if cur:
            d["items"][item] = cur
        else:
            d["items"].pop(item, None)
    d["updated"] = date.today().isoformat()
    p = _path(root, mod)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    return d


def item_facts(root: Path, item: str, cache: dict | None = None) -> dict:
    mod = item.partition(":")[0]
    if cache is not None:
        if mod not in cache:
            cache[mod] = load(root, mod)
        return cache[mod]["items"].get(item, {})
    return load(root, mod)["items"].get(item, {})


def known(root: Path) -> list[str]:
    d = Path(root) / "mods"
    return sorted(p.stem for p in d.glob("*.json")) if d.is_dir() else []
