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
`dir pay ...` (economy-protocol-spec 15.6, mt-node v9.8s; program-spec 138.11, P144) is answered in the node's forms as
MARKDIR/pay.json scripts it (see pay() below); with no such file: `err pay: not on`, a node with no path to the ledger.
Round P147 (program-spec 149): `status` adds the line MARKDIR/dirline.txt holds (the node's DIR line with suspends=,
relay_dir= and quiet=) when that file exists; a DEVICE line's rec-by= and the PAKE line's again= are the scripts' own
text (devices.json's lines, pake.json's "status"); pay() plays mt-node v9.8w's pay forms under "w": true.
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
            more = b""
            try:   # program-spec 149.6 (P147): the node's DIR line, as a test wrote it
                with open(os.path.join(mark, "dirline.txt"), "rb") as f:
                    more = f.read().strip() + b"\n"
            except OSError:
                pass
            c.sendall(b"CTL token=on served=1 refused=0 late=0 http=0 long=0 dropped=0 waiting=0\n" + more)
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
        elif cmd == b"store-port" or cmd.startswith(b"store-port "):   # program-spec 156 (P148): link-spec 15a's line, as MARKDIR/store.json scripts it
            c.sendall(store(cmd.decode("utf-8", "replace")).encode())
        elif cmd.startswith(b"dial "):   # program-spec 161 (P149): link-spec 15b's `dial CARDFILE store`, as MARKDIR/dial.json scripts it
            c.sendall(dial(cmd.decode("utf-8", "replace")).encode())
        elif cmd.startswith(b"dir friend "):   # program-spec 133 (P135): directory-spec 3b.10's lines, as MARKDIR/friends.json scripts them
            c.sendall(friend(cmd.decode("utf-8", "replace")).encode())
        elif cmd.startswith(b"pake ") and cmd.split()[-2:] in ([b"friend", b"sign"], [b"cancel", b"friend"], [b"status", b"friend"]):   # the friend's slot (3b.10)
            c.sendall((frpake(cmd.decode("utf-8", "replace")) + "\n").encode())
        elif cmd.startswith(b"pake "):   # program-spec 92 (P83): link-pake-spec 12.2's lines, as MARKDIR/pake.json scripts them
            c.sendall((pake(cmd.decode("utf-8", "replace")) + "\n").encode())
        elif cmd.startswith(b"dir want ") or cmd.startswith(b"dir drop "):   # program-spec 72 (CS-E2): recorded, taken
            with open(os.path.join(mark, f"node-dir-{pid}.txt"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"line": cmd.decode(), "mono": mono()}) + "\n")
            c.sendall(b"ok\n")
        elif cmd == b"dir holders" or cmd.startswith(b"dir holders "):   # program-spec 168 (P151): directory-spec 10.17.1's line, as MARKDIR/dial.json's "holders" scripts it
            c.sendall(holders(cmd.decode("utf-8", "replace")).encode())
        elif cmd.startswith(b"dir owner "):   # program-spec 132 (P134): directory-spec 3b.9's lines, as MARKDIR/devices.json scripts them
            c.sendall(owner(cmd.decode("utf-8", "replace")).encode())
        elif cmd == b"dir pay" or cmd.startswith(b"dir pay "):   # program-spec 138.11 (P144): economy-protocol-spec 15.6's lines, as MARKDIR/pay.json scripts them
            c.sendall(pay(cmd.decode("utf-8", "replace")).encode())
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
    that answer ok change the script's line of that key, as the real node's next answer would show them.
    P142, the real node's forms (mt-node v9.8m to v9.8q): a name or a revoke the script gives no answer for is refused
    as the node refuses it, each line beginning `bad:` ("home": false in the script: a node without --owner-key; a key
    that is not 64 hex; one that is no line of the list; the home computer removed; a removed computer renamed; the
    node's refusal of a name too long is not played: the engine fits a name before it sends it). recstat says v9.8q's `due=` and `hear=` ("old": true: v9.8p's line without them); recnew while a
    change waits is `err recnew: one waits` and "home": false `err recnew: not the home`; recno with "removed": true
    `err recno: this computer was removed`"""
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
        ans = sc.get(what) or owner_refusal(sc, what, w) or "ok"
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
            if rs.get("state") == "waiting" and not rs.get("old"):   # v9.8q: the two days passed and the others still heard (3b.11's return rule)
                due = int(rs.get("due", 1 if rs.get("left", 172800) <= 0 else 0))
                st += " due=%d hear=%d soon=%d" % (due, rs.get("hear", 3600 if due else 0), rs.get("soon", 0))   # soon=: v9.8u
            if rs.get("stat_wait"):   # P145 (program-spec 143.6): the answer is what the node held when the line came, said that many seconds later
                time.sleep(float(rs["stat_wait"]))
            rec = rs.get("ownrec", "")
            if not rec and rs.get("ownrec_file"):   # P142: the record the home's own file holds (written after the script, at the engine's start)
                try:
                    with open(rs["ownrec_file"], encoding="ascii") as f:
                        rec = f.read().strip()
                except OSError:
                    rec = ""
            return st + "\n" + ("OWNREC " + rec + "\n" if rec else "") + "ok\n"
        if what == "recnew" and len(w) >= 6:
            if rs.get("home") is False:
                return "err recnew: not the home\n"
            if rs.get("state") == "waiting":
                return "err recnew: one waits\n"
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
            if rs.get("removed"):
                return "err recno: this computer was removed\n"
            if "cancel_once" in rs:   # P145 (143.10): the change ended a moment before this line, by the cause the script names ("": a node before v9.8u, no why)
                why = rs.pop("cancel_once")
                rs["state"] = "none"
                rs.pop("pending", None)
                keep()
                say(dict({"ev": "recnew", "what": "cancelled"}, **({"why": why} if why else {})))
                return "err recno: none waits\n"
            if rs.get("state") != "waiting":
                return "err recno: none waits\n"
            if rs.get("recno", "ok") != "ok":
                return rs["recno"] + "\n"
            rs["state"] = "none"
            rs.pop("pending", None)
            keep()
            say(dict({"ev": "recnew", "what": "cancelled"}, **({} if rs.get("old") else {"why": "stop-here"})))   # v9.8u: this computer's own stop
            return "ok\n"
    return "bad: dir owner ...\n"


PAY_LOCK = threading.Lock()
MARK_LOCK = threading.Lock()   # P157a: one append at a time to a MARKDIR file: on Windows two connections' threads
                               # appending at once overwrote each other's line (the C runtime's append is a seek, then
                               # a write), and a suite read a line that is not JSON (CRD20, CRD53 in P156)
PAYP = {"held": None, "asking": None, "anchors": set(), "floor_known": False}   # the one page the node holds, the one it asks for, the marks of the pages above


def pay_addr_ok(a):
    """THE FAKE'S OWN CHECK, named: the real address's check (economy-protocol-spec 14.1) is the node's and the ledger's and
    is not written here. A fake address is 18 bytes and the first 2 bytes of BLAKE2b-256 over a fixed text of this fake and
    those 18; test_credits.py makes its addresses by the same rule."""
    if len(a) != 40 or any(ch not in "0123456789abcdef" for ch in a):
        return False
    raw = bytes.fromhex(a)
    return hashlib.blake2b(b"fake pay address check" + raw[:18], digest_size=32).digest()[:2] == raw[18:]


def pay_script():
    try:
        with open(os.path.join(mark, "pay.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def pay_keep(sc):
    fn = os.path.join(mark, "pay.json")
    with open(fn + ".tmp", "w", encoding="utf-8") as f:
        json.dump(sc, f)
    os.replace(fn + ".tmp", fn)


def pay_change(fn):
    """read the script, change it, keep it: one move at a time (the fates' threads and the control's meet here)"""
    with PAY_LOCK:
        sc = pay_script() or {}
        out = fn(sc)
        pay_keep(sc)
        return out


def pay_time(sc, name):
    if name + "_ago" in sc:
        return max(0, int(time.time() - sc[name + "_ago"]))
    return int(sc.get(name + "_at", 0))


STOREP = {"refused": 0}
SEEDP = {}   # program-spec 169 (P151): `dir pay seeded`: by (device, model, unit): the count's seq and its summed amount


def qsplit(line):
    """link-spec 15c's cut of a `dial` line (mt-node v9.8zc): (the words, None), or (None, the refusal's text). A word
    whose first character is a quote runs to the next quote no backslash stands before; inside it a backslash stands
    before a quote or a backslash alone"""
    w, i, n = [], 0, len(line)
    while i < n:
        while i < n and line[i] == " ":
            i += 1
        if i >= n:
            break
        if line[i] != '"':
            j = i
            while j < n and line[j] != " ":
                j += 1
            w.append(line[i:j])
            i = j
            continue
        v, j, closed = "", i + 1, False
        while j < n:
            ch = line[j]
            if ch == '"':
                closed = True
                j += 1
                break
            if ch == "\\":
                if j + 1 >= n or line[j + 1] not in '"\\':
                    return None, "in a quoted word a backslash stands before a quote or a backslash alone"
                v += line[j + 1]
                j += 2
                continue
            v += ch
            j += 1
        if not closed:
            return None, "a quoted word with no closing quote"
        if j < n and line[j] != " ":
            return None, "a space after a quoted word's closing quote"
        if not v:
            return None, "an empty quoted word"
        w.append(v)
        i = j
    return w, None


def holders(line):
    """`dir holders MODELHEX` (directory-spec 10.17.1, mt-node v9.8zc; program-spec 168.7). Kept with its answer in
    MARKDIR/node-holders-<pid>.txt (apart from the dials' file: the older cases count that one's lines). MARKDIR/dial.json's "holders":
    absent -> a node before v9.8zc (the `dir` usage line); a text -> that whole answer; a list of rows
    {"key" (64 hex), "block" ("F-L" or "-"), "disk" ("F-L,F-L" or "-"), "door", "card" (a bare name or "-")} -> the
    HOLDER lines and `ok N`"""
    try:
        with open(os.path.join(mark, "dial.json"), encoding="utf-8") as f:
            sc = json.load(f)
    except (OSError, ValueError):
        sc = None
    w = line.split(" ")
    hs = (sc or {}).get("holders")
    if hs is None:
        out = "bad: dir want|drop MODELHEX FIRST LAST | dir invite FILE | dir relays | dir status\n"
    elif isinstance(hs, str):
        out = hs
    elif len(w) != 3:
        out = "bad: dir holders MODELHEX\n"
    elif len(w[2]) != 32 or any(ch not in "0123456789abcdef" for ch in w[2]):
        out = "bad: the model hash is 32 lower-case hex characters\n"
    else:
        out = "".join("HOLDER key=%s block=%s disk=%s door=%s card=%s\n" % (r.get("key", "a" * 64), r.get("block", "-"), r.get("disk", "-"), r.get("door", 40123), r.get("card", "-")) for r in hs)
        out += "ok %d\n" % len(hs)
    with MARK_LOCK, open(os.path.join(mark, f"node-holders-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "said": out.split("\n")[0], "mono": mono(), "at": time.time(), "pid": pid}) + "\n")
    return out


def dial(line):
    """`dial CARDFILE store` (link-spec 15b; program-spec 161.8). Every line is kept in MARKDIR/node-dial-<pid>.txt with
    its answer and the time. Without MARKDIR/dial.json the node is one before v9.8y: `err a port 1-65535, or -`. With
    it: "by_name": {the card file's bare name: a whole answer line}, else "answer" (a whole line), else
    `err the card names no store door`; "silent": true -> nothing is answered. A dial that names a port or `-` is not
    this stand-in's: `err not played`.
    A line that holds a quote (link-spec 15c; program-spec 167): cut as mt-node v9.8zc cuts it, the path kept as "path"
    beside the line; "quoted": false -> a node before v9.8zc, which cuts at spaces alone: `err a port 1-65535, or -`
    when the path held a space, else `err cannot read the card`"""
    try:
        with open(os.path.join(mark, "dial.json"), encoding="utf-8") as f:
            sc = json.load(f)
    except (OSError, ValueError):
        sc = None
    w = line.split(" ")
    bad = None
    if '"' in line and sc is not None and sc.get("quoted", True):
        w, bad = qsplit(line)
    if bad is not None:
        out = "err dial: " + bad
        w = [line, "", ""]
    elif '"' in line and (sc is None or not sc.get("quoted", True)):
        out = "err a port 1-65535, or -" if len(w) > 3 else "err cannot read the card"
    elif len(w) != 3 or w[2] != "store":
        out = "err not played"
    elif sc is None:
        out = "err a port 1-65535, or -"
    elif sc.get("silent"):
        out = ""
    else:
        name = os.path.basename(w[1].replace("\\", "/"))
        out = sc.get("by_name", {}).get(name, sc.get("answer", "err the card names no store door"))
    with MARK_LOCK, open(os.path.join(mark, f"node-dial-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "path": w[1] if len(w) > 1 else "", "said": out, "mono": mono(), "at": time.time(), "pid": pid}) + "\n")
    return out + "\n" if out else ""


def store(line):
    """`store-port N|-` (link-spec 15a; program-spec 156.6). Every line is kept in MARKDIR/node-store-<pid>.txt with its
    answer. Without MARKDIR/store.json the node is one before v9.8x: `?`. With it ({} is enough): `ok N` / `ok -`;
    "answer": a whole first line instead (a later node's refusal); "refuse_first": K -> the first K ports this run is
    told are answered as a member's door; "silent": true -> the line is taken and nothing is answered"""
    try:
        with open(os.path.join(mark, "store.json"), encoding="utf-8") as f:
            sc = json.load(f)
    except (OSError, ValueError):
        sc = None
    w = line.split(" ")
    if sc is None:
        out = "?"
    elif sc.get("silent"):
        out = ""
    elif len(w) != 2:
        out = "err store-port takes one port (1 to 65535) or - for none"
    elif w[1] == "-":
        out = "ok -"
    elif not w[1].isdigit() or not 1 <= int(w[1]) <= 65535:
        out = "err a port is a number from 1 to 65535"
    elif "answer" in sc:
        out = sc["answer"]
    elif STOREP["refused"] < int(sc.get("refuse_first", 0)):
        STOREP["refused"] += 1
        out = "err port %s is one of the open ports (a member's door)" % w[1]
    else:
        out = "ok " + w[1]
    with MARK_LOCK, open(os.path.join(mark, f"node-store-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "said": out, "mono": mono(), "at": time.time(), "pid": pid}) + "\n")
    return out + "\n" if out else ""


def pay(line):
    """one `dir pay` line: kept in MARKDIR/node-pay-<pid>.txt with the first line of its answer (`said`), then answered"""
    out = pay_answer(line)
    with MARK_LOCK, open(os.path.join(mark, f"node-pay-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "said": out.split("\n")[0], "mono": mono()}) + "\n")
    return out


def pay_answer(line):
    """`dir pay status | ask | address | check | send | sends | history` (economy-protocol-spec 15.6; program-spec 138.11).
    MARKDIR/pay.json, read at each line; every figure is millionths of a credit:
    {"on": false -> `err pay: not on`; "build": false -> `err pay: not in this build`; "old": true -> a node before v9.8s
     (`bad:`); "owner": false -> `err pay: this computer has no owner`;
     "home", "registered" (1), "address" (40 hex, or "-"), "credits", "confirming", "held", "debt", "withheld", "sendable",
     "hold" (none | held | move), "epoch", "proven_at" or "proven_ago" (seconds before now), "asked_at" or "asked_ago",
     "path" (forwarder | direct | none), "status": a whole answer instead;
     "sends": [{"id", "to", "amount", "time", "state", "code"}], the newest last;
     "history": [{"kind", "time", "amount", "other", "id"}], the OLDEST first (an entry's number is its place, from 1);
     "page_delay": seconds a page that had to be asked takes (0.2), "page_never": true: it never comes;
     "send": a forced answer to a send of 1 or more; "fate": [[seconds after the one before, state, code], ...] played after
     a send is taken: each turns the transfer's state in the script and says the `pay` event; `applied` also writes the
     ledger's entry, lowers credits and sendable, moves the epoch and says `balance`;
     "ask": a forced answer; "ask_silent": true: an ask brings no proof;
     "key": ok | none | moving | replaced, the PAY line's last field (v9.8u; "": the field absent, as "check": "old" also makes it);
     "check": "old" -> `dir pay check` is not known (the usage line of mt-node v9.8s and v9.8t); else it is answered as
     v9.8u answers it (program-spec 143.1);
     two keys played ONCE, at the next line of any kind, then taken out of the script (program-spec 143.2):
     "say_once": "stale" | "balance" -> the `pay` event of that word (stale: an answer of the ledger refused, 15.6);
     "forget_once": true -> the node's marks of the pages above are lost, as after its restart: a page below the newest
     is then answered `err pay history: ask the page above it first`;
     ROUND P147 (program-spec 149; mt-node v9.8w, directory-spec 3b.9 "The ledger's answers at the node"):
     "w": true -> the node is v9.8w: the PAY line ends `removed= reserved= conf-rows= record=`, HIST says `floor=`, an
     earned or spent entry is said by name with its fields, `dir pay confirming` is answered. Without it the node is
     v9.8v at most: none of the four words, no floor=, `earned` and `spent` said as `3` and `4` with nothing after id=,
     `dir pay confirming` answered with the usage line. With "w":
     "removed": true -> this computer was removed by its owner: registered=0, every figure 0, removed=1; `ask` and
     `history` answer `err pay ask: removed` and `err pay history: removed`;
     "reserved": millionths kept for the owner's questions; "record": current | birth | none (current);
     "rows": [[day, millionths], ...] the dated amounts being confirmed (conf-rows= is their count); `dir pay confirming`
     gives a CONF line each, then `CONF day=- until=- amount=REST` when "confirming" is more than their sum;
     "confirming_raw": a whole answer to `dir pay confirming` instead;
     "floor": N -> the entries before number N are no longer kept: a page never begins below N, its next= is 0 at N, and
     a page asked wholly below N is answered `ok asked` and the event `floor` the first time, then `err pay history:
     older activity is no longer kept`;
     a history entry {"kind": "earned" | "spent", "time", "amount", "until" (a day's number, earned), "wepoch",
     "channel", "ticket" (spent), "wu", "tier", "m"} is said with its fields;
     "say_once" takes "removed" and "floor" too;
     ROUND P148 (program-spec 154; mt-node v9.8x, directory-spec 3b.13 "The penalties' view"):
     "x": true (with "w": true) -> the node is v9.8x: the PAY line ends `kept-out= penalties=`, `dir pay penalties` is
     answered, the history's kinds 6 to 9 are said by their words with their tails. Without it they are said as the
     numbers 6 to 9 with nothing after id= and `dir pay penalties` is answered with the usage line. With "x":
     "pens": [{"device" (64 hex, or "-"), "level" (3 | 4), "state" (held | returned | released), "withheld", "until"
     (unix s), "applied", "changed" (epochs)}], a PEN line each, in the script's order; penalties= is their count
     ("pens_count": N says another count); "pens_raw": a whole answer to `dir pay penalties` instead;
     "kept_out": the day's number the PAY line says for this computer (0);
     a history entry {"kind": "held" | "given-back" | "split" | "share", "time", "amount", "pen" (32 hex), "device",
     "level", "until", "share" (finders | harmed | honest)};
     "say_once" takes "penalty", "tickets" and "work" too;
     ROUND P150 (program-spec 164, 165; mt-node v9.8y, directory-spec 3b.13 and 3b.13a):
     "y": true (with "w" and "x") -> the node is v9.8y: `dir pay counts`, `dir pay counts EPOCH` and `dir pay work` are
     answered. With no "work" in the script: `err pay work: not on` (the node runs without --pay-work). With it:
     "work": [{"epoch", "state" (open | waiting | sending | done | late | no-intake), "from" (unix s; the epoch's day
     when absent), "chs": [[kind, state], ...] a CH line each (state accepted | refused | waiting), "channels" (their
     count when absent), "more": N (the list is cut: `ok N more=M`)}], a COUNTS line each in the script's order;
     "counts_raw": a whole answer to `dir pay counts` instead;
     "denied_own": N -> the WORK line ends as mt-node v9.8z's does (`answers9=1 ... denied-own=N`); absent: v9.8y's line;
     "words10": true -> the history's kinds 10 to 14 are said by words (`pool-out`, `pool-back`, `pool-work`, `repaid`,
     `pool-in`: program-spec 165.2's proposal, no node says them yet); without it by their numbers, as the tree's node does;
     "say_once" takes "denied", "params" and "evidence" too;
     round P151 (program-spec 169 to 172): "seeded" (`dir pay seeded`: "ok", "silent", or a whole refusal; absent: the
     usage line, a node before v9.8zb); "denied_rows" / "denied_rows_raw" / "zc" (`dir pay denied own`; none of them: the
     usage line, a node before v9.8zc); "tails10": true with "words10" -> the fields v9.8zc says after id= for pool-work
     ("of", "worth", "channel"), pool-back ("exam", "m") and repaid ("debt"); "words_zc": true -> the WORK line carries
     v9.8zb's and v9.8z's other groups after denied-own=}"""
    sc = pay_script()
    if sc is not None and (sc.get("say_once") or sc.get("forget_once")):
        once = {}

        def take(x):
            once["say"], once["forget"] = x.pop("say_once", None), x.pop("forget_once", None)
        pay_change(take)
        if once.get("forget"):
            PAYP["held"], PAYP["anchors"] = None, set()
        if once.get("say") in ("stale", "balance", "removed", "floor"):
            say({"ev": "pay", "what": once["say"]})
        elif once.get("say") in ("penalty", "tickets", "work", "denied", "params", "evidence"):   # mt-node v9.8x's events (program-spec 154.6), and v9.8z's (165.1)
            say({"ev": "pay", "what": once["say"], "n": len((pay_script() or {}).get("pens", []))})
        sc = pay_script()
    if sc is None or sc.get("on") is False:
        return "err pay: not on\n"
    if sc.get("build") is False:
        return "err pay: not in this build\n"
    if sc.get("old"):
        return "bad: dir want|drop MODEL PARTS\n"
    if sc.get("owner") is False:
        return "err pay: this computer has no owner\n"
    w = line.split(" ")
    what = w[2] if len(w) > 2 else ""
    hold = sc.get("hold", "none")
    sends = sc.get("sends", [])
    neww = bool(sc.get("w"))                       # mt-node v9.8w's forms (program-spec 149)
    newx = neww and bool(sc.get("x"))              # mt-node v9.8x's forms (program-spec 154)
    pens = sc.get("pens", []) if newx else []
    newy = newx and bool(sc.get("y"))              # mt-node v9.8y's forms (program-spec 164)
    gone = neww and bool(sc.get("removed"))        # this computer was removed by its owner
    if what in ("counts", "work") and newy:        # v9.8y (3b.13, 3b.13a): the node's own count of this computer's work
        if "work" not in sc:
            return "err pay work: not on\n"
        days = sc["work"]

        def chs_of(d):
            return [(int(k), st) for k, st in d.get("chs", [])]
        if what == "work" and len(w) == 3:
            tail = " answers9=1 root2=0 params=- denied=0 denied-own=%d" % sc["denied_own"] if "denied_own" in sc else ""
            if sc.get("words_zc"):   # v9.8zb's and v9.8z's other groups, after it (program-spec 172)
                tail += " answers10=1 meta2=1 pages=- fwd-large=1 large-back=0 large-out=0 large-in=0 large-whole=0"
            return "WORK folder=ok rules=1 tkeys=1 tkey-today=1 intake=1 not-home=0 moved=0 old-kept=0%s\n" % tail
        if what == "counts" and len(w) == 3:
            if "counts_raw" in sc:
                return sc["counts_raw"]
            out = ""
            for d in days:
                c = chs_of(d)
                n = lambda st: len([1 for _, s2 in c if s2 == st])   # noqa: E731
                out += "COUNTS epoch=%d channels=%d wu=%d accepted=%d refused=%d waiting=%d from=%d state=%s\n" % (
                    d["epoch"], d.get("channels", len(c)), 1000 * len(c), d.get("accepted", n("accepted")), d.get("refused", n("refused")), d.get("waiting", n("waiting")),
                    d.get("from", d["epoch"] * 86400), d.get("state", "open"))
            return out + "ok\n"
        if what == "counts" and len(w) == 4:
            if not w[3].isdigit() or (len(w[3]) > 1 and w[3][0] == "0"):
                return "err pay counts: EPOCH is a number\n"
            d = [x for x in days if x["epoch"] == int(w[3])]
            if not d:
                return "err pay counts: no such epoch\n"
            c = chs_of(d[0])
            out = "".join("CH epoch=%d channel=%032x kind=%d seq=%d amount=%d wu=%d state=%s\n" % (int(w[3]), 0xc0de0000 + i, k, i + 1, 900, 1000, st) for i, (k, st) in enumerate(c))
            return out + "ok %d%s\n" % (len(c), " more=%d" % d[0]["more"] if d[0].get("more") else "")
    if what == "denied" and len(w) == 4 and w[3] == "own" and ("denied_rows" in sc or "denied_rows_raw" in sc or sc.get("zc")):
        # v9.8zc (3b.13d (B); program-spec 171): this computer's own denied tickets. "denied_rows": [{"why" (debt |
        # removed | a number), "time" (unix s), "id" (32 hex)}] -> the DENIEDOWN lines, the oldest first, and `ok`;
        # "denied_rows_raw": a whole answer instead; "zc": true with neither -> the options are off
        if "denied_rows_raw" in sc:
            return sc["denied_rows_raw"]
        if "denied_rows" not in sc:
            return "err pay denied own: not on\n"
        return "".join("DENIEDOWN id=%s why=%s list=%d ticket=%d limit=%d time=%d\n" % (r.get("id", "%032x" % (0xd0000 + i)), r.get("why", "debt"), r.get("list", 20431), r.get("ticket", 20430),
                                                                                 r.get("limit", 5000000), r.get("time", 0)) for i, r in enumerate(sc["denied_rows"])) + "ok\n"
    if what == "seeded" and "seeded" in sc:
        # v9.8zb (3b.13c; program-spec 169): "seeded": "ok" -> `ok SEQ AMOUNT`, the amount summed a (device, model, unit);
        # "silent" -> nothing is answered; any other text -> that whole line (a refusal)
        if sc["seeded"] == "silent":
            time.sleep(3)
            return ""
        if sc["seeded"] != "ok":
            return sc["seeded"] if sc["seeded"].endswith("\n") else sc["seeded"] + "\n"
        if len(w) != 7 or not w[5].isdigit() or not w[6].isdigit():
            return "err pay seeded: DEVICE MODEL UNIT BYTES\n"
        k = (w[3], w[4], w[5])
        seq, amount = SEEDP.get(k, (0, 0))
        SEEDP[k] = (seq + 1, amount + int(w[6]))
        return "ok %d %d\n" % SEEDP[k]
    rows = [(int(d), int(a)) for d, a in sc.get("rows", [])] if neww else []
    floor = int(sc.get("floor", 0)) if neww else 0
    if what == "status" and len(w) == 3:
        if "status" in sc:
            return sc["status"]
        waiting = len([x for x in sends if x.get("state") in ("waiting", "registered")])
        tail = ""
        if neww:
            tail = " removed=%d reserved=%d conf-rows=%d record=%s" % (1 if gone else 0, 0 if gone else sc.get("reserved", 0), 0 if gone else len(rows), "none" if gone else sc.get("record", "current"))
        if newx:   # v9.8x (3b.13): kept-out= (a day's number for this computer's own key) and penalties= (the records' count)
            tail += " kept-out=%s penalties=%s" % (0 if gone else sc.get("kept_out", 0), 0 if gone else sc.get("pens_count", len(pens)))
        if gone:   # the real node keeps no leaf of a removed computer: registered=0 and every figure 0
            return ("PAY home=0 registered=0 address=- credits=0 confirming=0 held=0 debt=0 withheld=0 sendable=0 held-from-sending=0 hold=none "
                    "epoch=%d proven-at=%d asked-at=%d path=%s sends-waiting=0 key=none%s\nok\n" % (sc.get("epoch", 1), pay_time(sc, "proven"), pay_time(sc, "asked"), sc.get("path", "forwarder"), tail))
        return ("PAY home=%d registered=%d address=%s credits=%d confirming=%d held=%d debt=%d withheld=%d sendable=%d held-from-sending=%d hold=%s "
                "epoch=%d proven-at=%d asked-at=%d path=%s sends-waiting=%d%s%s\nok\n" % (
                    sc.get("home", 1), sc.get("registered", 1), sc.get("address", "-"), sc.get("credits", 0), sc.get("confirming", 0), sc.get("held", 0),
                    sc.get("debt", 0), sc.get("withheld", 0), 0 if hold != "none" else sc.get("sendable", 0), 0 if hold == "none" else 1, hold,
                    sc.get("epoch", 1), pay_time(sc, "proven"), pay_time(sc, "asked"), sc.get("path", "forwarder"), waiting,
                    # v9.8u (round 962): key=ok|none|moving|replaced at the line's end; "key" in the script, else ok when
                    # registered and none when not; a node before it ("check": "old", or "key": "") sends no such field
                    "" if sc.get("check") == "old" or sc.get("key") == "" else " key=" + sc.get("key", "ok" if sc.get("registered", 1) else "none"), tail))
    if what == "confirming" and len(w) == 3 and neww:   # v9.8w (16.4): a line a dated amount, then what has no day yet
        if "confirming_raw" in sc:
            return sc["confirming_raw"]
        if gone or not sc.get("registered", 1):
            return "ok\n"
        out = "".join("CONF day=%d until=%d amount=%d\n" % (d, d * 86400, a) for d, a in sorted(rows))
        rest = sc.get("confirming", 0) - sum(a for _, a in rows)
        return out + ("CONF day=- until=- amount=%d\n" % rest if rest > 0 else "") + "ok\n"
    if what == "penalties" and len(w) == 3 and newx:   # v9.8x (3b.13): a PEN line a record
        if "pens_raw" in sc:
            return sc["pens_raw"]
        if gone or not sc.get("registered", 1):
            return "ok\n"
        return "".join("PEN device=%s level=%s state=%s withheld=%s until=%s applied=%s changed=%s\n" % (
            x.get("device", "-"), x.get("level", 4), x.get("state", "held"), x.get("withheld", 0), x.get("until", 0), x.get("applied", 0), x.get("changed", x.get("applied", 0))) for x in pens) + "ok\n"
    if what == "ask" and len(w) == 3 and gone:
        return "err pay ask: removed\n"
    if what == "ask" and len(w) == 3:
        if "ask" in sc:
            return sc["ask"] + "\n"

        def proof():
            time.sleep(0.2)

            def ch(x):
                x.pop("proven_ago", None)
                x.pop("asked_ago", None)
                x["asked_at"] = int(time.time())
                if not x.get("ask_silent"):
                    x["proven_at"] = int(time.time())
            pay_change(ch)
            if not sc.get("ask_silent"):
                say({"ev": "pay", "what": "balance"})
        threading.Thread(target=proof, daemon=True).start()
        return "ok asked\n"
    if what == "address" and len(w) == 3:
        return "ok " + sc["address"] + "\n" if sc.get("address", "-") != "-" else "err pay address: not known yet\n"
    if what == "check" and sc.get("check") != "old":   # mt-node v9.8u: the address judged as `send` judges it, nothing signed or sent
        if len(w) != 4:
            return "err pay check: dir pay check ADDRESS\n"
        if not pay_addr_ok(w[3]):
            return "err pay check: the address does not check\n"
        if w[3] == sc.get("address"):
            return "err pay check: your own address\n"
        return "ok\n"
    if what == "sends" and len(w) == 3:
        return "".join("SEND id=%s to=%s amount=%d time=%d state=%s code=%d\n" % (x["id"], x["to"], x["amount"], x["time"], x.get("state", "waiting"), x.get("code", 0)) for x in sends) + "ok\n"
    if what == "send":   # the real node's order (mt-node v9.8s): the form, the home, the address, the amount, one's own, a hold, eight waiting
        if len(w) != 5:
            return "err pay send: dir pay send ADDRESS AMOUNT\n"
        if not sc.get("home", 1):
            return "err pay send: not the home\n"
        if not pay_addr_ok(w[3]):
            return "err pay send: the address does not check\n"
        if not w[4].isdigit() or len(w[4]) > 20 or int(w[4]) == 0:
            return "err pay send: the amount is millionths, 1 or more\n"
        if w[3] == sc.get("address"):
            return "err pay send: your own address\n"
        if hold == "held":
            return "err pay send: held\n"
        if hold == "move":
            return "err pay send: a move is pending\n"
        if len([x for x in sends if x.get("state", "waiting") == "waiting"]) >= 8:
            return "err pay send: 8 are waiting\n"
        if "send" in sc:
            return sc["send"] + "\n"
        tid = hashlib.sha256((line + str(len(sends)) + str(time.time())).encode()).hexdigest()
        amount, to = int(w[4]), w[3]

        def add(x):
            x.setdefault("sends", []).append({"id": tid, "to": to, "amount": amount, "time": int(time.time()), "state": "waiting", "code": 0})
        pay_change(add)

        def later():
            for d, state, code in sc.get("fate", []):
                time.sleep(d)

                def turn(x):
                    for y in x.get("sends", []):
                        if y["id"] == tid:
                            y["state"], y["code"] = state, code
                    if state == "applied":
                        x.setdefault("history", []).append({"kind": "sent", "time": int(time.time()), "amount": amount, "other": to, "id": tid})
                        x["credits"] = max(0, x.get("credits", 0) - amount)
                        x["sendable"] = max(0, x.get("sendable", 0) - amount)
                        x["epoch"] = x.get("epoch", 1) + 1
                        x.pop("proven_ago", None)
                        x["proven_at"] = int(time.time())
                pay_change(turn)
                if state == "applied":
                    PAYP["held"] = None   # another root: the page held was the older one's
                    say({"ev": "pay", "what": "balance"})
                say({"ev": "pay", "what": "send", "id": tid[:16], "state": state, "code": code})
        threading.Thread(target=later, daemon=True).start()
        return "ok " + tid + "\n"
    if what == "history":
        if len(w) != 5 or not w[3].isdigit() or not w[4].isdigit() or not 1 <= int(w[4]) <= 64 or int(w[3]) > 0xffffffff:
            return "err pay history: BEFORE LIMIT, LIMIT 1 to 64\n"
        b, lim = int(w[3]), int(w[4])
        hist = sc.get("history", [])
        if gone:
            return "err pay history: removed\n"
        low = floor if floor > 1 else 1   # the first entry still kept
        if b != 0 and floor > 1 and b <= floor:   # wholly below the floor
            if PAYP["floor_known"]:
                return "err pay history: older activity is no longer kept\n"

            def told():   # the question brings the floor and no page: the event `floor` (v9.8w)
                time.sleep(sc.get("page_delay", 0.2))
                PAYP["floor_known"] = True
                say({"ev": "pay", "what": "floor"})
            threading.Thread(target=told, daemon=True).start()
            return "ok asked\n"
        if PAYP["held"] == (b, lim, sc.get("epoch", 1)) and sc.get("registered", 1):
            below = [(i + 1, e) for i, e in enumerate(hist) if (b == 0 or i + 1 < b) and i + 1 >= low][-lim:]
            first = below[0][0] if below else low
            if floor > 1:
                PAYP["floor_known"] = True
            out = "HIST first=%d count=%d total=%d epoch=%d next=%d%s\n" % (first, len(below), len(hist), sc.get("epoch", 1), first if first > low else 0, " floor=%d" % floor if neww else "")
            for n, e in reversed(below):
                tr = e.get("kind") in ("sent", "received")
                kind, more = e.get("kind", "lab"), ""
                if kind in ("earned", "spent") and not neww:   # v9.8v: 14.6's numbers, nothing after id=
                    kind = "3" if kind == "earned" else "4"
                elif kind == "earned":
                    more = " until=%d wepoch=%d channel=%s wu=%d tier=%d m=%d" % (e.get("until", 0), e.get("wepoch", 0), e.get("channel", "c" * 32), e.get("wu", 0), e.get("tier", 1), e.get("m", 1))
                elif kind == "spent":
                    more = " wepoch=%d ticket=%s channel=%s wu=%d" % (e.get("wepoch", 0), e.get("ticket", "d" * 32), e.get("channel", "c" * 32), e.get("wu", 0))
                elif kind in ("held", "given-back", "split", "share") and not newx:   # v9.8w: 18.6's numbers, nothing after id=
                    kind = {"held": "6", "given-back": "7", "split": "8", "share": "9"}[kind]
                elif kind in ("pool-out", "pool-back", "pool-work", "repaid", "pool-in") and not sc.get("words10"):   # the tree's node: 14.6's numbers, nothing after id=
                    kind = {"pool-out": "10", "pool-back": "11", "pool-work": "12", "repaid": "13", "pool-in": "14"}[kind]
                elif kind in ("pool-work", "pool-back", "repaid") and sc.get("tails10"):   # mt-node v9.8zc's fields after id= (3b.13d (A); program-spec 170)
                    if kind == "pool-work":
                        more = " until=%d wepoch=%d channel=%s worth=%d of=%s" % (e.get("until", 0), e.get("wepoch", 0), e.get("channel", "c" * 32), e.get("worth", 0), e.get("of", "seeding"))
                    elif kind == "pool-back":
                        more = " wepoch=%d channel=%s m=%d exam=%s" % (e.get("wepoch", 0), e.get("channel", "c" * 32), e.get("m", 1), e.get("exam", "decoy"))
                    elif "debt" in e:
                        more = " debt=%s" % e["debt"]
                elif kind == "pool-work":   # program-spec 165.2's proposal: the word, and its day of confirmation
                    more = " wepoch=%d until=%d" % (e.get("wepoch", 0), e.get("until", 0))
                elif kind == "share":   # v9.8x: which share it was, and the record's id
                    more = " share=%s pen=%s" % (e.get("share", "finders"), e.get("pen", "e" * 32))
                elif kind in ("held", "given-back", "split"):
                    more = " pen=%s device=%s level=%d until=%d" % (e.get("pen", "e" * 32), e.get("device", "-"), e.get("level", 4), e.get("until", 0))
                out += "E n=%d kind=%s time=%d amount=%d after=%d other=%s id=%s%s\n" % (n, kind, e.get("time", 0), e.get("amount", 0), e.get("after", 0),
                                                                                    e.get("other", "-") if tr else "-", e.get("id", "-") if tr else "-", more)
            return out + "ok\n"
        if b > 1 and (b - 1) not in PAYP["anchors"]:
            return "err pay history: ask the page above it first\n"
        if PAYP["asking"] is not None:
            return "err pay history: one is on its way\n"
        if sc.get("page_never"):
            return "ok asked\n"
        PAYP["asking"] = (b, lim)

        def page():
            time.sleep(sc.get("page_delay", 0.2))
            now = pay_script() or {}
            hist2 = now.get("history", [])
            below = [i + 1 for i in range(len(hist2)) if (b == 0 or i + 1 < b) and i + 1 >= low][-lim:]
            PAYP["anchors"].add((below[0] if below else low) - 1)
            PAYP["held"] = (b, lim, now.get("epoch", 1))
            PAYP["asking"] = None
            say({"ev": "pay", "what": "history"})
        threading.Thread(target=page, daemon=True).start()
        return "ok asked\n"
    if newx:   # v9.8x's usage line, word for word
        return "err dir pay status | ask | address | send ADDRESS AMOUNT | sends | history BEFORE LIMIT | confirming | penalties | work | counts\n"
    return "err dir pay status | ask | address | send ADDRESS AMOUNT | sends | history BEFORE LIMIT\n"   # the real node's usage line, word for word (P145: it began `err pay:` here, which no node says)


def owner_refusal(sc, what, w):
    """the real node's refusal of `dir owner name|revoke KEY ...`, or None when it would take the line (P142)"""
    if sc.get("home") is False:
        return "bad: this node runs without --owner-key"
    key = w[3]
    if len(key) != 64 or any(ch not in "0123456789abcdef" for ch in key):
        return "bad: a key is 64 lower-case hex characters"
    mine = [x.split(" ") for x in sc.get("lines", []) if x.split(" ")[1:2] == [key]]
    if not mine:
        return "bad: not one of this owner's computers"
    gone = not any(y == "revoked=0" for y in mine[0])
    if what == "revoke" and "home=1" in mine[0]:
        return "bad: the owner's computer cannot remove itself"
    if what == "name" and gone:
        return "bad: a removed computer is not renamed"
    return None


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
    and an end that answer ok change the script's lines, as the real node's next answer would show them.
    P142, the real node's forms: a name or an end the script gives no answer for is refused as the node refuses it
    ("home": false: `err not the home`; a key that is not 64 hex; one that is no FRIEND line or is ended: `err no such
    friend`); an ended friend stays in the list as the node keeps him: state=ended, ended=T, ndev=0, no FDEV line;
    `dir friend status` answers the node's FRC line"""
    with open(os.path.join(mark, f"node-friend-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "mono": mono()}) + "\n")
    if not os.path.exists(os.path.join(mark, "friends.json")):
        return "bad: dir friend\n"
    sc = fr_script()
    w = line.split(" ")
    what = w[2] if len(w) > 2 else ""
    if what.startswith("invite-"):   # program-spec 140 (P143): directory-spec 3b.12's lines (mt-node v9.8r)
        return frinvite(sc, w) + "\n"
    if what == "list":
        if "raw" in sc:
            return sc["raw"]
        lines = sc.get("lines", [])
        return "".join(x + "\n" for x in lines) + f"ok {len([x for x in lines if x.startswith('FRIEND ')])}\n"
    if what == "look":
        return "ok\n"
    if what == "status":
        st = [x.split(" ")[2] for x in sc.get("lines", []) if x.startswith("FRIEND ") and len(x.split(" ")) > 2]
        return "FRC home=%s mutual=%d unconfirmed=%d ended=%d mydev=1 met=0 sum_out=0 sum_in=0 msg_out=0 msg_in=0 bad=0 over=0 meet_over=0\n" % (
            "no" if sc.get("home") is False else "yes", st.count("state=mutual"), st.count("state=unconfirmed"), st.count("state=ended"))
    if what in ("name", "end") and len(w) >= 4:
        ans = sc.get(what) or friend_refusal(sc, w) or "ok"
        if ans == "ok":
            out = []
            for x in sc.get("lines", []):
                t = x.split(" ")
                if len(t) > 1 and t[1] == w[3]:
                    if what == "end":
                        if t[0] == "FDEV":
                            continue
                        t = ["state=ended" if y.startswith("state=") else "ended=1765400000" if y.startswith("ended=") else "ndev=0" if y.startswith("ndev=") else
                             "up=0" if y.startswith("up=") else y for y in t]
                    elif len(w) >= 5 and t[0] == "FRIEND":
                        t = ["name=" + w[4] if y.startswith("name=") else y for y in t]
                out.append(" ".join(t))
            sc["lines"] = out
            fr_keep(sc)
            say({"ev": "friend", "what": "ended" if what == "end" else "name"})
        return ans + "\n"
    return "bad: dir friend ...\n"


def friend_refusal(sc, w):
    """the real node's refusal of `dir friend name|end KEY ...`, or None when it would take the line (P142)"""
    if sc.get("home") is False:
        return "err not the home"
    key = w[3]
    if len(key) != 64 or any(ch not in "0123456789abcdef" for ch in key):
        return "err a key is 64 lower-case hex characters"
    live = [x for x in sc.get("lines", []) if x.startswith("FRIEND " + key + " ") and " state=ended " not in x + " "]
    return None if live else "err no such friend"


# program-spec 140 (P143): the keyed invite's two slots (directory-spec 3b.12: one invite made, one being taken)
INV_TEXT = "kafnfuws2" + "ljnfuws2" * 12 + "pbldievf" + "uws2ljnf"   # a made-up text of the right form: no home ever made it
INV_USAGE = "err dir friend invite-new NAME | dir friend invite-take TEXT NAME | dir friend invite-cancel made|taken | dir friend invite-status"
INV_OLD = "err dir friend list | name KEYHEX NAME | end KEYHEX | look | status"   # what a node before v9.8r answers
INV = {"made": {"live": False, "gen": 0, "state": "none", "until": 0.0}, "taken": {"live": False, "gen": 0, "state": "none", "until": 0.0}}
INV_DEFAULT = {"new": {"answer": "invite " + INV_TEXT + " life 86400", "events": [[0.1, {"state": "waiting"}]]},
               "take": {"answer": "ok", "events": [[0.1, {"state": "looking"}]]}}


def inv_text_ok(t):
    """3b.12's text as far as its form goes: k (either case) and 120 base32 characters whose first byte is the form 1"""
    t = t.lower()
    return len(t) == 121 and t[0] == "k" and all(ch in "abcdefghijklmnopqrstuvwxyz234567" for ch in t[1:]) and t[1] == "a" and t[2] in "efgh"


def frinvite(sc, w):
    """`dir friend invite-new NAME`, `invite-take TEXT NAME`, `invite-cancel made|taken`, `invite-status` (directory-spec
    3b.12, mt-node v9.8r; program-spec 140, P143), answered in the real node's forms as friends.json's "invite" scripts
    them: {"new"|"take": {"answer", "events": [[seconds, an invite event's fields], ...]}, "orphan": "made"|"taken" (that
    slot holds a run from the start, one whose end the engine never saw, until a cancel), "kept": seconds (a made invite
    that waits from the start with that long left: the node took it up from its file), "status_none": N (the first N
    `invite-status` lines of this node answer none on both sides, as a node that has not read its file yet; P145),
    a step's "wait": seconds before its answer (P145: a cancel can come meanwhile)}. An event's fields are said as the
    script gives them: `"said": "other"` (v9.8u, a refusal the other side said) is one of them. No "invite" in the script:
    the usage line of a node before v9.8r. Its events are `{"ev": "invite", "side": "made"|"taken", ...}`; an event's
    "_lines" are added to the script's lines first (the new friend), as frpake's. A slot holds one run: a second
    `invite-new` or `invite-take` is `busy invite`; a run lives from an answer `invite ...` or `ok` until its `done` or
    `failed` event or a cancel, and a cancelled run's later events are not said. ROUND P150 (program-spec 163;
    directory-spec 3b.12a, mt-node v9.8y): `dir friend invite-new NAME for OWNERKEY` is taken as a bound invite: a key
    that is not 64 lowercase hex is `err the owner key: 64 hex characters`, the script's "own_key" is `err your own
    owner key`, and the made side's status line ends ` bound=1` while it lives; "bound": false in the script: a node
    before v9.8y, which answers that line with its usage line; "kept_bound": true: the kept invite is a bound one.
    "home": false in the script: `err invite
    needs --owner-key (the owner's home device)`. A text that is not of the form: `err the invite's text does not check`"""
    if "invite" not in sc:
        return INV_OLD
    isc = sc.get("invite") or {}
    what = w[2]
    for side in ("made", "taken"):
        if isc.get("orphan") == side and not INV[side].get("orphan_done"):
            INV[side].update(orphan_done=True, live=True, state="waiting" if side == "made" else "looking", until=mono() + 80000)
    if isc.get("kept") and not INV["made"].get("kept_done"):
        INV["made"].update(kept_done=True, live=True, state="waiting", until=mono() + float(isc["kept"]), bound=bool(isc.get("kept_bound")))
    if what == "invite-status" and len(w) == 3:
        INV["asks"] = INV.get("asks", 0) + 1
        if INV["asks"] <= int(isc.get("status_none", 0)):   # P145 (143.4): a node that has not read its file yet
            return "INVITE side=made state=none\nINVITE side=taken state=none"
        if "status" in isc:
            return isc["status"].rstrip("\n")
        out = []
        for side in ("made", "taken"):
            s = INV[side]
            if s["state"] == "none":
                out.append(f"INVITE side={side} state=none")
            else:
                left = max(0, int(s["until"] - mono())) if s["live"] else 0
                tail = "q_in=0 used_out=0" if side == "made" else "q_out=0 beacons=0"
                out.append(f"INVITE side={side} state={s['state']} why={s.get('why', '-')} left={left} fstep=0 f_out=0 f_in=0 f_bad=0 f_early=0 {tail}"
                           + (" bound=1" if side == "made" and s.get("bound") else ""))   # v9.8y: the made side's last word, a bound invite alone
        return "\n".join(out)
    if what == "invite-cancel" and len(w) == 4 and w[3] in ("made", "taken"):
        s = INV[w[3]]
        if not s["live"]:
            return "err no invite"
        s["live"] = False
        s["gen"] += 1
        s["state"] = "failed"
        s["why"] = "cancelled"
        say({"ev": "invite", "side": w[3], "state": "failed", "why": "cancelled"})
        return "ok"
    new6 = what == "invite-new" and len(w) == 6 and w[4] == "for"   # v9.8y (3b.12a): an invite made for one owner key
    if new6 and isc.get("bound") is False:
        return INV_USAGE                                             # a node before v9.8y has no such form
    new, take = (what == "invite-new" and len(w) == 4) or new6, what == "invite-take" and len(w) == 5
    if not new and not take:
        return INV_USAGE
    side = "made" if new else "taken"
    s = INV[side]
    if s["live"]:
        return "busy invite"
    if sc.get("home") is False:
        return "err invite needs --owner-key (the owner's home device)"
    name = w[3] if new6 else w[-1]
    if not 1 <= len(name) <= 64:
        return "err NAME: 1 to 64 characters"
    if new6 and (len(w[5]) != 64 or any(ch not in "0123456789abcdef" for ch in w[5])):
        return "err the owner key: 64 hex characters"
    if new6 and w[5] == isc.get("own_key"):
        return "err your own owner key"
    if take and not inv_text_ok(w[3]):
        return "err the invite's text does not check"
    step = isc.get("new" if new else "take") or INV_DEFAULT["new" if new else "take"]
    ans = step.get("answer", INV_DEFAULT["new" if new else "take"]["answer"])
    if step.get("wait"):
        time.sleep(float(step["wait"]))
    s["gen"] += 1
    gen = s["gen"]
    s["live"] = ans == "ok" or ans.startswith("invite ")
    if s["live"]:
        s.update(state="waiting" if new else "looking", why="-", until=mono() + 86400, bound=bool(new6))

    def later():
        for d, ev in step.get("events", INV_DEFAULT["new" if new else "take"]["events"]):
            time.sleep(d)
            if s["gen"] != gen:   # a cancel or a later line took the slot: this run's events are over
                return
            ev = dict(ev)
            s["state"] = ev.get("state", s["state"])
            if ev.get("state") in ("done", "failed"):
                s["live"] = False
                s["why"] = ev.get("why", "-").replace(" ", "_")
            add = ev.pop("_lines", None)
            if add:
                sc2 = fr_script()
                sc2["lines"] = sc2.get("lines", []) + add
                fr_keep(sc2)
            say(dict({"ev": "invite", "side": side}, **ev))
            if add:
                say({"ev": "friend", "what": "made"})
    if s["live"]:
        threading.Thread(target=later, daemon=True).start()
    return ans


FRPAKE = {"side": "", "live": False, "gen": 0}
FRPAKE_DEFAULT ={"show": {"answer": "code 517204963 life 86400", "events": [[0.1, {"state": "showing", "tries_left": 5}]]},
                  "enter": {"answer": "ok", "events": [[0.1, {"state": "looking", "dropped": 0}]]},
                  "cancel": {"answer": "ok", "events": [[0.05, {"state": "failed", "why": "cancelled"}]]}}


def frpake(line):
    """the friend's slot (3b.10): `pake show NAME friend sign`, `pake enter CODE - - NAME friend sign`, `pake cancel friend`,
    kept in MARKDIR/node-frpake-<pid>.txt and answered as friends.json's "pake" scripts it ({"show"|"enter"|"cancel":
    {"answer", "events"}}). Its events carry "kind": "friend"; an event's "_lines": [lines] are added to the script's
    lines first (the new friend, as the real node's next list would show him).
    P142, the real node's forms: the slot holds one run. A show or an enter while one lives is `busy friend`; a run
    lives from a show answered `code ...` or an enter answered `ok` until its `done` or `failed` event or a cancel.
    A cancel with no run is `err no pairing runs` and says no event; `pake status friend` is the slot's PAKE line.
    "home": false in the script: `err friend sign needs --owner-key (the owner's home device)`. "orphan": true: the
    slot holds a run from the start (one whose end the engine never saw), until a cancel. A cancelled run's later
    events are not said"""
    with open(os.path.join(mark, f"node-frpake-{pid}.txt"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": line, "mono": mono()}) + "\n")
    words = line.split()
    key = words[1] if len(words) > 1 else ""
    sc = fr_script()
    if sc.get("orphan") and not FRPAKE.get("orphan_done"):
        FRPAKE["orphan_done"] = True
        FRPAKE["live"] = True
        FRPAKE["side"] = "home"
    if key == "status":
        return "PAKE side=%s state=%s kind=friend" % ((FRPAKE["side"], "showing" if FRPAKE["side"] == "home" else "looking") if FRPAKE["live"] else ("none", "none"))
    if key in ("show", "enter"):
        if sc.get("home") is False:
            return "err friend sign needs --owner-key (the owner's home device)"
        if FRPAKE["live"]:
            return "busy friend"
        FRPAKE["side"] = "home" if key == "show" else "new"
    if key == "cancel" and not FRPAKE["live"] and "cancel" not in sc.get("pake", {}):
        return "err no pairing runs"
    step = sc.get("pake", {}).get(key, FRPAKE_DEFAULT.get(key, {"answer": "ok", "events": []}))
    side = FRPAKE["side"]
    ans = step.get("answer", "ok")
    if step.get("wait"):   # P145: seconds before the answer (a cancel can come meanwhile)
        time.sleep(float(step["wait"]))
    FRPAKE["gen"] += 1
    gen = FRPAKE["gen"]
    if key in ("show", "enter"):
        FRPAKE["live"] = ans == "ok" or ans.startswith("code ")
    elif key == "cancel" and ans == "ok":
        FRPAKE["live"] = False

    def later():
        for d, ev in step.get("events", []):
            time.sleep(d)
            if FRPAKE["gen"] != gen:   # a later line took the slot: this run's events are over
                return
            ev = dict(ev)
            if ev.get("state") in ("done", "failed"):
                FRPAKE["live"] = False
            add = ev.pop("_lines", None)
            if add:
                sc = fr_script()
                sc["lines"] = sc.get("lines", []) + add
                fr_keep(sc)
            say(dict({"ev": "pake", "kind": "friend", "side": side}, **ev))
            if add:
                say({"ev": "friend", "what": "made"})
    threading.Thread(target=later, daemon=True).start()
    return ans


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
