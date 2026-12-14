"""Which machine (station) each recipe type needs, so an item made in a machine is no shallower than the machine.

Sources, in order: your own file; what JEI reported (``capture/mod/jei.json`` from the game mod); the hand-edited ``analysis/stations.json`` (shared with the layer engine), a pack's own
``workspace/<pack>/stations.json`` (same format, wins), then a guess from the item list: a recipe type ``mod:crusher``
is made in the item ``mod:crusher`` or ``mod:*_crusher`` (``modern_industrialization:bronze_crusher``) or
``mod:crusher_machine``. Vanilla and bare types (crafting, smelting) need no station: they would add one to everything.
A type nobody could map stays free and is listed in ``report`` so it can be mapped by hand.
"""
from __future__ import annotations

import fnmatch
import json
from pathlib import Path
from typing import Any

SHARED = Path(__file__).resolve().parent.parent / "analysis" / "stations.json"


def _load(path: Path | None) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("recipe_types", {}) if path else {}
    except (OSError, ValueError):
        return {}


def load_jei(path: Path | None, items: set) -> dict[str, list]:
    """{recipe type: [machine items]} from the game mod's jei.json: each category's catalysts that are items of this pack."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8")).get("data", {}) if path else {}
    except (OSError, ValueError):
        return {}
    out: dict[str, list] = {}
    for c in data.get("categories", []):
        cats = [x for x in c.get("catalysts", []) if x in items]
        if cats and c.get("uid"):
            out[c["uid"]] = cats
    return out


def write_pack_table(path: Path, table: dict) -> None:
    """Save a pack's own recipe-type table, keeping any other keys the file has."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data["recipe_types"] = table
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


def is_free(rtype: str) -> bool:
    ns, _, name = rtype.rpartition(":")
    return ns in ("", "minecraft") or name in ("crafting_shaped", "crafting_shapeless")


class StationMap:
    def __init__(self, items: set, item_tags: dict, pack_file: Path | None = None, shared: Path | None = SHARED,
                 jei_file: Path | None = None):
        self.items = sorted(items)
        self.item_tags = item_tags
        self.shared, self.pack = _load(shared), _load(pack_file)
        self.jei = load_jei(jei_file, set(items))
        self.table = {**self.shared, **self.jei, **self.pack}
        self.guessed: dict[str, list[str]] = {}
        self._cache: dict[str, list[list[str]]] = {}

    def _members(self, spec: str) -> list[str]:
        if spec.startswith("#"):
            return list(self.item_tags.get(spec[1:], []))
        if "*" in spec:
            return fnmatch.filter(self.items, spec)
        return [spec] if spec in self.items else []

    def _guess(self, rtype: str) -> list[str]:
        ns, _, name = rtype.rpartition(":")
        for pat in (f"{ns}:{name}", f"{ns}:*_{name}", f"{ns}:{name}_machine", f"{ns}:{name}_block"):
            found = self._members(pat)
            if found:
                self.guessed[rtype] = found
                return found
        return []

    def slots(self, rtype: str) -> list[list[str]]:
        """Extra ingredient slots for a recipe of this type: each a list of items, any one of which will do."""
        if rtype not in self._cache:
            out: list[list[str]] = []
            alts: list[Any] = self.table.get(rtype) or []
            if is_free(rtype) or (rtype in self.table and not alts):
                pass
            elif alts:
                if len(alts) == 1 and isinstance(alts[0], list):          # all of these are needed
                    out = [self._members_any(p) for p in alts[0]]
                else:
                    out = [sorted({m for a in alts for p in (a if isinstance(a, list) else [a]) for m in self._members(p)})]
            else:
                g = self._guess(rtype)
                out = [g] if g else []
            self._cache[rtype] = [x for x in out if x]      # a machine we cannot find in this pack adds no requirement
        return self._cache[rtype]

    def describe(self, rtype: str) -> tuple[str, list]:
        """(where the answer comes from, the stations as written): source is pack, shared, free, guess or none."""
        if rtype in self.pack:
            return "pack", self.pack[rtype]
        if is_free(rtype):
            return "free", []
        if rtype in self.jei:
            return "jei", self.jei[rtype]
        if rtype in self.shared:
            return "shared", self.shared[rtype]
        self.slots(rtype)
        if rtype in self.guessed:
            return "guess", self.guessed[rtype]
        return "none", []

    def _members_any(self, spec: str) -> list[str]:
        return self._members(spec)

    def report(self, counts: dict[str, int]) -> list[tuple[str, int]]:
        """Types with no station (neither mapped nor guessed), most recipes first."""
        out = [(t, n) for t, n in counts.items() if not is_free(t) and not self.slots(t)]
        return sorted(out, key=lambda x: -x[1])
