#!/usr/bin/env python3
"""A fake mt-block head-serve for the engine's asking tests (docs/program-spec.md 52, part 3; block-layer-spec 7z): started
from a test profile as `fake_head.py MODE MARKDIR VERSION head-serve LOGFILE` (the suite puts its own three words before
the profile's argv), it reads 7z's ops on its standard input and answers with 7z's events on its standard output.
    normal    ready; each turn j: chain, three words ("A<j> orchid-answer-9417 <bytes>"), end done
    slow      as normal, but a word every 0.2 s, up to 100: a stop ends the answer "stopped"
    slowback  as slow, and its 11th word " w10" taken back (4 characters) for " X10" at once (program-spec 59)
    linger    as normal, but at `close` it waits 0.3 s before it says its stop and exits (program-spec 60)
    system    as normal, but an open whose `system` is over 100 bytes ends failed `start` before `ready` (program-spec 65)
    (slow and slowback take `continue` after a stop: the next words, at most max_words, then `end`: program-spec 64)
    retract   turn 1: "alpha", " بيتا", a retract of 5 characters, " gamma", end; turn 2: "four", " five", a retract of
              15 characters (into turn 1's answer), turn 1's " delta", turn 2's " FOUR", end
    endcode   a turn: "partial", then end failed with code lost, then exit 1
    oldver    its ready says mt-block v0.0.0
    noready   never ready
    exit6     a turn: "half", then exit 6 with no end
    toolong   its first turn refused too_long (need 5000), then as normal
    rich      a Markdown answer (a heading, lists, a table, a quote, a code block, an HTML-looking line), 9 characters a word
    record    as normal; with the open's `record` true each end with no code carries a small `rec` (its turn's number);
              record_big: a rec over 256 KiB; record_cut: its second answer's rec starts {"cut":[1]} (program-spec 73);
              record_sizes: its first answer's rec about 200 KiB, its second's about 400 KiB, whatever the open's rec_max
              says (the engine's own bound is what is tested: program-spec 79, RB-I1)
    want      as normal, and at its open the want event: one block a member's range of the open (split, cuts, tail), model
              ab12cd34 x 4 (program-spec 72)
    choose    as normal, and at an open with "cuts":"choose" (block-layer-spec 7z, E.17 (b)) the want event of every unit of
              the template from split to the members' end (the open's tail, else L), read as the real head reads it: the line
              of the open's modelhex in MT_BLOCK_UNITS_FILE; with no such line, end failed start before ready (program-spec 79)
    card:MB   as normal, and before its ready head-serve's `card` (ngl 99, card_mb 0, ram_mb MB: program-spec 67)
    card:MB:MORE  the same with "more_mb": MORE (program-spec 84.2; MORE as given, so a bad one can be sent: x, -5, 2.5)
    cardfail:MB  at its open its `card` (ram_mb MB), then `end` failed `start` and exit 1: head-serve's refusal for memory
              (block-layer-spec 7, HR-I1; program-spec 67, CK-E6)
    cardexit:MB  at its open its `card` (ram_mb MB), then exit 1 with no `end` (CK-E6's other way)
    cardon:CARD:RAM  as normal, and before its ready its `card` with ngl 99, card_mb CARD, ram_mb RAM (CK-E5, round P87b)
    notecut   as normal, and between its open and its ready the note `cut` (a resume cut to fit: program-spec 84.4, G.35 (b))
    maths     an answer with maths (program-spec 58): inline $ $ and \( \), a display $$ block, money ($5 and $10), a
              \href that must make no link, maths inside code, an Arabic line with a formula; 9 characters a word
It writes MARKDIR/head-<pid>.json (its argv, its environment, when it started), MARKDIR/head-ops-<pid>.jsonl (every op
it read) and MARKDIR/head-stop-<pid>.txt (close, eof or signal). Nothing of a turn goes to its error stream or its log.
"""
import json
import os
import queue
import signal
import sys
import threading
import time

from procenv import given_env, mono   # P82d: the clock and the environment the Mac's Python does not give as they are

mode, mark, version = sys.argv[1], sys.argv[2], sys.argv[3]
card_ram = None
card_more = None
card_end = None   # program-spec 67 (CK-E6): "fail" or "exit" after the card
card_on = None    # program-spec 67 (CK-E5, round P87b): card_mb on the card (ngl 99)
if mode.startswith("cardfail:") or mode.startswith("cardexit:"):
    card_end, card_ram, mode = mode[4:8], int(mode[9:]), "normal"
if mode.startswith("cardon:"):
    card_on, card_ram, mode = int(mode.split(":")[1]), int(mode.split(":")[2]), "normal"
if mode.startswith("card:"):   # program-spec 67 (HG-R1); 84.2's more_mb
    parts = mode[5:].split(":")
    card_ram, mode = int(parts[0]), "normal"
    if len(parts) > 1:
        try:
            card_more = json.loads(parts[1])
        except ValueError:
            card_more = parts[1]
pid = os.getpid()
sys.stdin.reconfigure(encoding="utf-8")                   # 7z's channel is UTF-8 whatever the system's code page
sys.stdout.reconfigure(encoding="utf-8", newline="\n")
out = sys.stdout
ops = open(os.path.join(mark, f"head-ops-{pid}.jsonl"), "a", encoding="utf-8")


def say(ev):
    out.write(json.dumps(ev, separators=(",", ":")) + "\n")   # \u escapes: the engine reads them back as UTF-8
    out.flush()


def stopped(how):
    with open(os.path.join(mark, f"head-stop-{pid}.txt"), "w") as f:
        f.write(how + "\nmono: " + repr(mono()) + "\n")


def on_signal(*_):
    stopped("signal")
    os._exit(0)


with open(os.path.join(mark, f"head-{pid}.json"), "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv, "env": given_env(), "at": time.time(), "mono": mono()}, f)
signal.signal(signal.SIGBREAK if sys.platform == "win32" else signal.SIGTERM, on_signal)
if os.environ.get("MT_BLOCK_STATUS_OUT"):   # as the real head writes its status lines there (block-layer-spec 9b)
    with open(os.environ["MT_BLOCK_STATUS_OUT"], "a", encoding="utf-8") as f:
        f.write('{"status":"WRITING"}\n')
sys.stderr.write("HEAD-SERVE: a fake head (no words here)\n")
sys.stderr.flush()

inq = queue.Queue()


def reader():
    for line in sys.stdin:
        inq.put(line)
    inq.put(None)


threading.Thread(target=reader, daemon=True).start()
RICH = ("## A heading\n\nSome **bold** and *italic* words, `inline code`, and [a link](https://example.org/x).\n\n"
        "- one\n- two\n  - two and a half\n- three\n\n1. first\n2. second\n\n"
        "| Name | Layers |\n|---|---|\n| front | 1 |\n| tail | 2 |\n\n"
        "> a quote\n\n```python\ndef f(x):\n    return x * 2  # <b>not bold</b>\n```\n\n"
        "<img src=x onerror=alert(1)> stays as characters.\n\n---\n\nThe end.")
MATHS = ("Euler's identity, $e^{i\\pi} + 1 = 0$, and inline \\(a^2 + b^2 = c^2\\).\n\n"
         "$$\n\\int_0^1 x^2\\,dx = \\frac{1}{3}\n$$\n\n"
         "It costs $5 and $10 at the shop.\n\n"
         "A link it may not make: $\\href{https://example.org}{click}$.\n\n"
         "Code keeps it: `$x$` and\n\n```\nprice = \"$5\" + $y$\n```\n\n"
         "بالعربي: المساحة $\\pi r^2$ هنا.")
j = 0
used, limit = 0, 2048
blocks = 1
refused_once = False


REC = {"on": False}   # program-spec 73: the open's record


def rec_of(turn):
    steps = [[turn, 1, [2]]]
    if mode == "record_cut" and turn == 2:
        steps = [{"cut": [1]}] + steps
    if mode == "record_big":   # over 320 KiB (section 79's kept bound): [1,1,[2]], is 10 bytes
        steps = steps + [[turn, 1, [2]]] * 40000
    if mode == "record_sizes":   # program-spec 79: about 200 KiB, then about 400 KiB (past the kept 320 KiB)
        steps = steps + [[turn, 1, [2]]] * (20480 if turn == 1 else 40960)
    return {"v": 1, "model": "ab12cd34" * 4, "from": 0, "steps": steps}


def units_of(op):
    """program-spec 79: the units of the open's template from split to the members' end, as (lo, hi) with hi exclusive;
    None when MT_BLOCK_UNITS_FILE has no line of the open's modelhex (read for 2 s: the engine writes it before a head starts)"""
    path, mh = os.environ.get("MT_BLOCK_UNITS_FILE", ""), op.get("modelhex")
    t0 = mono()
    while True:
        try:
            for line in open(path, encoding="utf-8"):
                w = line.split()
                if len(w) == 4 and w[0] == mh:
                    u, s0, last = int(w[1]), int(w[2]), int(w[3])
                    end_ = op["tail"] if isinstance(op.get("tail"), int) else last
                    return [(lo, min(lo + u, end_)) for lo in range(op["split"], end_, u)] if (op["split"] - s0) % u == 0 else None
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if mono() - t0 > 2:
            return None
        time.sleep(0.1)


def end(reason, words, code=None):
    global used
    used += 100
    ev = {"ev": "end", "turn": j, "reason": reason, "words": words, "ms": 5, "positions": {"used": used, "limit": limit}}
    if code:
        ev["code"] = code
    elif REC["on"] and mode in ("record", "record_big", "record_cut", "record_sizes"):
        ev["rec"] = rec_of(j)   # its last field (7z)
    say(ev)


def words(text, turn=None):
    say({"ev": "words", "turn": turn or j, "text": text, "n": 1, "ms": 3})


stopped_at = None   # program-spec 64: where a slow answer stopped, for a `continue` (None: nothing to continue)


def slow_words(first, last):
    """a slow answer's words first..last-1, a word every 0.2 s; (k where a stop came or None, whether to end the head)"""
    for k in range(first, last):
        try:
            got = inq.get(timeout=0.2)
        except queue.Empty:
            got = ""
        if got is None or (got and json.loads(got).get("op") in ("stop", "close")):
            if got:
                ops.write(got.rstrip("\n") + "\n"); ops.flush()
            return k, (got is None or json.loads(got).get("op") == "close")
        words(f" w{k}")
        if mode == "slowback" and k == 10:
            say({"ev": "retract", "n": 1, "chars": 4})
            words(" X10")
    return None, False


def answer(text):
    """one turn's answer by the mode; True when a stop or the input's end came in the middle"""
    global j, stopped_at
    if mode in ("slow", "slowback"):   # slowback (program-spec 59): as slow, and " w10" taken back for " X10" at once
        k, quit_now = slow_words(0, 100)
        if k is not None:
            end("stopped", k)
            stopped_at = k
            return quit_now
        stopped_at = None
        end("done", 100)
        return False
    if mode == "retract":
        if j == 1:
            words("alpha"); words(" بيتا")
            say({"ev": "retract", "n": 1, "chars": 5})
            words(" gamma")
            end("done", 2)
        else:
            words("four"); words(" five")
            say({"ev": "retract", "n": 3, "chars": 15})
            words(" delta", 1); words(" FOUR", j)
            end("done", 1)
        return False
    if mode == "endcode":
        words("partial")
        end("failed", 1, "lost")
        ops.flush()
        stopped("endcode")
        sys.exit(1)
    if mode == "rich":   # program-spec 55: a Markdown answer, told a few characters at a time
        for k in range(0, len(RICH), 9):
            words(RICH[k:k + 9])
        end("done", len(RICH.split()))
        return False
    if mode == "maths":   # program-spec 58
        for k in range(0, len(MATHS), 9):
            words(MATHS[k:k + 9])
        end("done", len(MATHS.split()))
        return False
    if mode == "exit6":
        words("half")
        time.sleep(0.2)
        stopped("exit6")
        os._exit(6)
    n = len(text.encode("utf-8"))
    for w in (f"A{j}", " orchid-answer-9417", f" {n}"):
        words(w)
    end("done", 3)
    return False


while True:
    line = inq.get()
    if line is None:
        stopped("eof")
        sys.exit(0)
    ops.write(line.rstrip("\n") + "\n"); ops.flush()
    op = json.loads(line)
    if op.get("op") == "open":
        REC["on"] = op.get("record") is True
        m = op.get("members") or []
        blocks = len(m) if m and isinstance(m[0], list) else 1
        used = 10 * len(op.get("resume") or [])
        tail_e = (op.get("resume") or [{}])[-1]
        if tail_e.get("stopped") is True and mode in ("slow", "slowback"):   # program-spec 134 (7z HS-O5): the resume's stopped answer may go on
            stopped_at = len(tail_e.get("answer", "").split())
            j = 1   # the continued answer is this head's turn 1
        if mode == "system" and len(op.get("system") or "") > 100:   # program-spec 65: too long for the model (7z)
            say({"ev": "end", "turn": 0, "reason": "failed", "code": "start", "words": 0, "ms": 1, "positions": {"used": 0, "limit": limit}})
            stopped("system")
            sys.exit(1)
        if mode == "want":   # program-spec 72 (CS-E2): before card and ready
            edges = [op.get("split")] + list(op.get("cuts") or []) + [op.get("tail")]
            say({"ev": "want", "blocks": [{"model": "ab12cd34" * 4, "first": edges[i], "last": edges[i + 1] - 1} for i in range(len(edges) - 1)]})
        if mode == "choose" and op.get("cuts") == "choose":   # program-spec 79 (block-layer-spec 7z: the want at the open, before card)
            us = units_of(op)
            if not us:
                say({"ev": "end", "turn": 0, "reason": "failed", "code": "start", "words": 0, "ms": 1, "positions": {"used": 0, "limit": limit}})
                stopped("choose")
                sys.exit(1)
            say({"ev": "want", "blocks": [{"model": op["modelhex"], "first": lo, "last": hi - 1} for lo, hi in us]})
        if card_ram is not None:
            cev = {"ev": "card", "ngl": 99, "card_mb": card_on or 0, "ram_mb": card_ram}
            if card_more is not None:
                cev["more_mb"] = card_more
            say(cev)
            if card_end == "fail":
                say({"ev": "end", "turn": 0, "reason": "failed", "code": "start", "words": 0, "ms": 1, "positions": {"used": 0, "limit": limit}})
            if card_end:
                stopped("card" + card_end)
                sys.exit(1)
        if mode == "notecut":   # program-spec 84.4: a note before ready
            say({"ev": "note", "kind": "cut"})
        if mode != "noready":
            time.sleep(0.1)
            say({"ev": "ready", "version": ("mt-block v0.0.0" if mode == "oldver" else version) + " (a fake head)",
                 "positions": {"used": used, "limit": limit}})
    elif op.get("op") == "turn":
        if mode == "toolong" and not refused_once:
            refused_once = True
            say({"ev": "refused", "op": "turn", "code": "too_long", "positions": {"need": 5000, "limit": limit}})
            continue
        j += 1
        say({"ev": "chain", "own": blocks, "friends": 0, "members": blocks, "tier": None, "relay": False})
        if answer(op.get("text", "")):
            stopped("close")
            sys.exit(0)
    elif op.get("op") == "close":
        if mode == "linger":   # program-spec 60: a head that takes a moment to end
            time.sleep(0.3)
        stopped("close")
        sys.exit(0)
    elif op.get("op") == "continue":   # program-spec 64 (block-layer-spec 7z's continue): the stopped answer goes on
        n = op.get("max_words", 1024)
        if stopped_at is None or not isinstance(n, int) or n < 1:
            say({"ev": "refused", "op": "continue", "code": "wrong_state" if stopped_at is None else "bad_field"})
            continue
        first = stopped_at
        k, quit_now = slow_words(first, min(100, first + n))
        if k is not None:
            end("stopped", k)
            stopped_at = k
            if quit_now:
                stopped("close")
                sys.exit(0)
        else:
            stopped_at = None
            end("done", min(100, first + n))
    elif op.get("op") == "stop":
        pass   # no answer streams: dropped
