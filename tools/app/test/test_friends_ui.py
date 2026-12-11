#!/usr/bin/env python3
"""The place Friends (docs/program-spec.md 133.3 and 133.6; design spec 9b2): MW33-MW38, and the invite link's MW42-MW45
(section 137: they need the engine and the frame of round P139, named by DN_ENGINE and DN_SHELL), and 137.10's MW59 and MW60
(a pasted link, the link's QR picture: the engine of round P142), and section 140's MW61-MW67 (the keyed invite: the
engine and the frame of round P143; the fake node answers directory-spec 3b.12's lines), in the Windows frame through
its test port, on the real engine with test_profile's profile and fake_node.py's `dir friend` lines and friend's `pake`
slot (MARKDIR/friends.json), as test_friends does. Every key, name and code is the suite's own.

    python tools/app/test/test_friends_ui.py [MW33 ...]

DN_ENGINE (default dn-engine-p143.exe) and DN_SHELL (default dn-shell-p143.exe) choose the programs.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p143.exe"))
os.environ.setdefault("DN_SHELL", os.path.join(ROOT, "tools", "app", "shell", "win", "out", "dn-shell-p143.exe"))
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
        # P157d: the rows a person sees. Since P140 (138.5) the menu holds a Credits row after "My friends", hidden while
        # there is no source (this case's node has none: CRD-I8, as test_credits_ui MW46 reads it); P156 counted it
        menu = p.evaluate("[...document.querySelectorAll('#menu [data-place]')].filter(b => !b.hidden).map(b => b.getAttribute('data-place'))")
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


LINK_N = [0]   # section 159: this suite's count of the links it gave, as a frame counts the links it holds


def frame_says(w, m):
    """a message as the frame's own (137.4): given to the page's bridge the way WebView2 gives one. Section 159 (P150,
    166.3): a link's message carries its number after `kind`, as a frame's does: 1 for the first, one more at each"""
    import json
    if m.get("shell") == "link" and "n" not in m:
        LINK_N[0] += 1
        m = dict([("shell", "link"), ("kind", m.get("kind")), ("n", LINK_N[0])] + [(k, v) for k, v in m.items() if k not in ("shell", "kind")])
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
        # P157d: the home's half judged and its window closed BEFORE the joined computer's opens: each Win starts its
        # own sync Playwright (test_shell's Shell.start), and a second one in the same thread while the first runs stops
        # with "using Playwright Sync API inside the asyncio loop" (P156), leaving the second frame running (its Popen
        # came first, and Win could not close a Shell that never returned)
        home_ok = (w.node_ok and a["say"] == w.w("fr.link.bad") and a["menu"] and a["code"] is None and left["menu"] and left["code"] is None and left["say"] is None
                   and b["say"] == w.w("fr.f.busy") and open_still and quiet)
        text = p.evaluate("document.body.innerText")
        w.close()
        w = None
        j = joined_win(TWO)
        place(j, 2)
        link_in(j, "135792468")
        waitj(j.p, "!!document.getElementById('fr-linksay') && !document.getElementById('fr-linksay').hidden", 6000)
        c = j.p.evaluate(HAVE)
        jquiet = taken(j.e, "frpake") == []
        text += j.p.evaluate("document.body.innerText")
        ok = (home_ok and j.node_ok and c["say"] == j.w("fr.link.nothome") and c["hidden"] and jquiet and "135792468" not in text and "135 792 468" not in text)
        report("MW44", ok, f"a link that is not whole: \"{a['say']}\", the two buttons still there {a['menu']}, no field {a['code'] is None}; a link taken, then another place and back: the "
               f"fields gone {left['menu'] and left['code'] is None} and no words left {left['say'] is None}; with a code of this computer's own open: \"{b['say']}\", the open card untouched "
               f"{open_still}, the node asked nothing {quiet}; on a joined computer: \"{c['say']}\", the card hidden {c['hidden']}, the node asked nothing {jquiet}; the refused link's digits "
               f"nowhere on either page {'135792468' not in text and '135 792 468' not in text} (137.3, 137.5)")
    finally:
        if j:
            j.close()
        if w:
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


# ---------------------------------------------------------------- program-spec 140 (P143): the keyed invite
# The fake node answers directory-spec 3b.12's lines when friends.json holds "invite" (test_friends.py's FD17 on). The
# invite's text is the suite's own made-up one; one that must not be over is made by TF.inv_live().
INV = TF.INV
KCARD = """() => { const c = document.getElementById('fr-card'), x = (s) => { const e = c.querySelector(s); return e ? e.textContent.trim() : null; };
  const go = c.querySelector('[data-f=go]'), n = c.querySelector('[data-f=iname]'), s = document.getElementById('fr-linksay');
  return { send: x('#fr-ksend'), link: x('#fr-link'), until: x('#fr-until'), codeh: x('#fr-codeh2'), code: x('.dn-code'), nocode: x('#fr-nocode'), found: x('#fr-found'),
           cancel: x('[data-c=cancel]'), say: x('.pr-say'), lookh: x('#fr-lookh'), okline: x('.m-okline span'), doneh: x('#fr-doneh'), bad: x('.m-bad'), gap: x('#fr-gap'),
           ready: x('#fr-ready'), who: x('#fr-who'), name: n ? n.value : null, go: go ? go.disabled : null, icode: !!c.querySelector('[data-f=icode]'),
           menu: !!c.querySelector('[data-c=new]'), hidden: c.hidden, linksay: s && !s.hidden ? s.textContent.trim() : null,
           order: [...c.querySelectorAll('#fr-link, .dn-code')].map(e => e.id) }; }"""
HAS_TIME = "(s) => /[0-9]{1,2}[:.٫][0-9]{2}/.test(s || '')"


def invite_in(w, text):
    frame_says(w, {"shell": "link", "kind": "friend", "invite": text})


def takes(w):
    return [x for x in taken(w.e) if x.startswith("dir friend invite-take ")]


def made_by(w, name_):
    """the invite card filled and pressed: "Invite a friend", the name, "Make the invite" """
    click(w, "#fr-card [data-c=new]")
    typed(w, "#fr-card [data-f=iname]", name_)
    click(w, "#fr-card [data-f=go]")


def nowhere(w, text):
    """no run of 20 characters of an invite's text anywhere in the page's document (LK-I12): its text, its attributes, its fields' values"""
    doc = w.p.evaluate("document.documentElement.outerHTML + ' ' + [...document.querySelectorAll('input, textarea')].map(e => e.value).join(' ')")
    return not any(text[k:k + 20] in doc for k in range(0, 121 - 20, 7))


def mw61():
    """the invite card with a keyed link: the link first with what it is and until when, the code as the other way, one cancel"""
    w = home_win([], pake={"show": TF.SHOW}, invite={})
    try:
        p = w.p
        got = place(w, 0)
        p.evaluate(CLIP)
        menu = p.evaluate(CARD)
        made_by(w, C_NAME)
        shown = waitj(p, f"(document.getElementById('fr-link') || {{}}).textContent === {LINK + INV!r}", 8000)
        k = p.evaluate(KCARD)
        f1 = w.focus()
        way = w.q("#fr-link", "dir")
        timed = p.evaluate(HAS_TIME, k["until"])
        pre = w.w("fr.k.until").split("{t}")[0]
        click(w, "#fr-card [data-c=copylink]")
        copied = waitj(p, f"window.__copied === {LINK + INV!r} && document.querySelector('#fr-card [data-c=copylink] span').textContent === {w.w('fr.inv.copied')!r}", 4000)
        click(w, "#fr-card [data-c=copy]")
        digits = waitj(p, f"window.__copied === {CODE!r}", 4000)
        click(w, "#fr-card [data-c=cancel]")
        back = waitj(p, "!!document.querySelector('#fr-card [data-c=new]') && !document.getElementById('fr-link')", 6000)
        both = wait_for(lambda: "pake cancel friend" in taken(w.e, "frpake") and "dir friend invite-cancel made" in taken(w.e), 4)
        ok = (w.node_ok and got and [b[1] for b in menu["btns"]] == [w.w("fr.inv.new"), w.w("fr.inv.have")] and menu["lead"] == w.w("fr.inv.s") and shown
              and k["send"] == w.w("fr.k.send").replace("{name}", C_NAME) and k["link"] == LINK + INV and len(k["link"]) == 139 and way == "ltr"
              and (k["until"] or "").startswith(pre) and timed and k["codeh"] == w.w("fr.k.codeh") and k["code"] == GROUPED and k["order"] == ["fr-link", "fr-code"]
              and k["cancel"] == w.w("fr.k.cancel") and f1 == "link" and copied and digits and back and bool(both))
        report("MW61", ok, f"the card's two doors {[b[1] for b in menu['btns']]} under \"{menu['lead']}\"; after the name and the press: \"{k['send']}\" {k['send'] == w.w('fr.k.send').replace('{name}', C_NAME)}; "
               f"the link whole, 139 characters, left to right {k['link'] == LINK + INV}/{way}; \"{k['until']}\" names a time {timed}; then \"{k['codeh']}\" and the code grouped {k['code'] == GROUPED}; "
               f"the link before the code {k['order']}; the focus on the link {f1}; \"Copy the link\" gives the link {bool(copied)}, the code's Copy the digits {bool(digits)}; "
               f"\"{k['cancel']}\" takes the card back to its doors {bool(back)} and ends both at the node {bool(both)} (140.1, 140.2)")
    finally:
        w.close()


def mw62():
    """the inviting side's states and endings, in both languages"""
    w = home_win([], pake={"show": TF.SHOW}, invite={})
    try:
        p = w.p
        out = []
        for ar in (False, True):
            if ar:
                p.evaluate("DNMain.look('ar')")
                time.sleep(0.4)
            W = lambda key: w.w(key, ar)   # noqa: E731
            place(w)
            # the link opened, then done: the done line and the line that says what "used" on the other side means
            key = TF.key("P143 a friend by a link, " + ("ar" if ar else "en"))
            new = {"answer": f"invite {INV} life 86400", "events": [[0.1, {"state": "waiting"}], [1.0, {"state": "signing"}], [1.5, {"state": "done", "friend": key, "_lines": TF.new_friend(key, C1)}]]}
            frscript(w.e, lines=[], pake={"show": TF.SHOW}, invite={"new": new})
            made_by(w, C_NAME)
            opened = waitj(p, f"(document.querySelector('#fr-card .pr-say') || {{}}).textContent === {W('fr.k.opened')!r}", 6000)
            hidden = p.evaluate("!document.getElementById('fr-link') && !document.querySelector('#fr-card .dn-code')")
            done = waitj(p, "!!document.querySelector('#fr-card .m-okline')", 8000)
            k = p.evaluate(KCARD)
            good = (opened and hidden and done and k["okline"] == W("fr.inv.done").replace("{name}", C_NAME) and k["doneh"] == W("fr.k.doneh").replace("{name}", C_NAME))
            click(w, "#fr-card [data-c=ok]")
            waitj(p, "!!document.querySelector('#fr-card [data-c=new]')", 6000)
            ends = []
            for word, want, gap in (("expired", "fr.k.f.expmade", True), ("clocks apart", "fr.f.clock", False), ("too many friends", "fr.f.full", False), ("your own invite", "fr.k.f.own", False),
                                    ("no answer", "fr.k.f.no_answer", False), ("a word of a later node", "fr.k.f.other", False)):
                new = {"answer": f"invite {INV} life 86400", "events": [[0.1, {"state": "waiting"}], [0.6, {"state": "failed", "why": word}]]}
                frscript(w.e, lines=[], pake={"show": TF.SHOW}, invite={"new": new})
                made_by(w, C_NAME)
                said = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {W(want)!r}", 6000)
                f = p.evaluate(KCARD)
                raw = word in p.evaluate("document.body.innerText")
                ends.append((word, bool(said) and (f["gap"] == W("fr.k.gap") if gap else f["gap"] is None) and f["link"] is None and not raw))
                click(w, "#fr-card [data-c=ok]")
                waitj(p, "!!document.querySelector('#fr-card [data-c=new]')", 6000)
            out.append(("Arabic" if ar else "English", bool(good) and all(b for _, b in ends), f"opened {bool(opened)}, the link and the code gone from the card {hidden}, done \"{k['okline']}\" with "
                        f"\"{k['doneh']}\"; the endings {ends}"))
        bad = [f"{n}: {d}" for n, ok, d in out if not ok]
        report("MW62", w.node_ok and not bad, "the inviting side: the link opened, then done with its second line; ran out with 140.8's line; the clocks, too many friends, this owner's own, no answer, "
               "another word; never the node's own word on the page; " + "; ".join(f"{n} {'ok' if ok else 'NO'}" for n, ok, _ in out) + ("" if not bad else " | " + " | ".join(bad)) + " (140.2, LK-I17)")
    finally:
        w.close()


def mw63():
    """a keyed link from outside: the card that takes it; the sender not known; nothing sent before the press; the text nowhere in the page"""
    take = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [1.5, {"state": "signing"}], [1.0, {"state": "done", "friend": FA, "_lines": TF.new_friend(FA, C1)}]]}
    w = home_win([], invite={"take": take})
    try:
        p = w.p
        live = TF.inv_live()
        w.settings()                                    # another place than Friends
        invite_in(w, live)
        there = waitj(p, "!document.getElementById('place-friends').hidden && !!document.getElementById('fr-ready')", 8000)
        k = p.evaluate(KCARD)
        f1 = w.focus()
        timed = p.evaluate(HAS_TIME, k["ready"])
        wait_for(lambda: False, 1.0)
        quiet = takes(w) == [] and entered(w) == []
        unseen = nowhere(w, live)
        typed(w, "#fr-card [data-f=iname]", A_NAME)
        on = not p.evaluate("document.querySelector('#fr-card [data-f=go]').disabled")
        click(w, "#fr-card [data-f=go]")
        looking = waitj(p, f"(document.querySelector('#fr-card .pr-say') || {{}}).textContent === {w.w('fr.k.looking')!r}", 6000)
        lk = p.evaluate(KCARD)
        unseen2 = nowhere(w, live)
        signing = waitj(p, f"(document.querySelector('#fr-card .pr-say') || {{}}).textContent === {w.w('fr.acc.joining')!r}", 6000)
        done = waitj(p, "!!document.querySelector('#fr-card .m-okline')", 8000)
        dk = p.evaluate(KCARD)
        line = (takes(w) or [""])[-1].split(" ")
        row = waitj(p, f"[...document.querySelectorAll('#fr-list .dv-row')].some(r => r.getAttribute('data-id') === {FA[:16]!r} && r.querySelector('.dv-who b').textContent === {A_NAME!r})", 10000)
        ok = (w.node_ok and there and (k["ready"] or "").startswith(w.w("fr.k.ready").split("{t}")[0]) and timed and k["who"] == w.w("fr.k.who") and k["name"] == "" and k["go"] is True
              and not k["icode"] and f1 == "iname" and quiet and unseen and on and looking and (lk["lookh"] or "").startswith(w.w("fr.k.lookh").split("{t}")[0]) and unseen2
              and signing and done and dk["okline"] == w.w("fr.inv.done").replace("{name}", A_NAME) and dk["doneh"] is None
              and len(line) == 5 and line[3] == live and row)
        report("MW63", ok, f"a keyed link received in another place opens Friends on the card that takes it {bool(there)}: \"{k['ready']}\" (a time {timed}), \"{k['who']}\" {k['who'] == w.w('fr.k.who')}, "
               f"no code field {not k['icode']}, the name empty with the focus {f1}, Accept off {k['go']}; a second later the node was asked nothing {quiet} (LK-I10); the text nowhere in the "
               f"page's document {unseen} (LK-I12); a name turns Accept on {on}; pressed: \"{lk['say']}\" with \"{lk['lookh']}\", the text still nowhere {unseen2}; then adding {bool(signing)}, "
               f"done \"{dk['okline']}\" with no second line on this side {dk['doneh'] is None}; the node got the text once with a name of its own {len(line) == 5 and line[3] == live}; the row {bool(row)} (140.3)")
    finally:
        w.close()


def mw64():
    """the taking side's endings, each in words; the cancel while it looks"""
    w = home_win([], invite={})
    try:
        p = w.p
        place(w, 0)
        ends = []
        for word, want, gap in (("used", "fr.k.f.used", False), ("expired", "fr.k.f.exptaken", True), ("clocks apart", "fr.f.clock", False), ("too many friends", "fr.f.full", False),
                                ("your own invite", "fr.k.f.own", False), ("bad offer", "fr.k.f.no_answer", False), ("peers file", "fr.k.f.othertaken", False)):
            take = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.6, {"state": "failed", "why": word}]]}
            frscript(w.e, lines=[], invite={"take": take})
            invite_in(w, TF.inv_live())
            waitj(p, "!!document.getElementById('fr-ready')", 6000)
            typed(w, "#fr-card [data-f=iname]", A_NAME)
            click(w, "#fr-card [data-f=go]")
            said = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w(want)!r}", 6000)
            f = p.evaluate(KCARD)
            # P157d: the page's own sentence for `used` holds the word itself ("Someone has already used this invite
            # link...", words.js fr.k.f.used since P143), so the node's word is looked for in the page with that sentence
            # taken out: anywhere else it is still the node's word shown (LK-I17)
            raw = word in p.evaluate("document.body.innerText").replace(w.w(want), "")
            ends.append((word, bool(said) and (f["gap"] == w.w("fr.k.gap") if gap else f["gap"] is None) and not raw))
            click(w, "#fr-card [data-c=ok]")
            waitj(p, "!!document.querySelector('#fr-card [data-c=new]')", 6000)
        frscript(w.e, lines=[], invite={})
        invite_in(w, TF.inv_live())
        waitj(p, "!!document.getElementById('fr-ready')", 6000)
        typed(w, "#fr-card [data-f=iname]", A_NAME)
        click(w, "#fr-card [data-f=go]")
        waitj(p, f"(document.querySelector('#fr-card .pr-say') || {{}}).textContent === {w.w('fr.k.looking')!r}", 6000)
        click(w, "#fr-card [data-c=cancel]")
        back = waitj(p, "!!document.querySelector('#fr-card [data-c=new]')", 6000)
        told = wait_for(lambda: "dir friend invite-cancel taken" in taken(w.e), 4)
        ok = w.node_ok and all(b for _, b in ends) and back and bool(told)
        report("MW64", ok, f"the taking side's endings, each in its words and never the node's: {ends}; Cancel while it looks takes the card back {bool(back)} and tells the node {bool(told)} (140.3, LK-I17)")
    finally:
        w.close()


def mw65():
    """what the page finds before the card that takes an invite: each with its words, nothing kept, nothing sent"""
    w = home_win([], pake={"show": TF.SHOW}, invite={})
    j = None
    try:
        p = w.p
        place(w, 0)
        live = TF.inv_live()
        out = []
        invite_in(w, INV)                               # its own time is long past
        waitj(p, "!!document.getElementById('fr-linksay') && !document.getElementById('fr-linksay').hidden", 6000)
        a = p.evaluate(KCARD)
        out.append(("an invite that has run out", a["linksay"] == w.w("fr.k.over") and a["menu"] and a["ready"] is None))
        invite_in(w, INV[:-1])                          # the bridge takes it as a link that is not whole
        waitj(p, f"(document.getElementById('fr-linksay') || {{}}).textContent === {w.w('fr.link.bad')!r}", 6000)
        b = p.evaluate(KCARD)
        out.append(("a text that is not whole", b["linksay"] == w.w("fr.link.bad") and b["menu"]))
        made_by(w, C_NAME)                              # an invite of this computer's own is open
        waitj(p, "!!document.getElementById('fr-link')", 8000)
        invite_in(w, live)
        waitj(p, f"(document.getElementById('fr-linksay') || {{}}).textContent === {w.w('fr.f.busy')!r}", 6000)
        c = p.evaluate(KCARD)
        out.append(("another invite open", c["linksay"] == w.w("fr.f.busy") and c["link"] == LINK + INV and c["ready"] is None))
        click(w, "#fr-card [data-c=cancel]")
        waitj(p, "!!document.querySelector('#fr-card [data-c=new]')", 6000)
        invite_in(w, live)                              # taken, then the place left: nothing of it is there on return
        waitj(p, "!!document.getElementById('fr-ready')", 6000)
        w.settings()
        place(w)
        d = p.evaluate(KCARD)
        out.append(("the place left", d["menu"] and d["ready"] is None and d["linksay"] is None))
        invite_in(w, live)                              # Back drops it
        waitj(p, "!!document.getElementById('fr-ready')", 6000)
        click(w, "#fr-card [data-c=back]")
        e_ = p.evaluate(KCARD)
        out.append(("Back", e_["menu"] and e_["ready"] is None))
        quiet = takes(w) == []
        # P157d: the home's page read and its window closed BEFORE the joined computer's opens (one sync Playwright at a
        # time in a thread; P156 broke here with "using Playwright Sync API inside the asyncio loop": see MW44)
        home_ok, unseen = w.node_ok, nowhere(w, live)
        w.close()
        w = None
        j = joined_win(TWO)
        place(j, 2)
        invite_in(j, live)
        waitj(j.p, "!!document.getElementById('fr-linksay') && !document.getElementById('fr-linksay').hidden", 6000)
        f = j.p.evaluate(KCARD)
        out.append(("a joined computer", f["linksay"] == j.w("fr.link.nothome") and f["hidden"]))
        jquiet = [x for x in taken(j.e) if x.startswith("dir friend invite-")] == []
        unseen = unseen and nowhere(j, live)
        ok = home_ok and j.node_ok and all(g for _, g in out) and quiet and jquiet and unseen
        report("MW65", ok, f"before the card: {out}; the node asked to take nothing on either computer {quiet}/{jquiet}; the text nowhere in either page's document {unseen} (140.3, LK-I10, LK-I12)")
    finally:
        if j:
            j.close()
        if w:
            w.close()


def mw66():
    """a keyed link pasted into the field of "I have an invite": the card that takes it, the typed name kept; one that does not read"""
    take = {"answer": "ok", "events": [[0.1, {"state": "looking"}]]}
    w = home_win([], invite={"take": take})
    try:
        p = w.p
        place(w, 0)
        live = TF.inv_live()
        click(w, "#fr-card [data-c=have]")
        waitj(p, "!!document.querySelector('#fr-card [data-f=icode]')", 4000)
        hint = w.q("#fr-codeh")
        p.evaluate(PASTE, LINK + INV[:60])              # cut on its way
        cut = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w('fr.link.paste')!r}", 4000)
        p.evaluate(PASTE, LINK + INV)                   # whole, and over
        over = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w('fr.k.over')!r}", 4000)
        typed(w, "#fr-card [data-f=iname]", A_NAME)
        held = p.evaluate(PASTE, "  " + LINK + live.upper() + "\n")
        card = waitj(p, "!!document.getElementById('fr-ready')", 6000)
        k = p.evaluate(KCARD)
        wait_for(lambda: False, 0.8)
        quiet = takes(w) == []
        unseen = nowhere(w, live) and nowhere(w, live.upper())
        click(w, "#fr-card [data-f=go]")
        looking = waitj(p, f"(document.querySelector('#fr-card .pr-say') || {{}}).textContent === {w.w('fr.k.looking')!r}", 6000)
        line = (takes(w) or [""])[-1].split(" ")
        ok = (w.node_ok and hint == w.w("fr.acc.hint") and cut and over and held is True and card and k["name"] == A_NAME and k["go"] is False and not k["icode"] and quiet and unseen
              and looking and len(line) == 5 and line[3] == live)
        report("MW66", ok, f"the hint \"{hint}\"; a keyed link cut on its way: \"{w.w('fr.link.paste')}\" {bool(cut)}; a whole one whose time has passed: \"{w.w('fr.k.over')}\" {bool(over)}; a living one in "
               f"upper case: the page takes the paste {held is True} and shows the card that takes it {bool(card)}, the name typed before kept {k['name'] == A_NAME}, Accept on {k['go'] is False}; "
               f"the node asked nothing before the press {quiet}; the text nowhere in the document {unseen}; pressed: looking {bool(looking)}, the node got the text in lower case {line[3:4] == [live]} (140.3, 137.10)")
    finally:
        w.close()


def mw67():
    """an invite found at the engine's start (no link, no name), its cancel; and the card after the node restarted (the link kept, the code gone)"""
    import signal
    from test_pair import node_pids
    w = home_win([], pake={"show": TF.SHOW}, invite={"kept": 5000})
    try:
        p = w.p
        place(w, 0)
        found = waitj(p, "!!document.getElementById('fr-found')", 10000)
        k = p.evaluate(KCARD)
        timed = p.evaluate(HAS_TIME, k["found"])
        click(w, "#fr-card [data-c=cancel]")
        back = waitj(p, "!!document.querySelector('#fr-card [data-c=new]')", 6000)
        told = wait_for(lambda: "dir friend invite-cancel made" in taken(w.e), 4)
        frscript(w.e, lines=[], pake={"show": TF.SHOW}, invite={})
        made_by(w, C_NAME)
        waitj(p, f"(document.getElementById('fr-link') || {{}}).textContent === {LINK + INV!r}", 8000)
        frscript(w.e, lines=[], pake={"show": TF.SHOW}, invite={"kept": 5000})   # what the next node will hold: the invite taken up from its file
        for pid in node_pids(w.e):
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        nocode = waitj(p, "!!document.getElementById('fr-nocode') && !document.querySelector('#fr-card .dn-code')", 20000)
        r = p.evaluate(KCARD)
        wait_for(lambda: len([x for x in taken(w.e) if x == "dir friend invite-status"]) >= 2, 40)
        time.sleep(1.0)
        s = p.evaluate(KCARD)
        ok = (w.node_ok and found and (k["found"] or "").startswith(w.w("fr.k.found").split("{t}")[0]) and timed and k["link"] is None and k["code"] is None and k["cancel"] == w.w("fr.k.cancel")
              and back and bool(told) and nocode and r["link"] == LINK + INV and r["nocode"] == w.w("fr.k.nocode") and r["send"] == w.w("fr.k.send").replace("{name}", C_NAME)
              and s["link"] == LINK + INV and s["bad"] is None)
        report("MW67", ok, f"an invite the node held at the engine's start: \"{k['found']}\" (a time {timed}), no link and no code on the card {k['link'] is None and k['code'] is None}, "
               f"\"{k['cancel']}\" takes it away {bool(back)} and tells the node {bool(told)}; the node stopped while an invite showed: the link stays {r['link'] == LINK + INV}, the code leaves "
               f"with \"{r['nocode']}\" {bool(nocode)}; after the node's return the card still shows the link and no failure {s['link'] == LINK + INV and s['bad'] is None} (140.2)")
    finally:
        w.close()


TESTS = {"MW33": mw33, "MW34": mw34, "MW35": mw35, "MW36": mw36, "MW37": mw37, "MW38": mw38, "MW42": mw42, "MW43": mw43, "MW44": mw44, "MW45": mw45, "MW59": mw59, "MW60": mw60,
         "MW61": mw61, "MW62": mw62, "MW63": mw63, "MW64": mw64, "MW65": mw65, "MW66": mw66, "MW67": mw67}


# ---- section 163 (round P150): an invite made for one person, in the window. Written, not run
BCARD = """() => { const c = document.getElementById('fr-card'), x = (s) => { const e = c.querySelector(s); return e ? e.textContent.trim() : null; };
  const k = c.querySelector('[data-f=ikey]');
  return { forl: x('label[for=fr-for]'), forh: x('#fr-forh'), key: k ? k.value : null, keydir: k ? k.getAttribute('dir') : null, bad: x('.m-bad'), send: x('#fr-ksend'), link: x('#fr-link'),
           nocode: x('#fr-nocode'), code: x('.dn-code'), codeh: x('#fr-codeh2'), found: x('#fr-found'), doneh: x('#fr-doneh'), okline: x('.m-okline span'),
           mine: x('#fr-mineh'), show: x('[data-c=showkey]'), mykey: x('#fr-mykey'), copykey: x('[data-c=copykey] span'), nokey: x('#fr-nokey'), menu: !!c.querySelector('[data-c=new]') }; }"""
HEX64 = "(() => /[0-9a-f]{64}/.test(document.documentElement.outerHTML.replace(/\\s/g, '')))()"


def own_key(w):
    return w.p.evaluate("DNE.call('friend.key').then(m => (m.r || {}).key || '')")


def bound_by(w, name_, key_):
    click(w, "#fr-card [data-c=new]")
    typed(w, "#fr-card [data-f=iname]", name_)
    typed(w, "#fr-card [data-f=ikey]", key_)
    click(w, "#fr-card [data-f=go]")


def mw101():
    """163.2: the form's second field and its line; a key pasted in groups makes a bound invite: the link, who it works
    for, no code and its line; one line to the node with the key and no code asked; in Arabic"""
    w = home_win([], pake={"show": TF.SHOW}, invite=TF.bound_script())
    try:
        p = w.p
        got = place(w, 0)
        click(w, "#fr-card [data-c=new]")
        f = p.evaluate(BCARD)
        click(w, "#fr-card [data-c=back]")
        bound_by(w, C_NAME, " ".join(FA[i:i + 4] for i in range(0, 64, 4)).upper())
        shown = waitj(p, f"(document.getElementById('fr-link') || {{}}).textContent === {LINK + INV!r}", 8000)
        k = p.evaluate(BCARD)
        lines = [x for x in taken(w.e) if x.startswith("dir friend invite-new ")]
        pakes = [x for x in taken(w.e, "frpake") if x.startswith("pake show")]
        p.evaluate("DNMain.look('ar')")
        waitj(p, "document.documentElement.dir === 'rtl' && !!document.getElementById('fr-link')", 8000)
        a = p.evaluate(BCARD)
        ar = a["send"] == w.w("fr.b.send", True).replace("{name}", C_NAME) and a["nocode"] == w.w("fr.b.nocode", True)
        ok = (w.node_ok and got and f["forl"] == w.w("fr.b.for") and f["forh"] == w.w("fr.b.forh") and f["key"] == "" and f["keydir"] == "ltr" and shown
              and k["send"] == w.w("fr.b.send").replace("{name}", C_NAME) and k["nocode"] == w.w("fr.b.nocode") and k["code"] is None and k["codeh"] is None
              and len(lines) == 1 and lines[0].endswith(" for " + FA) and not pakes and ar)
        report("MW101", ok, f"the field \"{f['forl']}\" and its line {f['forh'] == w.w('fr.b.forh')}; after the name, the key and the press: \"{k['send']}\"; \"{k['nocode']}\"; no code on the card {k['code'] is None}; "
               f"one line to the node with the key {len(lines) == 1 and lines[0].endswith(' for ' + FA)}, no code asked {not pakes}; in Arabic {ar} (163.2, BI-I1)")
    finally:
        w.close()


def mw102():
    """163.2, 163.4: a text that is not a key is refused by the page before the engine is asked; one's own key and a
    program that cannot make such an invite each in words, under the form; the words leave when the field changes; with
    the key cleared an ordinary invite is made"""
    w = home_win([], pake={"show": TF.SHOW}, invite=TF.bound_script(bound=False))
    try:
        p = w.p
        got = place(w, 0)
        me = own_key(w)
        bound_by(w, C_NAME, FA[:-2])
        b1 = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w('fr.b.badkey')!r}", 4000)
        n1 = len([x for x in taken(w.e) if "invite-new" in x])
        f1 = w.focus()
        typed(w, "#fr-card [data-f=ikey]", me)
        gone = waitj(p, "!document.querySelector('#fr-card .m-bad')", 3000)
        click(w, "#fr-card [data-f=go]")
        b2 = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w('fr.b.ownkey')!r}", 6000)
        n2 = len([x for x in taken(w.e) if "invite-new" in x])
        typed(w, "#fr-card [data-f=ikey]", FA)
        click(w, "#fr-card [data-f=go]")
        b3 = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w('fr.b.old')!r}", 6000)
        none = p.evaluate("!document.getElementById('fr-link') && !document.querySelector('#fr-card .dn-code')")
        kept = p.evaluate(BCARD)
        typed(w, "#fr-card [data-f=ikey]", "")
        click(w, "#fr-card [data-f=go]")
        plain_ = waitj(p, f"(document.getElementById('fr-link') || {{}}).textContent === {LINK + INV!r} && !!document.querySelector('#fr-card .dn-code')", 8000)
        ok = w.node_ok and got and len(me) == 64 and b1 and n1 == 0 and f1 == "ikey" and gone and b2 and n2 == 0 and b3 and none and kept["key"] == FA and bool(plain_)
        report("MW102", ok, f"not a key: \"{w.w('fr.b.badkey')}\" {bool(b1)}, the node not asked {n1 == 0}, the focus in the key's field {f1}; the words leave at the next key {bool(gone)}; "
               f"one's own key: \"{w.w('fr.b.ownkey')}\" {bool(b2)}, the node not asked {n2 == 0}; a program with no such invite: \"{w.w('fr.b.old')}\" {bool(b3)}, no invite of any kind {none}, the key still in its field {kept['key'] == FA}; "
               f"with the key cleared an ordinary invite, with its code {bool(plain_)} (163.2, 163.4, BI-I2)")
    finally:
        w.close()


def mw103():
    """163.2 (BI-I4): the card that enters a code holds the way to one's own key: nothing of the key in the page before
    the press; after it the key in groups of four, left to right, and Copy gives it whole; Back takes it away"""
    w = home_win([], pake={"show": TF.SHOW}, invite={})
    try:
        p = w.p
        got = place(w, 0)
        p.evaluate(CLIP)
        click(w, "#fr-card [data-c=have]")
        waitj(p, "!!document.getElementById('fr-mine')", 4000)
        a = p.evaluate(BCARD)
        before = p.evaluate(HEX64)
        click(w, "#fr-card [data-c=showkey]")
        shown = waitj(p, "!!document.getElementById('fr-mykey')", 6000)
        b = p.evaluate(BCARD)
        me = own_key(w)
        way = w.q("#fr-mykey", "dir")
        click(w, "#fr-card [data-c=copykey]")
        copied = waitj(p, f"window.__copied === {me!r} && document.querySelector('#fr-card [data-c=copykey] span').textContent === {w.w('fr.inv.copied')!r}", 4000)
        click(w, "#fr-card [data-c=back]")
        back = waitj(p, "!!document.querySelector('#fr-card [data-c=new]') && !document.getElementById('fr-mykey')", 4000)
        click(w, "#fr-card [data-c=have]")
        again = p.evaluate(BCARD)
        ok = (w.node_ok and got and a["mine"] == w.w("fr.b.mine") + " " + w.w("fr.b.mineh") and a["show"] == w.w("fr.b.show") and a["mykey"] is None and not before and shown and len(me) == 64
              and (b["mykey"] or "").replace(" ", "") == me and len((b["mykey"] or "").split(" ")) == 16 and way == "ltr" and b["copykey"] == w.w("fr.b.copykey") and bool(copied) and bool(back)
              and again["mykey"] is None and again["show"] == w.w("fr.b.show"))
        report("MW103", ok, f"under the code's form: \"{a['mine']}\" and \"{a['show']}\"; no key in the page before the press {not before}; after it the key in 16 groups {len((b['mykey'] or '').split(' ')) == 16}, {way}; "
               f"\"{b['copykey']}\" gives it whole {bool(copied)}; Back takes it away {bool(back)} and the card asks again {again['mykey'] is None} (163.2, BI-I4)")
    finally:
        w.close()


def mw104():
    """163.2: the ending when another key tried a bound invite, in each side's words and both languages; a bound invite
    that ends well shows no line about a link "already used"; a bound invite the node kept shows as a found one"""
    out = []
    ev = {"state": "failed", "why": "not the invited owner"}
    w = home_win([], pake={"show": TF.SHOW}, invite=TF.bound_script(new={"events": [[0.1, {"state": "waiting"}], [1.0, ev]]}))
    try:
        p = w.p
        place(w, 0)
        bound_by(w, C_NAME, FA)
        said = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w('fr.b.f.made')!r}", 10000)
        p.evaluate("DNMain.look('ar')")
        ar = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w('fr.b.f.made', True)!r}", 6000)
        raw = "invited owner" in p.evaluate("document.getElementById('place-friends').textContent")
        out.append(("the making side", w.node_ok and bool(said) and bool(ar) and not raw))
    finally:
        w.close()
    take = {"answer": "ok", "events": [[0.1, {"state": "looking"}], [0.6, dict(ev, said="other")]]}
    w = home_win([], invite={"take": take})
    try:
        p = w.p
        place(w, 0)
        invite_in(w, TF.inv_live())
        waitj(p, "!!document.getElementById('fr-ready')", 8000)
        typed(w, "#fr-card [data-f=iname]", C_NAME)
        click(w, "#fr-card [data-f=go]")
        said = waitj(p, f"(document.querySelector('#fr-card .m-bad') || {{}}).textContent === {w.w('fr.b.f.taken')!r}", 10000)
        out.append(("the taking side", w.node_ok and bool(said)))
    finally:
        w.close()
    new = {"events": [[0.1, {"state": "waiting"}], [0.8, {"state": "signing"}], [0.6, {"state": "done", "friend": FC, "_lines": TF.new_friend(FC, C1)}]]}
    w = home_win([], pake={"show": TF.SHOW}, invite=TF.bound_script(new=new))
    try:
        p = w.p
        place(w, 0)
        bound_by(w, C_NAME, FC)
        done = waitj(p, "!!document.querySelector('#fr-card .m-okline')", 10000)
        k = p.evaluate(BCARD)
        out.append(("used by its owner: no line about a link already used", w.node_ok and bool(done) and k["doneh"] is None and C_NAME in (k["okline"] or "")))
    finally:
        w.close()
    w = home_win([], pake={"show": TF.SHOW}, invite={"kept": 3000, "kept_bound": True})
    try:
        p = w.p
        place(w, 0)
        found = waitj(p, "!!document.getElementById('fr-found')", 10000)
        k = p.evaluate(BCARD)
        out.append(("a bound invite the node kept", w.node_ok and bool(found) and k["link"] is None and k["code"] is None))
    finally:
        w.close()
    report("MW104", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT as said'}" for n, ok in out) + " (163.2)")


TESTS.update({"MW101": mw101, "MW102": mw102, "MW103": mw103, "MW104": mw104})

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
