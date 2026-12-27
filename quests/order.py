"""The order a chapter's quests can be done in (PF-72): each quest after every quest it needs in the same chapter.

Lines into the chapter from other chapters don't hold anything back here: those quests are where the chapter is
entered. Quests on a loop of lines can't be ordered and come last, marked. Among quests that are free at the same
time, the one higher up on the page (then further left) goes first.
"""
from __future__ import annotations


def quest_order(quests: list[dict]) -> list[dict]:
    """quests: [{id, dependencies, x, y}]. Returns [{id, step, entry, loop}] in order: step is how many quests
    deep it sits on its longest line in the chapter (0 = can be started first); entry: needs a quest in another
    chapter."""
    ids = {q["id"] for q in quests}
    pos = {q["id"]: (float(q.get("y") or 0), float(q.get("x") or 0)) for q in quests}
    inside = {q["id"]: [d for d in q.get("dependencies", []) if d in ids and d != q["id"]] for q in quests}
    entry = {q["id"]: any(d not in ids for d in q.get("dependencies", [])) for q in quests}
    waiting = {i: len(set(ds)) for i, ds in inside.items()}
    opens: dict[str, list[str]] = {i: [] for i in ids}
    for i, ds in inside.items():
        for d in set(ds):
            opens[d].append(i)
    step = {i: 0 for i in ids}
    ready = sorted((i for i, n in waiting.items() if n == 0), key=lambda i: pos[i])
    out = []
    while ready:
        i = ready.pop(0)
        out.append({"id": i, "step": step[i], "entry": entry[i], "loop": False})
        for j in opens[i]:
            step[j] = max(step[j], step[i] + 1)
            waiting[j] -= 1
            if waiting[j] == 0:
                ready.append(j)
        ready.sort(key=lambda k: pos[k])
    done = {o["id"] for o in out}
    for i in sorted(ids - done, key=lambda k: pos[k]):
        out.append({"id": i, "step": step[i], "entry": entry[i], "loop": True})
    return out
