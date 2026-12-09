#!/usr/bin/env python3
"""The children from the release profile (docs/program-spec.md 52, round P35): RP1-RP9 on a profile made from the
release's own (tools/release/profile.json) with every binary the suite's Python and mt-node's role fake_node.py
(--profile, --bin: test switches). Windows and Linux.

    python tools/engine/test/test_profile.py [RP1 ...]
"""
import glob
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import ROOT, SYS, WIN, Engine, report, run, tempdir, tool, wait_for  # noqa: E402
from procenv import mono  # noqa: E402  (P82d: the clock the fakes write, comparable across processes)

HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.path.join(ROOT, "tools", "release", "profile.json")
PYBIN = os.path.dirname(os.path.abspath(sys.executable))
PYEXE = os.path.basename(sys.executable)


def profile(e, mode, edit=None, member="normal"):
    """the release's profile with the suite's programs: every binary this Python, mt-node's role fake_node.py MODE, the
    member's fake_member.py MEMBER before its own argv (part 2)"""
    p = json.load(open(REAL, encoding="utf-8"))
    for c in p["children"]:
        c["binary"][SYS] = PYEXE
        if c["role"] == "node":
            c["argv"] = [os.path.join(HERE, "fake_node.py"), mode, e.marks, c["version"]]
        if c["role"] == "member":
            c["argv"] = [os.path.join(HERE, "fake_member.py"), member, e.marks, c["version"]] + c["argv"]
    if edit:
        edit(p)
    f = os.path.join(e.base, "profile.json")
    with open(f, "w", encoding="utf-8") as fh:
        json.dump(p, fh, ensure_ascii=False)
    return f, p


def engine(mode, edit=None, start=True, member=None, room=None):
    """member: part 2's runs (one run, its file made here) and the fake member's mode; room: the planner's fake room"""
    e = Engine(scale=0.05)
    f, p = profile(e, mode, edit, member or "normal")
    e.extra = ["--profile", f, "--bin", PYBIN]
    if member:
        e.part = os.path.join(e.base, "run-0-2.gguf")
        with open(e.part, "wb") as fh:
            fh.write(b"GGUF" + bytes(4092))
        e.runs_file = os.path.join(e.base, "runs.json")
        runs(e, [RUN])
        e.sensors_file = os.path.join(e.base, "sensors.json")
        sense(e, room or ROOM)
        e.extra += ["--test-runs", e.runs_file, "--fake-sensors", e.sensors_file]
    if start:
        e.start()
    return e, p


RUN = {"model": "ab12cd34" * 8, "name": "A test model", "run": [0, 2], "first": 0, "end": 12, "mb": 100, "common_mb": 10}
ROOM = {"on_battery": False, "battery_pct": 90, "idle_s": 3600, "full_screen": False, "local_time": "12:00",
        "card_free_mb": -1, "ram_free_mb": 100000, "disk_free_mb": 100000, "pages_out_s": 0}   # section 66: the system's paging, quiet


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh)
    os.replace(tmp, path)


def runs(e, rs):
    write_json(e.runs_file, [dict(r, file=e.part) for r in rs])


def sense(e, room):
    write_json(e.sensors_file, room)


def agree(c):
    docs = c.call("legal.get")["r"]["docs"]
    return c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})


def member_of(c):
    for ch in c.call("state.get")["r"]["children"]:
        if ch["name"].startswith("member-"):
            return ch
    return None


def share_now(c):
    rid = c.next_id + 1
    c.call("share.watch")
    ev = c.wait_event(lambda m: m.get("ev") == "share.now" and m.get("sub") == rid, 5)
    return ev["d"] if ev else None


def node_state(c):
    for ch in c.call("state.get")["r"]["children"]:
        if ch["name"] == "mt-node":
            return ch["state"]
    return None


def marks(e, prefix):
    """the fake node's marks: "node-" its starts (node-<pid>.json), "node-stop-" how each stopped"""
    out = []
    pat = "node-[0-9]*.json" if prefix == "node-" else prefix + "*"
    for fn in sorted(glob.glob(os.path.join(e.marks, pat))):
        try:
            out.append(json.load(open(fn, encoding="utf-8")) if fn.endswith(".json") else open(fn, encoding="utf-8").read().strip())
        except (OSError, ValueError):
            pass
    return out


def rp1():
    """a good profile: mt-node started from it and up by its ctl-status check (auth, then status)"""
    e, _ = engine("normal")
    try:
        c = e.chan()
        up = wait_for(lambda: node_state(c) == "up", 15)
        log = e.log()
        report("RP1", bool(up) and "PROFILE unsigned: a lab build" in log and "UP mt-node" in log,
               f"mt-node {node_state(c)}; the profile said unsigned (a lab build): {'PROFILE unsigned' in log}; up by its check: {'UP mt-node' in log}")
        c.close()
    finally:
        e.close()


def rp2():
    """the child's environment is exactly the profile's base_env and role env (RP-I1): the engine's own variables
    (an MT_BLOCK_TEST_ one among them) never reach it; PATH is the profile's, filled"""
    os.environ["MT_BLOCK_TEST_LEAK"] = "1"
    os.environ["DN_RP2_LEAK"] = "1"
    try:
        e, p = engine("normal")
    finally:
        del os.environ["MT_BLOCK_TEST_LEAK"], os.environ["DN_RP2_LEAK"]
    try:
        got = wait_for(lambda: marks(e, "node-"), 15)
        env = got[0]["env"] if got else {}
        norm = (lambda n: n.upper()) if WIN else (lambda n: n)
        be = p["base_env"][SYS]
        node = next(c for c in p["children"] if c["role"] == "node")   # P98: its role env too (MTL_RELEASE_KEYS, program-spec 98.6)
        want = ({norm(n) for n in be["pass"] if n in os.environ} | {norm(n) for n in be.get("set", {})}
                | {norm(n) for n in node["env"]})
        have = {norm(n) for n in env}
        sysroot = os.environ.get("SystemRoot", "")
        path = env.get("PATH", env.get("Path", ""))
        want_path = (PYBIN + ";" + sysroot + "\\System32;" + sysroot) if WIN else be["set"]["PATH"]
        leaked = [n for n in ("MT_BLOCK_TEST_LEAK", "DN_RP2_LEAK") if norm(n) in have]
        ok = have == want and not leaked and path == want_path
        report("RP2", ok, f"the child's names = the profile's: {have == want} (more: {sorted(have - want)}, missing: {sorted(want - have)}); "
               f"the engine's own variables leaked: {leaked or 'none'}; PATH the profile's: {path == want_path}")
    finally:
        e.close()


def rp3():
    """a refused profile (a test switch in it; an unknown placeholder; a missing binary): no child, DEGRADED"""
    def test_switch(p):
        [c for c in p["children"] if c["role"] == "member"][0]["env"]["MT_BLOCK_TEST_X"] = {"value": "1"}

    def unknown(p):
        [c for c in p["children"] if c["role"] == "node"][0]["args"].append({"opt": "--nope", "value": "{nope}"})

    def missing(p):
        [c for c in p["children"] if c["role"] == "head-serve"][0]["binary"][SYS] = "no-such-program-dn"   # SC-1's head left the profile (2297a29)
    out = []
    for name, edit, want in (("a test switch", test_switch, "a test switch MT_BLOCK_TEST_X"), ("an unknown placeholder", unknown, "{nope}"),
                             ("a missing binary", missing, "no-such-program-dn")):
        e, _ = engine("normal", edit)
        try:
            c = e.chan()
            st = c.call("state.get")["r"]
            time.sleep(0.5)
            what = st["engine"].get("what", "")
            out.append((name, st["engine"]["state"] == "DEGRADED" and what.startswith("the profile:") and want in what and node_state(c) is None, what))
            c.close()
        finally:
            e.close()
    report("RP3", all(x[1] for x in out), "; ".join(f"{n}: {'refused' if ok else 'NOT refused'} ({w})" for n, ok, w in out))


def rp4():
    """mt-node's check: a control port that answers nothing is hung after three failed checks, stopped, started again"""
    e, _ = engine("mute")
    try:
        hung = wait_for(lambda: "HUNG mt-node" in e.log(), 20)
        again = wait_for(lambda: len(marks(e, "node-")) >= 2, 20)
        report("RP4", bool(hung) and bool(again), f"HUNG after three failed checks: {bool(hung)}; started again: {bool(again)} ({len(marks(e, 'node-'))} starts)")
    finally:
        e.close()


def rp5():
    """the token: 64 hex and a newline, this user's alone, the one the node read, in no log line, removed at the stop"""
    e, _ = engine("normal")
    try:
        c = e.chan()
        wait_for(lambda: node_state(c) == "up", 15)
        tf = os.path.join(e.data, "run", "ctl-token")
        raw = open(tf, "rb").read()
        form = re.fullmatch(rb"[0-9a-f]{64}\n", raw) is not None
        mode_ok = WIN or stat.S_IMODE(os.stat(tf).st_mode) == 0o600
        node = marks(e, "node-")[-1]
        same = node["token_sha"] == hashlib.sha256(raw.strip()).hexdigest() and os.path.samefile(node["token_file"], tf)
        tok = raw.strip().decode()
        logs = "".join(open(f, encoding="utf-8", errors="replace").read() for f in glob.glob(os.path.join(e.data, "logs", "*")))
        in_logs = tok in logs or tok in json.dumps(c.call("state.get")["r"])
        c.call("engine.quit")
        c.close()
        e.p.wait(20)
        gone = not os.path.exists(tf)
        report("RP5", form and mode_ok and same and not in_logs and gone,
               f"64 hex and a newline: {form}; this user's alone: {mode_ok}; the node read it: {same}; in a log or an answer: {in_logs}; removed at the stop: {gone}")
    finally:
        e.close()


def rp6():
    """EV1: partner up and down, the meter, the relay, the owner: state.get's net and its events follow; a line for
    people is never taken"""
    e, _ = engine("events")
    try:
        c = e.chan()
        c.call("state.watch")
        peak = wait_for(lambda: (lambda n: n if n["partners_up"] == 1 and (n.get("meter") or {}).get("state") == "near" and n["relay"] == "trial" and n["owner"] == "paired" and n.get("fallback") == "used" else None)(c.call("state.get")["r"]["net"]), 15)
        ev = c.wait_event(lambda m: m.get("ev") == "state.changed" and "net" in m.get("d", {}), 5)
        down = wait_for(lambda: c.call("state.get")["r"]["net"]["partners_up"] == 0, 10)
        c.close()
        report("RP6", bool(peak) and ev is not None and bool(down),
               f"at the peak: {peak}; a net event on the channel: {ev is not None}; the partner down after: {bool(down)}")
    finally:
        e.close()


def rp7():
    """a version line that differs from the profile's: mt-node stopped, the engine DEGRADED, not started again"""
    e, p = engine("oldver")
    want = next(ch["version"] for ch in p["children"] if ch["role"] == "node")
    try:
        c = e.chan()
        st = wait_for(lambda: (lambda s: s if s["engine"]["state"] == "DEGRADED" else None)(c.call("state.get")["r"]), 15)
        time.sleep(1.0)
        n = len(marks(e, "node-"))
        what = st["engine"].get("what", "") if st else ""
        report("RP7", bool(st) and ("not the profile's " + want) in what and node_state(c) == "refused_stopped" and n == 1,
               f"DEGRADED: {what or 'no'}; mt-node {node_state(c)}; starts {n}")
        c.close()
    finally:
        e.close()


def rp8():
    """exit 2 (its own start refused): stopped until the next start, DEGRADED, no crash loop"""
    e, _ = engine("exit2")
    try:
        c = e.chan()
        st = wait_for(lambda: (lambda s: s if s["engine"]["state"] == "DEGRADED" else None)(c.call("state.get")["r"]), 15)
        time.sleep(1.0)
        starts = e.log().count("START mt-node")
        what = st["engine"].get("what", "") if st else ""
        report("RP8", bool(st) and "refused its own start (exit 2)" in what and node_state(c) == "refused_stopped" and starts == 1,
               f"DEGRADED: {what or 'no'}; mt-node {node_state(c)}; started {starts} time(s)")
        c.close()
    finally:
        e.close()


def rp9():
    """the stop: `quit` on its control port first (after auth); the node gone before the signal"""
    e, _ = engine("normal")
    try:
        c = e.chan()
        wait_for(lambda: node_state(c) == "up", 15)
        c.call("engine.quit")
        c.close()
        e.p.wait(20)
        how = marks(e, "node-stop-")
        log = e.log()
        report("RP9", how == ["quit"] and "asked on its control port (quit)" in log and "still there" not in log,
               f"the node stopped by: {how}; the engine asked quit first: {'asked on its control port' in log}; the signal needed: {'still there' in log}")
    finally:
        e.close()


def opt_of(m, name):
    a = m["argv"]
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else None


def saved_port(e):
    try:
        return int(json.load(open(os.path.join(e.data, "state.json"), encoding="utf-8")).get("udp_port", 0))
    except (OSError, ValueError):
        return None


def held(mode):
    """the first start exits 4 with link-spec 13's line; the engine's answer, read from the two starts' options"""
    e, _ = engine(mode)
    try:
        c = e.chan()
        two = wait_for(lambda: len(marks(e, "node-")) >= 2 and node_state(c) == "up", 20)
        ms = by_time(e, "node-")   # by when each started, not by pid
        log = e.log()
        st = c.call("state.get")["r"]
        c.close()
        return e, ms, log, st, bool(two)
    except Exception:
        e.close()
        raise


def rp11():
    """the UDP port held (exit 4, `bind udp N failed`): refused, not a crash; started again with a new --udp, kept"""
    e, ms, log, st, two = held("udpheld")
    try:
        u1, u2 = (opt_of(ms[0], "--udp"), opt_of(ms[1], "--udp")) if len(ms) >= 2 else (None, None)
        kept = saved_port(e)
        refused = "code 4 is a refusal" in log and "UDP port " + str(u1) + " held by another program" in log
        ok = two and refused and u1 and u2 and u1 != u2 and kept == int(u2) and "CRASH-LOOP" not in log and len(ms) == 2
        report("RP11", bool(ok), f"started again: {two} ({len(ms)} starts); refused, not a crash: {refused}; --udp {u1} then {u2}; state.json keeps {kept}")
    finally:
        e.close()


def rp12():
    """the control port held (exit 4, `control ADDR failed`): refused; started again with the same --udp, a new --ctl"""
    e, ms, log, st, two = held("ctlheld")
    try:
        u = [opt_of(m, "--udp") for m in ms]
        k = [opt_of(m, "--ctl") for m in ms]
        refused = "code 4 is a refusal" in log and "its control port held by another program" in log
        ok = two and refused and len(ms) == 2 and u[0] == u[1] and k[0] != k[1] and "drawn, kept" not in log
        report("RP12", bool(ok), f"started again: {two} ({len(ms)} starts); refused: {refused}; --udp {u}; --ctl {k}; a UDP port drawn: {'drawn, kept' in log}")
    finally:
        e.close()


def rp13():
    """the friends file (part 1c): {friends_file} is the data folder's keys/friends.txt, this device's public key and a
    newline (keycheck reads it from keys/device.key with the network's loader), 0600 on Linux, not written again when
    nothing changed"""
    def give(p):
        for ch in p["children"]:
            if ch["role"] == "node":
                ch["args"].append({"opt": "--friends", "value": "{friends_file}"})
    e, _ = engine("udpheld", give)   # two starts: the second must not write the file again
    try:
        c = e.chan()
        two = wait_for(lambda: len(marks(e, "node-")) >= 2 and node_state(c) == "up", 20)
        ms = by_time(e, "node-")
        c.close()
        want = os.path.join(e.data, "keys", "friends.txt")
        given = opt_of(ms[-1], "--friends") if ms else None
        same = bool(given) and os.path.exists(want) and os.path.samefile(given, want)
        raw = open(want, "rb").read() if os.path.exists(want) else b""
        pk = subprocess.run([tool("keycheck"), os.path.join(e.data, "keys", "device.key")], capture_output=True, text=True).stdout.strip()
        form = re.fullmatch(rb"[0-9a-f]{64}\n", raw) is not None and raw.decode().strip() == pk
        mode_ok = WIN or stat.S_IMODE(os.stat(want).st_mode) == 0o600
        writes = e.log().count("the friends file written")
        report("RP13", two and same and form and mode_ok and writes == 1,
               f"two starts: {two}; the path given is keys/friends.txt: {same}; its bytes the device's public key and a newline: {form}; this user's alone: {mode_ok}; written {writes} time(s)")
    finally:
        e.close()


# ---- part 2: the members (program-spec 52, "Part 2's shape")
def started(m):   # E.16 (i): the monotonic clock orders the starts; a wall clock can step back (WSL, 4 Dec: 1.9 s)
    return (0, m["mono"]) if "mono" in m else (1, m.get("at", 0))


def by_time(e, prefix):
    return sorted(marks(e, prefix), key=started)


def mstarts(e):
    out = []
    for fn in glob.glob(os.path.join(e.marks, "member-[0-9]*.json")):
        try:
            out.append(json.load(open(fn, encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return sorted(out, key=started)


def mstops(e):
    return glob.glob(os.path.join(e.marks, "member-stop-*.txt"))


def ports_sent(e):
    """the lists the fake node took by open-ports, in the order of the monotonic clock"""
    out = []
    for fn in glob.glob(os.path.join(e.marks, "node-ports-*.txt")):
        for line in open(fn, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return sorted(out, key=lambda x: x["mono"])


def member_stop_mono(e):
    for fn in mstops(e):
        for line in open(fn, encoding="utf-8"):
            if line.startswith("mono: "):
                return float(line[6:])
    return None


def member_up(c):
    m = member_of(c)
    return m if m and m["state"] == "up" else None


def norm(n):
    return n.upper() if WIN else n


def rp14():
    """a run: the member started as `member FILE FIRST PORT END` with the profile's twelve variables filled, up by its
    door; the door given to mt-node by open-ports, mt-node started once (part 2d)"""
    e, p = engine("normal", member="normal")
    try:
        c = e.chan()
        wait_for(lambda: node_state(c) == "up", 15)
        agree(c)
        up = wait_for(lambda: member_up(c), 30)
        ms = mstarts(e)
        nodes = by_time(e, "node-")
        m = ms[-1] if ms else {"words": [], "env": {}}
        port = m["words"][3] if len(m["words"]) == 5 else None
        words_ok = m["words"][:3] == ["member", e.part, "0"] and m["words"][4] == "12" if len(m["words"]) == 5 else False
        env = {norm(k): v for k, v in m["env"].items()}
        role = next(ch for ch in p["children"] if ch["role"] == "member")
        be = p["base_env"][SYS]
        want = {norm(n) for n in be["pass"] if n in os.environ} | {norm(n) for n in be.get("set", {})} | {norm(n) for n in role["env"] if n not in ("MT_BLOCK_CPU_ONLY", "MT_BLOCK_OWN_KEYS")}   # decision 232's, left out while the card is used (a29f55f); MT_BLOCK_OWN_KEYS left out on a computer with no owner (section 146, OK-I3: this engine has none)
        names_ok = set(env) == want
        last_node = nodes[-1] if nodes else {"argv": []}
        ctl = opt_of(last_node, "--ctl")
        vals = {
            "MT_BLOCK_NODE_CTL": env.get(norm("MT_BLOCK_NODE_CTL")) == ctl,
            "MT_BLOCK_NODE_CTL_TOKEN": os.path.exists(env.get(norm("MT_BLOCK_NODE_CTL_TOKEN"), "")) and os.path.samefile(env[norm("MT_BLOCK_NODE_CTL_TOKEN")], os.path.join(e.data, "run", "ctl-token")),
            "MT_BLOCK_FRIENDS": os.path.samefile(env.get(norm("MT_BLOCK_FRIENDS"), e.base), os.path.join(e.data, "keys", "friends.txt")),
            "LLAMA_MT_PART": env.get(norm("LLAMA_MT_PART")) == "4:0:12",
            "LLAMA_MT_PART_LAYERS": env.get(norm("LLAMA_MT_PART_LAYERS")) == "0:12",
            "MT_BLOCK_NGL": env.get(norm("MT_BLOCK_NGL")) == "0",
            "MT_BLOCK_EVENTS": env.get(norm("MT_BLOCK_EVENTS")) == "1",
            "MT_BLOCK_CARD_OUT": env.get(norm("MT_BLOCK_CARD_OUT"), "").replace("\\", "/").endswith("/D/own/0-11.card"),
        }
        sent = wait_for(lambda: (lambda ps: ps[-1]["list"] if ps else None)(ports_sent(e)) == port, 10)
        open_ok = port is not None and bool(sent) and len(by_time(e, "node-")) == 1
        c.close()
        bad = [k for k, v in vals.items() if not v]
        report("RP14", bool(up) and words_ok and names_ok and not bad and open_ok,
               f"up by its door: {bool(up)}; its words: {m['words'][:1] + ['FILE'] + m['words'][2:] if words_ok else m['words']}; "
               f"its names the profile's: {names_ok} (more: {sorted(set(env) - want)}, missing: {sorted(want - set(env))}); values wrong: {bad or 'none'}; "
               f"mt-node started {len(by_time(e, 'node-'))} time(s); the lists it took by open-ports {[x['list'] for x in ports_sent(e)]} (the door {port})")
    finally:
        e.close()


def rp15():
    """its events: state.get's member and share.now follow (working, COMMITTED, two sessions), counts and states only"""
    e, _ = engine("normal", member="events")
    try:
        c = e.chan()
        agree(c)
        m = wait_for(lambda: (lambda x: x if x and x["state"] == "up" and x.get("member", {}).get("sessions") == 2 else None)(member_of(c)), 30)
        sn = wait_for(lambda: (lambda d: d if d and d.get("working") and d.get("sessions") else None)(share_now(c)), 10)
        mm = (m or {}).get("member", {})
        ok_m = bool(m) and mm.get("ready") is True and mm.get("places") == 1 and mm.get("state") == "committed" and mm.get("first") == 0 and mm.get("last") == 11
        ok_s = bool(sn) and sn["role"] == "COMMITTED" and sn["sessions"] == [{"model": "A test model", "n": 2}] and isinstance(sn["since"], (int, float))
        c.close()
        report("RP15", ok_m and ok_s, f"the member: {mm}; share.now: working {sn and sn.get('working')}, role {sn and sn.get('role')}, sessions {sn and sn.get('sessions')}")
    finally:
        e.close()


def rp16():
    """exit 4, its door held: refused, not a crash; a new door kept; mt-node given it by open-ports"""
    e, _ = engine("normal", member="doorheld")
    try:
        c = e.chan()
        agree(c)
        up = wait_for(lambda: len(mstarts(e)) >= 2 and member_up(c), 40)
        ms = mstarts(e)
        p1, p2 = (ms[0]["words"][3], ms[1]["words"][3]) if len(ms) >= 2 else (None, None)
        kept = json.load(open(os.path.join(e.data, "state.json"), encoding="utf-8")).get("member_ports", {})
        node_ok = wait_for(lambda: (lambda ps: bool(ps) and ps[-1]["list"] == p2)(ports_sent(e)), 10)
        log = e.log()
        refused = "code 4 is a refusal" in log and "held by another program (exit 4)" in log and "CRASH-LOOP" not in log
        c.close()
        report("RP16", bool(up) and refused and p1 != p2 and str(list(kept.values())[0] if kept else None) == p2 and bool(node_ok),
               f"up again: {bool(up)}; refused, not a crash: {refused}; the door {p1} then {p2}; kept {kept and list(kept.values())}; mt-node's open ports the new door: {bool(node_ok)}")
    finally:
        e.close()


def rp17():
    """the guard: no room, not started and said (MEMORY in the offer's why); room again, started"""
    tight = dict(ROOM, ram_free_mb=2000)   # the run needs about 121 MB; 2000 less the margin (3072) leaves none
    e, _ = engine("normal", member="normal", room=tight)
    try:
        c = e.chan()
        agree(c)
        said = wait_for(lambda: "GUARD" in e.log() and "not started now" in e.log(), 20)
        time.sleep(1.0)
        none = len(mstarts(e)) == 0
        why = c.call("offer.why")["r"]
        waits = (member_of(c) or {}).get("member", {}).get("waits_for_room")
        sense(e, ROOM)
        up = wait_for(lambda: member_up(c), 30)
        c.close()
        report("RP17", bool(said) and none and why.get("reason") == "MEMORY" and waits is True and bool(up),
               f"said: {bool(said)}; not started: {none}; the offer's why: {why.get('reason')}; waits for room: {waits}; started with room: {bool(up)}")
    finally:
        e.close()


def rp18():
    """exit 3, the share does not fit now: refused, started again after 60 s (3 s here), no crash count"""
    e, _ = engine("normal", member="nofit")
    try:
        c = e.chan()
        agree(c)
        up = wait_for(lambda: len(mstarts(e)) >= 2 and member_up(c), 40)
        ms = mstarts(e)
        gap = ms[1]["mono"] - ms[0]["mono"] if len(ms) >= 2 else 0   # the monotonic clock: a wall clock may step (seen under load in WSL)
        log = e.log()
        c.close()
        ok = bool(up) and "code 3 is a refusal" in log and "CRASH-LOOP" not in log and gap >= 2.5
        if not ok:   # the engine's lines about its member, to read why
            keys = ("MEMBER", "START", "EXIT", "REFUSED", "AGAIN", "STOP", "DROPPED", "UP ")
            print("\n".join(l for l in log.splitlines() if any(k in l for k in keys))[-4000:])
            print("the marks' times (wall, monotonic):", [(round(m['at'], 3), round(m['mono'], 3)) for m in ms])
        report("RP18", ok, f"up again: {bool(up)}; refused: {'code 3 is a refusal' in log}; the second start {gap:.1f} s after the first")
    finally:
        e.close()


def rp19():
    """`roles` without block: the member stopped and dropped; with it again: started again"""
    e, _ = engine("normal", member="normal")
    try:
        c = e.chan()
        agree(c)
        up1 = wait_for(lambda: member_up(c), 30)
        c.call("offer.set", {"roles": "relay,verifier"})
        gone = wait_for(lambda: member_of(c) is None and len(mstops(e)) == 1, 15)
        c.call("offer.set", {"roles": "block,relay,verifier"})
        up2 = wait_for(lambda: member_up(c) and len(mstarts(e)) == 2, 30)
        c.close()
        report("RP19", bool(up1) and bool(gone) and bool(up2), f"up: {bool(up1)}; stopped by its signal and dropped: {bool(gone)}; started again: {bool(up2)}")
    finally:
        e.close()


def rp20():
    """the run gone: its member stopped and dropped; `open-ports -` sent after the member exited (PORTS-E2), mt-node
    started once"""
    e, _ = engine("normal", member="normal")
    try:
        c = e.chan()
        agree(c)
        up = wait_for(lambda: member_up(c), 30)
        runs(e, [])
        gone = wait_for(lambda: member_of(c) is None and len(mstops(e)) == 1, 15)
        dash = wait_for(lambda: (lambda ps: ps[-1] if ps and ps[-1]["list"] == "-" else None)(ports_sent(e)), 15)
        stop_at = member_stop_mono(e)
        why = c.call("offer.why")["r"]
        c.close()
        no_door = bool(dash) and stop_at is not None and dash["mono"] > stop_at and len(by_time(e, "node-")) == 1
        report("RP20", bool(up) and bool(gone) and no_door and why.get("reason") == "PLAN",
               f"up: {bool(up)}; stopped and dropped: {bool(gone)}; `open-ports -` after the member's exit, the node started once: {no_door}; the offer's why: {why.get('reason')}")
    finally:
        e.close()


# ---- part 2c: the node's control port kept for the engine's run (CTL-E1)
RUN2 = dict(RUN, run=[2, 4], first=12, end=24)


def ups(c):
    return sum(1 for ch in c.call("state.get")["r"]["children"] if ch["name"].startswith("member-") and ch["state"] == "up")


def of_run(e, part):
    return [m for m in mstarts(e) if {norm(k): v for k, v in m["env"].items()}.get(norm("LLAMA_MT_PART")) == part]


def ctl_env(m):
    return {norm(k): v for k, v in m["env"].items()}.get(norm("MT_BLOCK_NODE_CTL"))


def rp21():
    """the members' doors changed: given by open-ports, mt-node not started again, its --ctl one, the member already up
    not started again"""
    e, _ = engine("normal", member="normal")
    try:
        c = e.chan()
        agree(c)
        up1 = wait_for(lambda: member_up(c), 30)
        runs(e, [RUN, RUN2])
        two = wait_for(lambda: ups(c) == 2 and (lambda ps: bool(ps) and ps[-1]["list"].count(",") == 1)(ports_sent(e)), 30)
        ctls = [opt_of(n, "--ctl") for n in by_time(e, "node-")]
        first = of_run(e, "4:0:12")
        c.close()
        ok = bool(up1) and bool(two) and len(ctls) == 1 and len(first) == 1 and ctl_env(first[0]) == ctls[-1]
        report("RP21", ok, f"two members up: {bool(two)}; mt-node's --ctl over {len(ctls)} starts: {sorted(set(ctls))}; the first member's starts: {len(first)}")
    finally:
        e.close()


def rp22():
    """the control port held at the node's third start: a new --ctl; the member that was up stopped and started again with
    it once the node is up"""
    e, _ = engine("errctl3", member="normal")   # part 2d: an open-ports err starts the node again, so it has a third start
    try:
        c = e.chan()
        agree(c)
        up1 = wait_for(lambda: member_up(c), 30)
        runs(e, [RUN, RUN2])
        done = wait_for(lambda: len(by_time(e, "node-")) >= 4 and node_state(c) == "up" and ups(c) == 2 and len(of_run(e, "4:0:12")) >= 2, 40)
        ctls = [opt_of(n, "--ctl") for n in by_time(e, "node-")]
        first = of_run(e, "4:0:12")
        log = e.log()
        c.close()
        same_before = len(ctls) >= 4 and ctls[0] == ctls[1] == ctls[2] and ctls[3] != ctls[2]
        member_ok = len(first) >= 2 and ctl_env(first[0]) == ctls[1] and ctl_env(first[-1]) == ctls[-1]
        said = "member(s) started again with it" in log
        report("RP22", bool(up1) and bool(done) and same_before and member_ok and said,
               f"node starts {len(ctls)}, --ctl {ctls}; the first member's control ports {[ctl_env(m) for m in first]}; said: {said}")
    finally:
        e.close()


def rp23():
    """an `err` answer to open-ports (or none): mt-node started again with the doors as --open-ports, its --ctl the same,
    said"""
    # Read by the err itself (open item E.16 (i), mended 4 Dec): the fake node keeps each ask it answered `err`
    # (node-portserr-<pid>.txt); the start that answers the err is the first after it, by the monotonic clock. The
    # misses' cause, read on P98's WSL run (4 Dec 10:10): WSL's wall clock stepped back 1.9 s between the node's two
    # starts, and the starts were ordered by it (the engine's own lines were right). A start before the err (a node
    # restarted for a hang before its member was up) is not this case's: it passes when the engine's log says why
    # (its "HUNG mt-node" line), and is named.
    e, _ = engine("portserr", member="normal")
    try:
        c = e.chan()
        agree(c)

        def errs():
            out = []
            for fn in glob.glob(os.path.join(e.marks, "node-portserr-*.txt")):
                for line in open(fn, encoding="utf-8"):
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
            return sorted(out, key=lambda x: x["mono"])

        def after_err():
            er = errs()
            return [n for n in by_time(e, "node-") if er and n["mono"] > er[0]["mono"]]
        up = wait_for(lambda: member_up(c) and after_err(), 30)
        nodes, er = by_time(e, "node-"), errs()
        port = (mstarts(e) or [{"words": [None] * 5}])[-1]["words"][3]
        ctls = [opt_of(n, "--ctl") for n in nodes]
        log = e.log()
        c.close()
        said = "did not take the members' doors (err open-ports takes one list" in log
        later = after_err()
        before = [n for n in nodes if er and n["mono"] <= er[0]["mono"]]
        hung = [ln for ln in log.splitlines() if "HUNG mt-node" in ln]
        early = len(before) - 1   # starts before the err beyond the first: each must have its reason in the log
        ok = (bool(up) and len(er) == 1 and len(later) == 1 and opt_of(later[0], "--open-ports") == port and
              len(set(ctls)) == 1 and said and early >= 0 and (early == 0 or len(hung) >= early))
        if not ok or early:   # the engine's lines, to read why
            keys = ("START", "UP ", "MEMBER", "CHECK", "HUNG", "STOP", "AGAIN", "PORT", "EXIT", "REFUSED")
            print("\n".join(l for l in log.splitlines() if any(k in l for k in keys))[-5000:])
            print("the node starts' options:", [(opt_of(n, "--open-ports"), opt_of(n, "--ctl")) for n in nodes])
        report("RP23", ok, f"node starts {len(nodes)} ({early} before the err beyond the first, HUNG lines {len(hung)}); err'd asks {len(er)}; "
                           f"the start after it: --open-ports {opt_of(later[0], '--open-ports') if later else None} (the door {port}), "
                           f"{len(later)} start(s) after it; --ctl {sorted(set(ctls))}; said: {said}")
    finally:
        e.close()


def rp24():
    """part 2d (Windows): os.h's write_whole over a file another program holds open: a reader that shares deletion, at
    once (the POSIX rename); one that does not and lets go after 0.4 s, after it; one that holds it 3 s, refused after
    about 1 s, the old bytes whole and no temporary left"""
    import ctypes
    import tempfile
    import threading
    d = tempdir("dn-rw-")
    f = os.path.join(d, "ctl-token")
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    k32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]

    def put(t):
        with open(f, "wb") as fh:
            fh.write(t.encode())

    def ask(t):
        r = subprocess.run([tool("oscheck"), "rewrite", f, t], capture_output=True, text=True)
        w = r.stdout.split()
        return (w[0] if w else "?", int(w[1]) if len(w) > 1 else -1)

    def hold(share, secs):   # GENERIC_READ with these sharing modes, let go after secs
        h = k32.CreateFileW(f, 0x80000000, share, None, 3, 0x80, None)
        th = threading.Thread(target=lambda: (time.sleep(secs), k32.CloseHandle(h)))
        th.start()
        return th

    def got():
        with open(f, "rb") as fh:
            return fh.read().decode()
    try:
        put("old"); th = hold(7, 1.0); a = ask("one"); th.join(); ra = got()
        put("old"); th = hold(3, 0.4); b = ask("two"); th.join(); rb = got()
        put("old"); th = hold(3, 3.0); cc = ask("three"); th.join(); rc = got()
        left = os.path.exists(f + ".tmp")
        ok = (a[0] == "ok" and a[1] < 300 and ra == "one" and b[0] == "ok" and b[1] >= 250 and rb == "two"
              and cc[0] == "failed" and 900 <= cc[1] <= 2500 and rc == "old" and not left)
        report("RP24", ok, f"a reader that shares deletion: {a[0]} in {a[1]} ms ({ra!r}); one that lets go in 0.4 s: {b[0]} in {b[1]} ms ({rb!r}); "
                           f"one that holds it 3 s: {cc[0]} in {cc[1]} ms, the file {rc!r}, a temporary left: {left}")
    finally:
        shutil.rmtree(d, ignore_errors=True)



# ---- section 66 (E.15 (a), (c), (d)): each member's places, the device's paging, a removal by notice
def offer(e):
    try:
        return json.load(open(os.path.join(e.data, "keys", "device.key.offer"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def mfield(c, k):
    return ((member_of(c) or {}).get("member") or {}).get(k)


def ended_mono(e):
    for fn in glob.glob(os.path.join(e.marks, "member-ended-*.txt")):
        try:
            return float(open(fn, encoding="utf-8").read())
        except (OSError, ValueError):
            pass
    return None


def rp25():
    """places from the member's own measure (PL-E1): 300 MB a place; 4,000 MB free less the margin (3,072) and its one
    place's 300 MB added back: 1,228 MB, 4 places; the offer's places_runs and places, state.get's place_mb and target;
    a PLACES line with no MB: 1 place, said once"""
    room = dict(ROOM, ram_free_mb=4000)
    e, _ = engine("normal", member="measured:300", room=room)
    try:
        c = e.chan()
        agree(c)
        four = wait_for(lambda: (lambda o: o if o.get("places_runs") == {"0-11": 4} and o.get("places") == 4 else None)(offer(e)), 30)
        took = wait_for(lambda: mfield(c, "places") == 4, 10)
        mm = (member_of(c) or {}).get("member", {})
        log = e.log()
        said = "300 MB a place, its own measure" in log and "1 -> 4 places" in log
        c.close()
    finally:
        e.close()
    e, _ = engine("normal", member="measured:-", room=room)
    try:
        c = e.chan()
        agree(c)
        up = wait_for(lambda: member_up(c), 30)
        time.sleep(1.0)
        o2 = offer(e)
        said2 = e.log().count("no MB a place in its line: 1 place") == 1
        mm2 = (member_of(c) or {}).get("member", {})
        c.close()
    finally:
        e.close()
    ok = bool(four) and bool(took) and mm.get("place_mb") == 300 and mm.get("target") == 4 and said and bool(up) and \
        o2.get("places_runs") == {"0-11": 1} and o2.get("places") == 1 and said2 and mm2.get("place_mb") is None and mm2.get("target") == 1
    report("RP25", ok, f"measured: places_runs {four and four.get('places_runs')}, places {four and four.get('places')}, "
                       f"the member took {mm.get('places')}, place_mb {mm.get('place_mb')}, target {mm.get('target')}, said {said}; "
                       f"no MB: places_runs {o2.get('places_runs')}, places {o2.get('places')}, said once {said2}, place_mb {mm2.get('place_mb')}")


def rp26():
    """two members on one memory share it equally (PL-E1): the owner's ram_mb 2,042 less their weights (2 x 121 MB):
    1,800 MB, 900 each, 3 places at 300 MB; ram_mb 2,642: 4 each; the second's run gone (no session: stopped at once):
    the first alone, 2,642 - 121 = 2,521 MB, 8 places"""
    e, _ = engine("normal", member="measured:300")
    try:
        c = e.chan()
        agree(c)
        c.call("offer.set", {"ram_mb": 2042})
        runs(e, [RUN, RUN2])
        three = wait_for(lambda: offer(e).get("places_runs") == {"0-11": 3, "12-23": 3}, 30)
        c.call("offer.set", {"ram_mb": 2642})
        four = wait_for(lambda: offer(e).get("places_runs") == {"0-11": 4, "12-23": 4}, 10)
        runs(e, [RUN])
        eight = wait_for(lambda: offer(e).get("places_runs") == {"0-11": 8}, 15)
        least = offer(e).get("places")
        c.close()
        report("RP26", bool(three) and bool(four) and bool(eight) and least == 8,
               f"3 and 3 under 2,042 MB: {bool(three)}; 4 and 4 under 2,642 MB: {bool(four)}; the first alone 8: {bool(eight)}; "
               f"places {least}; the last places_runs {offer(e).get('places_runs')}")
    finally:
        e.close()


def rp27():
    """the paging watch (PW-E1), two members at 3 places (RP26's ceiling): one reading of 500 then quiet does nothing; 500
    twice in a row: the member with the most MB gives one back, then the other 10 s later (0.5 s here), one at a time;
    MEMORY names it; 10 quiet minutes (30 s here) bring both back to 3; a count that cannot be read is said once"""
    e, _ = engine("normal", member="measured:300")
    try:
        c = e.chan()
        agree(c)
        c.call("offer.set", {"ram_mb": 2042})
        runs(e, [RUN, RUN2])
        three = wait_for(lambda: offer(e).get("places_runs") == {"0-11": 3, "12-23": 3}, 30)
        sense(e, dict(ROOM, pages_out_s=[500, 0]))
        time.sleep(1.0)
        stray = offer(e).get("places_runs") == {"0-11": 3, "12-23": 3} and "places given back one at a time" not in e.log()
        sense(e, dict(ROOM, pages_out_s=500))
        one = wait_for(lambda: sorted(offer(e).get("places_runs", {}).values()) == [2, 3], 5, 0.02)
        t1 = mono()
        two = wait_for(lambda: sorted(offer(e).get("places_runs", {}).values()) == [2, 2], 5, 0.02)
        t2 = mono()
        sense(e, dict(ROOM, pages_out_s=0))
        why = c.call("offer.why")["r"].get("reason")
        back = wait_for(lambda: offer(e).get("places_runs") == {"0-11": 3, "12-23": 3}, 60)
        why2 = c.call("offer.why")["r"].get("reason")
        sense(e, dict(ROOM, pages_out_s=None))
        unread = wait_for(lambda: e.log().count("cannot be read: the members' own watches alone") == 1, 5)
        c.close()
        ok = bool(three) and stray and bool(one) and bool(two) and t2 - t1 >= 0.35 and why == "MEMORY" and bool(back) and why2 is None and bool(unread)
        report("RP27", ok, f"at 3 and 3: {bool(three)}; a stray reading did nothing: {stray}; one given back: {bool(one)}, the other "
                           f"{t2 - t1:.2f} s later: {bool(two)}; the why {why}; back to 3 and 3 after the quiet: {bool(back)} (why then {why2}); "
                           f"unreadable said once: {bool(unread)}")
    finally:
        e.close()


def rp28():
    """a removal by notice (RM-E1): a member with two sessions whose run is dropped has its entry 0 and is leaving, is not
    stopped while they are open, and is stopped once its fake notice ends them (1 s); a stuck one is stopped at the
    notice + 1 s (121 s, 6.05 s here); a member with none is stopped at once (RP20)"""
    e, _ = engine("normal", member="sessions:300")
    try:
        c = e.chan()
        agree(c)
        two = wait_for(lambda: mfield(c, "sessions") == 2, 30)
        runs(e, [])
        zero = wait_for(lambda: offer(e).get("places_runs") == {"0-11": 0} and mfield(c, "leaving") is True, 5)
        gone = wait_for(lambda: member_of(c) is None and len(mstops(e)) == 1, 15)
        ended, stop_at = ended_mono(e), member_stop_mono(e)
        after = ended is not None and stop_at is not None and stop_at >= ended and stop_at - ended < 1.5
        said = "its places 0 by notice" in e.log() and "its sessions ended; stopped" in e.log()
        c.close()
    finally:
        e.close()
    e, _ = engine("normal", member="stuck:300")
    try:
        c = e.chan()
        agree(c)
        two2 = wait_for(lambda: mfield(c, "sessions") == 2, 30)
        t0 = mono()
        runs(e, [])
        gone2 = wait_for(lambda: member_of(c) is None and len(mstops(e)) == 1, 20)
        stop2 = member_stop_mono(e)
        gap = stop2 - t0 if stop2 is not None else -1
        said2 = "the notice ended; stopped" in e.log()
        c.close()
    finally:
        e.close()
    ok = bool(two) and bool(zero) and bool(gone) and after and said and bool(two2) and bool(gone2) and 5.5 <= gap <= 9.0 and said2
    report("RP28", ok, f"two sessions: {bool(two)}; its entry 0, leaving: {bool(zero)}; stopped: {bool(gone)}, after its sessions ended "
                       f"({None if not after else round(stop_at - ended, 2)} s after): {after}; said: {said}; a stuck one stopped "
                       f"{gap:.2f} s after its run went (the notice + 1 s, 6.05 s here): {bool(gone2)}, said {said2}")


def rp29():
    """the run wanted back while its member leaves: the leaving ended, its entry back above 0 (reckoned again), the same
    process kept past the notice"""
    e, _ = engine("normal", member="stuck:300", room=dict(ROOM, ram_free_mb=4000))
    try:
        c = e.chan()
        agree(c)
        four = wait_for(lambda: offer(e).get("places_runs") == {"0-11": 4}, 30)
        runs(e, [])
        zero = wait_for(lambda: offer(e).get("places_runs") == {"0-11": 0} and mfield(c, "leaving") is True, 5)
        runs(e, [RUN])
        back = wait_for(lambda: (offer(e).get("places_runs") or {}).get("0-11", 0) >= 1 and mfield(c, "leaving") is False, 5)
        time.sleep(7.0)   # past the notice + 1 s
        kept = len(mstarts(e)) == 1 and len(mstops(e)) == 0 and bool(member_up(c))
        said = "its leaving ended" in e.log()
        entry = (offer(e).get("places_runs") or {}).get("0-11")
        c.close()
        report("RP29", bool(four) and bool(zero) and bool(back) and kept and said,
               f"at 4: {bool(four)}; leaving at 0: {bool(zero)}; back: {bool(back)} (its entry now {entry}); the same process past the "
               f"notice: {kept}; said: {said}")
    finally:
        e.close()



# ---- section 67: the owner's graphics card
def rp30():
    """the card switch: a member on a card with room starts with MT_BLOCK_NGL 99 and no MT_BLOCK_CPU_ONLY; off: started
    again with NGL 0 and CPU_ONLY 1 (the room unchanged); on again: NGL 99, CPU_ONLY left out"""
    e, _ = engine("normal", member="normal", room=dict(ROOM, card_free_mb=50000))
    try:
        c = e.chan()
        agree(c)
        up = wait_for(lambda: member_up(c), 30)
        env = lambda m: {norm(k): v for k, v in m["env"].items()}
        first = env(mstarts(e)[-1]) if mstarts(e) else {}
        c.call("offer.set", {"use_card": False})
        off = wait_for(lambda: len(mstarts(e)) >= 2 and member_up(c), 30)
        second = env(mstarts(e)[-1]) if len(mstarts(e)) >= 2 else {}
        c.call("offer.set", {"use_card": True})
        on = wait_for(lambda: len(mstarts(e)) >= 3 and member_up(c), 30)
        third = env(mstarts(e)[-1]) if len(mstarts(e)) >= 3 else {}
        k, n = norm("MT_BLOCK_CPU_ONLY"), norm("MT_BLOCK_NGL")
        ok = bool(up) and first.get(n) == "99" and k not in first and bool(off) and second.get(n) == "0" and second.get(k) == "1" and \
            bool(on) and third.get(n) == "99" and k not in third
        c.close()
        report("RP30", ok, f"first: NGL {first.get(n)}, CPU_ONLY {first.get(k)}; off: NGL {second.get(n)}, CPU_ONLY {second.get(k)}; "
                           f"on again: NGL {third.get(n)}, CPU_ONLY {third.get(k)}")
    finally:
        e.close()



# ---- section 68 (E.15 (b)): a member's start time from this computer's own starts
BIG = dict(RUN, mb=100000)   # the test's figure (its file is small): 100,010 MB with the common entry


def rp31():
    """the first start of a 100,010 MB run waits 2,030 s at 100 MB/s, said; its ready 1.5 s after its start keeps one rate
    in state.json (2,000 MB/s, the top bound); its next member's check waits 130 s, saying the measured rate"""
    room = dict(ROOM, ram_free_mb=300000)
    e, _ = engine("normal", member="slow", room=room, start=False)
    runs(e, [BIG])
    e.start()
    try:
        c = e.chan()
        agree(c)
        up = wait_for(lambda: member_up(c), 30)
        first = "its check waits 2030 s (100 MB/s, not yet measured)" in e.log()
        st = wait_for(lambda: (lambda d: d.get("start_rates"))(json.load(open(os.path.join(e.data, "state.json"), encoding="utf-8"))), 5)
        c.call("offer.set", {"roles": "relay,verifier"})
        gone = wait_for(lambda: member_of(c) is None and len(mstops(e)) == 1, 15)
        c.call("offer.set", {"roles": "block,relay,verifier"})
        again = wait_for(lambda: member_up(c) and len(mstarts(e)) == 2, 30)
        second = "its check waits 130 s (2000 MB/s, this computer's slowest of its last" in e.log()
        c.close()
        report("RP31", bool(up) and first and st == [2000] and bool(gone) and bool(again) and second,
               f"up: {bool(up)}; the first wait said 2,030 s at 100 MB/s: {first}; start_rates {st}; started again: {bool(again)}; "
               f"the next wait 130 s at 2,000 MB/s: {second}")
    finally:
        e.close()


def rp32():
    """state.json's start_rates not a list of rates: read as none, said once; the wait at 100 MB/s"""
    e, _ = engine("normal", member="normal", start=False)
    os.makedirs(e.data, exist_ok=True)
    with open(os.path.join(e.data, "state.json"), "w", encoding="utf-8") as fh:
        json.dump({"version": "0.1.0", "clean_stop": True, "start_rates": ["fast", 3]}, fh)
    e.start()
    try:
        c = e.chan()
        agree(c)
        up = wait_for(lambda: member_up(c), 30)
        log = e.log()
        said = log.count("start_rates is not a list of rates: read as none, 100 MB/s") == 1
        stand = "(100 MB/s, not yet measured)" in log
        c.close()
        report("RP32", bool(up) and said and stand, f"up: {bool(up)}; said once: {said}; the wait at 100 MB/s: {stand}")
    finally:
        e.close()



# ---- section 69 (NS-E1): mt-node v9.6s's held port, by its EV1 stop
def rp33():
    """the UDP port held, said by the event alone (nothing on its error stream): a new --udp, kept, said as its event's"""
    e, ms, log, st, two = held("udpheld_ev")
    try:
        u1, u2 = (opt_of(ms[0], "--udp"), opt_of(ms[1], "--udp")) if len(ms) >= 2 else (None, None)
        kept = saved_port(e)
        said = "UDP port " + str(u1) + " held by another program (exit 4, its event)" in log
        ok = two and said and u1 and u2 and u1 != u2 and kept == int(u2) and "CRASH-LOOP" not in log and len(ms) == 2
        report("RP33", bool(ok), f"started again: {two} ({len(ms)} starts); said by its event: {said}; --udp {u1} then {u2}; state.json keeps {kept}")
    finally:
        e.close()


def rp34():
    """the control port held, said by the event alone: a new --ctl, the same --udp, said as its event's"""
    e, ms, log, st, two = held("ctlheld_ev")
    try:
        u = [opt_of(m, "--udp") for m in ms]
        k = [opt_of(m, "--ctl") for m in ms]
        said = "its control port held by another program (exit 4, its event)" in log
        ok = two and said and len(ms) == 2 and u[0] == u[1] and k[0] != k[1] and "drawn, kept" not in log
        report("RP34", bool(ok), f"started again: {two} ({len(ms)} starts); said by its event: {said}; --udp {u}; --ctl {k}")
    finally:
        e.close()



# ---- section 70 (load on ask's first round) and the network's 706907a
def second_member(c):
    for ch in c.call("state.get")["r"]["children"]:
        if ch["name"].startswith("member-") and (ch.get("member") or {}).get("first") == 12:
            return ch
    return None


def rp35():
    """LK-E3: a run loaded, a second held with no room for it: with load_on_ask on, its member is on disk and the offer's
    why names no MEMORY; off, it is waiting and MEMORY is named, as before"""
    e, _ = engine("normal", member="normal")
    try:
        c = e.chan()
        agree(c)
        c.call("offer.set", {"load_on_ask": True})
        up = wait_for(lambda: member_up(c), 30)
        sense(e, dict(ROOM, ram_free_mb=3072 + 100))   # no room now for another 121 MB run
        runs(e, [RUN, RUN2])
        waits = wait_for(lambda: (second_member(c) or {}).get("member", {}).get("waits_for_room"), 15)
        on_disk = (second_member(c) or {}).get("member", {}).get("on_disk")
        why_on = c.call("offer.why")["r"].get("reason")
        c.call("offer.set", {"load_on_ask": False})
        off = wait_for(lambda: (second_member(c) or {}).get("member", {}).get("on_disk") is False, 5)
        why_off = wait_for(lambda: c.call("offer.why")["r"].get("reason") == "MEMORY", 5)
        c.close()
        report("RP35", bool(up) and bool(waits) and on_disk is True and why_on != "MEMORY" and bool(off) and bool(why_off),
               f"the first up: {bool(up)}; the second waits for room: {bool(waits)}; on: on disk {on_disk}, the why {why_on}; off: on disk False {bool(off)}, MEMORY {bool(why_off)}")
    finally:
        e.close()


def rp36():
    """block-id is a one-shot subcommand (block-layer-spec 8k): a profile whose member's argv starts with it is refused"""
    def edit(p):
        [c for c in p["children"] if c["role"] == "member"][0]["argv"] = ["block-id", "{part_file}", "{first}", "{end}"]
    e, _ = engine("normal", edit)
    try:
        c = e.chan()
        st = c.call("state.get")["r"]
        what = st["engine"].get("what", "")
        ok = st["engine"]["state"] == "DEGRADED" and "a one-shot subcommand block-id" in what
        c.close()
        report("RP36", ok, f"the engine {st['engine']['state']}: {what}")
    finally:
        e.close()



# ---- section 70, round P56: a run's identity, D/disk.txt, the load on another computer's ask
def fake_id(e, first, end):
    import hashlib
    return hashlib.sha256(f"{os.path.basename(e.part)}:{first}:{end}".encode()).hexdigest()[:32] + f" {first} {end - 1} 2048"


def block_ids(e):
    try:
        return json.load(open(os.path.join(e.data, "state.json"), encoding="utf-8")).get("block_ids", {})
    except (OSError, ValueError):
        return {}


def disk_txt(e):
    try:
        return open(os.path.join(e.data, "D", "disk.txt"), encoding="utf-8").read()
    except OSError:
        return None


def two_held(member="normal"):
    """RUN loaded and RUN2 kept on disk (load_on_ask on, no room left for a second run once the first is up)"""
    e, _ = engine("normal", member=member)
    c = e.chan()
    agree(c)
    c.call("offer.set", {"load_on_ask": True})
    up = wait_for(lambda: member_up(c), 30)
    sense(e, dict(ROOM, ram_free_mb=3072 + 100))
    runs(e, [RUN, RUN2])
    disk = wait_for(lambda: (second_member(c) or {}).get("member", {}).get("on_disk"), 15)
    return e, c, bool(up) and bool(disk)


def advise(e, ident, load_on_ask=1, until_s=120):
    m, f, l, w = ident.split()
    a = {"t": int(time.time()), "entries": [], "asked": [{"model": m, "layers": f"{f}:{int(l) + 1}", "first": int(f), "last": int(l), "width": int(w),
         "load_s": 1, "asked": 1, "since": int(time.time()), "until": int(time.time()) + until_s, "load_on_ask": load_on_ask, "size_mb": 110, "manifest": ""}]}
    os.makedirs(os.path.join(e.data, "D"), exist_ok=True)
    write_json(os.path.join(e.data, "D", "advice.json"), a)


def rp37():
    """LK-E5, LK-E6: each held run's identity read by mt-block's block-id and kept; disk.txt names the run on disk with its
    identity and its load seconds (its MB over this computer's start rate, rounded up); with the switch off, empty"""
    e, c, ok0 = two_held()
    try:
        ids = wait_for(lambda: (lambda b: b if len(b) == 2 else None)(block_ids(e)), 15) or {}
        import math
        rates = json.load(open(os.path.join(e.data, "state.json"), encoding="utf-8")).get("start_rates") or [100]
        want = fake_id(e, 12, 24) + f" {math.ceil(110 / min(rates))}\n"   # its 110 MB over this computer's slowest start rate
        listed = wait_for(lambda: disk_txt(e) == want, 10)
        c.call("offer.set", {"load_on_ask": False})
        empty = wait_for(lambda: disk_txt(e) == "", 10)
        c.close()
        report("RP37", ok0 and sorted(ids.values()) == sorted([fake_id(e, 0, 12), fake_id(e, 12, 24)]) and bool(listed) and bool(empty),
               f"set up: {ok0}; block_ids {ids}; disk.txt {disk_txt(e)!r} after the switch off (listed before: {bool(listed)})")
    finally:
        e.close()


def rp38():
    """LK-E7: an ask for the run on disk, no room: the loaded member with no session gives its room (stopped, then waiting);
    once memory is free the asked member starts first, said ASKED"""
    e, c, ok0 = two_held()
    try:
        wait_for(lambda: len(block_ids(e)) == 2, 15)
        n0 = len(mstops(e))
        advise(e, fake_id(e, 12, 24))
        gave = wait_for(lambda: len(mstops(e)) > n0, 15)
        sense(e, dict(ROOM, ram_free_mb=3072 + 150))   # the giver's memory free again: room for one run
        loaded = wait_for(lambda: "loaded for another computer's ask" in e.log() and ((second_member(c) or {}).get("state") == "up"), 30)
        said = "gives its room for layers 12-23" in e.log()
        c.close()
        report("RP38", ok0 and bool(gave) and bool(loaded) and said, f"set up: {ok0}; the idle member stopped: {bool(gave)}; said: {said}; the asked member up: {bool(loaded)}")
    finally:
        e.close()


def rp39():
    """LK-I2: a loaded member serving sessions never gives its room: the ask waits, said once"""
    e, c, ok0 = two_held(member="sessions:300")
    try:
        wait_for(lambda: len(block_ids(e)) == 2, 15)
        n0 = len(mstops(e))
        advise(e, fake_id(e, 12, 24))
        said = wait_for(lambda: "no member can give way; the ask waits" in e.log(), 15)
        time.sleep(1.0)
        kept = len(mstops(e)) == n0 and e.log().count("no member can give way") == 1
        c.close()
        report("RP39", ok0 and bool(said) and kept, f"set up: {ok0}; said: {bool(said)}; no member stopped, said once: {kept}")
    finally:
        e.close()


def rp40():
    """LK-I1: with the switch off, an ask that says load_on_ask 1 loads nothing and disk.txt is empty"""
    e, c, ok0 = two_held()
    try:
        wait_for(lambda: len(block_ids(e)) == 2, 15)
        c.call("offer.set", {"load_on_ask": False})
        n0 = len(mstops(e))
        advise(e, fake_id(e, 12, 24))
        time.sleep(2.0)
        nothing = len(mstops(e)) == n0 and "asked by another computer" not in e.log() and disk_txt(e) == ""
        c.close()
        report("RP40", ok0 and nothing, f"set up: {ok0}; nothing loaded, nothing stopped, disk.txt empty: {nothing}")
    finally:
        e.close()


def rp41():
    """LK-E5: block-id refused (an older mt-block, or a file it cannot read): no identity, the run never listed, said"""
    e, c, ok0 = two_held(member="nobid")
    try:
        said = wait_for(lambda: "not read by mt-block" in e.log(), 15)
        time.sleep(1.0)
        none = block_ids(e) == {} and (disk_txt(e) or "") == ""
        c.close()
        report("RP41", ok0 and bool(said) and none, f"set up: {ok0}; said: {bool(said)}; no identity, nothing listed: {none}")
    finally:
        e.close()


def rp42():
    """section 78 (D-K4, WD-I1): every child of the profile starts in {bin} (ggml looks for backends in the working folder
    too): mt-node and a member, each its own record of its working folder"""
    e, p = engine("normal", member="normal")
    try:
        c = e.chan()
        wait_for(lambda: node_state(c) == "up", 15)
        agree(c)
        up = wait_for(lambda: member_up(c), 30)
        nodes, ms = by_time(e, "node-"), mstarts(e)
        same = lambda d: bool(d) and os.path.normcase(os.path.realpath(d)) == os.path.normcase(os.path.realpath(PYBIN))
        node_cwd = nodes[-1].get("cwd") if nodes else None
        mem_cwd = ms[-1].get("cwd") if ms else None
        c.close()
        report("RP42", bool(up) and same(node_cwd) and same(mem_cwd), f"bin {PYBIN}; mt-node's folder {node_cwd}; the member's {mem_cwd}")
    finally:
        e.close()


def rp43():
    """section 81.1 (P69): a member named MT_BLOCK_LOCAL_CARDS {local_cards} and MT_BLOCK_WIT_DIR {data}/D/wit gets
    <data>/D/local and <data>/D/wit, both folders made before it starts"""
    def edit(p):
        env = [c for c in p["children"] if c["role"] == "member"][0]["env"]
        env["MT_BLOCK_LOCAL_CARDS"] = {"value": "{local_cards}"}
        env["MT_BLOCK_WIT_DIR"] = {"value": "{data}/D/wit"}
    e, p = engine("normal", edit=edit, member="normal")
    try:
        c = e.chan()
        wait_for(lambda: node_state(c) == "up", 15)
        agree(c)
        up = wait_for(lambda: member_up(c), 30)
        ms = mstarts(e)
        env = {norm(k): v for k, v in (ms[-1]["env"] if ms else {}).items()}
        same = lambda a, b: bool(a) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))
        lc, wd = env.get(norm("MT_BLOCK_LOCAL_CARDS"), ""), env.get(norm("MT_BLOCK_WIT_DIR"), "")
        want_lc, want_wd = os.path.join(e.data, "D", "local"), os.path.join(e.data, "D", "wit")
        ok = bool(up) and same(lc, want_lc) and same(wd, want_wd) and os.path.isdir(want_lc) and os.path.isdir(want_wd)
        c.close()
        report("RP43", ok, f"up: {bool(up)}; MT_BLOCK_LOCAL_CARDS ends {lc[-8:]!r}, MT_BLOCK_WIT_DIR ends {wd[-6:]!r}; folders {os.path.isdir(want_lc)}, {os.path.isdir(want_wd)}")
    finally:
        e.close()


def rp44():
    """section 84.3 (P73): the node saying its meter `full` puts `meter` in the offer's stop_why; `near` does not"""
    out = []
    for mode, full in (("meterfull", True), ("meternear", False)):
        e, _ = engine(mode)
        try:
            c = e.chan()
            agree(c)
            seen = wait_for(lambda: ((c.call("state.get")["r"]["net"].get("meter") or {}).get("state") == mode[5:]), 15)
            if full:
                there = bool(wait_for(lambda: "meter" in (offer(e).get("stop_why") or []), 5))
            else:
                time.sleep(1.5)   # three looks of the offer
                there = "meter" in (offer(e).get("stop_why") or ["no stop_why"])
            out.append((mode[5:], bool(seen) and there == full and isinstance(offer(e).get("stop_why"), list), offer(e).get("stop_why")))
            c.close()
        finally:
            e.close()
    report("RP44", all(x[1] for x in out), "; ".join(f"the meter {n}: {'ok' if ok else 'NOT'} (stop_why {w})" for n, ok, w in out))


TESTS = {"RP1": rp1, "RP2": rp2, "RP3": rp3, "RP4": rp4, "RP5": rp5, "RP6": rp6, "RP7": rp7, "RP8": rp8, "RP9": rp9,
         "RP11": rp11, "RP12": rp12, "RP13": rp13, "RP14": rp14, "RP15": rp15, "RP16": rp16, "RP17": rp17, "RP18": rp18,
         "RP19": rp19, "RP20": rp20, "RP21": rp21, "RP22": rp22, "RP23": rp23, "RP25": rp25, "RP26": rp26, "RP27": rp27,
         "RP28": rp28, "RP29": rp29, "RP30": rp30, "RP31": rp31, "RP32": rp32, "RP33": rp33, "RP34": rp34, "RP35": rp35, "RP36": rp36, "RP37": rp37, "RP38": rp38, "RP39": rp39, "RP40": rp40, "RP41": rp41, "RP42": rp42, "RP43": rp43, "RP44": rp44}
if WIN:
    TESTS["RP24"] = rp24   # the sharing modes are Windows'; a Linux rename never waits for a reader

# ---- section 157 (round P148). Written, not run; it needs dn-engine-p148.exe (DN_ENGINE)
def rp45():
    """157: a member's start carries MT_BLOCK_KEY_AGES with its node's own ages file; nothing of earning or of A9 in a
    member's environment or in the node's options"""
    e, p = engine("normal", member="normal")
    try:
        c = e.chan()
        wait_for(lambda: node_state(c) == "up", 15)
        agree(c)
        up = wait_for(lambda: member_up(c), 30)
        ms = mstarts(e)
        m = ms[-1] if ms else {"env": {}}
        env = {norm(k): v for k, v in m["env"].items()}
        ages = env.get(norm("MT_BLOCK_KEY_AGES"), "")
        want = os.path.join(e.data, "D", "ages")
        ages_ok = bool(ages) and os.path.normcase(os.path.normpath(ages)) == os.path.normcase(os.path.normpath(want))
        none = sorted(k for k in env if k.upper().startswith(("MT_BLOCK_ECONOMY", "MT_BLOCK_NEWCOMERS", "MT_BLOCK_PROVEN_FILE")))
        nodes = by_time(e, "node-")
        argv = nodes[-1]["argv"] if nodes else []
        pay = [a for a in argv if str(a).startswith("--pay-")]
        c.close()
        report("RP45", bool(up) and ages_ok and not none and not pay,
               f"up {bool(up)}; MT_BLOCK_KEY_AGES is the node's own ages file in the data folder {ages_ok}; names of earning, of A9 or of the head in a member's start: {none or 'none'}; "
               f"the node's options of earning: {pay or 'none'} (157, 153.3)")
    finally:
        e.close()


TESTS.update({"RP45": rp45})


if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
