#!/usr/bin/env python3
"""DeepNile's system packages for Linux (docs/program-spec.md 99.1, 99.2; round P99): deepnile_<V>_amd64.deb (Debian
13, Ubuntu 24.04 and later) and deepnile-<V>-1.x86_64.rpm (Fedora 41 and later), both from build.sh's stage, the same
bytes as the .run's program folder: nothing is built again. The .deb is made on Ubuntu (dpkg-deb, dpkg-shlibdeps), the
.rpm on Fedora (rpmbuild, rpmsign), each by its own family's tools.

    python3 tools/installer/linux/syspkg.py deb STAGE VERSION OUT --key ARCHIVE.asc
    python3 tools/installer/linux/syspkg.py rpm STAGE VERSION OUT --key ARCHIVE.asc --gpg-home DIR --sign-key FPR

STAGE holds program/ (build.sh's stage). ARCHIVE.asc is the archive key's public half (99.3), which every package
carries; the .rpm is signed by its private half (rpm 6 installs no unsigned package), DN_ARCHIVE_PASS its passphrase.
Every failure stops the tool with its line, and nothing is left in OUT (99.8). Prints the package's path and SHA-256.
"""
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

PROGRAMS = {"dn-shell", "dn-engine", "mt-node", "mt-block", "pkgcheck.sh"}   # 0755 (pack.py's list and the check)
APP_ID = "org.deepnile.DeepNile"
ICONS = (16, 22, 24, 32, 48, 64, 128, 256)
HERE = os.path.dirname(os.path.abspath(__file__))
SUMMARY = "DeepNile: free AI on your own computer, shared with the network"
DESCRIPTION = ("DeepNile runs AI models on your own computer and, when you allow it, lends its spare time to a\n"
               "network of computers like it. Your conversations stay on your device.")
ENTRY = ("[Desktop Entry]\nType=Application\nVersion=1.5\nName=DeepNile\nExec=/opt/deepnile/dn-shell\nIcon=%s\n"
         "StartupWMClass=%s\nStartupNotify=true\nTerminal=false\nCategories=Network;\n") % (APP_ID, APP_ID)   # 90.3's, no version line
# program-spec 137.4: the entry that names DeepNile as the program of deepnile: addresses (a friend's invite link), hidden
# from the menus; the distribution's own triggers write the folder's list of programs by address
LINK_ENTRY = ("[Desktop Entry]\nType=Application\nVersion=1.5\nName=DeepNile\nExec=/opt/deepnile/dn-shell --link %%u\nIcon=%s\n"
              "Terminal=false\nNoDisplay=true\nMimeType=x-scheme-handler/deepnile;\n") % APP_ID
SOURCES = "Types: deb\nURIs: https://deepnile.net/apt\nSuites: stable\nComponents: main\nArchitectures: amd64\nSigned-By:\n"


def sources_text(asc):
    """99.1's deepnile.sources: the archive key inside its Signed-By (deb822: each line indented, an empty one a "."),
    so the source and its key are one conffile: a removal keeps both (a source whose key file had gone would stop every
    later apt update with an error until the purge), the purge takes both"""
    lines = asc.decode("ascii").strip().splitlines()
    return SOURCES + "".join(" %s\n" % (ln.rstrip() if ln.strip() else ".") for ln in lines)
# 127.1: the line's first word stays the script, so its Version option still applies (apt names the option by the
# line's first word); with the script gone (a package manager that read this file before a removal: PackageKit's
# daemon, Synaptic) the line ends 0 and the system's other installs go on (SY-I3); a refusal still ends 1 (SY-I2)
APTCONF = ('// DeepNile (program-spec 99.5, 127): the release keys check a new DeepNile package before dpkg runs it\n'
           'DPkg::Pre-Install-Pkgs { "/opt/deepnile/pkgcheck.sh deb || test ! -e /opt/deepnile/pkgcheck.sh"; };\n'
           'DPkg::Tools::Options::/opt/deepnile/pkgcheck.sh::Version "2";\n'
           '// 128.3: after every update of the indexes, the versions they offer are checked and the others kept out (never failing it)\n'
           'APT::Update::Post-Invoke-Success { "/opt/deepnile/pkgcheck.sh index || true"; };\n')
REPO = ("[deepnile]\nname=DeepNile\nbaseurl=https://deepnile.net/rpm/$basearch\nenabled=1\ngpgcheck=1\nrepo_gpgcheck=1\n"
        "gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-deepnile\n")
ACTIONS = ("# DeepNile (program-spec 99.5): the release keys check the incoming DeepNile package before the transaction\n"
           "pre_transaction:deepnile:in:raise_error=1:/opt/deepnile/pkgcheck.sh rpm ${pkg.version} ${pkg.repo_id} "
           "${pkg.location} ${conf.cachedir}\n"
           "# 131.3: after every load of the metadata, the versions our repository offers are checked and the others kept out\n"
           "repos_loaded::::/opt/deepnile/pkgcheck.sh rpm-index ${conf.cachedir}\n")
KEEPOUT = "/etc/dnf/repos.override.d/90-deepnile.repo"   # 131.1: pkgcheck.sh's keep-out file, gone with the removal
MARK = "/opt/deepnile/.changing"   # 99.6: the folder is being changed (the engine starts no child meanwhile)
# 105.5: Ubuntu allows WebKit's sandbox (a user namespace) only to programs a profile names; ours, in the form of
# Ubuntu's own profiles for the programs it knows (epiphany, chrome, obsidian): nothing confined, the namespace allowed.
# It names /opt/deepnile/dn-shell alone, a path only root can write (SB-I2). The .deb only: Fedora has no such rule.
APPARMOR = ("abi <abi/4.0>,\ninclude <tunables/global>\n\nprofile deepnile /opt/deepnile/dn-shell flags=(unconfined) {\n"
            "  userns,\n\n  # Site-specific additions and overrides. See local/README for details.\n"
            "  include if exists <local/deepnile>\n}\n")


def stop(line, code=3):
    print("syspkg.py: " + line)
    sys.exit(code)


def run(args, **k):
    r = subprocess.run(args, capture_output=True, text=True, **k)
    if r.returncode != 0:
        stop("%s failed (%d): %s" % (args[0], r.returncode, (r.stdout + r.stderr).strip()[-400:]))
    return r.stdout


def need(*tools):
    for t in tools:
        if not shutil.which(t):
            stop("%s is missing on this computer" % t)


def read_stage(stage, version):
    """the program folder's files (relative names), refused when a link is in it or release.txt is not VERSION"""
    prog = os.path.join(stage, "program")
    if not os.path.isfile(os.path.join(prog, "release.txt")):
        stop("the stage has no program/release.txt", 2)
    with open(os.path.join(prog, "release.txt"), encoding="utf-8") as f:
        if f.read().strip() != version:
            stop("the stage's release.txt is not %s" % version, 2)
    files = []
    for d, dirs, fs in os.walk(prog):
        dirs.sort()
        for n in sorted(fs + [x for x in dirs if os.path.islink(os.path.join(d, x))]):
            full = os.path.join(d, n)
            rel = os.path.relpath(full, prog).replace(os.sep, "/")
            if os.path.islink(full):
                stop("a link in the stage: program/%s" % rel, 2)
            files.append(rel)
    for n in ("dn-shell", "dn-engine", "release.txt"):
        if n not in files:
            stop("the stage lacks program/%s" % n, 2)
    for n in ICONS:
        if "icons/deepnile-%d.png" % n not in files:
            stop("the stage lacks program/icons/deepnile-%d.png" % n, 2)
    if "installed-by" in files or "pkgcheck.sh" in files:
        stop("the stage holds installed-by or pkgcheck.sh: they are the package's own", 2)
    if "licenses/LICENSES.txt" not in files:
        stop("the stage lacks program/licenses/LICENSES.txt (build.sh stages the licence texts: stage_licenses.py)", 2)
    return prog, files


def licence_rows(prog):
    """the stage's own list of its licence texts (stage_licenses.py wrote it): [(file, component, licence, its bytes)],
    in the list's order; a line that names no file of the folder, or a file of the folder no line names, stops the tool"""
    folder = os.path.join(prog, "licenses")
    with open(os.path.join(folder, "LICENSES.txt"), encoding="utf-8") as f:
        lines = [ln for ln in f.read().splitlines() if ln.strip() and not ln.startswith("#")]
    rows = []
    for ln in lines:
        w = [x.strip() for x in ln.split(" | ")]
        if len(w) != 3 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.(?:txt|md)", w[0]) or not os.path.isfile(os.path.join(folder, w[0])):
            stop("the stage's licenses/LICENSES.txt has a line that is not 'FILE | COMPONENT | LICENCE' of a file beside it: %r" % ln[:80], 2)
        with open(os.path.join(folder, w[0]), "rb") as f:
            rows.append((w[0], w[1], w[2], f.read()))
    named = {r[0] for r in rows} | {"LICENSES.txt"}
    if not rows or set(os.listdir(folder)) != named or len(named) != len(rows) + 1:
        stop("the stage's licenses folder and its LICENSES.txt do not name the same files", 2)
    return rows


def copyright_text(rows):
    """Debian's /usr/share/doc/deepnile/copyright (Debian Policy 12.5: the copyright and the distribution licence,
    verbatim): who made the package, then every licence text of the package as it is, under a line that names its part.
    Plain text, not the machine-readable form: the texts are the parts' own files and are not reflowed to fit one."""
    out = ("DeepNile, packaged by its makers: https://deepnile.com\n\n"
           "Copyright 2026 MT THEMES LTD. DeepNile is licensed under the Apache License 2.0. The parts it carries keep\n"
           "their own licences. Every text below is also a file in /opt/deepnile/licenses, under the name given.\n")
    for name, comp, lic, data in rows:
        text = data.decode("utf-8", "replace").replace("\r\n", "\n")
        out += "\n" + "-" * 72 + "\n%s\n%s (/opt/deepnile/licenses/%s)\n" % (comp, lic, name) + "-" * 72 + "\n\n" + text
        if not text.endswith("\n"):
            out += "\n"
    return out


def put(path, data, mode):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    os.chmod(path, mode)


def payload(root, prog, files, kind, key_asc):
    """the files as installed, under root: /opt/deepnile, the desktop entry, the icons, the repository and the check"""
    opt = os.path.join(root, "opt", "deepnile")
    for rel in files:
        dst = os.path.join(opt, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(prog, *rel.split("/")), dst)
        os.chmod(dst, 0o755 if rel in PROGRAMS else 0o644)
    put(os.path.join(opt, "installed-by"), kind + "\n", 0o644)
    with open(os.path.join(HERE, "pkgcheck.sh"), "rb") as f:
        put(os.path.join(opt, "pkgcheck.sh"), f.read(), 0o755)
    put(os.path.join(root, "usr", "share", "applications", APP_ID + ".desktop"), ENTRY, 0o644)
    put(os.path.join(root, "usr", "share", "applications", APP_ID + ".link.desktop"), LINK_ENTRY, 0o644)   # 137.4
    # the licences where each family looks for them (round P145, E.14 (m)), beside the texts /opt/deepnile/licenses holds
    # on every system: Debian's one copyright file; Fedora's licence folder, each text a file of its own (%license)
    rows = licence_rows(prog)
    if kind == "deb":
        put(os.path.join(root, "usr", "share", "doc", "deepnile", "copyright"), copyright_text(rows), 0o644)
    else:
        for name, _, _, data in rows:
            put(os.path.join(root, "usr", "share", "licenses", "deepnile", name), data, 0o644)
    for n in ICONS:
        with open(os.path.join(prog, "icons", "deepnile-%d.png" % n), "rb") as f:
            put(os.path.join(root, "usr", "share", "icons", "hicolor", "%dx%d" % (n, n), "apps", APP_ID + ".png"), f.read(), 0o644)
    with open(key_asc, "rb") as f:
        asc = f.read()
    if b"BEGIN PGP PUBLIC KEY BLOCK" not in asc:
        stop("%s is not an armored OpenPGP public key" % key_asc, 2)
    if kind == "deb":
        gh = tempfile.mkdtemp(prefix="dn-gpg-")   # a home of its own: reading the key writes nothing of the builder's
        try:
            readable = subprocess.run(["gpg", "--homedir", gh, "--batch", "--show-keys"], input=asc, capture_output=True).returncode == 0
        finally:
            subprocess.run(["gpgconf", "--homedir", gh, "--kill", "all"], capture_output=True)
            shutil.rmtree(gh, ignore_errors=True)
        if not readable:
            stop("gpg cannot read the archive key %s" % key_asc, 2)
        put(os.path.join(root, "etc", "apt", "sources.list.d", "deepnile.sources"), sources_text(asc), 0o644)
        # not a conffile, on purpose: a hook kept after a removal would name a pkgcheck.sh that is gone and stop every
        # later apt run; the package's own file goes with it (lintian's reading is named, 99.11)
        put(os.path.join(root, "etc", "apt", "apt.conf.d", "50deepnile"), APTCONF, 0o644)
        put(os.path.join(root, "etc", "apparmor.d", "deepnile"), APPARMOR, 0o644)   # a conffile (105.5)
    else:
        put(os.path.join(root, "etc", "yum.repos.d", "deepnile.repo"), REPO, 0o644)
        put(os.path.join(root, "etc", "pki", "rpm-gpg", "RPM-GPG-KEY-deepnile"), asc, 0o644)
        put(os.path.join(root, "etc", "dnf", "libdnf5-plugins", "actions.d", "deepnile.actions"), ACTIONS, 0o644)
    for d, dirs, fs in os.walk(root):
        for x in dirs:
            os.chmod(os.path.join(d, x), 0o755)


def elf_files(root):
    out = []
    for d, _, fs in os.walk(root):
        for n in fs:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                if f.read(4) == b"\x7fELF":
                    out.append(p)
    return sorted(out)


# ---------------------------------------------------------------- the .deb (99.2)
PKQUIT = """# 127.2: a running PackageKit read apt's configuration (or dnf's plugins) at its start: asked to quit, so its next start
# reads this change. Never started by this; never from inside PackageKit's own transaction (the call would cancel the
# person's queued ones); never failing the step
pk_quit() {
  command -v systemctl > /dev/null 2>&1 && command -v busctl > /dev/null 2>&1 || return 0
  systemctl is-active --quiet packagekit.service 2> /dev/null || return 0
  p=$$
  while [ -n "$p" ] && [ "$p" -gt 1 ] 2> /dev/null; do
    [ "$(cat /proc/$p/comm 2> /dev/null)" = packagekitd ] && return 0
    p=$(sed -n 's/^PPid:[[:space:]]*//p' /proc/$p/status 2> /dev/null)
  done
  busctl --system --timeout=5 call org.freedesktop.PackageKit /org/freedesktop/PackageKit org.freedesktop.PackageKit SuggestDaemonQuit > /dev/null 2>&1 || return 0
  # 127.2a: it may quit only at its next check (0-10 s), taking a transaction meanwhile: waited for, at most 20 s,
  # while this step holds dpkg's lock
  n=0
  while [ $n -lt 20 ] && systemctl is-active --quiet packagekit.service 2> /dev/null; do sleep 1; n=$((n + 1)); done
  return 0
}
"""
DEB_PRERM = "#!/bin/sh\n# DeepNile (program-spec 99.6): the folder is being changed\nset -e\ncase \"$1\" in\n  upgrade|remove|deconfigure|failed-upgrade) [ -d /opt/deepnile ] && : > %s ;;\nesac\nexit 0\n" % MARK
DEB_POSTINST = ("#!/bin/sh\n# DeepNile (program-spec 99.6): the folder is whole again\nset -e\n" + PKQUIT.replace("%", "%%") + "case \"$1\" in\n"
                "  configure|abort-remove|abort-deconfigure|abort-upgrade) rm -f %s ;;\nesac\n"
                "# 128.2: the pins file (the installed version allowed, every unchecked one kept out); never failing the step\n"
                "[ \"$1\" = configure ] && { /opt/deepnile/pkgcheck.sh pins || true; }\n"
                "[ \"$1\" = configure ] && { pk_quit || true; }\n"
                "# 105.5: WebKit's sandbox allowed to /opt/deepnile/dn-shell where AppArmor is on (dh_apparmor's step); a parser\n"
                "# that refuses never fails the install (SB-I5): the frame's own check then says so\n"
                "if [ \"$1\" = configure ] && [ -f /etc/apparmor.d/deepnile ] && command -v aa-enabled > /dev/null 2>&1 && aa-enabled --quiet 2> /dev/null; then\n"
                "  apparmor_parser -r -T -W /etc/apparmor.d/deepnile || true\nfi\nexit 0\n") % MARK
DEB_POSTRM = ("#!/bin/sh\n# DeepNile (program-spec 99.6): removed (the mark goes, so the engine sees the folder gone), or a step undone\nset -e\n"
              + PKQUIT.replace("%", "%%") +
              "case \"$1\" in\n  remove|purge|abort-install|abort-upgrade|disappear) rm -f %s; [ \"$1\" = abort-upgrade ] || rmdir /opt/deepnile 2>/dev/null || true ;;\nesac\n"
              "case \"$1\" in\n  remove|purge) pk_quit || true ;;\nesac\n"
              "# 128.2, 128.5: the pins file (where apt reads its preferences) and the check's state go with the program\n"
              "case \"$1\" in\n  remove|purge) d=''; eval \"$(apt-config shell d Dir::Etc::PreferencesParts/d 2> /dev/null)\" 2> /dev/null || true\n"
              "    rm -f \"${d:-/etc/apt/preferences.d/}deepnile\" 2> /dev/null || true; rm -rf /var/lib/deepnile/pkgcheck; rmdir /var/lib/deepnile 2> /dev/null || true ;;\nesac\n"
              "# 105.5: the purge unloads the profile by its name and removes its cache and local file (dh_apparmor's purge)\n"
              "if [ \"$1\" = purge ]; then\n"
              "  [ -w /sys/kernel/security/apparmor/.remove ] && printf deepnile 2> /dev/null > /sys/kernel/security/apparmor/.remove || true\n"
              "  rm -f /etc/apparmor.d/local/deepnile /var/cache/apparmor/*/deepnile 2> /dev/null || true\nfi\nexit 0\n") % MARK


def build_deb(stage, version, out, key_asc):
    need("dpkg-deb", "dpkg-shlibdeps", "gpg")
    prog, files = read_stage(stage, version)
    t = tempfile.mkdtemp(prefix="dn-syspkg-")
    try:
        root = os.path.join(t, "root")
        payload(root, prog, files, "deb", key_asc)
        size = 0
        for d, _, fs in os.walk(root):
            for n in fs:
                size += (os.path.getsize(os.path.join(d, n)) + 1023) // 1024
        src = os.path.join(t, "src")   # dpkg-shlibdeps reads debian/control from where it runs
        os.makedirs(os.path.join(src, "debian"))
        put(os.path.join(src, "debian", "control"), "Source: deepnile\n\nPackage: deepnile\nArchitecture: amd64\n", 0o644)
        libdirs = sorted({os.path.dirname(p) for p in elf_files(root)})
        sv = run(["dpkg-shlibdeps", "-O", "--ignore-missing-info"] + ["-l" + x for x in libdirs] + elf_files(root), cwd=src)
        m = re.search(r"^shlibs:Depends=(.*)$", sv, re.M)
        deps = [x.strip() for x in (m.group(1).split(",") if m else []) if x.strip()]
        # program-spec 100: the engine opens libcurl and OpenSSL's libcrypto when it runs, so dpkg-shlibdeps sees neither
        deps = [x for x in deps if not x.startswith("deepnile")] + ["libcurl4t64 | libcurl4", "libssl3t64 | libssl3 | libssl4",
                                                                    "libsecret-1-0", "util-linux"]
        ctl = ("Package: deepnile\nVersion: %s\nArchitecture: amd64\nMaintainer: DeepNile <support@deepnile.com>\n"
               "Installed-Size: %d\nSection: net\nPriority: optional\nHomepage: https://deepnile.com\nDepends: %s\n"
               "Recommends: libx11-6, libxext6\nDescription: %s\n%s\n") % (
            version, size, ", ".join(deps), SUMMARY, "\n".join(" " + ln for ln in DESCRIPTION.splitlines()))
        put(os.path.join(root, "DEBIAN", "control"), ctl, 0o644)
        put(os.path.join(root, "DEBIAN", "conffiles"), "/etc/apt/sources.list.d/deepnile.sources\n/etc/apparmor.d/deepnile\n", 0o644)
        for n, body in (("prerm", DEB_PRERM), ("postinst", DEB_POSTINST), ("postrm", DEB_POSTRM)):
            put(os.path.join(root, "DEBIAN", n), body, 0o755)
        os.chmod(os.path.join(root, "DEBIAN"), 0o755)
        name = "deepnile_%s_amd64.deb" % version
        tmp = os.path.join(t, name)
        run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", root, tmp])
        return finish(tmp, out, name)
    finally:
        shutil.rmtree(t, ignore_errors=True)


# ---------------------------------------------------------------- the .rpm (99.2)
RPM_SPEC = """# DeepNile's .rpm (program-spec 99.2), written by syspkg.py: the payload is build.sh's stage as installed
%%global debug_package %%{nil}
%%global __os_install_post %%{nil}
%%global _build_id_links none
%%global _binary_payload w19.zstdio
Name: deepnile
Version: %(version)s
Release: 1
Summary: %(summary)s
License: LicenseRef-DeepNile
URL: https://deepnile.com
BuildArch: x86_64
Requires: libcurl.so.4()(64bit)
Requires: (libcrypto.so.4()(64bit) or libcrypto.so.3()(64bit))
Requires: libsecret
Requires: util-linux
Requires: libdnf5-plugin-actions
Recommends: libX11
Recommends: libXext

%%description
%(description)s

%%install
cp -a %(payload)s/. %%{buildroot}/

%%pre
mkdir -p /opt/deepnile && : > %(mark)s

%%preun
if [ "$1" = 0 ]; then : > %(mark)s; fi

%%post
/opt/deepnile/pkgcheck.sh rpm-post %(version)s || :
%(pkquit)spk_quit || :

%%postun
if [ "$1" = 0 ]; then rm -f %(mark)s; rmdir /opt/deepnile 2>/dev/null || :; rm -rf /var/lib/deepnile/pkgcheck; rmdir /var/lib/deepnile 2>/dev/null || :; rm -f %(keepout)s; fi
%(pkquit)sif [ "$1" = 0 ]; then pk_quit || :; fi

%%posttrans
rm -f %(mark)s

%%files
%%defattr(-,root,root,-)
/opt/deepnile
/usr/share/applications/%(app)s.desktop
/usr/share/applications/%(app)s.link.desktop
%(icons)s
%%dir /usr/share/licenses/deepnile
%(licenses)s
%%config(noreplace) /etc/yum.repos.d/deepnile.repo
/etc/pki/rpm-gpg/RPM-GPG-KEY-deepnile
/etc/dnf/libdnf5-plugins/actions.d/deepnile.actions
"""


def build_rpm(stage, version, out, key_asc, home, fpr):
    need("rpmbuild", "rpmsign", "gpg")
    if not home or not fpr:
        stop("an .rpm is signed: --gpg-home DIR --sign-key FPR (rpm 6 installs no unsigned package)", 2)
    prog, files = read_stage(stage, version)
    t = tempfile.mkdtemp(prefix="dn-syspkg-")
    try:
        root = os.path.join(t, "payload")
        payload(root, prog, files, "rpm", key_asc)
        spec = os.path.join(t, "deepnile.spec")
        icons = "\n".join("/usr/share/icons/hicolor/%dx%d/apps/%s.png" % (n, n, APP_ID) for n in ICONS)
        licenses = "\n".join("%%license /usr/share/licenses/deepnile/%s" % r[0] for r in licence_rows(prog))
        put(spec, RPM_SPEC % {"version": version, "summary": SUMMARY, "description": DESCRIPTION, "payload": root,
                              "mark": MARK, "app": APP_ID, "icons": icons, "licenses": licenses, "pkquit": PKQUIT, "keepout": KEEPOUT}, 0o644)
        top = os.path.join(t, "top")
        run(["rpmbuild", "-bb", "--quiet", "--define", "_topdir " + top, "--define", "_rpmdir " + os.path.join(t, "rpms"), spec])
        name = "deepnile-%s-1.x86_64.rpm" % version
        tmp = os.path.join(t, "rpms", "x86_64", name)
        if not os.path.isfile(tmp):
            stop("rpmbuild made no %s" % name)
        sign = ["rpmsign", "--addsign", "--define", "_gpg_path " + home, "--define", "_gpg_name " + fpr, "--define", "_openpgp_sign_id " + fpr]
        pf = None
        if os.environ.get("DN_ARCHIVE_PASS"):
            fd, pf = tempfile.mkstemp(prefix="dn-pass-", dir=t)
            os.write(fd, os.environ["DN_ARCHIVE_PASS"].encode()); os.close(fd); os.chmod(pf, 0o600)
            sign += ["--define", "_gpg_sign_cmd_extra_args --pinentry-mode loopback --passphrase-file " + pf]
        else:
            sign += ["--define", "_gpg_sign_cmd_extra_args --pinentry-mode loopback --passphrase ''"]
        run(sign + [tmp], env=dict(os.environ, GNUPGHOME=home))
        if pf:
            os.remove(pf)
        return finish(tmp, out, name)
    finally:
        shutil.rmtree(t, ignore_errors=True)


def finish(tmp, out, name):
    os.makedirs(out, exist_ok=True)
    dst = os.path.join(out, name)
    part = dst + ".part"
    shutil.copyfile(tmp, part)
    os.chmod(part, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
    os.replace(part, dst)
    with open(dst, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    print("%s %s" % (dst, sha))
    return dst


def main(argv):
    if len(argv) < 5 or argv[1] not in ("deb", "rpm"):
        stop("syspkg.py deb|rpm STAGE VERSION OUT --key ARCHIVE.asc [--gpg-home DIR --sign-key FPR]", 2)
    kind, stage, version, out = argv[1:5]
    opts = {}
    rest = argv[5:]
    while rest:
        if rest[0] not in ("--key", "--gpg-home", "--sign-key") or len(rest) < 2:
            stop("%s is not an option (--key, --gpg-home, --sign-key)" % rest[0], 2)
        opts[rest[0]] = rest[1]
        rest = rest[2:]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        stop("the version is X.Y.Z, not %s" % version, 2)
    if "--key" not in opts:
        stop("--key ARCHIVE.asc: every package carries the archive key's public half (99.1)", 2)
    if kind == "deb":
        build_deb(stage, version, out, opts["--key"])
    else:
        build_rpm(stage, version, out, opts["--key"], opts.get("--gpg-home"), opts.get("--sign-key"))


if __name__ == "__main__":
    main(sys.argv)
