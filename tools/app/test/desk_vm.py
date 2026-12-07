#!/usr/bin/env python3
"""The real desktop's steps inside the lab machine (docs/program-spec.md 104, round P103c), one verb a call, run as the
signed-in user over ssh by test_desk_real.py; one JSON line on stdout. Every program it starts gets the session's own
environment (its Wayland display, runtime folder and bus), as a program the person starts has. On Plasma (program-spec
107.2) that environment is plasmashell's own, as Kickoff hands it on: its X display and SDDM's cookie file.

    desk_vm.py install VERSION       the setup file run as a person runs it (no --test); waits for its end
    desk_vm.py install-bg VERSION    the same, detached (program-spec 105.8: its message waits for the person)
    desk_vm.py install-end VERSION [S]  its exit code within S seconds (else its programs ended: "timeout"), and the
                                     setup folders left in the runtime folder and /tmp
    desk_vm.py tidy                  the lab's step between cases: our programs ended, the per-user install's files,
                                     the data folder and the start at sign-in entry removed (not a removal's test)
    desk_vm.py check VERSION         90.3's files in the home ("" or what is wrong)
    desk_vm.py logs [FROM]           the frame's and the engine's log lines after byte FROM of their joined text
    desk_vm.py procs                 the programs running from the program folder or /opt/deepnile (the system's
                                     package), with their arguments and AppArmor label
    desk_vm.py keyform               the device key file's form (its five-byte mark, or "plain" for 64 hex: never a
                                     byte of a plain key), and every 'S' file's keyring id
    desk_vm.py keyring ID...         per id: the Secret Service's items of that id (gdbus, no dialog)
    desk_vm.py launch ARG...         the installed dn-shell started with ARG... in the session, detached
    desk_vm.py launch-sys ARG...     the system's /opt/deepnile/dn-shell (under its profile, by its path) started the same way
    desk_vm.py opener set|read|clear the lab's own handler of https (program-spec 121.4): a script that writes its words,
                                     its startup id, its AppArmor label and whether it may map a user namespace; set as
                                     the user's default (the user's mimeapps.list put aside), its records, taken away
    desk_vm.py xclasses              on X11: the window classes of the windows the window manager holds
                                     (_NET_CLIENT_LIST), so a password is typed only into the prompt it is for (K-I3)
    desk_vm.py greeter               SDDM's greeter on the screen and no Plasma of this user's: {"greeter": bool}
    desk_vm.py kwins                 KWin's own list of its windows, on X11 and Wayland alike (program-spec 111.2):
                                     each one's class (Wayland's application id), frame and kind, through KWin's
                                     script interface and the user journal: {"windows": [...]} or {"why": ...}
    desk_vm.py kframe                our largest normal window's frame from kwins: {"rect": [x0, y0, x1, y1]}
    desk_vm.py xframe                on X11 (Plasma, 107.2): our largest mapped window's frame as the person sees it,
                                     its X geometry less GTK's shadow (_GTK_FRAME_EXTENTS): {"rect": [x0, y0, x1, y1]}
    desk_vm.py xwins                 on X11 (program-spec 112.2): every window the window manager holds
                                     (_NET_CLIENT_LIST): class, title, frame less GTK's shadow, viewable, active
                                     (_NET_ACTIVE_WINDOW); and the work area (_NET_WORKAREA)
    desk_vm.py buswatch start S|read the session bus watched for S seconds (dbus-monitor) for the method calls on
                                     org.kde.StatusNotifierItem; read: each call's member, destination and x, y
    desk_vm.py hookjs BODY           the installed --test frame's page script (its hook): {"value": ...}
    desk_vm.py hookdo WHAT           the hook's {"do": WHAT} (window, fly, toplevels)
    desk_vm.py wjson W H MAX         the lab writes <data>/window.json {"v":1,"w":W,"h":H,"max":MAX} (0600)
    desk_vm.py watchmax S            from the frame's start: its hook read every 100 ms for S seconds (when the
                                     window was first visible and first maximized) and the page's script asked
                                     every 2 s (each answer's time)
    desk_vm.py pdfs DIR              each PDF in DIR: its pages and the first page's size in points (read from
                                     the file itself: /Type /Page and /MediaBox)
    desk_vm.py aside                 the round's files put aside into ~/p109-aside (112.1), ~/Downloads made
    desk_vm.py stop                  every program of the program folder ended (SIGTERM, then SIGKILL)
    desk_vm.py mirror-start          test_update's mirror (its keys in a temporary folder) serving 0.1.1, detached
    desk_vm.py mirror-stop
    desk_vm.py first                 the engine's first run passed (legal.agree, first.measure, first.finish)
    desk_vm.py update ACTION         update.get or update.check through the engine's channel
    desk_vm.py runner                <data>/updates/runner.json
    desk_vm.py remove                Settings' removal in the installed --test frame, both switches on (its hook)
The packages are in ~/p103c (DeepNile-Setup-<version>-x86_64.run), the tree's copy in ~/p103c/tree."""
import glob
import json
import os
import signal
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
P = os.path.join(HOME, "p103c")
TREE = os.path.join(P, "tree")
PROG = os.path.join(HOME, ".local", "opt", "deepnile")
DATA = os.path.join(HOME, ".local", "share", "DeepNile")
SYS = "/opt/deepnile"   # the system's package (program-spec 99.1)
APP = "org.deepnile.DeepNile"
ENTRY = os.path.join(HOME, ".local", "share", "applications", APP + ".desktop")
AUTO = os.path.join(HOME, ".config", "autostart", "deepnile.desktop")
ICONS = os.path.join(TREE, "tools", "app", "shell", "linux", "icons")
SIZES = (16, 22, 24, 32, 48, 64, 128, 256)
UID = os.getuid()
sys.path.insert(0, os.path.join(TREE, "tools", "engine", "test"))
sys.path.insert(0, os.path.join(TREE, "tools", "app", "test"))


def plasma_env():
    """plasmashell's environment when this user's Plasma runs (program-spec 107.2), else None: on X11 the display and
    SDDM's cookie file (its name changes at every sign-in) are known only to the session. Under GNOME's Xorg session
    (112.1, P109b) gnome-shell's, for the same reason (GDM's cookie file); GNOME on Wayland: None (the defaults). The
    live sessions of section 115 (P112): Cinnamon's (cinnamon, X11) or COSMIC's (cosmic-panel, Wayland: its display's
    name is the session's own), each read from the session's own process"""
    pe = proc_env("plasmashell")
    if pe is None:
        ge = proc_env("gnome-shell")
        if ge is not None and ge.get("XDG_SESSION_TYPE") == "x11" and ge.get("DISPLAY"):
            pe = ge
    for comm in ("cinnamon", "cosmic-panel"):
        if pe is None:
            ce = proc_env(comm)
            if ce is not None and (ce.get("DISPLAY") or ce.get("WAYLAND_DISPLAY")):
                pe = ce
    return pe


def proc_env(comm):
    """the environment of this user's process named COMM, or None"""
    for d in glob.glob("/proc/[0-9]*"):
        try:
            if os.stat(d).st_uid != UID or read(d + "/comm", "r").strip() != comm:
                continue
            raw = read(d + "/environ", "rb")
        except (OSError, AttributeError):
            continue
        if raw:
            return dict(x.split("=", 1) for x in raw.decode("utf-8", "replace").split("\0") if "=" in x)
    return None


def session_env():
    e = dict(os.environ)
    rt = f"/run/user/{UID}"
    pe = plasma_env()
    if pe is not None:
        e.update(pe)
        e.update(XDG_RUNTIME_DIR=rt, DBUS_SESSION_BUS_ADDRESS=f"unix:path={rt}/bus", LANG="en_US.UTF-8")
    else:
        e.update(XDG_RUNTIME_DIR=rt, WAYLAND_DISPLAY="wayland-0", DISPLAY=":0", DBUS_SESSION_BUS_ADDRESS=f"unix:path={rt}/bus",
                 XDG_SESSION_TYPE="wayland", XDG_CURRENT_DESKTOP="ubuntu:GNOME", LANG="en_US.UTF-8")
    for k in ("SSH_CLIENT", "SSH_CONNECTION", "SSH_TTY"):
        e.pop(k, None)
    return e


def read(p, mode="r"):
    try:
        with open(p, mode, **({} if "b" in mode else {"encoding": "utf-8", "errors": "replace"})) as f:
            return f.read()
    except OSError:
        return None


def out(x):
    print(json.dumps(x, ensure_ascii=False))


def entry_str(s):
    """the desktop entry's string escapes as install.inc writes them (program-spec 117.1)"""
    return s.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")


def exec_arg(p):
    """the desktop entry's Exec argument as install.inc writes it (test_install_linux's exec_arg)"""
    q = p
    if any(c in ' \t\n\r"\'\\><~|&;$*?#()`' for c in p):
        q = '"' + "".join("\\" + c if c in '"`$\\' else c for c in p) + '"'
    return entry_str(q)


def check(version):
    import stat
    bad = []
    if not os.path.isdir(PROG):
        return "no program folder"
    for f, mode in (("dn-shell", 0o755), ("dn-engine", 0o755), ("release.txt", 0o644), ("install.json", 0o644), ("ui/main/index.html", 0o644)):
        p = os.path.join(PROG, f)
        if not os.path.isfile(p) or os.path.islink(p):
            bad.append(f"no {f}")
        elif stat.S_IMODE(os.stat(p).st_mode) != mode:
            bad.append(f"{f} is {oct(stat.S_IMODE(os.stat(p).st_mode))}")
    if (read(os.path.join(PROG, "release.txt")) or "").strip() != version:
        bad.append(f"release.txt {read(os.path.join(PROG, 'release.txt'))!r}")
    try:
        rec = json.loads(read(os.path.join(PROG, "install.json")) or "{}")
    except ValueError:
        rec = {}
    if rec.get("version") != version or rec.get("entry") != ENTRY:
        bad.append(f"install.json {rec}")
    e = (read(ENTRY) or "").split("\n")
    want = ["[Desktop Entry]", "Type=Application", "Name=DeepNile", "Exec=" + exec_arg(PROG + "/dn-shell"),
            "Icon=" + entry_str(os.path.join(HOME, ".local", "share", "icons", "hicolor", "256x256", "apps", APP + ".png")),
            "StartupWMClass=" + APP, "Terminal=false", "X-DeepNile-Version=" + version]
    miss = [w for w in want if w not in e]
    if miss:
        bad.append(f"the entry lacks {miss}")
    for n in SIZES:
        mine = os.path.join(HOME, ".local", "share", "icons", "hicolor", f"{n}x{n}", "apps", APP + ".png")
        if read(mine, "rb") != read(os.path.join(ICONS, f"deepnile-{n}.png"), "rb"):
            bad.append(f"icon {n}")
    a = (read(AUTO) or "").split("\n")
    if "Exec=" + exec_arg(PROG + "/dn-shell") + " --background" not in a or "NoDisplay=true" not in a:
        bad.append("the autostart entry")
    return "; ".join(bad)


def logs_text():
    """each log file's name and text, the frame's first; read apart, since each one grows on its own"""
    return [(os.path.basename(f), read(f) or "") for f in sorted(glob.glob(os.path.join(DATA, "logs", "shell-*.log")))
            + sorted(glob.glob(os.path.join(DATA, "logs", "engine-*.log")))]


def logs_since(mark):
    """the lines written after MARK, and the mark for now. A mark is each file's size, "NAME:N,NAME:N" ("0": from the
    start); a file it does not name is read from its start. One offset into the files joined end to end was wrong as
    soon as the engine's log grew after the frame's: the frame's new lines fell before it (P103e's RD3, 5 Dec)"""
    seen = {}
    for part in (mark or "").split(","):
        n, _, k = part.rpartition(":")
        if n and k.isdigit():
            seen[n] = int(k)
    new, now = [], []
    for name, text in logs_text():
        new.append(f"### {name}")
        new += text[seen.get(name, 0):].splitlines()
        now.append(f"{name}:{len(text)}")
    return ",".join(now), new


def procs():
    res = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            exe = os.readlink(f"/proc/{d}/exe")
            args = [a.decode("utf-8", "replace") for a in read(f"/proc/{d}/cmdline", "rb").split(b"\0") if a]
        except (OSError, AttributeError):
            continue
        for where, root in (("user", PROG), ("system", SYS)):
            if exe.startswith(root + "/") or (len(args) > 0 and args[0].startswith(root + "/")):
                label = (read(f"/proc/{d}/attr/current") or "").strip("\0\n ")
                env = (read(f"/proc/{d}/environ", "rb") or b"").split(b"\0")   # the desktop entry GIO launched it from, kept across execs
                entry = next((e.split(b"=", 1)[1].decode("utf-8", "replace") for e in env if e.startswith(b"GIO_LAUNCHED_DESKTOP_FILE=")), None)
                res.append({"pid": int(d), "exe": os.path.basename(exe), "args": args[1:], "where": where, "label": label, "entry": entry})
    return sorted(res, key=lambda r: r["pid"])


def ours_running():
    return [r["pid"] for r in procs()]


def keyform():
    res = {"device": None, "ids": {}}
    b = read(os.path.join(DATA, "keys", "device.key"), "rb")
    if b:   # a plain key's bytes are the secret (os.h's PLAIN: 64 hex and a newline): only its form is said (D-I4)
        if b[:4] == b"DNK1":
            res["device"] = b[:5].decode("latin-1")
        elif len(b.strip()) == 64 and all(c in b"0123456789abcdefABCDEF" for c in b.strip()):
            res["device"] = "plain"
        else:
            res["device"] = "other"
    for f in sorted(glob.glob(os.path.join(DATA, "keys", "*.key"))):
        b = read(f, "rb") or b""
        if b[:5] == b"DNK1S":
            res["ids"][os.path.basename(f)] = b[5:].decode("latin-1").strip()
    return res


def xclasses():
    """the WM_CLASS of every window KWin holds (_NET_CLIENT_LIST); [] where there is no X"""
    e = session_env()
    if e.get("XDG_SESSION_TYPE") != "x11":
        return {"classes": [], "why": "not X11"}
    run = lambda *c: subprocess.run(list(c), capture_output=True, text=True, env=e, timeout=20).stdout
    ids = run("xprop", "-root", "_NET_CLIENT_LIST").split("#", 1)[-1].replace(",", " ").split()
    out_ = []
    for w in ids:
        c = run("xprop", "-id", w, "WM_CLASS")
        if "=" in c:
            out_.append(c.split("=", 1)[1].strip().split(",")[-1].strip().strip('"'))
    return {"classes": out_}


def greeter():
    """K-I3: SDDM's greeter runs and this user has no Plasma: the only state where the sign-in password is typed"""
    # SDDM 0.20's greeter is sddm-greeter; 0.21 (Kubuntu 26.04, Plasma 6) runs sddm-greeter-qt6 (P111's run 3), whose
    # process name the kernel keeps to 15 letters: sddm-greeter-qt (run 4: pgrep -x with the 16 found nothing)
    g = any(subprocess.run(["pgrep", "-x", n], capture_output=True).returncode == 0 for n in ("sddm-greeter", "sddm-greeter-qt"))
    p = subprocess.run(["pgrep", "-u", str(UID), "-x", "plasmashell"], capture_output=True).returncode == 0
    return {"greeter": g and not p, "sddm_greeter": g, "plasma": p}


def xframe():
    """our largest viewable X window (WM_CLASS org.deepnile.DeepNile), less GTK's shadow; None where there is no X"""
    e = session_env()
    if e.get("XDG_SESSION_TYPE") != "x11":
        return {"rect": None, "why": "not X11"}
    run = lambda *c: subprocess.run(list(c), capture_output=True, text=True, env=e, timeout=20).stdout
    best = None
    for ln in run("xwininfo", "-root", "-tree").splitlines():
        if '("org.deepnile.DeepNile"' not in ln:
            continue
        wid = ln.split()[0]
        info = run("xwininfo", "-id", wid)
        if "Map State: IsViewable" not in info:
            continue
        g = {}
        for k in ("Absolute upper-left X", "Absolute upper-left Y", "Width", "Height"):
            for il in info.splitlines():
                if il.strip().startswith(k + ":"):
                    g[k] = int(il.split(":", 1)[1])
        ext = run("xprop", "-id", wid, "_GTK_FRAME_EXTENTS")
        l = r = t = b = 0
        if "=" in ext:
            try:
                l, r, t, b = [int(v) for v in ext.split("=", 1)[1].split(",")]
            except ValueError:
                pass
        x0, y0 = g["Absolute upper-left X"] + l, g["Absolute upper-left Y"] + t
        x1, y1 = g["Absolute upper-left X"] + g["Width"] - r, g["Absolute upper-left Y"] + g["Height"] - b
        if best is None or (x1 - x0) * (y1 - y0) > (best[2] - best[0]) * (best[3] - best[1]):
            best = (x0, y0, x1, y1)
    return {"rect": list(best) if best else None}


KWINS_JS = """var ws = (typeof workspace.windowList === "function") ? workspace.windowList() : workspace.clientList();
for (var i = 0; i < ws.length; i++) {
  var w = ws[i]; var g = w.frameGeometry;
  print("MARK W " + String(w.resourceClass).replace(/ /g, "_") + " " + Math.round(g.x) + " " + Math.round(g.y) + " " +
        Math.round(g.width) + " " + Math.round(g.height) + " " + (w.normalWindow ? "normal" : "other"));
}
print("MARK END " + ws.length);
"""


def kwins():
    """KWin's own list of its windows (program-spec 111.2), the same on X11 and on Wayland: a script loaded through
    KWin's interface on the session bus prints one line a window (its resource class, on Wayland the application id;
    its frame as KWin holds it, without the client's shadow; normal or not) into the user journal under a mark of its
    own, and is unloaded after. Plasma 5 answers the script at /N, Plasma 6 at /Scripting/ScriptN: both are tried"""
    e = session_env()
    mark = f"DNKW{os.getpid()}t{int(time.time() * 1000) % 100000000}"
    path = f"/tmp/dn-kwins-{os.getpid()}.js"
    with open(path, "w", encoding="utf-8") as f:
        f.write(KWINS_JS.replace("MARK", mark))
    gd = lambda *a: subprocess.run(["gdbus", "call", "--session", "--dest", "org.kde.KWin", *a], capture_output=True,
                                   text=True, env=e, timeout=20)
    since = int(time.time()) - 2
    lines, why = [], None
    try:
        r = gd("--object-path", "/Scripting", "--method", "org.kde.kwin.Scripting.loadScript", path, mark)
        n = "".join(c for c in r.stdout.split(",")[0] if c.isdigit())
        if r.returncode != 0 or not n:
            return {"windows": None, "why": "loadScript: " + (r.stderr or r.stdout).strip()[:160]}
        if not any(gd("--object-path", pth, "--method", "org.kde.kwin.Script.run").returncode == 0
                   for pth in ("/" + n, "/Scripting/Script" + n)):
            why = "the script's run answered at neither path"
        t0 = time.time()
        while why is None and time.time() - t0 < 5:
            j = subprocess.run(["journalctl", "--user", f"--since=@{since}", "-o", "cat", "--no-pager"],
                               capture_output=True, text=True, env=e, timeout=20).stdout
            lines = [ln.split(mark, 1)[1].split() for ln in j.splitlines() if mark in ln]
            if any(x and x[0] == "END" for x in lines):
                break
            time.sleep(0.3)
        else:
            if why is None:
                why = "no END line in the user journal within 5 s"
    finally:
        gd("--object-path", "/Scripting", "--method", "org.kde.kwin.Scripting.unloadScript", mark)
        try:
            os.remove(path)
        except OSError:
            pass
    if why:
        return {"windows": None, "why": why}
    wins = []
    for x in lines:
        if len(x) == 7 and x[0] == "W":
            x0, y0, w, h = (int(v) for v in x[2:6])
            wins.append({"cls": x[1], "rect": [x0, y0, x0 + w, y0 + h], "normal": x[6] == "normal"})
    return {"windows": wins}


def kframe():
    """our largest normal window's frame (class org.deepnile.DeepNile) from KWin's own list"""
    k = kwins()
    if k.get("windows") is None:
        return {"rect": None, "why": k.get("why")}
    ours = [w["rect"] for w in k["windows"] if w["normal"] and w["cls"] == APP]
    best = max(ours, key=lambda r: (r[2] - r[0]) * (r[3] - r[1])) if ours else None
    return {"rect": best, "ours": len(ours)}


def xwins():
    """X's own list (program-spec 112.2), the same under KWin and mutter"""
    e = session_env()
    if e.get("XDG_SESSION_TYPE") != "x11":
        return {"windows": None, "why": "not X11"}
    run = lambda *c: subprocess.run(list(c), capture_output=True, text=True, env=e, timeout=20).stdout
    ids, act, wa = [], None, None
    for ln in run("xprop", "-root", "_NET_CLIENT_LIST", "_NET_ACTIVE_WINDOW", "_NET_WORKAREA").splitlines():
        if ln.startswith("_NET_CLIENT_LIST("):
            ids = [x.strip() for x in ln.split("#", 1)[-1].split(",") if x.strip().startswith("0x")]
        elif ln.startswith("_NET_ACTIVE_WINDOW("):
            v = ln.split("#", 1)[-1].split(",")[0].strip()
            act = int(v, 16) if v.startswith("0x") else None
        elif ln.startswith("_NET_WORKAREA(") and "=" in ln:
            v = [int(x) for x in ln.split("=", 1)[1].split(",")[:4]]
            wa = [v[0], v[1], v[0] + v[2], v[1] + v[3]]
    wins = []
    for w in ids:
        info = run("xwininfo", "-id", w)
        g = {}
        for il in info.splitlines():
            k, _, v = il.strip().partition(":")
            if k in ("Absolute upper-left X", "Absolute upper-left Y", "Width", "Height"):
                g[k] = int(v)
        if len(g) < 4:
            continue
        pr = run("xprop", "-id", w, "WM_CLASS", "_NET_WM_NAME", "_GTK_FRAME_EXTENTS")
        cls, title, ext = "", "", (0, 0, 0, 0)
        for ln in pr.splitlines():
            if ln.startswith("WM_CLASS(") and "=" in ln:
                cls = ln.split("=", 1)[1].strip().split(",")[-1].strip().strip('"')
            elif ln.startswith("_NET_WM_NAME(") and "=" in ln:
                title = ln.split("=", 1)[1].strip().strip('"')
            elif ln.startswith("_GTK_FRAME_EXTENTS(") and "=" in ln:
                try:
                    ext = tuple(int(x) for x in ln.split("=", 1)[1].split(","))
                except ValueError:
                    pass
        l, r, t, b = ext
        x0, y0 = g["Absolute upper-left X"] + l, g["Absolute upper-left Y"] + t
        x1, y1 = g["Absolute upper-left X"] + g["Width"] - r, g["Absolute upper-left Y"] + g["Height"] - b
        wins.append({"id": w, "cls": cls, "title": title, "rect": [x0, y0, x1, y1],
                     "viewable": "IsViewable" in info, "active": act is not None and int(w, 16) == act})
    return {"windows": wins, "workarea": wa}


BUSW = f"/tmp/dn-buswatch-{UID}.txt"


def buswatch(what, secs="30"):
    """112.2: the point the tray gives our item, read from the session bus itself (dbus-monitor)"""
    if what == "start":
        f = open(BUSW, "w")
        p = subprocess.Popen(["timeout", str(int(secs)), "dbus-monitor", "--session",
                              "type='method_call',interface='org.kde.StatusNotifierItem'"], env=session_env(),
                             stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
        time.sleep(0.8)
        return {"pid": p.pid, "running": p.poll() is None}
    lines = (read(BUSW) or "").splitlines()
    calls = []
    for i, ln in enumerate(lines):
        if "method call" not in ln or "member=" not in ln:
            continue
        member = ln.split("member=", 1)[1].split()[0]
        dest = ln.split("destination=", 1)[1].split()[0] if "destination=" in ln else ""
        xy = []
        for nl in lines[i + 1:i + 4]:
            w = nl.split()
            if len(w) == 2 and w[0] == "int32":
                xy.append(int(w[1]))
        calls.append({"member": member, "dest": dest, "xy": xy[:2]})
    return {"calls": calls}


def hook_one(req, timeout=20):
    from linuxpage import Hook
    h = Hook(DATA, timeout=timeout)
    try:
        return h.ask(req, timeout)
    finally:
        h.close()


def watchmax(secs):
    """112.3 DD4: the frame's hook from its start, read every 100 ms for SECS seconds (when the window was first
    visible and first maximized), the page's script asked every 2 s (each answer's time, or None past 2 s)"""
    from linuxpage import Hook
    t0 = time.time()
    h = Hook(DATA, timeout=30)
    t_hook = time.time() - t0
    vis = mx = None
    js, last_js, w = [], -10.0, {}
    try:
        while time.time() - t0 < secs:
            now = time.time() - t0
            w = h.ask({"do": "window"}, 5)
            if vis is None and w.get("visible") and w.get("mapped"):
                vis = now
            if mx is None and w.get("maximized"):
                mx = now
            if now - last_js >= 2:
                last_js = now
                a = time.time()
                try:
                    h.ask({"js": "return document.readyState;"}, 2)
                    js.append(round(time.time() - a, 3))
                except Exception:
                    js.append(None)
            time.sleep(0.1)
    finally:
        h.close()
    r = lambda v: None if v is None else round(v, 2)
    return {"t_hook": r(t_hook), "t_visible": r(vis), "t_max": r(mx), "js": js, "maximized": w.get("maximized")}


def pdfs(d):
    """each PDF in D: its pages and the first page's size in points, read from the file itself"""
    import re
    out_ = []
    for f in sorted(glob.glob(os.path.join(os.path.expanduser(d), "*.pdf"))):
        b = read(f, "rb") or b""
        pages = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", b))
        m = re.search(rb"/MediaBox\s*\[\s*([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s*\]", b)
        box = [float(x) for x in m.groups()] if m else None
        out_.append({"name": os.path.basename(f), "bytes": len(b), "pages": pages, "pdf": b[:5] == b"%PDF-",
                     "size": [round(box[2] - box[0], 1), round(box[3] - box[1], 1)] if box else None,
                     "mtime": int(os.path.getmtime(f))})
    return {"pdfs": out_}


def aside():
    """112.1: the round's old files put aside (never removed), so no save window asks to replace one"""
    dst = os.path.join(HOME, "p109-aside", time.strftime("%H%M%S"))
    moved = []
    dl = os.path.join(HOME, "Downloads")
    os.makedirs(dl, exist_ok=True)
    for f in [os.path.join(dl, "DD2 check.txt"), os.path.join(dl, "DeepNile recovery sheet.pdf")] + \
            glob.glob(os.path.join(HOME, "PDF", "*.pdf")):
        if os.path.lexists(f):
            os.makedirs(dst, exist_ok=True)
            os.replace(f, os.path.join(dst, os.path.basename(f)))
            moved.append(os.path.basename(f))
    return {"moved": moved, "downloads": os.path.isdir(dl)}


def keyring(ids):
    """the Secret Service's items whose attribute id is ID, unlocked and locked, through gdbus (SearchItems shows no
    dialog); never a secret"""
    res = {}
    for i in ids:
        r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.secrets", "--object-path", "/org/freedesktop/secrets",
                            "--method", "org.freedesktop.Secret.Service.SearchItems", "{'id': '%s'}" % i.replace("'", "")],
                           capture_output=True, text=True, env=session_env(), timeout=20)
        res[i] = (r.stdout or r.stderr).strip()[:300]
    return res


def keyring_control_unlock(pw):
    """what pam_gnome_keyring does at a sign-in with the password: the running daemon's control socket
    ($XDG_RUNTIME_DIR/keyring/control), one credentials byte, then the request [length][op 1, UNLOCK][the password as
    length and bytes], big-endian as gnome-keyring's buffers; the daemon unlocks the login keyring, or makes it with
    that password when there is none. The answer's code: 0 OK, 1 DENIED, 2 FAILED, 3 NO_DAEMON; None: no socket"""
    import socket
    import struct
    path = f"/run/user/{UID}/keyring/control"
    if not os.path.exists(path):
        return None, "no control socket"
    pwb = pw.encode("utf-8")
    body = struct.pack(">I", 1) + struct.pack(">I", len(pwb)) + pwb
    msg = struct.pack(">I", 4 + len(body)) + body
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(20)
    try:
        s.connect(path)
        s.sendall(b"\0")
        s.sendall(msg)
        head = b""
        while len(head) < 4:
            c = s.recv(4 - len(head))
            if not c:
                return None, "closed before the answer"
            head += c
        n = struct.unpack(">I", head)[0]
        rest = b""
        while len(rest) < n - 4:
            c = s.recv(n - 4 - len(rest))
            if not c:
                break
            rest += c
        return (struct.unpack(">I", rest[:4])[0] if len(rest) >= 4 else None), f"answer of {n} bytes"
    except OSError as e:
        return None, str(e)[:120]
    finally:
        s.close()


def unlock():
    """112.1 (P109b): the lab's step for GNOME's automatic sign-in, which leaves the login keyring locked (or, put
    aside, missing): the password read from stdin (never an argument, never printed: D-I4) and given to the running
    gnome-keyring-daemon through its control socket as PAM gives it at a sign-in with the password (P109b's first run:
    `gnome-keyring-daemon --unlock` found the running daemon and only printed its variables; nothing was unlocked);
    then the login collection's Locked and the default alias"""
    pw = sys.stdin.readline().rstrip("\n")
    code, said = keyring_control_unlock(pw)
    time.sleep(1)                              # the daemon's collection appears on the bus
    q = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.secrets", "--object-path",
                        "/org/freedesktop/secrets/collection/login", "--method", "org.freedesktop.DBus.Properties.Get",
                        "org.freedesktop.Secret.Collection", "Locked"], capture_output=True, text=True, env=session_env(), timeout=20)
    a = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.secrets", "--object-path", "/org/freedesktop/secrets",
                        "--method", "org.freedesktop.Secret.Service.ReadAlias", "default"], capture_output=True, text=True, env=session_env(), timeout=20)
    return {"control": {0: "OK", 1: "DENIED", 2: "FAILED", 3: "NO_DAEMON"}.get(code, code), "said": said,
            "login_locked": (q.stdout or q.stderr).strip()[:120], "default": (a.stdout or a.stderr).strip()[:120]}


def overview_off():
    """112.1 (after P109b's run 3): GNOME may show its overview after the automatic sign-in, and a window the lab starts
    then maps inside the overview, not active (a person reaches our window from the desktop or starts it from the
    overview, which closes it). The lab closes it through GNOME Shell's own OverviewActive property before the frame is
    shown; the property read before and after (no key typed)"""
    base = ["gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell", "--method"]

    def get():
        r = subprocess.run(base + ["org.freedesktop.DBus.Properties.Get", "org.gnome.Shell", "OverviewActive"],
                           capture_output=True, text=True, env=session_env(), timeout=20)
        return (r.stdout or r.stderr).strip()[:120]
    before = get()
    s = subprocess.run(base + ["org.freedesktop.DBus.Properties.Set", "org.gnome.Shell", "OverviewActive", "<false>"],
                       capture_output=True, text=True, env=session_env(), timeout=20)
    time.sleep(1)                              # the overview's closing animation
    return {"before": before, "set": (s.stdout or s.stderr).strip()[:120], "after": get()}


def focused(title):
    """112.3 DD3 (b) (after P109b's run 4): which widget of our process's top window TITLE holds the keyboard focus, as
    the desktop's accessibility bus (AT-SPI, through GObject's Atspi) gives it: {"focused": [role, name] or None,
    "window": found}; {"focused": None, "why": ...} when AT-SPI cannot be asked. Only the application's direct children
    are looked at for the window (the main window's web page is a large tree), then that window's tree"""
    try:
        import gi
        gi.require_version("Atspi", "2.0")
        from gi.repository import Atspi
    except (ImportError, ValueError) as ex:
        return {"focused": None, "why": "no AT-SPI: " + str(ex)[:80]}
    e = session_env()
    for k in ("DBUS_SESSION_BUS_ADDRESS", "DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR"):
        if e.get(k):
            os.environ[k] = e[k]

    def kids(o):
        return [c for c in (o.get_child_at_index(i) for i in range(o.get_child_count())) if c is not None]

    def first_focused(o, depth=0):
        if depth > 30:
            return None
        if o.get_state_set().contains(Atspi.StateType.FOCUSED):   # GTK 4 marks the focus widget alone
            return o
        for c in kids(o):
            f = first_focused(c, depth + 1)
            if f is not None:
                return f
        return None
    try:
        d = Atspi.get_desktop(0)
        for app in kids(d):
            if (app.get_name() or "") != APP:
                continue
            for w in kids(app):
                if w.get_role_name() in ("dialog", "frame", "window") and w.get_name() == title:
                    f = first_focused(w)
                    return {"focused": [f.get_role_name(), f.get_name()] if f is not None else None, "window": True}
        return {"focused": None, "window": False}
    except Exception as ex:                    # GLib.Error from the bus
        return {"focused": None, "why": "AT-SPI: " + str(ex)[:80]}


def launch(args, root=PROG):
    log = open(os.path.join(P, "launch-%d.txt" % int(time.time())), "w")
    p = subprocess.Popen([root + "/dn-shell"] + args, env=session_env(), cwd=root, stdin=subprocess.DEVNULL, stdout=log,
                         stderr=subprocess.STDOUT, start_new_session=True)
    return p.pid


OPENER = os.path.join(P, "opener.sh")
OPENED = os.path.join(P, "opened.txt")
OPENER_ENTRY = os.path.join(HOME, ".local", "share", "applications", "dn-test-opener.desktop")
MIMEAPPS = os.path.join(HOME, ".config", "mimeapps.list")
MIMEAPPS_ASIDE = os.path.join(P, "mimeapps.list.aside")


def opener(word):
    """121.4 on the real desktop: the lab's handler of https, set as this user's default and taken away again"""
    if word == "set":
        with open(OPENER, "w") as f:
            f.write("#!/bin/sh\n{ printf 'args=%s\\n' \"$*\"; printf 'startup=%s\\n' \"${DESKTOP_STARTUP_ID:-}${XDG_ACTIVATION_TOKEN:-}\"; "
                    "printf 'label=%s\\n' \"$(cat /proc/self/attr/apparmor/current 2>/dev/null || cat /proc/self/attr/current)\"; "
                    # P123's LK1: who started it, by its control group (a child keeps its starter's: the frame's own, or
                    # xdg-desktop-portal.service's when GtkUriLauncher hands the address to the portal); never by its
                    # parent, which GLib's spawn leaves to the session's reaper through an intermediate child
                    "printf 'cgroup=%s\\n' \"$(tail -n 1 /proc/self/cgroup | cut -d: -f3)\"; "
                    "printf 'userns=%s\\n' \"$(unshare --user --map-root-user true 2>&1 && echo mapped)\"; } >> '" + OPENED + "'\n")
        os.chmod(OPENER, 0o755)
        os.makedirs(os.path.dirname(OPENER_ENTRY), exist_ok=True)
        with open(OPENER_ENTRY, "w") as f:
            f.write("[Desktop Entry]\nType=Application\nName=DN test opener\nExec=" + OPENER + " %u\n"
                    "MimeType=x-scheme-handler/https;x-scheme-handler/http;\nStartupNotify=true\nNoDisplay=true\n")
        if os.path.exists(MIMEAPPS) and not os.path.exists(MIMEAPPS_ASIDE):
            os.replace(MIMEAPPS, MIMEAPPS_ASIDE)
        os.makedirs(os.path.dirname(MIMEAPPS), exist_ok=True)
        with open(MIMEAPPS, "w") as f:
            f.write("[Default Applications]\nx-scheme-handler/https=dn-test-opener.desktop\nx-scheme-handler/http=dn-test-opener.desktop\n")
        subprocess.run(["update-desktop-database", os.path.dirname(OPENER_ENTRY)], capture_output=True)
        q = subprocess.run(["gio", "mime", "x-scheme-handler/https"], capture_output=True, text=True, env=session_env())
        return {"set": True, "default": (q.stdout.splitlines() or [""])[0][:160]}
    if word == "read":
        recs, cur = [], {}
        for ln in (read(OPENED) or "").splitlines():
            k, _, v = ln.partition("=")
            cur[k] = v
            if k == "userns":
                recs.append(cur)
                cur = {}
        return {"records": recs}
    for f in (OPENER, OPENED, OPENER_ENTRY, MIMEAPPS):
        if os.path.lexists(f):
            os.remove(f)
    if os.path.exists(MIMEAPPS_ASIDE):
        os.replace(MIMEAPPS_ASIDE, MIMEAPPS)
    subprocess.run(["update-desktop-database", os.path.dirname(OPENER_ENTRY)], capture_output=True)
    return {"cleared": True, "mimeapps back": os.path.exists(MIMEAPPS)}


def stop():
    for sig, wait in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
        for p in ours_running():
            try:
                os.kill(p, sig)
            except OSError:
                pass
        t0 = time.time()
        while time.time() - t0 < wait and ours_running():
            time.sleep(0.1)
        if not ours_running():
            return True
    return not ours_running()


def chan(timeout=60):
    from engtest import Chan
    t0 = time.time()
    while time.time() - t0 < timeout:
        ch = None
        try:
            ch = Chan((read(os.path.join(DATA, "run", "channel")) or "").strip(), timeout=2)
            if ch.hello((read(os.path.join(DATA, "run", "token")) or "").strip()).get("ok"):
                return ch
            ch.close()
        except Exception:
            if ch:
                try:
                    ch.close()
                except Exception:
                    pass
        time.sleep(1)
    return None


def mirror_serve():
    """the detached mirror: test_update's Repo serving 0.1.1's file, its url and root written, kept until the stop file"""
    os.environ["PYTHONPATH"] = os.path.join(P, "site")
    sys.path.insert(0, os.path.join(P, "site"))
    import test_update as TU
    r = TU.Repo()
    r.release(80, logged=True, path="linux/DeepNile-0.1.1-x86_64.run", payload=os.path.join(P, "DeepNile-Setup-0.1.1-x86_64.run"))
    with open(os.path.join(P, "mirror.json"), "w") as f:
        json.dump({"url": r.url, "root": r.root}, f)
    stopf = os.path.join(P, "mirror.stop")
    while not os.path.exists(stopf):
        time.sleep(0.5)
    r.close()
    os.remove(stopf)


def remove():
    from linuxpage import Hook, Page
    from engtest import wait_for

    def wait_js(pg, expr, timeout=20):
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if pg.evaluate(expr):
                    return True
            except Exception:
                pass
            time.sleep(0.1)
        raise TimeoutError(expr)
    rt = f"/run/user/{UID}"
    h = Hook(DATA)
    pg = Page(h, None)
    try:
        wait_js(pg, "document.readyState === 'complete' && window.chrome && chrome.webview !== undefined")
        info = pg.evaluate("""() => new Promise(res => { chrome.webview.addEventListener('message', function f(ev) {
              if (ev.data && ev.data.shell === 'remove_info') { chrome.webview.removeEventListener('message', f); res(ev.data.installed); } });
              chrome.webview.postMessage({shell: 'remove_info'}); })""")
        pg.evaluate("() => { chrome.webview.postMessage({shell: 'remove_open'}); return true; }")
    finally:
        h.close()
    d = wait_for(lambda: glob.glob(os.path.join(rt, "DeepNile-remove-*", "data", "run", "shell-test.sock")), 30, 0.1)
    if not d:
        return {"info": info, "err": "no removal window"}
    rh = Hook(os.path.dirname(os.path.dirname(d[0])))
    rp = Page(rh, None)
    try:
        wait_js(rp, "!!document.getElementById('remove') && !!document.getElementById('o1')")
        rp.evaluate("() => { document.getElementById('o1').checked = true; document.getElementById('o2').checked = true; return true; }")
        rp.click("#remove")
        t0 = time.time()
        while time.time() - t0 < 60:
            try:
                if rp.evaluate("() => !!document.querySelector('.i-list') || !!document.getElementById('again')"):
                    break
            except Exception:
                pass
            time.sleep(0.1)
        listed = rp.evaluate("() => [...document.querySelectorAll('.i-list li')].map(e => e.textContent)")
        kept_in = rp.evaluate("() => { const e = document.querySelector('.i-path'); return e ? e.textContent : null; }")
        rp.click("#quit")
    finally:
        rh.close()
    gone = bool(wait_for(lambda: not glob.glob(os.path.join(rt, "DeepNile-remove-*")), 20, 0.1))
    left = [x for x in [PROG, ENTRY, AUTO] + [os.path.join(HOME, ".local", "share", "icons", "hicolor", f"{n}x{n}", "apps", APP + ".png") for n in SIZES]
            if os.path.lexists(x)]
    return {"info": info, "listed": listed, "kept_in": kept_in, "folder_gone": gone, "left": left, "data_left": os.path.exists(DATA)}


def main():
    v = sys.argv[1] if len(sys.argv) > 1 else ""
    a = sys.argv[2:]
    if v == "install":
        f = os.path.join(P, f"DeepNile-Setup-{a[0]}-x86_64.run")
        with open(os.path.join(P, f"setup-{a[0]}.txt"), "w") as log:
            p = subprocess.Popen([f], env=session_env(), cwd=HOME, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = p.wait(180)
            except subprocess.TimeoutExpired:
                p.kill()
                code = "timeout"
        out({"code": code, "said": (read(os.path.join(P, f"setup-{a[0]}.txt")) or "")[-300:]})
    elif v == "install-bg":
        f = os.path.join(P, f"DeepNile-Setup-{a[0]}-x86_64.run")
        code = os.path.join(P, f"setup-{a[0]}.code")
        if os.path.exists(code):
            os.remove(code)
        log = open(os.path.join(P, f"setup-{a[0]}.txt"), "w")
        pr = subprocess.Popen(["sh", "-c", '"$1"; echo $? > "$2"', "sh", f, code], env=session_env(), cwd=HOME, stdin=subprocess.DEVNULL,
                              stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        open(os.path.join(P, f"setup-{a[0]}.pgid"), "w").write(str(pr.pid))
        out({"pid": pr.pid})
    elif v == "install-end":
        code, lim = os.path.join(P, f"setup-{a[0]}.code"), float(a[1]) if len(a) > 1 else 60
        t0 = time.time()
        while time.time() - t0 < lim and not (read(code) or "").strip():
            time.sleep(0.3)
        c = (read(code) or "").strip()
        if not c:
            try:
                os.killpg(int(read(os.path.join(P, f"setup-{a[0]}.pgid")) or "0"), signal.SIGKILL)
            except (OSError, ValueError):
                pass
        time.sleep(1)
        left = [os.path.basename(x) for x in glob.glob(f"/run/user/{UID}/DeepNile-*") + glob.glob("/tmp/DeepNile-*")]
        out({"code": int(c) if c.isdigit() else "timeout", "left": left, "said": (read(os.path.join(P, f"setup-{a[0]}.txt")) or "")[-300:]})
    elif v == "tidy":
        st = stop()
        import shutil
        for d in (PROG, DATA):
            shutil.rmtree(d, ignore_errors=True)
        for f in [ENTRY, AUTO] + [os.path.join(HOME, ".local", "share", "icons", "hicolor", f"{n}x{n}", "apps", APP + ".png") for n in SIZES]:
            if os.path.lexists(f):
                os.remove(f)
        theme = os.path.join(HOME, ".local", "share", "icons", "hicolor")   # as the program's removal does (90.3 as amended)
        if os.path.isdir(theme):
            os.utime(theme)
        subprocess.run(["update-desktop-database", os.path.dirname(ENTRY)], capture_output=True)
        out({"stopped": st, "left": [x for x in (PROG, DATA, ENTRY, AUTO) if os.path.lexists(x)]})
    elif v == "check":
        out({"bad": check(a[0])})
    elif v == "logs":
        size, new = logs_since(a[0] if a else "")
        words = (" START ", " SHOWN ", " READY ", " OPENED ", " SECOND ", " UPDATE ", " KEYS ", " REFUSED ", " WINDOW ", " TRAY ", " STOP",
                 " HANDOVER ", " SANDBOX ", " QUIT ",   # 99.7's and 105's (P103d's RS4: without them its lines never came); QUIT: P103f's RD7
                 " FLYOUT ", " SAVE ", " SHEET ", " PLACE ",   # program-spec 112's (P109's run 1: without them DD1 read none)
                 " REMOVE ", " ENGINE ",   # 120's and the engine's start (P117)
                 " SHARE ")   # 122's state of the menu's pause line (P119's TM1: without it the case read none)
        out({"size": size, "lines": [ln for ln in new if ln.startswith("###") or any(w in ln for w in words)][-80:]})
    elif v == "procs":
        out(procs())
    elif v == "keyform":
        out(keyform())
    elif v == "xclasses":
        out(xclasses())
    elif v == "greeter":
        out(greeter())
    elif v == "xframe":
        out(xframe())
    elif v == "kwins":
        out(kwins())
    elif v == "xwins":
        out(xwins())
    elif v == "buswatch":
        out(buswatch(*sys.argv[2:4]))
    elif v == "hookjs":
        out({"value": hook_one({"js": sys.argv[2]})})
    elif v == "hookdo":
        out(hook_one({"do": sys.argv[2]}))
    elif v == "wjson":
        os.makedirs(DATA, exist_ok=True)
        pth = os.path.join(DATA, "window.json")
        with open(os.open(pth, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(json.dumps({"v": 1, "w": int(sys.argv[2]), "h": int(sys.argv[3]), "max": sys.argv[4] == "true"}) + "\n")
        out({"written": read(pth)})
    elif v == "watchmax":
        out(watchmax(float(sys.argv[2])))
    elif v == "pdfs":
        out(pdfs(sys.argv[2]))
    elif v == "aside":
        out(aside())
    elif v == "kframe":
        out(kframe())
    elif v == "keyring":
        out(keyring(a))
    elif v == "unlock":
        out(unlock())
    elif v == "overview-off":
        out(overview_off())
    elif v == "focused":
        out(focused(sys.argv[2]))
    elif v == "launch":
        out({"pid": launch(a)})
    elif v == "launch-sys":
        out({"pid": launch(a, SYS)})
    elif v == "opener":
        out(opener(a[0]))
    elif v == "stop":
        out({"stopped": stop(), "left": ours_running()})
    elif v == "mirror-start":
        for f in ("mirror.json", "mirror.stop"):
            if os.path.exists(os.path.join(P, f)):
                os.remove(os.path.join(P, f))
        log = open(os.path.join(P, "mirror.txt"), "w")
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "mirror-serve"], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                         start_new_session=True, env=dict(os.environ, PYTHONPATH=os.path.join(P, "site")))
        t0 = time.time()
        while time.time() - t0 < 120 and not os.path.exists(os.path.join(P, "mirror.json")):
            time.sleep(0.5)
        out(json.loads(read(os.path.join(P, "mirror.json")) or '{"err": "no mirror"}') if os.path.exists(os.path.join(P, "mirror.json"))
            else {"err": "no mirror: " + (read(os.path.join(P, "mirror.txt")) or "")[-400:]})
    elif v == "mirror-serve":
        mirror_serve()
    elif v == "mirror-stop":
        open(os.path.join(P, "mirror.stop"), "w").close()
        out({"asked": True})
    elif v == "first":
        ch = chan()
        if not ch:
            out({"err": "no channel"})
            return
        docs = ch.call("legal.get")["r"]["docs"]
        r1 = ch.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        r2 = ch.call("first.measure", timeout=60)
        r3 = ch.call("first.finish")
        ch.close()
        out({"agree": r1.get("ok"), "measure": r2.get("ok"), "finish": r3.get("ok")})
    elif v == "update":
        ch = chan()
        if not ch:
            out({"err": "no channel"})
            return
        r = ch.call(a[0], timeout=60)
        ch.close()
        out(r.get("r") if r.get("ok") else {"err": r.get("err")})
    elif v == "runner":
        try:
            out(json.loads(read(os.path.join(DATA, "updates", "runner.json")) or "null"))
        except ValueError:
            out(None)
    elif v == "remove":
        out(remove())
    else:
        out({"err": "no verb " + v})


if __name__ == "__main__":
    main()
