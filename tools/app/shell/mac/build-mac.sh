#!/bin/bash
# Builds DeepNile, the window's frame on macOS (docs/program-spec.md 77; plan 10b's M3), with Xcode's clang:
# Objective-C++ with ARC, C++17, -Wall -Wextra, macOS 13 or later, Apple chips only (decision 169), Apple's own
# frameworks (AppKit, WebKit, Foundation, CoreGraphics; CoreServices and Security for the update's runner, P85; QuartzCore for
# the flyout's round corners, P141; UniformTypeIdentifiers for the save panel's PDF type, P144): nothing
# downloaded. OUT is a folder of its own;
# tools/installer/mac/build-app.sh takes OUT/DeepNile as the bundle's main program.
#   bash tools/app/shell/mac/build-mac.sh OUT
# Prints one line ("built DeepNile; W warnings in the frame's files, T in the system's headers"), then the frame's own
# --selftest; exits non-zero when it does not build (its errors kept in OUT/DeepNile.build.txt) or a case fails.
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:?build-mac.sh OUT}"
mkdir -p "$OUT" || exit 2
command -v clang++ >/dev/null || { echo "no clang++: Xcode or its Command Line Tools are needed"; exit 2; }
MIN="-mmacosx-version-min=13.0 -arch arm64"   # Intel Macs are not served (decision 169)
FW="-framework AppKit -framework WebKit -framework Foundation -framework CoreGraphics -framework QuartzCore -framework CoreServices -framework Security -framework UniformTypeIdentifiers"
# AssertMacros.h (pulled in by Apple's frameworks) defines check() and verify() unless told not to; memset_s needs
# C11's Annex K asked for before string.h
if ! clang++ -x objective-c++ -std=c++17 -fobjc-arc -O2 -Wall -Wextra $MIN \
     -D__ASSERT_MACROS_DEFINE_VERSIONS_WITHOUT_UNDERSCORES=0 -D__STDC_WANT_LIB_EXT1__=1 \
     "$HERE/dn_shell.mm" $FW -o "$OUT/DeepNile" 2> "$OUT/DeepNile.build.txt"; then
  echo "DeepNile: not built: $(grep -m4 'error' "$OUT/DeepNile.build.txt" | tr '\n' ' ')"; exit 3
fi
ours=$(grep 'warning:' "$OUT/DeepNile.build.txt" | grep -c -e '/tools/app/' -e '/tools/engine/')
theirs=$(( $(grep -c 'warning:' "$OUT/DeepNile.build.txt") - ours ))
echo "built DeepNile; $ours warnings in the frame's files, $theirs in the system's headers"
"$OUT/DeepNile" --selftest > "$OUT/selftest.txt" 2>&1
code=$?
echo "DeepNile --selftest: exit $code ($(tail -1 "$OUT/selftest.txt"))"
[ "$code" = 0 ] || { grep FAILED "$OUT/selftest.txt"; exit 4; }
"$OUT/DeepNile" --version
