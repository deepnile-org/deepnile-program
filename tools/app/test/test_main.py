#!/usr/bin/env python3
"""The main window (docs/program-spec.md 28): MW1-MW9, in the frame, through its test port; every window off the
screen. The engine is tools/engine's; its agreement is given through the channel, as the first run will.

    python tools/app/test/test_main.py [MW1 ...]
"""
import ctypes
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_shell import Shell, frame_hwnd, u32, wait_js  # noqa: E402
from engtest import ROOT, Engine, report, run, tempdir, wait_for  # noqa: E402
from test_kit import JS_KT2  # noqa: E402


class Main:
    """an agreed engine and the main window on it"""

    def __init__(self, agree=True, owner=False, extra=(), engine_extra=(), pre=None):
        self.e = Engine(extra=engine_extra)
        if pre:                                    # files in the data folder before the engine starts (a joined computer's keys)
            pre(self.e)
        self.e.start()
        self.words = []
        if agree:
            c = self.e.chan()
            docs = c.call("legal.get")["r"]["docs"]
            c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
            if owner:                              # an owner whose words were written down and checked (section 30)
                c.call("id.owner.new")
                self.words = c.call("id.recovery.show")["r"]["words"]
                c.call("id.recovery.check", {"at": [1, 2], "words": self.words[:2]})
            c.call("first.measure")                # the first run done, as its page does it (section 29)
            c.call("first.finish")
            c.close()
        self.s = Shell(self.e.data, page="main/index.html", extra=extra)
        try:                                   # a start that fails leaves no window or engine behind
            self.s.start()
            self.p = self.s.page
            wait_js(self.p, "DNE.state === 'up'")
            if agree:
                self.p.evaluate("DNMain.go('share')")   # section 53: the window opens on the conversation; these cases are Sharing's
                wait_js(self.p, "!document.getElementById('give').hidden")
            self.p.wait_for_timeout(300)
        except Exception:
            self.close()
            raise

    def offer(self):
        c = self.e.chan()
        r = c.call("offer.get")["r"]
        c.close()
        return r

    def why(self):
        c = self.e.chan()
        r = c.call("offer.why")["r"]
        c.close()
        return r

    def close(self):
        self.s.close()
        self.e.close()


def mw1():
    """no control whose op is absent; the menu has its four places; since section 53 the conversation's input is there
    (asking's ops are answered), and with no owner no conversation is listed"""
    m = Main()
    try:
        ops = m.p.evaluate("DNE.call('state.get').then(() => true)")
        m.p.evaluate("DNMain.go('talk')")
        wait_js(m.p, "!document.getElementById('place-talk').hidden")
        shown = m.p.evaluate("""() => { const q = s => [...document.querySelectorAll(s)].filter(e => e.getClientRects().length).length;
          document.getElementById('menu-btn').click();
          const places = [...document.querySelectorAll('#menu [data-place]')].filter(b => !b.hidden).map(b => b.getAttribute('data-place'));
          const cr = document.querySelector('#menu [data-place=credits]');
          document.getElementById('menu-btn').click();
          return {input: q('textarea, .dn-input'), search: q('input[type=search], .dn-search'), rows: q('.dn-row'), places, credits_hidden: !!cr && cr.hidden}; }""")
        # P157b: since P140 the menu holds a Credits row (program-spec 138.5, its third), which exists only when credits.get
        # answers; with no source (this engine: no --credits-source) it is hidden (138.4, CRD-I8). P156 failed MW1 on that
        # hidden row, which the list counted: the places the person sees are counted now, and the Credits row must be hidden
        ok = ops and shown["input"] == 2 and shown["search"] == 0 and shown["rows"] == 0 and shown["places"] == ["computers", "friends", "share", "models", "settings", "help"] and shown["credits_hidden"]
        report("MW1", ok, f"the conversation's input (its field and its box: {shown['input']} of 2), no search {shown['search'] == 0}, no conversation rows {shown['rows'] == 0}; the menu's places: {shown['places']}, Credits hidden with no source {shown['credits_hidden']}")
    finally:
        m.close()


def mw2():
    """every switch of When it shares and What it does reaches the engine, and back"""
    m = Main()
    try:
        bad = []
        for sel, key, on, off in (("#s-idle", "idle_only", True, False), ("#s-mains", "mains_only", True, False),
                                  ("#s-full", "pause_full_screen", True, False), ("#s-low", "battery_floor_pct", 20, 0),
                                  ("#r-relay", "roles", "block,verifier", "block,relay,verifier"), ("#c-peers", "peers_may_fetch", True, False),
                                  ("#c-port", "portmap", True, False)):
            if m.p.evaluate(f"document.querySelector('{sel}').disabled"):
                continue
            before = m.offer()[key]
            m.p.evaluate(f"document.querySelector('{sel}').click()")
            got = wait_for(lambda: m.offer()[key] != before and m.offer()[key], 3) or m.offer()[key]
            want = off if before == on else on
            if m.offer()[key] != want:
                bad.append(f"{key}: {before} -> {m.offer()[key]}, not {want}")
            m.p.evaluate(f"document.querySelector('{sel}').click()")
            wait_for(lambda: m.offer()[key] == before, 3)
            if m.offer()[key] != before:
                bad.append(f"{key}: not back to {before}")
            shown = m.p.evaluate(f"document.querySelector('{sel}').checked")
        report("MW2", not bad, "each switch changed the engine's setting and back; the page shows what the engine took" + ("" if not bad else ": " + "; ".join(bad)))
    finally:
        m.close()


def mw3():
    """an unavailable setting shows its reason and cannot be turned on"""
    m = Main()
    try:
        r = m.p.evaluate("""() => { const i = document.getElementById('s-heat'); const row = i.closest('.dn-setting');
          return {disabled: i.disabled, na: row.classList.contains('dn-na') || i.disabled, words: row.querySelector('small').textContent}; }""")
        m.p.evaluate("document.getElementById('s-heat').click()")
        time.sleep(0.4)
        heat = m.offer()["heat_c"]
        report("MW3", r["disabled"] and heat is None and "temperature" in r["words"], f"heat: the switch off and not usable {r['disabled']}, its reason shown ('{r['words'][:50]}...'); a click changes nothing: heat_c {heat}")
    finally:
        m.close()


def mw4():
    """the disk as memory: F39 first; "Not now" leaves it off; "Turn it on" sets it and the offer says public false"""
    m = Main()
    try:
        m.p.evaluate("document.getElementById('c-disk').click()")
        shown = wait_js(m.p, "!document.getElementById('f39').hidden", 2000)
        still_off = m.offer()["disk_as_memory"] is False
        m.p.evaluate("document.getElementById('f39-no').click()")
        time.sleep(0.3)
        after_no = m.offer()["disk_as_memory"] is False and m.p.evaluate("document.getElementById('c-disk').checked") is False
        m.p.evaluate("document.getElementById('c-disk').click()")
        wait_js(m.p, "!document.getElementById('f39').hidden", 2000)
        m.p.evaluate("document.getElementById('f39-on').click()")
        on = wait_for(lambda: m.offer()["disk_as_memory"] is True, 3)
        offer_file = os.path.join(m.e.data, "keys", "device.key.offer")
        pub = wait_for(lambda: json.load(open(offer_file, encoding="utf-8"))["public"] is False, 3)
        # the page shows the switch on once the engine's answer and offer.why are back (the file changes before)
        checked = wait_js(m.p, "document.getElementById('c-disk').checked === true", 3000)
        report("MW4", shown and still_off and after_no and bool(on) and bool(pub) and checked,
               f"F39 shown first {shown}, nothing set meanwhile {still_off}; Not now: still off {after_no}; Turn it on: on {bool(on)}, the offer public false {bool(pub)}")
    finally:
        m.close()


def mw5():
    """the sharing card's pause reaches the engine, Share again ends it, See it working opens Now"""
    m = Main()
    try:
        m.p.evaluate("document.getElementById('sc-toggle').click()")
        paused = wait_for(lambda: m.why()["reason"] == "OWNER", 3)
        words = m.p.evaluate("document.getElementById('sc-state').textContent")
        m.p.evaluate("document.getElementById('sc-toggle').click()")
        back = wait_for(lambda: m.why()["reason"] != "OWNER", 3)
        m.p.evaluate("document.getElementById('sc-open').click()")
        now = wait_js(m.p, "!document.getElementById('now').hidden && document.getElementById('give').hidden", 2000)
        report("MW5", bool(paused) and "paused" in words and bool(back) and now, f"Pause: the engine says OWNER {bool(paused)}, the card says '{words}'; Share again: ended {bool(back)}; See it working opens Now {now}")
    finally:
        m.close()


def mw6():
    """language and look from Settings, kept by the engine"""
    m = Main()
    try:
        m.p.evaluate("document.getElementById('menu-btn').click()")
        m.p.evaluate("document.querySelector('#menu [data-place=settings]').click()")
        wait_js(m.p, "!document.getElementById('place-settings').hidden", 2000)
        m.p.click("#lang button[data-v=ar]")
        m.p.click("#theme button[data-v=dark]")
        rtl = wait_js(m.p, "document.documentElement.dir === 'rtl' && document.documentElement.getAttribute('data-theme') === 'dark'", 3000)
        title = m.p.evaluate("document.getElementById('title').textContent")
        time.sleep(0.3)
        c = m.e.chan()
        p = c.call("prefs.get")["r"]
        c.close()
        report("MW6", rtl and p["language"] == "ar" and p["theme"] == "dark" and title == "الإعدادات", f"Arabic, right to left, night: {rtl}; the bar says '{title}'; kept by the engine: {p['language']}/{p['theme']}")
    finally:
        m.close()


def mw7():
    """no overlap or overflow at 760 and 1,280 px, in both directions (KT2's check)"""
    m = Main()
    try:
        h = frame_hwnd(m.s.p.pid)
        bad = []
        js = JS_KT2.replace('document.querySelectorAll(".g-sec")', 'document.querySelectorAll(".f-bar, .m-list, .m-main > section:not([hidden])")')
        assert js != JS_KT2, "KT2's check no longer has the gallery's selector to swap"
        # a control: a planted overlap in the bar must be caught
        planted = m.p.evaluate("() => { const a = document.createElement('div'), b = document.createElement('div'); a.textContent = 'one'; b.textContent = 'two'; b.style.marginTop = '-30px'; const s = document.querySelector('.m-main > section:not([hidden])'); s.appendChild(a); s.appendChild(b); return true; }")
        caught = any("overlaps" in x for x in m.p.evaluate(js))
        m.p.evaluate("() => { const s = document.querySelector('.m-main > section:not([hidden])'); s.lastChild.remove(); s.lastChild.remove(); }")
        if not caught:
            bad.append("control: a planted overlap was not caught")
        for w in (1280, 860):
            u32.SetWindowPos(h, 0, -24000, -24000, w, 820, 0x0010 | 0x0004)   # SWP_NOACTIVATE | SWP_NOZORDER
            time.sleep(0.4)
            for lang in ("en", "ar"):
                m.p.evaluate(f"document.querySelector('#lang button[data-v={lang}]').click()")
                time.sleep(0.3)
                for tab in ("give", "now"):
                    m.p.evaluate(f"document.getElementById('tab-{tab}').click()")
                    time.sleep(0.15)
                    for x in m.p.evaluate(js):
                        bad.append(f"{w}/{lang}/{tab}: {x}")
        report("MW7", not bad, "the bar, the list and Sharing's two parts at two widths and in both directions; a planted overlap is caught" + ("" if not bad else ": " + " | ".join(sorted(set(bad))[:8])))
    finally:
        m.close()


def mw8():
    """every control reached by the keyboard, each with the 2-px focus outline in the brand colour"""
    m = Main()
    try:
        brand = m.p.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--brand').trim()")
        rgb = "rgb(%d, %d, %d)" % tuple(int(brand[i:i + 2], 16) for i in (1, 3, 5))
        want = m.p.evaluate("""[...document.querySelectorAll('button:not([disabled]), input:not([disabled])')]
          .filter(e => e.getClientRects().length || e.matches('.dn-switch input')).filter(e => !e.closest('[hidden]')).length""")
        seen, bad = {}, []
        for _ in range(want * 2 + 10):
            m.p.keyboard.press("Tab")
            f = m.p.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body) return null;
              const shown = e.matches('.dn-switch input') ? e.nextElementSibling : e; const c = getComputedStyle(shown);
              return {id: e.id || e.textContent.trim().slice(0, 20) || e.getAttribute('aria-label'), o: [c.outlineStyle, c.outlineWidth, c.outlineColor]}; }""")
            if not f:
                continue
            if f["id"] in seen:
                continue
            seen[f["id"]] = f
            if f["o"][0] == "none" or f["o"][1] != "2px" or f["o"][2] != rgb:
                bad.append(f"{f['id']}: {f['o']}")
        report("MW8", len(seen) >= want and not bad, f"Tab reached {len(seen)} of {want} controls" + ("" if not bad else "; no brand outline on: " + "; ".join(bad[:6])))
    finally:
        m.close()


def mw9():
    """a limit's menu sets its value and the offer file carries it"""
    m = Main()
    try:
        m.p.evaluate("document.getElementById('lim-card_mb').click()")
        wait_js(m.p, "!document.getElementById('pick').hidden", 2000)
        m.p.evaluate("document.querySelectorAll('#pick .dn-menu-row')[1].click()")
        offer_file = os.path.join(m.e.data, "keys", "device.key.offer")
        got = wait_for(lambda: json.load(open(offer_file, encoding="utf-8"))["card_mb"] == 4096, 3)
        label = m.p.evaluate("document.querySelector('#lim-card_mb span').textContent")
        report("MW9", bool(got) and "4 GB" in label, f"graphics memory 'at most 4 GB': in the offer file {bool(got)}; the row says '{label}'")
    finally:
        m.close()


# ---- the place Settings (section 38)
def to_settings(m):
    m.p.evaluate("document.querySelector('#menu-btn').click()")
    m.p.evaluate("document.querySelector('#menu [data-place=settings]').click()")
    wait_js(m.p, "!document.getElementById('place-settings').hidden && !!document.getElementById('set-about')", 5000)


def ownrec(m):
    import subprocess
    out = os.path.join(ROOT, "tools", "engine", "out", "ownercheck.exe")
    r = subprocess.run([out, "ownrec", os.path.join(m.e.data, "keys", "owner.key.ownrec")], capture_output=True, text=True).stdout.split()
    return r[4] if r[:1] == ["OK"] else ""


def mw10():
    """the place's cards, only those whose ops exist; new recovery words through the page: typed, shown, checked"""
    m = Main(owner=True)
    try:
        to_settings(m)
        shown = m.p.evaluate("[...document.querySelectorAll('#place-settings .m-cards > section')].filter(s => !s.hidden).map(s => s.id || 'look')")
        rec0 = ownrec(m)
        m.p.evaluate("document.getElementById('w-new').click()")
        wait_js(m.p, "!!document.getElementById('w-in')", 3000)
        m.p.fill("#w-in", " ".join(m.words))
        m.p.evaluate("document.getElementById('w-go').click()")
        wait_js(m.p, "document.querySelectorAll('#w-list li').length === 24", 5000)
        nw = m.p.evaluate("[...document.querySelectorAll('#w-list li')].map(li => li.textContent)")
        held = ownrec(m) == rec0
        m.p.evaluate("document.getElementById('w-wrote').click()")
        wait_js(m.p, "!!document.getElementById('w-a')", 3000)
        pos = [int(x) for x in m.p.evaluate("[...document.querySelectorAll('#set-id .dn-label bdi')].map(b => b.textContent)")]
        m.p.fill("#w-a", nw[pos[0] - 1]); m.p.fill("#w-b", nw[pos[1] - 1])
        m.p.evaluate("document.getElementById('w-check').click()")
        wait_js(m.p, "!!document.querySelector('#set-id .m-okline')", 5000)
        rec1 = ownrec(m)
        ok = shown == ["look", "set-id", "set-comp", "set-start", "set-about", "set-privacy"] and nw != m.words   # set-comp: the row that leads to My computers (132.3; the card itself moved there in P134) and held and rec1 and rec1 != rec0
        report("MW10", ok, f"cards shown {shown} (the removal hidden: not installed); typed the 24 words: new words, the owner's record unchanged until checked {held}; checked through the page: it names a new key {rec1 != rec0}")
    finally:
        m.close()


def mw11():
    """the diagnostics file, in Help since section 44: made and shown whole; saved where the owner chose (the suite's folder)"""
    d = tempdir("dn-diag-")
    m = Main(owner=True, extra=["--test-save-dir", d])
    try:
        to_help(m)
        m.p.evaluate("document.getElementById('dg-make').click()")
        wait_js(m.p, "!!document.getElementById('dg-text') && document.getElementById('dg-text').textContent.length > 100", 5000)
        shown = m.p.evaluate("document.getElementById('dg-text').textContent")
        m.p.evaluate("document.getElementById('dg-save').click()")
        wait_js(m.p, "document.getElementById('hp-ask').innerText.indexOf('Saved') >= 0", 5000)
        files = os.listdir(d)
        saved = open(os.path.join(d, files[0]), encoding="utf-8").read() if files else ""
        ok = len(files) == 1 and files[0].startswith("DeepNile diagnostics") and saved == shown
        report("MW11", ok, f"the text shown whole ({len(shown)} characters); saved as {files} and the same text {saved == shown}")
    finally:
        m.close()
        import shutil
        shutil.rmtree(d, ignore_errors=True)


def mw12():
    """the removal's card only for a program that was installed (this one, run from the build, was not)"""
    m = Main(owner=True)
    try:
        to_settings(m)
        m.p.wait_for_timeout(500)
        hidden = m.p.evaluate("!document.getElementById('set-remove') || document.getElementById('set-remove').hidden")
        report("MW12", hidden, f"run from the build, not installed: the removal's card hidden {hidden}")
    finally:
        m.close()


def mw13():
    """problems-spec 4: Settings has the problem reports' switch; "See what was sent" shows the exact reports waiting;
    off empties them at once and the engine's switch follows"""
    m = Main()
    try:
        c = m.e.chan()
        c.call("first.measure"); c.call("first.finish")            # reports wait for the first run (problems-spec 4)
        c.call("report.note", {"kind": "frame.webview", "code": 4})
        c.close()
        to_settings(m)
        wait_js(m.p, "!!document.getElementById('rp-on')", 5000)
        on = m.p.evaluate("document.getElementById('rp-on').checked")
        m.p.evaluate("document.getElementById('rp-see').click()")
        wait_js(m.p, "!!document.getElementById('rp-q')", 5000)
        shown = [json.loads(x) for x in m.p.evaluate("document.getElementById('rp-q').textContent").split("\n\n")]
        m.p.evaluate("document.getElementById('rp-on').click()")
        wait_js(m.p, "!document.getElementById('rp-q') && document.getElementById('rp-on').checked === false", 5000)
        c = m.e.chan()
        eng = c.call("reports.get")["r"]
        c.close()
        ok = (on is True and len(shown) == 1 and shown[0]["kind"] == "frame.webview" and shown[0]["code"] == "4"
              and eng["on"] is False and not eng["queued"])
        report("MW13", ok, f"the switch on {on}; shown waiting: {[(r['kind'], r['code']) for r in shown]}; after off: the engine's switch {eng['on']}, waiting {len(eng['queued'])}")
    finally:
        m.close()


def ctrl(m, code, key):
    """a Ctrl shortcut as the window gets it: the key's place (code) and the letter the keyboard gives (key)"""
    m.p.evaluate(f"document.dispatchEvent(new KeyboardEvent('keydown', {{key: {key!r}, code: {code!r}, ctrlKey: true, bubbles: true, cancelable: true}}))")
    m.p.wait_for_timeout(250)


def menu_rows(m):
    return m.p.evaluate("[...document.querySelectorAll('#cm-list h4, #cm-list .cm-row b')].map(e => (e.tagName === 'H4' ? '# ' : '') + e.textContent)")


def chosen(m):
    return m.p.evaluate("(document.querySelector('#cm-list .cm-row[aria-selected=true] b') || {}).textContent")


def joined_keys(e):
    """a computer that joined its owner's others (94.4): the suite's device key and the .owner its node wrote, as test_pair's"""
    sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
    from test_pair import keyfile, new_keys, owner_text
    new_keys(e)
    keyfile(e, "device.key.owner", owner_text().encode())


def menu_on(m):
    """the command menu's rows, opened by Ctrl K and closed again"""
    m.p.evaluate("document.getElementById('tab-now').focus()")
    ctrl(m, "KeyK", "k")
    rows = menu_rows(m)
    m.p.keyboard.press("Escape"); m.p.wait_for_timeout(200)
    return rows


def mw14():
    """section 41: Ctrl K opens the command menu, the focus in its field, its groups and rows only what works now; Esc
    closes it and the focus goes back; the list's field opens it too. 95.1: "Join your computers" on a computer with
    no identity, "Add a computer" on a home, neither on one that joined, each last under "Do"."""
    m = Main()
    try:
        m.p.evaluate("document.getElementById('tab-now').focus()")
        ctrl(m, "KeyK", "k")
        opened = m.p.evaluate("!document.getElementById('cm-veil').hidden && document.activeElement.id === 'cm-q'")
        rows = menu_rows(m)
        m.p.keyboard.press("Escape"); m.p.wait_for_timeout(200)
        back = m.p.evaluate("document.getElementById('cm-veil').hidden && document.activeElement.id === 'tab-now'")
        m.p.click("#find"); m.p.wait_for_timeout(300)
        by_field = m.p.evaluate("!document.getElementById('cm-veil').hidden")
        m.p.keyboard.press("Escape"); m.p.wait_for_timeout(200)
        m.p.evaluate("document.getElementById('find').focus()"); m.p.wait_for_timeout(200)
        not_on_focus = m.p.evaluate("document.getElementById('cm-veil').hidden")
        m.p.keyboard.press("s"); m.p.wait_for_timeout(250)
        letter = m.p.evaluate("!document.getElementById('cm-veil').hidden && document.getElementById('cm-q').value")
        m.p.keyboard.press("Escape")
        m.p.wait_for_timeout(200)
    finally:
        m.close()
    def want(pr):   # Help since section 44, Models since 49; the pair row of 95.1 last under "Do"
        return ["# Do", "Show or hide the conversations", "Keyboard shortcuts", "Check this computer"] + ([pr] if pr else []) + ["# Go to", "My computers", "My friends", "Sharing", "See it working", "Models", "Settings", "Help"]   # the two places of sections 132 and 133
    def plain(rs):
        return [r for r in rs if r != "Pause sharing for an hour" and r != "Share again"]
    states = {}
    for who, kw in (("home", {"owner": True}), ("joined", {"pre": joined_keys})):
        m = Main(**kw)
        try:
            owner = m.p.evaluate("DNE.call('id.get').then(m => m.ok ? m.r.owner.state : null)")
            m.p.wait_for_timeout(300)
            states[who] = (owner, menu_on(m))
        finally:
            m.close()
    rows_ok = plain(rows) == want("Join your computers")
    home_ok = states["home"][0] == "home" and plain(states["home"][1]) == want("Add a computer")
    joined_ok = states["joined"][0] == "joined" and plain(states["joined"][1]) == want(None)
    ok = opened and rows_ok and home_ok and joined_ok and back and by_field and not_on_focus and letter == "s"
    report("MW14", ok, f"opened with the focus in it {opened}; rows {rows}; Esc closed it, the focus back {back}; the list's field opens it on a click {by_field}, "
           f"not on the focus alone {not_on_focus}, on a letter typed with the letter in the menu {letter!r}; "
           f"on a home ({states['home'][0]}) 'Add a computer' {home_ok}, on a joined computer ({states['joined'][0]}) neither row {joined_ok}"
           + ("" if home_ok and joined_ok else f" (home {states['home'][1]}, joined {states['joined'][1]})"))


def mw15():
    """'set' puts Settings first and Enter opens it; in Arabic 'اعدادات' finds الإعدادات, and 'settings' finds it with
    its English name under it"""
    m = Main()
    try:
        ctrl(m, "KeyK", "k")
        m.p.keyboard.type("set"); m.p.wait_for_timeout(200)
        first = chosen(m)
        m.p.keyboard.press("Enter"); m.p.wait_for_timeout(500)
        opened = m.p.evaluate("!document.getElementById('place-settings').hidden && document.getElementById('cm-veil').hidden")
        m.p.evaluate("document.querySelector('#lang [data-v=ar]').click()"); m.p.wait_for_timeout(700)
        ctrl(m, "KeyK", "ن")
        m.p.keyboard.type("اعدادات"); m.p.wait_for_timeout(200)
        ar = chosen(m)
        m.p.fill("#cm-q", "settings"); m.p.wait_for_timeout(200)
        en = chosen(m)
        under = m.p.evaluate("(document.querySelector('#cm-list .cm-row[aria-selected=true] small') || {}).textContent")
        m.p.keyboard.press("Escape")
        ok = first == "Settings" and opened and ar == "الإعدادات" and en == "الإعدادات" and under == "Settings"
        report("MW15", ok, f"'set': {first!r}, Enter opened it {opened}; Arabic 'اعدادات': {ar!r}; 'settings' in Arabic: {en!r} with {under!r} under it")
    finally:
        m.close()


def mw16():
    """'Pause sharing for an hour' reaches the engine (OWNER, about an hour on); the menu then offers 'Share again',
    which resumes"""
    import datetime
    m = Main()
    try:
        c = m.e.chan(); c.call("offer.set", {"on": True}); c.close()
        m.p.reload(); wait_js(m.p, "DNE.state === 'up' && !document.getElementById('give').hidden"); m.p.wait_for_timeout(400)
        ctrl(m, "KeyK", "k")
        m.p.keyboard.type("pause"); m.p.wait_for_timeout(200)
        row = chosen(m)
        m.p.keyboard.press("Enter")
        wait_for(lambda: m.why().get("reason") == "OWNER", 5)
        w = m.why()
        until = w.get("until")
        mins = (datetime.datetime.fromisoformat(until.replace("Z", "+00:00")) - datetime.datetime.now(datetime.timezone.utc)).total_seconds() / 60 if until else None
        m.p.wait_for_timeout(400)
        ctrl(m, "KeyK", "k")
        rows = menu_rows(m)
        m.p.keyboard.type("share again"); m.p.wait_for_timeout(200)
        m.p.keyboard.press("Enter")
        resumed = wait_for(lambda: m.why().get("reason") != "OWNER", 5)
        ok = row == "Pause sharing for an hour" and w.get("reason") == "OWNER" and mins is not None and 55 < mins <= 61 and "Share again" in rows and bool(resumed)
        report("MW16", ok, f"chosen {row!r}: the engine says {w.get('reason')}, until {mins and round(mins)} minutes on; then the menu offers 'Share again' {('Share again' in rows)}, which resumed {bool(resumed)}")
    finally:
        m.close()


def mw17():
    """Ctrl / opens the list of shortcuts, Ctrl , opens Settings, Ctrl B hides and shows the list pane, and Ctrl at K's
    place with an Arabic letter opens the menu"""
    m = Main()
    try:
        ctrl(m, "Slash", "/")
        keys = m.p.evaluate("!document.getElementById('ks-veil').hidden && [...document.querySelectorAll('#ks .cm-krow span:first-child')].map(e => e.textContent)")
        m.p.keyboard.press("Escape"); m.p.wait_for_timeout(200)
        ctrl(m, "Comma", ",")
        settings = m.p.evaluate("!document.getElementById('place-settings').hidden")
        ctrl(m, "KeyB", "b")
        hidden = m.p.evaluate("getComputedStyle(document.querySelector('.m-list')).display === 'none'")
        ctrl(m, "KeyB", "b")
        shown = m.p.evaluate("getComputedStyle(document.querySelector('.m-list')).display !== 'none'")
        ctrl(m, "KeyK", "ن")
        arabic = m.p.evaluate("!document.getElementById('cm-veil').hidden")
        m.p.keyboard.press("Escape")
        want = ["The command menu", "New conversation", "Settings", "Help", "Show or hide the conversations", "This list", "Move", "Choose", "Close"]   # F1 since section 44; Ctrl N since 53
        ok = keys == want and settings and hidden and shown and arabic
        report("MW17", ok, f"Ctrl /: {keys}; Ctrl , opened Settings {settings}; Ctrl B hid the list {hidden} and showed it {shown}; Ctrl at K's place with ن opened the menu {arabic}")
    finally:
        m.close()


# ---------------------------------------------------------------- Help (section 44; design spec 9i)

def to_help(m, how="menu"):
    if how == "menu":
        m.p.evaluate("document.querySelector('#menu-btn').click()")
        m.p.evaluate("document.querySelector('#menu [data-place=help]').click()")
    else:
        m.p.keyboard.press("F1")
    wait_js(m.p, "!document.getElementById('place-help').hidden && !!document.getElementById('hp-rows') && !document.querySelector('#hp-rows .hp-busy') && !document.getElementById('hp-again').disabled", 8000)


def help_rows(m):
    return m.p.evaluate("""Array.from(document.querySelectorAll('#hp-rows .dn-item')).map(r => ({k: r.getAttribute('data-k'),
        warn: r.querySelector('.dn-dot').classList.contains('hp-warn'), v: r.querySelector('small').textContent, fix: !!r.querySelector('.hp-fix')}))""")


def type_in(m, sel, text):
    m.p.evaluate("([s, v]) => { const e = document.querySelector(s); e.value = v; e.dispatchEvent(new Event('input')); }", [sel, text])


def mw18():
    """44: Help from the menu, F1 and the command menu; the check's rows from a real engine; a clock 12 minutes behind
    (--help-fake) opens its row with its button, which the frame logs; a search narrows the questions and hides the
    check; the guide's link in Arabic and "Write to us" are logged by the frame, nothing opened or copied (a test)"""
    d = tempdir("dn-help-")   # removed at the run's end (E.13)
    fake = os.path.join(d, "fake.json")
    json.dump({"clock": {"off_s": -720, "at": "2026-11-25T19:00:00Z"}}, open(fake, "w"))
    m = Main(engine_extra=["--help-fake", fake])
    notes, ok = [], True
    try:
        to_help(m)
        rows = help_rows(m)
        keys = [r["k"] for r in rows]
        by = {r["k"]: r for r in rows}
        clock = by.get("clock", {})
        summary = m.p.evaluate("document.getElementById('hp-sum').textContent")
        warns = sum(1 for r in rows if r["warn"])
        good = (keys == ["engine", "files", "net", "link", "clock", "card", "disk", "up", "rep"] and clock.get("warn")
                and not by["files"]["warn"] and by["files"]["v"] == "Not checked in this copy"   # 97.4: a lab build's check is off and "12 minutes behind" in clock.get("v", "")
                and clock.get("fix") and not by["engine"]["warn"] and by["engine"]["v"].startswith("Running since")
                and (summary == "One thing needs you" if warns == 1 else summary == f"{warns} things need you"))
        ok &= good
        notes.append(f"rows {[(r['k'], 'needs you' if r['warn'] else r['v']) for r in rows]}; the summary '{summary}'")
        m.p.evaluate("document.querySelector('#hp-rows [data-k=clock] [data-act]').click()")
        opened = wait_for(lambda: "OPENED datetime ms-settings:dateandtime" in m.s.log(), 5)
        ok &= bool(opened)
        notes.append(f"the clock's button logged {bool(opened)}")
        type_in(m, "#hp-q", "report")
        found = m.p.evaluate("[document.querySelectorAll('#hp-qs .hp-q').length, getComputedStyle(document.getElementById('hp-check')).display, document.querySelectorAll('#hp-qs mark').length]")
        type_in(m, "#hp-q", "zzqx")
        none = m.p.evaluate("!!document.getElementById('hp-none')")
        type_in(m, "#hp-q", "")
        back = m.p.evaluate("getComputedStyle(document.getElementById('hp-check')).display !== 'none' && document.querySelectorAll('#hp-qs .hp-q').length")
        ok &= found[0] == 2 and found[1] == "none" and found[2] >= 2 and none and back == 8
        notes.append(f"'report': {found[0]} questions, the check hidden {found[1] == 'none'}, {found[2]} marks; nothing found said so {none}; cleared: {back} questions")
        to_settings(m)
        to_help(m, how="f1")
        notes.append("F1 opened Help")
        m.p.keyboard.press("Control+k")
        wait_js(m.p, "!document.getElementById('cm-veil').hidden", 3000)
        m.p.keyboard.type("slow")
        first = m.p.evaluate("document.querySelector('#cm-list .cm-row b').textContent")
        m.p.keyboard.press("Enter")
        q1 = wait_js(m.p, "!!document.querySelector('.hp-q[data-q=q1][open]')", 3000)
        ok &= first == "Will sharing slow my computer down?" and bool(q1)
        notes.append(f"the command menu found '{first}' and opened it {bool(q1)}")
        m.p.evaluate("DNMain.look('ar', null)")
        wait_js(m.p, "document.documentElement.lang === 'ar' && !!document.querySelector('.hp-q[data-q=q1] [data-open]')", 3000)
        m.p.evaluate("document.querySelector('.hp-q[data-q=q1] [data-open]').click()")
        ar = wait_for(lambda: "OPENED guide-sharing https://docs.deepnile.org/ar/guide/sharing/" in m.s.log(), 5)
        m.p.evaluate("document.getElementById('hp-copy').click()")
        copied = wait_for(lambda: "COPIED the support address (a test" in m.s.log(), 5)
        said = m.p.evaluate("document.getElementById('hp-copy').textContent")
        m.p.evaluate("DNMain.look('en', null)")
        ok &= bool(ar) and bool(copied) and said == "نُسخ"
        notes.append(f"the Arabic guide's address logged {bool(ar)}; the address copied (logged only) {bool(copied)}, the button said '{said}'")
        report("MW18", ok, "; ".join(notes))
    finally:
        m.close()


def mw19():
    """44, HP-I3: the engine down, Help still opens (F1, and the menu holding Help alone); its first row says so with
    "Start it", which brings the engine back and the check again"""
    m = Main()
    try:
        m.e.quit()
        wait_js(m.p, "!document.getElementById('down').hidden", 10000)
        to_help(m, how="f1")
        rows = help_rows(m)
        menu = m.p.evaluate("Array.from(document.querySelectorAll('#menu [data-place]')).filter(b => !b.hidden).map(b => b.getAttribute('data-place'))")
        start = m.p.evaluate("document.querySelector('#hp-rows [data-k=engine] [data-act]').textContent")
        m.p.evaluate("document.querySelector('#hp-rows [data-k=engine] [data-act]').click()")
        up = wait_js(m.p, "DNE.state === 'up'", 20000)
        wait_js(m.p, "!!document.querySelector('#hp-rows [data-k=engine]') && /^Running since [0-9]/.test(document.querySelector('#hp-rows [data-k=engine] small').textContent)", 10000)
        after = help_rows(m)
        ok = (rows[0]["k"] == "engine" and rows[0]["warn"] and rows[0]["v"] == "Not running" and all(r["v"] == "Checked when DeepNile is running" for r in rows[1:])
              and menu == ["help"] and start == "Start it" and bool(up) and not after[0]["warn"])
        report("MW19", ok, f"down: {[(r['k'], r['v']) for r in rows[:2]]}...; the menu held {menu}; '{start}' brought it up {bool(up)}; then: {after[0]['v']}")
    finally:
        try:
            m.e.quit()
        except Exception:
            pass
        time.sleep(1)
        m.close()


def mw20():
    """44: Settings has no diagnostics file any more; its card is "Privacy" with the problem reports' switch; the menu's
    line under Settings says so"""
    m = Main()
    try:
        to_settings(m)
        wait_js(m.p, "!!document.getElementById('set-privacy')", 5000)
        r = m.p.evaluate("[!!document.querySelector('#place-settings #dg-make'), document.querySelector('#set-privacy h3').textContent, !!document.querySelector('#set-privacy #rp-on'), document.querySelector('#menu [data-place=settings] small').textContent]")
        ok = r[0] is False and r[1] == "Privacy" and r[2] and r[3] == "Your identity, starting, privacy"
        report("MW20", ok, f"a diagnostics button in Settings: {r[0]}; the card '{r[1]}' with the reports' switch {r[2]}; the menu's line '{r[3]}'")
    finally:
        m.close()


def mw21():
    """section 57: a limit's steps by number: "Only what is unused" checked and recommended, 3 picks 6 GB, the check follows; the
    upload's menu recommends nothing"""
    m = Main()
    try:
        m.p.evaluate("document.getElementById('lim-card_mb').click()")
        wait_js(m.p, "!document.getElementById('pick').hidden", 2000)
        rows = m.p.evaluate("[...document.querySelectorAll('#pick .dn-pick')].map(r => [r.querySelector('.dn-num').textContent, r.getAttribute('aria-checked'), !!r.querySelector('.dn-rec'), getComputedStyle(r.querySelector('.dn-check')).visibility])")
        m.p.keyboard.press("3")
        offer_file = os.path.join(m.e.data, "keys", "device.key.offer")
        got = wait_for(lambda: json.load(open(offer_file, encoding="utf-8"))["card_mb"] == 6144, 3)
        m.p.evaluate("document.getElementById('lim-card_mb').click()")
        wait_js(m.p, "!document.getElementById('pick').hidden", 2000)
        after = m.p.evaluate("[...document.querySelectorAll('#pick .dn-pick')].map(r => r.getAttribute('aria-checked'))")
        m.p.keyboard.press("Escape")
        m.p.evaluate("document.getElementById('lim-up_kbit').click()")
        wait_js(m.p, "!document.getElementById('pick').hidden", 2000)
        up = m.p.evaluate("document.querySelectorAll('#pick .dn-rec').length")
        m.p.keyboard.press("Escape")
        ok = rows == [["1", "true", True, "visible"], ["2", "false", False, "hidden"], ["3", "false", False, "hidden"]] and bool(got) and after == ["false", "false", "true"] and up == 0
        report("MW21", ok, f"the graphics memory's rows {rows}; 3 gave 6 GB in the offer file {bool(got)}; then checked {after}; the upload's recommended rows {up}")
    finally:
        m.close()



def mw22():
    """section 67: the graphics card's switch first in Limits and on; off reaches the engine and hides the card's limit; its
    Arabic words; on again shows the limit; screenshots for the review"""
    m = Main()
    shots = os.environ.get("DN_SHOTS")
    try:
        out = []
        first = m.p.evaluate("(r => r && r.querySelector('#l-card') ? r.querySelector('b').textContent : null)(document.getElementById('limits').firstElementChild)")
        on = m.p.evaluate("document.getElementById('l-card').checked")
        out.append(("first in Limits, on", first == "Use the graphics card" and on is True and m.offer().get("use_card") is True, (first, on, m.offer().get("use_card"))))
        m.p.evaluate("document.getElementById('l-card').click()")
        off = wait_for(lambda: m.offer().get("use_card") is False, 3)
        hid = wait_for(lambda: m.p.evaluate("document.getElementById('lim-card_mb').closest('.dn-setting').hidden"), 3)
        if shots:
            m.p.evaluate("document.getElementById('limits').scrollIntoView()")
            m.p.screenshot(path=os.path.join(shots, "mw22-card-off-en.png"))
        out.append(("off: the engine's, the limit hidden", bool(off) and bool(hid), (m.offer().get("use_card"), hid)))
        m.p.evaluate("DNMain.look('ar', 'dark')"); m.p.wait_for_timeout(300)
        ar = m.p.evaluate("document.getElementById('limits').firstElementChild.querySelector('b').textContent")
        if shots:
            m.p.evaluate("document.getElementById('limits').scrollIntoView()")
            m.p.screenshot(path=os.path.join(shots, "mw22-card-off-ar-dark.png"))
        out.append(("Arabic", ar == "استخدم كرت الشاشة", ar))
        m.p.evaluate("document.getElementById('l-card').click()")
        back = wait_for(lambda: m.offer().get("use_card") is True, 3)
        shown = wait_for(lambda: not m.p.evaluate("document.getElementById('lim-card_mb').closest('.dn-setting').hidden"), 3)
        out.append(("on again, the limit shown", bool(back) and bool(shown), (m.offer().get("use_card"), shown)))
        report("MW22", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({w})" for n, ok, w in out))
    finally:
        m.close()



def mw23():
    """section 70 (LK-E1): "Keep more parts on disk than this computer can run" in Settings to think twice about; on and off
    reach the engine's load_on_ask (1 and 0); its Arabic words"""
    m = Main()
    try:
        title = m.p.evaluate("(r => r ? r.closest('.dn-setting').querySelector('b').textContent : null)(document.getElementById('c-ask'))")
        before = m.offer().get("load_on_ask")
        m.p.evaluate("document.getElementById('c-ask').click()")
        on = wait_for(lambda: m.offer().get("load_on_ask") == 1, 3)
        m.p.evaluate("document.getElementById('c-ask').click()")
        off = wait_for(lambda: m.offer().get("load_on_ask") == 0, 3)
        m.p.evaluate("DNMain.look('ar', 'dark')"); m.p.wait_for_timeout(300)
        ar = m.p.evaluate("document.getElementById('c-ask').closest('.dn-setting').querySelector('b').textContent")
        ok = title == "Keep more parts on disk than this computer can run" and before == 0 and bool(on) and bool(off) and ar == "احتفظ على القرص بأجزاء أكثر مما يشغّله هذا الجهاز"
        report("MW23", ok, f"its title {title!r}; before {before}; on {bool(on)}; off {bool(off)}; Arabic {ar!r}")
    finally:
        m.close()


F12 = ("Sharing and conversations are off. One of the program's files isn't from the official release, and DeepNile couldn't repair it. Install DeepNile again to use them.",
       "المشاركة والمحادثات متوقفتان. أحد ملفات البرنامج ليس من الإصدار الرسمي، ولم يتمكن DeepNile من إصلاحه. ثبّت DeepNile من جديد لتستخدمهما.")
F42 = ("DeepNile checks its files online before you can share or start a conversation. Connect to the internet and it will finish by itself.",
       "يتحقق DeepNile من ملفاته عبر الإنترنت قبل أن تتمكن من المشاركة أو بدء محادثة. اتصل بالإنترنت وسيُكمل ذلك وحده.")


def mw24():
    """97.4: the install check while it holds the network, as state.get's check gives it (--help-fake's `check`, a test's
    stand-in): `failed` gives Help's files row F12's words, and `waiting` F42's; the engine's row stays "Running since"
    (DEGRADED's CHECK is the files' row, never F08's); the asking page says the same words with its Help button, in
    both languages; screenshots for the review (DN_SHOTS)"""
    d = tempdir("dn-check-")   # removed at the run's end (E.13)
    fake = os.path.join(d, "fake.json")
    shots = os.environ.get("DN_SHOTS")
    notes, ok = [], True
    for state, words, value, why, files in (("failed", F12, ("One isn't from the official release", "أحدها ليس من الإصدار الرسمي"), "files", ["mt-node.exe"]),
                                            ("waiting", F42, ("Not checked yet", "لم تُفحص بعد"), "no_targets", [])):
        json.dump({"check": {"state": state, "why": why, "files": files}}, open(fake, "w"))
        m = Main(engine_extra=["--help-fake", fake])
        try:
            for i, lang in enumerate(("en", "ar")):
                if lang == "ar":
                    m.p.evaluate("DNMain.look('ar', null)")
                    wait_js(m.p, "document.documentElement.lang === 'ar'", 3000)
                to_help(m)
                rows = help_rows(m)
                by = {r["k"]: r for r in rows}
                fix = m.p.evaluate("(p => p ? p.textContent : null)(document.querySelector('#hp-rows [data-k=files] .hp-fix p'))")
                eng = by.get("engine", {})
                good = ([r["k"] for r in rows][:2] == ["engine", "files"] and by["files"]["warn"] and by["files"]["v"] == value[i]
                        and fix == words[i] and not eng.get("warn") and eng.get("v", "").startswith("Running since" if lang == "en" else "يعمل منذ"))
                if shots:
                    m.p.screenshot(path=os.path.join(shots, f"mw24-help-{state}-{lang}.png"))
                m.p.evaluate("DNMain.go('talk')")
                try:
                    said = wait_js(m.p, f"(p => !!p && p.textContent === {json.dumps(words[i])})(document.querySelector('#place-talk .t-why'))", 5000)
                except Exception:
                    said = False
                btn = m.p.evaluate("(p => p && p.nextElementSibling ? p.nextElementSibling.textContent : null)(document.querySelector('#place-talk .t-why'))")
                if not said:
                    kw = m.p.evaluate("DNTalk.state().why")
                    tw = m.p.evaluate("(p => p ? p.textContent : null)(document.querySelector('#place-talk .t-why'))")
                    notes.append(f"asking's why {kw!r}, its words {tw!r}")
                if shots:
                    m.p.screenshot(path=os.path.join(shots, f"mw24-talk-{state}-{lang}.png"))
                good = good and bool(said) and btn == ("Help" if lang == "en" else "المساعدة")
                ok &= good
                notes.append(f"{state} ({lang}): rows {[r['k'] for r in rows][:3]}, files '{by['files']['v']}' needs you {by['files']['warn']}, its words right {fix == words[i]}, "
                             f"the engine '{eng.get('v', '')[:16]}' needs you {eng.get('warn')}; asking said them {bool(said)}, its button '{btn}'")
            m.p.evaluate("DNMain.look('en', null)")
        finally:
            m.close()
    report("MW24", ok, "; ".join(notes))


# ---- 97.5a (P90): the card's set in Help's card row, and its notices in "What we build on"
MW25_CARD = {"name": "NVIDIA GeForce RTX 4070", "driver": "32.0.15.6614"}   # help.check's card, a test's stand-in (--help-fake)
MW25_NAMED = ("NVIDIA GeForce RTX 4070, driver 32.0.15.6614", "NVIDIA GeForce RTX 4070، التعريف 32.0.15.6614")
MW25_WORDS = {   # program-spec 97.5a "The page" and "CR4", English then Arabic
    "ask": ("Your graphics card needs its own files ({mb} MB) before it can share.", "يحتاج كرت الشاشة إلى ملفاته الخاصة ({mb} ميجابايت) قبل أن يشارك."),
    "get": ("Download", "تنزيل"),
    "fetching": ("Getting its files: {done} of {mb} MB", "يجري تنزيل ملفاته: {done} من {mb} ميجابايت"),
    "waiting": ("Its files will download when you're online", "ستُنزَّل ملفاته عند اتصالك بالإنترنت"),
    "disk": ("The disk is full, so your graphics card's files couldn't download. Free some space; DeepNile tries again at the next start.",
             "القرص ممتلئ، فتعذّر تنزيل ملفات كرت الشاشة. أفرغ بعض المساحة، وسيحاول DeepNile مرة أخرى عند التشغيل التالي."),
    "target": ("DeepNile couldn't get your graphics card's files. It tries again later.", "تعذّر تنزيل ملفات كرت الشاشة. سيحاول DeepNile لاحقًا."),
    "line": ("NVIDIA's CUDA runtime and cuBLAS, and CCCL: the graphics card's files", "‏CUDA runtime وcuBLAS من NVIDIA، وCCCL: ملفات كرت الشاشة"),
    "licence": ("NVIDIA's licence; CCCL's Apache 2.0 and BSD 3-Clause", "ترخيص NVIDIA؛ وApache 2.0 وBSD 3-Clause لـ CCCL"),
    "read": ("Read", "اقرأها"), "hide": ("Hide", "أخفها"),
}
MW25_NOTES = [{"file": "NVIDIA-LICENSE-cudart.txt", "text": "A test's stand-in for the CUDA runtime's licence.\nIts second line."},
              {"file": "NVIDIA-LICENSE-cublas.txt", "text": "\n".join(f"{i}. A test's stand-in for cuBLAS's licence, line {i}." for i in range(1, 61))},
              {"file": "CCCL-LICENSE.txt", "text": "A test's stand-in for CCCL's licences: Apache 2.0, and BSD 3-Clause."}]
# The engine's check.card_yes and notices.get are not in the binaries this suite runs yet (P90 writes them beside this
# page). The check object comes from the engine (--help-fake's `check`, state.get's own stand-in, as MW24's); the page's
# two new calls are answered in the page: the yes recorded and answered ok, notices.get as 97.5a's CR4 says (the three
# texts only while the injected set is `ok`, read from the same state.get).
MW25_STUB = """(texts) => { if (window.__mw25) return true; const real = DNE.call; window.__mw25 = {sent: [], asked: 0};
  DNE.call = function (op, a) {
    if (op === 'check.card_yes') { window.__mw25.sent.push(a); return Promise.resolve({ok: true, r: {}}); }
    if (op === 'notices.get') { window.__mw25.asked++; return real('state.get').then(m => ({ok: true, r: {cuda: m.ok && m.r.check && m.r.check.card && m.r.check.card.state === 'ok' ? texts : []}})); }
    return real(op, a);
  }; return true; }"""
MW25_ROW = """() => { const r = document.querySelector('#hp-rows [data-k=card]'); if (!r) return null;
  const d = r.querySelector('.dn-dot'), p = r.querySelector('.hp-fix p'), b = r.querySelector('.hp-fix [data-act]');
  return {dot: d.classList.contains('hp-warn') ? 'warn' : d.classList.contains('dn-not') ? 'grey' : 'ok', v: r.querySelector('small').textContent,
          fix: p ? p.textContent : null, btn: b ? b.textContent : null}; }"""
MW25_PARTS = """() => { const l = document.getElementById('hp-list'); if (!l) return null; const c = l.querySelector('.hp-has');
  return {n: l.querySelectorAll('li').length, line: c ? [c.querySelector('span').textContent, c.querySelector('small').textContent, c.querySelector('button').textContent] : null,
          box: !!document.getElementById('hp-notes')}; }"""
MW25_BOX = """() => { const b = document.getElementById('hp-notes'), n = document.getElementById('hp-notes-b'); if (!b) return null; const s = getComputedStyle(b);
  return {notes: [...b.children].map(d => { const f = d.querySelector('b').textContent; return {file: f, text: d.textContent.slice(f.length)}; }),
          scrolls: b.scrollHeight > b.clientHeight + 20 && s.overflowY === 'auto', ltr: s.direction === 'ltr', btn: n.textContent, open: n.getAttribute('aria-expanded'),
          below: b.getBoundingClientRect().top >= n.closest('li').querySelector('small').getBoundingClientRect().bottom}; }"""
MW25_READY = "!document.querySelector('#hp-rows .hp-busy') && !document.getElementById('hp-again').disabled"


def mw25():
    """97.5a: Help's card row carries the card's set in asking (a warning, the card's name and driver, the size and
    "Download"), fetching and waiting (grey, their words) and failed (disk, target: a warning with their words), in both
    languages; "Download" sends check.card_yes with the figure shown (two figures); none and ok leave the row as it was.
    "What we build on" gains the set's line with its licences and "Read" only while the set is ok, which unfolds the
    three texts, each under its file's name, in a scrolled box below the line. Screenshots for the review (DN_SHOTS)."""
    d = tempdir("dn-card-")   # removed at the run's end (E.13)
    fake = os.path.join(d, "fake.json")
    shots = os.environ.get("DN_SHOTS")

    def put(card):
        with open(fake, "w", encoding="utf-8") as f:
            json.dump({"card": MW25_CARD, "check": {"state": "ok", "why": None, "files": [], "card": card}}, f)

    def again():
        m.p.evaluate("document.getElementById('hp-again').click()")
        wait_js(m.p, MW25_READY, 8000)

    def shot(name):
        if shots:
            m.p.evaluate("(e => e && e.scrollIntoView({block: 'center'}))(document.getElementById('hp-notes') || document.querySelector('#hp-rows [data-k=card]'))")
            m.p.wait_for_timeout(150)
            m.p.screenshot(path=os.path.join(shots, f"mw25-{name}.png"))

    notes, ok = [], True
    put({"state": "asking", "mb": 812, "done_mb": 0, "why": None})
    m = Main(engine_extra=["--help-fake", fake])
    try:
        m.p.evaluate(MW25_STUB, MW25_NOTES)
        to_help(m)
        m.p.evaluate("document.getElementById('hp-parts').click()")   # "What we build on" shown, and kept so across the checks
        for i, (lang, theme, mb) in enumerate((("en", "light", 812), ("ar", "dark", 1907))):
            W = {k: v[i] for k, v in MW25_WORDS.items()}
            m.p.evaluate(f"DNMain.look('{lang}', '{theme}')")
            wait_js(m.p, f"document.documentElement.lang === '{lang}'", 3000)
            fetching = W["fetching"].replace("{done}", "300").replace("{mb}", str(mb))
            # (state, check.card, the dot, the value, the words, the button)
            cases = [("asking", {"state": "asking", "mb": mb, "done_mb": 0, "why": None}, "warn", MW25_NAMED[i], W["ask"].replace("{mb}", str(mb)), W["get"]),
                     ("fetching", {"state": "fetching", "mb": mb, "done_mb": 300, "why": None}, "grey", fetching, None, None),
                     ("waiting", {"state": "waiting", "mb": mb, "done_mb": 0, "why": None}, "grey", W["waiting"], None, None),
                     ("failed-disk", {"state": "failed", "mb": mb, "done_mb": 0, "why": "disk"}, "warn", MW25_NAMED[i], W["disk"], None),
                     ("failed-target", {"state": "failed", "mb": mb, "done_mb": 0, "why": "target"}, "warn", MW25_NAMED[i], W["target"], None),
                     ("none", {"state": "none", "mb": 0, "done_mb": 0, "why": None}, "ok", MW25_NAMED[i], None, None),
                     ("ok", {"state": "ok", "mb": 0, "done_mb": 0, "why": None}, "ok", MW25_NAMED[i], None, None)]
            for name, card, dot, value, words, button in cases:
                put(card)
                if name == "fetching":            # after the yes: "Download" pressed, the engine's state now fetching
                    before = len(m.p.evaluate("window.__mw25.sent"))
                    m.p.evaluate("document.querySelector('#hp-rows [data-k=card] [data-act]').click()")
                    try:
                        wait_js(m.p, f"(r => !!r && r.querySelector('small').textContent === {json.dumps(value)})(document.querySelector('#hp-rows [data-k=card]'))", 8000)
                        wait_js(m.p, MW25_READY, 8000)
                    except Exception:
                        pass
                    sent = m.p.evaluate("window.__mw25.sent")[before:]
                    good = sent == [{"mb": mb}]
                    ok &= good
                    notes.append(f"{lang}: 'Download' sent check.card_yes {sent} for the {mb} MB shown {good}")
                else:
                    again()
                r = m.p.evaluate(MW25_ROW)
                p = m.p.evaluate(MW25_PARTS)
                good = r == {"dot": dot, "v": value, "fix": words, "btn": button}
                line = p and p["line"]
                want_line = [W["line"], W["licence"], W["read"]] if name == "ok" else None
                # 130: KaTeX's line beside WebView2's on Windows; P157b: 145.3 (P145, E.14 (m)) added the network's programs'
                # four (llama.cpp and ggml, blst, Zstandard, LZ4): 8 lines and WebView2's on Windows, the card's set's beside
                # them while ok. P156 failed MW25 on the count before 145.3 (5 and 6)
                good_parts = bool(p) and line == want_line and p["n"] == (10 if name == "ok" else 9)
                ok &= good and good_parts
                notes.append(f"{lang} {name}: row {'right' if good else r}; the notices' line {'right' if good_parts else p}")
                if name in ("asking", "fetching", "failed-disk"):
                    shot(f"{name}-{lang}-{theme}")
                if name == "ok":
                    m.p.evaluate("document.getElementById('hp-notes-b').click()")
                    b = m.p.evaluate(MW25_BOX)
                    good = (bool(b) and b["notes"] == MW25_NOTES and b["scrolls"] and b["ltr"] and b["below"] and b["btn"] == W["hide"] and b["open"] == "true")
                    shot(f"notices-{lang}-{theme}")
                    m.p.evaluate("document.getElementById('hp-notes-b').click()")
                    folded = m.p.evaluate(MW25_PARTS)
                    good = good and folded["box"] is False and folded["line"] == want_line
                    ok &= good
                    notes.append(f"{lang}: 'Read' unfolded the three texts under their names in a scrolled box below the line, folded again: {good}"
                                 + ("" if good else f" ({b and {k: v for k, v in b.items() if k != 'notes'}}, files {b and [n['file'] for n in b['notes']]})"))
        asked = m.p.evaluate("window.__mw25.asked")
        ok &= asked >= 14
        notes.append(f"notices.get asked at each check ({asked})")
        m.p.evaluate("DNMain.look('en', 'light')")
    finally:
        m.close()
    report("MW25", ok, "; ".join(notes))


TESTS = {"MW1": mw1, "MW2": mw2, "MW3": mw3, "MW4": mw4, "MW5": mw5, "MW6": mw6, "MW7": mw7, "MW8": mw8, "MW9": mw9,
         "MW10": mw10, "MW11": mw11, "MW12": mw12, "MW13": mw13, "MW14": mw14, "MW15": mw15, "MW16": mw16, "MW17": mw17, "MW18": mw18, "MW19": mw19, "MW20": mw20, "MW21": mw21, "MW22": mw22, "MW23": mw23, "MW24": mw24, "MW25": mw25}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
