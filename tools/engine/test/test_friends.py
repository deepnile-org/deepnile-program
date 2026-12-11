#!/usr/bin/env python3
"""Friends, the engine's half (docs/program-spec.md 133, round P135): FD1-FD10 with test_profile's engine and
fake_node.py's `dir friend` lines and friend's `pake` slot (directory-spec 3b.10), scripted by MARKDIR/friends.json.
Every key, name and code here is the suite's own.

    python tools/engine/test/test_friends.py [FD1 ...]
"""
import glob
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import report, run, wait_for  # noqa: E402
from histseal_ref import ed_pub  # noqa: E402
import test_devices as TD  # noqa: E402
from test_devices import NEWK, SELF, dev, friends, q  # noqa: E402
from test_pair import err, home_keys, keyfile, new_keys, owner_text, up  # noqa: E402


def key(s):
    return ed_pub(hashlib.sha256(s.encode()).digest()).hex()


FA, FB, FC = key("P135 friend A's owner"), key("P135 friend B's owner"), key("P135 friend C's owner")
A1, A2, A3 = key("P135 A's first"), key("P135 A's second"), key("P135 A's third")
B1 = key("P135 B's first")
C1 = key("P135 C's first")
A_NAME, B_NAME, C_NAME = "Karim كريم", "Dana", "Noor at work"
CODE = "517204963"   # the fake node's own friend's code


def fr(k, state="mutual", made=1765100000, ndev=1, up_=0, seen=-1, name=""):
    return f"FRIEND {k} state={state} made={made} ended=0 ndev={ndev} up={up_} seen={seen} name={q(name)}"


def fdev(k, d):
    return f"FDEV {k} {d}"


TWO = [fr(FA, made=1765100000, ndev=3, up_=2, seen=0, name=A_NAME), fdev(FA, A1), fdev(FA, A2), fdev(FA, A3),
       fr(FB, state="unconfirmed", made=1765200000, ndev=1, name=B_NAME), fdev(FB, B1)]


def frscript(e, **sc):
    fn = os.path.join(e.marks, "friends.json")
    with open(fn + ".w", "w", encoding="utf-8") as f:
        json.dump(sc, f)
    os.replace(fn + ".w", fn)


def taken(e, what="friend"):
    out = []
    for fn in sorted(glob.glob(os.path.join(e.marks, f"node-{what}-*.txt"))):
        with open(fn, encoding="utf-8") as f:
            out += [json.loads(x)["line"] for x in f if x.strip()]
    return out


def lst(c):
    return c.call("friend.list").get("r") or {}


def known(c, n=None, timeout=10):
    out = {}

    def ok():
        out.clear()
        out.update(lst(c))
        return out.get("known") and (n is None or len(out.get("friends", [])) == n)
    wait_for(ok, timeout)
    return dict(out)


def home(lines=None, script=True, **sc):
    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)])
        if script:
            frscript(e, lines=lines or [], **sc)
    return up(True, pre)


def joined(lines):
    def pre(e):
        new_keys(e)
        keyfile(e, "device.key.owner", owner_text().encode())
        TD.script(e, lines=[dev(SELF, "Home", "Windows 11", home=1, since=1765000000), dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0, since=1765000200)])
        frscript(e, lines=lines)
    return up(False, pre)


def invite(c):
    return lst(c).get("invite")


def fd1():
    e, c, ok_up = home()
    try:
        r = known(c, 0)
        asked = "dir friend list" in taken(e)
        looked = wait_for(lambda: "dir friend look" in taken(e), 10)
        ok = ok_up and r.get("known") is True and r.get("home") is True and r.get("friends") == [] and r.get("invite") is None and asked and bool(looked)
        report("FD1", ok, f"up {ok_up}; known {r.get('known')}, home {r.get('home')}, no friends {r.get('friends') == []}, no invite {r.get('invite') is None}; "
               f"the node was asked {asked}; look sent while the list is watched {bool(looked)}")
        c.close()
    finally:
        e.close()


def fd2():
    e, c, ok_up = home(TWO)
    try:
        r = known(c, 2)
        fs = r.get("friends") or []
        want = [{"id": FB[:16], "name": B_NAME, "state": "waiting", "devices": 1, "on": 0, "since": 1765200000, "seen": None},
                {"id": FA[:16], "name": A_NAME, "state": "mutual", "devices": 3, "on": 2, "since": 1765100000, "seen": 0}]
        file_ok = wait_for(lambda: friends(e) == [SELF, A1, A2, A3], 10)
        whole = any(k in json.dumps(r) for k in (FA, FB, A1, B1))
        ok = ok_up and fs == want and bool(file_ok) and not whole
        report("FD2", ok, f"up {ok_up}; the two friends, the newer first, each field {fs == want}; the friends file: this key, then the mutual friend's three, none of the waiting one's {bool(file_ok)} "
               f"({len(friends(e) or [])} keys); a whole key in the answer {whole}")
        c.close()
    finally:
        e.close()


def fd3():
    show = {"answer": f"code {CODE} life 86400",
            "events": [[0.1, {"state": "showing", "tries_left": 5}], [1.2, {"state": "showing", "tries_left": 4}],
                       [1.2, {"state": "done", "friend": FC, "_lines": [fr(FC, made=1765300000, ndev=1, up_=1, seen=0), fdev(FC, C1)]}]]}
    e, c, ok_up = home([], pake={"show": show})
    try:
        known(c, 0)
        empty = err(c.call("friend.invite", {"name": "  "}))
        r = c.call("friend.invite", {"name": " " + C_NAME + " "})
        line = (taken(e, "frpake") or [""])[-1].split(" ")
        i1 = invite(c) or {}
        busy = err(c.call("friend.invite", {"name": "Another"}))
        four = wait_for(lambda: (invite(c) or {}).get("tries_left") == 4, 6)
        done = wait_for(lambda: (invite(c) or {}).get("state") == "done", 8)
        named = wait_for(lambda: next((x for x in taken(e) if x.startswith("dir friend name " + FC + " ")), None), 8) or ""
        row = wait_for(lambda: next((f for f in lst(c).get("friends", []) if f.get("id") == FC[:16] and f.get("name") == C_NAME), None), 10) or {}
        file_ok = wait_for(lambda: friends(e) == [SELF, C1], 10)
        rr = r.get("r") or {}
        ok = (ok_up and empty == ("bad_request", "name") and r.get("ok") and rr.get("code") == CODE and rr.get("life_s") == 86400 and rr.get("link") == LINK + CODE   # (P143: "no link" was stale since P139)
              and len(line) == 5 and line[:2] == ["pake", "show"] and line[2].startswith("fr-") and line[3:] == ["friend", "sign"]
              and i1.get("state") == "showing" and i1.get("code") == CODE and i1.get("name") == C_NAME and 86000 < i1.get("life_s", 0) <= 86400
              and busy == ("busy", "inviting") and bool(four) and bool(done) and named == f"dir friend name {FC} {q(C_NAME)}"
              and row.get("state") == "mutual" and row.get("on") == 1 and bool(file_ok))
        report("FD3", ok, f"an empty name {empty}; the invite's answer holds the code and 24 hours {rr.get('code') == CODE}/{rr.get('life_s')}, the code's link {rr.get('link') == LINK + CODE}; the node's line "
               f"{[x if not x.startswith('fr-') else 'fr-…' for x in line]}; the watch says showing with the name {i1.get('state')}/{i1.get('name') == C_NAME}; a second invite {busy}; "
               f"a wrong try shows 4 left {bool(four)}; done {bool(done)}; the typed name given to the node for his key {named == f'dir friend name {FC} {q(C_NAME)}'}; "
               f"the list holds him, mutual, one on {row.get('state')}/{row.get('on')}; his device in the friends file {bool(file_ok)}")
        c.close()
    finally:
        e.close()


def fd4():
    enter = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.8, {"state": "failed", "why": "clocks apart"}]]}
    e, c, ok_up = home([], pake={"enter": enter})
    try:
        known(c, 0)
        bad = [err(c.call("friend.accept", {"code": x, "name": "N"})) for x in ("12345678", "1234567890", "12345678a", "")]
        n0 = len(taken(e, "frpake"))
        noname = err(c.call("friend.accept", {"code": "123456789", "name": ""}))
        r = c.call("friend.accept", {"code": "123456789", "name": A_NAME})
        line = (taken(e, "frpake") or [""])[-1].split(" ")
        joining = wait_for(lambda: (invite(c) or {}).get("state") == "joining", 4)
        failed = wait_for(lambda: (invite(c) or {}).get("state") == "failed", 6)
        i = invite(c) or {}
        again = c.call("friend.accept", {"code": "123456789", "name": A_NAME})   # a new run after a failure
        ok = (ok_up and all(x == ("bad_request", "code") for x in bad) and noname == ("bad_request", "name") and n0 == 0 and r.get("ok")
              and len(line) == 8 and line[:5] == ["pake", "enter", "123456789", "-", "-"] and line[5].startswith("fr-") and line[6:] == ["friend", "sign"]
              and bool(joining) and bool(failed) and i.get("why") == "clock" and i.get("name") == A_NAME and "code" not in i and again.get("ok"))
        report("FD4", ok, f"malformed codes refused before the node {bad} (lines sent: {n0}); no name {noname}; accept ok {r.get('ok')}; the node got the nine digits with no name of this computer "
               f"{line[:5] == ['pake', 'enter', '123456789', '-', '-']}; joining {bool(joining)}; then failed with why {i.get('why')!r}; no code in the watch's object {'code' not in i}; a new run after it {again.get('ok')}")
        c.close()
    finally:
        e.close()


def fd5():
    e, c, ok_up = home([])
    try:
        known(c, 0)
        idle = c.call("friend.invite.cancel")
        c.call("friend.invite", {"name": A_NAME})
        showing = (invite(c) or {}).get("state") == "showing"
        r = c.call("friend.invite.cancel")
        sent = "pake cancel friend" in taken(e, "frpake")
        gone = wait_for(lambda: invite(c) is None, 4)
        wait_for(lambda: False, 0.5)   # the node's own `failed cancelled` comes after: it must start nothing
        still = invite(c) is None
        r2 = c.call("friend.invite", {"name": A_NAME})
        ok = ok_up and idle.get("ok") and showing and r.get("ok") and sent and bool(gone) and still and r2.get("ok")
        report("FD5", ok, f"a cancel with no run {idle.get('ok')}; showing {showing}; cancel ok {r.get('ok')}, the node told {sent}; the invite gone {bool(gone)} and still gone after the node's own word {still}; "
               f"a new invite after it {r2.get('ok')}")
        c.close()
    finally:
        e.close()


def fd6():
    e, c, ok_up = home(TWO)
    try:
        known(c, 2)
        wait_for(lambda: friends(e) == [SELF, A1, A2, A3], 10)
        new = "Karim's home"
        r = c.call("friend.rename", {"id": FA[:16], "name": new})
        got = next((x for x in taken(e) if x.startswith("dir friend name ")), "")
        shown = wait_for(lambda: any(f.get("id") == FA[:16] and f.get("name") == new for f in lst(c).get("friends", [])), 10)
        unknown = (c.call("friend.rename", {"id": "00" * 8, "name": "x"}).get("err") or {}).get("code")
        empty = err(c.call("friend.rename", {"id": FA[:16], "name": " "}))
        rm = c.call("friend.remove", {"id": FA[:16]})
        at_answer = friends(e)
        ended = next((x for x in taken(e) if x.startswith("dir friend end ")), "")
        out = wait_for(lambda: all(f.get("id") != FA[:16] for f in lst(c).get("friends", [{"id": FA[:16]}])), 10)
        again = (c.call("friend.remove", {"id": FA[:16]}).get("err") or {}).get("code")
        frscript(e, lines=[x for x in TWO if FB in x], end="err no")
        refused = (c.call("friend.remove", {"id": FB[:16]}).get("err") or {}).get("code")
        ok = (ok_up and r.get("ok") and got == f"dir friend name {FA} {q(new)}" and bool(shown) and unknown == "not_found" and empty == ("bad_request", "name")
              and rm.get("ok") and at_answer == [SELF] and ended == "dir friend end " + FA and bool(out) and again == "not_found" and refused == "not_ready")
        report("FD6", ok, f"rename ok {r.get('ok')}, the node's line {got == f'dir friend name {FA} {q(new)}'}, shown {bool(shown)}; an unknown id {unknown}; an empty name {empty}; "
               f"remove ok {rm.get('ok')}: his three keys out of the friends file when the answer came {at_answer == [SELF]}, the node's line {ended == 'dir friend end ' + FA}, "
               f"gone from the list {bool(out)}; again {again}; the node's refusal {refused}")
        c.close()
    finally:
        e.close()


def fd7():
    e, c, ok_up = joined(TWO)
    try:
        r = known(c, 2)
        file_ok = wait_for(lambda: sorted(friends(e) or [])[0:0] == [] and set(friends(e) or []) == {NEWK, SELF, A1, A2, A3}, 10)
        ops = {"friend.invite": {"name": "x"}, "friend.accept": {"code": "123456789", "name": "x"}, "friend.invite.cancel": {},
               "friend.rename": {"id": FA[:16], "name": "x"}, "friend.remove": {"id": FA[:16]}}
        got = {op: err(c.call(op, a)) for op, a in ops.items()}
        sent = [x for x in taken(e) if not x.startswith("dir friend list") and not x.startswith("dir friend look")] + taken(e, "frpake")
        ok = (ok_up and r.get("home") is False and len(r.get("friends", [])) == 2 and r.get("invite") is None and bool(file_ok)
              and all(v == ("not_available", "not_home") for v in got.values()) and not sent)
        report("FD7", ok, f"a joined computer: home {r.get('home')}, the two friends listed, no invite {r.get('invite') is None}; its friends file holds its owner's home and the mutual friend's three "
               f"{bool(file_ok)}; every changing op {sorted(set(got.values()))}; a changing line sent to the node: {len(sent)}")
        c.close()
    finally:
        e.close()


def fd8():
    out = []
    # an older node: no friends.json, `bad:` to the list
    e, c, ok_up = home(script=False)
    try:
        wait_for(lambda: "dir friend list" in taken(e), 10)
        wait_for(lambda: False, 0.6)
        r = lst(c)
        said = e.log().count("the node's list of friends was not read")
        out.append(("an older node", ok_up and r.get("known") is False and r.get("friends") == [] and said == 1, f"known {r.get('known')}, said in the log {said} time(s)"))
        c.close()
    finally:
        e.close()
    # a bad line among good ones, and a cut answer after a good list
    e, c, ok_up = home([fr(FA, ndev=1, name=A_NAME), fdev(FA, A1), "FRIEND nothex state=mutual made=1 ended=0 ndev=1 up=0 seen=-1 name=-", fr(FB, state="odd", name=B_NAME)])
    try:
        r = known(c, 1)
        one = [f.get("id") for f in r.get("friends", [])] == [FA[:16]]
        frscript(e, raw=fr(FB, name=B_NAME) + "\n")   # no `ok N`: cut
        c.call("friend.rename", {"id": FA[:16], "name": "z"})   # asks the node again (the name's answer is the default ok)
        wait_for(lambda: False, 0.8)
        kept = [f.get("id") for f in lst(c).get("friends", [])] == [FA[:16]]
        out.append(("a bad line, a cut answer", ok_up and one and kept, f"the good friend alone {one}; the last good list kept after a cut answer {kept}"))
        c.close()
    finally:
        e.close()
    # the node down: the friends file's keys stay
    def pre(e):
        home_keys(e)
        os.makedirs(os.path.join(e.data, "keys"), exist_ok=True)
        with open(os.path.join(e.data, "keys", "friends.txt"), "w", encoding="ascii", newline="\n") as f:
            f.write(SELF + "\n" + A1 + "\n")
    e, c, ok_up = up(True, pre)   # no devices.json and no friends.json: both lists unknown (`ok 0` for devices: known)
    try:
        wait_for(lambda: False, 1.0)
        kept = friends(e)
        out.append(("lists not known", ok_up and kept == [SELF, A1], f"a friend's key the file held before stays while the friends' list is unknown {kept == [SELF, A1]}"))
        c.close()
    finally:
        e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("FD8", not bad, "; ".join(f"{n} {'ok' if ok else 'NO'} ({d})" for n, ok, d in out))


def fd9():
    show = {"answer": f"code {CODE} life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}], [1.0, {"state": "showing", "tries_left": 3}]]}
    e, c, ok_up = home([], pake={"show": show})
    try:
        known(c, 0)
        p = c.call("device.pair.new")
        f = c.call("friend.invite", {"name": A_NAME})
        pc, fc = (p.get("r") or {}).get("code"), (f.get("r") or {}).get("code")
        three = wait_for(lambda: (invite(c) or {}).get("tries_left") == 3, 6)
        pg = c.call("device.pair.get").get("r") or {}
        c.call("friend.invite.cancel")
        wait_for(lambda: False, 0.6)
        pg2 = c.call("device.pair.get").get("r") or {}
        c.call("device.pair.cancel")
        wait_for(lambda: (c.call("device.pair.get").get("r") or {}).get("state") in ("failed", "idle"), 5)
        f2 = c.call("friend.invite", {"name": A_NAME})
        i2 = invite(c) or {}
        log = e.log()
        ok = (ok_up and p.get("ok") and f.get("ok") and pc and fc == CODE and pc != fc and bool(three) and pg.get("state") == "showing" and pg.get("tries_left") == 5
              and pg.get("code") == pc and pg2.get("state") == "showing" and f2.get("ok") and i2.get("state") == "showing" and "of no pairing of ours" not in log)
        report("FD9", ok, f"a pairing code and a friend's code at once {p.get('ok')}/{f.get('ok')}, two codes {bool(pc) and pc != fc}; the friend's wrong tries reach the friend's run {bool(three)} and "
               f"not the pairing (its tries {pg.get('tries_left')}, still {pg.get('state')}); the friend's cancel leaves the pairing {pg2.get('state')}; the pairing's cancel leaves a new friend's run "
               f"{i2.get('state')}; no event went astray {'of no pairing of ours' not in log}")
        c.close()
    finally:
        e.close()


def fd10():
    show = {"answer": f"code {CODE} life 86400",
            "events": [[0.1, {"state": "showing", "tries_left": 5}], [0.6, {"state": "done", "friend": FC, "_lines": [fr(FC, ndev=1), fdev(FC, C1)]}]]}
    e, c, ok_up = home(TWO, pake={"show": show})
    try:
        known(c, 2)
        c.call("friend.invite", {"name": C_NAME})
        wait_for(lambda: (invite(c) or {}).get("state") == "done", 6)
        c.call("friend.accept", {"code": "246813579", "name": "Typed name"})
        c.call("friend.rename", {"id": FA[:16], "name": "Renamed friend"})
        c.call("friend.remove", {"id": FA[:16]})
        # program-spec 137 (LK-I5): a link read whole, and one refused, leave no link and no code behind either
        lk = c.call("friend.link", {"link": LINK + "975318642"})
        c.call("friend.link", {"link": LINK + "97531864"})
        wait_for(lambda: False, 0.6)
        log = e.log()
        d = c.call("diag.make")
        text = log + json.dumps(d, ensure_ascii=False)
        leaks = [n for n, v in (("an owner key", FA), ("an owner key", FC), ("a device key", A1), ("a device key", C1), ("a key's first 16", FA[:16]), ("a name", A_NAME), ("a name", C_NAME),
                                ("an encoded name", q(A_NAME)), ("the new name", "Renamed friend"), ("the typed name", "Typed name"), ("the shown code", CODE), ("the typed code", "246813579"),
                                ("a link", LINK), ("a link's code", "975318642"), ("a refused link's digits", "97531864")) if v in text]
        ok = ok_up and not leaks and "FRIENDS" in log and (lk.get("r") or {}).get("code") == "975318642"
        report("FD10", ok, f"the log and the diagnostics file after a list, an invite that ended in a friend, an accept, a rename, a remove and two links read: {leaks or 'no key, no name, no code and no link'} "
               f"(FRD-I4, LK-I5); the log's own lines there {'FRIENDS' in log}")
        c.close()
    finally:
        e.close()


# ---------------------------------------------------------------- program-spec 137: the friend's invite link
LINK = "deepnile://friend/"


def fd11():
    show = {"answer": f"code {CODE} life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}]]}
    e, c, ok_up = home([], pake={"show": show})
    try:
        known(c, 0)
        r = c.call("friend.invite", {"name": C_NAME}).get("r") or {}
        showing = wait_for(lambda: (invite(c) or {}).get("state") == "showing", 6)
        i1 = invite(c) or {}
        c.call("friend.invite.cancel")
        gone = wait_for(lambda: invite(c) is None or not (invite(c) or {}).get("link"), 6)
        i2 = invite(c)
        ok = (ok_up and r.get("code") == CODE and r.get("link") == LINK + CODE and len(r.get("link") or "") == 27 and bool(showing) and i1.get("link") == LINK + CODE
              and bool(gone) and LINK not in e.log())
        report("FD11", ok, f"friend.invite answers the link beside its code {r.get('link') == LINK + CODE} (27 bytes {len(r.get('link') or '') == 27}); the list's invite carries the same while showing "
               f"{i1.get('link') == LINK + CODE}; none after a cancel {bool(gone)} (the invite then {None if i2 is None else i2.get('state')}); no link in the log {LINK not in e.log()} (137.2, LK-I5)")
        c.close()
    finally:
        e.close()


def fd12():
    e, c, ok_up = home([])
    try:
        known(c, 0)
        before = len(taken(e)) + len(taken(e, "frpake"))
        whole = c.call("friend.link", {"link": LINK + "428913705"})
        other = c.call("friend.link", {"link": "DeepNile://Friend/000000000"})
        cases = [("eight digits", LINK + "42891370", "code"), ("ten digits", LINK + "4289137055", "code"), ("a letter", LINK + "42891370x", "code"),
                 ("a query", LINK + "428913705?a=1", "code"), ("a fragment", LINK + "428913705#x", "code"), ("a trailing slash", LINK + "428913705/", "code"),
                 ("no code", LINK, "code"), ("a percent form", LINK + "%34%32%38913705", "code"), ("the pages' own address", "deepnile://app/main/index.html", "kind"),
                 ("another word", "deepnile://friends/428913705", "kind"), ("a port", "deepnile://friend:80/428913705", "kind"), ("one slash", "deepnile:/friend/428913705", "kind"),
                 ("another scheme", "https://friend/428913705", "scheme"), ("an empty text", "", "scheme"), ("65 bytes", LINK + "428913705" + "0" * 38, "code"), ("140 bytes", LINK + "428913705" + "0" * 113, "long"),   # (140.4: the bound is 139)
                 ("a space", LINK + "428 913 705", "form"), ("a space before", " " + LINK + "428913705", "form"), ("digits of another script", LINK + "٤٢٨913705", "form"),
                 ("a number, not a text", 428913705, "form"), ("a list", [LINK + "428913705"], "form")]
        got = [(n, err(c.call("friend.link", {"link": v})), w) for n, v, w in cases]
        none = err(c.call("friend.link", {}))
        wrong = [f"{n}: {g}" for n, g, w in got if g != ("bad_request", w)]
        after = len(taken(e)) + len(taken(e, "frpake"))
        i = invite(c)
        ok = (ok_up and (whole.get("r") or {}) == {"code": "428913705"} and (other.get("r") or {}).get("code") == "000000000" and not wrong and none == ("bad_request", "form")
              and after == before and i is None)
        report("FD12", ok, f"friend.link: a whole link gives its code and nothing else {(whole.get('r') or {}) == {'code': '428913705'}}, the scheme and the word in any case "
               f"{(other.get('r') or {}).get('code') == '000000000'}; {len(cases)} refusals each by its word {wrong or 'all'}, no link at all {none}; the node was asked nothing {after == before} and "
               f"no invite began {i is None} (137.2, LK-I1, LK-I6)")
        c.close()
    finally:
        e.close()


def fd13():
    e, c, ok_up = joined(TWO)
    try:
        r = known(c, 2)
        before = len(taken(e, "frpake"))
        got = err(c.call("friend.link", {"link": LINK + "428913705"}))
        bad = err(c.call("friend.link", {"link": LINK + "4289"}))
        ok = ok_up and r.get("home") is False and got == ("not_available", "not_home") and bad == ("not_available", "not_home") and len(taken(e, "frpake")) == before
        report("FD13", ok, f"a joined computer: friend.link is refused {got}, a link that is not whole the same way {bad} (no code is read here), the node asked nothing "
               f"{len(taken(e, 'frpake')) == before} (137.2, FRD-I3)")
        c.close()
    finally:
        e.close()


def fd14():
    """P142: the real node's words for a run that failed, each as the engine's own; `found` is a step of joining.
    P157d: `not found` is `not_found` since 143.7 (P145; FD27 checks it too); this case was written before it and said `code`"""
    out = []
    for word, want in (("expired", "timeout"), ("5 wrong tries", "tries"), ("your own code", "own"), ("old owner", "own"), ("clocks apart", "clock"), ("too many friends", "full"),
                       ("wrong code", "code"), ("not found", "not_found"), ("no answer", "no_answer"), ("bad offer", "no_answer"), ("no link pairing", "no_answer"),
                       ("not approved", "other"), ("peers file", "other"), ("a word of a later node", "other")):
        enter = {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.2, {"state": "found"}], [0.3, {"state": "pairing"}], [0.4, {"state": "failed", "why": word}]]}
        e, c, ok_up = home([], pake={"enter": enter})
        try:
            known(c, 0)
            r = c.call("friend.accept", {"code": CODE, "name": A_NAME})
            mid = wait_for(lambda: (invite(c) or {}).get("state") == "joining", 3)
            end = wait_for(lambda: (invite(c) or {}).get("state") == "failed", 6)
            i = invite(c) or {}
            raw = word in json.dumps(i) and word != want
            out.append((word, ok_up and r.get("ok") and bool(mid) and bool(end) and i.get("why") == want and not raw, f"{i.get('why')}"))
            c.close()
        finally:
            e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("FD14", not bad, f"{len(out)} of the node's words for a failed run, each said as the engine's own and never as the node's: {bad or 'all as wanted'}")


def fd15():
    """P142: `busy friend` from a run the engine has none of (cancelled, then the line once more); the node's refusals"""
    out = []
    e, c, ok_up = home([], orphan=True)
    try:
        known(c, 0)
        f = c.call("friend.invite", {"name": A_NAME})
        lines = [x.split(" ")[1] for x in taken(e, "frpake")]
        i = invite(c) or {}
        out.append(("a run the engine had none of", ok_up and f.get("ok") and (f.get("r") or {}).get("code") == CODE and lines == ["show", "cancel", "show"] and i.get("state") == "showing",
                    f"the invite {f.get('ok')}, the node's lines {lines}, the run {i.get('state')}"))
        c.call("friend.invite.cancel")
        q0 = c.call("friend.invite.cancel")                 # nothing runs: quiet, the node not asked a second cancel that it would refuse loudly
        said = "the node's answer to pake cancel friend" in e.log()
        out.append(("a cancel with nothing to cancel", not said, f"the second cancel {q0.get('ok')}, a line in the log about the node's answer {said}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = home([fr(FA, ndev=1, name=A_NAME), fdev(FA, A1)], home=False)
    try:
        known(c, 1)
        inv = err(c.call("friend.invite", {"name": B_NAME}))
        acc = err(c.call("friend.accept", {"code": CODE, "name": B_NAME}))
        nm = err(c.call("friend.rename", {"id": FA[:16], "name": "z"}))
        en = err(c.call("friend.remove", {"id": FA[:16]}))
        none = invite(c)
        out.append(("a node that is not the home", ok_up and inv == acc == nm == en == ("not_available", "not_home") and none is None, f"invite {inv}, accept {acc}, rename {nm}, end {en}; no run left {none is None}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = home([fr(FA, ndev=1, name=A_NAME), fdev(FA, A1)])
    try:
        known(c, 1)
        frscript(e, lines=[])                               # the node no longer holds him
        nm = (c.call("friend.rename", {"id": FA[:16], "name": "z"}).get("err") or {}).get("code")
        again = wait_for(lambda: lst(c).get("friends") == [], 8)
        out.append(("no such friend", ok_up and nm == "not_found" and bool(again), f"rename {nm}; the list asked again and now empty {bool(again)}"))
        c.close()
    finally:
        e.close()
    report("FD15", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out))


def fd16():
    """P142: an ended friend the node keeps for 30 days (state=ended) is in no list and counted nowhere; his computers leave the friends file"""
    e, c, ok_up = home([fr(FA, ndev=1, up_=1, seen=0, name=A_NAME), fdev(FA, A1), fr(FB, ndev=1, name=B_NAME), fdev(FB, B1)])
    try:
        known(c, 2)
        both = wait_for(lambda: A1 in friends(e) and B1 in friends(e), 8)
        r = c.call("friend.remove", {"id": FA[:16]})
        one = known(c, 1)
        node = [x for x in (json.load(open(os.path.join(e.marks, "friends.json"), encoding="utf-8")).get("lines") or []) if x.startswith("FRIEND " + FA)]
        kept = len(node) == 1 and " state=ended " in node[0] and " ndev=0 " in node[0]
        out_file = wait_for(lambda: A1 not in friends(e) and B1 in friends(e), 8)
        again = (c.call("friend.rename", {"id": FA[:16], "name": "z"}).get("err") or {}).get("code")
        ok = ok_up and bool(both) and r.get("ok") and [f.get("id") for f in one.get("friends", [])] == [FB[:16]] and kept and bool(out_file) and again == "not_found"
        report("FD16", ok, f"ended {r.get('ok')}; the node still holds him as ended with no computer {kept}; the engine's list the other alone {[f.get('id') for f in one.get('friends', [])] == [FB[:16]]}; "
               f"his computer left the friends file and the other's stayed {bool(out_file)}; a rename of him after {again}")
        c.close()
    finally:
        e.close()


# ---------------------------------------------------------------- program-spec 140 (P143): the keyed invite
# The fake node answers directory-spec 3b.12's four lines when friends.json holds "invite" (a node of v9.8r), and the
# older node's usage line when it does not. INV is the suite's own made-up text: no home ever made it.
INV = "kafnfuws2" + "ljnfuws2" * 12 + "pbldievf" + "uws2ljnf"
INV_ENDS = 0x12345678   # the time the made-up text says it ends: long past
SHOW = {"answer": f"code {CODE} life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}]]}


def inv_live(seconds=3600):
    """a text of the form that ends SECONDS from now: the made-up one with its four bytes of time written again (its
    six check bytes then say nothing true: the fake node checks the form alone, as the engine does)"""
    import base64
    import struct
    import time
    b = bytearray(base64.b32decode(INV[1:].upper()))
    b[65:69] = struct.pack("<I", int(time.time()) + seconds)
    return "k" + base64.b32encode(bytes(b)).decode().lower()


def new_friend(k, d):
    return [fr(k, made=1765300000, ndev=1, up_=1, seen=0), fdev(k, d)]


def fd17():
    """the invite made: the node is asked for an invite after the code; the answer is keyed; signing ends the code; done names the friend"""
    new = {"answer": f"invite {INV} life 86400",
           "events": [[0.1, {"state": "waiting"}], [1.5, {"state": "signing"}], [1.0, {"state": "done", "friend": FC, "_lines": new_friend(FC, C1)}]]}
    e, c, ok_up = home([], pake={"show": SHOW}, invite={"new": new})
    try:
        known(c, 0)
        import time
        t0 = time.time()
        r = c.call("friend.invite", {"name": C_NAME})
        rr = r.get("r") or {}
        # P157d: `dir friend invite-status` is asked at the node's start since 143.4 (P145), after this case was written:
        # it is not a line of this invite, so it is not counted among them
        lines = [x for x in taken(e) if x.startswith("dir friend invite-") and not x.startswith("dir friend invite-status")]
        pk = [x.split(" ")[1] for x in taken(e, "frpake")]
        i1 = invite(c) or {}
        busy = err(c.call("friend.invite", {"name": "Another"}))
        signing = wait_for(lambda: (invite(c) or {}).get("state") == "joining", 6)
        i2 = invite(c) or {}
        code_ended = wait_for(lambda: "pake cancel friend" in taken(e, "frpake"), 4)
        done = wait_for(lambda: (invite(c) or {}).get("state") == "done", 6)
        i3 = invite(c) or {}
        named = wait_for(lambda: next((x for x in taken(e) if x.startswith("dir friend name " + FC + " ")), None), 8) or ""
        row = wait_for(lambda: next((f for f in lst(c).get("friends", []) if f.get("id") == FC[:16] and f.get("name") == C_NAME), None), 10) or {}
        ok = (ok_up and r.get("ok") and rr.get("code") == CODE and rr.get("keyed") is True and rr.get("link") == LINK + INV and len(rr.get("link") or "") == 139
              and t0 + 86000 < rr.get("ends", 0) < t0 + 86500 and pk[:1] == ["show"] and len(lines) == 1 and lines[0].startswith("dir friend invite-new fi-")
              and i1.get("state") == "showing" and i1.get("keyed") is True and i1.get("side") == "home" and i1.get("link") == LINK + INV and i1.get("code") == CODE and i1.get("name") == C_NAME
              and busy == ("busy", "inviting") and bool(signing) and i2.get("step") == "signing" and "link" not in i2 and "code" not in i2 and bool(code_ended)
              and bool(done) and i3.get("keyed") is True and named == f"dir friend name {FC} {q(C_NAME)}" and row.get("state") == "mutual")
        report("FD17", ok, f"friend.invite: the code {rr.get('code') == CODE}, keyed {rr.get('keyed')}, a link of 139 characters that is the node's text {rr.get('link') == LINK + INV}, "
               f"ends a day from now {t0 + 86000 < rr.get('ends', 0) < t0 + 86500}; the node's lines: the code first {pk[:1]}, then one invite-new with a name of its own {len(lines) == 1}; "
               f"the watch shows it, keyed, with link and code {i1.get('state')}/{i1.get('keyed')}; a second invite {busy}; the link opened: joining, step {i2.get('step')!r}, no link and no code "
               f"left in the object {'link' not in i2 and 'code' not in i2}, the code ended at the node {bool(code_ended)}; done {bool(done)}, still said keyed {i3.get('keyed')}; "
               f"the typed name given for the new key {named == f'dir friend name {FC} {q(C_NAME)}'}; listed {row.get('state')} (140.1, 140.4, LK-I16)")
        c.close()
    finally:
        e.close()


def fd18():
    """an older node (no invite lines): the code and the nine digits' link, as section 137 gave them"""
    e, c, ok_up = home([], pake={"show": SHOW})
    try:
        known(c, 0)
        rr = c.call("friend.invite", {"name": C_NAME}).get("r") or {}
        i1 = invite(c) or {}
        asked = [x for x in taken(e) if x.startswith("dir friend invite-new ")]
        ok = (ok_up and rr.get("code") == CODE and rr.get("keyed") is False and rr.get("link") == LINK + CODE and i1.get("keyed") is False and i1.get("link") == LINK + CODE
              and len(asked) == 1 and "invite " + INV[:8] not in e.log())
        report("FD18", ok, f"an older node: the invite was asked for once {len(asked) == 1} and not given; the answer is not keyed {rr.get('keyed') is False} and its link is the code's "
               f"{rr.get('link') == LINK + CODE}; the watch the same {i1.get('link') == LINK + CODE} (140.1)")
        c.close()
    finally:
        e.close()


def fd19():
    """friend.link for a keyed link: its text, its time, over; the refusals; nothing asked of the node"""
    e, c, ok_up = home([], invite={})
    try:
        known(c, 0)
        wait_for(lambda: any(x == "dir friend invite-status" for x in taken(e)), 5)
        before = len(taken(e)) + len(taken(e, "frpake"))
        live = inv_live()
        a = c.call("friend.link", {"link": LINK + INV}).get("r") or {}
        b = c.call("friend.link", {"link": "DEEPNILE://FRIEND/" + live.upper()}).get("r") or {}
        cases = [("120 characters", LINK + INV[:-1], "code"), ("122 characters", LINK + INV + "a", "long"), ("a digit that base32 lacks", LINK + INV[:40] + "1" + INV[41:], "code"),
                 ("another first letter", LINK + "j" + INV[1:], "code"), ("another form byte", LINK + INV[:2] + "a" + INV[3:], "code"),
                 ("a slash after it", LINK + INV[:-1] + "/", "code"), ("a query in it", LINK + INV[:-2] + "?a", "code"), ("140 bytes", LINK + INV + "/", "long"),
                 ("nine digits and then the text", LINK + "428913705" + INV[:100], "code")]
        got = [(n, err(c.call("friend.link", {"link": v})), w) for n, v, w in cases]
        wrong = [f"{n}: {g}" for n, g, w in got if g != ("bad_request", w)]
        after = len(taken(e)) + len(taken(e, "frpake"))
        ok = (ok_up and a == {"invite": INV, "ends": INV_ENDS, "over": True} and b.get("invite") == live and b.get("over") is False and "code" not in b
              and not wrong and after == before and invite(c) is None)
        report("FD19", ok, f"friend.link: a keyed link gives its text, the time it ends and that it is over {a == {'invite': INV, 'ends': INV_ENDS, 'over': True}}; one in upper case that ends "
               f"in an hour: the text in lower case, not over, no code {b.get('invite') == live and b.get('over') is False and 'code' not in b}; {len(cases)} refusals each by its word "
               f"{wrong or 'all'}; the node asked nothing {after == before}; no run began {invite(c) is None} (140.4, LK-I10, LK-I13, LK-I14)")
        c.close()
    finally:
        e.close()


def fd20():
    """friend.take: refused before the node; the node's line; looking, signing, done with the name; the node's refusals"""
    out = []
    take = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [1.2, {"state": "signing"}], [0.8, {"state": "done", "friend": FC, "_lines": new_friend(FC, C1)}]]}
    e, c, ok_up = home([], invite={"take": take})
    try:
        known(c, 0)
        live = inv_live()
        n0 = len([x for x in taken(e) if x.startswith("dir friend invite-take")])
        pre = [err(c.call("friend.take", {"invite": v, "name": "N"})) for v in (INV[:-1], "428913705", LINK + live, "", 7)]
        over = err(c.call("friend.take", {"invite": INV, "name": "N"}))
        noname = err(c.call("friend.take", {"invite": live, "name": "  "}))
        n1 = len([x for x in taken(e) if x.startswith("dir friend invite-take")])
        r = c.call("friend.take", {"invite": live.upper(), "name": " " + C_NAME + " "})
        line = next((x for x in taken(e) if x.startswith("dir friend invite-take ")), "").split(" ")
        i1 = invite(c) or {}
        busy = err(c.call("friend.take", {"invite": live, "name": "Another"}))
        busy2 = err(c.call("friend.invite", {"name": "Another"}))
        signing = wait_for(lambda: (invite(c) or {}).get("step") == "signing", 6)
        done = wait_for(lambda: (invite(c) or {}).get("state") == "done", 6)
        named = wait_for(lambda: next((x for x in taken(e) if x.startswith("dir friend name " + FC + " ")), None), 8) or ""
        nopake = taken(e, "frpake") == []
        ok = (ok_up and all(x == ("bad_request", "invite") for x in pre) and over == ("bad_request", "over") and noname == ("bad_request", "name") and n0 == n1 == 0
              and r.get("ok") and len(line) == 5 and line[3] == live and line[4].startswith("fi-")
              and i1.get("state") == "joining" and i1.get("keyed") is True and i1.get("side") == "new" and i1.get("step") == "looking" and i1.get("name") == C_NAME
              and "link" not in i1 and "invite" not in i1 and live not in json.dumps(i1) and busy == busy2 == ("busy", "inviting")
              and bool(signing) and bool(done) and named == f"dir friend name {FC} {q(C_NAME)}" and nopake)
        out.append(("a take to its end", ok, f"texts that do not read refused before the node {pre} (lines sent {n1}); one that is over {over}; no name {noname}; the take ok {r.get('ok')}; "
                    f"the node got the text in lower case and a name of its own {len(line) == 5 and line[3] == live}; the watch: joining, keyed, looking, no text in it "
                    f"{i1.get('state')}/{i1.get('step')}/{live not in json.dumps(i1)}; a second take and an invite meanwhile {busy}/{busy2}; signing {bool(signing)}; done {bool(done)}; "
                    f"the name given {named == f'dir friend name {FC} {q(C_NAME)}'}; no line to the code's slot {nopake}"))
        c.close()
    finally:
        e.close()
    for ans, want in (("err the invite's text does not check", ("bad_request", "invite")), ("err the invite is over", ("bad_request", "over")), ("err your own invite", ("bad_request", "own")),
                      ("err no answer", ("not_available", "linked")), ("err invite needs --owner-key (the owner's home device)", ("not_available", "not_home")),
                      ("err peers file", ("not_ready", "node")), ("err no link pairing", ("not_ready", "node")),
                      ("err dir friend list | name KEYHEX NAME | end KEYHEX | look | status", ("not_available", "old"))):
        e, c, ok_up = home([], invite={"take": {"answer": ans, "events": []}})
        try:
            known(c, 0)
            got = err(c.call("friend.take", {"invite": inv_live(), "name": A_NAME}))
            none = invite(c) is None
            raw = ans in e.log()
            out.append((ans[:28], ok_up and got == want and none and not raw, f"{got}, no run left {none}, the node's own line in the log {raw}"))
            c.close()
        finally:
            e.close()
    report("FD20", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (140.3, 140.4)")


def fd21():
    """3b.12's words for an invite's run that failed, on each side, each as the engine's own and never the node's"""
    out = []
    words = (("expired", "expired"), ("used", "used"), ("your own invite", "own"), ("old owner", "own"), ("clocks apart", "clock"), ("too many friends", "full"),
             ("no answer", "no_answer"), ("bad offer", "no_answer"), ("no link pairing", "no_answer"), ("peers file", "other"), ("a word of a later node", "other"))
    for word, want in words:
        take = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.3, {"state": "signing"}], [0.3, {"state": "failed", "why": word}]]}
        e, c, ok_up = home([], invite={"take": take})
        try:
            known(c, 0)
            r = c.call("friend.take", {"invite": inv_live(), "name": A_NAME})
            end = wait_for(lambda: (invite(c) or {}).get("state") == "failed", 6)
            i = invite(c) or {}
            raw = word in json.dumps(i) and word != want
            out.append(("taken: " + word, ok_up and r.get("ok") and bool(end) and i.get("why") == want and i.get("keyed") is True and i.get("side") == "new" and not raw, f"{i.get('why')}"))
            c.close()
        finally:
            e.close()
    for word, want in (("expired", "expired"), ("clocks apart", "clock"), ("no answer", "no_answer"), ("your own invite", "own")):
        new = {"answer": f"invite {INV} life 86400", "events": [[0.1, {"state": "waiting"}], [0.4, {"state": "failed", "why": word}]]}
        e, c, ok_up = home([], pake={"show": SHOW}, invite={"new": new})
        try:
            known(c, 0)
            c.call("friend.invite", {"name": A_NAME})
            end = wait_for(lambda: (invite(c) or {}).get("state") == "failed", 6)
            i = invite(c) or {}
            code_ended = wait_for(lambda: "pake cancel friend" in taken(e, "frpake"), 4)
            out.append(("made: " + word, ok_up and bool(end) and i.get("why") == want and i.get("keyed") is True and i.get("side") == "home" and "link" not in i and bool(code_ended),
                        f"{i.get('why')}, the code ended with it {bool(code_ended)}"))
            c.close()
        finally:
            e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("FD21", not bad, f"{len(out)} endings of an invite's run, each said as the engine's own word and never as the node's; a made invite's failure ends its code: {bad or 'all as wanted'} (140.2, 140.3, LK-I17)")


def fd22():
    """the cancel on each side; `busy invite` from a run the engine has none of; the code's end ends the invite, and a code's failure too"""
    out = []
    e, c, ok_up = home([], pake={"show": SHOW}, invite={})
    try:
        known(c, 0)
        c.call("friend.invite", {"name": A_NAME})
        r = c.call("friend.invite.cancel")
        both = "pake cancel friend" in taken(e, "frpake") and "dir friend invite-cancel made" in taken(e)
        gone = wait_for(lambda: invite(c) is None, 4)
        wait_for(lambda: False, 0.5)   # the node's two `failed cancelled` come after: they must start nothing
        still = invite(c) is None
        c.call("friend.take", {"invite": inv_live(), "name": A_NAME})
        r2 = c.call("friend.invite.cancel")
        taken_side = "dir friend invite-cancel taken" in taken(e)
        nomore = taken(e, "frpake").count("pake cancel friend") == 1
        r3 = c.call("friend.invite", {"name": A_NAME})
        out.append(("the cancel", ok_up and r.get("ok") and both and bool(gone) and still and r2.get("ok") and taken_side and nomore and (r3.get("r") or {}).get("keyed") is True,
                    f"a made invite: the code and the invite both ended at the node {both}, gone {bool(gone)} and still gone {still}; an invite being taken: its own cancel {taken_side}, "
                    f"no line to the code's slot for it {nomore}; a new invite after both, keyed {(r3.get('r') or {}).get('keyed')}"))
        c.close()
    finally:
        e.close()
    none = "INVITE side=made state=none\nINVITE side=taken state=none"   # (a status that showed the made one would have the engine show it as found: FD23)
    for side in ("made", "taken"):
        e, c, ok_up = home([], pake={"show": SHOW}, invite={"orphan": side, "status": none})
        try:
            known(c, 0)
            r = c.call("friend.invite", {"name": A_NAME}) if side == "made" else c.call("friend.take", {"invite": inv_live(), "name": A_NAME})
            lines = [x.split(" ")[2] + (" " + x.split(" ")[3] if "cancel" in x else "") for x in taken(e) if x.startswith("dir friend invite-") and "status" not in x]
            want = ["invite-new", "invite-cancel made", "invite-new"] if side == "made" else ["invite-take", "invite-cancel taken", "invite-take"]
            i = invite(c) or {}
            out.append((f"a {side} invite the engine had none of", ok_up and r.get("ok") and lines == want and i.get("keyed") is True, f"{r.get('ok')}, the node's lines {lines}, keyed {i.get('keyed')}"))
            c.close()
        finally:
            e.close()
    done = {"answer": f"code {CODE} life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}], [0.8, {"state": "done", "friend": FC, "_lines": new_friend(FC, C1)}]]}
    tries = {"answer": f"code {CODE} life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}], [0.8, {"state": "failed", "why": "5 wrong tries"}]]}
    for name_, show, state, why in (("the code typed first", done, "done", None), ("five wrong tries of the code", tries, "failed", "tries")):
        e, c, ok_up = home([], pake={"show": show}, invite={})
        try:
            known(c, 0)
            c.call("friend.invite", {"name": C_NAME})
            end = wait_for(lambda: (invite(c) or {}).get("state") == state, 6)
            i = invite(c) or {}
            ended = wait_for(lambda: "dir friend invite-cancel made" in taken(e), 4)
            out.append((name_, ok_up and bool(end) and bool(ended) and i.get("keyed") is False and i.get("why") == why, f"{i.get('state')} {i.get('why')}, the invite ended at the node {bool(ended)}, "
                        f"the run said as the code's {i.get('keyed') is False}"))
            c.close()
        finally:
            e.close()
    report("FD22", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (140.1, 140.4, LK-I16)")


def fd23():
    """the node restarted while a keyed invite shows: the link kept, the code dropped; and an invite found at the engine's start"""
    import signal
    from test_pair import node_pids
    from test_profile import node_state
    out = []
    e, c, ok_up = home([], pake={"show": SHOW}, invite={"kept": 5000})   # a node that starts again holds a made invite with 5,000 s left, as one taken up from its file
    try:
        known(c, 0)
        found0 = wait_for(lambda: (invite(c) or {}).get("found") is True, 8)   # (the first node too: the engine did not make it)
        i0 = invite(c) or {}
        out.append(("an invite found at the engine's start", ok_up and bool(found0) and i0.get("state") == "showing" and i0.get("keyed") is True and i0.get("link") is None
                    and i0.get("code") is None and i0.get("name") == "" and 4000 < i0.get("life_s", 0) <= 5000,
                    f"shown {i0.get('state')}, keyed {i0.get('keyed')}, no link {i0.get('link') is None}, no code {i0.get('code') is None}, no name {i0.get('name') == ''}, about 5,000 s left {i0.get('life_s')}"))
        r = c.call("friend.invite.cancel")
        cancelled = wait_for(lambda: "dir friend invite-cancel made" in taken(e), 4)
        out.append(("its cancel", r.get("ok") and bool(cancelled) and invite(c) is None, f"the node told {bool(cancelled)}, gone {invite(c) is None}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = home([], pake={"show": SHOW}, invite={})
    try:
        known(c, 0)
        rr = c.call("friend.invite", {"name": C_NAME}).get("r") or {}
        frscript(e, lines=[], pake={"show": SHOW}, invite={"kept": 5000})   # what the next node will hold
        pids = node_pids(e)
        for p in pids:
            try:
                os.kill(p, signal.SIGTERM)
            except OSError:
                pass
        nocode = wait_for(lambda: (invite(c) or {}).get("state") == "showing" and (invite(c) or {}).get("code") is None, 15)
        i1 = invite(c) or {}
        back = wait_for(lambda: node_state(c) == "up" and len(node_pids(e)) > len(pids), 30)
        kept = wait_for(lambda: 4000 < (invite(c) or {}).get("life_s", 0) <= 5000, 15)
        i2 = invite(c) or {}
        out.append(("the node restarted while the invite showed", ok_up and rr.get("keyed") is True and bool(nocode) and i1.get("link") == LINK + INV and i1.get("name") == C_NAME
                    and bool(back) and bool(kept) and i2.get("state") == "showing" and i2.get("link") == LINK + INV and i2.get("code") is None,
                    f"the run stayed with its link and name and no code {bool(nocode)}; the node back {bool(back)}; the new node's word taken, the time left its own {bool(kept)} ({i2.get('life_s')}); "
                    f"still showing the link {i2.get('link') == LINK + INV}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = home([], pake={"show": SHOW}, invite={})
    try:
        known(c, 0)
        c.call("friend.invite", {"name": C_NAME})
        frscript(e, lines=[], pake={"show": SHOW}, invite={})   # the next node holds none: its file was gone
        pids = node_pids(e)
        for p in pids:
            try:
                os.kill(p, signal.SIGTERM)
            except OSError:
                pass
        failed = wait_for(lambda: (invite(c) or {}).get("state") == "failed", 45 + 40 * e.scale)   # P145 (143.4): after the five asks, 37 s on the test's clock
        i3 = invite(c) or {}
        out.append(("the node came back with no invite", ok_up and bool(failed) and i3.get("why") == "node_gone" and "link" not in i3, f"{i3.get('state')} {i3.get('why')}, no link left {'link' not in i3}"))
        c.close()
    finally:
        e.close()
    report("FD23", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (140.2)")


def fd24():
    """LK-I12: after an invite made and used, one taken, a refused take and links read, the log and the diagnostics file hold no text, link, key or name"""
    new = {"answer": f"invite {INV} life 86400", "events": [[0.1, {"state": "waiting"}], [0.5, {"state": "signing"}], [0.4, {"state": "done", "friend": FC, "_lines": new_friend(FC, C1)}]]}
    take = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.4, {"state": "failed", "why": "used"}]]}
    e, c, ok_up = home([], pake={"show": SHOW}, invite={"new": new, "take": take})
    try:
        known(c, 0)
        c.call("friend.invite", {"name": C_NAME})
        wait_for(lambda: (invite(c) or {}).get("state") == "done", 8)
        c.call("friend.invite.cancel")
        live = inv_live()
        c.call("friend.link", {"link": LINK + live})
        c.call("friend.link", {"link": LINK + live[:-1]})
        c.call("friend.take", {"invite": live, "name": "Typed name"})
        wait_for(lambda: (invite(c) or {}).get("state") == "failed", 8)
        c.call("friend.invite.cancel")
        frscript(e, lines=new_friend(FC, C1), pake={"show": SHOW}, invite={"take": {"answer": "err the invite's text does not check", "events": []}})
        c.call("friend.take", {"invite": live, "name": "Second name"})
        wait_for(lambda: False, 0.6)
        log = e.log()
        d = c.call("diag.make")
        text = log + json.dumps(d, ensure_ascii=False)
        runs = [n for n, v in (("the made invite's text", INV), ("the taken invite's text", live)) for k in range(0, 121 - 20, 7) if v[k:k + 20] in text]
        leaks = sorted(set(runs)) + [n for n, v in (("a link", LINK), ("an owner key", FC), ("a device key", C1), ("a name", C_NAME), ("the typed name", "Typed name"), ("the second name", "Second name"),
                                                    ("the code", CODE)) if v in text]
        # P145 (143.9): the answers that carried a text were sent and their copies wiped; a list asked after holds none of the ended invite
        after = json.dumps(c.call("friend.list"), ensure_ascii=False)
        leaks += [n for n, v in (("the made invite's text in a later list", INV), ("the taken invite's text in a later list", live)) if v in after]
        ok = ok_up and not leaks and "the invite: showing, with its code" in log and "the node refused the invite's take (invite)" in log
        report("FD24", ok, f"the log and the diagnostics file after an invite made and used, links read, an invite taken and told used, and a refused take: {leaks or 'no text, no link, no key, no name and no code'} "
               f"(LK-I12, FRD-I4); the log's own lines there {'the invite: showing, with its code' in log}/{'the node refused the invite' in log}")
        c.close()
    finally:
        e.close()


def fd25():
    """143.4: `invite-status` asked again: an invite found at the node's third answer; five asks, then none"""
    out = []
    asks = lambda e: len([x for x in taken(e) if x == "dir friend invite-status"])   # noqa: E731
    e, c, ok_up = home([], pake={"show": SHOW}, invite={"kept": 5000, "status_none": 2})
    try:
        known(c, 0)
        found = wait_for(lambda: (invite(c) or {}).get("found") is True, 10 * e.scale + 10)
        i = invite(c) or {}
        n = asks(e)
        wait_for(lambda: False, 3)
        out.append(("found at the third answer", ok_up and bool(found) and i.get("state") == "showing" and i.get("keyed") is True and n == 3 and asks(e) == 3,
                    f"found {bool(found)}, shown {i.get('state')}; asked {n} times, and no more after {asks(e) == n}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = home([], pake={"show": SHOW}, invite={"status_none": 99})
    try:
        known(c, 0)
        five = wait_for(lambda: asks(e) >= 5, 40 * e.scale + 10)
        wait_for(lambda: False, 25 * e.scale + 2)
        said = "the node holds no invite of this home (asked 5 times)" in e.log()
        out.append(("five asks, then none", ok_up and bool(five) and asks(e) == 5 and invite(c) is None and said, f"asked {asks(e)} times; no invite shown {invite(c) is None}; the log says so {said}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = home([], pake={"show": SHOW})   # a node before v9.8r: its usage line is another form, asked once
    try:
        known(c, 0)
        wait_for(lambda: asks(e) >= 1, 10)
        wait_for(lambda: False, 8 * e.scale + 2)
        out.append(("an older node is asked once", ok_up and asks(e) == 1, f"asked {asks(e)} time(s)"))
        c.close()
    finally:
        e.close()
    report("FD25", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (143.4, FRD-I12)")


def fd26():
    """143.5: a cancel while friend.invite, friend.accept or friend.take waits for the node: no run after it, the node's run ended"""
    import threading
    out = []
    why = lambda r: ((r.get("err") or {}).get("d") or {}).get("why")   # noqa: E731
    code = lambda r: (r.get("err") or {}).get("code")   # noqa: E731
    slow_new = {"answer": f"invite {INV} life 86400", "wait": 1.5, "events": [[0.1, {"state": "waiting"}]]}
    slow_show = dict(SHOW, wait=1.5)
    slow_enter = {"answer": "ok", "wait": 1.5, "events": [[0.1, {"state": "looking", "dropped": 0}]]}
    slow_take = {"answer": "ok", "wait": 1.5, "events": [[0.1, {"state": "looking"}]]}
    cases = (("friend.invite, the keyed line", {"name": A_NAME}, "friend.invite", dict(pake={"show": SHOW}, invite={"new": slow_new}), "dir friend invite-new", ("friend", "dir friend invite-cancel made")),
             ("friend.invite, the code's line", {"name": A_NAME}, "friend.invite", dict(pake={"show": slow_show}), "pake show", ("frpake", "pake cancel friend")),
             ("friend.accept", {"code": CODE, "name": A_NAME}, "friend.accept", dict(pake={"enter": slow_enter}), "pake enter", ("frpake", "pake cancel friend")),
             ("friend.take", {"invite": inv_live(), "name": A_NAME}, "friend.take", dict(pake={"show": SHOW}, invite={"take": slow_take}), "dir friend invite-take", ("friend", "dir friend invite-cancel taken")))
    for name, args, op, sc, line, (where, end_line) in cases:
        e, c, ok_up = home([], **sc)
        try:
            known(c, 0)
            c2 = e.chan()
            got = {}
            th = threading.Thread(target=lambda: got.update(r=c2.call(op, args)), daemon=True)
            th.start()
            asked = wait_for(lambda: any(x.startswith(line) for x in taken(e, "friend") + taken(e, "frpake")), 5, 0.05)
            cn = c.call("friend.invite.cancel")
            th.join(10)
            r = got.get("r") or {}
            ended = wait_for(lambda: end_line in taken(e, where), 5)
            wait_for(lambda: False, 0.8)   # the run's own events, had it lived
            i = invite(c)
            again = c.call("friend.invite.cancel")
            out.append((name, ok_up and bool(asked) and cn.get("ok") is True and code(r) == "not_available" and why(r) == "cancelled" and bool(ended) and i is None and again.get("ok") is True,
                        f"the node was being asked {bool(asked)}; the cancel {cn.get('ok')}; the op answered {code(r)} {why(r)!r}; the node's run ended ({end_line!r}) {bool(ended)}; no run after it {i is None}"))
            c2.close()
            c.close()
        finally:
            e.close()
    report("FD26", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (143.5, FRD-I13)")


def fd27():
    """143.7 and 144.2: `not found` has its own word; a refusal the other side said is worded as the other side's"""
    out = []
    for word, said, want in (("not found", None, "not_found"), ("too many friends", "other", "full_other"), ("old owner", "other", "old_other"), ("clocks apart", "other", "clock"),
                             ("too many friends", None, "full"), ("old owner", None, "own")):
        ev = dict({"state": "failed", "why": word}, **({"said": said} if said else {}))
        enter = {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.3, ev]]}
        e, c, ok_up = home([], pake={"enter": enter})
        try:
            known(c, 0)
            r = c.call("friend.accept", {"code": CODE, "name": A_NAME})
            end = wait_for(lambda: (invite(c) or {}).get("state") == "failed", 6)
            i = invite(c) or {}
            out.append((f"a code: {word}" + (" (said by the other side)" if said else ""), ok_up and r.get("ok") and bool(end) and i.get("why") == want and word not in json.dumps(i), f"{i.get('why')}"))
            c.close()
        finally:
            e.close()
    for word, said, want in (("too many friends", "other", "full_other"), ("old owner", "other", "old_other"), ("too many friends", None, "full")):
        ev = dict({"state": "failed", "why": word}, **({"said": said} if said else {}))
        take = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.3, {"state": "signing"}], [0.3, ev]]}
        e, c, ok_up = home([], invite={"take": take})
        try:
            known(c, 0)
            r = c.call("friend.take", {"invite": inv_live(), "name": A_NAME})
            end = wait_for(lambda: (invite(c) or {}).get("state") == "failed", 6)
            i = invite(c) or {}
            out.append((f"an invite taken: {word}" + (" (said by the other side)" if said else ""), ok_up and r.get("ok") and bool(end) and i.get("why") == want and word not in json.dumps(i), f"{i.get('why')}"))
            c.close()
        finally:
            e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("FD27", not bad, f"{len(out)} endings: no computer showed the code is `not_found`; the other side's full list and replaced owner key are `full_other` and `old_other`, this side's stay `full` and `own`: "
           f"{bad or 'all as wanted'} (143.7, 144.2)")


TESTS = {"FD1": fd1, "FD2": fd2, "FD3": fd3, "FD4": fd4, "FD5": fd5, "FD6": fd6, "FD7": fd7, "FD8": fd8, "FD9": fd9, "FD10": fd10, "FD11": fd11, "FD12": fd12, "FD13": fd13, "FD14": fd14, "FD15": fd15, "FD16": fd16,
         "FD17": fd17, "FD18": fd18, "FD19": fd19, "FD20": fd20, "FD21": fd21, "FD22": fd22, "FD23": fd23, "FD24": fd24, "FD25": fd25, "FD26": fd26, "FD27": fd27}


# ---- section 163 (round P150): an invite made for one owner key (directory-spec 3b.12a, mt-node v9.8y). Written, not run
def me_key(e):
    """this home's own owner key, read from the record the engine wrote at id.owner.new (3b.1: "DNOK1", then the key)"""
    with open(os.path.join(e.data, "keys", "owner.key.ownrec"), encoding="ascii") as f:
        return f.read().strip()[10:74].lower()


def bound_script(**more):
    """friends.json's "invite" for a node of v9.8y: the default answer of invite-new"""
    return dict({"new": {"events": [[0.1, {"state": "waiting"}]]}}, **more)


def fd28():
    """163.1 (BI-I1, BI-I5): a bound invite is one line to the node, with the key, and no friend's code is asked for;
    the answer and the list say bound with a link and no code; with no key the lines are section 140's"""
    e, c, ok_up = home([], pake={"show": SHOW}, invite=bound_script())
    try:
        known(c, 0)
        r = c.call("friend.invite", {"name": A_NAME, "for": "  " + FA.upper() + " \n"})
        rr = r.get("r") or {}
        i = invite(c) or {}
        lines, pakes = taken(e, "friend"), taken(e, "frpake")
        one = [x for x in lines if x.startswith("dir friend invite-new ")]
        ok1 = (ok_up and r.get("ok") and rr.get("bound") is True and rr.get("keyed") is True and rr.get("code") is None and str(rr.get("link", "")).startswith(LINK)
               and i.get("state") == "showing" and i.get("bound") is True and i.get("code") is None and len(one) == 1 and one[0].endswith(" for " + FA) and one[0].split(" ")[3].startswith("fi-")
               and not [x for x in pakes if x.startswith("pake show")])
        c.call("friend.invite.cancel")
        wait_for(lambda: invite(c) is None, 5)
        r2 = c.call("friend.invite", {"name": B_NAME})
        r3 = None
        i2 = invite(c) or {}
        lines2 = [x for x in taken(e, "friend") if x.startswith("dir friend invite-new ")]
        ok2 = r2.get("ok") and (r2.get("r") or {}).get("code") == CODE and "bound" not in (r2.get("r") or {}) and "bound" not in i2 and len(lines2) == 2 and " for " not in lines2[1] and len(lines2[1].split(" ")) == 4 \
            and len([x for x in taken(e, "frpake") if x.startswith("pake show")]) == 1
        c.call("friend.invite.cancel")
        wait_for(lambda: invite(c) is None, 5)
        r3 = c.call("friend.invite", {"name": B_NAME, "for": "   "})   # an empty key is no key
        ok3 = r3.get("ok") and (r3.get("r") or {}).get("code") == CODE and "bound" not in (r3.get("r") or {})
        report("FD28", bool(ok1 and ok2 and ok3), f"a bound invite: one line with the key {len(one)}, no pake show {not [x for x in pakes if x.startswith('pake show')]}, bound and no code in the answer and the list "
               f"{rr.get('bound')}/{rr.get('code')}/{i.get('bound')}; with no key the lines of section 140 {bool(ok2)}; a key of spaces alone is no key {bool(ok3)} (163.1, BI-I1, BI-I5)")
        c.close()
    finally:
        e.close()


def fd29():
    """163.1, 163.4: the engine refuses a text that is not a key and this owner's own key before the node is asked; the
    node's own two refusals give the same two words"""
    out = []
    e, c, ok_up = home([], pake={"show": SHOW}, invite=bound_script())
    try:
        known(c, 0)
        ME_KEY = me_key(e)
        for name, key_, want in (("63 characters", FA[:-1], "key"), ("a letter that is not hex", FA[:-1] + "g", "key"), ("a space inside", FA[:32] + " " + FA[32:], "key"), ("a number", 5, None),
                                 ("this owner's own", ME_KEY, "ownkey"), ("this owner's own, capitals", ME_KEY.upper(), "ownkey")):
            before = len(taken(e, "friend"))
            r = c.call("friend.invite", {"name": A_NAME, "for": key_})
            asked = [x for x in taken(e, "friend")[before:] if "invite-new" in x]
            if want is None:   # a `for` that is not text is no key: an ordinary invite, section 140's
                out.append((name, r.get("ok") and "bound" not in (r.get("r") or {}), "an ordinary invite"))
                c.call("friend.invite.cancel")
                wait_for(lambda: invite(c) is None, 5)
                continue
            # P157d: test_pair's err() gives the pair (code, why), never the code alone: compared as a pair (written, not run, in P150)
            out.append((name, ok_up and err(r) == ("bad_request", want) and not asked and invite(c) is None, f"{err(r)} {(r.get('err', {}).get('d') or {}).get('why')}; the node asked {len(asked)}"))
        c.close()
    finally:
        e.close()
    # the node's own refusals (a home whose record the node knows and the engine's check missed cannot be staged here: the node's word is scripted)
    for name, answer, want in (("the node: not a key", "err the owner key: 64 hex characters", "key"), ("the node: one's own", "err your own owner key", "ownkey")):
        e, c, ok_up = home([], pake={"show": SHOW}, invite={"new": {"answer": answer, "events": []}})
        try:
            known(c, 0)
            r = c.call("friend.invite", {"name": A_NAME, "for": FA})
            out.append((name, ok_up and err(r) == ("bad_request", want) and invite(c) is None and answer not in json.dumps(r), f"{err(r)} {(r.get('err', {}).get('d') or {}).get('why')}"))   # P157d: err() is a pair
            c.close()
        finally:
            e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("FD29", not bad, f"{len(out)} keys refused or taken: {bad or 'all as wanted'} (163.1, 163.4)")


def fd30():
    """BI-I2: a node before v9.8y is never asked for an ordinary invite in a bound one's place: `old_bound`, no run, no
    code, and one line to the node"""
    e, c, ok_up = home([], pake={"show": SHOW}, invite=bound_script(bound=False))
    try:
        known(c, 0)
        r = c.call("friend.invite", {"name": A_NAME, "for": FA})
        lines = [x for x in taken(e, "friend") if "invite-new" in x]
        pakes = [x for x in taken(e, "frpake") if x.startswith("pake show")]
        why = (r.get("err", {}).get("d") or {}).get("why")
        ok = ok_up and err(r) == ("not_available", "old_bound") and invite(c) is None and len(lines) == 1 and not pakes   # P157d: err() is the pair (code, why)
        r2 = c.call("friend.invite", {"name": A_NAME})   # the same node still makes an ordinary invite
        ok2 = r2.get("ok") and (r2.get("r") or {}).get("keyed") is True and "bound" not in (r2.get("r") or {})
        report("FD30", bool(ok and ok2), f"a node with no bound form: {err(r)} {why}; no run {invite(c) is None if not r2.get('ok') else True}; lines to the node {len(lines)}, a code asked {len(pakes)}; "
               f"an ordinary invite after it {bool(ok2)} (163.4, BI-I2)")
        c.close()
    finally:
        e.close()


def fd31():
    """163.1: the ending `not the invited owner` is `not_invited` on each side, never the node's text; a bound invite
    that ends well brings the friend and its name"""
    out = []
    ev = {"state": "failed", "why": "not the invited owner"}
    e, c, ok_up = home([], pake={"show": SHOW}, invite=bound_script(new={"events": [[0.1, {"state": "waiting"}], [0.3, ev]]}))
    try:
        known(c, 0)
        r = c.call("friend.invite", {"name": A_NAME, "for": FA})
        end = wait_for(lambda: (invite(c) or {}).get("state") == "failed", 6)
        i = invite(c) or {}
        out.append(("the making side", ok_up and r.get("ok") and bool(end) and i.get("why") == "not_invited" and i.get("bound") is True and "invited owner" not in json.dumps(i), f"{i.get('why')}"))
        c.close()
    finally:
        e.close()
    take = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.3, {"state": "signing"}], [0.3, dict(ev, said="other")]]}
    e, c, ok_up = home([], invite={"take": take})
    try:
        known(c, 0)
        r = c.call("friend.take", {"invite": inv_live(), "name": A_NAME})
        end = wait_for(lambda: (invite(c) or {}).get("state") == "failed", 6)
        i = invite(c) or {}
        out.append(("the taking side", ok_up and r.get("ok") and bool(end) and i.get("why") == "not_invited" and "invited owner" not in json.dumps(i), f"{i.get('why')}"))
        c.close()
    finally:
        e.close()
    new = {"events": [[0.1, {"state": "waiting"}], [0.4, {"state": "signing"}], [0.4, {"state": "done", "friend": FC, "_lines": new_friend(FC, C1)}]]}
    e, c, ok_up = home([], pake={"show": SHOW}, invite=bound_script(new=new))
    try:
        known(c, 0)
        r = c.call("friend.invite", {"name": C_NAME, "for": FC})
        end = wait_for(lambda: (invite(c) or {}).get("state") == "done", 8)
        fs = known(c, 1).get("friends", [])
        named = wait_for(lambda: any(x.startswith("dir friend name " + FC) for x in taken(e, "friend")), 5)
        out.append(("a bound invite used by its owner", ok_up and r.get("ok") and bool(end) and len(fs) == 1 and bool(named) and not [x for x in taken(e, "frpake") if x.startswith("pake")], f"friends {len(fs)}, named {bool(named)}"))
        c.close()
    finally:
        e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("FD31", not bad, f"{len(out)} endings of a bound invite: {bad or 'all as wanted'} (163.1, 163.2)")


def fd32():
    """163.1 (BI-I4), 163.4: friend.key answers this owner's key on the computer that approves, and nothing else; a
    joined computer is refused; an invite the node kept is bound when its status line says so, and a pake event of the
    friend's code never moves a bound run (BI-I6)"""
    out = []
    e, c, ok_up = home([], pake={"show": SHOW}, invite=bound_script())
    try:
        known(c, 0)
        ME_KEY = me_key(e)
        r = c.call("friend.key")
        out.append(("the home's own key", len(ME_KEY) == 64 and ok_up and r.get("ok") and r.get("r") == {"key": ME_KEY}, f"{'the key' if (r.get('r') or {}).get('key') == ME_KEY else 'NOT the key'}, fields {sorted(r.get('r') or {})}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = joined([])
    try:
        r = c.call("friend.key")
        out.append(("a joined computer", ok_up and err(r) == ("not_available", "not_home"), f"{err(r)}"))   # P157d: err() is the pair (code, why), not the code
        c.close()
    finally:
        e.close()
    for name, kept_bound in (("an invite the node kept, bound", True), ("an invite the node kept, not bound", False)):
        e, c, ok_up = home([], pake={"show": SHOW}, invite={"kept": 3000, "kept_bound": kept_bound})
        try:
            known(c, 0)
            got = wait_for(lambda: (invite(c) or {}).get("state") == "showing", 8)
            i = invite(c) or {}
            out.append((name, ok_up and bool(got) and i.get("found") is True and (i.get("bound") is True) == kept_bound and i.get("link") is None and i.get("code") is None, f"found {i.get('found')}, bound {i.get('bound')}"))
            c.close()
        finally:
            e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("FD32", not bad, f"{len(out)} cases of the key and of a kept invite: {bad or 'all as wanted'} (163.1, BI-I4)")


def fd33():
    """BI-I3 (FRD-I4): after a bound invite made, refused and ended, the log and the diagnostics file hold no key: not
    the invited person's, not this owner's own"""
    e, c, ok_up = home([], pake={"show": SHOW}, invite=bound_script())
    try:
        known(c, 0)
        ME_KEY = me_key(e)
        c.call("friend.key")
        c.call("friend.invite", {"name": A_NAME, "for": FA})
        c.call("friend.invite.cancel")
        wait_for(lambda: invite(c) is None, 5)
        c.call("friend.invite", {"name": A_NAME, "for": ME_KEY})
        c.call("friend.invite", {"name": A_NAME, "for": FB[:-1]})
        frscript(e, lines=[], pake={"show": SHOW}, invite=bound_script(bound=False))
        c.call("friend.invite", {"name": B_NAME, "for": FB})
        wait_for(lambda: False, 0.6)
        log = e.log()
        d = c.call("diag.make")
        text = log + json.dumps(d, ensure_ascii=False)
        leaks = [n for n, v in (("the invited person's key", FA), ("its first half", FA[:32]), ("the second key", FB[:40]), ("this owner's own key", ME_KEY), ("a name", A_NAME), ("the made invite's text", INV[:40])) if v in text]
        said = "made for one owner key, with no code" in log and "the node refused the invite made for one owner key (old_bound)" in log
        report("FD33", bool(ok_up and not leaks and said), f"the log and the diagnostics file after bound invites made, refused and ended: {leaks or 'no key, no name, no text'}; the log's own lines there {said} (BI-I3, FRD-I4)")
        c.close()
    finally:
        e.close()


TESTS.update({"FD28": fd28, "FD29": fd29, "FD30": fd30, "FD31": fd31, "FD32": fd32, "FD33": fd33})

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
