"""A small SNBT reader (Minecraft's stringified NBT, as FTB Quests writes it) -> plain Python.

Compounds -> dict, lists and typed arrays -> list, strings -> str, numbers -> int or float (type suffixes b s l f d
accepted and dropped), true/false -> bool. Entries in compounds and lists may be separated by commas or newlines.
Read only; this is for showing a quest book, not for writing one back.
"""
from __future__ import annotations

import re

_BARE = re.compile(r"[A-Za-z0-9_.+\-:/]+")
_KEY = re.compile(r"[A-Za-z0-9_.+\-]+")   # a key never contains ':' (that ends it); resource ids as keys are quoted
_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?[bBsSlLfFdD]?\Z")
_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "\\": "\\", '"': '"', "'": "'"}


class SnbtError(ValueError):
    pass


class _Reader:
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
        return self.scalar(m.group())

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


def loads(text: str):
    r = _Reader(text)
    v = r.value()
    r.ws()
    if r.i != len(text):
        raise r.err("trailing text after the value")
    return v
