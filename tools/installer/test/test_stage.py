"""tools/installer/stage_net.py's suite (docs/program-spec.md 98.9; round P98): ST1-ST6. Its ELF and Mach-O files are
written by the test itself (tiny, valid headers and links only), so it runs the same on Windows, Linux and the Mac.

    python tools/installer/test/test_stage.py [--keep]
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
STAGE = os.path.join(HERE, '..', 'stage_net.py')
sys.path.insert(0, os.path.join(HERE, '..', '..', 'release'))
import binread  # noqa: E402

RES = []
V = '0.2.0'
ARM64 = 0x0100000c


def check(name, ok, detail=''):
    RES.append(ok)
    print('%s  %s %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


# ---------------------------------------------------------------- tiny ELF and Mach-O files
def elf(needed=(), runpath=None, rpath=None, soname=None, bits=64, little=True, machine=62):
    if bits != 64 or not little:   # the header alone: its kind is what is refused
        ident = b'\x7fELF' + bytes([1 if bits == 32 else 2, 1 if little else 2, 1, 0]) + b'\0' * 8
        return ident + struct.pack('<HH' if little else '>HH', 3, machine) + b'\0' * 48
    strtab = bytearray(b'\0')

    def add(s):
        o = len(strtab)
        strtab.extend(s.encode() + b'\0')
        return o
    dyn = [(1, add(n)) for n in needed]
    if runpath is not None:
        dyn.append((29, add(runpath)))
    if rpath is not None:
        dyn.append((15, add(rpath)))
    if soname is not None:
        dyn.append((14, add(soname)))
    base = 0x400000
    n_dyn = len(dyn) + 3
    dyn_off = 64 + 2 * 56
    str_off = dyn_off + n_dyn * 16
    dyn += [(5, base + str_off), (10, len(strtab)), (0, 0)]
    total = str_off + len(strtab)
    ehdr = struct.pack('<16sHHIQQQIHHHHHH', b'\x7fELF' + bytes([2, 1, 1, 0]) + b'\0' * 8, 3, machine, 1, 0, 64, 0, 0, 64, 56, 2, 64, 0, 0)
    ph = struct.pack('<IIQQQQQQ', 1, 5, 0, base, base, total, total, 0x1000) + struct.pack('<IIQQQQQQ', 2, 6, dyn_off, base + dyn_off, base + dyn_off, n_dyn * 16, n_dyn * 16, 8)
    return ehdr + ph + b''.join(struct.pack('<qQ', t, v) for t, v in dyn) + bytes(strtab)


def macho(deps=(), rpaths=(), id_=None, cpu=ARM64, filetype=2):
    cmds = []

    def pathcmd(cmd, s, head):
        body = s.encode() + b'\0'
        size = (head + len(body) + 7) // 8 * 8
        fixed = struct.pack('<III', cmd, size, head) + (struct.pack('<III', 0, 0x10000, 0x10000) if head == 24 else b'')
        cmds.append(fixed + body + b'\0' * (size - head - len(body)))
    if id_:
        pathcmd(0xd, id_, 24)
    for d in deps:
        pathcmd(0xc, d, 24)
    for r in rpaths:
        pathcmd(0x8000001c, r, 12)
    blob = b''.join(cmds)
    return struct.pack('<IiiIIIII', 0xfeedfacf, cpu, 0, filetype, len(cmds), len(blob), 0, 0) + blob + b'\0' * 64


FAT = b'\xca\xfe\xba\xbe' + struct.pack('>I', 2) + b'\0' * 40


def profile(release=V, block='mt-block', node='mt-node'):
    return json.dumps({'form': 'deepnile-release-profile', 'form_version': 1, 'release': release, 'children': [
        {'name': 'mt-node', 'program': 'mt-node', 'binary': {'windows': 'mt-node.exe', 'linux': node, 'macos': node}},
        {'name': 'member', 'program': 'mt-block', 'binary': {'windows': 'mt-block.exe', 'linux': block, 'macos': block}}]}, indent=1).encode()


DATA = {'exam-share.txt': b'0', 'beacon.json': b'{}', 'decoy-seed.txt': b'seed\n'}


def linux_set():
    return {'profile.json': profile(), 'mt-node': elf(needed=['libc.so.6']),
            'mt-block': elf(needed=['libggml.so.0', 'libggml-base.so.0', 'libc.so.6'], runpath='$ORIGIN'),
            'libggml.so.0': elf(needed=['libggml-base.so.0', 'libstdc++.so.6'], runpath='$ORIGIN', soname='libggml.so.0'),
            'libggml-base.so.0': elf(needed=['libc.so.6'], soname='libggml-base.so.0'), **DATA}


def mac_set():
    return {'profile.json': profile(), 'mt-node': macho(deps=['/usr/lib/libSystem.B.dylib']),
            'mt-block': macho(deps=['@rpath/libggml.0.dylib', '@rpath/libggml-base.0.dylib', '/usr/lib/libSystem.B.dylib'], rpaths=['@executable_path']),
            'libggml.0.dylib': macho(deps=['@rpath/libggml-base.0.dylib', '/System/Library/Frameworks/Metal.framework/Versions/A/Metal'],
                                     id_='@rpath/libggml.0.dylib', filetype=6),
            'libggml-base.0.dylib': macho(deps=['/usr/lib/libSystem.B.dylib'], id_='@rpath/libggml-base.0.dylib', filetype=6), **DATA}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def files_txt(files, skip=('profile.json', 'mt-node')):
    return ''.join('%s %d %s built\n' % (n, len(b), sha(b)) for n, b in sorted(files.items()) if n not in skip).encode()


def meta(files, form, version=V, rv=1, extra_targets=None, chain=True):
    tg = {'bin/%s/%s/%s' % (form, version, n): {'length': len(b), 'hashes': {'sha256': sha(b)}, 'custom': {'kind': 'bin', 'version': version}}
          for n, b in files.items()}
    tg.update(extra_targets or {})
    root = json.dumps({'signed': {'_type': 'root', 'version': rv}, 'signatures': []}).encode()
    out = {'root.json': root, 'timestamp.json': json.dumps({'signed': {'_type': 'timestamp', 'version': 1}, 'signatures': []}).encode(),
           'snapshot.json': json.dumps({'signed': {'_type': 'snapshot', 'version': 1}, 'signatures': []}).encode(),
           'targets.json': json.dumps({'signed': {'_type': 'targets', 'version': 1, 'targets': tg}, 'signatures': []}).encode()}
    if chain:
        for v in range(2, rv + 1):
            out['%d.root.json' % v] = root if v == rv else json.dumps({'signed': {'_type': 'root', 'version': v}, 'signatures': []}).encode()
    return out


class Case:
    def __init__(self, root, form, files, ftxt=None, md=None, version=V):
        self.dir = tempfile.mkdtemp(prefix='st-', dir=root)
        self.set = os.path.join(self.dir, 'set')
        self.out = os.path.join(self.dir, 'out')
        os.makedirs(self.set)
        os.makedirs(self.out)
        for n, b in files.items():
            open(os.path.join(self.set, n), 'wb').write(b)
        self.ftxt = os.path.join(self.dir, 'FILES.txt')
        open(self.ftxt, 'wb').write(files_txt(files) if ftxt is None else ftxt)
        self.md = None
        if md is not None:
            self.md = os.path.join(self.dir, 'md')
            os.makedirs(self.md)
            for n, b in md.items():
                open(os.path.join(self.md, n), 'wb').write(b)
        self.form, self.version = form, version

    def run(self, version=None):
        argv = [sys.executable, STAGE, '--form', self.form, '--version', version or self.version, '--set', self.set, '--set-files', self.ftxt, '--out', self.out]
        if self.md:
            argv += ['--metadata', self.md]
        r = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.code, self.text = r.returncode, (r.stdout + r.stderr).strip()
        return self

    def tree(self):
        out = []
        for d, _, fs in os.walk(self.out):
            for f in fs:
                out.append(os.path.relpath(os.path.join(d, f), self.out).replace(os.sep, '/'))
        return sorted(out)

    def same(self, rel, b):
        p = os.path.join(self.out, *rel.split('/'))
        return os.path.isfile(p) and open(p, 'rb').read() == b


def cc(tool, *args):
    r = subprocess.run([tool] + list(args), capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError('%s %s: %s' % (tool, ' '.join(args), (r.stdout + r.stderr)[-300:]))


def st7(root):
    """98.9's real binaries: a small library and program built by the system's own compiler under P97's rules pass LD,
    and the same built without them are refused (gcc on Linux: RUNPATH $ORIGIN; clang on the Mac: @rpath and -rpath
    @executable_path); NOT RUN where neither is"""
    w = tempfile.mkdtemp(prefix='st7-', dir=root)
    src = {n: os.path.join(w, n) for n in ('lib.c', 'block.c', 'node.c')}
    for n, t in (('lib.c', 'int ggml_base_test(void) { return 42; }\n'),
                 ('block.c', 'extern int ggml_base_test(void);\nint main(void) { return ggml_base_test() == 42 ? 0 : 1; }\n'),
                 ('node.c', 'int main(void) { return 0; }\n')):
        with open(src[n], 'w') as f:
            f.write(t)

    def built(d, form):
        files = {'profile.json': profile()}
        files.update(DATA)
        for n in os.listdir(d):
            with open(os.path.join(d, n), 'rb') as f:
                files[n] = f.read()
        return Case(root, form, files).run()

    if sys.platform.startswith('linux') and os.uname().machine == 'x86_64' and shutil.which('gcc'):
        def linux(name, rpath):
            d = tempfile.mkdtemp(prefix=name + '-', dir=w)
            lib = os.path.join(d, 'libggml-base.so.0')
            cc('gcc', '-shared', '-fPIC', '-Wl,-soname,libggml-base.so.0', '-o', lib, src['lib.c'])
            cc('gcc', '-o', os.path.join(d, 'mt-block'), src['block.c'], lib, *(['-Wl,-rpath,' + rpath] if rpath else []))
            cc('gcc', '-o', os.path.join(d, 'mt-node'), src['node.c'])
            return d
        a = built(linux('good', '$ORIGIN'), 'linux-x86_64')
        b = built(linux('none', None), 'linux-x86_64')
        far = linux('far', '$ORIGIN:/home/dn/p97lin/b/bin')
        c = built(far, 'linux-x86_64')
        check('ST7 gcc (Linux): built with RUNPATH $ORIGIN, staged; without it, refused; with a build folder in it, refused',
              a.code == 0 and b.code == 2 and 'carries no RUNPATH of $ORIGIN' in b.text and c.code == 2 and "never a build machine's folder" in c.text,
              '(%s | %s | %s)' % tuple(x.text.splitlines()[-1][:120] if x.text else '' for x in (a, b, c)))
    elif sys.platform == 'darwin' and shutil.which('clang') and os.uname().machine == 'arm64':
        def mac(name, install_name, rpath):
            d = tempfile.mkdtemp(prefix=name + '-', dir=w)
            lib = os.path.join(d, 'libggml-base.0.dylib')
            cc('clang', '-arch', 'arm64', '-dynamiclib', '-install_name', install_name, '-o', lib, src['lib.c'])
            cc('clang', '-arch', 'arm64', '-o', os.path.join(d, 'mt-block'), src['block.c'], lib, *(['-Wl,-rpath,' + rpath] if rpath else []))
            cc('clang', '-arch', 'arm64', '-o', os.path.join(d, 'mt-node'), src['node.c'])
            return d
        a = built(mac('good', '@rpath/libggml-base.0.dylib', '@executable_path'), 'macos-arm64')
        b = built(mac('none', '@rpath/libggml-base.0.dylib', None), 'macos-arm64')
        far = mac('far', '@rpath/libggml-base.0.dylib', '/Users/dn/b/bin')
        c = built(far, 'macos-arm64')
        absd = tempfile.mkdtemp(prefix='abs-', dir=w)
        e = built(mac('abs', os.path.join(absd, 'libggml-base.0.dylib'), None), 'macos-arm64')
        check('ST7 clang (the Mac): @rpath with -rpath @executable_path, staged; @rpath with no LC_RPATH, refused; an LC_RPATH of a '
              'build folder, refused; an absolute install name, refused',
              a.code == 0 and b.code == 2 and 'with no LC_RPATH of @loader_path or @executable_path' in b.text and c.code == 2
              and "never a build machine's folder" in c.text and e.code == 2 and 'by the path' in e.text,
              '(%s)' % ' | '.join(x.text.splitlines()[-1][:110] if x.text else '' for x in (a, b, c, e)))
    else:
        print('ST7 NOT RUN: the real binaries are built on Linux x86-64 with gcc and on the Mac with clang (98.9)', flush=True)


def main():
    keep = '--keep' in sys.argv
    root = tempfile.mkdtemp(prefix='test-stage-')
    try:
        # the readers on the test's own files (the stage relies on them)
        p = os.path.join(root, 'r.so')
        open(p, 'wb').write(elf(needed=['libggml.so.0'], runpath='$ORIGIN:/home/x', soname='libr.so.1'))
        e = binread.elf(p)
        m = os.path.join(root, 'r.dylib')
        open(m, 'wb').write(macho(deps=['@rpath/libggml.0.dylib'], rpaths=['@loader_path'], id_='@rpath/r.dylib', filetype=6))
        mo = binread.macho(m)
        check('ST0 the readers', e['needed'] == ['libggml.so.0'] and e['runpath'] == ['$ORIGIN', '/home/x'] and e['soname'] == 'libr.so.1'
              and mo['deps'] == ['@rpath/libggml.0.dylib'] and mo['rpaths'] == ['@loader_path'] and mo['id'] == '@rpath/r.dylib'
              and binread.probe(m) == 'macho' and binread.probe(p) == 'elf', '(ELF %s; Mach-O %s)' % (e, mo))

        # ST1: a Linux stage
        L = linux_set()
        c = Case(root, 'linux-x86_64', L, md=meta(L, 'linux-x86_64')).run()
        want = sorted(list(L) + ['root.json', 'timestamp.json', 'snapshot.json', 'targets.json'])
        ok = c.code == 0 and c.tree() == want and all(c.same(n, b) for n, b in L.items()) and 'FILES.txt' not in c.tree()
        if os.name != 'nt':
            ok = ok and os.stat(os.path.join(c.out, 'mt-block')).st_mode & 0o777 == 0o755 and os.stat(os.path.join(c.out, 'beacon.json')).st_mode & 0o777 == 0o644
        check('ST1 a Linux stage: every file byte for byte in program/, the metadata beside, FILES.txt left out', ok, '(exit %d; %s)' % (c.code, c.text.splitlines()[-1:]))

        # ST2: a Mac stage, split by MB-I1
        M = mac_set()
        c = Case(root, 'macos-arm64', M, md=meta(M, 'macos-arm64', rv=2)).run()
        code = {'mt-node', 'mt-block', 'libggml.0.dylib', 'libggml-base.0.dylib'}
        want = sorted(['MacOS/' + n for n in code] + ['Resources/' + n for n in M if n not in code]
                      + ['Resources/' + n for n in ('root.json', 'timestamp.json', 'snapshot.json', 'targets.json', '2.root.json')])
        ok = c.code == 0 and c.tree() == want and all(c.same(('MacOS/' if n in code else 'Resources/') + n, b) for n, b in M.items())
        if os.name != 'nt':
            ok = ok and os.stat(os.path.join(c.out, 'MacOS', 'mt-node')).st_mode & 0o777 == 0o755
        check('ST2 a Mac stage: code in MacOS, data and the metadata (with the root chain) in Resources', ok, '(exit %d; %s)' % (c.code, c.tree() if c.code == 0 else c.text))

        # ST3: checks 1-4, each refused with nothing written
        def bad(name, form, files, expect, ftxt=None, md=None, version=None):
            c = Case(root, form, files, ftxt=ftxt, md=md).run(version)
            return (name, c.code == 2 and expect in c.text and c.tree() == [], c.text.splitlines()[-1] if c.text else '')
        L, M = linux_set(), mac_set()
        rows = [
            bad('another release', 'linux-x86_64', {**L, 'profile.json': profile('0.1.9')}, 'BN-I1'),
            bad('a child without its binary', 'linux-x86_64', {**L, 'profile.json': profile(node='')}, 'names no binary'),
            bad('a FILES.txt line not met', 'linux-x86_64', L, 'its FILES.txt line says',
                ftxt=files_txt({**L, 'beacon.json': b'{"x":1}'})),
            bad('a missing file', 'linux-x86_64', {k: v for k, v in L.items() if k != 'decoy-seed.txt'}, 'lacks decoy-seed.txt', ftxt=files_txt(L)),
            bad('another file', 'linux-x86_64', {**L, 'notes.txt': b'x'}, 'holds notes.txt', ftxt=files_txt(L)),
            bad('FILES.txt inside the set', 'linux-x86_64', {**L, 'FILES.txt': files_txt(L)}, 'holds FILES.txt', ftxt=files_txt(L)),
            bad('a name with a folder', 'linux-x86_64', L, 'a name with a folder', ftxt=files_txt(L) + b'lib/x.so 1 ' + b'0' * 64 + b' x\n'),
            bad("a program's own name", 'linux-x86_64', L, "program's own", ftxt=files_txt(L) + b'dn-engine 1 ' + b'0' * 64 + b' x\n'),
            bad('mt-node in FILES.txt', 'linux-x86_64', L, "program's own", ftxt=files_txt(L, skip=('profile.json',))),
            bad('a metadata name', 'linux-x86_64', L, 'shipped metadata', ftxt=files_txt(L) + b'3.root.json 1 ' + b'0' * 64 + b' x\n'),
            bad('no mt-block line', 'linux-x86_64', L, 'names no mt-block', ftxt=files_txt(L, skip=('profile.json', 'mt-node', 'mt-block'))),
            bad('a 32-bit ELF', 'linux-x86_64', {**L, 'libggml-base.so.0': elf(bits=32)}, 'the form is 64-bit'),
            bad("another machine's ELF", 'linux-x86_64', {**L, 'mt-node': elf(machine=183)}, 'machine 183'),
            bad('a program that is not ELF', 'linux-x86_64', {**L, 'mt-node': b'#!/bin/sh\n'}, 'not an ELF file'),
            bad('a Mach-O named as data', 'macos-arm64', {**M, 'beacon.json': macho()}, 'a Mach-O file named as data'),
            bad('data named as code', 'macos-arm64', {**M, 'libggml-base.0.dylib': b'{}'}, 'named as code'),
            bad('a universal Mach-O', 'macos-arm64', {**M, 'mt-node': FAT}, 'universal'),
            bad("an x86-64 Mach-O", 'macos-arm64', {**M, 'mt-node': macho(cpu=0x01000007)}, 'another processor'),
            bad('a Linux form named wrongly', 'linux-aarch64', L, 'linux-x86_64 or macos-arm64'),
        ]
        for n, ok, why in rows:
            check('ST3 refused: %s' % n, ok, '(%s)' % why)

        # ST4: LD
        rows = [
            bad('an ELF needing libggml with no RUNPATH', 'linux-x86_64', {**L, 'mt-block': elf(needed=['libggml.so.0'])}, 'no RUNPATH of $ORIGIN'),
            bad('an ELF with a build folder in its RUNPATH', 'linux-x86_64', {**L, 'mt-block': elf(needed=['libggml.so.0'], runpath='$ORIGIN:/home/dn/p97lin/b/bin')},
                "never a build machine's folder"),
            bad('an RPATH outside $ORIGIN', 'linux-x86_64', {**L, 'libggml-base.so.0': elf(rpath='/opt/x')}, "never a build machine's folder"),
            bad('a dependency missing from the set', 'linux-x86_64', {**L, 'mt-block': elf(needed=['libllama.so.0'], runpath='$ORIGIN')},
                'needs libllama.so.0, which the set does not hold'),
            bad('a Mach-O with an absolute path to libggml', 'macos-arm64', {**M, 'mt-block': macho(deps=['/Users/x/b/bin/libggml.0.dylib'], rpaths=['@executable_path'])}, 'by the path'),
            bad('an @rpath dependency with no LC_RPATH', 'macos-arm64', {**M, 'mt-block': macho(deps=['@rpath/libggml.0.dylib'])}, 'no LC_RPATH'),
            bad('an LC_RPATH outside the bundle', 'macos-arm64', {**M, 'libggml.0.dylib': macho(rpaths=['/opt/homebrew/lib'], filetype=6)}, 'LC_RPATH'),
            bad('a Mach-O dependency missing from the set', 'macos-arm64', {**M, 'mt-node': macho(deps=['@executable_path/libllama.0.dylib'])}, 'does not hold'),
        ]
        for n, ok, why in rows:
            check('ST4 refused: %s' % n, ok, '(%s)' % why)
        c = Case(root, 'macos-arm64', {**M, 'mt-node': macho(deps=['@loader_path/libggml-base.0.dylib'])}).run()
        check('ST4 taken: a Mach-O needing @loader_path/<its name>', c.code == 0, '(%s)' % c.text.splitlines()[-1:])

        # ST5: --metadata
        good = meta(L, 'linux-x86_64')
        tg = json.loads(good['targets.json'])
        less = json.loads(good['targets.json']); del less['signed']['targets']['bin/linux-x86_64/%s/beacon.json' % V]
        more = json.loads(good['targets.json']); more['signed']['targets']['bin/linux-x86_64/%s/extra.txt' % V] = {'length': 1, 'hashes': {'sha256': '0' * 64}}
        diff = json.loads(good['targets.json']); diff['signed']['targets']['bin/linux-x86_64/%s/mt-node' % V]['hashes']['sha256'] = '1' * 64
        prog = json.loads(good['targets.json']); prog['signed']['targets']['linux/DeepNile-%s-x86_64.run' % V] = {'length': 1, 'hashes': {'sha256': '0' * 64}}
        rows = [
            bad('a signed target missing from the set', 'linux-x86_64', {**L, 'notes.txt': b'x'}, 'in the set but not signed: notes.txt',
                ftxt=files_txt({**L, 'notes.txt': b'x'}), md=good),
            bad('a target missing', 'linux-x86_64', L, 'in the set but not signed: beacon.json', md={**good, 'targets.json': json.dumps(less).encode()}),
            bad('a target the set lacks', 'linux-x86_64', L, 'signed but not in the set: extra.txt', md={**good, 'targets.json': json.dumps(more).encode()}),
            bad('a hash that differs', 'linux-x86_64', L, 'its signed target says', md={**good, 'targets.json': json.dumps(diff).encode()}),
            bad('a targets.json naming a program', 'linux-x86_64', L, 'program target', md={**good, 'targets.json': json.dumps(prog).encode()}),
            bad('a gap in the root chain', 'linux-x86_64', L, 'has no 2.root.json', md=meta(L, 'linux-x86_64', rv=3, chain=False)),
            bad('the last root not root.json', 'linux-x86_64', L, "not root.json's bytes",
                md={**meta(L, 'linux-x86_64', rv=2), '2.root.json': json.dumps({'signed': {'_type': 'root', 'version': 2}, 'x': 1}).encode()}),
            bad('another file in the metadata', 'linux-x86_64', L, 'holds notes.txt', md={**good, 'notes.txt': b'x'}),
            bad('a role wrong', 'linux-x86_64', L, "snapshot.json's signed._type", md={**good, 'snapshot.json': good['timestamp.json']}),
            bad('targets of another version', 'linux-x86_64', L, 'differ', md=meta(L, 'linux-x86_64', version='0.1.9')),
        ]
        for n, ok, why in rows:
            check('ST5 refused: %s' % n, ok, '(%s)' % why)

        # ST6: a name already in OUT stops it before anything is copied
        c = Case(root, 'linux-x86_64', L, md=good)
        open(os.path.join(c.out, 'beacon.json'), 'wb').write(b'old')
        c.run()
        check('ST6 a name already in OUT stops it, nothing copied', c.code == 2 and 'there already' in c.text and c.tree() == ['beacon.json']
              and open(os.path.join(c.out, 'beacon.json'), 'rb').read() == b'old', '(%s)' % c.text.splitlines()[-1:])
        st7(root)
        k = sum(RES)
        print('== %d of %d checks pass' % (k, len(RES)))
        if RES and k == len(RES):
            print('ALL PASS')
        return 0 if k == len(RES) else 1
    finally:
        if keep:
            print('kept', root)
        else:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
