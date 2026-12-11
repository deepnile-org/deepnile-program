#!/usr/bin/env python3
"""DeepNile as a system package on Linux (docs/program-spec.md 99; round P99). Runs with tools/release/.venv's Python
(test_update.py's test keys and mirror: dn_release.py and the reference need python-tuf), as test_update.py does.

The engine's side (any system: dn-engine's own code; on Windows and in WSL as dn):
SY14 --verify-package against the test mirror and keys: ok from a file and from the standard input; refused no_target,
     length, hash, bad_version, not_found, log_missing and halted; cannot_ask expired and no_answer; each with its exit
     code, one line, no log and nothing left in the temporary folder (99.5)
SY15 the engine in a release folder with installed-by deb: the refresh finds 0.1.1: available, CURRENT, nothing in the
     store, update.apply and update.yes refused not_ready (system); without installed-by the same release is STAGED (42);
     another word is `system`; a halt of the running version keeps a child that ended down, and holds from the next
     start by the kept root (99.6); 128.6 (P129): --sys-check-file's record in update.get's sys_check, one problem
     report for a refused record's `at`, none for cannot_ask, no record for a bad file or a version not newer
SY16 the folder: .changing gives changing and no child starts; a new release.txt under .changing stays changing, then
     changed (folder_to) when it goes, the running child kept and one that ends not started again; release.txt gone
     gives removed: the children asked to stop, the engine ends, and on Linux its start at sign-in entry naming the
     removed program is removed while another one is kept (99.6)
SY19 --verify-index (128.3, P129): a vouched pair ok; another sha256, another size, no target, a halted version each
     refused with its word; three pairs one line each in order; malformed pairs refused bad_version (alone: no mirror
     asked); at most 16; no mirror: cannot_ask; each run's exit code and nothing left in the temporary folder

The packages' side (Linux, WSL's test distributions; tools/installer/test/run_syspkg_linux.ps1 runs them in order, each
where its tools are, with DN_SY_WORK a folder the distributions share and DN_SY_STAGE build.sh's stage):
SY1  (Ubuntu, a user) the .deb: its files the stage's byte for byte plus 99.1's, their modes and owners; the control's
     fields, conffiles, the scripts; Depends (100's libcurl and libssl lines); the build's refusals leave nothing (99.8)
SY2  (Fedora, a user) the .rpm: the same; rpm -K with the key and without it; an unsigned copy refused; Requires,
     Recommends, the .repo the one config file; the scriptlets; 100's two Requires, and no libcurl, libcrypto or libssl
     named by the build's own reading (LIB-I3)
SY3  (Ubuntu, a user) apt's repositories: apt-get update over the package's own source passes; a changed index, a
     Release by another key, one with no signature and one past its Valid-Until each refused; the newest three kept
SY4  (Fedora, a user) dnf's repositories: makecache passes; repomd.xml.asc by another key, or none, refused
SY5  (Ubuntu, root) 0.1.0 installed by apt from the repository: the files, the entry, the icons, the source with its key,
     the hook; the engine's selftest; nothing of SY-I1's; 128.2: the pins file allows 0.1.0 alone
SY21 (root; after SY5) 128: the check's mirror silent: apt-get update ends 0, 0.1.1 kept out, the record cannot_ask;
     the mirror back: the next update allows it
SY6  (root) 0.1.1 in the repository and the test mirror's targets: apt-get update allows it (128.3), apt-get upgrade
     installs it, the check's ok shown
SY7  (root) 0.1.2 not in the targets (changed by P129): apt-get update keeps it out with its record (refused
     no_target, index); the upgrade ends 0 with the other package's update, no hold needed
SY20 (root; after SY7) 128.4: 0.1.2 vouched for (not asked again within 6 hours, allowed after them), then halted: the
     gate stops one upgrade and keeps it out, the next upgrade goes through
SY8  (root) SY-I3: the engine unrunnable: an apt run without DeepNile passes; apt-get update ends 0 with 0.1.2 kept
     out (cannot_ask); 0.1.2 as a local file refused at the gate (no_engine, the record at the install); the removal
     passes
SY9  (root) the removal: the files gone, the pins file and the state too (128.2, 128.5), the source kept (with its
     key: apt update passes over it) until the purge, no home touched, no user added
SY10-SY13 (Fedora, root) SY5-SY9's install, checked upgrade, refused version and removal with dnf5; 128.7 (P129): the
     gate's record at the install (refused, and cannot_ask no_engine), the state gone with the removal; 131 (P133):
     SY12's makecache keeps 0.1.2 out (the keep-out file, the record at the index), so the next upgrade takes the other
     package's update alone; SY13 begins with no keep-out file, and the removal takes it
SY22 (Fedora, root; after SY12) 131.3: the run that meets 0.1.2 first (no keep-out file, no verdicts) stops once at the
     gate with the .deb's words and the record at the install; the next upgrade takes the other's update
SY17 (a user) the frame: a per-user install's dn-shell is exec'd (HANDOVER); a link, a file that cannot run or no
     record: no hand-over; the first run's start at sign-in entry, never again once the engine has run (99.7);
     105.3: AppArmor's restriction (the test switch): the user's dn-shell never started; its check refused: no hand-over
SY18 (root, Ubuntu; after SY9) program-spec 127.1: a manager that read 50deepnile before the purge (a lab's file
     holding its line): an install of the other package ends 0; the line as before P126: 100 with error code 127;
     128.3: its update line held too: apt-get update ends 0, and 100 without its `|| true`
LB2  (Ubuntu, Fedora, Arch; a user) program-spec 100: the Ubuntu-built engine names no libcurl, libcrypto or libssl;
     its selftest passes naming the libcrypto the system's libcurl needs; running, it maps that one alone (LIB-I1, I3)
SB6  (Ubuntu, a user) program-spec 105.5: the .deb's AppArmor profile, a conffile; postinst and postrm's steps run
     as copies with stubs; apparmor_parser reads it (round P103d); 127.2's call to a running PackageKit (P126);
     128.2's pins step at configure and the removal of the pins file and the state (P129)
SB7  (Ubuntu, a user) program-spec 128.3-128.5: pkgcheck.sh's index check, pins step and the gate's take-out, as a copy
     with stubs and a stand-in engine (no root, no network); the verdicts of one second (P129b)
SB8  (Fedora, a user) program-spec 131: pkgcheck.sh's rpm index check from made dnf caches (gzip and zstd primaries),
     the keep-out file, the gate's refusal adding to it and the %post step, as SB7's copy with stubs (round P133)
LB3  (Ubuntu, root for the mount) libcrypto.so.3 and libssl.so.3 hidden in a mount namespace: the engine ends with
     code 5 and its REFUSED line, its selftest fails naming both (LIB-I2)
  python tools/installer/test/test_syspkg.py [SY14 ...]
"""
import atexit
import email.utils
import gzip
import hashlib
import http.server
import io
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
import engtest   # noqa: E402
from engtest import WIN, alive, report, run, tempdir, wait_for   # noqa: E402
import test_update as TU   # noqa: E402

ENGINE = os.environ.get("DN_ENGINE") or os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p99b" + (".exe" if WIN else ""))
DEB = "linux/deepnile_%s_amd64.deb"
RPM = "linux/deepnile-%s-1.x86_64.rpm"
R = None


def repo():
    global R
    if R is None:
        R = TU.Repo()
    return R


def pkg_file(r, name, body):
    p = os.path.join(r.T, name)
    with open(p, "wb") as f:
        f.write(body)
    return p


# ---------------------------------------------------------------- SY14: the release keys' check of a package (99.5)
def verify(target, kind, version, mirror, root, stdin=None, extra=()):
    """dn-engine --verify-package: (exit, its one line, what it left in its temporary folder, whether a log was made);
    --data names an empty folder only so that an engine without the switch could never reach a real one"""
    t, data = tempdir("dn-sy-tmp-"), tempdir("dn-sy-data-")
    env = dict(os.environ)
    env.update({"TMP": t, "TEMP": t} if WIN else {"TMPDIR": t})
    args = [ENGINE, "--test", "--data", data, "--update-mirror", mirror, "--update-root", root,
            "--verify-package", target, "--kind", kind, "--version", version] + list(extra)
    r = subprocess.run(args, input=stdin if stdin is not None else b"", capture_output=True, env=env, timeout=150, **TU.NOWIN)
    out = r.stdout.decode("utf-8", "replace").strip()
    left = sorted(os.listdir(t))
    made = os.listdir(data) if os.path.isdir(data) else []
    shutil.rmtree(t, ignore_errors=True); shutil.rmtree(data, ignore_errors=True)
    return r.returncode, out, left, made


def sy14():
    r = repo()
    body = b"a test package standing for deepnile 0.1.1, not a real one\n" * 300
    pf = pkg_file(r, "deepnile_0.1.1_amd64.deb", body)
    r.release(1, ver="0.1.1", path=DEB % "0.1.1", payload=pf, logged=True)
    sha12 = hashlib.sha256(body).hexdigest()[:12]
    other = pkg_file(r, "other.deb", bytes(b ^ 1 for b in body))
    short = pkg_file(r, "short.deb", body[:-5])
    cases, bad = [], []

    def case(name, want_code, want_start, *a, **k):
        code, line, left, made = verify(*a, **k)
        ok = code == want_code and line.startswith(want_start) and "\n" not in line and not left and not made
        cases.append((name, ok))
        if not ok:
            bad.append("%s: exit %s, %r, left %s, made %s" % (name, code, line[:160], left, made))

    case("ok", 0, "ok 0.1.1 " + sha12, pf, "deb", "0.1.1", r.url, r.root)
    case("ok from the input", 0, "ok 0.1.1 " + sha12, "-", "deb", "0.1.1", r.url, r.root, stdin=body)
    case("no_target", 1, "refused no_target", pf, "deb", "0.1.2", r.url, r.root)
    case("the rpm's name for a deb", 1, "refused no_target", pf, "rpm", "0.1.1", r.url, r.root)
    case("length", 1, "refused length", short, "deb", "0.1.1", r.url, r.root)
    case("length from the input", 1, "refused length", "-", "deb", "0.1.1", r.url, r.root, stdin=body + b"x")
    case("hash", 1, "refused hash", other, "deb", "0.1.1", r.url, r.root)
    case("bad_version", 1, "refused bad_version", pf, "deb", "0.1", r.url, r.root)
    case("not_found", 1, "refused not_found", os.path.join(r.T, "none.deb"), "deb", "0.1.1", r.url, r.root)
    case("no_answer", 2, "cannot_ask ", pf, "deb", "0.1.1", "http://127.0.0.1:9/", r.root)
    r.release(2, ver="0.1.1", path=DEB % "0.1.1", payload=pf, logged=True, ts_days="-1")
    case("expired", 2, "cannot_ask expired", pf, "deb", "0.1.1", r.url, r.root)
    r.release(3, ver="0.1.1", path=DEB % "0.1.1", payload=pf, logged=True, in_log=False)
    case("log_missing", 1, "refused log_", pf, "deb", "0.1.1", r.url, r.root)
    rpf = pkg_file(r, "deepnile-0.1.1-1.x86_64.rpm", body)
    r.release(4, ver="0.1.1", path=RPM % "0.1.1", payload=rpf, logged=True)
    case("ok for an rpm", 0, "ok 0.1.1 " + sha12, rpf, "rpm", "0.1.1", r.url, r.root)
    r.release(5, ver="0.1.1", path=DEB % "0.1.1", payload=pf, logged=True)
    r2 = os.path.join(r.T, "root-v2h.json")
    r.rel("halt", "--old", r.root, "--version", "0.1.1", "--out", r2)
    r.rel("sign", "--file", r2, "--key", r.kp("root1")); r.rel("sign", "--file", r2, "--key", r.kp("root2"), "--append")
    r.publish("2.root.json", r2)
    try:
        case("halted", 1, "refused halted", pf, "deb", "0.1.1", r.url, r.root)
    finally:
        os.remove(os.path.join(r.M, "2.root.json"))
    case("ok again once the halt is gone from the mirror", 0, "ok 0.1.1 " + sha12, pf, "deb", "0.1.1", r.url, r.root)
    report("SY14", not bad, "%d of %d cases%s" % (sum(1 for _, ok in cases if ok), len(cases), ("; " + "; ".join(bad)) if bad else ""))


# ---------------------------------------------------------------- SY15, SY16: the engine in a system install (99.6)
def sys_engine(installed, by="deb", children=(), extra=(), finish=True, keep_data=None):
    """a copy of the engine beside release.txt and installed-by (by None: none), started with --test; children: the
    fake children's (name, mode) pairs; keep_data: an earlier run's Engine whose data folder this one uses"""
    d = tempdir("dn-syeng-")
    exe = os.path.join(d, "dn-engine.exe" if WIN else "dn-engine")
    shutil.copy(ENGINE, exe)
    with open(os.path.join(d, "release.txt"), "w") as f:
        f.write(installed)
    if by is not None:
        with open(os.path.join(d, "installed-by"), "w") as f:
            f.write(by + "\n")
    keep = engtest.EXE
    engtest.EXE = exe
    try:
        e = engtest.Engine(scale=0.05, extra=list(extra))
        if keep_data:
            shutil.rmtree(e.base, ignore_errors=True)
            e.base, e.data, e.marks = keep_data.base, keep_data.data, keep_data.marks
        e.children = [e.child(n, m) for n, m in children] if children else None
        e.start()
    finally:
        engtest.EXE = keep
    c = e.chan()
    if finish:
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {x["id"]: x["version"] for x in docs}})
        c.call("first.measure"); c.call("first.finish")
    return e, c, d


def err_of(m):
    e = m.get("err") or {}
    return e.get("code"), (e.get("d") or {}).get("why")


def child_state(c, name):
    for ch in c.call("state.get")["r"]["children"]:
        if ch["name"] == name:
            return ch["state"]
    return None


def store_files(e):
    s = os.path.join(e.data, "updates", "store")
    return sorted(os.listdir(s)) if os.path.isdir(s) else []


def sy15():
    r = repo()
    body = b"a test package standing for deepnile 0.1.1, not a real one\n" * 300
    pf = pkg_file(r, "deepnile_0.1.1_amd64.deb", body)
    r.release(10, ver="0.1.1", path=DEB % "0.1.1", payload=pf, logged=True)
    out, oks = {}, []
    m = ["--update-mirror", r.url, "--update-root", r.root]
    e, c, d = sys_engine("0.1.0", "deb", extra=m)
    try:
        g = c.call("update.check", timeout=60)["r"]
        ap, ye = c.call("update.apply"), c.call("update.yes", {"version": "0.1.1"})
        log = e.log()
        out["deb"] = (g["state"], (g.get("available") or {}).get("version"), g.get("by"), g.get("folder"), g.get("halted"), store_files(e), err_of(ap), err_of(ye))
        oks.append(out["deb"] == ("CURRENT", "0.1.1", "deb", "same", False, [], ("not_ready", "system"), ("not_ready", "system"))
                   and "SYSTEM installed by the system's package manager (deb)" in log and "OUT 0.1.1: the system's updates bring it" in log)
    finally:
        c.close(); e.close(); shutil.rmtree(d, ignore_errors=True)
    e, c, d = sys_engine("0.1.0", None, extra=m)   # 42's own path: its own form (.run, .msi, .dmg) wanted, the .deb not
    try:
        g = c.call("update.check", timeout=60)["r"]
        out["self"] = (g["state"], g.get("by"), g.get("available"), store_files(e), "SYSTEM installed by" in e.log())
        oks.append(out["self"] == ("CURRENT", "self", None, [], False))
    finally:
        c.close(); e.close(); shutil.rmtree(d, ignore_errors=True)
    e, c, d = sys_engine("0.1.0", "flatpak", extra=m)   # any other word: a system install all the same
    try:
        g = c.call("update.check", timeout=60)["r"]
        out["other word"] = (g["state"], g.get("by"), store_files(e), err_of(c.call("update.apply")))
        oks.append(out["other word"][:3] == ("CURRENT", "system", []) and out["other word"][3] == ("not_ready", "system"))
    finally:
        c.close(); e.close(); shutil.rmtree(d, ignore_errors=True)
    # the halt of the running version (0.1.1 installed): a child that ends stays down; the next start holds it at once
    r2 = os.path.join(r.T, "root-v2h15.json")
    r.rel("halt", "--old", r.root, "--version", "0.1.1", "--out", r2)
    r.rel("sign", "--file", r2, "--key", r.kp("root1")); r.rel("sign", "--file", r2, "--key", r.kp("root2"), "--append")
    r.publish("2.root.json", r2)
    e = e2 = None
    try:
        e, c, d = sys_engine("0.1.1", "deb", children=[("h1", "run")], extra=m)
        first = wait_for(lambda: len(e.starts()) >= 1, 10)
        g = c.call("update.check", timeout=60)["r"]
        pid = int(e.starts()[0][1])
        os.kill(pid, signal.SIGTERM)
        wait_for(lambda: not alive(pid), 10)
        time.sleep(2.0)
        n1 = len(e.starts())
        st = child_state(c, "h1")
        c.call("engine.quit"); c.close(); e.p.wait(30)
        e2, c2, _d2 = sys_engine("0.1.1", "deb", children=[("h1", "run")], extra=m, finish=False, keep_data=e)
        shutil.rmtree(_d2, ignore_errors=True)
        time.sleep(2.0)
        n2 = len(e2.starts())
        log2 = e2.log()
        out["halted"] = (bool(first), g.get("halted"), n1, st, n2, "HALTED 0.1.1, the running version (the kept root)" in log2)
        oks.append(out["halted"][:3] == (True, True, 1) and st != "up" and n2 == 1 and out["halted"][5])
        c2.close()
    finally:
        os.remove(os.path.join(r.M, "2.root.json"))
        for x in (e2, e):
            if x:
                x.close()
        shutil.rmtree(d, ignore_errors=True)
    # 128.6 (P129): the record the package's checks leave (--sys-check-file, a test's own place): update.get's sys_check;
    # one problem report for a refused record's `at`; a bad file, or a version not newer than the release: no record
    f = os.path.join(r.T, "sy15-last")
    rec = "version %s\nverdict %s\nwhy %s\nwhere %s\nat %d\n"
    put_atomic(f, rec % ("0.1.2", "refused", "no_target", "index", 1765000000))
    e = d = None
    try:
        e, c, d = sys_engine("0.1.0", "deb", extra=m + ["--sys-check-file", f])

        def sc():
            return c.call("update.get")["r"].get("sys_check")

        def refused():
            return [(x.get("kind"), x.get("part"), x.get("code")) for x in c.call("reports.get")["r"]["queued"] if x.get("kind") == "update.pkg_refused"]
        wait_for(lambda: sc() is not None, 10)
        s1 = sc()
        wait_for(lambda: refused(), 10)
        q1 = refused()
        put_atomic(f, "version 0.1.2\nverdict maybe\n")
        wait_for(lambda: sc() is None, 10)
        s2 = sc()
        put_atomic(f, "not a record\n")
        time.sleep(1.0)
        nbad = e.log().count("the package's check left a record this engine cannot read")
        put_atomic(f, rec % ("0.1.2", "cannot_ask", "no_answer", "index", 1765000002))
        wait_for(lambda: (sc() or {}).get("verdict") == "cannot_ask", 10)
        s3 = sc()
        put_atomic(f, rec % ("0.1.0", "refused", "no_target", "index", 1765000003))   # not newer than its release
        wait_for(lambda: sc() is None, 10)
        s4 = sc()
        put_atomic(f, rec % ("0.1.2", "refused", "no_target", "index", 1765000000))   # the first record again: its `at` the same
        wait_for(lambda: (sc() or {}).get("verdict") == "refused", 10)
        time.sleep(1.0)
        q2 = refused()
        pr = os.path.join(e.data, "pkgcheck-reported")
        mark = read(pr).decode().strip() if os.path.exists(pr) else None
        out["record"] = (s1, q1, s2, nbad, (s3 or {}).get("verdict"), s4, len(q2), mark)
        oks.append(s1 == {"version": "0.1.2", "verdict": "refused", "why": "no_target", "where": "index", "at": 1765000000}
                   and q1 == [("update.pkg_refused", "index", "no_target")] and s2 is None and nbad == 1
                   and (s3 or {}).get("verdict") == "cannot_ask" and s4 is None and len(q2) == 1 and mark == "1765000000")
        c.close()
    except Exception as x:   # noqa: BLE001  (named in the report, never hidden)
        out["record"] = "error " + repr(x)[:200]
        oks.append(False)
    finally:
        if e:
            e.close()
        if d:
            shutil.rmtree(d, ignore_errors=True)
    report("SY15", all(oks) and len(oks) == 5, "; ".join("%s %s" % kv for kv in out.items()))


def sy16():
    out, oks = {}, []
    auto = tempdir("dn-sy-xdg-")
    keep_xdg = os.environ.get("XDG_CONFIG_HOME")
    os.environ["XDG_CONFIG_HOME"] = auto   # the engine's start at sign-in entries (Linux): the test's own folder
    e = None
    try:
        e, c, d = sys_engine("0.1.0", "deb", children=[("f1", "run"), ("f2", "run")])
        os.makedirs(os.path.join(auto, "autostart"))
        ours = os.path.join(auto, "autostart", "deepnile.desktop")
        with open(ours, "w") as f:
            f.write('[Desktop Entry]\nType=Application\nName=DeepNile\nExec="%s" --background\n' % os.path.join(d, "dn-shell"))
        other = os.path.join(auto, "autostart", "another.desktop")
        with open(other, "w") as f:
            f.write("[Desktop Entry]\nType=Application\nName=Another\nExec=/usr/bin/true\n")
        wait_for(lambda: len(e.starts()) >= 2, 10)
        pids = {m: int(p) for m, p in (x for x in e.starts())}

        def folder():
            return c.call("update.get")["r"].get("folder")
        # (a) .changing: no child starts until it is gone
        ch = os.path.join(d, ".changing")
        open(ch, "w").close()
        a1 = wait_for(lambda: folder() == "changing", 5)
        p1 = int(e.starts()[0][1])
        os.kill(p1, signal.SIGTERM); wait_for(lambda: not alive(p1), 10)
        time.sleep(2.0)
        n_during = len(e.starts())
        os.remove(ch)
        a2 = wait_for(lambda: folder() == "same", 5)
        a3 = wait_for(lambda: len(e.starts()) == 3, 5)
        out["changing"] = (a1, n_during, a2, a3)
        oks.append(bool(a1) and n_during == 2 and bool(a2) and bool(a3))
        # (b) a new release.txt under .changing stays changing; changed once .changing goes; the running child kept, one
        # that ends not started again
        open(ch, "w").close()
        with open(os.path.join(d, "release.txt"), "w") as f:
            f.write("0.1.1")
        b1 = wait_for(lambda: folder() == "changing", 5)
        time.sleep(0.6)
        b2 = folder()
        os.remove(ch)
        b3 = wait_for(lambda: folder() == "changed", 5)
        to = c.call("update.get")["r"].get("folder_to")
        running = [int(x[1]) for x in e.starts()]
        live = [p for p in running if alive(p)]
        victim = live[0]
        os.kill(victim, signal.SIGTERM); wait_for(lambda: not alive(victim), 10)
        time.sleep(2.0)
        n_changed = len(e.starts())
        kept = [p for p in live[1:] if alive(p)]
        out["changed"] = (bool(b1), b2, bool(b3), to, n_changed, len(kept))
        oks.append(bool(b1) and b2 == "changing" and bool(b3) and to == "0.1.1" and n_changed == 3 and len(kept) == 1)
        # (c) release.txt gone: removed; the child left asked to stop, the engine ends, the entry naming it removed
        os.remove(os.path.join(d, "release.txt"))
        ended = wait_for(lambda: e.p.poll() is not None, 15)
        broke = os.path.exists(os.path.join(e.marks, "%d.break" % kept[0])) if kept else False
        log = e.log()
        gone = not os.path.exists(ours) if not WIN and not TU.MAC else None
        out["removed"] = (bool(ended), e.p.returncode, broke, gone, os.path.exists(other))
        oks.append(bool(ended) and broke and gone in (True, None) and os.path.exists(other)
                   and "the program's folder: removed" in log and "QUIT the program was removed" in log)
        c.close()
    except Exception as x:   # noqa: BLE001  (named in the report, never hidden)
        out["error"] = repr(x)[:300]
        oks.append(False)
    finally:
        if keep_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = keep_xdg
        if e:
            e.close()
        shutil.rmtree(auto, ignore_errors=True)
    report("SY16", all(oks) and len(oks) == 3, "; ".join("%s %s" % kv for kv in out.items()))


# ================================================================ the packages' side (99.1-99.5, 99.7; Linux)
WORK = os.environ.get("DN_SY_WORK", "")
LIN = os.path.join(ROOT, "tools", "installer", "linux")
VERS = ("0.1.0", "0.1.1", "0.1.2")
APPID = "org.deepnile.DeepNile"
SIZES = (16, 22, 24, 32, 48, 64, 128, 256)
EXECS = {"dn-shell", "dn-engine", "mt-node", "mt-block"}   # pack.py's 0755 list
MARK = "/opt/deepnile/.changing"
WORDS = "/etc/deepnile/pkgcheck-test"   # 99.5's seam: the suite's words for the engine's check
SYROOT = "/etc/deepnile/sy-root.json"   # the test mirror's first root, where the check (the user nobody) can read it
FORBIDDEN = ("/usr/bin/", "/usr/sbin/", "/bin/", "/sbin/", "/usr/local/", "/etc/systemd/", "/lib/systemd/", "/usr/lib/systemd/",
             "/etc/cron", "/var/spool/cron", "/etc/init.d/", "/etc/profile.d/", "/etc/xdg/autostart/", "/home/", "/root/")
HOOK_LINE = 'DPkg::Pre-Install-Pkgs { "/opt/deepnile/pkgcheck.sh deb || test ! -e /opt/deepnile/pkgcheck.sh"; };'   # 127.1
HOOK_LINE_OLD = 'DPkg::Pre-Install-Pkgs { "/opt/deepnile/pkgcheck.sh deb"; };'   # 99.5's, before P126 (SY18's baseline)
INDEX_LINE = 'APT::Update::Post-Invoke-Success { "/opt/deepnile/pkgcheck.sh index || true"; };'   # 128.3
INDEX_LINE_BARE = 'APT::Update::Post-Invoke-Success { "/opt/deepnile/pkgcheck.sh index"; };'   # without `|| true` (SY18's baseline)
STATE = "/var/lib/deepnile/pkgcheck"   # 128.5: the check's state
LAST, VERDICTS = STATE + "/last", STATE + "/verdicts"
KEEPOUT = "/etc/dnf/repos.override.d/90-deepnile.repo"   # 131.1: the versions dnf keeps out
OTHER = "dn-sy-other"   # the suite's other package (not DeepNile's): an update the check must never stop (SY-I3)
ST = {}   # what one root run's cases hand to the next: the apt or dnf, the server, the homes and users before


def need(*tools):
    miss = [t for t in tools if not shutil.which(t)]
    if miss:
        raise RuntimeError("this computer lacks " + ", ".join(miss))


def sh(args, timeout=900, env=None, inp=None, cwd=None):
    """(exit, the standard output and error as text)"""
    r = subprocess.run(args, capture_output=True, timeout=timeout, env=env, input=inp, cwd=cwd)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def sh_out(args, timeout=300):
    """(exit, the standard output alone): a query's answer, without the tool's warnings"""
    r = subprocess.run(args, capture_output=True, timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def w(*p):
    if not WORK:
        raise RuntimeError("DN_SY_WORK names the cases' shared folder (run_syspkg_linux.ps1's)")
    return os.path.join(WORK, *p)


def as_root(want):
    if (os.geteuid() == 0) != want:
        raise RuntimeError("this case runs as %s" % ("root, in a test distribution" if want else "a user, not root"))


def read(path):
    with open(path, "rb") as f:
        return f.read()


def sha(path):
    return hashlib.sha256(read(path)).hexdigest()


def put(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    os.chmod(path, mode)


def stage(v):
    """build.sh's stage (DN_SY_STAGE) with its release.txt saying v: one build, the releases the cases need"""
    d = w("stages", v)
    if not os.path.isdir(d):
        src = os.environ.get("DN_SY_STAGE") or w("build", "stage")
        if not os.path.isfile(os.path.join(src, "program", "release.txt")):
            raise RuntimeError("no stage at %s (build.sh OUT X.Y.Z makes OUT/stage)" % src)
        part = d + ".part"
        shutil.rmtree(part, ignore_errors=True)
        shutil.copytree(os.path.join(src, "program"), os.path.join(part, "program"), symlinks=True)
        with open(os.path.join(part, "program", "release.txt"), "w") as f:
            f.write(v)
        os.replace(part, d)
    return d


def stage_files(v):
    """{its name in the program folder: (bytes, the mode 99.1 gives it)}"""
    prog, out = os.path.join(stage(v), "program"), {}
    for d, _, fs in os.walk(prog):
        for n in fs:
            rel = os.path.relpath(os.path.join(d, n), prog).replace(os.sep, "/")
            out[rel] = (read(os.path.join(d, n)), 0o755 if rel in EXECS else 0o644)
    return out


def archive_key():
    """the suite's throwaway archive key (archive-key.sh, no passphrase): (its public half's file, its fingerprint)"""
    d = w("key")
    f = os.path.join(d, "fpr.txt")
    if not os.path.isfile(f):
        env = dict(os.environ)
        env.pop("DN_ARCHIVE_PASS", None)
        r = subprocess.run(["sh", os.path.join(LIN, "archive-key.sh"), d], env=env, capture_output=True, timeout=300)
        out = (r.stdout + r.stderr).decode("utf-8", "replace")
        fpr = r.stdout.decode().strip()   # its one line on the standard output
        if r.returncode != 0 or not re.fullmatch(r"[0-9A-F]{40}", fpr):
            raise RuntimeError("archive-key.sh: " + out.strip()[-300:])
        put(f, fpr)
    return os.path.join(d, "deepnile-archive.asc"), read(f).decode().strip()


def gpg_end(home):
    if home and os.path.isdir(home):
        sh(["gpgconf", "--homedir", home, "--kill", "all"])


def pkg(kind, v):
    return w("debs", "deepnile_%s_amd64.deb" % v) if kind == "deb" else w("rpms", "deepnile-%s-1.x86_64.rpm" % v)


def build(kind, v, out=None, stage_dir=None, extra=None):
    """syspkg.py's package of v: into the suite's folder, once (out None), or into out: (exit, its output)"""
    asc, fpr = archive_key()
    if out is None and os.path.isfile(pkg(kind, v)):
        return 0, "%s (made before)" % pkg(kind, v)
    args = [sys.executable, os.path.join(LIN, "syspkg.py"), kind, stage_dir or stage(v), v, out or os.path.dirname(pkg(kind, v))]
    args += extra if extra is not None else ["--key", asc] + (["--gpg-home", w("key", "gnupg"), "--sign-key", fpr] if kind == "rpm" else [])
    return sh(args)


LICENCES_LINUX = ("DeepNile.txt", "bip39.txt", "monocypher.md", "katex.txt", "OFL-OpenSans.txt", "OFL-Cairo.txt", "OFL-JetBrainsMono.txt")   # a stage with no set (P145); P157c: bip39.txt in LICENSES.txt's order ("all | always" there since 10 Dec, plan 12 step 4), never added here


def licence_names(sf):
    """the licence texts the stage carries, by its own list, in its order; the suite's stage is built with no set, so
    they must be exactly the seven of a Linux package without one, each a file of the folder, and nothing else in it"""
    listed = [ln.split(" | ")[0].strip() for ln in sf["licenses/LICENSES.txt"][0].decode("utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    have = sorted(rel[len("licenses/"):] for rel in sf if rel.startswith("licenses/"))
    if tuple(listed) != LICENCES_LINUX or have != sorted(listed + ["LICENSES.txt"]):
        raise RuntimeError("the stage's licenses folder is not a Linux package's without a set: its list names %s, the folder holds %s" % (listed, have))
    return listed


def want_files(kind, v):
    """99.1: every file the package installs, by its path without the first /: (its bytes, or None when text_check reads
    its words; its mode)"""
    asc, _ = archive_key()
    sf = stage_files(v)
    want = {"opt/deepnile/" + rel: bm for rel, bm in sf.items()}
    want["opt/deepnile/installed-by"] = ((kind + "\n").encode(), 0o644)
    want["opt/deepnile/pkgcheck.sh"] = (read(os.path.join(LIN, "pkgcheck.sh")), 0o755)
    want["usr/share/applications/%s.desktop" % APPID] = (None, 0o644)
    want["usr/share/applications/%s.link.desktop" % APPID] = (None, 0o644)   # program-spec 137.4: the invite link's entry
    # round P145 (E.14 (m)): the stage's licence texts are in /opt/deepnile/licenses with the rest of the stage (sf, above);
    # Debian's one copyright file holds each of them whole, Fedora's licence folder each as a file of its own
    lic = licence_names(sf)
    if kind == "deb":
        want["usr/share/doc/deepnile/copyright"] = (None, 0o644)
    else:
        for n in lic:
            want["usr/share/licenses/deepnile/" + n] = (sf["licenses/" + n][0], 0o644)
    for n in SIZES:
        want["usr/share/icons/hicolor/%dx%d/apps/%s.png" % (n, n, APPID)] = (sf["icons/deepnile-%d.png" % n][0], 0o644)
    if kind == "deb":
        want["etc/apt/sources.list.d/deepnile.sources"] = (None, 0o644)
        want["etc/apt/apt.conf.d/50deepnile"] = (None, 0o644)
        want["etc/apparmor.d/deepnile"] = (APPARMOR_WANT.encode(), 0o644)   # program-spec 105.5
    else:
        want["etc/yum.repos.d/deepnile.repo"] = (None, 0o644)
        want["etc/pki/rpm-gpg/RPM-GPG-KEY-deepnile"] = (read(asc), 0o644)
        want["etc/dnf/libdnf5-plugins/actions.d/deepnile.actions"] = (None, 0o644)
    return want


def norm_key(t):
    return "\n".join(ln.rstrip() for ln in t.strip().splitlines())


def deb822_key(text):
    """the armored key inside a deb822 source's Signed-By (its lines indented, an empty one a ".")"""
    lines, inside = [], False
    for ln in text.splitlines():
        if ln.startswith("Signed-By:"):
            inside = True
            if ln[10:].strip():
                lines.append(ln[10:].strip())
        elif inside and ln.startswith(" "):
            lines.append("" if ln.strip() == "." else ln[1:])
        else:
            inside = False
    return norm_key("\n".join(lines))


def text_check(rel, data, asc):
    t = data.decode("utf-8", "replace")
    lines, bad = t.splitlines(), []

    def has(*want):
        bad.extend("%s lacks %r" % (rel, x) for x in want if x not in lines)
    if rel.endswith(".link.desktop"):   # 137.4: the scheme's own entry, hidden, with the link start's two words
        has("[Desktop Entry]", "Type=Application", "Name=DeepNile", "Exec=/opt/deepnile/dn-shell --link %u", "NoDisplay=true", "MimeType=x-scheme-handler/deepnile;")
    elif rel.endswith(".desktop"):
        has("[Desktop Entry]", "Type=Application", "Name=DeepNile", "Exec=/opt/deepnile/dn-shell", "Icon=" + APPID, "StartupWMClass=" + APPID)
        if any(x.startswith("X-DeepNile-Version") for x in lines):
            bad.append(rel + " names a version")
    elif rel.endswith("deepnile.sources"):
        has("Types: deb", "URIs: https://deepnile.net/apt", "Suites: stable", "Components: main", "Architectures: amd64")
        if deb822_key(t) != norm_key(read(asc).decode()):
            bad.append(rel + ": its Signed-By is not the archive key")
    elif rel.endswith("50deepnile"):
        has(HOOK_LINE, 'DPkg::Tools::Options::/opt/deepnile/pkgcheck.sh::Version "2";', INDEX_LINE)
    elif rel.endswith("deepnile.repo"):
        has("[deepnile]", "name=DeepNile", "baseurl=https://deepnile.net/rpm/$basearch", "enabled=1", "gpgcheck=1", "repo_gpgcheck=1",
            "gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-deepnile")
    elif rel == "usr/share/doc/deepnile/copyright":   # P145: who made it, then each licence text of the stage whole, named
        has("DeepNile, packaged by its makers: https://deepnile.com")
        sf = stage_files("0.1.0")
        for n in licence_names(sf):
            body = sf["licenses/" + n][0].decode("utf-8").replace("\r\n", "\n")
            if body not in t:
                bad.append("%s lacks the whole text of %s" % (rel, n))
            if not any(x.endswith("(/opt/deepnile/licenses/%s)" % n) for x in lines):
                bad.append("%s does not name %s" % (rel, n))
    elif rel.endswith("deepnile.actions"):
        has("pre_transaction:deepnile:in:raise_error=1:/opt/deepnile/pkgcheck.sh rpm ${pkg.version} ${pkg.repo_id} ${pkg.location} ${conf.cachedir}",
            "repos_loaded::::/opt/deepnile/pkgcheck.sh rpm-index ${conf.cachedir}")   # 131.3
    else:
        bad.append(rel + ": no rule reads it")
    return bad


def tar_tree(data):
    """a tar's plain files {name: (bytes, mode, uid, gid)} (anything else: bytes None) and folders {name: (mode, uid, gid)}"""
    files, dirs = {}, {}
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        for m in tf.getmembers():
            n = (m.name[2:] if m.name.startswith("./") else m.name).strip("/")
            if not n or n == ".":
                continue
            if m.isdir():
                dirs[n] = (m.mode & 0o7777, m.uid, m.gid)
            elif m.isfile():
                files[n] = (tf.extractfile(m).read(), m.mode & 0o7777, m.uid, m.gid)
            else:
                files[n] = (None, -1, m.uid, m.gid)
    return files, dirs


def tar_of(args, stdin_file=None):
    if stdin_file:
        with open(stdin_file, "rb") as f:
            r = subprocess.run(args, stdin=f, capture_output=True, timeout=300)
    else:
        r = subprocess.run(args, capture_output=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("%s: %s" % (args[0], r.stderr.decode("utf-8", "replace").strip()[-300:]))
    return tar_tree(r.stdout)


def tree_diff(files, dirs, want, asc):
    bad = []
    for rel, (data, mode) in sorted(want.items()):
        if rel not in files:
            bad.append("missing " + rel)
            continue
        got, gmode, uid, gid = files[rel]
        if got is None:
            bad.append(rel + " is not a plain file")
            continue
        if data is None:
            bad += text_check(rel, got, asc)
        elif got != data:
            bad.append("bytes differ: " + rel)
        if gmode != mode:
            bad.append("%s mode %o, not %o" % (rel, gmode, mode))
        if (uid, gid) != (0, 0):
            bad.append("%s owned by %d:%d" % (rel, uid, gid))
    extra = sorted(set(files) - set(want))
    if extra:
        bad.append("not 99.1's: " + ", ".join(extra[:6]))
    for d, (mode, uid, gid) in sorted(dirs.items()):
        if mode != 0o755 or (uid, gid) != (0, 0):
            bad.append("folder %s mode %o owner %d:%d" % (d, mode, uid, gid))
    return bad


def pkg_list(kind, name="deepnile"):
    code, out = sh_out(["dpkg-query", "-L", name] if kind == "deb" else ["rpm", "-ql", name])
    return [p.strip() for p in out.splitlines() if p.strip().startswith("/") and p.strip() != "/."] if code == 0 else None


def installed_tree(kind):
    """the installed package's files and folders as the package manager lists them, and any other file in /opt/deepnile"""
    files, dirs = {}, {}
    for p in pkg_list(kind) or []:
        rel = p.strip("/")
        try:
            st = os.lstat(p)
        except OSError:
            files[rel] = (None, -1, -1, -1)
            continue
        if stat.S_ISDIR(st.st_mode):
            dirs[rel] = (stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid)
        elif stat.S_ISREG(st.st_mode):
            files[rel] = (read(p), stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid)
        else:
            files[rel] = (None, -1, st.st_uid, st.st_gid)
    for d, _, fs in os.walk("/opt/deepnile"):
        for n in fs:
            rel = os.path.join(d, n).strip("/")
            if rel not in files:
                files[rel] = (b"", 0, 0, 0)   # named by tree_diff as not 99.1's
    return files, dirs


def forbidden(kind):
    """SY-I1: no file of the package in a home, PATH, a service's, cron's or a start at sign-in's folder"""
    return [p for p in pkg_list(kind) or [] if any((p.rstrip("/") + "/").startswith(f) for f in FORBIDDEN)]


def homes():
    """every name under /home: (mode, size, modified, owner); SY-I1's "no home touched" compares two of these"""
    snap = {}
    for top in sorted(os.listdir("/home")):
        for d, dirs, fs in os.walk(os.path.join("/home", top)):
            for n in dirs + fs:
                try:
                    st = os.lstat(os.path.join(d, n))
                except OSError:
                    continue
                snap[os.path.join(d, n)] = (st.st_mode, st.st_size, st.st_mtime_ns, st.st_uid)
    return snap


def users():
    return sorted(read("/etc/passwd").decode().splitlines()), sorted(read("/etc/group").decode().splitlines())


def home_diff(before):
    now = homes()
    return sorted(set(before) ^ set(now)) + sorted(p for p in before if p in now and before[p] != now[p])


class Serve:
    """a folder on this computer's loopback, as deepnile.net would serve the repositories"""

    def __init__(self, folder):
        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(s, *a, **k):
                super().__init__(*a, directory=folder, **k)

            def log_message(s, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d/" % self.srv.server_address[1]

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class Apt:
    """apt with sources, lists and caches of its own (a temporary folder): never this computer's sources, so nothing
    reaches deepnile.net or any archive; the system's configuration (50deepnile among it) and, as root, its packages.
    Its folders go through APT_CONFIG (program-spec 128.1): apt passes no -o option to a hook, so the index check reads
    the same lists and writes the pins file where this apt reads its preferences (prefs/deepnile)"""

    def __init__(self):
        self.T = T = tempdir("dn-sy-apt-")
        os.chmod(T, 0o755)   # root's downloads run as _apt
        for d in ("parts", "lists/partial", "cache/archives/partial", "prefs", "trusted"):
            os.makedirs(os.path.join(T, *d.split("/")))
        put(os.path.join(T, "sources.list"), "")
        o = [("Dir::Etc::SourceList", T + "/sources.list"), ("Dir::Etc::SourceParts", T + "/parts"), ("Dir::State::Lists", T + "/lists"),
             ("Dir::Cache", T + "/cache"), ("Dir::Cache::pkgcache", ""), ("Dir::Cache::srcpkgcache", ""),
             ("Dir::Etc::Preferences", T + "/prefs/none"), ("Dir::Etc::PreferencesParts", T + "/prefs"),
             ("Dir::Etc::Trusted", T + "/trusted/none.gpg"), ("Dir::Etc::TrustedParts", T + "/trusted"),
             ("Acquire::Languages", "none"), ("Acquire::http::Proxy", "DIRECT")]
        if os.geteuid() != 0:
            o.append(("Debug::NoLocking", "1"))
        put(os.path.join(T, "apt.conf"), "".join('%s "%s";\n' % kv for kv in o))

    def env(self, **more):
        return dict(os.environ, APT_CONFIG=os.path.join(self.T, "apt.conf"), LC_ALL="C", **more)

    def pins(self):
        """128.2's pins file where this apt reads its preferences: pins_of's answer"""
        return pins_of(os.path.join(self.T, "prefs", "deepnile"))

    def sources(self, texts):
        p = os.path.join(self.T, "parts")
        for n in os.listdir(p):
            os.remove(os.path.join(p, n))
        for n, t in texts.items():
            put(os.path.join(p, n + ".sources"), t)
        shutil.rmtree(os.path.join(self.T, "lists"))
        os.makedirs(os.path.join(self.T, "lists", "partial"))

    def get(self, *args):
        return sh(["apt-get", "-y"] + list(args), env=self.env(DEBIAN_FRONTEND="noninteractive"))

    def update(self):
        """apt-get update: (exit, its output, its warning and error lines)"""
        code, out = self.get("update")
        return code, out, [ln for ln in out.splitlines() if ln.startswith(("W:", "E:", "Err:"))]

    def policy(self, name):
        code, out = sh(["apt-cache", "policy", name], env=self.env())
        m = re.search(r"Candidate: (\S+)", out)
        return (m.group(1) if m and m.group(1) != "(none)" else None), re.findall(r"^\s+(?:\*\*\* )?(\d\S*) -?\d+$", out, re.M)

    def close(self):
        shutil.rmtree(self.T, ignore_errors=True)


def apt_source(text, url):
    """the package's own source with its address on the loopback: its Signed-By (the key inside) as it came"""
    return re.sub(r"^URIs: .*$", "URIs: " + url, text, flags=re.M)


def deb_member(deb, rel):
    files, _ = tar_of(["dpkg-deb", "--fsys-tarfile", deb])
    return files[rel][0].decode()


def deb_status(name):
    """(version, the status words), or (None, None) when dpkg does not know it"""
    code, out = sh(["dpkg-query", "-W", "-f", "${Version}|${Status}", name])
    if code != 0 or "|" not in out:
        return None, None
    v, s = out.strip().split("|", 1)
    return v or None, s


def other_deb(v, out):
    """the suite's other package (not DeepNile's): one small file, architecture all"""
    t = tempdir("dn-sy-other-")
    try:
        root = os.path.join(t, "root")
        put(os.path.join(root, "usr", "share", OTHER + ".txt"), "a test package of DeepNile's suite, version %s\n" % v)
        put(os.path.join(root, "DEBIAN", "control"), "Package: %s\nVersion: %s\nArchitecture: all\nMaintainer: DeepNile <support@deepnile.com>\n"
            "Description: a test package of DeepNile's suite (SY7, SY8), not a program\n" % (OTHER, v))
        for d, dirs, _ in os.walk(root):
            for x in dirs:
                os.chmod(os.path.join(d, x), 0o755)
        os.makedirs(out, exist_ok=True)
        dst = os.path.join(out, "%s_%s_all.deb" % (OTHER, v))
        code, o = sh(["dpkg-deb", "--root-owner-group", "--build", root, dst])
        if code != 0:
            raise RuntimeError("dpkg-deb: " + o[-300:])
        return dst
    finally:
        shutil.rmtree(t, ignore_errors=True)


def flat_repo(folder, debs):
    """an unsigned flat repository for the other package (its source says Trusted: yes): Packages and Release"""
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    stanzas = []
    for d in debs:
        shutil.copyfile(d, os.path.join(folder, os.path.basename(d)))
        _, ctl = sh(["dpkg-deb", "--field", d])
        stanzas.append("%s\nFilename: ./%s\nSize: %d\nSHA256: %s\n" % (ctl.rstrip("\n"), os.path.basename(d), os.path.getsize(d), sha(d)))
    put(os.path.join(folder, "Packages"), "\n".join(stanzas))
    p = os.path.join(folder, "Packages")
    put(os.path.join(folder, "Release"), "Origin: DeepNile test\nLabel: DeepNile test\nDate: %s\nSHA256:\n %s %d Packages\n" % (
        email.utils.formatdate(time.time(), usegmt=True), sha(p), os.path.getsize(p)))


def other_source(url):
    return "Types: deb\nURIs: %s\nSuites: ./\nTrusted: yes\n" % url


def repo_py(kind, out, pkgs, days=None):
    asc, fpr = archive_key()
    args = [sys.executable, os.path.join(LIN, "repo.py"), kind, out] + list(pkgs) + ["--gpg-home", w("key", "gnupg"), "--sign-key", fpr, "--key", asc]
    if days is not None:
        args += ["--days", str(days)]
    return sh(args)


def other_key(t):
    """a key that is not the archive key (another's, or a thief's of the server alone)"""
    h = os.path.join(t, "other-gnupg")
    os.makedirs(h, mode=0o700)
    code, o = sh(["gpg", "--homedir", h, "--batch", "--quiet", "--pinentry-mode", "loopback", "--passphrase", "",
                  "--quick-gen-key", "Not DeepNile <not@deepnile.invalid>", "ed25519", "sign", "1d"])
    if code != 0:
        raise RuntimeError("gpg: " + o[-300:])
    return h


# ---------------------------------------------------------------- SY1: the .deb (99.1, 99.2, 99.8)
def sy1():
    as_root(False)
    need("dpkg-deb", "dpkg-shlibdeps", "gpg")
    asc, fpr = archive_key()
    bad, out = [], {}
    t = tempdir("dn-sy1-")
    try:
        for v in VERS:
            code, o = build("deb", v)
            if code != 0 or not os.path.isfile(pkg("deb", v)) or not o.strip().startswith(pkg("deb", v) + " "):
                bad.append("%s not built: %s" % (v, o.strip()[-300:]))
        deb = pkg("deb", "0.1.1")
        files, dirs = tar_of(["dpkg-deb", "--fsys-tarfile", deb])
        want = want_files("deb", "0.1.1")
        bad += tree_diff(files, dirs, want, asc)
        out["files"] = len(files)
        code, ctl = sh(["dpkg-deb", "--field", deb])
        f = dict(re.findall(r"^([A-Za-z-]+): ?(.*)$", ctl, re.M))
        for k, v in (("Package", "deepnile"), ("Version", "0.1.1"), ("Architecture", "amd64"), ("Maintainer", "DeepNile <support@deepnile.com>"),
                     ("Section", "net"), ("Priority", "optional"), ("Homepage", "https://deepnile.com"), ("Recommends", "libx11-6, libxext6")):
            if f.get(k) != v:
                bad.append("control %s: %r" % (k, f.get(k)))
        size = sum((len(d) + 1023) // 1024 for d, _, _, _ in files.values())
        if f.get("Installed-Size") != str(size):
            bad.append("Installed-Size %r, not %d" % (f.get("Installed-Size"), size))
        deps = {a.strip().split(" ")[0] for item in f.get("Depends", "").split(",") for a in item.split("|") if a.strip()}
        out["depends"] = len(deps)
        miss = {"libgtk-4-1", "libwebkitgtk-6.0-4", "libsecret-1-0", "util-linux", "libc6", "libcurl4t64", "libcurl4", "libssl3t64",
                "libssl3"} - deps
        if miss:
            bad.append("Depends lacks " + ", ".join(sorted(miss)))
        if "libcurl4t64 | libcurl4" not in f.get("Depends", "") or "libssl3t64 | libssl3 | libssl4" not in f.get("Depends", ""):
            bad.append("Depends: libcurl's and libssl's lines (100): %r" % f.get("Depends", "")[:300])
        if not f.get("Description", "").startswith("DeepNile"):
            bad.append("the description: %r" % f.get("Description"))
        cfiles, _ = tar_of(["dpkg-deb", "--ctrl-tarfile", deb])
        if sorted(cfiles) != ["conffiles", "control", "postinst", "postrm", "prerm"]:
            bad.append("the control files: %s" % sorted(cfiles))
        if cfiles.get("conffiles", (b"",))[0] != b"/etc/apt/sources.list.d/deepnile.sources\n/etc/apparmor.d/deepnile\n":   # 105.5
            bad.append("conffiles: %r" % (cfiles.get("conffiles", (b"",))[0],))
        for s in ("prerm", "postinst", "postrm"):
            body, mode, uid, gid = cfiles.get(s, (b"", 0, 0, 0))
            p = os.path.join(t, s)
            put(p, body)
            code, o = sh(["sh", "-n", p])
            if mode != 0o755 or not body.startswith(b"#!/bin/sh\n") or code != 0 or MARK.encode() not in body:
                bad.append("the script %s: mode %o, sh -n %d" % (s, mode, code))
        # 99.8: each refusal stops the tool with its line, and nothing is in OUT
        linked = os.path.join(t, "linked")
        shutil.copytree(os.path.join(stage("0.1.1"), "program"), os.path.join(linked, "program"), symlinks=True)
        os.symlink("dn-engine", os.path.join(linked, "program", "a-link"))
        notkey = os.path.join(t, "not-a-key.asc")
        put(notkey, "not a key\n")
        refusals = [("a link", dict(stage_dir=linked), "a link in the stage"),
                    ("release.txt not the version", dict(v="0.1.2", stage_dir=os.path.join(stage("0.1.1"))), "release.txt is not 0.1.2"),
                    ("not X.Y.Z", dict(v="0.1"), "X.Y.Z"),
                    ("no key", dict(extra=[]), "--key"),
                    ("not a key", dict(extra=["--key", notkey]), "not an armored OpenPGP public key")]
        for i, (name, kw, words) in enumerate(refusals):
            o_dir = os.path.join(t, "out%d" % i)
            v = kw.pop("v", "0.1.1")
            code, o = build("deb", v, out=o_dir, stage_dir=kw.get("stage_dir") or stage("0.1.1"), extra=kw.get("extra"))
            if code != 2 or words not in o or os.path.exists(o_dir):
                bad.append("refusal %s: exit %d, %r, OUT %s" % (name, code, o.strip()[-160:], os.path.exists(o_dir)))
        out["refusals"] = len(refusals)
    finally:
        shutil.rmtree(t, ignore_errors=True)
        gpg_end(w("key", "gnupg"))
    report("SY1", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:12]) if bad else ""))


# ---------------------------------------------------------------- SY3: apt's repositories (99.3, 99.8)
def sy3():
    as_root(False)
    need("dpkg-deb", "apt-get", "apt-cache", "gpg")
    asc, fpr = archive_key()
    bad, out = [], {}
    t = tempdir("dn-sy3-")
    srv = apt = None
    try:
        for name, vs in (("apt-a", VERS[:1]), ("apt-b", VERS[:2]), ("apt-c", VERS)):   # the root cases' three moments
            shutil.rmtree(w(name), ignore_errors=True)
            code, o = repo_py("apt", w(name), [pkg("deb", v) for v in vs])
            if code != 0:
                bad.append("%s: %s" % (name, o.strip()[-300:]))
        for name, vs in (("other-a", ("1.0",)), ("other-b", ("1.0", "1.1"))):
            flat_repo(w(name), [other_deb(v, w("other-debs")) for v in vs])
        # the newest three kept; a repository made afresh only
        code, o = build("deb", "0.0.9", out=os.path.join(t, "old"))
        code, o = repo_py("apt", os.path.join(t, "four"), [os.path.join(t, "old", "deepnile_0.0.9_amd64.deb")] + [pkg("deb", v) for v in VERS])
        stanzas = read(os.path.join(t, "four", "dists", "stable", "main", "binary-amd64", "Packages")).decode().count("Package: deepnile\n") if code == 0 else -1
        out["four given"] = (code, stanzas, "left out (older than the newest 3): deepnile_0.0.9_amd64.deb" in o)
        if out["four given"] != (0, 3, True):
            bad.append("four versions: %s %r" % (out["four given"], o.strip()[-200:]))
        code, o = repo_py("apt", w("apt-c"), [pkg("deb", v) for v in VERS])
        if code != 2 or "made afresh" not in o:
            bad.append("a repository made over another: exit %d" % code)
        srv = Serve(WORK)
        text = deb_member(pkg("deb", "0.1.1"), "etc/apt/sources.list.d/deepnile.sources")
        apt = Apt()
        apt.sources({"deepnile": apt_source(text, srv.url + "apt-c")})
        code, o, warn = apt.update()
        cand, vs = apt.policy("deepnile")
        out["update"] = (code, len(warn), cand, sorted(vs))
        if code != 0 or warn or cand != "0.1.2" or sorted(vs) != list(VERS):
            bad.append("the repository: %s %s" % (out["update"], warn[:3]))
        # four repositories apt must refuse
        h = other_key(t)

        def copy(name):
            d = os.path.join(t, name)
            shutil.copytree(w("apt-c"), d)
            return d
        d1 = copy("bad-index")
        rel1 = os.path.join(d1, "dists", "stable", "main", "binary-amd64")
        changed = read(os.path.join(rel1, "Packages")) + b"\n"
        put(os.path.join(rel1, "Packages"), changed)
        put(os.path.join(rel1, "Packages.gz"), gzip.compress(changed, 9, mtime=0))
        d2 = copy("bad-key")
        rel2 = os.path.join(d2, "dists", "stable")
        for args in (["--clearsign", "--output", os.path.join(rel2, "InRelease")], ["--armor", "--detach-sign", "--output", os.path.join(rel2, "Release.gpg")]):
            code, o = sh(["gpg", "--homedir", h, "--batch", "--yes", "--pinentry-mode", "loopback", "--passphrase", ""] + args + [os.path.join(rel2, "Release")])
            if code != 0:
                bad.append("gpg: " + o[-200:])
        d3 = copy("bad-unsigned")
        for n in ("InRelease", "Release.gpg"):
            os.remove(os.path.join(d3, "dists", "stable", n))
        d4 = os.path.join(t, "bad-expired")
        code, o = repo_py("apt", d4, [pkg("deb", v) for v in VERS], days=-1)
        if code != 0:
            bad.append("an expired repository not made: " + o[-200:])
        srv2 = Serve(t)
        try:
            for name in ("bad-index", "bad-key", "bad-unsigned", "bad-expired"):
                apt.sources({"deepnile": apt_source(text, srv2.url + name)})
                code, o, warn = apt.update()
                cand, _ = apt.policy("deepnile")
                out[name] = (code, cand, (warn[-1] if warn else "")[:90])
                if code == 0 or cand is not None:
                    bad.append("%s not refused: %s" % (name, out[name]))
        finally:
            srv2.close()
        gpg_end(h)
    finally:
        if srv:
            srv.close()
        if apt:
            apt.close()
        shutil.rmtree(t, ignore_errors=True)
        gpg_end(w("key", "gnupg"))
    report("SY3", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


# ---------------------------------------------------------------- SY2, SY4: the .rpm and dnf's repositories
def rpm_tree(path):
    return tar_of(["rpm2archive", "-n", "-"], stdin_file=path)


def other_rpm(v, out):
    """the suite's other package as an .rpm, signed by the archive key (rpm 6 installs no unsigned package)"""
    asc, fpr = archive_key()
    t = tempdir("dn-sy-orpm-")
    try:
        spec = os.path.join(t, "o.spec")
        put(spec, "Name: %s\nVersion: %s\nRelease: 1\nSummary: A test package of DeepNile's suite (SY12, SY13), not a program\n"
            "License: LicenseRef-DeepNile-Test\nBuildArch: noarch\n\n%%description\nA test package of DeepNile's suite.\n\n%%install\n"
            "mkdir -p %%{buildroot}/usr/share\necho %s > %%{buildroot}/usr/share/%s.txt\n\n%%files\n/usr/share/%s.txt\n" % (OTHER, v, v, OTHER, OTHER))
        code, o = sh(["rpmbuild", "-bb", "--quiet", "--define", "_topdir " + os.path.join(t, "top"), "--define", "_rpmdir " + t, spec])
        made = os.path.join(t, "noarch", "%s-%s-1.noarch.rpm" % (OTHER, v))
        if code != 0 or not os.path.isfile(made):
            raise RuntimeError("rpmbuild: " + o[-300:])
        code, o = sh(["rpmsign", "--addsign", "--define", "_gpg_path " + w("key", "gnupg"), "--define", "_gpg_name " + fpr,
                      "--define", "_openpgp_sign_id " + fpr, "--define", "_gpg_sign_cmd_extra_args --pinentry-mode loopback --passphrase ''", made],
                     env=dict(os.environ, GNUPGHOME=w("key", "gnupg")))
        if code != 0:
            raise RuntimeError("rpmsign: " + o[-300:])
        os.makedirs(out, exist_ok=True)
        shutil.copyfile(made, os.path.join(out, os.path.basename(made)))
        return os.path.join(out, os.path.basename(made))
    finally:
        shutil.rmtree(t, ignore_errors=True)


def sy2():
    as_root(False)
    need("rpmbuild", "rpmsign", "gpg", "rpm2archive", "rpmkeys", "rpmdb")
    asc, fpr = archive_key()
    bad, out = [], {}
    t = tempdir("dn-sy2-")
    try:
        for v in VERS:
            code, o = build("rpm", v)
            if code != 0 or not os.path.isfile(pkg("rpm", v)) or not o.strip().startswith(pkg("rpm", v) + " "):
                bad.append("%s not built: %s" % (v, o.strip()[-300:]))
        for v in ("1.0", "1.1"):
            if not os.path.isfile(w("other-rpms", "%s-%s-1.noarch.rpm" % (OTHER, v))):
                other_rpm(v, w("other-rpms"))
        rpm = pkg("rpm", "0.1.1")
        files, dirs = rpm_tree(rpm)
        bad += tree_diff(files, {d: m for d, m in dirs.items() if d.startswith("opt/deepnile")}, want_files("rpm", "0.1.1"), asc)
        out["files"] = len(files)
        code, o = sh_out(["rpm", "-qp", "--qf", "%{NAME}|%{VERSION}|%{RELEASE}|%{ARCH}|%{LICENSE}|%{URL}", rpm])
        if o.strip() != "deepnile|0.1.1|1|x86_64|LicenseRef-DeepNile|https://deepnile.com":
            bad.append("the header: %r" % o.strip()[:200])
        code, o = sh_out(["rpm", "-qpR", rpm])
        req = {ln.strip() for ln in o.splitlines()}
        miss = {"libsecret", "util-linux", "libdnf5-plugin-actions", "libcurl.so.4()(64bit)",
                "(libcrypto.so.4()(64bit) or libcrypto.so.3()(64bit))"} - req
        versioned = sorted(r for r in req if re.search(r"(CURL|OPENSSL)_", r) or re.match(r"lib(curl|crypto|ssl)\.so\.\d+\(", r) and r != "libcurl.so.4()(64bit)")
        if miss or versioned or not any(r.startswith("libwebkitgtk-6.0.so.4") for r in req) or not any(r.startswith("libgtk-4.so.1") for r in req):
            bad.append("Requires: %s; missing %s; a library of 100's named by its build %s" % (sorted(req)[:12], sorted(miss), versioned))
        out["requires"] = len(req)
        code, o = sh_out(["rpm", "-qp", "--recommends", rpm])
        if sorted(o.split()) != ["libX11", "libXext"]:
            bad.append("Recommends: %r" % o.strip())
        code, o = sh_out(["rpm", "-qp", "--qf", "[%{FILEFLAGS:fflags} %{FILENAMES}\n]", rpm])
        conf = sorted(ln.split(" ", 1)[1] for ln in o.splitlines() if " " in ln and "c" in ln.split(" ", 1)[0])
        noreplace = [ln for ln in o.splitlines() if ln.endswith("/etc/yum.repos.d/deepnile.repo") and "n" in ln.split(" ", 1)[0]]
        if conf != ["/etc/yum.repos.d/deepnile.repo"] or not noreplace:
            bad.append("config files: %s" % conf)
        code, o = sh_out(["rpm", "-qp", "--scripts", rpm])
        for s in ("preinstall", "postinstall", "preuninstall", "postuninstall", "posttrans"):
            if s + " scriptlet" not in o:
                bad.append("no %s scriptlet" % s)
        if MARK not in o:
            bad.append("the scriptlets do not name the mark")
        if o.count("SuggestDaemonQuit") != 2:   # 127.2: %post and %postun
            bad.append("SuggestDaemonQuit named %d times in the scriptlets, not twice" % o.count("SuggestDaemonQuit"))
        # the signature: an own rpm database, without the key, then with it; an unsigned copy refused
        db = os.path.join(t, "db")
        os.makedirs(db)
        sh(["rpmdb", "--dbpath", db, "--initdb"])
        k0, o0 = sh(["rpmkeys", "--dbpath", db, "-K", rpm])
        ki, oi = sh(["rpmkeys", "--dbpath", db, "--import", asc])
        k1, o1 = sh(["rpmkeys", "--dbpath", db, "-K", rpm])
        unsigned = os.path.join(t, "unsigned.rpm")
        shutil.copyfile(rpm, unsigned)
        kd, od = sh(["rpmsign", "--delsign", unsigned])
        test = ["rpm", "--dbpath", db, "-i", "--test", "--nodeps", "--ignoresize"]
        ks, os_ = sh(test + [rpm])
        ku, ou = sh(test + [unsigned])
        out["signature"] = (k0, ki, k1, kd, ks, ku)
        if not (k0 != 0 and ki == 0 and k1 == 0 and "signatures OK" in o1 and kd == 0 and ks == 0 and ku != 0):
            bad.append("the signature: %s | %s | %s | %s" % (out["signature"], o1.strip()[-120:], os_.strip()[-160:], ou.strip()[-160:]))
        # 99.8: an .rpm is signed: no --gpg-home, no file
        o_dir = os.path.join(t, "nokey")
        code, o = build("rpm", "0.1.1", out=o_dir, extra=["--key", asc])
        if code != 2 or "signed" not in o or os.path.exists(o_dir):
            bad.append("an unsigned build: exit %d %r" % (code, o.strip()[-160:]))
    finally:
        shutil.rmtree(t, ignore_errors=True)
        gpg_end(w("key", "gnupg"))
    report("SY2", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:12]) if bad else ""))


class Dnf:
    """dnf5 with repositories and a cache of its own (a temporary folder): never this computer's repositories"""

    def __init__(self):
        self.T = tempdir("dn-sy-dnf-")
        os.chmod(self.T, 0o755)
        os.makedirs(os.path.join(self.T, "repos"))

    def repos(self, texts):
        p = os.path.join(self.T, "repos")
        for n in os.listdir(p):
            os.remove(os.path.join(p, n))
        for n, t in texts.items():
            put(os.path.join(p, n + ".repo"), t)
        shutil.rmtree(os.path.join(self.T, "cache"), ignore_errors=True)

    def run(self, *args):
        c = os.path.join(self.T, "cache")
        # skip_if_unavailable=0: a repository that fails its checks stops the command (a skipped one would only warn)
        return sh(["dnf5", "-y", "--setopt=reposdir=" + os.path.join(self.T, "repos"), "--setopt=cachedir=" + c, "--setopt=system_cachedir=" + c,
                   "--setopt=keepcache=0", "--setopt=skip_if_unavailable=0"] + list(args), env=dict(os.environ, LC_ALL="C"))

    def versions(self, name):
        """the versions of name the repositories offer (none when a repository was refused)"""
        code, o = self.run("repoquery", "--qf", "%{version}\n", name)
        return sorted(set(ln.strip() for ln in o.splitlines() if re.fullmatch(r"\d+\.\d+\.\d+", ln.strip())))

    def close(self):
        shutil.rmtree(self.T, ignore_errors=True)


def rpm_repo(text, url, key=None):
    """the package's own .repo with its address on the loopback (and, before the package is there, the key's file)"""
    t = re.sub(r"^baseurl=.*$", "baseurl=" + url + "$basearch", text, flags=re.M)
    return re.sub(r"^gpgkey=.*$", "gpgkey=file://" + key, t, flags=re.M) if key else t


def other_repo(url, key):
    return ("[dn-sy-other]\nname=DeepNile's suite's other package\nbaseurl=%s\nenabled=1\ngpgcheck=1\nrepo_gpgcheck=0\ngpgkey=file://%s\n" % (url, key))


def sy4():
    as_root(False)
    need("createrepo_c", "dnf5", "gpg")
    asc, fpr = archive_key()
    bad, out = [], {}
    t = tempdir("dn-sy4-")
    srv = dnf = None
    try:
        for name, vs in (("rpm-a", VERS[:1]), ("rpm-b", VERS[:2]), ("rpm-c", VERS)):
            shutil.rmtree(w(name), ignore_errors=True)
            code, o = repo_py("rpm", w(name), [pkg("rpm", v) for v in vs])
            if code != 0:
                bad.append("%s: %s" % (name, o.strip()[-300:]))
        for name, vs in (("other-rpm-a", ("1.0",)), ("other-rpm-b", ("1.0", "1.1"))):
            shutil.rmtree(w(name), ignore_errors=True)
            os.makedirs(w(name))
            for v in vs:
                shutil.copyfile(w("other-rpms", "%s-%s-1.noarch.rpm" % (OTHER, v)), w(name, "%s-%s-1.noarch.rpm" % (OTHER, v)))
            code, o = sh(["createrepo_c", "--quiet", "--no-database", w(name)])
            if code != 0:
                bad.append("createrepo_c: " + o[-200:])
        if read(w("rpm-c", "deepnile.asc")) != read(asc):
            bad.append("the repository's deepnile.asc is not the key")
        srv = Serve(WORK)
        files, _ = rpm_tree(pkg("rpm", "0.1.1"))
        text = files["etc/yum.repos.d/deepnile.repo"][0].decode()
        if read(w("rpm-c", "deepnile.repo")).decode() != text:
            bad.append("the repository's deepnile.repo is not the package's")
        dnf = Dnf()
        dnf.repos({"deepnile": rpm_repo(text, srv.url + "rpm-c/", asc)})
        code, o = dnf.run("makecache")
        vs = dnf.versions("deepnile")
        out["makecache"] = (code, vs)
        if code != 0 or vs != list(VERS):
            bad.append("the repository: %s %r" % (out["makecache"], o.strip()[-200:]))
        h = other_key(t)
        for name in ("bad-key", "bad-unsigned"):
            d = os.path.join(t, name)
            shutil.copytree(w("rpm-c"), d)
            md = os.path.join(d, "x86_64", "repodata", "repomd.xml")
            os.remove(md + ".asc")
            if name == "bad-key":
                sh(["gpg", "--homedir", h, "--batch", "--yes", "--pinentry-mode", "loopback", "--passphrase", "", "--armor", "--detach-sign",
                    "--output", md + ".asc", md])
        srv2 = Serve(t)
        try:
            for name in ("bad-key", "bad-unsigned"):
                dnf.repos({"deepnile": rpm_repo(text, srv2.url + name + "/", asc)})
                code, o = dnf.run("makecache")
                vs = dnf.versions("deepnile")
                why = [ln for ln in o.splitlines() if "GPG" in ln or "signature" in ln.lower()]
                out[name] = (code, vs, (why[-1] if why else "")[:100])
                if code == 0 or vs:
                    bad.append("%s not refused: %r" % (name, o.strip()[-200:]))
        finally:
            srv2.close()
        gpg_end(h)
        # the newest three kept
        code, o = build("rpm", "0.0.9", out=os.path.join(t, "old"))
        code, o = repo_py("rpm", os.path.join(t, "four"), [os.path.join(t, "old", "deepnile-0.0.9-1.x86_64.rpm")] + [pkg("rpm", v) for v in VERS])
        kept = sorted(os.listdir(os.path.join(t, "four", "x86_64"))) if code == 0 else []
        out["four given"] = (code, len([k for k in kept if k.endswith(".rpm")]), "left out (older than the newest 3): deepnile-0.0.9-1.x86_64.rpm" in o)
        if out["four given"] != (0, 3, True):
            bad.append("four versions: %s" % (out["four given"],))
    finally:
        if srv:
            srv.close()
        if dnf:
            dnf.close()
        shutil.rmtree(t, ignore_errors=True)
        gpg_end(w("key", "gnupg"))
    report("SY4", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


# ---------------------------------------------------------------- SY5-SY13: installed by root (99.4-99.6, SY-I1-SY-I3)
def root_start(kind):
    """the root run's shared things, once: the package manager's own folder, the server, the test mirror and its words
    for the check; at the run's end everything the suite added is taken away again (dpkg or rpm directly: no hook)"""
    if ST.get("kind"):
        return ST
    as_root(True)
    need(*(("dpkg", "dpkg-query", "apt-get", "apt-mark", "setpriv") if kind == "deb" else ("rpm", "dnf5", "rpmkeys", "setpriv")))
    ST.update(kind=kind, srv=Serve(WORK), pm=Apt() if kind == "deb" else Dnf(), homes=None, users=None)
    atexit.register(root_end)
    r = repo()
    p = pkg(kind, "0.1.1")
    r.release(30, ver="0.1.1", path=(DEB if kind == "deb" else RPM) % "0.1.1", payload=p, logged=True)
    os.makedirs("/etc/deepnile", exist_ok=True)
    shutil.copyfile(r.root, SYROOT)
    os.chmod(SYROOT, 0o644)
    put(WORDS, "--test --data /nonexistent/dn-sy --update-mirror %s --update-root %s\n" % (r.url, SYROOT), 0o644)
    ST["sha12"] = sha(p)[:12]
    return ST


def root_end():
    kind = ST.get("kind")
    try:
        if os.path.exists("/opt/deepnile/dn-engine"):
            os.chmod("/opt/deepnile/dn-engine", 0o755)
        if kind == "deb":
            sh(["apt-mark", "unhold", "deepnile"])
            for n in ("deepnile", OTHER):
                if deb_status(n)[1]:
                    sh(["dpkg", "--purge", n])
            if os.path.exists("/etc/apt/preferences.d/deepnile"):
                os.remove("/etc/apt/preferences.d/deepnile")
        elif kind == "rpm":
            for n in ("deepnile", OTHER):
                if sh(["rpm", "-q", n])[0] == 0:
                    sh(["rpm", "-e", n])
            for ln in sh(["rpmkeys", "--list"])[1].splitlines():
                if "DeepNile packages" in ln:
                    sh(["rpmkeys", "--delete", ln.split()[0]])
            if os.path.exists(KEEPOUT):
                os.remove(KEEPOUT)
        if kind:
            shutil.rmtree(STATE, ignore_errors=True)
            if os.path.isdir("/var/lib/deepnile") and not os.listdir("/var/lib/deepnile"):
                os.rmdir("/var/lib/deepnile")
        for f in (WORDS, SYROOT):
            if os.path.exists(f):
                os.remove(f)
        if os.path.isdir("/etc/deepnile") and not os.listdir("/etc/deepnile"):
            os.rmdir("/etc/deepnile")
    finally:
        for k in ("srv", "pm"):
            if ST.get(k):
                ST[k].close()
        ST.clear()


def selftest_ok():
    if not os.access("/opt/deepnile/dn-engine", os.X_OK):
        return False, "no /opt/deepnile/dn-engine"
    code, o = sh(["/opt/deepnile/dn-engine", "--selftest"], timeout=300)
    return code == 0 and not re.search(r"^FAIL", o, re.M), o.strip().splitlines()[0][:60] if o.strip() else ""


def installed_ok(kind, v, bad):
    asc, _ = archive_key()
    files, dirs = installed_tree(kind)
    for x in tree_diff(files, dirs, want_files(kind, v), asc):
        bad.append(x)
    if os.path.exists(MARK):
        bad.append("the change mark is left")


def sy5():
    s = root_start("deb")
    apt, bad, out = s["pm"], [], {}
    if deb_status("deepnile")[1] or os.path.exists("/opt/deepnile"):
        raise RuntimeError("deepnile is on this computer already: the case needs one without it")
    s["homes"], s["users"] = homes(), users()
    text = deb_member(pkg("deb", "0.1.0"), "etc/apt/sources.list.d/deepnile.sources")   # the downloaded .deb's own source
    apt.sources({"deepnile": apt_source(text, s["srv"].url + "apt-a")})
    cu, ou, warn = apt.update()
    code, o = apt.get("install", "deepnile")
    v, st = deb_status("deepnile")
    out["install"] = (cu, len(warn), code, v, st)
    if (cu, len(warn), code, v, st) != (0, 0, 0, "0.1.0", "install ok installed"):
        bad.append("the install: %s %r" % (out["install"], (ou + o).strip()[-300:]))
    installed_ok("deb", "0.1.0", bad)
    # 128.2: the postinst's pins file allows the installed version alone; no record; the state's folder root's, 0755
    out["pins"] = apt.pins()
    if out["pins"] != (["0.1.0"], True):
        bad.append("128.2, the pins file: %s" % (out["pins"],))
    pf = os.path.join(apt.T, "prefs", "deepnile")
    if os.path.exists(pf) and (stat.S_IMODE(os.stat(pf).st_mode), os.stat(pf).st_uid) != (0o644, 0):
        bad.append("the pins file's mode or owner")
    if last_of(LAST) is not None or os.path.exists("/etc/apt/preferences.d/deepnile"):
        bad.append("a record after the install, or a pins file in the system's own folder")
    if not os.path.isdir(STATE) or stat.S_IMODE(os.stat(STATE).st_mode) != 0o755:
        bad.append("128.5: the state's folder")
    ok, line = selftest_ok()
    out["selftest"] = line
    if not ok:
        bad.append("the engine's selftest failed")
    f = forbidden("deb")
    if f:
        bad.append("SY-I1: " + ", ".join(f[:4]))
    report("SY5", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def deb_src_now(s, repo_name):
    return apt_source(read("/etc/apt/sources.list.d/deepnile.sources").decode(), s["srv"].url + repo_name)


def sy6():
    s = root_start("deb")
    apt, bad, out = s["pm"], [], {}
    if deb_status("deepnile")[0] != "0.1.0":
        raise RuntimeError("SY6 follows SY5 (0.1.0 installed)")
    apt.sources({"deepnile": deb_src_now(s, "apt-b")})
    cu, ou, warn = apt.update()
    out["the index check"] = (apt.pins(), last_of(LAST))   # 128.3: 0.1.1 allowed (asked here, or by SY21 before)
    if out["the index check"] != ((["0.1.0", "0.1.1"], True), None):
        bad.append("128.3, 0.1.1 not allowed: %s" % (out["the index check"],))
    code, o = apt.get("upgrade")
    v = deb_status("deepnile")[0]
    said = "DeepNile: ok 0.1.1 %s (the release keys vouch for deepnile 0.1.1)" % s["sha12"] in o
    out["upgrade"] = (cu, len(warn), code, v, said)
    if out["upgrade"] != (0, 0, 0, "0.1.1", True):
        bad.append("the upgrade: %s %r" % (out["upgrade"], (ou + o).strip()[-400:]))
    installed_ok("deb", "0.1.1", bad)
    report("SY6", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def sy7():
    s = root_start("deb")
    apt, bad, out = s["pm"], [], {}
    if deb_status("deepnile")[0] != "0.1.1":
        raise RuntimeError("SY7 follows SY6 (0.1.1 installed)")
    url = s["srv"].url
    apt.sources({"deepnile": deb_src_now(s, "apt-b"), "other": other_source(url + "other-a/")})
    vb = read(VERDICTS) if os.path.exists(VERDICTS) else None
    cu, ou, _ = apt.update()
    asked = (read(VERDICTS) if os.path.exists(VERDICTS) else None) != vb   # SY-I9: nothing undecided offered, nothing asked
    code, o = apt.get("install", OTHER)   # a run with no DeepNile file: the check starts nothing (SY-I3)
    out["the other 1.0"] = (cu, code, deb_status(OTHER)[0], "DeepNile" in o, asked)
    if out["the other 1.0"] != (0, 0, "1.0", False, False):
        bad.append("the other package: %s %r" % (out["the other 1.0"], o.strip()[-200:]))
    # 128 (changed by P129): 0.1.2, not in the release keys' targets, kept out at the index check with its record; the
    # upgrade goes through with the other package's update, no hold needed
    apt.sources({"deepnile": deb_src_now(s, "apt-c"), "other": other_source(url + "other-b/")})
    cu, ou, warn = apt.update()
    cand, _ = apt.policy("deepnile")
    out["0.1.2 offered"] = (cu, len(warn), apt.pins(), last_of(LAST), cand)
    if out["0.1.2 offered"] != (0, 0, (["0.1.1"], True), ("0.1.2", "refused", "no_target", "index"), "0.1.1"):
        bad.append("128.3, 0.1.2 not kept out: %s %r" % (out["0.1.2 offered"], ou.strip()[-300:]))
    code, o = apt.get("upgrade")
    out["the upgrade"] = (code, deb_status("deepnile")[0], deb_status(OTHER)[0], "DeepNile" in o, os.path.exists(MARK))
    if out["the upgrade"] != (0, "0.1.1", "1.1", False, False):
        bad.append("SY-I8, the upgrade: %s %r" % (out["the upgrade"], o.strip()[-400:]))
    installed_ok("deb", "0.1.1", bad)
    report("SY7", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def sy8():
    s = root_start("deb")
    apt, bad, out = s["pm"], [], {}
    if deb_status("deepnile")[0] != "0.1.1" or deb_status(OTHER)[0] not in ("1.1", "1.2"):
        raise RuntimeError("SY8 follows SY7 (or SY20)")
    os.chmod("/opt/deepnile/dn-engine", 0)   # the engine cannot run
    code, o = apt.get("install", "--reinstall", OTHER)
    out["another run"] = (code, "DeepNile" in o)
    if out["another run"] != (0, False):
        bad.append("a run without DeepNile was stopped: %r" % o.strip()[-300:])
    # 128.8: the index check with the engine unrunnable (0.1.2's verdict made 6 hours old, so that it is asked): the
    # update ends 0, 0.1.2 kept out, the record says it waits
    age_verdict(VERDICTS, "0.1.2")
    cu, ou, warn = apt.update()
    cand, _ = apt.policy("deepnile")
    out["the update, no engine"] = (cu, len(warn), apt.pins(), last_of(LAST), cand)
    if out["the update, no engine"] != (0, 0, (["0.1.1"], True), ("0.1.2", "cannot_ask", "no_answer", "index"), "0.1.1"):
        bad.append("the update with no engine: %s %r" % (out["the update, no engine"], ou.strip()[-300:]))
    # a local file is not bound by the pins (P128 W4): the gate refuses it (no_engine), and the record then says install
    code, o = apt.get("install", pkg("deb", "0.1.2"))
    out["the local 0.1.2"] = (code, deb_status("deepnile")[0], "refused no_engine" in o, last_of(LAST), apt.pins())
    if out["the local 0.1.2"] != (100, "0.1.1", True, ("0.1.2", "cannot_ask", "no_engine", "install"), (["0.1.1"], True)):
        bad.append("the local 0.1.2 with no engine: %s %r" % (out["the local 0.1.2"], o.strip()[-300:]))
    code, o = apt.get("remove", "deepnile")
    out["remove"] = (code, deb_status("deepnile")[1])
    if out["remove"] != (0, "deinstall ok config-files"):
        bad.append("the removal: %s %r" % (out["remove"], o.strip()[-300:]))
    report("SY8", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def sy9():
    s = root_start("deb")
    apt, bad, out = s["pm"], [], {}
    if deb_status("deepnile")[1] != "deinstall ok config-files":
        raise RuntimeError("SY9 follows SY8 (removed, not purged)")
    gone = [p for p in ["/opt/deepnile", "/usr/share/applications/%s.desktop" % APPID, "/etc/apt/apt.conf.d/50deepnile", "/usr/share/doc/deepnile"]
            + ["/usr/share/icons/hicolor/%dx%d/apps/%s.png" % (n, n, APPID) for n in SIZES] if os.path.lexists(p)]
    src = "/etc/apt/sources.list.d/deepnile.sources"
    kept = os.path.isfile(src)
    prof = "/etc/apparmor.d/deepnile"                      # 105.5: a conffile, kept until the purge as the source
    out["removed"] = (gone, kept, os.path.isfile(prof))
    if gone or not kept or not os.path.isfile(prof):
        bad.append("after the removal: left %s, the source kept %s, the profile kept %s" % (gone, kept, os.path.isfile(prof)))
    # 128.2, 128.5: the pins file and the state went with the removal
    out["the pins and the state"] = (apt.pins(), os.path.exists("/var/lib/deepnile"), os.path.exists("/etc/apt/preferences.d/deepnile"))
    if out["the pins and the state"] != (None, False, False):
        bad.append("128.2, 128.5, after the removal: %s" % (out["the pins and the state"],))
    if kept:   # the kept source still works: its key is inside it (99.1)
        apt.sources({"deepnile": deb_src_now(s, "apt-c")})
        cu, ou, warn = apt.update()
        out["the kept source"] = (cu, len(warn))
        if cu != 0 or warn:
            bad.append("apt update over the kept source: %s %s" % (cu, warn[:3]))
    code, o = apt.get("purge", "deepnile", OTHER)
    out["purge"] = (code, deb_status("deepnile")[1], os.path.exists(src), os.path.exists(prof))
    if code != 0 or deb_status("deepnile")[1] not in (None, "unknown ok not-installed") or os.path.exists(src) or os.path.exists(prof):
        bad.append("the purge: %s %r" % (out["purge"], o.strip()[-200:]))
    hd = home_diff(s["homes"]) if s.get("homes") else ["no snapshot"]
    if hd:
        bad.append("SY-I1, a home changed: " + ", ".join(hd[:4]))
    if s.get("users") != users():
        bad.append("SY-I1: a user or group was added")
    out["homes"] = len(s.get("homes") or {})
    report("SY9", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def rpm_v(name):
    code, o = sh_out(["rpm", "-q", "--qf", "%{VERSION}", name])
    return o.strip() if code == 0 else None


def rpm_repo_now(s, name):
    return rpm_repo(read("/etc/yum.repos.d/deepnile.repo").decode(), s["srv"].url + name + "/")


def sy10():
    s = root_start("rpm")
    dnf, bad, out = s["pm"], [], {}
    asc, _ = archive_key()
    if rpm_v("deepnile") or os.path.exists("/opt/deepnile"):
        raise RuntimeError("deepnile is on this computer already: the case needs one without it")
    s["homes"], s["users"] = homes(), users()
    files, _ = rpm_tree(pkg("rpm", "0.1.0"))
    dnf.repos({"deepnile": rpm_repo(files["etc/yum.repos.d/deepnile.repo"][0].decode(), s["srv"].url + "rpm-a/", asc)})
    code, o = dnf.run("install", "deepnile")
    out["install"] = (code, rpm_v("deepnile"))
    if out["install"] != (0, "0.1.0"):
        bad.append("the install: %s %r" % (out["install"], o.strip()[-300:]))
    installed_ok("rpm", "0.1.0", bad)
    ok, line = selftest_ok()
    out["selftest"] = line
    if not ok:
        bad.append("the engine's selftest failed")
    f = forbidden("rpm")
    if f:
        bad.append("SY-I1: " + ", ".join(f[:4]))
    report("SY10", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def sy11():
    s = root_start("rpm")
    dnf, bad, out = s["pm"], [], {}
    if rpm_v("deepnile") != "0.1.0":
        raise RuntimeError("SY11 follows SY10 (0.1.0 installed)")
    dnf.repos({"deepnile": rpm_repo_now(s, "rpm-b")})
    code, o = dnf.run("upgrade", "deepnile")
    out["upgrade"] = (code, rpm_v("deepnile"), "DeepNile: ok 0.1.1 %s" % s["sha12"] in o)
    if out["upgrade"][:2] != (0, "0.1.1"):
        bad.append("the upgrade: %s %r" % (out["upgrade"], o.strip()[-400:]))
    if not out["upgrade"][2]:
        bad.append("the check's ok is not in dnf's output: %r" % o.strip()[-300:])
    installed_ok("rpm", "0.1.1", bad)
    report("SY11", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def sy12():
    s = root_start("rpm")
    dnf, bad, out = s["pm"], [], {}
    asc, _ = archive_key()
    if rpm_v("deepnile") != "0.1.1":
        raise RuntimeError("SY12 follows SY11 (0.1.1 installed)")
    url = s["srv"].url
    dnf.repos({"deepnile": rpm_repo_now(s, "rpm-b"), "other": other_repo(url + "other-rpm-a/", asc)})
    code, o = dnf.run("install", OTHER)
    out["the other 1.0"] = (code, rpm_v(OTHER))
    if out["the other 1.0"] != (0, "1.0"):
        bad.append("the other package: %s %r" % (out["the other 1.0"], o.strip()[-200:]))
    dnf.repos({"deepnile": rpm_repo_now(s, "rpm-c"), "other": other_repo(url + "other-rpm-b/", asc)})
    # 131.3: the metadata's load (as dnf-makecache's timer) asks the release keys about rpm-c's versions: 0.1.1 vouched,
    # 0.1.0 and 0.1.2 not, so both kept out; the record: 0.1.2 at the index
    code, o = dnf.run("makecache")
    out["makecache"] = (code, keepout_of(KEEPOUT), last_of(LAST))
    if out["makecache"] != (0, (["0.1.0", "0.1.2"], True), ("0.1.2", "refused", "no_target", "index")):
        bad.append("the index check at the load: %s %r" % (out["makecache"], o.strip()[-300:]))
    mode = stat.S_IMODE(os.stat(KEEPOUT).st_mode) if os.path.exists(KEEPOUT) else None
    out["the file's mode"] = oct(mode) if mode is not None else None
    if mode != 0o644:
        bad.append("the keep-out file's mode: %s" % out["the file's mode"])
    code, o = dnf.run("upgrade")
    out["upgrade"] = (code, rpm_v("deepnile"), rpm_v(OTHER), os.path.exists(MARK), "DeepNile: refused" in o, keepout_of(KEEPOUT))
    if out["upgrade"] != (0, "0.1.1", "1.1", False, False, (["0.1.0", "0.1.2"], True)):
        bad.append("the next upgrade: %s %r" % (out["upgrade"], o.strip()[-400:]))
    installed_ok("rpm", "0.1.1", bad)
    report("SY12", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def sy22():
    """131.3 (round P133; root, after SY12): the run that meets a refused version first. The other package back at 1.0,
    the keep-out file and the verdicts taken away, a fresh cache: dnf upgrade plans 0.1.2 with the other's 1.1 (the
    index check's file comes too late for its own run), the gate stops it with the .deb's words and keeps it out; the
    next dnf upgrade takes the other's update alone"""
    s = root_start("rpm")
    dnf, bad, out = s["pm"], [], {}
    asc, _ = archive_key()
    if rpm_v("deepnile") != "0.1.1" or rpm_v(OTHER) != "1.1":
        raise RuntimeError("SY22 follows SY12")
    url = s["srv"].url
    dnf.repos({"deepnile": rpm_repo_now(s, "rpm-c"), "other": other_repo(url + "other-rpm-b/", asc)})
    code, o = dnf.run("downgrade", OTHER)
    out["the other back"] = (code, rpm_v(OTHER))
    if out["the other back"] != (0, "1.0"):
        bad.append("the other package back at 1.0: %s %r" % (out["the other back"], o.strip()[-200:]))
    for f in (KEEPOUT, VERDICTS, LAST):
        if os.path.exists(f):
            os.remove(f)
    dnf.repos({"deepnile": rpm_repo_now(s, "rpm-c"), "other": other_repo(url + "other-rpm-b/", asc)})
    code, o = dnf.run("upgrade")
    said = ("refused no_target" in o and "DeepNile keeps it out from now on: install your updates again and the others go through" in o
            and "--exclude" not in o)
    out["the first run"] = (code != 0, rpm_v("deepnile"), rpm_v(OTHER), os.path.exists(MARK), said, last_of(LAST), keepout_of(KEEPOUT))
    if out["the first run"] != (True, "0.1.1", "1.0", False, True, ("0.1.2", "refused", "no_target", "install"), (["0.1.0", "0.1.2"], True)):
        bad.append("the first run: %s %r" % (out["the first run"], o.strip()[-500:]))
    code, o = dnf.run("upgrade")
    out["the next"] = (code, rpm_v("deepnile"), rpm_v(OTHER), "DeepNile: refused" in o)
    if out["the next"] != (0, "0.1.1", "1.1", False):
        bad.append("the next run: %s %r" % (out["the next"], o.strip()[-400:]))
    installed_ok("rpm", "0.1.1", bad)
    report("SY22", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def sy13():
    s = root_start("rpm")
    dnf, bad, out = s["pm"], [], {}
    if rpm_v("deepnile") != "0.1.1" or rpm_v(OTHER) != "1.1":
        raise RuntimeError("SY13 follows SY12")
    os.chmod("/opt/deepnile/dn-engine", 0)
    code, o = dnf.run("reinstall", OTHER)
    out["another run"] = (code,)
    if code != 0:
        bad.append("a run without DeepNile was stopped: %r" % o.strip()[-300:])
    if os.path.exists(KEEPOUT):   # 131: so this run meets 0.1.2 at the gate (its index check's file comes after it)
        os.remove(KEEPOUT)
    code, o = dnf.run("upgrade", "deepnile")
    out["a DeepNile update"] = (code != 0, rpm_v("deepnile"), "refused no_engine" in o, last_of(LAST))
    if out["a DeepNile update"] != (True, "0.1.1", True, ("0.1.2", "cannot_ask", "no_engine", "install")):
        bad.append("a DeepNile update with no engine: %s %r" % (out["a DeepNile update"], o.strip()[-300:]))
    code, o = dnf.run("remove", "deepnile", OTHER)
    gone = [p for p in ["/opt/deepnile", "/usr/share/applications/%s.desktop" % APPID, "/etc/yum.repos.d/deepnile.repo",
                        "/etc/pki/rpm-gpg/RPM-GPG-KEY-deepnile", "/etc/dnf/libdnf5-plugins/actions.d/deepnile.actions", KEEPOUT, "/usr/share/licenses/deepnile"]
            + ["/usr/share/icons/hicolor/%dx%d/apps/%s.png" % (n, n, APPID) for n in SIZES] if os.path.lexists(p)]
    out["remove"] = (code, rpm_v("deepnile"), gone, os.path.exists("/var/lib/deepnile"))   # 128.5: the state goes too
    if out["remove"] != (0, None, [], False):
        bad.append("the removal: %s %r" % (out["remove"], o.strip()[-300:]))
    hd = home_diff(s["homes"]) if s.get("homes") else ["no snapshot"]
    if hd:
        bad.append("SY-I1, a home changed: " + ", ".join(hd[:4]))
    if s.get("users") != users():
        bad.append("SY-I1: a user or group was added")
    out["homes"] = len(s.get("homes") or {})
    report("SY13", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


# ---------------------------------------------------------------- SY17: one program a user (99.7)
def sy17():
    as_root(False)
    bad, out = [], {}
    t = tempdir("dn-sy17-")
    try:
        sysdir = os.path.join(t, "opt-deepnile")
        shutil.copytree(os.path.join(stage("0.1.1"), "program"), sysdir, symlinks=True)
        put(os.path.join(sysdir, "installed-by"), "deb\n")
        home = os.path.join(t, "home")
        mine = os.path.join(home, ".local", "opt", "deepnile")
        marker = os.path.join(t, "handed-over.txt")
        script = "#!/bin/sh\nprintf '%%s\\n' \"$@\" > '%s'\n" % marker
        rt = os.path.join(t, "rt")
        os.makedirs(rt, mode=0o700)
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS")}
        env.update(HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"), XDG_DATA_HOME=os.path.join(home, ".local", "share"), XDG_RUNTIME_DIR=rt)
        entry = os.path.join(home, ".config", "autostart", "deepnile.desktop")

        def frame(name, extra=()):
            data = os.path.join(t, "data-" + name)
            if os.path.exists(marker):
                os.remove(marker)
            r = subprocess.run([os.path.join(sysdir, "dn-shell"), "--background", "--test", "--data", data] + list(extra), env=env, capture_output=True, timeout=60)
            logs = os.path.join(data, "logs")
            log = "".join(read(os.path.join(logs, n)).decode("utf-8", "replace") for n in sorted(os.listdir(logs))) if os.path.isdir(logs) else ""
            handed = read(marker).decode().split("\n")[:4] if os.path.exists(marker) else None
            return r.returncode, log, handed, data

        def mine_shell(kind):
            shutil.rmtree(mine, ignore_errors=True)
            os.makedirs(mine)
            if kind != "none":
                put(os.path.join(mine, "install.json"), '{"version": "0.1.1"}\n')
            real = os.path.join(t, "per-user-shell")
            put(real, script, 0o755)
            if kind == "file":
                put(os.path.join(mine, "dn-shell"), script, 0o755)
            elif kind == "link":
                os.symlink(real, os.path.join(mine, "dn-shell"))
            elif kind == "not runnable":
                put(os.path.join(mine, "dn-shell"), script, 0o644)
        # (a) this user's own install: exec'd with the frame's words
        mine_shell("file")
        code, log, handed, data = frame("a")
        out["own"] = (code, handed, "HANDOVER this user's own install opens instead" in log)
        if code != 0 or handed != ["--background", "--test", "--data", data] or not out["own"][2] or os.path.exists(entry):
            bad.append("the hand-over: %s, entry %s" % (out["own"], os.path.exists(entry)))
        # (b) a link, (c) a file that cannot run: no hand-over; the system's frame runs (here: no display, it ends)
        for i, kind in enumerate(("link", "not runnable")):
            mine_shell(kind)
            code, log, handed, _ = frame("bc"[i])
            out[kind] = (code, handed, "HANDOVER no hand-over" in log, "FAILED no display" in log)
            if out[kind] != (1, None, True, True):
                bad.append("%s: %s" % (kind, out[kind]))
        # the first run's start at sign-in entry: written in (b), naming the system's program; never once the engine has run
        e1 = read(entry).decode() if os.path.exists(entry) else ""
        out["entry"] = ("Exec=%s/dn-shell --background" % sysdir) in e1.splitlines()
        if not out["entry"]:
            bad.append("the first run's entry: %r" % e1[:200])
        os.remove(entry) if os.path.exists(entry) else None
        mine_shell("none")   # (d) no record: no hand-over at all; the engine has run (its engine.json): no entry
        data_d = os.path.join(t, "data-d")
        put(os.path.join(data_d, "engine.json"), "{}\n", 0o600)
        code, log, handed, _ = frame("d")
        out["no record"] = (code, handed, "HANDOVER" in log, os.path.exists(entry))
        if out["no record"] != (1, None, False, False):
            bad.append("no record: %s" % (out["no record"],))
        # (e), (f) 105.3: the user's dn-shell a script that writes down its words and refuses a check (exit 5).
        # (e) AppArmor's restriction (the test switch acts as it): never started, not even for its check;
        # (f) the check run with cause off and refused: no hand-over. The system's frame runs (no display: it ends).
        mine_shell("file")
        refuse = "#!/bin/sh\nprintf '%%s\\n' \"$@\" >> '%s'\n[ \"$1\" = --sandbox-check ] && exit 5\nexit 0\n" % marker
        put(os.path.join(mine, "dn-shell"), refuse, 0o755)
        lines = {"apparmor": "HANDOVER no hand-over: AppArmor's restriction on user namespaces is on, so this user's own install is not started (105.3)",
                 "off": "HANDOVER no hand-over: this user's own install cannot start WebKit's sandbox here (105)"}
        want = {"apparmor": None, "off": ["--sandbox-check", "--test", "--test-sandbox", "off"]}
        for name, cause in (("e", "apparmor"), ("f", "off")):
            code, log, handed, _ = frame(name, ("--test-sandbox-user", cause))
            key = "user " + cause
            out[key] = (code, handed, lines[cause] in log, "opens instead" in log, "FAILED no display" in log)
            if out[key] != (1, want[cause], True, False, True):
                bad.append("%s: %s" % (key, out[key]))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    report("SY17", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


# ---------------------------------------------------------------- LB2, LB3: libcurl and libcrypto opened when the engine runs (100)
LIBDIRS = ("/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib")


def lib_path(name):
    return next((os.path.join(d, name) for d in LIBDIRS if os.path.exists(os.path.join(d, name))), None)


def lb2():
    """LB2 on this distribution (a user): the engine (DN_ENGINE, built on Ubuntu) names none of libcurl, libcrypto, libssl
    (LIB-I3); its selftest passes, its library line naming the libcrypto the system's libcurl needs; started with --test
    --data, its process maps that libcurl and one libcrypto, that one (LIB-I1); stopped, its data folder removed"""
    as_root(False)
    if WIN:
        raise RuntimeError("LB2 runs on Linux")
    need("readelf")
    bad, out = [], {}
    curl = lib_path("libcurl.so.4")
    code, o = sh_out(["readelf", "-d", curl]) if curl else (1, "")
    brought = re.findall(r"\[(libcrypto\.so\.\d+)\]", o)
    want = brought[0] if brought else next((n for n in ("libcrypto.so.4", "libcrypto.so.3") if lib_path(n)), "none")
    out["the system's"] = "libcurl %s, its libcrypto %s" % (bool(curl), want)
    code, o = sh_out(["readelf", "-d", "-V", ENGINE])
    named = sorted(set(re.findall(r"lib(?:curl|crypto|ssl)[^\] ]*|(?:CURL|OPENSSL)_[0-9A-Z_.]+", o)))
    out["named"] = named or "none"
    if code != 0 or named:
        bad.append("the engine's file names %s (readelf exit %d)" % (named, code))
    code, o = sh([ENGINE, "--selftest"], timeout=300)
    lines = [ln for ln in o.splitlines() if "libraries (100)" in ln]
    fails = [ln for ln in o.splitlines() if ln.startswith("FAIL")]
    out["selftest"] = "exit %d, %s; libraries %d of %d ok" % (code, o.splitlines()[0][:40] if o else "", sum(ln.startswith("ok") for ln in lines), len(lines))
    if code != 0 or fails or len(lines) != 4 or not all(ln.startswith("ok") for ln in lines) or \
            ("; %s: opened, every call found" % want) not in lines[0]:
        bad.append("selftest: %s %s" % (lines[:1], fails[:3]))
    data = tempdir("dn-lb2-data-")
    p = subprocess.Popen([ENGINE, "--test", "--data", data], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        def maps():
            try:
                with open("/proc/%d/maps" % p.pid, encoding="utf-8", errors="replace") as f:
                    return f.read()
            except OSError:
                return ""
        wait_for(lambda: "libcrypto" in maps() and "libcurl" in maps(), 15)
        m = maps()
        cryptos = sorted({os.path.realpath(x) for x in re.findall(r"(/\S*libcrypto\S*)", m)})
        curls = sorted({os.path.realpath(x) for x in re.findall(r"(/\S*libcurl\S*)", m)})
        out["maps"] = "libcrypto %s, libcurl %s" % ([os.path.basename(x) for x in cryptos], [os.path.basename(x) for x in curls])
        if len(cryptos) != 1 or len(curls) != 1 or not lib_path(want) or os.path.realpath(lib_path(want)) != cryptos[0]:
            bad.append("the running engine's maps: %s (want one, %s)" % (cryptos, want))
    finally:
        p.terminate()
        try:
            p.wait(30)
        except subprocess.TimeoutExpired:
            p.kill(); p.wait()
    log = "".join(open(f, encoding="utf-8", errors="replace").read() for f in sorted(
        os.path.join(data, "logs", n) for n in (os.listdir(os.path.join(data, "logs")) if os.path.isdir(os.path.join(data, "logs")) else [])))
    if "REFUSED" in log or " NOTE this system's libcurl" in log or "START dn-engine" not in log:
        bad.append("its log: %r" % [ln[:120] for ln in log.splitlines() if "START" in ln or "REFUSED" in ln or "libcurl" in ln][:3])
    shutil.rmtree(data, ignore_errors=True)
    report("LB2", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:6]) if bad else ""))


LB3_INNER = r"""
E=$1; U=$2; EMPTY=$3; D=$4; L=$5
for f in libcrypto.so.3 libssl.so.3; do
  [ -e "$L/$f" ] || { echo "MISSING $f"; exit 9; }
  mount --bind "$EMPTY" "$L/$f" || { echo "HIDE-FAILED $f"; exit 9; }
done
echo "HIDDEN $(stat -L -c %s "$L/libcrypto.so.3") $(stat -L -c %s "$L/libssl.so.3")"
runuser -u "$U" -- "$E" --test --data "$D" > /dev/null 2>&1; echo "ENGINE-CODE $?"
runuser -u "$U" -- "$E" --selftest > "$D.selftest" 2>&1; echo "SELFTEST-CODE $?"
"""


def lb3():
    """LB3 (Ubuntu, root for the mount only; the programs as the user DN_SY_USER, dn by default): in a mount namespace of
    its own, libcrypto.so.3 and libssl.so.3 hidden (an empty file bound over each): the engine with --test --data ends
    with code 5, its REFUSED line naming libcrypto; its selftest fails, naming both libraries; outside, nothing changed"""
    as_root(True)
    need("unshare", "runuser", "mount")
    user = os.environ.get("DN_SY_USER", "dn")
    L = "/usr/lib/x86_64-linux-gnu"
    bad, out = [], {}
    before = os.path.getsize(os.path.join(L, "libcrypto.so.3"))
    t = tempdir("dn-lb3-")
    os.chmod(t, 0o755)
    empty, inner = os.path.join(t, "empty"), os.path.join(t, "inner.sh")
    put(empty, b"", 0o644)
    put(inner, LB3_INNER, 0o755)
    code, data = sh(["runuser", "-u", user, "--", "mktemp", "-d", "/tmp/dn-lb3-data.XXXXXX"])
    data = data.strip()
    try:
        if code != 0 or not data.startswith("/tmp/dn-lb3-data."):
            raise RuntimeError("no data folder for %s: %r" % (user, data[:200]))
        code, o = sh(["unshare", "-m", "--propagation", "private", "bash", inner, ENGINE, user, empty, data, L], timeout=600)
        said = dict(ln.split(" ", 1) for ln in o.strip().splitlines() if " " in ln)
        out["hidden"] = said.get("HIDDEN", o.strip()[:120])
        out["the engine's code"] = said.get("ENGINE-CODE")
        if code != 0 or said.get("HIDDEN") != "0 0" or said.get("ENGINE-CODE") != "5":
            bad.append("the namespace's run: exit %d, %r" % (code, o.strip()[:300]))
        logs = os.path.join(data, "logs")
        log = "".join(open(os.path.join(logs, n), encoding="utf-8", errors="replace").read() for n in sorted(os.listdir(logs))) if os.path.isdir(logs) else ""
        refused = [ln for ln in log.splitlines() if " REFUSED " in ln]
        out["REFUSED"] = refused[0].split(" REFUSED ", 1)[1][:150] if refused else None
        if not refused or "libcrypto.so.4 or libcrypto.so.3 could not be opened" not in refused[0] or "START dn-engine" not in log:
            bad.append("its log: %r" % log.strip().splitlines()[-3:])
        st = open(data + ".selftest", encoding="utf-8", errors="replace").read() if os.path.exists(data + ".selftest") else ""
        first = next((ln for ln in st.splitlines() if "libraries (100)" in ln), "")
        out["selftest"] = "%s; %s" % (said.get("SELFTEST-CODE"), first[:150])
        if said.get("SELFTEST-CODE") != "1" or not first.startswith("FAIL") or "libcurl.so.4 could not be opened" not in first or \
                "libcrypto.so.4 or libcrypto.so.3 could not be opened" not in first:
            bad.append("the selftest: %r" % first)
        after = os.path.getsize(os.path.join(L, "libcrypto.so.3"))
        out["outside"] = "%d bytes before, %d after" % (before, after)
        if after != before or after == 0:
            bad.append("outside the namespace: libcrypto.so.3 %d bytes, %d before" % (after, before))
    finally:
        shutil.rmtree(t, ignore_errors=True)
        if data.startswith("/tmp/dn-lb3-data."):
            shutil.rmtree(data, ignore_errors=True)
            if os.path.exists(data + ".selftest"):
                os.remove(data + ".selftest")
    report("LB3", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:6]) if bad else ""))


# program-spec 105.5's profile, byte for byte as the spec writes it (this suite's own copy, not syspkg.py's)
APPARMOR_WANT = ("abi <abi/4.0>,\ninclude <tunables/global>\n\nprofile deepnile /opt/deepnile/dn-shell flags=(unconfined) {\n"
                 "  userns,\n\n  # Site-specific additions and overrides. See local/README for details.\n"
                 "  include if exists <local/deepnile>\n}\n")


def sb6():
    """program-spec 105.5 (round P103d; Ubuntu, a user): the .deb's AppArmor profile as the spec writes it, a conffile;
    postinst loads it at configure only where AppArmor is on, and a parser that fails never fails it (SB-I5); postrm's
    purge unloads it by its name and removes its cache and local file, a removal does not; apparmor_parser, where this
    distribution has it, reads it. The scripts run as copies whose root paths are the case's own folders (a user)."""
    as_root(False)
    need("dpkg-deb", "dpkg-shlibdeps", "gpg")
    bad, out = [], {}
    t = tempdir("dn-sb6-")
    try:
        code, o = build("deb", "0.1.1", out=os.path.join(t, "debs"))   # its own build: the suite's may be older than 105
        deb = os.path.join(t, "debs", "deepnile_0.1.1_amd64.deb")
        if code != 0 or not os.path.isfile(deb):
            raise RuntimeError("the .deb was not built: " + o.strip()[-300:])
        files, _ = tar_of(["dpkg-deb", "--fsys-tarfile", deb])
        prof = files.get("etc/apparmor.d/deepnile")
        out["the profile"] = bool(prof) and prof[0] == APPARMOR_WANT.encode() and prof[1] == 0o644 and prof[2:] == (0, 0)
        if not out["the profile"]:
            bad.append("the profile: %r" % (prof[:2] if prof else None,))
        names = [n for n in files if "apparmor" in n]
        if names != ["etc/apparmor.d/deepnile"]:
            bad.append("SB-I2, AppArmor files: %s" % names)
        cfiles, _ = tar_of(["dpkg-deb", "--ctrl-tarfile", deb])
        conf = cfiles.get("conffiles", (b"",))[0].decode().splitlines()
        out["conffiles"] = conf
        if conf != ["/etc/apt/sources.list.d/deepnile.sources", "/etc/apparmor.d/deepnile"]:
            bad.append("conffiles: %s" % conf)
        # the scripts, their root paths turned into the case's own (the same words otherwise), with stubs first on PATH:
        # aa-enabled answers $AA; apparmor_parser writes its words into a file and fails
        root = os.path.join(t, "root")
        stub = os.path.join(t, "stub")
        put(os.path.join(stub, "aa-enabled"), "#!/bin/sh\nexit ${AA:-1}\n", 0o755)
        put(os.path.join(stub, "apparmor_parser"), "#!/bin/sh\necho \"$*\" >> \"%s/parser.txt\"\nexit 1\n" % t, 0o755)
        # 127.2: systemctl answers $PK (0 active, 3 inactive: the default, so the steps above meet no PackageKit);
        # busctl writes its words and ends $BUSRC
        # 127.2a: once busctl was called the daemon has gone (3), unless STAY=1 (it never goes: the wait is bounded)
        put(os.path.join(stub, "systemctl"), "#!/bin/sh\n[ -z \"$STAY\" ] && [ -f \"%s/busctl.txt\" ] && exit 3\nexit ${PK:-3}\n" % t, 0o755)
        put(os.path.join(stub, "busctl"), "#!/bin/sh\necho \"$*\" >> \"%s/busctl.txt\"\nexit ${BUSRC:-0}\n" % t, 0o755)
        # 128.2: apt-config names the case's preferences folder, or nothing (NOAPTCONF: apt's own folder then)
        put(os.path.join(stub, "apt-config"), "#!/bin/sh\n[ -n \"$NOAPTCONF\" ] && exit 1\necho \"d='%s/etc/apt/preferences.d/'\"\n" % os.path.join(t, "root"), 0o755)

        def mapped(body):
            s = body.decode()
            for a in ("/sys/kernel/security/apparmor/.remove", "/etc/apparmor.d", "/var/cache/apparmor", "/opt/deepnile", "/var/lib/deepnile",
                      "/etc/apt/preferences.d/"):
                s = s.replace(a, root + a)
            return s

        for n in ("postinst", "postrm"):
            put(os.path.join(t, n), mapped(cfiles[n][0]), 0o755)
        put(os.path.join(root, "etc", "apparmor.d", "deepnile"), APPARMOR_WANT)

        def run_script(name, arg, aa):
            pt = os.path.join(t, "parser.txt")
            if os.path.exists(pt):
                os.remove(pt)
            env = dict(os.environ, PATH=stub + ":" + os.environ.get("PATH", ""), AA=str(aa))
            r = subprocess.run(["sh", os.path.join(t, name), arg], capture_output=True, text=True, env=env, timeout=30)
            calls = read(pt).decode().splitlines() if os.path.exists(pt) else []
            return r.returncode, calls

        want_call = ["-r -T -W %s/etc/apparmor.d/deepnile" % root]
        for arg, aa, want in (("configure", 0, want_call), ("configure", 1, []), ("abort-upgrade", 0, [])):
            code, calls = run_script("postinst", arg, aa)
            out["postinst %s, AppArmor %s" % (arg, "on" if aa == 0 else "off")] = (code, len(calls))
            if code != 0 or calls != want:
                bad.append("postinst %s with aa-enabled %d: exit %d, the parser asked %s" % (arg, aa, code, calls))
        rm = os.path.join(root, "sys", "kernel", "security", "apparmor", ".remove")
        local = os.path.join(root, "etc", "apparmor.d", "local", "deepnile")
        cache = os.path.join(root, "var", "cache", "apparmor", "abc123", "deepnile")
        for arg in ("remove", "purge"):
            put(rm, b"")
            put(local, b"# the owner's lines\n")
            put(cache, b"cache")
            code, _ = run_script("postrm", arg, 0)
            said, left = read(rm), [os.path.basename(os.path.dirname(x)) + "/deepnile" for x in (local, cache) if os.path.exists(x)]
            out["postrm " + arg] = (code, said.decode(), len(left))
            want_said, want_left = (b"deepnile", []) if arg == "purge" else (b"", ["local/deepnile", "abc123/deepnile"])
            if code != 0 or said != want_said or left != want_left:
                bad.append("postrm %s: exit %d, .remove got %r, left %s" % (arg, code, said, left))
        # 127.2: a running PackageKit asked to quit at postinst configure and postrm remove and purge; never when it is
        # not running, never at another step, never from inside PackageKit (a copy of sh named packagekitd above the
        # script), and a failing call never fails the step
        pkn = os.path.join(t, "packagekitd")
        shutil.copy(shutil.which("sh"), pkn)

        def pk_run(name, arg, pk, busrc=0, inside=False, stay=False):
            bt = os.path.join(t, "busctl.txt")
            if os.path.exists(bt):
                os.remove(bt)
            env = dict(os.environ, PATH=stub + ":" + os.environ.get("PATH", ""), AA="1", PK=str(pk), BUSRC=str(busrc))
            env.pop("STAY", None)
            if stay:
                env["STAY"] = "1"
            cmd = ["sh", os.path.join(t, name), arg]
            if inside:   # a compound, so the copy stays the script's parent (no exec of the last command)
                cmd = [pkn, "-c", "sh '%s' %s; exit $?" % (os.path.join(t, name), arg)]
            t0 = time.time()
            r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60)
            pk_run.took = time.time() - t0
            calls = read(bt).decode().splitlines() if os.path.exists(bt) else []
            return r.returncode, len([c for c in calls if "SuggestDaemonQuit" in c and "--system" in c])

        quit_cases = ((("postinst", "configure", 0), 1), (("postinst", "configure", 3), 0), (("postinst", "abort-upgrade", 0), 0),
                      (("postrm", "remove", 0), 1), (("postrm", "purge", 0), 1), (("postrm", "remove", 3), 0),
                      (("postrm", "abort-install", 0), 0))
        for (n, arg, pk), want in quit_cases:
            if n == "postrm":
                put(rm, b"")
            code, calls = pk_run(n, arg, pk)
            out["%s %s, PackageKit %s: calls" % (n, arg, "running" if pk == 0 else "not running")] = (code, calls)
            if code != 0 or calls != want:
                bad.append("127.2: %s %s with PackageKit %s: exit %d, %d calls, not %d" % (n, arg, pk, code, calls, want))
        for n, arg in (("postinst", "configure"), ("postrm", "remove")):
            code, calls = pk_run(n, arg, 0, inside=True)
            out["%s %s inside packagekitd: calls" % (n, arg)] = (code, calls)
            if code != 0 or calls != 0:
                bad.append("PQ-I2: %s %s inside packagekitd: exit %d, %d calls" % (n, arg, code, calls))
        code, calls = pk_run("postinst", "configure", 0)
        out["postinst configure, the daemon gone at once: seconds"] = round(pk_run.took, 1)
        if pk_run.took > 5:
            bad.append("127.2a: the wait went on after the daemon had gone: %.1f s" % pk_run.took)
        code, calls = pk_run("postinst", "configure", 0, stay=True)
        out["postinst configure, the daemon never going: exit, calls, seconds"] = (code, calls, round(pk_run.took, 1))
        if code != 0 or calls != 1 or not 18 <= pk_run.took <= 30:
            bad.append("127.2a: a daemon that never goes: exit %d, %d calls, %.1f s" % (code, calls, pk_run.took))
        code, calls = pk_run("postinst", "configure", 0, busrc=1)
        out["postinst configure, the call failing"] = (code, calls)
        if code != 0 or calls != 1:
            bad.append("PQ-I1: postinst configure with busctl failing: exit %d, %d calls" % (code, calls))
        # 128.2 (P129): postinst configure runs the check's pins step, never at another step, and its failure never fails
        # the step; postrm remove and purge take the pins file (where apt-config says, or apt's own folder when it says
        # nothing) and the check's state
        pc = os.path.join(t, "pkgcheck.txt")
        put(os.path.join(root, "opt", "deepnile", "pkgcheck.sh"), "#!/bin/sh\necho \"$*\" >> \"%s\"\nexit 1\n" % pc, 0o755)
        for arg, want in (("configure", ["pins"]), ("abort-upgrade", [])):
            if os.path.exists(pc):
                os.remove(pc)
            code, _ = run_script("postinst", arg, 1)
            got = read(pc).decode().splitlines() if os.path.exists(pc) else []
            out["postinst %s: the pins step" % arg] = (code, got)
            if code != 0 or got != want:
                bad.append("128.2: postinst %s: exit %d, the check asked %s" % (arg, code, got))
        pins_f = os.path.join(root, "etc", "apt", "preferences.d", "deepnile")
        st_dir = os.path.join(root, "var", "lib", "deepnile")
        for arg, noconf in (("remove", False), ("purge", False), ("remove", True), ("abort-install", False)):
            put(pins_f, "Package: deepnile\nPin: version *\nPin-Priority: -1\n")
            put(os.path.join(st_dir, "pkgcheck", "verdicts"), "x\n")
            put(rm, b"")
            env = dict(os.environ, PATH=stub + ":" + os.environ.get("PATH", ""), AA="1")
            env.pop("NOAPTCONF", None)
            if noconf:
                env["NOAPTCONF"] = "1"
            rr = subprocess.run(["sh", os.path.join(t, "postrm"), arg], capture_output=True, text=True, env=env, timeout=60)
            left = [os.path.basename(x) for x in (pins_f, st_dir) if os.path.exists(x)]
            want_left = [] if arg in ("remove", "purge") else ["deepnile", "deepnile"]
            out["postrm %s%s: left" % (arg, ", apt-config silent" if noconf else "")] = (rr.returncode, left)
            if rr.returncode != 0 or left != want_left:
                bad.append("128.2: postrm %s%s: exit %d, left %s" % (arg, " (apt-config silent)" if noconf else "", rr.returncode, left))
        parser = shutil.which("apparmor_parser") or ("/sbin/apparmor_parser" if os.path.exists("/sbin/apparmor_parser") else None)
        if parser:
            pf = os.path.join(t, "deepnile.profile")
            put(pf, APPARMOR_WANT)
            r = subprocess.run([parser, "-Q", "-K", pf], capture_output=True, text=True, timeout=60)
            out["apparmor_parser -Q -K"] = r.returncode
            if r.returncode != 0:
                bad.append("apparmor_parser: %d %r" % (r.returncode, (r.stdout + r.stderr).strip()[-200:]))
        else:
            out["apparmor_parser"] = "not on this distribution"
    finally:
        shutil.rmtree(t, ignore_errors=True)
        gpg_end(w("key", "gnupg"))
    report("SB6", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def sy18():
    """127.1 (root, Ubuntu; after SY9): a package manager that read apt's configuration before DeepNile's removal (as
    PackageKit's daemon or Synaptic keep it) stands as a lab's file holding the installed 50deepnile's line; after the
    purge, an install of the suite's other package ends 0. Then the line as 99.5 had it before P126, in the same file:
    the same install ends 100 with error code 127 (the fault, in the same room)"""
    s = root_start("deb")
    apt, bad, out = s["pm"], [], {}
    if deb_status("deepnile")[1] not in (None, "unknown ok not-installed") or deb_status(OTHER)[0]:
        raise RuntimeError("SY18 follows SY9 (neither DeepNile nor the other package installed)")
    held = "/etc/apt/apt.conf.d/49dn-sy18-held"
    url = s["srv"].url
    try:
        text = deb_member(pkg("deb", "0.1.0"), "etc/apt/sources.list.d/deepnile.sources")
        apt.sources({"deepnile": apt_source(text, url + "apt-a"), "other": other_source(url + "other-a/")})
        cu, ou, warn = apt.update()
        code, o = apt.get("install", "deepnile")
        conf = read("/etc/apt/apt.conf.d/50deepnile").decode().splitlines()
        line = [x for x in conf if x.startswith("DPkg::Pre-Install-Pkgs")]
        uline = [x for x in conf if x.startswith("APT::Update::Post-Invoke-Success")]
        out["installed, the line"] = (code, deb_status("deepnile")[0], line == [HOOK_LINE], uline == [INDEX_LINE])
        if out["installed, the line"] != (0, "0.1.0", True, True):
            bad.append("the install: %s %r" % (out["installed, the line"], line + uline))
        put(held, "// the suite's SY18: a manager that read 50deepnile before the removal\n" + "\n".join(line + uline) + "\n", 0o644)
        code, o = apt.get("purge", "deepnile")
        out["purged"] = (code, deb_status("deepnile")[1], os.path.exists("/opt/deepnile/pkgcheck.sh"), os.path.exists("/etc/apt/apt.conf.d/50deepnile"))
        if code != 0 or os.path.exists("/opt/deepnile/pkgcheck.sh") or os.path.exists("/etc/apt/apt.conf.d/50deepnile"):
            bad.append("the purge: %s %r" % (out["purged"], o.strip()[-200:]))
        cu, ou, warn = apt.update()   # 128.3: the held update line, its script gone
        out["the update, the held line of 128.3"] = (cu, [x for x in warn if x.startswith("E:")][:2])
        if out["the update, the held line of 128.3"] != (0, []):
            bad.append("SY-I9 with the held update line: %s" % (out["the update, the held line of 128.3"],))
        code, o = apt.get("install", OTHER)
        out["the other, the held line of 127.1"] = (code, deb_status(OTHER)[0], "error code (127)" in o)
        if out["the other, the held line of 127.1"] != (0, "1.0", False):
            bad.append("SY-I3 with the held line: %s %r" % (out["the other, the held line of 127.1"], o.strip()[-300:]))
        put(held, "// the suite's SY18: the lines without 127.1's test and 128.3's || true\n" + HOOK_LINE_OLD + "\n" + INDEX_LINE_BARE + "\n", 0o644)
        cu, ou, warn = apt.update()
        out["the update, its line without || true"] = (cu, "Post-Invoke-Success" in ou)
        if out["the update, its line without || true"] != (100, True):
            bad.append("the update line's baseline: %s %r" % (out["the update, its line without || true"], ou.strip()[-300:]))
        code, o = apt.get("install", "--reinstall", OTHER)
        out["the other, the line before P126"] = (code, "error code (127)" in o)
        if out["the other, the line before P126"] != (100, True):
            bad.append("the baseline did not show the fault: %s %r" % (out["the other, the line before P126"], o.strip()[-300:]))
    finally:
        if os.path.exists(held):
            os.remove(held)
        apt.get("purge", OTHER)
        apt.sources({})
    out["left"] = (os.path.exists(held), deb_status(OTHER)[0])
    report("SY18", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


# ---------------------------------------------------------------- P129 (program-spec 128): the index check and its pins
def pins_of(path):
    """128.2's pins file: (the versions it allows at 500, in its order; whether it is whole: every record deepnile's, the
    last one `*` at -1, nothing else), or None when there is no file"""
    if not os.path.isfile(path):
        return None
    allowed, whole = [], True
    blocks = [b for b in read(path).decode("utf-8", "replace").split("\n\n") if b.strip()]
    for i, b in enumerate(blocks):
        f = {}
        for ln in b.splitlines():
            k, _, v = ln.partition(": ")
            if k != "Explanation":
                f[k] = v
        if f.get("Package") != "deepnile" or set(f) != {"Package", "Pin", "Pin-Priority"}:
            whole = False
        elif i == len(blocks) - 1:
            whole = whole and f["Pin"] == "version *" and f["Pin-Priority"] == "-1"
        elif f["Pin-Priority"] == "500" and f["Pin"].startswith("version ") and f["Pin"] != "version *":
            allowed.append(f["Pin"][8:])
        else:
            whole = False
    return allowed, whole


def keepout_of(path):
    """131.1's keep-out file: (the versions it keeps out, in its order; whether it is whole: two comment lines, then
    [deepnile] and one excludepkgs line of deepnile-V-* patterns), or None when there is no file"""
    if not os.path.isfile(path):
        return None
    lines = read(path).decode("utf-8", "replace").splitlines()
    body = [ln for ln in lines if not ln.startswith("#")]
    whole = len(lines) == 4 and len(body) == 2 and body[0] == "[deepnile]" and body[1].startswith("excludepkgs=")
    vs = []
    for p in (body[1][len("excludepkgs="):].split(",") if whole else []):
        m = re.fullmatch(r"deepnile-(\d+\.\d+\.\d+)-\*", p)
        if m:
            vs.append(m.group(1))
        else:
            whole = False
    return vs, whole


def last_of(path):
    """128.5's record: (version, verdict, why, where), or None when there is no file"""
    if not os.path.isfile(path):
        return None
    d = dict(ln.split(" ", 1) for ln in read(path).decode("utf-8", "replace").splitlines() if " " in ln)
    return d.get("version"), d.get("verdict"), d.get("why"), d.get("where")


def age_verdict(path, v, secs=21601):
    """version v's verdicts made secs older (the suite cannot wait the 6 hours of 128.3's step 2)"""
    lines = []
    for ln in read(path).decode().splitlines():
        f = ln.split()
        if len(f) == 6 and f[0] == v:
            f[5] = str(int(f[5]) - secs)
        lines.append(" ".join(f))
    put(path, "\n".join(lines) + "\n")


def put_atomic(path, text):
    """a file written beside and renamed over (a reader never sees it half written); Windows may refuse the rename for a
    moment while the engine has it open"""
    tmp = path + ".new"
    with open(tmp, "wb") as fh:
        fh.write(text.encode("utf-8"))
    for _ in range(50):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp, path)


def verify_index(pairs, kind, mirror, root):
    """dn-engine --verify-index: (exit, its lines, what it left in its temporary folder, whether a data folder was made)"""
    t, data = tempdir("dn-sy-tmp-"), tempdir("dn-sy-data-")
    env = dict(os.environ)
    env.update({"TMP": t, "TEMP": t} if WIN else {"TMPDIR": t})
    args = [ENGINE, "--test", "--data", data, "--update-mirror", mirror, "--update-root", root, "--verify-index", pairs, "--kind", kind]
    r = subprocess.run(args, input=b"", capture_output=True, env=env, timeout=150, **TU.NOWIN)
    lines = r.stdout.decode("utf-8", "replace").strip().splitlines()
    left = sorted(os.listdir(t))
    made = os.listdir(data) if os.path.isdir(data) else []
    shutil.rmtree(t, ignore_errors=True); shutil.rmtree(data, ignore_errors=True)
    return r.returncode, lines, left, made


def sy19():
    r = repo()
    body = b"a test package standing for deepnile 0.1.1, not a real one\n" * 300
    pf = pkg_file(r, "deepnile_0.1.1_amd64.deb", body)
    r.release(20, ver="0.1.1", path=DEB % "0.1.1", payload=pf, logged=True)
    h, n = hashlib.sha256(body).hexdigest(), len(body)
    h2 = hashlib.sha256(bytes(b ^ 1 for b in body)).hexdigest()
    cases, bad = [], []

    def pair(v, z, hh):
        return "%s:%s:%s" % (v, z, hh)

    def case(name, want_code, want, pairs, kind="deb", mirror=None):
        code, lines, left, made = verify_index(pairs, kind, mirror or r.url, r.root)
        ok = (code == want_code and len(lines) == len(want) and all(ln.startswith(w0) for ln, w0 in zip(lines, want))
              and not left and not made)
        cases.append((name, ok))
        if not ok:
            bad.append("%s: exit %s, %r, left %s, made %s" % (name, code, [x[:100] for x in lines][:4], left, made))

    case("ok", 0, ["ok 0.1.1"], pair("0.1.1", n, h))
    case("another sha256", 1, ["refused 0.1.1 hash:"], pair("0.1.1", n, h2))
    case("another size", 1, ["refused 0.1.1 length:"], pair("0.1.1", n - 5, h))
    case("no_target", 1, ["refused 0.1.2 no_target:"], pair("0.1.2", n, h))
    case("the rpm's kind", 1, ["refused 0.1.1 no_target:"], pair("0.1.1", n, h), kind="rpm")
    case("three in one run, in order", 1, ["ok 0.1.1", "refused 0.1.2 no_target:", "refused 0.1.1 hash:"],
         ",".join([pair("0.1.1", n, h), pair("0.1.2", n, h), pair("0.1.1", n, h2)]))
    case("malformed pairs beside a good one", 1, ["refused 0.1 bad_version:", "refused 0.1.1 bad_version:", "refused 0.1.1 bad_version:", "ok 0.1.1"],
         ",".join([pair("0.1", n, h), pair("0.1.1", "12x", h), pair("0.1.1", n, h.upper()), pair("0.1.1", n, h)]))
    case("malformed alone: no mirror asked", 1, ["refused - bad_version:"], "::", mirror="http://127.0.0.1:9/")
    case("17 pairs: 16 lines", 0, ["ok 0.1.1"] * 16, ",".join([pair("0.1.1", n, h)] * 17))
    case("no mirror answers", 2, ["cannot_ask 0.1.1 ", "cannot_ask 0.1.2 "], ",".join([pair("0.1.1", n, h), pair("0.1.2", n, h)]),
         mirror="http://127.0.0.1:9/")
    case("usage", 1, ["refused usage:"], pair("0.1.1", n, h), kind="exe")
    r2 = os.path.join(r.T, "root-v2h19.json")
    r.rel("halt", "--old", r.root, "--version", "0.1.1", "--out", r2)
    r.rel("sign", "--file", r2, "--key", r.kp("root1")); r.rel("sign", "--file", r2, "--key", r.kp("root2"), "--append")
    r.publish("2.root.json", r2)
    try:
        case("halted", 1, ["refused 0.1.1 halted:"], pair("0.1.1", n, h))
    finally:
        os.remove(os.path.join(r.M, "2.root.json"))
    case("ok again once the halt is gone from the mirror", 0, ["ok 0.1.1"], pair("0.1.1", n, h))
    report("SY19", not bad, "%d of %d cases%s" % (sum(1 for _, ok in cases if ok), len(cases), ("; " + "; ".join(bad)) if bad else ""))


def sy21():
    """128.10 (root, Ubuntu; after SY5): cannot_ask. The check's words name a mirror that answers nothing (port 9 on the
    loopback: the test mirror stopped, as the engine sees it): apt-get update ends 0, 0.1.1 kept out, the record says
    cannot_ask at the index; the mirror's words back, the next apt-get update asks again and allows it, the record gone"""
    s = root_start("deb")
    apt, bad, out = s["pm"], [], {}
    if deb_status("deepnile")[0] != "0.1.0":
        raise RuntimeError("SY21 follows SY5 (0.1.0 installed)")
    words = read(WORDS)
    try:
        put(WORDS, words.decode().replace(repo().url, "http://127.0.0.1:9/"), 0o644)
        apt.sources({"deepnile": deb_src_now(s, "apt-b")})
        cu, ou, warn = apt.update()
        cand, _ = apt.policy("deepnile")
        lr = last_of(LAST)
        out["the mirror silent"] = (cu, len(warn), apt.pins(), lr, cand)
        if (cu, len(warn), apt.pins(), cand) != (0, 0, (["0.1.0"], True), "0.1.0") or not lr or lr[:2] != ("0.1.1", "cannot_ask") or lr[3] != "index":
            bad.append("the mirror silent: %s %r" % (out["the mirror silent"], (ou + "").strip()[-300:]))
    finally:
        put(WORDS, words, 0o644)
    cu, ou, warn = apt.update()
    cand, _ = apt.policy("deepnile")
    out["the mirror back"] = (cu, len(warn), apt.pins(), last_of(LAST), cand)
    if out["the mirror back"] != (0, 0, (["0.1.0", "0.1.1"], True), None, "0.1.1"):
        bad.append("the mirror back: %s %r" % (out["the mirror back"], ou.strip()[-300:]))
    report("SY21", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


def sy20():
    """128.10 (root, Ubuntu; after SY7): the release keys vouch for 0.1.2 (the test mirror's new release): within 6 hours
    of its refusal it is not asked again; 6 hours later (its verdict's time moved back) apt-get update allows it. Then the
    release keys halt it: apt-get upgrade stops at the gate (100, refused halted), the pins file without 0.1.2 and the
    record saying install; apt-get upgrade again ends 0 with the other package's 1.2, deepnile kept at 0.1.1"""
    s = root_start("deb")
    r = repo()
    apt, bad, out = s["pm"], [], {}
    if deb_status("deepnile")[0] != "0.1.1" or deb_status(OTHER)[0] != "1.1":
        raise RuntimeError("SY20 follows SY7 (0.1.1 and the other 1.1 installed)")
    url = s["srv"].url
    flat_repo(w("other-c"), [other_deb(v, w("other-debs")) for v in ("1.0", "1.1", "1.2")])
    r.release(31, ver="0.1.2", path=DEB % "0.1.2", payload=pkg("deb", "0.1.2"), logged=True)
    apt.sources({"deepnile": deb_src_now(s, "apt-c"), "other": other_source(url + "other-c/")})
    cu, ou, _ = apt.update()
    out["vouched, within 6 hours"] = (cu, apt.pins(), last_of(LAST))
    if out["vouched, within 6 hours"] != (0, (["0.1.1"], True), ("0.1.2", "refused", "no_target", "index")):
        bad.append("asked again within 6 hours: %s" % (out["vouched, within 6 hours"],))
    age_verdict(VERDICTS, "0.1.2")
    cu, ou, _ = apt.update()
    cand, _ = apt.policy("deepnile")
    out["vouched, 6 hours later"] = (cu, apt.pins(), last_of(LAST), cand)
    if out["vouched, 6 hours later"] != (0, (["0.1.1", "0.1.2"], True), None, "0.1.2"):
        bad.append("not allowed 6 hours later: %s %r" % (out["vouched, 6 hours later"], ou.strip()[-200:]))
    r2 = os.path.join(r.T, "root-v2h20.json")
    r.rel("halt", "--old", r.root, "--version", "0.1.2", "--out", r2)
    r.rel("sign", "--file", r2, "--key", r.kp("root1")); r.rel("sign", "--file", r2, "--key", r.kp("root2"), "--append")
    r.publish("2.root.json", r2)
    try:
        code, o = apt.get("upgrade")
        out["halted: the gate"] = (code, "DeepNile: refused halted" in o, "keeps it out from now on" in o, deb_status("deepnile")[0],
                                   deb_status(OTHER)[0], apt.pins(), last_of(LAST))
        if out["halted: the gate"] != (100, True, True, "0.1.1", "1.1", (["0.1.1"], True), ("0.1.2", "refused", "halted", "install")):
            bad.append("the gate's take-out: %s %r" % (out["halted: the gate"], o.strip()[-400:]))
        code, o = apt.get("upgrade")
        out["the next upgrade"] = (code, deb_status("deepnile")[0], deb_status(OTHER)[0], "DeepNile" in o)
        if out["the next upgrade"] != (0, "0.1.1", "1.2", False):
            bad.append("SY-I8, the next upgrade: %s %r" % (out["the next upgrade"], o.strip()[-300:]))
    finally:
        os.remove(os.path.join(r.M, "2.root.json"))
    installed_ok("deb", "0.1.1", bad)
    report("SY20", not bad, "; ".join("%s %s" % kv for kv in out.items()) + ("; " + "; ".join(bad[:10]) if bad else ""))


# SB7's stand-in for the engine: each pair answered from the case's table (answers.txt: V SHA256 LINE), no line at all
# while engine-silent is there, the gate's line from gate.txt; every call written down
SB7_ENGINE = r'''#!/bin/sh
T='@T@'
echo "$*" >> "$T/engine-calls.txt"
[ -f "$T/engine-silent" ] && exit 2
list=""
while [ $# -gt 0 ]; do
  case "$1" in
    --verify-index) list="$2"; shift 2 ;;
    --verify-package) cat > /dev/null; cat "$T/gate.txt"; exit 1 ;;
    *) shift ;;
  esac
done
for p in $(printf '%s' "$list" | tr ',' ' '); do
  v="${p%%:*}"; h="${p##*:}"
  a="$(awk -v v="$v" -v h="$h" '$1 == v && $2 == h { sub(/^[^ ]+ [^ ]+ /, ""); print; exit }' "$T/answers.txt" 2> /dev/null)"
  [ -n "$a" ] || a="refused $v no_target: the stand-in's targets name no such version"
  printf '%s\n' "$a"
done
'''


def sb7():
    """128.3-128.5 (round P129; Ubuntu, a user): the index check's logic and the gate's take-out. pkgcheck.sh runs as a
    copy whose root paths are the case's folders, with stubs first on PATH for apt-cache (the case's records), apt-config
    (the case's preferences folder), dpkg-query (the installed version), setpriv (the rest run as the user) and logger (a
    file), and a stand-in engine answering each pair from the case's table: no root, no network"""
    as_root(False)
    need("dpkg", "flock", "timeout", "sha256sum", "paste")
    bad, out = [], {}
    t = tempdir("dn-sb7-")
    try:
        root, stub = os.path.join(t, "root"), os.path.join(t, "stub")
        src = read(os.path.join(LIN, "pkgcheck.sh")).decode()
        for a in ("/opt/deepnile", "/etc/deepnile/pkgcheck-test", "/var/lib/deepnile", "/etc/apt/preferences.d/"):
            src = src.replace(a, root + a)
        script = os.path.join(t, "pkgcheck.sh")
        put(script, src, 0o755)
        prefs = os.path.join(root, "etc", "apt", "preferences.d")
        os.makedirs(prefs)
        state = os.path.join(root, "var", "lib", "deepnile", "pkgcheck")
        pins_f, last_f, verd_f = os.path.join(prefs, "deepnile"), os.path.join(state, "last"), os.path.join(state, "verdicts")
        put(os.path.join(root, "etc", "deepnile", "pkgcheck-test"), "--test --data /nonexistent/dn-sb7\n")
        put(os.path.join(stub, "apt-cache"), '#!/bin/sh\necho "$*" >> "%s/apt-cache-calls.txt"\n[ -f "%s/apt-cache.txt" ] || exit 100\ncat "%s/apt-cache.txt"\n' % (t, t, t), 0o755)
        put(os.path.join(stub, "apt-config"), "#!/bin/sh\necho \"d='%s/'\"\n" % prefs, 0o755)
        put(os.path.join(stub, "dpkg-query"), '#!/bin/sh\ncat "%s/installed.txt" 2> /dev/null\n' % t, 0o755)
        put(os.path.join(stub, "setpriv"), '#!/bin/sh\nwhile [ $# -gt 0 ]; do case "$1" in --*) shift ;; *) break ;; esac; done\nexec "$@"\n', 0o755)
        put(os.path.join(stub, "logger"), '#!/bin/sh\necho "$*" >> "%s/log.txt"\n' % t, 0o755)
        # date: a fixed second while the case's file is there (step (i2)), else the system's
        put(os.path.join(stub, "date"), '#!/bin/sh\nif [ -f "%s/date-fixed" ] && [ "$*" = "+%%s" ]; then cat "%s/date-fixed"; exit 0; fi\nexec /bin/date "$@"\n' % (t, t), 0o755)
        eng = os.path.join(root, "opt", "deepnile", "dn-engine")
        put(eng, SB7_ENGINE.replace("@T@", t), 0o755)
        env = dict(os.environ, PATH=stub + ":" + os.environ.get("PATH", ""), LC_ALL="C")
        H = {}

        def hk(k):
            if k not in H:
                H[k] = hashlib.sha256(k.encode()).hexdigest()
            return H[k]

        def recs(*rows):   # (version, hash key): apt-cache show's records, one a source
            put(os.path.join(t, "apt-cache.txt"), "".join(
                "Package: deepnile\nVersion: %s\nArchitecture: amd64\nInstalled-Size: 9\nSize: 4096\nSHA256: %s\nDescription: x\n\n" % (v, hk(k))
                for v, k in rows))

        answers = []

        def answer(v, k, line):
            answers.append("%s %s %s\n" % (v, hk(k), line))
            put(os.path.join(t, "answers.txt"), "".join(answers))

        def calls():
            p = os.path.join(t, "engine-calls.txt")
            return read(p).decode().splitlines() if os.path.exists(p) else []

        def asked(before):
            new = calls()[before:]
            if len(new) != 1:
                return len(new)
            w0 = new[0].split()
            lst = w0[w0.index("--verify-index") + 1] if "--verify-index" in w0 else ""
            return [p.split(":")[0] for p in lst.split(",") if p]

        def idx():
            n0 = len(calls())
            r = subprocess.run(["sh", script, "index"], env=env, capture_output=True, text=True, timeout=200)
            return r.returncode, r.stdout, asked(n0)

        def step(name, got, want):
            out[name] = got
            if got != want:
                bad.append("%s: %s, not %s" % (name, got, want))

        put(os.path.join(t, "installed.txt"), "0.1.0")
        put(last_f, "version 0.0.9\nverdict refused\nwhy hash\nwhere index\nat 1\n")   # a stale record
        # (a) a vouched version allowed, the stale record gone; a version that is not X.Y.Z never asked
        recs(("0.1.0", "0.1.0"), ("0.1.1", "0.1.1"), ("0.1.5~rc1", "0.1.5~rc1"))
        answer("0.1.1", "0.1.1", "ok 0.1.1")
        code, so, a = idx()
        step("a vouched one", (code, so, pins_of(pins_f), last_of(last_f), a), (0, "", (["0.1.0", "0.1.1"], True), None, ["0.1.0", "0.1.1"]))
        mode = stat.S_IMODE(os.stat(pins_f).st_mode) if os.path.exists(pins_f) else None
        head = read(pins_f).decode().splitlines()[:2] if os.path.exists(pins_f) else []
        step("the pins file's mode and first lines", (mode, [x.startswith("Explanation: ") for x in head]), (0o644, [True, True]))
        # (b) a refused one kept out, with its record; only the undecided version asked
        recs(("0.1.0", "0.1.0"), ("0.1.1", "0.1.1"), ("0.1.2", "0.1.2"))
        code, so, a = idx()
        step("a refused one", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0", "0.1.1"], True), ("0.1.2", "refused", "no_target", "index"), ["0.1.2"]))
        # (c) within 6 hours not asked again
        code, so, a = idx()
        step("within 6 hours", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0", "0.1.1"], True), ("0.1.2", "refused", "no_target", "index"), 0))
        # (d) 6 hours later asked again, and now vouched for
        age_verdict(verd_f, "0.1.2")
        answer("0.1.2", "0.1.2", "ok 0.1.2")
        code, so, a = idx()
        step("6 hours later", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0", "0.1.1", "0.1.2"], True), None, ["0.1.2"]))
        # (e) cannot_ask: kept out with its record; asked again at the next check, with no wait
        recs(("0.1.0", "0.1.0"), ("0.1.1", "0.1.1"), ("0.1.2", "0.1.2"), ("0.1.3", "0.1.3"))
        put(os.path.join(t, "engine-silent"), "")
        code, so, a = idx()
        step("cannot_ask", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0", "0.1.1", "0.1.2"], True), ("0.1.3", "cannot_ask", "no_answer", "index"), ["0.1.3"]))
        os.remove(os.path.join(t, "engine-silent"))
        answer("0.1.3", "0.1.3", "ok 0.1.3")
        code, so, a = idx()
        step("cannot_ask, the next check", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0", "0.1.1", "0.1.2", "0.1.3"], True), None, ["0.1.3"]))
        base = [("0.1.0", "0.1.0"), ("0.1.1", "0.1.1"), ("0.1.2", "0.1.2"), ("0.1.3", "0.1.3")]
        # (f) one version, two records with other hashes (two sources): kept out, the refused record's words
        recs(*(base + [("0.1.4", "0.1.4"), ("0.1.4", "0.1.4b")]))
        answer("0.1.4", "0.1.4", "ok 0.1.4")
        answer("0.1.4", "0.1.4b", "refused 0.1.4 hash: the index's sha256 is not the signed one")
        code, so, a = idx()
        step("two records, one refused", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0", "0.1.1", "0.1.2", "0.1.3"], True), ("0.1.4", "refused", "hash", "index"), ["0.1.4", "0.1.4"]))
        # (f2) two records, both said ok: still two SHA256 for one version, kept out
        recs(*(base + [("0.1.6", "0.1.6"), ("0.1.6", "0.1.6b")]))
        answer("0.1.6", "0.1.6", "ok 0.1.6")
        answer("0.1.6", "0.1.6b", "ok 0.1.6")
        code, so, a = idx()
        step("two records, both ok", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0", "0.1.1", "0.1.2", "0.1.3"], True), ("0.1.6", "refused", "other", "index"), ["0.1.6", "0.1.6"]))
        # (g) no record at all (apt-cache failing): nothing asked, the pins file as it was, no record
        os.remove(os.path.join(t, "apt-cache.txt"))
        code, so, a = idx()
        step("no record", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0", "0.1.1", "0.1.2", "0.1.3"], True), None, 0))
        # (h) a damaged state: a line that does not read is dropped, and its version asked again
        recs(*base)
        keep = [ln for ln in read(verd_f).decode().splitlines() if not ln.startswith("0.1.1 ")]
        put(verd_f, "a line that does not read\n" + "\n".join(keep) + "\n0.1.1 %s ok - index 1 extra\n" % hk("0.1.1"))
        code, so, a = idx()
        vl = read(verd_f).decode().splitlines()
        step("a damaged state", (code, pins_of(pins_f), a, all(len(x.split()) == 6 for x in vl)), (0, (["0.1.0", "0.1.1", "0.1.2", "0.1.3"], True), ["0.1.1"], True))
        # (i) at most 16 records asked; the verdicts at most 32 lines, the newest kept
        recs(*[("1.0.%d" % i, "1.0.%d" % i) for i in range(20)])
        code, so, a = idx()
        step("20 records", (code, pins_of(pins_f), last_of(last_f), sorted(a) if isinstance(a, list) else a),
             (0, (["0.1.0"], True), ("1.0.15", "refused", "no_target", "index"), sorted("1.0.%d" % i for i in range(16))))
        recs(*[("2.0.%d" % i, "2.0.%d" % i) for i in range(16)])
        code, so, a = idx()
        vl = [x.split()[0] for x in read(verd_f).decode().splitlines()]
        step("the verdicts' bound", (code, len(vl), all("2.0.%d" % i in vl for i in range(16))), (0, 32, True))
        # (i2) one second's ties (P129's run: a whole-line tie-break dropped the newest line): 32 lines of one second,
        # then two versions asked in that same second; both kept, the two oldest lines gone
        put(os.path.join(t, "date-fixed"), "1765000000\n")
        put(verd_f, "".join("9.0.%d %s ok - index 1765000000\n" % (i, hk("9.0.%d" % i)) for i in range(32)))
        recs(("0.1.0", "0.1.0"), ("0.1.1", "0.1.1"))
        code, so, a = idx()
        os.remove(os.path.join(t, "date-fixed"))
        vl = [x.split()[0] for x in read(verd_f).decode().splitlines()]
        step("one second's ties", (code, a, len(vl), vl[-2:], "9.0.0" in vl or "9.0.1" in vl, pins_of(pins_f)),
             (0, ["0.1.0", "0.1.1"], 32, ["0.1.0", "0.1.1"], False, (["0.1.0", "0.1.1"], True)))
        # (j) the gate's take-out (128.4): 0.1.1 allowed at the index, refused at the install (the file's sha256 is the
        # index's, as apt makes sure); the next index check keeps it out
        recs(("0.1.0", "0.1.0"), ("0.1.1", "0.1.1"))
        code, so, a = idx()
        f11 = os.path.join(t, "deepnile_0.1.1_amd64.deb")
        put(f11, b"0.1.1")
        put(os.path.join(t, "gate.txt"), "refused hash: the stand-in's words\n")
        gate_in = "VERSION 2\nAPT::Architecture=amd64\n\ndeepnile 0.1.0 < 0.1.1 %s\n" % f11
        r = subprocess.run(["sh", script, "deb"], env=env, input=gate_in, capture_output=True, text=True, timeout=200)
        gl = [ln for ln in read(verd_f).decode().splitlines() if ln.startswith("0.1.1 ")]
        step("the gate refuses", (code, pins_of(pins_f) is not None, r.returncode, "DeepNile: refused hash" in r.stderr, "keeps it out from now on" in r.stderr,
                                  pins_of(pins_f), last_of(last_f), [x.split()[1:5] for x in gl]),
             (0, True, 1, True, True, (["0.1.0"], True), ("0.1.1", "refused", "hash", "install"), [[hk("0.1.1"), "refused", "hash", "install"]]))
        code, so, a = idx()
        step("the next index check", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0"], True), ("0.1.1", "refused", "hash", "install"), 0))
        # (k) the gate with the engine unrunnable: cannot_ask no_engine at the install; the next index check asks again
        os.chmod(eng, 0o644)
        r = subprocess.run(["sh", script, "deb"], env=env, input=gate_in, capture_output=True, text=True, timeout=200)
        step("the gate, no engine", (r.returncode, "refused no_engine" in r.stderr, last_of(last_f)), (1, True, ("0.1.1", "cannot_ask", "no_engine", "install")))
        os.chmod(eng, 0o755)
        code, so, a = idx()
        step("the index check after it", (code, pins_of(pins_f), last_of(last_f), a), (0, (["0.1.0", "0.1.1"], True), None, ["0.1.1"]))
        # (l) the gate with no DeepNile package among the changes: nothing started, nothing written (SY-I3)
        n0, pb = len(calls()), read(pins_f)
        r = subprocess.run(["sh", script, "deb"], env=env, input="VERSION 2\n\nother 1.0 < 1.1 /tmp/other_1.1_all.deb\n",
                           capture_output=True, text=True, timeout=60)
        step("the gate, another package", (r.returncode, len(calls()) - n0, read(pins_f) == pb), (0, 0, True))
        # (m) the postinst's step: the installed version kept with the allowed ones; a record about a version no newer
        # than the installed one is gone, one about a newer version kept
        put(os.path.join(t, "installed.txt"), "0.1.1")
        put(last_f, "version 0.1.1\nverdict refused\nwhy hash\nwhere install\nat 2\n")
        r1 = subprocess.run(["sh", script, "pins"], env=env, capture_output=True, text=True, timeout=200)
        p1, l1 = pins_of(pins_f), last_of(last_f)
        put(last_f, "version 0.1.3\nverdict refused\nwhy hash\nwhere index\nat 3\n")
        r2 = subprocess.run(["sh", script, "pins"], env=env, capture_output=True, text=True, timeout=200)
        step("the pins step", (r1.returncode, p1, l1, r2.returncode, last_of(last_f)), (0, (["0.1.0", "0.1.1"], True), None, 0, ("0.1.3", "refused", "hash", "index")))
        ac = read(os.path.join(t, "apt-cache-calls.txt")).decode().splitlines()
        step("apt-cache asked with no cache file", sorted(set(ac)), ["-o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= show deepnile"])
    finally:
        shutil.rmtree(t, ignore_errors=True)
    report("SB7", not bad, "%d steps%s" % (len(out), ("; " + "; ".join(bad[:8])) if bad else ""))


# SB8's made dnf cache: createrepo_c's layout (repodata/repomd.xml naming the primary, each element on its own line)
SB8_PKG = """<package type="rpm">
  <name>%(name)s</name>
  <arch>x86_64</arch>
  <version epoch="0" ver="%(v)s" rel="1"/>
  <checksum type="sha256" pkgid="YES">%(h)s</checksum>
  <summary>x</summary>
  <description>x</description>
  <packager></packager>
  <url>https://deepnile.com</url>
  <time file="1" build="1"/>
  <size package="%(z)d" installed="9" archive="9"/>
  <location href="%(name)s-%(v)s-1.x86_64.rpm"/>
  <format>
    <rpm:license>x</rpm:license>
    <rpm:provides>
      <rpm:entry name="%(name)s" flags="EQ" epoch="0" ver="%(v)s" rel="1"/>
    </rpm:provides>
  </format>
</package>
"""
SB8_REPOMD = """<?xml version="1.0" encoding="UTF-8"?>
<repomd xmlns="http://linux.duke.edu/metadata/repo" xmlns:rpm="http://linux.duke.edu/metadata/rpm">
  <revision>1</revision>
  <data type="filelists">
    <checksum type="sha256">%(fh)s</checksum>
    <location href="repodata/%(fh)s-filelists.xml.gz"/>
    <size>1</size>
  </data>
  <data type="primary">
    <checksum type="sha256">%(ph)s</checksum>
    <open-checksum type="sha256">%(ph)s</open-checksum>
    <location href="repodata/%(ph)s-primary.%(ext)s"/>
    <timestamp>1</timestamp>
    <size>%(n)d</size>
  </data>
</repomd>
"""


def sb8():
    """131 (round P133; Fedora, a user): the rpm index check's logic, the keep-out file, the gate's refusal adding to it
    and the %post step. pkgcheck.sh runs as SB7's copy (the case's folders for the root paths, the root check passed),
    with stubs first on PATH for rpm (the installed version), setpriv and logger, and SB7's stand-in engine; dnf's
    cache folders are made by the case in createrepo_c's layout (gzip and zstd primaries): no root, no network"""
    as_root(False)
    need("flock", "timeout", "sha256sum", "paste", "gzip", "zstd")
    bad, out = [], {}
    t = tempdir("dn-sb8-")
    try:
        root, stub, cache = os.path.join(t, "root"), os.path.join(t, "stub"), os.path.join(t, "cache")
        src0 = read(os.path.join(LIN, "pkgcheck.sh")).decode()
        src = src0
        for a in ("/opt/deepnile", "/etc/deepnile/pkgcheck-test", "/var/lib/deepnile", "/etc/dnf/repos.override.d/"):
            src = src.replace(a, root + a)
        rootcheck = 'as_root() { [ "$(id -u)" = 0 ]; }'
        if src.count(rootcheck) != 1:
            raise RuntimeError("pkgcheck.sh's root check is not the one SB8 passes")
        script, script_user = os.path.join(t, "pkgcheck.sh"), os.path.join(t, "pkgcheck-user.sh")
        put(script, src.replace(rootcheck, "as_root() { true; }"), 0o755)
        put(script_user, src, 0o755)
        ko = os.path.join(root, "etc", "dnf", "repos.override.d")
        os.makedirs(ko)
        ko_f = os.path.join(ko, "90-deepnile.repo")
        state = os.path.join(root, "var", "lib", "deepnile", "pkgcheck")
        last_f, verd_f = os.path.join(state, "last"), os.path.join(state, "verdicts")
        put(os.path.join(root, "etc", "deepnile", "pkgcheck-test"), "--test --data /nonexistent/dn-sb8\n")
        put(os.path.join(stub, "rpm"), '#!/bin/sh\necho "$*" >> "%s/rpm-calls.txt"\n[ -f "%s/installed.txt" ] || { echo "package deepnile is not installed"; exit 1; }\ncat "%s/installed.txt"\n' % (t, t, t), 0o755)
        put(os.path.join(stub, "setpriv"), '#!/bin/sh\nwhile [ $# -gt 0 ]; do case "$1" in --*) shift ;; *) break ;; esac; done\nexec "$@"\n', 0o755)
        put(os.path.join(stub, "logger"), '#!/bin/sh\necho "$*" >> "%s/log.txt"\n' % t, 0o755)
        eng = os.path.join(root, "opt", "deepnile", "dn-engine")
        put(eng, SB7_ENGINE.replace("@T@", t), 0o755)
        env = dict(os.environ, PATH=stub + ":" + os.environ.get("PATH", ""), LC_ALL="C")
        H = {}

        def hk(k):
            if k not in H:
                H[k] = hashlib.sha256(k.encode()).hexdigest()
            return H[k]

        def mkcache(folders, comp="gz"):
            """folders: {name: [(package name, version, hash key)]}; the cache made anew"""
            shutil.rmtree(cache, ignore_errors=True)
            for name, rows in folders.items():
                rd = os.path.join(cache, name, "repodata")
                os.makedirs(rd)
                xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<metadata xmlns="http://linux.duke.edu/metadata/common" '
                       'xmlns:rpm="http://linux.duke.edu/metadata/rpm" packages="%d">\n' % len(rows)
                       + "".join(SB8_PKG % {"name": n, "v": v, "h": hk(k), "z": 4096} for n, v, k in rows) + "</metadata>\n").encode()
                ph = hashlib.sha256(xml).hexdigest()
                if comp == "gz":
                    data, ext = gzip.compress(xml), "xml.gz"
                else:
                    r0 = subprocess.run(["zstd", "-q", "-c"], input=xml, capture_output=True, timeout=60)
                    data, ext = r0.stdout, "xml.zst"
                put(os.path.join(rd, "%s-primary.%s" % (ph, ext)), data)
                put(os.path.join(rd, "repomd.xml"), SB8_REPOMD % {"fh": hk("filelists"), "ph": ph, "ext": ext, "n": len(data)})

        answers = []

        def answer(v, k, line):
            answers.append("%s %s %s\n" % (v, hk(k), line))
            put(os.path.join(t, "answers.txt"), "".join(answers))

        def calls():
            p = os.path.join(t, "engine-calls.txt")
            return read(p).decode().splitlines() if os.path.exists(p) else []

        def asked(before):
            new = calls()[before:]
            if len(new) != 1:
                return len(new)
            w0 = new[0].split()
            if w0[w0.index("--kind") + 1] != "rpm":
                return "not --kind rpm: " + new[0][:80]
            lst = w0[w0.index("--verify-index") + 1] if "--verify-index" in w0 else ""
            return [p.split(":")[0] for p in lst.split(",") if p]

        def idx(sc=None, c=None):
            n0 = len(calls())
            r = subprocess.run(["sh", sc or script, "rpm-index", cache if c is None else c], env=env, capture_output=True, text=True, timeout=200)
            return r.returncode, r.stdout + r.stderr, asked(n0)

        def step(name, got, want):
            out[name] = got
            if got != want:
                bad.append("%s: %s, not %s" % (name, got, want))

        F1, F2 = "deepnile-0123456789abcdef", "deepnile-fedcba9876543210"
        put(os.path.join(t, "installed.txt"), "0.1.1")
        # (a) gzip: a vouched version allowed, no file; another package and a version that is not X.Y.Z never asked; a
        # folder of another repository (deepnile-beta) not read
        mkcache({F1: [("deepnile", "0.1.1", "0.1.1"), ("deepnile", "0.1.2", "0.1.2"), ("dn-sy-other", "9.9.9", "o"),
                      ("deepnile", "0.1.5~rc1", "rc")],
                 "deepnile-beta-0123456789abcdef": [("deepnile", "0.1.9", "0.1.9")]})
        answer("0.1.2", "0.1.2", "ok 0.1.2")
        code, so, a = idx()
        step("a vouched one", (code, so, keepout_of(ko_f), last_of(last_f), a), (0, "", None, None, ["0.1.1", "0.1.2"]))
        # (b) zstd: a refused one kept out, with its record; only the undecided version asked, with --kind rpm
        mkcache({F1: [("deepnile", "0.1.1", "0.1.1"), ("deepnile", "0.1.2", "0.1.2"), ("deepnile", "0.1.3", "0.1.3")]}, comp="zst")
        code, so, a = idx()
        mode = stat.S_IMODE(os.stat(ko_f).st_mode) if os.path.exists(ko_f) else None
        step("a refused one", (code, so, keepout_of(ko_f), oct(mode or 0), last_of(last_f), a),
             (0, "", (["0.1.3"], True), "0o644", ("0.1.3", "refused", "no_target", "index"), ["0.1.3"]))
        # (c) within 6 hours not asked again
        code, so, a = idx()
        step("within 6 hours", (code, keepout_of(ko_f), last_of(last_f), a), (0, (["0.1.3"], True), ("0.1.3", "refused", "no_target", "index"), 0))
        # (d) the installed version never kept out, even with a record refused (another sha256 for 0.1.1)
        mkcache({F1: [("deepnile", "0.1.1", "0.1.1b"), ("deepnile", "0.1.2", "0.1.2"), ("deepnile", "0.1.3", "0.1.3")]})
        answer("0.1.1", "0.1.1b", "refused 0.1.1 hash: the index's sha256 is not the signed one")
        code, so, a = idx()
        step("the installed one never", (code, keepout_of(ko_f), last_of(last_f), a), (0, (["0.1.3"], True), ("0.1.3", "refused", "no_target", "index"), ["0.1.1"]))
        # (e) one version in two cache folders with two sha256, both ok: kept out, the record refused other
        mkcache({F1: [("deepnile", "0.1.2", "0.1.2"), ("deepnile", "0.1.3", "0.1.3"), ("deepnile", "0.1.4", "0.1.4")],
                 F2: [("deepnile", "0.1.4", "0.1.4b")]})
        answer("0.1.4", "0.1.4", "ok 0.1.4")
        answer("0.1.4", "0.1.4b", "ok 0.1.4")
        code, so, a = idx()
        step("two records, both ok", (code, keepout_of(ko_f), last_of(last_f), a), (0, (["0.1.3", "0.1.4"], True), ("0.1.4", "refused", "other", "index"), ["0.1.4", "0.1.4"]))
        # (f) no cache: nothing asked, the file as it was, no record
        code, so, a = idx(c=os.path.join(t, "no-cache"))
        step("no cache", (code, so, keepout_of(ko_f), last_of(last_f), a), (0, "", (["0.1.3", "0.1.4"], True), None, 0))
        # (g) a version kept out but no longer offered stays while newer than the installed one; once vouched, out
        mkcache({F1: [("deepnile", "0.1.3", "0.1.3")]})
        code, so, a = idx()
        step("no longer offered, newer", (code, keepout_of(ko_f), a), (0, (["0.1.3", "0.1.4"], True), 0))
        age_verdict(verd_f, "0.1.3")
        answer("0.1.3", "0.1.3", "ok 0.1.3")
        put(os.path.join(t, "installed.txt"), "0.1.4")
        code, so, a = idx()
        step("every version allowed: the file removed", (code, keepout_of(ko_f), os.path.exists(ko_f + ".new~"), last_of(last_f), a), (0, None, False, None, ["0.1.3"]))
        put(os.path.join(t, "installed.txt"), "0.1.1")
        # (h) the gate's refusal (131.2) adds its version, with the .deb's words and the error line for dnf
        mkcache({F1: [("deepnile", "0.1.2", "0.1.2"), ("deepnile", "0.1.5", "0.1.5")]})
        answer("0.1.5", "0.1.5", "ok 0.1.5")
        code, so, a = idx()
        k0 = keepout_of(ko_f)
        f15 = os.path.join(t, "deepnile-0.1.5-1.x86_64.rpm")
        put(f15, b"0.1.5")
        put(os.path.join(t, "gate.txt"), "refused hash: the stand-in's words\n")
        r = subprocess.run(["sh", script, "rpm", "0.1.5", "deepnile", f15, cache], env=env, capture_output=True, text=True, timeout=200)
        err = [ln for ln in r.stdout.splitlines() if ln.startswith("error=")]
        words = "DeepNile keeps it out from now on: install your updates again and the others go through."
        step("the gate refuses", (code, k0, r.returncode, len(err), bool(err) and err[0].startswith("error=DeepNile: refused hash") and err[0].endswith(words),
                                  words in r.stderr, "--exclude" in r.stdout + r.stderr, keepout_of(ko_f) and keepout_of(ko_f)[0], last_of(last_f)),
             (0, None, 1, 1, True, True, False, ["0.1.5"], ("0.1.5", "refused", "hash", "install")))
        code, so, a = idx()
        step("the next index check", (code, keepout_of(ko_f), last_of(last_f), a), (0, (["0.1.5"], True), ("0.1.5", "refused", "hash", "install"), 0))
        # (i) %post (131.4): only the versions newer than the one installed stay; an older record goes
        put(ko_f, "# x\n# y\n[deepnile]\nexcludepkgs=deepnile-0.1.2-*,deepnile-0.1.5-*,deepnile-0.1.7-*\n")
        r1 = subprocess.run(["sh", script, "rpm-post", "0.1.5"], env=env, capture_output=True, text=True, timeout=200)
        k1, l1 = keepout_of(ko_f), last_of(last_f)
        r2 = subprocess.run(["sh", script, "rpm-post", "0.1.7"], env=env, capture_output=True, text=True, timeout=200)
        step("the %post step", (r1.returncode, k1, l1, r2.returncode, keepout_of(ko_f), last_of(last_f)),
             (0, (["0.1.7"], True), None, 0, None, None))
        # (j) not root: the index check ends at once, asking nothing and writing nothing
        mkcache({F1: [("deepnile", "0.1.8", "0.1.8")]})
        code, so, a = idx(sc=script_user)
        step("not root", (code, so, a, keepout_of(ko_f), last_of(last_f)), (0, "", 0, None, None))
        # (k) rpm asked only for the installed version, never with a database of its own
        rc = sorted(set(read(os.path.join(t, "rpm-calls.txt")).decode().splitlines()))
        step("rpm's questions", rc, ["-q --qf %{VERSION} deepnile"])
    finally:
        shutil.rmtree(t, ignore_errors=True)
    report("SB8", not bad, "%d steps%s" % (len(out), ("; " + "; ".join(bad[:8])) if bad else ""))


TESTS = {"SY1": sy1, "SY2": sy2, "SY3": sy3, "SY4": sy4, "SY5": sy5, "SY6": sy6, "SY7": sy7, "SY8": sy8, "SY9": sy9,
         "SY10": sy10, "SY11": sy11, "SY12": sy12, "SY13": sy13, "SY14": sy14, "SY15": sy15, "SY16": sy16, "SY17": sy17, "SY18": sy18,
         "LB2": lb2, "LB3": lb3, "SB6": sb6, "SY19": sy19, "SY20": sy20, "SY21": sy21, "SB7": sb7, "SB8": sb8, "SY22": sy22}

if __name__ == "__main__":
    print("engine: %s" % ENGINE)
    try:
        rc = run(TESTS, sys.argv)
    finally:
        if R:
            R.close()
    sys.exit(rc)
