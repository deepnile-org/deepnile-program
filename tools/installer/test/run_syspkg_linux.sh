#!/bin/bash
# One step of the Linux system packages' suite (docs/program-spec.md 99.8 and 100.2; rounds P99 and P99b), run in a WSL
# test distribution by run_syspkg_linux.ps1, which keeps the order:
#   bash tools/installer/test/run_syspkg_linux.sh WORK OUT build          (Ubuntu 24.04, the user)
#   bash tools/installer/test/run_syspkg_linux.sh WORK OUT cases SY1 ...  (any of them, as the user or as root)
# WORK is a folder every distribution sees (/mnt/wsl/...): build.sh's OUT is WORK/build (its stage WORK/build/stage, its
# engine WORK/build/engine/dn-engine, the cases' DN_ENGINE), the packages and repositories the cases make go beside it.
# build: build.sh WORK/build 0.1.0; the engine's build-linux.sh refuses a program that names libcurl, libcrypto or
# libssl (LB1). cases: test_syspkg.py's named cases, their lines into OUT/<distribution>-<user>.txt (appended).
# Every step leaves its one summary line on stdout. Nothing here is a desktop's: no display, no bus.
unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS DBUS_SYSTEM_BUS_ADDRESS
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
WORK="${1:?run_syspkg_linux.sh WORK OUT build|cases [case ...]}"
OUT="${2:?run_syspkg_linux.sh WORK OUT build|cases [case ...]}"
STEP="${3:?run_syspkg_linux.sh WORK OUT build|cases [case ...]}"
shift 3
mkdir -p "$OUT" || exit 2
. /etc/os-release
NAME="$(echo "$ID" | tr -cd 'a-z0-9')-$(id -un)"
case "$STEP" in
  build)
    [ "$(id -u)" != 0 ] || { echo "build: as the user, not root"; exit 2; }
    mkdir -p "$WORK" && chmod 755 "$WORK" || exit 2
    bash "$ROOT/tools/installer/linux/build.sh" "$WORK/build" 0.1.0 > "$OUT/build.txt" 2>&1
    code=$?
    echo "build ($PRETTY_NAME): exit $code; $(grep -E '^built dn-engine|not built|not kept|^the stage' "$OUT/build.txt" | tr '\n' ' ')"
    exit $code ;;
  cases)
    export DN_SY_WORK="$WORK" DN_ENGINE="$WORK/build/engine/dn-engine" PYTHONDONTWRITEBYTECODE=1
    export PYTHONPATH="$ROOT/tools/release/.venv/Lib/site-packages"   # the test mirror's python-tuf, pure Python (91.6)
    { echo "== $PRETTY_NAME as $(id -un), $(date +%H:%M:%S): $*"; (cd "$ROOT" && timeout 3600 python3 tools/installer/test/test_syspkg.py "$@" 2>&1); echo "exit $?"; } >> "$OUT/$NAME.txt"
    echo "cases ($PRETTY_NAME as $(id -un)): $(grep -cE '^(SY|LB)[0-9]+ PASS' "$OUT/$NAME.txt") PASS, $(grep -cE '^(SY|LB)[0-9]+ FAIL' "$OUT/$NAME.txt") FAIL in $NAME.txt so far; $(tail -2 "$OUT/$NAME.txt" | tr '\n' ' ')"
    ;;
  *) echo "run_syspkg_linux.sh: the step is build or cases, not $STEP"; exit 2 ;;
esac
