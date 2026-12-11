#!/usr/bin/env python3
"""Credits, the engine's half (docs/program-spec.md 138, round P140; 138.11, round P144: CRD16-CRD25 with the node as
the source, fake_node.py's `dir pay` scripted by MARKDIR/pay.json): CRD1-CRD15 with test_profile's engine and the
ledger's stand-in source, a JSON file this suite scripts and names by --credits-source (138.3). The network's ledger
is not built (138.1): nothing here is evidence about it. Every key, id and figure is the suite's own; a figure is a
whole number of thousandths of a credit.

    python tools/engine/test/test_credits.py [CRD1 ...]

DN_ENGINE chooses the engine (on Windows the default is dn-engine-p144.exe).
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
    os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p144.exe"))
sys.path.insert(0, HERE)
import engtest  # noqa: E402
from engtest import report, run, wait_for  # noqa: E402
from histseal_ref import ed_pub  # noqa: E402
import test_devices as TD  # noqa: E402
from test_devices import NEWK, SELF, dev  # noqa: E402
from test_pair import OWNER, err, home_keys, keyfile, new_keys, owner_text, up  # noqa: E402
from test_profile import engine  # noqa: E402

OPS = ["credits.get", "credits.history", "credits.send", "credits.watch"]
OPS5 = OPS + ["credits.link"]   # section 142 (P145): listed and answered with the four, absent with them (AL-I7)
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
        names = sorted(r) == sorted(list(want) + ["id", "as_of", "link", "withheld", "hold", "penalties"])   # link: 142.2; the last three: section 148 (P146)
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


# ---------------------------------------------------------------- 138.11 (round P144): the node as the source
def pay_addr(name):
    """an address by fake_node.py's OWN rule (pay_addr_ok), never the real check of economy-protocol-spec 14.1: 18 bytes,
    then the first 2 bytes of BLAKE2b-256 over a fixed text of the fake and those 18"""
    body = hashlib.sha256(name.encode()).digest()[:18]
    return (body + hashlib.blake2b(b"fake pay address check" + body, digest_size=32).digest()[:2]).hex()


A_ME, A_PEER, A_PEER2 = pay_addr("P144 this owner"), pay_addr("P144 another owner"), pay_addr("P144 a third owner")
A_BAD = A_PEER[:-1] + ("0" if A_PEER[-1] != "0" else "1")   # one character wrong: its check fails
TID = "7" * 64
PAY = {"home": 1, "registered": 1, "address": A_ME, "credits": 54321999, "confirming": 7000000, "held": 5000000, "debt": 0, "withheld": 0,
       "sendable": 47321999, "hold": "none", "epoch": 7, "proven_ago": 120, "asked_ago": 300, "path": "forwarder", "sends": [],
       "history": [{"kind": "lab", "time": D0 - 3 * DAY, "amount": 60000000}, {"kind": "received", "time": D0 - 2 * DAY, "amount": 1500000, "other": A_PEER, "id": "1" * 64},
                   {"kind": "sent", "time": D0 - DAY, "amount": 7178001, "other": A_PEER2, "id": "2" * 64}]}


def pay_script(e, **change):
    """MARKDIR/pay.json for fake_node.py's `dir pay`, written in one move"""
    e.pay = dict(getattr(e, "pay", PAY), **change)
    fn = os.path.join(e.marks, "pay.json")
    with open(fn + ".w", "w", encoding="utf-8") as f:
        json.dump(e.pay, f)
    os.replace(fn + ".w", fn)


def pay_now(e):
    with open(os.path.join(e.marks, "pay.json"), encoding="utf-8") as f:
        return json.load(f)


def pay_line_is(x, what):
    """P157a: a line of that word, matched as a whole word: `dir pay send` is not `dir pay sends` (the reading's own
    line since P144, 138.11), which a bare prefix took as a send in CRD18, CRD19, CRD20, CRD23, CRD24, CRD28"""
    return what is None or x == "dir pay " + what or x.startswith("dir pay " + what + " ")


def pay_lines(e, what=None):
    """the `dir pay` lines the node was given, in order"""
    import glob
    out = []
    for fn in sorted(glob.glob(os.path.join(e.marks, "node-pay-*.txt"))):
        with open(fn, encoding="utf-8") as f:
            out += [json.loads(x)["line"] for x in f if x.strip()]
    return [x for x in out if pay_line_is(x, what)]


def pay_said(e, what=None):
    """the first line of each answer the node gave to a `dir pay` line, in order (fake_node.py's `said`)"""
    import glob
    out = []
    for fn in sorted(glob.glob(os.path.join(e.marks, "node-pay-*.txt"))):
        with open(fn, encoding="utf-8") as f:
            out += [(json.loads(x)["line"], json.loads(x).get("said", "")) for x in f if x.strip()]
    return [s for ln, s in out if pay_line_is(ln, what)]


def node_home(script_it=True, **change):
    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)])
        if script_it:
            pay_script(e, **change)
    return up(True, pre)


def node_joined(**change):
    def pre(e):
        new_keys(e)
        keyfile(e, "device.key.owner", owner_text().encode())
        TD.script(e, lines=[dev(SELF, "Home", "Windows 11", home=1, since=1765000000), dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0, since=1765000200)])
        pay_script(e, **dict({"home": 0}, **change))
    return up(False, pre)


def there(c, timeout=10):
    """the four ops answered: the node said it has a path (asked 5 s after its start at most, on the test's clock)"""
    return bool(wait_for(lambda: c.call("credits.get").get("ok"), timeout))


def read(c, pred, timeout=10):
    out = {}

    def ok():
        out.clear()
        out.update(get(c))
        return pred(out)
    wait_for(ok, timeout)
    return dict(out)


def page(c, timeout=10, **a):
    """credits.history until it is no longer pending"""
    out = {}

    def ok():
        r = hist(c, **a)
        out.clear()
        out.update(r)
        return not r.get("ok") or not (r.get("r") or {}).get("pending")
    wait_for(ok, timeout, 0.2)
    return dict(out)


def crd16():
    """no pay path, a build without it, an older node: no op; a PAY line: the ops, and the state's word"""
    out = []
    for name, kw in (("no signers file", None), ("not in this build", {"build": False}), ("a node before v9.8s", {"old": True})):
        e, c, ok_up = node_home(script_it=kw is not None, **(kw or {}))
        try:
            wait_for(lambda: pay_lines(e, "status"), 10)
            wait_for(lambda: False, 0.5)
            unknown = [code(c.call(o)) for o in OPS]
            st = (c.call("state.get").get("r") or {}).get("credits")
            out.append((name, ok_up and unknown == ["unknown_op"] * 4 and st is False, f"each op {unknown}, the state's credits {st}"))
            c.close()
        finally:
            e.close()
    e, c, ok_up = node_home()
    try:
        c.call("state.watch")
        on = there(c)
        st = (c.call("state.get").get("r") or {}).get("credits")
        said = [m for m in c.events if m.get("ev") == "state.changed" and (m.get("d") or {}).get("credits") is True]
        c2 = e.chan(hello=False)
        ops = (c2.hello(e.token).get("r") or {}).get("ops") or []
        c2.close()
        out.append(("a PAY line", ok_up and on and st is True and all(o in ops for o in OPS5), f"credits.get answers {on}; the state's credits {st}; told as a change {bool(said)}; hello lists the five {all(o in ops for o in OPS5)}"))
        pay_script(e, owner=False)
        out.append(("this computer has no owner (the node's word): a source, no reading yet changes nothing", c.call("credits.get").get("ok") is True, "credits.get still answers"))
        c.close()
    finally:
        e.close()
    report("CRD16", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (138.11, CRD-I8)")


def crd17():
    """each field of credits.get from the PAY line: millionths to thousandths, down"""
    e, c, ok_up = node_home()
    try:
        there(c)
        r = read(c, lambda x: x.get("confirmed") is not None)
        want = {"confirmed": 47321, "confirming": [], "confirming_total": 7000, "staked": 5000, "proven": True, "id": A_ME, "home": True, "stale": False,
                "registered": True, "hold": "none", "can_send": 47321, "sending": 0}
        got = {k: r.get(k) for k in want}
        age = r.get("proof_age_s")
        pay_script(e, registered=0, credits=0, confirming=0, held=0, sendable=0, address="-")
        c.call("credits.watch")
        r2 = read(c, lambda x: x.get("registered") is False, 15)
        ok = ok_up and got == want and isinstance(age, (int, float)) and 100 <= age <= 400 and abs(r.get("as_of", 0) - (time.time() - 120)) < 60 and r2.get("registered") is False and r2.get("id") is None and r2.get("proven") is False
        report("CRD17", ok, f"the fields {got == want} ({ {k: v for k, v in got.items() if want[k] != v} or 'each as the table'}); 54321999 less 7000000 is 47321 thousandths, 999 millionths dropped; the proof's age {age}; "
               f"not listed yet: registered {r2.get('registered')}, no address {r2.get('id') is None}, not proven {r2.get('proven') is False} (CRD-I16)")
        c.close()
    finally:
        e.close()


def crd18():
    """a hold of each kind: said in credits.get, a draft refused, nothing asked of the node"""
    out = []
    for hold in ("held", "move"):
        e, c, ok_up = node_home(hold=hold, withheld=2000000 if hold == "held" else 0)
        try:
            there(c)
            r = read(c, lambda x: x.get("hold") == hold)
            d = c.call("credits.send", {"to": A_PEER, "credits": 1000})
            why = ((d.get("err") or {}).get("d") or {}).get("why")
            sent = pay_lines(e, "send")
            out.append((hold, ok_up and r.get("hold") == hold and r.get("can_send") == 0 and (r.get("confirmed") or 0) > 0 and code(d) == "not_available" and why == hold and not sent,
                        f"hold {r.get('hold')!r}, can_send {r.get('can_send')}, the figure still shown {r.get('confirmed')}; a draft: {code(d)} {why!r}; send lines to the node {len(sent)}"))
            c.close()
        finally:
            e.close()
    report("CRD18", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (CRD-I15; the owner's decision of 9 Dec 2026)")


def crd19():
    """the draft: the node checks the address by its own line before any draft (143.1, P145); an older node by the send
    line with an amount of 0 (138.11's named shortcut); nothing else reaches the node"""
    out = []
    why = lambda r: ((r.get("err") or {}).get("d") or {}).get("why")   # noqa: E731
    for name, kw in (("a node with `dir pay check`", {}), ("a node before it (its usage line)", {"check": "old"})):
        old = bool(kw)
        e, c, ok_up = node_home(**kw)
        try:
            there(c)
            read(c, lambda x: x.get("can_send") == 47321)
            bad = c.call("credits.send", {"to": A_BAD, "credits": 1000})
            own = c.call("credits.send", {"to": A_ME, "credits": 1000})
            form = c.call("credits.send", {"to": A_PEER[:39], "credits": 1000})
            over = c.call("credits.send", {"to": A_PEER, "credits": 47322})
            asked0 = pay_lines(e, "check") + pay_lines(e, "send")
            d = c.call("credits.send", {"to": A_PEER, "credits": 12345}).get("r") or {}
            checks, sends = pay_lines(e, "check"), pay_lines(e, "send")
            shape = sorted(d) == ["credits", "draft", "left", "life_s", "to"] and d.get("to") == A_PEER and d.get("credits") == 12345 and d.get("left") == 47321 - 12345
            want0 = [f"dir pay check {A_BAD}"] + ([f"dir pay send {A_BAD} 0"] if old else [])
            want_checks = [f"dir pay check {A_BAD}", f"dir pay check {A_PEER}"]
            want_sends = [f"dir pay send {A_BAD} 0", f"dir pay send {A_PEER} 0"] if old else []
            ok = (ok_up and code(bad) == "bad_request" and why(bad) == "id" and code(own) == "bad_request" and why(own) == "own" and why(form) == "id" and code(over) == "no_credits"
                  and ((over.get("err") or {}).get("d") or {}).get("confirmed") == 47321 and asked0 == want0 and shape and checks == want_checks and sends == want_sends and not pay_now(e).get("sends"))
            out.append((name, ok, f"one character wrong: {code(bad)} {why(bad)!r} before any draft; one's own {why(own)!r}, 39 characters {why(form)!r} and more than can be sent {code(over)} without asking the node "
                        f"{asked0 == want0}; the draft's fields and left {shape}; the node's check lines as expected {checks == want_checks}; its send lines {sends} (expected {want_sends}); "
                        f"it holds no transfer {not pay_now(e).get('sends')}"))
            c.close()
        finally:
            e.close()
    report("CRD19", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (CRD-I14; 143.1)")


def crd20():
    """the press: one send line in millionths, on its way, the row at the top, what can be sent fell"""
    e, c, ok_up = node_home()
    try:
        there(c)
        c.call("credits.watch")
        read(c, lambda x: x.get("can_send") == 47321)
        d = c.call("credits.send", {"to": A_PEER, "credits": 12345}).get("r") or {}
        s = c.call("credits.send", {"draft": d.get("draft")}).get("r") or {}
        item = s.get("item") or {}
        again = c.call("credits.send", {"draft": d.get("draft")})
        r = read(c, lambda x: x.get("sending") == 12345, 15)
        first = ((page(c).get("r") or {}).get("items") or [{}])[0]
        lines = pay_lines(e, "send")
        ok = (ok_up and s.get("sent") is True and s.get("state") == "waiting" and {k: item.get(k) for k in ("kind", "credits", "state", "peer")} == {"kind": "sent", "credits": 12345, "state": "waiting", "peer": A_PEER}
              and lines == [f"dir pay send {A_PEER} 12345000"] and pay_lines(e, "check") == [f"dir pay check {A_PEER}"] and code(again) == "not_found" and r.get("sending") == 12345 and r.get("can_send") == 47321 - 12345
              and r.get("confirmed") == 47321 and {k: first.get(k) for k in ("kind", "credits", "state", "peer")} == {"kind": "sent", "credits": 12345, "state": "waiting", "peer": A_PEER})
        report("CRD20", ok, f"sent {s.get('sent')}, state {s.get('state')!r}; the node's lines {lines}; the draft a second time {code(again)}; on their way {r.get('sending')}, can be sent {r.get('can_send')}, "
               f"the confirmed figure unmoved {r.get('confirmed')}; the history's first row {first} (CRD-I13, CRD-I16, CRD-I17)")
        c.close()
    finally:
        e.close()


def crd21():
    """a transfer's fates: the node's events, each refusal's word, applied replaced by the ledger's own entry"""
    out = []
    # P157a: the fate's steps are real seconds (fake_node.py), not the test's clock: 0.3 s of `waiting` was over before
    # the first page came on Windows (the history's first page is pending for the node's page_delay and an event), so
    # the top row was first seen `registered`. 1.5 s and 1.0 s leave each state long enough to be read
    e, c, ok_up = node_home(fate=[[1.5, "registered", 0], [1.0, "applied", 0]])
    try:
        there(c)
        c.call("credits.watch")
        read(c, lambda x: x.get("can_send") == 47321)
        d = c.call("credits.send", {"to": A_PEER, "credits": 2000}).get("r") or {}
        c.call("credits.send", {"draft": d.get("draft")})
        seen = []

        def top():
            it = ((page(c, 3).get("r") or {}).get("items") or [{}])[0]
            if it.get("state") not in seen:
                seen.append(it.get("state"))
            return it.get("state") == "confirmed" and it.get("credits") == 2000
        done = wait_for(top, 20, 0.1)
        r = read(c, lambda x: x.get("sending") == 0 and x.get("confirmed") == 45321, 10)
        out.append(("waiting, registered, applied", ok_up and bool(done) and "waiting" in seen and r.get("confirmed") == 45321,
                    f"the top row's states in order {seen}; then the ledger's own entry; the confirmed figure {r.get('confirmed')}"))
        c.close()
    finally:
        e.close()
    words = {1: "form", 2: "form", 3: "id", 4: "key", 5: "clock", 6: "late", 7: "replaced", 8: "repeat", 9: "to", 10: "own", 11: "over", 12: "full", 13: "move", 14: "held", 99: "other"}
    sends = [{"id": "%064x" % n, "to": A_PEER, "amount": 1000000 + n, "time": int(time.time()) - 60 * n, "state": "refused", "code": n} for n in words]
    sends += [{"id": "a" * 64, "to": A_PEER, "amount": 3000000, "time": int(time.time()) - 5, "state": "dead", "code": 0},
              {"id": "b" * 64, "to": A_PEER, "amount": 4000000, "time": int(time.time()) - 4, "state": "dropped", "code": 0},
              {"id": "c" * 64, "to": A_PEER, "amount": 5000000, "time": int(time.time()) - 9 * DAY, "state": "dead", "code": 0},
              {"id": "d" * 64, "to": A_PEER, "amount": 6000000, "time": int(time.time()) - 3, "state": "applied", "code": 0}]
    e, c, ok_up = node_home(sends=sends, history=[])
    try:
        there(c)
        read(c, lambda x: x.get("confirmed") is not None)
        items = (page(c, limit=50).get("r") or {}).get("items") or []
        got = {it.get("credits"): it.get("why") for it in items if it.get("state") == "failed"}
        byn = sorted(it.get("why") for it in items if it.get("state") == "failed" and it.get("credits") == 1000)   # 1000000 + n millionths: 1000 thousandths each
        out.append(("each number's word, dead, dropped; a failed row past 7 days and an applied one have no row",
                    ok_up and byn == sorted(words.values()) and got.get(3000) == "dead" and got.get(4000) == "dropped" and 5000 not in got and not [it for it in items if it.get("credits") == 6000],
                    f"the words {byn}; dead {got.get(3000)!r}, dropped {got.get(4000)!r}; the old one shown {5000 in got}; the applied one shown {bool([it for it in items if it.get('credits') == 6000])}"))
        r = get(c)
        out.append(("failed transfers hold nothing back", r.get("sending") == 0 and r.get("can_send") == 47321, f"on their way {r.get('sending')}, can be sent {r.get('can_send')}"))
        c.close()
    finally:
        e.close()
    report("CRD21", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (138.11's table of fates)")


def crd22():
    """the history's pages from the newest down: pending, the rows, the page below by next, the marks lost, a page that never comes"""
    out = []
    many = [{"kind": "received", "time": D0 + 100 * i, "amount": 1000 * (i + 1), "other": A_PEER, "id": "%064x" % (i + 1)} for i in range(120)]
    many[40] = {"kind": "lab", "time": D0 + 4000, "amount": 41000}
    many[41] = {"kind": "9", "time": D0 + 4100, "amount": 42000}
    many[42] = {"kind": "received", "time": D0 + 4200, "amount": 999, "other": A_PEER, "id": "f" * 64}
    e, c, ok_up = node_home(history=many, page_delay=0.6)
    try:
        there(c)
        c.call("credits.watch")
        read(c, lambda x: x.get("confirmed") is not None)
        first = hist(c).get("r") or {}
        ev = c.wait_event(lambda m: m.get("ev") == "credits", 5)
        rows, more, nxt = [], True, None
        for _ in range(12):
            r = (page(c, **({"before": nxt, "limit": 50} if nxt is not None else {"limit": 50})).get("r") or {})
            rows += r.get("items") or []
            more, nxt = r.get("more"), r.get("next")
            if not more:
                break
        amounts = [x.get("credits") for x in rows]
        want = [i + 1 for i in reversed(range(120)) if i not in (41, 42)]
        kinds = {x.get("credits"): x.get("kind") for x in rows}
        asked_lines = pay_lines(e, "history")
        befores = []
        for x in asked_lines:
            b = x.split(" ")[3]
            if b not in befores:
                befores.append(b)
        out.append(("pending first, then every row once, the newest first", ok_up and first.get("pending") is True and bool(ev) and amounts == want and kinds.get(41) == "test" and more is False,
                    f"the first answer pending {first.get('pending')}, the event {bool(ev)}; {len(amounts)} rows in order {amounts == want}; the lab's entry as {kinds.get(41)!r}; a kind not known and an amount under a thousandth skipped"))
        out.append(("the node asked from the newest down by each page's own next", befores == ["0", "71", "21"], f"the BEFOREs asked {befores}, 50 a page"))
        bad = hist(c, before="x")
        out.append(("a before of another form", code(bad) == "bad_request", f"{code(bad)}"))
        c.close()
    finally:
        e.close()
    # 143.2 (P145): the node loses its marks of the pages above (as after its restart) between the first page and the
    # second: `ask the page above it first`, and the engine reads from the top again; every row still comes once
    e, c, ok_up = node_home(history=many, page_delay=0.2)
    try:
        there(c)
        c.call("credits.watch")
        read(c, lambda x: x.get("confirmed") is not None)
        r = page(c, limit=20).get("r") or {}
        rows, more, nxt = list(r.get("items") or []), r.get("more"), r.get("next")
        pay_script(e, forget_once=True)
        for _ in range(20):
            if not more:
                break
            r = page(c, 20, before=nxt, limit=20).get("r") or {}
            rows += r.get("items") or []
            more, nxt = r.get("more"), r.get("next")
        amounts = [x.get("credits") for x in rows]
        said = pay_said(e, "history")
        above = [x for x in said if x == "err pay history: ask the page above it first"]
        tops = [x for x in pay_lines(e, "history") if x == "dir pay history 0 50"]
        out.append(("the node lost its marks: read from the top again", ok_up and amounts == want and bool(above) and len(tops) >= 2 and "forget_once" not in pay_now(e),
                    f"the node said `ask the page above it first` {len(above)} time(s); the top page asked {len(tops)} times; {len(amounts)} rows, each once and in order {amounts == want}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = node_home(history=many[:3], page_never=True)
    try:
        there(c)
        read(c, lambda x: x.get("confirmed") is not None)
        p0 = hist(c).get("r") or {}
        fail = wait_for(lambda: code(hist(c)) == "not_available", 40 * e.scale + 5, 0.3)
        out.append(("a page that never comes", ok_up and p0.get("pending") is True and bool(fail), f"pending {p0.get('pending')}, then not_available ledger after 30 s on the test's clock {bool(fail)}"))
        c.close()
    finally:
        e.close()
    report("CRD22", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (15.5, CRD-I18; `ask the page above it first` played since P145, 143.2)")


def crd23():
    """a joined computer: the figures and the address through its own node, no draft and no send"""
    e, c, ok_up = node_joined()
    try:
        there(c)
        r = read(c, lambda x: x.get("confirmed") is not None)
        d = c.call("credits.send", {"to": A_PEER, "credits": 1000})
        s = c.call("credits.send", {"draft": "0" * 16})
        why = lambda x: ((x.get("err") or {}).get("d") or {}).get("why")   # noqa: E731
        ok = ok_up and r.get("home") is False and r.get("confirmed") == 47321 and r.get("id") == A_ME and why(d) == "not_home" and why(s) == "not_home" and not pay_lines(e, "send")
        report("CRD23", ok, f"home {r.get('home')}, the figure {r.get('confirmed')}, the address {r.get('id') == A_ME}; a draft {why(d)!r}, a send {why(s)!r}; send lines to the node {len(pay_lines(e, 'send'))} (CRD-I5)")
        c.close()
    finally:
        e.close()


def crd24():
    """stale by each cause: no path, a question out for a minute, the node's `stale` word, the node stopped"""
    out = []
    for name, kw in (("path=none", {"path": "none"}), ("a question out for more than 60 s with no proof after it", {"proven_ago": 500, "asked_ago": 100})):
        e, c, ok_up = node_home(**kw)
        try:
            there(c)
            r = read(c, lambda x: x.get("confirmed") is not None)
            d = c.call("credits.send", {"to": A_PEER, "credits": 1000})
            out.append((name, ok_up and r.get("stale") is True and r.get("can_send") == 0 and r.get("confirmed") == 47321 and code(d) == "not_available" and not pay_lines(e, "send"),
                        f"stale {r.get('stale')}, the figures kept {r.get('confirmed')}, can_send {r.get('can_send')}, a draft {code(d)}"))
            c.close()
        finally:
            e.close()
    e, c, ok_up = node_home(proven_ago=30, asked_ago=40)
    try:
        there(c)
        c.call("credits.watch")
        r = read(c, lambda x: x.get("confirmed") is not None)
        out.append(("fresh", r.get("stale") is False, f"stale {r.get('stale')}"))
        # 143.2 (P145): the node's own word, the `pay` event `stale` (an answer of the ledger refused), said at the next
        # line the node is given: here the check of a draft's address
        pay_script(e, say_once="stale")
        c.call("credits.send", {"to": A_PEER, "credits": 1000})
        r1 = read(c, lambda x: x.get("stale") is True, 10)
        d = c.call("credits.send", {"to": A_PEER, "credits": 1000})
        n_checks = len(pay_lines(e, "check"))
        out.append(("the node's `stale` event", r1.get("stale") is True and r1.get("can_send") == 0 and r1.get("confirmed") == 47321 and code(d) == "not_available" and len(pay_lines(e, "check")) == n_checks,
                    f"stale {r1.get('stale')}, the figures kept {r1.get('confirmed')}, can_send {r1.get('can_send')}, a draft {code(d)} with the node not asked"))
        # a proof after it: the figures are fresh again. The script's proof moves to now, and the node says `balance`
        # at its next line (the status the engine reads every 30 s of the test's clock while a page watches)
        e.pay.pop("proven_ago", None)
        pay_script(e, proven_at=int(time.time()) + 1, say_once="balance")
        r2 = read(c, lambda x: x.get("stale") is False, 40 * e.scale + 10)
        out.append(("a proof after it", r2.get("stale") is False and r2.get("can_send") == 47321, f"stale {r2.get('stale')}, can_send {r2.get('can_send')}"))
        c.close()
    finally:
        e.close()
    report("CRD24", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + ". Not played: a stopped node (the engine starts the fake again within its own backoff, so the gap has no fixed length; the rule is crn_stale's first line)")


def crd26():
    """credits.get's link: the address written as deepnile://credits/<address>; none with no reading (142.2)"""
    e, c, ok_up = node_home()
    try:
        there(c)
        r = read(c, lambda x: x.get("confirmed") is not None)
        pay_script(e, registered=0, credits=0, confirming=0, held=0, sendable=0, address="-")
        c.call("credits.watch")
        r2 = read(c, lambda x: x.get("registered") is False, 15)
        ok = ok_up and r.get("link") == "deepnile://credits/" + A_ME and r2.get("id") is None and r2.get("link") is None and "link" in r2
        report("CRD26", ok, f"the link is the address and nothing else {r.get('link') == 'deepnile://credits/' + A_ME} ({len(r.get('link') or '')} bytes); with no address known: link {r2.get('link')!r} (AL-I5)")
        c.close()
    finally:
        e.close()


def crd27():
    """credits.link: a link held as text read by the one reader; the node asked nothing, no draft made (142.2, AL-I1)"""
    out = []
    why = lambda r: ((r.get("err") or {}).get("d") or {}).get("why")   # noqa: E731
    e, c, ok_up = node_home()
    try:
        there(c)
        read(c, lambda x: x.get("confirmed") is not None)
        c2 = e.chan(hello=False)
        ops = (c2.hello(e.token).get("r") or {}).get("ops") or []
        c2.close()
        n0 = len(pay_lines(e, "check")) + len(pay_lines(e, "send"))
        whole = c.call("credits.link", {"link": "DeepNile://Credits/" + A_PEER.upper()})
        notaddr = c.call("credits.link", {"link": "deepnile://credits/" + A_BAD})   # the form alone is read: the node judges it at Review
        cases = [("39 characters", "deepnile://credits/" + A_PEER[:39], "address"), ("41", "deepnile://credits/" + A_PEER + "0", "address"), ("a letter past f", "deepnile://credits/" + A_PEER[:39] + "g", "address"),
                 ("an amount after it", "deepnile://credits/" + A_PEER + "/5000", "address"), ("a query", "deepnile://credits/" + A_PEER + "?n=5", "address"), ("a fragment", "deepnile://credits/" + A_PEER + "#x", "address"),
                 ("no address", "deepnile://credits/", "address"), ("a friend's link", "deepnile://friend/428913705", "kind"), ("another word", "deepnile://credit/" + A_PEER, "kind"),
                 ("the pages' own address", "deepnile://app/main/index.html", "kind"), ("another scheme", "https://credits/" + A_PEER, "scheme"), ("a space", "deepnile://credits/" + A_PEER[:20] + " " + A_PEER[20:], "form"),
                 ("140 bytes", "deepnile://credits/" + "0" * 121, "long"), ("not a string", 5, "form")]
        got = [(n, code(r), why(r)) for n, r in ((n, c.call("credits.link", {"link": v})) for n, v, _ in cases)]
        wrong = [(n, cd, w) for (n, cd, w), (_, _, want) in zip(got, cases) if cd != "bad_request" or w != want]
        n1 = len(pay_lines(e, "check")) + len(pay_lines(e, "send"))
        drafted = c.call("credits.send", {"draft": "0" * 16})
        log = e.log()
        leaks = [n for n, v in (("the address", A_PEER), ("its upper case", A_PEER.upper()), ("a mistyped one", A_BAD)) if v in log]
        out.append(("with a source", ok_up and "credits.link" in ops and (whole.get("r") or {}) == {"to": A_PEER} and (notaddr.get("r") or {}) == {"to": A_BAD} and not wrong and n1 == n0
                    and code(drafted) == "not_found" and not leaks,
                    f"listed in hello {'credits.link' in ops}; a whole link in capitals gives the forty characters in lower {(whole.get('r') or {}) == {'to': A_PEER}}; forty characters that are no address are read all the same "
                    f"{(notaddr.get('r') or {}) == {'to': A_BAD}}; {len(cases)} refusals each by its word (wrong: {wrong or 'none'}); the node asked nothing {n1 == n0}; no draft exists {code(drafted)}; the log holds {leaks or 'no address'}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = node_home(script_it=False)
    try:
        wait_for(lambda: pay_lines(e, "status"), 10)
        wait_for(lambda: False, 0.5)
        r = c.call("credits.link", {"link": "deepnile://credits/" + A_PEER})
        out.append(("with no source", ok_up and code(r) == "unknown_op", f"{code(r)} (AL-I7)"))
        c.close()
    finally:
        e.close()
    report("CRD27", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (142.2)")


def crd25():
    """the log and the diagnostics file hold no address and no amount"""
    e, c, ok_up = node_home(sends=[{"id": TID, "to": A_PEER2, "amount": 27182000, "time": int(time.time()) - 30, "state": "refused", "code": 9}])
    try:
        there(c)
        read(c, lambda x: x.get("confirmed") is not None)
        page(c)
        c.call("credits.send", {"to": A_BAD, "credits": 31337})
        c.call("credits.link", {"link": "deepnile://credits/" + A_PEER2})   # P145 (142.2, AL-I4): a link read, and one refused
        c.call("credits.link", {"link": "deepnile://credits/" + A_BAD[:39]})
        d = c.call("credits.send", {"to": A_PEER, "credits": 14142}).get("r") or {}
        c.call("credits.send", {"draft": d.get("draft")})
        wait_for(lambda: False, 0.5)
        log = e.log()
        text = log + json.dumps(c.call("diag.make"), ensure_ascii=False)
        leaks = [n for n, v in (("this owner's address", A_ME), ("a receiver's address", A_PEER), ("a receiver's address", A_PEER2), ("a mistyped address", A_BAD), ("an address's first 16", A_PEER[:16]), ("a link's address cut short", A_BAD[:39]),
                                ("a transfer's id", TID), ("a transfer's id's first 16", TID[:16]), ("a draft's name", d.get("draft") or "-"),
                                ("an amount", "31337"), ("an amount", "14142"), ("an amount", "27182"), ("the confirmed figure", "47321"), ("the credits", "54321999")) if v in text]
        lines = [x for x in log.splitlines() if "CREDITS" in x]
        ok = ok_up and not leaks and len(lines) >= 3
        report("CRD25", ok, f"after a history, a refused address, a draft and its send: the log and the diagnostics file hold {leaks or 'no address, no amount, no id'}; {len(lines)} CREDITS lines in fixed words (CRD-I6, CRD-I7)")
        c.close()
    finally:
        e.close()


def crd28():
    """144.1: the PAY line's key word: said in credits.get, no draft while replaced or moving; absent on an older node"""
    out = []
    why = lambda r: ((r.get("err") or {}).get("d") or {}).get("why")   # noqa: E731
    for word, kw, draft in (("ok", {}, None), ("none", {"key": "none", "registered": 0, "address": "-"}, "any"), ("moving", {"key": "moving"}, "moving"), ("replaced", {"key": "replaced"}, "replaced"),
                            (None, {"key": ""}, None), (None, {"key": "a-later-word"}, None)):
        e, c, ok_up = node_home(**kw)
        try:
            there(c)
            r = read(c, lambda x: x.get("confirmed") is not None or x.get("registered") is False)
            d = c.call("credits.send", {"to": A_PEER, "credits": 1000})
            asked = pay_lines(e, "check") + pay_lines(e, "send")
            good = ok_up and r.get("key") == word and "key" in r
            if draft is None:
                good = good and bool((d.get("r") or {}).get("draft"))
            elif draft != "any":
                good = good and code(d) == "not_available" and why(d) == draft and not asked
            else:
                good = good and not d.get("ok")
            out.append((f"key={kw.get('key', 'ok')!r}", good, f"credits.get's key {r.get('key')!r}; a draft: {'made' if (d.get('r') or {}).get('draft') else str(code(d)) + ' ' + repr(why(d))}; lines to the node {len(asked)}"))
            c.close()
        finally:
            e.close()
    report("CRD28", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (144.1, CRD-I20)")


def crd29():
    """144.3: after a recovery replaced this owner key the node's empty lists are believed; before the node says so, they are not"""
    import test_friends as TF
    out = []

    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0), dev(NEWK, "Laptop", "Linux", up_=1, seen=0)])
        TF.frscript(e, lines=[TF.fr(TF.FA, made=1765300000, ndev=1, up_=1, seen=0), TF.fdev(TF.FA, TF.A1)])
        pay_script(e)
    e, c, ok_up = up(True, pre)
    try:
        there(c)
        two = wait_for(lambda: len((c.call("device.list").get("r") or {}).get("devices", [])) == 2, 10)
        one = wait_for(lambda: len((c.call("friend.list").get("r") or {}).get("friends", [])) == 1, 10)
        TD.script(e, raw="ok 0\n")                          # the node's lists, empty, with no word of why
        TF.frscript(e, lines=[])
        c.call("device.rename", {"id": NEWK[:16], "name": "x"})   # (refused or not: the list is asked again)
        wait_for(lambda: False, 2)
        l0 = c.call("device.list").get("r") or {}
        f0 = c.call("friend.list").get("r") or {}
        out.append(("an empty list with no word of a recovery is not believed", ok_up and bool(two) and bool(one) and len(l0.get("devices", [])) == 2 and l0.get("replaced") is False,
                    f"the computers still listed {len(l0.get('devices', []))}, the friends {len(f0.get('friends', []))}, replaced {l0.get('replaced')}"))
        c.call("credits.watch")
        pay_script(e, key="replaced")
        gone = wait_for(lambda: (c.call("device.list").get("r") or {}).get("replaced") is True and len((c.call("device.list").get("r") or {}).get("devices", [])) == 1, 40 * e.scale + 10)
        nofr = wait_for(lambda: len((c.call("friend.list").get("r") or {}).get("friends", [])) == 0, 15)
        l1 = c.call("device.list").get("r") or {}
        d = c.call("credits.send", {"to": A_PEER, "credits": 1000})
        said = "this owner key was replaced by a recovery" in e.log()
        out.append(("the node says key=replaced", bool(gone) and bool(nofr) and (l1.get("devices") or [{}])[0].get("state") == "here" and code(d) == "not_available" and said,
                    f"replaced {l1.get('replaced')}, this computer alone listed {len(l1.get('devices', []))}, no friend {bool(nofr)}; a draft {code(d)}; the log says it {said}"))
        c.close()
    finally:
        e.close()
    report("CRD29", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (144.3; named: a node with no pay path says no such word)")


def crd30():
    """148.2: the sum set aside and the hold, from the PAY line, in each of the node's cases; no row, no amount in the log"""
    out = []
    for name, kw, want in (("an amount set aside", {"hold": "held", "withheld": 4321987}, ("held", 4321, 43000)),
                           ("a hold with nothing set aside", {"hold": "held", "withheld": 0}, ("held", 0, 47321)),
                           ("no hold", {}, ("none", 0, 47321)),
                           ("an amount and no hold (a later node)", {"hold": "none", "withheld": 2468000}, ("none", 2468, 44853))):
        e, c, ok_up = node_home(**kw)
        try:
            there(c)
            r = read(c, lambda x: x.get("confirmed") is not None)
            lines = [x for x in e.log().splitlines() if "CREDITS" in x]
            quiet = not any("4321" in x or "2468" in x or "withheld" in x for x in lines)
            got = (r.get("hold"), r.get("withheld"), r.get("confirmed"))
            out.append((name, ok_up and got == want and r.get("penalties") == [] and quiet, f"hold, withheld, confirmed {got} (expected {want}); rows {r.get('penalties')}; nothing of it in the log {quiet}"))
            c.close()
        finally:
            e.close()
    report("CRD30", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (148.2, PV-I1, PV-I4)")


def crd31():
    """148.3: the stand-in's rows: each built again from its closed fields with the computer's name, another form left
    out; the hold they mean and no draft; My computers' row says a check is open, with no amount; its end"""
    rows = [{"device": NEWK[:16], "kind": "amount", "state": "held", "credits": 4000, "until": D0 + 7 * DAY + 0.5, "evidence": ["x"], "level": 4},
            {"device": "f" * 16, "kind": "out", "state": "returned", "until": D0 + DAY},
            {"kind": "amount", "state": "released", "credits": 1500, "until": D0 + 2 * DAY},
            {"kind": "fine", "state": "held", "credits": 1, "until": D0}, {"kind": "amount", "state": "held", "credits": 0.5, "until": D0},
            {"kind": "out", "state": "held", "credits": 3, "until": D0}, {"kind": "amount", "state": "held", "credits": 5, "until": D0, "device": "NOT-AN-ID"}, "text"]
    want = [{"device": NEWK[:16], "name": "Laptop", "kind": "amount", "state": "held", "credits": 4000, "until": D0 + 7 * DAY},
            {"device": "f" * 16, "name": None, "kind": "out", "state": "returned", "credits": 0, "until": D0 + DAY},
            {"device": None, "name": None, "kind": "amount", "state": "released", "credits": 1500, "until": D0 + 2 * DAY}]

    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0), dev(NEWK, "Laptop", "Linux", up_=1, seen=0)])
        script(e, withheld=4000, penalties=rows)
        e.extra += ["--credits-source", source(e)]
    e, c, ok_up = up(True, pre)
    try:
        rowof = lambda: {x.get("id"): x for x in (c.call("device.list").get("r") or {}).get("devices", [])}   # noqa: E731
        wait_for(lambda: len(rowof()) == 2, 10)
        r = get(c)
        d = c.call("credits.send", {"to": PEER, "credits": 1000})
        why = ((d.get("err") or {}).get("d") or {}).get("why")
        rw = rowof()
        chk = rw.get(NEWK[:16], {}).get("check") == "held" and "check" not in rw.get(SELF[:16], {"check": 1}) and "4000" not in json.dumps(rw)
        script(e, withheld=0, penalties=[dict(rows[0], state="released")])
        r2 = get(c)
        gone = wait_for(lambda: "check" not in rowof().get(NEWK[:16], {"check": 1}), 10)
        d2 = c.call("credits.send", {"to": PEER, "credits": 1000})
        lines = [x for x in e.log().splitlines() if "CREDITS" in x]
        quiet = not any("4000" in x or NEWK[:16] in x for x in lines)
        ok = (ok_up and r.get("penalties") == want and r.get("withheld") == 4000 and r.get("hold") == "held" and code(d) == "not_available" and why == "held" and not asked(e) and chk
              and r2.get("hold") == "none" and r2.get("withheld") == 0 and (r2.get("penalties") or [{}])[0].get("state") == "released" and bool(gone) and bool((d2.get("r") or {}).get("draft")) and quiet)
        report("CRD31", ok, f"three rows of eight, each of its six names alone {r.get('penalties') == want}; withheld {r.get('withheld')}, hold {r.get('hold')!r}; a draft: {code(d)} {why!r}; "
               f"My computers' row of that computer says a check is open and holds no amount {chk}; after its end: hold {r2.get('hold')!r}, the row's line gone {bool(gone)}, a draft made "
               f"{bool((d2.get('r') or {}).get('draft'))}; no amount and no id in the log {quiet} (148.3, PV-I1, PV-I4, PV-I5)")
        c.close()
    finally:
        e.close()


# ---------------------------------------------------------------- sections 149 to 151 (round P147): mt-node v9.8w's forms
# Written, not run. They need dn-engine-p147.exe (DN_ENGINE) and this round's fake_node.py ("w": true plays v9.8w).
W_DAY = D0 // DAY   # a day's number, as the ledger counts (unix seconds / 86400)
CH, TK = "c" * 32, "d" * 32
WU1, WU2 = 99999917, 77777713   # two work figures no log line holds by chance


def crd32():
    """149.1, 149.2: the PAY line's four words; an older node's line says none and is never asked `dir pay confirming`"""
    out = []
    e, c, ok_up = node_home()   # the stand-in as an older node: the line of v9.8u
    try:
        there(c)
        r = read(c, lambda x: x.get("confirmed") is not None)
        c.call("credits.watch")
        wait_for(lambda: False, 1.5)
        asked_conf = pay_lines(e, "confirming")
        out.append(("an older node", ok_up and r.get("reserved") is None and r.get("removed") is False and r.get("confirming") == [] and r.get("confirming_undated") is None and not asked_conf,
                    f"reserved {r.get('reserved')!r}, removed {r.get('removed')!r}, undated {r.get('confirming_undated')!r}; `dir pay confirming` lines sent {len(asked_conf)}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = node_home(w=True, reserved=12000999, record="birth")
    try:
        there(c)
        r = read(c, lambda x: x.get("reserved") is not None)
        wait_for(lambda: False, 1.0)
        asked_conf = pay_lines(e, "confirming")
        said = "read" in "".join(x for x in e.log().splitlines() if "CREDITS" in x and "149.1" in x)
        quiet = not any("12000" in x or "birth" in x for x in e.log().splitlines() if "CREDITS" in x)
        out.append(("v9.8w, no dated amount", ok_up and r.get("reserved") == 12000 and r.get("removed") is False and r.get("confirming") == [] and r.get("confirming_undated") == 7000 and not asked_conf and said and quiet
                    and "record" not in r,
                    f"reserved {r.get('reserved')} (12000999 millionths, down), all of confirming undated {r.get('confirming_undated')}; conf-rows=0: no question {not asked_conf}; "
                    f"the log says the forms once {said} and holds no figure of them {quiet}; `record` in no answer {'record' not in r}"))
        pay_script(e, status="PAY home=1 registered=1 address=" + A_ME + " credits=5 confirming=0 held=0 debt=0 withheld=0 sendable=5 held-from-sending=0 hold=none epoch=7 proven-at=9 asked-at=9 "
                               "path=direct sends-waiting=0 key=ok removed=0 reserved=x conf-rows=0 record=none\nok\n")
        c.call("credits.watch")
        wait_for(lambda: False, 2.0)
        r2 = get(c)
        out.append(("a word that is not digits: no reading, the last one stays", r2.get("reserved") == 12000, f"reserved still {r2.get('reserved')}"))
        c.close()
    finally:
        e.close()
    report("CRD32", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (149.1, 149.2)")


def crd33():
    """149.3, 150.3: the dated amounts, the earliest first, and the undated rest; a cut answer: not known"""
    out = []
    rows = [[W_DAY + 9, 2000999], [W_DAY + 3, 1500000], [W_DAY + 5, 400]]
    e, c, ok_up = node_home(w=True, rows=rows, confirming=7000000)
    try:
        there(c)
        r = read(c, lambda x: x.get("confirming"))
        want = [{"credits": 1500, "until": (W_DAY + 3) * DAY}, {"credits": 2000, "until": (W_DAY + 9) * DAY}]   # the 400 millionths row is under a thousandth: left out
        asked_conf = pay_lines(e, "confirming")
        out.append(("three dated amounts and a rest", ok_up and r.get("confirming") == want and r.get("confirming_undated") == 3498 and r.get("confirming_total") == 7000 and len(asked_conf) >= 1,
                    f"the list {r.get('confirming')}; undated {r.get('confirming_undated')} (7000000 less 3501399, down); the total {r.get('confirming_total')}; the question sent {len(asked_conf)} time(s)"))
        pay_script(e, confirming_raw="CONF day=%d until=%d amount=1500000\n" % (W_DAY + 3, (W_DAY + 3) * DAY), epoch=8)   # no `ok`: a cut answer
        c.call("credits.watch")
        r2 = read(c, lambda x: x.get("confirming") == [], 45)
        out.append(("a cut answer", r2.get("confirming") == [] and r2.get("confirming_undated") is None and r2.get("confirming_total") == 7000,
                    f"the list {r2.get('confirming')}, undated {r2.get('confirming_undated')!r}: not known, the total still {r2.get('confirming_total')} (CRD-I23)"))
        pay_script(e, confirming_raw="CONF day=x until=5 amount=1\nok\n", epoch=9)
        wait_for(lambda: False, 2.0)
        r3 = get(c)
        out.append(("a line of another form", r3.get("confirming") == [] and r3.get("confirming_undated") is None, f"the list {r3.get('confirming')}"))
        quiet = not any(str((W_DAY + 3) * DAY) in x or "1500" in x for x in e.log().splitlines() if "CREDITS" in x)
        out.append(("no amount and no day in the log", quiet, f"{quiet}"))
        c.close()
    finally:
        e.close()
    report("CRD33", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (149.3, 150.3, CRD-I23, CRD-I7)")


def work_history():
    """two earned entries of one day (each under a thousandth alone), a spent one of that day, a transfer, an earned entry
    of the day before; the newest last, as pay.json holds them"""
    t = D0 - DAY
    # P157a: the two later days of confirmation are counted from TODAY (W_NOW), not from D0: D0 is 9 Dec 2025, so
    # W_DAY + 30 was already behind the engine's clock and the row read "confirmed" (150.1: confirming only while its
    # day is ahead of the engine's clock; credits.inc, crn_rows)
    return [{"kind": "earned", "time": t - DAY + 50, "amount": 5000000, "until": W_DAY - 2, "wepoch": W_DAY - 2, "channel": CH, "wu": 77, "tier": 2, "m": 3},
            {"kind": "sent", "time": t + 10, "amount": 2000000, "other": A_PEER, "id": "3" * 64},
            {"kind": "spent", "time": t + 20, "amount": 2500, "wepoch": W_DAY - 1, "ticket": TK, "channel": CH, "wu": 5},
            {"kind": "earned", "time": t + 30, "amount": 700, "until": W_NOW + 30, "wepoch": W_DAY - 1, "channel": CH, "wu": WU1, "tier": 1, "m": 3},
            {"kind": "earned", "time": t + 40, "amount": 600, "until": W_NOW + 29, "wepoch": W_DAY - 1, "channel": CH, "wu": WU2, "tier": 2, "m": 3}]


def crd34():
    """149.4, 150.1: earned and spent as a day's total; their other fields in no answer and no log; v9.8v's numbers"""
    out = []
    t = D0 - DAY
    day0 = (t // DAY) * DAY
    for name, neww in (("v9.8w, by name", True), ("v9.8v, by number", False)):
        e, c, ok_up = node_home(w=neww, history=work_history()) if neww else node_home(history=work_history())
        try:
            there(c)
            r = page(c).get("r") or {}
            items = r.get("items") or []
            kinds = [(x.get("kind"), x.get("credits"), x.get("t"), x.get("state"), x.get("until")) for x in items]
            until = (W_NOW + 30) * DAY if neww else None   # P157a: today's count (work_history)
            want = [("earned", 1, day0, "confirming" if neww else "confirmed", until), ("spent", 2, day0, "confirmed", None), ("sent", 2000, t + 10, "confirmed", None),
                    ("earned", 5000, day0 - DAY, "confirmed", None)]
            names = sorted({k for x in items for k in x})
            text = json.dumps(r) + e.log()
            leak = [w for w in (CH, TK, "wepoch", str(WU1), str(WU2)) if w in text] + (["tier"] if '"tier"' in json.dumps(r) else [])
            out.append((name, ok_up and kinds == want and not leak and set(names) <= {"t", "kind", "credits", "state", "until", "peer"},
                        f"rows {kinds} (expected {want}); a row's names {names}; a channel, ticket, work figure or tier in the answer or the log: {leak or 'none'}"))
            one = hist(c, limit=1).get("r") or {}
            below = hist(c, limit=1, before=one.get("next")).get("r") or {}
            first, second = (one.get("items") or [{}])[0], (below.get("items") or [{}])[0]
            out.append((name + ": a full answer keeps its last day whole", first.get("kind") == "earned" and first.get("credits") == 1 and second.get("kind") == "spent",
                        f"limit 1: {first.get('kind')} {first.get('credits')}, then {second.get('kind')} {second.get('credits')}"))
            c.close()
        finally:
            e.close()
    report("CRD34", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (149.4, 150.1, CRD-I3, CRD-I21)")


def crd35():
    """149.4, 150.4: the floor: said by the page that reaches it, by the node's refusal, by the event"""
    out = []
    hist5 = [{"kind": "lab", "time": D0 - (9 - i) * DAY, "amount": 1000000 * (i + 1)} for i in range(8)]
    e, c, ok_up = node_home(w=True, history=hist5, floor=4)
    try:
        there(c)
        r = page(c).get("r") or {}
        amounts = [x.get("credits") for x in r.get("items") or []]
        out.append(("the page reaches the floor", ok_up and amounts == [8000, 7000, 6000, 5000, 4000] and r.get("more") is False and r.get("floor") is True,
                    f"rows {amounts}: the three entries before number 4 are not given; more {r.get('more')}, floor {r.get('floor')}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = node_home(w=True, history=hist5)
    try:
        there(c)
        r = page(c).get("r") or {}
        out.append(("no floor", ok_up and len(r.get("items") or []) == 8 and "floor" not in r, f"{len(r.get('items') or [])} rows, no floor in the answer {'floor' not in r}"))
        c.close()
    finally:
        e.close()
    e, c, ok_up = node_home(history=hist5)
    try:
        there(c)
        r = page(c).get("r") or {}
        out.append(("an older node's HIST line", ok_up and len(r.get("items") or []) == 8 and "floor" not in r, f"{len(r.get('items') or [])} rows"))
        c.close()
    finally:
        e.close()
    report("CRD35", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (149.4, 150.4; the refusal and the event `floor` are the selftest's and fake_node.py's: "
           "the engine never asks below a page whose next= is 0, so no case here reaches them without a node that forgot its floor)")


def crd36():
    """151: a computer its owner removed: credits.get, the ops' answers, nothing more asked of the node, and back"""
    e, c, ok_up = node_joined(w=True)
    try:
        there(c)
        read(c, lambda x: x.get("confirmed") is not None)
        c.call("credits.watch")
        c.call("device.list")
        page(c)
        pay_script(e, removed=True, say_once="removed")
        r = read(c, lambda x: x.get("removed") is True, 45)
        nulls = all(r.get(k) is None for k in ("confirmed", "confirming_total", "staked", "id", "link", "can_send", "reserved", "withheld"))
        wait_for(lambda: False, 1.0)
        n0 = len(pay_lines(e))
        h = hist(c)
        s1 = c.call("credits.send", {"to": A_PEER, "credits": 1000})
        s2 = c.call("credits.send", {"draft": "0" * 16})
        wait_for(lambda: False, 3.0)
        after = pay_lines(e)[n0:]
        only_status = all(x == "dir pay status" for x in after)
        dl = c.call("device.list").get("r") or {}
        said = sum(1 for x in e.log().splitlines() if "CREDITS" in x and "removed by its owner" in x)
        ok1 = (ok_up and r.get("removed") is True and nulls and r.get("home") is False and r.get("stale") is False and (h.get("r") or {}).get("removed") is True and (h.get("r") or {}).get("items") == []
               and code(s1) == "not_available" and ((s1.get("err") or {}).get("d") or {}).get("why") == "removed" and code(s2) == "not_available" and only_status and dl.get("removed") is True and said == 1)
        pay_script(e, removed=False, say_once="balance")
        r2 = read(c, lambda x: x.get("removed") is False and x.get("confirmed") is not None, 45)
        dl2 = c.call("device.list").get("r") or {}
        ok2 = r2.get("removed") is False and r2.get("confirmed") == 47321 and dl2.get("removed") is False
        report("CRD36", ok1 and ok2, f"removed {r.get('removed')}, every figure and the address null {nulls}; the history {h.get('r')}; a draft and a press refused {code(s1)}/{code(s2)} with why "
               f"{((s1.get('err') or {}).get('d') or {}).get('why')}; after it the node was sent {after or 'nothing'} (the PAY line alone: {only_status}); My computers' removed {dl.get('removed')}; "
               f"the log says it {said} time(s); no longer removed: the figures again {r2.get('confirmed')}, My computers' removed {dl2.get('removed')} (151, CRD-I22, RM-I1)")
        c.close()
    finally:
        e.close()


def crd37():
    """150.2: what can be sent is the node's own `sendable`; the large figure is not lowered by what is kept"""
    e, c, ok_up = node_home(w=True, reserved=9000000, sendable=38321999)
    try:
        there(c)
        r = read(c, lambda x: x.get("reserved") is not None)
        over = c.call("credits.send", {"to": A_PEER, "credits": 38322})
        fine = c.call("credits.send", {"to": A_PEER, "credits": 38321})
        ok = (ok_up and r.get("confirmed") == 47321 and r.get("reserved") == 9000 and r.get("can_send") == 38321 and code(over) == "no_credits"
              and ((over.get("err") or {}).get("d") or {}).get("confirmed") == 38321 and fine.get("ok") and (fine.get("r") or {}).get("left") == 0)
        report("CRD37", ok, f"the large figure {r.get('confirmed')} (credits less confirming: not less the 9000 kept); kept {r.get('reserved')}; can_send {r.get('can_send')} is the node's sendable; "
               f"one thousandth more is refused {code(over)} naming {((over.get('err') or {}).get('d') or {}).get('confirmed')}; that much makes a draft {bool(fine.get('ok'))} (150.2, CRD-I24)")
        c.close()
    finally:
        e.close()


TESTS = {"CRD32": crd32, "CRD33": crd33, "CRD34": crd34, "CRD35": crd35, "CRD36": crd36, "CRD37": crd37, "CRD30": crd30, "CRD31": crd31, "CRD1": crd1, "CRD2": crd2, "CRD3": crd3, "CRD4": crd4, "CRD5": crd5, "CRD6": crd6, "CRD7": crd7, "CRD8": crd8, "CRD9": crd9, "CRD10": crd10,
         "CRD11": crd11, "CRD12": crd12, "CRD13": crd13, "CRD14": crd14, "CRD15": crd15,
         "CRD16": crd16, "CRD17": crd17, "CRD18": crd18, "CRD19": crd19, "CRD20": crd20, "CRD21": crd21, "CRD22": crd22, "CRD23": crd23, "CRD24": crd24, "CRD25": crd25,
         "CRD26": crd26, "CRD27": crd27, "CRD28": crd28, "CRD29": crd29}

# ---- section 154 (round P148): the node's records of a second look (mt-node v9.8x). Written, not run; they need
# dn-engine-p148.exe (DN_ENGINE)
SOON = int(time.time()) // DAY * DAY   # today's start: a record's day is "until" only while it is ahead of the engine's clock
W_NOW = SOON // DAY
K_GONE = "9" * 64                      # a computer in no list the engine holds
PEN_ID = "e" * 32


def pens_six():
    """the six cases as the node says them, in an order that is not the page's"""
    return [{"device": NEWK, "level": 4, "state": "held", "withheld": 4000999, "until": SOON + 7 * DAY, "applied": W_NOW - 2, "changed": W_NOW - 2},
            {"device": "-", "level": 3, "state": "held", "withheld": 0, "until": SOON + 3 * DAY, "applied": W_NOW - 3, "changed": W_NOW - 3},
            {"device": NEWK, "level": 4, "state": "released", "withheld": 1500000, "until": SOON + 2 * DAY, "applied": W_NOW - 9, "changed": W_NOW - 1},
            {"device": SELF, "level": 3, "state": "released", "withheld": 0, "until": SOON + 2 * DAY, "applied": W_NOW - 8, "changed": W_NOW - 4},
            {"device": "-", "level": 4, "state": "returned", "withheld": 2500000, "until": SOON - DAY, "applied": W_NOW - 12, "changed": W_NOW - 5},
            {"device": K_GONE, "level": 3, "state": "returned", "withheld": 0, "until": SOON - 2 * DAY, "applied": W_NOW - 13, "changed": W_NOW - 6}]


PENS_WANT = [{"device": NEWK[:16], "name": "Laptop", "kind": "amount", "state": "released", "credits": 1500, "until": SOON + 2 * DAY, "ended": (W_NOW - 1) * DAY},
             {"device": NEWK[:16], "name": "Laptop", "kind": "amount", "state": "held", "credits": 4000, "until": SOON + 7 * DAY},
             {"device": None, "name": None, "kind": "out", "state": "held", "credits": 0, "until": SOON + 3 * DAY},
             {"device": SELF[:16], "name": "This PC", "kind": "out", "state": "released", "credits": 0, "until": SOON + 2 * DAY, "ended": (W_NOW - 4) * DAY},
             {"device": None, "name": None, "kind": "amount", "state": "returned", "credits": 2500, "until": SOON - DAY, "ended": (W_NOW - 5) * DAY},
             {"device": K_GONE[:16], "name": None, "kind": "out", "state": "returned", "credits": 0, "until": SOON - 2 * DAY, "ended": (W_NOW - 6) * DAY}]


def node_two(**change):
    """the home with a second computer of its owner in My computers"""
    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0), dev(NEWK, "Laptop", "Linux", up_=1, seen=0, since=1765000200)])
        pay_script(e, **change)
    return up(True, pre)


def pens_asked(e):
    return len(pay_lines(e, "penalties"))


def crd38():
    """154.3: the rows from PEN lines: the six cases, a record of no known computer, a name from My computers, the newest
    change first, an ended row's day; a node before v9.8x is never asked"""
    e, c, ok_up = node_two(w=True, x=True, withheld=4000999, hold="held", sendable=0, pens=pens_six())
    try:
        there(c)
        r = read(c, lambda x: len(x.get("penalties") or []) == 6, 20)
        ok1 = ok_up and r.get("penalties") == PENS_WANT and r.get("withheld") == 4000 and r.get("hold") == "held" and pens_asked(e) >= 1
        got = r.get("penalties")
        c.close()
    finally:
        e.close()
    e, c, ok_up2 = node_two(w=True, withheld=4000999, hold="held", sendable=0, pens=pens_six())
    try:
        there(c)
        r2 = read(c, lambda x: x.get("withheld") is not None, 20)
        wait_for(lambda: False, 2.0)
        never = pens_asked(e) == 0
        ok2 = ok_up2 and r2.get("penalties") == [] and r2.get("withheld") == 4000 and r2.get("hold") == "held" and never
        c.close()
    finally:
        e.close()
    report("CRD38", ok1 and ok2, f"v9.8x: six rows as the page wants them {got == PENS_WANT} ({[(x.get('kind'), x.get('state'), x.get('name')) for x in (got or [])]}); "
           f"v9.8w (no penalties=): no row {r2.get('penalties')}, the sum set aside still said {r2.get('withheld')}, the line never asked {never} (154.1, 154.3, PV-I6)")


def crd39():
    """154.3: not known (not read yet, a cut answer, another form): no row, the PAY line's figures stand; a later level
    and an amount under a thousandth are left out alone; nothing of a record in the log"""
    one = pens_six()[:1]
    e, c, ok_up = node_two(w=True, x=True, withheld=4000999, hold="held", sendable=0, pens=one)
    try:
        there(c)
        first = read(c, lambda x: len(x.get("penalties") or []) == 1, 20)
        # P157a: a page watches. fake_node.py says a `say_once` event only at the next `dir pay` line, and with no page
        # watching the engine sends none after its first reading (credits.inc, crn_look: every 30 s only while
        # watched), so the `penalty` events below were never said and no reading came
        c.call("credits.watch")
        out = []
        for name, raw in (("not read yet", "err pay penalties: not read yet\n"), ("a cut answer", "PEN device=- level=3 state=held withheld=0 until=%d applied=1 changed=1\n" % (SOON + DAY)),
                          ("another form", "SEND id=1\nok\n")):
            n0 = pens_asked(e)
            pay_script(e, pens_raw=raw, pens_count=1, say_once="penalty")
            wait_for(lambda: pens_asked(e) > n0, 30)
            r = read(c, lambda x: x.get("penalties") == [], 10)
            out.append((name, r.get("penalties") == [] and r.get("withheld") == 4000 and r.get("hold") == "held"))
            e.pay.pop("pens_raw", None)
            pay_script(e, pens=one, say_once="penalty")
            read(c, lambda x: len(x.get("penalties") or []) == 1, 30)
        mixed = [{"device": "-", "level": 5, "state": "held", "withheld": 0, "until": SOON + DAY, "applied": 1, "changed": 3},
                 {"device": "-", "level": 4, "state": "held", "withheld": 999, "until": SOON + DAY, "applied": 1, "changed": 2},
                 {"device": "-", "level": 3, "state": "held", "withheld": 0, "until": SOON + 4 * DAY, "applied": 1, "changed": 1}]
        pay_script(e, pens=mixed, say_once="penalty")
        r3 = read(c, lambda x: [p.get("kind") for p in (x.get("penalties") or [])] == ["out"], 30)
        alone = [p.get("kind") for p in (r3.get("penalties") or [])] == ["out"] and (r3.get("penalties") or [{}])[0].get("until") == SOON + 4 * DAY
        log = e.log()
        quiet = NEWK[:16] not in log and str(SOON + 7 * DAY) not in log and "4000999" not in log
        said = "were not read in this reading" in log and "left out: no amount" in log
        ok = ok_up and len(first.get("penalties") or []) == 1 and all(x[1] for x in out) and alone and quiet and said
        report("CRD39", ok, "; ".join(f"{n}: {'no row, the sum still said' if g else 'NOT'}" for n, g in out) + f"; a later level and an amount under a thousandth left out, the third row alone {alone}; "
               f"the log says both and names no computer, day or amount {said and quiet} (154.3, 154.7, PV-I1, PV-I4)")
        c.close()
    finally:
        e.close()


def crd40():
    """154.6: the event `penalty` brings the rows and tells the pages; `tickets` and `work` ask nothing"""
    e, c, ok_up = node_two(w=True, x=True, pens=[])
    try:
        there(c)
        r0 = read(c, lambda x: x.get("confirmed") is not None, 20)
        c.call("credits.watch")
        c.call("device.list")
        n_dev = len([m for m in c.events if m.get("ev") == "device.list"])
        pay_script(e, pens=pens_six()[:1], withheld=4000999, hold="held", sendable=0, say_once="penalty")
        ev = c.wait_event(lambda m: m.get("ev") == "credits", 30)
        r1 = read(c, lambda x: len(x.get("penalties") or []) == 1, 10)
        told = wait_for(lambda: any((d.get("check") == "held") for m in c.events[n_dev:] if m.get("ev") == "device.list" for d in (m.get("d") or {}).get("devices", [])), 10)
        pay_script(e, pens=[], withheld=0, hold="none", sendable=47321999, say_once="penalty")
        r2 = read(c, lambda x: x.get("penalties") == [] and x.get("hold") == "none", 30)
        wait_for(lambda: False, 1.0)
        quiet_out = []
        for word in ("tickets", "work"):
            n0 = len(pay_lines(e))
            c.events.clear()
            pay_script(e, say_once=word)
            wait_for(lambda: False, 3.0)
            after = pay_lines(e)[n0:]
            quiet_out.append((word, all(x in ("dir pay status", "dir pay sends", "dir pay confirming") for x in after) and not any(m.get("ev") == "credits" for m in c.events), sorted(set(after))))
        ok = (ok_up and r0.get("penalties") == [] and bool(ev) and len(r1.get("penalties") or []) == 1 and r1.get("hold") == "held" and bool(told)
              and r2.get("penalties") == [] and all(x[1] for x in quiet_out))
        report("CRD40", ok, f"no record: no row {r0.get('penalties')}; the event penalty: the credits event {bool(ev)}, one row {len(r1.get('penalties') or [])}, My computers told of the check {bool(told)}; "
               f"the record gone: no row {r2.get('penalties')}; " + "; ".join(f"the event {w}: nothing more asked and no page told {g} ({a})" for w, g, a in quiet_out) + " (154.4, 154.6)")
        c.close()
    finally:
        e.close()


def look_history():
    return [{"kind": "lab", "time": D0 - 9 * DAY, "amount": 60000000},
            {"kind": "held", "time": D0 - 5 * DAY, "amount": 5000000, "pen": PEN_ID, "device": NEWK, "level": 4, "until": D0 + 5 * DAY},
            {"kind": "given-back", "time": D0 - 4 * DAY, "amount": 2000000, "pen": PEN_ID, "device": "-", "level": 4, "until": D0 + 5 * DAY},
            {"kind": "split", "time": D0 - 3 * DAY, "amount": 4000999, "pen": PEN_ID, "device": NEWK, "level": 4, "until": D0 + 5 * DAY},
            {"kind": "share", "time": D0 - 2 * DAY, "amount": 3000, "pen": PEN_ID, "share": "finders"},
            {"kind": "share", "time": D0 - DAY, "amount": 999, "pen": PEN_ID, "share": "honest"}]


def crd41():
    """154.5: the history's four kinds as rows of their own; nothing else of an entry's line in an answer or the log;
    v9.8w's numbers 6 to 9 stay skipped"""
    e, c, ok_up = node_home(w=True, x=True, history=look_history())
    try:
        there(c)
        h = page(c, 20)
        items = (h.get("r") or {}).get("items") or []
        got = [(x.get("kind"), x.get("credits"), x.get("t")) for x in items]
        want = [("part", 3, D0 - 2 * DAY), ("gone", 4000, D0 - 3 * DAY), ("back", 2000, D0 - 4 * DAY), ("aside", 5000, D0 - 5 * DAY), ("test", 60000, D0 - 9 * DAY)]
        bare = all(set(x) <= {"t", "kind", "credits", "state"} for x in items)
        text = json.dumps(h) + e.log()
        quiet = PEN_ID not in text and NEWK not in text and "finders" not in text and str(D0 + 5 * DAY) not in text
        ok1 = ok_up and got == want and bare and quiet
        c.close()
    finally:
        e.close()
    e, c, ok_up2 = node_home(w=True, history=look_history())
    try:
        there(c)
        h2 = page(c, 20)
        kinds2 = [x.get("kind") for x in (h2.get("r") or {}).get("items") or []]
        ok2 = ok_up2 and kinds2 == ["test"]
        c.close()
    finally:
        e.close()
    report("CRD41", ok1 and ok2, f"v9.8x: {got} (expected {want}; the share under a thousandth has no row); a row holds its time, kind, amount and state alone {bare}; "
           f"no record's id, computer, share or day in the answer or the log {quiet}; v9.8w's numbers: {kinds2} (154.5, PV-I7)")


TESTS.update({"CRD38": crd38, "CRD39": crd39, "CRD40": crd40, "CRD41": crd41})



# ---- sections 164 and 165 (round P150): the node's count of work, the ledger's newer answers. Written, not run
E0 = D0 // DAY   # the day's number of D0
WORK = [{"epoch": E0, "state": "open", "chs": [[1, "waiting"], [1, "waiting"], [2, "waiting"]]},
        {"epoch": E0 - 1, "state": "sending", "chs": [[1, "accepted"], [3, "waiting"]]},
        {"epoch": E0 - 2, "state": "done", "chs": [[1, "accepted"], [1, "accepted"], [4, "refused"], [2, "accepted"]]},
        {"epoch": E0 - 3, "state": "late", "chs": [[1, "waiting"]]},
        {"epoch": E0 - 4, "state": "done", "chs": []}]


def crd42():
    """164.1, 164.2: the node's count of work as rows: the newest day first, the node's states as the engine's four
    words, a day with no job left out, the kinds of the three newest days; no channel reaches an answer or the log"""
    e, c, ok_up = node_home(w=True, x=True, y=True, work=WORK)
    try:
        there(c)
        g = read(c, lambda r: isinstance(r.get("work"), list) and len(r["work"]) == 4)
        rows = g.get("work") or []
        got = [(x.get("t"), x.get("state"), x.get("pieces"), x.get("accepted"), x.get("refused"), x.get("waiting")) for x in rows]
        want = [(E0 * DAY, "open", 3, 0, 0, 3), ((E0 - 1) * DAY, "way", 2, 1, 0, 1), ((E0 - 2) * DAY, "done", 4, 3, 1, 0), ((E0 - 3) * DAY, "late", 1, 0, 0, 1)]
        kinds = [x.get("kinds") for x in rows]
        kwant = [{"answers": 2, "passing": 1, "files": 0, "finding": 0}, {"answers": 1, "passing": 0, "files": 1, "finding": 0}, {"answers": 2, "passing": 1, "files": 0, "finding": 1}, None]
        bare = all(set(x) == {"t", "state", "pieces", "accepted", "refused", "waiting", "kinds"} for x in rows)
        # P157a: the word "channel" is looked for in the answer and in the log's CREDITS lines, the channels' ids (c0de...)
        # in the answer and the whole log. The log's own CHANNEL tag (each client's "connected", "hello", "gone":
        # program-spec 16) names the engine's channel to its pages, not a piece of work, and failed the case at once
        log = e.log()
        text = json.dumps(g) + log
        said = json.dumps(g).lower() + "".join(x.lower() for x in log.splitlines() if " CREDITS " in x)
        quiet = "c0de" not in text and "channel" not in said
        asked = [x for x in pay_lines(e, "counts") if x != "dir pay counts"]
        report("CRD42", bool(ok_up and got == want and kinds == kwant and bare and quiet and len(set(asked)) == 3),
               f"the rows {got} (expected {want}); the kinds {kinds}; a row's fields closed {bare}; no channel in the answer or the log {quiet}; days whose lists were asked {sorted(set(asked))} (164.1, 164.2, WK-I1)")
        c.close()
    finally:
        e.close()


def crd43():
    """164.5 (WK-I2): a node with work not on is asked once and never again until it starts again; a node before v9.8y
    the same; `work` is null and the place is otherwise as before"""
    out = []
    for name, sc in (("work not on", {"w": True, "x": True, "y": True}), ("a node before v9.8y", {"w": True, "x": True}), ("a node before v9.8w", {})):
        e, c, ok_up = node_home(**sc)
        try:
            there(c)
            g = read(c, lambda r: r.get("confirmed") is not None)
            c.call("credits.watch")
            pay_script(e, say_once="balance")
            wait_for(lambda: len(pay_lines(e, "status")) >= 3, 8)
            n = len(pay_lines(e, "counts")) + len(pay_lines(e, "work"))
            g2 = get(c)
            out.append((name, ok_up and g.get("work", 0) is None and g2.get("work", 0) is None and g2.get("denied", 0) is None and n == 1 and "counts no work here" in e.log(), f"work {g2.get('work', 'absent')}, asked {n} time(s)"))
            c.close()
        finally:
            e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("CRD43", not bad, f"{len(out)} nodes that count no work: {bad or 'each asked once, work null'} (164.5, WK-I2)")


def crd44():
    """164.5 (WK-I3): an answer that does not read gives no rows for that reading and is asked again; a list that is cut
    (`more=`) gives its day no kinds; a state of a later node leaves its row out"""
    e, c, ok_up = node_home(w=True, x=True, y=True, work=WORK, counts_raw="COUNTS epoch=x channels=1\nok\n")
    try:
        there(c)
        g = read(c, lambda r: r.get("confirmed") is not None)
        none = g.get("work", 0) is None
        work2 = [dict(WORK[0], more=7), dict(WORK[1], state="later"), WORK[2]]
        c.call("credits.watch")   # P157a: as CRD39: the `work` event is said only at a line, and only a watched page brings one
        e.pay.pop("counts_raw", None)
        pay_script(e, work=work2, say_once="work")
        g2 = read(c, lambda r: isinstance(r.get("work"), list) and len(r["work"]) == 2)
        rows = g2.get("work") or []
        ok = ok_up and none and [x.get("state") for x in rows] == ["open", "done"] and rows[0].get("kinds") is None and isinstance(rows[1].get("kinds"), dict)
        report("CRD44", bool(ok), f"an answer of another form: work null {none}; then the rows {[(x.get('state'), x.get('kinds')) for x in rows]} (a cut list no kinds, a later state no row) (164.5, WK-I3)")
        c.close()
    finally:
        e.close()


def crd45():
    """164.5, section 151: a removed computer is asked nothing about work; the event `work` asks a reading; the events
    `params` and `evidence` ask none"""
    # P157a: the frame changed, the checks kept. The case watched the page and then wanted no `dir pay status` for 3 s,
    # but a watched page brings a reading every 30 s of the test's clock (1.5 s here; credits.inc, crn_look), and
    # fake_node.py says a `say_once` event only at a `dir pay` line, so the very reading that carried `params` broke
    # "quiet". Now no page watches while the three events are played: each rides the address check of a draft (a line
    # that asks no reading, as CRD24 does), so a status line after it can come from the event alone. The page watches
    # only for the last part (a removed computer: its readings ask nothing of work)
    e, c, ok_up = node_home(w=True, x=True, y=True, work=WORK)
    try:
        there(c)
        read(c, lambda r: isinstance(r.get("work"), list))
        wait_for(lambda: False, 1.0)
        n0 = len(pay_lines(e, "status"))
        said = []
        for word in ("params", "evidence"):
            pay_script(e, say_once=word)
            c.call("credits.send", {"to": A_PEER, "credits": 1000})   # its `dir pay check` line carries the event
            said.append("say_once" not in pay_now(e))
            wait_for(lambda: False, 1.5)
        quiet = len(pay_lines(e, "status")) == n0 and all(said)
        pay_script(e, say_once="work")
        c.call("credits.send", {"to": A_PEER, "credits": 1000})
        again = bool(wait_for(lambda: len(pay_lines(e, "status")) > n0, 6))
        pay_script(e, removed=True, say_once="removed")
        c.call("credits.send", {"to": A_PEER, "credits": 1000})
        g = read(c, lambda r: r.get("removed") is True)
        n1 = len(pay_lines(e, "counts")) + len(pay_lines(e, "work"))
        s1 = len(pay_lines(e, "status"))
        c.call("credits.watch")
        pay_script(e, say_once="balance")
        get(c)
        wait_for(lambda: False, 3.0)
        n2 = len(pay_lines(e, "counts")) + len(pay_lines(e, "work"))
        read_after = len(pay_lines(e, "status")) > s1   # the removed computer was read again, and asked nothing of work
        ok = ok_up and quiet and again and g.get("work", 0) is None and g.get("debt", 0) is None and n2 == n1 and read_after
        report("CRD45", bool(ok), f"`params` and `evidence` ask no reading {quiet} (both said {all(said)}); `work` asks one {again}; removed: work {g.get('work', 'absent')}, "
               f"no work question after it {n2 == n1} ({'read again' if read_after else 'NOT read again'}) (164.1, 164.5, 165.1)")
        c.close()
    finally:
        e.close()


def crd46():
    """165.1: the PAY line's debt in thousandths, rounded down; null with no reading; the confirmed figure is 0 under a debt"""
    e, c, ok_up = node_home(w=True, x=True, credits=0, sendable=0, confirming=0, held=0, debt=2500999)
    try:
        there(c)
        g = read(c, lambda r: r.get("debt") is not None)
        ok1 = ok_up and g.get("debt") == 2500 and g.get("confirmed") == 0 and g.get("can_send") == 0 and g.get("denied", 0) is None
        c.call("credits.watch")   # P157a: as CRD39: the `balance` event is said only at a line, and only a watched page brings one
        pay_script(e, debt=0, credits=5000000, sendable=5000000, say_once="balance")
        g2 = read(c, lambda r: r.get("debt") == 0)
        ok2 = g2.get("debt") == 0 and g2.get("confirmed") == 5000
        text = e.log()
        report("CRD46", bool(ok1 and ok2 and "2500" not in text), f"debt {g.get('debt')} (expected 2500), confirmed {g.get('confirmed')}; then debt {g2.get('debt')}; no figure in the log {'2500' not in text} (165.1, CRD-I7)")
        c.close()
    finally:
        e.close()


def crd47():
    """165.1: the WORK line's denied-own is `denied` when the node says it, null when the line has no such word"""
    out = []
    for name, sc, want in (("the later form, two turned down", {"denied_own": 2}, 2), ("the later form, none", {"denied_own": 0}, 0), ("v9.8y's line", {}, None)):
        e, c, ok_up = node_home(w=True, x=True, y=True, work=WORK, debt=1000000, **sc)
        try:
            there(c)
            g = read(c, lambda r: isinstance(r.get("work"), list))
            out.append((name, ok_up and g.get("denied", "absent") == want, f"{g.get('denied', 'absent')}"))
            c.close()
        finally:
            e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("CRD47", not bad, f"{len(out)} WORK lines: {bad or 'all as wanted'} (165.1)")


def l10_history():
    return [{"kind": "lab", "time": D0 - 9 * DAY, "amount": 60000000},
            {"kind": "repaid", "time": D0 - 5 * DAY + 100, "amount": 2000000},
            {"kind": "pool-in", "time": D0 - 4 * DAY + 50, "amount": 9000000},
            # P157a: the days of confirmation counted from today (W_NOW): E0 + 6 (15 Dec 2025) was behind the engine's
            # clock, so the day's row read "confirmed" (165.2, 150.1)
            {"kind": "pool-work", "time": D0 - 3 * DAY + 100, "amount": 1500000, "until": W_NOW + 5},
            {"kind": "pool-work", "time": D0 - 3 * DAY + 200, "amount": 2500999, "until": W_NOW + 6},
            {"kind": "pool-out", "time": D0 - 2 * DAY + 50, "amount": 9000000},
            {"kind": "pool-back", "time": D0 - 2 * DAY + 100, "amount": 700400},
            {"kind": "pool-back", "time": D0 - 2 * DAY + 200, "amount": 700700}]


def crd48():
    """165.2: the history's five newer kinds, said by words: a day's total given back, a day's total for the other
    kinds of work with the later day of confirmation, a repayment; the network's own account's two have no row"""
    e, c, ok_up = node_home(w=True, x=True, words10=True, history=l10_history())
    try:
        there(c)
        h = page(c, 20)
        items = (h.get("r") or {}).get("items") or []
        got = [(x.get("kind"), x.get("credits"), x.get("t"), x.get("state"), x.get("until")) for x in items]
        want = [("refund", 1401, (E0 - 2) * DAY, "confirmed", None), ("helped", 4000, (E0 - 3) * DAY, "confirming", (W_NOW + 6) * DAY), ("madeup", 2000, D0 - 5 * DAY + 100, "confirmed", None),
                ("test", 60000, D0 - 9 * DAY, "confirmed", None)]
        bare = all(set(x) <= {"t", "kind", "credits", "state", "until"} for x in items)
        text = json.dumps(h) + e.log()
        quiet = "pool" not in text and "repaid" not in text
        report("CRD48", bool(ok_up and got == want and bare and quiet), f"{got} (expected {want}); a row's fields closed {bare}; no word of the node in the answer or the log {quiet} (165.2)")
        c.close()
    finally:
        e.close()


def crd49():
    """165.2: the tree's node says those kinds as numbers: they stay skipped, the history is as before (an older node
    changes nothing); the stand-in file takes the three kinds as rows"""
    e, c, ok_up = node_home(w=True, x=True, history=l10_history())
    try:
        there(c)
        h = page(c, 20)
        kinds = [x.get("kind") for x in (h.get("r") or {}).get("items") or []]
        ok1 = ok_up and kinds == ["test"] and "skipped" in e.log()
        c.close()
    finally:
        e.close()
    rows = [{"t": D0 - DAY, "kind": "refund", "credits": 1401, "state": "confirmed"}, {"t": D0 - 2 * DAY, "kind": "helped", "credits": 4000, "state": "confirming", "until": D0 + 5 * DAY},
            {"t": D0 - 3 * DAY, "kind": "madeup", "credits": 2000, "state": "confirmed"}, {"t": D0 - 4 * DAY, "kind": "pool-back", "credits": 5, "state": "confirmed"}]
    e, c, ok_up2 = home(history=rows)
    try:
        k2 = [x.get("kind") for x in (hist(c).get("r") or {}).get("items") or []]
        ok2 = ok_up2 and k2 == ["refund", "helped", "madeup"]
        c.close()
    finally:
        e.close()
    report("CRD49", bool(ok1 and ok2), f"the kinds as numbers: {kinds} (expected the test credits alone); the stand-in file's rows: {k2} (the node's own word is no kind of it) (165.2)")


TESTS.update({"CRD42": crd42, "CRD43": crd43, "CRD44": crd44, "CRD45": crd45, "CRD46": crd46, "CRD47": crd47, "CRD48": crd48, "CRD49": crd49})


# round P151 (docs/program-spec.md 170, 171): written, not run
def zc_history():
    """mt-node v9.8zc's fields after id= (fake_node.py's "tails10"): a day of one kind of work, a day of two, a
    repayment that left a balance below zero, one that left none, one that left under a thousandth; a day given back
    after a second look"""
    return [{"kind": "lab", "time": D0 - 9 * DAY, "amount": 60000000},
            {"kind": "repaid", "time": D0 - 7 * DAY + 100, "amount": 1000000, "debt": 999},
            {"kind": "repaid", "time": D0 - 6 * DAY + 100, "amount": 1000000, "debt": 0},
            {"kind": "repaid", "time": D0 - 5 * DAY + 100, "amount": 2000000, "debt": 2500999},
            {"kind": "pool-work", "time": D0 - 4 * DAY + 100, "amount": 1000000, "until": E0 + 5, "of": "relay"},
            {"kind": "pool-work", "time": D0 - 4 * DAY + 200, "amount": 1000000, "until": E0 + 5, "of": "directory"},
            {"kind": "pool-work", "time": D0 - 3 * DAY + 100, "amount": 1500000, "until": E0 + 5, "of": "seeding", "worth": 1777777},
            {"kind": "pool-work", "time": D0 - 3 * DAY + 200, "amount": 2500999, "until": E0 + 6, "of": "seeding", "worth": 2888888},
            {"kind": "pool-back", "time": D0 - 2 * DAY + 100, "amount": 700400, "exam": "decoy", "m": 3},
            {"kind": "pool-back", "time": D0 - 2 * DAY + 200, "amount": 700700, "exam": "idle", "m": 2}]


def crd50():
    """170 (HK-I1, HK-I2): a day's total for one kind of other work says which (`of`), a day of two kinds says none; a
    repayment says what was left below zero in thousandths, 0 when none, nothing under a thousandth; a row holds
    nothing else of the entry"""
    e, c, ok_up = node_home(w=True, x=True, words10=True, tails10=True, history=zc_history())
    try:
        there(c)
        h = page(c, 20)
        items = (h.get("r") or {}).get("items") or []
        got = [(x.get("kind"), x.get("credits"), x.get("of"), x.get("left")) for x in items]
        want = [("refund", 1401, None, None), ("helped", 4000, "files", None), ("helped", 2000, None, None), ("madeup", 2000, None, 2500), ("madeup", 1000, None, 0), ("madeup", 1000, None, None),
                ("test", 60000, None, None)]
        closed = all(set(x) <= {"t", "kind", "credits", "state", "until", "of", "left"} for x in items)
        report("CRD50", bool(ok_up and got == want and closed), f"{got} (expected {want}); a row's fields closed {closed} (170)")
        c.close()
    finally:
        e.close()


def crd51():
    """170.3 (HK-I1): exam=, a channel, a day of work, a worth and the node's own words of the kinds reach neither an
    answer nor the log; a node that says no such fields gives the rows as before (CRD48's)"""
    e, c, ok_up = node_home(w=True, x=True, words10=True, tails10=True, history=zc_history())
    try:
        there(c)
        h = page(c, 20)
        text = json.dumps(h) + json.dumps(get(c)) + e.log()
        hidden = not any(x in text for x in ("decoy", "idle", "exam", "c" * 32, "1777777", "2888888", "seeding", "relay", "directory", "wepoch", "pool"))
        c.close()
    finally:
        e.close()
    e, c, ok_up2 = node_home(w=True, x=True, words10=True, history=l10_history())
    try:
        there(c)
        items = (page(c, 20).get("r") or {}).get("items") or []
        bare = all("of" not in x and "left" not in x for x in items) and [x.get("kind") for x in items] == ["refund", "helped", "madeup", "test"]
        c.close()
    finally:
        e.close()
    report("CRD51", bool(ok_up and ok_up2 and hidden and bare), f"none of the entry's other fields in an answer or the log {hidden}; a node that says none of them: the rows as before {bare} (170.3)")


def denied_rows(*rows):
    return [{"why": w, "time": t, "id": "%032x" % (0xd0 + i)} for i, (w, t) in enumerate(rows)]   # test ids, no ticket's


def crd52():
    """171 (DO-I1, DO-I3): the node's own denied tickets as `denied_own`: a reason once with its newest time, the newest
    first, the rows older than 7 days left out, a number as `other`; no id, limit or day in an answer or the log; asked
    once after a start, again at the event `denied`, again when the WORK line counts more than the rows held"""
    now = int(time.time())
    rows = denied_rows(("debt", now - 9 * DAY), ("debt", now - 3 * DAY), ("removed", now - 2 * DAY), ("debt", now - DAY), ("7", now - 3600))
    e, c, ok_up = node_home(w=True, x=True, y=True, work=WORK, debt=1000000, denied_own=5, denied_rows=rows)
    try:
        there(c)
        g = read(c, lambda r: isinstance(r.get("denied_own"), list))
        got = [(x.get("why"), x.get("t")) for x in g.get("denied_own") or []]
        want = [("other", now - 3600), ("debt", now - DAY), ("removed", now - 2 * DAY)]
        closed = all(set(x) == {"why", "t"} for x in g.get("denied_own") or [])
        c.call("credits.watch")
        wait_for(lambda: False, 2.0)
        n1 = len(pay_lines(e, "denied own"))
        pay_script(e, say_once="denied")
        get(c)
        n2 = wait_for(lambda: len(pay_lines(e, "denied own")) == n1 + 1, 10)
        pay_script(e, denied_own=6, denied_rows=rows + denied_rows(("removed", now - 60)), say_once="work")
        get(c)
        g3 = read(c, lambda r: (r.get("denied_own") or [{}])[0].get("why") == "removed")
        n3 = len(pay_lines(e, "denied own"))
        text = json.dumps(g) + json.dumps(g3) + e.log()
        quiet = not any(x in text for x in ("%032x" % 0xd0, "%032x" % 0xd4, "5000000", "20431", "20430", "DENIEDOWN", "ticket"))
        ok = ok_up and got == want and closed and n1 == 1 and bool(n2) and n3 == n1 + 2 and (g3.get("denied_own") or [{}])[0].get("t") == now - 60 and quiet
        report("CRD52", bool(ok), f"{got} (expected {want}); fields closed {closed}; asked {n1} time(s) after the start, once more at the event {bool(n2)}, once more above the rows held ({n3} in all); "
               f"no id, limit or day in an answer or the log {quiet} (171)")
        c.close()
    finally:
        e.close()


def crd53():
    """171.2 (DO-I2, DO-I4): a node with no such line, and one whose options are off, are asked once and not again until
    they start again: `denied_own` stays null and the rest of the reading is as before; a node whose WORK line does not
    count them is never asked; a removed computer is never asked"""
    out = []
    for name, sc, want_n in (("a node before the line", {"denied_own": 2}, 1), ("the options off", {"denied_own": 2, "zc": True}, 1), ("a WORK line with no count", {"denied_rows": denied_rows(("debt", 1))}, 0),
                             ("a removed computer", {"denied_own": 2, "denied_rows": denied_rows(("debt", 1)), "removed": True}, 0)):
        e, c, ok_up = node_home(w=True, x=True, y=True, work=WORK, debt=1000000, **sc)
        try:
            there(c)
            g = read(c, lambda r: isinstance(r.get("work"), list) or r.get("removed"))
            c.call("credits.watch")
            pay_script(e, say_once="denied")
            get(c)
            wait_for(lambda: False, 2.5)
            pay_script(e, say_once="work")
            get(c)
            wait_for(lambda: False, 2.5)
            g = get(c)
            n = len(pay_lines(e, "denied own"))
            out.append((name, ok_up and n == want_n and g.get("denied_own", "absent") is None and (sc.get("removed") or g.get("debt") == 1000), f"asked {n} time(s) (expected {want_n}), denied_own {g.get('denied_own', 'absent')}"))
            c.close()
        finally:
            e.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("CRD53", not bad, f"{len(out)} nodes: {bad or 'each asked as expected, denied_own null, the reading as before'} (171.2)")


TESTS.update({"CRD50": crd50, "CRD51": crd51, "CRD52": crd52, "CRD53": crd53})

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
