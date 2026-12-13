"""load-report command: startup time, errors and warnings per mod from a Minecraft latest.log (CP-535).

Reads one or more session logs, from files or from Loki, and reports

* total startup time and the time in each loading phase (log timestamps),
* per-mod time: what the log says (a mod's own ``Done in 58 ms`` style line) and
  its activity span on the mod-loading threads (a proxy, not a profile),
* errors and warnings per mod (by logger name), with the top messages,
* a ranked table: mod, time, errors, warnings.

The log gives no true per-mod construction time. ``span_ms`` is the first to
last log line of a logger on a ``modloading-worker`` thread: a mod that logs
once reads 0, and a mod whose lines are spread out while others run reads
long. Treat it as a pointer for a profiler, not a measurement.

Read-only. Loki mode only runs a GET against ``query_range``.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable

# [11Dec2026 21:56:16.639] [main/INFO] [cpw.mods.modlauncher.Launcher/MODLAUNCHER]: message
_LINE = re.compile(
    r"^\[(?P<ts>\d{1,2}[A-Za-z]{3}\d{4} \d{2}:\d{2}:\d{2}\.\d{3})\] "
    r"\[(?P<thread>[^\]]+)/(?P<level>[A-Z]+)\] "
    r"\[(?P<logger>[^\]]*)\]: (?P<msg>.*)$"
)
_TS_FMT = "%d%b%Y %H:%M:%S.%f"
_SELF_TIME = re.compile(
    r"\b(?:done|loaded|took|finished|completed|initiali[sz]ed|ready)\b.*?\b(?:in|took|after)?\s*"
    r"(?P<n>\d+(?:\.\d+)?)\s*(?P<u>ms|s|sec|seconds)\b",
    re.IGNORECASE,
)
_WORKER = "modloading-worker"
# Logger names that are the game or the loader, not a mod. They stay in the table
# (they hold most of the errors) but are marked so a reader does not read them as a mod.
_PLATFORM = re.compile(
    r"^(net\.minecraft|com\.mojang|cpw\.mods|net\.neoforged|org\.spongepowered|mixin|minecraft|"
    r"STDOUT|STDERR|Render|Sound|Datafixer|com\.sun|io\.netty|org\.apache|java|jdk|"
    r"ModernFix|FML|neoforge)",
    re.IGNORECASE,
)
# End of startup: first of these, else the last line.
_READY = re.compile(r"Sound engine started|Created: \d+x\d+x\d+ minecraft:textures/atlas/blocks")


class Entry:
    __slots__ = ("t", "thread", "level", "logger", "msg")

    def __init__(self, t: float, thread: str, level: str, logger: str, msg: str):
        self.t, self.thread, self.level, self.logger, self.msg = t, thread, level, logger, msg


def parse(lines: Iterable[str]) -> list[Entry]:
    """Header lines only; stack-trace and continuation lines are skipped.

    The timestamp carries the date, so a launch that crosses midnight needs no special case.
    """
    out: list[Entry] = []
    for raw in lines:
        m = _LINE.match(raw.rstrip("\n"))
        if not m:
            continue
        try:
            t = datetime.strptime(m["ts"], _TS_FMT).timestamp()
        except ValueError:
            continue
        logger = m["logger"]
        name = logger.rsplit("/", 1)[0] if "/" in logger else logger
        out.append(Entry(t, m["thread"], m["level"], name.strip() or "(none)", m["msg"]))
    return out


def phases(entries: list[Entry]) -> dict:
    """Total startup and time per loading phase, from first-seen markers."""
    if not entries:
        return {"total_s": 0.0, "end_marker": None, "phases": []}
    t0 = entries[0].t
    starts: list[tuple[str, float]] = [("launch", t0)]

    def first(pred: Callable[[Entry], bool]) -> float | None:
        for e in entries:
            if pred(e):
                return e.t
        return None

    for name, pred in (
        ("mod discovery", lambda e: e.logger.endswith("ModDiscoverer")),
        ("mod loading", lambda e: e.thread.startswith(_WORKER)),
        ("client init", lambda e: e.thread == "Render thread"),
    ):
        t = first(pred)
        if t is not None and t >= starts[-1][1]:
            starts.append((name, t))
    end = first(lambda e: bool(_READY.search(e.msg)))
    end_marker = "ready marker" if end is not None else "last log line"
    if end is None:
        end = entries[-1].t
    rows = []
    for i, (name, t) in enumerate(starts):
        nxt = starts[i + 1][1] if i + 1 < len(starts) else end
        rows.append({"phase": name, "start_s": round(t - t0, 3), "seconds": round(max(0.0, min(nxt, end) - t), 3)})
    return {"total_s": round(end - t0, 3), "end_marker": end_marker, "phases": rows}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def id_map(assignment_path: str | None) -> dict[str, str]:
    """Normalised mod id or name -> mod id, from tools/series/mod-assignment.json."""
    if not assignment_path:
        return {}
    data = json.loads(Path(assignment_path).read_text())
    out: dict[str, str] = {}
    for key, mod in data.get("mods", {}).items():
        ids = mod.get("ids") or []
        canon = ids[0] if ids else key
        for k in [key, mod.get("name", ""), *ids]:
            if k:
                out[_norm(k)] = canon
    return out


def _shape(msg: str) -> str:
    msg = re.sub(r"0x[0-9a-fA-F]+|\b\d+(?:\.\d+)?\b", "N", msg)
    msg = re.sub(r"(?:/[\w.\-]+){2,}", "<path>", msg)
    return msg[:160]


def analyze(entries: list[Entry], ids: dict[str, str] | None = None, top_messages: int = 3) -> dict:
    ids = ids or {}
    mods: dict[str, dict] = {}

    def rec(logger: str) -> dict:
        mid = ids.get(_norm(logger), logger)
        r = mods.get(mid)
        if r is None:
            r = mods[mid] = {
                "mod": mid, "platform": bool(_PLATFORM.match(logger)) and mid == logger,
                "errors": 0, "warnings": 0, "lines": 0,
                "reported_ms": None, "span_ms": 0.0, "_w0": None, "_w1": None,
                "_msgs": Counter(), "loggers": set(),
            }
        r["loggers"].add(logger)
        return r

    for e in entries:
        r = rec(e.logger)
        r["lines"] += 1
        if e.level in ("ERROR", "FATAL"):
            r["errors"] += 1
            r["_msgs"][("ERROR", _shape(e.msg))] += 1
        elif e.level == "WARN":
            r["warnings"] += 1
            r["_msgs"][("WARN", _shape(e.msg))] += 1
        if e.thread.startswith(_WORKER):
            r["_w0"] = e.t if r["_w0"] is None else min(r["_w0"], e.t)
            r["_w1"] = e.t if r["_w1"] is None else max(r["_w1"], e.t)
        m = _SELF_TIME.search(e.msg)
        if m:
            ms = float(m["n"]) * (1.0 if m["u"].lower() == "ms" else 1000.0)
            r["reported_ms"] = (r["reported_ms"] or 0.0) + ms

    rows = []
    for r in mods.values():
        if r["_w0"] is not None:
            r["span_ms"] = round((r["_w1"] - r["_w0"]) * 1000.0, 1)
        r["top_messages"] = [
            {"level": lv, "count": n, "message": msg} for (lv, msg), n in r["_msgs"].most_common(top_messages)
        ]
        r["loggers"] = sorted(r["loggers"])
        if r["reported_ms"] is not None:
            r["reported_ms"] = round(r["reported_ms"], 1)
        for k in ("_w0", "_w1", "_msgs"):
            del r[k]
        rows.append(r)
    # Cost order: the larger of reported time and activity span, then errors, then warnings.
    for r in rows:
        r["cost_ms"] = max(r["reported_ms"] or 0.0, r["span_ms"])
    rows.sort(key=lambda r: (-r["cost_ms"], -r["errors"], -r["warnings"], r["mod"]))
    return {
        "lines_parsed": len(entries),
        "levels": dict(Counter(e.level for e in entries)),
        "mods": rows,
    }


def report(entries: list[Entry], ids: dict[str, str] | None = None) -> dict:
    out = analyze(entries, ids)
    out["startup"] = phases(entries)
    return out


# --- sources -----------------------------------------------------------------

def read_file(path: str) -> list[str]:
    return Path(path).read_text(errors="replace").splitlines()


def session_window_ns(session: str) -> tuple[int, int]:
    """A bounded query range from a session label such as 20261211T215616.

    The label is the Mac's local launch time. Read as UTC it is off by the zone offset
    (at most 14 h), so the window starts a day before it and ends three days after it:
    four days, far under Loki's max_query_length (721 h by default).
    """
    try:
        t = datetime.strptime(session, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        raise ValueError(f"session label {session!r} is not YYYYMMDDTHHMMSS") from None
    return int((t - 86400) * 1e9), int((t + 3 * 86400) * 1e9)


def fetch_loki(
    url: str, pack: str, session: str, *, get: Callable[[str], dict] | None = None, page: int = 5000,
) -> list[str]:
    """Pull one session's lines, oldest first, with GET query_range (read-only).

    The selector is the one CP-459 ships: job="mac", source="prism", pack, session.
    """
    get = get or _http_get
    start_ns, end_ns = session_window_ns(session)
    sel = '{job="mac", source="prism", pack="%s", session="%s"}' % (pack, session)
    lines: list[str] = []
    cursor = start_ns
    while True:
        q = urllib.parse.urlencode({
            "query": sel, "limit": page, "direction": "forward", "start": cursor, "end": end_ns,
        })
        data = get(url.rstrip("/") + "/loki/api/v1/query_range?" + q)
        batch = [(int(ts), line) for s in data["data"]["result"] for ts, line in s["values"]]
        if not batch:
            break
        batch.sort()
        lines.extend(line for _, line in batch)
        if len(batch) < page:
            break
        cursor = batch[-1][0] + 1
    return lines


def _http_get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 (operator-supplied URL, GET only)
        return json.loads(r.read())


# --- output ------------------------------------------------------------------

def _fmt_ms(v) -> str:
    return "-" if v is None else f"{v:,.0f}"


def render(name: str, rep: dict, top: int) -> str:
    out = [f"== {name} ==", ""]
    st = rep["startup"]
    out.append(f"Startup: {st['total_s']:.1f} s (to {st['end_marker']}); {rep['lines_parsed']} log lines, levels {rep['levels']}")
    out.append("")
    out.append("Phases")
    for p in st["phases"]:
        out.append(f"  {p['phase']:<16} +{p['start_s']:>8.1f} s  {p['seconds']:>8.1f} s")
    out.append("")
    out.append("Per-mod timing: 'reported' is the mod's own 'done in N ms' style line; 'span' is first to last")
    out.append("log line on a modloading-worker thread (a proxy; the log has no true per-mod construction time).")
    out.append("")
    out.append(f"{'#':>3}  {'mod / logger':<34} {'reported ms':>11} {'span ms':>9} {'errors':>6} {'warns':>6}")
    for i, r in enumerate(rep["mods"][:top], 1):
        tag = " *" if r["platform"] else ""
        out.append(f"{i:>3}  {(r['mod'] + tag):<34} {_fmt_ms(r['reported_ms']):>11} {r['span_ms']:>9,.0f} {r['errors']:>6} {r['warnings']:>6}")
    out.append("  (* game or loader logger, not a mod)")
    noisy = [r for r in rep["mods"] if r["errors"] or r["warnings"]]
    noisy.sort(key=lambda r: (-r["errors"], -r["warnings"], r["mod"]))
    out.append("")
    out.append("Errors and warnings, top messages")
    for r in noisy[:top]:
        out.append(f"  {r['mod']}: {r['errors']} errors, {r['warnings']} warnings")
        for m in r["top_messages"]:
            out.append(f"    {m['count']:>4}x {m['level']:<5} {m['message']}")
    return "\n".join(out)


def render_compare(names: list[str], reps: list[dict], top: int) -> str:
    out = ["== Stability across sessions ==", ""]
    out.append("Startup seconds: " + ", ".join(f"{n}={r['startup']['total_s']:.1f}" for n, r in zip(names, reps)))
    out.append("")
    keys: dict[str, float] = defaultdict(float)
    for r in reps:
        for m in r["mods"]:
            keys[m["mod"]] += m["errors"] + m["warnings"] + m["span_ms"] / 1000.0
    pick = [k for k, _ in sorted(keys.items(), key=lambda kv: (-kv[1], kv[0]))[:top]]
    ids = [f"S{i}" for i in range(1, len(names) + 1)]
    out.extend(f"  {i} = {n}" for i, n in zip(ids, names))
    out.append("")
    head = f"{'mod / logger':<34}" + "".join(f" {i + ' errors':>10} {i + ' warns':>9} {i + ' span ms':>11}" for i in ids)
    out.append(head)
    for k in pick:
        cells = []
        for r in reps:
            m = next((x for x in r["mods"] if x["mod"] == k), None)
            cells.append(f" {m['errors'] if m else 0:>10} {m['warnings'] if m else 0:>9} {(m['span_ms'] if m else 0):>11,.0f}")
        out.append(f"{k:<34}" + "".join(cells))
    return "\n".join(out)


_SESSION_DIR = re.compile(r"^\d{8}T\d{6}$")


def file_labels(files: list[str]) -> list[str]:
    """One distinct label per file: the session folder when it is one, else the path.

    A Prism instance log is always <instance>/logs/latest.log, so the last two path
    parts alone would collide; a collision falls back to the whole path, then to a counter.
    """
    labels = []
    for f in files:
        p = Path(f)
        labels.append(p.parent.name if _SESSION_DIR.match(p.parent.name) else p.as_posix())
    seen: Counter = Counter()
    out = []
    for lab in labels:
        seen[lab] += 1
        out.append(lab if labels.count(lab) == 1 else f"{lab}#{seen[lab]}")
    return out


def run(files: list[str], loki_url: str | None, pack: str, sessions: list[str], assignment: str | None, top: int, output_format: str) -> int:
    sources: list[tuple[str, list[str]]] = [(label, read_file(f)) for label, f in zip(file_labels(files), files)]
    if sessions:
        if not loki_url:
            print("error: --session needs --loki-url (or give --file)", file=sys.stderr)
            return 2
        for s in sessions:
            try:
                sources.append((s, fetch_loki(loki_url, pack, s)))
            except ValueError as e:
                print(f"error: {e}", file=sys.stderr)
                return 2
    if not sources:
        print("error: give --file or --loki-url with --session", file=sys.stderr)
        return 2
    ids = id_map(assignment)
    names = [n for n, _ in sources]
    reps = [report(parse(lines), ids) for _, lines in sources]
    if output_format == "json":
        print(json.dumps({"sessions": dict(zip(names, reps))}, indent=2))
        return 0
    print("\n\n".join(render(n, r, top) for n, r in zip(names, reps)))
    if len(reps) > 1:
        print("\n" + render_compare(names, reps, top))
    return 0
