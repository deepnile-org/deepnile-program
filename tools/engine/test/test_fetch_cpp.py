#!/usr/bin/env python3
"""The program's own downloader (docs/program-spec.md 45; tools/engine/fetch.h) against a local HTTP server, as the
reference's suite runs it (docs/fetch-spec.md 9): DF1-DF11 are FT1-FT11 on dnfetch.exe; DF12 a holder after a dead
publisher (6c, SH-I3); DF13 bad manifests refused before any request (DF-I2); DF14 the reference and dnfetch.exe on the
same manifest, and a download begun by one finished by the other. Nothing from the internet. The network's
tools/fetch (make_manifest.py, dn_fetch.py) are used as they are, never changed.

    python tools/engine/test/test_fetch_cpp.py
"""
import atexit, hashlib, http.server, json, os, shutil, socket, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FETCH = os.path.join(ROOT, "tools", "fetch")
EXE = os.environ.get("DN_FETCH_EXE") or os.path.join(ROOT, "tools", "engine", "out", "dnfetch.exe")
PY = sys.executable
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok)); print("%s %s: %s" % (name, "PASS" if ok else "FAIL", detail), flush=True)


FILES = {}                      # name -> bytes the server gives
S = dict(ranges=True, corrupt=None, corrupt_left=0, drop_every=0, n_req=0, served=0, delay=0.0, redirect=None)


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(s, *a): pass

    def do_GET(s):
        S["n_req"] += 1
        if S["redirect"] and s.path.startswith("/r/"):
            s.send_response(302); s.send_header("Location", S["redirect"] + s.path[2:]); s.end_headers(); return
        name = s.path.split("/")[-1]
        if name not in FILES: s.send_response(404); s.end_headers(); return
        b = FILES[name]; rng = s.headers.get("Range"); a, z = 0, len(b) - 1; code = 200
        if rng and S["ranges"]:
            p = rng.split("=")[1].split("-"); a = int(p[0]); z = min(int(p[1]), len(b) - 1); code = 206
        body = bytearray(b[a:z + 1])
        if S["corrupt"] is not None and S["corrupt_left"] > 0 and a <= S["corrupt"] < z + 1:   # one byte wrong, once
            body[S["corrupt"] - a] ^= 0xFF; S["corrupt_left"] -= 1
        s.send_response(code); s.send_header("Content-Length", str(len(body))); s.send_header("ETag", '"%s"' % hashlib.sha256(b).hexdigest()[:16])
        if code == 206: s.send_header("Content-Range", "bytes %d-%d/%d" % (a, z, len(b)))
        s.end_headers()
        cut = len(body) // 2 if S["drop_every"] and S["n_req"] % S["drop_every"] == 0 else len(body)
        for o in range(0, cut, 65536):
            piece = bytes(body[o:min(o + 65536, cut)])
            try: s.wfile.write(piece)
            except OSError: return
            S["served"] += len(piece)
            if S["delay"]: time.sleep(S["delay"])


class Srv(http.server.ThreadingHTTPServer):
    def handle_error(s, request, client_address): pass   # a client killed in the middle is the test, not an error


servers = []
for host in ("127.0.0.1", "127.0.0.2"):
    try:
        srv = Srv((host, 0), H)
    except OSError:   # macOS's loopback holds 127.0.0.1 alone, and an alias is a change to the Mac's system (P82c)
        if sys.platform != "darwin" or host == "127.0.0.1":
            raise
        servers.append(None); continue
    srv.daemon_threads = True; servers.append(srv)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT1 = servers[0].server_address[1]
PORT2 = servers[1].server_address[1] if servers[1] else 9   # no server on the Mac: DF11's refusal alone runs
BASE = "http://127.0.0.1:%d/f/" % PORT1
T = tempfile.mkdtemp(prefix="dn-dfetch-")
atexit.register(shutil.rmtree, T, True)   # removed at the run's end too, if the run breaks before its try (open item E.13)
MB = 1 << 20


def rnd(n, seed): return b"".join(hashlib.sha256(b"%d-%d" % (seed, i)).digest() for i in range((n + 31) // 32))[:n]


def manifest(name, local, url, ranges="", version="0.1.0", chunk=MB):
    m = os.path.join(T, name + ".json"); args = [PY, os.path.join(FETCH, "make_manifest.py"), version, m, "models/%s=%s=%s" % (name, local, url), "--chunk", str(chunk)]
    if ranges: args += ["--ranges", ranges]
    subprocess.run(args, check=True, capture_output=True); return m


def env(extra=None):
    e = dict(os.environ); e["DN_FETCH_TEST_FAST"] = "1"; e.update(extra or {}); return e


def fetch(m, store, inst, extra=None, cmd="fetch", args=(), ref=False):
    a = [PY, os.path.join(FETCH, "dn_fetch.py")] if ref else [EXE]
    r = subprocess.run(a + [cmd, m, "--store", store, "--install", inst] + ([] if ref else ["--test"]) + list(args), capture_output=True, text=True, env=env(extra), timeout=300)
    return r.returncode, r.stdout


def sha_file(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()


def reset(**k):
    S.update(dict(ranges=True, corrupt=None, corrupt_left=0, drop_every=0, n_req=0, served=0, delay=0.0, redirect=None)); S.update(k)


def put(name, data):
    FILES[name] = data; p = os.path.join(T, "src-" + name); open(p, "wb").write(data); return p


def kill_after(cmd, stp, chunks):
    """start a download, kill it once its state says `chunks` are verified; the chunks it kept"""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env())
    t0 = time.time()
    while time.time() - t0 < 60:
        try:
            if json.load(open(stp))["done"] >= chunks: break
        except (OSError, ValueError, KeyError): pass
        time.sleep(0.05)
    p.kill(); p.wait(); time.sleep(0.3)
    try: return json.load(open(stp))["done"]
    except (OSError, ValueError, KeyError): return 0


try:
    # DF1 (FT1) a whole file
    d1 = rnd(10 * MB + 12345, 1); p1 = put("a.bin", d1); m1 = manifest("a.bin", p1, BASE + "a.bin"); h1 = hashlib.sha256(d1).hexdigest()
    st1, in1 = os.path.join(T, "store1"), os.path.join(T, "inst1"); reset()
    rc, out = fetch(m1, st1, in1)
    check("DF1", rc == 0 and sha_file(os.path.join(in1, "models", "a.bin")) == h1 and S["served"] == len(d1) and "RELEASE 0.1.0" in out, "a whole file verified and installed (%d bytes served for %d)" % (S["served"], len(d1)))
    # DF3 (FT3) the program's folder deleted: from the store, nothing asked
    shutil.rmtree(in1); reset(); rc, out = fetch(m1, st1, in1)
    check("DF3", rc == 0 and S["served"] == 0 and "already in the store" in out and os.path.exists(os.path.join(in1, "models", "a.bin")), "the install folder deleted: from the store, nothing asked")
    # DF10 (FT10, E.1) an installed file that is not its version's: named, taken again from the store
    pa = os.path.join(in1, "models", "a.bin"); b = bytearray(open(pa, "rb").read()); b[5000] ^= 1; os.remove(pa); open(pa, "wb").write(bytes(b)); reset()
    rc, out = fetch(m1, st1, in1, cmd="check")
    check("DF10", rc == 0 and "WRONG models/a.bin" in out and sha_file(pa) == h1 and S["served"] == 0, "a changed installed file named and taken again from the store: " + out.strip().splitlines()[-1][:80])
    # DF2 (FT2) killed at ~40%, resumed: only the missing chunks asked
    st2, in2 = os.path.join(T, "store2"), os.path.join(T, "inst2"); reset(delay=0.004)
    stp2 = os.path.join(st2, h1[:2], h1 + ".state")
    done = kill_after([EXE, "fetch", m1, "--store", st2, "--install", in2, "--test"], stp2, 4)
    reset(); rc, out = fetch(m1, st2, in2); expect = len(d1) - done * MB
    check("DF2", rc == 0 and "RESUME" in out and abs(S["served"] - expect) <= MB and sha_file(os.path.join(in2, "models", "a.bin")) == h1,
          "killed, resumed: %d chunks kept; %d bytes asked again for %d missing" % (done, S["served"], expect))
    # DF4 (FT4) a server without ranges
    st4, in4 = os.path.join(T, "store4"), os.path.join(T, "inst4"); reset(ranges=False); rc, out = fetch(m1, st4, in4)
    check("DF4", rc == 0 and sha_file(os.path.join(in4, "models", "a.bin")) == h1, "a server without ranges: read from the start, verified")
    # DF5 (FT5) one chunk wrong once: only that chunk again
    st5, in5 = os.path.join(T, "store5"), os.path.join(T, "inst5"); reset(corrupt=3 * MB + 77, corrupt_left=1); rc, out = fetch(m1, st5, in5)
    check("DF5", rc == 0 and out.count("RETRY") == 1 and S["served"] == len(d1) + MB and sha_file(os.path.join(in5, "models", "a.bin")) == h1,
          "one chunk wrong once: %d served, %d retries" % (S["served"], out.count("RETRY")))
    # DF6 (FT6) the source replaced: refused, verified chunks kept, nothing wrong kept
    st6, in6 = os.path.join(T, "store6"), os.path.join(T, "inst6"); reset(delay=0.004)
    stp6 = os.path.join(st6, h1[:2], h1 + ".state")
    kept = kill_after([EXE, "fetch", m1, "--store", st6, "--install", in6, "--test"], stp6, 3)
    FILES["a.bin"] = rnd(len(d1), 99); reset(); rc, out = fetch(m1, st6, in6)
    part = os.path.join(st6, h1[:2], h1 + ".part"); pd = open(part, "rb").read() if os.path.exists(part) else b""
    check("DF6", rc == 2 and "REFUSED" in out and not os.path.exists(os.path.join(st6, h1[:2], h1)) and pd == d1[:len(pd)] and len(pd) == kept * MB and kept >= 3,
          "the source replaced: refused, its %d verified chunks kept, nothing wrong kept" % kept)
    FILES["a.bin"] = d1
    # DF7 (FT7) too little disk: refused before any byte
    st7, in7 = os.path.join(T, "store7"), os.path.join(T, "inst7"); reset(); rc, out = fetch(m1, st7, in7, extra={"DN_FETCH_TEST_FREE": str((2 << 30) + (5 << 20))})
    check("DF7", rc == 2 and S["served"] == 0 and "GB free" in out, "too little disk: " + out.strip()[:100])
    # DF8 (FT8) a share of two byte ranges
    d8 = rnd(6 * MB, 8); p8 = put("big.gguf", d8); rg = "100000:2000000,3500000:1500000"
    m8 = manifest("part.bin", p8, BASE + "big.gguf", ranges=rg); want8 = d8[100000:2100000] + d8[3500000:5000000]
    st8, in8 = os.path.join(T, "store8"), os.path.join(T, "inst8"); reset(); rc, out = fetch(m8, st8, in8)
    check("DF8", rc == 0 and open(os.path.join(in8, "models", "part.bin"), "rb").read() == want8 and S["served"] == len(want8), "a share of two byte ranges: only its bytes asked (%d served)" % S["served"])
    # DF9 (FT9) the connection dropped in the middle again and again
    st9, in9 = os.path.join(T, "store9"), os.path.join(T, "inst9"); reset(drop_every=3); rc, out = fetch(m1, st9, in9)
    check("DF9", rc == 0 and sha_file(os.path.join(in9, "models", "a.bin")) == h1, "every third answer cut in half: it finishes (%d retries)" % out.count("RETRY"))
    # DF11 (FT11) a redirect to another host: refused; to a host the manifest allows: taken
    mr = manifest("a.bin", p1, "http://127.0.0.1:%d/r/a.bin" % PORT1)
    st11, in11 = os.path.join(T, "store11"), os.path.join(T, "inst11"); reset(redirect="http://127.0.0.2:%d/f" % PORT2); rc, out = fetch(mr, st11, in11)
    ok1 = rc == 2 and "elsewhere" in out and S["served"] == 0
    if servers[1]:
        ma = manifest("a.bin", p1, "http://127.0.0.1:%d/r/a.bin;allow=127.0.0.2" % PORT1); reset(redirect="http://127.0.0.2:%d/f" % PORT2); rc, out = fetch(ma, st11, in11)
        check("DF11", ok1 and rc == 0 and sha_file(os.path.join(in11, "models", "a.bin")) == h1, "a redirect to a host the manifest does not name refused %s; to one it allows taken %s" % (ok1, rc == 0))
    else:   # macOS (P82c): the refusal half alone, under its own name; the other half said not run
        check("DF11a", ok1, "a redirect to a host the manifest does not name refused %s" % ok1)
        print("DF11b NOT RUN: a redirect to a host the manifest allows needs a server on 127.0.0.2, which macOS's loopback does not hold")
    # DF12 (6c, SH-I3) a share whose publisher is dead: a holder only within the owner's yes
    m12 = json.load(open(m8)); e12 = m12["files"][0]; FILES[e12["sha256"]] = want8
    e12["sources"] = [{"url": "http://127.0.0.1:1/dead/big.gguf", "ranges": e12["sources"][0]["ranges"]},
                      {"url": "http://127.0.0.1:%d/p/%s" % (PORT1, e12["sha256"]), "peer": "ab" * 32}]
    mp = os.path.join(T, "peer.json"); json.dump(m12, open(mp, "w"))
    st12, in12 = os.path.join(T, "store12"), os.path.join(T, "inst12"); reset()
    rc, out = fetch(mp, st12, in12)
    no = rc == 2 and "needs your yes" in out and S["served"] == 0
    reset(); rc, out = fetch(mp, st12, in12, args=["--yes-mb", "4"])
    yes = rc == 0 and "PEER" in out and open(os.path.join(in12, "models", "part.bin"), "rb").read() == want8
    check("DF12", no and yes, "the publisher dead: without the yes refused before a byte %s; with --yes-mb 4 from the holder %s" % (no, yes))
    # DF13 (DF-I2) bad manifests: refused before any request
    good = json.load(open(m1)); bad = []
    def variant(name, f):
        m = json.loads(json.dumps(good)); f(m["files"][0]); p = os.path.join(T, "bad-%s.json" % name); json.dump(m, open(p, "w")); return name, p
    cases = [variant("dotdot", lambda e: e.update(path="../evil.dll")),
             variant("drive", lambda e: e.update(path="C:/Windows/evil.dll")),
             variant("shorthash", lambda e: e.update(sha256=e["sha256"][:60])),
             variant("chunks", lambda e: e["chunks"].pop()),
             variant("ranges", lambda e: e["sources"][0].update(ranges=[[0, 5]])),
             variant("http-far", lambda e: e["sources"][0].update(url="http://example.com/a.bin")),
             variant("zero-chunk", lambda e: e.update(chunk=0))]
    for name, p in cases:
        reset(); rc, out = fetch(p, os.path.join(T, "store13"), os.path.join(T, "inst13"))
        if not (rc == 2 and out.startswith("REFUSED: the manifest") and S["n_req"] == 0): bad.append("%s: %s" % (name, out.strip()[:90]))
    check("DF13", not bad and not os.path.exists(os.path.join(T, "evil.dll")), "%d bad manifests, each refused before any request%s" % (len(cases), "" if not bad else ": " + "; ".join(bad)))
    # DF14 the reference and dnfetch.exe: the same store file, the same bytes asked; a download begun by one, ended by the other
    sa, sb = os.path.join(T, "storeA"), os.path.join(T, "storeB")
    reset(); rca, outa = fetch(m8, sa, os.path.join(T, "instA"), ref=True); served_a = S["served"]
    reset(); rcb, outb = fetch(m8, sb, os.path.join(T, "instB")); served_b = S["served"]
    sh8 = json.load(open(m8))["files"][0]["sha256"]
    same = rca == 0 and rcb == 0 and open(os.path.join(sa, sh8[:2], sh8), "rb").read() == open(os.path.join(sb, sh8[:2], sh8), "rb").read() and served_a == served_b
    sc, sd = os.path.join(T, "storeC"), os.path.join(T, "storeD")
    reset(delay=0.004)
    k1 = kill_after([PY, os.path.join(FETCH, "dn_fetch.py"), "fetch", m1, "--store", sc, "--install", os.path.join(T, "instC")], os.path.join(sc, h1[:2], h1 + ".state"), 3)
    reset(); rc1, o1 = fetch(m1, sc, os.path.join(T, "instC")); x1 = rc1 == 0 and "RESUME" in o1 and abs(S["served"] - (len(d1) - k1 * MB)) <= MB
    reset(delay=0.004)
    k2 = kill_after([EXE, "fetch", m1, "--store", sd, "--install", os.path.join(T, "instD"), "--test"], os.path.join(sd, h1[:2], h1 + ".state"), 3)
    reset(); rc2, o2 = fetch(m1, sd, os.path.join(T, "instD"), ref=True); x2 = rc2 == 0 and "RESUME" in o2 and abs(S["served"] - (len(d1) - k2 * MB)) <= MB
    check("DF14", same and x1 and x2, "the same store file and %d = %d bytes asked: %s; begun by the reference, ended here: %s; begun here, ended by the reference: %s" % (served_a, served_b, same, x1, x2))
    # DF15-DF18 (program-spec 147, round P146): dnfetch's `serve`, the engine's own door over a store (fetch-spec 6c)
    def http(port, head, hold=False):
        s = socket.create_connection(("127.0.0.1", port), timeout=20); s.sendall(head)
        if hold: return s
        data = b""
        try:
            while True:
                b = s.recv(65536)
                if not b: break
                data += b
        except OSError: pass
        s.close(); h, _, body = data.partition(b"\r\n\r\n"); return h.decode("latin-1"), body
    def req(port, path, rng=None, method="GET"):
        return http(port, ("%s %s HTTP/1.0\r\n%s\r\n" % (method, path, "Range: %s\r\n" % rng if rng else "")).encode())
    def serve(store, *more):
        p = subprocess.Popen([EXE, "serve", "--store", store, "--port", "0"] + list(more), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env())
        line = p.stdout.readline().strip()
        return p, (int(line.rsplit(":", 1)[1]) if line.startswith("SERVE ") else 0), line
    file8 = open(os.path.join(sb, sh8[:2], sh8), "rb").read(); n8 = len(file8)
    open(os.path.join(sb, sh8[:2], sh8 + ".part"), "wb").write(b"half a file")   # a download under way beside it: never served
    open(os.path.join(T, "outside.txt"), "wb").write(b"outside the store")
    sp, sport, sline = serve(sb)
    try:
        h, body = req(sport, "/" + sh8)
        whole = h.startswith("HTTP/1.0 200") and ("Content-Length: %d" % n8) in h and ('ETag: "%s"' % sh8[:16]) in h and body == file8
        h, body = req(sport, "/" + sh8, "bytes=5-9"); part = h.startswith("HTTP/1.0 206") and ("Content-Range: bytes 5-9/%d" % n8) in h and body == file8[5:10]
        h, body = req(sport, "/" + sh8, "bytes=%d-%d" % (n8 - 3, n8 + 50)); cut = h.startswith("HTTP/1.0 206") and body == file8[-3:]
        h, body = req(sport, "/" + sh8, "bytes=%d-" % (n8 - 7)); opened = h.startswith("HTTP/1.0 206") and body == file8[-7:]
        past = [req(sport, "/" + sh8, r)[0][:12] for r in ("bytes=%d-%d" % (n8, n8 + 5), "bytes=9-5", "bytes=-3", "bytes=0-1,4-5", "lines=0-1")]
        check("DF15", sline == "SERVE %s on 127.0.0.1:%d" % (sb, sport) and whole and part and cut and opened and all(x == "HTTP/1.0 416" for x in past),
              "the reference's line %s; a whole file with its length and ETag %s; a range %s; a range cut at the end %s; an open range %s; five ranges answered 416: %s" % (sline.startswith("SERVE "), whole, part, cut, opened, past))
        outside = ["/", "/../outside.txt", "/..%2foutside.txt", "/" + sh8 + ".part", "/" + sh8.upper(), "/" + sh8[:2] + "/" + sh8, "//" + sh8, "/" + sh8 + "?x=1", "/" + sh8[:63], "/" + "0" * 64]
        got = [(req(sport, p)[0][:12], len(req(sport, p)[1])) for p in outside]
        h, body = req(sport, "/" + sh8, method="HEAD"); head = h.startswith("HTTP/1.0 200") and ("Content-Length: %d" % n8) in h and body == b""
        post = req(sport, "/" + sh8, method="POST")[0][:12]
        long_ = http(sport, b"GET /" + sh8.encode() + b" HTTP/1.0\r\nX: " + b"a" * 9000 + b"\r\n\r\n")[0][:12]
        check("DF16", all(g == ("HTTP/1.0 404", 0) for g in got) and head and post == "HTTP/1.0 400" and long_ == "HTTP/1.0 400",
              "%d paths that are not a hash of the store, each 404 with no body: %s; HEAD the headers alone %s; POST %s; a head past 8 KB %s (SV-I1)" % (len(outside), all(g == ("HTTP/1.0 404", 0) for g in got), head, post, long_))
        # four requests whose heads are not finished hold the four places; a fifth is told 503; a place freed serves again
        held = [http(sport, b"GET /" + sh8.encode() + b" HTTP/1.0\r\n", hold=True) for _ in range(4)]
        time.sleep(0.5); fifth = req(sport, "/" + sh8)[0][:12]
        for s in held: s.close()
        time.sleep(1.0); after = req(sport, "/" + sh8)[0][:12]
        check("DF17", fifth == "HTTP/1.0 503" and after == "HTTP/1.0 200", "a fifth request while four are being answered: %s; after they ended: %s (SV-I4)" % (fifth, after))
        # the program's own downloader takes the file from the door as a holder, after a dead publisher, with the owner's yes (SH-I3)
        m18 = json.load(open(m8)); e18 = m18["files"][0]
        e18["sources"] = [{"url": "http://127.0.0.1:1/dead/big.gguf", "ranges": e18["sources"][0]["ranges"]}, {"url": "http://127.0.0.1:%d/%s" % (sport, sh8), "peer": "ab" * 32}]
        mp18 = os.path.join(T, "door.json"); json.dump(m18, open(mp18, "w"))
        st18, in18 = os.path.join(T, "store18"), os.path.join(T, "inst18"); reset()
        rc, out = fetch(mp18, st18, in18, args=["--yes-mb", "4"])
        check("DF18", rc == 0 and "PEER" in out and open(os.path.join(st18, sh8[:2], sh8), "rb").read() == file8 and S["served"] == 0,
              "dnfetch fetched the file from dnfetch's door as a holder: exit %d, the store's file the same bytes, nothing from the suite's own server %s" % (rc, S["served"] == 0))
        # program-spec 161 (P149; written, not run): no holder in the manifest; one given as the engine's dial would give it
        # (--peer-host): nothing without it; with it the file comes from the door, within the yes alone (SH-I3, PS-I3)
        m19 = json.load(open(m8)); e19 = m19["files"][0]
        e19["sources"] = [{"url": "http://127.0.0.1:1/dead/big.gguf", "ranges": e19["sources"][0]["ranges"]}]
        mp19 = os.path.join(T, "dial.json"); json.dump(m19, open(mp19, "w"))
        st19, in19 = os.path.join(T, "store19"), os.path.join(T, "inst19"); reset()
        rc_a, out_a = fetch(mp19, st19, in19, args=["--yes-mb", "4"])
        rc_b, out_b = fetch(mp19, st19, in19, args=["--peer-host", "127.0.0.1:%d" % sport])
        rc_c, out_c = fetch(mp19, st19, in19, args=["--peer-host", "127.0.0.1:%d" % sport, "--peer-dialed", "127.0.0.1", "--yes-mb", "4"])
        f19 = os.path.join(st19, sh8[:2], sh8)
        check("DF19", rc_a != 0 and rc_b != 0 and "PEER" not in out_a and rc_c == 0 and "PEER" in out_c and os.path.exists(f19) and open(f19, "rb").read() == file8 and S["served"] == 0,
              "no holder given: exit %d; a holder and no yes: exit %d; a holder and the yes: exit %d, the store's file the same bytes %s, nothing from the suite's own server %s"
              % (rc_a, rc_b, rc_c, os.path.exists(f19) and open(f19, "rb").read() == file8, S["served"] == 0))
        # program-spec 169 (P151; written, not run): each chunk that came from a dialed holder and passed its hash is said
        # once (dnfetch's PIECE line, the engine's `piece` hook); their bytes are the file's; a file that came from the
        # publisher says none (SD-I1)
        st20, in20 = os.path.join(T, "store20"), os.path.join(T, "inst20"); reset()
        rc20, out20 = fetch(mp19, st20, in20, args=["--peer-host", "127.0.0.1:%d" % sport, "--peer-dialed", "127.0.0.1", "--yes-mb", "4"])
        pieces = [int(x.split(" ")[1]) for x in out20.splitlines() if x.startswith("PIECE ")]
        st20b, in20b = os.path.join(T, "store20b"), os.path.join(T, "inst20b"); reset()
        rc20b, out20b = fetch(m8, st20b, in20b)
        check("DF20", rc20 == 0 and len(pieces) >= 1 and sum(pieces) == len(file8) and rc20b == 0 and "PIECE " not in out20b,
              "from a dialed holder: exit %d, %d piece(s) said, their bytes %d of the file's %d; from the publisher: exit %d, a piece said %s"
              % (rc20, len(pieces), sum(pieces), len(file8), rc20b, "PIECE " in out20b))
    finally:
        sp.kill(); sp.wait()
finally:
    for s in servers:
        if s: s.shutdown()   # None: the Mac's missing 127.0.0.2 (P82c)
    shutil.rmtree(T, ignore_errors=True)
print("== %d of %d pass" % (sum(RES), len(RES)))
sys.exit(0 if RES and all(RES) else 1)
