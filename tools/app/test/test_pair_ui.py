#!/usr/bin/env python3
"""The screens for adding a computer by its 9-digit code (docs/program-spec.md 95.8, plan 10c; decision 267): PU1-PU7,
and PU8 for "Join my other computers instead" (96.10), in the Windows frame through its test port, on the real engine with test_profile's profile and fake_node.py's pake
lines (MARKDIR/pake.json), as test_pair does. The code and the other computer's name are the suite's own (test_pair's
CODE, NAME, SYSTEM); this computer's own name and system are never printed (only whether the page shows them).

    python tools/app/test/test_pair_ui.py [PU1 ...]

DN_ENGINE (default dn-engine-p86b.exe: enter's answer names this computer, 95.2; the join instead of 96; moving's needs_key) and DN_SHELL
(default dn-shell-p81b.exe) choose the programs. On the Mac the cases run in the Mac frame (test_shell_mac's Shell over its test
hook; mac-prog.sh's "shell" word with pu1 ... pu8), its defaults the last build's out/frame/DeepNile and out/engine/dn-engine.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
if sys.platform != "darwin":
    os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p86b.exe"))
    os.environ.setdefault("DN_SHELL", os.path.join(ROOT, "tools", "app", "shell", "win", "out", "dn-shell-p81b.exe"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
if sys.platform == "darwin":
    # the Mac frame through its test hook (program-spec 77): test_shell_mac's Shell makes the same calls of the page;
    # its import names the last build's frame and engine and keeps the engines' keys in files (DN_TEST_KEYS)
    from test_shell_mac import Shell  # noqa: E402
else:
    from test_shell import Shell  # noqa: E402
from engtest import report, run, wait_for  # noqa: E402
from test_profile import agree, engine, node_state  # noqa: E402
from test_pair import CODE, NAME, STATUS, SYSTEM, HOME_FLOW, home_keys, keyfile, new_keys, newest, owner_text, script  # noqa: E402
from test_pair import H_SEED, N_SEED, dedup, ed_pub, joined_ok, key_bytes, mistaken, owner_argv, pev, some_history, until  # noqa: E402

GROUPED = CODE[:3] + " " + CODE[3:6] + " " + CODE[6:]


def waitj(p, expr, ms=8000):
    t0 = time.time()
    while time.time() - t0 < ms / 1000:
        try:
            if p.evaluate(expr):
                return True
        except Exception:
            pass
        time.sleep(0.05)
    return False


class Win:
    """an engine with the fake node (its owner: "home", "none" or "joined") and the frame on the main window, Settings
    open; or, with first=True, a new computer's first run at its first step. pre: the data folder's files instead of the
    suite's keys (section 96's mistaken home); rec: a home's recovery words "check"ed, only "show"n (unconfirmed) or
    "skip"ped; setup(channel): what the engine holds before the window opens (conversations, projects)"""

    def __init__(self, who="home", first=False, pre=None, rec="check", setup=None):
        self.console = []
        self.e, _ = engine("normal", start=False)
        if pre:
            pre(self.e)
        elif who == "home":
            home_keys(self.e)
        else:
            new_keys(self.e)
        if who == "joined":
            keyfile(self.e, "device.key.owner", owner_text().encode())
        self.e.start()
        self.s = None
        try:
            c = self.e.chan()
            if not first:
                agree(c)
                if who == "home":
                    c.call("id.owner.new")
                    words = c.call("id.recovery.show")["r"]["words"]
                    if rec == "skip":   # section 30: after both warnings
                        c.call("id.recovery.skip", {"warned": 2})
                    elif rec == "check":
                        c.call("id.recovery.check", {"at": [1, 2], "words": words[:2]})
                    self.node_ok = bool(wait_for(lambda: "--owner-key" in newest(self.e).get("argv", []) and node_state(c) == "up", 20))
                else:
                    self.node_ok = bool(wait_for(lambda: node_state(c) == "up", 15))
                if setup:
                    setup(c)
                c.call("first.measure")
                c.call("first.finish")
            else:
                self.node_ok = True
            c.close()
            self.s = Shell(self.e.data, page="main/index.html").start()
            self.p = self.s.page
            self.p.on("console", lambda m: self.console.append((m.type, m.text)))
            if first:
                waitj(self.p, "location.pathname.endsWith('/firstrun/index.html') && window.DNE && DNE.state === 'up' && !document.getElementById('s-share').hidden", 15000)
            else:
                waitj(self.p, "DNE.state === 'up'", 10000)
                self.settings()
        except Exception:
            self.close()
            raise

    def settings(self):
        self.p.evaluate("DNMain.go('computers')")   # section 132.3 (P134): the card lives in My computers
        return waitj(self.p, "!document.getElementById('place-computers').hidden && !!document.getElementById('set-pair') && !document.getElementById('set-pair').hidden "
                             "&& document.querySelector('#set-pair .pr-in').children.length > 0", 8000)

    def chan(self):
        return self.e.chan()

    def w(self, key, ar=False):
        return self.p.evaluate(f"DN_WORDS[{key!r}][{1 if ar else 0}]")

    def wp(self, key):
        """a word as the page's own DNWords gives it (the first run's own table, then words.js)"""
        return self.p.evaluate(f"DNWords({key!r})")

    def card(self):
        return self.p.evaluate("(document.querySelector('#set-pair .pr-in') || {}).textContent || ''")

    def q(self, sel, prop="textContent"):
        return self.p.evaluate(f"(() => {{ const e = document.querySelector({sel!r}); return e ? e[{prop!r}] : null; }})()")

    def focus(self):
        return self.p.evaluate("(() => { const e = document.activeElement; return e ? (e.getAttribute('data-f') || e.id || e.tagName) : null; })()")

    def close(self):
        if self.s:
            self.s.close()
        self.e.close()


def lines_of(text):
    return re.sub(r"\s+", " ", text or "").strip()


# ---- PU1: the home's flow
def pu1():
    """A0; A1: the code in three groups, the time counting, the tries (none, 5, then 4 with the dot and "not you"); the
    box at confirm with no button focused, Tab kept inside, Escape closing it with the question kept in the card;
    Add; A3 with the name; A4 with the name, Done focused; Done back to A0"""
    w = Win("home")
    try:
        p, out = w.p, []
        a0 = w.card()
        out.append(("A0", w.w("pr.t") in a0 and w.w("pr.lead.home") in a0 and w.w("pr.add") in a0 and w.w("pr.adds") in a0 and w.w("pr.getcode") in a0
                    and w.focus() not in ("row",), "the card, its lead and the row 'Get a code'; nothing took the focus"))
        flow = json.loads(json.dumps(HOME_FLOW))
        flow["show"]["events"] = [[0.1, {"state": "showing"}], [1.2, {"state": "showing", "tries_left": 5}], [3.5, {"state": "showing", "tries_left": 4}],
                                  [3.5, {"state": "confirm", "tries_left": 4}]]
        flow["approve yes"]["events"] = [[0.1, {"state": "pairing"}], [2.0, {"state": "done"}]]
        script(w.e, flow)
        p.evaluate("document.querySelector('#set-pair [data-pr=new]').click()")
        shown = waitj(p, f"(document.querySelector('#set-pair .dn-code') || {{}}).textContent === {GROUPED!r}", 5000)
        sr = w.q("#set-pair .pr-pair .dn-vh")
        sr_want = w.w("pr.code.sr").replace("{a}", "4 2 8").replace("{b}", "9 1 3").replace("{c}", "7 0 5")
        focus_label = w.focus() == "label"
        no_tries = w.q("#set-pair .pr-meta .dn-state") is None and w.w("pr.show.tries5") not in w.card()
        t1 = w.q("#set-pair [data-time]")
        time.sleep(1.6)
        t2 = w.q("#set-pair [data-time]")
        out.append(("A1", shown and sr == sr_want and focus_label and t1 and t2 and t1 != t2 and t1 in ("5:00", "4:59", "4:58") and "pr-time" in (w.q("#set-pair [data-time]", "className") or ""),
                    f"the code {GROUPED} in one line, the reader's words '{sr}', the focus on the label {focus_label}; the time {t1} then {t2}"))
        tries5 = waitj(p, f"document.querySelector('#set-pair .pr-meta').textContent.includes({w.w('pr.show.tries5')!r})", 4000)
        out.append(("A1 tries", no_tries and tries5, f"no tries line before tries_left came {no_tries}; then 'It stops working after 5 wrong tries' {tries5}"))
        t4 = w.w("pr.show.triesn").replace("{n}", "4")
        tries4 = waitj(p, f"(document.querySelector('#set-pair .pr-meta .dn-state') || {{}}).textContent === {t4!r}", 6000)
        dot = w.q("#set-pair .pr-meta .dn-dot.pr-warn", "className") is not None
        notyou = w.w("pr.show.notyou") in w.card()
        live = waitj(p, f"(document.querySelector('#set-pair > .dn-vh[role=status]') || {{}}).textContent === {t4!r}", 2000)
        out.append(("A1 4 left", tries4 and dot and notyou and live, f"'{t4}' with the warn dot {dot}, 'not you' {notyou}, said in the status region {live}"))
        box = waitj(p, "!document.getElementById('pr-veil').hidden", 6000)
        q_want = w.w("pr.cf.t").replace("{name}", NAME).replace("{system}", SYSTEM)
        bq = w.q("#pr-veil [role=dialog] h2")
        modal = p.evaluate("(() => { const d = document.querySelector('#pr-veil [role=dialog]'); return d && d.getAttribute('aria-modal') === 'true' && d.getAttribute('aria-labelledby') === 'pr-bq' && d.getAttribute('aria-describedby') === 'pr-bs'; })()")
        f0 = w.focus()
        no_code = GROUPED not in p.evaluate("document.body.textContent") and CODE not in p.evaluate("document.body.textContent")
        card_q = w.q("#set-pair h4")
        p.keyboard.press("Tab"); f1 = w.focus()
        p.keyboard.press("Tab"); f2 = w.focus()
        p.keyboard.press("Tab"); f3 = w.focus()
        out.append(("A2 box", box and bq == q_want and modal and f0 == "qbox" and no_code and card_q == q_want and (f1, f2, f3) == ("yes", "no", "yes"),
                    f"the box: its question right {bq == q_want}, a modal dialog {modal}, the focus on the question ({f0}), the code gone from the page {no_code}; "
                    f"the card asks too {card_q == q_want}; Tab: {f1}, {f2}, {f3}"))
        p.keyboard.press("Escape")
        closed = waitj(p, "document.getElementById('pr-veil').hidden", 2000)
        fq = w.focus()
        st = w.chan().call("device.pair.get")["r"]
        out.append(("A2 Escape", closed and fq == "qcard" and st.get("state") == "confirm", f"Escape closed the box {closed}; the focus on the card's question ({fq}); the engine still at {st.get('state')}"))
        p.evaluate("document.querySelector('#set-pair [data-pr=yes]').click()")
        want3 = w.w("pr.pair.h").replace("{name}", NAME)
        a3 = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {want3!r}", 4000)
        running = w.q("#set-pair dn-chain[running]", "tagName") is not None
        out.append(("A3", a3 and running, f"'{want3[:20]}...' with the chain running {running}"))
        want4 = w.w("pr.done.h").replace("{name}", NAME)
        a4 = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {want4!r}", 5000)
        f4 = w.focus()
        btns = p.evaluate("[...document.querySelectorAll('#set-pair .dn-actions button')].map(b => b.textContent)")
        still = w.q("#set-pair dn-chain[running]", "tagName") is None
        out.append(("A4", a4 and f4 == "ok" and btns == [w.w("pr.ok"), w.w("pr.another")] and still, f"done with the name {a4}, the focus on Done ({f4}), buttons {btns}, the chain still {still}"))
        p.keyboard.press("Escape")
        a0b = waitj(p, f"document.querySelector('#set-pair [data-pr=new]') && document.querySelector('#set-pair [data-pr=new]').textContent === {w.w('pr.getcode')!r}", 3000)
        no_name = NAME not in p.evaluate("document.body.textContent")
        out.append(("A0 again", a0b and no_name and w.focus() == "row", f"Escape as Done: A0, 'Get a code', the name dropped {no_name}, the focus on the row's button"))
        box_over_talk(w, out)
        bad = [f"{n}: {d}" for n, ok, d in out if not ok]
        report("PU1", w.node_ok and not bad, "; ".join(f"{n} {'ok' if ok else 'NO'}" for n, ok, _ in out) + ("" if not bad else " | " + " | ".join(bad)))
    finally:
        w.close()


def box_over_talk(w, out):
    """95.9 with the box opened over a conversation (the place "talk", its field focused), not Settings: after the box's
    own Add it stays for A3 and A4; Done closes it, the place and the focus as they were; "Add another" from it shows the
    new code in Settings' card; a failure shows its line in it with Done only, and Escape closes it; "Not this one"
    closes it at once"""
    p = w.p
    talk = "!document.getElementById('place-talk').hidden && document.getElementById('place-computers').hidden"

    def pairing(flow):
        """a code from Settings' card (a person's press), then the conversation's place with its field focused, until the
        box opens at confirm"""
        script(w.e, flow)
        w.settings()
        p.evaluate("document.querySelector('#set-pair [data-pr=new]').click()")
        code = waitj(p, f"(document.querySelector('#set-pair .dn-code') || {{}}).textContent === {GROUPED!r}", 5000)
        p.evaluate("DNMain.go('talk'); document.getElementById('t-in').focus()")
        f_in = w.focus()
        box = waitj(p, "!document.getElementById('pr-veil').hidden", 8000)
        return code and box and p.evaluate(talk), f_in, w.focus()

    def flow(after_yes, no=None):
        f = json.loads(json.dumps(HOME_FLOW))
        f["show"]["events"] = [[0.1, {"state": "showing", "tries_left": 5}], [2.5, {"state": "confirm", "tries_left": 5}]]
        f["approve yes"] = {"answer": "ok", "events": after_yes}
        if no:
            f["approve no"] = {"answer": "ok", "events": no}
        return f

    def buttons():
        return p.evaluate("[...document.querySelectorAll('#pr-veil .dn-actions button')].map(b => b.textContent)")

    done = flow([[0.1, {"state": "pairing"}], [1.5, {"state": "done"}]])
    ok, f_in, f0 = pairing(done)
    out.append(("C talk", ok and f_in == "t-in" and f0 == "qbox", f"the box over the conversation {ok}, the field focused before ({f_in}), the box's question after ({f0})"))
    p.evaluate("document.querySelector('#pr-veil [data-pr=yes]').click()")
    want3 = w.w("pr.pair.h").replace("{name}", NAME)
    a3 = waitj(p, f"(document.querySelector('#pr-veil .pr-say') || {{}}).textContent === {want3!r} && !!document.querySelector('#pr-veil dn-chain[running]')", 4000)
    f3 = w.focus()
    out.append(("C A3", a3 and f3 == "say" and p.evaluate(talk), f"after Add the box stays: '{want3[:20]}...' with the chain running {a3}, the focus on it ({f3}), the conversation under it"))
    want4 = w.w("pr.done.h").replace("{name}", NAME)
    a4 = waitj(p, f"(document.querySelector('#pr-veil .pr-say') || {{}}).textContent === {want4!r} && !document.querySelector('#pr-veil dn-chain[running]')", 5000)
    f4, b4 = w.focus(), buttons()
    out.append(("C A4", a4 and f4 == "ok" and b4 == [w.w("pr.ok"), w.w("pr.another")], f"A4 in the box {a4}, the focus on Done ({f4}), buttons {b4}"))
    p.keyboard.press("Enter")
    shut = waitj(p, "document.getElementById('pr-veil').hidden", 2000)
    fb = w.focus()
    out.append(("C Done", shut and fb == "t-in" and p.evaluate(talk) and NAME not in p.evaluate("document.body.textContent"),
                f"Done closed the box {shut}, the conversation still open, the focus back on its field ({fb}), the name gone"))

    ok, _, _ = pairing(done)
    p.evaluate("document.querySelector('#pr-veil [data-pr=yes]').click()")
    a4 = waitj(p, f"(document.querySelector('#pr-veil .pr-say') || {{}}).textContent === {want4!r}", 6000)
    script(w.e, flow([[0.1, {"state": "pairing"}], [0.8, {"state": "failed", "why": "timeout"}]]))
    p.evaluate("document.querySelector('#pr-veil [data-pr=another]').click()")
    a1 = waitj(p, f"document.getElementById('pr-veil').hidden && !document.getElementById('place-computers').hidden && (document.querySelector('#set-pair .dn-code') || {{}}).textContent === {GROUPED!r}", 5000)
    fa = w.focus()
    out.append(("C another", ok and a4 and a1 and fa == "label", f"'Add another' from the box: Settings opened on the new code {a1}, the focus on its label ({fa})"))

    p.evaluate("DNMain.go('talk'); document.getElementById('t-in').focus()")
    box = waitj(p, "!document.getElementById('pr-veil').hidden", 8000)
    p.evaluate("document.querySelector('#pr-veil [data-pr=yes]').click()")
    line = w.w("pr.f.timeout")
    fl = waitj(p, f"(document.querySelector('#pr-veil .pr-line') || {{}}).textContent === {line!r}", 5000)
    ff, bf = w.focus(), buttons()
    alert = w.q("#pr-veil .pr-line", "role") == "alert" or 'role="alert"' in (w.q("#pr-veil .pr-line", "outerHTML") or "")
    out.append(("C failure", box and fl and ff == "ok" and bf == [w.w("pr.ok")] and alert and p.evaluate(talk),
                f"a failure after Add: its line in the box {fl}, an alert {alert}, Done alone {bf}, focused ({ff})"))
    p.keyboard.press("Escape")
    shut = waitj(p, "document.getElementById('pr-veil').hidden", 2000)
    fe = w.focus()
    out.append(("C failure Escape", shut and fe == "t-in" and p.evaluate(talk), f"Escape closed it {shut}, the focus back on the conversation's field ({fe})"))

    ok, _, _ = pairing(flow([[0.1, {"state": "pairing"}]], no=[[0.6, {"state": "failed", "why": "not approved"}]]))
    p.evaluate("document.querySelector('#pr-veil [data-pr=no]').click()")
    t0 = time.time()
    at_once = waitj(p, "document.getElementById('pr-veil').hidden", 400)
    dt = time.time() - t0
    fn = w.focus()
    c = w.chan()
    try:
        ended = wait_for(lambda: c.call("device.pair.get")["r"].get("state") == "failed", 5)
    finally:
        c.close()
    still = waitj(p, "document.getElementById('pr-veil').hidden", 300) and w.focus() == "t-in"
    out.append(("C Not this one", ok and at_once and fn == "t-in" and bool(ended) and still and p.evaluate(talk),
                f"'Not this one' closed the box at once {at_once} ({dt:.2f} s, before the engine's word), the focus on the field ({fn}); "
                f"the engine's failure came {bool(ended)} and the box stayed shut, the focus kept {still}"))


# ---- PU2: the new side in Settings
def field(w, keys=None, insert=None, clear=True):
    p = w.p
    if clear:
        p.evaluate("(() => { const f = document.querySelector('#pr-code'); f.focus(); })()")
        p.keyboard.press("Escape") if w.q("#pr-code", "value") else None
        p.evaluate("document.querySelector('#pr-code').focus()")
    if keys:
        p.keyboard.type(keys)
    if insert:
        p.keyboard.insert_text(insert)
    time.sleep(0.05)
    return w.q("#pr-code", "value")


def pu2():
    """B0; B1's field (program-spec 10.4): grouping as typed, spaces and hyphens, Arabic-Indic and Persian digits, a
    tenth digit and a letter refused, Backspace never leaving a lone space, a paste whole or not at all, Escape; Join
    emptying the field; B2 (and "may be wrong" with "Type it again"); B3 with this computer's name and system; B4; B5;
    Done: the card one of yours (G6)"""
    w = Win("none")
    try:
        p, out = w.p, []
        b0 = w.card()
        out.append(("B0", w.w("pr.lead.new") in b0 and w.w("pr.join") in b0 and w.w("pr.joins") in b0 and w.w("pr.have") in b0, "lead, row 'Join your computers', 'I have a code'"))
        p.evaluate("document.querySelector('#set-pair [data-pr=have]').click()")
        opened = waitj(p, "document.activeElement && document.activeElement.id === 'pr-code'", 3000)
        attrs = p.evaluate("(() => { const f = document.getElementById('pr-code'); return [f.getAttribute('inputmode'), f.getAttribute('dir'), f.getAttribute('autocomplete'), f.getAttribute('spellcheck'), f.hasAttribute('name'), f.getAttribute('aria-describedby'), document.querySelector('label[for=pr-code]').textContent, f.placeholder]; })()")
        join_off = p.evaluate("document.querySelector('#set-pair [data-pr=join]').disabled")
        out.append(("B1 form", opened and attrs == ["numeric", "ltr", "off", "false", False, "pr-hint", w.w("pr.join.label"), ""] and join_off and w.w("pr.join.how") in w.card() and w.w("pr.join.hint") in w.card(),
                    f"the field focused {opened}; its attributes {attrs[:6]}; Join off {join_off}"))
        r = {}
        r["428913"] = field(w, "428913")
        r["+7"] = field(w, "7", clear=False)
        r["42 8-91"] = field(w, "42 8-91")
        r["arabic-indic"] = field(w, "٤٢٨٩١٣٧٠٥")
        join_on = p.evaluate("!document.querySelector('#set-pair [data-pr=join]').disabled")
        r["tenth"] = field(w, "1", clear=False)
        r["letter"] = field(w, "42a")
        r["persian"] = field(w, "۴۲۸۹")
        p.keyboard.press("Backspace")
        r["backspace"] = w.q("#pr-code", "value")
        r["paste"] = field(w, insert="428-913-705")
        r["paste too many"] = field(w, "4281", None)
        r["paste too many"] = field(w, insert="9137055", clear=False)
        r["paste letter"] = field(w, insert="12a", clear=False)
        r["paste fits"] = field(w, insert="91370", clear=False)
        p.keyboard.press("Escape")
        r["escape"] = w.q("#pr-code", "value")
        want = {"428913": "428 913", "+7": "428 913 7", "42 8-91": "428 91", "arabic-indic": "428 913 705", "tenth": "428 913 705", "letter": "42",
                "persian": "428 9", "backspace": "428", "paste": "428 913 705", "paste too many": "428 1", "paste letter": "428 1", "paste fits": "428 191 370", "escape": ""}
        bad = [f"{k}: {r[k]!r} not {want[k]!r}" for k in want if r.get(k) != want[k]]
        out.append(("B1 field", not bad and join_on, "every rule of 10.4 held" if not bad else "; ".join(bad)))
        p.keyboard.press("Escape")
        b0b = waitj(p, "!document.getElementById('pr-code') && !!document.querySelector('#set-pair [data-pr=have]')", 2000)
        out.append(("B1 Escape", b0b and w.focus() == "row", "Escape in the empty field closed the form, the focus on the row's button"))
        script(w.e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [2.0, {"state": "looking", "dropped": 1}], [2.5, {"state": "found"}],
                                                          [3.0, {"state": "pairing"}], [2.0, {"state": "done", "_write": [os.path.join(w.e.data, "keys", "device.key.owner"), owner_text()]}]]},
                     "history": {"answer": "history none", "events": []}})
        p.evaluate("document.querySelector('#set-pair [data-pr=have]').click()")
        waitj(p, "document.activeElement && document.activeElement.id === 'pr-code'", 3000)
        p.keyboard.type(CODE)
        p.keyboard.press("Enter")
        emptied = p.evaluate("!document.getElementById('pr-code') || document.getElementById('pr-code').value === ''")
        b2 = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {w.w('pr.look')!r}", 4000)
        f2 = w.focus()
        s2 = w.w("pr.look.s") in w.card() and w.q("#set-pair dn-chain[running][focus='1']", "tagName") is not None
        out.append(("B2", emptied and b2 and f2 == "say" and s2 and CODE not in p.evaluate("document.body.textContent"),
                    f"the field emptied at Join {emptied}; 'Looking...' with the focus on it ({f2}); 'Keep the code on its screen' and the chain searching {s2}"))
        wrong = waitj(p, f"document.querySelector('#set-pair').textContent.includes({w.w('pr.look.wrong')!r})", 4000)
        rt = p.evaluate("[...document.querySelectorAll('#set-pair .dn-actions button')].map(b => b.textContent)")
        out.append(("B2 wrong", wrong and rt == [w.w("pr.retype"), w.w("se.ncancel")], f"'may be wrong' {wrong}; buttons {rt}"))
        b3 = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {w.w('pr.found')!r}", 5000)
        g = w.chan().call("device.pair.get")["r"]
        lead = w.q("#set-pair .pr-say + .dn-lead") or ""
        named = bool(g.get("name")) and g.get("name") in lead and bool(g.get("system")) and g.get("system") in lead and w.q("#set-pair .dn-lead bdi.pr-name", "tagName") is not None
        out.append(("B3", b3 and named and w.q("#set-pair dn-chain[running]", "tagName") is None, f"'Found it' {b3}; this computer's own name and system as get gives them {named}; the chain still"))
        b4 = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {w.w('pr.pair.n')!r}", 5000)
        out.append(("B4", b4 and w.q("#set-pair dn-chain[running]", "tagName") is not None, "'Joining your computers...' with the chain running"))
        b5 = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {w.w('pr.done.n')!r}", 5000)
        f5 = w.focus()
        btn = p.evaluate("[...document.querySelectorAll('#set-pair .dn-actions button')].map(b => b.textContent)")
        out.append(("B5", b5 and f5 == "ok" and btn == [w.w("pr.ok")], f"'This computer is now one of yours' {b5}, the focus on Done ({f5}), buttons {btn}"))
        p.evaluate("document.querySelector('#set-pair [data-pr=ok-new]').click()")
        g6 = waitj(p, f"document.querySelector('#set-pair').textContent.includes({w.w('pr.lead.joined')!r})", 4000)
        txt = w.card()
        # Settings draws again on a look change with the owner it read when it opened ("none"): the card stays G6
        p.evaluate("document.querySelector('#theme [data-v=dark]').click()")
        time.sleep(0.6)
        p.evaluate("document.querySelector('#theme [data-v=system]').click()")
        time.sleep(0.6)
        kept = w.w("pr.lead.joined") in w.card() and w.w("pr.lead.new") not in w.card()
        out.append(("G6", g6 and kept and w.w("pr.joined.s") in txt and w.q("#set-pair .dn-setting", "tagName") is None and w.q("#set-pair button", "tagName") is None,
                    f"after Done: one of yours, the line on where new ones are added, no row, no button; kept after Settings drew again {kept}"))
        bad = [f"{n}: {d}" for n, ok, d in out if not ok]
        report("PU2", w.node_ok and not bad, "; ".join(f"{n} {'ok' if ok else 'NO'}" for n, ok, _ in out) + ("" if not bad else " | " + " | ".join(bad)))
    finally:
        w.close()


# ---- PU3: every why on its side
HOME_WHYS = ["wrong code", "5 wrong tries", "not found", "not approved", "expired", "cancelled", "no link pairing", "peers file", "no random source",
             "node", "node_gone", "timeout", "no owner step", "another owner", "owner refused", "owner unanswered", "history", "owner file", "a word unknown"]
NEW_WHYS = HOME_WHYS
HOME_KEY = {"wrong code": "pr.f.h.tries", "5 wrong tries": "pr.f.h.tries", "not found": "pr.f.h.expired", "not approved": "pr.f.h.notapproved", "expired": "pr.f.h.expired",
            "cancelled": "pr.c.home", "no link pairing": "pr.f.h.nolink", "peers file": "pr.f.disk", "no random source": "pr.f.random", "node": "pr.f.node",
            "node_gone": "pr.f.gone", "timeout": "pr.f.timeout", "no owner step": "pr.f.h.noown", "another owner": "pr.f.h.other", "owner refused": "pr.f.h.refused",
            "owner unanswered": "pr.f.h.unanswered", "history": "pr.f.other", "owner file": "pr.f.other", "a word unknown": "pr.f.other"}
NEW_KEY = {"wrong code": "pr.f.n.wrong", "5 wrong tries": "pr.f.n.wrong", "not found": "pr.f.n.notfound", "not approved": "pr.f.n.notapproved", "expired": "pr.f.n.expired",
           "cancelled": "pr.c.new", "no link pairing": "pr.f.n.nolink", "peers file": "pr.f.disk", "no random source": "pr.f.random", "node": "pr.f.node",
           "node_gone": "pr.f.gone", "timeout": "pr.f.timeout", "no owner step": "pr.f.n.noown", "another owner": "pr.f.n.other", "owner refused": "pr.f.n.refused",
           "owner unanswered": "pr.f.n.unanswered", "history": "pr.f.n.history", "owner file": "pr.f.n.ownerfile", "a word unknown": "pr.f.other"}


def pu3():
    """each why of 10c 5.3 and 95.4 on the home's side and the new side shows its key's words in its region (alert, a
    cancel status), the home's button 'Get a new code' after a failure that killed the code ('Get a code' after a
    cancel), the new side's form with the field empty and focused; an unknown why: pr.f.other, its word alone in the
    console"""
    bad, n = [], 0
    for side, whys, keys in (("home", HOME_WHYS, HOME_KEY), ("new", NEW_WHYS, NEW_KEY)):
        w = Win("home" if side == "home" else "none")
        try:
            p = w.p
            for why in whys:
                if side == "home":
                    script(w.e, {"show": {"answer": "code %s life 300" % CODE, "events": [[0.1, {"state": "showing", "tries_left": 5}], [0.8, {"state": "failed", "why": why}]]}})
                    waitj(p, "!!document.querySelector('#set-pair [data-pr=new]')", 3000)
                    p.evaluate("document.querySelector('#set-pair [data-pr=new]').click()")
                    started = waitj(p, "!!document.querySelector('#set-pair .dn-code')", 3000)   # the new code first: a line of the same words may still be there
                else:
                    script(w.e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.8, {"state": "failed", "why": why}]]}})
                    if w.q("#pr-code", "tagName") is None:
                        p.evaluate("document.querySelector('#set-pair [data-pr=have]').click()")
                        waitj(p, "!!document.getElementById('pr-code')", 2000)
                    p.evaluate("document.getElementById('pr-code').focus()")
                    p.keyboard.type(CODE)
                    p.keyboard.press("Enter")
                    started = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {w.w('pr.look')!r}", 3000)
                if not started:
                    bad.append(f"{side} '{why}': the pairing never started")
                text = w.w(keys[why])
                shown = waitj(p, f"(document.querySelector('#set-pair .pr-line') || {{}}).textContent === {text!r}", 5000)
                role = w.q("#set-pair .pr-line", "outerHTML") or ""
                role_ok = ('role="status"' in role) if why == "cancelled" else ('role="alert"' in role)
                if side == "home":
                    b = w.q("#set-pair [data-pr=new]") or ""
                    extra = b == w.w("pr.getcode" if why == "cancelled" else "pr.newcode") and w.focus() == "row"
                else:
                    extra = w.q("#pr-code", "value") == "" and w.focus() == "field"
                n += 1
                if not (shown and role_ok and extra):
                    bad.append(f"{side} '{why}': words {shown}, region {role_ok}, after {extra}")
            warned = [t for k, t in w.console if "a why this page does not know" in t]
            if warned != ["device.pair: a why this page does not know: a word unknown"]:
                bad.append(f"{side}: the console said {warned}")
            ch = w.chan()   # round P91 (E.20 (e)): one page.unknown_why of this side in the engine's queue, the word nowhere there
            try:
                def mine():
                    q = ch.call("reports.get")["r"]["queued"]
                    return q if [r for r in q if r.get("kind") == "page.unknown_why"] else None
                q = wait_for(mine, 5) or ch.call("reports.get")["r"]["queued"]
            finally:
                ch.close()
            got = [(r["kind"], r["part"], r["code"], r["n"]) for r in q if r.get("kind") == "page.unknown_why"]
            if got != [("page.unknown_why", "pair", side, 1)] or "a word unknown" in json.dumps(q):
                bad.append(f"{side}: the engine's queue held {got}")
            leaked = [t for k, t in w.console if CODE in t or GROUPED in t or NAME in t]
            if leaked:
                bad.append(f"{side}: the code or the name in the console")
        finally:
            w.close()
    report("PU3", not bad and n == len(HOME_WHYS) + len(NEW_WHYS), f"{n} whys on their sides, each its words, region and control" + ("" if not bad else ": " + "; ".join(bad)))


# ---- PU4: the card's three forms and the command menu's rows
def rows(w):
    w.p.evaluate("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'k', code: 'KeyK', ctrlKey: true, bubbles: true, cancelable: true}))")
    waitj(w.p, "!document.getElementById('cm-veil').hidden", 2000)
    r = w.p.evaluate("[...document.querySelectorAll('#cm-list h4, #cm-list .cm-row')].map(e => e.tagName === 'H4' ? '# ' + e.textContent : (e.querySelector('dn-icon') || {getAttribute: () => ''}).getAttribute('name') + ':' + e.querySelector('b').textContent)")
    return r


def pu4():
    """home: the card A and the row 'Add a computer' (computer icon, last under Do) that opens Settings at the card and
    presses nothing; none: the card B and 'Join your computers'; joined: G6 (no row, no button) and neither row"""
    out = []
    for who, card_key, row_key in (("home", "pr.lead.home", "pr.add"), ("none", "pr.lead.new", "pr.join"), ("joined", "pr.lead.joined", None)):
        w = Win(who)
        try:
            p = w.p
            text = w.card()
            form_ok = w.w(card_key) in text and w.w("pr.t") == w.q("#set-pair h3")
            if who == "joined":
                form_ok = form_ok and w.w("pr.joined.s") in text and w.q("#set-pair button", "tagName") is None
            order = p.evaluate("[...document.querySelectorAll('#place-computers .m-cards > section')].filter(s => !s.hidden).map(s => s.id || '?')")
            # since P134 (132.3): under the list of the owner's computers; alone on a computer that has no owner yet
            after_id = order == (["set-pair"] if who == "none" else ["dv-top", "dv-list", "set-pair"])
            p.evaluate("DNMain.go('talk')")
            r = rows(w)
            do = r[r.index("# " + w.w("cm.do")) + 1:r.index("# " + w.w("cm.go"))]
            want_row = ("computer:" + w.w(row_key)) if row_key else None
            row_ok = (do[-1] == want_row) if row_key else not any(x in ("computer:" + w.w("pr.add"), "computer:" + w.w("pr.join")) for x in r)   # the place's own row (132.3) has the icon too
            ran = True
            if row_key:
                p.keyboard.type(w.w(row_key)[:6])
                p.keyboard.press("Enter")
                ran = waitj(p, "!document.getElementById('place-computers').hidden && document.getElementById('cm-veil').hidden", 3000)
                time.sleep(0.8)
                st = w.chan().call("device.pair.get")["r"]
                seen = p.evaluate("(() => { const r = document.getElementById('set-pair').getBoundingClientRect(), m = document.getElementById('main').getBoundingClientRect(); return r.top < m.bottom && r.bottom > m.top; })()")
                ran = ran and st.get("state") == "idle" and seen and w.q("#pr-code", "tagName") is None
            else:
                p.keyboard.press("Escape")
            out.append((who, form_ok and after_id and row_ok and ran, f"{who}: the card's form {form_ok}, under the computers' list {after_id} ({order}); under Do {do[-1:] if do else do}; the row opens Settings at the card, nothing pressed {ran}"))
        finally:
            w.close()
    bad = [d for _, ok, d in out if not ok]
    report("PU4", not bad, "; ".join(f"{n} {'ok' if ok else 'NO'}" for n, ok, _ in out) + ("" if not bad else " | " + " | ".join(bad)))


# ---- PU5: the code and the name never written anywhere but the screen
def pu5():
    """PU-I2 searched whole after a home's flow (code shown, the question named) and a new side's (a code typed and
    joined): the console, localStorage, sessionStorage, the title, every message the page sent the frame but the one
    enter, the frame's log, the engine's log"""
    bad = []
    forms = (CODE, GROUPED, "428-913-705", NAME)
    for who in ("home", "none"):
        w = Win(who)
        try:
            p = w.p
            p.evaluate("""(() => { window.__sent = []; const wv = chrome.webview, o = wv.postMessage.bind(wv);
              try { wv.postMessage = m => { window.__sent.push(JSON.stringify(m)); return o(m); }; } catch (x) { window.__sent = null; } })()""")
            if who == "home":
                flow = json.loads(json.dumps(HOME_FLOW))
                flow["show"]["events"] = [[0.1, {"state": "showing", "tries_left": 5}], [1.5, {"state": "confirm", "tries_left": 5}]]
                script(w.e, flow)
                p.evaluate("document.querySelector('#set-pair [data-pr=new]').click()")
                waitj(p, f"(document.querySelector('#set-pair .dn-code') || {{}}).textContent === {GROUPED!r}", 5000)
                p.evaluate("DNMain.go('talk')"); time.sleep(0.3)
                p.evaluate("DNMain.go('computers')")
                again = waitj(p, f"(document.querySelector('#set-pair .dn-code') || {{}}).textContent === {GROUPED!r}", 4000)
                if not again:
                    bad.append("home: the code not drawn again after Settings was left and opened")
                waitj(p, "!document.getElementById('pr-veil').hidden", 5000)
                p.evaluate("document.querySelector('#pr-veil [data-pr=yes]').click()")
                waitj(p, "document.querySelector('#set-pair [data-pr=ok-home]')", 6000)
            else:
                script(w.e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.4, {"state": "found"}], [0.4, {"state": "pairing"}],
                                                                  [0.4, {"state": "done", "_write": [os.path.join(w.e.data, "keys", "device.key.owner"), owner_text()]}]]},
                             "history": {"answer": "history none", "events": []}})
                p.evaluate("document.querySelector('#set-pair [data-pr=have]').click()")
                waitj(p, "!!document.getElementById('pr-code')", 2000)
                p.evaluate("document.getElementById('pr-code').focus()")
                p.keyboard.type("428-913 705")
                p.keyboard.press("Enter")
                waitj(p, "document.querySelector('#set-pair [data-pr=ok-new]')", 6000)
            store = p.evaluate("JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage), document.title, location.href])")
            sent = p.evaluate("window.__sent")
            enter = [s for s in (sent or []) if '"device.pair.enter"' in s]
            others = [s for s in (sent or []) if '"device.pair.enter"' not in s]
            texts = {"the console": "\n".join(t for _, t in w.console), "storage, title, address": store, "other messages to the frame": "\n".join(others),
                     "the frame's log": w.s.log(), "the engine's log": w.e.log()}
            for where, text in texts.items():
                found = [f for f in forms if f in text]
                if found:
                    bad.append(f"{who}: {'the code' if found[0] != NAME else 'the name'} in {where}")
            if sent is None:
                bad.append(f"{who}: the messages to the frame could not be watched")
            elif who == "none" and not (len(enter) == 1 and json.loads(enter[0]).get("a") == {"code": CODE}):
                bad.append(f"{who}: the enter sent {len(enter)} times or not as nine digits alone")
            elif who == "home" and enter:
                bad.append("home: an enter was sent")
        finally:
            w.close()
    report("PU5", not bad, "the code and the name only on the screen: not in the console, storage, the title, the address, any other message to the frame, the frame's or the engine's log; "
           "the one enter carried the nine digits alone" + ("" if not bad else " | " + "; ".join(bad)))


# ---- PU6: the words; right to left
def doc_words():
    """10c section 5's 71 keys, program-spec 95.4's 12 and 96.8's 11, as the documents write them"""
    def rows_of(path, start, end):
        on, out = False, []
        for ln in open(os.path.join(ROOT, path), encoding="utf-8").read().splitlines():
            if re.match(start, ln):
                on = True
                continue
            if on and re.match(end, ln):
                break
            if on and ln.startswith("|"):
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                for i, c in enumerate(cells):
                    m = re.fullmatch(r"`((?:pr|c)\.[a-z0-9.]+)`", c)
                    if m and i + 2 < len(cells) and cells[i + 1] and cells[i + 2]:
                        out.append((m.group(1), cells[-2], cells[-1]))
                        break
        return out
    a = rows_of("docs/plans/10c-pair-screens.md", r"^## 5\b", r"^## 6\b")
    b = rows_of("docs/program-spec.md", r"^### 95\.4", r"^### 95\.5")
    c = rows_of("docs/program-spec.md", r"^### 96\.8", r"^### 96\.9")
    return a, b, c


def pu6():
    """all 94 keys in words.js in both languages exactly as 10c 5, 95.4 and 96.8 write them; in Arabic the card right to left
    with the code, the time and the system left to right and isolated, the name in its own bdi"""
    a, b, c = doc_words()
    w = Win("home")
    try:
        p = w.p
        page = p.evaluate("DN_WORDS")
        keys = dict((k, (e, r)) for k, e, r in a + b + c)
        miss = [k for k in keys if k not in page]
        diff = [k for k in keys if k in page and tuple(page[k]) != keys[k]]
        words_ok = len(a) == 71 and len(b) == 12 and len(c) == 11 and len(keys) == 94 and not miss and not diff
        p.evaluate("document.querySelector('#lang [data-v=ar]').click()")
        waitj(p, "document.documentElement.dir === 'rtl'", 3000)
        flow = json.loads(json.dumps(HOME_FLOW))
        flow["show"]["events"] = [[0.1, {"state": "showing", "tries_left": 5}], [2.0, {"state": "confirm", "tries_left": 5}]]
        script(w.e, flow)
        p.evaluate("document.querySelector('#set-pair [data-pr=new]').click()")
        waitj(p, f"(document.querySelector('#set-pair .dn-code') || {{}}).textContent === {GROUPED!r}", 5000)
        a1 = p.evaluate("""(() => { const c = document.querySelector('#set-pair .dn-code'), t = document.querySelector('#set-pair [data-time]'), card = document.getElementById('set-pair');
          return [getComputedStyle(card).direction, c.getAttribute('dir'), getComputedStyle(c).direction, t.getAttribute('dir'), getComputedStyle(t).direction, t.tagName,
                  document.querySelector('#set-pair h3').textContent]; })()""")
        waitj(p, "!document.getElementById('pr-veil').hidden", 5000)
        a2 = p.evaluate("""(() => { const q = document.querySelector('#pr-veil h2'), bs = q.querySelectorAll('bdi');
          return [getComputedStyle(q).direction, bs.length, bs[0].className, bs[0].textContent, bs[1].getAttribute('dir'), getComputedStyle(bs[1]).direction, bs[1].textContent, getComputedStyle(bs[0]).fontFamily]; })()""")
        want_q = w.w("pr.cf.t", True).replace("{name}", NAME).replace("{system}", SYSTEM)
        q_ok = w.q("#pr-veil h2") == want_q
        rtl_ok = a1 == ["rtl", "ltr", "ltr", "ltr", "ltr", "BDI", w.w("pr.t", True)] and a2[:7] == ["rtl", 2, "pr-name", NAME, "ltr", "ltr", SYSTEM] and a2[7].startswith('"Open Sans", Cairo') and q_ok
        report("PU6", words_ok and rtl_ok, f"10c's {len(a)} keys, 95.4's {len(b)} and 96.8's {len(c)}: {len(keys)} keys, missing {miss}, different {diff}; Arabic: the card {a1[0]}, the code {a1[1:3]}, "
               f"the time {a1[3:5]} in a {a1[5]}; the question {a2[0]} with the name in bdi.{a2[2]} ({a2[7][:24]}...) and the system {a2[4:6]}; the question's words as written {q_ok}")
    finally:
        w.close()


# ---- PU7: the first run's step
def pu7():
    """a new computer's first run: "No, add it to my others" on with c.nos; Continue opens the step titled 'Join your
    computers' at the form, the field focused; Back returns with 'No' focused; a code joined: looking, found, pairing,
    done with Continue and the second of the five links drawn; Continue goes on to the measures (state.get's step past the
    identity and the words: measure, or ready once the page has measured)"""
    w = Win("none", first=True)
    try:
        p, out = w.p, []
        p.evaluate("document.getElementById('agree').click()")
        idn = waitj(p, "!document.getElementById('s-identity').hidden", 5000)
        no = p.evaluate("(() => { const b = document.querySelector('#s-identity .r-opt[data-v=no]'); return [b.disabled, b.getAttribute('aria-disabled'), b.querySelector('small').textContent]; })()")
        out.append(("No on", idn and no == [False, None, w.wp("c.nos")], f"the option {no[:2]}, its line c.nos {no[2] == w.wp('c.nos')}"))
        p.evaluate("document.querySelector('#s-identity .r-opt[data-v=no]').click()")
        p.evaluate("document.getElementById('identity-go').click()")
        step = waitj(p, "!document.getElementById('s-join').hidden && document.activeElement && document.activeElement.id === 'pr-code'", 3000)
        h1 = w.q("#s-join h1")
        btns = p.evaluate("[...document.querySelectorAll('#s-join .dn-actions button')].map(b => b.textContent + (b.classList.contains('dn-small') ? ' small' : ''))")
        out.append(("B2 step", step and h1 == w.w("pr.join") and btns == [w.w("pr.join.go"), w.w("pr.back")], f"the step '{h1}', the field focused {step}, buttons {btns}"))
        p.evaluate("document.querySelector('#s-join [data-pr=back]').click()")
        back = waitj(p, "!document.getElementById('s-identity').hidden && document.activeElement === document.querySelector('#s-identity .r-opt[data-v=no]')", 2000)
        out.append(("Back", back, "Back: the question again, 'No' focused"))
        c = w.chan()
        up = bool(wait_for(lambda: node_state(c) == "up", 20))   # the node starts once the terms are agreed
        c.close()
        out.append(("node up", up, "the fake node up after the agreement"))
        script(w.e,{"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [1.2, {"state": "found"}], [1.2, {"state": "pairing"}],
                                                          [1.2, {"state": "done", "_write": [os.path.join(w.e.data, "keys", "device.key.owner"), owner_text()]}]]},
                     "history": {"answer": "history none", "events": []}})
        p.evaluate("document.getElementById('identity-go').click()")
        waitj(p, "document.activeElement && document.activeElement.id === 'pr-code'", 3000)
        p.keyboard.type(CODE)
        p.evaluate("document.querySelector('#s-join [data-pr=join]').click()")
        seen = []
        for k in ("pr.look", "pr.found", "pr.pair.n", "pr.done.n"):
            if waitj(p, f"(document.querySelector('#s-join .pr-say') || {{}}).textContent === {w.w(k)!r}", 5000):
                seen.append(k)
        links = p.evaluate("[...document.querySelectorAll('#steps .dn-lk')].map(x => x.style.opacity)")
        go = w.q("#s-join [data-pr=go]")
        out.append(("B5", seen == ["pr.look", "pr.found", "pr.pair.n", "pr.done.n"] and go == w.wp("c.go") and links[:2] == ["1", "1"] and links[2:] == ["0.18"] * 3,
                    f"states {seen}; Continue {go == w.wp('c.go')}; the links {links}"))
        p.evaluate("(() => { const b = document.querySelector('#s-join [data-pr=go]'); if (b) b.click(); })()")
        meas = waitj(p, "!document.getElementById('s-measure').hidden", 5000)
        c = w.chan()
        fr = c.call("state.get")["r"]["first_run"]
        idn2 = c.call("id.get")["r"]["owner"]["state"]
        c.close()
        out.append(("measure", meas and fr.get("step") in ("measure", "ready") and idn2 == "joined",   # the page measures at once: ready may come first
                    f"Continue went to the measures {meas}; the engine: step {fr.get('step')} (past the identity and the words), owner {idn2}"))
        bad = [f"{n}: {d}" for n, ok, d in out if not ok]
        report("PU7", not bad, "; ".join(f"{n} {'ok' if ok else 'NO'}" for n, ok, _ in out) + ("" if not bad else " | " + " | ".join(bad)))
    finally:
        w.close()


# ---- PU8: "Join my other computers instead" (program-spec 96.10)
def project_only(c):
    c.call("project.new", {"name": "Lantern", "instructions": "One line."})


def other_device(e):
    """a home that has added a computer: its node's D\\owner\\devices names another device key (96.1: not offered)"""
    mistaken(e)
    d = os.path.join(e.data, "D", "owner")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "devices"), "w", encoding="ascii", newline="\n") as f:
        f.write(ed_pub(N_SEED).hex() + "\n" + ed_pub(H_SEED).hex() + "\n")


def id_get(w):
    c = w.chan()
    try:
        return c.call("id.get").get("r") or {}
    finally:
        c.close()


def instead_link(w):
    """the line and the text button under row A, or None"""
    return w.p.evaluate("(() => { const b = document.querySelector('#set-pair [data-pr=instead]'); return b ? [b.closest('.pr-instead').querySelector('small').textContent, b.textContent] : null; })()")


def open_ibox(w):
    w.p.evaluate("document.querySelector('#set-pair [data-pr=instead]').click()")
    return waitj(w.p, "!document.getElementById('pr-veil').hidden && !!document.querySelector('#pr-veil [data-f=ibox]')", 5000)


def ibox_of(w):
    return w.p.evaluate("""(() => { const v = document.getElementById('pr-veil'), d = v.querySelector('[role=dialog]');
      if (v.hidden || !d) return null;
      return {t: (d.querySelector('h2') || {}).textContent, s: [...d.querySelectorAll('p.dn-lead')].map(p => p.textContent),
              b: [...d.querySelectorAll('.dn-actions button')].map(b => b.textContent), modal: d.getAttribute('aria-modal'),
              lab: d.getAttribute('aria-labelledby'), desc: d.getAttribute('aria-describedby')}; })()""")


def go_b1(w):
    """the box I opened and pr.instead.go pressed: B1 on the home, the field focused"""
    opened = open_ibox(w)
    w.p.evaluate("document.querySelector('#pr-veil [data-pr=instead-go]').click()")
    return opened and waitj(w.p, "document.getElementById('pr-veil').hidden && !!document.querySelector('#set-pair #pr-code')", 3000)


def join_code(w):
    field(w, keys=CODE)
    w.p.evaluate("document.querySelector('#set-pair [data-pr=join]').click()")


def card_has(w, *keys, n=None, ms=20000):
    """the card holds each key's words ({n} filled)"""
    ws = [w.w(k).replace("{n}", str(n)) for k in keys]
    return waitj(w.p, f"(() => {{ const t = document.querySelector('#set-pair .pr-in').textContent; return {json.dumps(ws)}.every(x => t.includes(x)); }})()", ms)


def talk_says(w, text, ms=6000):
    """the conversations' place, its empty view's first line"""
    w.p.evaluate("DNMain.go('talk')")
    ok = waitj(w.p, f"(document.querySelector('#place-talk .t-why') || {{}}).textContent === {text!r}", ms)
    whole = w.p.evaluate("document.getElementById('place-talk').textContent")
    w.settings()
    return ok, whole


def pu8():
    """96.10: on a home that pressed "Yes, it's my first" by mistake, with two conversations and a project and its words
    checked: the line and "Join my other computers instead" under row A (instead true); the box I with s1, s2, s3, a
    modal dialog, no button focused, Tab kept inside, Escape closing it with nothing changed; pr.instead.go: B1 with
    pr.instead.b1 under the field, its Cancel back to A; a join instead the other side refused: B2's looking from leaving,
    then the why's words and pr.instead.kept, the keys byte for byte, the node with --owner-key; a join whose history key
    did not come (kept false): pr.f.n.history, no cancel, the conversations' place saying pr.moving, and the same after the
window is loaded again (id.get's moving.needs_key, P86b); a plain enter then:
    B5, and with the disk refusing the move, G6 with pr.moving and pr.f.n.disk (the conversations' place too). A join that
    ends: B5, then G6 with no link, the conversations listed again. s2 and s3 by their rules (a project only and the words
    only shown: both; nothing and the words skipped: s1 alone); no link on a home that added a computer"""
    out = []
    w = Win("home", pre=mistaken, setup=some_history)
    try:
        p = w.p
        keys0 = key_bytes(w.e)
        lk = instead_link(w)
        inst0 = id_get(w).get("instead")
        out.append(("link", w.node_ok and lk == [w.w("pr.instead.q"), w.w("pr.instead")] and inst0 is True, f"under row A {lk is not None}, its words {lk == [w.w('pr.instead.q'), w.w('pr.instead')]}; id.get's instead {inst0}"))
        opened = open_ibox(w)
        b, f0 = ibox_of(w), w.focus()
        p.keyboard.press("Tab"); f1 = w.focus()
        p.keyboard.press("Tab"); f2 = w.focus()
        p.keyboard.press("Tab"); f3 = w.focus()
        want_s = [w.w("pr.instead.s1"), w.w("pr.instead.s2"), w.w("pr.instead.s3")]
        out.append(("box", opened and b and b["t"] == w.w("pr.instead.t") and b["s"] == want_s and b["b"] == [w.w("pr.instead.go"), w.w("se.ncancel")] and b["modal"] == "true"
                    and b["lab"] == "pr-it" and b["desc"] == "pr-is0 pr-is1 pr-is2" and f0 == "ibox" and (f1, f2, f3) == ("instead-go", "instead-no", "instead-go"),
                    f"the box: its title {b and b['t'] == w.w('pr.instead.t')}, s1 s2 s3 {b and b['s'] == want_s}, buttons {b and b['b']}, modal {b and b['modal']}, "
                    f"described by {b and b['desc']}; the focus on its title ({f0}); Tab {f1}, {f2}, {f3}"))
        p.keyboard.press("Escape")
        shut = waitj(p, "document.getElementById('pr-veil').hidden", 2000)
        fe, idr = w.focus(), id_get(w)
        out.append(("box Escape", shut and fe == "instead" and (idr.get("owner") or {}).get("state") == "home" and key_bytes(w.e) == keys0,
                    f"closed {shut}, the focus on the link ({fe}); still {(idr.get('owner') or {}).get('state')}, the keys the same {key_bytes(w.e) == keys0}"))
        b1 = go_b1(w)
        fb = w.focus()
        under = p.evaluate("""(() => { const f = document.querySelector('#set-pair .pr-field'), b = document.getElementById('pr-ib1');
          return !!(f && b && b.getBoundingClientRect().top >= f.getBoundingClientRect().bottom - 1 && b.textContent); })()""")
        btns = p.evaluate("[...document.querySelectorAll('#set-pair .dn-actions button')].map(b => b.textContent)")
        idr = id_get(w)
        out.append(("B1", b1 and fb == "field" and w.q("#pr-ib1") == w.w("pr.instead.b1") and under and btns == [w.w("pr.join.go"), w.w("se.ncancel")]
                    and (idr.get("owner") or {}).get("state") == "home" and key_bytes(w.e) == keys0,
                    f"B1 {b1}, the field focused ({fb}), pr.instead.b1 under it {under}, buttons {btns}; nothing changed yet {key_bytes(w.e) == keys0}"))
        p.evaluate("document.querySelector('#set-pair [data-pr=formcancel]').click()")
        back = waitj(p, "!!document.querySelector('#set-pair [data-pr=instead]') && document.activeElement && document.activeElement.getAttribute('data-f') === 'instead'", 3000)
        out.append(("B1 Cancel", back, f"Cancel: A again with the link, the focus on it {back}"))

        # a join instead the other side refused: leaving shown as looking; every file given back (kept)
        script(w.e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.8, {"state": "failed", "why": "not approved"}]]},
                     "history": {"answer": "err no history here", "events": []}})
        go_b1(w)
        c = w.chan()
        c.call("device.pair.get")
        join_code(w)
        look = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {w.w('pr.look')!r}", 3000)
        st_look = (c.call("device.pair.get").get("r") or {}).get("state")
        line = w.w("pr.f.n.notapproved") + " " + w.w("pr.instead.kept")
        kept = waitj(p, f"(document.querySelector('#set-pair .pr-line') || {{}}).textContent === {line!r}", 30000)
        fk = w.focus()
        until(c, lambda ev: any(x.get("state") == "failed" for x in ev), 10)
        states = dedup([x.get("state") for x in pev(c)])
        fail = next((x for x in pev(c) if x.get("state") == "failed"), {})
        home = bool(wait_for(lambda: owner_argv(w.e) and node_state(c) == "up" and id_get(w).get("instead") is True, 20))
        out.append(("kept", look and st_look in ("leaving", "looking") and states[:2] == ["leaving", "looking"] and kept and fail.get("kept") is True and fk == "field"
                    and w.q("#pr-ib1") == w.w("pr.instead.b1") and home and key_bytes(w.e) == keys0,
                    f"B2's looking at once {look} (the engine at {st_look}; its states {states}); then the why's words and pr.instead.kept {kept} (kept {fail.get('kept')}), "
                    f"the field focused ({fk}) with pr.instead.b1; home again with --owner-key {home}; the keys byte for byte {key_bytes(w.e) == keys0}"))

        # the node done, the history key not come: kept false; the move waits (96.4's last case)
        script(w.e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.2, {"state": "found"}], [0.2, {"state": "pairing"}],
                                                          [0.2, {"state": "done", "_write": [os.path.join(w.e.data, "keys", "device.key.owner"), owner_text()]}]]},
                     "history": {"answer": "err no history here", "events": []}})
        join_code(w)
        hist = waitj(p, f"(document.querySelector('#set-pair .pr-line') || {{}}).textContent === {w.w('pr.f.n.history')!r}", 30000)
        until(c, lambda ev: any(x.get("state") == "failed" and x.get("why") == "history" for x in ev), 10)
        fail = next((x for x in pev(c) if x.get("state") == "failed" and x.get("why") == "history"), {})
        form = p.evaluate("[!!document.querySelector('#set-pair #pr-code'), !!document.getElementById('pr-ib1'), [...document.querySelectorAll('#set-pair .dn-actions button')].map(b => b.textContent)]")
        idr = id_get(w)
        mv = idr.get("moving") or {}
        tk, _ = talk_says(w, w.w("pr.moving").replace("{n}", str(mv.get("left"))))
        out.append(("history", hist and fail.get("kept") is False and form == [True, False, [w.w("pr.join.go")]] and (idr.get("owner") or {}).get("state") == "joined"
                    and mv.get("left") == 3 and mv.get("needs_key") is True and tk,
                    f"pr.f.n.history {hist} (kept {fail.get('kept')}), the field {form[0]}, no b1 {not form[1]}, buttons {form[2]}; id.get {(idr.get('owner') or {}).get('state')} "
                    f"moving {idr.get('moving')}; the conversations' place says pr.moving {tk}"))

        # the window loaded again (as after a restart): the way on comes from id.get's moving.needs_key alone (P86b)
        # (P104: the old page is still there for a moment after reload() returns, on the Mac's hook: a mark on it, and the
        # wait is for a page without the mark)
        p.evaluate("window.__dnOld = true; location.reload()")
        up2 = waitj(p, "!window.__dnOld && !!window.DNE && DNE.state === 'up' && !!window.DNMain", 15000) and w.settings()
        hist2 = waitj(p, f"(document.querySelector('#set-pair .pr-line') || {{}}).textContent === {w.w('pr.f.n.history')!r}", 15000)
        form2 = p.evaluate("[!!document.querySelector('#set-pair #pr-code'), [...document.querySelectorAll('#set-pair .dn-actions button')].map(b => b.textContent)]")
        out.append(("reload", up2 and hist2 and form2 == [True, [w.w("pr.join.go")]],
                    f"loaded again {up2}: pr.f.n.history {hist2}, the field {form2[0]}, buttons {form2[1]}"))

        # a plain enter gives the key; the disk refuses the move (a folder where its file goes): G6 with pr.moving and the disk
        os.makedirs(os.path.join(w.e.data, "history", "projects.dnh.new"))
        h, k, _ = joined_ok(w.e)
        script(w.e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.2, {"state": "found"}], [0.2, {"state": "pairing"}], [0.2, {"state": "done"}]]},
                     "history": {"answer": h, "events": []}, "key": {"answer": k, "events": []}})
        wait_for(lambda: node_state(c) == "up", 20)
        join_code(w)
        b5 = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {w.w('pr.done.n')!r}", 30000)
        p.evaluate("(document.querySelector('#set-pair [data-pr=ok-new]') || {click() {}}).click()")
        g6 = card_has(w, "pr.lead.joined", "pr.moving", "pr.f.n.disk", "pr.joined.s", n=3)
        disk = id_get(w).get("moving")
        tk, whole = talk_says(w, w.w("pr.moving").replace("{n}", "3"))
        out.append(("disk", b5 and g6 and (disk or {}).get("disk") is True and "needs_key" not in (disk or {}) and tk and w.w("pr.f.n.disk") in whole,
                    f"a plain enter: B5 {b5}; then G6 with pr.moving (3) and pr.f.n.disk {g6} (id.get moving {disk}); the conversations' place the same {tk and w.w('pr.f.n.disk') in whole}"))
        c.close()
    finally:
        w.close()

    # a join instead that ends: B5, then G6 with no link; the conversations listed again
    w = Win("home", pre=mistaken, setup=some_history)
    try:
        p = w.p
        h, k, o = joined_ok(w.e)
        script(w.e, {"enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}], [0.2, {"state": "found"}], [0.2, {"state": "pairing"}],
                                                          [0.2, {"state": "done", "_write": [os.path.join(w.e.data, "keys", "device.key.owner"), o]}]]},
                     "history": {"answer": h, "events": []}, "key": {"answer": k, "events": []}})
        go_b1(w)
        c = w.chan()
        c.call("device.pair.get")
        join_code(w)
        b5 = waitj(p, f"(document.querySelector('#set-pair .pr-say') || {{}}).textContent === {w.w('pr.done.n')!r}", 30000)
        until(c, lambda ev: any(x.get("state") == "done" for x in ev), 10)
        done = next((x for x in pev(c) if x.get("state") == "done"), {})
        fo = w.focus()
        p.keyboard.press("Enter")
        g6 = card_has(w, "pr.lead.joined", "pr.joined.s")
        no_link = instead_link(w) is None and w.w("pr.moving").split("…")[0] not in w.card()
        idr = id_get(w)
        rows_back = waitj(p, "(() => { const t = document.querySelector('.m-rows').textContent; return t.includes('First by mistake') && t.includes('Second, renamed'); })()", 8000)
        out.append(("done", w.node_ok and b5 and done.get("moved") == 3 and fo == "ok" and g6 and no_link and (idr.get("owner") or {}).get("state") == "joined" and "moving" not in idr and rows_back,
                    f"B5 {b5} (moved {done.get('moved')}), Done focused ({fo}); G6 {g6} with no link and no move {no_link}; id.get {(idr.get('owner') or {}).get('state')}; "
                    f"the conversations listed again {rows_back}"))
        c.close()
    finally:
        w.close()

    # s2 and s3 by their rules; no link on a home that has added a computer
    for tag, kw, want in (("a project only, the words only shown", {"rec": "show", "setup": project_only}, ["pr.instead.s1", "pr.instead.s2", "pr.instead.s3"]),
                          ("nothing held, the words skipped", {"rec": "skip"}, ["pr.instead.s1"])):
        w = Win("home", pre=mistaken, **kw)
        try:
            rec = (id_get(w).get("owner") or {}).get("recovery")
            opened = open_ibox(w)
            b = ibox_of(w) or {}
            ws = [w.w(x) for x in want]
            out.append((tag, w.node_ok and opened and b.get("s") == ws and b.get("desc") == " ".join(f"pr-is{i}" for i in range(len(want))),
                        f"{tag} (recovery {rec}): the box's lines {[x.split('.')[-1] for x in want] if b.get('s') == ws else b.get('s')}"))
        finally:
            w.close()
    w = Win("home", pre=other_device)
    try:
        inst = id_get(w).get("instead")
        a0 = w.card()
        out.append(("has computers", w.node_ok and inst is False and instead_link(w) is None and w.w("pr.add") in a0 and w.w("pr.instead.q") not in a0,
                    f"a home that added a computer: instead {inst}, the link drawn {instead_link(w) is not None}, row A {w.w('pr.add') in a0}"))
    finally:
        w.close()
    bad = [f"{n}: {d}" for n, ok, d in out if not ok]
    report("PU8", not bad, "; ".join(f"{n} {'ok' if ok else 'NO'}" for n, ok, _ in out) + ("" if not bad else " | " + " | ".join(bad)))


TESTS = {"PU1": pu1, "PU2": pu2, "PU3": pu3, "PU4": pu4, "PU5": pu5, "PU6": pu6, "PU7": pu7, "PU8": pu8}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
