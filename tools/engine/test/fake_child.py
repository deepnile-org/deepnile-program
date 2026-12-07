#!/usr/bin/env python3
"""A fake child for the engine's tests (docs/program-spec.md 24). Each mode is one behaviour the supervisor must meet.

    fake_child.py MODE MARKDIR [ARG]
      run           stays up; on Ctrl+Break (SIGTERM on Linux) writes MARKDIR/<pid>.break and exits 0
      exit CODE     exits with CODE after 0.2 s
      tcp PORT      serves 127.0.0.1:PORT; on Ctrl+Break writes the mark and exits
      hang PORT     serves PORT for 0.5 s, then stops answering and stays alive
      deaf          ignores Ctrl+Break and stays up (killed at the deadline)
      parent        starts a grandchild (stays up), writes both pids to MARKDIR/family.txt, stays up
Every start writes "<mode> <pid>" to a file of its own, MARKDIR/starts.d/<time in ns>-<pid> (two children appending
to one file at the same instant could overwrite part of each other's line on Windows: CT5 on GitHub's runner, 25 Nov).
"""
import os
import signal
import socket
import subprocess
import sys
import threading
import time

mode, mark = sys.argv[1], sys.argv[2]
arg = sys.argv[3] if len(sys.argv) > 3 else ""
pid = os.getpid()
os.makedirs(os.path.join(mark, "starts.d"), exist_ok=True)
with open(os.path.join(mark, "starts.d", f"{time.time_ns():020d}-{pid}"), "w", encoding="utf-8") as f:
    f.write(f"{mode} {pid}\n")


def on_break(*_):
    with open(os.path.join(mark, f"{pid}.break"), "w") as f:
        f.write("break\n")
    os._exit(0)


# the engine's ask to stop: Ctrl+Break on Windows, SIGTERM to the child's group on Linux (os_linux.inc's ask_stop)
ASK = signal.SIGBREAK if sys.platform == "win32" else signal.SIGTERM
if mode == "deaf":
    signal.signal(ASK, lambda *_: None)
else:
    signal.signal(ASK, on_break)


def serve(port, seconds=None):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port))
    s.listen(16)
    s.settimeout(0.1)
    t0 = time.time()
    while seconds is None or time.time() - t0 < seconds:
        try:
            c, _ = s.accept()
            c.close()
        except socket.timeout:
            pass
    s.close()


if mode == "exit":
    time.sleep(0.2)
    sys.exit(int(arg))
elif mode == "tcp":
    threading.Thread(target=serve, args=(int(arg),), daemon=True).start()
elif mode == "hang":
    threading.Thread(target=serve, args=(int(arg), 0.5), daemon=True).start()
elif mode == "parent":
    g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    with open(os.path.join(mark, "family.txt"), "w") as f:
        f.write(f"{pid} {g.pid}\n")

while True:
    time.sleep(0.05)
