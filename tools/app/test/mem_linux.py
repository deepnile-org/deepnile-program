# Round E22-M3 (12 Dec 2026; open item E.22 (c), Linux's half of E22-M1 and E22-M2): the program's own memory on Linux,
# read and nothing changed. Run by run_shell_linux.sh with DN_SUITE=mem, inside its room (its own Xvfb, window manager,
# XDG folders, no session bus): the frame (DN_SHELL) started as the frame suite starts it (--data a fresh folder, --ui,
# --engine, --page shell/index.html, --test, --test-scheme light), read at 20, 60 and 180 s, then SIGTERM (its clean
# end); what is left of its tree 15 s later written down, then ended. Then the engine alone (--data, --test; no display,
# no bus, file keys) read at the same times. RUNS times each, a fresh data folder each.
# Each process of the tree (the frame's children by /proc's PPid, WebKitGTK's sandbox included) read from /proc: VmRSS
# (resident), RssAnon (its private anonymous part), Pss and the private pages (smaps_rollup), and VmHWM (the resident
# peak). A frame opened alone starts no engine (F01's "Start it"), as on Windows and the Mac, so the engine is read alone.
#   python3 mem_linux.py OUTDIR [RUNS]     (DN_MEM_COPY=PATH: the JSON copied there too)
import json
import os
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SHELL = os.environ.get("DN_SHELL") or ""
ENGINE = os.environ.get("DN_ENGINE") or ""
UI = os.path.join(ROOT, "tools", "app", "ui")
OUT = os.path.abspath(sys.argv[1])
RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 3
AT = (20, 60, 180)
XDISPLAY = os.environ.get("DN_X_DISPLAY", "")
NO_BUS = os.environ.get("DN_NO_BUS", "unix:path=/nonexistent/dn-no-session-bus")
NO_SYSTEM_BUS = os.environ.get("DN_NO_SYSTEM_BUS", "unix:path=/nonexistent/dn-no-system-bus")
XDG = os.environ.get("DN_XDG", "")
for k in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
    os.environ.pop(k, None)


def frame_env():   # (test_shell_linux.py's frame_env, the run's own display and no bus)
    e = dict(os.environ, DISPLAY=XDISPLAY, DBUS_SESSION_BUS_ADDRESS=NO_BUS, DBUS_SYSTEM_BUS_ADDRESS=NO_SYSTEM_BUS, GDK_BACKEND="x11")
    if XDG:
        e.update(XDG_CONFIG_HOME=XDG + "/config", XDG_DATA_HOME=XDG + "/data", XDG_CACHE_HOME=XDG + "/cache", XDG_STATE_HOME=XDG + "/state")
    return e


def engine_env():
    e = dict(os.environ, DN_TEST_KEYS="file")
    for k in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
        e.pop(k, None)
    return e


def kb_fields(path, names):
    out = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for ln in f:
                k, _, v = ln.partition(":")
                if k in names:
                    out[k] = int(v.split()[0])
    except OSError:
        pass
    return out


def comm(pid):
    try:
        with open("/proc/%d/comm" % pid) as f:
            return f.read().strip()
    except OSError:
        return ""


def tree(root):
    """root and every process below it (by PPid), as pids"""
    kids = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            st = kb_fields("/proc/%s/status" % d, ("PPid",))
            if "PPid" in st:
                kids.setdefault(st["PPid"], []).append(int(d))
    out, todo = [], [root]
    while todo:
        p = todo.pop()
        if os.path.exists("/proc/%d" % p):
            out.append(p); todo.extend(kids.get(p, []))
    return out


def kind(name):
    n = name.lower()
    if n.startswith("dn-shell"): return "frame"
    if n.startswith("dn-engine"): return "engine"
    if n.startswith("webkitwebproce") or n.startswith("webkitwebprocess"): return "webkit-content"
    if n.startswith("webkitnetworkpr"): return "webkit-networking"
    if n.startswith("webkitgpuproces"): return "webkit-gpu"
    if n.startswith("webkit"): return "webkit-other"
    if n in ("bwrap", "xdg-dbus-proxy"): return "sandbox"
    return "other:" + n


MB = 1024.0


def read(root):
    rows = []
    for pid in tree(root):
        st = kb_fields("/proc/%d/status" % pid, ("VmRSS", "RssAnon", "VmHWM"))
        sm = kb_fields("/proc/%d/smaps_rollup" % pid, ("Pss", "Private_Clean", "Private_Dirty"))
        rows.append({"pid": pid, "name": comm(pid), "kind": kind(comm(pid)),
                     "rss_mb": round(st.get("VmRSS", 0) / MB, 1), "anon_mb": round(st.get("RssAnon", 0) / MB, 1),
                     "peak_rss_mb": round(st.get("VmHWM", 0) / MB, 1), "pss_mb": round(sm.get("Pss", 0) / MB, 1),
                     "private_mb": round((sm.get("Private_Clean", 0) + sm.get("Private_Dirty", 0)) / MB, 1)})
    tot = {}
    for r in rows:
        k = r["kind"] if not r["kind"].startswith("other:") else "other"
        for key in ["all", k] + (["webkit"] if k.startswith("webkit") else []):
            t = tot.setdefault(key, {"n": 0, "rss_mb": 0.0, "pss_mb": 0.0, "private_mb": 0.0, "anon_mb": 0.0})
            t["n"] += 1
            for f in ("rss_mb", "pss_mb", "private_mb", "anon_mb"):
                t[f] = round(t[f] + r[f], 1)
    return {"procs": rows, "by_kind": tot}


def one(what, args, env, log):
    p = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, env=env)
    t0 = time.time(); reads = {}; seen = set()
    for at in AT:
        while time.time() - t0 < at and p.poll() is None:
            time.sleep(0.5)
        reads[str(at)] = read(p.pid)
        seen |= {r["pid"] for r in reads[str(at)]["procs"]}
        bk = reads[str(at)]["by_kind"]
        each = "; ".join("%s %d: %s/%s/%s" % (k, v["n"], v["private_mb"], v["pss_mb"], v["rss_mb"]) for k, v in sorted(bk.items()) if k != "all")
        a = bk.get("all", {})
        print("  %s at %d s: %s processes, private %s MB, Pss %s MB, resident %s MB (private/Pss/resident: %s)"
              % (what, at, a.get("n", 0), a.get("private_mb"), a.get("pss_mb"), a.get("rss_mb"), each), flush=True)
    res = {"what": what, "reads": reads, "alive_at_end": p.poll() is None}
    p.send_signal(signal.SIGTERM)
    try:
        p.wait(10); res["exit"] = p.returncode
    except subprocess.TimeoutExpired:
        res["exit"] = "still running 10 s after SIGTERM"
    time.sleep(15)
    left = [q for q in seen if os.path.exists("/proc/%d" % q) and comm(q)]
    res["left_15s_after_term"] = sorted(kind(comm(q)) for q in left)
    for q in left:
        try:
            os.kill(q, signal.SIGKILL)
        except OSError:
            pass
    return res


def main():
    os.makedirs(OUT, exist_ok=True)
    if not (os.access(SHELL, os.X_OK) and os.access(ENGINE, os.X_OK)):
        print("no frame (DN_SHELL) or no engine (DN_ENGINE)"); sys.exit(2)
    sv = subprocess.run([ENGINE, "--selftest"], capture_output=True, text=True, timeout=120).stdout.splitlines()
    mem = kb_fields("/proc/meminfo", ("MemTotal",)).get("MemTotal", 0)
    res = {"round": "E22-M3", "engine_selftest_first_line": sv[0][:120] if sv else "", "memory_mb": mem // 1024,
           "kernel": os.uname().release, "at_s": list(AT), "runs": []}
    log = open(os.path.join(OUT, "programs.txt"), "a", encoding="utf-8")
    for i in range(1, RUNS + 1):
        for what in ("frame", "engine"):
            data = os.path.join(OUT, "data-%s-%d" % (what, i))
            shutil.rmtree(data, ignore_errors=True); os.makedirs(data)
            if what == "frame":
                args, env = [SHELL, "--data", data, "--ui", UI, "--engine", ENGINE, "--page", "shell/index.html", "--test", "--test-scheme", "light"], frame_env()
            else:
                args, env = [ENGINE, "--data", data, "--test"], engine_env()
            log.write("\n== %s %s run %d\n" % (time.strftime("%H:%M:%S"), what, i)); log.flush()
            print("%s %s run %d" % (time.strftime("%H:%M:%S"), what, i), flush=True)
            r = one("%s run %d" % (what, i), args, env, log)
            res["runs"].append(r)
            print("  exit %s; left 15 s after SIGTERM: %s" % (r["exit"], r["left_15s_after_term"] or "nothing"), flush=True)
            for path in [os.path.join(OUT, "mem-linux.json")] + ([os.environ["DN_MEM_COPY"]] if os.environ.get("DN_MEM_COPY") else []):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(res, f, indent=1)
            time.sleep(3)
    log.close()
    print("the engine: %s; %s MB, kernel %s" % (res["engine_selftest_first_line"], res["memory_mb"], res["kernel"]), flush=True)
    print("done: %d runs" % len(res["runs"]), flush=True)


if __name__ == "__main__":
    main()
