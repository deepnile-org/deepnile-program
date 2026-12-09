#!/usr/bin/env python3
"""The store's door inside the engine (docs/program-spec.md 147, round P146): SV1-SV5 with test_profile's engine. The
door's own answers (each row of 147.1's table) are test_fetch_cpp.py's DF15-DF18 on dnfetch's `serve`, the same code;
here: when the engine opens the door and when it closes it (147.2, SV-I3), and that an answer under way ends.
Every file and hash is the suite's own. The door's port is in the log in a test alone.

    python tools/engine/test/test_serve.py [SV1 ...]
"""
import hashlib
import os
import re
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import report, run, wait_for  # noqa: E402
from test_profile import agree, engine, node_state  # noqa: E402

BODY = b"".join(hashlib.sha256(b"P146 a store file %d" % i).digest() for i in range(8192))   # 256 KB
SHA = hashlib.sha256(BODY).hexdigest()


def store_file(e, body=BODY):
    h = hashlib.sha256(body).hexdigest()
    d = os.path.join(e.data, "store", h[:2])
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, h), "wb") as f:
        f.write(body)
    return h


def door(e):
    """the port of the last opening the log names, None once a closing follows it"""
    port = None
    for line in e.log().splitlines():
        if "SERVE" not in line:
            continue
        m = re.search(r"door is open.*test: port (\d+)", line)
        if m:
            port = int(m.group(1))
        elif "door is closed" in line:
            port = None
    return port


def ask(port, head, timeout=10):
    """one request; (the status line and headers, the body), or (None, b"") when nothing listens"""
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    except OSError:
        return None, b""
    try:
        s.sendall(head)
        data = b""
        while True:
            b = s.recv(65536)
            if not b:
                break
            data += b
    except OSError:
        pass
    finally:
        s.close()
    h, _, body = data.partition(b"\r\n\r\n")
    return h.decode("latin-1"), body


def get(port, path, rng=None):
    return ask(port, ("GET %s HTTP/1.0\r\n%s\r\n" % (path, "Range: %s\r\n" % rng if rng else "")).encode())


def started(member=None):
    e, _ = engine("normal", member=member, start=False)
    store_file(e)
    e.start()
    c = e.chan()
    wait_for(lambda: node_state(c) == "up", 15)
    return e, c


def sv1():
    """closed before the agreement; open after it with sharing on; a file of the store by its hash, a range, nothing else"""
    e, c = started()
    try:
        wait_for(lambda: False, 1.0)
        before = door(e)
        agree(c)
        port = wait_for(lambda: door(e), 10)
        h, body = get(port, "/" + SHA) if port else (None, b"")
        hr, part = get(port, "/" + SHA, "bytes=100-199") if port else (None, b"")
        h404, _ = get(port, "/../keys/device.key") if port else (None, b"")
        hno, _ = get(port, "/" + "0" * 64) if port else (None, b"")
        log = e.log()
        quiet = SHA not in log and SHA[:16] not in log
        ok = (before is None and bool(port) and (h or "").startswith("HTTP/1.0 200") and body == BODY and (hr or "").startswith("HTTP/1.0 206") and part == BODY[100:200]
              and (h404 or "").startswith("HTTP/1.0 404") and (hno or "").startswith("HTTP/1.0 404") and quiet)
        report("SV1", ok, f"closed before the agreement {before is None}; open after it {bool(port)}; the whole file {body == BODY}; a range {part == BODY[100:200]}; a path that is not a hash "
               f"{(h404 or '')[:12]!r}; a hash not held {(hno or '')[:12]!r}; no hash in the log {quiet} (147.1, 147.2, SV-I1, SV-I5)")
        c.close()
    finally:
        e.close()


def closes(name, change, back=None):
    """the door open, then `change`: closed within a few seconds; with `back`: open again after it"""
    e, c = started()
    try:
        agree(c)
        port = wait_for(lambda: door(e), 10)
        change(c)
        shut = wait_for(lambda: door(e) is None, 10)
        h, _ = get(port, "/" + SHA) if port else ("", b"")
        again = True
        if back:
            back(c)
            again = bool(wait_for(lambda: door(e), 10))
        ok = bool(port) and bool(shut) and h is None and again
        report(name, ok, f"open {bool(port)}; closed after the change {bool(shut)}; nothing listens on the old port {h is None}" + (f"; open again after it is undone {again}" if back else "") + " (147.2, SV-I3)")
        c.close()
    finally:
        e.close()


def sv2():
    """sharing turned off closes it; on again opens it"""
    closes("SV2", lambda c: c.call("offer.set", {"on": False}), lambda c: c.call("offer.set", {"on": True}))


def sv3():
    """the owner's pause closes it"""
    closes("SV3", lambda c: c.call("share.pause", {"for_s": 3600}))


def sv4():
    """a metered line closes it; so does a list of roles without block"""
    closes("SV4", lambda c: c.call("offer.set", {"metered": True}), lambda c: c.call("offer.set", {"metered": False}))
    closes("SV4b", lambda c: c.call("offer.set", {"roles": "relay,verifier"}), lambda c: c.call("offer.set", {"roles": "block,relay,verifier"}))


def sv5():
    """an answer under way ends when the door closes: a slow reader of a large file is cut within seconds"""
    big = b"".join(hashlib.sha256(b"P146 a large store file %d" % i).digest() for i in range(1 << 20))   # 32 MB
    e, _ = engine("normal", start=False)
    h = store_file(e, big)
    e.start()
    try:
        c = e.chan()
        wait_for(lambda: node_state(c) == "up", 15)
        agree(c)
        c.call("offer.set", {"up_kbit": 8000})   # a megabyte a second: 32 seconds of it
        port = wait_for(lambda: door(e), 10)
        s = socket.create_connection(("127.0.0.1", port), timeout=20)
        s.sendall(("GET /%s HTTP/1.0\r\n\r\n" % h).encode())
        got = s.recv(65536)
        c.call("offer.set", {"on": False})
        t0 = time.time()
        n = len(got)
        try:
            while True:
                b = s.recv(65536)
                if not b:
                    break
                n += len(b)
        except OSError:
            pass
        took = time.time() - t0
        s.close()
        ok = got.startswith(b"HTTP/1.0 200") and n < len(big) and took < 8
        report("SV5", ok, f"the answer began {got[:12]!r}; cut at {n} of {len(big)} bytes, {took:.1f} s after sharing was turned off (147.2, SV-I3; timing: counted after ten passes)")
        c.close()
    finally:
        e.close()


TESTS = {"SV1": sv1, "SV2": sv2, "SV3": sv3, "SV4": sv4, "SV5": sv5}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
