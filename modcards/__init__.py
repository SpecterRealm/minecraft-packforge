"""Mod cards: what each mod is, what it needs, what needs it, and what the pack would lose without it.

Pure functions over data the server already has, so they can be tested without a pack."""
from __future__ import annotations

PLATFORM = {"minecraft", "neoforge", "forge", "java", "fml"}


def requires(mods: list[dict]) -> dict[str, set[str]]:
    """{mod: installed mods it requires} from the captured mod list (required dependencies only)."""
    ids = {m["id"] for m in mods}
    return {m["id"]: {d["id"] for d in m.get("dependencies", []) if str(d.get("type", "")).upper() == "REQUIRED"
                      and d["id"] in ids and d["id"] not in PLATFORM and d["id"] != m["id"]} for m in mods}


def needed_by(req: dict[str, set[str]]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {m: set() for m in req}
    for m, deps in req.items():
        for d in deps:
            out.setdefault(d, set()).add(m)
    return out


def cascade(mod: str, users: dict[str, set[str]]) -> set[str]:
    """The mod and every mod that would stop working without it (its dependents, and theirs)."""
    seen, todo = set(), [mod]
    while todo:
        m = todo.pop()
        if m in seen:
            continue
        seen.add(m)
        todo.extend(users.get(m, ()))
    return seen


ROLE_WEIGHT = {"pillar": 10, "mod": 3, "add-on": 1, "library": 1}


def roles(req: dict[str, set[str]], items: dict[str, int], quests: dict[str, int]) -> dict[str, str]:
    """{mod: pillar | mod | add-on | library}: how much the pack leans on it, for weighing what a move would lose.
    library: adds under 10 items (a guide book at most; it counts through the mods that need it). add-on: needs a mod
    that adds more items than it. pillar: 3+ mods with items build on it, 10+ quest items, or 150+ items that the
    quests use at all (a big block set nobody's quests touch is decoration, not a pillar). Everything else is a mod."""
    users = needed_by(req)
    out = {}
    for m in req:
        n = items.get(m, 0)
        if n < 10:
            out[m] = "library"
        elif any(items.get(d, 0) > n for d in req[m]):
            out[m] = "add-on"
        elif (quests.get(m, 0) >= 10 or (n >= 150 and quests.get(m, 0) >= 3)
              or sum(1 for u in users.get(m, ()) if items.get(u, 0) >= 10) >= 3):
            out[m] = "pillar"
        else:
            out[m] = "mod"
    return out


def slots(recipe: dict, item_tags: dict) -> list[list[str]]:
    """Each item ingredient of a recipe as the list of items that can fill it (a tag expands to its members)."""
    out: list[list[str]] = []

    def add(slot):
        if isinstance(slot, str):
            out.append([slot])
        elif isinstance(slot, dict):
            if "item" in slot:
                out.append([slot["item"]])
            elif "tag" in slot:
                out.append(list(item_tags.get(slot["tag"], [])) or [])
        elif isinstance(slot, list):
            alts: list[str] = []
            for s in slot:
                if isinstance(s, dict) and "item" in s:
                    alts.append(s["item"])
                elif isinstance(s, dict) and "tag" in s:
                    alts.extend(item_tags.get(s["tag"], []))
                elif isinstance(s, str):
                    alts.append(s)
            out.append(alts)

    for s in (recipe.get("key") or {}).values():
        add(s)
    for s in recipe.get("ingredients") or []:
        add(s)
    if recipe.get("ingredient"):
        add(recipe["ingredient"])
    return out


def result_id(recipe: dict) -> str | None:
    r = recipe.get("result")
    if isinstance(r, str):
        return r
    if isinstance(r, dict):
        return r.get("id") or r.get("item")
    return None


def lose(removed: set[str], items: dict, recipes: dict, item_tags: dict, loot_items: set, quest_items: dict, sample: int = 10) -> dict:
    """What disappears if every mod in ``removed`` goes.

    items lost: items of those mods. recipes_broken: recipes of other mods with an ingredient slot that only those mods' items can fill.
    stranded: items of the remaining mods that have recipes, all of which are now broken, and that no loot table drops.
    quests: quests with a task or reward item from those mods."""
    gone = {i for i, v in items.items() if v.get("mod") in removed}
    broken: set[str] = set()
    for rid, rec in recipes.items():
        if rid.split(":", 1)[0] in removed:
            broken.add(rid)
            continue
        for alts in slots(rec, item_tags):
            if alts and all(a in gone for a in alts):
                broken.add(rid)
                break
    by_result: dict[str, list[str]] = {}
    for rid, rec in recipes.items():
        r = result_id(rec)
        if r:
            by_result.setdefault(r, []).append(rid)
    stranded = sorted(i for i, rids in by_result.items()
                      if i in items and i not in gone and i not in loot_items and all(r in broken for r in rids))
    quests = {}
    for it in gone:
        for q in quest_items.get(it, ()):
            quests[q["id"]] = q
    own_recipes = sum(1 for rid in broken if rid.split(":", 1)[0] in removed)
    return {"items": len(gone), "recipes_own": own_recipes, "recipes_broken": len(broken) - own_recipes, "stranded": len(stranded),
            "stranded_sample": stranded[:sample], "quests": len(quests), "quests_sample": list(quests.values())[:sample],
            "mods": sorted(removed)}
