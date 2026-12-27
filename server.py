"""Pack Forge local web GUI server.

Usage:
    python3 server.py [--pack liminal] [--port 7420] [--config packforge.toml] [--verdant-root PATH]

Packs come from packforge.toml (see packforge.toml.example) or, without one, are discovered in a cp-verdant
checkout (CP_VERDANT_ROOT, default ~/Projects/specterrealm/minecraft-modpack-cp-verdant).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tomllib
import sys
import threading
import time
import urllib.parse
from collections import Counter, defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import packexport  # noqa: E402
from quests import Book
from layering import load_config as _layers_config, raw_items as _raw_items
from layering import harvest as _harvest
from layering.depth import blocker as _blocker, compute_depths as _compute_depths, recipe_index as _recipe_index, ingredient_slots as _ingredient_slots
from layering.stations import StationMap as _StationMap, write_pack_table as _write_stations
from layering import mapping as _mapping
from layering.jei import runtime_recipes as _runtime_recipes
import keybindings as _keys
import generators as _gens
import mcmeta as _mcm
import loot as _loot
from headless import impact as _impact
import configs as _configs
from headless import logs as _logs
from headless import sources as _sources
import modcards as _mc
import packissues as _pi
import overlap as _ov
import compare as _cmp
import glossary as _glossary
import library as _lib
from library import review as _review
import categories as _cat
from layering.depth import outputs as _outputs
from layering.stations import is_free as _layer_free
from layering.depth import ingredient_slots as _ingredient_slots_cached
from tierboard.agemap import build as age_map_build
from tierboard import MoveError, add_age, coverage as age_coverage, edit_age, move_item, paths as age_paths, remove_age, set_entry
from questlayout import PATTERN_INFO, auto_layout, offered, plan_chapter, rank as _layout_rank, sigil_centre
from questlayout.patterns import layout as _layout_fn, suggest_pattern
from questlayout.compact import compact as _compact_layout
from questlayout.shapes import SHAPES as _LAYOUT_SHAPES
from questlayout.plan import graph_of, _score as _layout_score, pick_focus  # noqa: E402
from edits import EDITABLE, EditStore, TagEditStore, new_recipe_id, validate_recipe, validate_tag_id  # noqa: E402
from edits import check as _check  # noqa: E402
from registry import PackRef, Registry, RegistryError, load_registry, pack_status  # noqa: E402

BRAND_DIR = Path(__file__).resolve().parent / "brand"
STATIC_DIR = Path(__file__).resolve().parent / "static"

_DEFAULT_VERDANT_ROOT = Path.home() / "Projects" / "specterrealm" / "minecraft-modpack-cp-verdant"

# ---------------------------------------------------------------------------
# Data model (loaded once on startup)
# ---------------------------------------------------------------------------

def _quest_find_text(entries: list, name_of) -> str:
    """What a quest search also matches: every item, mob, title and other value its tasks and rewards name,
    with item names, so searching "diamond" finds a quest that asks for one whatever it is called."""
    out = []
    for e in entries:
        for k, v in e.items():
            if k == "id":
                continue
            if isinstance(v, dict):
                v = v.get("id")
            if isinstance(v, str) and v:
                out.append(v)
                if ":" in v and k in ("item", "icon"):
                    out.append(name_of(v))
    return " ".join(out)


class PackData:
    def __init__(self, ref: PackRef):
        self.ref = ref
        self.pack = ref.name
        self.verdant_root = ref.repo
        self.pack_dir = ref.pack_dir
        self.textures_dir = ref.textures_dir

        capture_path = ref.snapshot_path
        if not capture_path.exists():
            if ref.repo_snapshot_path.exists():
                raise FileNotFoundError(
                    f"capture not imported yet. Run: python3 -m registry import --pack {ref.name}")
            raise FileNotFoundError(
                f"capture not found at {capture_path}. Run: python3 -m registry capture-hint --pack {ref.name}")

        print(f"Loading {capture_path} ...", end=" ", flush=True)
        with open(capture_path) as f:
            snap = json.load(f)
        print("done.")

        self.meta = snap.get("meta", {})
        self.items: dict[str, dict] = snap.get("items", {})
        self.recipes: dict[str, dict] = snap.get("recipes", {})
        # Captured recipes stay available so an edit can be reverted; edits are applied over them.
        self.original_recipes: dict[str, dict] = dict(self.recipes)
        self.edit_store = EditStore(ref.edits_path)
        self._layout_cache: dict = {}
        self.edit_store.apply(self.recipes)
        self.tags: dict[str, Any] = dict(snap.get("tags") or {})
        # The pack's own item tags stay available so a tag edit can be reverted; edits are applied over them.
        self.original_item_tags: dict[str, list[str]] = self.tags.get("item") or {}
        self.tag_edit_store = TagEditStore(ref.tag_edits_path)
        self.tags["item"] = self.tag_edit_store.apply(self.original_item_tags)
        self.sources: dict[str, Any] = snap.get("sources", {})

        milestones_path = self.milestones_path()
        self.milestones: dict = {}
        if milestones_path.exists():
            with open(milestones_path) as f:
                self.milestones = json.load(f)

        self.names: dict[str, str] = {}
        if ref.names_path.exists():
            with open(ref.names_path) as f:
                self.names = json.load(f)

        print("Building indexes ...", end=" ", flush=True)
        self._build_indexes()
        print("done.")
        print("Computing provisional layers ...", end=" ", flush=True)
        self._compute_layers()
        print("done.")
        print(f"Ready: {len(self.items)} items, {len(self.recipes)} recipes, "
              f"{len(self.layers)} layers.")

    # -----------------------------------------------------------------------
    # Build inverted indexes
    # -----------------------------------------------------------------------

    def _build_indexes(self):
        item_tags: dict[str, Any] = self.tags.get("item", {})

        # tag name → list of item ids that have that tag
        self.tag_to_items: dict[str, list[str]] = {}
        for tag_name, members in item_tags.items():
            self.tag_to_items[tag_name] = members

        # item id → list of tag names that contain it
        self.item_to_tags: dict[str, list[str]] = defaultdict(list)
        for tag_name, members in item_tags.items():
            for item_id in members:
                self.item_to_tags[item_id].append(tag_name)

        # result item id → list of recipe ids
        self.recipes_by_result: dict[str, list[str]] = defaultdict(list)
        # ingredient item id → list of recipe ids where it appears
        self.recipes_using_item: dict[str, list[str]] = defaultdict(list)
        # (item, recipe) → the recipe field naming it, for items a recipe needs but other fields than the ingredients
        # hold: a sieve's mesh, a catalyst, a tool. Kept out of _recipe_ingredient_ids so progression math is unchanged.
        self.recipe_roles: dict[tuple[str, str], str] = {}
        # tag → recipes taking it as an ingredient. recipes_using_item files a tag slot under the tag's first member
        # only (progression math); the item page's Used in reads this to list every recipe that takes one of its tags.
        self.recipes_using_tag: dict[str, list[str]] = defaultdict(list)

        for recipe_id, recipe in self.recipes.items():
            result_id = _recipe_result_id(recipe)
            if result_id:
                self.recipes_by_result[result_id].append(recipe_id)
            for tag in _recipe_ingredient_tags(recipe):
                if recipe_id not in self.recipes_using_tag[tag]:
                    self.recipes_using_tag[tag].append(recipe_id)
            for ing_id in _recipe_ingredient_ids(recipe, item_tags):
                self.recipes_using_item[ing_id].append(recipe_id)
            for role, tool_id in _recipe_tool_ids(recipe, item_tags):
                if recipe_id not in self.recipes_using_item[tool_id]:
                    self.recipes_using_item[tool_id].append(recipe_id)
                    self.recipe_roles[(tool_id, recipe_id)] = role

        # Build display-name search tokens for every item
        # {id_lower: id, name_lower: id, mod_lower: id}
        self._search_tokens: list[tuple[str, str, str, str]] = []
        for item_id in self.items:
            mod = _display_name(item_id)[0]
            name = self.name_of(item_id)
            tok = f"{item_id.lower()} {name.lower()} {mod.lower()}"
            self._search_tokens.append((item_id, mod, name, tok))

    # -----------------------------------------------------------------------
    # Provisional layering (BFS; no tool-level logic; CP-642 not merged)
    # -----------------------------------------------------------------------

    def _harvest_recipes(self, raw: set) -> tuple[list, set]:
        """Raw items that only come from blocks needing a tool become 'harvest with that tool' recipes (layering/harvest.py)."""
        cap = self.ref.workspace_dir / "capture" / "mod"
        try:
            blocks = json.loads((cap / "blocks.json").read_text(encoding="utf-8"))["data"]["blocks"]
            items = json.loads((cap / "items.json").read_text(encoding="utf-8"))["data"]["items"]
        except (OSError, ValueError, KeyError):
            return [], set()
        requires = {b["id"]: bool(b.get("requiresTool")) for b in blocks}
        levels = {}
        for it in items:
            if it.get("maxStack") != 1:
                continue
            probed = _cmp.tool_stats(it.get("tool")).get("level")
            lv = _harvest.TIERS.index(probed) if probed in _harvest.TIERS else _harvest.tool_level(it.get("components", {}).get("minecraft:tool", ""))
            if lv is not None:
                levels[it["id"]] = lv
        block_tags = self.tags.get("block") or {}
        if not block_tags:                         # the snapshot may carry no block tags; the game mod's capture does
            try:
                block_tags = json.loads((cap / "tags.json").read_text(encoding="utf-8"))["data"].get("block", {})
            except (OSError, ValueError, KeyError):
                block_tags = {}
        tools = _harvest.tools_for(self.tags.get("item", {}), levels)
        return _harvest.recipes(raw, set(requires), requires, block_tags, self._loot_index(), tools)

    def _compute_layers(self):
        """Simple recipe-reachability BFS. Marks as provisional."""
        reachable: set[str] = set()

        # Layer 0: raw materials, what the overworld gives by hand or with simple tools (layering/raw.py)
        self.layers_config = _layers_config(self.ref.workspace_dir / "layers.json")
        self.stations = _StationMap(set(self.items), self.tags.get("item", {}), self.ref.workspace_dir / "stations.json",
                                      jei_file=self.ref.workspace_dir / "capture" / "mod" / "jei.json")
        raw = _raw_items(set(self.items), self.tags.get("item", {}), self.sources, self.layers_config) | {_mapping.WORLD}
        self.hand_sources = _mapping.load_sources(self.ref.workspace_dir / "sources.json")
        for k in ("_check_given", "_stuck_cache", "_by_out", "_roots_cache", "_uses", "_cats", "_review", "_conflicts", "_cfg_index"):
            self.__dict__.pop(k, None)
        harvest, self.harvest_gated = [], set()
        if self.layers_config.get("harvest_needs_tools", True):
            harvest, self.harvest_gated = self._harvest_recipes(raw)
            raw = raw - self.harvest_gated
        self.given_items = raw | set(self.hand_sources)     # had without a recipe; read by check_recipe
        depth = {i: d for i, d in _compute_depths(list(self.recipes.values()) + _runtime_recipes(self.ref.workspace_dir / "capture" / "mod" / "jei.json", set(self.items)) + _mapping.source_recipes(self.hand_sources) + harvest, self.tags.get("item", {}), raw, mods={i.split(':')[0] for i in self.items}, stations=self.stations).items() if i in self.items}
        top = max(depth.values(), default=0)
        self.layers: list[list[str]] = [sorted(i for i, d in depth.items() if d == n) for n in range(top + 1)]
        item_to_layer: dict[str, int] = depth

        self.item_to_layer: dict[str, int] = item_to_layer

        self.layer_to_tier: dict[int, str] = {}
        cuts = self.milestones.get("cuts", [])
        for cut in cuts:
            tier_id = cut.get("tier") or cut.get("id")
            start_layer = cut.get("layer", 0)
            if tier_id and isinstance(start_layer, int):
                self.layer_to_tier[start_layer] = tier_id

        self.item_to_tier: dict[str, str] = {}
        self.index_ages()

    def index_ages(self):
        """item -> the age (tier id) it is listed in, rebuilt after any change to the ages."""
        self.item_to_tier = {}
        self.__dict__.pop("_item_ages", None)
        self.__dict__.pop("_item_gates", None)
        self.__dict__.pop("_age_map", None)
        for tier in self.milestones.get("tiers", []):
            tier_id = tier.get("id")
            if not tier_id:
                continue
            for entry in list(tier.get("shared", [])) + [e for es in tier.get("cells", {}).values() for e in es]:
                item_id = entry.get("item") if isinstance(entry, dict) else entry
                if item_id:
                    self.item_to_tier[item_id] = tier_id

    # -----------------------------------------------------------------------
    # API helpers
    # -----------------------------------------------------------------------

    def all_items(self, q: str = "", source: str = "all", offset: int = 0, limit: int = 300) -> dict:
        """Every item in the pack A to Z by name (source: all, mods, vanilla), a page of it, and where each letter starts."""
        key = "_allitems"
        if key not in self.__dict__:
            self._allitems = sorted(((self.name_of(i), i) for i in self.items), key=lambda x: (str(x[0]).lower(), x[1]))
        rows = self._allitems
        if source in ("mods", "vanilla"):
            rows = [r for r in rows if r[1].startswith("minecraft:") == (source == "vanilla")]
        if q.strip():
            ql = q.lower().strip()
            rows = [r for r in rows if ql in str(r[0]).lower() or ql in r[1].lower()]
        letters: dict[str, int] = {}
        for n, (name, _) in enumerate(rows):
            c = str(name)[:1].upper()
            letters.setdefault(c if c.isalpha() else "#", n)
        page = rows[offset:offset + limit]
        return {"total": len(rows), "offset": offset, "limit": limit, "letters": letters,
                "items": [{"id": i, "name": name, "mod": _mod_display(self.items.get(i, {}).get("mod") or i.split(":")[0])} for name, i in page]}

    def search_items(self, q: str, mod: str, tag: str, tier: str, limit: int,
                     layer: str = "", offset: int = 0) -> tuple[list[dict], int]:
        q_lower = q.lower().strip()
        mod_lower = mod.lower().strip()
        tag_lower = tag.lower().strip()
        tier_lower = tier.lower().strip()
        layer_int: int | None = None
        if layer.strip():
            try:
                layer_int = int(layer.strip())
            except ValueError:
                pass

        if tag_lower:
            candidates = self.tag_to_items.get(tag_lower, [])
            if q_lower:
                candidates = [i for i in candidates if q_lower in i.lower()]
            if mod_lower:
                candidates = [i for i in candidates
                              if self.items.get(i, {}).get("mod", "").lower() == mod_lower]
            if tier_lower:
                candidates = [i for i in candidates
                              if self.item_to_tier.get(i, "").lower() == tier_lower]
            if layer_int is not None:
                candidates = [i for i in candidates
                              if self.item_to_layer.get(i) == layer_int]
            total = len(candidates)
            return [self._item_summary(i) for i in candidates[offset:offset+limit]], total

        if layer_int is not None:
            layer_items = self.layers[layer_int] if layer_int < len(self.layers) else []
            candidates = list(layer_items)
            if mod_lower:
                candidates = [i for i in candidates
                              if self.items.get(i, {}).get("mod", "").lower() == mod_lower]
            if tier_lower:
                candidates = [i for i in candidates
                              if self.item_to_tier.get(i, "").lower() == tier_lower]
            if q_lower:
                candidates = [i for i in candidates if q_lower in i.lower()]
            total = len(candidates)
            return [self._item_summary(i) for i in candidates[offset:offset+limit]], total

        q_terms = q_lower.split() if q_lower else []
        all_ids = []
        for item_id, item_mod, item_name, tok in self._search_tokens:
            if mod_lower and item_mod.lower() != mod_lower:
                continue
            if tier_lower and self.item_to_tier.get(item_id, "").lower() != tier_lower:
                continue
            if q_terms and not all(t in tok for t in q_terms):
                continue
            all_ids.append(item_id)
        total = len(all_ids)
        return [self._item_summary(i) for i in all_ids[offset:offset+limit]], total

    def get_mods(self) -> list[dict]:
        from collections import Counter
        counts: Counter = Counter()
        for item in self.items.values():
            mod_id = item.get("mod", "unknown")
            counts[mod_id] += 1
        return sorted(
            [{"id": mid, "name": _mod_display(mid), "count": c}
             for mid, c in counts.items()],
            key=lambda x: x["name"].lower(),
        )

    def _item_summary(self, item_id: str) -> dict:
        item = self.items.get(item_id, {})
        mod = _display_name(item_id)[0]
        name = self.name_of(item_id)
        result = {
            "id": item_id,
            "name": name,
            "mod": _mod_display(item.get("mod") or mod),
            "mod_id": item.get("mod") or mod,
            "stack": item.get("stack", 1),
        }
        layer = self.item_to_layer.get(item_id)
        if layer is not None:
            result["layer"] = layer
        tier = self.item_to_tier.get(item_id)
        if tier is not None:
            result["tier"] = tier
        return result

    def get_item_detail(self, item_id: str, used_limit: int = 50) -> dict | None:
        if item_id not in self.items:
            return None
        summary = self._item_summary(item_id)
        summary["tags"] = self.item_to_tags.get(item_id, [])[:30]
        summary["categories"] = self.categories()["items"].get(item_id, {})
        summary["settings"] = self.item_settings(item_id)

        made_by = []
        for recipe_id in self.recipes_by_result.get(item_id, [])[:100]:
            made_by.append(_recipe_summary(recipe_id, self.recipes[recipe_id], self.name_of))
        summary["made_by"] = made_by
        summary["deleted_recipes"] = [
            rid for rid, e in self.edit_store.recipes.items()
            if e["op"] == "delete" and _recipe_result_id(self.original_recipes.get(rid, {})) == item_id]

        all_uses = list(dict.fromkeys(self.recipes_using_item.get(item_id, []) +
                                      [r for t in self.item_to_tags.get(item_id, []) for r in self.recipes_using_tag.get(t, [])]))
        used_in = []
        for recipe_id in all_uses[:used_limit]:
            recipe = self.recipes[recipe_id]
            used_in.append({**_recipe_summary(recipe_id, recipe, self.name_of),
                            "role": self.recipe_roles.get((item_id, recipe_id))})
        summary["used_in"] = used_in
        summary["used_in_total"] = len(all_uses)
        mods = {r["id"].split(":")[0] for r in made_by + used_in}
        summary["mod_names"] = {m: ("Vanilla Minecraft" if m == "minecraft" else self._name(m)) for m in mods}
        return summary

    def get_recipe_tree(self, item_id: str, max_depth: int) -> dict:
        item_tags = self.tags.get("item", {})
        visited: set[str] = set()

        def expand(iid: str, depth: int) -> dict:
            name = self.name_of(iid)
            node: dict = {
                "id": iid,
                "name": name,
                "layer": self.item_to_layer.get(iid),
                "tier": self.item_to_tier.get(iid),
                "children": [],
            }
            if depth >= max_depth or iid in visited:
                return node
            visited.add(iid)
            recipe_ids = self.recipes_by_result.get(iid, [])
            if not recipe_ids:
                return node
            recipe_id = recipe_ids[0]
            recipe = self.recipes[recipe_id]
            node["recipe_id"] = recipe_id
            node["recipe_type"] = recipe.get("type", "?")
            node["recipe_count"] = recipe.get("result", {}).get("count", 1) if isinstance(recipe.get("result"), dict) else 1
            inputs = _recipe_ingredient_ids(recipe, item_tags)
            seen_inputs = set()
            for ing_id in inputs:
                if ing_id in seen_inputs:
                    continue
                seen_inputs.add(ing_id)
                node["children"].append(expand(ing_id, depth + 1))
            return node

        return expand(item_id, 0)

    def _index(self):
        if "_by_out" not in self.__dict__:
            self._by_out = _recipe_index(self.recipes.values(), self.tags.get("item", {}), {i.split(":")[0] for i in self.items})
        return self._by_out

    def _depth_for_blockers(self) -> dict:
        return {**self.item_to_layer, "fluid:minecraft:water": 0, "fluid:minecraft:lava": 0}

    def _roots(self) -> dict:
        if "_roots_cache" not in self.__dict__:
            idx = self._index()
            unreached = [i for i in self.items if i not in self.item_to_layer]
            self._roots_cache = _mapping.roots(unreached, idx, self.tags.get("item", {}), self._depth_for_blockers(), self.stations)
            holds: dict[str, int] = {}
            for root, _ in self._roots_cache.values():
                holds[root] = holds.get(root, 0) + 1
            self._holds = holds
        return self._roots_cache

    def mapping(self, q: str = "", status: str = "roots", limit: int = 200, offset: int = 0) -> dict:
        """Items with no known way to be made (and the ones a person has mapped by hand), most useful to fix first."""
        roots = self._roots()
        if "_uses" not in self.__dict__:
            self._uses = _mapping.usage_counts(self.recipes.values(), self.tags.get("item", {}), {i.split(":")[0] for i in self.items})
        idx = self._index()
        counts = {"roots": 0, "no_recipe": 0, "blocked": 0, "mapped": len(self.hand_sources), "loot": 0}
        lix = self._loot_index()
        nat = lambda i: len(_loot.natural(lix.get(i, [])))
        rows = []
        for iid in self.items:
            if iid in self.item_to_layer and iid not in self.hand_sources:
                continue
            if iid in self.hand_sources:
                st = "mapped"
            else:
                st = "no_recipe" if not idx.get(iid) else "blocked"
                counts[st] += 1
                if roots[iid][0] == iid:
                    counts["roots"] += 1
            root = roots.get(iid, (iid, []))[0]
            is_root = iid in roots and root == iid
            n_loot = nat(iid)
            if st == "no_recipe" and n_loot:
                counts["loot"] += 1
            if status == "loot" and not (st == "no_recipe" and n_loot):
                continue
            if status == "roots" and not (is_root and st != "mapped"):
                continue
            if status in ("no_recipe", "blocked", "mapped") and st != status:
                continue
            name = self.name_of(iid)
            if q and q.lower() not in (name + " " + iid).lower():
                continue
            src = self.hand_sources.get(iid, {})
            rows.append({"id": iid, "name": name, "mod": _mod_display(self.items[iid].get("mod") or iid.split(":")[0]),
                         "status": st, "used_in": self._uses.get(iid, 0), "makes": len(idx.get(iid, [])), "loot": n_loot,
                         "holds_up": self._holds.get(iid, 0) if is_root else 0,
                         "root": self.name_of(root) if root != iid else "", "root_id": root if root != iid else "",
                         "how": src.get("how", ""), "needs": src.get("needs", [])})
        rows.sort(key=lambda r: (-r["holds_up"], -r["used_in"], r["name"]))
        return {"total": len(rows), "counts": counts, "rows": rows[offset:offset + limit]}

    def machines(self, q: str = "", status: str = "none", limit: int = 200) -> dict:
        """Every recipe type in the pack with the machine it is made in, the unmapped ones first."""
        if "_types" not in self.__dict__:
            types: dict[str, dict] = {}
            for rid, r in self.recipes.items():
                t = r.get("type") or "?"
                e = types.setdefault(t, {"count": 0, "outs": []})
                e["count"] += 1
                if len(e["outs"]) < 3:
                    o = _recipe_result_id(r)
                    if o:
                        e["outs"].append(o)
            self._types = types
        counts = {"none": 0, "mapped": 0, "guess": 0, "free": 0, "all": 0}
        rows = []
        for t, e in self._types.items():
            src, alts = self.stations.describe(t)
            st = {"pack": "mapped", "jei": "mapped", "shared": "mapped", "guess": "guess", "free": "free", "none": "none"}[src]
            if src in ("pack", "shared") and not alts:
                st = "free"
            slots = self.stations.slots(t)
            depth = None
            if slots:
                ds = [min((self.item_to_layer[a] for a in sl if a in self.item_to_layer), default=None) for sl in slots]
                depth = None if any(d is None for d in ds) else max(ds)
            counts[st] += 1; counts["all"] += 1
            if status != "all" and st != status:
                continue
            ns = t.rpartition(":")[0] or "minecraft"
            name = t.rpartition(":")[2]
            if q and q.lower() not in t.lower():
                continue
            rows.append({"type": t, "mod": _mod_display(ns), "short": name, "count": e["count"], "status": st, "source": src,
                         "stations": [a if isinstance(a, str) else " + ".join(a) for a in alts],
                         "depth": depth, "reachable": (depth is not None) if slots else None,
                         "outs": [self.name_of(o) for o in e["outs"]]})
        rows.sort(key=lambda r: (-r["count"], r["type"]))
        return {"total": len(rows), "counts": counts, "rows": rows[:limit]}

    def item_sources(self, item: str) -> dict:
        """Which mods (alone or as a pair) make an item, from the headless runs."""
        d = self.ref.workspace_dir / "headless"
        if not d.is_dir():
            return {"has_data": False, "item": item}
        files = list(d.glob("*/run.json"))
        stamp = (len(files), max((f.stat().st_mtime for f in files), default=0))
        if self.__dict__.get("_src_stamp") != stamp:
            self._src = _sources.Sources(d)
            self._src_stamp = stamp
        return self._src.get(item)

    def issues(self, kind: str = "recipes", q: str = "") -> dict:
        """Problems in the game's last log: recipes that failed to load, and other errors and warnings grouped by mod."""
        log = self.ref.workspace_dir / "capture" / "mod" / "latest.log"
        if not log.is_file() and self.ref.mc_dir:
            log = self.ref.mc_dir / "logs" / "latest.log"
        if not log.is_file():
            return {"has_data": False}
        stamp = (str(log), log.stat().st_mtime)
        if self.__dict__.get("_issues_stamp") != stamp:
            self._issues = _logs.issues(log, {i.split(":")[0] for i in self.items})
            self._issues_stamp = stamp
        d = self._issues
        ql = q.lower().strip()
        if kind == "recipes":                       # the game itself failed to load them
            rows = [e for e in d["recipes"] if "game" in e["sources"]]
        elif kind == "kubejs":                      # only KubeJS could not parse them; the game loaded them (usually harmless)
            rows = [e for e in d["recipes"] if "game" not in e["sources"]]
        else:
            rows = [e for e in d["other"] if kind == "all" or e["level"] == kind]
        rows = [e for e in rows if not ql or ql in (e["mod"] + " " + e.get("id", "") + " " + e["message"]).lower()]
        by_mod: dict = {}
        for e in rows:
            by_mod[e["mod"]] = by_mod.get(e["mod"], 0) + e.get("count", 1)
        return {"has_data": True, "counts": d["counts"], "kind": kind, "total": len(rows), "rows": rows[:500],
                "by_mod": sorted(by_mod.items(), key=lambda t: -t[1])[:12], "log": str(log)}

    def configs(self, q: str = "", status: str = "all", limit: int = 300) -> dict:
        """Every setting in the pack's TOML configs (from the game mod's configs.json)."""
        if "_cfg_rows" not in self.__dict__:
            self._cfg_rows = _configs.load(self.ref.workspace_dir / "capture" / "mod" / "configs.json", {i.split(":")[0] for i in self.items})
        rows = self._cfg_rows
        counts = {"changed": sum(1 for r in rows if r["changed"]), "ranged": sum(1 for r in rows if r["range"]), "all": len(rows)}
        ql = q.lower().strip()
        out = [r for r in rows if (status == "all" or (status == "changed" and r["changed"]) or (status == "ranged" and r["range"]))
               and (not ql or ql in (r["mod"] + " " + r["file"] + " " + r["key"] + " " + r["comment"]).lower())]
        return {"has_data": bool(rows), "counts": counts, "total": len(out), "rows": out[:limit]}

    def _headless_stamp(self):
        d = self.ref.workspace_dir / "headless"
        files = list(d.glob("*/run.json")) if d.is_dir() else []
        return (len(files), max((f.stat().st_mtime for f in files), default=0))

    def impact(self) -> dict:
        """What each headless run captured and added (python3 -m headless series ...). Summarizing reads every run's
        capture (seconds), so the summary is kept on disk in the pack's cache folder until a run changes."""
        d = self.ref.workspace_dir / "headless"
        if not d.is_dir():
            return {"has_data": False}
        stamp = self._headless_stamp()
        if self.__dict__.get("_impact_stamp") != stamp:
            s = _impact.summarize_cached(d, self.ref.workspace_dir / "cache" / "impact.json")
            s["has_data"] = bool(s["runs"])
            self._impact, self._impact_stamp = s, stamp
        return self._impact

    # ---- mod cards: what each mod is, what it needs, and what the pack loses without it
    def pack_issues(self, kind: str = "", q: str = "") -> dict:
        """Everything wrong that the captured data can show, in one ranked list."""
        found: list[dict] = []
        log = self.issues("recipes")
        if log.get("has_data"):
            by: dict[str, list[str]] = {}
            for e in log["rows"]:
                by.setdefault(e["mod"], []).append(e["id"])
            found += _pi.recipe_failures(by)
        rows, idx, lix = [], self._index(), self._loot_index()
        for item, qs in self._quest_items().items():
            if item.startswith("#"):
                continue
            for qq in qs:
                if qq["role"] != "task":
                    continue
                if item not in self.items:
                    state = "missing"
                elif (item not in self.item_to_layer and item not in self.hand_sources and not idx.get(item)
                      and not _loot.natural(lix.get(item, []))):
                    state = "unmade"
                else:
                    continue
                rows.append({"item": item, "quest": qq["title"], "chapter": qq["chapter"], "state": state})
        found += _pi.quest_items(rows, {i: self.name_of(i) for i in {r["item"] for r in rows}})
        kv = self.keybindings(status="all", limit=10000)
        if kv.get("has_data"):
            keys = self._keys_view[1]
            ov = {r["id"]: r["owner"] for r in kv["rows"]}
            found += _pi.key_conflicts(_keys.conflicts(keys), ov, {r["id"]: r["name"] for r in kv["rows"]})
        runs = self.impact().get("runs") or []
        found += _pi.failed_starts(runs) + _pi.noisy_mods(runs) + _pi.tier_breaks(self.violations.get("violations", []))
        found = _pi.rank(found)
        total = _pi.summary(found)
        ql = q.lower().strip()
        shown = [i for i in found if (not kind or i["kind"] == kind or i["severity"] == kind)
                 and (not ql or ql in (i["title"] + " " + i["mod"] + " " + i["detail"]).lower())]
        return {"has_data": True, "summary": total, "total": len(shown), "issues": shown[:600]}

    def _route_depth(self, r: dict):
        """The layer at which a recipe becomes possible: its deepest ingredient (the easiest alternative in each slot) and its machine."""
        lay, tags = self.item_to_layer, self.tags.get("item", {})
        ds = []
        for sl in (*_mc.slots(r, tags), *(self.stations.slots(r.get("type", "")) or [])):
            v = [lay[a] for a in sl if a in lay]
            if not v:
                return None
            ds.append(min(v))
        return max(ds) if ds else None

    def overlap(self, view: str = "mods", q: str = "", hide_base: bool = True, timing: str = "") -> dict:
        """Which items several mods can make, and per mod how much of what it makes nobody else does."""
        if "_routes" not in self.__dict__:
            def results(r):
                out: set = set()
                _sources._walk(r, out)
                return out
            self._routes = _ov.routes(self.recipes, results)
            self._route_layers = _ov.depths(self.recipes, results, self._route_depth)
            self._route_facts = _ov.details(self.recipes)
        skip = _ov.BASE if hide_base else set()
        ql = q.lower().strip()
        if view == "items":
            rows = _ov.shared(self._routes, skip)
            tiers = self.get_tier_board()["columns"]
            out = []
            for r in rows:
                if ql and ql not in (r["item"] + " " + self.name_of(r["item"]) + " " + " ".join(r["owners"])).lower():
                    continue
                lay = {o: d for o, d in self._route_layers.get(r["item"], {}).items() if o in r["owners"]}
                sp = _ov.spread(lay)
                if timing == "apart" and not (sp is not None and sp >= 3):
                    continue
                if timing == "together" and not (sp is not None and sp <= 1):
                    continue
                facts = {o: f for o, f in self._route_facts.get(r["item"], {}).items() if o in r["owners"]}
                out.append(dict(r, name=self.name_of(r["item"]), layers=lay, spread=sp, facts=facts,
                                tiers={o: _ov.tier_name(d, tiers) for o, d in lay.items()}))
            if timing:
                out.sort(key=lambda r: (-(r["spread"] or 0) if timing == "apart" else (r["spread"] or 0), -r["n"], r["item"]))
            return {"has_data": True, "view": "items", "total": len(out), "rows": out[:300]}
        rows = _ov.coverage(self._routes, skip)
        rows = [dict(r, name=_mod_display(r["mod"]),
                     only_names=[self.name_of(i) for i in r["only_sample"]], shared_names=[self.name_of(i) for i in r["shared_sample"]])
                for r in rows if not ql or ql in (r["mod"] + " " + _mod_display(r["mod"])).lower()]
        return {"has_data": True, "view": "mods", "total": len(rows), "rows": rows[:400]}

    # ---- compare: groups of items that do one job, side by side
    def _compare_file(self):
        return self.ref.workspace_dir / "compare.json"

    def _cap_json(self, name: str):
        try:
            return json.loads((self.ref.workspace_dir / "capture" / "mod" / name).read_text(encoding="utf-8")).get("data", {})
        except (OSError, ValueError):
            return {}

    def _cmp_data(self) -> dict:
        if "_cmp" not in self.__dict__:
            self._cmp = {"tips": {i["id"]: i["lines"] for i in self._cap_json("tooltips.json").get("items", [])},
                         "comp": {i["id"]: i for i in self._cap_json("items.json").get("items", []) if i.get("maxStack") == 1},
                         "emc": {e["id"]: e["emc"] for e in self._cap_json("emc.json").get("emc", [])}, "craft": {}}
            for r in self.recipes.values():
                res = r.get("result")
                rid = res.get("id") if isinstance(res, dict) else res if isinstance(res, str) else None
                if rid and str(r.get("type", "")).endswith(("crafting_shaped", "crafting_shapeless")):
                    self._cmp["craft"].setdefault(rid, r)
            g = self.generators()
            row = next((r for r in g.get("rows", []) if r["result"] == "minecraft:cobblestone"), None)
            self._cmp["gen"] = ({t["id"]: rate for t, rate in zip(g["tiers"], row["rates"])} if row else {})
        return self._cmp

    @property
    def library_dir(self) -> Path:
        """Shared by every pack: what you know about mods outlives any one pack."""
        return self.ref.workspace_dir.parent / "library"

    def library(self, mod: str) -> dict:
        try:
            return {"has_data": True, **_lib.load(self.library_dir, mod), "setup_choices": _lib.SETUP, "upkeep_choices": _lib.UPKEEP}
        except ValueError as e:
            return {"has_data": False, "error": str(e)}

    def pack_minecraft(self) -> str:
        try:
            return json.loads((self.ref.workspace_dir / "capture" / "mod" / "items.json").read_text(encoding="utf-8")).get("minecraft", "")
        except (OSError, ValueError):
            return ""

    def recommend(self, mod: str, lib: dict) -> dict:
        """Why a library mod would (or would not) suit this pack: it builds on or works with the pack's mods, its recipes use
        them, or it adds a kind of thing the pack has little of; and whether it can load here at all."""
        here = self._pack_mod_ids()
        cats = self.categories()
        ver = (lib.get("versions") or {}).get(lib.get("latest"), {})
        why, blocked = [], []
        mc = self.pack_minecraft()
        if ver:
            if mc and mc not in _mc_supports(ver.get("mc", "")):
                blocked.append(f"not built for Minecraft {mc}")
            if ver.get("loader") and ver["loader"] != "NeoForge":
                blocked.append(f"{ver['loader']} only")
            missing = [d["id"] for d in ver.get("deps", []) if d.get("type") == "required" and d["id"] not in here]
            if missing:
                blocked.append("needs " + ", ".join(missing))
            for d in ver.get("deps", []):
                if d["id"] in here and d["id"] in cats["anchors"]:
                    why.append(("add-on for " if d.get("type") == "required" else "works with ") + cats["anchors"][d["id"]])
            for m in ver.get("works_with", {}):
                if m in here:
                    why.append("has content for " + _mod_display(m))
        elif lib.get("loaders") and ("NeoForge" not in lib["loaders"] or "no NeoForge" in lib["loaders"]):
            blocked.append("no NeoForge build")
        rv = self.review_data().get(mod)
        if rv:
            why += [f"its recipes use {_mod_display(m)} ({n})" for m, n in rv["links"][:3]]
            pack_count = Counter(c["name"] for v in cats["mods"].values() for c in v.get("adds", []))
            for c in rv["categories"]["adds"]:
                if c["source"] == "items" and pack_count.get(c["name"], 0) < 3:
                    why.append(f"adds {c['name']}, which the pack has little of")
        return {"why": list(dict.fromkeys(why)), "blocked": blocked}

    def library_list(self) -> dict:
        """Library mods that are not in this pack (candidates, ones to review, ones kept from other packs)."""
        here = {i.split(":")[0] for i in self.items}
        out = []
        for mod in _lib.known(self.library_dir):
            if mod in here:
                continue
            d = _lib.load(self.library_dir, mod)
            if any(self.ref.name in v.get("packs", []) for v in d.get("versions", {}).values()):
                continue                                   # scanned from this pack's jars: it is here, just adds no items
            out.append({"id": mod, "name": d.get("name", mod), "status": d.get("status", ""), "summary": d.get("summary", ""),
                        "loaders": d.get("loaders", ""), "license": d.get("license", ""), "links": d.get("links", {}),
                        **{k: v for k, v in self._lib_brief(mod).items() if k in ("logo", "mc", "mc_ok", "loader", "themes")},
                        "recommend": self.recommend(mod, d), **self.ties(mod),
                        "categories": (self.review_data().get(mod) or {}).get("categories", {}).get("adds", []),
                        "items": len((self.review_data().get(mod) or {}).get("items", []))})
        return {"mods": sorted(out, key=lambda m: (m["status"] != "to review", m["name"].lower()))}

    def library_save(self, body: dict) -> str | None:
        try:
            _lib.update(self.library_dir, str(body.get("mod", "")), body.get("fields"), body.get("item"), body.get("facts"))
        except ValueError as e:
            return str(e)
        if "categories" in (body.get("facts") or {}) or "categories" in (body.get("fields") or {}):
            self.__dict__.pop("_cats", None)            # the mod's categories are rebuilt from its items
        self.__dict__.pop("_reports", None)
        return None

    def mod_leans(self) -> dict[str, Counter]:
        """Per mod: how many of its items carry a label in each group (an item counts once per group)."""
        if "_leans" not in self.__dict__ or self._leans[0] is not self.categories():
            cats = self.categories()
            out: dict[str, Counter] = {}
            for i, it in self.items.items():
                gs = {_cat.label_group(c) for c in (cats["items"].get(i) or {}).get("categories", [])}
                if gs:
                    out.setdefault(it.get("mod", i.split(":")[0]), Counter()).update(gs)
            self._leans = (cats, out)
        return self._leans[1]

    def pack_lean(self) -> dict:
        """What the pack mostly is: each mod has one vote, split across its groups by its items' share
        (a mod 52% Technology gives Technology 0.52), so the groups add up to the number of mods."""
        votes: dict[str, float] = {}
        share: dict[str, dict[str, float]] = {}
        leans = {m: c for m, c in self.mod_leans().items() if m != "minecraft"}
        for mod, c in leans.items():
            total = sum(c.values())
            for g, n in c.items():
                share.setdefault(g, {})[mod] = n / total
                votes[g] = votes.get(g, 0.0) + n / total
        order = sorted(votes, key=lambda g: (-votes[g], g))
        return {"mods": len(leans),
                "groups": [{"group": g, "mods": round(votes[g], 1), "color": _cat.GROUP_COLORS[g],
                            "sample": sorted(share[g], key=lambda m: (-share[g][m], m))[:12]} for g in order]}

    REPORTS = (
        ("items-no-cats", "item", "Items with no category", "Nothing guessed and nothing labelled: open one and label it on its Categories tab."),
        ("items-no-picture", "item", "Items with no picture", "No texture captured for it, so it shows a blank or a letter."),
        ("items-no-tags", "item", "Items with no tags", "In no item tag, so no recipe or JEI group can take it as \"any of these\"."),
        ("mods-no-cats", "mod", "Mods with no category", "Neither its items nor its description gave it a category."),
        ("mods-no-library", "mod", "Mods with no library data", "No summary and no links in the mod library yet. Only mods that are a jar of their own: libraries bundled inside another mod come with it."),
        ("mods-no-tags", "mod", "Mods that name no tags", "It adds items but no #mod:... tag of its own."),
    )

    def _report_rows(self, rid: str) -> list[dict]:
        """One report's rows: {id, name, mod, note}, A to Z by name."""
        tagged = {i for m in self.tags.get("item", {}).values() for i in m if isinstance(i, str)}
        cats = self.categories()
        mods = {it.get("mod", i.split(":")[0]) for i, it in self.items.items()}
        rows: list[dict] = []
        if rid == "items-no-tags":
            rows = [{"id": i} for i in self.items if i not in tagged]
        elif rid == "items-no-cats":
            rows = [{"id": i} for i in self.items if not (cats["items"].get(i) or {}).get("categories")]
        elif rid == "items-no-picture":
            tex = self.textures_dir
            rows = [{"id": i} for i in self.items if ":" in i and not (tex / i.split(":")[0] / (i.split(":", 1)[1] + ".png")).is_file()]
        elif rid == "mods-no-tags":
            named = {t.split(":")[0] for t in self.tags.get("item", {})}
            rows = [{"id": m} for m in mods if m not in named and m != "minecraft"]
        elif rid == "mods-no-cats":
            rows = [{"id": m} for m, c in cats["mods"].items() if not c.get("adds")]
        elif rid == "mods-no-library":
            rows = []
            for m in self.own_jar_mods() & {x["id"] for x in self._mod_graph()[0]}:               # bundled libraries and the platform come with something else: nothing to describe
                lib = _lib.load(self.library_dir, m) if _lib._ID.match(m) else {}
                if not lib.get("summary") and not lib.get("links"):
                    rows.append({"id": m})
        kind = next((k for r, k, *_ in self.REPORTS if r == rid), "item")
        for r in rows:
            if kind == "item":
                r.update(name=self.name_of(r["id"]), mod=self.items.get(r["id"], {}).get("mod", r["id"].split(":")[0]))
            else:
                r.update(name=_mod_display(r["id"]), items=sum(1 for i, it in self.items.items() if it.get("mod", i.split(":")[0]) == r["id"]) if rid != "mods-no-library" else None)
        return sorted(rows, key=lambda r: (str(r["name"]).lower(), r["id"]))

    def reports(self) -> list[dict]:
        """Every report with its size, for the Reports page and its rail."""
        if "_reports" not in self.__dict__:
            self._reports = {r: self._report_rows(r) for r, *_ in self.REPORTS}
        return [{"id": r, "kind": k, "title": t, "what": w, "count": len(self._reports[r])} for r, k, t, w in self.REPORTS]

    def report(self, rid: str, q: str = "", offset: int = 0, limit: int = 200) -> dict:
        """One report, filtered and paged. Item reports that can be fixed in bulk say how (fix: tags or categories)."""
        self.reports()
        meta = next((x for x in self.reports() if x["id"] == rid), None)
        if not meta:
            return {"error": "no such report"}
        rows = self._reports[rid]
        if q:
            ql = q.lower()
            rows = [r for r in rows if ql in r["id"].lower() or ql in str(r["name"]).lower()]
        mods = sorted({r.get("mod") for r in rows if r.get("mod")})
        fix = {"items-no-tags": "tags", "items-no-cats": "categories", "mods-no-cats": "mod-categories", "mods-no-library": "modrinth"}.get(rid)
        groups = {g: list(ls) + (list(self.MOD_ONLY_LABELS) if g == "Other" and fix == "mod-categories" else []) for g, ls in _cat.ITEM_GROUPS.items()}
        return {**meta, "total": len(rows), "rows": rows[offset:offset + limit], "offset": offset, "mods": mods, "fix": fix,
                **({"groups": groups, "group_colors": _cat.GROUP_COLORS, "definitions": _cat.DEFINITIONS} if fix in ("categories", "mod-categories") else {})}

    def label_items(self, items, categories, mode: str = "add") -> tuple[dict | None, str | None]:
        """Label many items at once (from a report): add the categories to each item's own labels, or set them."""
        if not isinstance(items, list) or not items or not all(isinstance(i, str) for i in items):
            return None, "items must be a list of item ids"
        if not isinstance(categories, list) or not categories:
            return None, "pick at least one category"
        known = {x for ls in _cat.ITEM_GROUPS.values() for x in ls}
        bad = [c for c in categories if c not in known]
        if bad:
            return None, f"not a category: {', '.join(bad)}"
        unknown = [i for i in items if i not in self.items]
        if unknown:
            return None, f"not items in this pack: {', '.join(unknown[:10])}"
        libc: dict = {}
        for i in items:
            mod = i.partition(":")[0]
            if not _lib._ID.match(mod):
                continue
            own = [] if mode == "set" else _lib.item_facts(self.library_dir, i, libc).get("categories", [])
            _lib.update(self.library_dir, mod, item=i, facts={"categories": sorted(set(own) | set(categories))})
            libc.pop(mod, None)
        for k in ("_cats", "_reports", "_leans"):
            self.__dict__.pop(k, None)
        return {"ok": True, "labelled": len(items)}, None

    MOD_ONLY_LABELS = ("API and Library",)

    def label_mods(self, mods, categories) -> tuple[dict | None, str | None]:
        """Label many mods at once (from a report): add the categories to each mod's own labels."""
        if not isinstance(mods, list) or not mods or not all(isinstance(m, str) and _lib._ID.match(m) for m in mods):
            return None, "mods must be a list of mod ids"
        known = {x for ls in _cat.ITEM_GROUPS.values() for x in ls} | set(self.MOD_ONLY_LABELS)
        if not isinstance(categories, list) or not categories:
            return None, "pick at least one category"
        bad = [c for c in categories if c not in known]
        if bad:
            return None, f"not a category: {', '.join(bad)}"
        for m in mods:
            own = _lib.load(self.library_dir, m).get("categories", [])
            _lib.update(self.library_dir, m, fields={"categories": sorted(set(own) | set(categories))})
        for k in ("_cats", "_reports", "_leans"):
            self.__dict__.pop(k, None)
        return {"ok": True, "labelled": len(mods)}, None

    def own_jar_mods(self) -> set[str]:
        """Mods that are their own jar in the pack (the first mod a jar declares), not bundled inside another mod's jar."""
        if "_own_jars" not in self.__dict__:
            import zipfile
            from headless import jars as jarmod
            own: set[str] = set()
            mods_dir = self.ref.mc_dir / "mods" if getattr(self.ref, "mc_dir", None) else None
            for jar in sorted(mods_dir.glob("*.jar")) if mods_dir and mods_dir.is_dir() else []:
                try:
                    with zipfile.ZipFile(jar) as z:
                        top = jarmod._declared(z, jar)
                except (OSError, zipfile.BadZipFile):
                    continue
                if top:
                    own.add(top[0]["id"])
            self._own_jars = own
        return self._own_jars

    def lookup_mods(self, mods) -> tuple[dict | None, str | None]:
        """Fill in a summary and a Modrinth link for mods with no library data, matched by their jar's SHA-1 (no name guessing)."""
        if not isinstance(mods, list) or not mods or not all(isinstance(m, str) and _lib._ID.match(m) for m in mods):
            return None, "mods must be a list of mod ids"
        from headless import jars as jarmod
        from library import modrinth
        import zipfile
        idx = jarmod.index(self.ref.mc_dir / "mods")
        jars, bundled = {}, {}
        for m in mods:
            if m not in idx:
                continue
            jar = Path(idx[m]["jar"])
            try:
                with zipfile.ZipFile(jar) as z:
                    top = [x["id"] for x in jarmod._declared(z, jar)]
            except (OSError, zipfile.BadZipFile):
                top = []
            if top and top[0] == m:                       # the jar is this mod's own: its fingerprint names this mod
                jars[m] = jar
            else:                                          # bundled inside another mod's jar: the fingerprint would name that mod
                bundled[m] = top[0] if top else jar.name
        try:
            found = modrinth.describe(jars)
        except OSError as e:
            return None, f"could not reach Modrinth: {e}"
        for m, f in found.items():
            lib = _lib.load(self.library_dir, m)
            fields = {"links": {"modrinth": f["url"]}}
            if not lib.get("summary") and f["description"]:
                fields["summary"] = f["description"]
            _lib.update(self.library_dir, m, fields=fields)
        self.__dict__.pop("_reports", None)
        return {"ok": True, "found": sorted(found), "missing": sorted(set(jars) - set(found)),
                "bundled": {m: _mod_display(o) for m, o in sorted(bundled.items())},
                "no_jar": sorted(set(mods) - set(jars) - set(bundled))}, None

    def mod_cats(self, mod: str) -> dict:
        """A mod's categories for its Categories tab: its own hand labels, what its items earned, and the labels to pick from."""
        own = _lib.load(self.library_dir, mod).get("categories", []) if _lib._ID.match(mod) else []
        earned = [a for a in (self.categories()["mods"].get(mod) or {}).get("adds", []) if a.get("source") != "labelled" or a.get("count")]
        groups = {g: list(ls) + (list(self.MOD_ONLY_LABELS) if g == "Other" else []) for g, ls in _cat.ITEM_GROUPS.items()}
        return {"mod": mod, "own": own, "earned": [{"name": a["name"], "count": a.get("count", 0), "source": a.get("source")} for a in earned],
                "groups": groups, "group_colors": _cat.GROUP_COLORS, "definitions": _cat.DEFINITIONS}

    def item_cats(self, iid: str) -> dict:
        """An item's categories: labelled by hand, or guessed from its data, with the choices to label it."""
        c = self.categories()["items"].get(iid) or {}
        return {"id": iid, "mod": self.items.get(iid, {}).get("mod", iid.split(":")[0]), "categories": c.get("categories", []),
                "guessed": c.get("guessed", c.get("categories", [])), "labelled": bool(c.get("labelled")),
                "groups": _cat.ITEM_GROUPS, "split": _cat.SPLIT, "definitions": _cat.DEFINITIONS, "group_colors": _cat.GROUP_COLORS}

    def _cmp_row(self, iid: str, hand: dict, libc: dict | None = None, review: dict | None = None) -> dict:
        d = self._cmp_data()
        mod = self.items.get(iid, {}).get("mod") or iid.split(":")[0]
        auto = _cmp.from_tooltip(d["tips"].get(iid, []))
        if iid in d["gen"]:
            auto = {"output": d["gen"][iid], "unit": "items/s", "system": "items", "source": "generator rates"}
        facts = _lib.item_facts(self.library_dir, iid, libc)
        m = _cmp.merge(auto, hand, facts)
        m["system"] = m["system"] or _cmp.system_of(mod)
        tool = self._tool_auto(iid)
        m.update({k: facts.get(k, tool.get(k)) for k in ("setup", "upkeep", "footprint", "animated", "level", "speed", "durability", "area", "customizable")})
        m["jobs"] = tool.get("jobs")
        m["tool_source"] = {k: ("library" if k in facts else "data") for k in tool if tool.get(k) is not None}
        m["used_in"] = len(self.recipes_using_item.get(iid, []))
        rec = d["craft"].get(iid)
        cost = [f"{c['count']}× {self.name_of(c['what']) if c['what'] in self.items else c['what']}" for c in _gens.crafting_cost(rec)] if rec else []
        if review:                                         # a mod under review: not in the pack, layer estimated from its recipe
            return {"id": iid, "name": review["name"], "mod": _mod_display(mod), "layer": review["layer"], "emc": None, "cost": review["cost"], "tunes": self._tunes(iid),
                    "review": True, **m}
        return {"id": iid, "name": self.name_of(iid), "mod": _mod_display(mod), "layer": self.item_to_layer.get(iid), "emc": d["emc"].get(iid),
                "tunes": self._tunes(iid),
                "cost": cost, **m}

    _VANILLA_SPEED = {"wooden": 2, "stone": 4, "iron": 6, "diamond": 8, "netherite": 9, "golden": 12}

    def _tool_auto(self, iid: str) -> dict:
        """What the capture says about a tool: durability, mining level, and for vanilla tools the speed."""
        it = self._cmp_data()["comp"].get(iid)
        if not it:
            return {}
        comps = it.get("components", {})
        dur = it.get("maxDamage") or 0
        try:
            dur = dur or int(comps.get("minecraft:max_damage", 0))
        except ValueError:
            pass
        m = re.search(r"incorrect_for_(\w+?)_tool", comps.get("minecraft:tool", ""))
        level = {"wooden": "wood", "gold": "gold"}.get(m.group(1), m.group(1)) if m else None
        if level == "wood":
            level = "wooden"
        out = {"durability": dur or None, "level": level if level in _cmp.LEVELS else None}
        name = iid.partition(":")[2]
        if iid.startswith("minecraft:"):
            out["speed"] = self._VANILLA_SPEED.get(name.split("_")[0])
        probed = _cmp.tool_stats(it.get("tool"))         # newer game-mod captures: real level and speed from probe blocks
        out.update({k: v for k, v in probed.items() if v is not None})
        if iid.startswith("minecraft:"):
            out["area"] = 1                  # other mods' area (3x3 hammers and the like) is not in the capture
        if any("energy" in k for k in comps):
            out["upkeep"] = "power"
        elif dur:
            out["upkeep"] = "manual"
        if iid.split(":")[0] in ("silentgear", "tconstruct"):
            out["customizable"] = True
        return out

    def compare(self) -> dict:
        data = _cmp.load(self._compare_file())
        groups = []
        for g in data["groups"]:
            libc: dict = {}
            rv_items = {x["id"]: x for v in self.review_data().values() for x in v["items"]}
            rows = [self._cmp_row(i, data["values"].get(i, {}), libc, rv_items.get(i)) for i in g["items"] if i in self.items or i in rv_items]
            plan = [i for i in g.get("plan", []) if i in g["items"]]
            _cmp.flags(rows)
            _cmp.plan_flags(rows, plan)
            kind = g.get("kind", "producer")
            _cmp.review(rows, plan, kind)
            for r in rows:
                if kind == "tool":
                    bits = [str(r["level"]).capitalize() if r.get("level") else "level ?"]
                    if r.get("speed") is not None:
                        bits.append(f"speed {r['speed']:g}")
                    if r.get("durability"):
                        bits.append(f"{r['durability']:,} uses")
                    r["headline"] = " · ".join(bits)
                else:
                    r["headline"] = f"{r['output']:,g} {r['unit']}" if r["output"] is not None else "output ?"
            groups.append({"id": g["id"], "name": g["name"], "kind": kind, "axes": _cmp.axis_list(kind), "plan": plan,
                           "rows": _cmp.order(rows, plan)})
        return {"has_data": True, "groups": groups, "setup_choices": _lib.SETUP, "upkeep_choices": _lib.UPKEEP}

    def compare_edit(self, body: dict) -> str | None:
        path = self._compare_file()
        data = _cmp.load(path)
        gs = data["groups"]
        gid = str(body.get("group", ""))
        if body.get("new"):
            name = str(body["new"]).strip()
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "group"
            if not any(g["id"] == slug for g in gs):
                gs.append({"id": slug, "name": name, "items": [], "kind": "tool" if body.get("kind") == "tool" else "producer"})
        elif body.get("delete_group"):
            data["groups"] = [g for g in gs if g["id"] != gid]
        elif gid:
            g = next((x for x in gs if x["id"] == gid), None)
            if g is None:
                return "no such group"
            for i in body.get("add", []):
                if (i in self.items or any(x["id"] == i for v in self.review_data().values() for x in v["items"])) and i not in g["items"]:
                    g["items"].append(i)
            if body.get("remove") in g["items"]:
                g["items"].remove(body["remove"])
                g["plan"] = [i for i in g.get("plan", []) if i != body["remove"]]
            if isinstance(body.get("plan"), list):
                g["plan"] = [i for i in body["plan"] if i in g["items"]]
            if body.get("suggest"):
                for i in self._cmp_suggest(str(body["suggest"])):
                    if i not in g["items"]:
                        g["items"].append(i)
        if body.get("item") and isinstance(body.get("facts"), dict):
            err = self.library_save({"mod": body["item"].partition(":")[0], "item": body["item"], "facts": body["facts"]})
            if err:
                return err
        if body.get("item") and "set" in body:
            vals = {k: v for k, v in (body["set"] or {}).items() if k in ("output", "unit", "system", "note") and v not in (None, "")}
            if vals:
                data["values"][body["item"]] = vals
            else:
                data["values"].pop(body["item"], None)
        _cmp.save(path, data)
        return None

    def _cmp_suggest(self, kind: str) -> list[str]:
        d = self._cmp_data()
        if kind == "pickaxe":
            # anything that mines stone faster than a hand (paxels, drills, mattocks too), from the game mod's probes;
            # a tagged pickaxe or hammer the probes show cannot break stone (a meat hammer) is left out
            tags = self.tags.get("item", {})
            tagged = {i for t in ("minecraft:pickaxes", "c:tools/mining_tool", "c:tools/hammer", "c:tools/paxel") for i in tags.get(t, []) if i in self.items}
            probed = {it["id"]: "stone" in _cmp.tool_stats(it.get("tool")).get("jobs", []) for it in self._cap_json("items.json").get("items", []) if "tool" in it}
            return sorted({i for i in tagged if probed.get(i, True)} | {i for i, ok in probed.items() if ok and i in self.items})
        if kind == "cobble":
            rx = re.compile(r"^cobblegengalore:block_gen_|^createcobblestone:mechanical_generator$|cobble_?gen")
            review = [x["id"] for v in self.review_data().values() for x in v["items"] if rx.search(x["id"]) and not re.search("upgrade|creative", x["id"])]
            return [i for i in self.items if rx.search(i)] + review
        rx = re.compile(r"(generator|dynamo|turbine|solar_panel|magmator|furnator|boiler|water_wheel|steam_engine|windmill_bearing)", re.I)
        skip = re.compile(r"^(mcw|minecraft:|mekanism:upgrade|mekanismgenerators:(turbine_blade|module))|reactor|upgrade|casing|valve|addon|dummy|vent|rotor|coupling|blade|_port|bearing")
        return sorted(i for i in self.items if (rx.search(i.partition(":")[2]) or _cmp.from_tooltip(d["tips"].get(i, []))) and not skip.search(i))

    def _mod_list(self) -> list[dict]:
        try:
            return json.loads((self.ref.workspace_dir / "capture" / "mod" / "mods.json").read_text(encoding="utf-8"))["data"]["mods"]
        except (OSError, ValueError, KeyError):
            return []

    def _quest_items(self) -> dict:
        """item id -> [{id, title, chapter}] for every item a quest task or reward names."""
        if "_qitems" in self.__dict__:
            return self._qitems
        out: dict = {}
        b = self.book()
        if b is not None:
            for g in b.tree()["groups"]:
                for c in g["chapters"]:
                    ch = self.quest_chapter(c["id"])
                    for q in (ch or {}).get("quests", []):
                        for t in (*q["tasks"], *q["rewards"]):
                            if t.get("item"):
                                out.setdefault(t["item"], []).append({"id": q["id"], "title": q["title"], "chapter": c["title"],
                                                                      "role": "task" if t in q["tasks"] else "reward"})
        self._qitems = out
        return out

    def _quest_total(self) -> int:
        """Every quest in the book, items or not."""
        b = self.book()
        if b is None:
            return 0
        return sum(len((self.quest_chapter(c["id"]) or {}).get("quests", [])) for g in b.tree()["groups"] for c in g["chapters"])

    def _mod_graph(self):
        if "_modg" not in self.__dict__:
            mods = self._mod_list()
            req = _mc.requires(mods)
            self._modg = (mods, req, _mc.needed_by(req))
        return self._modg

    def mod_cards(self, q: str = "", sort: str = "items") -> dict:
        mods, req, users = self._mod_graph()
        if not mods:
            return {"has_data": False}
        if "_mod_counts" not in self.__dict__:
            items_by, recipes_by, used_by = self._items_per_mod(), Counter(), {}
            for rid in self.recipes:
                recipes_by[rid.split(":", 1)[0]] += 1
            for iid, rids in self.recipes_using_item.items():
                mod = self.items.get(iid, {}).get("mod", iid.split(":")[0])
                for rid in rids:
                    if rid.split(":", 1)[0] != mod:
                        used_by.setdefault(mod, set()).add(rid)
            self._mod_counts = (items_by, recipes_by, {m: len(v) for m, v in used_by.items()})
        items_by, recipes_by, used_by = self._mod_counts
        runs = {(r.get("mods") or [None])[0]: r for r in (self.impact().get("runs") or []) if r["ok"] and len(r["mods"]) == 1}
        cats = self.categories()
        rows, ql = [], q.lower().strip()
        for m in mods:
            mid = m["id"]
            if mid in ("minecraft", "neoforge", "packforge"):
                continue
            name = m.get("name") or _mod_display(mid)
            if ql and ql not in (mid + " " + name).lower():
                continue
            run = runs.get(mid) or {}
            rows.append({"id": mid, "name": name, "version": m.get("version", ""), "items": items_by.get(mid, 0), "recipes": recipes_by.get(mid, 0),
                         "requires": sorted(req.get(mid, ())), "needed_by": sorted(users.get(mid, ())), "recipes_use_it": used_by.get(mid, 0),
                         "own": run.get("own") or run.get("added") or {},
                         # errors its own test run blames on it (not, say, another mod's recipe the test server tried to load)
                         "errors": ((run.get("log") or {}).get("by_mod") or {}).get(mid, {}).get("errors") if run.get("log") else None,
                         "warnings": (run.get("log") or {}).get("warnings"), "startup_s": (run.get("log") or {}).get("startup_s"),
                         "tested": bool(run), "categories": (mc := cats["mods"].get(mid) or {}).get("adds", []),
                         "decorative_only": mc.get("decorative_only", False), "theme_hints": mc.get("theme_hints", []),
                         "power": cats["power"].get(mid, {}), "conflicts": self.conflicts().get(mid, []), **self.ties(mid),
                         **self._lib_brief(mid)})
        key = {"items": lambda r: -r["items"], "recipes": lambda r: -r["recipes"], "needed": lambda r: -len(r["needed_by"]),
               "used": lambda r: -r["recipes_use_it"], "errors": lambda r: -(r["errors"] or 0), "name": lambda r: r["name"].lower()}.get(sort, lambda r: -r["items"])
        rows.sort(key=key)
        return {"has_data": True, "total": len(rows), "mods": rows[:400]}

    def _test_run(self, mod: str) -> dict | None:
        """The mod's own headless test run (it and what it needs, nothing else): the errors and warnings its server log
        shows, each with the mod the line is about. The mod cards count these errors."""
        run = next((r for r in (self.impact().get("runs") or []) if r.get("ok") and r.get("mods") == [mod]), None)
        log = self.ref.workspace_dir / "headless" / mod / "server.log"
        if not run or not log.is_file():
            return None
        meta = {}
        try:
            meta = json.loads((log.parent / "run.json").read_text())
        except (OSError, ValueError):
            pass
        loaded = meta.get("mods") or [mod]
        got = _logs.issues(log, set(loaded))
        rows = [{"level": "error", "mod": r["mod"], "message": r["id"] + ": " + r["message"], "count": 1} for r in got["recipes"]] + got["other"]
        for e in rows:                                     # a recipe that failed to load is about the recipe's mod, not the logger
            m = re.search(r"loading recipe ([a-z0-9_.-]+):", e["message"])
            if m:
                e["mod"] = m.group(1)
        rows.sort(key=lambda e: (e["level"] != "error", e["mod"] != mod, -e["count"]))
        return {"loaded": loaded, "errors": sum(1 for e in rows if e["level"] == "error"), "warnings": sum(1 for e in rows if e["level"] == "warning"),
                "own_errors": sum(1 for e in rows if e["level"] == "error" and e["mod"] == mod), "rows": rows[:60]}

    def mod_page(self, mod: str) -> dict:
        """One mod on one page: what it adds (by category, its most-used items first), its machines, what it works with."""
        cats = self.categories()
        mine = [i for i, it in self.items.items() if it.get("mod", i.split(":")[0]) == mod]
        lib = _lib.load(self.library_dir, mod)
        ver = (lib.get("versions") or {}).get(lib.get("latest"), {})
        uses = lambda i: len(self.recipes_using_item.get(i, []))
        by_cat: dict[str, list] = {}
        for i in mine:
            for c in cats["items"].get(i, {}).get("categories", []) or ["Other"]:
                by_cat.setdefault(c, []).append(i)
        adds = []
        for c, ids in sorted(by_cat.items(), key=lambda kv: (kv[0] in _cat.FILLER or kv[0] == "Other", -len(kv[1]))):
            ids.sort(key=lambda i: -uses(i))
            adds.append({"category": c, "parent": _cat.parent(c), "count": len(ids), "definition": _cat.DEFINITIONS.get(c, ""),
                         "top": [{"id": i, "name": self.name_of(i), "used_in": uses(i), **{k: cats["items"][i].get(k) for k in ("power", "purpose")}}
                                 for i in ids[:12]]})
        machines = []
        for t in sorted({r.get("type") for r in self.recipes.values() if r.get("type")}):
            if _layer_free(t):
                continue
            st = sorted({x for slot in self.stations.slots(t) for x in slot if x in mine})
            if st:
                machines.append({"type": t, "recipes": sum(1 for r in self.recipes.values() if r.get("type") == t),
                                 "machines": [{"id": x, "name": self.name_of(x)} for x in st[:6]]})
        machines.sort(key=lambda m: -m["recipes"])
        rv = None if mine else self.review_data().get(mod)
        if rv:                                             # not in the pack: what its headless run showed
            groups: dict[str, list] = {}
            for it in rv["items"]:
                for c in it["categories"] or ["Other"]:
                    groups.setdefault(c, []).append(it)
            adds = [{"category": c, "parent": _cat.parent(c), "count": len(v), "definition": _cat.DEFINITIONS.get(c, ""),
                     "top": [{"id": x["id"], "name": x["name"], "layer": x["layer"], "cost": x["cost"], "power": x["power"]} for x in v[:16]]}
                    for c, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))]
        uses_mine, mine_uses = Counter(), Counter()
        mine_set = set(mine)
        for i in mine:
            for rid in self.recipes_using_item.get(i, []):
                if rid.split(":", 1)[0] != mod:
                    uses_mine[rid.split(":", 1)[0]] += 1
        for rid, r in self.recipes.items():
            if rid.split(":", 1)[0] == mod:
                for slot in _ingredient_slots_cached(r, self.tags.get("item", {})):
                    for x in slot[:1]:
                        if x not in mine_set and ":" in x and not x.startswith("minecraft:"):
                            mine_uses[self.items.get(x, {}).get("mod", x.split(":")[0])] += 1
        _, req, users = self._mod_graph()
        brief = self._lib_brief(mod)
        mc = cats["mods"].get(mod) or {}
        lean = self.mod_leans().get(mod, Counter())
        test_run = self._test_run(mod)
        return {"id": mod, "test_run": test_run, "name": lib.get("name") or _mod_display(mod), "version": lib.get("latest", ""), **brief,
                "license": lib.get("license", ""), "links": lib.get("links", {}), "summary": lib.get("summary", ""), "notes": lib.get("notes", ""),
                "items": len(mine), "recipes": sum(1 for r in self.recipes if r.split(":", 1)[0] == mod),
                "categories": mc.get("adds", []) or ((rv or {}).get("categories") or {}).get("adds", []), "labelled": cats.get("labelled", {}).get(mod, 0),
                "lean": [{"group": g, "items": n, "color": _cat.GROUP_COLORS[g]} for g, n in lean.most_common()], "decorative_only": mc.get("decorative_only", False), "theme_hints": mc.get("theme_hints", []),
                "power": cats["power"].get(mod, {}), "adds": adds, "machines": machines[:20],
                "works_with": {"jar": ver.get("works_with", {}), "needs": [d for d in ver.get("deps", []) if d.get("type") == "required"],
                               "optional": [d for d in ver.get("deps", []) if d.get("type") != "required"],
                               "addons": sorted(users.get(mod, ())), "requires": sorted(req.get(mod, ())),
                               "their_recipes_use_it": uses_mine.most_common(15), "it_uses": mine_uses.most_common(15)},
                "configs": self.config_affects(mod, ver.get("configs", []), mine or [x["id"] for x in (rv or {}).get("items", [])]),
                "item_names": {i: self.name_of(i) for i in mine} or {x["id"]: x["name"] for x in (rv or {}).get("items", [])},
                "ties": self.ties(mod), "kinds": self._kinds(mine, (rv or {}).get("items")), "data": {"recipe_types": ver.get("recipe_types", {}), "data_folders": ver.get("data_folders", {})},
                "review": {"run": rv["run"], "links": rv["links"], "items": len(rv["items"]), "recommend": self.recommend(mod, lib)} if rv else None,
                "in_pack": bool(mine) or any(self.ref.name in v.get("packs", []) for v in (lib.get("versions") or {}).values()),
                "themes_all": _cat.THEME_TREE}

    def _kinds(self, ids: list, review: list | None = None) -> dict:
        """What a mod's items are, for the "building blocks only" call: machines, gear, food, storage, plain blocks."""
        cats = self.categories()["items"]
        c = Counter()
        for k in [set(cats.get(i, {}).get("categories", [])) for i in ids] + [set(x["categories"]) for x in review or []]:
            c["plain"] += not (k - {"Decoration"})
            for name, test in (("machines", {"Processing", "Automation", "Energy", "Energy, Fluid, and Item Transport", "Resource generation"}),
                               ("gear", {"Armor, Tools, and Weapons"}), ("food", {"Food"}), ("storage", {"Storage"})):
                c[name] += bool(k & test)
        return dict(c)

    def _lib_brief(self, mod: str) -> dict:
        """Loader, Minecraft version and logo from the library's jar scan."""
        lib = _lib.load(self.library_dir, mod)
        v = (lib.get("versions") or {}).get(lib.get("latest"), {})
        return {"loader": v.get("loader", ""), "mc": _mc_versions(v.get("mc", "")), "logo": (self.library_dir / "logos" / f"{mod}.png").exists(),
                "status": lib.get("status", ""), "themes": lib.get("themes", []), "mc_ok": _mc_supports(v.get("mc", ""))}

    def addon_anchors(self, content: set) -> dict[str, str]:
        """{mod id: display name} for mods that other content mods are built on: CurseForge's Addons list, plus any content
        mod that two or more content mods (in the pack or the library) require."""
        need: dict[str, set] = {}
        for mod in _lib.known(self.library_dir):
            lib = _lib.load(self.library_dir, mod)
            ver = (lib.get("versions") or {}).get(lib.get("latest"), {})
            for d in ver.get("deps", []):
                if d.get("type") == "required":
                    need.setdefault(d["id"], set()).add(mod)
        out = {}
        for m, users in need.items():
            real = {u for u in users if u in content or u not in self._pack_mod_ids()}       # library mods count: we cannot see their items
            if m in _cat.ADDON_OF or (m in content and len(real) >= 2):
                out[m] = _cat.ADDON_OF.get(m) or _lib.load(self.library_dir, m).get("name") or _mod_display(m)
        return out

    def _is_library(self, mod: str) -> bool:
        """A mod that adds nothing to play with: platform, library or API."""
        if mod in _cat.ADDON_OF or mod in _cat.VIEWERS:
            return False
        if mod in _cat.PLATFORM or re.search(r"(api|core)$|^lib|lib$|library$|^(architectury|cloth_config|curios|geckolib|kotlinfor\w*)$", mod):
            return True
        if mod in self._pack_mod_ids():                   # in the pack: few items of its own means it is there for other mods
            return self._items_per_mod().get(mod, 0) < 10
        return False

    def _items_per_mod(self) -> Counter:
        """How many items each mod adds to the pack, counted once (the mod list asks this ~1,600 times per load)."""
        if "_items_by_mod" not in self.__dict__:
            self._items_by_mod = Counter(it.get("mod", i.split(":")[0]) for i, it in self.items.items())
        return self._items_by_mod

    def _name(self, mod: str) -> str:
        if "_names_by_mod" not in self.__dict__:
            self._names_by_mod = {m["id"]: m.get("name") or _mod_display(m["id"]) for m in self._mod_graph()[0]}
        return self._names_by_mod.get(mod) or _lib.load(self.library_dir, mod).get("name") or _mod_display(mod)

    def ties(self, mod: str) -> dict:
        """How a mod hangs on others. Add-on for: mods it cannot run without (libraries left out); when it needs two or more,
        it is a bridge between them (an AE2 + JEI plugin). Integrates with: mods it does more with when they are there
        (optional dependencies, and content it carries for other mods in its data)."""
        lib = _lib.load(self.library_dir, mod)
        ver = (lib.get("versions") or {}).get(lib.get("latest"), {})
        req = {d["id"] for d in ver.get("deps", []) if d.get("type") == "required" and d["id"] != mod and d["id"] not in _cat.PLATFORM}
        need = sorted(m for m in req if not self._is_library(m))
        libs = sorted(m for m in req if self._is_library(m))
        opt = {d["id"] for d in ver.get("deps", []) if d.get("type") != "required" and not self._is_library(d["id"])}
        opt |= {m for m in ver.get("works_with", {}) if not self._is_library(m)}
        opt -= set(need) | {mod}
        return {"addon_for": [self._name(m) for m in need], "needs_libs": sorted(self._name(m) for m in libs),
                "integrates": sorted(self._name(m) for m in opt)}

    def config_affects(self, mod: str, configs: list, item_ids: list) -> list:
        """configs with each setting's ``affects``: the mod's items whose id is named in the setting's key
        (wooden_cobble_gen_speed changes wooden_cobble_gen). Items named inside a longer match are dropped."""
        paths = {i.split(":", 1)[1]: i for i in item_ids if ":" in i and len(i.split(":", 1)[1]) >= 4}
        out = []
        for c in configs:
            opts = []
            for o in c.get("options", []):
                key = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", o.get("key", "")).lower().replace(".", "_").replace("-", "_")
                hit = [p for p in paths if f"_{p}_" in f"_{key}_"]      # whole words: wooden_cobble_gen in wooden_cobble_gen_speed
                hit = [p for p in hit if not any(p != q and p in q for q in hit)]
                opts.append({**o, "affects": [paths[p] for p in sorted(hit)[:8]], "tunes": _cat.tunes(o.get("key", ""), o.get("value", ""), o.get("comment", ""))})
            out.append({**c, "options": opts})
        return out

    def _tunes(self, iid: str) -> list:
        return sorted({o["tunes"] for o in self.item_settings(iid)} - {"Other"})

    def item_settings(self, iid: str) -> list:
        """Config settings that name this item (see config_affects)."""
        if "_cfg_index" not in self.__dict__:
            idx: dict[str, list] = {}
            mine: dict[str, list] = {}
            for i, it in self.items.items():
                mine.setdefault(it.get("mod", i.split(":")[0]), []).append(i)
            for mod, rv in self.review_data().items():
                mine.setdefault(mod, []).extend(x["id"] for x in rv["items"])
            for mod, ids in mine.items():
                lib = _lib.load(self.library_dir, mod)
                cfg = ((lib.get("versions") or {}).get(lib.get("latest"), {}) or {}).get("configs") or []
                for c in self.config_affects(mod, cfg, ids):
                    for o in c["options"]:
                        for a in o["affects"]:
                            idx.setdefault(a, []).append({"file": c["file"], **{k: o.get(k) for k in ("key", "value", "default", "range", "comment", "tunes")}})
            self._cfg_index = idx
        return self._cfg_index.get(iid, [])

    def pack_summary(self) -> dict:
        """The pack at a glance: what it is built on and how big it is, plus the upgrade check's best newer version."""
        mods = self._mod_list()
        ver = {m["id"]: m.get("version", "") for m in mods}
        loader = next((n for n in ("neoforge", "forge", "fabricloader", "quilt_loader") if n in ver), "")
        content = [m for m in mods if m["id"] not in _cat.PLATFORM]
        if not mods:                                       # no mod dump yet: count the pack's own mod files
            content = sorted((self.ref.pack_dir / "mods").glob("*.pw.toml"))
            loader = next((n for n in ("neoforge", "forge") if self.meta.get(n)), "")
            ver = {loader: self.meta.get(loader, "")} if loader else {}
        up = self.upgrade_report()
        best = next((r for r in up.get("rows", []) if r["mc"] == up.get("best")), None)
        try:
            issues = self.pack_issues()["summary"]
        except Exception:                                   # a pack without a full capture still gets its summary
            issues = {}
        return {"name": self.meta.get("pack", self.pack), "minecraft": ver.get("minecraft") or self.meta.get("minecraft", ""),
                "loader": {"neoforge": "NeoForge", "forge": "Forge", "fabricloader": "Fabric", "quilt_loader": "Quilt"}.get(loader, ""),
                "loader_version": ver.get(loader, ""), "mods": len(content), "items": len(self.items), "recipes": len(self.recipes),
                "quests": len({q["id"] for v in self._quest_items().values() for q in v}),
                "quests_all": self._quest_total(), "ages": len(self.milestones.get("tiers") or []),
                "issues": {k: issues.get(k, 0) for k in ("high", "medium", "low")},
                "upgrade": {"checked": up.get("checked"), "updates": None if up.get("updates") is None else len(up["updates"]),
                            "best": best and {k: best[k] for k in ("mc", "have")} | {"lost": len(best["lost"]) + len(best["also"])},
                            "versions": len(up.get("rows", []))} if up.get("has_data") else None}

    def pack_profile(self) -> dict:
        """What a modpack page on CurseForge shows: its art, who made it, a short blurb and where to find it. Read from the
        pack's own repo (pack.toml, README.md, site/assets)."""
        d = self.pack_dir
        try:
            toml = tomllib.loads((d / "pack.toml").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            toml = {}
        try:
            readme = (d / "README.md").read_text(encoding="utf-8")
        except OSError:
            readme = ""
        paras = [p.strip() for p in re.split(r"\n\s*\n", readme) if p.strip()]
        plain = lambda t: re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t).replace("**", "").replace("`", "")
        tagline = next((plain(p) for p in paras if not p.startswith(("#", "**Loader", "**Series", "**Status", "**CurseForge", "*(", "```", "|", "-", "1."))), "")
        about = []
        m = re.search(r"^## What this is\s*\n(.*?)(?=^## |\Z)", readme, re.S | re.M)
        if m:
            about = [plain(p.strip()) for p in re.split(r"\n\s*\n", m.group(1)) if p.strip()]
        status = re.search(r"\*\*Status:\*\*\s*(.+)", readme)
        links, seen = [], set()
        def add(kind, label, url):
            if url not in seen and kind not in {k for k, *_ in links}:
                seen.add(url); links.append((kind, label, url))
        for url in re.findall(r"https?://[^\s)\"'<>]+", readme + " " + self._read(d / "site" / "index.html")):
            url = url.rstrip(".,")
            if re.search(r"curseforge\.com/minecraft/modpacks/", url):
                add("curseforge", "CurseForge", url)
            elif re.search(r"modrinth\.com/modpack/", url):
                add("modrinth", "Modrinth", url)
            elif re.search(r"\.github\.io/.+/$", url) or re.search(r"\.github\.io/[^/]+/" + re.escape(self.pack) + "/?$", url):
                add("site", "Website", url)
            elif re.search(r"github\.com/[^/]+/[^/]+/tree/[^/]+/packs/" + re.escape(self.pack) + "/?$", url):
                add("source", "Source code", url)
            elif re.search(r"discord\.(gg|com)/", url):
                add("discord", "Discord", url)
        art = {}
        for key, names in (("logo", ["logo.png", "icon-512.png"]), ("hero", [f"hero-{self.pack}.png", "hero.png"]),
                           ("card", [f"card-{self.pack}.png", "card.png"])):
            f = next((n for n in names if (d / "site" / "assets" / n).is_file()), None)
            if f:
                art[key] = "/packart/" + f
        return {"name": toml.get("name") or self.pack, "author": toml.get("author", ""), "version": toml.get("version", ""),
                "tagline": tagline, "about": about, "status": plain(status.group(1)) if status else "",
                "links": [{"kind": k, "label": l, "url": u} for k, l, u in links], "art": art}

    @staticmethod
    def _read(f: Path) -> str:
        try:
            return f.read_text(encoding="utf-8")
        except OSError:
            return ""

    def _lib_claims(self) -> dict[str, set]:
        """{mod: Minecraft versions its library jars say they run on}. "1.21.1 and up" counts only within its own line."""
        if "_claims" in self.__dict__:
            return self._claims
        major = lambda x: ".".join(x.split(".")[:2]) if x.startswith("1.") else x.split(".")[0]
        out: dict[str, set] = {}
        for mod in _lib.known(self.library_dir):
            lib = _lib.load(self.library_dir, mod)
            for v in (lib.get("versions") or {}).values():
                rng = v.get("mc", "").replace(" ", "")
                lo = re.match(r"[\[(]?([\d.]+)", rng)
                for x in _mc_supports(rng):
                    if re.search(r",[)\]]$", rng) and lo and major(x) != major(lo.group(1)):
                        continue
                    out.setdefault(mod, set()).add(x)
        self._claims = out
        return out

    def _all_packs(self) -> list[dict]:
        """Every pack in the registry with the Minecraft version and loader its capture shows."""
        out = []
        cache = self.__dict__.setdefault("_pack_mc", {})   # items.json is megabytes: read each pack's once per mtime
        for p in load_registry().packs:
            cap = p.workspace_dir / "capture" / "mod"
            try:
                key = (str(cap), (cap / "items.json").stat().st_mtime, (cap / "mods.json").stat().st_mtime)
            except OSError:
                key = (str(cap), None, None)
            if key not in cache:
                try:
                    mc = json.loads((cap / "items.json").read_text(encoding="utf-8")).get("minecraft", "")
                    ids = {m["id"] for m in json.loads((cap / "mods.json").read_text(encoding="utf-8"))["data"]["mods"]}
                except (OSError, ValueError, KeyError):
                    mc, ids = "", set()
                cache[key] = (mc, next((n for i, n in (("neoforge", "NeoForge"), ("forge", "Forge"), ("fabricloader", "Fabric"), ("quilt_loader", "Quilt")) if i in ids), ""))
            mc, loader = cache[key]
            out.append({"name": p.name, "mc": mc, "loader": loader, "mine": p.mine})
        return out

    def packs_with(self, item_id: str) -> list[dict]:
        """Every registry pack whose capture has the item."""
        out = []
        for p in self._all_packs():
            f = load_registry().get(p["name"]).workspace_dir / "capture" / "mod" / "items.json"
            try:
                key = (str(f), f.stat().st_mtime)
            except OSError:
                continue
            cache = self.__dict__.setdefault("_pack_items", {})
            if key not in cache:
                try:
                    data = json.loads(f.read_text(encoding="utf-8")).get("data", {}).get("items", [])
                    cache[key] = {i.get("id") if isinstance(i, dict) else i for i in data}
                except (OSError, ValueError):
                    cache[key] = set()
            if item_id in cache[key]:
                out.append(p)
        return out

    def _capture(self, name: str) -> dict:
        """One file of the in-game capture (capture/mod/<name>.json), its data part, cached by mtime."""
        f = self.ref.workspace_dir / "capture" / "mod" / f"{name}.json"
        cache = self.__dict__.setdefault("_cap_cache", {})
        try:
            key = (str(f), f.stat().st_mtime)
        except OSError:
            return {}
        if key not in cache:
            try:
                cache[key] = json.loads(f.read_text(encoding="utf-8")).get("data", {})
            except (OSError, ValueError):
                cache[key] = {}
        return cache[key]

    def _full_item_tags(self) -> dict[str, list[str]]:
        """Every item tag the game has (the capture's tags.json; the snapshot keeps fewer), with tags in tags expanded."""
        if "_ftags" not in self.__dict__:
            raw = self._capture("tags").get("item") or {}
            store = getattr(self, "tag_edit_store", None)
            tags = (store.apply(raw) if store else raw) if raw else dict(self.tag_to_items)
            by_item: dict[str, list[str]] = defaultdict(list)
            for t, mem in tags.items():
                for m in mem:
                    if isinstance(m, str) and not m.startswith("#"):
                        by_item[m].append(t)
            self._ftags = (tags, by_item)
        return self._ftags[0]

    def _tags_of(self, iid: str) -> list[str]:
        self._full_item_tags()
        return sorted(self._ftags[1].get(iid, []))

    def enchantments(self) -> list[dict]:
        """Every enchantment in the pack: what it does, how high it goes, and which items take it."""
        tags = self._full_item_tags()
        out = []
        for e in self._capture("enchants").get("enchantments", []):
            sup = e.get("supportedItems", "")
            members = tags.get(sup[1:], []) if sup.startswith("#") else [x for x in sup.split(",") if x]
            ns, path = e["id"].split(":", 1)
            desc = e.get("desc") or (_mcm.ENCHANT_DESC.get(path) if ns == "minecraft" else None)
            out.append({"id": e["id"], "name": e.get("name") or _mcm.display_name(e["id"]), "max": e.get("maxLevel"),
                        "desc": desc, "supported": sup, "items": [m for m in members if m in self.items],
                        "curse": "curse" in path, "mod": ns, "mod_name": "Vanilla Minecraft" if ns == "minecraft" else self._name(ns)})
        return out

    def machines_for(self, rtype: str) -> list[str]:
        """The blocks a recipe type runs in (JEI's catalysts for that category): every sieve for exdeorum:sieve."""
        if "_jei_cat" not in self.__dict__:
            self._jei_cat = {c["uid"]: c.get("catalysts", []) for c in self._capture("jei").get("categories", [])}
        return [m for m in self._jei_cat.get(rtype, []) if m in self.items]

    def _item_info(self, iid: str) -> list[str]:
        """JEI's Information text for an item (captured by the exporter from JEI's Information pages)."""
        for rec in self._capture("jei").get("info", []) or []:
            if iid in rec.get("items", []):
                return rec.get("text", [])
        return []

    def _thing_extras(self, iid: str) -> dict:
        """What a thing page adds for an item: the packs that have it, its tags, and a plain usage summary."""
        if iid not in self.items:
            return {"packs": self.packs_with(iid), "tags": [], "usage": []}
        full = self._full_item_tags()
        ench = [{"id": e["id"], "name": e["name"], "max": e["max"], "desc": e["desc"], "curse": e["curse"]}
                for e in self.enchantments() if iid in e["items"]]
        types = {self.recipes[r].get("type", "") for r in self.recipes_by_result.get(iid, []) + self.recipes_using_item.get(iid, []) if r in self.recipes}
        machines = [{"type": t, "name": t.split(":")[-1].replace("_", " ").capitalize(),
                     "items": [{"id": m, "name": self.name_of(m)} for m in self.machines_for(t)]} for t in sorted(types)]
        return {"packs": self.packs_with(iid), "usage": self.usage_summary(iid), "info": self._item_info(iid),
                "machines": [m for m in machines if m["items"]],
                "info_captured": "info" in self._capture("jei"), "enchants": sorted(ench, key=lambda e: e["name"].lower()),
                "tags": [{"tag": t, "count": len(full.get(t, []))} for t in self._tags_of(iid)],
                # the quests in this pack that ask for it (task) or give it (reward), A to Z
                "quests": sorted(self._quest_items().get(iid, []), key=lambda q: (q["title"].lower(), q["role"]))}

    def recipe_groups(self, item_id: str, side: str) -> dict:
        """JEI-style: recipes that share a machine and the same inputs become one card listing everything they give
        (a sieve with one mesh and one block gives a dozen drops, each with its chance). Crafting recipes, and any
        recipe with nothing to share, stay one card each."""
        ids = self.recipes_by_result.get(item_id, []) if side == "make" else self.recipes_using_item.get(item_id, [])
        groups: dict[str, dict] = {}
        singles = []
        for rid in ids:
            r = self.recipes.get(rid)
            if not r:
                continue
            ins = {k: v for k, v in r.items() if k not in _NOT_INPUT_KEYS and not k.startswith("_")}
            key = r.get("type", "") + json.dumps(ins, sort_keys=True)
            if r.get("type", "").split(":")[-1].startswith("crafting"):
                singles.append({"id": rid, "role": self.recipe_roles.get((item_id, rid))})
                continue
            g = groups.setdefault(key, {"type": r.get("type", ""), "inputs": _recipe_inputs(r), "outputs": [], "ids": [],
                                        "role": self.recipe_roles.get((item_id, rid))})
            g["ids"].append(rid)
            out = _recipe_result_id(r)
            if out:
                g["outputs"].append({"id": out, "name": self.name_of(out), "amount": _recipe_amount(r), "recipe": rid})
        many = [g for g in groups.values() if len(g["ids"]) > 1]
        for g in groups.values():
            if len(g["ids"]) == 1:
                singles.append({"id": g["ids"][0], "role": g["role"]})
        for g in many:
            g["type_name"] = g["type"].split(":")[-1].replace("_", " ").capitalize()
            g["machines"] = [{"id": m, "name": self.name_of(m)} for m in self.machines_for(g["type"])]
            for i in g["inputs"]:
                if i.get("item"):
                    i["name"], i["icon"] = self.name_of(i["item"]), i["item"]
                else:
                    mem = self.tag_to_items.get(i["tag"], [])
                    i["name"] = (self.name_of(mem[0]) + (f" (or {len(mem) - 1} more)" if len(mem) > 1 else "")) if mem else "#" + i["tag"]
                    i["icon"] = mem[0] if mem else None
        many.sort(key=lambda g: (g["type"], [i["name"] for i in g["inputs"]]))
        mods = {x.split(":")[0] for x in ids}
        return {"groups": many, "singles": singles, "total": len(ids),
                "mod_names": {m: ("Vanilla Minecraft" if m == "minecraft" else self._name(m)) for m in mods}}

    def usage_summary(self, item_id: str) -> list[str]:
        """Plain sentences on how an item is made and used, worked out from its recipes."""
        def station(rid):
            t = self.recipes[rid].get("type", "")
            return t.split(":")[-1].replace("_", " ")
        made = Counter(station(r) for r in self.recipes_by_result.get(item_id, []) if r in self.recipes)
        uses = Counter((station(r), self.recipe_roles.get((item_id, r))) for r in self.recipes_using_item.get(item_id, []) if r in self.recipes)
        out = []
        if made:
            out.append("Made by " + ", ".join(f"{n} {t} recipe{'s' if n > 1 else ''}" for t, n in made.most_common(4)) + ".")
        else:
            out.append("No recipe makes it: it is found, dropped, traded or given.")
        for (t, role), n in uses.most_common(4):
            if role in ("mesh", "catalyst", "tool", "mold", "die"):
                out.append(f"Goes in a {t} as the {role}: {n} recipe{'s' if n > 1 else ''}. It is needed there, not turned into the result.")
            elif role:
                out.append(f"Goes in a {t} as the {role.replace('_', ' ')}: {n} recipe{'s' if n > 1 else ''}.")
            else:
                out.append(f"An ingredient in {n} {t} recipe{'s' if n > 1 else ''}.")
        if not uses:
            out.append("Nothing in this pack uses it.")
        return out

    def _mcdata(self) -> dict:
        return _mcm.load(self.library_dir / "minecraft.json")

    def minecraft_overview(self) -> dict:
        """Minecraft as a whole, not tied to a pack: the loaders, every release with which loaders have builds for it,
        how many library mods say they run on it, and which of your packs are on it."""
        d = self._mcdata()
        claims = self._lib_claims()
        per_v = Counter(x for vs in claims.values() for x in vs)
        packs = self._all_packs()
        L = d.get("loaders", {})
        rel = [{"mc": r["mc"], "date": r["date"], "library": per_v.get(r["mc"], 0),
                "supported": _mcm._vkey_mc(r["mc"]) >= _mcm._vkey_mc(_mcm.SUPPORTED_FROM),
                "data": {"notes": (self.library_dir / "minecraft" / "notes" / f"{r['mc']}.json").exists(),
                         "game": (self.library_dir / "minecraft" / "registries" / f"{r['mc']}.json").exists()},
                "mod_ids": sorted(m for m, vs in claims.items() if r["mc"] in vs),
                "packs": [p["name"] for p in packs if p["mc"] == r["mc"]], "mine": [p["name"] for p in packs if p["mc"] == r["mc"] and p["mine"]],
                "loaders": {n: {"stable": v[r["mc"]]["stable"]} for n, v in L.items() if r["mc"] in v}}
               for r in d.get("releases", [])]
        loaders = [{**l, "versions": len(L.get(l["name"], {})) if l["name"] != "Vanilla" else len(rel),
                    "newest": next((r["mc"] for r in rel if l["name"] == "Vanilla" or l["name"] in r["loaders"]), None)} for l in _mcm.LOADERS]
        return {"fetched": d.get("fetched"), "releases": rel, "loaders": loaders, "library": len(claims), "packs": packs}

    def minecraft_version(self, mc: str) -> dict:
        d = self._mcdata()
        rels = d.get("releases", [])
        i = next((n for n, r in enumerate(rels) if r["mc"] == mc), None)
        if i is None:
            return {"has_data": False}
        L = d.get("loaders", {})
        claims = self._lib_claims()
        mods = sorted((m for m, vs in claims.items() if mc in vs), key=lambda m: self._name(m).lower())
        prev = rels[i + 1]["mc"] if i + 1 < len(rels) else None
        new, old = _mcm.load_registries(self.library_dir, mc), _mcm.load_registries(self.library_dir, prev) if prev else None
        ch = _mcm.changes(old, new) if new is not None and old is not None else None
        added = {k["kind"]: k["added"] for k in ch["shown"]} if ch else None
        return {"has_data": True, "mc": mc, "date": rels[i]["date"], "wiki": _mcm.wiki(mc),
                "notes": _mcm.linked_notes(_mcm.load_notes(self.library_dir, mc), new, added), "scanned": new is not None,
                "changes": ch, "releases": [r["mc"] for r in rels],
                "previous": rels[i + 1]["mc"] if i + 1 < len(rels) else None, "next": rels[i - 1]["mc"] if i > 0 else None,
                "loaders": [{**l, "has": l["name"] == "Vanilla" or mc in L.get(l["name"], {}),
                             **(L.get(l["name"], {}).get(mc) or {})} for l in _mcm.LOADERS],
                "mods": [{"id": m, "name": self._name(m)} for m in mods],
                "packs": [p for p in self._all_packs() if p["mc"] == mc]}

    def minecraft_thing(self, kind: str, ident: str) -> dict:
        """One game thing (a mob, item, block, biome…) across every scanned release: when it came in, when it went,
        what Mojang's notes said about it then, and its item page if the pack has it."""
        rels = [r["mc"] for r in self._mcdata().get("releases", [])]
        hist = _mcm.history(self.library_dir, rels, kind, ident)
        mod = ident.split(":")[0]
        source = {"mod": mod, "name": "Vanilla Minecraft" if mod == "minecraft" else self._name(mod), "vanilla": mod == "minecraft"}
        if not any(h["has"] for h in hist):
            if kind in ("item", "block") and ident in self.items:      # a mod's item: a page from the pack alone
                return {"has_data": True, "kind": kind, "label": "Items", "id": ident, "name": self.name_of(ident),
                        "history": [], "events": [], "oldest": None, "wiki": None, "related": {}, "related_in": None,
                        "egg": None, "spawns": None, "twin": None, "pack": self.ref.name, "in_pack": True, "source": source,
                        "made": None, **self._thing_extras(ident)}
            return {"has_data": False}
        events, prev = [], None
        for h in hist:
            if prev is not None and h["has"] != prev:
                events.append({"mc": h["mc"], "what": "added" if h["has"] else "removed"})
            prev = h["has"]
        name = ident.split(":")[-1].split("/")[-1].replace("_", " ")
        for e in events:
            e["notes"] = _mcm.note_mentions(self.library_dir, e["mc"], name)
        label = dict(_mcm.SHOWN).get(kind, kind)
        newest_reg = next((r for r in (_mcm.load_registries(self.library_dir, m) for m in rels) if r is not None), {})
        egg = spawns = None
        if kind == "entity_type":
            eid = ident + "_spawn_egg"
            if eid in set(newest_reg.get("item", [])) or eid in self.items:
                egg = {"id": eid, "name": _mcm.display_name(eid), "in_pack": eid in self.items,
                       "recipes": [_recipe_summary(r, self.recipes[r], self.name_of) for r in self.recipes_by_result.get(eid, [])[:20]]}
        twin = None
        reg_items = set(newest_reg.get("item", [])) | set(self.items)
        # Same id as an item means the inventory form of the thing (armor stand, boat, trident). Mobs are left out:
        # minecraft:chicken the item is raw chicken, not the mob.
        if kind == "entity_type" and ident in reg_items and egg is None:
            twin = {"kind": "item", "id": ident, "name": _mcm.display_name(ident)}
        elif kind in ("item", "block") and ident in set(newest_reg.get("entity_type", [])) and ident + "_spawn_egg" not in reg_items:
            twin = {"kind": "entity_type", "id": ident, "name": _mcm.display_name(ident)}
        item_id = ident if kind in ("item", "block") else twin["id"] if twin and twin["kind"] == "item" else None
        made = None
        if item_id:
            stem = item_id.split(":")[-1]
            made = {"item": item_id, "pack": [_recipe_summary(r, self.recipes[r], self.name_of) for r in self.recipes_by_result.get(item_id, [])[:20]],
                    "game": [r for r in newest_reg.get("recipe", []) if r.split(":")[-1] == stem or r.split(":")[-1].startswith(stem + "_from_")]}
        if kind == "item" and ident.endswith("_spawn_egg"):
            mob = ident[: -len("_spawn_egg")]
            if mob in set(newest_reg.get("entity_type", [])):
                spawns = {"id": mob, "name": _mcm.display_name(mob)}
        last = next(h["mc"] for h in reversed(hist) if h["has"]) if any(h["has"] for h in hist) else hist[-1]["mc"]
        return {"has_data": True, "kind": kind, "label": label, "id": ident, "name": name[:1].upper() + name[1:],
                "history": hist, "events": events, "oldest": hist[0]["mc"], "wiki": _mcm.wiki_thing(ident),
                "enchantment": next((e for e in self.enchantments() if e["id"] == ident), None) if kind == "enchantment" else None,
                "egg": egg, "spawns": spawns, "pack": self.ref.name, "twin": twin, "made": made, "source": source,
                **self._thing_extras(ident),
                "related": _mcm.related(_mcm.load_registries(self.library_dir, last) or {}, ident), "related_in": last,
                "in_pack": ident in self.items if kind in ("item", "block") else False}

    def minecraft_catalog(self, kind: str) -> dict:
        """Everything of one kind in the game (mobs, items, biomes…) with the release each came in; and every kind's count."""
        rels = [r["mc"] for r in self._mcdata().get("releases", [])]
        newest = next((m for m in rels if _mcm.load_registries(self.library_dir, m) is not None), None)
        reg = _mcm.load_registries(self.library_dir, newest) if newest else {}
        kinds = [{"kind": k, "label": lab, "count": len(reg.get(k, []))} for k, lab in _mcm.SHOWN if reg.get(k)]
        c = _mcm.catalog(self.library_dir, rels, kind) if kind else {}
        if kind == "entity_type" and c.get("things"):
            items = set(reg.get("item", []))
            for t in c["things"]:
                t["egg"] = t["id"] + "_spawn_egg" if t["id"] + "_spawn_egg" in items else None
                t["item"] = t["id"] in items and not t["egg"]
                n = t["id"].split(":")[-1]
                t["group"] = ("Mobs" if t["egg"] else "Boats, rafts and minecarts" if re.search(r"(boat|raft|minecart)$", n)
                              else "Thrown, fired and effects" if re.search(r"(arrow|potion|pearl|snowball|egg|fireball|trident|charge|skull|bobber|firework|experience|bottle|ball|spit|bullet|fangs|cloud|bolt|tnt|block|eye_of_ender|shulker_bullet|item)$", n)
                              else "Other")
        return {"has_data": bool(newest), "kinds": kinds, "kind": kind, "label": dict(_mcm.SHOWN).get(kind, kind), **c,
                "in_pack": sorted(i for i in self.items if i.startswith("minecraft:")) if kind in ("item", "block") else []}

    def minecraft_compare(self, a: str, b: str) -> dict:
        """Two releases side by side: the releases in between (each with its changes on the wiki), which loaders have
        builds for each, and which library mods say they run on one, the other or both."""
        rels = self._mcdata().get("releases", [])
        pos = {r["mc"]: n for n, r in enumerate(rels)}
        if a not in pos or b not in pos:
            return {"has_data": False}
        if pos[a] < pos[b]:
            a, b = b, a                                   # a = older, b = newer
        between = [{"mc": r["mc"], "date": r["date"], "wiki": _mcm.wiki(r["mc"])} for r in rels[pos[b]:pos[a]]][::-1]
        va, vb = self.minecraft_version(a), self.minecraft_version(b)
        ma, mb = {m["id"] for m in va["mods"]}, {m["id"] for m in vb["mods"]}
        nm = lambda s: [{"id": m, "name": self._name(m)} for m in sorted(s, key=lambda m: self._name(m).lower())]
        ra, rb = _mcm.load_registries(self.library_dir, a), _mcm.load_registries(self.library_dir, b)
        for r in between:
            n = _mcm.load_notes(self.library_dir, r["mc"])
            r["notes_title"] = n["title"] if n else ""
        return {"has_data": True, "older": a, "newer": b, "between": between,
                "changes": _mcm.changes(ra, rb) if ra is not None and rb is not None else None,
                "missing_scans": [x for x in (a, b) if _mcm.load_registries(self.library_dir, x) is None],
                "loaders": [{"name": la["name"], "short": la["short"], "color": la["color"], "older": la["has"], "newer": lb["has"],
                             "older_stable": la.get("stable", True), "newer_stable": lb.get("stable", True)}
                            for la, lb in zip(va["loaders"], vb["loaders"])],
                "both": nm(ma & mb), "only_older": nm(ma - mb), "only_newer": nm(mb - ma)}

    def upgrade_report(self) -> dict:
        """Should this pack move to a newer Minecraft? Per newer release: which mods have a build there (Modrinth, by jar
        hash), which do not (and the mods that need them, which go too), and which Modrinth does not know. Lost mods come
        with what they carry (items, quests, mods that need them) so you can see what each version costs."""
        f = self.library_dir / "upgrade" / f"{self.ref.name}.json"
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"has_data": False}
        mods, req, users = self._mod_graph()
        ids = {m["id"] for m in mods}
        jar_of = {m: j for j, v in d["jars"].items() for m in v["mods"] if m in ids}
        items_by = Counter(it.get("mod", i.split(":")[0]) for i, it in self.items.items())
        quests = Counter(i.split(":")[0] for i in self._quest_items())
        unknown = sorted(m for m in ids if m in jar_of and not d["jars"][jar_of[m]]["project"])
        role = _mc.roles(req, items_by, quests)
        weight = lambda m: _mc.ROLE_WEIGHT[role.get(m, "mod")]
        known = [m for m in ids if m in jar_of and d["jars"][jar_of[m]]["project"]]
        total = sum(weight(m) for m in known) or 1
        info = lambda m: {"id": m, "name": self._name(m), "items": items_by.get(m, 0), "quests": quests.get(m, 0),
                          "needed_by": len(users.get(m, ())), "role": role.get(m, "mod")}
        by_name = lambda ms: sorted((info(m) for m in ms), key=lambda x: x["name"].lower())
        rows = []
        for mc, got in d["targets"].items():
            lost = {m for m in ids if m in jar_of and d["jars"][jar_of[m]]["project"] and jar_of[m] not in got}
            gone = set().union(*[_mc.cascade(m, users) for m in lost]) if lost else set()
            also = gone - lost
            kept = [m for m in ids if m in jar_of and jar_of[m] in got and m not in gone]
            rows.append({"mc": mc, "have": len(kept), "kept": by_name(kept),
                         # how much of the pack comes along, pillars weighing most (modcards.roles)
                         "score": round(100 * sum(weight(m) for m in kept) / total),
                         "pillars_lost": sum(1 for m in gone if role.get(m) == "pillar"),
                         "lost": by_name(lost), "also": by_name(also),
                         "items_lost": sum(items_by.get(m, 0) for m in gone), "quests_lost": sum(quests.get(m, 0) for m in gone)})
        updates = None
        if "updates" in d:                                 # checks from before this field say nothing about updates
            updates = sorted(({**info(m), "have": d["jars"][j].get("version"), "new": v}
                              for j, v in d["updates"].items() for m in d["jars"][j]["mods"] if m in ids),
                             key=lambda x: x["name"].lower())
        best = max(rows, key=lambda r: (r["score"], r["mc"]), default=None)
        return {"has_data": True, "checked": d["checked"], "current": d["current"], "loader": d.get("loader", ""), "mods": len(ids),
                "unknown": by_name(unknown), "rows": rows, "updates": updates, "best": best and best["mc"],
                "pillars": sum(1 for m in ids if role.get(m) == "pillar")}

    def _pack_mod_ids(self) -> set:
        return {m["id"] for m in self._mod_graph()[0]}

    def conflicts(self) -> dict[str, list]:
        """Problems seen when two mods were tested together: the pair failed to start, or logged errors neither logs alone."""
        if "_conflicts" in self.__dict__:
            return self._conflicts
        runs = self.impact().get("runs") or []
        alone = {r["mods"][0]: (r.get("log") or {}).get("errors") or 0 for r in runs if len(r["mods"]) == 1 and r["ok"]}
        out: dict[str, list] = {}
        for r in runs:
            if len(r["mods"]) != 2:
                continue
            a, b = r["mods"]
            errs = (r.get("log") or {}).get("errors") or 0
            why = None
            if not r["ok"]:
                why = "would not start together" + (": " + r["problem"][:120] if r.get("problem") else "")
            elif errs > alone.get(a, 0) + alone.get(b, 0) + 2:
                why = f"{errs - alone.get(a, 0) - alone.get(b, 0)} more log errors together than apart"
            if why:
                out.setdefault(a, []).append({"with": b, "why": why})
                out.setdefault(b, []).append({"with": a, "why": why})
        self._conflicts = out
        return out

    def review_data(self) -> dict:
        """Library mods not in this pack that a headless run has loaded: their items with categories and an estimated layer."""
        if "_review" in self.__dict__:
            return self._review
        out = {}
        pack_mods = self._pack_mod_ids() | {i.split(":")[0] for i in self.items}
        for mod in _lib.known(self.library_dir):
            if mod in pack_mods:
                continue
            d = _review.load(mod, self.ref.workspace_dir / "headless")
            if not d:
                continue
            tags = (d["tags"] or {}).get("item", {})
            tags_of: dict[str, set] = {}
            for t, members in tags.items():
                for i in members:
                    tags_of.setdefault(i, set()).add(t)
            lay = _review.layers(d["recipes"], self.item_to_layer, {**self.tags.get("item", {}), **tags})
            items, cats_list = [], []
            for it in d["items"]:
                iid = it["id"]
                blk = d["blocks"].get(iid, {})
                info = {"id": iid, "tags": tags_of.get(iid, set()), "comps": set(it.get("components", {})), "tool": it.get("tool"),
                        "food": "minecraft:food" in it.get("components", {}), "block": bool(blk), "block_entity": bool(blk.get("blockEntity")),
                        "jobs": _cmp.tool_stats(it.get("tool")).get("jobs")}
                cats, units = _cat.item_categories(info)
                cats_list.append(cats)
                rec = next((r for r in d["recipes"].values() if iid in _outputs(r)), None)
                cost = [f"{c['count']}× {self.name_of(c['what']) if c['what'] in self.items else _display_name(c['what'])[1]}"
                        for c in _gens.crafting_cost(rec)] if rec else []
                items.append({"id": iid, "name": _display_name(iid)[1], "layer": lay.get(iid), "categories": cats, "power": units, "cost": cost})
            out[mod] = {"run": d["run"], "items": items, "links": _review.links(d["recipes"], mod, pack_mods, {**self.tags.get("item", {}), **tags}),
                        "categories": _cat.mod_categories(cats_list, items=len(items))}
        self._review = out
        return out

    def categories(self) -> dict:
        """Item categories from pack data, and each mod's categories built from its items (categories/)."""
        if "_cats" in self.__dict__:
            return self._cats
        tags_of: dict[str, set] = {}
        for t, members in self.tags.get("item", {}).items():
            for i in members:
                tags_of.setdefault(i, set()).add(t)
        cap = {i["id"]: i for i in self._cap_json("items.json").get("items", [])}
        tips = self._cmp_data()["tips"]
        types = {r.get("type") for r in self.recipes.values() if r.get("type")}
        machine: Counter = Counter()
        blockgen = set(self._cmp_suggest("cobble"))
        for t in types:
            if _layer_free(t):
                continue
            for i in {x for slot in self.stations.slots(t) for x in slot}:
                machine[i] += 1
                if re.search(r"blockgen|generator_type|cobble", t):
                    blockgen.add(i)
        wg = self._cap_json("worldgen.json")
        ores = {tg.get("block") for o in wg.get("ores", []) for tg in o.get("targets", []) if isinstance(tg, dict)}
        made = {o for r in self.recipes.values() for o in _outputs(r)}
        loot = {i for i, es in self._loot_index().items() if not i.startswith("#") and any(e.get("kind") in ("chest", "entity", "archaeology", "gift", "fishing") for e in es)}
        blocks = {b["id"]: b for b in self._cap_json("blocks.json").get("blocks", [])}
        items, by_mod, units, magic, labelled, by_hand = {}, {}, {}, Counter(), Counter(), {}
        libc: dict = {}
        for iid, it in self.items.items():
            c = cap.get(iid, {})
            mod = it.get("mod", iid.split(":")[0])
            info = {"id": iid, "tags": tags_of.get(iid, set()), "comps": set(c.get("components", {})), "tool": c.get("tool"),
                    "food": "minecraft:food" in c.get("components", {}), "tips": tips.get(iid, []), "machine_types": machine.get(iid, 0),
                    "ore": iid in ores, "spawn_egg": iid.endswith("_spawn_egg"), "loot_only": iid in loot and iid not in made,
                    "blockgen": iid in blockgen, "jobs": _cmp.tool_stats(c.get("tool")).get("jobs"),
                    "block": iid in blocks, "block_entity": bool(blocks.get(iid, {}).get("blockEntity")),
                    "used_in_other": any(r.split(":", 1)[0] != mod for r in self.recipes_using_item.get(iid, []))}
            cats, u = _cat.item_categories(info)
            items[iid] = {"categories": cats, "power": u, "purpose": _cat.purpose(info)}
            own = _lib.item_facts(self.library_dir, iid, libc).get("categories") if _lib._ID.match(iid.partition(":")[0]) else None
            if own:                                       # labelled by hand: that replaces the guess, which stays as a hint
                items[iid].update(categories=own, guessed=cats, labelled=True)
                cats = own
                labelled[mod] += 1
                by_hand.setdefault(mod, Counter()).update(own)
            magic[mod] += _cat.magic_look(info)
            by_mod.setdefault(mod, []).append(cats)
            for x in u:
                units.setdefault(mod, Counter())[x] += 1
        ns = lambda rows, key="id": Counter(str(r.get(key, "")).split(":")[0] for r in rows)
        ents = ns([e for e in self._cap_json("entities.json").get("entities", []) if e.get("category") not in ("misc", None)])
        bios = ns(self._cap_json("biomes.json").get("biomes", []))
        structs, dims = ns(wg.get("structures", [])), ns(wg.get("dimensions", []))
        mods, _, users = self._mod_graph()
        content = {m for m, v in by_mod.items() if len(v) >= 5}
        anchors = self.addon_anchors({m for m, v in by_mod.items() if len(v) >= 20 and not re.search(r"lib|api|core", m)})
        out = {}
        for m in mods:
            mid = m["id"]
            lib = _lib.load(self.library_dir, mid)
            ver = (lib.get("versions") or {}).get(lib.get("latest"), {})
            out[mid] = _cat.mod_categories(by_mod.get(mid, []), items=len(by_mod.get(mid, [])), addons=len(users.get(mid, ())),
                                           description=ver.get("description", "") or lib.get("summary", ""), name=m.get("name", ""),
                                           biomes=bios.get(mid, 0), structures=structs.get(mid, 0), entities=ents.get(mid, 0),
                                           dimensions=dims.get(mid, 0), magic_items=magic.get(mid, 0))
            have = {a["name"]: a for a in out[mid]["adds"]}
            for c in lib.get("categories", []):                 # the mod itself labelled by hand
                if c in have:
                    have[c]["labelled"] = have[c].get("labelled") or True
                else:
                    out[mid]["adds"].append({"name": c, "count": 0, "share": None, "source": "labelled", "labelled": True})
            for c, n in (by_hand.get(mid) or {}).items():       # a hand label always counts, even on one item
                if c in have:
                    have[c]["labelled"] = n
                else:
                    out[mid]["adds"].append({"name": c, "count": n, "share": round(n / max(len(by_mod.get(mid, [])), 1), 3),
                                             "source": "labelled", "labelled": n})
        self._cats = {"items": items, "mods": out, "power": {m: dict(c) for m, c in units.items()}, "anchors": anchors, "labelled": dict(labelled)}
        return self._cats

    def mod_card(self, mod_id: str) -> dict:
        """The cascade and the losses if one mod is removed."""
        mods, req, users = self._mod_graph()
        if mod_id not in req:
            return {"has_data": False}
        removed = _mc.cascade(mod_id, users)
        loot_items = {i for i in self._loot_index() if not i.startswith("#")}
        res = _mc.lose(removed, self.items, self.recipes, self.tags.get("item", {}), loot_items, self._quest_items())
        res["cascade"] = sorted(removed - {mod_id})
        res["has_data"] = True
        res["id"] = mod_id
        res["names"] = {i: self.name_of(i) for i in res["stranded_sample"]}
        res["library"] = self.library(mod_id)
        return res

    def _loot_index(self) -> dict:
        if "_loot_ix" not in self.__dict__:
            tables = _loot.load(self.ref.workspace_dir / "capture" / "mod" / "loot.json")
            self._loot_tables = tables
            self._loot_ix = _loot.index(tables)
        return self._loot_ix

    def _loot_overrides_file(self):
        return self.ref.workspace_dir / "loot_overrides.json"

    def loot_overrides(self) -> dict:
        try:
            return json.loads(self._loot_overrides_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def set_loot_override(self, table: str, item: str, remove: bool) -> str | None:
        """Mark an item to be removed from a loot table in the export (or put it back)."""
        self._loot_index()
        if table not in self._loot_tables:
            return "no such loot table"
        if not item:
            return "no item given"
        o = self.loot_overrides()
        cur = set(o.get(table, {}).get("remove", []))
        (cur.add if remove else cur.discard)(item)
        if cur:
            o[table] = {"remove": sorted(cur)}
        else:
            o.pop(table, None)
        self._loot_overrides_file().write_text(json.dumps(o, indent=2, sort_keys=True), encoding="utf-8")
        return None

    def _loot_export_files(self) -> dict:
        self._loot_index()
        return _loot.override_files(self._loot_tables, self.loot_overrides())

    def _loot_modifiers(self) -> list:
        if "_lootmods" not in self.__dict__:
            self._lootmods = _loot.modifiers(self.ref.workspace_dir / "capture" / "mod" / "lootmods.json")
        return self._lootmods

    def loot(self, q: str = "", kind: str = "", item: str = "", table: str = "") -> dict:
        """Where items drop (from the game mod's loot.json). By item id, by search text, or the contents of one table."""
        ix = self._loot_index()
        if not self._loot_tables:
            return {"has_data": False}
        ov = self.loot_overrides()
        def view(e):
            return {**e, "removed": item in ov.get(e["table"], {}).get("remove", []), "source_name": self.name_of(e["source"]) if e["kind"] in ("block", "entity") and e["source"] in self.items else e["source"]}
        if table:
            gone = set(ov.get(table, {}).get("remove", []))
            rows = [{"id": i, "name": self.name_of(i), "removed": i in gone, **{k: e[k] for k in ("chance", "min", "max", "note")}}
                    for i, es in ix.items() for e in es if e["table"] == table]
            rows.sort(key=lambda r: -r["chance"])
            mods = [m for m in self._loot_modifiers() if table in m["mentions"]]
            return {"has_data": True, "table": table, "items": rows, "modifiers": [{k: m[k] for k in ("id", "type")} for m in mods]}
        def sources(i):
            es = ix.get(i, [])
            return [view(e) for e in sorted(es, key=lambda e: -e["chance"]) if not kind or e["kind"] == kind]
        if item:
            mods = [{k: m[k] for k in ("id", "type")} for m in self._loot_modifiers() if item in m["mentions"]]
            return {"has_data": True, "item": item, "name": self.name_of(item), "sources": sources(item), "modifiers": mods}
        ql = q.lower().strip()
        rows = []
        for i in ix:
            if i not in self.items or (ql and ql not in (self.name_of(i) + " " + i).lower()):
                continue
            nat = _loot.natural(ix[i])
            if kind and not any(e["kind"] == kind for e in ix[i]):
                continue
            rows.append({"id": i, "name": self.name_of(i), "n": len(ix[i]), "natural": len(nat),
                         "kinds": sorted({e["kind"] for e in ix[i]})})
        rows.sort(key=lambda r: (-r["natural"], r["name"]))
        tables = sorted(t for t in self._loot_tables if ql and ql in t.lower() and (not kind or t.split(":")[1].startswith(kind)))[:40]
        n_over = sum(len(o.get("remove", [])) for o in ov.values())
        return {"has_data": True, "total": len(rows), "items": rows[:80], "tables": tables, "tables_total": len(self._loot_tables),
                "overrides": [{"table": t, "remove": [{"id": i, "name": self.name_of(i)} for i in o["remove"]]} for t, o in sorted(ov.items())],
                "overrides_count": n_over,
                "modifiers": [{"id": m["id"], "type": m["type"], "mentions": m["mentions"][:12], "text": m["text"]} for m in self._loot_modifiers()]}

    def generators(self) -> dict:
        """Block generator output per tier and recipe, from the game mod's generators.json and the pack's recipes."""
        cap = self.ref.workspace_dir / "capture" / "mod"
        tick, tiers = _gens.load_tiers(cap / "generators.json")
        emc = {}
        try:
            emc = {e["id"]: e["emc"] for e in json.loads((cap / "emc.json").read_text(encoding="utf-8"))["data"]["emc"]}
        except (OSError, ValueError, KeyError):
            pass
        v = _gens.build(self.recipes, tiers, tick, emc)
        for r in v["rows"]:
            r["name"] = self.name_of(r["result"])
            r["needs"] = [self.name_of(n) if n in self.items else n.split(":")[-1] for n in r["needs"]]
        for t in v["tiers"]:
            t["name"] = self.name_of(t["id"])
        v["has_data"] = bool(tiers)
        return v

    def _key_owner_file(self):
        return self.ref.workspace_dir / "keybinding_owners.json"

    def keybindings(self, q: str = "", status: str = "conflict", limit: int = 500) -> dict:
        """Key bindings from the game mod's dump with the mod each belongs to and which ones fight over a key."""
        kf = self.ref.workspace_dir / "capture" / "mod" / "keybindings.json"
        mtime = lambda f: f.stat().st_mtime if f.exists() else None
        stamp = (mtime(kf), mtime(self._key_owner_file()))
        if self.__dict__.get("_keys_view", (None,))[0] != stamp:      # matching owners is ~0.1 s: once per file change
            keys = _keys.load(kf)
            try:
                overrides = json.loads(self._key_owner_file().read_text(encoding="utf-8"))
            except (OSError, ValueError):
                overrides = {}
            mod_ids = {i.split(":")[0] for i in self.items}
            self._keys_view = (stamp, keys, mod_ids, _keys.view(keys, mod_ids, overrides))
        _, keys, mod_ids, v = self._keys_view
        rows = v["rows"]
        counts = {"conflict": sum(1 for r in rows if r["conflict"]), "unowned": sum(1 for r in rows if not r["owner"]),
                  "unbound": sum(1 for r in rows if r.get("unbound")), "all": len(rows)}
        def keep(r):
            if status == "conflict" and not r["conflict"]: return False
            if status == "unowned" and r["owner"]: return False
            if status == "unbound" and not r.get("unbound"): return False
            hay = " ".join(str(r.get(f, "")) for f in ("name", "id", "key", "owner", "categoryName", "category")).lower()
            return not q or q.lower() in hay
        rows = [r for r in rows if keep(r)]
        rows.sort(key=lambda r: (r["key"] if status == "conflict" else r["owner"] or "~", r["name"]))
        return {"counts": counts, "total": len(rows), "rows": rows[:limit], "has_data": bool(keys),
                "mods": sorted(mod_ids | {"minecraft"})}

    def set_key_owner(self, category: str, mod: str) -> str | None:
        if not category:
            return "no category given"
        try:
            table = json.loads(self._key_owner_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            table = {}
        if mod:
            table[category] = mod
        else:
            table.pop(category, None)
        self._key_owner_file().write_text(json.dumps(table, indent=2, sort_keys=True), encoding="utf-8")
        return None

    def set_station(self, rtype: str, stations: list | None) -> str | None:
        """Set the machine(s) a recipe type needs. ``stations``: a list of alternatives, each an id/glob/#tag or several
        joined with ' + ' (all needed); [] means no machine; None removes the pack's own answer."""
        if not rtype or rtype == "?":
            return "no recipe type given"
        table = dict(self.stations.pack)
        if stations is None:
            table.pop(rtype, None)
        else:
            alts = []
            for a in stations:
                parts = [x.strip() for x in str(a).split("+") if x.strip()]
                if parts:
                    alts.append(parts if len(parts) > 1 else parts[0])
            table[rtype] = alts
        _write_stations(self.ref.workspace_dir / "stations.json", table)
        self._compute_layers()
        return None

    def set_source(self, item: str, how: str, needs: list) -> str | None:
        """Record how an item is made (empty how and needs removes it). Returns an error text or None."""
        if item not in self.items:
            return f"{item} is not an item in this pack"
        bad = [n for n in needs if n not in self.items]
        if bad:
            return "not items in this pack: " + ", ".join(bad)
        if item in needs:
            return "an item cannot need itself"
        sources = dict(self.hand_sources)
        if not how.strip() and not needs:
            sources.pop(item, None)
        else:
            sources[item] = {"how": how.strip(), "needs": needs}
        _mapping.save_sources(self.ref.workspace_dir / "sources.json", sources)
        self.hand_sources = sources
        self._compute_layers()
        for k in ("_item_ages", "_item_gates", "_age_map", "_item_mods"):     # the ages map reads them too
            self.__dict__.pop(k, None)
        return None

    def _stuck(self, iid: str) -> str:
        """For an item with no depth: the chain of things it waits on, as names, ending at what cannot be obtained."""
        if iid in self.item_to_layer:
            return ""
        cache = self.__dict__.setdefault("_stuck_cache", {})
        if iid not in cache:
            chain = _blocker(iid, self._index(), self.tags.get("item", {}), self._depth_for_blockers(), self.stations)
            names = [self.name_of(c) if c in self.items else c for c in chain if c]
            end = "no recipe or source found" if chain and chain[-1] == "" else "something it needs cannot be made"
            cache[iid] = " needs ".join(names[:5]) + ": " + end
        return cache[iid]

    def get_tier_board(self) -> dict:
        tiers = self.milestones.get("tiers", [])
        lanes = [{"id": l.get("id"), "name": l.get("name", l.get("id")), "pack": l.get("pack")}
                 for l in self.milestones.get("lanes", [])
                 if isinstance(l, dict) and not (l.get("crossover") or l.get("optional"))]
        lane_name = {l["id"]: l["name"] for l in lanes}
        lane_name["shared"] = "Shared"
        placed: dict[int, list[str]] = {}
        for c in self.age_map()["chapters"]:
            placed.setdefault(c["age"], []).append(c["title"])

        columns: list[dict] = []
        cover = age_coverage(self.milestones)
        for n, tier in enumerate(tiers):
            tier_id = tier.get("id")
            col_items: list[dict] = []
            seen = set()

            def add_item(iid: str, kind: str, note: str, lane: str):
                if (iid, lane) in seen or iid not in self.items:
                    return
                seen.add((iid, lane))
                item = self.items[iid]
                col_items.append({
                    "id": iid, "name": self.name_of(iid),
                    "mod": _mod_display(item.get("mod") or iid.split(":")[0]),
                    "layer": self.item_to_layer.get(iid),
                    "stuck": self._stuck(iid),
                    "tier": tier_id, "kind": kind, "note": note,
                    "lane": lane, "lane_name": lane_name.get(lane, lane),
                })

            def entry_parts(entry):
                if isinstance(entry, dict):
                    return entry.get("item"), entry.get("kind", "gate"), entry.get("note", "")
                return entry, "gate", ""

            for entry in tier.get("shared", []):
                iid, kind, note = entry_parts(entry)
                if iid:
                    add_item(iid, kind, note, "shared")
            for lane, lane_entries in tier.get("cells", {}).items():
                for entry in lane_entries:
                    iid, kind, note = entry_parts(entry)
                    if iid:
                        add_item(iid, kind, note, lane)
            full = tier.get("name", tier_id)
            title, _, rest = full.partition(" (")
            layers = [i["layer"] for i in col_items if i["layer"] is not None and i["kind"] == "gate"]
            columns.append({
                "id": tier_id, "name": full, "title": title, "detail": rest.rstrip(")"),
                "meaning": tier.get("meaning", ""), "lane_neutral": bool(tier.get("lane_neutral")),
                "coverage": cover.get(tier_id),
                "chapters": sorted(placed.get(n, []), key=str.lower),
                "layer_range": [min(layers), max(layers)] if layers else None,
                "items": col_items,
            })

        return {
            "columns": columns,
            "lanes": lanes,
            "paths": [{"id": l.get("id"), "name": l.get("name", l.get("id"))} for l in age_paths(self.milestones)],
            "status": self.milestones.get("status"),
            "edited": self.ref.milestones_path.exists(),
            "provisional": True,
            "note": "Steps are worked out from the recipes: raw materials are 0 steps, and an item is one step more than the "
                    "deepest ingredient of its easiest recipe. It ignores machine and tool requirements for now.",
            "ores_generate": self.layers_config["ores_generate"],
            "layer_count": len(self.layers),
        }

    def reset_milestones(self):
        """Drop Pack Forge's edited copy and read the pack repo's file again."""
        if self.ref.milestones_path.exists():
            self.ref.milestones_path.unlink()
        self.milestones = {}
        path = self.milestones_path()
        if path.exists():
            with open(path) as f:
                self.milestones = json.load(f)
        self.index_ages()

    # ------------------------------------------------------------------
    # Recipe edits (stored apart from the snapshot, see edits/)
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Quest book (read from the workspace copy, else the pack repo's)
    # ------------------------------------------------------------------

    def _quests_root(self) -> Path:
        return self.ref.quests_dir if self.ref.quests_dir.is_dir() else self.ref.repo_quests_dir

    def book(self) -> Book | None:
        """The quest book as the draft has it: the live files with the draft laid over them (PF-74)."""
        if not hasattr(self, "_book"):
            d = self._quests_root()
            self._book = Book(d, overrides=self.draft_files(), gone=set(self.draft_gone())) if d.is_dir() else None
        return self._book

    def live_book(self) -> Book | None:
        """The quest book as the files have it, without the draft."""
        if not hasattr(self, "_live_book"):
            d = self._quests_root()
            self._live_book = Book(d) if d.is_dir() else None
        return self._live_book

    # ---- the draft (quests/draft.py): one per pack, over the live quest files --------------------------------
    @property
    def draft_path(self) -> Path:
        return self.ref.workspace_dir / "edits" / "draft.json"

    def _quest_files(self) -> dict:
        """The live chapter files: {"texts": {file name: text}, "ids": {file name: chapter id},
        "typed": {quest id: typed quest}, "home": {quest id: file name}, "lang": lang text or None}."""
        if "_qfiles" not in self.__dict__:
            from quests import cleanup, snbt as _snbt
            root = self._quests_root()
            texts, ids, typed, home = {}, {}, {}, {}
            for p in sorted((root / "chapters").glob("*.snbt")) if root.is_dir() else []:
                t = p.read_text(encoding="utf-8")
                try:
                    top = _snbt.loads(t, typed=True)
                except _snbt.SnbtError:
                    continue
                texts[p.stem], ids[p.stem] = t, str(top.get("id"))
                for q in top.get("quests", []):
                    if isinstance(q, dict) and "id" in q:
                        typed[q["id"]], home[q["id"]] = q, p.stem
            lp = root / "lang" / "en_us.snbt"
            self._qfiles = {"texts": texts, "ids": ids, "typed": typed, "home": home,
                            "lang": lp.read_text(encoding="utf-8") if lp.is_file() else None}
        return self._qfiles

    def draft(self) -> dict:
        from quests import draft as _draft
        return _draft.load(self.draft_path)

    @staticmethod
    def quest_missing(entry: dict, plain: dict) -> list[str]:
        """What a quest in the draft still lacks before it can go in the game. While anything is missing it is a
        draft: it stays in the tool and export leaves it out (an edited live quest keeps its live version)."""
        out = []
        if not entry.get("chapter"):
            out.append("chapter")
        if not plain.get("tasks"):
            out.append("task")
        return out

    def draft_ready(self) -> dict:
        """The draft with its unfinished quests left out: what export writes."""
        from quests import draft as _draft, snbt as _snbt
        d = self.draft()
        keep = {}
        for qid, e in d["quests"].items():
            try:
                plain = _draft.to_plain(_snbt.loads(e["snbt"], typed=True))
            except _snbt.SnbtError:
                continue
            if not self.quest_missing(e, plain):
                keep[qid] = e
        return {**d, "quests": keep}

    def draft_files(self, ready_only: bool = False) -> dict[str, str]:
        """draft_edit_files with the saved layouts laid over every chapter that has one."""
        from quests import draft as _draft
        out, lays = self._draft_edit_files(ready_only), self._layout_edits()
        if lays:
            f = self._quest_files()
            made = {c["filename"]: cid for cid, c in self.draft()["chapters"].items()}
            for fn, cid in {**f["ids"], **made}.items():
                text = out.get(f"chapters/{fn}.snbt", f["texts"].get(fn))
                if cid in lays and text is not None and (new := _draft.lay_out(text, lays[cid])) != text:
                    out[f"chapters/{fn}.snbt"] = new
        return out

    def _draft_edit_files(self, ready_only: bool = False) -> dict[str, str]:
        """{path under the quests folder: new text} for every file the draft changes. The tool's own book shows
        every quest in the draft; export (ready_only) leaves out the drafts that still lack a chapter or a task."""
        from quests import draft as _draft
        d = self.draft_ready() if ready_only else self.draft()
        if not any(d[k] for k in ("quests", "removed", "chapters", "groups", "chapter_edits", "deleted_chapters", "deleted_groups")):
            return {}
        f = self._quest_files()
        gone = set(d["deleted_chapters"])
        f = {**f, "texts": {fn: t for fn, t in f["texts"].items() if f["ids"][fn] not in gone},
             "ids": {fn: c for fn, c in f["ids"].items() if c not in gone}}
        # chapters made in the draft join the live files as empty ones, so their quests go in like any chapter's
        made = {c["filename"]: (cid, _draft.new_chapter_text(cid, c, f["lang"] is None)) for cid, c in d["chapters"].items()}
        texts = {**f["texts"], **{fn: t for fn, (_, t) in made.items()}}
        ids = {**f["ids"], **{fn: cid for fn, (cid, _) in made.items()}}
        files, lang = _draft.apply(texts, ids, f["lang"], d)
        for fn, (_, t) in made.items():
            files.setdefault(fn, t)
        if f["lang"] is not None and (d["chapters"] or d["groups"] or d["deleted_chapters"] or d["deleted_groups"]):
            base = lang if lang is not None else f["lang"]
            for cid in d["deleted_chapters"]:
                base = _draft._lang_set(base, f"chapter.{cid}.title", None)
            for gid in d["deleted_groups"]:
                base = _draft._lang_set(base, f"chapter_group.{gid}.title", None)
            for cid, c in d["chapters"].items():
                base = _draft._lang_set(base, f"chapter.{cid}.title", c.get("title") or None)
            for gid, gr in d["groups"].items():
                base = _draft._lang_set(base, f"chapter_group.{gid}.title", gr.get("title") or None)
            lang = base if base != f["lang"] else lang
        out = {f"chapters/{fn}.snbt": t for fn, t in files.items()}
        if d["groups"] or d["deleted_groups"]:
            gp = self._quests_root() / "chapter_groups.snbt"
            live = gp.read_text(encoding="utf-8") if gp.is_file() else None
            live = _draft.without_groups(live, set(d["deleted_groups"])) if live else live
            out["chapter_groups.snbt"] = _draft.with_groups(live, d["groups"], f["lang"] is None) if d["groups"] else live
        if lang is not None:
            out["lang/en_us.snbt"] = lang
        return out

    def draft_gone(self) -> list[str]:
        """Chapter files the draft deletes (chapters from the game taken out here), as paths under the quests folder."""
        gone = set(self.draft()["deleted_chapters"])
        return sorted(f"chapters/{fn}.snbt" for fn, cid in self._quest_files()["ids"].items() if cid in gone)

    def chapter_ids(self) -> set[str]:
        """Every chapter: the live files' and those made in the draft, less those deleted here."""
        d = self.draft()
        return (set(self._quest_files()["ids"].values()) - set(d["deleted_chapters"])) | set(d["chapters"])

    def chapter_new(self, body: dict) -> dict:
        """Make a chapter in the draft: {title, group}. It goes last in its group."""
        from quests import draft as _draft
        title = str(body.get("title") or "").strip()
        if not title:
            raise ValueError("a chapter needs a title")
        group = str(body.get("group") or "")
        b, f, d = self.book(), self._quest_files(), self.draft()
        if group and group not in (b.group_order if b else []):
            raise ValueError("no such chapter group")
        taken = _draft.taken_ids(list(f["texts"].values()) + [e["snbt"] for e in d["quests"].values()]) | set(d["chapters"])
        cid = _draft.new_id(taken)
        order = max((c.get("order_index", 0) for c in (b.chapters.values() if b else []) if (c.get("group") or "") == group), default=-1) + 1
        names = set(f["texts"]) | {c["filename"] for c in d["chapters"].values()}
        d["chapters"][cid] = {"title": title, "group": group, "filename": _draft.filename_for(title, names), "order_index": order}
        self._draft_saved(d)
        return {"id": cid}

    def group_new(self, body: dict) -> dict:
        """Make a chapter group in the draft: {title}. It goes last."""
        from quests import draft as _draft
        title = str(body.get("title") or "").strip()
        if not title:
            raise ValueError("a chapter group needs a title")
        f, d = self._quest_files(), self.draft()
        taken = (_draft.taken_ids(list(f["texts"].values()) + [e["snbt"] for e in d["quests"].values()])
                 | set(d["chapters"]) | set(d["groups"]) | set(self.book().group_order if self.book() else []))
        gid = _draft.new_id(taken)
        d["groups"][gid] = {"title": title}
        self._draft_saved(d)
        return {"id": gid}

    def group_delete(self, group_id: str) -> dict:
        """Delete a chapter group. One made in the draft is forgotten (its chapters made here move to no group);
        one from the game must have no chapters left, and export drops it from chapter_groups.snbt (PF-84)."""
        d, b = self.draft(), self.book()
        if group_id not in d["groups"]:
            if not b or group_id not in b.group_order:
                raise ValueError("no such chapter group")
            if any((c.get("group") or "") == group_id for c in b.chapters.values()):
                raise ValueError("this group still has chapters: move or delete them first")
            if group_id not in d["deleted_groups"]:
                d["deleted_groups"].append(group_id)
            self._draft_saved(d)
            return {"ok": True}
        if any(c.get("group") == group_id for c in (self.book().chapters.values() if self.book() else []) if c["id"] not in d["chapters"]):
            raise ValueError("chapters from the game are in this group: move them first")
        del d["groups"][group_id]
        for c in d["chapters"].values():
            if c.get("group") == group_id:
                c["group"] = ""
        self._draft_saved(d)
        return {"ok": True}

    def chapter_settings(self, chapter_id: str) -> dict:
        """What the Chapter tab edits: title, icon, group, and where it sits in its group."""
        b = self.book()
        for g in b.tree()["groups"]:
            ids = [c["id"] for c in g["chapters"]]
            if chapter_id in ids:
                c = g["chapters"][ids.index(chapter_id)]
                edited = chapter_id in self.draft()["chapter_edits"]
                return {"title": c["title"], "icon": c.get("icon"), "group": g["id"], "group_title": g["title"],
                        "place": ids.index(chapter_id) + 1, "of": len(ids), "edited": edited}
        return {}

    def _chapter_set(self, d: dict, chapter_id: str, **vals) -> None:
        """Change a chapter's settings in the draft: straight on a chapter made here, as an edit on one from the game."""
        if chapter_id in d["chapters"]:
            d["chapters"][chapter_id].update(vals)
        else:
            d["chapter_edits"].setdefault(chapter_id, {}).update(vals)

    def chapter_edit(self, chapter_id: str, body: dict) -> dict:
        """{title?, icon?: {item} | {image} | null, group?}. A chapter moved to another group goes last in it."""
        b, d = self.book(), self.draft()
        if chapter_id not in b.chapters and chapter_id not in d["chapters"]:
            raise ValueError("no such chapter")
        vals = {}
        if "title" in body:
            t = str(body["title"] or "").strip()
            if not t:
                raise ValueError("a chapter needs a title")
            vals["title"] = t
        if "icon" in body:
            ic = body["icon"] or None
            if ic and not (isinstance(ic, dict) and (ic.get("item") or ic.get("image"))):
                raise ValueError("an icon is an item or a texture")
            if ic and ic.get("item") and ic["item"] not in self.items:
                raise ValueError(f"{ic['item']} is not in this pack")
            vals["icon"] = {k: ic[k] for k in ("item", "image") if ic.get(k)} if ic else None
        if "group" in body:
            g = str(body["group"] or "")
            if g and g not in b.group_order and g not in d["groups"]:
                raise ValueError("no such chapter group")
            if g != self.chapter_settings(chapter_id).get("group"):
                vals["group"] = g
                last = [c for gr in b.tree()["groups"] if gr["id"] == g for c in gr["chapters"]]
                vals["order_index"] = max((self._order_of(c["id"]) for c in last), default=-1) + 1
        self._chapter_set(d, chapter_id, **vals)
        self._draft_saved(d)
        return {"ok": True, "settings": self.chapter_settings(chapter_id)}

    def _order_of(self, chapter_id: str) -> int:
        c = self.book().chapters.get(chapter_id) or {}
        return int(c.get("order_index", 0) or 0)

    def chapter_reorder(self, chapter_id: str, step: int) -> dict:
        """Move a chapter up (-1) or down (+1) in its group: the group's chapters are numbered again 0, 1, 2…"""
        b, d = self.book(), self.draft()
        g = next((g for g in b.tree()["groups"] if any(c["id"] == chapter_id for c in g["chapters"])), None)
        if g is None:
            raise ValueError("no such chapter")
        ids = [c["id"] for c in g["chapters"]]
        i = ids.index(chapter_id)
        j = max(0, min(len(ids) - 1, i + step))
        ids.insert(j, ids.pop(i))
        for n, cid in enumerate(ids):
            if self._order_of(cid) != n:
                self._chapter_set(d, cid, order_index=n)
        self._draft_saved(d)
        return {"ok": True, "settings": self.chapter_settings(chapter_id)}

    def chapter_delete(self, chapter_id: str) -> dict:
        """Delete a chapter; its quests stay in the draft with no chapter yet. One made in the draft is forgotten;
        one from the game is listed in deleted_chapters, and export removes its file (PF-84)."""
        d = self.draft()
        if chapter_id not in d["chapters"]:
            if chapter_id not in self.chapter_ids():
                raise ValueError("no such chapter")
            b = self.book()
            for q in (b.chapters.get(chapter_id, {}).get("quests", []) if b else []):    # its quests wait in the draft
                e = self.quest_edit(q["id"])
                if e is not None:
                    self.quest_save(q["id"], {"quest": e["quest"], "text": e["text"], "chapter": ""})
            d = self.draft()
            d["chapter_edits"].pop(chapter_id, None)
            if chapter_id not in d["deleted_chapters"]:
                d["deleted_chapters"].append(chapter_id)
            self._draft_saved(d)
            return {"ok": True}
        del d["chapters"][chapter_id]
        for e in d["quests"].values():
            if e.get("chapter") == chapter_id:
                e["chapter"] = ""
        self._draft_saved(d)
        return {"ok": True}

    def _draft_saved(self, d: dict) -> None:
        from quests import draft as _draft
        _draft.save(self.draft_path, d)
        for k in ("_book", "_age_map"):
            self.__dict__.pop(k, None)

    def quest_export_removed(self) -> list[str]:
        """Files export takes out of the game: the chapters deleted here."""
        return [f"config/ftbquests/quests/{rel}" for rel in self.draft_gone()]

    def quest_export_files(self) -> dict[str, bytes]:
        """The draft's quest files for the export package, under the game folder, and the images uploaded here."""
        out = {f"config/ftbquests/quests/{rel}": t.encode() for rel, t in self.draft_files(ready_only=True).items()}
        up = self._upload_dir()
        if up.is_dir():
            out.update({f"kubejs/assets/{f.relative_to(up).as_posix()}": f.read_bytes() for f in sorted(up.rglob("*.png"))})
        return out

    # ---- images for icons: the pack's own (kubejs/assets) and ones uploaded here, which export adds to it
    def _upload_dir(self) -> Path:
        return Path(self.ref.workspace_dir) / "edits" / "assets"

    def pack_images(self) -> dict:
        """Every PNG under the pack's kubejs/assets and the uploads, as FTB texture refs, A to Z by name."""
        out = {}
        for root, new in ((Path(self.ref.repo_assets_dir), False), (self._upload_dir(), True)):
            if not root.is_dir():
                continue
            for f in root.rglob("*.png"):
                parts = f.relative_to(root).as_posix().split("/", 1)
                if len(parts) == 2:
                    ref = parts[0] + ":" + parts[1]
                    out[ref] = {"ref": ref, "name": f.stem.replace("_", " ").replace("-", " "), "folder": parts[1].rsplit("/", 1)[0], "new": new}
        return {"images": sorted(out.values(), key=lambda x: (x["name"].lower(), x["ref"])), "namespace": self._image_namespace()}

    def _image_namespace(self) -> str:
        """Where uploads go: the pack's own asset namespace (the one with most images that isn't minecraft)."""
        root = Path(self.ref.repo_assets_dir)
        counts = {}
        if root.is_dir():
            for d in root.iterdir():
                if d.is_dir() and d.name != "minecraft":
                    counts[d.name] = sum(1 for _ in d.rglob("*.png"))
        return max(counts, key=counts.get) if counts else re.sub(r"[^a-z0-9_]", "", self.pack.lower()) or "pack"

    def image_upload(self, body: dict) -> dict:
        """{name, data: base64 PNG} -> saved under the uploads as <namespace>/textures/chapter_icons/<name>.png."""
        import base64
        try:
            raw = base64.b64decode(str(body.get("data") or "").split(",")[-1], validate=True)
        except ValueError:
            raise ValueError("that is not an image") from None
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("only PNG images work as Minecraft textures")
        if len(raw) > 2_000_000:
            raise ValueError("that image is over 2 MB; quest icons are small (16 to 64 pixels)")
        stem = re.sub(r"[^a-z0-9_]+", "_", Path(str(body.get("name") or "icon")).stem.lower()).strip("_") or "icon"
        ns = self._image_namespace()
        folder = self._upload_dir() / ns / "textures" / "chapter_icons"
        folder.mkdir(parents=True, exist_ok=True)
        name, n = stem, 2
        while (folder / f"{name}.png").exists() or (Path(self.ref.repo_assets_dir) / ns / "textures" / "chapter_icons" / f"{name}.png").exists():
            name, n = f"{stem}_{n}", n + 1
        (folder / f"{name}.png").write_bytes(raw)
        return {"ref": f"{ns}:textures/chapter_icons/{name}.png"}

    # ---- the ages map: every chapter placed in an age by its items and what it needs (tierboard.agemap)
    def item_ages(self) -> dict[str, int]:
        """item -> the earliest age it can be made in, given the ages' opener items; unmakeable items are absent."""
        if "_item_ages" not in self.__dict__:
            from analysis.graph import SnapshotGraph
            from analysis.tiers import Milestones, compute_tiers
            snap = next((d / "current.json" for d in (self.ref.capture_dir, self.ref.repo_capture_dir)
                         if (d / "current.json").exists()), None)
            try:
                data = json.loads(snap.read_text(encoding="utf-8")) if snap else None
                if data is not None:              # what a person mapped on the Mapping page counts as a recipe here too
                    data.setdefault("recipes", {}).update({f"packforge:by_hand/{r['result']['id']}": r
                                                           for r in _mapping.source_recipes(self.hand_sources)})
                self._graph = SnapshotGraph(data) if data is not None else None
                tiers = compute_tiers(self._graph, Milestones(self.milestones), given={_mapping.WORLD}) if self._graph else {}
            except (ValueError, KeyError, OSError):
                tiers = {}
            self._item_ages = {i: t[0] for i, t in tiers.items()}
            self._item_gates = {i: t[1] for i, t in tiers.items() if t[1]}
        return self._item_ages

    # ---- mods needed: what a player must have installed to get each item (analysis.tiers.mods_needed)
    def item_mods(self) -> dict[str, frozenset[str]]:
        """item -> the mods on its easiest route; unreachable items are absent. Empty with no capture."""
        if "_item_mods" not in self.__dict__:
            from analysis.tiers import mods_needed
            self.item_ages()                                   # loads the recipe graph
            by_ns: dict[str, str] = {}
            for iid, it in self.items.items():
                by_ns.setdefault(iid.split(":", 1)[0], it.get("mod") or iid.split(":", 1)[0])
            g = getattr(self, "_graph", None)
            counts = Counter(it.get("mod") or iid.split(":", 1)[0] for iid, it in self.items.items())
            self._item_mods = mods_needed(g, lambda ns: by_ns.get(ns, ns), counts.get) if g else {}
        return self._item_mods

    _NAMESPACED = ("entity", "dimension", "structure", "biome", "advancement")

    def mod_label(self, mod_id: str) -> str:
        """A mod's name from its jar, as the Mods page shows it."""
        if "_mod_labels" not in self.__dict__:
            try:
                self._mod_labels = {m["id"]: m["name"] for m in self._mod_graph()[0] if m.get("name")}
            except (OSError, ValueError, KeyError, TypeError):
                self._mod_labels = {}
        return self._mod_labels.get(mod_id) or _mod_display(mod_id)

    def mod_ids(self) -> set[str]:
        """Every mod with items in this pack's capture."""
        return {(it.get("mod") or iid.split(":", 1)[0]) for iid, it in self.items.items()}

    def quest_mods(self, tasks: list, rewards: list) -> dict:
        """The mods a quest needs: for each task item, every mod on its easiest route; for rewards, kills,
        places and advancements, the mod they come from. Minecraft itself is left out.
        {mods: [{id, name, via: [item names]}], unreachable: [item ids]}"""
        need, mods = self.item_mods(), {}
        unreachable: list[str] = []

        def add(mod: str, why: str) -> None:
            if mod != "minecraft":
                via = mods.setdefault(mod, [])
                if why not in via:
                    via.append(why)

        def ident(v):
            return v.get("id") if isinstance(v, dict) else v
        for role, entries in (("task", tasks), ("reward", rewards)):
            for e in entries or []:
                iid = ident(e.get("item"))
                if isinstance(iid, str) and ":" in iid and not iid.startswith("ftbfiltersystem:"):
                    name = self.name_of(iid)
                    if role == "task":
                        if iid in need:
                            for m in need[iid]:
                                add(m, name)
                        elif iid not in unreachable:
                            unreachable.append(iid)
                    else:
                        add((self.items.get(iid) or {}).get("mod") or iid.split(":", 1)[0], name)
                for k in self._NAMESPACED:
                    v = ident(e.get(k))
                    if isinstance(v, str) and ":" in v:
                        add(v.split(":", 1)[0], v)
        return {"mods": sorted(({"id": m, "name": self.mod_label(m), "via": v} for m, v in mods.items()),
                               key=lambda x: x["name"].lower()), "unreachable": unreachable}

    def age_map(self) -> dict:
        if not hasattr(self, "_age_map"):
            self._age_map = self._build_age_map()
        return self._age_map

    @property
    def violations(self) -> dict:
        """Quests that ask for an item before the player has been taught the opener item behind it, from the map."""
        m, out = self.age_map(), []
        names = [a["name"] for a in m["ages"]]
        for c in m["chapters"]:
            for e in c.get("early", []):
                out.append({"chapter": c["filename"], "quest": e["quest"], "item": e["item"],
                            "item_tier": e["item_age"], "item_tier_name": names[e["item_age"]],
                            "chapter_tier": e["reach"], "chapter_tier_name": names[e["reach"]], "milestone": e["gate"],
                            "reason": f"{self.name_of(e['item'])} needs {self.name_of(e['gate'])}, which no chapter "
                                      f"before {c['title']} teaches"})
        unresolved = [{"chapter": c["filename"], "quest": "", "item": u["item"]}
                      for c in m["chapters"] for u in c["unreachable"]]
        return {"violations": out, "unresolved": unresolved, "checked": sum(c["quests"] for c in m["chapters"])}

    def _station_ways(self, items: set[str]) -> dict[str, list[list[list[str]]]]:
        """item -> the ways to make it, each a list of stations (each a list of items, any one will do), for the
        teach-before-you-assign check. A crafting recipe that fits 2x2 needs no station. An item is left out when it
        has no recipe, or a recipe of a type nobody has mapped to a station (it can't be checked)."""
        g = getattr(self, "_graph", None)
        if g is None:
            return {}
        from analysis.layers import CRAFTING_TYPES, Stations, _Resolver, fits_2x2, normalize_type
        try:
            st = Stations.load()
        except (OSError, ValueError):
            return {}
        res = _Resolver(g, set(g.items))
        out: dict[str, list[list[list[str]]]] = {}
        found = g.loot_drops | g.raw_sources
        for it in items:
            if it in found:                                   # picked up, dropped or found: nothing to teach
                continue
            ways = []
            for rid in g.producers.get(it, []):
                r = g.recipes.get(rid) or {}
                t = normalize_type(r.get("type"))
                if t in CRAFTING_TYPES and fits_2x2(r):
                    ways.append([])
                elif t in st.recipe_types:
                    alts = st.recipe_types[t]
                    if not alts:
                        ways.append([])
                    else:                                     # each alternative may need several things at once
                        firsts = [res.members(a if isinstance(a, str) else a[0]) for a in alts]
                        group = sorted({m for f in firsts for m in f}, key=lambda m: (len(m), m))   # plainest first
                        ways.append([group] if group else [])
                else:
                    ways = []                                 # an unmapped way to make it: don't guess
                    break
            if ways:
                out[it] = ways
        return out

    def _build_age_map(self) -> dict:
        b = self.book()
        if b is None:
            return {"ages": [], "paths": [], "chapters": [], "rows": 0, "loops": [], "missing": True}
        chapters, labels = [], {}
        from quests import filters
        self.item_ages()                                   # loads the recipe graph the tags come from
        graph = getattr(self, "_graph", None)
        members = (lambda tag: set(graph.tag_members(tag))) if graph is not None else (lambda tag: set())
        flt = lambda t: filters.read(t.get("filter"), members, self._mod_items)
        ok = set(self.draft()["repeat_ok"])
        for g in b.tree()["groups"]:
            for c in g["chapters"]:
                full = b.chapter(c["id"]) or {"quests": []}
                labels[c["id"]] = [{"id": q["id"], "title": q.get("title") or next(
                    (self.name_of(t["item"]) for t in q["tasks"] if t.get("item") and t["item"] not in FILTER_ITEMS),
                    "Quest " + q["id"][-4:])} for q in full["quests"]]
                chapters.append({"id": c["id"], "filename": c["filename"], "title": c["title"], "icon": c["icon"],
                                 "group": g["title"],
                                 "quests": [{"id": q["id"], "dependencies": q["dependencies"],
                                             "dependency_requirement": q.get("dependency_requirement"),
                                             "min_required_dependencies": q.get("min_required_dependencies"),
                                             # a smart filter stands for a set of items: a named one is asked
                                             # for; every one it accepts counts as shown
                                             "tasks": [i for t in q["tasks"] if t.get("item") for i in
                                                       (flt(t)[0] if t["item"] in FILTER_ITEMS else [t["item"]])],
                                             "accepts": sorted({i for t in q["tasks"] if t.get("item") in FILTER_ITEMS
                                                                for i in flt(t)[1]}),
                                             "rewards": [r["item"] for r in q["rewards"] if r.get("item")],
                                             # a repeat asks for the same: the same items in the same counts (PF-86);
                                             # a quest marked a repeat on purpose matches nothing
                                             "sig": [t["item"] + "#" + _task_count(t) if t.get("item") and t["item"] not in FILTER_ITEMS
                                                     else "~filter:" + str(t.get("filter")) if t.get("item")
                                                     else "~" + t["type"] + ":" + str(next((t[k] for k in (
                                                         "advancement", "entity", "stat", "dimension", "biome",
                                                         "structure", "value") if k in t), ""))
                                                     for t in q["tasks"]] + (["~repeat-ok:" + q["id"]] if q["id"] in ok else [])}
                                            for q in full["quests"]]})
        tiers = self.milestones.get("tiers", [])
        gates = {}
        for i, t in enumerate(tiers):
            for e in list(t.get("shared", [])) + [e for es in t.get("cells", {}).values() for e in es]:
                if isinstance(e, dict) and e.get("kind", "gate") == "gate" and e.get("item"):
                    gates[e["item"]] = i
        lanes = [ln for ln in self.milestones.get("lanes", []) if isinstance(ln, dict) and ln.get("id")]
        ages_of = self.item_ages()
        asked = {it for c in chapters for q in c["quests"] for it in q["tasks"]}
        out = age_map_build(tiers, lanes, chapters, ages_of, gates, getattr(self, "_item_gates", {}),
                            self._station_ways(asked))
        group = {c["id"]: c["group"] for c in chapters}
        for c in out["chapters"]:
            c["group"] = group[c["id"]]
            c["quest_list"] = labels[c["id"]]
            if c["driver"]:
                c["driver_name"] = self.name_of(c["driver"])
            c["unreachable"] = [{"item": i, "name": self.name_of(i)} for i in c["unreachable"]]
            for e in c["early"]:
                e["name"], e["gate_name"] = self.name_of(e["item"]), self.name_of(e["gate"])
            for e in c["untaught"]:
                e["name"], e["station_names"] = self.name_of(e["item"]), [self.name_of(x) for x in e["stations"]]
            for e in c["repeats"]:
                e["names"] = [self.name_of(x) for x in e["items"]]
        return out

    def quest_tree(self) -> dict:
        b = self.book()
        if b is None:
            return {"groups": [], "errors": [], "missing": True}
        tree = b.tree()
        # what each chapter still lacks before it has a place: a chapter group, and an age (from its items or needs)
        placed = {c["id"]: c.get("placed", True) for c in self.age_map().get("chapters", [])}
        made, made_groups = self.draft()["chapters"], self.draft()["groups"]
        for g in tree["groups"]:
            g["new"] = g["id"] in made_groups
            g["empty"] = not g["chapters"]                  # a group with no chapters: an orphan to fix before shipping
            for c in g["chapters"]:
                c["missing"] = ((["quests"] if not c["quest_count"] else []) + (["group"] if not g.get("id") else [])
                                + ([] if placed.get(c["id"], True) else ["age"]))
                c["new"] = c["id"] in made
        return {**tree, "violations": self._violation_index()}

    def _violation_index(self) -> dict:
        out: dict[str, list[dict]] = {}
        for v in self.violations.get("violations", []):
            out.setdefault(f"{v.get('chapter')}:{v.get('quest')}", []).append(v)
        return out

    # ---- the chapters map: which chapters open which, by the quest lines that cross between them
    def chapter_map(self) -> dict:
        """{chapters: [{id, title, group, icon, quests, drafts}], links: [{from, to, lines: [{quest, title, needs, needs_title}]}]}.
        A link from A to B means a quest in B needs a quest in A."""
        b = self.book()
        if b is None:
            return {"chapters": [], "links": []}
        tree = b.tree()
        home, title, nodes = {}, {}, []
        d = self.draft()
        for g in tree["groups"]:
            for c in g["chapters"]:
                ch = self.quest_chapter(c["id"]) or {"quests": []}
                for q in ch["quests"]:
                    home[q["id"]], title[q["id"]] = c["id"], q["title"]
                nodes.append({"id": c["id"], "title": c["title"], "group": g["title"] if g.get("id") else "", "group_id": g["id"],
                              "icon": c.get("icon"), "quests": len(ch["quests"]),
                              "drafts": sum(1 for q in ch["quests"] if q["id"] in d["quests"]), "_q": ch["quests"]})
        links: dict[tuple, list] = {}
        for n in nodes:
            for q in n.pop("_q"):
                for dep in q["dependencies"]:
                    src = home.get(dep)
                    if src and src != n["id"]:
                        links.setdefault((src, n["id"]), []).append(
                            {"quest": q["id"], "title": q["title"], "needs": dep, "needs_title": title.get(dep, dep)})
        return {"chapters": nodes, "links": [{"from": a, "to": z, "lines": v} for (a, z), v in links.items()],
                "groups": [{"id": g["id"], "title": g["title"] if g["id"] else "No group", "chapters": len(g["chapters"])} for g in tree["groups"]]}

    # ---- chapter notes: the builder's own notes on a chapter, kept with the pack's edits
    @property
    def chapter_notes_path(self) -> Path:
        return self.ref.workspace_dir / "edits" / "chapter-notes.json"

    def chapter_notes(self) -> dict[str, str]:
        try:
            return json.loads(self.chapter_notes_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def chapter_note_save(self, chapter_id: str, text: str) -> dict:
        notes = self.chapter_notes()
        if text.strip():
            notes[chapter_id] = text
        else:
            notes.pop(chapter_id, None)
        self.chapter_notes_path.parent.mkdir(parents=True, exist_ok=True)
        self.chapter_notes_path.write_text(json.dumps(notes, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        return {"ok": True}

    def quest_move(self, quest_id: str, chapter: str) -> dict:
        """Put a quest in another chapter, or in none (it becomes a draft); everything else stays as it is."""
        e = self.quest_edit(quest_id, "draft")
        if e is None:
            raise ValueError("no such quest")
        return self.quest_save(quest_id, {"quest": e["quest"], "text": e["text"], "chapter": chapter})

    # ---- quest layout templates
    @property
    def layout_path(self) -> Path:
        return self.ref.workspace_dir / "edits" / "quest-layout.json"

    def _layout_edits(self) -> dict:
        try:
            return json.loads(self.layout_path.read_text(encoding="utf-8")).get("chapters", {})
        except (OSError, ValueError):
            return {}

    def _write_layout_edits(self, chapters: dict):
        self.layout_path.parent.mkdir(parents=True, exist_ok=True)
        self.layout_path.write_text(json.dumps({"version": 1, "chapters": chapters}, indent=1), encoding="utf-8")
        for k in ("_book", "_age_map"):
            self.__dict__.pop(k, None)

    def layout_all(self, w: float = 28.0, h: float = 18.0) -> dict:
        """Every chapter drawn again: in the shape picked for it, else Auto. {"done": how many, "split": [{id, title, count}] too busy for one clean screen}."""
        from concurrent.futures import ProcessPoolExecutor
        chapters = [ch for cid in self.book().chapters if (ch := self._raw_chapter(cid)) and ch["quests"]]
        small = [{"autofocus_id": ch.get("autofocus_id"), "quests": [
            {k: q.get(k) for k in ("id", "x", "y", "size", "dependencies")} for q in ch["quests"]]} for ch in chapters]
        order = sorted(range(len(small)), key=lambda i: -len(small[i]["quests"]))
        picked = {cid: e.get("pattern") for cid, e in self._layout_edits().items()}
        with ProcessPoolExecutor(4) as pool:
            jobs = {i: pool.submit(auto_layout, small[i], w, h, picked.get(chapters[i]["id"])) for i in order}
            got = {i: j.result() for i, j in jobs.items()}
        edits = self._layout_edits()
        for i, r in got.items():
            edits[chapters[i]["id"]] = {k: r[k] for k in ("pattern", "positions", "sigil", "autofocus")}
        self._write_layout_edits(edits)
        return {"done": len(got), "split": [{"id": ch["id"], "title": ch.get("title") or ch["filename"], "count": len(ch["quests"])}
                                            for i, ch in enumerate(chapters) if got[i]["split"]]}

    def _raw_chapter(self, chapter_id: str) -> dict | None:
        b = self.book()
        return b.chapter(chapter_id) if b else None

    def layout_info(self, chapter_id: str, w: float, h: float) -> dict | None:
        ch = self._raw_chapter(chapter_id)
        if ch is None:
            return None
        g = graph_of(ch)
        sug, why = suggest_pattern(g) if g.quests else (None, "empty chapter")
        applied = self._layout_edits().get(chapter_id)
        if applied and "autofocus" in applied:
            g.autofocus = applied["autofocus"]
        cur_pos = dict(applied["positions"]) if applied else {q.id: (q.x, q.y) for q in g.quests}
        cur_pos = {i: tuple(cur_pos.get(i, (q.x, q.y))) for i, q in ((q.id, q) for q in g.quests)}
        return {"count": len(g.quests), "screen": [w, h], "suggested": sug, "why": why,
                "applied": applied["pattern"] if applied else None,
                "autofocus": applied.get("autofocus") if applied else ch.get("autofocus_id"),
                "current": _layout_score(g, cur_pos, "ltr", w, h, own_focus=True) if g.quests else None,
                "sigil_pinned": bool(applied and applied.get("sigil")),
                "patterns": [{"pattern": k, "label": v[0], "blurb": v[1]} for k, v in PATTERN_INFO.items()
                             if k in offered(g) or (applied and k == applied["pattern"])]}

    def layout_template(self, chapter_id: str, pattern: str, w: float, h: float) -> dict | None:
        if pattern not in PATTERN_INFO:
            return None
        ch = self._raw_chapter(chapter_id)
        if ch is None:
            return None
        g = graph_of(ch)
        key = (chapter_id, pattern, tuple((q.id, tuple(q.deps), q.size) for q in g.quests))
        pos = self._layout_cache.get(key)
        if pos is None:
            pos = _layout_fn(g, pattern) if g.quests else {}
            if pos and pattern != "flow" and pattern not in _LAYOUT_SHAPES:
                pos = _compact_layout(g, pos, pattern)
            self._layout_cache[key] = pos
        label, blurb = PATTERN_INFO[pattern]
        return {"pattern": pattern, "label": label, "blurb": blurb,
                "score": _layout_score(g, pos, pattern, w, h) if g.quests else None,
                "positions": {i: [p[0], p[1]] for i, p in pos.items()}}

    def layout_apply(self, chapter_id: str, pattern: str, w: float = 28.0, h: float = 18.0) -> str | None:
        t = self.layout_template(chapter_id, pattern, w, h)
        if t is None:
            return "unknown chapter or template"
        edits = self._layout_edits()
        ch = self._raw_chapter(chapter_id)
        g = graph_of(ch)
        pos = {i: tuple(p) for i, p in t["positions"].items()}
        g.autofocus = (t["score"] or {}).get("focus")
        sx, sy = sigil_centre(g, pos)
        edits[chapter_id] = {"pattern": pattern, "positions": t["positions"], "sigil": [sx, sy], "autofocus": g.autofocus}
        self._write_layout_edits(edits)
        return None

    def layout_reset(self, chapter_id: str) -> None:
        edits = self._layout_edits()
        if edits.pop(chapter_id, None) is not None:
            self._write_layout_edits(edits)

    def quest_chapter(self, chapter_id: str) -> dict | None:
        b = self.book()
        ch = b.chapter(chapter_id) if b else None
        if ch is None:
            return None
        applied = self._layout_edits().get(chapter_id)
        if applied:
            pos = applied["positions"]
            for q in ch["quests"]:
                if q["id"] in pos:
                    q["x"], q["y"] = pos[q["id"]]
            ch["layout"] = applied["pattern"]
            if "autofocus" in applied:
                ch["autofocus_id"] = applied["autofocus"]
            if applied.get("sigil"):     # the badge follows the screen frame, so it keeps its place in the corner
                for im in ch["images"]:
                    if "sigil" in (im.get("image") or ""):
                        im["x"], im["y"] = applied["sigil"]
        viol = self._violation_index()
        for q in ch["quests"]:
            for t in (*q["tasks"], *q["rewards"]):
                if t.get("item"):
                    t["item_name"] = self.name_of(t["item"])
            if not q["icon"]:
                src = next((t for t in (*q["tasks"], *q["rewards"]) if t.get("item")), None)
                if src:
                    q["icon"] = {"item": src["item"]}
            if not q["title"]:
                first = next((t for t in q["tasks"] if t.get("item_name")), None)
                q["title"] = first["item_name"] if first else (
                    self.name_of(q["icon"]["item"]) if q["icon"] and q["icon"].get("item") else "Quest")
                q["auto_title"] = True
            q["violations"] = viol.get(f"{ch['filename']}:{q['id']}", [])
        return ch

    # ---- quest map (chapters and the links between them) and the list of every quest
    def quest_page(self, quest_id: str) -> dict | None:
        """One quest with everything about it (PF-71): its tasks and rewards, the quests it needs and that need it,
        what it relies on and who shows each thing first, and its problems. The checks come from the ages map."""
        m = self.age_map()
        qv = (m.get("quests") or {}).get(quest_id)
        if qv is None:
            return None
        ch = self.quest_chapter(qv["chapter"])
        q = next((x for x in (ch or {}).get("quests", []) if x["id"] == quest_id), None)
        if ch is None or q is None:
            return None
        chap = {c["id"]: c for c in m["chapters"]}
        title_of = {}
        for cid in {qv["chapter"], *(m["quests"][x]["chapter"] for x in qv["needs"] + qv["needed_by"])}:
            for x in (self.quest_chapter(cid) or {}).get("quests", []):
                title_of[x["id"]] = x["title"]

        def ref(qid: str) -> dict:
            cid = m["quests"][qid]["chapter"]
            return {"id": qid, "title": title_of.get(qid, qid), "chapter": cid, "chapter_title": chap[cid]["title"],
                    "same": cid == qv["chapter"]}

        problems = []
        for pr in qv["problems"]:
            pr = dict(pr)
            for k in ("item", "needs"):
                if pr.get(k):
                    pr[k + "_name"] = self.name_of(pr[k])
            if pr["kind"] == "repeat":
                pr["quest_title"] = self._quest_title(pr["quest"])
                pr["chapter_title"] = chap[pr["chapter"]]["title"]
            if pr.get("teachers"):
                pr["teachers"] = [{"id": t, "title": chap[t]["title"]} for t in pr["teachers"]]
            problems.append(pr)
        relies = []
        for r in qv["relies"]:
            r = {**r, "name": self.name_of(r["item"]),
                 "age_name": m["ages"][r["age"]]["name"] if r["age"] is not None and r["age"] < len(m["ages"]) else None,
                 "stations": [{**st, "name": self.name_of(st["item"]),
                               "shown_by": st["shown_by"] and ref(st["shown_by"]) if st["shown_by"] != quest_id else {"self": True}}
                              for st in r["stations"]]}
            if r["gate"]:
                g = r["gate"]
                r["gate"] = {**g, "name": self.name_of(g["item"]),
                             "shown_by": (ref(g["shown_by"]) if g["shown_by"] != quest_id else {"self": True}) if g["shown_by"] else None}
            relies.append(r)
        c = chap[qv["chapter"]]
        ages = m["ages"]
        return {**q, "chapter": {"id": c["id"], "title": c["title"], "filename": c["filename"], "path": c["path"],
                                 "path_name": next((p["name"] for p in m["paths"] if p["id"] == c["path"]), c["path"]),
                                 "age": c["age"], "age_name": ages[c["age"]]["name"] if c["age"] < len(ages) else ""},
                "age": qv["age"], "age_name": ages[qv["age"]]["name"] if qv["age"] < len(ages) else "",
                "needs": [ref(x) for x in qv["needs"]], "needed_by": [ref(x) for x in qv["needed_by"]],
                "before": qv["before"], "relies": relies, "problems": problems}

    def chapter_page(self, chapter_id: str, packs: dict | None = None) -> dict | None:
        """One quest chapter with everything about it (PF-72): its art, icon and label, where it sits among the
        chapters, its quests in an order that works with each one's problems, and the chapter's own checks."""
        from quests.order import quest_order
        ch = self.quest_chapter(chapter_id)
        m = self.age_map()
        chap = {c["id"]: c for c in m.get("chapters", [])}
        c = chap.get(chapter_id)
        if ch is None or c is None:
            return None
        b = self.book()
        group = next((g["title"] for g in b.tree()["groups"] if any(x["id"] == chapter_id for x in g["chapters"])), "")
        brief = lambda i: {"id": i, "title": chap[i]["title"], "age": chap[i]["age"], "path": chap[i]["path"]}
        byq = {q["id"]: q for q in ch["quests"]}
        qv = m.get("quests") or {}
        quests = []
        for o in quest_order(ch["quests"]):
            q = byq[o["id"]]
            probs = (qv.get(q["id"]) or {}).get("problems", [])
            kinds: dict[str, int] = {}
            for p in probs:
                kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
            quests.append({**o, "title": q["title"], "auto_title": q.get("auto_title", False), "icon": q["icon"],
                           "optional": q["optional"], "problems": kinds,
                           "tasks": len(q["tasks"]), "deps": len(q["dependencies"]),
                           "after": [byq[d]["title"] for d in q["dependencies"] if d in byq and d != q["id"]]})
        ages = m["ages"]
        names = lambda ids: [{"id": i, "title": chap[i]["title"]} for i in ids if i in chap]
        # every mod its quests need, with how many quests need each; then which captured packs could hold it
        need: dict[str, dict] = {}
        items: set[str] = set()
        for q in ch["quests"]:
            qm = self.quest_mods(q["tasks"], q["rewards"])
            for x in qm["mods"]:
                e = need.setdefault(x["id"], {"id": x["id"], "name": x["name"], "quests": 0, "via": []})
                e["quests"] += 1
                e["via"] += [v for v in x["via"] if v not in e["via"]]
            items |= {t["item"] for t in q["tasks"] if isinstance(t.get("item"), str) and ":" in t["item"]
                      and not t["item"].startswith("ftbfiltersystem:")}
        fits = []
        for name, other in sorted((packs or {}).items()):
            if other is None or not other.items:
                fits.append({"pack": name, "captured": False})
                continue
            have = other.mod_ids()
            reach = other.item_mods()
            fits.append({"pack": name, "captured": True, "here": other is self,
                         "missing_mods": [{"id": x, "name": need[x]["name"]} for x in sorted(need) if x not in have],
                         "missing_items": [{"id": i, "name": self.name_of(i)} for i in sorted(items) if i not in other.items],
                         "untraced": [{"id": i, "name": self.name_of(i)} for i in sorted(items) if i in other.items and i not in reach]})
        return {
            "id": ch["id"], "filename": ch["filename"], "title": ch["title"], "group": group, "icon": ch["icon"],
            "images": ch["images"], "progression_mode": ch.get("progression_mode"),
            "age": c["age"], "age_name": ages[c["age"]]["name"] if c["age"] < len(ages) else "",
            "path": c["path"], "path_name": next((p["name"] for p in m["paths"] if p["id"] == c["path"]), c["path"]),
            "opener": c["opener"], "why": c["why"], "driver": c["driver"], "driver_name": c.get("driver_name"),
            "rule": c["rule"],
            "needs": [brief(i) for i in c["needs"] if i in chap],
            "needed_by": [brief(o["id"]) for o in m["chapters"] if chapter_id in o["needs"]],
            "quests": quests,
            "mods": sorted(need.values(), key=lambda x: (-x["quests"], x["name"].lower())), "fits": fits,
            "notes": self.chapter_notes().get(chapter_id, ""), "new": chapter_id in self.draft()["chapters"],
            "settings": self.chapter_settings(chapter_id),
            "drafts": sum(1 for q in ch["quests"] if q["id"] in self.draft()["quests"]),
            "checks": {"dupes": names(c["dupes"]), "loops": names(c["loops"]), "suggest": names(c["suggest"]),
                       "repeats": len(c["repeats"]), "untaught": c["untaught"], "early": c["early"],
                       "unreachable": c["unreachable"]},
        }

    # ---- quest builder (PF-74): one quest, as live or as the draft has it, and edits to it --------------------
    _TEXT_INLINE = {"title": "title", "subtitle": "subtitle", "description": "description"}

    def _chapters_brief(self, b) -> list[dict]:
        out = [{"id": c["id"], "title": c["title"], "group": g["title"]} for g in b.tree()["groups"] for c in g["chapters"]]
        return sorted(out, key=lambda c: c["title"].lower())

    _CHOICE_FIELD = {"entity": "entity", "advancement": "advancement", "biome": "biome", "structure": "structure",
                     "dimension": "dimension", "stage": "stage", "observe": "to_observe"}

    def quest_choices(self, kind: str) -> dict:
        """What a quest task field can name, for the builder's suggestions: mobs, advancements, biomes, structures,
        dimensions or game stages. From the capture where it has them, plus every value the quest book already uses
        (so a pack with no capture still gets the ones its quests name). [{id, name, mod, used}] A to Z."""
        from quests import draft as _draft
        field = self._CHOICE_FIELD.get(kind)
        if not field:
            return {"kind": kind, "choices": []}
        pretty = lambda i: _display_name(i)[1]
        out: dict[str, dict] = {}

        def add(i, name=None):
            if isinstance(i, str) and i and i not in out:
                out[i] = {"id": i, "name": name or pretty(i), "mod": i.split(":")[0] if ":" in i else "", "used": 0}
        if kind == "entity":
            eggs = {i[: -len("_spawn_egg")]: self.name_of(i).replace(" Spawn Egg", "") for i in self.items if i.endswith("_spawn_egg")}
            for e in self._cap_json("entities.json").get("entities", []):
                if e.get("category") not in ("misc", None):
                    add(e["id"], eggs.get(e["id"]))
            for i, n in eggs.items():
                add(i, n)
        elif kind == "advancement":
            for i in self._cap_json("advancements.json").get("advancements", {}):
                if "recipes/" not in i:
                    add(i)
        elif kind == "biome":
            for b in self._cap_json("biomes.json").get("biomes", []):
                add(b["id"])
        elif kind in ("structure", "dimension"):
            if kind == "dimension":
                for i in ("minecraft:overworld", "minecraft:the_nether", "minecraft:the_end"):
                    add(i)
            for x in self._cap_json("worldgen.json").get(kind + "s", []):
                add(x["id"])
        elif kind == "observe":
            for i in self.items:
                add(i, self.name_of(i))
        for q in self._quest_files()["typed"].values():
            for t in _draft.to_plain(q).get("tasks", []):
                v = t.get(field)
                if isinstance(v, str) and v:
                    add(v)
                    out[v]["used"] += 1
        return {"kind": kind, "choices": sorted(out.values(), key=lambda c: (c["name"].lower(), c["id"]))}

    def quest_edit(self, quest_id: str, view: str = "draft") -> dict | None:
        """{id, chapter, state, quest (the raw quest as plain JSON, text keys apart), text, names, chapters}."""
        from quests import draft as _draft, snbt as _snbt
        d, f = self.draft(), self._quest_files()
        live_q = f["typed"].get(quest_id)
        entry = d["quests"].get(quest_id)
        if view == "live" or entry is None:
            if live_q is None:
                return None
            raw, cid = _draft.to_plain(live_q), f["ids"][f["home"][quest_id]]
            lang = Book(self._quests_root()).lang if f["lang"] is not None else {}
            text = {k: lang.get(f"quest.{quest_id}.{lk}", raw.get(k)) for k, lk in _draft._LANG_KEYS.items()}
        else:
            raw, cid = _draft.to_plain(_snbt.loads(entry["snbt"], typed=True)), entry["chapter"]
            text = {k: entry.get("text", {}).get(k, raw.get(k)) for k in _draft._LANG_KEYS}
        for k in self._TEXT_INLINE:
            raw.pop(k, None)
        if isinstance(text.get("description"), str):
            text["description"] = [text["description"]]
        state = ("removed" if quest_id in d["removed"] else "new" if live_q is None
                 else "changed" if entry is not None else "live")
        b = self.book() or self.live_book()
        chap = {c["id"]: c for c in self._chapters_brief(b)}
        names = {}
        def walk(v):
            if isinstance(v, dict):
                for k, x in v.items():
                    if k == "id" and isinstance(x, str) and ":" in x:
                        names[x] = self.name_of(x)
                    walk(x)
            elif isinstance(v, list):
                for x in v:
                    walk(x)
        walk(raw)
        deps = {}
        for c in (b.chapters.values() if b else []):
            for q in c.get("quests", []):
                deps[q["id"]] = {"title": self._title_in(b, q), "chapter": c["id"]}
        for qid, e in d["quests"].items():
            if e["chapter"] == "" and qid not in deps:
                deps[qid] = {"title": e.get("text", {}).get("title") or "Quest " + qid[-4:], "chapter": ""}
        opens = [{"id": q, "title": v["title"], "chapter": chap.get(v["chapter"], {}).get("title", "")}
                 for q, v in deps.items() for c in [b.chapters.get(v["chapter"]) if b else None] if c
                 for x in c.get("quests", []) if x["id"] == q and quest_id in (x.get("dependencies") or [])]
        return {"id": quest_id, "view": "live" if view == "live" or entry is None else "draft", "state": state,
                "chapter": cid, "chapter_title": chap.get(cid, {}).get("title", "") if cid else "",
                "quest": raw, "text": text, "names": names, "chapters": list(chap.values()),
                "needs": [{"id": x, "title": deps.get(x, {}).get("title", x),
                           "chapter": chap.get(deps.get(x, {}).get("chapter"), {}).get("title", "")}
                          for x in raw.get("dependencies", [])],
                "opens": opens, "repeat_ok": quest_id in d["repeat_ok"],
                "quests": sorted(({"id": q, "title": v["title"], "chapter": chap.get(v["chapter"], {}).get("title", "")}
                                  for q, v in deps.items() if q != quest_id), key=lambda x: x["title"].lower()),
                "has_lang": f["lang"] is not None,
                "mods": self.quest_mods(raw.get("tasks", []), raw.get("rewards", [])),
                "problems": self._quest_problems(quest_id, raw, cid, set(deps)) if view != "live" or entry is None else [],
                "filters": {t["id"]: self.filter_info(((t.get("item") or {}).get("components") or {}).get("ftbfiltersystem:filter"))
                            for t in raw.get("tasks", []) if isinstance(t.get("item"), dict)
                            and t["item"].get("id") in FILTER_ITEMS}}

    def _title_in(self, b, q: dict) -> str:
        t = b._text(f"quest.{q['id']}.title", q.get("title"))
        if t:
            return str(t)
        it = next((x.get("item") for x in q.get("tasks", []) if isinstance(x.get("item"), dict)), None)
        return self.name_of(it["id"]) if it and it.get("id") and it["id"] not in FILTER_ITEMS else "Quest " + q["id"][-4:]

    def _quest_problems(self, quest_id: str, raw: dict, chapter: str, known: set[str]) -> list[dict]:
        """The quest's own problems (quests/checks.py), then what the whole-pack checks find (the ages map, which
        reads the draft)."""
        from quests import checks
        items = set(self.items)
        own = checks.check({**raw, "id": quest_id}, in_pack=items.__contains__,
                           filter_readable=lambda e: self.filter_info(e)["readable"], known=known, chapter=chapter)
        for pr in own:
            if pr.get("item"):
                pr["item_name"] = self.name_of(pr["item"])
        pack = (self.quest_page(quest_id) or {}).get("problems", []) if chapter else []
        return own + [pr for pr in pack if pr["kind"] != "untraced" or not any(o["kind"] == "not_in_pack" and o.get("item") == pr["item"] for o in own)]

    def _mod_items(self, mod: str) -> set[str]:
        return {i for i in self.items if i.startswith(mod + ":")}

    def filter_info(self, expr: str | None = None, tree: dict | None = None) -> dict:
        """A smart filter for the page: its tree, the expression FTB stores, it in words, and what it accepts."""
        from quests import filters
        n = tree if tree is not None else filters.parse(expr)
        self.item_ages()                                   # loads the recipe graph the tags come from
        graph = getattr(self, "_graph", None)
        members = (lambda t: set(graph.tag_members(t))) if graph is not None else (lambda t: set(self.tags.get("item", {}).get(t, [])))
        got = filters.accepts(n, members, self._mod_items)
        names = sorted(got, key=lambda i: self.name_of(i).lower()) if got else []
        return {"tree": n, "text": filters.text(n), "say": filters.say(n, self.name_of),
                "readable": got is not None, "count": len(got) if got is not None else None,
                "some": [{"id": i, "name": self.name_of(i)} for i in names[:12]]}

    def quest_save(self, quest_id: str, body: dict) -> dict:
        """Save a quest into the draft: body {quest (plain), text {title, subtitle, description}, chapter}."""
        from quests import draft as _draft
        d, f = self.draft(), self._quest_files()
        q = dict(body.get("quest") or {})
        q["id"] = quest_id
        for k in self._TEXT_INLINE:
            q.pop(k, None)
        text = {k: body.get("text", {}).get(k) for k in _draft._LANG_KEYS}
        if not f["lang"]:                      # no lang file: FTB keeps the text in the quest itself
            for k, v in text.items():
                if v:
                    q[k] = v
            text = {}
        chapter = body.get("chapter", d["quests"].get(quest_id, {}).get("chapter",
                                                                         f["ids"].get(f["home"].get(quest_id, ""), "")))
        if chapter and chapter not in self.chapter_ids():
            raise ValueError("no such chapter")
        if chapter and quest_id not in f["typed"] and "x" not in q:          # new in a chapter: put it below the rest
            ys = [float(x.get("y", 0)) for x in (self.live_book().chapters.get(chapter, {}).get("quests", []))]
            q["x"], q["y"] = 0.0, (max(ys) + 2.0 if ys else 0.0)
        d["quests"][quest_id] = {"chapter": chapter or "", "snbt": _draft.quest_snbt(q, f["typed"].get(quest_id)), "text": text}
        if quest_id in d["removed"]:
            d["removed"].remove(quest_id)
        self._draft_saved(d)
        return self.quest_edit(quest_id)

    def quest_new(self, body: dict) -> dict:
        from quests import draft as _draft
        f, d = self._quest_files(), self.draft()
        taken = _draft.taken_ids(list(f["texts"].values()) + [e["snbt"] for e in d["quests"].values()])
        qid = _draft.new_id(taken)
        tasks, rewards = [], []
        item = body.get("item")
        if isinstance(item, str) and item:                 # made from an item's page: it starts by asking for it or giving it
            taken.add(qid)
            entry = {"id": _draft.new_id(taken), "type": "item", "item": {"count": 1, "id": item}}
            (rewards if body.get("role") == "reward" else tasks).append(entry)
        return self.quest_save(qid, {"quest": {"tasks": tasks, "rewards": rewards, "dependencies": [], "shape": ""},
                                     "text": {"title": body.get("title") or "New quest"}, "chapter": body.get("chapter", "")})

    def quest_new_ids(self, n: int) -> list[str]:
        """Fresh ids for tasks and rewards made on the page."""
        from quests import draft as _draft
        f, d = self._quest_files(), self.draft()
        taken = _draft.taken_ids(list(f["texts"].values()) + [e["snbt"] for e in d["quests"].values()])
        return [_draft.new_id(taken) for _ in range(max(1, min(n, 50)))]

    def quest_repeat_ok(self, quest_id: str, on: bool) -> dict:
        """Mark a quest a repeat on purpose (PF-86): the repeat check passes it over. Kept in the draft only;
        export never writes it."""
        d = self.draft()
        if self.quest_edit(quest_id) is None:
            raise ValueError("no such quest")
        if on and quest_id not in d["repeat_ok"]:
            d["repeat_ok"].append(quest_id)
        elif not on and quest_id in d["repeat_ok"]:
            d["repeat_ok"].remove(quest_id)
        self._draft_saved(d)
        return {"ok": True, "repeat_ok": on}

    def quest_revert(self, quest_id: str) -> dict | None:
        d = self.draft()
        d["quests"].pop(quest_id, None)
        if quest_id in d["removed"]:
            d["removed"].remove(quest_id)
        self._draft_saved(d)
        return self.quest_edit(quest_id)

    def _needed_by(self, quest_id: str) -> list[str]:
        """Quests, placed or not, whose dependencies name this one (draft laid over the files)."""
        b, d = self.book(), self.draft()
        out = [q["id"] for c in (b.chapters.values() if b else []) for q in c.get("quests", [])
               if quest_id in (q.get("dependencies") or [])]
        for qid, e in d["quests"].items():
            if e["chapter"] == "" and qid not in out and quest_id in (self.quest_edit(qid) or {}).get("quest", {}).get("dependencies", []):
                out.append(qid)
        return [q for q in out if q != quest_id and q not in d["removed"]]

    def quest_remove(self, quest_id: str, keep: str = "") -> dict:
        """Take a quest out (PF-85). Quests that needed it are not left needing a quest that is gone:
        they need `keep` (when given) and what the removed quest needed, so the chain into them holds."""
        before = self.quest_edit(quest_id)
        if keep and (keep == quest_id or self.quest_edit(keep) is None):
            raise ValueError("no such quest to keep")
        its = (before or {}).get("quest", {}).get("dependencies", []) if before else []
        instead = list(dict.fromkeys(([keep] if keep else []) + [x for x in its if x != quest_id]))
        repointed = []
        for u in self._needed_by(quest_id):
            e = self.quest_edit(u)
            if e is None:
                continue
            q = e["quest"]
            new = list(dict.fromkeys(x for y in q.get("dependencies", []) for x in (instead if y == quest_id else [y]) if x != u))
            if new:
                q["dependencies"] = new
            else:
                q.pop("dependencies", None)
            self.quest_save(u, {"quest": q, "text": e["text"]})
            repointed.append(u)
        self._quest_cut(quest_id)
        return {"ok": True, "repointed": repointed, "instead": instead}

    def _quest_cut(self, quest_id: str) -> None:
        d = self.draft()
        if quest_id in self._quest_files()["typed"]:
            if quest_id not in d["removed"]:
                d["removed"].append(quest_id)
            d["quests"].pop(quest_id, None)
        else:
            d["quests"].pop(quest_id, None)          # draft only: just forget it
        self._draft_saved(d)

    def _quest_title(self, quest_id: str) -> str:
        m = self.age_map()
        cid = (m.get("quests") or {}).get(quest_id, {}).get("chapter")
        q = next((x for x in (self.quest_chapter(cid) or {}).get("quests", []) if x["id"] == quest_id), None) if cid else None
        return q["title"] if q else quest_id

    def quest_list(self) -> dict:
        b = self.book()
        if b is None:
            return {"quests": [], "chapters": [], "errors": []}
        tree = b.tree()
        rows, chapters = [], []
        known = set()
        from quests import draft as _draft, snbt as _snbt
        d, live_ids = self.draft(), self._quest_files()["typed"]
        def _mark(qid: str) -> dict:
            """where a quest stands against the game: new or changed in the tool, and what it still lacks"""
            e = d["quests"].get(qid)
            if e is None:
                return {}
            try:
                plain = _draft.to_plain(_snbt.loads(e["snbt"], typed=True))
            except _snbt.SnbtError:
                plain = {}
            return {"state": "changed" if qid in live_ids else "new", "missing": self.quest_missing(e, plain)}
        for g in tree["groups"]:
            for c in g["chapters"]:
                chapters.append({"id": c["id"], "title": c["title"], "group": g["title"]})
                ch = self.quest_chapter(c["id"])
                if ch is None:
                    continue
                for q in ch["quests"]:
                    known.add(q["id"])
                    rows.append({"id": q["id"], "title": q["title"], "auto_title": q.get("auto_title", False),
                                 "chapter": c["id"], "chapter_title": c["title"], "group": g["title"],
                                 "optional": q["optional"], "icon": q["icon"], "shape": q["shape"],
                                 "tasks": [t.get("type") for t in q["tasks"]], "rewards": [t.get("type") for t in q["rewards"]],
                                 "item": next((t["item"] for t in q["tasks"] if t.get("item")), None),
                                 "deps": len(q["dependencies"]), "problems": len(q["violations"]),
                                 "find": _quest_find_text(q["tasks"] + q["rewards"], self.name_of), **_mark(q["id"]),
                                 "mods": [x["name"] for x in self.quest_mods(q["tasks"], q["rewards"])["mods"]]})
        # quests built in the draft with no chapter yet: kept for later, listed so they can be given one
        unplaced = []
        for qid, e in d["quests"].items():
            if e.get("chapter") or qid in known or qid in d["removed"]:
                continue
            try:
                q = _draft.to_plain(_snbt.loads(e["snbt"], typed=True))
            except _snbt.SnbtError:
                continue
            ic = q.get("icon")
            item = next((t["item"]["id"] for t in q.get("tasks", []) if isinstance(t.get("item"), dict) and t["item"].get("id")), None)
            unplaced.append({"id": qid, "title": (e.get("text") or {}).get("title") or "Untitled quest", "auto_title": False,
                             "chapter": "", "chapter_title": "", "group": "No chapter yet", "optional": bool(q.get("optional")),
                             "icon": {"item": (ic.get("id") if isinstance(ic, dict) else ic) or item} if (ic or item) else None, "shape": q.get("shape", ""),
                             "tasks": [t.get("type") for t in q.get("tasks", [])], "rewards": [t.get("type") for t in q.get("rewards", [])],
                             "item": item, "deps": len(q.get("dependencies", [])), "problems": 0, "draft": True,
                             "find": _quest_find_text(q.get("tasks", []) + q.get("rewards", []), self.name_of), **_mark(qid),
                             "mods": [x["name"] for x in self.quest_mods(q.get("tasks", []), q.get("rewards", []))["mods"]]})
        return {"quests": rows, "chapters": chapters, "unplaced": unplaced, "errors": tree["errors"]}

    def _rebuild(self):
        self._build_indexes()
        self._compute_layers()

    def save_recipe(self, recipe_id: str, recipe: dict) -> str | None:
        if recipe_id not in self.recipes:
            return f"unknown recipe {recipe_id}"
        if (err := validate_recipe(recipe)):
            return err
        op = "add" if self.edit_store.op(recipe_id) == "add" or recipe_id not in self.original_recipes else "replace"
        self.edit_store.set(recipe_id, op, recipe)
        self.edit_store.save()
        self.recipes[recipe_id] = recipe
        self._rebuild()
        return None

    def add_recipe(self, recipe: dict) -> tuple[str | None, str | None]:
        """-> (new recipe id, error)"""
        if (err := validate_recipe(recipe)):
            return None, err
        rid = new_recipe_id(recipe["result"]["id"], set(self.recipes) | set(self.original_recipes))
        self.edit_store.set(rid, "add", recipe)
        self.edit_store.save()
        self.recipes[rid] = recipe
        self._rebuild()
        return rid, None

    # ------------------------------------------------------------------
    # Item-tag edits (edits/tags.py): applied to self.tags["item"], so every index and the layers see them
    # ------------------------------------------------------------------

    def _tag_edit(self, tag, items, op: str) -> tuple[dict | None, str | None]:
        """op: add | remove | revert. -> (reply, error)"""
        if (err := validate_tag_id(tag)):
            return None, err
        pack = self.original_item_tags.get(tag, [])
        if op == "revert":
            if not self.tag_edit_store.revert(tag):
                return None, f"{tag} has no edit to revert"
            n = 0
        else:
            if not isinstance(items, list) or not items or not all(isinstance(i, str) for i in items):
                return None, "items must be a list of item ids"
            unknown = sorted({i for i in items if i not in self.items})
            if unknown:
                return None, f"not items in this pack: {', '.join(unknown[:10])}" + (
                    f" and {len(unknown) - 10} more" if len(unknown) > 10 else "")
            if op == "remove" and tag not in self.tags.get("item", {}):
                return None, f"unknown tag {tag}"
            n = (self.tag_edit_store.add if op == "add" else self.tag_edit_store.remove)(tag, items, pack)
        if n or op == "revert":
            self.tag_edit_store.save()
            self.tags["item"] = self.tag_edit_store.apply(self.original_item_tags)
            self.__dict__.pop("_ftags", None)
            self.__dict__.pop("_reports", None)
            self._rebuild()
        reply = {"ok": True, "tag": tag, "count": len(self.tags["item"].get(tag, [])),
                 "new": tag not in self.original_item_tags, "edited": self.tag_edit_store.edited(tag)}
        if op != "revert":
            reply["added" if op == "add" else "removed"] = n
        return reply, None

    def tag_add(self, tag, items) -> tuple[dict | None, str | None]:
        return self._tag_edit(tag, items, "add")

    def tag_remove(self, tag, items) -> tuple[dict | None, str | None]:
        return self._tag_edit(tag, items, "remove")

    def tag_revert(self, tag) -> tuple[dict | None, str | None]:
        return self._tag_edit(tag, None, "revert")

    def tag_list(self, sample: int = 0) -> list[dict]:
        """Every item tag, biggest first, marked when edited and when the pack's own data does not have it.
        sample: also give the first few member items, for a picture that cycles through them."""
        edited = self.tag_edit_store.tags
        out = []
        for t, m in self.tags.get("item", {}).items():
            row = {"id": t, "count": len(m), "edited": t in edited, "new": t not in self.original_item_tags}
            if sample:
                row["sample"] = [i for i in m if isinstance(i, str) and i in self.items][:sample]
            out.append(row)
        return sorted(out, key=lambda x: (-x["count"], x["id"]))

    def tag_mods(self) -> dict[str, str]:
        """Tag namespaces that are a mod in the pack, with the mod's name (for linking a tag group to its mod page)."""
        mods = {it.get("mod", i.split(":")[0]) for i, it in self.items.items()}
        return {ns: _mod_display(ns) for ns in {t.split(":")[0] for t in self.tags.get("item", {})} if ns in mods}

    def mod_tags(self, mod: str, sample: int = 8) -> dict:
        """A mod's tags: the ones it names (mod:...) and the ones its items are in, A to Z.
        A tag's namespace names it; its items can come from any mod."""
        mine = {i for i, it in self.items.items() if it.get("mod", i.split(":")[0]) == mod}
        edited = self.tag_edit_store.tags
        named, member_of = [], []
        for t, m in self.tags.get("item", {}).items():
            ids = [i for i in m if isinstance(i, str)]
            row = {"id": t, "count": len(ids), "edited": t in edited, "new": t not in self.original_item_tags,
                   "sample": [i for i in ids if i in self.items][:sample]}
            if t.split(":")[0] == mod:
                named.append(row)
            else:
                n = sum(1 for i in ids if i in mine)
                if n:
                    row["sample"] = ([i for i in ids if i in mine] + row["sample"])[:sample]
                    member_of.append({**row, "mine": n})
        return {"mod": mod, "named": sorted(named, key=lambda x: x["id"]), "member_of": sorted(member_of, key=lambda x: x["id"])}

    def layer_impact(self, before: dict[str, int], limit: int = 300) -> dict:
        """What a recipe change did to the whole pack, from the layer pass before and after it:
        items that moved (earlier or later), items no longer reachable, and items newly reachable."""
        after = self.item_to_layer
        moved = sorted(({"item": i, "from": b, "to": after[i]} for i, b in before.items() if i in after and after[i] != b),
                       key=lambda m: (-(m["to"] - m["from"]), m["item"]))
        lost = sorted(i for i in before if i not in after)
        found = sorted(i for i in after if i not in before)
        name = self.name_of
        return {"moved_count": len(moved), "later": sum(m["to"] > m["from"] for m in moved),
                "earlier": sum(m["to"] < m["from"] for m in moved),
                "moved": [{**m, "name": name(m["item"])} for m in moved[:limit]],
                "lost_count": len(lost), "lost": [{"item": i, "name": name(i), "from": before[i]} for i in lost[:limit]],
                "found_count": len(found), "found": [{"item": i, "name": name(i), "to": after[i]} for i in found[:limit]]}

    def check_recipe(self, recipe: dict, recipe_id: str | None) -> dict:
        """Loops and unobtainable inputs in a recipe the builder is about to save (edits/check.py). Advice only."""
        if (err := validate_recipe(recipe)):
            return {"problems": [], "error": err}
        if "_check_given" not in self.__dict__:     # raw, hand-set, or dropped by something other than itself
            loot = self._loot_index() if hasattr(self, "ref") else {}
            self._check_given = getattr(self, "given_items", set()) | {
                i for i, drops in loot.items() if any(d.get("source") != i for d in drops)}
        pack = _check.Pack(self.recipes, self.recipes_by_result, self.item_to_layer, self.tag_to_items,
                           self._check_given, self.name_of)
        return {"problems": _check.check(recipe, recipe_id, pack), "same_as": _check.same_as(recipe, pack, recipe_id),
                "layer": self.recipe_layer(recipe, recipe_id)}

    def _recipe_reach(self, recipe: dict, without: str | None = None) -> tuple[int | None, list[dict]]:
        """The layer this recipe's output first appears at, given today's layers, and the slots that decide it:
        one more than its latest slot, where a slot counts at its earliest item (the same rule as compute_depths)."""
        tags = self.tags.get("item", {})
        slots = [(s, "input") for s in _ingredient_slots(recipe, tags)]
        if getattr(self, "stations", None) is not None and recipe.get("type"):
            slots += [(s, "station") for s in self.stations.slots(str(recipe["type"]))]
        worst, why = -1, []
        for alts, kind in slots:
            known = [(self.item_to_layer[a], a) for a in alts if a in self.item_to_layer and a != without]
            if not known:
                return None, [{"item": alts[0] if alts else "", "kind": kind, "layer": None}]
            layer, item = min(known)
            if layer > worst:
                worst, why = layer, []
            if layer == worst:
                why.append({"item": item, "kind": kind, "layer": layer})
        return worst + 1, why[:3]

    def recipe_layer(self, recipe: dict, recipe_id: str | None) -> dict:
        """Where the result lands with this recipe: {before, after, this, others, set_by}. Layers come from the pack
        as it is now, so items that depend on the result are not moved here (that is the whole-pack check)."""
        result = _check._result(recipe)
        if not result:
            return {}
        before = self.item_to_layer.get(result)
        this, set_by = self._recipe_reach(recipe, without=result)      # a recipe cannot use its own result to start
        if result in getattr(self, "given_items", set()):
            others = 0
        else:
            ests = [self._recipe_reach(self.recipes[r])[0] for r in self.recipes_by_result.get(result, [])
                    if r != recipe_id and r in self.recipes]
            ests = [e for e in ests if e is not None]
            old = self._recipe_reach(self.recipes[recipe_id])[0] if recipe_id in self.recipes else None
            if before is not None and (old is None or before < old) and not (ests and min(ests) <= before):
                ests.append(before)          # reached some way the recipe list does not show (runtime, harvest, a drop)
            others = min(ests) if ests else None
        after = min([x for x in (this, others) if x is not None], default=None)
        tier = lambda l: (None if l is None else
                          next((t for start, t in sorted(self.layer_to_tier.items(), reverse=True) if start <= l), None))
        return {"before": before, "after": after, "this": this, "others": others, "set_by": set_by,
                "tier_before": tier(before), "tier_after": tier(after), "top": len(self.layers) - 1}

    def delete_recipe(self, recipe_id: str) -> str | None:
        if recipe_id not in self.recipes:
            return f"unknown recipe {recipe_id}"
        if recipe_id in self.original_recipes:
            self.edit_store.set(recipe_id, "delete")
        else:
            self.edit_store.revert(recipe_id)
        self.edit_store.save()
        del self.recipes[recipe_id]
        self._rebuild()
        return None

    def revert_recipe(self, recipe_id: str) -> str | None:
        if not self.edit_store.revert(recipe_id):
            return f"{recipe_id} has no edit to revert"
        self.edit_store.save()
        if recipe_id in self.original_recipes:
            self.recipes[recipe_id] = self.original_recipes[recipe_id]
        else:
            self.recipes.pop(recipe_id, None)
        self._rebuild()
        return None

    # ------------------------------------------------------------------
    # Export (package in the workspace; deploy and repo import are separate, deliberate actions)
    # ------------------------------------------------------------------

    def _repo_target(self) -> Path | None:
        try:
            return packexport.repo_target(self.ref.importer, self.ref.pack_dir)
        except packexport.ExportError:
            return None

    def _repo_locate(self):
        """rel -> where the pack repo keeps that package file, or None when the importer is unknown."""
        if self._repo_target() is None:
            return None
        return lambda rel: packexport.repo_path(self.ref.importer, self.ref.pack_dir, rel)

    def export_status(self) -> dict:
        st = packexport.status(self.edit_store.recipes, self.ref.export_dir, self.ref.mc_dir, self._repo_target(),
                               {**self._loot_export_files(), **self.quest_export_files()}, tag_edits=self.tag_edit_store.tags,
                               repo_locate=self._repo_locate(), remove_files=self.quest_export_removed())
        st["importer"] = self.ref.importer
        st["instance_name"] = self.ref.instance
        st["changes"] = [{"id": i, "op": e["op"], "result": _recipe_result_id(e.get("recipe") or self.original_recipes.get(i, {})),
                          "name": self.name_of(_recipe_result_id(e.get("recipe") or self.original_recipes.get(i, {})) or "")}
                         for i, e in sorted(self.edit_store.recipes.items())]
        st["workspace"] = str(self.ref.workspace_dir)
        st["empty"] = self.quest_empty()
        st["quest_problems"] = self.export_quest_problems()
        return st

    def export_quest_problems(self) -> list[dict]:
        """Quests export would write (new or changed, ready) that fail their own checks (quests/checks.py):
        [{id, title, kinds}]. Export still goes ahead if the user says so."""
        from quests import checks, draft as _draft, snbt as _snbt
        d = self.draft_ready()
        b = self.book()
        known = set(d["quests"]) | ({q["id"] for c in b.chapters.values() for q in (self.quest_chapter(c["id"]) or {}).get("quests", [])} if b else set())
        known -= set(self.draft()["removed"])
        items = set(self.items)
        out = []
        for qid, e in sorted(d["quests"].items()):
            try:
                raw = _draft.to_plain(_snbt.loads(e["snbt"], typed=True))
            except _snbt.SnbtError:
                out.append({"id": qid, "title": qid, "kinds": ["unreadable"]})
                continue
            found = checks.check({**raw, "id": qid}, in_pack=items.__contains__,
                                 filter_readable=lambda x: self.filter_info(x)["readable"], known=known, chapter=e["chapter"])
            if found:
                out.append({"id": qid, "title": next((q["title"] for q in (self.quest_chapter(e["chapter"]) or {}).get("quests", []) if q["id"] == qid), qid), "kinds": sorted({f["kind"] for f in found})})
        seen = {x["id"] for x in out}
        for c in (b.chapters.values() if b else []):          # every quest, not only the draft's: one that needs a quest taken out
            for q in c.get("quests", []):
                if q["id"] not in seen and q["id"] not in self.draft()["removed"] and \
                        any(x != q["id"] and x not in known for x in (q.get("dependencies") or [])):
                    out.append({"id": q["id"], "title": self._title_in(b, q), "kinds": ["needs_missing"]})
        return out

    def quest_empty(self) -> dict:
        """Chapter groups with no chapters and chapters with no quests, from the game or made here:
        orphans to fix before shipping. {groups: [{id, title}], chapters: [{id, title, group}]}"""
        b = self.book()
        if b is None:
            return {"groups": [], "chapters": []}
        t = b.tree()
        return {"groups": [{"id": g["id"], "title": g["title"]} for g in t["groups"] if g["id"] and not g["chapters"]],
                "chapters": [{"id": c["id"], "title": c["title"], "group": g["title"]} for g in t["groups"] for c in g["chapters"] if not c["quest_count"]]}

    def export_action(self, action: str, body: dict) -> dict:
        ref = self.ref
        if action == "build":
            loot = self._loot_export_files()
            m = packexport.build_export(ref.name, self.edit_store.recipes, ref.export_dir, self.meta,
                                        {**loot, **self.quest_export_files()},
                                        tag_edits=self.tag_edit_store.tags, remove_files=self.quest_export_removed())
            return {"ok": True, "counts": m["counts"], "dir": str(ref.export_dir), "loot_tables": len(loot)}
        if action == "deploy":
            if not ref.mc_dir:
                raise packexport.ExportError("this pack has no game instance configured")
            if body.get("undeploy"):
                return {"ok": True, "removed": packexport.undeploy(ref.mc_dir, ref.export_dir)}
            return {"ok": True, "path": str(packexport.deploy(ref.export_dir, ref.mc_dir))}
        if action == "repo-import":
            return packexport.repo_import(ref.export_dir, ref.importer, ref.pack_dir, confirm=bool(body.get("confirm")))
        raise packexport.ExportError(f"unknown export action '{action}'")

    def recipe_view(self, recipe_id: str) -> dict | None:
        """The recipe plus what a renderer needs: real names for every item it mentions, the first members of
        each tag it mentions, and the station(s) its type needs (analysis/stations.json)."""
        recipe = self.recipes.get(recipe_id)
        if recipe is None and self.edit_store.op(recipe_id) == "delete":
            recipe = self.original_recipes.get(recipe_id)      # retired: still viewable, can be restored
        if recipe is None:
            return None
        ids: set[str] = set()
        tags: set[str] = set()

        def walk(node, key=None):
            if isinstance(node, dict):
                for k, v in node.items():
                    if k == "tag" and isinstance(v, str):
                        tags.add(v.lstrip("#"))
                    elif k in ("item", "id") and isinstance(v, str):
                        ids.add(v)
                    else:
                        walk(v, k)
            elif isinstance(node, list):
                for v in node:
                    walk(v, key)
            elif isinstance(node, str) and key in ("result", "output", "ingredient", "ingredients"):
                ids.add(node)

        walk(recipe)
        tag_members = {t: self.tag_to_items.get(t, [])[:24] for t in tags}
        for members in tag_members.values():
            ids.update(members)
        rtype = recipe.get("type", "")
        stations = _station_table().get(rtype if ":" in rtype else "minecraft:" + rtype)
        for alt in stations or []:
            for sid in (alt if isinstance(alt, list) else [alt]):
                if isinstance(sid, str) and ":" in sid and not sid.startswith("#") and "*" not in sid:
                    ids.add(sid)
        return {"id": recipe_id, **recipe, "_view": {
            "edited": self.edit_store.op(recipe_id),
            "editable": _bare_type(rtype) in EDITABLE,
            "names": {i: self.name_of(i) for i in ids if ":" in i},
            "tags": {t: {"count": len(self.tag_to_items.get(t, [])), "members": m}
                     for t, m in tag_members.items()},
            "station": stations,
        }}

    def name_of(self, item_id: str) -> str:
        """Real lang name when names.json has it, else the name derived from the id."""
        return self.names.get(item_id) or _display_name(item_id)[1]

    def milestones_path(self) -> Path:
        """Pack Forge's own copy (workspace). Until the first save it is read from the pack repo."""
        if self.ref.milestones_path.exists():
            return self.ref.milestones_path
        for p in self.ref.repo_milestones_paths:
            if p.exists():
                return p
        return self.ref.milestones_path

    def save_milestones(self):
        path = self.ref.milestones_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump(self.milestones, f, indent=2)
            f.write("\n")

    # ------------------------------------------------------------------
    # Interactive crafting: match a 3×3 grid against known recipes
    # ------------------------------------------------------------------

    def _ing_matches(self, item_id: str, ingredient) -> bool:
        if ingredient is None:
            return False
        if isinstance(ingredient, list):
            return any(self._ing_matches(item_id, x) for x in ingredient)
        if isinstance(ingredient, str):
            return item_id == ingredient
        if "item" in ingredient:
            return item_id == ingredient["item"]
        if "tag" in ingredient:
            return item_id in self.tag_to_items.get(ingredient["tag"], [])
        return False

    def _recipe_result_obj(self, recipe: dict) -> dict | None:
        r = recipe.get("result") or recipe.get("output")
        if not r:
            return None
        if isinstance(r, str):
            item_id, count = r, 1
        else:
            item_id = r.get("id") or r.get("item")
            count = r.get("count", 1)
        if not item_id:
            return None
        name = self.name_of(item_id)
        return {"id": item_id, "name": name, "count": count}

    def _match_shaped(self, grid: list, recipe: dict) -> bool:
        pattern = recipe.get("pattern", [])
        key = recipe.get("key", {})
        # Build recipe char grid (3×3, space = empty)
        rg = [list((row + "   ")[:3]) for row in pattern[:3]]
        while len(rg) < 3:
            rg.append([" ", " ", " "])
        # Bounding boxes
        r_rows = [i for i in range(3) if any(c != " " for c in rg[i])]
        r_cols = [j for j in range(3) if any(rg[i][j] != " " for i in range(3))]
        if not r_rows or not r_cols:
            return False
        u2d = [grid[i * 3: i * 3 + 3] for i in range(3)]
        u_rows = [i for i in range(3) if any(u2d[i])]
        u_cols = [j for j in range(3) if any(u2d[i][j] for i in range(3))]
        if not u_rows or not u_cols:
            return False
        rh = max(r_rows) - min(r_rows) + 1
        rw = max(r_cols) - min(r_cols) + 1
        if rh != max(u_rows) - min(u_rows) + 1 or rw != max(u_cols) - min(u_cols) + 1:
            return False
        rt, rl = min(r_rows), min(r_cols)
        ut, ul = min(u_rows), min(u_cols)
        for dr in range(rh):
            for dc in range(rw):
                ch = rg[rt + dr][rl + dc]
                ui = u2d[ut + dr][ul + dc]
                if ch == " ":
                    if ui:
                        return False
                else:
                    if not ui or not self._ing_matches(ui, key.get(ch)):
                        return False
        return True

    def _match_shapeless(self, grid: list, recipe: dict) -> bool:
        ingredients = recipe.get("ingredients", [])
        user = [x for x in grid if x]
        if len(user) != len(ingredients):
            return False
        remaining = list(user)
        for ing in ingredients:
            matched = False
            for i, item in enumerate(remaining):
                if self._ing_matches(item, ing):
                    remaining.pop(i)
                    matched = True
                    break
            if not matched:
                return False
        return True

    def match_craft(self, grid: list) -> dict | None:
        """Return the first recipe that matches the given 3×3 grid, or None."""
        for recipe_id, recipe in self.recipes.items():
            rtype = recipe.get("type", "").split(":")[-1]
            if rtype == "crafting_shaped" and self._match_shaped(grid, recipe):
                result = self._recipe_result_obj(recipe)
                if result:
                    return {"result": result, "recipe_id": recipe_id}
            elif rtype == "crafting_shapeless" and self._match_shapeless(grid, recipe):
                result = self._recipe_result_obj(recipe)
                if result:
                    return {"result": result, "recipe_id": recipe_id}
        return None


# ---------------------------------------------------------------------------
# Recipe helpers
# ---------------------------------------------------------------------------

def _recipe_result_id(recipe: dict) -> str | None:
    r = recipe.get("result")
    if isinstance(r, str):
        return r
    if isinstance(r, dict):
        return r.get("id") or r.get("item")
    return None


def _recipe_ingredient_tags(recipe: dict) -> set[str]:
    """Item tags a recipe takes in its ingredient slots (the slots _recipe_ingredient_ids reads)."""
    tags: set[str] = set()

    def add(slot):
        if isinstance(slot, dict) and isinstance(slot.get("tag"), str):
            tags.add(slot["tag"])
        elif isinstance(slot, list):
            for s in slot:
                add(s)

    for slot in recipe.get("key", {}).values():
        add(slot)
    for ing in recipe.get("ingredients", []):
        add(ing)
    if recipe.get("ingredient"):
        add(recipe["ingredient"])
    return tags


def _recipe_ingredient_ids(recipe: dict, item_tags: dict) -> list[str]:
    ids: list[str] = []

    def add(slot):
        if isinstance(slot, str):
            ids.append(slot)
        elif isinstance(slot, dict):
            if "item" in slot:
                ids.append(slot["item"])
            elif "tag" in slot:
                members = item_tags.get(slot["tag"], [])
                if members:
                    ids.append(members[0])
        elif isinstance(slot, list):
            for s in slot:
                add(s)

    for slot in recipe.get("key", {}).values():
        add(slot)
    for ing in recipe.get("ingredients", []):
        add(ing)
    ing = recipe.get("ingredient")
    if ing:
        add(ing)
    return ids


_NOT_INPUT_KEYS = {"result", "results", "output", "outputs", "result_amount", "chance", "chances", "category", "group",
                   "conditions", "neoforge:conditions", "fabric:load_conditions", "experience", "cookingtime", "processing_time"}


def _recipe_inputs(r: dict) -> list[dict]:
    """[{item|tag, role}] for every input slot a machine recipe names (ingredient, mesh, catalyst…)."""
    out = []
    for k, v in r.items():
        if k in _NOT_INPUT_KEYS or k in ("type", "key", "pattern") or k.startswith("_"):
            continue
        for slot in (v if isinstance(v, list) else [v]):
            if isinstance(slot, dict) and (isinstance(slot.get("item"), str) or isinstance(slot.get("tag"), str)):
                out.append({"item": slot.get("item"), "tag": slot.get("tag"), "role": k})
    return out


def _task_count(t: dict) -> str:
    """A task's item count as a plain whole number: 8 for 8, 8L or 8.0d."""
    try:
        return str(int(float(str(t.get("item_count", 1)).rstrip("LlDdFfBbSs") or 1)))
    except ValueError:
        return "1"


def _recipe_amount(r: dict) -> str:
    """How much of the result a run gives, in words: '7 rolls at 6% each (about 0.4)', '10% chance', '×2'."""
    a = r.get("result_amount")
    res = r.get("result") if isinstance(r.get("result"), dict) else {}
    if isinstance(a, dict):
        t = a.get("type", "").split(":")[-1]
        if t == "binomial":
            n, p = a.get("n", 1), a.get("p", 0)
            return f"{p:.0%} chance" if n == 1 else f"{n} rolls at {p:.0%} each (about {n * p:.1f})"
        if t == "uniform":
            return f"{a.get('min')}–{a.get('max')}"
        if "value" in a:
            return f"×{a['value']}"
    if isinstance(r.get("chance"), (int, float)):
        return f"{r['chance']:.0%} chance"
    if isinstance(res.get("count"), int) and res["count"] > 1:
        return f"×{res['count']}"
    return ""


_NOT_TOOL_KEYS = {"key", "pattern", "ingredients", "ingredient", "result", "results", "output", "outputs", "result_amount",
                  "type", "category", "group", "conditions", "neoforge:conditions", "fabric:load_conditions"}


def _recipe_tool_ids(recipe: dict, item_tags: dict) -> list[tuple[str, str]]:
    """Items a recipe needs through its other fields (a sieve's mesh, a catalyst, a tool): [(field, item id)]."""
    out = []
    for k, v in recipe.items():
        if k in _NOT_TOOL_KEYS or k.startswith("_") or not isinstance(v, (dict, list)):
            continue
        for slot in (v if isinstance(v, list) else [v]):
            if isinstance(slot, dict) and isinstance(slot.get("item"), str):
                out.append((k, slot["item"]))
            elif isinstance(slot, dict) and isinstance(slot.get("tag"), str) and item_tags.get(slot["tag"]):
                out.append((k, item_tags[slot["tag"]][0]))
    return out


def _recipe_satisfiable(recipe: dict, reachable: set, item_tags: dict) -> bool:
    ids = _recipe_ingredient_ids(recipe, item_tags)
    if not ids:
        return False
    return all(iid in reachable for iid in ids)


def _bare_type(t: str) -> str:
    return t.split(":")[-1]


FILTER_ITEMS = {"ftbfiltersystem:smart_filter"}   # FTB Quests task items that stand for a filter, not an item

_STATIONS: dict | None = None


def _station_table() -> dict:
    global _STATIONS
    if _STATIONS is None:
        try:
            _STATIONS = json.loads((Path(__file__).resolve().parent / "analysis" / "stations.json")
                                   .read_text()).get("recipe_types", {})
        except (OSError, ValueError):
            _STATIONS = {}
    return _STATIONS


def _recipe_summary(recipe_id: str, recipe: dict, name_of=lambda i: _display_name(i)[1]) -> dict:
    result_id = _recipe_result_id(recipe)
    result_name = name_of(result_id or "?")
    return {
        "id": recipe_id,
        "type": recipe.get("type", "?"),
        "result": result_id,
        "result_name": result_name,
        "result_count": (recipe.get("result") or {}).get("count", 1)
            if isinstance(recipe.get("result"), dict) else 1,
    }


def _loot_items(table: dict) -> list[str]:
    items: list[str] = []
    for pool in table.get("pools", []):
        for entry in pool.get("entries", []):
            if entry.get("type") in ("minecraft:item", "item"):
                name = entry.get("name")
                if name:
                    items.append(name)
            for child in entry.get("children", []):
                if child.get("type") in ("minecraft:item", "item"):
                    name = child.get("name")
                    if name:
                        items.append(name)
    return items


# ---------------------------------------------------------------------------
# Display name helpers
# ---------------------------------------------------------------------------

_MOD_NAMES = {
    "minecraft": "Minecraft",
    "create": "Create",
    "ae2": "AE2",
    "mekanism": "Mekanism",
    "ars_nouveau": "Ars Nouveau",
    "ars_mekanica": "Ars Mekanica",
    "ars_technica": "Ars Technica",
    "arseng": "ArsEng",
    "appliede": "AppliedE",
    "twilightforest": "Twilight Forest",
    "exdeorum": "Ex Deorum",
    "silentgear": "Silent Gear",
    "hostilenetworks": "Hostile Networks",
    "modern_industrialization": "Modern Industrialization",
    "irons_spellbooks": "Iron's Spells",
    "occultism": "Occultism",
    "mysticalagriculture": "Mystical Agriculture",
    "gateways": "Gateways",
    "farmersdelight": "Farmer's Delight",
    "productive_bees": "Productive Bees",
    "agricraft": "Agricraft",
    "guideme": "Guide Me",
    "advanced_ae": "Advanced AE",
}


def _display_name(item_id: str) -> tuple[str, str]:
    if ":" not in item_id:
        return item_id, item_id.replace("_", " ").title()
    mod, name = item_id.split(":", 1)
    return mod, name.replace("_", " ").title()


def _mod_display(mod_id: str) -> str:
    return _MOD_NAMES.get(mod_id, mod_id.replace("_", " ").title())


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

MIME = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "application/javascript",
    ".json": "application/json",
    ".woff2": "font/woff2",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


MC_VERSIONS = ["26.4", "26.3", "26.2", "26.1.2", "26.1.1", "26.1"] + [f"1.21.{n}" for n in range(11, 0, -1)] + ["1.21"] + \
    [f"1.20.{n}" for n in range(6, 0, -1)] + ["1.20", "1.19.4", "1.19.2", "1.18.2", "1.16.5", "1.12.2"]


def _vt(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v))


def _mc_supports(rng: str) -> list[str]:
    """The Minecraft versions in MC_VERSIONS that a mods.toml range allows, e.g. "[1.21,1.21.2)" → 1.21.1, 1.21."""
    m = re.fullmatch(r"([\[(])\s*([\d.]*)\s*(?:,\s*([\d.]*)\s*)?([\])])", (rng or "").strip())
    if not m:
        return []
    lo_inc, lo, hi, hi_inc = m.group(1) == "[", m.group(2), m.group(3), m.group(4) == "]"
    if hi is None and "," not in rng:                 # "[1.21.1]": exactly one
        return [v for v in MC_VERSIONS if v == lo]
    out = []
    for v in MC_VERSIONS:
        t = _vt(v)
        if lo and (t < _vt(lo) or (t == _vt(lo) and not lo_inc)):
            continue
        if hi and (t > _vt(hi) or (t == _vt(hi) and not hi_inc)):
            continue
        out.append(v)
    return out


def _mc_versions(rng: str) -> str:
    """A Minecraft version range from mods.toml as people write it: "[1.21.1]" → "1.21.1", "[1.21,1.21.2)" → "1.21–1.21.1"."""
    m = re.fullmatch(r"\[([\d.]+)\]", rng or "")
    if m:
        return m.group(1)
    m = re.fullmatch(r"\[([\d.]+),\s*([\d.]+)\)", rng or "")
    if m:
        lo, hi = m.groups()
        p = hi.split(".")
        if len(p) == 2:                               # up to the next minor version: "1.21.x"
            prev = f"{p[0]}.{int(p[1]) - 1}.x"
        else:
            prev = ".".join(p[:-1] + [str(int(p[-1]) - 1)]) if int(p[-1]) > 0 else hi
        prev = prev.removesuffix(".0")
        return lo if prev == lo else f"{lo}–{prev}"
    m = re.fullmatch(r"\[([\d.]+),\s*\)", rng or "")
    return f"{m.group(1)}+" if m else (rng or "")


class ServerState:
    """The registry plus the pack currently being served; packs load on first use and stay cached."""

    def __init__(self, registry: Registry, current: str):
        self.registry = registry
        self._cache: dict[str, PackData] = {}
        self.current_name = current
        self.select(current)

    def select(self, name: str) -> PackData:
        ref = self.registry.get(name)
        if name not in self._cache:
            self._cache[name] = PackData(ref)
        self.current_name = name
        try:                                               # remembered, so a restart opens the same pack
            last = ref.workspace_dir.parent / ".last_pack"
            if not last.exists() or last.read_text().strip() != name:
                last.write_text(name + "\n")
        except OSError:
            pass
        return self._cache[name]

    @property
    def current(self) -> PackData:
        return self._cache[self.current_name]

    def all_packs(self) -> dict[str, PackData]:
        """Every pack in the registry, loaded on first use, without changing the one being served."""
        out: dict[str, PackData | None] = {}
        for ref in self.registry.packs:
            if ref.name not in self._cache:
                try:
                    self._cache[ref.name] = PackData(ref)
                except Exception:                    # noqa: BLE001  a pack that can't load yet shows as not captured
                    out[ref.name] = None
                    continue
            out[ref.name] = self._cache[ref.name]
        return out

    def packs(self) -> dict:
        return {"current": self.current_name, "source": self.registry.source,
                "packs": [pack_status(p) for p in self.registry.packs]}


API_LOCK = threading.RLock()
_count_lock = threading.Lock()
_waiting = [0]                       # API requests queued or running; the warm-up steps aside while any are


class _ApiTurn:
    """API_LOCK for a request: counted, so the warm-up does not start its next step while a page is waiting."""
    def __enter__(self):
        with _count_lock:
            _waiting[0] += 1
        API_LOCK.acquire()

    def __exit__(self, *exc):
        API_LOCK.release()
        with _count_lock:
            _waiting[0] -= 1


def warm_steps(pd: "PackData") -> list:
    """What the first visit to each page would otherwise build while you wait: the pack's indexes, the headless
    summary, the Minecraft pages' data and an item page's lookups. Each step is small enough that a request arriving
    meanwhile waits at most for one of them."""
    def newest_scanned():
        rels = [r["mc"] for r in pd._mcdata().get("releases", [])]
        return next((m for m in rels if _mcm.load_registries(pd.library_dir, m) is not None), None)
    any_item = next(iter(pd.items), None)
    return [
        ("pack issues", lambda: pd.pack_issues()),
        ("pack summary", lambda: pd.pack_summary()),
        ("pack profile", lambda: pd.pack_profile()),
        ("minecraft", lambda: pd.minecraft_overview()),
        ("newest release", lambda: (v := newest_scanned()) and pd.minecraft_version(v)),
        ("thing page", lambda: pd.minecraft_thing("item", "minecraft:diamond")),
        ("item catalog", lambda: pd.minecraft_catalog("item")),
        ("compare data", lambda: pd._cmp_data()),
        ("block generators", lambda: pd._cmp_suggest("cobble")),
        ("item categories", lambda: pd.categories()),
        ("mod list", lambda: pd.mod_cards("", "name")),
        ("item page", lambda: any_item and pd.get_item_detail(any_item)),
        ("reports", lambda: pd.reports()),
    ]


def start_warmup(state: "ServerState") -> threading.Thread:
    """Build the current pack's caches in the background so the first page load does not wait for them."""
    name = state.current_name
    pd = state.current

    def run():
        t0 = time.perf_counter()
        for label, step in warm_steps(pd):
            if state.current_name != name:
                return                                   # the pack was switched: its own warm-up takes over
            while _waiting[0]:                           # pages first
                time.sleep(0.02)
            try:
                with API_LOCK:
                    step()
            except Exception as e:                       # a pack without some data still serves; the page shows why
                print(f"  warm-up: {label} skipped ({type(e).__name__}: {e})", file=sys.stderr)
        print(f"  Warm: {name} ready in {time.perf_counter() - t0:.1f}s", flush=True)

    t = threading.Thread(target=run, name=f"warm-{name}", daemon=True)
    t.start()
    return t


def make_handler(state: ServerState):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"      # keep-alive: an icon grid reuses a few connections instead of one each

        def log_message(self, fmt, *args):
            pass  # quiet

        def send_json(self, data, status=200):
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("X-Pack", state.current_name or "")   # the page reloads when it shows another pack
            self.end_headers()
            self.wfile.write(body)

        def send_error_json(self, msg, status=400):
            self.send_json({"error": msg}, status)

        def send_empty(self, status: int):
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def serve_file(self, path: Path, max_age: int = 600):
            """A file with an ETag, so the browser keeps icons and art for max_age seconds and then asks again with a
            cheap 304. The page itself (max_age 0) is always revalidated, so an edit to index.html shows on reload."""
            try:
                st = path.stat()
            except OSError:
                self.send_empty(404)
                return
            if not path.is_file():
                self.send_empty(404)
                return
            etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
            if self.headers.get("If-None-Match") == etag:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", f"max-age={max_age}" if max_age else "no-cache")
                self.end_headers()
                return
            suffix = path.suffix.lower()
            mime = MIME.get(suffix, "application/octet-stream")
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", f"max-age={max_age}" if max_age else "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            # Files (the page, icons, art) are served on their own threads; API calls take turns, because PackData
            # builds its indexes lazily and the edit endpoints change it in place.
            self._sent = False
            if self.path.startswith("/api/") and not self.path.startswith("/api/library/logo/"):
                with _ApiTurn():
                    self._get()
            else:
                self._get()
            if not self._sent:                  # every path answers, or a kept-alive connection would wait forever
                self.send_empty(404)

        def send_response(self, code, message=None):
            self._sent = True
            super().send_response(code, message)

        def _get(self):
            pack_data = state.current
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            def qs1(k, default=""):
                v = qs.get(k, [default])
                return v[0] if v else default

            if path in ("/", "/index.html"):
                self.serve_file(STATIC_DIR / "index.html", max_age=0)
                return

            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                self.serve_file(STATIC_DIR / rel, 0 if rel.endswith((".html", ".js")) else 600)   # pages always fresh, like index.html
                return

            if path.startswith("/brand/"):
                rel = path[len("/brand/"):]
                self.serve_file(BRAND_DIR / rel)
                return

            if path.startswith("/packart/"):
                art = (pack_data.pack_dir / "site" / "assets").resolve()
                target = (art / urllib.parse.unquote(path[len("/packart/"):])).resolve()
                if art not in target.parents or target.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                    self.send_empty(404)
                    return
                self.serve_file(target)
                return

            if path == "/api/packprofile":
                self.send_json(pack_data.pack_profile())
                return

            if path.startswith("/textures/"):
                rel = urllib.parse.unquote(path[len("/textures/"):])
                target = (pack_data.textures_dir / rel).resolve()
                if pack_data.textures_dir.resolve() not in target.parents:
                    self.send_empty(404)
                    return
                self.serve_file(target)
                return

            if path == "/api/packs":
                self.send_json(state.packs())
                return

            if path == "/api/quests":
                self.send_json(pack_data.quest_tree())
                return

            if path == "/api/quests/list":
                self.send_json(pack_data.quest_list())
                return

            if path.startswith("/api/quests/layout/"):
                rest = urllib.parse.unquote(path[len("/api/quests/layout/"):]).split("/")
                try:
                    w, h = float(qs1("w", "28")), float(qs1("h", "18"))
                except ValueError:
                    self.send_error_json("w and h must be numbers")
                    return
                res = (pack_data.layout_info(rest[0], w, h) if len(rest) == 1
                       else pack_data.layout_template(rest[0], rest[1], w, h))
                if res is None:
                    self.send_error_json("chapter or template not found", 404)
                else:
                    self.send_json(res)
                return

            if path == "/api/quests/chaptermap":
                self.send_json(pack_data.chapter_map())
                return

            if path.startswith("/api/quests/chapter/"):
                ch = pack_data.quest_chapter(urllib.parse.unquote(path[len("/api/quests/chapter/"):]))
                if ch is None:
                    self.send_error_json("chapter not found", 404)
                else:
                    self.send_json(ch)
                return

            if path.startswith("/packasset/"):
                rel = urllib.parse.unquote(path[len("/packasset/"):])
                for root in (pack_data.ref.repo_assets_dir.resolve(), pack_data._upload_dir().resolve()):
                    target = (root / rel).resolve()
                    if root in target.parents and target.is_file():
                        self.serve_file(target)
                        return
                self.send_empty(404)
                return

            if path == "/api/pack/images":
                self.send_json(pack_data.pack_images())
                return

            if path == "/api/export/status":
                self.send_json(pack_data.export_status())
                return

            if path == "/api/meta":
                self.send_json({
                    "pack": pack_data.pack,
                    "names": len(pack_data.names),
                    "pack_display": pack_data.meta.get("pack", pack_data.pack),
                    "minecraft": pack_data.meta.get("minecraft", "?"),
                    "date": pack_data.meta.get("date", "?"),
                    "item_count": len(pack_data.items),
                    "recipe_count": len(pack_data.recipes),
                    "layer_count": len(pack_data.layers),
                    "tier_count": len(pack_data.milestones.get("tiers", [])),
                })
                return

            if path == "/api/allitems":
                self.send_json(pack_data.all_items(qs1("q"), qs1("source", "all"), max(int(qs1("offset", "0") or 0), 0),
                                                   min(int(qs1("limit", "300") or 300), 1000)))
                return
            if path == "/api/quests/choices":
                self.send_json(pack_data.quest_choices(qs1("kind")))
                return

            if path == "/api/items":
                q = qs1("q")
                mod = qs1("mod")
                tag = qs1("tag")
                tier = qs1("tier")
                layer = qs1("layer")
                limit = min(int(qs1("limit", "50")), 500)
                offset = max(int(qs1("offset", "0")), 0)
                items, total = pack_data.search_items(q, mod, tag, tier, limit, layer, offset)
                self.send_json({"items": items, "total": total, "offset": offset, "limit": limit})
                return

            if path == "/api/mods":
                self.send_json({"mods": pack_data.get_mods()})
                return

            if path.startswith("/api/item/"):
                item_id = urllib.parse.unquote(path[len("/api/item/"):])
                detail = pack_data.get_item_detail(item_id, 2000 if qs1("all") else 50)
                if detail is None:
                    self.send_error_json(f"Item not found: {item_id}", 404)
                    return
                self.send_json(detail)
                return

            if path.startswith("/api/recipe/") and not path.startswith("/api/recipe-tree/"):
                recipe_id = urllib.parse.unquote(path[len("/api/recipe/"):])
                view = pack_data.recipe_view(recipe_id)
                if view is None:
                    self.send_error_json(f"Recipe not found: {recipe_id}", 404)
                    return
                self.send_json(view)
                return

            if path.startswith("/api/recipe-tree/"):
                item_id = urllib.parse.unquote(path[len("/api/recipe-tree/"):])
                depth = min(int(qs1("depth", "4")), 6)
                tree = pack_data.get_recipe_tree(item_id, depth)
                self.send_json(tree)
                return

            if path == "/api/machines":
                self.send_json(pack_data.machines(qs.get("q", [""])[0], qs.get("status", ["none"])[0], int(qs.get("limit", ["200"])[0] or 200)))
                return

            if path == "/api/sources":
                self.send_json(pack_data.item_sources(qs.get("item", [""])[0]))
                return

            if path == "/api/issues":
                self.send_json(pack_data.issues(qs.get("kind", ["recipes"])[0], qs.get("q", [""])[0]))
                return

            if path == "/api/configs":
                self.send_json(pack_data.configs(qs.get("q", [""])[0], qs.get("status", ["all"])[0], int(qs.get("limit", ["300"])[0] or 300)))
                return

            if path.startswith("/api/library/logo/"):
                mod = path.rsplit("/", 1)[-1].removesuffix(".png")
                if re.fullmatch(r"[a-z0-9_.-]+", mod):
                    self.serve_file(pack_data.library_dir / "logos" / f"{mod}.png")
                else:
                    self.send_error_json("bad mod id")
                return
            if path.startswith("/api/modcats/"):
                self.send_json(pack_data.mod_cats(urllib.parse.unquote(path[len("/api/modcats/"):])))
                return
            if path == "/api/packlean":
                self.send_json(pack_data.pack_lean())
                return
            if path == "/api/labelcolors":
                self.send_json({"colors": _cat.label_colors(), "groups": _cat.GROUP_COLORS})
                return
            if path == "/api/glossary":
                self.send_json({"terms": _glossary.terms()})
                return
            if path == "/api/reports":
                self.send_json({"reports": pack_data.reports()})
                return
            if path.startswith("/api/report/"):
                self.send_json(pack_data.report(urllib.parse.unquote(path[len("/api/report/"):]), qs1("q"),
                                                int(qs1("offset", "0") or 0), min(int(qs1("limit", "200") or 200), 1000)))
                return
            if path.startswith("/api/itemcats/"):
                self.send_json(pack_data.item_cats(urllib.parse.unquote(path[len("/api/itemcats/"):])))
                return
            if path.startswith("/api/modtags/"):
                self.send_json(pack_data.mod_tags(urllib.parse.unquote(path[len("/api/modtags/"):])))
                return
            if path.startswith("/api/modpage/"):
                self.send_json(pack_data.mod_page(urllib.parse.unquote(path[len("/api/modpage/"):])))
                return
            if path == "/api/modmeta":
                self.send_json({"tree": _cat.TREE, "ours": sorted(_cat.OURS), "definitions": _cat.DEFINITIONS, "themes": _cat.THEME_TREE,
                                "support": _cat.SUPPORT,
                                "versions": MC_VERSIONS})
                return
            if path == "/api/packsummary":
                self.send_json(pack_data.pack_summary())
                return
            if path == "/api/minecraft":
                self.send_json(pack_data.minecraft_overview())
                return
            if path.startswith("/api/minecraft/version/"):
                self.send_json(pack_data.minecraft_version(urllib.parse.unquote(path.rsplit("/", 1)[1])))
                return
            if path == "/api/minecraft/catalog":
                self.send_json(pack_data.minecraft_catalog(qs1("kind")))
                return
            if path == "/api/recipegroups":
                self.send_json(pack_data.recipe_groups(qs1("id"), qs1("side") or "use"))
                return
            if path == "/api/minecraft/thing":
                self.send_json(pack_data.minecraft_thing(qs1("kind"), qs1("id")))
                return
            if path == "/api/minecraft/compare":
                self.send_json(pack_data.minecraft_compare(qs1("a"), qs1("b")))
                return
            if path == "/api/upgrade":
                self.send_json(pack_data.upgrade_report())
                return
            if path == "/api/library":
                self.send_json(pack_data.library_list())
                return
            if path.startswith("/api/library/"):
                self.send_json(pack_data.library(urllib.parse.unquote(path[len("/api/library/"):])))
                return

            if path == "/api/compare":
                self.send_json(pack_data.compare())
                return

            if path == "/api/overlap":
                self.send_json(pack_data.overlap(qs.get("view", ["mods"])[0], qs.get("q", [""])[0], qs.get("base", ["hide"])[0] == "hide", qs.get("timing", [""])[0]))
                return

            if path == "/api/packissues":
                self.send_json(pack_data.pack_issues(qs.get("kind", [""])[0], qs.get("q", [""])[0]))
                return

            if path == "/api/modcards":
                self.send_json(pack_data.mod_cards(qs.get("q", [""])[0], qs.get("sort", ["items"])[0]))
                return

            if path.startswith("/api/modcards/"):
                self.send_json(pack_data.mod_card(urllib.parse.unquote(path[len("/api/modcards/"):])))
                return

            if path == "/api/impact":
                self.send_json(pack_data.impact())
                return

            if path == "/api/loot":
                self.send_json(pack_data.loot(qs.get("q", [""])[0], qs.get("kind", [""])[0], qs.get("item", [""])[0], qs.get("table", [""])[0]))
                return

            if path == "/api/generators":
                self.send_json(pack_data.generators())
                return

            if path == "/api/keybindings":
                self.send_json(pack_data.keybindings(qs.get("q", [""])[0], qs.get("status", ["conflict"])[0]))
                return

            if path == "/api/mapping":
                self.send_json(pack_data.mapping(qs.get("q", [""])[0], qs.get("status", ["roots"])[0],
                                                 int(qs.get("limit", ["200"])[0] or 200), int(qs.get("offset", ["0"])[0] or 0)))
                return

            if path == "/api/ages/map":        # the per-quest checks stay on the server: the quest page asks for one
                self.send_json({k: v for k, v in pack_data.age_map().items() if k != "quests"})
                return

            if path.startswith("/api/quests/edit/"):
                qe = pack_data.quest_edit(urllib.parse.unquote(path[len("/api/quests/edit/"):]), qs1("view", "draft"))
                if qe is None:
                    self.send_error_json("no such quest", 404)
                else:
                    self.send_json(qe)
                return

            if path.startswith("/api/quests/chapterpage/"):
                cp = pack_data.chapter_page(urllib.parse.unquote(path[len("/api/quests/chapterpage/"):]), state.all_packs())
                if cp is None:
                    self.send_error_json("no such chapter", 404)
                else:
                    self.send_json(cp)
                return

            if path.startswith("/api/quests/quest/"):
                qp = pack_data.quest_page(urllib.parse.unquote(path[len("/api/quests/quest/"):]))
                if qp is None:
                    self.send_error_json("no such quest", 404)
                else:
                    self.send_json(qp)
                return

            if path == "/api/tiers":
                self.send_json(pack_data.get_tier_board())
                return

            if path == "/api/tags":
                self.send_json({"tags": pack_data.tag_list(sample=min(int(qs1("sample", "0") or 0), 12)), "mods": pack_data.tag_mods()})
                return

            if path == "/api/tag-edits":
                self.send_json({"tags": pack_data.tag_edit_store.tags})
                return

            if path == "/api/layers":
                result = []
                for i, layer_items in enumerate(pack_data.layers):
                    tier = pack_data.layer_to_tier.get(i)
                    result.append({
                        "layer": i,
                        "tier": tier,
                        "count": len(layer_items),
                        "sample": layer_items[:10],
                    })
                self.send_json({"layers": result})
                return

            self.send_empty(404)

        def do_POST(self):
            self._sent = False
            with _ApiTurn():
                self._post()
            if not self._sent:
                self.send_empty(404)
            if urllib.parse.urlparse(self.path).path == "/api/pack":
                start_warmup(state)

        def _post(self):
            pack_data = state.current
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length)) if length else {}

            if path == "/api/pack":
                try:
                    state.select(body.get("name", ""))
                except RegistryError as e:
                    self.send_error_json(str(e), 404)
                except FileNotFoundError as e:
                    self.send_error_json(str(e), 409)
                else:
                    self.send_json({"ok": True, "current": state.current_name})
                return

            if path.startswith("/api/quests/edit/") or path in ("/api/quests/new", "/api/quests/ids", "/api/quests/filter"):
                try:
                    if path == "/api/quests/new":
                        self.send_json(pack_data.quest_new(body))
                    elif path == "/api/quests/filter":
                        self.send_json(pack_data.filter_info(body.get("expr"), body.get("tree")))
                    elif path == "/api/quests/ids":
                        self.send_json({"ids": pack_data.quest_new_ids(int(body.get("n", 1)))})
                    else:
                        qid, _, act = urllib.parse.unquote(path[len("/api/quests/edit/"):]).partition("/")
                        if act == "revert":
                            self.send_json(pack_data.quest_revert(qid) or {"ok": True, "gone": True})
                        elif act == "remove":
                            self.send_json(pack_data.quest_remove(qid, str(body.get("keep") or "")))
                        elif act == "repeatok":
                            self.send_json(pack_data.quest_repeat_ok(qid, bool(body.get("on"))))
                        elif act == "move":
                            self.send_json(pack_data.quest_move(qid, str(body.get("chapter") or "")))
                        else:
                            self.send_json(pack_data.quest_save(qid, body))
                except (ValueError, KeyError) as e:
                    self.send_error_json(str(e), 400)
                return

            if path == "/api/quests/groups/new" or (path.startswith("/api/quests/groups/") and path.endswith("/delete")):
                try:
                    if path.endswith("/new"):
                        self.send_json(pack_data.group_new(body))
                    else:
                        self.send_json(pack_data.group_delete(urllib.parse.unquote(path[len("/api/quests/groups/"):-len("/delete")])))
                except ValueError as e:
                    self.send_error_json(str(e), 400)
                return

            if path == "/api/pack/images/upload":
                try:
                    self.send_json(pack_data.image_upload(body))
                except ValueError as e:
                    self.send_error_json(str(e), 400)
                return

            if path.startswith("/api/quests/chapters/") and (path.endswith("/settings") or path.endswith("/order")):
                cid = urllib.parse.unquote(path[len("/api/quests/chapters/"):path.rindex("/")])
                try:
                    if path.endswith("/settings"):
                        self.send_json(pack_data.chapter_edit(cid, body))
                    else:
                        self.send_json(pack_data.chapter_reorder(cid, int(body.get("step") or 0)))
                except ValueError as e:
                    self.send_error_json(str(e), 400)
                return

            if path == "/api/quests/chapters/new" or (path.startswith("/api/quests/chapters/") and path.endswith("/delete")):
                try:
                    if path.endswith("/new"):
                        self.send_json(pack_data.chapter_new(body))
                    else:
                        self.send_json(pack_data.chapter_delete(urllib.parse.unquote(path[len("/api/quests/chapters/"):-len("/delete")])))
                except ValueError as e:
                    self.send_error_json(str(e), 400)
                return

            if path.startswith("/api/quests/chapternotes/"):
                self.send_json(pack_data.chapter_note_save(urllib.parse.unquote(path[len("/api/quests/chapternotes/"):]),
                                                           str(body.get("text") or "")))
                return

            if path == "/api/quests/layout/all":
                self.send_json(pack_data.layout_all(float(body.get("w", 28)), float(body.get("h", 18))))
                return

            if path in ("/api/quests/layout/apply", "/api/quests/layout/reset"):
                cid = body.get("chapter", "")
                if path.endswith("reset"):
                    pack_data.layout_reset(cid)
                elif (err := pack_data.layout_apply(cid, body.get("pattern", ""), float(body.get("w", 28)), float(body.get("h", 18)))):
                    self.send_error_json(err, 404)
                    return
                self.send_json({"ok": True})
                return

            if path == "/api/tiers/move":
                item_id, tier_id = body.get("item"), body.get("tier")
                if not item_id or not tier_id:
                    self.send_error_json("item and tier required")
                    return
                try:
                    move_item(pack_data.milestones, item_id, tier_id)
                except MoveError as e:
                    self.send_error_json(str(e), 404)
                    return
                pack_data.item_to_tier[item_id] = tier_id
                pack_data.save_milestones()
                self.send_json({"ok": True, "item": item_id, "tier": tier_id})
                return

            if path == "/api/loot/override":
                err = pack_data.set_loot_override(str(body.get("table", "")), str(body.get("item", "")), bool(body.get("remove", True)))
                self.send_json({"ok": err is None, **({"error": err} if err else {})})
                return

            if path == "/api/keybindings/owner":
                err = pack_data.set_key_owner(str(body.get("category", "")), str(body.get("mod", "")).strip())
                self.send_json({"ok": err is None, **({"error": err} if err else {})})
                return

            if path == "/api/library/labels":
                reply, err = pack_data.label_items(body.get("items"), body.get("categories"), body.get("mode", "add"))
                if err:
                    self.send_error_json(err, 400)
                else:
                    self.send_json(reply)
                return

            if path in ("/api/library/modlabels", "/api/library/lookup"):
                if path.endswith("modlabels"):
                    reply, err = pack_data.label_mods(body.get("mods"), body.get("categories"))
                else:
                    reply, err = pack_data.lookup_mods(body.get("mods"))
                if err:
                    self.send_error_json(err, 400)
                else:
                    self.send_json(reply)
                return

            if path == "/api/library/save":
                err = pack_data.library_save(body)
                self.send_json({"ok": err is None, **({"error": err} if err else {})})
                return

            if path == "/api/compare/edit":
                err = pack_data.compare_edit(body)
                self.send_json({"ok": err is None, **({"error": err} if err else {})})
                return

            if path == "/api/machines/set":
                st = body.get("stations")
                err = pack_data.set_station(str(body.get("type", "")), [str(x) for x in st] if isinstance(st, list) else None)
                self.send_json({"ok": err is None, **({"error": err} if err else {})})
                return

            if path == "/api/mapping/source":
                err = pack_data.set_source(str(body.get("item", "")), str(body.get("how", "")),
                                           [n for n in body.get("needs", []) if isinstance(n, str)])
                self.send_json({"ok": err is None, **({"error": err} if err else {})})
                return

            if path in ("/api/ages/edit", "/api/ages/add", "/api/ages/remove", "/api/ages/entry"):
                ms = pack_data.milestones
                try:
                    if path == "/api/ages/edit":
                        oa = body.get("opens_after")
                        edit_age(ms, str(body.get("age", "")), name=body.get("name"), meaning=body.get("meaning"),
                                 opens_after=int(oa) if oa is not None else None)
                    elif path == "/api/ages/add":
                        add_age(ms, body.get("after"), str(body.get("name", "")))
                    elif path == "/api/ages/remove":
                        remove_age(ms, str(body.get("age", "")))
                    else:
                        item = str(body.get("item", ""))
                        if not body.get("remove") and item not in pack_data.items:
                            raise MoveError(f"{item} is not an item in this pack")
                        set_entry(ms, str(body.get("age", "")), item, str(body.get("path", "")),
                                  kind=str(body.get("kind", "gate")), remove=bool(body.get("remove")))
                except (MoveError, ValueError, TypeError) as e:
                    self.send_error_json(str(e), 400)
                    return
                pack_data.index_ages()
                pack_data.save_milestones()
                self.send_json({"ok": True})
                return

            if path == "/api/tiers/reset":
                pack_data.reset_milestones()
                self.send_json({"ok": True})
                return

            if path == "/api/recipe/kubejs":   # the builder's preview: the exact line the export will write
                recipe = body.get("recipe")
                err = validate_recipe(recipe)
                rid = body.get("id") or "packforge:new_recipe"
                self.send_json({"error": err} if err else
                               {"script": packexport.render_script({rid: {"op": "add", "recipe": recipe}})})
                return

            if path == "/api/recipe/check":    # the builder asks before saving: loops and inputs nothing gives
                rid = body.get("id")
                self.send_json(pack_data.check_recipe(body.get("recipe"), rid if isinstance(rid, str) else None))
                return

            if path in ("/api/recipe/save", "/api/recipe/add", "/api/recipe/delete", "/api/recipe/revert"):
                rid = body.get("id")
                layers_before = dict(pack_data.item_to_layer)
                if path == "/api/recipe/add":
                    rid, err = pack_data.add_recipe(body.get("recipe"))
                elif path == "/api/recipe/save":
                    err = pack_data.save_recipe(rid, body.get("recipe"))
                elif path == "/api/recipe/delete":
                    err = pack_data.delete_recipe(rid)
                else:
                    err = pack_data.revert_recipe(rid)
                if err:
                    self.send_error_json(err, 400)
                else:
                    self.send_json({"ok": True, "id": rid, "impact": pack_data.layer_impact(layers_before)})
                return

            if path in ("/api/tags/add", "/api/tags/remove", "/api/tags/revert"):
                tag = body.get("tag")
                if path == "/api/tags/add":
                    reply, err = pack_data.tag_add(tag, body.get("items"))
                elif path == "/api/tags/remove":
                    reply, err = pack_data.tag_remove(tag, body.get("items"))
                else:
                    reply, err = pack_data.tag_revert(tag)
                if err:
                    self.send_error_json(err, 400)
                else:
                    self.send_json(reply)
                return

            if path.startswith("/api/export/"):
                try:
                    self.send_json(pack_data.export_action(path[len("/api/export/"):], body))
                except packexport.ExportError as e:
                    self.send_error_json(str(e), 400)
                return

            if path == "/api/craft":
                grid = body.get("grid", [None] * 9)  # 9 slots, item IDs or None
                result = pack_data.match_craft(grid)
                self.send_json(result or {"result": None})
                return

            self.send_empty(404)

    return Handler


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Pack Forge local web GUI")
    ap.add_argument("--pack", default=None, help="Pack to open first (default: liminal, else the first found)")
    ap.add_argument("--port", type=int, default=7420, help="Port (default: 7420)")
    ap.add_argument("--config", default=None, metavar="PATH",
                    help="packforge.toml (default: $PACKFORGE_CONFIG, ./packforge.toml, ~/.config/packforge/)")
    ap.add_argument("--verdant-root", default=None, metavar="PATH",
                    help="Skip packforge.toml and discover packs in this cp-verdant checkout "
                         "(env CP_VERDANT_ROOT is used when there is no config)")
    args = ap.parse_args()

    try:
        reg = load_registry(args.config, Path(args.verdant_root).expanduser().resolve()
                            if args.verdant_root else None)
    except RegistryError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    if not reg.packs:
        print("ERROR: no packs found. Create packforge.toml (see packforge.toml.example) or set "
              "CP_VERDANT_ROOT to a cp-verdant checkout.", file=sys.stderr)
        sys.exit(1)

    names = [p.name for p in reg.packs]
    last = next((p.workspace_dir.parent / ".last_pack" for p in reg.packs), None)
    remembered = last.read_text().strip() if last and last.exists() else ""
    wanted = args.pack or (remembered if remembered in names else "liminal" if "liminal" in names else names[0])
    try:
        state = ServerState(reg, wanted)
    except (RegistryError, FileNotFoundError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    data = state.current
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(state))
    server.daemon_threads = True
    start_warmup(state)
    url = f"http://localhost:{args.port}"
    tex_count = sum(1 for _ in data.textures_dir.rglob("*.png")) if data.textures_dir.is_dir() else 0
    print(f"\nPack Forge running at {url}")
    print(f"  Pack: {data.meta.get('pack', wanted)} ({wanted}); registry: {reg.source}")
    print(f"  Items: {len(data.items):,}  Recipes: {len(data.recipes):,}  "
          f"Names: {len(data.names):,}" + ("" if data.names else " — run 'python3 -m registry names'"))
    print(f"  Textures: {tex_count:,}" + (" — run 'make textures' to populate" if not tex_count else ""))
    print(f"  Packs available: {', '.join(names)}")
    print(f"  Press Ctrl+C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
