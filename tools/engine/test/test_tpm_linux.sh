#!/bin/bash
# Section 102 (link-security-spec 9e.1): the key file sealed by the machine's TPM, "DNK1" 'T', on Linux. TP1-TP10 in
# WSL's Ubuntu as dn, against swtpm's TPM 2.0 on a Unix socket (WSL's kernel has no vTPM proxy): the test switch
# DN_TEST_TPM_SOCKET names that socket in place of /dev/tpmrm0 (no release sets it, P-I14). Nothing reaches the user's
# own session (as test_os_linux.sh: its own runtime folder, no session or system bus) unless a case gives it a bus of
# its own (TP6's keyring). Needs swtpm, swtpm-tools and tpm2-tools (the lab's WSL since 4 Dec, round P101).
#   bash test_tpm_linux.sh          prints "TPn PASS|FAIL: ...", then "== N of M pass"; exit 0 only when all pass
# TP1 sealed and read back (keycheck, the readers' one path; the plain form's key the same); the file's form and its
# lengths; SEC-I3 on its bytes. TP2 another swtpm's state: refused (SEC-I6). TP3 no TPM: the reader's words, the
# writer's no_tpm and no file. TP4 a socket of mode 000: the same with the refusal's words. TP5 five damaged files:
# "damaged (DNK1T)", the TPM never asked (the proxy's count stays 0). TP6 oscheck's seal (os_linux.inc's seal_key):
# no keyring and a TPM: tpm; neither: plain; a keyring (fake_secret_service.py on a bus of its own): sealed. TP7 after
# every other case, no persistent and no transient handle on either swtpm (tpm2_getcap: SEC-I7). TP8 the proxy's
# TPM_RC_RETRY to the first two commands: sealed; to every command: "stayed busy" within 2 s, ten times (a timing
# check: ten of ten). TP9 an answer not understood (a size past its bytes; Create's inner length past its end):
# refused, no crash, no handle left. TP10 mt-node built here from the tree's sources: --show-keys on TP1's file gives
# TP1's key.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; ENG="$(cd "$HERE/.." && pwd)"; L="$(cd "$ENG/../mt-link" && pwd)"; B="$(cd "$ENG/../mt-block" && pwd)"
T="$(mktemp -d /tmp/dn-tpm-XXXXXX)"
PIDS=()
cleanup() { for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done; sleep 0.3; for p in "${PIDS[@]}"; do kill -9 "$p" 2>/dev/null; done; rm -rf "$T"; }
trap cleanup EXIT
unset DBUS_SESSION_BUS_ADDRESS DISPLAY WAYLAND_DISPLAY DN_TEST_TPM_SOCKET
export XDG_RUNTIME_DIR="$T/rt" DBUS_SYSTEM_BUS_ADDRESS="unix:path=$T/no-system-bus"; mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
pass=0; total=0
case_() { total=$((total + 1)); if [ "$2" = "ok" ]; then pass=$((pass + 1)); echo "$1 PASS: $3"; else echo "$1 FAIL: $3"; fi; }
for t in swtpm tpm2_getcap g++ python3; do command -v "$t" > /dev/null || { echo "TP0 FAIL: $t is not on this system"; echo "== 0 of 1 pass"; exit 1; }; done

# ---- builds: tpmcheck, keycheck, oscheck (mt-id.h with -Wall -Wextra), and mt-node (TP10)
gcc -O2 -c "$ENG/../crypto/monocypher/monocypher.c" -o "$T/monocypher.o" 2> "$T/mono.txt"
FLAGS="$(pkg-config --cflags --libs libcurl openssl)"
bad=""
for p in tpmcheck keycheck; do
  g++ -std=c++17 -O1 -Wall -Wextra "$HERE/$p.cpp" "$T/monocypher.o" -pthread -o "$T/$p" 2> "$T/$p.build.txt" || bad="$bad $p"
done
g++ -std=c++17 -O1 -Wall -Wextra -I"$ENG" "$HERE/oscheck.cpp" "$T/monocypher.o" $FLAGS -o "$T/oscheck" 2> "$T/oscheck.build.txt" || bad="$bad oscheck"
if [ -n "$bad" ]; then echo "TP0 FAIL: not built:$bad: $(cat "$T"/*.build.txt | grep -m5 error | tr '\n' ' ')"; echo "== 0 of 1 pass"; exit 1; fi
W=$(cat "$T"/tpmcheck.build.txt "$T"/keycheck.build.txt "$T"/oscheck.build.txt | grep -c 'warning:')
[ "$W" = 0 ] || echo "(build warnings: $W: $(cat "$T"/*.build.txt | grep -m3 'warning:' | tr '\n' ' '))"
TC="$T/tpmcheck"; KC="$T/keycheck"; OC="$T/oscheck"

# ---- two swtpm TPMs (A and B), each its own state, raw channel on a Unix socket
start_tpm() {   # NAME
  mkdir -p "$T/$1"
  swtpm socket --tpm2 --tpmstate dir="$T/$1" --server type=unixio,path="$T/$1/sock" --ctrl type=unixio,path="$T/$1/sock.ctrl" \
    --flags not-need-init,startup-clear --log file="$T/$1/log" &
  PIDS+=($!)
  for i in $(seq 50); do [ -S "$T/$1/sock" ] && return 0; sleep 0.1; done
  return 1
}
start_tpm a && start_tpm b || { echo "TP0 FAIL: swtpm did not start"; echo "== 0 of 1 pass"; exit 1; }
A="$T/a/sock"; BB="$T/b/sock"
handles_left() {   # SOCKET: "" when none, else what is there (SEC-I7)
  local p t
  p=$(timeout 10 tpm2_getcap -T "swtpm:path=$1" handles-persistent 2>&1); t=$(timeout 10 tpm2_getcap -T "swtpm:path=$1" handles-transient 2>&1)
  [ -z "$p$t" ] || echo "persistent [$p] transient [$t]"
}
TP7=""   # every check's findings, read by TP7 at the end
after() { local l; l=$(handles_left "$A"); [ -n "$l" ] && TP7="$TP7 after $1 on A: $l;"; l=$(handles_left "$BB"); [ -n "$l" ] && TP7="$TP7 after $1 on B: $l;"; return 0; }
proxy() {   # NAME MODE [N]: fake_tpm.py in front of A, its socket $T/NAME
  rm -f "$T/$1" "$T/$1.ready" "$T/$1.count"
  python3 "$HERE/fake_tpm.py" "$T/$1" "$A" "$2" "${3:-0}" 2> "$T/$1.err" &
  PIDS+=($!)
  for i in $(seq 50); do [ -f "$T/$1.ready" ] && return 0; sleep 0.1; done
  return 1
}
SEED=000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f
printf '%s\n' "$SEED" > "$T/plain.key"
PK=$("$KC" "$T/plain.key")

# TP1
o=$(DN_TEST_TPM_SOCKET="$A" "$TC" seal "$T/k1" "$SEED" 2>&1); c=$?
r=$(DN_TEST_TPM_SOCKET="$A" "$KC" "$T/k1" 2>&1); rc=$?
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
case_ TP1 "$([ "$c" = 0 ] && [ "$o" = "$PK" ] && [ "$rc" = 0 ] && [ "$r" = "$PK" ] && [ "${form:0:2}" = ok ] && echo ok)" "seal exit $c, its key ${o:0:16}..; read exit $rc, ${r:0:16}..; the plain form's ${PK:0:16}..; $form"
after TP1

# TP2
r=$(DN_TEST_TPM_SOCKET="$BB" "$KC" "$T/k1" 2>&1); rc=$?
case_ TP2 "$([ "$rc" = 3 ] && [[ "$r" == *"was sealed by another TPM, or this TPM was cleared: the key cannot be opened here (TPM code 0x"* ]] && echo ok)" "exit $rc: $r"
after TP2

# TP3
r=$(DN_TEST_TPM_SOCKET="$T/none" "$KC" "$T/k1" 2>&1); rc=$?
o=$(DN_TEST_TPM_SOCKET="$T/none" "$TC" seal "$T/k3" "$SEED" 2>&1); c=$?
case_ TP3 "$([ "$rc" = 3 ] && [[ "$r" == *"is sealed by this machine's TPM (DNK1T), and this system shows no TPM ($T/none)" ]] && [ "$c" = 4 ] && [[ "$o" == "no_tpm no TPM here ($T/none)" ]] && [ ! -e "$T/k3" ] && echo ok)" "read exit $rc: ${r##*: }; seal exit $c: $o; a file: $([ -e "$T/k3" ] && echo yes || echo no)"

# TP4
python3 -c "import socket,os,sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1]); os.chmod(sys.argv[1], 0)" "$T/shut"
r=$(DN_TEST_TPM_SOCKET="$T/shut" "$KC" "$T/k1" 2>&1); rc=$?
o=$(DN_TEST_TPM_SOCKET="$T/shut" "$TC" seal "$T/k4" "$SEED" 2>&1); c=$?
case_ TP4 "$([ "$rc" = 3 ] && [[ "$r" == *"and this account cannot open it ($T/shut): its owner's setup gives that access" ]] && [ "$c" = 4 ] && [[ "$o" == "no_tpm this account cannot open the TPM ($T/shut: Permission denied)" ]] && [ ! -e "$T/k4" ] && echo ok)" "read exit $rc: ${r##*), }; seal exit $c: $o"

# TP5: five damaged files through a counting proxy: the TPM never asked
proxy p5 pass
python3 - "$T/k1" "$T" <<'EOF'
import sys
b = open(sys.argv[1], "rb").read(); t = sys.argv[2]
n1 = b[5] | b[6] << 8; pub = b[7:7 + n1]
big = b"\x04\x00" + b"p" * 1024
forms = [b"DNK1T", b"DNK1T" + bytes([200, 0]) + pub, b"DNK1T" + bytes([len(pub) & 255, len(pub) >> 8]) + pub + bytes([len(big) & 255, len(big) >> 8]) + big,
         b + b"x", b[:7] + bytes([pub[0], pub[1] ^ 1]) + b[9:]]
for i, f in enumerate(forms):
    open("%s/d%d" % (t, i + 1), "wb").write(f)
EOF
bad=""
for i in 1 2 3 4 5; do r=$(DN_TEST_TPM_SOCKET="$T/p5" "$KC" "$T/d$i" 2>&1); [[ "$r" == *"is damaged (DNK1T)" ]] || bad="$bad d$i: $r;"; done
cnt=$(cat "$T/p5.count" 2>/dev/null || echo 0)
case_ TP5 "$([ -z "$bad" ] && [ "$cnt" = 0 ] && echo ok)" "${bad:-five damaged forms refused as damaged}; commands the TPM saw: $cnt"

# TP6: the writer's order (os_linux.inc's seal_key through oscheck)
o1=$(DN_TEST_TPM_SOCKET="$A" "$OC" seal 2>&1)
o2=$("$OC" seal 2>&1)
SVC="$B/test/fake_secret_service.py"
o3=$(DN_TEST_TPM_SOCKET="$A" FAKE_SECRET_STORE="$T/store.json" FAKE_SECRET_LOG="$T/svc.log" FAKE_SECRET_LOCKED=0 FAKE_SECRET_WRONG=0 FAKE_SECRET_HANG=0 \
  timeout 60 dbus-run-session -- bash -c '
    python3 "$1" 2>> "$2/svc.err" & s=$!
    for i in $(seq 50); do dbus-send --session --print-reply --dest=org.freedesktop.DBus / org.freedesktop.DBus.NameHasOwner string:org.freedesktop.secrets 2>/dev/null | grep -q "boolean true" && break; sleep 0.1; done
    "$3" seal; kill $s' _ "$SVC" "$T" "$OC" 2>&1)
case_ TP6 "$([[ "$o1" == "tpm "*" bytes" ]] && [ "$o2" = "plain 65 bytes, the seed's hex" ] && [ "$o3" = "sealed 38 bytes" ] && echo ok)" "no keyring, a TPM: $o1; neither: $o2; a keyring: $o3"
after TP6

# TP8: busy
proxy p8a retry 2
o8=$(DN_TEST_TPM_SOCKET="$T/p8a" "$TC" seal "$T/k8" "$SEED" 2>&1); c8=$?
first="two RETRY: seal exit $c8 ($([ "$o8" = "$PK" ] && echo "its key" || echo "$o8")), the proxy saw $(cat "$T/p8a.count") commands"
proxy p8b retry -1
ten=0; slow=""
for i in $(seq 10); do
  t0=$(date +%s%N); o=$(DN_TEST_TPM_SOCKET="$T/p8b" "$TC" seal "$T/k8b-$i" "$SEED" 2>&1); c2=$?; ms=$(( ($(date +%s%N) - t0) / 1000000 ))
  if [ "$c2" = 3 ] && [ "$o" = "refused the TPM stayed busy (TPM code 0x922)" ] && [ "$ms" -lt 2000 ] && [ ! -e "$T/k8b-$i" ]; then ten=$((ten + 1)); else slow="$slow run $i: exit $c2, $ms ms, $o;"; fi
done
case_ TP8 "$([ "$c8" = 0 ] && [ "$o8" = "$PK" ] && [ "$ten" = 10 ] && echo ok)" "$first; always busy: $ten of 10 refused within 2 s$slow"
after TP8

# TP9: answers not understood
proxy p9a badsize
o=$(DN_TEST_TPM_SOCKET="$T/p9a" "$TC" seal "$T/k9a" "$SEED" 2>&1); c=$?
proxy p9b badinner
o2=$(DN_TEST_TPM_SOCKET="$T/p9b" "$TC" seal "$T/k9b" "$SEED" 2>&1); c2=$?
case_ TP9 "$([ "$c" = 3 ] && [ "$o" = "refused the TPM's answer was not understood (its answer ended after 20 bytes)" ] && [ "$c2" = 3 ] && [ "$o2" = "refused the TPM's answer was not understood (Create's parts)" ] && [ ! -e "$T/k9a" ] && [ ! -e "$T/k9b" ] && echo ok)" "a size past its bytes: exit $c, $o; Create's inner length: exit $c2, $o2"
after TP9

# TP10: mt-node from the tree's sources reads TP1's file
mkdir -p "$T/node-obj"
for f in "$L/lz4.c" "$L"/zstd/lib/*/*.c; do gcc -c -O1 -DZSTD_DISABLE_ASM -I"$L/zstd/lib" "$f" -o "$T/node-obj/$(basename "$f" .c).o" || break; done
if g++ -std=c++17 -O1 -I"$L" -I"$L/zstd/lib" "$L/mt-node.cpp" "$T"/node-obj/*.o "$T/monocypher.o" -pthread -o "$T/mt-node" 2> "$T/mt-node.build.txt"; then
  sk=$(DN_TEST_TPM_SOCKET="$A" timeout 30 "$T/mt-node" --device-key "$T/k1" --show-keys 2>&1 | grep -o 'device key [0-9a-f]\{64\}' | head -1)
  pk=$(timeout 30 "$T/mt-node" --device-key "$T/plain.key" --show-keys 2>&1 | grep -o 'device key [0-9a-f]\{64\}' | head -1)
  case_ TP10 "$([ -n "$sk" ] && [ "$sk" = "$pk" ] && echo ok)" "mt-node on the sealed file: ${sk:11:16}..; on the plain form: ${pk:11:16}.."
  after TP10
else case_ TP10 no "mt-node not built: $(grep -m3 error "$T/mt-node.build.txt" | tr '\n' ' ')"; fi

# TP7, with the check's own proof: a storage key made on purpose and left (a raw CreatePrimary, its connection closed:
# swtpm has no resource manager) is seen, then flushed
python3 - "$A" <<'EOF'
import socket, struct, sys
t = struct.pack(">HHIH", 0x23, 0xB, 0x30472, 0) + struct.pack(">HHH", 6, 128, 0x43) + struct.pack(">HHH", 0x10, 3, 0x10) + struct.pack(">HH", 0, 0)
p = struct.pack(">HHH", 4, 0, 0) + struct.pack(">H", len(t)) + t + struct.pack(">HI", 0, 0)
c = struct.pack(">III", 0x131, 0x40000001, 9) + struct.pack(">IHBH", 0x40000009, 0, 0, 0) + p
c = struct.pack(">HI", 0x8002, 6 + len(c)) + c
s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); s.sendall(c); s.recv(4096); s.close()
EOF
seen=$(handles_left "$A")
timeout 10 tpm2_flushcontext -T "swtpm:path=$A" -t > /dev/null 2>&1
gone=$(handles_left "$A")
case_ TP7 "$([ -z "$TP7" ] && [[ "$seen" == *"0x80"* ]] && [ -z "$gone" ] && echo ok)" "${TP7:-no persistent and no transient handle on either TPM after TP1, TP2, TP6, TP8, TP9 and TP10}; the check's own proof: a handle left on purpose seen ($([ -n "$seen" ] && echo yes || echo no)), then flushed ($([ -z "$gone" ] && echo yes || echo no))"
echo "== $pass of $total pass"
[ "$pass" = "$total" ]
