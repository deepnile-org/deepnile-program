#!/usr/bin/env python3
"""The program's texts kept to the polish round's rules (docs/program-spec.md 136): WD1-WD4, read from the four files
that hold them; nothing is started.

    python tools/app/test/test_words.py [WD1 ...]
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "engine", "test")))
from engtest import report, run  # noqa: E402

UI = os.path.abspath(os.path.join(HERE, "..", "ui"))
FILES = ["main/words.js", "firstrun/firstrun.js", "install/install.js", "tray/tray.js"]
PAT = re.compile(r'"([A-Za-z0-9_.\-]+)":\s*\[("(?:[^"\\]|\\.)*"),\s*("(?:[^"\\]|\\.)*")\]')
COUNTED = {"ad.row": "12m", "tk.done": "12m", "hp.v.ahead": "12m", "hp.v.behind": "12m", "hp.badn": "2m", "mo.holdn": "2m", "mo.big": "2m",
           "fr.on": "2m", "ty.serving": "12m",
           "cr.unit": "1", "cr.b.ing": "1", "cr.b.ings": "1", "cr.d.send": "1", "cr.d.left": "1", "cr.f.over": "1",
           "cr.b.ing0": "1", "cr.b.sending": "1"}   # the forms each counted text keeps beside its own (one, two, Arabic's 11 and more)
# one name for one thing: a word the round replaced does not come back (136.2)
BANNED_EN = [r"\bpiece\b", r"\bthe first run\b", r"\bin this build\b", r"\bupload line\b", r"\bcarry traffic\b", r"\ba relay\b", r"\bcompute it\b"]
BANNED_AR = ["غيغابايت", "ميغابايت", "حاول مجددًا", "افحص مجددًا", "كلمات الاسترداد", "مسؤول الجهاز", "الـMac", "الماك", "أول تشغيل", "التشغيل الأول", "قطعة"]


def texts():
    out = {}
    for f in FILES:
        with io.open(os.path.join(UI, f), encoding="utf-8") as fh:
            s = fh.read()
        out[f] = {m.group(1): (json.loads(m.group(2)), json.loads(m.group(3))) for m in PAT.finditer(s)}
    return out


def wd1():
    """a key kept in two files says the same in both"""
    t = texts()
    bad = []
    for i, a in enumerate(FILES):
        for b in FILES[i + 1:]:
            bad += [f"{k} ({a}, {b})" for k in t[a] if k in t[b] and t[a][k] != t[b][k]]
    both = sum(1 for k in t[FILES[0]] if any(k in t[b] for b in FILES[1:]))
    report("WD1", not bad and both > 0, f"{both} keys of the window's file are kept in another too; differing: {bad or 'none'}")


def wd2():
    """every text's two languages carry the same placeholders"""
    bad = []
    n = 0
    for f, d in texts().items():
        for k, (en, ar) in d.items():
            n += 1
            if sorted(re.findall(r"\{[A-Za-z]+\}", en)) != sorted(re.findall(r"\{[A-Za-z]+\}", ar)):
                bad.append(f"{k} ({f})")
    report("WD2", not bad and n > 400, f"{n} texts read; placeholders differing between the languages: {bad or 'none'}")


def wd3():
    """each counted text keeps its forms for one, two and Arabic's 11 and more"""
    allk = {}
    for d in texts().values():
        allk.update(d)
    miss = [k + s for k, forms in COUNTED.items() for s in forms if k + s not in allk] + [k for k in COUNTED if k not in allk]
    same = [k for k in COUNTED if k + "m" in allk and allk[k][1] == allk[k + "m"][1]]   # Arabic's two plurals must differ
    report("WD3", not miss and not same, f"{len(COUNTED)} counted texts; forms missing: {miss or 'none'}; Arabic's 3-10 and 11+ the same text: {same or 'none'}")


def wd4():
    """one name for one thing: the words the round replaced are in no text"""
    hits = []
    for f, d in texts().items():
        for k, (en, ar) in d.items():
            hits += [f"{k}: {p}" for p in BANNED_EN if re.search(p, en, re.I)]
            hits += [f"{k}: {w}" for w in BANNED_AR if w in ar]
    report("WD4", not hits, f"{len(BANNED_EN)} English and {len(BANNED_AR)} Arabic words looked for; found: {hits or 'none'}")


# section 148.1 (round P146): the owner's view of a second look at his computer's work accuses nobody and uses no word of
# the protocol
PV_EN = [r"penalt", r"\blevel\b", r"appeal", r"evidence", r"\bexams?\b", r"slash", r"\bstaked?\b", r"cheat", r"fraud", r"punish", r"\bfine[ds]?\b", r"guilt", r"violat"]
PV_AR = ["عقوبة", "غرامة", "غش", "احتيال", "مخالفة", "استئناف", "امتحان", "معاقب", "تلاعب"]


def wd5():
    """148.1 (PV-I2): no line of the owner's view of a check says a word of the protocol or accuses"""
    hits, n = [], 0
    for f, d in texts().items():
        for k, (en, ar) in d.items():
            if not (k.startswith("cr.p.") or k == "dv.chk"):
                continue
            n += 1
            hits += [f"{k}: {p}" for p in PV_EN if re.search(p, en, re.I)]
            hits += [f"{k}: {w}" for w in PV_AR if w in ar]
    report("WD5", n >= 12 and not hits, f"{n} lines of section 148; {len(PV_EN)} English and {len(PV_AR)} Arabic words looked for; found: {hits or 'none'}")


TESTS = {"WD1": wd1, "WD2": wd2, "WD3": wd3, "WD4": wd4, "WD5": wd5}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
