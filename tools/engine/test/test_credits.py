#!/usr/bin/env python3
"""Credits, the engine's half (docs/program-spec.md 138, round P140): CRD1-CRD15 with test_profile's engine and the
ledger's stand-in source, a JSON file this suite scripts and names by --credits-source (138.3). The network's ledger
is not built (138.1): nothing here is evidence about it. Every key, id and figure is the suite's own; a figure is a
whole number of thousandths of a credit.

    python tools/engine/test/test_credits.py [CRD1 ...]

DN_ENGINE chooses the engine (on Windows the default is dn-engine-p140.exe).
"""
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
if os.name == "nt":
    os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p140.exe"))
sys.path.insert(0, HERE)
import engtest  # noqa: E402
from engtest import report, run, wait_for  # noqa: E402
from histseal_ref import ed_pub  # noqa: E402
import test_devices as TD  # noqa: E402
from test_devices import NEWK, SELF, dev  # noqa: E402
from test_pair import OWNER, err, home_keys, keyfile, new_keys, owner_text, up  # noqa: E402
from test_profile import engine  # noqa: E402

OPS = ["credits.get", "credits.history", "credits.send", "credits.watch"]
DAY = 86400
D0 = 1765238400   # a day's start, UTC


def owner_id(pub):
    """138.2: 18 bytes of a hash of the owner's public key, then 2 check bytes; 40 hex"""
    body = hashlib.sha256(b"DeepNile owner id 1" + pub).digest()[:18]
    return (body + hashlib.sha256(b"DeepNile owner id check" + body).digest()[:2]).hex()


def id_ok(s):
    if len(s) != 40 or s != s.lower():
        return False
    try:
        raw = bytes.fromhex(s)
    except ValueError:
        return False
    return hashlib.sha256(b"DeepNile owner id check" + raw[:18]).digest()[:2] == raw[18:]


def someone(name):
    return owner_id(ed_pub(hashlib.sha256(name.encode()).digest()))


PEER, PEER2, NOBODY = someone("P140 another owner"), someone("P140 a third owner"), someone("P140 an owner the ledger does not know")
JOINED_ID = owner_id(ed_pub(OWNER))   # the owner test_pair's .owner names

BASE = {"reachable": True, "confirmed": 54321, "staked": 5000, "proven": True, "proof_age_s": 3600,
        "confirming": [{"credits": 7000, "until": D0 + 9 * DAY}, {"credits": 12000, "until": D0 + 6 * DAY}],
        "history": [], "unknown": [NOBODY]}

HISTORY = [
    {"t": D0 + 5000, "kind": "sent", "credits": 2500, "state": "confirmed", "peer": PEER},
    # two rows of one day from a source that says too much: a time of day, a count, an exam, a member, a conversation
    {"t": D0 + 3600, "kind": "earned", "credits": 4000, "state": "confirming", "until": D0 + 7 * DAY, "peak": True,
     "count": 37, "at": "14:05", "exams": 3, "member": "m-1", "conv": "c-9", "peer": PEER},
    {"t": D0 + 60, "kind": "earned", "credits": 1000, "state": "confirming", "until": D0 + 7 * DAY},
    {"t": D0 + 120, "kind": "spent", "credits": 1260, "state": "confirmed", "questions": 4},
    {"t": D0 - DAY + 7, "kind": "received", "credits": 1, "state": "confirmed", "peer": "not an id"},
    {"t": D0 - DAY + 5, "kind": "exam", "credits": 10, "state": "confirmed"},
    {"t": D0 - DAY + 4, "kind": "earned", "credits": 0.5, "state": "confirmed"},
    {"t": D0 - 2 * DAY, "kind": "held", "credits": 5000, "state": "confirmed"},
    {"t": D0 - 3 * DAY, "kind": "returned", "credits": 5000, "state": "confirmed"},
    {"t": D0 - 4 * DAY, "kind": "welcome", "credits": 180000, "state": "confirmed", "peak": True},
]


def source(e):
    return os.path.join(e.base, "credits.json")


def script(e, **change):
    """the stand-in ledger's file, written in one move; what the last script held stays unless changed"""
    e.ledger = dict(getattr(e, "ledger", BASE), **change)
    fn = source(e)
    with open(fn + ".w", "w", encoding="utf-8") as f:
        json.dump(e.ledger, f)
    os.replace(fn + ".w", fn)


def asked(e):
    """what the source was asked to send: FILE.sent's lines"""
    fn = source(e) + ".sent"
    if not os.path.exists(fn):
        return []
    with open(fn, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def home(with_source=True, **change):
    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)])
        if with_source:
            script(e, **change)
            e.extra += ["--credits-source", source(e)]
    return up(True, pre)


def joined(**change):
    def pre(e):
        new_keys(e)
        keyfile(e, "device.key.owner", owner_text().encode())
        TD.script(e, lines=[dev(SELF, "Home", "Windows 11", home=1, since=1765000000), dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0, since=1765000200)])
        script(e, **change)
        e.extra += ["--credits-source", source(e)]
    return up(False, pre)


def get(c):
    return c.call("credits.get").get("r") or {}


def hist(c, **a):
    return c.call("credits.history", a or None)


def code(r):
    return (r.get("err") or {}).get("code")


def crd1():
    """absent without a source; present with one; the switch refused without --test"""
    e, c, ok_up = home(with_source=False)
    try:
        c2 = e.chan(hello=False)   # hello's list, read on a connection of its own
        ops = (c2.hello(e.token).get("r") or {}).get("ops") or []
        none = [o for o in OPS if o in ops]
        unknown = [code(c.call(o)) for o in OPS]
        c2.close()
        c.close()
    finally:
        e.close()
    e, c, ok_up2 = home()
    try:
        c2 = e.chan(hello=False)
        ops2 = (c2.hello(e.token).get("r") or {}).get("ops") or []
        c2.close()
        answered = c.call("credits.get").get("ok")
        fn = source(e)
        c.close()
    finally:
        e.close()
    p = subprocess.run([engtest.EXE, "--data", os.path.join(e.base, "never made"), "--credits-source", fn], capture_output=True, timeout=20)
    made = os.path.exists(os.path.join(e.base, "never made"))
    ok = (ok_up and ok_up2 and not none and unknown == ["unknown_op"] * 4 and all(o in ops2 for o in OPS) and answered is True
          and p.returncode == 2 and b"--test only" in p.stderr)
    report("CRD1", ok, f"no source: hello lists {none or 'none of the four'}, each answers {unknown}; with a source hello lists all four {all(o in ops2 for o in OPS)} and "
           f"credits.get answers {answered}; --credits-source without --test: exit {p.returncode}, said {b'--test only' in p.stderr}, no data folder made {not made} (138.1, CRD-I8)")


def crd2():
    """credits.get: each figure, the entries earliest first, their sum, the id, home"""
    e, c, ok_up = home()
    try:
        r = get(c)
        want = {"confirmed": 54321, "confirming": [{"credits": 12000, "until": D0 + 6 * DAY}, {"credits": 7000, "until": D0 + 9 * DAY}], "confirming_total": 19000,
                "staked": 5000, "proven": True, "proof_age_s": 3600, "home": True, "stale": False}
        same = {k: r.get(k) for k in want} == want
        idok = id_ok(r.get("id") or "") and r.get("id") != JOINED_ID
        fresh = isinstance(r.get("as_of"), (int, float)) and abs(r["as_of"] - time.time()) < 30
        whole = all(isinstance(r.get(k), (int, float)) and r[k] == int(r[k]) for k in ("confirmed", "confirming_total", "staked"))
        names = sorted(r) == sorted(list(want) + ["id", "as_of"])
        ok = ok_up and same and idok and fresh and whole and names
        report("CRD2", ok, f"up {ok_up}; the figures and the two entries, the earliest first, their sum 19000 {same}; an id of 40 characters that checks {idok}; as_of now {fresh}; "
               f"whole numbers {whole}; no other field {names} (138.4)")
        c.close()
    finally:
        e.close()


def crd3():
    """not proven: marked, no proof's age"""
    e, c, ok_up = home(proven=False, proof_age_s=77)
    try:
        r = get(c)
        ok = ok_up and r.get("proven") is False and r.get("proof_age_s") is None and r.get("confirmed") == 54321 and r.get("stale") is False
        report("CRD3", ok, f"proven {r.get('proven')}, proof_age_s {r.get('proof_age_s')}, the figure still given {r.get('confirmed')} (P-I30, CRD-I2)")
        c.close()
    finally:
        e.close()


def crd4():
    """stale: with a reading held the last figures and their time; with none, nulls"""
    e, c, ok_up = home()
    try:
        a = get(c)
        script(e, reachable=False, confirmed=1)
        time.sleep(1.2)
        b = get(c)
        held = (b.get("stale") is True and b.get("confirmed") == 54321 and b.get("confirming_total") == 19000 and b.get("as_of") == a.get("as_of")
                and b.get("proof_age_s", 0) >= 3601 and b.get("id") == a.get("id"))
        os.remove(source(e))
        gone = get(c)
        script(e, reachable=True, confirmed=40000)
        back = get(c)
        c.close()
    finally:
        e.close()
    e, c, ok_up2 = home(reachable=False)
    try:
        n = get(c)
        nulls = (n.get("stale") is True and all(n.get(k) is None for k in ("confirmed", "confirming_total", "staked", "proof_age_s", "as_of")) and n.get("confirming") == []
                 and n.get("proven") is False and id_ok(n.get("id") or "") and n.get("home") is True)
        h = hist(c)
        s = c.call("credits.send", {"to": PEER, "credits": 1000})
        ok = (ok_up and ok_up2 and held and gone.get("stale") is True and gone.get("confirmed") == 54321 and back.get("stale") is False and back.get("confirmed") == 40000
              and nulls and err(h) == ("not_available", "ledger") and err(s) == ("not_available", "ledger") and not asked(e))
        report("CRD4", ok, f"the source gone after a reading: the last figures, stale, the same as_of, the proof older {held}; its file gone the same {gone.get('stale')}; back: fresh {back.get('confirmed')}; "
               f"never reached: nulls with the id and home {nulls}; the history {err(h)}, a send {err(s)}, the source asked nothing {not asked(e)} (138.4, 138.6)")
        c.close()
    finally:
        e.close()


def crd5():
    """credits.history: the order, a row rebuilt from its seven names, a day's total, the peer's rule"""
    e, c, ok_up = home(history=HISTORY)
    try:
        r = hist(c).get("r") or {}
        it = r.get("items") or []
        want = [
            {"t": D0 + 5000, "kind": "sent", "credits": 2500, "state": "confirmed", "peer": PEER},
            {"t": D0, "kind": "earned", "credits": 5000, "state": "confirming", "until": D0 + 7 * DAY, "peak": True},
            {"t": D0, "kind": "spent", "credits": 1260, "state": "confirmed"},
            {"t": D0 - DAY + 7, "kind": "received", "credits": 1, "state": "confirmed"},
            {"t": D0 - 2 * DAY, "kind": "held", "credits": 5000, "state": "confirmed"},
            {"t": D0 - 3 * DAY, "kind": "returned", "credits": 5000, "state": "confirmed"},
            {"t": D0 - 4 * DAY, "kind": "welcome", "credits": 180000, "state": "confirmed"},
        ]
        text = json.dumps(r)
        said = [w for w in ("count", "14:05", "exams", "member", "m-1", "conv", "c-9", "questions", "exam") if w in text]
        log = e.log()
        ok = ok_up and it == want and r.get("more") is False and r.get("next") is None and not said and "row(s) of the history skipped" in log
        report("CRD5", ok, f"seven rows of ten, newest first, each of its seven names alone {it == want}: the day's two earned rows one total at the day's start, the peer on the sent row and none on a "
               f"received row whose id does not check, a row of another kind and a figure of half a thousandth skipped; what the source said beyond them reaches no answer {said or 'nothing'}; "
               f"more {r.get('more')}; the skipped rows counted in the log {'row(s) of the history skipped' in log} (P-I31, CRD-I3)")
        c.close()
    finally:
        e.close()


def crd6():
    """limit and before: 20 by default, 50 at most, the pages meet, a mark of another form refused"""
    rows = [{"t": D0 - i * DAY - 9, "kind": "sent" if i % 2 else "received", "credits": 1000 + i, "state": "confirmed", "peer": PEER} for i in range(120)]
    e, c, ok_up = home(history=rows)
    try:
        a = hist(c).get("r") or {}
        big = hist(c, limit=500).get("r") or {}
        seen, nxt, pages, more = [], None, 0, True
        while more and pages < 20:
            r = (hist(c, limit=50, before=nxt) if nxt is not None else hist(c, limit=50)).get("r") or {}
            seen += [x["credits"] for x in r.get("items") or []]
            more, nxt, pages = r.get("more"), r.get("next"), pages + 1
        bad = [err(hist(c, limit=0)), err(hist(c, limit=2.5)), err(hist(c, limit="20")), err(hist(c, before=-1)), err(hist(c, before="x")), err(hist(c, before=1.5))]
        ok = (ok_up and len(a.get("items") or []) == 20 and a.get("more") is True and isinstance(a.get("next"), (int, float)) and len(big.get("items") or []) == 50
              and seen == [1000 + i for i in range(120)] and pages == 3 and more is False
              and bad == [("bad_request", "limit")] * 3 + [("bad_request", "before")] * 3)
        report("CRD6", ok, f"20 rows by default {len(a.get('items') or [])} with more {a.get('more')}; a limit of 500 gives {len(big.get('items') or [])}; 120 rows in {pages} asks of 50, none twice or lost "
               f"{seen == [1000 + i for i in range(120)]}, more false at the end {more is False}; a limit or a mark of another form {bad} (138.4)")
        c.close()
    finally:
        e.close()


def crd7():
    """the draft, then the draft sent"""
    e, c, ok_up = home(history=HISTORY[:1])
    try:
        w = c.call("credits.watch")
        d = c.call("credits.send", {"to": PEER2, "credits": 12345}).get("r") or {}
        shape = (sorted(d) == ["credits", "draft", "left", "life_s", "to"] and d.get("to") == PEER2 and d.get("credits") == 12345 and d.get("left") == 41976
                 and len(d.get("draft") or "") == 16 and abs(d.get("life_s", 0) - 300 * e.scale) < 0.01)
        nothing = not asked(e) and get(c).get("confirmed") == 54321
        s = c.call("credits.send", {"draft": d.get("draft")}).get("r") or {}
        item = s.get("item") or {}
        sent = s.get("sent") is True and {k: item.get(k) for k in ("kind", "credits", "state", "peer")} == {"kind": "sent", "credits": 12345, "state": "confirmed", "peer": PEER2} and abs(item.get("t", 0) - time.time()) < 30
        ev = c.wait_event(lambda m: m.get("ev") == "credits", 3)
        after = get(c)
        first = ((hist(c).get("r") or {}).get("items") or [{}])[0]
        ok = (ok_up and w.get("ok") and shape and nothing and sent and asked(e) == [{"to": PEER2, "credits": 12345}] and bool(ev) and ev.get("d") == {"what": "changed"}
              and after.get("confirmed") == 41976 and first == item)
        report("CRD7", ok, f"the draft's five fields, left 41976, a life of 300 s on the test's clock {shape}; nothing at the source and the figure unmoved before Send {nothing}; sent: the row {sent}, the source's one "
               f"line {asked(e) == [{'to': PEER2, 'credits': 12345}]}, the event {ev.get('d') if ev else None}, the confirmed figure {after.get('confirmed')}, the history's first row the same row {first == item} (CRD-I4)")
        c.close()
    finally:
        e.close()


def crd8():
    """a draft is one use, and only the last one lives"""
    e, c, ok_up = home()
    try:
        a = c.call("credits.send", {"to": PEER, "credits": 1000}).get("r") or {}
        b = c.call("credits.send", {"to": PEER2, "credits": 2000}).get("r") or {}
        old = err(c.call("credits.send", {"draft": a.get("draft")}))
        none = err(c.call("credits.send", {"draft": "0" * 16}))
        form = err(c.call("credits.send", {"draft": 7}))
        after_old = list(asked(e))
        one = c.call("credits.send", {"draft": b.get("draft")}).get("ok")
        twice = err(c.call("credits.send", {"draft": b.get("draft")}))
        ok = (ok_up and a.get("draft") != b.get("draft") and old == ("not_found", "draft") and none == ("not_found", "draft") and form == ("not_found", "draft") and not after_old
              and one is True and twice == ("not_found", "draft") and asked(e) == [{"to": PEER2, "credits": 2000}])
        report("CRD8", ok, f"a second draft ends the first {old}; a name no draft has {none}, a name that is not a text {form}; none of them reached the source {not after_old}; the last one sent {one}, "
               f"sent again {twice}; the source was asked once {len(asked(e))} (CRD-I10)")
        c.close()
    finally:
        e.close()


def crd9():
    """a draft dies after its life"""
    e, c, ok_up = home()
    try:
        d = c.call("credits.send", {"to": PEER, "credits": 1000}).get("r") or {}
        time.sleep(d.get("life_s", 3) + 0.7)
        late = err(c.call("credits.send", {"draft": d.get("draft")}))
        said = wait_for(lambda: "a draft ran out unsent" in e.log(), 3)
        ok = ok_up and late == ("not_found", "draft") and not asked(e) and bool(said) and get(c).get("confirmed") == 54321
        report("CRD9", ok, f"a draft sent {d.get('life_s')} s and more after it was made: {late}; the source asked nothing {not asked(e)}; the log says it ran out {bool(said)}, with no id and no figure (CRD-I10)")
        c.close()
    finally:
        e.close()


def crd10():
    """each refusal of the first step; the source is asked to send nothing by any of them"""
    e, c, ok_up = home()
    try:
        mine = get(c).get("id")
        wrong = PEER[:-1] + ("0" if PEER[-1] != "0" else "1")
        swapped = PEER[:10] + PEER[11] + PEER[10] + PEER[12:]
        cases = [("one character changed", {"to": wrong, "credits": 1000}, ("bad_request", "id")),
                 ("capitals", {"to": PEER.upper(), "credits": 1000}, ("bad_request", "id")),
                 ("39 characters", {"to": PEER[:39], "credits": 1000}, ("bad_request", "id")),
                 ("a space inside", {"to": PEER[:20] + " " + PEER[20:], "credits": 1000}, ("bad_request", "id")),
                 ("no id", {"credits": 1000}, ("bad_request", "id")),
                 ("an id that is a number", {"to": 12, "credits": 1000}, ("bad_request", "id")),
                 ("this owner's own id", {"to": mine, "credits": 1000}, ("bad_request", "own")),
                 ("zero", {"to": PEER, "credits": 0}, ("bad_request", "amount")),
                 ("below zero", {"to": PEER, "credits": -1000}, ("bad_request", "amount")),
                 ("half a thousandth", {"to": PEER, "credits": 0.5}, ("bad_request", "amount")),
                 ("a text", {"to": PEER, "credits": "1000"}, ("bad_request", "amount")),
                 ("no amount", {"to": PEER}, ("bad_request", "amount")),
                 ("one more than the confirmed credits", {"to": PEER, "credits": 54322}, ("no_credits", "over")),
                 ("the confirmed and the confirming together", {"to": PEER, "credits": 54321 + 19000}, ("no_credits", "over")),
                 ("an id the ledger does not know", {"to": NOBODY, "credits": 1000}, ("not_found", "to"))]
        if swapped != PEER:
            cases.append(("two characters swapped", {"to": swapped, "credits": 1000}, ("bad_request", "id")))
        got = [(n, err(c.call("credits.send", a)), w) for n, a, w in cases]
        bad = [f"{n}: {g}" for n, g, w in got if g != w]
        over = (c.call("credits.send", {"to": PEER, "credits": 54322}).get("err") or {}).get("d") or {}
        all_of_it = c.call("credits.send", {"to": PEER, "credits": 54321}).get("r") or {}
        ok = ok_up and id_ok(mine or "") and not bad and over.get("confirmed") == 54321 and all_of_it.get("left") == 0 and not asked(e)
        report("CRD10", ok, f"{len(cases)} refusals, each by its answer {bad or 'all'}; over says the confirmed figure {over.get('confirmed')}; exactly all of it is taken, left {all_of_it.get('left')}; "
               f"the source was asked to send nothing {not asked(e)} (138.4, CRD-I11)")
        c.close()
    finally:
        e.close()


def crd11():
    """the source refusing at the second step: the draft spent, nothing sent"""
    e, c, ok_up = home()
    try:
        out = []
        for forced, want in (("ledger", ("not_available", "ledger")), ("over", ("no_credits", "over"))):
            script(e, send="ok")
            d = c.call("credits.send", {"to": PEER, "credits": 1000}).get("r") or {}
            script(e, send=forced)
            first = err(c.call("credits.send", {"draft": d.get("draft")}))
            script(e, send="ok")
            again = err(c.call("credits.send", {"draft": d.get("draft")}))
            out.append((forced, first == want and again == ("not_found", "draft"), first, again))
        d = c.call("credits.send", {"to": PEER, "credits": 1000}).get("r") or {}
        script(e, unknown=[NOBODY, PEER])
        gone = err(c.call("credits.send", {"draft": d.get("draft")}))
        d2 = c.call("credits.send", {"to": PEER2, "credits": 1000}).get("r") or {}
        script(e, reachable=False)
        down = err(c.call("credits.send", {"draft": d2.get("draft")}))
        ok = ok_up and all(x[1] for x in out) and gone == ("not_found", "to") and down == ("not_available", "ledger") and not asked(e)
        report("CRD11", ok, f"the source's refusal at Send, then the same draft again: {[(x[0], x[2], x[3]) for x in out]}; the id unknown by then {gone}; the source gone by then {down}; "
               f"nothing was sent {not asked(e)} (138.6)")
        c.close()
    finally:
        e.close()


def crd12():
    """a joined computer: the figures and the owner's id; it never drafts and never sends"""
    e, c, ok_up = joined()
    try:
        r = get(c)
        first = err(c.call("credits.send", {"to": PEER, "credits": 1000}))
        bad = err(c.call("credits.send", {"to": "x", "credits": 0}))
        second = err(c.call("credits.send", {"draft": "0" * 16}))
        h = hist(c).get("ok")
        ok = (ok_up and r.get("home") is False and r.get("id") == JOINED_ID and r.get("confirmed") == 54321 and first == ("not_available", "not_home")
              and bad == ("not_available", "not_home") and second == ("not_available", "not_home") and h is True and not asked(e))
        report("CRD12", ok, f"home {r.get('home')}; the id is its owner's {r.get('id') == JOINED_ID}; the figures read {r.get('confirmed')}; a send {first}, one of a bad form the same {bad}, a draft's name {second}; "
               f"the history answers {h}; the source asked nothing {not asked(e)} (CRD-I5)")
        c.close()
    finally:
        e.close()


def crd13():
    """credits.watch: a change gives the event with `what` alone; none after unwatch"""
    e, c, ok_up = home()
    try:
        w = c.call("credits.watch")
        sub = c.next_id
        quiet = c.wait_event(lambda m: m.get("ev") == "credits", 1.0)
        script(e, confirmed=60000)
        ev = c.wait_event(lambda m: m.get("ev") == "credits", 3)
        script(e, reachable=False)
        ev2 = c.wait_event(lambda m: m.get("ev") == "credits", 3)
        un = c.call("unwatch", {"sub": sub})
        script(e, reachable=True, confirmed=70000)
        after = c.wait_event(lambda m: m.get("ev") == "credits", 1.5)
        ok = (ok_up and w.get("ok") and (w.get("r") == {}) and quiet is None and bool(ev) and ev.get("d") == {"what": "changed"} and ev.get("sub") == sub
              and bool(ev2) and ev2.get("d") == {"what": "changed"} and un.get("ok") and after is None)
        report("CRD13", ok, f"no event while nothing changes {quiet is None}; the file changed: {ev.get('d') if ev else None} on the watch's own number {bool(ev) and ev.get('sub') == sub}; "
               f"the source gone: {ev2.get('d') if ev2 else None}; after unwatch none {after is None} (CRD-I12)")
        c.close()
    finally:
        e.close()


def crd14():
    """before the terms are agreed, and with no owner: not_ready"""
    e, _ = engine("normal", start=False)
    try:
        home_keys(e)
        script(e)
        e.extra += ["--credits-source", source(e)]
        e.start()
        c = e.chan()
        before = [code(c.call(o)) for o in OPS]
        c.close()
    finally:
        e.close()

    def pre(x):
        new_keys(x)
        script(x)
        x.extra += ["--credits-source", source(x)]
    e, c, ok_up = up(False, pre)
    try:
        r = [c.call(o) for o in OPS]
        none = [(code(x), ((x.get("err") or {}).get("d") or {}).get("for")) for x in r]
        ok = ok_up and before == ["not_ready"] * 4 and none == [("not_ready", "id.owner.new")] * 4 and not asked(e)
        report("CRD14", ok, f"before the terms: {before}; agreed, with no owner on this computer: {none} (138.4)")
        c.close()
    finally:
        e.close()


def crd15():
    """the log and the diagnostics file hold no id and no amount"""
    e, c, ok_up = home(history=HISTORY)
    try:
        mine = get(c).get("id") or "-"
        hist(c)
        c.call("credits.send", {"to": NOBODY, "credits": 31337})
        c.call("credits.send", {"to": PEER[:-1] + "x", "credits": 27182})
        c.call("credits.send", {"to": PEER, "credits": 99999999})
        d = c.call("credits.send", {"to": PEER2, "credits": 14142}).get("r") or {}
        c.call("credits.send", {"draft": d.get("draft")})
        d2 = c.call("credits.send", {"to": PEER, "credits": 16180}).get("r") or {}
        time.sleep(d2.get("life_s", 3) + 0.7)
        c.call("credits.send", {"draft": d2.get("draft")})
        wait_for(lambda: False, 0.4)
        log = e.log()
        diag = c.call("diag.make")
        text = log + json.dumps(diag, ensure_ascii=False)
        leaks = [n for n, v in (("this owner's id", mine), ("a receiver's id", PEER), ("a receiver's id", PEER2), ("an unknown id", NOBODY), ("an id's first 16", PEER2[:16]),
                                ("a draft's name", d.get("draft") or "-"), ("a draft's name", d2.get("draft") or "-"),
                                ("an amount", "31337"), ("an amount", "27182"), ("an amount", "99999999"), ("an amount", "14142"), ("an amount", "16180"),
                                ("the confirmed figure", "54321"), ("a figure left", str(54321 - 14142)), ("the source's path", "credits.json")) if v in text]
        lines = [x for x in log.splitlines() if "CREDITS" in x]
        ok = ok_up and not leaks and len(lines) >= 6 and asked(e) == [{"to": PEER2, "credits": 14142}]
        report("CRD15", ok, f"after a history, three refusals, a send and a draft that ran out: the log and the diagnostics file hold {leaks or 'no id, no amount, no draft name'}; "
               f"the log's own {len(lines)} CREDITS lines say what happened in fixed words (CRD-I6, CRD-I7)")
        c.close()
    finally:
        e.close()


TESTS = {"CRD1": crd1, "CRD2": crd2, "CRD3": crd3, "CRD4": crd4, "CRD5": crd5, "CRD6": crd6, "CRD7": crd7, "CRD8": crd8, "CRD9": crd9, "CRD10": crd10,
         "CRD11": crd11, "CRD12": crd12, "CRD13": crd13, "CRD14": crd14, "CRD15": crd15}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
