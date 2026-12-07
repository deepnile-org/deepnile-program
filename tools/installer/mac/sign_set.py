#!/usr/bin/env python3
"""Signs the code files of a release's Mac set before `targets --set` (docs/program-spec.md 98.4; round P98; MB-I2).

    bash tools/installer/mac/sign-set.sh DIR FILE "Developer ID Application: NAME (TEAMID)"

DIR is the ceremony's staged folder for macos-arm64 (program-spec 97.1), FILE its FILES.txt, given apart. The founder's
step, on the Mac, after the release lane stages DIR and before `dn_release.py targets --set`: the bin targets of
macos-arm64 are then the bytes as signed, so the engine's repair (97.3) puts back what the bundle's seal names.

1. The set is checked as the package will check it (stage_net.py's checks 1-4 for the Mac, the release its own
   profile's): the profile, FILES.txt's grammar, the closed list with every line met, MB-I1's kinds.
2. Every code file (a name with no '.' or ending in .dylib, MB-I1) is looked at with codesign:
   - signed by this identity's team, with the hardened runtime and a secure timestamp, and verified: left as it is;
   - signed by another team: it stops here, before anything is signed;
   - not signed, or signed by no team (the linker's own ad-hoc signature, which every arm64 build carries): signed.
3. Each file to sign is copied beside DIR, signed there with the hardened runtime and a secure timestamp (the libraries
   first, then the programs), verified, and checked again to be a thin arm64 Mach-O.
4. FILES.txt's new text is written beside it; the signed copies are renamed over their files; FILES.txt is renamed
   last. Each signed file's line gets its new size and SHA-256 and the note "signed", its unsigned line kept above it
   as a "# unsigned" comment (the release lane's reproducibility check is of the unsigned bytes).

A refusal or a codesign failure stops it before anything in DIR or FILE changes (exit 2). The identity "-" (ad-hoc, no
certificate, no timestamp) is the tests' only: a set signed so is no release's. A run stopped between its renames (a
crash, a full disk) leaves files that meet no line: the next run refuses them, and DIR is staged again.
Python's standard library and Apple's codesign only (the Mac's own Python 3.9 runs it). Nothing here holds a secret.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
import stage_net as S  # noqa: E402  (tools/installer/stage_net.py: the package's own checks, 98.3)

binread = S.binread
ID_FORM = re.compile(r'Developer ID Application: .+ \(([A-Z0-9]{10})\)')


class Stop(Exception):
    pass


def run(args):
    r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return r.returncode, r.stdout


def signature(path, team):
    """('ours' | 'sign' | 'other', the file's team or '')"""
    code, out = run(['codesign', '-dv', '--verbose=4', path])
    if code != 0:   # "code object is not signed at all"
        return 'sign', ''
    m = re.search(r'^TeamIdentifier=(.+)$', out, re.M)
    t = m.group(1).strip() if m else ''
    t = '' if t == 'not set' else t
    if t and t != team:
        return 'other', t
    m = re.search(r'flags=0x[0-9a-fA-F]+\(([^)]*)\)', out)
    flags = set(m.group(1).split(',')) if m else set()
    verified = run(['codesign', '--verify', '--strict', path])[0] == 0
    if team:
        ours = t == team and 'runtime' in flags and re.search(r'^Timestamp=', out, re.M) is not None and verified
    else:   # the tests' ad-hoc identity: our own ad-hoc signature, not the linker's
        ours = not t and 'adhoc' in flags and 'linker-signed' not in flags and 'runtime' in flags and verified
    return ('ours' if ours else 'sign'), t


def main(argv):
    if len(argv) != 3:
        print('sign-set.sh DIR FILE IDENTITY: the set\'s folder, its FILES.txt and the "Developer ID Application: NAME (TEAMID)" identity')
        return 2
    d, files_txt, ident = argv
    tmp = None
    try:
        if not os.path.isdir(d):
            raise Stop('DIR: no folder %s' % d)
        if not os.path.isfile(files_txt):
            raise Stop('FILE: no file %s' % files_txt)
        if os.path.realpath(os.path.dirname(os.path.abspath(files_txt))) == os.path.realpath(d):
            raise Stop('FILE (BN-I2): FILES.txt lies in the set\'s folder; it is given apart and never in the set')
        if ident == '-':
            team, ts = '', '--timestamp=none'
            print('the identity: "-" (ad-hoc, the tests\' only: no release is signed so)')
        else:
            m = ID_FORM.fullmatch(ident)
            if not m:
                raise Stop('the identity: a release\'s set is signed with "Developer ID Application: NAME (TEAMID)", its team at its end')
            team, ts = m.group(1), '--timestamp'
            print('the identity: a Developer ID Application of team %s' % team)
        if shutil.which('codesign') is None:
            raise Stop('codesign: not found (this runs on the Mac)')
        # 1. the set as the package will check it (98.3, checks 1-4), its release its own profile's
        try:
            with open(os.path.join(d, 'profile.json'), 'rb') as f:
                release = json.loads(f.read().decode('utf-8')).get('release')
        except (OSError, ValueError, AttributeError):
            release = None
        if not isinstance(release, str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', release):
            raise Stop('the profile: DIR/profile.json is not a release profile naming its release')
        try:
            binaries, blocks = S.check_profile(d, 'macos', release)
            listed = S.check_files_txt(files_txt, binaries, blocks)
            names, _ = S.check_list(d, binaries, listed)
            S.check_kinds(d, 'macos', names, binaries)
        except S.Stop as x:
            raise Stop(str(x))
        except binread.BinErr as x:
            raise Stop('the kinds: a program or library file is damaged (%s)' % x)
        print('the set: release %s, %d files, FILES.txt\'s %d lines met, the kinds MB-I1\'s' % (release, len(names), len(listed)))
        # 2. each code file's signature, before anything is signed
        code = sorted((n for n in names if S.is_code(n)), key=lambda n: (not n.endswith('.dylib'), n))   # the libraries first
        state = {n: signature(os.path.join(d, n), team) for n in code}
        other = ['%s (team %s)' % (n, t) for n, (s, t) in state.items() if s == 'other']
        if other:
            raise Stop('another team: %s %s signed by another team than %s; nothing was signed'
                       % (', '.join(other), 'is' if len(other) == 1 else 'are', team or 'the ad-hoc identity'))
        todo = [n for n in code if state[n][0] == 'sign']
        for n in code:
            if n not in todo:
                print('%s: signed by this team already, left as it is' % n)
        if not todo:
            print('signed 0 files: every code file of the set is this team\'s already; FILES.txt unchanged')
            return 0
        # 3. each one signed as a copy beside DIR (its own name, so codesign's identifier is the file's)
        tmp = tempfile.mkdtemp(prefix='.sign-set-', dir=os.path.dirname(os.path.abspath(d)))
        signed = {}
        for n in todo:
            p = os.path.join(tmp, n)
            shutil.copy2(os.path.join(d, n), p)
            c, out = run(['codesign', '--force', '--options', 'runtime', ts, '--sign', ident, p])
            if c != 0:
                raise Stop('codesign: %s could not be signed: %s' % (n, ' '.join(out.split())[-300:]))
            if signature(p, team)[0] != 'ours':
                raise Stop('codesign: %s was signed, but its signature is not this team\'s with the hardened runtime%s'
                           % (n, ' and a timestamp' if team else ''))
            if binread.probe(p) != 'macho' or binread.macho(p)['cpu'] != binread.CPU_TYPE_ARM64:
                raise Stop('the kinds (MB-I1): %s is no thin arm64 Mach-O after its signing' % n)
            signed[n] = S.sha_of(p)
        # 4. FILES.txt's new text, the renames, FILES.txt last
        with open(files_txt, 'rb') as f:
            text = f.read().decode('utf-8')
        nl = '\r\n' if '\r\n' in text else '\n'
        lines = []
        for line in text.splitlines():
            w = line.split()
            if w and not line.startswith('#') and w[0] in signed:
                lines += ['# unsigned ' + line, '%s %d %s signed' % (w[0], signed[w[0]][0], signed[w[0]][1])]
            else:
                lines.append(line)
        ftmp = files_txt + '.sign-tmp'
        with open(ftmp, 'wb') as f:
            f.write((nl.join(lines) + nl).encode('utf-8'))
            f.flush()
            os.fsync(f.fileno())
        for n in todo:
            os.replace(os.path.join(tmp, n), os.path.join(d, n))
            print('%s: signed, %d bytes, %s..%s' % (n, signed[n][0], signed[n][1][:12], '' if n in listed else ' (the profile\'s child: no FILES.txt line)'))
        os.replace(ftmp, files_txt)
        print('signed %d files (%d left as they were); FILES.txt written again: %d lines now signed, each unsigned line kept as a comment'
              % (len(todo), len(code) - len(todo), sum(1 for n in todo if n in listed)))
        return 0
    except Stop as x:
        print('STOP %s' % x)
        return 2
    except OSError as x:
        print('STOP the files: %s' % x)
        return 2
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
