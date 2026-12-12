#!/bin/bash
# The Linux frame's suite (docs/program-spec.md 75 and 80): builds the frame into OUT, starts an Xvfb of its own on a free
# display and the suite's window manager (fake_wm.py, with its compositor's part) in it, and runs test_shell_linux.py
# there. One summary line on stdout. Nothing reaches the user's own session (P60, 28 Nov: a first run through
# dbus-run-session let D-Bus start the user's keyring daemon, whose prompt opened on WSLg's screen; never again):
#   - DISPLAY, WAYLAND_DISPLAY and DBUS_SESSION_BUS_ADDRESS are taken out first, before anything is started;
#   - XDG_RUNTIME_DIR is a 0700 folder of the run's own (so no $XDG_RUNTIME_DIR/bus of the user's is found);
#   - no session bus of the system's kind is started (no dbus-run-session: its daemon starts the services the system
#     installs). The tray's cases (P67) get a D-Bus daemon of the run's own whose config has NO service folder at all
#     (no <servicedir>, no standard session folders): nothing on it can be activated (no keyring, no portal); its
#     address goes only to those cases' frames and to the suite's fake watcher (fake_sni.py), and it ends before the
#     daemons are listed again;
#   - the suite's display is given to the frame and the window manager alone (DN_X_DISPLAY), never to an engine;
#     every other frame (and an engine it starts, SH3) has DBUS_SESSION_BUS_ADDRESS set to a socket that does not
#     exist, so nothing can start a bus for that display either; the frames' system bus is one that is not there too
#     (GTK's printer list asks no system service); engines started by the suite have no bus and no display, as
#     run_linux.sh's file mode: their keys are plain, no keyring is asked;
#   - the frames' XDG folders (config, data, cache, state, Downloads, Documents) are the run's own: a save window or a
#     print to a file never writes in the user's home;
#   - the session daemons of this user (a keyring, a prompter, a bus) are listed before and after the run; one new
#     after it fails the run.
# The engine is built apart (tools/engine/build-linux.sh), DN_ENGINE its path.
# DN_SUITE=mem (E22-M3) runs mem_linux.py, the program's own memory (DN_MEM_RUNS runs, 3 when not named).
# DN_SUITE=models (program-spec 123) runs the engine's models suite (tools/engine/test/test_models.py) in this same room
# instead, for its window cases (MD16, MD18, MD30, MD34, MD36): the engine's tools from DN_ENGINE's folder and the
# release tools' python-tuf, as run_linux.sh gives them; the room, its rules and its checks unchanged (MW-I3).
#   [DN_ENGINE=PATH] [DN_SHOTS=DIR] [DN_SUITE=models] bash tools/app/test/run_shell_linux.sh OUT [SH1 ... | SHOTS | MD16 ...]
unset DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS DBUS_SYSTEM_BUS_ADDRESS
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
OUT="${1:?run_shell_linux.sh OUT [case ...]}"; shift
daemons() { ps -u "$(id -u)" -o pid=,args= | grep -E 'gnome-keyring|gcr-prompter|secret-service|kwalletd|ksecretd|dbus-daemon|dbus-launch|at-spi|xdg-desktop-portal|xdg-document-portal|gvfsd' | grep -v -e grep | sort; }
mkdir -p "$OUT"
daemons > "$OUT/daemons-before.txt"
bash "$ROOT/tools/app/shell/linux/build-linux.sh" "$OUT" || exit 3
export DN_SHELL="$OUT/dn-shell" DN_ENGINE="${DN_ENGINE:-/home/dn/p60-engine/dn-engine}" DN_OUT="$OUT" PYTHONDONTWRITEBYTECODE=1
[ -x "$DN_ENGINE" ] || { echo "no engine at $DN_ENGINE (build it with tools/engine/build-linux.sh)"; exit 3; }
export XDG_RUNTIME_DIR="$OUT/rt" GDK_BACKEND=x11
rm -rf "$XDG_RUNTIME_DIR" "$OUT/xdg"
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"
export DN_NO_BUS="unix:path=$XDG_RUNTIME_DIR/no-session-bus"   # the frame's: a bus that is not there
export DN_NO_SYSTEM_BUS="unix:path=$XDG_RUNTIME_DIR/no-system-bus"
# the frames' own XDG folders, and their Downloads and Documents (user-dirs.dirs), all inside OUT
X="$OUT/xdg"
mkdir -p "$X/config" "$X/data" "$X/cache" "$X/state" "$X/Downloads" "$X/Documents" && chmod 700 "$X"
printf 'XDG_DOWNLOAD_DIR="%s"\nXDG_DOCUMENTS_DIR="%s"\n' "$X/Downloads" "$X/Documents" > "$X/config/user-dirs.dirs"
export DN_XDG="$X"
# the tray's bus: the run's own daemon, nothing activatable on it (no service folder in its config)
cat > "$OUT/bus.conf" <<EOF
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:path=$XDG_RUNTIME_DIR/tray-bus</listen>
  <auth>EXTERNAL</auth>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
EOF
dbus-daemon --config-file="$OUT/bus.conf" --nofork --nopidfile --print-address=1 > "$OUT/bus.addr" 2> "$OUT/bus.err" &
BUS=$!
for i in $(seq 50); do [ -s "$OUT/bus.addr" ] && break; sleep 0.1; done
export DN_TRAY_BUS="$(head -1 "$OUT/bus.addr")"
n=90
while [ -e "/tmp/.X$n-lock" ] || [ -e "/tmp/.X11-unix/X$n" ]; do n=$((n + 1)); done
Xvfb ":$n" -screen 0 1920x1080x24 -nolisten tcp -noreset +extension Composite > "$OUT/xvfb.txt" 2>&1 &
XV=$!
export DN_X_DISPLAY=":$n"
for i in $(seq 50); do DISPLAY=":$n" python3 -c "import ctypes; x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p; exit(0 if x.XOpenDisplay(None) else 1)" 2>/dev/null && break; sleep 0.1; done
export DN_WM_LOG="$OUT/wm.log"; : > "$DN_WM_LOG"
DISPLAY=":$n" python3 "$HERE/fake_wm.py" "$DN_WM_LOG" 2> "$OUT/wm.err" &
WM=$!
for i in $(seq 50); do grep -q '"ready"' "$DN_WM_LOG" && break; sleep 0.1; done
trap 'kill $WM $XV $BUS 2>/dev/null; wait $WM $XV $BUS 2>/dev/null' EXIT
: > "$OUT/frames.txt"
if [ "${DN_SUITE:-}" = models ]; then
  T="$(dirname "$DN_ENGINE")"
  (cd "$ROOT/tools/engine/test" && DN_TOOLS="$T" DN_FETCH_EXE="$T/dnfetch" DN_TUFCLIENT="$T/tufclient" DN_TEST_KEYS=file      PYTHONPATH="$ROOT/tools/release/.venv/Lib/site-packages" timeout 2400 python3 test_models.py "$@") > "$OUT/suite.log" 2>&1
elif [ "${DN_SUITE:-}" = mem ]; then   # E22-M3 (12 Dec, open item E.22 (c)): the program's own memory, in this same room
  (cd "$HERE" && timeout 2400 python3 mem_linux.py "$OUT/mem" "${DN_MEM_RUNS:-3}") > "$OUT/suite.log" 2>&1
elif [ -n "${DN_SUITE:-}" ]; then
  echo "DN_SUITE=$DN_SUITE: no such suite here (models and mem alone)" > "$OUT/suite.log"; false
else
  (cd "$HERE" && timeout 2400 python3 test_shell_linux.py "$@") > "$OUT/suite.log" 2>&1
fi
code=$?
kill $WM $XV $BUS 2>/dev/null; wait $WM $XV $BUS 2>/dev/null
pkill -u "$(id -u)" -f "$HERE/fake_sni.py" 2>/dev/null
sleep 1
daemons > "$OUT/daemons-after.txt"
new="$(comm -13 "$OUT/daemons-before.txt" "$OUT/daemons-after.txt")"
. /etc/os-release
echo "$(date +%H:%M) shell ($ID ${VERSION_ID:-rolling}): $(grep -E '^== ' "$OUT/suite.log" | tail -1) $(grep -E ' FAIL' "$OUT/suite.log" | cut -c1-300 | tr '\n' ' ')"
if [ -n "$new" ]; then echo "NEW SESSION DAEMONS AFTER THE RUN (a fault of the run's isolation): $new"; exit 4; fi
echo "no new session daemon of this user (keyring, prompter, bus, portal) after the run"
exit $code
