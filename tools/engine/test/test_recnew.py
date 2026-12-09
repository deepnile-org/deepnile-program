#!/usr/bin/env python3
"""New recovery words with other computers, and the two days without the current ones: the engine's half
(docs/program-spec.md 135, round P137): RN1-RN9 with test_profile's engine and fake_node.py's `dir owner
recnew|recno|recstat` lines (directory-spec 3b.11), scripted by MARKDIR/recnew.json; RN10-RN13 and RN8's first half are
round P142's (the real node's forms: the engine 0.1.98). Every key and word here is the suite's own or made by the
engine under test.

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
    """while a change waits: new words WITH the current ones stop it first and then work at once (P142); without them:
    busy; both words and lost: bad_request"""
    e, c, w, nw, rec0 = waiting()
    try:
        wait_for(lambda: change(c), 8)
        busy2 = err(c.call("id.recovery.renew", {"lost": True}))
        rscript(e, **dict(rread(e), recnew="ok applied"))
        n0 = len(taken(e))
        r, nw2, chk = renew(c, " ".join(w))
        cr = chk.get("r") or {}
        lines = [x.split(" ") for x in taken(e)[n0:] if x.startswith("dir owner rec") and not x.startswith("dir owner recstat")]
        order = [x[2] for x in lines]
        signed = len(lines) == 2 and len(lines[1]) == 6 and len(lines[1][5]) == 128
        gone = wait_for(lambda: change(c) is None, 8)
        said = "the waiting change of recovery words was stopped" in e.log()
        mine = key_of(nw2) == ownrec(e)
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
    ok = (r.get("ok") and cr.get("ok") and cr.get("when") == "now" and order == ["recno", "recnew"] and signed and bool(gone) and said and mine
          and busy2 == ("busy", "change") and both == "bad_request" and not held)
    report("RN8", ok, f"with the current words while one waits: taken {r.get('ok')}, the node's lines {order} (the stop first), the second signed {signed}, the check {cr}, the change null after "
           f"{bool(gone)}, the log says the stop {said}, the file names the newest words' key {mine}; lost while one waits {busy2}; both words and lost {both}, nothing held {not held}")


def joined_with(**rs):
    """a joined computer whose node says a change as the script gives it"""
    def pre(e):
        new_keys(e)
        keyfile(e, "device.key.owner", owner_text().encode())
        TD.script(e, lines=[dev(SELF, "Home", "Windows 11", home=1, up_=1, seen=0), dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0)])
        rscript(e, **rs)
    return up(False, pre)


def rn10():
    """P142, mt-node v9.8q's `due=1 hear=N`: the state "checking", never a time of 0; v9.8p's line with left 0 too"""
    out = []
    for name, rs, hear in (("v9.8q: due=1 hear=3540", {"state": "waiting", "left": 0, "mine": 0, "due": 1, "hear": 3540}, True),
                           ("v9.8q: left 0, due=0", {"state": "waiting", "left": 0, "mine": 0, "due": 0}, False),
                           ("v9.8p: left 0, no due", {"state": "waiting", "left": 0, "mine": 0, "old": True}, False)):
        e, c, ok_up = joined_with(**rs)
        try:
            ch = wait_for(lambda: change(c), 10) or {}
            hs = ch.get("hear_s")
            good = (ok_up and ch.get("state") == "checking" and ch.get("left_s") == 0 and ch.get("mine") is False
                    and ((isinstance(hs, (int, float)) and 3000 < hs <= 3540) if hear else hs is None))
            st = c.call("id.recovery.stop")
            out.append((name, good and st.get("ok") is True, f"{ch}, its stop still taken {st.get('ok')}"))
            c.close()
        finally:
            e.close()
    e, c, ok_up = joined_with(state="waiting", left=90000, mine=0)
    try:
        ch = wait_for(lambda: change(c), 10) or {}
        out.append(("before the date", ok_up and ch.get("state") == "waiting" and "hear_s" not in ch and 89000 < ch.get("left_s", 0) <= 90000, f"{ch}"))
        c.close()
    finally:
        e.close()
    report("RN10", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out))


def rn11():
    """P142: the real node's refusals of recnew, each as the engine's own word; the node's text in no answer"""
    out = []
    for line, want in (("err recnew: not newer than the record held", ("not_available", "clock")),
                       ("err recnew: this owner key was replaced", ("not_available", "replaced")),
                       ("err recnew: the signature does not check", ("not_available", "refused")),
                       ("err recnew: the record does not check", ("not_available", "refused")),
                       ("err recnew: not taken", ("not_available", "refused")),
                       ("err a line of a later node", ("not_available", "refused"))):
        e, c, w, ok_up = home(True, line)
        try:
            rec0 = rec_hex(e)
            r, nw, chk = renew(c, " ".join(w))
            raw = line.split(": ")[-1] in json.dumps(chk)
            held = c.call("id.get")["r"]["owner"]["renewing"]
            out.append((line, ok_up and err(chk) == want and rec_hex(e) == rec0 and held and not raw, f"{err(chk)}, the file untouched {rec_hex(e) == rec0}, the node's words in the answer {raw}"))
            c.close()
        finally:
            e.close()
    e, c, w, ok_up = home(True, "ok applied")
    try:
        rscript(e, **dict(rread(e), home=False))
        r, nw, chk = renew(c, " ".join(w))
        out.append(("not the home", ok_up and err(chk) == ("not_available", "not_home"), f"{err(chk)}"))
        c.close()
    finally:
        e.close()
    report("RN11", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out))


def rn12():
    """P142: the real node's refusals of recno at a stop; and a change that ends by the node's word is said once"""
    out = []
    e, c, ok_up = joined_with(state="waiting", left=90000, mine=0, removed=True)
    try:
        wait_for(lambda: change(c), 10)
        st = err(c.call("id.recovery.stop"))
        out.append(("this computer was removed", ok_up and st == ("not_available", "removed"), f"{st}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = joined_with(state="waiting", left=90000, mine=0, ownrec="ab" * 141)
    try:
        wait_for(lambda: change(c), 10)
        c.call("state.watch")
        rscript(e, state="none", ownrec="ab" * 141)        # stopped from another computer: the same record
        st = err(c.call("id.recovery.stop"))                # the node: none waits
        ev = c.wait_event(lambda m: m.get("ev") == "state.changed" and ((m.get("d") or {}).get("recovery") or {}).get("ended"), 8)
        ended = json.dumps(ev or {})
        gone = wait_for(lambda: change(c) is None, 8)
        out.append(("none waits, then said as stopped", ok_up and st == ("not_available", "none") and '"ended": "stopped"' in ended and bool(gone), f"the stop {st}; the pages told {ended[:120]}; null after {bool(gone)}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = joined_with(state="waiting", left=90000, mine=0, ownrec="ab" * 141)
    try:
        wait_for(lambda: change(c), 10)
        c.call("state.watch")
        rscript(e, state="none", ownrec="cd" * 141)        # applied: the node holds another record
        c.call("id.recovery.stop")
        ev = c.wait_event(lambda m: m.get("ev") == "state.changed" and ((m.get("d") or {}).get("recovery") or {}).get("ended"), 8)
        ended = json.dumps(ev or {})
        out.append(("applied meanwhile", ok_up and '"ended": "applied"' in ended, f"the pages told {ended[:120]}"))
        c.close()
    finally:
        e.close()
    report("RN12", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out))


def rn13():
    """P142 (132.9): which computers have not taken the newest words, by what each one's own program says in its stat"""
    e, c, w, ok_up = home(True, "ok applied")
    try:
        r, nw, chk = renew(c, " ".join(w))                  # the node holds a record made now; the engine reads it back
        own = None

        def said():
            nonlocal own
            for x in reversed(taken(e)):
                if x.startswith("dir owner stat "):
                    try:
                        own = json.loads(bytes.fromhex(x.split(" ")[3]))
                    except (ValueError, IndexError):
                        own = None
                    return bool(own and own.get("rec"))
            return False
        told = wait_for(said, 20)
        rec = (own or {}).get("rec", 0)
        st = lambda v: json.dumps(dict({"v": 1, "parts": []}, **({} if v is None else {"rec": v})), separators=(",", ":")).encode().hex()  # noqa: E731
        keys4 = [LAP, NEWK, TD.MAC, "ab" * 32]
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0), dev(LAP, "Behind", "Linux", up_=1, seen=0, st=st(rec - 500)),
                            dev(NEWK, "Same", "Linux", up_=1, seen=0, st=st(rec)), dev(TD.MAC, "Ahead", "macOS", up_=1, seen=0, st=st(rec + 500)),
                            dev("ab" * 32, "Silent", "Linux", up_=1, seen=0, st=st(None))])
        c.call("device.rename", {"id": LAP[:16], "name": "Behind"})   # the node's event: the list asked again
        got = {}

        def listed():
            got.clear()
            got.update({d.get("id"): d.get("words") for d in (c.call("device.list").get("r") or {}).get("devices", [])})
            return got.get(LAP[:16]) == "old"
        seen = wait_for(listed, 10)
        want = {SELF[:16]: None, LAP[:16]: "old", NEWK[:16]: "same", TD.MAC[:16]: "new", ("ab" * 32)[:16]: None}
        ok = ok_up and (chk.get("r") or {}).get("when") == "now" and bool(told) and rec == int(rec) and rec > 1700000000 and bool(seen) and got == want
        report("RN13", ok, f"this computer's own stat says its record's time {bool(told)} (a whole number of seconds {rec == int(rec)}); the list's `words` for a computer behind, the same, ahead, "
               f"one that said nothing, and this one: {[got.get(k[:16]) for k in keys4] + [got.get(SELF[:16])]} (wanted old, same, new, none, none)")
        c.close()
    finally:
        e.close()


def rn16():
    """143.6 (RW-I8): an answer of the node asked before this computer's own stop is not believed after it"""
    e, c, w, nw, rec0 = waiting()
    try:
        c.call("state.watch")
        stats = lambda: len([x for x in taken(e) if x == "dir owner recstat"])   # noqa: E731
        had = wait_for(lambda: change(c), 10)
        rscript(e, **dict(rread(e), stat_wait=2.0))         # the node's answers to recstat now come 2 s after what they say was read
        n0 = stats()
        slow = wait_for(lambda: stats() > n0, 70 * e.scale + 10, 0.05)   # the engine's own next look: a line the node has taken and not yet answered
        st = c.call("id.recovery.stop")
        gone_at_once = change(c) is None
        back = wait_for(lambda: change(c) is not None, 5, 0.1)   # the slow answer (waiting, read before the stop) comes within these seconds
        asked_again = wait_for(lambda: stats() > n0 + 1, 10)
        ok = bool(had) and bool(slow) and st.get("ok") is True and gone_at_once and not back and bool(asked_again) and rec_hex(e) == rec0
        report("RN16", ok, f"a change waited {bool(had)}; the stop came while a look was out {bool(slow)} and was taken {st.get('ok')}; no change shown after it {gone_at_once}, and the older answer did not "
               f"bring it back {not back}; the node was asked again {bool(asked_again)}; the file's record unchanged {rec_hex(e) == rec0} (RW-I8)")
        c.close()
    finally:
        e.close()


def rn17():
    """143.10: why a waiting change ended, as the node's event says it: each word, an own stop, and none"""
    out = []
    for word, want in (("stop", "stop"), ("removed", "removed"), ("recovery", "recovery"), ("owner", "owner"), ("a word of a later node", None), ("", None)):
        e, c, ok_up = joined_with(state="waiting", left=90000, mine=0, ownrec="ab" * 141, cancel_once=word)
        try:
            wait_for(lambda: change(c), 10)
            c.call("state.watch")
            st = err(c.call("id.recovery.stop"))            # the node: none waits (it ended a moment before, by that cause)
            ev = c.wait_event(lambda m: m.get("ev") == "state.changed" and ((m.get("d") or {}).get("recovery") or {}).get("ended"), 8)
            rec = ((ev or {}).get("d") or {}).get("recovery") or {}
            out.append((word or "no why (an older node)", ok_up and st == ("not_available", "none") and rec.get("ended") == "stopped" and rec.get("why") == want, f"ended {rec.get('ended')!r}, why {rec.get('why')!r}"))
            c.close()
        finally:
            e.close()
    e, c, w, nw, rec0 = waiting()
    try:
        c.call("state.watch")
        wait_for(lambda: change(c), 10)
        st = c.call("id.recovery.stop")                     # this computer's own stop: the node says `stop-here`, told to no page
        wait_for(lambda: False, 1.5)
        told = [m for m in c.events if m.get("ev") == "state.changed" and ((m.get("d") or {}).get("recovery") or {}).get("why")]
        out.append(("this computer's own stop", st.get("ok") is True and not told and change(c) is None, f"the stop {st.get('ok')}; a why told to the pages {bool(told)}"))
        c.close()
    finally:
        e.close()
    report("RN17", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (143.10)")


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


TESTS = {"RN1": rn1, "RN2": rn2, "RN3": rn3, "RN4": rn4, "RN5": rn5, "RN6": rn6, "RN7": rn7, "RN8": rn8, "RN9": rn9, "RN10": rn10, "RN11": rn11, "RN12": rn12, "RN13": rn13, "RN16": rn16, "RN17": rn17}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
