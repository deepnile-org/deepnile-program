#!/bin/bash
# The program's ten runs (a night's batch; docs/program-spec.md's rule that a timing-dependent check counts after ten
# passes): every suite of rounds P17-P32 ten times, one after another, never two at once. Each run's output goes to
# OUT/run-N/<suite>.txt and one line a suite to OUT/summary.txt. Nothing here touches mt-node or the network.
#   bash tools/app/test/night_ten.sh OUT [RUNS]
cd "$(dirname "$0")/../../.." || exit 1
OUT="$1"; RUNS="${2:-10}"
[ -n "$OUT" ] || { echo "usage: night_ten.sh OUT [RUNS]"; exit 2; }
mkdir -p "$OUT"
VENV=tools/release/.venv/Scripts/python.exe
one() {   # suite name, then the command
  local name="$1"; shift
  local f="$OUT/run-$i/$name.txt"
  "$@" > "$f" 2>&1
  local line; line=$(grep -E "== [0-9]+ of [0-9]+ pass|passed|ALL PASS" "$f" | tail -1)
  local fails; fails=$(grep -E "^[A-Z]+[0-9]+ FAIL|FAIL" "$f" | grep -v "DEP0169" | cut -c1-200 | tr '\n' ' ')
  echo "$(date '+%H:%M') run $i $name: ${line:-no result line} ${fails}" >> "$OUT/summary.txt"
}
for i in $(seq 1 "$RUNS"); do
  mkdir -p "$OUT/run-$i"
  one shell python tools/app/test/test_shell.py
  one main python tools/app/test/test_main.py
  one first python tools/app/test/test_firstrun.py
  one kit python tools/app/test/test_kit.py
  for s in engine channel children first history identity logs reports share start; do
    one "eng_$s" bash -c "cd tools/engine/test && python test_$s.py"
  done
  one update bash -c "cd tools/engine/test && ../../release/.venv/Scripts/python.exe test_update.py"
  one fetch python tools/engine/test/test_fetch_cpp.py
  one models "$VENV" tools/engine/test/test_models.py
  one install python tools/installer/test/test_install.py
done
echo "$(date '+%H:%M') all $RUNS runs ended" >> "$OUT/summary.txt"
