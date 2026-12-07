#!/usr/bin/env python3
"""The start at sign-in, the owner's switch (docs/program-spec.md 37): AS1, AS2, AS3 (and AS4 on Linux, P79). The suite makes startup entries
of its own names (DeepNileSuite...) and removes them; no other entry is read or written. On Linux (program-spec 51,
M5a) the entry is ~/.config/autostart/deepnile.desktop and its Hidden key, in the suites' own XDG_CONFIG_HOME
(engtest.py), never the user's. On macOS (program-spec 74, P82c) it is ~/Library/LaunchAgents/org.deepnile.app.plist
and its Disabled key, in the suites' own home (mac-prog.sh), never the owner's.

    python tools/engine/test/test_start.py [AS1 ...]
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import EXE, MAC, WIN, Engine, report, run, tempdir  # noqa: E402

if WIN:
    import winreg

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
OURS = "DeepNileSuite%d" % os.getpid()
OTHER = "DeepNileSuiteOther%d" % os.getpid()
FRAME = os.path.join(os.path.dirname(os.path.abspath(EXE)), "dn-shell.exe")


def put(key, name, kind, value):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
        winreg.SetValueEx(k, name, 0, kind, value)


def get(key, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def drop(key, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


def clean():
    for n in (OURS, OTHER):
        drop(RUN, n)
        drop(APPROVED, n)


def agreed():
    e = Engine().start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    return e, c


def as1():
    """off and on write Windows' own bytes and prefs.get follows; a change made as Task Manager makes it shows"""
    if not WIN:
        return as1_mac() if MAC else as1_linux()
    clean()
    put(RUN, OURS, winreg.REG_SZ, '"%s" --background' % FRAME)
    e, c = agreed()
    try:
        first = c.call("prefs.get")["r"]
        off = c.call("prefs.set", {"autostart": False})["r"]
        b_off = get(APPROVED, OURS)
        on = c.call("prefs.set", {"autostart": True})["r"]
        b_on = get(APPROVED, OURS)
        put(APPROVED, OURS, winreg.REG_BINARY, bytes([3, 0, 0, 0]) + os.urandom(8))   # as Task Manager turns it off
        seen = c.call("prefs.get")["r"]["autostart"]
        ok = (first["autostart"] and first["autostart_entry"] and off["autostart"] is False and b_off[:4] == b"\x03\x00\x00\x00"
              and any(b_off[4:]) and len(b_off) == 12 and on["autostart"] is True and b_on == bytes([2] + [0] * 11) and seen is False)
        report("AS1", ok, f"our entry found {first['autostart_entry']}, on {first['autostart']}; off: Windows' bytes {b_off[:4].hex()} and a time {any(b_off[4:])}; on: {b_on.hex()}; turned off as Task Manager does it, DeepNile says on {seen}")
    finally:
        c.close()
        e.close()
        clean()


def as2():
    """no entry of ours: autostart_entry false, the switch stored only, nothing written to Windows' list"""
    if not WIN:
        return as2_mac() if MAC else as2_linux()
    clean()
    e, c = agreed()
    try:
        first = c.call("prefs.get")["r"]
        c.call("prefs.set", {"autostart": False})
        after = c.call("prefs.get")["r"]
        ok = first["autostart_entry"] is False and after["autostart"] is False and get(APPROVED, OURS) is None
        report("AS2", ok, f"no entry: autostart_entry {first['autostart_entry']}; turned off: stored {after['autostart'] is False}, Windows' list untouched {get(APPROVED, OURS) is None}")
    finally:
        c.close()
        e.close()
        clean()


def as3():
    """an entry that starts another program is never touched (AS-I1)"""
    if not WIN:
        return as3_mac() if MAC else as3_linux()
    clean()
    put(RUN, OURS, winreg.REG_SZ, '"%s" --background' % FRAME)
    put(RUN, OTHER, winreg.REG_SZ, r'"C:\Windows\System32\notepad.exe"')
    e, c = agreed()
    try:
        c.call("prefs.set", {"autostart": False})
        c.call("prefs.set", {"autostart": True})
        ok = get(APPROVED, OTHER) is None and get(RUN, OTHER) is not None and get(APPROVED, OURS) is not None
        report("AS3", ok, f"another program's entry: its switch untouched {get(APPROVED, OTHER) is None}, the entry kept {get(RUN, OTHER) is not None}; ours switched {get(APPROVED, OURS) is not None}")
    finally:
        c.close()
        e.close()
        clean()


# ---- Linux (M5a): the XDG autostart file and its Hidden key, the desktop's own switch (os_linux.inc)
def auto_dir():
    return os.path.join(os.environ["XDG_CONFIG_HOME"], "autostart")


def ours_file():
    return os.path.join(auto_dir(), "deepnile.desktop")


def other_file():
    return os.path.join(auto_dir(), "deepnile-suite-other.desktop")


def frame_l():
    return os.path.join(os.path.dirname(os.path.abspath(EXE)), "dn-shell")


def write_l(p, text):
    os.makedirs(auto_dir(), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_l(p):
    try:
        with open(p, "rb") as f:
            return f.read().decode("utf-8")
    except OSError:
        return None


def clean_l():
    for p in (ours_file(), other_file()):
        try:
            os.remove(p)
        except OSError:
            pass


def entry_l(exe):
    return f"[Desktop Entry]\nType=Application\nName=DeepNile\nExec={exe} --background\n"


def as1_linux():
    clean_l()
    write_l(ours_file(), entry_l(frame_l()))
    e, c = agreed()
    try:
        first = c.call("prefs.get")["r"]
        off = c.call("prefs.set", {"autostart": False})["r"]
        t_off = read_l(ours_file()) or ""
        on = c.call("prefs.set", {"autostart": True})["r"]
        t_on = read_l(ours_file()) or ""
        write_l(ours_file(), t_on + "Hidden=true\n")   # as the desktop's own startup settings turn it off
        seen = c.call("prefs.get")["r"]["autostart"]
        ok = (first["autostart"] and first["autostart_entry"] and off["autostart"] is False and "\nHidden=true\n" in t_off
              and on["autostart"] is True and "Hidden=" not in t_on and t_on.startswith("[Desktop Entry]") and seen is False)
        report("AS1", ok, f"our entry found {first['autostart_entry']}, on {first['autostart']}; off: Hidden=true written {'Hidden=true' in t_off}; "
               f"on: the Hidden line gone {'Hidden=' not in t_on}; turned off as the desktop does it, DeepNile says on {seen}")
    finally:
        c.close()
        e.close()
        clean_l()


def as2_linux():
    clean_l()
    e, c = agreed()
    try:
        first = c.call("prefs.get")["r"]
        c.call("prefs.set", {"autostart": False})
        after = c.call("prefs.get")["r"]
        ok = first["autostart_entry"] is False and after["autostart"] is False and read_l(ours_file()) is None
        report("AS2", ok, f"no entry: autostart_entry {first['autostart_entry']}; turned off: stored {after['autostart'] is False}, "
               f"no autostart file made {read_l(ours_file()) is None}")
    finally:
        c.close()
        e.close()
        clean_l()


def as3_linux():
    clean_l()
    write_l(ours_file(), entry_l(frame_l()))
    other = "[Desktop Entry]\nType=Application\nName=Other\nExec=/usr/bin/true\n"
    write_l(other_file(), other)
    e, c = agreed()
    try:
        c.call("prefs.set", {"autostart": False})
        t_off = read_l(ours_file()) or ""
        c.call("prefs.set", {"autostart": True})
        ok = read_l(other_file()) == other and "Hidden=true" in t_off
        report("AS3", ok, f"another program's entry: byte for byte as it was {read_l(other_file()) == other}; ours switched {'Hidden=true' in t_off}")
    finally:
        c.close()
        e.close()
        clean_l()


def as4_linux():
    """P79 (90.3): an entry whose Exec is quoted, as the installer writes it for a home folder with a space, is ours;
    an entry of a program whose path only begins with ours is not, and is never touched"""
    import engtest
    import shutil
    clean_l()
    base = tempdir("dn as4 ")
    spaced = os.path.join(base, "a folder with a space")
    os.makedirs(spaced)
    exe = os.path.join(spaced, "dn-engine")
    shutil.copy2(EXE, exe)
    frame = os.path.join(spaced, "dn-shell")
    quoted = '"' + frame.replace("\\", "\\\\").replace('"', '\\"') + '"'
    write_l(ours_file(), entry_l(quoted.replace("\\", "\\\\")))
    saved = engtest.EXE
    engtest.EXE = exe
    try:
        e, c = agreed()
    finally:
        engtest.EXE = saved
    try:
        q = c.call("prefs.get")["r"]["autostart_entry"]
        c.call("prefs.set", {"autostart": False})
        q_off = "Hidden=true" in (read_l(ours_file()) or "")
    finally:
        c.close()
        e.close()
    longer = entry_l(frame_l() + "-other")
    write_l(ours_file(), longer)
    e, c = agreed()
    try:
        p_found = c.call("prefs.get")["r"]["autostart_entry"]
        c.call("prefs.set", {"autostart": False})
        untouched = read_l(ours_file()) == longer
    finally:
        c.close()
        e.close()
        clean_l()
    ok = q is True and q_off and p_found is False and untouched
    report("AS4", ok, f"a quoted Exec in a folder with a space: ours {q}, switched off {q_off}; a program whose path begins with ours: "
           f"ours {p_found}, its entry byte for byte {untouched}")


# ---- macOS (program-spec 74, P82c): the launch agent and its Disabled key (os_mac.inc), in the suites' own home. The
# system's own switch (Login Items' "Allow in the Background") is the owner's and a suite never touches it: a plist the
# system never loaded reads as allowed, so only the plist's Disabled is switched here.
def agents_dir():
    return os.path.join(os.environ["HOME"], "Library", "LaunchAgents")


def ours_plist():
    return os.path.join(agents_dir(), "org.deepnile.app.plist")


def other_plist():
    return os.path.join(agents_dir(), "org.deepnile.suite-other.plist")


def frame_m():
    return os.path.join(os.path.dirname(os.path.abspath(EXE)), "DeepNile")


def plist_m(prog, label="org.deepnile.app"):
    """a launch agent as the installer writes it (74): the frame's path, escaped as XML, and --background"""
    x = prog.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            f'<plist version="1.0">\n<dict>\n\t<key>Label</key>\n\t<string>{label}</string>\n\t<key>ProgramArguments</key>\n'
            f'\t<array>\n\t\t<string>{x}</string>\n\t\t<string>--background</string>\n\t</array>\n'
            '\t<key>RunAtLoad</key>\n\t<true/>\n</dict>\n</plist>\n')


def disabled_m(t):
    return re.search(r"<key>Disabled</key>\s*<true/>", t or "") is not None


def clean_m():
    for p in (ours_plist(), other_plist()):
        try:
            os.remove(p)
        except OSError:
            pass


def as1_mac():
    clean_m()
    write_l(ours_plist(), plist_m(frame_m()))
    e, c = agreed()
    try:
        first = c.call("prefs.get")["r"]
        off = c.call("prefs.set", {"autostart": False})["r"]
        t_off = read_l(ours_plist()) or ""
        on = c.call("prefs.set", {"autostart": True})["r"]
        t_on = read_l(ours_plist()) or ""
        write_l(ours_plist(), t_on.replace("</dict>", "\t<key>Disabled</key>\n\t<true/>\n</dict>"))   # as an owner's edit turns it off
        seen = c.call("prefs.get")["r"]["autostart"]
        ok = (first["autostart"] and first["autostart_entry"] and off["autostart"] is False and disabled_m(t_off)
              and on["autostart"] is True and "<key>Disabled</key>" not in t_on and t_on == plist_m(frame_m()) and seen is False)
        report("AS1", ok, f"our launch agent found {first['autostart_entry']}, on {first['autostart']}; off: Disabled true written {disabled_m(t_off)}; "
               f"on: Disabled gone and the plist as it was {t_on == plist_m(frame_m())}; Disabled written by hand, DeepNile says on {seen}")
    finally:
        c.close()
        e.close()
        clean_m()


def as2_mac():
    clean_m()
    e, c = agreed()
    try:
        first = c.call("prefs.get")["r"]
        c.call("prefs.set", {"autostart": False})
        after = c.call("prefs.get")["r"]
        ok = first["autostart_entry"] is False and after["autostart"] is False and read_l(ours_plist()) is None
        report("AS2", ok, f"no launch agent: autostart_entry {first['autostart_entry']}; turned off: stored {after['autostart'] is False}, "
               f"no plist made {read_l(ours_plist()) is None}")
    finally:
        c.close()
        e.close()
        clean_m()


def as3_mac():
    clean_m()
    write_l(ours_plist(), plist_m(frame_m()))
    other = plist_m("/usr/bin/true", "org.deepnile.suite-other")
    write_l(other_plist(), other)
    e, c = agreed()
    try:
        c.call("prefs.set", {"autostart": False})
        t_off = read_l(ours_plist()) or ""
        c.call("prefs.set", {"autostart": True})
        ok = read_l(other_plist()) == other and disabled_m(t_off)
        report("AS3", ok, f"another program's launch agent: byte for byte as it was {read_l(other_plist()) == other}; ours switched {disabled_m(t_off)}")
    finally:
        c.close()
        e.close()
        clean_m()


def as4_mac():
    """P82c (74): the frame in a folder whose name has a space and an ampersand, written escaped in the plist, is ours;
    a launch agent of our name whose program only begins with ours is not, and is never touched"""
    import engtest
    import shutil
    clean_m()
    base = tempdir("dn as4 ")
    odd = os.path.join(base, "a folder & a space")
    os.makedirs(odd)
    exe = os.path.join(odd, "dn-engine")
    shutil.copy2(EXE, exe)
    write_l(ours_plist(), plist_m(os.path.join(odd, "DeepNile")))
    saved = engtest.EXE
    engtest.EXE = exe
    try:
        e, c = agreed()
    finally:
        engtest.EXE = saved
    try:
        q = c.call("prefs.get")["r"]["autostart_entry"]
        c.call("prefs.set", {"autostart": False})
        q_off = disabled_m(read_l(ours_plist()))
    finally:
        c.close()
        e.close()
    longer = plist_m(frame_m() + "-other")
    write_l(ours_plist(), longer)
    e, c = agreed()
    try:
        p_found = c.call("prefs.get")["r"]["autostart_entry"]
        c.call("prefs.set", {"autostart": False})
        untouched = read_l(ours_plist()) == longer
    finally:
        c.close()
        e.close()
        clean_m()
    ok = q is True and q_off and p_found is False and untouched
    report("AS4", ok, f"a folder with a space and an ampersand, escaped in the plist: ours {q}, switched off {q_off}; a program whose path "
           f"begins with ours: ours {p_found}, its plist byte for byte {untouched}")


TESTS = {"AS1": as1, "AS2": as2, "AS3": as3}
if not WIN:
    TESTS["AS4"] = as4_mac if MAC else as4_linux

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
