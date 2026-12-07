#!/bin/bash
# Builds dn-engine and the suites' checkers on Linux with g++ (docs/program-spec.md 51, M5a): C++17, -Wall -Wextra,
# OpenSSL's libcrypto and libcurl from the system (plan 10b 3c's packages), their headers only: the programs open both
# when they run (program-spec 100), so neither is linked. OUT is a folder outside the Windows tree.
#   bash tools/engine/build-linux.sh OUT
# Prints one line a program ("built NAME; W warnings in the engine's files, T in the network's headers") and exits
# non-zero at the first that does not build (its errors kept in OUT/NAME.build.txt), or that names libcurl, libcrypto
# or libssl among its needed libraries or their versions (LIB-I3: readelf -d and -V, the line saying which).
ENG="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:?build-linux.sh OUT}"
mkdir -p "$OUT" || exit 2
FLAGS="$(pkg-config --cflags libcurl openssl) -ldl"
words="$ENG/data/bip39-english.txt"
if [ "$(sha256sum "$words" | cut -d' ' -f1)" != "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda" ] || [ "$(tr -d '\r' < "$words" | grep -c .)" != 2048 ]; then
  echo "the word list is not BIP 39's English"; exit 2
fi
{ echo "// Made by build-linux.sh from data/bip39-english.txt (BIP 39's English list), as build-msvc.ps1 makes it. Do not edit."
  echo '#pragma once'; echo 'static const char* const BIP39[2048] = {'
  tr -d '\r' < "$words" | grep . | sed 's/.*/"&"/' | paste -sd,; echo '};'; } > "$OUT/bip39_words.h"
gcc -c -O2 "$ENG/../crypto/monocypher/monocypher.c" -o "$OUT/monocypher.o" 2> "$OUT/monocypher.build.txt" || { echo "monocypher: not built"; exit 3; }
one() {   # NAME SOURCE: one program, its warnings counted apart for the network's headers
  local name="$1" src="$2"
  if ! g++ -std=c++17 -O1 -Wall -Wextra -I"$ENG" -I"$OUT" "$src" "$OUT/monocypher.o" $FLAGS -pthread -o "$OUT/$name" 2> "$OUT/$name.build.txt"; then
    echo "$name: not built: $(grep -m4 'error' "$OUT/$name.build.txt" | tr '\n' ' ')"; exit 3
  fi
  local named
  named=$(readelf -d -V "$OUT/$name" 2>&1 | grep -oE 'lib(curl|crypto|ssl)[^] ]*|(CURL|OPENSSL)_[0-9A-Z_.]+' | sort -u | tr '\n' ' ')
  if [ -n "$named" ]; then rm -f "$OUT/$name"; echo "$name: not kept: it names $named(LIB-I3)"; exit 3; fi
  local ours theirs
  ours=$(grep 'warning:' "$OUT/$name.build.txt" | grep -v -e '/mt-block/' -e '/mt-dir/' -e '/crypto/' | wc -l)
  theirs=$(grep 'warning:' "$OUT/$name.build.txt" | grep -c -e '/mt-block/' -e '/mt-dir/' -e '/crypto/')
  echo "built $name; $ours warnings in the engine's files, $theirs in the network's headers"
}
one dn-engine "$ENG/dn_engine.cpp"
one histcheck "$ENG/test/histcheck.cpp"
one keycheck "$ENG/test/keycheck.cpp"
one tpmcheck "$ENG/test/tpmcheck.cpp"    # section 102: the 'T' writer's own driver (9e.1's tests)
one ownercheck "$ENG/test/ownercheck.cpp"
one dnfetch "$ENG/test/dnfetch.cpp"      # M5b: the fetch suite's
one tufclient "$ENG/test/tufclient.cpp"  # M5b: the update suite's
