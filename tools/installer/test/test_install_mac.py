#!/usr/bin/env python3
"""The Mac's updates (docs/program-spec.md 93.8; round P85): IM1-IM8 on the lab's Mac, run by mac-prog.sh's word
"install" after its "build". OUT holds two lab bundles and their disk images made by build-app.sh (app-0.1.0/ and
app-0.1.1/: DeepNile.app and DeepNile-<v>-arm64.dmg), the same frame and engine, only release.txt and Info.plist's
version differ. The update cases use test_update.py's test mirror (test keys in a temporary folder outside the
repository; the release tools' python-tuf: the lab's own Python, mac-prog.sh's "pylab").

Each case has a folder of its own under /tmp, short because the frame's sockets live in its data folder and a
socket's path holds 104 bytes on macOS: its home (h, with Applications, Library/LaunchAgents and Library/Application
Support), its TMPDIR (t). File keys only (DN_TEST_KEYS=file: nothing is written to the Keychain). The frames run hidden
(--background --test: no window shown, no Dock icon). At a case's end everything started from its folder is stopped,
any image still attached under it detached, its logs copied to OUT/logs/<case>/ and the folder removed.

    DN_INST_OUT=OUT python3 test_install_mac.py [IM1 ...]

IM11 and IM12 (round P115, program-spec 118) run only when named, by mac-prog.sh's word "asuser" as the
standard account dntest: never in the default list.
"""
import ctypes
import glob
import grp
import hashlib
import json
import os
import plistlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
from engtest import report, run, wait_for  # noqa: E402

OUT = os.environ["DN_INST_OUT"]
VERS = ("0.1.0", "0.1.1")
APP = {v: os.path.join(OUT, "app-" + v, "DeepNile.app") for v in VERS}
DMG = {v: os.path.join(OUT, "app-" + v, "DeepNile-%s-arm64.dmg" % v) for v in VERS}
EXT = "-arm64.dmg"   # the store's ending for the Mac's file (os_mac.inc's release_form, 93.1)
DEVNULL = subprocess.DEVNULL
LIBPROC = ctypes.CDLL("/usr/lib/libproc.dylib")


def read(p, mode="r"):
    try:
        with open(p, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
            return f.read()
    except OSError:
        return None


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def pids_under(folder):
    """the processes whose program lies under folder (its real path), found as the frame finds them (libproc)"""
    real = os.path.realpath(folder) + "/"
    n = LIBPROC.proc_listallpids(None, 0)
    if n <= 0:
        return []
    buf = (ctypes.c_int * (n + 64))()
    n = LIBPROC.proc_listallpids(buf, ctypes.sizeof(buf))
    path = ctypes.create_string_buffer(4096)
    out = []
    for i in range(max(0, min(n, n + 64))):
        p = buf[i]
        if p <= 0 or p == os.getpid():
            continue
        if LIBPROC.proc_pidpath(p, path, 4096) > 0 and path.value.decode("utf-8", "replace").startswith(real):
            out.append(p)
    return out


def version_of(app):
    return (read(os.path.join(app, "Contents", "Resources", "release.txt")) or "").strip() or None


def bundle_id(app):
    try:
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f:
            return plistlib.load(f).get("CFBundleIdentifier")
    except Exception:
        return None


def tree(app):
    """a bundle's files by their path inside it: their SHA-256 (a link: its target)"""
    out = {}
    for d, dirs, files in os.walk(app):
        for n in files + [x for x in dirs if os.path.islink(os.path.join(d, x))]:
            p = os.path.join(d, n)
            out[os.path.relpath(p, app)] = ("link:" + os.readlink(p)) if os.path.islink(p) else sha(p)
    return out


class Case:
    def __init__(self, name, parent="/tmp"):
        self.name = name
        os.makedirs(parent, exist_ok=True)
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="dnim-%s-" % name, dir=parent))
        self.home = os.path.join(self.base, "h")
        self.tmp = os.path.join(self.base, "t")
        self.apps = os.path.join(self.home, "Applications")
        self.app = os.path.join(self.apps, "DeepNile.app")
        self.data = os.path.join(self.home, "Library", "Application Support", "DeepNile")
        self.store = os.path.join(self.data, "updates", "store")
        for d in (self.tmp, self.apps, os.path.join(self.home, "Library", "LaunchAgents"), os.path.dirname(self.data)):
            os.makedirs(d, exist_ok=True)
        os.chmod(self.tmp, 0o700)
        self.datas = [self.data]

    def env(self):
        e = dict(os.environ)
        e.update(HOME=self.home, TMPDIR=self.tmp + "/", DN_TEST_KEYS="file", LANG="en_US.UTF-8")
        return e

    def drag(self, v):
        """the bundle dragged onto Applications (the Finder's copy keeps it whole: ditto)"""
        subprocess.run(["/usr/bin/ditto", APP[v], self.app], check=True)

    def elsewhere(self, v):
        p = os.path.join(self.base, "elsewhere", "DeepNile.app")
        subprocess.run(["/usr/bin/ditto", APP[v], p], check=True)
        return p

    def frame(self, app=None, *extra):
        """a frame in the background, as the start at sign-in starts it, hidden and with the test switches on"""
        prog = os.path.join(app or self.app, "Contents", "MacOS", "DeepNile")
        if "--data" in extra:
            self.datas.append(extra[list(extra).index("--data") + 1])
        return subprocess.Popen([prog, "--background", "--test"] + list(extra), env=self.env(), cwd=os.path.dirname(prog),
                                stdout=DEVNULL, stderr=DEVNULL, start_new_session=True)

    def flog(self, data=None):
        out = ""
        for f in sorted(glob.glob(os.path.join(data or self.data, "logs", "shell-*.log"))):
            out += read(f) or ""
        return out

    def runner(self, file, to, *extra, app=None):
        """a runner as the frame starts one: a copy of the installed program in a DeepNile-update-* folder of the case's
        TMPDIR, the plan on its command line; its exit code, runner.json and the copy's folder"""
        cp = tempfile.mkdtemp(prefix="DeepNile-update-", dir=self.tmp)
        shutil.copyfile(os.path.join(app or self.app, "Contents", "MacOS", "DeepNile"), os.path.join(cp, "DeepNile"))
        os.chmod(os.path.join(cp, "DeepNile"), 0o755)
        a = [os.path.join(cp, "DeepNile"), "--update-run"] + (["--update-file", file] if file else []) + \
            ["--update-to", to, "--update-app", self.app, "--data", self.data, "--test"] + list(extra)
        res = subprocess.run(a, env=self.env(), cwd=cp, capture_output=True, timeout=600)
        try:
            j = json.loads(read(os.path.join(self.data, "updates", "runner.json")) or "{}")
        except ValueError:
            j = {}
        return res.returncode, j, cp

    def store_image(self, v):
        """a disk image under the engine's store name (<sha256>-arm64.dmg), in a folder of the case's"""
        d = os.path.join(self.base, "store")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, sha(DMG[v]) + EXT)
        shutil.copyfile(DMG[v], p)
        return p

    def beside(self):
        return sorted(n for n in os.listdir(self.apps) if n.startswith(".DeepNile-"))

    def mounts(self):
        """the images attached under the case's folder (a runner mounts in its own folder)"""
        r = subprocess.run(["/usr/bin/hdiutil", "info", "-plist"], capture_output=True)
        try:
            pl = plistlib.loads(r.stdout[r.stdout.find(b"<?xml"):])
        except Exception:
            return []
        out = []
        for im in pl.get("images", []):
            for e in im.get("system-entities", []):
                mp = e.get("mount-point")
                if mp and os.path.realpath(mp).startswith(self.base + "/"):
                    out.append(mp)
        return out

    def stop_all(self):
        for sig, wait in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
            for p in pids_under(self.base):
                try:
                    os.kill(p, sig)
                except OSError:
                    pass
            if wait_for(lambda: not pids_under(self.base), wait, 0.1):
                return

    def end(self):
        self.stop_all()
        for mp in self.mounts():
            subprocess.run(["/usr/bin/hdiutil", "detach", "-force", mp], capture_output=True)
        for i, d in enumerate(self.datas):   # every device's log kept (the lab's rule)
            src = os.path.join(d, "logs")
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(OUT, "logs", self.name, "data%d" % i), dirs_exist_ok=True)
        shutil.rmtree(self.base, ignore_errors=True)


def installed_json(c, data=None):
    try:
        return json.loads(read(os.path.join(data or c.data, "updates", "installed.json")) or "{}")
    except ValueError:
        return {}


def state_file(data):
    try:
        return json.loads(read(os.path.join(data, "updates", "state.json")) or "{}").get("state")
    except ValueError:
        return None


def upd_lines(data):
    """the frame's and the runners' UPDATE lines, their time cut"""
    t = ""
    for f in sorted(glob.glob(os.path.join(data, "logs", "shell-*.log"))):
        t += read(f) or ""
    return [ln.split(" ", 2)[2][:110] for ln in t.splitlines() if " UPDATE " in ln]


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
    return sorted(os.path.basename(x) for x in glob.glob(os.path.join(c.tmp, "DeepNile-update-*")))


def eargs(r, fail=False):
    return "--test --time-scale 0.01 --update-mirror %s --update-root %s%s" % (r.url, r.root, " --update-fail-selftest" if fail else "")


def hook_js(data, body, timeout=20):
    """the page's own code through the frame's test hook (--test only): its value"""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    s.connect(os.path.join(data, "run", "shell-test.sock"))
    try:
        s.sendall((json.dumps({"id": 1, "js": body}) + "\n").encode())
        buf = b""
        while b"\n" not in buf:
            k = s.recv(65536)
            if not k:
                break
            buf += k
        return json.loads(buf.split(b"\n")[0] or b"{}")
    finally:
        s.close()


def page_ready(data, timeout=30):
    def ok():
        try:
            return hook_js(data, "return document.readyState;", 5).get("r") == "complete"
        except Exception:
            return False
    return bool(wait_for(ok, timeout, 0.25))


# ---------------------------------------------------------------- the cases

def im1():
    """93.3 (UM-I1): 0.1.0 dragged into ~/Applications; its first start keeps the bundle in the engine's store
    (DeepNile-0.1.0.app, whole) and installed.json names it and 0.1.0; its second start copies nothing again; a frame
    run from another folder keeps nothing"""
    c = Case("IM1")
    try:
        c.drag("0.1.0")
        c.frame(None, "--engine-args", "--test")
        kept = os.path.join(c.store, "DeepNile-0.1.0.app")
        said = wait_for(lambda: "the installed bundle 0.1.0 kept for a rollback" in c.flog(), 60, 0.2)
        ij = installed_json(c)
        whole = os.path.isdir(kept) and tree(kept) == tree(APP["0.1.0"])
        a_ok = bool(said) and ij == {"version": "0.1.0", "msi": kept} and whole and stat_mode(c.store) == 0o700
        up1 = wait_for(lambda: " ENGINE up" in c.flog(), 60, 0.2)
        c.stop_all()
        since = len(c.flog())
        c.frame(None, "--engine-args", "--test")
        up2 = wait_for(lambda: " ENGINE up" in c.flog()[since:], 60, 0.2)   # the keeping comes before the channel
        b_ok = bool(up1) and bool(up2) and "kept for a rollback" not in c.flog()[since:] and installed_json(c) == ij
        c.stop_all()
        other, data2 = c.elsewhere("0.1.0"), os.path.join(c.base, "data2")
        c.frame(other, "--data", data2, "--engine-args", "--test")
        up3 = wait_for(lambda: " ENGINE up" in c.flog(data2), 60, 0.2)
        c_ok = bool(up3) and not glob.glob(os.path.join(data2, "updates", "store", "DeepNile-*")) and not installed_json(c, data2)
        report("IM1", a_ok and b_ok and c_ok, f"the first start: kept {bool(said)}, installed.json {'names it and 0.1.0' if ij == {'version': '0.1.0', 'msi': kept} else ij}, "
               f"the bundle whole {whole}; the second start: nothing copied again {b_ok}; a frame from another folder keeps nothing {c_ok}")
    finally:
        c.end()


def stat_mode(p):
    try:
        return os.stat(p).st_mode & 0o777
    except OSError:
        return None


def update_case(name, fail):
    """42.4b on the Mac (93.4, 93.5): 0.1.0 installed (its bundle kept by its first start), the mirror serving 0.1.1's
    disk image; the installed frame in the background (calm at once) starts its engine with the test's switches, asks
    update.apply, and its runner puts 0.1.1 in place. Returns what happened at each step."""
    c = Case(name)
    r, out = None, {}
    try:
        c.drag("0.1.0")
        r = mirror()
        r.release(80, logged=True, path="macos/DeepNile-0.1.1-arm64.dmg", payload=DMG["0.1.1"])
        c.frame(None, "--update-calm-s", "0", "--engine-args", eargs(r, fail))
        ch = chan_of(c.data)
        if not ch:
            out["chan"] = None
            return out
        out["kept"] = installed_json(c).get("version")
        first_done(ch)
        out["checked"] = ch.call("update.check", timeout=60)["r"]["state"]
        ch.close()
        j = runner_json(c, False)
        out["runner"] = j and j.get("code")
        out["version_after"] = version_of(c.app)
        if not fail:
            ch = chan_of(c.data, 90, "0.1.1")
            out["trying"] = ch and ch.call("update.get")["r"]["state"]
            out["final"] = ch and state_until(ch, ("CURRENT",))["state"]
            ij = installed_json(c)
            out["installed_json"] = ij.get("version")
            out["names_image"] = os.path.basename(ij.get("msi") or "x") == sha(DMG["0.1.1"]) + EXT
            if ch:
                ch.close()
            c.stop_all()   # the frame's next start: the kept 0.1.0 bundle is no longer needed
            since = len(c.flog())
            c.frame(None, "--update-calm-s", "0", "--engine-args", eargs(r))
            out["kept_removed"] = bool(wait_for(lambda: "no longer needed removed from the store" in c.flog()[since:], 60, 0.2)) \
                and not os.path.exists(os.path.join(c.store, "DeepNile-0.1.0.app"))
        else:
            j2 = runner_json(c, True, 240)
            out["rollback_runner"] = j2 and j2.get("code")
            out["version_back"] = version_of(c.app)
            ch = chan_of(c.data, 90, "0.1.0")
            g = ch and state_until(ch, ("ROLLED_BACK",), 60)
            out["final"] = g and g["state"]
            out["report"] = ch and [x["kind"] for x in ch.call("reports.get")["r"]["queued"]]
            out["installed_json"] = installed_json(c).get("version")
            if ch:
                ch.close()
        out["bundle"] = bundle_id(c.app) == "org.deepnile.app" and os.access(os.path.join(c.app, "Contents", "MacOS", "dn-engine"), os.X_OK)
        wait_for(lambda: not runner_copies(c), 15, 0.2)
        out["copies_left"] = runner_copies(c)
        out["beside"] = c.beside()
        out["attached"] = len(c.mounts())
        out["log"] = upd_lines(c.data)
        return out
    finally:
        c.end()
        if r:
            r.close()


def im2():
    """UP14 on the Mac: 0.1.0 installed, 0.1.1 found and staged, applied by the installed frame's runner at a calm moment
    (runner.json code 0: attached, copied, swapped), TRYING, then CURRENT after its hour (the test's scale), installed.json
    naming 0.1.1's image; the kept 0.1.0 bundle removed at the frame's next start; no runner copy, nothing beside the
    bundle, no image attached"""
    o = update_case("IM2", False)
    report("IM2", applied_ok(o), str(o))


def applied_ok(o):
    """IM2's whole path, read from update_case's answer (IM12 asks the same of a person who is not an administrator)"""
    return (o.get("kept") == "0.1.0" and o.get("checked") == "STAGED" and o.get("runner") == 0 and o.get("version_after") == "0.1.1"
            and o.get("trying") in ("TRYING", "CURRENT") and o.get("final") == "CURRENT" and o.get("installed_json") == "0.1.1" and o.get("names_image") is True
            and o.get("kept_removed") is True and o.get("bundle") is True and o.get("copies_left") == [] and o.get("beside") == [] and o.get("attached") == 0)


def im3():
    """UP15 on the Mac: 0.1.1's selftest failing: ROLLING_BACK, the runner puts 0.1.0 back from the kept bundle
    (runner.json rollback, code 0), the engine at 0.1.0 says ROLLED_BACK and has queued update.rolled_back; installed.json
    still names 0.1.0"""
    o = update_case("IM3", True)
    ok = (o.get("kept") == "0.1.0" and o.get("checked") == "STAGED" and o.get("runner") == 0 and o.get("version_after") == "0.1.1"
          and o.get("rollback_runner") == 0 and o.get("version_back") == "0.1.0" and o.get("final") == "ROLLED_BACK"
          and "update.rolled_back" in (o.get("report") or []) and o.get("installed_json") == "0.1.0" and o.get("bundle") is True
          and o.get("copies_left") == [] and o.get("beside") == [] and o.get("attached") == 0)
    report("IM3", ok, str(o))


def im4():
    """UM-I2, UP20's frame half and UP27 on the Mac: a frame not installed (the bundle run from another folder) asks
    nothing: the engine stays STAGED, its Restart to update says it is not installed, no runner copy is made; a runner
    given no file writes 1605, starts the installed program again in the background and leaves no copy"""
    c = Case("IM4")
    r = None
    try:
        other, data2 = c.elsewhere("0.1.0"), os.path.join(c.base, "data2")
        r = mirror()
        r.release(81, logged=True, path="macos/DeepNile-0.1.1-arm64.dmg", payload=DMG["0.1.1"])
        c.frame(other, "--data", data2, "--update-calm-s", "0", "--engine-args", eargs(r))
        ch = chan_of(data2)
        checked = None
        if ch:
            first_done(ch)
            checked = ch.call("update.check", timeout=60)["r"]["state"]
            ch.close()
        time.sleep(6)   # three of the frame's polls (2 s in a test): an installed frame would have asked by now
        ready = page_ready(data2)
        sent = ready and hook_js(data2, "window.webkit.messageHandlers.dn.postMessage(JSON.stringify({shell: 'update_now'})); return true;").get("ok")
        said = bool(wait_for(lambda: "this program is not installed" in c.flog(data2), 20, 0.2))
        time.sleep(2)
        log2 = c.flog(data2)
        asked = "the owner asked to restart to update" in log2
        a_ok = checked == "STAGED" and state_file(data2) == "STAGED" and asked and said and "update.apply asked" not in log2 and not runner_copies(c)
        a_said = (f"a frame not installed: checked {checked}, the engine after {state_file(data2)}, the page's restart sent {sent}, heard {asked}, "
                  f"said not installed {said}, asked nothing {'update.apply asked' not in log2}, runner copies {runner_copies(c)}")
        c.stop_all()
        c.drag("0.1.0")
        code, j, cp = c.runner(None, "0.1.1")
        log = c.flog()
        unusable = "the runner was given a plan it can't use (no file): nothing installed" in log
        again = "the installed program started again" in log
        started = bool(wait_for(lambda: pids_under(c.app), 15, 0.1))
        b_ok = (code == 1 and j.get("code") == 1605 and j.get("to") == "0.1.1" and j.get("rollback") is False and unusable and again and started
                and not os.path.isdir(cp))
        report("IM4", a_ok and b_ok, a_said + f"; a runner with no file: exit {code}, runner.json code {j.get('code')}, the line {unusable}, started again {again} "
               f"(running {started}), its folder left {os.path.isdir(cp)}")
    finally:
        c.end()
        if r:
            r.close()


def im5():
    """UP26 on the Mac (93.4): at a frame's start, in its TMPDIR, a runner's copy 20 minutes old is removed, an old one
    whose program still runs is kept, a new one is kept; the frame's log says 1 removed, 1 still in use. The running
    program is the case's own, built by Xcode's cc (P85b): a copy of /bin/sleep does not start outside its place
    (macOS's launch constraints), which the case shows once"""
    c = Case("IM5")
    busy_p = None
    try:
        probe = os.path.join(c.base, "probe")   # P85's cause, shown: a copy of an Apple program elsewhere
        os.makedirs(probe)
        shutil.copyfile("/bin/sleep", os.path.join(probe, "sleep"))
        os.chmod(os.path.join(probe, "sleep"), 0o755)
        pp = subprocess.Popen([os.path.join(probe, "sleep"), "30"], stdout=DEVNULL, stderr=DEVNULL, start_new_session=True)
        time.sleep(1)
        probe_alive = pp.poll() is None
        if probe_alive:
            pp.kill()
        pp.wait(5)
        probe_said = f"a copy of /bin/sleep running after 1 s {probe_alive}, its end {pp.returncode}"
        old, busy, new = (os.path.join(c.tmp, n) for n in ("DeepNile-update-a1a1a1", "DeepNile-update-b2b2b2", "DeepNile-update-c3c3c3"))
        for d in (old, busy, new):
            os.makedirs(d)
        with open(os.path.join(old, "DeepNile"), "wb") as f:
            f.write(b"an old runner's copy")
        with open(os.path.join(new, "DeepNile"), "wb") as f:
            f.write(b"a new runner's copy")
        src = os.path.join(c.base, "sleeper.c")
        with open(src, "w", encoding="utf-8") as f:
            f.write("#include <unistd.h>\nint main(void) { sleep(120); return 0; }\n")
        built = subprocess.run(["/usr/bin/cc", "-O1", "-o", os.path.join(busy, "DeepNile"), src], capture_output=True).returncode == 0
        busy_p = subprocess.Popen([os.path.join(busy, "DeepNile")], stdout=DEVNULL, stderr=DEVNULL, start_new_session=True) if built else None
        running = bool(wait_for(lambda: pids_under(busy), 5, 0.05))
        then = time.time() - 1200
        for d in (old, busy):
            os.utime(d, (then, then))
        other, data2 = c.elsewhere("0.1.0"), os.path.join(c.base, "data2")
        c.frame(other, "--data", data2, "--engine-args", "--test")
        said = wait_for(lambda: next((ln for ln in c.flog(data2).splitlines() if "the temporary copies left before:" in ln), None), 20, 0.2)
        ok = (built and running and bool(said) and said.endswith("1 removed, 1 still in use") and not os.path.exists(old) and os.path.isdir(busy)
              and os.path.isdir(new) and busy_p.poll() is None)
        report("IM5", ok, f"the busy program built {built}, running before the frame {running}; the frame's line: {said.split(' ', 2)[2] if said else None!r}; "
               f"the old copy gone {not os.path.exists(old)}; the running one kept {os.path.isdir(busy)}; the new one kept {os.path.isdir(new)}; {probe_said}")
    finally:
        if busy_p:
            busy_p.kill()
            busy_p.wait(5)
        c.end()


def im6():
    """91.7 on the Mac (UP28, IL17's): a refusal is not asked again at once: the installed frame of an engine whose staged
    update waits its day (apply_after) asks update.apply, is refused, and asks again only after its wait (5 s in a test,
    calm 0): 2 to 4 refusals in the 17 s after the first, where one a second would be about 17; the line names
    apply_after; nothing applied, no runner copy"""
    c = Case("IM6")
    r, out = None, {}
    try:
        c.drag("0.1.0")
        r = mirror()   # nothing released on it: the engine reaches nothing else
        os.makedirs(os.path.join(c.data, "updates"), exist_ok=True)
        with open(os.path.join(c.data, "updates", "state.json"), "w", encoding="utf-8") as f:
            json.dump({"state": "STAGED", "why": "apply_failed", "from": "0.1.0", "to": "0.1.1", "available": {"version": "0.1.1"},
                       "apply_after": time.time() + 86400}, f)
        c.frame(None, "--update-calm-s", "0", "--engine-args", "--test --update-mirror %s --update-root %s" % (r.url, r.root))
        t0 = time.time()
        wait_for(lambda: "update.apply: not_ready" in c.flog(), 60, 0.25)
        out["first_after_s"] = round(time.time() - t0, 1)
        time.sleep(17)
        log = c.flog()
        out["refusals"] = log.count("update.apply: not_ready")   # the engine's refusal: not_ready, its d.why apply_after
        out["named"] = "update.apply: not_ready (apply_after)" in log
        out["state"] = state_file(c.data)
        out["copies"] = runner_copies(c)
        out["version"] = version_of(c.app)
        ok = 2 <= out["refusals"] <= 4 and out["named"] is True and out["state"] == "STAGED" and out["copies"] == [] and out["version"] == "0.1.0"
        report("IM6", ok, str(out))
    finally:
        c.end()
        if r:
            r.close()


def im7():
    """UM-I6: a runner given 0.1.1's disk image (under its store name) with a plan that says 0.1.2: the image's bundle
    says 0.1.1, so code 4; the installed bundle unchanged file for file; nothing left beside it; no image attached; the
    program started again"""
    c = Case("IM7")
    try:
        c.drag("0.1.0")
        before = tree(c.app)
        code, j, cp = c.runner(c.store_image("0.1.1"), "0.1.2")
        log = c.flog()
        named = "the new bundle is version 0.1.1, the plan says 0.1.2: not installed" in log
        same = tree(c.app) == before
        started = bool(wait_for(lambda: pids_under(c.app), 15, 0.1))
        ok = code == 1 and j.get("code") == 4 and named and same and c.beside() == [] and c.mounts() == [] and started and not os.path.isdir(cp)
        report("IM7", ok, f"exit {code}, runner.json code {j.get('code')}, the line {named}, the installed bundle unchanged {same}, beside it {c.beside()}, "
               f"attached {len(c.mounts())}, started again {started}, the copy's folder left {os.path.isdir(cp)}")
    finally:
        c.end()


def im8():
    """UM-I4: while a runner puts 0.1.1 in place over 0.1.0 (its disk image under the store's name), a watcher reading
    DeepNile.app/Contents/Info.plist every millisecond never finds it missing or unreadable, and sees both versions; the
    runner's code 0, the bundle 0.1.1 after, whole; nothing beside it, no image attached, no copy left"""
    c = Case("IM8")
    try:
        c.drag("0.1.0")
        img = c.store_image("0.1.1")
        stop, seen = threading.Event(), {"reads": 0, "missing": 0, "versions": set()}

        def watch():
            p = os.path.join(c.app, "Contents", "Info.plist")
            while not stop.is_set():
                try:
                    with open(p, "rb") as f:
                        seen["versions"].add(plistlib.load(f).get("CFBundleShortVersionString"))
                    seen["reads"] += 1
                except Exception:
                    seen["missing"] += 1
                time.sleep(0.001)
        t = threading.Thread(target=watch, daemon=True)
        t.start()
        code, j, cp = c.runner(img, "0.1.1")
        stop.set()
        t.join(5)
        whole = tree(c.app) == tree(APP["0.1.1"])
        ok = (code == 0 and j.get("code") == 0 and version_of(c.app) == "0.1.1" and whole and seen["missing"] == 0 and seen["reads"] > 100
              and seen["versions"] == {"0.1.0", "0.1.1"} and c.beside() == [] and c.mounts() == [] and not os.path.isdir(cp))
        report("IM8", ok, f"exit {code}, runner.json code {j.get('code')}, the bundle after {version_of(c.app)} (whole {whole}); the watcher: "
               f"{seen['reads']} reads, {seen['missing']} missing, versions seen {sorted(v for v in seen['versions'] if v)}; beside {c.beside()}, "
               f"attached {len(c.mounts())}, the copy's folder left {os.path.isdir(cp)}")
    finally:
        c.end()


def im9():
    """IM9 (round P92, program-spec 77): each bundle declares English and Arabic, so macOS can place the lights for the
    program's own language at its next start: Info.plist's CFBundleLocalizations is exactly en and ar, the development
    region en, and Resources holds an en.lproj and an ar.lproj"""
    out = {}
    for v in VERS:
        try:
            with open(os.path.join(APP[v], "Contents", "Info.plist"), "rb") as f:
                p = plistlib.load(f)
        except Exception as e:
            p = {"unread": str(e)}
        res = os.path.join(APP[v], "Contents", "Resources")
        out[v] = {"locs": p.get("CFBundleLocalizations"), "dev": p.get("CFBundleDevelopmentRegion"),
                  "lproj": sorted(n for n in os.listdir(res) if n.endswith(".lproj")) if os.path.isdir(res) else None}
    ok = all(o["locs"] == ["en", "ar"] and o["dev"] == "en" and o["lproj"] == ["ar.lproj", "en.lproj"] for o in out.values())
    report("IM9", ok, str(out))


# ---------------------------------------------------------------- round P145 (E.14 (m)): the licence texts in the bundle

LIC_SRC = os.path.join(ROOT, "tools", "installer", "licenses")
# P157c: bip39.txt ("all | always" in LICENSES.txt since 10 Dec, plan 12 step 4) was never added here (Windows' IN1 and
# IN17 failed on it in P156)
LIC_MAC = ["DeepNile.txt", "OFL-Cairo.txt", "OFL-JetBrainsMono.txt", "OFL-OpenSans.txt", "bip39.txt", "katex.txt", "monocypher.md"]
LIC_SET = ["blst.txt", "llama.cpp.txt", "llamafile-sgemm.txt", "lz4.txt", "zstd.txt"]


def licences_bad(app, with_set):
    """'' when the bundle's Contents/Resources/licenses is a Mac package's: exactly its texts and their list (none of
    Windows' alone), each text the source folder's bytes, the list naming each once, and no text file of them in
    Contents/MacOS (codesign would take it for code); else what is wrong"""
    folder = os.path.join(app, "Contents", "Resources", "licenses")
    want = sorted(LIC_MAC + (LIC_SET if with_set else []))
    if not os.path.isdir(folder):
        return "no Contents/Resources/licenses"
    have = sorted(os.listdir(folder))
    if have != sorted(want + ["LICENSES.txt"]):
        return "it holds %s" % have
    diff = [n for n in want if read(os.path.join(folder, n), "rb") != read(os.path.join(LIC_SRC, n), "rb")]
    if diff:
        return "not the source's bytes: %s" % diff
    listed = sorted(ln.split(" | ")[0] for ln in (read(os.path.join(folder, "LICENSES.txt")) or "").splitlines() if ln.strip() and not ln.startswith("#"))
    if listed != want:
        return "its list names %s" % listed
    stray = sorted(n for n in os.listdir(os.path.join(app, "Contents", "MacOS")) if n.lower().endswith((".txt", ".md")) or n == "licenses")
    return "in Contents/MacOS: %s" % stray if stray else ""


def im15():
    """IM15 (round P145): each bundle build-app.sh made with no set carries Contents/Resources/licenses: DeepNile's own
    licence and the texts of what the program itself is built on (seven since bip39.txt, P157c), with their list; none of
    the network's, none of Windows' alone, and no text file beside the programs in Contents/MacOS"""
    out = {}
    for v in VERS:
        out[v] = licences_bad(APP[v], False) or "seven texts and their list"
    ok = all(o == "seven texts and their list" for o in out.values())
    report("IM15", ok, str(out))


# ---------------------------------------------------------------- 118 (round P115): a person who is not an administrator

SYSAPP = "/Applications/DeepNile.app"   # put there by mac-prog.sh's word asuser, as the administrator puts it


def admin_why():
    """None when this process is not in the group admin (118.2), else why the case cannot run"""
    try:
        gid = grp.getgrnam("admin").gr_gid
    except KeyError:
        return "no group admin on this system"
    if os.getuid() == 0 or gid in os.getgroups() or os.getgid() == gid:
        return "this process is an administrator's (run by mac-prog.sh's word asuser, as dntest)"
    return None


def stop_under(folder):
    for sig, wait in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
        for p in pids_under(folder):
            try:
                os.kill(p, sig)
            except OSError:
                pass
        if wait_for(lambda: not pids_under(folder), wait, 0.1):
            return


def im11():
    """93.2's named case (UM-I2, program-spec 118.2): the frame of /Applications/DeepNile.app (0.1.0, put there by an
    administrator) run by a person who is not one, the mirror serving 0.1.1: /Applications not writable by them; the
    engine finds 0.1.1 and stays STAGED; the frame asks nothing at its calm moments; the page's Restart to update gets
    the line naming why; nothing kept for a rollback; no runner copy; the bundle unchanged"""
    why = admin_why()
    if why:
        report("IM11", False, "not run: " + why)
        return
    if version_of(SYSAPP) != "0.1.0" or bundle_id(SYSAPP) != "org.deepnile.app":
        report("IM11", False, f"not run: {SYSAPP} is not the lab's 0.1.0 bundle (version {version_of(SYSAPP)})")
        return
    c = Case("IM11")
    r = None
    try:
        before = tree(SYSAPP)
        same_before = before == tree(APP["0.1.0"])
        writable = os.access(os.path.dirname(SYSAPP), os.W_OK)
        r = mirror()
        r.release(82, logged=True, path="macos/DeepNile-0.1.1-arm64.dmg", payload=DMG["0.1.1"])
        c.frame(SYSAPP, "--update-calm-s", "0", "--engine-args", eargs(r))
        ch = chan_of(c.data)
        checked = None
        if ch:
            first_done(ch)
            checked = ch.call("update.check", timeout=60)["r"]["state"]
            ch.close()
        time.sleep(6)   # three of the frame's polls (2 s in a test): an installed frame would have asked by now
        ready = page_ready(c.data)
        sent = ready and hook_js(c.data, "window.webkit.messageHandlers.dn.postMessage(JSON.stringify({shell: 'update_now'})); return true;").get("ok")
        words = "this program is not installed (this user cannot replace it (its folder is not writable))"
        said = bool(wait_for(lambda: words in c.flog(), 20, 0.2))
        time.sleep(2)
        log = c.flog()
        asked = "the owner asked to restart to update" in log
        kept = sorted(os.path.basename(x) for x in glob.glob(os.path.join(c.store, "DeepNile-*")))
        ij = installed_json(c)
        copies = runner_copies(c)
        stop_under(SYSAPP)
        unchanged = tree(SYSAPP) == before
        ok = (ch is not None and not writable and same_before and checked == "STAGED" and state_file(c.data) == "STAGED" and asked and said
              and "update.apply asked" not in log and not kept and not ij and not copies and unchanged)
        report("IM11", ok, f"/Applications writable by this person {writable}; the bundle 0.1.0's {same_before}; the channel {ch is not None}; "
               f"checked {checked}, the engine after {state_file(c.data)}; the page's restart sent {sent}, heard {asked}, the line naming why {said}; "
               f"asked nothing {'update.apply asked' not in log}; kept {kept or 'nothing'}, installed.json {ij or 'none'}; runner copies {copies}; "
               f"the bundle unchanged {unchanged}")
    finally:
        stop_under(SYSAPP)
        c.end()
        if r:
            r.close()


def im12():
    """93.2's way out (program-spec 118.2): a person who is not an administrator installs into their own ~/Applications:
    IM2's whole path, as that person"""
    why = admin_why()
    if why:
        report("IM12", False, "not run: " + why)
        return
    o = update_case("IM12", False)
    report("IM12", applied_ok(o), str(o))


# ---------------------------------------------------------------- 119 (round P116): LaunchServices told after an update

LSREG = "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"


def ls_paths(ident="org.deepnile.app"):
    """the bundles LaunchServices holds for an identifier, their real paths, asked by a fresh child each time (P157m: a
    process keeps its first view of LaunchServices' database and, with no run loop, may never hear of a change made by
    another process; P157's Mac run saw the runner's registration with status 0 and never the path)"""
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "--ls-paths", ident], capture_output=True, text=True, timeout=30)
    return [ln for ln in r.stdout.splitlines() if ln.startswith("/")]


def ls_paths_here(ident="org.deepnile.app"):
    """LSCopyApplicationURLsForBundleIdentifier in this process (the child's half of ls_paths)"""
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cs = ctypes.CDLL("/System/Library/Frameworks/CoreServices.framework/CoreServices")
    vp = ctypes.c_void_p
    cf.CFStringCreateWithCString.restype, cf.CFStringCreateWithCString.argtypes = vp, [vp, ctypes.c_char_p, ctypes.c_uint32]
    cs.LSCopyApplicationURLsForBundleIdentifier.restype, cs.LSCopyApplicationURLsForBundleIdentifier.argtypes = vp, [vp, vp]
    cf.CFArrayGetCount.restype, cf.CFArrayGetCount.argtypes = ctypes.c_long, [vp]
    cf.CFArrayGetValueAtIndex.restype, cf.CFArrayGetValueAtIndex.argtypes = vp, [vp, ctypes.c_long]
    cf.CFURLGetFileSystemRepresentation.restype = ctypes.c_bool
    cf.CFURLGetFileSystemRepresentation.argtypes = [vp, ctypes.c_bool, ctypes.c_char_p, ctypes.c_long]
    cf.CFRelease.restype, cf.CFRelease.argtypes = None, [vp]
    name = cf.CFStringCreateWithCString(None, ident.encode(), 0x08000100)   # kCFStringEncodingUTF8
    arr = cs.LSCopyApplicationURLsForBundleIdentifier(name, None)
    cf.CFRelease(name)
    out = []
    if arr:
        buf = ctypes.create_string_buffer(4096)
        for i in range(cf.CFArrayGetCount(arr)):
            if cf.CFURLGetFileSystemRepresentation(cf.CFArrayGetValueAtIndex(arr, i), True, buf, 4096):
                out.append(os.path.realpath(buf.value.decode("utf-8", "replace").rstrip("/")))
        cf.CFRelease(arr)
    return out


def ls_record(path):
    """LaunchServices' record of one bundle path (119.5): its version and the POSIX second of its registration, read from
    lsregister -dump (the blocks whose path: line is the real path; of two, the newest registration: a bundle swapped
    out may leave its old record a while); (None, None) when no record names it"""
    real = os.path.realpath(path)
    r = subprocess.run([LSREG, "-dump"], capture_output=True, timeout=120)
    found = []
    for blk in re.split(r"\n-{20,}\n", r.stdout.decode("utf-8", "replace")):
        lines = blk.splitlines()
        if any(ln.startswith("path:") and (real + " (") in ln for ln in lines):
            v = [ln.split()[1] for ln in lines if ln.startswith("version:")]
            g = [re.search(r"POSIX (\d+)", ln) for ln in lines if ln.startswith("reg date:")]
            found.append(((int(g[0].group(1)) if g and g[0] else 0), (v[0] if v else None)))
    if not found:
        return None, None
    t, v = max(found)
    return v, (t or None)


def vnorm(v):
    """a version with its trailing ".0" parts left out (LaunchServices writes 0.1.0 as 0.1)"""
    parts = (v or "").split(".")
    while len(parts) > 1 and parts[-1] == "0":
        parts.pop()
    return ".".join(parts)


def im13():
    """119.5 (LS-I1; P157m): 93.5's step 6 in a test, as far as a test can show it while step 8 starts the program again:
    the case under the home; 0.1.0 not listed after its drag; a frame's own start registers it (the system's check-in,
    said, not counted for step 6); a runner with 0.1.1's image and --test-ls: code 0, 0.1.1 in place, step 6's line with
    status 0, step 8's line, and within 10 s the record 0.1.1 registered not before the runner's start; taken out at the
    end (lsregister -u), no longer listed"""
    # under the home, not /tmp: LaunchServices registers a bundle under /tmp but never lists it for its identifier
    # (mac-prog.sh's lsprobe, 11 Dec); a short parent keeps the case's socket paths under macOS's 104 bytes
    c = Case("IM13", parent=os.path.expanduser("~/lab/dnim"))
    real = os.path.realpath(c.app)
    try:
        c.drag("0.1.0")
        before = real in ls_paths()
        c.frame(None, "--engine-args", "--test")
        up = bool(wait_for(lambda: " ENGINE up" in c.flog(), 60, 0.2))
        c.stop_all()
        after_frame = bool(wait_for(lambda: real in ls_paths(), 10, 0.5))
        v_frame, _ = ls_record(c.app)
        t0 = int(time.time())
        code, j, cp = c.runner(c.store_image("0.1.1"), "0.1.1", "--test-ls")
        log = c.flog()
        told = "LaunchServices told the bundle changed (status 0)" in log
        again = "the installed program started again" in log
        rec = [(None, None)]

        def renewed():
            rec[0] = ls_record(c.app)
            return vnorm(rec[0][0]) == "0.1.1" and (rec[0][1] or 0) >= t0 - 1
        after = bool(wait_for(renewed, 10, 1.0))
        c.stop_all()
        subprocess.run([LSREG, "-u", c.app], capture_output=True)
        gone = bool(wait_for(lambda: real not in ls_paths(), 10, 0.25))
        ok = (not before and up and code == 0 and j.get("code") == 0 and version_of(c.app) == "0.1.1" and told and again
              and after and gone and not os.path.isdir(cp))
        report("IM13", ok, f"the drag listed {before}; a frame's own start (its engine up {up}): listed {after_frame}, the record "
               f"{v_frame} (the system's check-in, not step 6's); the runner: exit {code}, runner.json code {j.get('code')}, the "
               f"bundle {version_of(c.app)}, step 6's line (status 0) {told}, step 8's line {again}; the record then "
               f"{rec[0][0]}, registered {'not before' if (rec[0][1] or 0) >= t0 - 1 else 'before'} the runner's start: "
               f"{after}; taken out, gone {gone}; the copy's folder left {os.path.isdir(cp)}")
    finally:
        c.stop_all()
        subprocess.run([LSREG, "-u", c.app], capture_output=True)   # LS-I1, whatever happened above
        c.end()


# ---------------------------------------------------------------- 98.9 (round P98): a release's set in the bundle; sign-set.sh

SIGNSET = os.path.join(ROOT, "tools", "installer", "mac", "sign-set.sh")
STAGE = os.path.join(ROOT, "tools", "installer", "stage_net.py")
CODE = ("libggml-base.0.dylib", "mt-block", "mt-node")
SETDATA = (("exam-share.txt", b"150:50:50:5000:2000\n"), ("beacon.json", b'{"beacon": "a test"}\n'), ("decoy-seed.txt", b"a test decoy seed\n"))


def clang(*args):
    r = subprocess.run(["clang", "-arch", "arm64"] + list(args), capture_output=True, text=True)
    assert r.returncode == 0, "clang %s: %s" % (" ".join(args), (r.stdout + r.stderr)[-400:])


def mac_set(w, marks):
    """a set built with clang under P97's rules: libggml-base.0.dylib (@rpath), mt-block linked to it with the LC_RPATH
    @executable_path, mt-node a real program that runs this Python with fake_node.py's words (the profile's argv); the
    release profile at 0.1.0, the three data files; FILES.txt beside the set. Returns (the set, FILES.txt)"""
    src, S = os.path.join(w, "src"), os.path.join(w, "set")
    os.makedirs(src)
    os.makedirs(S)
    os.makedirs(marks, exist_ok=True)
    with open(os.path.join(src, "lib.c"), "w") as f:
        f.write("int ggml_base_test(void) { return 42; }\n")
    with open(os.path.join(src, "block.c"), "w") as f:
        f.write("extern int ggml_base_test(void);\nint main(void) { return ggml_base_test() == 42 ? 0 : 1; }\n")
    with open(os.path.join(src, "node.c"), "w") as f:
        f.write("#include <stdio.h>\n#include <unistd.h>\n#define PY %s\n"
                "int main(int argc, char ** argv) { (void) argc; argv[0] = (char *) PY; execv(PY, argv); perror(PY); return 127; }\n"
                % json.dumps(os.path.realpath(sys.executable)))
    clang("-dynamiclib", "-install_name", "@rpath/libggml-base.0.dylib", "-o", os.path.join(S, "libggml-base.0.dylib"), os.path.join(src, "lib.c"))
    clang("-o", os.path.join(S, "mt-block"), os.path.join(src, "block.c"), os.path.join(S, "libggml-base.0.dylib"), "-Wl,-rpath,@executable_path")
    clang("-o", os.path.join(S, "mt-node"), os.path.join(src, "node.c"))
    p = json.load(open(os.path.join(ROOT, "tools", "release", "profile.json"), encoding="utf-8"))
    p["release"] = "0.1.0"
    for ch in p["children"]:
        if ch["role"] == "node":
            ch["argv"] = [os.path.join(ROOT, "tools", "engine", "test", "fake_node.py"), "normal", marks, ch["version"]]
    with open(os.path.join(S, "profile.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False)
    for n, b in SETDATA:
        with open(os.path.join(S, n), "wb") as f:
            f.write(b)
    files = os.path.join(w, "FILES.txt")
    with open(files, "w", encoding="utf-8") as f:
        f.write("# a test set (program-spec 98.9)\n")
        for n in ("mt-block", "libggml-base.0.dylib", "exam-share.txt", "beacon.json", "decoy-seed.txt"):
            f.write("%s %d %s built\n" % (n, os.path.getsize(os.path.join(S, n)), sha(os.path.join(S, n))))
    return S, files


def sign_set(S, files, ident):
    r = subprocess.run(["bash", SIGNSET, S, files, ident], capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def sums(d):
    return {n: sha(os.path.join(d, n)) for n in sorted(os.listdir(d))}


def sig_flags(p):
    out = subprocess.run(["codesign", "-dv", "--verbose=4", p], capture_output=True, text=True).stderr
    m = [ln for ln in out.splitlines() if "flags=" in ln]
    return m[0].split("(", 1)[1].split(")")[0].split(",") if m and "(" in m[0] else []


def team_binary(to):
    """a third-party app's program, signed by its team, as a thin arm64 file at `to` (lipo); None when this Mac has none"""
    for p in sorted(glob.glob("/Applications/*.app/Contents/MacOS/*")):
        try:
            if not os.path.isfile(p) or os.path.getsize(p) > 30 << 20:
                continue
            info = subprocess.run(["codesign", "-dv", "--verbose=4", p], capture_output=True, text=True).stderr
            team = [ln.split("=", 1)[1] for ln in info.splitlines() if ln.startswith("TeamIdentifier=")]
            if not team or team[0] == "not set":
                continue
            archs = subprocess.run(["lipo", "-archs", p], capture_output=True, text=True).stdout.split()
            if "arm64" not in archs:
                continue
            if archs == ["arm64"]:
                shutil.copyfile(p, to)
            elif subprocess.run(["lipo", "-thin", "arm64", p, "-output", to], capture_output=True).returncode != 0:
                continue
            if subprocess.run(["codesign", "--verify", "--strict", to], capture_output=True).returncode == 0:
                return to
        except OSError:
            continue
    return None


def ss1():
    """98.9's SS1 (round P98): sign-set.sh with the ad-hoc identity "-" signs the set's code files (the library first) with
    the hardened runtime, rewrites FILES.txt with each signed line's new size and SHA-256 and its unsigned line kept as a
    "# unsigned" comment, and leaves the data files' bytes unchanged; the package's own check passes on the result; a
    second run signs nothing and changes nothing. Refused with nothing changed: an identity with no certificate (codesign
    fails), an identity not in the Developer ID form, FILES.txt inside the set, and a file of another team (a third-party
    app's arm64 slice standing as mt-node; NOT RUN on a Mac without such an app)"""
    w = tempfile.mkdtemp(prefix="dnim-ss1-", dir="/tmp")
    out = {}
    try:
        S, F = mac_set(w, os.path.join(w, "marks"))
        before, fbefore = sums(S), read(F)
        code, text = sign_set(S, F, "-")
        after, fafter = sums(S), read(F)
        order = [ln.split(":")[0] for ln in text.splitlines() if ln.endswith("..") or ": signed," in ln]
        lines = fafter.splitlines() if fafter else []
        want_lines = ["# a test set (program-spec 98.9)"]
        for ln in fbefore.splitlines()[1:]:
            n = ln.split()[0]
            if n in CODE:
                want_lines += ["# unsigned " + ln, "%s %d %s signed" % (n, os.path.getsize(os.path.join(S, n)), after[n])]
            else:
                want_lines.append(ln)
        out["a"] = {"code": code, "order": order, "code changed": all(after[n] != before[n] for n in CODE),
                    "data same": all(after[n] == before[n] for n in after if n not in CODE),
                    "flags": all("runtime" in sig_flags(os.path.join(S, n)) and "adhoc" in sig_flags(os.path.join(S, n))
                                 and "linker-signed" not in sig_flags(os.path.join(S, n)) for n in CODE),
                    "FILES.txt": lines == want_lines, "left beside": [n for n in os.listdir(w) if n.startswith(".sign-set-")]}
        st = os.path.join(w, "stage-out")
        os.makedirs(st)
        r = subprocess.run(["python3", STAGE, "--form", "macos-arm64", "--version", "0.1.0", "--set", S, "--set-files", F, "--out", st],
                           capture_output=True, text=True)
        out["a"]["stage"] = r.returncode
        a_ok = (code == 0 and order[:1] == ["libggml-base.0.dylib"] and sorted(order) == sorted(CODE) and out["a"]["code changed"]
                and out["a"]["data same"] and out["a"]["flags"] and out["a"]["FILES.txt"] and not out["a"]["left beside"] and r.returncode == 0)
        code2, text2 = sign_set(S, F, "-")
        b_ok = code2 == 0 and "signed 0 files" in text2 and sums(S) == after and read(F) == fafter
        out["b"] = {"code": code2, "same": sums(S) == after and read(F) == fafter}
        rows = []
        for name, ident, files, word in (("no certificate", "Developer ID Application: Nobody Here (ABCDE12345)", F, "STOP codesign:"),
                                         ("not the form", "someone", F, "STOP the identity:"),
                                         ("FILES.txt in the set", "-", os.path.join(S, "FILES.txt"), "STOP FILE (BN-I2)")):
            if files != F:
                shutil.copyfile(F, files)
            c3, t3 = sign_set(S, files, ident)
            if files != F:
                os.remove(files)
            rows.append((name, c3 == 2 and word in t3 and sums(S) == after and read(F) == fafter
                         and not [n for n in os.listdir(w) if n.startswith(".sign-set-")], t3.splitlines()[-1][:140] if t3 else ""))
        c_ok = all(ok for _, ok, _ in rows)
        out["c"] = rows
        w2 = os.path.join(w, "other")
        os.makedirs(w2)
        S2, F2 = mac_set(w2, os.path.join(w2, "marks"))
        if team_binary(os.path.join(w2, "node-of-a-team")):
            os.replace(os.path.join(w2, "node-of-a-team"), os.path.join(S2, "mt-node"))
            b2, f2 = sums(S2), read(F2)
            c4, t4 = sign_set(S2, F2, "-")
            d_ok = c4 == 2 and "STOP another team: mt-node (team" in t4 and "nothing was signed" in t4 and sums(S2) == b2 and read(F2) == f2
            out["d"] = {"code": c4, "same": sums(S2) == b2 and read(F2) == f2}
        else:
            d_ok, out["d"] = True, "NOT RUN: no third-party app's arm64 program on this Mac"
        report("SS1", a_ok and b_ok and c_ok and d_ok, str(out))
    except AssertionError as x:
        report("SS1", False, "%s; %s" % (out, x))
    finally:
        shutil.rmtree(w, ignore_errors=True)


def im10():
    """98.9 (round P98; the spec named it IM9, which P92's localizations hold): a set built with clang, signed by
    sign-set.sh ("-") before its targets are made (MB-I2), and its metadata signed by test keys: build-app.sh with --set,
    --set-files and --metadata splits it (code in Contents/MacOS beside the frame and the engine, the data, the profile
    and the metadata in Contents/Resources, byte for byte; no FILES.txt, no mt-card), and refuses --set without
    --set-files and P82's positional NETWORK_BIN_DIR before making anything; the bundle's own dn-engine (--test --data),
    offline, takes its first trust from Resources and finds its check ok with every set file hashed at its place, its
    profile signed, and mt-node up from the bundle's profile"""
    import engtest
    import test_update as TU
    from engtest import bin_targets
    w = tempfile.mkdtemp(prefix="dnim-im10-", dir="/tmp")
    out, R, e = {}, None, None
    try:
        S, F = mac_set(w, os.path.join(w, "marks"))
        code, text = sign_set(S, F, "-")
        assert code == 0, "sign-set.sh: " + text[-300:]
        R = TU.Repo()
        MD = os.path.join(w, "meta")
        os.makedirs(MD)
        shutil.copyfile(R.root, os.path.join(MD, "root.json"))
        t, s, ts = (os.path.join(MD, x) for x in ("targets.json", "snapshot.json", "timestamp.json"))
        bin_targets(t, S, "0.1.0", "macos-arm64", version=1)
        R.rel("sign", "--file", t, "--key", R.kp("targets"))
        R.rel("snapshot", "--targets", t, "--out", s, "--version", "1"); R.rel("sign", "--file", s, "--key", R.kp("snapshot"))
        R.rel("timestamp", "--snapshot", s, "--out", ts, "--version", "1", "--days", "7"); R.rel("sign", "--file", ts, "--key", R.kp("timestamp"))
        m0 = os.path.join(APP["0.1.0"], "Contents", "MacOS")
        ba = os.path.join(ROOT, "tools", "installer", "mac", "build-app.sh")
        base = ["bash", ba, os.path.join(w, "app"), "0.1.0", os.path.join(m0, "DeepNile"), os.path.join(m0, "dn-engine")]
        r1 = subprocess.run(base + ["--set", S], capture_output=True, text=True)
        r2 = subprocess.run(base + [S], capture_output=True, text=True)
        out["refused"] = (r1.returncode == 2 and "--set and --set-files go together" in r1.stdout and r2.returncode == 2
                          and "NETWORK_BIN_DIR is gone" in r2.stdout and not os.path.exists(os.path.join(w, "app")))
        r3 = subprocess.run(base + ["--set", S, "--set-files", F, "--metadata", MD], capture_output=True, text=True)
        out["built"] = r3.returncode
        assert r3.returncode == 0, "build-app.sh: " + (r3.stdout + r3.stderr)[-400:]
        C = os.path.join(w, "app", "DeepNile.app", "Contents")
        mac, res = os.path.join(C, "MacOS"), os.path.join(C, "Resources")
        want = {n: (os.path.join(mac if (n.find(".") < 0 or n.endswith(".dylib")) else res, n), os.path.join(S, n)) for n in os.listdir(S)}
        want.update({n: (os.path.join(res, n), os.path.join(MD, n)) for n in os.listdir(MD)})
        bad = [n for n, (a, b) in want.items() if read(a, "rb") != read(b, "rb")]
        out["MacOS"] = sorted(os.listdir(mac))
        out["split"] = (not bad and out["MacOS"] == sorted(["DeepNile", "dn-engine", "libggml-base.0.dylib", "mt-block", "mt-node"])
                        and not glob.glob(os.path.join(w, "app", "**", "FILES.txt"), recursive=True))
        if bad:
            out["bad"] = bad
        out["licences"] = licences_bad(os.path.join(w, "app", "DeepNile.app"), True) or "twelve texts and their list"   # P145: with the set (P157c: twelve, bip39.txt)
        keep = engtest.EXE
        engtest.EXE = os.path.join(mac, "dn-engine")
        try:
            # --profile: a test's engine reads no profile without it (52); its Resources' own, so its signature is checked,
            # named as the engine names its own folder (macOS gives the engine /private/tmp for /tmp)
            e = engtest.Engine(scale=0.05, extra=["--profile", os.path.join(os.path.realpath(res), "profile.json")])
            e.start()
        finally:
            engtest.EXE = keep
        c = e.chan()
        ck = wait_for(lambda: c.call("state.get")["r"].get("check"), 30) or {}
        out["check"] = {k: v for k, v in ck.items() if k != "card"}
        up = wait_for(lambda: any(x["name"] == "mt-node" and x["state"] == "up" for x in c.call("state.get")["r"]["children"]), 30)
        out["mt-node up"] = bool(up)
        c.close()
        log = e.log()
        m = [x for x in log.splitlines() if "CHECK ok (" in x]
        n = len(os.listdir(S))
        out["ok line"] = m[-1].split("CHECK ", 1)[1][:90] if m else None
        out["profile signed"] = "PROFILE signed: release 0.1.0" in log
        if not out["mt-node up"] or not out["profile signed"]:   # the engine's own lines about the profile and the node
            out["engine"] = [x.split(" ", 1)[-1][:200] for x in log.splitlines() if "PROFILE" in x or "mt-node" in x][:5]
        out["first trust"] = read(os.path.join(e.data, "updates", "metadata", "root.json"), "rb") == read(os.path.join(MD, "root.json"), "rb")
        ok_line = bool(m) and m[-1].split("CHECK ", 1)[1].startswith("ok (%d files; %d hashed" % (n, n))
        ok = (out["refused"] and out["split"] and out["check"] == {"state": "ok", "why": None, "files": []} and out["mt-node up"]
              and ok_line and out["profile signed"] and out["first trust"] and out["licences"] == "twelve texts and their list")
        report("IM10", ok, str(out))
    except AssertionError as x:
        report("IM10", False, "%s; %s" % (out, x))
    finally:
        if e:
            e.close()
        if R:
            R.close()
        shutil.rmtree(w, ignore_errors=True)


# ---------------------------------------------------------------- 137.4 (round P142; the bundle's of P139): the invite link's scheme

def im14():
    """IM14 (program-spec 137.4): each bundle names the scheme of an invite link, so LaunchServices gives a pressed
    `deepnile://friend/<the code>` to DeepNile: Info.plist's CFBundleURLTypes holds one type, its CFBundleURLSchemes
    exactly `deepnile` (the one scheme, in small letters; the suite's own `deepnile-test` is Windows' alone), with a name
    under the bundle's own identifier and the role Viewer; the template the bundle is made from says the same. What
    the program does with an address is the frame's suite's (test_shell_mac.py), not this file's"""
    out = {}
    for v in VERS:
        try:
            with open(os.path.join(APP[v], "Contents", "Info.plist"), "rb") as f:
                p = plistlib.load(f)
        except Exception as e:
            p = {"unread": str(e)}
        types = p.get("CFBundleURLTypes")
        one = types[0] if isinstance(types, list) and len(types) == 1 and isinstance(types[0], dict) else {}
        out[v] = {"types": len(types) if isinstance(types, list) else None, "schemes": one.get("CFBundleURLSchemes"),
                  "name": one.get("CFBundleURLName"), "role": one.get("CFBundleTypeRole"), "id": p.get("CFBundleIdentifier")}
    try:   # the template itself, as the repository holds it (its version's mark is a plain string to plistlib)
        with open(os.path.join(ROOT, "tools", "installer", "mac", "Info.plist.in"), "rb") as f:
            t = plistlib.load(f).get("CFBundleURLTypes")
        tmpl = [x.get("CFBundleURLSchemes") for x in t] if isinstance(t, list) else None
    except Exception as e:
        tmpl = "unread: %s" % e
    ok = tmpl == [["deepnile"]] and all(o["types"] == 1 and o["schemes"] == ["deepnile"] and o["role"] == "Viewer" and bool(o["id"])
                                        and isinstance(o["name"], str) and o["name"].startswith(o["id"] + ".") for o in out.values())
    report("IM14", ok, "the bundles: %s; the template's schemes %s" % (out, tmpl))


TESTS = {"IM1": im1, "IM2": im2, "IM3": im3, "IM4": im4, "IM5": im5, "IM6": im6, "IM7": im7, "IM8": im8, "IM9": im9, "IM10": im10, "IM13": im13, "IM14": im14, "IM15": im15, "SS1": ss1}
AS_USER = {"IM11": im11, "IM12": im12}   # only when named (118.2)

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--ls-paths":   # ls_paths' child (P157m): one fresh view of LaunchServices
        print("\n".join(ls_paths_here(sys.argv[2])))
        sys.exit(0)
    for v in VERS:
        if not (os.path.isdir(APP[v]) and os.path.isfile(DMG[v])):
            sys.exit("no %s or its disk image under DN_INST_OUT (build-app.sh first)" % v)
    sys.exit(run(dict(TESTS, **AS_USER), sys.argv[:1] + (sys.argv[1:] or list(TESTS))))
