#!/usr/bin/env python3
"""The smallest EWMH window manager the Linux frame's suite needs (docs/program-spec.md 75), as the network's fake
Secret Service is for the keys: on the suite's own Xvfb only (run_shell_linux.sh). It maps and focuses what asks to be
mapped, applies a client's configure requests, and takes _NET_WM_STATE (maximized, hidden), WM_CHANGE_STATE (minimize),
_NET_ACTIVE_WINDOW, _NET_WM_MOVERESIZE (the move and the eight edges, followed with the pointer until its release) and
_GTK_SHOW_WINDOW_MENU. Each message it takes is a JSON line in its log, for the cases to read. As ICCCM 4.1.5 asks, a
configure request that changes nothing is answered with a synthetic ConfigureNotify (GDK counts its resizes by their
answers: unanswered, it took no later size from the manager: P67's second run). It lists _NET_WORKAREA among what it
supports, as every desktop's manager does (GDK reads the work area only then), and sets none itself: a case sets it on
the root when it wants a panel's work area (SHL18, program-spec 113).

Its compositor's part (program-spec 80.13), on unless DN_NO_COMPOSITOR is set: it owns _NET_WM_CM_S0, lists
_GTK_FRAME_EXTENTS among what it supports, and redirects every window off the screen (Composite's manual mode), so GTK
draws its client-side shadow and corners as under a desktop's compositor and the suite can read each window's own
pixels with their alpha. A client message _DN_COMPOSITOR (l[0] 0 or 1) turns it off and on. As mutter and KWin do, it
keeps a window's frame (its geometry less the _GTK_FRAME_EXTENTS it gives, its shadow) as the size to restore, and when
a mapped window changes its extents after its map (GTK's shadow comes and goes with the maximized state) it resizes the
window so that its frame stays where it was.

    python3 fake_wm.py LOG
"""
import ctypes
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from linuxpage import XEvent, XWindowChanges, composite_lib, quiet_errors, xlib  # noqa: E402

MAP_REQUEST, CONFIGURE_REQUEST, CLIENT_MESSAGE, MOTION, RELEASE, DESTROY, PROPERTY = 20, 23, 33, 6, 5, 17, 28
CONFIGURE_NOTIFY, STRUCTURE_NOTIFY, PROPERTY_CHANGE = 22, 1 << 17, 1 << 22
SUBSTRUCTURE_REDIRECT, SUBSTRUCTURE_NOTIFY = 1 << 20, 1 << 19
BUTTON_RELEASE_MASK, POINTER_MOTION_MASK = 1 << 3, 1 << 6
XA_ATOM, XA_WINDOW, XA_CARDINAL = 4, 33, 6
LOG = open(sys.argv[1], "a", encoding="utf-8")


def log(ev, **k):
    LOG.write(json.dumps(dict(k, ev=ev, t=round(time.time(), 3))) + "\n")
    LOG.flush()


x, _t = xlib()
quiet_errors(x, log)
d = x.XOpenDisplay(None)
if not d:
    log("no-display")
    sys.exit(2)
root = x.XDefaultRootWindow(d)
scr = x.XDefaultScreen(d)
SW, SH = x.XDisplayWidth(d, scr), x.XDisplayHeight(d, scr)
A = {}


def atom(n):
    if n not in A:
        A[n] = x.XInternAtom(d, n.encode(), 0)
    return A[n]


NAMES = ["_NET_SUPPORTED", "_NET_SUPPORTING_WM_CHECK", "_NET_WM_NAME", "_NET_WM_STATE", "_NET_WM_STATE_MAXIMIZED_VERT",
         "_NET_WM_STATE_MAXIMIZED_HORZ", "_NET_WM_STATE_HIDDEN", "_NET_ACTIVE_WINDOW", "_NET_WM_MOVERESIZE", "_GTK_SHOW_WINDOW_MENU",
         "WM_CHANGE_STATE", "WM_STATE", "UTF8_STRING", "_GTK_FRAME_EXTENTS", "_NET_WM_CM_S0", "_DN_COMPOSITOR",
         "_NET_WM_STATE_SKIP_TASKBAR", "_NET_WM_STATE_SKIP_PAGER"]
for n in NAMES:
    atom(n)
BYNUM = {v: k for k, v in A.items()}


def put_atoms(w, prop, typ, vals):
    arr = (ctypes.c_long * max(1, len(vals)))(*vals)
    x.XChangeProperty(d, w, prop, typ, 32, 0, ctypes.cast(arr, ctypes.c_void_p), len(vals))


x.XSelectInput(d, root, SUBSTRUCTURE_REDIRECT | SUBSTRUCTURE_NOTIFY)
x.XSync(d, 0)
check = x.XCreateSimpleWindow(d, root, -100, -100, 1, 1, 0, 0, 0)
put_atoms(root, atom("_NET_SUPPORTING_WM_CHECK"), XA_WINDOW, [check])
put_atoms(check, atom("_NET_SUPPORTING_WM_CHECK"), XA_WINDOW, [check])
name = b"fake_wm"
x.XChangeProperty(d, check, atom("_NET_WM_NAME"), atom("UTF8_STRING"), 8, 0, ctypes.cast(ctypes.c_char_p(name), ctypes.c_void_p), len(name))
COMP = composite_lib()
composited = False


def supported():
    base = [atom(n) for n in NAMES[3:10]] + [atom("_NET_WM_STATE_SKIP_TASKBAR"), atom("_NET_WM_STATE_SKIP_PAGER"), atom("_NET_WORKAREA")]
    put_atoms(root, atom("_NET_SUPPORTED"), XA_ATOM, base + ([atom("_GTK_FRAME_EXTENTS")] if composited else []))


def compositor(on):
    """a compositor's two signs GTK reads (the CM selection, _GTK_FRAME_EXTENTS supported) and the windows kept off the
    screen with their own pixels (Composite's manual redirection)"""
    global composited
    if on == composited or (on and not COMP):
        return
    composited = on
    if on:
        COMP.XCompositeRedirectSubwindows(d, root, 1)
        x.XSetSelectionOwner(d, atom("_NET_WM_CM_S0"), check, 0)
    else:
        x.XSetSelectionOwner(d, atom("_NET_WM_CM_S0"), 0, 0)
        COMP.XCompositeUnredirectSubwindows(d, root, 1)
    supported()
    x.XSync(d, 0)
    log("compositor", on=on)


supported()
compositor(not os.environ.get("DN_NO_COMPOSITOR"))
x.XSync(d, 0)
log("ready", screen=[SW, SH], composited=composited)

wins = {}          # xid -> {"state": set of atoms, "saved": (x, y, w, h) or None, "iconic": bool}
drag = None        # the move or resize being followed


def info(w):
    return wins.setdefault(w, {"state": set(), "saved": None, "iconic": False, "ext": (0, 0, 0, 0)})


def geom(w):
    r, gx, gy = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_int()
    gw, gh, bw, dp = ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint()
    if not x.XGetGeometry(d, w, ctypes.byref(r), ctypes.byref(gx), ctypes.byref(gy), ctypes.byref(gw), ctypes.byref(gh), ctypes.byref(bw), ctypes.byref(dp)):
        return None
    return (gx.value, gy.value, gw.value, gh.value)


def title(w):
    """a window's _NET_WM_NAME (UTF-8), "" when it has none: logged at the map and at each change (108.2: KWin numbers
    equal titles, so the suites read them)"""
    typ, fmt, n, after, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
    r = x.XGetWindowProperty(d, w, atom("_NET_WM_NAME"), 0, 1024, 0, 0, ctypes.byref(typ), ctypes.byref(fmt), ctypes.byref(n),
                             ctypes.byref(after), ctypes.byref(data))
    if r != 0 or not data.value:
        return ""
    try:
        return ctypes.string_at(data, n.value).decode("utf-8", "replace") if fmt.value == 8 else ""
    finally:
        x.XFree(data)


def extents(w):
    """_GTK_FRAME_EXTENTS (left, right, top, bottom): the client's shadow around its frame, or none"""
    typ, fmt, n, after, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
    r = x.XGetWindowProperty(d, w, atom("_GTK_FRAME_EXTENTS"), 0, 4, 0, XA_CARDINAL, ctypes.byref(typ), ctypes.byref(fmt), ctypes.byref(n),
                             ctypes.byref(after), ctypes.byref(data))
    if r != 0 or not data.value:
        return (0, 0, 0, 0)
    try:
        v = list(ctypes.cast(data, ctypes.POINTER(ctypes.c_long * n.value)).contents) if fmt.value == 32 else []
        return tuple(v) if len(v) == 4 else (0, 0, 0, 0)
    finally:
        x.XFree(data)


def frame_of(g, e):
    l, r, t, b = e
    return (g[0] + l, g[1] + t, g[2] - l - r, g[3] - t - b)


def around(f, e):
    l, r, t, b = e
    return (f[0] - l, f[1] - t, max(1, f[2] + l + r), max(1, f[3] + t + b))


def notify_same(w, g):
    """ICCCM 4.1.5: a configure request the manager answers with no change gets a synthetic ConfigureNotify"""
    e = XEvent()
    c = e.xconfigure
    c.type, c.send_event, c.display, c.event, c.window = CONFIGURE_NOTIFY, 1, d, w, w
    c.x, c.y, c.width, c.height, c.border_width, c.above, c.override_redirect = g[0], g[1], g[2], g[3], 0, 0, 0
    x.XSendEvent(d, w, 0, STRUCTURE_NOTIFY, ctypes.byref(e))


def write_state(w):
    s = info(w)
    put_atoms(w, atom("_NET_WM_STATE"), XA_ATOM, sorted(s["state"]))
    put_atoms(w, atom("WM_STATE"), atom("WM_STATE"), [3 if s["iconic"] else 1, 0])


def focus(w):
    x.XRaiseWindow(d, w)
    x.XSetInputFocus(d, w, 1, 0)        # RevertToPointerRoot, CurrentTime


def show(w):
    s = info(w)
    s["iconic"] = False
    s["state"].discard(atom("_NET_WM_STATE_HIDDEN"))
    write_state(w)
    x.XMapWindow(d, w)
    focus(w)


def maximize(w, on):
    """the frame (the window less its shadow) kept, the frame to the screen; restored: that frame, the shadow around it"""
    s = info(w)
    if on and not s["saved"]:
        g = geom(w)
        if not g:
            return
        s["saved"] = frame_of(g, s["ext"])
        x.XMoveResizeWindow(d, w, *around((0, 0, SW, SH), s["ext"]))
        log("maximize", w=w, frame=list(s["saved"]))
    elif not on and s["saved"]:
        f, s["saved"] = s["saved"], None
        x.XMoveResizeWindow(d, w, *around(f, s["ext"]))
        log("restore", w=w, frame=list(f), now=geom(w))


def extents_changed(w):
    """a mapped window's new shadow: the window resized so that its frame stays (the screen's, while maximized)"""
    s = info(w)
    new = extents(w)
    if new == s["ext"]:
        return
    g = geom(w)
    old, s["ext"] = s["ext"], new
    if not g:
        return
    f = frame_of(g, old)
    want = around(f, new)
    if want != g:
        x.XMoveResizeWindow(d, w, *want)
    log("extents", w=w, ext=list(new), frame=list(f), now=geom(w))


def initial_state(w):
    """the _NET_WM_STATE a client set before it asked to be mapped (GTK: maximized, skip taskbar...): honoured"""
    typ, fmt, n, after, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
    r = x.XGetWindowProperty(d, w, atom("_NET_WM_STATE"), 0, 64, 0, XA_ATOM, ctypes.byref(typ), ctypes.byref(fmt), ctypes.byref(n),
                             ctypes.byref(after), ctypes.byref(data))
    if r != 0 or not data.value:
        return []
    try:
        return list(ctypes.cast(data, ctypes.POINTER(ctypes.c_long * n.value)).contents) if fmt.value == 32 else []
    finally:
        x.XFree(data)


ev = XEvent()
while True:
    x.XNextEvent(d, ctypes.byref(ev))
    t = ev.type
    if t == MAP_REQUEST:
        w = ev.xmaprequest.window
        s0 = info(w)
        s0["state"].update(initial_state(w))
        s0["ext"] = extents(w)                  # the extents a window gives at its map: its frame as it says (as mutter)
        x.XSelectInput(d, w, PROPERTY_CHANGE)
        if {atom("_NET_WM_STATE_MAXIMIZED_VERT"), atom("_NET_WM_STATE_MAXIMIZED_HORZ")} <= s0["state"]:
            maximize(w, True)
        show(w)
        log("map", w=w, state=[BYNUM.get(a, str(a)) for a in sorted(s0["state"])], title=title(w))
    elif t == CONFIGURE_REQUEST:
        c = ev.xconfigurerequest
        ch = XWindowChanges(c.x, c.y, c.width, c.height, c.border_width, c.above, c.detail)
        before = geom(c.window)
        x.XConfigureWindow(d, c.window, c.value_mask & 0x7f, ctypes.byref(ch))
        after = geom(c.window)
        if before and before == after:
            notify_same(c.window, after)
        if c.value_mask & 0xc:
            log("configure", w=c.window, size=[c.width, c.height], same=bool(before and before == after))
    elif t == PROPERTY and ev.xproperty.atom == atom("_GTK_FRAME_EXTENTS"):
        if ev.xproperty.window in wins:
            extents_changed(ev.xproperty.window)
    elif t == PROPERTY and ev.xproperty.atom == atom("_NET_WM_NAME"):
        log("title", w=ev.xproperty.window, title=title(ev.xproperty.window))
    elif t == DESTROY:
        wins.pop(ev.xdestroywindow.window, None)
    elif t == CLIENT_MESSAGE:
        c = ev.xclient
        w, mt, L = c.window, c.message_type, list(c.l)
        kind = BYNUM.get(mt, str(mt))
        if mt == atom("_NET_WM_STATE"):
            s = info(w)
            was = {atom("_NET_WM_STATE_MAXIMIZED_VERT"), atom("_NET_WM_STATE_MAXIMIZED_HORZ")} <= s["state"]
            for p in (L[1], L[2]):
                if not p:
                    continue
                if L[0] == 1 or (L[0] == 2 and p not in s["state"]):
                    s["state"].add(p)
                else:
                    s["state"].discard(p)
            now = {atom("_NET_WM_STATE_MAXIMIZED_VERT"), atom("_NET_WM_STATE_MAXIMIZED_HORZ")} <= s["state"]
            if now != was:
                maximize(w, now)
            write_state(w)
            log("state", w=w, action=L[0], props=[BYNUM.get(p, str(p)) for p in (L[1], L[2]) if p], maximized=now)
        elif mt == atom("WM_CHANGE_STATE") and L[0] == 3:
            s = info(w)
            s["iconic"] = True
            s["state"].add(atom("_NET_WM_STATE_HIDDEN"))
            write_state(w)
            x.XUnmapWindow(d, w)
            log("iconify", w=w)
        elif mt == atom("_NET_ACTIVE_WINDOW"):
            show(w)
            log("activate", w=w, source=L[0])
        elif mt == atom("_NET_WM_MOVERESIZE"):
            direction = L[2]
            if direction == 11:
                if drag:
                    x.XUngrabPointer(d, 0)
                drag = None
                log("moveresize-cancel", w=w)
            elif 0 <= direction <= 8:
                g = geom(w)
                r = x.XGrabPointer(d, root, 0, BUTTON_RELEASE_MASK | POINTER_MOTION_MASK, 1, 1, 0, 0, 0)
                drag = {"w": w, "dir": direction, "x0": L[0], "y0": L[1], "g": g}
                log("moveresize", w=w, dir=direction, button=L[3], x=L[0], y=L[1], grab=r, start=g)
        elif mt == atom("_GTK_SHOW_WINDOW_MENU"):
            log("window-menu", w=w, x=L[1], y=L[2])
        elif mt == atom("_DN_COMPOSITOR"):
            compositor(bool(L[0]))
        else:
            log("message", w=w, kind=kind)
        x.XFlush(d)
    elif t == MOTION and drag and drag["g"]:
        dx, dy = ev.xmotion.x_root - drag["x0"], ev.xmotion.y_root - drag["y0"]
        gx, gy, gw, gh = drag["g"]
        k = drag["dir"]
        if k == 8:
            x.XMoveWindow(d, drag["w"], gx + dx, gy + dy)
        else:
            left, top = k in (0, 6, 7), k in (0, 1, 2)
            right, bottom = k in (2, 3, 4), k in (4, 5, 6)
            nx, ny, nw, nh = gx, gy, gw, gh
            if right:
                nw = max(1, gw + dx)
            if bottom:
                nh = max(1, gh + dy)
            if left:
                nx, nw = gx + dx, max(1, gw - dx)
            if top:
                ny, nh = gy + dy, max(1, gh - dy)
            x.XMoveResizeWindow(d, drag["w"], nx, ny, nw, nh)
        x.XFlush(d)
    elif t == RELEASE and drag:
        x.XUngrabPointer(d, 0)
        log("moveresize-end", w=drag["w"], dir=drag["dir"], end=geom(drag["w"]))
        drag = None
        x.XFlush(d)
