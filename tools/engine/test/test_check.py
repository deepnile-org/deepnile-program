#!/usr/bin/env python3
"""The install check (docs/program-spec.md 97, round P89): the release's network files in {bin} against their signed
`bin` targets, at every start, before the profile is read and before any child of the network. A release made here with
test keys in a temporary folder OUTSIDE the repository (UT-I6) by tools/release/dn_release.py (test_update.py's Repo: the
keys, the roots, snapshot, timestamp, every signature), served from this computer's loopback. Its `bin` targets carry
dn_release.py's own fields but are written here with python-tuf: the set's profile runs fake_node.py, which no profile
passing check_profile can (C4), so `targets --set` (BN-I3) refuses it; tools/release/test_kinds.py checks --set itself.
A copy of the engine beside a release.txt saying 0.5.0 and the files the release ships beside it (root.json, N's
timestamp.json, snapshot.json and targets.json, and the root chain: 97.2); {bin} a copy of the set (--bin, --profile:
test switches), its mt-node a launcher of this Python (Windows: the venv launcher beside a pyvenv.cfg) whose role is
fake_node.py. Runs with tools/release/.venv's Python (python-tuf):
    tools/release/.venv/Scripts/python.exe tools/engine/test/test_check.py [IC1 ...]
DN_ENGINE names the engine (default tools/engine/out/dn-engine-p89.exe).
IC1 a release with its bin targets, {bin} equal: ok, mt-node up, state.get's check ok, PROFILE signed, every file hashed
IC2 a byte of mt-node changed: online fetched again and replaced (repaired, its line), mt-node up, no hash or path in
    the check's lines; offline failed (files, mt-node.exe), no child, DEGRADED CHECK (files)
IC3 profile.json changed: online replaced, mt-node up; offline failed, no child, the profile not read
IC4 a stray ggml-extra.dll moved to aside (the same bytes), never deleted; notes.txt and the wanted library untouched
IC5 the first start with the shipped root and N's metadata: copied, ok, mt-node up, the configured mirror never asked;
    without the shipped targets.json: waiting (no_targets), no child; then a mirror: the refresh, the check, mt-node
IC6 the shipped targets name no bin file for this form: waiting, never ok
IC7 a lab build (no root): off, the profile unsigned as before, mt-node up
IC9 the record: a second start hashes nothing; a touched file hashed again and found equal; after a child's exit 7
    every file hashed again; the record's time 8 days back: every file hashed again
IC10 a newer release over kept data: kept targets naming the older release only, the shipped ones taken (IC-I7); kept
    targets naming this release and older shipped ones: kept
IC11 (its bin half) an update over kept data (0.4.0 run, then 0.5.0 installed) whose mt-node bytes are unchanged under the
    new release's path: found equal at the first start, hashed once, the mirror asked for nothing
IC12 the root chain (IC-I9): kept root v1 and 0.4.0's targets, shipped root v2 (its targets key rotated), 2.root.json and
    0.5.0's targets: walked offline, ok, the kept root v2; 2.root.json missing, or signed by keys v1 does not name:
    waiting, the kept root still v1
The card's set (program-spec 97.5, 97.5a; round P90): `cuda` targets of this form, each with its signed chunks (1 MiB
here; the kit signs 64 MiB), served by a mirror of this suite's own that answers byte ranges and can break a chunk, cut
the line or answer nothing (CudaMirror); the fake card's vendor by --fake-sensors `card_vendor`:
IC8 NVIDIA: waiting until the first run is finished, then fetched at once (auto), each file in place by the store, ok;
    not NVIDIA: none, nothing asked of cuda/, a stray ggml-cuda moved aside and a known cuda file kept aside for the card
IC11 (its cuda half) 0.4.0 with the set in {bin}, then 0.5.0 over it with the same set's bytes under the new release's
    path: ok at the first start, each file hashed once, the mirror asked for nothing
IC13 use_card off then on, twice: kept in aside\\cuda\\ and taken back, nothing of cuda/ asked; a timestamped
    aside folder 31 days old removed at the start, a newer one kept
IC14 updates "ask": asking with its MB and notices.get empty; another figure refused with the current one; the right one:
    fetching, ok, the files equal, the running member started again, notices.get the three texts
IC15 auto with a metered offer: asking; its yes: ok. auto without one: fetched with no yes
IC16 a mirror that breaks one chunk: refused, asked again, ok; the line gone mid-file: waiting, then (a refresh) resumed
    from the verified chunks, the mirror's log showing the Range; the disk short of F3's margin: failed (disk)
IC17 use_card off while fetching: stopped at a chunk's edge, none; on again: resumed from the verified chunks, ok
The set across an update's trial and its rollback (program-spec 97.5b, round P97): targets v7 name both releases' sets
and card sets (N+1 0.5.0 with the card's set, N 0.4.0 with another ggml-cuda and the same NVIDIA files), on their own
mirror; the update state written between starts as 42.4b's runner leaves it:
IC18 N with its set; N+1's first start (TRYING): N's ggml-cuda kept in aside\\cuda\\, N+1's fetched, ok; ROLLING_BACK:
     update.apply answers the rollback plan and the set's other six files go to aside\\cuda\\ (R2); the runner failing
     (N+1 again): ok, taken back, nothing asked, and apply again; the removal and N's install: ROLLED_BACK, N's whole set
     taken back, nothing of cuda/ asked. Another engine: ROLLING_BACK with a file missing: waiting, nothing asked (R4);
     CURRENT with N's ggml-cuda in aside\\cuda\\: removed by the bound (R1 over), the missing file fetched
IC19 R3: aside\\cuda\\ holds the wanted ggml-cuda and {bin} another release's: {bin}'s to the timestamped folder, the
     wanted one taken back, nothing asked
The Mac's two folders (program-spec 98, round P98): targets v8 name a set whose library has the Mac's name (a .dylib, code
by MB-I1) and whose node is given DN_SET_FILES {files}/beacon.json, on their own mirror:
IC20 (the Mac only; NOT RUN elsewhere, where the one folder is IC1-IC5's) a fake bundle, DeepNile.app/Contents/MacOS with
     the engine copied in and the set's code, Contents/Resources with release.txt, the shipped metadata and the set's
     data: offline the first trust taken from Resources and the check ok, the mirror never asked; online a changed
     exam-share.txt and a changed library repaired each at its place, nothing of the data written into MacOS; a stray
     libggml-extra.dylib in MacOS moved aside, and a data file left in MacOS untouched
IC21 {files}: the node's DN_SET_FILES is Resources/beacon.json in the bundle (the Mac), {bin}/beacon.json elsewhere"""
import glob
import hashlib
import http.server
import json
import os
import random
import re
import shutil
import socket
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import engtest   # noqa: E402
from engtest import ROOT, SYS, WIN, report, run, tempdir, wait_for   # noqa: E402
import test_update as TU   # noqa: E402  (the test repository: keys, the release commands, the loopback mirror)
sys.path.insert(0, os.path.join(ROOT, "tools", "release"))
import dn_release as DR   # noqa: E402  (its pub and its root_next: the same as its commands write)
from engtest import BIN_FORM as FORM, BIN_NODE as NODE, bin_launcher, bin_targets   # noqa: E402  (the set's helpers, shared with test_models)

ENGINE = os.environ.get("DN_ENGINE") or os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p89.exe")
REAL = os.path.join(ROOT, "tools", "release", "profile.json")
OTHER_FORM = "linux-aarch64" if FORM != "linux-aarch64" else "windows"
STRAY = "ggml-extra.dll" if WIN else "libggml-extra.so"
LIB = "ggml-base.dll" if WIN else "libggml-base.so"
V = "0.5.0"
HEX64 = re.compile(r"[0-9a-fA-F]{64}")
OK_RE = re.compile(r"CHECK ok \((\d+) files(?: and (\d+) of the card's set)?; (\d+) hashed, the others by their record\)")
# the card's set (97.5a): the kit's names (cuda-redistribution.md 2 and 4; tools/release/dn_release.py's --cuda)
CUDA_LIBS = (["ggml-cuda.dll", "cudart64_12.dll", "cublas64_12.dll", "cublasLt64_12.dll"] if WIN
             else ["libggml-cuda.so", "libcudart.so.12", "libcublas.so.12", "libcublasLt.so.12"])
CUDA_TEXTS = ["NVIDIA-LICENSE-cudart.txt", "NVIDIA-LICENSE-cublas.txt", "CCCL-LICENSE.txt"]
CUDA = CUDA_LIBS + CUDA_TEXTS
GGML_CUDA = CUDA_LIBS[0]
CHUNK = 1 << 20       # the test's chunk (the engine takes 64 KiB to 64 MiB from the signed targets)
NVIDIA, INTEL = 0x10de, 0x8086
os.environ["DN_FETCH_TEST_FAST"] = "1"   # fetch.h's retries' waits x 0.01 (its own test switch), in the engines started here

R = None        # the repository
MARKS = None    # the fake node's marks (one folder: the signed profile names it)
B0 = None       # N's set: the folder that will be {bin}
BOLD = None     # 0.4.0's set
SHIP = {}       # "N", "OLD", "OTHER", "N2" -> {file name: its signed copy}
ROOT2 = {}      # "good", "bad" -> a root v2 (its targets key rotated) signed by v1's root keys, or by keys v1 does not name
NFILES = 0
CS = None       # the card's set: the folder of its seven files
M2 = None       # the card's mirror (CudaMirror): N's set and the card's set, targets v6
CMB = 0         # the set's figure: its bytes in MB, rounded up
CSX = None      # P97: 0.4.0's card set in IC18 and IC19: the card's set with another ggml-cuda
M3 = None       # P97: the rollback's mirror (CudaMirror): both releases' sets and card sets, targets v7
S8 = None       # P98: IC20 and IC21's set (the Mac's library name on the Mac; DN_SET_FILES), targets v8
M4 = None       # P98: its mirror (CudaMirror)
MLIB = "libggml-base.dylib" if engtest.MAC else LIB   # P98: a library by the Mac's name, code by MB-I1


def make_set(d, release, lib=LIB, files_env=False):
    """a set as 97.1 names it: profile.json, mt-node, a library, the three data files. files_env (P98): the node is
    given DN_SET_FILES {files}/beacon.json"""
    os.makedirs(d)
    p = json.load(open(REAL, encoding="utf-8"))
    p["release"] = release
    for c in p["children"]:
        c["binary"][SYS] = NODE
        if c["role"] == "node":
            c["argv"] = [os.path.join(HERE, "fake_node.py"), "normal", MARKS, c["version"]]
        if c["role"] == "member":
            c["argv"] = [os.path.join(HERE, "fake_member.py"), "normal", MARKS, c["version"]] + c["argv"]
        if files_env and c["role"] == "node":
            c.setdefault("env", {})["DN_SET_FILES"] = {"value": "{files}/beacon.json", "note": "P98's test: program-spec 98.2 (no _TEST in its name: the profile refuses a test switch, 52)"}
    with open(os.path.join(d, "profile.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False)
    bin_launcher(d, NODE)
    for n, b in ((lib, b"a test library standing for ggml-base " * 64), ("exam-share.txt", b"exam share, a test line\n" * 8),
                 ("beacon.json", b'{"beacon": "a test"}\n'), ("decoy-seed.txt", b"a test decoy seed\n")):
        with open(os.path.join(d, n), "wb") as f:
            f.write(b)


def sign_set(v, set_dir, release, form, publish, key="targets"):
    """targets v naming the set's files, snapshot and timestamp v, signed by dn_release.py; kept in their own folder"""
    out = os.path.join(R.T, "v%d" % v)
    os.makedirs(out)
    t, s, ts = (os.path.join(out, x) for x in ("targets.json", "snapshot.json", "timestamp.json"))
    bin_targets(t, set_dir, release, form, version=v)   # engtest's: dn_release.py's fields (the fakes' profile never passes BN-I3)
    R.rel("sign", "--file", t, "--key", R.kp(key))
    R.rel("snapshot", "--targets", t, "--out", s, "--version", str(v)); R.rel("sign", "--file", s, "--key", R.kp("snapshot"))
    R.rel("timestamp", "--snapshot", s, "--out", ts, "--version", str(v), "--days", "7"); R.rel("sign", "--file", ts, "--key", R.kp("timestamp"))
    if publish:   # the mirror: the metadata and the set's files at bin/<form>/<version>/<name>
        tg = os.path.join(R.TG, "bin", form, release)
        os.makedirs(tg, exist_ok=True)
        for n in os.listdir(set_dir):
            shutil.copyfile(os.path.join(set_dir, n), os.path.join(tg, n))
        for n, p in (("targets.json", t), ("snapshot.json", s), ("timestamp.json", ts)):
            R.publish(n, p)
    return {"root.json": R.root, "timestamp.json": ts, "snapshot.json": s, "targets.json": t}


def make_cuda(d):
    """the card's set's seven files, test bytes (ggml-cuda 3.5 chunks, so a chunk can break and a line be cut mid-file)"""
    os.makedirs(d)
    rnd = random.Random(90)
    sizes = {GGML_CUDA: 3 * CHUNK + CHUNK // 2, CUDA_LIBS[1]: 300000, CUDA_LIBS[2]: 200000, CUDA_LIBS[3]: 250000}
    for n in CUDA:
        b = rnd.randbytes(sizes[n]) if n in sizes else (("%s, a test text standing for the licence\n" % n) * 40).encode()
        with open(os.path.join(d, n), "wb") as f:
            f.write(b)


def cuda_targets(path, cdir, release):
    """every file of cdir a target cuda/<form>/<release>/<name> of kind cuda with its chunks (97.5a), added to the
    unsigned targets.json at path (written here with python-tuf, as engtest's bin_targets; the kit's --cuda is KD13's)"""
    from datetime import datetime, timezone
    from tuf.api.metadata import Metadata, TargetFile
    md = Metadata.from_file(path)
    since = datetime.now(timezone.utc).isoformat()
    for n in sorted(os.listdir(cdir)):
        t = "cuda/%s/%s/%s" % (FORM, release, n)
        b = open(os.path.join(cdir, n), "rb").read()
        tf = TargetFile.from_file(t, os.path.join(cdir, n), ["sha256"])
        tf.unrecognized_fields["custom"] = {"deepnile": 1, "version": release, "pv": 1, "minver": "", "stage": "1.0", "kind": "cuda", "stage_since": since,
                                            "chunk": CHUNK, "chunks": [hashlib.sha256(b[i:i + CHUNK]).hexdigest() for i in range(0, len(b), CHUNK)]}
        md.signed.targets[t] = tf
    md.to_file(path)


def sign_cuda(v, set_dir, release, cdir, mirror=None):
    """targets v naming the set's files and the card's set, snapshot and timestamp v, signed; published to the card's
    mirror's folder when given (the metadata, bin/<form>/<release>/ and cuda/<form>/<release>/)"""
    out = os.path.join(R.T, "v%d" % v)
    os.makedirs(out)
    t, s, ts = (os.path.join(out, x) for x in ("targets.json", "snapshot.json", "timestamp.json"))
    bin_targets(t, set_dir, release, FORM, version=v)
    cuda_targets(t, cdir, release)
    R.rel("sign", "--file", t, "--key", R.kp("targets"))
    R.rel("snapshot", "--targets", t, "--out", s, "--version", str(v)); R.rel("sign", "--file", s, "--key", R.kp("snapshot"))
    R.rel("timestamp", "--snapshot", s, "--out", ts, "--version", str(v), "--days", "7"); R.rel("sign", "--file", ts, "--key", R.kp("timestamp"))
    if mirror:
        for kind, src in (("bin", set_dir), ("cuda", cdir)):
            tg = os.path.join(mirror, "targets", kind, FORM, release)
            os.makedirs(tg, exist_ok=True)
            for n in os.listdir(src):
                shutil.copyfile(os.path.join(src, n), os.path.join(tg, n))
        for n, p in (("1.root.json", R.root), ("targets.json", t), ("snapshot.json", s), ("timestamp.json", ts)):
            shutil.copyfile(p, os.path.join(mirror, n))
    return {"root.json": R.root, "timestamp.json": ts, "snapshot.json": s, "targets.json": t}


def sign_two(v, mirror):
    """targets v naming N's set and card set (B0, CS) and 0.4.0's (BOLD, CSX), snapshot and timestamp v, signed, and
    published to the mirror's folder (97.5b's IC18 and IC19)"""
    out = os.path.join(R.T, "v%d" % v)
    os.makedirs(out)
    t, s, ts = (os.path.join(out, x) for x in ("targets.json", "snapshot.json", "timestamp.json"))
    bin_targets(t, B0, V, FORM, version=v); bin_targets(t, BOLD, "0.4.0", FORM)
    cuda_targets(t, CS, V); cuda_targets(t, CSX, "0.4.0")
    R.rel("sign", "--file", t, "--key", R.kp("targets"))
    R.rel("snapshot", "--targets", t, "--out", s, "--version", str(v)); R.rel("sign", "--file", s, "--key", R.kp("snapshot"))
    R.rel("timestamp", "--snapshot", s, "--out", ts, "--version", str(v), "--days", "7"); R.rel("sign", "--file", ts, "--key", R.kp("timestamp"))
    for kind, src, rel in (("bin", B0, V), ("bin", BOLD, "0.4.0"), ("cuda", CS, V), ("cuda", CSX, "0.4.0")):
        tg = os.path.join(mirror, "targets", kind, FORM, rel)
        os.makedirs(tg, exist_ok=True)
        for n in os.listdir(src):
            shutil.copyfile(os.path.join(src, n), os.path.join(tg, n))
    for n, p in (("1.root.json", R.root), ("targets.json", t), ("snapshot.json", s), ("timestamp.json", ts)):
        shutil.copyfile(p, os.path.join(mirror, n))
    return {"root.json": R.root, "timestamp.json": ts, "snapshot.json": s, "targets.json": t}


def sign_mirror(v, set_dir, release, mirror):
    """targets v naming the set's files alone, snapshot and timestamp v, signed, and published to the mirror's folder"""
    out = os.path.join(R.T, "v%d" % v)
    os.makedirs(out)
    t, s, ts = (os.path.join(out, x) for x in ("targets.json", "snapshot.json", "timestamp.json"))
    bin_targets(t, set_dir, release, FORM, version=v)
    R.rel("sign", "--file", t, "--key", R.kp("targets"))
    R.rel("snapshot", "--targets", t, "--out", s, "--version", str(v)); R.rel("sign", "--file", s, "--key", R.kp("snapshot"))
    R.rel("timestamp", "--snapshot", s, "--out", ts, "--version", str(v), "--days", "7"); R.rel("sign", "--file", ts, "--key", R.kp("timestamp"))
    tg = os.path.join(mirror, "targets", "bin", FORM, release)
    os.makedirs(tg, exist_ok=True)
    for n in os.listdir(set_dir):
        shutil.copyfile(os.path.join(set_dir, n), os.path.join(tg, n))
    for n, p in (("1.root.json", R.root), ("targets.json", t), ("snapshot.json", s), ("timestamp.json", ts)):
        shutil.copyfile(p, os.path.join(mirror, n))
    return {"root.json": R.root, "timestamp.json": ts, "snapshot.json": s, "targets.json": t}


class CudaMirror:
    """the card's mirror on the loopback: the metadata at metadata/ and the targets at targets/, byte ranges answered
    (206), every request logged (path, Range). Knobs: broken {name: {chunk index}} sends that chunk with a byte changed,
    once each; down answers 503 to everything; down_after (name, n) goes down after n ranges of that file; delay s before
    each range of a cuda file"""

    def __init__(self, folder):
        self.M = folder; self.log = []; self.broken = {}; self.down = False; self.down_after = None; self.delay = 0.0
        self.lock = threading.Lock()
        g = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(s, *a):
                pass

            def do_GET(s):
                path = s.path.split("?")[0]
                rng = s.headers.get("Range")
                with g.lock:
                    g.log.append((path, rng))
                    name = path.rsplit("/", 1)[-1]
                    if g.down_after and name == g.down_after[0] and rng:
                        g.down_after = (name, g.down_after[1] - 1)
                        if g.down_after[1] < 0:
                            g.down, g.down_after = True, None
                    down = g.down
                    brk = g.broken.get(name, set())
                if down:
                    return s.answer(503, b"down")
                rel = path[len("/metadata"):] if path.startswith("/metadata/") else path
                f = os.path.normpath(os.path.join(g.M, rel.lstrip("/")))
                if not f.startswith(os.path.normpath(g.M)) or not os.path.isfile(f):
                    return s.answer(404, b"no such file")
                b = open(f, "rb").read()
                if not rng:
                    return s.answer(200, b)
                a, z = rng.split("=", 1)[1].split("-")
                a, z = int(a), min(int(z), len(b) - 1)
                if "/cuda/" in path and g.delay:
                    time.sleep(g.delay)
                body = bytearray(b[a:z + 1])
                k = a // CHUNK
                if k in brk and body:
                    body[len(body) // 2] ^= 0x5A
                    with g.lock:
                        g.broken[name].discard(k)
                s.answer(206, bytes(body), {"Content-Range": "bytes %d-%d/%d" % (a, z, len(b))})

            def answer(s, code, body, extra=None):
                s.send_response(code)
                s.send_header("Content-Length", str(len(body)))
                s.send_header("ETag", '"dn-test"')
                for k, v in (extra or {}).items():
                    s.send_header(k, v)
                s.end_headers()
                try:
                    s.wfile.write(body)
                except OSError:
                    pass
        class Srv(http.server.ThreadingHTTPServer):
            def handle_error(s, request, client_address):   # the engine closing a connection mid-body is no error here
                pass
        self.srv = Srv(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d/" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def reset(self):
        with self.lock:
            self.log = []; self.broken = {}; self.down = False; self.down_after = None; self.delay = 0.0

    def cuda_asked(self):
        with self.lock:
            return [x for x in self.log if "/cuda/" in x[0]]


def setup():
    global R, MARKS, B0, BOLD, NFILES
    R = TU.Repo()
    MARKS = tempdir("dn-ckmarks-")
    B0 = os.path.join(R.T, "set-N"); make_set(B0, V)
    BOLD = os.path.join(R.T, "set-OLD"); make_set(BOLD, "0.4.0")
    SHIP["OLD"] = sign_set(1, BOLD, "0.4.0", FORM, False)
    SHIP["N"] = sign_set(2, B0, V, FORM, True)          # the mirror's newest
    SHIP["OTHER"] = sign_set(3, B0, V, OTHER_FORM, False)
    # IC12: root v2 with the targets key rotated ("other"), and N's set signed by it (targets v4)
    def rotate(r):
        for kid in list(r.roles["targets"].keyids):
            r.revoke_key(kid, "targets")
        r.add_key(DR.pub(R.pp("other")), "targets")
    for which, keys in (("good", ("root1", "root2")), ("bad", ("root4", "other"))):
        f = os.path.join(R.T, "root-v2-%s.json" % which)
        DR.root_next(R.root, f, rotate)
        for i, k in enumerate(keys):
            R.rel("sign", "--file", f, "--key", R.kp(k), *(["--append"] if i else []))
        ROOT2[which] = f
    SHIP["N2"] = dict(sign_set(4, B0, V, FORM, False, key="other"), **{"root.json": ROOT2["good"]})
    NFILES = len(os.listdir(B0))
    # the card's set (97.5a): 0.4.0's targets with it (v5), and N's with it (v6), the card's mirror's newest
    global CS, M2, CMB
    CS = os.path.join(R.T, "cuda-set"); make_cuda(CS)
    CMB = (sum(os.path.getsize(os.path.join(CS, n)) for n in CUDA) + (1 << 20) - 1) >> 20
    m2 = os.path.join(R.T, "mirror2"); os.makedirs(m2)
    SHIP["OLDC"] = sign_cuda(5, BOLD, "0.4.0", CS)
    SHIP["NC"] = sign_cuda(6, B0, V, CS, m2)
    M2 = CudaMirror(m2)
    # 97.5b (P97): 0.4.0's card set (another ggml-cuda, the same NVIDIA files and texts), both releases in targets v7
    global CSX, M3
    CSX = os.path.join(R.T, "cuda-set-old"); shutil.copytree(CS, CSX)
    with open(os.path.join(CSX, GGML_CUDA), "wb") as f:
        f.write(random.Random(97).randbytes(os.path.getsize(os.path.join(CS, GGML_CUDA))))
    m3 = os.path.join(R.T, "mirror3"); os.makedirs(m3)
    SHIP["RB"] = sign_two(7, m3)
    M3 = CudaMirror(m3)
    # 98 (P98): the set of IC20 and IC21, targets v8 on its own mirror
    global S8, M4
    S8 = os.path.join(R.T, "set-P98"); make_set(S8, V, lib=MLIB, files_env=True)
    m4 = os.path.join(R.T, "mirror4"); os.makedirs(m4)
    SHIP["P98"] = sign_mirror(8, S8, V, m4)
    M4 = CudaMirror(m4)


def clear_marks():
    for f in glob.glob(os.path.join(MARKS, "*")):
        if os.path.isfile(f):
            os.remove(f)   # (this suite's own temporary folder, outside the repository)


class Gate:
    """a loopback port that counts the connections it is asked and closes each at once: a mirror never to be asked"""

    def __init__(self):
        self.s = socket.socket(); self.s.bind(("127.0.0.1", 0)); self.s.listen(8); self.n = 0
        self.url = "http://127.0.0.1:%d/" % self.s.getsockname()[1]
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            self.n += 1
            c.close()

    def close(self):
        self.s.close()


def engine_dir(ship, release=V):
    """a copy of the engine beside release.txt and the shipped files (name -> its source); the engine's path"""
    d = tempdir("dn-ckeng-")
    exe = os.path.join(d, "dn-engine.exe" if WIN else "dn-engine"); shutil.copy(ENGINE, exe)
    with open(os.path.join(d, "release.txt"), "w") as f:
        f.write(release)
    for n, src in ship.items():
        shutil.copyfile(src, os.path.join(d, n))
    return exe


def engine(ship, extra=(), children=None, pre=None, start=True, release=V, bset=None):
    """an engine copy (engine_dir); {bin} a copy of N's set (or bset)"""
    clear_marks()
    exe = engine_dir(ship, release)
    b = os.path.join(tempdir("dn-ckbin-"), "bin"); shutil.copytree(bset or B0, b)
    e = engtest.Engine(scale=0.05, children=children, extra=["--profile", os.path.join(b, "profile.json"), "--bin", b] + list(extra))
    e.exe, e.bin, e.mark = exe, b, 0
    if pre:
        pre(e)
    if start:
        go(e)
    return e


def go(e):
    keep = engtest.EXE; engtest.EXE = e.exe
    try:
        e.mark = len(e.log()); e.start()
    finally:
        engtest.EXE = keep


def new_log(e):
    return e.log()[e.mark:]


def state(c):
    return c.call("state.get")["r"]


def check_of(c, timeout=20):
    """state.get's check without its `card` (97.5a; card_of reads it); {}: none published in time"""
    ck = wait_for(lambda: state(c).get("check"), timeout) or {}
    return {k: v for k, v in ck.items() if k != "card"}


def card_of(c):
    return (state(c).get("check") or {}).get("card") or {}


def card_in(c, st, timeout=30):
    """the card's state once it is st (and its object), else the last seen"""
    return wait_for(lambda: (lambda k: k if k.get("state") == st else None)(card_of(c)), timeout) or card_of(c)


def sensors(vendor, room=False):
    f = os.path.join(tempdir("dn-ckfs-"), "sensors.json")
    d = {"card_vendor": vendor}
    if room:   # the planner's room, so the test run's member starts (test_profile's)
        d.update({"on_battery": False, "battery_pct": 90, "idle_s": 3600, "full_screen": False, "local_time": "12:00",
                  "card_free_mb": -1, "ram_free_mb": 100000, "disk_free_mb": 100000, "pages_out_s": 0})
    with open(f, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    return f


def cuda_engine(ship, url, vendor=NVIDIA, pre=None, start=True, release=V, bset=None, member=False):
    """an engine whose fake card's vendor is `vendor`, its mirror `url`; member: one test run, so a member runs"""
    extra = ["--update-mirror", url, "--update-no-log", "--fake-sensors", sensors(vendor, member)]
    if member:
        d = tempdir("dn-ckrun-")
        part = os.path.join(d, "run-0-2.gguf")
        with open(part, "wb") as fh:
            fh.write(b"GGUF" + bytes(4092))
        runs = os.path.join(d, "runs.json")
        with open(runs, "w", encoding="utf-8") as fh:
            json.dump([{"model": "ab12cd34" * 8, "name": "A test model", "run": [0, 2], "first": 0, "end": 12, "mb": 100, "common_mb": 10, "file": part}], fh)
        extra += ["--test-runs", runs]
    return engine(ship, extra, pre=pre, start=start, release=release, bset=bset)


def first_run(c, prefs=None, offer=None):
    """the first run finished (legal, then the owner's choices, then measure and finish): before it nothing is fetched"""
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {x["id"]: x["version"] for x in docs}})
    if prefs:
        c.call("prefs.set", prefs)
    if offer:
        c.call("offer.set", offer)
    c.call("first.measure", timeout=30); c.call("first.finish")


def put_cuda(x, names=None, src=None):
    for n in names or CUDA:
        shutil.copyfile(os.path.join(src or CS, n), os.path.join(x.bin, n))


def cuda_equal(e, src=None):
    return all(os.path.exists(os.path.join(e.bin, n)) and same(os.path.join(e.bin, n), os.path.join(src or CS, n)) for n in CUDA)


def card_aside(e):
    d = os.path.join(e.data, "releases", "aside", "cuda")
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def node_state(c):
    for ch in state(c)["children"]:
        if ch["name"] == "mt-node":
            return ch["state"]
    return None


def node_up(c, timeout=20):
    return bool(wait_for(lambda: node_state(c) == "up", timeout))


def no_node(c, settle=3.0):
    time.sleep(settle)
    return node_state(c) is None and not glob.glob(os.path.join(MARKS, "node-[0-9]*.json"))


def hashed(log):
    m = OK_RE.findall(log)
    return (int(m[-1][0]), int(m[-1][2])) if m else None


def hashed_c(log):
    """(the bin files, the card's set's files, hashed) of the last ok line"""
    m = OK_RE.findall(log)
    return (int(m[-1][0]), int(m[-1][1] or 0), int(m[-1][2])) if m else None


def check_lines(log):
    return [ln for ln in log.splitlines() if " CHECK " in ln]


def clean_lines(log):
    """IC-I5: names only: no hash, no path"""
    return all(not HEX64.search(ln) and "\\" not in ln and "/" not in ln.split(" CHECK ", 1)[1] for ln in check_lines(log))


def same(a, b):
    return open(a, "rb").read() == open(b, "rb").read()


def flip(p, at=200):
    """one byte changed: byte `at`, or the middle one of a shorter file (Linux's and the Mac's mt-node here is a script
    of some 40 bytes, P95)"""
    b = bytearray(open(p, "rb").read()); b[min(at, len(b) // 2)] ^= 0x5A
    with open(p, "wb") as f:
        f.write(bytes(b))


def stop(e, c=None):
    if c:
        try:
            c.close()
        except Exception:
            pass
    e.close()


# ---------------------------------------------------------------- the cases
def ic1():
    e = engine(SHIP["N"]); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        ok = (ck == {"state": "ok", "why": None, "files": []} and up and hashed(log) == (NFILES, NFILES)
              and "PROFILE signed: release " + V in log and "PROFILE unsigned" not in log and clean_lines(log))
        report("IC1", ok, f"check {ck}; mt-node up: {up}; (files, hashed) {hashed(log)} of {NFILES}; PROFILE signed: {'PROFILE signed: release ' + V in log}")
    finally:
        stop(e, c)


def ic2():
    out = []
    e = engine(SHIP["N"], ["--update-mirror", R.url], pre=lambda x: flip(os.path.join(x.bin, NODE))); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        a = (ck.get("state") == "repaired" and up and "CHECK " + NODE + ": installed again" in log and same(os.path.join(e.bin, NODE), os.path.join(B0, NODE))
             and clean_lines(log))
        out.append(f"online: check {ck}, mt-node up {up}, its line {'CHECK ' + NODE + ': installed again' in log}, its bytes the signed ones "
                   f"{same(os.path.join(e.bin, NODE), os.path.join(B0, NODE))}, the lines clean {clean_lines(log)}")
    finally:
        stop(e, c)
    e = engine(SHIP["N"], pre=lambda x: flip(os.path.join(x.bin, NODE))); c = None
    try:
        c = e.chan(); ck = check_of(c); none = no_node(c); st = state(c)["engine"]; log = new_log(e)
        b = (ck == {"state": "failed", "why": "files", "files": [NODE]} and none and st.get("state") == "DEGRADED" and st.get("what") == "CHECK (files)"
             and "CHECK failed: " + NODE + " (files)" in log and clean_lines(log))
        out.append(f"offline: check {ck}, no child {none}, engine {st.get('state')} ({st.get('what')})")
    finally:
        stop(e, c)
    report("IC2", a and b, "; ".join(out))


def ic3():
    out = []

    def touch_profile(x):
        with open(os.path.join(x.bin, "profile.json"), "ab") as f:
            f.write(b" ")   # still JSON, other bytes
    e = engine(SHIP["N"], ["--update-mirror", R.url], pre=touch_profile); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        a = ck.get("state") == "repaired" and up and same(os.path.join(e.bin, "profile.json"), os.path.join(B0, "profile.json")) and "PROFILE signed: release " + V in log
        out.append(f"online: check {ck}, replaced {same(os.path.join(e.bin, 'profile.json'), os.path.join(B0, 'profile.json'))}, mt-node up {up}")
    finally:
        stop(e, c)
    e = engine(SHIP["N"], pre=touch_profile); c = None
    try:
        c = e.chan(); ck = check_of(c); none = no_node(c); log = new_log(e)
        b = ck == {"state": "failed", "why": "files", "files": ["profile.json"]} and none and "PROFILE" not in log
        out.append(f"offline: check {ck}, no child {none}, the profile not read {'PROFILE' not in log}")
    finally:
        stop(e, c)
    report("IC3", a and b, "; ".join(out))


def ic4():
    def strays(x):
        with open(os.path.join(x.bin, STRAY), "wb") as f:
            f.write(b"a stray library " * 50)
        with open(os.path.join(x.bin, "notes.txt"), "wb") as f:
            f.write(b"the owner's notes")
    e = engine(SHIP["N"], pre=strays); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        moved = glob.glob(os.path.join(e.data, "releases", V, "aside", "*", STRAY))
        kept = moved and open(moved[0], "rb").read() == b"a stray library " * 50
        ok = (ck.get("state") == "repaired" and not os.path.exists(os.path.join(e.bin, STRAY)) and bool(kept) and os.path.exists(os.path.join(e.bin, "notes.txt"))
              and same(os.path.join(e.bin, LIB), os.path.join(B0, LIB)) and "CHECK " + STRAY + ": moved aside" in log and up and clean_lines(log))
        report("IC4", ok, f"check {ck}; moved aside with its bytes: {bool(kept)} ({len(moved)}); notes.txt there: {os.path.exists(os.path.join(e.bin, 'notes.txt'))}; "
                          f"its line: {'CHECK ' + STRAY + ': moved aside' in log}; mt-node up {up}")
    finally:
        stop(e, c)


def ic5():
    out = []
    g = Gate()
    e = engine(SHIP["N"], ["--update-mirror", g.url]); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        meta = os.path.join(e.data, "updates", "metadata")
        copied = all(same(os.path.join(meta, n), p) for n, p in SHIP["N"].items())
        a = ck.get("state") == "ok" and up and copied and g.n == 0
        out.append(f"shipped: copied {copied}, check {ck.get('state')}, mt-node up {up}, the mirror asked {g.n} times")
    finally:
        stop(e, c); g.close()
    ship = {n: p for n, p in SHIP["N"].items() if n != "targets.json"}
    e = engine(ship); c = None
    try:
        c = e.chan(); ck = check_of(c); none = no_node(c); log = new_log(e); st = state(c)["engine"]
        b1 = (ck == {"state": "waiting", "why": "no_targets", "files": []} and none and "CHECK waiting: no signed targets name this release" in log
              and st.get("what") == "CHECK (no_targets)")
        out.append(f"no shipped targets: check {ck}, no child {none}, engine {st.get('state')} ({st.get('what')})")
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {x["id"]: x["version"] for x in docs}})
        c.call("first.measure"); c.call("first.finish")
        c.close(); c = None
        e.quit()
        e.extra += ["--update-mirror", R.url, "--update-no-log"]
        go(e)
        c = e.chan()
        ck0 = check_of(c)
        c.call("update.check", timeout=30)
        ck = wait_for(lambda: (lambda k: k if k and k.get("state") == "ok" else None)(state(c).get("check")), 20) or state(c).get("check")
        up = node_up(c); st = state(c)["engine"]
        b2 = ck0.get("state") == "waiting" and ck.get("state") == "ok" and up and st.get("state") == "READY"
        out.append(f"then a mirror: at the start {ck0.get('state')}, after the refresh {ck.get('state')}, mt-node up {up}, engine {st.get('state')}")
    finally:
        stop(e, c)
    report("IC5", a and b1 and b2, "; ".join(out))


def ic6():
    e = engine(SHIP["OTHER"]); c = None
    try:
        c = e.chan(); ck = check_of(c); none = no_node(c); log = new_log(e)
        ok = ck == {"state": "waiting", "why": "no_targets", "files": []} and none and "CHECK ok" not in log
        report("IC6", ok, f"targets naming only bin/{OTHER_FORM}/: check {ck}; no child {none}")
    finally:
        stop(e, c)


def ic7():
    ship = {n: p for n, p in SHIP["N"].items() if n != "root.json"}
    e = engine(ship); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        ok = (ck == {"state": "off", "why": None, "files": []} and up and "CHECK off: no trusted root (a lab build)" in log
              and "PROFILE unsigned: a lab build" in log and "PROFILE signed" not in log)
        report("IC7", ok, f"check {ck}; mt-node up {up}; the profile unsigned: {'PROFILE unsigned: a lab build' in log}")
    finally:
        stop(e, c)


def ic9():
    out = []
    e = engine(SHIP["N"], start=False); c = None
    try:
        def once(label):
            go(e)
            cc = e.chan(); ck = check_of(cc); h = hashed(new_log(e)); cc.close(); e.quit()
            out.append(f"{label} {ck.get('state') if ck else None} {h}")
            return ck, h
        _, h1 = once("first:")
        _, h2 = once("second:")
        t = os.path.join(e.bin, "decoy-seed.txt"); st = os.stat(t); os.utime(t, (st.st_atime, st.st_mtime + 10))
        ck3, h3 = once("touched:")
        e.children = [e.child("x", "exit", 7)]
        go(e)
        cc = e.chan(); check_of(cc)
        seven = wait_for(lambda: "REFUSED x: exit 7" in new_log(e), 15)
        cc.close(); e.quit(); e.children = None
        out.append(f"exit 7 seen {bool(seven)}")
        _, h5 = once("after exit 7:")
        rec = os.path.join(e.data, "releases", V, "checked.json")
        r = json.load(open(rec, encoding="utf-8"))
        for v in r["files"].values():
            v["hashed"] -= 8 * 86400
        with open(rec, "w", encoding="utf-8") as f:
            json.dump(r, f)
        _, h6 = once("8 days back:")
        ok = (h1 == (NFILES, NFILES) and h2 == (NFILES, 0) and h3 == (NFILES, 1) and ck3.get("state") == "ok" and bool(seven)
              and h5 == (NFILES, NFILES) and h6 == (NFILES, NFILES))
        report("IC9", ok, "; ".join(out) + f" (files {NFILES})")
    finally:
        stop(e, c)


def ic10():
    out = []

    def kept(which):
        def put(x):
            meta = os.path.join(x.data, "updates", "metadata"); os.makedirs(meta)
            for n, p in SHIP[which].items():
                shutil.copyfile(p, os.path.join(meta, n))
        return put
    e = engine(SHIP["N"], pre=kept("OLD")); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        took = same(os.path.join(e.data, "updates", "metadata", "targets.json"), SHIP["N"]["targets.json"])
        a = took and ck.get("state") == "ok" and up and "the shipped targets.json taken: the kept one names no file of release " + V in log
        out.append(f"kept 0.4.0's, shipped 0.5.0's: the shipped taken {took}, check {ck.get('state')}, mt-node up {up}")
    finally:
        stop(e, c)
    e = engine(SHIP["OLD"], pre=kept("N")); c = None
    try:
        c = e.chan(); ck = check_of(c); log = new_log(e)
        stayed = same(os.path.join(e.data, "updates", "metadata", "targets.json"), SHIP["N"]["targets.json"])
        b = stayed and ck.get("state") == "ok" and "the shipped targets.json taken" not in log
        out.append(f"kept 0.5.0's, shipped 0.4.0's: the kept stayed {stayed}, check {ck.get('state')}")
    finally:
        stop(e, c)
    report("IC10", a and b, "; ".join(out))


def ic11():
    """an update: 0.4.0 installed and run (its record, its metadata), then 0.5.0 installed over it with mt-node's bytes
    unchanged (the same file left in {bin}) and the rest the new set's: the first start of 0.5.0 finds every file equal by
    hashing it once, takes the shipped targets (IC-I7) and asks the mirror for nothing (97.3 step 2)"""
    out = []
    g = Gate()
    e = engine(SHIP["OLD"], ["--update-mirror", g.url], release="0.4.0", bset=BOLD); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c)
        a = ck.get("state") == "ok" and up and os.path.exists(os.path.join(e.data, "releases", "0.4.0", "checked.json"))
        out.append(f"0.4.0: check {ck.get('state')}, mt-node up {up}")
        c.close(); c = None; e.quit()
        node_id = os.stat(os.path.join(e.bin, NODE))
        for n in os.listdir(B0):   # the MSI's upgrade: the new set's files, mt-node.exe's own file left as it was (the same bytes)
            if n != NODE:
                shutil.copyfile(os.path.join(B0, n), os.path.join(e.bin, n))
        e.exe = engine_dir(SHIP["N"], V)
        clear_marks()
        go(e)
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        st = os.stat(os.path.join(e.bin, NODE))
        kept = (st.st_size, st.st_mtime_ns, st.st_ino) == (node_id.st_size, node_id.st_mtime_ns, node_id.st_ino) and same(os.path.join(e.bin, NODE), os.path.join(B0, NODE))
        b = (ck.get("state") == "ok" and up and hashed(log) == (NFILES, NFILES) and g.n == 0 and kept
             and "the shipped targets.json taken: the kept one names no file of release " + V in log and "installed again" not in log)
        out.append(f"0.5.0 over it: check {ck.get('state')}, (files, hashed) {hashed(log)}, mt-node's file left {kept}, the mirror asked {g.n} times, mt-node up {up}")
    finally:
        stop(e, c); g.close()
    # its cuda half (P90): the card's set in {bin} under 0.4.0's targets, then 0.5.0's with the same set's bytes
    g = Gate()
    e = cuda_engine(SHIP["OLDC"], g.url, release="0.4.0", bset=BOLD, pre=put_cuda); c = None
    try:
        c = e.chan(); ck = check_of(c); k = card_in(c, "ok", 15)
        a2 = ck.get("state") == "ok" and k.get("state") == "ok"
        out.append(f"cuda, 0.4.0 with the set: check {ck.get('state')}, card {k.get('state')}")
        c.close(); c = None; e.quit()
        for n in os.listdir(B0):
            if n != NODE:
                shutil.copyfile(os.path.join(B0, n), os.path.join(e.bin, n))
        e.exe = engine_dir(SHIP["NC"], V)
        clear_marks()
        go(e)
        c = e.chan(); ck = check_of(c); k = card_in(c, "ok", 15); log = new_log(e)
        b2 = (ck.get("state") == "ok" and k.get("state") == "ok" and hashed_c(log) == (NFILES, len(CUDA), NFILES + len(CUDA)) and g.n == 0
              and cuda_equal(e) and "installed" not in log and "taken back" not in log)
        out.append(f"cuda, 0.5.0 over it: check {ck.get('state')}, card {k.get('state')}, (files, the set's, hashed) {hashed_c(log)}, the mirror asked {g.n} times")
    finally:
        stop(e, c); g.close()
    report("IC11", a and b and a2 and b2, "; ".join(out))


def ic12():
    out = []

    def kept_old(x):
        meta = os.path.join(x.data, "updates", "metadata"); os.makedirs(meta)
        for n, p in SHIP["OLD"].items():
            shutil.copyfile(p, os.path.join(meta, n))

    def root_v(x):
        return json.load(open(os.path.join(x.data, "updates", "metadata", "root.json"), encoding="utf-8"))["signed"]["version"]
    res = []
    for label, chain in (("walked", ROOT2["good"]), ("2.root.json missing", None), ("2.root.json by keys v1 does not name", ROOT2["bad"])):
        ship = dict(SHIP["N2"])
        if chain:
            ship["2.root.json"] = chain
        e = engine(ship, pre=kept_old); c = None
        try:
            c = e.chan(); ck = check_of(c); log = new_log(e)
            up = node_up(c) if chain == ROOT2["good"] else not no_node(c)
            res.append((label, ck.get("state"), ck.get("why"), root_v(e), up, log))
            out.append(f"{label}: check {ck.get('state')} ({ck.get('why')}), the kept root v{root_v(e)}, mt-node up {up}")
        finally:
            stop(e, c)
    (_, s1, _, v1, u1, l1), (_, s2, w2, v2, u2, l2), (_, s3, w3, v3, u3, l3) = res
    ok = (s1 == "ok" and v1 == 2 and u1 and "CHECK root: version 2 from the shipped chain" in l1 and "the shipped targets.json taken" in l1
          and s2 == "waiting" and w2 == "no_targets" and v2 == 1 and not u2 and "CHECK root: the shipped chain stops at version 1" in l2
          and s3 == "waiting" and w3 == "no_targets" and v3 == 1 and not u3 and "CHECK root: the shipped chain stops at version 1" in l3
          and all(clean_lines(x) for x in (l1, l2, l3)))
    report("IC12", ok, "; ".join(out))


# ---------------------------------------------------------------- the card's set (97.5, 97.5a; P90)
def ic8():
    out = []
    M2.reset()
    e = cuda_engine(SHIP["NC"], M2.url); c = None
    try:
        c = e.chan(); ck = check_of(c); k0 = card_in(c, "waiting", 15); time.sleep(1); before = len(M2.cuda_asked())
        first_run(c)
        k1 = card_in(c, "ok", 60); log = new_log(e); asked = M2.cuda_asked()
        placed = [n for n in CUDA if f"CHECK {n}: installed from the store" in log]
        a = (ck.get("state") == "ok" and k0.get("state") == "waiting" and k0.get("mb") == CMB and before == 0 and k1.get("state") == "ok"
             and cuda_equal(e) and len(placed) == len(CUDA) and f"CARD set: fetching {CMB} MB" in log and "CARD set in place: " in log
             and bool(asked) and all(r and r.startswith("bytes=") for _, r in asked) and clean_lines(log))
        out.append(f"NVIDIA: check {ck.get('state')}, before the first run {k0.get('state')} ({k0.get('mb')} MB, {before} asked), then {k1.get('state')}; "
                   f"in place {len(placed)} of {len(CUDA)}, equal {cuda_equal(e)}; {len(asked)} ranges asked")
    finally:
        stop(e, c)
    M2.reset()

    def strays(x):
        with open(os.path.join(x.bin, GGML_CUDA), "wb") as f:
            f.write(b"another ggml-cuda, not the release's " * 100)
        put_cuda(x, [CUDA_LIBS[1]])   # a known file: the set's own bytes
    e = cuda_engine(SHIP["NC"], M2.url, vendor=INTEL, pre=strays); c = None
    try:
        c = e.chan(); ck = check_of(c); k = card_in(c, "none", 15); first_run(c); time.sleep(3); log = new_log(e)
        moved = glob.glob(os.path.join(e.data, "releases", V, "aside", "*", GGML_CUDA))
        b = (ck.get("state") == "repaired" and k.get("state") == "none" and card_of(c).get("state") == "none" and not M2.cuda_asked()
             and bool(moved) and card_aside(e) == [CUDA_LIBS[1]] and not os.path.exists(os.path.join(e.bin, GGML_CUDA))
             and not os.path.exists(os.path.join(e.bin, CUDA_LIBS[1])) and f"CHECK {GGML_CUDA}: moved aside" in log
             and f"CHECK {CUDA_LIBS[1]}: kept aside for the card" in log)
        out.append(f"not NVIDIA: check {ck.get('state')}, card {k.get('state')}, cuda asked {len(M2.cuda_asked())}, the stray moved aside {bool(moved)}, "
                   f"aside\\cuda\\ {card_aside(e)}")
    finally:
        stop(e, c)
    report("IC8", a and b, "; ".join(out))


def ic13():
    M2.reset()
    ago = lambda d: time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() - d * 86400))
    dirs = {}

    def pre(x):
        put_cuda(x)
        for k, d in (("old", 31), ("new", 2)):
            p = os.path.join(x.data, "releases", V, "aside", ago(d)); os.makedirs(p); dirs[k] = p
            with open(os.path.join(p, STRAY), "wb") as f:
                f.write(b"an old stray " * 10)
    e = cuda_engine(SHIP["NC"], M2.url, pre=pre); c = None
    try:
        c = e.chan(); ck = check_of(c); k = card_in(c, "ok", 15)
        bounds = not os.path.exists(dirs["old"]) and os.path.exists(dirs["new"])
        first_run(c)
        rounds, good = [], True
        for i in (1, 2):
            c.call("offer.set", {"use_card": False}); koff = card_in(c, "none", 15)
            off = (card_aside(e), [n for n in CUDA if os.path.exists(os.path.join(e.bin, n))])
            c.call("offer.set", {"use_card": True}); kon = card_in(c, "ok", 15)
            on = (card_aside(e), cuda_equal(e))
            r = koff.get("state") == "none" and off == (sorted(CUDA), []) and kon.get("state") == "ok" and on == ([], True)
            good = good and r
            rounds.append(f"round {i}: off {koff.get('state')}, aside {len(off[0])}, in {{bin}} {len(off[1])}; on {kon.get('state')}, aside {len(on[0])}, equal {on[1]}")
        log = new_log(e)
        ok = (ck.get("state") == "ok" and k.get("state") == "ok" and bounds and good and not M2.cuda_asked() and log.count(": taken back") == 2 * len(CUDA)
              and log.count(": kept aside for the card") == 2 * len(CUDA) and "removed after 30 days (IC-I8)" in log)
        report("IC13", ok, f"start: check {ck.get('state')}, card {k.get('state')}, the 31-day folder removed and the 2-day one kept {bounds}; " + "; ".join(rounds) +
               f"; cuda asked of the mirror {len(M2.cuda_asked())}")
    finally:
        stop(e, c)


def ic14():
    M2.reset()
    e = cuda_engine(SHIP["NC"], M2.url, member=True); c = None
    try:
        c = e.chan(); check_of(c)
        first_run(c, prefs={"updates": "ask"})
        k = card_in(c, "asking", 20); time.sleep(1); quiet = not M2.cuda_asked()
        n0 = c.call("notices.get")["r"]
        mem = wait_for(lambda: (lambda m: m if m and m.get("state") == "up" else None)(next((x for x in state(c)["children"] if x["name"].startswith("member-")), None)), 30)
        bad = c.call("check.card_yes", {"mb": CMB + 1})
        yes = c.call("check.card_yes", {"mb": CMB})
        k2 = card_in(c, "ok", 60)
        again = wait_for(lambda: "started again for the card's set in place (97.5a)" in new_log(e), 30)
        n1 = c.call("notices.get")["r"]; log = new_log(e)
        texts = {x["file"]: x["text"] for x in n1.get("cuda", [])}
        want = {n: open(os.path.join(CS, n), encoding="utf-8").read() for n in CUDA_TEXTS}
        err = bad.get("err") or {}
        ok = (k.get("state") == "asking" and k.get("mb") == CMB and quiet and n0 == {"cuda": []} and bool(mem)
              and bad.get("ok") is False and err.get("code") == "bad_request" and (err.get("d") or {}).get("mb") == CMB and yes.get("ok") is not False
              and k2.get("state") == "ok" and cuda_equal(e) and bool(again) and texts == want and len(n1["cuda"]) == 3
              and f"CARD set: asking {CMB} MB" in log and "the owner said yes to the card's set" in log)
        report("IC14", ok, f"asking {k.get('state')} {k.get('mb')} MB, nothing asked {quiet}, notices before {n0}; a member up {bool(mem)}; "
                           f"{CMB + 1} MB: {err.get('code')} (the current {(err.get('d') or {}).get('mb')}); {CMB} MB: then {k2.get('state')}, equal {cuda_equal(e)}, "
                           f"the member started again {bool(again)}; notices after: {sorted(texts)} equal {texts == want}")
    finally:
        stop(e, c)


def ic15():
    out = []
    M2.reset()
    e = cuda_engine(SHIP["NC"], M2.url); c = None
    try:
        c = e.chan(); check_of(c); first_run(c, offer={"metered": True})
        k = card_in(c, "asking", 20); time.sleep(1); quiet = not M2.cuda_asked()
        c.call("check.card_yes", {"mb": CMB}); k2 = card_in(c, "ok", 60)
        a = k.get("state") == "asking" and k.get("mb") == CMB and quiet and k2.get("state") == "ok" and cuda_equal(e)
        out.append(f"auto, metered: {k.get('state')} {k.get('mb')} MB, nothing asked before the yes {quiet}; after it {k2.get('state')}")
    finally:
        stop(e, c)
    M2.reset()
    e = cuda_engine(SHIP["NC"], M2.url); c = None
    try:
        c = e.chan(); check_of(c); first_run(c)
        k = card_in(c, "ok", 60); log = new_log(e)
        b = k.get("state") == "ok" and cuda_equal(e) and "CARD set: asking" not in log and bool(M2.cuda_asked())
        out.append(f"auto, not metered: {k.get('state')} with no yes, asked {'CARD set: asking' in log}")
    finally:
        stop(e, c)
    report("IC15", a and b, "; ".join(out))


def ic16():
    out = []
    M2.reset(); M2.broken = {GGML_CUDA: {1}}
    e = cuda_engine(SHIP["NC"], M2.url); c = None
    try:
        c = e.chan(); check_of(c); first_run(c)
        k = card_in(c, "ok", 60); log = new_log(e)
        a = k.get("state") == "ok" and cuda_equal(e) and f"{GGML_CUDA}: chunk 1: its hash is not the release's" in log and not M2.broken[GGML_CUDA]
        out.append(f"a broken chunk: {k.get('state')}, refused and asked again {f'{GGML_CUDA}: chunk 1: its hash is not the release' in log}, equal {cuda_equal(e)}")
    finally:
        stop(e, c)
    M2.reset(); M2.down_after = (GGML_CUDA, 2)
    e = cuda_engine(SHIP["NC"], M2.url); c = None
    try:
        c = e.chan(); check_of(c); first_run(c)
        k = wait_for(lambda: (lambda x: x if M2.down and x.get("state") == "waiting" else None)(card_of(c)), 60) or card_of(c)   # the line's own waiting, not the first run's
        with M2.lock:
            M2.down = False; mark = len(M2.log)
        c.call("update.check", timeout=30)   # a refresh: `waiting` tried again (97.5a)
        k2 = card_in(c, "ok", 60); log = new_log(e)
        with M2.lock:
            after = [r for p, r in M2.log[mark:] if p.endswith("/" + GGML_CUDA)]
        first = "bytes=%d-%d" % (2 * CHUNK, 3 * CHUNK - 1)
        b = (k.get("state") == "waiting" and k2.get("state") == "ok" and cuda_equal(e) and f"RESUME {GGML_CUDA}: 2 of 4 chunks already verified" in log
             and bool(after) and after[0] == first)
        out.append(f"the line gone after two chunks: {k.get('state')} ({k.get('done_mb')} of {k.get('mb')} MB); after a refresh {k2.get('state')}, "
                   f"resumed {f'RESUME {GGML_CUDA}: 2 of 4' in log}, the first range asked {after[:1]}")
    finally:
        stop(e, c)
    M2.reset()
    e = cuda_engine(SHIP["NC"], M2.url, start=False); c = None
    os.environ["DN_FETCH_TEST_FREE"] = "1000"   # fetch.h's test switch: the disk's free bytes (F3)
    try:
        go(e)
    finally:
        del os.environ["DN_FETCH_TEST_FREE"]
    try:
        c = e.chan(); check_of(c); first_run(c)
        k = card_in(c, "failed", 30); log = new_log(e)
        d = k.get("state") == "failed" and k.get("why") == "disk" and "CARD set: failed (disk)" in log and not M2.cuda_asked()
        out.append(f"the disk short: {k.get('state')} ({k.get('why')}), asked {len(M2.cuda_asked())}")
    finally:
        stop(e, c)
    report("IC16", a and b and d, "; ".join(out))


def ic17():
    M2.reset(); M2.delay = 0.4
    e = cuda_engine(SHIP["NC"], M2.url); c = None
    try:
        c = e.chan(); check_of(c); first_run(c)
        got = wait_for(lambda: len([x for x in M2.cuda_asked() if x[0].endswith("/" + GGML_CUDA)]) >= 2, 60)
        c.call("offer.set", {"use_card": False}); k = card_in(c, "none", 15)
        stopped = wait_for(lambda: "CARD set: stopped (the card switch)" in new_log(e), 15)
        n = len(M2.cuda_asked()); time.sleep(1.5); quiet = len(M2.cuda_asked()) == n
        M2.delay = 0
        c.call("offer.set", {"use_card": True}); k2 = card_in(c, "ok", 60); log = new_log(e)
        ok = bool(got) and k.get("state") == "none" and bool(stopped) and quiet and k2.get("state") == "ok" and cuda_equal(e) and f"RESUME {GGML_CUDA}: " in log
        report("IC17", ok, f"off while fetching: {k.get('state')}, stopped {bool(stopped)}, nothing asked after {quiet}; on: {k2.get('state')}, "
                           f"resumed {f'RESUME {GGML_CUDA}: ' in log}, equal {cuda_equal(e)}")
    finally:
        stop(e, c)


# ---------------------------------------------------------------- the set across a rollback (97.5b; P97)
def state_json(e, **ch):
    """the update state (42.4b) in e's data folder, changed while e is stopped (the engine reads it at its start)"""
    p = os.path.join(e.data, "updates", "state.json")
    st = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    st.update(ch)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(st, f)
    return st


def up_state(e):
    p = os.path.join(e.data, "updates", "state.json")
    return json.load(open(p, encoding="utf-8")).get("state") if os.path.exists(p) else None


def again(e, release=V):
    """e started again as `release` (its engine copy beside the shipped v7), its data and {bin} kept; its channel"""
    e.exe = engine_dir(SHIP["RB"], release)
    clear_marks()
    go(e)
    return e.chan()


def in_bin(e):
    return sorted(n for n in CUDA if os.path.exists(os.path.join(e.bin, n)))


def aside_is(e, src, names):
    """aside\\cuda\\ holds exactly these names, each src's bytes"""
    d = os.path.join(e.data, "releases", "aside", "cuda")
    return card_aside(e) == sorted(names) and all(same(os.path.join(d, n), os.path.join(src, n)) for n in names)


def aside_has(e, src, names):
    """aside\\cuda\\ holds these names (among others), each src's bytes"""
    d = os.path.join(e.data, "releases", "aside", "cuda")
    return all(os.path.exists(os.path.join(d, n)) and same(os.path.join(d, n), os.path.join(src, n)) for n in names)


def ic18():
    out = []
    M3.reset()
    msi = os.path.join(tempdir("dn-ckmsi-"), "DeepNile-0.4.0.msi")   # N's kept MSI (42.4b's prev_msi): the rollback's plan names it
    with open(msi, "wb") as f:
        f.write(b"0.4.0's MSI, a test stand-in")
    rest = [n for n in CUDA if n != GGML_CUDA]
    e = cuda_engine(SHIP["RB"], M3.url, release="0.4.0", bset=BOLD, pre=lambda x: put_cuda(x, src=CSX)); c = None
    try:
        # N (0.4.0) with its set in {bin}, its first run finished
        c = e.chan(); ck = check_of(c); first_run(c); k = card_in(c, "ok", 15)
        a = ck.get("state") == "ok" and k.get("state") == "ok" and cuda_equal(e, CSX)
        out.append(f"N: check {ck.get('state')}, card {k.get('state')}")
        c.close(); c = None; e.quit()
        # N+1's install (its MSI holds no file of the card's set: N's stay in {bin}), the update APPLYING; its first start
        for n in os.listdir(B0):
            shutil.copyfile(os.path.join(B0, n), os.path.join(e.bin, n))
        state_json(e, state="APPLYING", to=V, prev_msi=msi, msi=msi, **{"from": "0.4.0"})
        M3.reset(); c = again(e)
        ck = check_of(c); k = card_in(c, "ok", 60); log = new_log(e); asked = M3.cuda_asked()
        b = (up_state(e) == "TRYING" and f"TRYING {V}: its selftest passed" in log and ck.get("state") in ("ok", "repaired") and k.get("state") == "ok"
             and cuda_equal(e) and aside_is(e, CSX, [GGML_CUDA]) and f"CHECK {GGML_CUDA}: kept aside for the card" in log
             and bool(asked) and all(p.endswith(f"/cuda/{FORM}/{V}/{GGML_CUDA}") for p, _ in asked) and "removed from the card's aside folder" not in log)
        out.append(f"N+1 (TRYING {up_state(e) == 'TRYING'}): check {ck.get('state')}, card {k.get('state')}, aside\\cuda\\ {card_aside(e)}, "
                   f"asked only N+1's ggml-cuda {bool(asked) and all(p.endswith('/' + GGML_CUDA) for p, _ in asked)}")
        c.close(); c = None; e.quit()
        # ROLLING_BACK (its selftest failed, say): update.apply's plan, the set's other files kept aside (R2)
        state_json(e, state="ROLLING_BACK", why="selftest")
        M3.reset(); c = again(e)
        k = card_in(c, "ok", 15)
        plan = c.call("update.apply").get("r") or {}
        time.sleep(2); log = new_log(e)
        d = (k.get("state") == "ok" and plan == {"msi": msi, "to": "0.4.0", "from": V, "rollback": True} and in_bin(e) == [GGML_CUDA]
             and card_aside(e) == sorted(CUDA) and aside_has(e, CS, rest) and aside_has(e, CSX, [GGML_CUDA])
             and "CARD set kept aside for the rollback (6 files)" in log and ": taken back" not in log and not M3.cuda_asked())
        out.append(f"ROLLING_BACK: the plan {plan.get('rollback')} to {plan.get('to')}, in {{bin}} {len(in_bin(e))}, aside\\cuda\\ {len(card_aside(e))}, "
                   f"the line {'CARD set kept aside for the rollback (6 files)' in log}")
        if not d:   # what differs, when it does
            out.append(f"(ROLLING_BACK's detail: card {k.get('state')}; the plan {plan}; the six N+1's {aside_has(e, CS, rest)}, N's ggml-cuda {aside_has(e, CSX, [GGML_CUDA])}; "
                       f"taken back {': taken back' in log}; cuda asked {len(M3.cuda_asked())})")
        c.close(); c = None; e.quit()
        # the runner failing before the removal (42.4b's 1605): N+1 again, its set taken back, nothing asked; then apply again
        M3.reset(); c = again(e)
        k = card_in(c, "ok", 15); log = new_log(e)
        f1 = (k.get("state") == "ok" and cuda_equal(e) and aside_is(e, CSX, [GGML_CUDA]) and log.count(": taken back") == 6 and not M3.cuda_asked()
              and up_state(e) == "ROLLING_BACK")
        plan2 = c.call("update.apply").get("r") or {}
        time.sleep(1); log = new_log(e)
        f2 = plan2.get("rollback") is True and log.count("CARD set kept aside for the rollback (6 files)") == 1 and card_aside(e) == sorted(CUDA) and in_bin(e) == [GGML_CUDA]
        out.append(f"the runner failing: card {k.get('state')}, taken back {log.count(': taken back')}, asked {len(M3.cuda_asked())}; apply again {f2}")
        c.close(); c = None; e.quit()
        # the removal (the MSI's RemoveFile rows: the card's names leave {bin}) and N's install: N's first start
        for n in CUDA:
            if os.path.exists(os.path.join(e.bin, n)):
                os.remove(os.path.join(e.bin, n))   # (this suite's own temporary {bin})
        for n in os.listdir(BOLD):
            shutil.copyfile(os.path.join(BOLD, n), os.path.join(e.bin, n))
        M3.reset(); c = again(e, "0.4.0")
        ck = check_of(c); k = card_in(c, "ok", 15); log = new_log(e)
        g = (up_state(e) == "ROLLED_BACK" and "ROLLED_BACK to 0.4.0" in log and k.get("state") == "ok" and cuda_equal(e, CSX) and card_aside(e) == []
             and log.count(": taken back") == len(CUDA) and not M3.cuda_asked() and "CARD set: fetching" not in log)
        out.append(f"N again ({up_state(e)}): check {ck.get('state')}, card {k.get('state')}, taken back {log.count(': taken back')} of {len(CUDA)}, "
                   f"cuda asked {len(M3.cuda_asked())}, aside\\cuda\\ {card_aside(e)}")
    finally:
        stop(e, c)
    # another engine: ROLLING_BACK with a file missing (R4), then CURRENT with N's ggml-cuda aside (R1's bound over)
    M3.reset()
    e = cuda_engine(SHIP["RB"], M3.url, pre=put_cuda); c = None
    try:
        c = e.chan(); check_of(c); first_run(c); card_in(c, "ok", 15)
        c.close(); c = None; e.quit()
        os.remove(os.path.join(e.bin, CUDA_LIBS[2]))   # (this suite's own temporary {bin})
        state_json(e, state="ROLLING_BACK", why="selftest", to=V, prev_msi=msi, **{"from": "0.4.0"})
        M3.reset(); c = again(e)
        k = card_in(c, "waiting", 15); time.sleep(2); log = new_log(e)
        h = k.get("state") == "waiting" and card_of(c).get("state") == "waiting" and not M3.cuda_asked() and "CARD set: fetching" not in log
        out.append(f"ROLLING_BACK, {CUDA_LIBS[2]} missing: {card_of(c).get('state')}, asked {len(M3.cuda_asked())}")
        c.close(); c = None; e.quit()
        ca = os.path.join(e.data, "releases", "aside", "cuda"); os.makedirs(ca, exist_ok=True)
        shutil.copyfile(os.path.join(CSX, GGML_CUDA), os.path.join(ca, GGML_CUDA))
        state_json(e, state="CURRENT", why=None)
        M3.reset(); c = again(e)
        k = card_in(c, "ok", 60); log = new_log(e); asked = M3.cuda_asked()
        i = (k.get("state") == "ok" and cuda_equal(e) and card_aside(e) == [] and f"CHECK {GGML_CUDA}: removed from the card's aside folder" in log
             and bool(asked) and all(p.endswith("/" + CUDA_LIBS[2]) for p, _ in asked))
        out.append(f"CURRENT: card {k.get('state')}, N's ggml-cuda removed from aside\\cuda\\ {f'{GGML_CUDA}: removed from' in log}, asked only {CUDA_LIBS[2]} "
                   f"{bool(asked) and all(p.endswith('/' + CUDA_LIBS[2]) for p, _ in asked)}")
    finally:
        stop(e, c)
    parts = {"N": a, "TRYING": b, "ROLLING_BACK": d, "the runner failing": f1, "apply again": f2, "N again": g, "R4": h, "CURRENT": i}
    report("IC18", all(parts.values()), "; ".join(out) + "; failed parts: " + (", ".join(k for k, v in parts.items() if not v) or "none"))


def ic19():
    M3.reset()

    def pre(x):
        put_cuda(x)
        shutil.copyfile(os.path.join(CSX, GGML_CUDA), os.path.join(x.bin, GGML_CUDA))   # 0.4.0's ggml-cuda in {bin}
        ca = os.path.join(x.data, "releases", "aside", "cuda"); os.makedirs(ca)
        shutil.copyfile(os.path.join(CS, GGML_CUDA), os.path.join(ca, GGML_CUDA))       # the wanted one waiting aside
    e = cuda_engine(SHIP["RB"], M3.url, pre=pre); c = None
    try:
        c = e.chan(); ck = check_of(c); k = card_in(c, "ok", 15); time.sleep(1); log = new_log(e)
        moved = glob.glob(os.path.join(e.data, "releases", V, "aside", "*", GGML_CUDA))
        ok = (k.get("state") == "ok" and cuda_equal(e) and card_aside(e) == [] and len(moved) == 1 and same(moved[0], os.path.join(CSX, GGML_CUDA))
              and f"CHECK {GGML_CUDA}: moved aside" in log and f"CHECK {GGML_CUDA}: taken back" in log and f"{GGML_CUDA}: kept aside for the card" not in log
              and not M3.cuda_asked())
        report("IC19", ok, f"check {ck.get('state')}, card {k.get('state')}, {{bin}}'s ggml-cuda to the timestamped folder {len(moved) == 1}, "
                           f"the wanted one taken back {f'{GGML_CUDA}: taken back' in log}, aside\\cuda\\ {card_aside(e)}, cuda asked {len(M3.cuda_asked())}")
    finally:
        stop(e, c)


# ---------------------------------------------------------------- the Mac's two folders (program-spec 98, round P98)
def code_name(n):   # MB-I1
    return "." not in n or n.endswith(".dylib")


def bundle_engine(ship, sset, extra=(), pre=None):
    """a fake bundle: DeepNile.app/Contents/MacOS holds the engine's copy and the set's code ({bin}), Contents/Resources
    release.txt, the shipped files and the set's data; the engine started with {bin} its MacOS"""
    clear_marks()
    top = tempdir("dn-ckapp-")
    m = os.path.join(top, "DeepNile.app", "Contents", "MacOS"); r = os.path.join(top, "DeepNile.app", "Contents", "Resources")
    os.makedirs(m); os.makedirs(r)
    exe = os.path.join(m, "dn-engine"); shutil.copy(ENGINE, exe)
    with open(os.path.join(r, "release.txt"), "w") as f:
        f.write(V)
    for n, src in ship.items():
        shutil.copyfile(src, os.path.join(r, n))
    for n in os.listdir(sset):
        shutil.copy2(os.path.join(sset, n), os.path.join(m if code_name(n) else r, n))
    e = engtest.Engine(scale=0.05, extra=["--profile", os.path.join(r, "profile.json"), "--bin", m] + list(extra))
    e.exe, e.bin, e.res, e.mark = exe, m, r, 0
    if pre:
        pre(e)
    go(e)
    return e


def node_why(log):
    """P98: at a failure, the engine's own lines about the node (its start, its exit, a refusal) for the report"""
    ls = [ln for ln in log.splitlines() if "mt-node" in ln or "PROFILE" in ln or "REFUSED" in ln]
    return " | ".join(ln[:220] for ln in ls[:5]) or "no line about mt-node in the engine's log"


def node_env(name):
    """the newest fake node's environment value of name (its MARKS file), or None"""
    fs = sorted(glob.glob(os.path.join(MARKS, "node-[0-9]*.json")), key=os.path.getmtime)
    for f in reversed(fs):
        try:
            return json.load(open(f, encoding="utf-8")).get("env", {}).get(name)
        except (OSError, ValueError):
            continue
    return None


def ic20():
    if not engtest.MAC:
        print("IC20 NOT RUN: the Mac's bundle has two folders; on Windows and Linux the one folder is IC1-IC5's")
        return
    out, n8 = [], len(os.listdir(S8))
    g = Gate()
    e = bundle_engine(SHIP["P98"], S8, ["--update-mirror", g.url]); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        meta = os.path.join(e.data, "updates", "metadata")
        copied = all(same(os.path.join(meta, n), p) for n, p in SHIP["P98"].items())
        m = OK_RE.search(log)
        a = ck.get("state") == "ok" and up and copied and g.n == 0 and bool(m) and int(m.group(1)) == n8 and clean_lines(log)
        out.append(f"offline: the shipped files taken from Resources {copied}, check {ck.get('state')} ({m.group(0) if m else '-'}), mt-node up {up}, "
                   f"the mirror asked {g.n} times" + ("" if up else f" (the engine: {node_why(log)})"))
    finally:
        stop(e, c); g.close()

    def changed(x):
        with open(os.path.join(x.res, "exam-share.txt"), "ab") as f:
            f.write(b"changed\n")
        flip(os.path.join(x.bin, MLIB))
    M4.reset()
    e = bundle_engine(SHIP["P98"], S8, ["--update-mirror", M4.url], pre=changed); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        es = same(os.path.join(e.res, "exam-share.txt"), os.path.join(S8, "exam-share.txt"))
        lb = same(os.path.join(e.bin, MLIB), os.path.join(S8, MLIB))
        none = not os.path.exists(os.path.join(e.bin, "exam-share.txt")) and not os.path.exists(os.path.join(e.res, MLIB))
        b = (ck.get("state") == "repaired" and up and es and lb and none and "CHECK exam-share.txt: installed again" in log
             and "CHECK " + MLIB + ": installed again" in log and clean_lines(log))
        out.append(f"online: check {ck.get('state')}, exam-share.txt back in Resources {es}, {MLIB} back in MacOS {lb}, nothing at the other place {none}")
    finally:
        stop(e, c)

    def strays(x):
        with open(os.path.join(x.bin, "libggml-extra.dylib"), "wb") as f:
            f.write(b"a stray library " * 50)
        shutil.copyfile(os.path.join(S8, "beacon.json"), os.path.join(x.bin, "beacon.json"))
    e = bundle_engine(SHIP["P98"], S8, pre=strays); c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c); log = new_log(e)
        moved = glob.glob(os.path.join(e.data, "releases", V, "aside", "*", "libggml-extra.dylib"))
        left = os.path.exists(os.path.join(e.bin, "beacon.json")) and same(os.path.join(e.res, "beacon.json"), os.path.join(S8, "beacon.json"))
        cc = (ck.get("state") == "repaired" and up and bool(moved) and not os.path.exists(os.path.join(e.bin, "libggml-extra.dylib")) and left
              and "CHECK libggml-extra.dylib: moved aside" in log and "beacon.json" not in " ".join(check_lines(log)) and clean_lines(log))
        out.append(f"strays: check {ck.get('state')}, libggml-extra.dylib moved aside {bool(moved)}, beacon.json left in MacOS {left}")
    finally:
        stop(e, c)
    report("IC20", a and b and cc, "; ".join(out))


def ic21():
    if engtest.MAC:
        e = bundle_engine(SHIP["P98"], S8); want_dir = None
    else:
        e = engine(SHIP["P98"], bset=S8)
    c = None
    try:
        c = e.chan(); ck = check_of(c); up = node_up(c)
        v = node_env("DN_SET_FILES")
        want = os.path.join(e.res if engtest.MAC else e.bin, "beacon.json")
        ok = ck.get("state") == "ok" and up and v is not None and os.path.normcase(os.path.normpath(v)) == os.path.normcase(os.path.normpath(want))
        report("IC21", ok, f"check {ck.get('state')}; mt-node up {up}; DN_SET_FILES {v!r}; wanted {want!r}" + ("" if up else f" (the engine: {node_why(new_log(e))})"))
    finally:
        stop(e, c)


TESTS = {"IC1": ic1, "IC2": ic2, "IC3": ic3, "IC4": ic4, "IC5": ic5, "IC6": ic6, "IC7": ic7, "IC8": ic8, "IC9": ic9, "IC10": ic10, "IC11": ic11, "IC12": ic12,
         "IC13": ic13, "IC14": ic14, "IC15": ic15, "IC16": ic16, "IC17": ic17, "IC18": ic18, "IC19": ic19, "IC20": ic20, "IC21": ic21}

if __name__ == "__main__":
    print(f"engine: {ENGINE}; form {FORM}")
    setup()
    try:
        rc = run(TESTS, sys.argv)
    finally:
        R.close()
    sys.exit(rc)
