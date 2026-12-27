"""FTB Filter System smart filters in quest tasks: read them, say them in words, and work out what they accept.

A quest task can ask for a smart filter instead of an item. Its expression is a tree, e.g.
``or(ftbfiltersystem:item_tag(c:ingots/iron),mod(create))``. Forms (from the mod's own lang file):

  compound: and, or, not, only_one
  simple:   item, item_tag, mod, block, component, durability, food_value, stack_size, max_stack_size, custom,
            expression

Pack Forge can tell which items a filter accepts when it is built from item, item_tag and mod, joined by or/and
(and not, inside an and). For anything else the filter still works in game, but the checks can't see into it.
"""
from __future__ import annotations

import re
from typing import Callable

COMPOUND = ("and", "or", "not", "only_one")
SIMPLE = ("item", "item_tag", "mod", "block", "component", "durability", "food_value", "stack_size",
          "max_stack_size", "custom", "expression")
FORMS = {  # form -> (label for people, what its argument is)
    "item": ("This item", "item"), "item_tag": ("Any item in a tag", "tag"), "mod": ("Any item from a mod", "mod"),
    "or": ("Any of these", ""), "and": ("All of these", ""), "not": ("Not this", ""),
    "only_one": ("Exactly one of these", ""), "block": ("Any placeable block", ""),
    "component": ("Item data matches", "snbt"), "durability": ("Durability", "range"),
    "food_value": ("Food value", "range"), "stack_size": ("Stack size", "range"),
    "max_stack_size": ("Max stack size", "range"), "custom": ("Custom (script)", "text"),
    "expression": ("Typed expression", "text"),
}
_HEAD = re.compile(r"\s*(?:ftbfiltersystem:)?([a-z_]+)\(")


class FilterError(ValueError):
    pass


def parse(src: str | None) -> dict | None:
    """The expression as a tree: {"form", "kids": [...]} or {"form", "arg"}. Text it can't read comes back as one
    "expression" node holding it, so nothing is lost."""
    s = (src or "").strip()
    if not s:
        return None
    try:
        node, i = _node(s, 0)
        if s[i:].strip():
            raise FilterError("text after the filter")
        return node
    except FilterError:
        return {"form": "expression", "arg": s}


def _node(s: str, i: int) -> tuple[dict, int]:
    m = _HEAD.match(s, i)
    if not m:
        raise FilterError(f"expected a filter at {i}")
    form, i = m.group(1), m.end()
    if form in COMPOUND:
        kids = []
        while True:
            while i < len(s) and s[i] in " ,":
                i += 1
            if i >= len(s):
                raise FilterError("unclosed")
            if s[i] == ")":
                return {"form": form, "kids": kids}, i + 1
            k, i = _node(s, i)
            kids.append(k)
    depth, j = 1, i
    while j < len(s) and depth:
        depth += {"(": 1, ")": -1}.get(s[j], 0)
        j += 1
    if depth:
        raise FilterError("unclosed")
    return {"form": form, "arg": s[i:j - 1]}, j


def text(n: dict | None) -> str:
    """The tree back as the expression FTB stores."""
    if not n:
        return ""
    if n["form"] in COMPOUND:
        return n["form"] + "(" + ",".join(text(k) for k in n.get("kids", [])) + ")"
    if n["form"] == "expression":
        return n.get("arg", "")
    return ("ftbfiltersystem:" if n["form"] == "item_tag" else "") + n["form"] + "(" + n.get("arg", "") + ")"


def say(n: dict | None, name_of: Callable[[str], str] = lambda i: i) -> str:
    """The filter in words: 'any item tagged #c:ingots/iron or any item from create'."""
    if not n:
        return "nothing"
    f, a, k = n["form"], n.get("arg", ""), [say(x, name_of) for x in n.get("kids", [])]
    return {
        "item": lambda: name_of(a), "item_tag": lambda: f"any item tagged #{a}", "mod": lambda: f"any item from {a}",
        "or": lambda: " or ".join(k) or "nothing", "and": lambda: "(" + " and ".join(k) + ")",
        "not": lambda: "not " + (k[0] if k else "…"), "only_one": lambda: "exactly one of " + ", ".join(k),
        "block": lambda: "any placeable block", "component": lambda: f"an item with data {a}",
        "durability": lambda: f"durability {a}", "food_value": lambda: f"food value {a}",
        "stack_size": lambda: f"a stack of {a}", "max_stack_size": lambda: f"an item that stacks to {a}",
        "custom": lambda: f"whatever the script decides ({a})", "expression": lambda: a,
    }.get(f, lambda: f)()


def accepts(n: dict | None, tag_members: Callable[[str], set[str]],
            mod_items: Callable[[str], set[str]] = lambda m: set()) -> set[str] | None:
    """Every item the filter accepts, or None when Pack Forge can't tell (a form it can't follow)."""
    if not n:
        return set()
    f = n["form"]
    if f == "item":
        return {n.get("arg", "")}
    if f == "item_tag":
        return set(tag_members(n.get("arg", "")))
    if f == "mod":
        return set(mod_items(n.get("arg", "")))
    if f == "or":
        out: set[str] = set()
        for k in n.get("kids", []):
            got = accepts(k, tag_members, mod_items)
            if got is None:
                return None
            out |= got
        return out
    if f == "and":
        keep = [k for k in n.get("kids", []) if k["form"] != "not"]
        drop = [k["kids"][0] for k in n.get("kids", []) if k["form"] == "not" and k.get("kids")]
        sets = [accepts(k, tag_members, mod_items) for k in keep]
        if not sets or any(x is None for x in sets):
            return None
        out = set.intersection(*sets)
        for k in drop:
            got = accepts(k, tag_members, mod_items)
            if got is None:
                return None
            out -= got
        return out
    return None


def read(spec: str | None, tag_members: Callable[[str], set[str]],
         mod_items: Callable[[str], set[str]] = lambda m: set()) -> tuple[list[str], set[str]]:
    """For the checks: (the one item it asks for, if it is a single item; every item it accepts, or none when
    Pack Forge can't tell)."""
    n = parse(spec)
    if n and n["form"] == "item":
        return [n["arg"]], {n["arg"]}
    got = accepts(n, tag_members, mod_items)
    return [], got or set()
