#!/bin/bash
# Signs DeepNile.app with the company's Developer ID, notarizes its disk image and staples the ticket (plan 10b 3b, M4).
# The founder's own step, on the Mac, once the certificate and the notary profile are in its keychain (plan 10b 3b):
#   1. Xcode > Settings > Accounts: the company's team; "Manage Certificates" > "+" > "Developer ID Application".
#   2. xcrun notarytool store-credentials deepnile-notary --apple-id <his Apple ID> --team-id <the team's ID>
#      (it asks for an app-specific password: typed by him, kept in the keychain; never seen or written by a session).
# Then:
#   bash tools/installer/mac/sign-app.sh OUT VERSION "Developer ID Application: MT THEMES LTD (TEAMID)"
# A bundle that carries a release's set (Contents/Resources/profile.json; build-app.sh --set, program-spec 98.4) has its
# set's code signed already, by sign-set.sh before `targets --set` (MB-I2: the bin targets are the bytes as signed, so
# the engine's repair keeps the seal): each such file must verify with this identity's team, the hardened runtime and a
# secure timestamp, and is never signed again. Then the engine, the frame and the bundle are signed, with the hardened
# runtime and a secure timestamp; the disk image is made again from the signed bundle, notarized, stapled and checked by
# Gatekeeper's own assessment (spctl). A bundle with no set holds the frame and the engine alone in Contents/MacOS.
# Nothing here holds or prints a secret.
set -euo pipefail
OUT="${1:?OUT}"; VERSION="${2:?VERSION}"; ID="${3:?the Developer ID Application identity's name}"
APP="$OUT/DeepNile.app"; M="$APP/Contents/MacOS"
[ -d "$APP" ] || { echo "no $APP: build-app.sh first"; exit 2; }
TEAM="$(printf '%s' "$ID" | sed -nE 's/^Developer ID Application: .+ \(([A-Z0-9]{10})\)$/\1/p')"
[ -n "$TEAM" ] || { echo "the identity is \"Developer ID Application: NAME (TEAMID)\", its team at its end"; exit 2; }
sign() { codesign --force --options runtime --timestamp --sign "$ID" "$@"; }
for f in "$M"/*; do
  b="$(basename "$f")"
  case "$b" in DeepNile|dn-engine) continue ;; esac
  # 98.4 (MB-I2): the set's code, signed by sign-set.sh (ggml's libraries too: the hardened runtime loads only the same
  # team's); verified here, never signed again
  [ -f "$APP/Contents/Resources/profile.json" ] || { echo "$b is in Contents/MacOS but the bundle carries no set (no profile.json): not build-app.sh's bundle"; exit 2; }
  codesign --verify --strict "$f" 2>/dev/null || { echo "$b: not signed, or its signature does not verify: sign-set.sh signs the set before targets --set (98.4)"; exit 2; }
  d="$(codesign -dv --verbose=4 "$f" 2>&1)"
  t="$(printf '%s\n' "$d" | sed -n 's/^TeamIdentifier=//p')"
  [ "$t" = "$TEAM" ] || { echo "$b: signed by team ${t:-none}, not $TEAM: sign-set.sh with this identity (98.4, MB-I2)"; exit 2; }
  grep -q '^Timestamp=' <<< "$d" && grep -Eq 'flags=0x[0-9a-f]+\([^)]*runtime' <<< "$d" \
    || { echo "$b: signed by $TEAM without the hardened runtime or a secure timestamp: sign-set.sh again (98.4)"; exit 2; }
  echo "$b: the set's, signed by $TEAM already (not signed again)"
done
sign "$M/dn-engine"
sign "$APP"   # the frame (the bundle's main program) and the bundle's seal over its resources (the set's data included)
codesign --verify --deep --strict --verbose=2 "$APP"
STAGE="$OUT/dmg-stage"; rm -rf "$STAGE"; mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"; ln -s /Applications "$STAGE/Applications"
DMG="$OUT/DeepNile-$VERSION-arm64.dmg"; rm -f "$DMG"   # program-spec 93.1
hdiutil create -quiet -volname "DeepNile $VERSION" -srcfolder "$STAGE" -fs APFS -format UDZO "$DMG"
rm -rf "$STAGE"
sign "$DMG"
xcrun notarytool submit "$DMG" --keychain-profile deepnile-notary --wait
xcrun stapler staple "$DMG"
xcrun stapler validate "$DMG"
spctl --assess --type open --context context:primary-signature --verbose=2 "$DMG"
shasum -a 256 "$DMG"
