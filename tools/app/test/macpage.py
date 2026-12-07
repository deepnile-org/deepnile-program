"""The Mac frame's test adapter (docs/program-spec.md 77; tools/app/test/mac_notes.md): the frame's test hook (--test
only) and a page object with the calls the Windows suite makes of Playwright's page (evaluate, click, the keyboard, the
console, the address), as linuxpage.py's over its hook. There is no X server here: the Mac's hook makes its own presses,
keys and snapshots, posted as NSEvents through the frame's own queue and marked (hook.inc), so the suite needs no
Accessibility permission and never moves the real mouse.

Written on the PC from hook.inc and the notes, before its first run on the Mac (round P104)."""
import json
import os
import socket
import subprocess
import sys
import threading
import time

# ---------------------------------------------------------------- the frame's hook

_cwd = threading.Lock()   # the working folder is the process's: one relative connect at a time


def _connect(s, path):
    """sun_path holds 104 bytes on macOS. A data folder under $TMPDIR with a space and Arabic letters makes a longer path,
    which the frame binds by its name from inside the run folder (single.inc's sock_addr); the suite reaches it the
    same way."""
    if len(os.fsencode(path)) < 104:
        s.connect(path)
        return
    folder, name = os.path.split(path)
    with _cwd:
        here = os.open(".", os.O_RDONLY)
        try:
            os.chdir(folder)
            s.connect(name)
        finally:
            os.fchdir(here)
            os.close(here)


class Hook:
    """<data>/run/shell-test.sock: one JSON line a request, one a reply (hook.inc)"""
    def __init__(self, data, timeout=20, step=0.1, alive=None):
        path = os.path.join(data, "run", "shell-test.sock")
        t0 = time.time()
        while True:
            self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                _connect(self.s, path)
                break
            except OSError:
                self.s.close()
                if alive is not None and not alive():
                    raise RuntimeError("the frame ended before its test hook listened")
                if time.time() - t0 > timeout:
                    raise TimeoutError("no test hook at " + path)
                time.sleep(step)
        self.buf = b""
        self.n = 0

    def ask(self, req, timeout=20):
        self.n += 1
        req = dict(req, id=self.n)
        self.s.sendall((json.dumps(req) + "\n").encode())
        t0 = time.time()
        while True:
            k = self.buf.find(b"\n")
            if k >= 0:
                line, self.buf = self.buf[:k], self.buf[k + 1:]
                m = json.loads(line)
                if m.get("id") == self.n:
                    if not m.get("ok"):
                        raise RuntimeError(m.get("err"))
                    return m.get("r")
                continue
            self.s.settimeout(max(0.05, timeout - (time.time() - t0)))
            try:
                got = self.s.recv(1 << 20)
            except socket.timeout:
                raise TimeoutError(json.dumps(req)[:200])
            if not got:
                raise ConnectionError("the hook closed")
            self.buf += got

    def js(self, body, timeout=20):
        return self.ask({"js": body}, timeout)

    def window(self):
        """the window's state and the frame's counts (hook.inc's window_state)"""
        return self.ask({"do": "window"})

    def ground(self):
        """the window's ground and the view's, the system's look, and whether the view is shown yet"""
        return self.ask({"do": "ground"})

    def snapshot(self, path):
        """the web view's own picture as a PNG at an absolute path: {"w", "h", "saved"}"""
        return self.ask({"do": "snapshot", "path": os.path.abspath(path)}, 30)

    # The posted events are queued before the reply, but WebKit takes them on later turns of the run loop and passes
    # them to the page's process: a short wait after each, so a reading that follows sees what they did.
    def press(self, x, y, clicks=1, button="left", settle=0.15):
        """a press (or a double one) at a point of the page, in CSS pixels from the view's top-left corner"""
        r = self.ask({"do": "press", "x": float(x), "y": float(y), "clicks": int(clicks), "button": button})
        time.sleep(settle)
        return r

    def key(self, code, chars="", mods=(), settle=0.06):
        """a key by its macOS key code, with its characters and modifiers ("shift", "cmd", "alt", "ctrl")"""
        r = self.ask({"do": "key", "code": int(code), "chars": chars, "mods": list(mods)})
        time.sleep(settle)
        return r

    def focus(self):
        """the window forward and given the keys; the system may refuse the activation: {"key", "app_active"}"""
        return self.ask({"do": "focus"})

    def fullscreen(self):
        """into or out of full screen, as the green light does (the system animates it: wait for the window's state)"""
        return self.ask({"do": "fullscreen"})

    def menus(self):
        """the menu bar: [{"title", "items": [{"title", "key", "mods", "action"}]}]"""
        return self.ask({"do": "menus"})

    def menu(self, item):
        """one menu item's action sent, as its click would: {"found", "sent"}"""
        return self.ask({"do": "menu", "item": item})

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


# ---------------------------------------------------------------- keys

# macOS's virtual key codes (ANSI layout, Events.h) and what each key's NSEvent carries as characters: AppKit's own
# function-key characters (NSEvent.h, U+F700 on) for the keys that type nothing, which WebKit reads to name the key
NAMED = {"Tab": (48, "\t"), "Enter": (36, "\r"), "Return": (36, "\r"), "Escape": (53, "\x1b"), "Backspace": (51, "\x7f"),
         "Delete": (117, "\uf728"), "Space": (49, " "), "ArrowLeft": (123, "\uf702"), "ArrowRight": (124, "\uf703"),
         "ArrowDown": (125, "\uf701"), "ArrowUp": (126, "\uf700"), "Home": (115, "\uf729"), "End": (119, "\uf72b"),
         "PageUp": (116, "\uf72c"), "PageDown": (121, "\uf72d"), "F1": (122, "\uf704"), "F5": (96, "\uf708")}
CODES = {"a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14,
         "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27,
         "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41,
         "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50, " ": 49}
SHIFTED = {"!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0", "_": "-",
           "+": "=", "{": "[", "}": "]", "|": "\\", ":": ";", '"': "'", "<": ",", ">": ".", "?": "/", "~": "`"}
MODS = {"shift": "shift", "meta": "cmd", "command": "cmd", "cmd": "cmd", "control": "ctrl", "ctrl": "ctrl", "alt": "alt", "option": "alt"}


def char_key(ch):
    """(code, chars, mods) for one typed character. A character no key of the ANSI layout gives (Arabic-Indic digits,
    Arabic letters) is posted with key code 0 and its own characters, which is what the text system inserts."""
    if ch in CODES:
        return CODES[ch], ch, []
    if ch.lower() in CODES and ch != ch.lower():
        return CODES[ch.lower()], ch, ["shift"]
    if ch in SHIFTED:
        return CODES[SHIFTED[ch]], ch, ["shift"]
    if ch == "\n":
        return 36, "\r", []
    return 0, ch, []


def combo_key(combo):
    """'Tab', 'Shift+Tab', 'Meta+r', 'F5', 'Control+a' (Playwright's names): (code, chars, mods)"""
    parts = combo.split("+") if combo != "+" else ["+"]
    if len(parts) > 1 and parts[-1] == "":            # 'Meta++'
        parts = parts[:-2] + ["+"]
    mods = []
    for p in parts[:-1]:
        m = MODS.get(p.lower())
        if not m:
            raise ValueError("not a modifier: " + p)
        mods.append(m)
    k = parts[-1]
    if k in NAMED:
        code, chars = NAMED[k]
    else:
        code, chars, more = char_key(k)
        mods += [m for m in more if m not in mods]
    return code, chars, mods


_DING = {"next": 0.0}


def ding(waited):
    """P104: the Mac's own sound at a wait for a click by hand, and every 15 s of it, so the person at the Mac knows
    when (the log reaches the PC late); DN_CLICK_SOUND=0 keeps it quiet"""
    if os.environ.get("DN_CLICK_SOUND", "1") == "0":
        return
    if waited == 0:
        _DING["next"] = 0.0
    if waited < _DING["next"]:
        return
    _DING["next"] = waited + 15
    try:
        subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def split_last(expr):
    """(the statements before the last, ending ';\\n' or empty; the last statement) of a script at its top level: a ';'
    inside a string, a template, a comment or any bracket is not a split; a trailing ';' gives the last as undefined"""
    cuts, depth, i, n, q = [], 0, 0, len(expr), None
    while i < n:
        ch = expr[i]
        if q:
            if ch == "\\":
                i += 1
            elif ch == q:
                q = None
        elif ch in "'\"`":
            q = ch
        elif expr.startswith("//", i):
            j = expr.find("\n", i)
            i = n if j < 0 else j
            continue
        elif expr.startswith("/*", i):
            j = expr.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == ";" and depth == 0:
            cuts.append(i)
        i += 1
    if not cuts:
        return "", expr
    k = cuts[-1]
    last = expr[k + 1:].strip()
    return expr[:k] + ";\n", last or "undefined"


class Keyboard:
    """Playwright's page.keyboard over the hook's key. Keys reach only a key window: the first key of a page asks for it
    (Page.ensure_key)."""
    def __init__(self, page):
        self.page = page

    def press(self, combo):
        code, chars, mods = combo_key(combo)
        self.page.ensure_key()
        self.page.h.key(code, chars, mods)

    def type(self, text):
        self.page.ensure_key()
        for ch in text:
            code, chars, mods = char_key(ch)
            self.page.h.key(code, chars, mods, settle=0.02)
        time.sleep(0.06)

    def insert_text(self, text):
        """as Playwright's insertText (an input method's commit or a paste): the text inserted where the focus is, with
        the page's own beforeinput and input events, no key"""
        t = json.dumps(text)
        return self.page.h.js(f"document.execCommand('insertText', false, {t}); return true;")


class ConsoleMessage:
    def __init__(self, kind, text):
        self.type, self.text = kind, text


# the page's console, kept in the page by a wrapper of its own (WKWebView gives an embedder no console events): each
# evaluate collects what was said since. What was said before the wrapper, or in a page left before it was collected,
# is not seen: a limit of the Mac adapter, named
CONSOLE_JS = """if (!window.__dnCon) { window.__dnCon = [];
  for (const [k, t] of [['log', 'log'], ['info', 'info'], ['warn', 'warning'], ['error', 'error'], ['debug', 'debug']]) {
    const f = console[k];
    console[k] = function (...a) {
      try {
        window.__dnCon.push([t, a.map(x => { if (typeof x === 'string') return x;
                                             try { return JSON.stringify(x); } catch (e) { return String(x); } }).join(' ')]);
      } catch (e) {}
      return f.apply(console, a); }; } }
return window.__dnCon.splice(0);"""


class Page:
    """what the Windows suite asks of Playwright's page, over the hook"""
    def __init__(self, hook, click_s=None, say=None):
        self.h = hook
        self.keyboard = Keyboard(self)
        self._con = []
        self.click_s = float(os.environ.get("DN_CLICK_S", "45")) if click_s is None else click_s
        self.say = say or (lambda text: (print(text), sys.stdout.flush()))
        self.keyed = None                 # how the window got the keys: "focus", "a click by hand", or None

    def evaluate(self, expr, arg=None, timeout=20):
        """an expression, or a function (called, its promise awaited), as Playwright's evaluate; a few statements
        ("a(); b()") as Playwright runs them too, the last one's value returned (P104: no eval, the page's CSP); with ARG
        the function is called with it, given as JSON, never as code (program-spec 123: MD18's dial)"""
        head, last = split_last(expr)
        call = "__f()" if arg is None else "__f(" + json.dumps(arg) + ")"
        body = head + "const __f = (" + last + ");\nreturn (typeof __f === 'function') ? await " + call + " : await __f;"
        r = self.h.js(body, timeout)
        if self._con:
            self._drain()
        return r

    def on(self, event, fn):
        if event != "console":
            raise ValueError("the Mac adapter gives the console's messages only")
        self._con.append(fn)
        self._drain()

    def _drain(self):
        try:
            got = self.h.js(CONSOLE_JS, 5) or []
        except Exception:
            return
        for kind, text in got:
            for fn in self._con:
                fn(ConsoleMessage(kind, text))

    def click(self, sel):
        s = json.dumps(sel)
        return self.h.js(f"const e = document.querySelector({s}); if (!e) throw new Error('no element ' + {s}); e.click(); return true;")

    def rect(self, sel):
        s = json.dumps(sel)
        return self.h.js(f"const e = document.querySelector({s}); if (!e) return null; "
                         f"const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height];")

    def press_on(self, sel, clicks=1, button="left"):
        """the hook's press at the middle of an element (a real NSEvent press, not the page's own click)"""
        r = self.rect(sel)
        if not r:
            raise RuntimeError("no element " + sel)
        return self.h.press(r[0] + r[2] / 2, r[1] + r[3] / 2, clicks, button)

    def wait_for_timeout(self, ms):
        time.sleep(ms / 1000)

    def ensure_key(self, who="the keyboard"):
        """the window key (keys and the Edit menu's actions need it). The hook's focus first; macOS 14's cooperative
        activation may refuse it (program-spec 77), and then one click by hand inside the window gives the keys: the
        suite says so and waits DN_CLICK_S seconds (45 by default). True when the window is key."""
        def key():
            try:
                return bool(self.h.window()["active"])
            except Exception:
                return False
        if key():
            self.keyed = self.keyed or "already"
            return True
        try:
            self.h.focus()
        except Exception:
            pass
        t0 = time.time()
        while time.time() - t0 < 3:
            if key():
                self.keyed = "focus"
                return True
            time.sleep(0.1)
        self.say(f"BY HAND ({who}): macOS refused to give the DeepNile window the keys; click once inside it, below its bar "
                 f"and away from any button (waiting {self.click_s:.0f} s)")
        t0 = time.time()
        ding(0)
        while time.time() - t0 < self.click_s:
            ding(time.time() - t0)
            if key():
                self.keyed = "a click by hand"
                return True
            time.sleep(0.2)
        self.keyed = None
        return False

    # the hook's own verbs, for a case that holds only the page
    def window(self):
        return self.h.window()

    def ground(self):
        return self.h.ground()

    def press(self, x, y, clicks=1, button="left"):
        return self.h.press(x, y, clicks, button)

    def key(self, code, chars="", mods=()):
        return self.h.key(code, chars, mods)

    def focus(self):
        return self.h.focus()

    def fullscreen(self):
        return self.h.fullscreen()

    def menus(self):
        return self.h.menus()

    def menu(self, item):
        return self.h.menu(item)

    def snapshot(self, path):
        return self.h.snapshot(path)

    @property
    def url(self):
        return self.h.window()["uri"]
