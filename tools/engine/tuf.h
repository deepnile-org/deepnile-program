// tuf.h: the program's own TUF 1.0 client (docs/program-spec.md 42; the founder's (أ) of 25 Nov: written by us, vetted
// by the TUF project's conformance suite). It mirrors tools\fetch\dn_update.py, behaviour for behaviour, on TUF 1.0's
// client workflow (section 5.3). Shared by the engine (dn_engine.cpp) and tufclient.exe (the suite's wrapper). SHA-256
// and the ECDSA and RSA-PSS checks by the system through os.h (program-spec 51); Ed25519 (RFC 8032) and SHA-512 by
// tools\crypto\dn-sign.h, the network's own. No system header here.
#pragma once
#include "os.h"
#include <cstdint>
#include <cstdio>
#include <ctime>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <vector>
#include "../crypto/dn-sign.h"

namespace tuf {
using std::string;

// ---------------------------------------------------------------- a strict JSON reader (42.2 "Parsing")
// No floats (the canonical form has none: 3b), no duplicate keys, depth at most 32, integers within +-(2^53-1).
// Objects keep their keys sorted by bytes (the canonical order) and also the order they came in (a target's first
// hash names its file under consistent snapshots, as python-tuf's ngclient does).
struct V {
    enum T { NUL, BOOL, INT, STR, ARR, OBJ } t = NUL;
    bool b = false; int64_t i = 0; string s;
    std::vector<V> a; std::map<string, V> o; std::vector<string> order;
    const V * get(const string & k) const { auto it = o.find(k); return t == OBJ && it != o.end() ? &it->second : nullptr; }
    bool is(T x) const { return t == x; }
};
struct Reader {
    const string & s; size_t p = 0; string err;
    explicit Reader(const string & x) : s(x) {}
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\n' || s[p] == '\r')) p++; }
    bool fail(const char * w) { if (err.empty()) err = string(w) + " at " + std::to_string(p); return false; }
    static void put_utf8(string & o, uint32_t c) {
        if (c < 0x80) o += (char) c;
        else if (c < 0x800) { o += (char) (0xC0 | (c >> 6)); o += (char) (0x80 | (c & 63)); }
        else if (c < 0x10000) { o += (char) (0xE0 | (c >> 12)); o += (char) (0x80 | ((c >> 6) & 63)); o += (char) (0x80 | (c & 63)); }
        else { o += (char) (0xF0 | (c >> 18)); o += (char) (0x80 | ((c >> 12) & 63)); o += (char) (0x80 | ((c >> 6) & 63)); o += (char) (0x80 | (c & 63)); }
    }
    bool hex4(uint32_t & v) {
        if (p + 4 > s.size()) return fail("a short \\u");
        v = 0;
        for (int k = 0; k < 4; k++) {
            char c = s[p++]; v <<= 4;
            if (c >= '0' && c <= '9') v |= c - '0'; else if (c >= 'a' && c <= 'f') v |= c - 'a' + 10; else if (c >= 'A' && c <= 'F') v |= c - 'A' + 10;
            else return fail("a bad \\u");
        }
        return true;
    }
    bool str(string & o) {
        if (p >= s.size() || s[p] != '"') return fail("a string expected");
        p++;
        while (p < s.size()) {
            unsigned char c = (unsigned char) s[p++];
            if (c == '"') return utf8_ok(o) || fail("a string that is not UTF-8");
            if (c < 0x20) return fail("a control character in a string");
            if (c != '\\') { o += (char) c; continue; }
            if (p >= s.size()) return fail("a cut escape");
            char e = s[p++];
            switch (e) {
                case '"': o += '"'; break; case '\\': o += '\\'; break; case '/': o += '/'; break;
                case 'b': o += '\b'; break; case 'f': o += '\f'; break; case 'n': o += '\n'; break; case 'r': o += '\r'; break; case 't': o += '\t'; break;
                case 'u': {
                    uint32_t c1 = 0; if (!hex4(c1)) return false;
                    if (c1 >= 0xD800 && c1 <= 0xDBFF) {
                        uint32_t c2 = 0;
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return fail("a lone surrogate");
                        p += 2; if (!hex4(c2)) return false;
                        if (c2 < 0xDC00 || c2 > 0xDFFF) return fail("a lone surrogate");
                        c1 = 0x10000 + ((c1 - 0xD800) << 10) + (c2 - 0xDC00);
                    } else if (c1 >= 0xDC00 && c1 <= 0xDFFF) return fail("a lone surrogate");
                    put_utf8(o, c1); break;
                }
                default: return fail("an unknown escape");
            }
        }
        return fail("an unended string");
    }
    static bool utf8_ok(const string & x) {
        for (size_t k = 0; k < x.size();) {
            unsigned char c = (unsigned char) x[k];
            int n = c < 0x80 ? 0 : (c >> 5) == 6 ? 1 : (c >> 4) == 14 ? 2 : (c >> 3) == 30 ? 3 : -1;
            if (n < 0 || k + n >= x.size() + (n ? 0 : 1)) return false;   // a bad lead byte, or the sequence cut short
            uint32_t cp = n == 0 ? c : n == 1 ? (c & 31) : n == 2 ? (c & 15) : (c & 7);
            for (int j = 1; j <= n; j++) { unsigned char d = (unsigned char) x[k + j]; if ((d >> 6) != 2) return false; cp = cp << 6 | (d & 63); }
            if ((n == 1 && cp < 0x80) || (n == 2 && cp < 0x800) || (n == 3 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
            k += n + 1;
        }
        return true;
    }
    bool num(V & v) {
        size_t a = p; bool neg = false;
        if (s[p] == '-') { neg = true; p++; }
        if (p >= s.size() || s[p] < '0' || s[p] > '9') return fail("a bad number");
        if (s[p] == '0' && p + 1 < s.size() && s[p + 1] >= '0' && s[p + 1] <= '9') return fail("a leading zero");
        int64_t x = 0;
        while (p < s.size() && s[p] >= '0' && s[p] <= '9') {
            x = x * 10 + (s[p++] - '0');
            if (x > 9007199254740991LL) return fail("an integer out of range");
        }
        if (p < s.size() && (s[p] == '.' || s[p] == 'e' || s[p] == 'E')) return fail("a float (signed metadata has none)");
        (void) a;
        v.t = V::INT; v.i = neg ? -x : x;
        return true;
    }
    bool val(V & v, int depth) {
        if (depth > 32) return fail("nested too deep");
        ws();
        if (p >= s.size()) return fail("a value expected");
        char c = s[p];
        if (c == '{') {
            p++; v.t = V::OBJ; ws();
            if (p < s.size() && s[p] == '}') { p++; return true; }
            for (;;) {
                ws(); string k; if (!str(k)) return false;
                ws(); if (p >= s.size() || s[p] != ':') return fail("':' expected"); p++;
                V x; if (!val(x, depth + 1)) return false;
                if (v.o.count(k)) return fail("a duplicate key");
                v.o.emplace(k, std::move(x)); v.order.push_back(k);
                ws(); if (p < s.size() && s[p] == ',') { p++; continue; }
                if (p < s.size() && s[p] == '}') { p++; return true; }
                return fail("',' or '}' expected");
            }
        }
        if (c == '[') {
            p++; v.t = V::ARR; ws();
            if (p < s.size() && s[p] == ']') { p++; return true; }
            for (;;) {
                V x; if (!val(x, depth + 1)) return false;
                v.a.push_back(std::move(x));
                ws(); if (p < s.size() && s[p] == ',') { p++; continue; }
                if (p < s.size() && s[p] == ']') { p++; return true; }
                return fail("',' or ']' expected");
            }
        }
        if (c == '"') { v.t = V::STR; return str(v.s); }
        if (s.compare(p, 4, "true") == 0) { p += 4; v.t = V::BOOL; v.b = true; return true; }
        if (s.compare(p, 5, "false") == 0) { p += 5; v.t = V::BOOL; v.b = false; return true; }
        if (s.compare(p, 4, "null") == 0) { p += 4; v.t = V::NUL; return true; }
        return num(v);
    }
};
inline bool parse(const string & text, V & out, string & err) {
    Reader r(text);
    if (!r.val(out, 0)) { err = r.err; return false; }
    r.ws();
    if (r.p != text.size()) { err = "bytes after the value"; return false; }
    return true;
}
// securesystemslib's canonical JSON: keys sorted by bytes, no spaces, strings escaping only '"' and '\'
inline void canon(const V & v, string & o) {
    switch (v.t) {
        case V::NUL: o += "null"; break;
        case V::BOOL: o += v.b ? "true" : "false"; break;
        case V::INT: o += std::to_string(v.i); break;
        case V::STR: o += '"'; for (char c : v.s) { if (c == '"' || c == '\\') o += '\\'; o += c; } o += '"'; break;
        case V::ARR: o += '['; for (size_t k = 0; k < v.a.size(); k++) { if (k) o += ','; canon(v.a[k], o); } o += ']'; break;
        case V::OBJ: {
            o += '{'; bool first = true;
            for (auto & kv : v.o) { if (!first) o += ','; first = false; V ks; ks.t = V::STR; ks.s = kv.first; canon(ks, o); o += ':'; canon(kv.second, o); }
            o += '}'; break;
        }
    }
}
inline string canon(const V & v) { string o; canon(v, o); return o; }

// ---------------------------------------------------------------- hashes, hex, time
inline string sha256(const string & d) { return dnos::sha256(d); }   // os.h (program-spec 51)
inline string sha512(const string & d) { uint8_t o[64]; dncrypto::sha512((const uint8_t *) d.data(), d.size(), o); return string((char *) o, 64); }
inline string hex(const string & b) { static const char * x = "0123456789abcdef"; string s; for (unsigned char c : b) { s += x[c >> 4]; s += x[c & 15]; } return s; }
inline bool unhex(const string & h, string & out, size_t want = 0) {
    if (h.size() % 2 || (want && h.size() != 2 * want)) return false;
    out.clear();
    for (size_t k = 0; k < h.size(); k += 2) {
        int v = 0;
        for (int j = 0; j < 2; j++) { char c = h[k + j]; v <<= 4; if (c >= '0' && c <= '9') v |= c - '0'; else if (c >= 'a' && c <= 'f') v |= c - 'a' + 10; else if (c >= 'A' && c <= 'F') v |= c - 'A' + 10; else return false; }
        out += (char) v;
    }
    return true;
}
// "YYYY-MM-DDTHH:MM:SSZ" (python-tuf's own form) -> seconds since 1970, UTC; -1 when it is not that form
inline int64_t when(const string & e) {
    int y, mo, d, h, mi, s; char z = 0;
    if (e.size() != 20 || sscanf(e.c_str(), "%4d-%2d-%2dT%2d:%2d:%2d%c", &y, &mo, &d, &h, &mi, &s, &z) != 7 || z != 'Z') return -1;
    if (e[4] != '-' || e[7] != '-' || e[10] != 'T' || e[13] != ':' || e[16] != ':' || mo < 1 || mo > 12 || d < 1 || d > 31 || h > 23 || mi > 59 || s > 60) return -1;
    static const int cum[] = {0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334};
    int64_t yy = y - 1970, days = yy * 365 + (y - 1969) / 4 - (y - 1901) / 100 + (y - 1601) / 400 + cum[mo - 1] + d - 1;
    if (mo > 2 && ((y % 4 == 0 && y % 100 != 0) || y % 400 == 0)) days++;
    return days * 86400 + h * 3600 + mi * 60 + s;
}

// ---------------------------------------------------------------- RFC 9162's Merkle proofs (as tools\fetch\merkle.py)
inline string leaf_hash(const string & data) { return sha256(string(1, '\0') + data); }
inline string node_hash(const string & l, const string & r) { return sha256(string(1, '\1') + l + r); }
inline bool verify_consistency(uint64_t m, uint64_t n, const string & hm, const string & hn, std::vector<string> path) {
    if (m < 1 || m > n) return false;
    if (m == n) return path.empty() && hm == hn;
    if (path.empty()) return false;
    if ((m & (m - 1)) == 0) path.insert(path.begin(), hm);
    uint64_t fn = m - 1, sn = n - 1;
    while (fn & 1) { fn >>= 1; sn >>= 1; }
    string fr = path[0], fs = path[0];
    for (size_t k = 1; k < path.size(); k++) {
        const string & c = path[k];
        if (sn == 0) return false;
        if ((fn & 1) || fn == sn) {
            fr = node_hash(c, fr); fs = node_hash(c, fs);
            if (!(fn & 1)) while (!(fn & 1) && fn != 0) { fn >>= 1; sn >>= 1; }
        } else fs = node_hash(fs, c);
        fn >>= 1; sn >>= 1;
    }
    return fr == hm && fs == hn && sn == 0;
}
inline bool verify_inclusion(uint64_t i, uint64_t n, const string & leaf, const string & root, const std::vector<string> & proof) {
    if (i >= n) return false;
    uint64_t fn = i, sn = n - 1; string r = leaf;
    for (auto & p : proof) {
        if (sn == 0) return false;
        if ((fn & 1) || fn == sn) {
            r = node_hash(p, r);
            if (!(fn & 1)) while (!(fn & 1) && fn != 0) { fn >>= 1; sn >>= 1; }
        } else r = node_hash(r, p);
        fn >>= 1; sn >>= 1;
    }
    return sn == 0 && r == root;
}

// ---------------------------------------------------------------- metadata
struct Meta {
    string raw;                 // the bytes as fetched (kept as they came)
    V env;                      // {"signed", "signatures"}
    const V * sg = nullptr;     // signed: points into this Meta's own env, so a copy or a move points into its own
    string type; int64_t version = 0, expires = 0;
    Meta() = default;
    Meta(const Meta & o) { *this = o; }
    Meta(Meta && o) noexcept { *this = std::move(o); }
    Meta & operator=(const Meta & o) {
        if (this != &o) { raw = o.raw; env = o.env; type = o.type; version = o.version; expires = o.expires; sg = o.sg ? env.get("signed") : nullptr; }
        return *this;
    }
    Meta & operator=(Meta && o) noexcept {
        if (this != &o) { bool had = o.sg != nullptr; raw = std::move(o.raw); env = std::move(o.env); type = std::move(o.type); version = o.version; expires = o.expires; sg = had ? env.get("signed") : nullptr; o.sg = nullptr; }
        return *this;
    }
};
struct Err { string why, msg; };   // why: section 42.5's codes
inline bool bad(Err & e, const char * why, const string & msg) { if (e.why.empty()) { e.why = why; e.msg = msg; } return false; }

inline bool load(const string & raw, const char * type, Meta & m, Err & e) {
    m = Meta(); m.raw = raw;
    string perr;
    if (!parse(raw, m.env, perr)) return bad(e, "format", string(type) + ": " + perr);
    const V * sg = m.env.get("signed"), * sigs = m.env.get("signatures");
    if (!m.env.is(V::OBJ) || !sg || !sg->is(V::OBJ) || !sigs || !sigs->is(V::ARR)) return bad(e, "format", string(type) + ": no signed part or signatures");
    m.sg = sg;
    const V * t = sg->get("_type"), * sv = sg->get("spec_version"), * ver = sg->get("version"), * ex = sg->get("expires");
    if (!t || !t->is(V::STR) || t->s != type) return bad(e, "format", string(type) + ": another role's file");
    if (!sv || !sv->is(V::STR) || sv->s.compare(0, 2, "1.") != 0) return bad(e, "format", string(type) + ": a spec version this client does not read");
    if (!ver || !ver->is(V::INT) || ver->i < 1) return bad(e, "format", string(type) + ": no version");
    if (!ex || !ex->is(V::STR) || (m.expires = when(ex->s)) < 0) return bad(e, "format", string(type) + ": no expiry");
    m.type = type; m.version = ver->i;
    std::set<string> ids;
    for (auto & s : sigs->a) {
        const V * k = s.get("keyid"), * g = s.get("sig");
        if (!s.is(V::OBJ) || !k || !k->is(V::STR) || !g || !g->is(V::STR)) return bad(e, "format", string(type) + ": a malformed signature");
        if (!ids.insert(k->s).second) return bad(e, "format", string(type) + ": one key id signs twice");
    }
    return true;
}
// a role's signatures counted against a root: each key once, the key types of 42.2 "Signatures"
inline bool signed_by(const V & root_signed, const char * role, const Meta & m, Err & e, const char * whose) {
    const V * keys = root_signed.get("keys"), * roles = root_signed.get("roles");
    const V * r = roles ? roles->get(role) : nullptr;
    const V * ids = r ? r->get("keyids") : nullptr, * th = r ? r->get("threshold") : nullptr;
    if (!keys || !keys->is(V::OBJ) || !r || !ids || !ids->is(V::ARR) || !th || !th->is(V::INT) || th->i < 1) return bad(e, "format", string("root: the role ") + role + " is malformed");
    std::set<string> allowed;
    for (auto & k : ids->a) if (k.is(V::STR)) allowed.insert(k.s);
    string msg = canon(*m.sg);
    std::set<string> counted;
    for (auto & s : m.env.get("signatures")->a) {
        const string & kid = s.get("keyid")->s;
        if (!allowed.count(kid) || counted.count(kid)) continue;
        const V * key = keys->get(kid);
        if (!key || !key->is(V::OBJ)) continue;
        const V * kt = key->get("keytype"), * sc = key->get("scheme"), * kv = key->get("keyval");
        const V * pub = kv ? kv->get("public") : nullptr;
        if (!kt || !kt->is(V::STR) || !sc || !sc->is(V::STR) || !pub || !pub->is(V::STR)) continue;
        string sig;
        if (!unhex(s.get("sig")->s, sig) || sig.empty() || sig.size() > 1024) continue;
        bool good = false;
        if (kt->s == "ed25519" && sc->s == "ed25519") {
            string pk;
            good = sig.size() == 64 && unhex(pub->s, pk, 32) && dncrypto::ed25519_verify((const uint8_t *) sig.data(), (const uint8_t *) pk.data(), msg);
        } else good = dnos::verify_pubkey(kt->s, sc->s, pub->s, msg, sig);
        if (good) counted.insert(kid);
    }
    if ((int64_t) counted.size() < th->i)
        return bad(e, counted.empty() ? "bad_signature" : "threshold", m.type + " v" + std::to_string(m.version) + ": " + std::to_string(counted.size()) + " of " +
                   std::to_string(th->i) + " " + role + " signatures by " + whose + "'s keys");
    return true;
}
inline bool root_shape(const Meta & m, Err & e) {
    const V * roles = m.sg->get("roles"), * keys = m.sg->get("keys"), * cs = m.sg->get("consistent_snapshot");
    if (!roles || !roles->is(V::OBJ) || !keys || !keys->is(V::OBJ)) return bad(e, "format", "root: no keys or roles");
    for (const char * r : {"root", "timestamp", "snapshot", "targets"}) if (!roles->get(r)) return bad(e, "format", string("root: no ") + r + " role");
    if (roles->o.size() != 4) return bad(e, "format", "root: a role that is not one of the four");
    if (cs && !cs->is(V::BOOL)) return bad(e, "format", "root: consistent_snapshot is not true or false");
    return true;
}
inline std::set<string> keyids(const Meta & root, const char * role) {
    std::set<string> o;
    if (const V * r = root.sg->get("roles")) if (const V * x = r->get(role)) if (const V * ids = x->get("keyids")) for (auto & k : ids->a) if (k.is(V::STR)) o.insert(k.s);
    return o;
}
// a file's length and hashes as its parent's meta says (when it says them); sha256 and sha512 known, any other refused
inline bool length_hashes(const string & data, const V * info, const string & name, Err & e) {
    if (!info) return true;
    if (const V * l = info->get("length")) { if (!l->is(V::INT) || (int64_t) data.size() != l->i) return bad(e, "hash", name + ": its length is not the signed one"); }
    if (const V * hs = info->get("hashes")) {
        if (!hs->is(V::OBJ) || hs->o.empty()) return bad(e, "hash", name + ": malformed hashes");
        for (auto & kv : hs->o) {
            string want;
            if (!kv.second.is(V::STR) || !unhex(kv.second.s, want)) return bad(e, "hash", name + ": a malformed hash");
            string got = kv.first == "sha256" ? sha256(data) : kv.first == "sha512" ? sha512(data) : string();
            if (got.empty()) return bad(e, "hash", name + ": a hash this client does not compute (" + kv.first + ")");
            if (got != want) return bad(e, "hash", name + ": its " + kv.first + " is not the signed one");
        }
    }
    return true;
}

// ---------------------------------------------------------------- the client (42.2's six steps)
// fetch(url, max_bytes, body) -> the HTTP status, 0 for no answer at all, -1 for a body longer than max_bytes; the
// second mirror only after 0 (42.1); a metadata file longer than its limit is refused as malformed, a target as F1
using Fetch = std::function<int(const string & url, size_t max_bytes, string & body)>;
using Store = std::function<bool(const string & name, const string & bytes)>;   // a trusted file kept, whole
using Read = std::function<bool(const string & name, string & bytes)>;
using Drop = std::function<void(const string & name)>;

struct Client {
    std::vector<string> mirrors;    // metadata base URLs, each ending in '/'
    std::vector<string> target_bases;
    Fetch fetch; Store store; Read read; Drop drop;
    int64_t now = 0;
    Meta root, ts, snap, tg;
    bool have_ts = false, have_snap = false, have_tg = false;
    std::vector<string> log;        // what it did, one line a step (the engine's log; tufclient prints it)
    size_t first = 0;               // 42.1's rule 2 (P34): the mirror asked first, the one that answered last; the engine
                                    // carries it from one refresh to the next (in memory only)

    static string quote(const string & s) {
        static const char * x = "0123456789ABCDEF"; string o;
        for (unsigned char c : s) { if (isalnum(c) || c == '-' || c == '_' || c == '.' || c == '~' || c == '/') o += (char) c; else { o += '%'; o += x[c >> 4]; o += x[c & 15]; } }
        return o;
    }
    // one file from the mirrors: the one that answered last first, the next only when it gave no answer (42.1's rules
    // 2 and 3: one at a time, never raced); metadata and targets share the index (a mirror's two folders)
    int get(const std::vector<string> & bases, const string & name, size_t max, string & body) {
        int st = 0; size_t n = bases.size();
        for (size_t k = 0; k < n; k++) {
            size_t i = (first + k) % n;
            body.clear(); st = fetch(bases[i] + quote(name), max, body);
            if (st != 0) {
                if (i != first % n) log.push_back("mirror " + std::to_string(i + 1) + " answered after no answer from mirror " + std::to_string(first % n + 1) + ": asked first from now on");
                first = i; return st;
            }
        }
        return st;
    }
    bool step_root(Err & e) {
        string raw;
        if (!read("root.json", raw)) return bad(e, "no_root", "no trusted root.json");
        if (!load(raw, "root", root, e) || !root_shape(root, e)) return false;
        if (!signed_by(*root.sg, "root", root, e, "its own")) return false;
        std::set<string> ts0 = keyids(root, "timestamp"), sn0 = keyids(root, "snapshot");
        for (int k = 0; k < 32; k++) {
            string body; int64_t v = root.version + 1;
            int st = get(mirrors, std::to_string(v) + ".root.json", 512000, body);
            if (st == 404 || st == 403) break;
            if (st == -1) return bad(e, "format", "root v" + std::to_string(v) + ": longer than its limit");
            if (st != 200) return bad(e, "no_answer", "root v" + std::to_string(v) + ": " + (st ? "the mirror answered " + std::to_string(st) : string("no answer")));
            Meta nr;
            if (!load(body, "root", nr, e) || !root_shape(nr, e)) return false;
            if (!signed_by(*root.sg, "root", nr, e, "the trusted root") || !signed_by(*nr.sg, "root", nr, e, "its own")) return false;
            if (nr.version != v) return bad(e, "rollback", "root: v" + std::to_string(nr.version) + " where v" + std::to_string(v) + " was asked");
            root = nr;
            if (!store("root.json", body)) return bad(e, "format", "root: not kept (the disk)");
            log.push_back("ROOT v" + std::to_string(v) + " trusted");
        }
        if (now >= root.expires) return bad(e, "expired", "root v" + std::to_string(root.version) + " expired");
        if (keyids(root, "timestamp") != ts0 || keyids(root, "snapshot") != sn0) {   // TUF 5.3.11: the fast-forward attack's recovery
            drop("timestamp.json"); drop("snapshot.json");
            log.push_back("KEYS of timestamp or snapshot rotated: their trusted files dropped");
        }
        return true;
    }
    bool step_timestamp(Err & e) {
        string raw; Meta old; Err ig;
        bool have_old = read("timestamp.json", raw) && load(raw, "timestamp", old, ig) && signed_by(*root.sg, "timestamp", old, ig, "the root");
        string body;
        int st = get(mirrors, "timestamp.json", 16384, body);
        if (st == -1) return bad(e, "format", "timestamp: longer than its limit");
        if (st != 200) return bad(e, "no_answer", string("timestamp: ") + (st ? "the mirror answered " + std::to_string(st) : "no answer"));
        Meta nt;
        if (!load(body, "timestamp", nt, e) || !signed_by(*root.sg, "timestamp", nt, e, "the root")) return false;
        const V * nm = nt.sg->get("meta"); const V * ns = nm ? nm->get("snapshot.json") : nullptr;
        if (!ns || !ns->get("version") || !ns->get("version")->is(V::INT)) return bad(e, "format", "timestamp: no snapshot version");
        bool fresh = true;   // a newer timestamp than the trusted one (equal: nothing new, the trusted one stays)
        if (have_old) {
            if (nt.version < old.version) return bad(e, "rollback", "timestamp v" + std::to_string(nt.version) + " is older than the trusted v" + std::to_string(old.version));
            const V * om = old.sg->get("meta"); const V * os = om ? om->get("snapshot.json") : nullptr;
            if (nt.version == old.version) fresh = false;
            else if (os && os->get("version") && os->get("version")->is(V::INT) && ns->get("version")->i < os->get("version")->i)
                return bad(e, "rollback", "timestamp names an older snapshot than the trusted one");
        }
        ts = fresh ? nt : old; have_ts = true;
        if (now >= ts.expires) return bad(e, "expired", "timestamp v" + std::to_string(ts.version) + " expired");
        if (fresh && !store("timestamp.json", ts.raw)) return bad(e, "format", "timestamp: not kept");
        log.push_back("TIMESTAMP v" + std::to_string(ts.version));
        return true;
    }
    bool consistent() const { const V * c = root.sg->get("consistent_snapshot"); return c && c->is(V::BOOL) && c->b; }
    bool step_snapshot(Err & e) {
        const V * info = ts.sg->get("meta")->get("snapshot.json");
        int64_t want = info->get("version")->i;
        string raw; Meta old; Err ig;
        bool have_old = read("snapshot.json", raw) && load(raw, "snapshot", old, ig) && signed_by(*root.sg, "snapshot", old, ig, "the root");
        if (have_old && old.version == want && now < old.expires) { snap = old; have_snap = true; log.push_back("SNAPSHOT v" + std::to_string(want) + " (kept)"); return true; }
        string body; size_t max = 2000000;
        if (const V * l = info->get("length")) if (l->is(V::INT) && l->i > 0) max = (size_t) l->i;
        int st = get(mirrors, consistent() ? std::to_string(want) + ".snapshot.json" : "snapshot.json", max, body);
        if (st == -1) return bad(e, "hash", "snapshot: longer than its signed length or limit");
        if (st != 200) return bad(e, "no_answer", string("snapshot: ") + (st ? "the mirror answered " + std::to_string(st) : "no answer"));
        if (!length_hashes(body, info, "snapshot", e)) return false;
        Meta ns;
        if (!load(body, "snapshot", ns, e) || !signed_by(*root.sg, "snapshot", ns, e, "the root")) return false;
        const V * nm = ns.sg->get("meta");
        if (!nm || !nm->is(V::OBJ)) return bad(e, "format", "snapshot: no meta");
        if (have_old) {
            for (auto & kv : old.sg->get("meta")->o) {
                const V * n = nm->get(kv.first);
                if (!n) return bad(e, "rollback", "snapshot: " + kv.first + " is no longer listed");
                if (n->get("version") && kv.second.get("version") && n->get("version")->i < kv.second.get("version")->i) return bad(e, "rollback", "snapshot: " + kv.first + " went back");
            }
        }
        if (ns.version != want) return bad(e, "rollback", "snapshot v" + std::to_string(ns.version) + " where the timestamp names v" + std::to_string(want));
        if (now >= ns.expires) return bad(e, "expired", "snapshot v" + std::to_string(ns.version) + " expired");
        snap = ns; have_snap = true;
        if (!store("snapshot.json", body)) return bad(e, "format", "snapshot: not kept");
        log.push_back("SNAPSHOT v" + std::to_string(ns.version));
        return true;
    }
    bool step_targets(Err & e) {
        const V * info = snap.sg->get("meta")->get("targets.json");
        if (!info || !info->get("version") || !info->get("version")->is(V::INT)) return bad(e, "format", "snapshot: no targets version");
        int64_t want = info->get("version")->i;
        string raw; Meta old; Err ig;
        if (read("targets.json", raw) && load(raw, "targets", old, ig) && signed_by(*root.sg, "targets", old, ig, "the root") && old.version == want && now < old.expires) {
            tg = old; have_tg = true; log.push_back("TARGETS v" + std::to_string(want) + " (kept)");
        } else {
            string body; size_t max = 5000000;
            if (const V * l = info->get("length")) if (l->is(V::INT) && l->i > 0) max = (size_t) l->i;
            int st = get(mirrors, consistent() ? std::to_string(want) + ".targets.json" : "targets.json", max, body);
            if (st == -1) return bad(e, "hash", "targets: longer than its signed length or limit");
            if (st != 200) return bad(e, "no_answer", string("targets: ") + (st ? "the mirror answered " + std::to_string(st) : "no answer"));
            if (!length_hashes(body, info, "targets", e)) return false;
            Meta nt;
            if (!load(body, "targets", nt, e) || !signed_by(*root.sg, "targets", nt, e, "the root")) return false;
            if (nt.version != want) return bad(e, "rollback", "targets v" + std::to_string(nt.version) + " where the snapshot names v" + std::to_string(want));
            if (now >= nt.expires) return bad(e, "expired", "targets v" + std::to_string(nt.version) + " expired");
            tg = nt; have_tg = true;
            if (!store("targets.json", body)) return bad(e, "format", "targets: not kept");
            log.push_back("TARGETS v" + std::to_string(nt.version));
        }
        // delegations: read, never followed (42.2 step 5): only the top-level targets are used
        const V * ts_ = tg.sg->get("targets");
        if (!ts_ || !ts_->is(V::OBJ)) return bad(e, "format", "targets: no targets");
        return true;
    }
    bool refresh(Err & e) {
        have_ts = have_snap = have_tg = false; log.clear();
        return step_root(e) && step_timestamp(e) && step_snapshot(e) && step_targets(e);
    }
    // 4d, as dn_update.py: the head in timestamp's custom.deepnile.log; heads_heard: "size root" lines the member wrote
    bool log_check(bool require, const string & heads_heard, Err & e) {
        const V * c = ts.sg->get("custom"); const V * d = c ? c->get("deepnile") : nullptr; const V * h = d ? d->get("log") : nullptr;
        string kept_raw; V kept; string perr;
        bool have_kept = read("log-head.json", kept_raw) && parse(kept_raw, kept, perr) && kept.get("size") && kept.get("root");
        if (!h) {
            if (have_kept) return bad(e, "log_stopped", "the release log disappeared: updates stopped");
            if (require) return bad(e, "log_missing", "no public log in this release (UT-I8)");
            log.push_back("LOG: none (UT-I8 not met: a release without a public log)");
            return true;
        }
        const V * hs = h->get("size"), * hr = h->get("root");
        string root_b;
        if (!hs || !hs->is(V::INT) || hs->i < 1 || !hr || !hr->is(V::STR) || !unhex(hr->s, root_b, 32)) return bad(e, "format", "timestamp: a malformed log head");
        uint64_t n = (uint64_t) hs->i;
        if (have_kept) {
            uint64_t m = (uint64_t) kept.get("size")->i; string km;
            if (!unhex(kept.get("root")->s, km, 32)) return bad(e, "format", "log-head.json is damaged");
            if (m > n) return bad(e, "log_stopped", "the release log went back: updates stopped");
            if (m == n && km != root_b) return bad(e, "log_stopped", "two release logs seen: updates stopped");
            if (m < n) {
                string body; V pr; std::vector<string> path; bool ok = false;
                if (get(mirrors, "log/proof-" + std::to_string(m) + "-" + std::to_string(n) + ".json", 1 << 20, body) == 200 && parse(body, pr, perr) && pr.get("proof") && pr.get("proof")->is(V::ARR)) {
                    ok = true;
                    for (auto & x : pr.get("proof")->a) { string b; if (!x.is(V::STR) || !unhex(x.s, b, 32)) { ok = false; break; } path.push_back(b); }
                    ok = ok && verify_consistency(m, n, km, root_b, path);
                }
                if (!ok) return bad(e, "log_stopped", "the release log does not extend the one this device kept: updates stopped");
            }
        }
        size_t a = 0;
        while (a < heads_heard.size()) {   // a fork heard in the directory's gossip
            size_t b = heads_heard.find('\n', a); if (b == string::npos) b = heads_heard.size();
            string line = heads_heard.substr(a, b - a); a = b + 1;
            unsigned long long sz = 0; char rt[80] = {};
            if (sscanf(line.c_str(), "%llu %79s", &sz, rt) == 2 && sz == n && hr->s != rt) return bad(e, "log_stopped", "two release logs seen: updates stopped");
        }
        string body; V pi; bool inc = false;
        if (get(mirrors, "log/inclusion-" + std::to_string(n) + ".json", 1 << 20, body) == 200 && parse(body, pi, perr) && pi.get("index") && pi.get("size") && pi.get("proof") &&
            pi.get("index")->is(V::INT) && pi.get("size")->is(V::INT) && pi.get("proof")->is(V::ARR) && (uint64_t) pi.get("size")->i == n) {
            std::vector<string> path; inc = true;
            for (auto & x : pi.get("proof")->a) { string b; if (!x.is(V::STR) || !unhex(x.s, b, 32)) { inc = false; break; } path.push_back(b); }
            inc = inc && pi.get("index")->i >= 0 && verify_inclusion((uint64_t) pi.get("index")->i, n, leaf_hash(tg.raw), root_b, path);
        }
        if (!inc) return bad(e, "log_missing", "targets.json is not in the public log (UT-I8): updates stopped");
        if (!store("log-head.json", "{\"size\":" + std::to_string(n) + ",\"root\":\"" + hr->s + "\"}")) return bad(e, "format", "log-head.json not kept");
        log.push_back("LOG: head " + std::to_string(n) + " checked");
        return true;
    }
    // a target's signed info, or null; a path with '..', a drive, a backslash or a leading '/' is never one (42.2 step 6)
    const V * target(const string & path) const {
        if (!have_tg || path.empty() || path[0] == '/' || path.find('\\') != string::npos || path.find(':') != string::npos) return nullptr;
        for (size_t a = 0; a <= path.size();) { size_t b = path.find('/', a); if (b == string::npos) b = path.size(); if (path.compare(a, b - a, "..") == 0 && b - a == 2) return nullptr; a = b + 1; }
        return tg.sg->get("targets")->get(path);
    }
    // the target's bytes, fetched and checked (length and every hash: F1)
    bool download(const string & path, string & bytes, Err & e) {
        const V * info = target(path);
        if (!info) return bad(e, "format", "no target " + path);
        const V * l = info->get("length"), * hs = info->get("hashes");
        if (!l || !l->is(V::INT) || l->i < 0 || !hs || !hs->is(V::OBJ) || hs->o.empty()) return bad(e, "format", path + ": no length or hashes");
        string name = path;
        if (consistent()) {   // dirname/<first hash>.basename, as ngclient
            size_t sl = path.rfind('/');
            const V * h0 = hs->get(hs->order.front());
            name = (sl == string::npos ? "" : path.substr(0, sl + 1)) + (h0 && h0->is(V::STR) ? h0->s : string()) + "." + (sl == string::npos ? path : path.substr(sl + 1));
        }
        int st = get(target_bases, name, (size_t) l->i, bytes);
        if (st == -1) return bad(e, "hash", path + ": longer than its signed length (F1)");
        if (st != 200) return bad(e, "no_answer", path + ": " + (st ? "the mirror answered " + std::to_string(st) : "no answer"));
        return length_hashes(bytes, info, path, e);
    }
};

// ---------------------------------------------------------------- DeepNile's checks (42.3)
inline std::vector<int> vkey(const string & v) {   // MAJOR.MINOR.PATCH; a part that is not a number counts 0 (as dn_update.py)
    std::vector<int> o; size_t a = 0;
    for (int k = 0; k < 3; k++) {
        size_t b = v.find('.', a); string p = v.substr(a, b == string::npos ? string::npos : b - a);
        int x = 0; bool ok = !p.empty(); for (char c : p) { if (c < '0' || c > '9') { ok = false; break; } x = x * 10 + (c - '0'); }
        o.push_back(ok ? x : 0);
        if (b == string::npos) { while (o.size() < 3) o.push_back(0); break; }
        a = b + 1;
    }
    return o;
}
inline double cohort(const string & device_pub) {   // u = the first 8 bytes of SHA-256("DNILE-COHORT1" | key) / 2^64
    string h = sha256(string("DNILE-COHORT1") + device_pub);
    uint64_t x = 0; for (int k = 0; k < 8; k++) x = x << 8 | (unsigned char) h[k];
    return (double) x / 18446744073709551616.0;
}
inline std::set<string> halted(const Meta & root) {
    std::set<string> o;
    if (const V * c = root.sg->get("custom")) if (const V * d = c->get("deepnile")) if (const V * h = d->get("halted")) if (h->is(V::ARR)) for (auto & x : h->a) if (x.is(V::STR)) o.insert(x.s);
    return o;
}
}   // namespace tuf
