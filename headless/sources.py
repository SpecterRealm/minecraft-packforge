"""How to get an item, from the headless runs: which mods make it on their own, and which pairs make it only together."""
from __future__ import annotations

import json
from pathlib import Path

import loot as _loot


def _ids(v, out: set) -> None:
    if isinstance(v, str):
        if ":" in v and " " not in v and not v.startswith("#"):
            out.add(v)
    elif isinstance(v, dict):
        for k in ("id", "item"):
            if isinstance(v.get(k), str):
                _ids(v[k], out)
        for k in ("items", "results", "outputs"):
            if k in v:
                _ids(v[k], out)
    elif isinstance(v, list):
        for x in v:
            _ids(x, out)


def _walk(o, out: set) -> None:
    if isinstance(o, dict):
        for k, v in o.items():
            if k.lower().startswith(("result", "output", "product", "byproduct")):
                _ids(v, out)
            _walk(v, out)
    elif isinstance(o, list):
        for v in o:
            _walk(v, out)


def obtainable(run_dir: Path) -> set[str]:
    """Items a run can produce: recipe results (any key starting result, output, product or byproduct) and items in loot tables."""
    out: set[str] = set()
    try:
        recipes = json.loads((Path(run_dir) / "recipes.json").read_text(encoding="utf-8")).get("data", {}).get("recipes", {})
        for rec in recipes.values():
            _walk(rec, out)
    except (OSError, ValueError):
        pass
    try:
        tables = json.loads((Path(run_dir) / "loot.json").read_text(encoding="utf-8")).get("data", {}).get("tables", {})
        out |= {i for i in _loot.index(tables) if not i.startswith("#")}
    except (OSError, ValueError):
        pass
    return out


class Sources:
    """Reads every run once; answers for any item."""

    def __init__(self, runs_dir: Path):
        self.runs: dict[str, dict] = {}
        for d in sorted(p for p in Path(runs_dir).iterdir() if p.is_dir()):
            try:
                meta = json.loads((d / "run.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if meta.get("ok"):
                self.runs[d.name] = {"meta": meta, "items": obtainable(d)}
        self.base = self.runs.get("baseline", {"items": set()})["items"]
        self.single = {(r["meta"].get("requested") or [None])[0]: n for n, r in self.runs.items() if len(r["meta"].get("requested") or []) == 1}

    def get(self, item: str) -> dict:
        alone, together = [], []
        for name, r in self.runs.items():
            req, parts = r["meta"].get("requested") or [], r["meta"].get("parts")
            if item not in r["items"] or item in self.base:
                continue
            if len(req) == 1:
                deps = [m for m in (r["meta"].get("mods") or []) if m != req[0]]
                if any(m in self.single and item in self.runs[self.single[m]]["items"] for m in deps):
                    continue                              # a dependency already gives it: not this mod's doing
                alone.append({"run": name, "mod": req[0], "needs": deps})
            elif parts and len(parts) == 2:
                if not any(p in self.single and item in self.runs[self.single[p]]["items"] for p in parts):
                    together.append({"run": name, "mods": parts})
        alone.sort(key=lambda e: (len(e["needs"]), e["mod"]))
        return {"item": item, "owner": item.split(":", 1)[0], "base_game": item in self.base, "alone": alone, "together": together,
                "runs": len(self.runs), "tested_pairs": sum(1 for r in self.runs.values() if (r["meta"].get("parts") or [])),
                "has_data": bool(self.runs)}
