#!/bin/bash
# Builds dn-shell, the window's frame on Linux (docs/program-spec.md 75), with g++: C++17, -Wall -Wextra, GTK 4 and
# WebKitGTK 6.0 from the distribution (pkg-config gtk4 webkitgtk-6.0, and gio-unix-2.0 for GDesktopAppInfo's header:
# program-spec 121, GIO's own library). OUT is a folder outside the Windows tree.
#   bash tools/app/shell/linux/build-linux.sh OUT
# Prints one line a program ("built NAME; W warnings in the frame's files, T in the system's headers") and exits
# non-zero when it does not build (its errors kept in OUT/NAME.build.txt).
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:?build-linux.sh OUT}"
mkdir -p "$OUT" || exit 2
if ! FLAGS="$(pkg-config --cflags --libs gtk4 webkitgtk-6.0 gio-unix-2.0 2> "$OUT/pkg-config.txt")"; then
  echo "dn-shell: not built: pkg-config finds no gtk4, webkitgtk-6.0 or gio-unix-2.0 ($(tr '\n' ' ' < "$OUT/pkg-config.txt"))"; exit 3
fi
one() {   # NAME SOURCE: one program; the warnings in our own files counted apart from the system's headers'
  local name="$1" src="$2"
  if ! g++ -std=c++17 -O2 -Wall -Wextra "$src" $FLAGS -ldl -pthread -o "$OUT/$name" 2> "$OUT/$name.build.txt"; then
    echo "$name: not built: $(grep -m4 'error' "$OUT/$name.build.txt" | tr '\n' ' ')"; exit 3
  fi
  local ours theirs
  ours=$(grep 'warning:' "$OUT/$name.build.txt" | grep -c -e '/tools/app/' -e '/tools/engine/')
  theirs=$(( $(grep -c 'warning:' "$OUT/$name.build.txt") - ours ))
  echo "built $name; $ours warnings in the frame's files, $theirs in the system's headers"
}
one dn-shell "$HERE/dn_shell.cpp"
