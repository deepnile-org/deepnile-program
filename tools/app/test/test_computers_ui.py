#!/usr/bin/env python3
"""The place My computers (docs/program-spec.md 132.3 and 132.6; design spec 9b2): MW26-MW32, in the Windows frame
through its test port, on the real engine with test_profile's profile and fake_node.py's `dir owner` lines
(MARKDIR/devices.json), as test_devices does. Every key and name is the suite's own.

    python tools/app/test/test_computers_ui.py [MW26 ...]

DN_ENGINE (default dn-engine-p134b.exe) and DN_SHELL (default dn-shell-p132.exe) choose the programs.
"""
import json
import os
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p134b.exe"))
os.environ.setdefault("DN_SHELL", os.path.join(ROOT, "tools", "app", "shell", "win", "out", "dn-shell-p132.exe"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
from engtest import report, run, wait_for  # noqa: E402
import test_devices as TD  # noqa: E402
from test_devices import LAP, LAP_NAME, MAC, MAC_NAME, NEWK, SELF, dev, friends, stat, taken  # noqa: E402
from test_pair import HOME_FLOW, home_keys, new_keys  # noqa: E402
from test_pair import script as pake_script  # noqa: E402
from test_pair_ui import GROUPED, Win, waitj  # noqa: E402

THREE = [dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0, since=1765000000),
         dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=4, since=1765000100, st=stat([{"model": "35B", "held": 4, "of": 10, "at": [3, 4, 5, 6]}])),
         dev(LAP, LAP_NAME, "Ubuntu 24.04", seen=700, since=1765000050)]
HOME_NAME = "Home PC"

ROWS = """() => [...document.querySelectorAll('#dv-list .dv-row')].map(r => ({
  id: r.getAttribute('data-id'), name: (r.querySelector('.dv-who b') || {}).textContent || '',
  state: (r.querySelector('.dv-state span') || {}).textContent || '', sys: (r.querySelector('.dv-sys') || {}).textContent || '',
  tag: (r.querySelector('.dn-tag') || {}).textContent || '', holds: [...r.querySelectorAll('.dv-holds')].map(x => x.textContent),
  pen: !!r.querySelector('[data-act=edit]'), rm: !!r.querySelector('[data-act=ask]'), dot: (r.querySelector('.dn-dot') || {}).className || '',
  off: r.classList.contains('is-off'), gone: r.classList.contains('is-gone'), label: r.getAttribute('aria-label') || '' }))"""
HEAD = """() => { const c = document.querySelector('#dv-top dn-chain'), p = document.querySelector('#dv-top dn-parts'), s = document.querySelector('#dv-top .dv-say');
  return { links: c ? c.getAttribute('links') : null, names: c ? c.getAttribute('names') : null, count: p ? p.getAttribute('count') : null,
           on: p ? p.getAttribute('on') : null, lit: p ? p.querySelectorAll('.dn-on').length : 0, say: s ? s.textContent : null, hidden: document.getElementById('dv-top').hidden }; }"""


def home_win(lines=None, **sc):
    def pre(e):
        home_keys(e)
        TD.script(e, lines=lines if lines is not None else [dev(SELF, home=1, self_=1, up_=1, seen=0)], **sc)
    return Win("home", pre=pre)


def joined_win(lines, **sc):
    def pre(e):
        new_keys(e)
        TD.script(e, lines=lines, **sc)
    return Win("joined", pre=pre)


def rows(w, n=None, ms=12000):
    """the place's rows once the node's list is in (n of them)"""
    waitj(w.p, f"!document.getElementById('place-computers').hidden && document.querySelectorAll('#dv-list .dv-row').length {'=== ' + str(n) if n else '> 0'} && !document.querySelector('#dv-list .dv-look')", ms)
    return w.p.evaluate(ROWS)


def focus_of(w):
    return w.p.evaluate("(() => { const a = document.activeElement, r = a && a.closest ? a.closest('[data-id]') : null; return [r ? r.getAttribute('data-id') : null, a ? a.getAttribute('data-f') : null]; })()")


def mw26():
    """the menu's first row and the place, on a home alone"""
    w = home_win()
    try:
        p = w.p
        p.evaluate("DNMain.go('talk')")
        p.evaluate("document.getElementById('menu-btn').click()")
        first = p.evaluate("(() => { const b = document.querySelector('#menu [data-place]'); return [b.getAttribute('data-place'), b.querySelector('b').textContent, b.querySelector('dn-icon').getAttribute('name'), b.querySelector('small').textContent]; })()")
        p.evaluate("document.querySelector('#menu [data-place=computers]').click()")
        shown = waitj(p, "!document.getElementById('place-computers').hidden && document.getElementById('menu').hidden", 4000)
        r = rows(w, 1)
        title = w.q("#title")
        order = p.evaluate("[...document.querySelectorAll('#place-computers .m-cards > section')].filter(s => !s.hidden).map(s => s.id)")
        d = r[0] if r else {}
        named = waitj(p, "!!(document.querySelector('#dv-list .dv-who b') || {}).textContent && document.querySelector('#dv-list .dv-who b').textContent !== DNWords('dv.noname')", 12000)
        ok = (w.node_ok and first == ["computers", w.w("dv.t"), "computer", w.w("dv.line")] and shown and title == w.w("dv.t") and len(r) == 1
              and d.get("id") == SELF[:16] and d.get("state") == w.w("dv.here") and d.get("tag") == w.w("dv.home") and d.get("pen") and not d.get("rm")
              and order == ["dv-top", "dv-list", "set-pair"] and named and SELF not in p.content())
        report("MW26", ok, f"the menu's first row {first[:3]}; the place shown {shown}, the bar's title {title!r}; one row, this computer, its tag {d.get('tag')!r}, a pencil {d.get('pen')}, no Remove {not d.get('rm')}; "
               f"the cards {order}; the engine's name for it drawn {named}; no whole key in the page {SELF not in p.content()}")
    finally:
        w.close()


def mw27():
    """the rows, the tag, the states and the head, in both languages"""
    w = home_win(THREE)
    try:
        p = w.p
        out = []
        for ar in (False, True):
            if ar:
                p.evaluate("DNMain.look('ar')")
                time.sleep(0.4)
            r = rows(w, 3)
            W = lambda k: w.w(k, ar)   # noqa: E731
            holds = W("dv.holds").replace("{n}", "4").replace("{p}", "10").replace("{m}", "35B")
            some = W("dv.some").replace("{n}", "4").replace("{p}", "10").replace("{m}", "35B")
            h = p.evaluate(HEAD)
            offs = W("dv.offs").split("{d}")[0]
            good = (len(r) == 3 and [x["id"] for x in r] == [SELF[:16], LAP[:16], MAC[:16]]
                    and [x["name"] for x in r] == ["This PC", LAP_NAME, MAC_NAME]
                    and r[0]["state"] == W("dv.here") and r[1]["state"].startswith(offs) and len(r[1]["state"]) > len(offs) and r[2]["state"] == W("dv.on")
                    and [x["tag"] for x in r] == [W("dv.home"), "", ""] and [x["sys"] for x in r] == ["Windows 11", "Ubuntu 24.04", "macOS 26.6"]
                    and r[2]["holds"] == [holds] and r[1]["holds"] == [] and r[1]["off"] and "dn-not" in r[1]["dot"] and "dn-not" not in r[2]["dot"]
                    and [x["rm"] for x in r] == [False, True, True] and all(x["pen"] for x in r)
                    and all(x["label"].startswith(x["name"]) for x in r) and W("dv.on") in r[2]["label"] and holds in r[2]["label"]
                    and h["links"] == "2" and h["names"] is None and h["count"] == "10" and h["on"] == "3,4,5,6" and h["lit"] == 4 and h["say"] == some
                    and p.evaluate("document.documentElement.dir") == ("rtl" if ar else "ltr"))
            out.append(("Arabic" if ar else "English", good, f"rows {[(x['name'], x['state'], x['tag'], x['holds']) for x in r]}; head {h}"))
        bad = [f"{n}: {d}" for n, ok, d in out if not ok]
        report("MW27", w.node_ok and not bad, "the three rows (this one, then by the day each joined), their states, the tag on the home alone, the systems, the Mac's parts, a row's sentence for a screen reader; "
               "the head: two links (the two that are on), parts 4 to 7 lit of ten, the sentence for 4 of 10; " + "; ".join(f"{n} {'ok' if ok else 'NO'}" for n, ok, _ in out) + ("" if not bad else " | " + " | ".join(bad)))
    finally:
        w.close()


def mw28():
    """rename by the keyboard: Enter keeps, Escape leaves"""
    w = home_win(THREE)
    try:
        p = w.p
        rows(w, 3)
        mac = MAC[:16]
        pen = f"#dv-list [data-id='{mac}'] [data-act=edit]"
        lab = p.evaluate(f"document.querySelector({pen!r}).getAttribute('aria-label')")
        p.focus(pen)
        p.keyboard.press("Enter")
        opened = waitj(p, f"!!document.querySelector(\"#dv-list [data-id='{mac}'] [data-f=name]\")", 3000)
        f1 = focus_of(w)
        sel = p.evaluate("(() => { const a = document.activeElement; return a.value.substring(a.selectionStart, a.selectionEnd); })()")
        p.keyboard.type("Not kept")
        p.keyboard.press("Escape")
        left = waitj(p, f"!document.querySelector(\"#dv-list [data-id='{mac}'] [data-f=name]\")", 3000)
        f2 = focus_of(w)
        same = p.evaluate(f"document.querySelector(\"#dv-list [data-id='{mac}'] .dv-who b\").textContent") == MAC_NAME
        none_sent = not any(x.startswith("dir owner name " + MAC) for x in taken(w.e))
        p.keyboard.press("Enter")   # the pencil again: it has the focus
        waitj(p, f"!!document.querySelector(\"#dv-list [data-id='{mac}'] [data-f=name]\")", 3000)
        new = "Studio Mac ستوديو"
        p.keyboard.type(new)
        p.keyboard.press("Enter")
        sent = wait_for(lambda: next((x for x in taken(w.e) if x.startswith("dir owner name " + MAC + " ")), None), 8) or ""
        drawn = waitj(p, f"(document.querySelector(\"#dv-list [data-id='{mac}'] .dv-who b\") || {{}}).textContent === {new!r}", 6000)
        f3 = focus_of(w)
        waitj(p, "!!(document.querySelector('#dv-cards > .dn-vh[role=status]') || {}).textContent", 2000)   # said a moment after the draw, so a reader hears it as new
        said = w.q("#dv-cards > .dn-vh[role=status]")
        parts = sent.split(" ")
        ok = (w.node_ok and lab == w.w("dv.rename").replace("{name}", MAC_NAME) and opened and f1 == [mac, "name"] and sel == MAC_NAME and left and f2 == [mac, "edit"]
              and same and none_sent and len(parts) == 6 and urllib.parse.unquote(parts[4]) == new and urllib.parse.unquote(parts[5]) == "macOS 26.6" and drawn and f3 == [mac, "edit"]
              and said == w.w("dv.sr.named").replace("{name}", new))
        report("MW28", ok, f"the pencil's words {lab!r}; Enter on it opened the field {opened}, the focus in it {f1}, the old name selected {sel == MAC_NAME}; Escape left {left}, the focus back on the pencil {f2}, "
               f"the name as it was {same}, nothing sent {none_sent}; typed and Enter: the node got the name with the record's system {len(parts) == 6 and urllib.parse.unquote(parts[4]) == new}; "
               f"the row shows it {drawn}; the focus {f3}; a screen reader heard {said!r}")
    finally:
        w.close()


def mw29():
    """remove's card: "Keep it" first and focused, then "Remove it"; the row after it"""
    w = home_win(THREE)
    try:
        p = w.p
        rows(w, 3)
        lap = LAP[:16]
        p.evaluate(f"document.querySelector(\"#dv-list [data-id='{lap}'] [data-act=ask]\").click()")
        card = waitj(p, f"!!document.querySelector(\"#dv-list [data-id='{lap}'] .dn-warn\")", 3000)
        text = w.q(f"#dv-list [data-id='{lap}'] .dn-warn p")
        btns = p.evaluate(f"[...document.querySelectorAll(\"#dv-list [data-id='{lap}'] .dn-actions button\")].map(b => [b.getAttribute('data-act'), b.textContent])")
        f1 = focus_of(w)
        p.keyboard.press("Enter")   # the focused one: Keep it
        back = waitj(p, f"!document.querySelector(\"#dv-list [data-id='{lap}'] .dn-warn\") && !!document.querySelector(\"#dv-list [data-id='{lap}'] [data-act=ask]\")", 3000)
        f2 = focus_of(w)
        time.sleep(0.5)
        none_sent = not any(x.startswith("dir owner revoke") for x in taken(w.e))
        had = LAP in (friends(w.e) or [])
        p.keyboard.press("Enter")   # Remove again: it has the focus
        waitj(p, f"!!document.querySelector(\"#dv-list [data-id='{lap}'] .dn-warn\")", 3000)
        p.keyboard.press("Escape")
        esc = waitj(p, f"!document.querySelector(\"#dv-list [data-id='{lap}'] .dn-warn\")", 3000)
        p.evaluate(f"document.querySelector(\"#dv-list [data-id='{lap}'] [data-act=ask]\").click()")
        waitj(p, f"!!document.querySelector(\"#dv-list [data-id='{lap}'] [data-act=remove]\")", 3000)
        p.evaluate(f"document.querySelector(\"#dv-list [data-id='{lap}'] [data-act=remove]\").click()")
        sent = wait_for(lambda: any(x == "dir owner revoke " + LAP for x in taken(w.e)), 8)
        gone = waitj(p, f"(document.querySelector(\"#dv-list [data-id='{lap}'] .dv-state span\") || {{}}).textContent === {w.w('dv.removed')!r}", 6000)
        r = rows(w, 3)
        last = r[-1] if r else {}
        out_of_file = wait_for(lambda: LAP not in (friends(w.e) or [LAP]), 8)
        want = w.w("dv.rmsure").replace("{name}", LAP_NAME)
        ok = (w.node_ok and card and text == want and btns == [["keep", w.w("dv.rmno")], ["remove", w.w("dv.rmyes")]] and f1 == [lap, "keep"] and back and f2 == [lap, "ask"]
              and none_sent and had and esc and bool(sent) and gone and last.get("id") == lap and last.get("gone") and not last.get("rm") and not last.get("pen") and bool(out_of_file))
        report("MW29", ok, f"the card {card} with its words {text == want}; its buttons in order {btns}; the focus on Keep it {f1}; Enter kept it {back}, the focus on Remove {f2}, nothing sent {none_sent}; "
               f"Escape closes the card {esc}; Remove it: the node got the revoke {bool(sent)}; the row says removed {gone}, last in the list with no control {last.get('gone')}/{not last.get('rm')}; "
               f"its key was in the friends file {had} and is out of it {bool(out_of_file)}")
    finally:
        w.close()


def mw30():
    """a joined computer: no rename, no remove, the line that names the home"""
    HOMEK = SELF   # the suite's home key stands for the other computer here
    lines = [dev(HOMEK, HOME_NAME, "Windows 11", home=1, up_=1, seen=3, since=1765000000),
             dev(NEWK, "This laptop", "Windows 11", self_=1, up_=1, seen=0, since=1765000200)]
    w = joined_win(lines)
    try:
        p = w.p
        r = rows(w, 2)
        line = w.q("#dv-list .dv-line")
        want = w.w("dv.joined").replace("{name}", HOME_NAME)
        card = w.card()
        ok = (w.node_ok and len(r) == 2 and [x["id"] for x in r] == [NEWK[:16], HOMEK[:16]] and r[0]["state"] == w.w("dv.here") and r[1]["state"] == w.w("dv.on")
              and [x["tag"] for x in r] == ["", w.w("dv.home")] and not any(x["pen"] or x["rm"] for x in r) and line == want
              and w.w("pr.lead.joined") in card and w.w("pr.joined.s") in card and w.q("#set-pair button", "tagName") is None)
        report("MW30", ok, f"two rows, this one first {[x['id'] == NEWK[:16] for x in r][:1]}; the tag on the home {[x['tag'] for x in r]}; no pencil and no Remove {not any(x['pen'] or x['rm'] for x in r)}; "
               f"the line {line!r}; the joined card under it, no button {w.q('#set-pair button', 'tagName') is None}")
    finally:
        w.close()


def mw31():
    """this computer was removed: that alone"""
    lines = [dev(SELF, "Home PC", "Windows 11", home=1, up_=0, seen=-1, since=1765000000),
             dev(NEWK, "This laptop", "Windows 11", self_=1, revoked=1765200000, gone=1, since=1765000200)]

    def pre(e):
        new_keys(e)
        TD.script(e, lines=lines, revoked=True)
    w = None
    try:
        w = Win("joined", pre=pre)
        p = w.p
        shown = waitj(p, "!document.getElementById('place-computers').hidden && !!document.getElementById('dv-gone')", 12000)
        text = p.evaluate("[...document.querySelectorAll('#dv-gone p')].map(x => x.textContent)")
        hidden = p.evaluate("['dv-top', 'dv-list', 'set-pair'].map(i => document.getElementById(i).hidden)")
        c = w.chan()
        st = (c.call("id.get").get("r") or {}).get("owner", {}).get("state")
        c.close()
        ok = shown and text == [w.w("dv.gone.t"), w.w("dv.gone.s")] and hidden == [True, True, True] and st == "removed"
        report("MW31", ok, f"the removal's card {shown} with its two lines {text == [w.w('dv.gone.t'), w.w('dv.gone.s')]}; the head, the list and the adding card hidden {hidden}; id.get says {st}")
    finally:
        if w:
            w.close()


def mw32():
    """"Add a computer": Settings' row leads here, and section 95's card gives its code in this place"""
    w = home_win()
    try:
        p = w.p
        p.evaluate("DNMain.go('settings')")
        row = waitj(p, "!document.getElementById('place-settings').hidden && !!document.getElementById('se-comp')", 6000)
        words = [w.q("#set-comp .dn-setting b"), w.q("#set-comp .dn-setting small"), w.q("#se-comp")]
        no_card = p.evaluate("!document.querySelector('#place-settings #set-pair')")
        p.evaluate("document.getElementById('se-comp').click()")
        here = waitj(p, "!document.getElementById('place-computers').hidden && !!document.querySelector('#set-pair [data-pr=new]')", 6000)
        flow = json.loads(json.dumps(HOME_FLOW))
        flow["show"]["events"] = [[0.1, {"state": "showing", "tries_left": 5}]]
        pake_script(w.e, flow)
        p.evaluate("document.querySelector('#set-pair [data-pr=new]').click()")
        code = waitj(p, f"(document.querySelector('#place-computers #set-pair .dn-code') || {{}}).textContent === {GROUPED!r}", 6000)
        p.evaluate("DNMain.go('talk')")
        time.sleep(0.4)
        dropped = p.evaluate("!document.querySelector('#set-pair .dn-code')")
        ok = (w.node_ok and row and words == [w.w("pr.t"), w.w("se.comps"), w.w("se.compgo")] and no_card and here and code and dropped)
        report("MW32", ok, f"Settings' row {words}; no adding card left in Settings {no_card}; its button opened My computers at the card {here}; \"Add a computer\" gave the code here {code}; "
               f"the code is dropped when the place is left {dropped}")
    finally:
        w.close()


def mw93():
    """152 (round P147; written, not run): a record that is not that computer's own word of this run is said with its
    time; its own word of this run is said plainly; both languages"""
    T0, T1 = 1765000000, 1765100000
    lines = [dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0, rec=T1, rec_by="own"),
             dev(MAC, MAC_NAME, "macOS 26.6", seen=4000, since=1765000100, rec=T0, rec_heard=3600, rec_by="kept"),
             dev(LAP, LAP_NAME, "Ubuntu 24.04", up_=1, seen=3, since=1765000050, rec=T0, rec_heard=20, rec_by="own"),
             dev(NEWK, "Fourth", "Windows 11", seen=9000, since=1765000060, rec=T0, rec_heard=7200, rec_by="told")]
    w = home_win(lines)
    try:
        p = w.p
        p.evaluate("DNMain.go('computers')")
        rows(w, 4)
        get = "() => Object.fromEntries([...document.querySelectorAll('#dv-list .dv-row')].map(r => [(r.querySelector('.dv-who b') || {}).textContent || '', (r.querySelector('.dv-words') || {}).textContent || '']))"
        a = p.evaluate(get)
        head_en = w.w("dv.w.oldk").split("{d}")[0]
        tail_en = w.w("dv.w.oldk").split("{d}")[1]
        dated = lambda x, h, t: x.startswith(h) and x.endswith(t) and len(x) > len(h) + len(t) + 5   # noqa: E731
        en = dated(a.get(MAC_NAME, ""), head_en, tail_en) and dated(a.get("Fourth", ""), head_en, tail_en) and a.get(LAP_NAME) == w.w("dv.w.old") and a.get(MAC_NAME) != a.get("Fourth")
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#dv-list .dv-words').length >= 3", 8000)
        b = p.evaluate(get)
        ar = dated(b.get(MAC_NAME, ""), w.w("dv.w.oldk", True).split("{d}")[0], w.w("dv.w.oldk", True).split("{d}")[1]) and b.get(LAP_NAME) == w.w("dv.w.old", True)
        report("MW93", w.node_ok and en and ar, f"kept: \"{a.get(MAC_NAME)}\"; told: \"{a.get('Fourth')}\"; its own word of this run: \"{a.get(LAP_NAME)}\"; in Arabic {ar} (152, RB-I1)")
    finally:
        w.close()


TESTS = {"MW93": mw93, "MW26": mw26, "MW27": mw27, "MW28": mw28, "MW29": mw29, "MW30": mw30, "MW31": mw31, "MW32": mw32}

# ---- section 155.2 (round P148). Written, not run; it needs dn-engine-p148.exe (DN_ENGINE)
def mw97():
    """155.2: a computer kept out until a day: its own line with the day on the named row, in both languages; a check
    with no such day keeps the older line; never both on one row"""
    soon = int(time.time()) // 86400 * 86400
    day = soon // 86400
    pay = {"w": True, "x": True, "home": 1, "registered": 1, "address": "-", "credits": 5000000, "sendable": 0, "withheld": 1000000, "hold": "held", "epoch": 3,
           "proven_ago": 60, "asked_ago": 90, "path": "direct", "kept_out": day + 3,
           "pens": [{"device": MAC, "level": 3, "state": "held", "withheld": 0, "until": soon + 5 * 86400, "applied": day - 1, "changed": day - 1},
                    {"device": LAP, "level": 4, "state": "held", "withheld": 1000000, "until": soon + 6 * 86400, "applied": day - 2, "changed": day - 2}]}
    lines = [dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0), dev(MAC, MAC_NAME, "macOS 26.6", up_=1, seen=2, since=1765000100),
             dev(LAP, LAP_NAME, "Ubuntu 24.04", up_=1, seen=2, since=1765000050), dev(NEWK, "Fourth", "Windows 11", up_=1, seen=2, since=1765000060)]

    def pre(e):
        home_keys(e)
        TD.script(e, lines=lines)
        TD.pay_file(e, **pay)
    w = Win("home", pre=pre)
    try:
        p = w.p
        p.evaluate("DNMain.go('computers')")
        rows(w, 4)
        waitj(p, "document.querySelectorAll('#dv-list .dv-chk').length === 3", 30000)
        get = "() => Object.fromEntries([...document.querySelectorAll('#dv-list .dv-row')].map(r => [(r.querySelector('.dv-who b') || {}).textContent || '', [...r.querySelectorAll('.dv-chk')].map(x => x.textContent)]))"

        def dday(t, ar=False):
            return p.evaluate(f"new Intl.DateTimeFormat({'ar-EG-u-nu-latn' if ar else 'en-GB'!r}, {{ day: 'numeric', month: 'long', year: 'numeric' }}).format(new Date({t} * 1000))")

        def want(ar):
            return {"This PC": [w.w("dv.out", ar).replace("{day}", dday((day + 3) * 86400, ar))], MAC_NAME: [w.w("dv.out", ar).replace("{day}", dday(soon + 5 * 86400, ar))],
                    LAP_NAME: [w.w("dv.chk", ar)], "Fourth": []}
        a = p.evaluate(get)
        en = a == want(False)
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#dv-list .dv-chk').length === 3", 8000)
        b = p.evaluate(get)
        ar = b == want(True)
        report("MW97", w.node_ok and en and ar, f"this computer: {a.get('This PC')}; another kept out by its own record: {a.get(MAC_NAME)}; an amount set aside: {a.get(LAP_NAME)}; "
               f"a computer with no record: {a.get('Fourth')}; one line a row at most {all(len(v) <= 1 for v in a.values())}; in Arabic {ar} (155.2, PV-I8)")
    finally:
        w.close()


TESTS.update({"MW97": mw97})


if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
