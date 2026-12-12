#!/bin/bash
# The engine's suites on Linux (docs/program-spec.md 51, M5a and M5b): build-linux.sh builds the engine and its checkers
# into OUT (a folder outside the Windows tree), then each suite runs with python3; one summary line each on stdout and
# in OUT/summary.txt, each suite's whole output in OUT/<suite>.log. fetch, models and update run as on Windows: models
# and update with the release tools' own python-tuf and securesystemslib (pure Python, tools/release/.venv's, on this
# disk already: nothing downloaded), update with the Windows batch's engine cases, its program file Linux's (P80, 91.1);
# the Windows Installer cases UP14 and UP15 and the frame's UP20 are Linux's IL13, IL14 and IL15 in
# tools/installer/test/test_install_linux.py (91.6), and UP21 is a window case.
# The keys (E.9, link-security-spec 9e): DN_KEYS=file (the default) runs with no keyring answering (no session bus, a
# runtime folder of its own), so every key is in the plain form; DN_KEYS=keyring runs inside a private session bus
# with the network's fake Secret Service (tools/mt-block/test/fake_secret_service.py), so every key is in form 'S'.
# Neither mode ever reaches the user's own keyring.
#   [DN_KEYS=file|keyring] [DN_NO_BUILD=1] bash tools/engine/test/run_linux.sh OUT [suite[:CASE,CASE] ...]
# (program-spec 101, run_all.py) a suite word NAME:CASE,CASE runs only those cases (its log NAME-CASE-CASE.log);
# DN_NO_BUILD=1 takes OUT's engine as it is (no build); the exit code is the first suite's that was not 0.
HERE="$(cd "$(dirname "$0")" && pwd)"
KEYS="${DN_KEYS:-file}"
if [ "$KEYS" = keyring ] && [ -z "$DN_IN_BUS" ]; then exec env DN_IN_BUS=1 dbus-run-session -- bash "$0" "$@"; fi
OUT="${1:?run_linux.sh OUT [suite ...]}"; shift
if [ "${DN_NO_BUILD:-}" = 1 ]; then [ -x "$OUT/dn-engine" ] || { echo "DN_NO_BUILD=1 but no engine in $OUT"; exit 3; }
else bash "$HERE/../build-linux.sh" "$OUT" || exit 3; fi
export DN_ENGINE="$OUT/dn-engine" DN_TOOLS="$OUT" DN_FETCH_EXE="$OUT/dnfetch" DN_TUFCLIENT="$OUT/tufclient" PYTHONDONTWRITEBYTECODE=1
export DN_TEST_KEYS="$KEYS"
# RD-I4 (program-spec 87.7): in both modes no engine reaches the computer's own system bus (engtest.py says the same)
export DBUS_SYSTEM_BUS_ADDRESS="unix:path=$OUT/no-system-bus"
SVC=""
if [ "$KEYS" = keyring ]; then
  rm -f "$OUT/secrets.json"
  FAKE_SECRET_STORE="$OUT/secrets.json" FAKE_SECRET_LOG="$OUT/secrets.log" FAKE_SECRET_LOCKED=0 FAKE_SECRET_WRONG=0 \
    python3 "$HERE/../../mt-block/test/fake_secret_service.py" 2> "$OUT/secrets.err" & SVC=$!
  for i in $(seq 50); do
    dbus-send --session --print-reply --dest=org.freedesktop.DBus / org.freedesktop.DBus.NameHasOwner string:org.freedesktop.secrets 2>/dev/null | grep -q 'boolean true' && break
    sleep 0.1
  done
  trap '[ -n "$SVC" ] && kill "$SVC" 2>/dev/null; rm -f "$OUT/secrets.json"' EXIT
else
  unset DBUS_SESSION_BUS_ADDRESS DISPLAY WAYLAND_DISPLAY
  export XDG_RUNTIME_DIR="$OUT/rt"; mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
fi
TUFPATH="$HERE/../../release/.venv/Lib/site-packages"
UPDATE_CASES="UP1 UP2 UP3 UP4 UP5 UP7 UP8 UP9 UP10 UP11 UP12 UP13 UP16 UP18 UP19 UP22 UP23 UP24 UP25 UP29"
suites="${*:-engine channel children first history identity logs reports share start profile ask pair desktop fetch models update check}"
: > "$OUT/summary.txt"
echo "keys: $KEYS" | tee -a "$OUT/summary.txt"
code=0
for s in $suites; do
  name="${s%%:*}"; log="$name"; args=()
  if [ "$name" != "$s" ]; then IFS=',' read -r -a args <<< "${s#*:}"; log="$name-$(IFS=-; echo "${args[*]}")"; fi
  case "$name" in
    fetch)  cmd=(python3 test_fetch_cpp.py) ;;
    models) cmd=(env PYTHONPATH="$TUFPATH" python3 test_models.py) ;;
    update) cmd=(env PYTHONPATH="$TUFPATH" python3 test_update.py); [ ${#args[@]} = 0 ] && args=($UPDATE_CASES) ;;
    check)  cmd=(env PYTHONPATH="$TUFPATH" python3 test_check.py) ;;   # P95: the install check (program-spec 97), its sets signed by dn_release.py
    *)      cmd=(python3 "test_$name.py") ;;
  esac
  # each suite's limit: DN_SUITE_LIMIT (run_all_wsl.sh passes the unit's own, P157L: a fixed 1200 here ended the Linux
  # models unit after 1181 s, under its 2400) or 1200 s
  (cd "$HERE" && timeout "${DN_SUITE_LIMIT:-1200}" "${cmd[@]}" "${args[@]}") > "$OUT/$log.log" 2>&1
  c=$?; [ "$c" != 0 ] && [ "$code" = 0 ] && code=$c
  line="$(date +%H:%M) $log: $(grep -E '^== ' "$OUT/$log.log" | tail -1) $(grep -E ' FAIL' "$OUT/$log.log" | cut -c1-240 | tr '\n' ' ')"
  echo "$line" | tee -a "$OUT/summary.txt"
done
exit "$code"
