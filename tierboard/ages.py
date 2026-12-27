"""Ages: the stages of a pack (Hand Age, Stone Age, ...), stored as the milestones file's ``tiers``.

On screen a tier is an Age, a ``gate`` entry is an Opener (an item that opens the age it sits in), and a lane is
a Path through the ages. The file keeps its old keys and ids (t0, t1...) so every reader of it still works.

An age may set ``opens_after``: how many paths need an opener before the age counts as open (the quest book's
``min_required_dependencies``). Shared openers count for every path. Missing means 1.
"""
from __future__ import annotations

from .ops import MoveError, _item_of


def _age(milestones: dict, age_id: str) -> dict:
    age = next((t for t in milestones.get("tiers", []) if t.get("id") == age_id), None)
    if age is None:
        raise MoveError(f"age {age_id} not found")
    return age


def paths(milestones: dict) -> list[dict]:
    """Lanes that count as paths: a lane that feeds every pack (combat) never opens an age, nor do the map's
    Crossover and Optional lanes (they only hold chapters)."""
    return [ln for ln in milestones.get("lanes", []) if isinstance(ln, dict)
            and not (ln.get("all_packs") or ln.get("crossover") or ln.get("optional"))]


def edit_age(milestones: dict, age_id: str, name: str | None = None, meaning: str | None = None,
             opens_after: int | None = None) -> dict:
    age = _age(milestones, age_id)
    if name is not None:
        if not name.strip():
            raise MoveError("an age needs a name")
        age["name"] = name.strip()
    if meaning is not None:
        age["meaning"] = meaning.strip()
    if opens_after is not None:
        n = len(paths(milestones))
        if not 1 <= opens_after <= max(n, 1):
            raise MoveError(f"opens_after must be 1 to {max(n, 1)}")
        age["opens_after"] = opens_after
    return age


def add_age(milestones: dict, after_id: str | None, name: str) -> dict:
    """A new empty age after ``after_id`` (first when None). Its id is new and never reused (a1, a2...)."""
    if not name.strip():
        raise MoveError("an age needs a name")
    tiers = milestones.setdefault("tiers", [])
    pos = 0
    if after_id is not None:
        pos = next((i + 1 for i, t in enumerate(tiers) if t.get("id") == after_id), None)
        if pos is None:
            raise MoveError(f"age {after_id} not found")
    ids = {t.get("id") for t in tiers}
    n = 1
    while f"a{n}" in ids:
        n += 1
    age = {"id": f"a{n}", "name": name.strip(), "meaning": "", "shared": [], "cells": {}}
    tiers.insert(pos, age)
    return age


def _entries(age: dict) -> list:
    return list(age.get("shared", [])) + [e for es in age.get("cells", {}).values() for e in es]


def remove_age(milestones: dict, age_id: str) -> None:
    age = _age(milestones, age_id)
    if _entries(age):
        raise MoveError("move or remove its items first: only an empty age can be removed")
    milestones["tiers"].remove(age)


def set_entry(milestones: dict, age_id: str, item: str, path: str, kind: str = "gate", remove: bool = False) -> None:
    """Add ``item`` to an age under ``path`` (a lane id, or "shared"), or take it out of that place."""
    age = _age(milestones, age_id)
    if path != "shared" and path not in {ln.get("id") for ln in milestones.get("lanes", [])}:
        raise MoveError(f"path {path} not found")
    dest = age.setdefault("shared", []) if path == "shared" else age.setdefault("cells", {}).setdefault(path, [])
    have = [e for e in dest if _item_of(e) == item]
    if remove:
        if not have:
            raise MoveError(f"{item} is not in that place")
        for e in have:
            dest.remove(e)
        return
    if kind not in ("gate", "activity"):
        raise MoveError("kind must be gate or activity")
    if have:
        for e in have:
            dest.remove(e)
    dest.append({"item": item, "kind": kind})


def coverage(milestones: dict) -> dict[str, dict]:
    """Per age: which paths have an opener, how many are needed, and whether it falls short."""
    ps = [ln["id"] for ln in paths(milestones)]
    out = {}
    for age in milestones.get("tiers", []):
        shared = any(isinstance(e, dict) and e.get("kind", "gate") == "gate" or isinstance(e, str)
                     for e in age.get("shared", []))
        has = [p for p in ps if shared or any(isinstance(e, str) or e.get("kind", "gate") == "gate"
                                               for e in age.get("cells", {}).get(p, []))]
        need = age.get("opens_after", 1)
        lane_neutral = bool(age.get("lane_neutral"))
        out[age.get("id")] = {"paths": has, "missing": [p for p in ps if p not in has], "opens_after": need,
                              "short": not lane_neutral and len(has) < need}
    return out
