#!/usr/bin/env python3
"""The identity's tests (docs/program-spec.md 30): ID2, ID3, ID4, ID9, ID10, ID11. The owner files are checked with
the network's own code (ownercheck and keycheck, built from mt-card.h and mt-id.h as they are, with the network's
UTF-8 manifest: they read the data folder's own Arabic path).

    python tools/engine/test/test_identity.py [ID2 ...]
"""
import hashlib
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engtest import ROOT, WIN, Engine, key_at_rest, report, run, tool as checker  # noqa: E402

OUT = os.path.join(ROOT, "tools", "engine", "out")
WORDS = open(os.path.join(ROOT, "tools", "engine", "data", "bip39-english.txt"), encoding="ascii").read().split()


def tool(name, *args):
    exe = os.path.join(OUT, name) if WIN else checker(name[:-4] if name.endswith(".exe") else name)   # Linux: build-linux.sh's (M5a)
    return subprocess.run([exe] + list(args), capture_output=True, text=True)


def decode(words):
    """BIP 39 back to the 32 bytes, its checksum checked"""
    bits = "".join(format(WORDS.index(w), "011b") for w in words)
    ent = int(bits[:256], 2).to_bytes(32, "big")
    ok = int(bits[256:], 2) == hashlib.sha256(ent).digest()[0]
    return ent, ok


def owner_engine():
    e = Engine().start()
    c = e.chan()
    docs = c.call("legal.get")["r"]["docs"]
    c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
    r = c.call("id.owner.new")
    assert r.get("ok"), r
    return e, c


def keys(e, name):
    return os.path.join(e.data, "keys", name)


def id2():
    """the words are given until confirmed and never after"""
    e, c = owner_engine()
    try:
        w1 = c.call("id.recovery.show")["r"]["words"]
        w2 = c.call("id.recovery.show")["r"]["words"]
        c.call("id.recovery.check", {"at": [3, 17], "words": [w1[2], w1[16]]})
        after = c.call("id.recovery.show")
        state = c.call("id.get")["r"]["owner"]["recovery"]
        ok = len(w1) == 24 and w1 == w2 and after["err"]["key"] == "err.recovery_done" and state == "confirmed"
        report("ID2", ok, f"24 words, the same when asked again before the check; after it: {after['err']['key']}; the state {state}")
    finally:
        c.close()
        e.close()


def id3():
    """the two-word check: wrong, the same place twice, right"""
    e, c = owner_engine()
    try:
        w = c.call("id.recovery.show")["r"]["words"]
        wrong = c.call("id.recovery.check", {"at": [1, 24], "words": [w[0], "zzz"]})
        same = c.call("id.recovery.check", {"at": [5, 5], "words": [w[4], w[4]]})
        still = c.call("id.get")["r"]["owner"]["recovery"]
        right = c.call("id.recovery.check", {"at": [24, 1], "words": [" " + w[23].upper() + " ", w[0]]})
        ok = wrong["r"]["ok"] is False and same["err"]["code"] == "bad_request" and still == "unconfirmed" and right["r"]["ok"] is True
        report("ID3", ok, f"a wrong word: ok {wrong['r']['ok']}; one place twice: {same['err']['code']}; still {still}; the right pair (case and spaces forgiven): ok {right['r']['ok']}")
    finally:
        c.close()
        e.close()


def id4():
    """a skip needs both warnings; after it the words are gone"""
    e, c = owner_engine()
    try:
        one = c.call("id.recovery.skip", {"warned": 1})
        two = c.call("id.recovery.skip", {"warned": 2})
        show = c.call("id.recovery.show")
        state = c.call("id.get")["r"]["owner"]["recovery"]
        step = c.call("state.get")["r"]["first_run"]["step"]
        ok = one["err"]["key"] == "err.f24_twice" and two.get("ok") and show["err"]["key"] == "err.recovery_done" and state == "skipped" and step == "measure"
        report("ID4", ok, f"one warning: {one['err']['key']}; two: ok; then the words: {show['err']['key']}; the state {state}; the first run goes on to {step}")
    finally:
        c.close()
        e.close()


def id9():
    """the owner key protected; the OWNREC passes mt-card's check; this device paired to it; the words are its recovery key"""
    e, c = owner_engine()
    try:
        raw = open(keys(e, "owner.key"), "rb").read()
        prot = raw.startswith(b"DNK1D") and re.search(rb"[0-9a-f]{64}", raw) is None if WIN else key_at_rest(keys(e, "owner.key"))   # Linux: E.9
        rec = tool("ownercheck.exe", "ownrec", keys(e, "owner.key.ownrec")).stdout.split()
        owner_hex, rec_hex = (rec[2], rec[4]) if rec[:1] == ["OK"] else ("", "")
        owner_pk = tool("keycheck.exe", keys(e, "owner.key")).stdout.strip()
        dev_pk = tool("keycheck.exe", keys(e, "device.key")).stdout.strip()
        pair = tool("ownercheck.exe", "pairing", keys(e, "device.key.owner"), dev_pk).stdout.split()
        words = c.call("id.recovery.show")["r"]["words"]
        seed, checksum = decode(words)
        from_words = tool("ownercheck.exe", "seed", seed.hex()).stdout.strip()
        ok = prot and owner_hex and owner_pk == owner_hex and pair[:3] == ["OK", "owner", owner_hex] and checksum and from_words == rec_hex
        report("ID9", bool(ok), f"owner key protected {prot}; the OWNREC passes mt-card's check, its owner is the owner key {owner_pk == owner_hex}; this device's pairing passes against its own key {pair[:1] == ['OK']}; the 24 words' checksum {checksum} and they are the OWNREC's recovery key {from_words == rec_hex}")
    finally:
        c.close()
        e.close()


def id10():
    """neither the words nor a seed is in any file of the data folder, the log or the diagnostics file"""
    e, c = owner_engine()
    try:
        words = c.call("id.recovery.show")["r"]["words"]
        seed, _ = decode(words)
        phrase = " ".join(words).encode()
        diag = c.call("diag.make")["r"]["text"].encode("utf-8")
        tail = "\n".join(c.call("log.tail", {"lines": 1000})["r"]["lines"]).encode("utf-8")
        c.call("id.recovery.check", {"at": [1, 2], "words": words[:2]})
        found = []
        for root, _, files in os.walk(e.data):
            for f in files:
                try:
                    b = open(os.path.join(root, f), "rb").read()
                except OSError:
                    continue
                if phrase in b or seed in b or seed.hex().encode() in b or " ".join(words[:6]).encode() in b:
                    found.append(os.path.relpath(os.path.join(root, f), e.data))
        for name, b in (("the diagnostics file", diag), ("log.tail", tail)):
            if phrase in b or seed.hex().encode() in b or " ".join(words[:6]).encode() in b:
                found.append(name)
        report("ID10", not found, f"the 24 words, the first six of them, the seed and its hex searched in every file of the data folder, the diagnostics file and log.tail: found in {found or 'none'}")
    finally:
        c.close()
        e.close()


def id11():
    """a stop before the words were confirmed: a new recovery key and OWNREC, the owner key unchanged"""
    e, c = owner_engine()
    try:
        w1 = c.call("id.recovery.show")["r"]["words"]
        r1 = tool("ownercheck.exe", "ownrec", keys(e, "owner.key.ownrec")).stdout.split()
        c.close()
        e.quit()
        e.start()
        c = e.chan()
        w2 = c.call("id.recovery.show")["r"]["words"]
        r2 = tool("ownercheck.exe", "ownrec", keys(e, "owner.key.ownrec")).stdout.split()
        step = c.call("state.get")["r"]["first_run"]["step"]
        dev_pk = tool("keycheck.exe", keys(e, "device.key")).stdout.strip()
        pair = tool("ownercheck.exe", "pairing", keys(e, "device.key.owner"), dev_pk).stdout.split()
        seed, _ = decode(w2)
        rec2 = tool("ownercheck.exe", "seed", seed.hex()).stdout.strip()
        ok = r1[2] == r2[2] and r1[4] != r2[4] and w1 != w2 and step == "words" and pair[:1] == ["OK"] and rec2 == r2[4]
        report("ID11", ok, f"the owner key kept {r1[2] == r2[2]}; a new recovery key {r1[4] != r2[4]} and new words {w1 != w2}; the first run back at {step}; the pairing written again passes {pair[:1] == ['OK']}; the new words are the new key {rec2 == r2[4]}")
    finally:
        c.close()
        e.close()


# ---- new recovery words (section 38)
def ownrec(e):
    """the recovery key the OWNREC names, read by the network's own code"""
    r = tool("ownercheck.exe", "ownrec", keys(e, "owner.key.ownrec")).stdout.split()
    return r[4] if r[:1] == ["OK"] else ""


def key_of(words):
    seed, ok = decode(words)
    return tool("ownercheck.exe", "seed", seed.hex()).stdout.strip() if ok else ""


def confirmed_engine():
    e, c = owner_engine()
    w = c.call("id.recovery.show")["r"]["words"]
    c.call("id.recovery.check", {"at": [1, 2], "words": w[:2]})
    return e, c, w


def id12():
    """the renewal with the current words: wrong ones change nothing; the right ones give new words, the OWNREC unchanged
    until they are checked, then naming their key"""
    e, c, w = confirmed_engine()
    try:
        rec0 = ownrec(e)
        wrong = c.call("id.recovery.renew", {"words": list(reversed(w))})["r"]
        same = ownrec(e) == rec0
        right = c.call("id.recovery.renew", {"words": "  " + " ".join(w).upper() + " "})["r"]
        nw = c.call("id.recovery.show")["r"]["words"]
        held = ownrec(e) == rec0 and key_of(w) == rec0
        chk = c.call("id.recovery.check", {"at": [3, 9], "words": [nw[2], nw[8]]})["r"]
        rec1 = ownrec(e)
        st = c.call("id.get")["r"]["owner"]
        dev_pk = tool("keycheck.exe", keys(e, "device.key")).stdout.strip()
        pair = tool("ownercheck.exe", "pairing", keys(e, "device.key.owner"), dev_pk).stdout.split()
        ok = (wrong.get("ok") is False and wrong.get("why") == "words" and same and right.get("ok") and nw != w and held and chk["ok"]
              and rec1 != rec0 and key_of(nw) == rec1 and key_of(w) != rec1 and st["recovery"] == "confirmed" and not st["renewing"] and pair[:1] == ["OK"])
        report("ID12", ok, f"other words: ok {wrong.get('ok')} ({wrong.get('why')}), nothing changed {same}; the right ones (spaces and capitals): ok {right.get('ok')}; new words, the OWNREC and the old words unchanged until checked {held}; checked: the OWNREC names the new words' key {key_of(nw) == rec1}, the old words stopped {key_of(w) != rec1}; this device's pairing passes {pair[:1] == ['OK']}")
    finally:
        c.close()
        e.close()


def id13():
    """skipped words: new ones made at once, without words, and then the OWNREC names them"""
    e, c = owner_engine()
    try:
        c.call("id.recovery.skip", {"warned": 2})
        r = c.call("id.recovery.renew")["r"]
        nw = c.call("id.recovery.show")["r"]["words"]
        c.call("id.recovery.check", {"at": [24, 1], "words": [nw[23], nw[0]]})
        st = c.call("id.get")["r"]["owner"]["recovery"]
        ok = r.get("ok") and len(nw) == 24 and key_of(nw) == ownrec(e) and st == "confirmed"
        report("ID13", ok, f"after a skip: new words without any {r.get('ok')}; checked: the OWNREC names them {key_of(nw) == ownrec(e)}; the state {st}")
    finally:
        c.close()
        e.close()


def id14():
    """a cancel, and a stop in the middle, leave the OWNREC and the old words as they were"""
    e, c, w = confirmed_engine()
    try:
        rec0 = ownrec(e)
        c.call("id.recovery.renew", {"words": w})
        c.call("id.recovery.cancel")
        after_cancel = ownrec(e) == rec0 and not c.call("id.get")["r"]["owner"]["renewing"]
        c.call("id.recovery.renew", {"words": w})
        c.close()
        e.quit()
        e.start()
        c = e.chan()
        st = c.call("id.get")["r"]["owner"]
        after_stop = ownrec(e) == rec0 and not st["renewing"] and st["recovery"] == "confirmed" and key_of(w) == rec0
        report("ID14", after_cancel and after_stop, f"cancelled: the OWNREC unchanged {after_cancel}; stopped in the middle: unchanged, still confirmed, the old words still its key {after_stop}")
    finally:
        c.close()
        e.close()


def id15():
    """the refusals: no words when they are confirmed, words when they were skipped, a second renewal, no owner"""
    e, c, w = confirmed_engine()
    try:
        none = c.call("id.recovery.renew")
        c.call("id.recovery.renew", {"words": w})
        busy = c.call("id.recovery.renew", {"words": w})
        c.call("id.recovery.cancel")
    finally:
        c.close()
        e.close()
    e, c = owner_engine()
    try:
        c.call("id.recovery.skip", {"warned": 2})
        extra = c.call("id.recovery.renew", {"words": w})
    finally:
        c.close()
        e.close()
    e = Engine().start()
    c = e.chan()
    try:
        docs = c.call("legal.get")["r"]["docs"]
        c.call("legal.agree", {"versions": {d["id"]: d["version"] for d in docs}})
        noowner = c.call("id.recovery.renew")
    finally:
        c.close()
        e.close()
    codes = [none.get("err", {}).get("key"), busy.get("err", {}).get("code"), extra.get("err", {}).get("key"), noowner.get("err", {}).get("code")]
    ok = codes == ["err.words_needed", "busy", "err.words_needed", "not_ready"]
    report("ID15", ok, f"confirmed without words, a second renewal, skipped with words, no owner: {codes}")


def id16():
    """P79 (program-spec 90.5): the removal's identity step, `dn-engine --data D --remove-identity`, after the owner's
    engine has ended. Linux with the keyring (run_linux.sh's DN_KEYS=keyring): every key file in form 'S' has its item
    cleared (the network's own loader can no longer read the owner's key), exit 0. Linux without it (the plain form):
    0 items, exit 0, the files untouched (the frame removes the folder). Windows: nothing to clear (DPAPI's keys are in
    their files), exit 0. macOS (P82c): the Keychain's form (DNK1K) cleared the same way; the suites run with file
    keys (run_mac.sh), so 0 items, exit 0; the Keychain's own case is run by hand in the owner's session (74)."""
    e, c = owner_engine()
    c.close()
    e.quit(10)                     # the engine ended; its folder kept until the case's end
    try:
        id16_after(e)
    finally:
        e.close()


def id16_after(e):
    kdir = os.path.join(e.data, "keys")
    sealed = [f for f in sorted(os.listdir(kdir)) if open(os.path.join(kdir, f), "rb").read(5) in (b"DNK1S", b"DNK1K")]
    before = {f: open(os.path.join(kdir, f), "rb").read() for f in os.listdir(kdir)}
    read_before = tool("keycheck.exe", keys(e, "owner.key")).returncode
    from engtest import EXE
    r = subprocess.run([EXE, "--data", e.data, "--remove-identity"], capture_output=True, text=True, timeout=60)
    said = r.stdout.strip()
    after = tool("keycheck.exe", keys(e, "owner.key"))
    same = {f: open(os.path.join(kdir, f), "rb").read() for f in os.listdir(kdir)} == before
    if WIN:
        ok = r.returncode == 0 and said.startswith("nothing to clear") and after.returncode == 0 and same
    elif sys.platform == "darwin":
        ok = r.returncode == 0 and not sealed and said == "0 Keychain items cleared" and after.returncode == 0 and same
    elif os.environ.get("DN_TEST_KEYS", "file") == "keyring":
        ok = (r.returncode == 0 and len(sealed) >= 2 and said == f"{len(sealed)} keyring items cleared" and read_before == 0
              and after.returncode == 3 and "keyring does not hold" in after.stderr and same)
    else:
        ok = r.returncode == 0 and not sealed and said == "0 keyring items cleared" and after.returncode == 0 and same
    report("ID16", ok, f"{len(sealed)} key files in the keyring's form; the engine said {said!r}, exit {r.returncode}; the owner's key read "
           f"before {read_before == 0}, after: exit {after.returncode} {after.stderr.strip()[:90]!r}; the key files byte for byte {same}")


def id16k():
    """P131 (program-spec 129, after 90.5 and 74; open item E.19 (c)): the Keychain's own case, on the Mac in the owner's desktop
    session alone (mac-prog.sh's word `keychain`: his own HOME and DN_TEST_KEYS=keychain, so the engine seals its keys
    in his login keychain as a release does). The keys are made in the form 'K' (DNK1K and the item's id), each item
    answers `security`'s look by its id (its attributes only: no secret asked, so no question), the engine read them
    back itself (its owner's step reads the device key), a program the item's access list does not name (keycheck,
    mt-id.h's reader) gets no secret and no question is shown, then `--remove-identity` clears every one ("N Keychain
    items cleared") and each is gone (`security` exit 44), the key files byte for byte as they were. Whatever the case
    made and did not clear is deleted by its own id at its end (never another item)."""
    if sys.platform != "darwin" or os.environ.get("DN_TEST_KEYS") != "keychain":
        print("ID16K NOT RUN: the Keychain's own case runs on the Mac through mac-prog.sh's word keychain (the owner's session)", flush=True)
        return
    from engtest import EXE

    def look(acct):
        return subprocess.run(["/usr/bin/security", "find-generic-password", "-s", "org.deepnile.key", "-a", acct],
                              capture_output=True, text=True, timeout=30).returncode

    accts, left = [], []
    try:
        e, c = owner_engine()
    except Exception as x:   # the owner's step refused: its seal or its read back failed
        report("ID16K", False, f"the owner's step: {str(x)[:200]}")
        return
    try:
        form = c.call("id.get")["r"]["device"]["keys"]
        c.close()
        e.quit(10)
        kdir = os.path.join(e.data, "keys")
        files = {f: open(os.path.join(kdir, f), "rb").read() for f in sorted(os.listdir(kdir))}
        sealed = sorted(f for f, b in files.items() if re.fullmatch(rb"DNK1K[0-9a-f]{32}\n", b))
        accts = [files[f][5:37].decode() for f in sealed]
        present = [look(a) for a in accts]
        try:   # mt-id.h's reader in a program the access list does not name: kSecUseAuthenticationUIFail, no question
            kc = subprocess.run([checker("keycheck"), keys(e, "owner.key")], capture_output=True, text=True, timeout=25)
            other = f"exit {kc.returncode} {kc.stderr.strip()[:90]!r}"
            other_ok = kc.returncode != 0
        except subprocess.TimeoutExpired:
            other, other_ok = "no answer in 25 s (a question on the screen)", False
        r = subprocess.run([EXE, "--data", e.data, "--remove-identity"], capture_output=True, text=True, timeout=60)
        said = r.stdout.strip()
        gone = [look(a) for a in accts]
        same = {f: open(os.path.join(kdir, f), "rb").read() for f in sorted(os.listdir(kdir))} == files
        ok = (form == "protected" and len(sealed) >= 2 and present == [0] * len(accts) and other_ok and r.returncode == 0
              and said == f"{len(sealed)} Keychain items cleared" and gone == [44] * len(accts) and same)
        report("ID16K", ok, f"the keys' form {form!r}; {len(sealed)} key files in the Keychain's form ({', '.join(sealed)}); "
               f"security's look before {present}; another program's read: {other}; the engine said {said!r}, exit "
               f"{r.returncode}; security's look after {gone}; the key files byte for byte {same}")
    finally:
        for a in accts:   # the case's own items alone, by their ids
            if look(a) == 0:
                subprocess.run(["/usr/bin/security", "delete-generic-password", "-s", "org.deepnile.key", "-a", a],
                               capture_output=True, timeout=30)
                left.append(a[:6])
        if left:
            print(f"ID16K left items deleted by security: {len(left)} ({', '.join(left)}…)", flush=True)
        e.close()


TESTS = {"ID2": id2, "ID3": id3, "ID4": id4, "ID9": id9, "ID10": id10, "ID11": id11, "ID12": id12, "ID13": id13, "ID14": id14, "ID15": id15, "ID16": id16,
         "ID16K": id16k}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
