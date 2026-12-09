#!/usr/bin/env python3
"""The network's files staged into a Linux or Mac package (docs/program-spec.md 98.3; round P98).

    python3 tools/installer/stage_net.py --form F --version V --set DIR --set-files FILE [--metadata MD] --out OUT

F is linux-x86_64 or macos-arm64 (Windows has build.ps1's own -Set and -Metadata). DIR is the folder that will be
{bin} (program-spec 97.1), FILE its FILES.txt, MD the release's shipped metadata (97.2), OUT the package's stage:
Linux's program/ or the Mac's Contents/. Every check runs before anything is written; a refusal names its rule and
exits 2. Then each file is copied under a temporary name, its bytes checked again, and renamed into place: on Linux all
into OUT; on the Mac code (a name with no '.' or ending in .dylib, MB-I1) into OUT/MacOS and the rest and the metadata
into OUT/Resources. Python's standard library only (the Mac's own Python 3.9 runs it).
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'release'))
import binread  # noqa: E402  (tools/release/binread.py, standard library only)

FORMS = {'linux-x86_64': 'linux', 'macos-arm64': 'macos'}
DATA = ('exam-share.txt', 'beacon.json', 'decoy-seed.txt')   # 97.1: the three data files FILES.txt names
META = ('root.json', 'timestamp.json', 'snapshot.json', 'targets.json')
OWN = ('dn-shell', 'dn-engine', 'deepnile', 'release.txt', 'ui', 'icons', 'licenses', 'profile.json')   # the program's own names (licenses: stage_licenses.py's folder)
PROGRAM_FORMS = (re.compile(r'^windows/DeepNile(?:-Test)?-.+\.msi$'), re.compile(r'^linux/DeepNile-.+-(?:x86_64|aarch64)\.run$'),
                 re.compile(r'^macos/DeepNile-.+-arm64\.dmg$'))   # 42.1, 91.1, 93.1: the program's own release files
LIB = re.compile(r'^lib.*\.so(?:\.[0-9.]+)?$')


class Stop(Exception):
    def __init__(self, rule, msg):
        Exception.__init__(self, '%s: %s' % (rule, msg))


def is_code(name):   # MB-I1: on the Mac a set file is code when its name has no '.' or ends in .dylib
    return '.' not in name or name.endswith('.dylib')


def sha_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return os.path.getsize(path), h.hexdigest()


def load_json(path, what):
    try:
        with open(path, 'rb') as f:
            raw = f.read()
        return raw, json.loads(raw.decode('utf-8'))
    except (OSError, ValueError, UnicodeDecodeError) as x:
        raise Stop(what, '%s is not JSON (%s)' % (os.path.basename(path), x))


def check_profile(set_dir, system, version):   # check 1
    pj = os.path.join(set_dir, 'profile.json')
    if not os.path.isfile(pj):
        raise Stop('the profile', 'the set holds no profile.json')
    _, doc = load_json(pj, 'the profile')
    if not isinstance(doc, dict) or doc.get('form') != 'deepnile-release-profile':
        raise Stop('the profile', "profile.json is not a release profile (its form is not 'deepnile-release-profile')")
    if doc.get('release') != version:
        raise Stop('the profile (BN-I1)', 'profile.json names release %r, the package is %s' % (doc.get('release'), version))
    binaries, blocks = [], []
    children = doc.get('children')
    for c in children if isinstance(children, list) else []:
        b = c.get('binary', {}).get(system) if isinstance(c, dict) and isinstance(c.get('binary'), dict) else None
        if not isinstance(b, str) or not b or '/' in b or '\\' in b:
            raise Stop('the profile', 'the child %r names no binary for %s' % (c.get('name') if isinstance(c, dict) else c, system))
        if b not in binaries:
            binaries.append(b)
        if c.get('program') == 'mt-block' and b not in blocks:
            blocks.append(b)
    if not binaries:
        raise Stop('the profile', 'profile.json names no child')
    if not blocks:
        raise Stop('the profile', 'profile.json names no mt-block child')
    return binaries, blocks


def check_files_txt(path, binaries, blocks):   # check 2: build.ps1 step 4's grammar
    try:
        with open(path, 'rb') as f:
            text = f.read().decode('utf-8')
    except (OSError, UnicodeDecodeError) as x:
        raise Stop('FILES.txt', '%s cannot be read (%s)' % (path, x))
    own = set(OWN) | {b.lower() for b in binaries if b not in blocks}
    out, seen = {}, set()
    for line in text.splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        w = line.split()
        if len(w) < 3 or not re.fullmatch(r'[0-9]+', w[1]) or not re.fullmatch(r'[0-9a-fA-F]{64}', w[2]):
            raise Stop('FILES.txt', "a line is not 'name size SHA-256': %r" % line)
        n, k = w[0], w[0].lower()
        if re.search(r'[\\/:]', n) or n in ('.', '..'):
            raise Stop('FILES.txt', 'it names %s, a name with a folder in it' % n)
        if k in own:
            raise Stop('FILES.txt', "it names %s, one of the program's own names" % n)
        if k in META or re.fullmatch(r'[0-9]+\.root\.json', k):
            raise Stop('FILES.txt (97.2)', 'it names %s, a name of the shipped metadata: a set never plants a first trust' % n)
        if k in seen:
            raise Stop('FILES.txt', 'it names %s twice' % n)
        seen.add(k)
        out[n] = (int(w[1]), w[2].lower())
    for need in blocks + list(DATA):
        if need not in out:
            raise Stop('FILES.txt (BN-I2)', 'it names no %s (a set names its mt-block binary and %s)' % (need, ', '.join(DATA)))
    return out


def check_list(set_dir, binaries, listed):   # check 3: exactly the list, each line met
    want = {'profile.json'} | set(binaries) | set(listed)
    have = set()
    for n in os.listdir(set_dir):
        p = os.path.join(set_dir, n)
        if os.path.islink(p) or not os.path.isfile(p):
            raise Stop('the closed list (BN-I2)', 'the set holds %s, which is not a plain file' % n)
        have.add(n)
    if want - have:
        raise Stop('the closed list (BN-I2)', 'the set lacks %s' % ', '.join(sorted(want - have)))
    if have - want:
        raise Stop('the closed list (BN-I2)', 'the set holds %s, which neither the profile nor FILES.txt names (FILES.txt itself never in it)'
                   % ', '.join(sorted(have - want)))
    sums = {}
    for n in sorted(have):
        sums[n] = sha_of(os.path.join(set_dir, n))
        if n in listed and sums[n] != listed[n]:
            raise Stop('the closed list (BN-I2)', '%s is %d bytes, %s..; its FILES.txt line says %d bytes, %s..'
                       % (n, sums[n][0], sums[n][1][:12], listed[n][0], listed[n][1][:12]))
    return sorted(have), sums


def check_kinds(set_dir, system, names, binaries):   # check 4
    kinds = {}
    for n in names:
        p = os.path.join(set_dir, n)
        k = binread.probe(p)
        kinds[n] = k
        if system == 'linux':
            if n in binaries or LIB.match(n):
                if k != 'elf':
                    raise Stop('the kinds', '%s is not an ELF file' % n)
                e = binread.elf(p)
                if e['bits'] != 64 or not e['little'] or e['machine'] != binread.EM_X86_64:
                    raise Stop('the kinds', '%s is an ELF file of %d bits, %s, machine %d: the form is 64-bit little-endian x86-64'
                               % (n, e['bits'], 'little-endian' if e['little'] else 'big-endian', e['machine']))
        else:
            if is_code(n):
                if k == 'fat':
                    raise Stop('the kinds (MB-I1)', '%s is a universal Mach-O: the set is arm64 alone (decision 169)' % n)
                if k != 'macho':
                    raise Stop('the kinds (MB-I1)', '%s is named as code (no . or .dylib) but is not a 64-bit Mach-O file' % n)
                if binread.macho(p)['cpu'] != binread.CPU_TYPE_ARM64:
                    raise Stop('the kinds (MB-I1)', '%s is a Mach-O file for another processor than arm64' % n)
            elif k in ('macho', 'macho-other', 'fat'):
                raise Stop('the kinds (MB-I1)', '%s is a Mach-O file named as data: code is a name with no . or ending in .dylib' % n)
    return kinds


def ours(base):
    return base.startswith('libggml') or base.startswith('libllama')


def check_ld(set_dir, system, names, kinds, blocks):   # check 5: P97's rule, MB-I5
    have = set(names)
    read = deps = 0
    if system == 'linux':
        for n in names:
            if kinds[n] != 'elf':
                continue
            e = binread.elf(os.path.join(set_dir, n))
            read += 1
            paths = e['runpath'] + e['rpath']
            for x in paths:
                if not (x in ('$ORIGIN', '${ORIGIN}') or x.startswith('$ORIGIN/') or x.startswith('${ORIGIN}/')):
                    raise Stop('LD (MB-I5)', '%s carries %r in its RUNPATH or RPATH: only $ORIGIN, never a build machine\'s folder' % (n, x))
            mine = [d for d in e['needed'] if ours(d)]
            for d in mine:
                deps += 1
                if d not in have:
                    raise Stop('LD (MB-I5)', '%s needs %s, which the set does not hold' % (n, d))
            if mine and not any(x in ('$ORIGIN', '${ORIGIN}') for x in paths):
                raise Stop('LD (MB-I5)', '%s needs %s but carries no RUNPATH of $ORIGIN: it would not find it in its own folder'
                           % (n, ', '.join(mine)))
        return read, deps
    infos = {n: binread.macho(os.path.join(set_dir, n)) for n in names if kinds[n] == 'macho'}
    near = ('@loader_path', '@loader_path/', '@executable_path', '@executable_path/')
    block_rp = [r for b in blocks if b in infos for r in infos[b]['rpaths']]
    for n, m in sorted(infos.items()):
        read += 1
        for r in m['rpaths']:
            if not (r.startswith('@loader_path') or r.startswith('@executable_path')):
                raise Stop('LD (MB-I5)', '%s carries the LC_RPATH %r: only @loader_path or @executable_path, never a build machine\'s folder' % (n, r))
        for d in m['deps']:
            base = d.rsplit('/', 1)[-1]
            if not ours(base):
                continue
            deps += 1
            if base not in have:
                raise Stop('LD (MB-I5)', '%s needs %s, which the set does not hold' % (n, base))
            if d.startswith('@rpath/') and d == '@rpath/' + base:
                if not any(r in near for r in m['rpaths'] + block_rp):
                    raise Stop('LD (MB-I5)', '%s needs %s with no LC_RPATH of @loader_path or @executable_path (in it or in mt-block)' % (n, d))
            elif d not in ('@loader_path/' + base, '@executable_path/' + base):
                raise Stop('LD (MB-I5)', '%s needs %s by the path %r: a set library is @rpath/, @loader_path/ or @executable_path/ and its name' % (n, base, d))
    return read, deps


def check_metadata(md, form, version, names, sums):   # check 6 (97.2, MB-I3)
    if not os.path.isdir(md):
        raise Stop('--metadata', 'no folder %s' % md)
    for n in META:
        if not os.path.isfile(os.path.join(md, n)):
            raise Stop('--metadata (97.2)', 'the folder has no %s (the four come together)' % n)
    docs = {}
    for n in META:
        raw, doc = load_json(os.path.join(md, n), '--metadata (97.2)')
        signed = doc.get('signed') if isinstance(doc, dict) else None
        if not isinstance(signed, dict) or signed.get('_type') != n[:-5]:
            raise Stop('--metadata (97.2)', "%s's signed._type is not %r" % (n, n[:-5]))
        docs[n] = (raw, signed)
    tg = docs['targets.json'][1].get('targets')
    if not isinstance(tg, dict):
        raise Stop('--metadata (97.2)', "targets.json's signed.targets is not an object")
    for path, info in tg.items():
        kind = info.get('custom', {}).get('kind') if isinstance(info, dict) and isinstance(info.get('custom'), dict) else None
        if kind == 'program' or any(f.match(path) for f in PROGRAM_FORMS):
            raise Stop('--metadata (97.2 step 1)', 'targets.json names the program target %s: the shipped targets are N\'s, which never name one' % path)
    rv = docs['root.json'][1].get('version')
    if not isinstance(rv, int) or isinstance(rv, bool) or rv < 1:
        raise Stop('--metadata (97.2)', "root.json's signed.version is %r, not a whole number from 1" % (rv,))
    want = set(META)
    for v in range(2, rv + 1):
        n = '%d.root.json' % v
        if not os.path.isfile(os.path.join(md, n)):
            raise Stop('--metadata (97.2)', 'the folder has no %s (root.json is version %d: 2.root.json to %d.root.json come with it)' % (n, rv, rv))
        want.add(n)
    for n in os.listdir(md):
        if n.lower() not in want or os.path.islink(os.path.join(md, n)):
            raise Stop('--metadata (97.2)', 'the folder holds %s, which is not root.json, timestamp.json, snapshot.json, targets.json%s' % (
                n, ' or 2.root.json to %d.root.json' % rv if rv > 1 else ' (root.json is version 1: no root chain)'))
    for v in range(2, rv + 1):
        n = '%d.root.json' % v
        raw, doc = load_json(os.path.join(md, n), '--metadata (97.2)')
        signed = doc.get('signed') if isinstance(doc, dict) else None
        if not isinstance(signed, dict) or signed.get('_type') != 'root' or signed.get('version') != v:
            raise Stop('--metadata (97.2)', '%s is not a root of version %d' % (n, v))
        if v == rv and raw != docs['root.json'][0]:
            raise Stop('--metadata (97.2)', '%s is not root.json\'s bytes (root.json is version %d)' % (n, rv))
    prefix = 'bin/%s/%s/' % (form, version)
    signed_bin = {p[len(prefix):]: i for p, i in tg.items() if p.startswith(prefix)}
    if set(signed_bin) != set(names):
        a, b = sorted(set(signed_bin) - set(names)), sorted(set(names) - set(signed_bin))
        raise Stop("the package's duty (97.1, MB-I3)", 'the set and the signed %s* targets differ:%s%s' % (
            prefix, (' signed but not in the set: %s;' % ', '.join(a)) if a else '', (' in the set but not signed: %s' % ', '.join(b)) if b else ''))
    for n in names:
        i = signed_bin[n]
        h = i.get('hashes', {}).get('sha256') if isinstance(i, dict) and isinstance(i.get('hashes'), dict) else None
        if not isinstance(i, dict) or i.get('length') != sums[n][0] or not isinstance(h, str) or h.lower() != sums[n][1]:
            raise Stop("the package's duty (97.1, MB-I3)", '%s is %d bytes, %s..; its signed target says %r bytes, %s..'
                       % (n, sums[n][0], sums[n][1][:12], i.get('length') if isinstance(i, dict) else None, (h or '?')[:12]))
    return sorted(want), rv


def main(argv):
    ap = argparse.ArgumentParser(prog='stage_net.py', description="the network's files into a Linux or Mac package (program-spec 98.3)")
    ap.add_argument('--form', required=True)
    ap.add_argument('--version', required=True)
    ap.add_argument('--set', required=True, dest='set_dir')
    ap.add_argument('--set-files', required=True)
    ap.add_argument('--metadata')
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    placed = []
    try:
        if a.form not in FORMS:
            raise Stop('--form', 'the form is linux-x86_64 or macos-arm64 (Windows: build.ps1): %r' % a.form)
        if not re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', a.version):
            raise Stop('--version', 'a release is MAJOR.MINOR.PATCH: %r' % a.version)
        if not os.path.isdir(a.set_dir):
            raise Stop('--set', 'no folder %s' % a.set_dir)
        if not os.path.isdir(a.out):
            raise Stop('--out', 'no folder %s (the package\'s stage is made first)' % a.out)
        system = FORMS[a.form]
        binaries, blocks = check_profile(a.set_dir, system, a.version)
        print('the profile: release %s, its children\'s binaries %s' % (a.version, ', '.join(binaries)))
        listed = check_files_txt(a.set_files, binaries, blocks)
        print('FILES.txt: %d files' % len(listed))
        names, sums = check_list(a.set_dir, binaries, listed)
        print('the closed list: %d files, each named, each FILES.txt line met' % len(names))
        kinds = check_kinds(a.set_dir, system, names, binaries)
        print('the kinds: %d %s files' % (sum(1 for k in kinds.values() if k in ('elf', 'macho')), 'ELF' if system == 'linux' else 'Mach-O'))
        read, deps = check_ld(a.set_dir, system, names, kinds, blocks)
        print('LD: %d files read, %d dependencies on ggml or llama, each in the set and found beside' % (read, deps))
        meta = []
        if a.metadata:
            meta, rv = check_metadata(a.metadata, a.form, a.version, names, sums)
            print('--metadata: %s, root version %d; the package\'s duty: %d bin targets of %s, each staged byte for byte'
                  % (', '.join(meta), rv, len(names), a.form))
        plan = []   # (source, destination, (size, sha256), mode)
        for n in names:
            sub = '' if system == 'linux' else ('MacOS' if is_code(n) else 'Resources')
            mode = 0o755 if (n in binaries or (system == 'macos' and is_code(n) and not n.endswith('.dylib'))) else 0o644
            plan.append((os.path.join(a.set_dir, n), os.path.join(a.out, sub, n), sums[n], mode))
        for n in meta:
            p = os.path.join(a.metadata, n)
            plan.append((p, os.path.join(a.out, '' if system == 'linux' else 'Resources', n), sha_of(p), 0o644))
        for _, dst, _, _ in plan:
            if os.path.lexists(dst):
                raise Stop('--out', '%s is there already: the program\'s own files are never replaced' % os.path.relpath(dst, a.out))
        for _, dst, _, _ in plan:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
        for src, dst, want, mode in plan:
            tmp = dst + '.stage-tmp'
            with open(src, 'rb') as fi, open(tmp, 'xb') as fo:
                for chunk in iter(lambda: fi.read(1 << 20), b''):
                    fo.write(chunk)
                fo.flush()
                os.fsync(fo.fileno())
            os.chmod(tmp, mode)
            if sha_of(tmp) != want:
                os.remove(tmp)
                raise Stop('the copy', '%s: its copy is not its bytes' % os.path.basename(dst))
            os.replace(tmp, dst)
            placed.append(dst)
        code = sum(1 for _, d, _, _ in plan if os.sep + 'MacOS' + os.sep in d)
        print('staged %d files: %s' % (len(plan), ('%d set files and %d of the metadata in %s' % (len(names), len(meta), a.out)) if system == 'linux'
                                       else '%d code in MacOS, %d data and %d of the metadata in Resources' % (code, len(names) - code, len(meta))))
        return 0
    except Stop as x:
        for p in placed:   # a copy that failed takes back what this run placed
            try:
                os.remove(p)
            except OSError:
                pass
        print('STOP %s' % x)
        return 2
    except binread.BinErr as x:
        print('STOP the kinds: a program or library file is damaged (%s)' % x)
        return 2
    except OSError as x:   # a file that cannot be read or written: what this run placed is taken back
        for p in placed:
            try:
                os.remove(p)
            except OSError:
                pass
        print('STOP the copy: %s' % x)
        return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
