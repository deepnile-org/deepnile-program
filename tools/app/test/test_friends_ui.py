#!/usr/bin/env python3
"""The place Friends (docs/program-spec.md 133.3 and 133.6; design spec 9b2): MW33-MW38, in the Windows frame through
its test port, on the real engine with test_profile's profile and fake_node.py's `dir friend` lines and friend's `pake`
slot (MARKDIR/friends.json), as test_friends does. Every key, name and code is the suite's own.

    python tools/app/test/test_friends_ui.py [MW33 ...]

DN_ENGINE (default dn-engine-p135.exe) and DN_SHELL (default dn-shell-p132.exe) choose the programs.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p135.exe"))
os.environ.setdefault("DN_SHELL", os.path.join(ROOT, "tools", "app", "shell", "win", "out", "dn-shell-p132.exe"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
from engtest import report, run, wait_for  # noqa: E402
import test_devices as TD  # noqa: E402
from test_devices import NEWK, SELF, dev, q  # noqa: E402
import test_friends as TF  # noqa: E402
from test_friends import A_NAME, B_NAME, C1, C_NAME, CODE, FA, FB, FC, TWO, fdev, fr, frscript, taken  # noqa: E402
from test_pair import home_keys, new_keys  # noqa: E402
from test_pair_ui import Win, waitj  # noqa: E402

GROUPED = " ".join(CODE[i:i + 3] for i in range(0, 9, 3))
ROWS = """() => [...document.querySelectorAll('#fr-list .dv-row')].map(r => ({
  id: r.getAttribute('data-id'), name: (r.querySelector('.dv-who b') || {}).textContent || '',
  state: (r.querySelector('.dv-state span') || {}).textContent || '', since: (r.querySelector('.dv-holds') || {}).textContent || '',
  pen: !!r.querySelector('[data-act=edit]'), end: !!r.querySelector('[data-act=ask]'), dot: (r.querySelector('.dn-dot') || {}).className || '',
  off: r.classList.contains('is-off'), label: r.getAttribute('aria-label') || '' }))"""
CARD = """() => { const c = document.getElementById('fr-card'); return { hidden: c.hidden, t: (c.querySelector('h3') || {}).textContent || '',
  btns: [...c.querySelectorAll('button')].map(b => [b.getAttribute('data-c') || b.getAttribute('data-f'), b.textContent.trim(), b.disabled]),
  code: (c.querySelector('.dn-code') || {}).textContent || '', lead: (c.querySelector('.dn-lead') || {}).textContent || '',
  bad: (c.querySelector('.m-bad') || {}).textContent || '', ok: (c.querySelector('.m-okline span') || {}).textContent || '',
  say: (c.querySelector('.pr-say') || {}).textContent || '' }; }"""
GO = "DNMain.go('friends')"


def home_win(lines=None, **sc):
    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)])
        frscript(e, lines=lines or [], **sc)
    return Win("home", pre=pre)


def joined_win(lines):
    def pre(e):
        new_keys(e)
        TD.script(e, lines=[dev(SELF, "Home PC", "Windows 11", home=1, up_=1, seen=0), dev(NEWK, "This laptop", "Windows 11", self_=1, up_=1, seen=0)])
        frscript(e, lines=lines)
    return Win("joined", pre=pre)


def place(w, n=None, ms=12000):
    """the place open with the node's list in (n rows)"""
    w.p.evaluate(GO)
    cond = "!document.getElementById('place-friends').hidden && !document.getElementById('fr-list').hidden"
    if n is not None:
        cond += f" && document.querySelectorAll('#fr-list .dv-row').length === {n}"
    return bool(waitj(w.p, cond, ms))


def click(w, sel):
    w.p.evaluate(f"document.querySelector({sel!r}).click()")


def typed(w, sel, text):
    """a field filled as a person's typing would leave it (the page listens to input)"""
    w.p.evaluate(f"(() => {{ const e = document.querySelector({sel!r}); e.focus(); e.value = {text!r}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")


def mw33():
    """the menu's second row and the place, with no friend yet"""
    w = home_win()
    try:
        p = w.p
        p.evaluate("DNMain.go('talk')")
        p.evaluate("document.getElementById('menu-btn').click()")
        menu = p.evaluate("[...document.querySelectorAll('#menu [data-place]')].map(b => b.getAttribute('data-place'))")
        second = p.evaluate("(() => { const b = document.querySelectorAll('#menu [data-place]')[1]; return [b.querySelector('b').textContent, b.querySelector('dn-icon').getAttribute('name'), b.querySelector('small').textContent]; })()")
        click(w, "#menu [data-place=friends]")
        shown = waitj(p, "!document.getElementById('place-friends').hidden && document.getElementById('menu').hidden && !!document.querySelector('#fr-list .fr-none')", 12000)
        head = p.evaluate("[...document.querySelectorAll('#fr-head p')].map(x => x.textContent)")
        none = w.q("#fr-list .fr-none")
        card = p.evaluate(CARD)
        title = w.q("#title")
        asked = [x for x in taken(w.e) if x.startswith("dir friend list")]
        ok = (w.node_ok and menu[:3] == ["computers", "friends", "share"] and second == [w.w("fr.t"), "friends", w.w("fr.line")] and shown
              and head == [w.w("fr.lead"), w.w("fr.priv")] and none == w.w("fr.none") and not card["hidden"] and card["t"] == w.w("fr.inv.t")
              and [b[:2] for b in card["btns"]] == [["new", w.w("fr.inv.new")], ["have", w.w("fr.inv.have")]] and title == w.w("fr.t") and bool(asked))
        report("MW33", ok, f"the menu's first three {menu[:3]}; the second row {second}; the place shown {bool(shown)} under the title {title!r}; the head's two sentences {head == [w.w('fr.lead'), w.w('fr.priv')]}; "
               f"\"{none}\"; the card {card['t']!r} with {[b[1] for b in card['btns']]}; the node was asked for the list {bool(asked)}")
    finally:
        w.close()


def mw34():
    """the rows and their sentences, in both languages"""
    one_off = fr(FC, made=1765050000, ndev=1, up_=0, seen=900, name="")
    w = home_win(TWO + [one_off, fdev(FC, C1)])
    try:
        p = w.p
        out = []
        for ar in (False, True):
            if ar:
                p.evaluate("DNMain.look('ar')")
                time.sleep(0.4)
            got = place(w, 3)
            r = p.evaluate(ROWS)
            W = lambda k: w.w(k, ar)   # noqa: E731
            on = W("fr.on").replace("{n}", "2").replace("{m}", "3")
            since = W("fr.since").split("{d}")[0]
            good = (got and [x["id"] for x in r] == [FB[:16], FA[:16], FC[:16]] and [x["name"] for x in r] == [B_NAME, A_NAME, W("fr.noname")]
                    and r[0]["state"] == W("fr.waiting") and r[0]["since"] == "" and "dn-waits" in r[0]["dot"]
                    and r[1]["state"] == on and r[1]["since"].startswith(since) and len(r[1]["since"]) > len(since) and not r[1]["off"] and "dn-not" not in r[1]["dot"]
                    and r[2]["state"] == W("fr.off1") and r[2]["off"] and "dn-not" in r[2]["dot"]
                    and all(x["pen"] and x["end"] for x in r) and all(x["label"].startswith(x["name"]) for x in r) and on in r[1]["label"]
                    and p.evaluate("document.documentElement.dir") == ("rtl" if ar else "ltr"))
            out.append(("Arabic" if ar else "English", good, f"rows {[(x['name'], x['state'], x['since'], x['dot']) for x in r]}"))
        bad = [f"{n}: {d}" for n, ok, d in out if not ok]
        report("MW34", w.node_ok and not bad, "three friends, the newest first: one still waiting (no day, the waiting dot), one with two of three computers on and the day, one with no name and its one computer off; "
               "a pen and End on each; a row's sentence for a screen reader; " + "; ".join(f"{n} {'ok' if ok else 'NO'}" for n, ok, _ in out) + ("" if not bad else " | " + " | ".join(bad)))
    finally:
        w.close()


def mw35():
    """the invite: a name, the code, Copy, the friend arriving"""
    show = {"answer": f"code {CODE} life 86400",
            "events": [[0.1, {"state": "showing", "tries_left": 5}], [1.5, {"state": "showing", "tries_left": 4}],
                       [2.0, {"state": "done", "friend": FC, "_lines": [fr(FC, made=1765300000, ndev=1, up_=1, seen=0), fdev(FC, C1)]}]]}
    w = home_win([], pake={"show": show})
    try:
        p = w.p
        place(w)
        p.evaluate("window.__copied = null; try { navigator.clipboard.writeText = function (s) { window.__copied = s; return Promise.resolve(); }; } catch (x) { Object.defineProperty(navigator, 'clipboard', { value: { writeText: function (s) { window.__copied = s; return Promise.resolve(); } } }); }")
        click(w, "#fr-card [data-c=new]")
        f1 = w.focus()
        off = p.evaluate("document.querySelector('#fr-card [data-f=go]').disabled")
        typed(w, "#fr-card [data-f=iname]", C_NAME)
        on = not p.evaluate("document.querySelector('#fr-card [data-f=go]').disabled")
        click(w, "#fr-card [data-f=go]")
        code = waitj(p, f"(document.querySelector('#fr-card .dn-code') || {{}}).textContent === {GROUPED!r}", 6000)
        c1 = p.evaluate(CARD)
        f2 = p.evaluate("document.activeElement && document.activeElement.id")
        click(w, "#fr-card [data-c=copy]")
        copied = waitj(p, f"window.__copied === {CODE!r} && document.querySelector('#fr-card [data-c=copy] span').textContent === {w.w('fr.inv.copied')!r}", 4000)
        four = waitj(p, "!!document.querySelector('#fr-card .dn-state')", 6000)
        tries = w.q("#fr-card .dn-state span")
        done = waitj(p, "!!document.querySelector('#fr-card .m-okline')", 8000)
        c2 = p.evaluate(CARD)
        row = waitj(p, f"[...document.querySelectorAll('#fr-list .dv-row')].some(r => r.getAttribute('data-id') === {FC[:16]!r} && r.querySelector('.dv-who b').textContent === {C_NAME!r})", 10000)
        click(w, "#fr-card [data-c=ok]")
        back = waitj(p, "!!document.querySelector('#fr-card [data-c=new]')", 4000)
        line = next((x for x in taken(w.e, "frpake") if x.startswith("pake show ")), "").split(" ")
        send = w.w("fr.inv.send").replace("{name}", C_NAME)
        ok = (w.node_ok and f1 == "iname" and off and on and code and c1["lead"] == send and f2 == "fr-code" and copied and four and tries == w.w("pr.show.triesn").replace("{n}", "4")
              and done and c2["ok"] == w.w("fr.inv.done").replace("{name}", C_NAME) and row and back and line[3:] == ["friend", "sign"])
        report("MW35", ok, f"\"Invite a friend\" puts the focus in the name {f1}; \"Get a code\" off while it is empty {off}, on with a name {on}; the code grouped by threes {bool(code)} under "
               f"\"{c1['lead']}\", the focus on it {f2 == 'fr-code'}; Copy gave the nine digits and says \"{w.w('fr.inv.copied')}\" {bool(copied)}; a wrong try: \"{tries}\"; "
               f"done: \"{c2['ok']}\"; the row with the typed name {bool(row)}; OK brings the two buttons back {bool(back)}; the node's line ends {line[3:]}")
    finally:
        w.close()


def mw36():
    """"I have a code": the field, Accept, a failure's words, then success"""
    fail = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.8, {"state": "failed", "why": "wrong code"}]]}
    w = home_win([], pake={"enter": fail})
    try:
        p = w.p
        place(w)
        click(w, "#fr-card [data-c=have]")
        f1 = w.focus()
        typed(w, "#fr-card [data-f=icode]", "٥١٧ 204-96")
        shown8 = w.q("#fr-card [data-f=icode]", "value")
        typed(w, "#fr-card [data-f=iname]", A_NAME)
        off = p.evaluate("document.querySelector('#fr-card [data-f=go]').disabled")
        typed(w, "#fr-card [data-f=icode]", "٥١٧ 204-963 7")
        shown9 = w.q("#fr-card [data-f=icode]", "value")
        on = not p.evaluate("document.querySelector('#fr-card [data-f=go]').disabled")
        click(w, "#fr-card [data-f=go]")
        joining = waitj(p, "!!document.querySelector('#fr-card .pr-say')", 4000)
        say = w.q("#fr-card .pr-say")
        failed = waitj(p, "!!document.querySelector('#fr-card .m-bad')", 8000)
        c1 = p.evaluate(CARD)
        line = next((x for x in taken(w.e, "frpake") if x.startswith("pake enter ")), "").split(" ")
        good = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.8, {"state": "done", "friend": FA, "_lines": [fr(FA, made=1765300000, ndev=1, up_=1, seen=0)]}]]}
        frscript(w.e, lines=[], pake={"enter": good})
        click(w, "#fr-card [data-c=ok]")
        again = waitj(p, "!!document.querySelector('#fr-card [data-c=have]')", 4000)
        click(w, "#fr-card [data-c=have]")
        empty = w.q("#fr-card [data-f=icode]", "value") == "" and w.q("#fr-card [data-f=iname]", "value") == ""
        typed(w, "#fr-card [data-f=icode]", CODE)
        typed(w, "#fr-card [data-f=iname]", A_NAME)
        click(w, "#fr-card [data-f=go]")
        done = waitj(p, "!!document.querySelector('#fr-card .m-okline')", 8000)
        c2 = p.evaluate(CARD)
        row = waitj(p, f"[...document.querySelectorAll('#fr-list .dv-row')].some(r => r.getAttribute('data-id') === {FA[:16]!r} && r.querySelector('.dv-who b').textContent === {A_NAME!r})", 10000)
        ok = (w.node_ok and f1 == "icode" and shown8 == "517 204 96" and off and shown9 == GROUPED and on and joining and say == w.w("fr.acc.joining") and failed
              and c1["bad"] == w.w("fr.f.code") and [b[1] for b in c1["btns"]] == [w.w("fr.again")] and line[:3] == ["pake", "enter", CODE] and line[-2:] == ["friend", "sign"]
              and again and empty and done and c2["ok"] == w.w("fr.inv.done").replace("{name}", A_NAME) and row)
        report("MW36", ok, f"the focus in the code's field {f1}; Arabic digits and marks typed: eight shown as \"{shown8}\" and Accept off {off}, a tenth digit dropped \"{shown9}\" and Accept on {on}; "
               f"\"{say}\" {bool(joining)}; a wrong code: \"{c1['bad']}\" with {[b[1] for b in c1['btns']]}; the node's line began {line[:2]} with the nine digits {line[2:3] == [CODE]} and ends {line[-2:]}; "
               f"\"Try again\" brings the buttons back {bool(again)} and the fields empty {empty}; the second try: \"{c2['ok']}\", the row with the name {bool(row)}")
    finally:
        w.close()


def mw37():
    """End's card: "Keep it" first, Escape keeps, "End it" ends"""
    w = home_win(TWO)
    try:
        p = w.p
        place(w, 2)
        sel = f"#fr-list [data-id='{FA[:16]}']"
        click(w, sel + " [data-act=ask]")
        asked = p.evaluate(f"(() => {{ const r = document.querySelector({sel!r}); return {{ p: r.querySelector('.dn-warn p').textContent, btns: [...r.querySelectorAll('button')].map(b => b.textContent.trim()), "
                           "label: r.querySelector('.dn-warn').getAttribute('aria-label') }; })()")
        f1 = w.focus()
        n0 = len([x for x in taken(w.e) if x.startswith("dir friend end")])
        p.keyboard.press("Escape")
        kept = waitj(p, f"!document.querySelector({sel + ' .dn-warn'!r})", 3000)
        f2 = w.focus()
        still = len(p.evaluate(ROWS)) == 2 and len([x for x in taken(w.e) if x.startswith("dir friend end")]) == n0
        click(w, sel + " [data-act=ask]")
        click(w, sel + " [data-act=end]")
        gone = waitj(p, "document.querySelectorAll('#fr-list .dv-row').length === 1", 8000)
        sr = waitj(p, f"(document.querySelector('#fr-cards > .dn-vh') || {{}}).textContent === {w.w('fr.sr.ended').replace('{name}', A_NAME)!r}", 3000)
        line = next((x for x in taken(w.e) if x.startswith("dir friend end")), "")
        left = [x["id"] for x in p.evaluate(ROWS)]
        want = w.w("fr.endsure").replace("{name}", A_NAME)
        ok = (w.node_ok and asked["p"] == want and asked["btns"] == [w.w("fr.endno"), w.w("fr.endyes")] and asked["label"] == w.w("fr.endt").replace("{name}", A_NAME)
              and f1 == "keep" and kept and f2 == "ask" and still and gone and sr and line == "dir friend end " + FA and left == [FB[:16]])
        report("MW37", ok, f"End asks \"{asked['p']}\" with {asked['btns']}, the focus on the first {f1}; Escape keeps the friend {bool(kept)}, the focus back on End {f2}, nothing sent {still}; "
               f"\"End it\": the row leaves {bool(gone)}, a screen reader is told {bool(sr)}, the node's line named the friend {line == 'dir friend end ' + FA}; the other friend stays {left == [FB[:16]]}")
    finally:
        w.close()


def mw38():
    """a joined computer: the friends, nothing to press"""
    w = joined_win(TWO)
    try:
        p = w.p
        place(w, 2)
        r = p.evaluate(ROWS)
        card = p.evaluate(CARD)
        line = w.q("#fr-list > .dv-line")
        sent = [x for x in taken(w.e) if not x.startswith("dir friend list") and not x.startswith("dir friend look")] + taken(w.e, "frpake")
        ok = (w.node_ok and [x["name"] for x in r] == [B_NAME, A_NAME] and not any(x["pen"] or x["end"] for x in r) and card["hidden"] and line == w.w("fr.joined0") and sent == [])
        report("MW38", ok, f"the two friends {[x['name'] for x in r]}; no pen and no End {not any(x['pen'] or x['end'] for x in r)}; the card hidden {card['hidden']}; \"{line}\"; "
               f"nothing but the list asked of the node {sent == []}")
    finally:
        w.close()


TESTS = {"MW33": mw33, "MW34": mw34, "MW35": mw35, "MW36": mw36, "MW37": mw37, "MW38": mw38}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
