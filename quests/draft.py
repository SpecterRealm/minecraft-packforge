"""One draft of a pack's quest book, kept over the live quest files (PF-74).

The draft holds only what changed: each changed or new quest as FTB-formatted SNBT, its chapter, and its text
(title, subtitle, description); plus the quests taken out. Live is the files as they are. apply() lays the draft
over the files and gives back only the files that change: untouched quests keep their text byte for byte, and a
changed quest is written the way FTB writes it, every number keeping its type (2.0d, 2L).

A quest can sit in the draft with no chapter yet: it shows on its own page and in the quest list, and is left
out of the files until it is put in a chapter.

    {"version": 1,
     "quests": {quest id: {"chapter": chapter id or "", "snbt": text, "text": {"title", "subtitle", "description"}}},
     "removed": [quest id],
     "chapters": {chapter id: {"title", "group", "filename", "order_index", "icon"}},
     "chapter_edits": {chapter id: {"title", "icon", "group", "order_index"}},
     "groups": {group id: {"title"}},
     "deleted_chapters": [chapter id], "deleted_groups": [group id],
     "repeat_ok": [quest id]}

A chapter in "chapters" is made in the tool: it has no file yet, and new_chapter_text() is the file export writes
for it. Its quests go in it like any chapter's. A group in "groups" is made in the tool too: with_groups() adds it,
last, to chapter_groups.snbt. "chapter_edits" holds settings changed on chapters from the game; apply() writes
them into the chapter's file (the title into the lang file when there is one), every other line kept.
"deleted_chapters" and "deleted_groups" are chapters and groups from the game taken out here (PF-84): export
removes the chapter's file and drops the group from chapter_groups.snbt, and their titles from the lang file.
"repeat_ok" lists quests marked a repeat on purpose (PF-86): a note for the repeat check, never exported.
An icon is {"item": id} or {"image": texture path}.
"""
from __future__ import annotations

import json
import re
import secrets
from pathlib import Path

from . import cleanup, snbt
from .snbt import Num

LANG = "lang/en_us.snbt"
_HEXID = re.compile(r'\bid:\s*"([0-9A-Fa-f]{16})"')
_LANG_KEYS = {"title": "title", "subtitle": "quest_subtitle", "description": "quest_desc"}

# what FTB writes a number as, when there is no earlier value of the key to copy
_DOUBLE = {"x", "y", "size", "icon_scale", "min_width"}
_LONG_IN_TASK = {"count", "value"}


def empty() -> dict:
    return {"version": 1, "quests": {}, "removed": [], "chapters": {}, "chapter_edits": {}, "groups": {},
            "deleted_chapters": [], "deleted_groups": [], "repeat_ok": []}


def load(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty()
    d.setdefault("quests", {})
    d.setdefault("removed", [])
    d.setdefault("chapters", {})
    d.setdefault("groups", {})
    d.setdefault("chapter_edits", {})
    d.setdefault("deleted_chapters", [])
    d.setdefault("deleted_groups", [])
    d.setdefault("repeat_ok", [])
    return d


def icon_snbt(icon: dict | None) -> str | None:
    """The FTB icon for {"item": id} or {"image": texture path}; None for no icon."""
    if not icon:
        return None
    if icon.get("image"):
        return '{ components: { "ftbquests:icon": ' + snbt.dumps(icon["image"], 1) + ' }, count: 1, id: "ftbquests:custom_icon" }'
    if icon.get("item"):
        return "{ count: 1, id: " + snbt.dumps(icon["item"], 1) + " }"
    return None


def set_top(text: str, key: str, value: str | None) -> str:
    """The chapter file with one top-level key set to value (SNBT text), or taken out when value is None.
    A new key goes in its alphabetical place, the way FTB writes them; every other line stays as it was."""
    start = text.index("{")
    ent = cleanup._entries(text, start)
    if key in ent:
        vs, ve = ent[key]
        ls = text.rfind("\n", 0, vs) + 1
        if value is None:
            le = text.find("\n", ve)
            return text[:ls] + text[le + 1 if le >= 0 else ve:]
        return text[:vs] + value + text[ve:]
    if value is None:
        return text
    after = sorted(k for k in ent if k > key)
    at = text.rfind("\n", 0, ent[after[0]][0]) + 1 if after else text.rfind("}") 
    if not after:                                         # last key: before the closing brace's line
        at = text.rfind("\n", 0, at) + 1
    return text[:at] + "\t" + key + ": " + value + "\n" + text[at:]


def _set_numbers(text: str, start: int, vals: dict) -> str:
    """The compound at text[start] with the numbers in vals set; every other key stays as it was."""
    ent = cleanup._entries(text, start)
    for k in sorted(vals, key=lambda k: -ent[k][0] if k in ent else 0):
        if k in ent:
            vs, ve = ent[k]
            text = text[:vs] + snbt.dumps(Num(float(vals[k]), "d"), 0) + text[ve:]
    return text


def lay_out(text: str, layout: dict) -> str:
    """The chapter file with a saved layout: its quests' places, the badge's place and the quest it opens on.
    A quest the layout does not know keeps its place."""
    for qid, s, _ in reversed(cleanup._quests(text)[1]):
        if qid in layout["positions"]:
            x, y = layout["positions"][qid]
            text = _set_numbers(text, s, {"x": x, "y": y})
    top = cleanup._entries(text, text.index("{"))
    if layout.get("sigil") and "images" in top:
        for s, e in reversed(cleanup._items(text, top["images"][0])):
            if "sigil" in str(snbt.loads(text[s:e]).get("image")):
                text = _set_numbers(text, s, dict(zip("xy", layout["sigil"])))
    if "autofocus" in layout:
        text = set_top(text, "autofocus_id", snbt.dumps(layout["autofocus"], 1) if layout["autofocus"] else None)
    return text


def without_groups(text: str, ids: set[str]) -> str:
    """chapter_groups.snbt with the given groups' entries taken out, every other line as it was.
    FTB writes one group per line: { id: "..." } or { id: "..." title: "..." }."""
    if not ids or not text:
        return text
    keep = [ln for ln in text.splitlines(keepends=True)
            if not (m := re.match(r'\s*\{\s*id:\s*"([0-9A-Fa-f]{16})"', ln)) or m.group(1) not in ids]
    return "".join(keep)


def with_groups(text: str | None, groups: dict[str, dict], inline_title: bool) -> str:
    """chapter_groups.snbt with the draft's groups added at the end, every other line as it was.
    With no lang file, FTB keeps a group's title in this file."""
    def entry(gid: str, g: dict) -> str:
        return "\t\t{ id: \"" + gid + "\"" + (" title: " + snbt.dumps(g.get("title") or "", 1) if inline_title else "") + " }\n"
    add = "".join(entry(gid, g) for gid, g in groups.items())
    if not text or "chapter_groups" not in text:
        return "{\n\tchapter_groups: [\n" + add + "\t]\n}\n"
    start = text.index("chapter_groups")
    open_, close = text.index("[", start), text.rindex("]")
    body = text[open_ + 1:close]
    if not body.strip():                                   # chapter_groups: [ ]
        return text[:open_] + "[\n" + add + "\t]" + text[close + 1:]
    line = text.rfind("\n", 0, close) + 1                    # put them before the closing bracket's line
    return text[:line] + add + text[line:]


def images_snbt(images: list | None) -> str:
    """A chapter's pictures (background, badge) as FTB writes them; whole numbers for the drawing order only."""
    num = lambda k, v: v if k in ("image", "order") else Num(float(v), "d")
    return snbt.dumps([{k: num(k, v) for k, v in sorted(im.items())} for im in images], 1) if images else "[ ]"


def new_chapter_text(cid: str, ch: dict, inline_title: bool) -> str:
    """The file FTB would write for an empty chapter. With no lang file, FTB keeps the title in the chapter."""
    lines = ["default_hide_dependency_lines: false", 'default_quest_shape: ""', f"filename: {snbt.dumps(ch['filename'], 1)}",
             f"group: {snbt.dumps(ch.get('group') or '', 1)}", f'id: "{cid}"', "images: " + images_snbt(ch.get("images")),
             f"order_index: {int(ch.get('order_index', 0))}", "quest_links: [ ]", "quests: [ ]"]
    if inline_title:
        lines.append(f"title: {snbt.dumps(ch.get('title') or '', 1)}")
    if icon_snbt(ch.get("icon")):
        lines.append("icon: " + icon_snbt(ch.get("icon")))
    return "{\n" + "".join("\t" + x + "\n" for x in sorted(lines)) + "}\n"


def filename_for(title: str, taken: set[str]) -> str:
    """A chapter file name from its title: lower case, words joined by _, made unique."""
    base = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") or "chapter"
    name, n = base, 2
    while name in taken:
        name, n = f"{base}_{n}", n + 1
    return name


def save(path: Path, d: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def taken_ids(texts: list[str]) -> set[str]:
    """Every 16-hex-digit id in the given files: quests, tasks, rewards, chapters and groups share one space."""
    return {m.upper() for t in texts for m in _HEXID.findall(t)}


def new_id(taken: set[str]) -> str:
    """A fresh FTB id. Hand-made ids start with 0-7 (FTB reads the id as a signed long)."""
    while True:
        i = "%X" % secrets.randbelow(8) + secrets.token_hex(8).upper()[1:]
        if i not in taken:
            taken.add(i)
            return i


# ---- plain JSON <-> typed SNBT ------------------------------------------------------------------------------

def to_plain(v):
    """Typed SNBT value -> JSON-safe value (numbers lose their suffix)."""
    if isinstance(v, dict):
        return {k: to_plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [to_plain(x) for x in v]
    if isinstance(v, Num):
        return v.v
    return v


def retype(v, hint=None, path: tuple = ()):
    """Plain JSON value -> typed, copying each number's suffix from the same place in hint (the live quest),
    else FTB's own choice for that key."""
    if isinstance(v, dict):
        hd = hint if isinstance(hint, dict) else {}
        return {k: retype(x, hd.get(k), path + (k,)) for k, x in v.items()}
    if isinstance(v, list):
        hl = hint if isinstance(hint, list) else []
        by_id = {h.get("id"): h for h in hl if isinstance(h, dict)}
        return [retype(x, by_id.get(x.get("id")) if isinstance(x, dict) and x.get("id") in by_id
                       else (hl[i] if i < len(hl) else None), path + (i,)) for i, x in enumerate(v)]
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return v
    if isinstance(hint, Num):
        s = hint.s
    else:
        key = path[-1] if path else ""
        in_task = len(path) == 3 and path[0] in ("tasks", "rewards")
        s = "d" if key in _DOUBLE or isinstance(v, float) else "L" if in_task and key in _LONG_IN_TASK else ""
    if s.lower() in "fd" and s:
        return Num(float(v), s)
    return Num(int(v), s)


def quest_snbt(plain: dict, hint: dict | None) -> str:
    return snbt.dumps(retype(plain, hint), 2)


# ---- laying the draft over the files ------------------------------------------------------------------------

def _lang_set(text: str, key: str, value) -> str:
    """Set (or with None, remove) one key of the lang file, leaving every other line as it is."""
    ent = cleanup._entries(text, text.index("{"))
    if key in ent:
        vs, ve = ent[key]
        if value is None or value == [] or value == "":
            ls = text.rfind("\n", 0, vs) + 1
            le = text.find("\n", ve)
            return text[:ls] + text[(le + 1 if le >= 0 else ve):]
        return text[:vs] + snbt.dumps(value, 1) + text[ve:]
    if value is None or value == [] or value == "":
        return text
    end = text.rindex("}")
    return text[:end].rstrip("\n\t ") + f"\n\t{snbt._key(key)}: {snbt.dumps(value, 1)}\n" + text[end:]


def apply(texts: dict[str, str], ids: dict[str, str], lang: str | None, d: dict) -> tuple[dict[str, str], str | None]:
    """texts: {chapter file name: its text}; ids: {file name: chapter id}; lang: the lang file's text, or None.
    Returns ({file name: new text} for the files that change, the new lang text or None when it doesn't change)."""
    drafted, removed = d.get("quests", {}), set(d.get("removed", []))
    # settings changed on chapters from the game go into their files first
    edits, out_pre = d.get("chapter_edits", {}), {}
    if edits:
        texts = dict(texts)
        for fn, cid in ids.items():
            ce = edits.get(cid)
            if not ce or fn not in texts:
                continue
            t = texts[fn]
            if "group" in ce:
                t = set_top(t, "group", snbt.dumps(ce["group"] or "", 1))
            if "order_index" in ce:
                t = set_top(t, "order_index", str(int(ce["order_index"])))
            if "icon" in ce:
                t = set_top(t, "icon", icon_snbt(ce["icon"]))
            if "title" in ce and lang is None:
                t = set_top(t, "title", snbt.dumps(ce["title"] or "", 1))
            if t != texts[fn]:
                texts[fn] = out_pre[fn] = t
    parsed = {fn: cleanup._quests(t) for fn, t in texts.items()}
    where = {qid: fn for fn, (_, qs) in parsed.items() for qid, _, _ in qs}
    out: dict[str, str] = dict(out_pre)
    for fn, text in texts.items():
        cid = ids[fn]
        span, qs = parsed[fn]
        body, touched = [], False
        for qid, s, e in qs:
            if qid in removed or (qid in drafted and drafted[qid]["chapter"] != cid):
                touched = True
                continue
            if qid in drafted:
                touched = True
                body.append(drafted[qid]["snbt"])
            else:
                body.append(text[s:e])
        for qid, q in drafted.items():           # new here: made in the draft, or moved in from another chapter
            if q["chapter"] == cid and where.get(qid) != fn and qid not in removed:
                touched = True
                body.append(q["snbt"])
        if not touched:
            continue
        if span is None:
            raise cleanup.CleanupError(f"{fn} has no quests list to put quests in")
        ls, le = span
        listed = "[\n" + "\n".join("\t\t" + q for q in body) + "\n\t]" if body else "[ ]"
        new = text[:ls] + listed + text[le:]
        focus = snbt.loads(text).get("autofocus_id")
        if focus and focus not in {d["id"] for d in snbt.loads(new).get("quests", [])}:
            new = set_top(new, "autofocus_id", None)       # the quest it opened on has left the chapter
        out[fn] = new
    new_lang = None
    if lang is not None:
        t = lang
        for qid, q in drafted.items():
            for k, lk in _LANG_KEYS.items():
                if k in q.get("text", {}):
                    t = _lang_set(t, f"quest.{qid}.{lk}", q["text"][k] or None)
        for qid in removed:
            for lk in _LANG_KEYS.values():
                t = _lang_set(t, f"quest.{qid}.{lk}", None)
        for cid, ce in edits.items():
            if "title" in ce:
                t = _lang_set(t, f"chapter.{cid}.title", ce["title"] or None)
        new_lang = t if t != lang else None
    return out, new_lang
