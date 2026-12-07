"""A process's command line and environment as the system started it (round P82d), for the fakes and engtest.py; nothing
happens on import.

On macOS the live environment is not what the parent gave: CoreFoundation, once a Python child loads it, adds
__CF_USER_TEXT_ENCODING, and Python's locale coercion may add LC_CTYPE. sysctl's KERN_PROCARGS2 keeps the exec's own
strings (its argc, the program's path, then argv, then the environment up to an empty string), so the fakes record that
list: what the engine gave them (RP-I1). Two names in it are not the engine's (P82e and P82f, seen by mac-prog.sh's
probe under `env -i HOME PATH`): the interpreter the engine starts (a framework build's bin/python3) is a launcher that
execs the real Python with __PYVENV_LAUNCHER__ and __CF_USER_TEXT_ENCODING added. The interpreter takes the first out
at its start; both are left out here. Elsewhere the live environment is the given one.

And the clock the fakes and the suites compare across processes: on the Mac's Python 3.9 time.monotonic() starts at each
process's own start (P82c: a head "started at 0.018"), so there it is the system's CLOCK_MONOTONIC, the engine's own
(os_posix.inc's mono_ms); elsewhere time.monotonic(), the system's.
"""
import ctypes
import os
import sys
import time

mono = (lambda: time.clock_gettime(time.CLOCK_MONOTONIC)) if sys.platform == "darwin" else time.monotonic

# names the macOS framework launcher (bin/python3) adds to the exec'd list itself (P82e, P82f)
LAUNCHER_OWN = ("__PYVENV_LAUNCHER__", "__CF_USER_TEXT_ENCODING")


def procargs(pid):
    """macOS: (argv, env) of pid as it was exec'd, env a dict; None when it cannot be read (another user's, gone)"""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.sysctl.argtypes = [ctypes.POINTER(ctypes.c_int), ctypes.c_uint, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                            ctypes.c_void_p, ctypes.c_size_t]
    argmax, n = ctypes.c_int(0), ctypes.c_size_t(ctypes.sizeof(ctypes.c_int))
    if libc.sysctl((ctypes.c_int * 2)(1, 8), 2, ctypes.byref(argmax), ctypes.byref(n), None, 0) != 0 or argmax.value <= 0:   # CTL_KERN, KERN_ARGMAX
        return None
    buf, n = ctypes.create_string_buffer(argmax.value), ctypes.c_size_t(argmax.value)
    if libc.sysctl((ctypes.c_int * 3)(1, 49, pid), 3, buf, ctypes.byref(n), None, 0) != 0:   # KERN_PROCARGS2
        return None
    raw = buf.raw[:n.value]
    k = raw.find(b"\0", 4)
    if len(raw) < 4 or k < 0:
        return None
    argc = int.from_bytes(raw[:4], sys.byteorder)
    parts = raw[k:].lstrip(b"\0").split(b"\0")
    argv = [a.decode("utf-8", "replace") for a in parts[:argc]]
    env = {}
    for s in parts[argc:]:
        if not s:
            break   # the environment ends at an empty string; the system's own strings follow it
        name, eq, value = s.decode("utf-8", "replace").partition("=")
        if eq:
            env[name] = value
    for name in LAUNCHER_OWN:
        env.pop(name, None)
    return argv, env


def given_env():
    """this process's environment as its parent gave it: the exec's list on macOS, the live one elsewhere"""
    if sys.platform == "darwin":
        r = procargs(os.getpid())
        if r is not None:
            return r[1]
    return dict(os.environ)
