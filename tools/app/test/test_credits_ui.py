#!/usr/bin/env python3
"""The place Credits (docs/program-spec.md 138.5 and 138.8, round P140): MW46-MW58, in the Windows frame through its
test port, on the real engine with test_profile's profile and the ledger's stand-in source (the JSON file test_credits
scripts, named by --credits-source). The network's ledger is not built (138.1): these cases are about the window and
the engine's ops, not about a ledger. Every key, id and figure is the suite's own.
MW68-MW74 (138.11, round P144): the node as the source, fake_node.py's `dir pay` scripted by MARKDIR/pay.json; the
addresses are the fake's own (test_credits.pay_addr), never the ledger's real check. Written, not run.
MW75-MW79 (section 142, round P145): the owner's address as a link; MW81 (144.1): the node's word for an owner key a
recovery replaced. Written, not run; they need dn-engine-p145.exe and dn-shell-p145.exe (DN_ENGINE, DN_SHELL).

    python tools/app/test/test_credits_ui.py [MW46 ...]

DN_ENGINE (default dn-engine-p145.exe) and DN_SHELL (default dn-shell-p145.exe) choose the programs.
"""
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p145.exe"))
os.environ.setdefault("DN_SHELL", os.path.join(ROOT, "tools", "app", "shell", "win", "out", "dn-shell-p145.exe"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
from engtest import report, run, wait_for  # noqa: E402
import test_devices as TD  # noqa: E402
from test_devices import NEWK, SELF, dev  # noqa: E402
import test_credits as TC  # noqa: E402
from test_credits import D0, DAY, HISTORY, JOINED_ID, NOBODY, PEER, PEER2, asked, id_ok, script, source  # noqa: E402
from test_credits import A_BAD, A_ME, A_PEER, pay_lines, pay_script  # noqa: E402
from test_pair import home_keys, new_keys  # noqa: E402
from test_pair_ui import Win, waitj  # noqa: E402

GO = "DNMain.go('credits')"
BAL = """() => { const g = id => document.getElementById(id), tx = id => g(id) ? g(id).textContent : null; return {
  fig: (document.querySelector('#cr-fig b') || {}).textContent || null, unit: (document.querySelector('#cr-fig small') || {}).textContent || null,
  tag: tx('cr-unproven'), lead: [...document.querySelectorAll('#cr-bal > p')].map(p => p.textContent),
  ing: tx('cr-ing'), held: tx('cr-held'), proof: tx('cr-proof'), stale: tx('cr-stale') }; }"""
SEND = """() => { const s = document.getElementById('cr-send'), g = id => document.getElementById(id), tx = id => g(id) ? g(id).textContent : null; return {
  fields: !!g('cr-to') && !!g('cr-amt'), to: g('cr-to') ? g('cr-to').value : null, amt: g('cr-amt') ? g('cr-amt').value : null,
  review: s.querySelector('[data-f=review]') ? !s.querySelector('[data-f=review]').disabled : null, hint: tx('cr-amth'),
  tof: tx('cr-tof'), amtf: tx('cr-amtf'), bothf: tx('cr-bothf'), sent: tx('cr-sent'), nothome: tx('cr-nothome'),
  draft: !!g('cr-draft'), say: g('cr-say') ? g('cr-say').querySelector('p').textContent : null, left: tx('cr-left'),
  big: [...s.querySelectorAll('#cr-draft-to b')].map(b => b.textContent), mid: (s.querySelector('#cr-draft-to span') || {}).textContent || '',
  time: (s.querySelector('[data-crtime]') || {}).textContent || null, btns: [...s.querySelectorAll('#cr-draft button')].map(b => [b.getAttribute('data-c'), b.textContent.trim(), b.className.includes('dn-main')]),
  myid: g('cr-myid') ? g('cr-myid').textContent.replace(/\\s/g, '') : null, mybig: [...s.querySelectorAll('#cr-myid b')].map(b => b.textContent),
  copy: (s.querySelector('[data-c=copy] span') || {}).textContent || null }; }"""
ROWS = """() => [...document.querySelectorAll('#cr-hist .cr-item')].map(r => ({ kind: r.getAttribute('data-kind'), what: r.querySelector('.cr-what b').textContent,
  tag: (r.querySelector('.dn-tag') || {}).textContent || '', when: r.querySelector('.cr-what small').textContent, amt: r.querySelector('.cr-amt').textContent,
  label: r.getAttribute('aria-label') || '' }))"""
FOCUS = "(() => { const e = document.activeElement; return e ? (e.getAttribute('data-f') || e.id || e.tagName) : null; })()"


def home_win(with_source=True, **change):
    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)])
        if with_source:
            script(e, **change)
            e.extra += ["--credits-source", source(e)]
    return Win("home", pre=pre)


def joined_win(**change):
    def pre(e):
        new_keys(e)
        TD.script(e, lines=[dev(SELF, "Home PC", "Windows 11", home=1, up_=1, seen=0), dev(NEWK, "This laptop", "Windows 11", self_=1, up_=1, seen=0)])
        script(e, **change)
        e.extra += ["--credits-source", source(e)]
    return Win("joined", pre=pre)


def place(w, ms=12000):
    """the place open with the engine's figures in"""
    waitj(w.p, "DNMain.state().credits === true", ms)
    w.p.evaluate(GO)
    return bool(waitj(w.p, "!document.getElementById('place-credits').hidden && !!document.getElementById('cr-bal') && !document.getElementById('cr-bal').hidden "
                           "&& document.getElementById('cr-bal').children.length > 1", ms))


def click(w, sel):
    w.p.evaluate(f"document.querySelector({sel!r}).click()")


def typed(w, sel, text):
    """a field filled as a person's typing would leave it (the page listens to input)"""
    w.p.evaluate(f"(() => {{ const e = document.querySelector({sel!r}); e.focus(); e.value = {text!r}; e.dispatchEvent(new Event('input', {{ bubbles: true }})); }})()")


def pday(w, t, ar=False, utc=False):
    """a day as the page's own Intl writes it"""
    tz = ", timeZone: 'UTC'" if utc else ""
    return w.p.evaluate(f"new Intl.DateTimeFormat({'ar-EG-u-nu-latn' if ar else 'en-GB'!r}, {{ day: 'numeric', month: 'long', year: 'numeric'{tz} }}).format(new Date({t} * 1000))")


def pago(w, unit, n, ar=False):
    return w.p.evaluate(f"new Intl.RelativeTimeFormat({'ar-u-nu-latn' if ar else 'en'!r}, {{ numeric: 'always' }}).format(-{n}, {unit!r})")


def review(w, to, amt, wait="draft"):
    typed(w, "#cr-to", to)
    typed(w, "#cr-amt", amt)
    click(w, "#cr-send [data-f=review]")
    if wait == "draft":
        return bool(waitj(w.p, "!!document.getElementById('cr-draft')", 6000))
    return bool(waitj(w.p, "!!document.querySelector('#cr-send .m-bad')", 6000))


def mw46():
    """no source (every install): no row in the menu, no command, the place cannot be gone to"""
    w = home_win(with_source=False)
    try:
        p = w.p
        time.sleep(1.0)
        p.evaluate("DNMain.go('talk')")
        p.evaluate("document.getElementById('menu-btn').click()")
        rows = p.evaluate("[...document.querySelectorAll('#menu [data-place]')].filter(b => !b.hidden).map(b => b.getAttribute('data-place'))")
        p.evaluate("document.getElementById('menu-btn').click()")
        p.evaluate("DNCommand.open()")
        cmds = p.evaluate("[...document.querySelectorAll('#cm-list .cm-row b')].map(e => e.textContent)")
        p.evaluate("DNCommand.close()")
        p.evaluate(GO)
        time.sleep(0.5)
        st = p.evaluate("DNMain.state()")
        hidden = p.evaluate("document.getElementById('place-credits').hidden")
        ok = w.node_ok and "credits" not in rows and rows[:3] == ["computers", "friends", "share"] and w.w("cr.t") not in cmds and st.get("credits") is False and st.get("place") != "credits" and hidden
        report("MW46", ok, f"the menu's rows {rows}; the command menu has no Credits {w.w('cr.t') not in cmds}; DNMain says credits {st.get('credits')}; gone to by name: the place is {st.get('place')!r}, "
               f"Credits hidden {hidden} (138.1, CRD-I8)")
    finally:
        w.close()


def mw47():
    """with a source: the menu's third row, the place, the balance's rows"""
    w = home_win()
    try:
        p = w.p
        waitj(p, "DNMain.state().credits === true", 12000)
        p.evaluate("DNMain.go('talk')")
        p.evaluate("document.getElementById('menu-btn').click()")
        rows = p.evaluate("[...document.querySelectorAll('#menu [data-place]')].filter(b => !b.hidden).map(b => b.getAttribute('data-place'))")
        third = p.evaluate("(() => { const b = document.querySelector('#menu [data-place=credits]'); return [b.querySelector('b').textContent, b.querySelector('dn-icon').getAttribute('name'), b.querySelector('small').textContent]; })()")
        click(w, "#menu [data-place=credits]")
        shown = waitj(p, "!document.getElementById('place-credits').hidden && document.getElementById('menu').hidden && !!document.getElementById('cr-fig')", 12000)
        b = p.evaluate(BAL)
        p.evaluate("DNCommand.open()")
        cmds = p.evaluate("[...document.querySelectorAll('#cm-list .cm-row b')].map(e => e.textContent)")
        p.evaluate("DNCommand.close()")
        ing = w.w("cr.b.ings").replace("{n}", "19").replace("{m}", "12").replace("{day}", pday(w, D0 + 6 * DAY))
        held = w.w("cr.b.held").replace("{n}", "5.0")
        proof = w.w("cr.b.proof").replace("{ago}", pago(w, "hour", 1))
        ok = (w.node_ok and rows[:4] == ["computers", "friends", "credits", "share"] and third == [w.w("cr.t"), "credits", w.w("cr.line")] and bool(shown) and w.q("#title") == w.w("cr.t")
              and b["fig"] == "54" and b["unit"] == w.w("cr.unit") and b["tag"] is None and b["lead"][:2] == [w.w("cr.b.lead"), w.w("cr.b.never")]
              and b["ing"] == ing and b["held"] == held and b["proof"] == proof and b["stale"] is None
              and cmds.index(w.w("cr.t")) == cmds.index(w.w("fr.t")) + 1)
        report("MW47", ok, f"the menu's first four {rows[:4]}; the third row {third}; the place under {w.q('#title')!r}; the figure {b['fig']!r} {b['unit']!r}, rounded down from 54.321, no tag {b['tag'] is None}; "
               f"the lead's two sentences {b['lead'][:2] == [w.w('cr.b.lead'), w.w('cr.b.never')]}; being confirmed {b['ing'] == ing} ({b['ing']!r}); the guarantee {b['held'] == held}; "
               f"the proof {b['proof'] == proof} ({b['proof']!r}); the command after My friends' {cmds.index(w.w('cr.t')) == cmds.index(w.w('fr.t')) + 1 if w.w('cr.t') in cmds else False}")
    finally:
        w.close()


def mw48():
    """not proven: the figure marked; one entry being confirmed; nothing held"""
    w = home_win(proven=False, staked=0, confirmed=9950, confirming=[{"credits": 1000, "until": D0 + 3 * DAY}])
    try:
        got = place(w)
        b = w.p.evaluate(BAL)
        ing = w.w("cr.b.ing1").replace("{n}", "1.0").replace("{day}", pday(w, D0 + 3 * DAY))
        ok = w.node_ok and got and b["tag"] == w.w("cr.b.unproven") and b["proof"] is None and b["fig"] == "9.9" and b["ing"] == ing and b["held"] is None
        report("MW48", ok, f"the tag {b['tag']!r}; no proof's line {b['proof'] is None}; 9.950 shows {b['fig']!r} (one decimal, down); exactly one credit being confirmed reads {b['ing']!r}; no guarantee row {b['held'] is None} (P-I30)")
    finally:
        w.close()


def mw49():
    """stale: the figures, their age, Review off; never read: one line"""
    w = home_win()
    try:
        got = place(w)
        typed(w, "#cr-to", PEER)
        typed(w, "#cr-amt", "5")
        could = w.p.evaluate(SEND)["review"]
        script(w.e, reachable=False)
        stale = waitj(w.p, "!!document.getElementById('cr-stale')", 8000)
        b, s = w.p.evaluate(BAL), w.p.evaluate(SEND)
        want = w.w("cr.b.stale").replace("{ago}", w.w("cr.ago.now"))
        kept = s["to"] == PEER and s["amt"] == "5"
        first = w.node_ok and got and could is True and bool(stale) and b["fig"] == "54" and b["stale"] == want and b["proof"] is None and s["review"] is False and kept
    finally:
        w.close()
    w = home_win(reachable=False)
    try:
        waitj(w.p, "DNMain.state().credits === true", 12000)
        w.p.evaluate(GO)
        none = waitj(w.p, "!!document.querySelector('#cr-bal .cr-off')", 8000)
        line = w.q("#cr-bal .cr-off")
        s2 = w.p.evaluate(SEND)
        ok = first and bool(none) and line == w.w("cr.b.none") and w.q("#cr-fig") is None and s2["review"] is False and id_ok(s2["myid"] or "")
        report("MW49", ok, f"the source gone while the place shows: the figure stays {b['fig']!r}, \"{b['stale']}\" {b['stale'] == want}, Review off {s['review'] is False} with what was typed kept {kept}; "
               f"never read: \"{line}\", no figure {w.q('#cr-fig') is None}, Review off {s2['review'] is False}, the id still shown {id_ok(s2['myid'] or '')} (CRD-I2)")
    finally:
        w.close()


def mw50():
    """Review: the draft's words, the id's four and four, the focus, the order, the countdown; Cancel"""
    w = home_win()
    try:
        p = w.p
        got = place(w)
        spaced = " ".join(PEER[i:i + 4] for i in range(0, 40, 4)).upper()
        drafted = review(w, spaced, "12.345")
        f = p.evaluate(FOCUS)
        d = p.evaluate(SEND)
        t1 = d["time"]
        time.sleep(1.3)
        t2 = p.evaluate(SEND)["time"]
        say = w.w("cr.d.send").replace("{n}", "12.345")
        left = w.w("cr.d.left").replace("{n}", "41.976")
        final = p.evaluate("(document.querySelector('#cr-draft .cr-final') || {}).textContent")
        order = [x[0] for x in d["btns"]]
        nothing = not asked(w.e)
        p.keyboard.press("Enter")
        time.sleep(0.4)
        still = p.evaluate(SEND)["draft"] and not asked(w.e)
        click(w, "#cr-draft [data-c=cancel]")
        back = waitj(p, "!document.getElementById('cr-draft') && !!document.getElementById('cr-to')", 4000)
        s = p.evaluate(SEND)
        ok = (w.node_ok and got and drafted and f == "say" and d["say"] == say and d["big"] == [PEER[:4], PEER[-4:]] and d["mid"].replace(" ", "") == PEER[4:-4] and d["left"] == left
              and final == w.w("cr.d.final") and order == ["cancel", "send"] and d["btns"][1][1] == w.w("cr.d.go") and d["btns"][1][2] and re.match(r"^0:1[0-5]$", t1 or "") and t1 != t2
              and nothing and still and bool(back) and s["to"] == spaced and s["amt"] == "12.345" and not asked(w.e))
        report("MW50", ok, f"an id typed in capitals and groups is taken; the draft: \"{d['say']}\" {d['say'] == say}, the id's first and last four large {d['big']}, the middle small {d['mid'].replace(' ', '') == PEER[4:-4]}, "
               f"\"{d['left']}\" {d['left'] == left}, \"{final}\"; the focus on the draft's text {f!r}; Cancel before Send {order}; the time {t1} then {t2}; Enter on the text sends nothing {bool(still)}; "
               f"Cancel: the fields as typed {s['to'] == spaced and s['amt'] == '12.345'}; the source asked nothing {not asked(w.e)} (CRD-I4)")
    finally:
        w.close()


def mw51():
    """Send: the quiet line, the fields empty, the history's new row, the source's one line"""
    w = home_win(history=HISTORY[:1])
    try:
        p = w.p
        got = place(w)
        n0 = len(p.evaluate(ROWS))
        drafted = review(w, PEER2, "12.5")
        click(w, "#cr-draft [data-c=send]")
        sent = waitj(p, "!!document.getElementById('cr-sent')", 6000)
        s = p.evaluate(SEND)
        f = p.evaluate(FOCUS)
        rows = wait_for(lambda: len(p.evaluate(ROWS)) == n0 + 1 and p.evaluate(ROWS), 6) or []
        fig = waitj(p, "(document.querySelector('#cr-fig b') || {}).textContent === '41'", 6000)
        first = rows[0] if rows else {}
        what = w.w("cr.h.sent").replace("{id}", PEER2[:4] + "…" + PEER2[-4:])
        ok = (w.node_ok and got and n0 == 1 and drafted and bool(sent) and s["sent"] == w.w("cr.s.sent") and s["to"] == "" and s["amt"] == "" and not s["draft"] and f == "sent"
              and first.get("kind") == "sent" and first.get("what") == what and first.get("amt") == "−12.5" and bool(fig) and asked(w.e) == [{"to": PEER2, "credits": 12500}])
        report("MW51", ok, f"\"{s['sent']}\" with the focus on it {f!r}; the fields empty {s['to'] == '' and s['amt'] == ''}; the history's new first row {first.get('what')!r} {first.get('amt')!r}; "
               f"the figure now 41 {bool(fig)}; the source's one line {asked(w.e)}")
    finally:
        w.close()


def mw52():
    """each refusal in words under its field; an amount of another form refused by the page, the engine not asked"""
    w = home_win()
    try:
        p = w.p
        got = place(w)
        mine = p.evaluate(SEND)["myid"]
        wrong = PEER[:-1] + ("0" if PEER[-1] != "0" else "1")
        out = []
        for name, to, amt, at, want in (("an id that does not check", wrong, "5", "tof", w.w("cr.f.id")), ("one's own id", mine, "5", "tof", w.w("cr.f.own")),
                                        ("an id the ledger does not know", NOBODY, "5", "tof", w.w("cr.f.to")),
                                        ("more than the confirmed credits", PEER, "60", "amtf", w.w("cr.f.over").replace("{n}", "54.321")),
                                        ("a grouped amount", PEER, "1,000", "amtf", w.w("cr.f.amt")), ("four decimals", PEER, "1.0001", "amtf", w.w("cr.f.amt")),
                                        ("zero", PEER, "0", "amtf", w.w("cr.f.amt")), ("letters", PEER, "ten", "amtf", w.w("cr.f.amt"))):
            review(w, to, amt, wait="bad")
            s = p.evaluate(SEND)
            others = [k for k in ("tof", "amtf", "bothf") if k != at and s[k]]
            out.append((name, s[at] == want and not others and not s["draft"], s[at]))
        log = w.e.log()
        forms = log.count("a send was refused: the amount's form")
        typed(w, "#cr-amt", "١٢٫٥")   # 12.5 in Arabic-Indic digits with Arabic's decimal mark
        typed(w, "#cr-to", PEER)
        gone = p.evaluate(SEND)
        click(w, "#cr-send [data-f=review]")
        ar_ok = waitj(p, "!!document.getElementById('cr-draft')", 6000) and p.evaluate(SEND)["say"] == w.w("cr.d.send").replace("{n}", "12.5")
        script(w.e, reachable=False)
        click(w, "#cr-draft [data-c=send]")
        net = waitj(p, "!!document.getElementById('cr-bothf')", 6000)
        s = p.evaluate(SEND)
        bad = [f"{n}: {t!r}" for n, good, t in out if not good]
        ok = (w.node_ok and got and not bad and forms == 0 and gone["amtf"] is None and bool(ar_ok) and bool(net) and s["bothf"] == w.w("cr.f.net") and s["to"] == PEER and not asked(w.e))
        report("MW52", ok, f"{len(out)} refusals, each under its own field and no other {bad or 'all'}; the four amounts of another form never reached the engine (its log's refusals for an amount: {forms}); "
               f"a refusal leaves when its field changes {gone['amtf'] is None}; Arabic digits are read {bool(ar_ok)}; the network gone at Send: \"{s['bothf']}\" with the fields back {s['to'] == PEER}; "
               f"nothing sent {not asked(w.e)}")
    finally:
        w.close()


def mw53():
    """a draft that ran out: the words, the fields as typed"""
    w = home_win()
    try:
        p = w.p
        got = place(w)
        drafted = review(w, PEER, "7")
        back = waitj(p, "!document.getElementById('cr-draft') && !!document.getElementById('cr-bothf')", 26000)   # the draft's 300 s on the test's clock (P142)
        s = p.evaluate(SEND)
        ok = w.node_ok and got and drafted and bool(back) and s["bothf"] == w.w("cr.d.dead") and s["to"] == PEER and s["amt"] == "7" and s["review"] is True and not asked(w.e)
        report("MW53", ok, f"the draft left alone past its life: the fields come back {bool(back)} with \"{s['bothf']}\", holding what was typed {s['to'] == PEER and s['amt'] == '7'}, Review ready {s['review']}; nothing sent {not asked(w.e)} (CRD-I10)")
    finally:
        w.close()


def mw54():
    """a joined computer: the line, no field, the id and its Copy"""
    w = joined_win()
    try:
        p = w.p
        got = place(w)
        p.evaluate("window.__copied = null; try { navigator.clipboard.writeText = function (s) { window.__copied = s; return Promise.resolve(); }; } catch (x) { Object.defineProperty(navigator, 'clipboard', { value: { writeText: function (s) { window.__copied = s; return Promise.resolve(); } } }); }")
        s = p.evaluate(SEND)
        click(w, "#cr-send [data-c=copy]")
        copied = waitj(p, "window.__copied !== null", 3000)
        clip = p.evaluate("window.__copied")
        s2 = p.evaluate(SEND)
        hint = p.evaluate("(document.querySelector('#cr-send .cr-mine .pr-hint') || {}).textContent")
        ok = (w.node_ok and got and s["nothome"] == w.w("cr.s.nothome") and not s["fields"] and s["review"] is None and s["myid"] == JOINED_ID and s["mybig"] == [JOINED_ID[:4], JOINED_ID[-4:]]
              and bool(copied) and clip == JOINED_ID and s2["copy"] == w.w("hp.copied") and hint == w.w("cr.id.h") and w.p.evaluate(BAL)["fig"] == "54")
        report("MW54", ok, f"\"{s['nothome']}\"; no field and no Review {not s['fields'] and s['review'] is None}; the figures still shown; the owner's id in groups, its ends large {s['mybig']}; "
               f"Copy gives the 40 characters with no space {clip == JOINED_ID} and says {s2['copy']!r}; \"{hint}\" (CRD-I5)")
    finally:
        w.close()


def mw55():
    """the history: each kind's words and sign, a row being confirmed, the busy hours' tag, Show more"""
    more = [{"t": D0 - (10 + i) * DAY - 9, "kind": "sent", "credits": 1000 + i, "state": "confirmed", "peer": PEER} for i in range(30)]
    w = home_win(history=HISTORY + more)
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-hist .cr-item').length >= 7", 8000)
        r = p.evaluate(ROWS)
        short = PEER[:4] + "…" + PEER[-4:]
        want = [("sent", w.w("cr.h.sent").replace("{id}", short), "−2.5"), ("earned", w.w("cr.h.earned"), "+5.0"), ("spent", w.w("cr.h.spent"), "−1.2"),
                ("received", w.w("cr.h.received0"), "+0.001"), ("held", w.w("cr.h.held"), "−5"), ("returned", w.w("cr.h.returned"), "+5"), ("welcome", w.w("cr.h.welcome"), "+180")]
        seven = [(x["kind"], x["what"], x["amt"]) for x in r[:7]]
        earned = r[1] if len(r) > 1 else {}
        ing = w.w("cr.h.ing").replace("{day}", pday(w, D0 + 7 * DAY))
        day_ok = earned.get("when", "").startswith(pday(w, D0, utc=True)) and ing in earned.get("when", "") and earned.get("tag") == w.w("cr.h.peak")
        n1 = len(r)
        btn = p.evaluate("!!document.querySelector('#cr-hist [data-c=more]')")
        click(w, "#cr-hist [data-c=more]")
        grown = waitj(p, "document.querySelectorAll('#cr-hist .cr-item').length === 37", 8000)
        gone = not p.evaluate("!!document.querySelector('#cr-hist [data-c=more]')")
        text = p.evaluate("document.getElementById('cr-hist').textContent + [...document.querySelectorAll('#cr-hist .cr-item')].map(x => x.getAttribute('aria-label')).join(' ')")
        said = [x for x in ("37", "14:05", "m-1", "c-9") if x in text.replace(pday(w, D0, utc=True), "")]
        # P157a: the first page is 17 rows, not 20: `limit` (20, the page's first ask) counts the stand-in source's rows
        # (credits.inc, CrFile::history), and HISTORY's ten give seven (one day's two earned rows are one total, an
        # `exam` row and half a thousandth are skipped: 138.4, CRD5's "seven rows of ten"); 7 + 10 of `more` = 17. The
        # whole is still 37 after Show more
        ok = w.node_ok and got and seven == want and day_ok and n1 == 17 and btn and bool(grown) and gone and not said and all(x["label"] for x in r)
        report("MW55", ok, f"the first seven rows, each kind's words and sign {seven == want} ({seven}); the earned day: its day, \"{ing}\" and the busy hours' tag {day_ok}; 17 rows (the source's 20) then Show more {n1, btn}; "
               f"after it 37 and no button {bool(grown), gone}; nothing of the source's extra fields on the page {said or 'nothing'}; each row one sentence for a screen reader (CRD-I3)")
    finally:
        w.close()


def mw56():
    """the empty state and its button to Sharing"""
    w = home_win(confirmed=0, staked=0, confirming=[], history=[])
    try:
        p = w.p
        got = place(w)
        none = waitj(p, "!!document.getElementById('cr-none')", 8000)
        b, s = p.evaluate(BAL), p.evaluate(SEND)
        words = p.evaluate("[document.querySelector('#cr-none b').textContent, document.querySelector('#cr-hist .dn-lead').textContent, document.querySelector('#cr-hist [data-c=share]').textContent]")
        click(w, "#cr-hist [data-c=share]")
        went = waitj(p, "!document.getElementById('place-share').hidden && document.getElementById('place-credits').hidden", 4000)
        ok = (w.node_ok and got and bool(none) and b["fig"] == "0" and b["ing"] is None and b["held"] is None and s["hint"] == w.w("cr.f.zero") and s["review"] is False
              and words == [w.w("cr.h.none"), w.w("cr.h.nones"), w.w("cr.h.share")] and bool(went))
        report("MW56", ok, f"a new owner: the figure {b['fig']!r} with no row under it; the send card says \"{s['hint']}\" and Review is off {s['review'] is False}; the history's place: {words}; "
               f"the button opens Sharing {bool(went)} (plan 10.9's NP5)")
    finally:
        w.close()


def mw57():
    """Arabic: right to left; each id, figure and day isolated; the id and the countdown left to right; the texts"""
    w = home_win(history=HISTORY)
    try:
        p = w.p
        got = place(w)
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#cr-hist .cr-item').length >= 7", 8000)
        b = p.evaluate(BAL)
        ing = w.w("cr.b.ings", True).replace("{n}", "19").replace("{m}", "12").replace("{day}", pday(w, D0 + 6 * DAY, ar=True))
        # P157a: a row's day is its FIRST small; since P147 (150.1) an earned or spent day has a second one, what it
        # was for (.cr-for), words with no day or figure in them, which the old selector took as a day not isolated
        iso = p.evaluate("""() => { const q = s => [...document.querySelectorAll(s)]; return {
          figs: q('#cr-bal b').every(x => x.querySelector('bdi') || x.closest('bdi')), amts: q('#cr-hist .cr-amt bdi').every(x => x.dir === 'ltr'),
          days: q('#cr-hist .cr-what small:not(.cr-for)').every(x => x.querySelector('bdi')), peers: q('#cr-hist .cr-peer').every(x => x.tagName === 'BDI' && x.dir === 'ltr'),
          myid: document.getElementById('cr-myid').tagName === 'BDI' && document.getElementById('cr-myid').dir === 'ltr', field: document.getElementById('cr-to').dir === 'ltr' }; }""")
        drafted = review(w, PEER, "12.5")
        d = p.evaluate(SEND)
        dr = p.evaluate("({ to: document.getElementById('cr-draft-to').dir, time: document.querySelector('[data-crtime]').dir, tag: document.querySelector('[data-crtime]').tagName })")
        rows = p.evaluate(ROWS)
        ok = (w.node_ok and got and p.evaluate("document.documentElement.dir") == "rtl" and w.q("#title") == w.w("cr.t", True) and b["unit"] == w.w("cr.unit", True) and b["fig"] == "54"
              and b["lead"][:2] == [w.w("cr.b.lead", True), w.w("cr.b.never", True)] and b["ing"] == ing and all(iso.values())
              and drafted and d["say"] == w.w("cr.d.send", True).replace("{n}", "12.5") and d["left"] == w.w("cr.d.left", True).replace("{n}", "41.821")
              and dr == {"to": "ltr", "time": "ltr", "tag": "BDI"} and d["btns"][0][1] == w.w("dv.cancel", True) and d["btns"][1][1] == w.w("cr.d.go", True)
              and rows[1]["what"] == w.w("cr.h.earned", True) and rows[1]["tag"] == w.w("cr.h.peak", True))
        report("MW57", ok, f"right to left under {w.q('#title')!r}; the figure in Latin digits {b['fig']!r} beside {b['unit']!r}; the lead and the being-confirmed row as words.js has them {b['ing'] == ing}; "
               f"isolated: {iso}; the draft in Arabic {d['say']!r}, its id and its time left to right {dr}; the history's words {rows[1]['what']!r}")
    finally:
        w.close()


BANNED_EN = [r"\bmoney\b", r"\bprice", r"\bcurrenc", r"\bworth\b", r"\bvalue", r"\bbuy", r"\bsell", r"\bsold\b", r"\bpurchas", r"\bcash\b", r"\bcoin", r"\bdollar", r"\$", r"\btoken", r"\bwallet"]
BANNED_AR = ["مال", "نقود", "سعر", "عملة", "عملات", "قيمة", "شراء", "بيع", "ثمن", "دولار", "محفظة", "نقدي"]


def mw58():
    """nothing about money, in the place's whole text and in every word of the place, in both languages"""
    w = home_win(history=HISTORY)
    try:
        p = w.p
        got = place(w)
        keys = p.evaluate("Object.keys(DN_WORDS).filter(k => k.indexOf('cr.') === 0)")
        texts = {"en": " ".join(w.w(k) for k in keys), "ar": " ".join(w.w(k, True) for k in keys)}
        review(w, PEER, "3")
        texts["en"] += " " + p.evaluate("document.getElementById('place-credits').textContent")
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        texts["ar"] += " " + p.evaluate("document.getElementById('place-credits').textContent")
        hits = [f"en {x}" for x in BANNED_EN if re.search(x, texts["en"], re.I)]
        hits += [f"ar {x}" for x in BANNED_AR if re.search(r"(?<![؀-ۿ])(ال|ب|لل|و|ك)?" + x + r"(?![؀-ۿ])", texts["ar"])]
        log = "\n".join(x for x in w.e.log().splitlines() if "CREDITS" in x)
        hits += [f"log {x}" for x in BANNED_EN if re.search(x, log, re.I)]
        ok = w.node_ok and got and len(keys) >= 50 and not hits
        report("MW58", ok, f"{len(keys)} words of the place and the place's own text with a draft open, in both languages, and the engine's CREDITS lines: {hits or 'no word of money, no coin'} (decision 176, P-I29, CRD-I1)")
    finally:
        w.close()


# ---------------------------------------------------------------- 138.11 (round P144): the node as the source
NODEBAL = """() => { const g = id => document.getElementById(id), tx = id => g(id) ? g(id).textContent : null; return {
  fig: (document.querySelector('#cr-fig b') || {}).textContent || null, ing: tx('cr-ing'), sending: tx('cr-sending'), reg: tx('cr-reg'), hold: tx('cr-hold'),
  form: !!g('cr-to'), mine: tx('cr-mine-t'), tolabel: (document.querySelector('label[for=cr-to]') || {}).textContent || null, toh: tx('cr-toh'),
  sent: tx('cr-sent'), wait: tx('cr-histwait') }; }"""
FATES = """() => [...document.querySelectorAll('#cr-hist .cr-item')].map(r => ({ kind: r.getAttribute('data-kind'), state: r.getAttribute('data-state'),
  what: r.querySelector('.cr-what b').textContent, fate: (r.querySelector('.cr-fate') || {}).textContent || '', amt: r.querySelector('.cr-amt').textContent }))"""


def node_win(who="home", late=False, **change):
    """the window on an engine whose node answers `dir pay` (late: the script is written only after the window is up)"""
    def pre(e):
        if who == "home":
            home_keys(e)
            TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)])
        else:
            new_keys(e)
            TD.script(e, lines=[dev(SELF, "Home PC", "Windows 11", home=1, up_=1, seen=0), dev(NEWK, "This laptop", "Windows 11", self_=1, up_=1, seen=0)])
        if not late:
            pay_script(e, **(dict({"home": 0}, **change) if who != "home" else change))
    return Win(who, pre=pre)


def mw68():
    """the node comes up after the window: the menu's row appears with the state's word, with no restart of anything"""
    w = node_win()
    try:
        p = w.p
        came = bool(waitj(p, "DNMain.state().credits === true", 15000))
        p.evaluate("document.getElementById('menu-btn').click()")
        rows = p.evaluate("[...document.querySelectorAll('#menu [data-place]')].filter(b => !b.hidden).map(b => b.getAttribute('data-place'))")
        p.evaluate("document.getElementById('menu-btn').click()")
        got = place(w)
        fig = p.evaluate(NODEBAL)["fig"]
        # P157a: the figure is 47 credits, not "47,321": the PAY line's 54321999 millionths less 7000000 is 47321
        # THOUSANDTHS (138.11), 47.321 credits, and the card shows whole credits from 10 up, rounded down (138.2; the
        # page's shown(), as MW47's "54" for 54.321)
        ok = w.node_ok and came and "credits" in rows and got and fig == "47"
        report("MW68", ok, f"credits turned true after the node was up {came}; the menu's rows {rows}; the place opens {got}; the figure {fig!r} (54.321999 less 7.0 being confirmed: 47.321, whole credits shown, rounded down) (138.11, 138.2)")
    finally:
        w.close()


def mw69():
    """the words say address; credits being confirmed with no day; an owner the ledger has not listed yet"""
    w = node_win()
    try:
        p = w.p
        got = place(w)
        b = p.evaluate(NODEBAL)
        s = p.evaluate(SEND)
        # P157a: 7000 and 47321 are thousandths (138.11): the card says 7.0 (138.2, under 10 credits one decimal) and the
        # hint every thousandth, 47.321 (the page's exact()); the case had read them as whole credits
        ok1 = (got and b["tolabel"] == w.w("cr.s.to") and "address" in (b["tolabel"] or "").lower() and b["mine"] == w.w("cr.id.t") and s["myid"] == A_ME
               and b["ing"] == w.w("cr.b.ing0").replace("{n}", "7.0") and "{" not in (b["ing"] or "{") and s["hint"] == w.w("cr.s.amth").replace("{n}", "47.321"))
        pay_script(w.e, registered=0, credits=0, confirming=0, held=0, sendable=0, address="-")
        reg = waitj(p, "!!document.getElementById('cr-reg')", 15000)
        b2 = p.evaluate(NODEBAL)
        ok = w.node_ok and ok1 and bool(reg) and b2["reg"] == w.w("cr.b.reg") and b2["fig"] is None
        report("MW69", ok, f"\"{b['tolabel']}\", \"{b['mine']}\", the address shown {s['myid'] == A_ME}; \"{b['ing']}\" (no day); \"{s['hint']}\"; not listed yet: \"{b2['reg']}\", no figure {b2['fig'] is None} (138.11)")
    finally:
        w.close()


def mw70():
    """a hold: the words before any draft, no form, the address still there"""
    out = []
    for hold in ("held", "move"):
        w = node_win(hold=hold, withheld=2000000 if hold == "held" else 0)
        try:
            p = w.p
            got = place(w)
            b = p.evaluate(NODEBAL)
            s = p.evaluate(SEND)
            out.append((hold, w.node_ok and got and b["hold"] == w.w("cr.s." + hold) and not b["form"] and s["review"] is None and s["myid"] == A_ME and b["fig"] is not None,
                        f"\"{b['hold']}\"; a form {b['form']}; the address {s['myid'] == A_ME}; the figure {b['fig']!r}; send lines to the node {len(pay_lines(w.e, 'send'))}"))
        finally:
            w.close()
    report("MW70", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (CRD-I15; the owner's decision of 9 Dec 2026)")


def mw71():
    """a mistyped address refused under its field before any draft; then "On its way.", the waiting row, the credits on their way"""
    w = node_win()
    try:
        p = w.p
        got = place(w)
        bad = review(w, A_BAD, "5", wait="bad")
        s0 = p.evaluate(SEND)
        drafted = review(w, A_PEER, "12.345")
        click(w, "#cr-send [data-c=send]")
        said = waitj(p, "!!document.getElementById('cr-sent')", 8000)
        b = p.evaluate(NODEBAL)
        row = waitj(p, "!!document.querySelector('#cr-hist .cr-item[data-state=waiting]')", 8000)
        rows = p.evaluate(FATES)
        way = waitj(p, "!!document.getElementById('cr-sending')", 15000)
        b2 = p.evaluate(NODEBAL)
        # P157a: since P145 (143.1) the node checks an address by its own line `dir pay check ADDRESS`; the send line
        # with an amount of 0 is the way of a node before v9.8u alone (CRD19's two nodes). This node knows the line, so
        # the two checks are check lines and the one send line is the press (the case was written in P144, before 143.1)
        lines, checks = pay_lines(w.e, "send"), pay_lines(w.e, "check")
        ok = (w.node_ok and got and bad and s0["tof"] == w.w("cr.f.id") and not s0["draft"] and drafted and bool(said) and b["sent"] == w.w("cr.s.going") and bool(row)
              and rows[0]["state"] == "waiting" and rows[0]["fate"] == w.w("cr.h.way") and bool(way) and b2["sending"] == w.w("cr.b.sending").replace("{n}", "12.345")
              and checks == [f"dir pay check {A_BAD}", f"dir pay check {A_PEER}"] and lines == [f"dir pay send {A_PEER} 12345000"])
        report("MW71", ok, f"one character wrong: \"{s0['tof']}\" under the address, no draft {not s0['draft']}; then the draft {drafted}; after Send \"{b['sent']}\"; the top row {rows[:1]}; \"{b2['sending']}\"; "
               f"the node's check lines {checks}, its send lines {lines} (CRD-I14, CRD-I17, 143.1)")
    finally:
        w.close()


def mw72():
    """failed rows: the words of three numbers and of a transfer that got no answer; no sign before the figure"""
    now = int(time.time())
    sends = [{"id": "%064x" % n, "to": A_PEER, "amount": 1000000 * n, "time": now - 60 * n, "state": "refused", "code": n} for n in (9, 11, 5)]
    sends.append({"id": "e" * 64, "to": A_PEER, "amount": 2000000, "time": now - 5, "state": "dead", "code": 0})
    w = node_win(sends=sends, history=[])
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-hist .cr-item[data-state=failed]').length === 4", 10000)
        rows = p.evaluate(FATES)
        by = {r["amt"].strip(): r["fate"] for r in rows}
        want = {"9": w.w("cr.w.to"), "11": w.w("cr.w.over"), "5": w.w("cr.w.clock"), "2": w.w("cr.w.dead")}
        ok = w.node_ok and got and by == want
        report("MW72", ok, f"the rows' words by amount {by}; none carries a sign {all(k[:1].isdigit() for k in by)} (138.11's table)")
    finally:
        w.close()


def mw73():
    """the history is read from the network: "Reading the history…", then the rows"""
    # P157a: the node's page_delay is real seconds (fake_node.py) and the engine waits 30 s of the test's clock for a
    # page (1.5 s at the frame's scale 0.05; credits.inc: "a page of the history did not come in time"), so a 3.0 s
    # page was given up and never shown. 0.8 s: "Reading the history…" shows, and the page comes in time
    w = node_win(page_delay=0.8)
    try:
        p = w.p
        got = place(w)
        wait = waitj(p, "!!document.getElementById('cr-histwait')", 6000)
        text = p.evaluate(NODEBAL)["wait"]
        rows = waitj(p, "document.querySelectorAll('#cr-hist .cr-item').length === 3 && !document.getElementById('cr-histwait')", 15000)
        kinds = [r["kind"] for r in p.evaluate(FATES)]
        ok = w.node_ok and got and bool(wait) and text == w.w("cr.h.wait") and bool(rows) and kinds == ["sent", "received", "test"]
        report("MW73", ok, f"\"{text}\" while the page is asked {bool(wait)}; then the rows, newest first {kinds}; the lab's entry as \"{w.w('cr.h.test')}\" (CRD-I18)")
    finally:
        w.close()


def mw74():
    """Arabic: the new texts as words.js has them, the address left to right"""
    w = node_win(hold="held", withheld=1000000)
    try:
        p = w.p
        # P157a: the page takes its language from DNMain.look (or the Settings control); a prefs.set sent past it
        # changes the engine's file and not the page (main.js reads prefs.get once, at load), so the case stayed in
        # English. As every other case here: DNMain.look('ar')
        p.evaluate("DNMain.look('ar')")
        waitj(p, "document.documentElement.lang === 'ar'", 6000)
        got = place(w)
        b = p.evaluate(NODEBAL)
        dirs = p.evaluate("[document.documentElement.dir, (document.getElementById('cr-myid') || {}).dir]")
        # P157a: 7000 thousandths is 7.0 credits on the card (138.2), as MW69
        ok = w.node_ok and got and b["hold"] == w.w("cr.s.held", "ar") and b["mine"] == w.w("cr.id.t", "ar") and b["ing"] == w.w("cr.b.ing0", "ar").replace("{n}", "7.0") and dirs == ["rtl", "ltr"]
        report("MW74", ok, f"\"{b['hold']}\"; \"{b['mine']}\"; \"{b['ing']}\"; the page {dirs[0]}, the address {dirs[1]} (138.5's rules)")
    finally:
        w.close()


# ---------------------------------------------------------------- section 142 (round P145): the address link
ALINK = "deepnile://credits/"
FOURS = " ".join(A_PEER[i:i + 4] for i in range(0, 40, 4))
CLIP = ("() => { window.__copied = null; "
        "Object.defineProperty(navigator, 'clipboard', { value: { writeText: function (s) { window.__copied = s; return Promise.resolve(); } }, configurable: true }); }")
LINKS = """() => { const g = id => document.getElementById(id), tx = id => g(id) ? g(id).textContent : null; return {
  mylink: tx('cr-mylink'), linkdir: g('cr-mylink') ? g('cr-mylink').dir : null, linkh: tx('cr-linkh'), qr: !!g('cr-qr'),
  copylink: (document.querySelector('#cr-send [data-c=copylink] span') || {}).textContent || null,
  note: tx('cr-linknote'), to: g('cr-to') ? g('cr-to').value : null, amt: g('cr-amt') ? g('cr-amt').value : null, draft: !!g('cr-draft'),
  nothome: tx('cr-nothome'), place: !g('place-credits').hidden }; }"""
SENT = """() => { window.__sent = []; const wv = window.chrome.webview, post = wv.postMessage.bind(wv);
  wv.postMessage = function (m) { try { window.__sent.push(m && m.shell ? m.shell : (m && m.op) || '?'); } catch (x) {} return post(m); }; }"""


LINK_N = [0]   # section 159: this suite's count of the links it gave, as a frame counts the links it holds


def frame_says(w, m):
    """a message as the frame's own (142.4): given to the page's bridge the way WebView2 gives one. Section 159 (P150,
    166.3): a link's message carries its number after `kind`, as a frame's does: 1 for the first, one more at each"""
    import json
    if m.get("shell") == "link" and "n" not in m:
        LINK_N[0] += 1
        m = dict([("shell", "link"), ("kind", m.get("kind")), ("n", LINK_N[0])] + [(k, v) for k, v in m.items() if k not in ("shell", "kind")])
    w.p.evaluate(f"window.chrome.webview.dispatchEvent(new MessageEvent('message', {{ data: {json.dumps(m)} }}))")


def alink_in(w, to=None, bad=False):
    frame_says(w, {"shell": "link", "kind": "credits", "bad": True} if bad else {"shell": "link", "kind": "credits", "to": to})


def paste(w, text):
    """a paste into "Their address" as the page hears one; true when the page stopped it"""
    return w.p.evaluate("(t) => { const e = document.getElementById('cr-to'); e.focus(); const d = new DataTransfer(); d.setData('text', t); "
                        "const ev = new ClipboardEvent('paste', { clipboardData: d, bubbles: true, cancelable: true }); e.dispatchEvent(ev); return ev.defaultPrevented; }", text)


def mw75():
    """the link under "Your address": one line, left to right, its own Copy; the picture off"""
    w = node_win()
    try:
        p = w.p
        got = place(w)
        p.evaluate(CLIP)
        a = p.evaluate(LINKS)
        click(w, "#cr-send [data-c=copylink]")
        copied = waitj(p, "window.__copied !== null", 4000)
        b = p.evaluate(LINKS)
        what = p.evaluate("window.__copied")
        p.evaluate("DNMain.look('ar')")   # P157a: as MW74: a prefs.set past the page left it in English
        waitj(p, "document.documentElement.lang === 'ar'", 6000)
        p.evaluate("DNCredits.render()")
        c = p.evaluate(LINKS)
        on = p.evaluate("!!(window.DNQR && DNQR.ON)")
        ok = (w.node_ok and got and a["mylink"] == ALINK + A_ME and len(a["mylink"]) == 59 and a["linkdir"] == "ltr" and a["linkh"] == w.w("cr.id.linkh") and a["copylink"] == w.w("cr.id.copylink")
              and bool(copied) and what == ALINK + A_ME and b["copylink"] == w.w("hp.copied") and not a["qr"] and on is False and c["linkh"] == w.w("cr.id.linkh", "ar") and c["linkdir"] == "ltr")
        report("MW75", ok, f"the link {a['mylink'] == ALINK + A_ME} ({len(a['mylink'] or '')} bytes, {a['linkdir']}); \"{a['linkh']}\"; \"{a['copylink']}\" copies the link {what == ALINK + A_ME} and says \"{b['copylink']}\"; "
               f"a picture shown {a['qr']} (DNQR.ON {on}); Arabic: \"{c['linkh']}\", the link {c['linkdir']} (142.3, AL-I5)")
    finally:
        w.close()


def mw76():
    """a link received: Credits opens from another place, the field holds the address in fours, the focus on the amount, nothing sent"""
    w = node_win()
    try:
        p = w.p
        waitj(p, "DNMain.state().credits === true", 15000)
        p.evaluate("DNMain.go('share')")
        p.evaluate(SENT)
        n0 = len(pay_lines(w.e, "check")) + len(pay_lines(w.e, "send"))
        alink_in(w, A_PEER)
        came = waitj(p, "!document.getElementById('place-credits').hidden && !!document.getElementById('cr-linknote')", 8000)
        a = p.evaluate(LINKS)
        focus = p.evaluate(FOCUS)
        sent = p.evaluate("window.__sent")
        typed(w, "#cr-to", FOURS + " ")
        gone = p.evaluate(LINKS)["note"] is None
        alink_in(w, A_ME)                                   # a second link replaces the first; one's own address is refused at Review, as typed
        waitj(p, "!!document.getElementById('cr-linknote')", 4000)
        b = p.evaluate(LINKS)
        typed(w, "#cr-amt", "1")
        click(w, "#cr-send [data-f=review]")
        own = waitj(p, "!!document.getElementById('cr-tof')", 6000)
        s = p.evaluate(SEND)
        n1 = len(pay_lines(w.e, "send"))
        ok = (w.node_ok and bool(came) and a["place"] and a["to"] == FOURS and a["amt"] == "" and a["note"] == w.w("cr.l.got") and focus == "amt" and "link_taken" in sent
              and not [x for x in sent if x == "credits.send"] and len(pay_lines(w.e, "check")) + n1 == n0 and gone and b["to"] == " ".join(A_ME[i:i + 4] for i in range(0, 40, 4))
              and bool(own) and s["tof"] == w.w("cr.f.own") and not s["draft"])
        report("MW76", ok, f"Credits came forward {bool(came)}; the field \"{a['to']}\" (in fours {a['to'] == FOURS}), the amount empty {a['amt'] == ''}, the focus on {focus!r}; \"{a['note']}\"; answered "
               f"link_taken {'link_taken' in sent}; nothing asked of the node because a link came {len(pay_lines(w.e, 'check')) + n1 == n0}; the words left at the next key {gone}; a second link replaced the first "
               f"{b['to'] is not None and b['to'] != FOURS}; one's own address at Review: \"{s['tof']}\", no draft {not s['draft']} (142.3, AL-I1)")
    finally:
        w.close()


def mw77():
    """a link's refusals: not whole; a draft open (the draft untouched); a joined computer; a hold"""
    out = []
    w = node_win()
    try:
        p = w.p
        got = place(w)
        alink_in(w, bad=True)
        waitj(p, "!!document.getElementById('cr-linknote')", 4000)
        a = p.evaluate(LINKS)
        out.append(("not whole", w.node_ok and got and a["note"] == w.w("cr.l.bad") and a["to"] == "", f"\"{a['note']}\", the field empty {a['to'] == ''}"))
        drafted = review(w, A_PEER, "12.5")
        s0 = p.evaluate(SEND)
        alink_in(w, A_ME)
        waitj(p, "!!document.getElementById('cr-linknote')", 4000)
        b = p.evaluate(LINKS)
        s1 = p.evaluate(SEND)
        out.append(("a draft is open", drafted and b["draft"] and b["note"] == w.w("cr.l.draft") and s1["say"] == s0["say"] and s1["big"] == s0["big"],
                    f"\"{b['note']}\"; the draft as it was {s1['say'] == s0['say'] and s1['big'] == s0['big']}"))
    finally:
        w.close()
    w = node_win("joined")
    try:
        p = w.p
        waitj(p, "DNMain.state().credits === true", 15000)
        alink_in(w, A_PEER)
        came = waitj(p, "!document.getElementById('place-credits').hidden && !!document.getElementById('cr-nothome')", 8000)
        a = p.evaluate(LINKS)
        out.append(("a joined computer", bool(came) and a["nothome"] == w.w("cr.s.nothome") and a["to"] is None and a["note"] is None, f"the place opens {bool(came)}; \"{a['nothome']}\"; no field, no words of the link"))
    finally:
        w.close()
    w = node_win(hold="held", withheld=1000000)
    try:
        p = w.p
        waitj(p, "DNMain.state().credits === true", 15000)
        alink_in(w, A_PEER)
        came = waitj(p, "!document.getElementById('place-credits').hidden && !!document.getElementById('cr-hold')", 8000)
        a = p.evaluate(LINKS)
        out.append(("a hold: no form", bool(came) and a["to"] is None and a["note"] is None, f"the place opens {bool(came)} with the hold's own words; the link dropped"))
    finally:
        w.close()
    report("MW77", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (142.3's table)")


def mw78():
    """a pasted link fills the field through the engine's reader; one that does not read; a pasted address is the field's own"""
    w = node_win()
    try:
        p = w.p
        got = place(w)
        stopped = paste(w, "  DeepNile://Credits/" + A_PEER.upper() + "\n")
        filled = waitj(p, "!!document.getElementById('cr-linknote')", 6000)
        a = p.evaluate(LINKS)
        focus = p.evaluate(FOCUS)
        typed(w, "#cr-to", "")
        stopped2 = paste(w, "deepnile://friend/428913705")
        waitj(p, "!!document.getElementById('cr-linknote')", 6000)
        b = p.evaluate(LINKS)
        typed(w, "#cr-to", "")
        stopped3 = paste(w, "https://example.org/" + "a" * 300)
        waitj(p, "!!document.getElementById('cr-linknote')", 6000)
        c = p.evaluate(LINKS)
        typed(w, "#cr-to", "")
        left = paste(w, A_PEER)                              # an address itself: not stopped, the field's own paste
        d = p.evaluate(LINKS)
        ok = (w.node_ok and got and stopped and bool(filled) and a["to"] == FOURS and a["note"] == w.w("cr.l.got") and focus == "amt" and stopped2 and b["to"] == "" and b["note"] == w.w("cr.l.not")
              and stopped3 and c["note"] == w.w("cr.l.not") and left is False and d["note"] is None and not pay_lines(w.e, "send"))
        report("MW78", ok, f"a link in capitals with spaces around it: stopped {stopped}, the field \"{a['to']}\", \"{a['note']}\", the focus on {focus!r}; a friend's link: \"{b['note']}\", the field as it was "
               f"{b['to'] == ''}; 320 characters: \"{c['note']}\" (never sent to the engine); an address itself is left to the field {left is False} (142.3)")
    finally:
        w.close()


def mw79():
    """the bridge: a message whose `to` is not forty lower-case characters is taken as not whole; each is answered link_taken"""
    w = node_win()
    try:
        p = w.p
        got = place(w)
        p.evaluate(SENT)
        bad = [A_PEER[:39], A_PEER + "0", A_PEER.upper(), A_PEER[:39] + "g", "deepnile://credits/" + A_PEER, 5, None, {"x": 1}]
        notes = []
        for v in bad:
            typed(w, "#cr-to", "")
            frame_says(w, {"shell": "link", "kind": "credits", "to": v})
            waitj(p, "!!document.getElementById('cr-linknote')", 3000)
            x = p.evaluate(LINKS)
            notes.append((x["note"], x["to"]))
        typed(w, "#cr-to", "")
        frame_says(w, {"shell": "link", "kind": "credits", "to": A_PEER, "bad": True})   # `bad` wins over an address beside it
        waitj(p, "!!document.getElementById('cr-linknote')", 3000)
        both = p.evaluate(LINKS)
        frame_says(w, {"shell": "link", "kind": "another"})
        sent = p.evaluate("window.__sent")
        n = len(bad) + 2
        ok = (w.node_ok and got and all(nt == w.w("cr.l.bad") and to == "" for nt, to in notes) and both["note"] == w.w("cr.l.bad") and both["to"] == "" and sent.count("link_taken") == n)
        report("MW79", ok, f"{len(bad)} values that are not forty lower-case hexadecimal characters: each \"{w.w('cr.l.bad')}\" with the field empty {all(nt == w.w('cr.l.bad') and to == '' for nt, to in notes)}; "
               f"`bad` beside an address the same {both['note'] == w.w('cr.l.bad')}; answered link_taken {sent.count('link_taken')} of {n}, a kind not known too (142.4, AL-I3)")
    finally:
        w.close()


def mw81():
    """144.1: an owner key a recovery replaced, or one still moving: the words before any draft, no form"""
    out = []
    for word in ("replaced", "moving"):
        w = node_win(key=word)
        try:
            p = w.p
            got = place(w)
            said = p.evaluate("(document.getElementById('cr-keyoff') || {}).textContent || null")
            s = p.evaluate(SEND)
            out.append((word, w.node_ok and got and said == w.w("cr.s." + word) and not s["fields"] and s["myid"] == A_ME and not pay_lines(w.e, "send") and not pay_lines(w.e, "check"),
                        f"\"{said}\"; a form {s['fields']}; the address still shown {s['myid'] == A_ME}; nothing asked of the node"))
        finally:
            w.close()
    w = node_win(key="none", registered=0, credits=0, confirming=0, held=0, sendable=0, address="-")
    try:
        got = place(w)
        reg = w.p.evaluate(NODEBAL)["reg"]
        out.append(("none: not listed yet", w.node_ok and got and reg == w.w("cr.b.reg"), f"\"{reg}\""))
    finally:
        w.close()
    report("MW81", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (144.1, CRD-I20)")


# ---- section 148 (round P146): the owner's view of a second look at his computer's work. Written, not run; they need
# dn-engine-p146.exe (DN_ENGINE) and a frame that carries this round's pages
PEN = """() => { const q = s => [...document.querySelectorAll(s)], g = id => document.getElementById(id), tx = id => g(id) ? g(id).textContent : null; return {
  box: !!g('cr-pens'), own: tx('cr-pen'), n: (document.querySelector('#cr-pen b') || {}).textContent || null, self: tx('cr-pen-self'), todo: tx('cr-pen-do'),
  rows: q('#cr-pens [data-state]').map(p => ({ state: p.getAttribute('data-state'), text: p.textContent, n: (p.querySelector('b') || {}).textContent || '',
    name: (p.querySelector('.pr-name') || {}).textContent || '' })),
  all: g('cr-pens') ? g('cr-pens').textContent : '' }; }"""
NOT_SAID = ["penalt", "level", "appeal", "evidence", "exam", "slash", "stake", "cheat", "fraud", "punish"]   # 148.1: no word of the protocol, none that accuses


def mw82():
    """148.2 against the node: an amount set aside, in both languages; the two lines under it; no form; gone with the hold"""
    w = node_win(hold="held", withheld=4321987)
    try:
        p = w.p
        got = place(w)
        a = p.evaluate(PEN)
        b = p.evaluate(NODEBAL)
        en = (a["own"] == w.w("cr.p.amt").replace("{n}", "4.3") and a["n"] == "4.3" and a["self"] == w.w("cr.p.self") and a["todo"] == w.w("cr.p.do") and not a["rows"]
              and not any(x in a["all"].lower() for x in NOT_SAID))
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && !!document.getElementById('cr-pen')", 8000)
        r = p.evaluate(PEN)
        ar = r["own"] == w.w("cr.p.amt", True).replace("{n}", "4.3") and r["self"] == w.w("cr.p.self", True) and r["todo"] == w.w("cr.p.do", True)
        iso = p.evaluate("!!document.querySelector('#cr-pen b bdi')")
        p.evaluate("DNMain.look('en')")
        pay_script(w.e, hold="none", withheld=0, sendable=47321999)
        gone = bool(waitj(p, "!document.getElementById('cr-pens') && !!document.getElementById('cr-to')", 20000))
        ok = w.node_ok and got and en and ar and iso and b["hold"] == w.w("cr.s.held") and not b["form"] and gone
        report("MW82", ok, f"\"{a['own']}\"; \"{a['self']}\"; \"{a['todo']}\"; no row {not a['rows']}; in Arabic the three lines {ar}, the figure isolated {iso}; "
               f"the send card's words and no form {b['hold'] == w.w('cr.s.held') and not b['form']}; with the hold gone the lines go and the form is back {gone} (148.2, PV-I1, PV-I2)")
    finally:
        w.close()


def mw83():
    """148.2 against the node: a hold with nothing set aside; no line with no hold"""
    w = node_win(hold="held", withheld=0)
    try:
        p = w.p
        got = place(w)
        a = p.evaluate(PEN)
        ok1 = got and a["own"] == w.w("cr.p.none") and a["n"] is None and a["self"] == w.w("cr.p.self") and a["todo"] == w.w("cr.p.do")
    finally:
        w.close()
    w = node_win()
    try:
        got2 = place(w)
        a2 = w.p.evaluate(PEN)
        ok2 = got2 and not a2["box"]
    finally:
        w.close()
    w = node_win(hold="move")
    try:
        got3 = place(w)
        a3 = w.p.evaluate(PEN)
        ok3 = got3 and not a3["box"]
    finally:
        w.close()
    report("MW83", ok1 and ok2 and ok3, f"held with nothing set aside: \"{a['own']}\" and the two lines {ok1}; no hold: no line {ok2}; a hold of the other kind: no line of this section {ok3} (148.2)")


SOON = int(time.time()) // DAY * DAY   # today's start (round P148, 155.1): a held row whose day has passed says no day, so these two are ahead of the clock
PENS = [{"device": NEWK[:16], "kind": "amount", "state": "held", "credits": 4000, "until": SOON + 7 * DAY},
        {"device": "f" * 16, "kind": "out", "state": "held", "until": SOON + 3 * DAY},
        {"device": NEWK[:16], "kind": "amount", "state": "released", "credits": 1500, "until": D0 + 2 * DAY},
        {"kind": "out", "state": "released", "until": D0 + 2 * DAY},
        {"device": NEWK[:16], "kind": "amount", "state": "returned", "credits": 2500, "until": D0 + DAY},
        {"kind": "out", "state": "returned", "until": D0 + DAY}]
PEN_KEYS = ["cr.p.ah", "cr.p.oh", "cr.p.al", "cr.p.ol", "cr.p.ar", "cr.p.or"]
PEN_N = ["4.0", "", "1.5", "", "2.5", ""]   # a figure under 10 credits keeps one decimal, rounded down (the card's own rule)


def pens_win(pens, withheld):
    def pre(e):
        home_keys(e)
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0), dev(NEWK, "Study laptop", "Windows 11", up_=1, seen=0)])
        script(e, withheld=withheld, penalties=pens)
        e.extra += ["--credits-source", source(e)]
    return Win("home", pre=pre)


def mw84():
    """148.3 on the stand-in's rows: each of the six lines in both languages, the computer's name or "one of your
    computers", the figure and the day; 148.2's own line not shown beside rows that say the whole sum; no form"""
    w = pens_win(PENS, 4000)
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-pens [data-state]').length === 6", 8000)

        def want(ar):
            out = []
            for i, row in enumerate(PENS):
                who = "Study laptop" if row.get("device") == NEWK[:16] else w.w("cr.p.one", ar)
                out.append(w.w(PEN_KEYS[i], ar).replace("{name}", who).replace("{n}", PEN_N[i]).replace("{day}", pday(w, row["until"], ar=ar)))
            return out
        a = p.evaluate(PEN)
        en = [x["text"] for x in a["rows"]] == want(False)
        clean = not any(x in a["all"].lower() for x in NOT_SAID) and a["own"] is None and a["self"] == w.w("cr.p.self") and a["todo"] == w.w("cr.p.do")
        s = p.evaluate(SEND)
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#cr-pens [data-state]').length === 6", 8000)
        r = p.evaluate(PEN)
        ar = [x["text"] for x in r["rows"]] == want(True)
        ok = w.node_ok and got and en and ar and clean and not s["fields"]
        report("MW84", ok, f"six rows, each its own line in English {en} and in Arabic {ar}: \"{(a['rows'] or [{'text': ''}])[0]['text']}\"; the sum's own line not repeated {a['own'] is None}; "
               f"the two lines under them, no word of the protocol {clean}; no form while held {not s['fields']} (148.3, PV-I1, PV-I2, PV-I5)")
    finally:
        w.close()


def mw85():
    """148.3: more set aside than the open rows say: 148.2's own line above them with the whole figure; only ended rows:
    no line of advice; a row of another form: not shown"""
    w = pens_win([PENS[0], {"kind": "fine", "state": "held", "credits": 9, "until": D0}, {"kind": "amount", "state": "held", "credits": 0, "until": D0}], 6000)
    try:
        got = place(w)
        a = w.p.evaluate(PEN)
        ok1 = got and a["own"] == w.w("cr.p.amt").replace("{n}", "6.0") and len(a["rows"]) == 1 and a["rows"][0]["n"] == "4.0"
    finally:
        w.close()
    w = pens_win([PENS[2], PENS[5]], 0)
    try:
        got2 = place(w)
        a2 = w.p.evaluate(PEN)
        s2 = w.p.evaluate(SEND)
        ok2 = got2 and len(a2["rows"]) == 2 and a2["own"] is None and a2["self"] is None and a2["todo"] is None and s2["fields"]
    finally:
        w.close()
    report("MW85", ok1 and ok2, f"6 set aside, one open row of 4: the sum's own line \"{a['own']}\" above one row {ok1}; two ended rows: their lines, no advice, the form there {ok2} (148.3)")


def mw86():
    """148.3, My computers: the named computer's row says a second look is open, with no amount; no other row; in
    Arabic; gone when it ends"""
    w = pens_win([PENS[0]], 4000)
    try:
        p = w.p
        p.evaluate("DNMain.go('computers')")
        waitj(p, "!document.getElementById('place-computers').hidden && document.querySelectorAll('#dv-list .dv-row').length === 2", 12000)
        line = "(id) => { const r = document.querySelector('#dv-list .dv-row[data-id=\"' + id + '\"]'), c = r && r.querySelector('.dv-chk'); return c ? c.textContent : null; }"
        there = bool(waitj(p, f"!!document.querySelector('#dv-list .dv-row[data-id=\"{NEWK[:16]}\"] .dv-chk')", 12000))
        mine = p.evaluate(line, NEWK[:16])
        other = p.evaluate(line, SELF[:16])
        label = p.evaluate(f"document.querySelector('#dv-list .dv-row[data-id=\"{NEWK[:16]}\"]').getAttribute('aria-label')")
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl'", 8000)
        ar = p.evaluate(line, NEWK[:16])
        p.evaluate("DNMain.look('en')")
        script(w.e, withheld=0, penalties=[dict(PENS[0], state="released")])
        TD.script(w.e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0), dev(NEWK, "Study laptop", "Windows 11", up_=1, seen=30)])   # a change of the list: it is told again
        gone = bool(waitj(p, f"!document.querySelector('#dv-list .dv-row[data-id=\"{NEWK[:16]}\"] .dv-chk')", 60000))
        ok = w.node_ok and there and mine == w.w("dv.chk") and other is None and w.w("dv.chk") in (label or "") and "4.0" not in (mine or "4.0") and ar == w.w("dv.chk", True) and gone
        report("MW86", ok, f"the named computer's row: \"{mine}\"; read out with the row {w.w('dv.chk') in (label or '')}; this computer's row has none {other is None}; in Arabic {ar == w.w('dv.chk', True)}; "
               f"gone when it ended {gone} (148.3; named: the row is told again at the list's next change)")
    finally:
        w.close()


# ---- sections 150 and 151 (round P147): earned and spent rows, what is kept for questions, the dated amounts, the
# history's end, a computer its owner removed. Written, not run; they need dn-engine-p147.exe (DN_ENGINE), this round's
# fake_node.py ("w": true plays mt-node v9.8w) and a frame that carries this round's pages
P147 = """() => { const g = id => document.getElementById(id), tx = id => g(id) ? g(id).textContent : null; return {
  fig: (document.querySelector('#cr-fig b') || {}).textContent || null, ing: tx('cr-ing'), last: tx('cr-ing-last'), rest: tx('cr-ing-rest'), kept: tx('cr-kept'),
  hint: tx('cr-amth'), floor: tx('cr-floor'), more: !!document.querySelector('#cr-hist [data-c=more]'), removed: g('cr-removed') ? [...g('cr-removed').querySelectorAll('p')].map(p => p.textContent) : null,
  send: !g('cr-send').hidden, hist: !g('cr-hist').hidden, form: !!g('cr-to'), mine: !!g('cr-myid'),
  rows: [...document.querySelectorAll('#cr-hist .cr-item')].map(r => ({ kind: r.getAttribute('data-kind'), what: r.querySelector('.cr-what b').textContent,
    why: (r.querySelector('.cr-for') || {}).textContent || '', when: r.querySelector('.cr-what small').textContent, amt: r.querySelector('.cr-amt').textContent, label: r.getAttribute('aria-label') || '' })),
  all: g('place-credits').textContent }; }"""
P147_NOT = ["ticket", "channel", "epoch", "leaf", "reserved", "pruned", "wepoch", "tier"]   # 150: no word of the protocol
P147_KEYS = ["cr.h.earnedfor", "cr.h.spentfor", "cr.b.kept", "cr.b.last", "cr.b.rest", "cr.h.floor", "cr.x.t", "cr.x.s", "cr.x.keep"]


def mw87():
    """150.1: an earned and a spent day with their second lines; no channel or ticket text anywhere in the place"""
    w = node_win(w=True, history=TC.work_history())
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-hist .cr-item').length >= 4", 15000)
        a = p.evaluate(P147)
        r = a["rows"]
        kinds = [x["kind"] for x in r]
        en = (kinds == ["earned", "spent", "sent", "earned"] and r[0]["what"] == w.w("cr.h.earned") and r[0]["why"] == w.w("cr.h.earnedfor") and r[1]["what"] == w.w("cr.h.spent")
              and r[1]["why"] == w.w("cr.h.spentfor") and r[2]["why"] == "" and "0.001" in r[0]["amt"] and "0.002" in r[1]["amt"])
        clean = not any(x in a["all"].lower() for x in P147_NOT) and TC.CH not in a["all"] and TC.TK not in a["all"]
        ing = w.w("cr.h.ing").split("{day}")[0] in r[0]["when"] and w.w("cr.h.ing").split("{day}")[0] not in r[3]["when"]
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#cr-hist .cr-item').length >= 4", 8000)
        b = p.evaluate(P147)["rows"]
        ar = b[0]["why"] == w.w("cr.h.earnedfor", True) and b[1]["why"] == w.w("cr.h.spentfor", True)
        report("MW87", w.node_ok and got and en and clean and ing and ar,
               f"rows {kinds}; \"{r[0]['what']}\" / \"{r[0]['why']}\" {r[0]['amt']}; \"{r[1]['what']}\" / \"{r[1]['why']}\" {r[1]['amt']}; the day still being confirmed says so and the older one does not {ing}; "
               f"no word of the protocol, no channel and no ticket in the place {clean}; in Arabic the two lines {ar} (150.1, CRD-I3)")
    finally:
        w.close()


def mw88():
    """150.2: the kept line; "You can send up to" is the node's figure, smaller than the large one"""
    w = node_win(w=True, reserved=9000000, sendable=38321999)
    try:
        p = w.p
        got = place(w)
        waitj(p, "!!document.getElementById('cr-kept')", 15000)
        a = p.evaluate(P147)
        ok = (w.node_ok and got and a["kept"] == w.w("cr.b.kept").replace("{n}", "9.0") and a["fig"] == "47" and a["hint"] == w.w("cr.s.amth").replace("{n}", "38.321"))
        pay_script(w.e, reserved=0, sendable=47321999, epoch=8)
        gone = bool(waitj(p, "!document.getElementById('cr-kept')", 45000))
        report("MW88", ok and gone, f"\"{a['kept']}\"; the large figure {a['fig']}; \"{a['hint']}\"; with nothing kept the line goes {gone} (150.2, CRD-I24)")
    finally:
        w.close()


def mw89():
    """150.3: one dated amount; several: the first and the last date; an undated rest; none"""
    out = []
    d1, d2 = TC.W_DAY + 3, TC.W_DAY + 9
    for name, kw, want in (("one dated amount", {"rows": [[d1, 7000000]]}, ("ing", False, False)),
                           ("two dated amounts", {"rows": [[d1, 3000000], [d2, 4000000]]}, ("ings", True, False)),
                           ("two and a rest", {"rows": [[d1, 3000000], [d2, 2000000]]}, ("ings", True, True)),
                           ("none dated", {}, ("ing0", False, False))):
        w = node_win(w=True, **kw)
        try:
            p = w.p
            got = place(w)
            waitj(p, "!!document.getElementById('cr-ing')", 15000)
            if kw:
                waitj(p, "/[0-9]{4}/.test(document.getElementById('cr-ing').textContent)", 15000)
            a = p.evaluate(P147)
            key, last, rest = want
            lead = w.w("cr.b." + key).split("{n}")[1].split("{")[0].strip()[:30]
            ok = (w.node_ok and got and lead in (a["ing"] or "") and (a["last"] is not None) == last and (a["rest"] is not None) == rest
                  and (not last or a["last"] == w.w("cr.b.last").replace("{day}", pday(w, d2 * DAY))) and (not rest or a["rest"] == w.w("cr.b.rest").replace("{n}", "2.0"))
                  and (key != "ing0" or a["ing"] == w.w("cr.b.ing0").replace("{n}", "7.0")) and (key == "ing0" or pday(w, d1 * DAY) in (a["ing"] or "")))
            out.append((name, ok, f"\"{a['ing']}\" / {a['last']!r} / {a['rest']!r}"))
        finally:
            w.close()
    report("MW89", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (150.3, CRD-I25)")


def mw90():
    """150.4: the floor's line where the history ends, and no "Show more"; absent with no floor"""
    hist8 = [{"kind": "lab", "time": D0 - (9 - i) * DAY, "amount": 1000000 * (i + 1)} for i in range(8)]
    w = node_win(w=True, history=hist8, floor=4)
    try:
        got = place(w)
        waitj(w.p, "document.querySelectorAll('#cr-hist .cr-item').length >= 5", 15000)
        a = w.p.evaluate(P147)
        ok1 = w.node_ok and got and len(a["rows"]) == 5 and a["floor"] == w.w("cr.h.floor") and not a["more"]
    finally:
        w.close()
    w = node_win(w=True, history=hist8)
    try:
        got2 = place(w)
        waitj(w.p, "document.querySelectorAll('#cr-hist .cr-item').length >= 8", 15000)
        a2 = w.p.evaluate(P147)
        ok2 = got2 and len(a2["rows"]) == 8 and a2["floor"] is None
    finally:
        w.close()
    report("MW90", ok1 and ok2, f"five rows, then \"{a['floor']}\", no button {not a['more']}; with every entry kept: eight rows and no such line {ok2} (150.4)")


def mw91():
    """the new lines in Arabic: kept, the last date, the rest, the floor; each figure and day isolated"""
    hist8 = [{"kind": "lab", "time": D0 - (9 - i) * DAY, "amount": 1000000 * (i + 1)} for i in range(8)]
    d1, d2 = TC.W_DAY + 3, TC.W_DAY + 9
    w = node_win(w=True, reserved=9000000, sendable=38321999, rows=[[d1, 3000000], [d2, 2000000]], history=hist8, floor=4)
    try:
        p = w.p
        got = place(w)
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && !!document.getElementById('cr-kept') && !!document.getElementById('cr-ing-rest') && !!document.getElementById('cr-floor')", 20000)
        a = p.evaluate(P147)
        iso = p.evaluate("['cr-kept','cr-ing-rest'].every(i => !!document.querySelector('#' + i + ' b bdi')) && !!document.querySelector('#cr-ing-last bdi')")
        ok = (w.node_ok and got and a["kept"] == w.w("cr.b.kept", True).replace("{n}", "9.0") and a["rest"] == w.w("cr.b.rest", True).replace("{n}", "2.0")
              and a["last"] == w.w("cr.b.last", True).replace("{day}", pday(w, d2 * DAY, True)) and a["floor"] == w.w("cr.h.floor", True) and iso)
        report("MW91", ok, f"\"{a['kept']}\"; \"{a['last']}\"; \"{a['rest']}\"; \"{a['floor']}\"; each figure and day isolated {iso} (150)")
    finally:
        w.close()


def mw92():
    """151: a computer its owner removed: the one card in both languages; no form, address or history; My computers' page"""
    w = node_win("joined", w=True)
    try:
        p = w.p
        got = place(w)
        waitj(p, "!!document.getElementById('cr-fig')", 15000)
        pay_script(w.e, removed=True, say_once="removed")
        there = bool(waitj(p, "!!document.getElementById('cr-removed')", 45000))
        a = p.evaluate(P147)
        en = a["removed"] == [w.w("cr.x.t"), w.w("cr.x.s"), w.w("cr.x.keep")] and a["fig"] is None and not a["send"] and not a["hist"] and not a["form"] and not a["mine"]
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && !!document.getElementById('cr-removed')", 8000)
        ar = p.evaluate(P147)["removed"] == [w.w("cr.x.t", True), w.w("cr.x.s", True), w.w("cr.x.keep", True)]
        p.evaluate("DNMain.look('en')")
        p.evaluate("DNMain.go('computers')")
        dv = bool(waitj(p, "!document.getElementById('place-computers').hidden && !!document.getElementById('dv-gone')", 15000))
        report("MW92", w.node_ok and got and there and en and ar and dv,
               f"the card {a['removed']}; no figure, form, address or history {en}; in Arabic {ar}; My computers shows its page of a removed computer {dv} (151, RM-I1)")
    finally:
        w.close()


TESTS = {"MW87": mw87, "MW88": mw88, "MW89": mw89, "MW90": mw90, "MW91": mw91, "MW92": mw92, "MW82": mw82, "MW83": mw83, "MW84": mw84, "MW85": mw85, "MW86": mw86, "MW46": mw46, "MW47": mw47, "MW48": mw48, "MW49": mw49, "MW50": mw50, "MW51": mw51, "MW52": mw52, "MW53": mw53, "MW54": mw54, "MW55": mw55,
         "MW56": mw56, "MW57": mw57, "MW58": mw58,
         "MW68": mw68, "MW69": mw69, "MW70": mw70, "MW71": mw71, "MW72": mw72, "MW73": mw73, "MW74": mw74,
         "MW75": mw75, "MW76": mw76, "MW77": mw77, "MW78": mw78, "MW79": mw79, "MW81": mw81}

# ---- section 155 (round P148). Written, not run; they need dn-engine-p148.exe (DN_ENGINE)
def mw94():
    """155.1: an ended row's day is the day it ended when its source says it; without it, the record's own day"""
    pens = [{"device": NEWK[:16], "kind": "amount", "state": "returned", "credits": 2500, "until": D0 + DAY, "ended": D0 + 5 * DAY},
            {"kind": "out", "state": "returned", "until": D0 + DAY}]
    w = pens_win(pens, 0)
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-pens [data-state]').length === 2", 8000)
        a = p.evaluate(PEN)
        t = [x["text"] for x in a["rows"]]
        want = [w.w("cr.p.ar").replace("{name}", "Study laptop").replace("{n}", "2.5").replace("{day}", pday(w, D0 + 5 * DAY)),
                w.w("cr.p.or").replace("{name}", w.w("cr.p.one")).replace("{day}", pday(w, D0 + DAY))]
        report("MW94", w.node_ok and got and t == want, f"\"{(t or [''])[0]}\" (the day it ended, not the record's own day: {t[:1] == want[:1]}); with no such day: \"{(t + ['', ''])[1]}\" (155.1)")
    finally:
        w.close()


def mw95():
    """155.1: a record still open after its day says no day, in both languages"""
    pens = [{"device": NEWK[:16], "kind": "amount", "state": "held", "credits": 4000, "until": D0},
            {"kind": "out", "state": "held", "until": D0}]
    w = pens_win(pens, 4000)
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-pens [data-state]').length === 2", 8000)

        def want(ar):
            return [w.w("cr.p.ahp", ar).replace("{name}", "Study laptop").replace("{n}", "4.0"), w.w("cr.p.ohp", ar).replace("{name}", w.w("cr.p.one", ar))]
        a = p.evaluate(PEN)
        en = [x["text"] for x in a["rows"]] == want(False)
        undated = pday(w, D0) not in a["all"] and "{day}" not in a["all"]
        under = a["self"] == w.w("cr.p.self") and a["todo"] == w.w("cr.p.do")
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#cr-pens [data-state]').length === 2", 8000)
        r = p.evaluate(PEN)
        ar = [x["text"] for x in r["rows"]] == want(True) and pday(w, D0, True) not in r["all"]
        report("MW95", w.node_ok and got and en and ar and undated and under,
               f"\"{(a['rows'] or [{'text': ''}])[0]['text']}\"; \"{(a['rows'] + [{'text': ''}, {'text': ''}])[1]['text']}\"; no day in either {undated}; the two lines under them {under}; in Arabic {ar} (155.1)")
    finally:
        w.close()


def mw96():
    """155.1: the history's four rows of a second look: the title, the line under it, the sign or its absence; Arabic"""
    w = node_win(w=True, x=True, history=TC.look_history())
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-hist .cr-item').length >= 5", 15000)
        a = p.evaluate(P147)
        r = a["rows"][:4]
        kinds = [x["kind"] for x in r]
        words = all(x["what"] == w.w("cr.h." + x["kind"]) and x["why"] == w.w("cr.h." + x["kind"] + "for") for x in r)
        sign = {x["kind"]: x["amt"].strip()[:1] for x in r}
        signs = sign.get("part") == "+" and sign.get("gone") == "−" and sign.get("back", "+").isdigit() and sign.get("aside", "+").isdigit()
        clean = not any(x in a["all"].lower() for x in NOT_SAID) and TC.PEN_ID not in a["all"]
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#cr-hist .cr-item').length >= 5", 8000)
        b = p.evaluate(P147)["rows"][:4]
        ar = all(x["what"] == w.w("cr.h." + x["kind"], True) and x["why"] == w.w("cr.h." + x["kind"] + "for", True) for x in b) and len(b) == 4
        ok = w.node_ok and got and kinds == ["part", "gone", "back", "aside"] and words and signs and clean and ar
        report("MW96", ok, f"the rows {kinds}; each its title and its line {words}: \"{(r or [{'what': '', 'why': ''}])[0]['what']}\" / \"{(r or [{'what': '', 'why': ''}])[0]['why']}\"; "
               f"the signs {sign} (none where nothing moved: {signs}); no word of the protocol {clean}; in Arabic {ar} (155.1, PV-I2, PV-I7)")
    finally:
        w.close()


TESTS.update({"MW94": mw94, "MW95": mw95, "MW96": mw96})



# ---- sections 164 and 165 (round P150): the work counted and the ledger's newer answers, in the window. Written, not run
WORKJS = """() => { const g = id => document.getElementById(id), tx = id => g(id) ? g(id).textContent : null, b = g('cr-work'); return {
  there: !!b, t: tx('cr-work-t'), h: tx('cr-work-h'), amounts: b ? b.querySelectorAll('.cr-amt').length : 0, inlist: b ? b.querySelectorAll('.cr-item').length : 0,
  rows: b ? [...b.querySelectorAll('[data-work]')].map(r => ({ state: r.getAttribute('data-state'), day: r.querySelector('b').textContent, line: r.querySelector('small').textContent,
    kinds: (r.querySelector('.cr-wkinds') || {}).textContent || null })) : [],
  hist: document.querySelectorAll('#cr-hist .cr-item').length, debt: tx('cr-debt'), denied: tx('cr-denied'), all: g('place-credits').textContent }; }"""
P150_NOT_SAID = ["debt", "ticket", "pool", "decoy", "exam", "evidence", "epoch", "channel", "denied", "ledger"]   # the protocol's words, never the person's


def mw105():
    """164.3: the work not in the history yet, above the history's list: a line a day in its state's words, the four
    kinds where the day's list was read, the line that it is a count and not credits; no amount in it; in Arabic"""
    w = node_win(w=True, x=True, y=True, work=TC.WORK)
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-work [data-work]').length === 4", 15000)

        def want(ar):
            def n(x):
                return str(x)
            k = w.w("cr.w.kinds", ar)
            return [(w.w("cr.w.open", ar).replace("{n}", n(3)), k.replace("{a}", "2").replace("{p}", "1").replace("{f}", "0").replace("{d}", "0")),
                    (w.w("cr.w.way", ar).replace("{n}", n(2)), k.replace("{a}", "1").replace("{p}", "0").replace("{f}", "1").replace("{d}", "0")),
                    (w.w("cr.w.done", ar).replace("{n}", n(3)) + " " + w.w("cr.w.left", ar).replace("{n}", n(1)), k.replace("{a}", "2").replace("{p}", "1").replace("{f}", "0").replace("{d}", "1")),
                    (w.w("cr.w.late", ar).replace("{n}", n(1)), None)]
        a = p.evaluate(WORKJS)
        en = [(x["line"], x["kinds"]) for x in a["rows"]] == want(False) and [x["state"] for x in a["rows"]] == ["open", "way", "done", "late"]
        days = [x["day"] for x in a["rows"]] == [pday(w, (TC.E0 - i) * DAY, utc=True) for i in range(4)]
        clean = not any(x in a["all"].lower() for x in P150_NOT_SAID) and "c0de" not in a["all"]
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#cr-work [data-work]').length === 4", 8000)
        r = p.evaluate(WORKJS)
        ar = [(x["line"], x["kinds"]) for x in r["rows"]] == want(True) and r["t"] == w.w("cr.w.t", True) and r["h"] == w.w("cr.w.h", True)
        ok = w.node_ok and got and a["t"] == w.w("cr.w.t") and a["h"] == w.w("cr.w.h") and en and days and a["amounts"] == 0 and a["inlist"] == 0 and clean and ar
        report("MW105", ok, f"\"{a['t']}\": {[x['line'] for x in a['rows']]}; the kinds {[x['kinds'] for x in a['rows']][:1]}; each day the ledger's {days}; \"{a['h']}\"; no amount in the block {a['amounts'] == 0}, "
               f"its rows are not the history's {a['inlist'] == 0}; no word of the protocol {clean}; in Arabic {ar} (164.3, WK-I4)")
    finally:
        w.close()


def mw106():
    """164.5: no block where the node counts no work (not on; a node before v9.8y), and the history is as before; the
    block leaves when the node says this computer was removed"""
    out = []
    for name, sc in (("work not on", {"w": True, "x": True, "y": True}), ("a node before v9.8y", {"w": True, "x": True})):
        w = node_win(history=TC.look_history(), **sc)
        try:
            got = place(w)
            waitj(w.p, "document.querySelectorAll('#cr-hist .cr-item').length >= 5", 15000)
            a = w.p.evaluate(WORKJS)
            out.append((name, w.node_ok and got and not a["there"] and a["hist"] >= 5))
        finally:
            w.close()
    w = node_win(w=True, x=True, y=True, work=TC.WORK)
    try:
        got = place(w)
        there = waitj(w.p, "!!document.getElementById('cr-work')", 15000)
        pay_script(w.e, removed=True, say_once="removed")
        gone = waitj(w.p, "!!document.getElementById('cr-removed') && !document.getElementById('cr-work')", 15000)
        out.append(("removed by its owner", w.node_ok and got and bool(there) and bool(gone)))
    finally:
        w.close()
    report("MW106", all(x[1] for x in out), "; ".join(f"{n}: {'no block' if ok else 'NOT as said'}" for n, ok in out) + " (164.5, WK-I3)")


def mw107():
    """165.1: the balance below zero in one line of the balance card, with the engine's figure; the second sentence only
    when the node says questions were turned down; no word of the protocol; in Arabic"""
    w = node_win(w=True, x=True, y=True, work=TC.WORK, credits=0, sendable=0, confirming=0, held=0, debt=2500999, denied_own=2)
    try:
        p = w.p
        got = place(w)
        waitj(p, "!!document.getElementById('cr-denied')", 15000)
        a = p.evaluate(WORKJS)
        en = a["debt"] == w.w("cr.b.debt").replace("{n}", "2.5") + " " + w.w("cr.b.denied") and a["denied"] == w.w("cr.b.denied")
        clean = not any(x in a["all"].lower() for x in P150_NOT_SAID)
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && !!document.getElementById('cr-debt')", 8000)
        r = p.evaluate(WORKJS)
        ar = r["debt"] == w.w("cr.b.debt", True).replace("{n}", "2.5") + " " + w.w("cr.b.denied", True)
        pay_script(w.e, denied_own=0, say_once="work")
        alone = waitj(p, "!!document.getElementById('cr-debt') && !document.getElementById('cr-denied')", 15000)
        pay_script(w.e, debt=0, credits=5000000, sendable=5000000, say_once="balance")
        gone = waitj(p, "!document.getElementById('cr-debt')", 15000)
        report("MW107", w.node_ok and got and en and clean and ar and bool(alone) and bool(gone),
               f"\"{a['debt']}\" {en}; no word of the protocol {clean}; in Arabic {ar}; with none turned down the first sentence alone {bool(alone)}; with no balance below zero no line {bool(gone)} (165.1)")
    finally:
        w.close()


def mw108():
    """165.2: the history's three newer rows when the node says their kinds by words: the title, the line under it, the
    sign; a day's total rounded; in Arabic; said as numbers (the tree's node) they have no row"""
    w = node_win(w=True, x=True, words10=True, history=TC.l10_history())
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-hist .cr-item').length >= 4", 15000)
        a = p.evaluate(P147)
        r = a["rows"][:3]
        kinds = [x["kind"] for x in r]
        words = all(x["what"] == w.w("cr.h." + x["kind"]) and x["why"] == w.w("cr.h." + x["kind"] + "for") for x in r)
        sign = {x["kind"]: x["amt"].strip()[:1] for x in r}
        figs = [x["amt"].strip()[1:] for x in r]
        clean = not any(x in a["all"].lower() for x in P150_NOT_SAID + NOT_SAID)
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#cr-hist .cr-item').length >= 4", 8000)
        b = p.evaluate(P147)["rows"][:3]
        ar = all(x["what"] == w.w("cr.h." + x["kind"], True) and x["why"] == w.w("cr.h." + x["kind"] + "for", True) for x in b) and len(b) == 3
        ok1 = w.node_ok and got and kinds == ["refund", "helped", "madeup"] and words and sign == {"refund": "+", "helped": "+", "madeup": "−"} and figs == ["1.4", "4.0", "2"] and clean and ar
    finally:
        w.close()
    w = node_win(w=True, x=True, history=TC.l10_history())
    try:
        got2 = place(w)
        waitj(w.p, "document.querySelectorAll('#cr-hist .cr-item').length >= 1", 15000)
        time.sleep(1.0)
        k2 = [x["kind"] for x in w.p.evaluate(P147)["rows"]]
        ok2 = w.node_ok and got2 and k2 == ["test"]
    finally:
        w.close()
    report("MW108", ok1 and ok2, f"the rows {kinds}; each its title and its line {words}; the signs {sign}; the figures {figs}; no word of the protocol {clean}; in Arabic {ar}; "
           f"said as numbers: {k2} (165.2)")


TESTS.update({"MW105": mw105, "MW106": mw106, "MW107": mw107, "MW108": mw108})


# round P151 (docs/program-spec.md 170, 171): written, not run
def mw109():
    """170.2: a day's total for one kind of other work says which in its line; a day of two kinds keeps the general
    line; a repayment's line ends with what was still below zero, or that nothing was; under a thousandth, nothing
    more; no word of the protocol; in Arabic"""
    w = node_win(w=True, x=True, words10=True, tails10=True, history=TC.zc_history())
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-hist .cr-item').length >= 7", 15000)

        def want(ar):
            f = w.w("cr.h.madeupfor", ar)
            return [w.w("cr.h.refundfor", ar), w.w("cr.h.of.files", ar), w.w("cr.h.helpedfor", ar), f + " " + w.w("cr.h.madeupleft", ar).replace("{n}", "2.5"), f + " " + w.w("cr.h.madeupzero", ar), f]
        a = p.evaluate(P147)
        why = [x["why"] for x in a["rows"][:6]]
        en = why == want(False)
        label = w.w("cr.h.madeupzero").rstrip(".") in a["rows"][4]["label"] and w.w("cr.h.of.files").rstrip(".") in a["rows"][1]["label"]
        clean = not any(x in a["all"].lower() for x in P150_NOT_SAID + NOT_SAID + ["seeding", "relay", "idle"])
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#cr-hist .cr-item').length >= 7", 8000)
        ar = [x["why"] for x in p.evaluate(P147)["rows"][:6]] == want(True)
        report("MW109", bool(w.node_ok and got and en and label and clean and ar), f"the lines {why}: as the words say {en}; in a row's spoken name {label}; no word of the protocol {clean}; in Arabic {ar} (170.2)")
    finally:
        w.close()


DOWNJS = """() => ({ lines: [...document.querySelectorAll('#cr-bal .cr-down')].map(p => ({ why: p.getAttribute('data-why'), id: p.id, text: p.textContent })),
  after: (() => { const d = document.getElementById('cr-debt'), n = document.querySelector('#cr-bal .cr-down'); return !!d && !!n && !!(d.compareDocumentPosition(n) & 4); })(),
  all: document.getElementById('place-credits').textContent })"""


def mw110():
    """171.4: the credits the network stopped accepting, under the balance-below-zero line: a line a reason with the day
    of its newest, the newest first, three at most; no id and no word of the protocol; in Arabic; none when the node
    names none"""
    now = int(time.time())
    rows = TC.denied_rows(("debt", now - 3 * TC.DAY), ("removed", now - 2 * TC.DAY), ("debt", now - TC.DAY), ("7", now - 3600), ("debt", now - 30 * TC.DAY))
    w = node_win(w=True, x=True, y=True, work=TC.WORK, credits=0, sendable=0, confirming=0, held=0, debt=2500999, denied_own=5, denied_rows=rows)
    try:
        p = w.p
        got = place(w)
        waitj(p, "document.querySelectorAll('#cr-bal .cr-down').length >= 3", 15000)
        a = p.evaluate(DOWNJS)
        order = [x["why"] for x in a["lines"]]
        ids = [x["id"] for x in a["lines"]] == ["cr-down-" + x for x in order]
        heads = all(x["text"].startswith(w.w("cr.b.dn." + x["why"]).split("{day}")[0]) and x["text"].endswith(w.w("cr.b.dn." + x["why"]).split("{day}")[1]) and "{" not in x["text"] for x in a["lines"])
        clean = not any(x in a["all"].lower() for x in P150_NOT_SAID) and ("%032x" % 0xd0) not in a["all"]
        p.evaluate("DNMain.look('ar')")
        time.sleep(0.5)
        waitj(p, "document.documentElement.dir === 'rtl' && document.querySelectorAll('#cr-bal .cr-down').length >= 3", 8000)
        r = p.evaluate(DOWNJS)
        ar = all(x["text"].startswith(w.w("cr.b.dn." + x["why"], True).split("{day}")[0]) and x["text"].endswith(w.w("cr.b.dn." + x["why"], True).split("{day}")[1]) for x in r["lines"]) and len(r["lines"]) == 3
        ok1 = w.node_ok and got and order == ["other", "debt", "removed"] and ids and heads and a["after"] and clean and ar
    finally:
        w.close()
    w = node_win(w=True, x=True, y=True, work=TC.WORK, credits=0, sendable=0, confirming=0, held=0, debt=2500999, denied_own=2)
    try:
        got2 = place(w)
        waitj(w.p, "!!document.getElementById('cr-denied')", 15000)
        none = w.p.evaluate(DOWNJS)["lines"] == []
        ok2 = w.node_ok and got2 and none
    finally:
        w.close()
    report("MW110", bool(ok1 and ok2), f"the lines' reasons {order} (expected other, debt, removed); each its words around a day {heads}; under the balance-below-zero line {a['after']}; no id and no word of the protocol {clean}; "
           f"in Arabic {ar}; a node that names none: no line {none} (171.4)")


TESTS.update({"MW109": mw109, "MW110": mw110})

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
