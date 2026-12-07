#!/bin/sh
# DeepNile's release keys over the system's updates (docs/program-spec.md 99.5, 128, 131; rounds P99, P129, P133). apt and
# dnf install only what DeepNile's archive key signed; this script, installed as /opt/deepnile/pkgcheck.sh, has the
# installed engine check DeepNile's packages against the release's signed targets, so that the archive key alone is
# never enough (SY-I2). It runs as root (apt's and dnf's hooks, the package's postinst); the check itself runs with no
# root left (setpriv: the user nobody, no groups, no new privileges, no capabilities).
#   deb: apt's DPkg::Pre-Install-Pkgs with version 2 lines on the input (the gate, 99.5):  pkgcheck.sh deb
#   index: apt's APT::Update::Post-Invoke-Success (128.3): every DeepNile version the indexes offer, from the index's own
#          Size and SHA256, without the files; the vouched ones allowed, every other one kept out by apt's pins (128.2)
#   pins: the postinst's step at configure (128.2): the pins file from the installed version and the allowed ones
#   rpm: dnf5's actions plugin before the transaction (the gate):  pkgcheck.sh rpm VERSION REPO_ID LOCATION CACHEDIR
#   rpm-index: dnf5's actions plugin after the metadata is loaded (131.3): pkgcheck.sh rpm-index CACHEDIR; as 128.3 from
#          our repository's primary metadata, the versions not vouched for kept out by libdnf5's override file (131.1)
#   rpm-post: the .rpm's %post (131.4): pkgcheck.sh rpm-post VERSION (the version being installed)
# The gate with no DeepNile package among the changes reads its input to the end and exits 0, starting nothing (SY-I3):
# a broken or missing DeepNile never stops the system's other updates, nor DeepNile's own removal. The index check never
# fails an update (its line ends `|| true`, and it ends 0 itself).
# /etc/deepnile/pkgcheck-test (a root's file, the suite's only): words added to the engine's check, which with --test
# takes a mirror on this computer's loopback alone (42.8); without the file the check is a real one.
PROG=/opt/deepnile
ENGINE="$PROG/dn-engine"
TESTWORDS=/etc/deepnile/pkgcheck-test
STATE=/var/lib/deepnile/pkgcheck   # 128.5: verdicts, last (the card's record), lock
KEEPOUT=/etc/dnf/repos.override.d/90-deepnile.repo   # 131.1: the versions dnf keeps out (libdnf5 reads the folder itself)
KIND=deb   # the package manager the words name: deb (apt, dpkg) or rpm (dnf, rpm)

say() { printf 'DeepNile: %s\n' "$*" >&2; }
log() { logger -t deepnile -- "$*" 2> /dev/null || true; }   # 128.3: apt shows no update hook's words; PackageKit keeps none
now() { date +%s; }
vok() { printf '%s' "$1" | grep -Eq '^(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})$'; }   # X.Y.Z as the engine's
as_root() { [ "$(id -u)" = 0 ]; }
installed() {
  if [ "$KIND" = rpm ]; then _iv="$(rpm -q --qf '%{VERSION}' deepnile 2> /dev/null)" && vok "$_iv" && printf '%s' "$_iv"
  else dpkg-query -W -f='${Version}' deepnile 2> /dev/null; fi
}
newer() {   # $1 newer than $2 (rpm: X.Y.Z, each part a number)
  if [ "$KIND" = rpm ]; then
    awk -v a="$1" -v b="$2" 'BEGIN { na = split(a, x, "."); nb = split(b, y, "."); if (na != 3 || nb != 3) exit 1
      for (i = 1; i <= 3; i++) { if (x[i] + 0 > y[i] + 0) exit 0; if (x[i] + 0 < y[i] + 0) exit 1 } exit 1 }'
  else dpkg --compare-versions "$1" gt "$2" 2> /dev/null; fi
}

# ---- 128.5: the state's folder and its lock (an index check and a gate never interleave)
lock() {
  mkdir -p "$STATE" 2> /dev/null && chmod 0755 /var/lib/deepnile "$STATE" 2> /dev/null
  { : >> "$STATE/lock"; } 2> /dev/null || return 1   # tried first: exec's own 2> would stay on the shell for good (P129)
  command exec 9>> "$STATE/lock" || return 1   # command: a failed redirection returns, never ends the shell
  flock -w 120 9
}
put() {   # FILE: the standard input written whole beside it, then renamed (0644)
  _pt="$1.new~"   # apt reads no name ending in ~ (its Ignore-Files-Silently)
  cat > "$_pt" 2> /dev/null && chmod 0644 "$_pt" && mv -f "$_pt" "$1" && return 0
  rm -f "$_pt"; log "$1 could not be written: the old one stays"; return 1
}
# verdicts: "V SHA256 ok|refused|cannot_ask WHY index|install UNIXTIME", one line a version and SHA256, 32 at most
verdict_of() { [ -f "$STATE/verdicts" ] && awk -v v="$1" -v h="$2" '$1 == v && $2 == h && NF == 6 { print $3, $4, $5, $6; exit }' "$STATE/verdicts"; }
set_verdict() {   # V SHA256 VERDICT WHY WHERE
  { [ -f "$STATE/verdicts" ] && awk -v v="$1" -v h="$2" 'NF == 6 && !($1 == v && $2 == h)' "$STATE/verdicts"
    printf '%s %s %s %s %s %s\n' "$1" "$2" "$3" "$4" "$5" "$(now)"; } | sort -s -k6,6n | tail -n 32 | put "$STATE/verdicts"
  # -s: lines of one second keep their order, the new one last (P129: a whole-line tie-break dropped it)
}
# ---- 128.2: the pins file, where the running apt reads its preferences (APT_CONFIG and apt's files: 128.1)
prefs_dir() {
  d=""
  eval "$(apt-config shell d Dir::Etc::PreferencesParts/d 2> /dev/null)" 2> /dev/null
  [ -n "$d" ] || d=/etc/apt/preferences.d/
  printf '%s' "${d%/}"
}
allowed_now() {   # the versions the pins file allows now
  f="$(prefs_dir)/deepnile"
  [ -f "$f" ] && awk '/^Pin: version / { v = $3 } /^Pin-Priority: 500$/ && v != "" { print v } /^$/ { v = "" }' "$f"
}
write_pins() {   # the allowed versions, one a line, on the input
  dir="$(prefs_dir)"
  [ -d "$dir" ] || return 0
  sort -u | while IFS= read -r v; do
    vok "$v" && printf 'Package: deepnile\nPin: version %s\nPin-Priority: 500\n\n' "$v"
  done > "$STATE/pins.txt"
  { printf 'Explanation: written by /opt/deepnile/pkgcheck.sh (DeepNile, program-spec 128): the versions above are the ones\n'
    printf "Explanation: DeepNile's release keys vouched for; every other version of deepnile is kept out\n"
    cat "$STATE/pins.txt"
    printf 'Package: deepnile\nPin: version *\nPin-Priority: -1\n'; } | put "$dir/deepnile"
  rm -f "$STATE/pins.txt"
}
# ---- 131.1: the keep-out file, which libdnf5 reads at its start (dnf5, dnf-makecache, PackageKit's backend alike)
kept_now() {   # the versions the keep-out file keeps out now
  [ -f "$KEEPOUT" ] || return 0
  sed -n 's/^excludepkgs=//p' "$KEEPOUT" | tr ',' '\n' | sed -n 's/^deepnile-\(.*\)-\*$/\1/p' | while IFS= read -r v; do vok "$v" && echo "$v"; done
}
write_keepout() {   # INSTALLED: the versions to keep out, one a line, on the input; the installed one never (KO-I1); none:
  # the file removed. Its folder missing (a libdnf5 older than it): nothing written, the gate still stops such a run
  _l="$(grep . | while IFS= read -r v; do vok "$v" && [ "$v" != "${1:-}" ] && echo "$v"; done | sort -u -t. -k1,1n -k2,2n -k3,3n |
        sed 's/^/deepnile-/; s/$/-*/' | paste -sd, -)"
  if [ -z "$_l" ]; then
    [ -e "$KEEPOUT" ] || return 0
    rm -f "$KEEPOUT" 2> /dev/null || log "$KEEPOUT could not be removed"
    return 0
  fi
  [ -d "${KEEPOUT%/*}" ] || { log "${KEEPOUT%/*} is missing: this dnf reads no override file, so nothing is kept out"; return 0; }
  { printf '# written by /opt/deepnile/pkgcheck.sh (DeepNile, program-spec 131): the versions of deepnile that\n'
    printf "# DeepNile's release keys did not vouch for, kept out of dnf's plans\n"
    printf '[deepnile]\nexcludepkgs=%s\n' "$_l"; } | put "$KEEPOUT"
}
drop_old_record() {   # INSTALLED: a record about a version no newer than the installed one is gone (128.2, 131.4)
  if [ -f "$STATE/last" ] && [ -n "${1:-}" ]; then
    v="$(awk '$1 == "version" { print $2 }' "$STATE/last")"
    { [ -z "$v" ] || ! newer "$v" "$1"; } && record ""
  fi
  return 0
}
record() {   # VERSION VERDICT WHY WHERE: the card's record (128.5); no VERSION: no record
  if [ -z "$1" ]; then rm -f "$STATE/last"; return 0; fi
  printf 'version %s\nverdict %s\nwhy %s\nwhere %s\nat %s\n' "$1" "$2" "$3" "$4" "$(now)" | put "$STATE/last"
}
run_engine() {   # the engine's words... with no root left (99.5); its standard output, first lines
  [ -x "$ENGINE" ] || return 1
  command -v setpriv > /dev/null 2>&1 || return 1
  gid="$(id -g nobody 2> /dev/null)" || return 1
  extra=""
  if [ -f "$TESTWORDS" ]; then extra="$(head -c 4096 "$TESTWORDS")"; fi
  # shellcheck disable=SC2086  (the test words are words)
  timeout 120 setpriv --reuid=nobody --regid="$gid" --clear-groups --no-new-privs --inh-caps=-all "$ENGINE" $extra "$@" 2> /dev/null
}

# ---- 99.5's gate, and 128.4: after a refusal the version is kept out, so the next run plans without it
refuse() {   # KIND LINE [VERSION FILE]
  say "$2"
  verdict=refused; why="$(printf '%s' "$2" | awk '{ sub(/:$/, "", $2); print $2 }')"
  case "$2" in
    cannot_ask*) verdict=cannot_ask ;;
    "refused no_engine"*|"refused no_setpriv"*|"refused no_nobody"*|"refused no_answer"*) verdict=cannot_ask ;;   # the check could not run
  esac
  printf '%s' "$why" | grep -Eq '^[a-z_]{1,32}$' || why=other
  if [ -n "${3:-}" ] && lock; then
    sha=""; [ -f "${4:-}" ] && sha="$(sha256sum "$4" 2> /dev/null | cut -d' ' -f1)"
    [ -n "$sha" ] && set_verdict "$3" "$sha" "$verdict" "$why" install
    [ "$1" = deb ] && { allowed_now | grep -vxF "$3"; installed; echo; } | grep . | write_pins   # the installed one always kept
    [ "$1" = rpm ] && { kept_now; echo "$3"; } | write_keepout "$(installed)"   # 131.2
    record "$3" "$verdict" "$why" install
  fi
  words="DeepNile's release keys do not vouch for this package: it was not installed. DeepNile keeps it out from now on: install your updates again and the others go through."
  say "$words"
  # dnf5's actions plugin reads the standard output (its plain mode): one error line stops the transaction with these
  # words, which dnf shows (raise_error=1)
  [ "$1" = rpm ] && printf 'error=DeepNile: %s. %s\n' "$(printf '%s' "$2" | tr '\n' ' ')" "$words"
  exit 1
}

check() {   # FILE KIND VERSION
  [ -f "$1" ] || refuse "$2" "refused not_found: the package file is not there" "$3" ""
  [ -x "$ENGINE" ] || refuse "$2" "refused no_engine: $ENGINE is missing, so the package cannot be checked" "$3" "$1"
  command -v setpriv > /dev/null 2>&1 || refuse "$2" "refused no_setpriv: setpriv (util-linux) is missing, so the check cannot run without root" "$3" "$1"
  id -g nobody > /dev/null 2>&1 || refuse "$2" "refused no_nobody: this computer has no user nobody to run the check as" "$3" "$1"
  line="$(run_engine --verify-package - --kind "$2" --version "$3" < "$1" | head -n 1)"
  case "$line" in
    "ok $3 "*) say "$line (the release keys vouch for deepnile $3)"
               [ "$2" = rpm ] && printf 'log.NOTICE=DeepNile: %s (the release keys vouch for deepnile %s)\n' "$line" "$3"
               return 0 ;;
    "") refuse "$2" "refused no_answer: the engine gave no answer" "$3" "$1" ;;
    *) refuse "$2" "$line" "$3" "$1" ;;
  esac
}

# ---- 128.3: the index check ("V SIZE SHA256" records: apt's indexes, or dnf's cache of our repository's metadata)
deb_recs() {
  apt-cache -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= show deepnile 2> /dev/null | awk '
      /^Version: / { v = $2 } /^Size: / { z = $2 } /^SHA256: / { h = tolower($2) }
      /^$/ { if (v != "" && z != "" && h != "") print v, z, h; v = z = h = "" }
      END { if (v != "" && z != "" && h != "") print v, z, h }'
}
rpm_recs() {   # CACHEDIR (131.3): each deepnile package of our repository's cache folders (deepnile- and 16 hex digits),
  # from the primary metadata repomd.xml names (already checked by dnf against the repository's signature)
  [ -n "${1:-}" ] && [ -d "$1" ] || return 0
  for d in "$1"/deepnile-*; do
    printf '%s' "${d##*/}" | grep -Eq '^deepnile-[0-9a-f]{16}$' || continue
    [ -f "$d/repodata/repomd.xml" ] || continue
    p="$(awk '/<data type="primary">/ { on = 1 } on && /<\/data>/ { exit }
              on && /<location / { if (match($0, /href="[^"]*"/)) print substr($0, RSTART + 6, RLENGTH - 7); exit }' "$d/repodata/repomd.xml")"
    printf '%s' "$p" | grep -Eq '^repodata/[A-Za-z0-9._-]+$' || { log "the index check: ${d##*/}'s repomd.xml names no primary file it can read"; continue; }
    case "$p" in
      *.gz) z="gzip -dc" ;;
      *.zst) z="zstd -dcq" ;;
      *.xz) z="xz -dc" ;;
      *.xml) z="cat" ;;
      *) log "the index check: ${d##*/}'s primary file is of a kind it cannot read ($p)"; continue ;;
    esac
    [ -f "$d/$p" ] || { log "the index check: ${d##*/}'s primary file is not in dnf's cache"; continue; }
    command -v "${z%% *}" > /dev/null 2>&1 || { log "the index check: ${z%% *} is missing, so ${d##*/}'s primary file cannot be read"; continue; }
    # createrepo_c writes each of these on a line of its own
    $z < "$d/$p" 2> /dev/null | awk '
      /<package[ >]/ { n = v = h = z = ""; on = 1 }
      on && /<name>/ { s = $0; sub(/.*<name>/, "", s); sub(/<\/name>.*/, "", s); n = s }
      on && /<version / { if (match($0, /ver="[^"]*"/)) v = substr($0, RSTART + 5, RLENGTH - 6) }
      on && /<checksum type="sha256"/ { s = $0; sub(/.*<checksum[^>]*>/, "", s); sub(/<\/checksum>.*/, "", s); h = tolower(s) }
      on && /<size / { if (match($0, /package="[0-9]*"/)) z = substr($0, RSTART + 9, RLENGTH - 10) }
      /<\/package>/ { if (on && n == "deepnile" && v != "" && z != "" && h != "") print v, z, h; on = 0 }'
  done
}
index_check() {   # [CACHEDIR] (rpm)
  lock || { log "the index check was skipped: another check of DeepNile's holds its lock"; return 0; }
  inst="$(installed)"
  if [ "$KIND" = rpm ]; then recs="$(rpm_recs "${1:-}")"; else recs="$(deb_recs)"; fi
  recs="$(printf '%s\n' "$recs" | grep -E '^(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3}) [0-9]{1,15} [0-9a-f]{64}$' | head -n 16)"
  t="$(now)"; ask=""
  if [ -n "$recs" ]; then
    ask="$(printf '%s\n' "$recs" | sort -u | while read -r v z h; do
      k="$(verdict_of "$v" "$h")"
      set -- $k
      case "${1:-}" in
        ok) ;;
        refused) [ $((t - ${4:-0})) -ge 21600 ] && printf '%s:%s:%s\n' "$v" "$z" "$h" ;;   # asked again after 6 hours
        *) printf '%s:%s:%s\n' "$v" "$z" "$h" ;;
      esac
    done | paste -sd, -)"
  fi
  if [ -n "$ask" ]; then
    out="$(run_engine --verify-index "$ask" --kind "$KIND")"
    n=0
    for p in $(printf '%s' "$ask" | tr ',' ' '); do
      n=$((n + 1))
      v="${p%%:*}"; h="${p##*:}"
      l="$(printf '%s\n' "$out" | sed -n "${n}p")"
      set -- $l
      if [ "${1:-}" = ok ] && [ "${2:-}" = "$v" ]; then set_verdict "$v" "$h" ok - index
      elif [ "${1:-}" = refused ] && [ "${2:-}" = "$v" ]; then set_verdict "$v" "$h" refused "$(printf '%s' "${3:-other}" | sed 's/:$//')" index
      elif [ "${1:-}" = cannot_ask ] && [ "${2:-}" = "$v" ]; then set_verdict "$v" "$h" cannot_ask "$(printf '%s' "${3:-no_answer}" | sed 's/:$//')" index
      else set_verdict "$v" "$h" cannot_ask no_answer index
      fi
    done
    log "the index check asked the release keys about $(printf '%s' "$ask" | tr ',' '\n' | cut -d: -f1 | paste -sd' ' -): $(printf '%s' "$out" | tr '\n' ';')"
  fi
  # allowed: the installed version, and each version whose every record is ok for its own SHA256, all one SHA256; no
  # record at all (apt-cache failing, or no source offering deepnile): the pins file as it was, with the installed one
  allowed="$( { [ -n "$inst" ] && echo "$inst"
               [ -n "$recs" ] || [ "$KIND" = rpm ] || allowed_now
               printf '%s\n' "$recs" | awk 'NF == 3 { print $1 }' | sort -u | while read -r v; do
                 good=1; hs=""
                 for h in $(printf '%s\n' "$recs" | awk -v v="$v" '$1 == v { print $3 }'); do
                   k="$(verdict_of "$v" "$h")"; set -- $k
                   [ "${1:-}" = ok ] || good=0
                   [ -z "$hs" ] || [ "$hs" = "$h" ] || good=0
                   hs="$h"
                 done
                 [ "$good" = 1 ] && echo "$v"
               done; } | grep . | sort -u)"
  if [ "$KIND" = deb ]; then printf '%s\n' "$allowed" | write_pins
  elif [ -n "$recs" ]; then   # 131.3: every offered version not allowed, and the ones kept out before that are no longer
    # offered but newer than the installed one; no record at all (no cache): the keep-out file as it was
    offered="$(printf '%s\n' "$recs" | awk 'NF == 3 { print $1 }' | sort -u)"
    { for v in $offered; do printf '%s\n' "$allowed" | grep -qxF "$v" || echo "$v"; done
      kept_now | while IFS= read -r v; do
        printf '%s\n' "$offered" | grep -qxF "$v" && continue
        if [ -z "$inst" ] || newer "$v" "$inst"; then echo "$v"; fi
      done; } | write_keepout "$inst"
  fi
  # the record: the newest offered version newer than the installed one and every allowed one, with its verdict
  top=""
  for v in $(printf '%s\n' "$recs" | awk 'NF == 3 { print $1 }' | sort -u); do
    printf '%s\n' "$allowed" | grep -qxF "$v" && continue
    [ -n "$inst" ] && ! newer "$v" "$inst" && continue
    over=1; for a in $allowed; do newer "$v" "$a" || over=0; done
    [ "$over" = 1 ] || continue
    if [ -z "$top" ] || newer "$v" "$top"; then top="$v"; fi
  done
  if [ -z "$top" ]; then record ""; return 0; fi
  best=""
  for h in $(printf '%s\n' "$recs" | awk -v v="$top" '$1 == v { print $3 }'); do
    k="$(verdict_of "$top" "$h")"; set -- $k
    case "${1:-}" in refused) best="refused ${2:-other} ${3:-index}"; break ;; cannot_ask) [ -n "$best" ] || best="cannot_ask ${2:-no_answer} ${3:-index}" ;; esac
  done
  [ -n "$best" ] || best="refused other index"
  set -- $best
  record "$top" "$1" "$2" "$3"
  return 0
}

# ---- 128.2: the postinst's pins (configure): the installed version and the ones allowed before; a record about a
# version no newer than the installed one is gone
pins_step() {
  lock || return 0
  inst="$(installed)"
  { [ -n "$inst" ] && echo "$inst"; allowed_now; } | grep . | write_pins
  drop_old_record "$inst"
}
# ---- 131.4: the .rpm's %post: the keep-out file keeps only versions newer than the one being installed (given by the
# package itself: no rpm query inside rpm's own transaction)
rpm_post() {   # VERSION
  vok "${1:-}" || return 0
  lock || return 0
  kept_now | while IFS= read -r v; do newer "$v" "$1" && echo "$v"; done | write_keepout "$1"
  drop_old_record "$1"
}

case "${1:-}" in
  deb)
    # version 2: "VERSION 2", the configuration lines, an empty line, then NAME OLD COMPARE NEW FILE for each package
    files=""
    read -r head || exit 0
    case "$head" in "VERSION 2"*) ;; *) say "apt spoke another version than 2 ($head): the check cannot read it"; cat > /dev/null; exit 1 ;; esac
    while IFS= read -r l; do [ -z "$l" ] && break; done
    while IFS=' ' read -r name old cmp new file rest; do
      name="${name%%:*}"
      [ "$name" = deepnile ] || continue
      case "$file" in "**CONFIGURE**"|"**REMOVE**"|"") continue ;; esac
      files="$files$new $file
"
    done
    [ -n "$files" ] || exit 0
    printf '%s' "$files" | while IFS=' ' read -r new file; do
      [ -n "$file" ] || continue
      check "$file" deb "$new" || exit 1
    done || exit 1
    exit 0
    ;;
  index) index_check; exit 0 ;;
  pins) pins_step; exit 0 ;;
  rpm-index) KIND=rpm; as_root || exit 0; index_check "${2:-}"; exit 0 ;;   # a user's dnf loads the metadata too: nothing
  rpm-post) KIND=rpm; rpm_post "${2:-}"; exit 0 ;;
  rpm)
    KIND=rpm
    v="${2:-}"; repo="${3:-}"; loc="${4:-}"; cache="${5:-}"
    [ -n "$v" ] || exit 0
    case "$loc" in
      /*) f="$loc" ;;
      *) base="${loc##*/}"; n=0; f=""
         for x in "$cache/$repo"-*/packages/"$base"; do [ -f "$x" ] && { n=$((n + 1)); f="$x"; }; done
         [ "$n" = 1 ] || refuse rpm "refused not_found: $base is in dnf's cache $n times, not once" "$v" "" ;;
    esac
    check "$f" rpm "$v"
    exit 0
    ;;
  *) say "pkgcheck.sh deb | index | pins | rpm VERSION REPO_ID LOCATION CACHEDIR | rpm-index CACHEDIR | rpm-post VERSION"; exit 2 ;;
esac
