#!/usr/bin/env python3
"""The first run's engine half (docs/program-spec.md 29): FR8, ID1, FR9, FR10.

    python tools/engine/test/test_first.py [FR8 ...]
"""
import ctypes
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import MAC, ROOT, WIN, Engine, report, run, tool, wait_for  # noqa: E402

KEYCHECK = os.path.join(ROOT, "tools", "engine", "out", "keycheck.exe") if WIN else tool("keycheck")   # Linux: build-linux.sh's (M5a)


def agree(c):
    docs = c.call("legal.get")["r"]["docs"]
    return c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})


def measure(c):
    r = c.call("first.measure")
    got = {}
    while len(got) < 4:
        ev = c.wait_event(lambda m: m.get("ev") == "first.progress", 5)
        if not ev:
            break
        got[ev["d"]["measure"]] = ev["d"]
    return r, got


def fr8():
    """before the agreement the first run's measures answer not_ready; after it they run"""
    e = Engine().start()
    try:
        c = e.chan()
        before = c.call("first.measure")
        step0 = c.call("state.get")["r"]["first_run"]["step"]
        agree(c)
        step1 = c.call("state.get")["r"]["first_run"]["step"]
        r, got = measure(c)
        c.close()
        # since round P8 the step after the agreement is the identity (section 30); the measures may run at once
        ok = before["err"]["code"] == "not_ready" and step0 == "legal" and step1 == "identity" and r["ok"] and len(got) == 4
        report("FR8", ok, f"before the agreement: {before['err']['code']} (step {step0}); after it: step {step1}, the measures ran ({len(got)} events)")
    finally:
        e.close()


def fr9():
    """the measures: every card the system lists, the memory and the disk as the system gives them; the line waits"""
    e = Engine().start()
    try:
        c = e.chan()
        agree(c)
        r, got = measure(c)
        diag = c.call("diag.make")["r"]["text"]
        c.close()

        class MS(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                        ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong), ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
        if WIN:
            ms = MS(); ms.l = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            total_mb = ms.total >> 20
        elif MAC:   # macOS (P82c): hw.memsize, as the engine reads it
            total_mb = int(subprocess.run(["/usr/sbin/sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout) >> 20
        else:   # Linux (M5a): /proc/meminfo's MemTotal (kB), as the engine reads it
            with open("/proc/meminfo", encoding="ascii") as f:
                total_mb = next(int(ln.split()[1]) for ln in f if ln.startswith("MemTotal:")) << 10 >> 20
        du = shutil.disk_usage(e.data)
        cards = [x["name"] for x in got["card"]["result"]]
        diag_cards = re.findall(r"^\[graphics\] (.+?): ", diag, re.M)
        mem_ok = got["memory"]["result"]["total_mb"] == total_mb
        disk_ok = abs(got["disk"]["result"]["free_gb"] - (du.free >> 30)) <= 1 and got["disk"]["result"]["total_gb"] == du.total >> 30
        line = got["line"]["state"] == "waits" and got["line"]["result"] is None
        ok = cards == diag_cards and len(cards) >= 1 and mem_ok and disk_ok and line
        report("FR9", ok, f"cards {cards} (as the system lists them); memory total {got['memory']['result']['total_mb']} MB = the system's {total_mb}: {mem_ok}; disk free {got['disk']['result']['free_gb']} GB as the system says: {disk_ok}; the line waits: {line}")
    finally:
        e.close()


def keyfile(e):
    return os.path.join(e.data, "keys", "device.key")


def id1():
    """the device key: the protected form, no hex in the clear, made once, never over another file, read by mt-id.h"""
    if not WIN:
        return id1_linux()
    e = Engine().start()
    try:
        raw = open(keyfile(e), "rb").read()
        # mt-id.h's load_key reads the real path, Arabic letters and all: the checker carries the UTF-8 code page in its
        # manifest since the network's G.35 (mt-node v9.6g); before it, the check read a copy at a plain path
        pk1 = subprocess.run([KEYCHECK, keyfile(e)], capture_output=True, text=True)
        e.quit()
        e.start()
        raw2 = open(keyfile(e), "rb").read()
        pk2 = subprocess.run([KEYCHECK, keyfile(e)], capture_output=True, text=True)
        clear = re.search(rb"[0-9a-f]{64}", raw) is not None
        ok_form = raw.startswith(b"DNK1D") and len(raw) > 100 and not clear and raw == raw2
        ok_read = pk1.returncode == 0 and len(pk1.stdout.strip()) == 64 and pk1.stdout == pk2.stdout
    finally:
        e.close()
    # a key file already there is never written over
    e = Engine()
    try:
        os.makedirs(os.path.join(e.data, "keys"))
        with open(keyfile(e), "wb") as f:
            f.write(b"0" * 64 + b"\n")
        e.start()
        kept = open(keyfile(e), "rb").read() == b"0" * 64 + b"\n"
        logged = "left as it is" in e.log() or "KEYS the device key was made" not in e.log()
    finally:
        e.close()
    report("ID1", ok_form and ok_read and kept and logged,
           f"the file begins DNK1 'D' and holds a DPAPI blob ({len(raw)} bytes), no 64-hex text: {not clear}; the same file after a restart: {raw == raw2}; mt-id.h's load_key reads it to the same public key twice: {ok_read}; a file already there kept: {kept}; read at its own Arabic path")


def id1_linux():
    """Linux (E.9, link-security-spec 9e, decision 217): the device key in the keyring's form 'S' where a keyring answers,
    else the plain form, labelled; mode 0600 either way; made once, never over another file; mt-id.h reads it to the
    same public key after a restart. run_linux.sh says which the run has: DN_TEST_KEYS keyring or file"""
    import stat
    want = os.environ.get("DN_TEST_KEYS", "file")
    e = Engine().start()
    try:
        raw = open(keyfile(e), "rb").read()
        mode = stat.S_IMODE(os.stat(keyfile(e)).st_mode)
        pk1 = subprocess.run([KEYCHECK, keyfile(e)], capture_output=True, text=True)
        c = e.chan()
        agree(c)   # id.get answers after the agreement
        keys = c.call("id.get")["r"]["device"]["keys"]
        diag = c.call("diag.make")["r"]["text"]
        c.close()
        e.quit()
        e.start()
        raw2 = open(keyfile(e), "rb").read()
        pk2 = subprocess.run([KEYCHECK, keyfile(e)], capture_output=True, text=True)
        line = "[keys] in files only this user can read: no keyring on this computer" in diag
        if want == "keyring":
            ok_form = re.fullmatch(rb"DNK1S[0-9a-f]{32}\n", raw) is not None and keys == "protected" and not line
            form = f"form 'S', {len(raw)} bytes (the item's id only), keys {keys}, no [keys] line: {not line}"
        else:
            ok_form = re.fullmatch(rb"[0-9a-f]{64}\n", raw) is not None and keys == "file" and line
            form = f"the plain form, {len(raw)} bytes, keys {keys}, the [keys] line: {line}"
        ok_form = ok_form and mode == 0o600 and raw == raw2
        ok_read = pk1.returncode == 0 and len(pk1.stdout.strip()) == 64 and pk1.stdout == pk2.stdout
    finally:
        e.close()
    e = Engine()   # a key file already there is never written over
    try:
        os.makedirs(os.path.join(e.data, "keys"))
        with open(keyfile(e), "wb") as f:
            f.write(b"0" * 64 + b"\n")
        e.start()
        kept = open(keyfile(e), "rb").read() == b"0" * 64 + b"\n"
    finally:
        e.close()
    report("ID1", ok_form and ok_read and kept,
           f"{want}: {form}; mode {oct(mode)}; the same file after a restart: {raw == raw2}; mt-id.h's load_key reads it "
           f"to the same public key twice: {ok_read}; a file already there kept: {kept}; read at its own Arabic path")


def fr10():
    """a stop at any step goes on from it at the next start"""
    e = Engine().start()
    try:
        steps = []
        c = e.chan(); steps.append(c.call("state.get")["r"]["first_run"]["step"]); agree(c); c.close()
        e.quit(); e.start()
        c = e.chan(); steps.append(c.call("state.get")["r"]["first_run"]["step"]); c.call("id.owner.new"); c.close()
        e.quit(); e.start()
        c = e.chan(); steps.append(c.call("state.get")["r"]["first_run"]["step"]); c.call("id.recovery.skip", {"warned": 2}); c.close()
        e.quit(); e.start()
        c = e.chan(); steps.append(c.call("state.get")["r"]["first_run"]["step"]); measure(c); c.close()
        e.quit(); e.start()
        c = e.chan(); s = c.call("state.get")["r"]["first_run"]; steps.append(s["step"]); kept_measures = "measures" in s
        early = c.call("first.finish") if False else None
        c.call("first.finish"); c.close()
        e.quit(); e.start()
        c = e.chan(); s = c.call("state.get")["r"]["first_run"]; steps.append(s["step"]); done = s["done"]; owed = s["owed"]; c.close()
        ok = steps == ["legal", "identity", "words", "measure", "ready", "done"] and kept_measures and done and owed == ["join", "plan", "fetch", "test"]
        report("FR10", ok, f"after each stop the first run stood at: {steps}; the measures kept: {kept_measures}; done after finish: {done}; owed to later releases: {owed}")
    finally:
        e.close()


TESTS = {"FR8": fr8, "FR9": fr9, "ID1": id1, "FR10": fr10}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
