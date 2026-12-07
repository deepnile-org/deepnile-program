#!/usr/bin/env python3
"""fake_tpm.py: a Unix-socket proxy in front of swtpm's raw command channel (docs/program-spec.md 102.1, link-security-spec
9e.1's TP5, TP8 and TP9). It serves one connection at a time, as swtpm does, each with its own connection upstream.

    fake_tpm.py LISTEN UPSTREAM MODE [N]

MODE:
  pass        every command to swtpm, every answer back (and counted)
  retry N     TPM_RC_RETRY (0x922) to the first N commands of its whole life, then pass; N = -1: always
  badsize     to the first command: a header that says 100 bytes, 20 sent, then the connection closed
  badinner    pass, but Create (0x153) is answered with a success whose outPrivate's length runs past its end

The count of commands seen goes to LISTEN.count after each one (TP5: a damaged file never reaches the TPM)."""
import os
import socket
import struct
import sys


def read_cmd(c):
    """One whole command from the client, or None at its close."""
    b = b""
    while len(b) < 10:
        x = c.recv(4096)
        if not x:
            return None
        b += x
    n = struct.unpack(">I", b[2:6])[0]
    while len(b) < n:
        x = c.recv(4096)
        if not x:
            return None
        b += x
    return b


def read_ans(u):
    b = b""
    while len(b) < 10:
        x = u.recv(4096)
        if not x:
            raise RuntimeError("swtpm closed")
        b += x
    n = struct.unpack(">I", b[2:6])[0]
    while len(b) < n:
        b += u.recv(4096)
    return b


def main():
    listen, upstream, mode = sys.argv[1], sys.argv[2], sys.argv[3]
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    if os.path.exists(listen):
        os.unlink(listen)
    srv = socket.socket(socket.AF_UNIX)
    srv.bind(listen)
    srv.listen(4)
    seen = 0
    with open(listen + ".ready", "w") as f:
        f.write("ready\n")
    while True:
        c, _ = srv.accept()
        u = socket.socket(socket.AF_UNIX)
        u.connect(upstream)
        try:
            while True:
                cmd = read_cmd(c)
                if cmd is None:
                    break
                seen += 1
                with open(listen + ".count", "w") as f:
                    f.write("%d\n" % seen)
                code = struct.unpack(">I", cmd[6:10])[0]
                if mode == "retry" and (n < 0 or seen <= n):
                    c.sendall(struct.pack(">HII", 0x8001, 10, 0x922))
                    continue
                if mode == "badsize" and seen == 1:
                    c.sendall(struct.pack(">HII", 0x8001, 100, 0) + b"\0" * 10)
                    break
                u.sendall(cmd)
                ans = read_ans(u)
                if mode == "badinner" and code == 0x153 and struct.unpack(">I", ans[6:10])[0] == 0:
                    # a success whose parameters say 8 bytes and whose outPrivate says 0x400 bytes: past its end
                    ans = struct.pack(">HII", 0x8002, 20, 0) + struct.pack(">I", 8) + struct.pack(">H", 0x400) + b"\0" * 4
                c.sendall(ans)
        except (OSError, RuntimeError):
            pass
        finally:
            c.close()
            u.close()


if __name__ == "__main__":
    main()
