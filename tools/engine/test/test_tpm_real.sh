#!/bin/bash
# Section 102.6's owed case (open item E.9 (d); round P103b): the key file sealed by the machine's TPM, "DNK1" 'T', on
# a Linux whose kernel shows a TPM 2.0 at /dev/tpmrm0, with NO test switch: the release's own path (the kernel's
# driver and its resource manager), which test_tpm_linux.sh's swtpm socket (TP1-TP10, WSL) does not reach. Run as a
# user in the group tss, from a copy of the tree, on a lab machine whose user may run sudo without a password (the lab's
# Hyper-V machine dn-gnome: experiments/p103-make-vm.ps1; sudo serves TR3's other account and TR8's raw device only).
# Needs g++, pkg-config, libcurl's and OpenSSL's headers (build-linux.sh), swtpm and tpm2-tools.
#   bash test_tpm_real.sh [TRn ...]  prints "TRn PASS|FAIL: ...", then "== N of M pass"; exit 0 only when all pass;
#                                    named cases alone when given (a case's own files are made first: TR6 and
#                                    TR7 seal TR1's file without TR1's checks)
# TR1 sealed by the chip and read back (tpmcheck, keycheck: the readers' one path), its key the plain form's; the file's
# form and lengths, SEC-I3 on its bytes; the chip's maker and both times printed. TR2 the chip's file on another TPM (a
# swtpm here) refused, and a swtpm's file on the chip refused (SEC-I6, both ways). TR3 an account outside tss (nobody):
# the reader's words and the writer's no_tpm, no file. TR4 oscheck's seal (os_linux.inc's seal_key) with no keyring:
# tpm. TR5 ten seals and ten reads, each right and each within 5 s (a timing check: ten of ten). TR6 mt-node built here
# from the tree's sources: --show-keys on TR1's file gives TR1's key. TR7 the engine built here (build-linux.sh),
# started with --test on a new data folder and no keyring: its device key made in 'T' with 102.2's line, id.get's keys
# "protected"; started again: no second key, the file unchanged and read by keycheck. TR8 after every other case, no
# persistent handle that was not there before and no transient one on the raw device /dev/tpm0 (SEC-I7), with the
# check's own proof (a storage key left on purpose, seen, then flushed).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; ENG="$(cd "$HERE/.." && pwd)"; L="$(cd "$ENG/../mt-link" && pwd)"
T="$(mktemp -d /tmp/dn-tpmr-XXXXXX)"; U="$(mktemp -d /tmp/dn-tpmr-other-XXXXXX)"
PIDS=()
cleanup() { for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done; sleep 0.3; rm -rf "$T" "$U"; }
trap cleanup EXIT
unset DBUS_SESSION_BUS_ADDRESS DISPLAY WAYLAND_DISPLAY DN_TEST_TPM_SOCKET
export XDG_RUNTIME_DIR="$T/rt" DBUS_SYSTEM_BUS_ADDRESS="unix:path=$T/no-system-bus"; mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
pass=0; total=0
case_() { total=$((total + 1)); if [ "$2" = "ok" ]; then pass=$((pass + 1)); echo "$1 PASS: $3"; else echo "$1 FAIL: $3"; fi; }
stop0() { echo "TR0 FAIL: $1"; echo "== 0 of 1 pass"; exit 1; }
for t in swtpm tpm2_getcap tpm2_flushcontext g++ gcc pkg-config python3; do command -v "$t" > /dev/null || stop0 "$t is not on this system"; done
[ -c /dev/tpmrm0 ] || stop0 "no /dev/tpmrm0 on this system"
sudo -n true 2> /dev/null || stop0 "sudo asks for a password here (TR3 and TR8 need it without one)"
id -nG | tr ' ' '\n' | grep -qx tss || stop0 "this account is not in the group tss"
ms() { echo $(( ($(date +%s%N) - $1) / 1000000 )); }
SEL="${*:-}"; want() { [ -z "$SEL" ] || [[ " $SEL " == *" $1 "* ]]; }

# ---- builds: tpmcheck, keycheck, oscheck (as test_tpm_linux.sh's)
gcc -O2 -c "$ENG/../crypto/monocypher/monocypher.c" -o "$T/monocypher.o" 2> "$T/mono.txt" || stop0 "monocypher not built"
FLAGS="$(pkg-config --cflags --libs libcurl openssl)"
bad=""
for p in tpmcheck keycheck; do g++ -std=c++17 -O1 -Wall -Wextra "$HERE/$p.cpp" "$T/monocypher.o" -pthread -o "$T/$p" 2> "$T/$p.build.txt" || bad="$bad $p"; done
g++ -std=c++17 -O1 -Wall -Wextra -I"$ENG" "$HERE/oscheck.cpp" "$T/monocypher.o" $FLAGS -o "$T/oscheck" 2> "$T/oscheck.build.txt" || bad="$bad oscheck"
[ -z "$bad" ] || stop0 "not built:$bad: $(cat "$T"/*.build.txt | grep -m5 error | tr '\n' ' ')"
TC="$T/tpmcheck"; KC="$T/keycheck"; OC="$T/oscheck"
MAKER=$(tpm2_getcap -T device:/dev/tpmrm0 properties-fixed 2>/dev/null | grep -A2 'TPM2_PT_MANUFACTURER' | grep -m1 'value:' | sed 's/.*value: *//; s/"//g')
FW=$(tpm2_getcap -T device:/dev/tpmrm0 properties-fixed 2>/dev/null | grep -A1 'TPM2_PT_FIRMWARE_VERSION_1' | grep -m1 'raw:' | sed 's/.*raw: *//')
P0=$(tpm2_getcap -T device:/dev/tpmrm0 handles-persistent 2>&1)   # the chip's persistent handles before this run
SEED=000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f
printf '%s\n' "$SEED" > "$T/plain.key"
PK=$("$KC" "$T/plain.key")

if want TR1; then
# TR1
t0=$(date +%s%N); o=$("$TC" seal "$T/k1" "$SEED" 2>&1); c=$?; s_ms=$(ms "$t0")
t0=$(date +%s%N); r=$("$KC" "$T/k1" 2>&1); rc=$?; r_ms=$(ms "$t0")
form=$(python3 - "$T/k1" "$SEED" <<'EOF'
import sys
b = open(sys.argv[1], "rb").read(); s = bytes.fromhex(sys.argv[2])
if b[:5] != b"DNK1T" or len(b) > 1024: print("not the form: %r, %d bytes" % (b[:5], len(b))); sys.exit()
at = 5; parts = []
for i in range(2):
    n = b[at] | b[at + 1] << 8; at += 2; p = b[at:at + n]; at += n
    if len(p) != n or (p[0] << 8 | p[1]) != n - 2: print("part %d's lengths" % i); sys.exit()
    parts.append(p)
if at != len(b): print("bytes left over"); sys.exit()
if s in b or sys.argv[2].encode() in b: print("the seed is in the file (SEC-I3)"); sys.exit()
print("ok %d bytes: public %d, private %d" % (len(b), len(parts[0]), len(parts[1])))
EOF
)
case_ TR1 "$([ "$c" = 0 ] && [ "$o" = "$PK" ] && [ "$rc" = 0 ] && [ "$r" = "$PK" ] && [ "${form:0:2}" = ok ] && echo ok)" "the chip: maker ${MAKER:-unknown}, firmware ${FW:-unknown}; seal exit $c in $s_ms ms, its key ${o:0:16}..; read exit $rc in $r_ms ms, ${r:0:16}..; the plain form's ${PK:0:16}..; $form"
fi

if want TR2; then
# TR2: another TPM, both ways
mkdir -p "$T/sw"
swtpm socket --tpm2 --tpmstate dir="$T/sw" --server type=unixio,path="$T/sw/sock" --ctrl type=unixio,path="$T/sw/sock.ctrl" \
  --flags not-need-init,startup-clear --log file="$T/sw/log" &
PIDS+=($!)
for i in $(seq 50); do [ -S "$T/sw/sock" ] && break; sleep 0.1; done
r2=$(DN_TEST_TPM_SOCKET="$T/sw/sock" "$KC" "$T/k1" 2>&1); rc2=$?
o2=$(DN_TEST_TPM_SOCKET="$T/sw/sock" "$TC" seal "$T/ksw" "$SEED" 2>&1); c2=$?
r2b=$("$KC" "$T/ksw" 2>&1); rc2b=$?
W="was sealed by another TPM, or this TPM was cleared: the key cannot be opened here (TPM code 0x"
case_ TR2 "$([ "$rc2" = 3 ] && [[ "$r2" == *"$W"* ]] && [ "$c2" = 0 ] && [ "$o2" = "$PK" ] && [ "$rc2b" = 3 ] && [[ "$r2b" == *"$W"* ]] && echo ok)" "the chip's file on a swtpm: exit $rc2: ${r2##*: }; a swtpm's file (sealed: exit $c2) on the chip: exit $rc2b: ${r2b##*: }"
fi

if want TR3; then
# TR3: an account outside tss
cp "$TC" "$KC" "$T/k1" "$U/"; chmod 755 "$U"; chmod 755 "$U/tpmcheck" "$U/keycheck"; chmod 644 "$U/k1"
r3=$(cd /tmp && sudo -n -u nobody "$U/keycheck" "$U/k1" 2>&1); rc3=$?
o3=$(cd /tmp && sudo -n -u nobody "$U/tpmcheck" seal "$U/k3" "$SEED" 2>&1); c3=$?
case_ TR3 "$([ "$rc3" = 3 ] && [[ "$r3" == *"and this account cannot open it (/dev/tpmrm0): its owner's setup gives that access" ]] && [ "$c3" = 4 ] && [ "$o3" = "no_tpm this account cannot open the TPM (/dev/tpmrm0: Permission denied)" ] && [ ! -e "$U/k3" ] && echo ok)" "nobody's read: exit $rc3: ${r3##*), }; its seal: exit $c3: $o3; a file: $([ -e "$U/k3" ] && echo yes || echo no)"
fi

if want TR4; then
# TR4: the writer's order with no keyring
o4=$("$OC" seal 2>&1)
case_ TR4 "$([[ "$o4" == "tpm "*" bytes" ]] && echo ok)" "no keyring, the chip: $o4"
fi

if want TR5; then
# TR5: ten seals and ten reads, each within 5 s
sbad=""; rbad=""; S=(); R=()
for i in $(seq 10); do
  t0=$(date +%s%N); o=$("$TC" seal "$T/k5-$i" "$SEED" 2>&1); c=$?; m=$(ms "$t0"); S+=("$m")
  { [ "$c" = 0 ] && [ "$o" = "$PK" ] && [ "$m" -lt 5000 ]; } || sbad="$sbad seal $i: exit $c, $m ms, ${o:0:40};"
  t0=$(date +%s%N); r=$("$KC" "$T/k1" 2>&1); rc=$?; m=$(ms "$t0"); R+=("$m")
  { [ "$rc" = 0 ] && [ "$r" = "$PK" ] && [ "$m" -lt 5000 ]; } || rbad="$rbad read $i: exit $rc, $m ms, ${r:0:40};"
done
med() { printf '%s\n' "$@" | sort -n | awk '{a[NR]=$1} END {printf "median %d ms, longest %d ms", (a[int((NR+1)/2)]+a[int(NR/2)+1])/2, a[NR]}'; }
case_ TR5 "$([ -z "$sbad$rbad" ] && echo ok)" "ten seals: $(med "${S[@]}"); ten reads: $(med "${R[@]}")${sbad:+; $sbad}${rbad:+; $rbad}"
fi

if want TR6; then
# TR6: mt-node from the tree's sources (TR1's file sealed here when TR1 did not run)
[ -e "$T/k1" ] || "$TC" seal "$T/k1" "$SEED" > /dev/null
mkdir -p "$T/node-obj"
for f in "$L/lz4.c" "$L"/zstd/lib/*/*.c; do gcc -c -O1 -DZSTD_DISABLE_ASM -I"$L/zstd/lib" "$f" -o "$T/node-obj/$(basename "$f" .c).o" || break; done
if g++ -std=c++17 -O1 -I"$L" -I"$L/zstd/lib" "$L/mt-node.cpp" "$T"/node-obj/*.o "$T/monocypher.o" -pthread -o "$T/mt-node" 2> "$T/mt-node.build.txt"; then
  sk=$(timeout 60 "$T/mt-node" --device-key "$T/k1" --show-keys 2>&1 | grep -o 'device key [0-9a-f]\{64\}' | head -1)
  pk=$(timeout 60 "$T/mt-node" --device-key "$T/plain.key" --show-keys 2>&1 | grep -o 'device key [0-9a-f]\{64\}' | head -1)
  case_ TR6 "$([ -n "$sk" ] && [ "$sk" = "$pk" ] && echo ok)" "mt-node on the chip's file: ${sk:11:16}..; on the plain form: ${pk:11:16}.."
else case_ TR6 no "mt-node not built: $(grep -m3 error "$T/mt-node.build.txt" | tr '\n' ' ')"; fi
fi

if want TR7; then
# TR7: the engine's own device key
if bash "$ENG/build-linux.sh" "$T/eng" > "$T/eng-build.txt" 2>&1 && [ -x "$T/eng/dn-engine" ]; then
  o7=$(DN_ENGINE="$T/eng/dn-engine" KC="$KC" timeout 120 python3 - "$HERE" <<'EOF'
import hashlib, os, subprocess, sys
sys.path.insert(0, sys.argv[1])
from engtest import Engine
def keys(c):   # id.get answers after the agreement (test_first.py's agree)
    m = c.call("id.get")
    if not m.get("ok") and m.get("err", {}).get("d", {}).get("for") == "legal.agree":
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        m = c.call("id.get")
    return m.get("r", {}).get("device", {}).get("keys") if m.get("ok") else "refused: %s" % m.get("err", {}).get("code")
e = Engine()
try:
    e.start(); c = e.chan(); k1 = keys(c); c.close(); e.quit()
    f = os.path.join(e.data, "keys", "device.key"); b = open(f, "rb").read(); h = hashlib.sha256(b).hexdigest()
    e.start(); c = e.chan(); k2 = keys(c); c.close(); e.quit()
    b2 = open(f, "rb").read(); log = e.log()
    made = log.count("the device key was made now, sealed by this computer's TPM: no keyring answers on this computer")
    other = [l for l in log.splitlines() if "device key was made now" in l and "TPM" not in l]
    note = [l for l in log.splitlines() if "TPM did not seal it" in l]
    r = subprocess.run([os.environ["KC"], f], capture_output=True, text=True)
    ok = b[:5] == b"DNK1T" and made == 1 and not other and not note and k1 == "protected" and k2 == "protected" and b2 == b and r.returncode == 0 and len(r.stdout.strip()) > 0
    print(("ok " if ok else "no ") + "form %r, %d bytes; the TPM's line %d time(s)%s%s; id.get's keys %s, then %s; unchanged at the second start: %s; keycheck exit %d (%s..)"
          % (b[:5], len(b), made, "; another key line: " + other[0][-80:] if other else "", "; " + note[0][-120:] if note else "", k1, k2, b2 == b, r.returncode, r.stdout.strip()[:16]))
finally:
    e.close()
EOF
); case_ TR7 "$([ "${o7:0:2}" = ok ] && echo ok)" "${o7:3}"
else case_ TR7 no "the engine not built: $(tail -3 "$T/eng-build.txt" | tr '\n' ' ')"; fi
fi

if want TR8; then
# TR8: SEC-I7 on the chip, with the check's own proof (a raw CreatePrimary on /dev/tpm0, which has no resource manager)
P1=$(tpm2_getcap -T device:/dev/tpmrm0 handles-persistent 2>&1)
tr0=$(sudo -n tpm2_getcap -T device:/dev/tpm0 handles-transient 2>&1)
sudo -n python3 - <<'EOF'
import struct
t = struct.pack(">HHIH", 0x23, 0xB, 0x30472, 0) + struct.pack(">HHH", 6, 128, 0x43) + struct.pack(">HHH", 0x10, 3, 0x10) + struct.pack(">HH", 0, 0)
p = struct.pack(">HHH", 4, 0, 0) + struct.pack(">H", len(t)) + t + struct.pack(">HI", 0, 0)
c = struct.pack(">III", 0x131, 0x40000001, 9) + struct.pack(">IHBH", 0x40000009, 0, 0, 0) + p
c = struct.pack(">HI", 0x8002, 6 + len(c)) + c
import os
fd = os.open("/dev/tpm0", os.O_RDWR); os.write(fd, c); os.read(fd, 4096); os.close(fd)
EOF
seen=$(sudo -n tpm2_getcap -T device:/dev/tpm0 handles-transient 2>&1)
sudo -n tpm2_flushcontext -T device:/dev/tpm0 -t > /dev/null 2>&1
gone=$(sudo -n tpm2_getcap -T device:/dev/tpm0 handles-transient 2>&1)
case_ TR8 "$([ "$P1" = "$P0" ] && [ -z "$tr0" ] && [[ "$seen" == *"0x80"* ]] && [ -z "$gone" ] && echo ok)" "persistent handles after TR1-TR7 as before ($([ "$P1" = "$P0" ] && echo yes || echo "no: before [$P0], after [$P1]"); ${P0:-none}); transient on /dev/tpm0: ${tr0:-none}; the check's own proof: a handle left on purpose seen ($([ -n "$seen" ] && echo yes || echo no)), then flushed ($([ -z "$gone" ] && echo yes || echo no))"
fi
echo "== $pass of $total pass"
[ "$pass" = "$total" ]
