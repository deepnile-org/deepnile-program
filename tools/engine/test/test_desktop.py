#!/usr/bin/env python3
"""The Linux desktop readings (docs/program-spec.md 87, round P76): the idle time, full screen and Help's internet, read
by the engine from the desktop's own services over D-Bus (DK1-DK9), and from the X server in an X11 session
(program-spec 88, round P77: DK10-DK13, on a private Xvfb). Linux only.

Each case starts two private buses (dbus-daemon, in a folder of its own): a session bus, and one that stands for the
system bus; tools/engine/test/fake_desktop.py serves on each the names the case owns, with the answers the case writes.
The engine is pointed at those two buses alone (RD-I4). Both buses hold an activatable service for every name 87.2-87.4
asks (and a probe's), which leaves a mark when it is started: no case may leave a mark of those (RD-I1), and dbus-send,
which does start services, leaves the probe's (DK6), so a mark is not missing because marks cannot be made.

    python3 tools/engine/test/test_desktop.py [DK1 ...]
"""
import json
import os
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import Engine, report, run, tempdir, wait_for  # noqa: E402
from test_share import Share  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE = os.path.join(HERE, "fake_desktop.py")
MUTTER, SCREENSAVER = "org.gnome.Mutter.IdleMonitor", "org.freedesktop.ScreenSaver"
GNOME_SM, POWER = "org.gnome.SessionManager", "org.freedesktop.PowerManagement.Inhibit"
LOGIN, NM, NETWORKD = "org.freedesktop.login1", "org.freedesktop.NetworkManager", "org.freedesktop.network1"
NAMES = {"session": [MUTTER, SCREENSAVER, GNOME_SM, POWER], "system": [LOGIN, NM, NETWORKD]}
PROBE = "org.deepnile.test.Probe"
DISPLAY = ["2", "/org/freedesktop/login1/session/_32"]
SENSORS = {"on_battery": False, "battery_pct": 90, "local_time": "12:00"}   # no idle_s, no full_screen: the system's own
BOTH = {"idle_only", "pause_full_screen"}
CONF = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:path={sock}</listen>
  <auth>EXTERNAL</auth>
  <servicedir>{svc}</servicedir>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
"""


def now_us():
    return int(time.time() * 1e6)


class Desktop:
    """the two private buses, an activatable service for every name (each leaves a mark when started), the fake on each"""

    def __init__(self, values):
        self.d = tempdir("dn-dk-")
        self.values_file = os.path.join(self.d, "values.json")
        self.log = os.path.join(self.d, "calls.log")
        self.marks_file = os.path.join(self.d, "started")
        self.values = dict(values)
        self.write()
        self.daemons, self.fakes, self.addr = {}, {}, {}
        self.saved = {k: os.environ.get(k) for k in ("DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS")}
        try:
            for role in ("session", "system"):
                self.start_bus(role)
                self.start_fake(role)
            if not wait_for(lambda: len(self.calls("ready")) == 2, 10):
                raise RuntimeError(f"the fakes did not start: {open(self.log, encoding='utf-8').read() if os.path.exists(self.log) else ''}")
        except BaseException:
            self.close()
            raise
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = self.addr["session"]
        os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = self.addr["system"]

    def start_bus(self, role):
        svc = os.path.join(self.d, role + "-services")
        os.makedirs(svc, exist_ok=True)
        for n in NAMES[role] + [PROBE]:
            with open(os.path.join(svc, n + ".service"), "w", encoding="utf-8") as f:
                # exit 1 (87.10): dbus-daemon then answers at once that it failed; a service that exits 0 may have
                # started a daemon of its own, and dbus-daemon waits for its name until its own time limit
                f.write(f'[D-BUS Service]\nName={n}\nExec=/bin/sh -c "echo {n} >> {self.marks_file}; exit 1"\n')
        sock = os.path.join(self.d, role + "-bus")
        if os.path.exists(sock):
            os.remove(sock)
        conf = os.path.join(self.d, role + ".conf")
        with open(conf, "w", encoding="utf-8") as f:
            f.write(CONF.format(sock=sock, svc=svc))
        p = subprocess.Popen(["dbus-daemon", "--config-file=" + conf, "--nofork", "--nopidfile", "--print-address=1"],
                             stdout=subprocess.PIPE, stderr=open(os.path.join(self.d, role + "-bus.err"), "a"), text=True, start_new_session=True)
        self.daemons[role] = p
        if not p.stdout.readline().strip():
            raise RuntimeError(f"dbus-daemon ({role}) did not start")
        self.addr[role] = "unix:path=" + sock   # no guid: a bus started again on the same path is the same address

    def start_fake(self, role):
        self.fakes[role] = subprocess.Popen([sys.executable, FAKE, self.addr[role], role, self.values_file, self.log],
                                            stdout=subprocess.DEVNULL, stderr=open(os.path.join(self.d, role + "-fake.err"), "a"), start_new_session=True)

    def stop(self, role):
        for p in (self.fakes.pop(role, None), self.daemons.pop(role, None)):
            if p:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(5)

    def write(self):
        tmp = self.values_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.values, f)
        os.replace(tmp, self.values_file)

    def set(self, **kw):
        self.values.update(kw)
        self.write()

    def drop(self, *keys):
        for k in keys:
            self.values.pop(k, None)
        self.write()

    def calls(self, word, since=0.0):
        try:
            lines = open(self.log, encoding="utf-8").read().splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            t, role, rest = (line.split(" ", 2) + ["", ""])[:3]
            if float(t) >= since and rest.startswith(word):
                out.append((float(t), role, rest))
        return out

    def marks(self):
        try:
            return open(self.marks_file, encoding="utf-8").read().split()
        except OSError:
            return []

    def close(self):
        for role in ("session", "system"):
            self.stop(role)
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def unavailable(c):
    return set(u["field"] for u in c.call("offer.get")["r"]["unavailable"])


def why(e, want, t=8):
    ok = wait_for(lambda: (e.offer() or {}).get("stop_why") == want, t)
    return bool(ok), (e.offer() or {}).get("stop_why")


def started(dt):
    """RD-I1: the marks of the services 87.2-87.4 names (the probe's is DK6's own)"""
    return [m for m in dt.marks() if m != PROBE]


def case(values, body):
    """the desktop, then a sharing engine agreed to; body(dt, e, c) gives (ok, detail)"""
    dt = Desktop(values)
    e = None
    try:
        e = Share(sensors=dict(SENSORS)).start()
        c = e.agreed()
        ok, detail = body(dt, e, c)
        c.close()
        return ok, detail
    finally:
        if e:
            e.close()
        dt.close()


def dk1():
    """87.2 (1), 87.3 (1): GNOME: Mutter's GetIdletime gives the idle time, SessionManager's IsInhibited(8) full screen"""
    def body(dt, e, c):
        known = wait_for(lambda: not BOTH & unavailable(c), 8)
        set_ok = c.call("offer.set", {"idle_only": True, "idle_min": 1, "pause_full_screen": True}).get("ok")
        s1 = why(e, [])
        dt.set(mutter_ms=10000)
        s2 = why(e, ["idle"])
        dt.set(gnome_inhibited=True)
        s3 = why(e, ["idle", "full_screen"])
        flags = sorted(set(x[2] for x in dt.calls("IsInhibited")))
        ok = bool(known) and set_ok and s1[0] and s2[0] and s3[0] and flags == ["IsInhibited 8"] and not started(dt)
        return ok, (f"both known {bool(known)}; set {set_ok}; idle 120 s: {s1[1]}; idle 10 s: {s2[1]}; inhibited: {s3[1]}; "
                    f"asked {flags}; services started {started(dt)}")
    report("DK1", *case({"own": {"session": [MUTTER, GNOME_SM]}, "mutter_ms": 120000, "gnome_inhibited": False}, body))


def dk2():
    """87.2 (2), 87.3 (2): KDE Plasma: ScreenSaver's GetSessionIdleTime (as milliseconds), PowerManagement's HasInhibit;
    GNOME's names are not on the bus and are not started (NO_AUTO_START)"""
    def body(dt, e, c):
        known = wait_for(lambda: not BOTH & unavailable(c), 8)
        set_ok = c.call("offer.set", {"idle_only": True, "idle_min": 1, "pause_full_screen": True}).get("ok")
        s1 = why(e, [])
        dt.set(screensaver_ms=10000)
        s2 = why(e, ["idle"])
        dt.set(pm_inhibit=True)
        s3 = why(e, ["idle", "full_screen"])
        reached = len(dt.calls("GetIdletime")) + len(dt.calls("IsInhibited"))
        ok = bool(known) and set_ok and s1[0] and s2[0] and s3[0] and reached == 0 and not started(dt)
        return ok, (f"both known {bool(known)}; set {set_ok}; idle 120 s: {s1[1]}; idle 10 s: {s2[1]}; inhibited: {s3[1]}; "
                    f"GNOME's calls reaching the fake {reached}; services started {started(dt)}")
    report("DK2", *case({"own": {"session": [SCREENSAVER, POWER]}, "screensaver_ms": 120000, "pm_inhibit": False}, body))


def dk3():
    """87.2 (3), 87.3 (3): logind on the system bus: the user's Display session, its IdleHint and IdleSinceHint; the
    Manager's BlockInhibited holding the word idle; no Display: the idle time unknown again"""
    def body(dt, e, c):
        known = wait_for(lambda: not BOTH & unavailable(c), 8)
        set_ok = c.call("offer.set", {"idle_only": True, "idle_min": 1, "pause_full_screen": True}).get("ok")
        s1 = why(e, ["idle"])                                   # IdleHint false: in use
        dt.set(idle_hint=True, idle_since_us=now_us() - 300 * 10**6)
        s2 = why(e, [])                                         # idle for 300 s
        dt.set(block_inhibited="sleep:idle:handle-lid-switch")
        s3 = why(e, ["full_screen"])
        dt.set(logind_display=["", "/"])
        gone = wait_for(lambda: unavailable(c) & BOTH == {"idle_only"}, 8)
        ok = bool(known) and set_ok and s1[0] and s2[0] and s3[0] and bool(gone) and not started(dt)
        return ok, (f"both known {bool(known)}; set {set_ok}; hint false: {s1[1]}; idle since 300 s: {s2[1]}; idle inhibited: {s3[1]}; "
                    f"no display: unavailable {sorted(unavailable(c) & BOTH)}; services started {started(dt)}")
    report("DK3", *case({"own": {"system": [LOGIN]}, "logind_display": DISPLAY, "idle_hint": False, "block_inhibited": "sleep:handle-lid-switch"}, body))


def dk4():
    """87.2's order and 87.6: the kept source that stops answering gives way to the next at once; a time too long is no
    answer; with none answering the list is asked again at most once a minute, and a source back is then used again"""
    def body(dt, e, c):
        known = wait_for(lambda: "idle_only" not in unavailable(c), 8)
        set_ok = c.call("offer.set", {"idle_only": True, "idle_min": 1}).get("ok")
        s1 = why(e, ["idle"])                                   # Mutter's 10 s (ScreenSaver's 120 s would give [])
        dt.drop("mutter_ms")
        s2 = why(e, [])                                         # ScreenSaver's 120 s
        dt.set(mutter_ms=500 * 86400 * 1000)
        dt.drop("screensaver_ms")
        s3 = why(e, ["idle"])                                   # Mutter's 500 days refused; logind's hint false: 0 s
        t4 = time.time()
        dt.drop("logind_display")
        gone = wait_for(lambda: "idle_only" in unavailable(c), 8)
        scan = dt.calls("GetIdletime", t4)
        t_gone = time.time()
        time.sleep(10)
        quiet = len(dt.calls("GetIdletime", t_gone + 0.5))
        dt.set(mutter_ms=120000)
        back = wait_for(lambda: "idle_only" not in unavailable(c), 70)
        after = [x for x in dt.calls("GetIdletime", t4) if scan and x[0] > scan[0][0] + 1]
        gap = after[0][0] - scan[0][0] if scan and after else -1
        ok = (bool(known) and set_ok and s1[0] and s2[0] and s3[0] and bool(gone) and len(scan) >= 1 and quiet == 0 and bool(back)
              and 55 <= gap <= 70 and not started(dt))
        return ok, (f"known {bool(known)}; set {set_ok}; Mutter 10 s: {s1[1]}; Mutter gone, ScreenSaver 120 s: {s2[1]}; Mutter 500 days "
                    f"and ScreenSaver gone, logind 0 s: {s3[1]}; none: unavailable {bool(gone)}; Mutter asked in the 10 s after: {quiet}; "
                    f"back {bool(back)}, asked again {gap:.1f} s after the failed scan; services started {started(dt)}")
    report("DK4", *case({"own": {"session": [MUTTER, SCREENSAVER], "system": [LOGIN]}, "mutter_ms": 10000, "screensaver_ms": 120000,
                         "logind_display": DISPLAY, "idle_hint": False}, body))


def dk5():
    """87.4: Help's internet: NetworkManager's Connectivity, its State when the check is off (0); a reply of the wrong
    type; systemd-networkd's OnlineState; unknown with neither"""
    dt = Desktop({"own": {"system": [NM, NETWORKD]}, "nm_conn": 4})
    e = None
    try:
        e = Engine().start()
        c = e.chan()
        steps = [("conn 4", {"nm_conn": 4}, [], "yes"), ("conn 1", {"nm_conn": 1}, [], "no"), ("conn 2", {"nm_conn": 2}, [], "no"),
                 ("conn 3", {"nm_conn": 3}, [], "no"), ("conn 0, state 70", {"nm_conn": 0, "nm_state": 70}, [], "yes"),
                 ("conn 0, state 20", {"nm_state": 20}, [], "no"), ("conn 0, state 50", {"nm_state": 50}, [], "unknown"),
                 ("conn 0, no state", {}, ["nm_state"], "unknown"),
                 ("conn a string, networkd online", {"nm_conn": "full", "networkd": "online"}, [], "yes"),
                 ("no NetworkManager answer, networkd partial", {"networkd": "partial"}, ["nm_conn"], "yes"),
                 ("networkd offline", {"networkd": "offline"}, [], "no"), ("networkd degraded", {"networkd": "degraded"}, [], "unknown"),
                 ("neither", {}, ["networkd"], "unknown")]
        got, ok = [], True
        state_asked = None
        for name, put, drop, want in steps:
            dt.set(**put)
            dt.drop(*drop)
            t = time.time()
            v = c.call("help.check")["r"]["internet"]
            if name == "conn 4":
                state_asked = len([x for x in dt.calls("Get ", t) if x[2].endswith(" State")])
            got.append(f"{name}: {v}")
            ok = ok and v == want
        c.close()
        ok = ok and state_asked == 0 and not started(dt)
        report("DK5", ok, "; ".join(got) + f"; State asked with conn 4: {state_asked}; services started {started(dt)}")
    finally:
        if e:
            e.close()
        dt.close()


def dk6():
    """87.2-87.4's fourth case and RD-I1: no name owned on either bus: both settings unavailable, Help's internet unknown,
    nothing started by being asked; dbus-send (which starts services) does start the probe on each bus"""
    def body(dt, e, c):
        time.sleep(5)
        un = unavailable(c)
        net = c.call("help.check")["r"]["internet"]
        reached = [x[2] for x in dt.calls("") if not x[2].startswith("ready")]
        before = started(dt)
        for role in ("session", "system"):
            subprocess.run(["dbus-send", "--bus=" + dt.addr[role], "--print-reply", "--reply-timeout=5000", "--dest=" + PROBE, "/", PROBE + ".Ping"],
                           capture_output=True, timeout=15)
        probes = wait_for(lambda: dt.marks().count(PROBE) == 2, 10)
        ok = BOTH <= un and net == "unknown" and not reached and not before and bool(probes)
        return ok, (f"unavailable {sorted(un & BOTH)}; internet {net}; calls reaching the fakes {reached[:3]}; services started {before}; "
                    f"dbus-send started the probe on both buses: {bool(probes)}")
    report("DK6", *case({"own": {}}, body))


def dk7():
    """87.6: the session bus goes away: the engine goes on, idle and full screen become unknown; a bus back at the same
    address is joined again (asked again within 10 s, the list within a minute)"""
    def body(dt, e, c):
        known = wait_for(lambda: not BOTH & unavailable(c), 8)
        t0 = time.time()
        dt.stop("session")
        gone = wait_for(lambda: BOTH <= unavailable(c), 10)
        alive = e.p.poll() is None
        dt.start_bus("session")
        dt.start_fake("session")
        fake_up = wait_for(lambda: len(dt.calls("ready", t0)) == 1, 10)
        back = wait_for(lambda: not BOTH & unavailable(c), 80)
        ok = bool(known) and bool(gone) and alive and bool(fake_up) and bool(back) and e.p.poll() is None and not started(dt)
        return ok, (f"known {bool(known)}; bus gone: both unavailable {bool(gone)}, engine running {alive}; bus back: known again "
                    f"{bool(back)} after {time.time() - t0:.0f} s; services started {started(dt)}")
    report("DK7", *case({"own": {"session": [MUTTER, GNOME_SM]}, "mutter_ms": 120000, "gnome_inhibited": False}, body))


def dk8():
    """87.6 and RD-I2: a service that answers only after 2 s counts as no answer (300 ms a call), and the channel never
    waits on the bus meanwhile"""
    def body(dt, e, c):
        known = wait_for(lambda: not BOTH & unavailable(c), 8)
        dt.set(slow_s=2)
        times, t0 = [], time.time()
        while time.time() - t0 < 8:
            t = time.time()
            c.call("offer.get")
            times.append(time.time() - t)
            time.sleep(0.2)
        gone = wait_for(lambda: BOTH <= unavailable(c), 10)
        ok = bool(known) and bool(gone) and max(times) < 0.5 and not started(dt)
        return ok, (f"known {bool(known)}; slow: unavailable {bool(gone)}; offer.get's longest of {len(times)} while slow "
                    f"{max(times) * 1000:.0f} ms; services started {started(dt)}")
    report("DK8", *case({"own": {"session": [MUTTER, GNOME_SM]}, "mutter_ms": 120000, "gnome_inhibited": False}, body))


def dk9():
    """87.10 (RD-I5): the system bus's daemon stopped before the engine starts, Mutter answering on the session bus: the
    thread waits in the system bus's connection; the idle time, read once, goes too old; Help answers unknown within
    2.5 s, then at once; the channel never waits; the daemon continued: both readings and Help's internet back"""
    dt = Desktop({"own": {"session": [MUTTER], "system": [LOGIN, NM]}, "mutter_ms": 120000, "logind_display": DISPLAY,
                  "idle_hint": False, "block_inhibited": "sleep", "nm_conn": 4})
    e, stopped, times = None, False, []

    def un(c):
        t = time.time()
        v = unavailable(c)
        times.append(time.time() - t)
        return v
    try:
        dt.daemons["system"].send_signal(signal.SIGSTOP)
        stopped = True
        e = Share(sensors=dict(SENSORS)).start()
        c = e.agreed()
        once = wait_for(lambda: "idle_only" not in un(c), 6)
        stale = wait_for(lambda: BOTH <= un(c), 15)
        t = time.time()
        h1 = c.call("help.check")["r"]["internet"]
        h1_s = time.time() - t
        t = time.time()
        h2 = c.call("help.check")["r"]["internet"]
        h2_s = time.time() - t
        dt.daemons["system"].send_signal(signal.SIGCONT)
        stopped = False
        back = wait_for(lambda: not BOTH & un(c), 20)
        net = wait_for(lambda: c.call("help.check")["r"]["internet"] == "yes", 20)
        c.close()
        ok = (bool(once) and bool(stale) and h1 == "unknown" and h1_s < 2.5 and h2 == "unknown" and h2_s < 0.5 and max(times) < 0.5
              and bool(back) and bool(net) and not started(dt))
        report("DK9", ok, f"idle read once {bool(once)}, then too old (both unavailable) {bool(stale)}; Help: {h1} in {h1_s:.2f} s, "
                          f"then {h2} in {h2_s:.2f} s; offer.get's longest of {len(times)} {max(times) * 1000:.0f} ms; continued: both known "
                          f"{bool(back)}, internet yes {bool(net)}; services started {started(dt)}")
    finally:
        if stopped:
            dt.daemons["system"].send_signal(signal.SIGCONT)
        if e:
            e.close()
        dt.close()


class XServer:
    """a private Xvfb with no window manager, and the case's own client on it: one window, the root's
    _NET_ACTIVE_WINDOW, the window's _NET_WM_STATE, XTest's key press (program-spec 88.6). The engine reads it only
    through DISPLAY, which the case sets (engtest drops the computer's own: RD-I4)"""

    def __init__(self):
        import ctypes
        self.c = ctypes
        self.x = ctypes.CDLL("libX11.so.6")
        self.xt = ctypes.CDLL("libXtst.so.6")
        vp, ul = ctypes.c_void_p, ctypes.c_ulong
        self.x.XOpenDisplay.restype = vp
        self.x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x.XDefaultRootWindow.restype = ul
        self.x.XDefaultRootWindow.argtypes = [vp]
        self.x.XCreateSimpleWindow.restype = ul
        self.x.XCreateSimpleWindow.argtypes = [vp, ul, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ul, ul]
        self.x.XInternAtom.restype = ul
        self.x.XInternAtom.argtypes = [vp, ctypes.c_char_p, ctypes.c_int]
        self.x.XChangeProperty.argtypes = [vp, ul, ul, ul, ctypes.c_int, ctypes.c_int, vp, ctypes.c_int]
        self.x.XDeleteProperty.argtypes = [vp, ul, ul]
        self.x.XSync.argtypes = [vp, ctypes.c_int]
        self.x.XKeysymToKeycode.restype = ctypes.c_ubyte
        self.x.XKeysymToKeycode.argtypes = [vp, ul]
        self.xt.XTestFakeKeyEvent.argtypes = [vp, ctypes.c_uint, ctypes.c_int, ul]
        n = 90
        while os.path.exists(f"/tmp/.X{n}-lock") or os.path.exists(f"/tmp/.X11-unix/X{n}"):
            n += 1
        self.display = f":{n}"
        self.d = tempdir("dn-dkx-")
        self.p = None
        self.start()

    def start(self):
        self.p = subprocess.Popen(["Xvfb", self.display, "-screen", "0", "640x480x24", "-nolisten", "tcp", "-noreset"],
                                  stdout=subprocess.DEVNULL, stderr=open(os.path.join(self.d, "xvfb.err"), "a"), start_new_session=True)
        self.dpy = wait_for(lambda: self.x.XOpenDisplay(self.display.encode()), 10)
        if not self.dpy:
            raise RuntimeError(f"Xvfb {self.display} did not start")
        self.root = self.x.XDefaultRootWindow(self.dpy)
        self.win = self.x.XCreateSimpleWindow(self.dpy, self.root, 0, 0, 100, 100, 0, 0, 0)
        self.a = {n: self.x.XInternAtom(self.dpy, n.encode(), 0) for n in ("_NET_ACTIVE_WINDOW", "_NET_WM_STATE", "_NET_WM_STATE_FULLSCREEN", "_NET_WM_STATE_MAXIMIZED_VERT")}
        self.x.XSync(self.dpy, 0)

    def put(self, w, name, type_, values):
        arr = (self.c.c_ulong * max(1, len(values)))(*values)
        self.x.XChangeProperty(self.dpy, w, self.a[name], type_, 32, 0, arr, len(values))
        self.x.XSync(self.dpy, 0)

    def active(self, w):
        """the root's _NET_ACTIVE_WINDOW: a window, 0, or None for no property"""
        if w is None:
            self.x.XDeleteProperty(self.dpy, self.root, self.a["_NET_ACTIVE_WINDOW"])
            self.x.XSync(self.dpy, 0)
        else:
            self.put(self.root, "_NET_ACTIVE_WINDOW", 33, [w])

    def full(self, on):
        self.put(self.win, "_NET_WM_STATE", 4, [self.a["_NET_WM_STATE_MAXIMIZED_VERT"]] + ([self.a["_NET_WM_STATE_FULLSCREEN"]] if on else []))

    def key(self):
        k = self.x.XKeysymToKeycode(self.dpy, 0x61)
        self.xt.XTestFakeKeyEvent(self.dpy, k, 1, 0)
        self.xt.XTestFakeKeyEvent(self.dpy, k, 0, 0)
        self.x.XSync(self.dpy, 0)

    def kill(self):
        """the server ends; the case's own connection is left (Xlib would end this program on its next call)"""
        self.dpy = None
        if self.p:
            self.p.terminate()
            try:
                self.p.wait(5)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait(5)

    def close(self):
        self.kill()


class XEnv:
    """the engine's X11 session for one case: DISPLAY the case's Xvfb, the rest as given; the old values back after"""

    def __init__(self, display, **kw):
        self.saved = {k: os.environ.get(k) for k in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE")}
        os.environ["DISPLAY"] = display
        for k in ("WAYLAND_DISPLAY", "XDG_SESSION_TYPE"):
            os.environ.pop(k, None)
        os.environ.update(kw)

    def close(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def xcase(values, body, **env):
    """the desktop's buses, a private Xvfb, then a sharing engine agreed to in its X11 session; body(dt, xs, e, c)"""
    dt = Desktop(values)
    xs = xe = e = None
    try:
        xs = XServer()
        xe = XEnv(xs.display, **env)
        e = Share(sensors=dict(SENSORS)).start()
        c = e.agreed()
        ok, detail = body(dt, xs, e, c)
        c.close()
        return ok, detail
    finally:
        if e:
            e.close()
        if xe:
            xe.close()
        if xs:
            xs.close()
        dt.close()


def idle_from_x():
    """88.2 (DK10, DK14): the idle time from the X server's IDLETIME, with no desktop service but logind saying "in use":
    the X server's time is the one read (third in the list, before logind); a key pressed through XTest brings it back"""
    def body(dt, xs, e, c):
        known = wait_for(lambda: "idle_only" not in unavailable(c), 8)
        set_ok = c.call("offer.set", {"idle_only": True, "idle_min": 1}).get("ok")
        s1 = why(e, ["idle"])                                   # Xvfb started a few seconds ago
        t2 = time.time()
        s2 = why(e, [], 80)                                     # a minute with no input (logind's 0 s would never give [])
        t2 = time.time() - t2
        xs.key()
        s3 = why(e, ["idle"])
        ok = bool(known) and set_ok and s1[0] and s2[0] and s3[0] and not started(dt)
        return ok, (f"known {bool(known)}; set {set_ok}; at first: {s1[1]}; after a minute with no input: {s2[1]} (after {t2:.0f} s of the 80); "
                    f"a key through XTest: {s3[1]}; services started {started(dt)}")
    return body


def dk10():
    report("DK10", *xcase({"own": {"system": [LOGIN]}, "logind_display": DISPLAY, "idle_hint": False}, idle_from_x()))


def dk14():
    """P158 (88.2; DK10's one failure in P157's Linux list, 12 Dec): DK10 with the X thread's first reading 6 s late
    (DN_TEST_X_LATE_MS, the engine's test switch, only with --test): the idle reading's first turn finds only logind
    ("in use") and keeps it; the X server's answer must take its place as soon as it comes, so after a minute with no
    input the engine says no idle condition, and a key brings it back. 0.1.112 kept logind for ever (never idle)"""
    report("DK14", *xcase({"own": {"system": [LOGIN]}, "logind_display": DISPLAY, "idle_hint": False}, idle_from_x(), DN_TEST_X_LATE_MS="6000"))


def dk11():
    """88.3: full screen from the X server alone: no _NET_ACTIVE_WINDOW unavailable; the active window without the
    full-screen state not full screen, with it full screen; an active window 0 unavailable again"""
    def body(dt, xs, e, c):
        time.sleep(4)
        none = "pause_full_screen" in unavailable(c)
        xs.active(xs.win)
        known = wait_for(lambda: "pause_full_screen" not in unavailable(c), 8)
        set_ok = c.call("offer.set", {"pause_full_screen": True}).get("ok")
        s1 = why(e, [])
        xs.full(True)
        s2 = why(e, ["full_screen"])
        xs.full(False)
        s3 = why(e, [])
        xs.active(0)
        gone = wait_for(lambda: "pause_full_screen" in unavailable(c), 8)
        ok = none and bool(known) and set_ok and s1[0] and s2[0] and s3[0] and bool(gone) and not started(dt)
        return ok, (f"no active window: unavailable {none}; active, not full: known {bool(known)}, set {set_ok}, {s1[1]}; full: {s2[1]}; "
                    f"not again: {s3[1]}; active 0: unavailable {bool(gone)}; services started {started(dt)}")
    report("DK11", *xcase({"own": {}}, body))


def dk12():
    """88.3's join and XR-I1: GNOME's inhibitor alone, the X server's full screen alone, both, neither; then engines with
    WAYLAND_DISPLAY set, or XDG_SESSION_TYPE wayland, never read the X server; one with XDG_SESSION_TYPE x11 does"""
    dt = Desktop({"own": {"session": [GNOME_SM]}, "gnome_inhibited": False})
    xs = None
    got, ok = [], True
    try:
        xs = XServer()
        xs.active(xs.win)
        for env, want_known in (({}, True), ({"WAYLAND_DISPLAY": "wayland-dk"}, False), ({"XDG_SESSION_TYPE": "wayland"}, False),
                                ({"XDG_SESSION_TYPE": "x11"}, True)):
            xe = XEnv(xs.display, **env)
            e = None
            try:
                e = Share(sensors=dict(SENSORS)).start()
                c = e.agreed()
                if not env:   # the join, in the plain X11 session
                    dt.set(gnome_inhibited=False)
                    xs.full(False)
                    wait_for(lambda: "pause_full_screen" not in unavailable(c), 8)
                    set_ok = c.call("offer.set", {"pause_full_screen": True}).get("ok")
                    steps = [("neither", False, False, []), ("GNOME alone", True, False, ["full_screen"]), ("X alone", False, True, ["full_screen"]),
                             ("both", True, True, ["full_screen"]), ("neither again", False, False, [])]
                    for name, g, xf, want in steps:
                        dt.set(gnome_inhibited=g)
                        xs.full(xf)
                        s = why(e, want)
                        got.append(f"{name}: {s[1]}")
                        ok = ok and s[0]
                    ok = ok and bool(set_ok)
                dt.drop("gnome_inhibited")   # no service answers: only the X server could make the readings known
                xs.full(True)
                if want_known:
                    k = bool(wait_for(lambda: not BOTH & unavailable(c), 8))
                else:
                    time.sleep(6)
                    k = not (BOTH <= unavailable(c))
                got.append(f"{env or 'X11'}: known {k} (wanted {want_known})")
                ok = ok and k == want_known
                dt.set(gnome_inhibited=False)
                c.close()
            finally:
                if e:
                    e.close()
                xe.close()
        ok = ok and not started(dt)
        report("DK12", ok, "; ".join(got) + f"; services started {started(dt)}")
    finally:
        if xs:
            xs.close()
        dt.close()


def dk13():
    """88.4, XR-I2: the X server stopped (SIGSTOP): the X thread waits, its answers go too old, both unknown, the channel
    never waits; continued: known again. The X server ended: the engine goes on, both unknown; a server back on the
    same display is read again within 80 s"""
    def body(dt, xs, e, c):
        xs.active(xs.win)
        known = wait_for(lambda: not BOTH & unavailable(c), 8)
        times = []

        def un():
            t = time.time()
            v = unavailable(c)
            times.append(time.time() - t)
            return v
        xs.p.send_signal(signal.SIGSTOP)
        try:
            stale = wait_for(lambda: BOTH <= un(), 15)
        finally:
            xs.p.send_signal(signal.SIGCONT)
        again = wait_for(lambda: not BOTH & un(), 15)   # 88.2: the X server's answer kept at once, the minute rule aside
        t0 = time.time()
        xs.kill()
        gone = wait_for(lambda: BOTH <= un(), 10)
        alive = e.p.poll() is None
        xs.start()
        xs.active(xs.win)
        back = wait_for(lambda: not BOTH & un(), 80)
        ok = bool(known) and bool(stale) and max(times) < 0.5 and bool(again) and bool(gone) and alive and bool(back) and e.p.poll() is None and not started(dt)
        return ok, (f"known {bool(known)}; stopped: both unknown {bool(stale)}; continued: known {bool(again)}; ended: both unknown {bool(gone)}, "
                    f"engine running {alive}; a server back: known {bool(back)} after {time.time() - t0:.0f} s; offer.get's longest of {len(times)} "
                    f"{max(times) * 1000:.0f} ms; services started {started(dt)}")
    report("DK13", *xcase({"own": {}}, body))


TESTS = {"DK1": dk1, "DK2": dk2, "DK3": dk3, "DK4": dk4, "DK5": dk5, "DK6": dk6, "DK7": dk7, "DK8": dk8, "DK9": dk9, "DK10": dk10, "DK11": dk11, "DK12": dk12, "DK13": dk13, "DK14": dk14}

if __name__ == "__main__":
    if not sys.platform.startswith("linux"):
        print("test_desktop.py is Linux's (program-spec 87); nothing run here")
        sys.exit(2)
    sys.exit(run(TESTS, sys.argv))
