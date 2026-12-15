from __future__ import annotations

import json
from pathlib import Path

OPS = ("replace", "add", "delete")
CRAFTING = ("crafting_shaped", "crafting_shapeless")
COOKING = ("smelting", "blasting", "smoking", "campfire_cooking")   # one input, one result, a cook time and experience
SIEVES = ("sieve", "compressed_sieve")                              # Ex Deorum: block + mesh -> one drop, with an amount
EDITABLE = CRAFTING + COOKING + SIEVES                              # bare type names the builder can edit


def _bare(rtype: str) -> str:
    return rtype.split(":")[-1]


def _ingredient_error(ing, where: str) -> str | None:
    if not isinstance(ing, dict) or ("item" in ing) == ("tag" in ing):
        return f"{where}: an ingredient needs exactly one of item or tag"
    v = ing.get("item", ing.get("tag"))
    if not isinstance(v, str) or ":" not in v:
        return f"{where}: '{v}' is not a namespaced id"
    return None


def _whole(v, lo: int, hi: int) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _number(v, lo: float, hi: float) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi


def _amount_error(a) -> str | None:
    """A sieve drop's amount: a vanilla number provider (constant, binomial or uniform)."""
    if a is None:
        return None
    if not isinstance(a, dict):
        return "result_amount must be an object"
    kind = _bare(str(a.get("type", "")))
    if kind == "constant":
        return None if _number(a.get("value"), 0, 64) else "a fixed amount must be from 0 to 64"
    if kind == "binomial":
        if not _whole(a.get("n"), 1, 64):
            return "rolls must be a whole number from 1 to 64"
        return None if _number(a.get("p"), 0, 1) else "chance must be from 0 to 1"
    if kind == "uniform":
        lo, hi = a.get("min"), a.get("max")
        return None if _number(lo, 0, 64) and _number(hi, 0, 64) and lo <= hi else "a range needs min <= max, both 0 to 64"
    return f"unknown amount type '{a.get('type')}'"


def validate_recipe(recipe) -> str | None:
    """None when the recipe is something the editor may store; otherwise the reason."""
    if not isinstance(recipe, dict):
        return "recipe must be an object"
    rtype = _bare(str(recipe.get("type", "")))
    if rtype not in EDITABLE:
        return f"only crafting, furnace and sieve recipes can be edited (got '{recipe.get('type')}')"
    result = recipe.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("id"), str) or ":" not in result["id"]:
        return "result needs an id"
    if not _whole(result.get("count", 1), 1, 99):
        return "result count must be a whole number from 1 to 99"
    if rtype in COOKING:
        if (e := _ingredient_error(recipe.get("ingredient"), "input")):
            return e
        if not _whole(recipe.get("cookingtime", 200), 1, 72000):
            return "cooking time must be a whole number of ticks from 1 to 72000"
        if not _number(recipe.get("experience", 0), 0, 1000):
            return "experience must be a number from 0 to 1000"
        return None
    if rtype in SIEVES:
        if (e := _ingredient_error(recipe.get("ingredient"), "block")):
            return e
        mesh = recipe.get("mesh")
        if not isinstance(mesh, dict) or "item" not in mesh or (e := _ingredient_error(mesh, "mesh")):
            return e or "mesh: a sieve needs a mesh item"
        return _amount_error(recipe.get("result_amount"))
    if rtype == "crafting_shapeless":
        ings = recipe.get("ingredients")
        if not isinstance(ings, list) or not 1 <= len(ings) <= 9:
            return "shapeless recipes need 1 to 9 ingredients"
        for i, ing in enumerate(ings):
            if (e := _ingredient_error(ing, f"ingredient {i + 1}")):
                return e
        return None
    pattern, key = recipe.get("pattern"), recipe.get("key")
    if not isinstance(pattern, list) or not 1 <= len(pattern) <= 3 or not all(isinstance(r, str) for r in pattern):
        return "shaped recipes need a pattern of 1 to 3 rows"
    if len({len(r) for r in pattern}) != 1 or not 1 <= len(pattern[0]) <= 3:
        return "pattern rows must all be the same width, 1 to 3"
    if not isinstance(key, dict):
        return "shaped recipes need a key"
    used = {c for r in pattern for c in r if c != " "}
    if not used:
        return "the pattern is empty"
    if used != set(key):
        return f"pattern and key disagree (pattern uses {sorted(used)}, key defines {sorted(key)})"
    for k, ing in key.items():
        if (e := _ingredient_error(ing, f"key '{k}'")):
            return e
    return None


def new_recipe_id(item_id: str, existing) -> str:
    ns, _, path = item_id.partition(":")
    base = f"packforge:{ns}_{path.replace('/', '_')}"
    rid, n = base, 1
    while rid in existing:
        n += 1
        rid = f"{base}_{n}"
    return rid


class EditStore:
    def __init__(self, path: Path):
        self.path = path
        self.recipes: dict[str, dict] = {}
        if path.is_file():
            data = json.loads(path.read_text())
            self.recipes = data.get("recipes", {})

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "recipes": self.recipes}, indent=2, sort_keys=True) + "\n")
        tmp.replace(self.path)

    def op(self, recipe_id: str) -> str | None:
        e = self.recipes.get(recipe_id)
        return e["op"] if e else None

    def set(self, recipe_id: str, op: str, recipe: dict | None = None) -> None:
        assert op in OPS
        self.recipes[recipe_id] = {"op": op, **({"recipe": recipe} if recipe is not None else {})}

    def revert(self, recipe_id: str) -> bool:
        return self.recipes.pop(recipe_id, None) is not None

    def apply(self, recipes: dict[str, dict]) -> None:
        """Mutate a recipes dict (id -> recipe) in place."""
        for rid, e in self.recipes.items():
            if e["op"] == "delete":
                recipes.pop(rid, None)
            else:
                recipes[rid] = e["recipe"]
