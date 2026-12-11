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
           "cr.b.ing0": "1", "cr.b.sending": "1",
           "mo.disk": "1"}   # the forms each counted text keeps beside its own (one, two, Arabic's 11 and more)
# P157b: mo.disk ("The other {d} wait on its disk") said one part in the plural (P156's MD30): its form for one, mo.disk1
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
            if not (k.startswith("cr.p.") or k in ("dv.chk", "dv.out")):   # dv.out: section 155.2 (P148)
                continue
            n += 1
            hits += [f"{k}: {p}" for p in PV_EN if re.search(p, en, re.I)]
            hits += [f"{k}: {w}" for w in PV_AR if w in ar]
    report("WD5", n >= 12 and not hits, f"{n} lines of section 148; {len(PV_EN)} English and {len(PV_AR)} Arabic words looked for; found: {hits or 'none'}")


# sections 150 to 152 (round P147): the new lines exist in both languages, use no word of the protocol (150's first lines),
# name nothing but credits (CRD-I1) and accuse nobody
P147_KEYS = ["cr.h.earnedfor", "cr.h.spentfor", "cr.b.kept", "cr.b.last", "cr.b.rest", "cr.h.floor", "cr.x.t", "cr.x.s", "cr.x.keep", "dv.w.oldk"]
P147_EN = ["ticket", "channel", "epoch", "leaf", "reserved", "pruned", "revoke", "penalt", "exam", "money", "price", "token", "worth", "buy", "sell", "cheat", "fraud", "punish"]
P147_AR = ["تذكرة", "قناة", "عقوبة", "غرامة", "مال", "سعر", "عملة", "غش", "احتيال"]


def wd6():
    """the ten lines of sections 150 to 152 exist in both languages and hold none of the words they must not"""
    allk = {}
    for d in texts().values():
        allk.update(d)
    miss = [k for k in P147_KEYS if k not in allk or len(allk[k]) != 2 or not allk[k][0] or not allk[k][1]]
    hits = []
    for k in P147_KEYS:
        if k in allk:
            en, ar = allk[k][0].lower(), allk[k][1]
            hits += [f"{k}: {x}" for x in P147_EN if x in en] + [f"{k}: {x}" for x in P147_AR if x in ar.split() or any(tok.strip("،.؛:«»()") == x for tok in ar.split())]
    holes = [k for k in ("cr.b.kept", "cr.b.rest") if k in allk and any("{n}" not in t for t in allk[k])] + [k for k in ("cr.b.last",) if k in allk and any("{day}" not in t for t in allk[k])] \
        + [k for k in ("dv.w.oldk",) if k in allk and any("{d}" not in t for t in allk[k])]
    report("WD6", not miss and not hits and not holes, f"{len(P147_KEYS)} lines of sections 150 to 152; missing in a language: {miss or 'none'}; a word they must not hold: {hits or 'none'}; "
           f"a line that lost its figure or its day: {holes or 'none'}")


TESTS = {"WD1": wd1, "WD2": wd2, "WD3": wd3, "WD4": wd4, "WD5": wd5, "WD6": wd6}

# sections 155 and 158.1 (round P148): the lines of a second look that the node's own forms asked for, and the honest
# form of a day of confirmation
P148_KEYS = ["cr.p.ahp", "cr.p.ohp", "cr.h.aside", "cr.h.asidefor", "cr.h.back", "cr.h.backfor", "cr.h.gone", "cr.h.gonefor", "cr.h.part", "cr.h.partfor", "dv.out"]
# P157b: dv.out keeps no day since round P153b (program-spec 175.1, decision 294: "is set to give it no work", no node
# enforces the rule yet); P156 failed WD7 on the {day} this list still asked of it. dv.out is checked for the opposite
P148_HOLES = {"cr.p.ahp": ["{name}", "{n}"], "cr.p.ohp": ["{name}"]}
P148_NODAY = {"dv.out": ("is set to give it no work", "ومن المقرر ألا تسند إليه عملًا")}   # 175.1: its words, and no {day}
P148_DAYS = ["cr.b.ing", "cr.b.ing1", "cr.b.ings", "cr.b.ings1", "cr.b.last", "cr.h.ing"]   # 158.1


def wd7():
    """the eleven lines of section 155 exist in both languages, hold no word of the protocol and none that accuses, and
    keep their name, figure or day; a record past its day names no day; every line that names a day of confirmation
    says it is the earliest"""
    allk = {}
    for d in texts().values():
        allk.update(d)
    miss = [k for k in P148_KEYS + P148_DAYS if k not in allk or len(allk[k]) != 2 or not allk[k][0] or not allk[k][1]]
    hits, holes = [], []
    for k in P148_KEYS:
        if k not in allk:
            continue
        en, ar = allk[k]
        hits += [f"{k}: {p}" for p in PV_EN if re.search(p, en, re.I)] + [f"{k}: {x}" for x in PV_AR if x in ar]
        hits += [f"{k}: {x}" for x in P147_EN if x in en.lower()]
        holes += [f"{k}: {h}" for h in P148_HOLES.get(k, []) for t in (en, ar) if h not in t]
    dated = [k for k in ("cr.p.ahp", "cr.p.ohp") if k in allk and any("{day}" in t for t in allk[k])]
    dated += [k for k, (we, wa) in P148_NODAY.items() if k in allk and (any("{day}" in t for t in allk[k]) or we not in allk[k][0] or wa not in allk[k][1])]   # P157b: 175.1
    early = [k for k in P148_DAYS if k in allk and ("{day} at the earliest" not in allk[k][0] or "{day} على أقرب تقدير" not in allk[k][1])]
    report("WD7", not miss and not hits and not holes and not dated and not early,
           f"{len(P148_KEYS)} lines of section 155 and {len(P148_DAYS)} of 158.1; missing in a language: {miss or 'none'}; a word they must not hold: {hits or 'none'}; "
           f"a line that lost its name, figure or day: {holes or 'none'}; a record past its day that names a day: {dated or 'none'}; a day of confirmation not said as the earliest: {early or 'none'}")


TESTS.update({"WD7": wd7})

# section 160 (round P149): a model's state on the network, as the person reads it
P149_KEYS = ["mo.net.slow", "mo.net.risk", "mo.net.off", "mo.net.last", "mo.net.unknown", "tk.why.netoff"]
P149_EN = ["node", "block", "replica", "at_risk", "not_available", "status", "directory", "peer"]   # the protocol's words, never the person's


def wd8():
    """the six lines of section 160 exist in both languages, hold no word of the protocol, keep the time's place, and the
    refusal says the question was not sent"""
    allk = {}
    for d in texts().values():
        allk.update(d)
    miss = [k for k in P149_KEYS if k not in allk or len(allk[k]) != 2 or not allk[k][0] or not allk[k][1]]
    hits = []
    for k in P149_KEYS:
        if k not in allk:
            continue
        en, ar = allk[k]
        hits += [f"{k}: {p}" for p in PV_EN if re.search(p, en, re.I)] + [f"{k}: {x}" for x in PV_AR if x in ar]
        hits += [f"{k}: {x}" for x in P149_EN if re.search(r"\b" + x + r"s?\b", en, re.I)]
    when = "mo.net.last" in allk and all("{when}" in t for t in allk["mo.net.last"])
    sent = "tk.why.netoff" in allk and "was not sent" in allk["tk.why.netoff"][0] and "لم يُرسل" in allk["tk.why.netoff"][1]
    report("WD8", not miss and not hits and when and sent,
           f"{len(P149_KEYS)} lines of section 160; missing in a language: {miss or 'none'}; a word they must not hold: {hits or 'none'}; the time kept {when}; the refusal says the question was not sent {sent}")


TESTS.update({"WD8": wd8})


# sections 163 to 165 (round P150): an invite made for one person, the work counted, the ledger's newer answers
P150_KEYS = ["fr.b.for", "fr.b.forh", "fr.b.badkey", "fr.b.ownkey", "fr.b.old", "fr.b.send", "fr.b.nocode", "fr.b.mine", "fr.b.mineh", "fr.b.show", "fr.b.copykey", "fr.b.nokey",
             "fr.b.f.taken", "fr.b.f.made", "cr.w.t", "cr.w.open", "cr.w.way", "cr.w.done", "cr.w.left", "cr.w.late", "cr.w.kinds", "cr.w.h", "cr.b.debt", "cr.b.denied",
             "cr.h.refund", "cr.h.refundfor", "cr.h.helped", "cr.h.helpedfor", "cr.h.madeup", "cr.h.madeupfor"]
P150_HOLES = {"fr.b.send": ["{name}"], "cr.w.open": ["{n}"], "cr.w.way": ["{n}"], "cr.w.done": ["{n}"], "cr.w.left": ["{n}"], "cr.w.late": ["{n}"],
              "cr.w.kinds": ["{a}", "{p}", "{f}", "{d}"], "cr.b.debt": ["{n}"]}
# the protocol's words, never the person's; and the money words CRD-I1 keeps out
P150_EN = ["debt", "ticket", "pool", "decoy", "exam", "evidence", "epoch", "channel", "denied", "ledger", "owner key", "bound", "node", "token", "coin", "money", "pay"]
P150_AR = ["دَين", "مديون", "تذكرة", "عملة", "مال", "نقود"]


def wd9():
    """the thirty lines of sections 163 to 165 exist in both languages, hold no word of the protocol and none of money,
    keep their name and figures, and the count of work says it is not credits"""
    allk = {}
    for d in texts().values():
        allk.update(d)
    miss = [k for k in P150_KEYS if k not in allk or len(allk[k]) != 2 or not allk[k][0] or not allk[k][1]]
    hits, holes = [], []
    for k in P150_KEYS:
        if k not in allk:
            continue
        en, ar = allk[k]
        hits += [f"{k}: {p}" for p in PV_EN if re.search(p, en, re.I)] + [f"{k}: {x}" for x in PV_AR if x in ar]
        hits += [f"{k}: {x}" for x in P150_EN if re.search(r"\b" + x + r"s?\b", en, re.I)] + [f"{k}: {x}" for x in P150_AR if re.search(r"(^|\s)" + x + r"(\s|[.,:؛،]|$)", ar)]
        holes += [f"{k}: {h}" for h in P150_HOLES.get(k, []) for t in (en, ar) if h not in t]
    free = [k for k in P150_KEYS if k in allk and re.search(r"\bfree\b", allk[k][0], re.I)]
    notc = "cr.w.h" in allk and "not credits" in allk["cr.w.h"][0] and "لا للرصيد" in allk["cr.w.h"][1]
    report("WD9", not miss and not hits and not holes and not free and notc,
           f"{len(P150_KEYS)} lines of sections 163 to 165; missing in a language: {miss or 'none'}; a word they must not hold: {hits or 'none'}; "
           f"a line that lost its name or figure: {holes or 'none'}; \"free\" in one: {free or 'none'}; the count of work says it is not credits {notc}")


TESTS.update({"WD9": wd9})


# round P151 (docs/program-spec.md 170, 171): the history's two newer lines and the three lines of credits the network
# stopped accepting
P151_KEYS = ["cr.h.of.passing", "cr.h.of.files", "cr.h.of.finding", "cr.h.madeupleft", "cr.h.madeupzero", "cr.b.dn.debt", "cr.b.dn.removed", "cr.b.dn.other"]
P151_HOLES = {"cr.h.madeupleft": ["{n}"], "cr.b.dn.debt": ["{day}"], "cr.b.dn.removed": ["{day}"], "cr.b.dn.other": ["{day}"]}


def wd10():
    """the eight lines of sections 170 and 171 exist in both languages, hold no word of the protocol and none of money,
    keep their figure and their day, and the three reasons' lines begin alike (one sentence, with or without its cause)"""
    allk = {}
    for d in texts().values():
        allk.update(d)
    miss = [k for k in P151_KEYS if k not in allk or len(allk[k]) != 2 or not allk[k][0] or not allk[k][1]]
    hits, holes = [], []
    for k in P151_KEYS:
        if k not in allk:
            continue
        en, ar = allk[k]
        hits += [f"{k}: {p}" for p in PV_EN if re.search(p, en, re.I)] + [f"{k}: {x}" for x in PV_AR if x in ar]
        hits += [f"{k}: {x}" for x in P150_EN if re.search(r"" + x + r"s?", en, re.I)] + [f"{k}: {x}" for x in P150_AR if re.search(r"(^|\s)" + x + r"(\s|[.,:؛،]|$)", ar)]
        hits += [f"{k}: {p}" for p in BANNED_EN if re.search(p, en, re.I)] + [f"{k}: {w}" for w in BANNED_AR if w in ar]
        holes += [f"{k}: {h}" for h in P151_HOLES.get(k, []) for t in (en, ar) if h not in t]
    free = [k for k in P151_KEYS if k in allk and re.search(r"free", allk[k][0], re.I)]
    alike = all(k in allk for k in ("cr.b.dn.debt", "cr.b.dn.removed", "cr.b.dn.other")) and all(
        allk[k][i].startswith(allk["cr.b.dn.other"][i].rstrip(".")) for k in ("cr.b.dn.debt", "cr.b.dn.removed") for i in (0, 1))
    report("WD10", not miss and not hits and not holes and not free and alike,
           f"{len(P151_KEYS)} lines of sections 170 and 171; missing in a language: {miss or 'none'}; a word they must not hold: {hits or 'none'}; "
           f"a line that lost its figure or its day: {holes or 'none'}; \"free\" in one: {free or 'none'}; the three reasons' lines begin alike {alike}")


TESTS.update({"WD10": wd10})


if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
