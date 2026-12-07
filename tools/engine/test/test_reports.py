#!/usr/bin/env python3
"""Problem reports, part A (docs/problems-spec.md 4 and 8): PR1-PR9, against a fake server on this computer's loopback.
The engine is started with --test --report-url http://127.0.0.1:<port>/r/v1; `reports.kick` (tests only) makes it try
a send at once instead of in the hour."""
import hashlib
import http.server
import json
import os
import socketserver
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import MAC, WIN, Engine, report, run, tempdir, wait_for   # noqa: E402

OS_FORM = "windows " if WIN else "macos " if MAC else "linux "   # problems-spec 3's os for this system (M5a, P82c)

FIELDS = {"sig", "kind", "part", "code", "n", "day", "program", "engine", "os", "arch", "lang"}


class Fake:
    """the server: answers as `mode` says (204, 400, 429 with Retry-After, 500, or hang), keeps every body it got"""

    def __init__(self):
        self.mode, self.retry, self.bodies, self.conns, self.paths = "204", None, [], 0, []
        fake = self

        class H(http.server.BaseHTTPRequestHandler):
            def setup(self):
                fake.conns += 1
                super().setup()

            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n)
                fake.paths.append(self.path)
                if fake.mode == "drop":   # PR13: closed without a word (as a line that drops the address)
                    return
                if fake.mode == "hang":
                    fake.bodies.append(raw)
                    time.sleep(30)
                    return
                fake.bodies.append(raw)
                code = int(fake.mode)
                self.send_response(code)
                if code == 429 and fake.retry is not None:
                    self.send_header("Retry-After", str(fake.retry))
                self.send_header("Content-Length", "0")
                self.end_headers()

        class S(socketserver.ThreadingMixIn, socketserver.TCPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.srv = S(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/r/v1"

    def reports(self):
        out = []
        for b in self.bodies:
            try:
                out += json.loads(b)["reports"]
            except Exception:
                pass
        return out

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def agree(c, reports=None, finish=True):
    """the agreement, then (unless finish is False) the first run finished: before it nothing is queued (PR-I2)"""
    docs = c.call("legal.get")["r"]["docs"]
    a = {"versions": {d["id"]: d["version"] for d in docs}}
    if reports is not None:
        a["reports"] = reports
    r = c.call("legal.agree", a)
    if finish and r.get("ok"):
        c.call("first.measure")
        c.call("first.finish")
    return r


def setup(scale=0.02, reports=None, children=None, before=None):
    """an engine that has agreed (unless reports == 'no-agree'), talking to a fresh fake server"""
    f = Fake()
    e = Engine(scale=scale, extra=["--report-url", f.url])
    e.start()
    c = e.chan()
    if reports != "no-agree":
        r = agree(c, reports)
        assert r.get("ok"), r
    if children is not None or before is not None:
        c.close()
        e.quit()
        if before:
            before(e)
        e.children = [e.child(*ch[:2], **(ch[2] if len(ch) > 2 else {})) for ch in (children or [])]
        e.start()
        c = e.chan()
    return f, e, c


def sig(r):
    m = f"{r['kind']}|{r['part']}|{r['code']}|{r['engine']}".encode()
    return hashlib.blake2b(m, digest_size=32).hexdigest()[:16]


def well_formed(r):
    return (set(r) == FIELDS and r["sig"] == sig(r) and isinstance(r["n"], (int, float)) and 1 <= r["n"] <= 1000
            and len(r["day"]) == 10 and r["os"].startswith(OS_FORM) and r["arch"] in ("x64", "arm64") and r["lang"] in ("en", "ar"))


def note(c, code=5):
    return c.call("report.note", {"kind": "frame.webview", "code": code})


def pr1():
    """a fake child's crash loop: one report with exactly section 3's fields, sent, 204, the queue empty, under "sent" """
    f, e, c = setup(children=[("member", "exit", {"arg": 9})])
    try:
        wait_for(lambda: "CRASH-LOOP member" in e.log(), 20)
        c.call("reports.kick")
        got = wait_for(lambda: f.reports(), 10)
        time.sleep(0.3)
        after = c.call("reports.get")["r"]
        rs = f.reports()
        one = rs[0] if rs else {}
        ok = (bool(got) and len(rs) == 1 and well_formed(one) and one["kind"] == "child.crash_loop" and one["part"] == "member"
              and one["code"] == "9" and f.paths == ["/r/v1"] and not after["queued"] and len(after["sent"]) == 1 and after["sent"][0] == one
              )
        report("PR1", ok, f"the server got {len(rs)} report(s): {json.dumps(one)}; the queue after: "
               f"{len(after['queued'])}, under sent: {len(after['sent'])}")
    finally:
        c.close(); e.close(); f.close()


def pr2():
    """the switch off: no connection, the queue emptied at once, a send under way cancelled; on again: a new fault is sent"""
    f, e, c = setup(scale=1.0)
    try:
        note(c)
        q1 = len(c.call("reports.get")["r"]["queued"])
        off = c.call("prefs.set", {"reports": False})["r"]["reports"]
        q2 = len(c.call("reports.get")["r"]["queued"])
        note(c, 6)
        c.call("reports.kick"); time.sleep(1.0)
        conns_off = f.conns
        q3 = len(c.call("reports.get")["r"]["queued"])
        # a send under way, then off
        c.call("prefs.set", {"reports": True})
        f.mode = "hang"
        note(c, 7)
        c.call("reports.kick")
        wait_for(lambda: f.bodies, 5)
        c.call("prefs.set", {"reports": False})
        cancelled = "a send under way stopped" in e.log()
        q4 = len(c.call("reports.get")["r"]["queued"])
        f.mode = "204"
        c.call("prefs.set", {"reports": True})
        note(c, 8)
        t0 = time.time()
        c.call("reports.kick")
        sent = wait_for(lambda: any(r["code"] == "8" for r in f.reports()), 10)
        took = time.time() - t0
        ok = q1 == 1 and off is False and q2 == 0 and conns_off == 0 and q3 == 0 and q4 == 0 and bool(sent) and cancelled and took < 5
        report("PR2", ok, f"queued {q1}; off: {off}, the queue {q2}; a fault and a kick while off: {conns_off} connection(s), queue {q3}; "
               f"off during a send that waited (its limit 15 s): stopped {cancelled}, queue {q4}; on again: the next fault sent {bool(sent)} "
               f"{took:.2f} s after the kick (the stopped send did not hold the sender)")
    finally:
        c.close(); e.close(); f.close()


def pr3():
    """before legal.agree, and after it until the first run is finished, a fault queues nothing and nothing is sent;
    once finished, it does"""
    f, e, c = setup(scale=1.0, reports="no-agree")
    try:
        note(c)
        q = c.call("reports.get")["r"]
        agree(c, finish=False)
        note(c)
        q2 = c.call("reports.get")["r"]
        c.call("reports.kick"); time.sleep(1.0)
        exists = os.path.exists(os.path.join(e.data, "reports.jsonl"))
        c.call("first.measure"); c.call("first.finish")
        note(c)
        q3 = c.call("reports.get")["r"]
        ok = (q["on"] is False and not q["queued"] and q2["on"] is False and not q2["queued"] and f.conns == 0 and not exists
              and q3["on"] is True and len(q3["queued"]) == 1)
        report("PR3", ok, f"before the agreement: on {q['on']}, queued {len(q['queued'])}; agreed, the first run not finished: on {q2['on']}, "
               f"queued {len(q2['queued'])}, a file {exists}, connections {f.conns}; finished: on {q3['on']}, queued {len(q3['queued'])}")
    finally:
        c.close(); e.close(); f.close()


def pr4():
    """the same fault fifty times: one report, n 50; twenty-five faults: twenty reports; one sent today is not queued again"""
    f, e, c = setup(scale=1.0)
    try:
        for _ in range(50):
            note(c, 5)
        q = c.call("reports.get")["r"]["queued"]
        for k in range(24):
            note(c, 100 + k)
        q2 = c.call("reports.get")["r"]["queued"]
        c.call("reports.kick")
        wait_for(lambda: len(f.reports()) >= 20, 10); time.sleep(0.3)
        rs = f.reports()
        note(c, 5); note(c, 300)
        again = c.call("reports.get")["r"]["queued"]
        ok = (len(q) == 1 and q[0]["n"] == 50 and len(q2) == 20 and len(rs) == 20 and all(well_formed(r) for r in rs)
              and "20 faults already today" in e.log() and not again)
        report("PR4", ok, f"fifty of one fault: {len(q)} report(s), n {q[0]['n'] if q else None}; then 24 others: {len(q2)} queued (20 a day); "
               f"the server got {len(rs)}, all well formed {all(well_formed(r) for r in rs)}; after it, the first fault again and a new one: "
               f"{len(again)} queued (sent today, and the day's twenty used)")
    finally:
        c.close(); e.close(); f.close()


def pr5():
    """500, then 429 with Retry-After, then no answer: kept, the backoff 2, 4 hours, Retry-After when longer; 400: dropped;
    a line older than seven days: dropped"""
    def old(e):
        line = {"at": time.time() - 8 * 86400, "r": {"sig": "0" * 16, "kind": "frame.unclean", "part": "frame", "code": "start", "n": 1,
                                                    "day": "2026-11-01", "program": "0.0.0", "engine": "0.1.9", "os": "windows 10.0.1",
                                                    "arch": "x64", "lang": "en"}}
        with open(os.path.join(e.data, "reports.jsonl"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")
    f, e, c = setup(before=old)
    try:
        c.call("reports.kick")
        dropped = wait_for(lambda: "older than seven days dropped" in e.log(), 5)
        conns0 = f.conns
        note(c)
        steps = []
        for mode, retry in (("500", None), ("429", 36000), ("hang", None)):
            f.mode, f.retry = mode, retry
            n = e.log().count("tried again in")
            c.call("reports.kick")
            wait_for(lambda: e.log().count("tried again in") > n, 8)
            steps.append(e.log().split("tried again in")[-1].split("\n")[0].strip())
        kept = len(c.call("reports.get")["r"]["queued"])
        f.mode = "400"
        n = len(f.bodies)
        c.call("reports.kick")
        wait_for(lambda: "refused by the server (400)" in e.log(), 8); time.sleep(0.2)
        after = len(c.call("reports.get")["r"]["queued"])
        ok = bool(dropped) and conns0 == 0 and steps == ["2 h", "10 h", "20 h"] and kept == 1 and after == 0 and len(f.bodies) > n
        report("PR5", ok, f"eight days old: dropped {bool(dropped)}, sent {conns0}; after 500, 429 (Retry-After 10 h), no answer: tried again in {steps}; "
               f"kept {kept}; after a 400: {after} queued")
    finally:
        c.close(); e.close(); f.close()


def pr6():
    """a folder with a user's name and Arabic letters, an owner, a conversation: none of it in any report or body"""
    f, e, c = setup(scale=1.0)
    try:
        own = c.call("id.owner.new")["r"]
        conv = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "orchid-lantern-5521"})
        note(c)
        c.call("report.note", {"kind": "frame.unclean"})
        c.call("reports.kick")
        wait_for(lambda: len(f.reports()) >= 2, 10)
        blob = b"".join(f.bodies)
        text = blob.decode("utf-8", "replace")
        user = os.environ.get("USERNAME", "")
        needles = [e.data, e.base, os.path.basename(e.data), "عربي", "بيانات", "orchid-lantern-5521", user, os.path.expanduser("~")]
        for k in ("owner", "pub", "key", "id"):
            v = own.get(k) if isinstance(own, dict) else None
            if isinstance(v, str) and len(v) >= 16:
                needles.append(v)
        found = [n for n in needles if n and (n in text or n.replace("\\", "\\\\") in text)]
        ok = len(f.reports()) == 2 and not found and all(well_formed(r) for r in f.reports()) and conv.get("ok")
        report("PR6", ok, f"{len(f.reports())} reports, {len(blob)} bytes; the path, the folder's Arabic name, the user's name, the home folder, "
               f"the owner's key and the conversation's title in them: {found or 'none'}")
    finally:
        c.close(); e.close(); f.close()


def pr7():
    """the engine killed, then started: engine.unclean queued"""
    f, e, c = setup(scale=1.0)
    try:
        c.close()
        e.p.kill(); e.p.wait(5)
        e.start()
        c = e.chan()
        q = c.call("reports.get")["r"]["queued"]
        ok = len(q) == 1 and q[0]["kind"] == "engine.unclean" and q[0]["part"] == "engine" and q[0]["code"] == "start"
        report("PR7", ok, f"after a kill and a start: {[(r['kind'], r['part'], r['code']) for r in q]}")
    finally:
        c.close(); e.close(); f.close()


def pr8():
    """a server that never answers: the engine's ops answer in their normal time while the send waits"""
    f, e, c = setup(scale=1.0)
    try:
        f.mode = "hang"
        note(c)
        c.call("reports.kick")
        wait_for(lambda: f.bodies, 5)
        times = []
        for _ in range(20):
            t0 = time.time(); r = c.call("state.get"); times.append(time.time() - t0)
            assert r.get("ok")
        worst = max(times)
        ok = worst < 0.25
        report("PR8", ok, f"while the send waited: 20 state.get, the slowest {worst * 1000:.0f} ms")
    finally:
        c.close(); e.close(); f.close()


def pr9():
    """report.note with any other kind, a code out of range or a word: bad_request; --report-url without --test refused"""
    f, e, c = setup(scale=1.0)
    try:
        bad = [c.call("report.note", a).get("err", {}).get("code") for a in
               ({"kind": "child.crash_loop", "code": 1}, {"kind": "frame.webview", "code": -1}, {"kind": "frame.webview", "code": 1.5},
                {"kind": "frame.webview", "code": "C:\\Users\\x"}, {"kind": "anything"})]
        q = c.call("reports.get")["r"]["queued"]
        import subprocess
        from engtest import EXE
        d = tempdir("dn-rep-")   # removed at the run's end (E.13)
        from engtest import WIN
        kw = {"creationflags": 0x08000000} if WIN else {}   # no window on Windows; Linux has no such flag (M5a)
        plain = subprocess.run([EXE, "--data", d, "--report-url", f.url], capture_output=True, timeout=20, **kw).returncode
        other = subprocess.run([EXE, "--data", d, "--test", "--report-url", "http://192.0.2.1:80/r/v1"], capture_output=True, timeout=20, **kw).returncode
        ok = bad == ["bad_request"] * 5 and not q and plain == 2 and other == 2
        report("PR9", ok, f"other kinds and codes: {bad}; queued {len(q)}; --report-url without --test: exit {plain}; to another host with --test: exit {other}")
    finally:
        c.close(); e.close(); f.close()


def pr10():
    """a test engine without --report-url sends nowhere: the fault stays queued, no send is tried"""
    e = Engine(scale=1.0)
    e.start()
    c = e.chan()
    try:
        agree(c)
        note(c)
        c.call("reports.kick"); time.sleep(1.5)
        q = c.call("reports.get")["r"]["queued"]
        log = e.log()
        tried = "REPORTS sent" in log or "no answer" in log or "the server answered" in log
        ok = len(q) == 1 and not tried
        report("PR10", ok, f"queued {len(q)}; a send tried: {tried}")
    finally:
        c.close(); e.close()


def pr11():
    """the release a report names: release.txt beside the engine, sent only in the server's form (each part 0 or 1 to 4
    digits, no leading zero), else 0.0.0; no file: 0.0.0"""
    import shutil
    import engtest
    got = []
    for text in ("0.1.0", "10.20.300", "0.01.2", "1.2.30000", "1.2", "1.2.3.4000", " 0.2.1\n", None):
        d = engtest.tempdir("dn-rel-")
        exe = os.path.join(d, "dn-engine.exe" if engtest.WIN else "dn-engine")   # its system's file name (M5a)
        shutil.copy(engtest.EXE, exe)
        if text is not None:
            with open(os.path.join(d, "release.txt"), "w", encoding="utf-8") as fh:
                fh.write(text)
        keep = engtest.EXE
        engtest.EXE = exe
        try:
            f, e, c = setup(scale=1.0)
        finally:
            engtest.EXE = keep
        try:
            note(c)
            got.append(c.call("reports.get")["r"]["queued"][0]["program"])
        finally:
            c.close(); e.close(); f.close()
            shutil.rmtree(d, ignore_errors=True)
    want = ["0.1.0", "10.20.300", "0.0.0", "0.0.0", "0.0.0", "0.0.0", "0.2.1", "0.0.0"]
    report("PR11", got == want, f"release.txt 0.1.0, 10.20.300, 0.01.2, 1.2.30000, 1.2, 1.2.3.4000, ' 0.2.1', none: {got}")


def pr12():
    """two addresses (problems-spec 3): the first unreachable, the second takes the body in the same try; the first
    answering 500, the second is not tried"""
    import socket
    s = socket.socket(); s.bind(("127.0.0.1", 0)); dead = s.getsockname()[1]; s.close()   # a port nobody listens on
    out = []
    for first in ("dead", "500"):
        f1, f2 = Fake(), Fake()
        f1.mode = "500"
        url1 = f"http://127.0.0.1:{dead}/r/v1" if first == "dead" else f1.url
        e = Engine(scale=1.0, extra=["--report-url", url1, "--report-url2", f2.url])
        e.start()
        c = e.chan()
        try:
            agree(c)
            note(c)
            c.call("reports.kick")
            wait_for(lambda: "REPORTS sent" in e.log() or "tried again in" in e.log(), 20)
            time.sleep(0.3)
            out.append((first, len(f1.reports()), len(f2.reports()), len(c.call("reports.get")["r"]["queued"])))
        finally:
            c.close(); e.close(); f1.close(); f2.close()
    ok = out == [("dead", 0, 1, 0), ("500", 1, 0, 1)]
    report("PR12", ok, f"(the first, reports at the first, at the second, still queued): {out}")


def pr13():
    """P34 (program-spec 42.1's rule 2): the first address closing every connection without a word: the first try asks
    it once and the second takes the body; the next try goes to the second only"""
    f1, f2 = Fake(), Fake()
    f1.mode = "drop"
    e = Engine(scale=1.0, extra=["--report-url", f1.url, "--report-url2", f2.url])
    e.start()
    c = e.chan()
    try:
        agree(c)
        note(c, 5)
        c.call("reports.kick")
        wait_for(lambda: e.log().count("REPORTS sent") >= 1, 20)
        time.sleep(0.3)
        a = (f1.conns, len(f2.reports()))
        note(c, 6)
        c.call("reports.kick")
        wait_for(lambda: e.log().count("REPORTS sent") >= 2, 20)
        time.sleep(0.3)
        b = (f1.conns, len(f2.reports()))
        turned = e.log().count("asked first from now on")
        ok = a == (1, 1) and b == (1, 2) and turned == 1
        report("PR13", ok, f"(the first's connections, reports at the second): after the first try {a}, after the next {b}; 'asked first' lines: {turned}")
    finally:
        c.close(); e.close(); f1.close(); f2.close()


def pr14():
    """(P91, E.20 (e)) report.note from the page: page.unknown_why, part pair, code home then new: one report each of
    exactly those words, sent as any other; a wrong part, a wrong code (a why's own word among them), no part or no
    code: bad_request, nothing queued"""
    f, e, c = setup(scale=1.0)
    try:
        k = "page.unknown_why"
        bad = [c.call("report.note", a).get("err", {}).get("code") for a in
               ({"kind": k, "part": "ask", "code": "home"}, {"kind": k, "part": "pair", "code": "a word unknown"},
                {"kind": k, "part": "pair", "code": "other"}, {"kind": k, "code": "home"}, {"kind": k, "part": "pair"},
                {"kind": k, "part": "pair", "code": 1}, {"kind": k, "part": ["pair"], "code": "home"})]
        q0 = c.call("reports.get")["r"]["queued"]
        good = ["err" not in c.call("report.note", {"kind": k, "part": "pair", "code": s}) for s in ("home", "new")]
        q = c.call("reports.get")["r"]["queued"]
        got = sorted((r["kind"], r["part"], r["code"]) for r in q)
        c.call("reports.kick")
        wait_for(lambda: len(f.reports()) >= 2, 10)
        sent = sorted((r["kind"], r["part"], r["code"]) for r in f.reports())
        want = [(k, "pair", "home"), (k, "pair", "new")]
        ok = (bad == ["bad_request"] * 7 and not q0 and good == [True, True] and got == want and sent == want
              and all(well_formed(r) for r in f.reports()))
        report("PR14", ok, f"refused: {bad}; queued before {len(q0)}; the two notes {good}; queued {got}; the server got {sent}")
    finally:
        c.close(); e.close(); f.close()


TESTS = {"PR1": pr1, "PR2": pr2, "PR3": pr3, "PR4": pr4, "PR5": pr5, "PR6": pr6, "PR7": pr7, "PR8": pr8, "PR9": pr9, "PR10": pr10, "PR11": pr11, "PR12": pr12, "PR13": pr13, "PR14": pr14}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
