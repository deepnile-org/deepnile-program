#!/usr/bin/env python3
"""The logs' and the diagnostics file's tests (docs/program-spec.md 20 and 26): LG2-LG5; LG1 waits for asking.

    python tools/engine/test/test_logs.py [LG2 ...]
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import WIN, Engine, home as home_folder, report, run, tcp_linux  # noqa: E402

PUBLIC = "203.0.113.7"      # a documentation address (RFC 5737), public by the engine's rule; the gate allows it


def seeded(e):
    """an engine whose log holds a public address, the data folder's path and a path in the user's own folder"""
    e.start()
    home = home_folder()   # USERPROFILE, or HOME on Linux (M5a)
    c = e.chan(hello=False)
    note = f"via {PUBLIC} and {PUBLIC}:443, from {e.data} and {home}\\Downloads" if WIN else f"via {PUBLIC} and {PUBLIC}:443, from {e.data} and {home}/Downloads"
    assert c.hello(e.token)["ok"]
    c.close()
    c = e.chan(hello=False)
    c.call("hello", {"token": e.token, "client": "test", "client_version": note, "majors": [1]})
    return c, home


def lg2():
    """a public address in the log is masked in log.tail and in the file, the same address the same stand-in"""
    e = Engine()
    try:
        c, _ = seeded(e)
        raw = PUBLIC in e.log()
        tail = "\n".join(c.call("log.tail", {"lines": 50})["r"]["lines"])
        text = c.call("diag.make")["r"]["text"]
        c.close()
        ok = raw and PUBLIC not in tail and PUBLIC not in text and "addr-1 and addr-1:443" in tail and "addr-1 and addr-1:443" in text
        report("LG2", ok, f"the raw log holds it (the user's own data): {raw}; log.tail and the file show 'addr-1 and addr-1:443' in its place: {PUBLIC not in tail and PUBLIC not in text}")
    finally:
        e.close()


def lg3():
    """the saved file is byte for byte the shown text; an existing file is never overwritten; a dropped id is gone"""
    e = Engine().start()
    try:
        c = e.chan()
        r = c.call("diag.make")["r"]
        path = os.path.join(e.base, "تشخيص diag.txt")
        s1 = c.call("diag.save", {"id": r["id"], "path": path})
        with open(path, "rb") as f:
            same = f.read() == r["text"].encode("utf-8")
        s2 = c.call("diag.save", {"id": r["id"], "path": path})
        rel = c.call("diag.save", {"id": r["id"], "path": "diag.txt"})
        c.call("diag.drop", {"id": r["id"]})
        s3 = c.call("diag.save", {"id": r["id"], "path": path + ".2"})
        c.close()
        ok = s1.get("ok") and same and s2["err"]["d"]["why"] == "exists" and rel["err"]["code"] == "bad_request" and s3["err"]["code"] == "not_found"
        report("LG3", ok, f"saved: byte for byte {same}; again on the same path: {s2['err']['d']['why']}; a relative path: {rel['err']['code']}; after drop: {s3['err']['code']}")
    finally:
        e.close()


def tcp_rows(pid):
    if not WIN:
        return tcp_linux(pid)   # /proc (M5a)
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    return [ln for ln in out.splitlines() if ln.split() and ln.split()[-1] == str(pid)]


def lg4():
    """making the file opens no connection (P-I4)"""
    e = Engine().start()
    try:
        c = e.chan()
        before = tcp_rows(e.p.pid)
        for _ in range(3):
            c.call("diag.make")
        after = tcp_rows(e.p.pid)
        c.close()
        report("LG4", not before and not after, f"the engine's TCP rows before: {len(before)}, after three files: {len(after)}")
    finally:
        e.close()


def lg5():
    """the token, the user's folder name and the data folder's path are in no line of the file"""
    e = Engine()
    try:
        c, home = seeded(e)
        text = c.call("diag.make")["r"]["text"]
        c.close()
        name = os.path.basename(home)
        if WIN:
            leaks = [w for w, v in (("the token", e.token), ("the user's folder name", "\\Users\\" + name), ("the data folder", e.data)) if v.lower() in text.lower()]
            ok = not leaks and "<data>" in text and "\\Users\\<user>\\Downloads" in text and "[graphics]" in text and "[memory]" in text
            report("LG5", ok, f"leaks: {leaks or 'none'}; the paths read <data> and \\Users\\<user>; the file has the system, memory and graphics lines")
        else:   # Linux (M5a): the home folder as this system writes it
            hidden = os.path.join(os.path.dirname(home), "<user>", "Downloads")   # /root too: /<user>
            leaks = [w for w, v in (("the token", e.token), ("the user's folder name", home), ("the data folder", e.data)) if v.lower() in text.lower()]
            ok = not leaks and "<data>" in text and hidden in text and "[graphics]" in text and "[memory]" in text
            report("LG5", ok, f"leaks: {leaks or 'none'}; the paths read <data> and {os.path.join(os.path.dirname(home), '<user>')}; the file has the system, memory and graphics lines")
    finally:
        e.close()


TESTS = {"LG2": lg2, "LG3": lg3, "LG4": lg4, "LG5": lg5}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
