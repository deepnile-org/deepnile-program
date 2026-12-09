// mt-card.h: the directory's card (docs\directory-spec.md section 4a; round 287; the proof's kind 2 and the network's
// minimums: plan 03's 03.3, its mt-card.h half, 17 Nov).
//
// A card says what a device offers, signed by the device's own key (the block layer's name for it, I23), with the
// proof that the key was paid for. This file makes, checks and reads cards; there is no network in it.
//   "DNC1" (4) | total length (u16) | fields: type (u8), length (u16), value | signature (64)
// Fields in rising order of type, each once at most: one content, one spelling (CARD-I3). Numbers little-endian.
// Checking never reads past the bytes given (CARD-I4), and nothing of a card that fails is kept (CARD-I2).
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>
#if __has_include("../mt-block/mt-id.h")
#include "../mt-block/mt-id.h"
#else
#include "mt-id.h"   // (mt-node's flat package for the Mac carries it beside mt-node.cpp: v9.3j includes this file)
#endif

namespace mtcard {

enum : uint8_t { F_KEY = 1, F_LINK = 2, F_PROOF = 3, F_SEQ = 4, F_TIME = 5, F_BLOCK = 6, F_KIND = 7, F_MEASURED = 8, F_ROOM = 9, F_WHERE = 10,
                 F_ADDRS = 11, F_NEXT = 12, F_OWNER = 13, F_RELAY = 14, F_VERSION = 15 };
static const uint8_t F_SRELAYS = 17;   // v9.3k (link-path-spec 19a): the strangers' relays (16 is plan 03.8's F_LINE, not built yet)
static const uint8_t F_LINE = 16;      // plan 03.8 (directory-spec 4a; built by plan 05.3, member-offer-spec 16): flags (u8: bit 0 metered) | the day's commitment, MB rounded down to a power of two (u32); 5 bytes
static const uint8_t F_COMMIT = 19;    // plan 05.2 (member-offer-spec 13): the member's commitment, 8 bytes: places (u8) | state (u8: 0 OFFERED, 1 COMMITTED, 2 LOWERING) | notice s (u16) | since (u32, unix s); 19 because 18 is the door port (v9.5a)
static const uint8_t F_PORT = 18;      // 03.2 (directory-spec 10.2): the door port a dialer names in `dial CARD PORT` (u16; mt-node's published card)
static const uint8_t F_DISK = 20;      // the audit's finding 10 (member-offer-spec 17; directory-spec 15.1): parts on disk, n x (field 6's identity (24) | load seconds u16), n 1-8
static const uint8_t F_STORE = 21;     // round 974 (link-spec 15b; directory-spec 4a): the store door, the port a dialer names in `dial CARD store` (u16, never 0; mt-node's published card while its program holds a `store-port`). A reader before round 974 keeps it as a type it does not know (parse() below takes every type in rising order)
static const size_t CARD_MAX = 1200;      // one packet
static const uint32_t TTL_MAX = 3600;     // seconds (plan 03.7, directory-spec 5b, M4: liveness is SWIM's, content the card's: an hour, re-issued every 30 min; was 300)
static const uint64_t SKEW_S = 120;       // a card issued this far ahead of our clock is still taken
// ---- 03.3 (directory-spec 4a; decisions 104 (2) and 107 (1)): the network's minimums, here and nowhere else. The proof
// is a flood brake, not the Sybil defence (that is age, checked work and spread over networks: DIR-I30). Kind 1 (BLAKE2b)
// is the lab's and the tests' only (each program's own test switches set a kind of 1: mt-node's --dir-kind, mt-block's
// MT_BLOCK_CARD_D and MT_BLOCK_CARD_DMIN). A raise is a new D_MIN_NET in a program version, both taken for 30 days.
static const int D_KIND_NET = 2;          // the least kind the network takes
static const int D_MIN_NET = 14;          // kind 2's d for a member's card (field 6): ~8 minutes of one core here (mt-card rate2)
static const int D_OBS_NET = 5;           // kind 2's d for an observer card (no field 6: the day identity): ~1 s here
static const uint32_t PROOF2_BLOCKS = 65536;                        // Argon2id's memory in blocks of 1 KiB: 64 MiB (not 64)
static const size_t PROOF2_WORK = (size_t) PROOF2_BLOCKS * 1024;    // the work area one kind-2 hash needs: never on the stack

struct Card { std::map<uint8_t, std::string> f; };   // its fields by type (a map: rising order, each once)

inline void put(std::string & s, uint64_t v, int n) { for (int i = 0; i < n; i++) s.push_back((char) (v >> (8 * i))); }
inline uint64_t get(const std::string & s, size_t o, int n) { uint64_t v = 0; for (int i = 0; i < n; i++) v |= (uint64_t) (uint8_t) s[o + i] << (8 * i); return v; }
inline bool has(const Card & c, uint8_t t) { return c.f.count(t) != 0; }
inline const std::string & fld(const Card & c, uint8_t t) { static const std::string none; auto it = c.f.find(t); return it == c.f.end() ? none : it->second; }

// ---- the identity's cost (D-R4): BLAKE2b-256("DNILE-ID1" | key | nonce) starts with d zero bits
inline int zero_bits(const uint8_t h[32]) { int n = 0; for (int i = 0; i < 32; i++) { if (h[i] == 0) { n += 8; continue; } for (int b = 7; b >= 0 && !((h[i] >> b) & 1); b--) n++; break; } return n; }
inline void proof_hash(uint8_t h[32], const uint8_t key[32], const uint8_t nonce[8]) {
    uint8_t m[9 + 32 + 8]; memcpy(m, "DNILE-ID1", 9); memcpy(m + 9, key, 32); memcpy(m + 41, nonce, 8); crypto_blake2b(h, 32, m, sizeof m);
}
inline bool proof_ok(const uint8_t key[32], const uint8_t nonce[8], int d) { uint8_t h[32]; proof_hash(h, key, nonce); return d >= 0 && d <= 255 && zero_bits(h) >= d; }
inline uint64_t proof_make(const uint8_t key[32], int d, uint8_t nonce[8], uint64_t start = 0) {   // -> the number of tries
    for (uint64_t n = start;; n++) { for (int i = 0; i < 8; i++) nonce[i] = (uint8_t) (n >> (8 * i)); if (proof_ok(key, nonce, d)) return n - start + 1; }
}
// ---- 03.3: kind 2, memory-hard (decision 104 (2)): h = Argon2id(pass = key (32) | nonce (8), salt = "DNILE-ID2" and 7 zero
// bytes, 65,536 blocks of 1 KiB, 1 pass, 1 lane, no key, no ad, 32 bytes out) starts with d zero bits. One hash is one
// Argon2id: 32 ms and 64 MiB on this PC (mt-card rate2), so a checker remembers the keys it proved (mt-node's proven set) and runs one at a time.
// work: PROOF2_WORK bytes the caller owns; nullptr: one area for the whole process, made at the first use (its caller
// promises that one thread at a time uses it: mt-card's tool, mt-block's head loop)
inline void * work2_shared() { struct W { uint8_t * p = nullptr; ~W() { free(p); } }; static W w; if (!w.p) w.p = (uint8_t *) malloc(PROOF2_WORK); return w.p; }
inline void proof2_hash(uint8_t h[32], const uint8_t key[32], const uint8_t nonce[8], void * work) {
    uint8_t pass[40], salt[16] = { 0 }; memcpy(pass, key, 32); memcpy(pass + 32, nonce, 8); memcpy(salt, "DNILE-ID2", 9);
    crypto_argon2_config cf; cf.algorithm = CRYPTO_ARGON2_ID; cf.nb_blocks = PROOF2_BLOCKS; cf.nb_passes = 1; cf.nb_lanes = 1;
    crypto_argon2_inputs in; in.pass = pass; in.salt = salt; in.pass_size = 40; in.salt_size = 16;
    crypto_argon2(h, 32, work, cf, in, crypto_argon2_no_extras);
}
inline bool proof2_ok(const uint8_t key[32], const uint8_t nonce[8], int d, void * work = nullptr) {
    if (d < 0 || d > 255) return false;
    if (!work) work = work2_shared(); if (!work) return false;
    uint8_t h[32]; proof2_hash(h, key, nonce, work); return zero_bits(h) >= d;
}
inline uint64_t proof2_make(const uint8_t key[32], int d, uint8_t nonce[8], void * work = nullptr, uint64_t start = 0) {   // one thread (mt-card's proof2 uses them all)
    for (uint64_t n = start;; n++) { for (int i = 0; i < 8; i++) nonce[i] = (uint8_t) (n >> (8 * i)); if (proof2_ok(key, nonce, d, work)) return n - start + 1; }
}
// the proof field (F_PROOF), one spelling for each kind: kind 1 nonce (8) | d (1); kind 2 nonce (8) | d (1) | 2 (1)
inline int proof_kind(const std::string & pf) { return pf.size() == 9 ? 1 : (pf.size() == 10 && (uint8_t) pf[9] == 2) ? 2 : 0; }   // 0: no kind this version knows
inline int proof_d(const std::string & pf) { return pf.size() >= 9 ? (int) (uint8_t) pf[8] : -1; }
inline std::string proof_field(const uint8_t nonce[8], int d, int kind) { std::string f((const char *) nonce, 8); f.push_back((char) d); if (kind == 2) f.push_back((char) 2); return f; }
inline bool proof_field_ok(const uint8_t key[32], const std::string & pf, void * work = nullptr) {   // the hash itself (kind 2: one Argon2id)
    const int k = proof_kind(pf);
    return k == 1 ? proof_ok(key, (const uint8_t *) pf.data(), proof_d(pf)) : k == 2 ? proof2_ok(key, (const uint8_t *) pf.data(), proof_d(pf), work) : false;
}

// ---- making
inline std::string body(const Card & c) {   // everything before the signature
    std::string b = "DNC1"; put(b, 0, 2);
    for (auto & kv : c.f) { b.push_back((char) kv.first); put(b, kv.second.size(), 2); b += kv.second; }
    const size_t total = b.size() + 64; b[4] = (char) (total & 255); b[5] = (char) (total >> 8);
    return b;
}
inline std::string seal(const Card & c, const mtid::DevKey & k) {   // the card as it travels (the key field must be k's)
    std::string b = body(c); uint8_t sig[64]; mtid::ed25519_sign(sig, k.sk, k.pk, "DNILE-CARD1" + b); b.append((const char *) sig, 64); return b;
}
inline std::string owner_field(const mtid::DevKey & owner, const uint8_t device_key[32]) {   // field 13 (decision 88)
    uint8_t sig[64]; mtid::ed25519_sign(sig, owner.sk, owner.pk, std::string("DNILE-OWN1") + std::string((const char *) device_key, 32));
    return std::string((const char *) owner.pk, 32) + std::string((const char *) sig, 64);
}

// ---- checking, step 1: the structure. Returns "" or why not; c is empty unless "".
inline std::string parse(const std::string & w, Card & c) {
    c.f.clear();
    auto bad = [&](const char * why) { c.f.clear(); return std::string(why); };
    if (w.size() < 6 + 64) return bad("too short to be a card");
    if (w.size() > CARD_MAX) return bad("longer than 1200 bytes");
    if (memcmp(w.data(), "DNC1", 4) != 0) return bad("not a card (its first bytes)");
    if (get(w, 4, 2) != w.size()) return bad("its length field is not its length");
    size_t o = 6; const size_t end = w.size() - 64; int last = 0;
    while (o < end) {
        if (end - o < 3) return bad("a field cut short");
        const uint8_t t = (uint8_t) w[o]; const size_t n = (size_t) get(w, o + 1, 2); o += 3;
        if (t == 0) return bad("a field of type 0");
        if ((int) t <= last) return bad("fields out of order, or one twice");
        if (n > end - o) return bad("a field longer than the card");
        c.f[t] = w.substr(o, n); o += n; last = t;
    }
    for (uint8_t r : { F_KEY, F_PROOF, F_SEQ, F_TIME }) if (!has(c, r)) return bad("a required field is missing");
    static const struct { uint8_t t; size_t n; } fixed[] = { { F_KEY, 32 }, { F_LINK, 32 }, { F_SEQ, 8 }, { F_TIME, 12 }, { F_BLOCK, 24 }, { F_MEASURED, 12 },
                                                             { F_ROOM, 2 }, { F_WHERE, 8 }, { F_OWNER, 96 }, { F_RELAY, 4 }, { F_VERSION, 4 } };
    for (auto & x : fixed) if (has(c, x.t) && fld(c, x.t).size() != x.n) return bad("a field of the wrong size");
    {   // 03.3: the proof, 9 bytes (kind 1) or 10 ending in 2 (kind 2): one spelling (CARD-I3)
        const std::string & pf = fld(c, F_PROOF);
        if (pf.size() != 9 && pf.size() != 10) return bad("a field of the wrong size");
        if (proof_kind(pf) == 0) return bad("a proof of a kind this version does not know");
    }
    if (has(c, F_PORT) && fld(c, F_PORT).size() != 2) return bad("a field of the wrong size");   // 03.2: field 18, the door port
    if (has(c, F_COMMIT) && fld(c, F_COMMIT).size() != 8) return bad("a field of the wrong size");   // plan 05.2: field 19, the commitment
    if (has(c, F_LINE) && fld(c, F_LINE).size() != 5) return bad("a field of the wrong size");   // plan 03.8 / 05.3: field 16, the line (sizes fixed at the first network version: m11)
    if (has(c, F_DISK)) {   // the audit's finding 10 (directory-spec 15.1): 26 x n, n 1-8; each entry's model not all zero bytes, its first layer at most its last
        const std::string & v = fld(c, F_DISK); if (v.empty() || v.size() % 26 != 0 || v.size() / 26 > 8) return bad("the parts on disk: not whole entries of 26 bytes, none, or more than 8");
        for (size_t q = 0; q < v.size(); q += 26) if (v.compare(q, 16, std::string(16, '\0')) == 0 || get(v, q + 16, 2) > get(v, q + 18, 2)) return bad("a part on disk with no model, or its first layer after its last");
    }
    if (fld(c, F_KIND).size() > 180) return bad("a kind longer than 180 bytes");   // plan 05.2: 180 (was 200), the room fields 16, 18 and 19 need inside 1,200 bytes
    if (has(c, F_ADDRS)) {
        const std::string & a = fld(c, F_ADDRS); size_t p = 0; int n = 0;
        while (p < a.size()) { const uint8_t fam = (uint8_t) a[p]; const size_t one = fam == 4 ? 7 : fam == 6 ? 19 : 0; if (one == 0 || one > a.size() - p) return bad("an address that is not IPv4 or IPv6, or cut short"); p += one; n++; }
        if (n > 8) return bad("more than 8 addresses");
    }
    if (fld(c, F_NEXT).size() % 34 != 0 || fld(c, F_NEXT).size() > 8 * 34) return bad("the next-block list: not whole entries, or more than 8");
    if (has(c, F_SRELAYS)) {   // v9.3k (link-path-spec 19a): family (4 or 6), address, port, the relay's link key (32); 1 to 4 of them
        const std::string & a = fld(c, F_SRELAYS); size_t p = 0; int n = 0;
        while (p < a.size()) { const uint8_t fam = (uint8_t) a[p]; const size_t one = fam == 4 ? 39 : fam == 6 ? 51 : 0; if (one == 0 || one > a.size() - p) return bad("the strangers' relays: not whole entries"); p += one; n++; }
        if (n < 1 || n > 4) return bad("the strangers' relays: none, or more than 4");
    }
    if (get(fld(c, F_TIME), 8, 4) > TTL_MAX) return bad("a time to live over 3600 s");
    return "";
}

// ---- checking, steps 1 to 4 (step 5, the sequence, is the holder's: newer() below). now: unix seconds.
// 03.3: the cheap steps first: the structure, the proof's kind and d against the minimums, the signature, the owner's,
// the time; then the proof's hash (kind 2: one Argon2id). check_but_proof stops before the hash: for a checker that keeps
// the keys it proved (mt-node's proven set) and runs the hash itself, one at a time. kind_min 1: both kinds taken (the
// lab's and mt-block's calls as before); the network's is D_KIND_NET. d_min_for(c): a member's card or an observer's.
inline int d_min_for(const Card & c) { return has(c, F_BLOCK) ? D_MIN_NET : D_OBS_NET; }
inline std::string check_but_proof(const std::string & w, Card & c, int d_min, uint64_t now, int kind_min = 1) {
    std::string e = parse(w, c); if (!e.empty()) return e;
    auto bad = [&](const char * why) { c.f.clear(); return std::string(why); };
    const uint8_t * key = (const uint8_t *) fld(c, F_KEY).data(); const std::string & pr = fld(c, F_PROOF);
    if (proof_kind(pr) < kind_min) return bad("its proof is of a kind the network no longer takes");
    if (proof_d(pr) < d_min) return bad("its proof is weaker than the network asks");
    if (!mtid::ed25519_verify((const uint8_t *) w.data() + w.size() - 64, key, "DNILE-CARD1" + w.substr(0, w.size() - 64))) return bad("its signature is wrong");
    if (has(c, F_OWNER)) {
        const std::string & ow = fld(c, F_OWNER);
        if (!mtid::ed25519_verify((const uint8_t *) ow.data() + 32, (const uint8_t *) ow.data(), std::string("DNILE-OWN1") + fld(c, F_KEY))) return bad("the owner's signature is wrong");
    }
    const uint64_t issued = get(fld(c, F_TIME), 0, 8), ttl = get(fld(c, F_TIME), 8, 4);
    if (issued > now + SKEW_S) return bad("issued in the future (a clock is wrong: its, or ours)");
    if (now >= issued + ttl) return bad("expired");
    return "";
}
inline std::string check(const std::string & w, Card & c, int d_min, uint64_t now, int kind_min = 1, void * work = nullptr) {
    std::string e = check_but_proof(w, c, d_min, now, kind_min); if (!e.empty()) return e;
    if (!proof_field_ok((const uint8_t *) fld(c, F_KEY).data(), fld(c, F_PROOF), work)) { c.f.clear(); return "its proof is false"; }
    return "";
}

// ---- step 5: a card against the one held for its key. 1: newer (it replaces); 0: the same card again; -1: older;
// -2: another card with the same number (the key signed two: both are dropped, both kept as evidence)
inline int newer(const std::string & w_new, const Card & c_new, const std::string & w_held, const Card & c_held) {
    const uint64_t a = get(fld(c_new, F_SEQ), 0, 8), b = get(fld(c_held, F_SEQ), 0, 8);
    if (a > b) return 1;
    if (a < b) return -1;
    return w_new == w_held ? 0 : -2;
}

// ---- 03.3 (directory-spec 3a.4): the evidence of a key that signed twice ("TWICE"):
//   "DNTW1" (5) | card A's length (u16) | card A | card B's length (u16) | card B
// Valid when both cards pass steps 1-3 (the structure; the proof's kind and d at the minimums given, and its hash unless
// `hash` is false: a checker with its own proven set; the signature and the owner's), name one key, carry one sequence and
// one field 6 (both present: only a member's card makes a TWICE), and differ in a byte. Time is not checked.
static const size_t TWICE_MAX = 5 + 2 * (2 + CARD_MAX);
inline std::string twice_make(const std::string & a, const std::string & b) {
    if (a.size() > CARD_MAX || b.size() > CARD_MAX) return std::string();
    std::string e = "DNTW1"; put(e, a.size(), 2); e += a; put(e, b.size(), 2); e += b; return e;
}
inline std::string twice_cards(const std::string & ev, std::string & a, std::string & b) {   // its two cards' bytes, or why not
    if (ev.size() < 9 || ev.size() > TWICE_MAX || ev.compare(0, 5, "DNTW1") != 0) return "not a TWICE (its first bytes or its size)";
    const size_t na = (size_t) get(ev, 5, 2); if (na > CARD_MAX || 7 + na + 2 > ev.size()) return "a TWICE cut short";
    const size_t nb = (size_t) get(ev, 7 + na, 2); if (nb > CARD_MAX || 9 + na + nb != ev.size()) return "a TWICE cut short, or with bytes after its second card";
    a = ev.substr(7, na); b = ev.substr(9 + na, nb); return "";
}
inline std::string twice_one(const std::string & w, Card & c, int d_min, int kind_min, void * work, bool hash) {   // steps 1-3 of one card, no time
    std::string e = parse(w, c); if (!e.empty()) return e;
    auto bad = [&](const char * why) { c.f.clear(); return std::string(why); };
    const uint8_t * key = (const uint8_t *) fld(c, F_KEY).data(); const std::string & pr = fld(c, F_PROOF);
    if (proof_kind(pr) < kind_min) return bad("its proof is of a kind the network no longer takes");
    if (proof_d(pr) < d_min) return bad("its proof is weaker than the network asks");
    if (!mtid::ed25519_verify((const uint8_t *) w.data() + w.size() - 64, key, "DNILE-CARD1" + w.substr(0, w.size() - 64))) return bad("its signature is wrong");
    if (has(c, F_OWNER)) { const std::string & ow = fld(c, F_OWNER);
        if (!mtid::ed25519_verify((const uint8_t *) ow.data() + 32, (const uint8_t *) ow.data(), std::string("DNILE-OWN1") + fld(c, F_KEY))) return bad("the owner's signature is wrong"); }
    if (hash && !proof_field_ok(key, pr, work)) return bad("its proof is false");
    return "";
}
inline std::string twice_check(const std::string & ev, std::string & key_out, int d_min = 0, int kind_min = 1, void * work = nullptr, bool hash = true) {
    key_out.clear(); std::string a, b; std::string e = twice_cards(ev, a, b); if (!e.empty()) return e;
    if (a == b) return "its two cards are the same bytes";
    Card ca, cb; e = twice_one(a, ca, d_min, kind_min, work, hash); if (!e.empty()) return "card A: " + e;
    e = twice_one(b, cb, d_min, kind_min, work, hash); if (!e.empty()) return "card B: " + e;
    if (fld(ca, F_KEY) != fld(cb, F_KEY)) return "its two cards are of two keys";
    if (fld(ca, F_SEQ) != fld(cb, F_SEQ)) return "its two cards carry two sequences";
    if (!has(ca, F_BLOCK) || !has(cb, F_BLOCK)) return "a card without a block (only a member's cards make a TWICE)";
    if (fld(ca, F_BLOCK) != fld(cb, F_BLOCK)) return "its two cards are not of the same block";
    key_out = fld(ca, F_KEY); return "";
}

// ---- 03.11 (directory-spec 3b): the owner key. "Own" is proven inside the sealed session, never in the card, and never to
// another owner's device (decision 104 (3)); every message is bytes in, "" or why not out. Each signature covers a domain
// string and every byte before it. Numbers little-endian.
//   OWNREC  "DNOK1" | owner (32) | recovery public key (32) | made (u64) | sig (64) by the owner        141
//   OWNASK  "DNOA1" | device (32) | sig (64) by the device over "DNILE-OWNASK1" | owner                101
//   REVOKE  "DNOR1" | owner (32) | device (32) | from (u64) | sig (64) by the owner                    141
//   SUCCEED "DNOS1" | old owner (32) | new owner (32) | time (u64) | sig (64) by the recovery key       141
//   OWNQ    "DNOQ1" | nonce (16) | AEAD(k, nonce 0, head device (32) | head field 13 (96) | revokes (16) | sig (64) by the
//           head device over "DNILE-OWNQ1" | nonce | the member's link key) (224)                      245
//   OWNP    "DNOP1" | AEAD(k, nonce 1, member field 13 (96) | revokes (16) | sig (64) by the member device over
//           "DNILE-OWNP1" | nonce | the head's link key) (192); else "DNOP1" and 192 random bytes        197
//   k = BLAKE2b-256("DNILE-OWNK1" | the owner key | nonce): only a device of the same owner opens it (DIR-I33)
static const size_t OWNREC_B = 141, OWNASK_B = 101, REVOKE_B = 141, SUCCEED_B = 141, OWNQ_B = 245, OWNP_B = 197, OWNF_B = 96;
inline std::string own_sig(const mtid::DevKey & k, const char * domain, const std::string & body) { uint8_t s[64]; mtid::ed25519_sign(s, k.sk, k.pk, std::string(domain) + body); return std::string((const char *) s, 64); }
inline bool own_ok(const std::string & key32, const char * domain, const std::string & body, const std::string & sig64) {
    return key32.size() == 32 && sig64.size() == 64 && mtid::ed25519_verify((const uint8_t *) sig64.data(), (const uint8_t *) key32.data(), std::string(domain) + body); }
inline std::string owner_field_check(const std::string & f13, const std::string & device32, std::string & owner_out) {   // field 13: the owner's signature over the device key
    owner_out.clear(); if (f13.size() != OWNF_B || device32.size() != 32) return "an owner field of the wrong size";
    if (!own_ok(f13.substr(0, 32), "DNILE-OWN1", device32, f13.substr(32, 64))) return "the owner's signature over this device key is wrong";
    owner_out = f13.substr(0, 32); return "";
}
inline std::string ownrec_make(const mtid::DevKey & owner, const uint8_t rec_pk[32], uint64_t made) {
    std::string b = "DNOK1"; b.append((const char *) owner.pk, 32); b.append((const char *) rec_pk, 32); put(b, made, 8); return b + own_sig(owner, "DNILE-OWNREC1", b); }
inline std::string ownrec_check(const std::string & r, std::string & owner_out, std::string & rec_out) {
    owner_out.clear(); rec_out.clear(); if (r.size() != OWNREC_B || r.compare(0, 5, "DNOK1") != 0) return "not an OWNREC";
    if (!own_ok(r.substr(5, 32), "DNILE-OWNREC1", r.substr(0, 77), r.substr(77))) return "the OWNREC's signature is wrong";
    owner_out = r.substr(5, 32); rec_out = r.substr(37, 32); return "";
}
inline std::string ownask_make(const mtid::DevKey & device, const std::string & owner32) { std::string b = "DNOA1"; b.append((const char *) device.pk, 32); return b + own_sig(device, "DNILE-OWNASK1", owner32); }
inline std::string ownask_check(const std::string & a, const std::string & owner32, std::string & device_out) {
    device_out.clear(); if (a.size() != OWNASK_B || a.compare(0, 5, "DNOA1") != 0) return "not an OWNASK";
    if (!own_ok(a.substr(5, 32), "DNILE-OWNASK1", owner32, a.substr(37))) return "the OWNASK's signature is wrong (or it asks another owner)";
    device_out = a.substr(5, 32); return "";
}
inline std::string revoke_make(const mtid::DevKey & owner, const std::string & device32, uint64_t from) {
    std::string b = "DNOR1"; b.append((const char *) owner.pk, 32); b += device32; put(b, from, 8); return b + own_sig(owner, "DNILE-REVOKE1", b); }
inline std::string revoke_check(const std::string & r, std::string & owner_out, std::string & device_out, uint64_t & from_out) {
    owner_out.clear(); device_out.clear(); from_out = 0; if (r.size() != REVOKE_B || r.compare(0, 5, "DNOR1") != 0) return "not a REVOKE";
    if (!own_ok(r.substr(5, 32), "DNILE-REVOKE1", r.substr(0, 77), r.substr(77))) return "the REVOKE's signature is wrong";
    owner_out = r.substr(5, 32); device_out = r.substr(37, 32); from_out = get(r, 69, 8); return "";
}
inline std::string revokes_hash(std::vector<std::string> list) {   // BLAKE2b-128 of the sorted REVOKEs (m12): two devices with the same list, the same hash
    std::sort(list.begin(), list.end()); list.erase(std::unique(list.begin(), list.end()), list.end()); std::string m; for (auto & r : list) m += r;
    uint8_t h[16]; crypto_blake2b(h, 16, (const uint8_t *) m.data(), m.size()); return std::string((const char *) h, 16);
}
inline std::string succeed_make(const mtid::DevKey & recovery, const std::string & old32, const std::string & new32, uint64_t t) {
    std::string b = "DNOS1"; b += old32; b += new32; put(b, t, 8); return b + own_sig(recovery, "DNILE-SUCCEED1", b); }
inline std::string succeed_check(const std::string & s, const std::string & ownrec, std::string & new_out, uint64_t & t_out) {   // against the old owner's OWNREC (its recovery key)
    new_out.clear(); t_out = 0; std::string ow, rec; const std::string e = ownrec_check(ownrec, ow, rec); if (!e.empty()) return e;
    if (s.size() != SUCCEED_B || s.compare(0, 5, "DNOS1") != 0) return "not a SUCCEED";
    if (s.compare(5, 32, ow) != 0) return "the SUCCEED names another old owner than the OWNREC's";
    if (!own_ok(rec, "DNILE-SUCCEED1", s.substr(0, 77), s.substr(77))) return "the SUCCEED is not signed by the OWNREC's recovery key";
    new_out = s.substr(37, 32); t_out = get(s, 69, 8); return "";
}
inline void own_k(uint8_t k[32], const std::string & owner32, const std::string & nonce16) {
    const std::string m = "DNILE-OWNK1" + owner32 + nonce16; crypto_blake2b(k, 32, (const uint8_t *) m.data(), m.size()); }
inline std::string ownq_make(const mtid::DevKey & head_dev, const std::string & head_f13, const std::string & revokes16, const std::string & member_link32, const std::string & nonce16) {
    if (head_f13.size() != OWNF_B || revokes16.size() != 16 || member_link32.size() != 32 || nonce16.size() != 16) return std::string();
    std::string p((const char *) head_dev.pk, 32); p += head_f13; p += revokes16; p += own_sig(head_dev, "DNILE-OWNQ1", nonce16 + member_link32);
    uint8_t k[32], n24[24] = { 0 }; own_k(k, head_f13.substr(0, 32), nonce16); std::string c(p.size(), '\0'); uint8_t mac[16]; const std::string ad = "DNOQ1" + nonce16;
    crypto_aead_lock((uint8_t *) &c[0], mac, k, n24, (const uint8_t *) ad.data(), ad.size(), (const uint8_t *) p.data(), p.size()); crypto_wipe(k, 32);
    return ad + c + std::string((const char *) mac, 16);
}
inline std::string ownq_open(const std::string & q, const std::string & my_owner32, const std::string & my_link32, std::string & head_dev_out, std::string & revokes_out, std::string & nonce_out) {
    head_dev_out.clear(); revokes_out.clear(); nonce_out.clear(); if (q.size() != OWNQ_B || q.compare(0, 5, "DNOQ1") != 0) return "not an OWNQ";
    const std::string nonce = q.substr(5, 16), ad = q.substr(0, 21); uint8_t k[32], n24[24] = { 0 }; own_k(k, my_owner32, nonce); std::string p(208, '\0');
    const int r = crypto_aead_unlock((uint8_t *) &p[0], (const uint8_t *) q.data() + 21 + 208, k, n24, (const uint8_t *) ad.data(), ad.size(), (const uint8_t *) q.data() + 21, 208); crypto_wipe(k, 32);
    if (r != 0) return "it does not open (another owner, or none)";
    const std::string hd = p.substr(0, 32), f13 = p.substr(32, 96); std::string ow;
    if (!owner_field_check(f13, hd, ow).empty() || ow != my_owner32) return "the head's owner field is not by this owner over its device key";
    if (!own_ok(hd, "DNILE-OWNQ1", nonce + my_link32, p.substr(144, 64))) return "the head's signature is wrong (or bound to another member)";
    head_dev_out = hd; revokes_out = p.substr(128, 16); nonce_out = nonce; return "";
}
inline std::string ownp_make(const mtid::DevKey & member_dev, const std::string & member_f13, const std::string & revokes16, const std::string & nonce16, const std::string & head_link32) {
    if (member_f13.size() != OWNF_B || revokes16.size() != 16 || nonce16.size() != 16 || head_link32.size() != 32) return std::string();
    std::string p = member_f13 + revokes16 + own_sig(member_dev, "DNILE-OWNP1", nonce16 + head_link32);
    uint8_t k[32], n24[24] = { 1 }; own_k(k, member_f13.substr(0, 32), nonce16); std::string c(p.size(), '\0'); uint8_t mac[16]; const std::string ad = "DNOP1";
    crypto_aead_lock((uint8_t *) &c[0], mac, k, n24, (const uint8_t *) ad.data(), ad.size(), (const uint8_t *) p.data(), p.size()); crypto_wipe(k, 32);
    return ad + c + std::string((const char *) mac, 16);
}
inline std::string ownp_decoy() { std::string d = "DNOP1"; d.resize(OWNP_B, '\0'); mtid::os_random((uint8_t *) &d[5], OWNP_B - 5); return d; }   // every other case: the same length (DIR-I33)
inline std::string ownp_open(const std::string & a, const std::string & my_owner32, const std::string & nonce16, const std::string & my_link32, const std::string & member_dev32, std::string & revokes_out) {
    revokes_out.clear(); if (a.size() != OWNP_B || a.compare(0, 5, "DNOP1") != 0) return "not an OWNP";
    uint8_t k[32], n24[24] = { 1 }; own_k(k, my_owner32, nonce16); std::string p(176, '\0');
    const int r = crypto_aead_unlock((uint8_t *) &p[0], (const uint8_t *) a.data() + 5 + 176, k, n24, (const uint8_t *) a.data(), 5, (const uint8_t *) a.data() + 5, 176); crypto_wipe(k, 32);
    if (r != 0) return "it does not open (not own, or a decoy)";
    std::string ow; if (!owner_field_check(p.substr(0, 96), member_dev32, ow).empty() || ow != my_owner32) return "the member's owner field is not by this owner over its device key";
    if (!own_ok(member_dev32, "DNILE-OWNP1", nonce16 + my_link32, p.substr(112, 64))) return "the member's signature is wrong (or bound to another session)";
    revokes_out = p.substr(96, 16); return "";
}

// ---- directory-spec 3b.9 (mt-node v9.8m): every computer of an owner knows the others. The owner's node signs one record a
// computer (DEVREC); a removed computer that learnt its REVOKE says so once, signed by its own key (GONE). Numbers little-endian.
//   DEVREC  "DNOD1" | owner (32) | device (32) | seq (u32) | since (u64) | flags (u8) | name length (u8) | name | system length (u8) |
//           system | sig (64) by the owner over "DNILE-DEVREC1" | every byte before it                       148-244
//   GONE    a REVOKE (141) | sig (64) by the revoked device's key over "DNILE-OWNGONE1" | that REVOKE          205
//   devs    BLAKE2b-128 over, in device-key order, each DEVREC's device | seq (u32), then each GONE's 0xFF | device
// flags: bit 0 "home" (the device whose node holds the owner key); every other bit 0. name: 0 to 64 bytes, system: 0 to 32, each
// valid UTF-8 with no byte under 0x20 and no 0x7F (ODV-I1: a record of another form is refused whole)
static const size_t DEVREC_MIN_B = 148, DEVREC_MAX_B = 244, DEVREC_NAME_MAX = 64, DEVREC_SYS_MAX = 32, GONE_B = REVOKE_B + 64;
static const uint8_t DEVREC_HOME = 1;
inline size_t utf8_whole(const std::string & s, size_t max) {   // the length of s's longest prefix of whole, well-formed UTF-8 characters within max bytes (RFC 3629: no overlong form, no surrogate, U+10FFFF at most)
    size_t i = 0;
    while (i < s.size()) {
        const unsigned char c = (unsigned char) s[i]; const size_t n = c < 0x80 ? 0 : c >= 0xc2 && c <= 0xdf ? 1 : c >= 0xe0 && c <= 0xef ? 2 : c >= 0xf0 && c <= 0xf4 ? 3 : 9;
        if (n == 9 || i + n >= s.size() + (n == 0 ? 1 : 0) || i + n + 1 > max) break;
        uint32_t cp = n == 0 ? c : c & (n == 1 ? 0x1f : n == 2 ? 0x0f : 0x07); bool ok = true;
        for (size_t k = 1; k <= n; k++) { const unsigned char d = (unsigned char) s[i + k]; if ((d & 0xc0) != 0x80) { ok = false; break; } cp = cp << 6 | (d & 0x3f); }
        if (!ok || (n == 2 && cp < 0x800) || (n == 3 && (cp < 0x10000 || cp > 0x10ffff)) || (cp >= 0xd800 && cp <= 0xdfff)) break;
        i += n + 1;
    }
    return i;
}
inline bool devrec_text_ok(const std::string & s, size_t max);
inline bool utf8_text_ok(const std::string & s, size_t max) { return devrec_text_ok(s, max); }   // (3b.10: an FRLAB's name by a DEVREC's rule)
inline bool devrec_text_ok(const std::string & s, size_t max) {   // a DEVREC's name or system: its form
    if (s.size() > max || utf8_whole(s, max) != s.size()) return false;
    for (const unsigned char ch : s) if (ch < 0x20 || ch == 0x7f) return false;
    return true;
}
inline std::string devrec_text_fit(std::string s, size_t max) {   // what a record carries of a name the owner approved: a control byte a space, cut at the last whole character within the limit (the record is always made)
    for (auto & ch : s) if ((unsigned char) ch < 0x20 || (unsigned char) ch == 0x7f) ch = ' ';
    return s.substr(0, utf8_whole(s, max));
}
inline std::string devrec_make(const mtid::DevKey & owner, const std::string & device32, uint32_t seq, uint64_t since, uint8_t flags, const std::string & name, const std::string & system) {   // "" when its form is wrong
    if (device32.size() != 32 || seq == 0 || (flags & ~DEVREC_HOME) || !devrec_text_ok(name, DEVREC_NAME_MAX) || !devrec_text_ok(system, DEVREC_SYS_MAX)) return std::string();
    std::string b = "DNOD1"; b.append((const char *) owner.pk, 32); b += device32; put(b, seq, 4); put(b, since, 8); b.push_back((char) flags);
    b.push_back((char) name.size()); b += name; b.push_back((char) system.size()); b += system; return b + own_sig(owner, "DNILE-DEVREC1", b);
}
struct DevRec { std::string owner, device, name, system; uint32_t seq = 0; uint64_t since = 0; uint8_t flags = 0; };
inline std::string devrec_check(const std::string & r, DevRec & out) {   // "" and its fields, or why not (nothing of a record that fails is kept)
    out = DevRec(); if (r.size() < DEVREC_MIN_B || r.size() > DEVREC_MAX_B || r.compare(0, 5, "DNOD1") != 0) return "not a DEVREC";
    const size_t nl = (uint8_t) r[82]; if (nl > DEVREC_NAME_MAX || 83 + nl + 1 + 64 > r.size()) return "a DEVREC whose name does not fit";
    const size_t sl = (uint8_t) r[83 + nl]; if (sl > DEVREC_SYS_MAX || 83 + nl + 1 + sl + 64 != r.size()) return "a DEVREC whose system does not fit its length";
    const uint8_t fl = (uint8_t) r[81]; if (fl & ~DEVREC_HOME) return "a DEVREC with a flag bit that is not known";
    const std::string name = r.substr(83, nl), sys = r.substr(84 + nl, sl);
    if (!devrec_text_ok(name, DEVREC_NAME_MAX) || !devrec_text_ok(sys, DEVREC_SYS_MAX)) return "a DEVREC whose name or system is out of form";
    if (get(r, 69, 4) == 0) return "a DEVREC with the sequence 0";
    if (!own_ok(r.substr(5, 32), "DNILE-DEVREC1", r.substr(0, r.size() - 64), r.substr(r.size() - 64))) return "the DEVREC's signature is wrong";
    out.owner = r.substr(5, 32); out.device = r.substr(37, 32); out.seq = (uint32_t) get(r, 69, 4); out.since = get(r, 73, 8); out.flags = fl; out.name = name; out.system = sys; return "";
}
inline int devrec_newer(uint32_t seq_new, uint32_t seq_held) { return seq_new > seq_held ? 1 : seq_new == seq_held ? 0 : -1; }   // 1: it replaces; 0: the same is kept; -1: dropped
inline std::string devs_hash(std::vector<std::pair<std::string, uint32_t>> recs, std::vector<std::string> gones) {   // what a device holds, named without sending it: equal sets, in any order, one hash
    std::sort(recs.begin(), recs.end()); std::sort(gones.begin(), gones.end()); gones.erase(std::unique(gones.begin(), gones.end()), gones.end());
    std::string m; for (auto & r : recs) { m += r.first; put(m, r.second, 4); } for (auto & g : gones) { m.push_back((char) 0xff); m += g; }
    uint8_t h[16]; crypto_blake2b(h, 16, (const uint8_t *) m.data(), m.size()); return std::string((const char *) h, 16);
}
inline std::string gone_make(const mtid::DevKey & device, const std::string & revoke) { return revoke.size() == REVOKE_B ? revoke + own_sig(device, "DNILE-OWNGONE1", revoke) : std::string(); }
inline std::string gone_check(const std::string & g, std::string & owner_out, std::string & device_out, uint64_t & from_out) {   // the REVOKE inside checks, and the device it names signed it
    owner_out.clear(); device_out.clear(); from_out = 0; if (g.size() != GONE_B) return "not a GONE";
    std::string o, d; uint64_t f = 0; const std::string e = revoke_check(g.substr(0, REVOKE_B), o, d, f); if (!e.empty()) return e;
    if (!own_ok(d, "DNILE-OWNGONE1", g.substr(0, REVOKE_B), g.substr(REVOKE_B))) return "the GONE is not signed by the device its REVOKE names";
    owner_out = o; device_out = d; from_out = f; return "";
}

// ---- directory-spec 3b.10 (mt-node v9.8n): a friendship carried. economy-protocol-spec 2.1's three messages, and the owner's own
// name for a friend (FRLAB), which never leaves his computers. Numbers little-endian.
//   FRIEND    "DNFR1" | owner A (32) | owner B (32), A below B bytewise | made (u64) | sig (64) by A over "DNILE-FRIEND1" | the 77
//             bytes | sig (64) by B over "DNILE-FRIEND1" | the 141 bytes before it (A's signature too)                    205
//   UNFRIEND  "DNFU1" | the signer's owner key (32) | the other's (32) | time (u64) | sig (64) by the signer over "DNILE-UNFRIEND1" 141
//   FRDEV     "DNFD1" | owner (32) | seq (u32) | n (u16, 256 at most) | n x device key (32) | time (u64) | sig over "DNILE-FRDEV1" 115 + 32n
//   FRLAB     "DNFL1" | owner (32) | the friend's owner key (32) | seq (u32) | name length (u8, 64 at most) | name | sig over
//             "DNILE-FRLAB1"                                                                                              138-202
//   FR_OFFER  an OWNREC (141) | the sender's device key (32) | sig (64) by its owner over "DNILE-FROFFER1" | the OWNREC | the
//             device key | the session's handshake hash (32): the hash is not sent, each side holds its own session's. (The
//             device key: rule 5's one known device is met over 10.11's path, which needs it)                             237
// Every signature covers its domain string and every byte before it. A friend's digest: the first 8 bytes of BLAKE2b-256 over
// made (u64) | the newest UNFRIEND's time or 0 (u64) | his FRDEV's seq held or 0 (u32) | our FRLAB's seq for him or 0 (u32)
static const size_t FRIEND_BODY_B = 77, FRIEND_HALF_B = 141, FRIEND_B = 205, UNFRIEND_B = 141, FRDEV_MIN_B = 115, FRDEV_WIRE_MAX = 256, FRDEV_MAX = 32, FRLAB_MIN_B = 138, FRLAB_NAME_MAX = 64, FROFFER_B = 237, FRSUM_B = 56;
inline bool utf8_text_ok(const std::string & s, size_t max);   // (below: a DEVREC's rule for a name)
inline std::string friend_body(const std::string & x32, const std::string & y32, uint64_t made) {   // the lower key first; "" for one key twice
    if (x32.size() != 32 || y32.size() != 32 || x32 == y32) return std::string();
    const bool lo = x32 < y32; std::string b = "DNFR1"; b += lo ? x32 : y32; b += lo ? y32 : x32; put(b, made, 8); return b;
}
inline std::string friend_sign1(const mtid::DevKey & a, const std::string & body) {   // the holder of the lower key signs first: 141 bytes, "" when the body's first key is not a's
    return body.size() == FRIEND_BODY_B && body.compare(0, 5, "DNFR1") == 0 && body.compare(5, 32, (const char *) a.pk, 32) == 0 && body.compare(5, 32, body, 37, 32) < 0 ? body + own_sig(a, "DNILE-FRIEND1", body) : std::string();
}
inline std::string friend_half_check(const std::string & h, std::string & a_out, std::string & b_out, uint64_t & made_out) {   // a FRIEND's body with the first signature
    a_out.clear(); b_out.clear(); made_out = 0; if (h.size() != FRIEND_HALF_B || h.compare(0, 5, "DNFR1") != 0) return "not a FRIEND's first half";
    if (h.compare(5, 32, h, 37, 32) >= 0) return "a FRIEND whose keys are not in order";
    if (!own_ok(h.substr(5, 32), "DNILE-FRIEND1", h.substr(0, FRIEND_BODY_B), h.substr(FRIEND_BODY_B, 64))) return "the FRIEND's first signature is wrong";
    a_out = h.substr(5, 32); b_out = h.substr(37, 32); made_out = get(h, 69, 8); return "";
}
inline std::string friend_sign2(const mtid::DevKey & b, const std::string & half) {   // the other signs second, over the first signature too: 205 bytes
    return half.size() == FRIEND_HALF_B && half.compare(37, 32, (const char *) b.pk, 32) == 0 ? half + own_sig(b, "DNILE-FRIEND1", half) : std::string();
}
inline std::string friend_check(const std::string & f, std::string & a_out, std::string & b_out, uint64_t & made_out) {   // both signatures (ECO-I10): one alone is no friendship
    if (f.size() != FRIEND_B) { a_out.clear(); b_out.clear(); made_out = 0; return "not a FRIEND"; }
    const std::string e = friend_half_check(f.substr(0, FRIEND_HALF_B), a_out, b_out, made_out); if (!e.empty()) { a_out.clear(); b_out.clear(); made_out = 0; return e; }
    if (!own_ok(b_out, "DNILE-FRIEND1", f.substr(0, FRIEND_HALF_B), f.substr(FRIEND_HALF_B))) { a_out.clear(); b_out.clear(); made_out = 0; return "the FRIEND's second signature is wrong"; }
    return "";
}
inline std::string unfriend_make(const mtid::DevKey & signer, const std::string & other32, uint64_t t) {
    if (other32.size() != 32 || other32.compare(0, 32, (const char *) signer.pk, 32) == 0) return std::string();
    std::string b = "DNFU1"; b.append((const char *) signer.pk, 32); b += other32; put(b, t, 8); return b + own_sig(signer, "DNILE-UNFRIEND1", b);
}
inline std::string unfriend_check(const std::string & u, std::string & signer_out, std::string & other_out, uint64_t & t_out) {
    signer_out.clear(); other_out.clear(); t_out = 0; if (u.size() != UNFRIEND_B || u.compare(0, 5, "DNFU1") != 0) return "not an UNFRIEND";
    if (u.compare(5, 32, u, 37, 32) == 0) return "an UNFRIEND of one key twice";
    if (!own_ok(u.substr(5, 32), "DNILE-UNFRIEND1", u.substr(0, 77), u.substr(77))) return "the UNFRIEND's signature is wrong";
    signer_out = u.substr(5, 32); other_out = u.substr(37, 32); t_out = get(u, 69, 8); return "";
}
inline std::string frdev_make(const mtid::DevKey & owner, uint32_t seq, const std::vector<std::string> & devices, uint64_t t) {   // "" for the sequence 0, more than 256 devices or a key that is not 32 bytes
    if (seq == 0 || devices.size() > FRDEV_WIRE_MAX) return std::string();
    std::string b = "DNFD1"; b.append((const char *) owner.pk, 32); put(b, seq, 4); put(b, devices.size(), 2);
    for (auto & d : devices) { if (d.size() != 32) return std::string(); b += d; }
    put(b, t, 8); return b + own_sig(owner, "DNILE-FRDEV1", b);
}
inline std::string frdev_check(const std::string & d, std::string & owner_out, uint32_t & seq_out, std::vector<std::string> & devices_out, uint64_t & t_out) {
    owner_out.clear(); seq_out = 0; devices_out.clear(); t_out = 0; if (d.size() < FRDEV_MIN_B || d.compare(0, 5, "DNFD1") != 0) return "not an FRDEV";
    const size_t n = (size_t) get(d, 41, 2); if (n > FRDEV_WIRE_MAX || d.size() != FRDEV_MIN_B + 32 * n) return "an FRDEV whose count does not fit its length";
    if (get(d, 37, 4) == 0) return "an FRDEV with the sequence 0";
    if (!own_ok(d.substr(5, 32), "DNILE-FRDEV1", d.substr(0, d.size() - 64), d.substr(d.size() - 64))) return "the FRDEV's signature is wrong";
    owner_out = d.substr(5, 32); seq_out = (uint32_t) get(d, 37, 4); for (size_t i = 0; i < n; i++) devices_out.push_back(d.substr(43 + 32 * i, 32)); t_out = get(d, 43 + 32 * n, 8); return "";
}
inline std::string frlab_make(const mtid::DevKey & owner, const std::string & friend32, uint32_t seq, const std::string & name) {   // "" when its form is wrong
    if (friend32.size() != 32 || seq == 0 || !utf8_text_ok(name, FRLAB_NAME_MAX)) return std::string();
    std::string b = "DNFL1"; b.append((const char *) owner.pk, 32); b += friend32; put(b, seq, 4); b.push_back((char) name.size()); b += name; return b + own_sig(owner, "DNILE-FRLAB1", b);
}
inline std::string frlab_check(const std::string & l, std::string & owner_out, std::string & friend_out, uint32_t & seq_out, std::string & name_out) {
    owner_out.clear(); friend_out.clear(); seq_out = 0; name_out.clear(); if (l.size() < FRLAB_MIN_B || l.compare(0, 5, "DNFL1") != 0) return "not an FRLAB";
    const size_t nl = (uint8_t) l[73]; if (nl > FRLAB_NAME_MAX || l.size() != FRLAB_MIN_B + nl) return "an FRLAB whose name does not fit its length";
    if (get(l, 69, 4) == 0) return "an FRLAB with the sequence 0";
    if (!utf8_text_ok(l.substr(74, nl), FRLAB_NAME_MAX)) return "an FRLAB whose name is out of form";
    if (!own_ok(l.substr(5, 32), "DNILE-FRLAB1", l.substr(0, l.size() - 64), l.substr(l.size() - 64))) return "the FRLAB's signature is wrong";
    owner_out = l.substr(5, 32); friend_out = l.substr(37, 32); seq_out = (uint32_t) get(l, 69, 4); name_out = l.substr(74, nl); return "";
}
inline std::string froffer_make(const mtid::DevKey & owner, const std::string & ownrec, const std::string & dev32, const std::string & hash32) {   // the friend's step: the owner key and its device bound to this session
    return ownrec.size() == OWNREC_B && dev32.size() == 32 && hash32.size() == 32 ? ownrec + dev32 + own_sig(owner, "DNILE-FROFFER1", ownrec + dev32 + hash32) : std::string();
}
inline std::string froffer_check(const std::string & o, const std::string & hash32, std::string & owner_out, std::string & dev_out) {   // "" with the owner and its device, or why not (an offer of another session's hash does not check)
    owner_out.clear(); dev_out.clear(); if (o.size() != FROFFER_B || hash32.size() != 32) return "not an FR_OFFER";
    std::string ow, rk; const std::string e = ownrec_check(o.substr(0, OWNREC_B), ow, rk); if (!e.empty()) return e;
    if (!own_ok(ow, "DNILE-FROFFER1", o.substr(0, OWNREC_B + 32) + hash32, o.substr(OWNREC_B + 32))) return "the offer is not signed for this session";
    owner_out = ow; dev_out = o.substr(OWNREC_B, 32); return "";
}
inline std::string fr_digest(uint64_t made, uint64_t unfriend_t, uint32_t dev_seq, uint32_t lab_seq) {
    std::string m; put(m, made, 8); put(m, unfriend_t, 8); put(m, dev_seq, 4); put(m, lab_seq, 4); uint8_t h[32]; crypto_blake2b(h, 32, (const uint8_t *) m.data(), m.size()); return std::string((const char *) h, 8);
}
inline std::string fsum_hash(std::vector<std::pair<std::string, std::string>> v) {   // BLAKE2b-128 over the friends' digests in key order
    std::sort(v.begin(), v.end()); std::string m; for (auto & x : v) { m += x.first; m += x.second; }
    uint8_t h[16]; crypto_blake2b(h, 16, (const uint8_t *) m.data(), m.size()); return std::string((const char *) h, 16);
}
inline std::string frsum_make(const std::string & owner32, uint64_t made, uint64_t unfriend_t, uint32_t my_dev_seq, uint32_t your_dev_seq) { std::string b = owner32; put(b, made, 8); put(b, unfriend_t, 8); put(b, my_dev_seq, 4); put(b, your_dev_seq, 4); return b; }

// ---- directory-spec 3b.11 (mt-node v9.8o): new recovery words on every computer of an owner. Numbers little-endian.
//   RECNEW  "DNRN1" | the new OWNREC (141) | the old recovery public key (32) | sig (64) by the old recovery key over
//           "DNILE-RECNEW1" | every byte before it, or 64 zero bytes (the owner did not type his current words)         242
//   RECNO   "DNRX1" | owner (32) | BLAKE2b-256 of the RECNEW (32) | device (32) | time (u64) | sig (64) by that device
//           over "DNILE-RECNO1" | every byte before it                                                                   173
// `recs`: BLAKE2b-128 over the held OWNREC | the waiting RECNEW's hash or 32 zero bytes | each held RECNO's hash in order
static const size_t RECNEW_B = 242, RECNO_B = 173;
inline uint64_t ownrec_made(const std::string & r) { return r.size() == OWNREC_B ? get(r, 69, 8) : 0; }
inline std::string recnew_make(const std::string & ownrec, const std::string & old_rec32, const mtid::DevKey * old_recovery) {   // signed when the old recovery key is given, else 64 zero bytes; "" when its form is wrong
    if (ownrec.size() != OWNREC_B || old_rec32.size() != 32) return std::string();
    const std::string b = "DNRN1" + ownrec + old_rec32; return b + (old_recovery ? own_sig(*old_recovery, "DNILE-RECNEW1", b) : std::string(64, '\0'));
}
inline std::string recnew_check(const std::string & n, std::string & ownrec_out, std::string & owner_out, uint64_t & made_out) {   // its form, and its OWNREC by 3b.1: "" with the OWNREC, its owner and its made, or why not
    ownrec_out.clear(); owner_out.clear(); made_out = 0; if (n.size() != RECNEW_B || n.compare(0, 5, "DNRN1") != 0) return "not a RECNEW";
    std::string ow, rk; const std::string e = ownrec_check(n.substr(5, OWNREC_B), ow, rk); if (!e.empty()) return e;
    ownrec_out = n.substr(5, OWNREC_B); owner_out = ow; made_out = ownrec_made(ownrec_out); return "";
}
inline bool recnew_signed(const std::string & n, const std::string & held_rec32) {   // signed: its old recovery key is the one this device holds and that key's signature checks; 64 zero bytes never are
    if (n.size() != RECNEW_B || held_rec32.size() != 32 || n.compare(5 + OWNREC_B, 32, held_rec32) != 0 || n.compare(5 + OWNREC_B + 32, 64, std::string(64, '\0')) == 0) return false;
    return own_ok(held_rec32, "DNILE-RECNEW1", n.substr(0, 5 + OWNREC_B + 32), n.substr(5 + OWNREC_B + 32));
}
inline std::string recnew_hash(const std::string & n) { uint8_t h[32]; crypto_blake2b(h, 32, (const uint8_t *) n.data(), n.size()); return std::string((const char *) h, 32); }
inline std::string recno_make(const mtid::DevKey & device, const std::string & owner32, const std::string & hash32, uint64_t t) {   // "" when its form is wrong
    if (owner32.size() != 32 || hash32.size() != 32) return std::string();
    std::string b = "DNRX1" + owner32 + hash32; b.append((const char *) device.pk, 32); put(b, t, 8); return b + own_sig(device, "DNILE-RECNO1", b);
}
inline std::string recno_check(const std::string & x, std::string & owner_out, std::string & hash_out, std::string & device_out, uint64_t & t_out) {   // its form and the signature of the device it names
    owner_out.clear(); hash_out.clear(); device_out.clear(); t_out = 0; if (x.size() != RECNO_B || x.compare(0, 5, "DNRX1") != 0) return "not a RECNO";
    if (!own_ok(x.substr(69, 32), "DNILE-RECNO1", x.substr(0, 109), x.substr(109))) return "the RECNO is not signed by the device it names";
    owner_out = x.substr(5, 32); hash_out = x.substr(37, 32); device_out = x.substr(69, 32); t_out = get(x, 101, 8); return "";
}
inline std::string recs_hash(const std::string & ownrec, const std::string & waiting_hash, const std::vector<std::string> & no_hashes) {   // what a device holds of 3b.11, named without sending it
    std::string m = ownrec + (waiting_hash.size() == 32 ? waiting_hash : std::string(32, '\0')); for (auto & h : no_hashes) m += h;
    uint8_t h[16]; crypto_blake2b(h, 16, (const uint8_t *) m.data(), m.size()); return std::string((const char *) h, 16);
}

// ---- small helpers for the fields
// v9.3k (link-path-spec 19a): field 17's entries (a card that passed parse(): its entries are whole)
struct SRelay { uint8_t fam = 0; uint8_t addr[16] = { 0 }; uint16_t port = 0; uint8_t key[32] = { 0 }; };
inline std::vector<SRelay> srelays_read(const Card & c) {
    std::vector<SRelay> v; const std::string & a = fld(c, F_SRELAYS); size_t p = 0;
    while (p < a.size()) {
        const uint8_t fam = (uint8_t) a[p]; const size_t n = fam == 4 ? 4 : fam == 6 ? 16 : 0; if (n == 0 || 1 + n + 2 + 32 > a.size() - p) break;
        SRelay r; r.fam = fam; memcpy(r.addr, a.data() + p + 1, n); r.port = (uint16_t) get(a, p + 1 + n, 2); memcpy(r.key, a.data() + p + 1 + n + 2, 32);
        v.push_back(r); p += 1 + n + 2 + 32;
    }
    return v;
}
inline std::string srelay_entry4(const uint8_t ip[4], uint16_t port, const uint8_t key[32]) { std::string s(1, '\x04'); s.append((const char *) ip, 4); put(s, port, 2); s.append((const char *) key, 32); return s; }
inline std::string f_time(uint64_t issued, uint32_t ttl) { std::string s; put(s, issued, 8); put(s, ttl, 4); return s; }
// round 974 (link-spec 15b, SP-I7): field 21's port, or 0: no field, a field that is not two bytes, or port 0 (the card itself is not refused for it)
inline uint16_t store_door(const Card & c) { const std::string & v = fld(c, F_STORE); return v.size() == 2 ? (uint16_t) get(v, 0, 2) : (uint16_t) 0; }
inline std::string f_u(uint64_t v, int n) { std::string s; put(s, v, n); return s; }
inline std::string f_f32(float x) { std::string s(4, '\0'); memcpy(&s[0], &x, 4); return s; }

}   // namespace mtcard
