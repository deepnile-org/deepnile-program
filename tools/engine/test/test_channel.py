#!/usr/bin/env python3
"""The channel's tests (docs/program-spec.md 20 and 24): CC1-CC7 and CC9; CC8 waits for asking.

    python tools/engine/test/test_channel.py [CC1 ...]
"""
import ctypes
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import WIN, Chan, Closed, Engine, k32, pipe_name, report, run, sid, tcp_listening, wait_for  # noqa: E402


def cc1():
    """the token is required: nothing before hello; a wrong token refused; three refusals close the connection"""
    e = Engine().start()
    try:
        c = e.chan(hello=False)
        r1 = c.call("state.get")
        r2 = c.hello("00" * 32)
        r3 = c.call("state.get")
        closed = False
        try:
            c.line(1.0)
        except Closed:
            closed = True
        c.close()
        ok_c = e.chan()
        r4 = ok_c.call("state.get")
        ok_c.close()
        bad = [x for x in (r1, r2, r3) if x.get("err", {}).get("code") != "bad_token"]
        report("CC1", not bad and closed and r4.get("ok"),
               f"before hello: {r1['err']['code']}; a wrong token: {r2['err']['code']}; the third: {r3['err']['code']}; then closed: {closed}; the right token: ok {r4.get('ok')}")
    finally:
        e.close()


def cc2():
    """another user cannot connect: the pipe's access list names this user alone, remote clients rejected"""
    if not WIN:
        return cc2_linux()
    e = Engine().start()
    try:
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        sd = ctypes.c_void_p()
        dacl = ctypes.c_void_p()
        r = adv.GetNamedSecurityInfoW(e.pipe, 1, 4, None, None, ctypes.byref(dacl), None, ctypes.byref(sd))   # SE_FILE_OBJECT, DACL
        s = ctypes.c_wchar_p()
        adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(sd, 1, 4, ctypes.byref(s), None)
        sddl = s.value or ""
        me = sid()
        aces = sddl.count("(")
        # the one entry's account, read back as a SID string: Windows writes a well-known account by its short alias
        # (GitHub's runner is the built-in administrator: "LA"), so the alias is turned into its SID before comparing
        who = sddl[sddl.rfind(";") + 1:sddl.rfind(")")] if aces == 1 else ""
        psid = ctypes.c_void_p()
        whos = ctypes.c_wchar_p()
        if who and adv.ConvertStringSidToSidW(who, ctypes.byref(psid)) and adv.ConvertSidToStringSidW(psid, ctypes.byref(whos)):
            who = whos.value
        ok = r == 0 and sddl.startswith("D:P") and aces == 1 and who == me
        report("CC2", ok, f"access list {sddl.replace(me, '<this user>')}: {aces} entry, protected; a second account's real attempt is owed for a machine with two accounts")
    finally:
        e.close()


def cc2_linux():
    """Linux (M5a): the socket 0600 and its folder 0700, both this user's (the peer's uid is checked on each connection)"""
    import stat
    e = Engine().start()
    try:
        sock, folder = os.stat(e.pipe), os.stat(os.path.dirname(e.pipe))
        me = os.getuid()
        ok = (stat.S_ISSOCK(sock.st_mode) and stat.S_IMODE(sock.st_mode) == 0o600 and sock.st_uid == me
              and stat.S_IMODE(folder.st_mode) == 0o700 and folder.st_uid == me)
        report("CC2", ok, f"the socket {oct(stat.S_IMODE(sock.st_mode))} and its folder {oct(stat.S_IMODE(folder.st_mode))}, "
               f"both this user's: {sock.st_uid == me and folder.st_uid == me}; a second account's real attempt is owed for a machine with two accounts")
    finally:
        e.close()


def cc3():
    """a pipe made first by another program stops the start (F04), and that program's pipe is untouched"""
    if not WIN:
        return cc3_linux()
    e = Engine()
    try:
        os.makedirs(e.data, exist_ok=True)
        name = pipe_name(e.data)
        h = k32.CreateNamedPipeW(name, 0x3 | 0x00080000, 0, 1, 4096, 4096, 0, None)   # duplex, first instance
        assert h and h != ctypes.c_void_p(-1).value, "could not make the squatter's pipe"
        e.start(wait=False)
        code = e.p.wait(15)
        still = k32.GetFileType(h) != 0 if hasattr(k32, "GetFileType") else True
        k32.CloseHandle(h)
        log = e.log()
        report("CC3", code == 4 and "F04" in log, f"the engine's exit {code} (4 is F04's); its log names F04: {'F04' in log}; the other pipe untouched: {still}")
    finally:
        e.close()


def cc3_linux():
    """Linux (M5a): another program listening on the socket's name first stops the start (F04); it still answers"""
    import socket
    e = Engine()
    sq = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        os.makedirs(e.data, exist_ok=True)
        name = pipe_name(e.data)
        os.makedirs(os.path.dirname(name), mode=0o700, exist_ok=True)
        sq.bind(name)
        sq.listen(4)
        e.start(wait=False)
        code = e.p.wait(15)
        t = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            t.connect(name)
            still = True
        except OSError:
            still = False
        t.close()
        log = e.log()
        report("CC3", code == 4 and "F04" in log and still, f"the engine's exit {code} (4 is F04's); its log names F04: {'F04' in log}; the other program's socket still answers: {still}")
    finally:
        sq.close()
        try:
            os.unlink(pipe_name(e.data))
        except OSError:
            pass
        e.close()


def cc4():
    """an unknown op answers unknown_op; an unknown field is ignored"""
    e = Engine().start()
    try:
        c = e.chan()
        r1 = c.call("nobody.knows")
        c.next_id += 1
        c.send({"v": 1, "id": c.next_id, "op": "prefs.get", "a": {"nonsense": 1}, "extra": {"x": [1, 2]}})
        r2 = c.line(3)
        r3 = c.call("state.get")
        c.close()
        ok = r1.get("err", {}).get("code") == "unknown_op" and r2.get("ok") and r2["r"]["language"] in ("en", "ar") and r3.get("ok")
        report("CC4", ok, f"an unknown op: {r1.get('err', {}).get('code')}; unknown fields ignored: ok {r2.get('ok')}; the connection goes on: {r3.get('ok')}")
    finally:
        e.close()


def cc5():
    """a different major says "update" (F05, P-I13)"""
    e = Engine().start()
    try:
        c = e.chan(hello=False)
        r1 = c.hello(e.token, majors=(2,))
        r2 = c.hello(e.token, majors=(2, 1))
        r3 = c.call("state.get", v=2)
        c.close()
        ok = r1.get("err", {}).get("code") == "needs_update" and r1["err"]["key"] == "err.f05" and r2.get("ok") and r3.get("err", {}).get("code") == "needs_update"
        report("CC5", ok, f"majors [2]: {r1.get('err', {}).get('code')} ({r1.get('err', {}).get('key')}); majors [2, 1]: ok {r2.get('ok')}; a message of major 2: {r3.get('err', {}).get('code')}")
    finally:
        e.close()


def cc6():
    """a client that does not read gets `lost` with the count, and every event is either delivered or counted"""
    e = Engine().start()
    try:
        c = e.chan()
        c.call("legal.agree", {"versions": c.call("legal.get")["r"]["agreed"] or {d["id"]: d["version"] for d in c.call("legal.get")["r"]["docs"]}})
        n = 6000
        c.next_id += 1
        c.send({"v": 1, "id": c.next_id, "op": "test.noise", "a": {"n": n}})
        time.sleep(1.5)                              # not reading meanwhile
        got, lost, reply, seqs, lost_last = 0, 0, None, [], False
        while True:
            m = c.line(1.5)
            if m is None:
                break
            if m.get("ev") == "test.noise":
                got += 1
                seqs.append(m["seq"])
                lost_last = False
            elif m.get("ev") == "lost":
                lost += m["d"]["count"]
                lost_last = True
            elif "re" in m:
                reply = m
        c.close()
        # what the pipe's own buffers hold is delivered too, so the count delivered is above 1,024 by their size;
        # the rule checked: nothing vanishes (delivered + counted = asked), in order, and `lost` comes last
        ok = reply and reply.get("ok") and lost > 0 and got + lost == n and seqs == sorted(seqs) and lost_last
        report("CC6", bool(ok), f"{n} events asked while the client did not read: {got} delivered, {lost} counted in `lost`; together {got + lost}" + ("" if reply and reply.get("ok") else f"; the reply: {reply}"))
    finally:
        e.close()


def cc7():
    """the 4 MiB limit: a longer line is answered too_large and the connection ends"""
    e = Engine().start()
    try:
        c = e.chan()
        c.write_raw(b'{"v":1,"id":9,"op":"state.get","a":{"x":"' + b"a" * (4 * 1024 * 1024 + 64))
        m = c.line(10)
        closed = False
        try:
            c.line(2)
        except Closed:
            closed = True
        c.close()
        c2 = e.chan()
        r = c2.call("state.get")
        c2.close()
        report("CC7", bool(m) and m.get("err", {}).get("code") == "too_large" and closed and r.get("ok"),
               f"a line past 4 MiB: {m and m.get('err', {}).get('code')}; that connection ended: {closed}; the engine answers others: {r.get('ok')}")
    finally:
        e.close()


def cc9():
    """the engine opens no listening TCP port (P-I40), even while it supervises a child with a TCP check"""
    e = Engine()
    e.children = [e.child("web", "tcp", 47390, check="tcp 127.0.0.1:47390", start_s=0.5)]
    e.start()
    try:
        c = e.chan()
        c.call("state.get")
        time.sleep(0.5)
        if WIN:
            out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
            mine = [ln for ln in out.splitlines() if "LISTENING" in ln and ln.split()[-1] == str(e.p.pid)]
        else:
            mine = tcp_listening(e.p.pid)   # /proc (M5a)
        c.close()
        report("CC9", not mine, f"listening TCP ports held by the engine: {len(mine)}")
    finally:
        e.close()


# 143.3 (P145): the ops a page of this version calls and that no other case of this file names; the list `hello`
# gives must hold each. Written here by hand, so that an op taken out of the engine's list by mistake is seen.
CC31_OPS = ["state.get", "state.watch", "unwatch", "prefs.get", "prefs.set", "legal.get", "legal.agree", "engine.quit", "log.tail", "diag.make",
            "device.pair.new", "device.pair.enter", "device.pair.approve", "device.pair.cancel", "device.pair.get", "device.list", "device.rename", "device.remove",
            "friend.list", "friend.invite", "friend.invite.cancel", "friend.accept", "friend.rename", "friend.remove", "friend.link", "friend.take",
            "id.get", "id.owner.new", "id.recovery.show", "id.recovery.check", "id.recovery.skip", "id.recovery.renew", "id.recovery.cancel", "id.recovery.stop",
            "advice.get", "advice.decline"]
CC31_CREDITS = ["credits.get", "credits.history", "credits.send", "credits.watch", "credits.link"]


def cc31():
    """the hello's list of ops: no op twice, the fixed list in it, each listed op known, the credits' five with a source alone"""
    out = []
    import test_credits as TC
    for name, env in (("no source of credits", False), ("a test's file as the source", True)):
        e = Engine()
        if env:
            TC.script(e)                                     # the stand-in ledger's file (138.3)
            e.extra = list(e.extra) + ["--credits-source", TC.source(e)]
        e.start()
        try:
            c = e.chan(hello=False)
            ops = (c.hello(e.token).get("r") or {}).get("ops") or []
            twice = sorted({o for o in ops if ops.count(o) > 1})
            missing = [o for o in CC31_OPS if o not in ops]
            cr = [o for o in CC31_CREDITS if o in ops]
            unknown = []
            for o in ops:
                if o == "engine.quit":
                    continue
                r = c.call(o)
                if (r.get("err") or {}).get("code") == "unknown_op":
                    unknown.append(o)
            not_listed = c.call("no.such.op")
            want_cr = CC31_CREDITS if env else []
            out.append((name, not twice and not missing and not unknown and cr == want_cr and (not_listed.get("err") or {}).get("code") == "unknown_op",
                        f"{len(ops)} ops; twice {twice or 'none'}; of the fixed list missing {missing or 'none'}; listed and not known {unknown or 'none'}; the credits' ops listed {len(cr)} of 5 "
                        f"(wanted {len(want_cr)}); an op not listed is {(not_listed.get('err') or {}).get('code')}"))
            c.close()
        finally:
            e.close()
    report("CC31", all(x[1] for x in out), "; ".join(f"{n}: {'ok' if ok else 'NOT'} ({d})" for n, ok, d in out) + " (143.3)")


TESTS = {"CC1": cc1, "CC2": cc2, "CC3": cc3, "CC4": cc4, "CC5": cc5, "CC6": cc6, "CC7": cc7, "CC9": cc9, "CC31": cc31}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
