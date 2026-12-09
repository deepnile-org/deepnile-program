#!/bin/bash
# DeepNile.app for macOS (plan 10b's M4; program-spec 74 and 77): the bundle and its disk image, on the Mac, with Apple's
# own tools only (nothing downloaded). Written on 28 Nov while the Mac was away; run on it later.
#   bash tools/installer/mac/build-app.sh OUT VERSION FRAME ENGINE [--set DIR --set-files FILE [--metadata MD]]
#     OUT       a folder of its own (DeepNile.app and DeepNile-VERSION-arm64.dmg are made in it: program-spec 93.1)
#     VERSION   the release (a.b.c), written into Info.plist and release.txt (problems-spec 3's "program")
#     FRAME     the frame built by tools/app/shell/mac/build-mac.sh (M3): the bundle's main program, "DeepNile"
#     ENGINE    the engine built by tools/engine/build-mac.sh: dn-engine
#     --set DIR --set-files FILE  optional (program-spec 98.4, round P98): the release's network files, the ceremony's
#               staged folder and its FILES.txt (signed first by sign-set.sh: MB-I2), checked and split by
#               tools/installer/stage_net.py (98.3): code (no '.' or .dylib) into Contents/MacOS, the rest into
#               Contents/Resources (MB-I1); --metadata MD adds the release's TUF metadata to Contents/Resources, checked
#               against the set (MB-I3). Without --set the bundle is a lab build that starts no child of the network
#               (program-spec 52's rule for a lab build). It replaces P82's NETWORK_BIN_DIR, which copied mt-node, mt-block,
#               mt-card and every *.dylib unchecked; mt-card is no child (the engine reads mt-card.h itself) and is no
#               longer in the bundle
# The bundle is not signed here: an unsigned bundle is the lab's (macOS asks once, "Open Anyway"); signing with the
# company's Developer ID and notarizing are the founder's steps (plan 10b 3b), done on this same bundle by sign-app.sh.
set -euo pipefail
OUT="${1:?OUT}"; VERSION="${2:?VERSION}"; FRAME="${3:?FRAME}"; ENGINE="${4:?ENGINE}"
shift 4
SET=""; SETFILES=""; META=""
while [ $# -gt 0 ]; do
  case "$1" in
    --set) SET="${2:?--set DIR}"; shift 2 ;;
    --set-files) SETFILES="${2:?--set-files FILE}"; shift 2 ;;
    --metadata) META="${2:?--metadata MD}"; shift 2 ;;
    *) echo "build-app.sh: $1 is not an option (--set DIR --set-files FILE [--metadata MD]; NETWORK_BIN_DIR is gone: 98.4)"; exit 2 ;;
  esac
done
if [ -n "$SET$SETFILES$META" ] && { [ -z "$SET" ] || [ -z "$SETFILES" ]; }; then
  echo "build-app.sh: --set and --set-files go together, and --metadata only with them (98.4)"; exit 2
fi
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../../.." && pwd)"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "VERSION is a.b.c"; exit 2; }
for f in "$FRAME" "$ENGINE"; do [ -x "$f" ] || { echo "not a program: $f"; exit 2; }; done
for f in "$FRAME" "$ENGINE"; do
  file "$f" | grep -q "arm64" || { echo "$f is not built for Apple chips (Intel Macs are not served: decision 169)"; exit 2; }
done
APP="$OUT/DeepNile.app"; C="$APP/Contents"
rm -rf "$APP"; mkdir -p "$C/MacOS" "$C/Resources"
cp "$FRAME" "$C/MacOS/DeepNile"; cp "$ENGINE" "$C/MacOS/dn-engine"
# Contents/MacOS holds programs only (codesign seals anything else there as code and refuses it); the data files the
# engine reads beside itself on the other systems (profile.json, release.txt) are in Contents/Resources: the engine's
# os_mac.inc gives their folder (program-spec 74's release_files)
printf '%s' "$VERSION" > "$C/Resources/release.txt"
# the pages, as the Windows MSI carries them (installer/windows/build.ps1), one tree for the three systems
U="$C/Resources/ui"; mkdir -p "$U/shell" "$U/kit"
for d in main firstrun install tray vendor; do cp -R "$ROOT/tools/app/ui/$d" "$U/$d"; done
for f in bridge.js frame.js frame.css sheet.js sheet.css; do cp "$ROOT/tools/app/ui/shell/$f" "$U/shell/$f"; done
for f in kit.css kit.js tokens.css brand.js; do cp "$ROOT/tools/app/ui/kit/$f" "$U/kit/$f"; done
cp -R "$ROOT/tools/app/ui/kit/fonts" "$U/kit/fonts"
cp "$ROOT/tools/app/shell/mac/DeepNile.icns" "$C/Resources/DeepNile.icns"
# the two languages the bundle declares (with Info.plist's CFBundleLocalizations): macOS places the window's three
# buttons for the program's own language at its next start (program-spec 77, round P92)
mkdir -p "$C/Resources/en.lproj" "$C/Resources/ar.lproj"
sed -e "s/@VERSION@/$VERSION/g" "$HERE/Info.plist.in" > "$C/Info.plist"
plutil -lint "$C/Info.plist" >/dev/null
printf 'APPL????' > "$C/PkgInfo"
# the licence texts of what this bundle carries (round P145, E.14 (m)): Contents/Resources/licenses, from
# tools/installer/licenses, each text checked against its list first; with --set the texts of what the network's programs
# are built on go in too. Text files never lie in Contents/MacOS (codesign would take them for code)
python3 "$ROOT/tools/installer/stage_licenses.py" --system macos ${SET:+--with-set} --out "$C/Resources/licenses" \
  || { echo "the licence texts: not staged (stage_licenses.py stopped)"; exit 3; }
# 98.4: the release's network files, last, so no file of the bundle's own is replaced: checked, then split by MB-I1 (code
# beside the engine, where ggml loads its backends from; data in Resources)
if [ -n "$SET" ]; then
  python3 "$ROOT/tools/installer/stage_net.py" --form macos-arm64 --version "$VERSION" --set "$SET" --set-files "$SETFILES" \
    ${META:+--metadata "$META"} --out "$C" || { echo "the network's files: not staged (stage_net.py stopped)"; exit 3; }
fi
echo "made $APP ($(du -sh "$APP" | cut -f1))"
# the disk image: the app and a link to Applications, compressed, its own name and size checked back
STAGE="$OUT/dmg-stage"; rm -rf "$STAGE"; mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"; ln -s /Applications "$STAGE/Applications"
DMG="$OUT/DeepNile-$VERSION-arm64.dmg"; rm -f "$DMG"
hdiutil create -quiet -volname "DeepNile $VERSION" -srcfolder "$STAGE" -fs APFS -format UDZO "$DMG"
rm -rf "$STAGE"
hdiutil verify -quiet "$DMG" && echo "made $DMG ($(du -h "$DMG" | cut -f1)), verified"
shasum -a 256 "$DMG"
