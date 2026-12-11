#!/usr/bin/env python3
"""The Linux package (docs/program-spec.md 90 and 91; rounds P79 and P80): the one file DeepNile-Setup-<version>-x86_64.run
as a user runs it, the frame as the installer and as the removal, in the cases of 90.9; and the update on Linux (91.6:
IL12-IL16), against test_update.py's test mirror (test keys outside the repository, the release tools' python-tuf on
PYTHONPATH); a release's set and its metadata in the file (98.9, round P98: IL18, its programs built with gcc); step 2's libcurl
and OpenSSL (100, round P99b: IL19); the icon theme's folder given the time now (90.3 as amended after P103c's RD1: IL20);
the invite link's desktop entry, written and removed, and its cache step (137.4: IL28); the scheme learned with no tool,
the one key in the user's own mimeapps.list, its refusals and the removal's three ends (137.4, round P145: IL29-IL34);
the licence texts in the program folder (round P145: in IL1's check of every install, and IL18 with a set).
Run by run_install_linux.sh, which builds
the files (0.1.0, then the same stage packed as 0.1.1 and 0.0.9), starts an Xvfb of its own and the frame suite's
window manager in it. Each case has a home of its own (a space and Arabic in its name, so every entry is quoted),
a runtime folder of its own and buses that are not there; the pages are driven through the frame's test hook
(--test only), as the frame suite drives them.

    bash tools/installer/test/run_install_linux.sh OUT [IL1 ...]
"""
import ctypes
import glob
import hashlib
import json
import os
import re
import select
import shutil
import signal
import stat
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
sys.path.insert(0, os.path.join(ROOT, "tools", "app", "test"))
from engtest import Chan, report, run, wait_for  # noqa: E402
from linuxpage import Hook, Page  # noqa: E402

PKG = os.environ["DN_PKG"]
OUT = os.environ["DN_OUT"]
XDISPLAY = os.environ["DN_X_DISPLAY"]
ICONS = os.path.join(ROOT, "tools", "app", "shell", "linux", "icons")
APP = "org.deepnile.DeepNile"
SIZES = (16, 22, 24, 32, 48, 64, 128, 256)
for k in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS"):
    os.environ.pop(k, None)


def setup_file(v):
    return os.path.join(PKG, f"DeepNile-Setup-{v}-x86_64.run")


def wait_js(page, expr, timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if page.evaluate(expr):
                return True
        except Exception:
            pass
        time.sleep(0.1)
    raise TimeoutError(expr)


def entry_str(s):
    """the desktop entry's string escapes as the installer writes them (install.inc's entry_str, program-spec 117.1)"""
    return s.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")


def exec_arg(p):
    """the desktop entry's Exec argument as the installer writes it (install.inc's exec_arg)"""
    q = p
    if any(c in ' \t\n\r"\'\\><~|&;$*?#()`' for c in p):
        q = '"' + "".join("\\" + c if c in '"`$\\' else c for c in p) + '"'
    return entry_str(q)


def entry_read(v):
    """a desktop entry's string value read back by the spec's escapes (the test's own reader, not the installer's)"""
    out, i = [], 0
    while i < len(v):
        if v[i] == "\\" and i + 1 < len(v):
            out.append({"s": " ", "n": "\n", "t": "\t", "r": "\r"}.get(v[i + 1], v[i + 1]))
            i += 2
        else:
            out.append(v[i])
            i += 1
    return "".join(out)


def exec_first(u):
    """the program an Exec line (its string escapes already read) starts: its first argument by the quoting rules"""
    if not u.startswith('"'):
        return u.split(" ")[0]
    out, i = [], 1
    while i < len(u):
        if u[i] == "\\" and i + 1 < len(u) and u[i + 1] in '"`$\\':
            out.append(u[i + 1])
            i += 2
        elif u[i] == '"':
            return "".join(out)
        else:
            out.append(u[i])
            i += 1
    return None


def gv_str(t):
    """GVariant's text for a string, as the setup writes gdbus's arguments (setup.cpp's gv_str)"""
    return "'" + "".join("\\" + c if c in "'\\" else c for c in t) + "'"


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def read(p, mode="r"):
    try:
        with open(p, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
            return f.read()
    except OSError:
        return None


def tmp_names():
    return {n for n in os.listdir("/tmp") if "deepnile" in n.lower()}


class Case:
    def __init__(self, name, home_name="home بيت"):
        self.name = name
        self.base = os.path.join(OUT, "cases", name)
        if os.path.isdir(self.base):
            self.stop_all()
            shutil.rmtree(self.base, ignore_errors=True)
        self.home = os.path.join(self.base, home_name)
        self.rt = os.path.join(self.base, "rt")
        self.logs = os.path.join(self.base, "logs")
        os.makedirs(self.home)
        os.makedirs(self.logs)
        os.makedirs(self.rt, mode=0o700)
        os.chmod(self.rt, 0o700)
        self.prog = os.path.join(self.home, ".local", "opt", "deepnile")
        self.opt = os.path.dirname(self.prog)
        self.data = os.path.join(self.home, ".local", "share", "DeepNile")
        self.entry = os.path.join(self.home, ".local", "share", "applications", APP + ".desktop")
        self.autostart = os.path.join(self.home, ".config", "autostart", "deepnile.desktop")
        self.n = 0
        self.tmp_before = tmp_names()
        self.extra_env = {}   # a case's own test switches in the environment (116.4's late writer)

    def icon(self, n):
        return os.path.join(self.home, ".local", "share", "icons", "hicolor", f"{n}x{n}", "apps", APP + ".png")

    def env(self):
        e = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        e.update(HOME=self.home, XDG_RUNTIME_DIR=self.rt, DISPLAY=XDISPLAY, GDK_BACKEND="x11", LANG="C.UTF-8", LC_ALL="C.UTF-8",
                 DBUS_SESSION_BUS_ADDRESS="unix:path=" + self.rt + "/no-session-bus",
                 DBUS_SYSTEM_BUS_ADDRESS="unix:path=" + self.rt + "/no-system-bus")
        e.update(self.extra_env)
        return {k: v for k, v in e.items() if v is not None}   # a case's None takes a name away (IL24's no display)

    # ---- the programs
    def pids_from(self, folder, name=None):
        out = []
        for d in os.listdir("/proc"):
            if not d.isdigit():
                continue
            try:
                exe = os.readlink(f"/proc/{d}/exe")
            except OSError:
                continue
            if exe.startswith(folder + "/") and (name is None or os.path.basename(exe).split(" ")[0] == name):
                out.append(int(d))
        return out

    def installed(self):
        return self.pids_from(self.prog)

    def stop_all(self):
        """every program of the case: the installed ones, the setup's and the removal's copies (the case's end)"""
        for sig, wait in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
            pids = self.pids_from(self.base)
            for p in pids:
                try:
                    os.kill(p, sig)
                except OSError:
                    pass
            if not wait_for(lambda: not self.pids_from(self.base), wait, 0.1):
                continue
            return

    def setup(self, version, *extra, path=None):
        """the one file as a user runs it, its standard output and error kept; returns the process"""
        self.n += 1
        out = open(os.path.join(self.logs, f"setup-{self.n}-{version}.txt"), "w", encoding="utf-8")
        p = subprocess.Popen([path or setup_file(version), "--test"] + list(extra), stdout=out, stderr=subprocess.STDOUT,
                             env=self.env(), cwd=self.home, start_new_session=True)
        out.close()
        p.kept = os.path.join(self.logs, f"setup-{self.n}-frame.log")
        return p

    def keep_logs(self, folder_glob, to):
        """a temporary frame's own log, copied while it is there (its folder goes with it)"""
        for f in glob.glob(os.path.join(self.rt, folder_glob, "data", "logs", "shell-*.log")):
            t = read(f)
            if t:
                with open(to, "w", encoding="utf-8") as o:
                    o.write(t)

    def wait_setup(self, p, timeout=120):
        t0 = time.time()
        while p.poll() is None and time.time() - t0 < timeout:
            self.keep_logs("DeepNile-setup-*", p.kept)
            time.sleep(0.1)
        if p.poll() is None:
            p.kill()
            p.wait(5)
        return p.returncode

    def setup_page(self, timeout=30):
        d = wait_for(lambda: glob.glob(os.path.join(self.rt, "DeepNile-setup-*", "data", "run", "shell-test.sock")), timeout, 0.1)
        if not d:
            raise TimeoutError("no setup frame's hook")
        h = Hook(os.path.dirname(os.path.dirname(d[0])))
        return h, Page(h, None)

    def shown(self, word=" SHOWN ", since=0, timeout=30):
        """the installed frame's own log (the case's data folder) says word after offset since"""
        def log():
            out = ""
            for f in sorted(glob.glob(os.path.join(self.data, "logs", "shell-*.log"))):
                out += read(f) or ""
            return out
        return wait_for(lambda: word in log()[since:], timeout, 0.1)

    def log_size(self):
        return sum(os.path.getsize(f) for f in glob.glob(os.path.join(self.data, "logs", "shell-*.log")))

    def install(self, version):
        """an install as IL1 does it, to start another case from: the file's exit code, the window shown"""
        since = self.log_size()
        p = self.setup(version)
        code = self.wait_setup(p)
        return code == 0 and bool(self.shown(since=since)) and bool(wait_for(lambda: self.installed(), 10, 0.1))

    def leftovers(self):
        """what the case left outside its home: setup or removal folders in its runtime folder, new names in /tmp"""
        left = [os.path.basename(x) for x in glob.glob(os.path.join(self.rt, "DeepNile-*"))]
        left += sorted(tmp_names() - self.tmp_before)
        return left

    def opt_names(self):
        return sorted(os.listdir(self.opt)) if os.path.isdir(self.opt) else []

    def program_files(self):
        out = {}
        for d, dirs, fs in os.walk(self.prog):
            for f in fs:
                p = os.path.join(d, f)
                out[os.path.relpath(p, self.prog)] = (sha(p), os.stat(p).st_mtime_ns)
        return out

    def end(self):
        self.stop_all()


def page_text(pg):
    return pg.evaluate("() => (document.getElementById('stage') || document.body).innerText")


# round P145 (E.14 (m)): the licence texts a Linux package carries, from tools/installer/licenses through
# stage_licenses.py: these always, and the second list only with the network's set (--set). P157c: bip39.txt ("all |
# always" in LICENSES.txt since 10 Dec, plan 12 step 4) was never added here (Windows' IN1 and IN17 failed on it in P156)
LIC_SRC = os.path.join(ROOT, "tools", "installer", "licenses")
LIC_LINUX = ["DeepNile.txt", "OFL-Cairo.txt", "OFL-JetBrainsMono.txt", "OFL-OpenSans.txt", "bip39.txt", "katex.txt", "monocypher.md"]
LIC_SET = ["blst.txt", "llama.cpp.txt", "llamafile-sgemm.txt", "lz4.txt", "zstd.txt"]


def licences_bad(folder, with_set):
    """'' when folder is a Linux package's licenses folder: exactly its texts and their list (none of Windows' alone),
    each a plain file 0644 with the source folder's bytes, the list naming each once; else what is wrong"""
    want = sorted(LIC_LINUX + (LIC_SET if with_set else []))
    if not os.path.isdir(folder) or os.path.islink(folder):
        return "no licenses folder"
    have = sorted(os.listdir(folder))
    if have != sorted(want + ["LICENSES.txt"]):
        return f"the licenses folder holds {have}"
    diff = [n for n in want if read(os.path.join(folder, n), "rb") != read(os.path.join(LIC_SRC, n), "rb")]
    modes = [n for n in have if os.path.islink(os.path.join(folder, n)) or stat.S_IMODE(os.stat(os.path.join(folder, n)).st_mode) != 0o644]
    listed = sorted(ln.split(" | ")[0] for ln in (read(os.path.join(folder, "LICENSES.txt")) or "").split("\n") if ln.strip() and not ln.startswith("#"))
    if diff or modes or listed != want:
        return f"the licenses folder: not the source's bytes {diff}, not 0644 {modes}, its list names {listed}"
    return ""


def installed_ok(c, version, with_set=False):
    """the program, its entries and icons, as 90.3 says, and its licence texts (P145); '' or what is wrong"""
    bad = []
    if not os.path.isdir(c.prog):
        return "no program folder"
    lic = licences_bad(os.path.join(c.prog, "licenses"), with_set)
    if lic:
        bad.append(lic)
    for f, mode in (("dn-shell", 0o755), ("dn-engine", 0o755), ("release.txt", 0o644), ("install.json", 0o644), ("ui/install/install.js", 0o644),
                    ("ui/main/index.html", 0o644), ("icons/deepnile-256.png", 0o644)):
        p = os.path.join(c.prog, f)
        if not os.path.isfile(p) or os.path.islink(p):
            bad.append(f"no {f}")
        elif stat.S_IMODE(os.stat(p).st_mode) != mode:
            bad.append(f"{f} is {oct(stat.S_IMODE(os.stat(p).st_mode))}")
    for d, dirs, fs in os.walk(c.prog):
        for x in dirs:
            if stat.S_IMODE(os.stat(os.path.join(d, x)).st_mode) != 0o755:
                bad.append(f"a folder not 0755: {x}")
    if read(os.path.join(c.prog, "release.txt")) != version:
        bad.append(f"release.txt {read(os.path.join(c.prog, 'release.txt'))!r}")
    try:
        rec = json.loads(read(os.path.join(c.prog, "install.json")) or "{}")
    except ValueError:
        rec = {}
    if rec.get("version") != version or rec.get("entry") != c.entry:
        bad.append(f"install.json {rec}")
    e = read(c.entry) or ""
    want = ["[Desktop Entry]", "Type=Application", "Name=DeepNile", "Exec=" + exec_arg(c.prog + "/dn-shell"), "Icon=" + entry_str(c.icon(256)),
            "StartupWMClass=" + APP, "Terminal=false", "X-DeepNile-Version=" + version]
    miss = [w for w in want if w not in e.split("\n")]
    if miss:
        bad.append(f"the entry lacks {miss}")
    for n in SIZES:
        if read(c.icon(n), "rb") != read(os.path.join(ICONS, f"deepnile-{n}.png"), "rb"):
            bad.append(f"icon {n}")
    a = read(c.autostart) or ""
    if "Exec=" + exec_arg(c.prog + "/dn-shell") + " --background" not in a.split("\n") or "NoDisplay=true" not in a.split("\n"):
        bad.append("the autostart entry")
    return "; ".join(bad)


def validate(path):
    """desktop-file-validate where the system has it (desktop-file-utils)"""
    v = shutil.which("desktop-file-validate")
    if not v:
        return True, "desktop-file-validate is not on this system"
    r = subprocess.run([v, path], capture_output=True, text=True)
    errs = [ln for ln in (r.stdout + r.stderr).splitlines() if "error" in ln.lower()]
    return r.returncode == 0 and not errs, "desktop-file-validate: " + ("no error" if not errs and r.returncode == 0 else " | ".join(errs)[:300])


# ---------------------------------------------------------------- 90.7's cases

def il1():
    """a fresh home: the file checks itself, the installer's page runs by itself, the program, its entries, its icons and
    its start at sign-in are written in the home alone (IL-I1), the installed program takes over (its window shown, the
    installer's window gone) and the setup's temporary folder is gone"""
    c = Case("IL1")
    try:
        p = c.setup("0.1.0")
        code = c.wait_setup(p)
        shown = bool(c.shown())
        running = wait_for(lambda: c.installed(), 10, 0.1)
        bad = installed_ok(c, "0.1.0")
        v_ok, v_said = validate(c.entry)
        names = sorted(os.listdir(c.base))
        left = c.leftovers()
        ok = code == 0 and shown and bool(running) and not bad and v_ok and names == ["home بيت", "logs", "rt"] and not left
        report("IL1", ok, f"the file's exit {code}; the installed frame shown {shown}, running from the folder {bool(running)}; "
               f"the program and its entries: {bad or 'as 90.3'}; {v_said}; the case's folder holds {names}; left behind {left or 'nothing'}")
    finally:
        c.end()


def remove_flow(c, identity, conversations):
    """Settings' button in the installed frame (its hook), then the removal's own window: its switches, its button, its
    answer; returns (info, listed, kept_in, removal log, its folder gone after Close, the installed frame stopped)"""
    h = Hook(c.data)
    pg = Page(h, None)
    try:
        wait_js(pg, "document.readyState === 'complete' && window.chrome && chrome.webview !== undefined")
        info = pg.evaluate("""() => new Promise(res => { chrome.webview.addEventListener('message', function f(ev) {
              if (ev.data && ev.data.shell === 'remove_info') { chrome.webview.removeEventListener('message', f); res(ev.data.installed); } });
              chrome.webview.postMessage({shell: 'remove_info'}); })""")
        pg.evaluate("() => { chrome.webview.postMessage({shell: 'remove_open'}); return true; }")
    finally:
        h.close()
    d = wait_for(lambda: glob.glob(os.path.join(c.rt, "DeepNile-remove-*", "data", "run", "shell-test.sock")), 30, 0.1)
    if not d:
        raise TimeoutError("no removal window")
    rh = Hook(os.path.dirname(os.path.dirname(d[0])))
    rp = Page(rh, None)
    kept_log = os.path.join(c.logs, "remove-frame.log")
    try:
        wait_js(rp, "!!document.getElementById('remove') && !!document.getElementById('o1')")
        rp.evaluate(f"() => {{ document.getElementById('o1').checked = {str(identity).lower()}; document.getElementById('o2').checked = {str(conversations).lower()}; return true; }}")
        rp.click("#remove")
        t0 = time.time()
        while time.time() - t0 < 60:
            c.keep_logs("DeepNile-remove-*", kept_log)
            try:
                if rp.evaluate("() => !!document.querySelector('.i-list') || !!document.getElementById('again')"):
                    break
            except Exception:
                pass
            time.sleep(0.1)
        c.keep_logs("DeepNile-remove-*", kept_log)
        listed = rp.evaluate("() => [...document.querySelectorAll('.i-list li')].map(e => e.textContent)")
        kept_in = rp.evaluate("() => { const e = document.querySelector('.i-path'); return e ? e.textContent : null; }")
        stopped = not c.installed()
        rp.click("#quit")
    finally:
        rh.close()
    gone = bool(wait_for(lambda: not glob.glob(os.path.join(c.rt, "DeepNile-remove-*")) and not c.pids_from(c.rt), 20, 0.1))
    return info, listed, kept_in, read(kept_log) or "", gone, stopped


def program_gone(c):
    left = [p for p in [c.prog, c.entry, c.autostart] + [c.icon(n) for n in SIZES] if os.path.lexists(p)]
    return left


def plant(c, sealed=False):
    """an owner's data as the engine keeps it: a key file (the plain form, 64 hex and a newline, or one naming a keyring
    item: DNK1S and its 32-hex id), the conversations' key and a conversation"""
    keys, hist = os.path.join(c.data, "keys"), os.path.join(c.data, "history")
    os.makedirs(keys, exist_ok=True)
    os.makedirs(hist, exist_ok=True)
    files = {os.path.join(keys, "history.key"): os.urandom(32).hex().encode() + b"\n",
             os.path.join(hist, "2026-12.dnh"): os.urandom(300)}
    if sealed:
        files[os.path.join(keys, "owner.key")] = b"DNK1S" + os.urandom(16).hex().encode() + b"\n"
    else:
        files[os.path.join(keys, "owner.key")] = os.urandom(32).hex().encode() + b"\n"
    for p, b in files.items():
        with open(p, "wb") as f:
            f.write(b)
    return files


def il2():
    """the removal from Settings with both of the owner's switches off: the installed program is stopped, the program,
    its shortcuts, icons and start at sign-in go; the identity and the conversations stay where they were, byte for
    byte (IL-I3); the removal's own window says so and names the folder; its temporary copy goes after its Close"""
    c = Case("IL2")
    try:
        if not c.install("0.1.0"):
            report("IL2", False, "the install it starts from failed")
            return
        files = plant(c)
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        left = program_gone(c)
        same = all(read(p, "rb") == b for p, b in files.items())
        ok = (info is True and stopped and not left and same and listed == ["The program", "Its shortcuts", "Its start when you sign in"]
              and kept_in == c.data and gone and "REMOVE removed: the program\n" in rlog)
        report("IL2", ok, f"Settings shows the removal {info}; the installed frame stopped {stopped}; left of the program {left or 'nothing'}; "
               f"the owner's files byte for byte {same}; the window lists {listed}, keeps in the data folder {kept_in == c.data}; "
               f"its copy gone after Close {gone}")
    finally:
        c.end()


def late_marks(path, word):
    """116.4's late writer's lines in its mark file that name a folder of WORD's (DeepNile-setup- or DeepNile-remove-),
    each with its time as seconds since the epoch"""
    import datetime
    out = []
    for ln in (read(path) or "").splitlines():
        m = re.match(r"late writer wrote (\S+) at (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3})Z$", ln)
        if m and word in m.group(1):
            t = datetime.datetime.strptime(m.group(2), "%Y-%m-%dT%H:%M:%S.%f").replace(tzinfo=datetime.timezone.utc).timestamp()
            out.append((m.group(1), t))
    return out


def il22():
    """116.4: the setup with the web view's late write (DN_TEST_LATE_WRITER, 1500 ms after the setup's frame ends): the
    setup program waits for the processes its frame left in its session, so the write comes before its exit, and its
    folder is gone at the exit and 3 s after; the installed frame it handed over to (a session of its own) runs on and
    holds nothing (TF-I2)"""
    c = Case("IL22")
    try:
        mark = os.path.join(c.logs, "late-mark.txt")
        c.extra_env = {"DN_TEST_LATE_WRITER": "1500", "DN_TEST_LATE_MARK": mark}
        p = c.setup("0.1.0")
        code = c.wait_setup(p)
        t_exit = time.time()
        at_exit = late_marks(mark, "/DeepNile-setup-")
        left_exit = c.leftovers()
        shown = bool(c.shown())
        running = bool(wait_for(lambda: c.installed(), 10, 0.1))
        time.sleep(3)
        later = late_marks(mark, "/DeepNile-setup-")
        left_after = c.leftovers()
        gap = round(t_exit - at_exit[0][1], 2) if at_exit else None
        ok = (code == 0 and len(at_exit) == 1 and gap is not None and 0 <= gap < 2.0 and not left_exit and not left_after
              and shown and running and len(later) == 1)
        report("IL22", ok, f"the file's exit {code}; the late write before the exit: {bool(at_exit)} (the exit {gap} s after it); "
               f"left at the exit {left_exit or 'nothing'}; 3 s after {left_after or 'nothing'}; the writer's lines {len(later)}; "
               f"the installed frame shown {shown}, running {running}")
    finally:
        c.end()


def il23():
    """116.4: the removal (switches off) with the web view's late write (DN_TEST_LATE_WRITER, 1500 ms, in the installed
    frame's environment and so in its copy's): after Close the copy's waiter waits for it, so the write is there and the
    copy's folder is gone, and still gone 3 s after"""
    c = Case("IL23")
    try:
        mark = os.path.join(c.logs, "late-mark.txt")
        c.extra_env = {"DN_TEST_LATE_WRITER": "1500", "DN_TEST_LATE_MARK": mark}
        if not c.install("0.1.0"):
            report("IL23", False, "the install it starts from failed")
            return
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        wrote = bool(wait_for(lambda: late_marks(mark, "/DeepNile-remove-"), 10, 0.1))
        time.sleep(3)
        marks = late_marks(mark, "/DeepNile-remove-")
        left = [os.path.basename(x) for x in glob.glob(os.path.join(c.rt, "DeepNile-remove-*"))]
        ok = info is True and stopped and gone and wrote and len(marks) == 1 and not left
        report("IL23", ok, f"Settings shows the removal {info}; the installed frame stopped {stopped}; the window lists {listed}; "
               f"its copy gone after Close {gone}; the late write {wrote} ({len(marks)} line); the copy's folder 3 s after: {left or 'gone'}")
    finally:
        c.end()


def il3():
    """the identity switch alone, its keys plain (no keyring item): the engine's own removal runs (0 items to clear), the
    keys folder goes, the conversations stay; the window says where they stay"""
    c = Case("IL3")
    try:
        if not c.install("0.1.0"):
            report("IL3", False, "the install it starts from failed")
            return
        files = plant(c)
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, True, False)
        hist = [p for p in files if "/history/" in p]
        ok = (not program_gone(c) and not os.path.exists(os.path.join(c.data, "keys")) and all(read(p, "rb") == files[p] for p in hist)
              and "Your identity on this computer" in listed and "Your conversations" not in listed and kept_in == c.data
              and "the engine's identity removal: 0 keyring items cleared\n" in rlog and gone)
        report("IL3", ok, f"the keys folder gone {not os.path.exists(os.path.join(c.data, 'keys'))}; the conversation kept {all(read(p, 'rb') == files[p] for p in hist)}; "
               f"the window lists {listed}; the engine said: {next((ln.split('removal: ', 1)[1] for ln in rlog.splitlines() if 'identity removal' in ln), 'nothing')}")
    finally:
        c.end()


def il4():
    """both switches, the identity's key in the system's keyring (DNK1S) and no keyring to clear it from (the case's bus
    is not there): the keys folder stays whole (90.5: a key whose item was not cleared is never removed alone), the
    conversations and their key go, and the window does not list the identity"""
    c = Case("IL4")
    try:
        if not c.install("0.1.0"):
            report("IL4", False, "the install it starts from failed")
            return
        files = plant(c, sealed=True)
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, True, True)
        owner = os.path.join(c.data, "keys", "owner.key")
        ok = (not program_gone(c) and read(owner, "rb") == files[owner] and not os.path.exists(os.path.join(c.data, "history"))
              and not os.path.exists(os.path.join(c.data, "keys", "history.key")) and "Your identity on this computer" not in listed
              and "Your conversations" in listed and kept_in == c.data and re.search(r"identity removal: 0 keyring items cleared; 1 not \(.*\)\n", rlog) is not None and gone)
        report("IL4", ok, f"the sealed key kept byte for byte {read(owner, 'rb') == files[owner]}; the conversations gone {not os.path.exists(os.path.join(c.data, 'history'))}, "
               f"their key gone {not os.path.exists(os.path.join(c.data, 'keys', 'history.key'))}; the window lists {listed}; the engine said: "
               f"{next((ln.split('removal: ', 1)[1] for ln in rlog.splitlines() if 'identity removal' in ln), 'nothing')[:160]}")
    finally:
        c.end()


def il5():
    """both switches, nothing in a keyring: the whole data folder goes, and the window lists both"""
    c = Case("IL5")
    try:
        if not c.install("0.1.0"):
            report("IL5", False, "the install it starts from failed")
            return
        plant(c)
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, True, True)
        ok = (not program_gone(c) and not os.path.exists(c.data) and "Your identity on this computer" in listed and "Your conversations" in listed
              and kept_in is None and gone)
        report("IL5", ok, f"the data folder gone {not os.path.exists(c.data)}; the window lists {listed}, names no folder {kept_in is None}; its copy gone {gone}")
    finally:
        c.end()


def il6():
    """an update over a running 0.1.0 whose owner turned off the start at sign-in: the running program is stopped, the
    new one takes over, the owner's switch (Hidden=true) and the data stay, nothing half-done is left in ~/.local/opt"""
    c = Case("IL6")
    try:
        if not c.install("0.1.0"):
            report("IL6", False, "the install it starts from failed")
            return
        old = c.installed()
        with open(c.autostart, "a", encoding="utf-8") as f:
            f.write("Hidden=true\n")
        mark = os.path.join(c.data, "owner-mark.bin")
        body = os.urandom(1000)
        with open(mark, "wb") as f:
            f.write(body)
        since = c.log_size()
        code = c.wait_setup(c.setup("0.1.1"))
        shown = bool(c.shown(since=since))
        new = wait_for(lambda: c.installed(), 10, 0.1)
        bad = installed_ok(c, "0.1.1")
        hidden = "Hidden=true" in (read(c.autostart) or "").split("\n")
        flog = read(os.path.join(c.logs, "setup-2-frame.log")) or ""
        ok = (code == 0 and shown and bool(new) and not set(old) & set(new or []) and not bad and hidden and read(mark, "rb") == body
              and c.opt_names() == ["deepnile"] and "installed 0.1.1 over 0.1.0" in flog and not c.leftovers())
        report("IL6", ok, f"the file's exit {code}; the old frame stopped and a new one shown {shown and not set(old) & set(new or [])}; "
               f"0.1.1 as 90.3: {bad or 'yes'}; Hidden=true kept {hidden}; the data byte for byte {read(mark, 'rb') == body}; ~/.local/opt holds {c.opt_names()}; "
               f"the installer said 'over 0.1.0' {'installed 0.1.1 over 0.1.0' in flog}")
    finally:
        c.end()


def il7():
    """an older file (0.0.9) where 0.1.1 is installed and running: nothing is changed (9f); its window says so; its Open
    brings the running program forward (the second start's way) and the installer's window goes"""
    c = Case("IL7")
    try:
        if not c.install("0.1.1"):
            report("IL7", False, "the install it starts from failed")
            return
        before = c.program_files()
        entry = read(c.entry, "rb")
        since = c.log_size()
        p = c.setup("0.0.9")
        h, pg = c.setup_page()
        try:
            wait_js(pg, "!!document.getElementById('open')")
            text = page_text(pg)
            pg.click("#open")
        finally:
            h.close()
        code = c.wait_setup(p)
        second = bool(c.shown(" SECOND ", since=since))
        same = c.program_files() == before and read(c.entry, "rb") == entry
        ok = ("A newer DeepNile is already on this computer" in text and "installs 0.0.9" in text and "has 0.1.1" in text and same
              and code == 0 and second and not c.leftovers())
        report("IL7", ok, f"the window: {text.splitlines()[0] if text else ''!r}, names both versions {'0.0.9' in text and '0.1.1' in text}; "
               f"nothing changed (every file and its time, the entry) {same}; Open: the running window brought forward {second}, the file's exit {code}")
    finally:
        c.end()


def il8():
    """a file cut short, and a file with one byte changed: the setup stops before it writes anything (exit 2), and says
    so in words a user can act on"""
    c = Case("IL8")
    try:
        whole = read(setup_file("0.1.0"), "rb")
        cut = os.path.join(c.base, "cut.run")
        bad = os.path.join(c.base, "changed.run")
        with open(cut, "wb") as f:
            f.write(whole[:len(whole) - 100000])
        b = bytearray(whole)
        b[len(whole) - 200000] ^= 0x01
        with open(bad, "wb") as f:
            f.write(bytes(b))
        os.chmod(cut, 0o755)
        os.chmod(bad, 0o755)
        codes, said = [], []
        for path in (cut, bad):
            p = c.setup("0.1.0", path=path)
            codes.append(c.wait_setup(p, 30))
            said.append(read(os.path.join(c.logs, f"setup-{c.n}-0.1.0.txt")) or "")
        words = all("This DeepNile setup file is incomplete or damaged. Download it again." in s for s in said)
        nothing = not os.path.exists(os.path.join(c.home, ".local")) and not c.leftovers()
        ok = codes == [2, 2] and words and nothing
        report("IL8", ok, f"cut short and one byte changed: exits {codes}; the words {words}; nothing written {nothing}")
    finally:
        c.end()


def il9():
    """no WebKitGTK 6.0 (the libraries step 2 opens named as a system without them would lack them): exit 3, the words
    name this system's own command; a test switch without --test is refused before anything (exit 1)"""
    c = Case("IL9")
    try:
        p = c.setup("0.1.0", "--setup-test-libs", "libgtk-4.so.1,libwebkitgtk-6.0-not-here.so.4")
        code = c.wait_setup(p, 30)
        said = read(os.path.join(c.logs, f"setup-{c.n}-0.1.0.txt")) or ""
        osr = read("/etc/os-release") or ""
        ids = " ".join(ln.split("=", 1)[1].strip('"') for ln in osr.splitlines() if ln.startswith(("ID=", "ID_LIKE=")))
        want = ("sudo dnf install webkitgtk6.0" if "fedora" in ids.split() else "sudo pacman -S webkitgtk-6.0" if "arch" in ids.split()
                else "sudo apt install libwebkitgtk-6.0-4")
        r = subprocess.run([setup_file("0.1.0"), "--setup-test-libs", "x"], capture_output=True, text=True, env=c.env(), timeout=30)
        nothing = not os.path.exists(os.path.join(c.home, ".local")) and not c.leftovers()
        ok = code == 3 and "DeepNile needs GTK 4 and WebKitGTK 6.0" in said and want in said and r.returncode == 1 and "a test switch needs --test" in r.stderr and nothing
        report("IL9", ok, f"exit {code}; names {want!r} {want in said}; a test switch without --test: exit {r.returncode}; nothing written {nothing}")
    finally:
        c.end()


def il19():
    """step 2's libcurl and OpenSSL (program-spec 100, round P99b): any one of a '|' list will do (the first entry's
    second name is there, so the message names the next entry alone); libcurl missing, then neither libcrypto: exit 3,
    "DeepNile needs libcurl and OpenSSL", the names as said and this system's own command; nothing written"""
    c = Case("IL19")
    try:
        osr = read("/etc/os-release") or ""
        ids = " ".join(ln.split("=", 1)[1].strip('"') for ln in osr.splitlines() if ln.startswith(("ID=", "ID_LIKE="))).split()
        want = ("sudo dnf install curl" if "fedora" in ids else "sudo pacman -S curl" if "arch" in ids
                else "sudo apt install curl")
        runs = [("libdn-not-here.so.9|libc.so.6,libcurl-not-here.so.4", "(libcurl-not-here.so.4)"),
                ("libgtk-4.so.1,libcrypto-not-here.so.4|libcrypto-not-here.so.3", "(libcrypto-not-here.so.4 or libcrypto-not-here.so.3)")]
        out = []
        for libs, names in runs:
            p = c.setup("0.1.0", "--setup-test-libs", libs)
            code = c.wait_setup(p, 30)
            said = read(os.path.join(c.logs, f"setup-{c.n}-0.1.0.txt")) or ""
            out.append((code, "DeepNile needs libcurl and OpenSSL, which this system does not have " + names + ". Install them with: " + want
                        + ". Then run this file again." in said))
        nothing = not os.path.exists(os.path.join(c.home, ".local")) and not c.leftovers()
        ok = out == [(3, True), (3, True)] and nothing
        report("IL19", ok, f"libcurl missing, then neither libcrypto: (exit, the words with {want!r}) {out}; nothing written {nothing}")
    finally:
        c.end()


def il10():
    """a setup that ended between its renames is mended by the next (90.6): the old folder left as deepnile.old-N with
    no deepnile is put back and updated over; a half-written deepnile.new-N goes; then, with deepnile in place, an old
    folder left beside it goes too"""
    c = Case("IL10")
    try:
        if not c.install("0.1.0"):
            report("IL10", False, "the install it starts from failed")
            return
        c.stop_all()
        os.rename(c.prog, os.path.join(c.opt, "deepnile.old-4242"))
        os.makedirs(os.path.join(c.opt, "deepnile.new-4242", "ui"))
        with open(os.path.join(c.opt, "deepnile.new-4242", "dn-shell"), "wb") as f:
            f.write(b"half")
        code1 = c.wait_setup(c.setup("0.1.1"))
        flog = read(os.path.join(c.logs, f"setup-{c.n}-frame.log")) or ""
        a_ok = (code1 == 0 and c.opt_names() == ["deepnile"] and "the program folder put back from an earlier setup's" in flog
                and "a half-written folder of an earlier setup removed" in flog and "installed 0.1.1 over 0.1.0" in flog and not installed_ok(c, "0.1.1"))
        c.stop_all()
        shutil.copytree(c.prog, os.path.join(c.opt, "deepnile.old-4343"))
        code2 = c.wait_setup(c.setup("0.1.1"))
        flog2 = read(os.path.join(c.logs, f"setup-{c.n}-frame.log")) or ""
        b_ok = code2 == 0 and c.opt_names() == ["deepnile"] and "an earlier setup's old folder removed" in flog2 and not installed_ok(c, "0.1.1")
        report("IL10", a_ok and b_ok, f"the old folder alone: put back, updated over, the half-written one gone {a_ok} (exit {code1}); "
               f"an old folder beside the program: removed {b_ok} (exit {code2}); ~/.local/opt holds {c.opt_names()}")
    finally:
        c.end()


def il11():
    """a disk too small (the frame told the free room is 10 MB): its window names how much more is needed, nothing is
    written in the home's program places, not even ~/.local/opt (9f); its Close ends the setup"""
    c = Case("IL11")
    try:
        p = c.setup("0.1.0", "--setup-test-free-mb", "10")
        h, pg = c.setup_page()
        try:
            wait_js(pg, "!!document.getElementById('again')")
            text = page_text(pg)
            pg.click("#quit")
        finally:
            h.close()
        code = c.wait_setup(p, 30)
        nothing = not os.path.exists(os.path.join(c.home, ".local", "opt")) and not os.path.exists(c.entry) and not os.path.exists(c.autostart)
        m = re.search(r"needs (\d+) MB more", text)
        ok = "DeepNile couldn't be installed" in text and m is not None and 40 <= int(m.group(1)) <= 60 and nothing and code == 0 and not c.leftovers()
        report("IL11", ok, f"the window: {' / '.join(text.splitlines()[:2])!r}; nothing written {nothing}; the file's exit after Close {code}")
    finally:
        c.end()


# ---------------------------------------------------------------- 91.6's cases: updates on Linux (round P80)

RUN = "-x86_64.run"


def store_runs(c):
    d = os.path.join(c.data, "updates", "store")
    return sorted(n for n in os.listdir(d) if n.endswith(RUN)) if os.path.isdir(d) else []


def installed_json(c):
    try:
        return json.loads(read(os.path.join(c.data, "updates", "installed.json")) or "{}")
    except ValueError:
        return {}


def flog(data):
    """a data folder's frame logs, the runners' lines among them"""
    return "".join(read(f) or "" for f in sorted(glob.glob(os.path.join(data, "logs", "shell-*.log"))))


def upd_lines(data):
    return [ln.split(" ", 2)[2] for ln in flog(data).splitlines() if " UPDATE " in ln]


def mirror():
    """test_update.py's test mirror: test keys in a temporary folder outside the repository, served on the loopback"""
    import test_update as TU
    return TU.Repo()


def chan_of(data, timeout=60, want_version=None):
    """the engine of a data folder, through its channel (the hello with its token), once it is up (at a version)"""
    from engtest import Chan
    t0 = time.time()
    while time.time() - t0 < timeout:
        ch = None
        try:
            ch = Chan((read(os.path.join(data, "run", "channel")) or "").strip(), timeout=2)
            if ch.hello((read(os.path.join(data, "run", "token")) or "").strip()).get("ok"):
                if want_version is None or ch.call("update.get")["r"]["current"] == want_version:
                    return ch
            ch.close()
        except Exception:
            if ch:
                try:
                    ch.close()
                except Exception:
                    pass
        time.sleep(1)
    return None


def first_done(ch):
    docs = ch.call("legal.get")["r"]["docs"]
    ch.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    ch.call("first.measure")
    ch.call("first.finish")


def runner_json(c, rollback, timeout=180):
    p = os.path.join(c.data, "updates", "runner.json")
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            j = json.loads(read(p) or "")
            if j.get("rollback") == rollback:
                return j
        except ValueError:
            pass
        time.sleep(0.5)
    return None


def state_until(ch, want, timeout=120):
    t0, g = time.time(), {}
    while time.time() - t0 < timeout:
        g = ch.call("update.get")["r"]
        if g["state"] in want:
            return g
        time.sleep(1)
    return g


def runner_copies(c):
    return sorted(os.path.basename(x) for x in glob.glob(os.path.join(c.rt, "DeepNile-update-*")))


def eargs(r, fail=False):
    return "--test --time-scale 0.01 --update-mirror %s --update-root %s%s" % (r.url, r.root, " --update-fail-selftest" if fail else "")


def bg_frame(c, prog, *extra):
    """a frame in the background as the start at sign-in starts it, with the case's environment"""
    return subprocess.Popen([prog + "/dn-shell", "--background", "--test"] + list(extra), env=c.env(), cwd=prog,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def il12():
    """91.2, the kept file: after an install the engine's store holds the setup file's bytes under their SHA-256 (0600,
    the data folder 0700) and installed.json names it and 0.1.0 (UL-I1); an install of 0.1.1 over it keeps 0.1.1's and
    removes 0.1.0's; the same file run again is not copied again"""
    c = Case("IL12")
    try:
        if not c.install("0.1.0"):
            report("IL12", False, "the install it starts from failed")
            return
        s0, s1 = sha(setup_file("0.1.0")), sha(setup_file("0.1.1"))
        k0 = os.path.realpath(os.path.join(c.data, "updates", "store", s0 + RUN))
        k1 = os.path.realpath(os.path.join(c.data, "updates", "store", s1 + RUN))
        j0 = installed_json(c)
        a_ok = (store_runs(c) == [s0 + RUN] and read(k0, "rb") == read(setup_file("0.1.0"), "rb") and stat.S_IMODE(os.stat(k0).st_mode) == 0o600
                and stat.S_IMODE(os.stat(c.data).st_mode) == 0o700 and j0 == {"version": "0.1.0", "msi": k0})
        code1 = c.wait_setup(c.setup("0.1.1"))
        flog1 = read(os.path.join(c.logs, f"setup-{c.n}-frame.log")) or ""
        j1 = installed_json(c)
        b_ok = (code1 == 0 and store_runs(c) == [s1 + RUN] and read(k1, "rb") == read(setup_file("0.1.1"), "rb") and j1 == {"version": "0.1.1", "msi": k1}
                and "the copy an earlier install kept was removed" in flog1)
        m1 = os.stat(k1).st_mtime_ns if os.path.exists(k1) else None
        code2 = c.wait_setup(c.setup("0.1.1"))
        flog2 = read(os.path.join(c.logs, f"setup-{c.n}-frame.log")) or ""
        c_ok = code2 == 0 and m1 is not None and os.stat(k1).st_mtime_ns == m1 and "the setup file is kept already" in flog2 and store_runs(c) == [s1 + RUN]
        report("IL12", a_ok and b_ok and c_ok, f"0.1.0 installed: its file kept (0600, the data folder 0700) and named {a_ok}; 0.1.1 over it: 0.1.1's kept, "
               f"0.1.0's removed {b_ok} (exit {code1}); 0.1.1 again: not copied again {c_ok} (exit {code2}); the store holds {store_runs(c)}")
    finally:
        c.end()


def update_case(name, fail):
    """42.4b on Linux (91.3, 91.4): 0.1.0 installed (its file kept by the setup), the mirror serving 0.1.1's file; the
    installed frame in the background (calm at once) starts its engine with the test's switches, asks update.apply, and
    its runner installs 0.1.1. Returns what happened at each step."""
    c = Case(name)
    r, out = None, {}
    try:
        if not c.install("0.1.0"):
            out["install"] = False
            return out
        c.stop_all()
        r = mirror()
        r.release(80, logged=True, path="linux/DeepNile-0.1.1-x86_64.run", payload=setup_file("0.1.1"))
        bg_frame(c, c.prog, "--update-calm-s", "0", "--engine-args", eargs(r, fail))
        ch = chan_of(c.data)
        if not ch:
            out["chan"] = None
            return out
        first_done(ch)
        out["checked"] = ch.call("update.check", timeout=60)["r"]["state"]
        ch.close()
        j = runner_json(c, False)
        out["runner"] = j and j.get("code")
        out["version_after"] = read(os.path.join(c.prog, "release.txt"))
        if not fail:
            ch = chan_of(c.data, 90, "0.1.1")
            out["trying"] = ch and ch.call("update.get")["r"]["state"]
            out["final"] = ch and state_until(ch, ("CURRENT",))["state"]
            ij = installed_json(c)
            out["installed_json"] = ij.get("version")
            out["store"] = store_runs(c) == [os.path.basename(ij.get("msi") or "x")] and os.path.basename(ij.get("msi") or "x") == sha(setup_file("0.1.1")) + RUN
            out["as_installed"] = installed_ok(c, "0.1.1") or "yes"
            if ch:
                ch.close()
        else:
            j2 = runner_json(c, True, 240)
            out["rollback_runner"] = j2 and j2.get("code")
            out["version_back"] = read(os.path.join(c.prog, "release.txt"))
            ch = chan_of(c.data, 90, "0.1.0")
            g = ch and state_until(ch, ("ROLLED_BACK",), 60)
            out["final"] = g and g["state"]
            out["report"] = ch and [x["kind"] for x in ch.call("reports.get")["r"]["queued"]]
            out["installed_json"] = installed_json(c).get("version")
            out["as_installed"] = installed_ok(c, "0.1.0") or "yes"
            if ch:
                ch.close()
        wait_for(lambda: not runner_copies(c), 15, 0.2)
        out["copies_left"] = runner_copies(c)
        out["log"] = upd_lines(c.data)
        return out
    finally:
        c.end()
        if r:
            r.close()


def il13():
    """UP14 on Linux: 0.1.0 installed, 0.1.1 found and staged, applied by the installed frame's runner at a calm moment
    (runner.json code 0), TRYING, then CURRENT after its hour (the test's scale), installed.json naming 0.1.1 and the store
    holding its file alone, the program as 90.3 says, no runner copy left"""
    o = update_case("IL13", False)
    ok = (o.get("checked") == "STAGED" and o.get("runner") == 0 and o.get("version_after") == "0.1.1" and o.get("trying") in ("TRYING", "CURRENT")
          and o.get("final") == "CURRENT" and o.get("installed_json") == "0.1.1" and o.get("store") is True and o.get("as_installed") == "yes"
          and o.get("copies_left") == [])
    report("IL13", ok, str(o))


def il14():
    """UP15 on Linux: 0.1.1's selftest failing: ROLLING_BACK, the runner puts 0.1.0's kept file back (runner.json rollback,
    code 0), the engine at 0.1.0 says ROLLED_BACK and has queued update.rolled_back; installed.json still names 0.1.0"""
    o = update_case("IL14", True)
    ok = (o.get("checked") == "STAGED" and o.get("runner") == 0 and o.get("version_after") == "0.1.1" and o.get("rollback_runner") == 0
          and o.get("version_back") == "0.1.0" and o.get("final") == "ROLLED_BACK" and "update.rolled_back" in (o.get("report") or [])
          and o.get("installed_json") == "0.1.0" and o.get("as_installed") == "yes" and o.get("copies_left") == [])
    report("IL14", ok, str(o))


def il15():
    """UL-I2 and UP27 on Linux: a frame not run from the program folder asks nothing (the engine stays STAGED, its
    Restart to update says it is not installed, no runner copy is made); a runner given no file writes runner.json with
    1605, starts the installed program again (in the background) and leaves no copy"""
    c = Case("IL15")
    r = None
    try:
        prog2 = os.path.join(c.base, "elsewhere", "deepnile")
        shutil.copytree(os.path.join(PKG, "stage", "program"), prog2)
        data2 = os.path.join(c.base, "data2")
        r = mirror()
        r.release(81, logged=True, path="linux/DeepNile-0.1.1-x86_64.run", payload=setup_file("0.1.1"))
        bg_frame(c, prog2, "--data", data2, "--update-calm-s", "0", "--engine-args", eargs(r))
        ch = chan_of(data2)
        checked = None
        if ch:
            first_done(ch)
            checked = ch.call("update.check", timeout=60)["r"]["state"]
            ch.close()
        time.sleep(6)   # three of the frame's polls (2 s in a test): an installed frame would have asked by now
        h = Hook(data2)
        pg = Page(h, None)
        try:
            wait_js(pg, "document.readyState === 'complete' && window.chrome && chrome.webview !== undefined")
            pg.evaluate("() => { chrome.webview.postMessage({shell: 'update_now'}); return true; }")   # Settings' Restart to update
        finally:
            h.close()
        said = bool(wait_for(lambda: "this program is not installed" in flog(data2), 20, 0.2))
        time.sleep(2)
        try:
            st = json.loads(read(os.path.join(data2, "updates", "state.json")) or "{}")
        except ValueError:
            st = {}
        log2 = flog(data2)
        asked = "the owner asked to restart to update" in log2
        a_ok = checked == "STAGED" and st.get("state") == "STAGED" and asked and said and "update.apply asked" not in log2 and not runner_copies(c)
        a_said = f"a frame not installed: checked {checked}, the engine after {st.get('state')}, the owner's restart heard {asked}, said not installed {said}, " \
                 f"asked nothing {'update.apply asked' not in log2}, runner copies {runner_copies(c)}"
        c.stop_all()
        if not c.install("0.1.0"):
            report("IL15", False, a_said + "; the install for the runner's half failed")
            return
        c.stop_all()
        cp = os.path.join(c.rt, "DeepNile-update-0e0e0e")
        os.makedirs(cp)
        shutil.copy2(os.path.join(c.prog, "dn-shell"), os.path.join(cp, "dn-shell"))
        res = subprocess.run([os.path.join(cp, "dn-shell"), "--update-run", "--update-to", "0.1.1", "--data", c.data, "--test"],
                             env=c.env(), cwd=cp, capture_output=True, timeout=60)
        try:
            j = json.loads(read(os.path.join(c.data, "updates", "runner.json")) or "{}")
        except ValueError:
            j = {}
        log = flog(c.data)
        unusable = "the runner was given a plan it can't use (no file): nothing installed" in log
        again = "the installed program started again" in log
        started = bool(wait_for(lambda: c.installed(), 15, 0.1))
        b_ok = (res.returncode == 1 and j.get("code") == 1605 and j.get("to") == "0.1.1" and j.get("rollback") is False and unusable and again and started
                and not os.path.isdir(cp))
        report("IL15", a_ok and b_ok, a_said + f"; a runner with no file: exit {res.returncode}, runner.json {j}, the line {unusable}, started again {again} "
               f"(running {started}), its folder left {os.path.isdir(cp)}")
    finally:
        c.end()
        if r:
            r.close()


def il16():
    """UP26 on Linux (91.3): at a frame's start, in its runtime folder, a runner's copy 20 minutes old is removed, an old
    removal's copy whose program still runs is kept, a new runner's copy is kept; the frame's log says 1 removed, 1 still
    in use"""
    c = Case("IL16")
    busy_p = None
    try:
        old, busy, new = (os.path.join(c.rt, n) for n in ("DeepNile-update-a1a1a1", "DeepNile-remove-b2b2b2", "DeepNile-update-c3c3c3"))
        for d in (old, busy, new):
            os.makedirs(d)
        with open(os.path.join(old, "dn-shell"), "wb") as f:
            f.write(b"an old runner's copy")
        with open(os.path.join(new, "dn-shell"), "wb") as f:
            f.write(b"a new runner's copy")
        shutil.copy2(shutil.which("sleep"), os.path.join(busy, "dn-shell"))
        busy_p = subprocess.Popen([os.path.join(busy, "dn-shell"), "120"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        wait_for(lambda: c.pids_from(busy), 5, 0.05)
        then = time.time() - 1200
        for d in (old, busy):
            os.utime(d, (then, then))
        prog2 = os.path.join(c.base, "elsewhere", "deepnile")
        shutil.copytree(os.path.join(PKG, "stage", "program"), prog2)
        data2 = os.path.join(c.base, "data2")
        bg_frame(c, prog2, "--data", data2)
        said = wait_for(lambda: next((ln for ln in flog(data2).splitlines() if "the temporary copies left before:" in ln), None), 20, 0.2)
        ok = (bool(said) and said.endswith("1 removed, 1 still in use") and not os.path.exists(old) and os.path.isdir(busy) and os.path.isdir(new)
              and busy_p.poll() is None)
        report("IL16", ok, f"the frame's line: {said.split(' ', 2)[2] if said else None!r}; the old copy gone {not os.path.exists(old)}; "
               f"the running one kept {os.path.isdir(busy)}; the new one kept {os.path.isdir(new)}")
    finally:
        if busy_p:
            busy_p.kill()
            busy_p.wait(5)
        c.end()


def il17():
    """91.7 (round P81): a refusal is not asked again at once: the installed frame of an engine whose staged update waits
    its day (apply_after, after an update that did not take) asks update.apply, is refused, and asks again only after its
    wait (5 s in a test, calm 0): 2 to 4 refusals in the 17 s after the first, where one a second would be about 17;
    nothing applied, no runner copy"""
    c = Case("IL17")
    r, out = None, {}
    try:
        if not c.install("0.1.0"):
            report("IL17", False, "the install it starts from failed")
            return
        c.stop_all()
        r = mirror()   # nothing released on it: the engine reaches nothing else
        os.makedirs(os.path.join(c.data, "updates"), exist_ok=True)
        with open(os.path.join(c.data, "updates", "state.json"), "w", encoding="utf-8") as f:
            json.dump({"state": "STAGED", "why": "apply_failed", "from": "0.1.0", "to": "0.1.1", "available": {"version": "0.1.1"},
                       "apply_after": time.time() + 86400}, f)
        bg_frame(c, c.prog, "--update-calm-s", "0", "--engine-args", "--test --update-mirror %s --update-root %s" % (r.url, r.root))
        t0 = time.time()
        wait_for(lambda: "update.apply: not_ready" in flog(c.data), 60, 0.25)
        out["first_after_s"] = round(time.time() - t0, 1)
        time.sleep(17)
        out["refusals"] = flog(c.data).count("update.apply: not_ready")   # the engine's refusal: not_ready, its d.why apply_after
        out["named"] = "update.apply: not_ready (apply_after)" in flog(c.data)
        try:
            out["state"] = json.loads(read(os.path.join(c.data, "updates", "state.json")) or "{}").get("state")
        except ValueError:
            out["state"] = None
        out["copies"] = runner_copies(c)
        ok = 2 <= out["refusals"] <= 4 and out["named"] is True and out["state"] == "STAGED" and out["copies"] == []
        report("IL17", ok, str(out))
    finally:
        c.end()
        if r:
            r.close()


# ---------------------------------------------------------------- 98.9's IL18 (round P98): a release's set in the .run

def gcc(*args):
    r = subprocess.run(["gcc"] + list(args), capture_output=True, text=True)
    assert r.returncode == 0, "gcc %s: %s" % (" ".join(args), (r.stdout + r.stderr)[-400:])


def set_run(w):
    """IL18's file: a set built with gcc under P97's rules (libggml-base.so; mt-block linked to it with RUNPATH $ORIGIN;
    mt-node a real program that runs the engine suite's fake_node.py), the release profile at 0.1.0 with mt-node's argv
    the fake's, the three data files, FILES.txt beside the set, and the metadata signed by test_update.py's test keys
    (a temporary folder outside the repository: root.json v1, targets v1 naming the set's files as bin/linux-x86_64/0.1.0/,
    snapshot, timestamp). The .run is made as build.sh's --set makes it: stage_net.py into a copy of the stage's
    program/, then pack.py. Returns (the .run, the set, FILES.txt, the metadata folder, the marks folder, the repo)"""
    import test_update as TU
    from engtest import bin_targets
    src, S, MD, marks = (os.path.join(w, x) for x in ("src", "set", "meta", "marks"))
    for d in (src, S, MD, marks):
        os.makedirs(d)
    with open(os.path.join(src, "lib.c"), "w") as f:
        f.write("int ggml_base_test(void) { return 42; }\n")
    with open(os.path.join(src, "block.c"), "w") as f:
        f.write("extern int ggml_base_test(void);\nint main(void) { return ggml_base_test() == 42 ? 0 : 1; }\n")
    with open(os.path.join(src, "node.c"), "w") as f:   # the words are fake_node.py's (the profile's argv): this Python runs them
        f.write("#include <stdio.h>\n#include <unistd.h>\n#define PY %s\n"
                "int main(int argc, char ** argv) { (void) argc; argv[0] = (char *) PY; execv(PY, argv); perror(PY); return 127; }\n"
                % json.dumps(os.path.realpath(sys.executable)))
    gcc("-shared", "-fPIC", "-Wl,-soname,libggml-base.so", "-o", os.path.join(S, "libggml-base.so"), os.path.join(src, "lib.c"))
    gcc("-o", os.path.join(S, "mt-block"), os.path.join(src, "block.c"), "-L" + S, "-lggml-base", "-Wl,-rpath,$ORIGIN")
    gcc("-o", os.path.join(S, "mt-node"), os.path.join(src, "node.c"))
    p = json.load(open(os.path.join(ROOT, "tools", "release", "profile.json"), encoding="utf-8"))
    p["release"] = "0.1.0"
    for ch in p["children"]:
        if ch["role"] == "node":
            ch["argv"] = [os.path.join(ROOT, "tools", "engine", "test", "fake_node.py"), "normal", marks, ch["version"]]
    with open(os.path.join(S, "profile.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False)
    for n, b in (("exam-share.txt", b"150:50:50:5000:2000\n"), ("beacon.json", b'{"beacon": "a test"}\n'), ("decoy-seed.txt", b"a test decoy seed\n")):
        with open(os.path.join(S, n), "wb") as f:
            f.write(b)
    files = os.path.join(w, "FILES.txt")
    with open(files, "w", encoding="utf-8") as f:
        f.write("# IL18's set (program-spec 98.9)\n")
        for n in ("mt-block", "libggml-base.so", "exam-share.txt", "beacon.json", "decoy-seed.txt"):
            f.write("%s %d %s IL18\n" % (n, os.path.getsize(os.path.join(S, n)), sha(os.path.join(S, n))))
    R = TU.Repo()
    shutil.copyfile(R.root, os.path.join(MD, "root.json"))
    t, s, ts = (os.path.join(MD, x) for x in ("targets.json", "snapshot.json", "timestamp.json"))
    bin_targets(t, S, "0.1.0", "linux-x86_64", version=1)
    R.rel("sign", "--file", t, "--key", R.kp("targets"))
    R.rel("snapshot", "--targets", t, "--out", s, "--version", "1"); R.rel("sign", "--file", s, "--key", R.kp("snapshot"))
    R.rel("timestamp", "--snapshot", s, "--out", ts, "--version", "1", "--days", "7"); R.rel("sign", "--file", ts, "--key", R.kp("timestamp"))
    stage = os.path.join(w, "stage")
    shutil.copytree(os.path.join(PKG, "stage"), stage)
    log = os.path.join(w, "stage.txt")
    with open(log, "w", encoding="utf-8") as o:
        # P145: with a set the licences folder holds the texts of what the network's programs are built on too; the copied
        # stage's folder is a package's without one, so it is made again here as build.sh --set makes it
        shutil.rmtree(os.path.join(stage, "program", "licenses"))
        lc = subprocess.run(["python3", os.path.join(ROOT, "tools", "installer", "stage_licenses.py"), "--system", "linux", "--with-set",
                             "--out", os.path.join(stage, "program", "licenses")], stdout=o, stderr=subprocess.STDOUT)
        assert lc.returncode == 0, "the licence texts were not staged: " + (read(log) or "")[-400:]
        a = subprocess.run(["python3", os.path.join(ROOT, "tools", "installer", "stage_net.py"), "--form", "linux-x86_64", "--version", "0.1.0",
                            "--set", S, "--set-files", files, "--metadata", MD, "--out", os.path.join(stage, "program")], stdout=o, stderr=subprocess.STDOUT)
        run_file = os.path.join(w, "DeepNile-Setup-0.1.0-x86_64.run")
        b = subprocess.run(["python3", os.path.join(ROOT, "tools", "installer", "linux", "pack.py"), os.path.join(PKG, "dn-setup"), stage, "0.1.0", run_file],
                           stdout=o, stderr=subprocess.STDOUT) if a.returncode == 0 else None
    assert a.returncode == 0 and b is not None and b.returncode == 0, "the stage or the pack failed: " + (read(log) or "")[-600:]
    return run_file, S, files, MD, marks, R


def il18():
    """98.9 (round P98): build.sh's --set refused without --set-files and an unknown word refused, before anything is built;
    a .run carrying a release's set (gcc's ELF files, LD by $ORIGIN) and its metadata signed by test keys installs the set
    and the metadata in the program folder byte for byte (mt-node and mt-block 0755, the rest 0644, FILES.txt not there),
    and the installed engine (started by the test with the installed profile, as IM10 starts the Mac's: the frame starts
    it only at its page's request or at sign-in), offline, takes its first trust from the shipped root.json and finds its
    check ok with every set file hashed, its profile signed, and mt-node up from the installed profile (90.8's first point)"""
    w = os.path.join(OUT, "il18")
    shutil.rmtree(w, ignore_errors=True)
    os.makedirs(w)
    out, R, c, e = {}, None, None, None
    try:
        b1 = subprocess.run(["bash", os.path.join(ROOT, "tools", "installer", "linux", "build.sh"), os.path.join(w, "b"), "0.1.0", "--set", w],
                            capture_output=True, text=True)
        b2 = subprocess.run(["bash", os.path.join(ROOT, "tools", "installer", "linux", "build.sh"), os.path.join(w, "b"), "0.1.0", "--sets", w],
                            capture_output=True, text=True)
        out["build.sh"] = (b1.returncode == 2 and "--set and --set-files go together" in b1.stdout and b2.returncode == 2
                           and "--sets is not an option" in b2.stdout and not os.path.exists(os.path.join(w, "b")))
        run_file, S, files, MD, marks, R = set_run(w)
        c = Case("IL18")
        since = c.log_size()
        code = c.wait_setup(c.setup("0.1.0", path=run_file))
        out["installed"] = code == 0 and bool(c.shown(since=since)) and bool(wait_for(lambda: c.installed(), 10, 0.1))
        want = {n: os.path.join(S, n) for n in os.listdir(S)}
        want.update({n: os.path.join(MD, n) for n in os.listdir(MD)})
        bad = [n for n, p in want.items() if read(os.path.join(c.prog, n), "rb") != read(p, "rb")]
        modes = {n: oct(stat.S_IMODE(os.stat(os.path.join(c.prog, n)).st_mode)) for n in want if os.path.exists(os.path.join(c.prog, n))}
        mode_bad = [n for n, m in modes.items() if m != ("0o755" if n in ("mt-node", "mt-block") else "0o644")]
        out["files"] = not bad and not mode_bad and not os.path.exists(os.path.join(c.prog, "FILES.txt"))
        if bad or mode_bad:
            out["files_why"] = {"bad": bad, "modes": mode_bad}
        out["licences"] = licences_bad(os.path.join(c.prog, "licenses"), True) or "twelve texts and their list"   # P145: with the set (P157c: twelve, bip39.txt)
        # the installed engine, started as the Mac's IM10 starts it (4 Dec, P98's owed IL18): the frame starts its engine
        # only at its page's request or at sign-in, never at the setup's handover, so nothing had started it and the
        # channel never answered. --profile: a test's engine reads no profile without it (52); the installed one, so its
        # signature is checked. The case's environment (its home, no session bus: file keys, as the case's own engines
        # have): with the user's session bus the engine asked the desktop's keyring, which started its daemons and a prompt
        import engtest
        keep = engtest.EXE
        engtest.EXE = os.path.join(c.prog, "dn-engine")
        try:
            e = engtest.Engine(scale=0.05, extra=["--profile", os.path.join(os.path.realpath(c.prog), "profile.json")], env=c.env())
            e.start()
        finally:
            engtest.EXE = keep
        ch = e.chan()
        ck = wait_for(lambda: ch.call("state.get")["r"].get("check"), 30)
        out["check"] = {k: v for k, v in (ck or {}).items() if k != "card"}
        up = wait_for(lambda: any(x["name"] == "mt-node" and x["state"] == "up" for x in ch.call("state.get")["r"]["children"]), 30)
        out["mt-node up"] = bool(up)
        ch.close()
        elog = e.log()
        m = re.findall(r"CHECK ok \((\d+) files(?: and (\d+) of the card's set)?; (\d+) hashed, the others by their record\)", elog)
        out["hashed"] = (int(m[-1][0]), int(m[-1][2])) if m else None
        out["profile signed"] = "PROFILE signed: release 0.1.0" in elog
        if not out["mt-node up"] or not out["profile signed"]:   # the engine's own lines about the profile and the node
            out["engine"] = [x.split(" ", 1)[-1][:200] for x in elog.splitlines() if "PROFILE" in x or "mt-node" in x][:5]
        out["first trust shipped"] = read(os.path.join(e.data, "updates", "metadata", "root.json"), "rb") == read(os.path.join(MD, "root.json"), "rb")
        n = len(os.listdir(S))
        ok = (out["build.sh"] and out["installed"] and out["files"] and out["licences"] == "twelve texts and their list"
              and out["check"] == {"state": "ok", "why": None, "files": []}
              and out.get("mt-node up") and out["hashed"] == (n, n) and out["profile signed"] and out["first trust shipped"])
        report("IL18", ok, str(out))
    except (AssertionError, RuntimeError, TimeoutError) as x:   # the installed engine not starting is a FAIL, named
        report("IL18", False, "%s; %s: %s" % (out, type(x).__name__, x))
    finally:
        if e:
            e.close()
        if c:
            c.end()
        if R:
            R.close()


def il20():
    """90.3 as amended after P103c's RD1 on dn-gnome: the size folders there already (a second install), the icon theme's
    own folder an hour back; after the setup its time is the setup's or later, and again after the removal (GTK reads a
    theme again only when one of its own folders' times changes)"""
    c = Case("IL20")
    try:
        theme = os.path.join(c.home, ".local", "share", "icons", "hicolor")
        for n in SIZES:
            os.makedirs(os.path.join(theme, f"{n}x{n}", "apps"), exist_ok=True)
        old = time.time() - 3600
        os.utime(theme, (old, old))
        t0 = time.time()
        if not c.install("0.1.0"):
            report("IL20", False, "the install it starts from failed")
            return
        m1 = os.stat(theme).st_mtime
        icons = all(read(c.icon(n), "rb") == read(os.path.join(ICONS, f"deepnile-{n}.png"), "rb") for n in SIZES)
        os.utime(theme, (old, old))
        t1 = time.time()
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        m2 = os.stat(theme).st_mtime
        left = program_gone(c)
        ok = icons and m1 >= t0 - 1 and not left and m2 >= t1 - 1 and gone
        report("IL20", ok, f"the icons written {icons}; the theme folder's time after the setup {m1 - t0:+.1f} s from its start, "
               f"after the removal {m2 - t1:+.1f} s from its start; left by the removal {left or 'nothing'}; its folder gone {gone}")
    finally:
        c.end()


def wm_titles(since=0):
    """fake_wm.py's log from line since: each window's title at its map and at each change (108.2)"""
    try:
        with open(os.path.join(OUT, "wm.log"), encoding="utf-8") as f:
            ev = [json.loads(ln) for ln in f.read().splitlines()[since:] if ln.strip()]
    except OSError:
        return []
    return [(x["ev"], x.get("w"), x.get("title")) for x in ev if x.get("ev") in ("map", "title")]


def wm_lines():
    try:
        with open(os.path.join(OUT, "wm.log"), encoding="utf-8") as f:
            return len(f.read().splitlines())
    except OSError:
        return 0


def il21():
    """program-spec 108.2, XI-5: a per-user install as IL1's: the setup's window maps titled "DeepNile Setup" and the
    installed frame's "DeepNile", so KWin, which numbers equal titles, numbers neither"""
    c = Case("IL21")
    try:
        m = wm_lines()
        p = c.setup("0.1.0")
        code = c.wait_setup(p)
        shown = bool(c.shown())
        time.sleep(0.5)
        t = wm_titles(m)
        # windows, not map requests: GTK asks fake_wm to map a window three times (P103h's steps 2 and 3)
        seen, maps = set(), []
        for ev_, w, title in t:
            if ev_ == "map" and (w, title) not in seen:
                seen.add((w, title))
                maps.append(title)
        n = sum(1 for x in t if x[0] == "map")
        ok = code == 0 and shown and maps[:1] == ["DeepNile Setup"] and maps.count("DeepNile") == 1 and len(maps) == 2
        report("IL21", ok, f"the file's exit {code}; the installed frame shown {shown}; the windows' titles at their map, in "
                           f"order: {maps} ({n} map requests); their changes: {[x[2] for x in t if x[0] == 'title']}")
    finally:
        c.end()


def sb5():
    """program-spec 105.2: the setup's frame refused (the file's --setup-test-sandbox apparmor; WSL's kernel has no
    restriction): its message A, exit 5, nothing installed, and no setup folder left (SB-I3)"""
    c = Case("SB5")
    try:
        p = c.setup("0.1.0", "--setup-test-sandbox", "apparmor")
        code = c.wait_setup(p)
        lines = [ln.split(" ", 1)[1] for ln in (read(p.kept) or "").splitlines() if " " in ln]
        said = [w for w in ("SANDBOX refused (AppArmor's restriction on user namespaces)", "SANDBOX the message A shown")
                if any(ln.startswith(w) for ln in lines)]
        nothing = not any(os.path.exists(x) for x in (c.prog, c.entry, c.autostart, c.data))
        left = c.leftovers()
        ok = code == 5 and len(said) == 2 and nothing and not left
        report("SB5", ok, f"the file's exit {code}; its frame's lines {said}; nothing installed {nothing}; left {left or 'nothing'}")
    finally:
        c.end()


BUS = "org.freedesktop.Notifications"
OBJ = "/org/freedesktop/Notifications"
MORE = "it's a back\\slash test"   # IL24's words added to the message: a quote and a backslash for gdbus's quoting


def stand_ins(folder, codes):
    """IL24's stand-ins: each named program writes its name and arguments (unit separators between, one line a run) to
    ways.log beside them and exits with its code; shell built-ins only, since PATH holds nothing else"""
    os.makedirs(folder, exist_ok=True)
    log = os.path.join(folder, "ways.log")
    for name, code in codes.items():
        f = os.path.join(folder, name)
        with open(f, "w", encoding="utf-8") as h:
            h.write("#!/bin/sh\n{ printf '%s' '" + name + "'; for a in \"$@\"; do printf '\\037%s' \"$a\"; done; printf '\\n'; } >> '"
                    + log + "'\nexit " + str(code) + "\n")
        os.chmod(f, 0o755)
    return log


def il24():
    """117.1's ways for step 2's message (round P114): with --setup-test-ways the setup takes them under --test, PATH a
    folder of stand-ins that write down their arguments: the first dialog alone, whatever it exits with; else the
    notifications in order, the next only when one exits other than 0; none, or no display: standard error alone. Every
    run: exit 3, the words on standard error, nothing written; the switches without --test: exit 1"""
    c = Case("IL24")
    try:
        osr = read("/etc/os-release") or ""
        ids = " ".join(ln.split("=", 1)[1].strip('"') for ln in osr.splitlines() if ln.startswith(("ID=", "ID_LIKE="))).split()
        cmd = ("sudo dnf install webkitgtk6.0" if "fedora" in ids else "sudo pacman -S webkitgtk-6.0" if "arch" in ids
               else "sudo apt install libwebkitgtk-6.0-4")
        t = ("DeepNile needs GTK 4 and WebKitGTK 6.0, which this system does not have (libwebkitgtk-6.0-not-here.so.4). "
             "Install them with: " + cmd + ". Then run this file again. " + MORE)
        zen = ["zenity", "--error", "--title=DeepNile", "--no-markup", "--text=" + t]
        kdi = ["kdialog", "--title", "DeepNile", "--error", t]
        nsd = ["notify-send", "-u", "critical", "DeepNile", t]
        bus = ["busctl", "--user", "--timeout=10", "call", BUS, OBJ, BUS, "Notify", "susssasa{sv}i", "DeepNile", "0", "", "DeepNile",
               t, "0", "1", "urgency", "y", "2", "0"]
        gdb = ["gdbus", "call", "--session", "--timeout", "10", "--dest", BUS, "--object-path", OBJ, "--method", BUS + ".Notify",
               gv_str("DeepNile"), "0", gv_str(""), gv_str("DeepNile"), gv_str(t), "[]", "{'urgency': <byte 2>}", "0"]
        five = {"zenity": 0, "kdialog": 0, "notify-send": 0, "busctl": 0, "gdbus": 0}
        runs = [("all five", five, {}, [zen]),
                ("a dialog closed (zenity exits 1)", dict(five, zenity=1), {}, [zen]),
                ("no zenity", {k: v for k, v in five.items() if k != "zenity"}, {}, [kdi]),
                ("no dialog", {"notify-send": 0, "busctl": 0, "gdbus": 0}, {}, [nsd]),
                ("notify-send exits 1", {"notify-send": 1, "busctl": 0, "gdbus": 0}, {}, [nsd, bus]),
                ("no notify-send", {"busctl": 0, "gdbus": 0}, {}, [bus]),
                ("busctl exits 1", {"busctl": 1, "gdbus": 0}, {}, [bus, gdb]),
                ("only gdbus", {"gdbus": 0}, {}, [gdb]),
                ("none", {}, {}, []),
                ("no display", five, {"DISPLAY": None, "WAYLAND_DISPLAY": None}, []),
                ("Wayland only", {"notify-send": 0}, {"DISPLAY": None, "WAYLAND_DISPLAY": "wayland-9"}, [nsd])]
        out, good = [], True
        for k, (what, codes, env, want) in enumerate(runs):
            folder = os.path.join(c.base, "ways", str(k))
            log = stand_ins(folder, codes)
            c.extra_env = dict(env, PATH=folder)
            p = c.setup("0.1.0", "--setup-test-libs", "libgtk-4.so.1,libwebkitgtk-6.0-not-here.so.4", "--setup-test-ways",
                        "--setup-test-text", MORE)
            code = c.wait_setup(p, 60)
            said = read(os.path.join(c.logs, f"setup-{c.n}-0.1.0.txt")) or ""
            got = [ln.split("\x1f") for ln in (read(log) or "").splitlines()]
            ok = code == 3 and got == want and ("DeepNile: " + t) in said
            good = good and ok
            out.append(f"{what}: {'as 117.1' if ok else f'exit {code}, ran {[g[0] for g in got]}, wanted {[w[0] for w in want]}, words {(chr(10) + t) in chr(10) + said}'}")
            if not ok and got != want:
                print(f"  IL24 {what}: got {got!r}")
        c.extra_env = {"PATH": os.path.join(c.base, "ways", "empty")}
        os.makedirs(c.extra_env["PATH"], exist_ok=True)
        r1 = subprocess.run([setup_file("0.1.0"), "--setup-test-ways"], capture_output=True, text=True, env=c.env(), timeout=30)
        r2 = subprocess.run([setup_file("0.1.0"), "--setup-test-text", "x"], capture_output=True, text=True, env=c.env(), timeout=30)
        c.extra_env = {}
        refused = [r.returncode == 1 and "a test switch needs --test" in r.stderr for r in (r1, r2)]
        nothing = not os.path.exists(os.path.join(c.home, ".local")) and not c.leftovers()
        ok = good and refused == [True, True] and nothing
        report("IL24", ok, "; ".join(out) + f"; the switches without --test refused {refused}; nothing written {nothing}")
    finally:
        c.end()


def il25():
    """117.1's escapes (round P114): a home whose path holds a space, a backslash and a tab: the entry's Icon= and Exec=
    each one line, read back by the spec's escapes (the test's own reader) to the 256 icon's path and the dn-shell's; the
    program installed as 90.3 says, then removed from Settings with nothing of it left"""
    c = Case("IL25", home_name="home \\ x\ty")
    try:
        p = c.setup("0.1.0")
        code = c.wait_setup(p)
        running = bool(wait_for(lambda: c.installed(), 10, 0.1))
        bad = installed_ok(c, "0.1.0")
        lines = (read(c.entry) or "").split("\n")
        icon = [ln[5:] for ln in lines if ln.startswith("Icon=")]
        exe = [ln[5:] for ln in lines if ln.startswith("Exec=")]
        icon_back = entry_read(icon[0]) if len(icon) == 1 else None
        exec_back = exec_first(entry_read(exe[0])) if len(exe) == 1 else None
        v_ok, v_said = validate(c.entry)
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        left = program_gone(c)
        ok = (code == 0 and running and not bad and icon_back == c.icon(256) and exec_back == c.prog + "/dn-shell" and v_ok
              and info is True and stopped and not left and gone)
        report("IL25", ok, f"the file's exit {code}; installed and running {running}; 90.3's files: {bad or 'as written'}; Icon= read back "
               f"{'the 256 icon' if icon_back == c.icon(256) else repr(icon_back)}; Exec= read back {'the dn-shell' if exec_back == c.prog + '/dn-shell' else repr(exec_back)}; "
               f"{v_said}; removed: Settings {info}, stopped {stopped}, left {left or 'nothing'}, its copy gone {gone}")
    finally:
        c.end()


class Watch:
    """inotify on some folders, one queue: the kernel's own order of what came into them and what left (IL26)"""
    IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x80, 0x100, 0x200

    def __init__(self, folders):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        self.wd = {}
        for f in folders:
            w = self.libc.inotify_add_watch(self.fd, os.fsencode(f), self.IN_MOVED_TO | self.IN_CREATE | self.IN_DELETE)
            if w < 0:
                raise OSError(ctypes.get_errno(), "inotify_add_watch")
            self.wd[w] = f
        self.seen = []        # (what, path) in the queue's order: "in" (created or renamed into place) or "gone"

    def drain(self):
        while select.select([self.fd], [], [], 0)[0]:
            try:
                buf = os.read(self.fd, 65536)
            except BlockingIOError:
                break
            i = 0
            while i + 16 <= len(buf):
                wd, mask, _cookie, n = struct.unpack_from("iIII", buf, i)
                name = os.fsdecode(buf[i + 16:i + 16 + n].split(b"\0", 1)[0])
                if mask & 0x4000:
                    self.seen.append(("overflow", ""))
                elif wd in self.wd:
                    self.seen.append(("gone" if mask & self.IN_DELETE else "in", os.path.join(self.wd[wd], name)))
                i += 16 + n
        return self.seen

    def close(self):
        os.close(self.fd)


def order_of(seen, what, paths):
    """the queue's places of each path's first event of that kind (None for a path with none)"""
    at = {}
    for k, (w, p) in enumerate(seen):
        if w == what and p in paths and p not in at:
            at[p] = k
    return [at.get(p) for p in paths]


def il26():
    """NM-I5, 117.1's order (round P114): the case's icon size folders and applications folder made first, then the
    install and the removal from Settings watched by inotify in one queue: every icon in place before the entry comes,
    and the entry gone before any icon goes"""
    c = Case("IL26")
    icons = [c.icon(n) for n in SIZES]
    folders = sorted({os.path.dirname(p) for p in icons}) + [os.path.dirname(c.entry)]
    for f in folders:
        os.makedirs(f, exist_ok=True)
    w = Watch(folders)
    try:
        p = c.setup("0.1.0")
        code = c.wait_setup(p)
        running = bool(wait_for(lambda: c.installed(), 10, 0.1))
        bad = installed_ok(c, "0.1.0")
        seen_in = list(w.drain())
        icons_in, entry_in = order_of(seen_in, "in", icons), order_of(seen_in, "in", [c.entry])[0]
        in_ok = None not in icons_in and entry_in is not None and max(icons_in) < entry_in
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        seen = w.drain()
        later = seen[len(seen_in):]
        icons_gone, entry_gone = order_of(later, "gone", icons), order_of(later, "gone", [c.entry])[0]
        gone_ok = None not in icons_gone and entry_gone is not None and entry_gone < min(icons_gone)
        overflow = any(x[0] == "overflow" for x in seen)
        left = program_gone(c)
        ok = (code == 0 and running and not bad and in_ok and gone_ok and not overflow and info is True and stopped and not left and gone)
        report("IL26", ok, f"the file's exit {code}; installed and running {running}; 90.3's files: {bad or 'as written'}; "
               f"the install's queue: icons at {icons_in}, the entry at {entry_in} ({'the icons first' if in_ok else 'NOT the icons first'}); "
               f"the removal's queue: the entry at {entry_gone}, icons at {icons_gone} ({'the entry first' if gone_ok else 'NOT the entry first'}); "
               f"overflow {overflow}; removed: Settings {info}, stopped {stopped}, left {left or 'nothing'}, its copy gone {gone}")
    finally:
        w.close()
        c.end()


# ---------------------------------------------------------------- 120 (round P117): a dead install of one user removed by the system's program

def ask_page(pg, word, extra=None):
    """a word to the frame through the page's own channel, and the frame's answer to it (the same shell name)"""
    msg = json.dumps(dict({"shell": word}, **(extra or {})))
    return pg.evaluate("""() => new Promise(res => { chrome.webview.addEventListener('message', function f(ev) {
          if (ev.data && ev.data.shell === %s) { chrome.webview.removeEventListener('message', f); res(ev.data); } });
          chrome.webview.postMessage(%s); })""" % (json.dumps(word), msg))


def first_by_channel(data, timeout=60):
    """the engine's first run passed through its channel, as desk_vm's "first" does (legal.agree, first.measure,
    first.finish); True when the three answered ok"""
    t0 = time.time()
    while time.time() - t0 < timeout:
        ch = None
        try:
            ch = Chan((read(os.path.join(data, "run", "channel")) or "").strip(), timeout=2)
            if ch.hello((read(os.path.join(data, "run", "token")) or "").strip()).get("ok"):
                docs = ch.call("legal.get")["r"]["docs"]
                r1 = ch.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
                r2 = ch.call("first.measure", timeout=60)
                r3 = ch.call("first.finish")
                return bool(r1.get("ok") and r2.get("ok") and r3.get("ok"))
        except Exception:
            pass
        finally:
            if ch:
                ch.close()
        time.sleep(0.5)
    return False


def il27():
    """120.4: 0.1.0 installed for the case's user, its start at sign-in switched off by hand, its programs stopped; the
    stage's program as the system's (installed-by beside it) run with --test-sandbox-user apparmor: no hand-over, its
    window shown. remove_info names the user's copy; a program running from
    that folder refuses the word (busy, nothing changed); then the engine by the page's "Start it", the first run by
    its channel, and Settings from the menu: its own card and button: the folder, the entry and
    the icons gone (the entry before every icon), the start at sign-in naming the system's dn-shell with Hidden=true,
    the data folder's names and a mark kept, the system's frame and engine still running; remove_info no longer names
    it. 125.3: the system's frame's desktop named ubuntu:GNOME on Ubuntu, KDE on Fedora, none on Arch: the card's
    sentence on GNOME's search on Ubuntu alone (and its Arabic)"""
    c = Case("IL27")
    sysdir = os.path.join(c.base, "opt-deepnile")
    osr = read("/etc/os-release") or ""
    os_id = next((ln.split("=", 1)[1].strip('"') for ln in osr.splitlines() if ln.startswith("ID=")), "")
    desk = {"ubuntu": "ubuntu:GNOME", "fedora": "KDE"}.get(os_id)
    sleeper, w, h = None, None, None
    try:
        installed = c.install("0.1.0")
        c.stop_all()
        stopped = bool(wait_for(lambda: not c.installed(), 15, 0.1))
        a0 = read(c.autostart) or ""
        with open(c.autostart, "w", encoding="utf-8") as o:
            o.write(a0 + ("" if a0.endswith("\n") else "\n") + "Hidden=true\n")
        shutil.copytree(os.path.join(PKG, "stage", "program"), sysdir, symlinks=True)
        with open(os.path.join(sysdir, "installed-by"), "w") as o:
            o.write("deb\n")
        mark = os.path.join(c.data, "il27-mark.txt")
        with open(mark, "w") as o:
            o.write("kept\n")
        since = c.log_size()
        out = open(os.path.join(c.logs, "system-frame.txt"), "w", encoding="utf-8")
        fenv = c.env()
        if desk:
            fenv["XDG_CURRENT_DESKTOP"] = desk
        sp = subprocess.Popen([os.path.join(sysdir, "dn-shell"), "--test", "--test-sandbox-user", "apparmor", "--engine-args", "--test"],
                              stdout=out, stderr=subprocess.STDOUT,
                              env=fenv, cwd=c.home, start_new_session=True)
        out.close()
        shown = bool(c.shown(since=since))

        def flog():
            return "".join(read(f) or "" for f in sorted(glob.glob(os.path.join(c.data, "logs", "shell-*.log"))))[since:]
        handover = ("HANDOVER no hand-over: AppArmor's restriction on user namespaces is on, so this user's own install is not started (105.3); "
                    "the system's frame runs") in flog()
        h = Hook(c.data)
        pg = Page(h, None)
        wait_js(pg, "document.readyState === 'complete' && window.chrome && chrome.webview !== undefined")
        info1 = ask_page(pg, "remove_info")
        # a program running from the user's folder: refused, nothing changed
        sl = os.path.join(c.prog, "sleep-il27")
        shutil.copy2("/bin/sleep", sl)
        sleeper = subprocess.Popen([sl, "120"], env=c.env(), start_new_session=True)
        wait_for(lambda: c.pids_from(c.prog, "sleep-il27"), 10, 0.1)
        busy = ask_page(pg, "remove_user_copy")
        busy_kept = os.path.isfile(os.path.join(c.prog, "install.json")) and os.path.exists(c.entry) and os.path.exists(c.icon(256))
        busy_line = "REMOVE the copy for this user alone is running: not removed" in flog()
        sleeper.kill()
        sleeper.wait(5)
        sleeper = None
        wait_for(lambda: not c.pids_from(c.prog), 10, 0.1)
        # Settings as a person reaches it: the engine started by the page's "Start it" (F01; the test's --engine-args
        # --test: a frame started in the foreground starts none by itself), the first run passed through the engine's
        # channel (its steps, not its pages: the lab's shortcut, named), the main page again, then its menu's Settings
        pg.evaluate("() => { chrome.webview.postMessage({shell: 'start_engine'}); return true; }")
        first = first_by_channel(c.data)
        up = True
        try:
            wait_js(pg, "location.href.indexOf('/firstrun/') >= 0 || (window.DNMain !== undefined && DNMain.up())", 30)
            pg.evaluate("() => { if (location.href.indexOf('/firstrun/') >= 0) location.href = '../main/index.html'; return true; }")
            wait_js(pg, "document.readyState === 'complete' && window.DNMain !== undefined && DNMain.up() && DNMain.state().agreed", 30)
        except TimeoutError:
            up = False
        pg.evaluate("() => { DNMain.go('settings'); return true; }")
        wait_js(pg, "!!document.getElementById('uc-remove') && !document.getElementById('set-ucopy').hidden")
        card1 = pg.evaluate("() => document.getElementById('set-ucopy').innerText")
        names_before = sorted(os.listdir(c.data))
        icons = [c.icon(n) for n in SIZES]
        w = Watch(sorted({os.path.dirname(p) for p in icons}) + [os.path.dirname(c.entry)])
        pg.click("#uc-remove")
        done = True
        try:
            wait_js(pg, "document.getElementById('set-ucopy').innerText.indexOf('Removed.') >= 0", 30)
        except TimeoutError:
            done = False
        card2 = pg.evaluate("() => document.getElementById('set-ucopy').innerText")
        later = "If your search doesn't find DeepNile now, it will after you next sign in." in card2
        card_ar = ""
        if desk == "ubuntu:GNOME":   # 125: the Arabic as written
            pg.evaluate("() => { DNMain.look('ar', 'light'); return true; }")
            time.sleep(0.6)
            card_ar = pg.evaluate("() => document.getElementById('set-ucopy').innerText")
            pg.evaluate("() => { DNMain.look('en', 'light'); return true; }")
        ar_ok = desk != "ubuntu:GNOME" or ("أُزيلت" in card_ar and "إن لم يجده البحث الآن، فسيجده بعد أن تسجّل الدخول في المرة القادمة." in card_ar)
        seen = w.drain()
        icons_gone, entry_gone = order_of(seen, "gone", icons), order_of(seen, "gone", [c.entry])[0]
        order_ok = None not in icons_gone and entry_gone is not None and entry_gone < min(icons_gone)
        left = [p for p in [c.prog, c.entry] + icons if os.path.lexists(p)]
        a1 = (read(c.autostart) or "").split("\n")
        auto_ok = ("Exec=" + exec_arg(sysdir + "/dn-shell") + " --background") in a1 and "Hidden=true" in a1
        names_after = sorted(os.listdir(c.data))
        data_ok = set(names_before) <= set(names_after) and read(mark) == "kept\n"
        running = sp.poll() is None and bool(c.pids_from(sysdir, "dn-shell")) and bool(c.pids_from(sysdir, "dn-engine"))
        line = ("REMOVE the copy for this user alone removed (its entries, its icons and its folder); the start at sign-in names the system's "
                "program now") in flog()
        info2 = ask_page(pg, "remove_info")
        ok = (installed and stopped and shown and handover and info1.get("installed") is False and info1.get("user_copy") is True
              and busy == {"shell": "remove_user_copy", "ok": False, "why": "busy"} and busy_kept and busy_line and first and up
              and "A copy installed for you alone" in card1 and "Remove it" in card1 and done and order_ok and not left
              and c.opt_names() == [] and auto_ok and data_ok and running and line and "user_copy" not in info2
              and later == (desk == "ubuntu:GNOME") and ar_ok)
        report("IL27", ok, f"installed {installed}, stopped {stopped}; the system's frame shown {shown}, the restriction's HANDOVER line {handover}; "
               f"remove_info {info1}; with a program running from the folder: {busy}, all kept {busy_kept}, the line {busy_line}; "
               f"the first run by the channel {first}, the main page with the engine up and agreed {up}; the card {card1!r}; clicked: {card2!r}; the entry gone at {entry_gone}, icons at {icons_gone} "
               f"({'the entry first' if order_ok else 'NOT the entry first'}); left {left or 'nothing'}, ~/.local/opt holds {c.opt_names()}; "
               f"the start at sign-in names the system's program, hidden kept {auto_ok}; the data folder kept {data_ok}; "
               f"the system's frame and engine running {running}; the REMOVE line {line}; remove_info after {info2}; "
               f"the desktop {desk or 'not named'}: GNOME's search sentence {later}" + (f", its Arabic {ar_ok}" if desk == "ubuntu:GNOME" else ""))
    finally:
        if sleeper:
            sleeper.kill()
        if w:
            w.close()
        if h:
            h.close()
        c.end()


# ---------------------------------------------------------------- 137.4 (round P142; the installer's of P139): the invite link's entry

DB_TOOLS = ("/usr/bin/update-desktop-database", "/bin/update-desktop-database", "/usr/local/bin/update-desktop-database")   # install.inc's own three
DB_DONE = "the desktop's list of programs by address was written again"
DB_NONE = "no update-desktop-database here"
SCHEME_TYPE = "x-scheme-handler/deepnile"


def cache_names(c):
    """the entries the applications folder's mimeinfo.cache gives for the scheme (the file update-desktop-database
    writes and GLib reads); None when the file is not there"""
    t = read(os.path.join(os.path.dirname(c.entry), "mimeinfo.cache"))
    if t is None:
        return None
    for ln in t.split("\n"):
        if ln.startswith(SCHEME_TYPE + "="):
            return [x for x in ln.split("=", 1)[1].split(";") if x]
    return []


def case_logs(c):
    """every frame's log of the case: the setup's and the removal's kept copies, and the installed frame's own"""
    out = ""
    for f in sorted(glob.glob(os.path.join(c.logs, "*.log"))) + sorted(glob.glob(os.path.join(c.data, "logs", "shell-*.log"))):
        out += read(f) or ""
    return out


def il28():
    """137.4: the install writes a second desktop entry beside the program's own, `org.deepnile.DeepNile.link.desktop`:
    hidden from the menus (NoDisplay=true), the program of `deepnile:` addresses (MimeType=x-scheme-handler/deepnile;),
    its Exec the installed frame with the link start's two words (`<folder>/dn-shell --link %u`, the folder quoted by
    the entry's rules: this home's name holds a space and Arabic), 0644, valid; the program's own entry is as 90.3
    writes it, with no `--link` and no MimeType (its Exec line is how an installed frame knows itself). The cache step:
    where update-desktop-database is on this system (one of the installer's own three places) the applications folder's
    mimeinfo.cache names the link's entry, and no other, for the scheme, and the log says so; where it is not, the case
    passes with that said (137.8's third named point) and the log's own line for it. The removal from Settings takes
    both entries, and the cache no longer names one for the scheme"""
    c = Case("IL28")
    link = os.path.join(os.path.dirname(c.entry), APP + ".link.desktop")
    tool = next((t for t in DB_TOOLS if os.access(t, os.X_OK)), None)
    try:
        if not c.install("0.1.0"):
            report("IL28", False, "the install it starts from failed")
            return
        text = read(link) or ""
        lines = text.split("\n")
        exec_line = "Exec=" + exec_arg(c.prog + "/dn-shell") + " --link %u"
        want = ["[Desktop Entry]", "Type=Application", "Name=DeepNile", exec_line, "Icon=" + entry_str(c.icon(256)), "Terminal=false", "NoDisplay=true",
                "MimeType=" + SCHEME_TYPE + ";"]
        miss = [w for w in want if w not in lines]
        execs = [ln for ln in lines if ln.startswith("Exec=")]
        starts = exec_first(entry_read(execs[0][5:])) if len(execs) == 1 else None      # read back by the entry's own rules
        mode = stat.S_IMODE(os.stat(link).st_mode) if os.path.isfile(link) and not os.path.islink(link) else None
        v_ok, v_said = validate(link) if mode is not None else (False, "no entry to validate")
        own_bad = installed_ok(c, "0.1.0")
        own = (read(c.entry) or "").split("\n")
        own_plain = ("Exec=" + exec_arg(c.prog + "/dn-shell")) in own and not any("--link" in ln or ln.startswith("MimeType=") or ln.startswith("NoDisplay=") for ln in own)
        logs = case_logs(c)
        named = cache_names(c)
        if tool:
            cache_ok = named == [APP + ".link.desktop"] and DB_DONE in logs
            cache_said = f"{os.path.basename(tool)} is here: mimeinfo.cache gives the scheme {named}, the log's line {DB_DONE in logs}"
        else:
            cache_ok = DB_NONE in logs
            cache_said = f"update-desktop-database is not on this system: no cache is written (the scheme is learned from the user's mimeapps.list: IL29), the log's line for it {cache_ok}; mimeinfo.cache {named}"
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        left = program_gone(c) + ([link] if os.path.lexists(link) else [])
        named_after = cache_names(c)
        cache_gone = not named_after if tool else True
        ok = (not miss and len(execs) == 1 and starts == c.prog + "/dn-shell" and mode == 0o644 and v_ok and not own_bad and own_plain and cache_ok
              and info is True and stopped and not left and gone and cache_gone)
        report("IL28", ok, f"the link's entry: {('lacks ' + str(miss)) if miss else 'every line of 137.4'}, its one Exec starts the installed frame {starts == c.prog + '/dn-shell'} "
               f"with `--link %u` after it {exec_line in lines}, mode {oct(mode) if mode is not None else None}; {v_said}; the program's own entry: {own_bad or 'as 90.3'}, "
               f"no link's word in it {own_plain}; {cache_said}; the removal: Settings {info}, stopped {stopped}, left {left or 'nothing'}, its copy gone {gone}; "
               f"after it the cache gives the scheme {named_after}")
    finally:
        c.end()


# ---------------------------------------------------------------- 137.4 (round P145): the scheme learned with no tool, the user's mimeapps.list

LINK_ID = APP + ".link.desktop"
OUR_LINE = SCHEME_TYPE + "=" + LINK_ID + ";"
MIME_FRESH = ("[Default Applications]\n" + OUR_LINE + "\n").encode()
MIME_NEW = "deepnile: addresses named in the user's mimeapps.list (a new file)"
MIME_ADDED = "deepnile: addresses named in the user's mimeapps.list"
MIME_ALREADY = "the user's mimeapps.list names DeepNile for deepnile: addresses already"
MIME_OTHER = "the user's mimeapps.list names another program for deepnile: addresses: kept as it is"
MIME_LEFT = "the user's mimeapps.list is left as it is ("
MIME_OUT = "DeepNile taken out of the user's mimeapps.list; its other lines are as they were"
MIME_GONE = "the user's mimeapps.list held DeepNile's line alone: the file the install made is removed"
MIME_NOT = "the user's mimeapps.list does not name DeepNile for deepnile: addresses: left as it is"


def mime_path(c, cfg=None):
    return os.path.join(cfg or os.path.join(c.home, ".config"), "mimeapps.list")


def mime_seed(c, data, mode=0o644):
    """the user's own mimeapps.list, there before the install"""
    p = mime_path(c)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    os.chmod(p, mode)
    return p


def mime_names(folder):
    """every name in the folder that is a mimeapps.list of any kind: the file, a temporary one left beside it, a
    desktop's own (gnome-mimeapps.list)"""
    return sorted(n for n in os.listdir(folder) if "mimeapps" in n) if os.path.isdir(folder) else []


def gio_default(c):
    """GLib's own answer for the scheme in the case's home, with no cache to read: the applications folder's
    mimeinfo.cache (written where this system has update-desktop-database) is taken away first, so the answer is the
    one a desktop without the tool gives. None when this system has no gio"""
    g = shutil.which("gio")
    if not g:
        return None
    cache = os.path.join(os.path.dirname(c.entry), "mimeinfo.cache")
    if os.path.lexists(cache):
        os.remove(cache)
    r = subprocess.run([g, "mime", SCHEME_TYPE], capture_output=True, text=True, env=c.env(), timeout=30)
    first = (r.stdout.strip().splitlines() or [""])[0]
    return first.rsplit(":", 1)[-1].strip() if ":" in first else first


def il29():
    """137.4 (P145): a fresh home with no mimeapps.list. The install makes $HOME/.config/mimeapps.list with the one group
    and the one key (`[Default Applications]`, `x-scheme-handler/deepnile=org.deepnile.DeepNile.link.desktop;`), 0644,
    nothing else of its kind beside it; GLib, asked with no mimeinfo.cache in the applications folder (the desktop
    without update-desktop-database), names the link's entry for the scheme. A second install (0.1.1 over it) finds the
    key and does not write the file again (its bytes, its inode and its time as they were). The removal takes the file
    it made (the first of the removal's three ends)"""
    c = Case("IL29")
    p = mime_path(c)
    try:
        if not c.install("0.1.0"):
            report("IL29", False, "the install it starts from failed")
            return
        t1 = read(p, "rb")
        mode = stat.S_IMODE(os.stat(p).st_mode) if os.path.isfile(p) and not os.path.islink(p) else None
        st1 = os.stat(p) if mode is not None else None
        new_said = MIME_NEW in case_logs(c)
        names = mime_names(os.path.dirname(p))
        gio = gio_default(c)
        gio_ok = gio is None or gio == LINK_ID
        since = c.log_size()
        code = c.wait_setup(c.setup("0.1.1"))
        shown = bool(c.shown(since=since))
        st2 = os.stat(p) if os.path.isfile(p) else None
        flog = read(os.path.join(c.logs, "setup-2-frame.log")) or ""
        again = (code == 0 and shown and read(p, "rb") == t1 and st1 is not None and st2 is not None and st2.st_ino == st1.st_ino
                 and st2.st_mtime_ns == st1.st_mtime_ns and MIME_ALREADY in flog and MIME_ADDED not in flog)
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        removed = not os.path.lexists(p) and MIME_GONE in rlog and not mime_names(os.path.dirname(p))
        ok = t1 == MIME_FRESH and mode == 0o644 and new_said and names == ["mimeapps.list"] and gio_ok and again and info is True and stopped and gone and removed
        report("IL29", ok, f"the file the install made is the one group and key {t1 == MIME_FRESH}, mode {oct(mode) if mode is not None else None}, said so {new_said}; "
               f"beside it {names}; GLib with no cache names {gio if gio is not None else 'nothing asked: no gio on this system'}; a second install left it unwritten {again}; "
               f"the removal took the file {removed}, its copy gone {gone}")
    finally:
        c.end()


MIME_MINE = ("# اختياراتي\n[Default Applications]\ntext/html=firefox.desktop\n  # the mail\n"
             "x-scheme-handler/mailto = thunderbird.desktop;\n\n[Added Associations]\nimage/png=gimp.desktop;org.gnome.eog.desktop;\n").encode("utf-8")


def il30():
    """137.4 (P145): the user's own mimeapps.list with other groups and keys (a comment in Arabic, a key written with
    spaces, a second group), 0600. The install adds its one key after the last key of [Default Applications]; every
    other byte is as it was, the mode is kept, no temporary file is left; GLib with no cache names the link's entry.
    The removal gives the first file back byte for byte, its mode kept (the second of the removal's three ends)"""
    c = Case("IL30")
    try:
        p = mime_seed(c, MIME_MINE, 0o600)
        if not c.install("0.1.0"):
            report("IL30", False, "the install it starts from failed")
            return
        want = MIME_MINE.replace(b"thunderbird.desktop;\n", b"thunderbird.desktop;\n" + OUR_LINE.encode() + b"\n", 1)
        got = read(p, "rb")
        mode = stat.S_IMODE(os.stat(p).st_mode)
        logs = case_logs(c)
        said = MIME_ADDED in logs and MIME_NEW not in logs
        names = mime_names(os.path.dirname(p))
        gio = gio_default(c)
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        back = read(p, "rb") == MIME_MINE and stat.S_IMODE(os.stat(p).st_mode) == 0o600 and MIME_OUT in rlog and mime_names(os.path.dirname(p)) == ["mimeapps.list"]
        ok = got == want and mode == 0o600 and said and names == ["mimeapps.list"] and (gio is None or gio == LINK_ID) and info is True and stopped and gone and back
        report("IL30", ok, f"our key after the group's last key, every other byte kept {got == want}; mode {oct(mode)}; said {said}; beside it {names}; "
               f"GLib with no cache names {gio if gio is not None else 'nothing asked: no gio on this system'}; after the removal the first file byte for byte, 0600 {back}")
    finally:
        c.end()


def il31():
    """137.4 (P145): another program already set for the scheme is the user's choice. The install leaves the file as it
    is (its bytes, its inode, its time), says so, and still writes the link's entry; the removal leaves it too"""
    c = Case("IL31")
    seed = ("[Default Applications]\n" + SCHEME_TYPE + "=other-app.desktop;\n").encode()
    try:
        p = mime_seed(c, seed)
        st1 = os.stat(p)
        if not c.install("0.1.0"):
            report("IL31", False, "the install it starts from failed")
            return
        st2 = os.stat(p)
        kept = read(p, "rb") == seed and st2.st_ino == st1.st_ino and st2.st_mtime_ns == st1.st_mtime_ns
        said = MIME_OTHER in case_logs(c)
        link = os.path.isfile(os.path.join(os.path.dirname(c.entry), LINK_ID))
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        st3 = os.stat(p) if os.path.isfile(p) else None
        after = read(p, "rb") == seed and st3 is not None and st3.st_ino == st1.st_ino and st3.st_mtime_ns == st1.st_mtime_ns and MIME_NOT in rlog
        ok = kept and said and link and info is True and stopped and gone and after
        report("IL31", ok, f"another handler kept: the file unwritten {kept}, said {said}; the link's entry written all the same {link}; the removal left the file unwritten {after}")
    finally:
        c.end()


def il32():
    """137.4 (P145): the third of the removal's three ends. After the install the user names another program in the
    same key, before DeepNile, and adds a key of their own; the removal takes DeepNile out of the key and leaves the
    other program, the other key and the file"""
    c = Case("IL32")
    try:
        if not c.install("0.1.0"):
            report("IL32", False, "the install it starts from failed")
            return
        p = mime_path(c)
        made = read(p, "rb") == MIME_FRESH
        with open(p, "wb") as f:
            f.write(("[Default Applications]\n" + SCHEME_TYPE + "=other-app.desktop;" + LINK_ID + ";\ntext/plain=org.gnome.gedit.desktop;\n").encode())
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        want = ("[Default Applications]\n" + SCHEME_TYPE + "=other-app.desktop;\ntext/plain=org.gnome.gedit.desktop;\n").encode()
        got = read(p, "rb")
        ok = made and got == want and MIME_OUT in rlog and info is True and stopped and gone and mime_names(os.path.dirname(p)) == ["mimeapps.list"]
        report("IL32", ok, f"the install's own file first {made}; after the user's change and the removal: the other program and the other key stay, DeepNile gone {got == want}; said {MIME_OUT in rlog}")
    finally:
        c.end()


def il33():
    """137.4 (P145): the refusals. Each on a home of its own: something at mimeapps.list that the install must not
    touch. The install goes on to its end all the same (exit 0, the window shown, the link's entry written), the thing is
    as it was, and the log says why in one line with no part of the file in it. A link (to a file of the user's own, and
    one leading nowhere) is not followed and not replaced; a folder and a pipe are not plain files; a file with a second
    name (a hard link) is not parted from it; a file past 1 MiB, bytes that are not UTF-8 and a line that is no line of
    such a file are left alone. For the link, the removal leaves it too. (A file of another owner needs a second user:
    not made here; its check is the same code path as these.)"""
    big = b"[Default Applications]\n# " + b"x" * (1 << 20) + b"\n"
    rows, bad = [], []

    def one(slug, name, plant, why, same, remove=False):
        c = Case("IL33-" + slug)   # the folder's name plain: the case is about the file, not about a path's quoting
        try:
            cfg = os.path.join(c.home, ".config")
            os.makedirs(cfg)
            p = os.path.join(cfg, "mimeapps.list")
            plant(c, p)
            fine = c.install("0.1.0")
            logs = case_logs(c)
            line = [ln for ln in logs.split("\n") if MIME_LEFT in ln]
            said = len(line) == 1 and (MIME_LEFT + why + ")") in line[0]
            link = os.path.isfile(os.path.join(os.path.dirname(c.entry), LINK_ID))
            kept = same(c, p) and mime_names(cfg) == ["mimeapps.list"]
            after = True
            if remove:
                info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
                after = info is True and gone and same(c, p) and (MIME_LEFT + why + ")") in rlog
            ok = fine and said and link and kept and after
            rows.append(f"{name} {'left as it was' if ok else 'NOT AS WANTED'}")
            if not ok:
                bad.append(f"{name}: the install {fine}, its line {line[:1]}, the link's entry {link}, the thing as it was {kept}, after the removal {after}")
        finally:
            c.end()

    def w(data):
        def plant(c, p):
            with open(p, "wb") as f:
                f.write(data)
        return plant

    def is_bytes(data):
        return lambda c, p: not os.path.islink(p) and read(p, "rb") == data

    def plant_link(c, p):
        os.makedirs(os.path.join(c.home, "dotfiles"))
        with open(os.path.join(c.home, "dotfiles", "mimeapps.list"), "wb") as f:
            f.write(MIME_MINE)
        os.symlink(os.path.join(c.home, "dotfiles", "mimeapps.list"), p)

    def plant_twin(c, p):
        w(MIME_MINE)(c, p)
        os.link(p, os.path.join(c.home, "mimeapps.twin"))

    one("link", "a link to the user's own file", plant_link, "it is a link",
        lambda c, p: os.path.islink(p) and os.readlink(p) == os.path.join(c.home, "dotfiles", "mimeapps.list") and read(os.readlink(p), "rb") == MIME_MINE, remove=True)
    one("nowhere", "a link leading nowhere", lambda c, p: os.symlink(os.path.join(c.home, "nowhere"), p), "it is a link",
        lambda c, p: os.path.islink(p) and not os.path.lexists(os.path.join(c.home, "nowhere")))
    one("folder", "a folder", lambda c, p: os.mkdir(p), "it is not a plain file", lambda c, p: os.path.isdir(p) and not os.path.islink(p) and not os.listdir(p))
    one("pipe", "a pipe", lambda c, p: os.mkfifo(p), "it is not a plain file", lambda c, p: stat.S_ISFIFO(os.lstat(p).st_mode))
    one("twin", "a second name", plant_twin, "it has a second name",
        lambda c, p: read(p, "rb") == MIME_MINE and os.stat(p).st_nlink == 2 and os.stat(p).st_ino == os.stat(os.path.join(c.home, "mimeapps.twin")).st_ino)
    one("large", "past 1 MiB", w(big), "it is larger than 1 MiB", is_bytes(big))
    one("bytes", "not UTF-8", w(b"[Default Applications]\ntext/html=\xff.desktop\n"), "it is not UTF-8 text", is_bytes(b"[Default Applications]\ntext/html=\xff.desktop\n"))
    one("form", "no line of such a file", w(b"[Default Applications]\nthis is no line of it\n"), "its line 2 is not a line of such a file",
        is_bytes(b"[Default Applications]\nthis is no line of it\n"))
    report("IL33", not bad, "; ".join(rows) + ("; " + " | ".join(bad) if bad else ""))


def il34():
    """137.4 (P145): $XDG_CONFIG_HOME is honoured (a folder with a space and Arabic in its name): the file is made
    there and not in ~/.config; and with XDG_CURRENT_DESKTOP naming a desktop, no file of that desktop's own
    (gnome-mimeapps.list) is written anywhere in the home, nor the old place's file in the applications folder. The
    removal takes the file from the same place"""
    c = Case("IL34")
    cfg = os.path.join(c.home, "cfg مكان")
    c.extra_env = {"XDG_CONFIG_HOME": cfg, "XDG_CURRENT_DESKTOP": "GNOME"}
    c.autostart = os.path.join(cfg, "autostart", "deepnile.desktop")
    try:
        if not c.install("0.1.0"):
            report("IL34", False, "the install it starts from failed")
            return
        there = read(mime_path(c, cfg), "rb") == MIME_FRESH
        elsewhere = sorted(os.path.relpath(os.path.join(d, n), c.home) for d, _, fs in os.walk(c.home) for n in fs if "mimeapps" in n)
        info, listed, kept_in, rlog, gone, stopped = remove_flow(c, False, False)
        removed = not os.path.lexists(mime_path(c, cfg)) and MIME_GONE in rlog
        ok = there and elsewhere == [os.path.join("cfg مكان", "mimeapps.list")] and info is True and stopped and gone and removed
        report("IL34", ok, f"the file in $XDG_CONFIG_HOME {there}; every mimeapps file in the home: {elsewhere}; the removal took it from there {removed}")
    finally:
        c.end()


TESTS = {"IL1": il1, "IL2": il2, "IL3": il3, "IL4": il4, "IL5": il5, "IL6": il6, "IL7": il7, "IL8": il8, "IL9": il9, "IL10": il10, "IL11": il11,
         "IL12": il12, "IL13": il13, "IL14": il14, "IL15": il15, "IL16": il16, "IL17": il17, "IL18": il18,
         "IL19": il19, "IL20": il20, "IL21": il21, "IL22": il22, "IL23": il23, "IL24": il24, "IL25": il25, "IL26": il26, "IL27": il27, "IL28": il28, "IL29": il29, "IL30": il30, "IL31": il31, "IL32": il32, "IL33": il33, "IL34": il34, "SB5": sb5}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
