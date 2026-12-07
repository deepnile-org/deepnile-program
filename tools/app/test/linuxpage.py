"""The Linux frame's test adapter (docs/program-spec.md 75): the frame's test hook (--test only), a page object with
the calls the Windows suite makes of Playwright's page (evaluate, click, the keyboard, the address), and the X server's
own input and geometry through libX11 and libXtst over ctypes, for the suite's Xvfb. Nothing here reaches a real
screen: the runner gives the suite a display of its own (run_shell_linux.sh)."""
import ctypes
import ctypes.util
import json
import os
import socket
import time

# ---------------------------------------------------------------- Xlib and XTest

_x11 = None
_xtst = None
Window = Atom = XTime = ctypes.c_ulong


class XAnyEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p), ("window", Window)]


class XMapRequestEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("parent", Window), ("window", Window)]


class XConfigureRequestEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("parent", Window), ("window", Window), ("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int),
                ("height", ctypes.c_int), ("border_width", ctypes.c_int), ("above", Window), ("detail", ctypes.c_int),
                ("value_mask", ctypes.c_ulong)]


class XClientMessageEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("window", Window), ("message_type", Atom), ("format", ctypes.c_int), ("l", ctypes.c_long * 5)]


class XButtonEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("window", Window), ("root", Window), ("subwindow", Window), ("time", XTime), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("x_root", ctypes.c_int), ("y_root", ctypes.c_int), ("state", ctypes.c_uint), ("button", ctypes.c_uint),
                ("same_screen", ctypes.c_int)]


class XMotionEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("window", Window), ("root", Window), ("subwindow", Window), ("time", XTime), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("x_root", ctypes.c_int), ("y_root", ctypes.c_int), ("state", ctypes.c_uint), ("is_hint", ctypes.c_char),
                ("same_screen", ctypes.c_int)]


class XDestroyWindowEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("event", Window), ("window", Window)]


class XSelectionEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("requestor", Window), ("selection", Atom), ("target", Atom), ("property", Atom), ("time", XTime)]


class XConfigureEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("event", Window), ("window", Window), ("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int),
                ("height", ctypes.c_int), ("border_width", ctypes.c_int), ("above", Window), ("override_redirect", ctypes.c_int)]


class XPropertyEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("window", Window), ("atom", Atom), ("time", XTime), ("state", ctypes.c_int)]


class XEvent(ctypes.Union):
    _fields_ = [("type", ctypes.c_int), ("xany", XAnyEvent), ("xmaprequest", XMapRequestEvent), ("xconfigurerequest", XConfigureRequestEvent),
                ("xconfigure", XConfigureEvent), ("xproperty", XPropertyEvent),
                ("xclient", XClientMessageEvent), ("xbutton", XButtonEvent), ("xmotion", XMotionEvent),
                ("xdestroywindow", XDestroyWindowEvent), ("xselection", XSelectionEvent), ("pad", ctypes.c_long * 24)]


class XImage(ctypes.Structure):
    _fields_ = [("width", ctypes.c_int), ("height", ctypes.c_int), ("xoffset", ctypes.c_int), ("format", ctypes.c_int),
                ("data", ctypes.c_void_p), ("byte_order", ctypes.c_int), ("bitmap_unit", ctypes.c_int), ("bitmap_bit_order", ctypes.c_int),
                ("bitmap_pad", ctypes.c_int), ("depth", ctypes.c_int), ("bytes_per_line", ctypes.c_int), ("bits_per_pixel", ctypes.c_int),
                ("red_mask", ctypes.c_ulong), ("green_mask", ctypes.c_ulong), ("blue_mask", ctypes.c_ulong), ("obdata", ctypes.c_void_p)]


class XWindowAttributes(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int), ("height", ctypes.c_int), ("border_width", ctypes.c_int),
                ("depth", ctypes.c_int), ("visual", ctypes.c_void_p), ("root", Window), ("klass", ctypes.c_int), ("bit_gravity", ctypes.c_int),
                ("win_gravity", ctypes.c_int), ("backing_store", ctypes.c_int), ("backing_planes", ctypes.c_ulong),
                ("backing_pixel", ctypes.c_ulong), ("save_under", ctypes.c_int), ("colormap", ctypes.c_ulong), ("map_installed", ctypes.c_int),
                ("map_state", ctypes.c_int), ("all_event_masks", ctypes.c_long), ("your_event_mask", ctypes.c_long),
                ("do_not_propagate_mask", ctypes.c_long), ("override_redirect", ctypes.c_int), ("screen", ctypes.c_void_p)]


class XWindowChanges(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int), ("height", ctypes.c_int), ("border_width", ctypes.c_int),
                ("sibling", Window), ("stack_mode", ctypes.c_int)]


ERRFN = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)


def xlib():
    """libX11 and libXtst with the prototypes the suite and its window manager use"""
    global _x11, _xtst
    if _x11:
        return _x11, _xtst
    x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    t = ctypes.CDLL(ctypes.util.find_library("Xtst") or "libXtst.so.6")
    P, U, I, L = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long
    sig = {
        "XOpenDisplay": (P, [ctypes.c_char_p]), "XCloseDisplay": (I, [P]), "XDefaultRootWindow": (U, [P]),
        "XDefaultScreen": (I, [P]), "XDisplayWidth": (I, [P, I]), "XDisplayHeight": (I, [P, I]),
        "XInternAtom": (U, [P, ctypes.c_char_p, I]), "XSelectInput": (I, [P, U, L]), "XNextEvent": (I, [P, ctypes.POINTER(XEvent)]),
        "XPending": (I, [P]), "XMapWindow": (I, [P, U]), "XUnmapWindow": (I, [P, U]), "XRaiseWindow": (I, [P, U]),
        "XMoveWindow": (I, [P, U, I, I]), "XMoveResizeWindow": (I, [P, U, I, I, ctypes.c_uint, ctypes.c_uint]),
        "XConfigureWindow": (I, [P, U, ctypes.c_uint, ctypes.POINTER(XWindowChanges)]),
        "XChangeProperty": (I, [P, U, U, U, I, I, P, I]), "XDeleteProperty": (I, [P, U, U]),
        "XGetGeometry": (I, [P, U, ctypes.POINTER(U), ctypes.POINTER(I), ctypes.POINTER(I), ctypes.POINTER(ctypes.c_uint),
                             ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)]),
        "XTranslateCoordinates": (I, [P, U, U, I, I, ctypes.POINTER(I), ctypes.POINTER(I), ctypes.POINTER(U)]),
        "XSendEvent": (I, [P, U, I, L, ctypes.POINTER(XEvent)]),
        "XGrabPointer": (I, [P, U, I, ctypes.c_uint, I, I, U, U, U]), "XUngrabPointer": (I, [P, U]),
        "XSetInputFocus": (I, [P, U, I, U]), "XCreateSimpleWindow": (U, [P, U, I, I, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, U, U]),
        "XSync": (I, [P, I]), "XFlush": (I, [P]), "XSetErrorHandler": (P, [ERRFN]),
        "XStringToKeysym": (U, [ctypes.c_char_p]), "XKeysymToKeycode": (ctypes.c_ubyte, [P, U]),
        "XQueryPointer": (I, [P, U, ctypes.POINTER(U), ctypes.POINTER(U), ctypes.POINTER(I), ctypes.POINTER(I), ctypes.POINTER(I),
                              ctypes.POINTER(I), ctypes.POINTER(ctypes.c_uint)]),
        "XGetWindowProperty": (I, [P, U, U, L, L, I, U, ctypes.POINTER(U), ctypes.POINTER(I), ctypes.POINTER(ctypes.c_ulong),
                                   ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p)]),
        "XGetAtomName": (ctypes.c_void_p, [P, U]), "XFree": (I, [ctypes.c_void_p]),
        "XConvertSelection": (I, [P, U, U, U, U, U]), "XSetSelectionOwner": (I, [P, U, U, U]), "XGetSelectionOwner": (U, [P, U]),
        "XCheckTypedWindowEvent": (I, [P, U, I, ctypes.POINTER(XEvent)]),
        "XGetImage": (ctypes.c_void_p, [P, U, I, I, ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, I]),
        "XQueryTree": (I, [P, U, ctypes.POINTER(U), ctypes.POINTER(U), ctypes.POINTER(ctypes.POINTER(U)), ctypes.POINTER(ctypes.c_uint)]),
        "XGetWindowAttributes": (I, [P, U, ctypes.c_void_p]),
        "XFreePixmap": (I, [P, U]),
    }
    for n, (r, a) in sig.items():
        f = getattr(x, n)
        f.restype, f.argtypes = r, a
    for n, a in {"XTestFakeKeyEvent": [P, ctypes.c_uint, I, U], "XTestFakeButtonEvent": [P, ctypes.c_uint, I, U],
                 "XTestFakeMotionEvent": [P, I, I, I, U]}.items():
        f = getattr(t, n)
        f.restype, f.argtypes = I, a
    _x11, _xtst = x, t
    return x, t


_keep = []


def quiet_errors(x, log=None):
    """an X error (a window gone between two calls) is said, never the end of the process"""
    def on(_d, e):
        if log:   # XErrorEvent: type, display, resourceid, serial, then error_code and request_code at bytes 32 and 33
            b = ctypes.cast(e, ctypes.POINTER(ctypes.c_ubyte * 40)).contents
            log("x-error", code=b[32], request=b[33])
        return 0
    cb = ERRFN(on)
    _keep.append(cb)
    x.XSetErrorHandler(cb)


class X:
    """the suite's own client of its Xvfb: the real pointer and keyboard (XTest) and the windows' places"""
    def __init__(self):
        self.x, self.t = xlib()
        name = os.environ.get("DN_X_DISPLAY") or os.environ.get("DISPLAY") or ""
        self.d = self.x.XOpenDisplay(name.encode()) if name else None   # the suite's own display, never a default
        if not self.d:
            raise RuntimeError("no X display (the runner's Xvfb)")
        quiet_errors(self.x)
        self.root = self.x.XDefaultRootWindow(self.d)
        scr = self.x.XDefaultScreen(self.d)
        self.size = (self.x.XDisplayWidth(self.d, scr), self.x.XDisplayHeight(self.d, scr))

    def atom(self, name):
        return self.x.XInternAtom(self.d, name.encode(), 0)

    def sync(self):
        self.x.XSync(self.d, 0)

    def move(self, x, y):
        self.t.XTestFakeMotionEvent(self.d, -1, int(x), int(y), 0)
        self.sync()

    def button(self, b, down):
        self.t.XTestFakeButtonEvent(self.d, b, 1 if down else 0, 0)
        self.sync()

    def click(self, x, y, b=1, n=1):
        self.move(x, y)
        time.sleep(0.05)
        for i in range(n):
            self.button(b, True)
            time.sleep(0.03)
            self.button(b, False)
            time.sleep(0.06)

    def drag(self, x, y, dx, dy, steps=12, b=1):
        """a press, a move by (dx, dy) in steps, the release: as a hand does it"""
        self.move(x, y)
        time.sleep(0.08)
        self.button(b, True)
        time.sleep(0.15)
        for i in range(1, steps + 1):
            self.move(x + dx * i / steps, y + dy * i / steps)
            time.sleep(0.03)
        time.sleep(0.15)
        self.button(b, False)
        time.sleep(0.3)

    def keycode(self, name):
        ks = self.x.XStringToKeysym(name.encode())
        if not ks:
            raise ValueError(name)
        return self.x.XKeysymToKeycode(self.d, ks)

    def key(self, combo):
        """'Tab', 'F5', 'Control+r', 'Control+Shift+equal'"""
        names = {"Control": "Control_L", "Shift": "Shift_L", "Alt": "Alt_L"}
        parts = [names.get(p, p) for p in combo.split("+")]
        codes = [self.keycode(p) for p in parts]
        for c in codes:
            self.t.XTestFakeKeyEvent(self.d, c, 1, 0)
            self.sync()
            time.sleep(0.01)
        for c in reversed(codes):
            self.t.XTestFakeKeyEvent(self.d, c, 0, 0)
            self.sync()
            time.sleep(0.01)
        time.sleep(0.05)

    def hold(self, name, down):
        self.t.XTestFakeKeyEvent(self.d, self.keycode({"Control": "Control_L"}.get(name, name)), 1 if down else 0, 0)
        self.sync()

    def geometry(self, xid):
        """the window's place on the screen and its size: (x, y, w, h), or None"""
        root, gx, gy = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_int()
        w, h, bw, dp = ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint()
        if not self.x.XGetGeometry(self.d, xid, ctypes.byref(root), ctypes.byref(gx), ctypes.byref(gy), ctypes.byref(w), ctypes.byref(h),
                                   ctypes.byref(bw), ctypes.byref(dp)):
            return None
        rx, ry, child = ctypes.c_int(), ctypes.c_int(), ctypes.c_ulong()
        self.x.XTranslateCoordinates(self.d, xid, self.root, 0, 0, ctypes.byref(rx), ctypes.byref(ry), ctypes.byref(child))
        return (rx.value, ry.value, w.value, h.value)

    def activate(self, xid):
        """_NET_ACTIVE_WINDOW from a pager or a taskbar (source 2): what a click on the desktop's list of windows sends"""
        self.root_message(xid, "_NET_ACTIVE_WINDOW", [2, 0, 0])

    def root_message(self, xid, kind, longs):
        """a client message to the window manager (sent to the root, as EWMH asks)"""
        ev = XEvent()
        ev.xclient.type = 33
        ev.xclient.send_event = 1
        ev.xclient.window = xid
        ev.xclient.message_type = self.atom(kind)
        ev.xclient.format = 32
        for i, v in enumerate(longs[:5]):
            ev.xclient.l[i] = v
        self.x.XSendEvent(self.d, self.root, 0, (1 << 20) | (1 << 19), ctypes.byref(ev))
        self.sync()

    def compositor(self, on):
        """fake_wm's compositor part on or off (GTK draws its shadow only under one: program-spec 80.1)"""
        self.root_message(self.root, "_DN_COMPOSITOR", [1 if on else 0])
        time.sleep(0.5)

    def prop(self, xid, name, kind=0):
        """a window's property as a list of 32-bit values (CARDINAL, ATOM...), or bytes for an 8-bit one; None when absent"""
        typ, fmt, n, after, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        r = self.x.XGetWindowProperty(self.d, xid, self.atom(name), 0, 1 << 20, 0, kind, ctypes.byref(typ), ctypes.byref(fmt),
                                      ctypes.byref(n), ctypes.byref(after), ctypes.byref(data))
        if r != 0 or not data.value or not typ.value:
            return None
        try:
            if fmt.value == 32:
                return list(ctypes.cast(data, ctypes.POINTER(ctypes.c_long * n.value)).contents)
            if fmt.value == 8:
                return ctypes.string_at(data, n.value)
            return None
        finally:
            self.x.XFree(data)

    def set_workarea(self, rect):
        """_NET_WORKAREA on the root for one desktop, (x, y, w, h), as a desktop's window manager sets it around its
        panels (program-spec 113, SHL18); None removes it"""
        a = self.atom("_NET_WORKAREA")
        if rect is None:
            self.x.XDeleteProperty(self.d, self.root, a)
        else:
            arr = (ctypes.c_long * 4)(*rect)
            self.x.XChangeProperty(self.d, self.root, a, 6, 32, 0, ctypes.cast(arr, ctypes.c_void_p), 4)   # CARDINAL, replace
        self.sync()

    def frame_extents(self, xid):
        """GTK's shadow around its window (_GTK_FRAME_EXTENTS: left, right, top, bottom); zeros when it draws none"""
        v = self.prop(xid, "_GTK_FRAME_EXTENTS")
        return tuple(v[:4]) if v and len(v) >= 4 else (0, 0, 0, 0)

    def content(self, xid):
        """the window's own rectangle on the screen, without GTK's shadow: (x, y, w, h)"""
        g = self.geometry(xid)
        if not g:
            return None
        l, r, t, b = self.frame_extents(xid)
        return (g[0] + l, g[1] + t, g[2] - l - r, g[3] - t - b)

    def atom_name(self, a):
        p = self.x.XGetAtomName(self.d, a)
        if not p:
            return str(a)
        try:
            return ctypes.string_at(p).decode()
        finally:
            self.x.XFree(p)

    # ---- the clipboard, read and taken by the suite's own client (program-spec 80.5)
    def _clip_window(self):
        if not getattr(self, "_cw", 0):
            self._cw = self.x.XCreateSimpleWindow(self.d, self.root, -10, -10, 1, 1, 0, 0, 0)
            self.sync()
        return self._cw

    def clipboard(self, target, timeout=3.0):
        """the CLIPBOARD's content as the target names it (bytes), or None (no owner, or the owner refused it)"""
        w = self._clip_window()
        prop = self.atom("DN_CLIP")
        self.x.XConvertSelection(self.d, self.atom("CLIPBOARD"), self.atom(target), prop, w, 0)
        self.sync()
        ev = XEvent()
        t0 = time.time()
        self.clip_status = "timeout"
        while time.time() - t0 < timeout:
            if self.x.XCheckTypedWindowEvent(self.d, w, 31, ctypes.byref(ev)):   # SelectionNotify
                if ev.xselection.target != self.atom(target):
                    continue                                    # an earlier request's late answer
                if not ev.xselection.property:
                    self.clip_status = "refused"
                    return None
                self.clip_status = "ok"
                typ, fmt, n, after, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
                self.x.XGetWindowProperty(self.d, w, prop, 0, 1 << 22, 1, 0, ctypes.byref(typ), ctypes.byref(fmt), ctypes.byref(n),
                                          ctypes.byref(after), ctypes.byref(data))
                if not data.value:
                    return b""
                try:
                    if fmt.value == 32:
                        return [int(v) for v in ctypes.cast(data, ctypes.POINTER(ctypes.c_long * n.value)).contents]
                    return ctypes.string_at(data, n.value * (fmt.value // 8))
                finally:
                    self.x.XFree(data)
            time.sleep(0.02)
        return None

    def clipboard_targets(self):
        v = self.clipboard("TARGETS")
        return [self.atom_name(a) for a in v] if isinstance(v, list) else []

    def clipboard_owner(self):
        return self.x.XGetSelectionOwner(self.d, self.atom("CLIPBOARD"))

    def clipboard_take(self):
        """the suite copies something of its own over the clipboard (it owns it from now; it serves nothing)"""
        w = self._clip_window()
        self.x.XSetSelectionOwner(self.d, self.atom("CLIPBOARD"), w, 0)
        self.sync()
        return self.clipboard_owner() == w

    # ---- the windows' own pixels, from the run's compositor (fake_wm redirects every window: program-spec 80.13)
    def pixels(self, xid):
        """(w, h, BGRA bytes) of a window as GTK drew it, its shadow's alpha kept; None without the compositor"""
        comp = composite_lib()
        attrs = XWindowAttributes()
        if not comp or not self.x.XGetWindowAttributes(self.d, xid, ctypes.byref(attrs)) or attrs.map_state != 2:
            return None
        pm = comp.XCompositeNameWindowPixmap(self.d, xid)
        self.sync()
        if not pm:
            return None
        try:
            img = self.x.XGetImage(self.d, pm, 0, 0, attrs.width, attrs.height, 0xFFFFFFFF, 2)   # ZPixmap
            if not img:
                return None
            im = ctypes.cast(img, ctypes.POINTER(XImage)).contents
            w, h, bpl, depth = im.width, im.height, im.bytes_per_line, im.depth   # read before the image is freed
            raw = ctypes.string_at(im.data, bpl * h)
            self.x.XFree(im.data)
            self.x.XFree(img)
            rows = b"".join(raw[y * bpl:y * bpl + w * 4] for y in range(h))
            if depth != 32:   # no alpha of its own: opaque
                rows = bytes(b for i in range(0, len(rows), 4) for b in (rows[i], rows[i + 1], rows[i + 2], 255))
            return w, h, rows, attrs.depth
        finally:
            self.x.XFreePixmap(self.d, pm)


_comp = None


def composite_lib():
    global _comp
    if _comp is None:
        try:
            c = ctypes.CDLL(ctypes.util.find_library("Xcomposite") or "libXcomposite.so.1")
            c.XCompositeNameWindowPixmap.restype = ctypes.c_ulong
            c.XCompositeNameWindowPixmap.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            c.XCompositeRedirectSubwindows.restype = None
            c.XCompositeRedirectSubwindows.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int]
            c.XCompositeUnredirectSubwindows.restype = None
            c.XCompositeUnredirectSubwindows.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int]
            _comp = c
        except OSError:
            _comp = False
    return _comp


def write_png(path, w, h, rgba):
    """a PNG of RGBA rows (the standard library's zlib only)"""
    import struct
    import zlib

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def compose(layers, size, ground=(0x6B, 0x75, 0x82)):
    """windows (x, y, w, h, BGRA rows with straight-or-premultiplied alpha as X gives it) laid over a plain desktop colour,
    in order: what a compositor shows. Returns RGBA rows of `size`."""
    W, H = size
    out = bytearray(bytes(ground) + b"\xff") * (W * H)
    for (x0, y0, w, h, bgra) in layers:
        for y in range(h):
            Y = y0 + y
            if Y < 0 or Y >= H:
                continue
            for x in range(w):
                X = x0 + x
                if X < 0 or X >= W:
                    continue
                i = (y * w + x) * 4
                b, g, r, a = bgra[i], bgra[i + 1], bgra[i + 2], bgra[i + 3]
                if a == 0:
                    continue
                o = (Y * W + X) * 4
                # X's ARGB visuals hold premultiplied colour (Render's convention): over = src + dst * (1 - a)
                k = 255 - a
                out[o] = min(255, r + out[o] * k // 255)
                out[o + 1] = min(255, g + out[o + 1] * k // 255)
                out[o + 2] = min(255, b + out[o + 2] * k // 255)
    return bytes(out)


# ---------------------------------------------------------------- the frame's hook

class Hook:
    def __init__(self, data, timeout=20):
        path = os.path.join(data, "run", "shell-test.sock")
        t0 = time.time()
        while True:
            try:
                self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.s.connect(path)
                break
            except OSError:
                self.s.close()
                if time.time() - t0 > timeout:
                    raise TimeoutError("no test hook at " + path)
                time.sleep(0.1)
        self.buf = b""
        self.n = 0

    def ask(self, req, timeout=20):
        self.n += 1
        req = dict(req, id=self.n)
        self.s.sendall((json.dumps(req) + "\n").encode())
        t0 = time.time()
        while True:
            k = self.buf.find(b"\n")
            if k >= 0:
                line, self.buf = self.buf[:k], self.buf[k + 1:]
                m = json.loads(line)
                if m.get("id") == self.n:
                    if not m.get("ok"):
                        raise RuntimeError(m.get("err"))
                    return m.get("r")
                continue
            self.s.settimeout(max(0.05, timeout - (time.time() - t0)))
            try:
                got = self.s.recv(1 << 20)
            except socket.timeout:
                raise TimeoutError(json.dumps(req)[:200])
            if not got:
                raise ConnectionError("the hook closed")
            self.buf += got

    def js(self, body, timeout=20):
        return self.ask({"js": body}, timeout)

    def window(self):
        return self.ask({"do": "window"})

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


class Keyboard:
    def __init__(self, x):
        self.x = x

    def press(self, key):
        self.x.key(key)


class Page:
    """what the Windows suite asks of Playwright's page, over the hook"""
    def __init__(self, hook, x):
        self.h = hook
        self.keyboard = Keyboard(x)

    def evaluate(self, expr, arg=None, timeout=20):
        """an expression, or a function (called, its promise awaited), as Playwright's evaluate; with ARG the function is
        called with it, given as JSON, never as code (program-spec 123: the models' window cases, MD18's dial)"""
        call = "__f()" if arg is None else "__f(" + json.dumps(arg) + ")"
        body = "const __f = (" + expr + ");\nreturn (typeof __f === 'function') ? await " + call + " : await __f;"
        return self.h.js(body, timeout)

    def click(self, sel):
        s = json.dumps(sel)
        return self.h.js(f"const e = document.querySelector({s}); if (!e) throw new Error('no element ' + {s}); e.click(); return true;")

    def rect(self, sel):
        s = json.dumps(sel)
        return self.h.js(f"const e = document.querySelector({s}); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height];")

    def wait_for_timeout(self, ms):
        time.sleep(ms / 1000)

    @property
    def url(self):
        return self.h.window()["uri"]
