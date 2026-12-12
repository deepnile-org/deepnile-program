#!/usr/bin/env python3
"""The window's frame on Linux (docs/program-spec.md 75 and 80): section 27's cases as Linux has them, and Linux's own,
through the frame's test hook (--test only) and the suite's own X server. Run by run_shell_linux.sh, which starts an Xvfb
of its own and fake_wm.py in it (its compositor's part on, so GTK draws its shadow), so no window reaches a real screen.
The tray's cases use the run's own D-Bus daemon (nothing activatable on it) and the suite's fake watcher (fake_sni.py).
The engine is tools/engine's (DN_ENGINE), started by the engine suite's helpers. SH29-SH32 and SHL23 are the invite
link's (program-spec 137.4): the link start and the first frame's socket lines; SH30 needs an engine that has Friends.
SH33-SH36 and SHL24 are the keyed invite link's (program-spec 140.5 to 140.7): they, and SH32's bound of 139 bytes,
need the frame of round P143 or later. SH37-SH42 and SHL25 (round P145, written and not run) are the Credits place's
address link (program-spec 142) and its socket lines, a link while the installer's window is the first frame, the hold
of a link no page took (with the test switch DN_TEST_LINK_HOLD_MS) and the log's line when the page takes a link: they
need the frame of round P145 or later.

    bash tools/app/test/run_shell_linux.sh OUT [SH1 ...]
"""
import http.server
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
sys.path.insert(0, HERE)
from engtest import Chan, Engine, report, run, tempdir, wait_for  # noqa: E402
from linuxpage import Hook, Page, X, compose, write_png  # noqa: E402

SHELL = os.environ.get("DN_SHELL") or "/home/dn/p60-shell/dn-shell"
ENGINE = os.environ.get("DN_ENGINE") or "/home/dn/p60-engine/dn-engine"
UI = os.path.join(ROOT, "tools", "app", "ui")
WMLOG = os.environ.get("DN_WM_LOG", "")
OUT = os.environ.get("DN_OUT") or tempdir("p60-out-")
SHOTS = os.environ.get("DN_SHOTS", "")
XS = None
# the frame's own environment: the suite's display, and a session bus that is not there (never the user's: P60's fault
# of 28 Nov); the suite itself and the engines it starts have neither, as run_linux.sh's file mode. The tray's cases give
# their frames the run's own bus (TRAY_BUS: nothing activatable on it). The frames' system bus is not there either, and
# their XDG folders are the run's own (DN_XDG): a save window or a print to a file never writes in the user's home.
XDISPLAY = os.environ.get("DN_X_DISPLAY", "")
NO_BUS = os.environ.get("DN_NO_BUS", "unix:path=/nonexistent/dn-no-session-bus")
NO_SYSTEM_BUS = os.environ.get("DN_NO_SYSTEM_BUS", "unix:path=/nonexistent/dn-no-system-bus")
TRAY_BUS = os.environ.get("DN_TRAY_BUS", "")
XDG = os.environ.get("DN_XDG", "")
for k in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
    os.environ.pop(k, None)
WORDS = ("abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid "
         "acoustic acquire across act action actor actress actual").split()


def frame_env(bus=None):
    e = dict(os.environ, DISPLAY=XDISPLAY, DBUS_SESSION_BUS_ADDRESS=bus or NO_BUS, DBUS_SYSTEM_BUS_ADDRESS=NO_SYSTEM_BUS, GDK_BACKEND="x11")
    if XDG:
        e.update(XDG_CONFIG_HOME=XDG + "/config", XDG_DATA_HOME=XDG + "/data", XDG_CACHE_HOME=XDG + "/cache", XDG_STATE_HOME=XDG + "/state")
    return e


def xs():
    global XS
    if XS is None:
        XS = X()
    return XS


def wait_js(page, expr, timeout_ms=10000):
    t0 = time.time()
    while time.time() - t0 < timeout_ms / 1000:
        try:
            if page.evaluate(expr):
                return True
        except Exception:
            pass
        time.sleep(0.05)
    raise TimeoutError(expr)


def wm_events(since=0):
    """the window manager's log from line `since`"""
    if not WMLOG or not os.path.exists(WMLOG):
        return []
    with open(WMLOG, encoding="utf-8") as f:
        return [json.loads(ln) for ln in f.read().splitlines()[since:] if ln.strip()]


def wm_mark():
    return len(wm_events())


class Shell:
    def __init__(self, data, page="shell/index.html", extra=(), ui=UI, test=True, bus=None, env=None):
        self.data, self.page_path, self.extra, self.ui, self.test, self.bus = data, page, list(extra), ui, test, bus
        self.env = env or {}                     # the frame's environment beside frame_env's (SHL16: its own data home)
        self.p = self.hook = self.page = None

    def args(self):
        scheme = ["--test-scheme", "light"] if self.test and "--test-scheme" not in self.extra else []   # no portal asked
        return [SHELL, "--data", self.data, "--ui", self.ui, "--engine", ENGINE, "--page", self.page_path] + (["--test"] if self.test else []) + scheme + self.extra

    def start(self, connect=True):
        out = open(os.path.join(OUT, "frames.txt"), "a", encoding="utf-8")
        out.write(f"\n== {time.strftime('%H:%M:%S')} {' '.join(self.args()[3:])}{' (the tray bus)' if self.bus else ''}\n")
        out.flush()
        self.p = subprocess.Popen(self.args(), stdout=out, stderr=subprocess.STDOUT, start_new_session=True, env=dict(frame_env(self.bus), **self.env))
        out.close()
        if connect:
            try:
                self.hook = Hook(self.data)
                self.page = Page(self.hook, xs())
                wait_js(self.page, "window.DNE !== undefined", 15000)
            except Exception:
                self.close()
                raise
        return self

    def win(self):
        return self.hook.window()

    def log(self):
        d = os.path.join(self.data, "logs")
        out = ""
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if fn.startswith("shell-"):
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    out += f.read()
        return out

    def geometry(self):
        """the window's own rectangle on the screen, without GTK's shadow (80.1)"""
        return xs().content(int(self.win()["xid"]))

    def outer(self):
        """the X window's whole rectangle: GTK's shadow included"""
        return xs().geometry(int(self.win()["xid"]))

    def fly(self):
        return self.hook.ask({"do": "fly"})

    def fly_js(self, body, timeout=20):
        return self.hook.ask({"js": body, "view": "fly"}, timeout)

    def toplevels(self):
        return self.hook.ask({"do": "toplevels"})["windows"]

    def screen_point(self, cx, cy):
        g = self.geometry()
        return g[0] + cx, g[1] + cy

    def close(self):
        if self.hook:
            self.hook.close()
            self.hook = None
        if self.p and self.p.poll() is None:
            self.p.send_signal(signal.SIGTERM)       # the frame's clean end (the session's)
            try:
                self.p.wait(10)
            except Exception:
                self.p.kill()
                self.p.wait(5)


def up(sh, timeout=10000):
    """the page's engine up and every script of the page run (the hook may run code between two scripts' loads)"""
    wait_js(sh.page, "DNE.state === 'up' && document.readyState === 'complete'", timeout)


def quit_engine_of(data):
    try:
        c = Chan(open(os.path.join(data, "run", "channel"), encoding="utf-8").read().strip())
        c.hello(open(os.path.join(data, "run", "token"), encoding="utf-8").read().strip())
        c.call("engine.quit")
        c.close()
        time.sleep(1)
    except Exception:
        pass


# ---------------------------------------------------------------- section 27's cases

def sh1():
    """the page cannot speak to the engine without the frame: it holds no token and its own hello is refused"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        r = s.page.evaluate("""() => new Promise(res => { chrome.webview.addEventListener('message', function f(ev) {
              if (ev.data && ev.data.re === 777) { chrome.webview.removeEventListener('message', f); res(ev.data); } });
              chrome.webview.postMessage({id: 777, op: 'hello', a: {token: 'guess', majors: [1]}}); })""")
        ok_call = s.page.evaluate("DNE.call('state.get').then(m => m.ok)")
        report("SH1", r["ok"] is False and r["err"]["code"] == "bad_request" and ok_call,
               f"the page's own hello: {r['err']['code']}; its requests go only through the frame: state.get ok {ok_call}")
    finally:
        s.close()
        e.close()


def sh2():
    """no token or key is in anything the page holds or receives, nor in the frame's log, command line or environment"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        got = s.page.evaluate("""async () => { const seen = []; const f = ev => seen.push(JSON.stringify(ev.data));
              chrome.webview.addEventListener('message', f);
              for (const op of ['state.get', 'prefs.get', 'legal.get', 'log.tail', 'diag.make']) await DNE.call(op, op === 'log.tail' ? {lines: 500} : {});
              chrome.webview.removeEventListener('message', f);
              let store = ''; try { for (let i = 0; i < localStorage.length; i++) store += localStorage.key(i) + localStorage.getItem(localStorage.key(i)); } catch (x) {}
              return {seen: seen.join('\\n'), html: document.documentElement.outerHTML, store: store}; }""")
        tok = e.token
        pid = s.p.pid
        got["frame log"] = s.log()
        got["frame command line"] = open(f"/proc/{pid}/cmdline", "rb").read().decode("utf-8", "replace")
        got["frame environment"] = open(f"/proc/{pid}/environ", "rb").read().decode("utf-8", "replace")
        where = [k for k, v in got.items() if tok in v]
        report("SH2", not where and len(got["seen"]) > 200,
               f"{got['seen'].count(chr(10)) + 1} messages, the page's HTML and storage, the frame's log, command line and environment searched for the token: found in {where or 'none'}")
    finally:
        s.close()
        e.close()


def sh3():
    """with no engine the page shows F01; "Start it" brings the engine up and the page to up; that engine has no
    terminal and a session of its own (LX-I6)"""
    e = Engine()            # not started: the frame starts it
    s = None
    try:
        os.makedirs(e.data, exist_ok=True)
        s = Shell(e.data).start()
        wait_js(s.page, "!document.getElementById('down').hidden")
        text = s.page.evaluate("document.querySelector('#down b').textContent")
        s.page.click("#start")
        up(s, 20000)
        log = s.log()
        m = re.findall(r"started by the page's request, pid (\d+)", log)
        tty = sid = None
        if m:
            st = open(f"/proc/{m[-1]}/stat").read().rsplit(")", 1)[1].split()
            sid, tty = int(st[3]), int(st[4])         # the session and the terminal (fields 6 and 7)
        own = bool(m) and sid == int(m[-1]) and tty == 0
        report("SH3", "isn't running" in text and bool(m) and own,
               f"the page said: '{text}'; after 'Start it' the frame started the engine (pid {m[-1] if m else '?'}: its session {sid}, its terminal {tty}) and the page is up")
    finally:
        if s:
            s.close()
        quit_engine_of(e.data)
        e.close()


def sh4():
    """language and direction switch live and are kept in the engine"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        s.page.click("#lang button[data-v=ar]")
        wait_js(s.page, "document.documentElement.dir === 'rtl'", 3000)
        words = s.page.evaluate("document.querySelector('[data-t=\"pc.t\"]').textContent")
        time.sleep(0.3)
        c = e.chan()
        kept = c.call("prefs.get")["r"]["language"]
        s.page.click("#theme button[data-v=dark]")
        th = s.page.evaluate("document.documentElement.getAttribute('data-theme')")
        time.sleep(0.3)
        kept_th = c.call("prefs.get")["r"]["theme"]
        c.close()
        s.page.click("#lang button[data-v=en]")
        back = wait_js(s.page, "document.documentElement.dir === 'ltr'", 3000)
        report("SH4", words == "هذا الجهاز" and kept == "ar" and th == "dark" and kept_th == "dark" and bool(back),
               f"Arabic: right to left, '{words}', kept by the engine: {kept}; night: {th}, kept: {kept_th}; back to English, left to right")
    finally:
        s.close()
        e.close()


def sh5():
    """every control of the page is reached by the keyboard (the real Tab key, through the X server)"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        wait_for(lambda: s.win()["active"], 5)
        s.page.wait_for_timeout(300)
        want = s.page.evaluate("[...document.querySelectorAll('button:not([disabled])')].filter(b => b.getClientRects().length).length")
        seen = set()
        for _ in range(want * 2 + 5):
            s.page.keyboard.press("Tab")
            k = s.page.evaluate("document.activeElement && document.activeElement.tagName === 'BUTTON' ? [...document.querySelectorAll('button')].indexOf(document.activeElement) : -1")
            if k >= 0:
                seen.add(k)
        report("SH5", len(seen) >= want, f"Tab reached {len(seen)} of the {want} controls shown (the window active: {s.win()['active']})")
    finally:
        s.close()
        e.close()


class Catch:
    """a loopback server of the suite's own: every request that reaches it is counted (none may)"""
    def __init__(self):
        hits = self.hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"x")

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


def sh7():
    """a navigation, a new window or a request to any other address is refused; nothing reaches a server"""
    e = Engine().start()
    s = Shell(e.data).start()
    srv = Catch()
    try:
        up(s)
        u = f"http://127.0.0.1:{srv.port}"
        before = s.log().count("REFUSED")
        s.page.evaluate(f"window.open('{u}/window', '_blank')")                 # the content filter's: a pop-up load
        s.page.evaluate("window.open('data:text/html,a new window', '_blank')")  # one the filter does not match: the policy's
        s.page.evaluate(f"setTimeout(() => {{ location.href = '{u}/navigation'; }}, 10)")
        time.sleep(1.0)
        url = s.page.url
        fetched = s.page.evaluate(f"fetch('{u}/fetch').then(() => 'reached', e => 'refused')")
        time.sleep(0.5)
        log = s.log()
        n = log.count("REFUSED") - before
        ok = url.startswith("deepnile://app/") and fetched == "refused" and "a new window" in log and "a navigation away" in log and not srv.hits
        said = [ln.split(" ", 1)[1] for ln in log.splitlines() if " REFUSED " in ln]
        report("SH7", ok, f"after a new window and a navigation to another address the page is still {url}; a fetch: {fetched}; the frame refused {n} things ({said[-3:]}); the loopback server saw {srv.hits or 'nothing'}")
    finally:
        srv.close()
        s.close()
        e.close()


def sh8():
    """a second start brings the first window forward and ends; a second --background start ends at once"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        t0 = time.time()
        p2 = subprocess.run([SHELL, "--data", e.data, "--ui", UI, "--engine", ENGINE], timeout=15, capture_output=True, env=frame_env())
        took = time.time() - t0
        still = s.p.poll() is None
        t1 = time.time()
        p3 = subprocess.run([SHELL, "--data", e.data, "--ui", UI, "--engine", ENGINE, "--background"], timeout=15, capture_output=True, env=frame_env())
        took3 = time.time() - t1
        log = s.log()
        ok = p2.returncode == 0 and took < 5 and still and "a second start brought the first window forward" in log \
            and p3.returncode == 0 and took3 < 2 and "a second start in the background" in log and s.win()["visible"]
        report("SH8", ok, f"the second start ended {p2.returncode} in {took:.2f} s; the first window still open: {still}; a second --background start ended {p3.returncode} in {took3:.2f} s")
    finally:
        s.close()
        e.close()


def sh9():
    """no system caption: the window decorated by GTK with an empty title bar of no height (80.1), the web view the whole
    page rectangle; the page's buttons maximize (the window manager's state and the glyph; no shadow then), restore,
    minimize (iconic) and close the window"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        w = s.win()
        g0 = s.geometry()
        whole = w["view_w"] == w["w"] and w["view_h"] == w["h"] and w["titlebar_h"] == 0 and w["decorated"] and w["csd"]
        m0 = wm_mark()
        s.page.click("#w-max")
        zoomed = wait_for(lambda: s.win()["maximized"], 3)
        glyph = wait_js(s.page, "document.querySelector('#w-max dn-icon').getAttribute('name') === 'win-restore'", 3000)
        wait_for(lambda: xs().frame_extents(int(w["xid"])) == (0, 0, 0, 0), 3)
        gmax = s.geometry()
        ext_max = xs().frame_extents(int(w["xid"]))
        s.page.click("#w-max")
        restored = wait_for(lambda: not s.win()["maximized"], 3)
        g1 = s.geometry()
        s.page.click("#w-min")
        iconic = wait_for(lambda: s.win()["minimized"], 3)
        xs().activate(int(w["xid"]))                     # back, as the desktop's list of windows does it
        back = wait_for(lambda: not s.win()["minimized"] and s.win()["mapped"], 3)
        evs = [x["ev"] for x in wm_events(m0)]
        s.page.click("#w-close")
        code = s.p.wait(10)
        ok = whole and bool(zoomed) and glyph and gmax[2:] == xs().size and ext_max == (0, 0, 0, 0) and bool(restored) and g1 == g0 \
            and bool(iconic) and bool(back) and code == 0 and "iconify" in evs
        report("SH9", ok, f"decorated {w['decorated']} (GTK's {'csd' if w['csd'] else 'solid-csd' if w['solid_csd'] else 'none'}), its title bar {w['titlebar_h']} px; "
               f"the view {w['view_w']}x{w['view_h']} of the window {w['w']}x{w['h']}; maximize {bool(zoomed)} "
               f"(the screen's {gmax[2:]}, the shadow {ext_max}, the glyph turns to restore {glyph}), restore {bool(restored)} (at {g1[:2]}, was {g0[:2]}), minimize {bool(iconic)}, back {bool(back)}; "
               f"the window manager took {evs}; close: exit {code}")
    finally:
        s.close()
        e.close()


def sh14():
    """--background: no window shown, the page loaded; a second start shows it within 300 ms of its request"""
    e = Engine().start()
    s = Shell(e.data, extra=["--background"]).start()
    try:
        wait_for(lambda: "READY" in s.log(), 15)
        w = s.win()
        hidden = not w["visible"] and not w["mapped"]
        state = s.page.evaluate("document.visibilityState")
        p2 = subprocess.run([SHELL, "--data", e.data, "--ui", UI, "--engine", ENGINE], timeout=15, capture_output=True, env=frame_env())
        shown = wait_for(lambda: s.win()["mapped"], 5)
        wait_for(lambda: "OPENED" in s.log(), 5)
        ms = [int(x) for x in re.findall(r"OPENED (\d+) ms", s.log())]
        state2 = s.page.evaluate("document.visibilityState")
        ok = hidden and p2.returncode == 0 and bool(shown) and ms and ms[-1] < 300
        report("SH14", ok, f"in the background: shown {not hidden}, the page {state}; a second start ended {p2.returncode}, the window shown {bool(shown)} "
               f"{ms[-1] if ms else '?'} ms after its request, the page {state2}")
    finally:
        s.close()
        e.close()


def sh16():
    """in the background the close hides the window: the frame and the engine go on"""
    e = Engine().start()
    s = Shell(e.data, extra=["--background"]).start()
    try:
        wait_for(lambda: "READY" in s.log(), 15)
        subprocess.run([SHELL, "--data", e.data, "--ui", UI, "--engine", ENGINE], timeout=15, capture_output=True, env=frame_env())
        wait_for(lambda: s.win()["mapped"], 5)
        up(s)
        s.page.click("#w-close")
        hid = wait_for(lambda: not s.win()["visible"], 3)
        time.sleep(0.5)
        alive = s.p.poll() is None and e.p.poll() is None
        st = s.page.evaluate("DNE.state")
        report("SH16", bool(hid) and alive and st == "up" and "HIDDEN" in s.log(),
               f"the close hid the window: {bool(hid)}; the frame and the engine go on: {alive}; the page's engine: {st}")
    finally:
        s.close()
        e.close()


def agreed_engine():
    """an engine whose first run is finished (problem reports wait for it, problems-spec 4)"""
    e = Engine().start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    c.call("first.measure")
    c.call("first.finish")
    return e, c


def queued(c, kind):
    return [r for r in c.call("reports.get")["r"]["queued"] if r["kind"] == kind]


def sh20():
    """problems-spec 2: a frame that did not end cleanly is noted at its next start (frame.unclean); a clean end is not"""
    e, c = agreed_engine()
    s = s2 = s3 = None
    try:
        s = Shell(e.data).start()
        up(s)
        s.hook.close()
        s.p.kill()
        s.p.wait(5)
        s2 = Shell(e.data).start()
        up(s2)
        first = wait_for(lambda: queued(c, "frame.unclean"), 10)
        s2.close()
        s3 = Shell(e.data).start()
        up(s3)
        time.sleep(1.0)
        after = queued(c, "frame.unclean")
        ok = bool(first) and len(after) == 1 and after[0]["n"] == 1 and after[0]["part"] == "frame" and after[0]["code"] == "start"
        report("SH20", ok, f"after a kill: {[(r['kind'], r['n']) for r in first or []]}; after a clean close and a start: {[(r['kind'], r['n']) for r in after]}")
    finally:
        for x in (s3, s2):
            if x:
                x.close()
        c.close()
        e.close()


def web_processes(pid):
    """the frame's WebKit web processes: its descendants named WebKitWebProcess (under bwrap's sandbox a grandchild)"""
    kids, names = {}, {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            st = open(f"/proc/{d}/stat").read()
        except OSError:
            continue
        names[int(d)] = st[st.index("(") + 1:st.rindex(")")]
        kids.setdefault(int(st[st.rindex(")") + 2:].split()[1]), []).append(int(d))
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        for c in kids.get(p, []):
            todo.append(c)
            if names.get(c, "").startswith("WebKitWebProces"):
                out.append(c)
    return out


def sh21():
    """problems-spec 2: the page's process lost (killed): noted as frame.webview, the page back"""
    e, c = agreed_engine()
    s = Shell(e.data).start()
    try:
        up(s)
        procs = web_processes(s.p.pid)
        for p in procs:
            os.kill(p, signal.SIGKILL)
        noted = wait_for(lambda: queued(c, "frame.webview"), 10)
        back = False
        t0 = time.time()
        while time.time() - t0 < 15 and not back:
            try:
                back = bool(s.page.evaluate("window.DNE !== undefined && DNE.state === 'up'"))
            except Exception:
                pass
            time.sleep(0.3)
        r = noted[0] if noted else {}
        ok = bool(procs) and bool(noted) and r.get("part") == "frame" and r.get("code") == "1" and back and "WEBVIEW" in s.log()
        report("SH21", ok, f"the web processes killed: {len(procs)}; noted: {[(x['kind'], x['code']) for x in noted or []]}; the page back and talking to the engine: {back}")
    finally:
        s.close()
        c.close()
        e.close()


# ---------------------------------------------------------------- Linux's own

DRAG_POINT = """() => { const bar = document.getElementById('bar'), r = bar.getBoundingClientRect();
  const nd = '.f-win, .m-menu-btn, dn-chain, button, a[href], input, select, textarea, [tabindex], [role=button], [contenteditable]';
  for (let f = 0.30; f < 0.95; f += 0.05) { const x = r.left + r.width * f, y = r.top + r.height / 2, el = document.elementFromPoint(x, y);
    if (el && bar.contains(el) && !el.closest(nd)) return [x, y]; }
  return null; }"""


def counting(s):
    s.page.evaluate("""() => { window.__downs = 0; window.__menus = 0;
        document.addEventListener('mousedown', () => window.__downs++, true);
        document.addEventListener('contextmenu', () => window.__menus++, true); return true; }""")


def shl1():
    """LX-I3: a drag in the bar moves the window (the window manager asked a move); a press on a bar button clicks it
    and moves nothing; a double click maximizes and restores; the right button asks the window menu; the bottom-right
    corner resizes; a press in the page reaches the page; in Arabic the same; frame.js's no-drag list holds the CSS's"""
    e = Engine().start()
    s = Shell(e.data).start()
    out = []
    ok = True
    try:
        up(s)
        X_ = xs()
        wait_for(lambda: s.win()["regions"] > 0, 5)
        counting(s)
        time.sleep(0.3)
        g0 = s.geometry()
        px, py = s.page.evaluate(DRAG_POINT)
        m = wm_mark()
        X_.drag(g0[0] + px, g0[1] + py, 60, 40)
        g1 = wait_for(lambda: (s.geometry() if s.geometry()[:2] != g0[:2] else None), 3) or s.geometry()
        moved = [x for x in wm_events(m) if x["ev"] == "moveresize"]
        downs = s.page.evaluate("window.__downs")
        a = g1[:2] == (g0[0] + 60, g0[1] + 40) and moved and moved[0]["dir"] == 8 and downs == 0
        ok &= bool(a)
        out.append(f"the drag: from {g0[:2]} to {g1[:2]}, the manager asked {[x['dir'] for x in moved]}, the page saw {downs} presses")
        # a press on a button in the bar is the button's
        r = s.page.rect("#w-max")
        m = wm_mark()
        X_.click(g1[0] + r[0] + r[2] / 2, g1[1] + r[1] + r[3] / 2)
        mx = wait_for(lambda: s.win()["maximized"], 3)
        no_move = not [x for x in wm_events(m) if x["ev"] == "moveresize"]
        downs2 = s.page.evaluate("window.__downs")
        s.page.click("#w-max")
        wait_for(lambda: not s.win()["maximized"], 3)
        b = bool(mx) and no_move and downs2 == 1
        ok &= b
        out.append(f"a press on the maximize button: maximized {bool(mx)}, no move asked {no_move}, the page saw it {downs2 == 1}")
        # a double click in the bar (half a second after the restore, as a hand would)
        time.sleep(0.5)
        g = s.geometry()
        X_.click(g[0] + px, g[1] + py, n=2)
        dmx = wait_for(lambda: s.win()["maximized"], 3)
        gm = s.geometry()
        time.sleep(0.5)
        X_.click(gm[0] + px, gm[1] + py, n=2)
        drs = wait_for(lambda: not s.win()["maximized"], 3)
        c_ = bool(dmx) and bool(drs)
        ok &= c_
        out.append(f"double clicks in the bar at {g[:2]}: maximized {bool(dmx)}, restored {bool(drs)} (the presses the frame saw: {s.win()['presses']}; the window {g} then {gm} then {s.geometry()})")
        # the right button: the desktop's window menu, not the page's
        g = s.geometry()
        m = wm_mark()
        X_.click(g[0] + px, g[1] + py, b=3)
        menu = wait_for(lambda: [x for x in wm_events(m) if x["ev"] == "window-menu"], 3)
        pm = s.page.evaluate("window.__menus")
        d_ = bool(menu) and pm == 0
        ok &= d_
        out.append(f"the right button in the bar: the window menu asked {bool(menu)}, the page's menu event {pm}")
        # the bottom-right corner resizes from there, 3 px outside the page: GTK's edge in its shadow (80.1), whose press
        # the frame takes itself on X11 (108.4), so its own resizes grow by one
        g = s.geometry()
        m = wm_mark()
        ours = s.win()["resizes"]
        X_.drag(g[0] + g[2] + 3, g[1] + g[3] + 3, 50, 30)
        g2 = wait_for(lambda: (s.geometry() if s.geometry()[2:] != g[2:] else None), 3) or s.geometry()
        rz = [x for x in wm_events(m) if x["ev"] == "moveresize"]
        e_ = g2[2:] == (g[2] + 50, g[3] + 30) and rz and rz[0]["dir"] == 4 and s.win()["resizes"] == ours + 1
        ok &= bool(e_)
        out.append(f"the corner (GTK's edge in the shadow, the frame's press on X11): {g[2:]} to {g2[2:]}, the manager asked {[x['dir'] for x in rz]}, the frame's own resizes {s.win()['resizes'] - ours}")
        # a press in the page below the bar is the page's
        g = s.geometry()
        before = s.page.evaluate("window.__downs")
        m = wm_mark()
        X_.click(g[0] + g[2] / 2, g[1] + 200)
        after = s.page.evaluate("window.__downs")
        f_ = after == before + 1 and not [x for x in wm_events(m) if x["ev"] == "moveresize"]
        ok &= f_
        out.append(f"a press below the bar reached the page: {after - before}")
        # in Arabic: the buttons at the left, the regions told again, the drag still a move
        n0 = s.win()["regions"]
        s.page.click("#lang button[data-v=ar]")
        wait_js(s.page, "document.documentElement.dir === 'rtl'", 3000)
        wait_for(lambda: s.win()["regions"] > n0, 3)
        rc = s.page.rect("#w-close")
        px2, py2 = s.page.evaluate(DRAG_POINT)
        g = s.geometry()
        m = wm_mark()
        X_.drag(g[0] + px2, g[1] + py2, -30, 20)
        g3 = wait_for(lambda: (s.geometry() if s.geometry()[:2] != g[:2] else None), 3) or s.geometry()
        g_ = rc[0] < 200 and g3[:2] == (g[0] - 30, g[1] + 20)
        ok &= g_
        out.append(f"in Arabic: the close button at x {rc[0]:.0f}, the drag from {g[:2]} to {g3[:2]}")
        s.page.click("#lang button[data-v=en]")
        # frame.js's no-drag list holds every selector the CSS marks no-drag
        css_sel = set()
        for dp, _dn, files in os.walk(UI):
            for fn in files:
                if fn.endswith(".css") and "vendor" not in dp:
                    t = open(os.path.join(dp, fn), encoding="utf-8").read()
                    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", t):
                        if re.search(r"(?<![-\w])app-region:\s*no-drag", body):
                            css_sel.update(x.strip().split()[-1] for x in sel.split(",") if x.strip())   # the element itself
        fj = open(os.path.join(UI, "shell", "frame.js"), encoding="utf-8").read()
        nd = re.search(r'var NODRAG = "([^"]+)"', fj).group(1)
        missing = [c for c in css_sel if c not in [x.strip() for x in nd.split(",")]]
        h_ = not missing and css_sel
        ok &= bool(h_)
        out.append(f"the CSS's no-drag selectors {sorted(css_sel)} all in frame.js's list: {not missing}")
        report("SHL1", ok, "; ".join(out))
    except Exception:
        if out:
            print("SHL1 so far: " + "; ".join(out))
        raise
    finally:
        s.close()
        e.close()


def shl2():
    """LX-I5: the ground before the page paints, from the desktop's scheme (--test-scheme for the portal), and the page's
    own Night"""
    e = Engine().start()
    out, ok = [], True
    try:
        for scheme, want in (("dark", "#0E1116"), ("light", "#FFFFFF")):
            s = Shell(e.data, extra=["--test-scheme", scheme]).start()
            try:
                up(s)
                g = s.hook.ask({"do": "ground"})
                mm = s.page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches")
                # the page in "System" follows the desktop: its theme message gives the same ground
                good = g["view"] == want and g["window"] == ("night" if scheme == "dark" else "day") and mm == (scheme == "dark")
                ok &= good
                out.append(f"{scheme}: the view {g['view']}, the window {g['window']}, the page's prefers-color-scheme dark {mm}")
                if scheme == "light":
                    s.page.click("#theme button[data-v=dark]")
                    night = wait_for(lambda: s.hook.ask({"do": "ground"})["view"] == "#0E1116", 3)
                    s.page.click("#theme button[data-v=system]")
                    day = wait_for(lambda: s.hook.ask({"do": "ground"})["view"] == "#FFFFFF", 3)
                    ok &= bool(night) and bool(day)
                    out.append(f"the page's Night: the ground at night {bool(night)}, back to System: day {bool(day)}")
            finally:
                s.close()
        report("SHL2", ok, "; ".join(out))
    finally:
        e.close()


NOCSP = """<!doctype html><html><head><meta charset="utf-8"><title>no policy</title></head><body><p id="p">a test page with no CSP of its own</p>
<script src="nocsp.js"></script></body></html>"""


def shl3():
    """LX-I1 and P-I4: the scheme serves only regular files inside ui/; a page with no CSP of its own reaches no server
    by fetch, image, script, socket, frame, navigation or window: the filter and the policy alone"""
    base = tempdir("p60-ui-")
    ui = os.path.join(base, "ui")
    shutil.copytree(UI, ui)
    t = os.path.join(ui, "t")
    os.makedirs(os.path.join(t, "dir"))
    open(os.path.join(t, "nocsp.html"), "w", encoding="utf-8").write(NOCSP)
    open(os.path.join(t, "nocsp.js"), "w", encoding="utf-8").write("window.NOCSP = 1;\n")
    secret = os.path.join(base, "outside.txt")
    open(secret, "w").write("outside ui")
    os.symlink(secret, os.path.join(t, "out.txt"))
    e = Engine().start()
    s = Shell(e.data, page="t/nocsp.html", ui=ui).start(connect=False)
    srv = Catch()
    out, ok = [], True
    try:
        s.hook = Hook(e.data)
        s.page = Page(s.hook, xs())
        wait_js(s.page, "window.NOCSP === 1", 15000)
        probe = """async (u) => { try { const r = await fetch(u); return r.status + ' ' + (await r.text()).length + ' ' + (r.headers.get('content-type') || ''); }
                                catch (x) { return 'refused'; } }"""
        cases = {"t/nocsp.js": "200", "t/..%2f..%2foutside.txt": "404", "t/out.txt": "404", "t/dir": "404", "t/": "404", "t/none.txt": "404"}
        got = {}
        for path, want in cases.items():
            r = s.page.evaluate(f"({probe})('deepnile://app/{path}')")
            got[path] = r
            ok &= r.startswith(want) or (want == "404" and r == "refused")
        ok &= "text/javascript" in got["t/nocsp.js"] and "nosniff" not in got["t/nocsp.js"]
        out.append("the scheme: " + ", ".join(f"{k} {v}" for k, v in got.items()))
        u = f"http://127.0.0.1:{srv.port}"
        res = s.page.evaluate(f"""async () => {{
            const r = {{}};
            r.fetch = await fetch('{u}/fetch').then(() => 'reached', () => 'refused');
            r.file = await fetch('file:///etc/hostname').then(() => 'reached', () => 'refused');
            r.img = await new Promise(res => {{ const i = new Image(); i.onload = () => res('reached'); i.onerror = () => res('refused'); i.src = '{u}/img'; }});
            r.script = await new Promise(res => {{ const sc = document.createElement('script'); sc.onload = () => res('reached'); sc.onerror = () => res('refused'); sc.src = '{u}/script'; document.head.append(sc); }});
            r.socket = await new Promise(res => {{ try {{ const w = new WebSocket('ws://127.0.0.1:{srv.port}/socket'); w.onopen = () => res('reached'); w.onerror = () => res('refused'); }} catch (x) {{ res('refused'); }} }});
            const f = document.createElement('iframe'); f.src = '{u}/frame'; document.body.append(f);
            window.open('{u}/window'); setTimeout(() => {{ location.href = '{u}/navigation'; }}, 50);
            return r; }}""")
        time.sleep(1.5)
        url = s.win()["uri"]
        nothing = not srv.hits and all(v == "refused" for v in res.values()) and url.startswith("deepnile://app/t/nocsp.html")
        ok &= nothing
        out.append(f"with no CSP: {res}, the page still at {url}; the loopback server saw {srv.hits or 'nothing'}")
        lg = s.log()
        ok &= "REFUSED a page file outside ui/" in lg and "MISSING t/none.txt" in lg
        report("SHL3", ok, "; ".join(out))
    finally:
        srv.close()
        s.close()
        e.close()


def shl4():
    """the browser's keys (reload, zoom) do nothing of the browser's and reach the page; no context menu; no print; a
    notification's permission denied"""
    e = Engine().start()
    s = Shell(e.data).start()
    out, ok = [], True
    try:
        up(s)
        wait_for(lambda: s.win()["active"], 5)
        s.page.evaluate("() => { window.__mark = 42; window.__keys = []; document.addEventListener('keydown', ev => window.__keys.push((ev.ctrlKey ? 'Ctrl+' : '') + ev.key)); return true; }")
        X_ = xs()
        for k in ("F5", "Control+r", "Control+Shift+r", "Control+plus", "Control+equal", "Control+minus", "Control+f", "Control+p"):
            X_.key(k)
        time.sleep(0.8)
        mark = s.page.evaluate("window.__mark")
        keys = s.page.evaluate("window.__keys")
        g = s.geometry()
        X_.move(g[0] + g[2] / 2, g[1] + 300)
        X_.hold("Control", True)
        for _ in range(3):
            X_.button(4, True)
            X_.button(4, False)
        X_.hold("Control", False)
        time.sleep(0.5)
        w = s.win()
        a = mark == 42 and "F5" in keys and "Ctrl+r" in keys and w["zoom"] == 1.0
        ok &= a
        out.append(f"after F5, Ctrl+R, Ctrl+Shift+R, Ctrl+plus, Ctrl+minus, Ctrl+F, Ctrl+P and Ctrl with the wheel: the page as it was {mark == 42}, the zoom {w['zoom']}, the page got {keys}")
        m0 = s.win()["menus_refused"]
        X_.click(g[0] + g[2] / 2, g[1] + 300, b=3)
        m1 = wait_for(lambda: s.win()["menus_refused"] > m0, 3)
        ok &= bool(m1)
        out.append(f"the right button in the page: no menu (refused {s.win()['menus_refused'] - m0})")
        p0 = s.win()["prints_refused"]
        s.page.evaluate("() => { window.print(); return true; }")
        p1 = wait_for(lambda: s.win()["prints_refused"] > p0, 3)
        ok &= bool(p1)
        out.append(f"window.print(): nothing printed (refused {bool(p1)})")
        perm = s.page.evaluate("typeof Notification === 'undefined' ? 'none' : Notification.requestPermission()")
        ok &= perm in ("denied", "none")
        out.append(f"a notification's permission: {perm}")
        report("SHL4", ok, "; ".join(out))
    finally:
        s.close()
        e.close()


def shl5():
    """LX-I4: a test switch without --test ends 1; without --test no hook socket; --version names the round"""
    d = tempdir("p60-switch-")
    out, ok = [], True
    for extra in (["--test-clip-ms", "500"], ["--test-scheme", "dark"], ["--test-pdf-dir", d], ["--test-save-dir", d]):
        r = subprocess.run([SHELL, "--data", d, "--ui", UI] + extra, timeout=10, capture_output=True, env=frame_env())
        ok &= r.returncode == 1
        out.append(f"{extra[0]} without --test: exit {r.returncode}")
    v = subprocess.run([SHELL, "--version"], timeout=10, capture_output=True, text=True, env=frame_env()).stdout.strip()
    with open(os.path.join(ROOT, "tools", "app", "shell", "linux", "dn_shell.cpp"), encoding="utf-8") as f:   # the source's own words
        src = f.read()
    want = "dn-shell %s (round %s, linux)" % (re.search(r'VERSION = "([^"]+)"', src).group(1), re.search(r'ROUND = "([^"]+)"', src).group(1))
    ok &= v == want
    out.append(f"--version: {v}")
    e = Engine().start()
    s = Shell(e.data, test=False).start(connect=False)
    try:
        wait_for(lambda: "SHOWN" in s.log(), 15)
        hook = os.path.exists(os.path.join(e.data, "run", "shell-test.sock"))
        one = os.path.exists(os.path.join(e.data, "run", "shell.sock"))
        s.close()
        code = s.p.returncode
        clean = "CLOSED" in s.log() and not os.path.exists(os.path.join(e.data, "frame.running"))
        ok &= not hook and one and code == 0 and clean
        out.append(f"without --test: the hook's socket {hook}, the frame's own {one}; ended {code}, cleanly {clean}")
        report("SHL5", ok, "; ".join(out))
    finally:
        s.close()
        e.close()


# ---------------------------------------------------------------- P67: the frame's second part (program-spec 80)

class Watcher:
    """the suite's fake StatusNotifierWatcher (fake_sni.py) on the run's own bus, where nothing can be activated"""
    def __init__(self, host=True, mode=None):   # mode: "--menu" (Ubuntu's AppIndicator extension, 106) or "--drop"
        self.log = os.path.join(OUT, f"sni-{time.time():.3f}.log")
        open(self.log, "w").close()
        err = open(os.path.join(OUT, "sni.err"), "a")
        self.p = subprocess.Popen([sys.executable, os.path.join(HERE, "fake_sni.py"), TRAY_BUS, self.log] + (["--host"] if host else []) + ([mode] if mode else []),
                                  stdout=subprocess.DEVNULL, stderr=err, start_new_session=True)
        err.close()
        if not wait_for(lambda: self.events("ready"), 10):
            self.stop()
            raise RuntimeError("the fake watcher did not start")

    def events(self, ev=None):
        try:
            with open(self.log, encoding="utf-8") as f:
                out = [json.loads(ln) for ln in f.read().splitlines() if ln.strip()]
        except OSError:
            return []
        return [x for x in out if ev is None or x["ev"] == ev]

    def wait(self, ev, timeout=10):
        return wait_for(lambda: self.events(ev), timeout)

    def stop(self):
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(5)
            except Exception:
                self.p.kill()
        self.p = None


_TB = None


def tray_bus():
    """the suite's own client of the run's bus (python-dbus, no main loop: blocking calls)"""
    global _TB
    if _TB is None:
        import dbus
        _TB = dbus.bus.BusConnection(TRAY_BUS)
    return _TB


def item(name):
    import dbus
    return dbus.Interface(tray_bus().get_object(name, "/StatusNotifierItem", introspect=False), "org.kde.StatusNotifierItem")


def item_props(name):
    import dbus
    o = tray_bus().get_object(name, "/StatusNotifierItem", introspect=False)
    return o.GetAll("org.kde.StatusNotifierItem", dbus_interface=dbus.PROPERTIES_IFACE)


def page_tray(s):
    """what the frame tells the page about the icon (on its hello_state): True, False, or 'none' (nothing said)"""
    return s.page.evaluate("""() => new Promise(res => { const f = e => { if (e.data && e.data.shell === 'tray') { chrome.webview.removeEventListener('message', f); res(e.data.icon); } };
        chrome.webview.addEventListener('message', f); chrome.webview.postMessage({shell: 'hello_state'}); setTimeout(() => res('none'), 3000); })""")


def bg_frame(e, bus=TRAY_BUS, extra=()):
    s = Shell(e.data, page="main/index.html", extra=["--background"] + list(extra), bus=bus).start()
    wait_for(lambda: "READY" in s.log(), 15)
    return s


def fly_open(s, name, x=1880, y=1050, how="Activate"):
    getattr(item(name), how)(x, y)
    shown = wait_for(lambda: s.fly()["visible"], 5)
    wait_for(lambda: s.fly()["ready"], 10)
    up_ = wait_for(lambda: s.fly_js("return window.DNE !== undefined && DNE.state === 'up' && !document.getElementById('t-box').hidden"), 10)
    return bool(shown) and bool(up_)


def item_name(w):
    reg = w.wait("item-registered", 10)
    return reg[-1]["service"] if reg else ""


def sh17():
    """39 (80.2, 80.3): in the background on the run's bus the item is registered with the watcher, its properties as
    80.2 (the approved icon's six sizes as ARGB pixmaps; its Menu /MenuBar as section 106 amends 80.2), the page told; Activate opens the flyout at the point
    with the engine's state; a second Activate closes it; ContextMenu opens it"""
    e, c = agreed_engine()
    c.close()
    w = Watcher(host=True)
    s = None
    out, ok = [], True
    try:
        s = bg_frame(e)
        name = item_name(w)
        icon = wait_for(lambda: s.fly()["tray"]["icon"] == 1, 5)
        told = page_tray(s)
        p = item_props(name)
        pix = [(int(a), int(b), len(dd)) for a, b, dd in p["IconPixmap"]]
        sizes = [x[0] for x in pix] == [16, 22, 24, 32, 48, 64] and all(x[0] == x[1] and x[2] == x[0] * x[1] * 4 for x in pix)
        d64 = bytes(bytearray(p["IconPixmap"][-1][2]))
        px = d64[(32 * 64 + 6) * 4:(32 * 64 + 6) * 4 + 4]            # the blue square's fill: A, R, G, B
        argb = px[0] == 255 and px[3] > px[1]
        corner = d64[0] == 0                                          # the rounded square's corner: see-through
        tip = p["ToolTip"]
        props = p["Category"] == "ApplicationStatus" and p["Id"] == "deepnile" and p["Title"] == "DeepNile" and p["Status"] == "Active" \
            and not p["ItemIsMenu"] and str(p.get("Menu")) == "/MenuBar" and str(tip[2]) == "DeepNile"
        a = bool(name) and name.startswith("org.kde.StatusNotifierItem-") and bool(icon) and told is True and sizes and argb and corner and props
        ok &= a
        out.append(f"registered as {name}, the icon {bool(icon)} (the page told {told}); the pixmaps {[x[0] for x in pix]} ARGB {argb} (a fill pixel {list(px)}, the corner's alpha {d64[0]}); "
                   f"Category {p['Category']}, Id {p['Id']}, Title {p['Title']}, Status {p['Status']}, ItemIsMenu {bool(p['ItemIsMenu'])}, its Menu {str(p.get('Menu'))}")
        opened = fly_open(s, name, 1880, 1050)
        f = s.fly()

        def at(px, py, above):
            g = xs().content(int(s.fly()["xid"]))
            return g if g and abs(g[0] + g[2] - px) <= 1 and (abs(g[1] + g[3] - (py - 10)) <= 1 if above else g[1] == py + 10) else None
        placed = wait_for(lambda: at(1880, 1050, True), 3)
        g = xs().content(int(f["xid"]))
        st = s.fly_js("return [DNE.state, document.getElementById('t-state').textContent, document.getElementById('t-ver').textContent]")
        state = xs().prop(int(f["xid"]), "_NET_WM_STATE") or []
        skip = "_NET_WM_STATE_SKIP_TASKBAR" in [xs().atom_name(x) for x in state]
        b = opened and bool(placed) and st[0] == "up" and bool(st[1]) and bool(st[2]) and skip and f["popup"] and f["csd"]
        ok &= b
        out.append(f"Activate at (1880, 1050): the flyout open {opened} at {g} (its end edge on the point, 10 px above it: {bool(placed)}; the frame placed it at "
                   f"{s.fly()['x']},{s.fly()['y']}, its window {s.fly()['w']}x{s.fly()['h']}, its view {s.fly()['view_w']}x{s.fly()['view_h']}), its page {st}, "
                   f"out of the taskbar {skip}, the theme's popup look {f['popup']}, GTK's shadow {f['csd']}")
        item(name).Activate(1880, 1050)
        closed = wait_for(lambda: not s.fly()["visible"], 3)
        item(name).ContextMenu(1600, 300)
        reopened = wait_for(lambda: s.fly()["visible"], 3)
        below = wait_for(lambda: at(1600, 300, False), 3) if reopened else None
        g2 = xs().content(int(s.fly()["xid"])) if reopened else None
        c_ = bool(closed) and bool(reopened) and bool(below)
        ok &= c_
        out.append(f"a second Activate closed it {bool(closed)}; ContextMenu at (1600, 300) opened it {bool(reopened)} below the point at {g2}")
        report("SH17", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        w.stop()
        e.close()


def shl18():
    """113 (80.3 as amended, round P110): on X11 the flyout is kept inside the work area the window manager gives, with
    10 px to spare (the case sets _NET_WORKAREA on the suite's Xvfb, 1920 by 1080): (a) a point inside a 44 px bottom
    panel; (b) the point (0, 0): the work area's corner; (c) a point inside a 32 px top bar; (d) no work area: SH17's
    place (FW-I2). Each time the place the frame asked (the hook's fly x and y) is X's"""
    e, c = agreed_engine()
    c.close()
    w = Watcher(host=True)
    s = None
    out, ok = [], True
    try:
        s = bg_frame(e)
        name = item_name(w)
        wait_for(lambda: s.fly()["tray"]["icon"] == 1, 5)

        def where():
            f = s.fly()
            g = xs().content(int(f["xid"])) if f.get("xid") else None
            return g, (f.get("x"), f.get("y"))

        def step(label, area, how, px, py, right, bottom=None, top=None):
            xs().set_workarea(area)
            time.sleep(0.3)
            opened = fly_open(s, name, px, py, how)

            def good():
                g, _ = where()
                if not g or abs(g[0] + g[2] - right) > 1:
                    return None
                return g if (abs(g[1] + g[3] - bottom) <= 1 if bottom is not None else abs(g[1] - top) <= 1) else None
            placed = wait_for(good, 3)
            g, asked = where()
            asked_ok = bool(g) and asked[0] is not None and abs(asked[0] - g[0]) <= 1 and abs(asked[1] - g[1]) <= 1
            item(name).Activate(px, py)            # an Activate while it is shown closes it (80.3)
            closed = wait_for(lambda: not s.fly()["visible"], 3)
            edge = f"its bottom on {bottom}" if bottom is not None else f"its top on {top}"
            out.append(f"{label} the work area {area}, {how} at ({px}, {py}): open {opened} at {g} (its right edge on {right}, {edge}: "
                       f"{bool(placed)}); the frame asked {asked}: {asked_ok}; closed {bool(closed)}")
            return bool(opened) and bool(placed) and asked_ok and bool(closed)
        ok &= step("(a)", (0, 0, 1920, 1036), "Activate", 1880, 1060, 1880, bottom=1026)
        ok &= step("(b)", (0, 0, 1920, 1036), "Activate", 0, 0, 1910, bottom=1026)
        ok &= step("(c)", (0, 32, 1920, 1048), "ContextMenu", 1600, 16, 1600, top=42)
        ok &= step("(d)", None, "Activate", 1880, 1050, 1880, bottom=1040)
        report("SHL18", ok, "; ".join(out))
    finally:
        xs().set_workarea(None)
        if s:
            s.close()
        w.stop()
        e.close()


def sh18():
    """39: the flyout's three pauses reach the engine (offer.why OWNER, with its until), Share again resumes; no answer of
    the flyout's reaches the main page (LX-I9)"""
    e, c = agreed_engine()
    w = Watcher(host=True)
    s = None
    out, ok = [], True
    try:
        s = bg_frame(e)
        name = item_name(w)
        up(s)
        time.sleep(1.0)
        s.page.evaluate("""() => { window.__sent = new Set(); window.__leak = []; const wv = chrome.webview, post = wv.postMessage;
            wv.postMessage = m => { if (m && m.id) window.__sent.add(m.id); return post(m); };
            wv.addEventListener('message', ev => { const m = ev.data; if (m && m.re !== undefined && !window.__sent.has(m.re)) window.__leak.push(m.re); });
            return true; }""")
        fly_open(s, name)
        r0 = s.fly()["routed"]

        def why():
            return c.call("offer.why")["r"]

        def pause(which):
            s.fly_js("document.getElementById('t-pause').click(); return true")
            wait_for(lambda: s.fly_js("return !document.getElementById('t-pick').hidden"), 3)
            s.fly_js(f"document.querySelector('[data-p={which}]').click(); return true")
            got = wait_for(lambda: why().get("reason") == "OWNER", 3)
            wait_for(lambda: s.fly_js("return document.getElementById('t-pause').dataset.paused === '1'"), 3)
            return bool(got), why()

        def again():
            s.fly_js("document.getElementById('t-pause').click(); return true")
            got = wait_for(lambda: why().get("reason") != "OWNER", 3)
            wait_for(lambda: s.fly_js("return document.getElementById('t-pause').dataset.paused !== '1'"), 3)
            return bool(got)
        h_ok, h = pause("hour")
        r1 = again()
        t_ok, t = pause("tomorrow")
        r2 = again()
        m_ok, mm = pause("resume")
        r3 = again()
        line = s.fly_js("return document.getElementById('t-state').textContent")
        time.sleep(0.5)
        leak = s.page.evaluate("window.__leak")
        routed = s.fly()["routed"] - r0
        ok = h_ok and bool(h.get("until")) and t_ok and bool(t.get("until")) and m_ok and not mm.get("until") and r1 and r2 and r3 and not leak and routed > 6
        report("SH18", ok, f"For an hour: OWNER {h_ok} until {h.get('until')}; Until tomorrow: OWNER {t_ok} until {t.get('until')}; Until I share again: OWNER {m_ok} "
               f"until {mm.get('until')}; Share again each time: {r1}, {r2}, {r3} (the flyout says '{line}'); the flyout's answers routed back to it: {routed}; "
               f"answers the main page got for requests it never made: {leak or 'none'}")
    finally:
        if s:
            s.close()
        w.stop()
        c.close()
        e.close()


def sh19():
    """39: Open DeepNile shows the main window and closes the flyout; Settings opens the main window on Settings; the focus
    lost closes it; Escape closes it; Quit DeepNile ends the frame and the engine, and the watcher sees the item go"""
    e, c = agreed_engine()
    c.close()
    w = Watcher(host=True)
    s = None
    out, ok = [], True
    try:
        s = bg_frame(e)
        name = item_name(w)
        fly_open(s, name)
        s.fly_js("document.getElementById('t-open').click(); return true")
        a = wait_for(lambda: s.win()["mapped"] and not s.fly()["visible"], 5)
        up(s)
        ok &= bool(a)
        out.append(f"Open DeepNile: the window shown and the flyout closed {bool(a)} ({s.fly()['why']})")
        fly_open(s, name)
        s.fly_js("document.getElementById('t-set').click(); return true")
        b = wait_for(lambda: not s.fly()["visible"], 3)
        b2 = wait_js(s.page, "!document.getElementById('place-settings').hidden", 5000)
        ok &= bool(b) and b2
        out.append(f"Settings: the flyout closed {bool(b)}, the main window on Settings {b2}")
        time.sleep(0.4)
        fly_open(s, name)
        act = wait_for(lambda: s.fly()["active"], 3)
        xs().activate(int(s.win()["xid"]))
        c1 = wait_for(lambda: not s.fly()["visible"], 3)
        why1 = s.fly()["why"]
        ok &= bool(act) and bool(c1) and why1 == "the focus left it"
        out.append(f"the focus given to the main window (the flyout had it {bool(act)}): closed {bool(c1)} ({why1})")
        time.sleep(0.4)                                   # past the 300 ms in which a click on the icon does not open it again
        fly_open(s, name)
        wait_for(lambda: s.fly()["active"], 3)
        xs().key("Escape")
        d1 = wait_for(lambda: not s.fly()["visible"], 3)
        why2 = s.fly()["why"]
        ok &= bool(d1) and why2 == "Escape"
        out.append(f"Escape: closed {bool(d1)} ({why2})")
        time.sleep(0.4)
        fly_open(s, name)
        try:
            s.fly_js("document.getElementById('t-quit').click(); return true", timeout=5)
        except Exception:
            pass                                         # the frame may end before it answers
        code = s.p.wait(10)
        eng = e.p.wait(15)
        gone = w.wait("item-gone", 5)
        q = "QUIT DeepNile quit by its owner" in s.log()
        ok &= code == 0 and eng == 0 and bool(gone) and q
        out.append(f"Quit DeepNile: the frame ended {code}, the engine {eng}, the watcher saw the item go {bool(gone)}, logged {q}")
        report("SH19", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        w.stop()
        e.close()


def shl7():
    """80.2, LX-I7, LX-I8: the run's bus has nothing activatable; with no watcher no icon (the page told, Settings' line);
    the watcher comes: registered, the icon; it goes: none; a watcher with no host: none; no bus: none; a frame started
    by hand: no item"""
    e, c = agreed_engine()
    c.close()
    out, ok = [], True
    names = sorted(str(n) for n in tray_bus().list_activatable_names())
    a = names == ["org.freedesktop.DBus"]
    ok &= a
    out.append(f"what the run's bus could activate: {names}")
    s = w = None
    try:
        s = bg_frame(e)
        n0 = wait_for(lambda: s.fly()["tray"]["icon"] == 0, 5)
        why0 = s.fly()["tray"]["why"]
        told0 = page_tray(s)
        subprocess.run([SHELL, "--data", e.data, "--ui", UI, "--engine", ENGINE], timeout=15, capture_output=True, env=frame_env())
        wait_for(lambda: s.win()["mapped"], 5)
        up(s)
        s.page.evaluate("() => { DNMain.go('settings'); return true; }")
        line = wait_js(s.page, "!!document.getElementById('se-notray')", 5000)
        words = s.page.evaluate("document.getElementById('se-notray').textContent")
        b = bool(n0) and "no watcher" in why0 and told0 is False and line and "AppIndicator" in words
        ok &= b
        out.append(f"no watcher: the icon {s.fly()['tray']['icon']} ({why0}), the page told {told0}; Settings says '{words[:60]}...'")
        w = Watcher(host=True)
        name = item_name(w)
        n1 = wait_for(lambda: s.fly()["tray"]["icon"] == 1, 5)
        gone_line = wait_js(s.page, "!document.getElementById('se-notray')", 5000)
        c_ = bool(name) and bool(n1) and gone_line
        ok &= c_
        out.append(f"the watcher came: registered {name}, the icon {bool(n1)}, Settings' line gone {gone_line}")
        w.stop()
        n2 = wait_for(lambda: s.fly()["tray"]["icon"] == 0, 5)
        why2 = s.fly()["tray"]["why"]
        w = Watcher(host=False)
        reg = w.wait("item-registered", 10)
        n3 = wait_for(lambda: "no host" in s.fly()["tray"]["why"], 5)
        again = "the watcher came back: registered again" in s.log()
        d_ = bool(n2) and "no watcher" in why2 and bool(reg) and bool(n3) and s.fly()["tray"]["icon"] == 0 and again
        ok &= d_
        out.append(f"the watcher gone: no icon ({why2}); a watcher with no host: registered again {again}, the icon {s.fly()['tray']['icon']} ({s.fly()['tray']['why']})")
    finally:
        if s:
            s.close()
        if w:
            w.stop()
    s = None
    try:
        s = bg_frame(e, bus=NO_BUS)
        n4 = wait_for(lambda: "no session bus" in s.fly()["tray"]["why"], 5)
        told4 = page_tray(s)
        e_ = bool(n4) and told4 is False
        ok &= e_
        out.append(f"no bus: {s.fly()['tray']['why']}, the page told {told4}")
    finally:
        if s:
            s.close()
    w = Watcher(host=True)
    s = None
    try:
        s = Shell(e.data, page="main/index.html", bus=TRAY_BUS).start()
        up(s)
        time.sleep(1.5)
        f_ = not w.events("item-registered") and s.fly()["tray"]["name"] == "" and page_tray(s) == "none"
        ok &= f_
        out.append(f"started by hand on the bus: no item {f_}")
    finally:
        if s:
            s.close()
        w.stop()
        e.close()
    report("SHL7", ok, "; ".join(out))


DISTINCT = ["abandon", "ability", "absorb", "abstract", "absurd", "accident", "accuse", "achieve", "acoustic", "acquire", "actress"]


def shl8():
    """31 (80.5): the copy offers the words as UTF8_STRING and text/plain;charset=utf-8 with KDE's mark; no word in the log;
    the timed wipe empties it and tells the page; a copy over it is left; clear_secret wipes; the frame's end wipes; an
    empty text and one over 1,000 characters are refused"""
    e = Engine().start()
    s = Shell(e.data, extra=["--test-clip-ms", "1500"]).start()
    X_ = xs()
    text = " ".join(WORDS)
    out, ok = [], True
    try:
        up(s)
        s.page.evaluate("() => { window.__wiped = []; DNE.onWiped(w => window.__wiped.push(w)); return true; }")
        r = s.page.evaluate(f"DNE.copySecret({json.dumps(text)})")
        tg = X_.clipboard_targets()
        hint = X_.clipboard("x-kde-passwordManagerHint")
        hint_status = X_.clip_status
        utf8, plain = X_.clipboard("UTF8_STRING"), X_.clipboard("text/plain;charset=utf-8")
        a = r.get("ok") is True and r.get("wipe_s") == 1.5 and utf8 == text.encode() and plain == text.encode() and hint == b"secret" \
            and all(t in tg for t in ("UTF8_STRING", "text/plain;charset=utf-8", "x-kde-passwordManagerHint"))
        ok &= a
        out.append(f"the copy: {r}; the clipboard offers {sorted(set(tg) - {'TARGETS', 'TIMESTAMP', 'MULTIPLE', 'SAVE_TARGETS'})}; "
                   f"UTF8_STRING the words {utf8 == text.encode()}, text/plain the words {plain == text.encode()}, the mark {hint} (its request {hint_status})")
        wiped = wait_for(lambda: "CLIP wiped (a minute passed)" in s.log(), 4)
        after = X_.clipboard("UTF8_STRING")
        told = wait_js(s.page, "window.__wiped.length === 1 && window.__wiped[0] === true", 3000)
        b = bool(wiped) and not after and told
        ok &= b
        out.append(f"the timed wipe: logged {bool(wiped)}, the clipboard then {after!r}, the page told {told}")
        s.page.evaluate(f"DNE.copySecret({json.dumps(text)})")
        took = X_.clipboard_take()
        left = wait_for(lambda: "CLIP left (replaced)" in s.log(), 4)
        still = X_.clipboard_owner() == X_._cw
        c_ = took and bool(left) and still
        ok &= c_
        out.append(f"a copy then the suite's own copy over it: left {bool(left)}, the suite still the owner {still}")
        s.page.evaluate(f"DNE.copySecret({json.dumps(text)})")
        s.page.evaluate("() => { DNE.clearSecret(); return true; }")
        cleared = wait_for(lambda: "CLIP wiped (the words step ended)" in s.log(), 3)
        r0 = s.page.evaluate("DNE.copySecret('')")
        r1 = s.page.evaluate("DNE.copySecret('x'.repeat(1001))")
        d_ = bool(cleared) and r0.get("ok") is False and r1.get("ok") is False
        ok &= d_
        out.append(f"clear_secret wiped {bool(cleared)}; an empty text {r0}, 1,001 characters {r1}")
        s.page.evaluate(f"DNE.copySecret({json.dumps(text)})")
        held = X_.clipboard("UTF8_STRING") == text.encode()
        s.close()
        end = "CLIP wiped (the frame ended)" in s.log() and not X_.clipboard("UTF8_STRING")
        words = [x for x in DISTINCT if x in s.log()]
        e_ = held and end and not words
        ok &= e_
        out.append(f"a copy, then the frame's end: wiped {end}; the words in the frame's log: {words or 'none'}")
        report("SHL8", ok, "; ".join(out))
    finally:
        s.close()
        e.close()


# a small reader of the PDFs the frame writes (no PDF tool on the distributions): its pages, its page box and its text,
# through each font's ToUnicode map
def _pdf_objects(data):
    objs = {}
    for m in re.finditer(rb"(\d+)\s+0\s+obj\b(.*?)\bendobj", data, re.S):
        objs[int(m.group(1))] = m.group(2)
    for n, body in list(objs.items()):                    # object streams: the objects inside them
        if re.search(rb"/Type\s*/ObjStm", body):
            raw = _pdf_stream(body)
            first = int(re.search(rb"/First\s+(\d+)", body).group(1))
            head = raw[:first].split()
            for i in range(0, len(head) - 1, 2):
                num, off = int(head[i]), int(head[i + 1])
                nxt = int(head[i + 3]) if i + 3 < len(head) else len(raw) - first
                objs.setdefault(num, raw[first + off:first + nxt])
    return objs


def _pdf_stream(body):
    m = re.search(rb"stream\r?\n(.*?)\r?\n?endstream", body, re.S)
    if not m:
        return b""
    raw = m.group(1)
    if re.search(rb"/FlateDecode", body[:m.start()]):
        try:
            return zlib.decompressobj().decompress(raw)
        except zlib.error:
            return b""
    return raw


def _pdf_cmap(raw):
    cmap, width = {}, 1
    for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", b"".join(re.findall(rb"beginbfchar(.*?)endbfchar", raw, re.S))):
        cmap[int(a, 16)] = bytes.fromhex(b.decode()).decode("utf-16-be", "replace")
        width = max(width, len(a) // 2)
    for blk in re.findall(rb"beginbfrange(.*?)endbfrange", raw, re.S):
        for lo, hi, rest in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]+>)", blk):
            width = max(width, len(lo) // 2)
            lo_i, hi_i = int(lo, 16), int(hi, 16)
            if rest.startswith(b"["):
                for k, d in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", rest)):
                    cmap[lo_i + k] = bytes.fromhex(d.decode()).decode("utf-16-be", "replace")
            else:
                base = bytes.fromhex(rest[1:-1].decode())
                for k in range(hi_i - lo_i + 1):
                    v = int.from_bytes(base, "big") + k
                    cmap[lo_i + k] = v.to_bytes(len(base), "big").decode("utf-16-be", "replace")
    for a in re.findall(rb"begincodespacerange\s*<([0-9A-Fa-f]+)>", raw):
        width = max(width, len(a) // 2)
    return cmap, width


def _ref(body, key):
    m = re.search(rb"/" + key + rb"\s+(\d+)\s+0\s+R", body)
    return int(m.group(1)) if m else None


def _dict_of(objs, body, key):
    """a dictionary named key in body, given inline (its << >> balanced) or by reference: its text"""
    r = _ref(body, key)
    if r is not None:
        return objs.get(r, b"")
    m = re.search(rb"/" + key + rb"\s*<<", body)
    if not m:
        return b""
    i, depth = m.end(), 1
    while i < len(body) and depth:
        if body.startswith(b"<<", i):
            depth += 1
            i += 2
        elif body.startswith(b">>", i):
            depth -= 1
            i += 2
        else:
            i += 1
    return body[m.end():i - 2]


def pdf_info(path):
    data = open(path, "rb").read()
    objs = _pdf_objects(data)
    pages = [b for b in objs.values() if re.search(rb"/Type\s*/Page(?![s\w])", b)]
    box = None
    for b in pages + list(objs.values()):
        m = re.search(rb"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]", b)
        if m:
            x0, y0, x1, y1 = (float(v) for v in m.groups())
            box = (round(x1 - x0), round(y1 - y0))
            break
    text = []

    def run_content(raw, res_body):
        fonts = {}
        fd = _dict_of(objs, res_body, b"Font")
        for fname, fnum in re.findall(rb"/([\w.+-]+)\s+(\d+)\s+0\s+R", fd):
            fb = objs.get(int(fnum), b"")
            tu = _ref(fb, b"ToUnicode")
            fonts[fname] = _pdf_cmap(_pdf_stream(objs.get(tu, b""))) if tu is not None else ({}, 1)
        xo = _dict_of(objs, res_body, b"XObject")
        forms = {k: int(v) for k, v in re.findall(rb"/([\w.+-]+)\s+(\d+)\s+0\s+R", xo)}
        cur = ({}, 1)
        for tok in re.finditer(rb"/([\w.+-]+)\s+[-\d.]+\s+Tf|<([0-9A-Fa-f\s]*)>|\(((?:\\.|[^\\)])*)\)|/([\w.+-]+)\s+Do|(T\*|Td|TD|ET)", raw):
            if tok.group(1):
                cur = fonts.get(tok.group(1), ({}, 1))
            elif tok.group(2) is not None:
                hx = re.sub(rb"\s", b"", tok.group(2))
                cmap, w = cur
                for i in range(0, len(hx) - 2 * w + 1, 2 * w):
                    code = int(hx[i:i + 2 * w], 16)
                    text.append(cmap.get(code, ""))
            elif tok.group(3) is not None:
                cmap, w = cur
                raw_s = re.sub(rb"\\(.)", lambda m: m.group(1), tok.group(3))
                for i in range(0, len(raw_s) - w + 1, w):
                    code = int.from_bytes(raw_s[i:i + w], "big")
                    text.append(cmap.get(code, chr(code) if w == 1 else ""))
            elif tok.group(4):
                fo = objs.get(forms.get(tok.group(4), -1), b"")
                if fo:
                    run_content(_pdf_stream(fo), _dict_of(objs, fo, b"Resources") or res_body)
            else:
                text.append(" ")
    for pb in pages:
        res = _dict_of(objs, pb, b"Resources")
        if not res:
            for b in objs.values():                       # inherited from the page tree
                if re.search(rb"/Type\s*/Pages", b):
                    res = _dict_of(objs, b, b"Resources")
                    break
        cm = re.search(rb"/Contents\s*\[([^\]]*)\]", pb)
        refs = [int(x) for x in re.findall(rb"(\d+)\s+0\s+R", cm.group(1))] if cm else ([_ref(pb, b"Contents")] if _ref(pb, b"Contents") is not None else [])
        for r in refs:
            run_content(_pdf_stream(objs.get(r, b"")), res)
    return {"pages": len(pages), "box": box, "text": "".join(text)}


def squash(t):
    return re.sub(r"\s+", "", t)


def in_order(text, words):
    t, at = squash(text), 0
    for w in words:
        k = t.find(w, at)
        if k < 0:
            return False
        at = k + len(w)
    return True


FILL = "() => { DNSheet.fill(" + json.dumps(WORDS) + ", DNWords, 'en'); return !!document.getElementById('sheet-page'); }"


def dialog_of(s, kind=None, timeout=15):
    """a window of the frame's own that is neither the main one nor the flyout, mapped and active (a save window, the
    print dialog): what fake_wm focused when it was mapped"""
    def find():
        for w in s.toplevels():
            if w["role"] == "other" and w["mapped"] and w["active"] and (kind is None or kind in w["type"]):
                return w
        return None
    return wait_for(find, timeout)


def sheet_async(s, what, extra=None):
    s.page.evaluate("() => { window.__sheet = null; DNE.sheet(" + json.dumps(what) + ", " + json.dumps(extra or {}) + ").then(m => window.__sheet = m); return true; }")


def sheet_answer(s, timeout_ms=30000):
    wait_js(s.page, "window.__sheet !== null", timeout_ms)
    return s.page.evaluate("window.__sheet")


def shl9():
    """32 (80.6): the PDF through --test-pdf-dir (one A4 page with the 24 words in order and the four lines); Show in
    folder; a place in a Google Drive mount named first, then written anyway; the real save window on the suite's Xvfb
    (Return writes it in the run's Downloads, Escape cancels); the print: the system's dialog opens, Escape cancels; no
    word in the log"""
    e, c = agreed_engine()
    c.close()
    pdfdir = tempdir("p67-pdf-")
    out, ok = [], True
    lines = []
    s = Shell(e.data, page="main/index.html", extra=["--test-pdf-dir", pdfdir]).start()
    logs = ""
    try:
        up(s)
        s.page.evaluate(FILL)
        lines = [s.page.evaluate(f"DNWords('s.l{i}')") for i in (1, 2, 3, 4)]
        r = s.page.evaluate("DNE.sheet('sheet_pdf', {title: 'Save as PDF'})", timeout=60)
        f = os.path.join(pdfdir, "DeepNile recovery sheet.pdf")
        info = pdf_info(f) if os.path.exists(f) else {"pages": 0, "box": None, "text": ""}
        a4 = info["box"] is not None and abs(info["box"][0] - 595) <= 2 and abs(info["box"][1] - 842) <= 2
        words = in_order(info["text"], WORDS)
        four = all(squash(x) in squash(info["text"]) for x in lines)
        a = r.get("ok") is True and r.get("name") == "DeepNile recovery sheet.pdf" and info["pages"] == 1 and a4 and words and four
        ok &= a
        out.append(f"the PDF: {r}; {info['pages']} page of {info['box']} points, the 24 words in order {words}, the four lines {four} ({len(info['text'])} characters read)")
        sh = s.page.evaluate("DNE.sheet('sheet_show')")
        b = sh.get("ok") is True and sh.get("do") == "show" and "show in folder asked" in s.log()
        ok &= b
        out.append(f"Show in folder: {sh}")
    finally:
        s.close()
        logs += s.log()
    rt = os.environ.get("XDG_RUNTIME_DIR", tempdir("p67-rt-"))
    cloud = os.path.join(rt, "gvfs", "google-drive:host=example.com,user=t")
    os.makedirs(cloud, exist_ok=True)
    s = Shell(e.data, page="main/index.html", extra=["--test-pdf-dir", cloud]).start()
    try:
        up(s)
        s.page.evaluate(FILL)
        r1 = s.page.evaluate("DNE.sheet('sheet_pdf', {title: 'Save as PDF'})", timeout=30)
        none_yet = not os.path.exists(os.path.join(cloud, "DeepNile recovery sheet.pdf"))
        r2 = s.page.evaluate("DNE.sheet('sheet_pdf_anyway')", timeout=60)
        there = os.path.exists(os.path.join(cloud, "DeepNile recovery sheet.pdf"))
        c_ = r1.get("cloud") is True and r1.get("ok") is False and none_yet and r2.get("ok") is True and there
        ok &= c_
        out.append(f"a place in a Google Drive mount: {r1}, nothing written yet {none_yet}; Save here anyway: {r2}, written {there}")
    finally:
        s.close()
        logs += s.log()
        shutil.rmtree(os.path.join(rt, "gvfs"), ignore_errors=True)
    s = Shell(e.data, page="main/index.html").start()
    try:
        up(s)
        s.page.evaluate(FILL)
        dl = os.path.join(XDG, "Downloads", "DeepNile recovery sheet.pdf")
        if os.path.exists(dl):
            os.remove(dl)
        sheet_async(s, "sheet_pdf", {"title": "Save as PDF"})
        d1 = dialog_of(s)
        time.sleep(0.6)
        xs().key("Return")
        m1 = sheet_answer(s)
        d_ = bool(d1) and m1.get("ok") is True and os.path.exists(dl) and pdf_info(dl)["pages"] == 1
        ok &= d_
        out.append(f"the real save window ({d1['type'] if d1 else 'none'}): Return gave {m1}, the file in the run's Downloads {os.path.exists(dl)}")
        sheet_async(s, "sheet_pdf", {"title": "Save as PDF"})
        d2 = dialog_of(s)
        time.sleep(0.6)
        xs().key("Escape")
        m2 = sheet_answer(s)
        e_ = bool(d2) and m2.get("cancelled") is True and m2.get("ok") is False
        ok &= e_
        out.append(f"Escape: {m2}")
        sheet_async(s, "sheet_print")
        d3 = dialog_of(s, "Print")
        time.sleep(0.8)
        xs().key("Escape")
        m3 = sheet_answer(s)
        f_ = bool(d3) and m3.get("do") == "print" and m3.get("cancelled") is True
        ok &= f_
        out.append(f"the print: the system's dialog ({d3['type'] if d3 else 'none'}) opened, Escape gave {m3}")
    finally:
        s.close()
        logs += s.log()
    words = [x for x in DISTINCT if x in logs]
    ok &= not words
    out.append(f"the words in the frames' logs: {words or 'none'}")
    e.close()
    report("SHL9", ok, "; ".join(out))


def save_async(s, name):
    s.page.evaluate("() => { window.__save = null; const f = ev => { if (ev.data && ev.data.shell === 'save_as') { chrome.webview.removeEventListener('message', f); window.__save = ev.data; } };"
                    " chrome.webview.addEventListener('message', f); chrome.webview.postMessage({shell: 'save_as', name: " + json.dumps(name) + ", title: 'Save'}); return true; }")


def save_answer(s, timeout_ms=30000):
    wait_js(s.page, "window.__save !== null", timeout_ms)
    return s.page.evaluate("window.__save")


def shl10():
    """38, 44 (80.7, 80.8): save-as through --test-save-dir; the real save window (Return: the path in the run's Downloads,
    Escape: cancelled); each fixed link logged with its address (Arabic too); an unknown name and datetime refused;
    copy_address logged"""
    e = Engine().start()
    sd = tempdir("p67-save-")
    out, ok = [], True
    s = Shell(e.data, extra=["--test-save-dir", sd]).start()
    try:
        up(s)
        save_async(s, "DeepNile diagnostics.txt")
        r = save_answer(s)
        a = r.get("path") == os.path.join(sd, "DeepNile diagnostics.txt")
        ok &= a
        out.append(f"--test-save-dir: {r}")
        for what in ("community", "status", "guide", "guide-sharing", "guide-privacy", "guide-wrong", "legal"):
            s.page.evaluate("() => { chrome.webview.postMessage({shell: 'open', what: " + json.dumps(what) + ", ar: false}); return true; }")
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'open', what: 'guide', ar: true}); return true; }")
        for what in ("evil", "datetime", "driver"):
            s.page.evaluate("() => { chrome.webview.postMessage({shell: 'open', what: " + json.dumps(what) + ", ar: false}); return true; }")
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'copy_address'}); return true; }")
        time.sleep(0.8)
        lg = s.log()
        want = ["OPENED community https://community.deepnile.org/ (a test", "OPENED status https://deepnile.net/status/ (a test",
                "OPENED guide https://docs.deepnile.org/guide/ (a test", "OPENED guide-sharing https://docs.deepnile.org/guide/sharing/ (a test",
                "OPENED guide-privacy https://docs.deepnile.org/guide/privacy/ (a test",
                "OPENED guide-wrong https://docs.deepnile.org/guide/when-something-goes-wrong/ (a test", "OPENED legal https://deepnile.com/legal/ (a test",
                "OPENED guide https://docs.deepnile.org/ar/guide/ (a test", "REFUSED a link the frame does not know: evil",
                "REFUSED a link this system has no address for: datetime", "REFUSED a link this system has no address for: driver",
                "COPIED the support address (a test: the clipboard untouched)"]
        missing = [x for x in want if x not in lg]
        b = not missing
        ok &= b
        out.append(f"Help's links: {len(want) - len(missing)} of {len(want)} lines as expected" + (f", missing {missing}" if missing else ""))
    finally:
        s.close()
    s = Shell(e.data).start()
    try:
        up(s)
        save_async(s, "DeepNile diagnostics.txt")
        d1 = dialog_of(s)
        time.sleep(0.6)
        xs().key("Return")
        r1 = save_answer(s)
        c_ = bool(d1) and r1.get("path") == os.path.join(XDG, "Downloads", "DeepNile diagnostics.txt")
        ok &= c_
        out.append(f"the real save window ({d1['type'] if d1 else 'none'}): Return gave {r1}")
        save_async(s, "DeepNile diagnostics.txt")
        d2 = dialog_of(s)
        time.sleep(0.6)
        xs().key("Escape")
        r2 = save_answer(s)
        d_ = bool(d2) and r2.get("cancelled") is True and "path" not in r2
        ok &= d_
        out.append(f"Escape: {r2}")
    finally:
        s.close()
        e.close()
    report("SHL10", ok, "; ".join(out))


def kept(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return None


def shl11():
    """43 on Linux (80.9, WP-I1 to WP-I5): the size and the maximized state kept and given back; the first run's window
    writes nothing; a file that cannot be used opens as with none, its reason logged, the next write good; a size larger
    than the screen cut to it"""
    e, c = agreed_engine()                           # its first run finished: the main page stays the main page
    c.close()
    X_ = xs()
    wj = os.path.join(e.data, "window.json")
    out, ok = [], True
    s = None
    try:
        s = Shell(e.data, page="main/index.html").start()
        wait_for(lambda: s.win()["mapped"], 5)
        time.sleep(1.0)
        g = s.geometry()
        X_.drag(g[0] + g[2] + 3, g[1] + g[3] + 3, 60, 40)
        want = (g[2] + 60, g[3] + 40)
        sized = wait_for(lambda: s.geometry()[2:] == want, 3)
        k1 = wait_for(lambda: (kept(wj) or {}).get("w") == want[0] and (kept(wj) or {}).get("h") == want[1], 3)
        s.close()
        s = Shell(e.data, page="main/index.html").start()
        wait_for(lambda: s.win()["mapped"], 5)
        w1 = s.win()
        a = bool(sized) and bool(k1) and (w1["w"], w1["h"]) == want and "PLACE opened at the kept size" in s.log()
        ok &= a
        out.append(f"resized by the corner to {want}: kept {kept(wj)}; the next start {w1['w']}x{w1['h']}")
        s.page.click("#w-max")
        wait_for(lambda: s.win()["maximized"], 3)
        k2 = wait_for(lambda: (kept(wj) or {}).get("max") is True, 3)
        s.close()
        s = Shell(e.data, page="main/index.html").start()
        mx = wait_for(lambda: s.win()["maximized"], 5)
        s.page.click("#w-max")
        back = wait_for(lambda: not s.win()["maximized"], 3)
        rest = wait_for(lambda: (s.win()["w"], s.win()["h"]) == want, 3)
        wr = s.win()
        s.page.click("#w-max")
        mx2 = wait_for(lambda: s.win()["maximized"] and (kept(wj) or {}).get("max") is True, 3)
        s.close()
        b = bool(k2) and bool(mx) and bool(back) and bool(rest) and bool(mx2)
        ok &= b
        out.append(f"maximized then closed: kept {bool(k2)}; the next start maximized {bool(mx)}, its restore at the kept size {bool(rest)}"
                   + ("" if rest else f" (restored to {wr['w']}x{wr['h']}, the window's {wr.get('surface_w')}x{wr.get('surface_h')})")
                   + f", maximized again and kept {bool(mx2)}")
        if not b:
            out.append("the frame said: " + " | ".join(ln[-160:] for ln in s.log().splitlines() if "PLACE" in ln or "WINDOW" in ln)[-1500:])
        s = Shell(e.data, page="main/index.html", extra=["--background"]).start()
        wait_for(lambda: "READY" in s.log(), 15)
        subprocess.run([SHELL, "--data", e.data, "--ui", UI, "--engine", ENGINE], timeout=15, capture_output=True, env=frame_env())
        bg = wait_for(lambda: s.win()["mapped"] and s.win()["maximized"], 5)
        s.close()
        ok &= bool(bg)
        out.append(f"started in the background: maximized at its first show {bool(bg)}")
    finally:
        if s:
            s.close()
    # the first run's window: never written (WP-I1)
    d = tempdir("p67-first-")
    s = Shell(d, page="firstrun/index.html").start()
    try:
        wait_for(lambda: s.win()["mapped"], 5)
        time.sleep(1.0)
        g = s.geometry()
        X_.drag(g[0] + g[2] + 3, g[1] + g[3] + 3, 40, 30)
        time.sleep(1.5)
        none = not os.path.exists(os.path.join(d, "window.json")) and not s.win()["on_main"]
        ok &= none
        out.append(f"the first run's window resized: no window.json {none}")
    finally:
        s.close()
    # files that cannot be used, and a size larger than the screen
    for content, why in (("not json", "not readable JSON"), ('{"v": 2, "w": 900, "h": 600, "max": false}', "another version"),
                         ('{"v": 1, "w": 200000, "h": 600, "max": false}', "out of range"), ('{"v": 1, "w": 900, "h": 600}', "maximized")):
        d = tempdir("p67-kept-")
        open(os.path.join(d, "window.json"), "w").write(content)
        s = Shell(d, page="main/index.html").start()
        try:
            wait_for(lambda: s.win()["mapped"], 5)
            time.sleep(0.8)
            w2 = s.win()
            said = [ln for ln in s.log().splitlines() if "opened as with no kept size" in ln]
            s.close()
            good = (kept(os.path.join(d, "window.json")) or {}).get("v") == 1
            c_ = bool(said) and why in said[-1] and (w2["w"], w2["h"]) == (1120, 760) and good
            ok &= c_
            out.append(f"{content[:24]!r}: {said[-1].split(' PLACE ')[-1] if said else 'nothing said'}; opened {w2['w']}x{w2['h']}; the next write good {good}")
        finally:
            s.close()
    d = tempdir("p67-big-")
    open(os.path.join(d, "window.json"), "w").write('{"v": 1, "w": 3000, "h": 2000, "max": false}')
    s = Shell(d, page="main/index.html").start()
    try:
        wait_for(lambda: s.win()["mapped"], 5)
        time.sleep(0.8)
        w3 = s.win()
        cut = w3["w"] <= X_.size[0] and w3["h"] <= X_.size[1] and f"opened at the kept size {X_.size[0]} by {X_.size[1]}" in s.log()
        ok &= cut
        out.append(f"3000 by 2000 kept: opened {w3['w']}x{w3['h']} on a screen of {X_.size}")
    finally:
        s.close()
        e.close()
    report("SHL11", ok, "; ".join(out))


def shl6():
    """80.1 (decision 1): under the compositor GTK draws its shadow (_GTK_FRAME_EXTENTS above 0) and our strips are off;
    a press 2 px inside the page's right edge reaches the page; a drag in the shadow at the right edge resizes, asked by
    GTK; maximized: no shadow; with no compositor: GTK's solid frame (solid-csd), no shadow, and a drag on that frame
    resizes"""
    e = Engine().start()
    X_ = xs()
    out, ok = [], True
    s = Shell(e.data).start()
    try:
        up(s)
        counting(s)
        w = s.win()
        xid = int(w["xid"])
        ext = X_.frame_extents(xid)
        a = w["csd"] and not w["solid_csd"] and min(ext) > 0 and not w["edges"] and w["gtk_edges"]
        ok &= a
        out.append(f"composited: GTK's csd {w['csd']}, its shadow {ext}, our strips {w['edges']}")
        g = s.geometry()
        before = s.page.evaluate("window.__downs")
        m = wm_mark()
        X_.click(g[0] + g[2] - 2, g[1] + g[3] // 2)
        time.sleep(0.3)
        inside = s.page.evaluate("window.__downs") == before + 1 and not [x for x in wm_events(m) if x["ev"] == "moveresize"]
        ok &= inside
        out.append(f"a press 2 px inside the right edge reached the page {inside}")
        ours = s.win()["resizes"]
        m = wm_mark()
        X_.drag(g[0] + g[2] + 3, g[1] + g[3] // 2, 40, 0)
        g2 = wait_for(lambda: (s.geometry() if s.geometry()[2] != g[2] else None), 3) or s.geometry()
        rz = [x for x in wm_events(m) if x["ev"] == "moveresize"]
        b = g2[2] == g[2] + 40 and rz and rz[0]["dir"] == 3 and s.win()["resizes"] == ours + 1
        ok &= bool(b)
        out.append(f"a drag in the shadow at the right edge: {g[2]} to {g2[2]} wide, the manager asked {[x['dir'] for x in rz]} (GTK's edge, the frame's press on X11 (108.4): the frame's own {s.win()['resizes'] - ours})")
        s.page.click("#w-max")
        wait_for(lambda: s.win()["maximized"], 3)
        mx = wait_for(lambda: X_.frame_extents(xid) == (0, 0, 0, 0), 3)
        s.page.click("#w-max")
        wait_for(lambda: not s.win()["maximized"] and min(X_.frame_extents(xid)) > 0, 3)
        ok &= bool(mx)
        out.append(f"maximized: no shadow {bool(mx)}")
    finally:
        s.close()
    # a desktop with no compositor: GTK reads it when the frame starts (a compositor that goes away under a running
    # window is not followed: P67's first run), so a frame started then
    X_.compositor(False)
    s = Shell(e.data).start()
    try:
        up(s)
        solid = wait_for(lambda: s.win()["solid_csd"], 5)
        w2 = s.win()
        xid = int(w2["xid"])
        ext2 = X_.frame_extents(xid)
        g3 = s.geometry()
        ours = w2["resizes"]
        m = wm_mark()
        X_.drag(g3[0] + g3[2] - 2, g3[1] + g3[3] // 2, 30, 0)
        g4 = wait_for(lambda: (s.geometry() if s.geometry()[2] != g3[2] else None), 3) or s.geometry()
        rz2 = [x for x in wm_events(m) if x["ev"] == "moveresize"]
        # GTK's solid frame each side: the X window (no shadow with no compositor, so g3 is all of it) against the page;
        # GTK's window widget leaves its solid frame out (P103h's step 2: the widget 1110, the X window 1120)
        border = (g3[2] - w2["view_w"]) / 2             # the press 2 px in lies outside the page when it is over 2
        own = 1 if border > 2 else 0                     # 108.4: outside the page, the frame's own press on X11; inside, GTK's
        c_ = bool(solid) and ext2 == (0, 0, 0, 0) and g4[2] == g3[2] + 30 and rz2 and rz2[0]["dir"] == 3 and not w2["edges"] and s.win()["resizes"] == ours + own
        ok &= bool(c_)
        out.append(f"no compositor at the start: GTK's solid frame {bool(solid)}, its shadow {ext2}, the view {w2['view_w']}x{w2['view_h']} in the window {w2['w']}x{w2['h']}, its frame {border:g} px; "
                   f"a drag on its frame at the right edge: {g3[2]} to {g4[2]} wide, the manager asked {[x['dir'] for x in rz2]} (the frame's own {s.win()['resizes'] - ours})")
    finally:
        s.close()
        X_.compositor(True)
        e.close()
    report("SHL6", ok, "; ".join(out))


def shots():
    """for the founder's review (not a case): the window with GTK's shadow and corners, and the flyout, English and Arabic,
    day and night: each window's own pixels from the run's compositor, laid on a plain desktop colour (program-spec 80.13)"""
    if not SHOTS:
        print("SHOTS: no folder given (DN_SHOTS)")
        return
    os.makedirs(SHOTS, exist_ok=True)
    e, c = agreed_engine()
    X_ = xs()
    M = 48

    def save(xid, path):
        px = X_.pixels(xid)
        if not px:
            print(f"SHOT {os.path.basename(path)}: no pixels (no compositor?)")
            return
        w, h, bgra, depth = px
        write_png(path, w + 2 * M, h + 2 * M, compose([(M, M, w, h, bgra)], (w + 2 * M, h + 2 * M)))
        print(f"SHOT {os.path.basename(path)}: {w}x{h}, depth {depth}")
    try:
        for lang in ("en", "ar"):
            for theme in ("light", "dark"):
                c.call("prefs.set", {"language": lang, "theme": theme})
                tag = f"{lang}-{'day' if theme == 'light' else 'night'}"
                w = Watcher(host=True)
                s = None
                try:
                    s = bg_frame(e, extra=["--test-scheme", theme])
                    name = item_name(w)
                    subprocess.run([SHELL, "--data", e.data, "--ui", UI, "--engine", ENGINE], timeout=15, capture_output=True, env=frame_env())
                    wait_for(lambda: s.win()["mapped"], 5)
                    up(s, 15000)
                    wait_js(s.page, f"document.documentElement.lang === '{lang}' && document.documentElement.getAttribute('data-theme') === '{theme}'", 8000)
                    wait_for(lambda: s.win()["active"], 3)
                    time.sleep(1.5)
                    save(int(s.win()["xid"]), os.path.join(SHOTS, f"p67-window-{tag}.png"))
                    fly_open(s, name, 1880, 1050)
                    time.sleep(1.5)
                    save(int(s.fly()["xid"]), os.path.join(SHOTS, f"p67-flyout-{tag}.png"))
                finally:
                    if s:
                        s.close()
                    w.stop()
    finally:
        c.close()
        e.close()


def shl12():
    """83.1 (SL-I1): with the clock 12 minutes behind and no card (--help-fake), Help shows both rows as needing the
    person and no button in either: the Linux frame names no system page (its links message an empty list)"""
    d = tempdir("p72-help-")
    fake = os.path.join(d, "fake.json")
    json.dump({"clock": {"off_s": -720, "at": "2026-12-03T00:00:00Z"}, "card": None}, open(fake, "w"))
    e = Engine(extra=["--help-fake", fake]).start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d_["id"]: d_["version"] for d_ in docs}})
    c.call("first.measure")
    c.call("first.finish")
    c.close()
    s = Shell(e.data, page="main/index.html").start()
    try:
        up(s)
        s.page.evaluate("() => { DNMain.go('help'); return true; }")
        wait_js(s.page, "!document.getElementById('place-help').hidden && !!document.getElementById('hp-rows') && !document.querySelector('#hp-rows .hp-busy') && !!document.querySelector('#hp-rows [data-k=card]')", 10000)
        r = s.page.evaluate("""() => { const row = k => document.querySelector('#hp-rows [data-k=' + k + ']');
            const warn = k => !!row(k) && row(k).querySelector('.dn-dot').classList.contains('hp-warn');
            const btn = k => !!row(k) && !!row(k).querySelector('[data-act]');
            return [warn('clock'), warn('card'), btn('clock'), btn('card'), DNE.systemLink('datetime'), DNE.systemLink('driver')]; }""")
        ok = r == [True, True, False, False, False, False]
        report("SHL12", ok, f"the clock's row needs you {r[0]}, the card's {r[1]}; a button in the clock's row {r[2]}, in the card's {r[3]}; "
                            f"the frame named datetime {r[4]}, driver {r[5]}")
    finally:
        s.close()
        quit_engine_of(e.data)
        e.close()


def shl13():
    """83.2 (LX-I9): the flyout's unwatch names its own watch: the frame moves its sub as it moves the id, so the engine
    answers ok, never not_found"""
    e, c = agreed_engine()
    c.close()
    w = Watcher(host=True)
    s = None
    try:
        s = bg_frame(e)
        name = item_name(w)
        fly_open(s, name)
        s.fly_js("window.__uw = null; DNE.watch('state.watch', function () {}).then(function (w) { return DNE.call('unwatch', {sub: w.sub})"
                 ".then(function (u) { window.__uw = [!!w.ok, !!u.ok, (u.err && u.err.code) || null]; }); }); return true")
        r = wait_for(lambda: s.fly_js("return window.__uw"), 5) or [None, None, None]
        report("SHL13", r == [True, True, None], f"the flyout's watch ok {r[0]}; its unwatch ok {r[1]}, refused {r[2]}")
    finally:
        if s:
            s.close()
        w.stop()
        e.close()


# ---------------------------------------------------------------- P84b: the window at a computer's question (program-spec 95.5)

PAIR_LINE = "the window opened for a computer's question"


def sh26():
    """95.5 (decision 267 (2)), as Windows' SH26: the frame watches the pairing by its own device.pair.get (id
    999999994), whose lines never reach the page. Every pairing is started from the suite's own channel, never the page.
    Hidden: showing alone opens nothing; confirm on the home side shows the window once (a second confirm line of the
    same pairing, the window closed again between them, opens nothing); minimized at the next pairing's confirm: back;
    on the screen at the next: left as it is; a frame started while a pairing waits in confirm shows it by its get's
    answer; the new side's states open nothing; a get refused (no agreement yet) is logged and opens nothing; the frames'
    logs have the one line per opening and never the other computer's name, its system or the code"""
    from test_pair import CODE, HOME_FLOW, NAME, SYSTEM, new_keys, owner_text, script, up as pair_up
    code_ans = "code %s life 300" % CODE
    showing = [[0.1, {"state": "showing", "tries_left": 5}], [0.3, {"state": "showing", "tries_left": 4}]]
    confirm = {"state": "confirm", "tries_left": 4}
    only_showing = {"show": {"answer": code_ans, "events": showing}}
    once = dict(HOME_FLOW, show={"answer": code_ans, "events": showing + [[0.3, confirm]]})
    twice = dict(HOME_FLOW, show={"answer": code_ans, "events": showing + [[0.3, confirm], [3.0, confirm]]})
    e, c, ok_up = pair_up(True)                    # the home: agreed, its owner key made, the node up
    e2 = c2 = e3 = s = s2 = s3 = None
    notes, ok = [f"the home's engine and node up {ok_up}"], bool(ok_up)

    def evs(ch, sub):                              # the device.pair events of one watch of the suite's channel
        return [m["d"] for m in ch.events if m.get("ev") == "device.pair" and m.get("sub") == sub]

    def states(ch, sub):
        return [x.get("state") for x in evs(ch, sub)]

    def pump(ch, pred, timeout=10):
        return bool(wait_for(lambda: pred() or ch.wait_event(lambda x: False, 0.1), timeout))

    def pairing(flow):
        script(e, flow)
        sub = c.next_id + 1                        # new's id is its watch's sub
        return sub, bool(c.call("device.pair.new").get("ok"))

    def end(sub):                                  # cancelled once every event of its script came
        c.call("device.pair.cancel")
        return pump(c, lambda: "failed" in states(c, sub))

    def lines():
        return s.log().count(PAIR_LINE)

    def shown(sh):                                 # on the screen: mapped and not minimized
        w = sh.win()
        return w["visible"] and w["mapped"] and not w["minimized"] and not w["hidden"]

    def away(sh):
        w = sh.win()
        return not w["visible"] and not w["mapped"]

    def second_start(sh):                          # DeepNile opened again: the first frame shows its window
        subprocess.run([SHELL, "--data", sh.data, "--ui", UI, "--engine", ENGINE], timeout=15, capture_output=True, env=frame_env())

    try:
        s = Shell(e.data, extra=["--background"]).start()
        wait_for(lambda: "READY" in s.log(), 15)
        hidden0 = away(s)
        # the page's own watch too (shown a moment for it): two confirm lines then reach the frame's channel (95.7)
        second_start(s)
        wait_for(lambda: shown(s), 5)
        up(s)
        own = s.page.evaluate("""async () => { window.__frame = 0; chrome.webview.addEventListener('message', ev => { const m = ev.data || {};
              if (m.re === 999999994 || m.sub === 999999994) window.__frame++; });
              const r = await DNE.call('device.pair.get'); return !!r.ok; }""")
        s.page.click("#w-close")
        rehid0 = wait_for(lambda: away(s), 5)
        ok &= hidden0 and own is True and bool(rehid0)
        notes.append(f"started hidden {hidden0}; the page's own get ok {own}")

        # showing alone: nothing opens
        sub, new_ok = pairing(only_showing)
        seen = pump(c, lambda: any(x.get("state") == "showing" and x.get("tries_left") == 4 for x in evs(c, sub)))
        time.sleep(1.0)
        a = new_ok and seen and away(s) and lines() == 0
        ok &= a and end(sub)
        notes.append(f"showing (tries 5, 4): the window shown {not away(s)}, the line {lines()}")

        # confirm while hidden: shown once; the same pairing's second confirm, the window closed again, opens nothing
        sub, _ = pairing(twice)
        opened = wait_for(lambda: shown(s), 10)
        logged = wait_for(lambda: lines() == 1, 3)
        s.page.click("#w-close")
        rehid = wait_for(lambda: away(s), 5)
        c.wait_event(lambda x: False, 0.2)
        before2 = states(c, sub).count("confirm")    # 1: closed again before the second confirm came
        second = pump(c, lambda: states(c, sub).count("confirm") >= 2)
        time.sleep(1.0)
        b = bool(opened) and bool(logged) and bool(rehid) and before2 == 1 and second and away(s) and lines() == 1
        ok &= b and end(sub)
        notes.append(f"confirm while hidden: shown {bool(opened)}, the line {bool(logged)}; closed again before the second confirm {before2 == 1}; "
                     f"the second came {second}: shown {not away(s)}, the lines {lines()}")

        # minimized at the next pairing's confirm: back (and so the mark was cleared by the last pairing's end)
        second_start(s)
        wait_for(lambda: shown(s), 5)
        s.page.click("#w-min")
        mini = wait_for(lambda: s.win()["minimized"], 5)
        sub, _ = pairing(once)
        back = wait_for(lambda: shown(s), 10)
        logged2 = wait_for(lambda: lines() == 2, 3)
        pump(c, lambda: "confirm" in states(c, sub))
        cm = bool(mini) and bool(back) and bool(logged2)
        ok &= cm and end(sub)
        notes.append(f"minimized {bool(mini)} at confirm: back {bool(back)}, the lines {lines()}")

        # on the screen at the next: left as it is
        sub, _ = pairing(once)
        conf = pump(c, lambda: "confirm" in states(c, sub))
        time.sleep(1.0)
        d = conf and shown(s) and lines() == 2
        ok &= d and end(sub)
        notes.append(f"on the screen at confirm {conf}: the lines still {lines()}")
        leaked = s.page.evaluate("window.__frame")
        ok &= leaked == 0
        notes.append(f"the frame's own lines that reached the page {leaked}")

        # a frame started while a pairing waits in confirm: its get's answer shows the window
        s.close()
        sub, _ = pairing(once)
        conf = pump(c, lambda: "confirm" in states(c, sub))
        s = Shell(e.data, extra=["--background"]).start()
        by_get = wait_for(lambda: shown(s), 10)
        logged3 = wait_for(lambda: lines() == 3, 3)
        f1 = conf and bool(by_get) and bool(logged3)
        ok &= f1 and end(sub)
        notes.append(f"a frame started in confirm {conf}: shown by its get's answer {bool(by_get)}, the lines {lines()}")

        # the new side: looking, found, pairing, done open nothing
        e2, c2, ok2 = pair_up(False, new_keys)
        s2 = Shell(e2.data, extra=["--background"]).start()
        wait_for(lambda: "READY" in s2.log(), 15)
        own_done = {"state": "done", "_write": [os.path.join(e2.data, "keys", "device.key.owner"), owner_text()]}
        script(e2, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.3, {"state": "found"}],
                                                         [0.2, {"state": "pairing"}], [0.2, own_done]]},
                    "history": {"answer": "history none", "events": []}})
        sub2 = c2.next_id + 1
        entered = bool(c2.call("device.pair.enter", {"code": CODE}).get("ok"))
        done = pump(c2, lambda: "done" in states(c2, sub2))
        time.sleep(1.0)
        seen2 = states(c2, sub2)
        n_states = [x for i, x in enumerate(seen2) if i == 0 or seen2[i - 1] != x]
        g = ok2 and entered and done and away(s2) and PAIR_LINE not in s2.log()
        ok &= g
        notes.append(f"the new side {n_states}: shown {not away(s2)}, the line {s2.log().count(PAIR_LINE)}")

        # a get refused (an engine not yet agreed): logged, taken, nothing opens
        e3 = Engine().start()
        s3 = Shell(e3.data).start()
        up(s3)
        refused = wait_for(lambda: "the frame's watch of a pairing was refused (not_ready)" in s3.log(), 5)
        ok &= bool(refused)
        notes.append(f"before the agreement: the get refused and logged {bool(refused)}")

        logs = s.log() + s2.log() + s3.log()
        leak = [w for w, x in (("the name", NAME), ("the system", SYSTEM), ("the code", CODE)) if x in logs]
        ok &= not leak
        notes.append(f"in the frames' logs: {leak or 'no name, system or code'}")
        report("SH26", ok, "; ".join(notes))
    finally:
        for x in (s3, s2, s):
            if x:
                x.close()
        for ch in (c2, c):
            if ch:
                ch.close()
        for x in (e3, e2, e):
            if x:
                x.close()


REFUSED_LINE = "the frame's watch of a pairing was refused (not_ready)"
SET_LINE = "the frame's watch of a pairing set, after a refusal"
FRAME_REFUSAL = {"code": "bad_request", "key": "err.bad_request", "d": {}}


def sh27():
    """95.5 (added 3 Dec 11:50), as Windows' SH27. (a) A frame on a fresh data folder, the terms not agreed: its get
    refused and logged once; the page agrees (its own legal.agree, which the frame follows to its answer) and the get is
    asked at once, not 30 s later; a pairing then reaches confirm with the window closed: it opens once. (b) The frame's
    own ids are its own: page messages with ids 999999990 and above (999999994 among them) are answered bad_request by
    the frame and never reach the engine (their prefs.set leaves the engine's language as it was; the engine's log
    never shows the id); 999999989 still does. (c) The terms agreed by another client (no legal.agree of the page's to
    follow): the refused get is asked again every 30 s, refused again with no second line, and answered at the next"""
    from test_pair import CODE, HOME_FLOW, NAME, SYSTEM, newest, script
    from test_profile import agree, engine, node_state
    code_ans = "code %s life 300" % CODE
    showing = [[0.1, {"state": "showing", "tries_left": 5}], [0.3, {"state": "showing", "tries_left": 4}]]
    once = dict(HOME_FLOW, show={"answer": code_ans, "events": showing + [[0.3, {"state": "confirm", "tries_left": 4}]]})
    e = e2 = c = c2 = s = s2 = None
    notes, ok = [], True

    def when(sh, text, timeout):                   # by this suite's clock, the moment a line was first seen in the log
        return time.time() if wait_for(lambda: text in sh.log(), timeout) else None

    def states(ch, sub):
        return [m["d"].get("state") for m in ch.events if m.get("ev") == "device.pair" and m.get("sub") == sub]

    def pump(ch, pred, timeout=10):
        return bool(wait_for(lambda: pred() or ch.wait_event(lambda x: False, 0.1), timeout))

    def shown(sh):
        w = sh.win()
        return w["visible"] and w["mapped"] and not w["minimized"] and not w["hidden"]

    def away(sh):
        w = sh.win()
        return not w["visible"] and not w["mapped"]

    logs = ""
    try:
        # (a) the page agrees: the refused get asked at once
        e, _ = engine("normal")                    # the fake node's engine, a fresh data folder, the terms not agreed
        c = e.chan()
        s = Shell(e.data, extra=["--background"]).start()
        wait_for(lambda: "READY" in s.log(), 15)
        t_ref = when(s, REFUSED_LINE, 20)
        subprocess.run([SHELL, "--data", s.data, "--ui", UI, "--engine", ENGINE], timeout=15, capture_output=True, env=frame_env())   # shown a moment
        wait_for(lambda: shown(s), 5)
        up(s)
        agreed = s.page.evaluate("""async () => { const g = await DNE.call('legal.get'); const v = {};
              for (const d of g.r.docs) v[d.id] = d.version;
              const r = await DNE.call('legal.agree', {versions: v}); return !!r.ok; }""")
        t_agreed = time.time()
        t_set = when(s, SET_LINE, 10)
        at_once = bool(t_ref) and bool(t_set) and t_set - t_agreed < 3 and t_set - t_ref < 25
        s.page.click("#w-close")
        rehid = wait_for(lambda: away(s), 5)
        owner = bool(c.call("id.owner.new").get("ok"))
        node = wait_for(lambda: "--owner-key" in newest(e).get("argv", []) and node_state(c) == "up", 20)
        script(e, once)
        sub = c.next_id + 1                        # new's id is its watch's sub
        new_ok = bool(c.call("device.pair.new").get("ok"))
        opened = wait_for(lambda: shown(s), 10)
        conf = pump(c, lambda: "confirm" in states(c, sub))
        time.sleep(1.0)
        n_open, n_ref = s.log().count(PAIR_LINE), s.log().count(REFUSED_LINE)
        a = agreed is True and at_once and bool(rehid) and owner and bool(node) and new_ok and bool(opened) and conf and n_open == 1 and n_ref == 1
        ok &= a
        notes.append(f"(a) refused and logged {n_ref}; the page agreed {agreed}: asked again at once {at_once} "
                     f"({(t_set - t_agreed) if t_set else -1:.1f} s after the agreement); closed {bool(rehid)}; confirm {conf}: shown {bool(opened)}, the line {n_open}")
        c.call("device.pair.cancel")
        pump(c, lambda: "failed" in states(c, sub))

        # (b) the frame's own ids are its own (the window is on the screen: its page runs)
        c.call("prefs.set", {"language": "en"})
        got = s.page.evaluate("""async () => {
              const send = (m) => new Promise(res => {
                  const f = ev => { const x = ev.data || {}; if (x.re === m.id) { chrome.webview.removeEventListener('message', f); res(x); } };
                  chrome.webview.addEventListener('message', f); chrome.webview.postMessage(m);
                  setTimeout(() => { chrome.webview.removeEventListener('message', f); res(null); }, 3000); });
              const out = [await send({id: 999999994, op: 'device.pair.get'})];
              for (const id of [999999990, 999999995, 999999999, 1000000005]) out.push(await send({id: id, op: 'prefs.set', a: {language: 'ar'}}));
              out.push(await send({id: 999999989, op: 'prefs.get'}));
              return out; }""", 40)
        lang = c.call("prefs.get")["r"].get("language")
        refused = [bool(x) and x.get("ok") is False and x.get("err") == FRAME_REFUSAL for x in got[:5]]
        passed = bool(got[5]) and got[5].get("ok") is True
        in_engine_log = "999999994" in e.log() or "999999990" in e.log()
        b = all(refused) and passed and lang == "en" and not in_engine_log
        ok &= b
        notes.append(f"(b) the page's ids 999999994, 999999990, 999999995, 999999999, 1000000005 refused by the frame {refused}; "
                     f"999999989 answered by the engine {passed}; the engine's language still {lang}; the id in the engine's log {in_engine_log}")
        logs += s.log()
        s.close()
        s = None

        # (c) agreed by another client: asked again every 30 s, until answered
        e2, _ = engine("normal")
        c2 = e2.chan()
        s2 = Shell(e2.data, extra=["--background"]).start(connect=False)   # its log only
        t0 = when(s2, REFUSED_LINE, 20)
        time.sleep(35)                             # the first 30 s passed: asked again, refused again
        n_ref2, early = s2.log().count(REFUSED_LINE), SET_LINE in s2.log()
        agreed2 = bool(agree(c2).get("ok"))
        t_set2 = when(s2, SET_LINE, 35)
        gap = (t_set2 - t0) if (t0 and t_set2) else -1
        cc = bool(t0) and n_ref2 == 1 and not early and agreed2 and 55 <= gap <= 66 and s2.log().count(REFUSED_LINE) == 1
        ok &= cc
        notes.append(f"(c) refused, and again 30 s later with no second line {n_ref2 == 1 and not early}; agreed by the suite's channel {agreed2}: "
                     f"the watch set {gap:.1f} s after the first refusal (the second 30 s)")
        logs += s2.log()

        leak = [w for w, x in (("the name", NAME), ("the system", SYSTEM), ("the code", CODE)) if x in logs]
        ok &= not leak
        notes.append(f"in the frames' logs: {leak or 'no name, system or code'}")
        report("SH27", ok, "; ".join(notes))
    finally:
        for x in (s2, s):
            if x:
                x.close()
        for ch in (c2, c):
            if ch:
                ch.close()
        for x in (e2, e):
            if x:
                x.close()


# ---------------------------------------------------------------- section 105: WebKit's sandbox (round P103d)
# WSL's kernel has no AppArmor restriction, so the refusal is the frame's test switch (--test-sandbox); the real one is
# dn-gnome's (test_desk_real.py's RS cases).

def sb_frame(data, extra, lang=None):
    """a frame whose check the test switch refuses: its own process (it shows its message and answers it itself)"""
    args = [SHELL, "--data", data, "--ui", UI, "--engine", ENGINE, "--test", "--test-scheme", "light"] + list(extra)
    env = frame_env()
    for k in ("LC_ALL", "LC_MESSAGES", "LANG"):
        env.pop(k, None)
    env["LANG"] = lang or "en_US.UTF-8"
    out = open(os.path.join(OUT, "frames.txt"), "a", encoding="utf-8")
    out.write(f"\n== {time.strftime('%H:%M:%S')} {' '.join(args[3:])} (LANG {env['LANG']})\n")
    out.flush()
    p = subprocess.Popen(args, stdout=out, stderr=subprocess.STDOUT, start_new_session=True, env=env)
    out.close()
    return p


def sb_wait(p, timeout=20):
    try:
        return p.wait(timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(5)
        return "hung"


def sb_lines(data):
    """the frame's log lines without their times"""
    return [ln.split(" ", 1)[1] for ln in Shell(data).log().splitlines() if " " in ln]


def sb_engines(data):
    r = subprocess.run(["ps", "-u", str(os.getuid()), "-o", "args="], capture_output=True, text=True)
    return [ln for ln in r.stdout.splitlines() if "dn-engine" in ln and data in ln]


def sb_follows(lines, starts):
    """each of STARTS begins a line, in this order"""
    i = 0
    for ln in lines:
        if i < len(starts) and ln.startswith(starts[i]):
            i += 1
    return i == len(starts)


def sb1():
    """105.1: `dn-shell --sandbox-check` alone: 0 here, 5 with the test switch (either cause), 1 without --test or with
    a cause it does not know, and nothing printed; a frame given --test-sandbox without --test refuses to start (LX-I4)"""
    words = ([], ["--test", "--test-sandbox", "apparmor"], ["--test", "--test-sandbox", "off"], ["--test-sandbox", "apparmor"],
             ["--test", "--test-sandbox", "maybe"])
    rs = [subprocess.run([SHELL, "--sandbox-check"] + w, capture_output=True, timeout=10, env=frame_env()) for w in words]
    codes = [r.returncode for r in rs]
    quiet = all(not r.stdout and not r.stderr for r in rs)
    d = tempdir("sb1-")
    fr = subprocess.run([SHELL, "--data", d, "--ui", UI, "--engine", ENGINE, "--test-sandbox", "apparmor"], capture_output=True, timeout=20, env=frame_env())
    no_log = not os.path.isdir(os.path.join(d, "logs"))
    ok = codes == [0, 5, 5, 1, 1] and quiet and fr.returncode == 1 and no_log
    report("SB1", ok, f"--sandbox-check's exits {codes} (want [0, 5, 5, 1, 1]), nothing printed {quiet}; a frame with --test-sandbox and no "
                      f"--test: exit {fr.returncode}, no log {no_log}")


def sb2():
    """105.2, SB-I3: a refused frame: START, SANDBOX with the cause, the message A shown on the display and answered
    close, exit 5; afterwards no frame.running, no web view's folder and no engine"""
    d = tempdir("sb2-")
    mark = wm_mark()
    t0 = time.time()
    code = sb_wait(sb_frame(d, ["--test-sandbox", "apparmor", "--test-sandbox-answer", "close"]))
    took = time.time() - t0
    lines = sb_lines(d)
    order = sb_follows(lines, ["START dn-shell", "SANDBOX refused (AppArmor's restriction on user namespaces)", "SANDBOX the message A shown",
                               "SANDBOX answered: close"])
    maps = [e for e in wm_events(mark) if e.get("ev") == "map"]
    left = [x for x in ("frame.running", "webview") if os.path.exists(os.path.join(d, x))]
    eng = sb_engines(d)
    ok = code == 5 and order and len(maps) >= 1 and not left and not eng and not any(ln.startswith(("PHASE", "SHOWN", "READY")) for ln in lines)
    report("SB2", ok, f"exit {code} after {took:.1f} s; the lines in order {order} ({[ln[:60] for ln in lines]}); windows mapped on the display "
                      f"{len(maps)}; left in the data folder {left or 'nothing'}; engines {len(eng)}")


def sb3():
    """105.4: the message B for `off` (no "get" button: a test's get answers close), A's get opening the download page
    (a test opens nothing), and the Arabic words and page with LANG=ar_EG.UTF-8"""
    notes, ok = [], True
    for name, cause, answer, lang, want in (
            ("B", "off", "get", None, ["SANDBOX refused (user namespaces are off)", "SANDBOX the message B shown", "SANDBOX answered: close"]),
            ("A get", "apparmor", "get", None, ["SANDBOX the message A shown", "SANDBOX answered: get",
                                                "OPENED download https://deepnile.com/download/ (a test: nothing opened)"]),
            ("A Arabic", "apparmor", "get", "ar_EG.UTF-8", ["SANDBOX the message A shown (Arabic)", "SANDBOX answered: get",
                                                            "OPENED download https://deepnile.com/ar/download/ (a test: nothing opened)"])):
        d = tempdir("sb3-")
        code = sb_wait(sb_frame(d, ["--test-sandbox", cause, "--test-sandbox-answer", answer], lang))
        lines = sb_lines(d)
        one = code == 5 and sb_follows(lines, want) and not sb_engines(d)
        ok &= one
        notes.append(f"{name}: exit {code}, {'as written' if one else [ln[:70] for ln in lines]}")
    report("SB3", ok, "; ".join(notes))


def sb4():
    """105.2: a second refused start while the first shows its message ends at once with exit 5 and shows nothing: one
    SANDBOX refusal in the log"""
    d = tempdir("sb4-")
    first = sb_frame(d, ["--test-sandbox", "apparmor"])          # waits for the person
    try:
        shown = wait_for(lambda: any(ln.startswith("SANDBOX the message A shown") for ln in sb_lines(d)), 15)
        mark = wm_mark()
        t0 = time.time()
        code = sb_wait(sb_frame(d, ["--test-sandbox", "apparmor", "--test-sandbox-answer", "close"]), 10)
        took = time.time() - t0
        time.sleep(0.5)
        maps = [e for e in wm_events(mark) if e.get("ev") == "map"]
        n = sum(1 for ln in sb_lines(d) if ln.startswith("SANDBOX refused"))
        still = first.poll() is None
        ok = bool(shown) and code == 5 and took < 3 and not maps and n == 1 and still
        report("SB4", ok, f"the first's message shown {bool(shown)}; the second: exit {code} after {took:.1f} s, windows mapped {len(maps)}; "
                          f"refusals in the log {n}; the first still showing its message {still}")
    finally:
        if first.poll() is None:
            first.send_signal(signal.SIGTERM)
            sb_wait(first, 10)


# ---------------------------------------------------------------- section 106: the icon's menu (round P103e)

def menu_obj(name, iface="com.canonical.dbusmenu"):
    import dbus
    return dbus.Interface(tray_bus().get_object(name, "/MenuBar", introspect=False), iface)


def menu_items(layout):
    """GetLayout's answer as [(id, label, type)] of the root's children, and the revision"""
    rev, (rid, rprops, kids) = layout
    return int(rev), [(int(k[0]), str(k[1].get("label", "")), str(k[1].get("type", ""))) for k in kids]


def dbus_refused(f):
    """the D-Bus error's name a call ends with, or None when it answers"""
    import dbus
    try:
        f()
        return None
    except dbus.DBusException as x:
        return x.get_dbus_name()


def shl14():
    """106: the fake watcher as Ubuntu's AppIndicator extension (--menu): the item kept, its Menu /MenuBar; the layout's
    four children and their words (English, ltr; then Arabic, rtl, from engine.json's language); Sharing opens the
    flyout; Open hides it and shows the window; an unknown id refused; Quit ends the frame and the engine"""
    import dbus
    e, c = agreed_engine()
    w = Watcher(host=True, mode="--menu")
    s = None
    out, ok = [], True
    try:
        s = bg_frame(e)
        name = item_name(w)
        chk = w.wait("item-checked", 10)
        kept = bool(chk) and chk[-1].get("kept") is True
        menu_path = str(item_props(name).get("Menu", ""))
        icon = wait_for(lambda: s.fly()["tray"]["icon"] == 1, 5)
        a = kept and menu_path == "/MenuBar" and bool(icon)
        ok &= a
        out.append(f"Ubuntu's watcher read {chk[-1].get('read') if chk else None}: kept {kept}; Menu {menu_path}; the icon {bool(icon)}")
        m = menu_obj(name)
        mp = menu_obj(name, dbus.PROPERTIES_IFACE)
        # 122.2: the engine's terms are agreed here, so the frame's own watch puts the pause line in (revision 2)
        wait_for(lambda: len(menu_items(m.GetLayout(0, -1, dbus.Array([], signature="s")))[1]) == 5, 10)
        rev, items = menu_items(m.GetLayout(0, -1, dbus.Array([], signature="s")))
        tdir = str(mp.Get("com.canonical.dbusmenu", "TextDirection"))
        ver = int(mp.Get("com.canonical.dbusmenu", "Version"))
        want = [(1, "Open DeepNile", ""), (2, "Sharing\u2026", ""), (5, "Pause sharing for an hour", ""), (3, "", "separator"), (4, "Quit DeepNile", "")]
        b = rev == 2 and items == want and tdir == "ltr" and ver == 3
        ok &= b
        out.append(f"the layout (revision {rev}, version {ver}, {tdir}): {items}")
        c.call("prefs.set", {"language": "ar"})
        _, items_ar = menu_items(m.GetLayout(0, -1, dbus.Array([], signature="s")))
        tdir_ar = str(mp.Get("com.canonical.dbusmenu", "TextDirection"))
        want_ar = [(1, "\u0627\u0641\u062a\u062d DeepNile", ""), (2, "\u0627\u0644\u0645\u0634\u0627\u0631\u0643\u0629\u2026", ""),
                   (5, PAUSE_AR, ""), (3, "", "separator"), (4, "\u0627\u062e\u0631\u062c \u0645\u0646 DeepNile", "")]   # P138's words (tray.inc)
        b2 = items_ar == want_ar and tdir_ar == "rtl"
        ok &= b2
        out.append(f"with the program's language Arabic: the words as written {items_ar == want_ar}, {tdir_ar}")
        c.call("prefs.set", {"language": "en"})
        bad_p = dbus_refused(lambda: m.GetProperty(9, "label"))
        bad_l = dbus_refused(lambda: m.GetLayout(9, -1, dbus.Array([], signature="s")))
        one = str(m.GetProperty(1, "label"))
        c_ = bad_p == bad_l == "org.freedesktop.DBus.Error.InvalidArgs" and one == "Open DeepNile"
        ok &= c_
        out.append(f"GetProperty(1, label) {one!r}; id 9: GetProperty {bad_p}, GetLayout {bad_l}")
        m.Event(2, "clicked", dbus.Int32(0, variant_level=1), dbus.UInt32(0))
        f1 = wait_for(lambda: s.fly()["visible"], 5)
        m.Event(1, "clicked", dbus.Int32(0, variant_level=1), dbus.UInt32(0))
        f2 = wait_for(lambda: s.win()["mapped"] and not s.fly()["visible"], 5)
        logged = all(x in s.log() for x in ("TRAY the menu's Sharing", "TRAY the menu's Open DeepNile"))
        d_ = bool(f1) and bool(f2) and logged
        ok &= d_
        out.append(f"Sharing: the flyout open {bool(f1)}; Open DeepNile: the window shown and the flyout closed {bool(f2)}; logged {logged}")
        up(s)
        try:
            m.Event(4, "clicked", dbus.Int32(0, variant_level=1), dbus.UInt32(0))
        except Exception:
            pass                                         # the frame may end before it answers
        code = s.p.wait(10)
        eng = e.p.wait(15)
        q = "TRAY the menu's Quit DeepNile" in s.log() and "QUIT DeepNile quit by its owner" in s.log()
        f_ = code == 0 and eng == 0 and q
        ok &= f_
        out.append(f"Quit DeepNile: the frame ended {code}, the engine {eng}, logged {q}")
        report("SHL14", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        w.stop()
        c.close()
        e.close()


def shl15():
    """106.3, TM-I2: a watcher that drops the item (--drop, as Ubuntu's extension drops one it cannot show): no icon, the
    page told, Settings' line shown; not registered again"""
    e, c = agreed_engine()
    c.close()
    w = Watcher(host=True, mode="--drop")
    s = None
    out, ok = [], True
    try:
        s = bg_frame(e)
        name = item_name(w)
        chk = w.wait("item-checked", 10)
        n0 = wait_for(lambda: s.fly()["tray"]["why"] == "no icon: the watcher dropped it", 5)
        icon = s.fly()["tray"]["icon"]
        told = page_tray(s)
        subprocess.run([SHELL, "--data", e.data, "--ui", UI, "--engine", ENGINE], timeout=15, capture_output=True, env=frame_env())
        wait_for(lambda: s.win()["mapped"], 5)
        up(s)
        s.page.evaluate("() => { DNMain.go('settings'); return true; }")
        line = wait_js(s.page, "!!document.getElementById('se-notray')", 5000)
        time.sleep(2)
        regs = len(w.events("item-registered"))
        ok = bool(name) and bool(chk) and bool(n0) and icon == 0 and told is False and line and regs == 1
        out.append(f"registered {name}, dropped by the watcher {bool(chk)}; the frame: {s.fly()['tray']['why']} (icon {icon}); the page told {told}; "
                   f"Settings' line {line}; registrations {regs}")
        report("SHL15", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        w.stop()
        e.close()


# ---------------------------------------------------------------- 108: the window's icon on X11 (round P103h)

ICONS = os.path.join(ROOT, "tools", "app", "shell", "linux", "icons")
ICON_ID = "org.deepnile.DeepNile"


def png_rgba(path):
    """a PNG of 8-bit RGBA, not interlaced (make_icons.py's), as (width, height, bytes RGBA)"""
    import struct
    b = open(path, "rb").read()
    w, h, depth, kind, _c, _f, inter = struct.unpack(">IIBBBBB", b[16:29])
    assert depth == 8 and kind == 6 and inter == 0, (path, depth, kind, inter)
    i, idat = 8, b""
    while i < len(b):
        n, typ = struct.unpack(">I4s", b[i:i + 8])
        if typ == b"IDAT":
            idat += b[i + 8:i + 8 + n]
        i += 12 + n
    raw, out, st = zlib.decompress(idat), bytearray(), w * 4
    prev = bytearray(st)
    for y in range(h):
        f, line = raw[y * (st + 1)], bytearray(raw[y * (st + 1) + 1:(y + 1) * (st + 1)])
        for x in range(st):
            a = line[x - 4] if x >= 4 else 0
            c = prev[x - 4] if x >= 4 else 0
            up_ = prev[x]
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + up_) & 255
            elif f == 3:
                line[x] = (line[x] + (a + up_) // 2) & 255
            elif f == 4:
                p = a + up_ - c
                pa, pb, pc = abs(p - a), abs(p - up_), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else up_ if pb <= pc else c)) & 255
        out += line
        prev = line
    return w, h, bytes(out)


def net_wm_icons(xid):
    """_NET_WM_ICON as {size: [ARGB, ...]} (EWMH: width, height, then width*height pixels, again for each size)"""
    v = xs().prop(xid, "_NET_WM_ICON")
    out, i = {}, 0
    v = [x & 0xFFFFFFFF for x in (v or [])]
    while i + 2 <= len(v):
        w, h = v[i], v[i + 1]
        if w <= 0 or h <= 0 or i + 2 + w * h > len(v):
            break
        out[w] = v[i + 2:i + 2 + w * h]
        i += 2 + w * h
    return out


def same_icon(px, path):
    """XI-2: the window's pixels against the approved PNG's: every pixel's alpha within 2, and the colour of every
    opaque one within 2 (GDK 4 writes the texture as it downloads it, premultiplied, so only opaque pixels keep their
    colour as the file has it). (bad pixels, opaque pixels compared)"""
    w, h, rgba = png_rgba(path)
    if len(px) != w * h:
        return w * h, 0
    bad = opaque = 0
    for k, v in enumerate(px):
        r, g, b, a = rgba[4 * k:4 * k + 4]
        if abs(((v >> 24) & 255) - a) > 2:
            bad += 1
        elif a == 255:
            opaque += 1
            if max(abs(((v >> 16) & 255) - r), abs(((v >> 8) & 255) - g), abs((v & 255) - b)) > 2:
                bad += 1
    return bad, opaque


def shl16():
    """108.5, XI-1, XI-2: the window's _NET_WM_ICON on X11: (a) the icon built in, with no icon of ours in the theme;
    (b) the theme's, with the eight pictures placed as M7 places them; the log says which. By name GTK sends the
    theme's fixed sizes only: hicolor's index calls 256x256/apps scalable, and GTK sends a scalable icon at 48 (P103h's
    step 2: 16 to 128 and a second 48, never the 256), so (b) wants the seven and compares the 128"""
    e = Engine().start()
    out, ok = [], True
    system = [p for p in (f"/usr/share/icons/hicolor/{n}x{n}/apps/{ICON_ID}.png" for n in (16, 32, 48, 64, 128, 256))
              if os.path.exists(p)] + [p for p in (f"/usr/local/share/icons/hicolor/{n}x{n}/apps/{ICON_ID}.png"
                                                    for n in (16, 32, 48, 64, 128, 256)) if os.path.exists(p)]
    if system:
        out.append(f"the system's hicolor holds ours ({len(system)} files): (a) cannot see the built-in icon")
        ok = False
    try:
        for part, sizes, big in (("a", [16, 22, 24, 32, 48, 64], 64), ("b", [16, 22, 24, 32, 48, 64, 128, 256], 128)):
            home = tempdir(f"p103h-data-{part}-")
            if part == "b":
                for n in sizes:
                    d = os.path.join(home, "icons", "hicolor", f"{n}x{n}", "apps")
                    os.makedirs(d, exist_ok=True)
                    shutil.copyfile(os.path.join(ICONS, f"deepnile-{n}.png"), os.path.join(d, ICON_ID + ".png"))
            s = Shell(e.data, env={"XDG_DATA_HOME": home}).start()
            try:
                up(s)
                xid = int(s.win()["xid"])
                icons = wait_for(lambda: net_wm_icons(xid) or None, 5) or {}
                got = sorted(icons)
                want_sizes = sizes if part == "a" else [n for n in sizes if n != 256]
                bad, opaque = same_icon(icons.get(big, []), os.path.join(ICONS, f"deepnile-{big}.png"))
                said = [ln.split(" ", 2)[-1] for ln in s.log().splitlines() if " ICON " in ln or ln.startswith("ICON ")]
                want = "built in" if part == "a" else "the theme's"
                this = got == want_sizes and bad == 0 and opaque > big * big // 4 and bool(said) and want in said[-1]
                ok = ok and this
                out.append(f"({part}) sizes {got}; the {big}'s pixels: {bad} unlike the file, {opaque} opaque compared; "
                           f"the log: {said}")
            finally:
                s.close()
        report("SHL16", ok, "; ".join(out))
    finally:
        e.close()


def shl17():
    """108.4, XI-6: on X11 the window manager keeps the release of the moves and resizes it carries out (fake_wm.py takes
    the pointer until the release, as KWin): (a) a move by the bar, then at once the bottom-right corner 4 px out;
    (b) the bar again; (c) a press in the page, the right edge 4 px out, then the bar. No first press lost"""
    e = Engine().start()
    s = Shell(e.data).start()
    out, ok = [], True
    try:
        up(s)
        X_ = xs()
        wait_for(lambda: s.win()["regions"] > 0, 5)
        counting(s)
        time.sleep(0.3)
        px, py = s.page.evaluate(DRAG_POINT)

        def step(name, where, dx, dy, want, moved):
            g = s.geometry()
            m = wm_mark()
            d0 = s.page.evaluate("window.__downs")
            x, y = where(g)
            X_.drag(x, y, dx, dy)
            g2 = wait_for(lambda: (s.geometry() if s.geometry() != g else None), 3) or s.geometry()
            asked = [x_["dir"] for x_ in wm_events(m) if x_["ev"] == "moveresize"]
            downs = s.page.evaluate("window.__downs") - d0
            if moved:
                good = g2[:2] == (g[0] + dx, g[1] + dy) and g2[2:] == g[2:]
            else:
                good = g2[:2] == g[:2] and g2[2:] == (g[2] + dx, g[3] + dy)
            this = asked[:1] == [want] and good and downs == 0
            out.append(f"{name}: {g} to {g2}, the manager asked {asked}, the page saw {downs} presses ({'right' if this else 'WRONG'})")
            return this

        bar = lambda g: (g[0] + px, g[1] + py)
        ok &= step("(a) the bar", bar, 40, 30, 8, True)
        ok &= step("(a) then the bottom-right corner 4 px out", lambda g: (g[0] + g[2] + 4, g[1] + g[3] + 4), 30, 20, 4, False)
        ok &= step("(b) the bar again", bar, -40, -30, 8, True)
        g = s.geometry()
        d0 = s.page.evaluate("window.__downs")
        X_.click(g[0] + g[2] / 2, g[1] + 200)
        time.sleep(0.3)
        out.append(f"(c) a press in the page: the page saw {s.page.evaluate('window.__downs') - d0}")
        ok &= step("(c) the right edge 4 px out", lambda g: (g[0] + g[2] + 4, g[1] + g[3] // 2), 30, 0, 3, False)
        ok &= step("(c) then the bar", bar, 20, 20, 8, True)
        start = [ln.split(" START ", 1)[1][:40] for ln in s.log().splitlines() if " START " in ln][-1:]
        report("SHL17", ok, f"{start}; " + "; ".join(out))
    finally:
        s.close()
        e.close()


def aa_label(pid="self"):
    """a process's AppArmor label as the kernel shows it ("" where the kernel has none)"""
    for p in (f"/proc/{pid}/attr/apparmor/current", f"/proc/{pid}/attr/current"):
        try:
            with open(p, "rb") as f:
                t = f.read().rstrip(b"\0\n ").decode("utf-8", "replace")
            if t:
                return t
        except OSError:
            pass
    return ""


def shl19():
    """121 (round P118): a link's program started by its desktop entry. The case's own entry (its Exec a script that
    writes its words, its startup id and its AppArmor label) is the handler of https in the case's own mimeapps.list.
    --test-links own: Help's guide reaches the script with its address and a startup id, the log names the entry (and the
    child's step only when the frame runs under a profile); --test-links gtk: the same address by GtkUriLauncher; an
    unknown name refused; the frame's own label unchanged (LK-I2); the switch without --test, or with another word,
    refused (exit 1, LX-I4)"""
    e = Engine().start()
    t = tempdir("p118-links-")
    cfg, dat = os.path.join(t, "config"), os.path.join(t, "data")
    os.makedirs(os.path.join(dat, "applications"))
    os.makedirs(cfg)
    marker = os.path.join(t, "opened.txt")
    script = os.path.join(t, "opener.sh")
    with open(script, "w") as f:
        f.write("#!/bin/sh\n{ printf 'args=%%s\\n' \"$*\"; printf 'startup=%%s\\n' \"${DESKTOP_STARTUP_ID:-}${XDG_ACTIVATION_TOKEN:-}\"; "
                "printf 'label=%%s\\n' \"$(cat /proc/self/attr/apparmor/current 2>/dev/null || cat /proc/self/attr/current 2>/dev/null)\"; } >> '%s'\n" % marker)
    os.chmod(script, 0o755)
    with open(os.path.join(dat, "applications", "dn-test-opener.desktop"), "w") as f:
        f.write("[Desktop Entry]\nType=Application\nName=DN test opener\nExec=%s %%u\nMimeType=x-scheme-handler/https;\nStartupNotify=true\n"
                "NoDisplay=true\n" % script)
    with open(os.path.join(cfg, "mimeapps.list"), "w") as f:
        f.write("[Default Applications]\nx-scheme-handler/https=dn-test-opener.desktop\n")
    env = {"XDG_CONFIG_HOME": cfg, "XDG_DATA_HOME": dat}
    guide = "https://docs.deepnile.org/guide/"
    out, ok = [], True

    def records():
        try:
            txt = open(marker, encoding="utf-8").read()
        except OSError:
            return []
        recs, cur = [], {}
        for ln in txt.splitlines():
            k, _, v = ln.partition("=")
            cur[k] = v
            if k == "label":
                recs.append(cur)
                cur = {}
        return recs
    try:
        for way in ("own", "gtk"):
            n0 = len(records())
            s = Shell(e.data, extra=["--test-links", way], env=env).start()
            try:
                up(s)
                before = aa_label(s.p.pid)
                s.page.evaluate("() => { chrome.webview.postMessage({shell: 'open', what: 'guide', ar: false}); "
                                "chrome.webview.postMessage({shell: 'open', what: 'evil', ar: false}); return true; }")
                got = wait_for(lambda: len(records()) > n0, 15, 0.1)
                time.sleep(0.5)
                rec = records()[n0] if got else {}
                lg = s.log()
                after = aa_label(s.p.pid)
                # under an AppArmor profile only when the label has AppArmor's form, "name (mode)" (WSL's kernel says
                # "kernel" there, no LSM's profile; P118's run 1 took that for one)
                confined = bool(re.fullmatch(r".+ \((enforce|complain|unconfined|kill)\)", before or ""))
                if way == "own":
                    line = "OPENED guide by dn-test-opener.desktop" + (" (its program starts without our profile)" if confined else "")
                else:
                    line = "OPENED guide"
                said = [x.split(" OPENED ", 1)[1] for x in lg.splitlines() if " OPENED " in x]
                line_ok = any("OPENED " + x == line for x in said)
                c_ = (bool(got) and rec.get("args") == guide and bool(rec.get("startup")) and line_ok and "REFUSED a link the frame does not know: evil" in lg
                      and before == after and len(records()) == n0 + 1)
                ok &= c_
                out.append(f"--test-links {way}: the script ran {bool(got)}, its words {rec.get('args')!r}, a startup id {bool(rec.get('startup'))}, "
                           f"its label {rec.get('label')!r}; the frame's label {before!r} (after {after!r}); OPENED lines {said}; "
                           f"evil refused {'REFUSED a link the frame does not know: evil' in lg}; records {len(records()) - n0}")
            finally:
                s.close()
        bad = []
        for args in (["--data", tempdir("shl19-a-"), "--test-links", "own"], ["--data", tempdir("shl19-b-"), "--test", "--test-links", "bad"]):
            r = subprocess.run([SHELL] + args, env=frame_env(), capture_output=True, timeout=20)
            bad.append(r.returncode)
        c_ = bad == [1, 1]
        ok &= c_
        out.append(f"the switch without --test, then with another word: exits {bad}")
    finally:
        e.close()
    report("SHL19", ok, "; ".join(out))

PAUSE_AR = "\u0623\u0648\u0642\u0641 \u0627\u0644\u0645\u0634\u0627\u0631\u0643\u0629 \u0644\u0645\u062f\u0629 \u0633\u0627\u0639\u0629"   # 122.2
AGAIN_AR = "\u0634\u0627\u0631\u0643 \u0645\u0646 \u062c\u062f\u064a\u062f"


def shl20():
    """122: the pause in the icon's menu. Before the terms are agreed the menu is 106's four items and the refusal is
    logged once; the page's agreement brings the pause line (LayoutUpdated, a higher revision); its click pauses for an
    hour; a stale click sends nothing; a pause and a resume made elsewhere move the line; Share again resumes; Arabic;
    ids 5 and 6 known, 7 not; the engine's end takes the line away; no line of the frame's own reaches the page"""
    import datetime
    import dbus
    e = Engine().start()
    c = e.chan()
    w = Watcher(host=True, mode="--menu")
    s = None
    out, ok = [], True
    no = dbus.Array([], signature="s")
    try:
        s = Shell(e.data, page="firstrun/index.html", extra=["--background"], bus=TRAY_BUS).start()
        wait_for(lambda: "READY" in s.log(), 15)
        name = item_name(w)
        m = menu_obj(name)
        lay = lambda: menu_items(m.GetLayout(0, -1, no))   # noqa: E731
        ev = lambda i: m.Event(i, "clicked", dbus.Int32(0, variant_level=1), dbus.UInt32(0))   # noqa: E731
        ups = lambda: len(w.events("layout-updated"))   # noqa: E731
        four = [(1, "Open DeepNile", ""), (2, "Sharing\u2026", ""), (3, "", "separator"), (4, "Quit DeepNile", "")]
        pause = four[:2] + [(5, "Pause sharing for an hour", "")] + four[2:]
        again = four[:2] + [(6, "Share again", "")] + four[2:]
        refused = "SHARE the frame's watch of the share state was refused (not_ready)"
        wait_for(lambda: refused in s.log(), 10)
        wait_js(s.page, "window.DNE !== undefined && DNE.state === 'up'", 10000)
        s.page.evaluate("""() => { window.__own = []; chrome.webview.addEventListener('message', e => { const d = e.data;
            if (d && typeof d === 'object' && ((d.re >= 999999990) || (d.sub >= 999999990))) window.__own.push(d); }); return true; }""")
        rev0, items0 = lay()
        a = items0 == four and s.log().count(refused) == 1 and ups() == 0
        ok &= a
        out.append(f"before the terms: the layout (revision {rev0}) {items0 == four}, the refusal logged {s.log().count(refused)} time(s), LayoutUpdated {ups()}")
        n0 = ups()
        s.page.evaluate("""() => DNE.call('legal.get').then(m => DNE.call('legal.agree', {versions: Object.fromEntries(m.r.docs.map(d => [d.id, d.version]))}))
            .then(m => m.ok)""")
        got = wait_for(lambda: ups() > n0 and lay()[1] == pause, 5)
        rev1, items1 = lay()
        b = bool(got) and rev1 > rev0 and "SHARE the menu says: pause for an hour" in s.log()
        ok &= b
        out.append(f"the page agreed: LayoutUpdated {ups() - n0}, the layout (revision {rev1}) has the pause line {items1 == pause}")
        n1 = ups()
        ev(5)
        why = wait_for(lambda: (lambda r: r if r.get("reason") == "OWNER" else None)(c.call("offer.why")["r"]), 120)
        left = None
        if why and why.get("until"):
            u = datetime.datetime.fromisoformat(why["until"].replace("Z", "+00:00"))
            left = (u - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
        moved = wait_for(lambda: ups() > n1 and lay()[1] == again, 5)
        c_ = bool(why) and left is not None and 3480 <= left <= 3610 and bool(moved) and "TRAY the menu's Pause sharing for an hour" in s.log()
        ok &= c_
        out.append(f"Pause clicked: the engine says OWNER {bool(why)}, until in {round(left) if left is not None else None} s; the line says Share again {bool(moved)}")
        ev(5)
        stale = wait_for(lambda: "TRAY the menu's Pause sharing for an hour came after the state changed: nothing done" in s.log(), 5)
        time.sleep(1.5)
        pauses = e.log().count("PAUSE until ")
        d_ = bool(stale) and pauses == 1 and s.log().count("TRAY the menu's Pause sharing for an hour\n") == 1
        ok &= d_
        out.append(f"Pause clicked again (stale): nothing done logged {bool(stale)}; the engine's pauses {pauses}")
        c.call("share.resume")
        r1 = wait_for(lambda: lay()[1] == pause, 3)
        c.call("share.pause", {})
        r2 = wait_for(lambda: lay()[1] == again, 3)
        e_ = bool(r1) and bool(r2)
        ok &= e_
        out.append(f"a resume, then a pause by another client: the line followed {bool(r1)}, {bool(r2)}")
        ev(6)
        res = wait_for(lambda: (lambda r: r if r.get("reason") != "OWNER" else None)(c.call("offer.why")["r"]), 120)
        back = wait_for(lambda: lay()[1] == pause, 5)
        f_ = res is not None and bool(back) and "TRAY the menu's Share again" in s.log() and "PAUSE resumed" in e.log()
        ok &= f_
        out.append(f"Share again clicked: the engine's reason {res.get('reason') if res else '?'}; the line says pause {bool(back)}")
        c.call("prefs.set", {"language": "ar"})
        items_ar = lay()[1]
        p6 = str(m.GetProperty(6, "label"))
        c.call("prefs.set", {"language": "en"})
        g_ = len(items_ar) == 5 and items_ar[2] == (5, PAUSE_AR, "") and p6 == AGAIN_AR
        ok &= g_
        out.append(f"Arabic: the pause line's words as written {items_ar[2:3] == [(5, PAUSE_AR, '')]}, 6's {p6 == AGAIN_AR}")
        p6e = str(m.GetProperty(6, "label"))
        bad7 = dbus_refused(lambda: m.GetProperty(7, "label"))
        h_ = p6e == "Share again" and bad7 == "org.freedesktop.DBus.Error.InvalidArgs"
        ok &= h_
        out.append(f"GetProperty(6) while not shown {p6e!r}; 7: {bad7}")
        own = s.page.evaluate("() => window.__own.length")
        i_ = own == 0
        ok &= i_
        out.append(f"the frame's own lines that reached the page: {own}")
        n2 = ups()
        c.call("engine.quit")
        ended = e.p.wait(15)
        gone = wait_for(lambda: ups() > n2 and "SHARE the menu says nothing of sharing (the state is not known)" in s.log(), 5)
        j_ = ended == 0 and bool(gone)
        ok &= j_
        out.append(f"the engine ended ({ended}): LayoutUpdated and the line gone {bool(gone)}")
        report("SHL20", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        w.stop()
        c.close()
        e.close()



def sb6():
    """108.3, 108.2, XI-4: a refused start shows its message, its window titled DeepNile before it is shown; a second
    refused start with another data folder and the same runtime folder ends with exit 5 at once and maps no window"""
    d1, d2 = tempdir("sb6-a-"), tempdir("sb6-b-")
    m0 = wm_mark()
    first = sb_frame(d1, ["--test-sandbox", "apparmor"])          # waits for the person
    try:
        shown = wait_for(lambda: any(ln.startswith("SANDBOX the message A shown") for ln in sb_lines(d1)), 15)
        time.sleep(0.5)
        ev = wm_events(m0)
        maps = [x for x in ev if x.get("ev") == "map"]
        wins = sorted({x["w"] for x in maps})           # GTK asks to map a window three times (P103h's step 2)
        at_map = maps[0].get("title") if maps else None
        last = at_map
        for x in ev:
            if maps and x.get("ev") == "title" and x.get("w") == maps[0]["w"]:
                last = x.get("title")
        mark = wm_mark()
        t0 = time.time()
        code = sb_wait(sb_frame(d2, ["--test-sandbox", "apparmor", "--test-sandbox-answer", "close"]), 10)
        took = time.time() - t0
        time.sleep(0.5)
        maps2 = [x for x in wm_events(mark) if x.get("ev") == "map"]
        n2 = sum(1 for ln in sb_lines(d2) if ln.startswith("SANDBOX"))
        still = first.poll() is None
        ok = bool(shown) and len(wins) == 1 and at_map == "DeepNile" and last == "DeepNile" and code == 5 and took < 3 \
            and not maps2 and still
        report("SB6", ok, f"the first's message shown {bool(shown)}, its windows mapped {len(wins)} ({len(maps)} map requests), titled {at_map!r} at its map, "
                          f"{last!r} after; the second (another data folder): exit {code} after {took:.1f} s, windows mapped "
                          f"{len({x['w'] for x in maps2})}, its SANDBOX lines {n2}; the first still showing its message {still}")
    finally:
        if first.poll() is None:
            first.send_signal(signal.SIGTERM)
            sb_wait(first, 10)


UP_PLACE = ("Version 0.2.0 is ready, but DeepNile can't install it from where it is. Move DeepNile to the Applications "
            "folder and open it from there.")
UP_OWNER = "Version 0.2.0 is ready, but only an administrator of this Mac can install it."
UP_OWNER_AR = "الإصدار 0.2.0 جاهز، لكن لا يستطيع تثبيته على جهاز Mac هذا إلا مدير الجهاز."   # P138's words (words.js up.owner)


def shl21():
    """124.3: the Updates card's words for a Mac's copy that can't update itself, on WebKit. The frame's remove_info
    answer given through window.__dnFrame as the Mac frame gives it; the engine's state shown as STAGED by the case's
    stand-in for update.get (a lab shortcut, named: the engine's own STAGED is UP20's). place and owner: their line and
    no button; self and no word: the ready line and Restart to update; ask mode with owner: no Install and restart;
    the Arabic as written; an unknown word changes nothing; CURRENT with place still says Up to date"""
    e, c = agreed_engine()
    c.close()
    out, ok = [], True
    s = None
    try:
        s = Shell(e.data, page="main/index.html").start()
        p = s.page
        wait_js(p, "document.readyState === 'complete' && DNE.state === 'up' && window.DNMain !== undefined && DNMain.up()", 20000)
        p.evaluate("""() => {
            const real = DNE.call.bind(DNE);
            window.__up = {state: "STAGED", current: "0.1.0", available: {version: "0.2.0"}, mode: "auto", checked: null, why: null};
            DNE.call = function (op, a) { return op === "update.get" ? Promise.resolve({ok: true, r: window.__up}) : real(op, a); };
            return true; }""")
        p.evaluate("() => { DNMain.go('settings'); return true; }")
        wait_js(p, "!!document.getElementById('set-about') && document.getElementById('set-about').innerText.indexOf('Version 0.2.0 is ready') >= 0", 10000)
        time.sleep(1.5)   # the Linux frame's own remove_info answer (no word) has come by now

        def card():
            return p.evaluate("""() => { const c = document.getElementById('set-about');
                return [c.innerText, !!document.getElementById('up-go'), document.getElementById('up-go') ? document.getElementById('up-go').innerText : '']; }""")

        def frame_says(word):
            m = {"shell": "remove_info", "installed": False}
            if word is not None:
                m["update"] = word
            p.evaluate("(t) => { window.__dnFrame(t); return true; }", json.dumps(m))
            time.sleep(0.4)
            return card()

        def staged(mode):
            p.evaluate("(m) => { window.__up = Object.assign({}, window.__up, {state: 'STAGED', mode: m}); DNSettings.update(window.__up); return true; }", mode)
            time.sleep(0.3)

        none0 = card()
        a = "It installs itself when you're away from the computer." in none0[0] and none0[1] and none0[2].strip() == "Restart to update"
        place = frame_says("place")
        b = UP_PLACE in place[0] and not place[1]
        owner = frame_says("owner")
        d = UP_OWNER in owner[0] and not owner[1]
        staged("ask")
        owner_ask = card()
        f = UP_OWNER in owner_ask[0] and not owner_ask[1] and "Install and restart" not in owner_ask[0]
        p.evaluate("() => { DNMain.look('ar', 'light'); return true; }")
        time.sleep(0.6)
        ar = card()
        g = UP_OWNER_AR in ar[0] and not ar[1]
        p.evaluate("() => { DNMain.look('en', 'light'); return true; }")
        time.sleep(0.6)
        self_ask = frame_says("self")
        h = "Version 0.2.0 is ready." in self_ask[0] and self_ask[1] and self_ask[2].strip() == "Install and restart"
        staged("auto")
        unknown = frame_says("later")
        i = "It installs itself when you're away from the computer." in unknown[0] and unknown[1] and unknown[2].strip() == "Restart to update"
        frame_says("place")
        p.evaluate("""() => { window.__up = Object.assign({}, window.__up, {state: 'CURRENT', available: null, checked: new Date().toISOString(), why: null});
            DNSettings.update(window.__up); return true; }""")
        time.sleep(0.3)
        cur = card()
        j = "Up to date. Checked today at" in cur[0] and UP_PLACE not in cur[0]
        ok = a and b and d and f and g and h and i and j
        out.append(f"no word (the Linux frame's own answer): the ready line and Restart to update {a}; place: its line, no button {b}; "
                   f"owner: its line, no button {d}; owner in ask mode: no Install and restart {f}; the Arabic as written {g}; "
                   f"self in ask mode: Install and restart {h}; an unknown word: as no word {i}; CURRENT with place: Up to date {j}")
        if not ok:
            out.append("the cards: " + " | ".join(x[0].replace("\n", " / ")[:160] for x in (none0, place, owner, owner_ask, ar, self_ask, unknown, cur)))
    finally:
        if s:
            s.close()
        e.close()
    report("SHL21", ok, "; ".join(out))


SYS_PLAIN = "Your system installs DeepNile's updates with its own."
SYS_HALTED = "This version was withdrawn. The next one comes with your system's updates."
SYS_LINES = {   # 128.6's card lines for 0.1.2, by (by, verdict, where)
    ("deb", "refused", "index"): "DeepNile 0.1.2 was offered to your system, but couldn't be confirmed as ours, so it won't be "
                                 "installed. Your other updates go on as usual.",
    ("deb", "cannot_ask", "index"): "DeepNile 0.1.2 was offered to your system. It is checked at your system's next update check. "
                                    "Your other updates go on as usual.",
    ("deb", "refused", "install"): "DeepNile 0.1.2 couldn't be confirmed as ours, so its install was stopped. "
                                   "Install your updates again: the others will go through.",
    ("deb", "cannot_ask", "install"): "DeepNile 0.1.2 couldn't be checked yet, so its install was stopped for now. "
                                      "Install your updates again: the others will go through.",
}
# 131.5 (round P133): dnf keeps a refused version out from the next run too, so the .rpm's lines are the .deb's, at the
# index (now Fedora's too) and at the install; the command of 128.6's .rpm lines is gone
SYS_LINES.update({("rpm",) + k[1:]: v for k, v in list(SYS_LINES.items())})
SYS_AR = {
    "index": "عُرض على نظامك DeepNile 0.1.2، لكن تعذّر التأكد من أنه منّا، فلن يُثبَّت. وتستمر تحديثاتك الأخرى كالمعتاد.",
    "install": "تعذّر التأكد من أن DeepNile 0.1.2 منّا، فأُوقف تثبيته. ثبّت تحديثاتك مرة أخرى وستمرّ البقية.",
}


def shl22():
    """128.6 (round P129): the Updates card's lines for the system's package check, on WebKit. The engine's update.get
    given by the case's stand-in, a system install's (by deb or rpm) with each sys_check as the engine sends it (a lab
    shortcut, named: the engine's own sys_check is SY15's and PK3's). by deb: refused and cannot_ask at the index and at
    the install, each its line and Check now; by rpm the same lines (131.5: no command); sys_check null: the plain
    line; a verdict the page does not know: the plain line; a halt before a record: the halt's line; the Arabic as
    written"""
    e, c = agreed_engine()
    c.close()
    out, ok = [], True
    s = None
    try:
        s = Shell(e.data, page="main/index.html").start()
        p = s.page
        wait_js(p, "document.readyState === 'complete' && DNE.state === 'up' && window.DNMain !== undefined && DNMain.up()", 20000)
        p.evaluate("""() => {
            const real = DNE.call.bind(DNE);
            window.__up = {state: "CURRENT", current: "0.1.1", available: null, mode: "auto", checked: null, why: null,
                           by: "deb", folder: "same", halted: false, sys_check: null};
            DNE.call = function (op, a) { return op === "update.get" ? Promise.resolve({ok: true, r: window.__up}) : real(op, a); };
            return true; }""")
        p.evaluate("() => { DNMain.go('settings'); return true; }")
        wait_js(p, "!!document.getElementById('set-about') && document.getElementById('set-about').innerText.indexOf(\"with its own.\") >= 0", 10000)

        def show(by, verdict, where, halted=False):
            sc = {"version": "0.1.2", "verdict": verdict, "why": "no_target", "where": where, "at": 1765000000} if verdict else None
            p.evaluate("""(a) => { window.__up = Object.assign({}, window.__up, {by: a[0], sys_check: a[1], halted: a[2]});
                DNSettings.update(window.__up); return true; }""", [by, sc, halted])
            time.sleep(0.3)
            return p.evaluate("""() => { const c = document.getElementById('set-about'); const b = document.getElementById('up-check');
                return [c.innerText, !!b, b ? b.innerText.trim() : '']; }""")

        got, checks = {}, {}
        for (by, verdict, where), line in SYS_LINES.items():
            cd = show(by, verdict, where)
            got[(by, verdict, where)] = cd
            checks["%s %s at the %s" % (by, verdict, where)] = line in cd[0] and cd[1] and cd[2] == "Check now"
        cd = show("deb", None, None)
        got["null"] = cd
        checks["no record: the plain line"] = SYS_PLAIN in cd[0] and cd[1] and not any(x in cd[0] for x in SYS_LINES.values())
        cd = show("deb", "ok", "index")
        got["unknown"] = cd
        checks["an unknown verdict: the plain line"] = SYS_PLAIN in cd[0] and not any(x in cd[0] for x in SYS_LINES.values())
        cd = show("deb", "refused", "index", halted=True)
        got["halted"] = cd
        checks["a halt before a record: the halt's line"] = SYS_HALTED in cd[0] and SYS_LINES[("deb", "refused", "index")] not in cd[0]
        p.evaluate("() => { DNMain.look('ar', 'light'); return true; }")
        time.sleep(0.6)
        for where in ("index", "install"):
            cd = show("deb", "refused", where)
            got["ar " + where] = cd
            checks["the Arabic, refused at the " + where] = SYS_AR[where] in cd[0] and cd[1]
        p.evaluate("() => { DNMain.look('en', 'light'); return true; }")
        time.sleep(0.6)
        ok = all(checks.values())
        out.append("; ".join("%s %s" % kv for kv in checks.items()))
        if not ok:
            out.append("the cards: " + " | ".join("%s: %s" % (k, v[0].replace("\n", " / ")[:200]) for k, v in got.items()))
    finally:
        if s:
            s.close()
        e.close()
    report("SHL22", ok, "; ".join(out))


# ---- the page told its system, Help's parts list by it (program-spec 130; round P132): one text on the three frames
SH28_LIST = """() => { const l = document.getElementById('hp-list'); if (!l) return null;
    return Array.from(l.querySelectorAll('li > span')).map(s => s.textContent); }"""


def sh28():
    """130 (P132): the frame says its system (`DNE.os()`), and Help's "What we build on" follows it: Microsoft's
    WebView2 SDK on Windows alone, KaTeX's line on every system (no card's set here, so no CUDA line); in English and
    in Arabic"""
    want = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    e, c = agreed_engine()
    c.close()
    s = Shell(e.data, page="main/index.html").start()
    try:
        up(s)
        wait_js(s.page, "DNE.os() !== ''", 5000)
        said = s.page.evaluate("() => DNE.os()")
        out, ok = [f"the frame said {said!r}"], said == want
        for lang in ("en", "ar"):
            s.page.evaluate("() => { DNMain.look('%s', 'light'); DNMain.go('help'); return true; }" % lang)
            wait_js(s.page, "document.documentElement.lang === '%s' && !document.getElementById('place-help').hidden && "
                            "!!document.getElementById('hp-parts')" % lang, 10000)
            s.page.evaluate("() => { if (!document.getElementById('hp-list')) document.getElementById('hp-parts').click(); return true; }")
            wait_js(s.page, "!!document.getElementById('hp-list')", 5000)
            names = s.page.evaluate(SH28_LIST) or []
            wv = [n for n in names if "WebView2" in n]
            kx = [n for n in names if n.startswith("KaTeX")]
            good = len(kx) == 1 and len(wv) == (1 if want == "windows" else 0) and len(names) == (9 if want == "windows" else 8)
            ok &= good
            out.append(f"{lang}: {len(names)} lines, WebView2's {len(wv)}, KaTeX's {kx[0] if kx else None!r}")
        report("SH28", ok, "; ".join(out))
    finally:
        s.close()
        e.close()


# ---------------------------------------------------------------- a friend's invite link from outside (program-spec 137.4 to 137.6; round P142, on the frame of round P139)
LINK = "deepnile://friend/"
L_CODE, L_CODE2, L_CODE3 = "613470952", "135792468", "908172635"   # the suite's own digits: the code of no node
L_GROUPED = " ".join(L_CODE[i:i + 3] for i in range(0, 9, 3))
# round P149 (program-spec 159): a frame's link message also carries the link's number, "n". The spies keep it apart
# (window.__ns, one for each message of window.__raw, null when a frame gave none), so that every case before SH43
# goes on comparing the message's other names exactly, with a frame of this round and with an older one
LINK_SPY = """() => { window.__raw = []; window.__lk = []; window.__ns = [];
    chrome.webview.addEventListener('message', ev => { const m = ev.data; if (m && m.shell === 'link') { const c = Object.assign({}, m); delete c.n; window.__raw.push(c); window.__ns.push(m.n === undefined ? null : m.n); } });
    DNE.onLink(l => window.__lk.push(l)); return true; }"""
LINK_HAVE = """() => { const c = document.getElementById('fr-card'); if (!c) return null;
    const v = f => { const e = c.querySelector('[data-f=' + f + ']'); return e ? e.value : null; }, go = c.querySelector('[data-f=go]');
    return { code: v('icode'), name: v('iname'), go: go ? go.disabled : null, got: !!document.getElementById('fr-linkgot') }; }"""
LINK_TOOK = "a friend's link: its code goes to the page's field"
LINK_NOT_WHOLE = "a friend's link that is not whole: the page is told"
LINK_HANDED = "a second start handed a friend's link to the first window"
LINK_STARTED = "a friend's link started DeepNile: it waits for the page"
LINK_WORDS = "a start that names a link among other words: nothing of it taken"
LINK_DROPPED = "an address from outside that is not a friend's link (%s): dropped"
LINE_UNKNOWN = "a second start's request the frame does not know"
# round P145 (the frame 0.2.23): the log's line when the page took a link and when a held one was dropped, each by
# the link's kind alone; the kinds in the log's words
LINK_PAGE_TOOK = "the page took the link (%s): the frame forgot it"
LINK_HOLD_DROPPED = "a link no page took was dropped after a test's hold of %d ms (%s)"
LINK_HOLD_SAID = "a held link is dropped after %d ms (a test: DN_TEST_LINK_HOLD_MS)"
K_CODE, K_KEYED, K_CREDITS = "a code's link", "a keyed link", "a credits link"
K_BAD, K_CBAD = "a friend's link that was not whole", "a credits link that was not whole"


def frame_log(data):
    """the frames' log of a data folder, whichever start wrote it (a link start writes where its first frame does)"""
    d = os.path.join(data, "logs")
    out = ""
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if fn.startswith("shell-"):
            with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as f:
                out += f.read()
    return out


def logs_beside(data):
    """every other file of the data folder's logs (the engine's own among them), as text"""
    d = os.path.join(data, "logs")
    out = ""
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        p = os.path.join(d, fn)
        if not fn.startswith("shell-") and os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                out += f.read()
    return out


def link_pieces(text, code, words=True):
    """what a text holds of a link's code or of an address (LK-I5, LK-I2: nothing): six digits in a row of the code
    anywhere (a log's own times and counts are shorter runs of digits, so "no digit of the code" is read as no piece
    of it long enough to be the code's), the code grouped in threes; with WORDS the scheme with its colon and a
    slash, and the word `friend` with its slash too. (Round P145: the scheme was looked for as `deepnile:` alone,
    which the frame's own line "a friend's link started DeepNile: it waits for the page" holds, so SH30 would have
    found a leak that is none; an address's scheme is always followed by a slash)"""
    t = text.lower()
    grouped = " ".join(code[i:i + 3] for i in range(0, 9, 3))
    found = {code[i:i + 6] for i in range(len(code) - 5) if code[i:i + 6] in t} | ({grouped} if grouped in t else set())
    if words:
        found |= {w for w in ("deepnile:/", "deepnile-test:", "friend/") if w in t}
    return sorted(found)


def link_popen(data, words, exe=None, env=None):
    """a start as the desktop makes one for a pressed address (the link's entry: `dn-shell --link %u`), WORDS after the
    frame's own name. DN_TEST_LINK_DATA names the data folder whose frame gets the link and turns --test on for this
    start (137.4): no word of the command line can, and without it the start would use the person's own data folder.
    Its output goes to the run's frames.txt under a line that does not name the words"""
    out = open(os.path.join(OUT, "frames.txt"), "a", encoding="utf-8")
    out.write(f"\n== {time.strftime('%H:%M:%S')} a link start ({len(words)} words)\n")
    out.flush()
    p = subprocess.Popen([exe or SHELL] + list(words), stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
                         env=dict(frame_env(), DN_TEST_LINK_DATA=data, **(env or {})))
    out.close()
    return p


def link_start(data, words, env=None, timeout=20):
    """a link start that is to end: its exit code (None when it had not ended in TIMEOUT s and was ended here) and
    the seconds it took"""
    t0 = time.time()
    p = link_popen(data, words, env=env)
    try:
        return p.wait(timeout), time.time() - t0
    except subprocess.TimeoutExpired:
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(5)
        except Exception:
            p.kill()
            p.wait(5)
        return None, time.time() - t0


def link_frame(data):
    """a frame on the suite's own page, started hidden, its page listening for the frame's link messages (the raw
    message and what the bridge hands on)"""
    s = Shell(data, extra=["--background"]).start()
    try:
        wait_for(lambda: "READY" in s.log(), 15)
        up(s)
        s.page.evaluate(LINK_SPY)
        return s
    except Exception:
        s.close()
        raise


def link_away(sh):
    w = sh.win()
    return not w["visible"] and not w["mapped"]


def link_shown(sh):
    w = sh.win()
    return bool(w["visible"] and w["mapped"] and not w["hidden"])


def link_seen(sh, n, timeout=5):
    """the link messages the page has had from its frame, once there are N (or the time is up)"""
    wait_for(lambda: sh.page.evaluate("window.__raw.length") >= n, timeout)
    return sh.page.evaluate("window.__raw"), sh.page.evaluate("window.__lk")


def seen_js(page, expr, timeout_ms=10000):
    try:
        return bool(wait_js(page, expr, timeout_ms))
    except TimeoutError:
        return False


def one_line(data, line, timeout=4):
    """a request written to the first frame's own socket (<data>/run/shell.sock, single.inc) as a second start writes
    one: LINE (text, or bytes) and a newline. Returns the frame's answer ("ok\\n"), or "" when it closed the connection
    without one"""
    b = line if isinstance(line, bytes) else line.encode("utf-8")
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(os.path.join(data, "run", "shell.sock"))
        s.sendall(b + b"\n")
        got = b""
        while b"\n" not in got:
            more = s.recv(64)
            if not more:
                break
            got += more
        return got.decode("ascii", "replace")
    except OSError:
        return ""
    finally:
        s.close()


def sh29():
    """137.4, a link start that finds the first frame: `dn-shell --link deepnile://friend/<nine digits>` ends 0, having
    handed the first frame `link NNNNNNNNN` on its socket; the first frame, hidden, shows its window; its page gets
    exactly {"shell":"link","kind":"friend","code":"<the nine digits>"} (LK-I4: digits, never an address) and the bridge
    hands on the kind and the code; the page's link_taken makes the frame forget it (a later hello_state brings no
    second message, LK-I5); a second link, its scheme and its word in capitals and the start holding an activation
    token (`link NNNNNNNNN token`), replaces the first; the frames' log has its two lines for each and no piece of
    either code, no scheme and no address (LK-I5), and no other log of the data folder has a piece of a code"""
    e = Engine().start()
    s = None
    try:
        s = link_frame(e.data)
        hid = link_away(s)
        rc, took = link_start(e.data, ["--link", LINK + L_CODE])
        shown = bool(wait_for(lambda: link_shown(s), 5))
        raw, lk = link_seen(s, 1)
        first = raw == [{"shell": "link", "kind": "friend", "code": L_CODE}] and lk == [{"kind": "friend", "code": L_CODE}]
        time.sleep(0.5)                                # the page's link_taken reaches the frame
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
        time.sleep(1.0)
        forgot = s.page.evaluate("window.__raw.length") == 1
        rc2, _ = link_start(e.data, ["--link", "DeepNile://Friend/" + L_CODE2], env={"XDG_ACTIVATION_TOKEN": "dn-suite-token-1"})
        raw2, lk2 = link_seen(s, 2)
        second = raw2[1:] == [{"shell": "link", "kind": "friend", "code": L_CODE2}] and lk2[1:] == [{"kind": "friend", "code": L_CODE2}]
        log = s.log()
        lines = (log.count(LINK_TOOK), log.count(LINK_HANDED))
        leak = link_pieces(log, L_CODE) + link_pieces(log, L_CODE2) + link_pieces(logs_beside(e.data), L_CODE, False) + link_pieces(logs_beside(e.data), L_CODE2, False)
        still = s.p.poll() is None
        ok = hid and rc == 0 and took < 8 and shown and first and forgot and rc2 == 0 and second and lines == (2, 2) and not leak and still
        report("SH29", ok, f"the frame hidden {hid}; a link start ended {rc} in {took:.1f} s: the window shown {shown}, the page got the kind and the nine digits and nothing else {first} "
               f"({len(raw)} message); after its link_taken a hello_state brought no second {forgot}; a second link, in capitals and with a token, ended {rc2} and its digits came {second}; "
               f"the log's lines (taken, handed) {lines}; of the codes or an address in the logs: {leak or 'nothing'}; the first frame goes on {still}")
    finally:
        if s:
            s.close()
        e.close()


def link_home():
    """an engine that is the home of its owner, with the fake node and no friend, as test_friends_ui's home_win makes
    one: the terms agreed, the owner made, the recovery words checked, the first run finished; no frame. Returns the
    engine, a channel of the suite's and whether the node is up"""
    import test_devices as TD
    from test_devices import SELF, dev
    from test_friends import frscript
    from test_pair import home_keys, up as pair_up

    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Ubuntu 24.04", home=1, self_=1, up_=1, seen=0)])
        frscript(e, lines=[])
    e, c, node_ok = pair_up(True, pre)
    words = c.call("id.recovery.show")["r"]["words"]
    c.call("id.recovery.check", {"at": [1, 2], "words": words[:2]})
    c.call("first.measure")
    c.call("first.finish")
    return e, c, node_ok


def sh30():
    """137.4 and 137.5, a link start that finds no frame: it goes on as a plain start with the link held for its page.
    The frame is a copy in a folder of the suite's with the pages beside it, as an install lays them (a link start
    takes no --ui and no --page: LK-I7), on a home's engine that is already up. The start stays as the frame: its log
    says a link started it, its window is shown, its page is the main one, and the page, which was not there when the
    link came, gets it at its hello_state: Friends opens with the nine digits grouped in the code's field, the name
    empty, Accept off (137.3); the node is asked nothing (LK-I1); the frame forgot the link at the page's link_taken
    (a later hello_state brings no message); no log has a piece of the code or an address. The page is read through
    the frame's test hook, which DN_TEST_LINK_DATA's --test opens"""
    from test_friends import taken
    e = c = s = None
    try:
        e, c, node_ok = link_home()
        stage = tempdir("dn-link-")
        exe = os.path.join(stage, "dn-shell")
        shutil.copy2(SHELL, exe)
        shutil.copytree(UI, os.path.join(stage, "ui"))
        s = Shell(e.data)
        s.p = link_popen(e.data, ["--link", LINK + L_CODE], exe=exe)
        started = bool(wait_for(lambda: LINK_STARTED in s.log(), 20))
        reached = False
        try:
            s.hook = Hook(e.data)
            s.page = Page(s.hook, xs())
            reached = seen_js(s.page, "window.DNE !== undefined", 15000)
        except Exception:
            reached = False
        stayed = s.p.poll() is None
        shown = field = main = forgot = False
        have = None
        if reached:
            shown = bool(wait_for(lambda: link_shown(s), 20))
            field = seen_js(s.page, "!!document.getElementById('place-friends') && !document.getElementById('place-friends').hidden && "
                                    f"(document.querySelector('#fr-card [data-f=icode]') || {{}}).value === {L_GROUPED!r}", 20000)
            have = s.page.evaluate(LINK_HAVE)
            main = s.page.url.startswith("deepnile://app/main/index.html")
            s.page.evaluate(LINK_SPY)
            s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
            time.sleep(1.0)
            forgot = s.page.evaluate("window.__raw.length") == 0
        time.sleep(1.0)
        asked = [x for x in taken(e, "frpake") if x.startswith("pake enter ")]
        log = s.log()
        plain = log.count("START dn-shell") == 1 and "test switches on" in log and LINK_HANDED not in log
        leak = link_pieces(log, L_CODE) + link_pieces(logs_beside(e.data), L_CODE, False)
        filled = bool(field) and bool(have) and have["code"] == L_GROUPED and have["name"] == "" and have["go"] is True and have["got"]
        ok = node_ok and started and plain and stayed and reached and shown and main and filled and forgot and not asked and not leak
        report("SH30", ok, f"the home's engine and node up {node_ok}; no frame was running: the link start stayed as the frame {stayed}, one START and the link's line {started and plain}; "
               f"its page reached through the test hook {reached}, its window shown {shown}, the main page {main}; Friends open with the digits grouped in the field {bool(field)}: {have}; "
               f"a later hello_state brought no message {forgot}; the node asked {asked or 'nothing'}; of the code or an address in the logs: {leak or 'nothing'}")
    finally:
        if s and s.p:
            s.close()
        if c:
            c.close()
        if e:
            e.close()


def sh31():
    """137.5 and LK-I7, a link start whose command line holds other words: it ends 1, the log has the one line for it,
    and nothing of it is taken: the page of the running frame gets no message and no other word is obeyed (the data
    folder a word names is never made; `--version` and `--sandbox-check` do not answer and end 0; `--setup` and `--page`
    start nothing). Windows' rule, word for word. Every one of these starts runs with DN_TEST_LINK_DATA, which an
    address cannot set"""
    e = Engine().start()
    s = None
    try:
        s = Shell(e.data).start()
        up(s)
        s.page.evaluate(LINK_SPY)
        other = os.path.join(tempdir("dn-link-"), "other data")
        good = LINK + L_CODE
        tries = [("a data folder after the address", ["--link", good, "--data", other]),
                 ("a test switch before it", ["--test", "--link", good]),
                 ("the address with no --link", [good]),
                 ("--link with no address", ["--link"]),
                 ("the address twice", ["--link", good, good]),
                 ("a data folder, the version's word and the address", ["--data", other, "--version", good]),
                 ("the sandbox check's word and the address", ["--sandbox-check", good]),
                 ("the installer's words after it", ["--link", good, "--setup", os.path.join(other, "x.run"), "--setup-version", "0.1.0"]),
                 ("a page's word and the address in capitals", ["--page", "install/index.html", "DEEPNILE://FRIEND/" + L_CODE])]
        ends = []
        for _, words in tries:
            rc, took = link_start(e.data, words, timeout=15)
            ends.append((rc, round(took, 1)))
        time.sleep(1.0)
        raw = s.page.evaluate("window.__raw")
        log = s.log()
        n = log.count(LINK_WORDS)
        quiet = LINK_TOOK not in log and LINK_HANDED not in log and LINK_STARTED not in log and log.count("START dn-shell") == 1
        made = os.path.exists(other)
        leak = link_pieces(log, L_CODE)
        still = s.p.poll() is None
        bad = [f"{name}: ended {rc} in {t} s" for (name, _), (rc, t) in zip(tries, ends) if rc != 1 or t > 8]
        ok = not bad and n == len(tries) and raw == [] and quiet and not made and not leak and still
        report("SH31", ok, f"{len(tries)} link starts with other words: " + ("each ended 1" if not bad else " | ".join(bad)) + f"; the log's line for it {n} times; "
               f"the running frame's page got {raw or 'no message'}, no link taken, handed or started and no second frame {quiet}; the data folder a word named was made {made}; "
               f"of the code or an address in the log: {leak or 'nothing'}; the first frame goes on {still}")
    finally:
        if s:
            s.close()
        e.close()


def sh32():
    """137.4, 137.5 and LK-I2, LK-I3: an address from outside that is not a friend's link is dropped. The pages' own
    `deepnile://app/...` (the very address the web view serves the pages at) and `deepnile://settings` (the reader's
    word `kind`), two other schemes (`scheme`), one past 139 bytes (`long`; the bound was 64 before round P143: 140.5), one with a space in it (`form`): each start
    ends 0, the log has one line with the reader's word and no part of the address, no frame is started for it when
    none runs, and with a hidden frame running the window stays hidden, its page gets no message and stays where it
    was. A friend's link that is not whole (eight digits; a query after the nine) is the other thing: the window is
    shown and the page gets {"shell":"link","kind":"friend","bad":true}, no digit with it (the socket's `linkbad`)"""
    e = Engine().start()
    s = None
    try:
        drops = [("the pages' own address", "deepnile://app/main/index.html", "kind"), ("another word of ours", "deepnile://settings", "kind"),
                 ("a scheme that only begins as ours", "deepnile-test://friend/" + L_CODE, "scheme"), ("another scheme", "https://friend/" + L_CODE, "scheme"),
                 ("past 139 bytes", LINK + L_CODE + "0" * 113, "long"), ("a space in it", LINK + L_GROUPED, "form")]
        # no frame runs: nothing is started for a dropped address
        rc0, took0 = link_start(e.data, ["--link", drops[0][1]])
        log0 = frame_log(e.data)
        none = rc0 == 0 and took0 < 8 and "START dn-shell" not in log0 and not os.path.exists(os.path.join(e.data, "frame.running")) \
            and not os.path.exists(os.path.join(e.data, "run", "shell.sock")) and log0.count(LINK_DROPPED % "kind") == 1
        s = link_frame(e.data)
        hid = link_away(s)
        at = s.page.url
        ends = []
        for _, address, word in drops:
            before = s.log().count(LINK_DROPPED % word)
            rc, took = link_start(e.data, ["--link", address])
            ends.append((rc, round(took, 1), s.log().count(LINK_DROPPED % word) - before))
        time.sleep(1.0)
        hidden = link_away(s)
        raw = s.page.evaluate("window.__raw")
        same_page = s.page.url == at
        log = s.log()
        quiet = LINK_TOOK not in log and LINK_NOT_WHOLE not in log and LINK_HANDED not in log
        parts = [w for w in ("://", "app/main", "index.html", "deepnile-test") if w in log.lower()] + link_pieces(log, L_CODE)
        bad = [f"{name}: ended {rc} in {t} s, its line {n}" for (name, _, _), (rc, t, n) in zip(drops, ends) if rc != 0 or t > 8 or n != 1]
        # a friend's link that is not whole
        rc8, _ = link_start(e.data, ["--link", LINK + L_CODE[:8]])
        shown = bool(wait_for(lambda: link_shown(s), 5))
        raw8, lk8 = link_seen(s, 1)
        rcq, _ = link_start(e.data, ["--link", LINK + L_CODE + "?a=1"])
        rawq, lkq = link_seen(s, 2)
        not_whole = rawq == [{"shell": "link", "kind": "friend", "bad": True}] * 2 and lkq == [{"kind": "friend", "code": None}] * 2 and len(raw8) == 1
        log = s.log()
        leak = link_pieces(log, L_CODE) + link_pieces(logs_beside(e.data), L_CODE, False)
        ok = none and hid and not bad and hidden and raw == [] and same_page and quiet and not parts and rc8 == 0 and rcq == 0 and shown and not_whole \
            and log.count(LINK_NOT_WHOLE) == 2 and not leak
        report("SH32", ok, f"with no frame running a dropped address ended {rc0} in {took0:.1f} s and started nothing {none}; with a hidden frame, {len(drops)} addresses that are not a friend's link: "
               + ("each ended 0 with its one line and the reader's word" if not bad else " | ".join(bad)) + f"; the window still hidden {hidden}, the page got {raw or 'no message'} and is where it was {same_page}, "
               f"nothing taken {quiet}; parts of an address in the log: {parts or 'none'}; a friend's link of eight digits ended {rc8} and one with a query {rcq}: the window shown {shown}, "
               f"the page told twice that a link was not whole, with no digit {not_whole}; of the code in the logs: {leak or 'nothing'}")
    finally:
        if s:
            s.close()
        e.close()


def shl23():
    """137.4, the first frame's socket (section 75's `show` line; single.inc): beside `show [token]` it takes
    `link NNNNNNNNN [token]` and `linkbad [token]` and nothing else of a link. The suite writes the lines itself, as a
    second start does. The four whole forms are answered `ok` and reach the page (the digits, or the fact of a link
    that is not whole): they show that the suite's writing is the frame's reading. Every malformed line is refused:
    no answer, one log line for it, no message to the page, and no digit of it in the log: eight digits, ten, a letter
    among them, digits of another script, two spaces, a space after the digits and nothing, a token with a space, a
    control byte or past 256 bytes, the word in capitals, a whole address where the digits go (LK-I4: the first frame
    takes digits, never an address), `linkbad` with a space in what follows, a control byte, past 256 bytes or with
    no space before it, and a `link` line of 600 bytes with no end"""
    e = Engine().start()
    s = None
    try:
        s = Shell(e.data).start()
        up(s)
        s.page.evaluate(LINK_SPY)
        whole = [("the digits alone", "link " + L_CODE, {"shell": "link", "kind": "friend", "code": L_CODE}),
                 ("the digits and a token", "link " + L_CODE2 + " dn-suite-token-2", {"shell": "link", "kind": "friend", "code": L_CODE2}),
                 ("linkbad alone", "linkbad", {"shell": "link", "kind": "friend", "bad": True}),
                 ("linkbad and a token", "linkbad dn-suite-token-3", {"shell": "link", "kind": "friend", "bad": True})]
        took = []
        for i, (_, line, want) in enumerate(whole):
            ans = one_line(e.data, line)
            raw, _ = link_seen(s, i + 1, 3)
            took.append(ans == "ok\n" and len(raw) == i + 1 and raw[-1] == want)
        n_raw = len(s.page.evaluate("window.__raw"))
        d = L_CODE3
        arabic = "".join(chr(0x660 + int(x)) for x in d)
        wrong = [("eight digits", "link " + d[:8]), ("ten digits", "link " + d + "0"), ("a letter among them", "link " + d[:8] + "x"),
                 ("digits of another script", "link " + arabic), ("two spaces", "link  " + d), ("a space after the digits and nothing", "link " + d + " "),
                 ("a token with a space", "link " + d + " a b"), ("a token with a control byte", b"link " + d.encode() + b" a\x01b"),
                 ("a token past 256 bytes", "link " + d + " " + "t" * 257), ("the word in capitals", "LINK " + d),
                 ("a whole address where the digits go", "link " + LINK + d), ("the address alone", LINK + d),
                 ("the digits with no word", d), ("linkbad and words with a space", "linkbad a b"), ("linkbad and a control byte", b"linkbad a\x01b"),
                 ("linkbad and 257 bytes", "linkbad " + "t" * 257), ("linkbad with no space before what follows", "linkbad" + d),
                 ("linkbad and a space and nothing", "linkbad ")]
        refused = []
        for name, line in wrong:
            before = s.log().count(LINE_UNKNOWN)
            ans = one_line(e.data, line)
            wait_for(lambda: s.log().count(LINE_UNKNOWN) > before, 3)
            refused.append((name, ans, s.log().count(LINE_UNKNOWN) - before))
        # a line that never ends: 600 bytes with no newline (past the frame's own bound of 512), then the frame's close
        # (the end of the stream, or a reset when it closed with bytes of ours unread; a wait that runs out is not a close)
        long_before = s.log().count("a second start's request too long")
        big = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        big.settimeout(4)
        long_closed = False
        try:
            big.connect(os.path.join(e.data, "run", "shell.sock"))
            big.sendall(b"link " + d.encode() + b" " + b"t" * 585)
            long_closed = big.recv(64) == b""
        except socket.timeout:
            long_closed = False
        except OSError:
            long_closed = True
        finally:
            big.close()
        long_ok = long_closed and bool(wait_for(lambda: s.log().count("a second start's request too long") == long_before + 1, 3))
        time.sleep(1.0)
        raw_after = s.page.evaluate("window.__raw")
        log = s.log()
        bad = [f"{name}: answered {ans!r}, its line {n}" for name, ans, n in refused if ans != "" or n != 1]
        leak = link_pieces(log, L_CODE) + link_pieces(log, L_CODE2) + link_pieces(log, L_CODE3)
        still = s.p.poll() is None
        ok = all(took) and n_raw == len(whole) and not bad and long_ok and len(raw_after) == n_raw and log.count(LINK_TOOK) == 2 and log.count(LINK_NOT_WHOLE) == 2 \
            and not leak and still
        report("SHL23", ok, f"the four whole lines answered ok and given to the page {took}; {len(wrong)} malformed lines: " + ("each refused with no answer and one log line" if not bad else " | ".join(bad)) +
               f"; a line of 600 bytes with no end closed and logged {long_ok}; the page's messages after them still {len(raw_after)} of {n_raw}; the log's lines (taken, not whole) "
               f"{(log.count(LINK_TOOK), log.count(LINK_NOT_WHOLE))}; of any code or an address in the log: {leak or 'nothing'}; the frame goes on {still}")
    finally:
        if s:
            s.close()
        e.close()


# ---------------------------------------------------------------- the keyed invite link from outside (program-spec 140.5 to 140.7; round P143)
# A made-up invite's text: its form is right (the letter k and 120 base32 characters; the form byte 1) and no home
# ever made it. It is the reader's own selftest value (tools/engine/link.h).
L_INVITE = "k" + "afnfuws2" + "ljnfuws2" * 12 + "pbldievf" + "uws2ljnf"
LINK_KEYED = "a friend's link (keyed): its invite goes to the page"
KEYED_MSG = {"shell": "link", "kind": "friend", "invite": L_INVITE}
BAD_MSG = {"shell": "link", "kind": "friend", "bad": True}
# the suite's own page for a frame that a link starts (SH34): it keeps every link message from the page's first
# moment, before bridge.js runs (a link start takes no --page, and the pages allow no script but their own files)
SPY_PAGE = """<!doctype html>
<html lang="en" dir="ltr">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; connect-src 'none'; object-src 'none'; base-uri 'none'">
<title>DeepNile</title>
</head>
<body>
<script src="spy.js"></script>
<script src="../shell/bridge.js"></script>
<script src="spy2.js"></script>
</body>
</html>
"""
SPY_JS = """window.__raw = []; window.__lk = [];
(function () {
  function keep(m) { if (m && m.shell === "link") { var c = Object.assign({}, m); delete c.n; window.__raw.push(c); (window.__ns = window.__ns || []).push(m.n === undefined ? null : m.n); } }   /* 159: the link's number kept apart */
  if (window.chrome && window.chrome.webview) { window.chrome.webview.addEventListener("message", function (ev) { keep(ev.data); }); return; }
  var d = EventTarget.prototype.dispatchEvent;   /* Linux and the Mac: bridge.js makes chrome.webview and dispatches on it */
  EventTarget.prototype.dispatchEvent = function (ev) { try { if (ev && ev.type === "message") keep(ev.data); } catch (x) { } return d.call(this, ev); };
})();
"""
SPY2_JS = "DNE.onLink(function (l) { window.__lk.push(l); });\n"


def invite_pieces(text, invite=L_INVITE, run=20):
    """how many runs of RUN characters of an invite's text a text holds, in either case (LK-I12: none). A count, so
    that no report ever shows a piece of the text"""
    t = text.lower()
    return sum(1 for i in range(len(invite) - run + 1) if invite[i:i + run] in t)


def files_with_invite(data, invite=L_INVITE):
    """every file under a data folder read as bytes: the names (from the folder) of those that hold a run of 20
    characters of the invite's text, and how many could not be read (sockets and the like are passed by)"""
    found, unread = [], 0
    for d, _, fns in os.walk(data):
        for fn in fns:
            p = os.path.join(d, fn)
            if not os.path.isfile(p):
                continue
            try:
                with open(p, "rb") as f:
                    t = f.read().decode("latin-1")
            except OSError:
                unread += 1
                continue
            if invite_pieces(t, invite) or invite_pieces(t.replace("\x00", ""), invite):   # as bytes, and as UTF-16
                found.append(os.path.relpath(p, data))
    return sorted(found), unread


def frames_out():
    """what the run's frames wrote to their own output (frames.txt), as text"""
    try:
        with open(os.path.join(OUT, "frames.txt"), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def handed_on(lk):
    """what bridge.js handed the page's handler for the link messages, without their content: each one's kind and
    the names of what it carried (the pages' side is test_friends_ui's to judge, MW63; said here, not counted)"""
    return [(l.get("kind"), sorted(k for k, v in l.items() if v is not None and k != "kind")) if isinstance(l, dict) else None for l in lk]


def sh33():
    """140.5, a keyed link handed to a running frame: `dn-shell --link deepnile://friend/<the 121 characters>` (139
    bytes, the most a frame reads: LK-I13) ends 0, having handed the first frame `linkk <the 121 characters>` on its
    socket; the first frame, hidden, shows its window; its page gets exactly {"shell":"link","kind":"friend",
    "invite":"<the 121 characters>"} (LK-I11: the text, never an address); the page's link_taken makes the frame
    forget it (a later hello_state brings no second message, LK-I12); a second keyed link, all of it in capitals and
    the start holding an activation token (`linkk <text> token`), comes to the page in lower case; the frame's log
    has the keyed line and the hand-over's line twice each, the code's line never, and no run of 20 characters of
    the text; no other log of the data folder has one"""
    e = Engine().start()
    s = None
    try:
        s = link_frame(e.data)
        hid = link_away(s)
        rc, took = link_start(e.data, ["--link", LINK + L_INVITE])
        shown = bool(wait_for(lambda: link_shown(s), 5))
        raw, lk = link_seen(s, 1)
        first = raw == [KEYED_MSG]
        time.sleep(0.5)                                # the page's link_taken reaches the frame
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
        time.sleep(1.0)
        forgot = s.page.evaluate("window.__raw.length") == 1
        rc2, _ = link_start(e.data, ["--link", (LINK + L_INVITE).upper()], env={"XDG_ACTIVATION_TOKEN": "dn-suite-token-4"})
        raw2, lk2 = link_seen(s, 2)
        second = raw2[1:] == [KEYED_MSG]
        log = s.log()
        lines = (log.count(LINK_KEYED), log.count(LINK_HANDED), log.count(LINK_TOOK), log.count(LINK_NOT_WHOLE))
        leak = invite_pieces(log) + invite_pieces(logs_beside(e.data)) + invite_pieces(frames_out())
        words = [w for w in ("deepnile:", "friend/") if w in log.lower()]
        still = s.p.poll() is None
        ok = hid and rc == 0 and took < 8 and shown and first and forgot and rc2 == 0 and second and lines == (2, 2, 0, 0) and not leak and not words and still
        report("SH33", ok, f"the frame hidden {hid}; a keyed link's start ended {rc} in {took:.1f} s: the window shown {shown}, the page got the kind and the 121 characters and nothing else {first} "
               f"({len(raw)} message); after its link_taken a hello_state brought no second {forgot}; a second keyed link, in capitals and with a token, ended {rc2} and its text came in lower case {second}; "
               f"the log's lines (keyed, handed, a code's, not whole) {lines}; runs of 20 characters of the text in the logs and the frames' output: {leak}; of an address in the frame's log: {words or 'nothing'}; "
               f"the first frame goes on {still}; what bridge.js handed on (said, not counted): {handed_on(lk2)}")
    finally:
        if s:
            s.close()
        e.close()


def sh34():
    """140.5 and 137.5, a keyed link that starts the frame: no frame runs, so the link start goes on as a plain start
    with the invite held for its page. The frame is a copy in a folder of the suite's, as an install lays it, and
    the page beside it is the suite's own (SPY_PAGE: a link start takes no --ui and no --page, LK-I7), which keeps
    every link message from its first moment. The start stays as the frame: its log says a link started it (the same
    line as for a code: it does not say which), its window is shown, and the page, which was not there when the link
    came, gets the 121 characters at its hello_state; the frame forgot them at the page's link_taken (a later
    hello_state brings no message); no log, no output of the frame and no file of the data folder has a run of 20
    characters of the text. The page is read through the frame's test hook, which DN_TEST_LINK_DATA's --test opens"""
    e = Engine().start()
    s = None
    try:
        stage = tempdir("dn-link-")
        exe = os.path.join(stage, "dn-shell")
        shutil.copy2(SHELL, exe)
        shutil.copytree(UI, os.path.join(stage, "ui"))
        for name, text in (("index.html", SPY_PAGE), ("spy.js", SPY_JS), ("spy2.js", SPY2_JS)):
            with open(os.path.join(stage, "ui", "main", name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        s = Shell(e.data)
        s.p = link_popen(e.data, ["--link", LINK + L_INVITE], exe=exe)
        started = bool(wait_for(lambda: LINK_STARTED in s.log(), 20))
        reached = False
        try:
            s.hook = Hook(e.data)
            s.page = Page(s.hook, xs())
            reached = seen_js(s.page, "window.DNE !== undefined", 15000)
        except Exception:
            reached = False
        stayed = s.p.poll() is None
        shown = got = forgot = False
        n = 0
        lk = []
        if reached:
            shown = bool(wait_for(lambda: link_shown(s), 20))
            seen_js(s.page, "window.__raw && window.__raw.length >= 1", 10000)
            raw, lk = s.page.evaluate("window.__raw"), s.page.evaluate("window.__lk")
            n = len(raw)
            got = raw == [KEYED_MSG]
            time.sleep(0.5)
            s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
            time.sleep(1.0)
            forgot = s.page.evaluate("window.__raw.length") == 1
        log = s.log()
        plain = log.count("START dn-shell") == 1 and "test switches on" in log and LINK_HANDED not in log and LINK_KEYED not in log
        leak = invite_pieces(log) + invite_pieces(logs_beside(e.data)) + invite_pieces(frames_out())
        held, unread = files_with_invite(e.data)
        ok = started and plain and stayed and reached and shown and got and forgot and not leak and not held
        report("SH34", ok, f"no frame was running: the keyed link's start stayed as the frame {stayed}, one START and the link's line {started and plain}; "
               f"its page reached through the test hook {reached}, its window shown {shown}; the page got the kind and the 121 characters at its hello_state and nothing else {got} "
               f"({n} message); a later hello_state brought no message {forgot}; runs of 20 characters of the text in the logs and the frames' output: {leak}; "
               f"files of the data folder that hold one: {held or 'none'} ({unread} could not be read); what bridge.js handed on (said, not counted): {handed_on(lk)}")
    finally:
        if s and s.p:
            s.close()
        e.close()


def sh35():
    """140.5, LK-I13 and 137.5 for the long form. An address of 140 bytes is dropped as `long` before it is read: a
    whole keyed link with one more character, and a code's link filled to 140 bytes; each start ends 0, the log has
    the one line with the reader's word, the hidden window stays hidden and the page gets nothing. A keyed link that
    is not whole is the other thing: one character outside base32 (a digit 1) in its 121, and one of 120 characters:
    the window is shown and the page is told twice that a link is not whole, {"shell":"link","kind":"friend",
    "bad":true}, with nothing of the text (the socket's `linkbad`). Nothing is taken as an invite, and the log has
    no run of 20 characters of the text"""
    e = Engine().start()
    s = None
    try:
        s = link_frame(e.data)
        hid = link_away(s)
        longs = [("a whole keyed link and one character more", LINK + L_INVITE + "a"), ("a code's link filled to 140 bytes", LINK + L_CODE + "0" * 113)]
        sizes = [len(a) for _, a in longs]
        ends = []
        for _, address in longs:
            before = s.log().count(LINK_DROPPED % "long")
            rc, took = link_start(e.data, ["--link", address])
            ends.append((rc, round(took, 1), s.log().count(LINK_DROPPED % "long") - before))
        time.sleep(1.0)
        hidden = link_away(s)
        raw0 = s.page.evaluate("window.__raw")
        log = s.log()
        quiet = LINK_KEYED not in log and LINK_TOOK not in log and LINK_NOT_WHOLE not in log and LINK_HANDED not in log
        bad = [f"{name}: ended {rc} in {t} s, its line {n}" for (name, _), (rc, t, n) in zip(longs, ends) if rc != 0 or t > 8 or n != 1]
        # a keyed link that is not whole: the page is told
        rc1, _ = link_start(e.data, ["--link", LINK + L_INVITE[:5] + "1" + L_INVITE[6:]])
        shown = bool(wait_for(lambda: link_shown(s), 5))
        raw1, _ = link_seen(s, 1)
        rc2, _ = link_start(e.data, ["--link", LINK + L_INVITE[:120]])
        raw2, lk2 = link_seen(s, 2)
        not_whole = len(raw1) == 1 and raw2 == [BAD_MSG] * 2
        log = s.log()
        leak = invite_pieces(log) + invite_pieces(logs_beside(e.data)) + invite_pieces(frames_out())
        ok = hid and sizes == [140, 140] and not bad and hidden and raw0 == [] and quiet and rc1 == 0 and rc2 == 0 and shown and not_whole \
            and log.count(LINK_NOT_WHOLE) == 2 and LINK_KEYED not in log and not leak
        report("SH35", ok, f"with a hidden frame, {len(longs)} addresses of {sizes} bytes: " + ("each ended 0 with its one line and the reader's word `long`" if not bad else " | ".join(bad)) +
               f"; the window still hidden {hidden}, the page got {len(raw0)} messages, nothing taken or handed {quiet}; a keyed link with a character outside base32 ended {rc1} and one of 120 "
               f"characters {rc2}: the window shown {shown}, the page told twice that a link was not whole, with nothing of the text {not_whole} ({len(raw2)} messages); "
               f"the log's not-whole line {log.count(LINK_NOT_WHOLE)} times, the keyed line {log.count(LINK_KEYED)}; runs of 20 characters of the text in the logs and the frames' output: {leak}; "
               f"what bridge.js handed on (said, not counted): {handed_on(lk2)}")
    finally:
        if s:
            s.close()
        e.close()


def sh36():
    """140.6 and LK-I12: an invite's text is in no log and no file. One data folder is given everything SH33 to SH35
    and SHL24 give theirs: a keyed link to the running frame, the same in capitals, the socket's own `linkk` line,
    an address of 140 bytes that holds the whole text, a keyed link with a character outside base32, one cut to 120
    characters, and a `linkk` line the frame refuses (122 characters). Then the frame's log has the exact line
    "a friend's link (keyed): its invite goes to the page" three times and no run of 20 characters of the text, in
    either case; every line of it that speaks of a link is one of the frame's fixed lines; the other logs of the
    folder and the frames' own output have no run; and no file under the data folder has one (read as bytes, and as
    UTF-16)"""
    e = Engine().start()
    s = None
    try:
        s = link_frame(e.data)
        hid = link_away(s)
        gave = [link_start(e.data, ["--link", a])[0] for a in (LINK + L_INVITE, (LINK + L_INVITE).upper())]
        line_ok = one_line(e.data, "linkk " + L_INVITE) == "ok\n"
        gave += [link_start(e.data, ["--link", a])[0] for a in (LINK + L_INVITE + "a", LINK + L_INVITE[:5] + "1" + L_INVITE[6:], LINK + L_INVITE[:120])]
        refused = one_line(e.data, "linkk " + L_INVITE + "a") == ""
        raw, _ = link_seen(s, 5)
        came = raw == [KEYED_MSG, KEYED_MSG, KEYED_MSG, BAD_MSG, BAD_MSG]
        time.sleep(1.0)
        log = s.log()
        # round P145: a frame of that round also says, by its kind alone, that the page took each link (fixed lines too)
        fixed = (LINK_KEYED, LINK_NOT_WHOLE, LINK_HANDED, LINK_DROPPED % "long", LINK_PAGE_TOOK % K_KEYED, LINK_PAGE_TOOK % K_BAD)
        spoke = [ln for ln in log.splitlines() if " LINK " in ln or "friend's link" in ln]
        other = sum(1 for ln in spoke if not any(ln.endswith(x) for x in fixed))
        counts = (log.count(LINK_KEYED), log.count(LINK_NOT_WHOLE), log.count(LINK_HANDED), log.count(LINK_DROPPED % "long"), log.count(LINE_UNKNOWN))
        leak = invite_pieces(log)
        beside = invite_pieces(logs_beside(e.data)) + invite_pieces(frames_out())
        held, unread = files_with_invite(e.data)
        ok = hid and gave == [0] * 5 and line_ok and refused and came and counts == (3, 2, 4, 1, 1) and other == 0 and not leak and not beside and not held
        report("SH36", ok, f"five link starts ended {gave}, the socket's own line answered ok {line_ok} and one of 122 characters was refused {refused}; the page got the text three times and "
               f"\"not whole\" twice {came}; the frame's log: the keyed line, the not-whole line, the hand-over's, the dropped one's and the refused request's {counts} times, {len(spoke)} lines "
               f"speak of a link and {other} of them are not the frame's fixed lines; runs of 20 characters of the text in it: {leak}; in the folder's other logs and the frames' output: {beside}; "
               f"files of the data folder that hold one: {held or 'none'} ({unread} could not be read)")
    finally:
        if s:
            s.close()
        e.close()


def shl24():
    """140.5, the first frame's socket for a keyed link (single.inc): beside `link NNNNNNNNN [token]` and `linkbad
    [token]` it takes `linkk <the 121 characters> [token]`. The suite writes the lines itself, as a second start
    does. The whole forms are answered `ok` and reach the page as the text in lower case: the text alone, with a
    token, and all in capitals (the one reader takes upper case as lower, and the first frame reads the text again
    with it before it believes it: LK-I11). Every malformed line is refused: no answer, one log line for it, no
    message to the page and no run of the text in the log: 120 characters, 122, a digit 1 among them, no text (the
    word alone, and with a space), two spaces, a space after the text and nothing, a token with a space, a control
    byte or past 256 bytes, the word in capitals, a whole address where the text goes (never an address), the text
    under the word `link`, nine digits under the word `linkk`, another first letter, another form byte, and the
    text with no word"""
    e = Engine().start()
    s = None
    try:
        s = Shell(e.data).start()
        up(s)
        s.page.evaluate(LINK_SPY)
        whole = [("the text alone", "linkk " + L_INVITE), ("the text and a token", "linkk " + L_INVITE + " dn-suite-token-5"),
                 ("the text in capitals", "linkk " + L_INVITE.upper())]
        took = []
        for i, (_, line) in enumerate(whole):
            ans = one_line(e.data, line)
            raw, _ = link_seen(s, i + 1, 3)
            took.append(ans == "ok\n" and len(raw) == i + 1 and raw[-1] == KEYED_MSG)
        n_raw = len(s.page.evaluate("window.__raw"))
        t = L_INVITE
        wrong = [("120 characters", "linkk " + t[:120]), ("122 characters", "linkk " + t + "a"), ("a digit 1 among them", "linkk " + t[:5] + "1" + t[6:]),
                 ("the word alone", "linkk"), ("the word and a space", "linkk "), ("two spaces", "linkk  " + t), ("a space after the text and nothing", "linkk " + t + " "),
                 ("a token with a space", "linkk " + t + " a b"), ("a token with a control byte", b"linkk " + t.encode() + b" a\x01b"),
                 ("a token past 256 bytes", "linkk " + t + " " + "t" * 257), ("the word in capitals", "LINKK " + t),
                 ("a whole address where the text goes", "linkk " + LINK + t), ("the text under the word link", "link " + t),
                 ("nine digits under the word linkk", "linkk " + L_CODE3), ("another first letter", "linkk j" + t[1:]),
                 ("another form byte", "linkk " + t[:2] + "a" + t[3:]), ("the text with no word", t)]
        refused = []
        for name, line in wrong:
            before = s.log().count(LINE_UNKNOWN)
            ans = one_line(e.data, line)
            wait_for(lambda: s.log().count(LINE_UNKNOWN) > before, 3)
            refused.append((name, ans, s.log().count(LINE_UNKNOWN) - before))
        time.sleep(1.0)
        raw_after = s.page.evaluate("window.__raw")
        log = s.log()
        bad = [f"{name}: answered {ans!r}, its line {n}" for name, ans, n in refused if ans != "" or n != 1]
        leak = invite_pieces(log) + invite_pieces(frames_out())
        still = s.p.poll() is None
        ok = all(took) and n_raw == len(whole) and not bad and len(raw_after) == n_raw and log.count(LINK_KEYED) == len(whole) and LINK_TOOK not in log \
            and LINK_NOT_WHOLE not in log and not leak and still
        report("SHL24", ok, f"the three whole lines answered ok and given to the page as the text in lower case {took}; {len(wrong)} malformed lines: " +
               ("each refused with no answer and one log line" if not bad else " | ".join(bad)) + f"; the page's messages after them still {len(raw_after)} of {n_raw}; "
               f"the log's keyed line {log.count(LINK_KEYED)} times; runs of 20 characters of the text in the log and the frames' output: {leak}; the frame goes on {still}")
    finally:
        if s:
            s.close()
        e.close()


# ---------------------------------------------------------------- the address link, the hold and the log's kinds (program-spec 142, 137.5; round P145)
# Written in round P145 and not run. They need the frame of round P145 or later (0.2.23).
# The suite's own address: 40 hexadecimal characters, the address of no owner (a frame checks the form alone, 142).
CLINK = "deepnile://credits/"
L_ADDR = "3f9a0c5e71b2d4860fa9c3e5b7d1f02468ace135"
LINK_CREDITS = "a credits link: its address goes to the page"
LINK_CREDITS_NOT_WHOLE = "a credits link that is not whole: the page is told"
LINK_CREDITS_HANDED = "a second start handed a credits link to the first window"
LINK_CREDITS_STARTED = "a credits link started DeepNile: it waits for the page"
LINK_IN_SETUP = "%s while this window is the installer's or the removal's: dropped"
CODE_MSG = {"shell": "link", "kind": "friend", "code": L_CODE}
CREDITS_MSG = {"shell": "link", "kind": "credits", "to": L_ADDR}
CREDITS_BAD_MSG = {"shell": "link", "kind": "credits", "bad": True}
HOLD_MS = 1500
# the suite's own page for the hold's case (SH41): it keeps every link message and never answers link_taken (it has
# no bridge.js, whose answer is what makes a frame forget a link); __say sends the frame a message of the suite's
HOLD_PAGE = """<!doctype html>
<html lang="en" dir="ltr">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; connect-src 'none'; object-src 'none'; base-uri 'none'">
<title>DeepNile</title>
</head>
<body>
<script src="hold.js"></script>
</body>
</html>
"""
HOLD_JS = """window.__raw = [];
(function () {
  function keep(m) { if (m && m.shell === "link") { var c = Object.assign({}, m); delete c.n; window.__raw.push(c); (window.__ns = window.__ns || []).push(m.n === undefined ? null : m.n); } }   /* 159: the link's number kept apart */
  if (window.chrome && window.chrome.webview) {
    window.chrome.webview.addEventListener("message", function (ev) { keep(ev.data); });
    window.__say = function (m) { window.chrome.webview.postMessage(m); };
    return;
  }
  var wk = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.dn;   /* Linux and the Mac */
  window.__dnFrame = function (text) { try { keep(JSON.parse(text)); } catch (x) { } };
  window.__say = function (m) { if (wk) wk.postMessage(JSON.stringify(m)); };
})();
"""


def address_pieces(text, address=L_ADDR, run=10):
    """how many runs of RUN characters of an address a text holds, in either case (CRD-I7: none in a log). A count,
    so that no report shows a piece of it"""
    t = text.lower()
    return sum(1 for i in range(len(address) - run + 1) if address[i:i + run] in t)


def link_lines(log):
    """the frame's log lines of the kind LINK, in order: (seconds since the day's start, the line's words)"""
    out = []
    for ln in log.splitlines():
        m = re.match(r"\d{4}-\d\d-\d\dT(\d\d):(\d\d):(\d\d)\.(\d{3})Z LINK (.*)$", ln)
        if m:
            out.append((int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000.0, m.group(5)))
    return out


def sh37():
    """142, an address link handed to a running frame: `dn-shell --link deepnile://credits/<40 hexadecimal characters>`
    ends 0, having given the first frame `linka <the 40 characters>` over its socket; the first frame, hidden, shows
    its window; its page gets exactly {"shell":"link","kind":"credits","to":"<the 40 characters>"}; the page's
    link_taken makes the frame forget it (a later hello_state brings no second message); a second address link, its
    scheme, its word and its address in capitals, with the desktop's activation token, comes to the page in lower
    case; a friend's link after them gives its nine digits (one link is held, the newest of any kind, and the kinds
    never read as each other); the frame's log has the credits line and its hand-over's twice, the code's once each,
    the page's taking by kind, and no run of 10 characters of the address, no scheme and no word with its slash
    (CRD-I7); no other log of the folder and nothing of the frames' output has a run"""
    e = Engine().start()
    s = None
    try:
        s = link_frame(e.data)
        hid = link_away(s)
        rc, took = link_start(e.data, ["--link", CLINK + L_ADDR])
        shown = bool(wait_for(lambda: link_shown(s), 5))
        raw, _ = link_seen(s, 1)
        first = raw == [CREDITS_MSG]
        time.sleep(0.5)                                # the page's link_taken reaches the frame
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
        time.sleep(1.0)
        forgot = s.page.evaluate("window.__raw.length") == 1
        rc2, _ = link_start(e.data, ["--link", "DeepNile://Credits/" + L_ADDR.upper()], env={"XDG_ACTIVATION_TOKEN": "dn-suite-token-6"})
        raw2, _ = link_seen(s, 2)
        second = raw2[1:] == [CREDITS_MSG]
        rc3, _ = link_start(e.data, ["--link", LINK + L_CODE])
        raw3, lk3 = link_seen(s, 3)
        third = raw3[2:] == [CODE_MSG]
        wait_for(lambda: s.log().count(LINK_PAGE_TOOK % K_CODE) >= 1, 3)
        log = s.log()
        lines = (log.count(LINK_CREDITS), log.count(LINK_CREDITS_HANDED), log.count(LINK_TOOK), log.count(LINK_HANDED), log.count(LINK_CREDITS_NOT_WHOLE))
        took_by = (log.count(LINK_PAGE_TOOK % K_CREDITS), log.count(LINK_PAGE_TOOK % K_CODE), log.count("the page took the link"))
        leak = address_pieces(log) + address_pieces(logs_beside(e.data)) + address_pieces(frames_out())
        words = [w for w in ("deepnile:", "credits/", "friend/") if w in log.lower()] + link_pieces(log, L_CODE, False)
        still = s.p.poll() is None
        ok = hid and rc == 0 and took < 8 and shown and first and forgot and rc2 == 0 and second and rc3 == 0 and third and lines == (2, 2, 1, 1, 0) \
            and took_by == (2, 1, 3) and not leak and not words and still
        report("SH37", ok, f"the frame hidden {hid}; an address link's start ended {rc} in {took:.1f} s: the window shown {shown}, the page got the kind and the 40 characters and nothing else {first} "
               f"({len(raw)} message); after its link_taken a hello_state brought no second {forgot}; a second address link, in capitals and with a token, ended {rc2} and its address came in lower "
               f"case {second}; a friend's link after them ended {rc3} and gave its nine digits {third}; the log's lines (credits, its hand-over, a code's, its hand-over, credits not whole) {lines}; "
               f"the page's taking (a credits link, a code's link, all) {took_by}; runs of 10 characters of the address in the logs and the frames' output: {leak}; of an address or the code in the "
               f"frame's log: {words or 'nothing'}; the first frame goes on {still}; what bridge.js handed on (said, not counted): {handed_on(lk3)}")
    finally:
        if s:
            s.close()
        e.close()


def sh38():
    """142 and 137.5, an address link that starts the frame: no frame runs, so the link start goes on as a plain
    start with the address held for its page. The frame is a copy in a folder of the suite's, as an install lays it,
    and the page beside it is the suite's own (SPY_PAGE: a link start takes no --ui and no --page, LK-I7). The start
    stays as the frame: its log says a credits link started it (never the friend link's line), its window is shown, and
    the page, which was not there when the link came, gets the 40 characters at its hello_state; the frame forgot
    them at the page's link_taken (a later hello_state brings no message) and its log says a credits link was taken;
    no log, nothing of the frames' output has a run of 10 characters of the address"""
    e = Engine().start()
    s = None
    try:
        stage = tempdir("dn-link-")
        exe = os.path.join(stage, "dn-shell")
        shutil.copy2(SHELL, exe)
        shutil.copytree(UI, os.path.join(stage, "ui"))
        for name, text in (("index.html", SPY_PAGE), ("spy.js", SPY_JS), ("spy2.js", SPY2_JS)):
            with open(os.path.join(stage, "ui", "main", name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        s = Shell(e.data)
        s.p = link_popen(e.data, ["--link", CLINK + L_ADDR], exe=exe)
        started = bool(wait_for(lambda: LINK_CREDITS_STARTED in s.log(), 20))
        reached = False
        try:
            s.hook = Hook(e.data)
            s.page = Page(s.hook, xs())
            reached = seen_js(s.page, "window.DNE !== undefined", 15000)
        except Exception:
            reached = False
        stayed = s.p.poll() is None
        shown = got = forgot = False
        n = 0
        lk = []
        if reached:
            shown = bool(wait_for(lambda: link_shown(s), 20))
            seen_js(s.page, "window.__raw && window.__raw.length >= 1", 10000)
            raw, lk = s.page.evaluate("window.__raw"), s.page.evaluate("window.__lk")
            n = len(raw)
            got = raw == [CREDITS_MSG]
            time.sleep(0.5)
            s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
            time.sleep(1.0)
            forgot = s.page.evaluate("window.__raw.length") == 1
        log = s.log()
        plain = log.count("START dn-shell") == 1 and "test switches on" in log and LINK_CREDITS_HANDED not in log and LINK_STARTED not in log and LINK_CREDITS not in log
        taken_line = log.count(LINK_PAGE_TOOK % K_CREDITS) == 1 and log.count("the page took the link") == 1
        leak = address_pieces(log) + address_pieces(logs_beside(e.data)) + address_pieces(frames_out())
        ok = started and plain and stayed and reached and shown and got and forgot and taken_line and not leak
        report("SH38", ok, f"no frame was running: the address link's start stayed as the frame {stayed}, one START and the credits link's line {started and plain}; "
               f"its page reached through the test hook {reached}, its window shown {shown}; the page got the kind and the 40 characters at its hello_state and nothing else {got} "
               f"({n} message); a later hello_state brought no message {forgot}; the log says a credits link was taken, once {taken_line}; runs of 10 characters of the address in the logs "
               f"and the frames' output: {leak}; what bridge.js handed on (said, not counted): {handed_on(lk)}")
    finally:
        if s and s.p:
            s.close()
        e.close()


def sh39():
    """142 and 137.5 for the address link. Dropped, each start ending 0 with the one line and the reader's word, the
    hidden window still hidden: an address of 140 bytes that begins as an address link (`long`, before it is read),
    another word (`deepnile://credit/`), a port after the word, a user part before it (`kind`), a space in the
    address (`form`). An address link that is not whole is the other thing: 39 characters, 41, a letter past f, a
    query, a second path part (an amount) and no address at all: the window is shown and the page is told each time
    {"shell":"link","kind":"credits","bad":true}, with no character of an address. Those six are all the page ever
    gets; nothing is taken as an address, and no log has a run of 10 characters of the address"""
    e = Engine().start()
    s = None
    try:
        s = link_frame(e.data)
        hid = link_away(s)
        drops = [("140 bytes that begin as an address link", CLINK + L_ADDR + "0" * 81, "long"), ("another word", "deepnile://credit/" + L_ADDR, "kind"),
                 ("a port after the word", "deepnile://credits:1/" + L_ADDR, "kind"), ("a user part before it", "deepnile://x@credits/" + L_ADDR, "kind"),
                 ("a space in the address", CLINK + L_ADDR[:20] + " " + L_ADDR[20:], "form")]
        size = len(drops[0][1])
        ends = []
        for _, address, word in drops:
            before = frames_log_count(e.data, s, LINK_DROPPED % word)
            rc, took = link_start(e.data, ["--link", address])
            ends.append((rc, round(took, 1), frames_log_count(e.data, s, LINK_DROPPED % word) - before))
        time.sleep(1.0)
        hidden = link_away(s)
        log = s.log()
        quiet = LINK_CREDITS not in log and LINK_CREDITS_NOT_WHOLE not in log and LINK_CREDITS_HANDED not in log and LINK_HANDED not in log
        bad = [f"{name}: ended {rc} in {t} s, its line {n}" for (name, _, _), (rc, t, n) in zip(drops, ends) if rc != 0 or t > 8 or n != 1]
        halves = [("39 characters", CLINK + L_ADDR[:39]), ("41 characters", CLINK + L_ADDR + "0"), ("a letter past f", CLINK + L_ADDR[:39] + "g"),
                  ("a query after it", CLINK + L_ADDR + "?n=5"), ("an amount after it", CLINK + L_ADDR + "/5000"), ("no address", CLINK)]
        rcs = []
        shown = False
        for i, (_, address) in enumerate(halves):
            rcs.append(link_start(e.data, ["--link", address])[0])
            if i == 0:
                shown = bool(wait_for(lambda: link_shown(s), 5))
            link_seen(s, i + 1)
        raw = s.page.evaluate("window.__raw")
        not_whole = raw == [CREDITS_BAD_MSG] * len(halves)
        wait_for(lambda: s.log().count(LINK_PAGE_TOOK % K_CBAD) >= len(halves), 3)
        log = s.log()
        leak = address_pieces(log) + address_pieces(logs_beside(e.data)) + address_pieces(frames_out())
        words = [w for w in ("deepnile:", "credits/", "credit/") if w in log.lower()]
        ok = hid and size == 140 and not bad and hidden and quiet and rcs == [0] * len(halves) and shown and not_whole \
            and log.count(LINK_CREDITS_NOT_WHOLE) == len(halves) and LINK_CREDITS not in log and log.count(LINK_PAGE_TOOK % K_CBAD) == len(halves) and not leak and not words
        report("SH39", ok, f"with a hidden frame, {len(drops)} addresses that are not an address link (the first of {size} bytes): " +
               ("each ended 0 with its one line and the reader's word" if not bad else " | ".join(bad)) + f"; the window still hidden {hidden}, nothing taken or handed {quiet}; "
               f"{len(halves)} address links that are not whole ended {rcs}: the window shown {shown}, and all the page ever got is {len(raw)} messages that a credits link was not whole, "
               f"with no character of an address {not_whole}; the log's not-whole line {log.count(LINK_CREDITS_NOT_WHOLE)} times, the page's taking of them {log.count(LINK_PAGE_TOOK % K_CBAD)}; "
               f"runs of 10 characters of the address in the logs and the frames' output: {leak}; of an address in the frame's log: {words or 'nothing'}")
    finally:
        if s:
            s.close()
        e.close()


def frames_log_count(data, sh, line):
    """how often the data folder's frame log holds LINE (a link start that drops its address writes there too: it
    has the same data folder)"""
    return sh.log().count(line)


def sh40():
    """137.5: a link that arrives while the installer's window holds the first frame is dropped and logged. The frame
    is started as the setup's window on the suite's data folder, told the disk has no room (--setup-test-free-mb 0,
    with --test only), so it stops at its room check and writes nothing in the home. Five lines find its socket, as
    five link starts would write them (a code's, a keyed text's, linkbad, an address's, linkabad), and one real link
    start of each family. Each is answered (the first window took the line); the setup's log has the refusal's line
    for each, by its kind alone (a friend's link four times, a credits link three), no line of the kind LINK, and no
    piece of the code, the invite's text or the address; the setup's window goes on.
    UNSURE, never run: that the setup's frame reaches its window with an empty source folder and this size (the
    installer's own suite starts it from its one file); if it does not, the case says so and fails at its first line.
    Not driven here: the removal's window (`--remove-run`), which ends by removing its own program; it takes the same
    one line of the frame's code (the window is not the program's own)"""
    e = Engine().start()
    s = None
    try:
        src = tempdir("dn-setup-")
        s = Shell(e.data, extra=["--setup", src, "--setup-version", "0.1.0", "--setup-size", str(50 << 20), "--setup-test-free-mb", "0"]).start(connect=False)
        up_sock = bool(wait_for(lambda: os.path.exists(os.path.join(e.data, "run", "shell.sock")), 20))
        lines = ["link " + L_CODE, "linkk " + L_INVITE, "linkbad", "linka " + L_ADDR, "linkabad"]
        answers = [one_line(e.data, ln) for ln in lines] if up_sock else []
        ends = [link_start(e.data, ["--link", a], timeout=15) for a in (LINK + L_CODE2, CLINK + L_ADDR)] if up_sock else []
        time.sleep(0.5)
        log = s.log()
        refused = (log.count(LINK_IN_SETUP % "a friend's link"), log.count(LINK_IN_SETUP % "a credits link"))
        taken = [x for _, x in link_lines(log)]
        leak = link_pieces(log, L_CODE) + link_pieces(log, L_CODE2, False) + ["an invite's run"] * bool(invite_pieces(log) + invite_pieces(frames_out())) + \
            ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out()))
        still = s.p.poll() is None
        ok = up_sock and answers == ["ok\n"] * 5 and [rc for rc, _ in ends] == [0, 0] and refused == (4, 3) and not taken and not leak and still
        report("SH40", ok, f"the setup's window is the first frame, its socket there {up_sock}" + ("" if up_sock else " (THE SETUP'S FRAME DID NOT COME UP: nothing else was tried)") +
               f"; five lines of a link were answered {answers}; two link starts ended {[rc for rc, _ in ends]}; the refusal's line (a friend's link, a credits link) {refused}; "
               f"lines of the kind LINK: {len(taken)}; of the codes, the invite or the address in the log and the frames' output: {leak or 'nothing'}; the setup's window goes on {still}")
    finally:
        if s:
            s.close()
        e.close()


def hold_frame(data, ms):
    """a frame on the suite's own page that never answers link_taken (HOLD_PAGE), its hold of a link made MS by the
    test switch DN_TEST_LINK_HOLD_MS (read with --test only); the page is reached through the frame's test hook"""
    stage = tempdir("dn-hold-")
    ui = os.path.join(stage, "ui")
    os.makedirs(os.path.join(ui, "hold"))
    for name, text in (("index.html", HOLD_PAGE), ("hold.js", HOLD_JS)):
        with open(os.path.join(ui, "hold", name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    s = Shell(data, page="hold/index.html", ui=ui, env={"DN_TEST_LINK_HOLD_MS": str(ms)}).start(connect=False)
    try:
        s.hook = Hook(data)
        s.page = Page(s.hook, xs())
        if not seen_js(s.page, "Array.isArray(window.__raw)", 15000):
            raise RuntimeError("the hold's page was not reached")
        return s
    except Exception:
        s.close()
        raise


def sh41():
    """137.4, the two minutes of a held link, with the test switch DN_TEST_LINK_HOLD_MS (1500 ms; with --test only:
    the frame's log names it at its start), so that no test waits two minutes. The page is the suite's own and never
    answers link_taken. For each kind (a code's link, a keyed one, an address link, a friend's link that is not whole,
    an address link that is not whole): the page gets the link's message; the frame's log then has the line that a
    link no page took was dropped, with the hold's length and the link's kind and nothing else of it, no sooner than
    the hold after the link's own line (read from the log's own times) and within 2 s more; a hello_state after it
    brings the page nothing. A link replaced inside its hold (an address link, then a code's at once) is dropped
    once, as the newer kind. The log never says the page took a link, and has no piece of the code, the text or the
    address. A check of times: it counts after ten passes. Not checked here: that the switch is ignored without
    --test (a frame without --test uses the person's own places)"""
    e = Engine().start()
    s = None
    try:
        s = hold_frame(e.data, HOLD_MS)
        said = s.log().count(LINK_HOLD_SAID % HOLD_MS) == 1
        steps = [(K_CODE, LINK + L_CODE, CODE_MSG), (K_KEYED, LINK + L_INVITE, KEYED_MSG), (K_CREDITS, CLINK + L_ADDR, CREDITS_MSG),
                 (K_BAD, LINK + L_CODE[:8], BAD_MSG), (K_CBAD, CLINK + L_ADDR[:39], CREDITS_BAD_MSG)]
        rows = []
        for i, (kind, address, msg) in enumerate(steps):
            line = LINK_HOLD_DROPPED % (HOLD_MS, kind)
            n0 = s.log().count(line)
            rc, _ = link_start(e.data, ["--link", address])
            wait_for(lambda: s.page.evaluate("window.__raw.length") >= i + 1, 5)
            raw = s.page.evaluate("window.__raw")
            got = len(raw) == i + 1 and raw[-1] == msg
            dropped = bool(wait_for(lambda: s.log().count(line) == n0 + 1, HOLD_MS / 1000 + 4))
            s.page.evaluate("() => { window.__say({shell: 'hello_state'}); return true; }")
            time.sleep(0.6)
            again = s.page.evaluate("window.__raw.length") == i + 1
            rows.append((kind, rc, got, dropped, again))
        # a link replaced inside its hold
        n_c, n_k = s.log().count(LINK_HOLD_DROPPED % (HOLD_MS, K_CREDITS)), s.log().count(LINK_HOLD_DROPPED % (HOLD_MS, K_CODE))
        link_start(e.data, ["--link", CLINK + L_ADDR])
        link_start(e.data, ["--link", LINK + L_CODE2])
        newer = bool(wait_for(lambda: s.log().count(LINK_HOLD_DROPPED % (HOLD_MS, K_CODE)) == n_k + 1, HOLD_MS / 1000 + 4))
        time.sleep(HOLD_MS / 1000 + 0.5)
        log = s.log()
        once = log.count(LINK_HOLD_DROPPED % (HOLD_MS, K_CREDITS)) == n_c and log.count(LINK_HOLD_DROPPED % (HOLD_MS, K_CODE)) == n_k + 1
        # the log's own times: each drop comes the hold after the line of the link it drops (the line just before it)
        ll = link_lines(log)
        gaps = [round(t - ll[i - 1][0], 3) for i, (t, x) in enumerate(ll) if i and "was dropped after" in x]
        timed = len(gaps) == len(steps) + 1 and all(HOLD_MS / 1000 - 0.1 <= g <= HOLD_MS / 1000 + 2.0 for g in gaps)
        never = "the page took the link" not in log and "dropped after two minutes" not in log
        leak = link_pieces(log, L_CODE) + link_pieces(log, L_CODE2, False) + ["an invite's run"] * bool(invite_pieces(log) + invite_pieces(frames_out())) + \
            ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out()))
        still = s.p.poll() is None
        bad = [f"{k}: start ended {rc}, the page got it {g}, dropped {d}, nothing at a later hello_state {a}" for k, rc, g, d, a in rows if rc != 0 or not (g and d and a)]
        ok = said and not bad and newer and once and timed and never and not leak and still
        report("SH41", ok, f"the log names the test's hold of {HOLD_MS} ms {said}; five kinds of link held by a page that never answers: " +
               ("each given to the page, dropped by its kind and gone at a later hello_state" if not bad else " | ".join(bad)) +
               f"; a link replaced inside its hold: dropped as the newer kind {newer}, once {once}; seconds from each link's line to its drop, by the log's own times: {gaps} "
               f"(each the hold or up to 2 s more {timed}); the log never says a page took a link, nor two minutes {never}; of the code, the invite or the address in it and the frames' output: "
               f"{leak or 'nothing'}; the frame goes on {still} (a check of times: it counts after ten passes)")
    finally:
        if s:
            s.close()
        e.close()


def sh42():
    """Round P145, the log's line when the page takes a link: one line, with the link's kind and nothing else of it.
    Five links are handed to a running frame whose page answers link_taken (the bridge's own answer): a code's link, a
    keyed one, an address link, a friend's link that is not whole and an address link that is not whole. The frame's
    log has "the page took the link (<kind>): the frame forgot it" once for each kind; a link_taken with nothing held
    (sent twice more by the suite) writes no line; no link is dropped by the hold; every line of the kind LINK is one
    of the frame's fixed lines; the log has no piece of the code, no run of the invite's text or of the address, no
    word with its slash"""
    e = Engine().start()
    s = None
    try:
        s = link_frame(e.data)
        hid = link_away(s)
        gives = [(K_CODE, LINK + L_CODE, LINK_TOOK), (K_KEYED, LINK + L_INVITE, LINK_KEYED), (K_CREDITS, CLINK + L_ADDR, LINK_CREDITS),
                 (K_BAD, LINK + L_CODE[:8], LINK_NOT_WHOLE), (K_CBAD, CLINK + L_ADDR[:39], LINK_CREDITS_NOT_WHOLE)]
        rows = []
        for i, (kind, address, _) in enumerate(gives):
            rc, _ = link_start(e.data, ["--link", address])
            link_seen(s, i + 1)
            said = bool(wait_for(lambda: s.log().count(LINK_PAGE_TOOK % kind) == 1, 3))
            rows.append((kind, rc, said))
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'link_taken'}); chrome.webview.postMessage({shell: 'link_taken'}); return true; }")
        time.sleep(1.0)
        log = s.log()
        counts = [log.count(LINK_PAGE_TOOK % k) for k, _, _ in gives]
        total = log.count("the page took the link")
        fixed = tuple(x for _, _, x in gives) + tuple(LINK_PAGE_TOOK % k for k, _, _ in gives)
        spoke = [x for _, x in link_lines(log)]
        other = sum(1 for x in spoke if x not in fixed)
        dropped = "was dropped after" in log
        leak = link_pieces(log, L_CODE) + ["an invite's run"] * bool(invite_pieces(log) + invite_pieces(frames_out())) + \
            ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out())) + [w for w in ("credits/",) if w in log.lower()]
        bad = [f"{k}: start ended {rc}, its line {sd}" for k, rc, sd in rows if rc != 0 or not sd]
        ok = hid and not bad and counts == [1] * 5 and total == 5 and len(spoke) == 10 and other == 0 and not dropped and not leak
        report("SH42", ok, "five links handed to a frame whose page answers: " + ("each start ended 0 and the log said the page took it, by its kind" if not bad else " | ".join(bad)) +
               f"; the taking's line for each kind {counts}, {total} in all after two more link_taken with nothing held; {len(spoke)} lines of the kind LINK, {other} of them not the frame's "
               f"fixed lines; a link dropped by the hold {dropped}; of the code, the invite or the address in the log and the frames' output: {leak or 'nothing'}")
    finally:
        if s:
            s.close()
        e.close()


def shl25():
    """142, the first frame's socket for an address link (single.inc): beside the lines of SHL23 and SHL24 it takes
    `linka <the 40 characters> [token]` and `linkabad [token]`. The suite writes the lines itself, as a second start
    does. The whole forms are answered `ok` and reach the page: the address alone, with a token, and in capitals
    (it comes in lower case: the first frame reads it again with the one reader before it believes it), and
    `linkabad` alone and with a token (the fact of an address link that is not whole). Every malformed line is
    refused: no answer, one log line for it, no message to the page and no run of the address in the log: 39
    characters, 41, a letter past f, no address (the word alone, and with a space), two spaces, a space after the
    address and nothing, a token with a space, a control byte or past 256 bytes, the word in capitals, a whole
    address link where the characters go (never an address), the 40 characters under the words `link` and `linkk`,
    nine digits under `linka`, the 40 characters with no word, `linkabad` with no space before what follows, with a
    space and nothing, and with a space in what follows"""
    e = Engine().start()
    s = None
    try:
        s = Shell(e.data).start()
        up(s)
        s.page.evaluate(LINK_SPY)
        whole = [("the address alone", "linka " + L_ADDR, CREDITS_MSG), ("the address and a token", "linka " + L_ADDR + " dn-suite-token-7", CREDITS_MSG),
                 ("the address in capitals", "linka " + L_ADDR.upper(), CREDITS_MSG), ("linkabad alone", "linkabad", CREDITS_BAD_MSG),
                 ("linkabad and a token", "linkabad dn-suite-token-8", CREDITS_BAD_MSG)]
        took = []
        for i, (_, line, want) in enumerate(whole):
            ans = one_line(e.data, line)
            raw, _ = link_seen(s, i + 1, 3)
            took.append(ans == "ok\n" and len(raw) == i + 1 and raw[-1] == want)
        n_raw = len(s.page.evaluate("window.__raw"))
        a = L_ADDR
        wrong = [("39 characters", "linka " + a[:39]), ("41 characters", "linka " + a + "0"), ("a letter past f", "linka " + a[:39] + "g"),
                 ("the word alone", "linka"), ("the word and a space", "linka "), ("two spaces", "linka  " + a), ("a space after the address and nothing", "linka " + a + " "),
                 ("a token with a space", "linka " + a + " a b"), ("a token with a control byte", b"linka " + a.encode() + b" a\x01b"),
                 ("a token past 256 bytes", "linka " + a + " " + "t" * 257), ("the word in capitals", "LINKA " + a),
                 ("a whole address link where the characters go", "linka " + CLINK + a), ("the characters under the word link", "link " + a),
                 ("the characters under the word linkk", "linkk " + a), ("nine digits under the word linka", "linka " + L_CODE3),
                 ("the characters with no word", a), ("linkabad with no space before what follows", "linkabad" + a),
                 ("linkabad and a space and nothing", "linkabad "), ("linkabad and words with a space", "linkabad a b")]
        refused = []
        for name, line in wrong:
            before = s.log().count(LINE_UNKNOWN)
            ans = one_line(e.data, line)
            wait_for(lambda: s.log().count(LINE_UNKNOWN) > before, 3)
            refused.append((name, ans, s.log().count(LINE_UNKNOWN) - before))
        time.sleep(1.0)
        raw_after = s.page.evaluate("window.__raw")
        log = s.log()
        bad = [f"{name}: answered {ans!r}, its line {n}" for name, ans, n in refused if ans != "" or n != 1]
        leak = address_pieces(log) + address_pieces(frames_out())
        still = s.p.poll() is None
        ok = all(took) and n_raw == len(whole) and not bad and len(raw_after) == n_raw and log.count(LINK_CREDITS) == 3 and log.count(LINK_CREDITS_NOT_WHOLE) == 2 \
            and LINK_TOOK not in log and LINK_KEYED not in log and LINK_NOT_WHOLE not in log and not leak and still
        report("SHL25", ok, f"the five whole lines answered ok and given to the page {took}; {len(wrong)} malformed lines: " + ("each refused with no answer and one log line" if not bad else " | ".join(bad)) +
               f"; the page's messages after them still {len(raw_after)} of {n_raw}; the log's lines (a credits link, one not whole) {(log.count(LINK_CREDITS), log.count(LINK_CREDITS_NOT_WHOLE))}; "
               f"runs of 10 characters of the address in the log and the frames' output: {leak}; the frame goes on {still}")
    finally:
        if s:
            s.close()
        e.close()


# ---- round P149 (program-spec 159; the frame 0.2.24): the number of a held link, and the answer that names it (LK-I19)
LINK_LEFT = "an answer for another link was left: the held one stays (%s)"
LEFT_ANY = "an answer for another link was left"
HOLD_LONG_MS = 60000                              # a hold these cases never reach: the clock drops nothing meanwhile
NEEDS_149 = "(needs a frame of round P149 or later, named by DN_SHELL)"


def link_ns(sh):
    """the numbers of the link messages the page has had (159's "n"), one for each message of window.__raw; None
    where a frame gave none"""
    return sh.page.evaluate("window.__ns || []")


def hold_say(sh, *texts):
    """the hold's page sends its frame each message, in order; TEXTS are JavaScript object texts"""
    sh.page.evaluate("() => { %s return true; }" % " ".join("window.__say(%s);" % t for t in texts))


def hold_more(sh, n):
    """a hello_state from the hold's page: true when the frame answered it with a link message beyond the N the page
    had (the frame still holds a link), false when none came in a second"""
    hold_say(sh, "{shell: 'hello_state'}")
    return bool(wait_for(lambda: sh.page.evaluate("window.__raw.length") > n, 1.0))


def sh43():
    """159 (LK-I19), an answer for an older link. The page is the suite's own and answers nothing by itself; the hold
    is a minute, so the clock drops nothing here. A code's link, then an address link before any answer: the page
    gets both, numbered 1 and 2 (a frame's first link is 1; a link that replaces a held one gets a new number). The
    answer for the first, {"shell":"link_taken","n":1}, sent twice: the address link stays held (a hello_state brings
    it again, with the number 2), the log says once, by the held link's kind alone, that an answer for another link
    was left, and never that the page took a link. Answers that name no link held (a number not given yet, a number
    with a fraction, the number as text, null) leave it too, with no second line. The answer with the number 2 then
    forgets it: the log says the page took a credits link, and a hello_state brings nothing. The log and the frames'
    output have no piece of the code and no run of the address"""
    e = Engine().start()
    s = None
    try:
        s = hold_frame(e.data, HOLD_LONG_MS)
        rc1, _ = link_start(e.data, ["--link", LINK + L_CODE])
        wait_for(lambda: s.page.evaluate("window.__raw.length") >= 1, 5)
        rc2, _ = link_start(e.data, ["--link", CLINK + L_ADDR])
        wait_for(lambda: s.page.evaluate("window.__raw.length") >= 2, 5)
        raw, ns = s.page.evaluate("window.__raw"), link_ns(s)
        given = raw == [CODE_MSG, CREDITS_MSG] and ns == [1, 2]
        hold_say(s, "{shell: 'link_taken', n: 1}", "{shell: 'link_taken', n: 1}")
        left = bool(wait_for(lambda: s.log().count(LINK_LEFT % K_CREDITS) == 1, 3))
        held = hold_more(s, 2)
        hold_say(s, "{shell: 'link_taken', n: 3}", "{shell: 'link_taken', n: 2.5}", "{shell: 'link_taken', n: '2'}", "{shell: 'link_taken', n: null}")
        time.sleep(0.5)
        held2 = hold_more(s, 3)
        raw, ns = s.page.evaluate("window.__raw"), link_ns(s)
        again = raw[2:] == [CREDITS_MSG, CREDITS_MSG] and ns[2:] == [2, 2]
        log = s.log()
        once = log.count(LEFT_ANY) == 1 and "the page took the link" not in log
        hold_say(s, "{shell: 'link_taken', n: 2}")
        took = bool(wait_for(lambda: s.log().count(LINK_PAGE_TOOK % K_CREDITS) == 1, 3))
        gone = not hold_more(s, 4)
        log = s.log()
        lines = (log.count(LEFT_ANY), log.count("the page took the link"), log.count("was dropped after"))
        leak = link_pieces(log, L_CODE) + ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out()))
        still = s.p.poll() is None
        ok = rc1 == 0 and rc2 == 0 and given and left and held and held2 and again and once and took and gone and lines == (1, 1, 0) and not leak and still
        report("SH43", ok, f"a code's link then an address link, no answer between: the starts ended {(rc1, rc2)}, the page got both, numbered {ns[:2]} {given}; the first link's answer, twice: "
               f"the log said once that it was left, by the held link's kind {left}, and a hello_state brought the address link again {held}; four answers that name no link held: still held "
               f"{held2}, the same message with the number 2 each time {again}, one line in all and no taking {once}; the answer with the number 2: the page took a credits link {took} and a "
               f"hello_state brought nothing {gone}; the log's lines (left, taken, dropped) {lines}; of the code or the address in it and the frames' output: {leak or 'nothing'}; "
               f"the frame goes on {still} {NEEDS_149}")
    finally:
        if s:
            s.close()
        e.close()


def sh44():
    """159, the answer with the held link's number forgets it, and the numbers go on. Three links one after the other
    to a frame whose page is the suite's own (a code's link, a keyed one, an address link that is not whole), each
    answered by the suite with the number its message carried: the numbers are 1, 2 and 3; after each answer the log
    says the page took a link of that kind, once, and a hello_state brings nothing. No answer was left, nothing was
    dropped by the clock, and the log and the frames' output have no piece of the code, the invite's text or the
    address"""
    e = Engine().start()
    s = None
    try:
        s = hold_frame(e.data, HOLD_LONG_MS)
        gives = [(K_CODE, LINK + L_CODE, CODE_MSG), (K_KEYED, LINK + L_INVITE, KEYED_MSG), (K_CBAD, CLINK + L_ADDR[:39], CREDITS_BAD_MSG)]
        rows = []
        for i, (kind, address, msg) in enumerate(gives):
            rc, _ = link_start(e.data, ["--link", address])
            wait_for(lambda: s.page.evaluate("window.__raw.length") >= i + 1, 5)
            raw, ns = s.page.evaluate("window.__raw"), link_ns(s)
            got = len(raw) == i + 1 and raw[-1] == msg and len(ns) == i + 1 and ns[-1] == i + 1
            hold_say(s, "{shell: 'link_taken', n: %d}" % (i + 1))
            took = bool(wait_for(lambda: s.log().count(LINK_PAGE_TOOK % kind) == 1, 3))
            gone = not hold_more(s, i + 1)
            rows.append((kind, rc, got, took, gone))
        log = s.log()
        ns = link_ns(s)
        lines = (log.count(LEFT_ANY), log.count("the page took the link"), log.count("was dropped after"))
        leak = link_pieces(log, L_CODE) + ["an invite's run"] * bool(invite_pieces(log) + invite_pieces(frames_out())) + \
            ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out()))
        still = s.p.poll() is None
        bad = [f"{k}: start ended {rc}, the page got it with its number {g}, the log said it was taken {t}, nothing at a later hello_state {a}" for k, rc, g, t, a in rows
               if rc != 0 or not (g and t and a)]
        ok = not bad and ns == [1, 2, 3] and lines == (0, 3, 0) and not leak and still
        report("SH44", ok, "three links, each answered with the number its message carried: " + ("each forgotten at its answer, the log naming its kind" if not bad else " | ".join(bad)) +
               f"; the numbers the page was given {ns}; the log's lines (left, taken, dropped) {lines}; of the code, the invite or the address in it and the frames' output: "
               f"{leak or 'nothing'}; the frame goes on {still} {NEEDS_149}")
    finally:
        if s:
            s.close()
        e.close()


def sh45():
    """159, an answer with no number (a page from before round P149) forgets what is held, as it always did: a code's
    link answered {"shell":"link_taken"}, then an address link answered the same way. After each the log says the page
    took a link of that kind and a hello_state brings nothing; no answer was left; the links were numbered 1 and 2
    all the same. (The other way round, a page of this round on an older frame, is the bridge's: a message with no
    "n" is answered with none; the pages' suite judges it)"""
    e = Engine().start()
    s = None
    try:
        s = hold_frame(e.data, HOLD_LONG_MS)
        gives = [(K_CODE, LINK + L_CODE, CODE_MSG), (K_CREDITS, CLINK + L_ADDR, CREDITS_MSG)]
        rows = []
        for i, (kind, address, msg) in enumerate(gives):
            rc, _ = link_start(e.data, ["--link", address])
            wait_for(lambda: s.page.evaluate("window.__raw.length") >= i + 1, 5)
            raw = s.page.evaluate("window.__raw")
            got = len(raw) == i + 1 and raw[-1] == msg
            hold_say(s, "{shell: 'link_taken'}")
            took = bool(wait_for(lambda: s.log().count(LINK_PAGE_TOOK % kind) == 1, 3))
            gone = not hold_more(s, i + 1)
            rows.append((kind, rc, got, took, gone))
        log = s.log()
        ns = link_ns(s)
        lines = (log.count(LEFT_ANY), log.count("the page took the link"), log.count("was dropped after"))
        leak = link_pieces(log, L_CODE) + ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out()))
        still = s.p.poll() is None
        bad = [f"{k}: start ended {rc}, the page got it {g}, the log said it was taken {t}, nothing at a later hello_state {a}" for k, rc, g, t, a in rows if rc != 0 or not (g and t and a)]
        ok = not bad and ns == [1, 2] and lines == (0, 2, 0) and not leak and still
        report("SH45", ok, "two links, each answered with no number, as an older page answers: " + ("each forgotten at its answer, the log naming its kind" if not bad else " | ".join(bad)) +
               f"; the numbers the page was given {ns}; the log's lines (left, taken, dropped) {lines}; of the code or the address in it and the frames' output: {leak or 'nothing'}; "
               f"the frame goes on {still} {NEEDS_149}")
    finally:
        if s:
            s.close()
        e.close()


TESTS = {"SH1": sh1, "SH2": sh2, "SH3": sh3, "SH4": sh4, "SH5": sh5, "SH7": sh7, "SH8": sh8, "SH9": sh9, "SH14": sh14,
         "SH16": sh16, "SH17": sh17, "SH18": sh18, "SH19": sh19, "SH20": sh20, "SH21": sh21, "SH26": sh26, "SH27": sh27, "SH28": sh28,
         "SH29": sh29, "SH30": sh30, "SH31": sh31, "SH32": sh32, "SH33": sh33, "SH34": sh34, "SH35": sh35, "SH36": sh36,
         "SH37": sh37, "SH38": sh38, "SH39": sh39, "SH40": sh40, "SH41": sh41, "SH42": sh42, "SH43": sh43, "SH44": sh44, "SH45": sh45, "SHL23": shl23, "SHL24": shl24, "SHL25": shl25, "SHL1": shl1, "SHL2": shl2,
         "SHL3": shl3, "SHL4": shl4, "SHL5": shl5, "SHL6": shl6, "SHL7": shl7, "SHL8": shl8, "SHL9": shl9, "SHL10": shl10,
         "SHL11": shl11, "SHL12": shl12, "SHL13": shl13, "SHL14": shl14, "SHL15": shl15, "SHL16": shl16, "SHL17": shl17, "SHL18": shl18, "SHL19": shl19, "SHL20": shl20, "SHL21": shl21, "SHL22": shl22,
         "SB1": sb1, "SB2": sb2, "SB3": sb3, "SB4": sb4, "SB6": sb6}

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].upper() == "SHOTS":
        shots()
        sys.exit(0)
    sys.exit(run(TESTS, sys.argv))
