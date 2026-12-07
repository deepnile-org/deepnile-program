#!/usr/bin/env python3
"""The children's tests (docs/program-spec.md 20 and 24; runner-spec 3-6 and 11): CT2, CT3, CT5, CT7, CT8, CT9.

    python tools/engine/test/test_children.py [CT2 ...]
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import Engine, alive, report, run, wait_for  # noqa: E402


def state_of(e, name):
    c = e.chan()
    s = c.call("state.get")["r"]
    c.close()
    for ch in s["children"]:
        if ch["name"] == name:
            return ch, s["engine"]["state"]
    return None, s["engine"]["state"]


def ct2():
    """an exit_ok code is REFUSED: started again after 60 s (at the test scale), never counted as a crash"""
    e = Engine(scale=0.03)
    e.children = [e.child("member", "exit", 3, exit_ok=[3])]
    e.start()
    try:
        wait_for(lambda: len(e.starts()) >= 7, 30)
        log = e.log()
        ch, eng = state_of(e, "member")
        n = len(e.starts())
        ok = n >= 7 and log.count("REFUSED member") >= 6 and "CRASH-LOOP" not in log and "AGAIN member" not in log and eng == "READY"
        report("CT2", ok, f"{n} starts, each exit REFUSED ({log.count('REFUSED member')}), no crash loop, never AGAIN; the engine {eng}")
    finally:
        e.close()


def ct3():
    """exit 7: REFUSED and stopped (its backends cannot wipe); not started again"""
    e = Engine(scale=0.03)
    e.children = [e.child("member", "exit", 7)]
    e.start()
    try:
        wait_for(lambda: "REFUSED member: exit 7" in e.log(), 10)
        time.sleep(3)
        ch, eng = state_of(e, "member")
        n = len(e.starts())
        ok = n == 1 and ch["state"] == "refused_stopped" and ch["last_exit"]["code"] == 7
        report("CT3", ok, f"starts {n}; its state {ch['state']}; last exit {ch['last_exit']['code']}")
    finally:
        e.close()


def ct5():
    """the engine killed hard: every child, and a child's own child, gone within 2 s (P-I10)"""
    e = Engine(scale=0.05)
    e.children = [e.child("family", "parent"), e.child("plain", "run")]
    e.start()
    try:
        fam = os.path.join(e.marks, "family.txt")
        wait_for(lambda: os.path.exists(fam) and len(e.starts()) >= 2, 15)
        time.sleep(0.3)
        with open(fam) as f:
            parent, grand = map(int, f.read().split())
        pids = [int(x[1]) for x in e.starts()] + [grand]
        before = [alive(p) for p in pids]
        e.p.kill()
        e.p.wait(5)
        t0 = time.time()
        gone = wait_for(lambda: not any(alive(p) for p in pids), 2.0, 0.02)
        took = time.time() - t0
        report("CT5", all(before) and bool(gone), f"{len(pids)} processes (two children and a grandchild) alive before: {before}; all gone {took:.2f} s after the engine was killed")
    finally:
        e.close()


def ct7():
    """a hang: three failed checks, stopped and started again within 20 s of the first failure (R2)"""
    e = Engine(scale=0.05)
    e.children = [e.child("member", "hang", 47392, check="tcp 127.0.0.1:47392", start_s=0.5)]
    e.start()
    try:
        t0 = time.time()
        ok_hung = wait_for(lambda: "HUNG member" in e.log(), 20)
        again = wait_for(lambda: len(e.starts()) >= 2, 10)
        log = e.log()
        i1, i2 = log.find("CHECK-FAILED member: 1 of 3"), log.find("HUNG member")
        report("CT7", bool(ok_hung) and bool(again) and 0 <= i1 < i2, f"checks failed 1, 2, 3 then HUNG; started again: {len(e.starts())} starts in {time.time() - t0:.1f} s (20 s is R2's bound; the test runs at 0.05 of real time)")
    finally:
        e.close()


def ct8():
    """a crash loop: five starts in ten minutes, then stopped for 30 minutes, the engine DEGRADED and saying why"""
    e = Engine(scale=0.02)
    e.children = [e.child("looper", "exit", 9)]
    e.start()
    try:
        wait_for(lambda: "CRASH-LOOP looper" in e.log(), 20)
        time.sleep(0.5)
        ch, eng = state_of(e, "looper")
        n = len(e.starts())
        c = e.chan()
        what = c.call("state.get")["r"]["engine"].get("what")
        c.close()
        ok = n == 5 and ch["state"] == "crash_loop" and eng == "DEGRADED" and "looper" in (what or "")
        report("CT8", ok, f"{n} starts, then {ch['state']}; the engine {eng}: '{what}'")
    finally:
        e.close()


def ct9():
    """a child that ignores Ctrl+Break is killed after 10 s (at the test scale), and the engine still ends 0"""
    e = Engine(scale=0.05)
    e.children = [e.child("deaf", "deaf")]
    e.start()
    try:
        wait_for(lambda: len(e.starts()) >= 1, 10)
        pid = int(e.starts()[0][1])
        t0 = time.time()
        code = e.quit()
        took = time.time() - t0
        log = e.log()
        report("CT9", code == 0 and not alive(pid) and "KILL deaf" in log, f"exit {code} in {took:.1f} s; the deaf child killed at the deadline: {'KILL deaf' in log}; gone: {not alive(pid)}")
    finally:
        e.close()


TESTS = {"CT2": ct2, "CT3": ct3, "CT5": ct5, "CT7": ct7, "CT8": ct8, "CT9": ct9}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
