"""One ranked list of what is wrong with the pack, from data already captured. No AI: every row is a rule over the data.

Pure functions; the server gathers the inputs. Each issue: {kind, severity, title, detail, mod, count, sample, link}."""
from __future__ import annotations

SEV = {"high": 0, "medium": 1, "low": 2}


def _issue(kind, severity, title, detail, mod="", count=1, sample=None, link=None) -> dict:
    return {"kind": kind, "severity": severity, "title": title, "detail": detail, "mod": mod, "count": count,
            "sample": list(sample or [])[:6], "link": link or {}}


def recipe_failures(by_mod: dict[str, list[str]]) -> list[dict]:
    """Recipes the game itself failed to load, one issue per mod. ``by_mod``: mod -> recipe ids."""
    return [_issue("recipe_failed", "high", f"{mod}: {len(ids)} recipe{'s' if len(ids) != 1 else ''} failed to load",
                   "The game rejected these recipes at load, so they do not exist in play.", mod, len(ids), ids,
                   {"view": "issues", "q": mod}) for mod, ids in by_mod.items() if ids]


def quest_items(rows: list[dict], names: dict[str, str]) -> list[dict]:
    """Quest tasks that name an item that does not exist, or that nothing in the pack can make.

    ``rows``: {item, quest, chapter, state} with state "missing" (not in the registry) or "unmade" (no recipe route, no loot)."""
    by: dict[tuple, list[dict]] = {}
    for r in rows:
        by.setdefault((r["state"], r["item"]), []).append(r)
    out = []
    for (state, item), qs in by.items():
        label = names.get(item, item)
        where = sorted({q["quest"] for q in qs})
        if state == "missing":
            out.append(_issue("quest_item_missing", "high", f"Quest asks for {item}, which is not in the pack",
                              "A task names an item that is not registered, so the quest can never be completed.",
                              item.split(":")[0], len(qs), where, {"view": "item", "id": item}))
        else:
            out.append(_issue("quest_item_unmade", "medium", f"Quest asks for {label}, which nothing makes",
                              "No recipe route reaches it and no loot table drops it. It may come from a machine, mob or world feature the data does not describe.",
                              item.split(":")[0], len(qs), where, {"view": "item", "id": item}))
    return out


def key_conflicts(groups: list[dict], owners: dict[str, str], names: dict[str, str]) -> list[dict]:
    out = []
    for g in groups:
        mods = sorted({owners.get(i, "") or "?" for i in g["ids"]})
        key = g["key"].replace("key.keyboard.", "").replace("key.mouse.", "mouse ")
        mod = "" if g["modifier"] == "NONE" else g["modifier"].lower() + " + "
        out.append(_issue("key_conflict", "low", f"{mod}{key} is bound to {len(g['ids'])} actions",
                          "Mods: " + ", ".join(mods) + ".", mods[0] if len(mods) == 1 else "", len(g["ids"]),
                          [names.get(i, i) for i in g["ids"]], {"view": "keys", "q": g["key"]}))
    return out


def failed_starts(runs: list[dict]) -> list[dict]:
    """Mods whose test server would not start on its own."""
    out = []
    for r in runs:
        if r.get("ok") or len(r.get("mods") or []) != 1:
            continue
        mod = r["mods"][0]
        out.append(_issue("start_failed", "medium", f"{mod} does not start on a dedicated server",
                          (r.get("problem") or "").strip() + " (it may be client-only, or need a library the runner does not add)",
                          mod, 1, [], {"view": "impact", "q": mod}))
    return out


def noisy_mods(runs: list[dict], floor: int = 25) -> list[dict]:
    """Mods that log many errors when started on their own."""
    out = []
    for r in runs:
        if not r.get("ok") or len(r.get("mods") or []) != 1:
            continue
        n = (r.get("log") or {}).get("errors") or 0
        if n >= floor:
            mod = r["mods"][0]
            out.append(_issue("noisy_mod", "low", f"{mod} logs {n} errors on its own",
                              "Counted in its single-mod test run, so they come from the mod itself and not from another mod.",
                              mod, n, (r["log"].get("samples") or [])[:3], {"view": "mods", "q": mod}))
    return out


def tier_breaks(violations: list[dict]) -> list[dict]:
    return [_issue("tier_break", "high", f"Quest in {v.get('chapter')} needs {v.get('item')} earlier than the pack allows",
                   str(v.get("reason") or v.get("message") or ""), str(v.get("item", "")).split(":")[0], 1, [],
                   {"view": "quests"}) for v in violations]


def rank(issues: list[dict]) -> list[dict]:
    return sorted(issues, key=lambda i: (SEV[i["severity"]], -i["count"], i["title"]))


def summary(issues: list[dict]) -> dict:
    kinds: dict[str, int] = {}
    for i in issues:
        kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    return {"high": sum(1 for i in issues if i["severity"] == "high"), "medium": sum(1 for i in issues if i["severity"] == "medium"),
            "low": sum(1 for i in issues if i["severity"] == "low"), "kinds": kinds}
