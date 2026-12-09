// serve.h: a holder serves its store (docs/program-spec.md 147, round P146; fetch-spec 6c; the reference is
// tools/fetch/dn_fetch.py's serve). GET /<sha256> with Range, on 127.0.0.1 alone, nothing outside the store (SV-I1,
// SV-I2). The engine opens it while its owner shares (147.2); test/dnfetch.cpp's `serve` runs the same code.
// What a far computer needs to find this door and reach it is the network's and does not exist yet (147.5).
// The system is asked through os.h alone (section 51): no system header here.
#pragma once
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include "os.h"

namespace dnserve {
using std::string;

static const size_t HEAD_MAX = 8192;        // a request's line and headers
static const int AT_ONCE = 4;               // requests answered at once (SV-I4)
static const uint64_t HEAD_MS = 10000;      // to send a request's head
static const uint64_t STALL_MS = 20000;     // a peer that takes no byte

struct Ask { bool head = false, ranged = false; string sha, range; };

inline bool hex64(const string& s) {
    if (s.size() != 64) return false;
    for (char c : s) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    return true;
}
// a request's head, up to its empty line. 200: to be answered (a filled); 400: not a request of ours; 404: a path that
// is not a hash, and nothing else (147.1's table)
inline int parse(const string& head, Ask& a) {
    a = Ask();
    size_t e = head.find('\n');
    if (e == string::npos) return 400;
    string line = head.substr(0, e);
    if (!line.empty() && line.back() == '\r') line.pop_back();
    size_t s1 = line.find(' '), s2 = s1 == string::npos ? string::npos : line.find(' ', s1 + 1);
    if (s1 == string::npos || s2 == string::npos || line.find(' ', s2 + 1) != string::npos) return 400;
    const string method = line.substr(0, s1), path = line.substr(s1 + 1, s2 - s1 - 1), ver = line.substr(s2 + 1);
    if (method != "GET" && method != "HEAD") return 400;
    if (ver != "HTTP/1.0" && ver != "HTTP/1.1") return 400;
    a.head = method == "HEAD";
    if (path.size() != 65 || path[0] != '/' || !hex64(path.substr(1))) return 404;
    a.sha = path.substr(1);
    size_t i = e + 1;
    while (i < head.size()) {
        size_t n = head.find('\n', i);
        if (n == string::npos) n = head.size();
        string h = head.substr(i, n - i);
        i = n + 1;
        if (!h.empty() && h.back() == '\r') h.pop_back();
        if (h.empty()) break;
        size_t c = h.find(':');
        if (c == string::npos) return 400;
        string name = h.substr(0, c);
        for (auto& ch : name) if (ch >= 'A' && ch <= 'Z') ch = (char)(ch + 32);
        if (name != "range") continue;
        if (a.ranged) return 400;   // a header twice
        size_t v = c + 1;
        while (v < h.size() && (h[v] == ' ' || h[v] == '\t')) v++;
        size_t w = h.size();
        while (w > v && (h[w - 1] == ' ' || h[w - 1] == '\t')) w--;
        a.range = h.substr(v, w - v); a.ranged = true;
    }
    return 200;
}
inline bool u64(const string& s, uint64_t& v) {
    if (s.empty() || s.size() > 19) return false;
    v = 0;
    for (char c : s) { if (c < '0' || c > '9') return false; v = v * 10 + (uint64_t)(c - '0'); }
    return true;
}
// a Range header's value against a file of `size` bytes. true: the bytes a..z (z never past the end); false: 416
// (another form, several ranges, a suffix range, a start past the end)
inline bool range_of(const string& v, uint64_t size, uint64_t& a, uint64_t& z) {
    if (v.compare(0, 6, "bytes=") != 0) return false;
    const string r = v.substr(6);
    size_t d = r.find('-');
    if (d == string::npos || r.find('-', d + 1) != string::npos) return false;
    if (!u64(r.substr(0, d), a)) return false;
    if (d + 1 == r.size()) z = size ? size - 1 : 0;
    else { if (!u64(r.substr(d + 1), z)) return false; if (size && z > size - 1) z = size - 1; }
    return size > 0 && a <= z;
}
inline string refusal(int code) {
    const char* w = code == 404 ? "Not Found" : code == 416 ? "Range Not Satisfiable" : code == 503 ? "Service Unavailable" : "Bad Request";
    char b[160]; snprintf(b, sizeof b, "HTTP/1.0 %d %s\r\nContent-Length: 0\r\nConnection: close\r\n\r\n", code == 404 || code == 416 || code == 503 ? code : 400, w);
    return b;
}
// the answer's line and headers: 200 the whole file, 206 the bytes a..z of size
inline string answer(bool part, const string& sha, uint64_t a, uint64_t z, uint64_t size) {
    char b[320];
    const unsigned long long len = part ? (unsigned long long)(z - a + 1) : (unsigned long long)size;
    int n = snprintf(b, sizeof b, "HTTP/1.0 %s\r\nContent-Length: %llu\r\nETag: \"%s\"\r\n", part ? "206 Partial Content" : "200 OK", len, sha.substr(0, 16).c_str());
    if (part) n += snprintf(b + n, sizeof b - (size_t)n, "Content-Range: bytes %llu-%llu/%llu\r\n", (unsigned long long)a, (unsigned long long)z, (unsigned long long)size);
    snprintf(b + n, sizeof b - (size_t)n, "Connection: close\r\n\r\n");
    return b;
}
// the owner's upload limit over every answer together (SV-I4): `sent` bytes went out in the `ms` since the window
// began; how long to wait before the next piece. 0 with no limit
inline uint64_t pace_wait_ms(uint64_t sent, uint64_t ms, uint64_t kbit) {
    if (!kbit) return 0;
    const uint64_t per_s = kbit * 125;                 // bytes a second
    const uint64_t due = sent * 1000 / per_s;          // the ms this much is allowed to take
    return due > ms ? due - ms : 0;
}
inline size_t piece_of(uint64_t kbit) {                // a piece: 64 KB, smaller under a low limit so a wait stays short
    if (!kbit) return 65536;
    const uint64_t q = kbit * 125 / 4;
    return (size_t)(q < 1024 ? 1024 : q > 65536 ? 65536 : q);
}
// the selftest's line (147.6); nullptr: every case holds
inline const char* selftest_fail() {
    const string h(64, 'a');
    Ask a;
    if (parse("GET /" + h + " HTTP/1.0\r\n\r\n", a) != 200 || a.sha != h || a.head || a.ranged) return "a whole file's request";
    if (parse("GET /" + h + " HTTP/1.1\r\nHost: 127.0.0.1\r\nrAnGe:  bytes=5-9 \r\n\r\n", a) != 200 || !a.ranged || a.range != "bytes=5-9") return "a range's header, its name in any case";
    if (parse("HEAD /" + h + " HTTP/1.0\n\n", a) != 200 || !a.head) return "a HEAD, bare line ends";
    static const char* NOT_HASH[] = {"/", "/..", "/../../x", "//", "/index.html"};
    for (auto p : NOT_HASH) if (parse(string("GET ") + p + " HTTP/1.0\r\n\r\n", a) != 404) return "a path that is not a hash";
    if (parse("GET /" + h + ".part HTTP/1.0\r\n\r\n", a) != 404 || parse("GET /" + h + "?x=1 HTTP/1.0\r\n\r\n", a) != 404 || parse("GET /" + string(64, 'A') + " HTTP/1.0\r\n\r\n", a) != 404
        || parse("GET /" + h.substr(0, 63) + " HTTP/1.0\r\n\r\n", a) != 404 || parse("GET //" + h + " HTTP/1.0\r\n\r\n", a) != 404 || parse("GET /" + h.substr(0, 2) + "/" + h + " HTTP/1.0\r\n\r\n", a) != 404) return "a name that is not exactly the hash";
    if (parse("POST /" + h + " HTTP/1.0\r\n\r\n", a) != 400 || parse("GET /" + h + "\r\n\r\n", a) != 400 || parse("GET /" + h + " HTTP/2\r\n\r\n", a) != 400 || parse("GET  /" + h + " HTTP/1.0\r\n\r\n", a) != 400
        || parse("GET /" + h + " HTTP/1.0", a) != 400 || parse("", a) != 400 || parse("GET /" + h + " HTTP/1.0\r\nno colon\r\n\r\n", a) != 400
        || parse("GET /" + h + " HTTP/1.0\r\nRange: bytes=0-1\r\nRange: bytes=2-3\r\n\r\n", a) != 400) return "a line that is no request of ours";
    uint64_t x = 0, z = 0;
    if (!range_of("bytes=0-0", 10, x, z) || x != 0 || z != 0 || !range_of("bytes=5-9", 10, x, z) || x != 5 || z != 9) return "a range inside the file";
    if (!range_of("bytes=5-99", 10, x, z) || z != 9 || !range_of("bytes=7-", 10, x, z) || x != 7 || z != 9) return "a range cut at the end, or open";
    if (range_of("bytes=10-12", 10, x, z) || range_of("bytes=9-5", 10, x, z) || range_of("bytes=-3", 10, x, z) || range_of("bytes=0-1,4-5", 10, x, z) || range_of("bytes=a-b", 10, x, z)
        || range_of("items=0-1", 10, x, z) || range_of("bytes=", 10, x, z) || range_of("bytes=0-0", 0, x, z) || range_of("bytes=99999999999999999999-", 10, x, z) || range_of("bytes=1-2-3", 10, x, z)) return "a range that is answered 416";
    if (answer(false, h, 0, 0, 1234) != "HTTP/1.0 200 OK\r\nContent-Length: 1234\r\nETag: \"aaaaaaaaaaaaaaaa\"\r\nConnection: close\r\n\r\n") return "a whole file's headers";
    if (answer(true, h, 5, 9, 10) != "HTTP/1.0 206 Partial Content\r\nContent-Length: 5\r\nETag: \"aaaaaaaaaaaaaaaa\"\r\nContent-Range: bytes 5-9/10\r\nConnection: close\r\n\r\n") return "a range's headers";
    if (refusal(404).compare(0, 22, "HTTP/1.0 404 Not Found") != 0 || refusal(416).compare(0, 12, "HTTP/1.0 416") != 0 || refusal(503).compare(0, 12, "HTTP/1.0 503") != 0 || refusal(7).compare(0, 12, "HTTP/1.0 400") != 0) return "a refusal's line";
    // 800 kbit/s is 100,000 bytes a second
    if (pace_wait_ms(100000, 0, 800) != 1000 || pace_wait_ms(100000, 400, 800) != 600 || pace_wait_ms(50000, 500, 800) != 0 || pace_wait_ms(1, 0, 0) != 0 || pace_wait_ms(0, 0, 800) != 0) return "the pacing's arithmetic";
    if (piece_of(0) != 65536 || piece_of(8) != 1024 || piece_of(800) != 25000 || piece_of(100000) != 65536) return "a piece's size";
    return nullptr;
}

// ---------------------------------------------------------------- the door and its answers
struct State {
    dnos::Path store;
    std::atomic<bool> stop{false};
    std::atomic<int> active{0};
    std::atomic<uint64_t> kbit{0};
    std::mutex pm;                 // the pacing's window, every answer together
    uint64_t pstart = 0, psent = 0;
};
inline void nap(State& st, uint64_t ms) {   // a wait that ends early when the door closes
    const uint64_t end = dnos::mono_ms() + ms;
    while (!st.stop.load()) {
        const uint64_t now = dnos::mono_ms();
        if (now >= end) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(end - now > 100 ? 100 : end - now));
    }
}
inline bool put(State& st, intptr_t peer, const char* p, size_t n) {   // all of it, the door still open, within STALL_MS
    const uint64_t end = dnos::mono_ms() + STALL_MS;
    size_t off = 0;
    while (off < n) {
        if (st.stop.load() || dnos::mono_ms() >= end) return false;
        const int k = dnos::tcp_send(peer, p + off, n - off, 250);
        if (k == -2) continue;                 // it took none yet
        if (k <= 0) return false;
        off += (size_t)k;
    }
    return true;
}
inline void one(const std::shared_ptr<State>& sp, intptr_t peer) {
    State& st = *sp;
    string head; char buf[2048];
    const uint64_t end = dnos::mono_ms() + HEAD_MS;
    bool whole = false, gone = false;
    while (!whole && !gone) {
        if (st.stop.load() || dnos::mono_ms() >= end || head.size() > HEAD_MAX) break;
        int k = dnos::tcp_read(peer, buf, sizeof buf, 250);
        if (k == -2) continue;                 // none yet
        if (k <= 0) { gone = true; break; }
        head.append(buf, (size_t)k);
        whole = head.find("\r\n\r\n") != string::npos || head.find("\n\n") != string::npos;
    }
    if (gone || st.stop.load()) return;
    auto refuse = [&](int code) { const string r = refusal(code); put(st, peer, r.data(), r.size()); };
    if (!whole || head.size() > HEAD_MAX) { refuse(400); return; }
    Ask a;
    int code = parse(head, a);
    if (code != 200) { refuse(code); return; }
    // SV-I1: the file's place is built from the checked name alone
    const dnos::Path fp = dnos::join(st.store, dnos::from_utf8(a.sha.substr(0, 2)), dnos::from_utf8(a.sha));
    dnos::File f;
    if (!f.open_read(fp)) { refuse(404); return; }
    const int64_t len = f.length();
    if (len < 0) { refuse(404); return; }
    const uint64_t size = (uint64_t)len;
    uint64_t lo = 0, hi = size ? size - 1 : 0;
    if (a.ranged && !range_of(a.range, size, lo, hi)) { refuse(416); return; }
    const string h = answer(a.ranged, a.sha, lo, hi, size);
    if (!put(st, peer, h.data(), h.size()) || a.head || size == 0) return;
    if (!f.seek(lo)) return;
    uint64_t left = hi - lo + 1;
    std::unique_ptr<char[]> piece(new char[65536]);
    while (left > 0 && !st.stop.load()) {
        const uint64_t kbit = st.kbit.load();
        size_t want = piece_of(kbit);
        if (want > left) want = (size_t)left;
        size_t got = 0;
        if (!f.read(piece.get(), want, got) || got == 0) return;   // the file shorter than it was: the answer ends; the fetcher's chunk check sees it
        if (!put(st, peer, piece.get(), got)) return;
        left -= got;
        uint64_t wait = 0;
        {
            std::lock_guard<std::mutex> g(st.pm);
            const uint64_t now = dnos::mono_ms();
            if (!st.pstart || now - st.pstart >= 1000) { st.pstart = now; st.psent = 0; }
            st.psent += got;
            wait = pace_wait_ms(st.psent, now - st.pstart, kbit);
        }
        if (wait) nap(st, wait > 2000 ? 2000 : wait);
    }
}

class Server {
public:
    ~Server() { stop(); }
    // the door on 127.0.0.1:port (0: any free one) over this store; false when the port could not be had
    bool start(const dnos::Path& store, int port) {
        stop();
        door_.reset(new dnos::TcpDoor());
        if (!door_->open(port)) { door_.reset(); return false; }
        port_ = door_->port();
        st_ = std::make_shared<State>();
        st_->store = store; st_->kbit = kbit_;
        std::shared_ptr<State> sp = st_;
        dnos::TcpDoor* d = door_.get();
        th_ = std::thread([sp, d] {
            while (!sp->stop.load()) {
                intptr_t peer = d->accept(200);
                if (peer == -1) continue;
                if (sp->active.load() >= AT_ONCE) {   // SV-I4: a fifth is told, and closed
                    const string r = refusal(503);
                    dnos::tcp_send(peer, r.data(), r.size(), 200);
                    dnos::tcp_close(peer);
                    continue;
                }
                sp->active++;
                std::thread([sp, peer] { one(sp, peer); dnos::tcp_close(peer); sp->active--; }).detach();
            }
        });
        return true;
    }
    // closed: no new request; every answer under way ends within a second (SV-I3)
    void stop() {
        if (!st_) return;
        st_->stop = true;
        if (th_.joinable()) th_.join();
        door_.reset();
        const uint64_t end = dnos::mono_ms() + 3000;
        while (st_->active.load() > 0 && dnos::mono_ms() < end) std::this_thread::sleep_for(std::chrono::milliseconds(20));
        st_.reset(); port_ = 0;
    }
    void limit(uint64_t kbit) { kbit_ = kbit; if (st_) st_->kbit = kbit; }
    bool open() const { return (bool)st_; }
    int port() const { return port_; }
    int active() const { return st_ ? st_->active.load() : 0; }
private:
    std::unique_ptr<dnos::TcpDoor> door_;
    std::shared_ptr<State> st_;
    std::thread th_;
    uint64_t kbit_ = 0;
    int port_ = 0;
};

}   // namespace dnserve
