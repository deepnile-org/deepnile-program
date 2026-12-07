#!/bin/bash
# The Linux package's suite (docs/program-spec.md 90 and 91; rounds P79 and P80): builds the one file (tools/installer/linux/build.sh)
# as 0.1.0, packs the same stage again as 0.1.1 and 0.0.9 (an update and an older file), starts an Xvfb of its own and
# the frame suite's window manager in it, and runs test_install_linux.py there. One summary line on stdout.
# Nothing reaches the user's own session or home, as run_shell_linux.sh (P60, 28 Nov):
#   - DISPLAY, WAYLAND_DISPLAY and the buses' addresses are taken out first, before anything is started;
#   - every case has a home of its own (HOME, with a space and Arabic in its name), a 0700 runtime folder of its own
#     (XDG_RUNTIME_DIR) and no XDG_*_HOME of the system's: every place the setup writes is inside the case's folder;
#   - every program the cases start has a session bus and a system bus that are not there (sockets that do not exist):
#     no bus is started, no keyring asked; the identity's keyring item that cannot be cleared (IL4) is that case;
#   - the session daemons of this user are listed before and after the run; one new after it fails the run.
#   bash tools/installer/test/run_install_linux.sh OUT [IL1 ...]
unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS DBUS_SYSTEM_BUS_ADDRESS
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
OUT="${1:?run_install_linux.sh OUT [case ...]}"; shift
daemons() { ps -u "$(id -u)" -o pid=,args= | grep -E 'gnome-keyring|gcr-prompter|secret-service|kwalletd|ksecretd|dbus-daemon|dbus-launch|at-spi|xdg-desktop-portal|xdg-document-portal|gvfsd' | grep -v -e grep | sort; }
mkdir -p "$OUT"
daemons > "$OUT/daemons-before.txt"
B="$OUT/b"
bash "$ROOT/tools/installer/linux/build.sh" "$B" 0.1.0 > "$OUT/build.txt" 2>&1 || { echo "the build failed: $(tail -3 "$OUT/build.txt" | tr '\n' ' ')"; exit 3; }
for v in 0.1.1 0.0.9; do
  rm -rf "$B/stage-$v" && cp -r "$B/stage" "$B/stage-$v" && printf '%s' "$v" > "$B/stage-$v/program/release.txt" || exit 3
  python3 "$ROOT/tools/installer/linux/pack.py" "$B/dn-setup" "$B/stage-$v" "$v" "$B/DeepNile-Setup-$v-x86_64.run" >> "$OUT/build.txt" 2>&1 || exit 3
done
export DN_PKG="$B" DN_OUT="$OUT" PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$ROOT/tools/release/.venv/Lib/site-packages"   # IL12-IL16's test mirror (python-tuf, pure Python: 91.6)
n=90
while [ -e "/tmp/.X$n-lock" ] || [ -e "/tmp/.X11-unix/X$n" ]; do n=$((n + 1)); done
Xvfb ":$n" -screen 0 1920x1080x24 -nolisten tcp -noreset +extension Composite > "$OUT/xvfb.txt" 2>&1 &
XV=$!
export DN_X_DISPLAY=":$n"
for i in $(seq 50); do DISPLAY=":$n" python3 -c "import ctypes; x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p; exit(0 if x.XOpenDisplay(None) else 1)" 2>/dev/null && break; sleep 0.1; done
WMLOG="$OUT/wm.log"; : > "$WMLOG"
DISPLAY=":$n" python3 "$ROOT/tools/app/test/fake_wm.py" "$WMLOG" 2> "$OUT/wm.err" &
WM=$!
for i in $(seq 50); do grep -q '"ready"' "$WMLOG" && break; sleep 0.1; done
trap 'kill $WM $XV 2>/dev/null; wait $WM $XV 2>/dev/null' EXIT
(cd "$HERE" && timeout 2400 python3 test_install_linux.py "$@") > "$OUT/suite.log" 2>&1
code=$?
kill $WM $XV 2>/dev/null; wait $WM $XV 2>/dev/null
sleep 1
daemons > "$OUT/daemons-after.txt"
new="$(comm -13 "$OUT/daemons-before.txt" "$OUT/daemons-after.txt")"
. /etc/os-release
echo "$(date +%H:%M) install ($ID ${VERSION_ID:-rolling}): $(grep -E '^== ' "$OUT/suite.log" | tail -1) $(grep -E ' FAIL' "$OUT/suite.log" | cut -c1-300 | tr '\n' ' ')"
if [ -n "$new" ]; then echo "NEW SESSION DAEMONS AFTER THE RUN (a fault of the run's isolation): $new"; exit 4; fi
echo "no new session daemon of this user (keyring, prompter, bus, portal) after the run"
exit $code
