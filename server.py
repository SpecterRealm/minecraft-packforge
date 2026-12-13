"""Pack Forge local web GUI server.

Usage:
    python3 server.py [--pack liminal] [--port 7420] [--verdant-root PATH]

Reads capture data and milestones from a minecraft-modpack-cp-verdant checkout.
Default location: ~/Projects/specterrealm/minecraft-modpack-cp-verdant
Override: --verdant-root PATH  or  CP_VERDANT_ROOT=PATH env var
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

BRAND_DIR = Path(__file__).resolve().parent / "brand"
STATIC_DIR = Path(__file__).resolve().parent / "static"

_DEFAULT_VERDANT_ROOT = Path.home() / "Projects" / "specterrealm" / "minecraft-modpack-cp-verdant"

# ---------------------------------------------------------------------------
# Data model (loaded once on startup)
# ---------------------------------------------------------------------------

class PackData:
    def __init__(self, pack: str, verdant_root: Path):
        self.pack = pack
        self.verdant_root = verdant_root
        self.textures_dir = verdant_root / "packs" / pack / "capture" / "textures"

        capture_path = verdant_root / "packs" / pack / "capture" / "current.json"
        if not capture_path.exists():
            print(f"ERROR: capture not found at {capture_path}", file=sys.stderr)
            print(f"To create it:", file=sys.stderr)
            print(f"  make capture-install PACK={pack}  (in cp-verdant repo)", file=sys.stderr)
            print(f"  (open the game and a throwaway world)", file=sys.stderr)
            print(f"  make capture-finish PACK={pack}", file=sys.stderr)
            sys.exit(1)

        print(f"Loading {capture_path} ...", end=" ", flush=True)
        with open(capture_path) as f:
            snap = json.load(f)
        print("done.")

        self.meta = snap.get("meta", {})
        self.items: dict[str, dict] = snap.get("items", {})
        self.recipes: dict[str, dict] = snap.get("recipes", {})
        self.tags: dict[str, Any] = snap.get("tags", {})
        self.sources: dict[str, Any] = snap.get("sources", {})

        milestones_path = self.milestones_path()
        self.milestones: dict = {}
        if milestones_path.exists():
            with open(milestones_path) as f:
                self.milestones = json.load(f)

        violations_path = verdant_root / "packs" / pack / "capture" / "tier-violations.json"
        self.violations: dict = {}
        if violations_path.exists():
            with open(violations_path) as f:
                self.violations = json.load(f)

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

        for recipe_id, recipe in self.recipes.items():
            result_id = _recipe_result_id(recipe)
            if result_id:
                self.recipes_by_result[result_id].append(recipe_id)
            for ing_id in _recipe_ingredient_ids(recipe, item_tags):
                self.recipes_using_item[ing_id].append(recipe_id)

        # Build display-name search tokens for every item
        # {id_lower: id, name_lower: id, mod_lower: id}
        self._search_tokens: list[tuple[str, str, str, str]] = []
        for item_id in self.items:
            mod, name = _display_name(item_id)
            tok = f"{item_id.lower()} {name.lower()} {mod.lower()}"
            self._search_tokens.append((item_id, mod, name, tok))

    # -----------------------------------------------------------------------
    # Provisional layering (BFS; no tool-level logic; CP-642 not merged)
    # -----------------------------------------------------------------------

    def _compute_layers(self):
        """Simple recipe-reachability BFS. Marks as provisional."""
        reachable: set[str] = set()

        # Layer 0: items obtainable from block loot (hand-mineable blocks only).
        block_sources = self.sources.get("block", {})
        for _block_id, loot_table in block_sources.items():
            for item_id in _loot_items(loot_table):
                if item_id in self.items:
                    reachable.add(item_id)

        self.layers: list[list[str]] = [sorted(reachable)]
        item_to_layer: dict[str, int] = {item_id: 0 for item_id in reachable}

        for _iteration in range(40):
            newly_reachable: set[str] = set()
            for item_id in self.items:
                if item_id in reachable:
                    continue
                for recipe_id in self.recipes_by_result.get(item_id, []):
                    recipe = self.recipes[recipe_id]
                    item_tags = self.tags.get("item", {})
                    if _recipe_satisfiable(recipe, reachable, item_tags):
                        newly_reachable.add(item_id)
                        break
            if not newly_reachable:
                break
            reachable |= newly_reachable
            layer_num = len(self.layers)
            self.layers.append(sorted(newly_reachable))
            for item_id in newly_reachable:
                item_to_layer[item_id] = layer_num

        self.item_to_layer: dict[str, int] = item_to_layer

        self.layer_to_tier: dict[int, str] = {}
        cuts = self.milestones.get("cuts", [])
        for cut in cuts:
            tier_id = cut.get("tier") or cut.get("id")
            start_layer = cut.get("layer", 0)
            if tier_id and isinstance(start_layer, int):
                self.layer_to_tier[start_layer] = tier_id

        self.item_to_tier: dict[str, str] = {}
        for tier in self.milestones.get("tiers", []):
            tier_id = tier.get("id")
            if not tier_id:
                continue
            for entry in tier.get("shared", []):
                item_id = entry.get("item") if isinstance(entry, dict) else entry
                if item_id:
                    self.item_to_tier[item_id] = tier_id
            for cell_entries in tier.get("cells", {}).values():
                for entry in cell_entries:
                    item_id = entry.get("item") if isinstance(entry, dict) else entry
                    if item_id:
                        self.item_to_tier[item_id] = tier_id

    # -----------------------------------------------------------------------
    # API helpers
    # -----------------------------------------------------------------------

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
        mod, name = _display_name(item_id)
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

    def get_item_detail(self, item_id: str) -> dict | None:
        if item_id not in self.items:
            return None
        summary = self._item_summary(item_id)
        summary["tags"] = self.item_to_tags.get(item_id, [])[:30]

        made_by = []
        for recipe_id in self.recipes_by_result.get(item_id, [])[:20]:
            made_by.append(_recipe_summary(recipe_id, self.recipes[recipe_id]))
        summary["made_by"] = made_by

        used_in_ids = self.recipes_using_item.get(item_id, [])[:50]
        used_in = []
        for recipe_id in used_in_ids:
            recipe = self.recipes[recipe_id]
            used_in.append(_recipe_summary(recipe_id, recipe))
        summary["used_in"] = used_in
        return summary

    def get_recipe_tree(self, item_id: str, max_depth: int) -> dict:
        item_tags = self.tags.get("item", {})
        visited: set[str] = set()

        def expand(iid: str, depth: int) -> dict:
            _, name = _display_name(iid)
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

    def get_tier_board(self) -> dict:
        tiers = self.milestones.get("tiers", [])

        columns: list[dict] = []

        for tier in tiers:
            tier_id = tier.get("id")
            col_items: list[dict] = []
            seen = set()

            def add_item(iid: str, pinned: bool = False, kind: str = "gate"):
                if iid in seen or iid not in self.items:
                    return
                seen.add(iid)
                _, name = _display_name(iid)
                item = self.items[iid]
                col_items.append({
                    "id": iid,
                    "name": name,
                    "mod": _mod_display(item.get("mod") or iid.split(":")[0]),
                    "layer": self.item_to_layer.get(iid),
                    "tier": tier_id,
                    "pinned": pinned,
                    "kind": kind,
                })

            for entry in tier.get("shared", []):
                iid = entry.get("item") if isinstance(entry, dict) else entry
                kind = entry.get("kind", "gate") if isinstance(entry, dict) else "gate"
                if iid:
                    add_item(iid, pinned=True, kind=kind)
            for lane_entries in tier.get("cells", {}).values():
                for entry in lane_entries:
                    iid = entry.get("item") if isinstance(entry, dict) else entry
                    kind = entry.get("kind", "gate") if isinstance(entry, dict) else "gate"
                    if iid:
                        add_item(iid, pinned=True, kind=kind)

            columns.append({
                "id": tier_id,
                "name": tier.get("name", tier_id),
                "items": col_items,
            })

        return {
            "columns": columns,
            "provisional": True,
            "note": "Tier assignments from milestones.json gate items. CP-642 (layer engine) not merged; layer numbers are a provisional BFS approximation.",
            "layer_count": len(self.layers),
        }

    def milestones_path(self) -> Path:
        """packs/<pack>/milestones/<pack>.json in cp-verdant (PF-4); the old tools/cp-analysis/milestones/
        path is read while a checkout still has it there."""
        new = self.verdant_root / "packs" / self.pack / "milestones" / f"{self.pack}.json"
        old = self.verdant_root / "tools" / "cp-analysis" / "milestones" / f"{self.pack}.json"
        return old if old.exists() and not new.exists() else new

    def save_milestones(self):
        milestones_path = self.milestones_path()
        with open(milestones_path, "w") as f:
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
        name = (self.items.get(item_id) or {}).get("name") or \
               item_id.split(":")[-1].replace("_", " ").title()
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


def _recipe_satisfiable(recipe: dict, reachable: set, item_tags: dict) -> bool:
    ids = _recipe_ingredient_ids(recipe, item_tags)
    if not ids:
        return False
    return all(iid in reachable for iid in ids)


def _recipe_summary(recipe_id: str, recipe: dict) -> dict:
    result_id = _recipe_result_id(recipe)
    _, result_name = _display_name(result_id or "?")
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


def make_handler(pack_data: PackData):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass  # quiet

        def send_json(self, data, status=200):
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def send_error_json(self, msg, status=400):
            self.send_json({"error": msg}, status)

        def serve_file(self, path: Path):
            if not path.exists():
                self.send_response(404)
                self.end_headers()
                return
            suffix = path.suffix.lower()
            mime = MIME.get(suffix, "application/octet-stream")
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            def qs1(k, default=""):
                v = qs.get(k, [default])
                return v[0] if v else default

            if path in ("/", "/index.html"):
                self.serve_file(STATIC_DIR / "index.html")
                return

            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                self.serve_file(STATIC_DIR / rel)
                return

            if path.startswith("/brand/"):
                rel = path[len("/brand/"):]
                self.serve_file(BRAND_DIR / rel)
                return

            if path.startswith("/textures/"):
                rel = path[len("/textures/"):]
                self.serve_file(pack_data.textures_dir / rel)
                return

            if path == "/api/meta":
                self.send_json({
                    "pack": pack_data.pack,
                    "pack_display": pack_data.meta.get("pack", pack_data.pack),
                    "minecraft": pack_data.meta.get("minecraft", "?"),
                    "date": pack_data.meta.get("date", "?"),
                    "item_count": len(pack_data.items),
                    "recipe_count": len(pack_data.recipes),
                    "layer_count": len(pack_data.layers),
                    "tier_count": len(pack_data.milestones.get("tiers", [])),
                })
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
                detail = pack_data.get_item_detail(item_id)
                if detail is None:
                    self.send_error_json(f"Item not found: {item_id}", 404)
                    return
                self.send_json(detail)
                return

            if path.startswith("/api/recipe/") and not path.startswith("/api/recipe-tree/"):
                recipe_id = urllib.parse.unquote(path[len("/api/recipe/"):])
                recipe = pack_data.recipes.get(recipe_id)
                if recipe is None:
                    self.send_error_json(f"Recipe not found: {recipe_id}", 404)
                    return
                self.send_json({"id": recipe_id, **recipe})
                return

            if path.startswith("/api/recipe-tree/"):
                item_id = urllib.parse.unquote(path[len("/api/recipe-tree/"):])
                depth = min(int(qs1("depth", "4")), 6)
                tree = pack_data.get_recipe_tree(item_id, depth)
                self.send_json(tree)
                return

            if path == "/api/tiers":
                self.send_json(pack_data.get_tier_board())
                return

            if path == "/api/violations":
                self.send_json(pack_data.violations)
                return

            if path == "/api/tags":
                item_tags = pack_data.tags.get("item", {})
                result = sorted(
                    [{"id": tag, "count": len(items)} for tag, items in item_tags.items()],
                    key=lambda x: (-x["count"], x["id"]),
                )
                self.send_json({"tags": result})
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

            self.send_response(404)
            self.end_headers()

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length)) if length else {}

            if path == "/api/tiers/move":
                item_id = body.get("item")
                tier_id = body.get("tier")
                if not item_id or not tier_id:
                    self.send_error_json("item and tier required")
                    return
                tiers = pack_data.milestones.get("tiers", [])
                for tier in tiers:
                    tier.setdefault("overrides", [])
                    tier["overrides"] = [o for o in tier["overrides"]
                                         if o.get("item") != item_id]
                target_tier = next((t for t in tiers if t.get("id") == tier_id), None)
                if target_tier is None:
                    self.send_error_json(f"Tier {tier_id} not found", 404)
                    return
                target_tier.setdefault("overrides", []).append({
                    "item": item_id,
                    "kind": "override",
                })
                pack_data.item_to_tier[item_id] = tier_id
                pack_data.save_milestones()
                self.send_json({"ok": True, "item": item_id, "tier": tier_id})
                return

            if path == "/api/craft":
                grid = body.get("grid", [None] * 9)  # 9 slots, item IDs or None
                result = pack_data.match_craft(grid)
                self.send_json(result or {"result": None})
                return

            self.send_response(404)
            self.end_headers()

    return Handler


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Pack Forge local web GUI")
    ap.add_argument("--pack", default="liminal", help="Pack name (default: liminal)")
    ap.add_argument("--port", type=int, default=7420, help="Port (default: 7420)")
    ap.add_argument(
        "--verdant-root",
        default=os.environ.get("CP_VERDANT_ROOT", str(_DEFAULT_VERDANT_ROOT)),
        metavar="PATH",
        help="Path to minecraft-modpack-cp-verdant checkout "
             "(default: ~/Projects/specterrealm/minecraft-modpack-cp-verdant; "
             "env: CP_VERDANT_ROOT)",
    )
    args = ap.parse_args()

    verdant_root = Path(args.verdant_root).expanduser().resolve()
    if not verdant_root.is_dir():
        print(f"ERROR: verdant root not found: {verdant_root}", file=sys.stderr)
        print("Set --verdant-root or CP_VERDANT_ROOT to the cp-verdant checkout path.",
              file=sys.stderr)
        sys.exit(1)

    data = PackData(args.pack, verdant_root)
    handler = make_handler(data)
    server = HTTPServer(("127.0.0.1", args.port), handler)
    url = f"http://localhost:{args.port}"
    tex_count = sum(1 for _ in data.textures_dir.rglob("*.png")) if data.textures_dir.is_dir() else 0
    print(f"\nPack Forge running at {url}")
    print(f"  Pack: {data.meta.get('pack', args.pack)} ({args.pack})")
    print(f"  Items: {len(data.items):,}  Recipes: {len(data.recipes):,}")
    print(f"  Textures: {tex_count:,}" + (" — run 'make textures' to populate" if not tex_count else ""))
    print(f"  cp-verdant: {verdant_root}")
    print(f"  Press Ctrl+C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
