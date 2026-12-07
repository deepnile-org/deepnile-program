#!/bin/bash
# os.h's Linux body on its own (docs/program-spec.md 51, "Linux's body"): OS1-OS17, run inside Ubuntu (WSL 2 on the lab PC):
#   wsl -d Ubuntu-24.04 -- bash tools/engine/test/test_os_linux.sh   (from the tree's root, as WSL sees it)
# OS1 the core's headers (os.h, tuf.h, fetch.h, part.h, history.h) and oscheck compiled by g++ with -Wall -Wextra, no
# warning; OS2 the file layer's round; OS3 SHA-256 of "abc" is FIPS 180-2's vector; OS4 ECDSA P-256 and P-384 and RSA-PSS
# (SHA-256, salt of the digest's length) signatures made by the openssl tool: good; OS5 a byte changed, a key of another
# curve for the scheme, an RSA key under 2048 bits: bad; OS6 one GET from a loopback server: 200, the Date read, the
# body's hash its file's; OS7 a missing file: 404; a closed port: no answer; OS8 seal_key where no keyring answers gives the plain
# form, the seed's 64 hex and a newline (E.9, decision 217); OS9 a child's exit code and log, a child killed with its group, a missing
# program refused (step 4); OS10 the channel: opened, a second open refused as held (F04), a line each way; OS11
# step 5's readings against the system's own (/proc, df, uname, nproc, date), idle, full screen and internet unknown, the
# cards as the system counts them (P94); OS12 an XDG
# autostart entry found, switched off and on; OS13-OS14 step 5b's clocks, folders, lock and IPv6 reading; OS15-OS17 the
# engine itself built, its selftest, a start, a second engine refused by the lock, a clean stop on SIGTERM. Nothing reaches
# the user's own session bus, desktop or system bus (P94), whoever runs it.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; ENG="$HERE/.."
T="$(mktemp -d /tmp/dn-oscheck-XXXXXX)"; SRV=""; EP=""
trap '[ -n "$SRV" ] && kill "$SRV" 2>/dev/null; [ -n "$EP" ] && kill "$EP" 2>/dev/null; rm -rf "$T"' EXIT
# P94: nothing the suite starts reaches the user's own session (run_linux.sh's file mode, RD-I4): no session bus (GLib
# would find one at $XDG_RUNTIME_DIR/bus, so the runtime folder is the suite's own), no desktop, no system bus. Run as a
# user with a desktop session (WSLg's), an engine's key would otherwise wait on that keyring's first prompt (OS17)
unset DBUS_SESSION_BUS_ADDRESS DISPLAY WAYLAND_DISPLAY
export XDG_RUNTIME_DIR="$T/rt" DBUS_SYSTEM_BUS_ADDRESS="unix:path=$T/no-system-bus"; mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
pass=0; total=0
case_() { total=$((total + 1)); if [ "$2" = "ok" ]; then pass=$((pass + 1)); echo "$1 PASS: $3"; else echo "$1 FAIL: $3"; fi; }

FLAGS="$(pkg-config --cflags --libs libcurl openssl)"
gcc -O2 -c "$ENG/../crypto/monocypher/monocypher.c" -o "$T/monocypher.o" 2> "$T/mono.txt"
if g++ -std=c++17 -O1 -Wall -Wextra -I"$ENG" "$HERE/oscheck.cpp" "$T/monocypher.o" $FLAGS -o "$T/oscheck" 2> "$T/build.txt"; then
  w=$(grep -c 'warning:' "$T/build.txt"); case_ OS1 "$([ "$w" = 0 ] && echo ok)" "built; $w warnings$( [ "$w" != 0 ] && echo ": $(grep -m3 'warning:' "$T/build.txt" | tr '\n' ' ')")"
else
  case_ OS1 no "the build failed: $(grep -m5 'error' "$T/build.txt" | tr '\n' ' ')"; echo "== $pass of $total pass"; exit 1
fi
X="$T/oscheck"

mkdir -p "$T/files"   # its own folder: files makes DIR/oscheck, and the binary is $T/oscheck
o=$("$X" files "$T/files" 2>&1); case_ OS2 "$([ "$o" = "files ok" ] && echo ok)" "$o"

o=$("$X" sha256 abc); case_ OS3 "$([ "$o" = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad" ] && echo ok)" "$o"

cd "$T"; printf 'the canonical signed part of a TUF role' > msg
openssl ecparam -name prime256v1 -genkey -noout -out p256.key 2>/dev/null; openssl ec -in p256.key -pubout -out p256.pem 2>/dev/null
openssl ecparam -name secp384r1 -genkey -noout -out p384.key 2>/dev/null; openssl ec -in p384.key -pubout -out p384.pem 2>/dev/null
openssl genrsa -out rsa.key 3072 2>/dev/null; openssl rsa -in rsa.key -pubout -out rsa.pem 2>/dev/null
openssl genrsa -out small.key 1024 2>/dev/null; openssl rsa -in small.key -pubout -out small.pem 2>/dev/null
openssl dgst -sha256 -sign p256.key -out p256.sig msg; openssl dgst -sha384 -sign p384.key -out p384.sig msg
openssl dgst -sha256 -sigopt rsa_padding_mode:pss -sigopt rsa_pss_saltlen:digest -sign rsa.key -out rsa.sig msg
openssl dgst -sha256 -sigopt rsa_padding_mode:pss -sigopt rsa_pss_saltlen:digest -sign small.key -out small.sig msg
a=$("$X" verify ecdsa ecdsa-sha2-nistp256 p256.pem msg p256.sig); b=$("$X" verify ecdsa ecdsa-sha2-nistp384 p384.pem msg p384.sig)
c=$("$X" verify rsa rsassa-pss-sha256 rsa.pem msg rsa.sig)
case_ OS4 "$([ "$a$b$c" = "goodgoodgood" ] && echo ok)" "P-256 $a, P-384 $b, RSA-PSS $c"
cp msg msg2; printf 'X' | dd of=msg2 bs=1 seek=3 conv=notrunc 2>/dev/null
d=$("$X" verify ecdsa ecdsa-sha2-nistp256 p256.pem msg2 p256.sig); e=$("$X" verify ecdsa ecdsa-sha2-nistp384 p256.pem msg p256.sig)
f=$("$X" verify rsa rsassa-pss-sha256 small.pem msg small.sig); g=$("$X" verify rsa rsassa-pss-sha256 rsa.pem msg2 rsa.sig)
case_ OS5 "$([ "$d$e$f$g" = "badbadbadbad" ] && echo ok)" "a byte changed $d, a P-256 key as P-384 $e, RSA 1024 $f, RSA a byte changed $g"

mkdir -p www; head -c 300000 /dev/urandom > www/blob.bin; want=$(sha256sum www/blob.bin | cut -d' ' -f1)
python3 -u -m http.server 0 --bind 127.0.0.1 --directory www > srv.txt 2>&1 & SRV=$!
for i in $(seq 1 50); do port=$(grep -o 'port [0-9]*' srv.txt | grep -o '[0-9]*' | head -1); [ -n "$port" ] && break; sleep 0.1; done
o=$("$X" get "http://127.0.0.1:$port/blob.bin")
case_ OS6 "$([ "$o" = "status 200, date yes, 300000 bytes, sha256 $want" ] && echo ok)" "$o"
o1=$("$X" get "http://127.0.0.1:$port/missing.bin"); free=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
o2=$("$X" get "http://127.0.0.1:$free/x")
case_ OS7 "$([[ "$o1" == "status 404,"* ]] && [ "$o2" = "no answer" ] && echo ok)" "missing: $o1; closed port: $o2"

# E.9: no session bus and no runtime folder, so no keyring answers: the plain form (a real keyring is never written)
mkdir -p "$T/noxdg"; o=$(env -u DBUS_SESSION_BUS_ADDRESS -u DISPLAY -u WAYLAND_DISPLAY XDG_RUNTIME_DIR="$T/noxdg" "$X" seal)
case_ OS8 "$([ "$o" = "plain 65 bytes, the seed's hex" ] && echo ok)" "$o"
o=$("$X" children "$T" 2>&1); case_ OS9 "$([ "$o" = "children ok" ] && echo ok)" "$o"
o=$("$X" pipes "$T" 2>&1); case_ OS18 "$([ "$o" = "pipes ok" ] && echo ok)" "$o"   # P35: the exact environment, the pipes
o=$("$X" channel "oscheck-$$" 2>&1); case_ OS10 "$([ "$o" = "channel ok" ] && echo ok)" "$o"

# OS11 step 5's readings, each against the system's own word (idle, full screen and internet unknown here: no session)
"$X" system "$T" > sys.txt 2>&1; v() { grep -m1 "^$1 " sys.txt | cut -d' ' -f2-; }
mt=$(awk '/^MemTotal:/ {print $2 * 1024}' /proc/meminfo); dk=$(df -P -B1 "$T" | awk 'NR == 2 {print $2}')
read -r m_total m_free <<< "$(v memory)"; read -r d_known d_free d_total <<< "$(v disk)"
rel=$(uname -r); ver=$(v os); mins=$(( 10#$(date +%H) * 60 + 10#$(date +%M) )); got=$(v minutes)
bad=""
[ "$m_total" = "$mt" ] && [ "$m_free" -gt 0 ] && [ "$m_free" -le "$m_total" ] || bad="$bad memory($m_total $m_free, the kernel $mt);"
[ "$d_known" = 1 ] && [ "$d_total" = "$dk" ] && [ "$d_free" -gt 0 ] && [ "$d_free" -le "$d_total" ] || bad="$bad disk($d_known $d_free $d_total, df $dk);"
[[ "$rel" == "$ver"* ]] || bad="$bad os($ver, uname $rel);"
[ "$(v arch)" = "$( [ "$(uname -m)" = aarch64 ] && echo arm64 || echo x64)" ] || bad="$bad arch($(v arch));"
[ "$(v cpus)" = "$(nproc)" ] || bad="$bad cpus($(v cpus), nproc $(nproc));"
[ -n "$(v processor)" ] || bad="$bad processor(empty);"
[ "$(v self)" = "$X" ] || bad="$bad self($(v self));"
[ "$(v home)" = "$HOME" ] && [ "$(v data)" = "$HOME/.local/share" ] || bad="$bad home($(v home)) data($(v data));"
xd=$(XDG_DATA_HOME="$T/xdg" "$X" system "$T" | grep -m1 '^data ' | cut -d' ' -f2-); [ "$xd" = "$T/xdg" ] || bad="$bad XDG_DATA_HOME($xd);"
[ "$(v date)" = "$(date +%F)" ] || bad="$bad date($(v date));"
[ $(( got - mins )) -ge -1 ] && [ $(( got - mins )) -le 1 ] || bad="$bad minutes($got against $mins);"
# P94: the cards as the system counts them (86.3): the PCI display devices under /sys/class/drm (LC-I1), or where there
# are none, the GPUs nvidia-smi lists (WSL lends the PC's NVIDIA card through NVML)
nd=$(for c in /sys/class/drm/card[0-9]*; do [ "$(basename "$(readlink -f "$c/device/subsystem" 2>/dev/null)")" = pci ] || continue
       case "$(cat "$c/device/class" 2>/dev/null)" in 0x03*) readlink -f "$c/device";; esac; done | sort -u | grep -c .)
if [ "$nd" = 0 ] && command -v nvidia-smi > /dev/null; then nc=$(nvidia-smi -L 2>/dev/null | grep -c '^GPU '); else nc=$nd; fi
[ "$(v idle)$(v full_screen)$(v internet)" = "unknownunknownunknown" ] && [ "$(v cards)" = "$nc" ] || bad="$bad the desktop's four($(v idle) $(v full_screen) $(v cards) of $nc $(v internet));"
case_ OS11 "$([ -z "$bad" ] && echo ok)" "${bad:-memory, disk, version $ver, $(v arch), $(v cpus) processors, its path, HOME, the data folder, the date and the minutes as the system says; idle, full screen, internet unknown; cards $(v cards) as the system counts; power $(v power)}"

# OS12 the start at sign-in: an XDG autostart entry for the program found, switched off (Hidden=true), then on again
mkdir -p "$T/cfg/autostart"; printf '[Desktop Entry]\nType=Application\nName=DeepNile\nExec=/opt/deepnile/dn-shell --background\n' > "$T/cfg/autostart/deepnile.desktop"
o=$(XDG_CONFIG_HOME="$T/cfg" "$X" autostart /opt/deepnile/dn-shell 2>&1); h=$(grep -c '^Hidden=' "$T/cfg/autostart/deepnile.desktop")
o2=$(XDG_CONFIG_HOME="$T/cfg" "$X" autostart /opt/other/dn-shell 2>&1)
case_ OS12 "$([ "$o" = "autostart ok" ] && [ "$h" = 0 ] && [ "$o2" = "FAIL the entry not found" ] && echo ok)" "$o; Hidden lines left $h; another program's: $o2"

# OS13 and OS14 step 5b's calls: the clocks; the folders, the lock and an IPv6 address
o=$("$X" clock 2>&1); case_ OS13 "$([ "$o" = "clock ok" ] && echo ok)" "$o"
o=$("$X" folder "$T" 2>&1); case_ OS14 "$([ "$o" = "folder ok" ] && echo ok)" "$o"

# OS15-OS17 the engine itself on Linux (step 5b: the core asks its system only through os.h). OS15 dn_engine.cpp built by
# g++ with -Wall -Wextra, no warning from the engine's own files (the network's headers are theirs: counted apart);
# OS16 its --selftest; OS17 it starts on a folder with a space in its name, a second engine there is refused by the
# lock (exit 2), SIGTERM stops it cleanly (exit 0, QUIT and STOPPED in its log, clean_stop, the token gone)
words="$ENG/data/bip39-english.txt"
if [ "$(sha256sum "$words" | cut -d' ' -f1)" = "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda" ] && [ "$(tr -d '\r' < "$words" | grep -c .)" = 2048 ]; then
  { echo "// Made by test_os_linux.sh from data/bip39-english.txt (BIP 39's English list), as build-msvc.ps1 makes it. Do not edit."
    echo '#pragma once'; echo 'static const char* const BIP39[2048] = {'
    tr -d '\r' < "$words" | grep . | sed 's/.*/"&"/' | paste -sd,; echo '};'; } > "$T/bip39_words.h"
fi
if [ -f "$T/bip39_words.h" ] && g++ -std=c++17 -O1 -Wall -Wextra -I"$ENG" -I"$T" "$ENG/dn_engine.cpp" "$T/monocypher.o" $FLAGS -pthread -o "$T/dn-engine" 2> "$T/eng-build.txt"; then
  ours=$(grep 'warning:' "$T/eng-build.txt" | grep -v -e '/mt-block/' -e '/mt-dir/' -e '/crypto/' | wc -l); theirs=$(grep 'warning:' "$T/eng-build.txt" | grep -c -e '/mt-block/' -e '/mt-dir/' -e '/crypto/')
  case_ OS15 "$([ "$ours" = 0 ] && echo ok)" "built; $ours warnings in the engine's files$( [ "$ours" != 0 ] && echo ": $(grep 'warning:' "$T/eng-build.txt" | grep -v -e '/mt-block/' -e '/mt-dir/' -e '/crypto/' | head -3 | tr '\n' ' ')"); $theirs in the network's headers"
  "$T/dn-engine" --selftest > "$T/eng-selftest.txt" 2>&1; sc=$?
  case_ OS16 "$([ "$sc" = 0 ] && echo ok)" "exit $sc; $(grep -c '^ok' "$T/eng-selftest.txt") lines ok$(grep -m3 '^FAIL' "$T/eng-selftest.txt" | tr '\n' ' ' | sed 's/^/; /')"
  D="$T/eng data"; mkdir -p "$D"
  "$T/dn-engine" --data "$D" --test > "$T/eng-out.txt" 2>&1 & EP=$!
  for i in $(seq 1 100); do [ -f "$D/run/token" ] && [ -f "$D/run/channel" ] && break; sleep 0.1; done
  up=$([ -f "$D/run/token" ] && echo yes || echo no); sleep 0.5
  timeout 20 "$T/dn-engine" --data "$D" --test > "$T/eng-second.txt" 2>&1; second=$?   # 124: it did not end
  kill -TERM "$EP" 2>/dev/null; for i in $(seq 1 150); do kill -0 "$EP" 2>/dev/null || break; sleep 0.1; done
  kill -0 "$EP" 2>/dev/null && { kill -KILL "$EP" 2>/dev/null; hung=yes; } || hung=no   # past 15 s: killed, the case fails
  wait "$EP"; code=$?; EP=""; [ "$hung" = yes ] && code="still running 15 s after SIGTERM"
  cat "$D"/logs/engine-*.log > "$T/eng-log.txt" 2>/dev/null
  quit=$(grep -c "QUIT the system's end of session" "$T/eng-log.txt"); stopped=$(grep -c "STOPPED clean" "$T/eng-log.txt")
  refused=$(grep -c "REFUSED another engine holds this data folder's lock" "$T/eng-log.txt"); clean=$(grep -c '"clean_stop":true' "$D/state.json" 2>/dev/null)
  left=$([ -f "$D/run/token" ] && echo yes || echo no)
  case_ OS17 "$([ "$up" = yes ] && [ "$second" = 2 ] && [ "$code" = 0 ] && [ "$quit" = 1 ] && [ "$stopped" = 1 ] && [ "$refused" = 1 ] && [ "$clean" = 1 ] && [ "$left" = no ] && echo ok)" "up $up; a second engine: exit $second, $refused REFUSED line; SIGTERM: exit $code, QUIT $quit, STOPPED $stopped, clean_stop $clean, the token left $left"
  [ "$ours" != 0 ] && cp "$T/eng-build.txt" /tmp/dn-eng-build.txt 2>/dev/null   # every warning kept for reading (the folder goes)
  cp "$T/eng-log.txt" /tmp/dn-eng-log.txt 2>/dev/null; cp "$T/eng-out.txt" /tmp/dn-eng-out.txt 2>/dev/null
else
  case_ OS15 no "the engine's build failed: $(grep -m6 'error' "$T/eng-build.txt" 2>/dev/null | tr '\n' ' ')$( [ -f "$T/bip39_words.h" ] || echo 'the word list is not BIP 39'"'"'s English')"
  case_ OS16 no "not built"; case_ OS17 no "not built"
  cp "$T/eng-build.txt" /tmp/dn-eng-build.txt 2>/dev/null   # kept for reading after the run (the folder goes)
fi
echo "== $pass of $total pass"
[ "$pass" = "$total" ]
