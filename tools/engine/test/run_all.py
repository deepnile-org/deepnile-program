#!/usr/bin/env python3
"""The program's whole suite on one system, counted by each case's own line (docs/program-spec.md 101; plan 10.16; round
P100). The units, their cases, their limits and their timing cases are the closed list run_all_cases.json beside this
file (DN_RA_LIST names another: test_run_all.py's made-up one). Python 3.9 or newer (the Mac's own runs it).
  run_all.py plan --system windows|linux|macos
  run_all.py run --system S --out DIR [--engine EXE --shell EXE] [--only UNIT,UNIT]
  run_all.py report DIR [DIR ...]
windows runs here; linux runs from Windows through WSL's test distributions (tools/engine/test/run_all_wsl.sh); macos runs
on the Mac (mac-prog.sh's word "all"). Each unit's whole output goes to DIR/<system>/<unit>.log, the counts to
DIR/summary-<system>.json and .txt. A case passes only by its own PASS line; Y is the list's; a suite's own summary and
exit code must agree with its lines (`agree`) and it must leave no process (`clean`): each one more check of the unit.
Exit: 0 every check passed; 1 any failed (or the runner broke); 2 refused (the list against the tree, the arguments);
3 a binary missing or failing its selftest; 4 the lab's CPU lock not taken."""
import argparse
import datetime
import getpass
import glob
import hashlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
SYSTEMS = ("windows", "linux", "macos")
SHOWN = {"windows": "Windows", "linux": "Linux", "macos": "macOS"}
CASE = r"[A-Z][A-Z0-9]*[0-9][a-z]?"
E_LINE = re.compile(r"^((?:[a-z0-9]+-[a-z0-9]+:)?%s) (PASS|FAIL)(?::|\s*$)" % CASE)   # engtest's (and the syspkg unit's, its file's name first)
NOT_RUN = re.compile(r"^(%s) NOT RUN\b" % CASE)
C_LINE = re.compile(r"^(PASS|FAIL)  ")                                                # the check() suites'
SUM_E = re.compile(r"^== (\d+) of (\d+) (?:checks )?pass\b")
SUM_A = re.compile(r"^(?:ALL PASS|FAIL): (\d+) of (\d+)\s*$")                         # test_advance's
SY_TOTAL = re.compile(r"(\d+) PASS, (\d+) FAIL of (\d+) cases")                       # run_syspkg_linux.ps1's
LEFT = re.compile(r"dn-engine|dn-shell|dn-setup|DeepNile|fake_[a-z_]+\.py|Xvfb|tufclient|dnfetch|faketime|keycheck|ownercheck|histcheck|oscheck", re.I)
LIN_B = "/home/%s/dn-ra-build"            # the Linux engine's build, the install and the frame's folders (the run's own)
LIN_I = "/home/%s/dn-ra-install"
LIN_S = "/home/%s/dn-ra-shell"


class Refused(Exception):
    pass


def list_path():
    return os.environ.get("DN_RA_LIST") or os.path.join(HERE, "run_all_cases.json")


def load_list():
    with open(list_path(), encoding="utf-8") as f:
        return json.load(f)


def static_cases(path):
    """the case names a suite's source names: its TESTS keys and assignments, its report("X")/check("X") calls, its
    shell case_ X lines (RA-I1's reading; check()-style suites name none)"""
    try:
        s = open(path, encoding="utf-8").read()
    except OSError:
        return set()
    out = set()
    m = re.search(r"^TESTS\s*=\s*\{(.*?)\}", s, re.S | re.M)
    if m:
        out |= set(re.findall(r"[\"'](%s)[\"']\s*:" % CASE, m.group(1)))
    out |= set(re.findall(r"TESTS\[[\"'](%s)[\"']\]\s*=" % CASE, s))
    out |= set(re.findall(r"\b(?:report|check)\(\s*[\"'](%s)[\"']" % CASE, s))
    out |= set(re.findall(r"^\s*case_ (%s) " % CASE, s, re.M))
    return out


def closed_problems(L, system=None):
    """RA-I1: every suite file of the tree is a unit's or named as not automatic; every unit's file of the system run (or
    planned) is there (a system's package, the Mac's, holds its own suites only: another system's missing file is not
    this run's); every case a suite's source names is listed (run, excluded or said not run) on each system that runs it"""
    probs, named = [], set(L.get("not_automatic_files", {}))
    for s in SYSTEMS:
        for u in L["systems"].get(s, {}).get("units", []):
            named.add(u["file"])
            if (system is None or s == system) and not os.path.exists(os.path.join(ROOT, u["file"])):
                probs.append("%s %s: its file %s is not there" % (s, u["id"], u["file"]))
    for d in L["suite_dirs"]:
        for f in sorted(glob.glob(os.path.join(ROOT, d, "test_*.py")) + glob.glob(os.path.join(ROOT, d, "test_*.sh"))):
            rel = os.path.relpath(f, ROOT).replace("\\", "/")
            if rel not in named:
                probs.append("%s is in no unit and not named as not automatic (the list is behind the tree)" % rel)
    for s in SYSTEMS:
        cover = {}
        for u in L["systems"].get(s, {}).get("units", []):
            if "cases" not in u:   # a check() suite's lines carry no case name to list (counted by their number)
                continue
            c = cover.setdefault(u["file"], set())
            c |= {x.split(":")[-1] for x in u.get("cases", [])} | set(u.get("excluded", {})) | set(u.get("not_run", []))
        for f, c in cover.items():
            miss = sorted(static_cases(os.path.join(ROOT, f)) - c)
            if miss:
                probs.append("%s: %s names %s, which the list neither runs nor excludes" % (s, f, ", ".join(miss)))
    return probs


def parse(text):
    """a suite's output read: its case lines (a FAIL sticks), its check lines, its NOT RUN lines, its summary"""
    cases, checks, notrun, summary = {}, [], [], None
    for line in text.splitlines():
        line = line.lstrip("﻿").rstrip("\r")
        m = E_LINE.match(line)
        if m:
            if cases.get(m.group(1)) != "FAIL":
                cases[m.group(1)] = m.group(2)
            continue
        m = NOT_RUN.match(line)
        if m:
            notrun.append(m.group(1))
            continue
        m = C_LINE.match(line)
        if m:
            checks.append(m.group(1))
            continue
        m = SUM_E.match(line) or SUM_A.match(line)
        if m:
            summary = (int(m.group(1)), int(m.group(2)))
    return cases, checks, notrun, summary


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def count(u, text, code, timed, summary=None, total_word=None):
    """one unit's result from its output: X and Y, each failure with why (101.2)"""
    cases, checks, notrun, own = parse(text)
    summary = summary if summary is not None else own
    fails, x = [], 0
    if "cases" in u:
        want = u["cases"]
        for c in want:
            v = cases.get(c)
            if v == "PASS":
                x += 1
            else:
                fails.append((c, "FAIL" if v == "FAIL" else "not run" + (" (the unit's time limit, %d s)" % u["limit"] if timed else "")))
        for c in cases:
            if c not in want:
                fails.append((c, "a case the list does not name (%s): the list is behind the suite" % cases[c]))
        expect_nr = set(u.get("not_run", []))
        for c in notrun:
            if c not in expect_nr:
                fails.append((c, "said NOT RUN, which the list does not expect"))
        for c in sorted(expect_nr - set(notrun)):
            fails.append((c, "the list expects the suite to say NOT RUN; it did not"))
        lines_ok, lines_n = sum(1 for v in cases.values() if v == "PASS"), len(cases)
        y = len(want) + sum(1 for c in cases if c not in want) + sum(1 for c in notrun if c not in expect_nr) + len(expect_nr - set(notrun))
    else:
        want_n, p = u["checks"], checks.count("PASS")
        lines_ok, lines_n = p, len(checks)
        y = want_n
        if len(checks) <= want_n:
            x = p
            fails += [("check", "FAIL")] * (len(checks) - p)
            if len(checks) < want_n:
                fails.append(("checks", "%d of the list's %d checks not run%s" % (want_n - len(checks), want_n, " (the time limit)" if timed else "")))
        else:
            x, y = min(p, want_n), want_n + 1
            fails += [("check", "FAIL")] * (len(checks) - p)
            fails.append(("checks", "the suite printed %d checks, the list says %d: the list is behind the suite" % (len(checks), want_n)))
        expect_nr = set(u.get("not_run", []))
        for c in notrun:
            if c not in expect_nr:
                fails.append((c, "said NOT RUN, which the list does not expect"))
                y += 1
        for c in sorted(expect_nr - set(notrun)):
            fails.append((c, "the list expects the suite to say NOT RUN; it did not"))
            y += 1
    # agree (RA-I3): the suite's own summary and exit code against its lines
    why = []
    if summary is None:
        why.append("no summary line")
    elif summary != (lines_ok, lines_n):
        why.append("its summary says %d of %d, its lines %d of %d" % (summary[0], summary[1], lines_ok, lines_n))
    if total_word is not None and total_word != len(u.get("cases", [])):
        why.append("its runner counts %d cases, the list %d" % (total_word, len(u.get("cases", []))))
    if timed:
        why.append("ended at its limit (%d s)" % u["limit"])
    elif (code == 0) != (lines_n > 0 and lines_ok == lines_n):
        why.append("its exit code %s with %d of %d lines passing" % (code, lines_ok, lines_n))
    y += 1
    if why:
        fails.append(("agree", "; ".join(why)))
    else:
        x += 1
    return {"x": x, "y": y, "fails": fails, "exit": code, "timed_out": timed, "summary": summary}


# ---- running a process, ending it, the processes left ----

def kill_tree(p):
    if WIN:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass


def run_proc(cmd, cwd, env, log, limit):
    """(exit code, ended at its limit) with the whole output in log"""
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "wb") as out:
        try:
            p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 start_new_session=not WIN)
        except OSError as ex:
            out.write(("run_all: could not start %s: %s\n" % (cmd[0], ex)).encode())
            return 127, False
        try:
            return p.wait(timeout=limit), False
        except subprocess.TimeoutExpired:
            kill_tree(p)
            try:
                p.wait(timeout=60)
            except subprocess.TimeoutExpired:
                pass
            out.write(("\nrun_all: ended at the unit's limit, %d s\n" % limit).encode())
            return None, True


def to_wsl(path):
    p = os.path.abspath(path).replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", p):
        return "/mnt/%s%s" % (p[0].lower(), p[2:])
    raise Refused("%s has no WSL path (a drive letter's folder is needed)" % path)


class Ctx:
    def __init__(self, system, out, L, engine=None, shell=None):
        self.system, self.out, self.L, self.engine, self.shell = system, out, L, engine, shell
        self.sdir = os.path.join(out, system)
        lin = L["systems"].get("linux", {})
        self.native = system == "linux" and not WIN   # a Linux machine's own run: its distribution, as its own user (101.6a)
        self.dist = {"main": "local"} if self.native else lin.get("distributions", {"main": "Ubuntu-24.04"})
        self.user = getpass.getuser() if self.native else lin.get("user", "dn")
        # the run's own Linux folders; a made-up list's run (test_run_all.py, maybe inside a real run) gets its own in /tmp,
        # so it never removes the real run's build
        made = "/tmp/dn-ra-made-%d-%%s" % os.getpid() if os.environ.get("DN_RA_LIST") else None
        self.lb, self.li, self.ls = (made % "build", made % "install", made % "shell") if made else \
            (LIN_B % self.user, LIN_I % self.user, LIN_S % self.user)
        self.venv_py = os.path.join(ROOT, "tools", "release", ".venv", "Scripts", "python.exe") if WIN else None
        self.mac_py = os.path.expanduser("~/lab/py-3.11.18/bin/python3") if MAC else None
        self.built = True

    # the processes a suite can leave (101.2's clean), by pid: those of this run's kind only
    def procs(self):
        if self.system == "windows":
            ps = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-CimInstance Win32_Process | ForEach-Object "
                  "{ \"$($_.ProcessId)`t$($_.Name)`t$($_.CommandLine)\" }")
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, timeout=120)
            tmp = os.environ.get("TEMP", "").lower()
            out = {}
            for line in r.stdout.decode("utf-8", "replace").splitlines():
                parts = line.split("\t", 2)
                if len(parts) < 3 or not parts[0].strip().isdigit() or int(parts[0]) == os.getpid():
                    continue
                name, cmd = parts[1], parts[2]
                low = cmd.lower()
                if LEFT.search(name + " " + cmd) and ("--test" in low or (tmp and tmp in low) or ROOT.lower() in low or "fake_" in low):
                    out[int(parts[0])] = (name + " " + cmd)[:300]
            return out
        if self.system == "linux":
            out = {}
            for d in sorted(set(self.dists_used)):
                r = subprocess.run(self.cmd_l(d, "root", ["procs"]), capture_output=True, timeout=120)
                for line in r.stdout.decode("utf-8", "replace").splitlines():
                    w = line.split(None, 2)
                    if len(w) == 3 and w[0].isdigit():
                        out[(d, int(w[0]))] = ("%s %s: %s" % (d, w[1], w[2]))[:300]
            return out
        r = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, timeout=60)
        out = {}
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            w = line.strip().split(None, 1)
            if len(w) == 2 and w[0].isdigit() and int(w[0]) != os.getpid() and LEFT.search(w[1]) and \
                    ("--test" in w[1] or "/tmp/" in w[1] or "/var/folders/" in w[1] or ROOT in w[1]):
                out[int(w[0])] = w[1][:300]
        return out

    def end(self, left):
        for k in left:
            if self.system == "windows":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(k)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif self.system == "linux":
                subprocess.run(self.cmd_l(k[0], "root", ["kill", k[1]]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            else:
                try:
                    os.kill(k, signal.SIGKILL)
                except OSError:
                    pass

    dists_used = ()

    # ---- one execution of a unit (all its cases, or the cases given) ----
    def execute(self, u, log, cases=None):
        """(exit code, ended at its limit, output text, a summary given by the runner or None, the runner's count or None)"""
        args = list(cases) if cases else list(u.get("args", []))
        lim = int(u["limit"])
        how = u["how"]
        if self.system == "windows":
            py = self.venv_py if u.get("py") == "venv" and os.path.exists(self.venv_py) else (sys.executable if not self.venv_py else _plain_py())
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            if self.engine:
                env["DN_ENGINE"] = self.engine
            if self.shell:
                env["DN_SHELL"] = self.shell
            env.update(u.get("env", {}))
            f = os.path.join(ROOT, u["file"])
            code, timed = run_proc([py, os.path.basename(f)] + args, os.path.dirname(f), env, log, lim)
            return code, timed, read(log), None, None
        if self.system == "linux":
            return self.execute_linux(u, log, args, lim, how)
        return self.execute_mac(u, log, args, lim, how)

    def cmd_l(self, dist, user, words):
        """run_all_wsl.sh WORD...: through wsl.exe --exec from Windows (no shell between), or here on a Linux machine"""
        sh = os.path.join(HERE, "run_all_wsl.sh")
        if self.native:
            return ["bash", sh] + [str(w) for w in words]
        return ["wsl.exe", "-d", dist, "-u", user, "--exec", "bash", to_wsl(sh)] + [str(w) for w in words]

    def lpath(self, p):
        return p if self.native else to_wsl(p)

    def wsl(self, dist, user, words, log, lim):
        env = dict(os.environ, WSL_UTF8="1")
        return run_proc(self.cmd_l(dist, user, words), ROOT, env, log + ".wsl.txt", lim + 120)

    def execute_linux(self, u, log, args, lim, how):
        d, usr = self.dist["main"], self.user
        b, dest = self.lb, self.lpath(log)
        if how == "build":
            code, timed = self.wsl(d, usr, ["build", lim, dest, b], log, lim)
        elif how == "engine":
            word = u["suite"] + (":" + ",".join(args) if args else "")
            code, timed = self.wsl(d, usr, ["engine", lim, dest, b, u.get("keys", "file"), word], log, lim)
        elif how == "py":
            env = ["%s=%s" % kv for kv in sorted(u.get("env", {}).items())]
            code, timed = self.wsl(d, usr, ["py", lim, dest, b, u.get("py", "plain")] + env + [u["file"]] + args, log, lim)
        elif how == "install":
            code, timed = self.wsl(d, usr, ["install", lim, dest, self.li] + args, log, lim)
        elif how == "shell":   # its env words first (program-spec 123: DN_SUITE=models runs the models suite in the room)
            env = ["%s=%s" % kv for kv in sorted(u.get("env", {}).items())]
            code, timed = self.wsl(d, usr, ["shell", lim, dest, b, self.ls] + env + args, log, lim)
        elif how == "syspkg":
            if self.native:
                raise Refused("the system packages' unit runs from Windows (WSL's three distributions, and root)")
            o = os.path.join(self.sdir, u["id"])
            if os.path.exists(o):
                os.rename(o, o + ".before-" + datetime.datetime.now().strftime("%H%M%S"))
            ps1 = os.path.join(ROOT, "tools", "installer", "test", "run_syspkg_linux.ps1")
            code, timed = run_proc(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1, "-Out", o], ROOT,
                                   dict(os.environ), log, lim)
            text, own = [], read(log)
            for f in sorted(glob.glob(os.path.join(o, "*-*.txt"))):
                stem = os.path.splitext(os.path.basename(f))[0]
                for line in read(f).splitlines():
                    line = line.lstrip("﻿")
                    text.append(stem + ":" + line if re.match(r"^%s (PASS|FAIL)" % CASE, line) else "  " + line)
            m = SY_TOTAL.search(own)
            summ = (int(m.group(1)), int(m.group(1)) + int(m.group(2))) if m else None
            return code, timed, "\n".join(text), summ, (int(m.group(3)) if m else None)
        else:
            raise Refused("%s: a unit run as %r has no runner on Linux" % (u["id"], how))
        if code in (124, 137):   # run_all_wsl.sh's own limit inside Linux ended it (timeout: 124, its KILL 10 s later: 137)
            code, timed = None, True
        return code, timed, read(log), None, None

    def execute_mac(self, u, log, args, lim, how):
        out = os.path.join(ROOT, "out")
        prog = os.path.join(ROOT, "tools", "app", "test", "mac-prog.sh")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        if how == "build":
            code, timed = run_proc(["bash", prog, "build"], ROOT, env, log, lim)
            return code, timed, read(log), None, None
        if how == "engine":
            home = os.path.join(out, "home-ra")
            for sub in ("Library/LaunchAgents", "Library/Application Support"):
                os.makedirs(os.path.join(home, sub), exist_ok=True)
            if self.mac_py and os.path.exists(self.mac_py):
                env["DN_MAC_PY"] = self.mac_py
            env.update(HOME=home, DN_NO_BUILD="1")
            word = u["suite"] + (":" + ",".join(args) if args else "")
            name = u["suite"] + ("-" + "-".join(args) if args else "")
            eng = os.path.join(out, "engine")
            try:
                os.remove(os.path.join(eng, name + ".log"))
            except OSError:
                pass
            code, timed = run_proc(["bash", os.path.join(HERE, "run_mac.sh"), eng, word], ROOT, env, log + ".runner.txt", lim)
            return code, timed, read(os.path.join(eng, name + ".log")), None, None
        if how == "install":
            code, timed = run_proc(["bash", prog, "install"] + [a.lower() for a in args], ROOT, env, log + ".runner.txt", lim)
            m = re.search(r"^== install: exit (\d+)", read(log + ".runner.txt"), re.M)
            return (int(m.group(1)) if m else code), timed, read(os.path.join(out, "inst", "install.log")), None, None
        if how == "py":
            eng = os.path.join(out, "engine")
            env.update(DN_ENGINE=os.path.join(eng, "dn-engine"), DN_TOOLS=eng, DN_FETCH_EXE=os.path.join(eng, "dnfetch"),
                       DN_TUFCLIENT=os.path.join(eng, "tufclient"), DN_TEST_KEYS="file")
            if u.get("py") == "venv":
                py = self.mac_py if self.mac_py and os.path.exists(self.mac_py) else sys.executable
                env["PYTHONPATH"] = os.path.join(ROOT, "tools", "release", ".venv", "Lib", "site-packages")
            else:
                py = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable
            env.update(u.get("env", {}))
            f = os.path.join(ROOT, u["file"])
            cmd = (["bash"] if f.endswith(".sh") else [py]) + [os.path.basename(f)] + args
            code, timed = run_proc(cmd, os.path.dirname(f), env, log, lim)
            return code, timed, read(log), None, None
        raise Refused("%s: a unit run as %r has no runner on the Mac" % (u["id"], how))


def _plain_py():
    for name in ("python.exe", "python3.exe"):
        for d in os.environ.get("PATH", "").split(os.pathsep):
            p = os.path.join(d, name)
            if os.path.isfile(p) and "windowsapps" not in p.lower() and ".venv" not in p.lower():
                return p
    return sys.executable


# ---- a unit, with its ten passes and its clean check ----

def run_unit(ctx, u):
    t0 = time.time()
    log = os.path.join(ctx.sdir, u["id"] + ".log")
    if u["how"] == "build":
        code, timed, text, _, _ = ctx.execute(u, log)
        ok = code == 0 and not timed
        ctx.built = ok
        return {"id": u["id"], "x": int(ok), "y": 1, "fails": [] if ok else [("build", "exit %s%s" % (code, ", ended at its limit" if timed else ""))],
                "seconds": round(time.time() - t0), "log": os.path.relpath(log, ctx.out)}
    if not ctx.built:
        n = len(u.get("cases", [])) or u.get("checks", 0)
        return {"id": u["id"], "x": 0, "y": n + 2, "fails": [("unit", "not run: the build failed (%d cases)" % n), ("agree", "not run"), ("clean", "not run")],
                "seconds": 0, "log": None}
    before = ctx.procs()
    code, timed, text, summ, word = ctx.execute(u, log)
    r = count(u, text, code, timed, summ, word)
    left = {k: v for k, v in ctx.procs().items() if k not in before}
    ten = {}
    for c in u.get("ten", {}):
        k = 1 if c in u.get("cases", []) and parse(text)[0].get(c) == "PASS" else 0
        for i in range(2, 11):
            lg = os.path.join(ctx.sdir, "%s.%s.%d.log" % (u["id"], c, i))
            b2 = ctx.procs()
            _, t2, tx2, _, _ = ctx.execute(u, lg, [c])
            k += 1 if parse(tx2)[0].get(c) == "PASS" and not t2 else 0
            left.update({kk: v for kk, v in ctx.procs().items() if kk not in b2})
        ten[c] = k
        if k < 10:
            if all(f[0] != c for f in r["fails"]):
                r["x"] -= 1
            r["fails"] = [f for f in r["fails"] if f[0] != c] + [(c, "%d of 10 passes (a timing case: ten of ten count)" % k)]
    r["y"] += 1
    if left:
        ctx.end(left)
        r["fails"].append(("clean", "left running, ended by the runner: " + " | ".join(sorted(left.values()))[:1500]))
    else:
        r["x"] += 1
    r.update({"id": u["id"], "ten": ten, "left": sorted(left.values()), "seconds": round(time.time() - t0), "log": os.path.relpath(log, ctx.out)})
    return r


# ---- what was tested (RA-I7) ----

def tree_facts():
    if os.environ.get("DN_RA_LIST"):   # a made-up list's run tests the runner on made-up suites, not this tree
        return {"commit": "none (a made-up list: DN_RA_LIST)", "changed": []}
    if os.path.isdir(os.path.join(ROOT, ".git")):
        g = lambda *a: subprocess.run(["git", "-C", ROOT] + list(a), capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
        changed = [l[3:] for l in g("status", "--porcelain", "--untracked-files=no").splitlines() if l.strip()]
        return {"commit": g("rev-parse", "HEAD").strip(), "changed": changed}
    c = read(os.path.join(ROOT, "COMMIT")).strip()
    return {"commit": re.sub(r"[^0-9a-f]", "", c)[:40] or "unknown", "changed": ["(no git here: the package of that commit)"]}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def windows_binaries(ctx, needs):
    """101.3: the engine's selftest and the frame's name and SHA-256; a problem: (exit 3, the line)"""
    facts = {}
    if "engine" in needs:
        if not ctx.engine or not os.path.isfile(ctx.engine):
            return None, "no engine at %s (--engine)" % ctx.engine
        r = subprocess.run([ctx.engine, "--selftest"], capture_output=True, timeout=300)
        lines = r.stdout.decode("utf-8", "replace").splitlines()
        bad = [l for l in lines if l.startswith("FAIL")]
        facts["engine"] = {"path": ctx.engine, "version": (lines or [""])[0], "selftest_exit": r.returncode, "fail_lines": len(bad), "sha256": sha256(ctx.engine)}
        if r.returncode != 0 or bad or not lines:
            return None, "the engine's selftest: exit %d, %d FAIL lines (%s)" % (r.returncode, len(bad), "; ".join(bad[:3]))
    if "shell" in needs:
        if not ctx.shell or not os.path.isfile(ctx.shell):
            return None, "no frame at %s (--shell)" % ctx.shell
        facts["shell"] = {"path": ctx.shell, "sha256": sha256(ctx.shell)}
    return facts, None


def write_summary(ctx, head, results, done):
    tot_x, tot_y = sum(r["x"] for r in results), sum(r["y"] for r in results)
    s = dict(head, units=results, x=tot_x, y=tot_y, ended=datetime.datetime.now().isoformat(timespec="seconds") if done else None, done=done)
    tmp = os.path.join(ctx.out, "summary-%s.json.part" % ctx.system)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1, ensure_ascii=False)
    os.replace(tmp, os.path.join(ctx.out, "summary-%s.json" % ctx.system))
    lines = ["%s%s: commit %s%s" % (SHOWN[ctx.system], " (PARTIAL: %s)" % ",".join(head["only"]) if head.get("only") else "", head["tree"]["commit"][:12],
                                     "; the tree had changes: " + ", ".join(head["tree"]["changed"][:20]) if head["tree"]["changed"] else "")]
    for r in results:
        lines.append("%-18s %d of %d%s" % (r["id"], r["x"], r["y"], ("  " + "; ".join("%s: %s" % f for f in r["fails"]))[:900] if r["fails"] else ""))
    lines.append("%s: %d of %d%s" % (SHOWN[ctx.system], tot_x, tot_y, "" if done else " (so far: the run has not ended)"))
    with open(os.path.join(ctx.out, "summary-%s.txt" % ctx.system), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return tot_x, tot_y


def lock(take, who):
    q = os.path.join(ROOT, "lib", "cpulock.py")
    if os.environ.get("DN_RA_LIST") or not os.path.exists(q) or not WIN:
        return True
    r = subprocess.run([sys.executable, q, "take" if take else "give", who] + (["21600"] if take else []))
    return r.returncode == 0


def cmd_run(a):
    L = load_list()
    probs = closed_problems(L, a.system)
    if probs:
        print("REFUSED: the list against the tree (RA-I1):\n  " + "\n  ".join(probs))
        return 2
    S = L["systems"].get(a.system)
    if not S:
        print("REFUSED: the list has no system %s" % a.system)
        return 2
    here = {"windows": WIN, "linux": WIN or sys.platform.startswith("linux"), "macos": MAC}[a.system]
    if not here:
        print("REFUSED: %s runs %s" % (a.system, {"windows": "on Windows", "macos": "on the Mac",
                                                 "linux": "on Windows (through WSL) or on a Linux machine"}[a.system]))
        return 2
    units = S["units"]
    only = [x for x in (a.only or "").split(",") if x]
    if only:
        unknown = [x for x in only if x not in {u["id"] for u in units}]
        if unknown:
            print("REFUSED: no unit %s on %s" % (", ".join(unknown), a.system))
            return 2
        units = [u for u in units if u["id"] in only or u["how"] == "build"]
    out = os.path.abspath(a.out)
    os.makedirs(os.path.join(out, a.system), exist_ok=True)
    ctx = Ctx(a.system, out, L, os.path.abspath(a.engine) if a.engine else None, os.path.abspath(a.shell) if a.shell else None)
    head = {"system": a.system, "list": os.path.relpath(list_path(), ROOT).replace("\\", "/"), "only": only, "partial": bool(only),
            "started": datetime.datetime.now().isoformat(timespec="seconds"), "tree": tree_facts(), "python": sys.version.split()[0],
            "platform": platform.platform(), "by_hand": [b for b in L.get("by_hand", []) if b["system"] in (a.system, "all")]}
    if a.system == "windows":
        facts, why = windows_binaries(ctx, S.get("needs", []))
        if why:
            print("NOT RUN: " + why)
            return 3
        head["binaries"] = facts
    if a.system == "linux":
        ctx.dists_used = [ctx.dist["main"]] + ([ctx.dist.get("fedora"), ctx.dist.get("arch")] if any(u["how"] == "syspkg" for u in units) else [])
        ctx.dists_used = [d for d in ctx.dists_used if d]
    who = "program P100 run_all %s%s" % (a.system, " (partial)" if only else "")
    if not lock(True, who):
        print("NOT RUN: the lab's CPU lock was not taken")
        return 4
    results = []
    try:
        if a.system == "linux":
            subprocess.run(ctx.cmd_l(ctx.dist["main"], ctx.user, ["clean", ctx.lb, ctx.li, ctx.ls]), timeout=300)
        for u in units:
            print("%s %s ..." % (datetime.datetime.now().strftime("%H:%M:%S"), u["id"]), flush=True)
            try:
                r = run_unit(ctx, u)
            except Refused as ex:
                r = {"id": u["id"], "x": 0, "y": (len(u.get("cases", [])) or u.get("checks", 0)) + 2, "fails": [("unit", "not run: %s" % ex)], "seconds": 0, "log": None}
            results.append(r)
            print("   %d of %d%s" % (r["x"], r["y"], ("  " + "; ".join("%s: %s" % f for f in r["fails"]))[:600] if r["fails"] else ""), flush=True)
            if a.system == "linux" and u["how"] == "build":
                st = read(os.path.join(ctx.sdir, u["id"] + ".log.selftest.txt")).splitlines()
                head["engine_selftest"] = "; ".join([l for l in st if l.startswith("PRETTY_NAME=")][:1] + [l for l in st if l.startswith("dn-engine")][:1]
                                                    + ["%d FAIL lines" % sum(1 for l in st if l.startswith("FAIL"))])
            if a.system == "macos" and u["how"] == "build":
                eng = os.path.join(ROOT, "out", "engine", "dn-engine")
                if os.path.exists(eng):
                    st = subprocess.run([eng, "--selftest"], capture_output=True, timeout=300).stdout.decode("utf-8", "replace").splitlines()
                    head["engine_selftest"] = "%s; %d FAIL lines" % ((st or [""])[0], sum(1 for l in st if l.startswith("FAIL")))
                head["mac"] = "macOS %s, %s" % (platform.mac_ver()[0], platform.machine())
            write_summary(ctx, head, results, False)
        x, y = write_summary(ctx, head, results, True)
    except Exception:
        head["broke"] = traceback.format_exc()
        write_summary(ctx, head, results, True)
        print("the runner broke:\n" + head["broke"])
        return 1
    finally:
        if a.system == "linux":
            subprocess.run(ctx.cmd_l(ctx.dist["main"], ctx.user, ["clean", ctx.lb, ctx.li, ctx.ls]), timeout=300)
        lock(False, who)
    print("%s%s: %d of %d" % (SHOWN[a.system], " (PARTIAL)" if only else "", x, y))
    return 0 if x == y else 1


def cmd_plan(a):
    L = load_list()
    probs = closed_problems(L, a.system)
    if probs:
        print("REFUSED: the list against the tree (RA-I1):\n  " + "\n  ".join(probs))
        return 2
    S = L["systems"].get(a.system)
    if not S:
        print("REFUSED: the list has no system %s" % a.system)
        return 2
    y = 0
    for u in S["units"]:
        n = 1 if u["how"] == "build" else (len(u.get("cases", [])) or u.get("checks", 0)) + 2
        y += n
        what = ("%d cases" % len(u["cases"])) if "cases" in u else ("%d checks" % u["checks"]) if "checks" in u else "the build"
        print("%-18s %-7s %-40s %s, limit %d s%s%s" % (u["id"], u["how"], u["file"], what, u["limit"],
                                                   "; ten: " + ", ".join(u["ten"]) if u.get("ten") else "",
                                                   "; excluded: " + ", ".join(sorted(u["excluded"])) if u.get("excluded") else ""))
    print("%s: %d units, Y = %d checks (each unit's cases, its agree and its clean)" % (SHOWN[a.system], len(S["units"]), y))
    for b in L.get("by_hand", []):
        if b["system"] in (a.system, "all"):
            print("not automatic: %s (%s)" % (b["what"], b["why"]))
    return 0


def cmd_report(a):
    L = load_list()
    found = {}
    for d in a.dirs:
        for s in SYSTEMS:
            p = os.path.join(d, "summary-%s.json" % s)
            if os.path.exists(p):
                found[s] = json.load(open(p, encoding="utf-8"))
    parts, ok = [], True
    for s in ("windows", "macos", "linux"):
        j = found.get(s)
        if not j:
            parts.append("%s: no summary" % SHOWN[s])
            ok = False
            continue
        tag = " (PARTIAL: %s)" % ",".join(j["only"]) if j.get("partial") else "" if j.get("done") else " (not ended)"
        tag += " (the runner broke)" if j.get("broke") else ""
        parts.append("%s %d of %d%s" % (SHOWN[s], j["x"], j["y"], tag))
        ok = ok and j["x"] == j["y"] and not j.get("partial") and j.get("done") and not j.get("broke")
    print(", ".join(parts))
    for s in ("windows", "macos", "linux"):
        j = found.get(s)
        if not j:
            continue
        print("-- %s: commit %s%s" % (SHOWN[s], j["tree"]["commit"][:12], "; the tree had changes: " + ", ".join(j["tree"]["changed"][:10]) if j["tree"]["changed"] else ""))
        for r in j["units"]:
            for f in r["fails"]:
                print("   %s %s: %s" % (r["id"], f[0], f[1][:400]))
    for b in L.get("by_hand", []):
        print("not automatic (%s): %s (%s)" % (b["system"], b["what"], b["why"]))
    return 0 if ok else 1


def utf8_out():
    """P157c (P156's break at cmd_run's unit line, 11 Dec): the runner's own lines are UTF-8 whatever its output is. A
    file or a pipe takes Windows' code page (cp1252), which cannot carry a failure's text holding Arabic (a left
    process's folder), and print() broke the run; a character UTF-8 cannot carry (a lone surrogate) is written escaped"""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass


def main(argv=None):
    utf8_out()
    p = argparse.ArgumentParser(description="program-spec 101: the whole suite on one system")
    sub = p.add_subparsers(dest="cmd")
    a1 = sub.add_parser("plan")
    a1.add_argument("--system", required=True, choices=SYSTEMS)
    a2 = sub.add_parser("run")
    a2.add_argument("--system", required=True, choices=SYSTEMS)
    a2.add_argument("--out", required=True)
    a2.add_argument("--engine")
    a2.add_argument("--shell")
    a2.add_argument("--only")
    a3 = sub.add_parser("report")
    a3.add_argument("dirs", nargs="+")
    try:
        a = p.parse_args(argv)
    except SystemExit:
        return 2
    if a.cmd == "plan":
        return cmd_plan(a)
    if a.cmd == "run":
        return cmd_run(a)
    if a.cmd == "report":
        return cmd_report(a)
    p.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
