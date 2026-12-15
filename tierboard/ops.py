"""Move a milestone item to another tier in the milestones structure.

A milestones file has tiers (rows) and, inside each tier, ``shared`` entries (count in every lane) and ``cells``
(lane id -> entries). An entry is an item id string or {"item", "kind", "note"?}. Moving an item takes it out of every
place it is listed and puts it into the target tier in the same place (same lane, or shared), so its lane, kind and
note stay as they were.
"""
from __future__ import annotations


class MoveError(ValueError):
    pass


def _item_of(entry) -> str | None:
    return entry.get("item") if isinstance(entry, dict) else entry


def move_item(milestones: dict, item: str, tier_id: str) -> int:
    """Move ``item`` to ``tier_id``. Returns how many listings moved (0: already only there). Raises MoveError."""
    tiers = milestones.get("tiers", [])
    target = next((t for t in tiers if t.get("id") == tier_id), None)
    if target is None:
        raise MoveError(f"tier {tier_id} not found")
    found, moves = False, []
    for tier in tiers:
        for entry in list(tier.get("shared", [])):
            if _item_of(entry) == item:
                found = True
                if tier is not target:
                    moves.append((tier, "shared", None, entry))
        for lane, entries in tier.get("cells", {}).items():
            for entry in list(entries):
                if _item_of(entry) == item:
                    found = True
                    if tier is not target:
                        moves.append((tier, "cells", lane, entry))
    if not found:
        raise MoveError(f"{item} is not a milestone item in any tier")
    for tier, kind, lane, entry in moves:
        if kind == "shared":
            tier["shared"].remove(entry)
            dest = target.setdefault("shared", [])
        else:
            tier["cells"][lane].remove(entry)
            dest = target.setdefault("cells", {}).setdefault(lane, [])
        if not any(_item_of(e) == item for e in dest):
            dest.append(entry)
    for tier in tiers:                      # an older Pack Forge saved moves here, and nothing read them
        if "overrides" in tier:
            tier["overrides"] = [o for o in tier["overrides"] if o.get("item") != item]
            if not tier["overrides"]:
                del tier["overrides"]
    return len(moves)
