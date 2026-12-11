#!/usr/bin/env python3
"""DeepNile's MSI (docs/program-spec.md 36): IN9 the package's own checks; IN1 the install; IN6 a clean removal; IN8 an
upgrade, and a newer one never replaced by an older; IN16-IN18 the network's programs carried after the set's check
(program-spec 89); IN19-IN24 the release's signed metadata and its root chain carried beside the engine, read only
(program-spec 97.2, -Metadata); IN25 the card's set's names removed with the program, kept by an upgrade (program-spec
97.5); IN26 the invite link's scheme written and removed (program-spec 137.4). Every install here is "DeepNile Test" (its own upgrade code,
folder, sign-in entry, list entry, shortcut folders and address scheme), made by the test and removed by it, never left behind.

    python tools/installer/test/test_install.py [IN9 ...]
"""
import ctypes
import glob
import hashlib
import os
import shutil
import re
import subprocess
import sys
import tempfile
import winreg

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
from engtest import report, run  # noqa: E402

WIN = os.path.join(ROOT, "tools", "installer", "windows")
OUT = os.path.join(WIN, "out")
UPGRADE = "{EF9A649F-BC33-4A17-9E37-2879E5678F88}"
NAME, KEY = "DeepNile Test", "DeepNileTest"
DIR = os.path.join(os.environ["LOCALAPPDATA"], "Programs", NAME)
STAGE = os.path.join(OUT, "stage-" + KEY)
REPO_UI = os.path.join(ROOT, "tools", "app", "ui")   # the pages' own folder, which the MSI carries (E.16 (h))
SDK = sorted(glob.glob(r"C:\Program Files (x86)\Windows Kits\10\bin\10.*\x86\MsiDb.exe"))[-1]
msi = ctypes.WinDLL("msi")


def build(version, extra=()):
    """the test product's MSI of this version, carrying the engine under test (DN_ENGINE's dn-engine-<name>.exe), not
    build.ps1's default: an older engine there made UP15 test an engine before P33's fix (27 Nov, the E.13 helper's run);
    extra: more of build.ps1's arguments (P89: -Metadata DIR)"""
    args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(WIN, "build.ps1"), "-Test", "-Version", version] + list(extra)
    m = re.match(r"dn-engine-(.+)\.exe$", os.path.basename(os.environ.get("DN_ENGINE", "")))
    if m:
        args += ["-Engine", m.group(1)]
    s = re.match(r"dn-shell-(.+)\.exe$", os.path.basename(os.environ.get("DN_SHELL", "")))   # P81: the frame under test too
    if s:
        args += ["-Shell", s.group(1)]
    r = subprocess.run(args, capture_output=True, text=True)
    path = os.path.join(OUT, f"DeepNile-Test-{version}.msi")
    assert r.returncode == 0 and os.path.exists(path), r.stdout[-600:] + r.stderr[-600:]
    return path


def products():
    """the product codes Windows Installer holds for the test's upgrade code"""
    out, i = [], 0
    while True:
        b = ctypes.create_unicode_buffer(39)
        if msi.MsiEnumRelatedProductsW(UPGRADE, 0, i, b) != 0:
            return out
        out.append(b.value)
        i += 1


def version_of(code):
    b = ctypes.create_unicode_buffer(64)
    n = ctypes.c_uint(64)
    msi.MsiGetProductInfoW(code, "VersionString", b, ctypes.byref(n))
    return b.value


def msiexec(*args):
    log = tempfile.mktemp(prefix="dn-msi-", suffix=".log")
    r = subprocess.run(["msiexec"] + list(args) + ["/qn", "/l*v", log], capture_output=True, timeout=240)
    text = open(log, encoding="utf-16", errors="replace").read() if os.path.exists(log) else ""
    if os.path.exists(log):
        os.remove(log)
    return r.returncode, text


def remove_all():
    """every DeepNile Test the suite made goes, whatever happened"""
    for code in products():
        msiexec("/x", code)


def reg(path, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def staged():
    out = {}
    for d, _, fs in os.walk(STAGE):
        for f in fs:
            out[os.path.relpath(os.path.join(d, f), STAGE)] = sha(os.path.join(d, f))
    return out


def installed():
    out = {}
    for d, _, fs in os.walk(DIR):
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), DIR)
            if not rel.startswith("_"):
                out[rel] = sha(os.path.join(d, f))
    return out


# round P145 (E.14 (m)): the licence texts a Windows package carries, from tools\installer\licenses through
# stage_licenses.py: these always, and the second list only with the network's set (-Set). P157c: bip39.txt (the recovery
# words' list, "all | always" in LICENSES.txt since 10 Dec, plan 12 step 4, decision 301) was never added here (P156: IN1, IN17)
LIC_SRC = os.path.join(ROOT, "tools", "installer", "licenses")
LIC_WINDOWS = ["DeepNile.txt", "OFL-Cairo.txt", "OFL-JetBrainsMono.txt", "OFL-OpenSans.txt", "bip39.txt", "katex.txt", "monocypher.md", "webview2-notice.txt", "webview2.txt"]
LIC_SET = ["blst.txt", "llama.cpp.txt", "llamafile-sgemm.txt", "lz4.txt", "zstd.txt"]


def licences_bad(folder, with_set):
    """'' when folder is a Windows package's licenses folder: exactly its texts and their list, each text the source
    folder's bytes, the list naming each once; else what is wrong"""
    want = sorted(LIC_WINDOWS + (LIC_SET if with_set else []))
    if not os.path.isdir(folder):
        return "no licenses folder"
    have = sorted(os.listdir(folder))
    if have != sorted(want + ["LICENSES.txt"]):
        return f"it holds {have}"
    diff = [n for n in want if sha(os.path.join(folder, n)) != sha(os.path.join(LIC_SRC, n))]
    if diff:
        return f"not the source's bytes: {diff}"
    listed = sorted(ln.split(" | ")[0] for ln in open(os.path.join(folder, "LICENSES.txt"), encoding="utf-8").read().splitlines() if ln.strip() and not ln.startswith("#"))
    return "" if listed == want else f"its list names {listed}"


RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
ARP = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\\" + KEY


def found():
    """what an install writes, as the system shows it"""
    return {
        "folder": os.path.isdir(DIR),
        "menu": os.path.exists(os.path.join(DIR, "_menu", NAME + ".lnk")),
        "desktop": os.path.exists(os.path.join(DIR, "_desktop", NAME + ".lnk")),
        "sign-in": reg(RUN, KEY),
        "list": reg(ARP, "DisplayName"),
        "registered": len(products()),
    }


def in9():
    """the package's own checks: the tables Windows Installer needs, and its cabinet holds exactly the stage"""
    import msilib
    p = build("0.1.0")
    db = msilib.OpenDatabase(p, msilib.MSIDBOPEN_READONLY)

    def q(sql):
        v = db.OpenView(sql)
        v.Execute(None)
        rows = []
        while True:
            try:
                r = v.Fetch()
            except Exception:
                break
            if r is None:
                break
            rows.append([r.GetString(i) if i != 0 else None for i in range(1, r.GetFieldCount() + 1)])
        v.Close()
        return rows
    props = dict((r[0], r[1]) for r in q("SELECT `Property`,`Value` FROM `Property`"))
    files = q("SELECT `File`,`Component_`,`FileName`,`Sequence` FROM `File`")
    comps = q("SELECT `Component`,`KeyPath`,`Directory_` FROM `Component`")
    regs = dict((r[0], r) for r in q("SELECT `Registry`,`Root`,`Key`,`Name`,`Value` FROM `Registry`"))
    rmf = q("SELECT `Component_`,`DirProperty` FROM `RemoveFile`")
    seqs = sorted(int(f[3]) for f in files)
    keypaths = all(c[1] in regs and regs[c[1]][2].startswith("Software\\" + NAME) for c in comps)
    removed = set(r[0] for r in rmf) >= set(c[0] for c in comps if c[0] != "C_Shortcuts")
    need = {"ProductCode", "ProductName", "ProductVersion", "Manufacturer", "UpgradeCode", "ProductLanguage", "ARPSYSTEMCOMPONENT"}
    del db
    # the cabinet, taken out with the SDK's own MsiDb and opened with Windows' own expand
    tmp = tempfile.mkdtemp(prefix="dn-cab-")
    try:
        shutil.copy(p, os.path.join(tmp, "p.msi"))
        subprocess.run([SDK, "-d", os.path.join(tmp, "p.msi"), "-f", tmp, "-x", "data.cab"], capture_output=True, cwd=tmp)   # MsiDb writes a stream where it runs
        os.makedirs(os.path.join(tmp, "x"))
        subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "expand.exe"), os.path.join(tmp, "data.cab"), "-F:*", os.path.join(tmp, "x")], capture_output=True)
        # a name may be in two folders (index.html): the cabinet's files are compared as a set of contents, each file
        # once under its own key
        keys = set(f[0] for f in files)
        got = sorted(sha(os.path.join(tmp, "x", k)) for k in os.listdir(os.path.join(tmp, "x")) if k in keys)
        extra = [k for k in os.listdir(os.path.join(tmp, "x")) if k not in keys]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    same = not extra and len(got) == len(files) == len(staged()) and got == sorted(staged().values())
    ok = need <= set(props) and "ALLUSERS" not in props \
        and seqs == list(range(1, len(files) + 1)) and keypaths and removed and same
    report("IN9", ok, f"properties present {need <= set(props)}, a per-user package (no ALLUSERS) {'ALLUSERS' not in props}; {len(files)} files, sequences 1..{len(files)} {seqs == list(range(1, len(files) + 1))}; every component's key path a value under HKCU\\Software\\{NAME} {keypaths}, its folder removed with it {removed}; the cabinet holds the stage byte for byte {same}")


def in1():
    """the install: no administrator; the files, the shortcuts, the start at sign-in, our list entry, registered"""
    remove_all()
    p = build("0.1.0")
    try:
        code, log = msiexec("/i", p)
        f = found()
        same = installed() == staged()
        # this process is no administrator's, the install ran with its window off (no prompt could have shown), and
        # Windows Installer holds the product in the user's own, unmanaged context (2; 1 is managed, 4 the machine)
        admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
        n = ctypes.c_uint(8)
        ctx = msi.MsiGetProductInfoExW(products()[0], None, 2, "VersionString", ctypes.create_unicode_buffer(8), ctypes.byref(n)) == 0 if products() else False
        elevated = not admin and ctx
        # E.16 (h), P62: the pages' third-party folder (KaTeX, its licence and source note) installed whole
        V = os.path.join(REPO_UI, "vendor")
        want = sorted(os.path.relpath(os.path.join(d, x), V) for d, _, fs in os.walk(V) for x in fs)
        IV = os.path.join(DIR, "ui", "vendor")
        have = sorted(os.path.relpath(os.path.join(d, x), IV) for d, _, fs in os.walk(IV) for x in fs) if os.path.isdir(IV) else []
        vendor = bool(want) and have == want and os.path.join("katex", "katex.min.js") in have and os.path.join("katex", "LICENSE") in have
        lic = licences_bad(os.path.join(DIR, "licenses"), False)   # P145: the licence texts installed, a package with no set
        ok = code == 0 and same and f["menu"] and f["desktop"] and f["sign-in"] and f["sign-in"].endswith('dn-shell.exe" --background') and f["list"] == NAME and f["registered"] == 1 and elevated and vendor and not lic
        report("IN1", ok, f"msiexec {code}; run by a user who is no administrator {not admin}, held in the user's own context {ctx}; the files as staged {same}; the shortcuts {f['menu']} {f['desktop']}; the start at sign-in {f['sign-in']!r}; our list entry {f['list']!r}; registered {f['registered']}; the pages' vendor folder {len(have)} of {len(want)} files; the licences folder: {lic or 'its nine texts and their list, byte for byte'}")
    finally:
        remove_all()


def in6():
    """a clean removal: everything the install wrote is gone; a data folder beside it is left as it was"""
    remove_all()
    p = build("0.1.0")
    data = os.path.join(os.environ["LOCALAPPDATA"], "DeepNile Test data (suite)")
    os.makedirs(data, exist_ok=True)
    open(os.path.join(data, "keep.txt"), "w").write("the owner's")
    try:
        msiexec("/i", p)
        before = found()
        code = msiexec("/x", products()[0])[0] if products() else -1
        after = found()
        gone = not any(after.values())
        kept = open(os.path.join(data, "keep.txt")).read() == "the owner's"
        ok = before["folder"] and before["registered"] == 1 and code == 0 and gone and kept
        report("IN6", ok, f"installed {before}; the removal {code}; after it {after}: nothing left {gone}; the data folder beside it kept {kept}")
    finally:
        remove_all()
        shutil.rmtree(data, ignore_errors=True)


def in8():
    """an upgrade replaces the older version in place; a newer one is never replaced by an older"""
    remove_all()
    old, new = build("0.1.0"), build("0.1.1")
    try:
        msiexec("/i", old)
        code, _ = msiexec("/i", new)
        codes = products()
        ver = [version_of(c) for c in codes]
        down, log = msiexec("/i", old)
        still = [version_of(c) for c in products()]
        said = "A newer DeepNile Test is already installed on this computer." in log
        ok = code == 0 and ver == ["0.1.1"] and down != 0 and still == ["0.1.1"] and said
        report("IN8", ok, f"0.1.0 then 0.1.1: {code}, installed {ver}; 0.1.0 over 0.1.1: refused ({down}) with its words {said}, installed {still}")
    finally:
        remove_all()


# ---- our own window: the setup, the hand-over, the removal (section 36; design spec 9d, 9f)
import json as _json  # noqa: E402
import socket  # noqa: E402
import time  # noqa: E402
import ctypes.wintypes as wt  # noqa: E402

u32 = ctypes.WinDLL("user32")
u32.RegisterWindowMessageW.restype = wt.UINT


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def setup_exe(version):
    build(version)
    return os.path.join(OUT, f"DeepNile-Test-Setup-{version}.exe")


class Page:
    """the frame's page through its test port (the setup's, or the removal's)"""
    def __init__(self, port, timeout=30):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        t0 = time.time()
        while True:
            try:
                self.b = self.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                break
            except Exception:
                if time.time() - t0 > timeout:
                    self.pw.stop()
                    raise
                time.sleep(0.3)
        t0 = time.time()
        while not (self.b.contexts and self.b.contexts[0].pages):
            if time.time() - t0 > 10:
                raise TimeoutError("no page")
            time.sleep(0.1)
        self.p = self.b.contexts[0].pages[0]

    def wait(self, js, ms=60000):
        t0 = time.time()
        while time.time() - t0 < ms / 1000:
            try:
                if self.p.evaluate(js):
                    return True
            except Exception:
                pass
            time.sleep(0.2)
        raise TimeoutError(js)

    def close(self):
        try:
            self.b.close()
            self.pw.stop()
        except Exception:
            pass


def windows_of_dir(d):
    """the visible top windows of processes running from a folder"""
    out = []
    k32 = ctypes.WinDLL("kernel32")

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        pid = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        hp = k32.OpenProcess(0x1000, False, pid.value)
        if hp:
            b = ctypes.create_unicode_buffer(1024)
            n = wt.DWORD(1024)
            if k32.QueryFullProcessImageNameW(hp, 0, b, ctypes.byref(n)) and b.value.lower().startswith(d.lower()) and u32.IsWindowVisible(h):
                out.append(h)
            k32.CloseHandle(hp)
        return True
    u32.EnumWindows(each, 0)
    return out


def stop_installed(data):
    """the installed frame quits by its message; the engine it started, by its channel (the test's own data folder)"""
    q = u32.RegisterWindowMessageW("DeepNile-quit")

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def each(h, _):
        b = ctypes.create_unicode_buffer(64)
        u32.GetClassNameW(h, b, 64)
        if b.value.startswith("DeepNileShell-"):
            u32.PostMessageW(h, q, 0, 0)
        return True
    u32.EnumWindows(each, 0)
    sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
    try:
        from engtest import Chan
        name = open(os.path.join(data, "run", "channel"), encoding="utf-8").read().strip()
        tok = open(os.path.join(data, "run", "token"), encoding="utf-8").read().strip()
        c = Chan(name)
        c.hello(tok)
        c.call("engine.quit")
        c.close()
    except Exception:
        pass
    time.sleep(2)


def in2():
    """the setup in our window: the opening, the install, the installed program's window shown where the setup's was
    and the setup gone; its temporary folder taken away"""
    remove_all()
    exe = setup_exe("0.1.0")
    data = tempfile.mkdtemp(prefix="dn-setup-data-")
    port = free_port()
    pg = None
    before = set(glob.glob(os.path.join(tempfile.gettempdir(), "DeepNile-setup-*")))
    try:
        sp = subprocess.Popen([exe, "--test", "--debug-port", str(port), "--setup-data", data])
        pg = Page(port)
        opening = pg.p.evaluate("document.getElementById('main').classList.contains('opening') && !!document.querySelector('dn-mark svg')")
        line = pg.p.evaluate("document.getElementById('line').textContent")
        t0 = time.time()
        shown = False
        while time.time() - t0 < 120 and not shown:
            shown = bool(windows_of_dir(DIR))
            time.sleep(0.2)
        code = sp.wait(60)
        pg.close()
        pg = None
        time.sleep(3)
        leftover = set(glob.glob(os.path.join(tempfile.gettempdir(), "DeepNile-setup-*"))) - before
        f = found()
        ok = opening and "for you only" in line and shown and code == 0 and f["registered"] == 1 and not leftover
        report("IN2", ok, f"the opening drawn {opening}, its line '{line[:40]}...'; installed and the installed program's window shown {shown}; the setup ended {code}; its temporary folder left: {sorted(leftover) or 'none'}")
    finally:
        if pg:
            pg.close()
        stop_installed(data)
        remove_all()
        shutil.rmtree(data, ignore_errors=True)


def run_setup_to(exe, js, extra=()):
    """the setup until its page shows a state; then closed by its own Close"""
    port = free_port()
    sp = subprocess.Popen([exe, "--test", "--debug-port", str(port)] + list(extra))
    pg = Page(port)
    try:
        pg.wait(js, 90000)
        text = pg.p.evaluate("document.getElementById('stage').innerText")
        # Close closes the window: clicked a moment after the evaluate answers, or the page can go before its answer
        # (P90's run: IN10 and IN11 broke on "Target page ... has been closed" at this click)
        pg.p.evaluate("setTimeout(() => document.getElementById('quit') && document.getElementById('quit').click(), 100)")
        code = sp.wait(30)
        return text, code
    finally:
        pg.close()
        if sp.poll() is None:
            sp.kill()


def in10():
    """a newer version installed: the setup says so and changes nothing"""
    remove_all()
    newer = build("0.1.1")
    exe = setup_exe("0.1.0")
    try:
        msiexec("/i", newer)
        text, code = run_setup_to(exe, "!!document.getElementById('open')")
        still = [version_of(c) for c in products()]
        ok = "A newer DeepNile" in text and "0.1.1" in text and still == ["0.1.1"]
        report("IN10", ok, f"the page: {text.splitlines()[0] if text else ''!r}; installed still {still}; the setup ended {code}")
    finally:
        remove_all()


def in11():
    """a disk without room: the setup says how much more it needs, and changes nothing"""
    remove_all()
    exe = setup_exe("0.1.0")
    try:
        text, code = run_setup_to(exe, "!!document.getElementById('again')", ["--setup-test-free-mb", "1"])
        ok = "enough room" in text and "Nothing was changed" in text and not products()
        report("IN11", ok, f"the page: {' / '.join(text.splitlines()[:2])!r}; installed: {products() or 'nothing'}")
    finally:
        remove_all()


def in12():
    """an update in our window: the older version replaced, the data folder kept"""
    remove_all()
    old = build("0.1.0")
    exe = setup_exe("0.1.1")
    data = tempfile.mkdtemp(prefix="dn-setup-data-")
    open(os.path.join(data, "keep.txt"), "w").write("the owner's")
    port = free_port()
    pg = None
    try:
        msiexec("/i", old)
        sp = subprocess.Popen([exe, "--test", "--debug-port", str(port), "--setup-data", data])
        pg = Page(port)
        pg.wait("document.getElementById('line').textContent.indexOf('0.1.1') >= 0", 60000)
        line = pg.p.evaluate("document.getElementById('line').textContent")
        sp.wait(120)
        pg.close()
        pg = None
        vers = [version_of(c) for c in products()]
        kept = open(os.path.join(data, "keep.txt")).read() == "the owner's"
        ok = "Updating DeepNile" in line and vers == ["0.1.1"] and kept
        report("IN12", ok, f"the page: '{line[:60]}...'; installed now {vers}; the data folder kept {kept}")
    finally:
        if pg:
            pg.close()
        stop_installed(data)
        remove_all()
        shutil.rmtree(data, ignore_errors=True)


def removal(identity, conversations):
    """our removal window from the installed program, with the switches as given; what is left"""
    remove_all()
    msiexec("/i", build("0.1.0"))
    data = tempfile.mkdtemp(prefix="dn-remove-data-")
    os.makedirs(os.path.join(data, "keys"))
    os.makedirs(os.path.join(data, "history"))
    open(os.path.join(data, "keys", "owner.key"), "w").write("test")
    open(os.path.join(data, "history", "a.dnh"), "w").write("test")
    open(os.path.join(data, "engine.json"), "w").write("{}")
    port = free_port()
    pg = None
    before = set(glob.glob(os.path.join(tempfile.gettempdir(), "DeepNile-remove-*")))
    try:
        subprocess.run([os.path.join(DIR, "dn-shell.exe"), "--remove", KEY, "--test", "--remove-data", data, "--debug-port", str(port)], timeout=30)
        pg = Page(port)
        pg.wait("!!document.getElementById('remove')", 20000)
        asked = pg.p.evaluate("document.querySelector('h1').textContent")
        if identity:
            pg.p.evaluate("document.getElementById('o1').click()")
        if conversations:
            pg.p.evaluate("document.getElementById('o2').click()")
        pg.p.evaluate("document.getElementById('remove').click()")
        pg.wait("document.querySelector('.i-list') !== null", 90000)
        said = pg.p.evaluate("document.getElementById('stage').innerText")
        pg.p.evaluate("setTimeout(() => document.getElementById('quit').click(), 100)")   # as run_setup_to's Close
        pg.close()
        pg = None
        time.sleep(6)
        f = found()
        left = {"keys": os.path.isdir(os.path.join(data, "keys")), "history": os.path.isdir(os.path.join(data, "history")),
                "folder": os.path.isdir(data)}
        temp_left = set(glob.glob(os.path.join(tempfile.gettempdir(), "DeepNile-remove-*"))) - before
        return asked, said, f, left, temp_left
    finally:
        if pg:
            pg.close()
        remove_all()
        shutil.rmtree(data, ignore_errors=True)


def in13():
    """our removal with the switches off: the program and all it wrote go; the identity and conversations stay"""
    asked, said, f, left, temp_left = removal(False, False)
    ok = asked.startswith("Remove DeepNile") and not any(f.values()) and left == {"keys": True, "history": True, "folder": True} and "stay in" in said and not temp_left
    report("IN13", ok, f"asked '{asked}'; after: {f}; the data: {left}; the page said {said.splitlines()[0]!r}, '...stay in' {('stay in' in said)}; its temporary copy left: {sorted(temp_left) or 'none'}")


def in14():
    """our removal with both switches on: the identity and the conversations go too (the whole data folder)"""
    asked, said, f, left, temp_left = removal(True, True)
    ok = not any(f.values()) and left == {"keys": False, "history": False, "folder": False} and "Your identity on this computer" in said and "Your conversations" in said
    report("IN14", ok, f"after: {f}; the data: {left}; the page listed the identity and the conversations {('Your identity on this computer' in said and 'Your conversations' in said)}")


def in15():
    """program-spec 42.4b: the setup keeps the MSI it installed in the data folder's update store and names it in
    installed.json, so that the first update has a version to go back to"""
    import hashlib, json as _json
    remove_all()
    exe = setup_exe("0.1.0")
    msi = os.path.join(OUT, "DeepNile-Test-0.1.0.msi")
    data = tempfile.mkdtemp(prefix="dn-setup-data-")
    port = free_port()
    pg = None
    try:
        sp = subprocess.Popen([exe, "--test", "--debug-port", str(port), "--setup-data", data])
        pg = Page(port)
        t0 = time.time()
        while time.time() - t0 < 120 and not windows_of_dir(DIR):
            time.sleep(0.2)
        sp.wait(60)
        pg.close(); pg = None
        j = _json.load(open(os.path.join(data, "updates", "installed.json"), encoding="utf-8"))
        kept = j.get("msi", "")
        same = os.path.exists(kept) and hashlib.sha256(open(kept, "rb").read()).hexdigest() == hashlib.sha256(open(msi, "rb").read()).hexdigest()
        named = os.path.basename(kept) == hashlib.sha256(open(msi, "rb").read()).hexdigest() + ".msi"
        ok = j.get("version") == "0.1.0" and same and named and os.path.dirname(kept).lower() == os.path.join(data, "updates", "store").lower()
        report("IN15", ok, f"installed.json: version {j.get('version')}, the kept MSI the installed one {same}, named by its SHA-256 {named}")
    finally:
        if pg:
            pg.close()
        stop_installed(data)
        remove_all()
        shutil.rmtree(data, ignore_errors=True)


# ---- program-spec 89 (round P78; the network's E.14 (i)): the MSI carries the network's programs after the set's check
def git_out(*args, at=ROOT):
    return subprocess.run(["git", "-C", at, "-c", "gc.auto=0"] + list(args), capture_output=True).stdout


def head_profile():
    """HEAD's own profile.json, its bytes and its object"""
    import json as _json
    b = git_out("cat-file", "blob", "HEAD:tools/release/profile.json")
    return b, _json.loads(b.decode("utf-8"))


def node_of(version):
    """the mt-node lane's build of a version: 'mt-node v9.7z' is tools/mt-link/out/mt-node-v97z.exe"""
    return os.path.join(ROOT, "tools", "mt-link", "out", "mt-node-" + version.split()[-1].replace(".", "") + ".exe")


def make_set(tmp, edit=None):
    """a set of the suite's own: FILES.txt with a # line, mt-block.exe and two small files; edit(lines, folder) changes
    it after its lines are written (the lines are FILES.txt's, written again after edit)"""
    d = os.path.join(tmp, "set")
    os.makedirs(d)
    files = {"mt-block.exe": b"MZ the suite's mt-block " + os.urandom(24), "ggml.dll": os.urandom(3000), "MSVCP140.DLL": os.urandom(700)}
    lines = []
    for n, b in files.items():
        open(os.path.join(d, n), "wb").write(b)
        lines.append(f"{n} {len(b)} {hashlib.sha256(b).hexdigest()} the suite's ({n})")
    lines.append("# mt-block: the suite's set, no commit")
    if edit:
        edit(lines, d)
    open(os.path.join(d, "FILES.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    return d


def make_check(tmp, code):
    """the suite's stand-in for repro-check.ps1 -CheckSet (-CheckWith): it writes what it was given and exits code"""
    s = os.path.join(tmp, "check.ps1")
    open(s, "w", encoding="utf-8").write(
        "param([string]$CheckSet, [string]$Commit)\n"
        "[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'args.txt'), \"$CheckSet|$Commit\")\n"
        + ("'SET OK: the suite''s'\n" if code == 0 else "'NOT A RELEASE SET: the suite''s'\n") + f"exit {code}\n")
    return s


def outputs(version):
    """the MSI and Setup.exe of a version, both products: each one's time, None when there is none"""
    out = {}
    for n in (f"DeepNile-Test-{version}.msi", f"DeepNile-Test-Setup-{version}.exe", f"DeepNile-{version}.msi", f"DeepNile-Setup-{version}.exe"):
        f = os.path.join(OUT, n)
        out[n] = os.path.getmtime(f) if os.path.exists(f) else None
    return out


def build_net(version, extra, test=True):
    """build.ps1 with the network's arguments: its exit, its words"""
    args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(WIN, "build.ps1")] + (["-Test"] if test else []) + ["-Version", version]
    m = re.match(r"dn-engine-(.+)\.exe$", os.path.basename(os.environ.get("DN_ENGINE", "")))
    if m:
        args += ["-Engine", m.group(1)]
    r = subprocess.run(args + list(extra), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def in16():
    """89.2 step 1 (MS-I1): the set's check exits 1: the build stops, no MSI; the check was given the set's folder and
    the commit by its full name"""
    _, prof = head_profile()
    v = prof["release"]
    head = git_out("rev-parse", "HEAD").decode().strip()
    tmp = tempfile.mkdtemp(prefix="dn-in16-")
    try:
        d = make_set(tmp)
        before = outputs(v)
        code, said = build_net(v, ["-Set", d, "-Node", node_of(prof["children"][0]["version"]), "-CheckWith", make_check(tmp, 1)])
        after = outputs(v)
        a = open(os.path.join(tmp, "args.txt"), encoding="utf-8").read().split("|") if os.path.exists(os.path.join(tmp, "args.txt")) else ["", ""]
        given = os.path.realpath(a[0]).lower() == os.path.realpath(d).lower() and a[1] == head
        stopped = "STOP (program-spec 89.2 step 1)" in said and "NOT A RELEASE SET: the suite's" in said
        left = os.path.exists(os.path.join(OUT, f"profile-{KEY}.json"))
        ok = code != 0 and stopped and before == after and given and not left
        report("IN16", ok, f"exit {code}; stopped at step 1 with the check's words {stopped}; no MSI or Setup.exe written {before == after}; the check given the folder and HEAD's full name {given}; the profile's copy left {left}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def in17():
    """89.2 (MS-I2, MS-I3): the check exits 0: the stage's root holds the set's files byte for byte, the commit's own
    profile.json and mt-node.exe; the MSI's File table lists them"""
    import msilib
    pb, prof = head_profile()
    v = prof["release"]
    node = node_of([c for c in prof["children"] if c["binary"]["windows"] == "mt-node.exe"][0]["version"])
    tmp = tempfile.mkdtemp(prefix="dn-in17-")
    try:
        d = make_set(tmp)
        code, said = build_net(v, ["-Set", d, "-Node", node, "-CheckWith", make_check(tmp, 0)])
        names = [n for n in os.listdir(d) if n != "FILES.txt"]
        same = all(os.path.exists(os.path.join(STAGE, n)) and sha(os.path.join(STAGE, n)) == sha(os.path.join(d, n)) for n in names)
        pj = os.path.exists(os.path.join(STAGE, "profile.json")) and open(os.path.join(STAGE, "profile.json"), "rb").read() == pb
        nd = os.path.exists(os.path.join(STAGE, "mt-node.exe")) and sha(os.path.join(STAGE, "mt-node.exe")) == sha(node)
        nolist = not os.path.exists(os.path.join(STAGE, "FILES.txt"))
        listed = False
        p = os.path.join(OUT, f"DeepNile-Test-{v}.msi")
        if code == 0 and os.path.exists(p):
            db = msilib.OpenDatabase(p, msilib.MSIDBOPEN_READONLY)
            vw = db.OpenView("SELECT `FileName` FROM `File`")
            vw.Execute(None)
            got = set()
            while True:
                try:
                    r = vw.Fetch()
                except Exception:
                    break
                if r is None:
                    break
                got.add(r.GetString(1).split("|")[-1].lower())
            vw.Close()
            del db
            listed = set(n.lower() for n in names + ["profile.json", "mt-node.exe"]) <= got
        steps = all(f"step {i}:" in said for i in (1, 2, 3, 4))
        left = os.path.exists(os.path.join(OUT, f"profile-{KEY}.json"))
        lic = licences_bad(os.path.join(STAGE, "licenses"), True)   # P145: with the set, the texts of what its programs are built on too
        ok = code == 0 and same and pj and nd and nolist and listed and steps and not left and not lic
        report("IN17", ok, f"exit {code}; the four steps said {steps}; the set's {len(names)} files byte for byte {same}; the commit's profile.json {pj}; mt-node.exe the one run {nd}; FILES.txt not carried {nolist}; the File table lists them {listed}; the profile's copy left {left}; the stage's licences folder with the set: {lic or 'fourteen texts and their list'}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def in18():
    """89.2's stops: each says why and writes no MSI"""
    pb, prof = head_profile()
    v = prof["release"]
    node = node_of([c for c in prof["children"] if c["binary"]["windows"] == "mt-node.exe"][0]["version"])
    other = [f for f in sorted(glob.glob(os.path.join(ROOT, "tools", "mt-link", "out", "mt-node-v9*.exe"))) if os.path.basename(f) != os.path.basename(node)][-1]
    tmp = tempfile.mkdtemp(prefix="dn-in18-")
    rows, bad = [], []
    try:
        good = make_check(tmp, 0)

        def case(label, want, extra, edit=None, test=True, version=v):
            sub = tempfile.mkdtemp(dir=tmp)
            d = make_set(sub, edit)
            before = outputs(version)
            code, said = build_net(version, [x if x != "{set}" else d for x in extra], test)
            fine = code != 0 and want in said and "no MSI" in said and outputs(version) == before and not os.path.exists(os.path.join(OUT, f"profile-{KEY}.json"))
            rows.append(f"{label} {'stopped' if fine else 'NOT AS WANTED'}")
            if not fine:
                bad.append(f"{label}: exit {code}, said {said.strip().splitlines()[-1:] if said.strip() else ''}")

        case("-Set without -Node", "-Set and -Node come together", ["-Set", "{set}", "-CheckWith", good])
        case("-CheckWith without -Test", "taken with -Test only", ["-Set", "{set}", "-Node", node, "-CheckWith", good], test=False)
        case("-Repo without -Test", "taken with -Test only", ["-Set", "{set}", "-Node", node, "-Repo", ROOT], test=False)
        case("no such commit", "is not a commit", ["-Set", "{set}", "-Node", node, "-CheckWith", good, "-Commit", "no-such-ref-p78"])
        case("another release", f"is not this MSI's 0.1.18", ["-Set", "{set}", "-Node", node, "-CheckWith", good], version="0.1.18")
        # a profile naming another binary: a commit of a repository of the suite's own
        rp = os.path.join(tmp, "repo")
        os.makedirs(os.path.join(rp, "tools", "release"))
        import json as _json
        q = _json.loads(pb.decode("utf-8"))
        q["children"][-1]["binary"]["windows"] = "mt-serve.exe"
        open(os.path.join(rp, "tools", "release", "profile.json"), "w", encoding="utf-8").write(_json.dumps(q, indent=1))
        for g in (["init", "-q"], ["add", "-A"], ["-c", "user.name=suite", "-c", "user.email=suite@localhost", "commit", "-q", "-m", "the suite's profile"]):
            subprocess.run(["git", "-C", rp] + g, capture_output=True)
        case("another binary", "mt-serve.exe", ["-Set", "{set}", "-Node", node, "-CheckWith", good, "-Repo", rp])
        case("mt-node of another version", "not the profile's", ["-Set", "{set}", "-Node", other, "-CheckWith", good])

        def changed(lines, d):
            open(os.path.join(d, "ggml.dll"), "ab").write(b"x")
        case("bytes other than the line", "its line says", ["-Set", "{set}", "-Node", node, "-CheckWith", good], edit=changed)

        def engine(lines, d):
            open(os.path.join(d, "dn-engine.exe"), "wb").write(b"MZ")
            lines.append(f"dn-engine.exe 2 {hashlib.sha256(b'MZ').hexdigest()} a name the stage holds")
        case("a name the stage holds", "which the stage holds already", ["-Set", "{set}", "-Node", node, "-CheckWith", good], edit=engine)

        def twice(lines, d):
            lines.append(lines[1].replace("ggml.dll", "GGML.dll", 1))
        case("a name twice", "twice", ["-Set", "{set}", "-Node", node, "-CheckWith", good], edit=twice)

        def folder(lines, d):
            lines.append(f"sub\\x.dll 2 {hashlib.sha256(b'MZ').hexdigest()} a name with a folder")
        case("a name with a folder", "a name with a folder", ["-Set", "{set}", "-Node", node, "-CheckWith", good], edit=folder)

        def noblock(lines, d):
            lines[:] = [l for l in lines if not l.startswith("mt-block.exe ")]
        case("no mt-block.exe", "names no mt-block.exe", ["-Set", "{set}", "-Node", node, "-CheckWith", good], edit=noblock)
        report("IN18", not bad, "; ".join(rows) + (f" | {bad}" if bad else ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---- program-spec 97.2 (round P89): -Metadata DIR, the release's signed metadata of version N beside the engine, read only
META = ("root.json", "timestamp.json", "snapshot.json", "targets.json")


def make_meta(tmp, version, edit=None, roots=1):
    """the suite's own metadata files in a folder of their own (unsigned: build.ps1 judges their form, the engine their
    signatures): the four, root.json of version `roots` (its signed.version), and the root chain 2.root.json ...
    <roots>.root.json, the last one root.json itself; targets names a bin target of this version and no MSI;
    edit(docs) changes them before they are written, a value of bytes written as it is"""
    d = tempfile.mkdtemp(dir=tmp)
    docs = {}
    for n in META:
        s = {"_type": n[:-5], "spec_version": "1.0.31", "version": roots if n == "root.json" else 1, "expires": "2030-01-01T00:00:00Z", "suite": os.urandom(8).hex()}
        if n == "targets.json":
            s["targets"] = {f"bin/windows/{version}/profile.json": {"length": 2, "hashes": {"sha256": "00" * 32}, "custom": {"kind": "bin", "version": version}}}
        docs[n] = {"signed": s, "signatures": []}
    for v in range(2, roots + 1):   # the same object for the last: written to the same bytes
        docs[f"{v}.root.json"] = docs["root.json"] if v == roots else \
            {"signed": {"_type": "root", "spec_version": "1.0.31", "version": v, "expires": "2030-01-01T00:00:00Z", "suite": os.urandom(8).hex()}, "signatures": []}
    if edit:
        edit(docs)
    for n, x in docs.items():
        open(os.path.join(d, n), "wb").write(x if isinstance(x, bytes) else _json.dumps(x, indent=1).encode("utf-8"))
    return d


def msi_files(p):
    """the package's files as Windows Installer reads them: {File key: (component, its folder, long name, attributes,
    SHA-256 of the cabinet's bytes)}; the cabinet taken out as IN9 does (the SDK's MsiDb, Windows' own expand)"""
    import msilib
    db = msilib.OpenDatabase(p, msilib.MSIDBOPEN_READONLY)

    def q(sql):
        v = db.OpenView(sql)
        v.Execute(None)
        rows = []
        while True:
            try:
                r = v.Fetch()
            except Exception:
                break
            if r is None:
                break
            rows.append([r.GetString(i) for i in range(1, r.GetFieldCount() + 1)])
        v.Close()
        return rows
    comps = dict((r[0], r[1]) for r in q("SELECT `Component`,`Directory_` FROM `Component`"))
    rows = q("SELECT `File`,`Component_`,`FileName`,`Attributes` FROM `File`")
    del db
    tmp = tempfile.mkdtemp(prefix="dn-cab-")
    try:
        shutil.copy(p, os.path.join(tmp, "p.msi"))
        subprocess.run([SDK, "-d", os.path.join(tmp, "p.msi"), "-f", tmp, "-x", "data.cab"], capture_output=True, cwd=tmp)
        os.makedirs(os.path.join(tmp, "x"))
        subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "expand.exe"), os.path.join(tmp, "data.cab"), "-F:*", os.path.join(tmp, "x")], capture_output=True)
        out = {}
        for k, c, fn, at in rows:
            x = os.path.join(tmp, "x", k)
            out[k] = (c, comps.get(c), fn.split("|")[-1], int(at or 0), sha(x) if os.path.exists(x) else None)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def meta_stop(tmp, label, want, d, rows, bad, version="0.1.0"):
    """build.ps1 -Metadata d stops: its exit not 0, its words, no MSI or Setup.exe written, the stage untouched"""
    before, stage = outputs(version), staged()
    code, said = build_net(version, ["-Metadata", d])
    fine = code != 0 and "STOP (program-spec 97.2 -Metadata)" in said and want in said and "no MSI" in said \
        and outputs(version) == before and staged() == stage and not os.path.exists(os.path.join(OUT, f"DeepNile-Test-{version}.msi.part"))
    rows.append(f"{label} {'stopped' if fine else 'NOT AS WANTED'}")
    if not fine:
        bad.append(f"{label}: exit {code}, said {said.strip().splitlines()[-1:] if said.strip() else ''}")


def in19():
    """97.2 step 2: -Metadata DIR puts the four files in the package beside the engine (dn-engine.exe's own folder and
    component), byte for byte from DIR (its root.json the one shipped) and marked read only, the engine not; a build
    without -Metadata carries none of them (as before)"""
    tmp = tempfile.mkdtemp(prefix="dn-in19-")
    try:
        d = make_meta(tmp, "0.1.0")
        want = dict((n, sha(os.path.join(d, n))) for n in META)
        p = build("0.1.0", ["-Metadata", d])
        stage = all(os.path.exists(os.path.join(STAGE, n)) and sha(os.path.join(STAGE, n)) == want[n] for n in META)
        f = msi_files(p)
        eng = [v for v in f.values() if v[2] == "dn-engine.exe" and v[1] == "INSTALLDIR"]
        got = dict((v[2], v) for v in f.values() if v[2] in META)
        n_rows = sum(1 for v in f.values() if v[2] in META)
        beside = len(eng) == 1 and n_rows == 4 and all(got[n][0] == eng[0][0] and got[n][1] == "INSTALLDIR" for n in META if n in got)
        same = n_rows == 4 and all(got[n][4] == want[n] for n in META if n in got)
        marked = n_rows == 4 and all(got[n][3] & 1 for n in META if n in got)
        only = sorted(v[2] for v in f.values() if v[3] & 1) == sorted(META)
        left = os.path.exists(os.path.join(OUT, "DeepNile-Test-0.1.0.msi.part"))
        # the same build without -Metadata: none of the four (the lab's MSI as before)
        q = build("0.1.0")
        none = not any(v[2] in META for v in msi_files(q).values()) and not any(os.path.exists(os.path.join(STAGE, n)) for n in META)
        ok = stage and beside and same and marked and only and not left and none
        report("IN19", ok, f"the stage's root holds the four byte for byte {stage}; the package lists {n_rows} of them, in dn-engine.exe's folder and component {beside}, its cabinet's bytes DIR's {same}, marked read only {marked}, and no other file so marked {only}; no .part left {not left}; without -Metadata none of them {none}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def in20():
    """97.2: -Metadata takes the four together: a folder missing any one of them, or no folder, stops the build before
    anything is made (no MSI, no Setup.exe, the stage untouched)"""
    tmp = tempfile.mkdtemp(prefix="dn-in20-")
    rows, bad = [], []
    try:
        for n in META:
            def drop(docs, n=n):
                del docs[n]
            meta_stop(tmp, f"no {n}", f"the folder has no {n}", make_meta(tmp, "0.1.0", drop), rows, bad)
        meta_stop(tmp, "no folder", "no folder", os.path.join(tmp, "no-such-folder"), rows, bad)
        report("IN20", not bad, "; ".join(rows) + (f" | {bad}" if bad else ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def in21():
    """97.2: each file a JSON object whose signed._type is its role: another role, a role in other letters, no _type,
    no JSON and a JSON array each stop the build before anything is made"""
    tmp = tempfile.mkdtemp(prefix="dn-in21-")
    rows, bad = [], []
    try:
        def other(docs):
            docs["timestamp.json"]["signed"]["_type"] = "snapshot"
        meta_stop(tmp, "timestamp.json as a snapshot", "timestamp.json's signed._type is 'snapshot', not 'timestamp'", make_meta(tmp, "0.1.0", other), rows, bad)

        def case(docs):
            docs["root.json"]["signed"]["_type"] = "Root"
        meta_stop(tmp, "root.json's 'Root'", "root.json's signed._type is 'Root', not 'root'", make_meta(tmp, "0.1.0", case), rows, bad)

        def unsigned(docs):
            docs["targets.json"] = {"targets": docs["targets.json"]["signed"]["targets"]}
        meta_stop(tmp, "targets.json without signed", "targets.json's signed._type is missing", make_meta(tmp, "0.1.0", unsigned), rows, bad)

        def notjson(docs):
            docs["snapshot.json"] = b'{"signed": {"_type": "snapshot"'
        meta_stop(tmp, "snapshot.json not JSON", "snapshot.json is not JSON", make_meta(tmp, "0.1.0", notjson), rows, bad)

        def array(docs):
            docs["root.json"] = b'[{"signed": {"_type": "root"}}]'
        meta_stop(tmp, "root.json an array", "root.json is not a JSON object", make_meta(tmp, "0.1.0", array), rows, bad)
        report("IN21", not bad, "; ".join(rows) + (f" | {bad}" if bad else ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def in22():
    """97.2 step 1: the shipped targets are N's, which never name the MSI: a targets.json naming an .msi target (in
    any letters) stops the build before anything is made"""
    tmp = tempfile.mkdtemp(prefix="dn-in22-")
    rows, bad = [], []
    try:
        for name in ("windows/DeepNile-0.1.0.msi", "windows/DeepNile-0.1.0.MSI"):
            def msi_target(docs, name=name):
                docs["targets.json"]["signed"]["targets"][name] = {"length": 9, "hashes": {"sha256": "11" * 32}, "custom": {"kind": "program", "version": "0.1.0"}}
            meta_stop(tmp, f"targets naming {name}", f"targets.json names the MSI target {name}", make_meta(tmp, "0.1.0", msi_target), rows, bad)
        report("IN22", not bad, "; ".join(rows) + (f" | {bad}" if bad else ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def in23():
    """42.1 and 97.2 (read only), installed: the four land in the install folder beside dn-engine.exe, byte for byte and
    read only; an upgrade to a release with other metadata replaces them (read only does not hold it up); the removal
    leaves nothing"""
    import stat
    remove_all()
    tmp = tempfile.mkdtemp(prefix="dn-in23-")
    try:
        a, b = make_meta(tmp, "0.1.0"), make_meta(tmp, "0.1.1")
        old, new = build("0.1.0", ["-Metadata", a]), build("0.1.1", ["-Metadata", b])

        def there(src):
            return all(os.path.exists(os.path.join(DIR, n)) and sha(os.path.join(DIR, n)) == sha(os.path.join(src, n)) for n in META)

        def ro():
            return all(os.path.exists(os.path.join(DIR, n)) and os.stat(os.path.join(DIR, n)).st_file_attributes & stat.FILE_ATTRIBUTE_READONLY for n in META)
        c1, _ = msiexec("/i", old)
        engine = os.path.exists(os.path.join(DIR, "dn-engine.exe"))
        first, ro1 = there(a), ro()
        eng_rw = engine and not os.stat(os.path.join(DIR, "dn-engine.exe")).st_file_attributes & stat.FILE_ATTRIBUTE_READONLY
        c2, _ = msiexec("/i", new)
        ver = [version_of(c) for c in products()]
        second, ro2 = there(b), ro()
        c3 = msiexec("/x", products()[0])[0] if products() else -1
        after = found()
        gone = not any(after.values())
        ok = c1 == 0 and engine and first and ro1 and eng_rw and c2 == 0 and ver == ["0.1.1"] and second and ro2 and c3 == 0 and gone
        report("IN23", ok, f"0.1.0 installed ({c1}): the four beside dn-engine.exe byte for byte {first}, read only {ro1}, the engine not {eng_rw}; the upgrade to 0.1.1 ({c2}), installed {ver}: its own four {second}, read only {ro2}; the removal ({c3}) left nothing {gone}")
    finally:
        remove_all()
        shutil.rmtree(tmp, ignore_errors=True)


def in24():
    """97.2's root chain in the package: with root.json of version 3 the package carries 2.root.json and 3.root.json
    too, beside the engine, byte for byte and read only; a gap, another file, another version and a 3.root.json other
    than root.json's bytes each stop the build; a set's FILES.txt naming root.json or 2.root.json stops it without
    -Metadata (a set never plants a first trust)"""
    tmp = tempfile.mkdtemp(prefix="dn-in24-")
    rows, bad = [], []
    try:
        d = make_meta(tmp, "0.1.0", roots=3)
        names = sorted(os.listdir(d))
        want = dict((n, sha(os.path.join(d, n))) for n in names)
        p = build("0.1.0", ["-Metadata", d])
        f = msi_files(p)
        eng = [v for v in f.values() if v[2] == "dn-engine.exe" and v[1] == "INSTALLDIR"]
        got = dict((v[2], v) for v in f.values() if v[2] in want)
        n_rows = sum(1 for v in f.values() if v[2] in want)
        six = names == sorted(list(META) + ["2.root.json", "3.root.json"]) and want["3.root.json"] == want["root.json"] != want["2.root.json"]
        taken = six and n_rows == 6 and len(eng) == 1 and all(n in got and got[n][0] == eng[0][0] and got[n][4] == want[n] and got[n][3] & 1 for n in names)
        only = sorted(v[2] for v in f.values() if v[3] & 1) == names
        stage = all(os.path.exists(os.path.join(STAGE, n)) and sha(os.path.join(STAGE, n)) == want[n] for n in names)
        rows.append(f"root v3: the six in the stage {stage}, in the package beside the engine byte for byte and read only {taken}, no other file read only {only}")
        if not (stage and taken and only):
            bad.append(f"root v3: {n_rows} rows of the six; {sorted(got)}")

        def gap(docs):
            del docs["2.root.json"]
        meta_stop(tmp, "no 2.root.json", "the folder has no 2.root.json (root.json is version 3", make_meta(tmp, "0.1.0", gap, roots=3), rows, bad)

        def extra(docs):
            docs["4.root.json"] = {"signed": {"_type": "root", "version": 4}, "signatures": []}
        meta_stop(tmp, "an extra 4.root.json", "the folder holds 4.root.json, which is not", make_meta(tmp, "0.1.0", extra, roots=3), rows, bad)

        def version(docs):
            docs["2.root.json"]["signed"]["version"] = 3
        meta_stop(tmp, "2.root.json of version 3", "2.root.json's signed.version is '3', not 2", make_meta(tmp, "0.1.0", version, roots=3), rows, bad)

        def differs(docs):
            docs["3.root.json"] = _json.loads(_json.dumps(docs["root.json"]))
            docs["3.root.json"]["signed"]["suite"] = "not root.json's"
        meta_stop(tmp, "3.root.json not root.json", "3.root.json is not root.json's bytes", make_meta(tmp, "0.1.0", differs, roots=3), rows, bad)

        # a set never plants a first trust: FILES.txt naming the metadata stops step 4, with no -Metadata at all
        _, prof = head_profile()
        v = prof["release"]
        node = node_of([c for c in prof["children"] if c["binary"]["windows"] == "mt-node.exe"][0]["version"])
        good = make_check(tmp, 0)
        for name in ("root.json", "2.root.json"):
            def plant(lines, sd, name=name):
                open(os.path.join(sd, name), "wb").write(b"{}")
                lines.append(f"{name} 2 {hashlib.sha256(b'{}').hexdigest()} a first trust planted by a set")
            sub = tempfile.mkdtemp(dir=tmp)
            sd = make_set(sub, plant)
            before = outputs(v)
            code, said = build_net(v, ["-Set", sd, "-Node", node, "-CheckWith", good])
            fine = code != 0 and "STOP (program-spec 89.2 step 4)" in said and f"FILES.txt names {name}, a name of the release's signed metadata" in said \
                and "no MSI" in said and outputs(v) == before and not os.path.exists(os.path.join(OUT, f"profile-{KEY}.json"))
            rows.append(f"FILES.txt naming {name} {'stopped' if fine else 'NOT AS WANTED'}")
            if not fine:
                bad.append(f"FILES.txt naming {name}: exit {code}, said {said.strip().splitlines()[-1:] if said.strip() else ''}")
        report("IN24", not bad, "; ".join(rows) + (f" | {bad}" if bad else ""))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---- program-spec 97.5 (round P90): the card's set leaves the install folder with the program, never with an upgrade
CUDA = ("ggml-cuda.dll", "cudart64_12.dll", "cublas64_12.dll", "cublasLt64_12.dll", "NVIDIA-LICENSE-cudart.txt",
        "NVIDIA-LICENSE-cublas.txt", "CCCL-LICENSE.txt")   # cuda-redistribution.md 2 and 4


def in25():
    """97.5 "The uninstall" (97.5a's IN25): the seven `cuda` names, small files of the suite's own, put in the install
    folder after the install (the engine's check puts them there, never the MSI); a major upgrade to a newer build
    keeps them byte for byte; the removal takes them. A file of another name (a stray: the check's to judge, 97.3 step
    3) is left, and so is the check's own copy in a data folder's aside\\cuda\\ (only the install folder is the MSI's)"""
    remove_all()
    data = os.path.join(os.environ["LOCALAPPDATA"], "DeepNile Test data (IN25)")
    aside = os.path.join(data, "aside", "cuda", "ggml-cuda.dll")
    stray = "cufft64_11.dll"
    try:
        old, new = build("0.1.0"), build("0.1.1")
        c1, _ = msiexec("/i", old)
        put = {}
        for n in CUDA + (stray,):
            b = f"the suite's {n} ".encode() + os.urandom(16)
            open(os.path.join(DIR, n), "wb").write(b)
            put[n] = hashlib.sha256(b).hexdigest()
        os.makedirs(os.path.dirname(aside), exist_ok=True)
        open(aside, "wb").write(b"the check's own copy")
        c2, _ = msiexec("/i", new)
        ver = [version_of(c) for c in products()]
        kept = [n for n in CUDA if os.path.exists(os.path.join(DIR, n)) and sha(os.path.join(DIR, n)) == put[n]]
        stray_up = os.path.exists(os.path.join(DIR, stray))
        c3 = msiexec("/x", products()[0])[0] if products() else -1
        after = found()
        gone = [n for n in CUDA if not os.path.exists(os.path.join(DIR, n))]
        left = sorted(os.listdir(DIR)) if os.path.isdir(DIR) else []
        stray_kept = left == [stray] and sha(os.path.join(DIR, stray)) == put[stray]
        aside_kept = os.path.exists(aside) and open(aside, "rb").read() == b"the check's own copy"
        rest = not any(v for k, v in after.items() if k != "folder")
        ok = c1 == 0 and c2 == 0 and ver == ["0.1.1"] and len(kept) == len(CUDA) and stray_up and c3 == 0 \
            and len(gone) == len(CUDA) and stray_kept and aside_kept and rest
        report("IN25", ok, f"0.1.0 installed ({c1}), the seven and a stray put beside the engine; the upgrade to 0.1.1 ({c2}), installed {ver}: the seven kept byte for byte {len(kept)} of {len(CUDA)}, the stray {stray_up}; the removal ({c3}): the seven gone {len(gone)} of {len(CUDA)}, the install folder holding only the stray {stray_kept} ({left}), the data folder's aside copy kept {aside_kept}, nothing else left {rest}")
    finally:
        remove_all()
        for n in CUDA + (stray,):   # the suite's own files, wherever a failed step left them
            if os.path.exists(os.path.join(DIR, n)):
                os.remove(os.path.join(DIR, n))
        if os.path.isdir(DIR) and not os.listdir(DIR):
            os.rmdir(DIR)
        shutil.rmtree(data, ignore_errors=True)


# ---- program-spec 137.4 (round P142; the MSI's rows of P139): the invite link's scheme, registered for this user alone
SCHEME = "deepnile-test"   # the suite's own product's (build.ps1 -Test): a test install never takes the real `deepnile`
CLASSES = "Software\\Classes\\"


def scheme_rows(scheme):
    """what HKCU\\Software\\Classes\\<scheme> holds, as Windows reads a scheme: None when the key is not there; else its
    default value, `URL Protocol` (its value and its type, or None when the name is not there), DefaultIcon's default
    and shell\\open\\command's default"""
    def val(sub, name):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLASSES + scheme + sub) as k:
                return winreg.QueryValueEx(k, name)
        except OSError:
            return None
    try:
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLASSES + scheme).Close()
    except OSError:
        return None
    one = lambda sub, name: (val(sub, name) or (None,))[0]   # noqa: E731
    return {"name": one("", ""), "protocol": val("", "URL Protocol"), "icon": one("\\DefaultIcon", ""), "command": one("\\shell\\open\\command", "")}


def scheme_tree(scheme):
    """every key and value under HKCU\\Software\\Classes\\<scheme>, to see that an install of the suite's left another
    scheme's as it was (the real one's, when a real DeepNile is installed on the computer the suite runs on)"""
    out = {}

    def walk(path):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
                subs, values, i = [], [], 0
                while True:
                    try:
                        values.append(winreg.EnumValue(k, i))
                    except OSError:
                        break
                    i += 1
                i = 0
                while True:
                    try:
                        subs.append(winreg.EnumKey(k, i))
                    except OSError:
                        break
                    i += 1
        except OSError:
            return
        out[path] = sorted((n, str(v), t) for n, v, t in values)
        for s in subs:
            walk(path + "\\" + s)
    walk(CLASSES + scheme)
    return out


def in26():
    """137.4: the install writes the scheme of an invite link under HKCU\\Software\\Classes for this user alone: the
    key's default value `URL:<the product's name>`, the value `URL Protocol` (there, and an empty text: 137.8's fifth
    named point, seen here on a real install), DefaultIcon naming the frame, and shell\\open\\command exactly
    `"<folder>\\dn-shell.exe" --link "%1"` (the two words a link start takes, LK-I7); the removal takes the whole key
    away with the shortcuts' component. The suite's product registers its own scheme, `deepnile-test`: the real
    `deepnile` key of this computer is the same before the install, after it and after the removal (not there, or a
    real DeepNile's own, untouched). Nothing is pressed here: the frame drops a `deepnile-test:` address as `scheme`
    (137.4), so the registration is what this case checks, not the link"""
    remove_all()
    real0 = scheme_tree("deepnile")
    before = scheme_rows(SCHEME)
    p = build("0.1.0")
    try:
        code, _ = msiexec("/i", p)
        rows = scheme_rows(SCHEME) or {}
        real1 = scheme_tree("deepnile")
        exe = os.path.join(DIR, "dn-shell.exe")
        proto = rows.get("protocol")
        want = {"name": "URL:" + NAME, "icon": '"%s",0' % exe, "command": '"%s" --link "%%1"' % exe}
        written = all(rows.get(k) == v for k, v in want.items()) and proto is not None and proto[0] == "" and proto[1] == winreg.REG_SZ
        there = os.path.isfile(exe)
        code2 = msiexec("/x", products()[0])[0] if products() else -1
        after = scheme_rows(SCHEME)
        left = scheme_tree(SCHEME)
        real2 = scheme_tree("deepnile")
        same = real0 == real1 == real2
        ok = before is None and code == 0 and there and written and code2 == 0 and after is None and not left and same
        report("IN26", ok, f"before the install the suite's scheme {'not there' if before is None else before}; msiexec {code}: HKCU\\{CLASSES}{SCHEME} holds the name {rows.get('name')!r}, "
               f"URL Protocol {'not there' if proto is None else 'there, %r of type %d' % (proto[0], proto[1])}, the icon {rows.get('icon') == want['icon']}, the command {rows.get('command')!r} "
               f"(as 137.4 writes it {rows.get('command') == want['command']}; the frame it names is there {there}); the removal {code2}: the key {'gone' if after is None and not left else sorted(left)}; "
               f"the real scheme's key ({'not on this computer' if not real0 else '%d keys of another install' % len(real0)}) the same through the install and the removal {same}")
    finally:
        remove_all()


TESTS = {"IN9": in9, "IN1": in1, "IN6": in6, "IN8": in8, "IN2": in2, "IN10": in10, "IN11": in11, "IN12": in12, "IN13": in13, "IN14": in14, "IN15": in15, "IN16": in16, "IN17": in17, "IN18": in18,
         "IN19": in19, "IN20": in20, "IN21": in21, "IN22": in22, "IN23": in23, "IN24": in24, "IN25": in25, "IN26": in26}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
