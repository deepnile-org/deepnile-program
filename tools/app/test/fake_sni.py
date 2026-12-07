#!/usr/bin/env python3
"""The suite's own StatusNotifierWatcher (docs/program-spec.md 80.13), as fake_wm.py is its window manager: on the run's
own D-Bus daemon only (run_shell_linux.sh: a config with no service folder, nothing activatable), never on a user's
session bus. It owns org.kde.StatusNotifierWatcher, takes RegisterStatusNotifierItem and RegisterStatusNotifierHost,
says IsStatusNotifierHostRegistered (true with --host), follows each item's owner and logs each step as a JSON line.
With --menu it acts as Ubuntu's AppIndicator extension does (program-spec 106, P103c's third run): a second after an
item registers, it reads the item's Id and Menu, and drops an item without both (a Menu of /NO_DBUSMENU counts as
none), sending StatusNotifierItemUnregistered with <unique name>@<path>, as that watcher writes ids; and it logs each
menu's LayoutUpdated (its revision, parent and sender: program-spec 122.2). With --drop it drops every item that way,
whatever it has.

    python3 fake_sni.py BUS_ADDRESS LOG [--host] [--menu | --drop]
"""
import json
import sys
import time

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

W = "org.kde.StatusNotifierWatcher"
ADDR, LOGF = sys.argv[1], sys.argv[2]
HOST = "--host" in sys.argv
MENU = "--menu" in sys.argv
DROP = "--drop" in sys.argv
LOG = open(LOGF, "a", encoding="utf-8")


def log(ev, **k):
    LOG.write(json.dumps(dict(k, ev=ev, t=round(time.time(), 3))) + "\n")
    LOG.flush()


DBusGMainLoop(set_as_default=True)
bus = dbus.bus.BusConnection(ADDR)


class Watcher(dbus.service.Object):
    def __init__(self):
        super().__init__(bus, "/StatusNotifierWatcher")
        self.items = []
        self.host = HOST
        self.follows = {}

    @dbus.service.method(W, in_signature="s", out_signature="", sender_keyword="sender")
    def RegisterStatusNotifierItem(self, service, sender=None):
        name = service if not service.startswith("/") else sender
        path = service if service.startswith("/") else "/StatusNotifierItem"
        key = f"{name}{path}"
        if key not in self.items:
            self.items.append(key)
        log("item-registered", service=str(service), sender=str(sender))
        self.StatusNotifierItemRegistered(key)
        if MENU or DROP:
            GLib.timeout_add(1000, self._check, key, str(name), path, str(sender))
        if name not in self.follows:
            def gone(owner, name=name, key=key):
                if owner:
                    return
                if key in self.items:
                    self.items.remove(key)
                    log("item-gone", service=str(name))
                    self.StatusNotifierItemUnregistered(key)
            self.follows[name] = bus.watch_name_owner(name, gone)

    def _check(self, key, name, path, sender):
        """--menu: Ubuntu's needed properties (Id and Menu); --drop: none kept"""
        got = {}
        try:
            o = bus.get_object(name, path, introspect=False)
            got = {k: str(v) for k, v in o.GetAll("org.kde.StatusNotifierItem", dbus_interface=dbus.PROPERTIES_IFACE).items() if k in ("Id", "Menu")}
        except dbus.DBusException as e:
            got = {"error": e.get_dbus_name()}
        keep = not DROP and bool(got.get("Id")) and got.get("Menu", "/NO_DBUSMENU") not in ("", "/", "/NO_DBUSMENU")
        log("item-checked", service=name, read=got, kept=keep)
        if not keep and key in self.items:
            self.items.remove(key)
            self.StatusNotifierItemUnregistered(f"{sender}@{path}")
        return False

    @dbus.service.method(W, in_signature="s", out_signature="", sender_keyword="sender")
    def RegisterStatusNotifierHost(self, service, sender=None):
        self.host = True
        log("host-registered", service=str(service))
        self.StatusNotifierHostRegistered()

    @dbus.service.signal(W, signature="s")
    def StatusNotifierItemRegistered(self, service):
        pass

    @dbus.service.signal(W, signature="s")
    def StatusNotifierItemUnregistered(self, service):
        pass

    @dbus.service.signal(W, signature="")
    def StatusNotifierHostRegistered(self):
        pass

    @dbus.service.signal(W, signature="")
    def StatusNotifierHostUnregistered(self):
        pass

    def _props(self):
        return {"RegisteredStatusNotifierItems": dbus.Array(self.items, signature="s"),
                "IsStatusNotifierHostRegistered": dbus.Boolean(self.host), "ProtocolVersion": dbus.Int32(0)}

    @dbus.service.method(dbus.PROPERTIES_IFACE, in_signature="ss", out_signature="v")
    def Get(self, iface, prop):
        log("get", prop=str(prop))
        return self._props()[prop]

    @dbus.service.method(dbus.PROPERTIES_IFACE, in_signature="s", out_signature="a{sv}")
    def GetAll(self, iface):
        return self._props()


def layout_updated(revision, parent, sender=None, path=None):
    log("layout-updated", revision=int(revision), parent=int(parent), sender=str(sender), path=str(path))


if MENU:
    bus.add_signal_receiver(layout_updated, signal_name="LayoutUpdated", dbus_interface="com.canonical.dbusmenu",
                            sender_keyword="sender", path_keyword="path")
name = dbus.service.BusName(W, bus, do_not_queue=True)
watcher = Watcher()
log("ready", host=HOST, menu=MENU, drop=DROP, unique=str(bus.get_unique_name()))
GLib.MainLoop().run()
