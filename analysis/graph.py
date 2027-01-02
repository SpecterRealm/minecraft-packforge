"""Build an item graph from a schema 3 snapshot.

VANILLA_TAGS and SINGULAR come from vanilla.py (copied from cp-verdant's series-reach.py, PF-4).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:  # package import (python3 -m analysis) or flat import (tests)
    from .vanilla import SINGULAR, VANILLA_TAGS
except ImportError:  # pragma: no cover
    from vanilla import SINGULAR, VANILLA_TAGS  # type: ignore[no-redef]


# ---------------------------------------------------------------------------
# Recipe output extraction
# ---------------------------------------------------------------------------

# Where recipes keep what they make, across mods: result (vanilla), results (Create), output (Mekanism, Ars),
# outputs, item_outputs (Modern Industrialization), main_output (Mekanism sawing), item_output (Mekanism
# reactions), output_item(s), resultItem. The first item
# named is the primary output.
OUTPUT_KEYS = ("result", "results", "output", "outputs", "item_outputs", "main_output", "item_output",
               "output_item", "output_items", "resultItem")
# where recipes keep their item inputs, across mods (PF-87): one slot per key, or one per entry for a list
ONE_SLOT_KEYS = ("ingredient", "base", "addition", "template", "item_input", "input", "main_input", "extra_input",
                 "reagent", "cast")
LIST_SLOT_KEYS = ("ingredients", "item_inputs", "inputs", "input_items", "pedestalItems", "sources")
# fluids, chemicals and energy are not items
_NOT_ITEM = ("fluid", "chemical", "gas", "infuse_type", "pigment", "slurry", "energy")


def _first_item(v: Any) -> str | None:
    """The first item id in one output value: a string, {id}, {item}, {stack: {...}}, {drops: [...]} or a list."""
    if isinstance(v, str):
        return v or None
    if isinstance(v, list):
        for e in v:
            got = _first_item(e)
            if got:
                return got
        return None
    if isinstance(v, dict):
        if any(k in v for k in _NOT_ITEM):
            return None
        for k in ("id", "item"):
            x = v.get(k)
            if isinstance(x, str) and x:
                return x
            if isinstance(x, dict):
                return _first_item(x)
        for k in ("stack", "drops", "result"):
            if k in v:
                return _first_item(v[k])
    return None


def _result_id(recipe: dict[str, Any]) -> str | None:
    """The primary output item id of a recipe, from whichever key its mod uses (PF-87)."""
    for key in OUTPUT_KEYS:
        if key in recipe:
            got = _first_item(recipe[key])
            if got:
                return got
    return None


def _loot_items_from_table(table: dict[str, Any]) -> list[str]:
    """Walk a Minecraft loot table JSON and collect item ids."""
    items: list[str] = []
    for pool in table.get("pools", []):
        for entry in pool.get("entries", []):
            etype = entry.get("type", "")
            if etype in ("minecraft:item", "item"):
                name = entry.get("name")
                if name:
                    items.append(name)
            # nested group/alternatives/sequence
            for child in entry.get("children", []):
                ctype = child.get("type", "")
                if ctype in ("minecraft:item", "item"):
                    cname = child.get("name")
                    if cname:
                        items.append(cname)
    return items


# ---------------------------------------------------------------------------
# Tag resolution (tag name → set of item ids)
# ---------------------------------------------------------------------------

class _TagResolver:
    """Resolve tag ids to member item ids, using dump tags and name heuristics from series-reach.py."""

    def __init__(self, dump_tags: dict[str, list[str]], known_items: set[str]) -> None:
        self._dump = dump_tags
        self._known = known_items
        self._cache: dict[str, set[str]] = {}

    def members(self, tag: str) -> set[str]:
        if tag in self._cache:
            return self._cache[tag]
        result: set[str] = set()
        # Dump tags (from snapshot["tags"]["item"])
        result.update(self._dump.get(tag, []))
        # Fluid pseudo-tags
        result.update(self._dump.get("fluid:" + tag, []))
        # Vanilla hardcoded tags
        if not result and tag in VANILLA_TAGS:
            result = self._vanilla(tag)
        # Name-based heuristics (mirrors series-reach.py _by_name)
        if not result:
            result = self._by_name(tag)
        self._cache[tag] = result
        return result

    def _vanilla(self, tag: str) -> set[str]:
        out: set[str] = set()
        for rule in VANILLA_TAGS[tag]:
            if "*" in rule:
                pat, _, _ = rule.partition(":")
                suffix = pat.lstrip("*")
                out |= {i for i in self._known
                        if i.split(":", 1)[-1].endswith(suffix) and i.startswith("minecraft:")}
            elif ":" in rule:
                out.add(rule)
            else:
                out.add("minecraft:" + rule)
        return out

    def _by_name(self, tag: str) -> set[str]:
        ns, _, path = tag.partition(":")
        out: set[str] = set()
        leafs = {i: i.split(":", 1)[-1] for i in self._known}
        if "/" in path:
            cat, _, mat = path.partition("/")
            word = SINGULAR.get(cat, cat.rstrip("s"))
            mat_leaf = mat.replace("/", "_")
            pats = {f"{mat_leaf}_{word}", f"{word}_{mat_leaf}"} if word else {mat_leaf}
            if cat == "gems":
                pats |= {mat_leaf}
            if cat == "storage_blocks":
                pats |= {f"{mat_leaf}_block", f"block_{mat_leaf}", f"{mat_leaf}_storage_block"}
            if cat == "raw_materials":
                pats |= {f"raw_{mat_leaf}", f"{mat_leaf}_raw", f"raw_{mat_leaf}_ore"}
            if cat == "ores":
                pats |= {f"{mat_leaf}_ore", f"deepslate_{mat_leaf}_ore", f"ore_{mat_leaf}"}
            for item, leaf in leafs.items():
                if leaf in pats:
                    out.add(item)
        else:
            base = path
            stems = {base, base.rstrip("s"),
                     base[:-3] + "y" if base.endswith("ies") else base}
            for item, leaf in leafs.items():
                for st in stems:
                    if st and (leaf == st or leaf.endswith("_" + st)):
                        out.add(item)
                        break
        return out


# ---------------------------------------------------------------------------
# Main graph class
# ---------------------------------------------------------------------------

class SnapshotGraph:
    """Item graph built from a schema 3 snapshot."""

    def __init__(self, snapshot: dict[str, Any]) -> None:
        self._snap = snapshot
        self._items: dict[str, Any] = snapshot.get("items", {})
        self._recipes: dict[str, Any] = snapshot.get("recipes", {})
        self._sources: dict[str, Any] = snapshot.get("sources", {})
        dump_item_tags: dict[str, list[str]] = snapshot.get("tags", {}).get("item", {})
        self._item_tags = dump_item_tags
        self._tags = _TagResolver(dump_item_tags, set(self._items))

        # Build lazy caches
        self.__recipe_outputs: set[str] | None = None
        self.__loot_drops: set[str] | None = None
        # item → list[recipe_id] that produce it
        self.__producers: dict[str, list[str]] | None = None

    @classmethod
    def from_path(cls, path: str | Path) -> "SnapshotGraph":
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    @classmethod
    def from_pack(cls, pack_path: str | Path, run: str = "current") -> "SnapshotGraph":
        """Load from <pack_path>/capture/<run>.json."""
        p = Path(pack_path) / "capture" / f"{run}.json"
        return cls.from_path(p)

    # ------------------------------------------------------------------
    # Read-only accessors for other modules (tiers)
    # ------------------------------------------------------------------

    @property
    def items(self) -> dict[str, Any]:
        return self._items

    @property
    def recipes(self) -> dict[str, Any]:
        return self._recipes

    @property
    def item_tags(self) -> dict[str, list[str]]:
        """The snapshot's item tags as dumped: tag id -> members, nested ``#tag`` entries kept as written."""
        return self._item_tags

    @property
    def block_tags(self) -> dict[str, list[str]]:
        return self._snap.get("tags", {}).get("block", {})

    @property
    def meta(self) -> dict[str, Any]:
        return self._snap.get("meta", {})

    @property
    def sources(self) -> dict[str, Any]:
        """Loot tables by kind: kind -> {table id: table}."""
        return self._sources

    def tag_members(self, tag: str) -> set[str]:
        """Item ids in an item tag (tag id without the leading #)."""
        return self._tags.members(tag)

    # ------------------------------------------------------------------
    # Recipe outputs
    # ------------------------------------------------------------------

    @property
    def recipe_outputs(self) -> set[str]:
        if self.__recipe_outputs is None:
            self.__recipe_outputs = {
                rid for rid in (
                    _result_id(r) for r in self._recipes.values()
                ) if rid is not None
            }
        return self.__recipe_outputs

    # ------------------------------------------------------------------
    # Loot drops
    # ------------------------------------------------------------------

    @property
    def loot_drops(self) -> set[str]:
        if self.__loot_drops is None:
            drops: set[str] = set()
            for kind_tables in self._sources.values():
                if isinstance(kind_tables, dict):
                    for table in kind_tables.values():
                        drops.update(_loot_items_from_table(table))
            self.__loot_drops = drops
        return self.__loot_drops

    # ------------------------------------------------------------------
    # Producers: item id → list of recipe ids that make it
    # ------------------------------------------------------------------

    @property
    def producers(self) -> dict[str, list[str]]:
        if self.__producers is None:
            p: dict[str, list[str]] = {}
            for recipe_id, recipe in self._recipes.items():
                out = _result_id(recipe)
                if out and (not self._items or out in self._items):
                    p.setdefault(out, []).append(recipe_id)
            self.__producers = p
        return self.__producers

    # ------------------------------------------------------------------
    # Raw sources: items obtainable but not requiring other items as input
    # (i.e. they appear in loot drops, not as the output of a recipe that
    #  needs other items — raw ores, wood logs from trees, etc.)
    # ------------------------------------------------------------------

    @property
    def raw_sources(self) -> set[str]:
        """Items that come from loot (no recipe needed to obtain them)."""
        return self.loot_drops - self.recipe_outputs

    # ------------------------------------------------------------------
    # Orphan detection
    # ------------------------------------------------------------------

    def orphans(self, start_items: set[str] | None = None) -> list[dict[str, Any]]:
        """Items with no recipe output and no loot source.

        Returns list of dicts with keys: id, mod, tags (from snapshot items entry).
        Items in start_items are excluded from the orphan list.
        Items whose id contains 'creative_only' or that are in a c:uncraftable tag
        are tagged creative_only=True but NOT listed as orphans.
        """
        uncraftable = self._tags.members("c:uncraftable")
        excluded = set(start_items or []) | uncraftable
        obtainable = self.recipe_outputs | self.loot_drops | excluded

        result: list[dict[str, Any]] = []
        for item_id, item_data in self._items.items():
            if item_id in obtainable:
                continue
            if "creative_only" in item_id:
                continue
            entry: dict[str, Any] = {
                "id": item_id,
                "mod": item_data.get("mod", ""),
                "tags": item_data.get("tags", []),
            }
            # Mark items that are in uncraftable tag or have no tags at all
            if item_id in uncraftable:
                entry["creative_only"] = True
            result.append(entry)

        result.sort(key=lambda x: x["id"])
        return result

    # ------------------------------------------------------------------
    # Trace: item → raw sources
    # ------------------------------------------------------------------

    def trace(self, item_id: str) -> list[dict[str, Any]]:
        """Trace an item back through recipes to its raw sources.

        Returns a list of path dicts, one per unique recipe chain:
            {"path": ["item_id", "ingredient_id", ...], "raw": "final_raw_source_id"}
        Uses BFS to avoid cycles. Items in loot_drops with no recipe are raw sources.
        """
        if item_id not in self._items and item_id not in self.recipe_outputs:
            return []

        paths: list[dict[str, Any]] = []
        # BFS: each state is (current_item, path_so_far)
        from collections import deque
        queue: deque[tuple[str, list[str]]] = deque([(item_id, [item_id])])
        # Avoid re-exploring the same (item, path_prefix) to prevent loops
        visited: set[str] = set()

        while queue:
            current, path = queue.popleft()
            if current in visited:
                continue
            # A raw source has no recipes (or only loot drops)
            if current not in self.producers:
                paths.append({"path": path, "raw": current, "source": "loot" if current in self.loot_drops else "unknown"})
                continue
            # Expand through each recipe that produces current
            for recipe_id in self.producers[current]:
                recipe = self._recipes[recipe_id]
                ingredients = _get_ingredients(recipe)
                if not ingredients:
                    # Recipe exists but no readable ingredients → treat as raw
                    paths.append({"path": path, "raw": current, "recipe": recipe_id, "source": "recipe_no_ingredients"})
                    continue
                for ing in ingredients:
                    if ing in path:
                        # Cycle — stop here
                        paths.append({"path": path + [ing], "raw": ing, "source": "cycle"})
                        continue
                    queue.append((ing, path + [ing]))

            visited.add(current)

        return paths


def _get_ingredients(recipe: dict[str, Any]) -> list[str]:
    """Extract ingredient item ids from a raw Minecraft recipe JSON."""
    items: list[str] = []

    def _extract(v: Any) -> None:
        if isinstance(v, str):
            items.append(v)
        elif isinstance(v, dict):
            for key in ("item", "id"):
                if key in v and isinstance(v[key], str):
                    items.append(v[key])
                    return
            # Tag ingredients — skip for trace (we don't resolve tags here)
        elif isinstance(v, list):
            for elem in v:
                _extract(elem)

    for key in ("ingredient", "ingredients", "base", "addition"):
        if key in recipe:
            _extract(recipe[key])

    # Shaped crafting: "key" maps characters to items
    if "key" in recipe:
        for v in recipe["key"].values():
            _extract(v)

    return items
