"""Item icons, resolved the way the game does: item id -> model -> (parent chain) -> texture.

The old approach copied textures/item/<name>.png by file name, which misses every block item, every model that
points at a differently named or nested texture, and everything modelled through a parent. Here each item's
models/item/<name>.json (else models/block/<name>.json) is followed through its parents, the first usable texture
(layer0, then the usual face names, then particle) is resolved, and the PNG is copied to <out>/<ns>/<path>.png.
Animated textures are copied whole (a tall strip); the UI shows the top frame.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

PREFERRED = ("layer0", "all", "top", "front", "side", "north", "particle", "texture", "0", "1")
MAX_DEPTH = 10


class Pack:
    """An index of resource files across jars; later jars override earlier ones, like resource pack stacking."""

    def __init__(self, jars: list[Path]):
        self.files: dict[str, tuple[Path, str]] = {}      # 'ns/models/item/x.json' -> (jar, zip entry)
        self._zips: dict[Path, zipfile.ZipFile] = {}
        for jar in jars:
            try:
                zf = zipfile.ZipFile(jar)
            except (zipfile.BadZipFile, OSError):
                continue
            self._zips[jar] = zf
            for entry in zf.namelist():
                parts = entry.split("/", 2)
                if len(parts) == 3 and parts[0] == "assets" and not entry.endswith("/"):
                    ns, rest = parts[1], parts[2]
                    if rest.startswith(("models/", "textures/")):
                        self.files[f"{ns}/{rest}"] = (jar, entry)

    def read(self, key: str) -> bytes | None:
        hit = self.files.get(key)
        if not hit:
            return None
        try:
            return self._zips[hit[0]].read(hit[1])
        except (KeyError, zipfile.BadZipFile):
            return None

    def close(self):
        for z in self._zips.values():
            z.close()


def _split(ref: str, default_ns: str = "minecraft") -> tuple[str, str]:
    ns, sep, path = ref.partition(":")
    return (ns, path) if sep else (default_ns, ref)


class Resolver:
    def __init__(self, pack: Pack):
        self.pack = pack
        self._model_cache: dict[str, dict | None] = {}

    def _model(self, ref: str) -> dict | None:
        ns, path = _split(ref)
        key = f"{ns}/models/{path}.json"
        if key not in self._model_cache:
            raw = self.pack.read(key)
            try:
                self._model_cache[key] = json.loads(raw.decode("utf-8-sig")) if raw else None
            except ValueError:
                self._model_cache[key] = None
        return self._model_cache[key]

    def textures_of(self, ref: str) -> dict[str, str]:
        """Merged texture map along the parent chain; the child wins."""
        merged: dict[str, str] = {}
        chain, seen = ref, set()
        for _ in range(MAX_DEPTH):
            if chain in seen:
                break
            seen.add(chain)
            m = self._model(chain)
            if not m:
                break
            for k, v in (m.get("textures") or {}).items():
                if isinstance(v, str):
                    merged.setdefault(k, v)
            parent = m.get("parent")
            if not isinstance(parent, str):
                break
            chain = parent
        return merged

    def texture_for_model(self, ref: str) -> str | None:
        tex = self.textures_of(ref)
        if not tex:
            return None

        def resolve(v: str) -> str | None:
            for _ in range(MAX_DEPTH):
                if not v.startswith("#"):
                    return v
                v = tex.get(v[1:], "")
                if not v:
                    return None
            return None

        for k in (*PREFERRED, *tex):
            if k in tex:
                r = resolve(tex[k])
                if r and self.pack.files.get(self._tex_key(r)):
                    return r
        return None

    @staticmethod
    def _tex_key(ref: str) -> str:
        ns, path = _split(ref)
        return f"{ns}/textures/{path}.png"

    def icon_for_item(self, item_id: str) -> str | None:
        """Resource key ('ns/textures/…png') of the item's icon, or None."""
        ns, _, path = item_id.partition(":")
        for model in (f"{ns}:item/{path}", f"{ns}:block/{path}"):
            r = self.texture_for_model(model)
            if r:
                return self._tex_key(r)
        for guess in (f"item/{path}", f"block/{path}", f"block/{path}_top", f"block/{path}_front",
                      f"block/{path}_side", f"item/{path}_icon"):
            if f"{ns}/textures/{guess}.png" in self.pack.files:
                return f"{ns}/textures/{guess}.png"
        return None


def build_icons(item_ids, jars: list[Path], out_dir: Path) -> tuple[int, list[str]]:
    """Copy one icon per item into out_dir/<ns>/<path>.png. Returns (written, unresolved item ids)."""
    pack = Pack(jars)
    res = Resolver(pack)
    written, missing = 0, []
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        for iid in item_ids:
            if ":" not in iid:
                continue
            key = res.icon_for_item(iid)
            data = pack.read(key) if key else None
            if data is None:
                missing.append(iid)
                continue
            ns, _, path = iid.partition(":")
            dest = out_dir / ns / (path + ".png")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            written += 1
    finally:
        pack.close()
    return written, missing
