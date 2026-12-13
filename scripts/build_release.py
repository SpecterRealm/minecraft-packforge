#!/usr/bin/env python3
"""Build the release package: a reproducible source tarball of the checkout plus SHA256SUMS.

Pack Forge is stdlib Python and a static SPA with no build step (no Node, CP-641), so the package is
the source tree. Writes dist/packforge-<version>.tar.gz and dist/SHA256SUMS.

Usage: build_release.py VERSION [--root DIR] [--out DIR]
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import os
import re
import sys
import tarfile
from pathlib import Path

VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
EXCLUDE_DIRS = {".git", "dist", "__pycache__", ".pytest_cache", "node_modules", ".ci-bin"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo"}
EXCLUDE_NAMES = {".DS_Store", ".ci-meta", ".git"}  # .git is a file in a worktree


def package_files(root: Path) -> list[Path]:
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS)
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if name in EXCLUDE_NAMES or p.suffix in EXCLUDE_SUFFIXES or p.is_symlink():
                continue
            files.append(p)
    return files


def build(version: str, root: Path, out: Path) -> Path:
    if not VERSION_RE.match(version):
        raise ValueError(f"version {version!r} is not semver (expected e.g. 0.1.0 or 0.2.0-rc.1)")
    out.mkdir(parents=True, exist_ok=True)
    prefix = f"packforge-{version}"
    mtime = int(os.environ.get("SOURCE_DATE_EPOCH", "0"))

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in package_files(root):
            rel = path.relative_to(root).as_posix()
            info = tarfile.TarInfo(f"{prefix}/{rel}")
            data = path.read_bytes()
            info.size = len(data)
            info.mtime = mtime
            info.mode = 0o755 if os.access(path, os.X_OK) else 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))

    tarball = out / f"{prefix}.tar.gz"
    with open(tarball, "wb") as fh, gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=mtime) as gz:
        gz.write(buf.getvalue())

    digest = hashlib.sha256(tarball.read_bytes()).hexdigest()
    (out / "SHA256SUMS").write_text(f"{digest}  {tarball.name}\n", encoding="utf-8")
    return tarball


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("version")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    out = args.out or args.root / "dist"
    try:
        tarball = build(args.version, args.root.resolve(), out)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"built {tarball} ({tarball.stat().st_size} bytes)")
    print((out / "SHA256SUMS").read_text(encoding="utf-8"), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
