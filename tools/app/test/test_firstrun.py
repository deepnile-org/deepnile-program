#!/usr/bin/env python3
"""The first run's page (docs/program-spec.md 29-32): FR11 to FR19; in the frame, through its test port, every
window off the screen. FR15 and FR16 use this computer's clipboard: the text found on it is kept and put back after,
and every text a test puts there is marked out of Windows' clipboard history and cloud clipboard.

    python tools/app/test/test_firstrun.py [FR11 ...]
"""
import json
import os
import re
import shutil
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_shell import Shell, frame_hwnd, u32, wait_js  # noqa: E402
from engtest import Engine, report, run, tempdir, wait_for  # noqa: E402
import ctypes  # noqa: E402
import ctypes.wintypes as wt  # noqa: E402


class First:
    """a new engine (no agreement) and the frame on its main page, which sends an unfinished first run to its page"""

    def __init__(self, extra=()):
        self.e = Engine().start()
        self.s = Shell(self.e.data, page="main/index.html", extra=extra)
        try:
            self.s.start()
            self.p = self.s.page
            wait_js(self.p, "location.pathname.endsWith('/firstrun/index.html') && window.DNE && DNE.state === 'up' && !document.getElementById('s-share').hidden", 15000)
            self.p.wait_for_timeout(200)
        except Exception:
            self.close()
            raise

    def state(self):
        c = self.e.chan()
        r = c.call("state.get")["r"]
        c.close()
        return r

    def offer(self):
        c = self.e.chan()
        r = c.call("offer.get")["r"]
        c.close()
        return r

    def close(self):
        self.s.close()
        self.e.close()


def words_step(f, skip=False, wrong_first=False):
    """the recovery words: written down and two asked back, or skipped behind the two warnings"""
    wait_js(f.p, "!document.getElementById('s-words').hidden && document.querySelectorAll('#words li').length === 24", 5000)
    if skip:
        for b in ("skip", "skip-yes", "skip-yes"):
            f.p.evaluate(f"document.getElementById('{b}').click()")
            time.sleep(0.15)
        return "skipped"
    words = f.p.evaluate("[...document.querySelectorAll('#words li')].map(li => li.textContent)")
    f.p.evaluate("document.getElementById('wrote').click()")
    wait_js(f.p, "!document.getElementById('ask').hidden", 3000)
    hidden_words = f.p.evaluate("document.querySelectorAll('#words li').length")
    pos = [int(x) for x in f.p.evaluate("[...document.querySelectorAll('#ask-line bdi')].map(b => b.textContent)")]
    if wrong_first:
        f.p.fill("#ask-a", "wrong"); f.p.fill("#ask-b", "words")
        f.p.evaluate("document.getElementById('check').click()")
        wait_js(f.p, "!document.getElementById('ask-bad').hidden && !document.getElementById('again').hidden", 3000)
        f.p.evaluate("document.getElementById('again').click()")
        wait_js(f.p, "document.querySelectorAll('#words li').length === 24", 3000)
        again = f.p.evaluate("[...document.querySelectorAll('#words li')].map(li => li.textContent)")
        assert again == words, "the words shown again differ"
        f.p.evaluate("document.getElementById('wrote').click()")
        wait_js(f.p, "!document.getElementById('ask').hidden", 3000)
        pos = [int(x) for x in f.p.evaluate("[...document.querySelectorAll('#ask-line bdi')].map(b => b.textContent)")]
    f.p.fill("#ask-a", words[pos[0] - 1]); f.p.fill("#ask-b", words[pos[1] - 1])
    f.p.evaluate("document.getElementById('check').click()")
    return f"confirmed (asked {pos}; the words left the screen while asked: {hidden_words == 0})"


def walk(f, share, skip=False, wrong_first=False):
    """the user's way through the built steps"""
    if not share:
        f.p.evaluate("document.querySelector('#s-share .r-opt[data-v=no]').click()")
    f.p.evaluate("document.getElementById('agree').click()")
    wait_js(f.p, "!document.getElementById('s-identity').hidden", 5000)
    f.p.evaluate("document.getElementById('identity-go').click()")
    f.words = words_step(f, skip, wrong_first)
    wait_js(f.p, "!document.getElementById('s-measure').hidden", 5000)
    wait_js(f.p, "!document.getElementById('measured').hidden", 5000)
    seen = f.p.evaluate("['m-card', 'm-memory', 'm-disk', 'm-line'].map(i => document.getElementById(i).textContent)")
    fill = f.p.evaluate("document.getElementById('link-fill').style.strokeDasharray")
    f.p.evaluate("document.getElementById('measured').click()")
    wait_js(f.p, "!document.getElementById('s-ready').hidden", 5000)
    ready = f.p.evaluate("document.getElementById('ready-line').textContent")
    return seen, fill, ready


def fr11():
    """Agree and start sets sharing as chosen and the agreement; the measures draw; Open DeepNile opens the main window"""
    f = First()
    try:
        h = frame_hwnd(f.s.p.pid)
        r = wt.RECT(); u32.GetWindowRect(h, ctypes.byref(r))
        dpi = u32.GetDpiForWindow(h)
        small = (round((r.right - r.left) * 96 / dpi), round((r.bottom - r.top) * 96 / dpi))
        seen, fill, ready = walk(f, True)
        s = f.state()
        agreed = s["first_run"]["step"] == "ready"
        on = f.offer()["on"]
        f.p.evaluate("document.getElementById('open').click()")
        wait_js(f.p, "location.pathname.endsWith('/main/index.html') && !document.getElementById('give').hidden", 10000)
        done = f.state()["first_run"]["done"]
        ok = small == (760, 540) and agreed and on is True and "measuring" not in " ".join(seen) and fill.startswith("100") and done and "GB" in ready
        report("FR11", ok, f"the window {small[0]} by {small[1]}; after Agree and start: sharing on {on}; the words {f.words}; step {s['first_run']['step']}; the measures shown: {seen}; the link drawn {fill}; Open DeepNile: the main window, first run done {done}")
    finally:
        f.close()


def fr12():
    """Don't share sets on false, and the first run still ends ready; the offer says public false"""
    f = First()
    try:
        walk(f, False, skip=True)
        on = f.offer()["on"]
        rec = f.state()
        offer_file = os.path.join(f.e.data, "keys", "device.key.offer")
        pub = json.load(open(offer_file, encoding="utf-8"))["public"]
        f.p.evaluate("document.getElementById('open').click()")
        done = wait_for(lambda: f.state()["first_run"]["done"], 5)
        report("FR12", on is False and pub is False and bool(done), f"Don't share: on {on}, the offer public {pub}; the first run ended: {bool(done)}")
    finally:
        f.close()


def fr13():
    """a stop in the middle (the window closed at the measures, the engine stopped) goes on from there"""
    f = First()
    try:
        f.p.evaluate("document.getElementById('agree').click()")
        wait_js(f.p, "!document.getElementById('s-identity').hidden", 5000)
        f.s.close()
        f.e.quit()
        f.e.start()
        f.s = Shell(f.e.data, page="main/index.html").start()
        f.p = f.s.page
        wait_js(f.p, "location.pathname.endsWith('/firstrun/index.html') && window.DNE && DNE.state === 'up' && !document.getElementById('s-identity').hidden", 15000)
        where = f.p.evaluate("['s-share', 's-identity', 's-words', 's-measure', 's-ready'].filter(i => !document.getElementById(i).hidden)[0]")
        report("FR13", where == "s-identity", f"after a stop at the identity, the first run opened at: {where} (not back at the question)")
    finally:
        f.close()


def fr14():
    """the identity and the words: a wrong pair, the words shown again, the right pair; the engine's identity after"""
    f = First()
    try:
        f.p.evaluate("document.getElementById('agree').click()")
        wait_js(f.p, "!document.getElementById('s-identity').hidden", 5000)
        no_disabled = f.p.evaluate("document.querySelector('#s-identity .r-opt[data-v=no]').disabled")
        yes_kept = f.p.evaluate("document.querySelector('#s-identity .r-opt[data-v=yes]').getAttribute('aria-checked') === 'true'")
        f.p.evaluate("document.getElementById('identity-go').click()")
        how = words_step(f, wrong_first=True)
        wait_js(f.p, "!document.getElementById('s-measure').hidden", 5000)
        c = f.e.chan()
        idn = c.call("id.get")["r"]["owner"]
        c.close()
        left = f.p.evaluate("document.querySelectorAll('#words li').length")
        ok = no_disabled and yes_kept and idn["state"] == "home" and idn["recovery"] == "confirmed" and left == 0
        report("FR14", ok, f"'No, add it to my others' not usable in this version: {no_disabled}; a wrong pair, the words again, then {how}; the engine: owner {idn['state']}, words {idn['recovery']}; the words gone from the page: {left == 0}")
    finally:
        f.close()


# ---- the clipboard (section 31), through Windows' own calls
k32 = ctypes.WinDLL("kernel32")
u32.OpenClipboard.argtypes = [wt.HWND]
u32.GetClipboardData.restype = ctypes.c_void_p
u32.GetClipboardData.argtypes = [wt.UINT]
u32.SetClipboardData.restype = ctypes.c_void_p
u32.SetClipboardData.argtypes = [wt.UINT, ctypes.c_void_p]
u32.EnumClipboardFormats.argtypes = [wt.UINT]
u32.EnumClipboardFormats.restype = wt.UINT
u32.GetClipboardFormatNameW.argtypes = [wt.UINT, wt.LPWSTR, ctypes.c_int]
u32.RegisterClipboardFormatW.argtypes = [wt.LPCWSTR]
u32.RegisterClipboardFormatW.restype = wt.UINT
u32.GetClipboardSequenceNumber.restype = wt.DWORD
u32.CreateWindowExW.restype = wt.HWND
u32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
k32.GlobalLock.restype = ctypes.c_void_p
k32.GlobalLock.argtypes = [ctypes.c_void_p]
k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
k32.GlobalAlloc.restype = ctypes.c_void_p
k32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
CF_UNICODETEXT = 13
MARKS = ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard")
_owner = []


def _pump():
    """the test's own hidden window, on a thread that answers its messages: whoever empties the clipboard next sends
    the old owner WM_DESTROYCLIPBOARD and waits for it, so an owner that never answers would hold up the frame"""
    h = u32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
    _owner.append(h)
    msg = wt.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u32.TranslateMessage(ctypes.byref(msg))
        u32.DispatchMessageW(ctypes.byref(msg))


def _open():
    if not _owner:
        threading.Thread(target=_pump, daemon=True).start()
        while not _owner:
            time.sleep(0.01)
    for _ in range(50):
        if u32.OpenClipboard(_owner[0]):
            return
        time.sleep(0.02)
    raise RuntimeError("the clipboard stayed held by another program")


def clip_read():
    """the text on the clipboard (or None), and its formats' names with a DWORD mark's value"""
    _open()
    try:
        text = None
        h = u32.GetClipboardData(CF_UNICODETEXT)
        if h:
            p = k32.GlobalLock(h)
            text = ctypes.wstring_at(p)
            k32.GlobalUnlock(h)
        marks, f = {}, 0
        while True:
            f = u32.EnumClipboardFormats(f)
            if not f:
                break
            b = ctypes.create_unicode_buffer(128)
            if u32.GetClipboardFormatNameW(f, b, 128) and b.value in MARKS:
                h = u32.GetClipboardData(f)
                p = k32.GlobalLock(h) if h else None
                marks[b.value] = ctypes.c_uint32.from_address(p).value if p else None
                if p:
                    k32.GlobalUnlock(h)
        return text, marks
    finally:
        u32.CloseClipboard()


def clip_put(text):
    """the test's own text (or nothing), marked out of the history and the cloud like the frame's"""
    _open()
    try:
        u32.EmptyClipboard()
        if text is None:
            return
        n = (len(text) + 1) * 2
        h = k32.GlobalAlloc(0x0002, n)
        ctypes.memmove(k32.GlobalLock(h), ctypes.create_unicode_buffer(text), n)
        k32.GlobalUnlock(h)
        u32.SetClipboardData(CF_UNICODETEXT, h)
        for m in MARKS:
            h = k32.GlobalAlloc(0x0002, 4)
            ctypes.c_uint32.from_address(k32.GlobalLock(h)).value = 0
            k32.GlobalUnlock(h)
            u32.SetClipboardData(u32.RegisterClipboardFormatW(m), h)
    finally:
        u32.CloseClipboard()


u32.GetClipboardOwner.restype = wt.HWND
u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]


class Others:
    """the clipboard's changes while a case runs (the night run of 26 Nov: FR15 and FR16 failed once each when the
    founder copied on his own computer in the middle of them): a change whose owner is neither the frame nor this test is
    someone else's. Such a try is run again, never counted as the program's fault, and his text is never put back over."""

    def __init__(self, f):
        self.mine = {os.getpid(), f.s.p.pid}
        self.seen, self.go = set(), True
        self.seq = u32.GetClipboardSequenceNumber()
        threading.Thread(target=self._watch, daemon=True).start()

    def owner(self):
        h = u32.GetClipboardOwner()
        if not h:
            return 0
        pid = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        return pid.value

    def _watch(self):
        while self.go:
            s = u32.GetClipboardSequenceNumber()
            if s != self.seq:
                self.seq = s
                o = self.owner()
                if o and o not in self.mine:
                    self.seen.add(o)
            time.sleep(0.005)

    def stop(self):
        self.go = False
        time.sleep(0.02)
        return bool(self.seen)

    def theirs_now(self):
        o = self.owner()
        return bool(o and o not in self.mine)


def undisturbed(name, case, tries=3):
    """a clipboard case, run again when someone else changed the clipboard during it (Others)"""
    kept = clip_read()[0]
    for k in range(tries):
        f = First(extra=["--test-clip-ms", "1500"])
        w = Others(f)
        try:
            ok, detail = case(f)
        finally:
            f.close()
            other = w.stop()
            if not w.theirs_now():
                clip_put(kept)   # only the test's own text is replaced; a text someone copied meanwhile stays
        if not other:
            report(name, ok, detail + (f" (try {k + 1}: the tries before were disturbed by another program's copy)" if k else ""))
            return
    report(name, False, f"not judged: another program changed the clipboard during each of {tries} tries")


def to_words(f):
    f.p.evaluate("document.getElementById('agree').click()")
    wait_js(f.p, "!document.getElementById('s-identity').hidden", 5000)
    f.p.evaluate("document.getElementById('identity-go').click()")
    wait_js(f.p, "!document.getElementById('s-words').hidden && document.querySelectorAll('#words li').length === 24", 5000)
    return f.p.evaluate("[...document.querySelectorAll('#words li')].map(li => li.textContent)")


def press_copy(f):
    f.p.evaluate("document.getElementById('copied').hidden = true; document.getElementById('copy').click()")
    wait_js(f.p, "!document.getElementById('copied').hidden", 3000)
    return f.p.evaluate("document.getElementById('copied').textContent")


def any_pair(words, text):
    """any two words next to each other, as shown, in a text"""
    return [" ".join(words[i:i + 2]) for i in range(23) if " ".join(words[i:i + 2]) in text]


def fr15():
    """Copy: the 24 words on the clipboard with the three marks; none in the frame's log; the timed wipe"""
    undisturbed("FR15", _fr15)


def _fr15(f):
    if True:
        words = to_words(f)
        said = press_copy(f)
        text, marks = clip_read()
        same = text == " ".join(words)
        marked = marks == {MARKS[0]: marks.get(MARKS[0]), MARKS[1]: 0, MARKS[2]: 0} and MARKS[0] in marks
        wait_js(f.p, "document.getElementById('copied').textContent.indexOf('wiped') >= 0", 5000)
        after, _ = clip_read()
        log = f.s.log()
        in_log = any_pair(words, log)
        ok = same and marked and after is None and not in_log and "CLIP copied" in log and "CLIP wiped (a minute passed)" in log
        return ok, f"the page said '{said[:40]}...'; the clipboard held the 24 words as shown {same}; the marks {sorted(marks.items())}; after the wipe the clipboard's text {after!r}; any two words in the frame's log: {in_log or 'none'}"


def fr16():
    """the wipe leaves what was copied after; closing the window wipes the copy"""
    undisturbed("FR16", _fr16)


def _fr16(f):
    if True:
        to_words(f)
        press_copy(f)
        clip_put("the owner copied this after")
        time.sleep(2.5)
        left, _ = clip_read()
        said = f.p.evaluate("document.getElementById('copied').textContent")
        press_copy(f)
        before_close, _ = clip_read()
        f.s.close()
        after_close, _ = clip_read()
        log = f.s.log()
        ok = left == "the owner copied this after" and "wiped" not in said and before_close and after_close is None and "CLIP left (replaced)" in log and "CLIP wiped (the window closed)" in log
        return ok, f"after a text copied over it, the wipe left it: {left == 'the owner copied this after'} (the page still says copied: {'wiped' not in said}); a copy then the window closed: the clipboard's text {after_close!r}"


# ---- the recovery sheet (section 32)
SHEET_LINES = ("Keep this sheet somewhere safe and offline", "move it to a USB drive you keep unplugged",
               "DeepNile will never ask for these words", "Whoever has these words can take your identity")


def sheet_pdf(f, anyway=False):
    """the panel, Save as PDF (the suite's folder stands in for the save window), the page's answer"""
    f.p.evaluate("document.getElementById('sheet').click()")
    wait_js(f.p, "!document.getElementById('sheet-panel').hidden && document.querySelectorAll('#sheet-thumb .s-words li').length === 24", 3000)
    f.p.evaluate("document.getElementById('sheet-pdf').click()")
    wait_js(f.p, "!document.getElementById('sheet-note').hidden", 10000)
    first = f.p.evaluate("document.getElementById('sheet-note').textContent")
    if not anyway:
        return first, None
    f.p.evaluate("document.getElementById('sheet-anyway').click()")
    wait_js(f.p, "!document.getElementById('sheet-saved').hidden", 10000)
    return first, f.p.evaluate("document.getElementById('sheet-note').textContent")


def read_pdf(path):
    import fitz                                     # PyMuPDF, already on this computer
    d = fitz.open(path)
    try:
        page = d[0]
        return d.page_count, (round(page.rect.width), round(page.rect.height)), re.sub(r"\s+", " ", page.get_text())
    finally:
        d.close()


def in_order(words, text):
    """each word after its number, the 24 in the screen's order"""
    at, ok = 0, True
    for i, w in enumerate(words):
        m = re.compile(r"(?<!\d)%d\s*%s\b" % (i + 1, re.escape(w))).search(text, at)
        if not m:
            ok = False
            break
        at = m.end()
    return ok


def fr17():
    """Save as PDF: one A4 page with the 24 words in order and the four lines, nothing else of the page; no word logged"""
    d = tempdir("dn-sheet-")
    f = First(extra=["--test-pdf-dir", d])
    try:
        words = to_words(f)
        note, _ = sheet_pdf(f)
        pdf = os.path.join(d, "DeepNile recovery sheet.pdf")
        pages, size, text = read_pdf(pdf) if os.path.exists(pdf) else (0, (0, 0), "")
        lines = [s for s in SHEET_LINES if s in text]
        stray = [s for s in ("I wrote them down", "Copy the words", "Save as PDF") if s in text]
        log = f.s.log()
        ok = pages == 1 and size == (595, 842) and in_order(words, text) and len(lines) == 4 and not stray \
            and "DeepNile recovery sheet.pdf" in note and not any_pair(words, log) and "SHEET saved as PDF" in log
        report("FR17", ok, f"the PDF: {pages} page(s), {size[0]} by {size[1]} points (A4: 595 by 842); the 24 words in order {in_order(words, text)}; the four lines {len(lines)} of 4; the page's own buttons in it: {stray or 'none'}; the panel said '{note[:60]}'; any two words in the frame's log: {any_pair(words, log) or 'none'}")
    finally:
        f.close()
        shutil.rmtree(d, ignore_errors=True)


def fr18():
    """a place inside OneDrive: named first, nothing written; Save here anyway writes it"""
    d = tempdir("dn-sheet-")
    kept = os.environ.get("OneDrive")
    os.environ["OneDrive"] = d                      # the frame reads it from the environment it starts with
    try:
        f = First(extra=["--test-pdf-dir", d])
    finally:
        if kept is None:
            os.environ.pop("OneDrive", None)
        else:
            os.environ["OneDrive"] = kept
    try:
        to_words(f)
        pdf = os.path.join(d, "DeepNile recovery sheet.pdf")
        f.p.evaluate("document.getElementById('sheet').click()")
        wait_js(f.p, "!document.getElementById('sheet-panel').hidden", 3000)
        f.p.evaluate("document.getElementById('sheet-pdf').click()")
        wait_js(f.p, "!document.getElementById('sheet-cloud').hidden", 10000)
        warned = f.p.evaluate("document.getElementById('sheet-note').textContent")
        before = os.path.exists(pdf)
        f.p.evaluate("document.getElementById('sheet-anyway').click()")
        wait_js(f.p, "!document.getElementById('sheet-saved').hidden", 10000)
        after = os.path.exists(pdf)
        log = f.s.log()
        ok = "OneDrive" in warned and not before and after and "SHEET inside OneDrive, the owner's choice" in log
        report("FR18", ok, f"the panel said '{warned}'; a file before the owner chose: {before}; after Save here anyway: {after}")
    finally:
        f.close()
        shutil.rmtree(d, ignore_errors=True)


def fr19():
    """in print media only the sheet shows, in the day colours at night too; the sheet is emptied when the step ends"""
    f = First()
    try:
        to_words(f)
        # one id, one element: the sheet's list once took the words step's own id and emptied the step
        dups = f.p.evaluate("(() => { const c = {}; document.querySelectorAll('[id]').forEach(e => { c[e.id] = (c[e.id] || 0) + 1; }); return Object.keys(c).filter(k => c[k] > 1); })()")
        f.p.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
        f.p.emulate_media(media="print")
        seen = f.p.evaluate("""[...document.body.children].filter(e => getComputedStyle(e).display !== 'none' && e.tagName !== 'SCRIPT').map(e => e.id || e.tagName)""")
        look = f.p.evaluate("""(() => { const s = getComputedStyle(document.getElementById('sheet-page'));
            const w = getComputedStyle(document.querySelector('#sh-words li'));
            return [s.backgroundColor, s.color, w.backgroundColor, document.querySelectorAll('#sh-words li').length]; })()""")
        f.p.emulate_media(media="screen")
        f.p.evaluate("document.documentElement.removeAttribute('data-theme')")
        for b in ("skip", "skip-yes", "skip-yes"):
            f.p.evaluate(f"document.getElementById('{b}').click()")
            time.sleep(0.15)
        wait_js(f.p, "!document.getElementById('s-measure').hidden", 5000)
        left = f.p.evaluate("document.querySelectorAll('#sh-words li, #sheet-thumb li').length")
        ok = not dups and seen == ["sheet-page"] and look[:3] == ["rgb(255, 255, 255)", "rgb(21, 24, 29)", "rgb(244, 246, 251)"] and look[3] == 24 and left == 0
        report("FR19", ok, f"ids used twice in the page: {dups or 'none'}; in print media at night, shown: {seen}; the sheet's colours {look[:3]} with {look[3]} words; after the step ended, words left in the sheet: {left}")
    finally:
        f.close()


def fr20():
    """problems-spec 4: the last step ("ready") shows the problem reports' switch, on, with an example exactly as one is
    sent; nothing is on before Open DeepNile finishes the first run; left on it is on after, turned off it stays off; the
    Open button in view in the small window in both languages"""
    out = []
    for turn_off in (False, True):
        f = First()
        try:
            c = f.e.chan()
            docs = c.call("legal.get")["r"]["docs"]
            c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
            c.call("id.owner.new"); c.call("id.recovery.skip", {"warned": 2})
            c.call("first.measure")
            c.close()
            f.p.reload()
            wait_js(f.p, "window.DNE && DNE.state === 'up' && !document.getElementById('s-ready').hidden", 15000)
            f.p.wait_for_timeout(400)
            shown = f.p.evaluate("document.getElementById('rep-on').checked && !!document.querySelector('#s-ready .r-report b').textContent")
            fits = []
            for lang in ("en", "ar"):
                if lang == "ar":
                    f.p.evaluate("document.querySelector('#lang [data-v=ar]').click()"); f.p.wait_for_timeout(600)
                fits.append(f.p.evaluate("document.getElementById('open').getBoundingClientRect().bottom <= innerHeight"))
            f.p.evaluate("document.getElementById('rep-ex').click()")
            ex = json.loads(f.p.evaluate("document.getElementById('rep-example').textContent"))
            c = f.e.chan()
            before = c.call("reports.get")["r"]["on"]
            c.close()
            if turn_off:
                f.p.evaluate("document.getElementById('rep-on').click()"); f.p.wait_for_timeout(400)
            f.p.evaluate("document.getElementById('open').click()")
            wait_for(lambda: f.state()["first_run"]["step"] == "done", 5)
            c = f.e.chan()
            on = c.call("prefs.get")["r"]["reports"]
            got = c.call("reports.get")["r"]["on"]
            c.close()
            out.append((shown, all(fits), sorted(ex) == sorted(["sig", "kind", "part", "code", "n", "day", "program", "engine", "os", "arch", "lang"]), before, on, got))
        finally:
            f.close()
    ok = out == [(True, True, True, False, True, True), (True, True, True, False, False, False)]
    report("FR20", ok, f"(shown on, Open in view EN and AR, the example's fields, on before Open, prefs.reports, on after): left on {out[0]}; turned off {out[1]}")


TESTS = {"FR11": fr11, "FR12": fr12, "FR13": fr13, "FR14": fr14, "FR15": fr15, "FR16": fr16, "FR17": fr17, "FR18": fr18, "FR19": fr19, "FR20": fr20}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
