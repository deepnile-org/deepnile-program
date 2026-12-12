#!/bin/bash
# run_all.py's steps in WSL (docs/program-spec.md 101.1, round P100). run_all.py starts each one with
# `wsl.exe -d DISTRO -u USER --exec bash run_all_wsl.sh WORD ...`: no shell between, so nothing in a path or a word is
# read twice. Each word writes the suite's whole output to DEST (a file under the run's folder, /mnt/...), the runner's
# own lines (if any) to DEST.runner.txt, and ends with the step's own exit code. LIMIT (seconds) is the step's limit,
# kept here inside Linux where its processes are (timeout, then KILL 10 s later; 124 or 137 when it ran out).
#   build   LIMIT DEST B                    tools/engine/build-linux.sh B (the engine and its checkers); DEST.selftest.txt
#                                           gets the system's name and the engine's --selftest (one failing: exit 3)
#   engine  LIMIT DEST B KEYS WORD          run_linux.sh B WORD with DN_KEYS=KEYS and DN_NO_BUILD=1; WORD is a suite or
#                                           SUITE:CASE,CASE; DEST gets that suite's log
#   py      LIMIT DEST B PY [N=V...] FILE [ARG...]
#                                           a suite file (repository path; .sh with bash, else python3) in its own folder,
#                                           with run_linux.sh's file-keys environment and B's engine; PY venv adds the
#                                           release tools' python-tuf (PYTHONPATH), plain does not; N=V before FILE are
#                                           its environment too
#   install LIMIT DEST B2 [CASE...]         run_install_linux.sh B2; DEST gets its suite.log
#   shell   LIMIT DEST B B2 [CASE...]       run_shell_linux.sh B2 with DN_ENGINE=B/dn-engine; DEST gets its suite.log
#   procs                                   the processes a suite can leave, every user's: "PID USER ARGS" lines
#   kill    PID...                          each ended (KILL)
#   clean   DIR...                          each removed; only /home/USER/dn-ra* or /tmp/dn-ra* (the run's own)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
TUFPATH="$ROOT/tools/release/.venv/Lib/site-packages"
PAT='dn-engine|dn-shell|dn-setup|DeepNile|fake_[a-z_]+\.py|Xvfb|tufclient|dnfetch|faketime|keycheck|ownercheck|histcheck|oscheck'
word="${1:?run_all_wsl.sh WORD ...}"; shift
limited() { local lim="$1"; shift; timeout -k 10 "$lim" "$@"; }
case "$word" in
  build)
    LIMIT="$1" DEST="$2" B="$3"
    mkdir -p "$(dirname "$DEST")"
    limited "$LIMIT" bash "$HERE/../build-linux.sh" "$B" > "$DEST" 2>&1
    code=$?
    # what was tested (101.3, RA-I7): the system's name and the built engine's selftest, beside the log; a selftest that
    # fails makes the build's exit 3 (the units after it are then not run)
    grep -m1 '^PRETTY_NAME=' /etc/os-release > "$DEST.selftest.txt" 2>&1
    if [ "$code" = 0 ]; then
      limited 300 "$B/dn-engine" --selftest >> "$DEST.selftest.txt" 2>&1
      st=$?
      if [ "$st" != 0 ] || grep -q '^FAIL' "$DEST.selftest.txt"; then echo "run_all_wsl.sh: the engine's selftest: exit $st" >> "$DEST"; code=3; fi
    fi
    exit $code ;;
  engine)
    LIMIT="$1" DEST="$2" B="$3" KEYS="$4" W="$5"
    name="${W%%:*}"; log="$name"
    if [ "$name" != "$W" ]; then log="$name-$(echo "${W#*:}" | tr ',' '-')"; fi
    rm -f "$B/$log.log"
    DN_KEYS="$KEYS" DN_NO_BUILD=1 DN_SUITE_LIMIT="$LIMIT" limited "$((LIMIT + 30))" bash "$HERE/run_linux.sh" "$B" "$W" > "$DEST.runner.txt" 2>&1
    code=$?
    if [ -f "$B/$log.log" ]; then cp "$B/$log.log" "$DEST"; else echo "(run_linux.sh wrote no $log.log)" > "$DEST"; fi
    exit $code ;;
  py)
    LIMIT="$1" DEST="$2" B="$3" PY="$4"; shift 4
    while [ $# -gt 0 ] && [[ "$1" =~ ^[A-Z_][A-Z0-9_]*= ]]; do export "$1"; shift; done
    FILE="${1:?py: no suite file}"; shift
    export DN_ENGINE="${DN_ENGINE:-$B/dn-engine}" DN_TOOLS="$B" DN_FETCH_EXE="$B/dnfetch" DN_TUFCLIENT="$B/tufclient"
    export PYTHONDONTWRITEBYTECODE=1 DN_TEST_KEYS=file DBUS_SYSTEM_BUS_ADDRESS="unix:path=$B/no-system-bus"
    unset DBUS_SESSION_BUS_ADDRESS DISPLAY WAYLAND_DISPLAY
    export XDG_RUNTIME_DIR="$B/rt-py"; mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
    [ "$PY" = venv ] && export PYTHONPATH="$TUFPATH"
    mkdir -p "$(dirname "$DEST")"
    cd "$ROOT/$(dirname "$FILE")" || exit 3
    case "$FILE" in
      *.sh) limited "$LIMIT" bash "$(basename "$FILE")" "$@" > "$DEST" 2>&1 ;;
      *)    limited "$LIMIT" python3 "$(basename "$FILE")" "$@" > "$DEST" 2>&1 ;;
    esac
    code=$?
    rm -rf "$XDG_RUNTIME_DIR"
    exit $code ;;
  install)
    LIMIT="$1" DEST="$2" B2="$3"; shift 3
    rm -rf "$B2"
    limited "$LIMIT" bash "$ROOT/tools/installer/test/run_install_linux.sh" "$B2" "$@" > "$DEST.runner.txt" 2>&1
    code=$?
    if [ -f "$B2/suite.log" ]; then cp "$B2/suite.log" "$DEST"; else echo "(run_install_linux.sh wrote no suite.log)" > "$DEST"; fi
    rm -rf "$B2/cases"
    exit $code ;;
  shell)
    LIMIT="$1" DEST="$2" B="$3" B2="$4"; shift 4
    while [ $# -gt 0 ] && [[ "$1" =~ ^[A-Z_][A-Z0-9_]*= ]]; do export "$1"; shift; done   # DN_SUITE=models (123)
    rm -rf "$B2"
    DN_ENGINE="$B/dn-engine" limited "$LIMIT" bash "$ROOT/tools/app/test/run_shell_linux.sh" "$B2" "$@" > "$DEST.runner.txt" 2>&1
    code=$?
    if [ -f "$B2/suite.log" ]; then cp "$B2/suite.log" "$DEST"; else echo "(run_shell_linux.sh wrote no suite.log)" > "$DEST"; fi
    exit $code ;;
  procs)
    ps -eo pid=,user=,args= | grep -E "$PAT" | grep -v -E 'grep -E|run_all_wsl\.sh' || true
    exit 0 ;;
  kill)
    for p in "$@"; do [[ "$p" =~ ^[0-9]+$ ]] && kill -KILL "$p" 2>/dev/null; done
    exit 0 ;;
  clean)
    for d in "$@"; do
      if [[ "$d" =~ ^/home/[A-Za-z0-9_.-]+/dn-ra[A-Za-z0-9_.-]*$ || "$d" =~ ^/tmp/dn-ra[A-Za-z0-9_.-]*$ ]]; then rm -rf "$d"
      else echo "not the run's own folder, kept: $d"; fi
    done
    exit 0 ;;
  *) echo "unknown word: $word"; exit 2 ;;
esac
