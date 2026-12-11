#!/bin/bash
# The engine's suites on macOS (docs/program-spec.md 74, plan 10b's M2): build-mac.sh builds the engine and its checkers
# into OUT, then each suite runs with the Mac's python3; one summary line each on stdout and in OUT/summary.txt, each
# suite's whole output in OUT/<suite>.log, as run_linux.sh. File keys only (DN_TEST_KEYS=file): the Keychain's own case
# is run by hand in the owner's session (74). models and update need Python 3.10 or newer with cryptography and
# python-tuf (P82i), as check does (P95), and pair needs cryptography (P84: histseal_ref.py): the Python named by
# DN_MAC_PY (mac-prog.sh's "pylab" makes one under ~/lab); without it they are skipped and said so.
#   [DN_NO_BUILD=1] bash tools/engine/test/run_mac.sh OUT [suite[:CASE,CASE] ...]
# (program-spec 101, run_all.py) a suite word NAME:CASE,CASE runs only those cases (its log NAME-CASE-CASE.log);
# DN_NO_BUILD=1 takes OUT's engine as it is (no build); the exit code is the first suite's that was not 0.
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:?run_mac.sh OUT [suite ...]}"; shift
if [ "${DN_NO_BUILD:-}" = 1 ]; then [ -x "$OUT/dn-engine" ] || { echo "DN_NO_BUILD=1 but no engine in $OUT"; exit 3; }
else bash "$HERE/../build-mac.sh" "$OUT" || exit 3; fi
export DN_ENGINE="$OUT/dn-engine" DN_TOOLS="$OUT" DN_FETCH_EXE="$OUT/dnfetch" DN_TUFCLIENT="$OUT/tufclient" PYTHONDONTWRITEBYTECODE=1
export DN_TEST_KEYS=file
TUFPATH="$HERE/../../release/.venv/Lib/site-packages"
# the engine's update cases that need no frame: UP16, UP18, UP23 and UP24 take the Mac's disk image as its program file
# since P85 (program-spec 93.1); the frame's own cases (UP14, UP15 and the rest) are test_install_mac.py's IM1-IM8
UPDATE_CASES="UP1 UP2 UP3 UP4 UP5 UP7 UP8 UP9 UP10 UP11 UP12 UP13 UP16 UP18 UP19 UP22 UP23 UP24 UP25 UP29"
suites="${*:-engine channel children first history identity logs reports share start profile ask pair fetch models update check}"
PYM="${DN_MAC_PY:-python3}"   # P82i: models and update's Python
crypto=no; "$PYM" -c "import cryptography, tuf.ngclient, securesystemslib" 2>/dev/null && crypto=yes
: > "$OUT/summary.txt"
echo "$(sw_vers -productName) $(sw_vers -productVersion) ($(sw_vers -buildVersion)), $(uname -m); python $(python3 --version 2>&1 | cut -d' ' -f2); models and update's: $("$PYM" --version 2>&1 | cut -d' ' -f2), with cryptography and python-tuf: $crypto" | tee -a "$OUT/summary.txt"
code=0
for s in $suites; do
  name="${s%%:*}"; log="$name"; args=()
  if [ "$name" != "$s" ]; then IFS=',' read -r -a args <<< "${s#*:}"; log="$name-$(IFS=-; echo "${args[*]}")"; fi
  case "$name" in
    fetch)  cmd=(python3 test_fetch_cpp.py) ;;
    models) cmd=(env PYTHONPATH="$TUFPATH" "$PYM" test_models.py) ;;
    update) cmd=(env PYTHONPATH="$TUFPATH" "$PYM" test_update.py); [ ${#args[@]} = 0 ] && args=($UPDATE_CASES) ;;
    check)  cmd=(env PYTHONPATH="$TUFPATH" "$PYM" test_check.py) ;;   # P95: the install check (program-spec 97), its sets signed by dn_release.py
    check10) cmd=(bash -c 'n=0; for i in $(seq 10); do env PYTHONPATH="$1" "$2" test_check.py IC20 IC21 > "$3/check10.part" 2>&1; cat "$3/check10.part";
                  grep -q "^== 2 of 2 pass" "$3/check10.part" && n=$((n + 1)); done; rm -f "$3/check10.part"
                  echo "== ten runs of IC20 and IC21: $n of 10 with both passing"; [ "$n" = 10 ]' _ "$TUFPATH" "$PYM" "$OUT") ;;   # P98: IC20 waits on a repair's download: ten runs
    pair)   cmd=("$PYM" test_pair.py) ;;   # P84: the owner's step's seal, opened with Python's cryptography
    channel|credits|devices|friends|recnew) cmd=("$PYM" "test_$name.py") ;;   # T6 (11 Dec): histseal_ref.py's seal needs cryptography (P156's Mac run: CC31 and these four broke on the Mac's own 3.9)
    *)      cmd=(python3 "test_$name.py") ;;
  esac
  if [ "$crypto" = no ] && { [ "$name" = models ] || [ "$name" = update ] || [ "$name" = pair ] || [ "$name" = check ] || [ "$name" = check10 ] || [[ " channel credits devices friends recnew " == *" $name "* ]]; }; then
    echo "$(date +%H:%M) $log: skipped (no Python 3.10+ with cryptography and python-tuf: mac-prog.sh's pylab)" | tee -a "$OUT/summary.txt"
    [ "$code" = 0 ] && code=5; continue   # (a suite not run is never a pass)
  fi
  (cd "$HERE" && "${cmd[@]}" "${args[@]}") > "$OUT/$log.log" 2>&1
  c=$?; [ "$c" != 0 ] && [ "$code" = 0 ] && code=$c
  line="$(date +%H:%M) $log: $(grep -E '^== ' "$OUT/$log.log" | tail -1) $(grep -E ' FAIL' "$OUT/$log.log" | cut -c1-240 | tr '\n' ' ')"
  echo "$line" | tee -a "$OUT/summary.txt"
done
exit "$code"
