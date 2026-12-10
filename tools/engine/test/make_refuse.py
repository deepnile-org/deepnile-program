# Makes tools/engine/rp_refuse.h, the engine's compiled refuse list (docs/release-profile-spec.md 4.4 step 4; program-spec
# 174.6, round P153), from the spec's own tables: section 6's T, I and X rows (test or lab only, internal or one-shot,
# dead), and section 10's rows whose release value is ABSENT (never tried, so never in a profile: RP-I14) with the one
# name section 10's text keeps absent (MT_BLOCK_NEWCOMERS). A name whose text holds `_TEST` is left out: the engine
# refuses every such name by that pattern already.
#   python tools/engine/test/make_refuse.py          writes the header
#   python tools/engine/test/make_refuse.py --check  exit 1 when the header is not what the spec makes (the suite's case)
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(ENGINE))
SPEC = os.path.join(ROOT, 'docs', 'release-profile-spec.md')
OUT = os.path.join(ENGINE, 'rp_refuse.h')
KEPT_ABSENT = ['MT_BLOCK_NEWCOMERS']   # section 10, MT_BLOCK_KEY_AGES's row: "that one stays ABSENT" (not a row of its own)


def cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def name_of(cell):
    n = cell.strip('`').split(' ')[0]
    return n.strip('`')


def build():
    text = open(SPEC, encoding='utf-8').read()
    s6, s7 = text.index('\n## 6. The audit'), text.index('\n## 7. ')
    s10 = text.index('\n## 10. What was added since')
    lab, untried = [], []
    for line in text[s6:s7].splitlines():
        if not line.startswith('| `'):
            continue
        c = cells(line)
        if len(c) < 3 or c[2] not in ('T', 'I', 'X'):
            continue
        n = name_of(c[0])
        if '_TEST' not in n and n not in lab:
            lab.append(n)
    rest = text[s10:]
    end = rest.find('\n## ', 4)
    for line in (rest if end < 0 else rest[:end]).splitlines():
        if not line.startswith('| `'):
            continue
        c = cells(line)
        if len(c) < 6 or not c[5].startswith('ABSENT'):
            continue
        n = name_of(c[0])
        if '_TEST' not in n and n not in untried:
            untried.append(n)
    for n in KEPT_ABSENT:
        if n not in untried:
            untried.append(n)
    if len(lab) < 100 or len(untried) < 20:
        raise SystemExit('the spec\'s tables were not found whole: %d lab names, %d untried' % (len(lab), len(untried)))
    lab.sort()
    untried.sort()
    sha = hashlib.sha256((text[s6:s7] + text[s10:]).encode('utf-8')).hexdigest()
    out = ['// Made by tools/engine/test/make_refuse.py from docs/release-profile-spec.md (sections 6 and 10). Do not edit:',
           '// run the script again when the spec\'s tables change (its --check is the suite\'s case). Program-spec 174.6 (P153).',
           '// The spec\'s two sections, SHA-256: ' + sha,
           '#pragma once',
           '// section 6\'s T, I and X rows (test or lab only, internal or one-shot, dead): never in a profile (4.4 step 4)',
           'static const char* const RP_LAB[%d] = {' % len(lab)]
    out += ['    "%s",' % n for n in lab]
    out += ['};',
            '// section 10\'s names whose release value is ABSENT: never tried, so never in a profile (RP-I14); a name leaves',
            '// with the round that registers its trial (and the owner\'s word where it changes what a device does)',
            'static const char* const RP_UNTRIED[%d] = {' % len(untried)]
    out += ['    "%s",' % n for n in untried]
    out += ['};', '']
    return '\n'.join(out), len(lab), len(untried)


def main():
    body, nl, nu = build()
    if '--check' in sys.argv:
        have = open(OUT, encoding='utf-8', newline='').read() if os.path.exists(OUT) else ''
        if have != body:
            print('rp_refuse.h is not what the spec makes: run make_refuse.py')
            return 1
        print('rp_refuse.h matches the spec: %d lab names, %d untried' % (nl, nu))
        return 0
    with open(OUT, 'w', encoding='utf-8', newline='') as f:
        f.write(body)
    print('wrote %s: %d lab names, %d untried' % (OUT, nl, nu))
    return 0


if __name__ == '__main__':
    sys.exit(main())
