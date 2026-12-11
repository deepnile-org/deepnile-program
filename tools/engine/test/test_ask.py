#!/usr/bin/env python3
"""Asking (docs/program-spec.md 52, part 3): AS1-AS13 and RP10, the engine's client of head-serve against fake_head.py,
on a profile made from the release's own with every binary the suite's Python (mt-node's role fake_node.py, the
member's fake_member.py, head-serve's fake_head.py), two test runs as part 2's (--test-runs, with their template) and a
head's file and layout put where the release's will be (AS-R1 is part 3b's). Windows and Linux.

    python tools/engine/test/test_ask.py [AS1 ...]
"""
import glob
import hashlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import ROOT, SYS, WIN, Engine, report, run, wait_for  # noqa: E402
from procenv import mono  # noqa: E402  (P82d: the clock the fakes write, comparable across processes)

HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.path.join(ROOT, "tools", "release", "profile.json")
PYBIN = os.path.dirname(os.path.abspath(sys.executable))
PYEXE = os.path.basename(sys.executable)
MODEL = "ab12cd34" * 8
MARK = "violet-lantern-6182 سؤال"          # a phrase no other file holds: the turn's
ANS = "orchid-answer-9417"                  # the fake head's answers carry it
RUNS = [{"model": MODEL, "name": "A test model", "run": [0, 2], "first": 1, "end": 6, "mb": 100, "common_mb": 10, "K": 4, "s0": 1, "last": 12, "positions": 2048},
        {"model": MODEL, "name": "A test model", "run": [2, 4], "first": 6, "end": 12, "mb": 100, "common_mb": 10, "K": 4, "s0": 1, "last": 12, "positions": 2048}]
ROOM = {"on_battery": False, "battery_pct": 90, "idle_s": 3600, "full_screen": False, "local_time": "12:00",
        "card_free_mb": -1, "ram_free_mb": 100000, "disk_free_mb": 100000}


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)
    os.replace(tmp, path)


def setup(head="normal", runs=None, tail=True, head_file=True, scale=0.05, head_start_s=None, member="normal", member_state=None, share=None):
    """an engine with the test profile, its runs, the head's file and layout, an owner and one conversation;
    head_start_s: the test profile's start_s for head-serve (a faster time scale leaves a Python start too little);
    share: the owner's sharing settings given before the agreement (section 56: a computer that does not share)"""
    e = prepare(head, runs, tail, head_file, scale, head_start_s, member, member_state)
    e.start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    e.mark_base = set()
    if share:   # at once after the agreement (offer.set waits for it): a member the agreement began is stopped before it runs, or soon after
        assert c.call("offer.set", share).get("ok")
        wait_for(lambda: not [x for x in c.call("state.get")["r"]["children"] if x["name"].startswith("member-")], 10)
        e.mark_base = set(glob.glob(os.path.join(e.marks, "member-*"))) | set(glob.glob(os.path.join(e.marks, "node-[0-9]*.json")))
        time.sleep(0.5)   # an open-ports the stopped member's going sent is before the base
        e.ports_base = len(ports_sent(e))
    assert c.call("id.owner.new").get("ok")
    conv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Asking"})["r"]["conv"]
    return e, c, conv


def head_files(e, tail=True):
    """the head's file and its layout where the release's will be (AS-R1)"""
    with open(e.head, "wb") as fh:
        fh.write(b"GGUF" + bytes(4092))
    lines = ["0 0 8 " + "1" * 32, "1 5 8 " + "2" * 32, "6 11 8 " + "3" * 32] + (["12 12 8 " + "4" * 32] if tail else [])
    body = "".join(x + "\n" for x in lines)
    with open(e.layout, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body + "layout " + hashlib.sha256(body.encode()).hexdigest()[:32] + "\n")


def prepare(head="normal", runs=None, tail=True, head_file=True, scale=0.05, head_start_s=None, member="normal", member_state=None):
    """the engine's folder and switches, not started (the window's suite, tools/app/test/test_talk.py, starts it too)"""
    e = Engine(scale=scale)
    p = json.load(open(REAL, encoding="utf-8"))
    for ch in p["children"]:
        if ch["role"] == "head-serve" and head_start_s:
            ch["start_s"] = head_start_s
        ch["binary"][SYS] = PYEXE
        if ch["role"] == "node":
            ch["argv"] = [os.path.join(HERE, "fake_node.py"), "normal", e.marks, ch["version"]]
        if ch["role"] == "member":
            ch["argv"] = [os.path.join(HERE, "fake_member.py"), member, e.marks, ch["version"]] + ch["argv"]
            if member_state:
                ch["state"] = member_state
        if ch["role"] == "head-serve":
            ch["argv"] = [os.path.join(HERE, "fake_head.py"), head, e.marks, ch["version"]] + ch["argv"]
    pf = os.path.join(e.base, "profile.json")
    write_json(pf, p)
    e.prof = p
    e.part = os.path.join(e.base, "run.gguf")
    with open(e.part, "wb") as fh:
        fh.write(b"GGUF" + bytes(4092))
    e.runs_file = os.path.join(e.base, "runs.json")
    write_json(e.runs_file, [dict(r, file=e.part) for r in (RUNS if runs is None else runs)])
    e.sensors_file = os.path.join(e.base, "sensors.json")
    write_json(e.sensors_file, ROOM)
    parts = os.path.join(e.data, "parts")
    os.makedirs(parts, exist_ok=True)
    e.head = os.path.join(parts, MODEL + "-head.gguf")
    e.layout = os.path.join(parts, MODEL + ".layout")
    if head_file:
        head_files(e, tail)
    e.extra = ["--profile", pf, "--bin", PYBIN, "--test-runs", e.runs_file, "--fake-sensors", e.sensors_file]
    return e


def quote(c, conv, text, **kw):
    return c.call("ask.quote", dict({"conv": conv, "text": text}, **kw))["r"]


def ready(c, conv, timeout=40):
    """the members up and ready: a quote that fits with nothing to load (section 56)"""
    return wait_for(lambda: (lambda q: q.get("fits") and not q.get("loads"))(quote(c, conv, "x")), timeout, 0.3)


def send(c, conv, text, parent=None):
    q = quote(c, conv, text)
    a = {"conv": conv, "text": text, "quote": q["quote"]}
    if parent is not None:
        a["parent"] = parent
    r = c.call("ask.send", a)
    return r, c.next_id


def collect(c, sub, timeout=15):
    """the events of one ask.send, up to its ask.end and the state after it"""
    got, t0 = [], time.time()
    while time.time() - t0 < timeout:
        m = c.wait_event(lambda x: x.get("sub") == sub, max(0.1, timeout - (time.time() - t0)))
        if not m:
            break
        got.append(m)
        if m["ev"] == "ask.state" and m["d"]["state"] in ("DONE", "STOPPED", "CUT", "FAILED"):
            break
    return got


def ends(evs):
    return [x["d"] for x in evs if x["ev"] == "ask.end"]


def heads(e):
    out = []
    for fn in sorted(glob.glob(os.path.join(e.marks, "head-[0-9]*.json")), key=os.path.getmtime):
        try:
            out.append(json.load(open(fn, encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return out


def head_ops(e, pid=None):
    fs = sorted(glob.glob(os.path.join(e.marks, "head-ops-*.jsonl")), key=os.path.getmtime)
    if pid is not None:
        fs = [f for f in fs if f.endswith(f"-{pid}.jsonl")]
    out = []
    for fn in fs:
        out += [json.loads(x) for x in open(fn, encoding="utf-8").read().splitlines() if x.strip()]
    return out


def stops(e):
    return {os.path.basename(f)[10:-4]: open(f, encoding="utf-8").read().split("\n")[0] for f in glob.glob(os.path.join(e.marks, "head-stop-*.txt"))}


def doors(e):
    """each fake member's door, by its first layer"""
    out = {}
    for fn in glob.glob(os.path.join(e.marks, "member-[0-9]*.json")):
        w = json.load(open(fn, encoding="utf-8"))["words"]
        out[int(w[2])] = int(w[3])
    return out


def records(c, conv):
    return c.call("conv.get", {"conv": conv})["r"]["records"]


def head_children(c):
    return [x for x in c.call("state.get")["r"]["children"] if x["name"].startswith("head-")]


def as1():
    """a quote fits; a send: the open's every field, the head's environment the profile's, the events, the records"""
    e, c, conv = setup()
    try:
        ok_ready = ready(c, conv)
        q = quote(c, conv, MARK)
        r, sub = send(c, conv, MARK)
        evs = collect(c, sub)
        kinds = [x["ev"] + (":" + x["d"]["state"] if x["ev"] == "ask.state" else "") for x in evs]
        want = ["ask.state:CHOOSING", "ask.state:STREAMING", "ask.chain", "ask.words", "ask.words", "ask.words", "ask.end", "ask.state:DONE"]
        ops = head_ops(e)
        op = ops[0] if ops else {}
        d = doors(e)
        members_want = [[{"addr": f"127.0.0.1:{d.get(1)}", "own": True, "friend": False, "relay": False}],
                        [{"addr": f"127.0.0.1:{d.get(6)}", "own": True, "friend": False, "relay": False}]]
        fields = (op.get("op") == "open" and os.path.normcase(op.get("model", "")) == os.path.normcase(e.head) and op.get("split") == 1 and
                  os.path.normcase(op.get("layout", "")) == os.path.normcase(e.layout) and op.get("cuts") == [6] and op.get("tail") == 12 and
                  op.get("reach") == "mine" and op.get("tier") is None and op.get("choose") is ("MT_BLOCK_CARDS" in [x for x in e.prof["children"] if x["role"] == "head-serve"][0]["env"]) and op.get("members") == members_want and
                  op.get("resume") is None)
        turn_ok = len(ops) >= 2 and ops[1] == {"op": "turn", "text": MARK}
        hs = heads(e)
        env = hs[0]["env"] if hs else {}
        role = [x for x in e.prof["children"] if x["role"] == "head-serve"][0]
        norm = (lambda n: n.upper()) if WIN else (lambda n: n)
        be = e.prof["base_env"][SYS]
        out232 = {"MT_BLOCK_HEAD_NGL", "MT_BLOCK_CPU_ONLY"}   # decision 232's, left out while the owner uses the card (a29f55f)
        names = {norm(n) for n in be["pass"] if n in os.environ} | {norm(n) for n in be.get("set", {})} | {norm(n) for n in role["env"] if n not in out232 and n != "MT_BLOCK_NODE_CTL" and n != "MT_BLOCK_NODE_CTL_TOKEN"}
        have = {norm(n) for n in env} - {norm("MT_BLOCK_NODE_CTL"), norm("MT_BLOCK_NODE_CTL_TOKEN")}
        tail_env = env.get("MT_BLOCK_TAIL") == "12" if "MT_BLOCK_TAIL" in role["env"] else "MT_BLOCK_TAIL" not in env   # the fallback left the profile in 2297a29
        env_ok = have == names and tail_env and env.get("MT_BLOCK_EXAM") == "0" and \
            os.path.normcase(env.get("MT_BLOCK_STATUS_OUT", "")) == os.path.normcase(os.path.join(e.data, "run", "head-1.status"))
        recs = records(c, conv)
        turn = [x for x in recs if x["t"] == "turn"]
        ans = [x for x in recs if x["t"] == "answer"]
        text = f"A1 {ANS} {len(MARK.encode())}"
        rec_ok = (len(turn) == 1 and turn[0]["text"] == MARK and len(ans) == 1 and ans[0]["text"] == text and ans[0]["parent"] == turn[0]["id"] and
                  ans[0]["id"] == r["r"]["answer"] and ans[0]["reason"] == "done" and ans[0]["words"] == 3)
        chain = [x["d"] for x in evs if x["ev"] == "ask.chain"]
        chain_ok = bool(chain) and chain[0]["own"] == 2 and chain[0]["members"] == 2 and chain[0]["friends"] == 0 and chain[0]["relay"] is False
        ok = bool(ok_ready) and q.get("fits") and q["positions"] == {"used": 0, "limit": 2048} and r.get("ok") and kinds == want and fields and turn_ok and env_ok and rec_ok and chain_ok
        report("AS1", ok, f"fits {q.get('fits')} {q.get('positions')}; events {kinds == want} ({kinds}); the open's fields {fields} ({ {k: v for k, v in op.items() if k != 'members'} }); "
               f"members {op.get('members') == members_want}; the turn {turn_ok}; the environment the profile's {env_ok} (more {sorted(have - names)}, missing {sorted(names - have)}); "
               f"the records {rec_ok}; the chain {chain_ok}")
    finally:
        c.close(); e.close()


def as2():
    """a second turn: the same head, no resume; its turn follows the first answer"""
    e, c, conv = setup()
    try:
        ready(c, conv)
        r1, s1 = send(c, conv, "first")
        collect(c, s1)
        r2, s2 = send(c, conv, "second")
        evs = collect(c, s2)
        hs = heads(e)
        ops = head_ops(e)
        recs = records(c, conv)
        t2 = [x for x in recs if x["t"] == "turn" and x["text"] == "second"]
        a2 = [x for x in recs if x["t"] == "answer" and x["id"] == r2["r"]["answer"]]
        ok = (len(hs) == 1 and [o["op"] for o in ops] == ["open", "turn", "turn"] and ends(evs) and ends(evs)[0]["reason"] == "done" and
              t2 and t2[0]["parent"] == r1["r"]["answer"] and a2 and a2[0]["text"] == f"A2 {ANS} 6")
        report("AS2", ok, f"heads {len(hs)}; its ops {[o['op'] for o in ops]}; the second turn follows the first answer: {bool(t2) and t2[0]['parent'] == r1['r']['answer']}; "
               f"its answer {a2[0]['text'] if a2 else None}")
    finally:
        c.close(); e.close()


def as3():
    """a retract inside an answer (an Arabic word: characters, not bytes) and one into the earlier answer (AS-I1)"""
    e, c, conv = setup("retract")
    try:
        ready(c, conv)
        r1, s1 = send(c, conv, "one")
        ev1 = collect(c, s1)
        r2, s2 = send(c, conv, "two")
        ev2 = collect(c, s2)
        recs = records(c, conv)
        a1 = r1["r"]["answer"]; a2 = r2["r"]["answer"]
        first = [x for x in recs if x["t"] == "answer" and x["id"] == a1]
        repl = [x for x in recs if x["t"] == "answer" and x.get("replaces") == a1]
        second = [x for x in recs if x["t"] == "answer" and x["id"] == a2]
        md = c.call("conv.export", {"conv": conv, "format": "md"})["r"]["text"]
        rets = [x for x in ev1 + ev2 if x["ev"] == "ask.retract"]
        ok = (first and first[0]["text"] == "alpha gamma" and repl and repl[0]["text"] == "alpha delta" and second and second[0]["text"] == " FOUR" and
              len(rets) == 2 and "alpha delta" in md and "gamma" not in md and " FOUR" in md)
        report("AS3", ok, f"the first answer at its end {first[0]['text'] if first else None!r}, then replaced by {repl[0]['text'] if repl else None!r}; "
               f"the second {second[0]['text'] if second else None!r}; retracts told {len(rets)}; the export takes the replacement: {'alpha delta' in md and 'gamma' not in md}")
    finally:
        c.close(); e.close()


def as4():
    """ask.stop: STOPPED, the words so far kept, the head kept; a second send while one streams: busy"""
    e, c, conv = setup("slow")
    try:
        ready(c, conv)
        r, sub = send(c, conv, "a long one")
        w = wait_for(lambda: len([x for x in c.events if x.get("sub") == sub and x["ev"] == "ask.words"]) >= 3 or c.wait_event(lambda x: False, 0.1), 10)
        q = quote(c, conv, "again")
        busy = c.call("ask.send", {"conv": conv, "text": "again", "quote": q["quote"]})
        st = c.call("ask.stop", {"answer": r["r"]["answer"]})
        evs = collect(c, sub)
        recs = records(c, conv)
        a = [x for x in recs if x["t"] == "answer" and x["id"] == r["r"]["answer"]]
        hs = heads(e)
        alive = bool(head_children(c)) and head_children(c)[0]["state"] == "up"
        stopped = [o for o in head_ops(e) if o.get("op") == "stop"]
        ok = (busy.get("err", {}).get("code") == "busy" and st.get("ok") and ends(evs) and ends(evs)[0]["reason"] == "stopped" and evs[-1]["d"]["state"] == "STOPPED" and
              a and a[0]["reason"] == "stopped" and a[0]["text"].startswith(" w0 w1") and len(hs) == 1 and alive and stopped)
        report("AS4", ok, f"a second send: {busy.get('err', {}).get('code')}; stop {st.get('ok')}; the end {ends(evs)[0]['reason'] if ends(evs) else None}; "
               f"the record {a[0]['reason'] if a else None} with {len(a[0]['text'].split()) if a else 0} words; the head kept: {alive} ({len(hs)} started); its stop op: {bool(stopped)}")
    finally:
        c.close(); e.close()


def as5():
    """an end with a code (lost): FAILED; the next turn's new head resumes the conversation"""
    e, c, conv = setup("endcode")
    try:
        ready(c, conv)
        r1, s1 = send(c, conv, "first " + MARK)
        ev1 = collect(c, s1)
        gone = wait_for(lambda: not head_children(c), 10)
        r2, s2 = send(c, conv, "second")
        collect(c, s2)
        hs = heads(e)
        opens = [o for o in head_ops(e) if o.get("op") == "open"]
        res = opens[1].get("resume") if len(opens) > 1 else None
        e1 = ends(ev1)
        ok = (e1 and e1[0]["reason"] == "failed" and e1[0].get("code") == "lost" and ev1[-1]["d"]["state"] == "FAILED" and bool(gone) and len(hs) == 2 and
              res == [{"user": "first " + MARK, "answer": "partial"}])
        report("AS5", ok, f"the end {e1[0] if e1 else None}; the head gone {bool(gone)}; heads {len(hs)}; the second's resume {res}")
    finally:
        c.close(); e.close()


def rp10():
    """a conversation child's end is not started again by the supervisor (E4)"""
    e, c, conv = setup("endcode")
    try:
        ready(c, conv)
        r, sub = send(c, conv, "one")
        collect(c, sub)
        gone = wait_for(lambda: not head_children(c), 10)
        time.sleep(3)
        hs = heads(e)
        log = e.log()
        ok = bool(gone) and len(hs) == 1 and not head_children(c) and "DROPPED head-1: its conversation's head ended" in log and "AGAIN head-1" not in log
        report("RP10", ok, f"dropped {bool(gone)}; started {len(hs)} time(s) in 3 s after its end; started again: {'AGAIN head-1' in log}")
    finally:
        c.close(); e.close()


def as6():
    """the refusals: members not up yet, the reach network, a quote of another text, a quote used twice, the memory; no
    head's file; runs that do not tile"""
    e, c, conv = setup()
    out = []
    try:
        early = quote(c, conv, "x")   # section 56: members starting are waited for, not a refusal
        out.append(("members starting: fits, loads", early.get("fits") is True and early.get("loads") is True, (early.get("fits"), early.get("loads"))))
        ready(c, conv)
        out.append(("reach network", quote(c, conv, "x", reach="network").get("why") == "reach", quote(c, conv, "x", reach="network").get("why")))
        q = quote(c, conv, "this")
        other = c.call("ask.send", {"conv": conv, "text": "that", "quote": q["quote"]})
        out.append(("a quote of another text", other.get("err", {}).get("d", {}).get("why") == "quote", other.get("err")))
        good = c.call("ask.send", {"conv": conv, "text": "this", "quote": q["quote"]})
        sub = c.next_id
        collect(c, sub)
        twice = c.call("ask.send", {"conv": conv, "text": "this", "quote": q["quote"]})
        out.append(("a quote used twice", good.get("ok") and twice.get("err", {}).get("d", {}).get("why") == "quote", twice.get("err")))
        write_json(e.sensors_file, dict(ROOM, ram_free_mb=1000))
        mem = wait_for(lambda: quote(c, conv, "x").get("why") == "memory", 5)
        out.append(("the memory", bool(mem), quote(c, conv, "x").get("why")))
        noq = c.call("ask.send", {"conv": conv, "text": "x"})
        out.append(("no quote", noq.get("err", {}).get("code") == "bad_request", noq.get("err")))
    finally:
        c.close(); e.close()
    for name, kw in (("no head's file", {"head_file": False}), ("runs that do not tile", {"runs": RUNS[:1]}),
                     ("no member may run here", {"member_state": "in_progress"})):
        e, c, conv = setup(**kw)
        try:
            want = "head" if "head" in name else "units" if "tile" in name else "members"
            time.sleep(2)
            w = quote(c, conv, "x").get("why")
            q = quote(c, conv, "x")
            s = c.call("ask.send", {"conv": conv, "text": "x", "quote": q["quote"]})
            out.append((name, w == want and s.get("err", {}).get("code") == "not_available" and s["err"]["d"].get("why") == want, (w, s.get("err"))))
        finally:
            c.close(); e.close()
    report("AS6", all(x[1] for x in out), "; ".join(f"{n}: {'refused' if ok else 'NOT as said'} ({w})" for n, ok, w in out))


def as7():
    """a head whose version differs: stopped, the answer failed version, DEGRADED, no head after it"""
    e, c, conv = setup("oldver")
    try:
        ready(c, conv)
        r, sub = send(c, conv, "one")
        evs = collect(c, sub)
        en = ends(evs)
        time.sleep(1.5)
        st = c.call("state.get")["r"]["engine"]
        why = quote(c, conv, "x").get("why")
        ok = en and en[0]["reason"] == "failed" and en[0].get("code") == "version" and st["state"] == "DEGRADED" and "v0.0.0" in st.get("what", "") and why == "profile" and len(heads(e)) == 1
        report("AS7", ok, f"the end {en[0] if en else None}; the engine {st['state']} ({st.get('what')}); a quote after it: {why}; heads {len(heads(e))}")
    finally:
        c.close(); e.close()


def as8():
    """no ready within start_s: stopped, the answer failed start, its status file gone (AS-I6)"""
    e, c, conv = setup("noready")
    try:
        ready(c, conv)
        r, sub = send(c, conv, "one")
        status = os.path.join(e.data, "run", "head-1.status")
        t0 = time.time()
        evs = collect(c, sub, 20)
        took = time.time() - t0
        en = ends(evs)
        gone = wait_for(lambda: not head_children(c), 10)
        st = stops(e)
        ok = en and en[0]["reason"] == "failed" and en[0].get("code") == "start" and bool(gone) and not os.path.exists(status) and list(st.values()) in (["close"], ["eof"])
        report("AS8", ok, f"the end {en[0] if en else None} after {took:.1f} s (start_s 60 x 0.05); the head gone {bool(gone)}; its status file left: {os.path.exists(status)}; it ended by {list(st.values())}")
    finally:
        c.close(); e.close()


def as9():
    """exit 6 in the middle of an answer: not_available; its status file gone"""
    e, c, conv = setup("exit6")
    try:
        ready(c, conv)
        r, sub = send(c, conv, "one")
        evs = collect(c, sub)
        en = ends(evs)
        gone = wait_for(lambda: not head_children(c), 10)
        a = [x for x in records(c, conv) if x["t"] == "answer"]
        ok = (en and en[0]["reason"] == "failed" and en[0].get("code") == "not_available" and en[0]["words"] == 1 and en[0]["positions"]["limit"] == 2048 and
              bool(gone) and not os.path.exists(os.path.join(e.data, "run", "head-1.status")) and a and a[0]["text"] == "half")
        report("AS9", ok, f"the end {en[0] if en else None}; the head gone {bool(gone)}; the record kept what came: {a[0]['text'] if a else None!r}")
    finally:
        c.close(); e.close()


def holds(root, needle):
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


def as10():
    """no word of a turn or an answer in the engine's files: its logs, its run folder, its state (AS-I3); the history
    holds them sealed"""
    e, c, conv = setup()
    try:
        ready(c, conv)
        r, sub = send(c, conv, MARK)
        collect(c, sub)
        st = json.dumps(c.call("state.get")["r"], ensure_ascii=False)
        c.call("diag.make")
        found = holds(e.data, MARK.encode()) + holds(e.data, ANS.encode())
        ok = not found and MARK not in st and ANS not in st and "a line that is not an event" not in e.log()
        report("AS10", ok, f"files of the engine's data holding the turn or the answer: {found or 'none'}; in state.get: {MARK in st or ANS in st}")
    finally:
        c.close(); e.close()


def as11():
    """a head idle past its time (600 s x 0.02): closed; the next turn's head resumes (the test profile gives head-serve
    150 s to start, 3 s at this scale: its 60 s are 1.2 s here, which a Python start under load can pass)"""
    e, c, conv = setup(scale=0.02, head_start_s=150)
    try:
        ready(c, conv)
        r, sub = send(c, conv, "first")
        collect(c, sub)
        closed = wait_for(lambda: list(stops(e).values()) == ["close"], 25)
        gone = wait_for(lambda: not head_children(c), 5)
        r2, s2 = send(c, conv, "second")
        evs = collect(c, s2)
        opens = [o for o in head_ops(e) if o.get("op") == "open"]
        res = opens[1].get("resume") if len(opens) > 1 else None
        ok = bool(closed) and bool(gone) and len(heads(e)) == 2 and res == [{"user": "first", "answer": f"A1 {ANS} 5"}] and ends(evs) and ends(evs)[0]["reason"] == "done"
        report("AS11", ok, f"closed after its idle time: {bool(closed)}; heads {len(heads(e))}; the second's resume {res}; its end {ends(evs)[0] if ends(evs) else None}")
    finally:
        c.close(); e.close()


def as12():
    """another conversation while one's head waits: the first closed, one head at a time (AS-I2)"""
    e, c, conv = setup()
    try:
        ready(c, conv)
        r, sub = send(c, conv, "in the first")
        collect(c, sub)
        conv2 = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Another"})["r"]["conv"]
        r2, s2 = send(c, conv2, "in the second")
        evs = collect(c, s2)
        hs = heads(e)
        st = stops(e)
        live = wait_for(lambda: len(head_children(c)) == 1, 10)
        opens = [o for o in head_ops(e) if o.get("op") == "open"]
        ok = len(hs) == 2 and list(st.values()) == ["close"] and bool(live) and ends(evs) and ends(evs)[0]["reason"] == "done" and len(opens) == 2 and opens[1].get("resume") is None
        report("AS12", ok, f"heads started {len(hs)}; the first ended by {list(st.values())}; heads running {len(head_children(c))}; the second's resume {opens[1].get('resume') if len(opens) > 1 else '?'}")
    finally:
        c.close(); e.close()


def as13():
    """a turn refused too_long: FAILED with the figures, the head kept for the next turn"""
    e, c, conv = setup("toolong")
    try:
        ready(c, conv)
        r1, s1 = send(c, conv, "a long one")
        ev1 = collect(c, s1)
        r2, s2 = send(c, conv, "short")
        ev2 = collect(c, s2)
        e1, e2 = ends(ev1), ends(ev2)
        ok = (e1 and e1[0]["reason"] == "failed" and e1[0].get("code") == "too_long" and e1[0].get("need") == 5000 and e1[0]["positions"]["limit"] == 2048 and
              e2 and e2[0]["reason"] == "done" and len(heads(e)) == 1)
        report("AS13", ok, f"the first {e1[0] if e1 else None}; the second {e2[0]['reason'] if e2 else None}; heads {len(heads(e))}")
    finally:
        c.close(); e.close()


def as14():
    """section 53: a quote with no conversation (a new one's view): fits once the chain is there; the model given"""
    e, c, conv = setup()
    try:
        early = c.call("ask.quote", {"conv": "", "text": "x", "model": MODEL, "reach": "mine"})["r"]
        ready(c, conv)
        q = c.call("ask.quote", {"conv": "", "text": "x", "model": MODEL, "reach": "mine"})["r"]
        none = c.call("ask.quote", {"conv": "", "text": "x", "reach": "mine"})["r"]
        sent = c.call("ask.send", {"conv": "", "text": "x", "quote": q["quote"]})
        ok = early.get("fits") is True and early.get("loads") is True and q.get("fits") is True and q.get("loads") is False and none.get("why") == "model" and \
            sent.get("err", {}).get("code") == "not_found"
        report("AS14", ok, f"before the members: fits {early.get('fits')}, loads {early.get('loads')} (section 56); after: fits {q.get('fits')}, loads {q.get('loads')}; "
               f"no model: {none.get('why')}; a send with no conversation: {sent.get('err', {}).get('code')}")
    finally:
        c.close(); e.close()


def as15():
    """section 53 (9.4): while an answer comes, conv.get and ask.watch's reply carry its text so far; the events after
    ask.watch's reply make the rest, and the whole is the record's"""
    e, c, conv = setup("slow")
    try:
        ready(c, conv)
        r, sub = send(c, conv, "a long one")
        wait_for(lambda: len([x for x in c.events if x.get("sub") == sub and x["ev"] == "ask.words"]) >= 4 or c.wait_event(lambda x: False, 0.1), 10)
        c2 = e.chan()
        g = c2.call("conv.get", {"conv": conv})["r"].get("streaming")
        w = c2.call("ask.watch", {"conv": conv})
        wsub = c2.next_id
        so_far = (w["r"].get("streaming") or {}).get("text", "")
        wait_for(lambda: len([x for x in c2.events if x.get("sub") == wsub and x["ev"] == "ask.words"]) >= 2 or c2.wait_event(lambda x: False, 0.1), 10)
        c.call("ask.stop", {"answer": r["r"]["answer"]})
        evs = collect(c2, wsub)
        rest = "".join(x["d"]["text"] for x in evs if x["ev"] == "ask.words")
        a = [x for x in records(c, conv) if x["t"] == "answer" and x["id"] == r["r"]["answer"]]
        ok = bool(g) and g["answer"] == r["r"]["answer"] and so_far.startswith(" w0") and len(rest) > 0 and a and (so_far + rest) == a[0]["text"] and \
            c2.call("conv.get", {"conv": conv})["r"].get("streaming") is None
        report("AS15", ok, f"conv.get's streaming: {bool(g)}; ask.watch's text so far {len(so_far)} characters, then {len(rest)} by events; "
               f"the whole the record's: {bool(a) and (so_far + rest) == a[0]['text']}")
        c2.close()
    finally:
        c.close(); e.close()


# ---- section 56: asking on a computer that does not share (LA-E1 to LA-E4)
OFF = {"on": False}                       # sharing off: the offer says public false
NOBLOCK = {"roles": "relay,verifier"}     # "Hold parts of models" off, sharing on: public true


def members(c):
    return [x for x in c.call("state.get")["r"]["children"] if x["name"].startswith("member-")]


def member_marks(e):
    """the members started since the case's sharing was set (setup's mark_base)"""
    return [f for f in glob.glob(os.path.join(e.marks, "member-[0-9]*.json")) if f not in getattr(e, "mark_base", set())]


def ports_sent(e):
    """the lists the fake node took by open-ports, in the order of the monotonic clock"""
    out = []
    for fn in glob.glob(os.path.join(e.marks, "node-ports-*.txt")):
        for line in open(fn, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return sorted(out, key=lambda x: x["mono"])


def doors_given(e):
    """every door the fake node was ever given (by its start's --open-ports or by open-ports)"""
    got = set()
    for x in ports_sent(e)[getattr(e, "ports_base", 0):]:   # since the case's sharing was set
        got |= {int(p) for p in x["list"].split(",") if p.strip().isdigit()}
    for fn in [f for f in glob.glob(os.path.join(e.marks, "node-[0-9]*.json")) if f not in getattr(e, "mark_base", set())]:
        a = json.load(open(fn, encoding="utf-8"))["argv"]
        if "--open-ports" in a:
            got |= {int(p) for p in a[a.index("--open-ports") + 1].split(",") if p.strip().isdigit()}
    return got


def states(evs):
    return [x["d"]["state"] for x in evs if x["ev"] == "ask.state"]


def loads_and_answers(name, share):
    e, c, conv = setup(share=share)
    try:
        time.sleep(1.5)
        none_at_start = not members(c) and not member_marks(e)
        q = quote(c, conv, MARK)
        r, sub = send(c, conv, MARK)
        evs = collect(c, sub, 30)
        st = states(evs)
        d = doors(e)
        op = next((o for o in head_ops(e) if o.get("op") == "open"), {})
        want_members = [[{"addr": f"127.0.0.1:{d.get(1)}", "own": True, "friend": False, "relay": False}],
                        [{"addr": f"127.0.0.1:{d.get(6)}", "own": True, "friend": False, "relay": False}]]
        ms = members(c)
        for_ask = len(ms) == 2 and all(m["member"]["for_ask"] for m in ms)
        q2 = quote(c, conv, "again")
        r2, s2 = send(c, conv, "again")
        ev2 = collect(c, s2)
        same = len(member_marks(e)) == 2 and "LOADING" not in states(ev2) and ends(ev2) and ends(ev2)[0]["reason"] == "done"
        given = doors_given(e) & set(d.values())
        sn = share_now(c)
        cards = sorted(json.load(open(f, encoding="utf-8"))["env"].get("MT_BLOCK_CARD_OUT", "-") for f in member_marks(e))   # LA-R1's {card_out}
        return e, c, conv, {
            "none at the start": none_at_start,
            "quote fits, loads": q.get("fits") is True and q.get("loads") is True,
            "LOADING, CHOOSING, STREAMING, DONE": st[:2] == ["LOADING", "CHOOSING"] and st[-1] == "DONE" and "STREAMING" in st,
            "the open names the members' doors": op.get("members") == want_members,
            "members for asking": for_ask,
            "a second turn: no load": q2.get("loads") is False and same,
            "_given": given, "_share": sn, "_states": st, "_cards": cards}
    except Exception:
        c.close(); e.close()
        raise


def share_now(c):
    rid = c.next_id + 1
    c.call("share.watch")
    ev = c.wait_event(lambda m: m.get("ev") == "share.now" and m.get("sub") == rid, 5)
    return ev["d"] if ev else {}


def as16():
    """sharing off: no member until a question; LOADING, the members, then the head; their doors given to mt-node
    (the offer says public false: own and friends only, LA-I3); a second turn loads nothing"""
    e, c, conv, out = loads_and_answers("AS16", OFF)
    try:
        d = doors(e)
        out["the doors given to mt-node (public false)"] = out["_given"] == set(d.values()) and len(d) == 2
        want = sorted(os.path.normcase(os.path.join(e.data, "D", "own", x)) for x in ("1-5.card", "6-11.card"))
        out["their cards (public false: written)"] = sorted(os.path.normcase(x) for x in out["_cards"]) == want if "card_out" in json.dumps(e.prof) else True
        ok = all(v for k, v in out.items() if not k.startswith("_"))
        report("AS16", ok, "; ".join(f"{k}: {v}" for k, v in out.items() if not k.startswith("_")) + f"; states {out['_states']}")
    finally:
        c.close(); e.close()


def as17():
    """"Hold parts of models" off, sharing on: the same, but the doors never given to mt-node (public true: this computer
    alone, LA-I3); share.now's working false (LA-E2)"""
    e, c, conv, out = loads_and_answers("AS17", NOBLOCK)
    try:
        out["the doors never given to mt-node (public true)"] = not out["_given"]
        out["share.now: not working"] = out["_share"].get("working") is False
        out["no card (public true: LA-R1)"] = all(x in ("", "-") for x in out["_cards"]) if "card_out" in json.dumps(e.prof) else True
        ok = all(v for k, v in out.items() if not k.startswith("_"))
        report("AS17", ok, "; ".join(f"{k}: {v}" for k, v in out.items() if not k.startswith("_")) + f"; states {out['_states']}")
    finally:
        c.close(); e.close()


def as18():
    """the members go back: 600 s (x 0.03) after the last answer the head is closed and the members stopped (LA-I1);
    a turn after it loads them again"""
    e, c, conv = setup(scale=0.03, head_start_s=150, share=OFF)
    try:
        r, sub = send(c, conv, "first")
        evs = collect(c, sub, 30)
        t_end = mono()
        up = len(members(c)) == 2
        early = wait_for(lambda: not members(c), 9)   # 9 s of the 18: still there
        gone = wait_for(lambda: not members(c) and not head_children(c), 30)
        waited = mono() - t_end
        stopped = len([f for f in glob.glob(os.path.join(e.marks, "member-stop-*.txt")) if f not in e.mark_base]) == 2
        r2, s2 = send(c, conv, "second")
        ev2 = collect(c, s2, 30)
        again = states(ev2)[:1] == ["LOADING"] and ends(ev2) and ends(ev2)[0]["reason"] == "done" and len(member_marks(e)) == 4
        ok = ends(evs) and ends(evs)[0]["reason"] == "done" and up and not early and bool(gone) and 14 <= waited <= 30 and stopped and again
        report("AS18", ok, f"the first done with 2 members; still there at 9 s: {not early}; gone (members and head) {bool(gone)} after {waited:.1f} s "
               f"(600 s x 0.03 = 18 s); both stopped by their signal: {stopped}; the next turn loads again and is answered: {again} ({states(ev2)})")
    finally:
        c.close(); e.close()


def as19():
    """a member that never opens its door: the answer fails `load` (why members) within its time, no head started (LA-I5)"""
    e, c, conv = setup(member="never", share=OFF)
    try:
        q = quote(c, conv, "x")
        t0 = mono()
        r, sub = send(c, conv, "x")
        evs = collect(c, sub, 30)
        took = mono() - t0
        en = ends(evs)
        rec = [x for x in records(c, conv) if x["t"] == "answer"]
        # its time: the member role's start_s (120) and 30 + 2 x 100/100, the larger, + 60 = 180 s x 0.05 = 9 s
        ok = (q.get("loads") is True and en and en[0]["reason"] == "failed" and en[0].get("code") == "load" and en[0].get("why") == "members" and
              7 <= took <= 16 and not heads(e) and states(evs) == ["LOADING", "FAILED"] and rec and rec[0].get("code") == "load" and rec[0].get("why") == "members")
        report("AS19", ok, f"its end {en[0] if en else None} after {took:.1f} s (9 s); heads started {len(heads(e))}; states {states(evs)}; the record's code {rec[0].get('code') if rec else None}")
    finally:
        c.close(); e.close()


def as20():
    """ask.watch while loading: streaming.state LOADING; ask.stop while loading: stopped with no word, no head started"""
    e, c, conv = setup(member="slow", share=OFF)
    try:
        r, sub = send(c, conv, "x")
        c2 = e.chan()
        w = c2.call("ask.watch", {"conv": conv})
        sm = (w.get("r") or {}).get("streaming") or {}
        g = c2.call("conv.get", {"conv": conv})["r"].get("streaming") or {}
        st = c.call("ask.stop", {"answer": r["r"]["answer"]})
        evs = collect(c, sub, 10)
        time.sleep(3)   # the members ready by now: still no head
        en = ends(evs)
        rec = [x for x in records(c, conv) if x["t"] == "answer"]
        ok = (sm.get("state") == "LOADING" and g.get("state") == "LOADING" and st.get("ok") and en and en[0]["reason"] == "stopped" and en[0]["words"] == 0 and
              not heads(e) and not head_children(c) and rec and rec[0]["reason"] == "stopped" and states(evs) == ["LOADING", "STOPPED"])
        report("AS20", ok, f"ask.watch's streaming {sm}; conv.get's state {g.get('state')}; the stop {st.get('ok')}; its end {en[0] if en else None}; "
               f"heads started {len(heads(e))}; states {states(evs)}")
        c2.close()
    finally:
        c.close(); e.close()


def as21():
    """with "Hold parts of models" off, a member for asking runs; the role turned on: kept, not started again, its door
    given; off again: for asking, its door taken back, and stopped 600 s (x 0.03) after the last answer"""
    e, c, conv = setup(scale=0.03, head_start_s=150, share=NOBLOCK)
    try:
        r, sub = send(c, conv, "x")
        collect(c, sub, 30)
        d = set(doors(e).values())
        before = doors_given(e) & d
        c.call("offer.set", {"roles": "block,relay,verifier"})
        kept = wait_for(lambda: (lambda ms: len(ms) == 2 and not any(m["member"]["for_ask"] for m in ms))(members(c)), 5)
        given = wait_for(lambda: (ports_sent(e) and set(int(p) for p in ports_sent(e)[-1]["list"].split(",") if p.isdigit()) == d), 5)
        same = len(member_marks(e)) == 2
        t_off = mono()
        c.call("offer.set", {"roles": "relay,verifier"})
        back = wait_for(lambda: (lambda ms: len(ms) == 2 and all(m["member"]["for_ask"] for m in ms))(members(c)), 5)
        taken = wait_for(lambda: ports_sent(e) and ports_sent(e)[-1]["list"] in ("", "-"), 5)
        gone = wait_for(lambda: not members(c), 30)
        ok = not before and bool(kept) and bool(given) and same and bool(back) and bool(taken) and bool(gone) and len(member_marks(e)) == 2
        report("AS21", ok, f"doors given while for asking: {sorted(before)}; kept {bool(kept)}, given {bool(given)}, not started again {same}; "
               f"for asking again {bool(back)}, taken back {bool(taken)}; stopped {bool(gone)} {mono() - t_off:.1f} s after the switch")
    finally:
        c.close(); e.close()


def as22():
    """a computer that does not share, on battery under its floor (7.4's BATTERY): since P42 (LA-E3 gone) the offer's
    stop_now true, its why BATTERY; the answer comes (the fake member reads no offer: that its own head is served past
    stop_now is mt-block v2.145's, member-offer-spec 19, shown by the network's test_own)"""
    e, c, conv = setup(share=OFF)
    try:
        write_json(e.sensors_file, dict(ROOM, on_battery=True, battery_pct=10))
        why = wait_for(lambda: c.call("offer.why")["r"].get("reason") == "BATTERY", 5)
        r, sub = send(c, conv, "x")
        evs = collect(c, sub, 30)
        off = json.load(open(os.path.join(e.data, "keys", "device.key.offer"), encoding="utf-8"))
        g = {"why": c.call("offer.why")["r"].get("reason")}
        ok = bool(why) and g["why"] == "BATTERY" and ends(evs) and ends(evs)[0]["reason"] == "done" and off.get("stop_now") is True and off.get("places") == 1 and off.get("public") is False
        report("AS22", ok, f"the answer {ends(evs)[0]['reason'] if ends(evs) else None}; the offer: stop_now {off.get('stop_now')}, places {off.get('places')}, "
               f"public {off.get('public')}; its why {g.get('why')}")
    finally:
        c.close(); e.close()


# ---- section 59: an answer kept as it comes (AF-E1 to AF-E3)
def told_until(c, sub, words, timeout=15):
    """the text the events made of one streaming answer (a retraction applied), once it has `words` words"""
    text, t0 = "", mono()
    while mono() - t0 < timeout:
        m = c.wait_event(lambda x: x.get("sub") == sub, 1)
        if not m:
            continue
        if m["ev"] == "ask.words":
            text += m["d"]["text"]
        elif m["ev"] == "ask.retract":
            text = text[:len(text) - int(m["d"]["chars"])]   # ASCII here: a character is a byte
        if len(text.split()) >= words:
            break
    return text


def hist_file(e, conv):
    return os.path.join(e.data, "history", conv + ".dnh")


def as23():
    """the engine killed hard in a slow answer with a retraction inside it, then started again: the answer failed,
    interrupted, its text a beginning of the words seen missing at most the last two, the retraction applied (AF-E2);
    the next turn follows it, its head's resume holding that text"""
    e, c, conv = setup("slowback")
    try:
        ready(c, conv)
        r, sub = send(c, conv, "a long one")
        told = told_until(c, sub, 16)
        e.p.kill(); e.p.wait(10)
        c.close()
        e.start()
        c = e.chan()
        recs = records(c, conv)
        a = [x for x in recs if x["t"] == "answer" and x["id"] == r["r"]["answer"]]
        got = a[0]["text"] if a else ""
        turn_ok = [x["text"] for x in recs if x["t"] == "turn"] == ["a long one"]
        cut_ok = (bool(a) and a[0]["reason"] == "failed" and a[0].get("code") == "interrupted" and a[0]["parent"] == r["r"]["turn"] and
                  told.startswith(got) and len(got.split()) >= len(told.split()) - 2 and " X10" in got and " w10" not in got and
                  not [x for x in recs if x["t"] == "part"])
        ready(c, conv)
        r2, s2 = send(c, conv, "again")
        evs = collect(c, s2, 30)
        opens = [o for o in head_ops(e) if o.get("op") == "open"]
        res = opens[-1].get("resume") if opens else None
        follow = (ends(evs) and ends(evs)[0]["reason"] == "done" and res and res[-1] == {"user": "a long one", "answer": got} and
                  [x for x in records(c, conv) if x["t"] == "turn" and x["text"] == "again"][0]["parent"] == r["r"]["answer"])
        ok = turn_ok and cut_ok and bool(follow)
        report("AS23", ok, f"seen {len(told.split())} words; after the kill and the start: {a[0]['reason'] if a else None} {a[0].get('code') if a else None}, "
               f"{len(got.split())} words, a beginning of what was seen {told.startswith(got)}, the retraction applied {' X10' in got and ' w10' not in got}; "
               f"the turn kept {turn_ok}; the next turn follows it and its resume holds it {bool(follow)}")
    finally:
        c.close(); e.close()


def as24():
    """a streaming answer's parts are on the disk (its conversation's file grows while it streams) and never shown:
    not in conv.get, either export or the meta's count; its record as before (AF-E1, AF-E3)"""
    e, c, conv = setup("slow")
    try:
        ready(c, conv)
        r, sub = send(c, conv, "watch the file")
        told_until(c, sub, 3)
        size0 = os.path.getsize(hist_file(e, conv))
        told_until(c, sub, 6)
        grew = wait_for(lambda: os.path.getsize(hist_file(e, conv)) > size0, 3)
        c.call("ask.stop", {"answer": r["r"]["answer"]})
        collect(c, sub, 10)
        g = c.call("conv.get", {"conv": conv})["r"]
        kinds = sorted({x["t"] for x in g["records"]})
        j = json.loads(c.call("conv.export", {"conv": conv, "format": "json"})["r"]["text"])
        md = c.call("conv.export", {"conv": conv, "format": "md"})["r"]["text"]
        a = [x for x in g["records"] if x["t"] == "answer"]
        ok = (bool(grew) and "part" not in kinds and not [x for x in j["records"] if x["t"] == "part"] and g["meta"]["records"] == len(g["records"]) and
              len(a) == 1 and a[0]["reason"] == "stopped" and a[0]["text"].startswith(" w0") and md.count("**DeepNile:**") == 1)
        report("AS24", ok, f"the file grew while it streamed {bool(grew)}; conv.get's kinds {kinds}; the json export's parts "
               f"{len([x for x in j['records'] if x['t'] == 'part'])}; the meta's count {g['meta']['records']} of {len(g['records'])} shown; its record {a[0]['reason'] if a else None}")
    finally:
        c.close(); e.close()


# ---- section 60: one head at a time, also while one ends (HO-E1)
def as25():
    """an answer in one conversation, then a turn in another: the first head closed and lingering 0.3 s; the second head
    starts after the first head's exit, CHOOSING sent once, its answer done (HO-I1)"""
    e, c, conv = setup("linger")
    try:
        ready(c, conv)
        r, sub = send(c, conv, "in the first")
        collect(c, sub)
        conv2 = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Another"})["r"]["conv"]
        r2, s2 = send(c, conv2, "in the second")
        evs = collect(c, s2, 20)
        hs = heads(e)
        first_end = None
        for fn in glob.glob(os.path.join(e.marks, "head-stop-*.txt")):
            for line in open(fn, encoding="utf-8"):
                if line.startswith("mono: "):
                    first_end = float(line[6:])
        second_start = hs[1]["mono"] if len(hs) > 1 else None
        after = first_end is not None and second_start is not None and second_start >= first_end
        st = [x["d"]["state"] for x in evs if x["ev"] == "ask.state"]
        ok = len(hs) == 2 and after and st.count("CHOOSING") == 1 and st[0] == "CHOOSING" and ends(evs) and ends(evs)[0]["reason"] == "done"
        report("AS25", ok, f"heads {len(hs)}; the first ended at {first_end}, the second started at {second_start}: after it {after}; states {st}")
    finally:
        c.close(); e.close()


# ---- section 61 (CA-E5): conv.export with a path
def as26():
    """conv.export with `path`: the file written ({path, bytes}), the same path again `exists`, a relative path `not a full
    path`, the text itself without a path as before"""
    e, c, conv = setup()
    d = os.path.join(e.base, "saved")
    os.makedirs(d)
    try:
        ready(c, conv)
        r, sub = send(c, conv, "to a file")
        collect(c, sub)
        f = os.path.join(d, "out.md")
        w = c.call("conv.export", {"conv": conv, "format": "md", "path": f})
        body = open(f, encoding="utf-8").read() if os.path.exists(f) else ""
        again = c.call("conv.export", {"conv": conv, "format": "md", "path": f})
        rel = c.call("conv.export", {"conv": conv, "format": "json", "path": "out.json"})
        plain = c.call("conv.export", {"conv": conv, "format": "md"})
        ok = (w.get("ok") and w["r"]["bytes"] == len(body.encode("utf-8")) and "**You:** to a file" in body and
              again.get("err", {}).get("d", {}).get("why") == "exists" and rel.get("err", {}).get("d", {}).get("why") == "not a full path" and
              plain.get("ok") and plain["r"]["text"] == body and open(f, encoding="utf-8").read() == body)
        report("AS26", ok, f"written {w.get('ok')} ({w.get('r', {}).get('bytes')} bytes); again {again.get('err', {}).get('d')}; relative {rel.get('err', {}).get('d')}; "
               f"the text without a path the file's {plain.get('ok') and plain['r']['text'] == body}")
    finally:
        c.close(); e.close()


# ---- section 64: continue, for real
def stopped_answer(c, conv, words):
    """a slow answer stopped once it has `words` words: (its ask.send reply, the text seen)"""
    r, sub = send(c, conv, "a long one")
    seen = told_until(c, sub, words)
    c.call("ask.stop", {"answer": r["r"]["answer"]})
    collect(c, sub, 10)
    return r, seen


def as27():
    """a slow answer stopped, then continued (max_words 5): one answer id, 5 words more on its text, a replacing record
    with the whole text and `done`; conv.get's and the export's text the whole; a continue after `done` refused
    not_available; a bad max_words bad_request"""
    e, c, conv = setup("slow")
    try:
        ready(c, conv)
        r, seen = stopped_answer(c, conv, 4)
        aid = r["r"]["answer"]
        first = [x for x in records(c, conv) if x["t"] == "answer" and x["id"] == aid][0]
        bad = c.call("ask.continue", {"answer": aid, "max_words": 0})
        k = c.call("ask.continue", {"answer": aid, "max_words": 5})
        sub = c.next_id
        evs = collect(c, sub, 15)
        added = "".join(x["d"]["text"] for x in evs if x["ev"] == "ask.words")
        recs = records(c, conv)
        repl = [x for x in recs if x["t"] == "answer" and x.get("replaces") == aid]
        answers = [x for x in recs if x["t"] == "answer" and not x.get("replaces")]
        md = c.call("conv.export", {"conv": conv, "format": "md"})["r"]["text"]
        again = c.call("ask.continue", {"answer": aid})
        st = [x["d"]["state"] for x in evs if x["ev"] == "ask.state"]
        ok = (bad.get("err", {}).get("code") == "bad_request" and k.get("ok") and k["r"]["answer"] == aid and len(added.split()) == 5 and
              len(answers) == 1 and first["reason"] == "stopped" and repl and repl[-1]["text"] == first["text"] + added and repl[-1]["reason"] == "done" and
              ("**DeepNile:** " + first["text"] + added) in md and again.get("err", {}).get("code") == "not_available" and st == ["STREAMING", "DONE"])
        report("AS27", ok, f"bad max_words {bad.get('err', {}).get('code')}; the continue {k.get('ok')}, the same answer {k.get('r', {}).get('answer') == aid}; "
               f"{len(added.split())} words added; answers {len(answers)}, the replacing record {repl[-1]['reason'] if repl else None} with the whole text {bool(repl) and repl[-1]['text'] == first['text'] + added}; "
               f"the export the whole {('**DeepNile:** ' + first['text'] + added) in md}; again after done {again.get('err', {}).get('code')}; states {st}")
    finally:
        c.close(); e.close()


def as28():
    """a continue whose head is gone (closed at its idle time, 600 s x 0.02) is refused not_available, why continue"""
    e, c, conv = setup("slow", scale=0.02, head_start_s=150)
    try:
        ready(c, conv)
        r, seen = stopped_answer(c, conv, 3)
        closed = wait_for(lambda: not head_children(c), 25)
        k = c.call("ask.continue", {"answer": r["r"]["answer"]})
        ok = bool(closed) and k.get("err", {}).get("code") == "not_available" and k["err"].get("d", {}).get("why") == "continue"
        report("AS28", ok, f"the head closed {bool(closed)}; the continue {k.get('err')}")
    finally:
        c.close(); e.close()


def as29():
    """the engine killed in a continuation, then started again: a replacing record failed, interrupted, its text the stopped
    text and the continued words seen, missing at most the last two (CT-E3)"""
    e, c, conv = setup("slow")
    try:
        ready(c, conv)
        r, seen = stopped_answer(c, conv, 4)
        aid = r["r"]["answer"]
        first = [x for x in records(c, conv) if x["t"] == "answer" and x["id"] == aid][0]["text"]
        c.call("ask.continue", {"answer": aid, "max_words": 60})
        sub = c.next_id
        more = told_until(c, sub, 10)
        e.p.kill(); e.p.wait(10)
        c.close()
        e.start()
        c = e.chan()
        recs = records(c, conv)
        repl = [x for x in recs if x["t"] == "answer" and x.get("replaces") == aid]
        got = repl[-1]["text"] if repl else ""
        told = first + more
        ok = (bool(repl) and repl[-1]["reason"] == "failed" and repl[-1].get("code") == "interrupted" and got.startswith(first) and told.startswith(got) and
              len(got.split()) >= len(told.split()) - 2)
        report("AS29", ok, f"the stopped text {len(first.split())} words, the continuation seen {len(more.split())} more; after the kill: "
               f"{repl[-1]['reason'] if repl else None} {repl[-1].get('code') if repl else None}, {len(got.split())} words, a beginning of what was seen {told.startswith(got)}")
    finally:
        c.close(); e.close()


# ---- section 134: continue, after the conversation's head is gone (round P136; block-layer-spec 7z's HS-O5)
def head_as(mode="slow", ver="mt-block v2.233", start_s=None):
    def edit(p):
        for ch in p["children"]:
            if ch["role"] == "head-serve":
                ch["version"] = ver
                ch["argv"][1] = mode
                ch["argv"][3] = ver   # the fake says the version its argv gives (RP-I5)
                if start_s:
                    ch["start_s"] = start_s
    return edit


def restarted(e, c, edit=None):
    """the engine killed and started again (its profile changed first by `edit`): its new channel"""
    e.p.kill(); e.p.wait(10)
    c.close()
    if edit:
        edit(e.prof)
        write_json(os.path.join(e.base, "profile.json"), e.prof)
    e.start()
    return e.chan()


def continued_again(e, c, conv, aid, first, n0, name, how):
    """the checks AS60 and AS61 share: the continue taken by a head opened again"""
    k = c.call("ask.continue", {"answer": aid, "conv": conv, "max_words": 5})
    sub = c.next_id
    evs = collect(c, sub, 60)
    added = "".join(x["d"]["text"] for x in evs if x["ev"] == "ask.words")
    recs = records(c, conv)
    repl = [x for x in recs if x["t"] == "answer" and x.get("replaces") == aid]
    answers = [x for x in recs if x["t"] == "answer" and not x.get("replaces")]
    turns = [x for x in recs if x["t"] == "turn"]
    ops = head_ops(e)
    o = [x for x in ops if x.get("op") == "open"]
    last_open = max(i for i, x in enumerate(ops) if x.get("op") == "open") if o else -1
    after = [x.get("op") for x in ops[last_open + 1:]]
    marks = [x.get("stopped") for x in (o[-1].get("resume") or [])] if o else []
    st = [x["d"]["state"] for x in evs if x["ev"] == "ask.state"]
    ok = (k.get("ok") and k["r"]["answer"] == aid and k["r"]["turn"] == turns[0]["id"] and len(added.split()) == 5 and len(answers) == 1 and len(turns) == 1
          and bool(repl) and repl[-1]["text"] == first["text"] + added and repl[-1]["reason"] == "done" and repl[-1]["words"] == first["words"] + 5
          and len(o) == n0 + 1 and marks == [True] and after == ["continue"] and "STREAMING" in st and st[-1:] == ["DONE"])
    report(name, ok, f"{how}; the continue {k.get('ok') or k.get('err')}, the same answer and its turn {bool(k.get('ok')) and k['r']['answer'] == aid}; one open more {len(o) == n0 + 1}, "
           f"its resume's marks {marks}; the new head got {after}; {len(added.split())} words added; answers {len(answers)}, turns {len(turns)}; the replacing record "
           f"{repl[-1]['reason'] if repl else None} with the whole text {bool(repl) and repl[-1]['text'] == first['text'] + added} and {repl[-1]['words'] if repl else None} words; states {st}")


def as60():
    """a slow answer stopped, its head closed, then continued (max_words 5): the head opened again with the resume's last
    entry marked, a continue and no turn, the same answer, five words more, a replacing record done, one turn (CR-E1, CR-E2)"""
    e, c, conv = started_with(head_as(), head="slow")
    try:
        ready(c, conv)
        r, seen = stopped_answer(c, conv, 4)
        aid = r["r"]["answer"]
        first = [x for x in records(c, conv) if x["t"] == "answer" and x["id"] == aid][0]
        closed_head(c, conv)
        gone = wait_for(lambda: not head_children(c), 10)
        continued_again(e, c, conv, aid, first, len(opens(e)), "AS60", f"the stopped answer {first['words']} words, its head closed {bool(gone)}")
    finally:
        c.close(); e.close()


def as61():
    """the same with the engine stopped and started again between the stop and the continue"""
    e, c, conv = started_with(head_as(), head="slow")
    try:
        ready(c, conv)
        r, seen = stopped_answer(c, conv, 4)
        aid = r["r"]["answer"]
        first = [x for x in records(c, conv) if x["t"] == "answer" and x["id"] == aid][0]
        n0 = len(opens(e))
        c = restarted(e, c)
        same = [x for x in records(c, conv) if x["t"] == "answer"]
        continued_again(e, c, conv, aid, first, n0, "AS61", f"the engine started again, the answer still one record and stopped {len(same) == 1 and same[0]['reason'] == 'stopped'}")
    finally:
        c.close(); e.close()


def as62():
    """refused not_available continue, nothing sent to a head: no conv; an answer followed by a turn; an unknown answer; an
    answer that ended done; a profile naming v2.232 (CR-I3, CR-I4)"""
    out = []

    def why(m):
        return (m.get("err", {}).get("code"), m.get("err", {}).get("d", {}).get("why"))
    e, c, conv = started_with(head_as(), head="slow")
    try:
        ready(c, conv)
        ra, _ = stopped_answer(c, conv, 3)
        rb, _ = stopped_answer(c, conv, 3)
        a, b = ra["r"]["answer"], rb["r"]["answer"]
        closed_head(c, conv)
        wait_for(lambda: not head_children(c), 10)
        n0 = len(head_ops(e))
        out.append(("no conv", why(c.call("ask.continue", {"answer": b}))))
        out.append(("followed by a turn", why(c.call("ask.continue", {"answer": a, "conv": conv}))))
        out.append(("an unknown answer", why(c.call("ask.continue", {"answer": "0" * 32, "conv": conv}))))
        out.append(("another conversation's id", why(c.call("ask.continue", {"answer": b, "conv": "0" * 32}))))
        quiet1 = len(head_ops(e)) == n0
        k = c.call("ask.continue", {"answer": b, "conv": conv, "max_words": 5})
        collect(c, c.next_id, 60)
        closed_head(c, conv)
        wait_for(lambda: not head_children(c), 10)
        n1 = len(head_ops(e))
        out.append(("ended done", why(c.call("ask.continue", {"answer": b, "conv": conv}))))
        quiet2 = len(head_ops(e)) == n1
    finally:
        c.close(); e.close()
    e, c, conv = started_with(head_as(ver="mt-block v2.232"), head="slow")
    try:
        ready(c, conv)
        r, _ = stopped_answer(c, conv, 3)
        closed_head(c, conv)
        wait_for(lambda: not head_children(c), 10)
        n2 = len(head_ops(e))
        out.append(("head-serve v2.232", why(c.call("ask.continue", {"answer": r["r"]["answer"], "conv": conv}))))
        quiet3 = len(head_ops(e)) == n2
    finally:
        c.close(); e.close()
    ok = all(w == ("not_available", "continue") for _, w in out) and k.get("ok") and quiet1 and quiet2 and quiet3
    report("AS62", ok, "; ".join(f"{n}: {w[0]} {w[1]}" for n, w in out) + f"; the stopped one between them was taken {bool(k.get('ok'))}; nothing sent to a head by a refusal {quiet1 and quiet2 and quiet3}")


def unchanged_after(name, mode, code, what):
    """a continuation that tells no word: the end says stopped with the code, the records as they were (CR-E3, CR-I2)"""
    e, c, conv = started_with(head_as(), head="slow")
    try:
        ready(c, conv)
        r, seen = stopped_answer(c, conv, 4)
        aid = r["r"]["answer"]
        c = restarted(e, c, head_as(mode=mode, start_s=60))
        recs0 = records(c, conv)
        k = c.call("ask.continue", {"answer": aid, "conv": conv, "max_words": 5})
        evs = collect(c, c.next_id, 90)
        en = ends(evs)
        st = [x["d"]["state"] for x in evs if x["ev"] == "ask.state"]
        recs1 = records(c, conv)
        sent = [x.get("op") for x in head_ops(e)]
        ok = (k.get("ok") and len(en) == 1 and en[0].get("reason") == "stopped" and en[0].get("code") == code and en[0].get("words") == recs0[-1].get("words")
              and st[-1:] == ["STOPPED"] and recs1 == recs0 and not any(x["t"] == "part" for x in recs1))
        report(name, ok, f"{what}: the continue taken {bool(k.get('ok'))}; its end {[(x.get('reason'), x.get('code'), x.get('words')) for x in en]}; states {st}; "
               f"the records as they were {recs1 == recs0} ({len(recs1)}); the head's ops in all {sent}")
    finally:
        c.close(); e.close()


def as63():
    """a head that never says ready"""
    unchanged_after("AS63", "noready", "start", "a head that never says ready")


def as64():
    """a head that refuses the continue (the fake's `normal` forgets the mark: wrong_state)"""
    unchanged_after("AS64", "normal", "wrong_state", "a head that refuses the continue")


# ---- section 65: projects
def opens(e):
    return [o for o in head_ops(e) if o.get("op") == "open"]


def as30():
    """projects: a conversation made in one, its head's open carrying the instructions as `system`; project.set closing
    the waiting head and the next open carrying the new text; conv.move to none, then `system` null; project.delete
    keeping the conversation; refusals; no name nor instruction in the engine's logs"""
    e, c, conv = setup(scale=0.05)
    out = []
    try:
        ready(c, conv)
        pid = c.call("project.new", {"name": "Lantern-docs-4417", "instructions": "Answer in one line, quince-7731."})["r"]["id"]
        cv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "In a project", "project": pid})["r"]["conv"]
        meta = c.call("conv.get", {"conv": cv})["r"]["meta"]
        r1, s1 = send(c, cv, "first"); collect(c, s1)
        o = opens(e)
        out.append(("the open's system", meta.get("project") == pid and o and o[-1].get("system") == "Answer in one line, quince-7731.", (meta.get("project"), o[-1].get("system") if o else None)))
        lst = c.call("project.list")["r"]["projects"]
        out.append(("project.list", len(lst) == 1 and lst[0]["name"] == "Lantern-docs-4417" and lst[0]["convs"] == 1, lst))
        c.call("project.set", {"id": pid, "instructions": "Two lines now, quince-7731."})
        closed = wait_for(lambda: not head_children(c), 10)
        r2, s2 = send(c, cv, "second"); ev2 = collect(c, s2)
        o = opens(e)
        out.append(("set: the head closed, the next open's system the new text, with its resume",
                    bool(closed) and o[-1].get("system") == "Two lines now, quince-7731." and o[-1].get("resume") and ends(ev2)[0]["reason"] == "done", (bool(closed), o[-1].get("system"))))
        mv = c.call("conv.move", {"conv": cv, "project": ""})
        wait_for(lambda: not head_children(c), 10)
        r3, s3 = send(c, cv, "third"); collect(c, s3)
        o = opens(e)
        out.append(("moved out: system null", mv.get("ok") and mv["r"].get("project") == "" and o[-1].get("system") is None, o[-1].get("system")))
        c.call("conv.move", {"conv": cv, "project": pid})
        d = c.call("project.delete", {"id": pid})
        kept = [x for x in c.call("conv.list")["r"]["convs"] if x["conv"] == cv]
        out.append(("delete keeps the conversation", d.get("ok") and kept and c.call("project.list")["r"]["projects"] == [], kept[0].get("project") if kept else None))
        b1 = c.call("project.new", {"name": "  "}); b2 = c.call("project.new", {"name": "x", "instructions": "y" * 8193})
        b3 = c.call("conv.move", {"conv": cv, "project": "0000000000000000"}); b4 = c.call("project.set", {"id": "nope", "name": "z"})
        whys = [x.get("err", {}).get("d", {}).get("why") for x in (b1, b2, b3, b4)]
        out.append(("refusals", whys == ["name", "instructions", "project", "project"], whys))
        leak = holds(e.data, b"Lantern-docs-4417") + holds(e.data, b"quince-7731")
        out.append(("nothing of a name or an instruction in the logs", not [f for f in leak if "logs" in f], leak))
    finally:
        c.close(); e.close()
    report("AS30", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def as31():
    """instructions too long for the model: head-serve ends failed `start` before `ready`, the answer fails `start`, why
    `system`"""
    e, c, conv = setup("system")
    try:
        ready(c, conv)
        pid = c.call("project.new", {"name": "Long", "instructions": "x" * 200})["r"]["id"]
        cv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Too long", "project": pid})["r"]["conv"]
        r, sub = send(c, cv, "q")
        en = ends(collect(c, sub, 15))
        ok = bool(en) and en[0]["reason"] == "failed" and en[0].get("code") == "start" and en[0].get("why") == "system"
        report("AS31", ok, f"its end {en[0] if en else None}")
    finally:
        c.close(); e.close()



# ---- section 67: the owner's graphics card
def child_card(c):
    for ch in c.call("state.get")["r"]["children"]:
        if ch.get("card"):
            return ch["card"]
    return None


def started(e):
    """the members' marks since the case began, in the order they started (their monotonic clock; a file's name is its pid)"""
    out = []
    for f in member_marks(e):
        try:
            out.append(json.load(open(f, encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return sorted(out, key=lambda m: m.get("mono", 0))


def as32():
    """the card switch off: the members started again with MT_BLOCK_CPU_ONLY 1 and NGL 0, the waiting head closed, the next
    head's MT_BLOCK_HEAD_NGL 0 and MT_BLOCK_CPU_ONLY 1; on again: the members started again without CPU_ONLY, the next
    head without either"""
    e, c, conv = setup(scale=0.05)
    out = []
    try:
        ready(c, conv)
        r, s = send(c, conv, "first"); collect(c, s)
        n0 = len(member_marks(e))
        assert c.call("offer.set", {"use_card": False}).get("ok")
        again = wait_for(lambda: len(member_marks(e)) >= n0 + 2 and ready(c, conv, 1), 30)
        envs = [m["env"] for m in started(e)][-2:]
        out.append(("members again, CPU only", bool(again) and all(x.get("MT_BLOCK_CPU_ONLY") == "1" and x.get("MT_BLOCK_NGL") == "0" for x in envs), [(x.get("MT_BLOCK_CPU_ONLY"), x.get("MT_BLOCK_NGL")) for x in envs]))
        nh = len(heads(e))
        r, s = send(c, conv, "second"); collect(c, s)
        hs = heads(e)
        he = hs[-1]["env"] if len(hs) > nh else {}
        ok_h = len(hs) > nh and he.get("MT_BLOCK_HEAD_NGL") == "0" and he.get("MT_BLOCK_CPU_ONLY") == "1"
        why_h = (len(hs) - nh, he.get("MT_BLOCK_HEAD_NGL"), he.get("MT_BLOCK_CPU_ONLY"))
        if not ok_h:   # P82g: what one failure needs to be read (once on Ubuntu, 3 Dec; ten passes after): each head's start and the switch's line
            why_h += ([time.strftime("%H:%M:%S", time.localtime(h.get("at", 0))) + ("%.3f" % (h.get("at", 0) % 1))[1:] for h in hs],
                      [ln[:160] for ln in e.log().splitlines() if "graphics card" in ln or "closed (" in ln][:6])
        out.append(("a new head, its card left", ok_h, why_h))
        n1 = len(member_marks(e)); nh = len(heads(e))
        assert c.call("offer.set", {"use_card": True}).get("ok")
        back = wait_for(lambda: len(member_marks(e)) >= n1 + 2 and ready(c, conv, 1), 30)
        envs = [m["env"] for m in started(e)][-2:]
        out.append(("members again, the card's variable out", bool(back) and all("MT_BLOCK_CPU_ONLY" not in x for x in envs), [x.get("MT_BLOCK_CPU_ONLY") for x in envs]))
        r, s = send(c, conv, "third"); collect(c, s)
        hs = heads(e)
        he = hs[-1]["env"] if len(hs) > nh else {}
        out.append(("the next head, neither", len(hs) > nh and "MT_BLOCK_HEAD_NGL" not in he and "MT_BLOCK_CPU_ONLY" not in he, (len(hs) - nh, sorted(k for k in he if k.startswith("MT_BLOCK_HEAD") or k == "MT_BLOCK_CPU_ONLY"))))
        said = "the owner's graphics card off" in e.log() and "the owner's graphics card used" in e.log()
        out.append(("said", said, said))
    finally:
        c.close(); e.close()
    report("AS32", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def as33():
    """head-serve's `card` kept (state.get's head) and its need used: memory for the file x 1.1 but not for the head's
    ram_mb says `memory`; after the card switch changes, the file x 1.1 counts again"""
    e, c, conv = setup("card:50000", scale=0.05)
    out = []
    try:
        ready(c, conv)
        r, s = send(c, conv, "first"); collect(c, s)
        card = wait_for(lambda: child_card(c), 5)
        out.append(("kept and shown", card == {"ngl": 99, "card_mb": 0, "ram_mb": 50000, "more_mb": 0}, card))
        out.append(("said", "on the card (ngl 99): 0 MB on the card, 50000 MB in memory" in e.log(), None))
        write_json(e.sensors_file, dict(ROOM, ram_free_mb=3072 + 30000))   # the margin and 30,000 MB: the file's 4 KB fit, 50,000 not
        mem = wait_for(lambda: quote(c, conv, "x").get("why") == "memory", 5)
        out.append(("the head's need counted", bool(mem), quote(c, conv, "x").get("why")))
        assert c.call("offer.set", {"use_card": False}).get("ok")
        fits = wait_for(lambda: ready(c, conv, 1), 30)
        out.append(("forgotten at the switch's change", bool(fits), quote(c, conv, "x").get("why")))
    finally:
        c.close(); e.close()
    report("AS33", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))



def as34():
    """the network's 706907a: a profile that names MT_BLOCK_FRIENDS {friends_file} and MT_BLOCK_CARDS {data}/D/cards for
    head-serve: the head gets both, its friends file there before it starts"""
    e = prepare()
    for ch in e.prof["children"]:
        if ch["role"] == "head-serve":
            ch["env"]["MT_BLOCK_FRIENDS"] = {"value": "{friends_file}"}
            ch["env"]["MT_BLOCK_CARDS"] = {"value": "{data}/D/cards"}
    write_json(os.path.join(e.base, "profile.json"), e.prof)
    e.start()
    c = e.chan()
    try:
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        assert c.call("id.owner.new").get("ok")
        conv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Friends"})["r"]["conv"]
        ready(c, conv)
        r, s = send(c, conv, "q"); collect(c, s)
        hs = heads(e)
        env = hs[-1]["env"] if hs else {}
        fr, cards = env.get("MT_BLOCK_FRIENDS", ""), env.get("MT_BLOCK_CARDS", "")
        want_fr = os.path.join(e.data, "keys", "friends.txt")
        ok = bool(fr) and os.path.exists(fr) and os.path.samefile(fr, want_fr) and os.path.normcase(os.path.normpath(cards)) == os.path.normcase(os.path.normpath(os.path.join(e.data, "D", "cards")))
        report("AS34", ok, f"MT_BLOCK_FRIENDS {'its friends file' if fr and os.path.exists(fr) else repr(fr)}; MT_BLOCK_CARDS ends {cards[-8:]!r}")
    finally:
        c.close(); e.close()



# ---- section 72: choose, the wants, the units template
def dir_lines(e):
    out = []
    for fn in glob.glob(os.path.join(e.marks, "node-dir-*.txt")):
        for line in open(fn, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return [x["line"] for x in sorted(out, key=lambda x: x["mono"])]


WANT1, WANT2 = "ab12cd34" * 4 + " 1 5", "ab12cd34" * 4 + " 6 11"


def started_with(edit, head="normal"):
    """an engine whose prepared profile `edit` changed, agreed, an owner and one conversation"""
    e = prepare(head)
    edit(e.prof)
    write_json(os.path.join(e.base, "profile.json"), e.prof)
    e.start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    assert c.call("id.owner.new").get("ok")
    conv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Choose"})["r"]["conv"]
    return e, c, conv


def as35():
    """CS-E1, CS-E0: with head-serve naming MT_BLOCK_CARDS the open's choose is true and its members this computer's; with
    the profile that does not name it, false"""
    out = []
    for name, keep in (("named", True), ("not named", False)):
        def edit(p):
            for ch in p["children"]:
                if ch["role"] == "head-serve" and not keep:
                    ch["env"].pop("MT_BLOCK_CARDS", None)
        e, c, conv = started_with(edit)
        try:
            ready(c, conv)
            r, s = send(c, conv, "q"); collect(c, s)
            o = opens(e)
            op = o[-1] if o else {}
            out.append((name, op.get("choose") is keep and bool(op.get("members")), (op.get("choose"), bool(op.get("members")))))
        finally:
            c.close(); e.close()
    report("AS35", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def as36():
    """CS-E2: the want event's blocks reach the node as `dir want`, each once; after the model's 600 s (30 s here) not
    asked nor quoted, `dir drop` for each"""
    e, c, conv = setup("want", scale=0.05)
    try:
        ready(c, conv)
        r, s = send(c, conv, "q"); collect(c, s)
        wanted = wait_for(lambda: (lambda d: d if d.count("dir want " + WANT1) == 1 and d.count("dir want " + WANT2) == 1 else None)(dir_lines(e)), 10)
        dropped = wait_for(lambda: (lambda d: d if "dir drop " + WANT1 in d and "dir drop " + WANT2 in d else None)(dir_lines(e)), 60, 0.5)
        cached = json.load(open(os.path.join(e.data, "state.json"), encoding="utf-8")).get("want_blocks", {})
        report("AS36", bool(wanted) and bool(dropped) and cached.get(MODEL) == [WANT1, WANT2],
               f"wanted once each: {bool(wanted)}; dropped after the 600 s: {bool(dropped)}; the cache {cached.get(MODEL)}; the lines {dir_lines(e)}")
    finally:
        c.close(); e.close()


def as37():
    """CS-E3: a quote of the model wants its cached blocks before any head starts"""
    e, c, conv = setup("want", scale=0.05)
    try:
        ready(c, conv)
        r, s = send(c, conv, "q"); collect(c, s)
        wait_for(lambda: "dir drop " + WANT2 in dir_lines(e), 60, 0.5)
        heads0, n0 = len(heads(e)), len(dir_lines(e))
        quote(c, conv, "again")
        again = wait_for(lambda: (lambda d: d if ("dir want " + WANT1) in d[n0:] and ("dir want " + WANT2) in d[n0:] else None)(dir_lines(e)), 10)
        no_head = len(heads(e)) == heads0
        report("AS37", bool(again) and no_head, f"wanted again at the quote: {bool(again)}; no head started for it: {no_head}")
    finally:
        c.close(); e.close()


def as38():
    """UT-E1, UT-E2, UT-E3: units.txt's line for a model of a template; the member's MT_BLOCK_UNITS_MODEL its {modelhex};
    the open's modelhex only while head-serve names MT_BLOCK_UNITS_FILE"""
    runs_u = [dict(r, U=3) for r in RUNS]
    hexm = MODEL[:32]
    out = []
    for name, names in (("named", True), ("not named", False)):
        def edit(p):
            for ch in p["children"]:
                if not names:   # the release's profile names them since 03a967a: taken out for this case
                    for k in ("MT_BLOCK_UNITS_FILE", "MT_BLOCK_UNITS_MODEL"):
                        ch["env"].pop(k, None)
                if ch["role"] == "member" and names:
                    ch["env"]["MT_BLOCK_UNITS_FILE"] = {"value": "{data}/D/units.txt"}
                    ch["env"]["MT_BLOCK_UNITS_MODEL"] = {"value": "{modelhex}"}
                if ch["role"] == "head-serve" and names:
                    ch["env"]["MT_BLOCK_UNITS_FILE"] = {"value": "{data}/D/units.txt"}
        e = prepare()
        write_json(e.runs_file, [dict(r, file=e.part) for r in runs_u])
        edit(e.prof)
        write_json(os.path.join(e.base, "profile.json"), e.prof)
        e.start()
        c = e.chan()
        try:
            docs = c.call("legal.get")["r"]["docs"]
            c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
            assert c.call("id.owner.new").get("ok")
            conv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Units"})["r"]["conv"]
            ready(c, conv)
            r, s = send(c, conv, "q"); collect(c, s)
            line = wait_for(lambda: (lambda t: t if t else None)(open(os.path.join(e.data, "D", "units.txt"), encoding="utf-8").read() if os.path.exists(os.path.join(e.data, "D", "units.txt")) else ""), 5)
            envs = [json.load(open(f, encoding="utf-8"))["env"] for f in member_marks(e)]
            mh = {x.get("MT_BLOCK_UNITS_MODEL") for x in envs}
            o = opens(e); op = o[-1] if o else {}
            if names:
                out.append((name, line == f"{hexm} 3 1 12\n" and mh == {hexm} and op.get("modelhex") == hexm, (line, mh, op.get("modelhex"))))
            else:
                out.append((name, line == f"{hexm} 3 1 12\n" and mh == {None} and "modelhex" not in op, (line, mh, op.get("modelhex", "absent"))))
        finally:
            c.close(); e.close()
    report("AS38", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))



# ---- section 73: a conversation's record
def closed_head(c, conv):
    """the waiting head closed at once (conv.move closes a head that waits: section 65), so the next turn opens a new one"""
    c.call("conv.move", {"conv": conv, "project": ""})
    time.sleep(0.5)


def as39():
    """RC-E1 to RC-E3: two answers with records; the head closed; the third turn's open has record true and its resume
    entries each its answer's rec, unchanged"""
    e, c, conv = setup("record", scale=0.05)
    try:
        ready(c, conv)
        r, s = send(c, conv, "first"); collect(c, s)
        r, s = send(c, conv, "second"); collect(c, s)
        closed_head(c, conv)
        r, s = send(c, conv, "third"); collect(c, s)
        o = opens(e)
        op = o[-1] if o else {}
        res = op.get("resume") or []
        recs = [x.get("rec") for x in res]
        ok = len(o) >= 2 and o[0].get("record") is True and op.get("record") is True and len(res) == 2 and \
            recs[0] and recs[0]["steps"] == [[1, 1, [2]]] and recs[1] and recs[1]["steps"] == [[2, 1, [2]]]
        report("AS39", ok, f"opens {len(o)}, record {[x.get('record') for x in o]}; the resume's recs {[x and x['steps'] for x in recs]}")
    finally:
        c.close(); e.close()


def as40():
    """RC-I3: a profile naming head-serve v2.170: no record in the open, no rec in the resume"""
    def edit(p):
        for ch in p["children"]:
            if ch["role"] == "head-serve":
                ch["version"] = "mt-block v2.170"
                ch["argv"][3] = "mt-block v2.170"   # the fake says the version its argv gives (RP-I5)
    e, c, conv = started_with(edit, head="record")
    try:
        ready(c, conv)
        r, s = send(c, conv, "first"); collect(c, s)
        closed_head(c, conv)
        r, s = send(c, conv, "second"); collect(c, s)
        o = opens(e)
        ok = len(o) >= 2 and all("record" not in x for x in o) and all("rec" not in y for y in (o[-1].get("resume") or []))
        report("AS40", ok, f"opens {len(o)}; record in any: {any('record' in x for x in o)}; rec in the resume: {any('rec' in y for y in (o[-1].get('resume') or []))}")
    finally:
        c.close(); e.close()


def as41():
    """RC-E2: a rec over the history's bound (256 KiB since section 79's RB) is not kept (the resume's entry null), said once"""
    e, c, conv = setup("record_big", scale=0.05)
    try:
        ready(c, conv)
        r, s = send(c, conv, "first"); collect(c, s)
        closed_head(c, conv)
        r, s = send(c, conv, "second"); collect(c, s)
        o = opens(e)
        res = (o[-1].get("resume") or []) if o else []
        said = e.log().count("bytes, over 320 KiB") == 1
        ok = len(res) == 1 and res[0].get("rec") is None and said
        report("AS41", ok, f"the resume's rec {res[0].get('rec') if res else '?'}; said once {said}")
    finally:
        c.close(); e.close()


def as42():
    """RC-E3, RC-I2: the second answer's rec starts with a cut: the third turn's resume gives text for the first entry and
    the rec for the second"""
    e, c, conv = setup("record_cut", scale=0.05)
    try:
        ready(c, conv)
        r, s = send(c, conv, "first"); collect(c, s)
        r, s = send(c, conv, "second"); collect(c, s)
        closed_head(c, conv)
        r, s = send(c, conv, "third"); collect(c, s)
        o = opens(e)
        res = (o[-1].get("resume") or []) if o else []
        ok = len(res) == 2 and res[0].get("rec") is None and res[1].get("rec") and res[1]["rec"]["steps"][0] == {"cut": [1]}
        report("AS42", ok, f"the resume's recs {[x.get('rec') and x['rec']['steps'][:1] for x in res]}")
    finally:
        c.close(); e.close()


# ---- section 79: asking a model this computer does not hold whole (the head's own slices); records up to 256 KiB
HEXM = MODEL[:32]
RUN1 = [{"model": MODEL, "name": "A test model", "run": [0, 1], "first": 1, "end": 5, "mb": 100, "common_mb": 10, "K": 3, "s0": 1, "last": 12,
         "positions": 2048, "U": 4}]   # one unit of three: units of 4 layers from 1 to 12
UNITS = [(1, 4), (5, 8), (9, 11)]      # the template's units as `dir want` spells them (first and last layer)


def partly_held(head="choose", units_file=True, runs=None):
    """an engine holding one unit of three (--test-runs), the head's file and a layout by the template's units (7z: under cuts
    choose a layout of units from split), a profile naming MT_BLOCK_CARDS for head-serve and, with units_file,
    MT_BLOCK_UNITS_FILE (without it, taken out of every child as AS38 does); agreed, an owner and one conversation"""
    e = prepare(head)
    write_json(e.runs_file, [dict(r, file=e.part) for r in (RUN1 if runs is None else runs)])
    lines = ["0 0 8 " + "1" * 32, "1 4 8 " + "2" * 32, "5 8 8 " + "3" * 32, "9 11 8 " + "4" * 32, "12 12 8 " + "5" * 32]
    body = "".join(x + "\n" for x in lines)
    with open(e.layout, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body + "layout " + hashlib.sha256(body.encode()).hexdigest()[:32] + "\n")
    for ch in e.prof["children"]:
        if ch["role"] == "head-serve":
            ch["env"]["MT_BLOCK_CARDS"] = {"value": "{data}/D/cards"}
            if units_file:
                ch["env"]["MT_BLOCK_UNITS_FILE"] = {"value": "{data}/D/units.txt"}
            # section 79 (the session's fix 3): cuts "choose" needs head-serve v2.179 or later; the release's profile names
            # an older one until the network moves it, so the case names v2.179 (its version and the fake's own word)
            old = ch["version"]; i = old.find(" v")
            if i >= 0:
                ch["version"] = old[:i] + " v2.179"
                ch["argv"] = [ch["version"] if x == old else x for x in ch["argv"]]
        if not units_file:
            for k in ("MT_BLOCK_UNITS_FILE", "MT_BLOCK_UNITS_MODEL"):
                ch["env"].pop(k, None)
    write_json(os.path.join(e.base, "profile.json"), e.prof)
    e.start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    assert c.call("id.owner.new").get("ok")
    conv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Partly held"})["r"]["conv"]
    return e, c, conv


def partly_files(e, runs=None):
    """partly_held's files and profile for an engine prepare() made and nothing started yet (the window's suite, MW100:
    tools/app/test/test_talk.py): one unit of three held here, a layout by the template's units, MT_BLOCK_CARDS and
    MT_BLOCK_UNITS_FILE for head-serve, v2.179's name. The caller writes e.prof and starts the engine"""
    write_json(e.runs_file, [dict(r, file=e.part) for r in (RUN1 if runs is None else runs)])
    lines = ["0 0 8 " + "1" * 32, "1 4 8 " + "2" * 32, "5 8 8 " + "3" * 32, "9 11 8 " + "4" * 32, "12 12 8 " + "5" * 32]
    body = "".join(x + "\n" for x in lines)
    with open(e.layout, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body + "layout " + hashlib.sha256(body.encode()).hexdigest()[:32] + "\n")
    for ch in e.prof["children"]:
        if ch["role"] == "head-serve":
            ch["env"]["MT_BLOCK_CARDS"] = {"value": "{data}/D/cards"}
            ch["env"]["MT_BLOCK_UNITS_FILE"] = {"value": "{data}/D/units.txt"}
            old = ch["version"]; i = old.find(" v")
            if i >= 0:
                ch["version"] = old[:i] + " v2.179"
                ch["argv"] = [ch["version"] if x == old else x for x in ch["argv"]]


def as43():
    """CC (section 79), CC-I1, CC-I2: one unit of three held here, the profile naming MT_BLOCK_CARDS and MT_BLOCK_UNITS_FILE:
    the open's cuts "choose", choose true, modelhex and members null, split the template's first layer and the layout's tail;
    the head's want names the three units and three `dir want` lines reach the node, each once; after the model's 600 s (30 s
    here) not asked nor quoted, `dir drop` for each"""
    e, c, conv = partly_held()
    try:
        fits = ready(c, conv)
        r, s = send(c, conv, "q"); evs = collect(c, s)
        o = opens(e); op = o[-1] if o else {}
        fields = (op.get("cuts") == "choose" and op.get("choose") is True and op.get("modelhex") == HEXM and "members" in op and op["members"] is None and
                  op.get("split") == 1 and op.get("tail") == 12)
        done = bool(ends(evs)) and ends(evs)[0]["reason"] == "done"
        wl = [f"dir want {HEXM} {a} {b}" for a, b in UNITS]
        wanted = wait_for(lambda: (lambda d: d if all(d.count(x) == 1 for x in wl) else None)(dir_lines(e)), 10)
        dropped = wait_for(lambda: (lambda d: d if all(x.replace("dir want", "dir drop") in d for x in wl) else None)(dir_lines(e)), 60, 0.5)
        ok = bool(fits) and fields and done and bool(wanted) and bool(dropped)
        report("AS43", ok, f"ready {bool(fits)}; the open's fields {fields} ({ {k: op.get(k) for k in ('cuts', 'choose', 'modelhex', 'members', 'split', 'tail')} }); "
               f"the answer done {done}; three wants once each {bool(wanted)}; dropped after the 600 s {bool(dropped)}; the lines {dir_lines(e)}")
    finally:
        c.close(); e.close()


def as44():
    """CC (section 79): the same model, one unit of three held, with no units file named in the profile: refused "units" as
    today (the quote and the send), no head started; and, with both named, a run whose template is not of units' form (no U:
    no units.txt line, so no head could take cuts choose): "units" too"""
    out = []
    for name, kw in (("no units file", {"units_file": False}), ("a template not of units' form", {"runs": [dict(RUN1[0], U=0)]})):
        e, c, conv = partly_held(**kw)
        try:
            w = wait_for(lambda: quote(c, conv, "x").get("why") == "units", 10, 0.3)
            q = quote(c, conv, "x")
            s = c.call("ask.send", {"conv": conv, "text": "x", "quote": q["quote"]})
            refused = s.get("err", {}).get("code") == "not_available" and s["err"].get("d", {}).get("why") == "units"
            out.append((name, bool(w) and q.get("fits") is False and refused and not heads(e), (q.get("why"), s.get("err"), len(heads(e)))))
        finally:
            c.close(); e.close()
    report("AS44", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def as45():
    """RB (section 79), RB-I1: every open with record true carries rec_max 262144; an answer's rec of about 200 KiB is kept and
    given back in the resume, one of about 300 KiB is not kept (that turn as text, no rec in its entry), said once"""
    e, c, conv = setup("record_sizes", scale=0.05)
    try:
        ready(c, conv)
        r1, s = send(c, conv, "first"); collect(c, s)
        r2, s = send(c, conv, "second"); collect(c, s)
        closed_head(c, conv)
        r, s = send(c, conv, "third"); collect(c, s)
        o = opens(e)
        res = (o[-1].get("resume") or []) if o else []
        bound = len(o) >= 2 and all(x.get("record") is True and x.get("rec_max") == 262144 for x in o)
        ans = {x["id"]: x for x in records(c, conv) if x["t"] == "answer" and "id" in x}
        a1, a2 = ans.get(r1["r"]["answer"], {}), ans.get(r2["r"]["answer"], {})
        bare = bool(a1) and bool(a2) and not a1.get("rec") and not a2.get("rec")   # the session's fix 8: conv.get carries no head's record
        kept = len(res) == 2 and bool(res[0].get("rec")) and len(res[0]["rec"]["steps"]) == 20481   # the 200 KiB one, given back
        given = kept and "rec" not in res[1]                                                         # the 400 KiB one, not kept
        said = e.log().count("bytes, over 320 KiB") == 1
        ok = bound and kept and given and said and bare
        report("AS45", ok, f"opens {len(o)}, record and rec_max {[(x.get('record'), x.get('rec_max')) for x in o]}; kept in the history: the first {bool(a1.get('rec'))}, "
               f"the second {'rec' in a2}; the resume's recs {[('rec' in x) for x in res]}; said once {said}; conv.get without records {bare}")
    finally:
        c.close(); e.close()


def as46():
    """section 81 (P69): a profile whose head-serve names MT_BLOCK_EXAM_SHARE {exam_share} and MT_BLOCK_LOCAL_CARDS
    {local_cards}: the head gets "0" (the suite's {bin} has no exam-share.txt) and <data>/D/local, the folder made"""
    e = prepare()
    for ch in e.prof["children"]:
        if ch["role"] == "head-serve":
            ch["env"]["MT_BLOCK_EXAM_SHARE"] = {"value": "{exam_share}"}
            ch["env"]["MT_BLOCK_LOCAL_CARDS"] = {"value": "{local_cards}"}
    write_json(os.path.join(e.base, "profile.json"), e.prof)
    e.start()
    c = e.chan()
    try:
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        assert c.call("id.owner.new").get("ok")
        conv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Exams"})["r"]["conv"]
        ready(c, conv)
        r, s = send(c, conv, "q"); collect(c, s)
        hs = heads(e)
        env = hs[-1]["env"] if hs else {}
        share, lc = env.get("MT_BLOCK_EXAM_SHARE"), env.get("MT_BLOCK_LOCAL_CARDS", "")
        want_lc = os.path.join(e.data, "D", "local")
        ok = share == "0" and bool(lc) and os.path.normcase(os.path.normpath(lc)) == os.path.normcase(os.path.normpath(want_lc)) and os.path.isdir(want_lc)
        report("AS46", ok, f"MT_BLOCK_EXAM_SHARE {share!r}; MT_BLOCK_LOCAL_CARDS ends {lc[-8:]!r}; the folder {os.path.isdir(want_lc)}")
    finally:
        c.close(); e.close()


def as47():
    """section 82 (P70): a profile whose head-serve names MT_BLOCK_EXAM_FIGURES {data}/D/exam-figures.txt and
    MT_BLOCK_OFFER {data}/keys/device.key.offer, the values of the network's round 851: the head gets both paths in
    the data folder, the offer's the same as a member's, D and keys there and the offer file written before the head"""
    e = prepare()
    for ch in e.prof["children"]:
        if ch["role"] == "head-serve":
            ch["env"]["MT_BLOCK_EXAM_FIGURES"] = {"value": "{data}/D/exam-figures.txt"}
            ch["env"]["MT_BLOCK_OFFER"] = {"value": "{data}/keys/device.key.offer"}
    write_json(os.path.join(e.base, "profile.json"), e.prof)
    e.start()
    c = e.chan()
    try:
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        assert c.call("id.owner.new").get("ok")
        conv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Figures"})["r"]["conv"]
        ready(c, conv)
        offer = os.path.join(e.data, "keys", "device.key.offer")
        offer_before = os.path.isfile(offer)   # written after the agreement, before any member: so before the head
        r, s = send(c, conv, "q"); collect(c, s)
        hs = heads(e)
        env = hs[-1]["env"] if hs else {}
        fig, off = env.get("MT_BLOCK_EXAM_FIGURES", ""), env.get("MT_BLOCK_OFFER", "")
        n = lambda p: os.path.normcase(os.path.normpath(p)) if p else ""
        want_fig = os.path.join(e.data, "D", "exam-figures.txt")
        members = [m.get("env", {}).get("MT_BLOCK_OFFER", "") for m in started(e)]
        same = bool(members) and all(n(m) == n(off) for m in members)
        ok = (n(fig) == n(want_fig) and n(off) == n(offer) and same and offer_before
              and os.path.isdir(os.path.join(e.data, "D")) and os.path.isdir(os.path.join(e.data, "keys")))
        report("AS47", ok, f"MT_BLOCK_EXAM_FIGURES ends {fig[-20:]!r}; MT_BLOCK_OFFER ends {off[-22:]!r}; "
                           f"{len(members)} member(s) with the same offer path {same}; the offer file there before the head {offer_before}")
    finally:
        c.close(); e.close()


# ---- section 84 (P73): the engine's half of the hidden exams
def as48():
    """section 84.1 (TK-I1, TK-I2): every open carries `tagkey`, 64 lower-case hex, BLAKE2b-256 keyed by the history key
    over DNILE-EXTAG1 (the history key planted in its plain form before the start, so the suite knows it); the same at a
    second open; its hex in no file of the data folder and not in the log"""
    e = prepare()
    seed = hashlib.sha256(b"P73 a history key the suite knows").hexdigest()
    kd = os.path.join(e.data, "keys")
    os.makedirs(kd, exist_ok=True)
    kp = os.path.join(kd, "history.key")
    with open(kp, "w", encoding="ascii", newline="\n") as fh:
        fh.write(seed + "\n")
    if not WIN:
        os.chmod(kp, 0o600)
    want = hashlib.blake2b(b"DNILE-EXTAG1", key=bytes.fromhex(seed), digest_size=32).hexdigest()
    e.start()
    c = e.chan()
    try:
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        assert c.call("id.owner.new").get("ok")
        conv = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Tags"})["r"]["conv"]
        ready(c, conv)
        r1, s1 = send(c, conv, "first"); ev1 = collect(c, s1)
        conv2 = c.call("conv.new", {"model": MODEL, "reach": "mine", "title": "Tags again"})["r"]["conv"]
        r2, s2 = send(c, conv2, "second"); ev2 = collect(c, s2)
        o = wait_for(lambda: (lambda x: x if len(x) >= 2 else None)(opens(e)), 10) or opens(e)
        tks = [x.get("tagkey") for x in o]
        form = all(isinstance(t, str) and re.fullmatch(r"[0-9a-f]{64}", t) for t in tks)
        same = len(tks) >= 2 and all(t == want for t in tks)
        done = [x["reason"] for x in ends(ev1) + ends(ev2)] == ["done", "done"]
        kept = open(kp, encoding="ascii").read() == seed + "\n"
        c.close()
        c = None
        e.quit()
        leak = holds(e.data, want.encode()) + holds(e.data, want.upper().encode()) + holds(e.data, bytes.fromhex(want))
        ok = form and same and done and kept and not leak and want not in e.log()
        report("AS48", ok, f"{len(o)} opens, each tagkey 64 lower-case hex {form}, each the keyed BLAKE2b of the history key {same}; "
                           f"both answers done {done}; the planted key kept {kept}; the key in files of the data folder {leak}, in the log {want in e.log()}")
    finally:
        if c:
            c.close()
        e.close()


def as49():
    """section 84.2 (MM-I1): a card with ram_mb 30000 and more_mb 20000: state.get's card shows both, the log says the
    need 50000, and with 40000 MB free past the margin the quote says `memory` (30000 alone would fit); a second head
    whose more_mb is 2.5: counted 0 and said"""
    out = []
    e, c, conv = setup("card:30000:20000", scale=0.05)
    try:
        ready(c, conv)
        r, s = send(c, conv, "first"); collect(c, s)
        card = wait_for(lambda: child_card(c), 5)
        out.append(("kept and shown", card == {"ngl": 99, "card_mb": 0, "ram_mb": 30000, "more_mb": 20000}, card))
        out.append(("said", "30000 MB in memory and 20000 MB more (its need 50000 MB)" in e.log(), None))
        write_json(e.sensors_file, dict(ROOM, ram_free_mb=3072 + 40000))
        mem = wait_for(lambda: quote(c, conv, "x").get("why") == "memory", 5)
        out.append(("the need counts more_mb", bool(mem), quote(c, conv, "x").get("why")))
    finally:
        c.close(); e.close()
    e, c, conv = setup("card:1000:2.5", scale=0.05)
    try:
        ready(c, conv)
        r, s = send(c, conv, "first"); en = ends(collect(c, s))
        card = wait_for(lambda: child_card(c), 5)
        bad = "more_mb is not a whole number of 0 or more; counted as 0" in e.log()
        out.append(("2.5 counted 0, said, the answer done", bool(card) and card.get("more_mb") == 0 and bad and bool(en) and en[0]["reason"] == "done", (card, bad)))
    finally:
        c.close(); e.close()
    report("AS49", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def as50():
    """section 84.4 (G.35 (b)): head-serve's note `cut` before its ready reaches the asker as ask.note kind cut, before
    the answer's words; the answer then ends done"""
    e, c, conv = setup("notecut")
    try:
        ready(c, conv)
        r, s = send(c, conv, "q")
        ev = collect(c, s, 15)
        names = [x["ev"] for x in ev]
        notes = [x["d"] for x in ev if x["ev"] == "ask.note"]
        first_words = names.index("ask.words") if "ask.words" in names else len(names)
        before = "ask.note" in names and names.index("ask.note") < first_words
        en = ends(ev)
        ok = len(notes) == 1 and notes[0].get("kind") == "cut" and notes[0].get("conv") == conv and before and bool(en) and en[0]["reason"] == "done"
        report("AS50", ok, f"notes {notes}; before the words {before}; its end {en[0] if en else None}")
    finally:
        c.close(); e.close()


def as51():
    """section 67 (CK-E6, round P87): a head that says its `card`, then refuses its start (`end` failed `start`, exit 1),
    with memory for the file x 1.1 but not for its ram_mb: the answer fails `load`, why `memory`, the line said, the next
    quote `memory`; with room for its ram_mb: failed `start` as before; one that exits with no `end`: as with its `end`"""
    out = []
    e, c, conv = setup("cardfail:50000", scale=0.05)
    try:
        ready(c, conv)
        write_json(e.sensors_file, dict(ROOM, ram_free_mb=3072 + 30000))   # the margin and 30,000 MB: the file's 4 KB fit, 50,000 not
        q0 = wait_for(lambda: quote(c, conv, "x").get("fits") is True, 5)
        r, s = send(c, conv, "first")
        en = ends(collect(c, s, 15))
        got = en[0] if en else None
        out.append(("short: failed load (memory)", bool(q0) and bool(en) and got["reason"] == "failed" and got.get("code") == "load" and got.get("why") == "memory", got))
        said = wait_for(lambda: "above the room: the answer failed load (memory) (section 67, CK-E6)" in e.log(), 5)
        out.append(("said", bool(said), None))
        mem = wait_for(lambda: quote(c, conv, "x").get("why") == "memory", 5)
        out.append(("the next quote memory", bool(mem), quote(c, conv, "x").get("why")))
        write_json(e.sensors_file, dict(ROOM, ram_free_mb=3072 + 60000))   # room for its 50,000 MB: another cause, `start`
        fits = wait_for(lambda: quote(c, conv, "x").get("fits") is True, 5)
        r, s = send(c, conv, "second")
        en = ends(collect(c, s, 15))
        got = en[0] if en else None
        out.append(("room: failed start", bool(fits) and bool(en) and got["reason"] == "failed" and got.get("code") == "start" and "why" not in got, got))
    finally:
        c.close(); e.close()
    e, c, conv = setup("cardexit:50000", scale=0.05)
    try:
        ready(c, conv)
        write_json(e.sensors_file, dict(ROOM, ram_free_mb=3072 + 30000))
        wait_for(lambda: quote(c, conv, "x").get("fits") is True, 5)
        r, s = send(c, conv, "first")
        en = ends(collect(c, s, 15))
        got = en[0] if en else None
        out.append(("an exit with no end: failed load (memory)", bool(en) and got["reason"] == "failed" and got.get("code") == "load" and got.get("why") == "memory", got))
    finally:
        c.close(); e.close()
    report("AS51", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def as52():
    """section 67 (CK-E5, round P87b): a kept need from a head on the card (card_mb 3,000, ram_mb 2,000); the card short
    no longer refuses alone: the head counted in memory at 5,000 (it takes NGL 0 by itself, block-layer-spec 8c)"""
    out = []
    e, c, conv = setup("cardon:3000:2000", scale=0.05)
    try:
        ready(c, conv)
        r, s = send(c, conv, "first"); collect(c, s)
        card = wait_for(lambda: child_card(c), 5)
        out.append(("kept", card == {"ngl": 99, "card_mb": 3000, "ram_mb": 2000, "more_mb": 0}, card))
        for name, cf, rf, want in (("the card short, memory for 5,000", 1024 + 2000, 3072 + 10000, "fits"),
                                   ("the card short, memory for 4,000 only", 1024 + 2000, 3072 + 4000, "memory"),
                                   ("the card's room, memory for 2,500", 1024 + 5000, 3072 + 2500, "fits")):
            # P157b: the card one of its own (card_unified false), as test_models' setroom and test_share's room say it: a
            # Mac's real card is unified, and a room that left the key out took the Mac's own flag (section 74, MAC-I3: a
            # shared memory's card has no room beyond the RAM's), so on the Mac "the card's room, memory for 2,500" was
            # memory's refusal (P156's Mac run), right for a unified card and not this case's separate one
            write_json(e.sensors_file, dict(ROOM, card_free_mb=cf, ram_free_mb=rf, card_unified=False))
            if want == "fits":
                got = wait_for(lambda: quote(c, conv, "x").get("fits") is True, 5)
            else:
                got = wait_for(lambda: quote(c, conv, "x").get("why") == "memory", 5)
            q = quote(c, conv, "x")
            out.append((name, bool(got), (q.get("fits"), q.get("why"))))
    finally:
        c.close(); e.close()
    report("AS52", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


TESTS = {"AS1": as1, "AS2": as2, "AS3": as3, "AS4": as4, "AS5": as5, "RP10": rp10, "AS6": as6, "AS7": as7, "AS8": as8, "AS9": as9,
         "AS10": as10, "AS11": as11, "AS12": as12, "AS13": as13, "AS14": as14, "AS15": as15,
         "AS16": as16, "AS17": as17, "AS18": as18, "AS19": as19, "AS20": as20, "AS21": as21, "AS22": as22, "AS23": as23, "AS24": as24, "AS25": as25, "AS26": as26, "AS27": as27, "AS28": as28, "AS29": as29, "AS30": as30, "AS31": as31, "AS32": as32, "AS33": as33, "AS34": as34, "AS35": as35, "AS36": as36, "AS37": as37, "AS38": as38, "AS39": as39, "AS40": as40, "AS41": as41, "AS42": as42,
         "AS43": as43, "AS44": as44, "AS45": as45, "AS46": as46, "AS47": as47, "AS48": as48, "AS49": as49, "AS50": as50, "AS51": as51, "AS52": as52,
         "AS60": as60, "AS61": as61, "AS62": as62, "AS63": as63, "AS64": as64}

# ---- section 157 (round P148). Written, not run; it needs dn-engine-p148.exe (DN_ENGINE)
def as65():
    """157: head-serve's start carries MT_BLOCK_PROVEN_FILE: its own file in the data folder, not the node's D/proven;
    nothing of earning, of A9 or of the member's ages file"""
    e, c, conv = setup()
    try:
        ok_ready = ready(c, conv)
        r, sub = send(c, conv, MARK)
        collect(c, sub)
        hs = heads(e)
        env = {k.upper(): v for k, v in (hs[0]["env"] if hs else {}).items()}
        pf = env.get("MT_BLOCK_PROVEN_FILE", "")
        want = os.path.join(e.data, "D", "proven-head.txt")
        own = bool(pf) and os.path.normcase(os.path.normpath(pf)) == os.path.normcase(os.path.normpath(want))
        none = sorted(k for k in env if k.startswith(("MT_BLOCK_ECONOMY", "MT_BLOCK_NEWCOMERS", "MT_BLOCK_KEY_AGES")))
        report("AS65", bool(ok_ready) and r.get("ok") and own and not none,
               f"MT_BLOCK_PROVEN_FILE is the head's own file in the data folder {own}; names of earning, of A9 or of a member in its start: {none or 'none'} (157)")
    finally:
        c.close(); e.close()


TESTS.update({"AS65": as65})


# ---------------------------------------------------------------- sections 160 and 162 (P149): written, not run
def net_status(e, state, last=0, age=0):
    """the node's own file of the models' states (directory-spec 12.4), as the node writes it; None: taken away"""
    dd = os.path.join(e.data, "D"); os.makedirs(dd, exist_ok=True)
    p = os.path.join(dd, "models.status")
    with open(p + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"model": HEXM, "state": state, "since": 1700000000, "last_available": last, "blocks": [[1, 4, 0, 0, 0, 0, 0]]}) + "\n")
    os.replace(p + ".tmp", p)
    if age:
        t = time.time() - age; os.utime(p, (t, t))


def as66():
    """160.2 (MS-I2, MS-I3): a model whose answer needs other computers (one unit of three held here) and the node's
    word `NOT_AVAILABLE`: the quote says fits false, why netoff, and a send with an older quote is refused
    not_available, why netoff, with no head started; `AT_RISK` and an old file refuse nothing; a model held whole here
    is never refused by the node's word"""
    e, c, conv = partly_held()
    try:
        fits = ready(c, conv)
        q0 = quote(c, conv, "q")
        n0 = len(heads(e))
        net_status(e, "NOT_AVAILABLE", 1700000100)
        q = wait_for(lambda: (lambda x: x if x.get("why") == "netoff" else None)(quote(c, conv, "q")), 10, 0.3) or {}
        r = c.call("ask.send", {"conv": conv, "text": "q", "quote": q0.get("quote")})
        err = r.get("err") or {}
        refused = not r.get("ok") and err.get("code") == "not_available" and (err.get("d") or {}).get("why") == "netoff"
        no_head = len(heads(e)) == n0
        net_status(e, "AT_RISK")
        back = wait_for(lambda: quote(c, conv, "q").get("fits"), 10, 0.3)
        net_status(e, "NOT_AVAILABLE", 1700000100, age=400)
        time.sleep(5)
        old = quote(c, conv, "q").get("fits")
        report("AS66", bool(fits) and q.get("fits") is False and refused and no_head and bool(back) and bool(old),
               f"ready {bool(fits)}; not available: the quote fits {q.get('fits')} why {q.get('why')}; the send {err.get('code')} why {(err.get('d') or {}).get('why')}, no head started {no_head}; "
               f"at risk: fits {bool(back)}; a file 400 s old: fits {bool(old)}")
    finally:
        c.close(); e.close()
    e, c, conv = setup()   # every slice held here: the node's word refuses nothing (MS-I3)
    try:
        ok_ready = ready(c, conv)
        net_status(e, "NOT_AVAILABLE", 1700000100)
        time.sleep(5)
        r, sub = send(c, conv, "mine")
        evs = collect(c, sub)
        done = bool(ends(evs)) and ends(evs)[0]["reason"] == "done"
        report("AS66b", bool(ok_ready) and r.get("ok") and done, f"a model held whole here with the node's word not available: asked {r.get('ok')}, answered {done}")
    finally:
        c.close(); e.close()


def as67():
    """162.1 (the network's G.36 (s)): the close the engine sends a head after 600 s without a turn (x 0.02) carries
    "why":"idle"; the close of the engine's stop carries the op alone"""
    e, c, conv = setup(scale=0.02, head_start_s=150)
    try:
        ready(c, conv)
        r, sub = send(c, conv, "first")
        collect(c, sub)
        closed = wait_for(lambda: list(stops(e).values()) == ["close"], 25)
        idle = [o for o in head_ops(e) if o.get("op") == "close"]
        r2, s2 = send(c, conv, "second")
        collect(c, s2)
        n_heads = len(heads(e))
    finally:
        # P157b: the engine's own stop by engine.quit, its folder kept: e.close() removes e.base, and with it e.marks, so the
        # second head's ops were read from a folder that no longer was (P156: "the close at the engine's stop []")
        c.close()
        try:
            e.quit(15)
        except Exception:
            pass
    try:
        wait_for(lambda: len(stops(e)) >= 2, 15)
        last = [o for o in head_ops(e) if o.get("op") == "close"][len(idle):]   # the files in their time's order: the second head's
    finally:
        e.close()
    ok = bool(closed) and n_heads == 2 and idle == [{"op": "close", "why": "idle"}] and last == [{"op": "close"}]
    report("AS67", ok, f"closed after its idle time {bool(closed)}; that close {idle}; the close at the engine's stop {last}")


TESTS.update({"AS66": as66, "AS67": as67})


if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
