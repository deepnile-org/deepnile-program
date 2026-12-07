#!/bin/bash
# Signs the code files of a release's Mac set with the company's Developer ID, before `targets --set` (program-spec
# 98.4, round P98; MB-I2): the founder's step, on the Mac, after the release lane stages the set's folder.
#   bash tools/installer/mac/sign-set.sh DIR FILE "Developer ID Application: MT THEMES LTD (TEAMID)"
#     DIR   the ceremony's staged folder for macos-arm64 (program-spec 97.1)
#     FILE  its FILES.txt, given apart (never in DIR)
# The set is checked first as the package checks it (stage_net.py); each code file (no '.' or .dylib) not yet signed by
# this team is signed with the hardened runtime and a secure timestamp, the libraries first; a file of another team
# stops it before anything is signed; FILES.txt is written again last, each signed line its new size and SHA-256, its
# unsigned line kept above it as a "# unsigned" comment. The work is in sign_set.py beside this file.
# The identity "-" (ad-hoc, no certificate, no timestamp) is the tests' only.
exec python3 "$(cd "$(dirname "$0")" && pwd)/sign_set.py" "$@"
