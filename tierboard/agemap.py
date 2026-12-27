"""The ages map: every quest chapter placed in an age and on a path, and the lines between them.

Nothing here is placed by hand. A chapter's age is worked out from two things:

* the items its quests ask for: each item has an age (the earliest age it can be made in, given the age opener
  items), and the chapter sits in the latest of them;
* the chapters it needs (its quests depend on quests in them): it can't sit before any of those.

Its lines come from the quest book: chapter A needs chapter B when a quest in A depends on a quest in B. The rule on
those lines (all of them, any one, N of them) is the quest book's own, read from the quest that carries them.

A path is a lane of the milestones file; a lane lists its chapters by file name pattern (``chapters``). A chapter
no lane lists is on the main path.
"""
from __future__ import annotations

import fnmatch


def _path_of(filename: str, lanes: list[dict]) -> str:
    for ln in lanes:
        if any(fnmatch.fnmatchcase(filename, p) for p in ln.get("chapters", [])):
            return ln["id"]
    return "main"


def _rule(quests: list[dict], home: dict, cid: str) -> dict:
    """The rule on a chapter's lines in: read from the quests that depend on other chapters.

    One quest carrying them all gives that quest's rule. Lines spread over several quests are not one rule:
    each quest opens on its own, so the chapter is reported as ``split``.
    """
    carriers = [q for q in quests if any(home.get(d) not in (None, cid) for d in q["dependencies"])]
    if not carriers:
        return {"kind": "none"}
    if len(carriers) > 1:
        return {"kind": "split", "quests": len(carriers)}
    q = carriers[0]
    n = sum(1 for d in q["dependencies"] if home.get(d) not in (None, cid))
    if (q.get("dependency_requirement") or "all_completed").startswith("one"):
        return {"kind": "any", "of": n}
    m = q.get("min_required_dependencies") or 0
    if 0 < m < n:
        return {"kind": "min", "min": m, "of": n}
    return {"kind": "all", "of": n}


def build(ages: list[dict], lanes: list[dict], chapters: list[dict], item_age: dict[str, int],
          gates: dict[str, int] | None = None, item_gate: dict[str, str] | None = None,
          ways: dict[str, list[list[list[str]]]] | None = None) -> dict:
    """The map: ages, paths, and every chapter with its age, path, row, lines and warnings.

    ``chapters``: {id, filename, title, icon, quests: [{id, dependencies, dependency_requirement,
    min_required_dependencies, tasks: [item ids]}]}.  ``item_age``: item -> age index; an item missing from it
    can't be made at all.  ``gates``: opener item -> the age index it opens.  ``item_gate``: item -> the opener
    item that sets its age (what you must have made first).  ``ways``: item -> the ways to make it, each a list
    of stations it needs, each station a list of items any one of which will do ([] = no station); an item missing
    from it is found, not made, or made in a way nobody has mapped, and is never flagged.  A quest may also carry
    ``rewards``: items it hands the player, which count as shown.
    """
    ways = ways or {}
    gates = gates or {}
    item_gate = item_gate or {}
    home = {q["id"]: c["id"] for c in chapters for q in c["quests"]}
    byid = {c["id"]: c for c in chapters}

    needs: dict[str, list[str]] = {}
    for c in chapters:
        seen: list[str] = []
        for q in c["quests"]:
            for d in q["dependencies"]:
                src = home.get(d)
                if src and src != c["id"] and src not in seen:
                    seen.append(src)
        needs[c["id"]] = seen

    # loops: a line that closes a cycle is kept as a warning and left out of every ordering
    loops: set[tuple[str, str]] = set()
    state: dict[str, int] = {}

    def visit(n: str):
        state[n] = 1
        for m in needs[n]:
            if state.get(m) == 1:
                loops.add((m, n))
            elif m not in state:
                visit(m)
        state[n] = 2
    for c in chapters:
        if c["id"] not in state:
            visit(c["id"])

    def real_needs(cid: str) -> list[str]:
        return [d for d in needs[cid] if (d, cid) not in loops]

    # the age the items ask for, and what makes it that age
    items_at: dict[str, tuple[int, str | None]] = {}
    unreachable: dict[str, list[str]] = {}
    for c in chapters:
        best: tuple[int, str | None] = (0, None)
        bad: list[str] = []
        for q in c["quests"]:
            for it in q["tasks"]:
                a = item_age.get(it)
                if a is None:
                    if it not in bad:
                        bad.append(it)
                elif a > best[0]:
                    best = (a, it)
        items_at[c["id"]] = best
        unreachable[c["id"]] = bad

    age: dict[str, int] = {}
    why: dict[str, str] = {}

    def age_of(cid: str, stack=()) -> int:
        if cid in age:
            return age[cid]
        a, src = items_at[cid][0], "items"
        for d in real_needs(cid):
            if d not in stack:
                da = age_of(d, stack + (cid,))
                if da > a:
                    a, src = da, "needs"
        age[cid], why[cid] = a, src
        return a
    for c in chapters:
        age_of(c["id"])

    # opener: a chapter that teaches one of its age's opener items, else one that enters the age from an earlier one
    opener: dict[str, bool] = {}
    for c in chapters:
        a = age[c["id"]]
        teaches = any(gates.get(it) == a for q in c["quests"] for it in q["tasks"])
        rn = real_needs(c["id"])
        enters = all(age[d] < a for d in rn) if a > 0 else not rn
        opener[c["id"]] = teaches or enters
    for a in {age[c] for c in age}:
        mine = [c for c in age if age[c] == a]
        if any(gates.get(it) == a for c in mine for q in byid[c]["quests"] for it in q["tasks"]):
            for c in mine:   # when a chapter teaches the opener item, it alone opens the age
                opener[c] = any(gates.get(it) == a for q in byid[c]["quests"] for it in q["tasks"])

    path = {c["id"]: _path_of(c["filename"], lanes) for c in chapters}
    lane_ids = ["main"] + [ln["id"] for ln in lanes]
    lane_ix = {p: i for i, p in enumerate(lane_ids)}

    # rows inside an age: below the age's opener and below anything in the age it needs; the chapter that can
    # sit highest goes first, and on a tie the one right off its requirement; one chapter per path per row
    row: dict[str, int] = {}
    rows_total = 0
    # every age a chapter lands in, even past the defined ones (a pack with no ages yet puts everything in age 0)
    for ai in sorted(set(range(len(ages))) | set(age.values())):
        mine = [c["id"] for c in chapters if age[c["id"]] == ai]
        base = rows_total
        used: dict[int, set[int]] = {}
        left = list(mine)
        has_opener = any(opener[c] for c in mine)

        def ideal(cid: str) -> int:
            r = 0 if (opener[cid] or not has_opener) else 1
            for d in real_needs(cid):
                if d in row and age[d] == ai:
                    r = max(r, row[d] - base + 1)
            if not opener[cid]:
                for o in mine:
                    if opener[o] and o in row:
                        r = max(r, row[o] - base + 1)
            return r

        def near(cid: str) -> int:
            return max([row.get(d, -1) for d in real_needs(cid)] or [-1])
        while left:
            ready = [c for c in left if all(d not in left for d in real_needs(c))] or left
            ready.sort(key=lambda c: (ideal(c), -near(c), len(real_needs(c)), lane_ix[path[c]], byid[c]["filename"]))
            cid = ready[0]
            left.remove(cid)
            r = ideal(cid)
            while lane_ix[path[cid]] in used.get(r, set()):
                r += 1
            used.setdefault(r, set()).add(lane_ix[path[cid]])
            row[cid] = base + r
        rows_total = base + (max(used) + 1 if used else 0)

    def before(cid: str) -> set[str]:
        """Every chapter the player has finished on the way to this one (its needs, and theirs)."""
        seen, todo = set(), list(real_needs(cid))
        while todo:
            d = todo.pop()
            if d not in seen:
                seen.add(d)
                todo.extend(real_needs(d))
        return seen

    def early(cid: str) -> list[dict]:
        """Quests asking for an item whose opener item the player hasn't been taught on the way here: not in this
        chapter, nor in any chapter it needs. The quartz pickaxe before anyone has shown the player quartz."""
        prior = before(cid)
        taught = {it for d in prior | {cid} for qq in byid[d]["quests"] for it in qq["tasks"]}
        reach = max((age[d] for d in prior), default=0)
        out = []
        for qq in byid[cid]["quests"]:
            for it in qq["tasks"]:
                gate = item_gate.get(it)
                if gate and gate not in taught and item_age.get(it, 0) > 0:
                    teachers = sorted((c for c in byid if c != cid and any(gate in x["tasks"] for x in byid[c]["quests"])),
                                      key=lambda c: byid[c]["filename"])
                    out.append({"quest": qq["id"], "item": it, "item_age": item_age[it], "gate": gate,
                                "reach": reach, "teachers": teachers})
        return out

    early_of = {c["id"]: early(c["id"]) for c in chapters}

    # teach before you assign: a quest asking for an item made at a station the player hasn't been shown yet, in an
    # earlier quest (any chapter, through the quest lines) or in this one, as a task or a reward
    qdeps = {q["id"]: q["dependencies"] for c in chapters for q in c["quests"]}
    # two quests repeat when every task is the same: "sig" (from the server) names each task, items and the rest
    def sig(qq: dict) -> frozenset:
        return frozenset(qq.get("sig") or qq["tasks"])

    # what a quest shows the player: what it asks for, gives, and any item a filter task of it accepts
    shows = {q["id"]: set(q["tasks"]) | set(q.get("rewards", [])) | set(q.get("accepts", []))
             for c in chapters for q in c["quests"]}
    upstream: dict[str, set[str]] = {}

    def up(qid: str) -> set[str]:
        if qid not in upstream:
            upstream[qid] = set()                         # a loop of quests stops here
            seen, todo = set(), list(qdeps.get(qid, []))
            while todo:
                d = todo.pop()
                if d in seen or d not in qdeps:
                    continue
                seen.add(d)
                todo.extend(qdeps[d])
            upstream[qid] = seen
        return upstream[qid]

    def untaught(cid: str) -> list[dict]:
        out = []
        for qq in byid[cid]["quests"]:
            shown = set(shows[qq["id"]]).union(*(shows[u] for u in up(qq["id"])))
            for it in qq["tasks"]:
                if it not in ways:
                    continue
                best = None
                for way in ways[it]:
                    missing = [st for st in way if not shown & set(st)]
                    if best is None or (len(missing), sum(len(st[0]) for st in missing)) < \
                            (len(best), sum(len(st[0]) for st in best)):
                        best = missing
                if best:
                    out.append({"quest": qq["id"], "item": it, "stations": [st[0] for st in best],
                                "others": [len(st) - 1 for st in best]})
        return out

    def quest_view(cid: str, qq: dict) -> dict:
        """One quest as the quest page shows it: what it relies on, who shows each thing first, and what's wrong.
        Everything here is judged by the quests before it on its quest lines, in any chapter (and itself)."""
        before = up(qq["id"])
        order = sorted(before, key=lambda u: len(up(u)))
        def shown_by(items: set[str]) -> str | None:
            if items & shows[qq["id"]]:
                return qq["id"]
            return next((u for u in order if items & shows[u]), None)
        relies, problems = [], []
        for it in qq["tasks"]:
            row = {"item": it, "age": item_age.get(it), "stations": [], "gate": None}
            if it in ways:
                best = None
                for way in ways[it]:
                    got = [{"item": st[0], "others": len(st) - 1, "shown_by": shown_by(set(st))} for st in way]
                    rank = (sum(g["shown_by"] is None for g in got), sum(len(g["item"]) for g in got))   # then the plainest
                    if best is None or rank < best[0]:
                        best = (rank, got)
                best = best and best[1]
                row["stations"] = best or []
                for st in row["stations"]:
                    if st["shown_by"] is None:
                        problems.append({"kind": "untaught", "item": it, "needs": st["item"], "others": st["others"]})
            gate = item_gate.get(it)
            if gate and gate != it and item_age.get(it, 0) > 0:
                row["gate"] = {"item": gate, "shown_by": shown_by({gate})}
                if row["gate"]["shown_by"] is None:
                    teachers = sorted({home[x["id"]] for c2 in chapters for x in c2["quests"] if gate in x["tasks"]},
                                      key=lambda c: byid[c]["filename"])
                    problems.append({"kind": "early", "item": it, "needs": gate, "teachers": teachers})
            if it not in item_age:
                problems.append({"kind": "untraced", "item": it})
            relies.append(row)
        key = sig(qq)
        if qq["tasks"]:
            for h, other in by_set.get(key, []):
                if other != qq["id"]:
                    problems.append({"kind": "repeat", "items": sorted(qq["tasks"]), "quest": other, "chapter": h})
        ages_in = [item_age[it] for it in qq["tasks"] if it in item_age]
        return {"chapter": cid, "age": max(ages_in, default=0), "needs": [d for d in qq["dependencies"] if d in qdeps],
                "needed_by": [x for x, ds in qdeps.items() if qq["id"] in ds], "before": len(before),
                "relies": relies, "problems": problems}

    # one of each: chapters with the same title or mostly the same items, and quests asking for exactly the same
    # items as a quest in another chapter
    def norm(t: str) -> str:
        return " ".join(t.lower().replace("&", "and").split())

    asked = {c["id"]: {it for qq in c["quests"] for it in qq["tasks"]} for c in chapters}
    dupes: dict[str, list[str]] = {c["id"]: [] for c in chapters}
    for i, a in enumerate(chapters):
        for b in chapters[i + 1:]:
            x, y = asked[a["id"]], asked[b["id"]]
            alike = len(x) >= 3 and len(y) >= 3 and len(x & y) / len(x | y) >= 0.5
            if norm(a["title"]) == norm(b["title"]) or alike:
                dupes[a["id"]].append(b["id"])
                dupes[b["id"]].append(a["id"])
    by_set: dict[frozenset, list[tuple[str, str]]] = {}
    for c in chapters:
        for qq in c["quests"]:
            if qq["tasks"]:
                by_set.setdefault(sig(qq), []).append((c["id"], qq["id"]))
    repeats: dict[str, list[dict]] = {c["id"]: [] for c in chapters}
    for key, where in by_set.items():
        homes = sorted({h for h, _ in where})
        if len(homes) > 1:
            for h, qid in where:
                repeats[h].append({"quest": qid, "items": sorted(i.split("#")[0] for i in key if not i.startswith("~")),
                                   "also": [o for o in homes if o != h]})

    out_chapters = []
    for c in chapters:
        cid = c["id"]
        a_items, driver = items_at[cid]
        out_chapters.append({
            "id": cid, "filename": c["filename"], "title": c["title"], "icon": c.get("icon"),
            "quests": len(c["quests"]), "path": path[cid], "age": age[cid], "row": row[cid],
            "opener": opener[cid], "why": why[cid],
            # placed: its items or the chapters it needs put it in an age; otherwise it only sits in the first by default
            "placed": driver is not None or why[cid] == "needs",
            "items_age": a_items, "driver": driver,
            "needs": needs[cid], "loops": [d for d in needs[cid] if (d, cid) in loops],
            "rule": _rule(c["quests"], home, cid),
            "unreachable": unreachable[cid],
            "early": early_of[cid],
            "untaught": untaught(cid),
            "dupes": sorted(dupes[cid], key=lambda d: byid[d]["filename"]),
            "repeats": repeats[cid],
            # where to link it off: the chapters teaching the opener item behind its hardest item, when it hasn't been
            # taught on the way here
            "suggest": next((e["teachers"] for e in early_of[cid] if e["item"] == driver), []),
        })
    # a pack with no ages yet (or chapters past the last one) still gets a row band to draw them in
    top = max(age.values(), default=-1)
    ages = list(ages) + [{"id": f"age{i}", "name": "All chapters (no ages set yet)" if not ages else f"Age {i}",
                          "meaning": "Set the pack's ages to sort its chapters."} for i in range(len(ages), top + 1)]
    return {"ages": [{"id": t.get("id"), "name": t.get("name", t.get("id")), "meaning": t.get("meaning", ""),
                      # the main path sets the ages: an age it has no chapter in hasn't earned its place
                      "main": sum(1 for c in chapters if age[c["id"]] == i and path[c["id"]] == "main")}
                     for i, t in enumerate(ages)],
            "paths": [{"id": "main", "name": "Main path"}] + [
                {"id": ln["id"], "name": ln.get("name", ln["id"]), "crossover": bool(ln.get("crossover")),
                 "optional": bool(ln.get("optional"))} for ln in lanes],
            "rows": rows_total, "chapters": out_chapters,
            "loops": [{"from": a, "to": b} for a, b in sorted(loops)],
            "quests": {qq["id"]: quest_view(c["id"], qq) for c in chapters for qq in c["quests"]}}

