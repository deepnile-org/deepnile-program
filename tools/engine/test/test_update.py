#!/usr/bin/env python3
"""The program's own TUF client (docs/program-spec.md 42; round P20): tufclient.exe, the engine's tuf.h on the command
line, against releases made by tools\\release\\dn_release.py with test keys in a temporary folder OUTSIDE the repository
(UT-I6), served from this computer's loopback. Each case runs through the reference too (tools\\fetch\\dn_update.py on
python-tuf's ngclient) and the two must agree, besides each being right. Runs with tools\\release\\.venv's Python (it has
python-tuf); lab only for now (the program's GitHub copy carries neither the release tool nor python-tuf).
  tools\\release\\.venv\\Scripts\\python.exe tools\\engine\\test\\test_update.py [UP2 ...]
UP1 a signed release: verified and fetched, its bytes the signed ones; UP2 targets signed by a key not in the role:
refused; UP3 an expired timestamp: refused; UP4 a timestamp older than the trusted one: refused (rollback); UP5 a root
rotated (v2 taken); UP6 a root v3 signed by one root key of three: refused (threshold); UP7 a target whose bytes changed:
refused (F1); UP8 a halted version: not taken; UP9 a cohort outside stage 0.01 waits, one inside takes it; UP10 the public
log: in it taken, not in it refused, gone refused, none taken but refused with --require-log, a fork heard refused; UP11 a
version older than installed: refused; UP12 the first mirror silent, the second used; UP13 the reader's refusals and
RFC 9162's proofs (tufclient selftest), and the canonical form byte for byte securesystemslib's on every metadata file.
UP24 (P34) a silent first mirror asked once, the rest from the one that answered, and the next refresh starting there;
UP25 (P34) the client's limits (5 s to reach, 15 s to talk).
UP29 (P102, program-spec 103, E.19 (f)) a first mirror whose connect hangs (a listener's full queue: the kernel drops
the connect): the first refresh STAGED within the engine's bound (under 30 s), its time recorded; the next refresh
under 5 s, asking it nothing; NOT RUN where the fixture's own proof (a connect neither refused nor accepted in 2 s)
fails."""
import http.server, json, os, secrets, shutil, socket, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "fetch"))
sys.path.insert(0, HERE)
from engtest import MAC, WIN, report, run, tempdir   # noqa: E402

NOWIN = {} if not WIN else {"creationflags": 0x08000000}   # no window on Windows; Linux has no such flag (M5b)
import dn_update   # noqa: E402  (the reference's cohort)
PY = sys.executable
REL = os.path.join(REPO, "tools", "release", "dn_release.py")
UPD = os.path.join(REPO, "tools", "fetch", "dn_update.py")
TUFC = os.environ.get("DN_TUFCLIENT") or os.path.join(REPO, "tools", "engine", "out", "tufclient.exe")
ENV = dict(os.environ); ENV["DN_RELEASE_PASS"] = "a test passphrase, never a real one"


def prog(v="0.1.1"):
    """the release's program file for this system: 42.1's MSI, Linux's one file (program-spec 91.1, round P80), or the
    Mac's disk image (93.1, round P85)"""
    return "windows/DeepNile-%s.msi" % v if WIN else "macos/DeepNile-%s-arm64.dmg" % v if MAC else "linux/DeepNile-%s-x86_64.run" % v


EXT = ".msi" if WIN else "-arm64.dmg" if MAC else "-x86_64.run"   # the end of its name in the engine's store (os.h's release_form)


class Repo:
    """test keys, a mirror folder served on the loopback, and the release commands, all in one temporary folder"""

    def __init__(self):
        self.T = tempdir("dn-tufc-")   # removed at the run's end too, if it is never closed (E.13)
        assert not os.path.abspath(self.T).lower().startswith(REPO.lower())
        self.K = os.path.join(self.T, "keys"); self.M = os.path.join(self.T, "mirror"); self.TG = os.path.join(self.M, "targets")
        os.makedirs(self.TG)
        M = self.M
        self.shift = 0   # seconds the mirror's Date header is moved by (UP22)
        R = self

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(s, *a, **k): super().__init__(*a, directory=M, **k)
            def log_message(s, *a): pass
            def date_time_string(s, timestamp=None):
                import email.utils, time
                return email.utils.formatdate((timestamp or time.time()) + R.shift, usegmt=True)
            def translate_path(s, path):   # the engine asks <mirror>metadata/<file>: the same files
                if path.startswith("/metadata/"):
                    path = path[len("/metadata"):]
                return super().translate_path(path)
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        for n in ("root1", "root2", "root3", "root4", "targets", "snapshot", "timestamp", "other"):
            self.rel("keygen", "--out", self.K, "--name", n)
        self.root = os.path.join(self.T, "root-v1.json")
        self.rel("root-new", "--root", ",".join(self.pp(n) for n in ("root1", "root2", "root3")), "--targets", self.pp("targets"),
                 "--snapshot", self.pp("snapshot"), "--timestamp", self.pp("timestamp"), "--out", self.root)
        self.rel("sign", "--file", self.root, "--key", self.kp("root1")); self.rel("sign", "--file", self.root, "--key", self.kp("root2"), "--append")
        self.payload = os.path.join(self.T, "DeepNile-0.1.1.msi")
        open(self.payload, "wb").write(b"a test payload standing for an MSI, not a program" * 200)
        shutil.copyfile(self.payload, os.path.join(self.TG, "DeepNile-0.1.1.msi"))
        self.publish("1.root.json", self.root)
        self.log = os.path.join(self.T, "log.json")
        self.n = 0

    def rel(self, *a):
        r = subprocess.run([PY, REL] + list(a), capture_output=True, text=True, env=ENV)
        assert r.returncode == 0 or a[0] == "keygen" and "exists" in r.stdout + r.stderr, (a, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def kp(self, n): return os.path.join(self.K, n + ".key")
    def pp(self, n): return os.path.join(self.K, n + ".pub.json")
    def publish(self, name, src): shutil.copyfile(src, os.path.join(self.M, name))
    @property
    def url(self): return "http://127.0.0.1:%d/" % self.port

    def release(self, v, tkey="targets", ts_days="1", ver="0.1.1", stage="1.0", tsver=None, logged=None, in_log=True, path="DeepNile-0.1.1.msi", payload=None):
        """targets, snapshot and timestamp v (tsver for the timestamp), signed; logged: with the public log's head"""
        t, s, ts = (os.path.join(self.T, x) for x in ("targets.json", "snapshot.json", "timestamp.json"))
        src = payload or self.payload
        if path != "DeepNile-0.1.1.msi" or payload:
            os.makedirs(os.path.dirname(os.path.join(self.TG, path)), exist_ok=True); shutil.copyfile(src, os.path.join(self.TG, path))
        self.rel("targets", "--files", path + "=" + src, "--version", ver, "--pv", "1", "--stage", stage, "--kind", "program", "--out", t, "--meta-version", str(v))
        self.rel("sign", "--file", t, "--key", self.kp(tkey))
        if logged and in_log:
            self.rel("log-append", "--log", self.log, "--targets", t)
        self.rel("snapshot", "--targets", t, "--out", s, "--version", str(v)); self.rel("sign", "--file", s, "--key", self.kp("snapshot"))
        self.rel("timestamp", "--snapshot", s, "--out", ts, "--version", str(tsver or v), "--days", ts_days, *(["--log", self.log] if logged else []))
        self.rel("sign", "--file", ts, "--key", self.kp("timestamp"))
        for n, p in (("targets.json", t), ("snapshot.json", s), ("timestamp.json", ts)):
            self.publish(n, p)
        if logged and in_log:
            os.makedirs(os.path.join(self.M, "log"), exist_ok=True)
            size = len(json.load(open(self.log))["leaves"])
            self.rel("log-inclusion", "--log", self.log, "--targets", t, "--out", os.path.join(self.M, "log", "inclusion-%d.json" % size))
        return t

    def device(self, name):
        """two metadata folders with the shipped root v1: one for tufclient, one for the reference"""
        out = []
        for who in ("ours", "ref"):
            d = os.path.join(self.T, "dev-%s-%s" % (name, who)); os.makedirs(d)
            shutil.copyfile(self.root, os.path.join(d, "root.json")); out.append(d)
        return out

    def ours(self, d, *extra, mirrors=None):
        mirrors = mirrors or [self.url]
        args = [TUFC, "update", "--metadata-dir", d, "--store", d + "-store"]
        for m in mirrors:
            args += ["--mirror", m, "--targets-url", m + "targets/"]
        r = subprocess.run(args + list(extra), capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def ref(self, d, *extra):
        r = subprocess.run([PY, UPD, "--metadata-dir", d, "--mirror", self.url, "--targets-url", self.url + "targets/", "--store", d + "-store"] + list(extra),
                           capture_output=True, text=True, env=ENV, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def both(self, name, *extra):
        a, b = self.device(name)
        (ra, oa), (rb, ob) = self.ours(a, *extra), self.ref(b, *extra)
        return ra, oa, rb, ob, a, b

    def close(self):
        self.srv.shutdown(); shutil.rmtree(self.T, ignore_errors=True)   # its own temporary folder and test keys, outside the repository


class Gate:
    """another server for the same mirror folder (UP24): it serves it, or closes every connection without a word (as a
    line that drops the mirror's addresses, only quicker); it counts the connections and the files served"""

    def __init__(self, M):
        self.drop, self.conns, self.served = False, 0, 0
        g = self

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(s, *a, **k): super().__init__(*a, directory=M, **k)
            def log_message(s, *a): pass

            def handle(s):
                g.conns += 1
                if not g.drop:
                    super().handle()

            def do_GET(s):
                g.served += 1
                super().do_GET()

            def translate_path(s, path):
                if path.startswith("/metadata/"):
                    path = path[len("/metadata"):]
                return super().translate_path(path)
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    @property
    def url(self): return "http://127.0.0.1:%d/" % self.srv.server_address[1]

    def close(self): self.srv.shutdown(); self.srv.server_close()


class Hang:
    """a mirror whose connect never completes (UP29, program-spec 103), as a line that drops the mirror's packets, with
    nothing of the system changed: a listener on 127.0.0.1 (the engine's test mirrors are there only) filled by
    connects it never accepts, so the kernel drops every new connect without a word. Two queues, the first whose proof
    holds is kept: (1) a queue of 0 (Linux); (2) a queue of 1 (macOS: its kernel takes a queue of 0 as the system's
    largest, so eight connects fill nothing there: P102, P102c). Windows refuses a connect to a full queue after about
    2 s, as a closed port's, so neither hangs there: NOT RUN (P102d). proof: "hangs" when a connect is neither refused
    nor accepted within 4 s (past Windows' 2 s), or "ended by this system" sooner (P102f); `ways` says what each
    gave"""

    def __init__(self):
        self.ls, self.fill = [], []
        self.port = self.full_queue(0); self.proof = self.try_connect(self.port)
        self.ways = "a queue of 0: " + self.proof
        if not self.silent(self.proof):
            port = self.full_queue(1); p2 = self.try_connect(port)
            self.ways += "; a queue of 1: " + p2
            if self.silent(p2):
                self.port, self.proof = port, p2

    def full_queue(self, q):
        l = socket.socket(); l.bind(("127.0.0.1", 0)); l.listen(q); self.ls.append(l)
        port = l.getsockname()[1]
        for _ in range(8):
            s = socket.socket(); s.setblocking(False)
            try:
                s.connect(("127.0.0.1", port))
            except (BlockingIOError, OSError):
                pass
            self.fill.append(s)
        return port

    @staticmethod
    def silent(kind):
        """a connect that got no answer: to its limit, or until the system gave it up"""
        return kind == "hangs" or kind.startswith("ended by this system")

    def try_connect(self, port, limit=4.0):
        """"hangs" (no answer to the limit), "ended by this system after X s" (no answer, the system's own ETIMEDOUT
        sooner: the Mac's loopback at about 7.8 s, P102e), "refused", "accepted" or the error (P102f)"""
        p = socket.socket(); p.settimeout(limit); t0 = time.monotonic()
        try:
            p.connect(("127.0.0.1", port)); return "accepted"
        except (socket.timeout, TimeoutError):
            el = time.monotonic() - t0
            return "hangs" if el >= limit - 0.25 else "ended by this system after %.1f s" % el
        except ConnectionRefusedError:
            return "refused"
        except OSError as x:
            return "error: %s" % x
        finally:
            p.close()

    @property
    def url(self): return "http://127.0.0.1:%d/" % self.port

    def close(self):
        for s in self.fill:
            s.close()
        for l in self.ls:
            l.close()


R = None


def repo():
    global R
    if R is None:
        R = Repo()
    return R


def line(o, word):
    return next((ln for ln in o.splitlines() if ln.startswith(word)), "")


def up1():
    """a signed release: refreshed, verified, its target fetched with the signed bytes; the reference agrees"""
    r = repo(); r.release(1)
    ra, oa, rb, ob, a, b = r.both("1")
    got = open(os.path.join(a + "-store", "DeepNile-0.1.1.msi"), "rb").read() if os.path.exists(os.path.join(a + "-store", "DeepNile-0.1.1.msi")) else b""
    ok = ra == 0 and rb == 0 and got == open(r.payload, "rb").read() and "TARGET DeepNile-0.1.1.msi" in oa
    report("UP1", ok, f"ours exit {ra}, the reference {rb}; the bytes are the signed ones {got == open(r.payload, 'rb').read()}; {line(oa, 'UPDATED')}")


def up2():
    """targets signed by a key that is not the targets role's: refused by both, nothing fetched"""
    r = repo(); r.release(2, tkey="other")
    ra, oa, rb, ob, a, b = r.both("2")
    ok = ra == 2 and rb == 2 and line(oa, "REFUSED").startswith("REFUSED bad_signature") and not os.path.exists(os.path.join(a + "-store", "DeepNile-0.1.1.msi"))
    report("UP2", ok, f"ours: {line(oa, 'REFUSED')!r}; the reference exit {rb}")
    r.release(3)


def up3():
    """an expired timestamp: refused by both (freeze)"""
    r = repo(); r.release(4, ts_days="-1")
    ra, oa, rb, ob, a, b = r.both("3")
    ok = ra == 2 and rb == 2 and line(oa, "REFUSED").startswith("REFUSED expired")
    report("UP3", ok, f"ours: {line(oa, 'REFUSED')!r}; the reference exit {rb} ({'no fresh metadata' in ob})")
    r.release(5)


def up4():
    """a device that trusts timestamp v6, then a mirror serving v5 (an older one, validly signed): refused (rollback)"""
    r = repo(); r.release(6)
    a, b = r.device("4")
    ra1, _ = r.ours(a); rb1, _ = r.ref(b)
    r.release(7, tsver=5)   # snapshot and targets v7, the timestamp v5: older than the v6 the devices hold
    ra, oa = r.ours(a); rb, ob = r.ref(b)
    ok = ra1 == 0 and rb1 == 0 and ra == 2 and rb == 2 and line(oa, "REFUSED").startswith("REFUSED rollback")
    report("UP4", ok, f"first: ours {ra1}, the reference {rb1}; then the older timestamp: ours {line(oa, 'REFUSED')!r}, the reference exit {rb}")
    r.release(8)


def up5_6():
    """root v2 (key 3 dropped, signed by keys 1 and 2) walked; then v3 signed by key 1 alone: refused (threshold)"""
    r = repo(); r.release(9)
    r2 = os.path.join(r.T, "root-v2.json")
    r.rel("root-rotate", "--old", r.root, "--drop", json.load(open(r.pp("root3")))["keyid"], "--add", r.pp("root4"), "--out", r2)
    r.rel("sign", "--file", r2, "--key", r.kp("root1")); r.rel("sign", "--file", r2, "--key", r.kp("root2"), "--append"); r.publish("2.root.json", r2)
    a, b = r.device("5")
    ra, oa = r.ours(a); rb, ob = r.ref(b)
    va = json.load(open(os.path.join(a, "root.json")))["signed"]["version"]; vb = json.load(open(os.path.join(b, "root.json")))["signed"]["version"]
    report("UP5", ra == 0 and rb == 0 and va == 2 and vb == 2 and "ROOT v2 trusted" in oa, f"ours exit {ra}, root v{va}; the reference exit {rb}, root v{vb}")
    r3 = os.path.join(r.T, "root-v3.json")
    r.rel("halt", "--old", r2, "--version", "0.0.9", "--out", r3); r.rel("sign", "--file", r3, "--key", r.kp("root1")); r.publish("3.root.json", r3)
    ra, oa = r.ours(a); rb, ob = r.ref(b)
    va = json.load(open(os.path.join(a, "root.json")))["signed"]["version"]
    report("UP6", ra == 2 and rb == 2 and line(oa, "REFUSED").startswith("REFUSED threshold") and va == 2, f"ours: {line(oa, 'REFUSED')!r}, root still v{va}; the reference exit {rb}")
    os.remove(os.path.join(r.M, "3.root.json"))
    r.root2 = r2


def up7():
    """a target whose bytes changed after signing: refused by both (F1), nothing kept"""
    r = repo(); r.release(10)
    p = os.path.join(r.TG, "DeepNile-0.1.1.msi"); open(p, "ab").write(b"x")
    try:
        ra, oa, rb, ob, a, b = r.both("7")
    finally:
        shutil.copyfile(r.payload, p)
    ok = ra == 2 and rb == 2 and "hash" in line(oa, "REFUSED DeepNile") and not os.path.exists(os.path.join(a + "-store", "DeepNile-0.1.1.msi"))
    report("UP7", ok, f"ours: {line(oa, 'REFUSED')!r}; the reference exit {rb}")


def up8():
    """the version halted by a root signed by two root keys: not taken (HALTED), by both"""
    r = repo()
    if not getattr(r, "root2", None):
        up5_6()
    r.release(11, ver="0.1.1")
    r3 = os.path.join(r.T, "root-v3h.json")
    r.rel("halt", "--old", r.root2, "--version", "0.1.1", "--out", r3)
    r.rel("sign", "--file", r3, "--key", r.kp("root1")); r.rel("sign", "--file", r3, "--key", r.kp("root2"), "--append"); r.publish("3.root.json", r3)
    try:
        ra, oa, rb, ob, a, b = r.both("8")
    finally:
        os.remove(os.path.join(r.M, "3.root.json"))
    ok = ra == 0 and rb == 0 and "HALTED DeepNile-0.1.1.msi" in oa and "HALTED" in ob and not os.path.exists(os.path.join(a + "-store", "DeepNile-0.1.1.msi"))
    report("UP8", ok, f"ours: {line(oa, 'HALTED')!r}; the reference: {line(ob, 'HALTED')!r}")


def up9():
    """stage 0.01: a device whose cohort is outside waits, one inside takes it; both clients agree on each"""
    r = repo(); r.release(12, stage="0.01")
    out = []
    for inside in (False, True):
        while True:
            k = secrets.token_hex(32)
            if (dn_update.cohort(k) < 0.01) == inside:
                break
        ra, oa, rb, ob, a, b = r.both("9" + ("in" if inside else "out"), "--device-pub", k)
        out.append(("TARGET DeepNile" in oa, "TARGET DeepNile" in ob, "WAIT DeepNile" in oa, "WAIT DeepNile" in ob))
    ok = out == [(False, False, True, True), (True, True, False, False)]
    report("UP9", ok, f"(ours took, the reference took, ours waited, the reference waited): outside {out[0]}, inside {out[1]}")
    r.release(13)


def up10():
    """the public log: in it taken and the head kept; a newer targets not in it refused; the head gone refused; a fresh
    device and no log: taken, refused with --require-log; a fork heard (heads-heard.txt): refused"""
    r = repo()
    r.release(14, logged=True)
    a, b = r.device("10")
    ra, oa = r.ours(a); rb, ob = r.ref(b)
    kept = os.path.exists(os.path.join(a, "log-head.json"))
    r.release(15, logged=True, in_log=False)
    ra2, oa2 = r.ours(a); rb2, ob2 = r.ref(b)
    r.release(16)   # no head now
    ra3, oa3 = r.ours(a); rb3, ob3 = r.ref(b)
    c, d = r.device("10n")
    ra4, oa4 = r.ours(c); ra5, oa5 = r.ours(d, "--require-log")
    r.release(17, logged=True)
    e, f = r.device("10f")
    head = json.load(open(os.path.join(r.M, "timestamp.json")))["signed"]["custom"]["deepnile"]["log"]
    hh = os.path.join(r.T, "heads-heard.txt"); open(hh, "w").write("%d %s\n" % (head["size"], "ab" * 32))
    ra6, oa6 = r.ours(e, "--heads-heard", hh)
    ok = (ra == 0 and rb == 0 and kept and ra2 == 2 and rb2 == 2 and "not in the public log" in oa2 and ra3 == 2 and rb3 == 2 and "disappeared" in oa3
          and ra4 == 0 and "LOG: none" in oa4 and ra5 == 2 and "log_missing" in oa5 and ra6 == 2 and "two release logs" in oa6)
    report("UP10", ok, f"in the log: ours {ra} (head kept {kept}), the reference {rb}; not in it: {ra2}/{rb2} {line(oa2, 'REFUSED')!r}; gone: {ra3}/{rb3} {line(oa3, 'REFUSED')!r}; "
           f"none: {ra4} {line(oa4, 'LOG')!r}, --require-log {ra5} {line(oa5, 'REFUSED')!r}; a fork heard: {ra6} {line(oa6, 'REFUSED')!r}")
    r.release(18)


def up11():
    """a release of 0.1.1 to a program at 0.2.0: refused (UT-I2)"""
    r = repo(); r.release(19)
    a, b = r.device("11")
    ra, oa = r.ours(a, "--installed", "0.2.0")
    ok = ra == 0 and "older than the installed 0.2.0" in oa and not os.path.exists(os.path.join(a + "-store", "DeepNile-0.1.1.msi"))
    report("UP11", ok, f"ours: {line(oa, 'REFUSED')!r}")


def up12():
    """the first mirror silent (no one on its port), the second answering: the release taken through the second"""
    import socket
    s = socket.socket(); s.bind(("127.0.0.1", 0)); dead = s.getsockname()[1]; s.close()
    r = repo(); r.release(20)
    a, b = r.device("12")
    ra, oa = r.ours(a, mirrors=["http://127.0.0.1:%d/" % dead, r.url])
    ok = ra == 0 and "TARGET DeepNile-0.1.1.msi" in oa
    report("UP12", ok, f"ours exit {ra}: {line(oa, 'TARGET')!r}")


def up13():
    """the reader's refusals and RFC 9162's proofs (tufclient selftest); the canonical form of every metadata file of
    the mirror byte for byte securesystemslib's"""
    from securesystemslib.formats import encode_canonical
    st = subprocess.run([TUFC, "selftest"], capture_output=True, text=True)
    r = repo(); r.release(21, logged=True)
    files = [n for n in os.listdir(r.M) if n.endswith(".json")]
    differ = []
    for n in files:
        p = os.path.join(r.M, n)
        want = encode_canonical(json.load(open(p, encoding="utf-8")))
        got = subprocess.run([TUFC, "canon", p], capture_output=True).stdout.decode("utf-8")
        if got != want:
            differ.append(n)
    ok = st.returncode == 0 and not differ and len(files) >= 4
    report("UP13", ok, f"selftest: {st.stdout.strip().splitlines()[-1] if st.stdout.strip() else st.returncode}; the canonical form of {len(files)} files: differs in {differ or 'none'}")


ENGINE = os.environ.get("DN_ENGINE") or os.path.join(REPO, "tools", "engine", "out", "dn-engine-p32.exe")


def engine_at(version, *extra, finish=True):
    """a copy of the engine beside a release.txt saying the version installed; agreed and its first run finished"""
    import engtest
    d = tempdir("dn-upeng-")
    exe = os.path.join(d, "dn-engine.exe" if WIN else "dn-engine"); shutil.copy(ENGINE, exe)   # its system's name (M5b)
    open(os.path.join(d, "release.txt"), "w").write(version)
    keep = engtest.EXE; engtest.EXE = exe
    try:
        e = engtest.Engine(scale=1.0, extra=list(extra)); e.start()
    finally:
        engtest.EXE = keep
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {x["id"]: x["version"] for x in docs}})
    if finish:
        c.call("first.measure"); c.call("first.finish")
    return e, c, d


def up18():
    """the engine (0.1.0 installed) checks the mirror, finds 0.1.1 for Windows, fetches it and stages it: its bytes the
    signed ones; an engine already at 0.1.1 stays CURRENT"""
    r = repo(); r.release(30, logged=True, path=prog())
    out = []
    for installed in ("0.1.0", "0.1.1"):
        e, c, d = engine_at(installed, "--update-mirror", r.url, "--update-root", r.root)
        try:
            g = c.call("update.check")["r"]
            msi = os.path.join(e.data, "updates", "store", (g.get("available") or {}).get("sha256", "x") + EXT)
            same = os.path.exists(msi) and open(msi, "rb").read() == open(r.payload, "rb").read()
            # 98.5 (P98, MB-I4): in the data folder's updates folder, never beside the program
            keys = os.path.exists(os.path.join(e.data, "updates", "release-keys.txt")) and not os.path.exists(os.path.join(d, "release-keys.txt"))
            out.append((g["state"], (g.get("available") or {}).get("version"), g.get("waiting"), same, keys, g.get("why")))
        finally:
            c.close(); e.close(); shutil.rmtree(d, ignore_errors=True)
    ok = out[0][:5] == ("STAGED", "0.1.1", False, True, True) and out[1][0] == "CURRENT" and out[1][1] is None
    report("UP18", ok, f"(state, version, waiting, the bytes signed, release-keys.txt in <data>/updates and not beside the program, why): at 0.1.0 {out[0]}; at 0.1.1 {out[1]}")


def up16():
    """"ask": staged and waiting; a yes for another version refused; the yes for the staged one taken, once"""
    r = repo(); r.release(31, logged=True, path=prog())
    e, c, d = engine_at("0.1.0", "--update-mirror", r.url, "--update-root", r.root)
    try:
        mode = c.call("prefs.set", {"updates": "ask"})["r"]["updates"]
        g = c.call("update.check")["r"]
        wrong = c.call("update.yes", {"version": "0.9.9"}).get("err", {}).get("code")
        right = c.call("update.yes", {"version": "0.1.1"})
        again = c.call("update.yes", {"version": "0.1.1"}).get("err", {}).get("code")
        ok = (mode == "ask" and g["state"] == "STAGED" and g["waiting"] is True and wrong == "bad_request" and right.get("ok")
              and right["r"]["waiting"] is False and again == "bad_request")
        report("UP16", ok, f"mode {mode}; checked: {g['state']}, waiting {g['waiting']}; a yes for 0.9.9: {wrong}; for 0.1.1: {right.get('ok')}; again: {again}")
    finally:
        c.close(); e.close(); shutil.rmtree(d, ignore_errors=True)


def up19():
    """no trusted root: updates OFF (no_root); before the first run is finished: nothing asked; a mirror or a root outside
    a test: the engine refuses to start"""
    r = repo(); r.release(32, logged=True, path=prog())
    e, c, d = engine_at("0.1.0", "--update-mirror", r.url)
    try:
        g = c.call("update.check")["r"]
    finally:
        c.close(); e.close(); shutil.rmtree(d, ignore_errors=True)
    e2, c2, d2 = engine_at("0.1.0", "--update-mirror", r.url, "--update-root", r.root, finish=False)
    try:
        g2 = c2.call("update.check")["r"]
    finally:
        c2.close(); e2.close(); shutil.rmtree(d2, ignore_errors=True)
    t2 = tempdir("dn-upeng-")
    plain = subprocess.run([ENGINE, "--data", t2, "--update-mirror", r.url], capture_output=True, timeout=20, **NOWIN).returncode
    root_only = subprocess.run([ENGINE, "--data", t2, "--update-root", r.root], capture_output=True, timeout=20, **NOWIN).returncode
    shutil.rmtree(t2, ignore_errors=True)
    ok = g["state"] == "OFF" and g["why"] == "no_root" and g2["state"] == "CURRENT" and g2["checked"] is None and plain == 2 and root_only == 2
    report("UP19", ok, f"no root: {g['state']} ({g['why']}); first run unfinished: {g2['state']}, checked {g2['checked']}; a mirror without --test: exit {plain}; a root without --test: exit {root_only}")


def installed_case(fail_selftest):
    """42.4b on "DeepNile Test": 0.1.0 installed (its MSI kept, as the setup keeps it), the release 0.1.1 served; the installed
    frame (in the background, calm at once) starts its engine with the test's switches, asks update.apply, and its runner
    installs 0.1.1. Returns what happened at each step."""
    import hashlib, time as _t
    sys.path.insert(0, os.path.join(REPO, "tools", "installer", "test"))
    import test_install as I
    from engtest import Chan
    r = repo(); out = {}
    I.remove_all()
    m0, m1 = I.build("0.1.0"), I.build("0.1.1")
    r.n += 1
    r.release(50 + r.n, logged=True, path="windows/DeepNile-Test-0.1.1.msi", payload=m1)
    out["installed0"] = I.msiexec("/i", m0)[0]
    D = tempdir("dn-upd-data-")
    store = os.path.join(D, "updates", "store"); os.makedirs(store)
    kept = os.path.join(store, hashlib.sha256(open(m0, "rb").read()).hexdigest() + ".msi"); shutil.copyfile(m0, kept)
    json.dump({"version": "0.1.0", "msi": kept}, open(os.path.join(D, "updates", "installed.json"), "w"))
    eargs = "--test --time-scale 0.01 --update-mirror %s --update-root %s%s" % (r.url, r.root, " --update-fail-selftest" if fail_selftest else "")
    TMP = tempdir("dn-updtmp-")   # P59: the runner's copy goes into this temporary folder, read at the end
    fenv = dict(os.environ, TMP=TMP, TEMP=TMP)
    frame = subprocess.Popen([os.path.join(I.DIR, "dn-shell.exe"), "--background", "--test", "--data", D, "--update-calm-s", "0", "--engine-args", eargs], env=fenv)

    def chan(wait_s=60, want_version=None):
        t0 = _t.time()
        while _t.time() - t0 < wait_s:
            try:
                c = Chan(open(os.path.join(D, "run", "channel"), encoding="utf-8").read().strip(), timeout=2)
                if c.hello(open(os.path.join(D, "run", "token"), encoding="utf-8").read().strip()).get("ok"):
                    if want_version is None or c.call("update.get")["r"]["current"] == want_version:
                        return c
                c.close()
            except Exception:
                pass
            _t.sleep(1)
        return None

    def runner(rollback, wait_s=180):
        p = os.path.join(D, "updates", "runner.json"); t0 = _t.time()
        while _t.time() - t0 < wait_s:
            try:
                j = json.load(open(p))
                if j.get("rollback") == rollback:
                    return j
            except Exception:
                pass
            _t.sleep(1)
        return None

    def state_until(c, want, wait_s=120):
        t0 = _t.time(); g = {}
        while _t.time() - t0 < wait_s:
            g = c.call("update.get")["r"]
            if g["state"] in want:
                return g
            _t.sleep(1)
        return g

    try:
        c = chan()
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        c.call("first.measure"); c.call("first.finish")
        out["checked"] = c.call("update.check")["r"]["state"]
        c.close()
        j = runner(False)
        out["runner"] = j and j.get("code")
        out["version_after"] = I.version_of(I.products()[0]) if I.products() else None
        if not fail_selftest:
            c = chan(want_version="0.1.1")
            out["trying"] = c and c.call("update.get")["r"]["state"]
            out["final"] = c and state_until(c, ("CURRENT",))["state"]
            out["installed_json"] = json.load(open(os.path.join(D, "updates", "installed.json")))["version"]
            if c:
                c.close()
        else:
            j2 = runner(True, 240)
            out["rollback_runner"] = j2 and j2.get("code")
            out["version_back"] = I.version_of(I.products()[0]) if I.products() else None
            c = chan(want_version="0.1.0", wait_s=90)
            g = c and state_until(c, ("ROLLED_BACK",), 60)
            out["final"] = g and g["state"]
            out["report"] = c and [x["kind"] for x in c.call("reports.get")["r"]["queued"]]
            if c:
                c.close()
    finally:
        I.stop_installed(D)
        try:
            frame.kill()
        except Exception:
            pass
        I.remove_all()
        shutil.rmtree(D, ignore_errors=True)
        _t.sleep(1)
        out["left"] = sorted(os.listdir(I.DIR)) if os.path.isdir(I.DIR) else []   # nothing of DeepNile Test may stay
        t0 = _t.time()                                                             # P59: nor the runner's copy
        while _t.time() - t0 < 10 and runner_copies(TMP):
            _t.sleep(0.5)
        out["copies_left"] = runner_copies(TMP)
    return out


def runner_copies(tmp):
    return sorted(n for n in os.listdir(tmp) if n.startswith(("DeepNile-update-", "DeepNile-remove-"))) if os.path.isdir(tmp) else []


def up14():
    """the whole path: 0.1.0 installed, 0.1.1 found, applied by the frame's runner at a calm moment, TRYING, then CURRENT
    after its hour (the test's scale), installed.json naming 0.1.1"""
    o = installed_case(False)
    ok = (o.get("installed0") == 0 and o.get("checked") == "STAGED" and o.get("runner") == 0 and o.get("version_after") == "0.1.1"
          and o.get("trying") in ("TRYING", "CURRENT") and o.get("final") == "CURRENT" and o.get("installed_json") == "0.1.1" and o.get("left") == []
          and o.get("copies_left") == [])
    report("UP14", ok, str(o))


def up15():
    """0.1.1's selftest failing: ROLLING_BACK, the runner removes 0.1.1 and installs 0.1.0's kept MSI, the engine at 0.1.0
    says ROLLED_BACK and has queued update.rolled_back"""
    o = installed_case(True)
    ok = (o.get("runner") == 0 and o.get("version_after") == "0.1.1" and o.get("rollback_runner") == 0 and o.get("version_back") == "0.1.0"
          and o.get("final") == "ROLLED_BACK" and "update.rolled_back" in (o.get("report") or []) and o.get("left") == []
          and o.get("copies_left") == [])
    report("UP15", ok, str(o))


def up20():
    """42.4c, Settings' updates card on a real engine and a test mirror: the mirror empty (couldn't be reached), then a
    release: Check now gives "ready" and "Restart to update"; the switch off gives "Install and restart", which says yes
    and asks the frame. This frame is not installed (P59): it says so and asks nothing, the engine stays STAGED with its
    yes, and no runner copy is made in its temporary folder"""
    import time as _t
    sys.path.insert(0, os.path.join(REPO, "tools", "app", "test"))
    import test_main as TM
    from test_shell import wait_js
    r = Repo()   # its own, empty mirror first
    TMP = tempdir("dn-updtmp-")   # the frame's temporary folder, its own
    keep = {k: os.environ.get(k) for k in ("TMP", "TEMP")}
    os.environ["TMP"] = os.environ["TEMP"] = TMP
    try:
        # E.10: no calm moment within the test (42.4b), so the frame never applies the staged release by itself first
        m = TM.Main(engine_extra=("--update-mirror", r.url, "--update-root", r.root), extra=("--update-calm-s", "86400"))
    finally:
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    try:
        TM.to_settings(m)
        wait_js(m.p, "!!document.getElementById('up-check')", 5000)
        m.p.evaluate("document.getElementById('up-check').click()")
        wait_js(m.p, "!document.getElementById('up-check').disabled", 20000)
        empty = m.p.evaluate("document.querySelector('#set-about .dn-setting small').textContent")
        r.release(70, logged=True, path="windows/DeepNile-0.1.1.msi")
        m.p.evaluate("document.getElementById('up-check').click()")
        wait_js(m.p, "!!document.getElementById('up-go')", 20000)
        ready = m.p.evaluate("[document.querySelector('#set-about .dn-setting small').textContent, document.getElementById('up-go').textContent]")
        m.p.evaluate("document.getElementById('up-auto').click()")
        wait_js(m.p, "document.getElementById('up-go') && document.getElementById('up-go').textContent === 'Install and restart'", 5000)
        ask = m.p.evaluate("[document.querySelector('#set-about .dn-setting small').textContent, document.getElementById('up-go').textContent]")
        m.p.evaluate("document.getElementById('up-go').click()")
        NOT = "this program is not installed (no entry in Windows' list): an update can't be applied by it"
        t0 = _t.time()
        while _t.time() - t0 < 20 and NOT not in m.s.log():
            _t.sleep(0.3)
        _t.sleep(2)   # an apply, were one asked, would be APPLYING by now
        st = {}
        try:
            st = json.load(open(os.path.join(m.e.data, "updates", "state.json")))
        except Exception:
            pass
        log = m.s.log()
        asked, said, copies = "the owner asked to restart to update" in log, NOT in log, runner_copies(TMP)
        ok = ("couldn't be reached" in empty and ready == ["Version 0.1.1 is ready. It installs itself when you're away from the computer.", "Restart to update"]
              and ask == ["Version 0.1.1 is ready.", "Install and restart"] and st.get("state") == "STAGED" and st.get("yes") == "0.1.1"
              and asked and said and copies == [] and "update.apply" not in log)
        report("UP20", ok, f"empty mirror: {empty!r}; a release: {ready}; the switch off: {ask}; after the button: the engine {st.get('state')}, "
                           f"its yes {st.get('yes')}, the frame asked {asked}, said not installed {said}, runner copies {copies}")
    finally:
        m.close(); r.close()


def up21():
    """42.4c, the flyout's line while a release is ready: "Version 0.1.1 is ready" and "Restart to update"; none before"""
    sys.path.insert(0, os.path.join(REPO, "tools", "app", "test"))
    import test_shell as TS
    r = Repo()   # its own, empty mirror first: nothing is ready when the flyout first opens
    # E.10: the frame applies a staged update by itself at a calm moment (42.4b: hidden, no input for 5 minutes), which an
    # untouched computer is; the test holds it off, so the flyout it opens again is the frame's that staged it
    f = TS.Fly(engine_extra=("--update-mirror", r.url, "--update-root", r.root), finish=True, shell_extra=("--update-calm-s", "86400"))
    try:
        before = f.page.evaluate("document.getElementById('t-upd').hidden")
        r.release(71, logged=True, path="windows/DeepNile-0.1.1.msi")
        c = f.e.chan(); g = c.call("update.check")["r"]; c.close()
        TS.u32.PostMessageW(f.h, TS.WM_APP_TRAY, 0, TS.NIN_SELECT); TS.time.sleep(0.6)
        f.open()
        TS.wait_js(f.page, "!document.getElementById('t-upd').hidden", 10000)
        line = f.page.evaluate("[document.getElementById('t-updline').textContent, document.getElementById('t-updgo').textContent]")
        ok = before is True and g["state"] == "STAGED" and line == ["Version 0.1.1 is ready", "Restart to update"]
        report("UP21", ok, f"before: hidden {before}; checked: {g['state']}; the flyout: {line}")
    finally:
        f.close(); r.close()


def up22():
    """program-spec 44: Help's clock is this computer's clock less the Date of the newest answer from an update server:
    none before an answer; a mirror 15 minutes ahead gives about -900, one 10 minutes behind about +600"""
    r = repo(); r.release(41, logged=True, path=prog())
    e, c, d = engine_at("0.1.0", "--update-mirror", r.url, "--update-root", r.root)
    try:
        before = c.call("help.check")["r"]["clock"]
        r.shift = 900
        c.call("update.check")
        ahead = c.call("help.check")["r"]["clock"]
        r.shift = -600
        c.call("update.check")
        behind = c.call("help.check")["r"]["clock"]
        ok = (before is None or abs(before["off_s"]) < 5) and ahead and abs(ahead["off_s"] + 900) <= 5 and behind and abs(behind["off_s"] - 600) <= 5 and behind["at"].endswith("Z")
        report("UP22", ok, f"before a check: {before}; the mirror 15 minutes ahead: {ahead}; 10 minutes behind: {behind}")
    finally:
        c.close(); e.close(); shutil.rmtree(d, ignore_errors=True)


def up23():
    """P33: an engine in ROLLED_BACK checked with nothing newer stays ROLLED_BACK (its line kept); a newer release
    (one not taken back) is staged and ends it"""
    r = repo(); r.release(51, path=prog())   # no public log: the log is not this case (UP12 holds it)
    e, c, d = engine_at("0.1.0", "--update-mirror", r.url, "--update-root", r.root, "--update-no-log")
    try:
        c.close(); e.quit()
        st = {"state": "ROLLED_BACK", "why": "rolled_back", "rolled_back_from": "0.1.1", "from": "0.1.0", "to": "0.1.1"}
        os.makedirs(os.path.join(e.data, "updates"), exist_ok=True)
        json.dump(st, open(os.path.join(e.data, "updates", "state.json"), "w"))
        e.start(); c = e.chan()
        first = c.call("update.check", timeout=30)["r"]
        r.release(52, path=prog("0.1.2"), ver="0.1.2")
        second = c.call("update.check", timeout=30)["r"]
        ok = (first["state"] == "ROLLED_BACK" and first.get("rolled_back_from") == "0.1.1"
              and second["state"] == "STAGED" and (second.get("available") or {}).get("version") == "0.1.2")
        report("UP23", ok, f"nothing newer than the one taken back: {first['state']} (from {first.get('rolled_back_from')}); a newer 0.1.2: {second['state']} {(second.get('available') or {}).get('version')}")
    finally:
        c.close(); e.close(); shutil.rmtree(d, ignore_errors=True)


def up24():
    """P34 (42.1's rule 2): the first mirror closing every connection without a word, the second answering: the first
    refresh asks the first once and takes every file from the second; the next refresh asks the first nothing; then
    the second silent and the first answering: the next refresh asks the second once and takes the rest from the first.
    On the Mac one ask may be up to 3 connections (P85b): NSURLSession sends a GET again when its connection closes
    before any answer; the engine's own asks are its log's lines, and the next refresh adds no connection"""
    r = repo(); r.release(61, path=prog())
    A, B = Gate(r.M), Gate(r.M); A.drop = True
    e, c, d = engine_at("0.1.0", "--update-mirror", A.url, "--update-mirror2", B.url, "--update-root", r.root, "--update-no-log")
    try:
        one = c.call("update.check", timeout=60)["r"]
        a1, b1 = A.conns, B.served
        c.call("update.check", timeout=60)
        a2, b2 = A.conns, B.served
        A.drop, B.drop = False, True
        bc = B.conns
        c.call("update.check", timeout=60)
        b3, a3 = B.conns - bc, A.served
        log = e.log()
        turned = log.count("asked first from now on")
        per_ask = (1, 2, 3) if MAC else (1,)
        ok = one["state"] == "STAGED" and a1 in per_ask and b1 >= 3 and a2 == a1 and b2 > b1 and b3 in per_ask and a3 >= 1 and turned == 2
        report("UP24", ok, f"the first refresh: {one['state']}, the silent first asked {a1}, the second served {b1}; the next: "
                           f"the first asked {a2 - a1} more, the second served {b2 - b1}; turned round: the second asked {b3}, "
                           f"the first served {a3}; 'asked first' lines: {turned}")
    finally:
        c.close(); e.close(); A.close(); B.close(); shutil.rmtree(d, ignore_errors=True)


def up29():
    """P102 (program-spec 103, E.19 (f)): the first mirror's connect hangs, the second answers. The first refresh ends
    STAGED within the engine's bound (resolve + connect + io = 25 s, and 5 s of margin), one "answered after no answer
    from mirror 1" line; its time t1 is the finding (the Mac: one NSURLSession try ended by its 15 s, or a second try cut
    by the engine's 25 s; Linux: libcurl's 10 s for the name and the connect; Windows: NOT RUN, P102d). The next
    refresh: under 5 s, no new such line (rule 2)"""
    H = Hang()
    if not Hang.silent(H.proof):
        H.close()
        print(f"UP29 NOT RUN: the fixture did not hang here ({H.ways})")
        return
    r = repo(); r.release(61, path=prog())
    B = Gate(r.M)
    e = c = d = None
    try:
        e, c, d = engine_at("0.1.0", "--update-mirror", H.url, "--update-mirror2", B.url, "--update-root", r.root, "--update-no-log")
        t0 = time.monotonic(); one = c.call("update.check", timeout=90)["r"]; t1 = time.monotonic() - t0
        n1 = e.log().count("answered after no answer from mirror 1")
        t0 = time.monotonic(); c.call("update.check", timeout=90); t2 = time.monotonic() - t0
        n2 = e.log().count("answered after no answer from mirror 1")
        # P102e, P102f: the line must still give no answer after them (to t1 + 2 s, or until the system gives up)
        t0 = time.monotonic(); held = H.try_connect(H.port, t1 + 2); th = time.monotonic() - t0
        ok = one["state"] == "STAGED" and t1 < 30 and n1 == 1 and t2 < 5 and n2 == 1 and Hang.silent(held)
        report("UP29", ok, f"the fixture: {H.ways}; the first refresh: {one['state']} in {t1:.1f} s, 'no answer from mirror 1' lines {n1}; the next: "
                           f"{t2:.1f} s, those lines {n2}; the second mirror served {B.served}; the fixture after them: {held} "
                           f"({th:.1f} s of {t1 + 2:.1f})")
    finally:
        if c: c.close()
        if e: e.close()
        B.close(); H.close()
        if d: shutil.rmtree(d, ignore_errors=True)


def up25():
    """P34 (42.1's rule 1): the client's limits, as tufclient selftest prints them, 5 s to resolve and to connect, 15 s
    to send and read (the request to the real deepnile.net from a line that drops it is done by hand: tufclient get)"""
    st = subprocess.run([TUFC, "selftest"], capture_output=True, text=True)
    lim = line(st.stdout, "limits:")
    ok = st.returncode == 0 and lim == "limits: resolve 5000 ms, connect 5000 ms, send and read 15000 ms" and "all pass" in st.stdout
    report("UP25", ok, f"{lim!r}; selftest exit {st.returncode}")


def frame_log(data):
    d = os.path.join(data, "logs")
    return "".join(open(os.path.join(d, f), encoding="utf-8").read() for f in sorted(os.listdir(d)) if f.startswith("shell-")) if os.path.isdir(d) else ""


def up26():
    """P59 (42.4b): at its start the frame removes the copies left in its temporary folder, DeepNile-update-* and
    DeepNile-remove-* older than 10 minutes whose dn-shell.exe can be removed; a young one, one whose program is held
    open (as one that still runs), and any other name stay"""
    import time as _t
    sys.path.insert(0, os.path.join(REPO, "tools", "app", "test"))
    from test_shell import Shell
    TMP, D = tempdir("dn-updtmp-"), tempdir("dn-upd-data-")
    old = _t.time() - 3600

    def made(name, is_old):
        p = os.path.join(TMP, name)
        os.makedirs(os.path.join(p, "ui"))
        with open(os.path.join(p, "dn-shell.exe"), "wb") as f:
            f.write(b"MZ, not a program")
        with open(os.path.join(p, "ui", "x.html"), "w") as f:
            f.write("x")
        if is_old:
            os.utime(p, (old, old))
        return p

    made("DeepNile-update-0a0a0a0a", True)
    made("DeepNile-update-0b0b0b0b", False)
    c = made("DeepNile-remove-0c0c0c0c", True)
    made("DeepNile-other-0d0d0d0d", True)
    held = open(os.path.join(c, "dn-shell.exe"), "rb")   # no delete share: the program can't be removed
    keep = {k: os.environ.get(k) for k in ("TMP", "TEMP")}
    s = Shell(D)
    try:
        os.environ["TMP"] = os.environ["TEMP"] = TMP
        try:
            s.start(connect=False)
        finally:
            for k, v in keep.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        t0 = _t.time()
        while _t.time() - t0 < 20 and "the temporary copies left before" not in frame_log(D):
            _t.sleep(0.3)
        line = [x for x in frame_log(D).splitlines() if "the temporary copies left before" in x]
        # only the names the case planted count: the WebView2 runtime the frame starts inherits this TEMP and may make
        # its own temporary files in it (a GUID and .tmp, Chromium's form), which the frame's sweep never touches (P81c)
        listed = sorted(os.listdir(TMP))
        there = [x for x in listed if x.startswith("DeepNile-")]
        others = [x for x in listed if not x.startswith("DeepNile-")]
        ok = (there == ["DeepNile-other-0d0d0d0d", "DeepNile-remove-0c0c0c0c", "DeepNile-update-0b0b0b0b"]
              and bool(line) and line[-1].endswith("1 removed, 1 still in use"))
        report("UP26", ok, f"left: {there}; other programs' names (not counted): {others}; the frame's line: {line[-1:]}")
    finally:
        held.close()
        s.close()


def up27():
    """P59 (42.4b): a runner given a plan it can't use (no entry in Windows' list, and a program folder holding no
    dn-shell.exe) says so, writes runner.json with 1605 (Windows Installer's unknown product), tries to start the
    program again and removes its own folder"""
    import time as _t
    sys.path.insert(0, os.path.join(REPO, "tools", "app", "test"))
    from test_shell import SHELL
    TMP, D, P = tempdir("dn-updtmp-"), tempdir("dn-upd-data-"), tempdir("dn-upd-prog-")
    cp = os.path.join(TMP, "DeepNile-update-0e0e0e0e")
    os.makedirs(cp)
    shutil.copyfile(SHELL, os.path.join(cp, "dn-shell.exe"))
    r = subprocess.run([os.path.join(cp, "dn-shell.exe"), "--update-run", "--update-msi", os.path.join(P, "none.msi"), "--update-to", "0.1.1",
                        "--update-arpkey", "", "--update-dir", P, "--data", D, "--test"], env=dict(os.environ, TMP=TMP, TEMP=TMP), timeout=30)
    t0 = _t.time()
    while _t.time() - t0 < 10 and os.path.isdir(cp):
        _t.sleep(0.5)
    try:
        j = json.load(open(os.path.join(D, "updates", "runner.json")))
    except Exception:
        j = {}
    log = frame_log(D)
    said = "the runner was given a plan it can't use (no entry in Windows' list): nothing installed" in log
    again = "the installed program could not be started again" in log
    ok = r.returncode == 1 and j.get("code") == 1605 and j.get("to") == "0.1.1" and said and again and not os.path.isdir(cp)
    report("UP27", ok, f"exit {r.returncode}; runner.json {j}; the line {said}; the start again tried {again}; its folder left {os.path.isdir(cp)}")


def up28():
    """P81 (program-spec 91.7 on Windows): a refusal is not asked again at once: the installed frame of an engine whose
    staged update waits its day (apply_after, after an update that did not take) asks update.apply, is refused, and asks
    again only after its wait (5 s in a test, calm 0): 2 to 4 refusals in the 17 s after the first, where one a second
    would be about 17; nothing applied, no runner copy"""
    import time as _t
    sys.path.insert(0, os.path.join(REPO, "tools", "installer", "test"))
    import test_install as I
    r = Repo()   # its own mirror, nothing released on it: the engine reaches nothing else
    out, frame = {}, None
    D, TMP = tempdir("dn-upd-data-"), tempdir("dn-updtmp-")
    I.remove_all()
    try:
        out["installed0"] = I.msiexec("/i", I.build("0.1.0"))[0]
        os.makedirs(os.path.join(D, "updates"))
        json.dump({"state": "STAGED", "why": "apply_failed", "from": "0.1.0", "to": "0.1.1", "available": {"version": "0.1.1"},
                   "apply_after": _t.time() + 86400}, open(os.path.join(D, "updates", "state.json"), "w"))
        eargs = "--test --update-mirror %s --update-root %s" % (r.url, r.root)
        frame = subprocess.Popen([os.path.join(I.DIR, "dn-shell.exe"), "--background", "--test", "--data", D, "--update-calm-s", "0", "--engine-args", eargs],
                                 env=dict(os.environ, TMP=TMP, TEMP=TMP))
        t0 = _t.time()
        while _t.time() - t0 < 60 and "update.apply: not_ready" not in frame_log(D):
            _t.sleep(0.25)
        out["first_after_s"] = round(_t.time() - t0, 1)
        _t.sleep(17)
        out["refusals"] = frame_log(D).count("update.apply: not_ready")   # the engine's refusal: not_ready, its d.why apply_after
        out["named"] = "update.apply: not_ready (apply_after)" in frame_log(D)   # the frame names the why (P81b)
        try:
            out["state"] = json.load(open(os.path.join(D, "updates", "state.json"))).get("state")
        except Exception:
            out["state"] = None
        out["copies"] = runner_copies(TMP)
    finally:
        I.stop_installed(D)
        try:
            frame.kill()
        except Exception:
            pass
        I.remove_all()
        shutil.rmtree(D, ignore_errors=True)
        r.close()
    ok = (out.get("installed0") == 0 and 2 <= (out.get("refusals") or 0) <= 4 and out.get("named") is True and out.get("state") == "STAGED"
          and out.get("copies") == [])
    report("UP28", ok, str(out))


TESTS = {"UP1": up1, "UP2": up2, "UP3": up3, "UP4": up4, "UP5": up5_6, "UP7": up7, "UP8": up8, "UP9": up9, "UP10": up10,
         "UP11": up11, "UP12": up12, "UP13": up13, "UP16": up16, "UP18": up18, "UP19": up19, "UP14": up14, "UP15": up15, "UP20": up20, "UP21": up21, "UP22": up22, "UP23": up23, "UP24": up24, "UP25": up25,
         "UP26": up26, "UP27": up27, "UP28": up28, "UP29": up29}

if __name__ == "__main__":
    try:
        code = run(TESTS, sys.argv)
    finally:
        if R:
            R.close()
    sys.exit(code)
