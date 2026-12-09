#!/usr/bin/env python3
"""The place Friends (docs/program-spec.md 133.3 and 133.6; design spec 9b2): MW33-MW38, and the invite link's MW42-MW45
(section 137: they need the engine and the frame of round P139, named by DN_ENGINE and DN_SHELL), and 137.10's MW59 and MW60
(a pasted link, the link's QR picture: the engine of round P142), in the Windows frame through
its test port, on the real engine with test_profile's profile and fake_node.py's `dir friend` lines and friend's `pake`
slot (MARKDIR/friends.json), as test_friends does. Every key, name and code is the suite's own.

    python tools/app/test/test_friends_ui.py [MW33 ...]

DN_ENGINE (default dn-engine-p142.exe) and DN_SHELL (default dn-shell-p139.exe) choose the programs.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p142.exe"))
os.environ.setdefault("DN_SHELL", os.path.join(ROOT, "tools", "app", "shell", "win", "out", "dn-shell-p139.exe"))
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


# ---------------------------------------------------------------- program-spec 137: the friend's invite link (MW42-MW45)
LINK = "deepnile://friend/"
CLIP = ("window.__copied = null; try { navigator.clipboard.writeText = function (s) { window.__copied = s; return Promise.resolve(); }; } catch (x) { "
        "Object.defineProperty(navigator, 'clipboard', { value: { writeText: function (s) { window.__copied = s; return Promise.resolve(); } } }); }")
HAVE = """() => { const c = document.getElementById('fr-card'), s = document.getElementById('fr-linksay'), g = document.getElementById('fr-linkgot');
  const v = f => { const e = c.querySelector('[data-f=' + f + ']'); return e ? e.value : null; }, go = c.querySelector('[data-f=go]');
  return { code: v('icode'), name: v('iname'), go: go ? go.disabled : null, got: g ? g.textContent.trim() : null, say: s && !s.hidden ? s.textContent.trim() : null,
           menu: !!c.querySelector('[data-c=new]'), hidden: c.hidden }; }"""


def frame_says(w, m):
    """a message as the frame's own (137.4): given to the page's bridge the way WebView2 gives one"""
    import json
    w.p.evaluate(f"window.chrome.webview.dispatchEvent(new MessageEvent('message', {{ data: {json.dumps(m)} }}))")


def link_in(w, code=None, bad=False):
    frame_says(w, {"shell": "link", "kind": "friend", "bad": True} if bad else {"shell": "link", "kind": "friend", "code": code})


def entered(w):
    return [x for x in taken(w.e, "frpake") if x.startswith("pake enter ")]


def mw42():
    """the invite's link under its code, and its own Copy"""
    show = {"answer": f"code {CODE} life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}]]}
    w = home_win([], pake={"show": show})
    try:
        p = w.p
        place(w)
        p.evaluate(CLIP)
        click(w, "#fr-card [data-c=new]")
        typed(w, "#fr-card [data-f=iname]", C_NAME)
        click(w, "#fr-card [data-f=go]")
        code = waitj(p, f"(document.querySelector('#fr-card .dn-code') || {{}}).textContent === {GROUPED!r}", 6000)
        link = w.q("#fr-link")
        way = w.q("#fr-link", "dir")
        hint = w.q("#fr-linkh")
        under = p.evaluate("(() => { const a = document.querySelector('#fr-card .dn-code'), b = document.getElementById('fr-link'); return !!a && !!b && "
                           "!!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING); })()")
        btn = w.q("#fr-card [data-c=copylink] span")
        click(w, "#fr-card [data-c=copylink]")
        copied = waitj(p, f"window.__copied === {LINK + CODE!r} && document.querySelector('#fr-card [data-c=copylink] span').textContent === {w.w('fr.inv.copied')!r}", 4000)
        other = w.q("#fr-card [data-c=copy] span")
        click(w, "#fr-card [data-c=copy]")
        digits = waitj(p, f"window.__copied === {CODE!r} && document.querySelector('#fr-card [data-c=copy] span').textContent === {w.w('fr.inv.copied')!r}", 4000)
        back = w.q("#fr-card [data-c=copylink] span")
        click(w, "#fr-card [data-c=cancel]")
        gone = waitj(p, "!document.getElementById('fr-link')", 6000)
        ok = (w.node_ok and code and link == LINK + CODE and way == "ltr" and hint == w.w("fr.inv.linkh") and under and btn == w.w("fr.inv.copylink") and copied
              and other != w.w("fr.inv.copied") and digits and back == w.w("fr.inv.copylink") and gone)
        report("MW42", ok, f"the link under the code {under}: its text is the scheme and the nine digits {link == LINK + CODE}, left to right {way == 'ltr'}, \"{hint}\"; \"{btn}\" put the link on the "
               f"clipboard and says \"{w.w('fr.inv.copied')}\" {bool(copied)}, the code's own button then still \"{other}\"; the code's Copy gives the nine digits {bool(digits)} and the link's "
               f"button is \"{back}\" again; Cancel takes the link away {bool(gone)} (137.3)")
    finally:
        w.close()


def mw43():
    """a received link: the code in the field, the focus on the name, nothing accepted"""
    good = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.8, {"state": "done", "friend": FA, "_lines": [fr(FA, made=1765300000, ndev=1, up_=1, seen=0)]}]]}
    w = home_win([], pake={"enter": good})
    try:
        p = w.p
        w.settings()                                    # another place than Friends
        link_in(w, CODE)
        there = waitj(p, "!document.getElementById('place-friends').hidden && !!document.querySelector('#fr-card [data-f=icode]')", 8000)
        waitj(p, f"(document.querySelector('#fr-card [data-f=icode]') || {{}}).value === {GROUPED!r}", 6000)
        h = p.evaluate(HAVE)
        f1 = w.focus()
        wait_for(lambda: False, 1.0)
        quiet = entered(w) == []
        still = p.evaluate(HAVE)
        typed(w, "#fr-card [data-f=iname]", A_NAME)
        on = not p.evaluate("document.querySelector('#fr-card [data-f=go]').disabled")
        click(w, "#fr-card [data-f=go]")
        done = waitj(p, "!!document.querySelector('#fr-card .m-okline')", 8000)
        line = (entered(w) or [""])[-1].split(" ")
        row = waitj(p, f"[...document.querySelectorAll('#fr-list .dv-row')].some(r => r.getAttribute('data-id') === {FA[:16]!r} && r.querySelector('.dv-who b').textContent === {A_NAME!r})", 10000)
        ok = (w.node_ok and there and h["code"] == GROUPED and h["name"] == "" and h["go"] is True and h["got"] == w.w("fr.link.got") and h["say"] is None and f1 == "iname" and quiet
              and still["code"] == GROUPED and on and done and line[:3] == ["pake", "enter", CODE] and line[-2:] == ["friend", "sign"] and row)
        report("MW43", ok, f"a link received in another place opens Friends {bool(there)} with the nine digits grouped in the field {h['code'] == GROUPED}, the name empty, the focus on it {f1}, "
               f"\"{h['got']}\", Accept off {h['go']}; a second later the node was asked nothing {quiet} (LK-I1); a name typed turns Accept on {on}, and pressing it sends the node "
               f"{line[:2]} with the digits {line[2:3] == [CODE]}, ending {line[-2:]}; the friend's row {bool(row)} (137.3)")
    finally:
        w.close()


def mw44():
    """a received link's refusals, each with its words and nothing kept"""
    show = {"answer": f"code {CODE} life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}]]}
    w = home_win([], pake={"show": show})
    j = None
    try:
        p = w.p
        place(w)
        link_in(w, bad=True)
        waitj(p, "!!document.getElementById('fr-linksay') && !document.getElementById('fr-linksay').hidden", 6000)
        a = p.evaluate(HAVE)
        # the fields emptied by leaving the place: a link taken, then another place and back
        link_in(w, "135792468")
        waitj(p, "(document.querySelector('#fr-card [data-f=icode]') || {}).value === '135 792 468'", 6000)
        typed(w, "#fr-card [data-f=iname]", "A name half typed")
        w.settings()
        place(w)
        left = p.evaluate(HAVE)
        # a code of this computer's own is showing: the link is not taken and the card stays as it is
        click(w, "#fr-card [data-c=new]")
        typed(w, "#fr-card [data-f=iname]", C_NAME)
        click(w, "#fr-card [data-f=go]")
        waitj(p, f"(document.querySelector('#fr-card .dn-code') || {{}}).textContent === {GROUPED!r}", 6000)
        link_in(w, "135792468")
        waitj(p, "!!document.getElementById('fr-linksay') && !document.getElementById('fr-linksay').hidden", 6000)
        b = p.evaluate(HAVE)
        open_still = w.q("#fr-card .dn-code") == GROUPED and b["code"] is None
        quiet = entered(w) == []
        j = joined_win(TWO)
        place(j, 2)
        link_in(j, "135792468")
        waitj(j.p, "!!document.getElementById('fr-linksay') && !document.getElementById('fr-linksay').hidden", 6000)
        c = j.p.evaluate(HAVE)
        jquiet = taken(j.e, "frpake") == []
        text = p.evaluate("document.body.innerText") + j.p.evaluate("document.body.innerText")
        ok = (w.node_ok and j.node_ok and a["say"] == w.w("fr.link.bad") and a["menu"] and a["code"] is None and left["menu"] and left["code"] is None and left["say"] is None
              and b["say"] == w.w("fr.f.busy") and open_still and quiet and c["say"] == j.w("fr.link.nothome") and c["hidden"] and jquiet and "135792468" not in text and "135 792 468" not in text)
        report("MW44", ok, f"a link that is not whole: \"{a['say']}\", the two buttons still there {a['menu']}, no field {a['code'] is None}; a link taken, then another place and back: the "
               f"fields gone {left['menu'] and left['code'] is None} and no words left {left['say'] is None}; with a code of this computer's own open: \"{b['say']}\", the open card untouched "
               f"{open_still}, the node asked nothing {quiet}; on a joined computer: \"{c['say']}\", the card hidden {c['hidden']}, the node asked nothing {jquiet}; the refused link's digits "
               f"nowhere on either page {'135792468' not in text and '135 792 468' not in text} (137.3, 137.5)")
    finally:
        if j:
            j.close()
        w.close()


def mw45():
    """the bridge: what the frame's message may hold, and its answer"""
    w = home_win([])
    try:
        p = w.p
        place(w)
        p.evaluate("window.__lk = []; DNE.onLink(function (l) { window.__lk.push(l); }); window.__sent = []; (function () { var wv = window.chrome.webview, real = wv.postMessage.bind(wv); "
                   "try { wv.postMessage = function (m) { if (m && m.shell) window.__sent.push(m.shell); return real(m); }; window.__wrapped = wv.postMessage !== real; } catch (x) { window.__wrapped = false; } })()")
        cases = [("eight digits", {"shell": "link", "kind": "friend", "code": "12345678"}), ("ten digits", {"shell": "link", "kind": "friend", "code": "1234567890"}),
                 ("a letter", {"shell": "link", "kind": "friend", "code": "12345678x"}), ("a number, not a text", {"shell": "link", "kind": "friend", "code": 123456789}),
                 ("an address", {"shell": "link", "kind": "friend", "code": LINK + CODE}), ("the mark of one not whole", {"shell": "link", "kind": "friend", "bad": True}),
                 ("no code", {"shell": "link", "kind": "friend"})]
        for _, m in cases:
            frame_says(w, m)
        frame_says(w, {"shell": "link", "kind": "settings", "code": CODE})
        frame_says(w, {"shell": "link", "kind": "friend", "code": CODE, "name": "A name the frame never sends", "accept": True})
        got = p.evaluate("window.__lk")
        sent = p.evaluate("window.__sent")
        wrapped = p.evaluate("window.__wrapped")
        waitj(p, f"(document.querySelector('#fr-card [data-f=icode]') || {{}}).value === {GROUPED!r}", 6000)
        h = p.evaluate(HAVE)
        wait_for(lambda: False, 0.8)
        quiet = entered(w) == []
        n = len(cases) + 2
        ok = (w.node_ok and len(got) == len(cases) + 1 and all(x == {"kind": "friend", "code": None} for x in got[:len(cases)]) and got[-1] == {"kind": "friend", "code": CODE}
              and wrapped and sent.count("link_taken") == n and h["code"] == GROUPED and h["name"] == "" and h["go"] is True and quiet)
        report("MW45", ok, f"the bridge hands the page {len(got)} links of {n} messages (one of another kind is given to no one): the {len(cases)} whose code is not nine digits as not whole "
               f"{all(x == {'kind': 'friend', 'code': None} for x in got[:len(cases)])}, the whole one as its kind and its digits alone {got[-1:] == [{'kind': 'friend', 'code': CODE}]}; each message "
               f"answered link_taken {sent.count('link_taken')} of {n} (the answer seen {wrapped}); a message that names a name and an acceptance fills the code alone: name "
               f"\"{h['name']}\", Accept off {h['go']}, the node asked nothing {quiet} (137.4, LK-I1, LK-I4)")
    finally:
        w.close()


PASTE = """(text) => { const e = document.querySelector('#fr-card [data-f=icode]'); e.focus();
  const d = new DataTransfer(); d.setData('text', text);
  const ev = new ClipboardEvent('paste', { clipboardData: d, bubbles: true, cancelable: true });
  e.dispatchEvent(ev); return ev.defaultPrevented; }"""


def mw59():
    """137.10: a link pasted into the code's field fills the nine digits and accepts nothing; one that does not read says so"""
    good = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.8, {"state": "done", "friend": FA, "_lines": [fr(FA, made=1765300000, ndev=1, up_=1, seen=0)]}]]}
    w = home_win([], pake={"enter": good})
    try:
        p = w.p
        got = place(w, 0)
        click(w, "#fr-card [data-c=have]")
        waitj(p, "!!document.querySelector('#fr-card [data-f=icode]')", 4000)
        hint = w.q("#fr-codeh")
        plain = p.evaluate(PASTE, GROUPED)                 # a code pasted is left to the field
        held = p.evaluate(PASTE, "  " + LINK + CODE + "\n")   # a link is taken by the page
        filled = waitj(p, f"(document.querySelector('#fr-card [data-f=icode]') || {{}}).value === {GROUPED!r}", 6000)
        h = p.evaluate(HAVE)
        f1 = w.focus()
        wait_for(lambda: False, 1.0)
        quiet = entered(w) == []
        bads = []
        for name, text in (("another scheme", "https://example.org/friend/" + CODE), ("eight digits", LINK + CODE[:8]), ("a query added", LINK + CODE + "?a=1"), ("words", "hello there")):
            p.evaluate(PASTE, text)
            said = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w('fr.link.paste')!r}", 4000)
            s = p.evaluate(HAVE)
            bads.append((name, bool(said) and s["code"] == GROUPED and entered(w) == []))
            p.evaluate(PASTE, LINK + CODE)                 # a good one again takes the words away
            waitj(p, "!document.querySelector('#fr-card .m-bad')", 4000)
        typed(w, "#fr-card [data-f=iname]", A_NAME)
        click(w, "#fr-card [data-f=go]")
        done = waitj(p, "!!document.querySelector('#fr-card .m-okline')", 8000)
        line = (entered(w) or [""])[-1].split(" ")
        ok = (w.node_ok and got and hint == w.w("fr.acc.hint") and plain is False and held is True and filled and h["name"] == "" and h["go"] is True and h["got"] == w.w("fr.link.got")
              and f1 == "iname" and quiet and all(b for _, b in bads) and done and line[:3] == ["pake", "enter", CODE])
        report("MW59", ok, f"the hint \"{hint}\"; a pasted code is left to the field {plain is False}; a pasted link is taken {held is True} and its nine digits fill the field {bool(filled)}, "
               f"\"{h['got']}\", the focus on the name {f1}, Accept off {h['go']}; a second later the node was asked nothing {quiet} (LK-I1); links that do not read, each said and the field "
               f"unchanged: {bads}; the name typed and Accept pressed: the node's line {line[:2]} with the digits {line[2:3] == [CODE]}, done {bool(done)}")
    finally:
        w.close()


def mw60():
    """137.10: the link's QR picture. While the page keeps it off: the encoder is loaded and no picture is in the card;
    turned on: one picture of 29 modules and four light ones around, labelled, the link above it as text"""
    show = {"answer": f"code {CODE} life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}]]}
    w = home_win([], pake={"show": show})
    try:
        p = w.p
        got = place(w, 0)
        click(w, "#fr-card [data-c=new]")
        typed(w, "#fr-card [data-f=iname]", A_NAME)
        click(w, "#fr-card [data-f=go]")
        code = waitj(p, "!!document.querySelector('#fr-card .dn-code')", 8000)
        s = p.evaluate("""() => { const b = document.getElementById('fr-qr'), v = b && b.querySelector('svg'), l = document.getElementById('fr-link');
          return { enc: !!(window.DNQR && DNQR.matrix), box: !!b, view: v ? v.getAttribute('viewBox') : null, role: v ? v.getAttribute('role') : null,
                   label: v ? v.getAttribute('aria-label') : null, cap: b ? (b.querySelector('figcaption') || {}).textContent : null, link: l ? l.textContent.trim() : null,
                   after: !!(b && l && (l.compareDocumentPosition(b) & 4)), w: v ? v.getBoundingClientRect().width : 0 }; }""")
        if s["box"]:
            ok = (s["enc"] and s["view"] == "0 0 37 37" and s["role"] == "img" and s["label"] == w.w("fr.inv.qralt") and s["cap"] == w.w("fr.inv.qrh") and s["link"] == LINK + CODE
                  and s["after"] and s["w"] >= 120)
            said = f"on: one picture {s['view']}, role {s['role']}, \"{s['label']}\", \"{s['cap']}\", after the link's text {s['after']}, {s['w']} px wide"
        else:
            ok = s["enc"] and s["link"] == LINK + CODE
            said = f"off (friends.js QR_ON): no picture in the card, the link as text {s['link'] == LINK + CODE}"
        report("MW60", bool(w.node_ok and got and code and ok), f"the encoder loaded {s['enc']}; the picture is {said}")
    finally:
        w.close()


TESTS = {"MW33": mw33, "MW34": mw34, "MW35": mw35, "MW36": mw36, "MW37": mw37, "MW38": mw38, "MW42": mw42, "MW43": mw43, "MW44": mw44, "MW45": mw45, "MW59": mw59, "MW60": mw60}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
