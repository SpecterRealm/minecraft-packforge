"""Tier x lane coverage (CP-474).

The milestones file is a grid: tiers are rows (what the player can do), lanes are columns
(mechanical, magic, lab), and each lane feeds one sub-pack when Liminal is split. Every tier
should have something in every lane, so no sub-pack is left with a hole. The mod assignment
file says which mods serve which lane, tier and pack. ``coverage`` combines the two.

A cell of a pack's grid is counted as ``m+a+c``:

* m  milestone entries in the cell (the grid says what the lane should contain at that tier). An entry is
  a ``gate`` (progression needs it) or an ``activity`` (fills the cell, never a requirement); both count here;
* a  mods assigned to this pack that serve the cell's lane and tier. Every mod in the assignment file
  ships in Liminal, so Liminal counts them all; a sub-pack counts the mods whose ``packs`` list names it;
* c  candidates: mods whose sub-pack is still undecided (``packs: "undecided"``) that serve the cell's
  lane and tier, counted only in the pack that lane feeds. They show what could fill the cell once
  CP-405 decides; they are not decisions.

EMPTY is 0 in total, THIN is fewer than ``thin``. A sub-pack is only flagged in its own lane (a
Verdant with nothing in the magic lane is not a hole); Liminal is flagged in all lanes. A lane with
``"all_packs": true`` (Combat, CP-490) is a shared activity lane: it feeds every sub-pack, so it is
one of every pack's own lanes and is flagged in each pack's grid. Tiers marked
``lane_neutral`` (bare hands) are never flagged.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:  # package import (python -m tools.cp_analysis) or flat import (tests)
    from .tiers import ACTIVITY, GATE, KINDS, Milestones
except ImportError:  # pragma: no cover
    from tiers import ACTIVITY, GATE, KINDS, Milestones  # type: ignore[no-redef]

UNDECIDED = "undecided"
ROLES = ("core", "gap", "flair", UNDECIDED)
DEFAULT_THIN = 3


class AssignmentError(ValueError):
    """The mod assignment file is malformed."""


class Assignment:
    """Mod assignment: per mod its lane(s), pack(s), tier(s) and role. See mod-assignment.json."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.mods: dict[str, dict[str, Any]] = data.get("mods", {})
        for slug, m in self.mods.items():
            role = m.get("role", UNDECIDED)
            if role not in ROLES:
                raise AssignmentError(f"{slug}: role '{role}' is not one of {', '.join(ROLES)}")
            for e in m.get("entries", []):
                if not isinstance(e, dict) or "lane" not in e or not isinstance(e.get("tier"), int):
                    raise AssignmentError(f"{slug}: each entry needs a lane and an integer tier: {e!r}")
                if e.get("kind", GATE) not in KINDS:
                    raise AssignmentError(f"{slug}: entry kind '{e.get('kind')}' is not one of {', '.join(KINDS)}")
            for key in ("lanes", "tiers", "packs"):
                v = m.get(key, UNDECIDED)
                if v != UNDECIDED and not isinstance(v, list):
                    raise AssignmentError(f"{slug}: {key} must be a list or \"{UNDECIDED}\"")

    @classmethod
    def load(cls, path: str | Path) -> "Assignment":
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def validate_against(self, ms: Milestones) -> list[str]:
        """Problems: a mod naming a lane or tier index the milestones grid does not have."""
        lane_ids = {ln["id"] for ln in ms.lanes}
        problems = []
        for slug, m in self.mods.items():
            lanes = list(m["lanes"]) if isinstance(m.get("lanes"), list) else []
            tiers = list(m["tiers"]) if isinstance(m.get("tiers"), list) else []
            for e in m.get("entries", []):
                lanes.append(e["lane"])
                tiers.append(e["tier"])
            problems += [f"{slug}: unknown lane '{x}'" for x in dict.fromkeys(lanes) if x not in lane_ids]
            problems += [f"{slug}: unknown tier {x}" for x in dict.fromkeys(tiers) if not isinstance(x, int) or not 0 <= x < len(ms.tiers)]
        return problems


def _decided(v: Any) -> list[Any] | None:
    return v if isinstance(v, list) else None


def mod_cells(m: dict[str, Any]) -> list[tuple[str, int]]:
    """(lane, tier) cells a mod serves. A mod's ``entries`` place it per feature (one lane and tier each);
    without them its ``lanes`` x ``tiers`` are used. Empty while undecided."""
    if m.get("entries"):
        return list(dict.fromkeys((e["lane"], e["tier"]) for e in m["entries"]))
    lanes, tiers = _decided(m.get("lanes", UNDECIDED)), _decided(m.get("tiers", UNDECIDED))
    if not lanes or not tiers:
        return []
    return [(ln, t) for ln in lanes for t in tiers]


def _status(total: int, thin: int) -> str:
    if total == 0:
        return "empty"
    return "thin" if total < thin else "ok"


def coverage(
    ms: Milestones,
    asg: Assignment,
    thin: int = DEFAULT_THIN,
    mod_files: list[str] | None = None,
) -> dict[str, Any]:
    """Grid per pack with cell counts and flags. ``mod_files`` is the pack's mod slugs, to detect drift."""
    if not ms.lanes:
        raise AssignmentError("milestones file has no lanes: it is not a tier x lane grid")
    union = ms.data.get("pack", "liminal")
    home = {ln["id"]: ln.get("pack") for ln in ms.lanes}
    everyone = {ln["id"] for ln in ms.lanes if ln.get("all_packs")}
    sub_packs = [p for p in dict.fromkeys(home.values()) if p]
    packs = sub_packs + [union]

    by_cell: dict[tuple[str, int], list[str]] = {}
    for slug, m in asg.mods.items():
        for cell in mod_cells(m):
            by_cell.setdefault(cell, []).append(slug)

    out_packs: list[dict[str, Any]] = []
    flags: list[dict[str, Any]] = []
    for pack in packs:
        rows = []
        for idx, tier in enumerate(ms.tiers):
            neutral = bool(tier.get("lane_neutral"))
            cells: dict[str, Any] = {}
            for lane in ms.lanes:
                lid = lane["id"]
                entries = ms.cell_entries(idx, lid)
                assigned: list[str] = []
                candidates: list[str] = []
                for slug in by_cell.get((lid, idx), []):
                    packs_of = _decided(asg.mods[slug].get("packs", UNDECIDED))
                    if pack == union or (packs_of is not None and pack in packs_of):
                        assigned.append(slug)
                    elif packs_of is None and (home[lid] == pack or lid in everyone):
                        candidates.append(slug)
                total = len(entries) + len(assigned) + len(candidates)
                own = pack == union or home[lid] == pack or lid in everyone
                if neutral:
                    status = "neutral"
                elif not own:
                    status = "off-lane"
                else:
                    status = _status(total, thin)
                cells[lid] = {
                    "entries": entries,
                    "gates": sum(1 for e in entries if e["kind"] == GATE),
                    "activities": sum(1 for e in entries if e["kind"] == ACTIVITY),
                    "mods": sorted(assigned),
                    "candidates": sorted(candidates),
                    "count": total,
                    "status": status,
                }
                if status in ("empty", "thin"):
                    flags.append({"pack": pack, "tier": idx, "tier_name": tier.get("name", f"tier {idx}"), "lane": lid, "status": status, "count": total})
            rows.append({"tier": idx, "id": tier.get("id", f"t{idx}"), "name": tier.get("name", f"tier {idx}"), "lane_neutral": neutral, "cells": cells})
        out_packs.append({"pack": pack, "home_lane": None if pack == union else [k for k, v in home.items() if v == pack or k in everyone], "rows": rows})

    unplaced = {"lane_only": [], "tier_only": [], "neither": []}
    for slug, m in sorted(asg.mods.items()):
        if mod_cells(m):
            continue
        has_lane, has_tier = bool(_decided(m.get("lanes", UNDECIDED))), bool(_decided(m.get("tiers", UNDECIDED)))
        unplaced["lane_only" if has_lane else "tier_only" if has_tier else "neither"].append(slug)

    drift: dict[str, list[str]] = {"not_in_assignment": [], "not_in_mods": []}
    if mod_files is not None:
        have = set(mod_files)
        drift["not_in_assignment"] = sorted(have - set(asg.mods))
        drift["not_in_mods"] = sorted(set(asg.mods) - have)

    return {
        "milestones_status": ms.status,
        "thin_below": thin,
        "lanes": [{"id": ln["id"], "name": ln.get("name", ln["id"]), "pack": ln.get("pack"), "all_packs": bool(ln.get("all_packs"))} for ln in ms.lanes],
        "packs": out_packs,
        "flags": flags,
        "mods": {"total": len(asg.mods), "placed": len(asg.mods) - sum(len(v) for v in unplaced.values()), "unplaced": {k: len(v) for k, v in unplaced.items()}},
        "drift": drift,
        "problems": asg.validate_against(ms),
    }


def mod_slugs(mods_dir: str | Path) -> list[str]:
    """Slugs of the packwiz mod files in a pack's mods directory."""
    return sorted(p.name[: -len(".pw.toml")] for p in Path(mods_dir).glob("*.pw.toml"))
