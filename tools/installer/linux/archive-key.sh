#!/bin/sh
# DeepNile's archive key (docs/program-spec.md 99.3; round P99): one OpenPGP key, Ed25519, for signing only, valid two
# years, user id "DeepNile packages <support@deepnile.com>". It signs the .rpm files and the apt and dnf repositories;
# the release keys (section 42) still vouch for every package through pkgcheck.sh, so this key alone is never enough
# (SY-I2). Made offline in a folder the founder names, which he holds as he holds the release keys; the tests make a
# throwaway one in their own folder. Its public half (DIR/deepnile-archive.asc) goes into the tree
# (tools/installer/linux/keys/) and so into every package. DN_ARCHIVE_PASS: its passphrase (none when unset: tests only).
#   sh tools/installer/linux/archive-key.sh DIR
# Prints one line: the key's fingerprint. Refuses a DIR that already holds a key (a key is never made twice over one).
set -eu
DIR="${1:?archive-key.sh DIR}"
H="$DIR/gnupg"
[ ! -e "$H" ] || { echo "archive-key.sh: $H is there already: a key is never made over another"; exit 2; }
command -v gpg >/dev/null 2>&1 || { echo "archive-key.sh: gpg is missing"; exit 3; }
mkdir -p "$DIR"
umask 077
mkdir "$H"
UID_="DeepNile packages <support@deepnile.com>"
if [ -n "${DN_ARCHIVE_PASS:-}" ]; then
  printf '%s' "$DN_ARCHIVE_PASS" | gpg --homedir "$H" --batch --quiet --pinentry-mode loopback --passphrase-fd 0 \
    --quick-gen-key "$UID_" ed25519 sign 2y
else
  gpg --homedir "$H" --batch --quiet --pinentry-mode loopback --passphrase '' --quick-gen-key "$UID_" ed25519 sign 2y
fi
FPR="$(gpg --homedir "$H" --batch --quiet --no-auto-check-trustdb --with-colons --list-keys "$UID_" | awk -F: '$1 == "fpr" { print $10; exit }')"
[ -n "$FPR" ] || { echo "archive-key.sh: the key was not made"; exit 3; }
umask 022
gpg --homedir "$H" --batch --quiet --no-auto-check-trustdb --armor --export "$FPR" > "$DIR/deepnile-archive.asc"
echo "$FPR"
