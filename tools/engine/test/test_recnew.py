#!/usr/bin/env python3
"""New recovery words with other computers, and the two days without the current ones: the engine's half
(docs/program-spec.md 135, round P137): RN1-RN9 with test_profile's engine and fake_node.py's `dir owner
recnew|recno|recstat` lines (directory-spec 3b.11), scripted by MARKDIR/recnew.json. Every key and word here is the
suite's own or made by the engine under test.

    python tools/engine/test/test_recnew.py [RN1 ...]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import report, run, wait_for  # noqa: E402
from histseal_ref import ed_pub, ed_sign  # noqa: E402
import test_devices as TD  # noqa: E402
from test_devices import LAP, NEWK, SELF, dev, taken  # noqa: E402
from test_identity import decode, key_of, keys, ownrec, tool  # noqa: E402
from test_pair import err, home_keys, keyfile, new_keys, owner_text, up  # noqa: E402


def rscript(e, **sc):
    fn = os.path.join(e.marks, "recnew.json")
    with open(fn + ".w", "w", encoding="utf-8") as f:
        json.dump(sc, f)
    os.replace(fn + ".w", fn)


def rread(e):
    with open(os.path.join(e.marks, "recnew.json"), encoding="utf-8") as f:
        return json.load(f)


def rec_hex(e):
    with open(keys(e, "owner.key.ownrec"), encoding="ascii") as f:
        return f.read().strip()


def home(others=True, answer=None):
    """a home with confirmed words: (engine, channel, the words, up); others: the node's folder names another computer;
    answer: the fake node's answer to recnew (None: no script, an older node's `bad:`)"""
    def pre(e):
        home_keys(e)
        if others:
            d = os.path.join(e.data, "D", "owner")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "devices"), "w", encoding="ascii") as f:
                f.write(SELF + "\n" + LAP + "\n")
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)] + ([dev(LAP, "Laptop", "Ubuntu 24.04", up_=1, seen=0)] if others else []))
    e, c, ok = up(True, pre)
    w = c.call("id.recovery.show")["r"]["words"]
    c.call("id.recovery.check", {"at": [1, 2], "words": w[:2]})
    if answer is not None:
        rscript(e, recnew=answer, state="none", ownrec=rec_hex(e))
    return e, c, w, ok


def renew(c, words=None, lost=False):
    a = {"lost": True} if lost else {"words": words}
    r = c.call("id.recovery.renew", a)
    nw = (c.call("id.recovery.show").get("r") or {}).get("words") or []
    chk = c.call("id.recovery.check", {"at": [3, 9], "words": [nw[2], nw[8]]}) if nw else {}
    return r, nw, chk


def change(c):
    return ((c.call("id.get").get("r") or {}).get("owner") or {}).get("change")


def line_of(e, what="recnew"):
    return next((x for x in reversed(taken(e)) if x.startswith("dir owner " + what)), "").split(" ")


def waiting(answer="ok waiting 172800"):
    """a home with another computer whose lost-words change waits: (e, c, old words, new words, the file's OWNREC before)"""
    e, c, w, ok = home(True, answer)
    rec0 = rec_hex(e)
    r, nw, chk = renew(c, lost=True)
    assert ok and (chk.get("r") or {}).get("when") == "later", (ok, r, chk)
    return e, c, w, nw, rec0


def rn1():
    """the current words given, another computer: the node's line carries the new OWNREC, the old key, a signature that
    checks; `ok applied`: the files as section 38's"""
    e, c, w, ok_up = home(True, "ok applied")
    try:
        rec0 = rec_hex(e)
        r, nw, chk = renew(c, " ".join(w))
        ln = line_of(e)
        old_seed, _ = decode(w)
        rec = bytes.fromhex(ln[3]) if len(ln) > 3 else b""
        want_sig = ed_sign(old_seed, b"DNILE-RECNEW1" + b"DNRN1" + rec + ed_pub(old_seed)).hex()
        dev_pk = tool("keycheck.exe", keys(e, "device.key")).stdout.strip()
        pair = tool("ownercheck.exe", "pairing", keys(e, "device.key.owner"), dev_pk).stdout.split()
        st = c.call("id.get")["r"]["owner"]
        ok = (ok_up and r.get("ok") and (chk.get("r") or {}).get("when") == "now" and len(ln) == 6 and len(rec) == 141 and ln[4] == ed_pub(old_seed).hex() and ln[5] == want_sig
              and rec_hex(e) == ln[3] != rec0 and key_of(nw) == ownrec(e) and pair[:1] == ["OK"] and st["recovery"] == "confirmed" and not st["renewing"] and st.get("change") is None)
        report("RN1", ok, f"the check's answer {chk.get('r')}; the node's line: {len(ln)} parts, an OWNREC of {len(rec)} bytes, the old recovery key {len(ln) > 4 and ln[4] == ed_pub(old_seed).hex()}, "
               f"the old key's signature over the RECNEW {len(ln) > 5 and ln[5] == want_sig}; the file is that OWNREC {rec_hex(e) == (ln[3] if len(ln) > 3 else None)}, the new words its key "
               f"{key_of(nw) == ownrec(e)}, the pairing {pair[:1]}; id.get {st['recovery']}, change {st.get('change')}")
        c.close()
    finally:
        e.close()


def rn2():
    """lost, another computer: the line ends `-`; `ok waiting`: nothing written, the change waiting, told to a watching page"""
    e, c, w, ok_up = home(True, "ok waiting 172800")
    try:
        rec0 = rec_hex(e)
        c.call("state.watch")
        sub = c.next_id
        r, nw, chk = renew(c, lost=True)
        ln = line_of(e)
        ch = wait_for(lambda: change(c), 8)
        told = wait_for(lambda: next((m["d"]["recovery"] for m in c.events if m.get("ev") == "state.changed" and m.get("sub") == sub and (m["d"].get("recovery") or {}).get("change")), None), 8) or {}
        st = c.call("id.get")["r"]["owner"]
        sg = c.call("state.get")["r"].get("recovery")
        with open(os.path.join(e.data, "state.json"), encoding="utf-8") as f:
            sj = json.load(f)
        cr = chk.get("r") or {}
        ok = (ok_up and r.get("ok") and cr.get("ok") and cr.get("when") == "later" and cr.get("left_s") == 172800 and len(ln) == 6 and ln[5] == "-" and ln[4] == key_of(w)
              and rec_hex(e) == rec0 and key_of(w) == ownrec(e) and bool(ch) and ch.get("state") == "waiting" and ch.get("mine") is True and 172000 < ch.get("left_s", 0) <= 172800
              and (told.get("change") or {}).get("state") == "waiting" and (sg or {}).get("change", {}).get("state") == "waiting"
              and st["recovery"] == "confirmed" and not st["renewing"] and sj.get("recnew") == ln[3])
        report("RN2", ok, f"the check's answer {cr}; the line's last part {ln[5:] if len(ln) > 5 else ln}, its old key the file's {len(ln) > 4 and ln[4] == key_of(w)}; the file untouched {rec_hex(e) == rec0}, "
               f"the old words still its key {key_of(w) == ownrec(e)}; id.get's change {ch}; a watching page told {bool(told)}; state.get carries it {bool(sg and sg.get('change'))}; "
               f"the state file keeps the new OWNREC (public) {sj.get('recnew') == (ln[3] if len(ln) > 3 else None)}")
        c.close()
    finally:
        e.close()


def rn3():
    """the node says applied later: the files written then, the change null, the state confirmed"""
    e, c, w, nw, rec0 = waiting()
    try:
        before = rec_hex(e) == rec0
        sc = rread(e)
        rscript(e, state="none", ownrec=sc["pending"])
        done = wait_for(lambda: rec_hex(e) == sc["pending"], 15)
        gone = wait_for(lambda: change(c) is None, 8)
        dev_pk = tool("keycheck.exe", keys(e, "device.key")).stdout.strip()
        pair = tool("ownercheck.exe", "pairing", keys(e, "device.key.owner"), dev_pk).stdout.split()
        with open(os.path.join(e.data, "state.json"), encoding="utf-8") as f:
            sj = json.load(f)
        ok = before and bool(done) and bool(gone) and key_of(nw) == ownrec(e) and key_of(w) != ownrec(e) and pair[:1] == ["OK"] and "recnew" not in sj and sj.get("recovery") == "confirmed"
        report("RN3", ok, f"while it waited the file was the old one {before}; after the node applied: the file its OWNREC {bool(done)}, the new words its key {key_of(nw) == ownrec(e)}, "
               f"the pairing {pair[:1]}, the change null {bool(gone)}, the kept OWNREC gone from the state {'recnew' not in sj}")
        c.close()
    finally:
        e.close()


def rn4():
    """id.recovery.stop: the node's recno, the change null, the files untouched; a second stop not_available"""
    e, c, w, nw, rec0 = waiting()
    try:
        wait_for(lambda: change(c), 8)
        r = c.call("id.recovery.stop")
        ln = line_of(e, "recno")
        gone = wait_for(lambda: change(c) is None, 8)
        dropped = wait_for(lambda: "recnew" not in json.load(open(os.path.join(e.data, "state.json"), encoding="utf-8")), 15)
        again = err(c.call("id.recovery.stop"))
        fresh = c.call("id.recovery.renew", {"lost": True})
        ok = r.get("ok") and ln == ["dir", "owner", "recno"] and bool(gone) and rec_hex(e) == rec0 and key_of(w) == ownrec(e) and bool(dropped) and again == ("not_available", "none") and fresh.get("ok")
        report("RN4", ok, f"the stop {r.get('ok')}; the node's line {ln}; the change null {bool(gone)}; the file untouched {rec_hex(e) == rec0}, the old words its key {key_of(w) == ownrec(e)}; "
               f"the kept OWNREC dropped {bool(dropped)}; a second stop {again}; new words may be asked again {fresh.get('ok')}")
        c.close()
    finally:
        e.close()


def rn5():
    """a joined computer: the change from recstat (not its own), its stop; a renew refused"""
    def pre(e):
        new_keys(e)
        keyfile(e, "device.key.owner", owner_text().encode())
        TD.script(e, lines=[dev(SELF, "Home", "Windows 11", home=1, up_=1, seen=0), dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0)])
        rscript(e, state="waiting", left=90000, mine=0)
    e, c, ok_up = up(False, pre)
    try:
        ch = wait_for(lambda: change(c), 10) or {}
        rn = c.call("id.recovery.renew", {"lost": True})
        r = c.call("id.recovery.stop")
        ln = line_of(e, "recno")
        gone = wait_for(lambda: change(c) is None, 8)
        ok = ok_up and ch.get("state") == "waiting" and ch.get("mine") is False and 89000 < ch.get("left_s", 0) <= 90000 and not rn.get("ok") and r.get("ok") and ln == ["dir", "owner", "recno"] and bool(gone)
        report("RN5", ok, f"the change shown {ch}; new words asked here {rn.get('err', {}).get('code')}; its stop {r.get('ok')} by the node's line {ln}; the change null after {bool(gone)}")
        c.close()
    finally:
        e.close()


def rn6():
    """an older node (`bad:`): the only computer, lost: at once, section 38's way; with another computer: not_available, nothing changed"""
    out = []
    e, c, w, ok_up = home(False, None)
    try:
        r, nw, chk = renew(c, lost=True)
        cr = chk.get("r") or {}
        out.append(("the only computer", ok_up and cr.get("ok") and cr.get("when") == "now" and key_of(nw) == ownrec(e) and change(c) is None, f"{cr}, the new words the file's key {key_of(nw) == ownrec(e)}"))
        c.close()
    finally:
        e.close()
    e, c, w, ok_up = home(True, None)
    try:
        rec0 = rec_hex(e)
        r, nw, chk = renew(c, lost=True)
        held = c.call("id.get")["r"]["owner"]["renewing"]
        can = c.call("id.recovery.cancel")
        out.append(("with another computer", ok_up and err(chk) == ("not_available", "node") and rec_hex(e) == rec0 and held and can.get("ok") and not c.call("id.get")["r"]["owner"]["renewing"],
                    f"the check {err(chk)}, the file untouched {rec_hex(e) == rec0}, the new words still held {held}, then cancelled {can.get('ok')}"))
        c.close()
    finally:
        e.close()
    report("RN6", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out))


def rn7():
    """the engine stopped during the wait, the node applied meanwhile: the files written at the start"""
    e, c, w, nw, rec0 = waiting()
    try:
        sc = rread(e)
        e.p.kill(); e.p.wait(10)
        c.close()
        same = rec_hex(e) == rec0
        rscript(e, state="none", ownrec=sc["pending"])
        e.start()
        c = e.chan()
        done = wait_for(lambda: rec_hex(e) == sc["pending"], 30)
        st = c.call("id.get")["r"]["owner"]
        ok = same and bool(done) and key_of(nw) == ownrec(e) and st["recovery"] == "confirmed" and st.get("change") is None
        report("RN7", ok, f"untouched while the engine was down {same}; after its start the file is the kept OWNREC {bool(done)}, the new words its key {key_of(nw) == ownrec(e)}; id.get {st['recovery']}, change {st.get('change')}")
        c.close()
    finally:
        e.close()


def rn8():
    """a renew while a change waits: busy; both words and lost: bad_request; lost when the words were skipped: bad_request"""
    e, c, w, nw, rec0 = waiting()
    try:
        wait_for(lambda: change(c), 8)
        busy = err(c.call("id.recovery.renew", {"words": " ".join(w)}))
        busy2 = err(c.call("id.recovery.renew", {"lost": True}))
        c.close()
    finally:
        e.close()
    e, c, w, ok_up = home(False, None)
    try:
        both = (c.call("id.recovery.renew", {"words": " ".join(w), "lost": True}).get("err") or {}).get("code")
        held = c.call("id.get")["r"]["owner"]["renewing"]
        c.close()
    finally:
        e.close()
    ok = busy == ("busy", "change") and busy2 == ("busy", "change") and both == "bad_request" and not held
    report("RN8", ok, f"with words while one waits {busy}; lost while one waits {busy2}; both words and lost {both}, nothing held {not held}")


def rn9():
    """the log, the state file and the diagnostics hold no word, seed or signature (RW-I2)"""
    e, c, w, ok_up = home(True, "ok applied")
    try:
        r, nw, chk = renew(c, " ".join(w))
        sig = (line_of(e) + [""] * 6)[5]
        rscript(e, recnew="ok waiting 172800", state="none", ownrec=rec_hex(e))
        r2, nw2, chk2 = renew(c, lost=True)
        wait_for(lambda: change(c), 8)
        c.call("id.recovery.stop")
        wait_for(lambda: False, 0.6)
        log = e.log()
        with open(os.path.join(e.data, "state.json"), encoding="utf-8") as f:
            state = f.read()
        text = log + state + json.dumps(c.call("diag.make"), ensure_ascii=False)
        things = [("the old seed", decode(w)[0].hex()), ("a new seed", decode(nw)[0].hex()), ("a new seed", decode(nw2)[0].hex()), ("the signature", sig),
                  ("old words", " ".join(w[:3])), ("new words", " ".join(nw[:3])), ("new words", " ".join(nw2[:3])), ("a recovery key", key_of(nw)), ("a recovery key", key_of(w))]
        leaks = [n for n, v in things if v and v in text]
        ok = ok_up and len(sig) == 128 and not leaks and "section 135" in log
        report("RN9", ok, f"after a change with the words, one without them and a stop: {leaks or 'no seed, no word, no signature and no recovery key'} in the log, the state file and the diagnostics; the log's own lines there {'section 135' in log}")
        c.close()
    finally:
        e.close()


TESTS = {"RN1": rn1, "RN2": rn2, "RN3": rn3, "RN4": rn4, "RN5": rn5, "RN6": rn6, "RN7": rn7, "RN8": rn8, "RN9": rn9}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
