#!/bin/bash
# Builds DeepNile's one file for Linux, DeepNile-Setup-<version>-x86_64.run (docs/program-spec.md 90; round P79): the
# frame and the engine from the tree, the setup program (setup.cpp), the stage (the program as it is installed, the
# pages as the MSI carries them) and the file (pack.py). A release is built on Ubuntu 24.04, whose libraries are the
# oldest of the three distributions (plan 10b, 3.4). OUT is a folder outside the Windows tree. Nothing is downloaded.
#   bash tools/installer/linux/build.sh OUT X.Y.Z [--set DIR --set-files FILE [--metadata MD]]
# --set (program-spec 98.4, round P98): the release's network files, the ceremony's staged folder DIR and its FILES.txt,
# go into program/ through tools/installer/stage_net.py, which checks them first (98.3: the profile, the closed list, the
# kinds, the libraries found beside each other, and with --metadata the package's duty, MB-I3). Without --set the file
# is a lab build that starts no child of the network (program-spec 52's rule for a lab build).
# One line a step; exits non-zero at the first that fails.
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
OUT="${1:?build.sh OUT X.Y.Z [--set DIR --set-files FILE [--metadata MD]]}"
VERSION="${2:?build.sh OUT X.Y.Z [--set DIR --set-files FILE [--metadata MD]]}"
shift 2
SET=""; SETFILES=""; META=""
while [ $# -gt 0 ]; do
  case "$1" in
    --set) SET="${2:?--set DIR}"; shift 2 ;;
    --set-files) SETFILES="${2:?--set-files FILE}"; shift 2 ;;
    --metadata) META="${2:?--metadata MD}"; shift 2 ;;
    *) echo "build.sh: $1 is not an option (--set DIR --set-files FILE [--metadata MD])"; exit 2 ;;
  esac
done
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "the version is X.Y.Z, not $VERSION"; exit 2; }
if [ -n "$SET$SETFILES$META" ] && { [ -z "$SET" ] || [ -z "$SETFILES" ]; }; then
  echo "build.sh: --set and --set-files go together, and --metadata only with them (98.4)"; exit 2
fi
mkdir -p "$OUT" || exit 2
bash "$ROOT/tools/app/shell/linux/build-linux.sh" "$OUT/shell" || exit 3
bash "$ROOT/tools/engine/build-linux.sh" "$OUT/engine" | grep -e '^built dn-engine' -e 'not built' -e 'not kept' || exit 3
[ -x "$OUT/engine/dn-engine" ] || { echo "dn-engine: not built"; exit 3; }
if ! g++ -std=c++17 -O2 -Wall -Wextra "$HERE/setup.cpp" -lz -ldl -o "$OUT/dn-setup" 2> "$OUT/dn-setup.build.txt"; then
  echo "dn-setup: not built: $(grep -m4 'error' "$OUT/dn-setup.build.txt" | tr '\n' ' ')"; exit 3
fi
echo "built dn-setup; $(grep -c 'warning:' "$OUT/dn-setup.build.txt") warnings"
"$OUT/dn-setup" --selftest | head -1 | grep -q '^ok' || { echo "dn-setup: its selftest failed"; exit 3; }

S="$OUT/stage"
rm -rf "$S"
P="$S/program"
mkdir -p "$P/ui/shell" "$P/ui/kit" "$P/icons" || exit 2
cp "$OUT/shell/dn-shell" "$OUT/engine/dn-engine" "$P/" || exit 2
printf '%s' "$VERSION" > "$P/release.txt"   # the release this is (the engine's rep_release; problems-spec 3)
UI="$ROOT/tools/app/ui"
for d in main firstrun install tray; do cp -r "$UI/$d" "$P/ui/$d" || exit 2; done
for f in bridge.js frame.js frame.css sheet.js sheet.css; do cp "$UI/shell/$f" "$P/ui/shell/$f" || exit 2; done
for f in kit.css kit.js tokens.css brand.js; do cp "$UI/kit/$f" "$P/ui/kit/$f" || exit 2; done
cp -r "$UI/kit/fonts" "$P/ui/kit/fonts" && cp -r "$UI/vendor" "$P/ui/vendor" || exit 2
for n in 16 22 24 32 48 64 128 256; do cp "$ROOT/tools/app/shell/linux/icons/deepnile-$n.png" "$P/icons/" || exit 2; done
# the licence texts of what this package carries (round P145, E.14 (m)): program/licenses, from tools/installer/licenses,
# each text checked against its list first; with --set the texts of what the network's programs are built on go in too
python3 "$ROOT/tools/installer/stage_licenses.py" --system linux ${SET:+--with-set} --out "$P/licenses" \
  || { echo "the licence texts: not staged (stage_licenses.py stopped)"; exit 3; }
if [ -n "$SET" ]; then   # 98.4: the set and the metadata, checked, into program/ (pack.py's 0755 list names mt-node and mt-block)
  python3 "$ROOT/tools/installer/stage_net.py" --form linux-x86_64 --version "$VERSION" --set "$SET" --set-files "$SETFILES" \
    ${META:+--metadata "$META"} --out "$P" || { echo "the network's files: not staged (stage_net.py stopped)"; exit 3; }
fi
python3 "$HERE/pack.py" "$OUT/dn-setup" "$S" "$VERSION" "$OUT/DeepNile-Setup-$VERSION-x86_64.run" || exit 3
