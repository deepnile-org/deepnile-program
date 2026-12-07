"""Shared helpers for the engine's tests (docs/program-spec.md 24): start an engine in a data folder whose path holds a
space and Arabic letters, talk to it on its private channel (overlapped I/O on Windows, so that reading and writing
never wait on each other; a Unix socket on Linux), and read its log. Windows and Linux (program-spec 51, M5a): every
Windows line as it was, each Linux line beside it."""
import atexit
import ctypes
import hashlib
import json
import re
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

WIN = sys.platform == "win32"
MAC = sys.platform == "darwin"
SYS = "windows" if WIN else "macos" if MAC else "linux"   # this system's key in the release's profile (sections 52, 74)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
EXE = os.environ.get("DN_ENGINE") or os.path.join(ROOT, "tools", "engine", "out", "dn-engine-p32.exe")
TOOLS = os.environ.get("DN_TOOLS") or os.path.join(ROOT, "tools", "engine", "out")   # the checkers (build-linux.sh's OUT on Linux)
FAKE = os.path.join(HERE, "fake_child.py")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# ---- program-spec 97 (P89): a {bin} the install check passes. With a trusted root no child of the network starts from a
# {bin} whose wanted files were not found equal to the release's signed `bin` targets (IC-I1), so a suite whose engine
# trusts a root and starts children gives it a set of its own and signs it
BIN_FORM = ("windows" if WIN else "macos-arm64" if MAC else
            "linux-aarch64" if os.uname().machine in ("aarch64", "arm64") else "linux-x86_64")   # os.h's bin_form() here
BIN_NODE = "mt-node.exe" if WIN else "mt-node"   # the set's one program: every profile binary names it


def bin_launcher(d, name=BIN_NODE):
    """a program in folder d that runs this Python with its words: on Windows the venv launcher (a real program) beside a
    pyvenv.cfg naming this Python's home; on Linux and macOS a script"""
    base = getattr(sys, "_base_executable", None) or sys.executable
    if WIN:
        home = os.path.dirname(os.path.abspath(base))
        shutil.copyfile(os.path.join(home, "Lib", "venv", "scripts", "nt", "python.exe"), os.path.join(d, name))
        with open(os.path.join(d, "pyvenv.cfg"), "w", encoding="utf-8") as f:
            f.write("home = %s\n" % home)
    else:
        p = os.path.join(d, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write('#!/bin/sh\nexec "%s" "$@"\n' % base)
        os.chmod(p, 0o755)


def bin_targets(path, set_dir, release, form=BIN_FORM, version=None):
    """every file of set_dir a target bin/<form>/<release>/<name> of kind bin, with dn_release.py's fields (97.1), in
    the unsigned targets.json at path (made, of this version, when version is given). Written here, not by `targets
    --set`: a test set's profile runs the suite's fakes, which no profile passing check_profile can (BN-I3)"""
    sys.path.insert(0, os.path.join(ROOT, "tools", "release"))
    import dn_release as DR   # noqa: E402  (python-tuf: tools/release/.venv's Python)
    from datetime import datetime, timezone
    from tuf.api.metadata import Metadata, TargetFile, Targets
    md = Metadata(Targets(version=version, spec_version=DR.SPEC, expires=DR.expiry(30))) if version is not None else Metadata.from_file(path)
    since = datetime.now(timezone.utc).isoformat()
    for n in sorted(os.listdir(set_dir)):
        t = "bin/%s/%s/%s" % (form, release, n)
        tf = TargetFile.from_file(t, os.path.join(set_dir, n), ["sha256"])
        tf.unrecognized_fields["custom"] = {"deepnile": 1, "version": release, "pv": 1, "minver": "", "stage": "1.0", "kind": "bin", "stage_since": since}
        md.signed.targets[t] = tf
    md.to_file(path)


def tool(name):
    """a checker built beside the engine (keycheck, ownercheck, histcheck), by its system's file name"""
    return os.path.join(TOOLS, name + (".exe" if WIN else ""))


def home():
    return os.environ["USERPROFILE"] if WIN else os.environ["HOME"]


if WIN:
    import ctypes.wintypes as wt
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
    OPEN_EXISTING, FILE_FLAG_OVERLAPPED = 3, 0x40000000
    ERROR_IO_PENDING = 997
    INVALID = wt.HANDLE(-1).value

    class OVERLAPPED(ctypes.Structure):
        _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p), ("Offset", wt.DWORD),
                    ("OffsetHigh", wt.DWORD), ("hEvent", wt.HANDLE)]

    k32.CreateFileW.restype = wt.HANDLE
    k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
    k32.CreateEventW.restype = wt.HANDLE
    k32.ReadFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
    k32.WriteFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
    k32.GetOverlappedResult.argtypes = [wt.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL]
    k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    k32.CancelIoEx.argtypes = [wt.HANDLE, ctypes.POINTER(OVERLAPPED)]
    k32.CloseHandle.argtypes = [wt.HANDLE]
    k32.OpenProcess.restype = wt.HANDLE
    k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    k32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
    k32.CreateNamedPipeW.restype = wt.HANDLE
    k32.CreateNamedPipeW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, ctypes.c_void_p]
else:
    import select
    import socket
    k32 = None
    # the autostart cases write the desktop's autostart folder: the suites' own, never the user's (M5a)
    os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="dn-config-")
    atexit.register(shutil.rmtree, os.environ["XDG_CONFIG_HOME"], True)
    # RD-I4 (program-spec 87.7): no engine of the suites reaches the computer's own system bus
    # (/run/dbus/system_bus_socket): its address is a socket that does not exist; test_desktop.py gives its own bus
    os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = "unix:path=" + os.path.join(os.environ["XDG_CONFIG_HOME"], "no-system-bus")
    # and never the computer's own X server or Wayland compositor (program-spec 88.5): test_desktop.py gives its own Xvfb
    for _k in ("DISPLAY", "WAYLAND_DISPLAY"):
        os.environ.pop(_k, None)


class Closed(Exception):
    pass


class Chan:
    """One client of the engine's channel."""

    def __init__(self, pipe, timeout=5.0):
        t0 = time.time()
        while WIN:
            h = k32.CreateFileW(pipe, GENERIC_READ | GENERIC_WRITE, 0, None, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None)
            if h != INVALID and h is not None:
                break
            if time.time() - t0 > timeout:
                raise OSError(f"cannot open the channel (error {ctypes.get_last_error()})")
            time.sleep(0.05)
        while not WIN:   # Linux: the engine's Unix socket
            h = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                h.connect(pipe)
                h.setblocking(False)
                break
            except OSError as ex:
                h.close()
                if time.time() - t0 > timeout:
                    raise OSError(f"cannot open the channel ({ex})")
                time.sleep(0.05)
        self.h = h
        self.buf = b""
        self.events = []
        self.next_id = 0
        self.closed = False

    def _send(self, chunk, timeout):
        """some of chunk's bytes written: their count, None when the time ran out"""
        if WIN:
            b = ctypes.create_string_buffer(chunk, len(chunk))
            return self._io(k32.WriteFile, b, len(chunk), timeout)
        if not select.select([], [self.h], [], max(0.0, timeout))[1]:
            return None
        try:
            return self.h.send(chunk)
        except OSError:
            raise Closed()

    def _recv(self, timeout):
        """the bytes there (b"" when the channel ended), None when the time ran out"""
        if WIN:
            b = ctypes.create_string_buffer(65536)
            n = self._io(k32.ReadFile, b, 65536, timeout)
            return None if n is None else b.raw[:n]
        if not select.select([self.h], [], [], max(0.0, timeout))[0]:
            return None
        try:
            return self.h.recv(65536)
        except OSError:
            raise Closed()

    def _io(self, fn, ptr, n, timeout):
        ov = OVERLAPPED()
        ov.hEvent = k32.CreateEventW(None, True, False, None)
        got = wt.DWORD(0)
        try:
            ok = fn(self.h, ptr, n, ctypes.byref(got), ctypes.byref(ov))
            if not ok:
                if ctypes.get_last_error() != ERROR_IO_PENDING:
                    raise Closed()
                r = k32.WaitForSingleObject(ov.hEvent, int(timeout * 1000))
                if r != 0:
                    k32.CancelIoEx(self.h, ctypes.byref(ov))
                    k32.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(got), True)
                    return None
                if not k32.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(got), False):
                    raise Closed()
            return got.value
        finally:
            k32.CloseHandle(ov.hEvent)

    def write_raw(self, data, timeout=10.0):
        off = 0
        while off < len(data):
            chunk = data[off:off + 65536]
            n = self._send(chunk, timeout)
            if n is None:
                raise TimeoutError("write")
            off += n

    def send(self, obj):
        self.write_raw((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))

    def line(self, timeout=5.0):
        t0 = time.time()
        while b"\n" not in self.buf:
            left = timeout - (time.time() - t0)
            if left <= 0:
                return None
            try:
                got = self._recv(left)
            except Closed:
                self.closed = True
                raise
            if got is None:
                return None
            if len(got) == 0:
                self.closed = True
                raise Closed()
            self.buf += got
        k = self.buf.index(b"\n")
        s, self.buf = self.buf[:k], self.buf[k + 1:]
        return json.loads(s.decode("utf-8"))

    def call(self, op, a=None, timeout=5.0, v=1):
        self.next_id += 1
        rid = self.next_id
        m = {"v": v, "id": rid, "op": op}
        if a is not None:
            m["a"] = a
        self.send(m)
        t0 = time.time()
        while True:
            left = timeout - (time.time() - t0)
            if left <= 0:
                raise TimeoutError(op)
            msg = self.line(left)
            if msg is None:
                raise TimeoutError(op)
            if "ev" in msg:
                self.events.append(msg)
                continue
            if msg.get("re") in (rid, None):
                return msg

    def hello(self, token, majors=(1,)):
        return self.call("hello", {"token": token, "client": "test", "client_version": "0", "majors": list(majors)})

    def wait_event(self, pred, timeout=5.0):
        for e in self.events:
            if pred(e):
                self.events.remove(e)
                return e
        t0 = time.time()
        while time.time() - t0 < timeout:
            msg = self.line(timeout - (time.time() - t0))
            if msg is None:
                break
            if "ev" in msg:
                if pred(msg):
                    return msg
                self.events.append(msg)
        return None

    def close(self):
        if self.h:
            if WIN:
                k32.CloseHandle(self.h)
            else:
                self.h.close()
            self.h = None


def sid():
    if not WIN:
        return str(os.getuid())   # the engine's user_id on Linux
    out = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout.strip()
    return out.split(",")[-1].strip('"')


def pipe_name(data):
    tag = hashlib.sha256((sid() + "|" + os.path.abspath(data)).encode("utf-8")).hexdigest()[:16]
    if not WIN:   # os_linux.inc's channel_name: $XDG_RUNTIME_DIR when it is this user's folder, else /tmp/deepnile-<uid>
        r = os.environ.get("XDG_RUNTIME_DIR", "")
        d = r if r and os.path.isdir(r) and os.stat(r).st_uid == os.getuid() else f"/tmp/deepnile-{os.getuid()}"
        return d + "/DeepNile-engine-" + tag + ".sock"
    return "\\\\.\\pipe\\DeepNile-engine-" + tag


def alive(pid):
    if MAC:   # macOS has no /proc (P82c): ps's state; a zombie (Z) has ended
        r = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
        st = r.stdout.strip()
        return r.returncode == 0 and bool(st) and not st.startswith("Z")
    if not WIN:   # /proc's state: a zombie has ended
        try:
            with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
                return f.read().rsplit(")", 1)[1].split()[0] not in ("Z", "X")
        except (OSError, IndexError):
            return False
    h = k32.OpenProcess(0x00100000 | 0x1000, False, pid)   # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    r = k32.WaitForSingleObject(h, 0)
    k32.CloseHandle(h)
    return r == 258   # WAIT_TIMEOUT: still running


def key_at_rest(path):
    """Linux (E.9, link-security-spec 9e): a key file in the run's form, mode 0600: form 'S' (DNK1S and the item's 32-hex
    id, 38 bytes) when run_linux.sh says DN_TEST_KEYS=keyring, else the plain form (64 hex and a newline, decision 217)"""
    import re
    import stat
    raw = open(path, "rb").read()
    if stat.S_IMODE(os.stat(path).st_mode) != 0o600:
        return False
    if os.environ.get("DN_TEST_KEYS", "file") == "keyring":
        return re.fullmatch(rb"DNK1S[0-9a-f]{32}\n", raw) is not None
    return re.fullmatch(rb"[0-9a-f]{64}\n", raw) is not None


def tcp_listening(pid):
    """Linux: the TCP sockets in LISTEN (/proc/net/tcp and tcp6, state 0A) whose inode is one of the process's; macOS:
    lsof's"""
    return tcp_linux(pid, True)


def tcp_mac(pid, listening=False):
    """macOS (P82c): the process's TCP sockets as lsof names them (any state, or LISTEN alone), one row each"""
    lsof = "/usr/sbin/lsof" if os.path.exists("/usr/sbin/lsof") else "lsof"
    cmd = [lsof, "-nP", "-a", "-p", str(pid), "-iTCP"] + (["-sTCP:LISTEN"] if listening else []) + ["-Fn"]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    return [ln[1:] for ln in out.splitlines() if ln.startswith("n")]


def tcp_linux(pid, listening=False):
    """Linux: the process's TCP rows in /proc/net/tcp and tcp6 (any state, or LISTEN alone), by its sockets' inodes;
    on macOS, which has no /proc, tcp_mac's"""
    if MAC:
        return tcp_mac(pid, listening)
    inodes = set()
    for fd in os.listdir(f"/proc/{pid}/fd"):
        try:
            t = os.readlink(f"/proc/{pid}/fd/{fd}")
        except OSError:
            continue
        if t.startswith("socket:["):
            inodes.add(t[8:-1])
    rows = []
    for fn in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(fn, encoding="utf-8") as f:
                lines = f.read().splitlines()[1:]
        except OSError:
            continue
        rows += [ln for ln in lines if len(ln.split()) > 9 and (ln.split()[3] == "0A" or not listening) and ln.split()[9] in inodes]
    return rows


class Engine:
    def __init__(self, scale=0.05, children=None, extra=(), name="data", env=None):
        self.env = env   # None: this process's own environment (an installed program's case gives its home's: IL18)
        self.base = tempfile.mkdtemp(prefix="dn engine عربي ")
        MADE.append(self.base)   # removed at the run's end too, if a case breaks before close (open item E.13)
        self.data = os.path.join(self.base, name + " بيانات")
        self.marks = os.path.join(self.base, "marks")
        os.makedirs(self.marks)
        self.scale = scale
        self.children = children
        self.extra = list(extra)
        self.p = None

    def child(self, name, mode, arg="", check="none", start_s=1, stop="ctrl-break", exit_ok=None):
        cmd = [sys.executable, FAKE, mode, self.marks] + ([str(arg)] if arg != "" else [])
        c = {"name": name, "cmd": cmd, "check": check, "start_s": start_s, "stop": stop}
        if exit_ok:
            c["exit_ok"] = exit_ok
        return c

    def start(self, wait=True):
        args = [EXE, "--data", self.data, "--test", "--time-scale", str(self.scale)] + self.extra
        if self.children is not None:
            cf = os.path.join(self.base, "children.json")
            with open(cf, "w", encoding="utf-8") as f:
                json.dump({"servers": self.children}, f, ensure_ascii=False)
            args += ["--children", cf]
        tok = os.path.join(self.data, "run", "token")
        chn = os.path.join(self.data, "run", "channel")
        for f in (tok, chn):
            if os.path.exists(f):
                os.remove(f)
        if WIN:
            self.p = subprocess.Popen(args, env=self.env, creationflags=0x08000000 | 0x00000200)   # no window, its own group
        else:
            self.p = subprocess.Popen(args, env=self.env, start_new_session=True)   # its own session and group
        if wait:
            t0 = time.time()
            while not (os.path.exists(tok) and os.path.exists(chn)):   # both: the engine writes the channel's name, then the token
                if self.p.poll() is not None:
                    raise RuntimeError(f"the engine ended with {self.p.returncode}")
                if time.time() - t0 > 10:
                    raise TimeoutError("no token")
                time.sleep(0.02)
            time.sleep(0.05)
        return self

    @property
    def token(self):
        with open(os.path.join(self.data, "run", "token"), encoding="utf-8") as f:
            return f.read().strip()

    @property
    def pipe(self):
        with open(os.path.join(self.data, "run", "channel"), encoding="utf-8") as f:
            return f.read().strip()

    def chan(self, hello=True):
        c = Chan(self.pipe)
        if hello:
            r = c.hello(self.token)
            assert r.get("ok"), r
        return c

    def log(self):
        out = ""
        d = os.path.join(self.data, "logs")
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if fn.startswith("engine-"):
                with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as f:
                    out += f.read()
        return out

    def starts(self):
        """every child's start, in the order they started: one file each (fake_child.py); a file still being written
        (empty, or without its pid yet) is left out until it is whole"""
        d = os.path.join(self.marks, "starts.d")
        out = []
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            try:
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    x = f.read().split()
            except OSError:
                continue
            if len(x) == 2:
                out.append(x)
        return out

    def quit(self, timeout=15):
        try:
            c = self.chan()
            c.call("engine.quit")
            c.close()
        except Exception:
            pass
        return self.p.wait(timeout)

    def close(self):
        if self.p and self.p.poll() is None:
            try:
                self.quit(10)
            except Exception:
                self.p.kill()
                self.p.wait(5)
        stop_engines_in(self.base)   # an engine this case's frame started is not self.p (E.18 (d))
        shutil.rmtree(self.base, ignore_errors=True)


START_RE = re.compile(r"dn-engine \S+ \(round [^)]*\), pid (\d+)")   # the engine's first log line (program-spec 24)


def _mac_argv(pid):
    """macOS (P82c): a process's argv by sysctl's KERN_PROCARGS2 (procenv.py, P82d), None when it cannot be read"""
    import procenv
    r = procenv.procargs(pid)
    return r[0] if r else None


def _engine_in(pid, data):
    """pid is a running dn-engine of the data folder `data`, never another program that took the number since: on Linux
    and macOS its command line names dn-engine and --data `data`; on Windows its image is dn-engine*.exe and `data`'s
    lock is held"""
    if not alive(pid):
        return False
    want = os.path.normcase(os.path.normpath(data))
    if MAC:
        args = _mac_argv(pid)
        if args is None:
            return False
    elif not WIN:
        try:
            args = [a.decode("utf-8", "replace") for a in open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")]
        except OSError:
            return False
    if not WIN:
        if not args or not os.path.basename(args[0]).startswith("dn-engine"):
            return False
        return any(a == "--data" and i + 1 < len(args) and os.path.normcase(os.path.normpath(args[i + 1])) == want
                   for i, a in enumerate(args))
    h = k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
    ok = k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    k32.CloseHandle(h)
    if not ok or not os.path.basename(buf.value).lower().startswith("dn-engine"):
        return False
    lock = os.path.join(data, "run", "engine.lock")
    if not os.path.exists(lock):
        return False
    hl = k32.CreateFileW(lock, GENERIC_READ, 0, None, OPEN_EXISTING, 0, None)   # no sharing: fails while an engine holds it
    if hl is not None and hl != INVALID:
        k32.CloseHandle(hl)
        return False
    return ctypes.get_last_error() == 32   # ERROR_SHARING_VIOLATION: held


def stop_engines_in(folder):
    """every engine still running with its data folder inside `folder` is stopped, so that a folder is never removed
    under a live engine (open item E.18 (d): a frame-started engine of a P67 run outlived its run by ten hours with its
    folder gone). The pids come from the engines' own START lines in each data folder's logs; each is checked first.
    Returns the pids stopped; says each on the standard error, since a case that leaves one is a fault of that case."""
    found = set()
    for root, _dirs, files in os.walk(folder):
        if os.path.basename(root) != "logs":
            continue
        for fn in files:
            if not fn.startswith("engine-"):
                continue
            try:
                with open(os.path.join(root, fn), encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                continue
            for m in START_RE.finditer(text):
                found.add((int(m.group(1)), os.path.dirname(root)))
    stopped = []
    for pid, data in sorted(found):
        if not _engine_in(pid, data):
            continue
        sys.stderr.write(f"engtest: an engine left running in its data folder (pid {pid}) is stopped before the folder is removed\n")
        if WIN:
            h = k32.OpenProcess(0x0001 | 0x00100000, False, pid)   # PROCESS_TERMINATE | SYNCHRONIZE
            if h:
                k32.TerminateProcess(h, 1)
                k32.WaitForSingleObject(h, 5000)
                k32.CloseHandle(h)
        else:
            try:
                os.kill(pid, signal.SIGTERM)
                t0 = time.time()
                while alive(pid) and time.time() - t0 < 5:
                    time.sleep(0.05)
                if alive(pid):
                    os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        stopped.append(pid)
    return stopped


def _run_end():
    for d in MADE:
        stop_engines_in(d)
        shutil.rmtree(d, ignore_errors=True)


MADE = []   # every folder this run made: the engines' and the suites' own (tempdir)
atexit.register(_run_end)   # every engine still in one stopped first, then the folders removed (E.13, E.18 (d))


def tempdir(prefix):
    """a suite's own temporary folder, removed at the run's end too, whatever its case did (open item E.13)"""
    d = tempfile.mkdtemp(prefix=prefix)
    MADE.append(d)
    return d


def wait_for(pred, timeout, step=0.05):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return pred()


results = []


def report(name, ok, detail):
    results.append((name, ok))
    print(f"{name} {'PASS' if ok else 'FAIL'}: {detail}")
    sys.stdout.flush()


def run(tests, argv):
    want = [a.upper() for a in argv[1:]] or list(tests)
    for name in want:
        try:
            tests[name]()
        except Exception as e:   # a test that breaks is a failure, never a skip
            import traceback
            report(name, False, f"the test broke: {type(e).__name__}: {e} | {traceback.format_exc().splitlines()[-3].strip()}")
    failed = [n for n, ok in results if not ok]
    print(f"== {len(results) - len(failed)} of {len(results)} pass" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0
