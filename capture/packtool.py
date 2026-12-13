#!/usr/bin/env python3
"""Pack helpers for modpack-lab.

  packtool.py prune  --src PACK --dst DIR --exclude-file FILE [--no-kubejs]
      Copy a packwiz pack to DIR without the mods listed in FILE (one pw.toml name per line, no extension),
      removing them from index.toml and updating the index hash in pack.toml. The original pack is untouched.
      With --no-kubejs the pack's own kubejs/ files are removed from the copy as well (the KubeJS mod stays), so the
      server shows the unedited mod set. Used for the baseline run.

  packtool.py detect --log FILE [--log FILE] --mods-dir DIR --pack MODS_PW_DIR
      Find mods the server could not load (client classes on a dedicated server: class loaded on the wrong dist).
      Prints one pw.toml name per line. Exit 0 whether or not any were found.

  packtool.py report --exclude-file FILE --blocked-log FILE --pack MODS_PW_DIR
      End-of-run summary: which blocked mods were fetched and loaded, which failed to fetch, and which mods the server
      could not load (the only ones missing from the capture). A blocked mod with side = "client" is not fetched at
      all (the server does not install it) and is listed as client side. The blocked mods come from this run's
      fetch-blocked output only; the exclude file is kept between runs, so a name in it that this run's fetch
      accounted for, or that is no longer in the pack, is not reported as left out.

  packtool.py fetch-blocked --src PACK --list FILE --dest DIR --exclude-file FILE [--remove-from DIR ...]
      Mods whose authors turn off the CurseForge API cannot be installed by packwiz-installer, and nobody is there
      to download them by hand on a headless run. For each pw.toml name in FILE (one per line, # comments allowed)
      this downloads the jar from the CurseForge file CDN, checks it against the hash in the pw.toml, saves it in
      DIR (the folder the server image copies into its mods) and adds the name to the exclude file so the served
      pack no longer lists it. Prints one line per mod: ok, or the reason it failed. Exit 0 either way; a mod that
      failed is left out of the run and listed. The logic lives in tools/fetch_blocked.py (shared by every pack,
      CP-477); this command is the capture's entry to it. The list is the pack's own blocked-mods.txt.
      A blocked mod with side = "client" is not fetched, and its jar is deleted from DIR and from each --remove-from
      folder, so a jar an earlier run fetched does not keep loading on the server.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

SKIP_DIRS = {".git", ".lab", "capture", "dist", "node_modules", ".packwiz-cache"}
CLIENT_ONLY = ("invalid dist", "DEDICATED_SERVER", "net/minecraft/client", "net.minecraft.client")
FAILED = re.compile(r"\(([A-Za-z0-9_\-.]+)\) has failed to load correctly\s*\n\s*(.+)")


def prune(src: Path, dst: Path, exclude: set[str], no_kubejs: bool = False) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=lambda _d, names: [n for n in names if n in SKIP_DIRS or n.endswith(".jar")])
    if not exclude and not no_kubejs:
        return
    index = dst / "index.toml"
    text = index.read_text(encoding="utf-8")
    head, *blocks = re.split(r"(?m)^\[\[files\]\]\n", text)
    kept = []
    for block in blocks:
        f = re.search(r'^file = "([^"]+)"', block, re.M)
        if no_kubejs and f and f.group(1).startswith("kubejs/server_scripts/"):
            (dst / f.group(1)).unlink(missing_ok=True)
            continue
        m = re.search(r'^file = "mods/([^"/]+)\.pw\.toml"', block, re.M)
        if m and m.group(1) in exclude:
            (dst / "mods" / f"{m.group(1)}.pw.toml").unlink(missing_ok=True)
            continue
        kept.append(block)
    index.write_text(head + "".join("[[files]]\n" + b for b in kept), encoding="utf-8")
    pack = dst / "pack.toml"
    ptxt = pack.read_text(encoding="utf-8")
    if 'hash-format = "sha256"' not in ptxt.split("[versions]")[0]:
        sys.exit("pack.toml index hash-format is not sha256; cannot rewrite the index hash")
    digest = hashlib.sha256(index.read_bytes()).hexdigest()
    ptxt, n = re.subn(r'(\[index\][^\[]*?\bhash = ")[0-9a-f]+(")', rf"\g<1>{digest}\g<2>", ptxt, count=1)
    if n != 1:
        sys.exit("could not update the index hash in pack.toml")
    pack.write_text(ptxt, encoding="utf-8")


def jar_mod_ids(jar: Path) -> set[str]:
    try:
        with zipfile.ZipFile(jar) as zf:
            for name in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml"):
                if name in zf.namelist():
                    return set(re.findall(r'(?m)^\s*modId\s*=\s*"([^"]+)"', zf.read(name).decode("utf-8", "replace")))
    except (zipfile.BadZipFile, OSError):
        pass
    return set()


def detect(logs: list[str], mods_dir: Path, pack_mods: Path) -> list[str]:
    bad_ids: set[str] = set()
    for path in logs:
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in FAILED.finditer(text):
            if any(tok in m.group(2) for tok in CLIENT_ONLY):
                bad_ids.add(m.group(1))
    jars = {j.name for j in mods_dir.glob("*.jar") if jar_mod_ids(j) & bad_ids}
    slugs = []
    for pw in sorted(pack_mods.glob("*.pw.toml")):
        fm = re.search(r'^filename = "([^"]+)"', pw.read_text(encoding="utf-8", errors="replace"), re.M)
        if fm and fm.group(1) in jars:
            slugs.append(pw.name[: -len(".pw.toml")])
    return slugs


def _names(path: Path) -> list[str]:
    try:
        return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except OSError:
        return []


def report(exclude_file: Path, blocked_log: Path, pack_mods: Path) -> str:
    """End-of-run summary that names the real reason each mod was not served.

    The exclude file mixes two things: CurseForge-blocked mods the run fetched from the CDN (kept out of the served
    pack only, because the jar sits in the server's mods folder and the mod still loads), and mods the server could
    not load. Only the second kind is left out of the capture. The file is kept between runs, so the blocked mods are
    read from this run's fetch log, and a name with no pw.toml left in the pack is dropped.
    """
    loaded = []
    failed = []
    client_side = []
    blocked = set()
    for ln in _names(blocked_log):
        m = re.match(r"blocked mod (\S+): (.*)", ln)
        if not m:
            continue
        blocked.add(m.group(1))
        if m.group(2).startswith("ok"):
            loaded.append(m.group(1))
        elif m.group(2) == CLIENT_SKIPPED:
            client_side.append(m.group(1))
        elif not m.group(2).startswith("not in this pack"):
            failed.append((m.group(1), m.group(2)))
    left_out = [n for n in _names(exclude_file) if n not in blocked and (pack_mods / f"{n}.pw.toml").is_file()]
    out = []
    if loaded:
        out.append(f"blocked from the CurseForge API, fetched from the CDN and loaded on the server ({len(loaded)}): "
                   + ", ".join(loaded))
    if client_side:
        out.append(f"blocked from the CurseForge API but client side, so the server does not install them ({len(client_side)}): "
                   + ", ".join(client_side))
    for name, why in failed:
        out.append(f"NOT in the capture, blocked from the CurseForge API and the CDN fetch failed: {name} ({why})")
    if left_out:
        out.append(f"NOT in the capture, the server could not load them ({len(left_out)}):")
        out.extend(f"  {n}" for n in left_out)
        out.append("  Cause: the jar loads Minecraft client classes on a dedicated server (log: invalid dist / DEDICATED_SERVER). "
                   "That is not the same as client-only: set side = \"client\" in the pw.toml only if the mod adds no items, "
                   "blocks or recipes and its dependencies mark it client side; a content mod with a server-load bug "
                   "needs a fix upstream or a decision.")
    return "\n".join(out)


# The fetch logic is shared by every pack: tools/fetch_blocked.py at the cp-verdant repo root (CP-477).
# When running standalone in packforge, set CP_TOOLS_DIR to the cp-verdant tools/ directory, e.g.:
#   CP_TOOLS_DIR=/path/to/minecraft-modpack-cp-verdant/tools
# The import is deferred so the env var is read at call time, not at module load time.
import os as _os


def _get_fetch_blocked():
    """Import fetch_blocked lazily, checking CP_TOOLS_DIR (or CP_VERDANT_ROOT/tools) at call time."""
    tools_dir = _os.environ.get("CP_TOOLS_DIR")
    if not tools_dir and _os.environ.get("CP_VERDANT_ROOT"):
        tools_dir = str(Path(_os.environ["CP_VERDANT_ROOT"]) / "tools")
    if not tools_dir:
        tools_dir = str(Path(__file__).resolve().parents[4] / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    try:
        from fetch_blocked import CDN, blocked_names, fetch_blocked as _fb, fetch_one  # noqa: F401
        return CDN, blocked_names, _fb, fetch_one
    except ImportError:
        return None, None, None, None


CLIENT_SKIPPED = "client side: not fetched, the server does not install it"


def blocked_names(list_file: Path) -> list[str]:
    """Return mod names from a blocked-mods.txt file (delegating to fetch_blocked.py)."""
    _CDN, _bn, _fb, _fetch_one = _get_fetch_blocked()
    if _bn is None:
        raise ImportError(
            "fetch_blocked is not available. Set CP_TOOLS_DIR to the cp-verdant tools/ directory."
        )
    return _bn(list_file)


def fetch_blocked(pack: Path, list_file: Path, dest: Path, exclude_file: Path,
                  remove_from: tuple[Path, ...] = ()) -> dict[str, str]:
    """Fetch the blocked mods the server installs. A mod marked side = "client" is skipped: no server needs its jar.

    The skipped mod's jar is also deleted from dest and remove_from, which an earlier run may have filled.
    """
    _CDN, _blocked_names, _fb, _fetch_one = _get_fetch_blocked()
    if _fb is None:
        raise ImportError(
            "fetch_blocked is not available. Set CP_TOOLS_DIR to the cp-verdant tools/ directory, e.g.:\n"
            "  export CP_TOOLS_DIR=/path/to/minecraft-modpack-cp-verdant/tools"
        )
    skipped = {}
    names = []
    for name in _blocked_names(list_file):
        pw = pack / "mods" / f"{name}.pw.toml"
        text = pw.read_text(encoding="utf-8") if pw.is_file() else ""
        if re.search(r'(?m)^side = "client"', text):
            skipped[name] = CLIENT_SKIPPED
            fn = re.search(r'(?m)^filename = "([^"/]+)"', text)
            if fn:
                for folder in (dest, *remove_from):
                    (folder / fn.group(1)).unlink(missing_ok=True)
        else:
            names.append(name)
    with tempfile.TemporaryDirectory() as tmp:
        server_list = Path(tmp) / "blocked-server.txt"
        server_list.write_text("".join(n + "\n" for n in names), encoding="utf-8")
        results = _fb(pack, server_list, dest, exclude_file)
    return {**skipped, **results}


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prune")
    p.add_argument("--src", required=True)
    p.add_argument("--dst", required=True)
    p.add_argument("--exclude-file", required=True)
    p.add_argument("--no-kubejs", action="store_true")
    d = sub.add_parser("detect")
    d.add_argument("--log", action="append", required=True)
    d.add_argument("--mods-dir", required=True)
    d.add_argument("--pack", required=True)
    r = sub.add_parser("report")
    r.add_argument("--exclude-file", required=True)
    r.add_argument("--blocked-log", required=True)
    r.add_argument("--pack", required=True)
    b = sub.add_parser("fetch-blocked")
    b.add_argument("--src", required=True)
    b.add_argument("--list", required=True)
    b.add_argument("--dest", required=True)
    b.add_argument("--exclude-file", required=True)
    b.add_argument("--remove-from", action="append", default=[])
    a = ap.parse_args()
    if a.cmd == "report":
        text = report(Path(a.exclude_file), Path(a.blocked_log), Path(a.pack))
        if text:
            print(text)
    elif a.cmd == "fetch-blocked":
        for name, result in fetch_blocked(Path(a.src), Path(a.list), Path(a.dest), Path(a.exclude_file),
                                     tuple(Path(d) for d in a.remove_from)).items():
            print(f"  blocked mod {name}: {result}")
    elif a.cmd == "prune":
        ex = Path(a.exclude_file)
        names = {ln.strip() for ln in ex.read_text().splitlines() if ln.strip()} if ex.exists() else set()
        prune(Path(a.src), Path(a.dst), names, a.no_kubejs)
        print(f"pack copy ready ({len(names)} mod(s) excluded{', pack kubejs/server_scripts/ removed' if a.no_kubejs else ''})",
              file=sys.stderr)
    else:
        for s in detect(a.log, Path(a.mods_dir), Path(a.pack)):
            print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
