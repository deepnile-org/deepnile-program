#!/usr/bin/env python3
"""DeepNile's package repositories (docs/program-spec.md 99.3; round P99), signed by the archive key. apt's on Ubuntu
(dpkg-deb reads each package's control), dnf's on Fedora (createrepo_c). The newest three versions are kept (an owner
may go back by his own command); older files given are named and left out.

    python3 tools/installer/linux/repo.py apt OUT DEB... --gpg-home DIR --sign-key FPR [--days 14] [--key ARCHIVE.asc]
    python3 tools/installer/linux/repo.py rpm OUT RPM... --gpg-home DIR --sign-key FPR --key ARCHIVE.asc

apt: OUT/pool/main/d/deepnile/<the .debs>, OUT/dists/stable/main/binary-amd64/Packages and Packages.gz, and
OUT/dists/stable/Release (Valid-Until DAYS after its Date, so a Release replayed later is refused) signed twice:
InRelease (clear-signed) and Release.gpg (detached, armored); with --key, OUT/deepnile.asc. A new Release is written at
least every seven days, a release or not (the release lane's step).
rpm: OUT/x86_64/<the .rpms>, OUT/x86_64/repodata/ (createrepo_c), repomd.xml.asc (detached, armored), and at the top
deepnile.repo (99.1's file) and deepnile.asc. OUT is made afresh; on any failure nothing is left in it.
DN_ARCHIVE_PASS: the key's passphrase (none when unset: tests only).
"""
import email.utils
import gzip
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from syspkg import REPO   # noqa: E402  (99.1's deepnile.repo, the same bytes the .rpm carries)

KEEP = 3


def stop(line, code=3):
    print("repo.py: " + line)
    sys.exit(code)


def run(args, **k):
    r = subprocess.run(args, capture_output=True, **k)
    if r.returncode != 0:
        stop("%s failed (%d): %s" % (args[0], r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").strip()[-400:]))
    return r.stdout


def vkey(v):
    return tuple(int(x) for x in v.split("."))


def newest(files, pattern):
    """the files whose names match pattern (the version its group 1), the newest KEEP; the rest named"""
    got = []
    for f in files:
        m = re.fullmatch(pattern, os.path.basename(f))
        if not m or not os.path.isfile(f):
            stop("%s is not a DeepNile package by its name" % f, 2)
        got.append((vkey(m.group(1)), f))
    got.sort(reverse=True)
    if len({v for v, _ in got}) != len(got):
        stop("one version is given twice", 2)
    for _, f in got[KEEP:]:
        print("left out (older than the newest %d): %s" % (KEEP, os.path.basename(f)))
    return [f for _, f in got[:KEEP]]


def gpg(home, *args):   # the files by name; the standard input carries the passphrase alone
    base = ["gpg", "--homedir", home, "--batch", "--yes", "--pinentry-mode", "loopback"]
    pw = os.environ.get("DN_ARCHIVE_PASS")
    base += ["--passphrase-fd", "0"] if pw else ["--passphrase", ""]
    return run(base + list(args), input=(pw.encode() if pw else None))


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def apt(out, debs, home, fpr, days, key):
    if not shutil.which("dpkg-deb"):
        stop("dpkg-deb is missing on this computer")
    debs = newest(debs, r"deepnile_(\d+\.\d+\.\d+)_amd64\.deb")
    pool = os.path.join(out, "pool", "main", "d", "deepnile")
    os.makedirs(pool)
    stanzas = []
    for f in reversed(debs):   # oldest first, as an index lists versions
        name = os.path.basename(f)
        shutil.copyfile(f, os.path.join(pool, name))
        ctl = run(["dpkg-deb", "--field", f]).decode("utf-8").rstrip("\n")
        if not re.search(r"^Package: deepnile$", ctl, re.M):
            stop("%s is not the deepnile package" % name, 2)
        stanzas.append("%s\nFilename: pool/main/d/deepnile/%s\nSize: %d\nSHA256: %s\n" % (ctl, name, os.path.getsize(f), sha(f)))
    rel = os.path.join(out, "dists", "stable")
    idx = os.path.join(rel, "main", "binary-amd64")
    os.makedirs(idx)
    text = "\n".join(stanzas).encode("utf-8")
    with open(os.path.join(idx, "Packages"), "wb") as f:
        f.write(text)
    with open(os.path.join(idx, "Packages.gz"), "wb") as f:
        f.write(gzip.compress(text, 9, mtime=0))
    now = time.time()
    lines = ["Origin: DeepNile", "Label: DeepNile", "Suite: stable", "Codename: stable",
             "Date: " + email.utils.formatdate(now, usegmt=True), "Valid-Until: " + email.utils.formatdate(now + days * 86400, usegmt=True),
             "Architectures: amd64", "Components: main", "Description: DeepNile's packages (program-spec 99.3)", "SHA256:"]
    for n in ("main/binary-amd64/Packages", "main/binary-amd64/Packages.gz"):
        p = os.path.join(rel, *n.split("/"))
        lines.append(" %s %16d %s" % (sha(p), os.path.getsize(p), n))
    with open(os.path.join(rel, "Release"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    gpg(home, "--local-user", fpr, "--clearsign", "--output", os.path.join(rel, "InRelease"), os.path.join(rel, "Release"))
    gpg(home, "--local-user", fpr, "--armor", "--detach-sign", "--output", os.path.join(rel, "Release.gpg"), os.path.join(rel, "Release"))
    if key:
        shutil.copyfile(key, os.path.join(out, "deepnile.asc"))
    print("apt repository: %d packages (%s); Release valid until %s" % (len(debs), ", ".join(os.path.basename(x) for x in debs),
                                                                     email.utils.formatdate(now + days * 86400, usegmt=True)))


def rpm(out, rpms, home, fpr, key):
    if not shutil.which("createrepo_c"):
        stop("createrepo_c is missing on this computer")
    if not key:
        stop("--key ARCHIVE.asc: dnf's repository carries the public key (deepnile.asc)", 2)
    rpms = newest(rpms, r"deepnile-(\d+\.\d+\.\d+)-1\.x86_64\.rpm")
    arch = os.path.join(out, "x86_64")
    os.makedirs(arch)
    for f in rpms:
        shutil.copyfile(f, os.path.join(arch, os.path.basename(f)))
    run(["createrepo_c", "--quiet", "--no-database", arch])
    md = os.path.join(arch, "repodata", "repomd.xml")
    gpg(home, "--local-user", fpr, "--armor", "--detach-sign", "--output", md + ".asc", md)
    with open(os.path.join(out, "deepnile.repo"), "w", encoding="utf-8", newline="\n") as f:
        f.write(REPO)
    shutil.copyfile(key, os.path.join(out, "deepnile.asc"))
    print("rpm repository: %d packages (%s)" % (len(rpms), ", ".join(os.path.basename(x) for x in rpms)))


def main(argv):
    if len(argv) < 4 or argv[1] not in ("apt", "rpm"):
        stop("repo.py apt|rpm OUT PACKAGE... --gpg-home DIR --sign-key FPR [--days 14] [--key ARCHIVE.asc]", 2)
    kind, out = argv[1], argv[2]
    files, opts, rest = [], {}, argv[3:]
    while rest:
        if rest[0].startswith("--"):
            if rest[0] not in ("--gpg-home", "--sign-key", "--days", "--key") or len(rest) < 2:
                stop("%s is not an option" % rest[0], 2)
            opts[rest[0]] = rest[1]
            rest = rest[2:]
        else:
            files.append(rest[0])
            rest = rest[1:]
    if not files or "--gpg-home" not in opts or "--sign-key" not in opts:
        stop("a repository needs its packages, --gpg-home DIR and --sign-key FPR", 2)
    if os.path.exists(out):
        stop("%s is there already: a repository is made afresh" % out, 2)
    parent = os.path.dirname(os.path.abspath(out))
    work = tempfile.mkdtemp(prefix=".dn-repo-", dir=parent)
    try:
        if kind == "apt":
            apt(work, files, opts["--gpg-home"], opts["--sign-key"], float(opts.get("--days", "14")), opts.get("--key"))
        else:
            rpm(work, files, opts["--gpg-home"], opts["--sign-key"], opts.get("--key"))
        os.replace(work, out)
    finally:
        if os.path.exists(work):
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv)
