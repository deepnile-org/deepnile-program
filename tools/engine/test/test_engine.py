#!/usr/bin/env python3
"""The engine's tests (docs/program-spec.md 20 and 24): EN1, EN6, EN7, EN8, EN15, EN17, EN18, EN19, EN20.

    python tools/engine/test/test_engine.py [EN1 ...]
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import Engine, report, run, tempdir, wait_for  # noqa: E402


def agree(c):
    docs = c.call("legal.get")["r"]["docs"]
    return c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})


def en1():
    """start, quit, start again: a clean stop, the lock released, the settings kept"""
    e = Engine().start()
    try:
        c = e.chan()
        s1 = c.call("state.get")["r"]["engine"]["state"]
        p = c.call("prefs.set", {"language": "ar", "theme": "dark"})
        c.close()
        code = e.quit()
        tok_gone = not os.path.exists(os.path.join(e.data, "run", "token"))
        with open(os.path.join(e.data, "state.json"), encoding="utf-8") as f:
            clean = json.load(f).get("clean_stop")
        e.start()
        c = e.chan()
        p2 = c.call("prefs.get")["r"]
        s2 = c.call("state.get")["r"]["engine"]["state"]
        c.close()
        code2 = e.quit()
        ok = s1 == "READY" and p.get("ok") and code == 0 and tok_gone and clean and p2["language"] == "ar" and p2["theme"] == "dark" and s2 == "READY" and code2 == 0
        report("EN1", ok, f"READY {s1 == 'READY'}; quit: exit {code}, the token removed {tok_gone}, a clean stop recorded {clean}; started again: READY {s2 == 'READY'}, the settings kept {p2['language']}/{p2['theme']}; exit {code2}")
    finally:
        e.close()


def en6():
    """a child that exits starts again (1 s, doubling, at the test scale)"""
    e = Engine(scale=0.05)
    e.children = [e.child("quitter", "exit", 9)]
    e.start()
    try:
        n = wait_for(lambda: len(e.starts()) >= 3, 15)
        log = e.log()
        ok = bool(n) and log.count("AGAIN quitter") >= 2 and "EXIT quitter" in log
        report("EN6", ok, f"starts seen: {len(e.starts())}; the log says AGAIN {log.count('AGAIN quitter')} times, each exit logged")
    finally:
        e.close()


def en7():
    """quit asks every child (Ctrl+Break), none is past 10 s, the engine ends 0"""
    e = Engine(scale=0.05)
    e.children = [e.child("one", "run"), e.child("two", "tcp", 47391, check="tcp 127.0.0.1:47391", start_s=0.5)]
    e.start()
    try:
        wait_for(lambda: len(e.starts()) >= 2, 10)
        pids = [int(x[1]) for x in e.starts()]
        t0 = time.time()
        code = e.quit()
        took = time.time() - t0
        broke = [os.path.exists(os.path.join(e.marks, f"{p}.break")) for p in pids]
        log = e.log()
        ok = code == 0 and all(broke) and took < 10 and "STOP one: asked (Ctrl+Break)" in log and "KILL" not in log
        report("EN7", ok, f"exit {code} in {took:.1f} s; each child asked and ended by itself: {broke}; none killed: {'KILL' not in log}")
    finally:
        e.close()


def en8():
    """the logs' caps: older than 14 days removed; over the cap the oldest go first; the newest kept"""
    e = Engine(extra=["--log-cap-mb", "1"])
    try:
        logs = os.path.join(e.data, "logs")
        os.makedirs(logs)
        now = time.time()
        files = {"old-2026-10-01.log": (100, now - 20 * 86400), "a-2026-11-20.log": (600_000, now - 4 * 86400),
                 "b-2026-11-21.log": (600_000, now - 3 * 86400), "c-2026-11-22.log": (300_000, now - 2 * 86400)}
        for fn, (size, t) in files.items():
            with open(os.path.join(logs, fn), "wb") as f:
                f.write(b"x" * size)
            os.utime(os.path.join(logs, fn), (t, t))
        e.start()
        e.chan().call("state.get")
        left = sorted(os.listdir(logs))
        total = sum(os.path.getsize(os.path.join(logs, x)) for x in left)
        ok = "old-2026-10-01.log" not in left and "a-2026-11-20.log" not in left and "c-2026-11-22.log" in left and total <= 1 << 20
        report("EN8", ok, f"kept {left}; {total // 1024} KB under the 1 MB test cap; the 20-day-old file and the oldest big one removed")
    finally:
        e.close()


def en15():
    """P-I11: a state change is in the log before the channel carries it"""
    e = Engine(scale=0.02)
    e.children = [e.child("looper", "exit", 9)]
    try:
        e.start()
        c = e.chan()
        c.call("state.watch")
        ev = c.wait_event(lambda m: m.get("ev") == "state.changed" and "first_run" in m["d"], 0.1)
        agree(c)
        ev = c.wait_event(lambda m: m.get("ev") == "state.changed" and "first_run" in m["d"], 5)
        log_at_legal = e.log()
        ev2 = c.wait_event(lambda m: m.get("ev") == "state.changed" and m["d"].get("engine", {}).get("state") == "DEGRADED", 20)
        log_at_degraded = e.log()
        c.close()
        ok = ev is not None and "LEGAL agreed" in log_at_legal and ev2 is not None and "STATE DEGRADED" in log_at_degraded and "CRASH-LOOP looper" in log_at_degraded
        report("EN15", ok, f"the agreement's event came with its line already logged: {'LEGAL agreed' in log_at_legal}; DEGRADED came with STATE and CRASH-LOOP logged: {'STATE DEGRADED' in log_at_degraded}")
    finally:
        e.close()


def en17():
    """a second engine of the same user and data folder is refused (exit 2); the first keeps working"""
    e = Engine().start()
    try:
        import subprocess
        from engtest import EXE
        p2 = subprocess.run([EXE, "--data", e.data], capture_output=True, timeout=15)
        r = e.chan().call("state.get")
        report("EN17", p2.returncode == 2 and r.get("ok"), f"the second engine's exit {p2.returncode} (2: refused by the lock); the first answers: {r.get('ok')}")
    finally:
        e.close()


def en18():
    """paths: a data folder with a space and Arabic letters holds the log, the settings and the run files"""
    e = Engine().start()
    try:
        c = e.chan()
        c.call("prefs.set", {"autostart": False})
        c.close()
        have = [os.path.exists(os.path.join(e.data, x)) for x in ("engine.json", "state.json", os.path.join("run", "token"), os.path.join("run", "channel"))]
        logs = os.listdir(os.path.join(e.data, "logs"))
        ok = " " in e.data and any("؀" <= ch <= "ۿ" for ch in e.data) and all(have) and any(x.startswith("engine-") for x in logs)
        report("EN18", ok, f"the folder's name holds a space and Arabic letters; its files there: {have}; the log: {logs}")
    finally:
        e.close()


def en19():
    """program-spec 44: help.check answers before the agreement, with its four fields read here; --help-fake stands in
    for a field only with --test (the engine refuses to start with it otherwise)"""
    import json, subprocess
    e = Engine().start()
    try:
        c = e.chan()
        r = c.call("help.check")
        c.close()
        h = r.get("r", {})
        shape = (r.get("ok") and set(h) == {"clock", "card", "disk", "internet"} and h["internet"] in ("yes", "no", "unknown")
                 and isinstance(h["disk"].get("free_mb"), (int, float)) and h["disk"]["free_mb"] > 0 and (h["card"] is None or h["card"].get("name")))
    finally:
        e.close()
    f = os.path.join(tempdir("dn-hf-"), "fake.json")
    json.dump({"internet": "no", "card": None, "disk": {"free_mb": 300}}, open(f, "w"))
    e2 = Engine(extra=["--help-fake", f]).start()
    try:
        c = e2.chan()
        g = c.call("help.check")["r"]
        c.close()
        faked = g["internet"] == "no" and g["card"] is None and g["disk"]["free_mb"] == 300
    finally:
        e2.close()
    import engtest
    p = subprocess.run([engtest.EXE, "--data", tempdir("dn-hf2-"), "--help-fake", f], capture_output=True, text=True, timeout=20)
    refused = p.returncode == 2 and "--test only" in p.stderr
    report("EN19", bool(shape) and faked and refused, f"before the agreement: {h}; faked: internet {g['internet']}, card {g['card']}, disk {g['disk']}; without --test: exit {p.returncode}")


def en20():
    """the suites' own rule (open item E.18 (d)): a folder is never removed under a live engine. An engine started
    outside Engine (as a frame starts one) in a case's folder is found by its START line and stopped by
    stop_engines_in; an engine in another folder is left running"""
    import subprocess
    import engtest
    keep = Engine().start()
    base = tempdir("dn engine left ")
    data = os.path.join(base, "data بيانات")
    flags = {"creationflags": 0x08000000 | 0x00000200} if engtest.WIN else {"start_new_session": True}
    p = subprocess.Popen([engtest.EXE, "--data", data, "--test", "--time-scale", "0.05"], **flags)
    try:
        up = wait_for(lambda: os.path.exists(os.path.join(data, "run", "token")), 10)
        stopped = engtest.stop_engines_in(base)
        ended = wait_for(lambda: p.poll() is not None, 6)
        other = keep.p.poll() is None
        again = engtest.stop_engines_in(base)
        report("EN20", bool(up) and stopped == [p.pid] and bool(ended) and other and again == [],
               f"up {bool(up)}; stopped {stopped} (its pid {p.pid}); ended {bool(ended)}; the other engine running {other}; a second look {again}")
    finally:
        if p.poll() is None:
            p.kill()
        keep.close()


TESTS = {"EN1": en1, "EN6": en6, "EN7": en7, "EN8": en8, "EN15": en15, "EN17": en17, "EN18": en18, "EN19": en19, "EN20": en20}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
