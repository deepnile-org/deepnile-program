#!/usr/bin/env python3
"""The conversation in the main window (docs/program-spec.md 53, 55, 56, 57, 58, 61, 62, 64, 65): CW1-CW23, in the frame through its test port, on an
engine with test_ask.py's profile, fake head and fake members (tools/engine/test). Every window off the screen.

    python tools/app/test/test_talk.py [CW1 ...]
"""
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_shell import ROOT, Shell, frame_hwnd, u32, wait_js  # noqa: E402
from engtest import report, run, tempdir, wait_for  # noqa: E402
import engtest  # noqa: E402  (P157b: cat_release starts a copy of the engine beside a release.txt)
from test_kit import JS_KT2  # noqa: E402
import test_ask as TA  # noqa: E402  (tools/engine/test, on the path by test_shell)


def cat_release(e, models):
    """P157b: the models [(id, name)] in the engine's catalogue, for an engine TA.prepare made and nothing started yet.
    The picker's line (160.3) reads model.list's `net`, and model.list and the event model.net carry catalogue models
    alone (models.inc model_list; dn_engine.cpp net_look): a model the frame knows only by --test-runs is listed by its
    running members, with no state, ever (P156: MW98 to MW100's every line empty). So: test_models' made-up manifest under
    each id, released with this engine's {bin} (test_models.node_engine's way: a {bin} of its own, the suite's Python by
    the venv launcher under the profile's own name, so that the install check admits the children) from a test
    repository the engine trusts, and the engine a copy beside a release.txt of 0.1.0 (test_update.engine_at's way).
    Returns engtest.EXE as it was: the caller puts it back after the start"""
    import test_models as TM   # noqa: E402  (its made-up model's manifest; imported here alone: it builds its files at import)
    TU = TM.TU
    mans = []
    for mid, name in models:
        m = json.loads(json.dumps(TM.M))
        m["model"]["name"] = name
        for f in m["files"]:
            f["part"]["template"]["model"] = mid
        p = os.path.join(tempdir("dn-tcat-"), "manifest.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(m, fh)
        mans.append(p)
    e.prof["release"] = "0.1.0"
    bset = os.path.join(tempdir("dn-tbin-"), "bin"); os.makedirs(bset)
    engtest.bin_launcher(bset, TA.PYEXE)   # the profile names TA.PYEXE: the same name, a program the set holds
    TA.write_json(os.path.join(bset, "profile.json"), e.prof)
    rp = TU.Repo(); TM.release_models(rp, 1, mans, bset=bset)
    e.cat_repo = rp
    x = e.extra
    x[x.index("--profile") + 1] = os.path.join(bset, "profile.json")
    x[x.index("--bin") + 1] = bset
    x += ["--update-mirror", rp.url, "--update-root", rp.root, "--update-no-log"]
    d = tempdir("dn-tupeng-")
    exe = os.path.join(d, "dn-engine.exe" if TU.WIN else "dn-engine"); shutil.copy(TU.ENGINE, exe)
    with open(os.path.join(d, "release.txt"), "w") as fh:
        fh.write("0.1.0")
    keep = engtest.EXE; engtest.EXE = exe
    return keep

SHOTS = os.environ.get("DN_SHOTS")   # a folder: each case leaves its screenshots there (for the founder's review)


class Talk:
    """an engine with a chain of fakes, an owner past the first run, and the main window on it"""

    def __init__(self, head="normal", head_file=True, runs=None, member="normal", share=None, shell_extra=(), edit=None, pre=None, catalogue=None):
        self.e = TA.prepare(head, runs, True, head_file, member=member)
        if edit:   # the prepared profile changed before the engine reads it (section 134: the head-serve it names)
            edit(self.e.prof)
            TA.write_json(os.path.join(self.e.base, "profile.json"), self.e.prof)
        if pre:    # round P150 (166.2): files and profile changed with the prepared engine in hand (TA.partly_files)
            pre(self.e)
            TA.write_json(os.path.join(self.e.base, "profile.json"), self.e.prof)
        keep = None
        if catalogue:   # P157b: the models named in the engine's catalogue (cat_release)
            keep = cat_release(self.e, catalogue)
        try:
            self.e.start()
        finally:
            if keep:
                engtest.EXE = keep
        c = self.e.chan()
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        if share:   # section 56: a computer that does not share (offer.set waits for the agreement)
            c.call("offer.set", share)
        c.call("id.owner.new")
        words = c.call("id.recovery.show")["r"]["words"]
        c.call("id.recovery.check", {"at": [1, 2], "words": words[:2]})
        c.call("first.measure")
        c.call("first.finish")
        if catalogue:   # P157b: the catalogue read from the test repository (test_models.engine's order: after the first run)
            c.call("update.check", timeout=30)
        self.c = c
        self.s = Shell(self.e.data, page="main/index.html", extra=list(shell_extra))
        try:
            self.s.start()
            self.p = self.s.page
            wait_js(self.p, "DNE.state === 'up' && !document.getElementById('place-talk').hidden")
            h = frame_hwnd(self.s.p.pid)
            u32.SetWindowPos(h, 0, -24000, -24000, 1440, 900, 0x0010 | 0x0004)   # off the screen, wide enough for the column
            self.p.wait_for_timeout(300)
        except Exception:
            self.close()
            raise

    def ready(self, timeout=40):
        """the empty view says the computers are ready (the members up, the quote fits with nothing to load: section 56)"""
        return wait_for(lambda: self.p.evaluate("DNTalk.state().why === null && !DNTalk.state().loads && !!document.querySelector('.t-empty h1')"), timeout, 0.3)

    def ask(self, text):
        self.p.fill("#t-in", text)
        self.p.press("#t-in", "Enter")

    def text_shown(self):
        return self.p.evaluate("[...document.querySelectorAll('#t-col .t-answer')].map(a => [...a.querySelectorAll('p')].map(p => p.textContent).join('\\n\\n'))")

    def card(self):
        return self.p.evaluate("(document.querySelector('#t-col .t-status b') || {}).textContent || ''")

    def records(self, conv=None):
        conv = conv or self.p.evaluate("DNTalk.state().cur")
        return self.c.call("conv.get", {"conv": conv})["r"]["records"] if conv else []

    def shot(self, name):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            self.p.screenshot(path=os.path.join(SHOTS, name + ".png"))

    def close(self):
        try:
            self.s.close()
        finally:
            try:
                self.c.close()
            except Exception:
                pass
            self.e.close()


def ended(t):
    return wait_for(lambda: t.p.evaluate("!!DNTalk.state().cur && !DNTalk.state().live && !document.querySelector('#t-send').disabled"), 20, 0.1)


def cw1():
    """the empty view says why (no head's file) with the send off; the file there, "Your computers are ready\""""
    t = Talk(head_file=False)
    try:
        why = wait_for(lambda: t.p.evaluate("DNTalk.state().why") == "head" and t.p.evaluate("(document.querySelector('.t-empty .t-why') || {}).textContent"), 40, 0.3)
        off = t.p.evaluate("document.getElementById('t-send').disabled")
        t.shot("cw1-why-en")
        TA.head_files(t.e)
        t.p.evaluate("DNTalk.fresh()")
        ok_ready = t.ready()
        h1 = t.p.evaluate("(document.querySelector('.t-empty h1') || {}).textContent")
        on = not t.p.evaluate("document.getElementById('t-send').disabled")
        t.shot("cw1-ready-en")
        cut = t.p.evaluate("(() => { const l = document.querySelector('#t-new .dn-start > span'); return l.scrollWidth > l.clientWidth + 1; })()")
        ok = not cut and bool(why) and "isn't on this computer yet" in why and off and bool(ok_ready) and h1 == "Your computers are ready" and on
        report("CW1", ok, f"why: {why!r}, the send off {off}; then: {h1!r}, the send on {on}; the list's button's label whole: {not cut}")
    finally:
        t.close()


def cw2():
    """a question: its bubble, the words as they come, the answer's text the record's (CW-I1), the list's row"""
    t = Talk()
    try:
        t.ready()
        t.ask(TA.MARK)
        bubble = wait_for(lambda: t.p.evaluate("[...document.querySelectorAll('#t-col .t-me')].map(e => e.textContent)"), 5)
        done = ended(t)
        shown = t.text_shown()
        recs = t.records()
        ans = [r for r in recs if r["t"] == "answer"]
        row = t.p.evaluate("[...document.querySelectorAll('.m-rows .dn-row')].map(r => [r.textContent, r.getAttribute('aria-current')])")
        title = t.p.evaluate("document.getElementById('title').textContent")
        card = t.card()
        t.shot("cw2-answer-en")
        ok = (bubble == [TA.MARK] and bool(done) and ans and shown == [ans[0]["text"]] and row == [[TA.MARK, "true"]] and title == TA.MARK and
              card.startswith("1 computer,") and "tokens a second" in card)
        report("CW2", ok, f"the bubble {bubble}; shown {shown} = the record's {[a['text'] for a in ans]}; the list {row}; the bar {title!r}; the card {card!r}")
    finally:
        t.close()


def cw3():
    """Stop: "Stopped", the words kept, the record's"""
    t = Talk("slow")
    try:
        t.ready()
        t.ask("a long one")
        wait_for(lambda: t.p.evaluate("(document.querySelector('#t-col .t-answer') || {textContent: ''}).textContent.split(' ').length > 4"), 10)
        stop_label = t.p.evaluate("document.getElementById('t-send').getAttribute('aria-label')")
        t.p.click("#t-send")
        done = ended(t)
        shown = t.text_shown()
        ans = [r for r in t.records() if r["t"] == "answer"]
        tag = t.p.evaluate("(document.querySelector('#t-col .t-status .dn-tag') || {}).textContent")
        t.shot("cw3-stopped-en")
        ok = stop_label == "Stop" and bool(done) and ans and ans[0]["reason"] == "stopped" and shown == [ans[0]["text"]] and tag == "Stopped"
        report("CW3", ok, f"the button said {stop_label!r}; the record {ans[0]['reason'] if ans else None}, {len(ans[0]['text'].split()) if ans else 0} words, shown the same {bool(ans) and shown == [ans[0]['text']]}; the tag {tag!r}")
    finally:
        t.close()


def cw4():
    """a second question in the same conversation: both turns shown, one head; typed while the first answers, it waits"""
    t = Talk()
    try:
        t.ready()
        t.ask("first")
        ended(t)
        t.ask("second")
        ended(t)
        me = t.p.evaluate("[...document.querySelectorAll('#t-col .t-me')].map(e => e.textContent)")
        shown = t.text_shown()
        heads = len(TA.heads(t.e))
        ok = me == ["first", "second"] and shown == [f"A1 {TA.ANS} 5", f"A2 {TA.ANS} 6"] and heads == 1
        t.shot("cw4-two-en")
        report("CW4", ok, f"turns {me}; answers {shown}; heads {heads}")
    finally:
        t.close()


def cw5():
    """a failure (the fake's exit 6): its words"""
    t = Talk("exit6")
    try:
        t.ready()
        t.ask("one")
        done = ended(t)
        card = t.card()
        t.shot("cw5-failed-en")
        ok = bool(done) and card == "The model isn't available now."
        report("CW5", ok, f"the card says {card!r}")
    finally:
        t.close()


def cw6():
    """the window opened again while an answer comes: the text so far, then the rest; the whole the record's"""
    t = Talk("slow")
    try:
        t.ready()
        t.ask("a long one")
        wait_for(lambda: t.p.evaluate("(document.querySelector('#t-col .t-answer') || {textContent: ''}).textContent.split(' ').length > 4"), 10)
        conv = t.p.evaluate("DNTalk.state().cur")
        t.p.reload()
        wait_js(t.p, "DNE.state === 'up' && !document.getElementById('place-talk').hidden && document.querySelectorAll('.m-rows .dn-row').length === 1", 15000)
        t.p.click(".m-rows .dn-row")
        so_far = wait_for(lambda: t.p.evaluate("DNTalk.state().live && DNTalk.state().live.open && DNTalk.state().live.text"), 10)
        grew = wait_for(lambda: len(t.p.evaluate("DNTalk.state().live ? DNTalk.state().live.text : ''") or "") > len(so_far or ""), 10)
        t.c.call("ask.stop", {"answer": [r for r in t.records(conv) if r["t"] == "turn"] and t.c.call("conv.get", {"conv": conv})["r"]["streaming"]["answer"]})
        done = ended(t)
        shown = t.text_shown()
        ans = [r for r in t.records(conv) if r["t"] == "answer"]
        ok = bool(so_far) and so_far.startswith(" w0") and bool(grew) and bool(done) and ans and shown == [ans[0]["text"]]
        report("CW6", ok, f"after the reload: {len(so_far or '')} characters at once, then more {bool(grew)}; at its end shown the record's {bool(ans) and shown == [ans[0]['text']]}")
    finally:
        t.close()


def cw7():
    """Arabic: right to left, nothing overlapping or overflowing (KT2's check), the empty view and an answer"""
    t = Talk()
    bad = []
    try:
        t.ready()
        js = JS_KT2.replace('document.querySelectorAll(".g-sec")', 'document.querySelectorAll(".f-bar, .m-list, .t-talk, .t-stand")')
        t.p.evaluate("DNMain.look('ar', null)")
        time.sleep(0.4)
        rtl = t.p.evaluate("document.documentElement.dir")
        bad += ["empty: " + x for x in t.p.evaluate(js)]
        t.shot("cw7-empty-ar")
        t.ask("سؤال بالعربي")
        ended(t)
        bad += ["answer: " + x for x in t.p.evaluate(js)]
        words_ar = t.p.evaluate("[document.getElementById('t-reach-t').textContent, document.querySelector('#t-col .t-status b').textContent]")
        t.shot("cw7-answer-ar")
        t.p.evaluate("DNMain.look(null, 'dark')")
        time.sleep(0.3)
        t.shot("cw7-answer-ar-night")
        ok = rtl == "rtl" and not bad and words_ar[0] == "أجهزتي" and words_ar[1].startswith("جهاز واحد")
        report("CW7", ok, f"direction {rtl}; the words {words_ar}" + ("" if not bad else "; " + " | ".join(bad[:6])))
    finally:
        t.close()


def cw8():
    """a conversation opened from the list: its turns; a new one from the button empty again"""
    t = Talk()
    try:
        t.ready()
        t.ask("the first conversation")
        ended(t)
        t.p.click("#t-new")
        wait_js(t.p, "!!document.querySelector('.t-empty')")
        t.ask("the second conversation")
        ended(t)
        rows = t.p.evaluate("[...document.querySelectorAll('.m-rows .dn-row')].map(r => r.textContent)")
        t.p.click(".m-rows .t-row:last-of-type .dn-row")   # section 61: each row in its line with its More button
        opened = wait_for(lambda: t.p.evaluate("[...document.querySelectorAll('#t-col .t-me')].map(e => e.textContent)") == ["the first conversation"], 5)
        shown = t.text_shown()
        t.shot("cw8-list-en")
        ok = sorted(rows) == ["the first conversation", "the second conversation"] and bool(opened) and shown == [f"A1 {TA.ANS} 22"]
        report("CW8", ok, f"the list {rows}; opened the first: {bool(opened)}, its answer {shown}")
    finally:
        t.close()


def cw9():
    """section 55: a rich answer drawn as such (a heading, lists, a table, a quote, a code block), an HTML-looking line
    shown as characters (RA-I1), the answer's Copy giving its record's text (RA-I2)"""
    t = Talk("rich")
    try:
        t.ready()
        t.ask("show me")
        ended(t)
        d = t.p.evaluate("""() => { const a = document.querySelector('#t-col .t-answer'), q = s => [...a.querySelectorAll(s)].map(e => e.textContent);
          return {h: q('h3.md-h'), ul: q('ul > li').length, nested: q('ul ul li'), ol: q('ol > li'), th: q('th'), td: q('td'), quote: q('blockquote'),
                  code: q('.md-code pre code'), lang: q('.md-lang'), strong: q('strong'), em: q('em'), ic: q('.md-ic'), url: q('.md-url'), hr: a.querySelectorAll('hr').length,
                  img: document.querySelectorAll('#t-col img').length, text: a.textContent}; }""")
        recs = t.records()
        ans = [r for r in recs if r["t"] == "answer"]
        t.p.click("#t-col .t-acts .t-act:first-child")
        copied = wait_for(lambda: t.p.evaluate("DNTalk.state().copied"), 3)
        t.shot("cw9-rich-en")
        ok = (d["h"] == ["A heading"] and d["ul"] == 4 and d["nested"] == ["two and a half"] and d["ol"] == ["first", "second"] and d["th"] == ["Name", "Layers"]
              and d["td"] == ["front", "1", "tail", "2"] and d["quote"] == ["a quote"] and d["code"] == ["def f(x):\n    return x * 2  # <b>not bold</b>"] and d["lang"] == ["python"]
              and d["strong"] == ["bold"] and d["em"] == ["italic"] and d["ic"] == ["inline code"] and d["url"] == [" (https://example.org/x)"] and d["hr"] == 1
              and d["img"] == 0 and "<img src=x onerror=alert(1)> stays as characters." in d["text"] and ans and copied == ans[0]["text"])
        report("CW9", ok, f"{ {k: v for k, v in d.items() if k != 'text'} }; the HTML-looking line as characters {'<img src=x' in d['text']}; Copy the record's text {bool(ans) and copied == ans[0]['text']}")
    finally:
        t.close()


def branch_of(t):
    return t.p.evaluate("[...document.querySelectorAll('#t-col .t-branch .t-of')].map(e => e.textContent)")


def cw10():
    """section 55: Another answer makes a branch (2 / 2); the arrows show each; a question asked on branch 1 follows its answer"""
    t = Talk()
    try:
        t.ready()
        t.ask("q1")
        ended(t)
        t.p.click("#t-col .t-acts .t-act:nth-child(2)")
        wait_for(lambda: t.p.evaluate("!!DNTalk.state().live"), 5)
        ended(t)
        two = branch_of(t)
        a_ids = [r["id"] for r in sorted([r for r in t.records() if r["t"] == "answer"], key=lambda r: r["time"])]
        t.p.click("#t-col .t-branch .t-act:first-child")
        one = branch_of(t)
        t.ask("q2")
        ended(t)
        recs = t.records()
        q2 = [r for r in recs if r["t"] == "turn" and r["text"] == "q2"]
        turns1 = [r for r in recs if r["t"] == "turn" and r["text"] == "q1"]
        shown = t.p.evaluate("[...document.querySelectorAll('#t-col .t-me')].map(e => e.textContent)")
        t.shot("cw10-branches-en")
        ok = two == ["2 / 2"] and len(turns1) == 2 and turns1[0]["parent"] == "" and turns1[1]["parent"] == "" and one == ["1 / 2"] and q2 and len(a_ids) >= 2 and q2[0]["parent"] == a_ids[0] and shown == ["q1", "q2"]
        report("CW10", ok, f"after Another answer: {two} ({len(turns1)} turns of q1 on the root); after the arrow: {one}; q2 follows the first answer: {bool(q2) and len(a_ids) >= 2 and q2[0]['parent'] == a_ids[0]}; shown {shown}")
    finally:
        t.close()


def cw11():
    """section 55: Edit and resend: a sibling turn with its answer; the arrows on the question"""
    t = Talk()
    try:
        t.ready()
        t.ask("first")
        ended(t)
        t.p.click("#t-col .t-qacts .t-act[aria-label='Edit']")   # section 62: What was sent stands after Edit now
        wait_js(t.p, "!!document.querySelector('#t-col .t-edit textarea')")
        t.p.fill("#t-col .t-edit textarea", "first, edited")
        t.p.click("#t-col .t-edit-bar .dn-main")
        wait_for(lambda: t.p.evaluate("!!DNTalk.state().live"), 5)
        ended(t)
        me = t.p.evaluate("[...document.querySelectorAll('#t-col .t-me')].map(e => e.textContent)")
        recs = t.records()
        turns = [r for r in recs if r["t"] == "turn"]
        shown = t.text_shown()
        t.shot("cw11-edited-en")
        ok = me == ["first, edited"] and len(turns) == 2 and all(r["parent"] == "" for r in turns) and branch_of(t) == ["2 / 2"] and shown == [f"A1 {TA.ANS} 13"]
        report("CW11", ok, f"shown {me}, its answer {shown}; turns on the root {len(turns)}; arrows {branch_of(t)}")
    finally:
        t.close()


def cw12():
    """section 55: a code block's Copy gives its code alone; the block reads left to right in Arabic too"""
    t = Talk("rich")
    try:
        t.ready()
        t.p.evaluate("DNMain.look('ar', null)")
        t.ask("show me")
        ended(t)
        t.p.click("#t-col .md-code .md-copy")
        copied = wait_for(lambda: t.p.evaluate("DNTalk.state().copied"), 3)
        d = t.p.evaluate("[getComputedStyle(document.querySelector('#t-col .md-code')).direction, document.querySelector('#t-col .md-copy').textContent, document.documentElement.dir]")
        t.shot("cw12-code-ar")
        ok = copied == "def f(x):\n    return x * 2  # <b>not bold</b>" and d[0] == "ltr" and d[1] == "انسخ" and d[2] == "rtl"
        report("CW12", ok, f"copied {copied!r}; the block's direction {d[0]} in a {d[2]} window; its button {d[1]!r}")
    finally:
        t.close()


def cw13():
    """section 56: a computer that does not share: the hint under the input, "Loading the model on this computer" while its
    members load, then the answer; the failure `load` in words; in both languages"""
    out = []
    for lang, words in (("en", ("Your first question loads the model on this computer first.", "Loading the model on this computer")),
                        ("ar", ("سؤالك الأول يجهّز النموذج على هذا الجهاز أولًا.", "يُجهَّز النموذج على هذا الجهاز"))):
        t = Talk(member="slow", share={"on": False})
        try:
            if lang == "ar":
                t.p.evaluate("DNMain.look('ar', null)")
            conv = t.c.call("conv.new", {"model": TA.MODEL, "reach": "mine", "title": "Loading"})["r"]["conv"]
            t.p.evaluate(f"DNTalk.open('{conv}')")
            hint = wait_for(lambda: t.p.evaluate("(e => e && !e.hidden && e.textContent)(document.getElementById('t-hint'))"), 15, 0.2)
            t.shot(f"cw13-hint-{lang}")
            t.ask("x")
            line = wait_for(lambda: (lambda c: c if c == words[1] else None)(t.card()), 5, 0.05)
            t.shot(f"cw13-loading-{lang}")
            done = ended(t)
            gone = wait_for(lambda: t.p.evaluate("document.getElementById('t-hint').hidden"), 10, 0.2)
            ans = [r for r in t.records(conv) if r["t"] == "answer"]
            out.append((lang, hint == words[0] and line == words[1] and bool(done) and bool(gone) and ans and ans[0]["reason"] == "done",
                        f"hint {hint!r}; the line {line!r}; answered {bool(done)}; the hint gone after {bool(gone)}"))
        finally:
            t.close()
    t = Talk(member="never", share={"on": False})
    try:
        conv = t.c.call("conv.new", {"model": TA.MODEL, "reach": "mine", "title": "Never"})["r"]["conv"]
        t.p.evaluate(f"DNTalk.open('{conv}')")
        wait_for(lambda: t.p.evaluate("DNTalk.state().loads"), 15, 0.2)
        t.ask("x")
        failed = wait_for(lambda: (lambda c: c if "couldn't be loaded" in c else None)(t.card()), 25, 0.2)
        t.shot("cw13-failed-en")
        out.append(("load failed", bool(failed), f"the line {t.card()!r}"))
    finally:
        t.close()
    report("CW13", all(x[1] for x in out), "; ".join(f"{n}: {d}" for n, ok, d in out))


JS_MENU = r"""() => { const p = document.getElementById('t-pop'); if (p.hidden) return null;
  return { title: p.querySelector('.dn-menu-title').textContent,
           rows: [...p.querySelectorAll('.dn-pick')].map(r => ({ name: r.querySelector('b').textContent, rec: !!r.querySelector('.dn-rec'),
             rect: r.querySelector('.dn-rec') ? r.querySelector('.dn-rec').textContent : '', on: r.getAttribute('aria-checked') === 'true',
             check: getComputedStyle(r.querySelector('.dn-check')).visibility, num: (r.querySelector('.dn-num') || {}).textContent || '',
             off: r.getAttribute('aria-disabled') === 'true', key: r.getAttribute('aria-keyshortcuts') })),
           focus: document.activeElement && document.activeElement.classList.contains('dn-pick') ? [...p.querySelectorAll('.dn-pick')].indexOf(document.activeElement) : -1,
           endSide: (() => { const r = p.querySelector('.dn-pick'), n = r.querySelector('.dn-num').getBoundingClientRect(), b = r.querySelector('b').getBoundingClientRect();
             return document.documentElement.dir === 'rtl' ? (n.right < b.left ? 'end' : 'start') : (n.left > b.right ? 'end' : 'start'); })() }; }"""


def cw14():
    """section 57: the input's menus drawn by the kit's DN.menu: the check on the chosen, "Recommended" on Your computers,
    a number a row; 2 picks the friends' reach, an unavailable row's 3 does nothing, the arrows and Enter, Escape gives the
    focus back; in both languages, day and night"""
    out = []
    t = Talk()
    try:
        t.ready()
        for lang, theme, rec_word in (("en", "light", "Recommended"), ("ar", "dark", "موصى به")):
            t.p.evaluate(f"DNMain.look('{lang}', '{theme}')")
            t.p.wait_for_timeout(200)
            t.p.click("#t-reach")
            m = wait_for(lambda: t.p.evaluate(JS_MENU), 3, 0.05)
            t.shot(f"cw14-where-{lang}-{theme}")
            rows = m["rows"] if m else []
            first = (len(rows) == 3 and [r["num"] for r in rows] == ["1", "2", "3"] and [r["key"] for r in rows] == ["1", "2", "3"] and
                     rows[0]["on"] and rows[0]["check"] == "visible" and rows[1]["check"] == "hidden" and rows[0]["rec"] and rows[0]["rect"] == rec_word and
                     not rows[1]["rec"] and rows[2]["off"] and m["focus"] == 0 and m["endSide"] == "end")
            t.p.keyboard.press("3")   # the network: unavailable, nothing happens
            still = t.p.evaluate("!document.getElementById('t-pop').hidden") and t.p.evaluate("DNTalk.state().reach") == "mine"
            t.p.keyboard.press("ArrowDown")
            down = t.p.evaluate(JS_MENU)["focus"] == 1
            t.p.keyboard.press("ArrowUp"); t.p.keyboard.press("ArrowUp")
            wrap = t.p.evaluate(JS_MENU)["focus"] == 2
            t.p.keyboard.press("2")   # the friends' computers
            picked = wait_for(lambda: t.p.evaluate("document.getElementById('t-pop').hidden && DNTalk.state().reach") == "friends", 3, 0.05)
            back = t.p.evaluate("document.activeElement && document.activeElement.id") == "t-reach"
            t.p.click("#t-reach")
            m2 = wait_for(lambda: t.p.evaluate(JS_MENU), 3, 0.05)
            now = m2 and m2["rows"][1]["on"] and m2["rows"][1]["check"] == "visible" and m2["rows"][0]["check"] == "hidden" and m2["focus"] == 1
            t.p.keyboard.press("ArrowUp"); t.p.keyboard.press("Enter")
            enter = wait_for(lambda: t.p.evaluate("DNTalk.state().reach") == "mine", 3, 0.05)
            t.p.click("#t-speed")
            wait_for(lambda: t.p.evaluate(JS_MENU), 3, 0.05)
            t.shot(f"cw14-speed-{lang}-{theme}")
            t.p.keyboard.press("Escape")
            esc = t.p.evaluate("document.getElementById('t-pop').hidden && document.activeElement && document.activeElement.id") == "t-speed"
            t.p.click("#t-model")
            mm = wait_for(lambda: t.p.evaluate(JS_MENU), 3, 0.05)
            model_ok = bool(mm) and len(mm["rows"]) >= 1 and mm["rows"][0]["num"] == "1" and not any(r["rec"] for r in mm["rows"])   # no model advised today
            t.shot(f"cw14-model-{lang}-{theme}")
            t.p.keyboard.press("Escape")
            ok = first and still and down and wrap and bool(picked) and back and bool(now) and bool(enter) and esc and model_ok
            out.append((f"{lang} {theme}", ok, f"rows {[(r['num'], r['on'], r['check'], r['rec'], r['off']) for r in rows]} focus {m['focus'] if m else None} "
                        f"the numbers at the row's end {m['endSide'] if m else None}; 3 on the unavailable row did nothing {still}; down {down}, up wraps {wrap}; "
                        f"2 picked friends {bool(picked)}, the focus back {back}; the check moved {bool(now)}; Enter {bool(enter)}; Escape {esc}; the model's menu {model_ok}"))
    finally:
        t.close()
    report("CW14", all(x[1] for x in out), "; ".join(f"{n}: {d}" for n, ok, d in out))


JS_MATHS = r"""() => { const a = document.querySelector('#t-col .t-answer'); if (!a) return null;
  const q = sel => [...a.querySelectorAll(sel)];
  return { inline: q('.md-math').length, drawn: q('.md-math.md-math-drawn').length, katex: q('.md-math .katex').length,
           block: q('.md-math-block.md-math-drawn .katex-display').length, mathml: q('.katex math').length,
           blockDir: (a.querySelector('.md-math-block') || {}).dir || '', links: document.querySelectorAll('#t-col a').length,
           money: q('p').some(p => p.textContent.includes('It costs $5 and $10 at the shop.')),
           ic: q('.md-ic').map(e => e.textContent), code: q('.md-code pre code').map(e => e.textContent),
           tex: q('.md-math').map(e => e.getAttribute('data-tex')), bidi: q('.md-math').map(e => getComputedStyle(e).unicodeBidi),
           scripts: [...document.querySelectorAll('script[src*="katex"]')].map(e => e.getAttribute('src').replace(/^.*vendor/, 'vendor')),
           sheets: [...document.querySelectorAll('link[href*="katex"]')].length, katexThere: typeof window.katex }; }"""


def cw15():
    """section 58: maths drawn by the program's own KaTeX, loaded at the first maths: an inline and a display formula as
    .katex with MathML inside; "$5 and $10" left as text; \\href makes no link; maths inside code as typed; Copy gives the
    TeX; an Arabic line with a formula; in both languages"""
    t = Talk("maths")
    try:
        t.ready()
        before = t.p.evaluate("[typeof window.katex, document.querySelectorAll('script[src*=\"katex\"]').length]")
        t.ask("maths please")
        done = ended(t)
        d = wait_for(lambda: (lambda x: x if x and x["drawn"] == x["inline"] and x["block"] == 1 else None)(t.p.evaluate(JS_MATHS)), 10, 0.1)
        d = d or t.p.evaluate(JS_MATHS) or {}
        t.shot("cw15-maths-en")
        ans = [r for r in t.records() if r["t"] == "answer"]
        t.p.click("#t-col .t-acts .t-act:first-child")
        copied = wait_for(lambda: t.p.evaluate("DNTalk.state().copied"), 3)
        t.p.evaluate("DNMain.look('ar', 'dark')")
        ar = wait_for(lambda: (lambda x: x if x and x["block"] == 1 and x["drawn"] == x["inline"] else None)(t.p.evaluate(JS_MATHS)), 10, 0.1)
        t.shot("cw15-maths-ar-dark")
        ok = (before == ["undefined", 0] and bool(done) and d.get("inline") == 4 and d.get("drawn") == 4 and d.get("katex", 0) >= 3 and d.get("block") == 1 and
              d.get("mathml", 0) >= 4 and d.get("blockDir") == "ltr" and d.get("links") == 0 and d.get("money") and d.get("ic") == ["$x$"] and
              d.get("code") == ['price = "$5" + $y$'] and d.get("tex") == ["e^{i\\pi} + 1 = 0", "a^2 + b^2 = c^2", "\\href{https://example.org}{click}", "\\pi r^2"] and
              set(d.get("bidi", [])) == {"isolate"} and d.get("scripts") == ["vendor/katex/katex.min.js"] and d.get("sheets") == 1 and d.get("katexThere") == "object" and
              bool(ans) and copied == ans[0]["text"] and "$e^{i\\pi} + 1 = 0$" in (copied or "") and bool(ar))
        report("CW15", ok, f"before the first maths: katex {before[0]}, its scripts {before[1]}; drawn {d.get('drawn')} of {d.get('inline')} inline (katex {d.get('katex')}), "
               f"display {d.get('block')} ({d.get('blockDir')}), MathML {d.get('mathml')}; links {d.get('links')}; the money line as text {d.get('money')}; "
               f"code as typed {d.get('ic')} {d.get('code')}; the TeX {d.get('tex')}; isolated {sorted(set(d.get('bidi', [])))}; loaded {d.get('scripts')} and "
               f"{d.get('sheets')} sheet; Copy the record's text {bool(ans) and copied == ans[0]['text']}; Arabic by night drawn {bool(ar)}")
    finally:
        t.close()


# ---- section 61: a conversation's own actions in the list
JS_LIST = r"""() => [...document.querySelectorAll('.m-rows > *')].filter(e => !e.classList.contains('t-newpj') && e.dataset.g !== 'projects' && !e.querySelector('.t-pjicon')).map(e => e.classList.contains('dn-group') ? '#' + e.textContent :
  (e.querySelector('.dn-row') ? e.querySelector('.dn-row').textContent + (e.querySelector('.t-pinned') ? ' [pin]' : '') : '(editing)'))"""


def make_convs(t, titles):
    ids = []
    for x in titles:
        ids.append(t.c.call("conv.new", {"model": TA.MODEL, "reach": "mine", "title": x})["r"]["conv"])
        time.sleep(0.01)
    t.p.evaluate("DNTalk.engine('up')")   # the list read again
    wait_for(lambda: len([x for x in t.p.evaluate(JS_LIST) if not x.startswith('#')]) == len(titles), 5, 0.1)
    return ids


def row_more(t, title):
    t.p.evaluate("""(title) => { const r = [...document.querySelectorAll('.m-rows .t-row')].find(x => x.querySelector('.dn-row') && x.querySelector('.dn-row').textContent.replace(/ \\[pin\\]$/, '') === title);
      r.querySelector('.t-more').click(); }""", title)
    return wait_for(lambda: t.p.evaluate("(() => { const p = document.getElementById('t-pop'); return p.hidden ? null : [...p.querySelectorAll('.dn-pick b')].map(b => b.textContent); })()"), 3, 0.05)


def cw16():
    """section 61: the More menu by click and by Shift+F10; Rename by Enter, Escape keeping the old title, the bar
    following; Pin putting it in the Pinned group first, Unpin"""
    t = Talk()
    out = []
    try:
        t.ready()
        make_convs(t, ["alpha", "beta"])
        names = row_more(t, "alpha")
        out.append(("the menu", names == ["Rename", "Pin to the top", "Export as Markdown", "Export everything (JSON)", "Move to project", "Delete"], names))   # 65 added Move
        t.p.keyboard.press("1")   # Rename
        wait_for(lambda: t.p.evaluate("!!document.querySelector('.t-rename') && document.activeElement === document.querySelector('.t-rename')"), 3, 0.05)
        t.p.keyboard.press("Control+A"); t.p.keyboard.type("gamma"); t.p.keyboard.press("Enter")
        renamed = wait_for(lambda: "gamma" in t.p.evaluate(JS_LIST), 5, 0.1)
        out.append(("rename by Enter", bool(renamed), t.p.evaluate(JS_LIST)))
        t.p.evaluate("""() => { const r = [...document.querySelectorAll('.m-rows .dn-row')].find(x => x.textContent === 'beta'); r.focus(); }""")
        t.p.keyboard.press("Shift+F10")
        m2 = wait_for(lambda: t.p.evaluate("!document.getElementById('t-pop').hidden"), 3, 0.05)
        t.p.keyboard.press("1")
        wait_for(lambda: t.p.evaluate("!!document.querySelector('.t-rename')"), 3, 0.05)
        t.p.keyboard.type("zzz"); t.p.keyboard.press("Escape")
        kept = wait_for(lambda: (lambda l: "beta" in l and not any("zzz" in x for x in l))(t.p.evaluate(JS_LIST)), 3, 0.05)
        out.append(("Shift+F10 opens it; Escape keeps the old title", bool(m2) and bool(kept), t.p.evaluate(JS_LIST)))
        # the open conversation renamed: the bar follows
        conv = [c for c in t.c.call("conv.list")["r"]["convs"] if c["title"] == "gamma"][0]["conv"]
        t.p.evaluate(f"DNTalk.open('{conv}')")
        wait_for(lambda: t.p.evaluate("document.getElementById('title').textContent") == "gamma", 5, 0.1)
        row_more(t, "gamma"); t.p.keyboard.press("1")
        wait_for(lambda: t.p.evaluate("!!document.querySelector('.t-rename')"), 3, 0.05)
        t.p.keyboard.press("Control+A"); t.p.keyboard.type("delta"); t.p.keyboard.press("Enter")
        bar = wait_for(lambda: t.p.evaluate("document.getElementById('title').textContent") == "delta", 5, 0.1)
        out.append(("the bar follows", bool(bar), t.p.evaluate("document.getElementById('title').textContent")))
        row_more(t, "beta"); t.p.keyboard.press("2")   # Pin
        pinned = wait_for(lambda: (lambda l: len(l) > 1 and l[0] == "#Pinned" and l[1] == "beta [pin]")(t.p.evaluate(JS_LIST)), 5, 0.1)
        t.shot("cw16-pinned-en")
        t.p.evaluate("DNMain.look('ar', 'dark')"); t.p.wait_for_timeout(300)
        row_more(t, "beta")
        t.shot("cw16-menu-ar-dark")
        unpin_word = t.p.evaluate("[...document.querySelectorAll('#t-pop .dn-pick b')][1].textContent")
        t.p.keyboard.press("2")   # Unpin
        unpinned = wait_for(lambda: not any(x.startswith("#") and "المثبّتة" in x for x in t.p.evaluate(JS_LIST)), 5, 0.1)
        out.append(("pin first, then unpin", bool(pinned) and unpin_word == "ألغِ التثبيت" and bool(unpinned), t.p.evaluate(JS_LIST)))
    finally:
        t.close()
    report("CW16", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def cw17():
    """section 61: Delete with the note, Undo bringing it back; Delete of the open conversation opens a new one, Undo
    opens it again"""
    t = Talk()
    out = []
    try:
        t.ready()
        ids = make_convs(t, ["one", "two"])
        row_more(t, "one"); t.p.keyboard.press("6")   # Delete, after 65's Move
        gone = wait_for(lambda: "one" not in t.p.evaluate(JS_LIST), 5, 0.1)
        note = t.p.evaluate("(n => n.hidden ? '' : n.textContent)(document.getElementById('t-note'))")
        t.shot("cw17-binned-en")
        t.p.click("#t-note button")
        back = wait_for(lambda: "one" in t.p.evaluate(JS_LIST), 5, 0.1)
        out.append(("delete, the note, undo", bool(gone) and note.startswith("Moved to the bin") and bool(back), note))
        t.p.evaluate(f"DNTalk.open('{ids[1]}')")
        wait_for(lambda: t.p.evaluate("DNTalk.state().cur") == ids[1], 5, 0.1)
        row_more(t, "two"); t.p.keyboard.press("6")
        fresh = wait_for(lambda: t.p.evaluate("DNTalk.state().cur") is None and "two" not in t.p.evaluate(JS_LIST), 5, 0.1)
        binned = [c["conv"] for c in t.c.call("conv.list", {"bin": True})["r"]["convs"] if c.get("binned")]
        t.p.click("#t-note button")
        reopened = wait_for(lambda: t.p.evaluate("DNTalk.state().cur") == ids[1], 5, 0.1)
        out.append(("the open one: a new one, then undo opens it", bool(fresh) and ids[1] in binned and bool(reopened), binned))
    finally:
        t.close()
    report("CW17", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def cw18():
    """section 61: Export as Markdown and JSON to the test folder (the record's text in them, no part); a second export
    of the same name refused as exists and said"""
    d = tempdir("dn-save-")
    t = Talk(shell_extra=["--test-save-dir", d])
    out = []
    try:
        t.ready()
        t.ask("export me")
        ended(t)
        conv = t.p.evaluate("DNTalk.state().cur")
        title = t.p.evaluate("document.getElementById('title').textContent")
        row_more(t, title); t.p.keyboard.press("3")
        md_path = os.path.join(d, title + ".md")
        md = wait_for(lambda: os.path.exists(md_path) and open(md_path, encoding="utf-8").read(), 5, 0.1)
        note1 = t.p.evaluate("document.getElementById('t-note').textContent")
        row_more(t, title); t.p.keyboard.press("4")
        js_path = os.path.join(d, title + ".json")
        js = wait_for(lambda: os.path.exists(js_path) and json.load(open(js_path, encoding="utf-8")), 5, 0.1)
        ans = [r for r in t.records(conv) if r["t"] == "answer"]
        ok1 = bool(md) and "**You:** export me" in md and bool(ans) and ans[0]["text"] in md and note1.startswith("Saved")
        ok2 = bool(js) and js["conv"] == conv and not [r for r in js["records"] if r["t"] == "part"] and [r["t"] for r in js["records"]].count("answer") == 1
        out.append(("Markdown", ok1, md[:80] if md else None))
        out.append(("JSON", ok2, [r["t"] for r in js["records"]] if js else None))
        row_more(t, title); t.p.keyboard.press("3")
        said = wait_for(lambda: "already" in t.p.evaluate("document.getElementById('t-note').textContent"), 5, 0.1)
        out.append(("the same name again: refused and said", bool(said), t.p.evaluate("document.getElementById('t-note').textContent")))
    finally:
        t.close()
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    report("CW18", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


# ---- section 62: attachments, what was sent, continue
def files_in(d, spec):
    """spec: [(name, bytes)]: the files written in d; their full paths"""
    out = []
    for name, data in spec:
        f = os.path.join(d, name)
        with open(f, "wb") as fh:
            fh.write(data)
        out.append(f)
    return out


def chips(t):
    return t.p.evaluate("[...document.querySelectorAll('#t-atts .t-att > span')].map(e => e.textContent)")


def cw19():
    """two text files attached (one Arabic), a third removed before sending; the turn's record holds them; the bubble
    lists their names; What was sent shows the text and the attachments as AS-E5 joins them, and Copy gives it"""
    d = tempdir("dn-att-")
    t = Talk()
    try:
        t.ready()
        f = files_in(d, [("notes.txt", "first line\nsecond line\n".encode()), ("ملاحظة.md", "# عنوان\nنص عربي".encode("utf-8")),
                         ("drop.txt", b"to be removed")])
        t.p.set_input_files("#t-file", f)
        three = wait_for(lambda: chips(t) if len(chips(t)) == 3 else None, 5, 0.1)
        t.p.evaluate("[...document.querySelectorAll('#t-atts .t-att')].find(c => c.textContent.startsWith('drop.txt')).querySelector('button').click()")
        two = wait_for(lambda: chips(t) if len(chips(t)) == 2 else None, 3, 0.1)
        t.shot("cw19-chips-en")
        t.ask("read these")
        ended(t)
        turn = [r for r in t.records() if r["t"] == "turn"][0]
        rec_ok = turn["text"] == "read these" and turn["attachments"] == [{"name": "notes.txt", "text": "first line\nsecond line\n"}, {"name": "ملاحظة.md", "text": "# عنوان\nنص عربي"}]
        bubble = t.p.evaluate("[...document.querySelectorAll('#t-col .t-q .t-att > span')].map(e => e.textContent)")
        cleared = not chips(t)
        t.p.click("#t-col .t-qacts .t-act[aria-label='What was sent']")
        shown = wait_for(lambda: t.p.evaluate("(e => e ? e.textContent : null)(document.querySelector('#t-col .t-sent pre'))"), 3, 0.1)
        want = "read these\n\nnotes.txt:\nfirst line\nsecond line\n\n\nملاحظة.md:\n# عنوان\nنص عربي"
        t.shot("cw19-sent-en")
        t.p.click("#t-col .t-sent .t-act[aria-label='Copy']")
        copied = wait_for(lambda: t.p.evaluate("DNTalk.state().copied"), 3)
        ok = bool(three) and two == ["notes.txt", "ملاحظة.md"] and rec_ok and bubble == ["notes.txt", "ملاحظة.md"] and cleared and shown == want and copied == want
        report("CW19", ok, f"chips {three} then {two}; the record's attachments right {rec_ok}; the bubble's names {bubble}; the box emptied {cleared}; "
               f"what was sent the joined text {shown == want}; Copy it {copied == want}")
    finally:
        t.close()
        import shutil
        shutil.rmtree(d, ignore_errors=True)


def cw20():
    """a binary file refused with its line; a file over 64 KB refused; two files together over the limit: the second
    refused; in both languages"""
    d = tempdir("dn-att-")
    t = Talk()
    out = []
    try:
        t.ready()
        why = lambda: t.p.evaluate("(w => w.hidden ? '' : w.textContent)(document.getElementById('t-attwhy'))")
        f = files_in(d, [("pic.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"), ("big.txt", b"x" * 70000), ("a.txt", b"a" * 40000), ("b.txt", b"b" * 40000)])
        t.p.set_input_files("#t-file", f[0:1])
        w1 = wait_for(lambda: why() or None, 5, 0.1)
        out.append(("binary", w1 == "pic.png isn't a text file." and not chips(t), w1))
        t.p.set_input_files("#t-file", f[1:2])
        w2 = wait_for(lambda: (lambda w: w if "larger" in w else None)(why()), 5, 0.1)
        out.append(("over 64 KB", w2 == "big.txt is larger than 64 KB." and not chips(t), w2))
        t.p.set_input_files("#t-file", f[2:4])
        w3 = wait_for(lambda: (lambda w: w if "Together" in w else None)(why()), 5, 0.1)
        out.append(("together over the limit", w3 == "Together the files are longer than one question can carry." and chips(t) == ["a.txt"], (w3, chips(t))))
        t.shot("cw20-refused-en")
        t.p.evaluate("DNMain.look('ar', 'dark')")
        t.p.set_input_files("#t-file", f[0:1])
        w4 = wait_for(lambda: (lambda w: w if "ليس" in w else None)(why()), 5, 0.1)
        t.shot("cw20-refused-ar-dark")
        out.append(("Arabic", w4 == "pic.png ليس ملفًا نصيًا.", w4))
    finally:
        t.close()
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    report("CW20", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def cw21():
    """section 64 (CT-E4): Stop, then Continue: the same answer grows in its place, no second turn; its words the
    stopped text and more"""
    t = Talk("slow")
    try:
        t.ready()
        t.ask("a long one")
        wait_for(lambda: len((t.p.evaluate("DNTalk.state().live") or {}).get("text") or "") > 6, 10, 0.05)
        t.p.click("#t-send")
        ended(t)
        stopped_text = t.text_shown()[-1]
        cont = wait_for(lambda: t.p.evaluate("(b => b ? b.textContent : null)(document.querySelector('#t-col .t-cont'))"), 5, 0.1)
        t.shot("cw21-continue-en")
        t.p.click("#t-col .t-cont")
        wait_for(lambda: t.p.evaluate("!!(DNTalk.state().live && DNTalk.state().live.open)"), 5, 0.05)
        grew = wait_for(lambda: len((t.p.evaluate("DNTalk.state().live") or {}).get("text") or "") > len(stopped_text) + 6, 10, 0.05)
        answers_shown = t.p.evaluate("document.querySelectorAll('#t-col .t-answer').length")
        t.p.click("#t-send")
        ended(t)
        recs = t.records()
        turns = [r for r in recs if r["t"] == "turn"]
        repl = [r for r in recs if r["t"] == "answer" and r.get("replaces")]
        shown = t.text_shown()
        ok = (cont == "Continue" and bool(grew) and answers_shown == 1 and len(turns) == 1 and bool(repl) and shown and shown[-1] == repl[-1]["text"]
              and shown[-1].startswith(stopped_text) and len(shown[-1]) > len(stopped_text))
        report("CW21", ok, f"the button {cont!r}; grew in its place {bool(grew)} (answers drawn {answers_shown}); turns {len(turns)}; "
               f"a replacing record {bool(repl)}; shown the replacement's text {bool(shown) and bool(repl) and shown[-1] == repl[-1]['text']}")
    finally:
        t.close()


def cw40():
    """section 134 (CR-E4): Stop, the head closed, then Continue: the same answer grows in its place from a head opened
    again; no second turn, no "Continue." turn"""
    t = Talk("slow", edit=TA.head_as())
    try:
        t.ready()
        t.ask("a long one")
        wait_for(lambda: len((t.p.evaluate("DNTalk.state().live") or {}).get("text") or "") > 6, 10, 0.05)
        t.p.click("#t-send")
        ended(t)
        stopped_text = t.text_shown()[-1]
        conv = t.p.evaluate("DNTalk.state().cur")
        t.c.call("conv.move", {"conv": conv, "project": ""})   # closes the waiting head (section 65)
        gone = wait_for(lambda: not TA.head_children(t.c), 10)
        n0 = len(TA.opens(t.e))
        wait_for(lambda: t.p.evaluate("(b => !!b && !b.disabled)(document.querySelector('#t-col .t-cont'))"), 5, 0.1)
        t.p.click("#t-col .t-cont")
        grew = wait_for(lambda: len((t.p.evaluate("DNTalk.state().live") or {}).get("text") or "") > len(stopped_text) + 6, 30, 0.05)
        answers_shown = t.p.evaluate("document.querySelectorAll('#t-col .t-answer').length")
        t.shot("cw40-continued-en")
        t.p.click("#t-send")
        ended(t)
        recs = t.records()
        turns = [r for r in recs if r["t"] == "turn"]
        repl = [r for r in recs if r["t"] == "answer" and r.get("replaces")]
        shown = t.text_shown()
        o = TA.opens(t.e)
        marks = [x.get("stopped") for x in (o[-1].get("resume") or [])] if o else []
        ok = (bool(gone) and bool(grew) and answers_shown == 1 and len(turns) == 1 and bool(repl) and shown and shown[-1] == repl[-1]["text"]
              and shown[-1].startswith(stopped_text) and len(shown[-1]) > len(stopped_text) and len(o) == n0 + 1 and marks == [True])
        report("CW40", ok, f"the head closed {bool(gone)}; Continue: grew in its place {bool(grew)} (answers drawn {answers_shown}); turns {len(turns)}; one open more {len(o) == n0 + 1}, "
               f"its resume's marks {marks}; a replacing record {bool(repl)}; shown the replacement's text {bool(shown) and bool(repl) and shown[-1] == repl[-1]['text']}")
    finally:
        t.close()


# ---- section 65: projects in the window
JS_PJ = r"""() => [...document.querySelectorAll('.m-rows > *')].map(e => e.dataset.g === 'projects' ? '#P' : e.classList.contains('t-newpj') ? '+' :
  e.classList.contains('dn-group') ? '#' + e.textContent : (e.querySelector('.t-pjicon') ? 'P:' : (e.classList.contains('t-sub') ? '  ' : '')) + ((e.querySelector('.dn-row span') || {}).textContent || '(editing)'))"""


def cw22():
    """a project made from the list (named in its row), its page: instructions saved on leaving the field and counted; a
    question asked from the page makes a conversation in it, listed under the project and not under Today, the column
    naming it; in both languages, day and night"""
    t = Talk()
    out = []
    try:
        t.ready()
        t.p.click(".m-rows .t-newpj")
        wait_for(lambda: t.p.evaluate("!!document.querySelector('.m-rows .t-rename')"), 5, 0.05)
        t.p.keyboard.press("Control+A"); t.p.keyboard.type("Research"); t.p.keyboard.press("Enter")
        named = wait_for(lambda: (lambda l: l if "P:Research" in l else None)(t.p.evaluate(JS_PJ)), 5, 0.1)
        page = wait_for(lambda: t.p.evaluate("(h => h ? h.textContent : null)(document.querySelector('#t-col .t-pj h1'))"), 5, 0.1)
        out.append(("made and named; its page", bool(named) and page == "Research", (named, page)))
        t.p.fill("#t-pjin", "Answer in two lines.")
        t.p.click("#t-in")   # leaving the field saves it
        saved = wait_for(lambda: (lambda l: l and l[0]["instructions"] == "Answer in two lines.")(t.c.call("project.list")["r"]["projects"]), 5, 0.1)
        count = t.p.evaluate("document.querySelector('#t-col .t-pj small').textContent")
        out.append(("instructions saved, counted", bool(saved) and count == "20 of 8,192", count))
        t.shot("cw22-project-en")
        t.ask("first in the project")
        ended(t)
        pid = t.c.call("project.list")["r"]["projects"][0]["id"]
        cv = t.p.evaluate("DNTalk.state().cur")
        inproj = [c for c in t.c.call("conv.list")["r"]["convs"] if c["conv"] == cv]
        lst = t.p.evaluate(JS_PJ)
        col = t.p.evaluate("[!document.getElementById('sd-proj-sec').hidden, document.getElementById('sd-proj').textContent]")
        out.append(("the conversation in it, under it in the list, the column", bool(inproj) and inproj[0]["project"] == pid and "  first in the project" in lst and "#Today" not in lst and col == [True, "Research"], (lst, col)))
        t.shot("cw22-conv-en")
        t.p.evaluate("DNMain.look('ar', 'dark')"); t.p.wait_for_timeout(300)
        t.p.click(".m-rows .t-row:has(.t-pjicon) .dn-row")
        wait_for(lambda: t.p.evaluate("!!document.querySelector('#t-col .t-pj')"), 5, 0.1)
        t.shot("cw22-project-ar-dark")
        lbl = t.p.evaluate("document.querySelector('#t-col .t-pj .t-k').textContent")
        out.append(("Arabic", lbl == "تعليمات لكل محادثة في هذا المشروع", lbl))
    finally:
        t.close()
    report("CW22", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


def cw23():
    """Move to project from a conversation's More menu, then back to No project; the project deleted from its own menu,
    its conversations kept"""
    t = Talk()
    out = []
    try:
        t.ready()
        pid = t.c.call("project.new", {"name": "Garden"})["r"]["id"]
        cv = t.c.call("conv.new", {"model": TA.MODEL, "reach": "mine", "title": "loose one"})["r"]["conv"]
        t.p.evaluate("DNTalk.engine('up')")
        wait_for(lambda: "loose one" in t.p.evaluate(JS_PJ), 5, 0.1)
        names = row_more(t, "loose one")
        out.append(("the menu has Move to project", names and "Move to project" in names, names))
        t.p.keyboard.press(str(names.index("Move to project") + 1))
        sub = wait_for(lambda: t.p.evaluate("(p => p.hidden ? null : [...p.querySelectorAll('.dn-pick')].map(r => [r.querySelector('b').textContent, r.getAttribute('aria-checked')]))(document.getElementById('t-pop'))"), 3, 0.05)
        t.shot("cw23-move-en")
        out.append(("its rows", sub == [["No project", "true"], ["Garden", "false"]], sub))
        t.p.keyboard.press("2")
        moved = wait_for(lambda: [c for c in t.c.call("conv.list")["r"]["convs"] if c["conv"] == cv][0]["project"] == pid, 5, 0.1)
        t.p.evaluate(f"DNTalk.open('{cv}')")
        wait_for(lambda: t.p.evaluate("DNTalk.state().cur") == cv, 5, 0.1)
        under = wait_for(lambda: "  loose one" in t.p.evaluate(JS_PJ), 5, 0.1)
        out.append(("moved in, listed under it", bool(moved) and bool(under), t.p.evaluate(JS_PJ)))
        t.p.evaluate("""() => { const r = [...document.querySelectorAll('.m-rows .t-row')].find(x => x.querySelector('.t-pjicon')); r.querySelector('.t-more').click(); }""")
        wait_for(lambda: t.p.evaluate("!document.getElementById('t-pop').hidden"), 3, 0.05)
        t.p.keyboard.press("2")   # Delete the project
        gone = wait_for(lambda: t.c.call("project.list")["r"]["projects"] == [], 5, 0.1)
        kept = [c for c in t.c.call("conv.list")["r"]["convs"] if c["conv"] == cv]
        back = wait_for(lambda: "loose one" in t.p.evaluate(JS_LIST), 5, 0.1)
        out.append(("the project deleted, the conversation kept and back in the list", bool(gone) and bool(kept) and bool(back), t.p.evaluate(JS_LIST)))
    finally:
        t.close()
    report("CW23", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))


TESTS = {"CW1": cw1, "CW2": cw2, "CW3": cw3, "CW4": cw4, "CW5": cw5, "CW6": cw6, "CW7": cw7, "CW8": cw8, "CW9": cw9, "CW10": cw10, "CW11": cw11, "CW12": cw12, "CW13": cw13, "CW14": cw14, "CW15": cw15, "CW16": cw16, "CW17": cw17, "CW18": cw18, "CW19": cw19, "CW20": cw20, "CW21": cw21, "CW22": cw22, "CW23": cw23, "CW40": cw40}

# ---------------------------------------------------------------- section 160 (P149): written, not run
def net_file(t, state, last=0):
    """the node's own file of the models' states (directory-spec 12.4), as the node writes it"""
    dd = os.path.join(t.e.data, "D"); os.makedirs(dd, exist_ok=True)
    p = os.path.join(dd, "models.status")
    with open(p + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"model": TA.MODEL[:32], "state": state, "since": 1700000000, "last_available": last}) + "\n")
    os.replace(p + ".tmp", p)


JS_MODEL_LINES = "() => { const p = document.getElementById('t-pop'); return p.hidden ? null : [...p.querySelectorAll('.dn-pick')].map(r => (r.querySelector('small') || {}).textContent || ''); }"


def mw98():
    """160.3: the model picker's line under a model by the node's word, in both languages: slow, on a single computer,
    not available with the time it last worked, not known; nothing while it is available. (The greyed row needs a second
    model in the catalogue and the box's line a model whose answer needs other computers: test_ask.py AS66 holds the
    refusal itself)"""
    want = {"SLOW": ("far or slow", "بعيدة أو بطيئة"), "AT_RISK": ("on a single computer", "على جهاز واحد فقط"),
            "NOT_AVAILABLE": ("Not available now", "غير متاح الآن"), "UNKNOWN": ("can't tell yet", "لم يتضح بعد"), "AVAILABLE": ("", "")}
    out = []
    t = Talk(catalogue=[(TA.MODEL, "A test model")])   # P157b: the model in the catalogue (cat_release), as every model a member runs is
    try:
        t.ready()
        for st, (en, ar) in want.items():
            net_file(t, st, 1700000100 if st == "NOT_AVAILABLE" else 0)
            word = st.lower()
            wait_for(lambda: [m for m in t.c.call("model.list")["r"] if m.get("net") == word], 10, 0.3)
            for lang, frag in (("en", en), ("ar", ar)):
                t.p.evaluate(f"DNMain.look('{lang}', 'light')")
                t.p.evaluate("DNTalk.show && DNTalk.show()")
                t.p.wait_for_timeout(600)
                t.p.click("#t-model")
                lines = wait_for(lambda: t.p.evaluate(JS_MODEL_LINES), 3, 0.05) or []
                if st == "NOT_AVAILABLE":
                    t.shot(f"mw98-off-{lang}")
                t.p.keyboard.press("Escape")
                good = (lines and not any(lines)) if not frag else any(frag in x for x in lines)
                if st == "NOT_AVAILABLE":
                    good = good and any(("It last worked on" if lang == "en" else "آخر مرة عمل فيها") in x for x in lines)
                out.append((f"{st} {lang}", bool(good), lines))
    finally:
        t.close()
    report("MW98", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT as said'} {d}" for n, ok, d in out))


TESTS.update({"MW98": mw98})


# ---- section 160.3's two cases left by round P149 (round P150, 166.2). Written, not run
M2 = "cd34ab12" * 8   # a second model of the suite's own, with the first one's runs
JS_MODEL_ROWS = ("() => { const p = document.getElementById('t-pop'); return p.hidden ? null : [...p.querySelectorAll('.dn-pick')].map(r => ({ name: (r.querySelector('b') || r).textContent, "
                 "off: r.getAttribute('aria-disabled') === 'true', line: (r.querySelector('small') || {}).textContent || '' })); }")


def net_lines(t, states):
    """the node's file with a line a model ({model: (state, last_available)}), as the node writes it"""
    dd = os.path.join(t.e.data, "D"); os.makedirs(dd, exist_ok=True)
    p = os.path.join(dd, "models.status")
    with open(p + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        for m, (st, last) in states.items():
            f.write(json.dumps({"model": m[:32], "state": st, "since": 1700000000, "last_available": last}) + "\n")
    os.replace(p + ".tmp", p)


def mw99():
    """160.3: with two models in the catalogue, the one that is not available and is not the chosen one is greyed in the
    picker: it carries its line, cannot be picked by a click, and the chosen model stays; back to available it can be
    picked again"""
    t = Talk(runs=list(TA.RUNS) + [dict(r, model=M2, name="A second test model") for r in TA.RUNS],
             catalogue=[(TA.MODEL, "A test model"), (M2, "A second test model")])   # P157b: --test-runs lists no model in model.list (cat_release)
    try:
        t.ready()
        two = wait_for(lambda: len(t.c.call("model.list")["r"]) == 2, 10, 0.3)
        net_lines(t, {TA.MODEL: ("AVAILABLE", 0), M2: ("NOT_AVAILABLE", 1700000100)})
        wait_for(lambda: [m for m in t.c.call("model.list")["r"] if m.get("id") == M2 and m.get("net") == "not_available"], 10, 0.3)
        t.p.evaluate("DNTalk.show && DNTalk.show()")
        t.p.wait_for_timeout(600)
        was = t.p.evaluate("DNTalk.state().model")
        t.p.click("#t-model")
        rows = wait_for(lambda: t.p.evaluate(JS_MODEL_ROWS), 3, 0.05) or []
        t.shot("mw99-greyed")
        off = [r for r in rows if r["off"]]
        t.p.evaluate("(() => { const r = [...document.querySelectorAll('#t-pop .dn-pick')].filter(x => x.getAttribute('aria-disabled') === 'true')[0]; if (r) r.click(); })()")
        t.p.wait_for_timeout(400)
        stays = t.p.evaluate("DNTalk.state().model") == was == TA.MODEL
        t.p.keyboard.press("Escape")
        net_lines(t, {TA.MODEL: ("AVAILABLE", 0), M2: ("AVAILABLE", 0)})
        wait_for(lambda: [m for m in t.c.call("model.list")["r"] if m.get("id") == M2 and m.get("net") == "available"], 10, 0.3)
        t.p.evaluate("DNTalk.show && DNTalk.show()")
        t.p.wait_for_timeout(600)
        t.p.click("#t-model")
        rows2 = wait_for(lambda: t.p.evaluate(JS_MODEL_ROWS), 3, 0.05) or []
        t.p.keyboard.press("Escape")
        ok = (bool(two) and len(rows) == 2 and len(off) == 1 and "Not available now" in off[0]["line"] and "It last worked on" in off[0]["line"] and stays
              and len(rows2) == 2 and not any(r["off"] for r in rows2) and not any(r["line"] for r in rows2))
    finally:
        t.close()
    report("MW99", ok, f"two models {bool(two)}; the picker's rows {[(r['off'], r['line'][:40]) for r in rows]}; a click on the greyed row leaves the chosen model {stays}; available again: {[(r['off'], r['line']) for r in rows2]} (160.3)")


def mw100():
    """160.3: a model whose answer needs other computers, and the node's word that it is not available: the box says so
    in words in the place of its hint, nothing is sent, and the box opens by itself when the model is back"""
    t = Talk(head="choose", pre=TA.partly_files, catalogue=[(TA.MODEL, "A test model")])   # P157b: model.net comes for a catalogue model alone (cat_release)
    try:
        fits = t.ready(60)
        net_file(t, "NOT_AVAILABLE", 1700000100)
        off = wait_for(lambda: t.p.evaluate("DNTalk.state().why") == "netoff", 15, 0.3)
        said = {}
        for lang in ("en", "ar"):
            t.p.evaluate(f"DNMain.look('{lang}', 'light')")
            t.p.wait_for_timeout(600)
            said[lang] = t.p.evaluate("[...document.querySelectorAll('#place-talk .t-why')].map(e => e.textContent)") == [t.p.evaluate("DNWords('tk.why.netoff')")]
            t.shot(f"mw100-netoff-{lang}")
        t.p.evaluate("DNMain.look('en', 'light')")
        shut = t.p.evaluate("(() => { const b = document.querySelector('#t-send'); return !b || b.disabled; })()")
        n0 = len(t.records())
        net_file(t, "AVAILABLE")
        back = wait_for(lambda: t.p.evaluate("DNTalk.state().why") is None, 12, 0.3)
        gone = t.p.evaluate("document.querySelectorAll('#place-talk .t-why').length") == 0
        ok = bool(fits) and bool(off) and said.get("en") and said.get("ar") and shut and n0 == 0 and bool(back) and gone
    finally:
        t.close()
    report("MW100", bool(ok), f"ready {bool(fits)}; not available: the box's line in both languages {said}, Send shut {shut}, nothing recorded {n0 == 0}; available again: the box opens by itself {bool(back)}, the line gone {gone} (160.3)")


TESTS.update({"MW99": mw99, "MW100": mw100})

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
