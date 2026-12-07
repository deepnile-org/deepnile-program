#!/usr/bin/env python3
"""P106 (docs/program-spec.md 110; tests owed 321, 94.7's real run): the own pairing between the two homes, one side
of it in each process, so the home (H) and the new computer (N) can run on two computers in two homes.

    python tools/engine/test/test_pair_homes.py --role home [--node PATH] [--far on|off] --out FILE [--keep DIR]
    python tools/engine/test/test_pair_homes.py --role new --code C [--node PATH] [--far on|off] --out FILE [--keep DIR]
    python tools/engine/test/test_pair_homes.py --judge HOME.json NEW.json      (PH1-PH6, PH7 reported)
    python tools/engine/test/test_pair_homes.py [--node PATH] PH0               (both roles here, far ends off)

Each side: the real engine (--test --data in a new temporary folder), the release profile's node child alone, its
binary --node (the profile's version), with every argument the profile gives when --far on (STUN, the DHT: the run
across two homes) or the far ends off as P84-real's run on one computer (PH0). The home prints "CODE nnnnnnnnn" on a
line of its own as soon as the code is drawn, then waits for confirm, approves and waits for done; the new one enters
the code and waits for done or failed. Each writes its readings as one JSON object (--out): never a secret, no
computer's name (a name is kept as the first 12 hex of its SHA-256), the history key as its SHA-256 alone.
--keep: the side's engine and node logs, masked (every computer name the side saw, the temporary folder, a home path
/Users/<name> or C:\\Users\\<name>, every run of nine digits).
"""
import argparse
import glob
import ipaddress
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import ROOT, SYS, WIN, Engine, report, run, wait_for  # noqa: E402
from histseal_ref import ed_pub, seed_of  # noqa: E402
from test_profile import agree, node_state  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--role", choices=("home", "new"))
ap.add_argument("--code", default="")
ap.add_argument("--node", default=os.path.join(ROOT, "tools", "mt-link", "out", "mt-node-v98l" + (".exe" if WIN else "")))
ap.add_argument("--far", choices=("on", "off"), default="on")
ap.add_argument("--out", default="")
ap.add_argument("--keep", default="")
ap.add_argument("--judge", nargs=2, default=None)
ap.add_argument("cases", nargs="*")
A, _ = ap.parse_known_args()
NODE = os.path.abspath(A.node)
REAL = os.path.join(ROOT, "tools", "release", "profile.json")
UP_S, CONFIRM_S, DONE_S = 90, 180, 90   # program-spec 110.2


def h12(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:12] if s else ""


def profile(e, far):
    """the release profile's node alone, its binary --node; with --far off the far ends as P84-real had them"""
    p = json.load(open(REAL, encoding="utf-8"))
    node = next(c for c in p["children"] if c["role"] == "node")
    node["binary"][SYS] = os.path.basename(NODE)
    if far == "off":
        args = []
        for a in node["args"]:
            if a.get("opt") in ("--stun2", "--stun6"):
                continue
            if a.get("opt") == "--stun":
                a = dict(a, value="none")
            if a.get("opt") == "--dht-boot":
                a = dict(a, value="off")
            args.append(a)
        node["args"] = args
    p["children"] = [node]
    f = os.path.join(e.base, "profile.json")
    with open(f, "w", encoding="utf-8") as fh:
        json.dump(p, fh, ensure_ascii=False)
    return f


def engine(far):
    e = Engine(scale=1.0)
    e.extra = ["--profile", profile(e, far), "--bin", os.path.dirname(NODE)]
    e.start()
    return e


def node_cmdline(e):
    """the command line of the node this engine started: the engine's own child of the node's name (by the parent's
    pid, not by the data folder's path, which holds Arabic and spaces a process list may not print as they are)"""
    pid = e.p.pid if e.p else -1
    name = os.path.basename(NODE)
    if WIN:
        ps = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-CimInstance Win32_Process -Filter "
              "\"ParentProcessId=" + str(pid) + "\" | ForEach-Object { $_.Name + \"`t\" + $_.CommandLine }")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                             encoding="utf-8", errors="replace").stdout
        rows = [ln.split("\t", 1) for ln in out.splitlines() if "\t" in ln]
        return next((cmd for n, cmd in rows if n.lower() == name.lower()), "")
    # one -o a column: BSD's ps reads everything after a keyword's "=" as its header ("-o ppid=,args=" printed the
    # parent's pid alone, P106's first run a). On macOS and Linux the engine starts each child through a guard process
    # of its own (os_posix.inc: the guard forks the program), so the node is a grandchild: every descendant is looked at
    out = subprocess.run(["ps", "-axww", "-o", "pid=", "-o", "ppid=", "-o", "args="], capture_output=True, text=True,
                         errors="replace").stdout
    rows = []
    for ln in out.splitlines():
        parts = ln.strip().split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            rows.append((int(parts[0]), int(parts[1]), parts[2]))
    mine, grew = {pid}, True
    while grew:
        grew = False
        for p, pp, _ in rows:
            if pp in mine and p not in mine:
                mine.add(p)
                grew = True
    for p, _, args in rows:
        if p != pid and p in mine and os.path.basename(args.split(" --")[0].strip()) == name:
            return args
    return ""


def portmap_of(cmd):
    m = re.search(r"--portmap\s+\"?([A-Za-z_]+)", cmd)
    return m.group(1) if m else ""


def pev(c):
    return [m["d"] for m in c.events if m.get("ev") == "device.pair"]


def until(c, pred, timeout):
    return bool(wait_for(lambda: pred(pev(c)) or c.wait_event(lambda x: False, 0.1), timeout))


def has(state):
    return lambda ev: any(x.get("state") == state for x in ev)


def keyfile(e, name):
    return os.path.join(e.data, "keys", name)


def seed_if(path):
    """seed_of when the file is there, else None: a pairing that did not finish has no history key yet, and its side
    must still write its readings and keep its logs (P106 across the two homes, run a: the new side ended on a
    FileNotFoundError before keep(), and its logs were lost)"""
    return seed_of(path) if os.path.exists(path) else None


def log_files(e):
    d = os.path.join(e.data, "logs")
    return [f for f in sorted(glob.glob(os.path.join(d, "**", "*"), recursive=True)) if os.path.isfile(f)]


def all_logs(e):
    out = ""
    for fn in log_files(e):
        with open(fn, encoding="utf-8", errors="replace") as f:
            out += f.read()
    return out


def names_seen(c, extra=()):
    """every computer name this side saw: its own, and each name a pairing event carried"""
    ns = {platform.node(), os.environ.get("COMPUTERNAME", "")}
    if sys.platform == "darwin":
        for k in ("ComputerName", "LocalHostName", "HostName"):
            r = subprocess.run(["scutil", "--get", k], capture_output=True, text=True)
            if r.returncode == 0:
                ns.add(r.stdout.strip())
    for x in pev(c):
        if x.get("name"):
            ns.add(x["name"])
    ns.update(extra)
    return sorted((n for n in ns if n and len(n) >= 3), key=len, reverse=True)


def mask(text, names):
    for n in names:
        text = text.replace(n, "<computer>")
    for tmp in {tempfile.gettempdir(), os.path.realpath(tempfile.gettempdir())}:
        text = text.replace(tmp, "<temp>").replace(tmp.replace("\\", "/"), "<temp>")
    text = re.sub(r"/Users/[^/\s]+", "~", text)
    text = re.sub(r"(?i)C:\\\\?Users\\\\?[^\\\s]+", "<home>", text)
    text = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", _public_v4, text)   # a home's public address (the STUN's answer)
    text = re.sub(r"(?i)\b(?:[0-9a-f]{1,4}:){2,7}[0-9a-f]{0,4}(?::[0-9a-f]{1,4})*\b", _public_v6, text)
    return re.sub(r"(?<![0-9a-fA-F])[0-9]{9}(?![0-9a-fA-F])", "<nine digits>", text)


def _public_v4(m):
    try:
        a = ipaddress.ip_address(m.group(0))
    except ValueError:
        return m.group(0)
    return m.group(0) if (a.is_private or a.is_loopback or a.is_link_local or a.is_unspecified or a.is_multicast) else "<public IP>"


def _public_v6(m):
    s = m.group(0)
    if ":" not in s or s.count(":") < 2 or not re.search(r"[a-fA-F]|::|(?:[0-9a-fA-F]{1,4}:){4}", s):
        return s   # a time of day (13:43:16) and other colon runs are not addresses
    try:
        a = ipaddress.ip_address(s)
    except ValueError:
        return s
    return "<public IPv6>" if a.is_global else s


def keep(e, tag, names):
    if not A.keep:
        return
    d = os.path.join(e.data, "logs")
    for fn in log_files(e):
        to = os.path.join(A.keep, tag, os.path.relpath(fn, d))
        os.makedirs(os.path.dirname(to), exist_ok=True)
        with open(fn, encoding="utf-8", errors="replace") as f:
            text = mask(f.read(), names)
        with open(to, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def path_lines(e):
    """PH7: how the two nodes met and linked, as the node logs it"""
    out = []
    for fn in log_files(e):
        if "mt-node" not in os.path.basename(fn):
            continue
        with open(fn, encoding="utf-8", errors="replace") as f:
            for ln in f:
                if re.search(r"PAKE:|PAIRED|PUNCH|RELAY:|DIR: an OWNSIG", ln):
                    out.append(ln.rstrip()[:200])
    return out[:24]


def leaks(e, code, hk, seed):
    logs = all_logs(e)
    found = [w for w, v in (("code", code), ("history key", hk.hex() if hk else ""), ("device seed", seed.hex() if seed else ""))
             if v and v in logs]
    sealed = re.search(r"444e484b31[0-9a-f]{160}", logs) is not None   # "DNHK1" as hex, then the rest of a seal
    return found, sealed


def states(c):
    return [x["state"] + ("/" + x["why"] if x.get("why") else "") for x in pev(c)]


def version_of(e):
    for fn in log_files(e):
        if "mt-node" in os.path.basename(fn):
            m = re.search(r"START (mt-node v[0-9.]+[a-z]?)", open(fn, encoding="utf-8", errors="replace").read())
            if m:
                return m.group(1)
    return ""


def write(res):
    s = json.dumps(res, ensure_ascii=False)
    if A.out:
        with open(A.out, "w", encoding="utf-8") as f:
            f.write(s + "\n")
    print("RESULT " + s, flush=True)


def home(far):
    e = None
    res = {"role": "home", "system": SYS}
    try:
        e = engine(far)
        c = e.chan()
        agree(c)
        res["owner_new"] = bool(c.call("id.owner.new").get("ok"))
        res["up"] = bool(wait_for(lambda: node_state(c) == "up", UP_S))
        res["version"] = version_of(e)
        cmd = node_cmdline(e)
        res["portmap"] = portmap_of(cmd)
        if res["portmap"] != "off":   # PH1: no router is asked anything; stop before the pairing
            res["stopped"] = "portmap " + (res["portmap"] or "not read")
            return res
        r = c.call("device.pair.new")
        code = (r.get("r") or {}).get("code", "")
        res["code_drawn"] = len(code) == 9 and code.isdigit()
        print("CODE " + code, flush=True)
        t0 = time.time()
        res["confirm"] = until(c, lambda ev: any(x.get("state") == "confirm" and x.get("name") for x in ev), CONFIRM_S)
        res["confirm_s"] = round(time.time() - t0, 1)
        cf = next((x for x in pev(c) if x.get("state") == "confirm"), {})
        res["confirm_name"] = h12(cf.get("name", ""))
        res["confirm_system"] = cf.get("system", "")
        if res["confirm"]:
            res["approve"] = bool(c.call("device.pair.approve", {"yes": True}).get("ok"))
            res["done"] = until(c, has("done"), DONE_S)
        res["states"] = states(c)
        hk = seed_if(keyfile(e, "history.key"))
        res["history_sha256"] = hashlib.sha256(hk).hexdigest() if hk else ""
        dv = os.path.join(e.data, "D", "owner", "devices")
        devs = open(dv, encoding="ascii", errors="replace").read() if os.path.exists(dv) else ""
        res["devices"] = sorted(set(re.findall(r"[0-9a-f]{64}", devs)))
        res["leaked"], res["sealed"] = leaks(e, code, hk, seed_if(keyfile(e, "device.key")))
        res["path"] = [mask(x, names_seen(c)) for x in path_lines(e)]
        keep(e, "home", names_seen(c))
        c.close()
    finally:
        if e:
            e.close()
        write(res)
    return res


def new(far, code):
    e = None
    res = {"role": "new", "system": SYS}
    try:
        e = engine(far)
        c = e.chan()
        agree(c)
        res["up"] = bool(wait_for(lambda: node_state(c) == "up", UP_S))
        res["version"] = version_of(e)
        res["portmap"] = portmap_of(node_cmdline(e))
        if res["portmap"] != "off":
            res["stopped"] = "portmap " + (res["portmap"] or "not read")
            return res
        en = c.call("device.pair.enter", {"code": code})
        own = en.get("r") or {}
        res["enter"] = bool(en.get("ok"))
        res["own_name"] = h12(own.get("name", ""))
        res["own_system"] = own.get("system", "")
        t0 = time.time()
        res["done"] = until(c, lambda ev: has("done")(ev) or has("failed")(ev), CONFIRM_S + DONE_S)
        res["done_s"] = round(time.time() - t0, 1)
        res["states"] = states(c)
        idn = (c.call("id.get").get("r") or {}).get("owner") or {}
        res["owner_state"], res["recovery"] = idn.get("state"), idn.get("recovery")
        res["first_run_step"] = ((c.call("state.get").get("r") or {}).get("first_run") or {}).get("step")
        res["conv_list"] = bool(c.call("conv.list").get("ok"))
        hk = seed_if(keyfile(e, "history.key"))
        res["history_sha256"] = hashlib.sha256(hk).hexdigest() if hk else ""
        seed = seed_if(keyfile(e, "device.key"))
        res["device_pub"] = ed_pub(seed).hex() if seed else ""
        res["leaked"], res["sealed"] = leaks(e, code, hk, seed)
        res["path"] = [mask(x, names_seen(c, [own.get("name", "")])) for x in path_lines(e)]
        keep(e, "new", names_seen(c, [own.get("name", "")]))
        c.close()
    finally:
        if e:
            e.close()
        write(res)
    return res


def judge(h, n):
    """PH1-PH6 on the two sides' readings (program-spec 110.3); PH7 reported; PH8 is the driver's"""
    out = []
    out.append(("PH1", h.get("portmap") == "off" and n.get("portmap") == "off",
                f"--portmap {h.get('portmap')!r} on the home ({h.get('system')}), {n.get('portmap')!r} on the new ({n.get('system')})"))
    out.append(("PH2", bool(h.get("confirm")) and bool(n.get("own_name")) and h.get("confirm_name") == n.get("own_name"),
                f"confirm {h.get('confirm')} after {h.get('confirm_s')} s, naming the new computer {h.get('confirm_name') == n.get('own_name')} "
                f"({h.get('confirm_system')})"))
    out.append(("PH3", bool(h.get("done")) and bool(n.get("done")) and "done" in (n.get("states") or []) and n.get("owner_state") == "joined"
                and n.get("recovery") == "none" and n.get("first_run_step") == "measure" and n.get("conv_list") is True,
                f"the home's states {h.get('states')}; the new one's {n.get('states')} in {n.get('done_s')} s; it is {n.get('owner_state')} "
                f"(recovery {n.get('recovery')}), first run's step {n.get('first_run_step')}, conv.list {n.get('conv_list')}"))
    out.append(("PH4", bool(h.get("history_sha256")) and h.get("history_sha256") == n.get("history_sha256"),
                f"the history key's SHA-256 the same on both {bool(h.get('history_sha256')) and h.get('history_sha256') == n.get('history_sha256')}"))
    out.append(("PH5", bool(n.get("device_pub")) and n.get("device_pub") in (h.get("devices") or []),
                f"the new device's key in the home's owner/devices {bool(n.get('device_pub')) and n.get('device_pub') in (h.get('devices') or [])} "
                f"({len(h.get('devices') or [])} keys there)"))
    out.append(("PH6", not h.get("leaked") and not n.get("leaked") and not h.get("sealed") and not n.get("sealed"),
                f"in the home's logs {h.get('leaked') or 'no secret'}, a seal {h.get('sealed')}; in the new one's {n.get('leaked') or 'no secret'}, "
                f"a seal {n.get('sealed')}"))
    return out


def judge_files(hf, nf):
    h = json.load(open(hf, encoding="utf-8"))
    n = json.load(open(nf, encoding="utf-8"))
    rows = judge(h, n)
    for name, ok, detail in rows:
        print(f"{name} {'PASS' if ok else 'FAIL'}: {detail}", flush=True)
    print("PH7 READ: the home " + " | ".join(h.get("path") or ["(none)"]), flush=True)
    print("PH7 READ: the new " + " | ".join(n.get("path") or ["(none)"]), flush=True)
    print(f"versions: the home {h.get('version')}, the new {n.get('version')}", flush=True)
    return all(ok for _, ok, _ in rows)


def ph0():
    """both roles on this computer as two processes, the far ends off (P84-real's frame): the split proved"""
    d = tempfile.mkdtemp(prefix="ph0 ")
    me = os.path.abspath(__file__)
    hp = subprocess.Popen([sys.executable, "-u", me, "--role", "home", "--far", "off", "--node", NODE, "--out", os.path.join(d, "home.json")],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    code = ""
    lines = []
    t0 = time.time()
    while time.time() - t0 < UP_S + 30:
        ln = hp.stdout.readline()
        if not ln:
            break
        lines.append(ln)
        if ln.startswith("CODE "):
            code = ln.split()[1] if len(ln.split()) > 1 else ""
            break
    np_ = subprocess.run([sys.executable, "-u", me, "--role", "new", "--far", "off", "--node", NODE, "--code", code,
                          "--out", os.path.join(d, "new.json")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    rest = hp.communicate(timeout=CONFIRM_S + DONE_S + 60)[0]
    ok = False
    detail = "no result"
    if os.path.exists(os.path.join(d, "home.json")) and os.path.exists(os.path.join(d, "new.json")):
        h = json.load(open(os.path.join(d, "home.json"), encoding="utf-8"))
        n = json.load(open(os.path.join(d, "new.json"), encoding="utf-8"))
        rows = judge(h, n)
        ok = all(r[1] for r in rows) and bool(code)
        detail = "; ".join(f"{r[0]} {'PASS' if r[1] else 'FAIL'}: {r[2]}" for r in rows)
    else:
        detail += f" (home exit {hp.returncode}, new exit {np_.returncode}; {(''.join(lines) + rest)[-600:]!r} {np_.stdout[-400:]!r})"
    report("PH0", ok, f"the code passed {bool(code)}; " + detail)
    for f in ("home.json", "new.json"):
        p = os.path.join(d, f)
        if os.path.exists(p):
            os.remove(p)
    os.rmdir(d)


TESTS = {"PH0": ph0}

if __name__ == "__main__":
    if A.judge:
        sys.exit(0 if judge_files(*A.judge) else 1)
    if A.role == "home":
        r = home(A.far)
        sys.exit(0 if r.get("done") else 1)
    if A.role == "new":
        if not re.fullmatch(r"[0-9]{9}", A.code):
            print("RESULT " + json.dumps({"role": "new", "stopped": "no code of nine digits"}), flush=True)
            sys.exit(2)
        r = new(A.far, A.code)
        sys.exit(0 if r.get("done") else 1)
    sys.exit(run(TESTS, [sys.argv[0]] + A.cases))
