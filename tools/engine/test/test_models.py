#!/usr/bin/env python3
"""Models in the engine and the window (docs/program-spec.md 46-50; 52's part 2; 54): MD1-MD20. The catalogue comes as a signed model-manifest target of the
update suite's test repository (test_update.Repo, lab keys in a temporary folder); the model is a made-up GGUF, cut by
the network's dn_share.py plan-units (used as it is) and served on this computer by a server that answers ranges and
counts the bytes. Nothing from the internet. Run with the release tools' Python (it has python-tuf):

    tools\\release\\.venv\\Scripts\\python.exe tools\\engine\\test\\test_models.py [MD1 ...]
"""
import glob, hashlib, http.server, json, math, os, shutil, struct, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_update as TU   # noqa: E402  (the test repository and the engine beside a release.txt)
from engtest import BIN_NODE, SYS, WIN, bin_launcher, bin_targets, report, run, tempdir, tool, wait_for   # noqa: E402
from procenv import mono  # noqa: E402  (P82d: the clock the fakes write, comparable across processes)

ROOT = TU.REPO
SHARE = os.path.join(ROOT, "tools", "fetch", "dn_share.py")
PY = sys.executable

# ---------------------------------------------------------------- the window's cases on each system's frame (program-spec 123)
def frame(name):
    """the system's own frame suite as (Shell, wait_js): test_shell on Windows, test_shell_linux in run_shell_linux.sh's
    room (DN_SUITE=models: its display and its frame), test_shell_mac with the frame built; None, with the case's NOT RUN
    line, when there is no frame here (MW-I1: the cases are one text for the three). Each case's first wait asks for the
    page loaded whole as well as the engine up: WebKit's hook answers while the page's later scripts still load, and
    the bridge says up before them (P120's run 1: DNMain not there yet, a menu click before its handler)"""
    sys.path.insert(0, os.path.join(ROOT, "tools", "app", "test"))
    if WIN:
        from test_shell import Shell, wait_js
        return Shell, wait_js
    if sys.platform == "darwin":
        f = os.environ.get("DN_SHELL") or os.path.join(ROOT, "out", "frame", "DeepNile")
        if os.path.exists(f):
            from test_shell_mac import Shell, wait_js
            return Shell, wait_js
        print(f"{name} NOT RUN: no frame here (no {f}: mac-prog.sh's build makes it)", flush=True)
        return None
    if os.environ.get("DN_SHELL") and os.environ.get("DN_X_DISPLAY"):
        from test_shell_linux import Shell, wait_js
        return Shell, wait_js
    print(f"{name} NOT RUN: no frame here (the window's cases run in run_shell_linux.sh's room, DN_SUITE=models)", flush=True)
    return None


# ---------------------------------------------------------------- the publisher: ranges, a count, a delay, a stop
FILES = {}
S = dict(n_req=0, served=0, delay=0.0, ranges=[])


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(s, *a): pass

    def do_GET(s):
        S["n_req"] += 1
        name = s.path.split("/")[-1]
        if name not in FILES: s.send_response(404); s.end_headers(); return
        b = FILES[name]; rng = s.headers.get("Range"); a, z, code = 0, len(b) - 1, 200
        if rng:
            p = rng.split("=")[1].split("-"); a = int(p[0]); z = min(int(p[1]), len(b) - 1); code = 206
        S["ranges"].append((a, z - a + 1))
        if S["delay"]: time.sleep(S["delay"])
        body = b[a:z + 1]
        s.send_response(code); s.send_header("Content-Length", str(len(body))); s.send_header("ETag", '"%s"' % hashlib.sha256(b).hexdigest()[:16])
        if code == 206: s.send_header("Content-Range", "bytes %d-%d/%d" % (a, z, len(b)))
        s.end_headers()
        try: s.wfile.write(body); S["served"] += len(body)
        except OSError: pass


class Srv(http.server.ThreadingHTTPServer):
    def handle_error(s, request, client_address): pass


PUB = Srv(("127.0.0.1", 0), H); PUB.daemon_threads = True
threading.Thread(target=PUB.serve_forever, daemon=True).start()
PORT = PUB.server_address[1]


def reset(**k): S.update(dict(n_req=0, served=0, delay=0.0, ranges=[])); S.update(k)


# ---------------------------------------------------------------- a made-up model: 10 layers, cut 4 layers a unit from layer 1
def kv_pack(key, t, val):
    kb = key.encode(); out = struct.pack("<Q", len(kb)) + kb + struct.pack("<I", t)
    if t == 4: return out + struct.pack("<I", val)
    vb = val.encode(); return out + struct.pack("<Q", len(vb)) + vb


def make_gguf(seed, layers=10, n=64, align=32, nextn=0):   # 3 tensors a layer (f32, f16, f32), random bytes
    def rnd(size, k): return b"".join(hashlib.sha256(b"%d-%d-%d" % (seed, k, i)).digest() for i in range((size + 31) // 32))[:size]
    kvs = [kv_pack("general.architecture", 8, "testarch"), kv_pack("testarch.block_count", 4, layers), kv_pack("testarch.embedding_length", 4, n)]
    if nextn: kvs.append(kv_pack("testarch.nextn_predict_layers", 4, nextn))   # section 54: an MTP layer past the last ordinary one
    ts = [("token_embd.weight", 0, [n, 4 * n]), ("output_norm.weight", 0, [n])]
    for L in range(layers): ts += [("blk.%d.attn.weight" % L, 0, [n, n]), ("blk.%d.ffn.weight" % L, 1, [n, n]), ("blk.%d.norm.weight" % L, 0, [n])]
    ts.append(("output.weight", 1, [n, 4 * n]))
    ti = bytearray(); off = 0; datas = []
    for k, (nm, ty, dims) in enumerate(ts):
        c = 1
        for d in dims: c *= d
        size = c * (4 if ty == 0 else 2); datas.append(rnd(size, k))
        nb = nm.encode(); ti += struct.pack("<Q", len(nb)) + nb + struct.pack("<I", len(dims))
        for d in dims: ti += struct.pack("<Q", d)
        ti += struct.pack("<IQ", ty, off); off += (size + align - 1) // align * align
    head = b"GGUF" + struct.pack("<IQQ", 3, len(ts), len(kvs)) + b"".join(kvs) + bytes(ti)
    out = bytearray(head + b"\0" * ((len(head) + align - 1) // align * align - len(head)))
    for d in datas: out += d + b"\0" * ((len(d) + align - 1) // align * align - len(d))
    return bytes(out)


T = tempdir("dn-models-")   # removed at the run's end too, if the set-up breaks (E.13)
GG = make_gguf(7); open(os.path.join(T, "model.gguf"), "wb").write(GG); FILES["model.gguf"] = GG
MAN = os.path.join(T, "manifest.json")
r = subprocess.run([PY, SHARE, "plan-units", os.path.join(T, "model.gguf"), "http://127.0.0.1:%d/f/model.gguf" % PORT, "4:1", MAN, "--version", "0.1.0", "--chunk", "4096"],
                   capture_output=True, text=True, timeout=120)
assert r.returncode == 0, r.stdout + r.stderr
M = json.load(open(MAN))
M["model"] = {"name": "Test model", "license_url": "https://example.org/licence", "positions": 4096}
json.dump(M, open(MAN, "w"))
MID = M["files"][0]["part"]["template"]["model"]
ENT = {("common" if f["part"].get("common") else f["part"]["unit"]): f for f in M["files"]}


def entry_bytes(e):
    return b"".join(GG[a:a + n] for a, n in e["sources"][0]["ranges"])


def release_model(rp, v, manifest, tamper=None, bset=None):
    """targets v with the model's manifest as a model-manifest target, snapshot, timestamp; signed; no public log.
    bset: the release's {bin} too (program-spec 97, P89), each file a signed `bin` target of 0.1.0, so that an engine
    trusting this repository's root starts its children from it (IC-I1)"""
    t, s, ts = (os.path.join(rp.T, x) for x in ("targets.json", "snapshot.json", "timestamp.json"))
    os.makedirs(os.path.join(rp.TG, "models"), exist_ok=True)
    name = "test.%s.json" % hashlib.sha256(open(manifest, "rb").read()).hexdigest()   # 42.1: models/<name>.<sha256 of its bytes>.json
    rp.rel("targets", "--files", "models/" + name + "=" + manifest, "--version", "0.1.0", "--pv", "1", "--stage", "1.0", "--kind", "model-manifest", "--out", t, "--meta-version", str(v))
    if bset:
        bin_targets(t, bset, "0.1.0")   # engtest's: dn_release.py's fields, before the signature
    shutil.copyfile(manifest, os.path.join(rp.TG, "models", name))
    if tamper: open(os.path.join(rp.TG, "models", name), "wb").write(tamper)   # the signed name kept, other bytes served
    rp.rel("sign", "--file", t, "--key", rp.kp("targets"))
    rp.rel("snapshot", "--targets", t, "--out", s, "--version", str(v)); rp.rel("sign", "--file", s, "--key", rp.kp("snapshot"))
    rp.rel("timestamp", "--snapshot", s, "--out", ts, "--version", str(v), "--days", "1"); rp.rel("sign", "--file", ts, "--key", rp.kp("timestamp"))
    for n, p in (("targets.json", t), ("snapshot.json", s), ("timestamp.json", ts)):
        rp.publish(n, p)


def engine(rp, *extra):
    e, c, d = TU.engine_at("0.1.0", "--update-mirror", rp.url, "--update-root", rp.root, "--update-no-log", *extra)
    c.call("update.check", timeout=30)
    return e, c, d


def fresh(bset=None):
    rp = TU.Repo(); release_model(rp, 1, MAN, bset=bset); return rp


def bin_set(p):
    """program-spec 97 (P89): the case's profile in a {bin} of its own, every binary the suite's launcher (BIN_NODE); its
    files become the release's `bin` targets (fresh(bset)). The engine is started with --profile <set>/profile.json
    --bin <set>, so the install check finds them equal and the children start as before"""
    d = os.path.join(tempdir("dn-mbin-"), "bin"); os.makedirs(d)
    for ch in p["children"]:
        ch["binary"][SYS] = BIN_NODE
    with open(os.path.join(d, "profile.json"), "w", encoding="utf-8") as f:
        json.dump(p, f)
    bin_launcher(d)
    return d


def listed(c):
    return c.call("model.list")["r"]


def job_done(c, job, timeout=60):
    return c.wait_event(lambda m: m.get("ev") == "model.progress" and m["d"]["job"] == job and m["d"]["state"] in ("DONE", "FAILED", "NEEDS_PEER_YES", "PAUSED"), timeout)


def store_ok(e, ent):
    p = os.path.join(e.data, "store", ent["sha256"][:2], ent["sha256"])
    return os.path.exists(p) and hashlib.sha256(open(p, "rb").read()).hexdigest() == ent["sha256"]


def close(e, c, d):
    try: c.close()
    except Exception: pass
    e.close(); shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- the cases
def md1():
    """no trusted root (every lab build): no catalogue, and a fetch of any model is not_found"""
    e, c, d = TU.engine_at("0.1.0")
    try:
        lst = listed(c); f = c.call("model.fetch", {"model": MID, "parts": [0]})
        report("MD1", lst == [] and f.get("err", {}).get("code") == "not_found", f"list {lst}; fetch: {f.get('err', {}).get('code')}")
    finally:
        close(e, c, d)


def md2():
    """a release with a model: listed with its name, its K units with their layers and sizes, none held, no job"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        lst = listed(c); m = lst[0] if lst else {}
        units = [(u["k"], u["lo"], u["hi"]) for u in m.get("units", [])]
        ok = (len(lst) == 1 and m["id"] == MID and m["name"] == "Test model" and m["parts"] == 3 and units == [(0, 1, 5), (1, 5, 9), (2, 9, 10)]
              and m["held"] == [] and m["job"] is None and m["askable"] == {"mine": False, "friends": False, "network": False}
              and os.path.exists(os.path.join(e.data, "models", "catalogue.json")))
        report("MD2", ok, f"{len(lst)} model: {m.get('name')}, {m.get('parts')} units {units}, held {m.get('held')}")
    finally:
        close(e, c, d); rp.close() if hasattr(rp, "close") else None


def md3():
    """units 0 and 1 fetched: DONE with progress events; held [0, 1]; their and the common's store files the manifest's;
    only the common's and the two units' ranges asked (SH-I2)"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("model.watch"); reset()
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1]})["r"]["job"]
        end = job_done(c, j)
        m = listed(c)[0]
        want = sum(ENT[k]["size"] for k in ("common", 0, 1))
        files = all(store_ok(e, ENT[k]) for k in ("common", 0, 1)) and not store_ok(e, ENT[2])
        kv = M["files"][0]["part"]["kv"][1]   # program-spec 71: the run 0:2 made at the job's end asks the key section once
        ok = end and end["d"]["state"] == "DONE" and m["held"] == [0, 1] and m["job"] is None and files and S["served"] == want + kv
        report("MD3", ok, f"the job {end and end['d']['state']}; held {m['held']}; the store files the manifest's {files}; {S['served']} bytes served for {want} and the run's key section {kv}")
    finally:
        close(e, c, d)


def md4():
    """paused in the middle, resumed: DONE, and only the chunks not yet verified asked again"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("model.watch"); reset(delay=0.03)
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1, 2]})["r"]["job"]
        wait_for(lambda: S["served"] > 60000, 30)
        c.call("model.pause", {"job": j})
        p = job_done(c, j, 30)
        first = S["served"]; reset()
        st = listed(c)[0]["job"]
        c.call("model.resume", {"job": j})
        end = job_done(c, j, 120)
        total = sum(f["size"] for f in M["files"])
        ok = p and p["d"]["state"] == "PAUSED" and st and st["state"] == "PAUSED" and end and end["d"]["state"] == "DONE" and first + S["served"] <= total + 4096 * 2 and listed(c)[0]["held"] == [0, 1, 2]
        report("MD4", ok, f"paused after {first} bytes ({p and p['d']['state']}), resumed: {S['served']} more; {first + S['served']} for {total}; held {listed(c)[0]['held']}")
    finally:
        close(e, c, d)


def md5():
    """the engine killed in the middle of a job: at the next start the job goes on by itself to DONE"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        reset(delay=0.03)
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1, 2]})["r"]["job"]
        wait_for(lambda: S["served"] > 60000, 30)
        c.close(); e.p.kill(); e.p.wait(10)
        first = S["served"]; reset()
        e.start(); c = e.chan()
        c.call("model.watch")
        done = wait_for(lambda: listed(c)[0]["held"] == [0, 1, 2], 120)
        total = sum(f["size"] for f in M["files"])
        ok = bool(done) and first + S["served"] <= total + 4096 * 3 and "a job left open goes on" in open(os.path.join(e.data, "logs", sorted(os.listdir(os.path.join(e.data, "logs")))[-1]), encoding="utf-8").read()
        report("MD5", ok, f"killed after {first} bytes; after the start {S['served']} more ({first + S['served']} for {total}); held {listed(c)[0]['held']}")
    finally:
        close(e, c, d)


def md6():
    """a disk ceiling smaller than the job: over_ceiling with the figures, before any byte (MD-I2)"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("offer.set", {"disk_gb": 0.0001}); reset()
        f = c.call("model.fetch", {"model": MID, "parts": [0, 1, 2]})
        err = f.get("err", {})
        ok = err.get("code") == "over_ceiling" and err.get("d", {}).get("ceiling_gb") == 0.0001 and S["n_req"] == 0
        report("MD6", ok, f"{err.get('code')} {err.get('d')}; requests {S['n_req']}")
    finally:
        close(e, c, d)


def md7():
    """remove unit 1, then unit 0: their store files gone; the common entry's with the last; the model still listed"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("model.watch")
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1]})["r"]["job"]; job_done(c, j)
        r1 = c.call("model.remove", {"model": MID, "parts": [1]}); h1 = listed(c)[0]["held"]
        mid = store_ok(e, ENT[0]) and not store_ok(e, ENT[1]) and store_ok(e, ENT["common"])
        r2 = c.call("model.remove", {"model": MID, "parts": [0]}); m = listed(c)[0]
        gone = not store_ok(e, ENT[0]) and not store_ok(e, ENT["common"])
        ok = r1.get("ok") and h1 == [0] and mid and r2.get("ok") and m["held"] == [] and gone
        report("MD7", ok, f"after unit 1: held {h1}, the files right {mid}; after unit 0: held {m['held']}, the common gone {gone}")
    finally:
        close(e, c, d)


def md8():
    """a mirror whose manifest is not its signed bytes: no catalogue entry, nothing fetched; bad requests refused"""
    rp = TU.Repo(); release_model(rp, 1, MAN, tamper=open(MAN, "rb").read().replace(b"Test model", b"Evil model"))
    e, c, d = engine(rp)
    try:
        lst = listed(c); f = c.call("model.fetch", {"model": MID, "parts": [0]})
        tampered = lst == [] and f.get("err", {}).get("code") == "not_found"
    finally:
        close(e, c, d)
    rp2 = fresh(); e, c, d = engine(rp2)
    try:
        codes = [c.call("model.fetch", {"model": MID, "parts": p}).get("err", {}).get("code") for p in ([3], [0, 0], [], ["a"])]
        reset(delay=0.03)
        j = c.call("model.fetch", {"model": MID, "parts": [0]})["r"]["job"]
        busy = c.call("model.fetch", {"model": MID, "parts": [1]}).get("err", {}).get("code")
        rm = c.call("model.remove", {"model": MID, "parts": [0]}).get("err", {}).get("code")
        ok = tampered and codes == ["bad_request"] * 4 and busy == "busy" and rm == "busy"
        report("MD8", ok, f"a tampered manifest: listed nothing and not_found {tampered}; bad parts {codes}; a second job {busy}; a remove during it {rm}")
    finally:
        close(e, c, d)


def md9():
    """the publisher dead and a holder named (6c): the job waits in NEEDS_PEER_YES with the figure; with the yes it ends
    DONE from the holder (SH-I3)"""
    m9 = json.loads(json.dumps(M))
    for f in m9["files"]:
        FILES[f["sha256"]] = entry_bytes(f)
        f["sources"] = [{"url": "http://127.0.0.1:1/dead/model.gguf", "ranges": f["sources"][0]["ranges"]},
                        {"url": "http://127.0.0.1:%d/p/%s" % (PORT, f["sha256"]), "peer": "ab" * 32}]
    p9 = os.path.join(T, "manifest-peer.json"); json.dump(m9, open(p9, "w"))
    rp = TU.Repo(); release_model(rp, 1, p9)
    e, c, d = engine(rp)
    try:
        c.call("model.watch"); reset()
        j = c.call("model.fetch", {"model": MID, "parts": [0]})["r"]["job"]
        w = job_done(c, j, 60)
        asked_before = S["served"]
        mb = w and w["d"].get("mb")
        yes = c.call("model.peer_yes", {"job": j, "mb": mb})
        end = job_done(c, j, 60)
        ok = w and w["d"]["state"] == "NEEDS_PEER_YES" and mb and asked_before == 0 and yes.get("ok") and end and end["d"]["state"] == "DONE" and end["d"]["source"] == "peer"
        report("MD9", ok, f"waited {w and w['d']['state']} for {mb} MB, nothing taken first {asked_before == 0}; with the yes: {end and end['d']['state']} from {end and end['d']['source']}")
    finally:
        close(e, c, d)


# ---------------------------------------------------------------- a run's part file (program-spec 47)
DNFETCH = os.path.join(ROOT, "tools", "engine", "out", "dnfetch.exe") if WIN else tool("dnfetch")   # Linux: build-linux.sh's (M5b)


def dnf(*a):
    e = dict(os.environ); e["DN_FETCH_TEST_FAST"] = "1"
    r = subprocess.run([DNFETCH] + list(a) + ["--test"], capture_output=True, text=True, env=e, timeout=120)
    return r.returncode, r.stdout


def ref_run(store, out, run="0:2"):
    """the reference's run 0:2 from a store (dn_share.py assemble --run), for the byte-for-byte checks"""
    r = subprocess.run([PY, SHARE, "assemble", MAN, store, out, "--run", run], capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


def store_of_run(name, run="0:2"):
    d = os.path.join(T, name); sel = os.path.join(T, name + "-sel.json")
    r = subprocess.run([PY, SHARE, "select", MAN, run, sel], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    rc, out = dnf("fetch", sel, "--store", d)
    assert rc == 0, out
    return d


def md10():
    """dnfetch.exe's run 0:2 and dn_share.py's from the same store: the same bytes (UN-I5)"""
    st = store_of_run("store10")
    a, b = os.path.join(T, "ours-0-2.gguf"), os.path.join(T, "ref-0-2.gguf")
    rc, out = dnf("assemble", MAN, "--run", "0:2", "--out", a, "--store", st)
    rr, ro = ref_run(st, b)
    same = rc == 0 and rr == 0 and open(a, "rb").read() == open(b, "rb").read()
    report("MD10", same, f"ours: {out.strip()[:60]}...; the reference exit {rr}; the same {os.path.getsize(a) if os.path.exists(a) else 0} bytes: {same}")


def md11():
    """refusals, nothing written: a run past K, a run of no units, a unit not in the store, a store file cut short, the
    source's key section changed"""
    st = store_of_run("store11", "0:1")
    o = os.path.join(T, "bad.gguf"); bad = []
    def refused(name, *a):
        rc, out = dnf("assemble", MAN, *a, "--out", o, "--store", st)
        if not (rc == 2 and out.startswith("REFUSED") and not os.path.exists(o)): bad.append("%s: %s" % (name, out.strip()[:80]))
    refused("past K", "--run", "2:4"); refused("no units", "--run", "1:1"); refused("a unit not held", "--run", "0:2")
    u0 = ENT[0]; f0 = os.path.join(st, u0["sha256"][:2], u0["sha256"]); keep = open(f0, "rb").read()
    open(f0, "wb").write(keep[:-10]); refused("cut short", "--run", "0:1"); open(f0, "wb").write(keep)
    kv = ENT["common"]["part"]["kv"]; g2 = bytearray(GG); g2[kv[0] + 3] ^= 1; FILES["model.gguf"] = bytes(g2)
    refused("the key section changed", "--run", "0:1"); FILES["model.gguf"] = GG
    rc, out = dnf("assemble", MAN, "--run", "0:1", "--out", o, "--store", st)
    report("MD11", not bad and rc == 0, "five refused, nothing written" + ("" if not bad else ": " + "; ".join(bad)) + f"; then the good run: exit {rc}")


def md12():
    """the engine: units 0 and 1 fetched, model.assemble 0:2: the reference's bytes, listed as a run; not held refused;
    unit 1 removed: the run and its file gone"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("model.watch")
        early = c.call("model.assemble", {"model": MID, "run": [0, 2]}).get("err", {}).get("code")
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1]})["r"]["job"]; job_done(c, j)
        r = c.call("model.assemble", {"model": MID, "run": [0, 2]}, timeout=60)
        f = r.get("r", {}).get("file", "")
        ref = os.path.join(T, "ref12.gguf"); rr, _ = ref_run(os.path.join(e.data, "store"), ref)
        same = rr == 0 and os.path.exists(f) and open(f, "rb").read() == open(ref, "rb").read() and r["r"]["sha256"] == hashlib.sha256(open(ref, "rb").read()).hexdigest()
        runs = listed(c)[0]["runs"]
        past = c.call("model.assemble", {"model": MID, "run": [1, 3]}).get("err", {}).get("code")
        c.call("model.remove", {"model": MID, "parts": [1]})
        after = listed(c)[0]["runs"]; gone = not os.path.exists(f)
        ok = early == "not_held" and same and runs == [[0, 2]] and past == "not_held" and after == [] and gone
        report("MD12", ok, f"before the fetch: {early}; the run the reference's bytes {same}; runs {runs}; 1:3 without unit 2: {past}; unit 1 removed: runs {after}, the file gone {gone}")
    finally:
        close(e, c, d)


# ---------------------------------------------------------------- the planner (program-spec 48)
MBF = 1048576.0
SZ = {k: ENT[k]["size"] / MBF for k in ENT}
RAM_M = 2816.0   # program-spec 69 (PM-E1): the planner's memory margin with no profile (a member's share + 2.7 GB)


def planner(rp):
    d0 = tempdir("dn-room-"); f = os.path.join(d0, "room.json")
    json.dump({"ram_free_mb": 100000, "card_free_mb": 0, "disk_free_mb": 100000, "card_unified": False}, open(f, "w"))
    e, c, d = engine(rp, "--fake-sensors", f)
    e.room = f
    return e, c, d


def setroom(e, **k):
    # a card of its own unless the case says otherwise: a key the room leaves out keeps the computer's own reading, and
    # every Mac's card shares its memory (MAC-I3), which the planner then counts (P82j: MD13, MD31 and MD35 on the Mac)
    k.setdefault("card_unified", False)
    json.dump(k, open(e.room, "w"))


def md13():
    """the memory decides how many units and where: two units fit the memory ("memory"); every unit on the card ("all");
    nothing fits ("none", limited by the memory)"""
    rp = fresh(); e, c, d = planner(rp)
    try:
        two = RAM_M + (SZ["common"] + SZ[0] + SZ[1]) * 1.1 + 0.001
        setroom(e, ram_free_mb=two, card_free_mb=0, disk_free_mb=100000)
        a = c.call("model.plan", {"model": MID})["r"]
        setroom(e, ram_free_mb=2000, card_free_mb=1024 + (SZ["common"] + SZ[0] + SZ[1] + SZ[2]) * 1.1 + 0.001, disk_free_mb=100000)
        b = c.call("model.plan", {"model": MID})["r"]
        setroom(e, ram_free_mb=1000, card_free_mb=0, disk_free_mb=100000)
        n = c.call("model.plan", {"model": MID})["r"]
        ok = (a["parts"] == [0, 1] and a["on"] == "memory" and a["why"] == "memory" and a["run"] == [0, 2]
              and b["parts"] == [0, 1, 2] and b["on"] == "card" and b["why"] == "all"
              and n["parts"] == [] and n["why"] == "none" and n.get("limit") == "memory" and n["run"] is None)
        report("MD13", ok, f"two in the memory: {a['parts']} on {a['on']}, {a['why']}; on the card: {b['parts']} on {b['on']}, {b['why']}; too little: {n['parts']}, {n['why']} ({n.get('limit')})")
    finally:
        close(e, c, d)


def md14():
    """the disk ceiling decides ("disk"); the run that holds a unit already here is chosen over the first"""
    rp = fresh(); e, c, d = planner(rp)
    try:
        cap = (SZ["common"] + SZ[0] + 0.01) / 1024.0
        a = c.call("model.plan", {"model": MID, "disk_gb": cap})["r"]
        c.call("model.watch")
        j = c.call("model.fetch", {"model": MID, "parts": [2]})["r"]["job"]; job_done(c, j)
        pair = RAM_M + (SZ["common"] + SZ[0] + SZ[1]) * 1.1 + 0.001   # any two units fit, not three
        setroom(e, ram_free_mb=pair, card_free_mb=0, disk_free_mb=100000)
        b = c.call("model.plan", {"model": MID})["r"]
        ok = a["parts"] == [0] and a["why"] == "disk" and b["parts"] == [1, 2] and abs(b["fetch_mb"] - round(SZ[1], 1)) <= 0.1
        report("MD14", ok, f"a ceiling of one unit: {a['parts']}, {a['why']}; unit 2 held, room for two: {b['parts']} (to fetch {b['fetch_mb']} MB)")
    finally:
        close(e, c, d)


def md15():
    """offer.preview answers what model.plan answers with the same setting, and the least that holds one unit; no
    request reached the publisher (PL-I1)"""
    rp = fresh(); e, c, d = planner(rp)
    try:
        reset()
        cap = (SZ["common"] + SZ[0] + SZ[1] + 0.01) / 1024.0
        pv = c.call("offer.preview", {"disk_gb": cap})["r"]
        pl = c.call("model.plan", {"model": MID, "disk_gb": cap})["r"]
        m = pv["models"][0] if pv["models"] else {}
        least = round(SZ["common"] + min(SZ[0], SZ[1], SZ[2]), 1)
        ok = (m.get("parts") == len(pl["parts"]) == 2 and m.get("of") == 3 and m.get("layers") == "1:9" and pv["minimum"]["disk_mb"] == least
              and S["n_req"] == 0 and listed(c)[0]["held"] == [] and listed(c)[0]["job"] is None)
        report("MD15", ok, f"the preview: {m.get('parts')} of {m.get('of')}, layers {m.get('layers')}; the plan {pl['parts']}; the least {pv['minimum']}; requests {S['n_req']}")
    finally:
        close(e, c, d)


# ---------------------------------------------------------------- the place Models (program-spec 49)
def corrupt(e, k):
    f = os.path.join(e.data, "store", ENT[k]["sha256"][:2], ENT[k]["sha256"])
    b = bytearray(open(f, "rb").read()); b[10] ^= 1; open(f, "wb").write(bytes(b))


def md17():
    """model.check: a unit whose store file changed is no longer held (and its runs go); good files kept; the time written"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("model.watch")
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1]})["r"]["job"]; job_done(c, j)
        first = listed(c)[0].get("checked")
        corrupt(e, 1)
        a = c.call("model.check", {"model": MID})["r"]
        b = c.call("model.check", {"model": MID})["r"]
        m = listed(c)[0]
        ok = bool(first) and a["dropped"] == [1] and b["dropped"] == [] and m["held"] == [0] and m["checked"] == b["checked"]
        report("MD17", ok, f"checked at the job's end {bool(first)}; a changed unit 1: dropped {a['dropped']}; again: {b['dropped']}; held {m['held']}")
    finally:
        close(e, c, d)


def md16():
    """the window: Models from the menu; the card's parts and "can hold" from the plan; "Hold 2 parts" followed to held;
    "Check again" with a changed file; "Remove" asks first, then the card is not held"""
    fr = frame("MD16")
    if not fr:
        return
    Shell, wait_js = fr
    rp = fresh(); e, c, d = planner(rp)
    setroom(e, ram_free_mb=RAM_M + (SZ["common"] + SZ[0] + SZ[1]) * 1.1 + 0.001, card_free_mb=0, disk_free_mb=100000)
    s = None
    try:
        s = Shell(e.data, page="main/index.html").start()
        p = s.page
        wait_js(p, "document.readyState === 'complete' && DNE.state === 'up' && !document.getElementById('give').hidden", 15000)
        p.evaluate("document.querySelector('#menu-btn').click()")
        p.evaluate("document.querySelector('#menu [data-place=models]').click()")
        wait_js(p, "!!document.querySelector('#mo-cards [data-act=hold]')", 10000)
        first = p.evaluate("[document.querySelector('#mo-cards .mo-main').textContent, document.querySelector('#mo-cards [data-act=hold]').textContent, document.querySelector('#mo-cards dn-parts').getAttribute('count'), document.getElementById('title').textContent]")
        p.evaluate("document.querySelector('#mo-cards [data-act=hold]').click()")
        wait_js(p, "!!document.querySelector('#mo-cards [data-act=check]')", 30000)
        held = p.evaluate("[document.querySelector('#mo-cards .mo-main').textContent, document.querySelector('#mo-cards dn-parts').getAttribute('on'), !!document.querySelector('#mo-cards .mo-ok')]")
        corrupt(e, 1)
        p.evaluate("document.querySelector('#mo-cards [data-act=check]').click()")
        wait_js(p, "document.querySelector('#mo-cards dn-parts') && document.querySelector('#mo-cards dn-parts').getAttribute('on') === '0'", 10000)
        p.evaluate("document.querySelector('#mo-cards [data-act=ask]').click()")
        asked = p.evaluate("!!document.querySelector('#mo-cards .dn-warn [data-act=remove]')")
        p.evaluate("document.querySelector('#mo-cards [data-act=remove]').click()")
        wait_js(p, "!!document.querySelector('#mo-cards [data-act=hold]')", 10000)
        ok = ("can hold 2" in first[0] and first[1] == "Hold 2 parts" and first[2] == "3" and first[3] == "Models"
              and "holds parts 1 to 2" in held[0] and held[1] == "0,1" and held[2] and asked and listed(c)[0]["held"] == [])
        report("MD16", ok, f"not held: '{first[0]}' with '{first[1]}'; held: '{held[0]}' (lit {held[1]}); checked again after a change: unit 0 left; remove asked first {asked}, then not held")
    finally:
        if s: s.close()
        close(e, c, d)


# ---------------------------------------------------------------- Sharing's dial (program-spec 50)
def md18():
    """the dial: 0 to 3, its mark at 1; at 2 the line says 2 of 3, nothing saved; let go: disk_gb the common entry's and
    the two largest parts' size; the memory for one part: "holds 1 of them now"; Models' "Change how many" lands on it;
    no catalogue: the line, no dial"""
    fr = frame("MD18")
    if not fr:
        return
    Shell, wait_js = fr
    rp = fresh(); e, c, d = planner(rp)
    s = None; notes = []; ok = True
    try:
        s = Shell(e.data, page="main/index.html").start(); p = s.page
        wait_js(p, "document.readyState === 'complete' && DNE.state === 'up' && !document.getElementById('give').hidden && !!document.querySelector('#gauge-card dn-gauge input')", 15000)
        dial = p.evaluate("[document.querySelector('#gauge-card input').max, document.querySelector('#gauge-card dn-gauge').getAttribute('floor')]")
        set_ = "(v) => { const i = document.querySelector('#gauge-card input'); i.value = v; i.dispatchEvent(new Event('input', {bubbles: true})); }"
        p.evaluate(set_, 2)
        wait_js(p, "document.getElementById('gauge-line').textContent.indexOf('Holds 2 of the 3 parts') === 0", 5000)
        before = c.call("offer.get")["r"]["disk_gb"]
        p.evaluate("() => { document.querySelector('#gauge-card input').dispatchEvent(new Event('change', {bubbles: true})); }")
        want = (SZ["common"] + sorted([SZ[0], SZ[1], SZ[2]])[-1] + sorted([SZ[0], SZ[1], SZ[2]])[-2]) / 1024
        saved = wait_for(lambda: (c.call("offer.get")["r"]["disk_gb"] or 0) > 0 and c.call("offer.get")["r"]["disk_gb"], 5)
        g1 = dial == ["3", "1"] and before is None and saved and abs(saved - want) < 1e-6
        ok &= bool(g1); notes.append(f"the dial 0 to {dial[0]}, its mark at {dial[1]}; at 2 nothing saved ({before}); let go: {saved} GB for {want:.9f}")
        setroom(e, ram_free_mb=RAM_M + (SZ["common"] + max(SZ[0], SZ[1])) * 1.1 + 0.001, card_free_mb=0, disk_free_mb=100000)
        p.evaluate(set_, 3)
        wait_js(p, "document.getElementById('gauge-sub').textContent.indexOf('memory holds 1 of them now') >= 0", 5000)
        fewer = p.evaluate("document.getElementById('gauge-line').textContent")
        ok &= "Holds 1 of the 3 parts" in fewer; notes.append(f"the memory for one part: '{fewer}'")
        p.evaluate("DNMain.go('models')")
        wait_js(p, "!!document.querySelector('#mo-cards [data-act=change]')", 10000)
        p.evaluate("document.querySelector('#mo-cards [data-act=change]').click()")
        landed = wait_js(p, "!document.getElementById('give').hidden && document.activeElement === document.querySelector('#gauge-card input')", 5000)
        ok &= bool(landed); notes.append(f"Change how many landed on the dial {bool(landed)}")
    finally:
        if s: s.close()
        close(e, c, d)
    e, c, d = TU.engine_at("0.1.0"); s = None
    try:
        s = Shell(e.data, page="main/index.html").start(); p = s.page
        wait_js(p, "DNE.state === 'up' && !document.getElementById('give').hidden && document.getElementById('gauge-card').textContent.length > 0", 15000)
        empty = p.evaluate("[!!document.querySelector('#gauge-card dn-gauge'), document.getElementById('gauge-card').textContent]")
        # P157b: P138's second pass made words.js's gv.nomodel "You set it here once the network releases its models."
        # (results/p138/review.md); the case still named the first text ("once models come"), so it failed on the text alone
        ok &= empty[0] is False and "once the network releases its models" in empty[1]; notes.append(f"no catalogue: a dial {empty[0]}, '{empty[1][-60:]}'")
    finally:
        if s: s.close()
        close(e, c, d)
    report("MD18", ok, "; ".join(notes))


# ---------------------------------------------------------------- a member on a run held (program-spec 52, part 2)
def member_marks(marks):
    out = []
    for fn in glob.glob(os.path.join(marks, "member-[0-9]*.json")):
        try: out.append(json.load(open(fn, encoding="utf-8")))
        except (OSError, ValueError): pass
    return sorted(out, key=lambda m: m.get("at", 0))


def md19():
    """part 2: a run assembled starts a member on its file, its first layer and its end the units' own; model.remove of
    its unit stops the member while the file is still there, then the file goes and the member is dropped"""
    marks = tempdir("dn-mmarks-")
    p = json.load(open(os.path.join(ROOT, "tools", "release", "profile.json"), encoding="utf-8"))
    p["release"] = "0.1.0"   # the engine here is an installed 0.1.0 (release.txt): a lab profile (0.0.0) is refused (4.4)
    for ch in p["children"]:
        if ch["role"] == "node":
            ch["argv"] = [os.path.join(HERE, "fake_node.py"), "normal", marks, ch["version"]]; ch["start_s"] = 2
        if ch["role"] == "member":
            ch["argv"] = [os.path.join(HERE, "fake_member.py"), "normal", marks, ch["version"]] + ch["argv"]
    bset = bin_set(p)   # the profile and its launcher, signed in the release (IC-I1: no child starts from an unsigned {bin})
    room = os.path.join(marks, "room.json"); json.dump({"ram_free_mb": 100000, "card_free_mb": -1, "disk_free_mb": 100000, "card_unified": False}, open(room, "w"))
    rp = fresh(bset); e, c, d = engine(rp, "--profile", os.path.join(bset, "profile.json"), "--bin", bset, "--fake-sensors", room)
    try:
        c.call("model.watch")
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1]})["r"]["job"]; job_done(c, j)
        f = c.call("model.assemble", {"model": MID, "run": [0, 2]}, timeout=60)["r"]["file"]
        us = listed(c)[0]["units"]
        m = wait_for(lambda: (lambda ms: ms[-1] if ms else None)(member_marks(marks)), 40)
        w = m["words"] if m else []
        words_ok = len(w) == 5 and os.path.samefile(w[1], f) and w[2] == str(us[0]["lo"]) and w[4] == str(us[1]["hi"])
        r = c.call("model.remove", {"model": MID, "parts": [1]}, timeout=40)
        stops = [open(x, encoding="utf-8").read() for x in glob.glob(os.path.join(marks, "member-stop-*.txt"))]
        before = len(stops) == 1 and "file there: yes" in stops[0]
        gone = not os.path.exists(f)
        dropped = wait_for(lambda: not [ch for ch in c.call("state.get")["r"]["children"] if ch["name"].startswith("member-")], 10)
        ok = words_ok and r.get("ok") and before and gone and bool(dropped)
        if not ok:   # the engine's own lines about its children, to read why
            keys = ("PROFILE", "MEMBER", "GUARD", "START", "UP ", "EXIT", "REFUSED", "STOP")
            print("\n".join(l for l in e.log().splitlines() if any(k in l for k in keys))[-3000:])
        report("MD19", bool(ok), f"the member on the run's file, layers {w[2:3]} to {w[4:5]} (the units' {us[0]['lo']} and {us[1]['hi']}): {words_ok}; "
                                 f"the remove {'answered' if r.get('ok') else r}; the member stopped while its file was there: {before}; the file gone: {gone}; dropped: {bool(dropped)}")
    finally:
        close(e, c, d); shutil.rmtree(marks, ignore_errors=True)


def md20():
    """section 54 (units-spec 8c's head entry): a model whose release carries its head: the fetch brings the head's entry
    with the common one; at the job's end its file (dn_share.py assemble --head's bytes, so gguf_part.py's: UN-I7) and its
    layout; askable here; the last unit's removal takes them; only the entries' ranges and the key section asked"""
    gh = make_gguf(31, layers=12, nextn=1); FILES["modelh.gguf"] = gh
    src = os.path.join(T, "modelh.gguf"); open(src, "wb").write(gh)
    lines = ["0 0 64 " + "a" * 32, "1 4 64 " + "b" * 32, "5 8 64 " + "b" * 32, "9 10 64 " + "c" * 32, "units 4 2 2", "1 8 64 " + "d" * 32]
    body = "".join(x + "\n" for x in lines); layout = body + "layout " + hashlib.sha256(body.encode()).hexdigest()[:32] + "\n"
    lay = os.path.join(T, "modelh.layout"); open(lay, "w", newline="\n").write(layout)
    manh = os.path.join(T, "manifest-h.json")
    r = subprocess.run([PY, SHARE, "plan-units", src, "http://127.0.0.1:%d/f/modelh.gguf" % PORT, "4:1:9", manh, "--version", "0.1.0", "--chunk", "4096", "--head", "--layout", lay],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    mh = json.load(open(manh)); mh["model"] = {"name": "Test model with its head", "license_url": "https://example.org/licence", "positions": 4096}; json.dump(mh, open(manh, "w"))
    mid = mh["files"][0]["part"]["template"]["model"]
    rp = TU.Repo(); release_model(rp, 1, manh)
    e, c, d = engine(rp)
    try:
        m0 = [x for x in listed(c) if x["id"] == mid]
        c.call("model.watch"); reset()
        j = c.call("model.fetch", {"model": mid, "parts": [0, 1]})["r"]["job"]
        end = job_done(c, j)
        hf = os.path.join(e.data, "parts", mid + "-head.gguf"); lf = os.path.join(e.data, "parts", mid + ".layout")
        made = wait_for(lambda: os.path.exists(hf) and os.path.exists(lf), 10)
        served = S["served"]
        want = sum(f["size"] for f in mh["files"])
        m = [x for x in listed(c) if x["id"] == mid][0]
        ref = os.path.join(T, "ref-head.gguf")
        rr = subprocess.run([PY, SHARE, "assemble", manh, os.path.join(e.data, "store"), ref, "--head"], capture_output=True, text=True, timeout=120)
        kv = mh["files"][0]["part"]["kv"][1]
        same = bool(made) and rr.returncode == 0 and open(hf, "rb").read() == open(ref, "rb").read()
        lay_ok = bool(made) and open(lf, encoding="utf-8", newline="").read() == layout
        before = m0 and m0[0]["head"] is False and m0[0]["askable"]["mine"] is False
        r2 = c.call("model.remove", {"model": mid, "parts": [0, 1]})
        gone = not os.path.exists(hf) and not os.path.exists(lf)
        ok = (before and end and end["d"]["state"] == "DONE" and m["head"] is True and m["askable"]["mine"] is True and same and lay_ok and served == want + 2 * kv   # the head's assembly and the run 0:2's (program-spec 71) each ask the key section
              and r2.get("ok") and gone)
        report("MD20", ok, f"before: head {m0[0]['head'] if m0 else '?'}, askable {m0[0]['askable']['mine'] if m0 else '?'}; the job {end and end['d']['state']}; head {m['head']}, askable {m['askable']['mine']}; "
               f"the file the reference's {same}; the layout the manifest's {lay_ok}; {served} bytes served for the entries' {want} and twice the key section's {kv}; removed: the head's files gone {gone}")
    finally:
        close(e, c, d)


def head_model(n):
    """MD20's model with its head entry, released and fetched whole: (e, c, d, mid, mh, head file, layout file)"""
    gh = make_gguf(31 + n, layers=12, nextn=1); FILES["modelh%d.gguf" % n] = gh
    src = os.path.join(T, "modelh%d.gguf" % n); open(src, "wb").write(gh)
    lines = ["0 0 64 " + "a" * 32, "1 4 64 " + "b" * 32, "5 8 64 " + "b" * 32, "9 10 64 " + "c" * 32, "units 4 2 2", "1 8 64 " + "d" * 32]
    body = "".join(x + "\n" for x in lines); layout = body + "layout " + hashlib.sha256(body.encode()).hexdigest()[:32] + "\n"
    lay = os.path.join(T, "modelh%d.layout" % n); open(lay, "w", newline="\n").write(layout)
    manh = os.path.join(T, "manifest-h%d.json" % n)
    r = subprocess.run([PY, SHARE, "plan-units", src, "http://127.0.0.1:%d/f/modelh%d.gguf" % (PORT, n), "4:1:9", manh, "--version", "0.1.0", "--chunk", "4096", "--head", "--layout", lay],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    mh = json.load(open(manh)); mh["model"] = {"name": "Test model %d with its head" % n, "license_url": "https://example.org/licence", "positions": 4096}; json.dump(mh, open(manh, "w"))
    mid = mh["files"][0]["part"]["template"]["model"]
    rp = TU.Repo(); release_model(rp, 1, manh)
    e, c, d = engine(rp)
    c.call("model.watch"); reset()
    j = c.call("model.fetch", {"model": mid, "parts": [0, 1]})["r"]["job"]
    job_done(c, j)
    hf = os.path.join(e.data, "parts", mid + "-head.gguf"); lf = os.path.join(e.data, "parts", mid + ".layout")
    wait_for(lambda: os.path.exists(hf) and os.path.exists(lf), 10)
    return e, c, d, mid, mh, hf, lf


def md21():
    """section 63 (MC-E1, E.16 (a)): the head's entry damaged in the store: model.check answers head false, the head's
    file and its layout go, model.list's head false; the units still held"""
    e, c, d, mid, mh, hf, lf = head_model(1)
    try:
        before = [x for x in listed(c) if x["id"] == mid][0]["head"]
        he = [f for f in mh["files"] if (f.get("part") or {}).get("head") == 1][0]
        sf = os.path.join(e.data, "store", he["sha256"][:2], he["sha256"])
        with open(sf, "r+b") as fh:
            b = fh.read(1); fh.seek(0); fh.write(bytes([b[0] ^ 0xFF]))
        r = c.call("model.check", {"model": mid}, timeout=60)
        gone = wait_for(lambda: not os.path.exists(hf) and not os.path.exists(lf), 5)
        m = [x for x in listed(c) if x["id"] == mid][0]
        ok = before is True and r.get("ok") and r["r"].get("head") is False and r["r"]["dropped"] == [] and bool(gone) and m["head"] is False and m["held"] == [0, 1]
        report("MD21", ok, f"head before {before}; the check {r.get('r')}; the head's files gone {bool(gone)}; model.list head {m['head']}, held {m['held']}")
    finally:
        close(e, c, d)


def md22():
    """section 63 (MC-E2, E.15 (e)): a unit of a run a member serves, damaged; model.check drops the run: its member is
    stopped, and the run's file, which the member held open (on Windows the system keeps it then), is gone within 2 s of
    the member's end"""
    marks = tempdir("dn-mmarks-")
    p = json.load(open(os.path.join(ROOT, "tools", "release", "profile.json"), encoding="utf-8"))
    p["release"] = "0.1.0"
    for ch in p["children"]:
        if ch["role"] == "node":
            ch["argv"] = [os.path.join(HERE, "fake_node.py"), "normal", marks, ch["version"]]; ch["start_s"] = 2
        if ch["role"] == "member":
            ch["argv"] = [os.path.join(HERE, "fake_member.py"), "holdfile", marks, ch["version"]] + ch["argv"]
    bset = bin_set(p)   # as MD19's: signed in the release (IC-I1)
    room = os.path.join(marks, "room.json"); json.dump({"ram_free_mb": 100000, "card_free_mb": -1, "disk_free_mb": 100000, "card_unified": False}, open(room, "w"))
    rp = fresh(bset); e, c, d = engine(rp, "--profile", os.path.join(bset, "profile.json"), "--bin", bset, "--fake-sensors", room)
    try:
        c.call("model.watch")
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1]})["r"]["job"]; job_done(c, j)
        f = c.call("model.assemble", {"model": MID, "run": [0, 2]}, timeout=60)["r"]["file"]
        up = wait_for(lambda: member_marks(marks), 40)
        victim = os.path.join(e.data, "store", ENT[1]["sha256"][:2], ENT[1]["sha256"])   # unit 1's entry in the base model's manifest
        with open(victim, "r+b") as fh:
            b = fh.read(1); fh.seek(0); fh.write(bytes([b[0] ^ 0xFF]))
        t0 = mono()
        r = c.call("model.check", {"model": MID}, timeout=60)
        stopped = wait_for(lambda: glob.glob(os.path.join(marks, "member-stop-*.txt")), 15)
        t_stop = mono()
        gone = wait_for(lambda: not os.path.exists(f), 10, 0.1)
        t_gone = mono()
        later = "removed once it is free" in e.log() or not WIN
        ok = bool(up) and r.get("ok") and [x for x in r["r"]["dropped"]] == [1] and bool(stopped) and bool(gone) and (t_gone - t_stop) <= 3.0 and later
        report("MD22", ok, f"the member up {bool(up)}; the check dropped {r.get('r', {}).get('dropped')}; the member stopped {bool(stopped)}; the run's file gone {bool(gone)} "
               f"{t_gone - t_stop:.1f} s after the member's stop ({t_gone - t0:.1f} s after the check); the engine said it waited for its reader: {later}")
    finally:
        close(e, c, d)



def md23():
    """program-spec 69 (PM-E1): the planner's memory margin is a member's own (its share + 2.7 GB): a room that held two
    units at the old 1 GB holds none now; at 2.75 GB above them, two"""
    rp = fresh(); e, c, d = planner(rp)
    try:
        setroom(e, ram_free_mb=1024 + (SZ["common"] + SZ[0] + SZ[1]) * 1.1 + 0.001, card_free_mb=0, disk_free_mb=100000)
        a = c.call("model.plan", {"model": MID})["r"]
        setroom(e, ram_free_mb=RAM_M + (SZ["common"] + SZ[0] + SZ[1]) * 1.1 + 0.001, card_free_mb=0, disk_free_mb=100000)
        b = c.call("model.plan", {"model": MID})["r"]
        ok = a["parts"] == [] and a["why"] == "none" and a.get("limit") == "memory" and b["parts"] == [0, 1] and b["on"] == "memory"
        report("MD23", ok, f"at the old 1 GB: {a['parts']}, {a['why']} ({a.get('limit')}); at 2.75 GB: {b['parts']} on {b['on']}")
    finally:
        close(e, c, d)



# ---------------------------------------------------------------- the runs made after a download (program-spec 71)
def run_file(e, A, B):
    return os.path.join(e.data, "parts", f"{MID}-{A}-{B}.gguf")


def md25():
    """a fetch of units 0 and 1 with runs [[0,2]]: at the job's end the run is made, its file the reference's bytes"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("model.watch")
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1], "runs": [[0, 2]]})["r"]["job"]; job_done(c, j)
        runs = wait_for(lambda: listed(c)[0]["runs"] == [[0, 2]], 10) and listed(c)[0]["runs"]
        f = run_file(e, 0, 2)
        ref = os.path.join(T, "ref25.gguf"); rr, _ = ref_run(os.path.join(e.data, "store"), ref)
        same = rr == 0 and os.path.exists(f) and open(f, "rb").read() == open(ref, "rb").read()
        said = "made the run 0:2" in e.log()
        report("MD25", bool(runs) and same and said, f"runs {runs}; the reference's bytes {same}; said {said}")
    finally:
        close(e, c, d)


def md26():
    """a fetch without runs of units 0, 1 and 2: the run [0,3] (the contiguous span)"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("model.watch")
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1, 2]})["r"]["job"]; job_done(c, j)
        runs = wait_for(lambda: listed(c)[0]["runs"] == [[0, 3]], 10)
        report("MD26", bool(runs) and os.path.exists(run_file(e, 0, 3)), f"runs {listed(c)[0]['runs']}; its file {os.path.exists(run_file(e, 0, 3))}")
    finally:
        close(e, c, d)


def md27():
    """a later fetch with runs [[1,3]]: the run [0,2] leaves its plan and goes with its file, [1,3] is made"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("model.watch")
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1], "runs": [[0, 2]]})["r"]["job"]; job_done(c, j)
        first = wait_for(lambda: listed(c)[0]["runs"] == [[0, 2]], 10)
        j = c.call("model.fetch", {"model": MID, "parts": [2], "runs": [[1, 3]]})["r"]["job"]; job_done(c, j)
        second = wait_for(lambda: listed(c)[0]["runs"] == [[1, 3]], 10)
        gone = wait_for(lambda: not os.path.exists(run_file(e, 0, 2)), 5)
        made = os.path.exists(run_file(e, 1, 3))
        report("MD27", bool(first) and bool(second) and bool(gone) and made,
               f"first [[0,2]]: {bool(first)}; then runs {listed(c)[0]['runs']}; 0:2's file gone {bool(gone)}; 1:3's made {made}")
    finally:
        close(e, c, d)


def md28():
    """an engine started with a want whose run is not made (a stop in the middle): made before any job"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        c.call("model.watch")
        j = c.call("model.fetch", {"model": MID, "parts": [0, 1], "runs": [[0, 2]]})["r"]["job"]; job_done(c, j)
        wait_for(lambda: listed(c)[0]["runs"] == [[0, 2]], 10)
        c.close(); e.quit()
        hp = os.path.join(e.data, "models", "held.json")
        h = json.load(open(hp, encoding="utf-8"))
        h["models"][MID]["runs"] = []
        json.dump(h, open(hp, "w", encoding="utf-8"))
        os.remove(run_file(e, 0, 2))
        e.start(); c = e.chan()
        again = wait_for(lambda: listed(c)[0]["runs"] == [[0, 2]], 20)
        report("MD28", bool(again) and os.path.exists(run_file(e, 0, 2)), f"made again at the start: {bool(again)}; its file {os.path.exists(run_file(e, 0, 2))}")
    finally:
        close(e, c, d)


def md29():
    """a bad `runs` refused bad_request `runs`: past K, a unit neither fetched nor held, 9 units, not a pair"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        bad = []
        for runs in ([[0, 9]], [[0, 3]], [[0, 1, 2]], "x"):
            r = c.call("model.fetch", {"model": MID, "parts": [0, 1], "runs": runs})
            err = r.get("err", {})
            if not (err.get("code") == "bad_request" and (err.get("d") or {}).get("why") == "runs"):
                bad.append((runs, err))
        report("MD29", not bad, "every bad runs refused bad_request runs" if not bad else f"not refused as asked: {bad}")
    finally:
        close(e, c, d)



def lk_on(c, on):
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    return c.call("offer.set", {"load_on_ask": on})


def md24():
    """section 70 (LK-E2): room in memory for a run of two units, a disk for all three: with the switch on the plan keeps
    [2,3] on disk (`disk_runs`, three parts, `all`); off, as before (two parts, no runs on disk)"""
    rp = fresh(); e, c, d = planner(rp)
    try:
        setroom(e, ram_free_mb=RAM_M + (SZ["common"] + SZ[0] + SZ[1]) * 1.1 + 0.001, card_free_mb=0, disk_free_mb=100000)
        lk_on(c, True)
        a = c.call("model.plan", {"model": MID})["r"]
        lk_on(c, False)
        b = c.call("model.plan", {"model": MID})["r"]
        ok = (a["run"] == [0, 2] and a["disk_runs"] == [[2, 3]] and a["parts"] == [0, 1, 2] and a["why"] == "all"
              and abs(a["disk_mb"] - round(SZ["common"] + SZ[0] + SZ[1] + SZ[2], 1)) <= 0.1
              and b["run"] == [0, 2] and b["disk_runs"] == [] and b["parts"] == [0, 1])
        report("MD24", ok, f"on: run {a['run']}, on disk {a['disk_runs']}, parts {a['parts']}, {a['why']}, {a['disk_mb']} MB; off: run {b['run']}, on disk {b['disk_runs']}, parts {b['parts']}")
    finally:
        close(e, c, d)


def md30():
    """section 70 (LK-E4), the window: with the switch on, the Models place says the part kept on disk before and after Hold"""
    fr = frame("MD30")
    if not fr:
        return
    Shell, wait_js = fr
    rp = fresh(); e, c, d = planner(rp)
    setroom(e, ram_free_mb=RAM_M + (SZ["common"] + SZ[0] + SZ[1]) * 1.1 + 0.001, card_free_mb=0, disk_free_mb=100000)
    lk_on(c, True)
    s = None
    shots = os.environ.get("DN_SHOTS") if WIN else None   # MW-I2: the review's pictures are Windows' alone
    try:
        s = Shell(e.data, page="main/index.html").start()
        p = s.page
        wait_js(p, "document.readyState === 'complete' && DNE.state === 'up'", 15000)
        p.evaluate("document.querySelector('#menu-btn').click()")
        p.evaluate("document.querySelector('#menu [data-place=models]').click()")
        wait_js(p, "!!document.querySelector('#mo-cards [data-act=hold]')", 10000)
        first = p.evaluate("[...document.querySelectorAll('#mo-cards .mo-main, #mo-cards .mo-line')].map(x => x.textContent)")
        if shots:
            p.screenshot(path=os.path.join(shots, "md30-plan-en.png"))
        p.evaluate("document.querySelector('#mo-cards [data-act=hold]').click()")
        wait_js(p, "!!document.querySelector('#mo-cards [data-act=check]')", 30000)
        held = p.evaluate("[...document.querySelectorAll('#mo-cards .mo-main, #mo-cards .mo-line')].map(x => x.textContent)")
        runs = wait_for(lambda: listed(c)[0]["runs"], 10)
        p.evaluate("DNMain.look('ar', 'dark')"); p.wait_for_timeout(300)
        if shots:
            p.screenshot(path=os.path.join(shots, "md30-held-ar-dark.png"))
        ar = p.evaluate("[...document.querySelectorAll('#mo-cards .mo-line')].map(x => x.textContent)")
        # P157b: P138 made words.js's mo.disk "It runs {l} at a time. The other {d} wait on its disk ..." (results/p138/
        # review.md), and P156 showed its one part in the plural ("The other 1 wait"): one part waiting is said by the
        # singular key mo.disk1 (models.js asks DNCountKey("mo.disk", d), as mo.big and mo.holdn; the key itself is the
        # manager's words.js change of P157b). This case's plan holds 3 parts and runs 2: one waits
        line = "It runs 2 at a time. The other one waits on its disk until another computer asks for it."
        ok = (any("can hold 3" in x for x in first) and line in first and line in held and sorted(listed(c)[0]["runs"] or []) == [[0, 2], [2, 3]]
              and any("يشغّل 2 منها في كل مرة" in x for x in ar))
        report("MD30", ok, f"before: {first}; held: {held}; runs {runs}; Arabic: {ar}")
    finally:
        if s: s.close()
        close(e, c, d)


def md31():
    """section 74 (MAC-I3): on a card that shares the computer's memory (every Apple chip), a block on the card uses the
    RAM, so the card's room is never more than the RAM's own rule allows: the same room gives all three units on a card
    of its own, and two on a shared one (what the RAM would hold)"""
    rp = fresh(); e, c, d = planner(rp)
    try:
        two = RAM_M + (SZ["common"] + SZ[0] + SZ[1]) * 1.1 + 0.001
        card = 1024 + (SZ["common"] + SZ[0] + SZ[1] + SZ[2]) * 1.1 + 0.001
        setroom(e, ram_free_mb=two, card_free_mb=card, disk_free_mb=100000)
        own = c.call("model.plan", {"model": MID})["r"]
        setroom(e, ram_free_mb=two, card_free_mb=card, disk_free_mb=100000, card_unified=True)
        shared = c.call("model.plan", {"model": MID})["r"]
        ok = (own["parts"] == [0, 1, 2] and own["on"] == "card" and own["why"] == "all"
              and shared["parts"] == [0, 1] and shared["on"] == "card" and shared["why"] == "memory"
              and shared["card_mb"] <= two - RAM_M + 0.1)
        report("MD31", ok, f"a card of its own: {own['parts']} on {own['on']}, {own['why']}; a shared one: {shared['parts']} on {shared['on']}, "
                           f"{shared['why']}, {shared['card_mb']} MB (the RAM's room {round(two - RAM_M, 1)})")
    finally:
        close(e, c, d)


def md32():
    """section 76 (PT): D/parts.txt for mt-node's adviser, one line a unit (MODELHEX LO HI-1 SIZE_MB MANIFEST, directory-spec
    14.6), its first line a comment; not written again while nothing changes"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        p = os.path.join(e.data, "D", "parts.txt")
        # P63's addendum: at the start, before the release's catalogue is read, the file is its comment line alone (right:
        # no part known yet); the units' lines come with the catalogue, within the engine's next 2-second look
        units_in = lambda: os.path.exists(p) and any(x and not x.startswith("#") for x in open(p, encoding="utf-8").read().splitlines())
        got = (wait_for(units_in, 10) and open(p, encoding="utf-8").read()) or (open(p, encoding="utf-8").read() if os.path.exists(p) else "")
        mh = MID[:32].lower(); sha = hashlib.sha256(open(MAN, "rb").read()).hexdigest()
        want = [f"{mh} {lo} {hi - 1} {math.ceil(ENT[k]['size'] / 1048576.0 * 10) / 10:.1f} {sha}" for k, lo, hi in ((0, 1, 5), (1, 5, 9), (2, 9, 10))]
        lines = [x for x in got.splitlines() if x and not x.startswith("#")]
        t0 = os.path.getmtime(p) if os.path.exists(p) else 0
        time.sleep(5)
        same = os.path.exists(p) and os.path.getmtime(p) == t0
        ok = lines == want and same and got.startswith("# DeepNile ")
        report("MD32", ok, f"lines {lines} (wanted {want}); its first line {got.splitlines()[:1]}; not written again {same}")
    finally:
        close(e, c, d)


def md33():
    """section 76 (AD): advice.get gives advice.json's takes as the catalogue's units not held here, by model, with the worst
    need; a take 0, a held unit and a model not in the catalogue are left out; advice.decline hides them until a unit not
    declined comes, or until its time has passed"""
    rp = fresh(); e, c, d = engine(rp)
    try:
        mh = MID[:32].lower()
        D = os.path.join(e.data, "D"); os.makedirs(D, exist_ok=True)

        def advice(*ents):
            es = [{"model": m, "layers": f"{f}:{l + 1}", "first": f, "last": l, "size_mb": 1, "state": st, "take": tk} for m, f, l, st, tk in ents]
            json.dump({"t": time.time(), "share_mb": 0, "entries": es}, open(os.path.join(D, "advice.json"), "w"))

        j = c.call("model.fetch", {"model": MID, "parts": [0]})["r"]["job"]; job_done(c, j)   # unit 0 held here
        advice((mh, 1, 4, "THIN", 1), (mh, 5, 8, "AT_RISK", 1), (mh, 9, 9, "NOT_AVAILABLE", 0), ("ab" * 16, 1, 4, "NOT_AVAILABLE", 1))
        a = c.call("advice.get")["r"]
        c.call("advice.decline")
        b = c.call("advice.get")["r"]
        advice((mh, 5, 8, "AT_RISK", 1), (mh, 9, 9, "NOT_AVAILABLE", 1))   # unit 2 is new
        n = c.call("advice.get")["r"]
        c.call("advice.decline")
        p = os.path.join(e.data, "models", "advice-declined.json")
        dj = json.load(open(p)); dj["until"] = time.time() - 1; json.dump(dj, open(p, "w"))   # its 7 days passed
        x = c.call("advice.get")["r"]
        am = a.get("models", [])
        ok = (len(am) == 1 and am[0]["model"] == MID and am[0]["parts"] == [1] and am[0]["need"] == "AT_RISK" and a.get("declined_until") is None
              and b.get("models") == [] and b.get("declined_until") is not None
              and len(n.get("models", [])) == 1 and n["models"][0]["parts"] == [1, 2] and n["models"][0]["need"] == "NOT_AVAILABLE"
              and len(x.get("models", [])) == 1 and x["models"][0]["parts"] == [1, 2])
        report("MD33", ok, f"first {a}; declined {b}; a new unit {n}; its time passed {x}")
    finally:
        close(e, c, d)


def md34():
    """section 76 (AD): the Sharing card of the parts the network is short of: shown with the adviser's takes, its row the
    model's name and "2 parts, X to download"; "Hold them" fetches exactly those parts, and the card goes; a new part asked
    shows it again, and "Not now" hides it (declined for 7 days)"""
    fr = frame("MD34")
    if not fr:
        return
    Shell, wait_js = fr
    rp = fresh(); e, c, d = engine(rp)
    s = None
    try:
        mh = MID[:32].lower(); D = os.path.join(e.data, "D"); os.makedirs(D, exist_ok=True)

        def advice(*units):
            es = [{"model": mh, "layers": f"{f}:{l + 1}", "first": f, "last": l, "size_mb": 1, "state": "AT_RISK", "take": 1} for f, l in units]
            json.dump({"t": time.time(), "share_mb": 0, "entries": es}, open(os.path.join(D, "advice.json"), "w"))

        advice((1, 4), (5, 8))
        s = Shell(e.data, page="main/index.html").start()
        p = s.page
        wait_js(p, "document.readyState === 'complete' && DNE.state === 'up'", 15000)
        p.evaluate("DNMain.go('share')")
        wait_js(p, "!document.getElementById('advice-card').hidden", 10000)
        row = p.evaluate("[document.querySelector('#advice-rows b').textContent, document.querySelector('#advice-rows small').textContent]")
        mb = (ENT[0]["size"] + ENT[1]["size"]) / 1048576.0
        want_line = "2 parts, %s to download" % ((str(round(mb / 102.4) / 10) + " GB") if mb >= 1024 else (str(max(1, round(mb))) + " MB"))
        if WIN:   # for the founder's review; MW-I2: never a picture of another system's frame in their place
            shots = os.path.join(ROOT, "results", "p63-shots"); os.makedirs(shots, exist_ok=True)
            for lg, th in (("en", "light"), ("ar", "light"), ("en", "dark"), ("ar", "dark")):
                p.evaluate("DNMain.look(%r, %r)" % (lg, th)); p.wait_for_timeout(700)
                p.locator("#give").screenshot(path=os.path.join(shots, "advice-%s-%s.png" % (lg, th)))
        p.evaluate("DNMain.look('en', 'light')"); p.wait_for_timeout(300)
        p.evaluate("document.getElementById('advice-hold').click()")
        held = wait_for(lambda: listed(c)[0]["held"] == [0, 1], 30)
        gone = wait_for(lambda: p.evaluate("document.getElementById('advice-card').hidden"), 10)
        advice((9, 9))   # unit 2: a new part asked
        p.evaluate("document.getElementById('tab-now').click()"); p.evaluate("document.getElementById('tab-give').click()")
        again = wait_for(lambda: not p.evaluate("document.getElementById('advice-card').hidden"), 10)
        p.evaluate("document.getElementById('advice-not').click()")
        hidden = wait_for(lambda: p.evaluate("document.getElementById('advice-card').hidden"), 10)
        declined = os.path.exists(os.path.join(e.data, "models", "advice-declined.json"))
        ok = row == ["Test model", want_line] and bool(held) and bool(gone) and bool(again) and bool(hidden) and declined
        report("MD34", ok, f"the row {row} (wanted {want_line!r}); held after 'Hold them' {bool(held)}, the card gone {bool(gone)}; "
                           f"a new part shows it {bool(again)}; 'Not now' hides it {bool(hidden)}, declined {declined}"
                           + ("" if WIN else "; the pictures: Windows' alone"))
    finally:
        if s:
            s.close()
        close(e, c, d)


def head_model_ask(seed, name, ask):
    """a release's model with its head entry (MD20's way) whose ask_mb is set by hand (dn_share's --ask-mb is round 573's,
    not applied yet): (manifest path, model id)"""
    gh = make_gguf(seed, layers=12, nextn=1); FILES["model%d.gguf" % seed] = gh
    src = os.path.join(T, "model%d.gguf" % seed); open(src, "wb").write(gh)
    lines = ["0 0 64 " + "a" * 32, "1 4 64 " + "b" * 32, "5 8 64 " + "b" * 32, "9 10 64 " + "c" * 32, "units 4 2 2", "1 8 64 " + "d" * 32]
    body = "".join(x + "\n" for x in lines); layout = body + "layout " + hashlib.sha256(body.encode()).hexdigest()[:32] + "\n"
    lay = os.path.join(T, "model%d.layout" % seed); open(lay, "w", newline="\n").write(layout)
    man = os.path.join(T, "manifest-%d.json" % seed)
    r = subprocess.run([PY, SHARE, "plan-units", src, "http://127.0.0.1:%d/f/model%d.gguf" % (PORT, seed), "4:1:9", man, "--version", "0.1.0", "--chunk", "4096", "--head", "--layout", lay],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    mh = json.load(open(man)); mh["model"] = {"name": name, "license_url": "https://example.org/licence", "positions": 4096}
    if ask is not None:
        for f in mh["files"]:
            if f["part"].get("head") == 1:
                f["part"]["ask_mb"] = ask
    json.dump(mh, open(man, "w"))
    return man, mh["files"][0]["part"]["template"]["model"]


def release_models(rp, v, manifests, bset=None):   # release_model's way, with several model-manifest targets in one targets.json
    """bset (P157b, for test_talk.py's catalogue): the release's {bin} too, as release_model's"""
    t, s, ts = (os.path.join(rp.T, x) for x in ("targets.json", "snapshot.json", "timestamp.json"))
    os.makedirs(os.path.join(rp.TG, "models"), exist_ok=True)
    files = []
    for man in manifests:
        name = "test.%s.json" % hashlib.sha256(open(man, "rb").read()).hexdigest()
        files.append("models/" + name + "=" + man)
        shutil.copyfile(man, os.path.join(rp.TG, "models", name))
    rp.rel("targets", "--files", ",".join(files), "--version", "0.1.0", "--pv", "1", "--stage", "1.0", "--kind", "model-manifest", "--out", t, "--meta-version", str(v))
    if bset:
        bin_targets(t, bset, "0.1.0")
    rp.rel("sign", "--file", t, "--key", rp.kp("targets"))
    rp.rel("snapshot", "--targets", t, "--out", s, "--version", str(v)); rp.rel("sign", "--file", s, "--key", rp.kp("snapshot"))
    rp.rel("timestamp", "--snapshot", s, "--out", ts, "--version", str(v), "--days", "1"); rp.rel("sign", "--file", ts, "--key", rp.kp("timestamp"))
    for n, p in (("targets.json", t), ("snapshot.json", s), ("timestamp.json", ts)):
        rp.publish(n, p)


def md35():
    """section 78 (AK): a head entry's ask_mb read; askable while the RAM less the margin, or the card less 1024, holds it;
    a bad ask_mb (0) is treated as askable and said once; a model with no head entry has none and is askable"""
    man_a, id_a = head_model_ask(41, "Ask 3000", 3000)
    man_b, id_b = head_model_ask(42, "Ask bad", 0)
    rp = TU.Repo(); release_models(rp, 1, [man_a, man_b, MAN])
    d0 = tempdir("dn-room-"); room = os.path.join(d0, "room.json")
    json.dump({"ram_free_mb": 10000, "card_free_mb": -1, "disk_free_mb": 100000, "card_unified": False}, open(room, "w"))
    e, c, d = engine(rp, "--fake-sensors", room)
    try:
        def of(mid): return next((x for x in listed(c) if x["id"] == mid), {})
        a1 = of(id_a)
        json.dump({"ram_free_mb": 4000, "card_free_mb": -1, "disk_free_mb": 100000, "card_unified": False}, open(room, "w"))
        a2 = of(id_a)
        json.dump({"ram_free_mb": 4000, "card_free_mb": 5000, "disk_free_mb": 100000, "card_unified": False}, open(room, "w"))
        a3 = of(id_a)
        b = of(id_b); p = of(MID)
        listed(c)   # again: the line is said once a model
        said = e.log().count("no ask_mb in the release: treated as askable (units-spec 8c)")
        ok = (a1.get("ask_mb") == 3000 and a1.get("ask_gb") == 3 and a1.get("can_ask") is True
              and a2.get("can_ask") is False and a3.get("can_ask") is True
              and b.get("ask_mb") is None and b.get("can_ask") is True and said == 1
              and p.get("ask_mb") is None and p.get("can_ask") is True)
        report("MD35", ok, f"ask 3000: 10000 MB free {a1.get('can_ask')}, 4000 {a2.get('can_ask')}, 4000 and a card of 5000 {a3.get('can_ask')} "
                           f"({a1.get('ask_mb')} MB, {a1.get('ask_gb')} GB); a bad one: {b.get('ask_mb')}, {b.get('can_ask')}, said {said} time(s); "
                           f"no head entry: {p.get('ask_mb')}, {p.get('can_ask')}")
    finally:
        close(e, c, d)


def md36():
    """section 78 (AK): the Models page says "You can talk to it from this computer." or "Talking to it from this computer needs 3 GB of unused memory.",
    and nothing for a model without ask_mb"""
    fr = frame("MD36")
    if not fr:
        return
    Shell, wait_js = fr
    man_a, id_a = head_model_ask(43, "Ask 3000 here", 3000)
    rp = TU.Repo(); release_models(rp, 1, [man_a, MAN])
    d0 = tempdir("dn-room-"); room = os.path.join(d0, "room.json")
    json.dump({"ram_free_mb": 4000, "card_free_mb": -1, "disk_free_mb": 100000, "card_unified": False}, open(room, "w"))
    e, c, d = engine(rp, "--fake-sensors", room)
    s = None
    try:
        s = Shell(e.data, page="main/index.html").start()
        pg = s.page
        wait_js(pg, "document.readyState === 'complete' && DNE.state === 'up'", 15000)
        pg.evaluate("DNMain.go('models')")
        wait_js(pg, "document.querySelectorAll('#mo-cards .mo-ask').length >= 1", 10000)
        need = pg.evaluate("[...document.querySelectorAll('#mo-cards .mo-ask')].map(x => x.textContent)")
        n_cards = pg.evaluate("document.querySelectorAll('#mo-cards .mo-main').length")
        json.dump({"ram_free_mb": 10000, "card_free_mb": -1, "disk_free_mb": 100000, "card_unified": False}, open(room, "w"))
        pg.evaluate("DNModels.show()")
        wait_js(pg, "[...document.querySelectorAll('#mo-cards .mo-ask')].some(x => x.textContent.indexOf('can talk to it') >= 0)", 10000)
        can = pg.evaluate("[...document.querySelectorAll('#mo-cards .mo-ask')].map(x => x.textContent)")
        ok = need == ["Talking to it from this computer needs 3 GB of unused memory."] and can == ["You can talk to it from this computer."] and n_cards == 2
        report("MD36", ok, f"with 4000 MB free: {need}; with 10000: {can}; cards {n_cards} (the line on the one with ask_mb alone)")
    finally:
        if s:
            s.close()
        close(e, c, d)


# ---------------------------------------------------------------- sections 160 and 161 (P149): written, not run
def node_engine(rp=None, members=False, mode="normal", manifest=None):
    """an engine whose node is the stand-in (MD22's way): the node's marks folder, the engine, its channel, its data.
    manifest (P157b): the model's manifest released WITH this engine's {bin} as signed targets. A repository made before
    the {bin} (MD42 to MD51 passed `TU.Repo(); release_model(rp, 1, dead_publisher(..))`) names no file of this release:
    the install check waits ("no signed targets name this release", program-spec 97) and no child, the node included,
    ever starts; P156's MD46 to MD51 failed so, the node never up and never asked (their first run anywhere)"""
    marks = tempdir("dn-nmarks-")
    p = json.load(open(os.path.join(ROOT, "tools", "release", "profile.json"), encoding="utf-8"))
    p["release"] = "0.1.0"
    for ch in p["children"]:
        if ch["role"] == "node":
            ch["argv"] = [os.path.join(HERE, "fake_node.py"), mode, marks, ch["version"]]; ch["start_s"] = 2   # mode (MD45): `exit2`, a node that is never up
    bset = bin_set(p)
    room = os.path.join(marks, "room.json"); json.dump({"ram_free_mb": 100000, "card_free_mb": -1, "disk_free_mb": 100000, "card_unified": False}, open(room, "w"))
    if rp is None and manifest:
        rp = TU.Repo(); release_model(rp, 1, manifest, bset=bset)
    rp = rp or fresh(bset)
    e, c, d = engine(rp, "--profile", os.path.join(bset, "profile.json"), "--bin", bset, "--fake-sensors", room)
    return marks, e, c, d


def node_up(marks, timeout=30, c=None):
    """the stand-in node started (its own node-PID.json; P157b: not any .json of the folder, which room.json and
    dial.json matched at once, so the cases went on before the node was there); with c, also the engine's own word that
    the node is up (state.get's mt-node "up"), then the store's door told to it (node-store-PID.txt: the engine's
    g_store_node is up, which the dial (161), the rows (168) and the telling (169) read; 156.1)"""
    ok = wait_for(lambda: glob.glob(os.path.join(marks, "node-[0-9]*.json")), timeout)
    if ok and c is not None:
        ok = wait_for(lambda: any(ch["name"] == "mt-node" and ch["state"] == "up" for ch in c.call("state.get")["r"]["children"]), timeout)
        ok = ok and wait_for(lambda: glob.glob(os.path.join(marks, "node-store-*.txt")), 10)
    return ok


def status_file(e, lines, age=0):
    """the node's own file of the models' states (directory-spec 12.4), written as the node writes it; age: seconds old"""
    dd = os.path.join(e.data, "D"); os.makedirs(dd, exist_ok=True)
    p = os.path.join(dd, "models.status")
    with open(p + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(x if isinstance(x, str) else json.dumps(x) + "\n" for x in lines))
    os.replace(p + ".tmp", p)
    if age:
        t = time.time() - age; os.utime(p, (t, t))


def net_of(c):
    return {m["id"]: (m.get("net"), m.get("net_last")) for m in c.call("model.list")["r"]}


def md40():
    """160.1, 160.2 (MS-I1): the node's file with each state gives model.list's net and net_last; the event model.net at
    a change; an old file and a model with no line give null"""
    marks, e, c, d = node_engine()
    try:
        c.call("model.watch"); node_up(marks)
        h = MID[:32].lower(); seen = {}
        for st, word in (("AVAILABLE", "available"), ("SLOW", "slow"), ("AT_RISK", "at_risk"), ("NOT_AVAILABLE", "not_available"), ("UNKNOWN", "unknown")):
            status_file(e, [{"model": h, "state": st, "since": 1700000000, "last_available": 1700000100 if st == "NOT_AVAILABLE" else 0, "blocks": [[0, 9, 1, 1, 1, 1, 1]]}])
            ev = c.wait_event(lambda m: m.get("ev") == "model.net" and m["d"]["model"] == MID and m["d"]["net"] == word, 10)
            seen[st] = (net_of(c).get(MID), bool(ev))
        good = all(seen[st][1] for st in seen) and seen["SLOW"][0] == ("slow", None) and seen["NOT_AVAILABLE"][0] == ("not_available", 1700000100) and seen["UNKNOWN"][0] == ("unknown", None)
        status_file(e, [{"model": "ab" * 16, "state": "SLOW", "since": 1, "last_available": 0}])
        none_line = wait_for(lambda: net_of(c).get(MID) == (None, None), 10)
        status_file(e, [{"model": h, "state": "SLOW", "since": 1, "last_available": 0}], age=400)
        time.sleep(5)
        old = net_of(c).get(MID)
        log = e.log()
        quiet = h not in log and MID not in log.split("a model's state on the network")[-1]
        report("MD40", good and bool(none_line) and old == (None, None) and quiet,
               f"each state's word and event {seen}; no line for the model: null {bool(none_line)}; a file 400 s old: {old}; no hash in the state's log lines {quiet}")
    finally:
        close(e, c, d)


def md41():
    """160.1: a line that does not read among good ones is skipped alone; of two lines of one model the later counts; the
    65th line is not read"""
    marks, e, c, d = node_engine()
    try:
        node_up(marks); h = MID[:32].lower()
        status_file(e, ["not json\n", {"model": h, "state": "AVAILABLE", "since": 1, "last_available": 1}, {"model": h.upper(), "state": "SLOW"}, {"model": h, "state": "GONE"}, {"model": h, "state": "AT_RISK", "since": 2, "last_available": 0}])
        a = wait_for(lambda: net_of(c).get(MID) == ("at_risk", None), 10)
        status_file(e, [{"model": "%032x" % (i + 1), "state": "SLOW"} for i in range(64)] + [{"model": h, "state": "SLOW"}])
        b = wait_for(lambda: net_of(c).get(MID) == (None, None), 10)
        report("MD41", bool(a) and bool(b), f"a bad line among good ones, the later of two: at_risk {bool(a)}; the model on the 65th line: not read {bool(b)}")
    finally:
        close(e, c, d)


def card_bytes(model_hex32, first, last, door=None, fields=None):
    """a card's bytes as mt-card.h's parse reads them (its structure alone: the node checks the rest before it writes a
    view's file): DNC1 | length u16 | fields (type u8 | length u16 | value) in rising order | 64 bytes of signature"""
    f = {1: b"k" * 32, 3: b"n" * 8 + bytes([5]), 4: bytes(8), 5: bytes(12),
         6: bytes.fromhex(model_hex32) + first.to_bytes(2, "little") + last.to_bytes(2, "little") + bytes(4)}
    if door is not None:
        f[21] = door if isinstance(door, bytes) else door.to_bytes(2, "little")
    f.update(fields or {})
    body = b"".join(bytes([t]) + len(v).to_bytes(2, "little") + v for t, v in sorted(f.items()))
    total = 6 + len(body) + 64
    return b"DNC1" + total.to_bytes(2, "little") + body + b"s" * 64


def cards_put(e, cards):
    dd = os.path.join(e.data, "D", "cards"); os.makedirs(dd, exist_ok=True)
    for name, b in cards.items():
        with open(os.path.join(dd, name), "wb") as fh:
            fh.write(b)


def dials(marks):
    out = []
    for p in glob.glob(os.path.join(marks, "node-dial-*.txt")):
        out += [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
    return sorted(out, key=lambda x: x["mono"])


def dead_publisher(tag, common_alive=False):
    """the manifest with every source dead; common_alive (P157b, MD43): the common part's kept, so that a unit's own
    holders are the ones looked for (a download takes the common part first, and every card of the model holds it: 161.2)"""
    m = json.loads(json.dumps(M))
    for f in m["files"]:
        FILES[f["sha256"]] = entry_bytes(f)
        if common_alive and f["part"].get("common"):
            continue
        f["sources"] = [{"url": "http://127.0.0.1:1/dead/model.gguf", "ranges": f["sources"][0]["ranges"]}]
    p = os.path.join(T, "manifest-%s.json" % tag); json.dump(m, open(p, "w"))
    return p


def unit_layers(c, k):
    u = [x for x in c.call("model.list")["r"] if x["id"] == MID][0]["units"][k]
    return u["lo"], u["hi"]


def md42():
    """161 (PS-I1, PS-I3): the publisher dead and no holder in the manifest; a card of the node's view names the model,
    covers the unit and carries a store door; the stand-in node's `dial ... store` answers the suite's own server: the
    job waits in NEEDS_PEER_YES with its figure before any byte is asked, then ends DONE from the holder"""
    marks, e, c, d = node_engine(manifest=dead_publisher("dial"))   # P157b: released with the {bin} (node_engine)
    try:
        # P157b: no skip for a data folder whose path holds a space (every engtest folder's does, "dn engine ..."): 167
        # (P151) closed 161.3's gap with the quoted dial, so the case runs on every system now (P156: skipped as PASS)
        c.call("model.watch"); node_up(marks, c=c); reset()
        lo, hi = unit_layers(c, 0)
        cards_put(e, {"aa-holder.card": card_bytes(MID[:32].lower(), 0, max(hi, 1), 41001)})
        json.dump({"answer": "ok 127.0.0.1:%d" % PORT}, open(os.path.join(marks, "dial.json"), "w"))
        j = c.call("model.fetch", {"model": MID, "parts": [0]})["r"]["job"]
        w = job_done(c, j, 120)
        asked_before = S["served"]; n_dials = len(dials(marks))
        mb = w and w["d"].get("mb")
        yes = c.call("model.peer_yes", {"job": j, "mb": mb})
        end = job_done(c, j, 120)
        log = e.log()
        quiet = "aa-holder" not in log and ("127.0.0.1:%d" % PORT) not in log
        ok = w and w["d"]["state"] == "NEEDS_PEER_YES" and mb and asked_before == 0 and n_dials >= 1 and yes.get("ok") and end and end["d"]["state"] == "DONE" and end["d"]["source"] == "peer" and quiet
        report("MD42", ok, f"waited {w and w['d']['state']} for {mb} MB after {n_dials} dial(s), nothing taken first {asked_before == 0}; with the yes: {end and end['d']['state']} from {end and end['d']['source']}; "
               f"no card's name and no address in the log {quiet}")
    finally:
        close(e, c, d)


def md43():
    """161.2, 161.3 (PS-I5): cards that are no holder of the file are never dialed (no field 21, port 0, a field of three
    bytes, another model, layers that do not cover the unit, a .card.gone, a file over 1,200 bytes); of six holders four
    are dialed; a node that does not know `store` is asked once and said once"""
    marks, e, c, d = node_engine(manifest=dead_publisher("dial2", common_alive=True))   # P157b: released with the {bin} (node_engine); the common part from its publisher
    try:
        # P157b: no skip (167 closed 161.3's gap); a quoted line's card is read from the node's own cut ("path"), and to a
        # quoted line an older node is one with no quoted form (167.2: its own log line)
        c.call("model.watch"); node_up(marks, c=c); reset()
        h = MID[:32].lower(); lo, hi = unit_layers(c, 1)
        bad = {"b1-nodoor.card": card_bytes(h, 0, hi + 5), "b2-port0.card": card_bytes(h, 0, hi + 5, 0), "b3-three.card": card_bytes(h, 0, hi + 5, b"\x01\x02\x03"),
               "b4-other.card": card_bytes("cd" * 16, 0, hi + 5, 41002), "b5-gone.card.gone": card_bytes(h, 0, hi + 5, 41003), "b6-big.card": card_bytes(h, 0, hi + 5, 41004) + b"x" * 1300}
        if lo > 0:
            bad["b7-before.card"] = card_bytes(h, 0, lo - 1, 41005)
        cards_put(e, bad)
        json.dump({"answer": "err no answer from the member"}, open(os.path.join(marks, "dial.json"), "w"))
        j = c.call("model.fetch", {"model": MID, "parts": [1]})["r"]["job"]
        end1 = job_done(c, j, 120); none = len(dials(marks))
        cards_put(e, {"c%d-holder.card" % i: card_bytes(h, 0, hi + 5, 42000 + i) for i in range(6)})
        j2 = c.call("model.fetch", {"model": MID, "parts": [1]})["r"]["job"]
        end2 = job_done(c, j2, 120)
        named = sorted({os.path.basename((x.get("path") or x["line"].split(" ")[1]).replace("\\", "/")) for x in dials(marks)})
        os.remove(os.path.join(marks, "dial.json"))   # the suite's own mark, outside the lab's tree: an older node from here on
        j3 = c.call("model.fetch", {"model": MID, "parts": [1]})["r"]["job"]
        end3 = job_done(c, j3, 120); after = [x for x in dials(marks) if x["said"].startswith("err a port")]
        said = e.log().count("has no quoted form" if " " in e.data or '"' in e.data else "does not know a store's door")   # 167.2 (P157b)
        ok = none == 0 and end1 and end1["d"]["state"] == "FAILED" and named == ["c0-holder.card", "c1-holder.card", "c2-holder.card", "c3-holder.card"] and end2 and end2["d"]["state"] == "FAILED" and len(after) == 1 and said == 1
        report("MD43", ok, f"seven files that are no holder: {none} dials, the job {end1 and end1['d']['state']}; six holders: dialed {named}; an older node: asked {len(after)} time(s), said {said} time(s)")
    finally:
        close(e, c, d)


def md44():
    """161.6: the first holder answers 404 for the file (it does not hold it), the second holds it: the file comes whole
    from the second, within the owner's yes"""
    marks, e, c, d = node_engine(manifest=dead_publisher("dial3"))   # P157b: released with the {bin} (node_engine)
    empty = Srv(("127.0.0.1", 0), type("H404", (http.server.BaseHTTPRequestHandler,), {"do_GET": lambda s: (s.send_response(404), s.end_headers()), "log_message": lambda s, *a: None}))
    threading.Thread(target=empty.serve_forever, daemon=True).start()
    try:
        # P157b: no skip (167 closed 161.3's gap)
        c.call("model.watch"); node_up(marks, c=c); reset()
        h = MID[:32].lower(); lo, hi = unit_layers(c, 0)
        cards_put(e, {"a1.card": card_bytes(h, 0, hi + 5, 41001), "a2.card": card_bytes(h, 0, hi + 5, 41002)})
        json.dump({"by_name": {"a1.card": "ok 127.0.0.1:%d" % empty.server_address[1], "a2.card": "ok 127.0.0.1:%d" % PORT}}, open(os.path.join(marks, "dial.json"), "w"))
        j = c.call("model.fetch", {"model": MID, "parts": [0]})["r"]["job"]
        w = job_done(c, j, 120); mb = w and w["d"].get("mb")
        c.call("model.peer_yes", {"job": j, "mb": mb})
        end = job_done(c, j, 240)
        ok = w and w["d"]["state"] == "NEEDS_PEER_YES" and end and end["d"]["state"] == "DONE" and end["d"]["source"] == "peer" and store_ok(e, ENT[0])
        report("MD44", ok, f"waited {w and w['d']['state']}; after a holder's 404s: {end and end['d']['state']} from {end and end['d']['source']}; the file whole in the store {bool(store_ok(e, ENT[0]))}")
    finally:
        empty.shutdown(); close(e, c, d)


TESTS = {"MD40": md40, "MD41": md41, "MD42": md42, "MD43": md43, "MD44": md44,
         "MD1": md1, "MD2": md2, "MD3": md3, "MD4": md4, "MD5": md5, "MD6": md6, "MD7": md7, "MD8": md8, "MD9": md9, "MD10": md10, "MD11": md11, "MD12": md12, "MD13": md13, "MD14": md14, "MD15": md15, "MD16": md16, "MD17": md17, "MD18": md18, "MD19": md19, "MD20": md20, "MD21": md21, "MD22": md22, "MD23": md23, "MD24": md24, "MD25": md25, "MD26": md26, "MD27": md27, "MD28": md28, "MD29": md29, "MD30": md30, "MD31": md31, "MD32": md32, "MD33": md33, "MD34": md34, "MD35": md35, "MD36": md36}


def md45():
    """161.6 (round P150, 166.2): the node is down (it leaves at once, every start): a card of the model lies in the
    folder, yet no holder is dialed; the download fails as it does with no holder, with the publisher's reason, and it
    never waits for the owner's yes"""
    marks, e, c, d = node_engine(manifest=dead_publisher("dial4"), mode="exit2")   # P157b: released with the {bin} (node_engine)
    try:
        # P157b: no skip (167 closed 161.3's gap; a node that is down is dialed by no form)
        c.call("model.watch"); reset()
        h = MID[:32].lower()
        cards_put(e, {"a1.card": card_bytes(h, 0, 40, 41001)})
        json.dump({"answer": "ok 127.0.0.1:%d" % PORT}, open(os.path.join(marks, "dial.json"), "w"))
        j = c.call("model.fetch", {"model": MID, "parts": [0]})["r"]["job"]
        end = job_done(c, j, 240)
        st = end and end["d"]["state"]
        ok = st == "FAILED" and not dials(marks) and S["served"] == 0 and end["d"].get("source") != "peer"
        report("MD45", bool(ok), f"the node down: the job ends {st} (expected FAILED), never NEEDS_PEER_YES; dial lines {len(dials(marks))}; bytes served by the holder {S['served']} (161.6)")
    finally:
        close(e, c, d)


TESTS.update({"MD45": md45})


# round P151 (docs/program-spec.md 167 to 169): written, not run. The suite's data folder holds a space in its name, so
# every dial of these cases is the quoted one
def holder_lines(marks):
    out = []
    for p in glob.glob(os.path.join(marks, "node-holders-*.txt")):
        out += [json.loads(x) for x in open(p, encoding="utf-8") if x.strip()]
    return sorted(out, key=lambda x: x["mono"])


def pay_lines(marks, what):
    out = []
    for p in sorted(glob.glob(os.path.join(marks, "node-pay-*.txt"))):
        out += [json.loads(x)["line"] for x in open(p, encoding="utf-8") if x.strip()]
    return [x for x in out if x.startswith("dir pay " + what)]


def dial_script(marks, **k):
    p = os.path.join(marks, "dial.json")
    json.dump(k, open(p + ".w", "w")); os.replace(p + ".w", p)


def peer_fetch(c, unit, timeout=120):
    """a download of one unit from a holder: the wait for the yes, the yes, the end"""
    j = c.call("model.fetch", {"model": MID, "parts": [unit]})["r"]["job"]
    w = job_done(c, j, timeout)
    if w and w["d"]["state"] == "NEEDS_PEER_YES":
        c.call("model.peer_yes", {"job": j, "mb": w["d"].get("mb")})
        return w, job_done(c, j, 240)
    return w, w


def md46():
    """167 (QD-I1, QD-I2): the data folder's path holds a space: the dial line carries the card's path as one quoted
    word, which the node reads back as the same path; the file comes from the holder"""
    marks, e, c, d = node_engine(manifest=dead_publisher("q1"))   # P157b: released with the {bin} (node_engine)
    try:
        c.call("model.watch"); node_up(marks, c=c); reset()
        lo, hi = unit_layers(c, 0)
        cards_put(e, {"aa-holder.card": card_bytes(MID[:32].lower(), 0, max(hi, 1), 41001)})
        dial_script(marks, answer="ok 127.0.0.1:%d" % PORT)
        w, end = peer_fetch(c, 0)
        ds = dials(marks)
        want = os.path.join(e.data, "D", "cards", "aa-holder.card")
        quoted = bool(ds) and all(x["line"].startswith('dial "') and x["line"].endswith('" store') for x in ds)
        same = bool(ds) and all(os.path.normcase(os.path.normpath(x.get("path", ""))) == os.path.normcase(os.path.normpath(want)) for x in ds)
        ok = " " in e.data and quoted and same and end and end["d"]["state"] == "DONE" and end["d"]["source"] == "peer" and "aa-holder" not in e.log()
        report("MD46", bool(ok), f"a space in the data folder's path {' ' in e.data}; {len(ds)} dial(s), each one quoted word {quoted}, read back as the card's path {same}; the job {end and end['d']['state']} from {end and end['d'].get('source')} (167)")
    finally:
        close(e, c, d)


def md47():
    """167.2 (QD-I3): a node with no quoted form answers its older error: no holder is asked, it is said once, and no
    quoted line is sent again in that node's run; the download fails as it does with no holder"""
    marks, e, c, d = node_engine(manifest=dead_publisher("q2"))   # P157b: released with the {bin} (node_engine)
    try:
        c.call("model.watch"); node_up(marks, c=c); reset()
        lo, hi = unit_layers(c, 0)
        cards_put(e, {"a%d.card" % i: card_bytes(MID[:32].lower(), 0, max(hi, 1), 41001 + i) for i in range(3)})
        dial_script(marks, quoted=False, answer="ok 127.0.0.1:%d" % PORT)
        w1, end1 = peer_fetch(c, 0)
        w2, end2 = peer_fetch(c, 0)
        ds = dials(marks)
        said = e.log().count("has no quoted form")
        ok = " " in e.data and len(ds) == 1 and ds[0]["said"].startswith("err ") and said == 1 and end1 and end1["d"]["state"] == "FAILED" and end2 and end2["d"]["state"] == "FAILED" and S["served"] == 0
        report("MD47", bool(ok), f"an older node: {len(ds)} quoted dial(s) over two downloads (expected 1), said {said} time(s); the jobs {end1 and end1['d']['state']}, {end2 and end2['d']['state']}; nothing taken {S['served'] == 0} (167.2)")
    finally:
        close(e, c, d)


def md48():
    """168 (HR-I1 to HR-I3): the node's rows first: a row by its block, then the folder's cards no row names, then a row
    by a part on disk; a row with no card, a row whose card is not in the folder and a row of another form are left; no
    card's name and no key in the log"""
    marks, e, c, d = node_engine(manifest=dead_publisher("h1"))   # P157b: released with the {bin} (node_engine)
    try:
        c.call("model.watch"); node_up(marks, c=c); reset()
        h = MID[:32].lower(); lo, hi = unit_layers(c, 0)
        cards_put(e, {"a%d.card" % i: card_bytes(h, 0, hi + 5, 41001 + i) for i in (1, 2, 3)})
        key = "6b" * 32   # the test cards' key (card_bytes: 32 bytes of 'k'), no device's
        rng = "%d-%d" % (0, hi + 5)
        dial_script(marks, answer="err no answer from the member", holders=[
            {"key": key, "block": "-", "disk": rng, "door": 41001, "card": "a1.card"},
            {"key": key, "block": rng, "disk": "-", "door": 41003, "card": "a3.card"},
            {"key": key, "block": rng, "disk": "-", "door": 41009, "card": "-"},
            {"key": key, "block": rng, "disk": "-", "door": 41008, "card": "not-here.card"},
            {"key": key, "block": rng, "disk": "-", "door": 41007, "card": "../a2.card"},
            {"key": "xyz", "block": rng, "disk": "-", "door": 41006, "card": "a2.card"}])
        w, end = peer_fetch(c, 0)
        order = [os.path.basename(x.get("path", "").replace("\\", "/")) for x in dials(marks)]
        asked = [x["line"] for x in holder_lines(marks)]
        log = e.log()
        quiet = "a1.card" not in log and "a3.card" not in log and key not in log
        ok = asked == ["dir holders " + h] and order == ["a3.card", "a2.card", "a1.card"] and end and end["d"]["state"] == "FAILED" and quiet
        report("MD48", bool(ok), f"asked {asked}; dialed in the order {order} (expected a3, a2, a1); the job {end and end['d']['state']}; no card's name and no key in the log {quiet} (168)")
    finally:
        close(e, c, d)


def md49():
    """168.4 (HR-I4): a node with no `dir holders` is asked once in its run and said once; the cards folder is read as
    before and the file comes from its holder"""
    marks, e, c, d = node_engine(manifest=dead_publisher("h2"))   # P157b: released with the {bin} (node_engine)
    try:
        c.call("model.watch"); node_up(marks, c=c); reset()
        h = MID[:32].lower(); lo, hi = unit_layers(c, 0); lo1, hi1 = unit_layers(c, 1)
        cards_put(e, {"aa-holder.card": card_bytes(h, 0, max(hi, hi1) + 5, 41001)})
        dial_script(marks, answer="ok 127.0.0.1:%d" % PORT)   # no "holders": the `dir` usage line
        w1, end1 = peer_fetch(c, 0)
        w2, end2 = peer_fetch(c, 1)
        asked = holder_lines(marks)
        said = e.log().count("has no line for a model's holders")
        ok = len(asked) == 1 and asked[0]["said"].startswith("bad: ") and said == 1 and end1 and end1["d"]["state"] == "DONE" and end2 and end2["d"]["state"] == "DONE" and end2["d"]["source"] == "peer"
        report("MD49", bool(ok), f"an older node: asked {len(asked)} time(s) over two downloads, said {said} time(s); the jobs {end1 and end1['d']['state']}, {end2 and end2['d']['state']} from the folder's holder (168.4)")
    finally:
        close(e, c, d)


def md50():
    """169 (SD-I1, SD-I3): each chunk of a unit's file that came from a holder and passed its hash is told to the node
    as `dir pay seeded DEVICE MODEL UNIT BYTES`: the holder's key from its card, the model's hash, the unit's number;
    their bytes are the file's; the log holds no key and no figure of them"""
    marks, e, c, d = node_engine(manifest=dead_publisher("s1"))   # P157b: released with the {bin} (node_engine)
    try:
        c.call("model.watch"); node_up(marks, c=c); reset()
        h = MID[:32].lower(); lo, hi = unit_layers(c, 1)
        cards_put(e, {"aa-holder.card": card_bytes(h, 0, hi + 5, 41001)})
        dial_script(marks, answer="ok 127.0.0.1:%d" % PORT)
        json.dump({"seeded": "ok"}, open(os.path.join(marks, "pay.json"), "w"))
        w, end = peer_fetch(c, 1)
        size = len(entry_bytes(ENT[1]))
        lines = wait_for(lambda: (lambda ls: ls if sum(int(x.split(" ")[6]) for x in ls) >= min(size, 1) and ls else None)(pay_lines(marks, "seeded")), 10) or []
        time.sleep(1.0)
        lines = pay_lines(marks, "seeded")
        key = "6b" * 32   # the test card's key, no device's
        form = bool(lines) and all(x.split(" ")[3:6] == [key, h, "1"] for x in lines)
        total = sum(int(x.split(" ")[6]) for x in lines)
        log = e.log()
        ok = end and end["d"]["state"] == "DONE" and end["d"]["source"] == "peer" and form and 0 < total <= size and (len(lines) >= 64 or total == size) and key not in log and log.count("was told to this computer's node") == 1
        report("MD50", bool(ok), f"the job {end and end['d']['state']}; {len(lines)} line(s) told, each the holder's key, the model and unit 1 {form}; their bytes {total} of the file's {size}; said once and no key in the log {key not in log} (169)")
    finally:
        close(e, c, d)


def md51():
    """169.4 (SD-I2, SD-I4): the node's answers never stop a download: a node with no such line is told once and no
    more in its run; a refusal (`own`) is said once and the telling goes on; a node that answers nothing: the file still
    comes whole"""
    out = []
    for name, pay, want_lines, phrase in (("a node with no such line", {}, lambda n: n == 1, "signs no count of a holder's work"),
                                          ("a refusal", {"seeded": "err pay seeded: own"}, lambda n: n >= 1, "left uncounted by this computer's node (own)"),
                                          ("no answer", {"seeded": "silent"}, lambda n: n >= 1, "left uncounted by this computer's node (no answer)")):
        marks, e, c, d = node_engine(manifest=dead_publisher("s2"))   # P157b: released with the {bin} (node_engine)
        try:
            c.call("model.watch"); node_up(marks, c=c); reset()
            h = MID[:32].lower(); lo, hi = unit_layers(c, 0)
            cards_put(e, {"aa-holder.card": card_bytes(h, 0, hi + 5, 41001)})
            dial_script(marks, answer="ok 127.0.0.1:%d" % PORT)
            json.dump(pay, open(os.path.join(marks, "pay.json"), "w"))
            w, end = peer_fetch(c, 0)
            wait_for(lambda: phrase in e.log(), 10)
            # P157b: the stand-in keeps a line after its answer, and its "silent" answer is a 3 s sleep, past the engine's
            # 2 s wait: the line is in its file a second after the engine said "no answer" (P156's run read it before: 0)
            wait_for(lambda: want_lines(len(pay_lines(marks, "seeded"))), 10)
            n = len(pay_lines(marks, "seeded"))
            good = end and end["d"]["state"] == "DONE" and end["d"]["source"] == "peer" and store_ok(e, ENT[0]) and want_lines(n) and e.log().count(phrase) == 1
            out.append((name, bool(good), f"{end and end['d']['state']}, {n} line(s), said {e.log().count(phrase)} time(s)"))
        finally:
            close(e, c, d)
    bad = [f"{n}: {t}" for n, g, t in out if not g]
    report("MD51", not bad, f"{len(out)} answers of the node: {bad or 'each download whole from the holder, each said once'} (169.4)")


TESTS.update({"MD46": md46, "MD47": md47, "MD48": md48, "MD49": md49, "MD50": md50, "MD51": md51})

if __name__ == "__main__":
    try:
        code = run(TESTS, sys.argv)
    finally:
        PUB.shutdown(); shutil.rmtree(T, ignore_errors=True)
    sys.exit(code)
