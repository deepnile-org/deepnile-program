#!/usr/bin/env python3
"""My computers, the engine's half (docs/program-spec.md 132, round P134): DV1-DV11 with test_profile's engine and
fake_node.py's `dir owner` lines (directory-spec 3b.9), scripted by MARKDIR/devices.json. Every key and name here is
the suite's own; this computer's own name is never printed (its length only).

    python tools/engine/test/test_devices.py [DV1 ...]
"""
import glob
import hashlib
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import report, run, wait_for  # noqa: E402
from histseal_ref import ed_pub  # noqa: E402
from test_pair import H_SEED, N_SEED, err, home_keys, keyfile, new_keys, newest, owner_text, up  # noqa: E402
from test_profile import agree, engine, node_state  # noqa: E402

SELF = ed_pub(H_SEED).hex()
MAC = ed_pub(hashlib.sha256(b"P134 a second computer").digest()).hex()
LAP = ed_pub(hashlib.sha256(b"P134 a third computer").digest()).hex()
NEWK = ed_pub(N_SEED).hex()
MAC_NAME = "Lab Mac عربي"
LAP_NAME = "Old laptop"


def q(s):
    return urllib.parse.quote(s, safe="") if s else "-"


def stat(parts):
    return json.dumps({"v": 1, "parts": parts}, separators=(",", ":")).encode().hex()


def dev(key, name="", system="", home=0, self_=0, since=1765000000, revoked=0, gone=0, up_=0, seen=-1, st="-", rec=None, rec_heard=None, rec_by=None):
    """a DEVICE line; rec (and rec_heard) given: mt-node v9.8t's two fields at its end (directory-spec 3b.11, round 961):
    the made time of the owner's record that computer said it holds (0 not known), the seconds since it said so (-1 with
    0; 0 on this computer's own line). Without them the line is an older node's."""
    line = (f"DEVICE {key} seq=1 since={since} home={home} self={self_} revoked={revoked} gone={gone} up={up_} "
            f"seen={seen} name={q(name)} system={q(system)} stat={st}")
    if rec is not None:
        line += f" rec={rec} rec-heard={(0 if self_ else 30) if rec_heard is None and rec else (-1 if rec_heard is None else rec_heard)}"
    if rec_by is not None:   # mt-node v9.8v's last field (directory-spec 3b.11, round 965; program-spec 149.5): own | kept | told | -
        line += f" rec-by={rec_by}"
    return line


def stat_rec(rec):
    """a stat that says its program's record time alone (P142's `rec`)"""
    return json.dumps({"v": 1, "parts": [], "rec": rec}, separators=(",", ":")).encode().hex()


def script(e, **sc):
    fn = os.path.join(e.marks, "devices.json")
    with open(fn + ".w", "w", encoding="utf-8") as f:
        json.dump(sc, f)
    os.replace(fn + ".w", fn)


def taken(e):
    out = []
    for fn in sorted(glob.glob(os.path.join(e.marks, "node-owner-*.txt"))):
        with open(fn, encoding="utf-8") as f:
            out += [json.loads(x)["line"] for x in f if x.strip()]
    return out


def friends(e):
    try:
        with open(os.path.join(e.data, "keys", "friends.txt"), encoding="utf-8") as f:
            return f.read().split()
    except OSError:
        return None


def lst(c):
    return c.call("device.list").get("r") or {}


def known(c, n=None, timeout=10):
    """device.list once the node's answer is in (and holds n computers)"""
    out = {}

    def ok():
        out.clear()
        out.update(lst(c))
        return out.get("known") and (n is None or len(out.get("devices", [])) == n)
    wait_for(ok, timeout)
    return dict(out)


def home(lines=None, **sc):
    """the home, its node up with --owner-key, the script written before the engine starts"""
    def pre(e):
        home_keys(e)
        script(e, lines=lines if lines is not None else [dev(SELF, home=1, self_=1, up_=1, seen=0)], **sc)
    return up(True, pre)


def joined(lines, **sc):
    def pre(e):
        new_keys(e)
        keyfile(e, "device.key.owner", owner_text().encode())
        script(e, lines=lines, **sc)
    return up(False, pre)


THREE = [dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0, since=1765000000,
             st=stat([{"model": "35B", "held": 3, "of": 10}])),
         dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=4, since=1765000100, st=stat([{"model": "35B", "held": 4, "of": 10, "at": [3, 4, 5, 6]}])),
         dev(LAP, LAP_NAME, "Ubuntu 24.04", seen=700, since=1765000050, st=stat([{"model": "35B", "held": 2, "of": 10, "at": [7, 7]}]))]


def dv1():
    e, c, ok_up = home()
    try:
        r = known(c, 1)
        d = (r.get("devices") or [{}])[0]
        named = wait_for(lambda: any(x.startswith("dir owner name " + SELF + " ") for x in taken(e)), 10)
        line = next((x for x in taken(e) if x.startswith("dir owner name ")), "")
        w = line.split(" ")
        once = sum(1 for x in taken(e) if x.startswith("dir owner name ")) == 1
        wait_for(lambda: (lst(c).get("devices") or [{}])[0].get("name"), 10)   # asked again after the name was given
        r2 = known(c, 1)
        d2 = (r2.get("devices") or [{}])[0]
        idn = ((c.call("id.get").get("r") or {}).get("device") or {}).get("name")
        ok = (ok_up and r.get("home") is True and r.get("removed") is False and d.get("state") == "here" and d.get("home") is True
              and d.get("id") == SELF[:16] and bool(named) and len(w) == 6 and w[4] not in ("", "-") and once
              and bool(d2.get("name")) and idn == d2.get("name"))
        report("DV1", ok, f"up {ok_up}; one row here/home {d.get('state')}/{d.get('home')}, id the key's first 16 {d.get('id') == SELF[:16]}; "
               f"the engine named it once {bool(named)}/{once} (a name of {len(urllib.parse.unquote(w[4])) if len(w) == 6 else 0} characters); "
               f"the next list holds it {bool(d2.get('name'))}; id.get's device.name the same {idn == d2.get('name')}")
        c.close()
    finally:
        e.close()


def dv2():
    e, c, ok_up = home(THREE)
    try:
        known(c, 3)
        wait_for(lambda: (lst(c).get("devices") or [{}])[0].get("parts") == [], 15)   # this computer's own stat made (P134b)
        r = known(c, 3)
        ds = r.get("devices") or []
        ids = [d.get("id") for d in ds]
        seen = [d.get("seen") for d in ds]
        states = [d.get("state") for d in ds]
        names = [d.get("name") for d in ds]
        parts = [d.get("parts") for d in ds]
        fr = wait_for(lambda: friends(e) == [SELF, MAC, LAP] or friends(e) == [SELF, LAP, MAC], 10)
        whole = any(len(d.get("id", "")) != 16 for d in ds) or SELF in json.dumps(r)
        ok = (ok_up and ids == [SELF[:16], LAP[:16], MAC[:16]] and states == ["here", "offline", "online"]
              and names == ["This PC", LAP_NAME, MAC_NAME] and parts[0] == [] and parts[1] == [{"model": "35B", "held": 2, "of": 10}]
              and parts[2] == [{"model": "35B", "held": 4, "of": 10, "at": [3, 4, 5, 6]}] and seen == [None, 700, None] and bool(fr) and (friends(e) or [None])[0] == SELF and not whole)
        report("DV2", ok, f"up {ok_up}; the order this, then by since {ids == [SELF[:16], LAP[:16], MAC[:16]]}; states {states}; names as the records {names == ['This PC', LAP_NAME, MAC_NAME]}; "
               f"parts {parts} (this one's the engine's own, a doubled part's list dropped); seen {seen}; the friends file the three keys, this one first {bool(fr)}; a whole key in the answer {whole}")
        c.close()
    finally:
        e.close()


def dv3():
    e, c, ok_up = home(THREE)
    try:
        known(c, 3)
        new = "Mac في المكتب"
        r = c.call("device.rename", {"id": MAC[:16], "name": "  " + new + " "})
        got = next((x for x in taken(e) if x.startswith("dir owner name " + MAC + " ")), "")
        want = "dir owner name %s %s %s" % (MAC, q(new), q("macOS 26.6"))
        shown = wait_for(lambda: any(d.get("id") == MAC[:16] and d.get("name") == new for d in lst(c).get("devices", [])), 10)
        empty = err(c.call("device.rename", {"id": MAC[:16], "name": "   "}))
        unknown = (c.call("device.rename", {"id": "00" * 8, "name": "x"}).get("err") or {}).get("code")
        badid = err(c.call("device.rename", {"id": "abc", "name": "x"}))
        n_before = len(taken(e))
        script(e, lines=THREE, name="bad: no")
        refused = (c.call("device.rename", {"id": LAP[:16], "name": "y"}).get("err") or {}).get("code")
        ok = (ok_up and r.get("ok") and got == want and bool(shown) and empty == ("bad_request", "name") and unknown == "not_found"
              and badid == ("bad_request", "id") and refused == "not_ready" and len(taken(e)) > n_before)
        report("DV3", ok, f"rename ok {r.get('ok')}; the node got the encoded name and the record's system {got == want}; the list shows it {bool(shown)}; "
               f"an empty name {empty}; an unknown id {unknown}; a short id {badid}; the node's refusal {refused}")
        c.close()
    finally:
        e.close()
    e, c, ok_up = joined([dev(SELF, "Home", "Windows 11", home=1, since=1765000000), dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0, since=1765000200)])
    try:
        r = known(c, 2)
        j = err(c.call("device.rename", {"id": SELF[:16], "name": "x"}))
        sent = [x for x in taken(e) if x.startswith("dir owner name ")]
        ok = ok_up and r.get("home") is False and j == ("not_available", "not_home") and not sent
        report("DV3b", ok, f"a joined computer: home {r.get('home')}; rename {j}; a name line sent to the node: {len(sent)}")
        c.close()
    finally:
        e.close()


def dv4():
    e, c, ok_up = home(THREE)
    try:
        known(c, 3)
        wait_for(lambda: MAC in (friends(e) or []), 10)
        r = c.call("device.remove", {"id": MAC[:16]})
        at_answer = friends(e)
        got = [x for x in taken(e) if x.startswith("dir owner revoke ")]
        row = wait_for(lambda: next((d for d in lst(c).get("devices", []) if d.get("id") == MAC[:16] and d.get("state") == "removed"), None), 10) or {}
        last = (lst(c).get("devices") or [{}])[-1].get("id")
        again = c.call("device.remove", {"id": MAC[:16]})
        self_ = err(c.call("device.remove", {"id": SELF[:16]}))
        unknown = (c.call("device.remove", {"id": "11" * 8}).get("err") or {}).get("code")
        script(e, lines=[x for x in THREE], revoke="bad: no")
        refused = (c.call("device.remove", {"id": LAP[:16]}).get("err") or {}).get("code")
        kept = LAP in (friends(e) or [])
        ok = (ok_up and r.get("ok") and got == ["dir owner revoke " + MAC] and at_answer is not None and MAC not in at_answer and SELF in at_answer
              and row.get("told") is False and last == MAC[:16] and again.get("ok") and len([x for x in taken(e) if x.startswith("dir owner revoke " + MAC)]) == 1
              and self_ == ("not_available", "self") and unknown == "not_found" and refused == "not_ready" and kept)
        report("DV4", ok, f"remove ok {r.get('ok')}; the node got one revoke of that key {got == ['dir owner revoke ' + MAC]}; out of the friends file at the answer "
               f"{at_answer is not None and MAC not in at_answer}; its row removed, told {row.get('told')}, last {last == MAC[:16]}; again {again.get('ok')} with no second line; "
               f"this computer {self_}; unknown {unknown}; the node's refusal {refused}, that key kept in the file {kept}")
        c.close()
    finally:
        e.close()
    e, c, ok_up = joined([dev(SELF, "Home", "Windows 11", home=1, since=1765000000), dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0, since=1765000200)])
    try:
        known(c, 2)
        j = err(c.call("device.remove", {"id": SELF[:16]}))
        sent = [x for x in taken(e) if x.startswith("dir owner revoke ")]
        fr = friends(e)
        ok = ok_up and j == ("not_available", "not_home") and not sent and fr == [NEWK, SELF]
        report("DV4b", ok, f"a joined computer: remove {j}; a revoke sent: {len(sent)}; its friends file its own key, then the home's {fr == [NEWK, SELF]}")
        c.close()
    finally:
        e.close()


def dv5():
    e, c, ok_up = home(THREE[:2])
    try:
        r = known(c, 2)
        looked = wait_for(lambda: "dir owner look" in taken(e), 10)
        first = len(c.events)
        script(e, lines=THREE)
        # the fake node says `owner devices` when a name is taken: rename this computer's own row to make the event
        c.call("device.rename", {"id": SELF[:16], "name": "This PC 2"})
        got = wait_for(lambda: next((m["d"] for m in c.events[first:] if m.get("ev") == "device.list" and len(m["d"].get("devices", [])) == 3), None)
                       or c.wait_event(lambda x: False, 0.1), 10)
        sub = c.call("device.list")
        n1 = len([m for m in c.events if m.get("ev") == "device.list"])
        ok = ok_up and len(r.get("devices", [])) == 2 and bool(looked) and bool(got) and sub.get("ok") and n1 >= 1
        report("DV5", ok, f"the watch: look sent {bool(looked)}; after the node's event a device.list event with three computers {bool(got)}; events {n1}")
        c.close()
    finally:
        e.close()


def dv6():
    def pre(e):
        home_keys(e)
        os.makedirs(os.path.join(e.data, "keys"), exist_ok=True)
        with open(os.path.join(e.data, "keys", "friends.txt"), "w", encoding="utf-8", newline="") as f:
            f.write(SELF + "\n" + MAC + "\n")
        script(e, raw="")       # a node that answers nothing to the list
    e, c, ok_up = up(True, pre)
    try:
        r = lst(c)
        wait_for(lambda: False, 1.0)
        r2 = lst(c)
        fr = friends(e)
        ren = (c.call("device.rename", {"id": SELF[:16], "name": "x"}).get("err") or {}).get("code")
        ok = (ok_up and r.get("known") is False and r2.get("known") is False and len(r2.get("devices", [])) == 1 and r2["devices"][0].get("state") == "here"
              and fr == [SELF, MAC] and ren == "not_ready")
        report("DV6", ok, f"no answer: known {r2.get('known')}, this computer alone {len(r2.get('devices', []))}; the file's other key kept {fr == [SELF, MAC]} (DV-I5); rename {ren}")
        c.close()
    finally:
        e.close()


def dv7():
    out = []
    for name, raw in (("an older node", "bad: dir want|drop MODELHEX FIRST LAST | dir invite FILE\n"),
                      ("a cut answer", THREE[0] + "\n" + THREE[1] + "\n"),
                      ("a count that differs", THREE[0] + "\nok 2\n"),
                      ("a line that is no DEVICE", THREE[0] + "\nHELLO\nok 1\n")):
        def pre(e, raw=raw):
            home_keys(e)
            script(e, raw=raw)
        e, c, ok_up = up(True, pre)
        try:
            wait_for(lambda: "dir owner devices was of another form" in e.log(), 8)
            r = lst(c)
            said = e.log().count("dir owner devices was of another form")   # the recovery look says its own line (section 135)
            out.append((name, ok_up and r.get("known") is False and said == 1))
            c.close()
        finally:
            e.close()

    def pre(e):
        home_keys(e)
        script(e, raw=THREE[0] + "\nDEVICE zz seq=1 name=x\n" + THREE[1] + "\nok 3\n")
    e, c, ok_up = up(True, pre)
    try:
        r = known(c, 2)
        out.append(("a line with a bad key skipped", ok_up and len(r.get("devices", [])) == 2 and "skipped" in e.log()))
        c.close()
    finally:
        e.close()
    report("DV7", all(x[1] for x in out), "; ".join(f"{n}: {'as written' if v else 'NOT'}" for n, v in out))


def dv8():
    e, c, ok_up = joined([dev(SELF, "Home", "Windows 11", home=1, since=1765000000),
                          dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0, since=1765000200, revoked=1765100000)], revoked=True)
    try:
        r = known(c, 2)
        st = ((c.call("id.get").get("r") or {}).get("owner") or {}).get("state")
        fr = wait_for(lambda: friends(e) == [NEWK], 10)
        ok = ok_up and r.get("removed") is True and st == "removed" and bool(fr)
        report("DV8", ok, f"this computer removed: removed {r.get('removed')}; id.get's owner.state {st}; the friends file its own key alone {bool(fr)}")
        c.close()
    finally:
        e.close()


def dv9():
    e, c, ok_up = home(THREE)
    try:
        known(c, 3)
        got = wait_for(lambda: next((x for x in taken(e) if x.startswith("dir owner stat ")), None), 15) or ""
        try:
            j = json.loads(bytes.fromhex(got.split(" ")[3]).decode())
        except (ValueError, IndexError):
            j = None
        n = len([x for x in taken(e) if x.startswith("dir owner stat ")])
        ok = ok_up and j == {"v": 1, "parts": []} and n == 1
        report("DV9", ok, f"the stat given at the node's start: {j} (this suite's engine holds no model), sent {n} time(s)")
        c.close()
    finally:
        e.close()


def dv10():
    def pre(e):
        home_keys(e)
        script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)])
    e, _ = engine("normal", start=False)
    pre(e)
    e.start()
    c = e.chan()
    agree(c)
    try:
        c.call("offer.set", {"on": False})       # before the owner key: the node's next start is without --open
        r = c.call("id.owner.new")
        ok_up = bool(r.get("ok")) and bool(wait_for(lambda: "--owner-key" in newest(e).get("argv", []) and node_state(c) == "up", 20))
        known(c, 1)
        at0 = newest(e).get("at")
        open0 = "--open" in newest(e).get("argv", [])
        n_log = e.log().count("its --open follows")
        script(e, lines=THREE)
        c.call("device.rename", {"id": SELF[:16], "name": "This PC"})     # the fake node's event: the list asked again
        again = wait_for(lambda: newest(e).get("at") != at0 and node_state(c) == "up", 30)
        open1 = "--open" in newest(e).get("argv", [])
        at1 = newest(e).get("at")
        c.call("offer.set", {"on": True})        # sharing alone starts nothing again here
        wait_for(lambda: False, 1.5)
        quiet = newest(e).get("at") == at1
        ok = ok_up and not open0 and n_log == 0 and bool(again) and open1 and e.log().count("its --open follows") == 1 and quiet
        if not ok:
            print(" | ".join(x for x in e.log().splitlines() if "DEVICES" in x or "FRIENDS" in x or "mt-node" in x)[-1500:])
        report("DV10", ok, f"sharing off, one computer: --open {open0}; a second computer in the list: the node started again {bool(again)}, its line holds --open {open1}; sharing turned on after it starts nothing again {quiet}")
        c.close()
    finally:
        e.close()


def dv11():
    e, c, ok_up = home(THREE)
    try:
        known(c, 3)
        c.call("device.rename", {"id": MAC[:16], "name": "Renamed Mac"})
        c.call("device.remove", {"id": LAP[:16]})
        wait_for(lambda: False, 0.5)
        log = e.log()
        d = c.call("diag.make")
        text = log + json.dumps(d, ensure_ascii=False)
        leaks = [n for n, v in (("the Mac's key", MAC), ("the laptop's key", LAP), ("a key's first 16", MAC[:16]), ("a name", MAC_NAME), ("a name", LAP_NAME),
                                ("the new name", "Renamed Mac"), ("an encoded name", q(MAC_NAME))) if v in text]
        ok = ok_up and not leaks and "DEVICES" in log
        report("DV11", ok, f"the log and the diagnostics file after a list, a rename and a remove: {leaks or 'no key and no name'} (DV-I4); the log's own lines there {'DEVICES' in log}")
        c.close()
    finally:
        e.close()


def dv12():
    """P142: the real node's refusals of name and revoke (they begin `bad:`), each as the engine's own answer"""
    out = []
    e, c, ok_up = home(THREE)
    try:
        known(c, 3)
        script(e, lines=[THREE[0], THREE[1]])               # the node no longer holds the third (the engine's list still does)
        gone = (c.call("device.rename", {"id": LAP[:16], "name": "y"}).get("err") or {}).get("code")
        gone2 = (c.call("device.remove", {"id": LAP[:16]}).get("err") or {}).get("code")
        again = wait_for(lambda: len(lst(c).get("devices", [])) == 2, 10)
        out.append(("not one of this owner's computers", ok_up and gone == "not_found" and gone2 == "not_found" and bool(again), f"rename {gone}, remove {gone2}; the list asked again and now two {bool(again)}"))
        script(e, lines=THREE, home=False)
        nh = err(c.call("device.rename", {"id": MAC[:16], "name": "y"}))
        nh2 = err(c.call("device.remove", {"id": MAC[:16]}))
        out.append(("a node without the owner's key", nh == ("not_available", "not_home") and nh2 == ("not_available", "not_home"), f"rename {nh}, remove {nh2}"))
        script(e, lines=THREE, name="bad: a removed computer is not renamed", revoke="bad: the record was not made")
        rm = err(c.call("device.rename", {"id": MAC[:16], "name": "y"}))
        nm = (c.call("device.remove", {"id": MAC[:16]}).get("err") or {}).get("code")
        raw = "not renamed" in json.dumps(rm) or "bad:" in json.dumps(rm)
        out.append(("a removed computer renamed; a record not made", rm[0] == "not_found" and nm == "not_ready" and not raw, f"rename {rm}, remove {nm}; the node's words in an answer {raw}"))
        c.close()
    finally:
        e.close()
    report("DV12", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out))


def dv13():
    """P142: `ok 0`, or a list that names no computer as this one, is not this owner's list: not known, the friends file kept"""
    out = []
    for name, lines in (("ok 0", []), ("no line says self", [dev(SELF, "This PC", "Windows 11", home=1, up_=1, seen=0), dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=4)])):
        def pre(e, lines=lines):
            home_keys(e)
            os.makedirs(os.path.join(e.data, "keys"), exist_ok=True)
            with open(os.path.join(e.data, "keys", "friends.txt"), "w", encoding="ascii", newline="\n") as f:
                f.write(SELF + "\n" + LAP + "\n")
            script(e, lines=lines)
        e, c, ok_up = up(True, pre)
        try:
            wait_for(lambda: any(x == "dir owner devices" for x in taken(e)), 10)
            wait_for(lambda: False, 1.0)
            r = lst(c)
            kept = friends(e)
            out.append((name, ok_up and r.get("known") is False and kept == [SELF, LAP], f"known {r.get('known')}, the friends file as it was {kept == [SELF, LAP]}"))
            c.close()
        finally:
            e.close()
    report("DV13", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out))


def dv14():
    """P144 (135.4): which computers hold older words, from the node's rec first; the stats' guess where the node says nothing"""
    out = []
    T0, T1 = 1765000000, 1765100000
    # the Mac's node word says older while its program's stat says newer: the node's word is the one shown; the laptop
    # was not heard by this node (rec=0) and its program said nothing in its stat: nothing is said of it
    lines = [dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0, rec=T1),
             dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=4, since=1765000100, st=stat_rec(T1 + 500), rec=T0),
             dev(LAP, LAP_NAME, "Ubuntu 24.04", seen=700, since=1765000050, rec=0)]
    e, c, ok_up = home(lines)
    try:
        r = known(c, 3)
        by = {d.get("name"): d.get("words") for d in r.get("devices", [])}
        out.append(("the node's word against a stat that says the opposite", ok_up and by.get(MAC_NAME) == "old", f"the Mac's row says {by.get(MAC_NAME)!r}"))
        out.append(("rec=0 and no stat: not known", by.get(LAP_NAME) is None, f"the laptop's row says {by.get(LAP_NAME)!r}"))
        # device.list is watched from here on: the list is asked again by the watch's own clock
        script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0, rec=T0),
                         dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=4, since=1765000100, rec=T1),
                         dev(LAP, LAP_NAME, "Ubuntu 24.04", up_=1, seen=3, since=1765000050, rec=T0)])
        got = wait_for(lambda: {d.get("name"): d.get("words") for d in lst(c).get("devices", [])}.get(MAC_NAME) == "new", 20)
        by2 = {d.get("name"): d.get("words") for d in lst(c).get("devices", [])}
        out.append(("this computer is the one behind; another the same", bool(got) and by2.get(LAP_NAME) == "same", f"the Mac {by2.get(MAC_NAME)!r}, the laptop {by2.get(LAP_NAME)!r}"))
        script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0), dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=4, since=1765000100)])
        gone = wait_for(lambda: "words" not in (([d for d in lst(c).get("devices", []) if d.get("name") == MAC_NAME] or [{"words": 1}])[0]), 20)
        out.append(("an older node's lines (no field), no stat", bool(gone), "the Mac's row carries no words"))
        c.close()
    finally:
        e.close()
    report("DV14", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out))


def own_keys(e):
    """section 146: the member's file of its owner's keys, its lines; None when there is no file"""
    try:
        with open(os.path.join(e.data, "keys", "own-keys.txt"), encoding="utf-8") as f:
            return f.read().split()
    except OSError:
        return None


def dv15():
    """146.1: the file after the node's list: the owner's other computers that are not removed, never this one's own
    key; a removal takes its key out before the answer (OK-I1, OK-I4)"""
    lines = THREE + [dev(NEWK, "Gone", "Linux", revoked=1765000300, gone=1, since=1765000010)]
    e, c, ok_up = home(lines)
    try:
        known(c, 4)
        first = wait_for(lambda: sorted(own_keys(e) or []) == sorted([MAC, LAP]), 10)
        got = own_keys(e)
        r = c.call("device.remove", {"id": MAC[:16]})
        at_answer = own_keys(e)
        fr = friends(e)
        ok = (ok_up and bool(first) and SELF not in (got or []) and NEWK not in (got or []) and r.get("ok") and at_answer == [LAP] and fr is not None and SELF in fr)
        report("DV15", ok, f"the file holds the two other computers {bool(first)}, not this computer's own key {SELF not in (got or [])}, not the removed one's {NEWK not in (got or [])}; "
               f"after device.remove the removed key is out at the answer {at_answer == [LAP]} (146.1, OK-I1, OK-I4)")
        c.close()
    finally:
        e.close()


def dv16():
    """146.1: no owner: no file is made (OK-I3); the list not known: the file's bytes stay (OK-I2)"""
    e, _ = engine("normal", start=False)
    home_keys(e)
    e.start()
    try:
        c = e.chan()
        agree(c)
        wait_for(lambda: node_state(c) == "up", 15)
        wait_for(lambda: False, 1.0)
        none = own_keys(e) is None
        c.close()
    finally:
        e.close()

    # P157d: this half wrote the file before the engine's start on a computer with no owner yet (home_keys alone: the
    # owner is made by up()'s id.owner.new), and 146.1 writes the file of a computer with no owner empty at once, so
    # OK-I2 was never reached (P156: "kept False"; and with `and` the list was then never asked, so "now" failed after
    # it). OK-I2 is a run of a computer that HAS its owner: a home made by a first run, then the engine started again on
    # the same folder with a node that answers nothing to the list
    e, c, ok_up = home([dev(SELF, home=1, self_=1, up_=1, seen=0), dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=0)])
    try:
        known(c, 2)
        had = wait_for(lambda: own_keys(e) == [MAC], 10)
        c.close()
        e.quit()
        script(e, raw="")       # a node that answers nothing to the list
        e.start()
        c = e.chan()
        again = wait_for(lambda: node_state(c) == "up", 20)
        wait_for(lambda: False, 1.5)
        kept = bool(had) and bool(again) and own_keys(e) == [MAC] and lst(c).get("known") is False
        script(e, lines=[dev(SELF, home=1, self_=1, up_=1, seen=0), dev(LAP, LAP_NAME, "Ubuntu 24.04", up_=1, seen=0)])
        lst(c)                  # (the list watched: asked again until it comes)
        now = wait_for(lambda: own_keys(e) == [LAP], 40 * e.scale + 10)
        c.close()
    finally:
        e.close()
    report("DV16", none and ok_up and kept and bool(now), f"a computer with no owner: no file {none}; the node silent after the engine's restart: the file's key kept {kept}; the list known: the file is the list's {bool(now)} (OK-I2, OK-I3)")


def dv17():
    """146.2: a member started before this computer had an owner has no MT_BLOCK_OWN_KEYS; when the owner comes it is
    started again and has it, naming the file"""
    import test_profile as TP
    e, p = engine("normal", member="normal", start=False)
    home_keys(e)
    script(e, lines=[dev(SELF, home=1, self_=1, up_=1, seen=0), dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=0)])
    e.start()
    try:
        c = e.chan()
        wait_for(lambda: node_state(c) == "up", 15)
        agree(c)
        wait_for(lambda: TP.member_up(c), 30)
        env = lambda m: {TP.norm(k): v for k, v in m["env"].items()}   # noqa: E731
        before = TP.mstarts(e)
        none = bool(before) and all(TP.norm("MT_BLOCK_OWN_KEYS") not in env(m) for m in before)
        r = c.call("id.owner.new")
        again = wait_for(lambda: any(TP.norm("MT_BLOCK_OWN_KEYS") in env(m) for m in TP.mstarts(e)), 40)
        last = env(TP.mstarts(e)[-1])
        path = last.get(TP.norm("MT_BLOCK_OWN_KEYS"), "")
        want = os.path.join(e.data, "keys", "own-keys.txt")
        same = bool(path) and os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(want))
        held = wait_for(lambda: own_keys(e) == [MAC], 15)
        said = "its owner's keys file" in e.log()
        ok = none and r.get("ok") and bool(again) and same and bool(held) and said
        report("DV17", ok, f"before the owner: {len(before)} member start(s), none with the variable {none}; after id.owner.new a member start has it {bool(again)}, naming keys/own-keys.txt {same}; "
               f"the file holds the other computer {bool(held)}; the log says why it was started again {said} (146.2)")
        c.close()
    finally:
        e.close()


# ---- sections 151 and 152 (round P147). Written, not run; they need dn-engine-p147.exe (DN_ENGINE)
def pay_file(e, **sc):
    """MARKDIR/pay.json for fake_node.py's `dir pay` (test_credits.py has the full helper; it imports this file)"""
    fn = os.path.join(e.marks, "pay.json")
    with open(fn + ".w", "w", encoding="utf-8") as f:
        json.dump(sc, f)
    os.replace(fn + ".w", fn)


def dv18():
    """151: device.list's `removed` by the PAY line alone (no REVOKED line in the node's list), and back"""
    base = {"w": True, "home": 0, "registered": 1, "address": "-", "credits": 5000000, "sendable": 5000000, "epoch": 3, "proven_ago": 60, "asked_ago": 90, "path": "direct"}
    lines = [dev(SELF, "Home", "Windows 11", home=1, since=1765000000), dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0, since=1765000200)]

    def pre(e):
        new_keys(e)
        keyfile(e, "device.key.owner", owner_text().encode())
        script(e, lines=lines)
        pay_file(e, **base)
    e, c, ok_up = up(False, pre)
    try:
        r = known(c, 2)
        before = r.get("removed")
        wait_for(lambda: c.call("credits.get").get("ok"), 10)
        c.call("credits.watch")
        pay_file(e, **dict(base, removed=True, say_once="removed"))
        gone = wait_for(lambda: lst(c).get("removed") is True, 45)
        r2 = lst(c)
        still = len(r2.get("devices", [])) == 2   # the node's own list is unchanged: the page's `removed` alone follows the PAY line
        pay_file(e, **dict(base, say_once="balance"))
        back = wait_for(lambda: lst(c).get("removed") is False, 45)
        report("DV18", ok_up and before is False and bool(gone) and still and bool(back),
               f"before: removed {before}; the PAY line says removed=1: device.list's removed {bool(gone)}, the node's list still held {still}; removed=0 again: {bool(back)} (151)")
        c.close()
    finally:
        e.close()


def dv19():
    """152: where a computer's record came from: own says nothing more; kept and told give words_by and words_age; an older
    node's line (no rec-by=) is its own word; a later word is not known"""
    T0, T1 = 1765000000, 1765100000
    FOUR = ed_pub(hashlib.sha256(b"P147 a fourth computer").digest()).hex()
    FIVE = ed_pub(hashlib.sha256(b"P147 a fifth computer").digest()).hex()
    lines = [dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0, rec=T1, rec_by="own"),
             dev(MAC, MAC_NAME, "macOS 26.6", seen=4000, since=1765000100, rec=T0, rec_heard=3600, rec_by="kept"),
             dev(LAP, LAP_NAME, "Ubuntu 24.04", seen=9000, since=1765000050, rec=T0, rec_heard=7200, rec_by="told"),
             dev(FOUR, "Fourth", "Windows 11", up_=1, seen=2, since=1765000060, rec=T0, rec_heard=20, rec_by="own"),
             dev(FIVE, "Fifth", "Windows 11", up_=1, seen=2, since=1765000070, rec=T0, rec_heard=20, rec_by="later")]
    e, c, ok_up = home(lines)
    try:
        r = known(c, 5)
        by = {d.get("name"): (d.get("words"), d.get("words_by"), d.get("words_age")) for d in r.get("devices", [])}
        want = {MAC_NAME: ("old", "kept", 3600), LAP_NAME: ("old", "told", 7200), "Fourth": ("old", None, None), "Fifth": (None, None, None)}
        got = {k: by.get(k) for k in want}
        script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0, rec=T1), dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=4, since=1765000100, rec=T0)])
        old = wait_for(lambda: len(lst(c).get("devices", [])) == 2, 20)
        d2 = [d for d in lst(c).get("devices", []) if d.get("name") == MAC_NAME] or [{}]
        older = d2[0].get("words") == "old" and "words_by" not in d2[0] and "words_age" not in d2[0]
        report("DV19", ok_up and got == want and bool(old) and older,
               f"kept, told, own, a later word: {got} (expected {want}); a node before v9.8v (no rec-by=): the plain word, no words_by {older} (149.5, 152, RB-I1)")
        c.close()
    finally:
        e.close()


TESTS = {"DV18": dv18, "DV19": dv19, "DV15": dv15, "DV16": dv16, "DV17": dv17, "DV14": dv14, "DV1": dv1, "DV2": dv2, "DV3": dv3, "DV4": dv4, "DV5": dv5, "DV6": dv6, "DV7": dv7, "DV8": dv8, "DV9": dv9, "DV10": dv10, "DV11": dv11, "DV12": dv12, "DV13": dv13}

# ---- section 154.4 (round P148). Written, not run; it needs dn-engine-p148.exe (DN_ENGINE)
def dv20():
    """154.4: `check` and `out_until` by the node's rows; this computer's by the PAY line's kept-out; gone, and the list
    told, when the records end"""
    import time
    soon = int(time.time()) // 86400 * 86400
    day = soon // 86400
    base = {"w": True, "x": True, "home": 1, "registered": 1, "address": "-", "credits": 5000000, "sendable": 0, "withheld": 1000000, "hold": "held", "epoch": 3,
            "proven_ago": 60, "asked_ago": 90, "path": "direct"}
    pens = [{"device": MAC, "level": 3, "state": "held", "withheld": 0, "until": soon + 5 * 86400, "applied": day - 1, "changed": day - 1},
            {"device": LAP, "level": 4, "state": "held", "withheld": 1000000, "until": soon + 6 * 86400, "applied": day - 2, "changed": day - 2},
            {"device": MAC, "level": 3, "state": "released", "withheld": 0, "until": soon + 9 * 86400, "applied": day - 9, "changed": day - 3}]
    lines = [dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0), dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=2, since=1765000100),
             dev(LAP, LAP_NAME, "Ubuntu 24.04", up_=1, seen=2, since=1765000050)]

    def pre(e):
        home_keys(e)
        script(e, lines=lines)
        pay_file(e, **dict(base, pens=pens, kept_out=day + 3))
    e, c, ok_up = up(True, pre)
    try:
        known(c, 3)
        wait_for(lambda: c.call("credits.get").get("ok"), 10)
        # P157d: fake_node.py plays `say_once` (154.6's `pay` event) only at the engine's next `dir pay` line, and once the
        # PAY line is read the engine asks again only while a page watches credits (credits.inc's crn_look): without the
        # watch the event never came (P156). A real node says the event by itself; the watch stands in for that, as in
        # DV18 and test_credits' CRD40
        c.call("credits.watch")
        got = wait_for(lambda: (lambda by: by if by.get(MAC_NAME, {}).get("out_until") else None)({d.get("name"): d for d in lst(c).get("devices", [])}), 30) or {}
        me, mac, lap = got.get("This PC", {}), got.get(MAC_NAME, {}), got.get(LAP_NAME, {})
        ok1 = (me.get("out_until") == (day + 3) * 86400 and "check" not in me and mac.get("out_until") == soon + 5 * 86400 and mac.get("check") == "held"
               and lap.get("check") == "held" and "out_until" not in lap)
        first = len(c.events)
        pay_file(e, **dict(base, withheld=0, hold="none", sendable=5000000, pens=[], kept_out=0, say_once="penalty"))
        told = wait_for(lambda: next((m["d"] for m in c.events[first:] if m.get("ev") == "device.list" and not any("check" in d or "out_until" in d for d in m["d"].get("devices", []))), None)
                        or c.wait_event(lambda x: False, 0.1), 45)
        after = lst(c).get("devices", [])
        ok2 = bool(told) and not any("check" in d or "out_until" in d for d in after)
        report("DV20", ok_up and ok1 and ok2,
               f"this computer by kept-out: out_until {me.get('out_until')}, no check {'check' not in me}; a computer kept out by its row: {mac.get('out_until')} with check {mac.get('check')}; "
               f"an amount set aside: check {lap.get('check')}, no out_until {'out_until' not in lap}; the records gone: the list told {bool(told)}, no row carries either {ok2} (154.4, PV-I8)")
        c.close()
    finally:
        e.close()


TESTS.update({"DV20": dv20})


if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
