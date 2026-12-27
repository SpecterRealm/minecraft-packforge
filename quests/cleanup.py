"""Quest clean-up (PF-69): merge a chapter into another and move quests between chapters.

The edits are two maps, kept in <workspace>/edits/quest-cleanup.json:

    merges: {chapter id: the chapter id it goes into}    every quest moves over; the chapter is dropped
    moves:  {quest id: the chapter id it goes to}

Links between quests are quest ids, so they follow a quest wherever it goes. A moved quest keeps its layout
relative to the quests moved with it, and is put below the quests already in the chapter it joins.

Two ways to apply them, kept in step:
  apply_book  on the parsed chapters (Book.chapters), for every page that shows the quest book
  apply_files on the chapter files' text, for export: each quest's text is cut out and pasted whole, so
              everything else in every file stays exactly as FTB Quests wrote it
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .snbt import _Reader, loads

GAP = 2.0   # blank space between the quests a chapter had and the ones moved in


class CleanupError(ValueError):
    pass


# ── the edits ────────────────────────────────────────────────────────────────

def load(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return {"merges": dict(d.get("merges", {})), "moves": dict(d.get("moves", {}))}


def save(path: Path, edits: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, **edits}, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def final_home(chapter: str, merges: dict) -> str:
    seen = set()
    while chapter in merges:
        if chapter in seen:
            raise CleanupError(f"chapter {chapter} is merged into itself")
        seen.add(chapter)
        chapter = merges[chapter]
    return chapter


def plan(edits: dict, home: dict[str, str]) -> tuple[dict[str, str], set[str]]:
    """({quest id: the chapter it ends up in, for every quest that leaves its chapter}, {chapters dropped}).
    home: quest id -> the chapter it is in now."""
    merges, moves = edits.get("merges", {}), edits.get("moves", {})
    for a in merges:
        final_home(a, merges)                 # raises on a chapter merged (through others) into itself
    dest = {}
    for qid, ch in home.items():
        to = final_home(moves.get(qid, ch), merges)
        if to != ch:
            dest[qid] = to
    return dest, set(merges)


def check(edits: dict, chapters: set[str], home: dict[str, str]) -> None:
    for a, b in edits.get("merges", {}).items():
        if a not in chapters or b not in chapters:
            raise CleanupError(f"no chapter {a if a not in chapters else b}")
    for q, ch in edits.get("moves", {}).items():
        if q not in home:
            raise CleanupError(f"no quest {q}")
        if ch not in chapters:
            raise CleanupError(f"no chapter {ch}")
    plan(edits, home)


# ── on the parsed book ───────────────────────────────────────────────────────

def _shift(quests: list[dict], target: list[dict]) -> float:
    """How far down the moved quests go: their top lands GAP below the bottom of what the chapter already has."""
    if not quests:
        return 0.0
    top = min(float(q.get("y", 0) or 0) for q in quests)
    bottom = max((float(q.get("y", 0) or 0) for q in target), default=None)
    return 0.0 if bottom is None else bottom + GAP - top


def apply_book(chapters: dict[str, dict], edits: dict) -> None:
    """Change Book.chapters in place: quests move, merged chapters go."""
    home = {q["id"]: cid for cid, c in chapters.items() for q in c.get("quests", []) if isinstance(q, dict)}
    dest, dropped = plan(edits, home)
    incoming: dict[str, list[dict]] = {}
    for cid, c in chapters.items():
        stay = []
        for q in c.get("quests", []):
            if isinstance(q, dict) and q.get("id") in dest:
                incoming.setdefault(dest[q["id"]], []).append(q)
            else:
                stay.append(q)
        c["quests"] = stay
    for to, qs in incoming.items():
        if to not in chapters:
            continue
        dy = _shift(qs, chapters[to]["quests"])
        for q in qs:
            q["y"] = float(q.get("y", 0) or 0) + dy
        chapters[to]["quests"].extend(qs)
    for cid in dropped:
        chapters.pop(cid, None)


# ── on the files' text ───────────────────────────────────────────────────────

def _entries(text: str, start: int) -> dict[str, tuple[int, int]]:
    """Top-level keys of the compound starting at text[start] == '{': key -> (value start, value end)."""
    r = _Reader(text)
    r.i = start + 1
    out = {}
    while True:
        r.ws()
        if text[r.i] == "}":
            return out
        k = r.key()
        r.ws()
        r.i += 1          # ':'
        r.ws()
        vs = r.i
        r.value()
        out[k] = (vs, r.i)


def _items(text: str, start: int) -> list[tuple[int, int]]:
    """The items of the list starting at text[start] == '[': [(start, end)]."""
    r = _Reader(text)
    r.i = start + 1
    out = []
    while True:
        r.ws()
        if text[r.i] == "]":
            return out
        s = r.i
        r.value()
        out.append((s, r.i))


def _quests(text: str) -> tuple[tuple[int, int] | None, list[tuple[str, int, int]]]:
    top = _entries(text, text.index("{"))
    if "quests" not in top:
        return None, []
    ls, le = top["quests"]
    out = []
    for s, e in _items(text, ls):
        ent = _entries(text, s)
        qid = loads(text[ent["id"][0]:ent["id"][1]]) if "id" in ent else None
        out.append((str(qid), s, e))
    return (ls, le), out


_Y = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _move_y(qtext: str, dy: float) -> str:
    if not dy:
        return qtext
    ent = _entries(qtext, 0)
    if "y" not in ent:
        return qtext[:-1].rstrip() + f"\n\t\t\ty: {dy}d\n\t\t}}"
    s, e = ent["y"]
    y = float(_Y.match(qtext, s).group()) + dy
    return qtext[:s] + f"{y}d" + qtext[e:]


def _y_of(qtext: str) -> float:
    ent = _entries(qtext, 0)
    return float(_Y.match(qtext, ent["y"][0]).group()) if "y" in ent else 0.0


def apply_files(texts: dict[str, str], ids: dict[str, str], edits: dict) -> tuple[dict[str, str], list[str]]:
    """texts: {chapter file name: its text}; ids: {chapter file name: chapter id}. Returns ({file name: new text}
    for the files that change, [file names to remove])."""
    by_id = {cid: fn for fn, cid in ids.items()}
    parsed = {fn: _quests(t) for fn, t in texts.items()}
    home = {qid: ids[fn] for fn, (_, qs) in parsed.items() for qid, _, _ in qs}
    dest, dropped = plan(edits, home)
    cut: dict[str, list[tuple[int, int]]] = {}
    incoming: dict[str, list[str]] = {}
    for fn, (_, qs) in parsed.items():
        for qid, s, e in qs:
            if qid in dest:
                cut.setdefault(fn, []).append((s, e))
                incoming.setdefault(dest[qid], []).append(texts[fn][s:e])
    out: dict[str, str] = {}
    for fn, text in texts.items():
        cid = ids[fn]
        if cid in dropped:
            continue
        new_in = incoming.get(cid, [])
        if fn not in cut and not new_in:
            continue
        span, qs = parsed[fn]
        if span is None:
            raise CleanupError(f"{fn} has no quests list to put quests in")
        kept = [text[s:e] for qid, s, e in qs if qid not in dest]
        if new_in:
            top = min(_y_of(q) for q in new_in)
            bottom = max((_y_of(q) for q in kept), default=None)
            dy = 0.0 if bottom is None else bottom + GAP - top
            new_in = [_move_y(q, dy) for q in new_in]
        body = kept + new_in
        ls, le = span
        indent = "\t"
        listed = "[\n" + "\n".join(indent * 2 + q for q in body) + "\n" + indent + "]" if body else "[ ]"
        out[fn] = text[:ls] + listed + text[le:]
    return out, sorted(by_id[c] for c in dropped if c in by_id)
