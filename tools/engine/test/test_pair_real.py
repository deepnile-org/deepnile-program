#!/usr/bin/env python3
"""P84 end to end against the real mt-node (docs/program-spec.md 94; tests owed row 322): two engines on this computer,
each with the release profile's node alone (the binary named in BIN's folder), the network's far ends turned off for
the test (`--stun none`, `--dht-boot off`, no second STUN), so the two nodes meet only by the PAKE's own query on this
computer's network (link-pake-spec 12.1 (a)). One is the owner's home (id.owner.new), the other a new computer.

    python tools/engine/test/test_pair_real.py [--node tools/mt-link/out/mt-node-v98k.exe] [--keep FOLDER] [DR1]

DR2 (round P86, program-spec 96): a second home, made by mistake, with two conversations and a project, joins the first
by "Join my other computers instead": its node started again without --owner-key, then the same flow; done with
`moved` 3; it is `joined`, its conversations and project open with the same records, the history key the first
home's; the first home's D/owner/devices holds it; no secret in the logs.

DR1: the home's code typed on the new computer; confirm on the home names it; Add; done on both. Then:
- the new computer is `joined` (recovery `none`), its first run's step `measure`, conv.list answers;
- its history.key holds the home's 32 bytes (both read in their protected form);
- the home's D/owner/devices holds the new computer's device key; the new computer's .owner checks (the engine's word);
- no log of either engine or node holds the code, the history key, either device seed or the sealed bytes.
Each computer's logs are kept in FOLDER (this computer's own name replaced by <pc>, the temporary folder's path by
<temp>, before they are written there).
"""
import argparse
import glob
import json
import os
import re
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import ROOT, SYS, WIN, Engine, report, run, wait_for  # noqa: E402
from histseal_ref import ed_pub, seed_of  # noqa: E402
from test_profile import agree, node_state  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--node", default=os.path.join(ROOT, "tools", "mt-link", "out", "mt-node-v98k" + (".exe" if WIN else "")))   # the release profile's since round 865 (DR1, DR2 first ran on v9.8j)
ap.add_argument("--keep", default="")
ap.add_argument("cases", nargs="*")
A, _ = ap.parse_known_args()
NODE = os.path.abspath(A.node)
REAL = os.path.join(ROOT, "tools", "release", "profile.json")


def profile(e):
    """the release profile's node alone, its binary the real one, the network's far ends off"""
    p = json.load(open(REAL, encoding="utf-8"))
    node = next(c for c in p["children"] if c["role"] == "node")
    node["binary"][SYS] = os.path.basename(NODE)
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


def engine():
    e = Engine(scale=1.0)
    e.extra = ["--profile", profile(e), "--bin", os.path.dirname(NODE)]
    e.start()
    return e


def pev(c):
    return [m["d"] for m in c.events if m.get("ev") == "device.pair"]


def until(c, pred, timeout):
    return bool(wait_for(lambda: pred(pev(c)) or c.wait_event(lambda x: False, 0.1), timeout))


def has(state):
    return lambda ev: any(x.get("state") == state for x in ev)


def keyfile(e, name):
    return os.path.join(e.data, "keys", name)


def all_logs(e):
    out = ""
    d = os.path.join(e.data, "logs")
    for fn in sorted(glob.glob(os.path.join(d, "**", "*"), recursive=True)):
        if os.path.isfile(fn):
            with open(fn, encoding="utf-8", errors="replace") as f:
                out += f.read()
    return out


def keep(e, tag, pc_name):
    """the computer's logs into --keep/<tag>, this computer's own name masked"""
    if not A.keep:
        return
    d = os.path.join(e.data, "logs")
    for fn in glob.glob(os.path.join(d, "**", "*"), recursive=True):
        if not os.path.isfile(fn):
            continue
        rel = os.path.relpath(fn, d)
        to = os.path.join(A.keep, tag, rel)
        os.makedirs(os.path.dirname(to), exist_ok=True)
        text = open(fn, encoding="utf-8", errors="replace").read()
        if pc_name:
            text = text.replace(pc_name, "<pc>")
        for tmp in {tempfile.gettempdir(), os.path.realpath(tempfile.gettempdir())}:
            text = text.replace(tmp, "<temp>").replace(tmp.replace("\\", "/"), "<temp>")
        with open(to, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def dr1():
    h = n = None
    try:
        h = engine()
        ch = h.chan()
        agree(ch)
        assert ch.call("id.owner.new").get("ok")
        n = engine()
        cn = n.chan()
        agree(cn)
        up_h = wait_for(lambda: node_state(ch) == "up", 60)
        up_n = wait_for(lambda: node_state(cn) == "up", 60)
        r = ch.call("device.pair.new")
        code = (r.get("r") or {}).get("code", "")
        en = cn.call("device.pair.enter", {"code": code})
        own = en.get("r") or {}
        conf = until(ch, lambda ev: any(x.get("state") == "confirm" and x.get("name") for x in ev), 60)
        cf = next((x for x in pev(ch) if x.get("state") == "confirm"), {})
        a = ch.call("device.pair.approve", {"yes": True})
        done_h = until(ch, has("done"), 60)
        done_n = until(cn, lambda ev: has("done")(ev) or has("failed")(ev), 60)
        ev_h = [x["state"] + ("/" + x["why"] if x.get("why") else "") for x in pev(ch)]
        ev_n = [x["state"] + ("/" + x["why"] if x.get("why") else "") for x in pev(cn)]
        idn = (cn.call("id.get").get("r") or {}).get("owner") or {}
        step = ((cn.call("state.get").get("r") or {}).get("first_run") or {}).get("step")
        cl = cn.call("conv.list")
        hk_h, hk_n = seed_of(keyfile(h, "history.key")), seed_of(keyfile(n, "history.key"))
        n_seed = seed_of(keyfile(n, "device.key"))
        h_seed = seed_of(keyfile(h, "device.key"))
        devs = open(os.path.join(h.data, "D", "owner", "devices"), encoding="ascii", errors="replace").read() if os.path.exists(os.path.join(h.data, "D", "owner", "devices")) else ""
        n_in_devs = bool(n_seed) and ed_pub(n_seed).hex() in devs
        logs = all_logs(h) + all_logs(n)
        leaked = [w for w, v in (("code", code), ("history key", hk_h.hex() if hk_h else ""), ("N's seed", n_seed.hex() if n_seed else ""),
                                 ("H's seed", h_seed.hex() if h_seed else "")) if v and v in logs]
        sealed = re.search(r"444e484b31[0-9a-f]{160}", logs) is not None   # "DNHK1" as hex, then the rest of a seal
        same_hk = hk_h is not None and hk_h == hk_n
        ok = (bool(up_h) and bool(up_n) and len(code) == 9 and en.get("ok") and conf and cf.get("name") == own.get("name", cf.get("name"))
              and a.get("ok") and done_h and done_n and "done" in ev_n and idn.get("state") == "joined" and idn.get("recovery") == "none"
              and step == "measure" and cl.get("ok") and same_hk and n_in_devs and not leaked and not sealed)
        pc = own.get("name") or cf.get("name") or ""
        report("DR1", ok, f"nodes up {bool(up_h)} {bool(up_n)}; the code drawn {len(code) == 9}; enter {en.get('ok')} (its own name given {bool(own.get('name'))}); "
               f"confirm on the home {conf}, naming the new computer {cf.get('name') == own.get('name', cf.get('name'))} ({cf.get('system')}); approve {a.get('ok')}; "
               f"the home's states {ev_h}; the new one's {ev_n}; the new one {idn.get('state')} (recovery {idn.get('recovery')}), first run's step {step}, "
               f"conv.list {cl.get('ok')}; the history key the same on both {same_hk}; the new device in the home's owner/devices {n_in_devs}; "
               f"in the logs: {leaked or 'no secret'}, a seal's bytes {sealed}")
        keep(h, "home", pc)
        keep(n, "new", pc)
        ch.close()
        cn.close()
    finally:
        for e in (h, n):
            if e:
                e.close()


def snapshot(c, convs):
    out = {}
    for v in convs:
        g = c.call("conv.get", {"conv": v})
        out[v] = [(r.get("t"), r.get("id"), r.get("parent"), r.get("time")) for r in (g.get("r") or {}).get("records", [])] if g.get("ok") else None
    pl = c.call("project.list")
    out["projects"] = sorted(x.get("name") for x in (pl.get("r") or {}).get("projects", [])) if pl.get("ok") else None
    return out


def dr2():
    h = n = None
    try:
        h = engine()
        ch = h.chan()
        agree(ch)
        assert ch.call("id.owner.new").get("ok")
        n = engine()
        cn = n.chan()
        agree(cn)
        assert cn.call("id.owner.new").get("ok")   # "Yes, it's my first", by mistake
        up_h = wait_for(lambda: node_state(ch) == "up", 60)
        up_n = wait_for(lambda: node_state(cn) == "up", 60)
        a = cn.call("conv.new", {"model": "35B", "reach": "mine", "title": "First by mistake"})["r"]["conv"]
        b = cn.call("conv.new", {"model": "35B", "reach": "mine", "title": "Second"})["r"]["conv"]
        cn.call("conv.rename", {"conv": b, "title": "Second, renamed"})
        cn.call("project.new", {"name": "Lantern", "instructions": "One line."})
        before = snapshot(cn, [a, b])
        inst = (cn.call("id.get").get("r") or {}).get("instead")
        r = ch.call("device.pair.new")
        code = (r.get("r") or {}).get("code", "")
        en = cn.call("device.pair.enter", {"code": code, "instead": True})
        conf = until(ch, lambda ev: any(x.get("state") == "confirm" and x.get("name") for x in ev), 90)
        ap = ch.call("device.pair.approve", {"yes": True})
        done_h = until(ch, has("done"), 60)
        done_n = until(cn, lambda ev: has("done")(ev) or has("failed")(ev), 90)
        ev_n = [x["state"] + ("/" + x["why"] if x.get("why") else "") for x in pev(cn)]
        dn = next((x for x in pev(cn) if x.get("state") == "done"), {})
        idr = cn.call("id.get").get("r") or {}
        after = snapshot(cn, [a, b])
        hk_h, hk_n = seed_of(keyfile(h, "history.key")), seed_of(keyfile(n, "history.key"))
        n_seed, h_seed = seed_of(keyfile(n, "device.key")), seed_of(keyfile(h, "device.key"))
        dv = os.path.join(h.data, "D", "owner", "devices")
        devs = open(dv, encoding="ascii", errors="replace").read() if os.path.exists(dv) else ""
        n_in = bool(n_seed) and ed_pub(n_seed).hex() in devs
        left = [x for x in ("owner.key", "owner.key.ownrec", "left") if os.path.exists(os.path.join(n.data, "keys", x))]
        logs = all_logs(h) + all_logs(n)
        leaked = [w for w, v in (("code", code), ("history key", hk_h.hex() if hk_h else ""), ("N's seed", n_seed.hex() if n_seed else ""),
                                 ("H's seed", h_seed.hex() if h_seed else "")) if v and v in logs]
        sealed = re.search(r"444e484b31[0-9a-f]{160}", logs) is not None
        own = idr.get("owner") or {}
        ok = (bool(up_h) and bool(up_n) and inst is True and en.get("ok") and conf and ap.get("ok") and done_h and done_n
              and ev_n and ev_n[0] == "leaving" and "done" in ev_n and dn.get("moved") == 3 and own.get("state") == "joined"
              and own.get("recovery") == "none" and idr.get("instead") is False and after == before and hk_h is not None and hk_h == hk_n
              and n_in and not left and not leaked and not sealed)
        report("DR2", ok, f"nodes up {bool(up_h)} {bool(up_n)}; instead offered {inst}; enter {en.get('ok')}; confirm on the first home {conf}; approve {ap.get('ok')}; "
               f"the second's states {ev_n}, moved {dn.get('moved')}; now {own.get('state')} (recovery {own.get('recovery')}), instead {idr.get('instead')}; "
               f"the records the same {after == before}; the history key the first home's {hk_h is not None and hk_h == hk_n}; in its owner/devices {n_in}; "
               f"left behind {left or 'nothing'}; in the logs: {leaked or 'no secret'}, a seal's bytes {sealed}")
        pc = (en.get("r") or {}).get("name") or ""
        keep(h, "dr2-home", pc)
        keep(n, "dr2-joined", pc)
        ch.close()
        cn.close()
    finally:
        for e in (h, n):
            if e:
                e.close()


TESTS = {"DR1": dr1, "DR2": dr2}

if __name__ == "__main__":
    sys.exit(run(TESTS, [sys.argv[0]] + A.cases))
