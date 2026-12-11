#!/usr/bin/env python3
"""The window's frame on Windows (docs/program-spec.md 27, 43, 95.5): SH1-SH27, through the remote-debugging port that
only --test opens (127.0.0.1). The engine is tools/engine's, started by the engine suite's helpers (SH26, SH27:
test_pair's, with the fake node of test_profile). SH29-SH32 are the invite link's (program-spec 137.4): they need the
frame of round P139 or later, and SH30 an engine that has Friends (round P135 or later), named by DN_SHELL and DN_ENGINE.
SH33-SH36 are the keyed invite link's (program-spec 140.5 to 140.7): they, and SH32's bound of 139 bytes, need the
frame of round P143 or later. SH37-SH42 (round P145, written and not run) are the Credits place's address link
(program-spec 142), a link while the installer's window is the first frame, the hold of a link no page took (with the
test switch DN_TEST_LINK_HOLD_MS) and the log's line when the page takes a link; they, and SH30, SH34 and SH38's
reading of a link-started page (the test hook DN_TEST_LINK_PORT), need the frame of round P145 or later.

    python tools/app/test/test_shell.py [SH1 ...]
"""
import ctypes
import ctypes.wintypes as wt
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
from engtest import Chan, Engine, report, run, tempdir, wait_for  # noqa: E402

SHELL = os.environ.get("DN_SHELL") or os.path.join(ROOT, "tools", "app", "shell", "win", "out", "dn-shell-p72.exe")
ENGINE = os.environ.get("DN_ENGINE") or os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p32.exe")
UI = os.path.join(ROOT, "tools", "app", "ui")
u32 = ctypes.WinDLL("user32")
_port = [9351]


def close_windows(pid):
    """WM_CLOSE to the frame's window: its own way out"""
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        p = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u32.IsWindowVisible(h):
            found.append(h)
        return True
    u32.EnumWindows(each, 0)
    for h in found:
        u32.PostMessageW(h, 0x0010, 0, 0)
    return len(found)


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


def free_port():
    """a port no process holds now: a fixed one can still be held by the last run's web view, which ends seconds later"""
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    n = s.getsockname()[1]
    s.close()
    return n


class Shell:
    def __init__(self, data, port=None, page="shell/index.html", extra=()):
        self.page_path = page
        self.extra = list(extra)
        self.data = data
        self.port = port or free_port()
        self.p = None
        self.pw = self.b = self.page = None

    def start(self, connect=True):
        self.p = subprocess.Popen([SHELL, "--data", self.data, "--ui", UI, "--engine", ENGINE, "--page", self.page_path, "--test", "--debug-port", str(self.port)] + self.extra)
        if connect:
            from playwright.sync_api import sync_playwright
            try:
                self.pw = sync_playwright().start()
            except Exception:
                self.close()                           # P157d: no frame left running when Playwright itself cannot start
                raise
            t0 = time.time()
            while True:
                try:
                    self.b = self.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{self.port}")
                    break
                except Exception:
                    if time.time() - t0 > 20:
                        self.close()                   # no window is left behind when the start fails
                        raise
                    time.sleep(0.2)
            self.page = wait_for(lambda: self.b.contexts and self.b.contexts[0].pages and self.b.contexts[0].pages[0], 10)
            wait_js(self.page, "window.DNE !== undefined")
        return self

    def log(self):
        d = os.path.join(self.data, "logs")
        out = ""
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if fn.startswith("shell-"):
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    out += f.read()
        return out

    def close(self):
        try:
            if self.b:
                self.b.close()
            if self.pw:
                self.pw.stop()
        except Exception:
            pass
        if self.p and self.p.poll() is None:
            close_windows(self.p.pid)
            try:
                self.p.wait(10)
            except Exception:
                self.p.kill()
                self.p.wait(5)


def up(sh, timeout=10000):
    wait_js(sh.page, "DNE.state === 'up'", timeout)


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
    """no token or key is in anything the page holds or receives"""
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
        where = [k for k, v in got.items() if tok in v]
        report("SH2", not where and len(got["seen"]) > 200, f"{got['seen'].count(chr(10)) + 1} messages, the page's HTML and its storage searched for the token: found in {where or 'none'}")
    finally:
        s.close()
        e.close()


def sh3():
    """with no engine the page shows F01; "Start it" brings the engine up and the page to up"""
    e = Engine()            # not started: the frame starts it
    s = None
    try:
        os.makedirs(e.data, exist_ok=True)
        s = Shell(e.data).start()
        wait_js(s.page, "!document.getElementById('down').hidden")
        text = s.page.evaluate("document.querySelector('#down b').textContent")
        s.page.click("#start")
        up(s, 15000)
        log = s.log()
        report("SH3", "isn't running" in text and "started by the page's request" in log,
               f"the page said: '{text}'; after 'Start it' the frame started the engine and the page is up")
    finally:
        if s:
            s.close()
        try:
            c = Chan(open(os.path.join(e.data, "run", "channel"), encoding="utf-8").read().strip())
            c.hello(open(os.path.join(e.data, "run", "token"), encoding="utf-8").read().strip())
            c.call("engine.quit")
            c.close()
            time.sleep(1)
        except Exception:
            pass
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
    """every control of the page is reached by the keyboard"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        s.page.wait_for_timeout(300)
        want = s.page.evaluate("[...document.querySelectorAll('button:not([disabled])')].filter(b => b.getClientRects().length).length")
        seen = set()
        for _ in range(want * 2 + 5):
            s.page.keyboard.press("Tab")
            k = s.page.evaluate("document.activeElement && document.activeElement.tagName === 'BUTTON' ? [...document.querySelectorAll('button')].indexOf(document.activeElement) : -1")
            if k >= 0:
                seen.add(k)
        report("SH5", len(seen) >= want, f"Tab reached {len(seen)} of the {want} controls shown")
    finally:
        s.close()
        e.close()


def webview_left(data):
    """the web view processes still running for this data folder"""
    tag = os.path.basename(os.path.dirname(data))
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "(Get-CimInstance Win32_Process -Filter \"Name='msedgewebview2.exe'\" | Where-Object { $_.CommandLine -like '*" + tag + "*' }).Count"],
                         capture_output=True, text=True).stdout.strip()
    return int(out or 0)


def sh6():
    """the window is shown and its page painted in under a second, warm: the profile exists and the last window's
    web view has ended (the very first open of a new profile keeps its web view a few seconds; measured apart)"""
    e = Engine().start()
    try:
        port = free_port()
        s = Shell(e.data, port).start(connect=False)
        wait_for(lambda: "SHOWN" in s.log(), 15)
        cold = int(re.findall(r"SHOWN (\d+) ms", s.log())[-1])
        s.close()
        t0 = time.time()
        wait_for(lambda: webview_left(e.data) == 0, 20, 0.5)
        linger = time.time() - t0
        times = []
        for _ in range(3):
            n = s.log().count("SHOWN")
            s2 = Shell(e.data, port).start(connect=False)
            wait_for(lambda: s2.log().count("SHOWN") > n, 15)
            times.append(int(re.findall(r"SHOWN (\d+) ms", s2.log())[-1]))
            s2.close()
            wait_for(lambda: webview_left(e.data) == 0, 20, 0.5)
        report("SH6", max(times) < 1000, f"warm starts: {times} ms from the process's start to the page painted; the first open of a new profile {cold} ms, its web view ended {linger:.1f} s after the window")
    finally:
        e.close()


def sh7():
    """a navigation, a new window or a request to any other address is refused"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        before = s.log().count("REFUSED")
        s.page.evaluate("window.open('https://example.org/', '_blank')")
        s.page.evaluate("setTimeout(() => { location.href = 'https://example.org/'; }, 10)")
        time.sleep(1.0)
        url = s.page.url
        fetched = s.page.evaluate("fetch('https://example.org/x').then(() => 'reached', e => 'refused')")
        log = s.log()
        n = log.count("REFUSED") - before
        report("SH7", url.startswith("https://app.deepnile/") and fetched == "refused" and "a new window" in log and "a navigation away" in log,
               f"after a new window and a navigation to another address the page is still {url}; a fetch: {fetched}; the frame refused {n} things")
    finally:
        s.close()
        e.close()


def sh8():
    """a second start brings the first window forward and ends"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        t0 = time.time()
        p2 = subprocess.run([SHELL, "--data", e.data, "--ui", UI, "--engine", ENGINE], timeout=15)
        took = time.time() - t0
        still = s.p.poll() is None
        report("SH8", p2.returncode == 0 and took < 5 and still and "SECOND" in s.log(), f"the second start ended {p2.returncode} in {took:.1f} s; the first window still open: {still}")
    finally:
        s.close()
        e.close()


def frame_hwnd(pid):
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        p = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u32.IsWindowVisible(h):
            found.append(h)
        return True
    u32.EnumWindows(each, 0)
    return found[0] if found else None


def sh9():
    """no system caption: the client area starts at the window's top; the page's bar is a drag region; its own
    buttons maximize, restore, minimize and close the window"""
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        h = frame_hwnd(s.p.pid)
        wr = wt.RECT()
        u32.GetWindowRect(h, ctypes.byref(wr))
        pt = wt.POINT(0, 0)
        u32.ClientToScreen(h, ctypes.byref(pt))
        caption = pt.y - wr.top
        region = s.page.evaluate("getComputedStyle(document.getElementById('bar')).getPropertyValue('app-region') || getComputedStyle(document.getElementById('bar')).webkitAppRegion")
        s.page.click("#w-max")
        zoomed = wait_for(lambda: u32.IsZoomed(h), 3)
        glyph = wait_js(s.page, "document.querySelector('#w-max dn-icon').getAttribute('name') === 'win-restore'", 3000)
        s.page.click("#w-max")
        restored = wait_for(lambda: not u32.IsZoomed(h), 3)
        s.page.click("#w-min")
        iconic = wait_for(lambda: u32.IsIconic(h), 3)
        u32.ShowWindow(h, 4)                              # SW_SHOWNOACTIVATE: back, off every screen still
        wait_for(lambda: not u32.IsIconic(h), 3)
        s.page.click("#w-close")
        code = s.p.wait(10)
        ok = caption == 0 and region == "drag" and bool(zoomed) and glyph and bool(restored) and bool(iconic) and code == 0
        report("SH9", ok, f"caption height {caption} px; the bar: app-region {region}; maximize {bool(zoomed)} (the glyph turns to restore {glyph}), restore {bool(restored)}, minimize {bool(iconic)}, close: exit {code}")
    finally:
        s.close()
        e.close()


def sh10():
    """the program carries the DeepNile icon at 16, 32, 48 and 256 px, and its window wears it"""
    import struct
    ico = os.path.join(ROOT, "tools", "app", "shell", "win", "deepnile.ico")
    with open(ico, "rb") as f:
        d = f.read()
    n = struct.unpack("<HHH", d[:6])[2]
    sizes = sorted((struct.unpack("<B", d[6 + 16 * i:7 + 16 * i])[0] or 256) for i in range(n))
    sh32 = ctypes.WinDLL("shell32")
    count = sh32.ExtractIconExW(SHELL, -1, None, None, 0)
    e = Engine().start()
    s = Shell(e.data).start()
    try:
        up(s)
        h = frame_hwnd(s.p.pid)
        u32.GetClassLongPtrW.restype = ctypes.c_void_p
        u32.LoadIconW.restype = ctypes.c_void_p
        mine = u32.GetClassLongPtrW(h, -14)                  # GCLP_HICON
        generic = u32.LoadIconW(None, ctypes.c_void_p(32512))  # IDI_APPLICATION
        ok = all(x in sizes for x in (16, 32, 48, 256)) and count >= 1 and mine and mine != generic
        report("SH10", ok, f"the icon file holds {sizes}; icons in the program: {count}; the window's icon is DeepNile's, not the system's default: {bool(mine) and mine != generic}")
    finally:
        s.close()
        e.close()


# ---- the maximize button's sink (section 33): Windows' own maximize under our button, for snap layouts
WM_NCHITTEST, WM_NCMOUSEMOVE, WM_NCLBUTTONDOWN, WM_NCLBUTTONUP, WM_NCMOUSELEAVE = 0x84, 0xA0, 0xA1, 0xA2, 0x2A2
HTMAXBUTTON = 9
u32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u32.SendMessageW.restype = ctypes.c_ssize_t
u32.WindowFromPoint.argtypes = [wt.POINT]
u32.WindowFromPoint.restype = wt.HWND
gdi = ctypes.WinDLL("gdi32")


def children(h):
    out = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(c, _):
        b = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(c, b, 64)
        out.append((c, b.value, u32.GetParent(c)))
        return True
    u32.EnumChildWindows(h, each, 0)
    return out


def rect(h):
    r = wt.RECT()
    u32.GetWindowRect(h, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def lp(x, y):
    return (y & 0xFFFF) << 16 | (x & 0xFFFF)


class Sink:
    """the frame's window, its sink and its web view's own window (the page's 0,0)"""
    def __init__(self, sh):
        self.sh = sh
        self.h = frame_hwnd(sh.p.pid)
        kids = children(self.h)
        self.sink = next((c for c, cls, _ in kids if cls == "DeepNileSink"), None)
        self.view = next((c for c, cls, par in kids if cls != "DeepNileSink" and par == self.h), None)

    def expected(self):
        l, t, w, hh = self.sh.page.evaluate("(() => { const r = document.getElementById('w-max').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
        s = u32.GetDpiForWindow(self.h) / 96.0
        vx, vy = rect(self.view)[:2]
        return (vx + round(l * s), vy + round(t * s), vx + round((l + w) * s), vy + round((t + hh) * s))

    def lies(self):
        """the sink on the button within one pixel, waited for (the page reports after its layout)"""
        t0, e, got = time.time(), None, None
        while time.time() - t0 < 3:
            e, got = self.expected(), rect(self.sink)
            if u32.IsWindowVisible(self.sink) and all(abs(a - b) <= 1 for a, b in zip(e, got)):
                return True, e, got
            time.sleep(0.05)
        return False, e, got

    def centre(self):
        x0, y0, x1, y1 = rect(self.sink)
        return (x0 + x1) // 2, (y0 + y1) // 2

    def send(self, msg, wp=HTMAXBUTTON):
        x, y = self.centre()
        return u32.SendMessageW(self.sink, msg, wp, lp(x, y))


def sh11():
    """the sink lies on the maximize button (both directions, maximized and not), is the window under its centre,
    answers HTMAXBUTTON, and hides with the button"""
    e = Engine().start()
    sh = Shell(e.data).start()
    try:
        k = Sink(sh)
        notes, ok = [], k.sink is not None and k.view is not None
        for tag in ("ltr", "rtl", "rtl maximized"):
            if tag == "rtl":
                sh.page.evaluate("document.documentElement.dir = 'rtl'")
            if tag == "rtl maximized":
                u32.ShowWindow(k.h, 3)
                wait_for(lambda: u32.IsZoomed(k.h), 5)
            on, want, got = k.lies()
            x, y = k.centre()
            top = u32.WindowFromPoint(wt.POINT(x, y))
            b = ctypes.create_unicode_buffer(64)
            u32.GetClassNameW(top, b, 64)
            under = top == k.sink
            ht = k.send(WM_NCHITTEST, 0)
            ok = ok and on and under and ht == HTMAXBUTTON
            notes.append(f"{tag}: on the button {on} ({got} for {want}), the window under the centre {b.value or None}, hit test {ht}")
        u32.ShowWindow(k.h, 9)
        sh.page.evaluate("document.getElementById('w-max').hidden = true")
        gone = wait_for(lambda: not u32.IsWindowVisible(k.sink), 3)
        sh.page.evaluate("document.getElementById('w-max').hidden = false")
        back = wait_for(lambda: u32.IsWindowVisible(k.sink), 3)
        ok = ok and bool(gone) and bool(back)
        report("SH11", ok, "; ".join(notes) + f"; the button hidden: the sink hidden {bool(gone)}, shown again {bool(back)}")
    finally:
        sh.close()
        e.close()


def sh12():
    """its hover and press reach the page's button and leave it; a press released on it maximizes and restores; a
    press that leaves before the release does nothing"""
    e = Engine().start()
    sh = Shell(e.data).start()
    try:
        k = Sink(sh)
        k.lies()
        cls = lambda: sh.page.evaluate("document.getElementById('w-max').className")   # noqa: E731
        k.send(WM_NCMOUSEMOVE)
        hover = wait_for(lambda: "is-hover" in cls(), 3)
        k.send(WM_NCLBUTTONDOWN)
        press = wait_for(lambda: "is-press" in cls(), 3)
        k.send(WM_NCLBUTTONUP)
        maxed = wait_for(lambda: u32.IsZoomed(k.h), 5)
        unpressed = wait_for(lambda: "is-press" not in cls(), 3)
        k.lies()
        k.send(WM_NCLBUTTONDOWN)
        k.send(WM_NCLBUTTONUP)
        restored = wait_for(lambda: not u32.IsZoomed(k.h), 5)
        k.lies()
        k.send(WM_NCMOUSELEAVE, 0)
        left = wait_for(lambda: "is-hover" not in cls() and "is-press" not in cls(), 3)
        k.send(WM_NCMOUSEMOVE)
        k.send(WM_NCLBUTTONDOWN)
        k.send(WM_NCMOUSELEAVE, 0)
        k.send(WM_NCLBUTTONUP)
        time.sleep(0.5)
        stayed = not u32.IsZoomed(k.h)
        ok = all(bool(v) for v in (hover, press, maxed, unpressed, restored, left)) and stayed
        report("SH12", ok, f"hover shown {bool(hover)}, press shown {bool(press)}; released on it: maximized {bool(maxed)}, the press gone {bool(unpressed)}; again: restored {bool(restored)}; the mouse left: both gone {bool(left)}; a press that left first: nothing done {stayed}")
    finally:
        sh.close()
        e.close()


def sh13():
    """the pixels under the sink are the page's: the window printed by Windows (PrintWindow, the full content) shows the
    bar's colour at the button's corner as beside it, not black"""
    e = Engine().start()
    sh = Shell(e.data).start()
    try:
        k = Sink(sh)
        k.lies()
        time.sleep(0.3)
        bar = sh.page.evaluate("getComputedStyle(document.getElementById('bar')).backgroundColor")
        want = tuple(int(v) for v in re.findall(r"\d+", bar)[:3])
        x0, y0, x1, y1 = rect(k.h)
        w, hh = x1 - x0, y1 - y0
        dc = u32.GetDC(None)
        mem = gdi.CreateCompatibleDC(dc)
        bmp = gdi.CreateCompatibleBitmap(dc, w, hh)
        old = gdi.SelectObject(mem, bmp)
        printed = u32.PrintWindow(k.h, mem, 2)
        sx0, sy0, sx1, sy1 = rect(k.sink)

        def px(x, y):
            c = gdi.GetPixel(mem, x - x0, y - y0)
            return (c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF)
        corner = px(sx0 + 2, sy0 + 2)
        beside = px(sx0 - 6, (sy0 + sy1) // 2)
        gdi.SelectObject(mem, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(mem)
        u32.ReleaseDC(None, dc)
        near = lambda a, b: all(abs(p - q) <= 3 for p, q in zip(a, b))   # noqa: E731
        ok = bool(printed) and near(beside, want) and near(corner, want)
        report("SH13", ok, f"the bar {want}; printed beside the button {beside}; at the button's corner, under the sink {corner}")
    finally:
        sh.close()
        e.close()


# ---- the window ready in the background (section 35)
u32.RegisterWindowMessageW.restype = wt.UINT
u32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
WM_CLOSE, WM_APP_TRAY, NIN_SELECT = 0x10, 0x8000 + 3, 0x400


def frame_any(pid):
    """the frame's window, shown or hidden"""
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        p = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        b = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(h, b, 64)
        if p.value == pid and b.value.startswith("DeepNileShell-"):
            found.append(h)
        return True
    u32.EnumWindows(each, 0)
    return found[0] if found else None


def quit_frame(sh):
    """"Quit DeepNile": the registered message the flyout and the removal send"""
    h = frame_any(sh.p.pid)
    if h:
        u32.PostMessageW(h, u32.RegisterWindowMessageW("DeepNile-quit"), 0, 0)
    try:
        sh.p.wait(10)
    except Exception:
        pass


def tree_mb(pid):
    ps = (r"$ids=@(%d);$all=Get-CimInstance Win32_Process|Select-Object ProcessId,ParentProcessId;$g=$true;while($g){$g=$false;"
          r"foreach($p in $all){if($ids -contains $p.ParentProcessId -and -not($ids -contains $p.ProcessId)){$ids+=$p.ProcessId;$g=$true}}};"
          r"$t=0;foreach($i in $ids){$q=Get-Process -Id $i -ErrorAction SilentlyContinue;if($q){$t+=$q.PrivateMemorySize64}};[math]::Round($t/1MB)") % pid
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
    return int(out) if out.isdigit() else -1


def second_start(sh):
    """DeepNile opened again (the Start menu, a shortcut): the time from the start to the window shown"""
    h = frame_any(sh.p.pid)
    t0 = time.time()
    subprocess.Popen([SHELL, "--data", sh.data, "--ui", UI, "--engine", ENGINE, "--test"]).wait(10)
    wait_for(lambda: u32.IsWindowVisible(h), 5)
    return round((time.time() - t0) * 1000), h


def burners(n):
    import multiprocessing as mp
    code = "import time\nwhile True: sum(i*i for i in range(20000))"
    return [subprocess.Popen([sys.executable, "-c", code]) for _ in range(n)]


def sh14():
    """--background: no window shown, the page loaded; DeepNile opened again shows it, painted, quiet and with every
    core busy"""
    e = Engine().start()
    sh = Shell(e.data, extra=["--background"])
    try:
        sh.start()
        ready = wait_for(lambda: "READY" in sh.log() and "HIDDEN" in sh.log(), 20)
        h = frame_any(sh.p.pid)
        hidden = not u32.IsWindowVisible(h)
        loaded = sh.page.evaluate("document.readyState") == "complete"
        quiet, _ = second_start(sh)
        painted = sh.page.evaluate("new Promise(r => requestAnimationFrame(() => r(document.visibilityState)))")
        u32.PostMessageW(h, WM_CLOSE, 0, 0)
        wait_for(lambda: not u32.IsWindowVisible(h), 5)
        time.sleep(1.5)
        bs = burners(os.cpu_count())
        try:
            time.sleep(2)
            busy, _ = second_start(sh)
        finally:
            for b in bs:
                b.kill()
        opened = [int(x) for x in re.findall(r"OPENED (\d+) ms", sh.log())]
        ok = bool(ready) and hidden and loaded and painted == "visible" and quiet < 300 and busy < 300
        report("SH14", ok, f"in the background: hidden {hidden}, the page loaded {loaded}; opened again: shown {quiet} ms after the second start (the frame's own part {opened[:1]} ms), the page {painted}; with all {os.cpu_count()} cores busy: {busy} ms (its own part {opened[1:2]} ms)")
    finally:
        quit_frame(sh)
        sh.close()
        e.close()


def sh15():
    """hidden: suspended, and its memory measured beside the shown figure"""
    e = Engine().start()
    sh = Shell(e.data, extra=["--background"])
    try:
        sh.start()
        wait_for(lambda: "HIDDEN" in sh.log(), 20)
        suspended = "page suspended" in sh.log()
        time.sleep(3)
        hid = tree_mb(sh.p.pid)
        second_start(sh)
        time.sleep(3)
        shown = tree_mb(sh.p.pid)
        report("SH15", suspended and hid > 0 and shown > 0, f"hidden, its page suspended {suspended}; the frame and its web view's processes: {hid} MB hidden, {shown} MB shown (private memory)")
    finally:
        quit_frame(sh)
        sh.close()
        e.close()


def sh16():
    """the close button hides: the frame and the engine go on; the icon is there and a click shows the window; Quit
    ends the frame and leaves the engine"""
    e = Engine().start()
    sh = Shell(e.data, extra=["--background"])
    try:
        sh.start()
        wait_for(lambda: "HIDDEN" in sh.log(), 20)
        h = frame_any(sh.p.pid)
        second_start(sh)
        up(sh)
        u32.PostMessageW(h, WM_CLOSE, 0, 0)
        hid = wait_for(lambda: not u32.IsWindowVisible(h), 5)
        alive = sh.p.poll() is None
        c = e.chan()
        eng = c.call("state.get").get("ok")
        c.close()
        icon = "TRAY the icon added, hidden (a test)" in sh.log()
        u32.PostMessageW(h, WM_APP_TRAY, 0, NIN_SELECT)
        clicked = wait_for(lambda: flyout(sh.p.pid) and u32.IsWindowVisible(flyout(sh.p.pid)), 10)   # section 39: our flyout
        quit_frame(sh)
        ended = sh.p.poll() is not None
        c = e.chan()
        eng2 = c.call("state.get").get("ok")
        c.close()
        ok = bool(hid) and alive and eng and icon and bool(clicked) and ended and eng2
        report("SH16", ok, f"the close: hidden {bool(hid)}, the frame running {alive}, the engine answering {bool(eng)}; the icon added {icon}; its click opens our flyout {bool(clicked)}; Quit: the frame ended {ended}, the engine still answering {bool(eng2)}")
    finally:
        quit_frame(sh)
        sh.close()
        e.close()


# ---- the icon's flyout (section 39)
WM_ACTIVATE, WA_INACTIVE = 0x6, 0


def flyout(pid):
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        p = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        b = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(h, b, 64)
        if p.value == pid and b.value == "DeepNileFlyout":
            found.append(h)
        return True
    u32.EnumWindows(each, 0)
    return found[0] if found else None


class Fly:
    """an agreed engine, the frame in the background, its flyout opened by the icon's click"""
    def __init__(self, engine_extra=(), finish=False, prefs=None, shell_extra=()):
        self.e = Engine(extra=engine_extra).start()
        c = self.e.chan()
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        if finish:   # the first run done (the update check waits for it, program-spec 42.4)
            c.call("first.measure"); c.call("first.finish")
        if prefs:
            c.call("prefs.set", prefs)
        c.close()
        self.s = Shell(self.e.data, extra=["--background"] + list(shell_extra))
        try:
            self.s.start()
            wait_for(lambda: "HIDDEN" in self.s.log(), 20)
            self.h = frame_any(self.s.p.pid)
            self.open()
        except Exception:
            self.close()
            raise

    def open(self):
        u32.PostMessageW(self.h, WM_APP_TRAY, 0, NIN_SELECT)
        wait_for(lambda: flyout(self.s.p.pid) and u32.IsWindowVisible(flyout(self.s.p.pid)), 15)
        self.f = flyout(self.s.p.pid)
        # the flyout's page is made after the suite connected: a fresh connection to the test port lists it. Under a
        # busy graphics card the port may answer a moment late (open item E.10: the owner's flyout is drawn before it
        # shows, NavigationCompleted gates its first show; only the test's one connection failed): tried again for 15 s
        last = []
        def cdp():
            try:
                return self.s.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{self.s.port}", timeout=5000)
            except Exception as x:
                last.append(f"{type(x).__name__}: {str(x)[:300]}")
                return None
        self.s.b = wait_for(cdp, 15, 0.5)
        if self.s.b is None:
            raise RuntimeError(f"no connection to the frame's test port in 15 s ({len(last)} tries): {last[-1] if last else 'none'}")
        self.page = wait_for(lambda: next((p for ctx in self.s.b.contexts for p in ctx.pages if p.url.endswith("/tray/index.html")), None), 10)
        wait_js(self.page, "document.getElementById('t-state').textContent.length > 0", 10000)

    def why(self):
        c = self.e.chan()
        r = c.call("offer.why")["r"]
        c.close()
        return r

    def close(self):
        quit_frame(self.s)
        self.s.close()
        self.e.close()


def sh17():
    """the icon's click opens our flyout (no system menu), its state the engine's"""
    f = Fly()
    try:
        state = f.page.evaluate("document.getElementById('t-state').textContent")
        size = rect(f.f)
        menus = sum(1 for _ in [0] if u32.FindWindowW("#32768", None))     # a system menu's window class
        ok = state in ("Ready", "Working for others") and size[2] - size[0] > 200 and menus == 0
        report("SH17", ok, f"opened by the icon's click: {state!r}, {size[2] - size[0]} by {size[3] - size[1]} pixels; a system menu open: {menus}")
    finally:
        f.close()


def sh18():
    """the three pauses reach the engine with their until; Share again resumes"""
    import time as _t
    f = Fly()
    try:
        got = []
        for choice in ("hour", "tomorrow", "resume"):
            f.page.evaluate("document.getElementById('t-pause').click()")
            wait_js(f.page, "!document.getElementById('t-pick').hidden", 3000)
            f.page.evaluate(f"document.querySelector('[data-p={choice}]').click()")
            wait_js(f.page, "document.getElementById('t-state').textContent === 'Sharing is paused'", 5000)
            w = f.why()
            until = w.get("until")                    # offer.why's until: a time as text (ISO 8601), or none
            if until:
                import datetime as _d
                until = _d.datetime.strptime(until, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_d.timezone.utc).timestamp()
            got.append((choice, w.get("reason"), until))
            f.page.evaluate("document.getElementById('t-pause').click()")   # Share again
            wait_js(f.page, "document.getElementById('t-state').textContent !== 'Sharing is paused'", 5000)
        back = f.why().get("reason")
        now = _t.time()
        ok = (got[0][1] == "OWNER" and abs(got[0][2] - (now + 3600)) < 120 and got[1][1] == "OWNER" and got[1][2] and got[1][2] > now
              and got[2][1] == "OWNER" and not got[2][2] and back != "OWNER")
        report("SH18", ok, f"for an hour: {got[0][1]}, until in {round((got[0][2] or 0) - now)} s; until tomorrow: {got[1][1]}; until I share again: {got[2][1]}, until {got[2][2]}; Share again: {back}")
    finally:
        f.close()


def sh19():
    """Open DeepNile shows the main window and closes the flyout; losing the focus closes it; Quit ends the frame and the engine"""
    f = Fly()
    try:
        f.page.evaluate("document.getElementById('t-open').click()")
        opened = wait_for(lambda: u32.IsWindowVisible(f.h) and not u32.IsWindowVisible(f.f), 5)
        f.open()
        u32.SendMessageW(f.f, WM_ACTIVATE, WA_INACTIVE, 0)
        lost = wait_for(lambda: not u32.IsWindowVisible(f.f), 5)
        f.open()
        f.page.evaluate("document.getElementById('t-quit').click()")
        ended = wait_for(lambda: f.s.p.poll() is not None, 15)
        eng_gone = wait_for(lambda: f.e.p.poll() is not None, 15)
        ok = bool(opened) and bool(lost) and bool(ended) and bool(eng_gone)
        report("SH19", ok, f"Open DeepNile: the window shown, the flyout closed {bool(opened)}; the focus lost: closed {bool(lost)}; Quit DeepNile: the frame ended {bool(ended)}, the engine ended {bool(eng_gone)}")
    finally:
        f.close()


def agreed_engine():
    """an engine whose first run is finished (problem reports wait for it, problems-spec 4)"""
    e = Engine().start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    c.call("first.measure"); c.call("first.finish")
    return e, c


def queued(c, kind):
    return [r for r in c.call("reports.get")["r"]["queued"] if r["kind"] == kind]


def sh20():
    """problems-spec 2: a frame that did not end cleanly is noted at its next start (frame.unclean); a clean end is not"""
    e, c = agreed_engine()
    s = s2 = s3 = None
    try:
        s = Shell(e.data).start(); up(s)
        s.p.kill(); s.p.wait(5)
        try:
            s.b.close(); s.pw.stop()
        except Exception:
            pass
        s2 = Shell(e.data).start(); up(s2)
        first = wait_for(lambda: queued(c, "frame.unclean"), 10)
        s2.close()
        s3 = Shell(e.data).start(); up(s3)
        time.sleep(1.0)
        after = queued(c, "frame.unclean")
        ok = bool(first) and len(after) == 1 and after[0]["n"] == 1 and after[0]["part"] == "frame" and after[0]["code"] == "start"
        report("SH20", ok, f"after a kill: {[(r['kind'], r['n']) for r in first or []]}; after a clean close and a start: {[(r['kind'], r['n']) for r in after]}")
    finally:
        for x in (s3, s2):
            if x:
                x.close()
        c.close(); e.close()


def sh21():
    """problems-spec 2: the page's process lost (crashed through the test port): noted as frame.webview, the page back"""
    e, c = agreed_engine()
    s = Shell(e.data).start()
    try:
        up(s)
        cdp = s.page.context.new_cdp_session(s.page)
        try:
            cdp.send("Page.crash")
        except Exception:
            pass
        noted = wait_for(lambda: queued(c, "frame.webview"), 10)
        s.b = s.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{s.port}")
        back = None
        t0 = time.time()
        while time.time() - t0 < 15 and not back:
            for ctx in s.b.contexts:
                for pg in ctx.pages:
                    try:
                        if pg.evaluate("window.DNE !== undefined && DNE.state === 'up'"):
                            back = pg
                    except Exception:
                        pass
            time.sleep(0.3)
        r = noted[0] if noted else {}
        ok = bool(noted) and r.get("part") == "frame" and r.get("code") == "1" and bool(back) and "WEBVIEW" in s.log()
        report("SH21", ok, f"noted: {[(x['kind'], x['code']) for x in noted or []]}; the page back and talking to the engine: {bool(back)}")
    finally:
        s.close(); c.close(); e.close()


WM_ENTERSIZEMOVE, WM_EXITSIZEMOVE, SWP_NOZORDER_NOACTIVATE = 0x231, 0x232, 0x4 | 0x10
SW_MAXIMIZE, SW_RESTORE = 3, 9


def kept(data):
    """the frame's window.json (program-spec 43), or None"""
    import json
    try:
        with open(os.path.join(data, "window.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def drag_to(h, x, y, w, ht, data):
    """a drag by the mouse as the frame sees it: the move's start, the window moved and resized, the move's end"""
    u32.SendMessageW(h, WM_ENTERSIZEMOVE, 0, 0)
    u32.SetWindowPos(h, 0, x, y, w, ht, SWP_NOZORDER_NOACTIVATE)
    during = kept(data)
    u32.SendMessageW(h, WM_EXITSIZEMOVE, 0, 0)
    return during



def main_shell(data, extra=()):
    s = Shell(data, page="main/index.html", extra=list(extra)).start()
    up(s)
    return s


def sh22():
    """43: a move and a resize kept for the next start (nothing written during the drag); maximized kept, its restore at
    the kept rectangle; started in the background, maximized on its first show"""
    e, c = agreed_engine()
    s = None
    try:
        s = main_shell(e.data)
        h = frame_hwnd(s.p.pid)
        during = drag_to(h, -23800, -23900, 1300, 820, e.data)
        k1 = kept(e.data)
        s.close()
        s = main_shell(e.data)
        h = frame_hwnd(s.p.pid)
        r1 = rect(h)
        u32.ShowWindow(h, SW_MAXIMIZE)
        zoomed = wait_for(lambda: u32.IsZoomed(h), 3)
        k2 = wait_for(lambda: (kept(e.data) or {}).get("max") and kept(e.data), 3)
        s.close()
        s = main_shell(e.data)
        h = frame_hwnd(s.p.pid)
        zoomed2 = bool(u32.IsZoomed(h))
        u32.ShowWindow(h, SW_RESTORE)
        wait_for(lambda: not u32.IsZoomed(h), 3)
        r2 = rect(h)
        u32.ShowWindow(h, SW_MAXIMIZE)
        wait_for(lambda: u32.IsZoomed(h), 3)
        s.close()
        s = Shell(e.data, page="main/index.html", extra=["--background"]).start()
        wait_for(lambda: "HIDDEN" in s.log() or "READY" in s.log(), 20)
        h = frame_any(s.p.pid)
        hidden_max = bool(u32.IsZoomed(h)) and not u32.IsWindowVisible(h)
        u32.PostMessageW(h, u32.RegisterWindowMessageW("DeepNile-show"), 0, 0)
        shown = wait_for(lambda: u32.IsWindowVisible(h), 5)
        zoomed3 = bool(u32.IsZoomed(h))
        quit_frame(s)
        want = (-23800, -23900, -22500, -23080)
        ok = (during is None and k1 and (k1["x"], k1["y"], k1["w"], k1["h"], k1["max"]) == (-23800, -23900, 1300, 820, False) and r1 == want
              and bool(zoomed) and bool(k2) and (k2["x"], k2["y"]) == (-23800, -23900) and zoomed2 and r2 == want and not hidden_max and bool(shown) and zoomed3)
        report("SH22", ok, f"during the drag: {during}; kept {k1 and (k1['x'], k1['y'], k1['w'], k1['h'], k1['max'])}; the next start at {r1}; "
                           f"maximized kept {bool(k2)}, opened maximized {zoomed2}, restored to {r2}; in the background: hidden and not yet maximized "
                           f"{not hidden_max}, shown {bool(shown)} maximized {zoomed3}")
    finally:
        if s:
            s.close()
        c.close(); e.close()


def sh23():
    """43, steps 1 to 4 on test screens (all far off the real ones), and a file that cannot be used (WP-I2, WP-I3)"""
    import json
    e, c = agreed_engine()
    mon = os.path.join(tempdir("dn-mon-"), "screens.json")   # removed at the run's end (E.13)
    with open(mon, "w") as f:
        json.dump([{"rect": [-30000, -30000, -28080, -28920], "work": [-30000, -30000, -28080, -28960], "dpi": 96},
                   {"rect": [-28080, -30000, -25520, -28560], "work": [-28080, -30000, -25520, -28600], "dpi": 144}], f)
    cases = [   # what is kept, where the window must open
        ("a screen gone", {"x": -20000, "y": -20000, "w": 1200, "h": 800}, (-29640, -29880, -28440, -29080)),
        ("the DPI changed", {"x": -27500, "y": -29800, "w": 1000, "h": 700}, (-27500, -29800, -26000, -28750)),
        ("larger than the work area", {"x": -29900, "y": -29950, "w": 2400, "h": 1600}, (-29900, -29950, -27980, -28910)),
        ("the top strip above the work area", {"x": -29500, "y": -30400, "w": 1000, "h": 700}, (-29500, -30000, -28500, -29300)),
    ]
    bad = [("not JSON", "{not json", "not readable JSON"),
           ("another v", json.dumps({"v": 2, "x": -29000, "y": -29500, "w": 1000, "h": 700, "dpi": 96, "max": False}), "another version"),
           ("a huge number", json.dumps({"v": 1, "x": 1e9, "y": -29500, "w": 1000, "h": 700, "dpi": 96, "max": False}), "out of range")]
    notes, ok = [], True
    try:
        for name, k, want in cases:
            k = dict(k, v=1, dpi=96, max=False)
            with open(os.path.join(e.data, "window.json"), "w") as f:
                json.dump(k, f)
            s = main_shell(e.data, ["--test-monitors", mon])
            try:
                got = rect(frame_hwnd(s.p.pid))
            finally:
                s.close()
            ok = ok and got == want
            notes.append(f"{name}: {got}{'' if got == want else ' (want ' + str(want) + ')'}")
        for name, text, why in bad:
            with open(os.path.join(e.data, "window.json"), "w") as f:
                f.write(text)
            s = main_shell(e.data, ["--test-monitors", mon])
            try:
                got = rect(frame_hwnd(s.p.pid))
                said = why in s.log()
            finally:
                s.close()
            after = kept(e.data)
            good = got == (-24000, -24000, -22880, -23240) and said and bool(after) and after.get("v") == 1
            ok = ok and good
            notes.append(f"{name}: {got}, the reason logged {said}, the next write good {bool(after) and after.get('v') == 1}")
        report("SH23", ok, "; ".join(notes))
    finally:
        c.close(); e.close()


def sh24():
    """43, WP-I1: the first run's window and the setup's, moved and resized, are never kept"""
    e = Engine().start()
    s = None
    try:
        s = Shell(e.data, page="firstrun/index.html").start()
        wait_js(s.page, "location.pathname.indexOf('/firstrun/') >= 0", 10000)
        h = frame_hwnd(s.p.pid)
        drag_to(h, -23900, -23900, 900, 640, e.data)
        time.sleep(0.3)
        s.close(); s = None
        first = kept(e.data)
        d = tempdir("dn-setup-")   # removed at the run's end (E.13)
        s = Shell(e.data, extra=["--setup", os.path.join(d, "none.msi"), "--setup-data", os.path.join(d, "data"),
                                     "--setup-name", "DeepNile Test", "--setup-test-free-mb", "0"]).start(connect=False)   # stops at the room check: Windows Installer never runs
        h = wait_for(lambda: frame_hwnd(s.p.pid), 20)
        drag_to(h, -23900, -23900, 900, 640, e.data)
        time.sleep(0.3)
        s.close(); s = None
        setup = kept(e.data)
        report("SH24", first is None and setup is None, f"after the first run's window moved: {first}; after the setup's: {setup}")
    finally:
        if s:
            s.close()
        e.close()


def sh25():
    """83.2 (F-I2): the flyout's unwatch names its own watch: the frame moves its sub as it moves the id, so the engine
    answers ok, never not_found"""
    f = Fly()
    try:
        r = f.page.evaluate("""async () => { const w = await DNE.watch('state.watch', () => {});
            const u = await DNE.call('unwatch', {sub: w.sub});
            return [!!w.ok, !!u.ok, (u.err && u.err.code) || null]; }""")
        report("SH25", r == [True, True, None], f"the flyout's watch ok {r[0]}; its unwatch ok {r[1]}, refused {r[2]}")
    finally:
        f.close()


# ---- the window at a computer's question (program-spec 95.5; round P84b)
PAIR_LINE = "the window opened for a computer's question"
SW_SHOWMINNOACTIVE = 7


def sh26():
    """95.5 (decision 267 (2)): the frame watches the pairing by its own device.pair.get (id 999999994), whose lines never
    reach the page. Every pairing is started from the suite's own channel, never the page. Hidden: showing alone opens
    nothing; confirm on the home side opens the window once (a second confirm line of the same pairing, the window
    closed again between them, opens nothing); minimized at the next pairing's confirm: back; on the screen at the next:
    left as it is; a frame started while a pairing waits in confirm opens it by its get's answer; the new side's states
    open nothing; a get refused (no agreement yet) is logged and opens nothing; the frames' logs have the one line per
    opening and never the other computer's name, its system or the code"""
    from test_pair import CODE, HOME_FLOW, NAME, SYSTEM, new_keys, owner_text, script, up as pair_up
    code_ans = "code %s life 300" % CODE
    showing = [[0.1, {"state": "showing", "tries_left": 5}], [0.3, {"state": "showing", "tries_left": 4}]]
    confirm = {"state": "confirm", "tries_left": 4}
    only_showing = {"show": {"answer": code_ans, "events": showing}}
    once = dict(HOME_FLOW, show={"answer": code_ans, "events": showing + [[0.3, confirm]]})
    twice = dict(HOME_FLOW, show={"answer": code_ans, "events": showing + [[0.3, confirm], [3.0, confirm]]})
    show_msg = u32.RegisterWindowMessageW("DeepNile-show")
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

    try:
        s = Shell(e.data, extra=["--background"]).start()
        wait_for(lambda: "HIDDEN" in s.log(), 20)
        h = frame_any(s.p.pid)
        hidden0 = not u32.IsWindowVisible(h)
        # the page's own watch too (shown a moment for it): two confirm lines then reach the frame's channel (95.7)
        u32.PostMessageW(h, show_msg, 0, 0)
        wait_for(lambda: u32.IsWindowVisible(h), 5)
        up(s)
        own = s.page.evaluate("""async () => { window.__frame = 0; chrome.webview.addEventListener('message', ev => { const m = ev.data || {};
              if (m.re === 999999994 || m.sub === 999999994) window.__frame++; });
              const r = await DNE.call('device.pair.get'); return !!r.ok; }""")
        u32.PostMessageW(h, WM_CLOSE, 0, 0)
        rehid0 = wait_for(lambda: not u32.IsWindowVisible(h), 5)
        a0 = hidden0 and own and bool(rehid0)
        ok &= a0
        notes.append(f"started hidden {hidden0}; the page's own get ok {own}")

        # showing alone: nothing opens
        sub, new_ok = pairing(only_showing)
        seen = pump(c, lambda: any(x.get("state") == "showing" and x.get("tries_left") == 4 for x in evs(c, sub)))
        time.sleep(1.0)
        a = new_ok and seen and not u32.IsWindowVisible(h) and lines() == 0
        ok &= a and end(sub)
        notes.append(f"showing (tries 5, 4): the window shown {bool(u32.IsWindowVisible(h))}, the line {lines()}")

        # confirm while hidden: shown once; the same pairing's second confirm, the window closed again, opens nothing
        sub, _ = pairing(twice)
        opened = wait_for(lambda: u32.IsWindowVisible(h), 10)
        logged = wait_for(lambda: lines() == 1, 3)
        u32.PostMessageW(h, WM_CLOSE, 0, 0)
        rehid = wait_for(lambda: not u32.IsWindowVisible(h), 5)
        c.wait_event(lambda x: False, 0.2)
        before2 = states(c, sub).count("confirm")    # 1: closed again before the second confirm came
        second = pump(c, lambda: states(c, sub).count("confirm") >= 2)
        time.sleep(1.0)
        b = bool(opened) and bool(logged) and bool(rehid) and before2 == 1 and second and not u32.IsWindowVisible(h) and lines() == 1
        ok &= b and end(sub)
        notes.append(f"confirm while hidden: shown {bool(opened)}, the line {bool(logged)}; closed again before the second confirm {before2 == 1}; "
                     f"the second came {second}: shown {bool(u32.IsWindowVisible(h))}, the lines {lines()}")

        # minimized at the next pairing's confirm: back (and so the mark was cleared by the last pairing's end)
        u32.PostMessageW(h, show_msg, 0, 0)
        wait_for(lambda: u32.IsWindowVisible(h), 5)
        u32.ShowWindow(h, SW_SHOWMINNOACTIVE)
        mini = wait_for(lambda: u32.IsIconic(h), 5)
        sub, _ = pairing(once)
        back = wait_for(lambda: u32.IsWindowVisible(h) and not u32.IsIconic(h), 10)
        logged2 = wait_for(lambda: lines() == 2, 3)
        pump(c, lambda: "confirm" in states(c, sub))
        cm = bool(mini) and bool(back) and bool(logged2)
        ok &= cm and end(sub)
        notes.append(f"minimized {bool(mini)} at confirm: back {bool(back)}, the lines {lines()}")

        # on the screen at the next: left as it is
        sub, _ = pairing(once)
        conf = pump(c, lambda: "confirm" in states(c, sub))
        time.sleep(1.0)
        d = conf and bool(u32.IsWindowVisible(h)) and not u32.IsIconic(h) and lines() == 2
        ok &= d and end(sub)
        notes.append(f"on the screen at confirm {conf}: the lines still {lines()}")
        leaked = s.page.evaluate("window.__frame")
        ok &= leaked == 0
        notes.append(f"the frame's own lines that reached the page {leaked}")

        # a frame started while a pairing waits in confirm: its get's answer opens the window
        quit_frame(s)
        s.close()
        sub, _ = pairing(once)
        conf = pump(c, lambda: "confirm" in states(c, sub))
        s = Shell(e.data, extra=["--background"]).start()
        h = frame_any(s.p.pid)
        by_get = wait_for(lambda: u32.IsWindowVisible(h), 10)
        logged3 = wait_for(lambda: lines() == 3, 3)
        f1 = conf and bool(by_get) and bool(logged3)
        ok &= f1 and end(sub)
        notes.append(f"a frame started in confirm {conf}: shown by its get's answer {bool(by_get)}, the lines {lines()}")

        # the new side: looking, found, pairing, done open nothing
        e2, c2, ok2 = pair_up(False, new_keys)
        s2 = Shell(e2.data, extra=["--background"]).start(connect=False)   # its log and window only: one page connection at a time
        wait_for(lambda: "HIDDEN" in s2.log(), 20)
        h2 = frame_any(s2.p.pid)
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
        g = ok2 and entered and done and not u32.IsWindowVisible(h2) and PAIR_LINE not in s2.log()
        ok &= g
        notes.append(f"the new side {n_states}: shown {bool(u32.IsWindowVisible(h2))}, the line {s2.log().count(PAIR_LINE)}")

        # a get refused (an engine not yet agreed): logged, taken, nothing opens
        e3 = Engine().start()
        s3 = Shell(e3.data).start(connect=False)
        refused = wait_for(lambda: "the frame's watch of a pairing was refused (not_ready)" in s3.log(), 20)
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
                quit_frame(x)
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
    """95.5 (added 3 Dec 11:50). (a) A frame on a fresh data folder, the terms not agreed: its get refused and logged
    once; the page agrees (its own legal.agree, which the frame follows to its answer) and the get is asked at once, not
    30 s later; a pairing then reaches confirm with the window closed: it opens once. (b) The frame's own ids are its
    own: page messages with ids 999999990 and above (999999994 among them) are answered bad_request by the frame and
    never reach the engine (their prefs.set leaves the engine's language as it was; the engine's log never shows the
    id); 999999989 still does. (c) The terms agreed by another client (no legal.agree of the page's to follow): the
    refused get is asked again every 30 s, refused again with no second line, and answered at the next 30 s"""
    from test_pair import CODE, HOME_FLOW, NAME, SYSTEM, newest, script
    from test_profile import agree, engine, node_state
    code_ans = "code %s life 300" % CODE
    showing = [[0.1, {"state": "showing", "tries_left": 5}], [0.3, {"state": "showing", "tries_left": 4}]]
    once = dict(HOME_FLOW, show={"answer": code_ans, "events": showing + [[0.3, {"state": "confirm", "tries_left": 4}]]})
    show_msg = u32.RegisterWindowMessageW("DeepNile-show")
    e = e2 = c = c2 = s = s2 = None
    notes, ok = [], True

    def when(sh, text, timeout):                   # by this suite's clock, the moment a line was first seen in the log
        return time.time() if wait_for(lambda: text in sh.log(), timeout) else None

    def states(ch, sub):
        return [m["d"].get("state") for m in ch.events if m.get("ev") == "device.pair" and m.get("sub") == sub]

    def pump(ch, pred, timeout=10):
        return bool(wait_for(lambda: pred() or ch.wait_event(lambda x: False, 0.1), timeout))

    logs = ""
    try:
        # (a) the page agrees: the refused get asked at once
        e, _ = engine("normal")                    # the fake node's engine, a fresh data folder, the terms not agreed
        c = e.chan()
        s = Shell(e.data, extra=["--background"]).start()
        wait_for(lambda: "HIDDEN" in s.log(), 20)
        h = frame_any(s.p.pid)
        t_ref = when(s, REFUSED_LINE, 20)
        u32.PostMessageW(h, show_msg, 0, 0)        # shown a moment, for the page to agree
        wait_for(lambda: u32.IsWindowVisible(h), 5)
        up(s)
        agreed = s.page.evaluate("""async () => { const g = await DNE.call('legal.get'); const v = {};
              for (const d of g.r.docs) v[d.id] = d.version;
              const r = await DNE.call('legal.agree', {versions: v}); return !!r.ok; }""")
        t_agreed = time.time()
        t_set = when(s, SET_LINE, 10)
        at_once = bool(t_ref) and bool(t_set) and t_set - t_agreed < 3 and t_set - t_ref < 25
        u32.PostMessageW(h, WM_CLOSE, 0, 0)
        rehid = wait_for(lambda: not u32.IsWindowVisible(h), 5)
        owner = bool(c.call("id.owner.new").get("ok"))
        node = wait_for(lambda: "--owner-key" in newest(e).get("argv", []) and node_state(c) == "up", 20)
        script(e, once)
        sub = c.next_id + 1                        # new's id is its watch's sub
        new_ok = bool(c.call("device.pair.new").get("ok"))
        opened = wait_for(lambda: u32.IsWindowVisible(h), 10)
        conf = pump(c, lambda: "confirm" in states(c, sub))
        time.sleep(1.0)
        n_open, n_ref = s.log().count(PAIR_LINE), s.log().count(REFUSED_LINE)
        a = agreed and at_once and bool(rehid) and owner and bool(node) and new_ok and bool(opened) and conf and n_open == 1 and n_ref == 1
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
              return out; }""")
        lang = c.call("prefs.get")["r"].get("language")
        refused = [bool(x) and x.get("ok") is False and x.get("err") == FRAME_REFUSAL for x in got[:5]]
        passed = bool(got[5]) and got[5].get("ok") is True
        in_engine_log = "999999994" in e.log() or "999999990" in e.log()
        b = all(refused) and passed and lang == "en" and not in_engine_log
        ok &= b
        notes.append(f"(b) the page's ids 999999994, 999999990, 999999995, 999999999, 1000000005 refused by the frame {refused}; "
                     f"999999989 answered by the engine {passed}; the engine's language still {lang}; the id in the engine's log {in_engine_log}")
        logs += s.log()
        quit_frame(s)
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
                quit_frame(x)
                x.close()
        for ch in (c2, c):
            if ch:
                ch.close()
        for x in (e2, e):
            if x:
                x.close()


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
            # P157b: 145.3 (P145, E.14 (m)) added the network's programs' four lines (llama.cpp and ggml, blst, Zstandard,
            # LZ4): 8 on every system, WebView2's beside them on Windows. P156 failed SH28 on the count before it (5 and 4)
            good = len(kx) == 1 and len(wv) == (1 if want == "windows" else 0) and len(names) == (9 if want == "windows" else 8)
            ok &= good
            out.append(f"{lang}: {len(names)} lines, WebView2's {len(wv)}, KaTeX's {kx[0] if kx else None!r}")
        report("SH28", ok, "; ".join(out))
    finally:
        s.close()
        e.close()


# ---- a friend's invite link from outside (program-spec 137.4 to 137.6; round P142, on the frame of round P139)
LINK = "deepnile://friend/"
L_CODE, L_CODE2 = "613470952", "135792468"     # the suite's own digits: the code of no node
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
# round P145 (the frame 0.1.25): the test hook of a link start, the log's line when the page took a link and when a
# held one was dropped, each by the link's kind alone; the kinds in the log's words
LINK_HOOK = "this link start's page can be read by a suite (a test: DN_TEST_LINK_PORT)"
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


def link_start(data, words, env=None, timeout=20):
    """a start as Windows makes one for a pressed address: WORDS after the frame's own name (a list), or a whole
    command line as one text (what Windows builds when it puts an address into `"<folder>\\dn-shell.exe" --link "%1"`).
    DN_TEST_LINK_DATA names the data folder whose frame gets the link and turns --test on for this start (137.4): no
    word of the command line can, and without it the start would use the person's own data folder. Returns its exit
    code (None when it had not ended in TIMEOUT s and was ended here) and the seconds it took"""
    cmd = words if isinstance(words, str) else [SHELL] + list(words)
    t0 = time.time()
    p = subprocess.Popen(cmd, env=dict(os.environ, DN_TEST_LINK_DATA=data, **(env or {})))
    try:
        return p.wait(timeout), time.time() - t0
    except subprocess.TimeoutExpired:
        h = frame_any(p.pid)
        if h:
            u32.PostMessageW(h, u32.RegisterWindowMessageW("DeepNile-quit"), 0, 0)
        try:
            p.wait(5)
        except Exception:
            p.kill()
            p.wait(5)
        return None, time.time() - t0


def link_frame(data):
    """a frame on the suite's own page, started hidden, its page listening for the frame's link messages (the raw
    message and what the bridge hands on), the window hidden again; returns the frame, its window and whether it hid"""
    s = Shell(data, extra=["--background"]).start()
    try:
        wait_for(lambda: "HIDDEN" in s.log(), 20)
        h = frame_any(s.p.pid)
        u32.PostMessageW(h, u32.RegisterWindowMessageW("DeepNile-show"), 0, 0)   # shown a moment: a hidden page is suspended
        wait_for(lambda: u32.IsWindowVisible(h), 5)
        up(s)
        s.page.evaluate(LINK_SPY)
        u32.PostMessageW(h, WM_CLOSE, 0, 0)
        hid = bool(wait_for(lambda: not u32.IsWindowVisible(h), 5))
        return s, h, hid
    except Exception:
        quit_frame(s)
        s.close()
        raise


def link_seen(sh, n, timeout=5):
    """the link messages the page has had from its frame, once there are N (or the time is up)"""
    wait_for(lambda: sh.page.evaluate("window.__raw.length") >= n, timeout)
    return sh.page.evaluate("window.__raw"), sh.page.evaluate("window.__lk")


def seen_js(page, expr, timeout_ms=10000):
    try:
        return bool(wait_js(page, expr, timeout_ms))
    except TimeoutError:
        return False


def sh29():
    """137.4, a link start that finds the first frame: `dn-shell --link deepnile://friend/<nine digits>` ends 0; the
    first frame, hidden, shows its window; its page gets exactly {"shell":"link","kind":"friend","code":"<the nine
    digits>"} (LK-I4: digits, never an address) and the bridge hands on the kind and the code; the page's link_taken
    makes the frame forget it (a later hello_state brings no second message, LK-I5); a second link, its scheme and its
    word in capitals, replaces the first; the frames' log has its two lines for each and no piece of either code, no
    scheme and no address (LK-I5), and no other log of the data folder has a piece of a code"""
    e = Engine().start()
    s = None
    try:
        s, h, hid = link_frame(e.data)
        rc, took = link_start(e.data, ["--link", LINK + L_CODE])
        shown = bool(wait_for(lambda: u32.IsWindowVisible(h), 5))
        raw, lk = link_seen(s, 1)
        first = raw == [{"shell": "link", "kind": "friend", "code": L_CODE}] and lk == [{"kind": "friend", "code": L_CODE}]
        time.sleep(0.5)                                # the page's link_taken reaches the frame
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
        time.sleep(1.0)
        forgot = s.page.evaluate("window.__raw.length") == 1
        rc2, _ = link_start(e.data, ["--link", "DeepNile://Friend/" + L_CODE2])
        raw2, lk2 = link_seen(s, 2)
        second = raw2[1:] == [{"shell": "link", "kind": "friend", "code": L_CODE2}] and lk2[1:] == [{"kind": "friend", "code": L_CODE2}]
        log = s.log()
        lines = (log.count(LINK_TOOK), log.count(LINK_HANDED))
        leak = link_pieces(log, L_CODE) + link_pieces(log, L_CODE2) + link_pieces(logs_beside(e.data), L_CODE, False) + link_pieces(logs_beside(e.data), L_CODE2, False)
        still = s.p.poll() is None
        ok = hid and rc == 0 and took < 8 and shown and first and forgot and rc2 == 0 and second and lines == (2, 2) and not leak and still
        report("SH29", ok, f"the frame hidden {hid}; a link start ended {rc} in {took:.1f} s: the window shown {shown}, the page got the kind and the nine digits and nothing else {first} "
               f"({len(raw)} message); after its link_taken a hello_state brought no second {forgot}; a second link, in capitals, ended {rc2} and its digits came {second}; "
               f"the log's lines (taken, handed) {lines}; of the codes or an address in the logs: {leak or 'nothing'}; the first frame goes on {still} "
               f"(needs a frame of round P139 or later, named by DN_SHELL)")
    finally:
        if s:
            quit_frame(s)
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
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)])
        frscript(e, lines=[])
    e, c, node_ok = pair_up(True, pre)
    words = c.call("id.recovery.show")["r"]["words"]
    c.call("id.recovery.check", {"at": [1, 2], "words": words[:2]})
    c.call("first.measure")
    c.call("first.finish")
    return e, c, node_ok


def link_attach(sh, timeout=20, ready="window.DNE !== undefined"):
    """the page of a frame that was started by a link, so with no --debug-port of the suite's (a link start takes no
    other word, LK-I7): reached through the port the frame's own test hook took from the environment (137.10, round
    P145: DN_TEST_LINK_PORT, read only beside DN_TEST_LINK_DATA; before that round the port went through WebView2's
    own variable, which a build of WebView2 may not take). True when the page answers READY"""
    from playwright.sync_api import sync_playwright
    sh.pw = sync_playwright().start()
    t0 = time.time()
    while sh.b is None and time.time() - t0 < timeout:
        try:
            sh.b = sh.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{sh.port}")
        except Exception:
            time.sleep(0.2)
    if sh.b is None:
        return False
    sh.page = wait_for(lambda: sh.b.contexts and sh.b.contexts[0].pages and sh.b.contexts[0].pages[0], 10)
    return bool(sh.page) and seen_js(sh.page, ready, 15000)


def sh30():
    """137.4 and 137.5, a link start that finds no frame: it goes on as a plain start with the link held for its page.
    The frame is a copy in a folder of the suite's with the pages beside it, as an install lays them (a link start
    takes no --ui and no --page: LK-I7), on a home's engine that is already up. The start stays as the frame: its log
    says a link started it, its window is shown, its page is the main one, and the page, which was not there when the
    link came, gets it at its hello_state: Friends opens with the nine digits grouped in the code's field, the name
    empty, Accept off (137.3); the node is asked nothing (LK-I1); the frame forgot the link at the page's link_taken
    (a later hello_state brings no message); no log has a piece of the code or an address.
    THE PAGE IS REACHED through the frame's own test hook (137.10, round P145): DN_TEST_LINK_PORT, beside
    DN_TEST_LINK_DATA, names the port the frame gives its web view, as --debug-port does for a plain test start; the
    frame's log says so in one line. A frame older than round P145 does not read it: the case then says the page was
    not reached and fails there"""
    import shutil
    from test_friends import taken
    e = c = s = None
    try:
        e, c, node_ok = link_home()
        stage = tempdir("dn-link-")
        exe = os.path.join(stage, "dn-shell.exe")
        shutil.copy2(SHELL, exe)
        shutil.copytree(UI, os.path.join(stage, "ui"))
        s = Shell(e.data)
        env = dict(os.environ, DN_TEST_LINK_DATA=e.data, DN_TEST_LINK_PORT=str(s.port))
        s.p = subprocess.Popen([exe, "--link", LINK + L_CODE], env=env)
        started = bool(wait_for(lambda: LINK_STARTED in s.log(), 20))
        h = wait_for(lambda: frame_any(s.p.pid), 20)
        shown = bool(h) and bool(wait_for(lambda: u32.IsWindowVisible(h), 20))
        stayed = s.p.poll() is None
        reached = link_attach(s)
        field = have = None
        main = forgot = False
        if reached:
            field = seen_js(s.page, "!!document.getElementById('place-friends') && !document.getElementById('place-friends').hidden && "
                                    f"(document.querySelector('#fr-card [data-f=icode]') || {{}}).value === {L_GROUPED!r}", 20000)
            have = s.page.evaluate(LINK_HAVE)
            main = s.page.url.startswith("https://app.deepnile/main/index.html")
            s.page.evaluate(LINK_SPY)
            s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
            time.sleep(1.0)
            forgot = s.page.evaluate("window.__raw.length") == 0
        time.sleep(1.0)
        asked = [x for x in taken(e, "frpake") if x.startswith("pake enter ")]
        log = s.log()
        plain = log.count("START dn-shell") == 1 and "test switches on" in log and LINK_HANDED not in log
        hooked = log.count(LINK_HOOK) == 1
        leak = link_pieces(log, L_CODE) + link_pieces(logs_beside(e.data), L_CODE, False)
        filled = bool(field) and bool(have) and have["code"] == L_GROUPED and have["name"] == "" and have["go"] is True and have["got"]
        ok = node_ok and started and plain and shown and stayed and hooked and reached and main and filled and forgot and not asked and not leak
        report("SH30", ok, f"the home's engine and node up {node_ok}; no frame was running: the link start stayed as the frame {stayed}, one START and the link's line {started and plain}, "
               f"its window shown {shown}; the log's line for the test hook {hooked}; the page reached through the hook's port {reached}" +
               ("" if reached else " (NOT REACHED: nothing of the page could be read; needs a frame of round P145 or later, named by DN_SHELL)") +
               f", the main page {main}; Friends open with the digits grouped in the field {bool(field)}: {have}; a later hello_state brought no message {forgot}; "
               f"the node asked {asked or 'nothing'}; of the code or an address in the logs: {leak or 'nothing'}")
    finally:
        if s and s.p:
            quit_frame(s)
            s.close()
        if c:
            c.close()
        if e:
            e.close()


def sh31():
    """137.5 and LK-I7, a link start whose command line holds other words: it ends 1, the log has the one line for it,
    and nothing of it is taken: the page of the running frame gets no message, the window is not asked for, and no
    other word is obeyed (the data folder a word names is never made; `--version` opens no window that would hold the
    start; `--setup` and `--page` start nothing). The first try is the command line Windows itself would build from
    an address made to add switches: the address closes the quote of `--link "%1"` and goes on with a word of its own.
    Every one of these starts runs with DN_TEST_LINK_DATA, which an address cannot set"""
    e = Engine().start()
    s = None
    try:
        s = Shell(e.data).start()
        up(s)
        s.page.evaluate(LINK_SPY)
        other = os.path.join(tempdir("dn-link-"), "other data")
        good = LINK + L_CODE
        tries = [("an address that closes the quote and adds a data folder", f'"{SHELL}" --link "{good}" --data "{other}"'),
                 ("a data folder after the address", ["--link", good, "--data", other]),
                 ("a test switch before it", ["--test", "--link", good]),
                 ("the address with no --link", [good]),
                 ("--link with no address", ["--link"]),
                 ("the address twice", ["--link", good, good]),
                 ("a data folder, the version's word and the address", ["--data", other, "--version", good]),
                 ("the installer's word after it", ["--link", good, "--setup", os.path.join(other, "x.msi")]),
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
    `deepnile://app/...` and `deepnile://settings` (the reader's word `kind`), the suite's own product's scheme and
    another scheme (`scheme`: Windows' registration of `deepnile-test` gives the frame an address it does not take),
    one past 139 bytes (`long`; the bound was 64 before round P143: 140.5), one with a space in it (`form`): each start ends 0, the log has one line with the
    reader's word and no part of the address, no frame is started for it when none runs, and with a hidden frame
    running the window stays hidden and the page gets no message. A friend's link that is not whole (eight digits; a
    query after the nine) is the other thing: the window is shown and the page gets
    {"shell":"link","kind":"friend","bad":true}, no digit with it"""
    e = Engine().start()
    s = None
    try:
        drops = [("the pages' own address", "deepnile://app/main/index.html", "kind"), ("another word of ours", "deepnile://settings", "kind"),
                 ("the suite's own scheme", "deepnile-test://friend/" + L_CODE, "scheme"), ("another scheme", "https://friend/" + L_CODE, "scheme"),
                 ("past 139 bytes", LINK + L_CODE + "0" * 113, "long"), ("a space in it", LINK + L_GROUPED, "form")]
        # no frame runs: nothing is started for a dropped address
        rc0, took0 = link_start(e.data, ["--link", drops[0][1]])
        log0 = frame_log(e.data)
        none = rc0 == 0 and took0 < 8 and "START dn-shell" not in log0 and not os.path.exists(os.path.join(e.data, "frame.running")) \
            and log0.count(LINK_DROPPED % "kind") == 1
        s, h, hid = link_frame(e.data)
        ends = []
        for _, address, word in drops:
            before = s.log().count(LINK_DROPPED % word)
            rc, took = link_start(e.data, ["--link", address])
            ends.append((rc, round(took, 1), s.log().count(LINK_DROPPED % word) - before))
        time.sleep(1.0)
        hidden = not u32.IsWindowVisible(h)
        u32.PostMessageW(h, u32.RegisterWindowMessageW("DeepNile-show"), 0, 0)      # shown by the suite, to read its page
        wait_for(lambda: u32.IsWindowVisible(h), 5)
        raw = s.page.evaluate("window.__raw")
        u32.PostMessageW(h, WM_CLOSE, 0, 0)
        rehid = bool(wait_for(lambda: not u32.IsWindowVisible(h), 5))
        log = s.log()
        quiet = LINK_TOOK not in log and LINK_NOT_WHOLE not in log and LINK_HANDED not in log
        parts = [w for w in ("://", "app/main", "index.html", "deepnile-test") if w in log.lower()] + link_pieces(log, L_CODE)
        bad = [f"{name}: ended {rc} in {t} s, its line {n}" for (name, _, _), (rc, t, n) in zip(drops, ends) if rc != 0 or t > 8 or n != 1]
        # a friend's link that is not whole
        rc8, _ = link_start(e.data, ["--link", LINK + L_CODE[:8]])
        shown = bool(wait_for(lambda: u32.IsWindowVisible(h), 5))
        raw8, lk8 = link_seen(s, 1)
        rcq, _ = link_start(e.data, ["--link", LINK + L_CODE + "?a=1"])
        rawq, lkq = link_seen(s, 2)
        not_whole = rawq == [{"shell": "link", "kind": "friend", "bad": True}] * 2 and lkq == [{"kind": "friend", "code": None}] * 2 and len(raw8) == 1
        log = s.log()
        leak = link_pieces(log, L_CODE) + link_pieces(logs_beside(e.data), L_CODE, False)
        ok = none and hid and not bad and hidden and raw == [] and quiet and not parts and rehid and rc8 == 0 and rcq == 0 and shown and not_whole \
            and log.count(LINK_NOT_WHOLE) == 2 and not leak
        report("SH32", ok, f"with no frame running a dropped address ended {rc0} in {took0:.1f} s and started nothing {none}; with a hidden frame, {len(drops)} addresses that are not a friend's link: "
               + ("each ended 0 with its one line and the reader's word" if not bad else " | ".join(bad)) + f"; the window still hidden {hidden}, the page got {raw or 'no message'}, "
               f"nothing taken {quiet}; parts of an address in the log: {parts or 'none'}; a friend's link of eight digits ended {rc8} and one with a query {rcq}: the window shown {shown}, "
               f"the page told twice that a link was not whole, with no digit {not_whole}; of the code in the logs: {leak or 'nothing'}")
    finally:
        if s:
            quit_frame(s)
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
    characters of the invite's text, and how many files could not be read (held open by a running program)"""
    found, unread = [], 0
    for d, _, fns in os.walk(data):
        for fn in fns:
            p = os.path.join(d, fn)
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


def sh33():
    """140.5, a keyed link handed to a running frame: `dn-shell --link deepnile://friend/<the 121 characters>` (139
    bytes, the most a frame reads: LK-I13) ends 0, having given the first window the text in its WM_COPYDATA; the
    first frame, hidden, shows its window; its page gets exactly {"shell":"link","kind":"friend","invite":"<the 121
    characters>"} (LK-I11: the text, never an address); the page's link_taken makes the frame forget it (a later
    hello_state brings no second message, LK-I12); a second keyed link, all of it in capitals, comes to the page in
    lower case; the frame's log has the keyed line and the hand-over's line twice each, the code's line never, and
    no run of 20 characters of the text; no other log of the data folder has one"""
    e = Engine().start()
    s = None
    try:
        s, h, hid = link_frame(e.data)
        rc, took = link_start(e.data, ["--link", LINK + L_INVITE])
        shown = bool(wait_for(lambda: u32.IsWindowVisible(h), 5))
        raw, lk = link_seen(s, 1)
        first = raw == [KEYED_MSG]
        time.sleep(0.5)                                # the page's link_taken reaches the frame
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
        time.sleep(1.0)
        forgot = s.page.evaluate("window.__raw.length") == 1
        rc2, _ = link_start(e.data, ["--link", (LINK + L_INVITE).upper()])
        raw2, lk2 = link_seen(s, 2)
        second = raw2[1:] == [KEYED_MSG]
        log = s.log()
        lines = (log.count(LINK_KEYED), log.count(LINK_HANDED), log.count(LINK_TOOK), log.count(LINK_NOT_WHOLE))
        leak = invite_pieces(log) + invite_pieces(logs_beside(e.data))
        words = [w for w in ("deepnile:", "friend/") if w in log.lower()]
        still = s.p.poll() is None
        ok = hid and rc == 0 and took < 8 and shown and first and forgot and rc2 == 0 and second and lines == (2, 2, 0, 0) and not leak and not words and still
        report("SH33", ok, f"the frame hidden {hid}; a keyed link's start ended {rc} in {took:.1f} s: the window shown {shown}, the page got the kind and the 121 characters and nothing else {first} "
               f"({len(raw)} message); after its link_taken a hello_state brought no second {forgot}; a second keyed link, in capitals, ended {rc2} and its text came in lower case {second}; "
               f"the log's lines (keyed, handed, a code's, not whole) {lines}; runs of 20 characters of the text in the logs: {leak}; of an address in the frame's log: {words or 'nothing'}; "
               f"the first frame goes on {still}; what bridge.js handed on (said, not counted): {handed_on(lk2)} (needs a frame of round P143 or later, named by DN_SHELL)")
    finally:
        if s:
            quit_frame(s)
            s.close()
        e.close()


def sh34():
    """140.5 and 137.5, a keyed link that starts the frame: no frame runs, so the link start goes on as a plain start
    with the invite held for its page. The frame is a copy in a folder of the suite's, as an install lays it, and
    the page beside it is the suite's own (SPY_PAGE: a link start takes no --ui and no --page, LK-I7), which keeps
    every link message from its first moment. The start stays as the frame: its log says a link started it (the same
    line as for a code: it does not say which), its window is shown, and the page, which was not there when the link
    came, gets the 121 characters at its hello_state; the frame forgot them at the page's link_taken (a later
    hello_state brings no message); no log and no file of the data folder has a run of 20 characters of the text.
    THE PAGE IS REACHED as SH30 reaches it, through the frame's own test hook (DN_TEST_LINK_PORT, round P145): with
    an older frame the case says the page was not reached and fails there"""
    import shutil
    e = Engine().start()
    s = None
    try:
        stage = tempdir("dn-link-")
        exe = os.path.join(stage, "dn-shell.exe")
        shutil.copy2(SHELL, exe)
        shutil.copytree(UI, os.path.join(stage, "ui"))
        for name, text in (("index.html", SPY_PAGE), ("spy.js", SPY_JS), ("spy2.js", SPY2_JS)):
            with open(os.path.join(stage, "ui", "main", name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        s = Shell(e.data)
        env = dict(os.environ, DN_TEST_LINK_DATA=e.data, DN_TEST_LINK_PORT=str(s.port))
        s.p = subprocess.Popen([exe, "--link", LINK + L_INVITE], env=env)
        started = bool(wait_for(lambda: LINK_STARTED in s.log(), 20))
        h = wait_for(lambda: frame_any(s.p.pid), 20)
        shown = bool(h) and bool(wait_for(lambda: u32.IsWindowVisible(h), 20))
        stayed = s.p.poll() is None
        reached = link_attach(s)
        got = forgot = False
        n = 0
        lk = []
        if reached:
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
        leak = invite_pieces(log) + invite_pieces(logs_beside(e.data))
        held, unread = files_with_invite(e.data)
        ok = started and plain and shown and stayed and reached and got and forgot and not leak and not held
        report("SH34", ok, f"no frame was running: the keyed link's start stayed as the frame {stayed}, one START and the link's line {started and plain}, its window shown {shown}; "
               f"the page reached through the test hook's port {reached}" + ("" if reached else " (NOT REACHED: nothing of the page could be read; needs a frame of round P145 or later)") +
               f"; the page got the kind and the 121 characters at its hello_state and nothing else {got} ({n} message); a later hello_state brought no message {forgot}; "
               f"runs of 20 characters of the text in the logs: {leak}; files of the data folder that hold one: {held or 'none'} ({unread} could not be read); "
               f"what bridge.js handed on (said, not counted): {handed_on(lk)}")
    finally:
        if s and s.p:
            quit_frame(s)
            s.close()
        e.close()


def sh35():
    """140.5, LK-I13 and 137.5 for the long form. An address of 140 bytes is dropped as `long` before it is read: a
    whole keyed link with one more character, and a code's link filled to 140 bytes; each start ends 0, the log has
    the one line with the reader's word, the hidden window stays hidden and the page gets nothing. A keyed link that
    is not whole is the other thing: one character outside base32 (a digit 1) in its 121, and one of 120 characters:
    the window is shown and the page is told twice that a link is not whole, {"shell":"link","kind":"friend",
    "bad":true}, with nothing of the text. Nothing is taken as an invite, and the log has no run of 20 characters
    of the text"""
    e = Engine().start()
    s = None
    try:
        s, h, hid = link_frame(e.data)
        longs = [("a whole keyed link and one character more", LINK + L_INVITE + "a"), ("a code's link filled to 140 bytes", LINK + L_CODE + "0" * 113)]
        sizes = [len(a) for _, a in longs]
        ends = []
        for _, address in longs:
            before = s.log().count(LINK_DROPPED % "long")
            rc, took = link_start(e.data, ["--link", address])
            ends.append((rc, round(took, 1), s.log().count(LINK_DROPPED % "long") - before))
        time.sleep(1.0)
        hidden = not u32.IsWindowVisible(h)
        log = s.log()
        quiet = LINK_KEYED not in log and LINK_TOOK not in log and LINK_NOT_WHOLE not in log and LINK_HANDED not in log
        bad = [f"{name}: ended {rc} in {t} s, its line {n}" for (name, _), (rc, t, n) in zip(longs, ends) if rc != 0 or t > 8 or n != 1]
        # a keyed link that is not whole: the page is told, and it is the first thing the page hears
        rc1, _ = link_start(e.data, ["--link", LINK + L_INVITE[:5] + "1" + L_INVITE[6:]])
        shown = bool(wait_for(lambda: u32.IsWindowVisible(h), 5))
        raw1, _ = link_seen(s, 1)
        rc2, _ = link_start(e.data, ["--link", LINK + L_INVITE[:120]])
        raw2, lk2 = link_seen(s, 2)
        not_whole = len(raw1) == 1 and raw2 == [BAD_MSG] * 2
        log = s.log()
        leak = invite_pieces(log) + invite_pieces(logs_beside(e.data))
        ok = hid and sizes == [140, 140] and not bad and hidden and quiet and rc1 == 0 and rc2 == 0 and shown and not_whole \
            and log.count(LINK_NOT_WHOLE) == 2 and LINK_KEYED not in log and not leak
        report("SH35", ok, f"with a hidden frame, {len(longs)} addresses of {sizes} bytes: " + ("each ended 0 with its one line and the reader's word `long`" if not bad else " | ".join(bad)) +
               f"; the window still hidden {hidden}, nothing taken or handed {quiet}; a keyed link with a character outside base32 ended {rc1} and one of 120 characters {rc2}: "
               f"the window shown {shown}, and all the page ever got is two messages that a link was not whole, with nothing of the text {not_whole} ({len(raw2)} messages); "
               f"the log's not-whole line {log.count(LINK_NOT_WHOLE)} times, the keyed line {log.count(LINK_KEYED)}; runs of 20 characters of the text in the logs: {leak}; "
               f"what bridge.js handed on (said, not counted): {handed_on(lk2)}")
    finally:
        if s:
            quit_frame(s)
            s.close()
        e.close()


def sh36():
    """140.6 and LK-I12: an invite's text is in no log and no file. One data folder is given everything SH33 to SH35
    give theirs: a keyed link to the running frame, the same in capitals, an address of 140 bytes that holds the
    whole text, a keyed link with a character outside base32 and one cut to 120 characters. Then the frame's log has
    the exact line "a friend's link (keyed): its invite goes to the page" twice and no run of 20 characters of the
    text, in either case; every line of it that speaks of a link is one of the frame's fixed lines; the other logs
    of the folder have no run; and no file under the data folder has one (read as bytes, and as UTF-16)"""
    e = Engine().start()
    s = None
    try:
        s, h, hid = link_frame(e.data)
        gave = [link_start(e.data, ["--link", a])[0] for a in
                (LINK + L_INVITE, (LINK + L_INVITE).upper(), LINK + L_INVITE + "a", LINK + L_INVITE[:5] + "1" + L_INVITE[6:], LINK + L_INVITE[:120])]
        raw, _ = link_seen(s, 4)
        came = raw == [KEYED_MSG, KEYED_MSG, BAD_MSG, BAD_MSG]
        time.sleep(1.0)
        log = s.log()
        # round P145: a frame of that round also says, by its kind alone, that the page took each link (fixed lines too)
        fixed = (LINK_KEYED, LINK_NOT_WHOLE, LINK_HANDED, LINK_DROPPED % "long", LINK_PAGE_TOOK % K_KEYED, LINK_PAGE_TOOK % K_BAD)
        spoke = [ln for ln in log.splitlines() if " LINK " in ln or "friend's link" in ln]
        other = sum(1 for ln in spoke if not any(ln.endswith(x) for x in fixed))
        counts = (log.count(LINK_KEYED), log.count(LINK_NOT_WHOLE), log.count(LINK_HANDED), log.count(LINK_DROPPED % "long"))
        leak = invite_pieces(log)
        beside = invite_pieces(logs_beside(e.data))
        held, unread = files_with_invite(e.data)
        longest = max((len(x) for x in re.findall(r"[a-z2-7]+", log.lower())), default=0)
        ok = hid and gave == [0] * 5 and came and counts == (2, 2, 4, 1) and other == 0 and not leak and not beside and not held
        report("SH36", ok, f"five link starts ended {gave}; the page got the text twice and \"not whole\" twice {came}; the frame's log: the keyed line, the not-whole line, the hand-over's and "
               f"the dropped one's {counts} times, {len(spoke)} lines speak of a link and {other} of them are not the frame's fixed lines; runs of 20 characters of the text in it: {leak} "
               f"(its longest run of base32 characters is {longest} long); in the folder's other logs: {beside}; files of the data folder that hold one: {held or 'none'} "
               f"({unread} could not be read: held open by the running programs)")
    finally:
        if s:
            quit_frame(s)
            s.close()
        e.close()


# ---------------------------------------------------------------- the address link, the hook, the hold and the log's kinds (program-spec 142, 137.5, 137.10; round P145)
# Written in round P145 and not run. They need the frame of round P145 or later (0.1.25), named by DN_SHELL.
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
    ends 0, having given the first window the 40 characters in its WM_COPYDATA; the first frame, hidden, shows its
    window; its page gets exactly {"shell":"link","kind":"credits","to":"<the 40 characters>"}; the page's link_taken
    makes the frame forget it (a later hello_state brings no second message); a second address link, its scheme, its
    word and its address in capitals, comes to the page in lower case; a friend's link after them gives its nine
    digits (one link is held, the newest of any kind, and the kinds never read as each other); the frame's log has
    the credits line and its hand-over's twice, the code's once each, the page's taking by kind, and no run of 10
    characters of the address, no scheme and no word with its slash (CRD-I7); no other log of the folder has a run"""
    e = Engine().start()
    s = None
    try:
        s, h, hid = link_frame(e.data)
        rc, took = link_start(e.data, ["--link", CLINK + L_ADDR])
        shown = bool(wait_for(lambda: u32.IsWindowVisible(h), 5))
        raw, _ = link_seen(s, 1)
        first = raw == [CREDITS_MSG]
        time.sleep(0.5)                                # the page's link_taken reaches the frame
        s.page.evaluate("() => { chrome.webview.postMessage({shell: 'hello_state'}); return true; }")
        time.sleep(1.0)
        forgot = s.page.evaluate("window.__raw.length") == 1
        rc2, _ = link_start(e.data, ["--link", "DeepNile://Credits/" + L_ADDR.upper()])
        raw2, _ = link_seen(s, 2)
        second = raw2[1:] == [CREDITS_MSG]
        rc3, _ = link_start(e.data, ["--link", LINK + L_CODE])
        raw3, lk3 = link_seen(s, 3)
        third = raw3[2:] == [CODE_MSG]
        wait_for(lambda: s.log().count(LINK_PAGE_TOOK % K_CODE) >= 1, 3)
        log = s.log()
        lines = (log.count(LINK_CREDITS), log.count(LINK_CREDITS_HANDED), log.count(LINK_TOOK), log.count(LINK_HANDED), log.count(LINK_CREDITS_NOT_WHOLE))
        took_by = (log.count(LINK_PAGE_TOOK % K_CREDITS), log.count(LINK_PAGE_TOOK % K_CODE), log.count("the page took the link"))
        leak = address_pieces(log) + address_pieces(logs_beside(e.data))
        words = [w for w in ("deepnile:", "credits/", "friend/") if w in log.lower()] + link_pieces(log, L_CODE, False)
        still = s.p.poll() is None
        ok = hid and rc == 0 and took < 8 and shown and first and forgot and rc2 == 0 and second and rc3 == 0 and third and lines == (2, 2, 1, 1, 0) \
            and took_by == (2, 1, 3) and not leak and not words and still
        report("SH37", ok, f"the frame hidden {hid}; an address link's start ended {rc} in {took:.1f} s: the window shown {shown}, the page got the kind and the 40 characters and nothing else {first} "
               f"({len(raw)} message); after its link_taken a hello_state brought no second {forgot}; a second address link, in capitals, ended {rc2} and its address came in lower case {second}; "
               f"a friend's link after them ended {rc3} and gave its nine digits {third}; the log's lines (credits, its hand-over, a code's, its hand-over, credits not whole) {lines}; "
               f"the page's taking (a credits link, a code's link, all) {took_by}; runs of 10 characters of the address in the logs: {leak}; of an address or the code in the frame's log: "
               f"{words or 'nothing'}; the first frame goes on {still}; what bridge.js handed on (said, not counted: the pages' side is the pages' suite's): {handed_on(lk3)} "
               f"(needs a frame of round P145 or later, named by DN_SHELL)")
    finally:
        if s:
            quit_frame(s)
            s.close()
        e.close()


def sh38():
    """142 and 137.5, an address link that starts the frame, read through the test hook of round P145 (137.10): no
    frame runs, so the link start goes on as a plain start with the address held for its page. The frame is a copy in
    a folder of the suite's, as an install lays it, and the page beside it is the suite's own (SPY_PAGE: a link start
    takes no --ui and no --page, LK-I7). DN_TEST_LINK_PORT, beside DN_TEST_LINK_DATA, names the port the suite reads
    the page through: the frame's log has the hook's one line, and the page is reached. The start stays as the frame:
    its log says a credits link started it (never the friend link's line), its window is shown, and the page, which was
    not there when the link came, gets the 40 characters at its hello_state; the frame forgot them at the page's
    link_taken (a later hello_state brings no message) and its log says a credits link was taken; no log has a run
    of 10 characters of the address"""
    import shutil
    e = Engine().start()
    s = None
    try:
        stage = tempdir("dn-link-")
        exe = os.path.join(stage, "dn-shell.exe")
        shutil.copy2(SHELL, exe)
        shutil.copytree(UI, os.path.join(stage, "ui"))
        for name, text in (("index.html", SPY_PAGE), ("spy.js", SPY_JS), ("spy2.js", SPY2_JS)):
            with open(os.path.join(stage, "ui", "main", name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        s = Shell(e.data)
        s.p = subprocess.Popen([exe, "--link", CLINK + L_ADDR], env=dict(os.environ, DN_TEST_LINK_DATA=e.data, DN_TEST_LINK_PORT=str(s.port)))
        started = bool(wait_for(lambda: LINK_CREDITS_STARTED in s.log(), 20))
        h = wait_for(lambda: frame_any(s.p.pid), 20)
        shown = bool(h) and bool(wait_for(lambda: u32.IsWindowVisible(h), 20))
        stayed = s.p.poll() is None
        hooked = s.log().count(LINK_HOOK) == 1
        reached = link_attach(s)
        got = forgot = False
        n = 0
        lk = []
        if reached:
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
        leak = address_pieces(log) + address_pieces(logs_beside(e.data))
        ok = started and plain and shown and stayed and hooked and reached and got and forgot and taken_line and not leak
        report("SH38", ok, f"no frame was running: the address link's start stayed as the frame {stayed}, one START and the credits link's line {started and plain}, its window shown {shown}; "
               f"the log's line for the test hook {hooked}; the page reached through the hook's port {reached}" + ("" if reached else " (NOT REACHED: nothing of the page could be read)") +
               f"; the page got the kind and the 40 characters at its hello_state and nothing else {got} ({n} message); a later hello_state brought no message {forgot}; "
               f"the log says a credits link was taken, once {taken_line}; runs of 10 characters of the address in the logs: {leak}; "
               f"what bridge.js handed on (said, not counted): {handed_on(lk)}")
    finally:
        if s and s.p:
            quit_frame(s)
            s.close()
        e.close()


def sh39():
    """142 and 137.5 for the address link. Dropped, each start ending 0 with the one line and the reader's word, the
    hidden window still hidden: an address of 140 bytes that begins as an address link (`long`, before it is read),
    another word (`deepnile://credit/`), a port after the word, a user part before it (`kind`), a space in the
    address (`form`). An address link that is not whole is the other thing: 39 characters, 41, a letter past f, a
    query, a second path part (an amount) and no address at all: the window is shown and the page is told each time
    {"shell":"link","kind":"credits","bad":true}, with no character of an address. Those six are all the page ever
    gets; nothing is taken as an address, and the log has no run of 10 characters of the address"""
    e = Engine().start()
    s = None
    try:
        s, h, hid = link_frame(e.data)
        drops = [("140 bytes that begin as an address link", CLINK + L_ADDR + "0" * 81, "long"), ("another word", "deepnile://credit/" + L_ADDR, "kind"),
                 ("a port after the word", "deepnile://credits:1/" + L_ADDR, "kind"), ("a user part before it", "deepnile://x@credits/" + L_ADDR, "kind"),
                 ("a space in the address", CLINK + L_ADDR[:20] + " " + L_ADDR[20:], "form")]
        size = len(drops[0][1])
        ends = []
        for _, address, word in drops:
            before = s.log().count(LINK_DROPPED % word)
            rc, took = link_start(e.data, ["--link", address])
            ends.append((rc, round(took, 1), s.log().count(LINK_DROPPED % word) - before))
        time.sleep(1.0)
        hidden = not u32.IsWindowVisible(h)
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
                shown = bool(wait_for(lambda: u32.IsWindowVisible(h), 5))
            link_seen(s, i + 1)
        raw = s.page.evaluate("window.__raw")
        not_whole = raw == [CREDITS_BAD_MSG] * len(halves)
        wait_for(lambda: s.log().count(LINK_PAGE_TOOK % K_CBAD) >= len(halves), 3)
        log = s.log()
        leak = address_pieces(log) + address_pieces(logs_beside(e.data))
        words = [w for w in ("deepnile:", "credits/", "credit/") if w in log.lower()]
        ok = hid and size == 140 and not bad and hidden and quiet and rcs == [0] * len(halves) and shown and not_whole \
            and log.count(LINK_CREDITS_NOT_WHOLE) == len(halves) and LINK_CREDITS not in log and log.count(LINK_PAGE_TOOK % K_CBAD) == len(halves) and not leak and not words
        report("SH39", ok, f"with a hidden frame, {len(drops)} addresses that are not an address link (the first of {size} bytes): " +
               ("each ended 0 with its one line and the reader's word" if not bad else " | ".join(bad)) + f"; the window still hidden {hidden}, nothing taken or handed {quiet}; "
               f"{len(halves)} address links that are not whole ended {rcs}: the window shown {shown}, and all the page ever got is {len(raw)} messages that a credits link was not whole, "
               f"with no character of an address {not_whole}; the log's not-whole line {log.count(LINK_CREDITS_NOT_WHOLE)} times, the page's taking of them {log.count(LINK_PAGE_TOOK % K_CBAD)}; "
               f"runs of 10 characters of the address in the logs: {leak}; of an address in the frame's log: {words or 'nothing'}")
    finally:
        if s:
            quit_frame(s)
            s.close()
        e.close()


def sh40():
    """137.5: a link that arrives while the installer's window holds the first frame is dropped and logged. The frame
    is started as the setup's window on the suite's data folder (SH24's way: it stops at the room check, Windows
    Installer never runs). Five link starts find it: a code's link, a keyed one, a friend's link that is not whole,
    an address link and one that is not whole. Each ends 0 (the first window answered); the setup's log has the
    refusal's line for each, by its kind alone (a friend's link three times, a credits link twice), no line of the
    kind LINK, and no piece of the code, the invite's text or the address; the setup's window goes on.
    Not driven here: the removal's window (`--remove-run`), which ends by removing its own program; it takes the same
    one line of the frame's code (the window is not the program's own)"""
    e = Engine().start()
    s = None
    try:
        d = tempdir("dn-setup-")
        s = Shell(e.data, extra=["--setup", os.path.join(d, "none.msi"), "--setup-data", os.path.join(d, "data"),
                                 "--setup-name", "DeepNile Test", "--setup-test-free-mb", "0"]).start(connect=False)
        h = wait_for(lambda: frame_any(s.p.pid), 20)
        gives = [LINK + L_CODE, LINK + L_INVITE, LINK + L_CODE[:8], CLINK + L_ADDR, CLINK + L_ADDR[:39]]
        ends = [link_start(e.data, ["--link", a], timeout=15) for a in gives]
        time.sleep(0.5)
        log = s.log()
        refused = (log.count(LINK_IN_SETUP % "a friend's link"), log.count(LINK_IN_SETUP % "a credits link"))
        handed = (log.count(LINK_HANDED), log.count(LINK_CREDITS_HANDED))
        taken = [x for _, x in link_lines(log)]
        leak = link_pieces(log, L_CODE) + ["an invite's run"] * bool(invite_pieces(log)) + ["an address's run"] * bool(address_pieces(log))
        still = s.p.poll() is None and bool(h) and bool(u32.IsWindow(h))
        bad = [f"start {i + 1}: ended {rc} in {t:.1f} s" for i, (rc, t) in enumerate(ends) if rc != 0 or t > 8]
        ok = bool(h) and not bad and refused == (3, 2) and handed == (3, 2) and not taken and not leak and still
        report("SH40", ok, f"the setup's window is the first frame {bool(h)}; five link starts: " + ("each ended 0" if not bad else " | ".join(bad)) +
               f"; the refusal's line (a friend's link, a credits link) {refused}, the second starts' hand-over lines {handed}; lines of the kind LINK: {len(taken)}; "
               f"of the code, the invite or the address in the log: {leak or 'nothing'}; the setup's window goes on {still}")
    finally:
        if s:
            s.close()
        e.close()


def hold_frame(data, ms):
    """a frame on the suite's own page that never answers link_taken (HOLD_PAGE), its hold of a link made MS by the
    test switch DN_TEST_LINK_HOLD_MS (read with --test only); the page is reached through the frame's test port"""
    stage = tempdir("dn-hold-")
    ui = os.path.join(stage, "ui")
    os.makedirs(os.path.join(ui, "hold"))
    for name, text in (("index.html", HOLD_PAGE), ("hold.js", HOLD_JS)):
        with open(os.path.join(ui, "hold", name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    s = Shell(data, page="hold/index.html")
    s.p = subprocess.Popen([SHELL, "--data", data, "--ui", ui, "--engine", ENGINE, "--page", "hold/index.html", "--test", "--debug-port", str(s.port)],
                           env=dict(os.environ, DN_TEST_LINK_HOLD_MS=str(ms)))
    if not link_attach(s, ready="Array.isArray(window.__raw)"):
        s.close()
        raise RuntimeError("the hold's page was not reached")
    return s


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
    --test (a frame without --test opens on the person's screen and data)"""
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
        leak = link_pieces(log, L_CODE) + link_pieces(log, L_CODE2, False) + ["an invite's run"] * bool(invite_pieces(log)) + ["an address's run"] * bool(address_pieces(log))
        still = s.p.poll() is None
        bad = [f"{k}: start ended {rc}, the page got it {g}, dropped {d}, nothing at a later hello_state {a}" for k, rc, g, d, a in rows if rc != 0 or not (g and d and a)]
        ok = said and not bad and newer and once and timed and never and not leak and still
        report("SH41", ok, f"the log names the test's hold of {HOLD_MS} ms {said}; five kinds of link held by a page that never answers: " +
               ("each given to the page, dropped by its kind and gone at a later hello_state" if not bad else " | ".join(bad)) +
               f"; a link replaced inside its hold: dropped as the newer kind {newer}, once {once}; seconds from each link's line to its drop, by the log's own times: {gaps} "
               f"(each the hold or up to 2 s more {timed}); the log never says a page took a link, nor two minutes {never}; of the code, the invite or the address in it: {leak or 'nothing'}; "
               f"the frame goes on {still} (a check of times: it counts after ten passes)")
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
    scheme and no word with its slash"""
    e = Engine().start()
    s = None
    try:
        s, h, hid = link_frame(e.data)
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
        leak = link_pieces(log, L_CODE) + ["an invite's run"] * bool(invite_pieces(log)) + ["an address's run"] * bool(address_pieces(log)) + [w for w in ("credits/",) if w in log.lower()]
        bad = [f"{k}: start ended {rc}, its line {sd}" for k, rc, sd in rows if rc != 0 or not sd]
        ok = hid and not bad and counts == [1] * 5 and total == 5 and len(spoke) == 10 and other == 0 and not dropped and not leak
        report("SH42", ok, f"five links handed to a frame whose page answers: " + ("each start ended 0 and the log said the page took it, by its kind" if not bad else " | ".join(bad)) +
               f"; the taking's line for each kind {counts}, {total} in all after two more link_taken with nothing held; {len(spoke)} lines of the kind LINK, {other} of them not the frame's "
               f"fixed lines; a link dropped by the hold {dropped}; of the code, the invite or the address in the log: {leak or 'nothing'}")
    finally:
        if s:
            quit_frame(s)
            s.close()
        e.close()


# ---- round P149 (program-spec 159; the frame 0.1.26): the number of a held link, and the answer that names it (LK-I19)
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
    forgets it: the log says the page took a credits link, and a hello_state brings nothing. The log has no piece of
    the code and no run of the address"""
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
        leak = link_pieces(log, L_CODE) + ["an address's run"] * bool(address_pieces(log))
        still = s.p.poll() is None
        ok = rc1 == 0 and rc2 == 0 and given and left and held and held2 and again and once and took and gone and lines == (1, 1, 0) and not leak and still
        report("SH43", ok, f"a code's link then an address link, no answer between: the starts ended {(rc1, rc2)}, the page got both, numbered {ns[:2]} {given}; the first link's answer, twice: "
               f"the log said once that it was left, by the held link's kind {left}, and a hello_state brought the address link again {held}; four answers that name no link held: still held "
               f"{held2}, the same message with the number 2 each time {again}, one line in all and no taking {once}; the answer with the number 2: the page took a credits link {took} and a "
               f"hello_state brought nothing {gone}; the log's lines (left, taken, dropped) {lines}; of the code or the address in it: {leak or 'nothing'}; the frame goes on {still} {NEEDS_149}")
    finally:
        if s:
            s.close()
        e.close()


def sh44():
    """159, the answer with the held link's number forgets it, and the numbers go on. Three links one after the other
    to a frame whose page is the suite's own (a code's link, a keyed one, an address link that is not whole), each
    answered by the suite with the number its message carried: the numbers are 1, 2 and 3; after each answer the log
    says the page took a link of that kind, once, and a hello_state brings nothing. No answer was left, nothing was
    dropped by the clock, and the log has no piece of the code, the invite's text or the address"""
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
        leak = link_pieces(log, L_CODE) + ["an invite's run"] * bool(invite_pieces(log)) + ["an address's run"] * bool(address_pieces(log))
        still = s.p.poll() is None
        bad = [f"{k}: start ended {rc}, the page got it with its number {g}, the log said it was taken {t}, nothing at a later hello_state {a}" for k, rc, g, t, a in rows
               if rc != 0 or not (g and t and a)]
        ok = not bad and ns == [1, 2, 3] and lines == (0, 3, 0) and not leak and still
        report("SH44", ok, "three links, each answered with the number its message carried: " + ("each forgotten at its answer, the log naming its kind" if not bad else " | ".join(bad)) +
               f"; the numbers the page was given {ns}; the log's lines (left, taken, dropped) {lines}; of the code, the invite or the address in it: {leak or 'nothing'}; "
               f"the frame goes on {still} {NEEDS_149}")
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
        leak = link_pieces(log, L_CODE) + ["an address's run"] * bool(address_pieces(log))
        still = s.p.poll() is None
        bad = [f"{k}: start ended {rc}, the page got it {g}, the log said it was taken {t}, nothing at a later hello_state {a}" for k, rc, g, t, a in rows if rc != 0 or not (g and t and a)]
        ok = not bad and ns == [1, 2] and lines == (0, 2, 0) and not leak and still
        report("SH45", ok, "two links, each answered with no number, as an older page answers: " + ("each forgotten at its answer, the log naming its kind" if not bad else " | ".join(bad)) +
               f"; the numbers the page was given {ns}; the log's lines (left, taken, dropped) {lines}; of the code or the address in it: {leak or 'nothing'}; the frame goes on {still} "
               f"{NEEDS_149}")
    finally:
        if s:
            s.close()
        e.close()


TESTS = {"SH1": sh1, "SH2": sh2, "SH3": sh3, "SH4": sh4, "SH5": sh5, "SH6": sh6, "SH7": sh7, "SH8": sh8, "SH9": sh9, "SH10": sh10,
         "SH11": sh11, "SH12": sh12, "SH13": sh13, "SH14": sh14, "SH15": sh15, "SH16": sh16, "SH17": sh17, "SH18": sh18, "SH19": sh19, "SH20": sh20, "SH21": sh21,
         "SH22": sh22, "SH23": sh23, "SH24": sh24, "SH25": sh25, "SH26": sh26, "SH27": sh27, "SH28": sh28,
         "SH29": sh29, "SH30": sh30, "SH31": sh31, "SH32": sh32, "SH33": sh33, "SH34": sh34, "SH35": sh35, "SH36": sh36,
         "SH37": sh37, "SH38": sh38, "SH39": sh39, "SH40": sh40, "SH41": sh41, "SH42": sh42, "SH43": sh43, "SH44": sh44, "SH45": sh45}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
