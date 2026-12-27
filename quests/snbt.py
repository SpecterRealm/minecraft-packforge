"""A small SNBT reader and writer (Minecraft's stringified NBT, as FTB Quests writes it).

loads(): compounds -> dict, lists and typed arrays -> list, strings -> str, numbers -> int or float (type suffixes
b s l f d accepted and dropped), true/false -> bool. Entries may be separated by commas or newlines.
loads(text, typed=True) keeps each number as a Num with its suffix, so dumps() can write it back the same.
dumps(): FTB's own layout: tabs, one entry a line, short flat compounds (item stacks) on one line.
"""
from __future__ import annotations

import re

_BARE = re.compile(r"[A-Za-z0-9_.+\-:/]+")
_KEY = re.compile(r"[A-Za-z0-9_.+\-]+")   # a key never contains ':' (that ends it); resource ids as keys are quoted
_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?[bBsSlLfFdD]?\Z")
_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "\\": "\\", '"': '"', "'": "'"}


class SnbtError(ValueError):
    pass


class Num:
    """A number as written, suffix and all: Num(2.0, "d") is 2.0d, Num(8, "") is 8."""
    __slots__ = ("v", "s")

    def __init__(self, v: int | float, s: str = ""):
        self.v, self.s = v, s

    def __eq__(self, o):
        return isinstance(o, Num) and (self.v, self.s.lower()) == (o.v, o.s.lower())

    def __repr__(self):
        return f"Num({self.v!r}, {self.s!r})"


class _Reader:
    typed = False

    def __init__(self, text: str):
        self.s = text
        self.i = 0

    def err(self, msg: str) -> SnbtError:
        line = self.s.count("\n", 0, self.i) + 1
        return SnbtError(f"line {line}: {msg}")

    def ws(self):
        s, n = self.s, len(self.s)
        while self.i < n:
            c = s[self.i]
            if c in " \t\r\n,":
                self.i += 1
            elif c == "#" or s.startswith("//", self.i):
                while self.i < n and s[self.i] != "\n":
                    self.i += 1
            else:
                break

    def value(self):
        self.ws()
        if self.i >= len(self.s):
            raise self.err("unexpected end")
        c = self.s[self.i]
        if c == "{":
            return self.compound()
        if c == "[":
            return self.list()
        if c in "\"'":
            return self.string()
        m = _BARE.match(self.s, self.i)
        if not m:
            raise self.err(f"unexpected {c!r}")
        self.i = m.end()
        w = m.group()
        if self.typed and _NUM.match(w) and w not in ("true", "false"):
            v = self.scalar(w)
            return Num(v, w[-1] if w[-1] in "bBsSlLfFdD" else "")
        return self.scalar(w)

    @staticmethod
    def scalar(w: str):
        if w == "true":
            return True
        if w == "false":
            return False
        if _NUM.match(w):
            body = w[:-1] if w[-1] in "bBsSlLfFdD" and not w[-1].isdigit() else w
            if w[-1] in "fFdD" or "." in body or "e" in body.lower():
                return float(body)
            return int(body)
        return w

    def string(self) -> str:
        q = self.s[self.i]
        self.i += 1
        out = []
        while self.i < len(self.s):
            c = self.s[self.i]
            self.i += 1
            if c == q:
                return "".join(out)
            if c == "\\":
                e = self.s[self.i]
                self.i += 1
                if e == "u":
                    out.append(chr(int(self.s[self.i:self.i + 4], 16)))
                    self.i += 4
                else:
                    out.append(_ESC.get(e, e))
            else:
                out.append(c)
        raise self.err("unterminated string")

    def key(self) -> str:
        self.ws()
        c = self.s[self.i] if self.i < len(self.s) else ""
        if c in "\"'":
            return self.string()
        m = _KEY.match(self.s, self.i)
        if not m:
            raise self.err(f"expected a key, found {c!r}")
        self.i = m.end()
        return m.group()

    def compound(self) -> dict:
        self.i += 1
        out: dict = {}
        while True:
            self.ws()
            if self.i >= len(self.s):
                raise self.err("unterminated compound")
            if self.s[self.i] == "}":
                self.i += 1
                return out
            k = self.key()
            self.ws()
            if self.s[self.i:self.i + 1] != ":":
                raise self.err(f"expected ':' after key {k!r}")
            self.i += 1
            out[k] = self.value()

    def list(self) -> list:
        self.i += 1
        out: list = []
        self.ws()
        # typed array prefix: [I; 1, 2] / [B; ..] / [L; ..]
        m = re.compile(r"[BIL]\s*;").match(self.s, self.i)
        if m:
            self.i = m.end()
        while True:
            self.ws()
            if self.i >= len(self.s):
                raise self.err("unterminated list")
            if self.s[self.i] == "]":
                self.i += 1
                return out
            out.append(self.value())


def loads(text: str, typed: bool = False):
    r = _Reader(text)
    r.typed = typed
    v = r.value()
    r.ws()
    if r.i != len(text):
        raise r.err("trailing text after the value")
    return v


_PLAIN_KEY = re.compile(r"[A-Za-z0-9_.+\-]+\Z")


def _key(k: str) -> str:
    return k if _PLAIN_KEY.match(k) else _str(k)


def _str(v: str) -> str:
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def _num(v) -> str:
    if isinstance(v, Num):
        if isinstance(v.v, float) and v.s.lower() in "fd" and v.s:
            return repr(float(v.v)) + v.s
        return str(int(v.v) if isinstance(v.v, float) and v.v.is_integer() and v.s.lower() in "bsl" else v.v) + v.s
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return repr(v) + "d"
    return str(v)


def _flat(v) -> bool:
    return not isinstance(v, (dict, list))


def _one_line(d: dict) -> bool:
    """FTB writes an item stack ({count, id}, maybe with components) on one line."""
    return ":" in str(d.get("id", "")) and "count" in d and all(_flat(x) or (isinstance(x, dict) and all(map(_flat, x.values())))
                                              for x in d.values())


def _body(d: dict, depth: int) -> str:
    return "".join(f"{chr(9) * (depth + 1)}{_key(k)}: {dumps(x, depth + 1)}\n" for k, x in sorted(d.items()))


def dumps(v, depth: int = 0) -> str:
    t = "\t"
    if isinstance(v, dict):
        if not v:
            return "{ }"
        if _one_line(v):
            return "{ " + ", ".join(f"{_key(k)}: {dumps(x, depth + 1)}" for k, x in sorted(v.items())) + " }"
        return "{\n" + _body(v, depth) + t * depth + "}"
    if isinstance(v, list):
        if not v:
            return "[ ]"
        if all(_flat(x) for x in v) and len(v) == 1:
            return "[" + dumps(v[0], depth) + "]"
        if len(v) == 1 and isinstance(v[0], dict) and not _one_line(v[0]):
            return "[{\n" + _body(v[0], depth) + t * depth + "}]"
        return "[\n" + "".join(t * (depth + 1) + dumps(x, depth + 1) + "\n" for x in v) + t * depth + "]"
    if isinstance(v, str):
        return _str(v)
    return _num(v)
