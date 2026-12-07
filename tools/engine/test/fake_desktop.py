#!/usr/bin/env python3
# fake_desktop.py: the desktop services program-spec 87 reads, for test_desktop.py alone (round P76). It is not a
# desktop: it answers the few calls 87.2-87.4 make, on a bus the case started itself (never the computer's own, RD-I4).
#   python3 fake_desktop.py ADDRESS ROLE VALUES LOG
# ADDRESS  the private bus (dbus-daemon --print-address)
# ROLE     session (Mutter's IdleMonitor, ScreenSaver, GNOME's SessionManager, PowerManagement.Inhibit) or system
#          (logind, NetworkManager, systemd-networkd)
# VALUES   a JSON file read again at every call, so a case changes an answer by writing it:
#          "own": {"session": [names], "system": [names]}  the names this fake owns on its bus (read once, at the start)
#          session: mutter_ms, screensaver_ms, gnome_inhibited, pm_inhibit
#          system:  logind_display [id, path], idle_hint, idle_since_us, block_inhibited, nm_conn, nm_state, networkd
#          a key that is missing makes that call fail (an error reply); a string where a number or a flag is wanted is
#          given back as a string (a reply of the wrong type); "slow_s": N answers every call N seconds late
# LOG      one line a call: "<time> <role> <what was asked>"; "ready" once the names are owned
import json
import sys
import time

import dbus
import dbus.bus
import dbus.exceptions
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

ADDR, ROLE, VALUES, LOG = sys.argv[1:5]
SESSION_PATH = "/org/freedesktop/login1/session/_32"


def values():
    try:
        with open(VALUES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def log(line):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.time():.3f} {ROLE} {line}\n")


def fail(what):
    return dbus.exceptions.DBusException(f"fake_desktop: no answer for {what}", name="org.freedesktop.DBus.Error.Failed")


def answer(key, kind):
    v = values()
    if v.get("slow_s"):
        time.sleep(float(v["slow_s"]))
    if key not in v:
        raise fail(key)
    x = v[key]
    if isinstance(x, str) and kind is not dbus.String:
        return dbus.String(x)   # the wrong type, on purpose
    if kind is dbus.Struct:
        return dbus.Struct((dbus.String(x[0]), dbus.ObjectPath(x[1])), signature="so")
    return kind(x)


class Props(dbus.service.Object):
    """an object with org.freedesktop.DBus.Properties' Get over a table {(interface, property): (key, kind)}"""
    TABLE = {}

    def __init__(self, bus, path):
        super().__init__(bus, path)
        self.path = path

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="ss", out_signature="v")
    def Get(self, iface, prop):
        log(f"Get {self.path} {iface} {prop}")
        if (str(iface), str(prop)) not in self.TABLE:
            raise dbus.exceptions.DBusException(f"no property {iface}.{prop}", name="org.freedesktop.DBus.Error.UnknownProperty")
        key, kind = self.TABLE[(str(iface), str(prop))]
        return answer(key, kind)


class Mutter(Props):
    @dbus.service.method("org.gnome.Mutter.IdleMonitor", in_signature="", out_signature="t")
    def GetIdletime(self):
        log("GetIdletime")
        return answer("mutter_ms", dbus.UInt64)


class ScreenSaver(Props):
    @dbus.service.method("org.freedesktop.ScreenSaver", in_signature="", out_signature="u")
    def GetSessionIdleTime(self):
        log("GetSessionIdleTime")
        return answer("screensaver_ms", dbus.UInt32)


class GnomeSession(Props):
    @dbus.service.method("org.gnome.SessionManager", in_signature="u", out_signature="b")
    def IsInhibited(self, flags):
        log(f"IsInhibited {int(flags)}")
        on = answer("gnome_inhibited", dbus.Boolean)
        return dbus.Boolean(bool(on) and (int(flags) & 8) != 0)


class PowerInhibit(Props):
    @dbus.service.method("org.freedesktop.PowerManagement.Inhibit", in_signature="", out_signature="b")
    def HasInhibit(self):
        log("HasInhibit")
        return answer("pm_inhibit", dbus.Boolean)


class LoginUser(Props):
    TABLE = {("org.freedesktop.login1.User", "Display"): ("logind_display", dbus.Struct)}


class LoginSession(Props):
    TABLE = {("org.freedesktop.login1.Session", "IdleHint"): ("idle_hint", dbus.Boolean),
             ("org.freedesktop.login1.Session", "IdleSinceHint"): ("idle_since_us", dbus.UInt64)}


class LoginManager(Props):
    TABLE = {("org.freedesktop.login1.Manager", "BlockInhibited"): ("block_inhibited", dbus.String)}


class NetworkManager(Props):
    TABLE = {("org.freedesktop.NetworkManager", "Connectivity"): ("nm_conn", dbus.UInt32),
             ("org.freedesktop.NetworkManager", "State"): ("nm_state", dbus.UInt32)}


class Networkd(Props):
    TABLE = {("org.freedesktop.network1.Manager", "OnlineState"): ("networkd", dbus.String)}


def main():
    DBusGMainLoop(set_as_default=True)
    bus = dbus.bus.BusConnection(ADDR)
    if ROLE == "session":
        objs = [Mutter(bus, "/org/gnome/Mutter/IdleMonitor/Core"), ScreenSaver(bus, "/org/freedesktop/ScreenSaver"),
                GnomeSession(bus, "/org/gnome/SessionManager"), PowerInhibit(bus, "/org/freedesktop/PowerManagement/Inhibit")]
    else:
        objs = [LoginUser(bus, "/org/freedesktop/login1/user/self"), LoginSession(bus, SESSION_PATH),
                LoginManager(bus, "/org/freedesktop/login1"), NetworkManager(bus, "/org/freedesktop/NetworkManager"),
                Networkd(bus, "/org/freedesktop/network1")]
    names = [dbus.service.BusName(n, bus, do_not_queue=True) for n in values().get("own", {}).get(ROLE, [])]
    log("ready " + " ".join(n.get_name() for n in names))
    try:
        GLib.MainLoop().run()
    finally:
        del objs, names


if __name__ == "__main__":
    main()
