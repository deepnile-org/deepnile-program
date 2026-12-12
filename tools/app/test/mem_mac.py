# Round E22-M2 (12 Dec 2026; open item E.22 (c), the Mac's half of E22-M1): the program's own memory on this Mac, read
# and nothing changed. Run by mac-prog.sh's word "mem" with the last "build" (out/frame/DeepNile, out/engine/dn-engine).
# The frame started as the shell suite starts it (--data a fresh folder, --ui, --engine, --page shell/index.html, --test,
# --test-scheme light; HOME the run's own, DN_TEST_KEYS=file), read at 20, 60 and 180 s, then SIGTERM (its clean end);
# what is left 15 s later is written down, then the engine asked to quit on its channel and anything still left ended.
# Then the engine alone (--data, --test) read at the same times. RUNS times each, a fresh data folder each.
# What is read, for each process (libproc's proc_pid_rusage, the call Activity Monitor's Memory column rests on; it
# needs no task port, so WebKit's own processes are read too): the resident size and the physical footprint (the
# private, dirty memory the system charges to the process), and the footprint's lifetime peak.
# Which processes are the frame's: the frame and the engine by their command lines (the run's data folder in them);
# WebKit's processes (com.apple.WebKit.*: launchd starts them for the frame, so they are not its children) are those that
# were not running before the frame started. A lab shortcut, named: a WebKit process another program starts in the
# same minutes would be counted; each run says how many it counted and whether they ended with the frame.
#   python3 mem_mac.py OUTDIR [RUNS]
import ctypes
import json
import os
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FRAME = os.environ.get("DN_SHELL") or os.path.join(ROOT, "out", "frame", "DeepNile")
ENGINE = os.environ.get("DN_ENGINE") or os.path.join(ROOT, "out", "engine", "dn-engine")
UI = os.path.join(ROOT, "tools", "app", "ui")
FRAME_REAL, ENGINE_REAL = os.path.realpath(FRAME), os.path.realpath(ENGINE)
OUT = os.path.abspath(sys.argv[1])
RUNS = int(sys.argv[2]) if len(sys.argv) > 2 else 3
AT = (20, 60, 180)
MB = 1024.0 * 1024.0
sys.path.insert(0, os.path.join(ROOT, "tools", "engine", "test"))
from engtest import Chan  # noqa: E402

LP = ctypes.CDLL("/usr/lib/libproc.dylib")
LP.proc_pid_rusage.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
LP.proc_pid_rusage.restype = ctypes.c_int


def usage(pid):
    """(resident, footprint, lifetime peak footprint) in MB from rusage_info_v4 (sys/resource.h: 16 bytes of uuid, then
    uint64 fields; ri_resident_size at 64, ri_phys_footprint at 72, ri_lifetime_max_phys_footprint at 240), or None.
    E22-M2's second run: its first run read 72 and 80 (one field late: the footprint as the resident size, the start
    time as the footprint)"""
    buf = ctypes.create_string_buffer(512)
    if LP.proc_pid_rusage(pid, 4, buf) != 0:
        return None
    q = lambda off: int.from_bytes(buf.raw[off:off + 8], "little")
    rss, fp, peak = q(64), q(72), q(240)
    return round(rss / MB, 1), round(fp / MB, 1), (round(peak / MB, 1) if peak >= fp else None)


def ps():
    """every process: pid -> (ppid, command line)"""
    r = subprocess.run(["ps", "-axww", "-o", "pid=,ppid=,command="], capture_output=True, text=True)
    out = {}
    for line in r.stdout.splitlines():
        f = line.strip().split(None, 2)
        if len(f) == 3 and f[0].isdigit():
            out[int(f[0])] = (int(f[1]), f[2])
    return out


def webkit(procs):
    return {p for p, (_, c) in procs.items() if "com.apple.WebKit." in c}


def kind(cmd):
    if "com.apple.WebKit.WebContent" in cmd: return "webkit-content"
    if "com.apple.WebKit.Networking" in cmd: return "webkit-networking"
    if "com.apple.WebKit.GPU" in cmd: return "webkit-gpu"
    if "com.apple.WebKit." in cmd: return "webkit-other"
    if cmd.startswith(FRAME) or cmd.startswith(FRAME_REAL): return "frame"
    if cmd.startswith(ENGINE) or cmd.startswith(ENGINE_REAL): return "engine"
    return "other"


def ours(data, before):
    procs = ps()
    # the frame gives the engine its data folder's real path (dn_shell.mm's realpath): out/ is under the package's
    # "current" link, so both spellings are looked for (E22-M2's first run found no engine for that)
    mine = {p for p, (_, c) in procs.items() if (data + " ") in (c + " ") or (os.path.realpath(data) + " ") in (c + " ")}
    mine |= webkit(procs) - before
    return {p: procs[p][1] for p in mine if p != os.getpid()}


def read(data, before):
    rows = []
    for pid, cmd in sorted(ours(data, before).items()):
        u = usage(pid)
        rows.append({"pid": pid, "kind": kind(cmd), "rss_mb": u[0] if u else None, "footprint_mb": u[1] if u else None,
                     "peak_footprint_mb": u[2] if u else None})
    tot = {}
    for r in rows:
        keys = ["all", r["kind"]] + (["webkit"] if r["kind"].startswith("webkit") else [])
        for k in keys:
            t = tot.setdefault(k, {"n": 0, "rss_mb": 0.0, "footprint_mb": 0.0, "peak_footprint_mb": 0.0})
            t["n"] += 1
            for f in ("rss_mb", "footprint_mb", "peak_footprint_mb"):
                t[f] = round(t[f] + (r[f] or 0.0), 1)
    return {"procs": rows, "by_kind": tot}


def quit_engine(data):
    try:
        c = Chan(open(os.path.join(data, "run", "channel"), encoding="utf-8").read().strip())
        c.hello(open(os.path.join(data, "run", "token"), encoding="utf-8").read().strip())
        c.call("engine.quit")
        c.close()
        return True
    except Exception:
        return False


def one(what, args, data, log):
    before = webkit(ps())
    p = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    t0 = time.time(); reads = {}
    for at in AT:
        while time.time() - t0 < at and p.poll() is None:
            time.sleep(0.5)
        reads[str(at)] = read(data, before)
        bk = reads[str(at)]["by_kind"]
        each = "; ".join("%s %d: %s/%s" % (k, v["n"], v["footprint_mb"], v["rss_mb"]) for k, v in sorted(bk.items()) if k != "all")
        a = bk.get("all", {})
        print(f"  {what} at {at} s: {a.get('n', 0)} processes, footprint {a.get('footprint_mb')} MB, resident {a.get('rss_mb')} MB"
              f" (footprint/resident: {each})", flush=True)
    at_close = sorted(ours(data, before).values(), key=kind)
    res = {"what": what, "reads": reads, "alive_at_end": p.poll() is None,
           "kinds_at_close": [kind(c) for c in at_close]}
    p.send_signal(signal.SIGTERM)
    try:
        p.wait(10); res["exit"] = p.returncode
    except subprocess.TimeoutExpired:
        res["exit"] = "still running 10 s after SIGTERM"
    time.sleep(15)
    left = ours(data, before)
    res["left_15s_after_term"] = sorted(kind(c) for c in left.values())
    if left:
        res["engine_quit_asked"] = quit_engine(data)
        time.sleep(3)
        for pid in ours(data, before):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        time.sleep(1)
    res["left_at_end"] = sorted(kind(c) for c in ours(data, before).values())
    d = os.path.join(data, "logs"); lines = []
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if fn.startswith("shell-"):
            with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as f:
                lines += [ln.rstrip() for ln in f if "ngine" in ln or "CLOSED" in ln]
    res["frame_engine_lines"] = lines[:12]
    for ln in lines[:12]:
        print("    the frame's log: " + ln[:300], flush=True)
    return res


def first_line(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.readline().strip()[:120]
    except OSError:
        return ""


def main():
    os.makedirs(OUT, exist_ok=True)
    home = os.path.join(OUT, "home")
    os.makedirs(os.path.join(home, "Library", "LaunchAgents"), exist_ok=True)
    os.makedirs(os.path.join(home, "Library", "Application Support"), exist_ok=True)
    os.environ["HOME"] = home
    os.environ["DN_TEST_KEYS"] = "file"
    hw = subprocess.run(["sysctl", "-n", "hw.memsize", "hw.model", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.split("\n")
    res = {"round": "E22-M2", "frame": os.path.basename(FRAME), "engine": os.path.basename(ENGINE),
           "engine_selftest_first_line": first_line(os.path.join(os.path.dirname(ENGINE), "selftest.txt")),
           "macos": subprocess.run(["sw_vers", "-productVersion"], capture_output=True, text=True).stdout.strip(),
           "memory_mb": int(hw[0]) // (1024 * 1024) if hw and hw[0].isdigit() else None,
           "model": hw[1] if len(hw) > 1 else "", "cpu": hw[2] if len(hw) > 2 else "", "at_s": list(AT), "runs": []}
    log = open(os.path.join(OUT, "programs.txt"), "a", encoding="utf-8")
    for i in range(1, RUNS + 1):
        for what in ("frame", "engine"):
            data = os.path.join(OUT, f"data-{what}-{i}")
            shutil.rmtree(data, ignore_errors=True); os.makedirs(data)
            if what == "frame":
                args = [FRAME, "--data", data, "--ui", UI, "--engine", ENGINE, "--page", "shell/index.html", "--test",
                        "--test-scheme", "light"]
            else:
                args = [ENGINE, "--data", data, "--test"]
            log.write(f"\n== {time.strftime('%H:%M:%S')} {what} run {i}\n"); log.flush()
            print(f"{time.strftime('%H:%M:%S')} {what} run {i}", flush=True)
            r = one(f"{what} run {i}", args, data, log)
            res["runs"].append(r)
            print(f"  exit {r['exit']}; left 15 s after SIGTERM: {r['left_15s_after_term'] or 'nothing'}; "
                  f"at the end: {r['left_at_end'] or 'nothing'}", flush=True)
            with open(os.path.join(OUT, "mem-mac.json"), "w", encoding="utf-8") as f:
                json.dump(res, f, indent=1)
            time.sleep(3)
    log.close()
    shutil.rmtree(home, ignore_errors=True)
    print("the engine: %s; macOS %s, %s MB, %s" % (res["engine_selftest_first_line"], res["macos"], res["memory_mb"], res["cpu"] or res["model"]), flush=True)
    print("done: %d runs" % len(res["runs"]), flush=True)


if __name__ == "__main__":
    main()
