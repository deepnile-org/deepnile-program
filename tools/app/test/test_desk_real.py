#!/usr/bin/env python3
"""The program on a real desktop (docs/program-spec.md 104, round P103c): the lab's Hyper-V machine dn-gnome (Ubuntu
24.04.5, GNOME 46 under Wayland, GDM's automatic sign-in), driven from the PC. Its screen is read by Hyper-V's thumbnail
call and its keys and pointer are Hyper-V's synthetic ones (vmdesk.ps1): GNOME takes them as a person's. Its steps
inside the machine are desk_vm.py's, over ssh with the lab's test key. Every picture a case judges is kept in OUT.

    python tools/app/test/test_desk_real.py OUT --pkg DIR [--desk gnome|kde] [prep] [RD1 ...]
      --desk kde   the lab's second machine dn-kde (Kubuntu 24.04, Plasma 5.27 on X11; program-spec 107.2): the
             panel at the bottom, our icon in its tray, the icon's menu on a right click, Kickoff for the grid
      --desk kde-wayland   the same machine signed in to Plasma on Wayland (program-spec 111, round P108): windows
             read from KWin's own list (desk_vm's kwins and kframe), not from X; the session checked before the cases
      prep   copies the packages (DIR: DeepNile-Setup-0.1.0/0.1.1-x86_64.run, built as run_install_linux.sh builds
             them), the tree's needed parts and the test mirror's python-tuf into the machine's ~/p103c
      RDn    the cases, in the order given (each depends on the one before: RD1 to RD6), each once; RD7 the icon's
             menu item by item (106.6), with the frame already in the background; RD8 (--desk kde only, 107.5) a
             person who signs in with the password at SDDM's greeter: PAM opens KWallet, the device key goes into it
      RSn    program-spec 105.8's cases (WebKit's sandbox on Ubuntu; DIR also holds deepnile_0.1.0_amd64.deb)
      UC1, LK1   program-spec 120.4's and 121.4's cases on dn-gnome (a dead per-user install removed from the system's
             program; a link's program without our profile), after RS1's state, LK1 after UC1 (the .deb there)
      userns-off, userns-on   the lab's step around RD1-RD6 on this Ubuntu (105.8): the restriction off, or on again
      open   the lab's step before RD4 run again alone (104.3): the window opened from the app grid, its box kept
      install   the lab's step before a case standing on RD1's install, run again alone: 0.1.0 installed, its window
The password typed into GNOME's prompts is downloads\\vm\\vm-login.txt's, never printed (D-I4)."""
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tarfile
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
VMD = os.path.join(HERE, "vmdesk.ps1")
VMDIR = os.path.join(ROOT, "downloads", "vm")
args = [a for a in sys.argv[1:]]
OUT = os.path.abspath(args.pop(0))
PKG = None
if "--pkg" in args:
    i = args.index("--pkg")
    PKG = args[i + 1]
    del args[i:i + 2]
DESK = "gnome"
if "--desk" in args:
    i = args.index("--desk")
    DESK = args[i + 1]
    del args[i:i + 2]
if DESK not in ("gnome", "gnome-x11", "kde", "kde-wayland", "cinnamon", "cosmic"):
    sys.exit("--desk is gnome, gnome-x11, kde, kde-wayland, cinnamon or cosmic")   # gnome-x11: GNOME's Xorg session on dn-gnome (112.1, P109b)
KDE = DESK in ("kde", "kde-wayland")   # Plasma, on X11 or on Wayland (program-spec 107, 111)
LIVE = DESK in ("cinnamon", "cosmic")  # section 115 (P112): Linux Mint's and Pop!_OS's live sessions, DN_VM names the machine
if LIVE and "DN_VM" not in os.environ:
    sys.exit("--desk cinnamon or cosmic needs DN_VM (dn-mint, dn-pop24, dn-pop26) and DN_VM_USER (the live user)")
VM = os.environ.get("DN_VM", "dn-kde" if KDE else "dn-gnome")
USER = os.environ.get("DN_VM_USER", "dn")      # 104.1's dn; a live session's own user (115.1: mint, pop-os)
os.makedirs(OUT, exist_ok=True)
KEY = os.path.join(VMDIR, "desk-key")          # the key's copy stays in downloads (never committed), not in OUT
# a live session makes new host keys at each boot: its own known-hosts file a machine, never the installed machines'
KH = os.path.join(VMDIR, f"live-known-hosts-{VM}" if LIVE else "desk-known-hosts")
RESULTS = os.path.join(OUT, "results.txt")
W, H = 1280, 800
if KDE:   # Plasma's panel at the bottom, 44 px; our icon in its tray; the menu on a right click (107.2)
    TOP, BOT = 0, 44
    TRAY = (900, H - BOT, W, H)
    MENU_AREA = (W - 560, H - BOT - 460, W, H)   # Plasma's menu covers the panel's top edge (P103g's run 2)
    MENU_BUTTON = "right"
else:               # GNOME's top bar, 32 px; the icon's menu on a click
    TOP, BOT = 32, 0
    TRAY = (900, 0, W, TOP)
    MENU_AREA = (W - 560, TOP, W, 460)
    MENU_BUTTON = "left"
AREA = (0, TOP, W, H - BOT)   # the desktop between the panels: where windows, the grid and menus are judged


def say(s):
    print(s, flush=True)
    with open(os.path.join(OUT, "run.log"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + s + "\n")


def report(name, ok, text):
    line = f"{name} {'PASS' if ok else 'FAIL'}: {text}"
    say(line)
    with open(RESULTS, "a", encoding="utf-8") as f:
        f.write(line + "\n")


# ---------------------------------------------------------------- the PC's side: Hyper-V and ssh

def ps(*a, env=None, check=True):
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", VMD] + [str(x) for x in a],
                       capture_output=True, text=True, env=dict(os.environ, DN_VM=VM, **(env or {})), timeout=120)
    line = (r.stdout or "").strip().splitlines()[-1:] or [""]
    if check and (r.returncode != 0 or not line[0].startswith("ok")):
        raise RuntimeError(f"vmdesk {a[0]}: {line[0] or r.stderr.strip()[:200]}")
    return line[0]


def vm_ip(timeout=240):
    if LIVE and os.environ.get("DN_VM_IP"):   # 115.1: a live session may have no Hyper-V data exchange daemon, so the
        return os.environ["DN_VM_IP"]           # host never learns its address; the lab reads it on the live screen
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            f"(Get-VMNetworkAdapter -VMName '{VM}').IPAddresses | Where-Object {{ $_ -match '^\\d+\\.\\d+\\.\\d+\\.\\d+$' }}"],
                           capture_output=True, text=True, timeout=60)
        ip = (r.stdout or "").strip().splitlines()
        if ip:
            return ip[0].strip()
        time.sleep(3)
    raise TimeoutError("no address for the machine")


IP = None


def key_copy():
    """the lab's test key, copied beside it in downloads\vm with this account alone allowed (Windows' ssh refuses a key
    others can read)"""
    if not os.path.exists(KEY):
        with open(os.path.join(VMDIR, "dn-vm-key"), "rb") as f, open(KEY, "wb") as o:
            o.write(f.read())
        subprocess.run(["icacls", KEY, "/inheritance:r", "/grant:r", os.environ["USERNAME"] + ":(R)"], capture_output=True)


SSH_NOT_STARTED = 0xC0000142   # Windows' STATUS_DLL_INIT_FAILED: Git's ssh.exe died before it ran (P103g's run 3)


def ssh(cmd, inp=None, timeout=300):
    for _ in range(3):   # ssh.exe that never started sent nothing to the machine, so starting it again is safe
        r = subprocess.run(["ssh", "-i", KEY, "-o", "UserKnownHostsFile=" + KH, "-o", "StrictHostKeyChecking=accept-new", "-o", "BatchMode=yes",
                            "-o", "ConnectTimeout=10", USER + "@" + IP, cmd], input=inp, capture_output=True, timeout=timeout)
        if r.returncode != SSH_NOT_STARTED or r.stdout or r.stderr:
            return r
        time.sleep(2)
    return r


def vm(verb, *a, timeout=300):
    r = ssh("python3 ~/p103c/tree/tools/app/test/desk_vm.py " + " ".join(shlex.quote(str(x)) for x in (verb,) + a), timeout=timeout)
    t = r.stdout.decode("utf-8", "replace").strip().splitlines()
    try:
        return json.loads(t[-1])
    except (IndexError, ValueError):
        raise RuntimeError(f"desk_vm {verb}: exit {r.returncode}: {(r.stdout + r.stderr).decode('utf-8', 'replace')[-400:]}")


def wait_ssh(timeout=240):
    global IP
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            IP = vm_ip(30)
            if ssh("true", timeout=30).returncode == 0:
                return True
        except Exception:
            pass
        time.sleep(5)
    return False


def password():
    with open(os.path.join(VMDIR, "vm-login.txt"), encoding="utf-8") as f:
        return f.readline().strip()


def type_password():
    ps("secret", env={"DN_VM_TEXT": password()})   # never "text -": PowerShell 5.1 ends with 2 on a lone "-"


def kwallet_prompt():
    """K-I3 (107.4, after P103g's run 2): on Plasma the password is typed only into KWallet's own window, a window of
    kwalletd5's that KWin holds; on GNOME (Wayland) the shell's prompt is not a window anyone can name, as before.
    Under Plasma on Wayland KWin's own list says it (111.2: kwins); no answer from it types nothing"""
    if not KDE:
        return True
    if DESK == "kde-wayland":
        return any(w["cls"].startswith(WALLET) for w in (vm("kwins").get("windows") or []))
    return any(c.startswith(WALLET) for c in vm("xclasses").get("classes", []))


# KWallet's own daemon by its window's class: kwalletd5 (Plasma 5), kwalletd6, and KF 6's ksecretd (Plasma 6.6 on
# Kubuntu 26.04, P111's run 1: "KDE Wallet Service", class org.kde.ksecretd; 114.2 named it before it was seen)
WALLET = ("kwalletd", "org.kde.ksecretd", "ksecretd")
WALLET_DAEMONS = ("kwalletd5", "kwalletd6", "ksecretd")   # RD8: whichever of them runs for dn


# ---------------------------------------------------------------- pictures

def shot(name):
    p = os.path.join(OUT, name + ".png")
    ps("shot", p, W, H)
    return np.asarray(Image.open(p).convert("RGB")).astype(np.int16)


def changed_blocks(a, b, thr=40, blk=8):
    d = np.abs(a - b).max(axis=2)
    hh, ww = d.shape[0] // blk, d.shape[1] // blk
    m = d[:hh * blk, :ww * blk].reshape(hh, blk, ww, blk).mean(axis=(1, 3))
    return m >= thr


def changed_box(a, b, y_min=TOP, region=None, y_max=H - BOT):
    """the largest connected box of 8x8 blocks that changed between two pictures, between y_min and y_max (and inside
    region: x0, y0, x1, y1), as (x0, y0, x1, y1); None when nothing changed"""
    c = changed_blocks(a, b)
    hh, ww = c.shape
    y0b = (y_min + 7) // 8
    c[:y0b, :] = False
    c[y_max // 8:, :] = False
    if region:
        rx0, ry0, rx1, ry1 = [v // 8 for v in region]
        keep = np.zeros_like(c)
        keep[ry0:ry1, rx0:rx1] = True
        c &= keep
    seen = np.zeros_like(c)
    best = None
    for y in range(hh):
        for x in range(ww):
            if c[y, x] and not seen[y, x]:
                st = [(y, x)]
                seen[y, x] = True
                n, bx0, by0, bx1, by1 = 0, x, y, x, y
                while st:
                    cy, cx = st.pop()
                    n += 1
                    bx0, by0, bx1, by1 = min(bx0, cx), min(by0, cy), max(bx1, cx), max(by1, cy)
                    for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                        if 0 <= ny < hh and 0 <= nx < ww and c[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            st.append((ny, nx))
                if best is None or n > best[0]:
                    best = (n, bx0 * 8, by0 * 8, bx1 * 8 + 8, by1 * 8 + 8)
    return best[1:] if best else None


def changed_union(a, b, region, y_min=TOP, y_max=H - BOT):
    """the box around every 8x8 block that changed inside region (x0, y0, x1, y1), below y_min; None when none did. For a
    menu: its rows of words are apart from each other, so the largest connected box is one row (P103e's RD4, 5 Dec:
    mutter's window menu, light over our light window, came out as its one shaded row, 248 by 48)"""
    c = changed_blocks(a, b)
    c[:(y_min + 7) // 8, :] = False
    c[y_max // 8:, :] = False
    rx0, ry0, rx1, ry1 = [v // 8 for v in region]
    keep = np.zeros_like(c)
    keep[ry0:ry1, rx0:rx1] = True
    ys, xs = np.nonzero(c & keep)
    if not len(ys):
        return None
    return (int(xs.min()) * 8, int(ys.min()) * 8, int(xs.max()) * 8 + 8, int(ys.max()) * 8 + 8)


def size(box):
    return (box[2] - box[0], box[3] - box[1]) if box else (0, 0)


def lapis(a, box=(0, 0, W, H)):
    """our icon's colour (its blue, about 32-47, 64-79, 176-191), as Hyper-V's 5-6-5 picture keeps it: a count"""
    x0, y0, x1, y1 = box
    r, g, b = a[y0:y1, x0:x1, 0], a[y0:y1, x0:x1, 1], a[y0:y1, x0:x1, 2]
    return int(((r >= 16) & (r <= 64) & (g >= 48) & (g <= 96) & (b >= 160) & (b <= 208)).sum())


def lapis_dense(a, box=(0, 0, W, H), blk=16, least=24):
    """our colour only where it is dense like an icon: in BLK by BLK px blocks holding LEAST such pixels or more (P108's
    run 3: the edges of dark words in Kickoff's field and results under KWin's software painter, 35 pixels and at most
    11 in a block, were taken for our icon; ours holds up to 245 in a block, RD1)"""
    x0, y0, x1, y1 = box
    r, g, b = a[y0:y1, x0:x1, 0], a[y0:y1, x0:x1, 1], a[y0:y1, x0:x1, 2]
    m = (r >= 16) & (r <= 64) & (g >= 48) & (g <= 96) & (b >= 160) & (b <= 208)
    hh, ww = m.shape[0] // blk * blk, m.shape[1] // blk * blk
    c = m[:hh, :ww].reshape(hh // blk, blk, ww // blk, blk).sum(axis=(1, 3))
    return int(c[c >= least].sum())


def grid_search(name, word="deepnile"):
    """GNOME's overview: Super, the word typed; the picture; Esc twice"""
    ps("key", "super")
    time.sleep(1.5)
    ps("text", word)
    time.sleep(2.5)
    a = shot(name)
    ps("key", "esc")
    time.sleep(0.5)
    ps("key", "esc")
    time.sleep(1.0)
    return a


def lines_since(k):
    lg = vm("logs", k)
    return lg["size"], lg["lines"]


def has(lines, word):
    return [ln for ln in lines if word in ln]


# ---------------------------------------------------------------- prep

def prep():
    key_copy()
    if not wait_ssh(60):
        raise RuntimeError("the machine does not answer over ssh")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for v in ("0.1.0", "0.1.1"):
            t.add(os.path.join(PKG, f"DeepNile-Setup-{v}-x86_64.run"), f"DeepNile-Setup-{v}-x86_64.run")
        for d in (DEB, DEB11, OTHERDEB, OTHERDEB11):   # 105.8's RS cases: the system package, built by syspkg.py from the
                                           # same stage; 126's PK1: a lab's 0.1.1; 127's PK2: a lab's package with no
                                           # DeepNile; 128's PK3: that package's 1.1
            if os.path.exists(os.path.join(PKG, d)):
                t.add(os.path.join(PKG, d), d)
        for d in ("tools/engine/test", "tools/app/test", "tools/app/shell/linux/icons", "tools/fetch", "tools/release"):
            for dp, dns, fns in os.walk(os.path.join(ROOT, d)):
                dns[:] = [x for x in dns if x not in ("__pycache__", ".venv", "out")]
                for f in fns:
                    if f.endswith((".py", ".png", ".json", ".txt", ".sh")):
                        full = os.path.join(dp, f)
                        t.add(full, "tree/" + os.path.relpath(full, ROOT).replace("\\", "/"))
        site = os.path.join(ROOT, "tools", "release", ".venv", "Lib", "site-packages")
        for pkg in ("tuf", "securesystemslib"):
            for dp, dns, fns in os.walk(os.path.join(site, pkg)):
                dns[:] = [x for x in dns if x != "__pycache__"]
                for f in fns:
                    full = os.path.join(dp, f)
                    t.add(full, "site/" + os.path.relpath(full, site).replace("\\", "/"))
    r = ssh("rm -rf ~/p103c && mkdir -p ~/p103c && tar -xf - -C ~/p103c && chmod +x ~/p103c/*.run && ls ~/p103c && du -sh ~/p103c | cut -f1", inp=buf.getvalue())
    say("prep: " + r.stdout.decode().replace("\n", " ") + r.stderr.decode()[-200:])
    return r.returncode == 0


# ---------------------------------------------------------------- the cases

S = {}   # what a case leaves for the next: the clean desktop, the log's offset, the window's box


def rd0(keep=False):
    """the desktop before anything of ours: the picture every window is found against. The pointer first goes to the
    desktop's middle (P108's run 1: left on our icon by RD2's click, Plasma's hover look hid the icon from RD7)"""
    ps("move", W // 2, H // 2)
    # a run that starts in the middle of a round finds the last run's frame still up (P111's run 2: its window was in
    # the clean picture, so every box after it was that window's place): ours ended first, then the picture. KEEP:
    # RD7's base is the frame in the background that the lab's steps started, with no window (run 3: ended here, RD7
    # found no icon)
    left = vm("procs")
    stopped = vm("stop") if left and not keep else None
    time.sleep(1.5)   # the hover's look and the tooltip gone (and the window's close drawn)
    S["clean"] = shot("RD0-clean")
    S["k"] = vm("logs")["size"]
    say(f"RD0: the clean desktop kept; ours running before it: {len(left)}, stopped {stopped}; nothing of ours running now: {vm('procs') == []}; log bytes {S['k']}")


def rd1():
    k0 = S.get("k", 0)
    t0 = time.time()
    inst = vm("install", "0.1.0", timeout=240)
    t_inst = time.time() - t0
    shown = []
    t1 = time.time()
    while time.time() - t1 < 40 and not shown:
        S["k1"], ln = lines_since(k0)
        shown = has(ln, " SHOWN ")
        time.sleep(1)
    time.sleep(2)
    a1 = shot("RD1-1-installed")
    box = changed_box(S["clean"], a1)
    bad = vm("check", "0.1.0")["bad"]
    # the engine's first start and the keyring: what GNOME shows, answered as an owner would
    kf = vm("keyform")
    prompt = "none seen"
    if not kf["device"]:
        time.sleep(3)
        a2 = shot("RD1-2-keyring")
        pbox = changed_box(a1, a2)
        prompt = f"a new box {pbox} {size(pbox)}" if pbox else "no new box"
        if pbox and size(pbox)[0] >= 200 and not kwallet_prompt():
            prompt += ", not KWallet's: nothing typed (K-I3)"
        elif pbox and size(pbox)[0] >= 200:
            type_password()
            ps("key", "tab")
            type_password()
            ps("key", "enter")
            for _ in range(20):
                time.sleep(1)
                kf = vm("keyform")
                if kf["device"]:
                    break
            shot("RD1-3-after-keyring")
    a4 = grid_search("RD1-4-grid")
    lap = lapis(a4, AREA)
    S["box"] = box
    _, ln = lines_since(k0)
    keys = has(ln, " KEYS ")
    ok = inst.get("code") == 0 and not bad and bool(shown) and box is not None and size(box)[0] >= 400 and size(box)[1] >= 300 and lap >= 40
    report("RD1", ok, f"the setup's exit {inst.get('code')} in {t_inst:.0f} s; 90.3's files: {bad or 'as written'}; SHOWN: {shown[-1][-60:] if shown else 'no'}; "
           f"the window's box {box} {size(box)}; the keyring: {prompt}; the device key's form {kf['device']}, 'S' ids {len(kf['ids'])}; "
           f"KEYS lines {[x.split(' KEYS ', 1)[-1][:90] for x in keys][-3:]}; the app grid: {lap} pixels of our colour")


def rd2():
    k0 = vm("logs")["size"]
    ssh("sudo -n systemctl reboot", timeout=30)
    time.sleep(20)
    up = wait_ssh(420)   # P103g: dn-kde's restart took more than 240 s (run 1)
    if not up:
        report("RD2", False, "the machine did not answer within 420 s of the restart")
        return
    sess = None
    t0 = time.time()
    while time.time() - t0 < 180 and not sess:
        r = ssh("loginctl list-sessions --no-legend | awk '$4 == \"seat0\" {print $1}' | head -1").stdout.decode().strip()
        if r:
            kv = dict(x.split("=", 1) for x in ssh(f"loginctl show-session {r} -p State -p Type -p Timestamp").stdout.decode().splitlines() if "=" in x)
            if kv.get("State") in ("active", "online"):   # (with --value loginctl prints in its own order, not the -p order)
                sess = (r, [kv.get("State", ""), kv.get("Type", ""), kv.get("Timestamp", "")])
        time.sleep(2)
    if not sess:
        report("RD2", False, "no session on seat0 within 180 s")
        return
    bg = []
    t1 = time.time()
    while time.time() - t1 < 120 and not bg:
        bg = [p for p in vm("procs") if p["exe"] == "dn-shell" and "--background" in p["args"]]
        time.sleep(2)
    t_bg = time.time() - t1
    time.sleep(8)
    a1 = shot("RD2-1-signin")
    box1 = changed_box(S["clean"], a1)
    prompt = "none"
    if box1 and size(box1)[0] >= 200 and not kwallet_prompt():
        prompt = f"a box {box1} {size(box1)}, not KWallet's: nothing typed (K-I3)"
    elif box1 and size(box1)[0] >= 200:
        prompt = f"a box {box1} {size(box1)}"
        # GNOME Shell's keyring prompt: Enter in its first field answers an unlock, or moves to a new keyring's second
        # field (P103c's third run met the new keyring's): the password and Enter again while the prompt is there
        type_password()
        ps("key", "enter")
        time.sleep(2)
        still = changed_box(S["clean"], shot("RD2-1b-after-enter"))
        if still and size(still)[0] >= 200 and kwallet_prompt():
            prompt += "; a second field"
            type_password()
            ps("key", "enter")
        time.sleep(4)
    a2 = shot("RD2-2-desktop")
    box2 = changed_box(S["clean"], a2)
    bar = changed_box(S["clean"], a2, y_min=0, region=TRAY, y_max=H)
    lap_bar = lapis(a2, TRAY)
    _, ln = lines_since(k0)
    ready = has(ln, " READY ")
    shown = has(ln, " SHOWN ")
    S["k"] = vm("logs")["size"]
    no_window = box2 is None or size(box2)[0] < 100
    kw = ""
    if DESK == "kde-wayland":   # P108's run 1: IBus's notice under Wayland is no window of ours; KWin's own list says (111.2)
        ws = vm("kwins").get("windows")
        ours = [w["rect"] for w in (ws or []) if w["normal"] and w["cls"] == "org.deepnile.DeepNile"]
        no_window = ws is not None and not ours
        kw = f"; KWin's list: {'no answer' if ws is None else str(len(ours)) + ' normal windows of ours ' + str(ours)}"
    ok = bool(bg) and bool(ready) and not shown and no_window and (bar is not None or lap_bar >= 10)
    menu = "not looked at (no icon)"
    if lap_bar >= 10:   # beyond the lines (106.6), recorded: a click on the icon shows the panel's menu; Escape closes it
        cx, cy = icon_at(a2) or (0, 0)
        ps("click", cx, cy, MENU_BUTTON)
        time.sleep(1.5)
        m = shot("RD2-3-menu")
        mbox = changed_box(a2, m)
        ps("key", "esc")
        time.sleep(1)
        gone = changed_box(a2, shot("RD2-4-menu-closed"))
        menu = f"the click at ({cx}, {cy}): a box {mbox} {size(mbox)}; after Escape {gone}"
        S["k"] = vm("logs")["size"]
    report("RD2", ok, f"the session {sess[0]} ({' '.join(sess[1][:2])}); dn-shell --background running {bool(bg)} ({t_bg:.0f} s after the session was seen); "
           f"READY: {ready[-1][-60:] if ready else 'no'}; SHOWN: {len(shown)}; the prompt at sign-in: {prompt}; "
           f"after it, a window of ours: {box2} {size(box2)}{kw}; the panel's right: changed {bar}, our colour {lap_bar} pixels; the menu (recorded): {menu}")


def rd3():
    k0 = vm("logs")["size"]
    ps("key", "super")
    time.sleep(1.5)
    ps("text", "deepnile")
    time.sleep(2.5)
    ps("key", "enter")
    time.sleep(4)
    a = shot("RD3-1-opened")
    box = changed_box(S["clean"], a)
    _, ln = lines_since(k0)
    sec = has(ln, "a second start brought the first window forward")
    op = has(ln, " OPENED ")
    ms = None
    if op:
        try:
            ms = int(op[-1].split(" OPENED ", 1)[1].split(" ms", 1)[0])
        except ValueError:
            ms = None
    S["box"] = box
    S["k"] = vm("logs")["size"]
    ok = bool(sec) and ms is not None and ms < 1000 and box is not None and size(box)[0] >= 400
    report("RD3", ok, f"the second start: {sec[-1][-60:] if sec else 'no line'}; OPENED: {op[-1].split(' OPENED ', 1)[1][:50] if op else 'no'}; "
           f"the window's box {box} {size(box)}")


MIN_W, MIN_H = 760, 540   # the frame's least size (dn_shell.cpp's gtk_widget_set_size_request)


def frame_rect():
    """our window's frame as the person sees it: from X on Plasma's X11 (xframe), from KWin's own list under Wayland
    (kframe, program-spec 111.2)"""
    return vm("kframe" if DESK == "kde-wayland" else "xframe").get("rect")


def rd4_x11():
    """RD4 on Plasma's X11 (P103g's run 2) and, by the same rule, under Wayland (111.2, the frame from kframe): the
    window's frame read from X (desk_vm's xframe: its X geometry less GTK's
    shadow, _GTK_FRAME_EXTENTS), since on the light wallpaper the picture's box is the window's edge to a block and
    its corner fell off the screen after the move (the window fills the height above the panel). The move goes toward
    the side with room; the resize takes the first corner whose grip (4 px out from the frame's corner, in GTK's
    shadow) is on the free screen and has room outward for (120, 80); with none, inward, and only when the window is
    larger than the frame's least size (760 by 540, dn_shell's size request) by that much (P103h's step 4: an inward
    drag on a window at its least size cannot resize it, and the case failed so)"""
    r0 = frame_rect()
    if not r0:
        report("RD4", False, f"no frame of ours ({'kframe' if DESK == 'kde-wayland' else 'xframe'})")
        return
    x0, y0, x1, y1 = r0
    hx, hy = max(8, x0) + (min(W, x1) - max(8, x0)) * 3 // 10, y0 + 14
    dx, dy = (120 if x1 + 120 <= W else -120), 50
    ps("drag", hx, hy, hx + dx, hy + dy, 16)
    time.sleep(1.5)
    shot("RD4-1-moved")
    r1 = frame_rect() or r0
    moved = abs((r1[0] - x0) - dx) <= 20 and abs((r1[1] - y0) - dy) <= 20
    free = (0, TOP, W, H - BOT)
    inside = lambda x, y: free[0] <= x < free[2] and free[1] <= y < free[3]
    pick = None
    corners = (("bottom-right", r1[2], r1[3], 1, 1), ("top-right", r1[2], r1[1], 1, -1),
               ("bottom-left", r1[0], r1[3], -1, 1), ("top-left", r1[0], r1[1], -1, -1))
    room_in = (r1[2] - r1[0]) - 120 >= MIN_W and (r1[3] - r1[1]) - 80 >= MIN_H
    for k in (1, -1):                                   # outward first; inward only on a window above its least size
        if k < 0 and not room_in:
            break
        for name, cx, cy, sx, sy in corners:
            gx, gy = cx + 4 * sx, cy + 4 * sy
            if inside(gx, gy) and inside(gx + 120 * sx * k, gy + 80 * sy * k):
                pick = (name, gx, gy, gx + 120 * sx * k, gy + 80 * sy * k, 120 * k, 80 * k)
                break
        if pick:
            break
    if not pick:
        report("RD4", False, f"moved {moved} ({r0} to {r1}); no corner of the frame on the free screen with room to resize")
        return
    name, gx, gy, tx, ty, ew, eh = pick
    ps("drag", gx, gy, tx, ty, 16)
    time.sleep(1.5)
    a2 = shot("RD4-2-resized")
    r2 = frame_rect() or r1
    grew = abs(((r2[2] - r2[0]) - (r1[2] - r1[0])) - ew) <= 20 and abs(((r2[3] - r2[1]) - (r1[3] - r1[1])) - eh) <= 20
    mx, my = max(8, r2[0]) + (min(W, r2[2]) - max(8, r2[0])) * 3 // 10, r2[1] + 14
    ps("click", mx, my, "right")
    time.sleep(1.2)
    a3 = shot("RD4-3-menu")
    area = (max(0, mx - 40), max(TOP, my - 40), min(W, mx + 400), min(H - BOT, my + 500))
    menu = changed_union(a2, a3, area)
    ps("key", "esc")
    time.sleep(1)
    # read where the menu was, not the whole area (P108's run 2: IBus's notice left the screen between the pictures,
    # inside the area's corner, and was taken for a menu still open)
    closed = changed_union(a2, shot("RD4-4-menu-closed"), menu or area)
    has_menu = menu is not None and size(menu)[0] >= 120 and size(menu)[1] >= 100
    S["box"] = tuple(max(0, v) for v in r2)
    ok = moved and grew and has_menu and (closed is None or size(closed)[0] < 60)
    report("RD4", ok, f"{'KWin' if DESK == 'kde-wayland' else 'X'}'s frame {r0}; the drag of its header ({hx},{hy}) by ({dx},{dy}): to {r1}: moved {moved}; its {name} corner's grip "
           f"({gx},{gy}) to ({tx},{ty}), {'out' if ew > 0 else 'in'}: {r1} to {r2}: the size by ({ew:+d},{eh:+d}) {grew}; the right click: "
           f"a new box {menu} {size(menu)}; after Esc: {closed}")


def rd4():
    if KDE:
        return rd4_x11()
    box = S.get("box")
    if not box:
        report("RD4", False, "no window from RD3")
        return
    x0, y0, x1, y1 = box
    hx, hy = x0 + (x1 - x0) * 3 // 10, y0 + 14
    dx, dy = (-120 if x0 > 200 else 120), 50
    ps("drag", hx, hy, hx + dx, hy + dy, 16)
    time.sleep(1.5)
    a1 = shot("RD4-1-moved")
    b1 = changed_box(S["clean"], a1)
    moved = b1 is not None and abs((b1[0] - x0) - dx) <= 20 and abs((b1[1] - y0) - dy) <= 20
    cx, cy = (b1[2] - 3, b1[3] - 3) if b1 else (0, 0)
    ps("drag", cx, cy, cx + 120, cy + 80, 16)
    time.sleep(1.5)
    a2 = shot("RD4-2-resized")
    b2 = changed_box(S["clean"], a2)
    grew = b1 is not None and b2 is not None and abs((size(b2)[0] - size(b1)[0]) - 120) <= 20 and abs((size(b2)[1] - size(b1)[1]) - 80) <= 20
    mx, my = (b2[0] + (b2[2] - b2[0]) * 3 // 10, b2[1] + 14) if b2 else (hx, hy)
    ps("click", mx, my, "right")
    time.sleep(1.2)
    a3 = shot("RD4-3-menu")
    menu = changed_union(a2, a3, (max(0, mx - 40), max(TOP, my - 40), min(W, mx + 400), min(H - BOT, my + 500)))
    ps("key", "esc")
    time.sleep(1)
    a4 = shot("RD4-4-menu-closed")
    closed = changed_union(a2, a4, (max(0, mx - 40), max(TOP, my - 40), min(W, mx + 400), min(H - BOT, my + 500)))
    has_menu = menu is not None and size(menu)[0] >= 120 and size(menu)[1] >= 100
    S["box"] = b2
    ok = moved and grew and has_menu and (closed is None or size(closed)[0] < 60)
    report("RD4", ok, f"the drag of its header ({hx},{hy}) by ({dx},{dy}): {box} to {b1}: moved {moved}; its corner by (+120,+80): {size(b1)} to {size(b2)}: "
           f"grew {grew}; the right click: a new box {menu} {size(menu)}; after Esc: {closed}")


def rd5():
    stopped = vm("stop")
    m = vm("mirror-start", timeout=200)
    if "url" not in m:
        report("RD5", False, f"no mirror: {m}")
        return
    ea = f"--test --time-scale 0.01 --update-mirror {m['url']} --update-root {m['root']}"
    k0 = vm("logs")["size"]
    # as the start at sign-in starts it (IL13's bg_frame): in the background, so the frame starts the engine with the
    # test mirror's arguments; then the window from the app grid, as a person opens it. A frame started by hand never
    # starts the engine (the owner's "Start it": P103e's run 4, its first RD5 found its window saying so)
    vm("launch", "--background", "--test", "--update-calm-s", "10", "--engine-args", ea)
    ready = []
    t0 = time.time()
    while time.time() - t0 < 40 and not ready:
        _, ln = lines_since(k0)
        ready = has(ln, " READY ")
        time.sleep(1)
    open_from_grid()
    _, ln = lines_since(k0)
    shown = has(ln, " OPENED ")
    a1 = shot("RD5-1-window")
    box = changed_box(S["clean"], a1)
    if box:
        ps("click", box[0] + (box[2] - box[0]) * 3 // 10, box[1] + 14)   # into its bar: the active window
    first = vm("first", timeout=120)
    chk = vm("update", "update.check", timeout=120)
    t1 = time.time()
    early = []
    while time.time() - t1 < 30:
        _, ln = lines_since(k0)
        early = has(ln, "update.apply asked")
        if early:
            break
        time.sleep(2)
    st = vm("update", "update.get")
    a2 = shot("RD5-2-active-30s")
    # away: a click on the desktop, outside the window
    px, py = (W - 60, H - 200) if not box or box[2] < W - 120 else (100 + 70, H - 60)
    ps("click", px, py)
    t2 = time.time()
    asked = []
    while time.time() - t2 < 15 and not asked:
        _, ln = lines_since(k0)
        asked = has(ln, "update.apply asked (a calm moment)")
        time.sleep(0.5)
    t_asked = time.time() - t2
    run = None
    t3 = time.time()
    while time.time() - t3 < 180:
        run = vm("runner")
        if run and run.get("code") is not None and run.get("to") == "0.1.1":
            break
        time.sleep(2)
    time.sleep(6)
    rel = ssh("cat ~/.local/opt/deepnile/release.txt").stdout.decode().strip()
    bg = [p for p in vm("procs") if p["exe"] == "dn-shell" and "--background" in p["args"]]
    a3 = shot("RD5-3-after")
    box3 = changed_box(S["clean"], a3)
    vm("mirror-stop")
    S["k"] = vm("logs")["size"]
    ok = (st.get("state") == "STAGED" and not early and bool(asked) and t_asked <= 15 and bool(run) and run.get("code") == 0 and rel == "0.1.1"
          and bool(bg) and (box3 is None or size(box3)[0] < 100))
    report("RD5", ok, f"stopped first {stopped}; the frame in the background READY {bool(ready)}, OPENED from the grid {bool(shown)}, its box {box}; first run {first}; update.check {chk.get('state') if isinstance(chk, dict) else chk}; "
           f"in 30 s with our window active: update.get {st.get('state')}, asked {len(early)}; after the click on the desktop: asked in {t_asked:.1f} s ({bool(asked)}); "
           f"runner.json {run}; release.txt {rel}; --background running {bool(bg)}; a window of ours after: {box3} {size(box3)}")


def rd6():
    kf = vm("keyform")
    ids = list(kf["ids"].values())
    before = vm("keyring", *ids) if ids else {}
    rm = vm("remove", timeout=240)
    after = vm("keyring", *ids) if ids else {}
    a = grid_search("RD6-1-grid")
    lap = lapis_dense(a, AREA)   # an icon of ours, not the edges of words (P108's run 3)
    if ids:
        cleared = all(v.replace(" ", "") in ("(@ao[],@ao[])", "([],[])") for v in after.values())
        keys = f"the keyring's items of {len(ids)} ids before {list(before.values())[:2]}, after {list(after.values())[:2]}: cleared {cleared}"
    else:   # 107.3: no Secret Service on the desktop (Plasma signed in by itself): the key in the file form, gone with the data folder
        cleared = kf["device"] == "plain" and bool(rm.get("folder_gone")) and not rm.get("data_left")
        keys = f"no keyring item (the device key's form {kf['device']}): gone with the data folder {cleared}"
    ok = not rm.get("err") and rm.get("info") is True and rm.get("left") == [] and not rm.get("data_left") and rm.get("folder_gone") and cleared and lap < 10
    report("RD6", ok, f"the removal: installed {rm.get('info')}, listed {rm.get('listed')}, left {rm.get('left')}, the data folder left {rm.get('data_left')}, "
           f"its folder gone {rm.get('folder_gone')}{', ' + rm['err'] if rm.get('err') else ''}; {keys}; the app grid: {lap} pixels of our colour")


def icon_at(a):
    """our icon's centre in the panel's right part (GNOME's top bar, Plasma's tray), or None (fewer than 10 pixels of
    our colour there)"""
    x0, y0, x1, y1 = TRAY
    r, g_, b_ = a[y0:y1, x0:x1, 0], a[y0:y1, x0:x1, 1], a[y0:y1, x0:x1, 2]
    ys, xs = np.nonzero((r >= 16) & (r <= 64) & (g_ >= 48) & (g_ <= 96) & (b_ >= 160) & (b_ <= 208))
    return (x0 + int(xs.mean()), y0 + int(ys.mean())) if len(xs) >= 10 else None


def menu_rows(a, box):
    """the rows of words in a light menu, top to bottom: (y, x) at each band of dark pixels' centre (a separator is
    light, never a band)"""
    if not box:
        return []
    x0, y0, x1, y1 = box[0] + 10, box[1] + 10, box[2] - 10, box[3] - 10   # inside its edge (the desktop shows at a union's edge)
    if x1 - x0 < 20 or y1 - y0 < 20:
        return []
    mc = a[y0:y1, x0:x1].max(axis=2)
    ground = np.median(mc)
    dark = mc < ground - 90                       # words: far darker than the menu's own ground
    # only lines whose own ground is the menu's: a union box may take in the panel under the menu (P103g's run 2:
    # Plasma's menu over its dark panel), and those lines are no words. A line of words has one dark pixel or more
    # (Plasma's thin Arabic words: 1 to 3 in some lines), a row of words five lines or more
    mine = np.median(mc, axis=1) > ground - 60
    rows = list((dark.sum(axis=1) >= 1) & mine) + [False]
    out, s = [], None
    for i, v in enumerate(rows):
        if v and s is None:
            s = i
        elif not v and s is not None:
            if i - s >= 5:
                cols = np.nonzero(dark[s:i].any(axis=0))[0]
                out.append((y0 + (s + i) // 2, x0 + int(cols.mean())))
            s = None
    return out


def icon_menu(base, name):
    """a click on our icon (a right one on Plasma, whose left click is our flyout); the panel's menu found against
    BASE; its rows. (None, []) when there is no icon"""
    ic = icon_at(base)
    if not ic:
        return None, None, []
    ps("click", ic[0], ic[1], MENU_BUTTON)
    time.sleep(1.5)
    a = shot(name)
    # down to 6 px into Plasma's panel (its menu covers the panel's top edge: P103g's run 2), never the panel's clock
    # (P108's run 2: its minute turned between the two pictures and the box took in the desktop beside the menu)
    box = changed_union(base, a, MENU_AREA, y_max=min(H, H - BOT + 6) if BOT else H)
    return ic, box, menu_rows(a, box)


def rd7():
    """106.6 on the real desktop: the icon's menu item by item, with the frame in the background as sign-in starts it.
    Sharing... opens our flyout (Escape, or a click on the desktop, closes it); Open DeepNile shows the window; Quit
    DeepNile ends the frame and the engine, and the icon goes"""
    k0 = vm("logs")["size"]
    out, ok = [], True
    a0 = shot("RD7-0-start")
    ic, box, rows = icon_menu(a0, "RD7-1-menu")
    if len(rows) != 3:
        report("RD7", False, f"the icon {ic}; the menu {box} {size(box)} with {len(rows)} rows of words (3 wanted)")
        ps("key", "esc")
        return
    ps("click", rows[1][1], rows[1][0])            # Sharing...
    time.sleep(2)
    a2 = shot("RD7-2-sharing")
    fly = changed_box(a0, a2)
    ps("key", "esc")
    time.sleep(1.2)
    a3 = shot("RD7-3-escape")
    still = changed_box(a0, a3)
    how = "Escape"
    if still and size(still)[0] >= 100:
        ps("click", W - 60, H - 200)               # the desktop, away from everything
        time.sleep(1.2)
        still = changed_box(a0, shot("RD7-3b-desktop-click"))
        how = "a click on the desktop"
    _, ln = lines_since(k0)
    s_log = bool(has(ln, "TRAY the menu's Sharing"))
    a_ok = s_log and fly is not None and size(fly)[0] >= 200 and size(fly)[1] >= 150 and (still is None or size(still)[0] < 100)
    ok &= a_ok
    out.append(f"the icon at {ic}, the menu {box} {size(box)}, its rows {[r[0] for r in rows]}; Sharing: logged {s_log}, our flyout {fly} {size(fly)}, "
               f"closed by {how}: left {still}")
    a3 = shot("RD7-4-before-open")
    ic, box, rows = icon_menu(a3, "RD7-4-menu")
    o_ok = False
    if len(rows) == 3:
        ps("click", rows[0][1], rows[0][0])        # Open DeepNile
        time.sleep(3)
        a5 = shot("RD7-5-open")
        win = changed_box(a0, a5)
        _, ln = lines_since(k0)
        o_log = bool(has(ln, "TRAY the menu's Open DeepNile"))
        mapped = has(ln, " SHOWN ") + has(ln, " OPENED ")
        o_ok = o_log and bool(mapped) and win is not None and size(win)[0] >= 400
        out.append(f"Open DeepNile: logged {o_log}, {[x.split('Z ', 1)[-1][:40] for x in mapped][-1:]}, the window {win} {size(win)}")
    else:
        a5 = a3
        out.append(f"Open DeepNile: the menu {box} had {len(rows)} rows")
    ok &= o_ok
    ic, box, rows = icon_menu(a5, "RD7-6-menu")
    q_ok = False
    if len(rows) == 3:
        ps("click", rows[2][1], rows[2][0])        # Quit DeepNile
        left = None
        for _ in range(15):
            time.sleep(1)
            left = [p["exe"] for p in vm("procs")]
            if not left:
                break
        time.sleep(1)
        a7 = shot("RD7-7-quit")
        bar = lapis(a7, TRAY)
        _, ln = lines_since(k0)
        q_tray, q_quit = bool(has(ln, "TRAY the menu's Quit DeepNile")), bool(has(ln, "QUIT DeepNile quit by its owner"))
        win = changed_box(a0, a7)
        q_ok = q_tray and q_quit and not left and bar < 10 and (win is None or size(win)[0] < 100)
        out.append(f"Quit DeepNile: logged {q_tray}, QUIT {q_quit}, ours running after {left}, our colour in the bar {bar}, a window {win}")
    else:
        out.append(f"Quit DeepNile: the menu {box} had {len(rows)} rows")
    ok &= q_ok
    S["k"] = vm("logs")["size"]
    report("RD7", ok, "; ".join(out))


def why_now():
    """the engine's offer.why through the lab's channel on the machine (desk_vm's update verb: any op without arguments)"""
    r = vm("update", "offer.why", timeout=90)
    return r if isinstance(r, dict) else {}


def tm1():
    """122.6 on the real desktop: the pause line in GNOME's menu of our icon. The system's frame started in the background
    as sign-in starts it, the first run walked by the lab's channel (the frame's own watch is then set within 30 s, 122.1):
    the menu has four rows, its third the pause; clicked: the engine says OWNER and the frame's line says share again;
    the menu again, its third row clicked: not OWNER. Both menus' pictures kept"""
    k0 = vm("logs")["size"]
    out, ok = [], True
    vm("launch-sys", "--background")
    first = vm("first", timeout=120)
    said, t0 = [], time.time()
    while time.time() - t0 < 45 and not said:
        _, ln = lines_since(k0)
        said = has(ln, "SHARE the menu says: pause for an hour")
        time.sleep(1)
    time.sleep(1)
    a0 = shot("TM1-0-start")
    ic, box, rows = icon_menu(a0, "TM1-1-menu-pause")
    out.append(f"the first run {first}; the frame's line said pause {bool(said)}; the icon {ic}, the menu {box} {size(box)}, {len(rows)} rows")
    if len(rows) != 4:
        ps("key", "esc")
        vm("stop")
        S["k"] = vm("logs")["size"]
        report("TM1", False, "; ".join(out) + " (4 wanted)")
        return
    ps("click", rows[2][1], rows[2][0])            # Pause sharing for an hour
    why, t1 = {}, time.time()
    while time.time() - t1 < 20 and why.get("reason") != "OWNER":
        time.sleep(1)
        why = why_now()
    again, t2 = [], time.time()
    while time.time() - t2 < 10 and not again:
        _, ln = lines_since(k0)
        again = has(ln, "SHARE the menu says: share again")
        time.sleep(1)
    _, ln = lines_since(k0)
    p_log = bool(has(ln, "TRAY the menu's Pause sharing for an hour"))
    a_ok = p_log and why.get("reason") == "OWNER" and bool(why.get("until")) and bool(again)
    ok &= a_ok
    out.append(f"the third row clicked: logged {p_log}, the engine's reason {why.get('reason')}, until {why.get('until')}; the line says share again {bool(again)}")
    time.sleep(1)
    a2 = shot("TM1-2-paused")
    ic2, box2, rows2 = icon_menu(a2, "TM1-3-menu-again")
    b_ok = False
    if len(rows2) == 4:
        ps("click", rows2[2][1], rows2[2][0])      # Share again
        why2, t3 = {"reason": "OWNER"}, time.time()
        while time.time() - t3 < 20 and why2.get("reason") == "OWNER":
            time.sleep(1)
            why2 = why_now()
        _, ln = lines_since(k0)
        s_log = bool(has(ln, "TRAY the menu's Share again"))
        back = bool(has(ln, "SHARE the menu says: pause for an hour")) and len(has(ln, "SHARE the menu says: pause for an hour")) >= 2
        b_ok = s_log and why2.get("reason") != "OWNER" and back
        out.append(f"the menu again: {len(rows2)} rows; its third clicked: logged {s_log}, the engine's reason {why2.get('reason')}, the line says pause again {back}")
    else:
        ps("key", "esc")
        out.append(f"the menu again: {box2} {size(box2)} with {len(rows2)} rows")
    ok &= b_ok
    time.sleep(1)
    shot("TM1-4-end")
    vm("stop")
    S["k"] = vm("logs")["size"]
    report("TM1", ok, "; ".join(out))


# ---------------------------------------------------------------- program-spec 105.8: WebKit's sandbox on Ubuntu (P103d)
DEB = "deepnile_0.1.0_amd64.deb"
DEB11 = "deepnile_0.1.1_amd64.deb"   # 126's PK1: the same stage as 0.1.1, the lab's, never published
OTHERDEB = "dn-lab-other_1.0_all.deb"   # 127.6's PK2: the lab's package with no DeepNile in it
OTHERDEB11 = "dn-lab-other_1.1_all.deb"   # 128.10's PK3: its update, beside the lab's 0.1.1 in a file source
LAB_SRC = "/etc/apt/sources.list.d/p129-lab.sources"   # PK3's file source on the machine (the lab's, removed after)
ASIDE = "/var/tmp/p129/deepnile.sources.aside"   # PK3: the package's archive source set aside (P129d; put back)
LAB_SYSCTL = "/etc/sysctl.d/60-p103c-lab.conf"   # the lab's step for RD1-RD6 (105.8), kept across RD2's restart


def restriction():
    return ssh("sysctl -n kernel.apparmor_restrict_unprivileged_userns").stdout.decode().strip()


def profile_line():
    """the kernel's line for our profile ("deepnile (unconfined)"), or "" when it is not loaded"""
    return ssh("sudo -n grep '^deepnile ' /sys/kernel/security/apparmor/profiles").stdout.decode().strip()


def message_answered(name):
    """the message in the picture (a new box against the clean desktop), answered as a person closes it: a click on
    its words (so it has the keyboard), then Esc (its cancel button, Close)"""
    a = shot(name)
    box = changed_box(S["clean"], a)
    if box:
        ps("click", (box[0] + box[2]) // 2, box[1] + 40)
        time.sleep(0.5)
    ps("key", "esc")
    return box


def setup_refused(name, title):
    """the per-user setup started as a person starts it; its message's picture; closed; its end"""
    vm("install-bg", "0.1.0")
    time.sleep(7)
    box = message_answered(f"{name}-1-message")
    end = vm("install-end", "0.1.0", 40)
    time.sleep(1)
    after = changed_box(S["clean"], shot(f"{name}-2-after"))
    bad = vm("check", "0.1.0")["bad"]
    ok = (end["code"] == 5 and box is not None and size(box)[0] >= 300 and size(box)[1] >= 120 and bad == "no program folder" and not end["left"]
          and (after is None or size(after)[0] < 100))
    return ok, (f"{title}: the box {box} {size(box)}; the file's exit {end['code']}; 90.3's files: {bad}; setup folders left {end['left'] or 'none'}; "
                f"a window after the answer: {after}")


def open_from_grid(tag=None):
    # COSMIC's launcher learns of an entry apt has just installed a moment later: typed at once, its first answer was
    # Settings' "Default applications" and Enter opened that (P112's RS2 on Pop!_OS 26.04, 5 Dec): wait there first,
    # and keep a picture of the answers before Enter so a wrong first answer is seen, not guessed. Plasma's Kickoff reads
    # its entries from KSycoca, which KDE builds again a moment after a new entry: the same wait there (P121, named
    # before its RS cases ran: GNOME's search was found late in P118's fourth start)
    if DESK == "cosmic" or KDE:
        time.sleep(5)
    ps("key", "super")
    time.sleep(1.5)
    ps("text", "deepnile")
    time.sleep(2.5)
    if tag:
        shot(f"{tag}-0-search")
    ps("key", "enter")
    time.sleep(6)


def rs1():
    """the per-user setup on Ubuntu 24.04 as it comes: the message A, exit 5, nothing installed, no setup folder left"""
    r = restriction()
    ok, text = setup_refused("RS1", "the message A")
    report("RS1", ok and r == "1", f"the restriction {r}; {text}")


def rs2():
    """the .deb installed: its profile loaded; the program from the app grid opens its window under the profile"""
    # apt's lock waited for (the system's own updates after a start: P118's second start)
    r = ssh(f"sudo -n apt-get -o DPkg::Lock::Timeout=600 install -y {HOMEDIR}/p103c/{DEB}", timeout=900)
    said = (r.stdout + r.stderr).decode("utf-8", "replace")
    prof = profile_line()
    k0 = vm("logs")["size"]
    open_from_grid("RS2")
    a = shot("RS2-1-opened")
    box = changed_box(S["clean"], a)
    _, ln = lines_since(k0)
    shown = has(ln, " SHOWN ")
    frames = [p for p in vm("procs") if p["exe"] == "dn-shell"]
    sysf = [p for p in frames if p["where"] == "system" and p["label"] == "deepnile (unconfined)"]
    S["k"] = vm("logs")["size"]
    vm("stop")
    ok = r.returncode == 0 and prof == "deepnile (unconfined)" and bool(shown) and len(frames) == 1 and len(sysf) == 1 and box is not None and size(box)[0] >= 400
    report("RS2", ok, f"apt-get install's exit {r.returncode}{'' if r.returncode == 0 else ': ' + said[-300:]}; the kernel's profile line {prof!r}; "
           f"SHOWN {shown[-1][-40:] if shown else 'no'}; the frames {[(p['where'], p['label']) for p in frames]}; the window's box {box} {size(box)}")


def rs3():
    """with the .deb there, the per-user setup: the message A' (DeepNile is installed for every user)"""
    ok, text = setup_refused("RS3", "the message A'")
    report("RS3", ok, text)


def rs4():
    """the rare state: a per-user install made while the restriction was off, then the restriction on again; the user's
    own entry from the app grid opens the system's program (HANDOVER both ways, the second the restriction's: the
    user's dn-shell is never started by the system's frame, 105.3 as amended after this case's first run), one window"""
    ssh("sudo -n sysctl -w kernel.apparmor_restrict_unprivileged_userns=0")
    inst = vm("install", "0.1.0", timeout=240)
    bad = vm("check", "0.1.0")["bad"]
    vm("stop")
    ssh("sudo -n sysctl -w kernel.apparmor_restrict_unprivileged_userns=1")
    r = restriction()
    k0 = vm("logs")["size"]
    open_from_grid()
    a = shot("RS4-1-opened")
    box = changed_box(S["clean"], a)
    _, ln = lines_since(k0)
    to_sys = has(ln, "HANDOVER this user's own install cannot start WebKit's sandbox here; the system's program opens (105)")
    no_back = has(ln, "HANDOVER no hand-over: AppArmor's restriction on user namespaces is on, so this user's own install is not started (105.3)")
    wrong = has(ln, "HANDOVER no hand-over: this user's own install cannot start") + has(ln, "HANDOVER this user's own install opens instead")
    shown = has(ln, " SHOWN ")
    frames = [p for p in vm("procs") if p["exe"] == "dn-shell"]
    S["k"] = vm("logs")["size"]
    tidy = vm("tidy")
    ok = (inst.get("code") == 0 and not bad and r == "1" and len(to_sys) == 1 and len(no_back) == 1 and not wrong and len(shown) == 1
          and [(p["where"], p["label"]) for p in frames] == [("system", "deepnile (unconfined)")] and box is not None and size(box)[0] >= 400)
    report("RS4", ok, f"the per-user install with the restriction off: exit {inst.get('code')}, 90.3's files {bad or 'as written'}; the restriction again {r}; "
           f"HANDOVER to the system's {len(to_sys)}, no hand-over back (the restriction's) {len(no_back)}, other hand-over lines {len(wrong)}, SHOWN {len(shown)}; "
           f"the frames {[(p['where'], p['label']) for p in frames]}, launched from {[p.get('entry') for p in frames]}; "
           f"the HANDOVER lines {[x.split(' HANDOVER ', 1)[-1][:90] for x in has(ln, ' HANDOVER ')]}; "
           f"the window's box {box} {size(box)}; tidied after {tidy}")


def rs5():
    """the .deb purged: its profile unloaded and its file gone, /opt/deepnile gone"""
    r = ssh("sudo -n apt-get purge -y deepnile", timeout=600)
    prof = profile_line()
    left = ssh("ls -d /etc/apparmor.d/deepnile /opt/deepnile /etc/apt/sources.list.d/deepnile.sources 2>/dev/null").stdout.decode().split()
    tidy = vm("tidy")   # the system's frame wrote this user's start at sign-in entry at its first run (99.7)
    ok = r.returncode == 0 and prof == "" and not left
    report("RS5", ok, f"apt-get purge's exit {r.returncode}; the kernel's profile line {prof!r}; left {left or 'nothing'}; tidied after {tidy}")


def pk1():
    """126.2 on Ubuntu 24.04: PackageKit's own client (pkcon, with sudo: polkit asks nothing, the lab's shortcut) and its
    apt backend. install-local of the lab's 0.1.0 .deb: installed, its profile, its frame; install-local of the lab's
    0.1.1 (an update as App Center's): DeepNile's check inside the backend refuses it, 0.1.0 and its files kept; pkcon
    remove: nothing left (SY-I3)"""
    have = ssh("command -v pkcon >/dev/null && echo yes || echo no").stdout.decode().strip()
    if have != "yes":   # the lab's step (126): Ubuntu's archive, the standing yes for downloads
        r = ssh("sudo -n apt-get -o DPkg::Lock::Timeout=600 install -y packagekit-tools 2>&1 | tail -1", timeout=900)
        say(f"the lab's step: packagekit-tools installed: {r.stdout.decode('utf-8', 'replace').strip()[-160:]}")
    before = ssh("dpkg -s deepnile >/dev/null 2>&1 && echo installed || echo none").stdout.decode().strip()
    r1 = ssh(f"sudo -n pkcon -y --noninteractive install-local {HOMEDIR}/p103c/{DEB} 2>&1 | tail -4; exit ${{PIPESTATUS[0]}}", timeout=900)
    o1 = r1.stdout.decode("utf-8", "replace")
    if r1.returncode != 0 and "untrusted" in o1.lower():   # 126.1: Ubuntu's own words for a local .deb
        r1 = ssh(f"sudo -n pkcon -y --noninteractive --allow-untrusted install-local {HOMEDIR}/p103c/{DEB} 2>&1 | tail -4; exit ${{PIPESTATUS[0]}}", timeout=900)
        o1 = "(--allow-untrusted) " + r1.stdout.decode("utf-8", "replace")
    v1 = ssh("dpkg-query -W -f='${Version}' deepnile 2>/dev/null").stdout.decode().strip()
    prof = profile_line()
    fv = ssh("/opt/deepnile/dn-shell --version").stdout.decode().strip()
    sums = ssh("md5sum /opt/deepnile/dn-shell /opt/deepnile/dn-engine 2>/dev/null").stdout.decode()
    r2 = ssh(f"sudo -n pkcon -y --noninteractive --allow-untrusted install-local {HOMEDIR}/p103c/{DEB11} 2>&1 | tail -8; exit ${{PIPESTATUS[0]}}", timeout=900)
    o2 = r2.stdout.decode("utf-8", "replace")
    v2 = ssh("dpkg-query -W -f='${Version}' deepnile 2>/dev/null").stdout.decode().strip()
    sums2 = ssh("md5sum /opt/deepnile/dn-shell /opt/deepnile/dn-engine 2>/dev/null").stdout.decode()
    said = "DeepNile's release keys do not vouch for this package" in o2
    r3 = ssh("sudo -n pkcon -y --noninteractive remove deepnile 2>&1 | tail -3; exit ${PIPESTATUS[0]}", timeout=900)
    gone = ssh("dpkg -s deepnile >/dev/null 2>&1 && echo still || echo none").stdout.decode().strip()
    prof3 = profile_line()
    left = ssh("ls -d /opt/deepnile /etc/apparmor.d/deepnile 2>/dev/null").stdout.decode().split()
    tidy = vm("tidy")
    ok = (before == "none" and r1.returncode == 0 and v1 == "0.1.0" and prof == "deepnile (unconfined)" and fv.startswith("dn-shell ")
          and r2.returncode != 0 and said and v2 == "0.1.0" and sums2 == sums and bool(sums)
          and r3.returncode == 0 and gone == "none" and prof3 == "" and not left)
    report("PK1", ok, f"before: {before}; pkcon install-local 0.1.0: exit {r1.returncode}, the package {v1!r}, the profile {prof!r}, the frame {fv!r}"
           + ("" if r1.returncode == 0 else f" ({' / '.join(o1.strip().splitlines()[-2:])[:240]})")
           + f"; install-local of the lab's 0.1.1: exit {r2.returncode}, the check's words {said}, the package {v2!r}, the files kept {sums2 == sums and bool(sums)}"
           + f" ({' / '.join(x.strip() for x in o2.strip().splitlines()[-3:])[:300]})"
           + f"; pkcon remove: exit {r3.returncode}, the package {gone}, the profile {prof3!r}, left {left or 'nothing'}; tidied {tidy}")


def pk_pid():
    """packagekitd's process (0: not running)"""
    return ssh("systemctl show -p MainPID --value packagekit").stdout.decode().strip()


def pk_local(f, keep=6):
    """pkcon install-local of a package the prep carried (with --allow-untrusted only when pkcon asks): (exit, its end)"""
    r = ssh(f"out=$(sudo -n pkcon -y --noninteractive install-local {HOMEDIR}/p103c/{f} 2>&1); rc=$?; "
            f"if [ $rc -ne 0 ] && printf '%s' \"$out\" | grep -qi untrusted; then "
            f"out=$(sudo -n pkcon -y --noninteractive --allow-untrusted install-local {HOMEDIR}/p103c/{f} 2>&1); rc=$?; fi; "
            f"printf '%s\\n' \"$out\" | tr '\\r' '\\n' | grep -v '^[[:space:]]*$' | tail -n {keep}; exit $rc", timeout=900)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def pkg_state(name):
    """'installed VERSION', or the status words dpkg keeps ('none' when it knows nothing)"""
    o = ssh(f"dpkg-query -W -f='${{Status}}|${{Version}}' {name} 2>/dev/null").stdout.decode().strip()
    if not o:
        return "none"
    st, _, v = o.partition("|")
    return f"installed {v}" if st == "install ok installed" else st


def apt_step(words):
    return ssh(f"sudo -n apt-get -o DPkg::Lock::Timeout=600 -y {words} > /dev/null 2>&1; echo $?", timeout=900).stdout.decode().strip()


def pk2():
    """127.6 on Ubuntu 24.04 (the packages of P126): (a) a running PackageKit started with no DeepNile; apt-get's install
    of 0.1.0 asks it to quit (postinst), and the lab's 0.1.1 through pkcon is then refused, 0.1.0 kept (fault 2 mended);
    (b) apt-get's purge asks it again, and the lab's package with no DeepNile installs through pkcon (fault 1 mended);
    (c) 0.1.0 by apt-get, then pkcon's own removal (no call from inside PackageKit: the same daemon, PQ-I2), and the lab's
    package through that daemon still installs (127.1). Whether pkcon shows the check's words is written, not judged
    (fault 3, open)"""
    have = ssh("command -v pkcon >/dev/null && echo yes || echo no").stdout.decode().strip()
    if have != "yes":   # the lab's step (126): Ubuntu's archive, the standing yes for downloads
        r = ssh("sudo -n apt-get -o DPkg::Lock::Timeout=600 install -y packagekit-tools 2>&1 | tail -1", timeout=900)
        say(f"the lab's step: packagekit-tools installed: {r.stdout.decode('utf-8', 'replace').strip()[-160:]}")
    deb, deb11, other = (f"{HOMEDIR}/p103c/{x}" for x in (DEB, DEB11, OTHERDEB))
    before = (pkg_state("deepnile"), pkg_state("dn-lab-other"))
    sums = lambda: ssh("md5sum /opt/deepnile/dn-shell /opt/deepnile/release.txt 2>/dev/null").stdout.decode()
    # (a)
    ssh("sudo -n systemctl stop packagekit; pkcon resolve deepnile > /dev/null 2>&1")
    p1 = pk_pid()
    a1 = apt_step(f"install {deb}")
    time.sleep(3)
    p2 = pk_pid()
    s0 = sums()
    ra, oa = pk_local(DEB11, 8)
    va, s1 = pkg_state("deepnile"), sums()
    words = "DeepNile's release keys do not vouch for this package" in oa
    a_ok = p1 not in ("", "0") and a1 == "0" and p2 != p1 and ra != 0 and va == "installed 0.1.0" and s1 == s0 and bool(s0)
    # (b)
    p3 = pk_pid()
    b1 = apt_step("purge deepnile")
    time.sleep(3)
    p4 = pk_pid()
    rb, ob = pk_local(OTHERDEB)
    vb = pkg_state("dn-lab-other")
    b_ok = p3 not in ("", "0") and b1 == "0" and p4 != p3 and rb == 0 and vb == "installed 1.0"
    apt_step("purge dn-lab-other")
    # (c)
    c1 = apt_step(f"install {deb}")
    time.sleep(3)
    ssh("pkcon resolve deepnile > /dev/null 2>&1")   # the daemon running, having read the new line
    p5 = pk_pid()
    r_rm = ssh("sudo -n pkcon -y --noninteractive remove deepnile > /dev/null 2>&1; echo $?", timeout=900).stdout.decode().strip()
    time.sleep(3)
    p6, vr = pk_pid(), pkg_state("deepnile")
    gone = ssh("ls /opt/deepnile/pkgcheck.sh /etc/apt/apt.conf.d/50deepnile 2>/dev/null").stdout.decode().split()
    rc, oc = pk_local(OTHERDEB)
    p7, vc = pk_pid(), pkg_state("dn-lab-other")
    c_ok = (c1 == "0" and p5 not in ("", "0") and r_rm == "0" and vr != "installed 0.1.0" and not gone and p6 == p5
            and rc == 0 and vc == "installed 1.0" and p7 == p5)
    apt_step("purge dn-lab-other deepnile")
    ssh("sudo -n systemctl stop packagekit")
    after = (pkg_state("deepnile"), pkg_state("dn-lab-other"))
    tidy = vm("tidy")
    ok = before == ("none", "none") and a_ok and b_ok and c_ok
    tail = lambda o: " / ".join(x.strip() for x in o.strip().splitlines()[-2:])[:220]
    report("PK2", ok, f"before {before}; (a) the daemon {p1}, apt-get install {a1}, then {p2 or 0}; the lab's 0.1.1 by pkcon: exit {ra}, "
           f"deepnile {va}, its files kept {s1 == s0 and bool(s0)} ({tail(oa)}); the check's words shown by pkcon {words}; "
           f"(b) the daemon {p3}, apt-get purge {b1}, then {p4 or 0}; the lab's package by pkcon: exit {rb}, {vb} ({tail(ob)}); "
           f"(c) apt-get install {c1}, the daemon {p5}; pkcon remove: {r_rm}, deepnile {vr}, its hook and script gone {not gone}, "
           f"the daemon then {p6}; the lab's package by the same daemon: exit {rc}, {vc}, the daemon {p7} ({tail(oc)}); "
           f"after {after}; tidied {tidy}")

SYS_REFUSED_11 = ("Your system was offered DeepNile 0.1.1, but DeepNile couldn't confirm it came from us, so it won't be installed. "
                  "Your other updates go on as usual.")


def pins_text(t):
    """128.2's pins file: (the versions allowed at 500, whether it ends with every version at -1)"""
    return re.findall(r"^Pin: version (\S+)\nPin-Priority: 500$", t, re.M), t.rstrip().endswith("Pin: version *\nPin-Priority: -1")


def pk3():
    """128.10 on Ubuntu 24.04 (this round's packages): PackageKit's refresh runs DeepNile's index check inside its daemon,
    and the store's update goes on. 0.1.0 and the lab's package 1.0 installed by apt-get from the prep's files; the
    check given the test mirror by the suite's words (desk_vm's mirror, whose targets name no .deb: the lab's 0.1.1 is
    not vouched for); a file source on the machine with the lab's 0.1.1 and the lab's package 1.1. pkcon refresh ends 0,
    the pins file allows 0.1.0 alone and the record says 0.1.1 refused at the index; pkcon get-updates lists the lab's
    package and not deepnile; pkcon update of the lab's package it lists ends 0 (the archive's own pending updates are
    left alone: they are not the lab's to install), the other at 1.1, deepnile at 0.1.0; the system's frame and its
    engine (--test) show it: update.get's sys_check, and the card in Settings, its picture"""
    have = ssh("command -v pkcon >/dev/null && echo yes || echo no").stdout.decode().strip()
    if have != "yes":   # the lab's step (126): Ubuntu's archive, the standing yes for downloads
        r = ssh("sudo -n apt-get -o DPkg::Lock::Timeout=600 install -y packagekit-tools 2>&1 | tail -1", timeout=900)
        say(f"the lab's step: packagekit-tools installed: {r.stdout.decode('utf-8', 'replace').strip()[-160:]}")
    deb, other = (f"{HOMEDIR}/p103c/{x}" for x in (DEB, OTHERDEB))
    before = (pkg_state("deepnile"), pkg_state("dn-lab-other"))
    ssh("sudo -n systemctl stop packagekit")
    m = vm("mirror-start")
    words = f"--test --data /nonexistent/dn-pk3 --update-mirror {m.get('url')} --update-root /etc/deepnile/sy-root.json"
    w1 = ssh(f"sudo -n install -d -m 0755 /etc/deepnile && sudo -n install -m 0644 {shlex.quote(m.get('root') or '/nonexistent')} "
             f"/etc/deepnile/sy-root.json && printf '%s\\n' {shlex.quote(words)} | sudo -n tee /etc/deepnile/pkgcheck-test > /dev/null; echo $?").stdout.decode().strip()
    a1 = apt_step(f"install {deb} {other}")
    src = ssh(f"sudo -n rm -rf /var/tmp/p129 && mkdir -p /var/tmp/p129/repo && cp {HOMEDIR}/p103c/{DEB11} {HOMEDIR}/p103c/{OTHERDEB11} /var/tmp/p129/repo/ "
              f"&& cd /var/tmp/p129/repo && for f in *.deb; do dpkg-deb -f \"$f\"; printf 'Filename: ./%s\\nSize: %s\\nSHA256: %s\\n\\n' \"$f\" "
              f"\"$(stat -c %s \"$f\")\" \"$(sha256sum \"$f\" | cut -d' ' -f1)\"; done > Packages "
              f"&& printf 'Types: deb\\nURIs: file:/var/tmp/p129/repo\\nSuites: ./\\nTrusted: yes\\n' | sudo -n tee {LAB_SRC} > /dev/null; echo $?").stdout.decode().strip()
    # the lab's step, named (P129d): the package's own source names DeepNile's archive (deepnile.net/apt), not live yet,
    # and PackageKit fails a whole refresh on one source it cannot reach (pkcon 7, "Fatal error"); set aside for the
    # case, the lab's file source standing in for the archive, and put back before the purge
    aside = ssh(f"sudo -n mv /etc/apt/sources.list.d/deepnile.sources {ASIDE}; echo $?").stdout.decode().strip()
    pins0 = pins_text(ssh("cat /etc/apt/preferences.d/deepnile 2>/dev/null").stdout.decode())
    p1 = pk_pid()
    r1o = ssh("sudo -n pkcon -y --noninteractive refresh 2>&1 | tr '\\r' '\\n' | grep -i 'error' | tail -n 2; exit ${PIPESTATUS[0]}", timeout=1200)
    r1, r1w = str(r1o.returncode), r1o.stdout.decode("utf-8", "replace").strip()[:300]   # pkcon's error words, if any (P129d)
    p2 = pk_pid()
    pins1 = pins_text(ssh("cat /etc/apt/preferences.d/deepnile 2>/dev/null").stdout.decode())
    last = dict(x.split(" ", 1) for x in ssh("cat /var/lib/deepnile/pkgcheck/last 2>/dev/null").stdout.decode().splitlines() if " " in x)
    rec = (last.get("version"), last.get("verdict"), last.get("why"), last.get("where"))
    ups = [x.strip() for x in ssh("pkcon --plain get-updates 2>/dev/null | tr '\\r' '\\n' | grep -iE 'dn-lab-other|deepnile'; true", timeout=900)
           .stdout.decode("utf-8", "replace").splitlines() if x.strip()]
    listed = any("dn-lab-other" in x and "1.1" in x for x in ups) and not any("deepnile" in x.lower() for x in ups)
    r2 = ssh("sudo -n pkcon -y --noninteractive update dn-lab-other 2>&1 | tr '\\r' '\\n' | grep -v '^[[:space:]]*$' | tail -n 4; exit ${PIPESTATUS[0]}", timeout=1200)
    after = (pkg_state("deepnile"), pkg_state("dn-lab-other"))
    # the system's frame and its engine (--test, the machine's own data folder as UC1's)
    vm("stop")
    k1, shown = sys_frame(["--test", "--engine-args", "--test"])
    page_post({"shell": "start_engine"})
    first = vm("first")
    js_wait("return location.href.indexOf('/firstrun/') >= 0 || !!(window.DNMain && DNMain.up());", 30)
    page_js("if (location.href.indexOf('/firstrun/') >= 0) location.href = '../main/index.html'; return true;")
    js_wait("return document.readyState === 'complete' && !!(window.DNMain && DNMain.up() && DNMain.state().agreed);", 60)
    js_wait("return true;", 8)
    ug = vm("update", "update.get")
    sc = ug.get("sys_check") or {}
    page_js("DNMain.go('settings'); return true;")
    card_ok = js_wait("var c = document.getElementById('set-about'); return !!c && c.innerText.indexOf('Your system was offered DeepNile 0.1.1') >= 0;", 30)
    page_js("var c = document.getElementById('set-about'); if (c) c.scrollIntoView({block: 'center'}); return true;")
    time.sleep(1.5)
    shot("PK3-card")
    card = page_js("var c = document.getElementById('set-about'); return c ? c.innerText : null;") or ""
    vm("stop")
    vm("mirror-stop")
    back = ssh(f"sudo -n mv {ASIDE} /etc/apt/sources.list.d/deepnile.sources; echo $?").stdout.decode().strip()
    ssh(f"sudo -n rm -f {LAB_SRC} /etc/deepnile/pkgcheck-test /etc/deepnile/sy-root.json; sudo -n rmdir /etc/deepnile 2>/dev/null; sudo -n rm -rf /var/tmp/p129")
    apt_step("purge deepnile dn-lab-other")
    ssh("sudo -n systemctl stop packagekit")
    end = (pkg_state("deepnile"), pkg_state("dn-lab-other"),
           ssh("ls -d /etc/apt/preferences.d/deepnile /var/lib/deepnile /etc/deepnile 2>/dev/null").stdout.decode().split())
    tidy = vm("tidy")
    ok = (before == ("none", "none") and w1 == "0" and a1 == "0" and src == "0" and aside == "0" and back == "0" and pins0 == (["0.1.0"], True)
          and r1 == "0" and pins1 == (["0.1.0"], True) and rec == ("0.1.1", "refused", "no_target", "index") and listed
          and r2.returncode == 0 and after == ("installed 0.1.0", "installed 1.1")
          and (sc.get("version"), sc.get("verdict"), sc.get("why"), sc.get("where")) == ("0.1.1", "refused", "no_target", "index")
          and ug.get("by") == "deb" and card_ok and SYS_REFUSED_11 in card and end == ("none", "none", []))
    tail = lambda o: " / ".join(x.strip() for x in o.strip().splitlines()[-2:])[:220]
    report("PK3", ok, f"before {before}; the mirror {bool(m.get('url'))}, the words {w1}; apt-get install 0.1.0 and the other 1.0: {a1}; the file source {src}; "
           f"the archive's source set aside {aside}, put back {back}; the pins after the install {pins0}; pkcon refresh: {r1} {r1w!r} (the daemon {p1 or 0}, then {p2 or 0}); "
           f"the pins {pins1}; the record {rec}; "
           f"get-updates {ups}: the other listed and not deepnile {listed}; pkcon update dn-lab-other: exit {r2.returncode} "
           f"({tail(r2.stdout.decode('utf-8', 'replace'))}); after {after}; the frame shown {shown}, the first run {first}; "
           f"update.get: by {ug.get('by')!r}, sys_check {sc}; the card's line {card_ok and SYS_REFUSED_11 in card} "
           f"({card.replace(chr(10), ' / ')[:300]}); after the purge {end}; tidied {tidy}")


def userns(on):
    """the lab's step around RD1-RD6 (105.8): the restriction off through a sysctl.d file of the lab's (kept across RD2's
    restart), or on again with the file removed"""
    if on:
        ssh(f"sudo -n rm -f {LAB_SYSCTL} && sudo -n sysctl -w kernel.apparmor_restrict_unprivileged_userns=1")
    else:
        ssh(f"echo 'kernel.apparmor_restrict_unprivileged_userns = 0' | sudo -n tee {LAB_SYSCTL} > /dev/null && "
            "sudo -n sysctl -w kernel.apparmor_restrict_unprivileged_userns=0")
    say(f"the lab's step: the restriction {'on' if on else 'off'} ({restriction()})")


SDDM_AUTO = "/etc/sddm.conf.d/60-p103g-autologin.conf"   # the lab's automatic sign-in on dn-kde (107.1)
SDDM_AWAY = "/etc/p103g-autologin.conf.away"   # put aside OUT of sddm.conf.d: SDDM reads every file there, any name
                                               # (P103g's run 2: a ".off" beside it still signed dn in by itself)


def session_bus(cmd):
    return ssh("export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus; " + cmd).stdout.decode("utf-8", "replace").strip()


def rd8():
    """107.5's RD8 (Plasma only): a person who signs in with the password at SDDM's greeter (the lab's automatic sign-in
    put aside): PAM opens KWallet, so the Secret Service is there; the per-user install; the engine's first start keeps
    the device key in KWallet ('S') with no window of KWallet's; Settings' removal clears its items. The lab's automatic
    sign-in comes back after"""
    if not KDE:
        report("RD8", False, "a case of Plasma's only (--desk kde or kde-wayland)")
        return
    ssh(f"sudo -n mv {SDDM_AUTO} {SDDM_AWAY}")
    try:
        ssh("sudo -n systemctl reboot", timeout=30)
        time.sleep(20)
        if not wait_ssh(420):
            report("RD8", False, "the machine did not answer within 420 s of the restart")
            return
        greeter, gs = False, {}
        t0 = time.time()
        while time.time() - t0 < 120 and not greeter:
            gs = vm("greeter")
            greeter = gs.get("greeter", False)
            time.sleep(2)
        time.sleep(8)
        # Plasma 6's Breeze greeter fades its form out when nothing moves (P111's run 3: the picture showed only the
        # background): the pointer moved, as a person's hand on the mouse, so the picture shows the form
        ps("move", W // 2 + 40, H // 2 + 40)
        time.sleep(1.5)
        shot("RD8-1-greeter")
        gs = vm("greeter")
        if not gs.get("greeter"):   # K-I3: no greeter, nothing typed (run 2 typed into Plasma's search: the password left the lab)
            report("RD8", False, f"no SDDM greeter on the screen within 120 s ({gs}): nothing typed")
            return
        type_password()
        ps("key", "enter")
        plasma = False
        t1 = time.time()
        while time.time() - t1 < 120 and not plasma:
            plasma = ssh("pgrep -u $(id -u) -x plasmashell").returncode == 0
            time.sleep(2)
        time.sleep(15)
        wallet = next((d for d in WALLET_DAEMONS if ssh(f"pgrep -u $(id -u) -x {d}").returncode == 0), None)
        owner = session_bus("gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus "
                            "--method org.freedesktop.DBus.NameHasOwner org.freedesktop.secrets")
        S["clean"] = shot("RD8-2-desktop")
        k0 = vm("logs")["size"]
        inst = vm("install", "0.1.0", timeout=240)
        shown = []
        t2 = time.time()
        while time.time() - t2 < 60 and not shown:
            _, ln = lines_since(k0)
            shown = has(ln, " SHOWN ")
            time.sleep(1)
        # the engine starts with the background start, as at sign-in: the setup's window starts none, as on GNOME
        # (P103g's run 3b: the case waited for a device key that nothing had made)
        vm("stop")
        vm("launch", "--background")
        kf = vm("keyform")
        t2 = time.time()
        while time.time() - t2 < 60 and not kf["device"]:
            kf = vm("keyform")
            time.sleep(1)
        time.sleep(3)
        shot("RD8-3-installed")
        _, ln = lines_since(k0)
        keys = has(ln, " KEYS ")
        ids = list(kf["ids"].values())
        items = vm("keyring", *ids) if ids else {}
        present = bool(ids) and all(v.replace(" ", "") not in ("(@ao[],@ao[])", "([],[])") for v in items.values())
        vm("stop")
        time.sleep(3)
        left = changed_box(S["clean"], shot("RD8-4-ours-stopped"))   # a window of KWallet's would stay
        vm("launch", "--test")
        time.sleep(6)
        rm = vm("remove", timeout=240)
        after = vm("keyring", *ids) if ids else {}
        gone = bool(ids) and all(v.replace(" ", "") in ("(@ao[],@ao[])", "([],[])") for v in after.values())
        S["k"] = vm("logs")["size"]
    finally:
        ssh(f"sudo -n mv {SDDM_AWAY} {SDDM_AUTO}")
    ok = (greeter and plasma and bool(wallet) and owner.startswith("(true") and inst.get("code") == 0 and bool(shown) and kf["device"] == "DNK1S"
          and present and (left is None or size(left)[0] < 100) and not rm.get("err") and rm.get("folder_gone") and gone)
    report("RD8", ok, f"SDDM's greeter {greeter}, the password and Enter: Plasma {plasma}; KWallet's daemon running: {wallet}, the Secret Service's name held {owner}; "
           f"the setup's exit {inst.get('code')}; SHOWN {bool(shown)}; the device key's form {kf['device']}, 'S' ids {len(ids)}; "
           f"KEYS lines {[x.split(' KEYS ', 1)[-1][:90] for x in keys][-3:]}; KWallet's items {list(items.values())[:2]}: there {present}; "
           f"with ours stopped, a window left {left} {size(left)}; the removal: listed {rm.get('listed')}, its folder gone {rm.get('folder_gone')}"
           f"{', ' + rm['err'] if rm.get('err') else ''}; the items after {list(after.values())[:2]}: gone {gone}; the automatic sign-in put back")



# ---------------------------------------------------------------- program-spec 112: the frame's details on X11 (P109)

APPCLS = "org.deepnile.DeepNile"
HOMEDIR = "/home/" + USER   # the lab machines' own user (104.1), or a live session's (115.1)
LISTEN = ("window.__dd = []; if (!window.__ddOn) { window.__ddOn = true; chrome.webview.addEventListener('message', "
          "function (ev) { var d = ev.data; if (d && (d.shell === 'save_as' || d.shell === 'sheet')) window.__dd.push(d); }); } "
          "return true;")


def xw():
    return vm("xwins")


def xactive(x):
    return next((w for w in (x.get("windows") or []) if w["active"]), None)


def flyouts(x):
    """viewable windows of ours 340 px wide (2 either way): the flyout (80.3), never the main window"""
    return [w for w in (x.get("windows") or []) if w["viewable"] and w["cls"] == APPCLS and abs(w["rect"][2] - w["rect"][0] - 340) <= 2]


def is_fly(a):
    return a["cls"] == APPCLS and abs(a["rect"][2] - a["rect"][0] - 340) <= 2


def key_into(key, want, why):
    """112.2: a key only into the window it is for: X's active window read first; False: nothing typed"""
    a = xactive(xw())
    if a and want(a):
        ps("key", key)
        return True
    say(f"{why}: the active window is {a and (a['cls'], a['title'], a['rect'])}: {key} not typed")
    return False


def focus_to(title, target, want, why, most=8):
    """112.3 DD3 (b) (after P109b's run 4): the dialog's button reached as a person reaches it by the keyboard: while
    the focused widget of our window TITLE (desk_vm focused, AT-SPI) is not TARGET [role, name], Shift+Tab into the
    active window it is for, at most MOST times. True: the focus is there, or AT-SPI cannot be asked (Enter as before,
    named in S["focus"]); False: never reached (nothing more typed)"""
    path = []
    for i in range(most + 1):
        f = vm("focused", title)
        if f.get("why"):
            S["focus"] = f"not asked ({f['why']}): Enter as before"
            return True
        path.append(f.get("focused"))
        if f.get("focused") == target:
            S["focus"] = f"{path} (Shift+Tab {i} times)"
            return True
        if i == most or not key_into("shift+tab", want, why):
            break
    S["focus"] = f"{path}: never on {target}"
    say(f"{why}: the focus never reached {target}: {path}")
    return False


def wait_active(want, t=10):
    t0 = time.time()
    while time.time() - t0 < t:
        a = xactive(xw())
        if a and want(a):
            return a
        time.sleep(0.5)
    return None


def page_js(body):
    return vm("hookjs", body).get("value")


def page_post(msg):
    return page_js("chrome.webview.postMessage(" + json.dumps(msg) + "); return true;")


def page_answers(t, want):
    """the frame's answers the page's listener (LISTEN) kept, waited up to T s for one that WANT takes"""
    t0 = time.time()
    while True:
        a = page_js("return window.__dd || [];") or []
        if any(want(d) for d in a) or time.time() - t0 > t:
            return a
        time.sleep(0.5)


def fly_rule(px, py, w, h, wa=None):
    """80.3 as amended by section 113: its end edge on the point, 10 px above it when the point is in the screen's lower
    half (else below), moved inside the work area WA (x0, y0, x1, y1: X's _NET_WORKAREA; the screen when None) with
    10 px to spare; (0, 0): the work area's bottom-right corner, 10 px in"""
    gap = 10
    x0, y0, x1, y1 = wa or (0, 0, W, H)
    if not px and not py:
        x, y = x1 - w - gap, y1 - h - gap
    else:
        x, y = px - w, (py - gap - h if py >= H // 2 else py + gap)
    return max(x0 + gap, min(x, x1 - w - gap)), max(y0 + gap, min(y, y1 - h - gap))


def dd1():
    """112.3 DD1: the flyout's place and focus on the real panel"""
    k0 = vm("logs")["size"]
    a0 = shot("DD1-0-start")
    ic = icon_at(a0)
    if not ic:
        report("DD1", False, "no icon of ours in the tray (the frame with --background?)")
        return
    out = []

    def open_fly(base, name):
        """Plasma: a left click on the icon (Activate); GNOME: the icon's menu and its "Sharing…" (112.3: no point)"""
        if KDE:
            ps("click", ic[0], ic[1], "left")
            return ""
        _, box, rows = icon_menu(base, name)
        if len(rows) != 3:
            ps("key", "esc")
            return f"the menu {box} with {len(rows)} rows (3 wanted): Sharing not clicked; "
        ps("click", rows[1][1], rows[1][0])
        return f"the menu {box}, Sharing… clicked at ({rows[1][1]}, {rows[1][0]}); "
    bw = vm("buswatch", "start", "90")
    how = open_fly(a0, "DD1-0b-menu")
    time.sleep(2)
    shot("DD1-1-opened")
    x1 = xw()
    fl, wa = flyouts(x1), x1.get("workarea")
    try:   # where the frame asked to place it (80.3's numbers, its hook), beside where X holds it (P109's run 1)
        hf = vm("hookdo", "fly")
        asked = (hf.get("x"), hf.get("y"))
    except RuntimeError as e:
        asked = f"no answer ({str(e)[:60]})"
    calls = [c for c in vm("buswatch", "read")["calls"] if c["member"] in ("Activate", "ContextMenu")]
    pt = calls[0]["xy"] if calls and len(calls[0]["xy"]) == 2 else None
    _, ln = lines_since(k0)
    opened = len(has(ln, "FLYOUT opened"))
    # GNOME: no point on the bus (a DBusMenu event carries none, 106.2) and the menu's Sharing logged
    a_ok = pt is not None if KDE else (pt is None and bool(has(ln, "TRAY the menu's Sharing")))
    b_ok = opened == 1 and len(fl) == 1
    c_ok = d_ok = False
    want = None
    if fl:
        r = fl[0]["rect"]
        want = fly_rule(*(pt or (0, 0)), r[2] - r[0], r[3] - r[1], wa)
        c_ok = abs(r[0] - want[0]) <= 2 and abs(r[1] - want[1]) <= 2
        d_ok = fl[0]["active"]
    out.append(f"(a) {how}the bus (watch running {bw.get('running')}): {[(c['member'], c['dest'], c['xy']) for c in calls]}; "
               f"(b) FLYOUT opened {opened}, X's flyouts {[w['rect'] for w in fl]}; (c) the work area {wa}, 80.3's place {want}, the frame asked {asked}: {c_ok}; "
               f"(d) active {d_ok}")
    ps("click", W // 2, 300)                       # (e) the desktop, away from everything
    time.sleep(1.5)
    _, ln = lines_since(k0)
    e_ok = bool(has(ln, "closed (the focus left it)")) and not flyouts(xw())
    shot("DD1-2-closed-by-desktop")
    out.append(f"(e) closed by a click on the desktop {e_ok}")
    how_f = open_fly(shot("DD1-2b-before-again"), "DD1-2c-menu")   # (f) again, Escape
    time.sleep(2)
    f_open = len(flyouts(xw())) == 1
    typed = f_open and key_into("esc", is_fly, "DD1 (f)")
    time.sleep(1.5)
    _, ln = lines_since(k0)
    f_ok = f_open and typed and bool(has(ln, "closed (Escape)")) and not flyouts(xw())
    out.append(f"(f) {how_f}open again {f_open}, Escape typed {typed}: closed (Escape) {f_ok}")
    g_ok = None
    if KDE:                                        # (g) open, the icon once more
        ps("click", ic[0], ic[1], "left")
        time.sleep(2)
        g_open = len(flyouts(xw())) == 1
        ps("click", ic[0], ic[1], "left")
        time.sleep(1.5)
        shot("DD1-3-icon-again")
        _, ln = lines_since(k0)
        g_ok = g_open and not flyouts(xw()) and len(has(ln, "FLYOUT opened")) == 3
        why = [x.split("FLYOUT closed (", 1)[1].rstrip(")") for x in has(ln, "FLYOUT closed (")][-1:]
        out.append(f"(g) open {g_open}; the icon again: closed and not opened again {g_ok} (closed by {why})")
    report("DD1", a_ok and b_ok and c_ok and d_ok and e_ok and f_ok and g_ok is not False, "; ".join(out))


def dd2():
    """112.3 DD2: the save window as the desktop gives it (80.7)"""
    k0 = vm("logs")["size"]
    old = {w["id"] for w in (xw().get("windows") or [])}   # a save window is a new one: never the desktop's own
    save_win = lambda a: (a["cls"] != APPCLS and a["id"] not in old) or (a["cls"] == APPCLS and a["title"] == "Save a copy")
    ask = {"shell": "save_as", "name": "DD2 check.txt", "title": "Save a copy"}
    page_js(LISTEN)
    page_post(ask)
    a1 = wait_active(save_win)
    shot("DD2-1-save-window")
    tops = [] if (a1 and a1["cls"] != APPCLS) else [(t["type"], t["title"]) for t in (vm("hookdo", "toplevels").get("windows") or []) if t.get("visible")]
    typed1 = a1 is not None and key_into("esc", save_win, "DD2 (b)")
    ans1 = page_answers(6, lambda d: d.get("shell") == "save_as")
    _, ln = lines_since(k0)
    b_ok = typed1 and any(d.get("shell") == "save_as" and d.get("cancelled") is True for d in ans1) and bool(has(ln, "SAVE the save window was closed"))
    page_js(LISTEN)
    page_post(ask)
    a2 = wait_active(save_win)
    shot("DD2-2-save-window")
    typed2 = a2 is not None and key_into("enter", save_win, "DD2 (c)")
    ans2 = page_answers(8, lambda d: d.get("shell") == "save_as")
    path = next((d["path"] for d in ans2 if d.get("shell") == "save_as" and d.get("path")), None)
    time.sleep(3)
    there = ssh("test -e " + shlex.quote(HOMEDIR + "/Downloads/DD2 check.txt") + " && echo yes || echo no").stdout.decode().strip()
    _, ln = lines_since(k0)
    c_ok = typed2 and path == HOMEDIR + "/Downloads/DD2 check.txt" and bool(has(ln, "SAVE a place chosen")) and there == "no"
    kind = (a1["cls"], a1["title"]) if a1 else None
    report("DD2", a1 is not None and b_ok and c_ok,
           f"(a) the save window: {kind}{', our toplevels ' + str(tops) if tops else ''}; (b) Escape typed {typed1}: the answers {ans1}: {b_ok}; "
           f"(c) Enter typed {typed2}: the path {path!r}, a file there {there}: {c_ok}")


TEST_WORDS = ("abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve "
              "acid acoustic acquire across act action actor actress actual").split()   # BIP-39's first 24: nobody's (SHL9)
FILL_JS = ("DNSheet.fill(" + json.dumps(TEST_WORDS) + ", DNWords, 'en'); "
           "var a = document.getElementById('sheet-page'); return !!a && a.querySelectorAll('.s-words li').length;")


def a4(pdf):
    return bool(pdf["pdf"] and pdf["pages"] >= 1 and pdf["size"] and abs(pdf["size"][0] - 595) <= 1 and abs(pdf["size"][1] - 842) <= 1)


def dd3():
    """112.3 DD3: the print to the lab's printer and the sheet's PDF (80.6)"""
    k0 = vm("logs")["size"]
    dialog = lambda a: a["cls"] == APPCLS and a["title"] not in ("DeepNile", "")
    before = {x["name"] for x in vm("pdfs", HOMEDIR + "/PDF")["pdfs"]}
    filled = [page_js(FILL_JS)]                    # the page's sheet as the page fills it with the words shown (112.3)
    page_js(LISTEN)
    page_post({"shell": "sheet_print"})
    a1 = wait_active(dialog)
    shot("DD3-1-print-dialog")
    tops = [(t["type"], t["title"]) for t in (vm("hookdo", "toplevels").get("windows") or []) if t.get("visible")]
    typed1 = a1 is not None and key_into("esc", dialog, "DD3 (a)")
    ans1 = page_answers(8, lambda d: d.get("shell") == "sheet")
    _, ln = lines_since(k0)
    a_ok = (typed1 and any(t[0] == "GtkPrintUnixDialog" for t in tops) and bool(has(ln, "SHEET print cancelled"))
            and any(d.get("do") == "print" and d.get("ok") is False and d.get("cancelled") is True for d in ans1))
    filled.append(page_js(FILL_JS))
    page_js(LISTEN)
    page_post({"shell": "sheet_print"})
    a2 = wait_active(dialog)
    shot("DD3-2-print-dialog")
    focus = focus_to("Print", ["push button", "Print"], dialog, "DD3 (b)") if a2 is not None else None
    typed2 = a2 is not None and focus is not False and key_into("enter", dialog, "DD3 (b)")
    ans2 = page_answers(60, lambda d: d.get("shell") == "sheet")
    new, t0 = [], time.time()
    while time.time() - t0 < 60 and not new:
        new = [x for x in vm("pdfs", HOMEDIR + "/PDF")["pdfs"] if x["name"] not in before]
        if not new:
            time.sleep(2)
    _, ln = lines_since(k0)
    b_ok = (typed2 and any(d.get("do") == "print" and d.get("ok") is True for d in ans2) and bool(has(ln, "SHEET printed (sent to the printer)"))
            and len(new) == 1 and a4(new[0]))
    jobs = "" if b_ok else "; CUPS: " + ssh("lpstat -d; lpstat -W all -o 2>&1 | tail -3").stdout.decode().replace("\n", " | ")[-300:]
    old = {w["id"] for w in (xw().get("windows") or [])}
    save_win = lambda a: (a["cls"] != APPCLS and a["id"] not in old) or (a["cls"] == APPCLS and a["title"] == "DeepNile recovery sheet")
    filled.append(page_js(FILL_JS))
    page_js(LISTEN)
    page_post({"shell": "sheet_pdf", "title": "DeepNile recovery sheet"})
    a3 = wait_active(save_win)
    shot("DD3-3-pdf-save-window")
    typed3 = a3 is not None and key_into("enter", save_win, "DD3 (c)")
    ans3 = page_answers(30, lambda d: d.get("shell") == "sheet" and d.get("do") == "pdf")
    dl = [x for x in vm("pdfs", HOMEDIR + "/Downloads")["pdfs"] if x["name"] == "DeepNile recovery sheet.pdf"]
    _, ln = lines_since(k0)
    c_ok = (typed3 and bool(has(ln, "SHEET saved as PDF")) and len(dl) == 1 and a4(dl[0])
            and any(d.get("do") == "pdf" and d.get("ok") is True and d.get("name") == "DeepNile recovery sheet.pdf" for d in ans3))
    sheet = [x.split(" SHEET ", 1)[1][:120] for x in has(ln, " SHEET ")]
    report("DD3", a_ok and b_ok and c_ok and filled == [24, 24, 24],
           f"the sheet filled (its words) {filled}; the frame's SHEET lines {sheet}; "
           f"(a) the print dialog {a1 and (a1['cls'], a1['title'])}, our toplevels {tops}; Escape typed {typed1}: the answers {ans1}: {a_ok}; "
           f"(b) the focus {S.get('focus')}; Enter typed {typed2}: the answers {ans2}; the new PDFs {new}: {b_ok}{jobs}; "
           f"(c) the save window {a3 and (a3['cls'], a3['title'])}, Enter typed {typed3}: the answers {ans3}; in Downloads {dl}: {c_ok}")


def dd4():
    """112.3 DD4: a window opened maximized on X11 (80.9's as-built)"""
    vm("stop")
    wj = vm("wjson", 1000, 700, "true")
    k0 = vm("logs")["size"]
    vm("launch", "--test")
    wm = vm("watchmax", 12, timeout=120)
    shot("DD4-1-maximized")
    x = xw()
    main = [w for w in (x.get("windows") or []) if w["viewable"] and w["cls"] == APPCLS and w["rect"][2] - w["rect"][0] > 400]
    wa = x.get("workarea")
    _, ln = lines_since(k0)
    place = has(ln, "PLACE opened at the kept size 1000 by 700, maximized")
    fills = bool(main) and bool(wa) and all(abs(p - q) <= 2 for p, q in zip(main[0]["rect"], wa))
    tv, tm = wm.get("t_visible"), wm.get("t_max")
    step = round(tm - tv, 2) if tv is not None and tm is not None else None
    b_ok = step is not None and step <= 10 and fills
    js = wm.get("js") or []
    c_ok = len(js) >= 5 and all(v is not None and v <= 2 for v in js[:5])
    vm("stop")
    kept = ssh("cat " + HOMEDIR + "/.local/share/DeepNile/window.json").stdout.decode().strip()
    try:
        d_ok = json.loads(kept).get("max") is True
    except ValueError:
        d_ok = False
    report("DD4", bool(place) and b_ok and c_ok and d_ok,
           f"the lab's window.json {wj.get('written', '').strip()}; (a) {place[-1].split(' PLACE ', 1)[-1] if place else 'no PLACE line'}; "
           f"(b) the hook: first visible at {tv} s, maximized at {tm} s (the step {step} s, recorded); X's frame "
           f"{main[0]['rect'] if main else None}, the work area {wa}: {fills}; (c) the page's answers {js}: {c_ok}; "
           f"(d) after the stop: {kept}: {d_ok}")


def fetch(path, chunk=16384):
    """a file of the machine's, read in pieces of CHUNK bytes as base64 text, one ssh each: Windows' ssh did not end
    after a large answer (P110's run: the logs' archive, then a PDF of 80 kB, each waited on until killed)"""
    import base64
    q = shlex.quote(path)
    n = int(ssh("stat -c %s " + q, timeout=30).stdout.decode().strip() or 0)
    data = b""
    for off in range(0, n, chunk):
        data += base64.b64decode(ssh(f"dd if={q} bs={chunk} skip={off // chunk} count=1 status=none | base64 -w0", timeout=60).stdout)
    return data


def keep_step():
    """112.1: the frame's logs and its output files copied into the results before any tidy (every device's log kept)"""
    d = os.path.join(OUT, "vm-logs")
    os.makedirs(d, exist_ok=True)
    tmp = HOMEDIR + "/p103c/keep.tar"
    ssh(f"cd ~ && tar -cf {tmp} .local/share/DeepNile/logs $(ls -t p103c/launch-*.txt 2>/dev/null | head -8) 2>/dev/null", timeout=60)
    raw = fetch(tmp)
    ssh(f"rm -f {tmp}", timeout=30)
    n = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
            for m in tf.getmembers():
                if m.isfile():
                    with open(os.path.join(d, os.path.basename(m.name)), "wb") as f:
                        f.write(tf.extractfile(m).read())
                    n += 1
    except tarfile.TarError as e:
        say(f"the lab's step: keep: no archive ({e})")
    say(f"the lab's step: keep: {n} files in vm-logs")


def printer_step():
    """112.1: the lab's printer: CUPS-PDF (Ubuntu's printer-driver-cups-pdf), the default printer \"PDF\""""
    r = ssh("dpkg -s printer-driver-cups-pdf >/dev/null 2>&1 || sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y "
            "printer-driver-cups-pdf >/dev/null 2>&1; sudo -n lpadmin -d PDF; lpstat -d; lpstat -p PDF 2>&1 | head -1", timeout=900)
    say("the lab's step: the printer: " + r.stdout.decode().strip().replace("\n", "; ")[:300])


def start_step(bg):
    """112.1: the frame stopped and started again with --test (and --background for DD1), its READY or SHOWN waited"""
    vm("stop")
    k0 = vm("logs")["size"]
    args = ["--test", "--background"] if bg else ["--test"]
    vm("launch", *args)
    word, got, t0 = (" READY " if bg else " SHOWN "), [], time.time()
    while time.time() - t0 < 40 and not got:
        _, ln = lines_since(k0)
        got = has(ln, word)
        time.sleep(1)
    time.sleep(3)
    S["k"] = vm("logs")["size"]
    say(f"the lab's step: the frame started with {' '.join(args)}: {word.strip()} {bool(got)}")


def first_step():
    """112.3 DD4's base: the engine's first run passed (desk_vm's first), so the main page, which keeps the size, opens"""
    say(f"the lab's step: the first run: {vm('first', timeout=180)}")


# ---------------------------------------------------------------- program-spec 115: Ubuntu's derivatives (P112)
LIBS = ("libgtk-4-1", "libwebkitgtk-6.0-4")   # what 90.2's step 2 opens, by the names of Ubuntu's family


def ld1():
    """115.2 LD1: the system's state as it comes, recorded (judged only by LD2)"""
    q = ("lsb_release -ds; uname -r; echo \"aa-enabled: $(aa-enabled 2>&1)\"; "
         "echo \"restriction: $(cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns 2>&1)\"; "
         "echo \"set in: $(grep -rls apparmor_restrict_unprivileged_userns /etc/sysctl.d /usr/lib/sysctl.d /run/sysctl.d /etc/sysctl.conf | tr '\\n' ' ')\"; "
         "echo \"bwrap: $(stat -c '%U %a' /usr/bin/bwrap 2>&1)\"; "
         "echo \"libraries: $(dpkg-query -W -f '${Package}=${Status} ' " + " ".join(LIBS) + " 2>&1)\"; "
         "sid=$(loginctl list-sessions --no-legend | awk '$4==\"seat0\" {print $1; exit}'); "
         "echo \"session: $(loginctl show-session \"$sid\" -p Type -p Desktop --value | tr '\\n' ' ')\"")
    r = ssh(q, timeout=60)
    lines = [x.strip() for x in r.stdout.decode("utf-8", "replace").splitlines() if x.strip()]
    text = " ".join(lines)
    S["restr"] = restriction()
    bw = next((x.split(":", 1)[1].split() for x in lines if x.startswith("bwrap:")), [])
    S["suid"] = len(bw) == 2 and bw[0] == "root" and len(bw[1]) == 4 and bw[1][0] in "4567"
    S["libs_missing"] = [p for p in LIBS if f"{p}=install ok installed" not in text]
    report("LD1", r.returncode == 0 and len(lines) >= 8, "recorded: " + "; ".join(lines)[:900])


def ldl():
    """115.2: where the frame's libraries are not there as the system comes, the per-user setup's one plain message (90.2's
    step 2: exit 3, this system's command named), closed as a person closes it; then that command run, as a person runs
    it, and the round goes on. Where they are there: nothing to do"""
    miss = S.get("libs_missing")
    if not miss:
        report("LDL", miss is not None, f"the frame's libraries {', '.join(LIBS)}: {'there as the system comes: no message due' if miss is not None else 'not known (LD1 first)'}")
        return
    vm("install-bg", "0.1.0")
    time.sleep(6)
    box = message_answered("LDL-1-message")
    end = vm("install-end", "0.1.0", 40)
    said = end.get("said") or ""
    want = "sudo apt install libwebkitgtk-6.0-4"
    bad = vm("check", "0.1.0")["bad"]
    r = ssh("sudo -n apt-get install -y libwebkitgtk-6.0-4", timeout=900) if want in said else None
    after = [p for p in LIBS if ssh(f"dpkg-query -W -f '${{Status}}' {p}").stdout.decode().strip() != "install ok installed"]
    S["libs_missing"] = after
    ok = end.get("code") == 3 and want in said and bad == "no program folder" and not end.get("left") and r is not None and r.returncode == 0 and not after
    report("LDL", ok, f"missing as it came {miss}; the message's box {box} {size(box) if box else ''}; the setup's exit {end.get('code')}; "
           f"its words {said.strip()[-200:]!r}; 90.3's files: {bad}; setup folders left {end.get('left') or 'none'}; "
           f"the command it names run: exit {r.returncode if r is not None else 'not run'}; missing after {after or 'none'}")


def ld2():
    """115.2 LD2: the frame's own check from a path no profile names (the .deb's dn-shell unpacked by dpkg-deb into the
    live user's home, before anything is installed): exit 5 exactly when the restriction reads 1 and bwrap is not setuid
    root, else 0"""
    r = ssh(f"rm -rf ~/p112x && dpkg-deb -x ~/p103c/{DEB} ~/p112x && ~/p112x/opt/deepnile/dn-shell --sandbox-check; "
            "echo \"exit=$?\"; rm -rf ~/p112x", timeout=120)
    out = (r.stdout + r.stderr).decode("utf-8", "replace")
    code = next((x.split("=", 1)[1].strip() for x in out.splitlines() if x.startswith("exit=")), None)
    if "restr" not in S:
        S["restr"] = restriction()
    want = "5" if S["restr"] == "1" and not S.get("suid") else "0"
    report("LD2", code == want, f"the restriction {S['restr'] or 'missing'}; bwrap setuid root {S.get('suid')}; --sandbox-check's exit {code}, "
           f"wanted {want}{'' if code == want else ': ' + out.strip()[-200:]}")


def ld3():
    """115.2 LD3, where the restriction does not hold: the per-user setup as a person runs it installs, the program's
    window shows, and the frame runs with no AppArmor label of ours; then the lab's tidy"""
    k0 = vm("logs")["size"]
    inst = vm("install", "0.1.0", timeout=240)
    shown, t1 = [], time.time()
    while time.time() - t1 < 40 and not shown:
        _, ln = lines_since(k0)
        shown = has(ln, " SHOWN ")
        time.sleep(1)
    time.sleep(2)
    box = changed_box(S["clean"], shot("LD3-1-installed"))
    bad = vm("check", "0.1.0")["bad"]
    frames = [p for p in vm("procs") if p["exe"] == "dn-shell"]
    _, ln = lines_since(k0)
    refused = has(ln, " SANDBOX ")
    S["k"] = vm("logs")["size"]
    tidy = vm("tidy")
    ok = (inst.get("code") == 0 and not bad and bool(shown) and box is not None and size(box)[0] >= 400 and bool(frames)
          and not any(p["label"].startswith("deepnile") for p in frames) and not refused)
    report("LD3", ok, f"the setup's exit {inst.get('code')}; 90.3's files: {bad or 'as written'}; SHOWN: {shown[-1][-60:] if shown else 'no'}; "
           f"SANDBOX lines {[x.split(' SANDBOX ', 1)[-1][:80] for x in refused]}; the window's box {box} {size(box) if box else ''}; "
           f"the frames {[(p['where'], p['label']) for p in frames]}; tidied after {tidy}")


# ---------------------------------------------------------------- 120.4 and 121.4 on dn-gnome (rounds P117 and P118)

def sys_frame(args):
    """the system's dn-shell (under the profile, by its path) started in the session with ARGS, its SHOWN waited for"""
    k0 = vm("logs")["size"]
    vm("launch-sys", *args)
    shown, t0 = [], time.time()
    while time.time() - t0 < 40 and not shown:
        _, ln = lines_since(k0)
        shown = has(ln, " SHOWN ")
        time.sleep(1)
    time.sleep(2)
    return k0, bool(shown)


def js_wait(body, t):
    t0 = time.time()
    while time.time() - t0 < t:
        try:
            if page_js(body):
                return True
        except Exception:
            pass
        time.sleep(1)
    return False


def uc1():
    """120.4 on Ubuntu 24.04: a per-user install made with the restriction off, the .deb, the restriction on (RS4's state);
    the grid's DeepNile opens the system's program; in that program's Settings (its hook: --test, the lab's shortcut,
    named) the card for the user's copy, seen; Remove it: "Removed.", seen; the user's folder, entry and icon gone, the
    start at sign-in naming /opt/deepnile/dn-shell; the card's sentence on GNOME's search (125); after the next sign-in
    (the machine restarted) the grid's DeepNile opens the system's program with no hand-over"""
    ssh("sudo -n sysctl -w kernel.apparmor_restrict_unprivileged_userns=0")
    inst = vm("install", "0.1.0", timeout=240)
    bad = vm("check", "0.1.0")["bad"]
    vm("stop")
    # P118's third start: apt answered 100 because the installed DeepNile's own check (pkgcheck.sh, 99.5, SY-I2)
    # refused the lab's .deb, which no release vouches for: right. The lab removes the installed one first (its hook
    # goes with it; the removal is never stopped, SY-I3), then installs; apt's lock is waited for (the system's own
    # updates after a start)
    r = ssh(f"sudo -n apt-get -o DPkg::Lock::Timeout=600 remove -y deepnile >/dev/null 2>&1; "
            f"sudo -n apt-get -o DPkg::Lock::Timeout=600 install -y {HOMEDIR}/p103c/{DEB} 2>&1 | tail -3; exit ${{PIPESTATUS[0]}}", timeout=900)
    apt_said = "" if r.returncode == 0 else " (" + " / ".join(r.stdout.decode("utf-8", "replace").strip().splitlines()[-2:])[:300] + ")"
    sys_ver = ssh("/opt/deepnile/dn-shell --version").stdout.decode().strip()
    ssh("sudo -n sysctl -w kernel.apparmor_restrict_unprivileged_userns=1")
    restr, prof = restriction(), profile_line()
    k0 = vm("logs")["size"]
    open_from_grid()
    shot("UC1-1-grid")
    _, ln = lines_since(k0)
    to_sys = has(ln, "HANDOVER this user's own install cannot start WebKit's sandbox here; the system's program opens (105)")
    frames1 = [(p["where"], p["label"]) for p in vm("procs") if p["exe"] == "dn-shell"]
    vm("stop")
    k1, shown = sys_frame(["--test", "--engine-args", "--test"])
    page_post({"shell": "start_engine"})   # the page's "Start it" (a frame started in the foreground starts none itself)
    first = vm("first")                     # the first run by the engine's channel (its steps, not its pages: named;
    js_wait("return location.href.indexOf('/firstrun/') >= 0 || !!(window.DNMain && DNMain.up());", 30)   # P117's run 2)
    page_js("if (location.href.indexOf('/firstrun/') >= 0) location.href = '../main/index.html'; return true;")
    up = js_wait("return document.readyState === 'complete' && !!(window.DNMain && DNMain.up() && DNMain.state().agreed);", 60)
    page_js("DNMain.go('settings'); return true;")
    card = js_wait("var c = document.getElementById('set-ucopy'); return !!(c && !c.hidden && document.getElementById('uc-remove'));", 20)
    page_js("var c = document.getElementById('set-ucopy'); if (c) c.scrollIntoView(); return true;")
    time.sleep(1.5)
    shot("UC1-2-card")
    card1 = page_js("var c = document.getElementById('set-ucopy'); return c ? c.innerText : null;")
    page_js("var b = document.getElementById('uc-remove'); if (b) b.click(); return true;")
    done = js_wait("var c = document.getElementById('set-ucopy'); return !!c && c.innerText.indexOf('Removed.') >= 0;", 30)
    time.sleep(1.5)
    shot("UC1-3-removed")
    card2 = page_js("var c = document.getElementById('set-ucopy'); return c ? c.innerText : null;")
    left = ssh("ls -d ~/.local/opt/deepnile ~/.local/share/applications/org.deepnile.DeepNile.desktop "
               "~/.local/share/icons/hicolor/256x256/apps/org.deepnile.DeepNile.png 2>/dev/null").stdout.decode().split()
    auto = ssh("cat ~/.config/autostart/deepnile.desktop 2>/dev/null").stdout.decode().splitlines()
    _, ln1 = lines_since(k1)
    line = has(ln1, "REMOVE the copy for this user alone removed (its entries, its icons and its folder)")
    running = [(p["exe"], p["where"], p["label"]) for p in vm("procs")]
    vm("stop")
    # 125 (P118's fourth and fifth starts, its search check): GNOME's search keeps the system's entry out until GNOME
    # Shell starts again (GLib's index of a folder leaves out what a folder before it held when it was built), so the
    # same session's answers are pictured, not judged; the card says so. Then the next sign-in: the machine restarted,
    # the lab's keyring step and GNOME's overview closed again, ours stopped, and GNOME's search opens DeepNile
    later = bool(card2) and "If your search doesn't find DeepNile now, it will after you next sign in." in card2
    time.sleep(8)
    grid_search("UC1-4-same-session")
    ssh("sudo -n systemctl reboot", timeout=30)
    time.sleep(20)
    back, sess = wait_ssh(420), False
    if back:
        t0 = time.time()
        while time.time() - t0 < 180 and not sess:
            sid = ssh("loginctl list-sessions --no-legend | awk '$4 == \"seat0\" {print $1}' | head -1").stdout.decode().strip()
            sess = bool(sid) and "State=active" in ssh(f"loginctl show-session {sid} -p State").stdout.decode()
            time.sleep(2)
        time.sleep(15)   # the session's own start: its programs at sign-in, the system's frame among them
        unlock_step()
        say(f"the lab's step: GNOME's overview closed: {vm('overview-off')}")
        vm("stop")
    k2 = vm("logs")["size"]
    if back:
        open_from_grid("UC1-5")
    shot("UC1-5-after-signin")
    _, ln2 = lines_since(k2)
    frames2 = [(p["where"], p["label"]) for p in vm("procs") if p["exe"] == "dn-shell"]
    S["k"] = vm("logs")["size"]
    vm("stop")
    ok = (inst.get("code") == 0 and not bad and r.returncode == 0 and restr == "1" and prof == "deepnile (unconfined)" and len(to_sys) == 1
          and frames1 == [("system", "deepnile (unconfined)")] and shown and first.get("finish") and up and card and card1 and "A copy installed for you alone" in card1
          and done and not left and "Exec=/opt/deepnile/dn-shell --background" in auto and len(line) == 1
          and ("dn-shell", "system", "deepnile (unconfined)") in running and ("dn-engine", "system", "deepnile (unconfined)") in running
          and later and back and sess
          and not has(ln2, " HANDOVER ") and len(has(ln2, " SHOWN ")) == 1 and frames2 == [("system", "deepnile (unconfined)")])
    report("UC1", ok, f"the per-user install (restriction off): exit {inst.get('code')}, 90.3's files {bad or 'as written'}; apt-get install's exit {r.returncode}{apt_said}, "
           f"the system's frame {sys_ver!r}; "
           f"the restriction {restr}, the profile {prof!r}; from the grid: HANDOVER to the system's {len(to_sys)}, the frames {frames1}; "
           f"the system's frame with its hook: SHOWN {shown}, the first run by the channel {first}, the main page up and agreed {up}, the card {card} {card1!r}; clicked: {done} {card2!r}; "
           f"left {left or 'nothing'}; the start at sign-in {[x for x in auto if x.startswith(('Exec=', 'Hidden='))]}; the REMOVE line {len(line)}; "
           f"running at the removal's end {running}; GNOME's search sentence in the card {later}; restarted: ssh {back}, a session {sess}; "
           f"from the search after the next sign-in: HANDOVER lines {len(has(ln2, ' HANDOVER '))}, SHOWN {len(has(ln2, ' SHOWN '))}, the frames {frames2}")


def lk1():
    """121.4 on Ubuntu 24.04 with the .deb and the restriction on: the lab's handler of https; the system's frame (its
    hook: --test, named) opens Help's guide with --test-links gtk (the baseline, GtkUriLauncher) and with --test-links
    own (the handler started by the frame itself, unconfined, no namespace); the frame's own label deepnile
    (unconfined) both times (LK-I2). Amended by 121.4a (P123's run 1): on a desktop whose portal offers OpenURI,
    GtkUriLauncher hands the address to the portal, which starts the handler (in xdg-desktop-portal.service's control
    group, unconfined, no namespace); where no portal runs, GIO starts it as the frame's child under the profile (WSL's
    room, SHL19). The way own's handler is the frame's child: the frame's control group"""
    st = vm("opener", "set")
    res = {}
    for way in ("gtk", "own"):
        n0 = len(vm("opener", "read")["records"])
        k, shown = sys_frame(["--test", "--test-links", way])
        page_post({"shell": "open", "what": "guide", "ar": False})
        recs, t0 = [], time.time()
        while time.time() - t0 < 20:
            recs = vm("opener", "read")["records"]
            if len(recs) > n0:
                break
            time.sleep(1)
        _, ln = lines_since(k)
        frames = [p["label"] for p in vm("procs") if p["exe"] == "dn-shell"]
        res[way] = (recs[n0] if len(recs) > n0 else {}, [x.split(" OPENED ", 1)[-1] for x in has(ln, " OPENED ")], frames, shown)
        vm("stop")
    cl = vm("opener", "clear")
    g, o = res["gtk"], res["own"]
    guide = "https://docs.deepnile.org/guide/"
    portal = "xdg-desktop-portal.service" in g[0].get("cgroup", "")
    base = (g[0].get("label") == "unconfined" and g[0].get("userns") != "mapped") if portal else \
        (g[0].get("label") == "deepnile (unconfined)" and g[0].get("userns") == "mapped")
    ok = (g[3] and o[3] and g[0].get("args") == guide and base
          and o[0].get("args") == guide and o[0].get("label") == "unconfined" and o[0].get("userns") != "mapped" and bool(o[0].get("startup"))
          and bool(o[0].get("cgroup")) and "xdg-desktop-portal" not in o[0].get("cgroup", "")
          and "guide by dn-test-opener.desktop (its program starts without our profile)" in o[1] and "guide" in g[1]
          and g[2] == ["deepnile (unconfined)"] and o[2] == ["deepnile (unconfined)"])
    report("LK1", ok, f"the handler set: {st}; --test-links gtk (the baseline, {'by the portal' if portal else 'by GIO in the frame'}): "
           f"{g[0]}, OPENED {g[1]}, the frame's label {g[2]}; "
           f"--test-links own: {o[0]}, OPENED {o[1]}, the frame's label {o[2]}; cleared {cl}")


CASES = {"PK1": pk1, "PK2": pk2, "PK3": pk3, "RD1": rd1, "RD2": rd2, "RD3": rd3, "RD4": rd4, "RD5": rd5, "RD6": rd6, "RD7": rd7, "RD8": rd8, "RS1": rs1, "RS2": rs2, "RS3": rs3, "RS4": rs4, "RS5": rs5,
         "DD1": dd1, "DD2": dd2, "DD3": dd3, "DD4": dd4, "LD1": ld1, "LDL": ldl, "LD2": ld2, "LD3": ld3, "UC1": uc1, "LK1": lk1, "TM1": tm1}
def open_step():
    """the lab's step before a case that stands on RD3's window, run again alone (104.3): the window opened from the app
    grid as RD3 opens it, and its box kept against the clean picture. Not a case: it judges nothing"""
    open_from_grid()
    box = changed_box(S["clean"], shot("lab-open"))
    S["box"] = box if box and size(box)[0] >= 400 else None
    S["k"] = vm("logs")["size"]
    say(f"the lab's step: the window opened from the app grid, its box {box} {size(box)}")


def wallet_step():
    """the lab's step on Plasma 6 after a restart with the automatic sign-in (P111's run 4): the engine's first ask of
    the Secret Service opens KWallet's prompt (ksecretd's window), and the engine waits for it as 9e designs; answered as
    a person answers it, the password typed only while KWin's own list shows KWallet's window (K-I3). Not a case"""
    if not KDE:
        say("the lab's step: KWallet's prompt: not Plasma, nothing done")
        return
    seen, t0 = False, time.time()
    while time.time() - t0 < 30 and not seen:
        seen = kwallet_prompt()
        time.sleep(1)
    if seen:
        type_password()
        ps("key", "enter")
        time.sleep(3)
    say(f"the lab's step: KWallet's prompt {'seen and answered' if seen else 'not seen in 30 s: nothing typed'}; still there after: {kwallet_prompt()}")


def install_step():
    """the lab's step before a case that stands on RD1's install, run again alone (104.3; P103g's run 3): the per-user
    install of 0.1.0 as RD1 makes it, its window waited for. Not a case: it judges nothing"""
    k0 = vm("logs")["size"]
    inst = vm("install", "0.1.0", timeout=240)
    shown = []
    t0 = time.time()
    while time.time() - t0 < 40 and not shown:
        _, ln = lines_since(k0)
        shown = has(ln, " SHOWN ")
        time.sleep(1)
    time.sleep(2)
    S["k"] = vm("logs")["size"]
    say(f"the lab's step: the per-user install of 0.1.0, exit {inst.get('code')}, SHOWN {bool(shown)}")


def deb_step():
    """the lab's step (P119): prep's .deb installed in place of whatever build of it is there. The installed one is
    removed first: its own check (pkgcheck.sh, 99.5) rightly refuses a lab's package no release vouches for (P118's
    third start). apt's lock waited for (the system's own updates after a start); the system's frame's version said"""
    r = ssh(f"sudo -n apt-get -o DPkg::Lock::Timeout=600 remove -y deepnile >/dev/null 2>&1; "
            f"sudo -n apt-get -o DPkg::Lock::Timeout=600 install -y {HOMEDIR}/p103c/{DEB} 2>&1 | tail -2; exit ${{PIPESTATUS[0]}}", timeout=900)
    v = ssh("/opt/deepnile/dn-shell --version").stdout.decode().strip()
    said = " / ".join(r.stdout.decode("utf-8", "replace").strip().splitlines()[-2:])[:300]
    say(f"the lab's step: the .deb installed: apt's exit {r.returncode} ({said}); the system's frame {v!r}")


def nodeb_step():
    """the lab's step before RS1 on a machine an earlier round may have left the .deb on: purged (its profile and its
    hook go with it), and this user's own entries tidied; RS1 then meets Ubuntu as it comes"""
    r = ssh("dpkg -s deepnile >/dev/null 2>&1 && sudo -n apt-get -o DPkg::Lock::Timeout=600 purge -y deepnile >/dev/null 2>&1; "
            "dpkg -s deepnile >/dev/null 2>&1 && echo still || echo none", timeout=900)
    say(f"the lab's step: no .deb: {r.stdout.decode().strip()}; tidied {vm('tidy')}")


STEPS = {"userns-off": lambda: userns(False), "userns-on": lambda: userns(True), "open": open_step, "deb": deb_step, "nodeb": nodeb_step,
         "install": install_step, "printer": printer_step, "aside": lambda: say(f"the lab's step: aside {vm('aside')}"),
         "dd-bg": lambda: start_step(True), "dd-shown": lambda: start_step(False), "first": first_step, "keep": keep_step,
         "unlock": lambda: unlock_step(), "wallet": wallet_step,
         "overview-off": lambda: say(f"the lab's step: GNOME's overview closed: {vm('overview-off')}")}   # the lab's, not cases


def wayland_session():
    """111.3: dn's graphical session is Plasma on Wayland (loginctl's Type, plasmashell running), else nothing runs"""
    r = ssh("sid=$(loginctl list-sessions --no-legend | awk '$3==\"dn\" && $4==\"seat0\" {print $1; exit}'); "
            "echo $(loginctl show-session \"$sid\" -p Type --value) $(pgrep -u $(id -u) -x plasmashell >/dev/null && echo plasma)",
            timeout=60)
    got = (r.stdout if isinstance(r.stdout, str) else r.stdout.decode("utf-8", "replace")).split()
    ok = got == ["wayland", "plasma"]
    say(f"the session (111.3): {' '.join(got) or 'none'}: {'Plasma on Wayland' if ok else 'NOT Plasma on Wayland: nothing run'}")
    return ok


def x11_gnome_session():
    """112.1 (P109b): dn's graphical session is GNOME on Xorg (loginctl's Type x11, gnome-shell running), else nothing runs"""
    r = ssh("sid=$(loginctl list-sessions --no-legend | awk '$3==\"dn\" && $4==\"seat0\" {print $1; exit}'); "
            "echo $(loginctl show-session \"$sid\" -p Type --value) $(pgrep -u $(id -u) -x gnome-shell >/dev/null && echo gnome)",
            timeout=60)
    got = (r.stdout if isinstance(r.stdout, str) else r.stdout.decode("utf-8", "replace")).split()
    ok = got == ["x11", "gnome"]
    say(f"the session (112.1): {' '.join(got) or 'none'}: {'GNOME on Xorg' if ok else 'NOT GNOME on Xorg: nothing run'}")
    return ok


def unlock_step():
    """112.1 (P109b): GNOME's automatic sign-in leaves the login keyring locked (and E.18 (h) put the old one aside): the
    password from downloads\\vm on stdin to desk_vm's unlock, as PAM gives it at a sign-in with the password (never
    printed, never an argument: D-I4)"""
    r = ssh("python3 ~/p103c/tree/tools/app/test/desk_vm.py unlock", inp=(password() + "\n").encode("utf-8"), timeout=90)
    t = r.stdout.decode("utf-8", "replace").strip().splitlines()
    say(f"the lab's step: the login keyring: {t[-1][:300] if t else 'no answer: exit ' + str(r.returncode)}")
    # P118's second start: a program started at sign-in had asked before the unlock, and GNOME Shell's prompt for it
    # stayed on the screen over everything (the grid's clicks and typing went into its field). Escape takes it away
    # (its asker is told no; RD0 then stops ours); on a clean desktop Escape does nothing
    time.sleep(1)
    ps("key", "esc")
    time.sleep(1)


def main():
    global IP
    key_copy()
    if "prep" in args:
        if not prep():
            say("prep failed")
            return 3
    todo = [a for a in args if a in CASES or a in STEPS]
    if not todo:
        return 0
    if not wait_ssh(180):   # P111's run 2: 60 s passed with no answer while the machine was up (the host's address query)
        say("the machine does not answer")
        return 3
    if DESK == "kde-wayland" and not wayland_session():
        return 3
    if DESK == "gnome-x11" and not x11_gnome_session():
        return 3
    rd0(keep=next((c for c in todo if c in CASES), None) == "RD7")   # the first case, past the lab's steps
    failed = None
    for c in todo:
        if c in STEPS:   # the lab's step runs whatever came before (userns-on puts the machine back)
            STEPS[c]()
            continue
        if failed:   # each case stands on the one before (104.2): never spent on a base that is not there
            say(f"{c} NOT RUN: {failed} before it failed")
            continue
        n0 = open(RESULTS, encoding="utf-8").read().count(" FAIL: ") if os.path.exists(RESULTS) else 0
        try:
            CASES[c]()
        except Exception as e:
            report(c, False, f"the case broke: {type(e).__name__}: {str(e)[:300]}")
        if open(RESULTS, encoding="utf-8").read().count(" FAIL: ") > n0:
            failed = c
    return 0


if __name__ == "__main__":
    sys.exit(main())
