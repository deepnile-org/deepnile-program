#!/usr/bin/env python3
"""Sharing's tests (docs/program-spec.md 20 and 25): SP1-SP4, SP7, SP11-SP14.

    python tools/engine/test/test_share.py [SP1 ...]
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import Engine, report, run, wait_for  # noqa: E402

DEFAULTS = {"on": True, "idle_only": False, "idle_min": 5, "mains_only": False, "battery_floor_pct": 20, "hours": None,
            "pause_full_screen": False, "heat_c": None, "card_mb": 0, "ram_mb": 0, "disk_gb": None, "up_kbit": 0,
            "month_mb": 0, "metered": False, "roles": "block,relay,verifier", "load_on_ask": 0, "peers_may_fetch": False,
            "disk_as_memory": False, "portmap": False, "updates": "auto", "use_card": True}   # section 67


class Share(Engine):
    """an engine with fake sensors and its owner's agreement given"""

    def __init__(self, sensors=None, **kw):
        super().__init__(**kw)
        self.sensors_file = os.path.join(self.base, "sensors.json")
        self.sense(sensors or {"on_battery": False, "battery_pct": 90, "idle_s": 3600, "full_screen": False, "local_time": "12:00"})
        self.extra += ["--fake-sensors", self.sensors_file]

    def sense(self, d):
        tmp = self.sensors_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, self.sensors_file)

    def agreed(self):
        c = self.chan()
        docs = c.call("legal.get")["r"]["docs"]
        assert c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})["ok"]
        return c

    def offer(self):
        p = os.path.join(self.data, "keys", "device.key.offer")
        if not os.path.exists(p):
            return None
        with open(p, encoding="utf-8") as f:
            return json.loads(f.read())


def sp1():
    """the defaults are 7.1's (the founder's answers of 24 Nov); no offer file before the agreement"""
    e = Share().start()
    try:
        c = e.chan()
        before = c.call("offer.get")
        no_file = e.offer() is None
        c.close()
        c = e.agreed()
        r = c.call("offer.get")["r"]
        c.close()
        diff = {k: (r.get(k), v) for k, v in DEFAULTS.items() if r.get(k) != v}
        ok = before.get("err", {}).get("code") == "not_ready" and no_file and not diff and wait_for(lambda: e.offer() is not None, 2)
        report("SP1", ok, f"before the agreement: {before.get('err', {}).get('code')}, no offer file {no_file}; after it the 20 settings are 7.1's" + (f"; differ: {diff}" if diff else "") + f"; the file written: {e.offer() is not None}")
    finally:
        e.close()


def sp2():
    """a pause is in the offer file within 1 s (P-I25), with the time it ends; resume takes it back"""
    e = Share().start()
    try:
        c = e.agreed()
        wait_for(lambda: e.offer() is not None, 2)
        t0 = time.time()
        c.call("share.pause", {"for_s": 3600})
        got = wait_for(lambda: (e.offer() or {}).get("stop_now") is True, 1.0, 0.005)
        took = time.time() - t0
        why = c.call("offer.why")["r"]
        c.call("share.resume")
        back = wait_for(lambda: (e.offer() or {}).get("stop_now") is False, 1.0, 0.005)
        why2 = c.call("offer.why")["r"]
        c.close()
        ok = bool(got) and took < 1.0 and why["reason"] == "OWNER" and why["limit"] == "stop_now" and why["until"] and bool(back) and why2["reason"] != "OWNER"
        report("SP2", ok, f"stop_now in the file {took * 1000:.0f} ms after the pause; why: {why['reason']} until {why['until']}; resumed: stop_now false again, why {why2['reason']}")
    finally:
        e.close()


def sp3():
    """the battery floor (F30): on battery under 20% stop_now; back on mains it ends; above the floor nothing stops"""
    e = Share().start()
    try:
        c = e.agreed()
        e.sense({"on_battery": True, "battery_pct": 50, "idle_s": 3600, "full_screen": False, "local_time": "12:00"})
        time.sleep(0.8)
        above = e.offer()["stop_now"]
        e.sense({"on_battery": True, "battery_pct": 15, "idle_s": 3600, "full_screen": False, "local_time": "12:00"})
        low = wait_for(lambda: e.offer()["stop_now"] is True, 2)
        why = c.call("offer.why")["r"]
        e.sense({"on_battery": False, "battery_pct": 15, "idle_s": 3600, "full_screen": False, "local_time": "12:00"})
        mains = wait_for(lambda: e.offer()["stop_now"] is False, 2)
        c.call("offer.set", {"mains_only": True})
        e.sense({"on_battery": True, "battery_pct": 95, "idle_s": 3600, "full_screen": False, "local_time": "12:00"})
        mains_only = wait_for(lambda: e.offer()["stop_now"] is True, 2)
        c.close()
        ok = above is False and bool(low) and why["reason"] == "BATTERY" and bool(mains) and bool(mains_only)
        report("SP3", ok, f"on battery at 50%: stop_now {above}; at 15%: {bool(low)} ({why['reason']}); on mains: stopped {not mains}; mains_only on battery at 95%: stop_now {bool(mains_only)}")
    finally:
        e.close()


def sp4():
    """a reading the device does not give makes its setting unavailable; setting it answers not_available"""
    e = Share(sensors={"on_battery": False, "battery_pct": 90, "idle_s": None, "full_screen": False, "local_time": "12:00"}).start()
    try:
        c = e.agreed()
        r = c.call("offer.get")["r"]
        fields = [u["field"] for u in r["unavailable"]]
        h = c.call("offer.set", {"heat_c": 80})
        i = c.call("offer.set", {"idle_only": True})
        off = c.call("offer.set", {"idle_only": False, "heat_c": None})
        c.close()
        ok = "heat_c" in fields and "idle_only" in fields and h["err"]["code"] == "not_available" and i["err"]["code"] == "not_available" and off.get("ok")
        report("SP4", ok, f"unavailable: {fields}; heat_c 80: {h['err']['code']}; idle_only on: {i['err']['code']}; turning them off is still taken: {off.get('ok')}")
    finally:
        e.close()


def sp7():
    """a non-sharer's offer says public false (O-R1), and so does disk_as_memory (P-I24)"""
    e = Share().start()
    try:
        c = e.agreed()
        wait_for(lambda: e.offer() is not None, 2)
        p0 = e.offer()["public"]
        c.call("offer.set", {"on": False})
        p1 = wait_for(lambda: e.offer()["public"] is False, 1)
        why = c.call("offer.why")["r"]
        c.call("offer.set", {"on": True})
        p2 = wait_for(lambda: e.offer()["public"] is True, 1)
        c.call("offer.set", {"disk_as_memory": True, "f39_shown": True})
        p3 = wait_for(lambda: e.offer()["public"] is False, 1)
        c.close()
        ok = p0 is True and bool(p1) and why["reason"] == "PRIVATE" and why["limit"] == "public" and bool(p2) and bool(p3)
        report("SP7", ok, f"a sharer: public {p0}; a non-sharer: public false {bool(p1)} ({why['reason']}, limits {why['limit']}); sharing again: true {bool(p2)}; the disk as memory: false {bool(p3)}")
    finally:
        e.close()


def sp11():
    """seq rises at every write and goes on after a restart; a wrong value changes nothing"""
    e = Share().start()
    try:
        c = e.agreed()
        wait_for(lambda: e.offer() is not None, 2)
        s0 = e.offer()["seq"]
        c.call("offer.set", {"card_mb": 2048})
        s1 = wait_for(lambda: e.offer()["seq"] > s0 and e.offer()["seq"], 1)
        bad = c.call("offer.set", {"card_mb": -5, "ram_mb": 100})
        after = c.call("offer.get")["r"]
        c.close()
        e.quit()
        e.start()
        c = e.chan()
        c.call("offer.set", {"up_kbit": 500})
        s2 = wait_for(lambda: e.offer()["seq"] > s1 and e.offer()["seq"], 2)
        same = e.offer()["card_mb"]
        c.close()
        ok = bool(s1) and bad["err"]["code"] == "bad_request" and bad["err"]["d"]["field"] == "card_mb" and after["ram_mb"] == 0 and after["card_mb"] == 2048 and bool(s2) and same == 2048
        report("SP11", ok, f"seq {s0} then {s1}; a wrong card_mb: {bad['err']['code']} on {bad['err']['d']['field']}, ram_mb untouched {after['ram_mb'] == 0}; after a restart seq {s2} (above {s1}), card_mb kept {same}")
    finally:
        e.close()


def sp12():
    """disk_as_memory is refused unless the warning F39 was shown in the same call"""
    e = Share().start()
    try:
        c = e.agreed()
        r1 = c.call("offer.set", {"disk_as_memory": True})
        r2 = c.call("offer.get")["r"]["disk_as_memory"]
        r3 = c.call("offer.set", {"disk_as_memory": True, "f39_shown": True})
        r4 = c.call("offer.set", {"disk_as_memory": False})
        c.close()
        ok = r1["err"]["key"] == "err.f39_first" and r2 is False and r3.get("ok") and r3["r"]["disk_as_memory"] is True and r4.get("ok")
        report("SP12", ok, f"without the warning: {r1['err']['key']}, still off {r2 is False}; with it: on {r3['r']['disk_as_memory']}; off again without any: {r4.get('ok')}")
    finally:
        e.close()


def sp13():
    """hours, idle and full screen write places 0 and offer.why names them in order; the order holds when several fire"""
    e = Share().start()
    try:
        c = e.agreed()
        c.call("offer.set", {"hours": [["01:00", "08:00"]], "idle_only": True, "idle_min": 5, "pause_full_screen": True})
        seen = []
        for t, idle, fs, want in (("12:00", 3600, False, "HOURS"), ("03:00", 10, False, "BUSY"), ("03:00", 3600, True, "FULL_SCREEN"),
                                  ("03:00", 3600, False, "PLAN"), ("12:00", 10, True, "HOURS")):
            e.sense({"on_battery": False, "battery_pct": 90, "idle_s": idle, "full_screen": fs, "local_time": t})
            got = wait_for(lambda: c.call("offer.why")["r"]["reason"] == want, 2)
            seen.append((t, idle, fs, c.call("offer.why")["r"]["reason"], bool(got)))
        c.call("offer.set", {"hours": [["22:00", "06:00"]]})
        e.sense({"on_battery": False, "battery_pct": 90, "idle_s": 3600, "full_screen": False, "local_time": "23:30"})
        across = wait_for(lambda: c.call("offer.why")["r"]["reason"] == "PLAN", 2)
        places = e.offer()["places"]
        c.close()
        ok = all(x[4] for x in seen) and bool(across) and places == 0
        report("SP13", ok, "; ".join(f"{t} idle {i}s full screen {f}: {r}" for t, i, f, r, _ in seen) + f"; a window across midnight (22:00-06:00) at 23:30 is inside: {bool(across)}; places {places} (SC-3: no planner yet)")
    finally:
        e.close()


def sp14():
    """share.now comes at each change and never more than one a second"""
    e = Share().start()
    try:
        c = e.agreed()
        c.call("share.watch")
        first = c.wait_event(lambda m: m.get("ev") == "share.now", 2)
        times = []
        t0 = time.time()

        def listen(until):                     # read all the while, so an event's time is its arrival's
            while time.time() < until:
                m = c.wait_event(lambda m: m.get("ev") == "share.now", max(0.01, until - time.time()))
                if m:
                    times.append(time.time())
        for k in range(8):                     # eight changes in about two seconds
            e.sense({"on_battery": k % 2 == 0, "battery_pct": 50 + k, "idle_s": 3600, "full_screen": False, "local_time": "12:00"})
            listen(time.time() + 0.25)
        listen(t0 + 4.5)
        c.close()
        gaps = [b - a for a, b in zip(times, times[1:])]
        ok = first is not None and first["d"]["working"] is False and len(times) >= 2 and all(g > 0.85 for g in gaps)
        report("SP14", ok, f"the first at once (working {first and first['d']['working']}); then {len(times)} events for 8 changes, the least gap {min(gaps) if gaps else 0:.2f} s")
    finally:
        e.close()



def sp15():
    """section 67: the card switch: true by default, takes false and true, a string refused; unavailable with no card (and
    still taken), not with one"""
    e = Share(sensors={"on_battery": False, "battery_pct": 90, "idle_s": 3600, "full_screen": False, "local_time": "12:00", "card_free_mb": -1}).start()
    try:
        c = e.agreed()
        d = c.call("offer.get")["r"]
        na = [u["field"] for u in d["unavailable"]]
        f = c.call("offer.set", {"use_card": False}); g1 = c.call("offer.get")["r"]["use_card"]
        t = c.call("offer.set", {"use_card": True}); g2 = c.call("offer.get")["r"]["use_card"]
        bad = c.call("offer.set", {"use_card": "no"})
        e.sense({"on_battery": False, "battery_pct": 90, "idle_s": 3600, "full_screen": False, "local_time": "12:00", "card_free_mb": 8000})
        na2 = [u["field"] for u in c.call("offer.get")["r"]["unavailable"]]
        c.close()
        ok = d.get("use_card") is True and "use_card" in na and f.get("ok") and g1 is False and t.get("ok") and g2 is True and \
            bad.get("err", {}).get("code") == "bad_request" and "use_card" not in na2
        report("SP15", ok, f"default {d.get('use_card')}; unavailable with no card {'use_card' in na}; false then true taken: {g1}, {g2}; "
                           f"a string: {bad.get('err', {}).get('code')}; with a card unavailable: {'use_card' in na2}")
    finally:
        e.close()



def sp16():
    """section 70 (LK-E1): load_on_ask takes true and false, kept as 1 and 0, and the offer file follows; 2 is refused"""
    e = Share().start()
    try:
        c = e.agreed()
        on = c.call("offer.set", {"load_on_ask": True}); g1 = c.call("offer.get")["r"]["load_on_ask"]
        f1 = wait_for(lambda: (e.offer() or {}).get("load_on_ask") == 1, 5)
        off = c.call("offer.set", {"load_on_ask": False}); g0 = c.call("offer.get")["r"]["load_on_ask"]
        f0 = wait_for(lambda: (e.offer() or {}).get("load_on_ask") == 0, 5)
        bad = c.call("offer.set", {"load_on_ask": 2})
        c.close()
        ok = on.get("ok") and g1 == 1 and bool(f1) and off.get("ok") and g0 == 0 and bool(f0) and bad.get("err", {}).get("code") == "bad_request"
        report("SP16", ok, f"true: {g1}, the file {bool(f1)}; false: {g0}, the file {bool(f0)}; 2: {bad.get('err', {}).get('code')}")
    finally:
        e.close()


def sp17():
    """section 76 (SH): the offer's share_mb from the totals and the owner's limits: the larger of the card's room and the
    RAM's, a tenth off for the buffers; the smaller of that and the disk's; the disk's alone with load on ask; a whole 1024
    MB down; 1 with no room. The card is one of its own (card_unified false): a Mac's real card is unified and would
    bring section 74's rule (P82c)"""
    base = {"on_battery": False, "battery_pct": 90, "idle_s": 3600, "full_screen": False, "local_time": "12:00",
            "card_free_mb": 4000, "card_total_mb": 8192, "card_unified": False, "ram_total_mb": 32768, "disk_free_mb": 200000}
    e = Share(base).start()
    try:
        c = e.agreed()
        got = []

        def step(change, want):
            if change:
                c.call("offer.set", change)
            v = wait_for(lambda: (e.offer() or {}).get("share_mb") == want and want, 5)
            got.append((change, (e.offer() or {}).get("share_mb"), want))
            return bool(v)

        ok = all([step(None, 26624),                                  # max(7168, 29952) / 1.1 = 27229 -> 26624
                  step({"ram_mb": 8192}, 6144),                       # max(7168, 5376) / 1.1 = 6516 -> 6144
                  step({"use_card": False}, 4096),                    # the RAM's alone: 5376 / 1.1 = 4887 -> 4096
                  step({"use_card": True, "disk_gb": 3}, 3072),       # the disk's 3072 is the smaller
                  step({"disk_gb": 10, "load_on_ask": True}, 10240),  # load on ask: the disk's alone
                  step({"disk_gb": 0.5}, 1)])                         # no room: 1, never 0 (unknown)
        c.close()
        report("SP17", ok, "; ".join(f"{ch}: {g} (wanted {w})" for ch, g, w in got))
    finally:
        e.close()


def sp18():
    """section 84.3 (SW-I1): the offer's stop_why names every condition that holds, in the list's order: [] at first;
    pause; battery; schedule; full_screen (stop_now false, places only); pause, idle and full_screen at once; [] again"""
    S = {"on_battery": False, "battery_pct": 90, "idle_s": 3600, "full_screen": False, "local_time": "12:00"}
    e = Share(S).start()
    try:
        c = e.agreed()
        got = []

        def step(name, do, want, stop_now=None):
            if do:
                do()
            v = wait_for(lambda: (e.offer() or {}).get("stop_why") == want and (stop_now is None or (e.offer() or {}).get("stop_now") is stop_now), 5)
            got.append((name, (e.offer() or {}).get("stop_why"), (e.offer() or {}).get("stop_now"), want))
            return bool(v)

        ok = all([step("at first", None, []),
                  step("paused", lambda: c.call("share.pause", {"for_s": 3600}), ["pause"], True),
                  step("resumed", lambda: c.call("share.resume"), [], False),
                  step("battery at 10%", lambda: e.sense(dict(S, on_battery=True, battery_pct=10)), ["battery"], True),
                  step("mains", lambda: e.sense(S), [], False),
                  step("outside the hours", lambda: c.call("offer.set", {"hours": [["01:00", "08:00"]]}), ["schedule"], False),
                  step("any hour", lambda: c.call("offer.set", {"hours": None}), [], False),
                  step("full screen", lambda: (c.call("offer.set", {"pause_full_screen": True}), e.sense(dict(S, full_screen=True))), ["full_screen"], False),
                  step("three at once", lambda: (c.call("offer.set", {"idle_only": True, "idle_min": 5}), e.sense(dict(S, full_screen=True, idle_s=10)),
                                                 c.call("share.pause", {"for_s": 3600})), ["pause", "idle", "full_screen"], True),
                  step("none again", lambda: (c.call("share.resume"), c.call("offer.set", {"idle_only": False, "pause_full_screen": False}), e.sense(S)), [], False)])
        c.close()
        report("SP18", ok, "; ".join(f"{n}: {g} stop_now {sn} (wanted {w})" for n, g, sn, w in got))
    finally:
        e.close()


TESTS = {"SP1": sp1, "SP2": sp2, "SP3": sp3, "SP4": sp4, "SP7": sp7, "SP11": sp11, "SP12": sp12, "SP13": sp13, "SP14": sp14, "SP15": sp15, "SP16": sp16, "SP17": sp17, "SP18": sp18}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
