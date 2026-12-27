"""Tier milestones and the quest tier-violation check (CP-442).

A *milestone* is an item that marks the start of a progression tier. Tier 0 is
"bare hands" and has no milestones. The tier of any item is the lowest tier at
which it can be made: over its recipes take the cheapest, within a recipe take
the latest tier of any ingredient slot, and within a slot take the earliest
alternative (tags and ingredient lists are alternatives). An item that is a
milestone is at least its milestone's tier. Items that can be looted count as
tier 0 (loot gating is a known gap, see ``gaps`` in the report).

A quest *violates* its chapter's tier when one of its task or reward items has a
higher tier than the chapter.
"""
from __future__ import annotations

import fnmatch
import json
import sys
from pathlib import Path
from typing import Any

try:  # package import (python3 -m analysis) or flat import (tests)
    from .graph import SnapshotGraph
    from .verdant import quest_scripts_dir
except ImportError:  # pragma: no cover
    from graph import SnapshotGraph  # type: ignore[no-redef]
    from verdant import quest_scripts_dir  # type: ignore[no-redef]

INF = 10**6


# ---------------------------------------------------------------------------
# Milestones file
# ---------------------------------------------------------------------------

GATE = "gate"
ACTIVITY = "activity"
KINDS = (GATE, ACTIVITY)


def _entry(raw: Any, where: str) -> dict[str, Any]:
    """One grid entry: an item id (a gate) or {"item", "kind", "note"?}."""
    if isinstance(raw, str):
        return {"item": raw, "kind": GATE}
    if isinstance(raw, dict) and isinstance(raw.get("item"), str):
        kind = raw.get("kind", GATE)
        if kind not in KINDS:
            raise ValueError(f"{where}: {raw['item']}: kind '{kind}' is not one of {', '.join(KINDS)}")
        return {**raw, "kind": kind}
    raise ValueError(f"{where}: entry must be an item id or an object with an 'item': {raw!r}")


class Milestones:
    """Per-pack milestones: ordered tiers, each with milestone entries and chapters.

    A tier lists its entries in one of two forms (both may appear):

    * ``milestones``: a flat list, not tied to a lane (the form ``tiers-propose`` writes);
    * the tier x lane grid (CP-474): ``shared`` entries that count in every lane that takes shared
      entries, and ``cells`` mapping a lane id (declared in the top-level ``lanes``) to that lane's entries.

    An entry is an item id or ``{"item", "kind", "note"?}``. ``kind`` is ``gate`` (the default: progression
    needs it, so it counts as a tier requirement) or ``activity`` (fills the lane's cell for coverage, but
    never counts as a requirement). Tier computation and the violation check use gate entries only.
    """

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.tiers: list[dict[str, Any]] = data.get("tiers", [])
        self.status: str = data.get("status", "proposed")
        self.lanes: list[dict[str, Any]] = data.get("lanes", [])
        lane_ids = [ln["id"] for ln in self.lanes]
        if len(set(lane_ids)) != len(lane_ids):
            raise ValueError(f"duplicate lane id in {lane_ids}")
        self._entries: list[dict[str, list[dict[str, Any]]]] = []
        for tier in self.tiers:
            tid = tier.get("id", "tier")
            for lane in tier.get("cells", {}):
                if lane not in lane_ids:
                    raise ValueError(f"tier {tid}: cell for undeclared lane '{lane}'")
            self._entries.append(
                {
                    "flat": [_entry(e, f"tier {tid} milestones") for e in tier.get("milestones", [])],
                    "shared": [_entry(e, f"tier {tid} shared") for e in tier.get("shared", [])],
                    **{lane: [_entry(e, f"tier {tid} {lane}") for e in items] for lane, items in tier.get("cells", {}).items()},
                }
            )
        self.item_tier: dict[str, int] = {}
        for idx in range(len(self.tiers)):
            for item in self.tier_items(idx):
                self.item_tier[item] = max(idx, self.item_tier.get(item, 0))

    def lane_takes_shared(self, lane: str) -> bool:
        return next((ln.get("shared", True) for ln in self.lanes if ln["id"] == lane), True)

    def tier_entries(self, idx: int) -> list[dict[str, Any]]:
        """Every entry of a tier (flat, shared, all lanes), one per item and kind; a gate wins over an activity."""
        best: dict[str, dict[str, Any]] = {}
        for key, entries in self._entries[idx].items():
            for e in entries:
                if e["item"] not in best or e["kind"] == GATE:
                    best[e["item"]] = e
        return list(best.values())

    def tier_items(self, idx: int) -> list[str]:
        """Gate items of a tier: the ones that set an item's tier."""
        return [e["item"] for e in self.tier_entries(idx) if e["kind"] == GATE]

    def cell_entries(self, idx: int, lane: str) -> list[dict[str, Any]]:
        """Entries in one grid cell: the tier's shared entries (for lanes that take them) plus that lane's own."""
        seen: dict[str, dict[str, Any]] = {}
        own = self._entries[idx].get(lane, [])
        for e in (self._entries[idx]["shared"] if self.lane_takes_shared(lane) else []) + own:
            if e["item"] not in seen or e["kind"] == GATE:
                seen[e["item"]] = e
        return list(seen.values())

    @classmethod
    def load(cls, path: str | Path) -> "Milestones":
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    @property
    def confirmed(self) -> bool:
        return self.status == "confirmed"

    def name(self, idx: int) -> str:
        return self.tiers[idx].get("name", f"tier {idx}") if 0 <= idx < len(self.tiers) else f"tier {idx}"

    def chapter_tier(self, chapter: str) -> int | None:
        """Tier of a chapter file stem, or None when no tier lists it (not checked)."""
        for idx, tier in enumerate(self.tiers):
            for pat in tier.get("chapters", []):
                if fnmatch.fnmatchcase(chapter, pat):
                    return idx
        return None


# ---------------------------------------------------------------------------
# Recipe ingredient slots
# ---------------------------------------------------------------------------

_NOT_ITEM = ("fluid", "chemical", "gas", "infuse_type", "pigment", "slurry")


def _alternatives(v: Any) -> list[str]:
    """Flatten one ingredient value to alternatives; tags are '#namespace:tag'. Fluids and chemicals give none."""
    if isinstance(v, str):
        return [v]
    if isinstance(v, list):
        out: list[str] = []
        for e in v:
            out.extend(_alternatives(e))
        return out
    if isinstance(v, dict):
        if any(k in v for k in _NOT_ITEM):
            return []
        if isinstance(v.get("item"), str):
            return [v["item"]]
        if isinstance(v.get("id"), str):
            return [v["id"]]
        if isinstance(v.get("tag"), str):
            return ["#" + v["tag"]]
        for k in ("ingredient", "item", "stack", "ingredients", "children"):   # {amount, ingredient: {...}}, compounds
            if isinstance(v.get(k), (dict, list)):
                return _alternatives(v[k])
    return []


def _is_ingredient(v: dict) -> bool:
    return any(k in v for k in ("item", "tag", "id", "ingredient", "ingredients", "children", "stack") + _NOT_ITEM)


# where recipes keep their item inputs, across mods (PF-87): one slot per key, or one per entry for a list
_ONE_SLOT = ("ingredient", "base", "addition", "template", "item_input", "input", "main_input", "extra_input",
             "reagent", "cast")
_LIST_SLOTS = ("ingredients", "item_inputs", "inputs", "input_items", "pedestalItems", "sources")


def ingredient_slots(recipe: dict[str, Any]) -> list[list[str]]:
    """Each slot is a list of alternatives; every slot is required."""
    slots: list[list[str]] = []
    for key in _ONE_SLOT:
        if key in recipe:
            alts = _alternatives(recipe[key])
            if alts:
                slots.append(alts)
    for key in _LIST_SLOTS:
        ing = recipe.get(key)
        if isinstance(ing, dict) and not _is_ingredient(ing):        # named slots: AE2 inscriber {top, middle, bottom}
            ing = list(ing.values())
        if isinstance(ing, list):
            for e in ing:
                alts = _alternatives(e)
                if alts:
                    slots.append(alts)
        elif ing is not None:
            alts = _alternatives(ing)
            if alts:
                slots.append(alts)
    key = recipe.get("key")
    if isinstance(key, dict):
        for v in key.values():
            alts = _alternatives(v)
            if alts:
                slots.append(alts)
    return slots


def _world_made(recipe: dict[str, Any]) -> bool:
    """A recipe done to a block in the world (a crook on leaves, a barrel on mycelium): no items go in."""
    if "block_predicate" in recipe:
        return True
    return any(isinstance(recipe.get(k), dict) and ("block" in recipe[k] or "block_tag" in recipe[k])
               for k in ("block", "catalyst", "input"))


def _result_ids(g: SnapshotGraph) -> dict[str, list[list[list[str]] | None]]:
    """Output item id -> list of recipes, each as its ingredient slots: [] when done in the world with no
    items, None when its inputs can't be read."""
    out: dict[str, list[list[list[str]] | None]] = {}
    for item, rids in g.producers.items():
        for rid in rids:
            r = g.recipes[rid]
            slots = ingredient_slots(r)
            out.setdefault(item, []).append(slots if slots or _world_made(r) else None)
    return out


# ---------------------------------------------------------------------------
# Tier computation
# ---------------------------------------------------------------------------

def compute_tiers(g: SnapshotGraph, ms: Milestones, given: Any = ()) -> dict[str, tuple[int, str | None]]:
    """item id -> (tier, milestone that sets it, or None when tier 0 / raw).

    Items that cannot be reached are absent. Relaxation lowers tiers until it
    settles, so recipe cycles are safe. given: items had from the start, like loot.
    """
    producers = _result_ids(g)
    tier: dict[str, tuple[int, str | None]] = {}
    for item in set(g.loot_drops) | set(given):
        tier[item] = (0, None)
    for item, idx in ms.item_tier.items():
        cur = tier.get(item)
        if cur is None or cur[0] < idx:
            tier[item] = (idx, item)

    members_cache: dict[str, set[str]] = {}

    def alt_tier(alt: str) -> tuple[int, str | None] | None:
        if alt.startswith("#"):
            tag = alt[1:]
            if tag not in members_cache:
                members_cache[tag] = g.tag_members(tag)
            best = None
            for m in members_cache[tag]:
                t = tier.get(m)
                if t is not None and (best is None or t[0] < best[0]):
                    best = t
            return best
        return tier.get(alt)

    changed = True
    while changed:
        changed = False
        for out, recipes in producers.items():
            floor = ms.item_tier.get(out, 0)
            for slots in recipes:
                if slots is None:                # inputs it can't read: not free, just not followed (PF-87)
                    continue
                worst: tuple[int, str | None] = (0, None)
                ok = True
                for slot in slots:
                    best = None
                    for alt in slot:
                        t = alt_tier(alt)
                        if t is not None and (best is None or t[0] < best[0]):
                            best = t
                    if best is None:
                        ok = False
                        break
                    if best[0] > worst[0]:
                        worst = best
                if not ok:
                    continue
                cand = worst
                if floor > cand[0]:
                    cand = (floor, out)
                cur = tier.get(out)
                if cur is None or cand[0] < cur[0]:
                    tier[out] = cand
                    changed = True
    return tier


# ---------------------------------------------------------------------------
# Quest book reader (reuses the FTB Quests reader from cp-verdant packs/liminal/scripts/quest-layout)
# ---------------------------------------------------------------------------

def _chapter_parser():
    scripts = quest_scripts_dir()
    if not (scripts / "quest_layout_lib").is_dir():
        raise FileNotFoundError(f"FTB Quests reader not found at {scripts}/quest_layout_lib; set CP_VERDANT_ROOT to a cp-verdant checkout")
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    from quest_layout_lib.chapter import parse_chapter  # type: ignore

    return parse_chapter


def _item_id(node: Any) -> str | None:
    if node is None:
        return None
    if node.kind == "string":
        return node.string
    if node.kind == "compound":
        i = node.get("id")
        if i is not None and i.kind == "string":
            return i.string
    return None


def quest_items(chapters_dir: str | Path) -> list[dict[str, str]]:
    """Every task and reward item in every chapter: chapter, quest, role, item."""
    parse_chapter = _chapter_parser()
    rows: list[dict[str, str]] = []
    for path in sorted(Path(chapters_dir).glob("*.snbt")):
        ch = parse_chapter(path.read_text(encoding="utf-8"), path.stem)
        for q in ch.quests:
            node = ch._nodes[q.id]
            for role, key in (("task", "tasks"), ("reward", "rewards")):
                lst = node.get(key)
                if lst is None or lst.kind != "list":
                    continue
                for entry in lst.items:
                    if entry.kind != "compound":
                        continue
                    typ = entry.get("type")
                    if typ is None or typ.string != "item":
                        continue
                    item = _item_id(entry.get("item"))
                    if item:
                        rows.append({"chapter": path.stem, "quest": q.id, "role": role, "item": item})
    return rows


# ---------------------------------------------------------------------------
# tier-violations
# ---------------------------------------------------------------------------

GAPS = [
    "loot sources are treated as tier 0 (dimension and structure gating is not modelled)",
    "machine-only recipes are read from ingredients only; the machine itself is not an input",
    "chapters not listed in the milestones file are not checked",
]


def tier_violations(g: SnapshotGraph, ms: Milestones, chapters_dir: str | Path) -> dict[str, Any]:
    tiers = compute_tiers(g, ms)
    violations: list[dict[str, Any]] = []
    unresolved: list[dict[str, str]] = []
    checked = skipped = 0
    for row in quest_items(chapters_dir):
        ct = ms.chapter_tier(row["chapter"])
        if ct is None:
            skipped += 1
            continue
        checked += 1
        t = tiers.get(row["item"])
        if t is None:
            unresolved.append(row)
            continue
        if t[0] > ct:
            violations.append(
                {
                    **row,
                    "chapter_tier": ct,
                    "chapter_tier_name": ms.name(ct),
                    "item_tier": t[0],
                    "item_tier_name": ms.name(t[0]),
                    "milestone": t[1],
                }
            )
    return {
        "milestones_status": ms.status,
        "checked": checked,
        "skipped_unmapped_chapters": skipped,
        "violations": violations,
        "unresolved": unresolved,
        "gaps": GAPS,
    }


# ---------------------------------------------------------------------------
# tiers propose
# ---------------------------------------------------------------------------

def mods_needed(g: SnapshotGraph, mod_of: Any = None, size: Any = None) -> dict[str, frozenset[str]]:
    """Item -> the mods a player needs to get it, along the route that needs the fewest.

    An item needs its own mod; a recipe adds the mod of its recipe type (the machine or station) and
    whatever its ingredients need, each slot taking its cheapest alternative. Loot items need only their
    own mod. Items that cannot be reached are absent. mod_of maps a namespace to a mod id (default: the
    namespace itself). Between routes needing as many mods, the one through bigger mods wins (size: mod id ->
    how many items it has), as the player most likely has those already; then the names decide, so the answer
    is the same every run. Each item's choice only ever gets better, so recipe cycles settle.
    """
    mod_of = mod_of or (lambda ns: ns)
    size = size or (lambda m: 0)

    def rank(mods: frozenset[str]) -> tuple:
        return (len(mods), -sum(size(m) or 0 for m in mods), tuple(sorted(mods)))
    own: dict[str, frozenset[str]] = {}

    def mods(ident: str) -> frozenset[str]:
        ns = ident.split(":", 1)[0] if ":" in ident else "minecraft"
        if ns not in own:
            own[ns] = frozenset([mod_of(ns)])
        return own[ns]

    producers = {out: [(mods(str(g.recipes[rid].get("type", "minecraft:crafting"))), ingredient_slots(g.recipes[rid]))
                       for rid in rids] for out, rids in g.producers.items()}
    need: dict[str, frozenset[str]] = {i: mods(i) for i in g.loot_drops}
    cache: dict[str, set[str]] = {}

    def alt_need(alt: str) -> frozenset[str] | None:
        if alt.startswith("#"):
            tag = alt[1:]
            if tag not in cache:
                cache[tag] = g.tag_members(tag)
            sets = [need[m] for m in cache[tag] if m in need]
            return min(sets, key=rank) if sets else None
        return need.get(alt)

    changed = True
    while changed:
        changed = False
        for out in sorted(producers):
            for station, slots in producers[out]:
                total, ok = mods(out) | station, True
                for slot in slots:
                    sets = [x for x in (alt_need(a) for a in slot) if x is not None]
                    if not sets:
                        ok = False
                        break
                    total |= min(sets, key=rank)
                if ok and (out not in need or rank(total) < rank(need[out])):
                    need[out] = total
                    changed = True
    return need


def depths(g: SnapshotGraph) -> dict[str, int]:
    """Item -> crafting depth from raw (loot items are depth 0)."""
    producers = _result_ids(g)
    depth: dict[str, int] = {i: 0 for i in g.loot_drops}
    cache: dict[str, set[str]] = {}

    def alt_depth(alt: str) -> int | None:
        if alt.startswith("#"):
            tag = alt[1:]
            if tag not in cache:
                cache[tag] = g.tag_members(tag)
            ds = [depth[m] for m in cache[tag] if m in depth]
            return min(ds) if ds else None
        return depth.get(alt)

    changed = True
    while changed:
        changed = False
        for out, recipes in producers.items():
            for slots in recipes:
                worst, ok = 0, True
                for slot in slots:
                    ds = [d for d in (alt_depth(a) for a in slot) if d is not None]
                    if not ds:
                        ok = False
                        break
                    worst = max(worst, min(ds))
                if not ok:
                    continue
                cand = worst + 1
                if out not in depth or cand < depth[out]:
                    depth[out] = cand
                    changed = True
    return depth


def propose(g: SnapshotGraph, pack: str, bands: int = 4, per_band: int = 5) -> dict[str, Any]:
    """Suggest milestones: per depth band, the items most recipes build on."""
    depth = depths(g)
    producers = _result_ids(g)
    uses: dict[str, int] = {}
    for recipes in producers.values():
        for slots in recipes:
            for slot in slots:
                for alt in slot:
                    if not alt.startswith("#"):
                        uses[alt] = uses.get(alt, 0) + 1
    deepest = max(depth.values(), default=0)
    width = max(1, -(-deepest // bands))  # ceil
    tiers: list[dict[str, Any]] = [{"id": "t0", "name": "Bare hands", "chapters": [], "milestones": []}]
    for b in range(bands):
        lo, hi = b * width + 1, (b + 1) * width
        cand = [i for i, d in depth.items() if lo <= d <= hi and uses.get(i, 0) > 0]
        cand.sort(key=lambda i: (-uses[i], i))
        tiers.append(
            {
                "id": f"t{b + 1}",
                "name": f"Layer {b + 1} (depth {lo}-{hi})",
                "chapters": [],
                "milestones": cand[:per_band],
            }
        )
    return {"pack": pack, "status": "proposed", "tiers": tiers}
