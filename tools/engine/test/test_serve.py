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

# ---- section 156 (round P148): the store's door told to the node. Written, not run; they need dn-engine-p148.exe
# (DN_ENGINE). The engine's 60 s between two lines is 3 s here (the suite's clock, 0.05)
def store_script(e, **sc):
    """MARKDIR/store.json for fake_node.py's `store-port` (without the file the node is one before v9.8x)"""
    import json
    fn = os.path.join(e.marks, "store.json")
    with open(fn + ".w", "w", encoding="utf-8") as f:
        json.dump(sc, f)
    os.replace(fn + ".w", fn)


def store_lines(e):
    """the `store-port` lines the node was given, with its answers, in order"""
    import glob
    import json
    out = []
    for fn in glob.glob(os.path.join(e.marks, "node-store-*.txt")):
        with open(fn, encoding="utf-8") as f:
            out += [json.loads(x) for x in f if x.strip()]
    return sorted(out, key=lambda x: x["at"])


def started_x(sc=None, member=None):
    e, _ = engine("normal", member=member, start=False)
    store_file(e)
    if sc is not None:
        store_script(e, **sc)
    e.start()
    c = e.chan()
    wait_for(lambda: node_state(c) == "up", 15)
    return e, c


def sv6():
    """the door opens: the node is told its port and admits it; it closes: `-` is the last word"""
    e, c = started_x({})
    try:
        agree(c)
        port = wait_for(lambda: door(e), 10)
        told = wait_for(lambda: [x for x in store_lines(e) if x["line"] == "store-port %s" % port and x["said"] == "ok %s" % port], 10)
        # P157c: the node's file holds its line before its answer is even sent, and the engine reads that answer on its
        # next pass (156.2: every 100 ms, outside its lock), so the log's line comes after it; counted at once, it was 0
        # (P156). Waited for (5 s), then counted: said once
        wait_for(lambda: "admitted the store's door" in e.log(), 5)
        adm = e.log().count("admitted the store's door")
        c.call("offer.set", {"on": False})
        shut = wait_for(lambda: door(e) is None, 10)
        ls = store_lines(e)
        last = ls[-1] if ls else {}
        only = all(x["line"] in ("store-port %s" % port, "store-port -") for x in ls)
        ok = bool(port) and bool(told) and adm == 1 and bool(shut) and last.get("line") == "store-port -" and last.get("said") == "ok -" and only
        report("SV6", ok, f"open {bool(port)}; the node told the door's own port and said ok {bool(told)}; the log says admitted {adm} time(s); closed: the last line {last.get('line')!r} "
               f"answered {last.get('said')!r}; no other line {only} (156.1, 156.2, SV-I6)")
        c.close()
    finally:
        e.close()


def sv7():
    """the same line again while the door stays open; a node that started again is told at once"""
    import signal
    e, c = started_x({})
    try:
        agree(c)
        port = wait_for(lambda: door(e), 10)
        again = wait_for(lambda: len([x for x in store_lines(e) if x["line"] == "store-port %s" % port]) >= 3, 20)
        ls = [x for x in store_lines(e) if x["line"] == "store-port %s" % port]
        gaps = [round(b["at"] - a["at"], 1) for a, b in zip(ls, ls[1:])]
        paced = bool(gaps) and all(1.5 <= g <= 9 for g in gaps[:2])   # 60 s on the suite's clock is 3 s
        pid0 = ls[0]["pid"] if ls else 0
        if pid0:
            os.kill(pid0, signal.SIGTERM)
        fresh = wait_for(lambda: [x for x in store_lines(e) if x["pid"] != pid0 and x["line"].startswith("store-port ") and x["line"] != "store-port -"], 40)
        same_door = bool(fresh) and fresh[0]["line"] == "store-port %s" % door(e)
        ok = bool(port) and bool(again) and paced and same_door
        report("SV7", ok, f"told again while open {bool(again)}, the gaps {gaps[:3]} s (3 s is the engine's minute here: {paced}); the node stopped and started again: told the door at once "
               f"{same_door} (156.1, SV-I6; timing: counted after ten passes)")
        c.close()
    finally:
        e.close()


def sv8():
    """a node before v9.8x: one line, `?`, never a second; the door still serves this computer"""
    e, c = started_x(None)
    try:
        agree(c)
        port = wait_for(lambda: door(e), 10)
        wait_for(lambda: store_lines(e), 10)
        wait_for(lambda: False, 8.0)   # more than two of the engine's minutes on the suite's clock
        ls = store_lines(e)
        h, body = get(port, "/" + SHA) if port else (None, b"")
        said = e.log().count("does not know the store's door")
        c.call("offer.set", {"on": False})
        wait_for(lambda: door(e) is None, 10)
        after = store_lines(e)
        ok = bool(port) and len(ls) == 1 and ls[0]["said"] == "?" and (h or "").startswith("HTTP/1.0 200") and body == BODY and said == 1 and len(after) == 1
        report("SV8", ok, f"lines sent {[x['line'].split(' ')[0] for x in ls]} answered {[x['said'] for x in ls]}; the door still serves this computer {body == BODY}; said in the log {said} time(s); "
               f"nothing told at its closing {len(after) == 1} (156.2, 156.4)")
        c.close()
    finally:
        e.close()


def sv9():
    """a port the node keeps for something else: another port is drawn and told; after three the engine waits"""
    e, c = started_x({"refuse_first": 2})
    try:
        agree(c)
        okd = wait_for(lambda: [x for x in store_lines(e) if x["said"].startswith("ok ")], 20)
        ls = store_lines(e)
        ports = [x["line"].split(" ")[1] for x in ls[:3]]
        moved = len(set(ports)) == 3 and [x["said"][:2] for x in ls[:3]] == ["er", "er", "ok"] and str(door(e)) == ports[2]
        c.close()
    finally:
        e.close()
    e, c = started_x({"refuse_first": 99})
    try:
        agree(c)
        gave = wait_for(lambda: "refused three ports" in e.log(), 20)
        n3 = len(store_lines(e))
        still = door(e)
        h, body = get(still, "/" + SHA) if still else (None, b"")
        ok2 = bool(gave) and n3 == 3 and bool(still) and body == BODY
        c.close()
    finally:
        e.close()
    report("SV9", bool(okd) and moved and ok2, f"two refusals then admitted on a third port {moved} ({ports}); every port refused: three asked {n3}, then the engine waits its minute with the door "
           f"serving this computer {body == BODY} (156.2)")


def sv10():
    """the store's port is in no open-ports list, and in the log only where a test's note names it"""
    from test_profile import member_up, ports_sent
    e, c = started_x({}, member="normal")
    try:
        agree(c)
        port = wait_for(lambda: door(e), 10)
        wait_for(lambda: member_up(c), 30)
        wait_for(lambda: ports_sent(e), 10)
        wait_for(lambda: [x for x in store_lines(e) if x["said"].startswith("ok ")], 10)
        lists = [x["list"] for x in ports_sent(e)]
        clean = bool(lists) and all(str(port) not in x.split(",") for x in lists)
        named = [ln for ln in e.log().splitlines() if str(port) in ln and "test: port" not in ln]
        ok = bool(port) and clean and not named
        report("SV10", ok, f"the lists the node took by open-ports {lists}: none names the store's port {clean}; log lines naming it outside the test's note: {len(named)} (156.3, SV-I7)")
        c.close()
    finally:
        e.close()


TESTS.update({"SV6": sv6, "SV7": sv7, "SV8": sv8, "SV9": sv9, "SV10": sv10})


if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
