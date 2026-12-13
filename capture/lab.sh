#!/usr/bin/env bash
# modpack-lab: boot a packwiz modpack on a headless server in Docker and snapshot what the server really loaded.
#
#   lab.sh doctor   [--pack DIR] [--out DIR] [--capture DIR]
#   lab.sh snapshot [--pack DIR] [--out DIR] [--capture DIR] [--baseline] [--memory 8G] [--timeout 1200]
#                   [--port 8099] [--accept-eula] [--direct]
#
# Needs: docker (running), python3, a packwiz pack (pack.toml + index.toml) that includes KubeJS.
# --direct (or LAB_DIRECT=1): no Docker. Run it inside the itzg/minecraft-server image itself (the Woodpecker
#         capture job does): the server starts as a child process from /start, its files live in /data, and the
#         pack is served on 127.0.0.1. Needs python3 and java in the image instead of docker on the host.
# Writes: <capture>/current.json (recipes + resolved tags + meta), rotated: current -> previous, at most
#         baseline.json, current.json and previous.json (default folder: <pack>/capture, git-ignored).
#         --baseline runs with kubejs/server_scripts/ removed (data/ and startup_scripts/ kept) and replaces baseline.json only.
#         <out>/server/ (server files, logs), <out>/lab.log
# Not needed: Prism, the game client, packwiz.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CMD="${1:-}"; [[ $# -gt 0 ]] && shift || true

PACK="$PWD"; OUT=""; CAPTURE=""; BASELINE=""; MEMORY="8G"; TIMEOUT=1200; PORT=8099
ACCEPT_EULA="${MC_EULA:-}"
DIRECT="${LAB_DIRECT:-}"
DATA_DIR="${LAB_DATA_DIR:-/data}"      # direct mode: where the image keeps the server files
START_CMD="${LAB_START_CMD:-/start}"   # direct mode: the image's entrypoint script
IMAGE="${LAB_IMAGE:-itzg/minecraft-server:java21}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --pack) PACK="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --capture) CAPTURE="$2"; shift 2 ;;
    --baseline) BASELINE=1; shift ;;
    --memory) MEMORY="$2"; shift 2 ;;
    --timeout) TIMEOUT="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --accept-eula) ACCEPT_EULA=true; shift ;;
    --direct) DIRECT=1; shift ;;
    -h|--help) sed -n 2,19p "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
PACK="$(cd "$PACK" 2>/dev/null && pwd || echo "$PACK")"
OUT="${OUT:-$PACK/.lab}"
CAPTURE="${CAPTURE:-$PACK/capture}"

FAILS=0
ok()   { printf '  ok    %s\n' "$*"; }
warn() { printf '  WARN  %s\n' "$*"; }
bad()  { printf '  FAIL  %s\n' "$*"; FAILS=$((FAILS + 1)); }
toml_get() { sed -n "s/^$1 *= *\"\(.*\)\"/\1/p" "$PACK/pack.toml" | head -1; }

doctor() {
  echo "modpack-lab doctor (pack: $PACK, out: $OUT)"
  if [[ -n "$DIRECT" ]]; then
    [[ -x "$START_CMD" ]] && ok "direct mode: server entrypoint $START_CMD found" \
      || bad "direct mode: $START_CMD not found or not executable (run this inside the itzg/minecraft-server image)"
    command -v java >/dev/null 2>&1 && ok "java installed" || bad "java not found (direct mode runs inside the server image)"
    [[ -d "$DATA_DIR" && -w "$DATA_DIR" ]] && ok "server data folder writable: $DATA_DIR" \
      || bad "cannot write to the server data folder $DATA_DIR (use LAB_DATA_DIR)"
  elif command -v docker >/dev/null 2>&1; then
    ok "docker installed"
    if docker info >/dev/null 2>&1; then ok "docker daemon running"
    else bad "docker is installed but not running (start Docker Desktop / the docker service)"; fi
  else bad "docker not found (install Docker: https://docs.docker.com/get-docker/)"; fi
  command -v python3 >/dev/null 2>&1 && ok "python3 installed" || bad "python3 not found"
  if [[ -f "$PACK/pack.toml" && -f "$PACK/index.toml" ]]; then
    ok "packwiz pack found ($(toml_get name))"
    [[ -n "$(toml_get minecraft)" && -n "$(toml_get neoforge)" ]] \
      && ok "versions: minecraft $(toml_get minecraft), neoforge $(toml_get neoforge)" \
      || bad "pack.toml has no [versions] minecraft/neoforge (this prototype supports NeoForge packs only)"
    if ls "$PACK"/mods/kubejs.pw.toml >/dev/null 2>&1; then ok "KubeJS is in the pack (the exporter needs it)"
    else bad "mods/kubejs.pw.toml not found: the exporter is a KubeJS script, so the pack must include KubeJS"; fi
    warn "index.toml is served as-is: run 'packwiz refresh' first if you changed files"
  else bad "no pack.toml and index.toml in $PACK (use --pack DIR)"; fi
  if mkdir -p "$OUT" 2>/dev/null && [[ -w "$OUT" ]]; then ok "output folder writable: $OUT"
  else bad "cannot write to the output folder $OUT (use --out DIR)"; fi
  if mkdir -p "$CAPTURE" 2>/dev/null && [[ -w "$CAPTURE" ]]; then
    ok "capture folder writable: $CAPTURE"
    if git -C "$CAPTURE" rev-parse --git-dir >/dev/null 2>&1; then
      git -C "$CAPTURE" check-ignore -q "$CAPTURE" 2>/dev/null \
        && ok "capture folder is git-ignored" \
        || bad "capture folder is inside a git repo and not git-ignored (snapshots are never committed)"
    fi
  else bad "cannot write to the capture folder $CAPTURE (use --capture DIR)"; fi
  local mem_gb=""
  if [[ -n "$DIRECT" && -r /sys/fs/cgroup/memory.max ]] && [[ "$(cat /sys/fs/cgroup/memory.max)" =~ ^[0-9]+$ ]]; then
    mem_gb=$(( $(cat /sys/fs/cgroup/memory.max) / 1073741824 ))   # the pod's own limit, not the node's RAM
  elif [[ -r /proc/meminfo ]]; then mem_gb=$(awk '/MemTotal/ {printf "%d", $2/1048576}' /proc/meminfo)
  elif command -v sysctl >/dev/null 2>&1; then mem_gb=$(( $(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1073741824 )); fi
  if [[ -n "$mem_gb" && "$mem_gb" -gt 0 ]]; then
    local need=12; [[ -n "$DIRECT" && "${MEMORY%[Gg]}" =~ ^[0-9]+$ ]] && need=$(( ${MEMORY%[Gg]} + 2 ))   # heap plus JVM overhead
    [[ "$mem_gb" -ge "$need" ]] && ok "${mem_gb} GB RAM available (server asks for $MEMORY)" \
      || warn "only ${mem_gb} GB RAM here; the server asks for $MEMORY (needs about ${need} GB; Docker Desktop also caps its own memory)"
  fi
  if command -v lsof >/dev/null 2>&1 && lsof -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    bad "port $PORT is already in use (use --port N)"; else ok "port $PORT free"; fi
  [[ "$ACCEPT_EULA" == "true" ]] && ok "Minecraft EULA accepted (--accept-eula / MC_EULA=true)" \
    || warn "EULA not accepted yet: snapshot needs --accept-eula (https://aka.ms/MinecraftEULA)"
  echo
  [[ $FAILS -eq 0 ]] && echo "ready." || { echo "$FAILS problem(s) to fix."; return 1; }
}

snapshot() {
  doctor
  [[ "$ACCEPT_EULA" == "true" ]] || { echo "Pass --accept-eula to accept the Minecraft EULA (https://aka.ms/MinecraftEULA)." >&2; exit 1; }
  name="modpack-lab-$$"; srv="$OUT/server"; served="$OUT/pack-served"; excl="$OUT/exclude-mods.txt"
  blocked_log="$OUT/blocked-fetch.log"
  [[ -n "$DIRECT" ]] && srv="$DATA_DIR"
  local round=0 max_rounds=10 status=""
  http_pid=""; srv_pid=""
  # Stop the server: a docker container, or (direct mode) the entrypoint process, which stops Minecraft gracefully on TERM.
  stop_server() {
    if [[ -n "$DIRECT" ]]; then
      if [[ -n "${srv_pid:-}" ]] && kill -0 "$srv_pid" 2>/dev/null; then
        kill -TERM "$srv_pid" 2>/dev/null || true
        local t=0; while kill -0 "$srv_pid" 2>/dev/null && [[ $t -lt "${1:-60}" ]]; do sleep 1; t=$((t + 1)); done
        kill -KILL "$srv_pid" 2>/dev/null || true
      fi
      srv_pid=""
    else
      docker stop -t "${1:-60}" "$name" >/dev/null 2>&1 || true
    fi
  }
  stop_all() {
    [[ -n "${http_pid:-}" ]] && kill "$http_pid" 2>/dev/null || true
    http_pid=""
    if [[ -n "$DIRECT" ]]; then stop_server 10; else docker rm -f "$name" >/dev/null 2>&1 || true; fi
  }
  trap stop_all EXIT
  # Memory the whole container used (cgroup v2); direct mode runs in a pod, so this is the figure to compare with its limit.
  report_memory() {
    [[ -n "$DIRECT" && -r /sys/fs/cgroup/memory.peak ]] || return 0
    local limit; limit="$(cat /sys/fs/cgroup/memory.max 2>/dev/null || echo unknown)"
    echo "peak memory: $(( $(cat /sys/fs/cgroup/memory.peak) / 1048576 )) MiB (container limit: $([[ "$limit" =~ ^[0-9]+$ ]] && echo "$(( limit / 1048576 )) MiB" || echo "$limit"))"
  }

  local prune_args=()
  if [[ -n "$BASELINE" ]]; then
    prune_args=(--no-kubejs)
    echo "baseline run: pack kubejs/server_scripts/ removed; data/ and startup_scripts/ kept so the server loads"
  fi
  if [[ -n "$DIRECT" ]]; then
    mkdir -p "$srv" "$OUT/extra-mods"
    find "$srv" -mindepth 1 -not -path "$srv/mods" -not -path "$srv/mods/*" -delete   # keep mods cache; packwiz installer checks hashes
  else
    # Preserve mods/ across runs so packwiz installer only re-downloads changed mods.
    if [[ -d "$srv/mods" ]]; then
      _mods_tmp="${OUT}/.mods-cache-tmp"
      mv "$srv/mods" "$_mods_tmp"
      rm -rf "$srv"
      mkdir -p "$srv"
      mv "$_mods_tmp" "$srv/mods"
    else
      rm -rf "$srv"
    fi
  fi
  mkdir -p "$srv/kubejs/server_scripts" "$srv/kubejs/lab_export" "$OUT/extra-mods"; touch "$excl"; : >"$blocked_log"
  # Mods the CurseForge API blocks cannot be installed by the server; fetch them from the file CDN (hash checked) instead.
  if [[ -f "$PACK/blocked-mods.txt" ]]; then
    echo "mods blocked from the CurseForge API (blocked-mods.txt): fetching them from the CDN"
    # A client-side blocked mod's jar left by an earlier run is deleted from every folder the server loads mods from.
    local remove_from=(--remove-from "$srv/mods")
    [[ -n "$DIRECT" ]] && remove_from+=(--remove-from "${LAB_MODS_DIR:-/mods}")
    python3 "$HERE/packtool.py" fetch-blocked --src "$PACK" --list "$PACK/blocked-mods.txt" --dest "$OUT/extra-mods" \
      --exclude-file "$excl" "${remove_from[@]}" | tee "$blocked_log"
    # Put the jars straight into the server's mods folder too, so they load whatever the image does with /mods
    # (Enhanced Genetics and AE2 Import Card were missing from the first capture.)
    if compgen -G "$OUT/extra-mods/*.jar" >/dev/null; then mkdir -p "$srv/mods" && cp "$OUT"/extra-mods/*.jar "$srv/mods/"; fi
  fi
  # The image copies whatever is in /mods into the server's mods folder at start (the docker run mounts it read-only).
  if [[ -n "$DIRECT" ]] && compgen -G "$OUT/extra-mods/*.jar" >/dev/null; then mkdir -p "${LAB_MODS_DIR:-/mods}" && cp "$OUT"/extra-mods/*.jar "${LAB_MODS_DIR:-/mods}/"; fi
  cp "$HERE/export/zz_lab_export.js" "$srv/kubejs/server_scripts/zz_lab_export.js"

  while :; do
    round=$((round + 1))
    # Serve a copy of the pack without the mods in the exclude file (the original pack is not touched).
    python3 "$HERE/packtool.py" prune --src "$PACK" --dst "$served" --exclude-file "$excl" ${prune_args[@]+"${prune_args[@]}"}
    echo "round $round: serving the pack on port $PORT and starting the server (first run downloads the image and mods)"
    if [[ -n "$DIRECT" ]]; then
      python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$served" >"$OUT/http.log" 2>&1 &
      http_pid=$!
      # The server fetches the pack the moment it starts, so wait until the pack server answers (up to 15 s).
      for _ in $(seq 1 30); do
        python3 -c 'import socket,sys; socket.create_connection(("127.0.0.1", int(sys.argv[1])), 1).close()' "$PORT" 2>/dev/null && break
        sleep 0.5
      done
      # Same settings as the docker run below; the image's entrypoint reads them from the environment.
      env EULA=TRUE TYPE=NEOFORGE \
        VERSION="$(toml_get minecraft)" NEOFORGE_VERSION="$(toml_get neoforge)" \
        PACKWIZ_URL="http://127.0.0.1:$PORT/pack.toml" \
        MEMORY="$MEMORY" ONLINE_MODE=FALSE LEVEL_TYPE=minecraft:flat \
        VIEW_DISTANCE=2 SIMULATION_DISTANCE=2 SPAWN_PROTECTION=0 ENABLE_RCON=false \
        "$START_CMD" >"$OUT/lab.log" 2>&1 &
      srv_pid=$!
    else
      python3 -m http.server "$PORT" --bind 0.0.0.0 --directory "$served" >"$OUT/http.log" 2>&1 &
      http_pid=$!
      docker rm -f "$name" >/dev/null 2>&1 || true
      docker run -d --name "$name" \
        --add-host=host.docker.internal:host-gateway \
        -e EULA=TRUE -e TYPE=NEOFORGE \
        -e VERSION="$(toml_get minecraft)" -e NEOFORGE_VERSION="$(toml_get neoforge)" \
        -e PACKWIZ_URL="http://host.docker.internal:$PORT/pack.toml" \
        -e MEMORY="$MEMORY" -e ONLINE_MODE=FALSE -e LEVEL_TYPE=minecraft:flat \
        -e VIEW_DISTANCE=2 -e SIMULATION_DISTANCE=2 -e SPAWN_PROTECTION=0 -e ENABLE_RCON=false \
        -e UID="$(id -u)" -e GID="$(id -g)" \
        -v "$srv:/data" -v "$OUT/extra-mods:/mods:ro" \
        "$IMAGE" >/dev/null
    fi

    local waited=0; status=timeout
    while [[ $waited -lt $TIMEOUT ]]; do
      if grep -qs '\[LABDUMP\] done' "$srv/logs/kubejs/server.log" "$srv/logs/latest.log" 2>/dev/null; then status=done; break; fi
      if [[ -n "$DIRECT" ]]; then
        kill -0 "$srv_pid" 2>/dev/null || { status=exited; break; }
        # A heartbeat in direct mode, where there is no docker to follow: shows in the Woodpecker step log.
        if [[ $((waited % 60)) -eq 0 && $waited -gt 0 ]]; then echo "  ${waited}s: $(tail -n 1 "$OUT/lab.log" 2>/dev/null | cut -c1-160)"; fi
      elif [[ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null)" != "true" ]]; then status=exited; break; fi
      sleep "${LAB_POLL:-5}"; waited=$((waited + ${LAB_POLL:-5}))
    done
    [[ -n "$DIRECT" ]] || docker logs "$name" >"$OUT/lab.log" 2>&1 || true
    [[ -n "$DIRECT" ]] && report_memory
    [[ -n "$http_pid" ]] && kill "$http_pid" 2>/dev/null || true; http_pid=""
    [[ "$status" == "done" ]] && break

    if [[ "$status" == "exited" && $round -lt $max_rounds ]]; then
      srv_pid=""
      local found
      found="$(python3 "$HERE/packtool.py" detect --log "$OUT/lab.log" --mods-dir "$srv/mods" --pack "$PACK/mods" || true)"
      found="$(comm -13 <(sort -u "$excl") <(printf '%s\n' "$found" | sort -u) | sed '/^$/d')"
      if [[ -n "$found" ]]; then
        echo "mods the server cannot load (client classes on a dedicated server); leaving them out and trying again:"
        printf '  %s\n' $found
        printf '%s\n' $found >>"$excl"
        continue
      fi
    fi
    echo "the server $( [[ $status == exited ]] && echo stopped || echo "timed out after ${TIMEOUT}s" ) before the dump finished. Last log lines:" >&2
    tail -60 "$OUT/lab.log" >&2
    echo "(full log: $OUT/lab.log; if a mod could not be downloaded, put its jar in $OUT/extra-mods/ and run again)" >&2
    exit 1
  done

  echo "dump finished; stopping the server"
  stop_server 60
  report_memory
  python3 "$HERE/capture.py" finalize --pack "$PACK" --capture "$CAPTURE" \
    --raw "$srv/kubejs/lab_export/raw.json" --server "$srv" \
    --log "$srv/logs/kubejs/server.log" --log "$srv/logs/latest.log" ${BASELINE:+--baseline}
  python3 "$HERE/packtool.py" report --exclude-file "$excl" --blocked-log "$blocked_log" --pack "$PACK/mods"
  echo "capture folder: $CAPTURE ($(cd "$CAPTURE" && ls *.json 2>/dev/null | tr '\n' ' '))"
}

case "$CMD" in
  doctor) doctor ;;
  snapshot) snapshot ;;
  *) sed -n 2,12p "$0"; exit 2 ;;
esac
