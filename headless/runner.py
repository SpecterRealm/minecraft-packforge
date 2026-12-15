"""Start a dedicated NeoForge server with a chosen set of mods and the Pack Forge mod, wait for it to write its capture, stop it.

Layout (all under the pack's workspace, never in the pack's repo):
  workspace/headless/server/         one NeoForge server install (libraries, jvm args), made by `setup`
  workspace/headless/runs/<name>/    a working folder per run: mods/, config/, world, packforge/ (what the mod wrote)
  workspace/<pack>/headless/<name>/  the collected capture files and run.json

The server's EULA is accepted only when the caller passes accept_eula=True (the user's own decision).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import jars as jarmod
from . import overrides as overridemod

ROOT = Path(__file__).resolve().parent.parent
INSTALLER_URL = "https://maven.neoforged.net/releases/net/neoforged/neoforge/{v}/neoforge-{v}-installer.jar"
SERVER_PROPERTIES = {
    "online-mode": "false", "view-distance": "4", "simulation-distance": "4", "spawn-monsters": "false", "spawn-animals": "false",
    "spawn-npcs": "false", "max-tick-time": "-1", "level-type": "minecraft\\:normal", "motd": "Pack Forge capture", "enable-rcon": "false",
}


def install_server(base: Path, version: str, java: str = "java", download=None) -> Path:
    """Download the NeoForge installer and install a server into ``base``. ``download`` is replaceable for tests."""
    base.mkdir(parents=True, exist_ok=True)
    inst = base / f"neoforge-{version}-installer.jar"
    if not inst.exists():
        (download or _download)(INSTALLER_URL.format(v=version), inst)
    subprocess.run([java, "-jar", str(inst), "--installServer", str(base)], cwd=base, check=True, capture_output=True)
    return base


def _download(url: str, dest: Path) -> None:
    import urllib.request
    with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def server_command(base: Path, java: str) -> list[str]:
    """The command NeoForge's own run script uses: jvm args file, the version's args file, then nogui."""
    args = sorted((base / "libraries" / "net" / "neoforged" / "neoforge").glob("*/unix_args.txt"))
    if not args:
        raise FileNotFoundError(f"no NeoForge server install in {base} (run setup first)")
    return [java, "@user_jvm_args.txt", f"@libraries/net/neoforged/neoforge/{args[-1].parent.name}/unix_args.txt", "nogui"]


def prepare(run_dir: Path, base: Path, jar_paths: list[str], packforge_jar: Path, config_from: Path | None, accept_eula: bool,
            exit_after: bool = True, port: int | None = None, trades: bool = False) -> None:
    if run_dir.exists():
        shutil.rmtree(run_dir)
    (run_dir / "mods").mkdir(parents=True)
    for j in [*jar_paths, str(packforge_jar)]:
        shutil.copyfile(j, run_dir / "mods" / Path(j).name)
    if config_from and config_from.is_dir():
        for sub in ("config", "defaultconfigs", "kubejs"):
            if (config_from / sub).is_dir():
                shutil.copytree(config_from / sub, run_dir / sub, ignore=shutil.ignore_patterns("*.bak*", "packforge*"))
    (run_dir / "config").mkdir(exist_ok=True)
    (run_dir / "config" / "packforge.properties").write_text(
        f"auto=all\nexit={'true' if exit_after else 'false'}\nserver.delay=40\ntrades={'true' if trades else 'false'}\n", encoding="utf-8")
    (run_dir / "server.properties").write_text("".join(f"{k}={v}\n" for k, v in {**SERVER_PROPERTIES, **({"server-port": port, "query.port": port} if port else {})}.items()), encoding="utf-8")
    if accept_eula:
        (run_dir / "eula.txt").write_text("eula=true\n", encoding="utf-8")
    for name in ("libraries", "user_jvm_args.txt"):
        src = base / name
        if src.exists() and not (run_dir / name).exists():
            if src.is_dir():
                os.symlink(src, run_dir / name)
            else:
                shutil.copyfile(src, run_dir / name)


def run_server(run_dir: Path, command: list[str], timeout: int = 900, grace: int = 90) -> dict:
    """Run the server until packforge/done.json appears (or it exits, or the time is up). Returns {ok, seconds, problem}."""
    done = run_dir / "packforge" / "done.json"
    log = open(run_dir / "server.log", "wb")
    start = time.time()
    proc = subprocess.Popen(command, cwd=run_dir, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)
    problem = ""
    try:
        while proc.poll() is None and not done.exists() and time.time() - start < timeout:
            time.sleep(1)
        if proc.poll() is None:
            if not done.exists():
                problem = f"timed out after {timeout}s with no capture"
            try:                                   # the mod stops the server itself with exit=true; give it a moment, then ask
                proc.wait(timeout=grace if done.exists() else 1)
            except subprocess.TimeoutExpired:
                try:
                    proc.stdin.write(b"stop\n"); proc.stdin.flush()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    proc.kill()
        if not done.exists() and not problem:
            problem = f"server exited ({proc.returncode}) before it wrote a capture; see server.log"
    finally:
        log.close()
        if proc.stdin:
            proc.stdin.close()
    return {"ok": done.exists(), "seconds": round(time.time() - start), "problem": problem}


def collect(run_dir: Path, dest: Path, meta: dict) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for f in (run_dir / "packforge").glob("*.json"):
        shutil.copyfile(f, dest / f.name)
    if (run_dir / "server.log").exists():
        shutil.copyfile(run_dir / "server.log", dest / "server.log")
    for f in (run_dir / "crash-reports").glob("*.txt"):
        (dest / "crash-reports").mkdir(exist_ok=True)
        shutil.copyfile(f, dest / "crash-reports" / f.name)
    (dest / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


NEEDS = (re.compile(r"Mod ID: '([^']+)', Requested by"), re.compile(r"Mod \S+ requires ([a-z0-9_.-]+) "))


CLASSES = re.compile(r"ClassNotFoundException: ([\w.$]+)")


def needed_from_log(log: Path, idx: dict, have: list[str]) -> list[str]:
    """Mods the server said it was missing (and that are in the folder), so a failed run can be retried with them."""
    try:
        text = Path(log).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    found = []
    for cls in dict.fromkeys(CLASSES.findall(text)):         # an undeclared dependency shows up as a class that cannot be found
        mod = jarmod.mod_with_class(idx, cls)
        if mod and mod not in have and mod not in found:
            found.append(mod)
    for rx in NEEDS:
        for m in rx.finditer(text):
            if m.group(1) in idx and m.group(1) not in have and m.group(1) not in found:
                found.append(m.group(1))
    return found


def one_run(name: str, mod_ids: list[str], idx: dict, *, base: Path, runs_dir: Path, out_dir: Path, packforge_jar: Path,
            java: str, config_from: Path | None, accept_eula: bool, timeout: int = 900, command: list[str] | None = None,
            parts: list[str] | None = None, sets: list[str] | None = None, control: str | None = None, port: int | None = None, trades: bool = False) -> dict:
    jar_paths, included, missing = jarmod.closure(mod_ids, idx)
    meta = {"name": name, "requested": mod_ids, "mods": included, "missing": missing, "parts": parts, "set": sets or [], "control": control}
    if missing:
        meta.update(ok=False, problem="needs mods that are not in the folder: " + ", ".join(missing))
        collect_failed(out_dir / name, meta)
        return meta
    run_dir = runs_dir / name
    extra: list[str] = []
    for _attempt in range(3):                       # a failed start that names missing mods is retried with them added
        jar_paths, included, missing = jarmod.closure([*mod_ids, *extra], idx)
        meta.update(mods=included, missing=missing, added_after_failure=extra)
        prepare(run_dir, base, jar_paths, packforge_jar, config_from, accept_eula, port=port, trades=trades)
        if sets:
            meta["applied"] = overridemod.apply(run_dir, sets)
        res = run_server(run_dir, command or server_command(base, java), timeout)
        more = [] if res["ok"] else needed_from_log(run_dir / "server.log", idx, included)
        if not more:
            break
        extra += more
    meta.update(res)
    if not accept_eula and not res["ok"]:
        meta["problem"] += " (the server needs the EULA accepted: pass --accept-eula)"
    collect(run_dir, out_dir / name, meta)
    if res["ok"]:
        # The scratch server folder (copied jars, a generated world: ~25 MB a run) is never read again once its capture
        # is collected. A failed run keeps it, to look at.
        shutil.rmtree(run_dir, ignore_errors=True)
    return meta


def collect_failed(dest: Path, meta: dict) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
