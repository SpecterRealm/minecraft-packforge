#!/usr/bin/env python3
"""Publish release assets to this repository's GitHub Release for a tag (PF-3). Stdlib only.

Creates the release for TAG if it does not exist (a tag with a pre-release suffix, such as v0.2.0-rc.1,
becomes a pre-release), then uploads each FILE, replacing an asset of the same name.

The token is read from GITHUB_TOKEN (in CI, the k8s Secret described in .woodpecker/release.yaml).
It needs Contents: write on this one repository. It is never printed.

Usage: publish_release.py --repo OWNER/NAME --tag vX.Y.Z [--dry-run] FILE...
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"


class GitHub:
    def __init__(self, token: str):
        self.token = token

    def request(self, method: str, url: str, body: bytes | None = None, content_type: str = "application/json"):
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("Authorization", f"Bearer {self.token}")
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        req.add_header("User-Agent", "packforge-release")
        if body is not None:
            req.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
                return resp.status, (json.loads(data) if data else None)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:500]
            return e.code, {"error": detail}


def is_prerelease(tag: str) -> bool:
    return "-" in tag


def publish(gh: GitHub, repo: str, tag: str, files: list[Path]) -> str:
    status, rel = gh.request("GET", f"{API}/repos/{repo}/releases/tags/{urllib.parse.quote(tag)}")
    if status == 404:
        body = json.dumps({
            "tag_name": tag,
            "name": tag,
            "prerelease": is_prerelease(tag),
            "generate_release_notes": True,
        }).encode()
        status, rel = gh.request("POST", f"{API}/repos/{repo}/releases", body)
        if status != 201:
            raise RuntimeError(f"create release {tag}: HTTP {status} {rel}")
        print(f"created release {tag}")
    elif status != 200:
        raise RuntimeError(f"read release {tag}: HTTP {status} {rel}")
    else:
        print(f"release {tag} exists; replacing assets of the same name")

    existing = {a["name"]: a["id"] for a in rel.get("assets", [])}
    for path in files:
        if path.name in existing:
            status, err = gh.request("DELETE", f"{API}/repos/{repo}/releases/assets/{existing[path.name]}")
            if status != 204:
                raise RuntimeError(f"delete old asset {path.name}: HTTP {status} {err}")
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        url = f"{UPLOADS}/repos/{repo}/releases/{rel['id']}/assets?name={urllib.parse.quote(path.name)}"
        status, asset = gh.request("POST", url, path.read_bytes(), ctype)
        if status != 201:
            raise RuntimeError(f"upload {path.name}: HTTP {status} {asset}")
        print(f"uploaded {path.name} ({path.stat().st_size} bytes)")
    return rel["html_url"]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True, help="OWNER/NAME")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--dry-run", action="store_true", help="check inputs and print the plan; no API calls")
    ap.add_argument("files", nargs="+", type=Path)
    args = ap.parse_args(argv)

    missing = [str(f) for f in args.files if not f.is_file()]
    if missing:
        print(f"error: missing files: {', '.join(missing)}", file=sys.stderr)
        return 2
    if args.dry_run:
        kind = "pre-release" if is_prerelease(args.tag) else "release"
        print(f"dry run: would publish {kind} {args.tag} on {args.repo} with:")
        for f in args.files:
            print(f"  {f.name} ({f.stat().st_size} bytes)")
        return 0

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print("error: GITHUB_TOKEN is not set", file=sys.stderr)
        return 2
    try:
        url = publish(GitHub(token), args.repo, args.tag, args.files)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"published: {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
