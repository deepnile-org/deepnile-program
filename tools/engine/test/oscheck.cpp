// oscheck: os.h's calls on their own, on whichever system it is built (docs/program-spec.md 51: the seam's proof on each
// system). Built with the core's headers (tuf.h, fetch.h, part.h, history.h) so they are compiled there too.
//   oscheck files DIR                                   a round of the file layer in DIR (made, then emptied)
//   oscheck sha256 TEXT                                 the SHA-256 of TEXT, hex
//   oscheck verify KEYTYPE SCHEME PEMFILE MSGFILE SIGFILE   "good" or "bad" (TUF's ECDSA and RSA-PSS keys)
//   oscheck get URL                                     one GET: its status, its Date, its length and the body's SHA-256
//   oscheck seal                                        a test seed sealed: "sealed N bytes", "tpm N bytes" (Linux, 102),
//                                                       "plain N bytes" or "refused"
//   oscheck children DIR                                a child's exit code and log, a child killed, a missing program refused
//   oscheck pipes DIR                                   a child's exact environment, its output and input as pipes (P35)
//   oscheck channel TAG                                 the channel opened, a second open refused as held, one line each way
//   oscheck system DIR                                  every reading of step 5, one "name value" line each (DIR's disk)
//   oscheck autostart PROGRAM                           Linux only: the entry for PROGRAM found, switched off, then on
//   oscheck clock                                       step 5b's clocks: UTC dates of known times, now, the monotonic
//                                                       clock, the next local midnight ahead
//   oscheck folder DIR                                  step 5b's folders: make_dir, list_dir, full_path, is_full, the
//                                                       lock held and a second holder refused, an IPv6 address read
// Exit 0 when the call did what it says, 1 otherwise.
#include "../os.h"
#include "../tuf.h"
#include "../fetch.h"
#include "../part.h"
#include "../history.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <ctime>
#include <string>
#include <thread>
#ifndef _WIN32
#include <sys/socket.h>
#include <sys/un.h>
#endif

using std::string;

static int fail(const char* what) { printf("FAIL %s\n", what); return 1; }

static int files(const string& dir8) {
    dnos::Path d = dnos::join(dnos::from_utf8(dir8), DN_T("oscheck"));
    dnos::mkdirs(dnos::join(d, DN_T("a"), DN_T("b")));
    if (!dnos::exists(dnos::join(d, DN_T("a"), DN_T("b")))) return fail("mkdirs");
    dnos::Path f = dnos::join(d, DN_T("one.txt")), g = dnos::join(d, DN_T("two.txt")), h = dnos::join(d, DN_T("three.txt"));
    if (!dnos::write_whole(f, "first\n")) return fail("write_whole");
    if (!dnos::write_whole(f, "second, longer\n")) return fail("write_whole over");
    if (dnos::exists(f + DN_T(".tmp"))) return fail("a temporary left");
    string got;
    if (!dnos::read_file(f, got) || got != "second, longer\n") return fail("read_file");
    if (dnos::read_file(f, got, 4)) return fail("read_file past its cap");
    if (dnos::size(f) != 15) return fail("size");
    dnos::File n;
    if (n.open_new(f)) return fail("open_new over a file");
    if (!n.open_new(g) || !n.write("abcdef", 6) || !n.flush()) return fail("open_new");
    n.close();
    dnos::File u;
    if (!u.open_existing(g) || u.length() != 6 || !u.truncate(3) || !u.write("XY", 2) || !u.flush()) return fail("open_existing, truncate");
    u.close();
    if (!dnos::read_file(g, got) || got != "abcXY") return fail("truncate then write");
    dnos::File r; char b[8]; size_t k = 0;
    if (!r.open_read(g) || !r.seek(3) || !r.read(b, sizeof b, k) || k != 2 || string(b, 2) != "XY") return fail("seek, read");
    r.close();
    if (!dnos::hard_link(g, h) || dnos::size(h) != 5) return fail("hard_link");
    if (!dnos::copy_file(f, dnos::join(d, DN_T("four.txt"))) || dnos::size(dnos::join(d, DN_T("four.txt"))) != 15) return fail("copy_file");
    if (!dnos::rename_over(dnos::join(d, DN_T("four.txt")), g) || dnos::size(g) != 15 || dnos::exists(dnos::join(d, DN_T("four.txt")))) return fail("rename_over");
    if (dnos::disk_free(dnos::join(d, DN_T("not"), DN_T("yet"))) == 0) return fail("disk_free");
    if (dnos::parent(f) != d) return fail("parent");
    for (auto x : {f, g, h}) dnos::remove(x);
    if (dnos::exists(f)) return fail("remove");
    unsigned char rnd[64] = {}; unsigned char zero[64] = {};
    if (!dnos::random(rnd, sizeof rnd) || memcmp(rnd, zero, 64) == 0) return fail("random");
    dnos::wipe(rnd, sizeof rnd);
    if (memcmp(rnd, zero, 64) != 0) return fail("wipe");
    printf("files ok\n");
    return 0;
}

static bool wait_end(dnos::Proc& p, int& code, int ms) {
    for (int i = 0; i < ms / 20; i++) { if (p.ended(code)) return true; std::this_thread::sleep_for(std::chrono::milliseconds(20)); }
    return false;
}
static int children(const string& dir8) {
    dnos::Path log = dnos::join(dnos::from_utf8(dir8), DN_T("oscheck-child.log"));
#ifdef _WIN32
    std::vector<string> a = {"cmd", "/c", "echo child says hi& exit 3"}, b = {"ping", "-n", "60", "127.0.0.1"};
#else
    std::vector<string> a = {"sh", "-c", "echo child says hi; exit 3"}, b = {"sleep", "60"};
#endif
    dnos::Proc p; string why; int code = -1;
    if (!p.start(a, "", log, why)) { printf("FAIL start: %s\n", why.c_str()); return 1; }
    if (!wait_end(p, code, 10000) || code != 3) { printf("FAIL the exit code: %d\n", code); return 1; }
    string got;
    if (!dnos::read_file(log, got) || got.find("child says hi") == string::npos) return fail("the child's log");
    dnos::Proc q;
    if (!q.start(b, "", log, why) || !q.running()) return fail("a long child");
    q.kill();
    if (!wait_end(q, code, 10000) || q.running()) return fail("a killed child still running");
    dnos::Proc r;
    if (r.start({"no-such-program-dn-oscheck"}, "", log, why)) return fail("a missing program started");
    if (why.find("refused") == string::npos) return fail("the missing program's reason");
    dnos::remove(log);
    printf("children ok\n");
    return 0;
}
// P35 (section 52): a child with exactly the environment given (one of the engine's own variables absent), its standard
// output read from a pipe, its input written to one and then closed, its errors still in its log
static int pipes(const string& dir8) {
    dnos::Path log = dnos::join(dnos::from_utf8(dir8), DN_T("oscheck-pipes.log"));
#ifdef _WIN32
    _putenv("DN_OSCHECK_PARENT=leaked");
    char sr[MAX_PATH]; GetEnvironmentVariableA("SystemRoot", sr, MAX_PATH);
    string root = sr;
    std::vector<string> env = {"DN_OSCHECK=seen", "PATH=" + root + "\\System32", "SystemRoot=" + root};
    std::vector<string> a = {root + "\\System32\\cmd.exe", "/d", "/c", "echo env=%DN_OSCHECK% parent=%DN_OSCHECK_PARENT%& more& echo oops 1>&2"};
#else
    setenv("DN_OSCHECK_PARENT", "leaked", 1);
    std::vector<string> env = {"DN_OSCHECK=seen", "PATH=/usr/bin:/bin"};
    std::vector<string> a = {"/bin/sh", "-c", "echo env=$DN_OSCHECK parent=${DN_OSCHECK_PARENT-none}; cat; echo oops 1>&2"};
#endif
    std::unique_ptr<dnos::Pipe> out, in;
    dnos::ProcIo io; io.env = &env; io.out = &out; io.in = &in;
    dnos::Proc p; string why; int code = -1;
    if (!p.start(a, "", log, why, io) || !out || !in) { printf("FAIL start: %s\n", why.c_str()); return 1; }
    if (!in->write("hello pipe\n", 11)) return fail("the write to the child's input");
    in->close();
    string got; char b[512]; size_t k = 0;
    while (out->read(b, sizeof b, k)) got.append(b, k);
    if (!wait_end(p, code, 10000)) return fail("the child did not end");
    string lg; dnos::read_file(log, lg);
    for (auto& ch : got) if (ch == '\r') ch = ' ';
#ifdef _WIN32
    bool clean = got.find("parent=%DN_OSCHECK_PARENT%") != string::npos;
#else
    bool clean = got.find("parent=none") != string::npos;
#endif
    if (got.find("env=seen") == string::npos) { printf("FAIL the environment given: %s\n", got.c_str()); return 1; }
    if (!clean) { printf("FAIL an engine variable reached the child: %s\n", got.c_str()); return 1; }
    if (got.find("hello pipe") == string::npos) { printf("FAIL the input: %s\n", got.c_str()); return 1; }
    if (lg.find("oops") == string::npos || got.find("oops") != string::npos) return fail("the errors not in the log alone");
    dnos::remove(log);
    printf("pipes ok\n");
    return 0;
}
static int channel(const string& tag) {
    string name = dnos::channel_name(tag);
    dnos::Listener l; unsigned long err = 0;
    if (l.open(name, 2, err) != 0) { printf("FAIL open: error %lu\n", err); return 1; }
    dnos::Listener l2;   // while the name waits for its first client (F04); on Linux its probe is a connection that ends at once
    if (l2.open(name, 2, err) != 2) return fail("a second open of the same name not refused as held (F04)");
    std::atomic<bool> stop{false};
    string heard;
    std::thread client([&] {   // a client as the frame is one: connect, a line, the answer
#ifdef _WIN32
        HANDLE h = INVALID_HANDLE_VALUE;
        for (int i = 0; i < 100 && h == INVALID_HANDLE_VALUE; i++) {
            h = CreateFileW(dnos::from_utf8(name).c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
            if (h == INVALID_HANDLE_VALUE) std::this_thread::sleep_for(std::chrono::milliseconds(20));
        }
        DWORD k = 0; char b[64];
        if (h != INVALID_HANDLE_VALUE && WriteFile(h, "ping\n", 5, &k, nullptr) && ReadFile(h, b, sizeof b, &k, nullptr)) heard.assign(b, k);
        if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
#else
        int c = ::socket(AF_UNIX, SOCK_STREAM, 0);
        sockaddr_un a{}; a.sun_family = AF_UNIX; memcpy(a.sun_path, name.c_str(), name.size() + 1);
        if (c >= 0 && ::connect(c, (sockaddr*)&a, sizeof a) == 0 && ::send(c, "ping\n", 5, 0) == 5) {
            char b[64]; ssize_t k = ::recv(c, b, sizeof b, 0);
            if (k > 0) heard.assign(b, (size_t)k);
        }
        if (c >= 0) ::close(c);
#endif
    });
    std::unique_ptr<dnos::Conn> c;
    string line; char b[64]; size_t k = 0;
    for (int tries = 0; tries < 3 && line.empty(); tries++) {   // a connection that ends with no line (the probe) is let go
        c = l.accept(stop);
        if (!c) break;
        while (line.find('\n') == string::npos && c->read(b, sizeof b, k) && k) line.append(b, k);
        if (line.empty()) c->close();
    }
    bool wrote = c && !line.empty() && c->write("pong\n", 5);
    client.join();
    if (c) c->close();
    stop = true;
    l.close();
    if (line != "ping\n" || !wrote || heard != "pong\n") { printf("FAIL the line each way: heard %zu bytes, answered %zu\n", line.size(), heard.size()); return 1; }
    printf("channel ok\n");
    return 0;
}

static int system_(const string& dir8) {   // step 5's readings, printed for the test to judge
    dnos::Memory m = dnos::memory();
    printf("memory %llu %llu\n", (unsigned long long)m.total, (unsigned long long)m.free);
    dnos::Disk d = dnos::disk(dnos::from_utf8(dir8));
    printf("disk %d %llu %llu\n", d.known ? 1 : 0, (unsigned long long)d.free, (unsigned long long)d.total);
    dnos::OsVersion v = dnos::os_version();
    printf("os %u.%u.%u\n", v.major, v.minor, v.build);
    printf("arch %s\n", dnos::arch().c_str());
    printf("cpus %u\n", dnos::logical_processors());
    printf("processor %s\n", dnos::processor().c_str());
    printf("self %s\n", dnos::to_utf8(dnos::self_path()).c_str());
    printf("home %s\n", dnos::to_utf8(dnos::home()).c_str());
    printf("data %s\n", dnos::to_utf8(dnos::data_root()).c_str());
    printf("date %s\n", dnos::local_date().c_str());
    printf("minutes %d\n", dnos::local_minutes());
    double idle = 0; bool full = false;
    if (dnos::idle_seconds(idle)) printf("idle %.0f\n", idle); else printf("idle unknown\n");
    if (dnos::full_screen(full)) printf("full_screen %d\n", full ? 1 : 0); else printf("full_screen unknown\n");
    std::vector<dnos::Card> cs = dnos::cards();
    printf("cards %zu\n", cs.size());
    for (auto& c : cs) printf("card %s | %s | %llu | %s\n", c.name.c_str(), c.driver.c_str(), (unsigned long long)c.own_bytes, c.free_known ? std::to_string(c.free_bytes).c_str() : "unknown");
    printf("internet %s\n", dnos::internet().c_str());
    dnos::Power p = dnos::power();
    printf("power %d %d %d\n", p.known ? 1 : 0, p.on_battery ? 1 : 0, p.battery_pct);
    return 0;
}
static int autostart(const string& program) {
#ifdef _WIN32
    (void)program; printf("not on Windows: the start suite covers the Run key\n"); return 1;
#else
    std::vector<string> e = dnos::autostart_entries(dnos::from_utf8(program));
    if (e.size() != 1 || e[0] != "deepnile") return fail("the entry not found");
    if (!dnos::autostart_on(e[0])) return fail("on at first");
    if (!dnos::autostart_set(e[0], false) || dnos::autostart_on(e[0])) return fail("switched off");
    if (dnos::autostart_entries(dnos::from_utf8(program)).size() != 1) return fail("the entry lost when off");
    if (!dnos::autostart_set(e[0], true) || !dnos::autostart_on(e[0])) return fail("switched on again");
    printf("autostart ok\n");
    return 0;
#endif
}

static string utc_text(double t) {
    dnos::Utc u = dnos::utc_parts(t);
    char b[40]; snprintf(b, sizeof b, "%04d-%02d-%02dT%02d:%02d:%02d.%03d", u.year, u.month, u.day, u.hour, u.minute, u.second, u.ms);
    return b;
}
static int clock_() {
    struct { double t; const char* want; } v[] = {
        {0, "1970-01-01T00:00:00.000"}, {951782400, "2000-02-29T00:00:00.000"}, {1709164800.5, "2024-02-29T00:00:00.500"},
        {-1.5, "1969-12-31T23:59:58.500"}, {4102444799.0, "2099-12-31T23:59:59.000"}, {1764115200 + 86399, "2025-11-26T23:59:59.000"}};
    for (auto& x : v) if (utc_text(x.t) != x.want) { printf("FAIL utc_parts(%.3f): %s, not %s\n", x.t, utc_text(x.t).c_str(), x.want); return 1; }
    double now = dnos::unix_now(), sys = (double)time(nullptr);
    if (now < sys - 2 || now > sys + 2) { printf("FAIL unix_now %.3f against time() %.0f\n", now, sys); return 1; }
    uint64_t a = dnos::mono_ms(); std::this_thread::sleep_for(std::chrono::milliseconds(100)); uint64_t b = dnos::mono_ms();
    if (b < a + 80 || b > a + 2000) { printf("FAIL mono_ms: %llu ms over a 100 ms sleep\n", (unsigned long long)(b - a)); return 1; }
    double mid = dnos::next_local_midnight();
    if (mid <= now || mid > now + 86400 + 3600) { printf("FAIL next_local_midnight %.0f s ahead\n", mid - now); return 1; }
    printf("clock ok\n");
    return 0;
}
static int folder(const string& dir8) {
    dnos::Path d = dnos::join(dnos::from_utf8(dir8), DN_T("folder"));
    if (!dnos::make_dir(d) || !dnos::make_dir(d)) return fail("make_dir, made and there already");
    if (!dnos::make_dir(dnos::join(d, DN_T("sub"))) || !dnos::write_whole(dnos::join(d, DN_T("a.txt")), "abc") || !dnos::write_whole(dnos::join(d, DN_T("b.log")), "")) return fail("the folder's files");
    std::vector<dnos::Entry> es = dnos::list_dir(d);
    std::sort(es.begin(), es.end(), [](const dnos::Entry& x, const dnos::Entry& y) { return x.name < y.name; });
    double now = dnos::unix_now();
    if (es.size() != 3 || es[0].name != DN_T("a.txt") || es[0].dir || es[0].size != 3 || es[1].name != DN_T("b.log") || es[1].size != 0 ||
        es[2].name != DN_T("sub") || !es[2].dir || es[0].mtime < now - 60 || es[0].mtime > now + 60) return fail("list_dir");
    if (!dnos::list_dir(dnos::join(d, DN_T("none"))).empty()) return fail("list_dir of a missing folder");
    dnos::Path full = dnos::full_path(d);
    if (!dnos::is_full(full) || dnos::is_full(DN_T("relative")) || dnos::full_path(dnos::join(d, DN_T("sub"), DN_T(".."), DN_T("a.txt"))) != dnos::join(full, DN_T("a.txt")))
        return fail("full_path, is_full");
    dnos::Path lp = dnos::join(d, DN_T("x.lock"));
    {
        dnos::Lock l1, l2;
        if (l1.hold(lp) != 0) return fail("the lock held");
        if (l2.hold(lp) != 1) return fail("a second holder not refused");
        if (!l1.write("123\n")) return fail("the lock's text");
        l1.close();
        if (l2.hold(lp) != 0) return fail("the lock let go");
    }
    string got;
    if (!dnos::read_file(lp, got) || got != "123\n") return fail("the lock's text read back");
    unsigned char ip[16];
    if (!dnos::parse_ipv6("2a01:4f8::1", ip) || ip[0] != 0x2a || ip[1] != 0x01 || ip[2] != 0x04 || ip[3] != 0xf8 || ip[15] != 1) return fail("parse_ipv6");
    if (dnos::parse_ipv6("203.0.113.5", ip) || dnos::parse_ipv6("2a01::4f8::1", ip)) return fail("parse_ipv6 took a bad one");
    for (auto x : {DN_T("a.txt"), DN_T("b.log"), DN_T("x.lock")}) dnos::remove(dnos::join(d, x));
    printf("folder ok\n");
    return 0;
}

int main(int argc, char** argv) {
    if (argc < 2) { fprintf(stderr, "oscheck files DIR | sha256 TEXT | verify KT SCHEME PEM MSG SIG | get URL | seal | children DIR | channel TAG | system DIR | autostart PROGRAM\n"); return 2; }
    string c = argv[1];
    if (c == "files" && argc == 3) return files(argv[2]);
    if (c == "sha256" && argc == 3) { printf("%s\n", dnos::sha256_hex(argv[2]).c_str()); return 0; }
    if (c == "verify" && argc == 7) {
        string pem, msg, sig;
        if (!dnos::read_file(dnos::from_utf8(argv[4]), pem) || !dnos::read_file(dnos::from_utf8(argv[5]), msg) || !dnos::read_file(dnos::from_utf8(argv[6]), sig)) return fail("reading the files");
        bool ok = dnos::verify_pubkey(argv[2], argv[3], pem, msg, sig);
        printf("%s\n", ok ? "good" : "bad");
        return 0;
    }
    if (c == "get" && argc == 3) {
        dnos::Http h; dnos::Limits lim;
        if (!h.send("GET", argv[2], "Accept-Encoding: identity\r\n", "", lim, false, "oscheck")) { printf("no answer\n"); return 1; }
        int64_t dt = 0; bool dated = h.date(dt);
        string body; char b[4096]; size_t k = 0;
        while (h.read(b, sizeof b, k) && k) body.append(b, k);
        printf("status %d, date %s, %zu bytes, sha256 %s\n", h.status(), dated ? "yes" : "no", body.size(), dnos::sha256_hex(body).c_str());
        return 0;
    }
    if (c == "children" && argc == 3) return children(argv[2]);
    if (c == "pipes" && argc == 3) return pipes(argv[2]);
    if (c == "channel" && argc == 3) return channel(argv[2]);
    if (c == "system" && argc == 3) return system_(argv[2]);
    if (c == "autostart" && argc == 3) return autostart(argv[2]);
    if (c == "clock") return clock_();
    if (c == "rewrite" && argc == 4) {   // program-spec 52, part 2d: write_whole over a file another program may hold open
        uint64_t t0 = dnos::mono_ms();
        bool ok = dnos::write_whole(dnos::from_utf8(argv[2]), argv[3]);
        printf("%s %llu\n", ok ? "ok" : "failed", (unsigned long long)(dnos::mono_ms() - t0));
        return ok ? 0 : 1;
    }
    if (c == "folder" && argc == 3) return folder(argv[2]);
    if (c == "seal") {
        unsigned char seed[32]; for (int i = 0; i < 32; i++) seed[i] = (unsigned char)i;
        string b;
        dnos::Seal s = dnos::seal_key(seed, "oscheck", b);   // E.9: sealed, plain (no keyring here) or refused
        if (s == dnos::Seal::REFUSED) { printf("refused\n"); return 0; }
        bool hex = b.size() == 65 && b.back() == '\n';
        for (size_t i = 0; hex && i < 64; i++) hex = b[i] == "0123456789abcdef"[(seed[i / 2] >> (i % 2 ? 0 : 4)) & 15];
        if (s == dnos::Seal::PLAIN) printf("plain %zu bytes%s\n", b.size(), hex ? ", the seed's hex" : ", NOT the seed's hex");
        else if (s == dnos::Seal::TPM) printf("tpm %zu bytes%s\n", b.size(), b.compare(0, 5, "DNK1T") == 0 ? "" : ", NOT DNK1T");   // 102 (9e.1)
        else printf("sealed %zu bytes\n", b.size());
        return 0;
    }
    return 2;
}
