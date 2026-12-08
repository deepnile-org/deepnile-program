#!/usr/bin/env python3
"""A fake mt-node for the engine's profile tests (docs/program-spec.md 52, round P35): started from a test profile, it
speaks link-spec 11's control (a loopback TCP port; the first line `auth <token>`, then one command: `status` or
`quit`) and says link-spec 12's EV1 lines. Its words are the role's argv: fake_node.py MODE MARKDIR VERSION (the profile's
version, so the suite follows each profile the network brings), then the profile's options (--ctl HOST:PORT, --ctl-token FILE, the rest ignored).
    normal   up; answers status; quit ends it (EV1 stop, exit 0)
    meterfull, meternear  as normal, and after 0.5 s its meter line with that state (program-spec 84.3)
    events   as normal, and after 0.5 s: partner up, a line for people, meter near, relay trial, owner paired;
             after 1.5 s: partner down
    mute     its control port accepts and never answers
    oldver   says a version other than the profile's (mt-node v0.0.0)
    exit2    exits 2 at once (its options refused)
    udpheld  at its first start only: link-spec 13's line for its --udp port held, exit 4; then as normal
    ctlheld  at its first start only: link-spec 13's line for its --ctl port held, exit 4; then as normal
    udpheld_ev, ctlheld_ev  as udpheld and ctlheld, but v9.6s's EV1 stop (port_held, which) and nothing on its error
             stream (program-spec 69, NS-E1)
    ctlheld3 as normal, but its third start (the third node-<pid>.json in MARKDIR): its --ctl port held, exit 4
    portserr as normal, but `open-ports` is answered with an `err` line (link-spec 15)
    errctl3  portserr and ctlheld3 together
`open-ports LIST` (link-spec 15) is answered `ok N` and kept in MARKDIR/node-ports-<pid>.txt with the monotonic clock's time;
in portserr and errctl3 the ask answered `err` is kept in MARKDIR/node-portserr-<pid>.txt (its list, both clocks, the pid).
`pake ...` (link-pake-spec 12.2; program-spec 92, P83) is kept in MARKDIR/node-pake-<pid>.txt and answered as
MARKDIR/pake.json scripts it, read at each line: {"show"|"enter"|"cancel"|"approve yes"|"approve no"|"key"|"history"|
"history give": {"answer": the line, "events": [[seconds after the one before, a pake event's fields], ...]}, "status":
the PAKE line}. Its events say the side of the last show (home) or enter (new). `pake history HEX` (H's, 12.8) is
"history give", `pake history` (N's read) "history"; a trailing `own` (12.8) changes nothing here. Without a script:
show answers `code 428913705 life 300` then `showing` (5 tries left); enter `ok` then `looking`; cancel `ok` then
`failed` "cancelled"; key `err no key yet`; history `err no history here`; the rest `ok`. An event's "_write": [PATH,
TEXT] is written to PATH (then left out of the event), as the node writes its .owner before its done (P84).
It writes MARKDIR/node-<pid>.json: its argv, its environment, the SHA-256 of the token its file held (never the
token itself) and when it started (`at` by the wall clock, `mono` by the monotonic one the suites order by: the pids'
order is not the starts', and a wall clock can step back, E.16 (i)), and MARKDIR/node-stop-<pid>.txt: "quit" or "signal".
"""
import glob
import hashlib
import json
import os
import signal
import socket
import sys
import threading
import time

from procenv import given_env, mono   # P82d: the clock and the environment the Mac's Python does not give as they are

mode, mark, version = sys.argv[1], sys.argv[2], sys.argv[3]
opts = sys.argv[4:]
pid = os.getpid()


def opt(name):
    return opts[opts.index(name) + 1] if name in opts and opts.index(name) + 1 < len(opts) else ""


def say(ev):
    sys.stdout.write("EV1 " + json.dumps(ev, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def stopped(how):
    with open(os.path.join(mark, f"node-stop-{pid}.txt"), "w") as f:
        f.write(how + "\n")
    say({"ev": "stop", "why": "quit"})
    sys.stdout.flush()
    os._exit(0)


if mode == "exit2":
    sys.stderr.write("--ctl with --ctl-token: a loopback address only\n")
    sys.exit(2)
tokfile = opt("--ctl-token")
token = open(tokfile, encoding="ascii").read().strip() if tokfile else ""
with open(os.path.join(mark, f"node-{pid}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv, "env": given_env(), "token_sha": hashlib.sha256(token.encode()).hexdigest(),
               "token_file": tokfile, "at": time.time(), "mono": mono(), "cwd": os.getcwd()}, f)   # program-spec 78 (WD-I1); mono: E.16 (i)
if mode in ("udpheld_ev", "ctlheld_ev") and not os.path.exists(os.path.join(mark, "held-once")):   # program-spec 69
    open(os.path.join(mark, "held-once"), "w").close()
    say({"ev": "stop", "why": "port_held", "which": "udp" if mode == "udpheld_ev" else "control"})
    sys.exit(4)
if mode in ("udpheld", "ctlheld") and not os.path.exists(os.path.join(mark, "held-once")):
    open(os.path.join(mark, "held-once"), "w").close()
    why = "the port cannot be had: another program is using it (the system's error 10048): exit 4 (link-spec 13)"
    sys.stderr.write((f"bind udp {opt('--udp')} failed: " if mode == "udpheld" else f"control {opt('--ctl')} failed: ") + why + "\n")
    sys.stderr.flush()
    sys.exit(4)
if mode in ("ctlheld3", "errctl3") and len(glob.glob(os.path.join(mark, "node-[0-9]*.json"))) == 3:
    sys.stderr.write(f"control {opt('--ctl')} failed: the port cannot be had: another program is using it (the system's error 10048): exit 4 (link-spec 13)\n")
    sys.stderr.flush()
    sys.exit(4)
signal.signal(signal.SIGBREAK if sys.platform == "win32" else signal.SIGTERM, lambda *_: stopped("signal"))
say({"ev": "start", "version": "mt-node v0.0.0" if mode == "oldver" else version, "schema": 1})
sys.stdout.write("mt-node: the control port listens (a line for people)\n")
sys.stdout.flush()

host, port = opt("--ctl").rsplit(":", 1)
srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((host, int(port)))
srv.listen(16)


def serve(c):
    try:
        c.settimeout(2)
        if mode == "mute":
            time.sleep(5)
            return
        buf = b""
        while buf.count(b"\n") < 2:
            got = c.recv(4096)
            if not got:
                return
            buf += got
        first, cmd = buf.split(b"\n")[:2]
        if first != ("auth " + token).encode():
            return   # nothing done, nothing answered (CTL-I1)
        if cmd == b"status":
            c.sendall(b"CTL token=on served=1 refused=0 late=0 http=0 long=0 dropped=0 waiting=0\n")
        elif cmd.startswith(b"open-ports "):
            lst = cmd[len(b"open-ports "):].decode()
            if mode in ("portserr", "errctl3"):   # the ask kept too, apart from the taken lists (E.16 (i): RP23 reads it)
                with open(os.path.join(mark, f"node-portserr-{pid}.txt"), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"list": lst, "mono": mono(), "at": time.time(), "pid": pid}) + "\n")
                c.sendall(b"err open-ports takes one list: P,P,... (1 to 65535) or - for none\n")
            else:
                with open(os.path.join(mark, f"node-ports-{pid}.txt"), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"list": lst, "mono": mono()}) + "\n")
                c.sendall(f"ok {0 if lst == '-' else len(lst.split(','))}\n".encode())
        elif cmd.startswith(b"dir friend "):   # program-spec 133 (P135): directory-spec 3b.10's lines, as MARKDIR/friends.json scripts them
            c.sendall(friend(cmd.decode("utf-8", "replace")).encode())
        elif cmd.startswith(b"pake ") and cmd.split()[-2:] in ([b"friend", b"sign"], [b"cancel", b"friend"]):   # the friend's slot (3b.10)
            c.sendall((frpake(cmd.decode("utf-8", "replace")) + "\n").encode())
        elif cmd.startswith(b"pake "):   # program-spec 92 (P83): link-pake-spec 12.2's lines, as MARKDIR/pake.json scripts them
            c.sendall((pake(cmd.decode("utf-8", "replace")) + "\n").encode())
        elif cmd.startswith(b"dir want ") or cmd.startswith(b"dir drop "):   # program-spec 72 (CS-E2): recorded, taken
            with open(os.path.join(mark, f"node-dir-{pid}.txt"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"line": cmd.decode(), "mono": mono()}) + "\n")
            c.sendall(b"ok\n")
        elif cmd.startswith(b"dir owner "):   # program-spec 132 (P134): directory-spec 3b.9's lines, as MARKDIR/devices.json scripts them
            c.sendall(owner(cmd.decode("utf-8", "replace")).encode())
        elif cmd == b"quit":
            c.sendall(b"quitting\n")
            c.close()
            stopped("quit")
    except OSError:
        pass
    finally:
        try:
            c.close()
        except OSError:
            pass


def owner(line):
    """`dir owner devices|name|revoke|look|stat` (directory-spec 3b.9; program-spec 132, P134). MARKDIR/devices.json:
    {"lines": [DEVICE lines], "revoked": bool, "raw": a whole answer instead, "name": the answer to name, "revoke": the
    answer to revoke}; no file: `ok 0`. Each line taken is kept in MARKDIR/node-owner-<pid>.txt; a name and a revoke
    that answer ok change the script's line of that key, as the real node's next answer would show them"""
    with open(os.path.join(mark, f"node-owner-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "mono": mono()}) + "\n")
    fn = os.path.join(mark, "devices.json")
    try:
        with open(fn, encoding="utf-8") as f:
            sc = json.load(f)
    except (OSError, ValueError):
        sc = {}
    w = line.split(" ")
    what = w[2] if len(w) > 2 else ""
    if what == "devices":
        if "raw" in sc:
            return sc["raw"]
        lines = sc.get("lines", [])
        return ("REVOKED from=1765000000\n" if sc.get("revoked") else "") + "".join(x + "\n" for x in lines) + f"ok {len(lines)}\n"
    if what in ("look", "stat"):
        return "ok\n"
    if what in ("name", "revoke") and len(w) >= 4:
        ans = sc.get(what, "ok")
        if ans == "ok":
            out = []
            for x in sc.get("lines", []):
                t = x.split(" ")
                if len(t) > 1 and t[1] == w[3]:
                    if what == "revoke":
                        t = ["revoked=1765200000" if y.startswith("revoked=") else "up=0" if y.startswith("up=") else y for y in t]
                    elif len(w) >= 6:
                        t = ["name=" + w[4] if y.startswith("name=") else "system=" + w[5] if y.startswith("system=") else y for y in t]
                x = " ".join(t)
                out.append(x)
            sc["lines"] = out
            tmp = fn + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(sc, f)
            os.replace(tmp, fn)
            say({"ev": "owner", "what": "devices"})
        return ans + "\n"
    if what in ("recnew", "recno", "recstat"):   # program-spec 135 (P137): directory-spec 3b.11's lines, as MARKDIR/recnew.json scripts them
        rf = os.path.join(mark, "recnew.json")
        try:
            with open(rf, encoding="utf-8") as f:
                rs = json.load(f)
        except (OSError, ValueError):
            return "bad: dir owner ...\n"   # no script: a node older than 3b.11

        def keep():
            with open(rf + ".tmp", "w", encoding="utf-8") as f:
                json.dump(rs, f)
            os.replace(rf + ".tmp", rf)
        if what == "recstat":
            if "raw" in rs:
                return rs["raw"]
            st = "REC state=waiting left=%d mine=%d hash=%s" % (rs.get("left", 172800), rs.get("mine", 0), "ab" * 8) if rs.get("state") == "waiting" else "REC state=none"
            return st + "\n" + ("OWNREC " + rs["ownrec"] + "\n" if rs.get("ownrec") else "") + "ok\n"
        if what == "recnew" and len(w) >= 6:
            ans = rs.get("recnew", "ok applied")
            if ans == "ok applied":
                rs["ownrec"] = w[3]
                rs["state"] = "none"
                keep()
                say({"ev": "recnew", "what": "applied"})
            elif ans.startswith("ok waiting"):
                rs["state"] = "waiting"
                rs["left"] = int(ans.split()[2])
                rs["mine"] = 1
                rs["pending"] = w[3]
                keep()
                say({"ev": "recnew", "what": "waiting"})
            return ans + "\n"
        if what == "recno":
            if rs.get("state") != "waiting":
                return "err recno: none waits\n"
            if rs.get("recno", "ok") != "ok":
                return rs["recno"] + "\n"
            rs["state"] = "none"
            rs.pop("pending", None)
            keep()
            say({"ev": "recnew", "what": "cancelled"})
            return "ok\n"
    return "bad: dir owner ...\n"


def fr_script():
    try:
        with open(os.path.join(mark, "friends.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def fr_keep(sc):
    fn = os.path.join(mark, "friends.json")
    with open(fn + ".tmp", "w", encoding="utf-8") as f:
        json.dump(sc, f)
    os.replace(fn + ".tmp", fn)


def friend(line):
    """`dir friend list|name|end|look` (directory-spec 3b.10; program-spec 133, P135). MARKDIR/friends.json: {"lines":
    [FRIEND and FDEV lines], "raw": a whole answer instead, "name" and "end": their answers, "pake": the friend's slot
    (frpake)}; no file: `bad: dir friend` (an older node). Each line taken is kept in MARKDIR/node-friend-<pid>.txt; a name
    and an end that answer ok change the script's lines, as the real node's next answer would show them"""
    with open(os.path.join(mark, f"node-friend-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "mono": mono()}) + "\n")
    if not os.path.exists(os.path.join(mark, "friends.json")):
        return "bad: dir friend\n"
    sc = fr_script()
    w = line.split(" ")
    what = w[2] if len(w) > 2 else ""
    if what == "list":
        if "raw" in sc:
            return sc["raw"]
        lines = sc.get("lines", [])
        return "".join(x + "\n" for x in lines) + f"ok {len([x for x in lines if x.startswith('FRIEND ')])}\n"
    if what == "look":
        return "ok\n"
    if what in ("name", "end") and len(w) >= 4:
        ans = sc.get(what, "ok")
        if ans == "ok":
            out = []
            for x in sc.get("lines", []):
                t = x.split(" ")
                if len(t) > 1 and t[1] == w[3]:
                    if what == "end":
                        if t[0] == "FDEV":
                            continue
                        t = ["state=ended" if y.startswith("state=") else y for y in t]
                    elif len(w) >= 5 and t[0] == "FRIEND":
                        t = ["name=" + w[4] if y.startswith("name=") else y for y in t]
                out.append(" ".join(t))
            sc["lines"] = out
            fr_keep(sc)
            say({"ev": "friend", "what": "ended" if what == "end" else "name"})
        return ans + "\n"
    return "bad: dir friend ...\n"


FRPAKE = {"side": ""}
FRPAKE_DEFAULT = {"show": {"answer": "code 517204963 life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}]]},
                  "enter": {"answer": "ok", "events": [[0.1, {"state": "looking"}]]},
                  "cancel": {"answer": "ok", "events": [[0.05, {"state": "failed", "why": "cancelled"}]]}}


def frpake(line):
    """the friend's slot (3b.10): `pake show NAME friend sign`, `pake enter CODE - - NAME friend sign`, `pake cancel friend`,
    kept in MARKDIR/node-frpake-<pid>.txt and answered as friends.json's "pake" scripts it ({"show"|"enter"|"cancel":
    {"answer", "events"}}). Its events carry "kind": "friend"; an event's "_lines": [lines] are added to the script's
    lines first (the new friend, as the real node's next list would show him)"""
    with open(os.path.join(mark, f"node-frpake-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "mono": mono()}) + "\n")
    words = line.split()
    key = words[1] if len(words) > 1 else ""
    if key in ("show", "enter"):
        FRPAKE["side"] = "home" if key == "show" else "new"
    step = fr_script().get("pake", {}).get(key, FRPAKE_DEFAULT.get(key, {"answer": "ok", "events": []}))
    side = FRPAKE["side"]

    def later():
        for d, ev in step.get("events", []):
            time.sleep(d)
            ev = dict(ev)
            add = ev.pop("_lines", None)
            if add:
                sc = fr_script()
                sc["lines"] = sc.get("lines", []) + add
                fr_keep(sc)
            say(dict({"ev": "pake", "kind": "friend", "side": side}, **ev))
            if add:
                say({"ev": "friend", "what": "made"})
    threading.Thread(target=later, daemon=True).start()
    return step.get("answer", "ok")


PAKE = {"side": ""}
PAKE_DEFAULT = {"show": {"answer": "code 428913705 life 300", "events": [[0.1, {"state": "showing", "tries_left": 5}]]},
                "enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}]]},
                "cancel": {"answer": "ok", "events": [[0.05, {"state": "failed", "why": "cancelled"}]]},
                "key": {"answer": "err no key yet", "events": []},   # link-pake-spec 12.8 (P84): before any pairing
                "history": {"answer": "err no history here", "events": []}}


def pake(line):
    with open(os.path.join(mark, f"node-pake-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "mono": mono()}) + "\n")
    try:
        with open(os.path.join(mark, "pake.json"), encoding="utf-8") as f:
            script = json.load(f)
    except (OSError, ValueError):
        script = {}
    words = line.split()
    key = words[1] if len(words) > 1 else ""
    if key == "approve" and len(words) > 2:
        key = "approve " + words[2]
    if key == "history" and len(words) > 2:   # 12.8: H's sealed history key given; N's read has no word after it
        key = "history give"
    if key == "status":
        return script.get("status", "PAKE state=IDLE")
    if key in ("show", "enter"):
        PAKE["side"] = "home" if key == "show" else "new"
    step = script.get(key, PAKE_DEFAULT.get(key, {"answer": "ok", "events": []}))
    side = PAKE["side"]

    def later():
        for d, ev in step.get("events", []):
            time.sleep(d)
            ev = dict(ev)
            w = ev.pop("_write", None)
            if w:   # 12.8 (P84): the node writes <device key file>.owner before it says done; the script names it
                with open(w[0], "w", encoding="ascii", newline="\n") as f:
                    f.write(w[1])
            say(dict({"ev": "pake", "side": side}, **ev))
    threading.Thread(target=later, daemon=True).start()
    return step.get("answer", "ok")


def meter(state):
    time.sleep(0.5)
    say({"ev": "meter", "month": "2026-12", "state": state, "used_mb": 1000 if state == "full" else 900, "ceiling_mb": 1000})


def events():
    time.sleep(0.5)
    say({"ev": "partner", "name": "lab", "partner": "lab", "state": "up", "via": "direct"})
    sys.stdout.write("partner lab up via direct (a line for people: EV1-like words, never taken)\n")
    sys.stdout.flush()
    say({"ev": "meter", "month": "2026-11", "state": "near", "used_mb": 900, "ceiling_mb": 1000})
    say({"ev": "relay", "state": "trial", "why": ""})
    say({"ev": "owner", "what": "paired", "owner": "0123456789abcdef"})
    say({"ev": "fallback", "state": "used", "why": "no member could be asked yet"})
    time.sleep(1.0)
    say({"ev": "partner", "name": "lab", "partner": "lab", "state": "down", "why": "it went quiet"})


def accept():
    while True:
        c, _ = srv.accept()
        threading.Thread(target=serve, args=(c,), daemon=True).start()


if mode == "events":
    threading.Thread(target=events, daemon=True).start()
if mode in ("meterfull", "meternear"):
    threading.Thread(target=meter, args=(mode[5:],), daemon=True).start()
threading.Thread(target=accept, daemon=True).start()
while True:   # the main thread sleeps in short steps, so Ctrl+Break and SIGTERM reach their handler at once
    time.sleep(0.05)
