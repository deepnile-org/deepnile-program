#!/usr/bin/env python3
"""Adding a computer by its 9-digit code, the engine's half (docs/program-spec.md 92, round P83): DP1-DP8 with
test_profile's engine and fake_node.py's pake lines (link-pake-spec 12.2 and 12.3, scripted by MARKDIR/pake.json).
The code and the new device's name are the suite's own; this computer's own name is never printed (its length only).
Round P84 (program-spec 94, link-pake-spec 12.8): every pairing is an own pairing; DP1-DP8 run with the own forms
(94.7's DP14) and DP9-DP13 test the owner's step: the history key sealed on the home (histseal_ref.py opens it with the
suite's own seeds, written as the computers' device keys before each engine starts), kept on the new computer, and the
.owner that makes it `joined`.

    python tools/engine/test/test_pair.py [DP1 ...]
"""
import glob
import hashlib
import json
import os
import re
import signal
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import WIN, key_at_rest, report, run, wait_for  # noqa: E402
from histseal_ref import ed_pub, field13, link_of, open_, ownrec, seal, seed_of  # noqa: E402
from test_profile import agree, engine, marks, node_state  # noqa: E402

CODE = "428913705"
NAME = "Lab Mac عربي"   # the new device's name in the fake node's status (DP-I2: never in a log)
SYSTEM = "macOS 26.6"
STATUS = "PAKE state=CONFIRM role=H tries=4 name=%s system=%s" % (urllib.parse.quote(NAME, safe=""), urllib.parse.quote(SYSTEM, safe=""))
HOME_FLOW = {"show": {"answer": "code %s life 300" % CODE,
                      "events": [[0.1, {"state": "showing", "tries_left": 5}], [0.4, {"state": "showing", "tries_left": 4}],
                                 [0.4, {"state": "confirm", "tries_left": 4}]]},
             "status": STATUS,
             "approve yes": {"answer": "ok", "events": [[0.1, {"state": "pairing"}], [0.3, {"state": "done"}]]}}

# P84: the suite's own seeds (never a computer's real key): the two computers' device keys, the owner, another owner,
# the history key, the recovery key's public half
H_SEED = hashlib.sha256(b"P84 the home's device key").digest()
N_SEED = hashlib.sha256(b"P84 the new computer's device key").digest()
OWNER = hashlib.sha256(b"P84 the owner key").digest()
OTHER = hashlib.sha256(b"P84 another owner's key").digest()
HK = hashlib.sha256(b"P84 the history key").digest()
HK2 = hashlib.sha256(b"P84 another history key").digest()
REC = ed_pub(hashlib.sha256(b"P84 the recovery key").digest())
HOME_FLOW["key"] = {"answer": "key " + link_of(N_SEED).hex(), "events": []}   # 12.8: N's static link key, in CONFIRM


def script(e, s):
    with open(os.path.join(e.marks, "pake.json"), "w", encoding="utf-8") as f:
        json.dump(s, f)


def keyfile(e, name, data):
    """a key file in the data folder before the engine starts (the plain form: 64 hex and a newline, mode 0600)"""
    d = os.path.join(e.data, "keys")
    os.makedirs(d, mode=0o700, exist_ok=True)
    fn = os.path.join(d, name)
    with open(fn, "wb") as f:
        f.write(data)
    if not WIN:
        os.chmod(fn, 0o600)
    return fn


def home_keys(e):
    keyfile(e, "device.key", (H_SEED.hex() + "\n").encode())
    keyfile(e, "history.key", (HK.hex() + "\n").encode())


def new_keys(e):
    keyfile(e, "device.key", (N_SEED.hex() + "\n").encode())


def newest(e):
    ms = [m for m in marks(e, "node-") if isinstance(m, dict)]
    return max(ms, key=lambda m: m.get("at", 0)) if ms else {}


def up(owner, pre=None):
    """an engine, agreed; with owner, its owner key made and the node up with --owner-key (94.1: started again at
    id.owner.new when it ran before it); pre writes files into its data folder before it starts"""
    e, _ = engine("normal", start=False)
    if pre:
        pre(e)
    e.start()
    c = e.chan()
    agree(c)
    if owner:
        r = c.call("id.owner.new")
        assert r.get("ok"), r
        ok = wait_for(lambda: "--owner-key" in newest(e).get("argv", []) and node_state(c) == "up", 20)
    else:
        ok = wait_for(lambda: node_state(c) == "up", 15)
    return e, c, bool(ok)


def pev(c):
    return [m["d"] for m in c.events if m.get("ev") == "device.pair"]


def until(c, pred, timeout=10):
    return bool(wait_for(lambda: pred(pev(c)) or c.wait_event(lambda x: False, 0.1), timeout))


def has(state, why=None):
    return lambda ev: any(x.get("state") == state and (why is None or x.get("why") == why) for x in ev)


def dedup(xs):
    out = []
    for x in xs:
        if not out or out[-1] != x:
            out.append(x)
    return out


def owner_text(owner=OWNER, rec_owner=None, dev_seed=N_SEED):
    """keys/device.key.owner as N's node writes it at the owner's step: field 13, then the OWNREC, as hex lines"""
    return field13(owner, ed_pub(dev_seed)).hex() + "\n" + ownrec(rec_owner or owner, REC, 1764720000).hex() + "\n"


def new_flow(e, c, history, key=None, owner=None, end=None):
    """N's own flow: enter; looking, found, pairing, then the node's done (its .owner written just before it, as the
    node does) or `end`; `pake history` answered `history`, `pake key` answered `key`. The events this flow saw"""
    first = len(pev(c))
    done = {"state": "done"}
    if owner is not None:
        done["_write"] = [os.path.join(e.data, "keys", "device.key.owner"), owner]
    s = {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.2, {"state": "found"}],
                                              [0.2, {"state": "pairing"}], [0.2, end or done]]},
         "history": {"answer": history, "events": []}}
    if key is not None:
        s["key"] = {"answer": key, "events": []}
    script(e, s)
    r = c.call("device.pair.enter", {"code": CODE})
    until(c, lambda ev: any(x.get("state") in ("done", "failed") for x in ev[first:]), 10)
    return r, pev(c)[first:]


def hist_value(e):
    """N's history.key: (exists, its form right, its 32 bytes or None when the suite cannot read the form)"""
    fn = os.path.join(e.data, "keys", "history.key")
    if not os.path.exists(fn):
        return False, False, None
    raw = open(fn, "rb").read()
    form = raw.startswith(b"DNK1D") and re.search(rb"[0-9a-f]{64}", raw) is None if WIN else key_at_rest(fn)
    return True, form, seed_of(fn)


def secrets_in(text, *bs):
    """which of these byte strings (as hex) the text holds"""
    return [b.hex()[:8] for b in bs if b and b.hex() in text]


def lines(e):
    out = []
    for fn in sorted(glob.glob(os.path.join(e.marks, "node-pake-*.txt"))):
        with open(fn, encoding="utf-8") as f:
            out += [json.loads(ln)["line"] for ln in f if ln.strip()]
    return out


def err(r):
    x = r.get("err") or {}
    return (x.get("code"), (x.get("d") or {}).get("why"))


def node_pids(e):
    out = []
    for fn in glob.glob(os.path.join(e.marks, "node-[0-9]*.json")):
        out.append(int(os.path.basename(fn)[5:-5]))
    return out


def home_flow(e, c):
    """DP1's flow: new, showing, confirm (named by the status), approve yes, pairing, done; what it saw"""
    script(e, HOME_FLOW)
    r = c.call("device.pair.new")
    conf = until(c, lambda ev: any(x.get("state") == "confirm" and x.get("name") for x in ev))
    g1 = c.call("device.pair.get").get("r") or {}
    a = c.call("device.pair.approve", {"yes": True})
    done = until(c, has("done"))
    return r, conf, g1, a, done


def dp1():
    """the home's flow: the code in new's answer alone; showing (tries left), confirm with the new device's name and
    system, approve, pairing, done; the lines the node got: show with a drawn name, status, approve yes"""
    e, c, ok_up = up(True)
    try:
        r, conf, g1, a, done = home_flow(e, c)
        got = r.get("r") or {}
        ev = pev(c)
        cf = next((x for x in ev if x.get("state") == "confirm"), {})
        tries = [x.get("tries_left") for x in ev if x.get("state") == "showing"]
        states = dedup([x["state"] for x in ev])
        ls = lines(e)
        log = e.log()
        evtext = json.dumps(ev, ensure_ascii=False)
        ok = (ok_up and got.get("code") == CODE and got.get("life_s") == 300 and conf and cf.get("name") == NAME and cf.get("system") == SYSTEM
              and "code" not in g1 and g1.get("name") == NAME and a.get("ok") and done and states == ["showing", "confirm", "pairing", "done"]
              and 4 in tries and CODE not in log and CODE not in evtext and NAME not in log
              and bool(ls) and re.fullmatch(r"pake show own-[0-9a-f]{8} own", ls[0]) is not None and "pake status" in ls and "pake approve yes" in ls)
        report("DP1", ok, f"node up {ok_up}; new's answer: the code {got.get('code') == CODE}, life {got.get('life_s')}; states {states}; tries left seen {tries}; "
               f"confirm named {cf.get('name') == NAME} ({cf.get('system')}); get in confirm without the code {'code' not in g1}; approve {a.get('ok')}; "
               f"the code in the log {CODE in log}, in an event {CODE in evtext}; the name in the log {NAME in log}; the node's lines {[' '.join(x.split()[:2]) for x in ls]}")
        c.close()
    finally:
        e.close()


def dp2():
    """the new device's flow: enter with this computer's name and system percent-encoded and a drawn name; looking (the
    home's drop said), found, pairing, done; the code never in the log"""
    e, c, ok_up = up(False, new_keys)
    try:
        own = {"state": "done", "_write": [os.path.join(e.data, "keys", "device.key.owner"), owner_text()]}
        script(e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.3, {"state": "looking", "dropped": 2}],
                                                        [0.3, {"state": "found"}], [0.2, {"state": "pairing"}], [0.2, own]]},
                   "history": {"answer": "history none", "events": []}})
        r = c.call("device.pair.enter", {"code": CODE})
        done = until(c, has("done"))
        ev = pev(c)
        states = dedup([x["state"] for x in ev])
        dropped = any(x.get("state") == "looking" and x.get("dropped") is True for x in ev)
        ls = lines(e)
        m = re.fullmatch(r"pake enter (\d{9}) (\S+) (\S+) (own-[0-9a-f]{8}) own", ls[0]) if ls else None
        dev = urllib.parse.unquote(m.group(2)) if m else ""
        sysn = urllib.parse.unquote(m.group(3)) if m else ""
        pct = bool(m) and all(re.fullmatch(r"(?:[A-Za-z0-9._~-]|%[0-9A-F]{2})+", m.group(i)) for i in (2, 3))
        if sys.platform == "win32":
            sys_ok = sysn in ("Windows 10", "Windows 11")
        elif sys.platform == "darwin":
            sys_ok = re.fullmatch(r"macOS \d+(\.\d+)?", sysn) is not None
        else:
            sys_ok = bool(sysn) and not sysn.startswith(("Windows", "macOS"))
        log = e.log()
        ok = (ok_up and r.get("ok") and m is not None and m.group(1) == CODE and pct and 0 < len(dev.encode()) <= 64 and 0 < len(sysn.encode()) <= 32
              and sys_ok and done and states == ["looking", "found", "pairing", "done"] and dropped and CODE not in log)
        report("DP2", ok, f"node up {ok_up}; enter {r.get('ok')}; the line: code {bool(m) and m.group(1) == CODE}, percent-encoded {pct}, "
               f"this computer's name {len(dev.encode())} bytes, the system {sysn!r} ({sys_ok}), a drawn name {bool(m)}; states {states}; "
               f"the home's drop said {dropped}; the code in the log {CODE in log}; the lines {[' '.join(x.split()[:2]) for x in ls]}")
        c.close()
    finally:
        e.close()


def dp3():
    """refusals: new on a device without the owner key, codes not of nine digits, approve outside confirm, cancel with
    nothing running ({}); on the home device: enter, a second new while one runs, approve while showing; nothing
    refused reached the node"""
    e, c, ok_up = up(False)
    try:
        n1 = c.call("device.pair.new")
        bad = [c.call("device.pair.enter", {"code": x}) for x in ("12345678", "12345678a", "4289137050", "٤٢٨913705")]
        b_num = c.call("device.pair.enter", {"code": 428913705})
        ap = c.call("device.pair.approve", {"yes": True})
        ap_bad = c.call("device.pair.approve", {"yes": "yes"})
        cn = c.call("device.pair.cancel")
        sent1 = lines(e)
        c.close()
    finally:
        e.close()
    e2, c2, ok2 = up(True)
    try:
        en = c2.call("device.pair.enter", {"code": CODE})
        first = c2.call("device.pair.new")
        until(c2, has("showing"))
        again = c2.call("device.pair.new")
        ap2 = c2.call("device.pair.approve", {"yes": True})
        sent2 = lines(e2)
        c2.close()
    finally:
        e2.close()
    ok = (ok_up and ok2 and err(n1) == ("not_available", "not_home") and all(err(b) == ("bad_request", "code") for b in bad + [b_num])
          and err(ap) == ("not_ready", "not_waiting") and err(ap_bad) == ("bad_request", "yes") and cn.get("ok") and not sent1
          and err(en) == ("not_available", "is_home") and first.get("ok") and err(again) == ("busy", "pairing")
          and err(ap2) == ("not_ready", "not_waiting") and len(sent2) == 1 and sent2[0].startswith("pake show "))
    report("DP3", ok, f"new without the owner key {err(n1)}; codes not nine digits {[err(b)[0] for b in bad + [b_num]]}; approve outside confirm {err(ap)}, "
           f"its yes not a bool {err(ap_bad)}; cancel with nothing running {cn.get('ok')}; lines sent {len(sent1)}; on the home: enter {err(en)}, "
           f"a second new {err(again)}, approve while showing {err(ap2)}; lines sent {[x.split(' own-')[0] for x in sent2]}")


def dp4():
    """the node's err to show: new answered not_available (node), the state failed (node), the node's words in the log
    with no run of digits; a next new is taken"""
    e, c, ok_up = up(True)
    try:
        script(e, {"show": {"answer": "err a pairing is under way (pake cancel first) 4289137", "events": []}})
        r = c.call("device.pair.new")
        failed = until(c, has("failed", "node"))
        g1 = c.call("device.pair.get").get("r") or {}
        log = e.log()
        script(e, {})
        r2 = c.call("device.pair.new")
        ok = (ok_up and err(r) == ("not_available", "node") and failed and g1.get("state") == "failed" and g1.get("why") == "node"
              and "the node refused pake show: err a pairing is under way (pake cancel first) [digits]" in log and "4289137" not in log and r2.get("ok"))
        report("DP4", ok, f"new {err(r)}; failed node {failed}; get {g1.get('state')} {g1.get('why')}; the node's words logged, digits masked "
               f"{'(pake cancel first) [digits]' in log}; the next new {r2.get('ok')}")
        c.close()
    finally:
        e.close()


def dp5():
    """the node stopped during a pairing (12.1 (e): the pairing is lost): failed node_gone; the node started again,
    a new pairing is taken"""
    e, c, ok_up = up(True)
    try:
        r = c.call("device.pair.new")
        showing = until(c, has("showing"))
        pids = node_pids(e)
        for p in pids:
            try:
                os.kill(p, signal.SIGTERM)
            except OSError:
                pass
        gone = until(c, has("failed", "node_gone"), 15)
        g1 = c.call("device.pair.get").get("r") or {}
        back = wait_for(lambda: node_state(c) == "up" and len(node_pids(e)) > len(pids), 30)
        r2 = c.call("device.pair.new")
        ok = ok_up and r.get("ok") and showing and gone and g1.get("why") == "node_gone" and "code" not in g1 and bool(back) and r2.get("ok")
        report("DP5", ok, f"new {r.get('ok')}, showing {showing}; the node stopped: failed node_gone {gone}; get {g1.get('state')} {g1.get('why')}, "
               f"the code kept {'code' in g1}; the node up again {bool(back)}; a new pairing {r2.get('ok')}")
        c.close()
    finally:
        e.close()


def dp6():
    """the backstop (DP-I5): a node that says nothing after showing, its code's life 2 s: after life and 120 s (scaled
    0.05: about 6 s) the engine sends pake cancel and the state is failed timeout"""
    e, c, ok_up = up(True)
    try:
        script(e, {"show": {"answer": "code %s life 2" % CODE, "events": [[0.1, {"state": "showing", "tries_left": 5}]]},
                   "cancel": {"answer": "ok", "events": []}})
        r = c.call("device.pair.new")
        early = until(c, has("failed"), 3)
        timeout = until(c, has("failed", "timeout"), 15)
        sent = wait_for(lambda: "pake cancel" in lines(e), 5)
        ok = ok_up and (r.get("r") or {}).get("life_s") == 2 and not early and timeout and bool(sent)
        report("DP6", ok, f"life {(r.get('r') or {}).get('life_s')}; ended before 3 s {early}; failed timeout {timeout}; pake cancel sent {bool(sent)}")
        c.close()
    finally:
        e.close()


def dp7():
    """a page opened again during showing: get gives the code and the time left and follows the events; a cancel from
    it reaches both pages (failed cancelled); then get has no code"""
    e, c, ok_up = up(True)
    try:
        script(e, {"show": {"answer": "code %s life 300" % CODE, "events": [[0.1, {"state": "showing", "tries_left": 5}], [1.2, {"state": "showing", "tries_left": 4}]]}})
        r = c.call("device.pair.new")
        until(c, has("showing"))
        c2 = e.chan()
        g = c2.call("device.pair.get").get("r") or {}
        follows = until(c2, lambda ev: any(x.get("tries_left") == 4 for x in ev), 6)
        cn = c2.call("device.pair.cancel")
        both = until(c, has("failed", "cancelled")) and until(c2, has("failed", "cancelled"))
        g2 = c2.call("device.pair.get").get("r") or {}
        ok = (ok_up and r.get("ok") and g.get("code") == CODE and g.get("state") == "showing" and 0 < (g.get("life_left_s") or 0) <= 300
              and follows and cn.get("ok") and both and "code" not in g2 and g2.get("why") == "cancelled")
        report("DP7", ok, f"the second page's get: the code {g.get('code') == CODE}, {g.get('life_left_s')} s left; it follows the events {follows}; "
               f"its cancel {cn.get('ok')}, both pages told {both}; get after it: the code {'code' in g2}, {g2.get('state')} {g2.get('why')}")
        c2.close()
        c.close()
    finally:
        e.close()


def dp8():
    """DP-I1 and DP-I2 searched whole: the home's flow seen by two pages; the code in new's answer and get's alone, the
    new device's name in confirm's event and get alone: neither in the log, any other event, state.get, or any file of
    the data folder"""
    e, c, ok_up = up(True)
    try:
        c2 = e.chan()
        c2.call("device.pair.get")
        r, conf, g1, a, done = home_flow(e, c)
        until(c2, has("done"))
        st = json.dumps(c.call("state.get").get("r"), ensure_ascii=False)
        evs = [x for x in pev(c) + pev(c2)]
        named = [x for x in evs if NAME in json.dumps(x, ensure_ascii=False)]
        coded = [x for x in evs if CODE in json.dumps(x, ensure_ascii=False)]
        log = e.log()
        files = []
        for root, _, fs in os.walk(e.data):
            for fn in fs:
                try:
                    with open(os.path.join(root, fn), "rb") as f:
                        b = f.read()
                except OSError:
                    continue
                if CODE.encode() in b or NAME.encode("utf-8") in b:
                    files.append(os.path.relpath(os.path.join(root, fn), e.data))
        ok = (ok_up and (r.get("r") or {}).get("code") == CODE and done and conf and not coded and all(x.get("state") == "confirm" for x in named)
              and len(named) >= 1 and CODE not in log and NAME not in log and CODE not in st and NAME not in st and not files)
        report("DP8", ok, f"the flow done {done}; events with the code {len(coded)}; events with the name {len(named)} (all confirm: "
               f"{all(x.get('state') == 'confirm' for x in named)}); in the log: the code {CODE in log}, the name {NAME in log}; in state.get: "
               f"{CODE in st or NAME in st}; files of the data folder holding either: {files or 'none'}")
        c2.close()
        c.close()
    finally:
        e.close()


def dp9():
    """94.7 DP9, the home's own flow: show NAME own; at the approve pake key, pake history HEX, pake approve yes in that
    order; HEX opened with the new computer's link secret and the home's link key gives the home's history key; none of
    the secrets or the sealed bytes in the log"""
    e, c, ok_up = up(True, home_keys)
    try:
        r, conf, g1, a, done = home_flow(e, c)
        ls = lines(e)
        hist = [x for x in ls if x.startswith("pake history ")]
        idx = {k: next((i for i, x in enumerate(ls) if x == k or (k == "history" and x.startswith("pake history "))), -1)
               for k in ("pake key", "history", "pake approve yes")}
        order = -1 < idx["pake key"] < idx["history"] < idx["pake approve yes"]
        blob = bytes.fromhex(hist[0][13:]) if len(hist) == 1 else b""
        opened = open_(blob, N_SEED, link_of(H_SEED)) if blob else None
        log = e.log()
        leaked = secrets_in(log, blob, HK, H_SEED, N_SEED, link_of(N_SEED), link_of(H_SEED))
        runs64 = re.findall(r"[0-9a-f]{64}", log)
        said = "the history key given, sealed for the new computer" in log
        ok = (ok_up and r.get("ok") and conf and a.get("ok") and done and re.fullmatch(r"pake show own-[0-9a-f]{8} own", ls[0] if ls else "") is not None
              and order and len(blob) == 85 and opened == HK and not leaked and not runs64 and said)
        report("DP9", ok, f"node up with --owner-key {ok_up}; the flow: confirm {conf}, approve {a.get('ok')}, done {done}; the lines in order "
               f"key, history, approve {order} ({[' '.join(x.split()[:2]) for x in ls]}); the sealed bytes {len(blob)}, opened by the suite to the "
               f"home's history key {opened == HK}; in the log: secrets {leaked or 'none'}, 64-hex runs {len(runs64)}; said {said}")
        c.close()
    finally:
        e.close()


def dp10():
    """94.7 DP10, the new computer's own flow: enter ... own; at the node's done one pake history and one pake key; the
    suite's sealed bytes give a history.key of its 32 bytes in the protected form; id.get says joined (recovery none);
    the first run's step is measure; conv.list answers (it was not_ready before); the page heard done once"""
    e, c, ok_up = up(False, new_keys)
    try:
        before = err(c.call("conv.list"))
        blob = seal(os.urandom(32), H_SEED, link_of(N_SEED), HK)
        r, ev = new_flow(e, c, "history " + blob.hex(), "key " + link_of(H_SEED).hex(), owner_text())
        states = dedup([x["state"] for x in ev])
        ls = lines(e)
        there, form, val = hist_value(e)
        idg = (c.call("id.get").get("r") or {}).get("owner") or {}
        step = ((c.call("state.get").get("r") or {}).get("first_run") or {}).get("step")
        cl = c.call("conv.list")
        log = e.log()
        leaked = secrets_in(log, blob, HK, N_SEED, link_of(N_SEED), link_of(H_SEED))
        val_ok = val == HK if val is not None else True
        fn = os.path.join(e.data, "keys", "device.key.owner")   # 94.4: a .owner that stops checking (one hex of field 13's signature)
        txt = open(fn, encoding="ascii").read()
        with open(fn, "w", encoding="ascii", newline="\n") as f:
            f.write(txt[:100] + ("1" if txt[100] != "1" else "2") + txt[101:])
        cl2 = err(c.call("conv.list"))
        st2 = ((c.call("id.get").get("r") or {}).get("owner") or {}).get("state")
        said2 = e.log().count("does not check")
        ok = (ok_up and r.get("ok") and states == ["looking", "found", "pairing", "done"] and sum(1 for x in ev if x.get("state") == "done") == 1
              and bool(ls) and ls[0].endswith(" own") and ls[1:] == ["pake history", "pake key"] and there and form and val_ok
              and idg.get("state") == "joined" and idg.get("recovery") == "none" and step == "measure" and before == ("not_ready", None) and cl.get("ok")
              and not leaked and "the history key was kept" in log and cl2 == ("not_ready", None) and st2 == "none" and said2 == 1)
        report("DP10", ok, f"enter {r.get('ok')}; states {states}; the lines {[' '.join(x.split()[:2]) for x in ls]}; history.key there {there}, "
               f"protected form {form}, the suite's 32 bytes {val == HK if val is not None else 'unread (keyring form)'}; id.get {idg.get('state')} "
               f"(recovery {idg.get('recovery')}); first run's step {step}; conv.list before {before}, after {cl.get('ok')}; secrets in the log {leaked or 'none'}; "
               f"the .owner edited: conv.list {cl2}, id.get {st2}, said {said2} time(s)")
        c.close()
    finally:
        e.close()


def dp11():
    """94.7 DP11, the refusals on the new computer: (a) the bytes with one changed, (b) the home's link key wrong:
    failed history, no history.key; (c) history none: done, no history.key, conv.list err.history_key; (d) a .owner whose
    field 13 is by another owner than its OWNREC's, then one over another device's key: failed owner file, the state
    none; (e) a different history key with a conversation file: kept, failed history"""
    e, c, ok_up = up(False, new_keys)
    try:
        good_key = "key " + link_of(H_SEED).hex()
        blob = bytearray(seal(os.urandom(32), H_SEED, link_of(N_SEED), HK))
        blob[60] ^= 1
        _, ev_a = new_flow(e, c, "history " + bytes(blob).hex(), good_key, owner_text())
        a_ok = has("failed", "history")(ev_a) and not hist_value(e)[0]
        blob2 = seal(os.urandom(32), H_SEED, link_of(N_SEED), HK)
        _, ev_b = new_flow(e, c, "history " + blob2.hex(), "key " + link_of(OTHER).hex(), owner_text())
        b_ok = has("failed", "history")(ev_b) and not hist_value(e)[0]
        _, ev_c = new_flow(e, c, "history none", None, owner_text())
        cl = c.call("conv.list")
        c_ok = has("done")(ev_c) and not hist_value(e)[0] and (cl.get("err") or {}).get("key") == "err.history_key" and "pake key" not in lines(e)[-2:]
        log = e.log()
        c.close()
    finally:
        e.close()
    e2, c2, ok2 = up(False, new_keys)
    try:
        _, ev_d = new_flow(e2, c2, "history none", None, owner_text(owner=OTHER, rec_owner=OWNER))
        st_d = ((c2.call("id.get").get("r") or {}).get("owner") or {}).get("state")
        _, ev_d2 = new_flow(e2, c2, "history none", None, owner_text(dev_seed=H_SEED))
        st_d2 = ((c2.call("id.get").get("r") or {}).get("owner") or {}).get("state")
        d_ok = has("failed", "owner file")(ev_d) and st_d == "none" and has("failed", "owner file")(ev_d2) and st_d2 == "none"
        log2 = e2.log()
        c2.close()
    finally:
        e2.close()

    def pre_e(e):
        new_keys(e)
        keyfile(e, "history.key", (HK2.hex() + "\n").encode())
        hd = os.path.join(e.data, "history")
        os.makedirs(hd, exist_ok=True)
        with open(os.path.join(hd, "0123456789abcdef0123456789abcdef.dnh"), "wb") as f:
            f.write(b"a conversation's file (the suite's stand-in)")
    e3, c3, ok3 = up(False, pre_e)
    try:
        hk_before = open(os.path.join(e3.data, "keys", "history.key"), "rb").read()
        blob3 = seal(os.urandom(32), H_SEED, link_of(N_SEED), HK)
        _, ev_e = new_flow(e3, c3, "history " + blob3.hex(), "key " + link_of(H_SEED).hex(), owner_text())
        kept = open(os.path.join(e3.data, "keys", "history.key"), "rb").read() == hk_before
        log3 = e3.log()
        e_ok = has("failed", "history")(ev_e) and kept and "a different history key is here, with conversations: kept as it is" in log3
        c3.close()
    finally:
        e3.close()
    leaked = secrets_in(log + log2 + log3, HK, HK2, N_SEED, bytes(blob), blob2, blob3)
    ok = ok_up and ok2 and ok3 and a_ok and b_ok and c_ok and d_ok and e_ok and not leaked
    report("DP11", ok, f"(a) one byte changed: failed history, no history.key {a_ok}; (b) the home's link key wrong {b_ok}; (c) history none: "
           f"done, no key, conv.list {(cl.get('err') or {}).get('key')} {c_ok}; (d) field 13 by another owner: failed owner file, state {st_d}; "
           f"over another device's key: state {st_d2} {d_ok}; (e) a different key with a conversation: kept {kept}, failed history {e_ok}; "
           f"secrets in the logs {leaked or 'none'}")


def dp12():
    """94.7 DP12: the node's own whys reach the page as given (N: "another owner"; H: "owner unanswered" after the
    approve); on H, pake key refused: pake cancel sent, no history given, no approve, failed node"""
    e, c, ok_up = up(False, new_keys)
    try:
        _, ev = new_flow(e, c, "history none", None, None, end={"state": "failed", "why": "another owner"})
        n_ok = has("failed", "another owner")(ev)
        c.close()
    finally:
        e.close()
    e2, c2, ok2 = up(True, home_keys)
    try:
        flow = dict(HOME_FLOW)
        flow["approve yes"] = {"answer": "ok", "events": [[0.1, {"state": "pairing"}], [0.3, {"state": "failed", "why": "owner unanswered"}]]}
        script(e2, flow)
        c2.call("device.pair.new")
        until(c2, lambda ev: any(x.get("state") == "confirm" and x.get("name") for x in ev))
        a1 = c2.call("device.pair.approve", {"yes": True})
        h_ok = until(c2, has("failed", "owner unanswered"))
        first = len(pev(c2))
        n_lines = len(lines(e2))
        flow2 = dict(HOME_FLOW)
        flow2["key"] = {"answer": "err no key yet", "events": []}
        script(e2, flow2)
        c2.call("device.pair.new")
        until(c2, lambda ev: any(x.get("state") == "confirm" and x.get("name") for x in ev[first:]))
        a2 = c2.call("device.pair.approve", {"yes": True})
        failed = until(c2, lambda ev: has("failed", "node")(ev[first:]))
        sent = wait_for(lambda: "pake cancel" in lines(e2)[n_lines:], 5)
        after = lines(e2)[n_lines:]
        k_ok = (err(a2) == ("not_available", "node") and failed and bool(sent) and not any(x.startswith("pake history") for x in after)
                and "pake approve yes" not in after)
        c2.close()
    finally:
        e2.close()
    ok = ok_up and ok2 and n_ok and a1.get("ok") and h_ok and k_ok
    report("DP12", ok, f"N: the node's \"another owner\" to the page {n_ok}; H: \"owner unanswered\" after the approve {h_ok}; pake key refused: "
           f"the approve {err(a2)}, failed node {failed}, pake cancel sent {bool(sent)}, the lines after {[' '.join(x.split()[:2]) for x in after]}")


def dp13():
    """94.7 DP13: id.owner.new starts the node again, its new command line holding --owner-key (the one before did not);
    a node that answers `err own needs --owner-key` makes device.pair.new not_ready node, and nothing starts"""
    e, _ = engine("normal")
    try:
        c = e.chan()
        agree(c)
        up1 = wait_for(lambda: node_state(c) == "up", 15)
        before = newest(e).get("argv", [])
        r = c.call("id.owner.new")
        again = wait_for(lambda: "--owner-key" in newest(e).get("argv", []) and node_state(c) == "up", 20)
        starts = len([m for m in marks(e, "node-") if isinstance(m, dict)])
        said = "started again, so it runs with the owner key" in e.log()
        script(e, {"show": {"answer": "err own needs --owner-key", "events": []}})
        n = c.call("device.pair.new")
        g = c.call("device.pair.get").get("r") or {}
        ok = (bool(up1) and "--owner-key" not in before and r.get("ok") and bool(again) and starts >= 2 and said
              and err(n) == ("not_ready", "node") and g.get("state") not in ("showing", "failed"))
        report("DP13", ok, f"the first node without --owner-key {'--owner-key' not in before}; id.owner.new {r.get('ok')}; started again with it "
               f"{bool(again)} ({starts} starts, said {said}); new against a node that needs it {err(n)}; the state after {g.get('state')}")
        c.close()
    finally:
        e.close()


def dp15():
    """95.2 (G1): enter's answer gives this computer's own name and system, the very ones its line sent; get on the new
    side gives them in looking and found; no device.pair event holds them; the log has neither (a name of 6 bytes or
    more is searched for, a shorter one could be any word)"""
    e, c, ok_up = up(False, new_keys)
    try:
        script(e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.8, {"state": "found"}]]},
                   "cancel": {"answer": "ok", "events": [[0.05, {"state": "failed", "why": "cancelled"}]]}})
        r = c.call("device.pair.enter", {"code": CODE})
        got = r.get("r") or {}
        until(c, has("looking"))
        g1 = c.call("device.pair.get").get("r") or {}
        until(c, has("found"))
        g2 = c.call("device.pair.get").get("r") or {}
        c.call("device.pair.cancel")
        until(c, has("failed", "cancelled"))
        g3 = c.call("device.pair.get").get("r") or {}
        ls = lines(e)
        m = re.fullmatch(r"pake enter (\d{9}) (\S+) (\S+) (own-[0-9a-f]{8}) own", ls[0]) if ls else None
        dev = urllib.parse.unquote(m.group(2)) if m else ""
        sysn = urllib.parse.unquote(m.group(3)) if m else ""
        in_ev = [x for x in pev(c) if "name" in x or "system" in x]
        log = e.log()
        searched = len(dev.encode()) >= 6
        ok = (ok_up and r.get("ok") and bool(dev) and got.get("name") == dev and got.get("system") == sysn
              and g1.get("state") == "looking" and g1.get("name") == dev and g1.get("system") == sysn
              and g2.get("state") == "found" and g2.get("name") == dev and g2.get("system") == sysn
              and "name" not in g3 and not in_ev and (not searched or dev not in log) and sysn not in log)
        report("DP15", ok, f"enter's answer: this computer's name {got.get('name') == dev} ({len(dev.encode())} bytes), its system {got.get('system')!r}; "
               f"get in looking {g1.get('name') == dev}, in found {g2.get('name') == dev}, after the cancel without them {'name' not in g3}; "
               f"events holding a name {len(in_ev)}; in the log: the name {dev in log if searched else 'not searched (short)'}, the system {sysn in log}")
        c.close()
    finally:
        e.close()


# ---- round P86 (program-spec 96): "Join my other computers instead", a home made by mistake joins the others
KEEP = ("owner.key", "owner.key.ownrec", "device.key.owner", "history.key")   # 96.2: what a failure gives back byte for byte


def mistaken(e):
    """the computer that pressed "Yes, it's my first" by mistake: N's device key (the seal is made for it) and a
    history key of its own, HK2"""
    new_keys(e)
    keyfile(e, "history.key", (HK2.hex() + "\n").encode())


def some_history(c):
    """two conversations (the second renamed: two records) and a project, made on the mistaken home"""
    a = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "First by mistake"})["r"]["conv"]
    b = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Second"})["r"]["conv"]
    c.call("conv.rename", {"conv": b, "title": "Second, renamed"})
    c.call("project.new", {"name": "Lantern", "instructions": "One line."})
    return [a, b]


def snapshot(c, convs):
    """what the engine opens: each conversation's records (kind, id, parent, time) and the projects' names"""
    out = {}
    for v in convs:
        g = c.call("conv.get", {"conv": v})
        out[v] = [(r.get("t"), r.get("id"), r.get("parent"), r.get("time")) for r in (g.get("r") or {}).get("records", [])] if g.get("ok") else err(g)
    pl = c.call("project.list")
    out["projects"] = sorted(x.get("name") for x in (pl.get("r") or {}).get("projects", [])) if pl.get("ok") else err(pl)
    return out


def key_bytes(e):
    d = os.path.join(e.data, "keys")
    return {n: open(os.path.join(d, n), "rb").read() if os.path.exists(os.path.join(d, n)) else None for n in KEEP}


def joined_ok(e):
    """the suite's seal of HK for N's link key, the home's link key, N's .owner of OWNER: a join that succeeds"""
    blob = seal(os.urandom(32), H_SEED, link_of(N_SEED), HK)
    return "history " + blob.hex(), "key " + link_of(H_SEED).hex(), owner_text()


def instead_flow(e, c, history, key=None, owner=None, end=None, found_at=0.2):
    """enter with instead: leaving, then the fake node's looking, found, pairing and done (or `end`); what it saw"""
    first = len(pev(c))
    done = {"state": "done"}
    if owner is not None:
        done["_write"] = [os.path.join(e.data, "keys", "device.key.owner"), owner]
    s = {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [found_at, {"state": "found"}],
                                              [0.2, {"state": "pairing"}], [0.2, end or done]]},
         "history": {"answer": history, "events": []}}
    if key is not None:
        s["key"] = {"answer": key, "events": []}
    script(e, s)
    r = c.call("device.pair.enter", {"code": CODE, "instead": True})
    until(c, lambda ev: any(x.get("state") in ("done", "failed") for x in ev[first:]), 20)
    return r, pev(c)[first:]


def owner_argv(e):
    return "--owner-key" in newest(e).get("argv", [])


def dp16():
    """96.10 DP16: a mistaken home with two conversations and a project joins: the enter's answer names this computer;
    leaving, then looking ... done with `moved` 3; the node started again without --owner-key and given `pake enter
    ... own`; every conversation and the project open with the same records under the owner's key; keys/left gone,
    no owner key, `joined`, recovery none, `instead` false; no code or key in the log"""
    e, c, ok_up = up(True, mistaken)
    try:
        convs = some_history(c)
        before = snapshot(c, convs)
        inst0 = (c.call("id.get").get("r") or {}).get("instead")
        h, k, o = joined_ok(e)
        r, ev = instead_flow(e, c, h, k, o)
        states = dedup([x["state"] for x in ev])
        done = next((x for x in ev if x.get("state") == "done"), {})
        ls = lines(e)
        argv_after = owner_argv(e)
        idr = c.call("id.get").get("r") or {}
        after = snapshot(c, convs)
        there, form, val = hist_value(e)
        kd = os.path.join(e.data, "keys")
        gone = [n for n in ("owner.key", "owner.key.ownrec") if os.path.exists(os.path.join(kd, n))] + (["left"] if os.path.exists(os.path.join(kd, "left")) else [])
        log = e.log()
        leaked = secrets_in(log, HK, HK2, N_SEED, OWNER) + (["code"] if CODE in log else [])
        ok = (ok_up and inst0 is True and r.get("ok") and bool((r.get("r") or {}).get("name")) and states == ["leaving", "looking", "found", "pairing", "done"]
              and done.get("moved") == 3 and bool(ls) and ls[-3].startswith("pake enter ") and ls[-3].endswith(" own") and not argv_after
              and (idr.get("owner") or {}).get("state") == "joined" and (idr.get("owner") or {}).get("recovery") == "none" and idr.get("instead") is False
              and "moving" not in idr and after == before and there and (val == HK if val is not None else True) and not gone and not leaked
              and "own first identity ended" in log)
        report("DP16", ok, f"instead before {inst0}; enter {r.get('ok')} (its name given {bool((r.get('r') or {}).get('name'))}); states {states}, moved {done.get('moved')}; "
               f"the lines {[' '.join(x.split()[:2]) for x in ls]}; the node now with --owner-key {argv_after}; id.get {(idr.get('owner') or {}).get('state')} "
               f"(recovery {(idr.get('owner') or {}).get('recovery')}), instead {idr.get('instead')}, moving {'moving' in idr}; the records the same {after == before} "
               f"({sum(len(v) for v in before.values() if isinstance(v, list))} items); history.key the owner's {val == HK if val is not None else 'unread'}; "
               f"left behind {gone or 'nothing'}; secrets in the log {leaked or 'none'}")
        c.close()
    finally:
        e.close()


def dp17():
    """96.10 DP17: a join instead undone by (a) the other side's failure, (b) a cancel while the node looks, (c) the node
    refusing the enter: each time the keys byte for byte, the node again with --owner-key, failed with kept true, home
    again with instead true, the conversations as they were"""
    e, c, ok_up = up(True, mistaken)
    out = []
    try:
        convs = some_history(c)
        before = snapshot(c, convs)
        keys0 = key_bytes(e)

        def back(tag, ev, why):
            f = next((x for x in ev if x.get("state") == "failed"), {})
            argv = bool(wait_for(lambda: owner_argv(e) and node_state(c) == "up", 20))
            idr = c.call("id.get").get("r") or {}
            same = key_bytes(e) == keys0
            snap = snapshot(c, convs) == before
            left = os.path.exists(os.path.join(e.data, "keys", "left"))
            good = (f.get("why") == why and f.get("kept") is True and argv and same and snap and not left
                    and (idr.get("owner") or {}).get("state") == "home" and idr.get("instead") is True)
            out.append((tag, good, f"failed {f.get('why')} kept {f.get('kept')}; the node with --owner-key {argv}; the keys the same {same}; "
                                   f"the conversations {snap}; keys/left {left}; id.get {(idr.get('owner') or {}).get('state')}, instead {idr.get('instead')}"))

        r, ev = instead_flow(e, c, "err no history here", end={"state": "failed", "why": "not approved"})
        back("(a)", ev, "not approved")
        first = len(pev(c))
        script(e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}]]},
                   "cancel": {"answer": "ok", "events": [[0.05, {"state": "failed", "why": "cancelled"}]]}})
        c.call("device.pair.enter", {"code": CODE, "instead": True})
        until(c, lambda ev: any(x.get("state") == "looking" for x in ev[first:]), 20)
        c.call("device.pair.cancel")
        until(c, lambda ev: any(x.get("state") == "failed" for x in ev[first:]), 20)
        back("(b)", pev(c)[first:], "cancelled")
        first = len(pev(c))
        script(e, {"enter": {"answer": "err no such thing", "events": []}})
        c.call("device.pair.enter", {"code": CODE, "instead": True})
        until(c, lambda ev: any(x.get("state") == "failed" for x in ev[first:]), 20)
        back("(c)", pev(c)[first:], "node")
        log = e.log()
        leaked = secrets_in(log, HK2, N_SEED) + (["code"] if CODE in log else [])
        ok = ok_up and all(x[1] for x in out) and not leaked and log.count("this computer is its own first again") == 3
        report("DP17", ok, "; ".join(f"{t} {d}" for t, g, d in out) + f"; said {log.count('this computer is its own first again')} time(s); secrets {leaked or 'none'}")
        c.close()
    finally:
        e.close()


def dp18():
    """96.10 DP18, a start in the middle: (a) left in `leaving` with no .owner: every file back, the recovery word back,
    the node with --owner-key; (b) left in `moving` with one of three files sealed under the owner's key already: the move
    ends, every file opens, moved 2; (c) one file damaged under both keys: set aside, the move ends"""
    e, c, ok_up = up(True, mistaken)
    try:
        convs = some_history(c)
        before = snapshot(c, convs)
        keys0 = key_bytes(e)
        rec0 = ((c.call("id.get").get("r") or {}).get("owner") or {}).get("recovery")
        c.close()
        e.quit()
        kd = os.path.join(e.data, "keys")
        ld = os.path.join(kd, "left")
        os.makedirs(ld, exist_ok=True)
        for n in KEEP:
            if os.path.exists(os.path.join(kd, n)):
                os.replace(os.path.join(kd, n), os.path.join(ld, n))
        with open(os.path.join(ld, "state"), "w", encoding="ascii", newline="\n") as f:
            f.write("leaving 1764720000 %s\n" % rec0)
        e.start()
        c = e.chan()
        argv = bool(wait_for(lambda: owner_argv(e) and node_state(c) == "up", 20))
        idr = c.call("id.get").get("r") or {}
        a_ok = (key_bytes(e) == keys0 and not os.path.exists(ld) and argv and snapshot(c, convs) == before
                and (idr.get("owner") or {}).get("state") == "home" and (idr.get("owner") or {}).get("recovery") == rec0)
        a_d = f"(a) the keys back {key_bytes(e) == keys0}, keys/left gone {not os.path.exists(ld)}, the node with --owner-key {argv}, recovery {(idr.get('owner') or {}).get('recovery')} (was {rec0})"
        # (b) and (c): the node finished, the engine stopped in the move: N's .owner of OWNER, the owner's HK, one file
        # sealed under HK already (made by the engine itself in a run with HK alone: the HK2 files kept away from it, so
        # its start reads none of them), one damaged; the old history key HK2 in keys/left
        c.close()
        e.quit()
        hd = os.path.join(e.data, "history")
        away = os.path.join(e.base, "away")
        os.makedirs(away, exist_ok=True)
        old = [n for n in os.listdir(hd) if n.endswith(".dnh")]
        for n in old:
            os.replace(os.path.join(hd, n), os.path.join(away, n))
        hk2_file = key_bytes(e)["history.key"]
        keyfile(e, "history.key", (HK.hex() + "\n").encode())
        e.start()
        c = e.chan()
        made = c.call("conv.new", {"model": "35B", "reach": "mine", "title": "Under the owner's key"})
        c.close()
        e.quit()
        for n in old:
            os.replace(os.path.join(away, n), os.path.join(hd, n))
        os.makedirs(ld, exist_ok=True)
        for n in ("owner.key", "owner.key.ownrec", "device.key.owner"):
            if os.path.exists(os.path.join(kd, n)):
                os.replace(os.path.join(kd, n), os.path.join(ld, n))
        with open(os.path.join(ld, "history.key"), "wb") as f:
            f.write(hk2_file)
        keyfile(e, "device.key.owner", owner_text().encode())
        bad = convs[0] + ".dnh"
        raw = bytearray(open(os.path.join(hd, bad), "rb").read())
        raw[-5] ^= 0x40                          # its last record's tag: it opens under neither key
        open(os.path.join(hd, bad), "wb").write(bytes(raw))
        with open(os.path.join(ld, "state"), "w", encoding="ascii", newline="\n") as f:
            f.write("moving 1764720000\n")
        e.start()
        c = e.chan()
        fin = bool(wait_for(lambda: not os.path.exists(ld), 20))
        nc = (made.get("r") or {}).get("conv")
        after = snapshot(c, [convs[1]] + ([nc] if nc else []))
        aside = os.path.exists(os.path.join(hd, bad + ".bad"))
        idr = c.call("id.get").get("r") or {}
        log = e.log()
        m = re.search(r"(\d+) conversation file\(s\) moved", log)
        b_ok = (made.get("ok") and fin and aside and isinstance(after.get(convs[1]), list) and after[convs[1]] == before[convs[1]]
                and isinstance(after.get(nc), list) and after["projects"] == before["projects"] and m is not None and m.group(1) == "2"
                and (idr.get("owner") or {}).get("state") == "joined" and "moving" not in idr)
        b_d = (f"(b) the move ended {fin}, moved {m.group(1) if m else None} (the second conversation and the projects), the one made under "
               f"the owner's key opens {isinstance(after.get(nc), list)}, the second the same {after.get(convs[1]) == before[convs[1]]}, the project {after['projects']}; "
               f"(c) the damaged one set aside {aside}; id.get {(idr.get('owner') or {}).get('state')}")
        ok = ok_up and a_ok and b_ok
        report("DP18", ok, a_d + "; " + b_d)
        c.close()
    finally:
        e.close()


def dp19():
    """96.10 DP19, the refusals: a home that added a computer (has_computers), a joined computer and a new one
    (not_home), a home showing a code (busy); `instead` false on each; nothing moved, no line sent for them"""
    out = []

    def other_device(e):
        mistaken(e)
        d = os.path.join(e.data, "D", "owner")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "devices"), "w", encoding="ascii", newline="\n") as f:
            f.write(ed_pub(N_SEED).hex() + "\n" + ed_pub(H_SEED).hex() + "\n")
    for tag, owner, pre, why in (("a home with another computer", True, other_device, ("not_available", "has_computers")),
                                 ("a new computer", False, new_keys, ("not_available", "not_home"))):
        e, c, ok_up = up(owner, pre)
        try:
            n0 = len(lines(e))
            inst = (c.call("id.get").get("r") or {}).get("instead")
            r = err(c.call("device.pair.enter", {"code": CODE, "instead": True}))
            left = os.path.exists(os.path.join(e.data, "keys", "left"))
            out.append((tag, ok_up and inst is False and r == why and not left and len(lines(e)) == n0, f"{tag}: instead {inst}, enter {r}, keys/left {left}"))
            if not owner:   # the same computer, joined
                h, k, o = joined_ok(e)
                new_flow(e, c, h, k, o)
                inst = (c.call("id.get").get("r") or {}).get("instead")
                r = err(c.call("device.pair.enter", {"code": CODE, "instead": True}))
                out.append(("joined", inst is False and r == ("not_available", "not_home"), f"a joined computer: instead {inst}, enter {r}"))
            c.close()
        finally:
            e.close()
    e, c, ok_up = up(True, mistaken)
    try:
        script(e, {"show": {"answer": "code %s life 300" % CODE, "events": [[0.1, {"state": "showing", "tries_left": 5}]]},
                   "cancel": {"answer": "ok", "events": [[0.05, {"state": "failed", "why": "cancelled"}]]}})
        c.call("device.pair.new")
        until(c, has("showing"))
        inst = (c.call("id.get").get("r") or {}).get("instead")
        r = err(c.call("device.pair.enter", {"code": CODE, "instead": True}))
        c.call("device.pair.cancel")
        out.append(("busy", ok_up and inst is False and r == ("busy", "pairing"), f"showing a code: instead {inst}, enter {r}"))
        c.close()
    finally:
        e.close()
    report("DP19", all(x[1] for x in out), "; ".join(x[2] for x in out))


def dp20():
    """96.10 DP20, IJ-I2 and 96.4's last case: while the join instead runs, conversation ops say not_ready moving and no
    file is written or set aside; the node finishes but the history key does not come (`history`): kept false, joined,
    moving waits (id.get's moving.left 3, conv.list still not_ready); a plain enter with the right key then ends the move"""
    e, c, ok_up = up(True, mistaken)
    try:
        convs = some_history(c)
        before = snapshot(c, convs)
        hd = os.path.join(e.data, "history")
        files0 = sorted(os.listdir(hd))
        first = len(pev(c))
        script(e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [1.5, {"state": "found"}],
                                                        [0.2, {"state": "pairing"}],
                                                        [0.2, {"state": "done", "_write": [os.path.join(e.data, "keys", "device.key.owner"), owner_text()]}]]},
                   "history": {"answer": "err no history here", "events": []}})
        c.call("device.pair.enter", {"code": CODE, "instead": True})
        until(c, lambda ev: any(x.get("state") == "looking" for x in ev[first:]), 20)
        during = [err(c.call(op, a)) for op, a in (("conv.list", {}), ("conv.get", {"conv": convs[0]}), ("project.list", {}),
                                                    ("conv.new", {"model": "35B", "reach": "mine"}))]
        until(c, lambda ev: any(x.get("state") in ("done", "failed") for x in ev[first:]), 20)
        f = next((x for x in pev(c)[first:] if x.get("state") == "failed"), {})
        idr = c.call("id.get").get("r") or {}
        waiting = err(c.call("conv.list"))
        files1 = sorted(os.listdir(hd))
        h, k, o = joined_ok(e)
        r2, ev2 = new_flow(e, c, h, k)
        fin = bool(wait_for(lambda: not os.path.exists(os.path.join(e.data, "keys", "left")), 20))
        after = snapshot(c, convs)
        log = e.log()
        leaked = secrets_in(log, HK, HK2, N_SEED) + (["code"] if CODE in log else [])
        ok = (ok_up and all(x == ("not_ready", "moving") for x in during) and f.get("why") == "history" and f.get("kept") is False
              and (idr.get("owner") or {}).get("state") == "joined" and (idr.get("moving") or {}).get("left") == 3 and (idr.get("moving") or {}).get("needs_key") is True
              and waiting == ("not_ready", "moving")
              and files1 == files0 and r2.get("ok") and any(x.get("state") == "done" for x in ev2) and fin and after == before and not leaked)
        report("DP20", ok, f"during the join: {during}; the end failed {f.get('why')} kept {f.get('kept')}; id.get {(idr.get('owner') or {}).get('state')}, "
               f"moving {idr.get('moving')}; conv.list while it waits {waiting}; files untouched {files1 == files0}; a plain enter {r2.get('ok')} "
               f"{dedup([x['state'] for x in ev2])}; the move ended {fin}; the records the same {after == before}; secrets {leaked or 'none'}")
        c.close()
    finally:
        e.close()


TESTS = {"DP1": dp1, "DP2": dp2, "DP3": dp3, "DP4": dp4, "DP5": dp5, "DP6": dp6, "DP7": dp7, "DP8": dp8,
         "DP9": dp9, "DP10": dp10, "DP11": dp11, "DP12": dp12, "DP13": dp13, "DP15": dp15,
         "DP16": dp16, "DP17": dp17, "DP18": dp18, "DP19": dp19, "DP20": dp20}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
