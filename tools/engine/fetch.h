// fetch.h: the program's own downloader (docs/program-spec.md 45), header only. docs/fetch-spec.md sections 2 to 6 and
// 6c read as they are, after the reference (tools\fetch\dn_fetch.py), with the same output lines and exit codes: the
// manifest, the store (a file by its hash), the 2 GB margin before any byte (F3), chunks asked by Range and hashed before
// they count (F1), the state after each chunk (F5), resume, a server without ranges read from the start, retries, the
// whole file's hash, the atomic rename, install by hard link or copy, check (E.1), shares of byte ranges (6), holders only
// after the publisher failed and within the owner's yes (6c, SH-I3). Stricter than the reference where spec 45 names it:
// the manifest is checked whole first (DF-I2), https only (http only to 127.0.0.1 for a test or a holder), redirects
// followed by hand to the source's own hosts (F4), no path outside its folder (DF-I1).
// Test switches (named, as the reference's): DN_FETCH_TEST_FREE (the free space, in bytes), DN_FETCH_TEST_FAST (waits x 0.01).
#pragma once
#include <algorithm>
#include <cstdarg>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <set>
#include <string>
#include <thread>
#include <vector>
#include "json.h"
#include "os.h"   // the files, the hashes and the one HTTP client (program-spec 51): no system header here

namespace dnfetch {
using dn::J;
using std::string;
using Path = dnos::Path;                         // the system's own path (os.h, program-spec 51)

static const uint64_t MARGIN = 2ull << 30;       // F3: a download never leaves less than this free
static const int TRIES = 5;                      // a chunk's tries in a row before a source is given up
static const int WAITS[] = {1, 2, 4, 8, 16};
static const uint64_t MAX_CHUNK = 64ull << 20;

struct Refused { string why; };                  // the whole download stops (exit 2)
struct GiveUp { string why; };                   // this source is left; the next one, if any
struct IOErr { string why; };                    // one try failed; tried again
struct Stopped {};                               // the caller asked to stop (a pause): what is verified stays (F5)
struct NeedsYes { uint64_t mb; string why; };   // 6c: a holder could send the rest, which needs the owner's yes

struct Range { uint64_t off = 0, len = 0; };
struct Src { string url; std::vector<Range> ranges; std::set<string> allow; bool peer = false; bool no_range = false; string validator;
             string dial_host;                   // section 161 (P149): the loopback address this download's own dial returned for a holder, "" for a manifest's source
             string device; };                   // section 169 (P151): a dialed holder's device key (64 hex) when its card or its row said it, "" else
struct Entry { string path, sha; uint64_t size = 0, chunk = 0; std::vector<string> chunks; std::vector<Src> sources; };
struct Manifest { string version; std::vector<Entry> files; };
struct Opts {
    string store, install;
    double max_mbps = 0;
    uint64_t yes_mb = 0;
    bool test = false;                           // http://127.0.0.1 publishers allowed (the suite's own server)
    std::atomic<bool>* stop = nullptr;           // the engine's pause: checked at every chunk's edge (program-spec 46)
    std::function<void(uint64_t done, uint64_t size, bool peer)> progress;   // after each verified chunk, and at a resume
    std::function<void(const string&)> say = [](const string& s) { fputs((s + "\n").c_str(), stdout); fflush(stdout); };
    std::function<std::vector<Src>(const string& sha)> holders;   // section 161 (P149): asked once a file, after every source of the manifest was left: the holders a dial reached
    std::function<void(const Src& from, uint64_t bytes)> piece;   // section 169 (P151): a chunk from a dialed holder just passed its hash (SD-I1). The caller must not wait in it (SD-I2)
};

// ---------------------------------------------------------------- small helpers
inline Path W(const string& s) { return dnos::from_utf8(s); }   // os.h (program-spec 51)
inline string U(const Path& w) { return dnos::to_utf8(w); }
inline string fmt(const char* f, ...) { char b[1024]; va_list a; va_start(a, f); vsnprintf(b, sizeof b, f, a); va_end(a); return b; }
inline string envs(const char* n) { const char* v = std::getenv(n); return v && strlen(v) < 64 ? string(v) : string(); }

using Sha = dnos::Hash;                          // SHA-256 by the system (os.h, program-spec 51)
inline string sha_hex(const string& b) { return dnos::sha256_hex(b); }
inline bool file_sha(const Path& path, string& out) {   // the whole file's SHA-256, read by os.h's file layer
    dnos::File f;
    if (!f.open_read(path)) return false;
    Sha s; std::vector<char> b(1 << 20); size_t got = 0; bool ok;
    while ((ok = f.read(b.data(), b.size(), got)) && got) s.add(b.data(), got);
    out = s.hex(); return ok;
}
inline bool exists(const Path& p) { return dnos::exists(p); }
inline int64_t fsize(const Path& p) { return dnos::size(p); }
inline void mkdirs(const Path& d) { dnos::mkdirs(d); }
inline Path parent(const Path& p) { return dnos::parent(p); }
inline bool write_whole(const Path& p, const string& d) { return dnos::write_whole(p, d); }   // a temporary file, then a rename
inline uint64_t free_bytes(const Path& path) {
    string t = envs("DN_FETCH_TEST_FREE");
    if (!t.empty()) return std::strtoull(t.c_str(), nullptr, 10);
    return dnos::disk_free(path);
}
inline void wait(int k) {
    double s = WAITS[k < 4 ? k : 4] * (envs("DN_FETCH_TEST_FAST").empty() ? 1.0 : 0.01);
    std::this_thread::sleep_for(std::chrono::milliseconds((long long)(s * 1000)));
}

// ---------------------------------------------------------------- the manifest, checked whole before any byte (DF-I2)
inline bool hex64(const string& s) { if (s.size() != 64) return false; for (char c : s) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false; return true; }
inline bool u64(const J* v, uint64_t& out) {
    if (!v || !v->is_num() || v->n < 0 || v->n > 9007199254740992.0 || v->n != (double)(uint64_t)v->n) return false;
    out = (uint64_t)v->n; return true;
}
inline bool safe_path(const string& p) {         // relative, '/' between parts, no part "." or "..", no drive or ':' (DF-I1)
    if (p.empty() || p.size() > 240 || p[0] == '/') return false;
    size_t start = 0;
    for (size_t i = 0; i <= p.size(); i++) {
        if (i < p.size()) {
            unsigned char c = (unsigned char)p[i];
            if (c < 32 || c == '\\' || c == ':' || c == '*' || c == '?' || c == '"' || c == '<' || c == '>' || c == '|') return false;
            if (c != '/') continue;
        }
        string part = p.substr(start, i - start);
        if (part.empty() || part == "." || part == ".." || part.back() == ' ' || part.back() == '.') return false;
        start = i + 1;
    }
    return true;
}
using Url = dnos::UrlParts;                      // https or http, the host in lower case, the path with its query
inline bool crack(const string& u8, Url& u) { return dnos::url_parts(u8, u); }
// an address this downloader may ask: https; http only to 127.0.0.1 for a holder, or to this computer's loopback in a test (spec 45)
// (a test may use any loopback address, 127.x: the suite's second host stands for a CDN a source allows)
inline bool may_ask(const Url& u, bool peer, const Opts& o) { return u.https || (u.host == "127.0.0.1" && peer) || (o.test && u.host.rfind("127.", 0) == 0); }
// section 161 (P149, PS-I2): an address inside 127.0.0.0/8, written as four numbers (127.a.b.c, each 0 to 255, no sign, no leading zero)
inline bool loopback4(const string& h) {
    int parts = 0; size_t i = 0;
    while (i < h.size()) {
        size_t j = i; int v = 0;
        while (j < h.size() && h[j] >= '0' && h[j] <= '9' && j - i < 3) { v = v * 10 + (h[j] - '0'); j++; }
        if (j == i || v > 255 || (h[i] == '0' && j - i > 1)) return false;
        if (parts == 0 && v != 127) return false;
        parts++;
        if (j == h.size()) break;
        if (h[j] != '.' || j + 1 == h.size()) return false;
        i = j + 1;
    }
    return parts == 4;
}
// ... and a source's own gate: the manifest's rule, or a holder's address this download's own dial returned (never outside the loopback)
inline bool may_ask_src(const Url& u, const Src& src, const Opts& o) {
    return may_ask(u, src.peer, o) || (src.peer && !u.https && !src.dial_host.empty() && u.host == src.dial_host && loopback4(u.host));
}

inline bool load_manifest(const string& text, const Opts& o, Manifest& m, string& why) {
    J j;
    if (!dn::parse(text, j) || !j.is_obj()) { why = "the manifest is not JSON"; return false; }
    const J* v = j.get("deepnile_manifest");
    if (!v || !v->is_num() || v->n != 1) { why = "not a DeepNile manifest"; return false; }
    m.version = j.str("version");
    const J* fs = j.get("files");
    if (!fs || !fs->is_arr() || fs->a.size() > 10000) { why = "the manifest has no list of files"; return false; }
    for (auto& f : fs->a) {
        Entry e;
        if (!f.is_obj()) { why = "the manifest has an entry that is not an object"; return false; }
        e.path = f.str("path"); e.sha = f.str("sha256");
        if (!safe_path(e.path)) { why = "the manifest has a path that leaves its folder (" + e.path + ")"; return false; }
        if (!hex64(e.sha)) { why = "the manifest's hash of " + e.path + " is not 64 lowercase hex"; return false; }
        if (!u64(f.get("size"), e.size)) { why = "the manifest's size of " + e.path + " is not a whole number"; return false; }
        e.chunk = 16ull << 20;
        if (f.get("chunk") && (!u64(f.get("chunk"), e.chunk) || e.chunk == 0 || e.chunk > MAX_CHUNK)) { why = "the manifest's chunk of " + e.path + " is not 1 B to 64 MiB"; return false; }
        const J* ch = f.get("chunks");
        if (!ch || !ch->is_arr()) { why = "the manifest has no chunk hashes for " + e.path; return false; }
        uint64_t want = e.size ? (e.size + e.chunk - 1) / e.chunk : 0;
        if (ch->a.size() != want) { why = fmt("the manifest's chunks of %s are %zu, its size needs %llu", e.path.c_str(), ch->a.size(), (unsigned long long)want); return false; }
        for (auto& x : ch->a) { if (!x.is_str() || !hex64(x.s)) { why = "the manifest has a chunk hash of " + e.path + " that is not 64 lowercase hex"; return false; } e.chunks.push_back(x.s); }
        const J* ss = f.get("sources");
        if (!ss || !ss->is_arr() || ss->a.empty()) { why = "the manifest has no sources for " + e.path; return false; }
        for (auto& s : ss->a) {
            Src src;
            if (!s.is_obj()) { why = "the manifest has a source that is not an object"; return false; }
            src.url = s.str("url"); src.peer = !s.str("peer").empty();
            Url u;
            if (!crack(src.url, u)) { why = "the manifest has a source address that is not http(s): " + src.url; return false; }
            if (!may_ask(u, src.peer, o)) { why = "the manifest has a source that is not https: " + src.url; return false; }
            src.allow.insert(u.host);
            if (const J* al = s.get("allow")) {
                if (!al->is_arr()) { why = "the manifest's allow is not a list"; return false; }
                for (auto& h : al->a) { if (!h.is_str() || h.s.empty()) { why = "the manifest's allow has a bad host"; return false; } string hs = h.s; for (auto& c : hs) c = (char)tolower((unsigned char)c); src.allow.insert(hs); }
            }
            if (const J* rs = s.get("ranges")) {
                if (!rs->is_arr() || rs->a.empty()) { why = "the manifest's ranges of " + e.path + " are not a list"; return false; }
                uint64_t sum = 0;
                for (auto& r : rs->a) {
                    Range g;
                    if (!r.is_arr() || r.a.size() != 2 || !u64(&r.a[0], g.off) || !u64(&r.a[1], g.len) || g.len == 0) { why = "the manifest has a bad range for " + e.path; return false; }
                    sum += g.len; src.ranges.push_back(g);
                }
                if (sum != e.size) { why = fmt("the manifest's ranges of %s sum to %llu, not its size %llu", e.path.c_str(), (unsigned long long)sum, (unsigned long long)e.size); return false; }
            }
            e.sources.push_back(src);
        }
        m.files.push_back(e);
    }
    return true;
}

// ---------------------------------------------------------------- one GET, redirects followed by hand (F4)
struct Req {                                     // one request on os.h's client (program-spec 51)
    dnos::Http h;
    void close() { h.close(); }
    size_t read(char* p, size_t n) {             // up to n bytes; fewer only at the body's end
        size_t got = 0;
        if (!h.read(p, n, got)) throw IOErr{"the connection dropped"};
        return got;
    }
};
static const dnos::Limits LIMITS = {5000, 5000, 20000};   // 42.1's rule 1 to reach a source; 20 s to talk, as before
inline int get(Src& src, const string& url, const Range* rng, Req& q, const Opts& o, int hops = 0) {
    Url u;
    if (!crack(url, u) || !src.allow.count(u.host) || !may_ask_src(u, src, o)) throw Refused{"a source may not send us elsewhere (" + (u.host.empty() ? url : u.host) + ")"};
    q.close();
    string h = "Accept-Encoding: identity\r\n";
    if (rng) h += fmt("Range: bytes=%llu-%llu\r\n", (unsigned long long)rng->off, (unsigned long long)(rng->off + rng->len - 1));
    if (!q.h.send("GET", url, h, string(), LIMITS, false, "deepnile-fetch/1")) throw IOErr{"no answer from " + u.host};   // redirects by hand (F4)
    int code = q.h.status();
    if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
        string loc = q.h.header("Location");
        q.close();
        if (hops >= 5 || loc.empty()) throw GiveUp{"too many redirects"};
        if (loc.rfind("http://", 0) != 0 && loc.rfind("https://", 0) != 0) {   // a path on the same host
            string base = string(u.https ? "https://" : "http://") + u.host + fmt(":%u", (unsigned)u.port);
            loc = loc[0] == '/' ? base + loc : base + "/" + loc;
        }
        return get(src, loc, rng, q, o, hops + 1);
    }
    string v = q.h.header("ETag");
    if (v.empty()) v = q.h.header("Last-Modified");
    if (!v.empty()) src.validator = v;
    return code;
}
// the source's byte ranges holding the file's bytes [off, off + n)
inline std::vector<Range> pieces(const Src& s, uint64_t off, uint64_t n) {
    if (s.ranges.empty()) return {Range{off, n}};
    std::vector<Range> out; uint64_t pos = 0;
    for (auto& r : s.ranges) {
        uint64_t lo = (std::max)(off, pos), hi = (std::min)(off + n, pos + r.len);
        if (lo < hi) out.push_back(Range{r.off + lo - pos, hi - lo});
        pos += r.len;
    }
    return out;
}
// the file's bytes [off, off + n) by ranges; false when the source gives no ranges (the stream instead)
inline bool chunk(Src& s, uint64_t off, uint64_t n, string& data, const Opts& o) {
    data.clear(); Req q;
    for (auto& p : pieces(s, off, n)) {
        int st = get(s, s.url, &p, q, o);
        if (st == 200) {
            if (!s.ranges.empty()) throw GiveUp{"the source gives no ranges: a share cannot come from it"};
            s.no_range = true; return false;
        }
        if (st != 206) throw IOErr{fmt("status %d", st)};
        size_t at = data.size(); data.resize(at + (size_t)p.len);
        size_t got = q.read(&data[at], (size_t)p.len);
        if (got != p.len) throw IOErr{fmt("a short body (%zu of %llu)", got, (unsigned long long)p.len)};
    }
    return true;
}

// ---------------------------------------------------------------- one entry into the store
struct Part {                                    // the .part file, written at each chunk's place (os.h's file layer)
    dnos::File f;
    bool open(const Path& p) { return f.open_update(p); }
    bool cut(uint64_t n) { return f.truncate(n); }
    bool put(uint64_t at, const string& b) { return f.seek(at) && f.write(b.data(), b.size()) && f.flush(); }
};
inline uint64_t good_prefix(const Path& path, const Entry& e) {   // the chunks at the start whose hashes are the release's
    dnos::File f;
    if (!f.open_read(path)) return 0;
    uint64_t good = 0; string b;
    for (size_t i = 0; i < e.chunks.size(); i++) {
        uint64_t len = (std::min)(e.chunk, e.size - i * e.chunk);
        b.resize((size_t)len); size_t got = 0;
        if (!f.seek(i * e.chunk) || !f.read(&b[0], (size_t)len, got) || got != len || sha_hex(b) != e.chunks[i]) break;
        good = i + 1;
    }
    return good;
}
inline Path store_path(const Opts& o, const Entry& e) { return dnos::join(W(o.store), W(e.sha.substr(0, 2)), W(e.sha)); }

inline Path fetch_entry(const Entry& e, const Opts& o, uint64_t& asked, bool verify = false) {
    asked = 0;
    Path final_ = store_path(o, e), part = final_ + DN_T(".part"), stp = final_ + DN_T(".state");
    mkdirs(parent(final_));
    J st = J::obj(); st.set("done", 0.0); st.set("validator", ""); st.set("size", (double)e.size);
    string have;
    if (exists(final_) && fsize(final_) == (int64_t)e.size && (!verify || (file_sha(final_, have) && have == e.sha))) { o.say("STORE " + e.path + ": already in the store"); return final_; }
    if (exists(final_)) {                        // in the store but changed on disk: its good chunks kept, the rest fetched again
        dnos::rename_over(final_, part);
        uint64_t g = good_prefix(part, e); st.set("done", (double)g); write_whole(stp, dn::dump(st));
        o.say(fmt("STORE %s: changed on disk; %llu chunks good", e.path.c_str(), (unsigned long long)g));
    }
    if (exists(stp) && exists(part)) {
        string t;
        if (dnos::read_file(stp, t, 1 << 16)) { J s2; if (dn::parse(t, s2) && s2.is_obj()) st = s2; }
    }
    size_t n = e.chunks.size();
    std::vector<uint64_t> lens(n);
    for (size_t i = 0; i < n; i++) lens[i] = (std::min)(e.chunk, e.size - i * e.chunk);
    auto upto = [&](size_t k) { uint64_t s = 0; for (size_t i = 0; i < k && i < n; i++) s += lens[i]; return s; };
    double dd = st.num("done", 0);
    size_t done = dd > 0 ? (std::min)((size_t)dd, n) : 0;
    if (exists(part) && fsize(part) < (int64_t)upto(done)) done = 0;   // the .part is shorter than its state says
    uint64_t need = e.size - upto(done), free_ = free_bytes(W(o.store));
    if (free_ < need || free_ - need < MARGIN)   // F3
        throw Refused{fmt("needs %.2f GB more and 2 GB kept free; %.2f GB free", need / 1073741824.0, free_ / 1073741824.0)};
    if (done) o.say(fmt("RESUME %s: %zu of %zu chunks already verified", e.path.c_str(), done, n));
    if (o.progress) o.progress(upto(done), e.size, false);
    Part f;
    if (!f.open(part)) throw Refused{"the store cannot be written (" + U(part) + ")"};
    f.cut(upto(done));                           // the bytes after the last verified chunk do not count (F1)
    auto t0 = std::chrono::steady_clock::now();
    bool from_peer = false;                      // the bytes now come from a holder (6c)
    auto keep = [&](size_t i, const string& b) {
        if (!f.put(i * e.chunk, b)) throw Refused{"the store cannot be written (" + U(part) + ")"};
        done = i + 1; st.set("done", (double)done);
        write_whole(stp, dn::dump(st));          // F5: at most the chunk in flight is lost
        if (o.progress) o.progress(upto(done), e.size, from_peer);
        if (o.stop && o.stop->load()) throw Stopped{};
        if (o.max_mbps > 0) {
            double el = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count(), want = asked / (o.max_mbps * 1e6 / 8);
            if (want > el) std::this_thread::sleep_for(std::chrono::milliseconds((long long)((want - el) * 1000)));
        }
    };
    std::vector<Src> srcs;                       // 6c: holders last
    for (auto& s : e.sources) if (!s.peer) srcs.push_back(s);
    for (auto& s : e.sources) if (s.peer) srcs.push_back(s);
    bool dialed = false;                         // section 161 (PS-I1, PS-I5): the holders asked for once, after the manifest's sources
    for (size_t si = 0; done < n; si++) {
        if (si >= srcs.size()) {
            if (dialed || !o.holders) break;
            dialed = true;
            for (auto& s : o.holders(e.sha)) if (s.peer && !s.dial_host.empty() && srcs.size() < e.sources.size() + 4) srcs.push_back(s);
            if (si >= srcs.size()) break;
            if (o.stop && o.stop->load()) throw Stopped{};
        }
        Src& src = srcs[si];
        if (src.peer) {                          // 6c: only after the publisher failed, and only within the owner's yes (SH-I3)
            uint64_t owed = e.size - upto(done);
            if (owed > o.yes_mb * (1ull << 20))
                throw NeedsYes{(owed + (1 << 20) - 1) >> 20, fmt("%s: the publisher failed; a holder could send the %.1f MB owed, which needs your yes (--yes-mb %llu or more)", e.path.c_str(), owed / 1048576.0, (unsigned long long)((owed + (1 << 20) - 1) >> 20))};
            from_peer = true;
            o.say(fmt("PEER %s: the publisher failed; %.1f MB from a holder (your yes: %llu MB)", e.path.c_str(), owed / 1048576.0, (unsigned long long)o.yes_mb));
        }
        int fails = 0;
        try {
            while (done < n) {
                if (o.stop && o.stop->load()) throw Stopped{};
                size_t i = done;
                try {
                    if (!src.no_range) {
                        string b;
                        if (!chunk(src, i * e.chunk, lens[i], b, o)) continue;   // no ranges: the stream below
                        asked += b.size();
                        string was = st.str("validator");
                        if (!was.empty() && !src.validator.empty() && src.validator != was) o.say("NOTE " + e.path + ": the source changed since the last run (its validator); verified chunks stay");
                        if (!src.validator.empty()) st.set("validator", src.validator);
                        if (sha_hex(b) != e.chunks[i]) throw IOErr{fmt("chunk %zu: its hash is not the release's", i)};
                        if (o.piece && src.peer && !src.dial_host.empty()) o.piece(src, b.size());   // section 169 (P151)
                        keep(i, b); fails = 0;
                    } else {                     // the whole body from the start, the bytes before this chunk skipped
                        Req q;
                        int code = get(src, src.url, nullptr, q, o);
                        if (code != 200) throw IOErr{fmt("status %d", code)};
                        uint64_t left = i * e.chunk; string skip(1 << 20, '\0');
                        while (left > 0) { size_t k = q.read(&skip[0], (size_t)(std::min<uint64_t>)(left, skip.size())); if (!k) throw IOErr{"the body ended early"}; left -= k; }
                        while (done < n) {
                            size_t j = done; string b((size_t)lens[j], '\0');
                            size_t k = q.read(&b[0], b.size()); asked += k;
                            if (k != lens[j]) throw IOErr{"the body ended early"};
                            if (sha_hex(b) != e.chunks[j]) throw IOErr{fmt("chunk %zu: its hash is not the release's", j)};
                            if (o.piece && src.peer && !src.dial_host.empty()) o.piece(src, b.size());   // section 169 (P151)
                            keep(j, b); fails = 0;
                        }
                    }
                } catch (IOErr& x) {
                    fails++;
                    o.say(fmt("RETRY %s: %s (%d in a row)", e.path.c_str(), x.why.c_str(), fails));
                    if (fails >= TRIES) throw GiveUp{fmt("%d failures in a row", fails)};
                    wait(fails - 1);
                }
            }
        } catch (GiveUp& g) {
            o.say(fmt("SOURCE %zu of %s given up: %s", si + 1, e.path.c_str(), g.why.c_str()));
        }
    }
    if (done < n) throw Refused{fmt("%s: not every chunk could be fetched (%zu of %zu kept, every one verified)", e.path.c_str(), done, n)};
    f.f.close();
    if (!file_sha(part, have) || have != e.sha) {   // every chunk verified, the whole differs: the disk changed it
        uint64_t g = good_prefix(part, e); st.set("done", (double)g); write_whole(stp, dn::dump(st));
        throw Refused{fmt("%s: the whole file differs on disk; chunks from %llu will be fetched again", e.path.c_str(), (unsigned long long)g)};
    }
    if (!dnos::rename_over(part, final_)) throw Refused{"the store cannot be written (" + U(final_) + ")"};
    dnos::remove(stp);
    o.say(fmt("DONE %s: %llu bytes, verified (%llu asked in this run)", e.path.c_str(), (unsigned long long)e.size, (unsigned long long)asked));
    return final_;
}

inline void install(const Entry& e, const Path& final_, const Opts& o) {   // a hard link, or a copy; never outside (DF-I1)
    string rel = e.path; for (auto& c : rel) if (c == '/') c = (char)dnos::SEP;   // the system's separator
    Path dst = dnos::join(W(o.install), W(rel)), tmp = dst + DN_T(".tmp");
    mkdirs(parent(dst));
    dnos::remove(tmp);
    if (!dnos::hard_link(final_, tmp) && !dnos::copy_file(final_, tmp)) throw Refused{"cannot install " + e.path};
    if (!dnos::rename_over(tmp, dst)) throw Refused{"cannot install " + e.path};
}

// ---------------------------------------------------------------- the reference's two commands
inline int run(const string& cmd, const string& manifest_text, const Opts& o) {
    Manifest m; string why;
    if (!load_manifest(manifest_text, o, m, why)) { o.say("REFUSED: " + why); return 2; }   // DF-I2: nothing asked
    try {
        uint64_t total = 0, asked = 0;
        if (cmd == "fetch") {
            for (auto& e : m.files) {
                Path fin = fetch_entry(e, o, asked); total += asked;
                if (!o.install.empty()) install(e, fin, o);
            }
            o.say(fmt("RELEASE %s: every file in the store%s; %llu bytes asked", m.version.c_str(), o.install.empty() ? "" : " and installed", (unsigned long long)total));
            return 0;
        }
        std::vector<const Entry*> bad;           // E.1: every installed file is its version's; a wrong one taken again
        for (auto& e : m.files) {
            string rel = e.path; for (auto& c : rel) if (c == '/') c = (char)dnos::SEP;   // the system's separator
            Path dst = dnos::join(W(o.install), W(rel)); string h;
            if (!exists(dst) || !file_sha(dst, h) || h != e.sha) { o.say("WRONG " + e.path + ": not release " + m.version + "'s file"); bad.push_back(&e); }
        }
        for (auto* e : bad) {
            Path fin = fetch_entry(*e, o, asked, true); install(*e, fin, o);
            o.say(fmt("FIXED %s from the store (%llu bytes asked)", e->path.c_str(), (unsigned long long)asked));
        }
        o.say(fmt("CHECKED release %s: %zu files, %zu taken again", m.version.c_str(), m.files.size(), bad.size()));
        return 0;
    } catch (Refused& r) {
        o.say("REFUSED: " + r.why); return 2;
    } catch (NeedsYes& y) {
        o.say("REFUSED: " + y.why); return 2;
    } catch (Stopped&) {
        o.say("REFUSED: stopped"); return 2;
    }
}
}   // namespace dnfetch
