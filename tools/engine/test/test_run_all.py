#!/usr/bin/env python3
"""run_all.py's own suite (docs/program-spec.md 101.6; round P100): the runner on made-up suites in a temporary folder
outside the repository, through a made-up list (DN_RA_LIST), so no real suite runs and the lab's lock is not taken (the
caller holds it). On Windows the units run as Windows' do, on the Mac as the Mac's; on Linux (WSL's Ubuntu as the user) as
a Linux machine's own run does, through run_all_wsl.sh's py word (its folders /tmp/dn-ra-made-PID-*, never the real
run's).
  RA1 a suite whose cases all pass: X = Y, agree and clean pass, exit 0
  RA2 a FAIL line, a listed case with no line, a case line the list does not name: each a failure, named
  RA3 a summary that says more than its lines, an exit 0 with a FAIL line, an exit 1 with every line passing: agree fails
  RA4 a suite that breaks at its import: every listed case not run
  RA5 a suite that hangs past its limit (3 s) with a child of its own: both ended, its cases not run, the limit named
  RA6 a timing case that fails once in ten: 9 of 10, failed; one that passes ten times: passed
  RA7 a suite that leaves a process: named, ended, clean fails
  RA8 a test_*.py in a listed folder that the list does not name: plan and run refuse (exit 2), nothing run
  RA9 the check() form, test_advance's form and a NOT RUN line the list expects: each counted from its lines
  RA10 report over three summaries, one partial: the line, each miss, the not-automatic cases, the partial one said
  RA11 (Windows; said NOT RUN elsewhere) an engine that is not there, one whose selftest fails: exit 3, nothing run
  RA12 another system's unit whose file is not there (a system's package holds its own suites only): this system's
       plan and run go on; that system's plan refuses, naming the file
  RA13 (P157c, P156's break) a failure whose text holds Arabic (a left process's command line), the runner's output a
       pipe in cp1252: the runner writes it as UTF-8 and goes on, never "the runner broke"
    python tools/engine/test/test_run_all.py [RA1 ...]"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
WIN = sys.platform == "win32"
SYSTEM = "windows" if WIN else "macos" if sys.platform == "darwin" else "linux"
RUNNER = os.path.join(HERE, "run_all.py")
results = []


def report(name, ok, detail):
    results.append((name, ok))
    print("%s %s: %s" % (name, "PASS" if ok else "FAIL", detail), flush=True)


T = tempfile.mkdtemp(prefix="dn-ra-test-")
assert not os.path.abspath(T).lower().startswith(ROOT.lower() + os.sep), "the made-up suites live outside the repository"
SUITES = os.path.join(T, "suites")
os.makedirs(SUITES)


def rel(p):
    return os.path.relpath(p, ROOT).replace("\\", "/")


def suite(name, body):
    p = os.path.join(SUITES, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("import os, subprocess, sys, time\nT = %r\n" % T + body)
    return rel(p)


E_HEAD = ("RES = []\n"
          "def rep(n, ok, d=''):\n    RES.append(ok); print('%s %s: %s' % (n, 'PASS' if ok else 'FAIL', d), flush=True)\n"
          "def end():\n    k = sum(RES); print('== %d of %d pass' % (k, len(RES))); sys.exit(0 if RES and k == len(RES) else 1)\n")
F = {
    "ok": suite("test_ok.py", E_HEAD + "rep('A1', True); rep('A2', True); end()\n"),
    "mixed": suite("test_mixed.py", E_HEAD + "rep('B1', True); rep('B2', False, 'why'); rep('B9', True, 'not listed'); end()\n"),
    "liar_sum": suite("test_liar_sum.py", "print('C1 PASS: x'); print('== 2 of 2 pass'); sys.exit(0)\n"),
    "liar_exit0": suite("test_liar_exit0.py", "print('D1 FAIL: x'); print('== 0 of 1 pass'); sys.exit(0)\n"),
    "liar_exit1": suite("test_liar_exit1.py", "print('E1 PASS: x'); print('== 1 of 1 pass'); sys.exit(1)\n"),
    "broken": suite("test_broken.py", "import no_such_module_here\n"),
    "hang": suite("test_hang.py", "c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
                                  "open(os.path.join(T, 'hang-child.pid'), 'w').write(str(c.pid))\n"
                                  "print('G1 PASS: before the hang', flush=True); time.sleep(600)\n"),
    "ten": suite("test_ten.py", E_HEAD + "want = sys.argv[1:] or ['H1', 'H2']\n"
                                "n = int(open(os.path.join(T, 'ten.n')).read()) if os.path.exists(os.path.join(T, 'ten.n')) else 0\n"
                                "if 'H1' in want:\n    n += 1; open(os.path.join(T, 'ten.n'), 'w').write(str(n)); rep('H1', n != 4, 'call %d' % n)\n"
                                "if 'H2' in want:\n    rep('H2', True)\nend()\n"),
    "leave": suite("test_leave.py", E_HEAD + "left = os.path.join(T, 'fake_left.py')\n"
                                    "open(left, 'w').write('import time\\ntime.sleep(600)\\n')\n"
                                    "kw = {'creationflags': 0x00000008} if sys.platform == 'win32' else {'start_new_session': True}\n"
                                    "c = subprocess.Popen([sys.executable, left], **kw)\n"
                                    "open(os.path.join(T, 'left.pid'), 'w').write(str(c.pid))\n"
                                    "rep('J1', True); end()\n"),
    "checks": suite("test_checks.py", "print('PASS  one x'); print('PASS  two y'); print('FAIL  three z'); print('== 2 of 3 checks pass'); sys.exit(1)\n"),
    "advance": suite("test_adv.py", "print('PASS  AV1 a'); print('PASS  AV2 b'); print('ALL PASS: 2 of 2'); sys.exit(0)\n"),
    "notrun": suite("test_notrun.py", "print('K1 PASS: a'); print('K2b NOT RUN: not on this system'); print('== 1 of 1 pass'); sys.exit(0)\n"),
    # RA13 (P157c): as "leave", its left process's command line holding an Arabic word (P156: the folders of friends-ui's
    # window); the suite's own lines stay ASCII
    "leave_ar": suite("test_leave_ar.py", E_HEAD + "left = os.path.join(T, 'fake_left_ar.py')\n"
                                          "open(left, 'w').write('import time\\ntime.sleep(600)\\n')\n"
                                          "kw = {'creationflags': 0x00000008} if sys.platform == 'win32' else {'start_new_session': True}\n"
                                          "c = subprocess.Popen([sys.executable, left, '\\u0639\\u0631\\u0628\\u064a'], **kw)\n"
                                          "open(os.path.join(T, 'left-ar.pid'), 'w').write(str(c.pid))\n"
                                          "rep('N1', True); end()\n"),
}
ARABIC = "عربي"   # RA13's word ("Arabic")


def unit(id_, f, **kw):
    d = {"id": id_, "file": F[f], "how": "py", "py": "plain", "limit": 120}
    d.update(kw)
    return d


def make_list(units, name, needs=()):
    L = {"spec": "test_run_all.py's made-up list", "suite_dirs": [rel(SUITES)], "not_automatic_files": {},
         "by_hand": [{"system": "all", "what": "a made-up case by hand", "why": "RA10's"}],
         "systems": {SYSTEM: {"needs": list(needs), "units": units}}}
    named = {u["file"] for u in units}
    L["not_automatic_files"] = {v: "another case's" for v in F.values() if v not in named}
    p = os.path.join(T, name + ".json")
    json.dump(L, open(p, "w", encoding="utf-8"), indent=1)
    return p


def runner(lst, *args):
    env = dict(os.environ, DN_RA_LIST=lst, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, RUNNER] + list(args), capture_output=True, env=env, timeout=900)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def run_units(name, units, *extra, needs=()):
    lst = make_list(units, name, needs)
    out = os.path.join(T, "out-" + name)
    code, text = runner(lst, "run", "--system", SYSTEM, "--out", out, *extra)
    p = os.path.join(out, "summary-%s.json" % SYSTEM)
    s = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
    return code, text, s, out


def u_of(s, id_):
    return next((r for r in (s or {}).get("units", []) if r["id"] == id_), None)


def fails(r):
    return {f[0]: f[1] for f in (r or {}).get("fails", [])}


def alive(pid):
    if WIN:
        r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True)
        return str(pid) in r.stdout.decode("utf-8", "replace")
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def ra1():
    code, text, s, _ = run_units("ra1", [unit("ok", "ok", cases=["A1", "A2"])])
    r = u_of(s, "ok")
    ok = code == 0 and r and r["x"] == r["y"] == 4 and not r["fails"] and s["x"] == s["y"] == 4 and s["done"] and not s["partial"]
    report("RA1", ok, "exit %s; the unit %s of %s, fails %s; the total %s of %s" % (code, r and r["x"], r and r["y"], r and r["fails"], s and s["x"], s and s["y"]))


def ra2():
    code, text, s, _ = run_units("ra2", [unit("mixed", "mixed", cases=["B1", "B2", "B3"])])
    r = u_of(s, "mixed")
    f = fails(r)
    ok = (code == 1 and r and f.get("B2") == "FAIL" and f.get("B3", "").startswith("not run") and "not name" in f.get("B9", "")
          and "agree" not in f and r["x"] == 1 + 1 + 1 and r["y"] == 3 + 1 + 1 + 1)
    report("RA2", ok, "exit %s; %s of %s; fails %s" % (code, r and r["x"], r and r["y"], f))


def ra3():
    code, text, s, _ = run_units("ra3", [unit("sum", "liar_sum", cases=["C1"]), unit("e0", "liar_exit0", cases=["D1"]),
                                         unit("e1", "liar_exit1", cases=["E1"])])
    a = [fails(u_of(s, i)).get("agree", "") for i in ("sum", "e0", "e1")]
    ok = (code == 1 and "summary says 2 of 2, its lines 1 of 1" in a[0] and "exit code 0 with 0 of 1" in a[1]
          and "exit code 1 with 1 of 1" in a[2])
    report("RA3", ok, "exit %s; agree: %s" % (code, a))


def ra4():
    code, text, s, _ = run_units("ra4", [unit("broken", "broken", cases=["F1", "F2"])])
    f = fails(u_of(s, "broken"))
    ok = code == 1 and f.get("F1", "").startswith("not run") and f.get("F2", "").startswith("not run") and "no summary line" in f.get("agree", "")
    report("RA4", ok, "exit %s; fails %s" % (code, f))


def ra5():
    t0 = time.time()
    code, text, s, _ = run_units("ra5", [unit("hang", "hang", cases=["G1", "G2"], limit=3)])
    took = time.time() - t0
    f = fails(u_of(s, "hang"))
    pid = int(open(os.path.join(T, "hang-child.pid")).read()) if os.path.exists(os.path.join(T, "hang-child.pid")) else None
    child_gone = pid is not None and not alive(pid)
    ok = (code == 1 and "G1" not in f and "time limit" in f.get("G2", "") and "ended at its limit (3 s)" in f.get("agree", "")
          and child_gone and took < 300)
    report("RA5", ok, "exit %s in %.0f s; fails %s; the suite's child ended: %s" % (code, took, f, child_gone))


def ra6():
    for n in ("ten.n",):
        try:
            os.remove(os.path.join(T, n))
        except OSError:
            pass
    code, text, s, out = run_units("ra6", [unit("ten", "ten", cases=["H1", "H2"], ten={"H1": "made up", "H2": "made up"})])
    r = u_of(s, "ten")
    f = fails(r)
    logs = sorted(x for x in os.listdir(os.path.join(out, SYSTEM)) if x.startswith("ten.H"))
    ok = (code == 1 and r and r["ten"] == {"H1": 9, "H2": 10} and "9 of 10" in f.get("H1", "") and "H2" not in f
          and len([x for x in logs if x.endswith(".log")]) == 18)
    report("RA6", ok, "exit %s; ten %s; fails %s; the passes' logs %d" % (code, r and r.get("ten"), f, len([x for x in logs if x.endswith('.log')])))


def ra7():
    code, text, s, _ = run_units("ra7", [unit("leave", "leave", cases=["J1"])])
    r = u_of(s, "leave")
    f = fails(r)
    pid = int(open(os.path.join(T, "left.pid")).read()) if os.path.exists(os.path.join(T, "left.pid")) else None
    time.sleep(1)
    gone = pid is not None and not alive(pid)
    ok = code == 1 and "fake_left.py" in f.get("clean", "") and gone and r["x"] == 2 and r["y"] == 3
    report("RA7", ok, "exit %s; clean: %s; ended: %s" % (code, f.get("clean", "")[:200], gone))


def ra8():
    stray = os.path.join(SUITES, "test_stray.py")
    open(stray, "w").write("print('L1 PASS: must never run')\n")
    try:
        lst = make_list([unit("ok", "ok", cases=["A1", "A2"])], "ra8")
        c1, t1 = runner(lst, "plan", "--system", SYSTEM)
        out = os.path.join(T, "out-ra8")
        c2, t2 = runner(lst, "run", "--system", SYSTEM, "--out", out)
        ok = c1 == 2 and c2 == 2 and "test_stray.py is in no unit" in t1 and "test_stray.py is in no unit" in t2 and not os.path.exists(out)
        report("RA8", ok, "plan exit %s, run exit %s; out made: %s" % (c1, c2, os.path.exists(out)))
    finally:
        os.remove(stray)


def ra9():
    code, text, s, _ = run_units("ra9", [unit("checks", "checks", checks=3), unit("adv", "advance", checks=2),
                                         unit("nr", "notrun", cases=["K1"], not_run=["K2b"])])
    rc, ra, rn = u_of(s, "checks"), u_of(s, "adv"), u_of(s, "nr")
    ok = (rc and rc["x"] == 4 and rc["y"] == 5 and ra and ra["x"] == ra["y"] == 4 and rn and rn["x"] == rn["y"] == 3)
    report("RA9", ok, "check(): %s of %s %s; advance: %s of %s; NOT RUN: %s of %s %s" % (
        rc and rc["x"], rc and rc["y"], fails(rc), ra and ra["x"], ra and ra["y"], rn and rn["x"], rn and rn["y"], fails(rn)))


def ra10():
    d = os.path.join(T, "report")
    os.makedirs(d, exist_ok=True)
    base = {"tree": {"commit": "a" * 40, "changed": []}, "done": True, "partial": False, "only": []}
    sums = {"windows": dict(base, x=10, y=10, units=[]),
            "linux": dict(base, x=8, y=10, units=[{"id": "u1", "fails": [["Q1", "FAIL"], ["agree", "its exit code 0 with 1 of 2 lines passing"]]}]),
            "macos": dict(base, x=5, y=5, partial=True, only=["u2"], units=[])}
    for k, v in sums.items():
        json.dump(v, open(os.path.join(d, "summary-%s.json" % k), "w"))
    lst = make_list([unit("ok", "ok", cases=["A1", "A2"])], "ra10")
    code, text = runner(lst, "report", d)
    first = text.splitlines()[0] if text else ""
    ok = (code == 1 and first == "Windows 10 of 10, macOS 5 of 5 (PARTIAL: u2), Linux 8 of 10" and "u1 Q1: FAIL" in text
          and "u1 agree: its exit code 0" in text and "a made-up case by hand" in text)
    report("RA10", ok, "exit %s; the line %r" % (code, first))


def ra12():
    """a package of one system (the Mac's) holds its own suites only: another system's unit whose file is not there does
    not refuse this system's plan or run; the plan of that other system refuses, naming the file"""
    other = "linux" if SYSTEM != "linux" else "windows"
    gone = rel(os.path.join(SUITES, "test_gone.py"))
    lst = make_list([unit("ok", "ok", cases=["A1", "A2"])], "ra12")
    L = json.load(open(lst, encoding="utf-8"))
    L["systems"][other] = {"needs": [], "units": [{"id": "gone", "file": gone, "how": "py", "py": "plain", "limit": 60, "cases": ["Z1"]}]}
    json.dump(L, open(lst, "w", encoding="utf-8"), indent=1)
    c1, t1 = runner(lst, "plan", "--system", SYSTEM)
    out = os.path.join(T, "out-ra12")
    c2, t2 = runner(lst, "run", "--system", SYSTEM, "--out", out)
    c3, t3 = runner(lst, "plan", "--system", other)
    ok = c1 == 0 and c2 == 0 and c3 == 2 and "%s gone: its file %s is not there" % (other, gone) in t3
    report("RA12", ok, "this system's plan exit %s, run exit %s; %s's plan exit %s: %r" % (c1, c2, other, c3, t3.strip()[:200]))


def ra11():
    if not WIN:
        print("RA11 NOT RUN: Windows' own case (--engine and --shell are Windows' only)", flush=True)
        return
    bad = os.path.join(T, "bad-engine.bat")
    open(bad, "w").write("@echo off\r\necho dn-engine 9.9.9 (round RA)\r\necho FAIL   a made-up check\r\nexit /b 1\r\n")
    c1, t1, s1, o1 = run_units("ra11a", [unit("ok", "ok", cases=["A1", "A2"])], "--engine", os.path.join(T, "no-engine.exe"), "--shell", bad, needs=("engine", "shell"))
    c2, t2, s2, o2 = run_units("ra11b", [unit("ok", "ok", cases=["A1", "A2"])], "--engine", bad, "--shell", bad, needs=("engine", "shell"))
    ran = [os.path.exists(os.path.join(o, SYSTEM, "ok.log")) for o in (o1, o2)]
    ok = c1 == 3 and c2 == 3 and "no engine at" in t1 and "the engine's selftest: exit 1, 1 FAIL lines" in t2 and ran == [False, False]
    report("RA11", ok, "exits %s %s; %r | %r; a unit run: %s" % (c1, c2, t1.strip()[:120], t2.strip()[:120], ran))


def ra13():
    """P157c (P156, 11 Dec: run_all.py broke at its unit line, a UnicodeEncodeError, when a failure's text held Arabic and
    its output was a file in Windows' cp1252): the runner's output a pipe whose encoding is cp1252 on every system
    (PYTHONIOENCODING, as Windows gives a file; PYTHONUTF8 off), a unit whose left process carries an Arabic word: the
    runner goes on (exit 1 for the clean alone, never "the runner broke"), its unit line carries the word as UTF-8, the
    summary has it too, and the process is ended"""
    lst = make_list([unit("leave_ar", "leave_ar", cases=["N1"])], "ra13")
    out = os.path.join(T, "out-ra13")
    env = dict(os.environ, DN_RA_LIST=lst, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="cp1252")
    env.pop("PYTHONUTF8", None)
    r = subprocess.run([sys.executable, RUNNER, "run", "--system", SYSTEM, "--out", out], capture_output=True, env=env, timeout=900)
    text = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    p = os.path.join(out, "summary-%s.json" % SYSTEM)
    s = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
    f = fails(u_of(s, "leave_ar"))
    line = [ln for ln in text.splitlines() if "clean: left running" in ln]
    pid = int(open(os.path.join(T, "left-ar.pid")).read()) if os.path.exists(os.path.join(T, "left-ar.pid")) else None
    time.sleep(1)
    gone = pid is not None and not alive(pid)
    ok = (r.returncode == 1 and "the runner broke" not in text and bool(line) and ARABIC in line[0] and s is not None and s.get("done")
          and not s.get("broke") and ARABIC in f.get("clean", "") and list(f) == ["clean"] and gone)
    report("RA13", ok, "exit %s; broke %s; the unit line carries the word %s; the summary done %s, its clean %s; ended %s" % (
        r.returncode, "the runner broke" in text or bool(s and s.get("broke")), bool(line) and ARABIC in line[0], s and s.get("done"),
        ARABIC in f.get("clean", ""), gone))


TESTS = {"RA1": ra1, "RA2": ra2, "RA3": ra3, "RA4": ra4, "RA5": ra5, "RA6": ra6, "RA7": ra7, "RA8": ra8, "RA9": ra9,
         "RA10": ra10, "RA11": ra11, "RA12": ra12, "RA13": ra13}
if __name__ == "__main__":
    try:
        for name in [a.upper() for a in sys.argv[1:]] or list(TESTS):
            try:
                TESTS[name]()
            except Exception as ex:   # a case that breaks is a failure, never a skip
                report(name, False, "the test broke: %s: %s" % (type(ex).__name__, ex))
    finally:
        shutil.rmtree(T, ignore_errors=True)
    k = sum(1 for _, ok in results if ok)
    failed = [n for n, ok in results if not ok]
    print("== %d of %d pass%s" % (k, len(results), "; failed: " + ", ".join(failed) if failed else ""))
    sys.exit(0 if results and not failed else 1)
