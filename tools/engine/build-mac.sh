#!/bin/bash
# Builds dn-engine and the suites' checkers on macOS with Xcode's clang (docs/program-spec.md 74, plan 10b's M2):
# Objective-C++ (os_mac.inc) with ARC, C++17, -Wall -Wextra, macOS 13 or later, the Keychain's reader (DN_KEYCHAIN),
# Apple's own frameworks only (nothing downloaded). OUT is a folder of its own.
#   bash tools/engine/build-mac.sh OUT
# Prints one line a program ("built NAME; W warnings in the engine's files, T in the network's headers") and exits
# non-zero at the first that does not build (its errors kept in OUT/NAME.build.txt), as build-linux.sh does.
ENG="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:?build-mac.sh OUT}"
mkdir -p "$OUT" || exit 2
command -v clang++ >/dev/null || { echo "no clang++: Xcode or its Command Line Tools are needed"; exit 2; }
words="$ENG/data/bip39-english.txt"
if [ "$(shasum -a 256 "$words" | cut -d' ' -f1)" != "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda" ] || [ "$(tr -d '\r' < "$words" | grep -c .)" != 2048 ]; then
  echo "the word list is not BIP 39's English"; exit 2
fi
{ echo "// Made by build-mac.sh from data/bip39-english.txt (BIP 39's English list), as build-msvc.ps1 makes it. Do not edit."
  echo '#pragma once'; echo 'static const char* const BIP39[2048] = {'
  tr -d '\r' < "$words" | grep . | sed 's/.*/"&"/' | paste -sd, -; echo '};'; } > "$OUT/bip39_words.h"
MIN="-mmacosx-version-min=13.0 -arch arm64"   # Intel Macs are not served (decision 169)
clang -c -O2 $MIN "$ENG/../crypto/monocypher/monocypher.c" -o "$OUT/monocypher.o" 2> "$OUT/monocypher.build.txt" || { echo "monocypher: not built"; exit 3; }
FW="-framework Foundation -framework Security -framework CoreFoundation -framework IOKit -framework Metal -framework CoreGraphics -framework ApplicationServices -framework ServiceManagement -framework Network -framework SystemConfiguration"
one() {   # NAME SOURCE: one program, its warnings counted apart for the network's headers
  local name="$1" src="$2"
  # AssertMacros.h (pulled in by Apple's frameworks) defines check(), verify() and require() unless told not to: the
  # engine's selftest calls check(ok, what)
  if ! clang++ -x objective-c++ -std=c++17 -fobjc-arc -O1 -Wall -Wextra $MIN -DDN_KEYCHAIN -D__STDC_WANT_LIB_EXT1__=1 \
       -D__ASSERT_MACROS_DEFINE_VERSIONS_WITHOUT_UNDERSCORES=0 \
       -I"$ENG" -I"$OUT" "$src" -x none "$OUT/monocypher.o" $FW -pthread -o "$OUT/$name" 2> "$OUT/$name.build.txt"; then
    echo "$name: not built: $(grep -m4 'error' "$OUT/$name.build.txt" | tr '\n' ' ')"; exit 3
  fi
  local ours theirs
  ours=$(grep 'warning:' "$OUT/$name.build.txt" | grep -v -e '/mt-block/' -e '/mt-dir/' -e '/crypto/' | wc -l | tr -d ' ')
  theirs=$(grep 'warning:' "$OUT/$name.build.txt" | grep -c -e '/mt-block/' -e '/mt-dir/' -e '/crypto/')
  echo "built $name; $ours warnings in the engine's files, $theirs in the network's headers"
}
one dn-engine "$ENG/dn_engine.cpp"
one histcheck "$ENG/test/histcheck.cpp"
one keycheck "$ENG/test/keycheck.cpp"
one ownercheck "$ENG/test/ownercheck.cpp"
one dnfetch "$ENG/test/dnfetch.cpp"
one tufclient "$ENG/test/tufclient.cpp"
"$OUT/dn-engine" --selftest > "$OUT/selftest.txt" 2>&1; echo "dn-engine --selftest: exit $? ($(tail -1 "$OUT/selftest.txt"))"
