#!/usr/bin/env python3
"""The licence texts staged into a package (docs/program-spec.md, the section of round P145; open item E.14 (m)).

    python3 tools/installer/stage_licenses.py --system S [--with-set] --out DIR [--source DIR]

S is windows, linux or macos. DIR is the package's "licenses" folder, made here: it must not be there yet and the
folder it lies in must be (the Windows stage's root, Linux's program/, the Mac's Contents/Resources). --with-set: the
package carries the network's programs, so the texts of what they are built on go in too. --source is the folder of the
texts and their list, tools/installer/licenses when not given.

Every check runs before anything is written; a refusal names its rule and exits 2:
  1. the list (LICENSES.txt): each line FILE | SIZE | sha256:HEX | SYSTEMS | WHEN | COMPONENT | LICENCE | FROM, a name
     with no folder that ends in .txt or .md, no name twice (in any case of letters: Windows' names ignore it), the
     systems and the WHEN words known;
  2. the closed list: the source folder holds exactly LICENSES.txt and the files it names, each a plain file (no link);
  3. each file has its line's size and SHA-256: a text is what was copied in, byte for byte, or the stage stops.
Then DIR is made, each file of this system (and, without --with-set, not of WHEN set) is copied under a temporary name,
its bytes checked again and renamed, and DIR/LICENSES.txt is written: this package's own list, FILE | COMPONENT |
LICENCE. A copy that fails takes back what this run made. Python's standard library only (the Mac's own Python 3.9
runs it). Files 0644, the folder 0755.
"""
import argparse
import hashlib
import os
import re
import sys

SYSTEMS = ('windows', 'linux', 'macos')
WHENS = ('always', 'set')
INDEX = 'LICENSES.txt'
NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.(?:txt|md)$')
HEAD = ("# The licences of what this DeepNile carries. Each file in this folder is one part's licence text, as its makers\n"
        "# wrote it. A line: FILE | COMPONENT | LICENCE\n")


class Stop(Exception):
    def __init__(self, rule, msg):
        Exception.__init__(self, '%s: %s' % (rule, msg))


def read_list(source):   # check 1
    path = os.path.join(source, INDEX)
    try:
        with open(path, 'rb') as f:
            text = f.read().decode('utf-8')
    except (OSError, UnicodeDecodeError) as x:
        raise Stop('the list', '%s cannot be read (%s)' % (INDEX, x))
    rows, seen = [], set()
    for no, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith('#'):
            continue
        w = [x.strip() for x in line.split(' | ')]
        if len(w) != 8:
            raise Stop('the list', 'line %d has %d fields, not FILE | SIZE | sha256:HEX | SYSTEMS | WHEN | COMPONENT | LICENCE | FROM' % (no, len(w)))
        name, size, sha, systems, when, comp, lic, src = w
        if not NAME.match(name) or name.lower() == INDEX.lower():
            raise Stop('the list', 'line %d names %r: a name with no folder, of letters, digits, . _ and -, ending in .txt or .md' % (no, name))
        if name.lower() in seen:
            raise Stop('the list', 'line %d names %s twice (Windows reads no difference of case)' % (no, name))
        seen.add(name.lower())
        if not re.fullmatch(r'[0-9]+', size) or not re.fullmatch(r'sha256:[0-9a-f]{64}', sha):
            raise Stop('the list', "line %d: %s's size and sha256:HEX are not a number and 64 lower-case hex digits" % (no, name))
        sysl = list(SYSTEMS) if systems == 'all' else systems.split(',')
        if not sysl or any(s not in SYSTEMS for s in sysl) or len(set(sysl)) != len(sysl):
            raise Stop('the list', "line %d: %s's systems are %r, not all or some of %s" % (no, name, systems, ', '.join(SYSTEMS)))
        if when not in WHENS:
            raise Stop('the list', "line %d: %s is carried %r, not always or set" % (no, name, when))
        if not comp or not lic or not src or '\t' in line:
            raise Stop('the list', 'line %d: %s lacks its component, its licence or where it came from' % (no, name))
        rows.append({'name': name, 'size': int(size), 'sha': sha[7:], 'systems': sysl, 'when': when, 'component': comp, 'licence': lic})
    if not rows:
        raise Stop('the list', '%s names no file' % INDEX)
    return rows


def sha_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return os.path.getsize(path), h.hexdigest()


def check_folder(source, rows):   # checks 2 and 3
    want = {r['name'] for r in rows} | {INDEX}
    have = set()
    for n in os.listdir(source):
        p = os.path.join(source, n)
        if os.path.islink(p) or not os.path.isfile(p):
            raise Stop('the closed list', 'the folder holds %s, which is not a plain file' % n)
        have.add(n)
    if want - have:
        raise Stop('the closed list', 'the folder lacks %s' % ', '.join(sorted(want - have)))
    if have - want:
        raise Stop('the closed list', 'the folder holds %s, which %s does not name' % (', '.join(sorted(have - want)), INDEX))
    for r in rows:
        got = sha_of(os.path.join(source, r['name']))
        if got != (r['size'], r['sha']):
            raise Stop('the texts', '%s is %d bytes, %s..; its line says %d bytes, %s..: a licence text is never changed'
                       % (r['name'], got[0], got[1][:12], r['size'], r['sha'][:12]))


def chosen(rows, system, with_set):
    return [r for r in rows if system in r['systems'] and (with_set or r['when'] == 'always')]


def own_list(rows):
    return HEAD + ''.join('%s | %s | %s\n' % (r['name'], r['component'], r['licence']) for r in rows)


def main(argv):
    ap = argparse.ArgumentParser(prog='stage_licenses.py', description="the licence texts into a package's licenses folder")
    ap.add_argument('--system', required=True)
    ap.add_argument('--with-set', action='store_true')
    ap.add_argument('--out', required=True)
    ap.add_argument('--source', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'licenses'))
    a = ap.parse_args(argv)
    placed, made = [], False
    out = os.path.abspath(a.out)

    def take_back():
        for p in placed:
            try:
                os.remove(p)
            except OSError:
                pass
        if made:
            try:
                os.rmdir(out)
            except OSError:
                pass
    try:
        if a.system not in SYSTEMS:
            raise Stop('--system', 'the system is windows, linux or macos: %r' % a.system)
        if not os.path.isdir(a.source):
            raise Stop('--source', 'no folder %s' % a.source)
        if os.path.lexists(out):
            raise Stop('--out', '%s is there already: the folder is made here, whole' % a.out)
        if not os.path.isdir(os.path.dirname(out)):
            raise Stop('--out', "no folder %s (the package's stage is made first)" % os.path.dirname(a.out))
        rows = read_list(a.source)
        check_folder(a.source, rows)
        take = chosen(rows, a.system, a.with_set)
        if not take:
            raise Stop('the list', 'it names no file for %s' % a.system)
        os.mkdir(out, 0o755)
        made = True
        os.chmod(out, 0o755)
        for r in take:
            src, dst = os.path.join(a.source, r['name']), os.path.join(out, r['name'])
            tmp = dst + '.stage-tmp'
            placed.append(tmp)
            with open(src, 'rb') as fi, open(tmp, 'xb') as fo:
                fo.write(fi.read())
                fo.flush()
                os.fsync(fo.fileno())
            os.chmod(tmp, 0o644)
            if sha_of(tmp) != (r['size'], r['sha']):
                raise Stop('the copy', '%s: its copy is not its bytes' % r['name'])
            os.replace(tmp, dst)
            placed[-1] = dst
        dst = os.path.join(out, INDEX)
        placed.append(dst)
        with open(dst, 'xb') as fo:
            fo.write(own_list(take).encode('utf-8'))
            fo.flush()
            os.fsync(fo.fileno())
        os.chmod(dst, 0o644)
        print('the licences: %d texts for %s%s, each its size and SHA-256, and their list, in %s'
              % (len(take), a.system, ' with the network\'s set' if a.with_set else '', a.out))
        return 0
    except Stop as x:
        take_back()
        print('STOP %s' % x)
        return 2
    except OSError as x:   # a file that cannot be read or written: what this run made is taken back
        take_back()
        print('STOP the copy: %s' % x)
        return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
