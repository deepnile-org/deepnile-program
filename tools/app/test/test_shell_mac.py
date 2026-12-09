#!/usr/bin/env python3
"""The window's frame on macOS (docs/program-spec.md 77): section 75's cases as the Mac has them, and the Mac's own,
through the frame's test hook (--test only) and macpage.py's page adapter. Written from tools/app/test/mac_notes.md and
the frame's hook (tools/app/shell/mac/hook.inc), each case ported from test_shell_linux.py where the notes say "as Linux",
its X11 and D-Bus readings replaced by the Mac's (ps, lsof, footprint, lsappinfo, pbpaste and pbcopy, defaults read,
the argument domain on the frame's command line, open -n). Written on the PC (round P104) before its first run.

The frames open on this Mac's own screen: macOS has no virtual screen, and a window off every screen is occluded, so
WebKit stops painting it. The suite is started in the owner's desktop session (mac-prog.sh's "shell" word, under
caffeinate) and he leaves the Mac to it. Every data folder is the suite's own temporary folder, removed at the end; the
owner's settings are never written: double-click behaviour and the program's language only by the argument domain of one
run, the pasteboard kept and put back (SHM2: plain text only, else left untouched); SH21 kills only the frame's own page
process (macOS's responsible process names it), never another program's.

    python3 tools/app/test/test_shell_mac.py [SH1 ...]
DN_SHELL the frame (out/frame/DeepNile), DN_ENGINE the engine (out/engine/dn-engine), DN_APP the lab bundle
(build-app.sh's DeepNile.app: SHM1, SHM3 and SHM-bar's Arabic half need its two localizations), DN_OUT the folder for
the frames' output and the pictures, DN_CLICK_S how long a case waits for one click by hand when macOS refuses the
activation (45 s), DN_NAP_S SH14's hidden minute (60 s).

SH33, SH35 and SH36 are the keyed invite link's (program-spec 140.5 to 140.7; round P143), given through the hook's
word `link`; written on the PC with no Mac at hand and not run. SH29-SH32 (the code's link start) and SH34 (a link that
starts the frame) have no form here: no command line carries a link on the Mac.
SH37, SH39, SH41 and SH42 (round P145, written on the PC and not run) are the Credits place's address link
(program-spec 142), the hold of a link no page took (with the test switch DN_TEST_LINK_HOLD_MS) and the log's line when
the page takes a link, through the same word `link`; they need the frame of round P145 or later (0.1.12). SH38 (an
address link that starts the frame) and SH40 (a link while the installer's window is the first frame) have no form
here: the Mac's frame has no link start and no installer's window.
SH22-SH24 (the window's place) and SHM11-SHM13 (the recovery words' copy, the sheet's PDF and print, save-as and Help's
links) are the rest of M3b (program-spec 141; round P144): written on the PC with no Mac at hand and not run. Their
frames move and size a window on the owner's real screen; SHM11 writes to the general pasteboard (the owner's plain
text kept first and put back); the real save panel opens and is ended through the hook; nothing is written into the
owner's folders. By hand, said by SHM12: the real panel's Save of the PDF and the real print panel.
Not here: SH10 (M4's signed bundle), SH11-SH13 (Windows' snap layouts). SH17-SH19,
SHM9 and SHM10 (the icon in the menu bar, its menu and its flyout; program-spec 139, round P141) were written on the
PC with no Mac at hand and have not run; a frame they start shows its icon in the real menu bar while it runs. By hand, each said by a "BY HAND" line: SH9's red light, SHM-bar's real drag and ⌘-drag, SHL4's
pinch, SHM4's look at the Dock, SHM6's look at night, and SHM8 (said at the end of a whole run, no PASS or FAIL). A case
that needs the window to have the keys asks for one click in it when macOS refuses the activation (macpage.ensure_key).
"""
import http.server
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
# the last build of mac-prog.sh's "build" word, unless named; set before engtest reads DN_ENGINE
os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "out", "engine", "dn-engine"))
os.environ.setdefault("DN_TOOLS", os.path.join(ROOT, "out", "engine"))
# file keys, always: a frame passes its own environment to an engine it starts (SH3, a background start), and only
# "file" keeps such an engine out of the owner's Keychain (os_mac.inc's seal_key)
os.environ["DN_TEST_KEYS"] = "file"
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
sys.path.insert(0, HERE)
from engtest import Chan, Engine, alive, report, run, tempdir, wait_for  # noqa: E402
from macpage import Hook, Page  # noqa: E402

FRAME = os.environ.get("DN_SHELL") or os.path.join(ROOT, "out", "frame", "DeepNile")
ENGINE = os.environ["DN_ENGINE"]
APP = os.environ.get("DN_APP", "")
UI = os.path.join(ROOT, "tools", "app", "ui")
OUT = os.path.abspath(os.environ.get("DN_OUT") or tempdir("dn-mac-shell-"))
os.makedirs(OUT, exist_ok=True)
NAP_S = float(os.environ.get("DN_NAP_S", "60"))
LSREGISTER = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
WEBCONTENT = "com.apple.WebKit.WebContent"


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


def js_ok(page, expr, timeout_ms=5000):
    """wait_js that answers False instead of raising"""
    try:
        return wait_js(page, expr, timeout_ms)
    except TimeoutError:
        return False


def by_hand(case, text):
    print(f"{case} BY HAND: {text}")
    sys.stdout.flush()


# what the title bar's safety did across the run's frames, read at each frame's end (SHM7)
ROUTED = {"frames": 0, "routed": 0, "lines": 0}


class Shell:
    """one frame: the bare program (FRAME), or the lab bundle's (app=DN_APP) for the cases that need its localizations;
    lang gives that run the program's language as System Settings' per-app language would (-AppleLanguages, the
    argument domain of the one process: nothing written)"""
    def __init__(self, data, page="shell/index.html", extra=(), ui=UI, test=True, app=None, lang=None):
        self.data, self.page_path, self.extra, self.ui, self.test, self.app, self.lang = data, page, list(extra), ui, test, app, lang
        self.p = self.hook = self.page = None
        self.counted = False

    def program(self):
        return os.path.join(self.app, "Contents", "MacOS", "DeepNile") if self.app else FRAME

    def args(self):
        scheme = ["--test-scheme", "light"] if self.test and "--test-scheme" not in self.extra else []   # never the owner's look
        langs = ["-AppleLanguages", "(%s)" % self.lang] if self.lang else []
        return [self.program(), "--data", self.data, "--ui", self.ui, "--engine", ENGINE, "--page", self.page_path] \
            + (["--test"] if self.test else []) + scheme + self.extra + langs

    def start(self, connect=True):
        out = open(os.path.join(OUT, "frames.txt"), "a", encoding="utf-8")
        out.write(f"\n== {time.strftime('%H:%M:%S')} {' '.join(self.args()[7:])}{' (the lab bundle)' if self.app else ''}\n")
        out.flush()
        self.p = subprocess.Popen(self.args(), stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        out.close()
        if connect:
            try:
                self.connect()
            except Exception:
                self.close()
                raise
        return self

    def connect(self, wait_page=True, step=0.1):
        self.hook = Hook(self.data, step=step, alive=lambda: self.p is None or self.p.poll() is None)
        self.page = Page(self.hook)
        if wait_page:
            wait_js(self.page, "window.DNE !== undefined", 15000)
        return self

    def win(self):
        return self.hook.window()

    def ground(self):
        return self.hook.ground()

    def log(self):
        d = os.path.join(self.data, "logs")
        out = ""
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if fn.startswith("shell-"):
                with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as f:
                    out += f.read()
        return out

    def count_routed(self):
        if self.counted:
            return
        self.counted = True
        n = 0
        if self.hook:
            try:
                n = int(self.hook.window().get("routed", 0))
            except Exception:
                n = 0
        ROUTED["frames"] += 1
        ROUTED["routed"] += n
        ROUTED["lines"] += 1 if " ROUTED " in self.log() else 0

    def close(self):
        self.count_routed()
        if self.hook:
            self.hook.close()
            self.hook = None
        if self.p and self.p.poll() is None:
            self.p.send_signal(signal.SIGTERM)       # the frame's clean end (a dispatch source: CLOSED, the marker removed)
            try:
                self.p.wait(10)
            except Exception:
                self.p.kill()
                self.p.wait(5)


def up(sh, timeout=10000):
    """the page's engine up and every script of the page run (the hook may run code between two scripts' loads)"""
    wait_js(sh.page, "DNE.state === 'up' && document.readyState === 'complete'", timeout)


def second(data, extra=()):
    """DeepNile started again on the same data folder, by a second process (section 75's lock and socket)"""
    return subprocess.run([FRAME, "--data", data, "--ui", UI, "--engine", ENGINE] + list(extra), timeout=15, capture_output=True)


def quit_engine_of(data):
    try:
        c = Chan(open(os.path.join(data, "run", "channel"), encoding="utf-8").read().strip())
        c.hello(open(os.path.join(data, "run", "token"), encoding="utf-8").read().strip())
        c.call("engine.quit")
        c.close()
        time.sleep(1)
    except Exception:
        pass


def agreed_engine():
    """an engine whose first run is finished (the main page opens on its conversation; problem reports wait for it)"""
    e = Engine().start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    c.call("first.measure")
    c.call("first.finish")
    return e, c


def bg_frame(e, page="shell/index.html", extra=()):
    """a frame started in the background, as at sign-in: its page loaded hidden (its own READY line: the data folder's
    log holds every start's)"""
    s = Shell(e.data, page=page, extra=["--background"] + list(extra))
    n = s.log().count(" READY ")
    s.start()
    wait_for(lambda: s.log().count(" READY ") > n, 15)
    return s


def queued(c, kind):
    return [r for r in c.call("reports.get")["r"]["queued"] if r["kind"] == kind]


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


# ---------------------------------------------------------------- the Mac's own readings

def cmd(args, timeout=15, env=None, data=None):
    try:
        return subprocess.run(args, capture_output=True, text=data is None, timeout=timeout, env=env, input=data)
    except (OSError, subprocess.TimeoutExpired) as ex:
        return subprocess.CompletedProcess(args, 127, "" if data is None else b"", str(ex))


def ps_row(pid, fields):
    """ps's fields of one process, each its own -o (a header after '=' would run to the argument's end), or None"""
    a = ["ps"]
    for f in fields:
        a += ["-o", f + "="]
    r = cmd(a + ["-p", str(pid)])
    return r.stdout.split() if r.returncode == 0 and r.stdout.strip() else None


def lsof_names(pid, fds=None):
    """the files a process holds, as lsof names them (its descriptors fds only, when given)"""
    lsof = "/usr/sbin/lsof" if os.path.exists("/usr/sbin/lsof") else "lsof"
    a = [lsof, "-nP", "-a", "-p", str(pid)] + (["-d", fds] if fds else []) + ["-Fn"]
    return [ln[1:] for ln in cmd(a).stdout.splitlines() if ln.startswith("n")]


def sig_ignored(pid):
    """the process's ignored signals as a mask, and the keyword ps took (BSD's: sigignore, also named ignored)"""
    for kw in ("sigignore", "ignored"):
        r = cmd(["ps", "-o", kw + "=", "-p", str(pid)])
        v = r.stdout.strip()
        if r.returncode == 0 and re.fullmatch(r"(0x)?[0-9a-fA-F]+", v or ""):
            return int(v, 16), kw
    return None, None


def footprint_mb(pid):
    """a process's memory as macOS counts it (footprint's phys_footprint), else ps's resident size"""
    r = cmd(["footprint", str(pid)], 30)
    m = re.search(r"Footprint:\s*([\d.]+)\s*(KB|MB|GB|B)\b", r.stdout + r.stderr)
    if m:
        v = float(m.group(1)) * {"B": 1 / 1048576, "KB": 1 / 1024, "MB": 1, "GB": 1024}[m.group(2)]
        return round(v, 1), "footprint"
    row = ps_row(pid, ["rss"])
    if row and row[0].isdigit():
        return round(int(row[0]) / 1024, 1), "ps rss"
    return None, None


def web_contents():
    """this user's WebKit page processes: launchd's children, not the frame's (77), so the frame's are the new ones"""
    out = cmd(["ps", "-x", "-o", "pid=", "-o", "command="]).stdout
    return {int(ln.split(None, 1)[0]) for ln in out.splitlines() if WEBCONTENT in ln and ln.split(None, 1)[0].isdigit()}


_RESP = []


def responsible_pid(pid):
    """the process macOS holds responsible for pid (for an XPC service such as WebKit's page process, the app it
    serves: the one its permission prompts name), by libsystem's own call, read only; None where it is not there"""
    if not _RESP:
        try:
            import ctypes
            f = ctypes.CDLL("/usr/lib/libSystem.B.dylib").responsibility_get_pid_responsible_for_pid
            f.restype, f.argtypes = ctypes.c_int, [ctypes.c_int]
            _RESP.append(f)
        except (OSError, AttributeError):
            _RESP.append(None)
    r = _RESP[0](pid) if _RESP[0] else -1
    return r if r > 0 else None


def own_web(frame_pid, before):
    """the frame's own page processes: new since before and, where macOS names one, the frame responsible for them, so
    that a Safari tab opened meanwhile is never counted, and never killed (SH21). (pids, how they were told apart)"""
    new = sorted(web_contents() - before)
    resp = {p: responsible_pid(p) for p in new}
    # P104: a frame outside an app bundle, started by a test, answers to the process that started its chain (macOS
    # passes responsibility down to children), and its page processes name that one, not the frame: either is the
    # frame's; launchd (1) never counts
    up_ = responsible_pid(frame_pid)
    mine = {frame_pid} | ({up_} if up_ and up_ > 1 else set())
    seen = sorted({v for v in resp.values() if v is not None})
    if seen:
        return [p for p in new if resp[p] in mine], (f"new, and macOS holds the frame or the process it answers to "
                                                      f"responsible (the frame {frame_pid}, answering to {up_}; the new "
                                                      f"pages' {seen})")
    return new, "new since the frame started (macOS named no responsible process)"


def defaults_int(*args):
    r = cmd(["defaults", "read"] + list(args))
    v = r.stdout.strip()
    return int(v) if r.returncode == 0 and re.fullmatch(r"-?\d+", v) else None


def own_languages():
    """the program's own AppleLanguages in its persistent domain (what System Settings' per-app language holds), read
    only: the frame under --test never writes it (77, P92), and it logs its "would be" line only when it differs"""
    r = cmd(["defaults", "read", "org.deepnile.app", "AppleLanguages"])
    if r.returncode != 0:
        return None
    return re.findall(r"[A-Za-z][A-Za-z-]*", r.stdout)


RTL_LANGS = ("ar", "he", "iw", "fa", "ur", "yi", "ps", "ckb", "sd", "ug", "dv")


def session_side():
    """the side macOS puts every program's lights on for this session (program-spec 109.5: the title bar follows the
    session's own language, not the program's): right for a right-to-left first language in the global AppleLanguages
    (read only), else left. (side, the language read)"""
    r = cmd(["defaults", "read", "-g", "AppleLanguages"])
    langs = re.findall(r"[A-Za-z][A-Za-z-]*", r.stdout) if r.returncode == 0 else []
    first = langs[0] if langs else ""
    rtl = first.split("-")[0].lower() in RTL_LANGS
    return ("right" if rtl else "left"), (first or "unknown")


def ls_type(pid):
    """the application type LaunchServices holds for a process (lsappinfo): Foreground (a regular app, its Dock icon),
    UIElement (an accessory) or BackgroundOnly"""
    m = re.search(r"pid\s*=\s*%d\b[^\n]*?type\s*=\s*\"?([A-Za-z]+)" % pid, cmd(["lsappinfo", "list"], 15).stdout)
    return m.group(1) if m else None


PB_ENV = dict(os.environ, LANG="en_US.UTF-8", LC_ALL="en_US.UTF-8")   # pbcopy and pbpaste take the locale's encoding


def pb_read():
    return cmd(["pbpaste"], env=PB_ENV, data=b"").stdout or b""


def pb_write(b):
    return cmd(["pbcopy"], env=PB_ENV, data=b).returncode == 0


def pb_kinds():
    """the pasteboard's kinds as AppleScript names them (osascript's own clipboard info: no other program asked), or
    None when it cannot be read"""
    r = cmd(["osascript", "-e", "clipboard info"])
    if r.returncode != 0:
        return None
    return re.findall(r"(«class [^»]+»|[A-Za-z][A-Za-z ]*?), \d+", r.stdout)


def pb_clear():
    """the pasteboard emptied, as it was before a check that found it empty (AppKit's own call, through osascript)"""
    js = "ObjC.import('AppKit'); $.NSPasteboard.generalPasteboard.clearContents; 'ok'"
    return cmd(["osascript", "-l", "JavaScript", "-e", js]).returncode == 0


# the kinds a plain text has on the pasteboard: pbpaste reads it whole and pbcopy writes it back the same; anything else
# (a styled text, a picture, a file) would come back changed, so the check leaves such a pasteboard untouched
PLAIN = {"«class utf8»", "«class ut16»", "string", "Unicode text", "international text"}


def unregister(app):
    """LaunchServices' record of the lab bundle, made by open, taken out again (that bundle's path only)"""
    if app and os.path.exists(LSREGISTER):
        cmd([LSREGISTER, "-u", app], 30)


# ---------------------------------------------------------------- section 75's cases

def sh1():
    """the page cannot speak to the engine without the frame: it holds no token, and its own hello is refused through
    chrome.webview (bridge.js's object), through webkit.messageHandlers.dn under it, and by DNE.call alike"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        r = s.page.evaluate("""() => new Promise(res => { chrome.webview.addEventListener('message', function f(ev) {
              if (ev.data && ev.data.re === 777) { chrome.webview.removeEventListener('message', f); res(ev.data); } });
              chrome.webview.postMessage({id: 777, op: 'hello', a: {token: 'guess', majors: [1]}}); })""")
        r2 = s.page.evaluate("""() => new Promise(res => { chrome.webview.addEventListener('message', function f(ev) {
              if (ev.data && ev.data.re === 778) { chrome.webview.removeEventListener('message', f); res(ev.data); } });
              window.webkit.messageHandlers.dn.postMessage(JSON.stringify({id: 778, op: 'hello', a: {token: 'guess', majors: [1]}})); })""")
        r3 = s.page.evaluate("DNE.call('hello', {token: 'guess', majors: [1]}).then(m => m.err ? m.err.code : 'ok')")
        ok_call = s.page.evaluate("DNE.call('state.get').then(m => m.ok)")
        bridge = s.page.evaluate("typeof chrome.webview.hostObjects === 'undefined' && !!(window.webkit && window.webkit.messageHandlers.dn)")
        ok = r["ok"] is False and r["err"]["code"] == "bad_request" and r2["ok"] is False and r2["err"]["code"] == "bad_request" \
            and r3 == "bad_request" and ok_call and bridge
        report("SH1", ok, f"the page's own hello: {r['err']['code']} by chrome.webview, {r2['err']['code']} by webkit.messageHandlers.dn, "
                          f"{r3} by DNE.call; chrome.webview is bridge.js's object over the handler {bridge}; its requests go only through "
                          f"the frame: state.get ok {ok_call}")
    finally:
        s.close()
        e.close()


def sh2():
    """no token in anything the page holds or receives (its messages, its HTML, local and session storage, both empty),
    nor in the frame's log, command line or environment (ps eww); the web view keeps nothing but the content filter"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        got = s.page.evaluate("""async () => { const seen = []; const f = ev => seen.push(JSON.stringify(ev.data));
              chrome.webview.addEventListener('message', f);
              for (const op of ['state.get', 'prefs.get', 'legal.get', 'log.tail', 'diag.make'])
                  await DNE.call(op, op === 'log.tail' ? {lines: 500} : {});
              chrome.webview.removeEventListener('message', f);
              let store = '';
              for (const st of [localStorage, sessionStorage]) for (let i = 0; i < st.length; i++) store += st.key(i) + st.getItem(st.key(i));
              return {seen: seen.join('\\n'), html: document.documentElement.outerHTML, store: store,
                      local: localStorage.length, session: sessionStorage.length}; }""")
        tok = e.token
        local, session = got.pop("local"), got.pop("session")
        got["frame log"] = s.log()
        ps = cmd(["ps", "eww", "-o", "command=", "-p", str(s.p.pid)])
        got["frame command line and environment"] = ps.stdout
        where = [k for k, v in got.items() if tok in v]
        wv = os.path.join(e.data, "webview")
        kept = sorted(os.listdir(wv)) if os.path.isdir(wv) else []
        read = ps.returncode == 0 and "--data" in ps.stdout
        ok = not where and len(got["seen"]) > 200 and local == 0 and session == 0 and read and kept == ["filters"]
        report("SH2", ok, f"{got['seen'].count(chr(10)) + 1} messages, the page's HTML and storage (local {local}, session {session} items), "
                          f"the frame's log, command line and environment (ps eww: {read}) searched for the token: found in {where or 'none'}; "
                          f"the web view's folder holds {kept}")
    finally:
        s.close()
        e.close()


def sh3():
    """with no engine the page shows F01; "Start it" brings the engine up and the page to up; MC-I6: that engine has no
    terminal (ps tt ??), a session of its own (its pgid its pid, s in its stat), none of the frame's files (no shell.lock,
    no shell.sock; stdin, stdout and stderr on /dev/null) and SIGTERM not ignored (ps's mask, and a SIGTERM ends it)"""
    e = Engine()            # not started: the frame starts it
    s = None
    try:
        os.makedirs(e.data, exist_ok=True)
        s = Shell(e.data).start()
        wait_js(s.page, "!document.getElementById('down').hidden")
        text = s.page.evaluate("document.querySelector('#down b').textContent")
        s.page.click("#start")
        up(s, 20000)
        m = re.findall(r"started by the page's request, pid (\d+)", s.log())
        ok, notes = "isn't running" in text and bool(m), [f"the page said: '{text}'; after 'Start it' the frame started the engine: {bool(m)}"]
        if m:
            pid = int(m[-1])
            row = ps_row(pid, ["pid", "pgid", "tt", "stat"]) or []
            try:
                own = len(row) >= 4 and row[2] == "??" and int(row[1]) == pid and "s" in row[3]
            except ValueError:
                own = False
            held = [os.path.basename(n) for n in lsof_names(pid) if n.endswith(("shell.lock", "shell.sock", "shell-test.sock"))]
            std = lsof_names(pid, "0,1,2")
            null = len(std) == 3 and all(n == "/dev/null" for n in std)
            mask, kw = sig_ignored(pid)
            term_ignored = None if mask is None else bool((mask >> (signal.SIGTERM - 1)) & 1)
            os.kill(pid, signal.SIGTERM)          # the fallback the notes name, and the end of this engine either way
            ended = bool(wait_for(lambda: not alive(pid), 10))
            ok &= own and not held and null and term_ignored is not True and ended
            notes.append(f"ps (pid pgid tt stat): {row}: no terminal, its own session {own}; the frame's files it holds {held or 'none'}; "
                         f"stdin, stdout, stderr {std} ({null}); SIGTERM ignored by ps -o {kw}: {term_ignored}; a SIGTERM ended it {ended}")
        report("SH3", ok, "; ".join(notes))
    finally:
        if s:
            s.close()
        quit_engine_of(e.data)
        e.close()


def sh4():
    """language and direction switch live and are kept in the engine; the lights stay where macOS put them (109.5: on
    the side of the Mac's own language, at every start; SHM1)"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        side0 = s.win()["lights_side"]
        s.page.click("#lang button[data-v=ar]")
        wait_js(s.page, "document.documentElement.dir === 'rtl'", 3000)
        words = s.page.evaluate("document.querySelector('[data-t=\"pc.t\"]').textContent")
        time.sleep(0.3)
        side_ar = s.win()["lights_side"]
        c = e.chan()
        kept = c.call("prefs.get")["r"]["language"]
        s.page.click("#theme button[data-v=dark]")
        th = s.page.evaluate("document.documentElement.getAttribute('data-theme')")
        time.sleep(0.3)
        kept_th = c.call("prefs.get")["r"]["theme"]
        c.close()
        s.page.click("#lang button[data-v=en]")
        back = wait_js(s.page, "document.documentElement.dir === 'ltr'", 3000)
        ok = words == "هذا الجهاز" and kept == "ar" and th == "dark" and kept_th == "dark" and bool(back) and side_ar == side0
        report("SH4", ok, f"Arabic: right to left, '{words}', kept by the engine: {kept}; night: {th}, kept: {kept_th}; "
                          f"back to English, left to right; "
                          f"the lights at the {side0}, still at the {side_ar} in Arabic (109.5: the Mac's own language's side, SHM1)")
    finally:
        s.close()
        e.close()


def sh5():
    """after focus, the hook's Tab (key code 48) walks the page; the Mac's own rule decides what it reaches: with Keyboard
    navigation on (AppleKeyboardUIMode 2 or 3) every control shown, with it off text fields and links only (said, not a
    failure: the owner's setting)"""
    e, c = agreed_engine()
    c.close()
    s = Shell(e.data, page="main/index.html").start()
    try:
        up(s)
        mode = defaults_int("-g", "AppleKeyboardUIMode")
        full = mode in (2, 3)
        if not s.page.ensure_key("SH5"):
            report("SH5", False, "the window never got the keys (macOS refused the activation and no click came): Tab not walked")
            return
        s.page.wait_for_timeout(300)
        sel = "button:not([disabled]), textarea:not([disabled]), input:not([disabled]):not([type=hidden]), select:not([disabled]), a[href]" if full \
            else "textarea:not([disabled]), input:not([disabled]):not([type=hidden]), a[href]"
        listing = f"[...document.querySelectorAll({json.dumps(sel)})].filter(b => b.getClientRects().length)"
        want = s.page.evaluate(f"{listing}.length")
        seen = set()
        for _ in range(want * 2 + 5):
            s.page.keyboard.press("Tab")
            k = s.page.evaluate(f"(() => {{ const l = {listing}; return l.indexOf(document.activeElement); }})()")
            if k >= 0:
                seen.add(k)
        how = (f"Keyboard navigation on (AppleKeyboardUIMode {mode})" if full else
               f"Keyboard navigation off (AppleKeyboardUIMode {mode}): Tab reaches text fields and links only, the owner's setting; "
               f"the buttons' walk wants it on")
        report("SH5", want > 0 and len(seen) >= want,
               f"{how}; Tab reached {len(seen)} of the {want} shown (the window got the keys by {s.page.keyed})")
    finally:
        s.close()
        e.close()


def shown_ms(log):
    m = re.findall(r" SHOWN (\d+) ms", log)
    return int(m[-1]) if m else None


def sh6():
    """measured on the Mac for the first time: a warm start (the data folder there, the last frame ended) to the SHOWN
    line under a second, ten runs"""
    e = Engine().start()
    try:
        s = Shell(e.data).start(connect=False)
        wait_for(lambda: " SHOWN " in s.log(), 15)
        cold = shown_ms(s.log())
        s.close()
        times, mine = [], []
        for _ in range(10):
            n = s.log().count(" SHOWN ")
            t0 = time.time()
            s2 = Shell(e.data).start(connect=False)
            seen = wait_for(lambda: s2.log().count(" SHOWN ") > n, 15)
            mine.append(int((time.time() - t0) * 1000) if seen else -1)
            times.append(shown_ms(s2.log()) if seen else None)
            s2.close()
        ok = len(times) == 10 and all(t is not None and t < 1000 for t in times)
        report("SH6", ok, f"ten warm starts: {times} ms from the frame's start to its page loaded (its SHOWN line); by the suite's clock, "
                          f"its start of the process to the line seen: {mine} ms; the first open of a new data folder {cold} ms "
                          f"(a timing check: it counts only after ten passes)")
    finally:
        e.close()


def sh7():
    """a new window, a navigation and a fetch to another address are refused; the page stays at deepnile://app/; the log
    has both refusals; the suite's loopback server sees no request"""
    e = Engine().start()
    s = Shell(e.data).start()
    srv = Catch()
    try:
        up(s)
        u = f"http://127.0.0.1:{srv.port}"
        before = s.log().count("REFUSED")
        s.page.evaluate(f"() => {{ window.open('{u}/window', '_blank'); return true; }}")   # a window object is not JSON
        s.page.evaluate("() => { window.open('data:text/html,a new window', '_blank'); return true; }")
        time.sleep(0.6)
        how = "window.open"
        if "a new window" not in s.log():
            # WebKit drops a window.open made without the user's gesture before it asks the frame; a press on a link with
            # a target is one (the hook's press is a real NSEvent)
            how = "a press on a link with target=_blank (WebKit's own blocker took window.open)"
            s.page.evaluate(f"""() => {{ const a = document.createElement('a'); a.id = 'sh7-a'; a.href = '{u}/link'; a.target = '_blank';
                a.textContent = 'a link';
                a.style.cssText = 'position:fixed;left:240px;top:320px;padding:24px;z-index:99999;background:#fff;color:#000';
                document.body.append(a); return true; }}""")
            s.page.press_on("#sh7-a")
            if not wait_for(lambda: "a new window" in s.log(), 2) and s.page.ensure_key("SH7"):
                s.page.press_on("#sh7-a")
        s.page.evaluate(f"setTimeout(() => {{ location.href = '{u}/navigation'; }}, 10)")
        time.sleep(1.0)
        url = s.page.url
        fetched = s.page.evaluate(f"fetch('{u}/fetch').then(() => 'reached', e => 'refused')")
        time.sleep(0.5)
        log = s.log()
        n = log.count("REFUSED") - before
        ok = url.startswith("deepnile://app/") and fetched == "refused" and "a new window" in log and "a navigation away" in log and not srv.hits
        said = [ln.split(" ", 1)[1] for ln in log.splitlines() if " REFUSED " in ln]
        report("SH7", ok, f"after a new window ({how}) and a navigation to another address the page is still {url}; a fetch: {fetched}; "
                          f"the frame refused {n} things ({said[-3:]}); the loopback server saw {srv.hits or 'nothing'}")
    finally:
        srv.close()
        s.close()
        e.close()


def sh8():
    """a second process ends 0 within 5 s and the first window comes back (its OPENED line: the window was away first,
    minimized, since OPENED measures a window that was not on the screen); a second --background start ends at once"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        s.page.click("#w-min")
        mini = wait_for(lambda: s.win()["minimized"], 5)
        n0 = s.log().count(" OPENED ")
        t0 = time.time()
        p2 = second(e.data)
        took = time.time() - t0
        back = wait_for(lambda: s.win()["visible"] and not s.win()["minimized"], 5)
        opened = wait_for(lambda: s.log().count(" OPENED ") > n0, 5)
        w8 = s.win()                              # P104: the window on the screen (what OPENED waits for), a request waiting
        seen = f"on the screen {w8.get('on_screen')}, a request still waiting {w8.get('open_asked')}"
        still = s.p.poll() is None
        t1 = time.time()
        p3 = second(e.data, ["--background"])
        took3 = time.time() - t1
        log = s.log()
        ok = bool(mini) and p2.returncode == 0 and took < 5 and still and "a second start brought the first window forward" in log and bool(back) \
            and bool(opened) and p3.returncode == 0 and took3 < 2 and "a second start in the background" in log and s.win()["visible"]
        report("SH8", ok, f"minimized {bool(mini)}; the second start ended {p2.returncode} in {took:.2f} s, the window back {bool(back)}, "
                          f"its OPENED line {bool(opened)} ({seen}); "
                          f"the first frame still running {still}; a second --background start ended {p3.returncode} in {took3:.2f} s")
    finally:
        s.close()
        e.close()


def sh9():
    """the Mac keeps its own title bar: the window titled, full size, its title bar transparent, its title hidden, the
    lights there; with frame.js's change the page's .f-win is hidden; the page's messages maximize (zoomed), restore,
    minimize and close (exit 0, the engine goes on)"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        w = s.win()
        fr = w["frame"]
        frame_ok = fr["titled"] and fr["full_size"] and fr["transparent"] and fr["title_hidden"] and w["lights"] is not None
        whole = w["view_w"] == w["w"] and w["view_h"] == w["h"]
        nav_hidden = js_ok(s.page, "document.querySelector('.f-win').hidden === true", 3000)
        s.page.click("#w-max")
        zoomed = wait_for(lambda: s.win()["maximized"], 3)
        s.page.click("#w-max")
        restored = wait_for(lambda: not s.win()["maximized"], 3)
        s.page.click("#w-min")
        mini = wait_for(lambda: s.win()["minimized"], 3)
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'window', do: 'restore'}); return true; }")
        back = wait_for(lambda: not s.win()["minimized"] and s.win()["visible"], 3)
        try:
            s.page.click("#w-close")
        except Exception:
            pass                                  # the frame may end before it answers
        code = s.p.wait(10)
        closed = "CLOSED the window closed; the engine goes on" in s.log()
        eng = e.p.poll() is None
        ok = frame_ok and whole and nav_hidden and bool(zoomed) and bool(restored) and bool(mini) and bool(back) and code == 0 and closed and eng
        report("SH9", ok, f"the window: {fr}, the lights {w['lights']}; the view {w['view_w']}x{w['view_h']} of the window {w['w']}x{w['h']}; "
                          f"the page's .f-win hidden {nav_hidden}; maximize {bool(zoomed)}, restore {bool(restored)}, minimize {bool(mini)}, "
                          f"back {bool(back)}; "
                          f"close: exit {code}, logged {closed}, the engine goes on {eng}")
        by_hand("SH9", "the red light, once: it closes the window, the frame ends 0 and the engine goes on")
    finally:
        s.close()
        e.close()


def sh14():
    """--background: the window not visible, the app an accessory, the READY line, the page loaded; after a minute hidden
    (App Nap in effect) a second start shows it, its OPENED line within 300 ms of its request"""
    e = Engine().start()
    s = bg_frame(e)
    try:
        w = s.win()
        hidden = not w["visible"] and w["hidden"]
        loaded = s.page.evaluate("document.readyState === 'complete' && window.DNE !== undefined")
        time.sleep(NAP_S)                          # nothing asked of the frame meanwhile: App Nap may take it
        n0 = s.log().count(" OPENED ")
        p2 = second(e.data)
        shown = wait_for(lambda: s.win()["visible"], 5)
        wait_for(lambda: s.log().count(" OPENED ") > n0, 5)
        w14 = s.win()                             # P104: as SH8's
        seen = f"on the screen {w14.get('on_screen')}, a request still waiting {w14.get('open_asked')}"
        ms = [int(x) for x in re.findall(r" OPENED (\d+) ms", s.log())]
        ok = hidden and w["policy"] == "accessory" and loaded and p2.returncode == 0 and bool(shown) and bool(ms) and ms[-1] < 300
        report("SH14", ok, f"in the background: visible {w['visible']}, the policy {w['policy']}, the page loaded {loaded}; after {NAP_S:.0f} s "
                           f"hidden a second start ended {p2.returncode}, the window shown {bool(shown)} {ms[-1] if ms else '?'} ms after its "
                           f"request ({seen}; a timing check: it counts only after ten passes)")
    finally:
        s.close()
        e.close()


def sh15():
    """measured and logged: the hidden frame's memory beside the shown figure (footprint, else ps's resident size), and
    its page's process; there is no suspension to compare (77)"""
    e = Engine().start()
    before = web_contents()
    s = bg_frame(e)
    try:
        time.sleep(10)
        mine, _ = own_web(s.p.pid, before)
        hid, how = footprint_mb(s.p.pid)
        hid_web = [footprint_mb(p)[0] for p in mine]
        second(e.data)
        wait_for(lambda: s.win()["visible"], 5)
        up(s)
        time.sleep(3)
        shown, _ = footprint_mb(s.p.pid)
        shown_web = [footprint_mb(p)[0] for p in mine]
        report("SH15", hid is not None and shown is not None,
               f"the frame hidden {hid} MB, shown {shown} MB ({how}); its page's process{'es' if len(mine) != 1 else ''} "
               f"hidden {hid_web} MB, shown {shown_web} MB "
               f"(measured and logged; WebView2's suspension has no WKWebView equal)")
    finally:
        s.close()
        e.close()


def sh16():
    """in the background the page's close hides the window: not visible, an accessory again; the frame and the engine go
    on"""
    e = Engine().start()
    s = bg_frame(e)
    try:
        second(e.data)
        wait_for(lambda: s.win()["visible"], 5)
        up(s)
        s.page.click("#w-close")
        hid = wait_for(lambda: not s.win()["visible"], 3)
        time.sleep(0.5)
        w = s.win()
        alive_ = s.p.poll() is None and e.p.poll() is None
        st = s.page.evaluate("DNE.state")
        ok = bool(hid) and w["hidden"] and w["policy"] == "accessory" and alive_ and st == "up" and " HIDDEN " in s.log()
        report("SH16", ok, f"the close hid the window: {bool(hid)} (hidden {w['hidden']}, the policy {w['policy']}); the frame and the engine "
                           f"go on: {alive_}; the page's engine: {st}")
    finally:
        s.close()
        e.close()


def sh20():
    """problems-spec 2: a frame killed (kill -9) is noted at its next start (the NOTE line, frame.unclean sent to the
    engine); a clean end (SIGTERM) leaves no note"""
    e, c = agreed_engine()
    s = s2 = s3 = None
    try:
        s = Shell(e.data).start()
        up(s)
        s.hook.close()
        s.hook = None
        s.p.kill()
        s.p.wait(5)
        s2 = Shell(e.data).start()
        up(s2)
        first = wait_for(lambda: queued(c, "frame.unclean"), 10)
        noted = "NOTE the last run of the frame did not end cleanly" in s2.log()
        s2.close()
        n_note = s2.log().count(" NOTE ")
        s3 = Shell(e.data).start()
        up(s3)
        time.sleep(1.0)
        after = queued(c, "frame.unclean")
        clean = s3.log().count(" NOTE ") == n_note
        one = len(after) == 1 and after[0]["n"] == 1 and after[0]["part"] == "frame" and after[0]["code"] == "start"
        ok = bool(first) and noted and clean and one
        report("SH20", ok, f"after a kill: the NOTE line {noted}, {[(r['kind'], r['n']) for r in first or []]}; "
                           f"after a clean end (SIGTERM) and a start: "
                           f"no new NOTE {clean}, {[(r['kind'], r['n']) for r in after]}")
    finally:
        for x in (s3, s2, s):
            if x:
                x.close()
        c.close()
        e.close()


def sh21():
    """problems-spec 2: the page's process lost (WebKit's page processes are launchd's children: the new one since the
    frame started, killed with -9): the WEBVIEW line, frame.webview (code 1) noted, the page back"""
    e, c = agreed_engine()
    before = web_contents()
    s = Shell(e.data).start()
    try:
        up(s)
        procs, how = own_web(s.p.pid, before)
        if len(procs) != 1 and how.startswith("new since"):
            # without macOS's word on whose they are, only one new process is surely the frame's: another program's
            # page is never killed
            report("SH21", False, f"not run: {len(procs)} new WebKit page processes while the frame started and macOS named no responsible "
                                  f"process, so the frame's own is not known (another program's page may be among them)")
            return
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
        line = "WEBVIEW the page's process ended" in s.log()
        ok = bool(procs) and bool(noted) and r.get("part") == "frame" and r.get("code") == "1" and back and line
        report("SH21", ok, f"the frame's page processes killed: {len(procs)} ({how}); the WEBVIEW line {line}; noted: "
                           f"{[(x['kind'], x['code']) for x in noted or []]}; the page back and talking to the engine: {back}")
    finally:
        s.close()
        c.close()
        e.close()


# ---------------------------------------------------------------- P84b: the window at a computer's question (95.5)

PAIR_LINE = "the window opened for a computer's question"


def pol_note(w):
    """the activation policy at an opening: a --test frame stays an accessory (dn_shell.mm's show_window turns regular only
    without --test), so 'regular' cannot be seen through the hook: said, not counted (SHM4 reads it without --test)"""
    why = "" if w["policy"] == "regular" else " (a --test frame stays an accessory: regular is not seen through the hook)"
    return f"the policy {w['policy']}{why}"


def sh26():
    """95.5 (decision 267 (2)), as Windows' and Linux's SH26: the frame watches the pairing by its own device.pair.get (id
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

    def shown(sh):                                 # on the screen: visible, not minimized, not hidden
        w = sh.win()
        return w["visible"] and not w["minimized"] and not w["hidden"]

    def away(sh):
        return not sh.win()["visible"]

    def second_start(sh):                          # DeepNile opened again: the first frame shows its window
        second(sh.data)

    try:
        s = Shell(e.data, extra=["--background"]).start()
        wait_for(lambda: " READY " in s.log(), 15)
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
        pol = pol_note(s.win())
        s.page.click("#w-close")
        rehid = wait_for(lambda: away(s), 5)
        c.wait_event(lambda x: False, 0.2)
        before2 = states(c, sub).count("confirm")    # 1: closed again before the second confirm came
        second2 = pump(c, lambda: states(c, sub).count("confirm") >= 2)
        time.sleep(1.0)
        b = bool(opened) and bool(logged) and bool(rehid) and before2 == 1 and second2 and away(s) and lines() == 1
        ok &= b and end(sub)
        notes.append(f"confirm while hidden: shown {bool(opened)} ({pol}), the line {bool(logged)}; "
                     f"closed again before the second confirm {before2 == 1}; "
                     f"the second came {second2}: shown {not away(s)}, the lines {lines()}")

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
        wait_for(lambda: " READY " in s2.log(), 15)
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
    """95.5 (added 3 Dec 11:50), as Windows' and Linux's SH27. (a) A frame on a fresh data folder, the terms not agreed:
    its get refused and logged once; the page agrees (its own legal.agree, which the frame follows to its answer) and the
    get is asked at once, not 30 s later; a pairing then reaches confirm with the window closed: it opens once. (b) The
    frame's own ids are its own: page messages with ids 999999990 and above (999999994 among them) are answered
    bad_request by the frame and never reach the engine (their prefs.set leaves the engine's language as it was; the
    engine's log never shows the id); 999999989 still does. (c) The terms agreed by another client (no legal.agree of the
    page's to follow): the refused get is asked again every 30 s, refused again with no second line, and answered at the
    next"""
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
        return w["visible"] and not w["minimized"] and not w["hidden"]

    def away(sh):
        return not sh.win()["visible"]

    logs = ""
    try:
        # (a) the page agrees: the refused get asked at once
        e, _ = engine("normal")                    # the fake node's engine, a fresh data folder, the terms not agreed
        c = e.chan()
        s = Shell(e.data, extra=["--background"]).start()
        wait_for(lambda: " READY " in s.log(), 15)
        t_ref = when(s, REFUSED_LINE, 20)
        second(s.data)                             # shown a moment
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
        pol = pol_note(s.win()) if opened else ""
        conf = pump(c, lambda: "confirm" in states(c, sub))
        time.sleep(1.0)
        n_open, n_ref = s.log().count(PAIR_LINE), s.log().count(REFUSED_LINE)
        a = agreed is True and at_once and bool(rehid) and owner and bool(node) and new_ok and bool(opened) and conf and n_open == 1 and n_ref == 1
        ok &= a
        notes.append(f"(a) refused and logged {n_ref}; the page agreed {agreed}: asked again at once {at_once} "
                     f"({(t_set - t_agreed) if t_set else -1:.1f} s after the agreement); closed {bool(rehid)}; confirm {conf}: "
                     f"shown {bool(opened)} ({pol}), the line {n_open}")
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


# ---------------------------------------------------------------- section 75's Linux cases, on the Mac

def shl2():
    """the ground before the page paints, from --test-scheme (it stands in for the system's appearance): the window's
    and the view's #0E1116 at night, #FFFFFF by day, the page's prefers-color-scheme with it; the page's Night sets
    the window's ground to night"""
    e = Engine().start()
    out, ok = [], True
    try:
        for scheme, want in (("dark", "#0E1116"), ("light", "#FFFFFF")):
            s = Shell(e.data, extra=["--test-scheme", scheme]).start()
            try:
                up(s)
                g = s.ground()
                mm = s.page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches")
                look = "night" if scheme == "dark" else "day"
                good = g["window_colour"] == want and g["view"] == want and g["window"] == look and mm == (scheme == "dark")
                ok &= good
                out.append(f"{scheme}: the window {g['window_colour']} ({g['window']}), the view {g['view']}, "
                           f"the page's prefers-color-scheme dark {mm}")
                if scheme == "light":
                    s.page.click("#theme button[data-v=dark]")
                    night = wait_for(lambda: s.ground()["window"] == "night" and s.ground()["window_colour"] == "#0E1116", 3)
                    s.page.click("#theme button[data-v=system]")
                    day = wait_for(lambda: s.ground()["window"] == "day" and s.ground()["view"] == "#FFFFFF", 3)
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
    """MC-I1 and P-I4: the scheme serves only regular files inside ui/ (".." and "%2e%2e" never reach it: the URL parser
    removes them, the selftest's every form); through loads with the log's line: a link in a copy of ui/ that leads out
    and a folder REFUSED, a missing file MISSING; a page with no CSP of its own reaches no server by fetch, image, script,
    socket, frame, navigation or window, and WebRTC is not in it"""
    base = tempdir("dn-mac-ui-")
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
        s.connect(wait_page=False)
        wait_js(s.page, "window.NOCSP === 1", 15000)
        probe = """async (path) => { const u = 'deepnile://app/' + path; let f;
            try { const r = await fetch(u); f = r.status + ' ' + (r.headers.get('content-type') || ''); } catch (x) { f = 'refused'; }
            const el = await new Promise(res => { const js = path.endsWith('.js'), e = document.createElement(js ? 'script' : 'img');
                e.onload = () => res('loaded'); e.onerror = () => res('error'); setTimeout(() => res('no answer'), 3000);
                e.src = u; (js ? document.head : document.body).append(e); });
            return f + ' / ' + el; }"""
        cases = [("t/nocsp.js", "loaded", None), ("t/out.txt", "error", "REFUSED a page file outside ui/"),
                 ("main", "error", "REFUSED a page file outside ui/"), ("t/dir", "error", "REFUSED a page file outside ui/"),
                 ("t/none.txt", "error", "MISSING t/none.txt")]
        got = []
        for path, want_el, want_line in cases:
            n = s.log().count(want_line) if want_line else 0
            r = s.page.evaluate(f"({probe})({json.dumps(path)})")
            line_ok = want_line is None or bool(wait_for(lambda: s.log().count(want_line) > n, 2))
            good = r.endswith(want_el) and line_ok and (want_line is None or not r.startswith("200"))
            ok &= good
            got.append(f"{path}: {r}{'' if want_line is None else ', ' + want_line.split(' ', 1)[0] + ' ' + str(line_ok)}")
        out.append("the scheme: " + "; ".join(got))
        u = f"http://127.0.0.1:{srv.port}"
        res = s.page.evaluate(f"""async () => {{
            const r = {{}};
            r.fetch = await fetch('{u}/fetch').then(() => 'reached', () => 'refused');
            r.file = await fetch('file:///etc/hosts').then(() => 'reached', () => 'refused');
            r.img = await new Promise(res => {{ const i = new Image(); i.onload = () => res('reached'); i.onerror = () => res('refused');
                i.src = '{u}/img'; }});
            r.script = await new Promise(res => {{ const sc = document.createElement('script');
                sc.onload = () => res('reached'); sc.onerror = () => res('refused'); sc.src = '{u}/script'; document.head.append(sc); }});
            r.socket = await new Promise(res => {{ try {{ const w = new WebSocket('ws://127.0.0.1:{srv.port}/socket');
                w.onopen = () => res('reached'); w.onerror = () => res('refused'); }} catch (x) {{ res('refused'); }} }});
            const f = document.createElement('iframe'); f.src = '{u}/frame'; document.body.append(f);
            window.open('{u}/window'); setTimeout(() => {{ location.href = '{u}/navigation'; }}, 50);
            return r; }}""")
        time.sleep(1.5)
        url = s.win()["uri"]
        rtc = s.page.evaluate("[typeof RTCPeerConnection, typeof webkitRTCPeerConnection, typeof RTCDataChannel]")
        nothing = not srv.hits and all(v == "refused" for v in res.values()) and url.startswith("deepnile://app/t/nocsp.html")
        ok &= nothing and rtc == ["undefined", "undefined", "undefined"]
        out.append(f"with no CSP: {res}, the page still at {url}; the loopback server saw {srv.hits or 'nothing'}; WebRTC {rtc}")
        report("SHL3", ok, "; ".join(out))
    finally:
        srv.close()
        s.close()
        e.close()


def shl4():
    """⌘R and F5 leave the page as it was and reach it as keys; ⌘= and ⌘- leave the zoom and the magnification at 1; a
    right press below the bar shows no menu (menus_refused rises, the windows stay as many); window.print() opens
    nothing; Notification not granted; getUserMedia refused (perms_refused rises)"""
    e = Engine().start()
    s = Shell(e.data).start()
    out, ok = [], True
    try:
        up(s)
        if not s.page.ensure_key("SHL4"):
            report("SHL4", False, "the window never got the keys (macOS refused the activation and no click came)")
            return
        s.page.evaluate("""() => { window.__mark = 42; window.__keys = [];
            document.addEventListener('keydown', ev => window.__keys.push((ev.metaKey ? 'Meta+' : '') + ev.key)); return true; }""")
        for code, chars, mods in ((15, "r", ["cmd"]), (96, "\uf708", []), (15, "r", ["cmd", "shift"]), (24, "=", ["cmd"]), (27, "-", ["cmd"])):
            s.hook.key(code, chars, mods)
        time.sleep(0.8)
        mark = s.page.evaluate("window.__mark")
        keys = s.page.evaluate("window.__keys")
        w = s.win()
        a = mark == 42 and "F5" in keys and "Meta+r" in keys and w["zoom"] == 1.0 and w["magnification"] == 1.0
        ok &= a
        out.append(f"after ⌘R, F5, ⇧⌘R, ⌘= and ⌘-: the page as it was {mark == 42}, the zoom {w['zoom']}, "
                   f"the magnification {w['magnification']}, the page got {keys}")
        n0, m0 = w["windows"], w["menus_refused"]
        s.hook.press(w["view_w"] / 2, 300, 1, "right")
        m1 = wait_for(lambda: s.win()["menus_refused"] > m0, 3)
        n1 = s.win()["windows"]
        ok &= bool(m1) and n1 == n0
        out.append(f"the right press in the page: no menu (refused {s.win()['menus_refused'] - m0}), the windows {n0} then {n1}")
        s.page.evaluate("() => { window.print(); return true; }")
        time.sleep(1.0)
        n2 = s.win()["windows"]
        ok &= n2 == n0
        out.append(f"window.print(): the windows still {n2}")
        perm = s.page.evaluate("""async () => { if (typeof Notification === 'undefined') return 'none';
            const asked = await Promise.race([Notification.requestPermission(), new Promise(r => setTimeout(() => r('no answer'), 2000))]);
            return Notification.permission + ' / ' + asked; }""")
        ok &= "granted" not in perm
        out.append(f"a notification's permission: {perm}")
        p0 = s.win()["perms_refused"]
        media = s.page.evaluate("""async () => { if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return 'none';
            return await Promise.race([navigator.mediaDevices.getUserMedia({audio: true}).then(() => 'granted', e => 'refused: ' + e.name),
                                       new Promise(r => setTimeout(() => r('no answer'), 3000))]); }""")
        p1 = s.win()["perms_refused"]
        media_ok = media.startswith("refused") and p1 > p0 if media != "none" else True
        ok &= media_ok
        out.append(f"getUserMedia: {media}, the frame refused {p1 - p0}"
                   + (" (no mediaDevices in this page: not a secure context)" if media == "none" else ""))
        report("SHL4", ok, "; ".join(out))
        by_hand("SHL4", "a pinch on the trackpad over the page changes nothing (the hook cannot make a gesture)")
    finally:
        s.close()
        e.close()


def shl5():
    """MC-I4: each test switch without --test ends 1; without --test there is no hook socket; --version names the round;
    --selftest passes"""
    d = tempdir("dn-mac-switch-")
    out, ok = [], True
    for extra in (["--test-clip-ms", "500"], ["--test-scheme", "dark"], ["--engine-args", "x"], ["--update-calm-s", "5"]):
        r = subprocess.run([FRAME, "--data", d, "--ui", UI] + extra, timeout=10, capture_output=True)
        ok &= r.returncode == 1
        out.append(f"{extra[0]} without --test: exit {r.returncode}")
    v = subprocess.run([FRAME, "--version"], timeout=10, capture_output=True, text=True).stdout.strip()
    with open(os.path.join(ROOT, "tools", "app", "shell", "mac", "dn_shell.mm"), encoding="utf-8") as f:   # the source's own words
        src = f.read()
    want = "dn-shell %s (round %s, macos)" % (re.search(r'VERSION = "([^"]+)"', src).group(1), re.search(r'ROUND = "([^"]+)"', src).group(1))
    ok &= v == want
    out.append(f"--version: {v}")
    st = subprocess.run([FRAME, "--selftest"], timeout=60, capture_output=True, text=True)
    last = (st.stdout.strip().splitlines() or [""])[-1]
    ok &= st.returncode == 0 and last.startswith("selftest: passed")
    out.append(f"--selftest: exit {st.returncode} ({last})")
    e = Engine().start()
    s = Shell(e.data, test=False).start(connect=False)
    try:
        wait_for(lambda: " SHOWN " in s.log(), 15)
        hook = os.path.exists(os.path.join(e.data, "run", "shell-test.sock"))
        one = os.path.exists(os.path.join(e.data, "run", "shell.sock"))
        s.close()
        code = s.p.returncode
        clean = " CLOSED " in s.log() and not os.path.exists(os.path.join(e.data, "frame.running"))
        ok &= not hook and one and code == 0 and clean
        out.append(f"without --test: the hook's socket {hook}, the frame's own {one}; ended {code}, cleanly {clean}")
        report("SHL5", ok, "; ".join(out))
    finally:
        s.close()
        e.close()


# ---------------------------------------------------------------- the Mac's own cases

DRAG_POINT = """() => { const bar = document.getElementById('bar'), r = bar.getBoundingClientRect();
  const nd = '.f-win, .m-menu-btn, dn-chain, button, a[href], input, select, textarea, [tabindex], [role=button], [contenteditable]';
  for (let f = 0.30; f < 0.95; f += 0.05) { const x = r.left + r.width * f, y = r.top + r.height / 2, el = document.elementFromPoint(x, y);
    if (el && bar.contains(el) && !el.closest(nd)) return [x, y]; }
  return null; }"""


def counting(s):
    s.page.evaluate("""() => { if (window.__downs === undefined) { window.__downs = 0; window.__menus = 0;
        document.addEventListener('mousedown', () => window.__downs++, true);
        document.addEventListener('contextmenu', () => window.__menus++, true); } return true; }""")


def downs(s):
    return s.page.evaluate("window.__downs")


def page_press(s, x, y, who):
    """a press the page must get: a window that is not key may take the first press for its activation, and WebKit's
    view takes no first click; then the keys are asked for (by hand if macOS refuses) and the press made again"""
    d0 = downs(s)
    s.hook.press(x, y)
    if downs(s) > d0 or s.win()["active"]:
        return
    if s.page.ensure_key(who):
        s.hook.press(x, y)


def bar_checks(s, who):
    """SHL1's twin (MC-I3) on one frame of the main page: (ok, what was seen)"""
    out, ok = [], True
    up(s)
    wait_for(lambda: s.win()["regions"] > 0, 5)
    counting(s)
    time.sleep(0.3)
    w = s.win()
    L = w["lights"]
    pt = s.page.evaluate(DRAG_POINT)
    if not pt or not L:
        return False, [f"no empty point in the bar ({pt}) or no lights ({L})"]
    px, py = pt
    s.hook.focus()                                # asked once; the presses below never need it but the page's own do
    m0, d0 = w["moves"], downs(s)
    s.hook.press(px, py)
    m1, d1 = s.win()["moves"], downs(s)
    a = m1 == m0 + 1 and d1 == d0
    ok &= a
    out.append(f"a press in the bar's empty part at ({px:.0f}, {py:.0f}): moves +{m1 - m0}, the page saw {d1 - d0} presses")
    r = s.page.rect("#menu-btn")
    page_press(s, r[0] + r[2] / 2, r[1] + r[3] / 2, who)
    opened = js_ok(s.page, "document.getElementById('menu-btn').getAttribute('aria-expanded') === 'true'", 1500)
    m2, d2 = s.win()["moves"], downs(s)
    s.page.evaluate("() => { DNMain.closeMenus(); return true; }")
    b = m2 == m1 and d2 > d1 and opened
    ok &= b
    out.append(f"a press on the menu button: the menu opened {opened}, moves +{m2 - m1}, the page saw it {d2 > d1}")
    left = w["lights_side"] == "left"
    bx = L[0] + L[2] + 2 if left else L[0] - 2
    s.hook.press(bx, L[1] + L[3] / 2)
    m3 = s.win()["moves"]
    s.hook.press(L[0] + L[2] / 2, L[1] + L[3] / 2)     # the middle light: the system's own minimize
    time.sleep(0.8)
    m4, mini = s.win()["moves"], s.win()["minimized"]
    if mini:
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'window', do: 'restore'}); return true; }")
        wait_for(lambda: not s.win()["minimized"], 3)
        time.sleep(0.6)                           # P104: the window's way back from the Dock ends first
    s.hook.press(px, 2)
    time.sleep(0.3)                               # a move counted late is still this press's
    m5 = s.win()["moves"]
    c_ = m3 == m2 and m4 == m2 and m5 == m2
    ok &= c_
    out.append(f"beside the lights (within 4 px): moves +{m3 - m2}; on the middle light: moves +{m4 - m3} (the system's minimize {mini}); "
               f"2 px from the top edge: moves +{m5 - m4}")
    d5 = downs(s)
    page_press(s, w["view_w"] / 2, 300, who)
    d6, m6 = downs(s), s.win()["moves"]
    e_ = d6 == d5 + 1 and m6 == m5
    ok &= e_
    out.append(f"a press below the bar reached the page {d6 - d5}, moves +{m6 - m5}")
    return ok, out


def shmbar():
    """SHL1's twin (MC-I3): a press in the bar's empty part counts a move and the page sees no mousedown; a press on a
    bar control (the menu button) clicks it and moves nothing; a press on the lights or within 5 px of the top edge is
    not the frame's; a press below the bar reaches the page. In Arabic the same, the lights at the right (the lab
    bundle, its language Arabic at its start). The no-drag list against the CSS is Linux's static check (the same
    frame.js)."""
    e, c = agreed_engine()
    out, ok = [], True
    s = None
    try:
        s = Shell(e.data, page="main/index.html").start()
        a, lines = bar_checks(s, "SHM-bar")
        ok &= a
        out.append("English: " + "; ".join(lines) + f"; routed {s.win()['routed']}")
        s.close()
        s = None
        if not APP:
            ok = False
            out.append("Arabic: not run (no lab bundle, DN_APP: the lights' side needs its localizations)")
        else:
            c.call("prefs.set", {"language": "ar"})
            s = Shell(e.data, page="main/index.html", app=APP, lang="ar").start()
            up(s)
            rtl = js_ok(s.page, "document.documentElement.dir === 'rtl'", 3000)
            side = s.win()["lights_side"]
            want, first = session_side()          # 109.5: the Mac's own language decides the side, not the program's
            a, lines = bar_checks(s, "SHM-bar")
            ok &= a and rtl and side == want
            out.append(f"Arabic (the page {'rtl' if rtl else 'not rtl'}, the lights at the {side}, want {want} for the session's "
                       f"{first}): " + "; ".join(lines))
        report("SHM-bar", ok, " | ".join(out))
        by_hand("SHM-bar", "a real drag of the bar moves the window; a ⌘-drag moves it without bringing it forward")
    finally:
        if s:
            s.close()
        c.close()
        e.close()


PLATFORM_SPY = """() => { if (!window.__plat) { window.__plat = [];
    chrome.webview.addEventListener('message', ev => { const m = ev.data || {};
      if (m.shell === 'platform') window.__plat.push(m.lights === undefined ? 'none' : m.lights); }); }
  chrome.webview.postMessage({shell: 'hello_state'}); return true; }"""

ROOM = """() => { const root = document.documentElement, bar = document.getElementById('bar'), brand = bar.querySelector('.m-brand'),
    logo = document.getElementById('logo'), sp = parseFloat(getComputedStyle(root).getPropertyValue('--sp-3')) || 12;
  const b = brand.getBoundingClientRect(), l = logo.getBoundingClientRect();
  return {sp: sp, brand: [b.left, b.right], logo: [l.left, l.right], dir: root.dir, mac: root.classList.contains('f-mac'),
          f_win_hidden: !!(bar.querySelector('.f-win') || {}).hidden}; }"""


def last_platform(s, timeout=3):
    got = wait_for(lambda: s.page.evaluate("window.__plat.length ? window.__plat[window.__plat.length - 1] : null"), timeout)
    return got


def same_rect(a, b):
    return isinstance(a, list) and isinstance(b, list) and len(a) == 4 and len(b) == 4 and all(abs(x - y) <= 1 for x, y in zip(a, b))


def lights_check(s, want_side, shots, tag):
    """the lights' rectangle at want_side, the page's platform message the same, the bar's first item past their far
    edge by --sp-3 with the logo inside the list's column, full screen null and back; pictures by day and by night"""
    out, ok = [], True
    s.page.evaluate(PLATFORM_SPY)
    w = s.win()
    L, side, vw = w["lights"], w["lights_side"], w["view_w"]
    msg = last_platform(s)
    at = L is not None and ((L[0] + L[2] / 2 < vw / 2) if want_side == "left" else (L[0] + L[2] / 2 > vw / 2))
    a = side == want_side and at and same_rect(msg, L)
    ok &= a
    out.append(f"the lights {[round(x) for x in L] if L else L} at the {side} (want {want_side}, at that side {at}), the page told {msg}")
    room = s.page.evaluate(ROOM)
    if L:
        if side == "left":
            past = room["logo"][0] >= L[0] + L[2] + room["sp"] - 1
        else:
            past = room["logo"][1] <= L[0] - room["sp"] + 1
        inside = room["logo"][0] >= room["brand"][0] - 1 and room["logo"][1] <= room["brand"][1] + 1
        b = past and inside and room["mac"] and room["f_win_hidden"]
        ok &= b
        out.append(f"the logo at {[round(x) for x in room['logo']]}: past the lights by --sp-3 ({room['sp']:g} px) {past}, inside the list's column "
                   f"{[round(x) for x in room['brand']]} {inside}; the page's own buttons hidden {room['f_win_hidden']}")
    for look in ("day", "night"):
        if look == "night":
            s.page.evaluate("() => { DNMain.look(null, 'dark'); return true; }")
            time.sleep(0.6)
        p = os.path.join(shots, f"shm1-{tag}-{look}.png")
        r = s.hook.snapshot(p)
        out.append(f"the picture {os.path.basename(p)} {r.get('w')}x{r.get('h')} saved {r.get('saved')}")
    s.page.evaluate("() => { DNMain.look(null, 'system'); return true; }")
    s.hook.fullscreen()
    full = wait_for(lambda: s.win()["fullscreen"], 6)
    time.sleep(0.5)
    in_null = s.win()["lights"] is None and last_platform(s) is None
    s.hook.fullscreen()
    left_fs = wait_for(lambda: not s.win()["fullscreen"], 6)
    time.sleep(0.8)
    L2 = s.win()["lights"]
    back = same_rect(L2, L) and same_rect(last_platform(s), L)
    c_ = bool(full) and in_null and bool(left_fs) and back
    ok &= c_
    out.append(f"full screen {bool(full)}: the lights null, the page told null {in_null}; out of it {bool(left_fs)}: the rectangle back {back}")
    return ok, out


def shm1():
    """the lights (program-spec 77, amended by 109.5 on 5 Dec): they stay on the side of the Mac's own language (the
    session's first language), whatever the program's. With the lab bundle: a start in English (the lights on that
    side, the page's platform message the same rectangle, the bar's first item past them, the logo in the list's
    column, full screen null and back); Arabic set by the page's own call (DNMain.look: prefs.set language ar), the
    frame's "would be ar" line (under --test it writes nothing), the lights where they were in that run; quit; the next
    start with the language the program now has (given as its -AppleLanguages: the argument domain of that one run, as
    the per-app setting would be read): the lights still on the session's side, the page padding it; English again,
    quit, and the next start the same. Pictures in
    English and Arabic, by day and by night, for the founder's look (the lights' height in the 44 px bar is his)"""
    if not APP:
        report("SHM1", False, "not run: no lab bundle (DN_APP); the lights' side follows the bundle's localizations, which the bare frame has not")
        return
    e, c = agreed_engine()
    shots = os.path.join(OUT, "shots")
    os.makedirs(shots, exist_ok=True)
    out, ok = [], True
    s = None
    domain = own_languages()
    want, first = session_side()                  # 109.5: every start's lights on the side of the session's language

    def would_line(sh, lang, before):
        """the frame's own line under --test when the program's language differs from what its domain holds; the log
        is the data folder's (every start's), so the lines are counted from before the change"""
        want_line = domain != [lang]
        if want_line:
            return bool(wait_for(lambda: counts(sh)[lang] > before[lang], 3)), want_line
        time.sleep(1.0)
        return counts(sh)[lang] == before[lang], want_line

    def counts(sh):
        log = sh.log()
        return {x: log.count(f"the program's language for macOS would be {x} (--test: not written)") for x in ("en", "ar")}

    try:
        c.call("prefs.set", {"language": "en"})
        for k, (lang, want_side, then) in enumerate((("en", want, "ar"), ("ar", want, "en"), ("en", want, None))):
            s = Shell(e.data, page="main/index.html", app=APP, lang=lang).start()
            up(s)
            d = js_ok(s.page, f"document.documentElement.dir === '{'rtl' if lang == 'ar' else 'ltr'}'", 3000)
            w0 = s.win()                          # P104: the language macOS gave this run, the bundle's localization
            told_lang = (f"macOS gave the language {w0.get('language')}, the bundle's localization {w0.get('localization')} "
                         f"of {w0.get('localizations')}, the layout right to left {w0.get('ui_rtl')}, bundled {w0.get('bundled')}")
            a, lines = lights_check(s, want_side, shots, f"{k + 1}-{lang}")
            ok &= a and d
            out.append(f"start {k + 1} in {lang} ({told_lang}; the page's direction right {d}): " + "; ".join(lines))
            if then:
                side0 = s.win()["lights_side"]
                time.sleep(0.5)                       # the start's own line (its language, if its domain differs) written first
                before = counts(s)
                s.page.evaluate(f"() => {{ DNMain.look('{then}'); return true; }}")
                flipped = js_ok(s.page, f"document.documentElement.dir === '{'rtl' if then == 'ar' else 'ltr'}'", 3000)
                kept = wait_for(lambda: c.call("prefs.get")["r"]["language"] == then, 3)
                said, expected = would_line(s, then, before)
                time.sleep(0.5)
                still = s.win()["lights_side"] == side0
                told = last_platform(s)
                told_ok = same_rect(told, s.win()["lights"])
                b = flipped and bool(kept) and said and still and told_ok
                ok &= b
                out.append(f"{then} set by the page: the page flipped {flipped}, kept by the engine {bool(kept)}; the frame's 'would be {then}' line "
                           f"{'logged' if expected else 'not logged (the program domain holds it already)'} {said}; "
                           f"the lights still at the {side0} in this run {still}, "
                           f"the page told their real place {told_ok}")
                try:
                    s.page.click("#w-close")
                except Exception:
                    pass
                code = s.p.wait(10)
                ok &= code == 0
                out.append(f"quit: exit {code}")
            s.close()
            s = None
        report("SHM1", ok, f"the session's language {first}: the lights wanted at the {want} at every start (109.5) | "
                           + " | ".join(out) + f" | the program's own domain holds {domain} (read only); pictures in {shots}")
    finally:
        if s:
            s.close()
        c.close()
        e.close()


MENUS = {"DeepNile": [("About DeepNile", "", []), ("Hide DeepNile", "h", ["cmd"]), ("Hide Others", "h", ["cmd", "alt"]), ("Show All", "", []),
                      ("Quit DeepNile", "q", ["cmd"])],
         "Edit": [("Undo", "z", ["cmd"]), ("Redo", "z", ["cmd", "shift"]), ("Cut", "x", ["cmd"]), ("Copy", "c", ["cmd"]), ("Paste", "v", ["cmd"]),
                  ("Select All", "a", ["cmd"])],
         "Window": [("Minimize", "m", ["cmd"]), ("Zoom", "", []), ("Bring All to Front", "", [])]}


CLEAR_BOX = "() => { const t = document.getElementById('t-in'); t.value = ''; t.dispatchEvent(new Event('input', {bubbles: true})); %s return true; }"


def shm2():
    """the menu bar: the app menu (About, Hide ⌘H, Hide Others ⌥⌘H, Show All, Quit ⌘Q), Edit (Undo ⌘Z, Redo ⇧⌘Z, Cut,
    Copy, Paste, Select All), Window (Minimize ⌘M, Zoom, Bring All to Front); Copy and Paste through the menu in the
    question box, on the Mac's general pasteboard (the owner's own text kept first and put back after); Quit DeepNile
    ends the frame (exit 0) and the engine goes on"""
    e, c = agreed_engine()
    c.close()
    s = Shell(e.data, page="main/index.html").start()
    out, ok = [], True
    saved, restore = None, False
    try:
        up(s)
        got = {m["title"]: [(i["title"], i["key"], sorted(i["mods"])) for i in m["items"]] for m in s.hook.menus()}
        missing = []
        for menu, items in MENUS.items():
            have = got.get(menu, [])
            idx = [have.index((t, k, sorted(md))) if (t, k, sorted(md)) in have else -1 for t, k, md in items]
            if -1 in idx or idx != sorted(idx):
                missing.append(f"{menu}: {[t for (t, _, _), i in zip(items, idx) if i < 0] or 'out of order'}")
        ok &= not missing
        out.append(f"the menus {list(got)}: every item with its key, in order {not missing}" + (f" ({missing})" if missing else ""))
        kinds = pb_kinds()
        other = [k for k in kinds or [] if k not in PLAIN]
        if kinds is None or other:
            ok = False
            held = "cannot be read (osascript)" if kinds is None else f"holds {other}"
            out.append(f"Copy and Paste not checked: the owner's pasteboard {held}, which pbpaste and pbcopy cannot keep and put back "
                       f"the same: left untouched (copy a plain text, or nothing, before the run)")
        elif not s.page.ensure_key("SHM2"):
            ok = False
            out.append("Copy and Paste not checked: the window never got the keys (macOS refused the activation and no click came)")
        else:
            saved, restore = (pb_read() if kinds else None), True
            text = "DeepNile copy check 42"
            s.page.evaluate("() => { const t = document.getElementById('t-in'); t.value = ''; t.focus(); return document.activeElement === t; }")
            s.page.keyboard.type(text)
            typed = s.page.evaluate("document.getElementById('t-in').value")
            r_all = s.hook.menu("Select All")
            r_copy = s.hook.menu("Copy")
            copied = wait_for(lambda: pb_read() == text.encode(), 3)
            s.page.evaluate(CLEAR_BOX % "t.focus();")
            r_paste = s.hook.menu("Paste")
            pasted = js_ok(s.page, f"document.getElementById('t-in').value === {json.dumps(text)}", 4000)
            if not pasted:
                by_hand("SHM2", "if macOS showed a paste prompt (macOS 26's pasteboard privacy), it waits for the owner; SHM2 says what came")
            b = typed == text and r_all["sent"] and r_copy["sent"] and bool(copied) and r_paste["sent"] and pasted
            ok &= b
            out.append(f"typed into the question box {typed == text}; Select All sent {r_all['sent']}, Copy sent {r_copy['sent']}: "
                       f"the pasteboard held the text {bool(copied)}; the box cleared, Paste sent {r_paste['sent']}: the text back {pasted} "
                       f"(the keys by {s.page.keyed})")
            s.page.evaluate(CLEAR_BOX % "")
        if restore:
            restore = False
            if saved is None:
                back_ok = pb_clear() and pb_kinds() == []
                out.append(f"the owner's pasteboard, empty before, emptied again {back_ok}")
            else:
                back_ok = pb_write(saved) and pb_read() == saved
                out.append(f"the owner's pasteboard text put back {back_ok}")
            ok &= back_ok
        try:
            s.hook.menu("Quit DeepNile")              # the frame ends before it can answer
        except Exception:
            pass
        code = s.p.wait(10)
        # the owner's decision of 9 Dec 2026 (139): the app menu's Quit stops the engine too, as the item's
        quit_line = "CLOSED DeepNile quit by its owner; the engine asked to stop" in s.log()
        try:
            e.p.wait(15)
        except Exception:
            pass
        eng = e.p.poll() is not None
        c_ = code == 0 and quit_line and eng
        ok &= c_
        out.append(f"Quit DeepNile: exit {code}, logged {quit_line}, the engine stopped too {eng}")
        report("SHM2", ok, "; ".join(out))
    finally:
        if restore:                                   # a case that broke still puts the owner's pasteboard back
            pb_clear() if saved is None else pb_write(saved)
        s.close()
        e.close()


def frames_of(prog):
    """the pids running prog (pgrep -f: its whole path on their command line)"""
    r = cmd(["pgrep", "-f", prog])
    return [int(x) for x in r.stdout.split() if x.isdigit()]


def shm3():
    """LaunchServices: the lab bundle opened by open -n with --test and the suite's data folder; a second open of the
    bundle makes no second process (pgrep counts 1) and the window comes forward (minimized first, so its OPENED line
    can follow); the record open made is taken out at the end (lsregister -u, that path only)"""
    if not APP:
        report("SHM3", False, "not run: no lab bundle (DN_APP)")
        return
    prog = os.path.join(APP, "Contents", "MacOS", "DeepNile")
    if frames_of(prog):
        report("SHM3", False, f"not run: the lab bundle's frame already runs ({frames_of(prog)})")
        return
    e = Engine().start()
    pid = None
    hook = None
    log = ""
    try:
        # LaunchServices starts it with launchd's environment, not the suite's: the file keys named again for any engine
        # it would start (the suite's engine is up, so it starts none)
        r = cmd(["open", "-n", "--env", "DN_TEST_KEYS=file", APP, "--args", "--test", "--data", e.data, "--ui", UI, "--engine", ENGINE,
                 "--test-scheme", "light"], 30)
        pids = wait_for(lambda: frames_of(prog), 15) or []
        pid = pids[0] if pids else None
        hook = Hook(e.data, alive=lambda: bool(frames_of(prog)))
        page = Page(hook)
        sh = Shell(e.data)                         # its log and its page only: LaunchServices started it
        sh.hook, sh.page = hook, page
        wait_js(page, "window.DNE !== undefined", 15000)
        up(sh)
        r2 = cmd(["open", APP], 30)
        time.sleep(2)
        n1 = len(frames_of(prog))
        vis1 = hook.window()["visible"]
        page.click("#w-min")
        mini = wait_for(lambda: hook.window()["minimized"], 5)
        n0 = sh.log().count(" OPENED ")
        r3 = cmd(["open", APP], 30)
        back = wait_for(lambda: hook.window()["visible"] and not hook.window()["minimized"], 5)
        opened = wait_for(lambda: sh.log().count(" OPENED ") > n0, 5)
        n2 = len(frames_of(prog))
        log = sh.log()
        no_second = " SECOND " not in log
        ok = r.returncode == 0 and pid is not None and r2.returncode == 0 and r3.returncode == 0 and n1 == 1 and n2 == 1 and vis1 \
            and bool(mini) and bool(back) and bool(opened) and no_second
        sh.count_routed()
        report("SHM3", ok, f"open -n started the bundle (exit {r.returncode}, a frame {pid is not None}); a second open (exit {r2.returncode}): "
                           f"processes {n1}, the window visible {vis1}; minimized {bool(mini)}, a third open: back {bool(back)}, "
                           f"its OPENED line {bool(opened)}, processes {n2}; "
                           f"no second start's line {no_second}")
    finally:
        if hook:
            hook.close()
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
                wait_for(lambda: not alive(pid), 10)
                if alive(pid):
                    os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        unregister(APP)
        e.close()


def shm4():
    """the Dock icon (the activation policy). Without --test (the frame's own rule; read by lsappinfo, since the hook is
    there only with --test): a start by hand is Foreground (regular); --background is UIElement (an accessory), and a
    second start shows it Foreground. With --test the hook follows the window (hidden, shown, closed to hidden again),
    the policy an accessory throughout (a test frame never takes a Dock icon). The close back to an accessory without
    --test, and the Dock itself, are looked at by hand"""
    e = Engine().start()
    out, ok = [], True
    s = None
    try:
        s = Shell(e.data, test=False).start(connect=False)
        wait_for(lambda: " SHOWN " in s.log(), 15)
        t_hand = wait_for(lambda: ls_type(s.p.pid), 5)
        s.close()
        s = Shell(e.data, test=False, extra=["--background"]).start(connect=False)
        wait_for(lambda: " READY " in s.log(), 15)
        t_bg = wait_for(lambda: ls_type(s.p.pid), 5)
        n0 = s.log().count(" OPENED ")
        second(e.data)
        wait_for(lambda: s.log().count(" OPENED ") > n0, 5)
        t_shown = wait_for(lambda: ls_type(s.p.pid) == "Foreground" and "Foreground", 5) or ls_type(s.p.pid)
        s.close()
        s = None
        a = t_hand == "Foreground" and t_bg == "UIElement" and t_shown == "Foreground"
        ok &= a
        out.append(f"without --test (lsappinfo): by hand {t_hand}, in the background {t_bg}, shown by a second start {t_shown}")
        s = bg_frame(e)
        w0 = s.win()
        second(e.data)
        w1 = wait_for(lambda: (lambda w: w if w["visible"] else None)(s.win()), 5) or s.win()
        up(s)
        s.page.click("#w-close")
        w2 = wait_for(lambda: (lambda w: w if not w["visible"] else None)(s.win()), 5) or s.win()
        b = not w0["visible"] and w1["visible"] and not w2["visible"] and w2["hidden"] and all(w["policy"] == "accessory" for w in (w0, w1, w2))
        ok &= b
        out.append(f"with --test (the hook): background visible {w0['visible']} ({w0['policy']}), shown {w1['visible']} ({w1['policy']}), "
                   f"closed: visible {w2['visible']}, hidden {w2['hidden']} ({w2['policy']}); the hook cannot see the policy turn regular "
                   f"(show_window changes it only "
                   f"without --test)")
        report("SHM4", ok, "; ".join(out))
        by_hand("SHM4", "the Dock, once: no icon flashes at a background start (no --test); shown by a second start the icon comes; "
                        "the red light in the background takes it away again (no hook without --test to press it)")
    finally:
        if s:
            s.close()
        e.close()


def shm5():
    """the double click in the bar, set for one run by the argument domain (-AppleActionOnDoubleClick Maximize, Minimize,
    None): dbl_zoom with the window zoomed (and a second one restores it), dbl_min with it minimized, dbl_none with no
    change; one run with neither, reading the owner's own setting, only logged"""
    e, c = agreed_engine()
    c.close()
    out, ok = [], True
    try:
        for val in ("Maximize", "Minimize", "None", None):
            s = Shell(e.data, page="main/index.html", extra=["-AppleActionOnDoubleClick", val] if val else []).start()
            try:
                up(s)
                wait_for(lambda: s.win()["regions"] > 0, 5)
                time.sleep(0.3)
                px, py = s.page.evaluate(DRAG_POINT)
                w0 = s.win()
                s.hook.press(px, py, 2)
                time.sleep(1.0)
                w1 = s.win()
                dz, dm, dn = w1["dbl_zoom"] - w0["dbl_zoom"], w1["dbl_min"] - w0["dbl_min"], w1["dbl_none"] - w0["dbl_none"]
                if val == "Maximize":
                    zoomed = wait_for(lambda: s.win()["maximized"], 3)
                    time.sleep(0.8)                   # the zoom's animation, then the page's new regions
                    px, py = s.page.evaluate(DRAG_POINT) or (px, py)
                    s.hook.press(px, py, 2)
                    restored = wait_for(lambda: not s.win()["maximized"], 3)
                    good = dz == 1 and bool(zoomed) and bool(restored) and s.win()["dbl_zoom"] - w0["dbl_zoom"] == 2
                    out.append(f"Maximize: dbl_zoom +{dz}, zoomed {bool(zoomed)}, a second double click restored it {bool(restored)}")
                elif val == "Minimize":
                    mini = wait_for(lambda: s.win()["minimized"], 3)
                    good = dm == 1 and bool(mini)
                    out.append(f"Minimize: dbl_min +{dm}, minimized {bool(mini)}")
                    s.page.evaluate("() => { chrome.webview.postMessage({shell: 'window', do: 'restore'}); return true; }")
                elif val == "None":
                    good = dn == 1 and not w1["maximized"] and not w1["minimized"] and w1["w"] == w0["w"] and w1["h"] == w0["h"]
                    out.append(f"None: dbl_none +{dn}, the window as it was {good}")
                else:
                    good = True                   # the owner's own setting: logged only
                    what = "zoom" if dz else "minimize" if dm else "nothing" if dn else "no action counted"
                    out.append(f"the owner's own setting (neither given): {what} (maximized {w1['maximized']}, "
                               f"minimized {w1['minimized']}): logged only")
                    if w1["minimized"] or w1["maximized"]:
                        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'window', do: 'restore'}); return true; }")
                ok &= good
            finally:
                s.close()
        report("SHM5", ok, "; ".join(out))
    finally:
        e.close()


def shm6():
    """MC-I5, no white flash: right after the start the view is not shown and the window wears the ground; after SHOWN it
    is shown. The same from the background, after a second start. Night and day by --test-scheme. (The data folder's log
    holds every start's lines: each is counted from before its start.)"""
    e = Engine().start()
    out, ok = [], True
    safety = "the page shown before its paint was seen"

    def n(sh, text):
        return sh.log().count(text)

    try:
        for scheme, want in (("light", "#FFFFFF"), ("dark", "#0E1116")):
            s = Shell(e.data, extra=["--test-scheme", scheme])
            n_shown, n_safe = n(s, " SHOWN "), n(s, safety)
            s.start(connect=False)
            try:
                s.connect(wait_page=False, step=0.01)
                early = n(s, " SHOWN ") == n_shown   # read before the answer: a SHOWN line after it only makes it earlier
                g0 = s.ground()
                wait_for(lambda: n(s, " SHOWN ") > n_shown, 15)
                shown = wait_for(lambda: s.ground()["view_shown"], 3)
                a = not g0["view_shown"] and g0["window_colour"] == want and bool(shown)
                ok &= a
                out.append(f"{scheme}, a start: the first answer {'before' if early else 'after'} SHOWN, the view shown {g0['view_shown']}, "
                           f"the window {g0['window_colour']}; after SHOWN shown {bool(shown)}"
                           + ("; the 500 ms safety showed it" if n(s, safety) > n_safe else ""))
            finally:
                s.close()
            s = Shell(e.data, extra=["--test-scheme", scheme, "--background"])
            n_safe, n_ready = n(s, safety), n(s, " READY ")
            s.start(connect=False)
            try:
                s.connect(wait_page=False)
                wait_for(lambda: n(s, " READY ") > n_ready, 15)
                g1 = s.ground()
                n0 = n(s, " OPENED ")
                second(e.data)
                wait_for(lambda: n(s, " OPENED ") > n0, 5)
                shown2 = wait_for(lambda: s.ground()["view_shown"], 3)
                b = not g1["view_shown"] and g1["window_colour"] == want and bool(shown2)
                ok &= b
                out.append(f"{scheme}, from the background: hidden, the view shown {g1['view_shown']}, the window {g1['window_colour']}; "
                           f"after a second start shown {bool(shown2)}" + ("; the 500 ms safety showed it" if n(s, safety) > n_safe else ""))
            finally:
                s.close()
        report("SHM6", ok, "; ".join(out))
        by_hand("SHM6", "once at night: a start and an open from the background, watched or filmed, show no white")
    finally:
        e.close()


# ---------------------------------------------------------------- the icon in the menu bar and its flyout (139; round P141)
# Written on the PC with no Mac at hand, as the frame's own status.inc: not run. The item's press goes through the
# hook (the frame's own rule for a press, with no pointer); the real presses, the menu on the screen and the looks on a
# light and a dark bar are by hand (139.14's last item).

def status(s):
    """the item, its menu as it would open now, the flyout and the screens (hook.inc's status)"""
    return s.hook.ask({"do": "status"})


def fly_js(s, body, timeout=20):
    """BODY as a function's body in the flyout's page; None while it has no page"""
    try:
        return s.hook.ask({"js": body, "view": "fly"}, timeout)
    except RuntimeError:
        return None


def status_press(s, button="left"):
    return s.hook.ask({"do": "status_press", "button": button})


def status_menu(s, item):
    return s.hook.ask({"do": "status_menu", "item": item})


def menu_layout(st):
    """the menu's items by their numbers, 3 the separator (139.4)"""
    return [3 if i.get("separator") else i.get("n") for i in st["menu"]]


def fly_shown(s):
    return bool(status(s)["fly"]["shown"])


def fly_open(s, state="up"):
    """the item's press: the flyout shown, its page loaded and saying the engine's state"""
    status_press(s)
    shown = wait_for(lambda: fly_shown(s), 10)
    wait_for(lambda: status(s)["fly"]["ready"], 10)
    box = "!document.getElementById('t-box').hidden" if state == "up" else "!document.getElementById('t-down').hidden"
    said = wait_for(lambda: fly_js(s, f"return window.DNE !== undefined && DNE.state === '{state}' && {box}"), 10)
    return bool(shown) and bool(said)


def fly_rule(st):
    """139.7's rule again from the hook's own figures, for a press with no pointer: the item's rectangle, else the
    main screen's corner; [x, y, w, h] and the screen it is on"""
    w, gap, edge, h = st["w"], st["gap"], st["edge"], st["fly"]["h"]
    icon, scr, rtl = st["item"]["rect"], st["screens"], st["rtl"]
    si = -1
    if icon and icon[2] > 0 and icon[3] > 0:
        cx, cy = icon[0] + icon[2] / 2, icon[1] + icon[3] / 2
        for k, one in enumerate(scr):
            f = one["frame"]
            if f[0] <= cx < f[0] + f[2] and f[1] <= cy <= f[1] + f[3]:
                si = k
                break
    one = scr[si if si >= 0 else 0]
    f, v = one["frame"], one["visible"]
    bar_bottom = f[1] + f[3] - one["bar"]
    left, right = v[0] + edge, v[0] + v[2] - edge
    if si < 0:
        x, top = (left if rtl else right - w), bar_bottom - gap
    else:
        x, top = (icon[0] if rtl else icon[0] + icon[2] - w), min(icon[1], bar_bottom) - gap
    x = max(left, min(x, right - w))
    y = max(top - h, v[1] + edge)
    return [float(math.floor(x + 0.5)), float(math.floor(y + 0.5)), w, h], (si if si >= 0 else 0)


def inside(r, v, edge):
    return r[0] >= v[0] + edge - 1 and r[0] + r[2] <= v[0] + v[2] - edge + 1 and r[1] >= v[1] + edge - 1 and r[1] + r[3] <= v[1] + v[3] + 1


def frame_version():
    r = subprocess.run([FRAME, "--version"], capture_output=True, timeout=15)
    m = re.match(r"dn-shell (\S+)", r.stdout.decode("utf-8", "replace"))
    return m.group(1) if m else ""


def until_s(text):
    """how many seconds from now an until (the engine's UTC time) is; None when it is no time"""
    import calendar
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)", text or "")
    if not m:
        return None
    return calendar.timegm(tuple(int(x) for x in m.groups()) + (0, 0, 0)) - time.time()


def sh17():
    """139.1, 139.3, 139.7: the item is in the bar of a background frame (a template image of 18 and 36 pixels, the
    tooltip), a frame started by hand has none (SI-I1); the press opens the flyout, its page says the engine's state and
    the frame's version; its rectangle is the rule's, inside the screen (SI-I7); a second press closes it"""
    e, c = agreed_engine()
    c.close()
    e2 = Engine().start()
    s = s2 = None
    out, ok = [], True
    try:
        s2 = Shell(e2.data).start()
        st2 = status(s2)
        none = not st2["item"]["made"] and not st2["fly"]["made"]
        s2.close()
        s2 = None
        ok &= none
        out.append(f"a frame started by hand has no item: {none}")
        s = bg_frame(e)
        up(s)
        st = status(s)
        it = st["item"]
        px = sorted(int(p) for p in it["pixels"])
        made = it["made"] and it["visible"] and it["template"] and px == [18, 36] and it["points"] == 18 and it["tip"] == "DeepNile" and it["look"] in (0, 1)
        logged = " STATUS the icon is in the menu bar" in s.log()
        ok &= bool(made) and logged
        out.append(f"the background frame's item: made {it['made']}, visible {it['visible']} (on the screen {it['on_screen']}, at {it['rect']}), "
                   f"a template {it['template']} of {px} pixels for {it['points']} points, the tooltip {it['tip']!r}, logged {logged}")
        opened = fly_open(s)
        st = status(s)
        f = st["fly"]
        ver = (fly_js(s, "return document.getElementById('t-ver').textContent") or "").strip()
        want_ver = frame_version()
        state = fly_js(s, "return DNE.state")
        want, scr = fly_rule(st)
        got = f["rect"] or []
        same = len(got) == 4 and all(abs(a - b) <= 1 for a, b in zip(got, want)) and f["screen"] == scr
        within = len(got) == 4 and inside(got, st["screens"][scr]["visible"], st["edge"])
        ok &= opened and state == "up" and bool(ver) and ver == want_ver and same and within and f["radius"] > 0
        out.append(f"the press opened the flyout {opened} (its page: the engine {state}, the version {ver!r}, the frame's {want_ver!r}); "
                   f"at {got} by the {f['by']}, the rule's {want} on screen {scr}: the same {same}, inside its visible frame {within}; "
                   f"it holds the keys {f['key']}, its corners {f['radius']}")
        status_press(s)
        closed = wait_for(lambda: not fly_shown(s), 3)
        why = status(s)["fly"]["why"]
        ok &= bool(closed) and why == "a press on the icon"
        out.append(f"a second press closed it {bool(closed)} ({why})")
        report("SH17", ok, "; ".join(out))
    finally:
        for x in (s, s2):
            if x:
                x.close()
        e.close()
        e2.close()


def sh18():
    """39, 139.6: the flyout's three pauses reach the engine (offer.why OWNER, with its until), Share again resumes each
    time; no answer of the flyout's reaches the main page (SI-I5)"""
    e, c = agreed_engine()
    s = None
    try:
        s = bg_frame(e)
        up(s)
        time.sleep(1.0)
        s.page.evaluate("""() => { window.__sent = new Set(); window.__leak = []; const wv = chrome.webview, post = wv.postMessage;
            wv.postMessage = m => { if (m && m.id) window.__sent.add(m.id); return post.call(wv, m); };
            wv.addEventListener('message', ev => { const m = ev.data; if (m && m.re !== undefined && !window.__sent.has(m.re)) window.__leak.push(m.re); });
            return true; }""")
        opened = fly_open(s)
        r0 = status(s)["fly"]["routed"]

        def why():
            return c.call("offer.why")["r"]

        def pause(which):
            fly_js(s, "document.getElementById('t-pause').click(); return true")
            wait_for(lambda: fly_js(s, "return !document.getElementById('t-pick').hidden"), 3)
            fly_js(s, f"document.querySelector('[data-p={which}]').click(); return true")
            got = wait_for(lambda: why().get("reason") == "OWNER", 3)
            wait_for(lambda: fly_js(s, "return document.getElementById('t-pause').dataset.paused === '1'"), 3)
            return bool(got), why()

        def again():
            fly_js(s, "document.getElementById('t-pause').click(); return true")
            got = wait_for(lambda: why().get("reason") != "OWNER", 3)
            wait_for(lambda: fly_js(s, "return document.getElementById('t-pause').dataset.paused !== '1'"), 3)
            return bool(got)
        h_ok, h = pause("hour")
        look = wait_for(lambda: status(s)["item"]["look"] == 1, 3)      # the frame's own watch saw the flyout's pause (SI-I3)
        r1 = again()
        plain = wait_for(lambda: status(s)["item"]["look"] == 0, 3)
        t_ok, t = pause("tomorrow")
        r2 = again()
        m_ok, mm = pause("resume")
        r3 = again()
        line = fly_js(s, "return document.getElementById('t-state').textContent")
        time.sleep(0.5)
        leak = s.page.evaluate("window.__leak")
        routed = status(s)["fly"]["routed"] - r0
        ok = (opened and h_ok and bool(h.get("until")) and t_ok and bool(t.get("until")) and m_ok and not mm.get("until") and r1 and r2 and r3
              and not leak and routed > 6 and bool(look) and bool(plain))
        report("SH18", ok, f"For an hour: OWNER {h_ok} until {h.get('until')} (the icon's paused look {bool(look)}, plain again {bool(plain)}); "
               f"Until tomorrow: OWNER {t_ok} until {t.get('until')}; Until I share again: OWNER {m_ok} until {mm.get('until')}; "
               f"Share again each time: {r1}, {r2}, {r3} (the flyout says '{line}'); the flyout's answers routed back to it: {routed}; "
               f"answers the main page got for requests it never made: {leak or 'none'}")
    finally:
        if s:
            s.close()
        try:
            c.close()
        except Exception:
            pass                                         # the engine may be gone
        e.close()


def sh19():
    """39, 139.8, 139.9: Open DeepNile shows the window and closes the flyout; Settings opens the window on Settings; the
    keys given to the main window close it; Escape (the page's own key) closes it; Quit DeepNile ends the frame (exit 0,
    QUIT logged) and the engine"""
    e, c = agreed_engine()
    c.close()
    s = None
    out, ok = [], True
    try:
        s = bg_frame(e, page="main/index.html")
        up(s)
        fly_open(s)
        fly_js(s, "document.getElementById('t-open').click(); return true")
        a = wait_for(lambda: s.win()["visible"] and not fly_shown(s), 5)
        ok &= bool(a)
        out.append(f"Open DeepNile: the window shown and the flyout closed {bool(a)} ({status(s)['fly']['why']})")
        fly_open(s)
        fly_js(s, "document.getElementById('t-set').click(); return true")
        b = wait_for(lambda: not fly_shown(s), 3)
        b2 = js_ok(s.page, "!document.getElementById('place-settings').hidden", 5000)
        ok &= bool(b) and b2
        out.append(f"Settings: the flyout closed {bool(b)} ({status(s)['fly']['why']}), the main window on Settings {b2}")
        time.sleep(0.4)
        fly_open(s)
        had = wait_for(lambda: status(s)["fly"]["key"], 3)
        s.hook.focus()
        c1 = wait_for(lambda: not fly_shown(s), 3)
        why1 = status(s)["fly"]["why"]
        ok &= bool(had) and bool(c1) and why1 == "the focus left it"
        out.append(f"the keys given to the main window (the flyout had them {bool(had)}): closed {bool(c1)} ({why1})")
        time.sleep(0.4)                                   # past the 300 ms in which a press on the icon does not open it again
        fly_open(s)
        fly_js(s, "document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); return true")
        d1 = wait_for(lambda: not fly_shown(s), 3)
        why2 = status(s)["fly"]["why"]
        ok &= bool(d1) and why2 == "Escape"
        out.append(f"Escape, by the page's own key: closed {bool(d1)} ({why2})")
        by_hand("SH19", "with the flyout open press the real Escape key, and press once on the desktop: each closes it")
        time.sleep(0.4)
        fly_open(s)
        try:
            s.hook.ask({"js": "document.getElementById('t-quit').click(); return true", "view": "fly"}, 5)
        except Exception:
            pass                                         # the frame may end before it answers
        code = s.p.wait(10)
        eng = e.p.wait(15)
        log = s.log()
        q = " QUIT DeepNile quit by its owner" in log
        gone = " STATUS the icon taken away" in log
        ok &= code == 0 and eng == 0 and q and gone
        out.append(f"Quit DeepNile: the frame ended {code}, the engine {eng}, logged {q}, the item taken out of the bar {gone}")
        report("SH19", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        e.close()


def shm9():
    """139.4, 139.5: the short menu in English and in Arabic (the page's language changed while the frame runs), its
    layouts by the share state, the pause for an hour and Share again from the menu (the icon's look follows),
    Sharing opens the flyout, Open DeepNile shows the hidden window, Quit DeepNile ends the frame and the engine"""
    e, c = agreed_engine()
    s = None
    out, ok = [], True
    EN = {1: "Open DeepNile", 2: "Sharing…", 4: "Quit DeepNile", 5: "Pause sharing for an hour", 6: "Share again"}
    try:
        s = bg_frame(e, page="main/index.html")
        up(s)
        sharing = wait_for(lambda: status(s)["share"] == "sharing", 10)
        st = status(s)
        lay = menu_layout(st)
        words = {i["n"]: (i["title"], i["en"]) for i in st["menu"] if not i.get("separator")}
        en_ok = all(words.get(n) == (EN[n], EN[n]) for n in (1, 2, 4, 5)) and not st["menu_ar"] and not st["menu_rtl"]
        ok &= bool(sharing) and lay == [1, 2, 5, 3, 4] and en_ok and st["item"]["look"] == 0
        out.append(f"sharing {bool(sharing)}: the menu {lay} in English {en_ok}, the plain mark {st['item']['look'] == 0}")
        s.page.evaluate("() => { DNMain.look('ar', 'light'); return true; }")
        ar = wait_for(lambda: status(s)["menu_ar"], 10)
        st = status(s)
        aw = {i["n"]: (i["title"], i["en"]) for i in st["menu"] if not i.get("separator")}
        ar_ok = (menu_layout(st) == [1, 2, 5, 3, 4] and all(aw.get(n, ("", ""))[1] == EN[n] and aw[n][0] != EN[n] and ord(aw[n][0][0]) > 0x600 for n in (1, 2, 4, 5))
                 and "DeepNile" in aw[1][0] and "DeepNile" in aw[4][0] and st["menu_rtl"])
        ok &= bool(ar) and ar_ok
        out.append(f"the page in Arabic: the menu follows {bool(ar)}, each item in Arabic with its English kept and right to left {ar_ok} "
                   f"({'; '.join(aw[n][0] for n in sorted(aw))})")
        by_arabic = status_menu(s, aw[5][0]) if 5 in aw else {"found": False, "sent": False}      # by its Arabic title
        paused = wait_for(lambda: c.call("offer.why")["r"].get("reason") == "OWNER", 5)
        left = until_s(c.call("offer.why")["r"].get("until"))
        seen = wait_for(lambda: status(s)["share"] == "paused" and status(s)["item"]["look"] == 1, 5)
        lay2 = menu_layout(status(s))
        hour = left is not None and 3300 <= left <= 3700
        ok &= by_arabic["sent"] and bool(paused) and hour and bool(seen) and lay2 == [1, 2, 6, 3, 4]
        out.append(f"the menu's pause for an hour (sent {by_arabic['sent']}): the engine says OWNER {bool(paused)}, its until {None if left is None else round(left)} s on; "
                   f"the paused look {bool(seen)}, the menu {lay2}")
        s.page.evaluate("() => { DNMain.look('en', 'light'); return true; }")
        wait_for(lambda: not status(s)["menu_ar"], 10)
        gone = status_menu(s, EN[5])                      # the pause line is not in a paused menu
        again = status_menu(s, EN[6])
        resumed = wait_for(lambda: c.call("offer.why")["r"].get("reason") != "OWNER", 5)
        plain = wait_for(lambda: status(s)["share"] == "sharing" and status(s)["item"]["look"] == 0, 5)
        ok &= not gone["found"] and again["sent"] and bool(resumed) and bool(plain) and menu_layout(status(s)) == [1, 2, 5, 3, 4]
        out.append(f"back in English: no pause line while paused {not gone['found']}; Share again (sent {again['sent']}): resumed {bool(resumed)}, "
                   f"the plain mark {bool(plain)}")
        n0 = status(s)["item"]["menus"]
        status_press(s, "right")
        st = status(s)
        second_press = st["item"]["menus"] == n0 + 1 and not st["fly"]["shown"]
        ok &= second_press
        out.append(f"the secondary press builds the menu and opens no flyout: {second_press}")
        by_hand("SHM9", "press the icon with the right button, and with Control held: the short menu opens under it, in the page's "
                        "language (right to left in Arabic); the plain press never opens a menu (SI-I9)")
        sh_ = status_menu(s, EN[2])
        flown = wait_for(lambda: fly_shown(s), 10)
        ok &= sh_["sent"] and bool(flown)
        out.append(f"Sharing: the flyout opened {bool(flown)}")
        hidden0 = not s.win()["visible"]
        op = status_menu(s, EN[1])
        shown = wait_for(lambda: s.win()["visible"] and not fly_shown(s), 5)
        ok &= hidden0 and op["sent"] and bool(shown)
        out.append(f"Open DeepNile: the window was hidden {hidden0}, shown {bool(shown)}, the flyout closed ({status(s)['fly']['why']})")
        try:
            status_menu(s, EN[4])
        except Exception:
            pass                                         # the frame may end before it answers
        code = s.p.wait(10)
        eng = e.p.wait(15)
        q = " QUIT DeepNile quit by its owner" in s.log()
        ok &= code == 0 and eng == 0 and q
        out.append(f"the menu's Quit DeepNile: the frame ended {code}, the engine {eng}, logged {q}")
        report("SHM9", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        try:
            c.close()
        except Exception:
            pass                                         # the engine may be gone
        e.close()


def shm10():
    """139.10, SI-I8: in the background the window's close leaves the item and the press still opens the flyout; with the
    engine stopped the menu has no pause line, the look is plain and the flyout says DeepNile is not running"""
    e, c = agreed_engine()
    s = None
    out, ok = [], True
    try:
        s = bg_frame(e)
        up(s)
        second(e.data)
        wait_for(lambda: s.win()["visible"], 5)
        s.page.click("#w-close")
        hid = wait_for(lambda: not s.win()["visible"], 3)
        st = status(s)
        alive_ = s.p.poll() is None and e.p.poll() is None
        opened = fly_open(s)
        ok &= bool(hid) and st["item"]["made"] and st["item"]["visible"] and alive_ and opened
        out.append(f"the window's close hid it {bool(hid)}: the item still in the bar {st['item']['made'] and st['item']['visible']}, the frame and "
                   f"the engine go on {alive_}, the press opens the flyout {opened}")
        wait_for(lambda: status(s)["share"] == "sharing", 10)
        c.call("share.pause", {"for_s": 3600})
        paused = wait_for(lambda: status(s)["item"]["look"] == 1, 5)
        try:
            c.call("engine.quit")
        except Exception:
            pass
        eng = e.p.wait(15)
        unknown = wait_for(lambda: status(s)["share"] == "unknown", 10)
        st = status(s)
        down = wait_for(lambda: fly_js(s, "return DNE.state !== 'up' && !document.getElementById('t-down').hidden && document.getElementById('t-box').hidden"), 10)
        ok &= bool(paused) and eng == 0 and bool(unknown) and menu_layout(st) == [1, 2, 3, 4] and st["item"]["look"] == 0 and bool(down) and s.p.poll() is None
        out.append(f"paused from another program: the paused look {bool(paused)}; the engine stopped ({eng}): the share state not known "
                   f"{bool(unknown)}, the menu {menu_layout(st)}, the plain mark {st['item']['look'] == 0}, the flyout says it is not running "
                   f"{bool(down)}, the frame goes on {s.p.poll() is None}")
        report("SHM10", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        try:
            c.close()
        except Exception:
            pass                                         # the engine may be gone
        e.close()


def shm7():
    """the title bar's safety (77): window.routed across every frame this run started. 0 means AppKit gave every press in
    the title bar's strip to the page and the safety was never used; recorded in section 77's as-built note either way"""
    f = ROUTED["frames"]
    if not f:
        report("SHM7", False, "nothing to read: no frame ran before SHM7 in this run "
                              "(it reads the frames the other cases started: run it after them)")
        return
    r = ROUTED["routed"]
    never = r == 0 and ROUTED["lines"] == 0
    what = ("AppKit gave every press in the title bar's strip to the page; the safety was never used" if never
            else "AppKit's title bar would have taken them: the safety is in use")
    report("SHM7", True, f"{f} frames this run: the frame handed {r} presses to the page itself (the ROUTED line in {ROUTED['lines']} "
                         f"of their logs): {what}; for section 77's as-built note")


def shm8():
    """named, by hand (the notes' row is not a case: it says, it does not count): Writing Tools and the text
    substitutions in the question box, a quality question for the founder"""
    by_hand("SHM8", "Writing Tools offers nothing in the question box (select a text there: no Writing Tools item or button)")
    by_hand("SHM8", "with \"smart quotes\" on, type a straight quote in the question box and look at the text the page sends: "
                    "a text that differs is his question (section 77)")


# SHM7 last: it reads what the frames before it did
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
            good = len(kx) == 1 and len(wv) == (1 if want == "windows" else 0) and len(names) == (5 if want == "windows" else 4)
            ok &= good
            out.append(f"{lang}: {len(names)} lines, WebView2's {len(wv)}, KaTeX's {kx[0] if kx else None!r}")
        report("SH28", ok, "; ".join(out))
    finally:
        s.close()
        e.close()


# ---------------------------------------------------------------- the keyed invite link from outside (program-spec 140.5 to 140.7; round P143)
# Written on the PC with no Mac at hand: not run. On the Mac no command line carries a link (LaunchServices hands the
# address to application:openURLs:), so the suite gives each address through the hook's word `link`, which goes
# through the same function (with --test only). SH34 (a link that starts the frame) has no form here: it needs the
# bundle registered with LaunchServices and a real `open`, by hand at the end's trials (140.12).
LINK = "deepnile://friend/"
L_CODE = "613470952"                             # the suite's own digits: the code of no node
# A made-up invite's text: its form is right (the letter k and 120 base32 characters; the form byte 1) and no home
# ever made it. It is the reader's own selftest value (tools/engine/link.h).
L_INVITE = "k" + "afnfuws2" + "ljnfuws2" * 12 + "pbldievf" + "uws2ljnf"
# round P149 (program-spec 159): a frame's link message also carries the link's number, "n". The spies keep it apart
# (window.__ns, one for each message of window.__raw, null when a frame gave none), so that every case before SH43
# goes on comparing the message's other names exactly, with a frame of this round and with an older one
LINK_SPY = """() => { window.__raw = []; window.__lk = []; window.__ns = [];
    chrome.webview.addEventListener('message', ev => { const m = ev.data; if (m && m.shell === 'link') { const c = Object.assign({}, m); delete c.n; window.__raw.push(c); window.__ns.push(m.n === undefined ? null : m.n); } });
    DNE.onLink(l => window.__lk.push(l)); return true; }"""
LINK_TOOK = "a friend's link: its code goes to the page's field"
LINK_KEYED = "a friend's link (keyed): its invite goes to the page"
LINK_NOT_WHOLE = "a friend's link that is not whole: the page is told"
LINK_DROPPED = "an address from outside that is not a friend's link (%s): dropped"
# round P145 (the frame 0.1.12): the log's line when the page took a link and when a held one was dropped, each by
# the link's kind alone; the kinds in the log's words
LINK_PAGE_TOOK = "the page took the link (%s): the frame forgot it"
LINK_HOLD_DROPPED = "a link no page took was dropped after a test's hold of %d ms (%s)"
LINK_HOLD_SAID = "a held link is dropped after %d ms (a test: DN_TEST_LINK_HOLD_MS)"
K_CODE, K_KEYED, K_CREDITS = "a code's link", "a keyed link", "a credits link"
K_BAD, K_CBAD = "a friend's link that was not whole", "a credits link that was not whole"
KEYED_MSG = {"shell": "link", "kind": "friend", "invite": L_INVITE}
BAD_MSG = {"shell": "link", "kind": "friend", "bad": True}


def link_give(sh, address):
    """an address given to the frame as LaunchServices gives one, by the hook's word `link`. True when the hook took
    it; None when it did not answer (a frame before round P139 has no such word). A failure is never passed on as
    it came: the hook's own error would hold the address"""
    try:
        r = sh.hook.ask({"do": "link", "address": address})
        return bool(r and r.get("given"))
    except Exception:
        return None


def link_seen(sh, n, timeout=5):
    """the link messages the page has had from its frame, once there are N (or the time is up)"""
    wait_for(lambda: sh.page.evaluate("window.__raw.length") >= n, timeout)
    return sh.page.evaluate("window.__raw"), sh.page.evaluate("window.__lk")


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


def frames_out():
    """what the run's frames wrote to their own output (frames.txt), as text"""
    try:
        with open(os.path.join(OUT, "frames.txt"), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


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


def handed_on(lk):
    """what bridge.js handed the page's handler for the link messages, without their content: each one's kind and
    the names of what it carried (the pages' side is test_friends_ui's to judge, MW63; said here, not counted)"""
    return [(l.get("kind"), sorted(k for k, v in l.items() if v is not None and k != "kind")) if isinstance(l, dict) else None for l in lk]


NO_LINK_WORD = "the hook's word `link` did not answer: nothing could be given (needs a frame of round P143 or later, named by DN_SHELL)"


def sh33():
    """140.5, a keyed link handed to the running frame (the hook's word `link`, the same function as
    application:openURLs:): `deepnile://friend/<the 121 characters>` (139 bytes, the most a frame reads: LK-I13);
    the frame, hidden in the background, shows its window; its page gets exactly {"shell":"link","kind":"friend",
    "invite":"<the 121 characters>"} (LK-I11: the text, never an address); the page's link_taken makes the frame
    forget it (a later hello_state brings no second message, LK-I12); a second keyed link, all of it in capitals,
    comes to the page in lower case; a code's link after them still gives its nine digits (LK-I14: the two never
    read as each other); the frame's log has the keyed line twice and the code's once, and no run of 20 characters
    of the text; no other log of the data folder has one"""
    e = Engine().start()
    s = bg_frame(e)
    try:
        s.page.evaluate(LINK_SPY)
        w = s.win()
        hid = not w["visible"] and w["hidden"]
        gave = link_give(s, LINK + L_INVITE)
        if gave is None:
            report("SH33", False, NO_LINK_WORD)
            return
        shown = bool(wait_for(lambda: s.win()["visible"], 5))
        raw, lk = link_seen(s, 1)
        first = raw == [KEYED_MSG]
        time.sleep(0.5)                                # the page's link_taken reaches the frame
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
        time.sleep(1.0)
        forgot = s.page.evaluate("window.__raw.length") == 1
        gave2 = link_give(s, (LINK + L_INVITE).upper())
        raw2, _ = link_seen(s, 2)
        second_ = raw2[1:] == [KEYED_MSG]
        gave3 = link_give(s, LINK + L_CODE)
        raw3, lk3 = link_seen(s, 3)
        code = raw3[2:] == [{"shell": "link", "kind": "friend", "code": L_CODE}]
        log = s.log()
        lines = (log.count(LINK_KEYED), log.count(LINK_TOOK), log.count(LINK_NOT_WHOLE))
        leak = invite_pieces(log) + invite_pieces(logs_beside(e.data)) + invite_pieces(frames_out())
        words = [x for x in ("deepnile:", "friend/") if x in log.lower()]
        still = s.p.poll() is None
        ok = hid and gave and shown and first and forgot and bool(gave2) and second_ and bool(gave3) and code and lines == (2, 1, 0) and not leak and not words and still
        report("SH33", ok, f"the frame hidden {hid}; a keyed link given by the hook {gave}: the window shown {shown}, the page got the kind and the 121 characters and nothing else {first} "
                           f"({len(raw)} message); after its link_taken a hello_state brought no second {forgot}; a second keyed link, in capitals, came in lower case {second_}; "
                           f"a code's link after them gave its nine digits {code}; the log's lines (keyed, a code's, not whole) {lines}; runs of 20 characters of the text in the logs "
                           f"and the frames' output: {leak}; of an address in the frame's log: {words or 'nothing'}; the frame goes on {still}; "
                           f"what bridge.js handed on (said, not counted): {handed_on(lk3)}")
    finally:
        s.close()
        e.close()


def sh35():
    """140.5, LK-I13 and 137.5 for the long form. An address of 140 bytes is dropped as `long` before it is read: a
    whole keyed link with one more character, and a code's link filled to 140 bytes; the log has the one line with
    the reader's word for each, the hidden window stays hidden and the page gets nothing. A keyed link that is not
    whole is the other thing: one character outside base32 (a digit 1) in its 121, and one of 120 characters: the
    window is shown and the page is told twice that a link is not whole, {"shell":"link","kind":"friend",
    "bad":true}, with nothing of the text. Nothing is taken as an invite, and the log has no run of 20 characters
    of the text"""
    e = Engine().start()
    s = bg_frame(e)
    try:
        s.page.evaluate(LINK_SPY)
        w = s.win()
        hid = not w["visible"] and w["hidden"]
        longs = [("a whole keyed link and one character more", LINK + L_INVITE + "a"), ("a code's link filled to 140 bytes", LINK + L_CODE + "0" * 113)]
        sizes = [len(a) for _, a in longs]
        ends = []
        for _, address in longs:
            before = s.log().count(LINK_DROPPED % "long")
            gave = link_give(s, address)
            if gave is None:
                report("SH35", False, NO_LINK_WORD)
                return
            wait_for(lambda: s.log().count(LINK_DROPPED % "long") > before, 3)
            ends.append((gave, s.log().count(LINK_DROPPED % "long") - before))
        time.sleep(1.0)
        hidden = not s.win()["visible"]
        raw0 = s.page.evaluate("window.__raw")
        log = s.log()
        quiet = LINK_KEYED not in log and LINK_TOOK not in log and LINK_NOT_WHOLE not in log
        bad = [f"{name}: given {g}, its line {n}" for (name, _), (g, n) in zip(longs, ends) if not g or n != 1]
        # a keyed link that is not whole: the page is told
        gave1 = link_give(s, LINK + L_INVITE[:5] + "1" + L_INVITE[6:])
        shown = bool(wait_for(lambda: s.win()["visible"], 5))
        raw1, _ = link_seen(s, 1)
        gave2 = link_give(s, LINK + L_INVITE[:120])
        raw2, lk2 = link_seen(s, 2)
        not_whole = len(raw1) == 1 and raw2 == [BAD_MSG] * 2
        log = s.log()
        leak = invite_pieces(log) + invite_pieces(logs_beside(e.data)) + invite_pieces(frames_out())
        ok = hid and sizes == [140, 140] and not bad and hidden and raw0 == [] and quiet and bool(gave1) and bool(gave2) and shown and not_whole \
            and log.count(LINK_NOT_WHOLE) == 2 and LINK_KEYED not in log and not leak
        report("SH35", ok, f"with a hidden frame, {len(longs)} addresses of {sizes} bytes: " + ("each dropped with its one line and the reader's word `long`" if not bad else " | ".join(bad)) +
                           f"; the window still hidden {hidden}, the page got {len(raw0)} messages, nothing taken {quiet}; a keyed link with a character outside base32 and one of 120 "
                           f"characters: the window shown {shown}, the page told twice that a link was not whole, with nothing of the text {not_whole} ({len(raw2)} messages); "
                           f"the log's not-whole line {log.count(LINK_NOT_WHOLE)} times, the keyed line {log.count(LINK_KEYED)}; runs of 20 characters of the text in the logs and the "
                           f"frames' output: {leak}; what bridge.js handed on (said, not counted): {handed_on(lk2)}")
    finally:
        s.close()
        e.close()


def sh36():
    """140.6 and LK-I12: an invite's text is in no log and no file. One data folder is given everything SH33 and
    SH35 give theirs: a keyed link, the same in capitals, an address of 140 bytes that holds the whole text, a keyed
    link with a character outside base32 and one cut to 120 characters. Then the frame's log has the exact line
    "a friend's link (keyed): its invite goes to the page" twice and no run of 20 characters of the text, in either
    case; every line of it that speaks of a link is one of the frame's fixed lines; the other logs of the folder and
    the frames' own output have no run; and no file under the data folder has one (read as bytes, and as UTF-16)"""
    e = Engine().start()
    s = bg_frame(e)
    try:
        s.page.evaluate(LINK_SPY)
        gave = [link_give(s, a) for a in
                (LINK + L_INVITE, (LINK + L_INVITE).upper(), LINK + L_INVITE + "a", LINK + L_INVITE[:5] + "1" + L_INVITE[6:], LINK + L_INVITE[:120])]
        if None in gave:
            report("SH36", False, NO_LINK_WORD)
            return
        raw, _ = link_seen(s, 4)
        came = raw == [KEYED_MSG, KEYED_MSG, BAD_MSG, BAD_MSG]
        time.sleep(1.0)
        log = s.log()
        # round P145: a frame of that round also says, by its kind alone, that the page took each link (fixed lines too)
        fixed = (LINK_KEYED, LINK_NOT_WHOLE, LINK_DROPPED % "long", LINK_PAGE_TOOK % K_KEYED, LINK_PAGE_TOOK % K_BAD)
        spoke = [ln for ln in log.splitlines() if " LINK " in ln or "friend's link" in ln]
        other = sum(1 for ln in spoke if not any(ln.endswith(x) for x in fixed))
        counts = (log.count(LINK_KEYED), log.count(LINK_NOT_WHOLE), log.count(LINK_DROPPED % "long"))
        leak = invite_pieces(log)
        beside = invite_pieces(logs_beside(e.data)) + invite_pieces(frames_out())
        held, unread = files_with_invite(e.data)
        ok = gave == [True] * 5 and came and counts == (2, 2, 1) and other == 0 and not leak and not beside and not held
        report("SH36", ok, f"five addresses given by the hook {gave}; the page got the text twice and \"not whole\" twice {came}; the frame's log: the keyed line, the not-whole line and "
                           f"the dropped one's {counts} times, {len(spoke)} lines speak of a link and {other} of them are not the frame's fixed lines; runs of 20 characters of the text "
                           f"in it: {leak}; in the folder's other logs and the frames' output: {beside}; files of the data folder that hold one: {held or 'none'} ({unread} could not be read)")
    finally:
        s.close()
        e.close()


# ---------------------------------------------------------------- the rest of M3b (program-spec 141; round P144)
# Written on the PC with no Mac at hand and not run. The hook's words clip, place, move, zoom, panel and panel_end are
# hook.inc's (141.7); a frame older than 0.1.11 answers "unknown" to them and each case says so.

WORDS = ("abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid "
         "acoustic acquire across act action actor actress actual").split()
DISTINCT = ["abandon", "ability", "absorb", "abstract", "absurd", "accident", "accuse", "achieve", "acoustic", "acquire", "actress"]
FILL = "() => { DNSheet.fill(" + json.dumps(WORDS) + ", DNWords, 'en'); return !!document.getElementById('sheet-page'); }"
MARKS = ("org.nspasteboard.ConcealedType", "org.nspasteboard.TransientType")
NO_M3B = "the hook's word `%s` did not answer (needs a frame of round P144 or later, named by DN_SHELL)"


def hook_word(s, word, **more):
    """one of 141.7's words, or None when the frame does not know it"""
    try:
        return s.hook.ask(dict({"do": word}, **more))
    except RuntimeError:
        return None


def squash(t):
    return re.sub(r"\s+", "", t or "")


def in_order(text, words):
    at = 0
    for w in words:
        k = text.find(w, at)
        if k < 0:
            return False
        at = k + len(w)
    return True


PDF_JS = """ObjC.import('Quartz');
function run(argv) {
  const d = $.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(argv[0]));
  if (d.isNil()) return JSON.stringify({pages: 0, box: null, text: ''});
  const b = d.pageAtIndex(0).boundsForBox(0);
  return JSON.stringify({pages: Number(d.pageCount), box: [b.size.width, b.size.height], text: ObjC.unwrap(d.string) || ''});
}"""


def pdf_info(path):
    """a PDF's pages, its first page's media box in points and its text, by macOS's own PDFKit through osascript (no
    PDF tool is installed for the suite)"""
    r = cmd(["osascript", "-l", "JavaScript", "-e", PDF_JS, path], timeout=30)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"pages": 0, "box": None, "text": "", "err": (r.stderr or "")[-200:]}


def pb_keep():
    """the owner's pasteboard before a check that writes to it: (may the check go on, what to put back, why not).
    Plain text or nothing is kept and put back; anything else is left untouched and the check is not made (as SHM2)"""
    kinds = pb_kinds()
    other = [k for k in kinds or [] if k not in PLAIN]
    if kinds is None:
        return False, None, "the owner's pasteboard cannot be read (osascript)"
    if other:
        return False, None, f"the owner's pasteboard holds {other}, which pbpaste and pbcopy cannot keep and put back the same"
    return True, (pb_read() if kinds else None), ""


def pb_back(saved):
    return (pb_clear() and pb_kinds() == []) if saved is None else (pb_write(saved) and pb_read() == saved)


def shm11():
    """31 on the Mac (141.2; MB-I1, MB-I2): the copy puts the words on the general pasteboard as text with nspasteboard.org's
    two marks in the same write; no word in the log; the timed wipe empties it and tells the page; a copy over it is
    left; clear_secret wipes; an empty text and one over 1,000 characters are refused; the frame's end wipes. The
    owner's own pasteboard text is kept first and put back after"""
    e = Engine().start()
    s = Shell(e.data, extra=["--test-clip-ms", "1500"]).start()
    text = " ".join(WORDS)
    out, ok = [], True
    go, saved, why = pb_keep()
    restore = go
    try:
        up(s)
        if hook_word(s, "clip") is None:
            report("SHM11", False, NO_M3B % "clip")
            return
        if not go:
            report("SHM11", False, f"not checked: {why}: left untouched (copy a plain text, or nothing, before the run)")
            return
        s.page.evaluate("() => { window.__wiped = []; DNE.onWiped(w => window.__wiped.push(w)); return true; }")
        r = s.page.evaluate(f"DNE.copySecret({json.dumps(text)})")
        cl = hook_word(s, "clip")
        held = pb_read()
        marks = [m for m in MARKS if m in cl["kinds"]]
        a = r.get("ok") is True and r.get("wipe_s") == 1.5 and held == text.encode() and len(marks) == 2 and "public.utf8-plain-text" in cl["kinds"] \
            and cl["waiting"] is True and cl["kept"] == cl["now"] and f"CLIP copied {len(text)} characters" in s.log()
        ok &= a
        out.append(f"the copy: {r}; the pasteboard's kinds {cl['kinds']}: the two marks {len(marks) == 2}, the words as text {held == text.encode()}, "
                   f"the count kept {cl['kept'] == cl['now']}")
        wiped = wait_for(lambda: "CLIP wiped (a minute passed)" in s.log(), 4)
        after = pb_read()
        told = js_ok(s.page, "window.__wiped.length === 1 && window.__wiped[0] === true", 3000)
        b = bool(wiped) and after == b"" and told and hook_word(s, "clip")["waiting"] is False
        ok &= b
        out.append(f"the timed wipe: logged {bool(wiped)}, the pasteboard then empty {after == b''}, the page told {told}")
        s.page.evaluate(f"DNE.copySecret({json.dumps(text)})")
        over = b"DeepNile copy check 43"
        wrote = pb_write(over)                        # another program's copy over the frame's
        left = wait_for(lambda: "CLIP left (replaced)" in s.log(), 4)
        still = pb_read() == over
        told2 = js_ok(s.page, "window.__wiped.length === 2 && window.__wiped[1] === false", 3000)
        c_ = wrote and bool(left) and still and told2
        ok &= c_
        out.append(f"a copy, then another program's copy over it: left {bool(left)}, the other text still there {still}, the page told false {told2}")
        s.page.evaluate(f"DNE.copySecret({json.dumps(text)})")
        s.page.evaluate("() => { DNE.clearSecret(); return true; }")
        cleared = wait_for(lambda: "CLIP wiped (the words step ended)" in s.log(), 3)
        gone = pb_read() == b""
        r0 = s.page.evaluate("DNE.copySecret('')")
        r1 = s.page.evaluate("DNE.copySecret('x'.repeat(1001))")
        none = pb_read() == b""
        d_ = bool(cleared) and gone and r0.get("ok") is False and r1.get("ok") is False and "wipe_s" not in r0 and none
        ok &= d_
        out.append(f"clear_secret wiped {bool(cleared)}; an empty text {r0}, 1,001 characters {r1}, nothing put on the pasteboard {none}")
        s.page.evaluate(f"DNE.copySecret({json.dumps(text)})")
        held2 = pb_read() == text.encode()
        s.close()
        end = "CLIP wiped (the frame ended)" in s.log() and pb_read() == b""
        words = [x for x in DISTINCT if x in s.log()]
        e_ = held2 and end and not words
        ok &= e_
        out.append(f"a copy, then the frame's end: wiped {end}; the words in the frame's log: {words or 'none'}")
        restore = False
        back = pb_back(saved)
        ok &= back
        out.append(f"the owner's pasteboard as it was before {back}")
        report("SHM11", ok, "; ".join(out))
    finally:
        s.close()
        if restore:                                   # a case that broke still puts the owner's pasteboard back
            pb_back(saved)
        e.close()


def sheet_async(s, what, extra=None):
    s.page.evaluate("() => { window.__sheet = null; DNE.sheet(" + json.dumps(what) + ", " + json.dumps(extra or {}) + ").then(m => window.__sheet = m); return true; }")


def sheet_answer(s, timeout_ms=30000):
    wait_js(s.page, "window.__sheet !== null", timeout_ms)
    return s.page.evaluate("window.__sheet")


def panel_open(s, kind, timeout=10):
    return wait_for(lambda: (hook_word(s, "panel") or {}).get("open") and hook_word(s, "panel")["kind"] == kind and hook_word(s, "panel"), timeout)


def shm12():
    """32 on the Mac (141.3; MB-I3, MB-I4): the PDF through --test-pdf-dir (one A4 page, the 24 words in order and the
    four lines, read back by PDFKit); Show in folder; a place in a cloud folder (--test-cloud) named first, nothing
    written, then written by the owner's choice; the real save panel opens with the sheet's name and its Cancel is
    answered cancelled, a second sheet message meanwhile ignored; the print under --test opens no window; no word in
    the log. By hand: the real panel's Save (it would write into the owner's Downloads) and the real print panel"""
    e, c = agreed_engine()
    c.close()
    pdfdir = tempdir("p144-pdf-")
    cloud = tempdir("p144-cloud-")
    out, ok = [], True
    logs = ""
    s = Shell(e.data, page="main/index.html", extra=["--test-pdf-dir", pdfdir]).start()
    try:
        up(s)
        if hook_word(s, "panel") is None:
            report("SHM12", False, NO_M3B % "panel")
            return
        s.page.evaluate(FILL)
        lines = [s.page.evaluate(f"DNWords('s.l{i}')") for i in (1, 2, 3, 4)]
        r = s.page.evaluate("DNE.sheet('sheet_pdf', {title: 'Save as PDF'})", timeout=60)
        f = os.path.join(pdfdir, "DeepNile recovery sheet.pdf")
        info = pdf_info(f) if os.path.exists(f) else {"pages": 0, "box": None, "text": ""}
        a4 = info["box"] is not None and abs(info["box"][0] - 595) <= 2 and abs(info["box"][1] - 842) <= 2
        words = in_order(info["text"], WORDS)
        four = all(squash(x) in squash(info["text"]) for x in lines)
        only = sorted(os.listdir(pdfdir)) == ["DeepNile recovery sheet.pdf"]
        a = r.get("ok") is True and r.get("name") == "DeepNile recovery sheet.pdf" and info["pages"] == 1 and a4 and words and four and only \
            and hook_word(s, "panel")["pdfs"] == 1
        ok &= a
        out.append(f"the PDF: {r}; {info['pages']} page of {info['box']} points, the 24 words in order {words}, the four lines {four} "
                   f"({len(info['text'])} characters read), nothing else in the folder {only}")
        sh = s.page.evaluate("DNE.sheet('sheet_show')")
        b = sh.get("ok") is True and sh.get("do") == "show" and "show in folder asked" in s.log()
        ok &= b
        out.append(f"Show in folder: {sh}")
        pr = s.page.evaluate("DNE.sheet('sheet_print')", timeout=30)
        p_ = pr.get("ok") is True and pr.get("do") == "print" and "print asked (a test: no print window)" in s.log() and hook_word(s, "panel")["prints"] == 0
        ok &= p_
        out.append(f"the print under --test: {pr}, no print window")
    finally:
        s.close()
        logs += s.log()
    s = Shell(e.data, page="main/index.html", extra=["--test-pdf-dir", cloud, "--test-cloud", cloud]).start()
    try:
        up(s)
        s.page.evaluate(FILL)
        r0 = s.page.evaluate("DNE.sheet('sheet_pdf_anyway')", timeout=30)   # nothing waits yet
        r1 = s.page.evaluate("DNE.sheet('sheet_pdf', {title: 'Save as PDF'})", timeout=30)
        none_yet = not os.path.exists(os.path.join(cloud, "DeepNile recovery sheet.pdf"))
        waits = hook_word(s, "panel")["cloud_waits"]
        r2 = s.page.evaluate("DNE.sheet('sheet_pdf_anyway')", timeout=60)
        there = os.path.exists(os.path.join(cloud, "DeepNile recovery sheet.pdf"))
        c_ = r0.get("ok") is False and r1.get("cloud") is True and r1.get("ok") is False and none_yet and waits and r2.get("ok") is True and there \
            and "inside a cloud folder, the owner's choice" in s.log()
        ok &= c_
        out.append(f"Save here anyway with nothing waiting: {r0}; a place in a cloud folder: {r1}, nothing written yet {none_yet}; Save here anyway: {r2}, written {there}")
    finally:
        s.close()
        logs += s.log()
    s = Shell(e.data, page="main/index.html").start()
    try:
        up(s)
        s.page.evaluate(FILL)
        sheet_async(s, "sheet_pdf", {"title": "Save as PDF"})
        p1 = panel_open(s, "pdf")
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'sheet_print'}); return true; }")   # ignored while one is open
        time.sleep(0.6)
        still = sheet_answer_now(s) is None and (hook_word(s, "panel") or {}).get("open") is True
        ended = hook_word(s, "panel_end", ok=False)
        m1 = sheet_answer(s)
        closed = wait_for(lambda: not hook_word(s, "panel")["open"] and not hook_word(s, "panel")["sheet_busy"], 5)
        d_ = bool(p1) and p1["name"] == "DeepNile recovery sheet.pdf" and still and ended["was_open"] and m1.get("cancelled") is True \
            and m1.get("ok") is False and m1.get("do") == "pdf" and bool(closed) and hook_word(s, "panel")["pdfs"] == 0
        ok &= d_
        out.append(f"the real save panel: open {bool(p1)} with the name {p1['name'] if p1 else None!r}; a print asked meanwhile ignored {still}; "
                   f"its Cancel gave {m1}")
    finally:
        s.close()
        logs += s.log()
    words = [x for x in DISTINCT if x in logs]
    ok &= not words
    out.append(f"the words in the frames' logs: {words or 'none'}")
    shutil.rmtree(pdfdir, ignore_errors=True)
    shutil.rmtree(cloud, ignore_errors=True)
    e.close()
    report("SHM12", ok, "; ".join(out))
    by_hand("SHM12", "the real panel's Save (the PDF lands where the owner chose, one A4 page, the grounds drawn), a place in iCloud Drive "
                     "(named first), and the real print panel (a frame without --test): its Cancel, and one printed page")


def sheet_answer_now(s):
    return s.page.evaluate("window.__sheet")


def save_async(s, name):
    s.page.evaluate("() => { window.__save = null; const f = ev => { if (ev.data && ev.data.shell === 'save_as') { chrome.webview.removeEventListener('message', f); window.__save = ev.data; } };"
                    " chrome.webview.addEventListener('message', f); chrome.webview.postMessage({shell: 'save_as', name: " + json.dumps(name) + ", title: 'Save'}); return true; }")


def save_answer(s, timeout_ms=30000):
    wait_js(s.page, "window.__save !== null", timeout_ms)
    return s.page.evaluate("window.__save")


def shm13():
    """38 and 44 on the Mac (141.4, 141.5; MB-I5): save-as through --test-save-dir, the page's name made a file's name
    (a path's separators and a colon become '-', none: DeepNile.txt); each fixed link logged with its address (Arabic
    too), nothing opened; an unknown word, an address and Windows' two Settings pages refused; the page told this
    system opens none of its own pages; copy_address logged, the pasteboard untouched; the real save panel: its Save
    answers a path in the owner's Downloads and writes nothing, its Cancel answers cancelled, a second save-as while
    it is open answers cancelled at once"""
    e = Engine().start()
    sd = tempdir("p144-save-")
    out, ok = [], True
    s = Shell(e.data, extra=["--test-save-dir", sd]).start()
    try:
        up(s)
        if hook_word(s, "panel") is None:
            report("SHM13", False, NO_M3B % "panel")
            return
        got = []
        for name in ("DeepNile diagnostics.txt", "../../etc/pass:wd", "", ".."):
            save_async(s, name)
            got.append(save_answer(s).get("path"))
        want_names = ["DeepNile diagnostics.txt", "..-..-etc-pass-wd", "DeepNile.txt", "DeepNile.txt"]
        a = got == [os.path.join(sd, n) for n in want_names] and os.listdir(sd) == []
        ok &= a
        out.append(f"--test-save-dir: {[os.path.basename(g or '') for g in got]} (as expected {a}; the frame wrote nothing)")
        s.page.evaluate("() => { window.__links = []; chrome.webview.addEventListener('message', ev => { if (ev.data && ev.data.shell === 'links') window.__links.push(ev.data); });"
                        " chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
        told = js_ok(s.page, "window.__links.length >= 1 && Array.isArray(window.__links[0].system) && window.__links[0].system.length === 0", 3000)
        before = pb_kinds(), pb_read()
        for what in ("community", "status", "guide", "guide-sharing", "guide-privacy", "guide-wrong", "legal"):
            s.page.evaluate("() => { chrome.webview.postMessage({shell: 'open', what: " + json.dumps(what) + ", ar: false}); return true; }")
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'open', what: 'guide', ar: true}); return true; }")
        for what in ("evil", "https://example.org/", "datetime", "driver"):
            s.page.evaluate("() => { chrome.webview.postMessage({shell: 'open', what: " + json.dumps(what) + ", ar: false}); return true; }")
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'copy_address'}); return true; }")
        time.sleep(0.8)
        lg = s.log()
        want = ["OPENED community https://community.deepnile.org/ (a test", "OPENED status https://deepnile.net/status/ (a test",
                "OPENED guide https://docs.deepnile.org/guide/ (a test", "OPENED guide-sharing https://docs.deepnile.org/guide/sharing/ (a test",
                "OPENED guide-privacy https://docs.deepnile.org/guide/privacy/ (a test",
                "OPENED guide-wrong https://docs.deepnile.org/guide/when-something-goes-wrong/ (a test", "OPENED legal https://deepnile.com/legal/ (a test",
                "OPENED guide https://docs.deepnile.org/ar/guide/ (a test", "REFUSED a link the frame does not know: evil",
                "REFUSED a link the frame does not know: https://example.org/",
                "REFUSED a link this system has no address for: datetime", "REFUSED a link this system has no address for: driver",
                "COPIED the support address (a test: the clipboard untouched)"]
        missing = [x for x in want if x not in lg]
        same_pb = (pb_kinds(), pb_read()) == before
        b = not missing and told and same_pb and hook_word(s, "panel")["links"] == 8
        ok &= b
        out.append(f"Help's links: {len(want) - len(missing)} of {len(want)} lines as expected" + (f", missing {missing}" if missing else "")
                   + f"; the page told no system pages {told}; the pasteboard untouched {same_pb}")
    finally:
        s.close()
    s = Shell(e.data).start()
    try:
        up(s)
        name = f"DeepNile check {os.getpid()}.txt"    # a name no file of the owner's has: the panel asks nothing
        dl = os.path.join(os.path.expanduser("~"), "Downloads", name)
        save_async(s, name)
        p1 = panel_open(s, "save")
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'save_as', name: 'second.txt', title: 'Save'}); return true; }")
        r_second = save_answer(s, 5000)               # save_async's listener takes the first answer: the second ask's, cancelled at once
        still = (hook_word(s, "panel") or {}).get("open") is True and hook_word(s, "panel")["name"] == name
        s.page.evaluate("() => { window.__save = null; const f = ev => { if (ev.data && ev.data.shell === 'save_as') { chrome.webview.removeEventListener('message', f); window.__save = ev.data; } };"
                        " chrome.webview.addEventListener('message', f); return true; }")   # listens again, for the open panel's own answer
        ended = hook_word(s, "panel_end", ok=True)
        r1 = save_answer(s)
        c_ = bool(p1) and p1["name"] == name and r_second.get("cancelled") is True and still and ended["was_open"] \
            and r1.get("path") is not None and os.path.basename(r1["path"]) == name and os.path.realpath(r1["path"]) == os.path.realpath(dl) and not os.path.exists(dl)
        ok &= c_
        out.append(f"the real save panel: open {bool(p1)} with the name {p1['name'] if p1 else None!r}; a second save-as meanwhile {r_second}, the panel still open {still}; "
                   f"its Save gave {r1}, nothing written there {not os.path.exists(dl)}")
        save_async(s, name)
        p2 = panel_open(s, "save")
        hook_word(s, "panel_end", ok=False)
        r2 = save_answer(s)
        d_ = bool(p2) and r2.get("cancelled") is True and "path" not in r2
        ok &= d_
        out.append(f"its Cancel: {r2}")
    finally:
        s.close()
        shutil.rmtree(sd, ignore_errors=True)
        e.close()
    report("SHM13", ok, "; ".join(out))


def kept(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return None


def place_of(s):
    return hook_word(s, "place")


def rect_of(k):
    return [k["x"], k["y"], k["w"], k["h"]] if k else None


def spot(pl, dx, dy, w, h):
    """a rectangle in the main screen's work area, in the kept file's coordinates (whole points)"""
    wx, wy, ww, wh = pl["screens"][0]["work"]
    return [int(wx + dx), int(wy + dy), int(min(w, ww - dx)), int(min(h, wh - dy))]


def in_reach(r, screens):
    """MB-I6: the window fits a work area and 120 by 16 points of its top strip (32 high) lie in it"""
    for sc in screens:
        wx, wy, ww, wh = sc["work"]
        iw = min(r[0] + r[2], wx + ww) - max(r[0], wx)
        ih = min(r[1] + 32, wy + wh) - max(r[1], wy)
        if r[2] <= ww and r[3] <= wh and iw >= 120 and ih >= 16:
            return True
    return False


def main_frame(data, extra=()):
    s = Shell(data, page="main/index.html", extra=list(extra)).start()
    up(s)
    wait_for(lambda: s.win()["visible"], 5)
    return s


def sh22():
    """43 on the Mac (141.6; WP-I2, WP-I4, WP-I5, MB-I8): a move and a resize kept for the next start, half a second after
    they stop (nothing written at once), in the file's own coordinates; zoomed kept with the rectangle before it, the
    next start zoomed and its restore at the kept rectangle; started in the background, zoomed at its first show;
    macOS's own restoration off. The frames open on the owner's real screen (no test screens on the Mac)"""
    e, c = agreed_engine()
    c.close()
    wj = os.path.join(e.data, "window.json")
    out, ok = [], True
    s = None
    try:
        s = main_frame(e.data)
        pl = place_of(s)
        if pl is None:
            report("SH22", False, NO_M3B % "place")
            return
        time.sleep(1.2)                              # the first show's own changes settle (and may be kept)
        want = spot(pl, 90, 70, 1000, 700)
        hook_word(s, "move", x=want[0], y=want[1], w=want[2], h=want[3])
        at_once = rect_of(kept(wj)) == want          # 500 ms must pass first
        k1 = wait_for(lambda: rect_of(kept(wj)) == want, 4)
        f1 = kept(wj)
        a = not at_once and bool(k1) and f1.get("v") == 1 and f1.get("dpi") == 96 and f1.get("max") is False and "PLACE kept (the place or the size changed)" in s.log() \
            and pl["restorable"] is False
        ok &= a
        out.append(f"moved and sized to {want}: written at once {at_once}, kept after half a second {f1}; macOS's own restoration off {pl['restorable'] is False}")
        n = place_of(s)["writes"]
        time.sleep(1.2)
        quiet = place_of(s)["writes"] == n
        s.close()
        s = main_frame(e.data)
        w1 = place_of(s)["window"]
        b = quiet and w1 == want and f"PLACE opened at the kept place: {want[0]},{want[1]} {want[2]}x{want[3]}" in s.log()
        ok &= b
        out.append(f"nothing written again while nothing changed {quiet}; the next start at {w1}")
        hook_word(s, "zoom")
        z = wait_for(lambda: s.win()["maximized"], 4)
        k2 = wait_for(lambda: (kept(wj) or {}).get("max") is True, 4)
        f2 = kept(wj)
        s.close()
        s = main_frame(e.data)
        mx = wait_for(lambda: s.win()["maximized"], 5)
        hook_word(s, "zoom")
        back = wait_for(lambda: not s.win()["maximized"] and place_of(s)["window"] == want, 5)
        wr = place_of(s)["window"]
        k3 = wait_for(lambda: (kept(wj) or {}).get("max") is False and rect_of(kept(wj)) == want, 4)
        hook_word(s, "zoom")
        k4 = wait_for(lambda: (kept(wj) or {}).get("max") is True and rect_of(kept(wj)) == want, 4)
        s.close()
        c_ = bool(z) and bool(k2) and rect_of(f2) == want and bool(mx) and bool(back) and bool(k3) and bool(k4)
        ok &= c_
        out.append(f"zoomed: kept {f2} (the rectangle before it {rect_of(f2) == want}); the next start zoomed {bool(mx)}, its restore at the kept "
                   f"rectangle {bool(back)}" + ("" if back else f" (restored to {wr})") + f", kept so {bool(k3)}, zoomed again and kept {bool(k4)}")
        s = bg_frame(e, page="main/index.html")
        hidden = not s.win()["visible"]
        before = kept(wj)
        second(e.data)
        bg = wait_for(lambda: s.win()["visible"] and s.win()["maximized"], 6)
        d_ = hidden and bool(bg) and kept(wj) == before
        ok &= d_
        out.append(f"started in the background (hidden {hidden}): zoomed at its first show {bool(bg)}, the kept file untouched while hidden {kept(wj) == before}")
        if not ok:
            out.append("the frame said: " + " | ".join(ln[-170:] for ln in s.log().splitlines() if " PLACE " in ln)[-1500:])
        report("SH22", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        e.close()


BAD_PLACES = [("{not json", "the kept place is not readable JSON"),
              ('{"v":2,"x":100,"y":100,"w":1000,"h":700,"dpi":96,"max":false}', "the kept place is of another version"),
              ('{"v":1,"x":1e9,"y":100,"w":1000,"h":700,"dpi":96,"max":false}', "the kept place's x is missing or out of range"),
              ('{"v":1,"x":100,"y":100,"w":0,"h":700,"dpi":96,"max":false}', "the kept place has no size"),
              ('{"v":1,"x":100,"y":100,"w":1000,"h":700,"dpi":20,"max":false}', "the kept place's dpi is out of range"),
              ('{"v":1,"x":100,"y":100,"w":1000,"h":700,"dpi":96}', "the kept place does not say whether it was maximized")]


def sh23():
    """43's steps on the Mac's real screens (141.6; WP-I2, WP-I3, MB-I6): a kept place off every screen opens centred in
    the main screen's work area at the kept size; one larger than the work area is cut to it; one smaller than the
    frame's least opens 760 by 540; one whose top strip is above the screen is moved into reach; a file as Windows'
    frame writes it (dpi 144) is read; a file that cannot be used opens as with none, its reason logged, and the next
    change writes a good one. Windows' test screens (--test-monitors) have no form here: the pure rule's cases on two
    screens are shell_pure.h's selftest's"""
    e, c = agreed_engine()
    c.close()
    wj = os.path.join(e.data, "window.json")
    out, ok = [], True
    s = None
    try:
        s = main_frame(e.data)
        pl = place_of(s)
        if pl is None:
            report("SH23", False, NO_M3B % "place")
            return
        screens = pl["screens"]
        wx, wy, ww, wh = screens[0]["work"]
        s.close()
        kw, kh = int(min(1000, ww)), int(min(700, wh))
        centred = [math.floor(wx + (ww - kw) / 2 + 0.5), math.floor(wy + (wh - kh) / 2 + 0.5), kw, kh]
        cases = [("off every screen", {"x": -60000, "y": -60000, "w": kw, "h": kh, "dpi": 96}, centred),
                 ("off every screen, as Windows writes it", {"x": 70000, "y": 70000, "w": kw, "h": kh, "dpi": 144}, centred),
                 ("larger than the work area", {"x": int(wx), "y": int(wy), "w": int(ww) + 900, "h": int(wh) + 900, "dpi": 96}, [int(wx), int(wy), int(ww), int(wh)]),
                 ("smaller than the frame's least", {"x": int(wx) + 40, "y": int(wy) + 40, "w": 300, "h": 200, "dpi": 96},
                  [int(wx) + 40, int(wy) + 40, int(min(760, ww)), int(min(540, wh))]),
                 ("its top strip above the screen", {"x": int(wx) + 40, "y": int(wy) - 400, "w": kw, "h": kh, "dpi": 96}, [int(wx) + 40, int(wy), kw, kh])]
        for name, k, want in cases:
            with open(wj, "w", encoding="utf-8") as f:
                json.dump(dict({"v": 1, "max": False}, **k), f)
            said_before = Shell(e.data).log().count("PLACE opened at the kept place: ")
            s = main_frame(e.data)
            got = place_of(s)["window"]
            reach = in_reach(got, screens)
            said = s.log().count("PLACE opened at the kept place: ") == said_before + 1
            s.close()
            a = got == want and reach and said
            ok &= a
            out.append(f"{name}: opened at {got}" + ("" if got == want else f" (expected {want})") + f", in reach {reach}")
        for text, why in BAD_PLACES:
            with open(wj, "w", encoding="utf-8") as f:
                f.write(text)
            s = main_frame(e.data)
            n = s.log().count("PLACE opened as with no kept place: " + why)
            got = place_of(s)["window"]
            want = spot(place_of(s), 60, 50, 900, 640)
            hook_word(s, "move", x=want[0], y=want[1], w=want[2], h=want[3])
            good = wait_for(lambda: rect_of(kept(wj)) == want, 4)
            s.close()
            b = n >= 1 and in_reach(got, screens) and bool(good)
            ok &= b
            out.append(f"{text[:24]!r}: said {why!r} {n >= 1}, opened in reach {in_reach(got, screens)}, the next change wrote a good file {bool(good)}")
        report("SH23", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        e.close()


def sh24():
    """43, WP-I1 and MB-I7 on the Mac (141.6): the first run's window, moved and sized, is never kept; a kept file is not
    used by it and not written over; a frame that started in the background and was never shown writes nothing at
    its end"""
    e = Engine().start()
    wj = os.path.join(e.data, "window.json")
    out, ok = [], True
    s = None
    try:
        s = Shell(e.data, page="firstrun/index.html").start()
        wait_js(s.page, "location.pathname.indexOf('/firstrun/') >= 0", 10000)
        wait_for(lambda: s.win()["visible"], 5)
        pl = place_of(s)
        if pl is None:
            report("SH24", False, NO_M3B % "place")
            return
        want = spot(pl, 70, 60, 900, 640)
        hook_word(s, "move", x=want[0], y=want[1], w=want[2], h=want[3])
        time.sleep(1.5)
        moved = place_of(s)["window"] == want
        s.close()
        a = pl["on_main"] is False and moved and not os.path.exists(wj) and " PLACE kept" not in s.log()
        ok &= a
        out.append(f"the first run's window moved to {want} {moved}: no file kept {not os.path.exists(wj)}")
        text = '{"v":1,"x":%d,"y":%d,"w":800,"h":600,"dpi":96,"max":true}\n' % (want[0] + 30, want[1] + 30)
        with open(wj, "w", encoding="utf-8") as f:
            f.write(text)
        s = Shell(e.data, page="firstrun/index.html").start()
        wait_js(s.page, "location.pathname.indexOf('/firstrun/') >= 0", 10000)
        wait_for(lambda: s.win()["visible"], 5)
        w2 = place_of(s)["window"]
        zoomed = s.win()["maximized"]
        hook_word(s, "move", x=want[0], y=want[1], w=want[2], h=want[3])
        time.sleep(1.5)
        s.close()
        same = open(wj, encoding="utf-8").read() == text
        b = w2[:2] != [want[0] + 30, want[1] + 30] and not zoomed and same and " PLACE " not in s.log()
        ok &= b
        out.append(f"with a kept file there: the first run's window not placed by it {w2[:2] != [want[0] + 30, want[1] + 30]}, not zoomed {not zoomed}, "
                   f"the file untouched {same}")
    finally:
        if s:
            s.close()
        e.close()
    e, c = agreed_engine()
    c.close()
    wj = os.path.join(e.data, "window.json")
    s = None
    try:
        s = bg_frame(e, page="main/index.html")
        time.sleep(1.0)
        hidden = not s.win()["visible"]
        s.close()
        c_ = hidden and not os.path.exists(wj) and " PLACE kept" not in s.log()
        ok &= c_
        out.append(f"a frame never shown (started in the background, hidden {hidden}): nothing written at its end {not os.path.exists(wj)}")
    finally:
        if s:
            s.close()
        e.close()
    report("SH24", ok, "; ".join(out))


# ---------------------------------------------------------------- the address link, the hold and the log's kinds (program-spec 142, 137.5; round P145)
# Written on the PC in round P145 with no Mac at hand and not run. They need the frame of round P145 or later (0.1.12).
# The suite's own address: 40 hexadecimal characters, the address of no owner (a frame checks the form alone, 142).
CLINK = "deepnile://credits/"
L_ADDR = "3f9a0c5e71b2d4860fa9c3e5b7d1f02468ace135"
L_CODE2 = "135792468"
LINK_CREDITS = "a credits link: its address goes to the page"
LINK_CREDITS_NOT_WHOLE = "a credits link that is not whole: the page is told"
CODE_MSG = {"shell": "link", "kind": "friend", "code": L_CODE}
CREDITS_MSG = {"shell": "link", "kind": "credits", "to": L_ADDR}
CREDITS_BAD_MSG = {"shell": "link", "kind": "credits", "bad": True}
HOLD_MS = 1500
NO_LINK_145 = "the hook's word `link` did not answer: nothing could be given (needs a frame of round P145 or later, named by DN_SHELL)"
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


def code_pieces(text, code=L_CODE):
    """the runs of six digits of a code that a text holds, and the code grouped in threes"""
    grouped = " ".join(code[i:i + 3] for i in range(0, 9, 3))
    return sorted({code[i:i + 6] for i in range(len(code) - 5) if code[i:i + 6] in text} | ({grouped} if grouped in text else set()))


def link_lines(log):
    """the frame's log lines of the kind LINK, in order: (seconds since the day's start, the line's words)"""
    out = []
    for ln in log.splitlines():
        m = re.match(r"\d{4}-\d\d-\d\dT(\d\d):(\d\d):(\d\d)\.(\d{3})Z LINK (.*)$", ln)
        if m:
            out.append((int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000.0, m.group(5)))
    return out


def sh37():
    """142, an address link handed to the running frame (the hook's word `link`, the same function as
    application:openURLs:): `deepnile://credits/<40 hexadecimal characters>`; the frame, hidden in the background,
    shows its window; its page gets exactly {"shell":"link","kind":"credits","to":"<the 40 characters>"}; the page's
    link_taken makes the frame forget it (a later hello_state brings no second message); a second address link, its
    scheme, its word and its address in capitals, comes to the page in lower case; a friend's link after them gives
    its nine digits (one link is held, the newest of any kind, and the kinds never read as each other); the frame's
    log has the credits line twice and the code's once, the page's taking by kind, and no run of 10 characters of
    the address, no scheme and no word with its slash (CRD-I7); no other log of the folder and nothing of the
    frames' output has a run"""
    e = Engine().start()
    s = bg_frame(e)
    try:
        s.page.evaluate(LINK_SPY)
        w = s.win()
        hid = not w["visible"] and w["hidden"]
        gave = link_give(s, CLINK + L_ADDR)
        if gave is None:
            report("SH37", False, NO_LINK_145)
            return
        shown = bool(wait_for(lambda: s.win()["visible"], 5))
        raw, _ = link_seen(s, 1)
        first = raw == [CREDITS_MSG]
        time.sleep(0.5)                                # the page's link_taken reaches the frame
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
        time.sleep(1.0)
        forgot = s.page.evaluate("window.__raw.length") == 1
        gave2 = link_give(s, "DeepNile://Credits/" + L_ADDR.upper())
        raw2, _ = link_seen(s, 2)
        second_ = raw2[1:] == [CREDITS_MSG]
        gave3 = link_give(s, LINK + L_CODE)
        raw3, lk3 = link_seen(s, 3)
        third = raw3[2:] == [CODE_MSG]
        wait_for(lambda: s.log().count(LINK_PAGE_TOOK % K_CODE) >= 1, 3)
        log = s.log()
        lines = (log.count(LINK_CREDITS), log.count(LINK_TOOK), log.count(LINK_CREDITS_NOT_WHOLE))
        took_by = (log.count(LINK_PAGE_TOOK % K_CREDITS), log.count(LINK_PAGE_TOOK % K_CODE), log.count("the page took the link"))
        leak = address_pieces(log) + address_pieces(logs_beside(e.data)) + address_pieces(frames_out())
        words = [x for x in ("deepnile:", "credits/", "friend/") if x in log.lower()] + code_pieces(log)
        still = s.p.poll() is None
        ok = hid and bool(gave) and shown and first and forgot and bool(gave2) and second_ and bool(gave3) and third and lines == (2, 1, 0) and took_by == (2, 1, 3) \
            and not leak and not words and still
        report("SH37", ok, f"the frame hidden {hid}; an address link given by the hook {gave}: the window shown {shown}, the page got the kind and the 40 characters and nothing else {first} "
                           f"({len(raw)} message); after its link_taken a hello_state brought no second {forgot}; a second address link, in capitals, came in lower case {second_}; "
                           f"a friend's link after them gave its nine digits {third}; the log's lines (credits, a code's, credits not whole) {lines}; the page's taking (a credits link, "
                           f"a code's link, all) {took_by}; runs of 10 characters of the address in the logs and the frames' output: {leak}; of an address or the code in the frame's "
                           f"log: {words or 'nothing'}; the frame goes on {still}; what bridge.js handed on (said, not counted): {handed_on(lk3)}")
    finally:
        s.close()
        e.close()


def sh39():
    """142 and 137.5 for the address link. Dropped, each with the one line and the reader's word, the hidden window
    still hidden and the page given nothing: an address of 140 bytes that begins as an address link (`long`, before
    it is read), another word (`deepnile://credit/`), a port after the word, a user part before it (`kind`), a space
    in the address (`form`). An address link that is not whole is the other thing: 39 characters, 41, a letter past
    f, a query, a second path part (an amount) and no address at all: the window is shown and the page is told each
    time {"shell":"link","kind":"credits","bad":true}, with no character of an address. Those six are all the page
    ever gets; nothing is taken as an address, and no log has a run of 10 characters of the address"""
    e = Engine().start()
    s = bg_frame(e)
    try:
        s.page.evaluate(LINK_SPY)
        w = s.win()
        hid = not w["visible"] and w["hidden"]
        drops = [("140 bytes that begin as an address link", CLINK + L_ADDR + "0" * 81, "long"), ("another word", "deepnile://credit/" + L_ADDR, "kind"),
                 ("a port after the word", "deepnile://credits:1/" + L_ADDR, "kind"), ("a user part before it", "deepnile://x@credits/" + L_ADDR, "kind"),
                 ("a space in the address", CLINK + L_ADDR[:20] + " " + L_ADDR[20:], "form")]
        size = len(drops[0][1])
        ends = []
        for _, address, word in drops:
            before = s.log().count(LINK_DROPPED % word)
            g = link_give(s, address)
            if g is None:
                report("SH39", False, NO_LINK_145)
                return
            wait_for(lambda: s.log().count(LINK_DROPPED % word) > before, 3)
            ends.append((g, s.log().count(LINK_DROPPED % word) - before))
        time.sleep(1.0)
        hidden = not s.win()["visible"]
        raw0 = s.page.evaluate("window.__raw")
        log = s.log()
        quiet = LINK_CREDITS not in log and LINK_CREDITS_NOT_WHOLE not in log
        bad = [f"{name}: given {g}, its line {n}" for (name, _, _), (g, n) in zip(drops, ends) if not g or n != 1]
        halves = [("39 characters", CLINK + L_ADDR[:39]), ("41 characters", CLINK + L_ADDR + "0"), ("a letter past f", CLINK + L_ADDR[:39] + "g"),
                  ("a query after it", CLINK + L_ADDR + "?n=5"), ("an amount after it", CLINK + L_ADDR + "/5000"), ("no address", CLINK)]
        gave = []
        shown = False
        for i, (_, address) in enumerate(halves):
            gave.append(bool(link_give(s, address)))
            if i == 0:
                shown = bool(wait_for(lambda: s.win()["visible"], 5))
            link_seen(s, i + 1)
        raw = s.page.evaluate("window.__raw")
        not_whole = raw == [CREDITS_BAD_MSG] * len(halves)
        wait_for(lambda: s.log().count(LINK_PAGE_TOOK % K_CBAD) >= len(halves), 3)
        log = s.log()
        leak = address_pieces(log) + address_pieces(logs_beside(e.data)) + address_pieces(frames_out())
        words = [x for x in ("deepnile:", "credits/", "credit/") if x in log.lower()]
        ok = hid and size == 140 and not bad and hidden and raw0 == [] and quiet and gave == [True] * len(halves) and shown and not_whole \
            and log.count(LINK_CREDITS_NOT_WHOLE) == len(halves) and LINK_CREDITS not in log and log.count(LINK_PAGE_TOOK % K_CBAD) == len(halves) and not leak and not words
        report("SH39", ok, f"with a hidden frame, {len(drops)} addresses that are not an address link (the first of {size} bytes): " +
                           ("each dropped with its one line and the reader's word" if not bad else " | ".join(bad)) + f"; the window still hidden {hidden}, the page got {len(raw0)} "
                           f"messages, nothing taken {quiet}; {len(halves)} address links that are not whole given {gave}: the window shown {shown}, and all the page ever got is "
                           f"{len(raw)} messages that a credits link was not whole, with no character of an address {not_whole}; the log's not-whole line "
                           f"{log.count(LINK_CREDITS_NOT_WHOLE)} times, the page's taking of them {log.count(LINK_PAGE_TOOK % K_CBAD)}; runs of 10 characters of the address in the logs "
                           f"and the frames' output: {leak}; of an address in the frame's log: {words or 'nothing'}")
    finally:
        s.close()
        e.close()


def hold_frame(data, ms):
    """a frame on the suite's own page that never answers link_taken (HOLD_PAGE), its hold of a link made MS by the
    test switch DN_TEST_LINK_HOLD_MS (read with --test only), set for this one start and taken away again; the page
    is reached through the frame's test hook"""
    stage = tempdir("dn-hold-")
    ui = os.path.join(stage, "ui")
    os.makedirs(os.path.join(ui, "hold"))
    for name, text in (("index.html", HOLD_PAGE), ("hold.js", HOLD_JS)):
        with open(os.path.join(ui, "hold", name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    s = Shell(data, page="hold/index.html", ui=ui)
    had = os.environ.get("DN_TEST_LINK_HOLD_MS")
    os.environ["DN_TEST_LINK_HOLD_MS"] = str(ms)
    try:
        s.start(connect=False)
    finally:
        if had is None:
            os.environ.pop("DN_TEST_LINK_HOLD_MS", None)
        else:
            os.environ["DN_TEST_LINK_HOLD_MS"] = had
    try:
        s.hook = Hook(data)
        s.page = Page(s.hook)
        if not js_ok(s.page, "Array.isArray(window.__raw)", 15000):
            raise RuntimeError("the hold's page was not reached")
        return s
    except Exception:
        s.close()
        raise


def sh41():
    """137.4, the two minutes of a held link, with the test switch DN_TEST_LINK_HOLD_MS (1500 ms; with --test only:
    the frame's log names it at its start), so that no test waits two minutes. The page is the suite's own and never
    answers link_taken. For each kind (a code's link, a keyed one, an address link, a friend's link that is not whole,
    an address link that is not whole), given by the hook's word `link`: the page gets the link's message; the
    frame's log then has the line that a link no page took was dropped, with the hold's length and the link's kind
    and nothing else of it, no sooner than the hold after the link's own line (read from the log's own times) and
    within 2 s more; a hello_state after it brings the page nothing. A link replaced inside its hold (an address
    link, then a code's at once) is dropped once, as the newer kind. The log never says the page took a link, and
    has no piece of the code, the text or the address. A check of times: it counts after ten passes"""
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
            g = link_give(s, address)
            if g is None:
                report("SH41", False, NO_LINK_145)
                return
            wait_for(lambda: s.page.evaluate("window.__raw.length") >= i + 1, 5)
            raw = s.page.evaluate("window.__raw")
            got = len(raw) == i + 1 and raw[-1] == msg
            dropped = bool(wait_for(lambda: s.log().count(line) == n0 + 1, HOLD_MS / 1000 + 4))
            s.page.evaluate("() => { window.__say({shell: 'hello_state'}); return true; }")
            time.sleep(0.6)
            again = s.page.evaluate("window.__raw.length") == i + 1
            rows.append((kind, bool(g), got, dropped, again))
        # a link replaced inside its hold
        n_c, n_k = s.log().count(LINK_HOLD_DROPPED % (HOLD_MS, K_CREDITS)), s.log().count(LINK_HOLD_DROPPED % (HOLD_MS, K_CODE))
        link_give(s, CLINK + L_ADDR)
        link_give(s, LINK + L_CODE2)
        newer = bool(wait_for(lambda: s.log().count(LINK_HOLD_DROPPED % (HOLD_MS, K_CODE)) == n_k + 1, HOLD_MS / 1000 + 4))
        time.sleep(HOLD_MS / 1000 + 0.5)
        log = s.log()
        once = log.count(LINK_HOLD_DROPPED % (HOLD_MS, K_CREDITS)) == n_c and log.count(LINK_HOLD_DROPPED % (HOLD_MS, K_CODE)) == n_k + 1
        # the log's own times: each drop comes the hold after the line of the link it drops (the line just before it)
        ll = link_lines(log)
        gaps = [round(t - ll[i - 1][0], 3) for i, (t, x) in enumerate(ll) if i and "was dropped after" in x]
        timed = len(gaps) == len(steps) + 1 and all(HOLD_MS / 1000 - 0.1 <= g <= HOLD_MS / 1000 + 2.0 for g in gaps)
        never = "the page took the link" not in log and "dropped after two minutes" not in log
        leak = code_pieces(log) + code_pieces(log, L_CODE2) + ["an invite's run"] * bool(invite_pieces(log) + invite_pieces(frames_out())) + \
            ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out()))
        still = s.p.poll() is None
        bad = [f"{k}: given {g}, the page got it {gt}, dropped {d}, nothing at a later hello_state {a}" for k, g, gt, d, a in rows if not (g and gt and d and a)]
        ok = said and not bad and newer and once and timed and never and not leak and still
        report("SH41", ok, f"the log names the test's hold of {HOLD_MS} ms {said}; five kinds of link held by a page that never answers: " +
                           ("each given to the page, dropped by its kind and gone at a later hello_state" if not bad else " | ".join(bad)) +
                           f"; a link replaced inside its hold: dropped as the newer kind {newer}, once {once}; seconds from each link's line to its drop, by the log's own times: "
                           f"{gaps} (each the hold or up to 2 s more {timed}); the log never says a page took a link, nor two minutes {never}; of the code, the invite or the address "
                           f"in it and the frames' output: {leak or 'nothing'}; the frame goes on {still} (a check of times: it counts after ten passes)")
    finally:
        if s:
            s.close()
        e.close()


def sh42():
    """Round P145, the log's line when the page takes a link: one line, with the link's kind and nothing else of it.
    Five links are given to a running frame whose page answers link_taken (the bridge's own answer): a code's link, a
    keyed one, an address link, a friend's link that is not whole and an address link that is not whole. The frame's
    log has "the page took the link (<kind>): the frame forgot it" once for each kind; a link_taken with nothing held
    (sent twice more by the suite) writes no line; no link is dropped by the hold; every line of the kind LINK is one
    of the frame's fixed lines; the log has no piece of the code, no run of the invite's text or of the address, no
    word with its slash"""
    e = Engine().start()
    s = bg_frame(e)
    try:
        s.page.evaluate(LINK_SPY)
        gives = [(K_CODE, LINK + L_CODE, LINK_TOOK), (K_KEYED, LINK + L_INVITE, LINK_KEYED), (K_CREDITS, CLINK + L_ADDR, LINK_CREDITS),
                 (K_BAD, LINK + L_CODE[:8], LINK_NOT_WHOLE), (K_CBAD, CLINK + L_ADDR[:39], LINK_CREDITS_NOT_WHOLE)]
        rows = []
        for i, (kind, address, _) in enumerate(gives):
            g = link_give(s, address)
            if g is None:
                report("SH42", False, NO_LINK_145)
                return
            link_seen(s, i + 1)
            said = bool(wait_for(lambda: s.log().count(LINK_PAGE_TOOK % kind) == 1, 3))
            rows.append((kind, bool(g), said))
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'link_taken'}); chrome.webview.postMessage({shell: 'link_taken'}); return true; }")
        time.sleep(1.0)
        log = s.log()
        counts = [log.count(LINK_PAGE_TOOK % k) for k, _, _ in gives]
        total = log.count("the page took the link")
        fixed = tuple(x for _, _, x in gives) + tuple(LINK_PAGE_TOOK % k for k, _, _ in gives)
        spoke = [x for _, x in link_lines(log)]
        other = sum(1 for x in spoke if x not in fixed)
        dropped = "was dropped after" in log
        leak = code_pieces(log) + ["an invite's run"] * bool(invite_pieces(log) + invite_pieces(frames_out())) + \
            ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out())) + [x for x in ("credits/",) if x in log.lower()]
        bad = [f"{k}: given {g}, its line {sd}" for k, g, sd in rows if not (g and sd)]
        ok = not bad and counts == [1] * 5 and total == 5 and len(spoke) == 10 and other == 0 and not dropped and not leak
        report("SH42", ok, "five links given to a frame whose page answers: " + ("each given and the log said the page took it, by its kind" if not bad else " | ".join(bad)) +
                           f"; the taking's line for each kind {counts}, {total} in all after two more link_taken with nothing held; {len(spoke)} lines of the kind LINK, {other} of "
                           f"them not the frame's fixed lines; a link dropped by the hold {dropped}; of the code, the invite or the address in the log and the frames' output: "
                           f"{leak or 'nothing'}")
    finally:
        s.close()
        e.close()


# ---- round P149 (program-spec 159; the frame 0.1.13, never compiled): the number of a held link, and the answer that
# names it (LK-I19). Written on the PC with no Mac at hand, as the cases above: not run.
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
    is a minute, so the clock drops nothing here. A code's link, then an address link before any answer (the hook's
    word `link`): the page gets both, numbered 1 and 2 (a frame's first link is 1; a link that replaces a held one
    gets a new number). The answer for the first, {"shell":"link_taken","n":1}, sent twice: the address link stays
    held (a hello_state brings it again, with the number 2), the log says once, by the held link's kind alone, that
    an answer for another link was left, and never that the page took a link. Answers that name no link held (a
    number not given yet, a number with a fraction, the number as text, null) leave it too, with no second line. The
    answer with the number 2 then forgets it: the log says the page took a credits link, and a hello_state brings
    nothing. The log and the frames' output have no piece of the code and no run of the address"""
    e = Engine().start()
    s = None
    try:
        s = hold_frame(e.data, HOLD_LONG_MS)
        g1 = link_give(s, LINK + L_CODE)
        if g1 is None:
            report("SH43", False, NO_LINK_145)
            return
        wait_for(lambda: s.page.evaluate("window.__raw.length") >= 1, 5)
        g2 = link_give(s, CLINK + L_ADDR)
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
        leak = code_pieces(log) + ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out()))
        still = s.p.poll() is None
        ok = bool(g1) and bool(g2) and given and left and held and held2 and again and once and took and gone and lines == (1, 1, 0) and not leak and still
        report("SH43", ok, f"a code's link then an address link, no answer between: given {(g1, g2)}, the page got both, numbered {ns[:2]} {given}; the first link's answer, twice: "
                           f"the log said once that it was left, by the held link's kind {left}, and a hello_state brought the address link again {held}; four answers that name no "
                           f"link held: still held {held2}, the same message with the number 2 each time {again}, one line in all and no taking {once}; the answer with the number "
                           f"2: the page took a credits link {took} and a hello_state brought nothing {gone}; the log's lines (left, taken, dropped) {lines}; of the code or the "
                           f"address in it and the frames' output: {leak or 'nothing'}; the frame goes on {still} {NEEDS_149}")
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
            g = link_give(s, address)
            if g is None:
                report("SH44", False, NO_LINK_145)
                return
            wait_for(lambda: s.page.evaluate("window.__raw.length") >= i + 1, 5)
            raw, ns = s.page.evaluate("window.__raw"), link_ns(s)
            got = len(raw) == i + 1 and raw[-1] == msg and len(ns) == i + 1 and ns[-1] == i + 1
            hold_say(s, "{shell: 'link_taken', n: %d}" % (i + 1))
            took = bool(wait_for(lambda: s.log().count(LINK_PAGE_TOOK % kind) == 1, 3))
            gone = not hold_more(s, i + 1)
            rows.append((kind, bool(g), got, took, gone))
        log = s.log()
        ns = link_ns(s)
        lines = (log.count(LEFT_ANY), log.count("the page took the link"), log.count("was dropped after"))
        leak = code_pieces(log) + ["an invite's run"] * bool(invite_pieces(log) + invite_pieces(frames_out())) + \
            ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out()))
        still = s.p.poll() is None
        bad = [f"{k}: given {g}, the page got it with its number {gt}, the log said it was taken {t}, nothing at a later hello_state {a}" for k, g, gt, t, a in rows
               if not (g and gt and t and a)]
        ok = not bad and ns == [1, 2, 3] and lines == (0, 3, 0) and not leak and still
        report("SH44", ok, "three links, each answered with the number its message carried: " + ("each forgotten at its answer, the log naming its kind" if not bad else " | ".join(bad)) +
                           f"; the numbers the page was given {ns}; the log's lines (left, taken, dropped) {lines}; of the code, the invite or the address in it and the frames' "
                           f"output: {leak or 'nothing'}; the frame goes on {still} {NEEDS_149}")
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
            g = link_give(s, address)
            if g is None:
                report("SH45", False, NO_LINK_145)
                return
            wait_for(lambda: s.page.evaluate("window.__raw.length") >= i + 1, 5)
            raw = s.page.evaluate("window.__raw")
            got = len(raw) == i + 1 and raw[-1] == msg
            hold_say(s, "{shell: 'link_taken'}")
            took = bool(wait_for(lambda: s.log().count(LINK_PAGE_TOOK % kind) == 1, 3))
            gone = not hold_more(s, i + 1)
            rows.append((kind, bool(g), got, took, gone))
        log = s.log()
        ns = link_ns(s)
        lines = (log.count(LEFT_ANY), log.count("the page took the link"), log.count("was dropped after"))
        leak = code_pieces(log) + ["an address's run"] * bool(address_pieces(log) + address_pieces(frames_out()))
        still = s.p.poll() is None
        bad = [f"{k}: given {g}, the page got it {gt}, the log said it was taken {t}, nothing at a later hello_state {a}" for k, g, gt, t, a in rows if not (g and gt and t and a)]
        ok = not bad and ns == [1, 2] and lines == (0, 2, 0) and not leak and still
        report("SH45", ok, "two links, each answered with no number, as an older page answers: " + ("each forgotten at its answer, the log naming its kind" if not bad else " | ".join(bad)) +
                           f"; the numbers the page was given {ns}; the log's lines (left, taken, dropped) {lines}; of the code or the address in it and the frames' output: "
                           f"{leak or 'nothing'}; the frame goes on {still} {NEEDS_149}")
    finally:
        if s:
            s.close()
        e.close()


# ---- 143.8, 124 (round P145's pages; the case written in round P149, not run): the flyout's line by the copy's
# update word. The frame's fly_version says who can replace this copy (`self`, `place`, `owner`); with a version ready
# the tray page shows 124's sentence and no button for `place` and `owner`.
FLY_UP_PLACE = "Version 0.2.0 is ready, but DeepNile can't install it from where it is. Move DeepNile to the Applications folder and open it from there."
FLY_UP_OWNER = "Version 0.2.0 is ready, but only an administrator of this Mac can install it."
FLY_UP_READY = "Version 0.2.0 is ready"


def shm14():
    """143.8 (124; 139.6), the flyout's update line by the frame's word for this copy. The flyout's page is the real
    one in the real flyout (reached by the hook, `view: fly`). Two stand-ins, both named: the engine's answer to
    update.get is the case's own (a version 0.2.0 staged: the engine's own STAGED is the update suite's), and the
    frame's fly_version is given through window.__dnFrame as status.inc gives it, with each word in turn (the frame's
    own word for the copy under test is one of them and cannot be chosen by a suite). With `place` and with `owner`:
    124's sentence for that word and no button, in ask mode too. With `self`, with no word and with a word the page
    does not know: "Version 0.2.0 is ready" and the button (Restart to update; Install and restart in ask mode). With
    no version ready the line is hidden whatever the word. The version beside Quit stays the one the message gave.
    Not checked here: the Arabic sentences in the flyout (the page's language follows the engine's prefs; the words
    themselves are test_words.py's), and the frame's own word (hook.inc's status does not say it: said below as not
    read)"""
    e, c = agreed_engine()
    c.close()
    s = None
    out, ok = [], True
    try:
        s = bg_frame(e)
        up(s)
        opened = fly_open(s)
        ver = (fly_js(s, "return document.getElementById('t-ver').textContent") or "").strip()
        fly_js(s, """const real = DNE.call.bind(DNE);
            window.__up = {state: "STAGED", current: "0.1.0", available: {version: "0.2.0"}, mode: "auto", checked: null, why: null};
            DNE.call = function (op, a) { return op === "update.get" ? Promise.resolve({ok: true, r: window.__up}) : real(op, a); };
            return true""")

        def says(word, mode="auto", state="STAGED"):
            m = {"shell": "fly_version", "version": ver}
            if word is not None:
                m["update"] = word
            avail = "{version: '0.2.0'}" if state == "STAGED" else "null"
            fly_js(s, f"window.__up = Object.assign({{}}, window.__up, {{state: '{state}', mode: '{mode}', available: {avail}}}); "
                      f"window.__dnFrame({json.dumps(json.dumps(m))}); window.__dnFrame({json.dumps(json.dumps({'shell': 'fly_open'}))}); return true")
            time.sleep(0.6)
            r = fly_js(s, """const u = document.getElementById('t-upd'), b = document.getElementById('t-updgo');
                return [!u.hidden, document.getElementById('t-updline').textContent.trim(), !u.hidden && !b.hidden, b.textContent.trim(), document.getElementById('t-ver').textContent.trim()]""")
            return r or [None, "", None, "", ""]

        place = says("place")
        a = place[0] is True and place[1] == FLY_UP_PLACE and place[2] is False
        owner = says("owner")
        b = owner[0] is True and owner[1] == FLY_UP_OWNER and owner[2] is False
        owner_ask = says("owner", mode="ask")
        d = owner_ask[0] is True and owner_ask[1] == FLY_UP_OWNER and owner_ask[2] is False
        self_ask = says("self", mode="ask")
        f = self_ask[0] is True and self_ask[1] == FLY_UP_READY and self_ask[2] is True and self_ask[3] == "Install and restart"
        self_auto = says("self")
        g = self_auto[0] is True and self_auto[1] == FLY_UP_READY and self_auto[2] is True and self_auto[3] == "Restart to update"
        says("place")                                  # so that the next two are a change of the word
        none = says(None)
        h = none[0] is True and none[1] == FLY_UP_READY and none[2] is True and none[3] == "Restart to update"
        says("owner")
        unknown = says("later")
        i = unknown[0] is True and unknown[1] == FLY_UP_READY and unknown[2] is True
        cur = says("place", state="CURRENT")
        j = cur[0] is False
        kept = all(x[4] == ver for x in (place, owner, owner_ask, self_ask, self_auto, none, unknown, cur)) and bool(ver)
        still = s.p.poll() is None and fly_shown(s)
        ok = opened and a and b and d and f and g and h and i and j and kept and still
        out.append(f"the flyout opened {opened}; a version ready and the word place: 124's sentence and no button {a}; owner: its sentence and no button {b}, in ask mode too {d}; "
                   f"self in ask mode: the ready line and Install and restart {f}; self: Restart to update {g}; no word: as before {h}; a word the page does not know: as no word {i}; "
                   f"no version ready with place: the line hidden {j}; the version beside Quit kept ({ver!r}) {kept}; the flyout still open and the frame going on {still}; "
                   f"the frame's own word for this copy: not read (the hook does not say it); the engine's answer to update.get was the case's stand-in")
        if not ok:
            out.append("the lines: " + " | ".join(f"{x[1][:90]!r} button {x[2]} {x[3]!r}" for x in (place, owner, owner_ask, self_ask, self_auto, none, unknown, cur)))
        report("SHM14", ok, "; ".join(out))
    finally:
        if s:
            s.close()
        e.close()


TESTS = {"SH1": sh1, "SH2": sh2, "SH3": sh3, "SH4": sh4, "SH5": sh5, "SH6": sh6, "SH7": sh7, "SH8": sh8, "SH9": sh9, "SH14": sh14,
         "SH15": sh15, "SH16": sh16, "SH17": sh17, "SH18": sh18, "SH19": sh19, "SH20": sh20, "SH21": sh21, "SH22": sh22, "SH23": sh23, "SH24": sh24, "SH26": sh26, "SH27": sh27, "SH28": sh28,
         "SH33": sh33, "SH35": sh35, "SH36": sh36, "SH37": sh37, "SH39": sh39, "SH41": sh41, "SH42": sh42, "SH43": sh43, "SH44": sh44, "SH45": sh45, "SHL2": shl2, "SHL3": shl3, "SHL4": shl4,
         "SHL5": shl5, "SHMBAR": shmbar, "SHM1": shm1, "SHM2": shm2, "SHM3": shm3, "SHM4": shm4, "SHM5": shm5, "SHM6": shm6,
         "SHM9": shm9, "SHM10": shm10, "SHM11": shm11, "SHM12": shm12, "SHM13": shm13, "SHM14": shm14, "SHM7": shm7}
BY_HAND = {"SHM8": shm8}        # said at the end of a whole run, or when named; no PASS or FAIL
ALIAS = {"SHM-BAR": "SHMBAR"}   # the notes' name; the Mac's control port passes letters and digits only (shmbar)

if __name__ == "__main__":
    names = [ALIAS.get(a.upper(), a.upper()) for a in sys.argv[1:]]
    rest = [n for n in names if n not in BY_HAND]
    code = run(TESTS, [sys.argv[0]] + rest) if rest or not names else 0
    for n in [n for n in names if n in BY_HAND] if names else list(BY_HAND):
        BY_HAND[n]()
    sys.exit(code)
