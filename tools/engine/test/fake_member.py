#!/usr/bin/env python3
"""A fake mt-block member for the engine's profile tests (docs/program-spec.md 52, part 2): started from a test profile
as `fake_member.py MODE MARKDIR VERSION member PART FIRST PORT END` (the suite puts its own three words before the
profile's argv), it opens its door on 127.0.0.1:PORT and says block-layer-spec 8j's EV1 lines.
    normal    start, then the door, then ready (places 1); the break signal ends it (EV1 stop, exit 0)
    events    as normal, and after ready: two sessions joined (sessions 1, then 2)
    doorheld  at its first start only: its door held (8i's line on its error stream), exit 4; then as normal
    nofit     at its first start only: exit 3 (the share does not fit now); then as normal
    slow      as normal, its door and ready 1.5 s after its start (section 56: a turn waits for its members)
    never     its start said, then never its door nor ready (section 56: the members' wait ends at its time)
    holdfile  as normal, and its part file kept open for reading while it runs (program-spec 63: Windows then keeps it)
    measured:MB   as normal, with its PLACES line naming MB a place before its ready (section 66); it reads MT_BLOCK_OFFER
              every 0.1 s, takes its run's places_runs entry (else `places`) and says EV1 `places` when its offered changes
    sessions:MB   as measured, two sessions joined after its ready; when its offered falls below its sessions it says
              `lowering` and ends the sessions above it 1 s later (a fake's notice), each with `session` left
    stuck:MB      as sessions, its sessions never ending
    (any mode)  called with block-id FILE FIRST END (mt-block's one-shot, block-layer-spec 8k): one line BLOCKID, a hex made
              from the file's name and the layers, width 2048, exit 0; with the mode nobid: refused, exit 2 (program-spec 70)
It writes MARKDIR/member-<pid>.json: its argv, its environment and when it started (`at`, the wall clock; `mono`, the
system's monotonic clock, for gaps: a wall clock may step), and
MARKDIR/member-stop-<pid>.txt: "signal" and whether its part file was still there when it was asked to stop.
"""
import json
import os
import signal
import socket
import sys
import threading
import time

from procenv import given_env, mono   # P82d: the clock and the environment the Mac's Python does not give as they are

mode, mark, version = sys.argv[1], sys.argv[2], sys.argv[3]
mb = None   # section 66: measured:MB, sessions:MB, stuck:MB
if ":" in mode:
    mode, mb = mode.split(":", 1)
words = sys.argv[4:]   # member PART FIRST PORT END
pid = os.getpid()
if words and words[0] == "block-id":   # program-spec 70 (LK-E5): no mark, no door, no event
    if mode == "nobid":
        sys.stderr.write("BLOCKID: its tensor table cannot be read: refused (block-layer-spec 8k)\n")
        sys.exit(2)
    import hashlib
    f, F, E = words[1], int(words[2]), int(words[3])
    sys.stdout.write("BLOCKID " + hashlib.sha256(f"{os.path.basename(f)}:{F}:{E}".encode()).hexdigest()[:32] + f" {F} {E - 1} 2048\n")
    sys.exit(0)


def say(ev):
    sys.stdout.write("EV1 " + json.dumps(ev, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def stopped(*_):
    there = len(words) > 1 and os.path.exists(words[1])
    with open(os.path.join(mark, f"member-stop-{pid}.txt"), "w") as f:
        f.write("signal\nfile there: " + ("yes" if there else "no") + "\nmono: " + repr(mono()) + "\n")
    say({"ev": "stop", "why": "break"})
    os._exit(0)


with open(os.path.join(mark, f"member-{pid}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv, "words": words, "env": given_env(), "at": time.time(), "mono": mono(), "cwd": os.getcwd()}, f)   # program-spec 78 (WD-I1)
signal.signal(signal.SIGBREAK if sys.platform == "win32" else signal.SIGTERM, stopped)
say({"ev": "start", "version": version + " (a fake member)", "schema": 1, "role": "member"})
once = os.path.join(mark, "member-once")
if mode in ("doorheld", "nofit") and not os.path.exists(once):
    open(once, "w").close()
    if mode == "doorheld":
        sys.stderr.write(f"MEMBER: its door 127.0.0.1:{words[3]} cannot be had: another program is using it: exit 4 (block-layer-spec 8i)\n")
        sys.stderr.flush()
        sys.exit(4)
    sys.stderr.write("MEMBER: the share does not fit now: exit 3\n")
    sys.stderr.flush()
    sys.exit(3)

if mode == "holdfile" and len(words) > 1:   # program-spec 63 (MC-E2): as a real member reads its file
    held_file = open(words[1], "rb")
if mode == "never":
    while True:
        time.sleep(1)
if mode == "slow":
    time.sleep(1.5)
first, port, end = int(words[2]), int(words[3]), int(words[4])
srv = socket.socket()
if sys.platform != "win32":
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", port))
srv.listen(16)
if mb is not None:   # section 66 (block-layer-spec 8's line): "-" prints one with no MB figure
    if mb == "-":
        sys.stdout.write("PLACES 1: 2048 positions a place (a fake member: no context) (capacity-spec A1, block-layer-spec 8)\n")
    else:
        sys.stdout.write(f"PLACES 1: 2048 positions a place, {mb} MB a place (the context {mb} MB in all, its fixed part included; measured: process) (capacity-spec A1, block-layer-spec 8)\n")
    sys.stdout.flush()
sys.stdout.write("MEMBER ready: a line for people\n")
sys.stdout.flush()
say({"ev": "ready", "first": first, "last": end - 1, "places": 1, "public": True, "keep_warm": "off", "keep_warm_why": "fake"})


def events():
    time.sleep(0.3)
    say({"ev": "session", "state": "joined", "sessions": 1, "used": 1})
    time.sleep(0.3)
    say({"ev": "session", "state": "joined", "sessions": 2, "used": 1})


if mode == "events":
    threading.Thread(target=events, daemon=True).start()


def offered_watch():
    """section 66: the run's entry (else places) read every 0.1 s, as a member's offer watch (member-offer-spec 12)"""
    key, offered, sessions, low_at = f"{first}-{end - 1}", 1, 0, None
    if mode in ("sessions", "stuck"):
        time.sleep(0.3)
        for k in (1, 2):
            sessions = k
            say({"ev": "session", "state": "joined", "sessions": k, "used": k})
    while True:
        try:
            o = json.load(open(os.environ.get("MT_BLOCK_OFFER", ""), encoding="utf-8"))
            e = (o.get("places_runs") or {}).get(key, o.get("places", 1))
            n = e if isinstance(e, int) and not isinstance(e, bool) and 0 <= e <= 8 else o.get("places", 1)
        except (OSError, ValueError, AttributeError):
            n = offered
        if n != offered:
            offered = n
            low = sessions > offered
            say({"ev": "places", "offered": offered, "state": "lowering" if low else "committed"})
            low_at = mono() if low else None
            with open(os.path.join(mark, f"member-offered-{pid}.txt"), "a") as fh:
                fh.write(f"{offered} {mono()!r}\n")
        if low_at is not None and mode == "sessions" and mono() - low_at >= 1.0:
            while sessions > offered:
                sessions -= 1
                say({"ev": "session", "state": "left", "sessions": sessions, "used": sessions})
            with open(os.path.join(mark, f"member-ended-{pid}.txt"), "w") as fh:
                fh.write(repr(mono()))
            say({"ev": "places", "offered": offered, "state": "committed"})
            low_at = None
        time.sleep(0.1)


if mode in ("measured", "sessions", "stuck"):
    threading.Thread(target=offered_watch, daemon=True).start()
srv.settimeout(0.2)
while True:
    try:
        c, _ = srv.accept()
        c.close()
    except socket.timeout:
        pass
    except OSError:
        time.sleep(0.05)
