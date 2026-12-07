#!/usr/bin/env python3
"""The history on this computer (docs/program-spec.md 34): HI3, HI4, HI7, HI8, HI9, HI10, HI11. Turns and answers are written
with histcheck.exe (the engine's own store code) until asking exists.

    python tools/engine/test/test_history.py [HI3 ...]
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import ROOT, WIN, Engine, key_at_rest, report, run, tool as checker  # noqa: E402

OUT = os.path.join(ROOT, "tools", "engine", "out")
MARK = "violet-harbor-7731"                         # a phrase no other file holds


def tool(*args):
    exe = os.path.join(OUT, "histcheck.exe") if WIN else checker("histcheck")   # build-linux.sh's on Linux (M5a)
    return subprocess.run([exe] + list(args), capture_output=True, text=True).stdout.strip()


def owner_engine():
    e = Engine().start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    r = c.call("id.owner.new")
    assert r.get("ok"), r
    return e, c


def write(e, conv, recs):
    """the records through histcheck, one JSON a line"""
    fd, p = tempfile.mkstemp(prefix="dn-hist-", suffix=".jsonl")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    try:
        return tool("write", e.data, conv, p)
    finally:
        os.remove(p)


def tree(t0):
    """a turn, its answer, an edit of the turn branching from the same parent, and that branch's answer"""
    return [
        {"t": "turn", "id": "a1", "parent": "", "time": t0 + 1, "text": "How is a model split? " + MARK},
        {"t": "answer", "id": "a2", "parent": "a1", "time": t0 + 2, "text": "Each computer holds some layers."},
        {"t": "edit", "id": "b1", "parent": "", "time": t0 + 3, "text": "How is a model split across computers?"},
        {"t": "answer", "id": "b2", "parent": "b1", "time": t0 + 4, "text": "Every computer holds a run of layers."},
    ]


def holds(root, needle):
    """every file of a folder that holds the bytes; a file the running engine keeps locked is passed over"""
    out = []
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            try:
                if needle in open(p, "rb").read():
                    out.append(os.path.relpath(p, root))
            except OSError:
                continue
    return out


def hi3():
    """a stored file is unreadable without the key: no marker in its bytes, and another key's open fails"""
    e, c = owner_engine()
    try:
        conv = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Split " + MARK})["r"]["conv"]
        wrote = write(e, conv, tree(int(time.time() * 1000)))
        raw = open(os.path.join(e.data, "history", conv + ".dnh"), "rb").read()
        plain = [s for s in (MARK, "layers", "Split") if s.encode() in raw]
        other = tool("wrongkey", e.data, conv)
        ok = wrote == "WROTE 4" and raw[:4] == b"DNH1" and not plain and other == "REFUSED"
        report("HI3", ok, f"{wrote}; the file {len(raw)} bytes, begins DNH1 {raw[:4] == b'DNH1'}; plain words in its bytes: {plain or 'none'}; opened with another key: {other}")
    finally:
        c.close()
        e.close()


def hi4():
    """the format round-trips: a tree with a branch, read back in time-then-id order with its parents"""
    e, c = owner_engine()
    try:
        conv = c.call("conv.new", {"model": "35B", "reach": "friends", "title": "Round trip"})["r"]["conv"]
        t0 = int(time.time() * 1000)
        recs = tree(t0)
        write(e, conv, list(reversed(recs)))           # written out of order: the store's order is time, then id
        g = c.call("conv.get", {"conv": conv})["r"]
        got = [(r["t"], r["id"], r["parent"], r.get("text")) for r in g["records"] if r["t"] != "meta"]
        want = [(r["t"], r["id"], r["parent"], r["text"]) for r in recs]
        meta = g["meta"]
        ok = got == want and meta["title"] == "Round trip" and meta["reach"] == "friends" and meta["records"] == 5
        report("HI4", ok, f"the four records back in order with their parents {got == want}; the meta: {meta['title']}, {meta['model']}, {meta['reach']}, {meta['records']} records")
    finally:
        c.close()
        e.close()


def hi7():
    """a marker phrase is found by conv.search and in no file of the data folder (no index on disk), nor the log"""
    e, c = owner_engine()
    try:
        conv = c.call("conv.new", {"model": "35B", "reach": "mine"})["r"]["conv"]
        write(e, conv, tree(int(time.time() * 1000)))
        hits = c.call("conv.search", {"q": MARK.upper()})["r"]["hits"]
        c.call("conv.list")
        tail = "\n".join(c.call("log.tail", {"lines": 1000})["r"]["lines"])
        found = holds(e.data, MARK.encode())
        ok = len(hits) == 1 and hits[0]["conv"] == conv and hits[0]["turn"] == "a1" and MARK in hits[0]["snippet"] and not found and MARK not in tail
        report("HI7", ok, f"search (in capitals) found {len(hits)} hit(s), its snippet '{hits[0]['snippet'] if hits else ''}'; the phrase in a file of the data folder: {found or 'none'}; in the log: {MARK in tail}")
    finally:
        c.close()
        e.close()


def hi8():
    """a damaged file is set aside and named, the others open; a last record cut short is dropped and the next write
    follows the last whole one"""
    e, c = owner_engine()
    try:
        bad = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Damaged"})["r"]["conv"]
        good = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Whole"})["r"]["conv"]
        cut = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Cut"})["r"]["conv"]
        t0 = int(time.time() * 1000)
        for cv in (bad, good, cut):
            write(e, cv, tree(t0))
        p = os.path.join(e.data, "history", bad + ".dnh")
        b = bytearray(open(p, "rb").read())
        b[60] ^= 0x01                                    # one bit inside the first record's sealed bytes
        open(p, "wb").write(bytes(b))
        tool("cut", e.data, cut, "7")
        l = c.call("conv.list")["r"]
        titles = sorted(x["title"] for x in l["convs"])
        aside = l["set_aside"]
        g = c.call("conv.get", {"conv": cut})["r"]
        n_cut = len(g["records"])
        c.call("conv.rename", {"conv": cut, "title": "Cut, then renamed"})
        g2 = c.call("conv.get", {"conv": cut})["r"]
        ok = titles == ["Cut", "Whole"] and aside == [bad + ".dnh.bad"] and n_cut == 4 and len(g2["records"]) == 5 and g2["meta"]["title"] == "Cut, then renamed"
        report("HI8", ok, f"a flipped bit: set aside as {aside}; the others open: {titles}; a record cut short: {n_cut} whole records read (of 5), then a rename: {len(g2['records'])} records, '{g2['meta']['title']}'")
    finally:
        c.close()
        e.close()


def hi9():
    """the ops: new, list, rename, pin, delete and restore through the bin, export md and json; a bin 31 days old
    erased at the start"""
    e, c = owner_engine()
    try:
        a = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "First"})["r"]["conv"]
        b = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Second"})["r"]["conv"]
        old = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Old"})["r"]["conv"]
        write(e, a, tree(int(time.time() * 1000)))
        c.call("conv.rename", {"conv": a, "title": "First, renamed"})
        c.call("conv.pin", {"conv": b, "on": True})
        order = [x["title"] for x in c.call("conv.list")["r"]["convs"]]
        c.call("conv.delete", {"conv": a})
        shown = [x["title"] for x in c.call("conv.list")["r"]["convs"]]
        binned = [x["title"] for x in c.call("conv.list", {"bin": True})["r"]["convs"] if x["binned"]]
        c.call("conv.restore", {"conv": a})
        back = [x["title"] for x in c.call("conv.list")["r"]["convs"]]
        md = c.call("conv.export", {"conv": a, "format": "md"})["r"]["text"]
        js = json.loads(c.call("conv.export", {"conv": a, "format": "json"})["r"]["text"])
        missing = c.call("conv.get", {"conv": "0" * 32})
        day = 86400 * 1000
        write(e, old, [{"t": "bin", "on": True, "time": int(time.time() * 1000) - 31 * day}])
        c.close()
        e.quit()
        e.start()
        c = e.chan()
        gone = not os.path.exists(os.path.join(e.data, "history", old + ".dnh"))
        left = sorted(x["title"] for x in c.call("conv.list", {"bin": True})["r"]["convs"])
        ok = (order == ["Second", "First, renamed", "Old"] and "First, renamed" not in shown and binned == ["First, renamed"]
              and "First, renamed" in back and md.startswith("# First, renamed") and "**You:**" in md and "**DeepNile:**" in md
              and len(js["records"]) == 8 and missing["err"]["code"] == "not_found" and gone and left == ["First, renamed", "Second"])
        report("HI9", ok, f"pinned first: {order}; deleted: hidden {('First, renamed' not in shown)}, in the bin {binned}; restored {('First, renamed' in back)}; md {md.splitlines()[0]!r}, json {len(js['records'])} records; a missing conversation: {missing['err']['code']}; 31 days in the bin, erased at the start: {gone}; left {left}")
    finally:
        c.close()
        e.close()


def hi10():
    """the history key: made with the owner, in the protected form; made at the start for an owner of round P8, but
    never anew over conversations it sealed"""
    e, c = owner_engine()
    try:
        kp = os.path.join(e.data, "keys", "history.key")
        raw = open(kp, "rb").read()
        prot = raw.startswith(b"DNK1D") and re.search(rb"[0-9a-f]{64}", raw) is None if WIN else key_at_rest(kp)   # Linux: E.9
        c.close()
        e.quit()
        os.rename(kp, kp + ".was")                    # an owner made by round P8: no history key, no conversations
        e.start()
        c = e.chan()
        remade = os.path.exists(kp)
        conv = c.call("conv.new", {"model": "35B", "reach": "mine"})["r"]["conv"]
        c.close()
        e.quit()
        os.remove(kp)                                  # the key lost while a conversation exists
        e.start()
        c = e.chan()
        not_remade = not os.path.exists(kp)
        r = c.call("conv.list")
        ok = prot and remade and conv and not_remade and r.get("err", {}).get("key") == "err.history_key"
        report("HI10", ok, f"made with the owner, protected (DNK1 'D', no hex) {prot}; made at the start for an owner without one {remade}; lost while a conversation exists: not made again {not_remade}, the list answers {r.get('err', {}).get('code')} {r.get('err', {}).get('key')}")
    finally:
        c.close()
        e.close()


def hi11():
    """a conversation's records in time-then-id order are the order they were written (34, H-I5): a hundred and one
    deletes and restores as fast as the channel takes them; a record an hour ahead of the clock, then a rename"""
    e, c = owner_engine()
    try:
        a = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Fast"})["r"]["conv"]
        for i in range(101):
            c.call("conv.delete" if i % 2 == 0 else "conv.restore", {"conv": a})
        recs = c.call("conv.get", {"conv": a})["r"]["records"]
        bins = [r["on"] for r in recs if r["t"] == "bin"]
        times = [r["time"] for r in recs]
        ties = sum(1 for i in range(len(times) - 1) if times[i] == times[i + 1])
        alternate = bins == [i % 2 == 0 for i in range(101)]
        rising = all(times[i] < times[i + 1] for i in range(len(times) - 1))
        binned = [x["title"] for x in c.call("conv.list", {"bin": True})["r"]["convs"] if x["binned"]]
        b = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Before"})["r"]["conv"]
        write(e, b, [{"t": "meta", "title": "Ahead", "time": int(time.time() * 1000) + 3600 * 1000}])
        c.call("conv.rename", {"conv": b, "title": "After"})
        title = [x["title"] for x in c.call("conv.list")["r"]["convs"] if x["conv"] == b]
        ok = alternate and rising and binned == ["Fast"] and title == ["After"]
        report("HI11", ok, f"101 deletes and restores: the bin records in the order written {alternate}, every time later than "
               f"the one before {rising} (same-millisecond neighbours: {ties}), in the bin at the end {binned}; "
               f"a rename after a record an hour ahead: {title}")
    finally:
        c.close()
        e.close()


TESTS = {"HI3": hi3, "HI4": hi4, "HI7": hi7, "HI8": hi8, "HI9": hi9, "HI10": hi10, "HI11": hi11}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
