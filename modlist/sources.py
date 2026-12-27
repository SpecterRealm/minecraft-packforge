"""Where mods and their links come from: a copied web page, GitHub's code search, and the links inside a mod file."""
from __future__ import annotations

import json
import re
import subprocess
import time
from html.parser import HTMLParser
from urllib.parse import urlparse

PARTS = {"mc-mods": 2, "mod": 1}
_SKIP_OWNERS = {"orgs", "topics", "sponsors", "features", "search", "marketplace", "settings", "about"}
KINDS = {"required": "needs", "optional": "supports", "incompatible": "clashes", "discouraged": "clashes"}


def label(url: str) -> tuple[str, str] | None:
    """(which site, the mod's own page there) for a link, or None when it is not a link to a mod or project."""
    u = urlparse(url.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        return None
    host, parts = u.hostname.lower().removeprefix("www."), [p for p in u.path.split("/") if p]
    if host in ("curseforge.com", "legacy.curseforge.com"):
        ok = len(parts) >= 3 and parts[:2] == ["minecraft", "mc-mods"]
        return ("curseforge", f"https://www.curseforge.com/minecraft/mc-mods/{parts[2].lower()}") if ok else None
    if host == "modrinth.com":
        return ("modrinth", f"https://modrinth.com/mod/{parts[1]}") if len(parts) >= 2 and parts[0] == "mod" else None
    if host == "github.com":
        if len(parts) < 2 or parts[0].lower() in _SKIP_OWNERS:
            return None
        return "github", f"https://github.com/{parts[0]}/{parts[1].removesuffix('.git')}"
    if host.endswith(("discord.gg", "discord.com", "patreon.com", "ko-fi.com", "minecraftforge.net", "neoforged.net", "example.com",
                      "change.me.to.your.issue.tracker.example.invalid")):
        return None
    return "site", url.strip()


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out: list[tuple[str, str]] = []
        self._at: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._at, self._text = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._at:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._at:
            self.out.append((self._at, " ".join(" ".join(self._text).split())))
            self._at = None


def page_mods(page: str) -> dict[str, dict]:
    """{slug: {name, site, url}} for every CurseForge or Modrinth mod linked in copied HTML or plain text."""
    p = _Links()
    p.feed(page)
    found = p.out + [(u.rstrip(".,;:"), "") for u in re.findall(r"https?://[^\s\"'<>)\]]+", page)]
    out: dict[str, dict] = {}
    for url, text in found:
        got = label("https://www.curseforge.com" + url if url.startswith("/minecraft/mc-mods/") else url)
        if not got or got[0] not in ("curseforge", "modrinth"):
            continue
        row = out.setdefault(got[1].rsplit("/", 1)[1], {"name": "", "site": got[0], "url": got[1]})
        if text and len(text) < 80 and not row["name"] and got[1].rstrip("/").endswith(urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]):
            row["name"] = text
    return out


def clipboard() -> str:
    """What was last copied on this Mac, as HTML when the page gave it, so the links are there."""
    r = subprocess.run(["osascript", "-e", "the clipboard as «class HTML»"], capture_output=True, text=True)
    return decode_clipboard(r.stdout) if r.returncode == 0 else subprocess.run(["pbpaste"], capture_output=True, text=True).stdout


def decode_clipboard(out: str) -> str:
    m = re.search(r"«data HTML([0-9A-Fa-f]*)»", out)
    return bytes.fromhex(m[1]).decode("utf-8", "replace") if m else ""


def read_toml(text: str) -> dict:
    """A mod's name and its links to other mods, from its mods.toml. Source files have blanks such as ${mod_id}
    in them, so this reads line by line and leaves out what is not filled in."""
    out: dict = {"name": "", "needs": set(), "supports": set(), "clashes": set()}
    block, cur = "", {}

    def close():
        mid = cur.get("modId", "")
        if block.startswith("dependencies") and re.fullmatch(r"[a-z][a-z0-9_-]+", mid) and mid not in ("minecraft", "neoforge", "forge"):
            kind = cur.get("type") or ("required" if cur.get("mandatory", "true") == "true" else "optional")
            out[KINDS.get(kind.lower(), "supports")].add(mid)
        elif block == "mods" and not out["name"] and "$" not in cur.get("displayName", "$"):
            out["name"] = cur["displayName"]

    for line in text.splitlines():
        s = line.strip()
        if m := re.match(r"\[\[\s*(.+?)\s*\]\]", s):
            close()
            block, cur = m[1].replace('"', ""), {}
        elif m := re.match(r"""(\w+)\s*=\s*(?:"([^"]*)"|'([^']*)'|(true|false))""", s):
            cur[m[1]] = m[2] if m[2] is not None else m[3] if m[3] is not None else m[4]
    close()
    return out


def gh(args: list[str]) -> str:
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout


def github(repos: dict[str, dict], mod_id: str, call=gh, wait=time.sleep, pages: int = 10) -> int:
    """Find NeoForge projects on GitHub whose mods.toml names this mod, and read that file once per project.
    Returns how many projects are new. GitHub allows ten code searches a minute and shows at most 1,000 files."""
    if not re.fullmatch(r"[a-z][a-z0-9_-]+", mod_id):
        raise ValueError(f"not a mod id: {mod_id!r}")
    new, seen = 0, 0
    for page in range(1, pages + 1):
        if page > 1:
            wait(7)
        d = json.loads(call(["-X", "GET", "search/code", "-f", f'q="{mod_id}" filename:neoforge.mods.toml', "-f", "per_page=100", "-f", f"page={page}"]))
        for item in d.get("items", []):
            seen += 1
            repo = item["repository"]
            name = repo["full_name"]
            if name in repos or repo.get("fork"):
                continue
            try:
                got = read_toml(call([item["url"], "-H", "Accept: application/vnd.github.raw"]))
            except RuntimeError:
                continue
            new += 1
            repos[name] = {"id": name, "name": got["name"] or name.split("/")[1], "about": (repo.get("description") or "")[:160],
                           "url": f"https://github.com/{name}", **{k: sorted(got[k]) for k in ("needs", "supports", "clashes") if got[k]}}
        if not d.get("items") or seen >= d.get("total_count", 0):
            break
    return new
