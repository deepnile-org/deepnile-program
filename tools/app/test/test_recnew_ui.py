#!/usr/bin/env python3
"""New recovery words with other computers, in the window (docs/program-spec.md 135.2 and 135.3): MW39-MW41, in the
Windows frame through its test port, on the real engine with fake_node.py's `dir owner recnew|recno|recstat` lines
(MARKDIR/recnew.json), as test_recnew does. Every key and word is the suite's own.

    python tools/app/test/test_recnew_ui.py [MW39 ...]

DN_ENGINE (default dn-engine-p137.exe) and DN_SHELL (default dn-shell-p132.exe) choose the programs.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
os.environ.setdefault("DN_ENGINE", os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p137.exe"))
os.environ.setdefault("DN_SHELL", os.path.join(ROOT, "tools", "app", "shell", "win", "out", "dn-shell-p132.exe"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
from engtest import report, run, wait_for  # noqa: E402
import test_devices as TD  # noqa: E402
from test_devices import LAP, NEWK, SELF, dev, taken  # noqa: E402
from test_pair import home_keys, new_keys  # noqa: E402
from test_pair_ui import Win, waitj  # noqa: E402
from test_recnew import rec_hex, rread, rscript  # noqa: E402

SHOTS = os.path.join(ROOT, "results", "p137", "shots")
NOTE = """() => { const n = document.getElementById('recnote'); return { hidden: n.hidden, t: document.getElementById('recnote-t').textContent,
  p: document.getElementById('recnote-p').hidden ? '' : document.getElementById('recnote-p').textContent, stop: !document.getElementById('recnote-stop').hidden,
  live: document.getElementById('recnote-live').textContent }; }"""
CARD = """() => { const c = document.getElementById('set-id'); return { hidden: !c || c.hidden, wait: (c.querySelector('#w-wait p') || {}).textContent || '',
  stop: !!c.querySelector('#w-stop'), fresh: !!c.querySelector('#w-new'), ok: (c.querySelector('.m-okline') || {}).textContent || '',
  bad: (c.querySelector('.m-bad') || {}).textContent || '', warn: (c.querySelector('.dn-warn p') || {}).textContent || '',
  go: (c.querySelector('#w-lostgo') || {}).textContent || '' }; }"""


def shot(w, name):
    os.makedirs(SHOTS, exist_ok=True)
    w.p.screenshot(path=os.path.join(SHOTS, name + ".png"))


def home_win(others, answer):
    def pre(e):
        home_keys(e)
        if others:
            d = os.path.join(e.data, "D", "owner")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "devices"), "w", encoding="ascii") as f:
                f.write(SELF + "\n" + LAP + "\n")
        TD.script(e, lines=[dev(SELF, "This PC", "Windows 11", home=1, self_=1, up_=1, seen=0)] + ([dev(LAP, "Laptop", "Ubuntu 24.04", up_=1, seen=0)] if others else []))
    w = Win("home", pre=pre)
    if answer is not None:
        rscript(w.e, recnew=answer, state="none", ownrec=rec_hex(w.e))
    return w


def to_id(w):
    w.p.evaluate("DNMain.go('settings')")
    return bool(waitj(w.p, "!document.getElementById('place-settings').hidden && !!document.getElementById('set-id') && !document.getElementById('set-id').hidden && !!document.getElementById('w-new')", 8000))


def lost_through_page(w):
    """New words, "I don't have them", the step's button; the 24 words shown, written, the two asked typed. The step's own texts"""
    p = w.p
    p.evaluate("document.getElementById('w-new').click()")
    waitj(p, "!!document.getElementById('w-lost')", 3000)
    p.evaluate("document.getElementById('w-lost').click()")
    waitj(p, "!!document.getElementById('w-lostgo')", 3000)
    step = p.evaluate(CARD)
    p.evaluate("document.getElementById('w-lostgo').click()")
    if not waitj(p, "document.querySelectorAll('#w-list li').length === 24", 6000):
        return step, []
    nw = p.evaluate("[...document.querySelectorAll('#w-list li')].map(li => li.textContent)")
    p.evaluate("document.getElementById('w-wrote').click()")
    waitj(p, "!!document.getElementById('w-a')", 3000)
    pos = [int(x) for x in p.evaluate("[...document.querySelectorAll('#set-id .dn-label bdi')].map(b => b.textContent)")]
    p.fill("#w-a", nw[pos[0] - 1]); p.fill("#w-b", nw[pos[1] - 1])
    p.evaluate("document.getElementById('w-check').click()")
    return step, nw


def mw39():
    """the home, another computer, the words lost: through the page the change waits; the card and the notice say the day,
    in both languages; "Stop the change" on the notice: the node asked, the notice says it stopped, the card as before"""
    w = home_win(True, "ok waiting 172800")
    try:
        opened = to_id(w)
        rec0 = rec_hex(w.e)
        step, nw = lost_through_page(w)
        got = bool(waitj(w.p, "!!document.getElementById('w-wait') && !document.getElementById('recnote').hidden", 10000))
        w.p.wait_for_timeout(200)   # the read-out line is written a moment after the notice (so a screen reader says it)
        card, note = w.p.evaluate(CARD), w.p.evaluate(NOTE)
        day = note["t"].replace("New recovery words start working on ", "").rstrip(".")   # the card names the same day and time
        w.p.evaluate("document.getElementById('set-id').scrollIntoView()")
        shot(w, "mw39-waiting-en")
        w.p.evaluate("DNMain.look('ar', 'dark')")
        w.p.wait_for_timeout(400)
        card_ar, note_ar = w.p.evaluate(CARD), w.p.evaluate(NOTE)
        shot(w, "mw39-waiting-ar-dark")
        w.p.evaluate("DNMain.look('en', 'light')")
        w.p.evaluate("DNMain.go('talk')")
        w.p.wait_for_timeout(300)
        other_place = w.p.evaluate(NOTE)
        wide = w.p.evaluate("document.getElementById('recnote').getBoundingClientRect().width > 400 && document.getElementById('place-talk').getBoundingClientRect().height > 300")   # above the conversation, not beside it
        shot(w, "mw39-waiting-talk")
        held = rec_hex(w.e) == rec0
        w.p.evaluate("document.getElementById('recnote-stop').click()")
        stopped = bool(waitj(w.p, "document.getElementById('recnote-stop').hidden && !document.getElementById('recnote').hidden", 8000))
        after = w.p.evaluate(NOTE)
        shot(w, "mw39-stopped")
        asked = any(x.startswith("dir owner recno") for x in taken(w.e))
        back = to_id(w)
        card2 = w.p.evaluate(CARD)
        ok = (opened and w.node_ok and len(nw) == 24 and step["go"] == "Start the two days" and "two days" in step["warn"] and got
              and card["wait"].startswith("Your new words start working on ") and day and day in card["wait"] and card["stop"] and not card["fresh"] and "they don't work yet" in card["ok"]
              and note["t"].startswith("New recovery words start working on ") and "any of them can stop it" in note["p"] and note["stop"] and note["live"] == note["t"]
              and card_ar["wait"].startswith("تبدأ كلماتك الجديدة العمل") and note_ar["t"].startswith("تبدأ كلمات الاسترجاع الجديدة العمل")
              and not other_place["hidden"] and wide and held and stopped and asked and after["t"] == "The change was stopped. Your current words stay." and after["p"] == ""
              and back and card2["fresh"] and not card2["wait"] and rec_hex(w.e) == rec0)
        report("MW39", ok, f"the step's button '{step['go']}'; the card: '{card['wait']}', its stop {card['stop']}, '{card['ok']}'; the notice: '{note['t']}' / '{note['p']}', read out {note['live'] == note['t']}; "
               f"Arabic: '{card_ar['wait']}' / '{note_ar['t']}'; shown in the conversation's place {not other_place['hidden']}, above it at its width {wide}; the file untouched {held}; "
               f"stopped from the notice: the node asked {asked}, '{after['t']}', the card offers new words again {card2['fresh']}")
    finally:
        w.close()


def mw40():
    """another computer of the owner (joined) whose node holds a change it did not ask for: said in every place, with the warning;
    its stop: the node asked, the notice says it stopped"""
    def pre(e):
        new_keys(e)
        TD.script(e, lines=[dev(SELF, "Home PC", "Windows 11", home=1, up_=1, seen=0), dev(NEWK, "This laptop", "Windows 11", self_=1, up_=1, seen=0)])
        rscript(e, state="waiting", left=100000, mine=0)
    w = Win("joined", pre=pre)
    try:
        seen = bool(waitj(w.p, "!document.getElementById('recnote').hidden", 15000))
        note = w.p.evaluate(NOTE)
        shot(w, "mw40-other-en")
        places = {}
        for pl in ("talk", "share", "computers", "settings"):
            w.p.evaluate(f"DNMain.go('{pl}')")
            w.p.wait_for_timeout(250)
            places[pl] = not w.p.evaluate(NOTE)["hidden"]
        w.p.evaluate("DNMain.look('ar', 'light')")
        w.p.wait_for_timeout(300)
        note_ar = w.p.evaluate(NOTE)
        shot(w, "mw40-other-ar")
        w.p.evaluate("DNMain.look('en', 'light')")
        w.p.evaluate("document.getElementById('recnote-stop').click()")
        stopped = bool(waitj(w.p, "document.getElementById('recnote-stop').hidden && !document.getElementById('recnote').hidden", 8000))
        after = w.p.evaluate(NOTE)
        asked = any(x.startswith("dir owner recno") for x in taken(w.e))
        ok = (w.node_ok and seen and note["t"].startswith("New recovery words were asked for from another of your computers. They start working on ")
              and note["p"] == "If this wasn't you, stop it now." and note["stop"] and all(places.values())
              and note_ar["t"].startswith("طُلبت كلمات استرجاع جديدة") and stopped and asked and after["t"].startswith("The change was stopped."))
        report("MW40", ok, f"the node holds a change another computer asked for: '{note['t']}' / '{note['p']}'; in every place {places}; Arabic '{note_ar['t']}'; "
               f"its stop: the node asked {asked}, '{after['t']}'")
    finally:
        w.close()


def mw41():
    """(a) the only computer: the step says so and makes the words at once, the file names the new key; (b) another computer
    and a node older than the change: nothing changes, the card says it needs the next version"""
    notes, ok = [], True
    w = home_win(False, None)
    try:
        opened = to_id(w)
        rec0 = rec_hex(w.e)
        step, nw = lost_through_page(w)
        done = bool(waitj(w.p, "!!document.querySelector('#set-id .m-okline') && !!document.getElementById('w-new')", 8000))
        card, note = w.p.evaluate(CARD), w.p.evaluate(NOTE)
        shot(w, "mw41-alone-done")
        a = (opened and step["go"] == "Make new words now" and step["warn"].startswith("This is your only computer") and len(nw) == 24 and done
             and rec_hex(w.e) != rec0 and not card["wait"] and note["hidden"])
        ok &= a
        notes.append(f"alone: the step '{step['warn'][:44]}...' with '{step['go']}', done '{card['ok']}', the file names a new key {rec_hex(w.e) != rec0}, no notice {note['hidden']}: {a}")
    finally:
        w.close()
    w = home_win(True, None)
    try:
        opened = to_id(w)
        rec0 = rec_hex(w.e)
        step, nw = lost_through_page(w)
        said = bool(waitj(w.p, "!!document.querySelector('#set-id .m-bad') && !!document.getElementById('w-new')", 8000))
        card, note = w.p.evaluate(CARD), w.p.evaluate(NOTE)
        shot(w, "mw41-older-node")
        c = w.chan()
        o = c.call("id.get")["r"]["owner"]
        c.close()
        b = (opened and step["go"] == "Start the two days" and len(nw) == 24 and said and card["bad"] == "This needs the next version of DeepNile on your computers."
             and rec_hex(w.e) == rec0 and note["hidden"] and not o["renewing"] and o["change"] is None and o["recovery"] == "confirmed")
        ok &= b
        notes.append(f"an older node: '{card['bad']}', the file untouched {rec_hex(w.e) == rec0}, no new words held {not o['renewing']}, no notice {note['hidden']}: {b}")
    finally:
        w.close()
    report("MW41", ok, "; ".join(notes))


def mw80():
    """143.10 (round P145): why a waiting change ended, in words: stopped from another computer, this computer removed,
    the recovery words used elsewhere; no why (an older node) and `owner`: the plain sentence. Written, not run"""
    from test_pair import keyfile, owner_text
    out = []
    for word, key in (("stop", "rn.stopped.stop"), ("removed", "rn.stopped.removed"), ("recovery", "rn.stopped.recovery"), ("owner", "rn.stopped"), ("", "rn.stopped")):
        def pre(e, word=word):
            new_keys(e)
            keyfile(e, "device.key.owner", owner_text().encode())
            TD.script(e, lines=[dev(SELF, "Home", "Windows 11", home=1, up_=1, seen=0), dev(NEWK, "New", "Linux", self_=1, up_=1, seen=0)])
            rscript(e, state="waiting", left=90000, mine=0, ownrec="ab" * 141, cancel_once=word)
        w = Win("joined", pre=pre)
        try:
            p = w.p
            shown = bool(waitj(p, "!document.getElementById('recnote').hidden && !document.getElementById('recnote-stop').hidden", 12000))
            p.evaluate("document.getElementById('recnote-stop').click()")   # the node: none waits; it ended a moment before, by that cause
            want = w.w(key)
            said = bool(waitj(p, f"document.getElementById('recnote-t').textContent === {want!r}", 10000))
            note = p.evaluate(NOTE)
            p.evaluate("DNMain.look('ar', 'light')")
            p.wait_for_timeout(300)
            note_ar = p.evaluate(NOTE)
            out.append((word or "no why", shown and said and not note["stop"] and note["live"] == want and note_ar["t"] == w.w(key, "ar"), f"\"{note['t']}\"; Arabic \"{note_ar['t']}\""))
        finally:
            w.close()
    report("MW80", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (143.10)")


TESTS = {"MW39": mw39, "MW40": mw40, "MW41": mw41, "MW80": mw80}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
