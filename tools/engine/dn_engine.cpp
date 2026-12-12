// dn-engine: the DeepNile program's background engine, its core on Windows (round P2; docs/program-spec.md 2-5 and
// 24; docs/runner-spec.md 3-6 and 11). One a user. It holds the data folder's lock, opens the private channel (a
// named pipe for this user alone, with a token), keeps the log, the settings and the state, and supervises its
// children: each in a job object that dies with the engine, restarted by the runner's rules, stopped by Ctrl+Break
// then killed after 10 s. It opens no TCP port (P-I40).
//
//   dn-engine [--data DIR] [--children FILE] [--test [--time-scale F] [--log-cap-mb N]]
//   dn-engine --selftest
//
// Exit codes: 0 a clean stop; 2 another engine holds the lock; 4 the channel's name is taken (F04); 5 the data
// folder cannot be used; 1 anything else.
#include <algorithm>
#include <cctype>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <deque>
#include <functional>
#include <future>
#include <map>
#include <memory>
#include <mutex>
#include <random>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include "json.h"
#include "os.h"                 // the seam to the system (section 51)
#include "der.h"                // the public keys' DER, read where the system takes the key itself (74)
#include "../mt-dir/mt-card.h"   // the network's own owner messages and key loader (directory-spec 3b), read as they are
#include "bip39_words.h"          // made by build-msvc.ps1 from data\bip39-english.txt, its SHA-256 checked (section 30)
#include "history.h"              // the history's store (sections 13 and 34), shared with the suite's histcheck
#include "serve.h"                // a holder serves its store (section 147, P146)
#include "histseal.h"             // the history key sealed for a device's link key (section 94.2, P84)

using dn::J;
using std::string;
using Path = dnos::Path;

static const char* VERSION = "0.1.113";   // (P158, plan 12 step 6: Linux's idle time, the X server before a kept logind (88.2); 0.1.112 was P157's)
static const char* ROUND = "P158";   // (P153, plan 12: the look, the other kinds' sums, the compiled refuse list; section 174; P158 set it with 0.1.113 after the fact: its first builds said P157)
static const int MAJOR = 1, MINOR = 0;
static const size_t MAX_LINE = 4u << 20;     // 4.2: a line of at most 4 MiB
static const int MAX_CLIENTS = 8;            // 4.2
static const size_t EVENT_QUEUE = 1024;      // 4.2: then one `lost` event

// ---------------------------------------------------------------- small helpers

static Path W(const string& s) { return dnos::from_utf8(s); }   // a path from UTF-8 (os.h, 51)
static string U(const Path& p) { return dnos::to_utf8(p); }
static uint64_t mono_ms() { return dnos::mono_ms(); }
static double unix_now() { return dnos::unix_now(); }   // os.h (51, step 5b)
static string iso_now() {
    dnos::Utc t = dnos::utc_parts(unix_now());
    char b[96];   // room for any int in every field (g++'s -Wformat-truncation, 51 step 5b)
    snprintf(b, sizeof b, "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ", t.year, t.month, t.day, t.hour, t.minute, t.second, t.ms);
    return b;
}
static string day_now() { dnos::Utc t = dnos::utc_parts(unix_now()); char b[96]; snprintf(b, sizeof b, "%04d-%02d-%02d", t.year, t.month, t.day); return b; }
static string hex(const unsigned char* p, size_t n) { static const char* h = "0123456789abcdef"; string s; for (size_t i = 0; i < n; i++) { s += h[p[i] >> 4]; s += h[p[i] & 15]; } return s; }
static bool random_bytes(unsigned char* p, size_t n) { return dnos::random(p, n); }   // os.h (program-spec 51)
static string sha256_hex(const string& data) { return dnos::sha256_hex(data); }
static bool ct_equal(const string& a, const string& b) {  // 4.1: compared in constant time
    if (a.size() != b.size()) return false;
    unsigned char d = 0;
    for (size_t i = 0; i < a.size(); i++) d |= (unsigned char)(a[i] ^ b[i]);
    return d == 0;
}
static bool read_file(const Path& path, string& out, size_t cap = 64u << 20) { return dnos::read_file(path, out, cap); }   // os.h (51)
// a temporary file, flushed, then a rename over the old one: the old file stays whole if anything fails (F07)
static bool write_atomic(const Path& path, const string& data) { return dnos::write_whole(path, data); }
static string user_sid() { return dnos::user_id(); }   // os.h (51, step 4)

// ---------------------------------------------------------------- masking public addresses (16; log.tail)

static bool v4_public(int a, int b) {
    if (a == 0 || a == 10 || a == 127 || a >= 224) return false;
    if (a == 100 && b >= 64 && b <= 127) return false;   // shared address space (carrier NAT)
    if (a == 169 && b == 254) return false;
    if (a == 172 && b >= 16 && b <= 31) return false;
    if (a == 192 && b == 168) return false;
    return true;
}
static string stand_in(const string& addr, std::map<string, string>& seen) {
    auto it = seen.find(addr);
    if (it != seen.end()) return it->second;
    string s = "addr-" + std::to_string(seen.size() + 1);
    seen[addr] = s;
    return s;
}
// every public IPv4 address, and every IPv6 address in 2000::/3, becomes a stand-in the same within one call's map
static string mask_line(const string& in, std::map<string, string>& seen) {
    string out;
    size_t i = 0, n = in.size();
    auto isw = [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '.' || c == '_'; };
    while (i < n) {
        char c = in[i];
        bool start = (i == 0 || !isw(in[i - 1]));
        if (start && ((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F') || c == ':')) {
            // IPv4: four groups of one to three digits
            size_t j = i; int oct[4]; int k = 0; bool ok = true;
            for (; k < 4; k++) {
                size_t s = j; int v = 0;
                while (j < n && in[j] >= '0' && in[j] <= '9' && j - s < 3) { v = v * 10 + (in[j] - '0'); j++; }
                if (j == s || v > 255) { ok = false; break; }
                oct[k] = v;
                if (k < 3) { if (j < n && in[j] == '.') j++; else { ok = false; break; } }
            }
            if (ok && k == 4 && !(j < n && ((in[j] >= '0' && in[j] <= '9') || (in[j] == '.' && j + 1 < n && in[j + 1] >= '0' && in[j + 1] <= '9')))) {
                string a = in.substr(i, j - i);
                out += v4_public(oct[0], oct[1]) ? stand_in(a, seen) : a;
                i = j;
                continue;
            }
            // IPv6: a run of hex digits and colons with at least two colons
            j = i; int colons = 0;
            while (j < n && ((in[j] >= '0' && in[j] <= '9') || (in[j] >= 'a' && in[j] <= 'f') || (in[j] >= 'A' && in[j] <= 'F') || in[j] == ':')) { if (in[j] == ':') colons++; j++; }
            if (colons >= 2 && j - i >= 3) {
                string a = in.substr(i, j - i);
                while (!a.empty() && a.back() == ':' && a.size() > 2 && a[a.size() - 2] != ':') a.pop_back();
                unsigned char x[16];
                if (dnos::parse_ipv6(a, x)) {   // os.h (51, step 5b)
                    bool pub = (x[0] & 0xE0) == 0x20;
                    out += pub ? stand_in(a, seen) : a;
                    i += a.size();
                    continue;
                }
            }
        }
        out += c; i++;
    }
    return out;
}

// ---------------------------------------------------------------- the engine's settings and the paths

struct Paths { Path data, run, logs; };
static Paths P;
static bool g_test = false;
static double g_scale = 1.0;
static uint64_t g_log_cap = 200ull << 20;
static uint64_t scaled(double seconds) { return (uint64_t)std::max(1.0, seconds * 1000.0 * g_scale); }

// ---------------------------------------------------------------- the log (16): written before any client hears

class Log {
    std::mutex mu;
    dnos::File f;                             // os.h's open_append (51, step 5b)
    string day;
    void open_today() {
        string d = day_now();
        if (d == day && f.ok()) return;
        f.close();
        day = d;
        f.open_append(dnos::join(P.logs, W("engine-" + d + ".log")));
    }
public:
    void line(const string& kind, const string& text) {
        std::lock_guard<std::mutex> g(mu);
        open_today();
        string s = iso_now() + " " + kind + " " + text + "\n";
        if (f.ok()) f.write(s.data(), s.size());
    }
    Path today_path() { return dnos::join(P.logs, W("engine-" + day_now() + ".log")); }
    void close() { std::lock_guard<std::mutex> g(mu); f.close(); }
};
static Log LOG;
// problem reports (reports.inc; docs/problems-spec.md part A): declared here, the faults are found before it is included
static void report_fault(const string& kind, const string& part, const string& code);
static string rep_part_of_child(const string& name);

// 16: kept 14 days and at most the cap (200 MB) in all; the oldest go first; a file still open is left
static bool ends_with(const string& s, const string& e) { return s.size() >= e.size() && s.compare(s.size() - e.size(), e.size(), e) == 0; }
static void rotate_logs() {
    struct F { Path path; uint64_t size; double t; };
    std::vector<F> fs;
    for (auto& e : dnos::list_dir(P.logs))   // os.h (51, step 5b)
        if (!e.dir && ends_with(U(e.name), ".log")) fs.push_back({dnos::join(P.logs, e.name), e.size, e.mtime});
    std::sort(fs.begin(), fs.end(), [](const F& a, const F& b) { return a.t < b.t; });
    double now = unix_now(), age = 14.0 * 24 * 3600;
    uint64_t total = 0; for (auto& x : fs) total += x.size;
    int removed = 0;
    for (auto& x : fs) {
        bool old = now > x.t && now - x.t > age;
        if (old || total > g_log_cap) {
            if (dnos::remove(x.path)) { total -= x.size; removed++; }
        }
    }
    if (removed) LOG.line("LOGS", "removed " + std::to_string(removed) + " old files; " + std::to_string(total >> 10) + " KB kept");
}

// ---------------------------------------------------------------- the state and the clients

enum class ES { STARTING, READY, DEGRADED, STOPPING };
static const char* es_name(ES s) { return s == ES::STARTING ? "STARTING" : s == ES::READY ? "READY" : s == ES::DEGRADED ? "DEGRADED" : "STOPPING"; }

struct Client;
static std::mutex g_mu;                       // the engine's state, the children, the settings, the client list
static std::condition_variable g_cv;
static ES g_state = ES::STARTING;
static string g_since = iso_now();
static string g_what;                         // what is wrong, when DEGRADED
static J g_settings = J::obj();               // engine.json
static J g_first = J::obj();                  // the first run (section 29), kept in state.json
static std::vector<std::shared_ptr<Client>> g_clients;
static std::atomic<bool> g_stop{false};
static string g_token, g_pipe;
static std::mutex g_stopped_mu;               // the stop is complete (the system's end of session waits on it)
static std::condition_variable g_stopped_cv;
static bool g_stopped = false;

struct LegalDoc { const char* id; const char* version; };
static const LegalDoc LEGAL[] = {{"terms", "0.1"}, {"privacy", "0.1"}, {"aup", "0.1"}};   // drafts (decision 183)

// ---------------------------------------------------------------- the start at sign-in (section 37)
// our entries: the system's start entries (Windows' Run values in HKCU) whose command starts the frame from the
// engine's own folder (AS-I1)
static std::vector<string> start_entries() {   // os.h (51, step 5): this user's entries that start dn-shell from our folder
    dnos::Path self = dnos::self_path();
    return dnos::autostart_entries(dnos::join(dnos::parent(self), dnos::frame_name()));   // its name: os.h (M5a)
}
static bool start_approved(const string& name) { return dnos::autostart_on(name); }
static bool start_set(const string& name, bool on) { return dnos::autostart_set(name, on); }

static J prefs_obj() {
    J p = J::obj();
    const J* s = g_settings.get("prefs");
    p.set("language", s ? s->str("language", "en") : "en");
    p.set("theme", s ? s->str("theme", "system") : "system");
    // the switch is Windows' own when the entry exists (AS-I2); else what the owner chose is only stored
    auto es = start_entries();
    bool on = s ? s->flag("autostart", true) : true;
    if (!es.empty()) { on = true; for (auto& e : es) if (!start_approved(e)) on = false; }
    p.set("autostart", on);
    p.set("autostart_entry", !es.empty());
    p.set("reports", s ? s->flag("reports", true) : true);   // problems-spec 4: on unless turned off
    p.set("updates", s && s->str("updates", "auto") == "ask" ? "ask" : "auto");   // section 42.4
    return p;
}
static bool legal_agreed() {
    const J* a = g_settings.get("legal");
    if (!a) return false;
    for (auto& d : LEGAL) if (a->str(d.id) != d.version) return false;
    return true;
}
static bool save_settings(const J& s) { return write_atomic(dnos::join(P.data, DN_T("engine.json")), dn::dump(s) + "\n"); }

// ---------------------------------------------------------------- the children (5.2; runner-spec 3-6, 11)

enum class CS { WAITING, STARTING, UP, STOPPING, BACKOFF, REFUSED, REFUSED_STOPPED, CRASH_LOOP, STOPPED };
static const char* cs_name(CS s) {
    switch (s) {
        case CS::WAITING: return "waiting"; case CS::STARTING: return "starting"; case CS::UP: return "up";
        case CS::STOPPING: return "stopping"; case CS::BACKOFF: return "backoff"; case CS::REFUSED: return "refused";
        case CS::REFUSED_STOPPED: return "refused_stopped"; case CS::CRASH_LOOP: return "crash_loop"; default: return "stopped";
    }
}

// a child's standard output, read on a thread of its own (section 52, P35): every line to its log; the machine lines
// (mt-node's "EV1 ") kept for the supervisor, which takes them under g_mu (the thread never takes it)
struct Feed {
    std::unique_ptr<dnos::Pipe> pipe;
    dnos::File log;
    bool machine = false;
    bool json = false;                        // part 3: head-serve's events (7z): kept, never written to its log (AS-I3)
    std::mutex mu;
    std::deque<string> lines;
    std::thread t;
};
static void feed_run(Feed* f) {
    string buf; char b[4096]; size_t k = 0;
    auto line = [&](const string& l) {
        if (f->json) {   // its output is the channel alone (HS-I1): an event a line, carrying the words; none is logged
            if (!l.empty() && l[0] == '{') { std::lock_guard<std::mutex> g(f->mu); if (f->lines.size() < 100000) f->lines.push_back(l); }
            else { string n = "[a line that is not an event: " + std::to_string(l.size()) + " bytes, not written here]\n"; f->log.write(n.data(), n.size()); }
            return;
        }
        f->log.write(l.data(), l.size()); f->log.write("\n", 1);
        if (f->machine && (l.compare(0, 4, "EV1 ") == 0 || l.compare(0, 7, "PLACES ") == 0)) { std::lock_guard<std::mutex> g(f->mu); if (f->lines.size() < 10000) f->lines.push_back(l); }   // section 66: a member's PLACES line (member-offer-spec 12)
    };
    while (f->pipe->read(b, sizeof b, k)) {
        buf.append(b, k);
        size_t e;
        while ((e = buf.find('\n')) != string::npos) { string l = buf.substr(0, e); if (!l.empty() && l.back() == '\r') l.pop_back(); line(l); buf.erase(0, e + 1); }
        if (buf.size() > (1u << 20)) { line(buf); buf.clear(); }   // a line past 1 MiB: written as it is
    }
    if (!buf.empty()) line(buf);
}

// section 52, part 2: a run this computer holds whole (held.json's runs, section 47), the member's source; models.inc
// publishes them under g_runs_mu at each write of held.json (a leaf lock: nothing is taken inside it)
struct HeldRun {
    string model, name, key;              // key: "<model>-<A>-<B>"
    int a = 0, b = 0, first = 0, end = 0;  // its units [A, B) and its layers [first, end)
    int k = 0, s0 = 0, last = 0;          // part 3: its model's template: K units tiling [s0, last) (units-spec 8c)
    int u = 0;                            // section 72 (UT-E1): its units' layers when all are U wide (the last may be shorter), else 0
    double positions = 0;                 // part 3: the catalogue's positions (0: not said)
    Path file;
    double mb = 0, mem_mb = 0;            // its MB (the common entry and its units), and section 48's memory estimate (x 1.1)
};
static std::mutex g_runs_mu;
static std::vector<HeldRun> g_runs;
static std::set<string> g_runs_bad;           // section 66 (RM-E2): the keys of runs model.check dropped (a bad file): their members go at once
// section 79 (CC): a catalogue model's template, for every model with a head entry, so a model of which this computer holds
// no run can still be asked by the head's own slices; models.inc publishes them beside the runs, under g_runs_mu
struct RunTmpl { int k = 0, s0 = 0, last = 0, u = 0; double positions = 0; };   // HeldRun's k, s0, last, u and positions
static std::map<string, RunTmpl> g_tmpls;

// part 3: the engine's end of a head's standard input, written on a thread of its own (AS-I4): a line waits in the
// queue, never the engine; the pipe is closed by that thread once the queue is empty and the end was asked
struct HeadIn {
    std::unique_ptr<dnos::Pipe> pipe;
    std::mutex mu;
    std::condition_variable cv;
    std::deque<string> q;
    bool closing = false;
    std::thread t;
    void put(const string& l) { { std::lock_guard<std::mutex> g(mu); if (closing) return; q.push_back(l); } cv.notify_all(); }
    void end() { { std::lock_guard<std::mutex> g(mu); closing = true; } cv.notify_all(); }
    ~HeadIn() { end(); if (t.joinable()) t.join(); }
};
static void head_in_run(HeadIn* w) {
    for (;;) {
        string l;
        {
            std::unique_lock<std::mutex> g(w->mu);
            w->cv.wait(g, [w] { return !w->q.empty() || w->closing; });
            if (w->q.empty()) break;
            l = std::move(w->q.front()); w->q.pop_front();
        }
        if (!w->pipe->write(l.data(), l.size())) break;   // its end closed: the head is gone
    }
    w->pipe->close();   // its input's end: 7z's close
}

struct Child {
    string name;
    // section 52 (P35): a child of the release profile (role null: SC-2's --children, a test's)
    const J* role = nullptr;
    string role_name, kind = "server", check_kind = "tcp", out = "lines", version, degraded, ctl_token;
    std::vector<string> env, stop_ops;
    std::map<string, string> exits;
    double stop_wait_s = 10;
    int stop_phase = 0;                       // 1: its own channel asked; 2: the signal sent
    bool version_seen = false;
    std::unique_ptr<Feed> feed;
    Path log_path; size_t log_off = 0;        // its log, and where it ended at this start (an exit 4's line, part 1b)
    std::future<void> quitting;
    HeldRun run;                              // part 2: a member's run
    bool hold = false, retire = false;        // part 2: not started while held (a removal); dropped once stopped
    bool for_ask = false;                     // section 56 (LA-E1): a member for this computer's asking, not kept
    bool guard_said = false, file_said = false; uint64_t guard_next = 0; int ngl = 0;
    J mev = J::obj();                         // part 2: a member's EV1 states (block-layer-spec 8j): counts and states only
    double place_mb = 0; bool place_said = false; // section 66 (PL-E1): its PLACES line's MB a place (0: not measured)
    int target = 1, cut = 0;                  // PL-E1: its entry in places_runs before the paging watch's cuts (PW-E1)
    bool leaving = false; uint64_t leave_end = 0;   // RM-E1: going by notice; stopped at its sessions' 0 or then
    bool own_keys = false;                    // section 146: its start was given MT_BLOCK_OWN_KEYS (this computer had an owner)
    bool card_restart = false;                // section 67 (CK-E3): started again with the card switch's new values
    const char* card_why = "the owner's graphics card switch";   // what the restart is for: the switch, or the card's set (97.5a)
    uint64_t asked_at = 0, ask_loaded_at = 0, gave_at = 0, last_session_at = 0;   // section 70 (LK-E7): an ask, a load on it, a room asked of another
    bool ask_wait_said = false;
    string stop_why, stop_which;              // section 69 (NS-E1): mt-node's EV1 stop of this start (port_held, which)
    std::unique_ptr<HeadIn> in;               // part 3: a head's input (head-serve's ops)
    std::vector<string> cmd;
    string cwd, check_host, stop_how = "ctrl-break";
    int check_port = 0;
    double start_s = 60;
    std::set<int> exit_ok;
    CS st = CS::WAITING;
    dnos::Proc proc;                          // os.h (51, step 4): the process, its group, its pid
    uint64_t started = 0, next_start = 0, next_check = 0, stop_deadline = 0;
    int fails = 0;
    double backoff = 1;
    std::deque<uint64_t> starts;              // the crash loop's window
    bool restart_after_stop = false;
    J last_exit;
    std::future<bool> probe;
    bool probing = false;
};
static std::vector<std::unique_ptr<Child>> g_children;
static int g_udp_port = 0;                    // mt-node's UDP port (section 52): drawn once, kept in state.json
static std::map<string, int> g_member_ports;  // part 2: each run's door, drawn once and kept in state.json
static std::vector<double> g_start_rates;     // section 68 (SR-E2): the MB/s of the last three members' starts, kept in state.json
static std::map<string, string> g_block_ids;  // section 70 (LK-E5): a held run's field 6 ("HEX FIRST LAST WIDTH") by its key, kept in state.json
static std::map<string, std::vector<string>> g_want_blocks;   // section 72 (CS-E3): a model's head's blocks ("HEX FIRST LAST"), kept in state.json
static double start_rate() {                  // SR-E2: the slowest kept, or 100 MB/s before any (named)
    if (g_start_rates.empty()) return 100.0;
    double r = g_start_rates[0];
    for (double x : g_start_rates) r = std::min(r, x);
    return r;
}
static string start_rate_said() {
    return g_start_rates.empty() ? string("100 MB/s, not yet measured")
                                 : std::to_string((long long)std::llround(start_rate())) + " MB/s, this computer's slowest of its last " + std::to_string(g_start_rates.size()) + " starts";
}
static bool g_offer_public = true;
static bool g_offer_stop_now = false;        // section 147.2 (P146): the offer's stop_now of the last look, for the serve door
static std::atomic<bool> g_use_card{true};    // section 67 (CK-E1): the owner's graphics card used; read by the planner too (g_md_mu's side)            // section 56 (LA-E2): what the offer says now (7.4's PRIVATE)
static Path g_test_runs;                      // part 2: --test-runs FILE (a test's runs as if held)
static J member_obj(const Child& c);          // profile.inc (section 52, part 2)
static void members_share(J& n);
static bool members_any();
static bool members_guarded();
static bool members_kept();                   // section 56 (LA-E1)
static string ask_members_model();           // ask.inc (section 56): the model whose members run for asking
static bool member_may_start(Child& c);
static void member_door_held(Child& c);
static void members_look();
static J places_runs_now(bool zero, int& least);   // profile.inc (section 66, PL-E1): the offer's places_runs
static bool paging_cuts();                    // PW-E1: places given back for the system's paging (7.4's MEMORY)
static void card_switch_changed(bool on);     // section 67 (CK-E3)
static void card_kick();                      // check.inc (97.5a): the card's set looked at again (the switch, the line's metering, the first run)
static void card_keep_for_rollback();         // check.inc (97.5b R2): the card's set kept aside before the rollback's removal
static int g_card_metered = -1;               // 97.5a: the offer's metered last seen by share_look, -1 before the first look
static J head_card_of(const Child& c);        // ask.inc (CK-E4): where its head put itself, or null
static void head_event(Child& c, const string& line);   // ask.inc (section 52, part 3)
static void head_exited(Child& c, int code);
static bool head_values(Child& c, std::map<string, string>& v, string& why);
static void head_stop_ops(Child& c);
static bool sys_children_ok();                 // syspkg.inc (99.6, SY-I4): a system install's folder changing, changed or halted
static void sys_tick(uint64_t now);            // syspkg.inc (99.6): the folder read every 5 s (supervise's, g_mu held)
static bool child_may_start(Child& c) {        // part 2: a member waits for its node and the guard; none while held
    if (c.hold || c.retire) return false;
    if (!sys_children_ok()) return false;
    if (c.kind != "server") return false;      // part 3 (E4): a once or conversation child is started by its owner alone
    return c.role_name == "member" ? member_may_start(c) : true;
}
static J net_obj();                            // profile.inc (section 52)
static J g_profile;                            // section 52: the profile in use (null: none, or refused)
static string g_profile_why;                   // why it was refused ("" when it was not)
static Path g_bin;                             // the release's programs' folder: the engine's own, or --bin in a test
static Path g_profile_file;                    // --profile FILE in a test; else {bin}/profile.json
static J g_check;                              // section 97.4: the install check's result (null until this start's ended)
static bool check_blocks();                    // check.inc (section 97): failed or waiting, no child of the network (IC-I1)
static string check_what();
static void check_forget();                    // check.inc: exit 7 clears the record (E6)
static bool help_fake_check(J& c);             // help.inc: a test's stand-in for state.get's check (97.4, MW24; --test only, HP-I4)
static string exit_action(const Child& c, int code);

static J children_obj() {
    J a = J::arr();
    uint64_t now = mono_ms();
    for (auto& c : g_children) {
        J o = J::obj();
        o.set("name", c->name);
        o.set("state", cs_name(c->st));
        o.set("up_s", (c->st == CS::UP || c->st == CS::STARTING) ? (double)((now - c->started) / 1000) : 0.0);
        o.set("last_exit", c->last_exit);
        if (c->role_name == "member") o.set("member", member_obj(*c));   // part 2
        if (c->role_name == "head-serve") o.set("card", head_card_of(*c));   // section 67 (CK-E4)
        a.push(o);
    }
    return a;
}
// ---------------------------------------------------------------- the identity (10.3, 10.8; round P8: section 30)

static unsigned char g_rec_seed[32];
static bool g_rec_held = false;                // the recovery seed, in memory only until confirmed or skipped (P-I26)
static string g_rec_state = "none";            // none, unconfirmed, confirmed, skipped (kept in state.json)
static Path keyp(const dnos::Char* name) { return dnos::join(P.data, DN_T("keys"), name); }
static bool owner_exists() { return dnos::exists(keyp(DN_T("owner.key"))); }
static bool leave_pending();    // leave.inc (section 96, P86): a join instead under way (keys/left)
static bool leave_offered();    // id.get's `instead`
static J leave_moving_obj();    // id.get's `moving`
static void leave_startup();    // 96.5, before the node starts
static string recovery_state() { return g_rec_state; }
static void rec_wipe() { dnos::wipe(g_rec_seed, sizeof g_rec_seed); g_rec_held = false; }

static string keys_form();   // E.9: "protected", "file" or "none" (below, beside the device key)
// a key file's name, for the log (the path itself names the user's folder)
static string key_name(const Path& path) { string s = U(path); size_t k = s.find_last_of("\\/"); return k == string::npos ? s : s.substr(k + 1); }
// a seed in the protected form of section 29 (Windows' "DNK1" 'D'; Linux's 'S', or the plain form where no keyring
// answers: E.9), never over another file
static bool write_protected_seed(const Path& path, const unsigned char seed[32]) {   // os.h's seal_key (51, step 3; E.9)
    string b, note;
    dnos::Seal s = dnos::seal_key(seed, "DeepNile key", b, &note);
    if (s == dnos::Seal::REFUSED) return false;
    if (!note.empty()) LOG.line("KEYS", "this computer's TPM did not seal it (" + note + ")");   // 102.2: then plain
    dnos::File f;
    if (!f.open_new(path)) { if (!b.empty()) dnos::wipe(&b[0], b.size()); return false; }   // one there already: never touched
    bool ok = f.write(b.data(), b.size()) && f.flush();
    f.close();
    if (!b.empty()) dnos::wipe(&b[0], b.size());   // a plain key's bytes are its secret
    if (!ok) { dnos::remove(path); return false; }   // a key file is whole or not there (the one this call made)
    if (s == dnos::Seal::PLAIN) LOG.line("KEYS", key_name(path) + " is in a file only this user can read: no keyring answers on this computer");
    if (s == dnos::Seal::TPM) LOG.line("KEYS", key_name(path) + " is sealed by this computer's TPM: no keyring answers on this computer");   // 102.2
    return true;
}
// a protected key file back to its key pair (the engine is the one process that reads a key: P-I1)
static bool read_protected_key(const Path& path, mtid::DevKey& k) {
    string raw;
    if (!read_file(path, raw, 1 << 14)) return false;
    uint8_t seed[32];
    std::string bad = mtid::seed_from_bytes(raw, seed, "key");
    dnos::wipe(&raw[0], raw.size());
    if (!bad.empty()) return false;
    mtid::ed25519_keypair(seed, k.sk, k.pk);
    dnos::wipe(seed, 32);
    return true;
}
// section 94.2: this device's static link secret, from its seed (mt-id.h's link_secret, as mt-node's --device-key)
static bool device_link_secret(unsigned char out[32]) {
    string raw;
    if (!read_file(keyp(DN_T("device.key")), raw, 1 << 14)) return false;
    uint8_t seed[32];
    std::string bad = mtid::seed_from_bytes(raw, seed, "key");
    if (!raw.empty()) dnos::wipe(&raw[0], raw.size());
    if (!bad.empty()) { dnos::wipe(seed, 32); return false; }
    mtid::link_secret(seed, out);
    dnos::wipe(seed, 32);
    return true;
}
static string hexs(const std::string& b) { return mtid::hex((const uint8_t*)b.data(), b.size()); }
// section 94.4 (DP-I8): joined, one of the owner's computers that is not its home: no owner key here, and a .owner
// (field 13 and the OWNREC, written by the node at the owner's step) that checks over this device's own key
static bool g_joined = false;
static int g_joined_said = -1;                 // the last state logged, so a .owner that stops checking is said once
static string g_joined_why;
static string g_joined_fp = "-";               // the key files' sizes and times when it was last read ("-": never read)
static string joined_fp() {   // owner.key, device.key and its .owner: names, sizes, times, sorted
    std::map<string, string> m;
    for (auto& e : dnos::list_dir(dnos::join(P.data, DN_T("keys")))) {
        string n = U(e.name);
        if (!e.dir && (n == "owner.key" || n == "device.key" || n == "device.key.owner")) m[n] = std::to_string(e.size) + ":" + std::to_string(e.mtime);
    }
    string fp;
    for (auto& kv : m) fp += kv.first + "=" + kv.second + ";";
    return fp;
}
static void joined_refresh() {
    g_joined_fp = joined_fp();   // read before the files, so a change during the read is seen at the next look
    bool ok = false; string why;
    if (dnos::exists(keyp(DN_T("owner.key")))) why = "home";
    else {
        string raw;
        if (!read_file(keyp(DN_T("device.key.owner")), raw, 4096)) why = "no .owner";
        else {
            size_t nl = raw.find('\n');
            string l1 = nl == string::npos ? raw : raw.substr(0, nl), l2 = nl == string::npos ? "" : raw.substr(nl + 1);
            while (!l2.empty() && (l2.back() == '\n' || l2.back() == '\r' || l2.back() == ' ')) l2.pop_back();
            while (!l1.empty() && (l1.back() == '\r' || l1.back() == ' ')) l1.pop_back();
            string f13(mtcard::OWNF_B, '\0'), rec(mtcard::OWNREC_B, '\0');
            mtid::DevKey d;
            if (!mtid::unhex(l1, (uint8_t*)&f13[0], f13.size()) || !mtid::unhex(l2, (uint8_t*)&rec[0], rec.size())) why = "a .owner of another form";
            else if (!read_protected_key(keyp(DN_T("device.key")), d)) why = "the device key unread";
            else {
                string dev((const char*)d.pk, 32), o1, o2, rk;
                dnos::wipe(d.sk, sizeof d.sk);
                string e1 = mtcard::owner_field_check(f13, dev, o1), e2 = mtcard::ownrec_check(rec, o2, rk);
                ok = e1.empty() && e2.empty() && o1 == o2;
                if (!ok) why = !e1.empty() ? e1 : !e2.empty() ? e2 : "field 13 and the OWNREC name two owners";
            }
        }
    }
    if (ok && g_joined_said != 1) LOG.line("IDENTITY", "this computer is one of its owner's (its .owner checks)");
    else if (!ok && why != "home" && why != "no .owner" && why != g_joined_why)
        LOG.line("IDENTITY", "this computer's .owner does not check (" + why + "): not joined");
    g_joined = ok; g_joined_said = ok ? 1 : 0; g_joined_why = ok ? "" : why;
}
static bool has_identity() {   // 94.4: home or joined; read again whenever a key file changed (DP-I8)
    if (joined_fp() != g_joined_fp) joined_refresh();
    return dnos::exists(keyp(DN_T("owner.key"))) || g_joined;
}

// BIP 39: 256 bits, then the first 8 bits of their SHA-256, read as 24 groups of 11 bits (section 30)
static std::vector<string> bip39_words(const unsigned char ent[32]) {
    dnos::Hash hh; hh.add(ent, 32); string hs = hh.raw();   // os.h; the secret itself never copied, its hash wiped after
    unsigned char bits[33]; memcpy(bits, ent, 32); bits[32] = (unsigned char)hs[0]; dnos::wipe(&hs[0], hs.size());
    std::vector<string> out;
    for (int w = 0; w < 24; w++) {
        int v = 0;
        for (int b = 0; b < 11; b++) { int i = w * 11 + b; v = (v << 1) | ((bits[i / 8] >> (7 - i % 8)) & 1); }
        out.push_back(BIP39[v]);
    }
    dnos::wipe(bits, sizeof bits);
    return out;
}

// a new recovery key for the owner: its seed held in memory, a new OWNREC signed, this device's pairing written again
// the OWNREC for a recovery seed, signed now, and this device's pairing written again with it
static bool new_recovery(const mtid::DevKey& owner) {
    unsigned char rs[32];
    if (!random_bytes(rs, 32)) return false;
    mtid::DevKey r; mtid::ed25519_keypair(rs, r.sk, r.pk); dnos::wipe(r.sk, sizeof r.sk);
    const std::string rec = mtcard::ownrec_make(owner, r.pk, (uint64_t)time(nullptr));
    mtid::DevKey dev;
    if (!read_protected_key(keyp(DN_T("device.key")), dev)) { dnos::wipe(rs, 32); LOG.line("IDENTITY", "the device key cannot be read: no pairing written"); return false; }
    const std::string f13 = mtcard::owner_field(owner, dev.pk);
    dnos::wipe(dev.sk, sizeof dev.sk);
    if (!write_atomic(keyp(DN_T("owner.key.ownrec")), hexs(rec) + "\n") || !write_atomic(keyp(DN_T("device.key.owner")), hexs(f13) + "\n" + hexs(rec) + "\n")) {
        dnos::wipe(rs, 32); LOG.line("IDENTITY", "the owner's record could not be written (F07)"); return false;
    }
    memcpy(g_rec_seed, rs, 32); dnos::wipe(rs, 32); g_rec_held = true;
    g_rec_state = "unconfirmed";
    LOG.line("IDENTITY", "a recovery key made and the owner's record signed; this device paired to its owner (words held in memory only)");
    return true;
}
// at the start: an owner whose words were neither confirmed nor skipped gets a new recovery key (10.8)
static void identity_at_start() {
    if (!owner_exists() || g_rec_state != "unconfirmed" || g_rec_held) return;
    mtid::DevKey o;
    if (!read_protected_key(keyp(DN_T("owner.key")), o)) { LOG.line("IDENTITY", "the owner key cannot be read here"); return; }
    LOG.line("IDENTITY", "the last recovery words were not confirmed before a stop: a new recovery key");
    new_recovery(o);
    dnos::wipe(o.sk, sizeof o.sk);
}
// ---------------------------------------------------------------- new recovery words (section 38)
// the new seed lives in memory only until the new words are confirmed; only then is the OWNREC signed (ID-I2)
static unsigned char g_renew_seed[32];
static bool g_renew_held = false;
static void renew_old_wipe();                     // recnew.inc: the old seed the typed words gave (RW-I3)
static void renew_wipe() { dnos::wipe(g_renew_seed, sizeof g_renew_seed); g_renew_held = false; renew_old_wipe(); }
static J rc_change();                             // recnew.inc: the change of words the node holds, or null
static J rc_obj();
static const string& rc_kept();                   // recnew.inc: the home's new OWNREC the node holds (hex), or ""
static void rc_keep(const string& hex);
static void rc_hold_old(const unsigned char seed[32]);
static string rc_give(std::unique_lock<std::mutex>& g, const mtid::DevKey& owner, const unsigned char new_seed[32], double& left_s);
// 24 BIP 39 words back to their 32 bytes; false when a word is not the list's or the checksum is wrong
static bool bip39_seed(const J& words, unsigned char out[32]) {
    std::vector<string> ws;
    if (words.is_arr()) for (auto& w : words.a) if (w.is_str()) ws.push_back(w.s);
    if (words.is_str()) { string s = words.s, cur; for (char ch : s + " ") { if (isspace((unsigned char)ch)) { if (!cur.empty()) ws.push_back(cur); cur.clear(); } else cur += ch; } }
    if (ws.size() != 24) return false;
    unsigned char bits[33] = {0};
    for (int i = 0; i < 24; i++) {
        string w = ws[i];
        for (auto& ch : w) ch = (char)tolower((unsigned char)ch);
        while (!w.empty() && isspace((unsigned char)w.back())) w.pop_back();
        while (!w.empty() && isspace((unsigned char)w.front())) w.erase(0, 1);
        int v = -1;
        for (int k = 0; k < 2048; k++) if (w == BIP39[k]) { v = k; break; }
        dnos::wipe(&w[0], w.size());
        if (v < 0) { dnos::wipe(bits, sizeof bits); return false; }
        for (int b = 0; b < 11; b++) { int pos = i * 11 + b; if (v & (1 << (10 - b))) bits[pos / 8] |= (unsigned char)(0x80 >> (pos % 8)); }
    }
    dnos::Hash hh; hh.add(bits, 32); string hs = hh.raw();   // os.h; its hash wiped after
    bool ok = (unsigned char)hs[0] == bits[32]; dnos::wipe(&hs[0], hs.size());
    if (ok) memcpy(out, bits, 32);
    dnos::wipe(bits, sizeof bits);
    for (auto& w : ws) dnos::wipe(&w[0], w.size());
    return ok;
}
// the recovery key the OWNREC names ("DNOK1" | owner (32) | recovery (32) | made | sig), from its hex line
static bool ownrec_recovery(unsigned char out[32]) {
    string hex;
    if (!read_file(keyp(DN_T("owner.key.ownrec")), hex, 4096)) return false;
    while (!hex.empty() && (hex.back() == '\n' || hex.back() == '\r' || hex.back() == ' ')) hex.pop_back();
    if (hex.size() < (5 + 64) * 2) return false;
    for (int i = 0; i < 32; i++) {
        unsigned v = 0;
        if (sscanf(hex.c_str() + (5 + 32 + i) * 2, "%2x", &v) != 1) return false;
        out[i] = (unsigned char)v;
    }
    return true;
}

static bool devs_removed_now();   // devices.inc (section 132, P134)
static string devs_self_name();
static bool leave_has_computers();                 // leave.inc
static J id_obj() {
    J r = J::obj();
    string dname = devs_self_name();   // 132.2: this computer's record's name, once the list is known
    J d = J::obj(); d.set("name", dname.empty() ? J() : J(dname)); d.set("since", J()); d.set("keys", keys_form()); r.set("device", d);   // keys: E.9
    J o = J::obj(); o.set("state", devs_removed_now() ? "removed" : owner_exists() ? "home" : g_joined ? "joined" : "none");   // 132.2: removed   // 94.4: joined
    o.set("recovery", owner_exists() ? g_rec_state : "none");
    o.set("renewing", g_renew_held); o.set("change", rc_change()); o.set("alone", owner_exists() && !leave_has_computers()); r.set("owner", o);   // change, alone: section 135
    r.set("instead", leave_offered());                 // section 96.1
    if (leave_pending()) r.set("moving", leave_moving_obj());   // 96.5
    return r;
}

static J first_obj() {
    J f = g_first;
    if (!f.get("done")) f.set("done", false);
    bool agreed = legal_agreed();
    if (!f.flag("done")) f.set("step", !agreed ? "legal" : !has_identity() ? "identity" : recovery_state() == "unconfirmed" ? "words"
                                       : f.get("measures") ? "ready" : "measure");
    else f.set("step", "done");
    J owed = J::arr(); for (auto k : {"join", "plan", "fetch", "test"}) owed.push(k);   // sections 29, 30: built later
    f.set("owed", owed);
    return f;
}
static bool save_state(bool clean) {
    J s = J::obj(); s.set("version", VERSION); s.set("clean_stop", clean); s.set(clean ? "stopped" : "started", iso_now());
    s.set("first_run", g_first);
    s.set("recovery", g_rec_state);
    if (!rc_kept().empty()) s.set("recnew", rc_kept());   // section 135: the new OWNREC the node holds (public bytes)
    if (g_udp_port) s.set("udp_port", (double)g_udp_port);   // section 52
    if (!g_member_ports.empty()) { J mp = J::obj(); for (auto& kv : g_member_ports) mp.set(kv.first, (double)kv.second); s.set("member_ports", mp); }   // part 2
    if (!g_start_rates.empty()) { J a = J::arr(); for (double r : g_start_rates) a.push(r); s.set("start_rates", a); }   // section 68
    if (!g_block_ids.empty()) { J b = J::obj(); for (auto& kv : g_block_ids) b.set(kv.first, kv.second); s.set("block_ids", b); }   // section 70
    if (!g_want_blocks.empty()) { J w = J::obj(); for (auto& kv : g_want_blocks) { J a = J::arr(); for (auto& b : kv.second) a.push(b); w.set(kv.first, a); } s.set("want_blocks", w); }   // section 72
    return write_atomic(dnos::join(P.data, DN_T("state.json")), dn::dump(s) + "\n");
}
static bool cr_on();   // credits.inc: a source of credits exists (section 138; 138.11: the node with a path to the ledger)
static J state_obj() {
    J s = J::obj();
    J e = J::obj();
    e.set("state", es_name(g_state)); e.set("since", g_since); e.set("version", VERSION);
    if (g_state == ES::DEGRADED) e.set("what", g_what);
    s.set("engine", e);
    s.set("children", children_obj());
    s.set("first_run", first_obj());
    s.set("net", net_obj());                   // section 52: mt-node's events, counts and states
    s.set("recovery", rc_obj());               // section 135: a change of recovery words that waits
    s.set("credits", cr_on());                 // 138.11 (P144): the Credits place exists; a fact, never a figure
    J fake;
    s.set("check", help_fake_check(fake) ? fake : g_check);   // section 97.4: the install check (null while it runs at the start)
    return s;
}

// ---------------------------------------------------------------- a client of the channel (4)

struct Client : std::enable_shared_from_this<Client> {
    std::unique_ptr<dnos::Conn> conn;         // os.h's connection (51, step 4)
    int num = 0;
    std::mutex mu;
    std::condition_variable cv;
    std::deque<string> q;
    std::deque<char> qs;                      // beside q, a mark a line: 1, the line holds a secret and is wiped once written (143.9)
    bool secret_line = false;                 // the request being handled held a secret: the reader wipes its line (143.9; the reader's thread alone)
    size_t events_queued = 0, lost = 0;
    bool closing = false, hello_ok = false;
    bool ending = false;                      // stop reading; what is queued is still written, then the end
    bool writing = false;                     // a line taken from the queue is being written
    int bad_tokens = 0;
    std::map<double, string> subs;            // the request id that asked for events -> what it watches
    std::map<double, uint64_t> seq;

    void close() {
        std::lock_guard<std::mutex> g(mu);
        if (closing) return;
        closing = true;
        if (conn) conn->cancel();
        cv.notify_all();
    }
    void put(const string& line, bool is_event, bool secret = false) {
        std::lock_guard<std::mutex> g(mu);
        if (closing) return;
        if (is_event) {
            if (events_queued >= EVENT_QUEUE) { lost++; return; }
            events_queued++;
        }
        q.push_back(line + "\n"); qs.push_back(secret ? 1 : 0);
        cv.notify_all();
    }
    // 143.9: an answer that holds an invite's text or a code: its line is wiped here and in the queue once written
    void reply_secret(const J& re, const J& r) {
        J m = J::obj(); m.set("v", MAJOR); m.set("re", re); m.set("ok", true); m.set("r", r);
        string l = dn::dump(m);
        put(l, false, true);
        if (!l.empty()) dnos::wipe(&l[0], l.size());
        m.wipe();
    }
    void reply(const J& re, const J& r) {
        J m = J::obj(); m.set("v", MAJOR); m.set("re", re); m.set("ok", true); m.set("r", r);
        put(dn::dump(m), false);
    }
    void error(const J& re, const char* code, const string& key, const J& d = J::obj()) {
        J m = J::obj(); m.set("v", MAJOR); m.set("re", re); m.set("ok", false);
        J e = J::obj(); e.set("code", code); e.set("key", key); e.set("d", d);
        m.set("err", e);
        put(dn::dump(m), false);
    }
    void event(double sub, const char* ev, const J& d, bool secret = false) {
        uint64_t s;
        { std::lock_guard<std::mutex> g(mu); s = ++seq[sub]; }
        J m = J::obj(); m.set("v", MAJOR); m.set("ev", ev); m.set("sub", sub); m.set("seq", (double)s); m.set("d", d);
        string l = dn::dump(m);
        put(l, true, secret);
        if (secret) { if (!l.empty()) dnos::wipe(&l[0], l.size()); m.wipe(); }
    }
};

// P-I11: whoever calls this has already logged the change
static void notify(const char* section, const J& value) {
    std::vector<std::shared_ptr<Client>> cs;
    { cs = g_clients; }
    for (auto& c : cs) {
        std::vector<double> subs;
        { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "state") subs.push_back(s.first); }
        for (double s : subs) { J d = J::obj(); d.set(section, value); c->event(s, "state.changed", d); }
    }
}
// both called with g_mu held
static void set_state(ES s, const string& what = "") {
    if (s == g_state && what == g_what) return;
    g_state = s; g_what = what; g_since = iso_now();
    LOG.line("STATE", string(es_name(s)) + (what.empty() ? "" : " (" + what + ")"));
    J e = J::obj(); e.set("state", es_name(s)); e.set("since", g_since); e.set("version", VERSION);
    if (s == ES::DEGRADED) e.set("what", what);
    notify("engine", e);
}
static void children_changed() { notify("children", children_obj()); }

// ---------------------------------------------------------------- starting and stopping a child

static bool child_prepare(Child& c, string& why);   // profile.inc (section 52)
static void node_port_held(Child& c);              // profile.inc (section 52, part 1b)
static void feed_drain(Child& c);
static bool start_child(Child& c) {
    // the child's output goes to its own log; only that handle is inherited (os.h's Proc, 51 step 4). A child of the
    // profile (section 52): its command line and its whole environment made now, its standard output to a pipe
    Path lp = dnos::join(P.logs, W(c.name + "-" + day_now() + ".log"));
    string why;
    if (!sys_children_ok()) { LOG.line("START-FAILED", c.name + ": the program's folder is being changed by the system, or this version was halted (99.6)"); return false; }   // SY-I4: a head's start too
    if (c.role && !child_prepare(c, why)) { LOG.line("START-FAILED", c.name + ": " + why); return false; }
    std::unique_ptr<dnos::Pipe> out, in;
    dnos::ProcIo io;
    if (c.role) { io.env = &c.env; io.out = &out; }
    if (c.role && c.role_name == "head-serve") io.in = &in;   // part 3: its ops (7z)
    if (c.role) { string had; c.log_path = lp; c.log_off = dnos::read_file(lp, had) ? had.size() : 0; }
    if (!c.proc.start(c.cmd, c.cwd, lp, why, io)) { LOG.line("START-FAILED", c.name + ": " + why); return false; }
    if (out) {
        c.feed = std::make_unique<Feed>();
        c.feed->pipe = std::move(out); c.feed->machine = c.out == "EV1"; c.feed->json = c.out == "json-events";
        c.feed->log.open_append(lp);
        c.feed->t = std::thread(feed_run, c.feed.get());
    }
    if (in) {
        c.in = std::make_unique<HeadIn>();
        c.in->pipe = std::move(in);
        c.in->t = std::thread(head_in_run, c.in.get());
    }
    c.started = mono_ms(); c.fails = 0; c.probing = false; c.version_seen = false; c.stop_phase = 0;
    c.next_check = c.started + std::min(scaled(c.start_s), scaled(1));   // section 68 (SR-E4): checked from its start, failures within its start time not counted
    c.starts.push_back(c.started);
    c.st = (c.check_kind != "none" && c.check_port) ? CS::STARTING : CS::UP;
    LOG.line("START", c.name + " pid " + std::to_string(c.proc.pid()));
    return true;
}

static void ask_stop(Child& c, bool restart) {
    if (!c.proc.running()) return;
    c.restart_after_stop = restart;
    c.st = CS::STOPPING;
    c.stop_deadline = mono_ms() + scaled(c.stop_wait_s);
    if (c.role_name == "node" && std::find(c.stop_ops.begin(), c.stop_ops.end(), "quit") != c.stop_ops.end() && c.check_port) {
        string host = c.check_host, tok = c.ctl_token; int port = c.check_port;   // section 52: `quit` after auth first
        c.quitting = std::async(std::launch::async, [host, port, tok] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\nquit\n", got, 2000); });
        c.stop_phase = 1;
        LOG.line("STOP", c.name + ": asked on its control port (quit)");
        return;
    }
    if (c.role_name == "head-serve" && c.in) {   // part 3: its stop.ops on its input (stop, close), the signal after the wait
        head_stop_ops(c);
        c.stop_phase = 1;
        LOG.line("STOP", c.name + ": asked on its input (close)");
        return;
    }
    bool asked = false;
    if (c.stop_how != "kill") asked = c.proc.ask_stop();
    c.stop_phase = 2;
    LOG.line("STOP", c.name + (asked ? ": asked (Ctrl+Break)" : ": could not be asked; killed at the deadline"));
}

// one exit, read (Proc::ended gave its code and let its handles go); called with g_mu held
static void on_exit(Child& c, int code) {
    if (c.feed) { if (c.feed->t.joinable()) c.feed->t.join(); feed_drain(c); c.feed.reset(); }   // its output's end came with it
    uint64_t now = mono_ms(), up = now - c.started;
    J le = J::obj(); le.set("code", (double)code); le.set("at", iso_now()); c.last_exit = le;
    bool asked = c.st == CS::STOPPING;
    LOG.line("EXIT", c.name + " pid " + std::to_string(c.proc.pid()) + " code " + std::to_string((int)code) + (asked ? " (asked to stop)" : ""));
    if (c.role && c.kind != "server") {               // part 3 (E4): its end is its owner's; never started again (RP10)
        if (c.role_name == "head-serve") head_exited(c, code);
        string act = exit_action(c, code);
        if (!g_stop && ((asked && !c.degraded.empty()) || (!asked && act == "stop"))) {   // another version, or its start refused
            c.st = CS::REFUSED_STOPPED;
            if (c.degraded.empty()) c.degraded = c.name + " refused its own start (exit " + std::to_string(code) + ")";
            LOG.line("REFUSED", c.degraded + "; no head starts until the engine starts again");
            return;
        }
        c.st = CS::STOPPED; c.retire = true;
        LOG.line("END", c.name + ": " + (asked ? string("closed") : act));
        return;
    }
    if (g_stop) { c.st = CS::STOPPED; return; }
    if (asked && c.restart_after_stop) {               // a hang, stopped on purpose: started again at once
        c.st = CS::BACKOFF; c.next_start = now; return;
    }
    if (asked && !c.degraded.empty()) { c.st = CS::REFUSED_STOPPED; return; }   // stopped for its version (RP-I5)
    if (asked) { c.st = CS::STOPPED; return; }
    if (c.role) {                                      // section 52: the profile's exits map names the action
        string act = exit_action(c, code);
        if (act == "end" || act == "end-failed" || act == "end-unavailable") { c.st = CS::STOPPED; LOG.line("END", c.name + ": " + act); return; }
        if (act == "stop") {
            c.st = CS::REFUSED_STOPPED;
            if (!c.starts.empty()) c.starts.pop_back();
            c.degraded = c.name + " refused its own start (exit " + std::to_string(code) + ")";
            LOG.line("REFUSED", c.degraded + "; stopped until the engine starts again");
            return;
        }
        if (act == "repair") code = 7;                 // E6: exit 7's rule; the record cleared below (section 97)
        else if (act == "refused") c.exit_ok.insert(code);
        if (c.role_name == "node" && code == 4) node_port_held(c);   // part 1b: a held port (link-spec 13)
        if (c.role_name == "member" && code == 4) member_door_held(c);   // part 2: its door held (block-layer-spec 8i)
    }
    if (code == 7) {                                   // runner-spec 11b: its backends cannot wipe: no restart
        check_forget();                                // E6 (section 97.3): the next start's check hashes every file
        c.st = CS::REFUSED_STOPPED;
        if (!c.starts.empty()) c.starts.pop_back();
        LOG.line("REFUSED", c.name + ": exit 7, it cannot wipe what it served; stopped until the install check repairs it");
        return;
    }
    if (c.exit_ok.count((int)code)) {                  // runner-spec 11: a refusal is no crash
        c.st = CS::REFUSED;
        if (!c.starts.empty()) c.starts.pop_back();
        c.next_start = now + scaled(60);
        LOG.line("REFUSED", c.name + ": code " + std::to_string((int)code) + " is a refusal; started again in 60 s, not counted as a crash");
        return;
    }
    while (!c.starts.empty() && now - c.starts.front() > scaled(600)) c.starts.pop_front();
    if (c.starts.size() >= 5) {                        // R4: five starts in ten minutes
        c.st = CS::CRASH_LOOP;
        c.next_start = now + scaled(1800);
        LOG.line("CRASH-LOOP", c.name + ": 5 starts in 10 minutes; stopped for 30 minutes");
        report_fault("child.crash_loop", rep_part_of_child(c.name), std::to_string((unsigned long)code));
        return;
    }
    if (up >= scaled(600)) c.backoff = 1;
    c.st = CS::BACKOFF;
    c.next_start = now + scaled(c.backoff);
    LOG.line("AGAIN", c.name + ": started again in " + std::to_string((int)c.backoff) + " s");
    c.backoff = std::min(60.0, c.backoff * 2);
}

// every 100 ms; called with g_mu held
static void supervise() {
    uint64_t now = mono_ms();
    bool changed = false;
    sys_tick(now);   // 99.6: a system install's folder, every 5 s
    for (auto& cp : g_children) {
        Child& c = *cp;
        CS before = c.st;
        int code = 0;
        feed_drain(c);
        if (c.proc.ended(code)) { on_exit(c, code); changed = true; continue; }
        switch (c.st) {
            case CS::WAITING:
                if (!g_stop && child_may_start(c) && !start_child(c)) { c.st = CS::BACKOFF; c.next_start = now + scaled(c.backoff); c.backoff = std::min(60.0, c.backoff * 2); }
                break;
            case CS::BACKOFF: case CS::REFUSED:
                if (!g_stop && now >= c.next_start && child_may_start(c) && !start_child(c)) { c.st = CS::BACKOFF; c.next_start = now + scaled(c.backoff); c.backoff = std::min(60.0, c.backoff * 2); }
                break;
            case CS::CRASH_LOOP:
                if (!g_stop && now >= c.next_start && child_may_start(c)) { c.starts.clear(); LOG.line("AGAIN", c.name + ": the 30 minutes are over; tried again"); start_child(c); }
                break;
            case CS::STARTING: case CS::UP:
                if (c.check_port && c.probing && c.probe.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
                    bool ok = c.probe.get(); c.probing = false;
                    if (ok) { c.fails = 0; if (c.st == CS::STARTING) { c.st = CS::UP; LOG.line("UP", c.name + ": its check answers"); } }
                    else if (c.st == CS::STARTING && now < c.started + scaled(c.start_s)) {
                        // section 68 (SR-E4): a check brought forward that fails within its start time is not counted
                    } else {
                        c.fails++;
                        LOG.line("CHECK-FAILED", c.name + ": " + std::to_string(c.fails) + " of 3");
                        if (c.fails >= 3) { LOG.line("HUNG", c.name + ": three checks failed; stopped and started again"); report_fault("child.hung", rep_part_of_child(c.name), "check"); ask_stop(c, true); }
                    }
                }
                if (c.check_port && !c.probing && c.st != CS::STOPPING && now >= c.next_check) {
                    c.next_check = now + scaled(5);
                    c.probing = true;
                    string host = c.check_host; int port = c.check_port; uint64_t to = std::max<uint64_t>(200, scaled(2));
                    if (c.check_kind == "ctl-status") {   // section 52: auth, then status, an answer within 2 s
                        string tok = c.ctl_token;
                        c.probe = std::async(std::launch::async, [host, port, tok, to] { string got; return dnos::tcp_talk(host, port, "auth " + tok + "\nstatus\n", got, to) && !got.empty(); });
                    } else c.probe = std::async(std::launch::async, [host, port, to] { return dnos::tcp_probe(host, port, to); });
                }
                break;
            case CS::STOPPING:
                if (now >= c.stop_deadline && c.proc.running()) {
                    if (c.stop_phase == 1 && c.stop_how != "kill") {   // its own channel was asked: now the signal
                        bool asked = c.proc.ask_stop(); c.stop_phase = 2;
                        LOG.line("STOP", c.name + (asked ? ": still there; asked (Ctrl+Break)" : ": still there; could not be asked"));
                        c.stop_deadline = now + scaled(c.stop_wait_s);
                        break;
                    }
                    LOG.line("KILL", c.name + ": it did not stop within " + std::to_string((int)c.stop_wait_s) + " s");
                    c.proc.kill();
                    c.stop_deadline = now + scaled(10);
                }
                break;
            default: break;
        }
        if (c.st != before) changed = true;
    }
    for (size_t i = 0; i < g_children.size();) {   // part 2: a retired member, once stopped, is dropped
        Child& c = *g_children[i];
        if (c.retire && !c.proc.running() && c.st != CS::STOPPING) {
            LOG.line("DROPPED", c.name + (c.kind == "server" ? ": its run is not served now" : ": its conversation's head ended"));
            g_children.erase(g_children.begin() + (long)i); changed = true;
        }
        else i++;
    }
    if (changed) {
        children_changed();
        bool loop = false; string what;
        for (auto& c : g_children) if (c->st == CS::CRASH_LOOP) { loop = true; what = c->name + " keeps stopping"; }
        for (auto& c : g_children) if (!c->degraded.empty() && c->st == CS::REFUSED_STOPPED) { loop = true; what = c->degraded; }   // section 52
        if (!g_profile_why.empty()) { loop = true; what = "the profile: " + g_profile_why; }
        if (check_blocks()) { loop = true; what = check_what(); }   // section 97: CHECK, no child of the network (IC-I1)
        if (!g_stop) {
            if (loop && g_state == ES::READY) set_state(ES::DEGRADED, what);
            else if (!loop && g_state == ES::DEGRADED) set_state(ES::READY);
        }
    }
}

static bool load_children(const Path& path, string& err) {
    string text; J j;
    if (!read_file(path, text) || !dn::parse(text, j, &err)) { if (err.empty()) err = "cannot read it"; return false; }
    const J* list = j.is_arr() ? &j : j.get("servers");
    if (!list || !list->is_arr()) { err = "no list of servers"; return false; }
    for (auto& s : list->a) {
        if (s.flag("off")) continue;
        auto c = std::make_unique<Child>();
        c->name = s.str("name");
        bool okname = !c->name.empty() && c->name.size() <= 40 && c->name != "engine";
        for (char ch : c->name) if (!isalnum((unsigned char)ch) && ch != '-' && ch != '_') okname = false;
        if (!okname) { err = "a bad name: " + c->name; return false; }
        const J* cmd = s.get("cmd");
        if (!cmd || !cmd->is_arr() || cmd->a.empty()) { err = c->name + ": no command"; return false; }
        for (auto& a : cmd->a) c->cmd.push_back(a.s);
        c->cwd = s.str("cwd");
        string chk = s.str("check", "none");
        if (chk.rfind("tcp ", 0) == 0) {
            string hp = chk.substr(4); size_t k = hp.rfind(':');
            if (k == string::npos) { err = c->name + ": a bad check"; return false; }
            c->check_host = hp.substr(0, k); c->check_port = atoi(hp.c_str() + k + 1);
        } else if (chk != "none") { err = c->name + ": a bad check"; return false; }
        c->start_s = s.num("start_s", 60);
        c->stop_how = s.str("stop", "ctrl-break");
        if (const J* eo = s.get("exit_ok")) for (auto& x : eo->a) c->exit_ok.insert((int)x.n);
        g_children.push_back(std::move(c));
    }
    return true;
}

// ---------------------------------------------------------------- sharing (7.1, 7.2, 7.4, 7.5; round P3: section 25)

static Path g_fake_sensors;                   // --fake-sensors (a test switch)
static uint64_t g_offer_seq = 0;
static std::atomic<double> g_share_held_mb{0};   // section 76 (SH): what the models hold here, MB, kept by md_later_look (the models' lock)
static string g_offer_body;                   // the last file's fields but seq: a write happens only on a change
static J g_why = J::obj();                    // offer.why's answer, from the last look
static J g_share_sent;                        // the last share.now sent, without its age
static uint64_t g_share_sent_at = 0;
static bool g_share_pending = false;
static uint64_t g_next_look = 0;

static string iso_of(double unix_s) {
    dnos::Utc t = dnos::utc_parts(unix_s);   // os.h (51, step 5b)
    char b[96]; snprintf(b, sizeof b, "%04d-%02d-%02dT%02d:%02d:%02dZ", t.year, t.month, t.day, t.hour, t.minute, t.second);
    return b;
}
static double next_local_midnight() { return dnos::next_local_midnight(); }

static J share_defaults() {                   // 7.1: the founder's answers of 24 Nov
    J s = J::obj();
    s.set("on", true); s.set("idle_only", false); s.set("idle_min", 5); s.set("mains_only", false);
    s.set("battery_floor_pct", 20); s.set("hours", J()); s.set("pause_full_screen", false); s.set("heat_c", J());
    s.set("card_mb", 0); s.set("ram_mb", 0); s.set("disk_gb", J()); s.set("up_kbit", 0); s.set("month_mb", 0);
    s.set("metered", false); s.set("roles", "block,relay,verifier"); s.set("load_on_ask", 0);
    s.set("peers_may_fetch", false); s.set("disk_as_memory", false); s.set("portmap", false); s.set("updates", "auto");
    s.set("use_card", true);   // section 67 (CK-E1): decision 232
    return s;
}
static J share_obj() {
    J d = share_defaults();
    if (const J* s = g_settings.get("share")) for (auto& kv : s->o) if (d.get(kv.first)) d.set(kv.first, kv.second);
    return d;
}

struct Sensors { bool power_known = false, on_battery = false, idle_known = false, fs_known = false, full_screen = false; int battery_pct = -1; double idle_s = 0; int minutes = 0; };
static Sensors read_sensors() {
    Sensors s;
    dnos::Power pw = dnos::power();   // os.h (51, step 5)
    s.power_known = pw.known; s.on_battery = pw.on_battery; s.battery_pct = pw.battery_pct;
    s.idle_known = dnos::idle_seconds(s.idle_s);
    s.fs_known = dnos::full_screen(s.full_screen);
    s.minutes = dnos::local_minutes();
    if (!g_fake_sensors.empty()) {           // a test switch: a key it holds replaces the system's reading
        string text; J f;
        if (read_file(g_fake_sensors, text) && dn::parse(text, f) && f.is_obj()) {
            if (f.get("on_battery")) { s.power_known = true; s.on_battery = f.flag("on_battery"); }
            if (f.get("battery_pct")) s.battery_pct = (int)f.num("battery_pct", -1);
            if (f.get("idle_s")) { s.idle_known = f.get("idle_s")->is_num(); s.idle_s = f.num("idle_s"); }
            if (f.get("full_screen")) { s.fs_known = f.get("full_screen")->is_bool(); s.full_screen = f.flag("full_screen"); }
            string lt2 = f.str("local_time");
            if (lt2.size() == 5) s.minutes = atoi(lt2.c_str()) * 60 + atoi(lt2.c_str() + 3);
        }
    }
    return s;
}
static int hhmm(const string& x) {
    if (x.size() != 5 || x[2] != ':' || !isdigit((unsigned char)x[0]) || !isdigit((unsigned char)x[1]) || !isdigit((unsigned char)x[3]) || !isdigit((unsigned char)x[4])) return -1;
    int h = atoi(x.c_str()), m = atoi(x.c_str() + 3);
    return h < 24 && m < 60 ? h * 60 + m : -1;
}
// program-spec 143.12 (P145; open item A.20, PL-I9): the card the engine plans for, one rule on every system. Of the
// hardware cards the system lists: the one with the most memory of its own; when two have the same, the first in the
// system's order; a card whose memory is not known (0) is chosen only when no card's is known, and then the first.
// -1: no card. The planner (plan_room), the share's totals (share_mb_of), the card switch's check (card_present) and
// Help's line (help_card) all read this card. NAMED: the member program's own choice of card is not bound to it yet.
static int planned_card(const std::vector<dnos::Card>& cs) {
    int best = -1;
    for (size_t i = 0; i < cs.size(); i++) if (best < 0 || cs[i].own_bytes > cs[(size_t)best].own_bytes) best = (int)i;
    return best;
}
static const char* planned_card_selftest_fail() {
    auto card = [](uint64_t gb) { dnos::Card c; c.own_bytes = gb << 30; return c; };
    typedef std::vector<dnos::Card> V;
    if (planned_card(V{}) != -1) return "no card";
    if (planned_card(V{card(8)}) != 0 || planned_card(V{card(0)}) != 0) return "one card, its memory known or not";
    if (planned_card(V{card(1), card(8)}) != 1 || planned_card(V{card(8), card(1)}) != 0) return "the larger of two, wherever it stands";
    if (planned_card(V{card(8), card(8)}) != 0 || planned_card(V{card(2), card(8), card(8)}) != 1) return "of two the same, the first in the system's order";
    if (planned_card(V{card(0), card(4)}) != 1 || planned_card(V{card(4), card(0)}) != 0) return "a card whose memory is not known gives way to one whose is";
    if (planned_card(V{card(0), card(0)}) != 0) return "no memory known: the first";
    return nullptr;
}
static bool card_present() {
    if (g_test && !g_fake_sensors.empty()) {
        string text; J f;
        if (read_file(g_fake_sensors, text) && dn::parse(text, f) && f.is_obj() && f.get("card_free_mb")) return f.num("card_free_mb", -1) >= 0;
    }
    std::vector<dnos::Card> cs = dnos::cards();
    const int pc = planned_card(cs);         // 143.12
    return pc >= 0 && (cs[(size_t)pc].free_known || cs[(size_t)pc].own_bytes > 0);
}
static J unavailable(const Sensors& s) {
    J u = J::arr();
    auto add = [&](const char* f, const char* k) { J o = J::obj(); o.set("field", f); o.set("key", k); u.push(o); };
    add("heat_c", "err.no_temperature");     // no temperature reading is read in this build (7.4's last rule)
    if (!card_present()) add("use_card", "err.no_card");   // section 67: nothing to leave
    if (!s.idle_known) add("idle_only", "err.no_idle_time");
    if (!s.fs_known) add("pause_full_screen", "err.no_full_screen_state");
    return u;
}
static bool is_unavailable(const J& u, const string& field) { for (auto& x : u.a) if (x.str("field") == field) return true; return false; }

static void share_notify(const J& now) {
    std::vector<std::shared_ptr<Client>> cs = g_clients;
    for (auto& c : cs) {
        std::vector<double> subs;
        { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "share") subs.push_back(s.first); }
        for (double s : subs) c->event(s, "share.now", now);
    }
}
static J share_now_obj(const Sensors& s) {   // 7.5, what the engine knows without a member (section 25)
    J n = J::obj();
    n.set("working", false); n.set("since", J()); n.set("role", J()); n.set("reason", g_why.get("reason") ? *g_why.get("reason") : J());
    n.set("sessions", J::arr()); n.set("flows", J::arr());
    J u = J::obj();
    for (auto k : {"card_mb", "card_pct", "ram_mb", "cpu_pct", "up_kbit", "down_kbit", "temp_c"}) u.set(k, J());
    u.set("on_battery", s.power_known ? J(s.on_battery) : J());
    u.set("battery_pct", s.battery_pct >= 0 ? J(s.battery_pct) : J());
    n.set("uses", u);
    J b = J::obj(); b.set("today_mb", J()); b.set("month_mb", J()); b.set("ceiling_mb", share_obj().num("month_mb", 0));
    n.set("bytes", b);
    n.set("earned", J());
    members_share(n);   // part 2: what the members say (8j)
    return n;
}

// one look at the conditions (7.4), then the offer file if anything changed; called with g_mu held
// section 76 (SH): the planner's share for the adviser's fill, MB of parts: the memory's room (the card's or the RAM's,
// the larger, from the totals and the owner's limits, a tenth for the member's buffers) and the disk's, the smaller of
// the two; with load on ask the disk's alone; a whole 1024 MB down; 1 when under 1024 (0 would be "unknown")
static double share_mb_of(const J& sh) {
    static bool have = false; static double card_total = -1, ram_total = 0; static bool unified = false;
    if (!have) {
        std::vector<dnos::Card> cs = dnos::cards();
        const int pc = planned_card(cs);     // 143.12
        if (pc >= 0 && cs[(size_t)pc].own_bytes > 0) { card_total = (double)(cs[(size_t)pc].own_bytes >> 20); unified = cs[(size_t)pc].unified; }
        ram_total = (double)(dnos::memory().total >> 20);
        have = true;
    }
    double ct = card_total, rt = ram_total, disk_free = -1; bool un = unified;
    if (g_test && !g_fake_sensors.empty()) {   // a test's totals (--fake-sensors)
        string text; J f;
        if (read_file(g_fake_sensors, text) && dn::parse(text, f) && f.is_obj()) {
            if (f.get("card_total_mb")) ct = f.num("card_total_mb", -1);
            if (f.get("ram_total_mb")) rt = f.num("ram_total_mb", 0);
            if (f.get("card_unified")) un = f.flag("card_unified");
            if (f.get("disk_free_mb")) disk_free = f.num("disk_free_mb", -1);
        }
    }
    double ram_margin = std::max(2816.0, g_profile.is_obj() ? g_profile.num("guard_margin_mb", 0) : 0.0);   // section 69
    auto lim = [](double total, double set) { return set > 0 && set < total ? set : total; };
    double ram_room = lim(rt, sh.num("ram_mb", 0)) - ram_margin;
    double card_room = -1;
    if (sh.flag("use_card", true) && ct >= 0) { card_room = lim(ct, sh.num("card_mb", 0)) - 1024.0; if (un) card_room = std::min(card_room, ram_room); }
    double mem = std::max(card_room, ram_room) / 1.10;
    if (disk_free < 0) { dnos::Disk d = dnos::disk(P.data); disk_free = d.known ? (double)(d.free >> 20) : 0; }
    const J* dg = sh.get("disk_gb");
    double disk = dg && dg->is_num() ? dg->n * 1024.0 : disk_free - 2048.0 + g_share_held_mb.load();
    double share = sh.num("load_on_ask", 0) >= 1 ? disk : std::min(mem, disk);
    return share < 1024.0 ? 1.0 : std::floor(share / 1024.0) * 1024.0;
}
static bool node_meter_full();   // profile.inc (section 84.3)
// section 84.3: the offer's stop_why, every condition that holds now in member-offer-spec 12's words and order (pause, battery,
// meter, schedule, idle, full_screen; this engine reads no temperature and has no window condition); [] when none
static J stop_why_of(const std::vector<std::pair<string, string>>& why) {
    auto has = [&](const char* r) { for (auto& w : why) if (w.first == r) return true; return false; };
    bool meter = node_meter_full();   // profile.inc: the node's meter line says full, the month's ceiling reached
    J a = J::arr();
    if (has("OWNER")) a.push(J("pause"));
    if (has("BATTERY")) a.push(J("battery"));
    if (meter) a.push(J("meter"));
    if (has("HOURS")) a.push(J("schedule"));
    if (has("BUSY")) a.push(J("idle"));
    if (has("FULL_SCREEN")) a.push(J("full_screen"));
    return a;
}
static void share_look(bool force) {
    uint64_t now = mono_ms();
    if (!force && now < g_next_look && !g_share_pending) return;
    if (!legal_agreed()) return;              // no offer before the agreement (section 25)
    if (force || now >= g_next_look) {
        g_next_look = now + 500;
        J sh = share_obj();
        Sensors s = read_sensors();
        bool uc = sh.flag("use_card", true);   // section 67 (CK-E3): a change of the owner's card switch
        if (uc != g_use_card.load()) { g_use_card = uc; card_switch_changed(uc); }
        const int me = sh.flag("metered") ? 1 : 0;   // 97.5a: the card's set asks, or fetches, by the line's new word
        if (me != g_card_metered) { const bool seen = g_card_metered >= 0; g_card_metered = me; if (seen) card_kick(); }
        std::vector<std::pair<string, string>> why;   // (reason, what it limits)
        bool stop_now = false, places0 = false, pub = true;
        double until = 0;
        if (const J* pz = g_settings.get("pause")) {
            double u = pz->num("until_unix", 0);
            if (pz->flag("on") && (u == 0 || unix_now() < u)) { stop_now = true; why.push_back({"OWNER", "stop_now"}); until = u; }
        }
        if (s.power_known && s.on_battery && (sh.flag("mains_only") || (s.battery_pct >= 0 && s.battery_pct < sh.num("battery_floor_pct", 20)))) { stop_now = true; why.push_back({"BATTERY", "stop_now"}); }
        if (!sh.flag("on", true) || sh.flag("disk_as_memory")) { pub = false; why.push_back({"PRIVATE", "public"}); }
        if (const J* hs = sh.get("hours")) if (hs->is_arr() && !hs->a.empty()) {
            bool inside = false;
            for (auto& w : hs->a) {
                if (!w.is_arr() || w.a.size() != 2) continue;
                int a = hhmm(w.a[0].s), b = hhmm(w.a[1].s);
                if (a < 0 || b < 0) continue;
                inside |= a <= b ? (s.minutes >= a && s.minutes < b) : (s.minutes >= a || s.minutes < b);
            }
            if (!inside) { places0 = true; why.push_back({"HOURS", "places"}); }
        }
        if (sh.flag("idle_only") && s.idle_known && s.idle_s < sh.num("idle_min", 5) * 60) { places0 = true; why.push_back({"BUSY", "places"}); }
        if (sh.flag("pause_full_screen") && s.fs_known && s.full_screen) { places0 = true; why.push_back({"FULL_SCREEN", "places"}); }
        bool members = members_any();           // part 2: a member kept for a run held here (or one for asking: section 56)
        if (members_guarded() || paging_cuts()) why.push_back({"MEMORY", "places"});   // 7.3's guard: a member waits for room; section 66's paging watch
        if (!members) why.push_back({"PLAN", "places"});   // no run held here: nothing to serve
        g_offer_stop_now = stop_now;   // section 147.2 (SV-I3)
        g_offer_public = pub;   // section 56's P42: no LA-E3 (mt-block v2.145 serves its own computer's head past 7.4's limits)
        int places = members ? 1 : 0, least = -1;   // section 66 (PL-E1): the smallest entry; 1 while no member has one
        J runs_pl = places_runs_now(places0, least);
        if (least >= 0) places = least;
        if (places0) places = 0;
        string runs_said;
        for (auto& kv : runs_pl.o) runs_said += (runs_said.empty() ? " (runs " : ", ") + kv.first + ": " + std::to_string((int)kv.second.n);
        if (!runs_said.empty()) runs_said += ")";
        J w = J::obj();
        if (why.empty()) { w.set("limit", J()); w.set("reason", J()); w.set("until", J()); }
        else {
            w.set("limit", why.front().second); w.set("reason", why.front().first);
            w.set("until", why.front().first == "OWNER" && until > 0 ? J(iso_of(until)) : J());
        }
        g_why = w;

        J o = J::obj();
        o.set("v", 1); o.set("seq", 0); o.set("stop_now", stop_now); o.set("places", places);
        o.set("card_mb", sh.num("card_mb", 0)); o.set("ram_mb", sh.num("ram_mb", 0)); o.set("roles", sh.str("roles", "block,relay,verifier"));
        o.set("up_kbit", sh.num("up_kbit", 0)); o.set("month_mb", sh.num("month_mb", 0)); o.set("metered", sh.flag("metered"));
        o.set("load_on_ask", sh.num("load_on_ask", 0)); o.set("public", pub); o.set("updates", sh.str("updates", "auto"));
        if (!runs_pl.o.empty()) o.set("places_runs", runs_pl);   // section 66: absent while no member runs (OFF-I8: today's bytes)
        o.set("stop_why", stop_why_of(why));   // section 84.3 (SW-I1): every condition holding, for head-serve's decoy gate
        o.set("share_mb", share_mb_of(sh));   // section 76 (SH): the adviser's share (directory-spec 12b.4)
        string body = dn::dump(o);
        if (body != g_offer_body) {
            o.set("seq", (double)(g_offer_seq + 1));
            dnos::make_dir(dnos::join(P.data, DN_T("keys")));
            if (write_atomic(keyp(DN_T("device.key.offer")), dn::dump(o) + "\n")) {
                g_offer_seq++; g_offer_body = body;
                LOG.line("OFFER", "seq " + std::to_string(g_offer_seq) + ": stop_now " + (stop_now ? "yes" : "no") + ", places " + std::to_string(places) + runs_said +
                         ", public " + (pub ? "yes" : "no") + " (" + (why.empty() ? string("nothing limits it") : why.front().first) + ")");
            } else LOG.line("OFFER", "not written: the old file stays (F07)");
        }
        J n = share_now_obj(s);
        if (dn::dump(n) != dn::dump(g_share_sent)) g_share_pending = true;
        if (g_share_pending) g_share_sent = n;
    }
    if (g_share_pending && now - g_share_sent_at >= 1000) {   // at each change, and never more than one a second
        g_share_pending = false; g_share_sent_at = now;
        J n = g_share_sent; n.set("age_ms", 0);
        share_notify(n);
    }
}

static bool check_share_key(const string& k, const J& v, string& why) {
    auto num_in = [&](double lo, double hi) { return v.is_num() && v.n >= lo && v.n <= hi && std::floor(v.n) == v.n; };
    if (k == "on" || k == "idle_only" || k == "mains_only" || k == "pause_full_screen" || k == "metered" || k == "peers_may_fetch" || k == "disk_as_memory" || k == "portmap" || k == "use_card") return v.is_bool();
    if (k == "idle_min") return num_in(1, 1440);
    if (k == "battery_floor_pct") return num_in(0, 100);
    if (k == "heat_c") return v.is_null() || num_in(40, 110);
    if (k == "card_mb" || k == "ram_mb" || k == "up_kbit" || k == "month_mb") return num_in(0, 1e9);
    if (k == "disk_gb") return v.is_null() || (v.is_num() && v.n >= 0 && v.n <= 1e5);
    if (k == "load_on_ask") return num_in(0, 1) || v.is_bool();   // section 70 (LK-E1): the window's switch sends true or false
    if (k == "updates") return v.is_str() && (v.s == "auto" || v.s == "ask");
    if (k == "roles") {
        if (!v.is_str()) return false;
        std::set<string> seen; size_t s = 0;
        while (s <= v.s.size()) {
            size_t e = v.s.find(',', s); if (e == string::npos) e = v.s.size();
            string r = v.s.substr(s, e - s);
            if (r != "block" && r != "relay" && r != "verifier") return false;
            if (!seen.insert(r).second) return false;
            s = e + 1;
        }
        return true;
    }
    if (k == "hours") {
        if (v.is_null()) return true;
        if (!v.is_arr() || v.a.size() > 8) return false;
        for (auto& w : v.a) if (!w.is_arr() || w.a.size() != 2 || !w.a[0].is_str() || !w.a[1].is_str() || hhmm(w.a[0].s) < 0 || hhmm(w.a[1].s) < 0 || w.a[0].s == w.a[1].s) return false;
        return true;
    }
    why = "unknown";
    return true;
}

// ---------------------------------------------------------------- the diagnostics file (16; round P4: section 26)

struct Diag { string text; uint64_t made; };
static std::map<string, Diag> g_diags;

static string system_lines() {   // os.h's readings (51, step 5), the same lines as before
    string s;
    s += "[system] " + dnos::os_text() + "\n";   // os.h (M5a): Windows' line as it was
    s += "[processor] " + dnos::processor() + ", " + std::to_string(dnos::logical_processors()) + " logical processors\n";
    dnos::Memory m = dnos::memory();
    char b[160];
    snprintf(b, sizeof b, "[memory] %.1f GB, %.1f GB free\n", m.total / 1073741824.0, m.free / 1073741824.0);
    s += b;
    for (auto& c : dnos::cards()) {   // the adapters' names and drivers only: nothing runs on a card
        snprintf(b, sizeof b, ": %.1f GB of its own memory, driver %s\n", c.own_bytes / 1073741824.0, c.driver.c_str());
        s += "[graphics] " + c.name + b;
    }
    if (!dnos::cards_read()) s += "[graphics] not read on this system yet\n";   // Linux until M5's readings (M5a)
    if (keys_form() == "file") s += "[keys] in files only this user can read: no keyring on this computer\n";   // E.9; never on Windows
    return s;
}
// whole: a hit counts only where a path part ends after it (the end, or a character no name goes on with)
static string replace_all_ci(string s, const string& what, const string& with, bool whole = false) {
    if (what.empty()) return s;
    string lw = what; for (auto& ch : lw) ch = (char)tolower((unsigned char)ch);
    string out; size_t i = 0;
    while (i < s.size()) {
        bool hit = i + lw.size() <= s.size();
        for (size_t k = 0; hit && k < lw.size(); k++) if ((char)tolower((unsigned char)s[i + k]) != lw[k]) hit = false;
        if (hit && whole && i + lw.size() < s.size()) {
            unsigned char n = (unsigned char)s[i + lw.size()];
            if (isalnum(n) || n == '.' || n == '_' || n == '-' || n >= 0x80) hit = false;   // "/root" is not "/rootfs"
        }
        if (hit) { out += with; i += lw.size(); } else out += s[i++];
    }
    return out;
}
// the data folder's path, then any "\Users\<name>", then the home folder itself on any system (16: the user's name in
// a path becomes <user>; M5a: Linux's /home/<name> was left as it was)
static string hide_paths(string s) {
    s = replace_all_ci(s, U(P.data), "<data>");
    string fwd = U(P.data); for (auto& ch : fwd) if (ch == '\\') ch = '/';
    s = replace_all_ci(s, fwd, "<data>");
    dnos::Path prof = dnos::home();   // os.h (51, step 5)
    if (!prof.empty()) {
        string home = dnos::to_utf8(prof); size_t k = home.find_last_of("\\/");
        string name = k == string::npos ? "" : home.substr(k + 1);
        if (!name.empty()) {
            s = replace_all_ci(s, "\\Users\\" + name, "\\Users\\<user>"); s = replace_all_ci(s, "/Users/" + name, "/Users/<user>");
            s = replace_all_ci(s, home, home.substr(0, k + 1) + "<user>", true);   // after them: Windows' text as it was
        }
    }
    return s;
}
static string make_diag() {                       // called with g_mu held
    string t = "DeepNile diagnostics, made " + iso_now() + " on this computer. Nothing in it was sent, and the program never sends it.\n";
    t += string("[program] dn-engine ") + VERSION + " (round " + ROUND + "), channel major " + std::to_string(MAJOR) + "\n";
    t += system_lines();
    t += string("[engine] ") + es_name(g_state) + " since " + g_since + (g_state == ES::DEGRADED ? " (" + g_what + ")" : "") + "\n";
    for (auto& c : g_children) t += "[child] " + c->name + ": " + cs_name(c->st) + (c->last_exit.is_null() ? "" : ", last exit " + dn::dump(c->last_exit)) + "\n";
    t += "[settings] share " + dn::dump(share_obj()) + "\n";
    t += "[settings] prefs " + dn::dump(prefs_obj()) + "\n";
    t += string("[settings] legal ") + (legal_agreed() ? "agreed" : "not agreed yet") + "\n";
    t += "[log] the engine's own lines of the last 24 hours\n";
    string from = iso_of(unix_now() - 86400);
    std::vector<string> lines;
    for (double back : {86400.0, 0.0}) {
        string day = iso_of(unix_now() - back).substr(0, 10), text;
        if (!read_file(dnos::join(P.logs, W("engine-" + day + ".log")), text)) continue;
        size_t s = 0;
        for (size_t i = 0; i < text.size(); i++) if (text[i] == '\n') { string ln = text.substr(s, i - s); s = i + 1; if (ln.substr(0, 20) >= from.substr(0, 20)) lines.push_back(ln); }
    }
    size_t total = 0, keep = lines.size();
    while (keep > 0 && total + lines[keep - 1].size() < (2u << 20)) { total += lines[keep - 1].size() + 1; keep--; }
    std::map<string, string> seen;
    string body;
    for (size_t i = keep; i < lines.size(); i++) body += lines[i] + "\n";
    string all = t + body, out;
    size_t s = 0;
    for (size_t i = 0; i < all.size(); i++) if (all[i] == '\n') { out += mask_line(all.substr(s, i - s), seen) + "\n"; s = i + 1; }
    out = hide_paths(out);
    if (!g_token.empty()) out = replace_all_ci(out, g_token, "<token>");   // never there; a second guard
    return out;
}

// ---------------------------------------------------------------- the first run's measures (15's step 4; section 29)

static J measure_cards() {   // os.h (51, step 5)
    J a = J::arr();
    for (auto& c : dnos::cards()) { J o = J::obj(); o.set("name", c.name); o.set("mb", (double)(c.own_bytes >> 20)); a.push(o); }
    return a;
}
static J measure_memory() {
    dnos::Memory m = dnos::memory();
    J r = J::obj(); r.set("total_mb", (double)(m.total >> 20)); r.set("free_mb", (double)(m.free >> 20));
    return r;
}
static J measure_disk() {
    dnos::Disk d = dnos::disk(P.data);
    J r = J::obj();
    if (d.known) { r.set("free_gb", (double)(d.free >> 30)); r.set("total_gb", (double)(d.total >> 30)); }
    return r;
}

// the device key (10.1, 10.2; link-security-spec 9d): a seed from the system's source, written once in the form
// mt-id.h's load_key reads ("DNK1" 'D' and a DPAPI blob of the user's scope), never over another file, wiped after
static void make_device_key() {
    dnos::make_dir(dnos::join(P.data, DN_T("keys")));
    Path path = keyp(DN_T("device.key"));
    if (dnos::exists(path)) return;
    unsigned char seed[32];
    if (!random_bytes(seed, sizeof seed)) { LOG.line("KEYS", "no random bytes: the device key was not made"); return; }
    string b, note;
    dnos::Seal s = dnos::seal_key(seed, "DeepNile device key", b, &note);   // os.h (51, step 3; E.9; 102)
    dnos::wipe(seed, sizeof seed);
    if (s == dnos::Seal::REFUSED) { LOG.line("KEYS", "the system's protection failed: the device key was not made"); return; }
    if (!note.empty()) LOG.line("KEYS", "this computer's TPM did not seal it (" + note + ")");   // 102.2: then plain
    dnos::File h;
    if (!h.open_new(path)) { if (!b.empty()) dnos::wipe(&b[0], b.size()); LOG.line("KEYS", "the device key file exists or cannot be made; left as it is"); return; }
    bool wrote = h.write(b.data(), b.size()) && h.flush();
    h.close();
    if (!b.empty()) dnos::wipe(&b[0], b.size());   // a plain key's bytes are its secret
    LOG.line("KEYS", !wrote ? "the device key could not be written"
                     : s == dnos::Seal::PLAIN ? "the device key was made now, in a file only this user can read: no keyring answers on this computer"
                     : s == dnos::Seal::TPM ? "the device key was made now, sealed by this computer's TPM: no keyring answers on this computer"
                                              : "the device key was made now, in the system's protected form");
}

// E.9 (link-security-spec 9e): "protected" when every key file here is in a system's form, "file" when one is plain
// (a Linux computer with no keyring, decision 217), "none" before the first is made; read from each file's first bytes
static string keys_form() {
    bool any = false, plain = false;
    for (auto& e : dnos::list_dir(dnos::join(P.data, DN_T("keys")))) {
        if (e.dir) continue;
        string n = U(e.name);
        if (n != "device.key" && n != "owner.key" && n != "history.key") continue;   // the seeds' files (section 29)
        string head;
        dnos::File f; size_t got = 0; char b[5];
        if (!f.open_read(keyp(e.name.c_str())) || !f.read(b, 5, got)) continue;
        head.assign(b, got);
        any = true;
        if (head.compare(0, 4, "DNK1") != 0) plain = true;
    }
    return !any ? "none" : plain ? "file" : "protected";
}
// E.9: every 'S' key file's keyring item unlocked once at the start, before any child (mt-id.h's keyring_unlock: it may
// show the system's own unlock dialog to the owner; a child never does, SEC-I4). Off Linux it does nothing.
static void keys_unlock() {
    for (auto& e : dnos::list_dir(dnos::join(P.data, DN_T("keys")))) {
        if (e.dir) continue;
        string raw;
        if (!dnos::read_file(keyp(e.name.c_str()), raw, 4096) || raw.compare(0, 5, "DNK1S") != 0) continue;
        string why = mtid::keyring_unlock(raw, U(e.name).c_str());
        if (!why.empty()) LOG.line("KEYS", "the keyring stays locked: " + why);
    }
}

// ---------------------------------------------------------------- the history on this computer (13; round P10: section 34)

static Path hist_dir() { return dnos::join(P.data, DN_T("history")); }
static uint64_t now_ms() { return (uint64_t)(unix_now() * 1000.0); }
#include "reports.inc"
#include "update.inc"   // signed updates (section 42)
#include "syspkg.inc"   // a system package's install, its check of a new package, its folder (section 99, P99)
#include "check.inc"    // the install check (section 97, P89)
#include "help.inc"     // Help's check (section 44)
#include "models.inc"   // models: the catalogue, the fetch, the parts held (section 46)
#include "plan.inc"     // the planner for one computer (section 48)
static bool g_devs_want = false;                        // section 132 (P134): the node's list asked again (devices.inc)
static std::atomic<int> g_store_port{0};                // section 156.2 (P148): the store's door's port while it is open, 0 closed: no member's door is drawn on it
static bool g_node_open_given = false;                  // section 132.1: the {open} the running node was started with
static bool devs_file_keys(std::vector<string>& out);   // devices.inc: the owner's other computers' keys; false: not known yet
static bool devs_any_key(const string& k);              // devices.inc: a key of the node's list, a removed computer's too
static bool cr_pen_held(const string& id);              // credits.inc (section 148.3, P146): a check is open for that computer
static double cr_pen_out_until(const string& id, bool self);   // credits.inc (section 154.4, P148): the day until which that computer is kept out, 0 none
static bool crn_removed_now();                          // credits.inc (section 151, P147): the node's PAY line says this computer was removed by its owner
static void rc_wanted();                                 // recnew.inc: the node's change of words asked again (section 135)
static void devs_replaced_set(bool on, const char* by);   // devices.inc: the node says this owner key was replaced by a recovery (144.3, P145)
static void rc_event(const J& e);                        // recnew.inc: the node's `recnew` event, with why a change was cancelled (143.10, P145)
static double rc_made();                                 // recnew.inc: the time of the OWNREC the node holds now, 0 not known (P142: the stat's `rec`)
static bool g_frs_want = false;                         // section 133 (P135): the node's list of friends asked again (friends.inc)
static bool frs_file_keys(std::vector<string>& out);    // friends.inc: every mutual friend's device keys; false: not known yet
static void frs_event(const J& e);                      // friends.inc: a `pake` event of the friend's run
static void frs_inv_event(const J& e);                  // friends.inc: an `invite` event (section 140, P143)
static void crn_event(const J& e);                      // credits.inc: the node's `pay` event (138.11, P144)
#include "profile.inc"  // the children from the release profile (section 52)
static bool history_key(unsigned char out[32]);   // below (section 34)
static string hist_keep(const unsigned char k[32]);   // below (section 94.3)
static string leave_begin();           // leave.inc (section 96)
static bool leave_after_fail();
static void leave_to_moving(bool adopt);
static bool leave_leaving();
static bool leave_has_computers();
static bool ask_any_open();      // ask.inc (section 96.1)
#include "pair.inc"     // adding a computer by its 9-digit code, the engine's half (section 92, P83)
static bool hist_has_files() {   // a conversation's file, or one set aside (the "*.dnh*" it always looked for)
    for (auto& e : dnos::list_dir(hist_dir())) { string n = U(e.name); size_t k = n.find(".dnh"); if (k != string::npos) return true; }
    return false;
}
// made with the owner; for an owner of an earlier round only while no conversation exists: a lost key never gets a
// silent new one over the conversations it sealed
static bool ensure_history_key() {
    if (dnos::exists(keyp(DN_T("history.key")))) return true;
    if (leave_pending()) return false;   // 96.5: no key is made while a join instead is under way
    if (has_identity() && hist_has_files()) report_fault("engine.degraded", "history", "key_lost");   // problems-spec 2 (94.4: a joined one too)
    if (!owner_exists() || hist_has_files()) return false;
    unsigned char k[32];
    if (!random_bytes(k, 32)) return false;
    dnos::make_dir(dnos::join(P.data, DN_T("keys")));
    bool ok = write_protected_seed(keyp(DN_T("history.key")), k);
    dnos::wipe(k, 32);
    LOG.line("HISTORY", ok ? "the history key was made, in the system's protected form" : "the history key could not be written");
    return ok;
}
static bool history_key(unsigned char out[32]) {
    string raw;
    if (!read_file(keyp(DN_T("history.key")), raw, 1 << 14)) return false;
    std::string bad = mtid::seed_from_bytes(raw, out, "key");
    if (!raw.empty()) dnos::wipe(&raw[0], raw.size());
    if (!bad.empty()) { dnos::wipe(out, 32); return false; }
    return true;
}
// section 94.3: a joined computer keeps the history key its owner's step brought; "" when kept (or the same one was
// here), else why not. Never over a different key while conversation files exist (DP-I10)
static string hist_keep(const unsigned char k[32]) {
    Path p = keyp(DN_T("history.key"));
    if (dnos::exists(p)) {
        unsigned char cur[32];
        bool same = false;
        if (history_key(cur)) { same = crypto_verify32(cur, k) == 0; dnos::wipe(cur, 32); }
        if (same) return "";
        if (hist_has_files()) return "a different history key is here, with conversations: kept as it is";
        Path tmp = keyp(DN_T("history.key.new"));
        dnos::remove(tmp);
        if (!write_protected_seed(tmp, k)) return "it could not be written";
        if (!dnos::rename_over(tmp, p)) { dnos::remove(tmp); return "it could not be put in place"; }
        return "";
    }
    dnos::make_dir(dnos::join(P.data, DN_T("keys")));
    return write_protected_seed(p, k) ? "" : "it could not be written";
}
static void set_aside_file(const string& hexid) {
    report_fault("history.damaged", "history", "set_aside");
    Path p = dnh::path_of(hist_dir(), hexid);
    dnos::rename_over(p, p + DN_T(".bad"));
    LOG.line("HISTORY", "a conversation's file did not open whole: set aside as " + hexid + ".dnh.bad (H-I3)");
}
enum class Got { OK, NO_KEY, NOT_FOUND, SET_ASIDE };
static Got open_conv(const string& hexid, unsigned char id[16], std::vector<J>& recs) {
    if (!dnh::unhex(hexid, id, 16)) return Got::NOT_FOUND;
    unsigned char hk[32];
    if (!history_key(hk)) return Got::NO_KEY;
    uint64_t whole = 0;
    dnh::Open o = dnh::read_conv(dnh::path_of(hist_dir(), hexid), hk, id, recs, whole);
    dnos::wipe(hk, 32);
    if (o == dnh::Open::MISSING) return Got::NOT_FOUND;
    if (o == dnh::Open::DAMAGED) { set_aside_file(hexid); return Got::SET_ASIDE; }
    return Got::OK;
}
static bool rec_before(const J& a, const J& b) {
    double ta = a.num("time"), tb = b.num("time");
    if (ta != tb) return ta < tb;
    return a.str("id") < b.str("id");
}
// the conversation as the newest records say: title, model, reach, pinned, in the bin or not (13); sorts the records
static J conv_meta(std::vector<J>& recs) {
    std::sort(recs.begin(), recs.end(), rec_before);
    J m = J::obj();
    m.set("title", ""); m.set("model", ""); m.set("reach", ""); m.set("project", ""); m.set("pinned", false); m.set("binned", false);
    double t = 0, bin_at = 0;
    for (auto& r : recs) {
        string k = r.str("t");
        t = std::max(t, r.num("time"));
        if (k == "meta") {
            for (const char* f : {"title", "model", "reach", "project"}) if (r.get(f) && r.get(f)->is_str()) m.set(f, r.str(f));   // project: section 65
            if (r.get("pinned")) m.set("pinned", r.flag("pinned"));
        } else if (k == "bin") { m.set("binned", r.flag("on")); bin_at = r.num("time"); }
    }
    double n = 0; for (auto& r : recs) if (r.str("t") != "part") n++;   // section 59 (AF-E3): an answer's parts not counted
    m.set("time", t); m.set("bin_at", bin_at); m.set("records", n);
    return m;
}
static J conv_list(bool with_bin) {
    J convs = J::arr(), aside = J::arr();
    std::vector<string> names;
    for (auto& e : dnos::list_dir(hist_dir())) names.push_back(U(e.name));   // os.h (51, step 5b)
    std::sort(names.begin(), names.end());
    for (auto& n : names) {
        if (ends_with(n, ".dnh.bad")) { aside.push(n); continue; }
        if (!ends_with(n, ".dnh") || n.size() != 36) continue;
        string hexid = n.substr(0, 32);
        unsigned char id[16];
        std::vector<J> recs;
        Got g = open_conv(hexid, id, recs);
        if (g == Got::SET_ASIDE) { aside.push(hexid + ".dnh.bad"); continue; }
        if (g != Got::OK) continue;
        J m = conv_meta(recs);
        if (m.flag("binned") && !with_bin) continue;
        m.set("conv", hexid);
        convs.push(m);
    }
    std::sort(convs.a.begin(), convs.a.end(), [](const J& x, const J& y) {
        if (x.flag("pinned") != y.flag("pinned")) return x.flag("pinned");
        return x.num("time") > y.num("time");
    });
    J r = J::obj(); r.set("convs", convs); r.set("set_aside", aside);
    return r;
}
static uint64_t g_bin_swept = 0;
// a conversation thirty days in the bin is erased (13), at the start and once a day
static void bin_sweep() {
    g_bin_swept = now_ms();
    if (!has_identity() || leave_pending()) return;   // 94.4; 96.5 (IJ-I2)
    J l = conv_list(true);
    for (auto& c : l.get("convs")->a)
        if (c.flag("binned") && (double)g_bin_swept - c.num("bin_at") >= 30.0 * 86400 * 1000) {
            dnos::remove(dnh::path_of(hist_dir(), c.str("conv")));
            LOG.line("HISTORY", "a conversation thirty days in the bin was erased");
        }
}
static void history_at_start() {
    leave_startup();    // 96.5: a join instead left in the middle, gone on with or undone, before the node starts
    joined_refresh();   // 94.4: whether this computer is one of its owner's, read once at the start
    if (!has_identity() || leave_pending()) return;
    ensure_history_key();
    bin_sweep();
}
static string lower_ascii(string s) { for (auto& ch : s) if (ch >= 'A' && ch <= 'Z') ch = (char)(ch + 32); return s; }
static string snippet(const string& text, size_t at, size_t qn) {
    size_t s = at > 40 ? at - 40 : 0, e = std::min(text.size(), at + qn + 40);
    while (s > 0 && ((unsigned char)text[s] & 0xC0) == 0x80) s--;
    while (e < text.size() && ((unsigned char)text[e] & 0xC0) == 0x80) e++;
    return (s ? "\xE2\x80\xA6" : "") + text.substr(s, e - s) + (e < text.size() ? "\xE2\x80\xA6" : "");
}
// a record appended to a conversation: 0 written (rec gets its id, unless keep_id and it has one, and its time), 1 no
// history key, 2 no such conversation, 3 not written (the file stays as it was); all: every record after it
static int conv_write(const string& hexid, J& rec, bool keep_id, std::vector<J>* all = nullptr) {
    unsigned char cid[16];
    std::vector<J> recs;
    Got g = open_conv(hexid, cid, recs);
    if (g == Got::NO_KEY) return 1;
    if (g != Got::OK) return 2;
    // a record's time: the later of the clock and one millisecond after the newest record already here (34, H-I5),
    // so two actions in one millisecond, or a clock set back, never reorder a conversation's records
    double newest = 0;
    for (auto& x : recs) newest = std::max(newest, x.num("time"));
    if (!keep_id || rec.str("id").empty()) rec.set("id", dnh::rec_id());
    rec.set("time", std::max((double)now_ms(), newest + 1));
    if (!rec.get("parent")) rec.set("parent", "");
    unsigned char hk[32];
    if (!history_key(hk)) return 1;
    bool ok = dnh::append(dnh::path_of(hist_dir(), hexid), hk, cid, rec, false);
    dnos::wipe(hk, 32);
    if (!ok) { LOG.line("HISTORY", "a record could not be written: the file stays as it was"); return 3; }
    recs.push_back(rec);
    if (all) all->swap(recs);
    return 0;
}
static bool ask_open_answer(const string& aid);   // ask.inc (section 59)
// section 59 (AF-E2): an answer a stop cut (its parts, no record of its own, no head of this engine writing it) gets its
// record when its conversation is read: failed, interrupted, its text the parts applied in their order (AF-I2)
static void conv_settle(const string& hexid, std::vector<J>& recs) {
    std::map<string, string> model_of;   // a turn's model
    std::map<string, double> recorded;   // an answer's latest record (its own or a replacing one): its time
    std::vector<string> order;
    std::map<string, std::vector<J>> parts;
    for (auto& r : recs) {
        string k = r.str("t");
        if (k == "turn") model_of[r.str("id")] = r.str("model");
        else if (k == "answer") { string a = r.get("replaces") ? r.str("replaces") : r.str("id"); recorded[a] = std::max(recorded.count(a) ? recorded[a] : 0.0, r.num("time")); }
        else if (k == "part") { string a = r.str("answer"); if (!parts.count(a)) order.push_back(a); parts[a].push_back(r); }
    }
    std::vector<J> made;
    for (auto& aid : order) {
        if (aid.empty() || ask_open_answer(aid)) continue;
        auto& ps = parts[aid];
        std::sort(ps.begin(), ps.end(), rec_before);
        bool after = recorded.count(aid) && ps.back().num("time") > recorded[aid];   // section 64 (CT-E3): a continuation a stop cut
        if (recorded.count(aid) && !after) continue;
        string text, turn; double n = 0;
        for (auto& p : ps) {
            size_t at = (size_t)std::max(0.0, p.num("at", 0)), i = 0, ch = 0;
            while (i < text.size() && ch < at) { i++; while (i < text.size() && ((unsigned char)text[i] & 0xC0) == 0x80) i++; ch++; }
            text = text.substr(0, i) + p.str("text");
            n = p.num("n", n); turn = p.str("turn");
        }
        J rec = J::obj();
        rec.set("t", "answer"); rec.set(after ? "replaces" : "id", aid); rec.set("parent", turn); rec.set("text", text);
        rec.set("reason", "failed"); rec.set("code", "interrupted"); rec.set("words", n); rec.set("ms", 0.0);
        J pos = J::obj(); pos.set("used", 0.0); pos.set("limit", J()); rec.set("positions", pos);
        rec.set("model", model_of.count(turn) ? model_of[turn] : string());
        made.push_back(rec);
    }
    for (auto& rec : made) {
        std::vector<J> all;
        if (conv_write(hexid, rec, true, &all) == 0) {
            recs.swap(all);
            LOG.line("HISTORY", "an answer a stop cut closed from its parts (" + std::to_string((long long)rec.num("words", 0)) + " words; section 59)");   // a count only (AS-I3)
        }
    }
}
static void conv_append(const std::shared_ptr<Client>& c, const J& id, const string& hexid, J rec) {
    std::vector<J> recs;
    int e = conv_write(hexid, rec, false, &recs);
    if (e == 1) { c->error(id, "not_available", "err.history_key"); return; }
    if (e == 2) { c->error(id, "not_found", "err.no_conv"); return; }
    if (e == 3) { c->error(id, "internal", "err.history_write"); return; }
    J m = conv_meta(recs); m.set("conv", hexid);
    c->reply(id, m);
}
static J ask_streaming(const string& conv);   // ask.inc (section 53)
#include "projects.inc"   // projects (section 65)
#include "leave.inc"      // "Join my other computers instead" (section 96, P86)
static void conv_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a) {
    if (leave_pending()) { J d = J::obj(); d.set("why", "moving"); c->error(id, "not_ready", "err.not_ready", d); return; }   // 96.5 (IJ-I2): before any file is opened
    if (!has_identity()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return; }   // 94.4: home or joined
    if (!ensure_history_key()) { c->error(id, "not_available", "err.history_key"); return; }
    if (op == "conv.list") {
        if (now_ms() - g_bin_swept > 86400000ull) bin_sweep();
        c->reply(id, conv_list(a.flag("bin")));
        return;
    }
    if (op == "conv.new") {
        unsigned char cid[16], hk[32];
        if (!dnh::rnd(cid, 16) || !history_key(hk)) { c->error(id, "not_available", "err.history_key"); return; }
        dnos::make_dir(hist_dir());
        J rec = J::obj();
        rec.set("t", "meta"); rec.set("id", dnh::rec_id()); rec.set("parent", ""); rec.set("time", (double)now_ms());
        rec.set("title", a.str("title")); rec.set("model", a.str("model")); rec.set("reach", a.str("reach", "mine")); rec.set("pinned", false);
        if (!a.str("project").empty()) {   // section 65: made in a project
            std::vector<J> prs;
            if (pj_read(prs) != Got::OK || !pj_map(prs).count(a.str("project"))) { dnos::wipe(hk, 32); J d = J::obj(); d.set("why", "project"); c->error(id, "bad_request", "err.bad_request", d); return; }
            rec.set("project", a.str("project"));
        }
        string hexid = dnh::hex(cid, 16);
        bool ok = dnh::append(dnh::path_of(hist_dir(), hexid), hk, cid, rec, true);
        dnos::wipe(hk, 32);
        if (!ok) { c->error(id, "internal", "err.history_write"); return; }
        J r = J::obj(); r.set("conv", hexid);
        c->reply(id, r);
        return;
    }
    if (op == "conv.search") {
        string q = lower_ascii(a.str("q"));
        if (q.empty() || q.size() > 200) { c->error(id, "bad_request", "err.bad_request"); return; }
        J hits = J::arr(), l = conv_list(false);
        for (auto& cv : l.get("convs")->a) {
            unsigned char cid[16];
            std::vector<J> recs;
            if (open_conv(cv.str("conv"), cid, recs) != Got::OK) continue;
            std::sort(recs.begin(), recs.end(), rec_before);
            for (auto& r : recs) {
                string k = r.str("t");
                if (k != "turn" && k != "answer" && k != "edit") continue;
                string text = r.str("text");
                size_t at = lower_ascii(text).find(q);
                if (at == string::npos) continue;
                J h = J::obj(); h.set("conv", cv.str("conv")); h.set("turn", r.str("id")); h.set("snippet", snippet(text, at, q.size()));
                hits.push(h);
                if (hits.a.size() >= 50) break;
            }
            if (hits.a.size() >= 50) break;
        }
        J r = J::obj(); r.set("hits", hits);
        c->reply(id, r);                                   // opened in memory only: no index on disk (H-I1)
        return;
    }
    string hexid = a.str("conv");
    if (op == "conv.rename" || op == "conv.pin") {
        J rec = J::obj(); rec.set("t", "meta");
        if (op == "conv.rename") {
            string tt = a.str("title");
            if (tt.size() > 300) { c->error(id, "bad_request", "err.bad_request"); return; }
            rec.set("title", tt);
        } else rec.set("pinned", a.flag("on"));
        conv_append(c, id, hexid, rec);
        return;
    }
    if (op == "conv.move") {   // section 65 (PJ-E2): into a project, or "" for none; a waiting head of it is closed (PJ-E3)
        string pid = a.str("project");
        if (!pid.empty()) {
            std::vector<J> prs;
            if (pj_read(prs) != Got::OK || !pj_map(prs).count(pid)) { J d = J::obj(); d.set("why", "project"); c->error(id, "bad_request", "err.bad_request", d); return; }
        }
        J rec = J::obj(); rec.set("t", "meta"); rec.set("project", pid);
        ask_conv_changed(hexid);
        conv_append(c, id, hexid, rec);
        return;
    }
    if (op == "conv.delete" || op == "conv.restore") {
        J rec = J::obj(); rec.set("t", "bin"); rec.set("on", op == "conv.delete");
        conv_append(c, id, hexid, rec);
        return;
    }
    unsigned char cid[16];
    std::vector<J> recs;
    Got g = open_conv(hexid, cid, recs);
    if (g == Got::NO_KEY) { c->error(id, "not_available", "err.history_key"); return; }
    if (g != Got::OK) { c->error(id, "not_found", "err.no_conv"); return; }
    if (op == "conv.get" || op == "conv.export") conv_settle(hexid, recs);   // section 59 (AF-E2)
    J meta = conv_meta(recs);
    if (op == "conv.get") {
        J arr = J::arr(); for (auto& r : recs) if (r.str("t") != "part") { J x = r; if (x.get("rec")) x.set("rec", J()); arr.push(x); }   // AF-E3; section 79: no head's record
        J r = J::obj(); r.set("conv", hexid); r.set("meta", meta); r.set("records", arr);
        r.set("streaming", ask_streaming(hexid));   // section 53 (9.4): the answer in flight, from its head
        c->reply(id, r);
        return;
    }
    if (op == "conv.export") {
        string fmt = a.str("format", "md");
        string text;
        if (fmt == "json") {
            J arr = J::arr(); for (auto& r : recs) if (r.str("t") != "part") { J x = r; if (x.get("rec")) x.set("rec", J()); arr.push(x); }   // AF-E3; section 79
            J o = J::obj(); o.set("conv", hexid); o.set("meta", meta); o.set("records", arr);
            text = dn::dump(o);
        } else if (fmt == "md") {
            text = "# " + (meta.str("title").empty() ? string("Conversation") : meta.str("title")) + "\n\n";
            std::map<string, string> newest;   // part 3 (AS-E4): an answer a later record replaces is shown as that record says
            for (auto& r : recs) if (r.str("t") == "answer" && r.get("replaces")) newest[r.str("replaces")] = r.str("text");
            for (auto& r : recs) {
                string k = r.str("t");
                if (k == "turn") text += "**You:** " + r.str("text") + "\n\n";
                else if (k == "edit") text += "**You (edited):** " + r.str("text") + "\n\n";
                else if (k == "answer" && !r.get("replaces")) text += "**DeepNile:** " + (newest.count(r.str("id")) ? newest[r.str("id")] : r.str("text")) + "\n\n";
            }
        } else { c->error(id, "bad_request", "err.bad_request"); return; }
        if (a.get("path")) {   // section 61 (CA-E5): written where the owner chose in the frame's save window, never over a file
            Path path = W(a.str("path"));
            if (path.size() < 3 || !dnos::is_full(path)) { J d = J::obj(); d.set("why", "not a full path"); c->error(id, "bad_request", "err.bad_request", d); return; }
            dnos::File h;
            if (!h.open_new(path)) {
                J d = J::obj(); d.set("why", dnos::exists(path) ? "exists" : "cannot write");
                c->error(id, "bad_request", "err.bad_request", d);
                return;
            }
            bool ok = h.write(text.data(), text.size()) && h.flush();
            h.close();
            if (!ok) { dnos::remove(path); J d = J::obj(); d.set("why", "cannot write"); c->error(id, "bad_request", "err.bad_request", d); return; }
            LOG.line("HISTORY", "a conversation exported (" + fmt + ", " + std::to_string((long long)text.size()) + " bytes) where the user chose");   // counts only
            J r = J::obj(); r.set("path", a.str("path")); r.set("bytes", (double)text.size());
            c->reply(id, r);
            return;
        }
        J r = J::obj(); r.set("text", text);
        c->reply(id, r);
        return;
    }
    c->error(id, "bad_request", "err.bad_request");
}

#include "ask.inc"      // asking: the engine's client of head-serve (section 52, part 3)
#include "devices.inc"  // My computers: the list, a rename, a removal (section 132, P134)
#include "link.h"       // the friend's invite link, its one reader (section 137, P139)
#include "friends.inc"  // Friends: the list, the invite, an ending (section 133, P135)
#include "recnew.inc"   // new recovery words with other computers, the two days (section 135, P137)
// P142: the pure readers of the real node's words, each with a line the node really says (directory-spec 3b.9 to 3b.11,
// "as built"); nullptr when every case holds, else the first that does not
static const char* p142_selftest_fail() {
    if (string(devs_refusal("bad: this node runs without --owner-key")) != "not_home" || string(devs_refusal("bad: the owner's computer cannot remove itself")) != "self"
        || string(devs_refusal("bad: not one of this owner's computers")) != "gone" || string(devs_refusal("bad: a removed computer is not renamed")) != "gone"
        || string(devs_refusal("bad: NAME (64 bytes at most) and SYSTEM (32) percent-encoded UTF-8, no control byte, - for empty")) != "name"
        || string(devs_refusal("bad: the record was not made")) != "node" || string(devs_refusal("")) != "node") return "a rename's or a removal's refusal";
    if (string(frs_refusal("busy friend")) != "busy" || string(frs_refusal("err friend sign needs --owner-key (the owner's home device)")) != "not_home"
        || string(frs_refusal("err the code is nine digits")) != "code" || string(frs_refusal("err friend sign needs --dir and --device-key")) != "node" || string(frs_refusal("")) != "node") return "a friend's code's refusal";
    if (string(frs_line_refusal("err not the home")) != "not_home" || string(frs_line_refusal("err no such friend")) != "gone"
        || string(frs_line_refusal("err NAME: 64 bytes at most, percent-encoded UTF-8, no control byte, - for none")) != "name" || string(frs_line_refusal("err the ending was not made")) != "node") return "a friend's name's or ending's refusal";
    if (frs_why("5 wrong tries") != "tries" || frs_why("expired") != "timeout" || frs_why("your own code") != "own" || frs_why("old owner") != "own" || frs_why("clocks apart") != "clock"
        || frs_why("too many friends") != "full" || frs_why("wrong code") != "code" || frs_why("not found") != "not_found" || frs_why("no answer") != "no_answer" || frs_why("bad offer") != "no_answer"
        || frs_why("no link pairing") != "no_answer" || frs_why("something new") != "other") return "a friend's run's failure word";
    if (rc_refusal("err recnew: one waits") != "change" || rc_refusal("err recnew: not the home") != "not_home" || rc_refusal("err recnew: not newer than the record held") != "clock"
        || rc_refusal("err recnew: this owner key was replaced") != "replaced" || rc_refusal("err recnew: the signature does not check") != "refused" || rc_refusal("err recnew: not taken") != "refused"
        || rc_refusal("err recno: none waits") != "none" || rc_refusal("err recno: this computer was removed") != "removed" || rc_refusal("err recno: not made") != "refused"
        || rc_refusal("bad: dir want|drop") != "node" || rc_refusal("") != "node") return "new words' or a stop's refusal";
    {
        const RcState keep = g_rc; const string rec(282, 'a');
        bool q = rc_take("REC state=waiting left=0 mine=1 hash=0123456789abcdef due=1 hear=3540\nOWNREC " + rec + "\nok\n") && g_rc.due && g_rc.hear == 3540 && rc_change().str("state") == "checking" && rc_change().num("left_s", -1) == 0;
        bool p = rc_take("REC state=waiting left=90000 mine=0 hash=0123456789abcdef\nOWNREC " + rec + "\nok\n") && !g_rc.due && rc_change().str("state") == "waiting" && !rc_change().flag("mine", true);
        bool w0 = rc_take("REC state=waiting left=0 mine=0 hash=0123456789abcdef due=0 hear=0\nok\n") && rc_change().str("state") == "checking" && !rc_change().get("hear_s")->is_num();   // the engine's own count at 0: never "in 0 minutes"
        bool n0 = rc_take("REC state=none\nOWNREC " + rec + "\nok\n") && !rc_change().is_obj() && rc_take("REC state=none\nok\n") && !rc_take("REC state=waiting mine=1\nok\n") && !rc_take("bad: dir owner\n");
        g_rc = keep;
        if (!q || !p || !w0 || !n0) return !q ? "recstat due=1" : !p ? "recstat of v9.8p" : !w0 ? "recstat left=0" : "recstat none, or a line of another form";
    }
    {
        const string a = "{\"v\":1,\"parts\":[],\"rec\":1765300000}", b = "{\"v\":1,\"parts\":[]}", c2 = "{\"v\":1,\"parts\":[],\"rec\":\"x\"}";
        auto hx = [](const string& s) { return hex((const unsigned char*)s.data(), s.size()); };
        if (devs_stat_rec(hx(a)) != 1765300000.0 || devs_stat_rec(hx(b)) != -1 || devs_stat_rec(hx(c2)) != -1 || devs_stat_rec("-") != -1 || !devs_parts(hx(a)).is_arr()) return "a stat's rec";
    }
    {   // the list: a node that names no computer as this one has not told the list yet (its `ok 0` before an owner is there)
        const std::vector<Dev> keep = g_devs; const bool k1 = g_devs_known, k2 = g_devs_removed;
        const string me = "DEVICE " + string(64, '1') + " seq=3 since=1765000000 home=1 self=1 revoked=0 gone=0 up=1 seen=0 name=PC system=Windows%2011 stat=-\n";
        const string him = "DEVICE " + string(64, '2') + " seq=1 since=1765000100 home=0 self=0 revoked=0 gone=0 up=0 seen=-1 name=- system=- stat=-\n";
        bool none = !devs_take("ok 0\n"), other = !devs_take(him + "ok 1\n"), both = devs_take(me + him + "ok 2\n") && g_devs.size() == 2 && g_devs[0].self && g_devs[0].system == "Windows 11" && g_devs[1].seen == -1 && g_devs[1].name.empty();
        bool gone = devs_take("REVOKED from=1765200000\n" + him + "ok 1\n") && g_devs_removed;
        g_devs = keep; g_devs_known = k1; g_devs_removed = k2;
        if (!none || !other || !both || !gone) return "the list of computers";
    }
    return nullptr;
}
#include "credits.inc"  // Credits: the four ops against the node (138.11, P144), or a test's stand-in file (section 138, P140)

// ---------------------------------------------------------------- the ops (4.5; this round: section 24)

static const char* OPS[] = {"hello", "state.get", "state.watch", "unwatch", "prefs.get", "prefs.set", "legal.get", "legal.agree", "engine.quit", "log.tail",
                            "offer.get", "offer.set", "offer.why", "offer.preview", "share.pause", "share.resume", "share.watch",
                            "diag.make", "diag.save", "diag.drop", "first.measure", "first.finish", "check.card_yes", "notices.get",
                            "id.get", "id.owner.new", "id.recovery.show", "id.recovery.check", "id.recovery.skip", "id.recovery.renew", "id.recovery.cancel", "id.recovery.stop",
                            "conv.new", "conv.list", "conv.get", "conv.rename", "conv.pin", "conv.delete", "conv.restore", "conv.search", "conv.export", "conv.move",
                            "project.list", "project.new", "project.set", "project.delete",
                            "ask.quote", "ask.send", "ask.stop", "ask.watch", "ask.continue",
                            "reports.get", "report.note", "update.get", "update.check", "update.yes", "update.apply", "help.check",
                            "model.list", "model.fetch", "model.pause", "model.resume", "model.peer_yes", "model.remove", "model.watch", "model.assemble", "model.plan", "model.check",
                            "advice.get", "advice.decline",
                            "device.pair.new", "device.pair.enter", "device.pair.approve", "device.pair.cancel", "device.pair.get",
                            "device.list", "device.rename", "device.remove",
                            "friend.list", "friend.invite", "friend.invite.cancel", "friend.accept", "friend.rename", "friend.remove",
                            "friend.link", "friend.take",    // 140.4 (P143): friend.link was missing since P139
                            "friend.key"};                   // 163.1 (P150)
static void request_stop(const string& why);

static J tail_lines(int n) {
    string text; J out = J::arr();
    if (!read_file(LOG.today_path(), text)) return out;
    std::vector<string> lines; size_t s = 0;
    for (size_t i = 0; i < text.size(); i++) if (text[i] == '\n') { lines.push_back(text.substr(s, i - s)); s = i + 1; }
    std::map<string, string> seen;
    size_t from = lines.size() > (size_t)n ? lines.size() - n : 0;
    for (size_t i = from; i < lines.size(); i++) out.push(mask_line(lines[i], seen));
    return out;
}

static void handle(const std::shared_ptr<Client>& c, const string& line) {
    J m; string perr;
    if (!dn::parse(line, m, &perr) || !m.is_obj()) { J d = J::obj(); d.set("why", perr.empty() ? "not an object" : perr); c->error(J(), "bad_request", "err.bad_request", d); return; }
    J id = m.get("id") ? *m.get("id") : J();
    string op = m.str("op");
    const J* av = m.get("a");
    J a = av && av->is_obj() ? *av : J::obj();
    // 143.9 (LK-I12): a request that holds an invite's text or a code is wiped, parsed form and line, when its op has answered
    struct SecretReq { J& m; J& a; Client& c; bool on; ~SecretReq() { if (on) { m.wipe(); a.wipe(); c.secret_line = true; } } };
    SecretReq secret_req{m, a, *c, op == "friend.take" || op == "friend.link" || op == "friend.accept" || (op == "friend.invite" && a.get("for"))};   // 163.3 (BI-I3): a request that carries a person's key
    if (!id.is_num()) { c->error(id, "bad_request", "err.bad_request", J::obj()); return; }
    if (m.get("v") && m.num("v", -1) != MAJOR && op != "hello") { c->error(id, "needs_update", "err.f05"); return; }

    if (!c->hello_ok) {
        if (op != "hello") {
            c->error(id, "bad_token", "err.bad_token");
            if (++c->bad_tokens >= 3) c->ending = true;
            return;
        }
        if (!ct_equal(a.str("token"), g_token)) {
            LOG.line("CHANNEL", "client " + std::to_string(c->num) + ": a wrong token");
            c->error(id, "bad_token", "err.bad_token");
            if (++c->bad_tokens >= 3) c->ending = true;
            return;
        }
        bool ours = false;
        if (const J* mj = a.get("majors")) for (auto& x : mj->a) if (x.is_num() && x.n == MAJOR) ours = true;
        if (!ours) { J d = J::obj(); d.set("major", MAJOR); c->error(id, "needs_update", "err.f05", d); return; }
        c->hello_ok = true;
        LOG.line("CHANNEL", "client " + std::to_string(c->num) + ": hello from " + a.str("client", "?") + " " + a.str("client_version", "?"));
        J r = J::obj();
        r.set("engine_version", VERSION); r.set("release", VERSION); r.set("major", MAJOR); r.set("minor", MINOR);
        J ops = J::arr(); for (auto o : OPS) if (string(o) != "hello") ops.push(o);
        if (g_test) ops.push("test.noise");
        { std::lock_guard<std::mutex> cg(g_mu); if (cr_on()) for (auto o : CR_OPS) ops.push(o); }   // section 138: listed only while a source exists (CRD-I8); 138.11: the node with a pay path
        r.set("ops", ops); r.set("stage", "A");
        c->reply(id, r);
        return;
    }

    std::unique_lock<std::mutex> g(g_mu);
    static const std::set<string> before_agree = {"hello", "state.get", "state.watch", "unwatch", "prefs.get", "prefs.set", "legal.get", "legal.agree", "engine.quit", "log.tail",
                                                  "diag.make", "diag.save", "diag.drop", "reports.get", "report.note", "reports.kick",
                                                  "update.get", "update.check", "update.yes", "update.apply", "help.check"};
    bool known = std::find_if(std::begin(OPS), std::end(OPS), [&](const char* o) { return op == o; }) != std::end(OPS) || (g_test && (op == "test.noise" || op == "reports.kick")) || (cr_on() && cr_is_op(op));
    if (!known) { J d = J::obj(); d.set("op", op); c->error(id, "unknown_op", "err.unknown_op", d); return; }
    if (!legal_agreed() && !before_agree.count(op)) { J d = J::obj(); d.set("for", "legal.agree"); c->error(id, "not_ready", "err.not_ready", d); return; }

    if (op == "hello") { c->error(id, "bad_request", "err.bad_request"); return; }
    if (op == "state.get") { c->reply(id, state_obj()); return; }
    if (op == "state.watch") {
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "state"; }
        c->reply(id, J::obj());
        return;
    }
    if (op == "unwatch") {
        double sub = a.num("sub", -1);
        bool had;
        { std::lock_guard<std::mutex> cg(c->mu); had = c->subs.erase(sub) > 0; }
        if (!had) { c->error(id, "not_found", "err.not_found"); return; }
        c->reply(id, J::obj());
        return;
    }
    if (op == "prefs.get") { c->reply(id, prefs_obj()); return; }
    if (op == "reports.get") { g.unlock(); c->reply(id, reports_get()); return; }   // problems-spec 4
    if (op == "help.check") { g.unlock(); c->reply(id, help_check()); return; }     // section 44: read here, nothing sent
    // models (section 46): g_mu let go first, then the models' lock (the order models.inc keeps)
    if (op == "model.list") { g.unlock(); c->reply(id, model_list()); return; }
    if (op == "advice.get") { bool on = share_obj().flag("on"); g.unlock(); c->reply(id, advice_get(on)); return; }   // section 76 (AD)
    if (op == "advice.decline") { g.unlock(); advice_decline(); c->reply(id, J::obj()); return; }
    if (op == "model.fetch") {
        J sh = share_obj(); const J* dg = sh.get("disk_gb");
        double ceiling = dg && dg->is_num() ? dg->n : -1;
        g.unlock();
        string code; J d; J r = model_fetch(a, ceiling, code, d);
        if (!code.empty()) { if (d.is_obj()) c->error(id, code.c_str(), "err." + code, d); else c->error(id, code.c_str(), "err." + code); return; }
        c->reply(id, r); return;
    }
    if (op == "model.pause" || op == "model.resume" || op == "model.peer_yes") {
        g.unlock(); string code = model_job_op(op, a);
        if (!code.empty()) { c->error(id, code.c_str(), "err." + code); return; }
        c->reply(id, J::obj()); return;
    }
    if (op == "model.remove") {   // part 2 (MB-E2): each member whose run holds a removed unit is stopped first, then the remove
        std::vector<string> keys;
        if (const J* ps = a.get("parts")) if (ps->is_arr()) for (auto& cp : g_children) {
            Child& mc = *cp;
            if (mc.role_name != "member" || mc.retire || mc.run.model != a.str("model")) continue;
            bool hit = false; for (auto& p : ps->a) if (p.is_num() && (int)p.n >= mc.run.a && (int)p.n < mc.run.b) hit = true;
            if (!hit) continue;
            mc.hold = true; keys.push_back(mc.run.key);
            if (mc.proc.running() && mc.st != CS::STOPPING) { LOG.line("STOP", mc.name + ": a unit of its run is being removed"); ask_stop(mc, false); }
        }
        g.unlock();
        auto mine = [&](const Child& x) { return x.role_name == "member" && std::find(keys.begin(), keys.end(), x.run.key) != keys.end(); };
        for (uint64_t until = mono_ms() + scaled(30) + 3000; !keys.empty() && mono_ms() < until;) {
            bool any = false;
            { std::lock_guard<std::mutex> l(g_mu); for (auto& cp : g_children) if (mine(*cp) && cp->proc.running()) any = true; }
            if (!any) break;
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }
        string code = model_remove(a);
        if (!keys.empty()) { std::lock_guard<std::mutex> l(g_mu); members_look(); for (auto& cp : g_children) if (mine(*cp)) cp->hold = false; }
        if (!code.empty()) { c->error(id, code.c_str(), "err." + code); return; }
        c->reply(id, J::obj()); return;
    }
    if (op == "model.check") {   // section 49
        g.unlock(); string code; J r = model_check(a, code);
        if (!code.empty()) { c->error(id, code.c_str(), "err." + code); return; }
        c->reply(id, r); return;
    }
    if (op == "model.plan") {   // section 48: it proposes; it never fetches (PL-I1)
        J sh = share_obj(); g.unlock(); string code; J r = model_plan(a, sh, code);
        if (!code.empty()) { c->error(id, code.c_str(), "err." + code); return; }
        c->reply(id, r); return;
    }
    if (op == "model.assemble") {   // section 47
        g.unlock(); string code, why; J r = model_assemble(a, code, why);
        if (!code.empty()) { J d = J::obj(); if (!why.empty()) d.set("why", why); c->error(id, code.c_str(), "err." + code, d); return; }
        c->reply(id, r); return;
    }
    if (op == "model.watch") { { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "model"; } c->reply(id, J::obj()); return; }
    // signed updates (42.5): g_mu let go first, then the update lock (the order update.inc keeps)
    if (op == "update.get") { g.unlock(); std::lock_guard<std::mutex> u(g_up_mu); c->reply(id, up_obj()); return; }
    if (op == "update.check") {
        g.unlock();
        std::lock_guard<std::mutex> u(g_up_mu);
        if (g_up_first_done && !g_up_mirrors.empty()) up_check_locked();
        c->reply(id, up_obj());
        return;
    }
    if (op == "update.apply") {   // 42.4b: the frame's runner gets the plan; the state is saved before the answer
        g.unlock();
        std::lock_guard<std::mutex> u(g_up_mu);
        string why; J plan = up_apply(why);
        if (!plan.is_obj()) { J d = J::obj(); d.set("why", why); c->error(id, "not_ready", "err.update_apply", d); return; }
        up_changed();
        c->reply(id, plan);
        return;
    }
    if (op == "check.card_yes") {   // 97.5a (CS-I2): the owner's yes to the card's set, naming the figure shown
        const J* fig = a.get("mb");
        if (!fig || !fig->is_num() || fig->n < 0 || fig->n != (double)(uint64_t)fig->n) { c->error(id, "bad_request", "err.bad_request"); return; }
        g.unlock();
        J d; string err = card_yes((uint64_t)fig->n, d);
        if (!err.empty()) { c->error(id, err.c_str(), "err.bad_request", d); return; }
        c->reply(id, J::obj());
        return;
    }
    if (op == "notices.get") {   // 97.5a (CR4): the card's set's licence texts while it is in place
        g.unlock();
        c->reply(id, card_notices());
        return;
    }
    if (op == "update.yes") {   // UT-I9: a yes names the staged version and is used once
        string v = a.str("version");
        g.unlock();
        std::lock_guard<std::mutex> u(g_up_mu);
        if (sys_install()) { J d = J::obj(); d.set("why", "system"); c->error(id, "not_ready", "err.update_yes", d); return; }   // 99.6
        const J* staged = g_up.get("available");
        if (g_up.str("state", "") != "STAGED" || !staged || staged->str("version") != v || g_up.str("yes", "") == v) {   // used once
            J d = J::obj(); d.set("state", g_up.str("state", "")); c->error(id, "bad_request", "err.update_yes", d); return;
        }
        g_up.set("yes", v);
        LOG.line("UPDATE", "the owner said yes to " + v);
        up_changed();
        c->reply(id, up_obj());
        return;
    }
    if (op == "reports.kick" && g_test) {   // tests only: try a send now instead of in the hour
        { std::lock_guard<std::mutex> k(g_rep_mu); g_rep_kick = true; }
        g_rep_cv.notify_all();
        c->reply(id, J::obj());
        return;
    }
    if (op == "report.note") {   // the frame's two faults and the page's one (problems-spec 2); any other kind is refused
        string k = a.str("kind");
        double cd = a.num("code", -1);
        string pg = a.str("part"), pc = a.str("code");   // "" when absent or not a string (json.h's str)
        if (k == "frame.unclean") report_fault(k, "frame", "start");
        else if (k == "frame.webview" && cd >= 0 && cd < 1000 && cd == (double)(int)cd) report_fault(k, "frame", std::to_string((int)cd));
        else if (k == "page.unknown_why" && pg == "pair" && (pc == "home" || pc == "new"))
            report_fault(k, "pair", pc);   // round P91 (E.20 (e)): the side alone, never the word (PR-I3)
        else { c->error(id, "bad_request", "err.bad_request"); return; }
        c->reply(id, J::obj());
        return;
    }
    if (op == "prefs.set") {
        J p = prefs_obj();
        for (auto& kv : a.o) {
            const string& k = kv.first; const J& v = kv.second;
            bool ok = (k == "language" && v.is_str() && (v.s == "en" || v.s == "ar")) ||
                      (k == "theme" && v.is_str() && (v.s == "system" || v.s == "light" || v.s == "dark")) ||
                      ((k == "autostart" || k == "reports") && v.is_bool()) ||
                      (k == "updates" && v.is_str() && (v.s == "auto" || v.s == "ask"));
            if (k != "language" && k != "theme" && k != "autostart" && k != "reports" && k != "updates") continue;   // 4.2: an unknown field is ignored
            if (!ok) { J d = J::obj(); d.set("field", k); c->error(id, "bad_request", "err.bad_request", d); return; }
            p.set(k, v);
        }
        p.erase("autostart_entry");
        if (const J* as = a.get("autostart")) {
            for (auto& e : start_entries())
                if (!start_set(e, as->b)) { LOG.line("SETTINGS", "the start at sign-in could not be changed"); c->error(id, "internal", "err.settings_not_saved"); return; }
        }
        J s = g_settings; s.set("prefs", p);
        if (!save_settings(s)) { LOG.line("SETTINGS", "not saved: the old file stays (F07)"); c->error(id, "internal", "err.settings_not_saved"); return; }
        g_settings = s;
        reports_sync();
        const bool was_ask = g_up_ask;
        up_sync();
        if (was_ask != g_up_ask.load() && g_first.flag("done")) card_kick();   // 97.5a: the card's set by the updates' new setting
        if (!g_rep_on) reports_clear();   // PR-I1: off empties the queue at once
        LOG.line("SETTINGS", "prefs saved");
        c->reply(id, prefs_obj());
        return;
    }
    if (op == "legal.get") {
        J r = J::obj(), docs = J::arr();
        for (auto& d : LEGAL) { J o = J::obj(); o.set("id", d.id); o.set("version", d.version); o.set("url", J()); docs.push(o); }
        r.set("docs", docs);
        const J* ag = g_settings.get("legal");
        r.set("agreed", ag ? *ag : J());
        c->reply(id, r);
        return;
    }
    if (op == "legal.agree") {
        const J* v = a.get("versions");
        bool ok = v && v->is_obj();
        if (ok) for (auto& d : LEGAL) if (v->str(d.id) != d.version) ok = false;
        if (!ok) {
            J cur = J::obj(); for (auto& d : LEGAL) cur.set(d.id, d.version);
            J d = J::obj(); d.set("current", cur);
            c->error(id, "bad_request", "err.legal_versions", d);
            return;
        }
        const J* rp = a.get("reports");
        if (rp && !rp->is_bool()) { J d = J::obj(); d.set("field", "reports"); c->error(id, "bad_request", "err.bad_request", d); return; }
        J ag = J::obj(); for (auto& d : LEGAL) ag.set(d.id, d.version); ag.set("at", iso_now());
        J s = g_settings; s.set("legal", ag);
        if (rp) { J pr = prefs_obj(); pr.erase("autostart_entry"); pr.set("reports", rp->b); s.set("prefs", pr); }   // problems-spec 4
        if (!save_settings(s)) { LOG.line("SETTINGS", "the agreement was not saved: the old file stays (F07)"); c->error(id, "internal", "err.settings_not_saved"); return; }
        g_settings = s;
        reports_sync();
        LOG.line("LEGAL", "agreed to terms, privacy and aup " + string(LEGAL[0].version) + (g_rep_on ? "; problem reports on" : "; problem reports off"));
        notify("first_run", first_obj());
        c->reply(id, J::obj());
        return;
    }
    if (op == "engine.quit") {
        c->reply(id, J::obj());
        g.unlock();
        request_stop("asked by a client");
        return;
    }
    if (op == "log.tail") {
        int n = (int)std::max(1.0, std::min(1000.0, a.num("lines", 200)));
        g.unlock();
        J r = J::obj(); r.set("lines", tail_lines(n));
        c->reply(id, r);
        return;
    }
    if (op == "offer.get") { J r = share_obj(); r.set("unavailable", unavailable(read_sensors())); c->reply(id, r); return; }
    if (op == "offer.set") {
        J cur = share_obj(), un = unavailable(read_sensors());
        for (auto& kv : a.o) {
            if (kv.first == "f39_shown") continue;
            string why;
            if (!check_share_key(kv.first, kv.second, why)) { J d = J::obj(); d.set("field", kv.first); c->error(id, "bad_request", "err.bad_request", d); return; }
            if (why == "unknown") continue;    // 4.2: an unknown field is ignored
            bool turning_on = kv.first != "use_card" && (kv.second.is_bool() ? kv.second.b : !kv.second.is_null());   // section 67: no refusal for the card switch
            if (turning_on && is_unavailable(un, kv.first)) { J d = J::obj(); d.set("field", kv.first); c->error(id, "not_available", "err.not_available", d); return; }
            if (kv.first == "disk_as_memory" && kv.second.is_bool() && kv.second.b && !cur.flag("disk_as_memory") && !a.flag("f39_shown")) {
                J d = J::obj(); d.set("field", "disk_as_memory"); c->error(id, "bad_request", "err.f39_first", d); return;
            }
            if (kv.first == "load_on_ask" && kv.second.is_bool()) cur.set(kv.first, kv.second.b ? 1.0 : 0.0);   // kept as 1 or 0 (the offer's form)
            else cur.set(kv.first, kv.second);
        }
        J s = g_settings; s.set("share", cur);
        if (!save_settings(s)) { LOG.line("SETTINGS", "sharing not saved: the old file stays (F07)"); c->error(id, "internal", "err.settings_not_saved"); return; }
        g_settings = s;
        LOG.line("SETTINGS", "sharing saved");
        share_look(true);
        J r = cur; r.set("unavailable", un);
        c->reply(id, r);
        return;
    }
    if (op == "offer.why") { share_look(true); c->reply(id, g_why); return; }
    if (op == "offer.preview") { J sh = share_obj(); g.unlock(); c->reply(id, offer_preview(a, sh)); return; }   // 7.6, section 48
    if (op == "share.pause") {
        J pz = J::obj(); pz.set("on", true);
        double until = 0;
        if (a.get("for_s")) { double f = a.num("for_s", -1); if (f <= 0 || f > 366 * 86400.0) { J d = J::obj(); d.set("field", "for_s"); c->error(id, "bad_request", "err.bad_request", d); return; } until = unix_now() + f; }
        else if (a.get("until")) { if (a.str("until") != "tomorrow") { J d = J::obj(); d.set("field", "until"); c->error(id, "bad_request", "err.bad_request", d); return; } until = next_local_midnight(); }
        pz.set("until_unix", until);
        J s = g_settings; s.set("pause", pz);
        bool saved = save_settings(s);
        g_settings = s;                        // P-I25: the pause holds at once, saved or not
        if (!saved) LOG.line("SETTINGS", "the pause not saved (F07); it holds until the engine stops");
        LOG.line("PAUSE", until > 0 ? "until " + iso_of(until) : "until resumed");
        share_look(true);
        c->reply(id, J::obj());
        return;
    }
    if (op == "share.resume") {
        J s = g_settings; s.erase("pause");
        if (!save_settings(s)) { LOG.line("SETTINGS", "the resume not saved (F07)"); c->error(id, "internal", "err.settings_not_saved"); return; }
        g_settings = s;
        LOG.line("PAUSE", "resumed");
        share_look(true);
        c->reply(id, J::obj());
        return;
    }
    if (op == "share.watch") {
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "share"; }
        c->reply(id, J::obj());
        J n = share_now_obj(read_sensors()); n.set("age_ms", 0);
        c->event(id.n, "share.now", n);
        return;
    }
    if (op == "diag.make" || op == "diag.save" || op == "diag.drop") {
        uint64_t now = mono_ms();
        for (auto it = g_diags.begin(); it != g_diags.end();) it = now - it->second.made > 600000 ? g_diags.erase(it) : std::next(it);
        if (op == "diag.make") {
            while (g_diags.size() >= 3) {
                auto old = std::min_element(g_diags.begin(), g_diags.end(), [](auto& x, auto& y) { return x.second.made < y.second.made; });
                g_diags.erase(old);
            }
            unsigned char rb[8]; random_bytes(rb, sizeof rb);
            string did = hex(rb, sizeof rb), text = make_diag();
            g_diags[did] = {text, now};
            LOG.line("DIAG", "made " + did + ", " + std::to_string(text.size()) + " bytes; shown, not saved");
            J r = J::obj(); r.set("id", did); r.set("text", text);
            c->reply(id, r);
            return;
        }
        auto it = g_diags.find(a.str("id"));
        if (it == g_diags.end()) { c->error(id, "not_found", "err.not_found"); return; }
        if (op == "diag.drop") { g_diags.erase(it); c->reply(id, J::obj()); return; }
        Path path = W(a.str("path"));
        if (path.size() < 3 || !dnos::is_full(path)) { J d = J::obj(); d.set("why", "not a full path"); c->error(id, "bad_request", "err.bad_request", d); return; }
        dnos::File h;                          // os.h (51, step 5b): never over another file
        if (!h.open_new(path)) {
            J d = J::obj(); d.set("why", dnos::exists(path) ? "exists" : "cannot write");
            c->error(id, "bad_request", "err.bad_request", d);
            return;
        }
        const string& tx = it->second.text;
        bool ok = h.write(tx.data(), tx.size()) && h.flush();
        h.close();
        if (!ok) { dnos::remove(path); c->error(id, "internal", "err.settings_not_saved"); return; }
        LOG.line("DIAG", "saved " + it->first + " where the user chose");
        c->reply(id, J::obj());
        return;
    }
    if (op.compare(0, 5, "conv.") == 0) { conv_op(c, id, op, a); return; }
    if (op.compare(0, 4, "ask.") == 0) { ask_op(c, id, op, a); return; }   // part 3
    if (op.compare(0, 8, "project.") == 0) { project_op(c, id, op, a); return; }   // section 65
    if (op == "id.get") { joined_refresh(); c->reply(id, id_obj()); return; }   // 94.4: read again, so an edited .owner is seen
    if (pair_op(c, id, op, a, g)) return;              // section 92 (P83)
    if (devs_op(c, id, op, a, g)) return;              // section 132 (P134)
    if (rc_op(c, id, op, a, g)) return;                // section 135 (P137)
    if (frs_op(c, id, op, a, g)) return;               // section 133 (P135)
    if (cr_op(c, id, op, a, g)) return;                // section 138 (P140); 138.11 (P144): the node
    if (op == "id.owner.new") {                        // section 30: the first owner, on this device (the home device)
        if (owner_exists()) { c->error(id, "bad_request", "err.owner_exists"); return; }
        unsigned char os[32];
        if (!random_bytes(os, 32)) { c->error(id, "internal", "err.internal"); return; }
        mtid::DevKey o; mtid::ed25519_keypair(os, o.sk, o.pk);
        dnos::make_dir(dnos::join(P.data, DN_T("keys")));
        bool wrote = write_protected_seed(keyp(DN_T("owner.key")), os);
        dnos::wipe(os, 32);
        if (!wrote) { dnos::wipe(o.sk, sizeof o.sk); LOG.line("IDENTITY", "the owner key could not be written"); c->error(id, "internal", "err.settings_not_saved"); return; }
        LOG.line("IDENTITY", "the owner key was made, in the system's protected form; this is its home device");
        joined_refresh();
        if (Child* n = node_child()) if (n->proc.running() && n->st != CS::STOPPING) {   // 94.1: its --owner-key comes at a start
            LOG.line("IDENTITY", n->name + " started again, so it runs with the owner key (section 94.1)");
            ask_stop(*n, true);
        }
        bool ok = new_recovery(o);
        dnos::wipe(o.sk, sizeof o.sk);
        ensure_history_key();                          // section 34: the history key is made with the owner
        save_state(false);
        notify("first_run", first_obj());
        if (!ok) { c->error(id, "internal", "err.settings_not_saved"); return; }
        c->reply(id, id_obj());
        return;
    }
    if (op == "id.recovery.renew") {                   // section 38: new words, held until they are confirmed
        if (!owner_exists()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return; }
        if (g_renew_held || g_rec_state == "unconfirmed") { c->error(id, "busy", "err.busy"); return; }
        const J* ws = a.get("words");
        bool lost = a.flag("lost", false);   // section 135: without the current words
        // section 135: one waits. P142: the owner who has his current words may still make new ones with them (the waiting
        // change is stopped first, at the check: recnew.inc's rc_give); without them a second change is refused
        if ((rc_change().is_obj() || !rc_kept().empty()) && !(ws && !lost && g_rec_state == "confirmed")) { J d = J::obj(); d.set("why", "change"); c->error(id, "busy", "err.busy", d); return; }
        if (lost && (ws || g_rec_state != "confirmed")) { J d = J::obj(); d.set("field", "lost"); c->error(id, "bad_request", "err.bad_request", d); return; }
        if (g_rec_state == "confirmed" && !lost) {
            if (!ws) { J d = J::obj(); d.set("field", "words"); c->error(id, "bad_request", "err.words_needed", d); return; }
            unsigned char given[32], rec[32];
            bool match = false;
            if (bip39_seed(*ws, given) && ownrec_recovery(rec)) {
                mtid::DevKey k; mtid::ed25519_keypair(given, k.sk, k.pk);
                match = memcmp(k.pk, rec, 32) == 0;
                dnos::wipe(k.sk, sizeof k.sk);
            }
            if (match) rc_hold_old(given);   // section 135: its signature on the change, at the check
            dnos::wipe(given, sizeof given);
            if (!match) { LOG.line("IDENTITY", "new words asked for with words that are not this identity's: nothing changed"); J r = J::obj(); r.set("ok", false); r.set("why", "words"); c->reply(id, r); return; }
        } else if (ws && !lost) { J d = J::obj(); d.set("field", "words"); c->error(id, "bad_request", "err.words_needed", d); return; }
        if (!random_bytes(g_renew_seed, 32)) { c->error(id, "internal", "err.internal"); return; }
        g_renew_held = true;
        LOG.line("IDENTITY", "new recovery words made, held in memory until they are confirmed (the current ones stay until then)");
        J r = J::obj(); r.set("ok", true);
        c->reply(id, r);
        return;
    }
    if (op == "id.recovery.cancel") {
        bool was = g_renew_held;
        renew_wipe();
        if (was) LOG.line("IDENTITY", "the new recovery words were dropped: nothing changed");
        c->reply(id, J::obj());
        return;
    }
    if (op == "id.recovery.show" && g_renew_held) {
        J w = J::arr(); for (auto& x : bip39_words(g_renew_seed)) w.push(x);
        J r = J::obj(); r.set("words", w); r.set("renewing", true);
        c->reply(id, r);                               // the screen only (P-I26, P-I37)
        return;
    }
    if (op == "id.recovery.check" && g_renew_held) {
        const J* at = a.get("at"); const J* ws = a.get("words");
        if (!at || !ws || !at->is_arr() || !ws->is_arr() || at->a.size() != 2 || ws->a.size() != 2 || !at->a[0].is_num() || !at->a[1].is_num() ||
            at->a[0].n == at->a[1].n || at->a[0].n < 1 || at->a[0].n > 24 || at->a[1].n < 1 || at->a[1].n > 24) { J d = J::obj(); d.set("field", "at"); c->error(id, "bad_request", "err.bad_request", d); return; }
        auto words = bip39_words(g_renew_seed);
        bool ok = true;
        for (int k = 0; k < 2; k++) {
            string given = ws->a[k].is_str() ? ws->a[k].s : "";
            for (auto& ch : given) ch = (char)tolower((unsigned char)ch);
            while (!given.empty() && given.back() == ' ') given.pop_back();
            while (!given.empty() && given.front() == ' ') given.erase(0, 1);
            if (given != words[(size_t)at->a[k].n - 1]) ok = false;
        }
        for (auto& x : words) dnos::wipe(&x[0], x.size());
        if (ok) {                                      // only now: the new OWNREC, this device's pairing again (ID-I2)
            mtid::DevKey o;
            if (!read_protected_key(keyp(DN_T("owner.key")), o)) { c->error(id, "internal", "err.internal"); return; }
            double left = 0;
            string how = rc_give(g, o, g_renew_seed, left);   // section 135: through the node, so every computer takes it
            dnos::wipe(o.sk, sizeof o.sk);
            if (how == "write") { c->error(id, "internal", "err.settings_not_saved"); return; }
            if (how == "change") { J d = J::obj(); d.set("why", "change"); c->error(id, "busy", "err.busy", d); return; }   // P142: the node holds a change (asked without the words): it is stopped first, or it runs out; the new words stay held
            if (how != "now" && how != "later") { J d = J::obj(); d.set("why", how); c->error(id, "not_available", "err.not_available", d); return; }   // node, refused, not_home, clock, replaced, removed (recnew.inc's rc_refusal); the new words stay held
            renew_wipe();
            if (how == "now") { g_rec_state = "confirmed"; save_state(false); LOG.line("IDENTITY", "the new recovery words were confirmed: the owner's record names their key now; the old words stopped"); }
            else LOG.line("IDENTITY", "the new recovery words were confirmed; they work after the wait, while every computer of the owner says so (section 135)");
            J r = J::obj(); r.set("ok", true); r.set("when", how); if (how == "later") r.set("left_s", left);
            c->reply(id, r);
            return;
        }
        J r = J::obj(); r.set("ok", ok);
        c->reply(id, r);
        return;
    }
    if (op == "id.recovery.show") {
        if (!owner_exists() || g_rec_state != "unconfirmed" || !g_rec_held) { c->error(id, "bad_request", "err.recovery_done"); return; }
        J w = J::arr(); for (auto& x : bip39_words(g_rec_seed)) w.push(x);
        J r = J::obj(); r.set("words", w);
        c->reply(id, r);                               // the words go to the screen only: never logged (P-I26, P-I37)
        return;
    }
    if (op == "id.recovery.check") {
        if (!g_rec_held || g_rec_state != "unconfirmed") { c->error(id, "bad_request", "err.recovery_done"); return; }
        const J* at = a.get("at"); const J* ws = a.get("words");
        if (!at || !ws || !at->is_arr() || !ws->is_arr() || at->a.size() != 2 || ws->a.size() != 2 || !at->a[0].is_num() || !at->a[1].is_num() ||
            at->a[0].n == at->a[1].n || at->a[0].n < 1 || at->a[0].n > 24 || at->a[1].n < 1 || at->a[1].n > 24) { J d = J::obj(); d.set("field", "at"); c->error(id, "bad_request", "err.bad_request", d); return; }
        auto words = bip39_words(g_rec_seed);
        bool ok = true;
        for (int k = 0; k < 2; k++) {
            string given = ws->a[k].is_str() ? ws->a[k].s : "";
            for (auto& ch : given) ch = (char)tolower((unsigned char)ch);
            while (!given.empty() && given.back() == ' ') given.pop_back();
            while (!given.empty() && given.front() == ' ') given.erase(0, 1);
            if (given != words[(size_t)at->a[k].n - 1]) ok = false;
        }
        for (auto& x : words) dnos::wipe(&x[0], x.size());
        if (ok) { rec_wipe(); g_rec_state = "confirmed"; LOG.line("IDENTITY", "the recovery words were confirmed; the seed is forgotten"); save_state(false); notify("first_run", first_obj()); }
        J r = J::obj(); r.set("ok", ok);
        c->reply(id, r);
        return;
    }
    if (op == "id.recovery.skip") {
        if (!g_rec_held || g_rec_state != "unconfirmed") { c->error(id, "bad_request", "err.recovery_done"); return; }
        if (a.num("warned", 0) < 2) { J d = J::obj(); d.set("field", "warned"); c->error(id, "bad_request", "err.f24_twice", d); return; }
        rec_wipe(); g_rec_state = "skipped";
        LOG.line("IDENTITY", "the recovery words were skipped after both warnings; no recovery later");
        save_state(false); notify("first_run", first_obj());
        c->reply(id, J::obj());
        return;
    }
    if (op == "first.measure") {                       // section 29: the card, the memory, the disk; the line waits
        if (g_first.flag("done")) { c->error(id, "bad_request", "err.first_done"); return; }
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "first"; }
        c->reply(id, J::obj());
        J ms = J::obj();
        auto one = [&](const char* name, const J& result) {
            ms.set(name, result);
            J d = J::obj(); d.set("measure", name); d.set("state", "done"); d.set("result", result);
            c->event(id.n, "first.progress", d);
        };
        one("card", measure_cards());
        one("memory", measure_memory());
        one("disk", measure_disk());
        J d = J::obj(); d.set("measure", "line"); d.set("state", "waits"); d.set("result", J());
        ms.set("line", J());
        c->event(id.n, "first.progress", d);
        g_first.set("measures", ms);
        LOG.line("FIRST", "measured: " + std::to_string(ms.get("card")->a.size()) + " cards, the memory, the disk; the line waits");
        save_state(false);
        notify("first_run", first_obj());
        return;
    }
    if (op == "first.finish") {
        if (!g_first.get("measures")) { J d = J::obj(); d.set("for", "first.measure"); c->error(id, "not_ready", "err.not_ready", d); return; }
        g_first.set("done", true); g_first.set("done_at", iso_now());
        reports_sync();
        up_sync(); g_up_kick = true; g_up_cv.notify_all();   // the first check soon after the first run
        card_kick();   // 97.5a: the card's set, waiting for the first run (42.4), looked at again
        LOG.line("FIRST", "done; owed to later releases: identity, plan, fetch, test");
        save_state(false);
        notify("first_run", first_obj());
        c->reply(id, J::obj());
        return;
    }
    if (op == "test.noise") {                          // a test switch (section 24): n events for CC6
        int n = (int)std::max(0.0, std::min(100000.0, a.num("n", 0)));
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "noise"; }
        c->reply(id, J::obj());
        g.unlock();
        for (int i = 0; i < n; i++) { J d = J::obj(); d.set("i", i); c->event(id.n, "test.noise", d); }
        return;
    }
}

// ---------------------------------------------------------------- the pipe (4.1)

static dnos::Listener g_listener;            // the channel's name, this user alone (os.h, 51 step 4)

static void client_writer(std::shared_ptr<Client> c) {
    while (true) {
        string s; bool secret = false;
        {
            std::unique_lock<std::mutex> g(c->mu);
            c->cv.wait(g, [&] { return c->closing || !c->q.empty() || (c->lost && c->events_queued == 0); });
            if (c->closing) break;
            if (c->q.empty() && c->lost) {             // 4.2: the queue drained; say how many events were lost
                J m = J::obj(); m.set("v", MAJOR); m.set("ev", "lost"); m.set("sub", J()); m.set("seq", 0);
                J d = J::obj(); d.set("count", (double)c->lost); m.set("d", d);
                c->lost = 0;
                s = dn::dump(m) + "\n";
            } else {
                s = std::move(c->q.front()); c->q.pop_front();
                if (!c->qs.empty()) { secret = c->qs.front() != 0; c->qs.pop_front(); }
                if (s.find("\"ev\":") != string::npos && c->events_queued) c->events_queued--;
            }
            c->writing = true;
        }
        bool ok = c->conn->write(s.data(), s.size());
        if (secret && !s.empty()) dnos::wipe(&s[0], s.size());   // 143.9
        { std::lock_guard<std::mutex> g(c->mu); c->writing = false; c->cv.notify_all(); }
        if (!ok) { c->close(); break; }
    }
}

static void client_reader(std::shared_ptr<Client> c) {
    std::thread wr(client_writer, c);
    std::vector<char> buf(1 << 16);
    string acc;
    while (true) {
        size_t n = 0;
        if (!c->conn->read(buf.data(), buf.size(), n) || n == 0) break;
        acc.append(buf.data(), n);
        size_t s = 0, k;
        while ((k = acc.find('\n', s)) != string::npos) {
            const size_t from = s;
            string line = acc.substr(s, k - s);
            s = k + 1;
            if (!line.empty() && line.back() == '\r') line.pop_back();
            if (line.size() > MAX_LINE) { c->error(J(), "too_large", "err.too_large"); goto out; }
            if (!line.empty()) handle(c, line);
            if (c->secret_line) {                      // 143.9: the line held an invite's text or a code: its three copies here are wiped
                c->secret_line = false;
                if (!line.empty()) dnos::wipe(&line[0], line.size());
                dnos::wipe(&acc[from], k - from);
                dnos::wipe(buf.data(), buf.size());
            }
            if (c->closing || c->ending) goto out;
        }
        acc.erase(0, s);
        if (acc.size() > MAX_LINE) {                   // CC7: a line past 4 MiB: said, then the connection ends
            J d = J::obj(); d.set("max", (double)MAX_LINE);
            c->error(J(), "too_large", "err.too_large", d);
            LOG.line("CHANNEL", "client " + std::to_string(c->num) + ": a line over 4 MiB; closed");
            break;
        }
        if (c->closing || c->ending) break;
    }
out:
    // what is queued is written before the end (a refusal's reply, a too_large), for at most 2 s
    { std::unique_lock<std::mutex> g(c->mu); c->cv.wait_for(g, std::chrono::milliseconds(2000), [&] { return c->closing || (c->q.empty() && !c->writing); }); }
    c->close();
    wr.join();
    c->conn->close();   // the last bytes flushed, then let go
    {
        std::lock_guard<std::mutex> g(g_mu);
        g_clients.erase(std::remove(g_clients.begin(), g_clients.end(), c), g_clients.end());
    }
    LOG.line("CHANNEL", "client " + std::to_string(c->num) + ": gone");
}

static void acceptor() {
    int num = 0;
    while (!g_stop) {
        std::unique_ptr<dnos::Conn> conn = g_listener.accept(g_stop);   // os.h (51, step 4); nullptr once stopping
        if (!conn) break;
        size_t count;
        { std::lock_guard<std::mutex> g(g_mu); count = g_clients.size(); }
        if ((int)count >= MAX_CLIENTS) {               // 4.2: at most 8 clients
            conn->close();
            LOG.line("CHANNEL", "a ninth client refused");
            continue;
        }
        auto c = std::make_shared<Client>();
        c->conn = std::move(conn); c->num = ++num;
        { std::lock_guard<std::mutex> g(g_mu); g_clients.push_back(c); }
        LOG.line("CHANNEL", "client " + std::to_string(c->num) + ": connected");
        std::thread(client_reader, c).detach();
    }
}

// ---------------------------------------------------------------- stopping: quit, the console, the system's end

static void request_stop(const string& why) {
    bool was = g_stop.exchange(true);
    if (!was) {   // every worker sees the stop now (a wake missed costs it a second at most)
        LOG.line("QUIT", why); g_cv.notify_all();
        g_md_cv.notify_all(); g_up_cv.notify_all(); g_rep_cv.notify_all();
    }
}
// the system's end of the session (os.h, 51 step 5b): the stop asked on its thread, which then waits for it to be done
static void end_stop(const char* why) { request_stop(why); }
static void end_wait(unsigned ms) {
    std::unique_lock<std::mutex> g(g_stopped_mu);
    g_stopped_cv.wait_for(g, std::chrono::milliseconds(ms), [] { return g_stopped; });
}

// ---------------------------------------------------------------- the self-test

static int g_st_bad = 0;
static void st_check(bool ok, const char* what) { printf("%s %s\n", ok ? "ok  " : "FAIL", what); if (!ok) g_st_bad++; }
// ---- section 147 (P146): the serve door's keeping. Whether it should be open is decided under the engine's lock
// (serve_look); it is opened and closed outside it (serve_act: closing waits for the answers under way, a second)
static dnserve::Server g_serve;
static std::atomic<bool> g_serve_want{false};
static std::atomic<uint64_t> g_serve_kbit{0};
static uint64_t g_serve_retry = 0;
static bool g_serve_said = false;
// 147.2's rule, pure: the agreement, sharing on, the role block, no stop, no metered line
static bool serve_wanted(bool agreed, bool on, const string& roles, bool stop_now, bool metered) {
    return agreed && on && !stop_now && !metered && ("," + roles + ",").find(",block,") != string::npos;
}
// ---- section 156 (P148): the store's door told to this computer's own node (link-spec 15a's `store-port N|-`, mt-node
// v9.8x). The node's place is copied under the engine's lock (serve_look); every talk with it is outside the lock
struct StoreNode { bool up = false; string host, tok; int port = 0; unsigned long run = 0; std::vector<int> avoid; };
static std::mutex g_store_mu;
static StoreNode g_store_node;                 // under g_store_mu
static std::future<string> g_store_ask;        // a `store-port N` on its way (serve_act's thread alone, as all below)
static int g_store_asked = 0;                  // the port that ask carries
static unsigned long g_store_asked_run = 0;    // ... and the node's run it was sent to
static int g_store_told = 0;                   // the port the node admitted by its last `ok N`, 0 none
static uint64_t g_store_told_at = 0, g_store_next = 0;
static unsigned long g_store_run = 0;          // the node's run g_store_told is of
static unsigned long g_store_old_run = 0;      // a node's run that does not know the line: not asked again (156.2)
static bool g_store_adm_said = false, g_store_err_said = false;
static int g_store_refused = 0;                // ports the node refused since the last admitted one
static std::vector<int> g_store_bad;           // ... and which: not drawn again in this run
// 156.2, pure: the node's answer to `store-port`. 0: admitted (`ok N`); 1: closed (`ok -`); 2: a node that does not know
// the line (`?`, or any line that is neither ok nor err); 3: this port is another's (a member's door, the node's control
// or status port): another port is wanted; 4: another refusal; 5: no answer
static int store_answer(string got) {
    size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e);
    while (!got.empty() && got.back() == ' ') got.pop_back();
    if (got.empty()) return 5;
    if (got == "ok -") return 1;
    if (got == "ok" || got.rfind("ok ", 0) == 0) return 0;
    if (got.rfind("err", 0) != 0) return 2;
    if (got.rfind("err port ", 0) == 0 && (got.find("one of the open ports") != string::npos || got.find("own control port") != string::npos || got.find("own status port") != string::npos)) return 3;
    return 4;
}
// 156.1, pure: whether `store-port <door>` is sent now. door: the open door's port, 0 closed. told: the port the node
// admitted, told_at when; next: no line before it (a lost answer's 5 s, a refusal's minute); again_ms: the repeat (60 s)
static bool store_tell_now(bool node_up, bool node_old, int door, int told, uint64_t now, uint64_t told_at, uint64_t next, uint64_t again_ms) {
    if (!node_up || node_old || door <= 0 || now < next) return false;
    return told != door || now - told_at >= again_ms;
}
static void serve_look() {   // g_mu held
    J sh = share_obj();
    g_serve_want = !g_stop.load() && serve_wanted(legal_agreed(), sh.flag("on", true), sh.str("roles", "block,relay,verifier"), g_offer_stop_now, sh.flag("metered"));
    double up = sh.num("up_kbit", 0);
    g_serve_kbit = up > 0 && up < 1e9 ? (uint64_t)up : 0;
    // section 156: where this computer's node is, and the ports the store's door must not take (a member's kept door, the node's control port)
    StoreNode sn;
    if (Child* n = node_child()) if (n->st == CS::UP && n->proc.running() && n->check_port > 0 && !n->ctl_token.empty()) { sn.up = true; sn.host = n->check_host; sn.tok = n->ctl_token; sn.port = n->check_port; sn.run = n->proc.pid(); }
    for (auto& kv : g_member_ports) sn.avoid.push_back(kv.second);
    if (g_node_ctl) sn.avoid.push_back(g_node_ctl);
    std::lock_guard<std::mutex> g2(g_store_mu);
    g_store_node = std::move(sn);
}
static void serve_act() {    // outside g_mu
    g_serve.limit(g_serve_kbit.load());
    const bool want = g_serve_want.load();
    StoreNode sn;
    { std::lock_guard<std::mutex> g2(g_store_mu); sn = g_store_node; }
    if (!sn.up || sn.run != g_store_run) { g_store_run = sn.up ? sn.run : 0; g_store_told = 0; g_store_next = 0; g_store_err_said = false; }   // 156.1: a node that started again knows no door
    // the answer of a line sent (156.2)
    if (g_store_ask.valid() && g_store_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        const int a = store_answer(g_store_ask.get());
        const bool same = sn.up && sn.run == g_store_asked_run && g_serve.open() && g_serve.port() == g_store_asked;
        if (!same) { /* the node or the door changed meanwhile: the next line says what is true now */ }
        else if (a == 0) {
            g_store_told = g_store_asked; g_store_told_at = mono_ms(); g_store_refused = 0; g_store_err_said = false;
            if (!g_store_adm_said) { g_store_adm_said = true; LOG.line("SERVE", "this computer's node admitted the store's door (section 156)"); }
        } else if (a == 2) {
            g_store_old_run = sn.run;
            LOG.line("SERVE", "this computer's node does not know the store's door (an older node): not admitted, the door serves this computer alone (156.2)");
        } else if (a == 3) {
            g_store_bad.push_back(g_store_asked);
            if (++g_store_refused < 3) {   // another port: the door closed and opened again below
                g_serve.stop(); g_store_port = 0; g_store_told = 0;
                LOG.line("SERVE", "the node keeps that port for something else: the store's door moves to another port (156.2)");
            } else {
                g_store_refused = 0; g_store_next = mono_ms() + scaled(60);
                LOG.line("SERVE", "the node refused three ports for the store's door: not admitted; asked again in a minute (156.2)");
            }
        } else if (a == 4) {
            g_store_next = mono_ms() + scaled(60);
            if (!g_store_err_said) { g_store_err_said = true; LOG.line("SERVE", "the node refused the store's door: not admitted; asked again each minute (156.2)"); }
        } else g_store_next = mono_ms() + scaled(5);   // no answer
    }
    if (want && !g_serve.open()) {
        if (mono_ms() < g_serve_retry) return;
        bool ok = false;
        for (int i = 0; i < 8 && !ok; i++) {   // 156.2: never a port kept for a member's door, the node's control port, or one the node refused
            if (!g_serve.start(dnos::join(P.data, DN_T("store")), 0)) break;
            const int p = g_serve.port();
            ok = std::find(sn.avoid.begin(), sn.avoid.end(), p) == sn.avoid.end() && std::find(g_store_bad.begin(), g_store_bad.end(), p) == g_store_bad.end();
            if (!ok) g_serve.stop();
        }
        if (ok) { g_store_port = g_serve.port(); g_store_adm_said = false; g_store_told = 0; g_serve_said = false; LOG.line("SERVE", "the store's door is open on this computer alone (section 147)" + (g_test ? " (test: port " + std::to_string(g_serve.port()) + ")" : string())); }   // SV-I5, SV-I7: no hash; the port in a test's log alone
        else {
            g_serve_retry = mono_ms() + scaled(60);
            if (!g_serve_said) LOG.line("SERVE", "the store's door could not be opened; tried again each minute");
            g_serve_said = true;
        }
    } else if (!want && g_serve.open()) {
        // SV-I6: the node is told `-` before the door closes, after any line still on its way (so `-` is the last word)
        if (g_store_ask.valid()) { g_store_ask.wait(); g_store_ask.get(); }
        if (sn.up && sn.run != g_store_old_run) { string got; dnos::tcp_talk(sn.host, sn.port, "auth " + sn.tok + "\nstore-port -\n", got, 1000); }
        g_store_told = 0;
        g_serve.stop(); g_store_port = 0;
        LOG.line("SERVE", "the store's door is closed (sharing off, no block role, a stop, or a metered line: 147.2)");
    }
    // 156.1: the door said to the node: at its opening, every 60 s after, and at once to a node that started again
    if (g_serve.open() && !g_store_ask.valid() && store_tell_now(sn.up, sn.up && sn.run == g_store_old_run, g_serve.port(), g_store_told, mono_ms(), g_store_told_at, g_store_next, scaled(60))) {
        g_store_asked = g_serve.port(); g_store_asked_run = sn.run;
        const string host = sn.host, tok = sn.tok, line = "store-port " + std::to_string(g_store_asked);
        const int port = sn.port;
        g_store_ask = std::async(std::launch::async, [host, port, tok, line] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\n" + line + "\n", got, 2000); return got; });
    }
}
// ---- section 160 (P149; open item C.13): the network's state of a model, as this computer's own node measures it. The
// node's file D/models.status (directory-spec 12.4) is read here and never written; it is believed only while the node is
// up and the file is fresh (MS-I1). A model the node has no line for has no state
struct NetState { string state; double since = 0, last = 0; };
static std::mutex g_net_mu;
static std::map<string, NetState> g_netst;      // by the model's hash, 32 lower-case hex (under g_net_mu)
static string g_net_stamp;                    // the file's time and size at the last read (net_look's thread alone, as the two below)
static uint64_t g_net_next = 0;
static bool g_net_any = false;
static const char* net_word(const string& s) {   // the node's five words to the ops' (160.2); nullptr: none of them
    return s == "AVAILABLE" ? "available" : s == "SLOW" ? "slow" : s == "AT_RISK" ? "at_risk" : s == "NOT_AVAILABLE" ? "not_available" : s == "UNKNOWN" ? "unknown" : nullptr;
}
// 160.1, pure: the file's lines. A line that does not read is skipped alone; two lines of one model: the later; 64 lines at most
static std::map<string, NetState> net_parse(const string& text) {
    std::map<string, NetState> out;
    size_t at = 0; int lines = 0;
    while (at < text.size() && lines < 64) {
        size_t e = text.find('\n', at); if (e == string::npos) e = text.size();
        string ln = text.substr(at, e - at); at = e + 1;
        while (!ln.empty() && (ln.back() == '\r' || ln.back() == ' ')) ln.pop_back();
        if (ln.empty()) continue;
        lines++;
        J j;
        if (!dn::parse(ln, j) || !j.is_obj()) continue;
        const string m = j.str("model"); const char* w = net_word(j.str("state"));
        bool hexok = m.size() == 32;
        for (char c : m) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) hexok = false;
        if (!hexok || !w) continue;
        NetState s; s.state = w; s.since = j.num("since", 0); s.last = j.num("last_available", 0);
        out[m] = s;
    }
    return out;
}
// 160.1, pure: the file is believed when it was written within 150 s of this computer's clock, either way (the node writes it every 60 s)
static bool net_fresh(double file_time, double now) { return file_time > 0 && std::fabs(now - file_time) <= 150.0; }
// 160.2, pure (MS-I3): only a question whose answer needs computers beyond this one is refused, and only for "not available"
static bool net_refuses(bool needs_network, const string& state) { return needs_network && state == "not_available"; }
static string net_hash_of(const string& model_id) {
    string h = model_id.substr(0, 32); for (auto& c : h) c = (char)tolower((unsigned char)c);
    return h;
}
static string net_state_of(const string& model_id, double& last) {   // "" while the node has no fresh line for it
    std::lock_guard<std::mutex> g(g_net_mu);
    auto it = g_netst.find(net_hash_of(model_id));
    if (it == g_netst.end()) { last = 0; return ""; }
    last = it->second.last; return it->second.state;
}
static void net_look() {   // the main loop's, outside g_mu; every 2 s
    const uint64_t nowm = mono_ms();
    if (nowm < g_net_next) return;
    g_net_next = nowm + 2000;
    bool up;
    { std::lock_guard<std::mutex> g2(g_store_mu); up = g_store_node.up; }
    std::map<string, NetState> got; bool known = false;
    if (up) {
        const Path d = dnos::join(P.data, DN_T("D"));
        for (auto& e : dnos::list_dir(d)) {
            if (e.dir || e.name != Path(DN_T("models.status"))) continue;
            if (!net_fresh(e.mtime, unix_now()) || e.size > 262144) break;   // an old file (a node that hangs): no state, never a wrong one
            const string stamp = std::to_string(e.mtime) + ":" + std::to_string(e.size);
            if (g_net_any && stamp == g_net_stamp) return;                   // not written since: what is held stands
            string t;
            if (!read_file(dnos::join(d, DN_T("models.status")), t, 262144)) break;
            got = net_parse(t); g_net_stamp = stamp; known = true;
            break;
        }
    }
    if (!known) g_net_stamp.clear();
    g_net_any = known;
    std::vector<std::pair<string, NetState>> changed;   // the hash, and its state now ("" in state: none any more)
    {
        std::lock_guard<std::mutex> g(g_net_mu);
        for (auto& kv : g_netst) { auto it = got.find(kv.first); if (it == got.end()) changed.push_back({kv.first, NetState()}); }
        for (auto& kv : got) { auto it = g_netst.find(kv.first); if (it == g_netst.end() || it->second.state != kv.second.state || it->second.last != kv.second.last) changed.push_back(kv); }
        g_netst = got;
    }
    if (changed.empty()) return;
    std::vector<std::pair<string, NetState>> tell;      // by the model's id, for the pages
    {
        std::lock_guard<std::mutex> g(g_md_mu);
        for (auto& kv : g_md_cat) for (auto& ch : changed) if (net_hash_of(kv.first) == ch.first) tell.push_back({kv.first, ch.second});
    }
    for (auto& ch : changed) LOG.line("MODEL", string("a model's state on the network: ") + (ch.second.state.empty() ? "not known any more" : ch.second.state) + " (section 160)");   // never a name or a hash
    std::vector<std::shared_ptr<Client>> cs;
    { std::lock_guard<std::mutex> g(g_mu); cs = g_clients; }
    for (auto& x : tell) {
        J d = J::obj(); d.set("model", x.first); d.set("net", x.second.state.empty() ? J() : J(x.second.state)); d.set("net_last", x.second.last > 0 ? J(x.second.last) : J());
        for (auto& c : cs) {
            std::vector<double> subs;
            { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "model") subs.push_back(s.first); }
            for (double s : subs) c->event(s, "model.net", d);
        }
    }
}
static const char* net_selftest_fail() {
    const string hx = "00112233445566778899aabbccddeeff", hy = "ffeeddccbbaa99887766554433221100";
    string t = "{\"model\":\"" + hx + "\",\"state\":\"AVAILABLE\",\"since\":10,\"last_available\":10,\"blocks\":[[0,9,3,2,2,2,1]],\"states\":[\"AVAILABLE\"]}\n"
               "not json\r\n"
               "{\"model\":\"" + hy + "\",\"state\":\"NOT_AVAILABLE\",\"since\":50,\"last_available\":40}\r\n"
               "{\"model\":\"XX112233445566778899aabbccddeeff\",\"state\":\"SLOW\"}\n"
               "{\"model\":\"" + hx + "\",\"state\":\"GONE\"}\n"
               "\n"
               "{\"model\":\"" + hx + "\",\"state\":\"AT_RISK\",\"since\":60,\"last_available\":0}\n";
    auto m = net_parse(t);
    if (m.size() != 2 || m[hx].state != "at_risk" || m[hx].last != 0 || m[hy].state != "not_available" || m[hy].last != 40 || m[hy].since != 50) return "the lines' reading (a bad line skipped alone, the later of two)";
    if (string(net_word("SLOW")) != "slow" || string(net_word("UNKNOWN")) != "unknown" || net_word("slow") || net_word("")) return "the five words";
    string many; for (int i = 0; i < 70; i++) { char b[40]; snprintf(b, sizeof b, "%032x", i + 1); many += string("{\"model\":\"") + b + "\",\"state\":\"SLOW\"}\n"; }
    if (net_parse(many).size() != 64 || !net_parse("").empty()) return "64 lines at most";
    if (!net_fresh(1000, 1100) || !net_fresh(1000, 1150) || net_fresh(1000, 1151) || net_fresh(1200, 1000) || !net_fresh(1100, 1000) || net_fresh(0, 10)) return "the file's age";
    if (!net_refuses(true, "not_available") || net_refuses(false, "not_available") || net_refuses(true, "at_risk") || net_refuses(true, "unknown") || net_refuses(true, "") || net_refuses(true, "slow")) return "the refusal's rule";
    if (net_hash_of("00112233445566778899AABBCCDDEEFF0123") != hx) return "a model's hash from its id";
    return nullptr;
}

// ---- section 161 (P149; open item E.3b, 147.5's part 3): a holder found by a dial. After every source the manifest names
// was left, the cards of the node's own view (directory-spec 10.3's folder) that name this model, cover the file's layers
// and carry a store door (link-spec 15b's field 21) are dialed through this computer's own node, `dial FILE store`; each
// answer `ok 127.a.b.c:PORT` is one `peer` source, used only within the owner's yes (SH-I3)
// 161.3, pure: the node's answer. 0: a mapped address (host and port set); 1: the card names no store door; 2: a node that
// does not know `store`; 3: another refusal, or an address that is not this computer's loopback; 4: no answer;
// 5 (167.2, P151): the node refused a quoted word's form (`err dial: ...`, link-spec 15c). To a QUOTED line 2 is also a
// node before v9.8zc, which has no quoted form. 172 (P151): the address is the first word after `ok `; a later word of a
// later node is passed over (the reader took the whole tail before)
static int dial_answer(string got, string& host, int& port) {
    size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e);
    while (!got.empty() && got.back() == ' ') got.pop_back();
    if (got.empty()) return 4;
    if (got.rfind("ok ", 0) == 0) {
        string a = got.substr(3);
        { const size_t sp = a.find(' '); if (sp != string::npos) a.resize(sp); }
        const size_t c = a.rfind(':');
        if (c == string::npos) return 3;
        const string h = a.substr(0, c), p = a.substr(c + 1);
        if (!dnfetch::loopback4(h) || p.empty() || p.size() > 5 || p[0] == '0') return 3;
        int v = 0;
        for (char ch : p) { if (ch < '0' || ch > '9') return 3; v = v * 10 + (ch - '0'); }
        if (v < 1 || v > 65535) return 3;
        host = h; port = v; return 0;
    }
    if (got.find("names no store door") != string::npos) return 1;
    if (got.rfind("err dial: ", 0) == 0) return 5;
    if (got.rfind("err a port 1-65535", 0) == 0 || got.rfind("err", 0) != 0) return 2;
    return 3;
}
// ---- section 167 (P151; link-spec 15c, mt-node v9.8zc): the dial's line for a card's path. A path with no space and no
// quote: the line engine 0.1.106 sent (QD-I1). With one: a quoted word, each backslash and each quote of the path behind
// a backslash (QD-I2). "": the path holds a line end and cannot be named. `quoted` says which form was made
static string dial_line(const string& path, bool* quoted = nullptr) {
    if (quoted) *quoted = false;
    if (path.empty() || path.find_first_of("\r\n") != string::npos) return string();
    if (path.find(' ') == string::npos && path.find('"') == string::npos) return "dial " + path + " store";
    if (quoted) *quoted = true;
    string q = "dial \"";
    for (char c : path) { if (c == '\\' || c == '"') q += '\\'; q += c; }
    return q + "\" store";
}
// ---- section 168 (P151; directory-spec 10.17.1, mt-node v9.8zc): `dir holders MODELHEX`, the node's own view of the
// holders of a model's parts. A row taken: the holder's key (64 hex), its card's bare name inside the cards folder, and
// whether the row's own block covers the file's layers (else a part it says it keeps on disk does)
struct HolderRow { string key, card; bool by_block = false; };
static bool holder_card_name(const string& n) {   // HR-I2: a bare name, so that it names a file inside the cards folder and nothing else
    if (n.size() < 6 || n.size() > 160 || n[0] == '.' || n.compare(n.size() - 5, 5, ".card") != 0) return false;
    for (char c : n) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '.' || c == '-' || c == '_')) return false;
    return n.find("..") == string::npos;
}
// one `FIRST-LAST` of a row covers lo..hi (any: every range of the form does)
static bool holder_range(const string& r, int lo, int hi, bool any) {
    const size_t d = r.find('-');
    if (d == string::npos || d == 0 || d + 1 >= r.size() || d > 5 || r.size() - d - 1 > 5) return false;
    int a = 0, b = 0;
    for (size_t i = 0; i < d; i++) { if (r[i] < '0' || r[i] > '9') return false; a = a * 10 + (r[i] - '0'); }
    for (size_t i = d + 1; i < r.size(); i++) { if (r[i] < '0' || r[i] > '9') return false; b = b * 10 + (r[i] - '0'); }
    if (a > b || b > 65535) return false;
    return any || (a <= lo && hi <= b);
}
// 168.2, 168.4, pure. 1: read (the rows taken, in the node's order); 0: this node has no such line (not asked again in
// its run: HR-I4); -1: not known for this file (no answer, a cut one, a count that differs, a line of another form)
static int holders_read(const string& got, int lo, int hi, bool any, std::vector<HolderRow>& out) {
    out.clear();
    size_t i = 0; long long rows = 0, said = -1; bool ended = false, first = true;
    while (i < got.size() && !ended) {
        size_t e = got.find('\n', i); if (e == string::npos) e = got.size();
        string l = got.substr(i, e - i); i = e + 1;
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.empty()) continue;
        if (first && l.rfind("bad: the model hash", 0) == 0) return -1;   // this engine's own word was refused: nothing is concluded of the node
        if (first && (l.rfind("bad:", 0) == 0 || l.rfind("err", 0) == 0 || l == "?")) return 0;
        first = false;
        if (l == "ok" || l.rfind("ok ", 0) == 0) {
            ended = true;
            if (l.size() > 3) { said = 0; size_t k = 3; for (; k < l.size() && l[k] >= '0' && l[k] <= '9' && k < 12; k++) said = said * 10 + (l[k] - '0'); if (k == 3 || (k < l.size() && l[k] != ' ')) said = -1; }
            continue;
        }
        if (l.rfind("HOLDER ", 0) != 0) { out.clear(); return -1; }
        rows++;
        std::map<string, string> kv = crn_kv(l, 7);
        HolderRow r; r.key = kv["key"]; r.card = kv["card"];
        long long door = 0; { const string& d = kv["door"]; if (d.empty() || d.size() > 5) door = 0; else for (char c : d) { if (c < '0' || c > '9') { door = 0; break; } door = door * 10 + (c - '0'); } }
        if (!dnfetch::hex64(r.key) || door < 1 || door > 65535 || !holder_card_name(r.card)) continue;   // that row alone
        r.by_block = holder_range(kv["block"], lo, hi, any);
        bool disk = false;
        { const string& dk = kv["disk"]; size_t p = 0; while (p < dk.size()) { size_t c = dk.find(',', p); if (c == string::npos) c = dk.size(); if (holder_range(dk.substr(p, c - p), lo, hi, any)) disk = true; p = c + 1; } }
        if (!r.by_block && !disk) continue;
        if (out.size() < 64) out.push_back(r);
    }
    if (!ended || said < 0 || said != rows) { out.clear(); return -1; }
    return 1;
}
// ---- section 169 (P151; directory-spec 3b.13c, mt-node v9.8zb): a chunk that came from a dialed holder and passed its
// hash is told to this computer's own node, which signs the count of that holder's work. Off the download's path
// (SD-I2): the download's thread puts the words in a queue; one worker sends them
// 169.1, pure: the line, "" when a word is not of the node's form (SD-I1)
static string seeded_line(const string& dev, const string& model, int unit, uint64_t bytes) {
    if (!dnfetch::hex64(dev) || model.size() != 32 || unit < 0 || unit > 65535 || bytes == 0 || bytes > (1ull << 40)) return string();
    for (char c : model) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return string();
    return "dir pay seeded " + dev + " " + model + " " + std::to_string(unit) + " " + std::to_string((unsigned long long)bytes);
}
// 169.4, pure. 0: told; 1: this node signs none (not on, a node with no such line): nothing more in its run (SD-I3);
// 2: that piece is left; 3: no answer
static int seeded_answer(string got) {
    size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e);
    while (!got.empty() && got.back() == ' ') got.pop_back();
    if (got.empty()) return 3;
    if (got == "ok" || got.rfind("ok ", 0) == 0) return 0;
    if (got.rfind("err pay seeded: not on", 0) == 0 || got.rfind("err dir pay", 0) == 0 || got.rfind("err pay: not on", 0) == 0 || got.rfind("err pay: not in this build", 0) == 0 || got.rfind("bad:", 0) == 0 || got == "?") return 1;
    return 2;
}
// the node's fixed words of a refusal, for the log (SD-I4: they hold no key and no figure); another line: no word
static const char* seeded_why(string got) {
    size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e);
    while (!got.empty() && got.back() == ' ') got.pop_back();
    static const char* const WORDS[] = {"no session", "more than came", "the seeder keeps none", "full", "own", "DEVICE MODEL UNIT BYTES"};
    for (const char* w : WORDS) if (got == string("err pay seeded: ") + w) return w;
    if (got == "err pay: this computer has no owner") return "this computer has no owner";
    return nullptr;
}
struct SeedTell { string line, host, tok; int port = 0; unsigned long run = 0; };
static std::mutex g_seed_mu;
static std::deque<SeedTell> g_seed_q;         // under g_seed_mu, 64 at most
static bool g_seed_busy = false;              // the worker runs
static unsigned long g_seed_off_run = 0;      // a node's run that signs none (SD-I3)
static uint64_t g_seed_told = 0, g_seed_left = 0, g_seed_dropped = 0;
static std::set<string> g_seed_said;          // the refusals already said in the log, by their words
static bool g_seed_ok_said = false, g_seed_part_said = false;
static void seed_work() {
    for (;;) {
        SeedTell t;
        {
            std::lock_guard<std::mutex> g(g_seed_mu);
            if (g_seed_q.empty() || g_stop.load()) { g_seed_q.clear(); g_seed_busy = false; return; }
            t = g_seed_q.front(); g_seed_q.pop_front();
            if (t.run == g_seed_off_run) continue;
        }
        string got;
        dnos::tcp_talk(t.host, t.port, "auth " + t.tok + "\n" + t.line + "\n", got, 2000);
        const int a = seeded_answer(got);
        std::lock_guard<std::mutex> g(g_seed_mu);
        if (a == 0) { g_seed_told++; if (!g_seed_ok_said) { g_seed_ok_said = true; LOG.line("MODEL", "a piece that came from a holder and passed its hash was told to this computer's node, for its count of that holder's work (section 169)"); } }
        else if (a == 1) {
            g_seed_off_run = t.run; g_seed_q.clear();
            LOG.line("MODEL", "this computer's node signs no count of a holder's work (not on, or a node with no such line): nothing more is told until it starts again (169.4)");
        } else {
            g_seed_left++;
            const char* w = a == 3 ? "no answer" : seeded_why(got);
            const string k = w ? w : "another line";
            if (g_seed_said.insert(k).second) LOG.line("MODEL", "a piece from a holder was left uncounted by this computer's node (" + k + "); the download goes on (169.4)");
        }
    }
}
// the download's thread: a push and nothing else (SD-I2)
static void seed_tell(const string& dev, const string& model, int unit, uint64_t bytes) {
    const string line = seeded_line(dev, model, unit, bytes);
    if (line.empty()) return;
    SeedTell t; t.line = line;
    { std::lock_guard<std::mutex> g2(g_store_mu); if (!g_store_node.up) return; t.host = g_store_node.host; t.tok = g_store_node.tok; t.port = g_store_node.port; t.run = g_store_node.run; }
    std::lock_guard<std::mutex> g(g_seed_mu);
    if (t.run == g_seed_off_run || g_stop.load()) return;
    if (g_seed_q.size() >= 64) { g_seed_q.pop_front(); g_seed_dropped++; }
    g_seed_q.push_back(std::move(t));
    if (!g_seed_busy) { g_seed_busy = true; std::thread(seed_work).detach(); }
}
// 169.3: the common part and the head's part have no unit's number: no line (said once)
static void seed_no_unit() {
    std::lock_guard<std::mutex> g(g_seed_mu);
    if (!g_seed_part_said) { g_seed_part_said = true; LOG.line("MODEL", "a piece of a model's common part or head's part came from a holder: the node's count takes a unit's number, which these have not: not told (169.3)"); }
}
// 161.2, pure: whether a card's bytes name a holder of the file: field 6 of this model (its first 16 bytes the hash), its
// layers covering lo..hi (any: every card of the model), field 21 two bytes naming a port above 0 (SP-I7's form)
static bool card_holds(const string& w, const string& model16, int lo, int hi, bool any) {
    if (w.empty() || w.size() > mtcard::CARD_MAX || model16.size() != 16) return false;
    mtcard::Card c;
    if (!mtcard::parse(w, c).empty()) return false;
    const string& b = mtcard::fld(c, mtcard::F_BLOCK);
    const string& s = mtcard::fld(c, 21);   // link-spec 15b: the store door
    if (b.size() != 24 || b.compare(0, 16, model16) != 0) return false;
    if (s.size() != 2 || mtcard::get(s, 0, 2) == 0) return false;
    const int first = (int)mtcard::get(b, 16, 2), last = (int)mtcard::get(b, 18, 2);
    return any || (first <= lo && hi <= last);
}
// a card's device key (its field 1) as 64 hex, "" when the bytes are no card (section 169's DEVICE for a card of the folder)
static string card_key_hex(const string& w) {
    mtcard::Card c;
    if (w.empty() || w.size() > mtcard::CARD_MAX || !mtcard::parse(w, c).empty()) return string();
    const string& k = mtcard::fld(c, mtcard::F_KEY);
    if (k.size() != 32) return string();
    static const char* const H = "0123456789abcdef";
    string o;
    for (unsigned char ch : k) { o += H[ch >> 4]; o += H[ch & 15]; }
    return o;
}
// 168.3, pure: the order of the holders of one file. rows: the node's rows taken (168.2); folder: the folder's own cards
// taken by 161.2's rule, by name. First the rows by their block, then the folder's cards no row named, then the rows by a
// part on disk alone. A name once
struct HolderCand { string card, key; };
static std::vector<HolderCand> holders_order(const std::vector<HolderRow>& rows, const std::vector<HolderCand>& folder) {
    std::vector<HolderCand> out; std::set<string> seen;
    for (auto& r : rows) if (r.by_block && seen.insert(r.card).second) out.push_back({r.card, r.key});
    for (auto& f : folder) { bool named = false; for (auto& r : rows) if (r.card == f.card) named = true; if (!named && seen.insert(f.card).second) out.push_back(f); }
    for (auto& r : rows) if (!r.by_block && seen.insert(r.card).second) out.push_back({r.card, r.key});
    return out;
}
// ---- section 174.4 (P153; directory-spec 10.17.5, mt-node v9.8zd, round 983): the look. When a unit's file has no
// holder from the node's rows and none from the folder, the four-word `dir holders MODELHEX FIRST LAST` asks the node to
// look for that block's holders. A row's card is `holders/NAME.card` (a look's file, inside {data}/D/holders) or a bare
// name (the block is wanted here: a card of --dir-cards). LO-I2: a card reaches a path only as one of those two forms
// 174.4.2, pure. A row's card: 1 a look's file (out: NAME), 2 a bare name of the cards folder (out: NAME), 0 neither
static int look_card(const string& c, string& name) {
    if (c.rfind("holders/", 0) == 0) { name = c.substr(8); return holder_card_name(name) ? 1 : 0; }
    name = c;
    return holder_card_name(c) ? 2 : 0;
}
// 174.4.2, pure. 1: read (rows taken, state the word after the count: looking | found | none | wanted, "" another);
// 0: this node has no look (`not on`, v9.8zc's usage line, an older node): not asked again in its run (LO-I3);
// 2: refused for this block now (two looks, the cores' bound, 14.4's reason): that file goes on without a look;
// -1: not known (no answer, cut, a count that differs, a line of another form, this engine's own words refused)
struct LookRow { string key, name; int where = 0; bool by_block = false; };
static int look_read(const string& got, int lo, int hi, std::vector<LookRow>& out, string& state) {
    out.clear(); state.clear();
    string f = got.substr(0, got.find_first_of("\r\n"));
    while (!f.empty() && f.back() == ' ') f.pop_back();
    if (f.empty()) return -1;
    if (f.rfind("bad: the look is not on", 0) == 0 || f.rfind("bad: dir holders MODELHEX", 0) == 0 || f.rfind("bad: dir want|drop", 0) == 0
        || f.rfind("bad: this node runs without --dir", 0) == 0 || f.rfind("err", 0) == 0 || f == "?") return 0;
    if (f.rfind("bad: the model hash", 0) == 0 || f.rfind("bad: FIRST LAST", 0) == 0) return -1;   // this engine's own words: nothing is concluded of the node
    if (f.rfind("bad:", 0) == 0) return 2;
    size_t i = 0; long long rows = 0, said = -1; bool ended = false;
    while (i < got.size() && !ended) {
        size_t e = got.find('\n', i); if (e == string::npos) e = got.size();
        string l = got.substr(i, e - i); i = e + 1;
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.empty()) continue;
        if (l == "ok" || l.rfind("ok ", 0) == 0) {   // `ok N STATE`: the count, then the state's word; a later word passed over
            ended = true;
            size_t k = 3; said = 0;
            for (; k < l.size() && l[k] >= '0' && l[k] <= '9' && k < 12; k++) said = said * 10 + (l[k] - '0');
            if (k == 3 || (k < l.size() && l[k] != ' ')) said = -1;
            else if (k < l.size()) { state = l.substr(k + 1); size_t sp = state.find(' '); if (sp != string::npos) state.resize(sp); }
            continue;
        }
        if (l.rfind("HOLDER ", 0) != 0) { out.clear(); state.clear(); return -1; }
        rows++;
        std::map<string, string> kv = crn_kv(l, 7);   // 168.2's words by their names
        LookRow r; r.key = kv["key"];
        long long door = 0; { const string& d = kv["door"]; if (d.empty() || d.size() > 5) door = 0; else for (char c : d) { if (c < '0' || c > '9') { door = 0; break; } door = door * 10 + (c - '0'); } }
        r.where = look_card(kv["card"], r.name);
        if (!dnfetch::hex64(r.key) || door < 1 || door > 65535 || !r.where) continue;   // that row alone (LO-I2)
        r.by_block = holder_range(kv["block"], lo, hi, false);
        bool disk = false;
        { const string& dk = kv["disk"]; size_t p = 0; while (p < dk.size()) { size_t c = dk.find(',', p); if (c == string::npos) c = dk.size(); if (holder_range(dk.substr(p, c - p), lo, hi, false)) disk = true; p = c + 1; } }
        if (!r.by_block && !disk) continue;
        if (out.size() < 64) out.push_back(r);
    }
    if (!ended || said < 0 || said != rows) { out.clear(); state.clear(); return -1; }
    if (state != "looking" && state != "found" && state != "none" && state != "wanted") state.clear();
    return 1;
}
static unsigned long g_look_off_run = 0;     // a node's run that has no look (LO-I3)
static std::set<string> g_look_said;         // the refusals already said in the log, by kind
// 174.4.3: asked again every 5 s while the node says `looking`, 60 s at most; a stop, the engine's or the download's,
// ends it at once. The candidates of the look's rows, by block first, then by a part on disk (168.3's order)
static std::vector<HolderCand> look_holders(const StoreNode& sn, const string& mh, int lo, int hi, const std::atomic<bool>* stop, const Path& cards_dir, const Path& look_dir, std::vector<Path>& paths) {
    std::vector<HolderCand> out; paths.clear();
    const uint64_t t0 = mono_ms();
    for (;;) {
        string got, state; std::vector<LookRow> rows;
        dnos::tcp_talk(sn.host, sn.port, "auth " + sn.tok + "\ndir holders " + mh + " " + std::to_string(lo) + " " + std::to_string(hi) + "\n", got, 2000);
        const int r = look_read(got, lo, hi, rows, state);
        if (r == 0) {
            g_look_off_run = sn.run;
            LOG.line("MODEL", "this computer's node does not look for a model's holders (the look is not on, or an older node): not asked again until it starts again (174.4)");
            return out;
        }
        if (r == 2) {   // LO-I4: the node's own words say why; the log keeps the kind alone
            const string k = got.find("looked at already") != string::npos ? "two looks" : got.find("at most 4 cores") != string::npos ? "the cores' bound" : "the block";
            if (g_look_said.insert(k).second) LOG.line("MODEL", "the node did not look for this file's holders now (" + k + "); the download goes on without a look (174.4)");
            return out;
        }
        if (r == 1) {
            for (int pass = 0; pass < 2; pass++) for (auto& lr : rows) {
                if (lr.by_block != (pass == 0)) continue;
                const Path pth = lr.where == 1 ? dnos::join(look_dir, W(lr.name)) : dnos::join(cards_dir, W(lr.name));
                if (!dnos::exists(pth)) continue;   // the set moved since
                bool dup = false; for (auto& q : paths) if (q == pth) dup = true;
                if (dup) continue;
                out.push_back({lr.name, lr.key}); paths.push_back(pth);
            }
            if (!out.empty() || state != "looking") {
                LOG.line("MODEL", "the node's look for a file's holders: " + std::to_string(rows.size()) + " row(s), " + std::to_string(out.size()) + " with a card here (" + (state.empty() ? string("no state") : state) + ") (174.4)");   // LO-I5: counts and the node's word alone
                return out;
            }
        }
        // looking, or not known: asked again in 5 s, 60 s in all
        for (int w = 0; w < 20; w++) {
            if (g_stop.load() || (stop && stop->load())) return out;
            std::this_thread::sleep_for(std::chrono::milliseconds(250));
        }
        if (mono_ms() - t0 >= scaled(60)) {
            if (g_look_said.insert("time").second) LOG.line("MODEL", "the node's look found no holder of this file within 60 s; the download goes on without one (174.4)");
            return out;
        }
    }
}
static const char* look_selftest_fail() {
    const string k1(64, 'a'), k2(64, 'b');   // test keys, no computer's
    auto row = [](const string& k, const char* block, const char* disk, const string& card) { return "HOLDER key=" + k + " block=" + block + " disk=" + disk + " door=40123 card=" + card + "\n"; };
    std::vector<LookRow> v; string st;
    const string two = row(k1, "4-7", "-", "holders/" + string(64, 'a') + "-4-7-" + string(32, 'c') + ".card") + row(k2, "-", "0-15", "bb-0-15.card");
    if (look_read(two + "ok 2 found\n", 4, 7, v, st) != 1 || v.size() != 2 || st != "found" || v[0].where != 1 || !v[0].by_block || v[0].name.find('/') != string::npos || v[1].where != 2 || v[1].by_block) return "a look's file and a bare name, by block and by disk, the state";
    if (look_read("ok 0 looking\n", 4, 7, v, st) != 1 || !v.empty() || st != "looking" || look_read("ok 0 none\n", 4, 7, v, st) != 1 || st != "none"
        || look_read(two + "ok 2 wanted later\n", 4, 7, v, st) != 1 || st != "wanted" || look_read("ok 0 another\n", 4, 7, v, st) != 1 || !st.empty()) return "the four states, a later word, a state of a later node";
    if (look_read(row(k1, "4-7", "-", "holders/../x.card") + row(k1, "4-7", "-", "holders/a/x.card") + row(k1, "4-7", "-", "other/x.card") + row(k1, "4-7", "-", "holders\\x.card")
                  + row(k1, "4-7", "-", "/holders/x.card") + row(k1, "4-7", "-", "-") + row(k1, "4-7", "-", "holders/") + "ok 7 found\n", 4, 7, v, st) != 1 || !v.empty()) return "a card that is no look's file and no bare name is left (LO-I2)";
    if (look_read(row(k1, "8-15", "-", "x.card") + "ok 1 found\n", 4, 7, v, st) != 1 || !v.empty()) return "a row of another block";
    if (look_read("bad: the look is not on (--dir-look)\n", 4, 7, v, st) != 0 || look_read("bad: dir holders MODELHEX\n", 4, 7, v, st) != 0 || look_read("bad: dir want|drop MODELHEX FIRST LAST\n", 4, 7, v, st) != 0
        || look_read("?\n", 4, 7, v, st) != 0 || look_read("err not played\n", 4, 7, v, st) != 0) return "a node with no look";
    if (look_read("bad: 2 blocks are looked at already\n", 4, 7, v, st) != 2 || look_read("bad: a look is at most 4 cores in all\n", 4, 7, v, st) != 2 || look_read("bad: no template of the model\n", 4, 7, v, st) != 2) return "a look refused for now";
    if (look_read("bad: the model hash is 32 lower-case hex characters\n", 4, 7, v, st) != -1 || look_read("bad: FIRST LAST, 0 <= FIRST <= LAST <= 65535\n", 4, 7, v, st) != -1 || look_read("", 4, 7, v, st) != -1
        || look_read(two, 4, 7, v, st) != -1 || look_read(two + "ok 3 found\n", 4, 7, v, st) != -1 || look_read(two + "DIR own=1\nok 3 found\n", 4, 7, v, st) != -1 || look_read("ok x\n", 4, 7, v, st) != -1) return "an answer not known";
    string n;
    if (look_card("holders/k-4-7-m.card", n) != 1 || n != "k-4-7-m.card" || look_card("k.card", n) != 2 || look_card("holders/k.txt", n) != 0 || look_card("holders//k.card", n) != 0) return "a row's card word";
    return nullptr;
}
static unsigned long g_dial_old_run = 0;       // a node's run that does not know `store`: no dial again in it (QD-I3)
static unsigned long g_dial_noquote_run = 0;   // a node's run that has no quoted form: no quoted line again in it (QD-I3)
static unsigned long g_holders_off_run = 0;    // a node's run that has no `dir holders`: not asked again in it (HR-I4)
static bool g_dial_form_said = false;
static std::vector<dnfetch::Src> store_holders(const string& model_id, int lo, int hi, bool any, const string& sha, const std::atomic<bool>* stop) {   // the models' worker, no lock held
    std::vector<dnfetch::Src> out;
    StoreNode sn;
    { std::lock_guard<std::mutex> g2(g_store_mu); sn = g_store_node; }
    string model16(16, '\0');
    const string mh = net_hash_of(model_id);
    if (!sn.up || !dnfetch::hex64(sha) || mh.size() != 32 || !mtid::unhex(mh, (uint8_t*)&model16[0], model16.size())) return out;
    if (sn.run == g_dial_old_run) return out;   // 167.2: said once when it was found
    const Path dir = dnos::join(dnos::join(P.data, DN_T("D")), DN_T("cards"));
    // section 168 (P151): the node's own rows first, when it has the line
    std::vector<HolderRow> rows;
    if (sn.run != g_holders_off_run) {
        string got;
        dnos::tcp_talk(sn.host, sn.port, "auth " + sn.tok + "\ndir holders " + mh + "\n", got, 2000);
        const int r = holders_read(got, lo, hi, any, rows);
        if (r == 0) { g_holders_off_run = sn.run; LOG.line("MODEL", "this computer's node has no line for a model's holders (an older node): the cards folder alone is read, and the line is not asked again until the node starts again (168.4)"); }
        for (size_t i = 0; i < rows.size();) { if (!dnos::exists(dnos::join(dir, W(rows[i].card)))) rows.erase(rows.begin() + (long)i); else i++; }   // the view moved since
    }
    std::vector<HolderCand> folder;
    {
        std::vector<string> names;
        for (auto& e : dnos::list_dir(dir)) {
            const string n = U(e.name);
            if (!e.dir && n.size() > 5 && n.compare(n.size() - 5, 5, ".card") == 0 && e.size <= mtcard::CARD_MAX) names.push_back(n);
        }
        std::sort(names.begin(), names.end());
        for (auto& n : names) {
            string w;
            if (dnos::read_file(dnos::join(dir, W(n)), w, mtcard::CARD_MAX) && card_holds(w, model16, lo, hi, any)) folder.push_back({n, card_key_hex(w)});
        }
    }
    std::vector<HolderCand> cands = holders_order(rows, folder);
    // section 174.4 (P153): no holder from the node's rows or the folder: the node's look, for a unit's file alone (the
    // common part and the head's part have no layers of a block: LO-I1), of a node that has the three-word line
    std::vector<Path> look_paths; size_t looked = 0;
    if (cands.empty() && !any && lo >= 0 && lo <= hi && hi <= 65535 && sn.run != g_holders_off_run && sn.run != g_look_off_run)
        { cands = look_holders(sn, mh, lo, hi, stop, dir, dnos::join(dnos::join(P.data, DN_T("D")), DN_T("holders")), look_paths); looked = cands.size(); }
    int dials = 0;
    for (size_t ci = 0; ci < cands.size(); ci++) {
        const HolderCand& cd = cands[ci];
        if (dials >= 4 || g_stop.load()) break;   // PS-I5
        bool quoted = false;
        const string line = dial_line(U(looked ? look_paths[ci] : dnos::join(dir, W(cd.card))), &quoted);   // section 167 (P151); 174.4: a look's file by its own folder
        if (line.empty()) continue;                             // a path with a line end cannot be named
        if (quoted && sn.run == g_dial_noquote_run) break;      // QD-I3: every card of this folder needs the quoted form
        dials++;
        string got, host; int port = 0;
        dnos::tcp_talk(sn.host, sn.port, "auth " + sn.tok + "\n" + line + "\n", got, 15000);
        const int a = dial_answer(got, host, port);
        if (a == 2 && quoted) {
            g_dial_noquote_run = sn.run;
            LOG.line("MODEL", "no holder is asked: the data folder's path holds a space or a quote, and this computer's node has no quoted form for it (an older node); not sent again until the node starts again (167.2)");
            break;
        }
        if (a == 2) {
            g_dial_old_run = sn.run;
            LOG.line("MODEL", "this computer's node does not know a store's door (an older node): no holder is asked until it starts again (161.3, 167.2)");
            break;
        }
        if (a == 5 && !g_dial_form_said) { g_dial_form_said = true; LOG.line("MODEL", "this computer's node refused the form of a quoted dial line: that holder is left (167.2)"); }
        if (a != 0) continue;
        dnfetch::Src s; s.url = "http://" + host + ":" + std::to_string(port) + "/" + sha; s.peer = true; s.dial_host = host; s.allow.insert(host);
        s.device = cd.key;   // section 169: whose work a verified piece is
        out.push_back(s);
    }
    LOG.line("MODEL", "holders of a file: " + std::to_string(rows.size()) + " row(s) of the node, " + std::to_string(folder.size()) + " card(s) of the folder with a store's door, " + std::to_string(looked) + " of the look, " + std::to_string(dials) + " dialed, " + std::to_string(out.size()) + " reached (sections 161, 168, 174.4)");   // PS-I4, HR-I3: counts alone
    return out;
}
static const char* holders_selftest_fail() {
    string h; int p = 0;
    if (dial_answer("ok 127.0.1.7:41234\n", h, p) != 0 || h != "127.0.1.7" || p != 41234) return "a mapped address";
    if (dial_answer("ok 127.0.0.1:65535\r\n", h, p) != 0 || p != 65535) return "the port's end";
    if (dial_answer("ok 10.0.0.5:41234\n", h, p) != 3 || dial_answer("ok 127.0.1.7:0\n", h, p) != 3 || dial_answer("ok 127.0.1.7:65536\n", h, p) != 3 || dial_answer("ok 127.0.1.7\n", h, p) != 3
        || dial_answer("ok 127.0.1:80\n", h, p) != 3 || dial_answer("ok 127.0.1.7:08\n", h, p) != 3 || dial_answer("ok 127.0.01.7:80\n", h, p) != 3 || dial_answer("ok 127.0.1.256:80\n", h, p) != 3) return "an address that is not this computer's loopback, or no port";
    if (dial_answer("err the card names no store door\n", h, p) != 1 || dial_answer("err a port 1-65535, or -\n", h, p) != 2 || dial_answer("?\n", h, p) != 2
        || dial_answer("err no answer from the member\n", h, p) != 3 || dial_answer("", h, p) != 4 || dial_answer("\n", h, p) != 4) return "no door, an older node, another refusal, no answer";
    if (!dnfetch::loopback4("127.0.0.1") || !dnfetch::loopback4("127.255.0.9") || dnfetch::loopback4("10.0.0.1") || dnfetch::loopback4("127.0.0") || dnfetch::loopback4("127.0.0.1.") || dnfetch::loopback4("127.0.0.1:80")
        || dnfetch::loopback4("localhost") || dnfetch::loopback4("") || dnfetch::loopback4("127.0.0.-1") || dnfetch::loopback4("127.1")) return "the loopback's form";
    {   // the gate (PS-I2): a dialed source to its own address alone; the manifest's rule unchanged
        dnfetch::Opts o; dnfetch::Src s; s.peer = true; s.dial_host = "127.0.1.7";
        dnfetch::Url u1, u2, u3, u4;
        if (!dnfetch::crack("http://127.0.1.7:41234/x", u1) || !dnfetch::crack("http://127.0.1.8:41234/x", u2) || !dnfetch::crack("http://192.0.2.1/x", u3) || !dnfetch::crack("http://127.0.0.1:9/x", u4)) return "the test's own addresses";
        if (!dnfetch::may_ask_src(u1, s, o) || dnfetch::may_ask_src(u2, s, o) || dnfetch::may_ask_src(u3, s, o) || !dnfetch::may_ask_src(u4, s, o)) return "a dialed source's gate";
        dnfetch::Src away = s; away.dial_host = "192.0.2.1";
        dnfetch::Src man; man.peer = true;
        dnfetch::Src pub; pub.dial_host = "127.0.1.7";
        if (dnfetch::may_ask_src(u3, away, o) || dnfetch::may_ask_src(u1, man, o) || dnfetch::may_ask_src(u1, pub, o) || dnfetch::may_ask(u1, true, o)) return "a far address, a manifest's source and a publisher are not admitted by a dial";
    }
    {   // a card taken or left by its fields
        const string model16("\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f\x10", 16);
        auto card = [&](const string& model, int first, int last, const string& door) {
            mtcard::Card c;
            c.f[mtcard::F_KEY] = string(32, 'k'); c.f[mtcard::F_PROOF] = string(8, 'n') + string(1, (char)5); c.f[mtcard::F_SEQ] = string(8, '\0'); c.f[mtcard::F_TIME] = string(12, '\0');
            string b = model; mtcard::put(b, (uint64_t)first, 2); mtcard::put(b, (uint64_t)last, 2); mtcard::put(b, 0, 4);
            c.f[mtcard::F_BLOCK] = b;
            if (!door.empty()) c.f[21] = door;
            return mtcard::body(c) + string(64, 's');
        };
        const string door("\x12\xa1", 2);
        if (!card_holds(card(model16, 0, 15, door), model16, 4, 7, false) || !card_holds(card(model16, 4, 7, door), model16, 4, 7, false)) return "a card whose layers cover the unit's";
        if (card_holds(card(model16, 5, 15, door), model16, 4, 7, false) || card_holds(card(model16, 0, 6, door), model16, 4, 7, false) || !card_holds(card(model16, 5, 6, door), model16, 4, 7, true)) return "a unit outside the card's layers; any card for the common part";
        if (card_holds(card(model16, 0, 15, ""), model16, 4, 7, false) || card_holds(card(model16, 0, 15, string(2, '\0')), model16, 4, 7, false) || card_holds(card(model16, 0, 15, string("\x12\xa1\x00", 3)), model16, 4, 7, false)) return "no door, port 0, a field of three bytes";
        if (card_holds(card(string(16, 'x'), 0, 15, door), model16, 4, 7, true) || card_holds("not a card", model16, 4, 7, true) || card_holds(string(1300, 'c'), model16, 4, 7, true) || card_holds(card(model16, 0, 15, door), "short", 4, 7, true)) return "another model's card, bytes that are no card";
    }
    return nullptr;
}

// sections 167 to 169 (P151): the quoted dial, the node's rows of holders, a piece told to the node. Pure
static const char* dial_line_selftest_fail() {
    bool q = true;
    if (dial_line("/home/a/D/cards/k-0-15.card", &q) != "dial /home/a/D/cards/k-0-15.card store" || q) return "a path with no space is sent as before";
    if (dial_line("C:\\Users\\a\\D\\cards\\k.card", &q) != "dial C:\\Users\\a\\D\\cards\\k.card store" || q) return "a Windows path with no space is sent as before, its backslashes single";
    if (dial_line("C:\\Users\\a b\\D\\cards\\k.card", &q) != "dial \"C:\\\\Users\\\\a b\\\\D\\\\cards\\\\k.card\" store" || !q) return "a path with a space is quoted, each backslash doubled";
    if (dial_line("/home/a b/c \"d\".card", &q) != "dial \"/home/a b/c \\\"d\\\".card\" store" || !q) return "a quote inside the path stands behind a backslash";
    if (dial_line("/home/a\"b.card", &q) != "dial \"/home/a\\\"b.card\" store" || !q) return "a path with a quote and no space is quoted";
    if (dial_line("C:\\a b\\", &q) != "dial \"C:\\\\a b\\\\\" store") return "a path that ends in a backslash";
    if (dial_line("/a\tb.card", &q) != "dial /a\tb.card store" || q) return "a tab is no word's end at the node";
    if (!dial_line("/a b\n.card").empty() || !dial_line("/a\rb.card").empty() || !dial_line("").empty()) return "a path with a line end, or none, has no line";
    string h; int p = 0;
    if (dial_answer("err a port 1-65535, or -\n", h, p) != 2 || dial_answer("err cannot read the card\n", h, p) != 3) return "an older node's two answers to a quoted line";
    if (dial_answer("err dial: a quoted word with no closing quote\n", h, p) != 5 || dial_answer("err dial: in a quoted word a backslash stands before a quote or a backslash alone\n", h, p) != 5
        || dial_answer("err dial: a space after a quoted word's closing quote\n", h, p) != 5 || dial_answer("err dial: an empty quoted word\n", h, p) != 5) return "the node's four refusals of a quoted word";
    if (dial_answer("err dial <card> <port>|- [hint] [as <card>]\n", h, p) != 3 || dial_answer("err dial needs --keys\n", h, p) != 3) return "the dial's own usage line is another refusal";
    return nullptr;
}
static const char* holders_rows_selftest_fail() {
    const string k1(64, 'a'), k2(64, 'b'), k3(64, 'c');   // test keys, no computer's
    auto row = [](const string& k, const char* block, const char* disk, const char* door, const char* card) { return "HOLDER key=" + k + " block=" + block + " disk=" + disk + " door=" + door + " card=" + card + "\n"; };
    std::vector<HolderRow> v;
    const string three = row(k1, "0-15", "-", "40123", "aa-0-15.card") + row(k2, "-", "0-7,16-31", "40124", "bb-32-47.card") + row(k3, "8-15", "-", "40125", "cc-8-15.card");
    if (holders_read(three + "ok 3\n", 4, 7, false, v) != 1 || v.size() != 2 || v[0].key != k1 || v[0].card != "aa-0-15.card" || !v[0].by_block || v[1].key != k2 || v[1].by_block) return "a unit covered by a row's block, by a range of its disk, by neither";
    if (holders_read(three + "ok 3\n", 0, 0, true, v) != 1 || v.size() != 3 || !v[0].by_block || v[1].by_block || !v[2].by_block) return "any row for the common part and the head's part";
    if (holders_read(three + "ok 3 looking\n", 4, 7, false, v) != 1 || v.size() != 2) return "a later word after the count";
    if (holders_read("HOLDER later=1 key=" + k1 + " card=aa-0-15.card door=40123 disk=- block=0-15 more=x\nok 1\n", 4, 7, false, v) != 1 || v.size() != 1) return "the words by their names, in any order, a later word passed over";
    if (holders_read(row(k1, "0-15", "-", "40123", "-") + row(k1, "0-15", "-", "40123", "../x.card") + row(k1, "0-15", "-", "40123", "a/x.card") + row(k1, "0-15", "-", "40123", "a\\x.card")
                     + row(k1, "0-15", "-", "40123", "x.txt") + row(k1, "0-15", "-", "40123", ".card") + row(k1, "0-15", "-", "40123", ".x.card") + row(k1, "0-15", "-", "40123", "C:x.card") + "ok 8\n", 4, 7, false, v) != 1 || !v.empty()) return "a row whose card is no bare name of a card file";
    if (holders_read(row(string(63, 'a'), "0-15", "-", "40123", "x.card") + row(string(64, 'A'), "0-15", "-", "40123", "x.card") + row(k1, "0-15", "-", "0", "x.card") + row(k1, "0-15", "-", "65536", "x.card")
                     + row(k1, "0-15", "-", "x", "x.card") + row(k1, "15-0", "-", "40123", "x.card") + row(k1, "0-", "x", "40123", "x.card") + "ok 7\n", 4, 7, false, v) != 1 || !v.empty()) return "a key, a door or a range of another form";
    if (holders_read("ok 0\n", 4, 7, false, v) != 1 || !v.empty()) return "no row";
    if (holders_read("bad: dir want|drop MODELHEX FIRST LAST | dir invite FILE | dir status\n", 4, 7, false, v) != 0 || holders_read("bad: this node runs without --dir\n", 4, 7, false, v) != 0
        || holders_read("?\n", 4, 7, false, v) != 0 || holders_read("err not played\n", 4, 7, false, v) != 0) return "a node with no such line";
    if (holders_read("bad: the model hash is 32 lower-case hex characters\n", 4, 7, false, v) != -1 || holders_read("", 4, 7, false, v) != -1 || holders_read(three, 4, 7, false, v) != -1 || !v.empty()
        || holders_read(three + "ok 2\n", 4, 7, false, v) != -1 || holders_read(three + "ok\n", 4, 7, false, v) != -1 || holders_read(three + "ok x\n", 4, 7, false, v) != -1
        || holders_read(row(k1, "0-15", "-", "40123", "x.card") + "DIR own=1\nok 1\n", 4, 7, false, v) != -1) return "an answer that is cut, of another count or of another form is not known";
    {   // 168.3: the order
        std::vector<HolderRow> rows = {{k2, "bb.card", false}, {k1, "aa.card", true}, {k3, "cc.card", true}};
        std::vector<HolderCand> folder = {{"aa.card", k1}, {"dd.card", string(64, 'd')}, {"bb.card", string()}};
        const std::vector<HolderCand> o = holders_order(rows, folder);
        if (o.size() != 4 || o[0].card != "aa.card" || o[1].card != "cc.card" || o[2].card != "dd.card" || o[2].key != string(64, 'd') || o[3].card != "bb.card" || o[3].key != k2) return "the rows by their block, the folder's other cards, the rows by a part on disk";
        const std::vector<HolderCand> f = holders_order({}, folder);
        if (f.size() != 3 || f[0].card != "aa.card" || f[2].card != "bb.card") return "with no row, the folder's cards in their order (HR-I5)";
    }
    {   // a card's key, for a card of the folder
        mtcard::Card c;
        c.f[mtcard::F_KEY] = string(32, '\x5a'); c.f[mtcard::F_PROOF] = string(8, 'n') + string(1, (char)5); c.f[mtcard::F_SEQ] = string(8, '\0'); c.f[mtcard::F_TIME] = string(12, '\0');
        c.f[mtcard::F_BLOCK] = string(24, '\x01');
        string want; for (int i = 0; i < 32; i++) want += "5a";
        if (card_key_hex(mtcard::body(c) + string(64, 's')) != want || !card_key_hex("not a card").empty() || !card_key_hex("").empty()) return "a card's key as 64 hex, none from bytes that are no card";
    }
    return nullptr;
}
static const char* seeded_selftest_fail() {
    const string dev(64, 'a'), model(32, 'b');   // a test key and a test hash
    if (seeded_line(dev, model, 7, 4194304) != "dir pay seeded " + dev + " " + model + " 7 4194304") return "the line from its four words";
    if (seeded_line(dev, model, 0, 1) != "dir pay seeded " + dev + " " + model + " 0 1" || seeded_line(dev, model, 65535, 1ull << 40).empty()) return "the ends of a unit and of the bytes";
    if (!seeded_line(dev.substr(1), model, 7, 1).empty() || !seeded_line(string(64, 'A'), model, 7, 1).empty() || !seeded_line("", model, 7, 1).empty() || !seeded_line(dev, model + "b", 7, 1).empty()
        || !seeded_line(dev, string(32, 'G'), 7, 1).empty() || !seeded_line(dev, model, -1, 1).empty() || !seeded_line(dev, model, 65536, 1).empty() || !seeded_line(dev, model, 7, 0).empty()
        || !seeded_line(dev, model, 7, (1ull << 40) + 1).empty()) return "a key, a hash, a unit or a count of bytes of another form gives no line";
    if (seeded_answer("ok 3 12582912\n") != 0 || seeded_answer("ok\r\n") != 0) return "told";
    if (seeded_answer("err pay seeded: not on\n") != 1 || seeded_answer("err dir pay status | ask | address | send ADDRESS AMOUNT | sends | history BEFORE LIMIT | confirming | penalties | work | counts\n") != 1
        || seeded_answer("err pay: not on\n") != 1 || seeded_answer("err pay: not in this build\n") != 1 || seeded_answer("bad: dir want|drop MODELHEX FIRST LAST\n") != 1 || seeded_answer("?\n") != 1) return "a node that signs none";
    if (seeded_answer("err pay seeded: no session\n") != 2 || seeded_answer("err pay seeded: more than came\n") != 2 || seeded_answer("err pay seeded: the seeder keeps none\n") != 2 || seeded_answer("err pay seeded: full\n") != 2
        || seeded_answer("err pay seeded: own\n") != 2 || seeded_answer("err pay seeded: DEVICE MODEL UNIT BYTES\n") != 2 || seeded_answer("err pay: this computer has no owner\n") != 2 || seeded_answer("later\n") != 2) return "a piece that is left";
    if (seeded_answer("") != 3 || seeded_answer("\n") != 3) return "no answer";
    auto sw = [](const string& g) { const char* w = seeded_why(g); return string(w ? w : "(none)"); };
    if (sw("err pay seeded: more than came\r\n") != "more than came" || sw("err pay seeded: own") != "own" || sw("err pay seeded: " + dev) != "(none)" || sw("err pay seeded: owner") != "(none)"
        || sw("err pay: this computer has no owner\n") != "this computer has no owner" || sw("") != "(none)") return "the log takes the node's fixed words alone";
    return nullptr;
}
// section 172 (P151): the words mt-node v9.8za to v9.8zc added to lines the engine reads, against each reader. Pure
static const char* readers_selftest_fail() {
    const string base = "WORK folder=ok rules=1 tkeys=2 tkey-today=1 intake=1 not-home=0 moved=0 old-kept=0";
    const string a9 = " answers9=1 root2=1 params=20431 denied=unknown denied-own=3", a10 = " answers10=1 meta2=1 pages=2/3", fl = " fwd-large=1 large-back=0 large-out=3 large-in=4 large-whole=2";
    if (crn_denied_own(base + a9 + a10 + fl + "\n") != 3 || crn_denied_own(base + fl + a10 + a9 + "\n") != 3 || crn_denied_own(base + a9 + " answers10=1 meta2=0 pages=too-many later=word\n") != 3) return "the WORK line's three newer groups, in either order, and a later word";
    if (crn_denied_own(base + fl + "\n") != -1 || crn_denied_own(base + " answers10=1 meta2=1 pages=-\n") != -1) return "a WORK line that does not count this computer's own";
    std::vector<CrnCount> cs; std::vector<CrnDen> dv;
    if (crn_counts("EVID epochs=1 files=2 waiting=1 answered=1 refused=0 large=0 sent=2 moved=0\nok\n", cs) != -1 || crn_denied_rows("DENIED state=ok pages=3\nok\n", dv) != -1) return "a line of another question is no answer to this one";
    NodeDir d;
    if (node_dir_read("DIRV6 dialback6=1 meet6=1 addr=global door=proved count=3 said=1 rounds=5 silent=0", d)) return "the DIRV6 line is not the DIR line";
    if (!node_dir_read("DIR own=1 published=1 view=40 routes=3 relayed=0 wanted=0 hints=0 seq=9 clock_off=0 refused=0 reissued=2 suspends=1 relay_dir=12 quiet=1 off_layout=0 later=7", d) || d.suspends != 1 || d.relay_dir != 12 || d.quiet != 1) return "a DIR line with later words";
    if (node_line_num("RELAY pairs=2 share=14280 bucket=half-q", "share") != 14280 || node_line_num("RELAY pairs=2 share=14280 bucket=half-q", "bucket") != -1) return "a status line that ends in a word that is no number";
    string h; int p = 0;
    if (dial_answer("ok 127.0.1.7:41234 later=1\n", h, p) != 0 || h != "127.0.1.7" || p != 41234 || dial_answer("ok 127.0.1.7:41234  \r\n", h, p) != 0 || dial_answer("ok  127.0.1.7:41234\n", h, p) != 3) return "the dial's answer: the first word after ok, a later word passed over";
    CrnPay pay;
    if (crn_status("PAY home=1 registered=1 credits=5 confirming=0 held=0 debt=0 withheld=0 sendable=5 proven-at=1765000000 epoch=7 asked-at=0 hold=none path=direct address=" + string(40, 'a') + " key=ok later=1 bucket=half-q\nok\n", pay) != 1 || pay.credits != 5) return "a PAY line with later words";
    return nullptr;
}
static const char* store_tell_selftest_fail() {
    if (store_answer("ok 50123\n") != 0 || store_answer("ok -\n") != 1 || store_answer("?\n") != 2 || store_answer("bad: what\n") != 2 || store_answer("") != 5 || store_answer("\n") != 5) return "admitted, closed, an older node, no answer";
    if (store_answer("err port 50123 is one of the open ports (a member's door)\n") != 3 || store_answer("err port 50123 is this node's own control port\r\n") != 3 || store_answer("err port 50123 is this node's own status port\n") != 3) return "the three refusals that ask for another port";
    if (store_answer("err store-port takes one port (1 to 65535) or - for none\n") != 4 || store_answer("err a port is a number from 1 to 65535\n") != 4 || store_answer("err port of a later node\n") != 4) return "another refusal";
    const uint64_t m = 60000;
    if (!store_tell_now(true, false, 50123, 0, 1000, 0, 0, m)) return "a new door is told at once";
    if (store_tell_now(true, false, 50123, 50123, 30000, 1000, 0, m) || !store_tell_now(true, false, 50123, 50123, 61000, 1000, 0, m)) return "the same door again after 60 s, not before";
    if (!store_tell_now(true, false, 50124, 50123, 2000, 1000, 0, m)) return "another port is told at once";
    if (store_tell_now(true, false, 0, 50123, 99000, 1000, 0, m) || store_tell_now(false, false, 50123, 0, 1000, 0, 0, m) || store_tell_now(true, true, 50123, 0, 1000, 0, 0, m)) return "nothing told of a closed door, to a node that is down, or to one that does not know the line";
    if (store_tell_now(true, false, 50123, 0, 4000, 0, 5000, m) || !store_tell_now(true, false, 50123, 0, 5000, 0, 5000, m)) return "a lost answer's wait";
    return nullptr;
}
static const char* serve_wanted_selftest_fail() {
    if (!serve_wanted(true, true, "block,relay,verifier", false, false) || !serve_wanted(true, true, "block", false, false)) return "open while the owner shares parts";
    if (serve_wanted(false, true, "block", false, false) || serve_wanted(true, false, "block", false, false) || serve_wanted(true, true, "relay,verifier", false, false)
        || serve_wanted(true, true, "blocks", false, false) || serve_wanted(true, true, "", false, false) || serve_wanted(true, true, "block", true, false) || serve_wanted(true, true, "block", false, true)) return "closed by each of 147.2's five";
    return nullptr;
}

static int selftest() {
    g_st_bad = 0;
    auto check = [](bool ok, const char* what) { st_check(ok, what); };
    printf("dn-engine %s (round %s), channel major %d\n", VERSION, ROUND, MAJOR);
    J j; string err;
    check(dn::parse("{\"a\":[1,2.5,-3e2,true,false,null],\"s\":\"\\u0639\\ud83d\\ude00\\n\"}", j, &err) && j.get("a")->a.size() == 6, "JSON reads a mixed object");
    check(dn::dump(j) == "{\"a\":[1,2.5,-300,true,false,null],\"s\":\"\xd8\xb9\xf0\x9f\x98\x80\\n\"}", "JSON writes it back exactly");
    check(!dn::parse("{\"a\":1,}", j), "a trailing comma is refused");
    check(!dn::parse("\"\x01\"", j), "a control character in a string is refused");
    check(!dn::parse("\"\\ud800\"", j), "a lone surrogate is refused");
    check(!dn::parse("\"\xc0\xaf\"", j), "an overlong UTF-8 form is refused");
    string deep(65, '['); deep += string(65, ']');
    check(!dn::parse(deep, j), "nesting past 64 is refused");
    check(!dn::parse("1 2", j), "something after the value is refused");
    std::map<string, string> seen;
    check(mask_line("to 203.0.113.5:5000 via 192.168.1.2 and 203.0.113.5", seen) == "to addr-1:5000 via 192.168.1.2 and addr-1", "a public IPv4 is masked, the same twice; a private one kept");
    check(mask_line("v0.1.0 at 10.0.0.1 and 100.70.1.1", seen) == "v0.1.0 at 10.0.0.1 and 100.70.1.1", "versions and private and carrier addresses are kept");
    check(mask_line("[2a01:4f8::1]:443 and fe80::1 and ::1 at 18:50:01", seen) == "[addr-2]:443 and fe80::1 and ::1 at 18:50:01", "a public IPv6 is masked; link-local, loopback and times kept");
    dnos::os_selftest(st_check);   // this system's own lines (Windows: the arguments' quoting)
    dnder::selftest(st_check);     // section 74: macOS's key reader, checked on every system
    {   // section 137 (P139): the friend's invite link, the one reader the frames compile too
        const char* lw = dnlink::selftest_fail();
        check(!lw, lw ? (string("137: the friend's link: ") + lw).c_str() : "137: a friend's link gives its nine digits, a keyed one its 121 characters and the time it ends (140); every other form refused by its word; the pages' own address dropped");
    }
    {   // section 138 (P140): the owner's public id and an amount's rule
        const char* cw = cr_selftest_fail();
        check(!cw, cw ? (string("138: credits: ") + cw).c_str() : "138: the stand-in's owner id made from a key checks; a changed, swapped or capital character and another length do not; an amount is a whole number of thousandths above zero");
    }
    {   // 138.11 and 135.4 (P144): the node's pay lines (mt-node v9.8s) and its DEVICE line's rec (v9.8t), read by pure functions
        {   // sections 146, 147, 148 (P146)
            const char* ow = own_keys_selftest_fail();
            check(!ow, ow ? (string("146: the owner's keys file: ") + ow).c_str() : "146: the member's file of its owner's keys from a list: the order kept, a key once, this computer's own and a line that is not 64 lowercase hex left out, 600 at most");
            const char* sw = dnserve::selftest_fail();
            if (!sw) sw = serve_wanted_selftest_fail();
            check(!sw, sw ? (string("147: the store's door: ") + sw).c_str() : "147: a request's line and Range read as the reference's serve (a hash and nothing else; 404, 416, 400), the headers, the pacing under the owner's limit, and when the door is open");
            const char* pw = cr_pen_selftest_fail();
            check(!pw, pw ? (string("148: the owner's view of a check: ") + pw).c_str() : "148: the PAY line's withheld and hold into thousandths set aside; a row's closed fields, another form left out; the hold a reading means");
        }
        {   // sections 167 to 172 (P151): the forms of mt-node v9.8za to v9.8zc
            const char* q1 = dial_line_selftest_fail();
            check(!q1, q1 ? (string("167: the quoted dial: ") + q1).c_str() : "167: a card's path with no space or quote is sent as before; with one, a quoted word with each backslash and quote behind a backslash; a path with a line end has no line; an older node's answers to a quoted line and the node's four refusals of a quoted word read");
            const char* h1 = holders_rows_selftest_fail();
            check(!h1, h1 ? (string("168: the node's rows of holders: ") + h1).c_str() : "168: the HOLDER rows read by their names (a later word passed over); a row taken by its block or by a part on disk, left for a card that is no bare name, a key, a door or a range of another form; an older node told from an answer not known; the order: rows by block, the folder's other cards, rows by disk; a card's key");
            const char* s1 = seeded_selftest_fail();
            check(!s1, s1 ? (string("169: a piece told to the node: ") + s1).c_str() : "169: the line from a holder's key, the model's hash, a unit and a chunk's bytes, none when a word is of another form; told, a node that signs none, a piece left, no answer; the log takes the node's fixed words alone");
            const char* k1 = crn_hk_selftest_fail();
            check(!k1, k1 ? (string("170: the history's newer rows: ") + k1).c_str() : "170: of= as the page's three words, a day of one kind says it and a day of two the general line; what is left after a repayment in thousandths, nothing left, under a thousandth and not a number not said; exam=, a channel, a day of work and a worth in no row");
            const char* d1 = crn_down_selftest_fail();
            check(!d1, d1 ? (string("171: this computer's denied tickets: ") + d1).c_str() : "171: the DENIEDOWN rows into a reason and a time (a number as another reason), no id, limit or day kept; a node with no such rows told from an answer not known; asked once after a start, at the event and when the count passes the rows held, never of a node whose WORK line does not count; a reason once, the newest first, 7 days");
            const char* r1 = readers_selftest_fail();
            check(!r1, r1 ? (string("172: the node's newer words: ") + r1).c_str() : "172: the WORK line's three newer groups in either order and a later word; a line of another question is no answer; the DIRV6 line is not the DIR line; a status line that ends in a word; the dial's answer by its first word; a PAY line with later words");
        }
        {   // section 174 (P153): the look, the other kinds' sums, the compiled refuse list
            const char* a4 = look_selftest_fail();
            check(!a4, a4 ? (string("174.4: the node's look: ") + a4).c_str() : "174.4: a look's rows read (a look's file under holders/ and a bare name, by block and by disk, the four states and a later word); a card of any other form left; a node with no look, a look refused for now and an answer not known told apart");
            const char* a5 = crn_kinds_selftest_fail();
            check(!a5, a5 ? (string("174.5: the other kinds' sums: ") + a5).c_str() : "174.5: the KINDS line, the KRELAY rows summed by side and the KDIRSUM line read by their names; a later word or side passed over; short, cut or of another form not known; a node without the form told; no key or id past the reader");
            const char* a6 = rp_refused_selftest_fail();
            check(!a6, a6 ? (string("174.6: the profile's refuse list: ") + a6).c_str() : "174.6: a name with _TEST, section 6's T, I and X rows and section 10's untried names refused by the profile's check; the profile's own names, a name a letter longer and none are not");
            const char* a7 = summary_selftest_fail();   // section 175 (P153b)
            check(!a7, a7 ? (string("175: the head's summary: ") + a7).c_str() : "175: the summary event read (its turn, the dropped turns before it, a text of 1 to 8,192 bytes; every other shape refused); the resume with the newest summary second and its dropped turns out, no record; none with the switch off, without upto, off the path or dropping nothing");
        }
        {   // sections 163 to 165 (P150): the invite made for one owner key, the node's count of work, the ledger's newer answers
            const char* b0 = frs_bound_selftest_fail();
            check(!b0, b0 ? (string("163: an invite made for one person: ") + b0).c_str() : "163: a pasted key's form (the spaces around it, capitals; 64 hex or refused); the node's refusals of the bound line (the key, one's own, a node with no such form, which gets no other invite in its place); invite-status's bound=1 read, the state and the time left as before; the ending when another key tries it");
            const char* w0 = crn_work_selftest_fail();
            check(!w0, w0 ? (string("164: the node's count of work: ") + w0).c_str() : "164: the COUNTS lines into days (the newest first, the node's six states as four words, a later word left out); work not on and an older node told from an answer not known; a day's list into its four kinds, none when it is not whole; the rows a page gets carry no piece's field, five at most");
            const char* l0 = crn_l10_selftest_fail();
            check(!l0, l0 ? (string("165: the ledger's newer answers: ") + l0).c_str() : "165: the PAY line's debt in thousandths; the WORK line's denied-own, and a line that does not say it; the history's five newer kinds by words (a day's total given back, a day's total for the other work with its day, a repayment; the network's own account's entries no row; a number stays unknown)");
        }
        {   // sections 160 to 162 (P149): a model's state on the network, a holder found by a dial, the idle close's word
            const char* n9 = net_selftest_fail();
            check(!n9, n9 ? (string("160: a model's state on the network: ") + n9).c_str() : "160: the node's file read (five states, a line that does not read skipped alone, the later of two, 64 lines at most); believed within 150 s of this computer's clock either way; only a question that needs other computers refused, and only for not available; a model's hash from its id");
            const char* h9 = holders_selftest_fail();
            check(!h9, h9 ? (string("161: a holder found by a dial: ") + h9).c_str() : "161: the node's answers to a dial read (a mapped loopback address, no store door, an older node, another refusal, no answer); the loopback's form; a dialed source asked at its own address alone, a manifest's source and a publisher not admitted by a dial; a card taken by its model, its layers and its store door, left for port 0, a field of another size or another model");
            const char* c9 = close_word_selftest_fail();
            check(!c9, c9 ? (string("162: the idle close's word: ") + c9).c_str() : "162: the close after 600 s without a turn says why (idle), every other close says the op alone; the head's folder for its kept input in the profile's names");
        }
        {   // sections 154 and 156 (P148): the forms of mt-node v9.8x
            const char* x8 = crn_p148_selftest_fail();
            check(!x8, x8 ? (string("154: the node's records of a second look: ") + x8).c_str() : "154: a PAY line of v9.8w and v9.8x told by its fields; kept-out and penalties; PEN lines into rows (a computer's id or none, the kind, the amount down, the day it ended, the newest change first, 16 at most), a later level and an amount under a thousandth left out, a cut answer or another form not known; the history's four kinds by word with their tails dropped; a computer kept out until a day");
            const char* s8 = store_tell_selftest_fail();
            check(!s8, s8 ? (string("156: the store's door told to the node: ") + s8).c_str() : "156: the node's answers read (admitted, closed, an older node, a port that is another's, another refusal, no answer); a new door told at once, the same door again after 60 s, nothing told of a closed door or to a node that does not know the line");
        }
        {   // sections 149 to 152 (P147): the forms of mt-node v9.8v and v9.8w
            const char* w7 = crn_p147_selftest_fail();
            if (!w7) w7 = node_lines_selftest_fail();
            if (!w7) {   // 149.5, 152: the DEVICE line's rec-by=, its absence (an older node: own), a later word (not known)
                const std::vector<Dev> keep = g_devs; const bool k1 = g_devs_known, k2 = g_devs_removed;
                const string me = "DEVICE " + string(64, '1') + " seq=3 since=1765000000 home=1 self=1 revoked=0 gone=0 up=1 seen=0 name=PC system=- stat=- rec=200 rec-heard=0 rec-by=own\n";
                auto him = [](char k, const char* tail) { return "DEVICE " + string(64, k) + " seq=1 since=1765000100 home=0 self=0 revoked=0 gone=0 up=0 seen=50 name=- system=- stat=- " + tail + "\n"; };
                const bool took = devs_take(me + him('2', "rec=100 rec-heard=40 rec-by=kept") + him('3', "rec=100 rec-heard=90 rec-by=told") + him('4', "rec=100 rec-heard=5 rec-by=own")
                                            + him('5', "rec=100 rec-heard=5") + him('6', "rec=100 rec-heard=5 rec-by=later") + him('7', "rec=0 rec-heard=-1 rec-by=-") + "ok 7\n") && g_devs.size() == 7;
                auto by = [&](size_t i) { const char* b = took ? devs_words_by(devs_words(200, g_devs[i].rec, 0, 0), 200, g_devs[i]) : nullptr; return string(b ? b : ""); };
                if (!took || g_devs[0].rec_by != "own" || by(1) != "kept" || g_devs[1].rec_heard != 40 || by(2) != "told" || by(3) != "" || g_devs[3].rec_by != "own"
                    || g_devs[4].rec_by != "own" || by(4) != "" || g_devs[5].rec != 0 || by(5) != "" || g_devs[6].rec != 0 || !g_devs[6].rec_by.empty()) w7 = "where a computer's record came from";
                if (!w7 && took && (devs_words_by("new", 200, g_devs[1]) || devs_words_by("old", 0, g_devs[1]) || devs_words_by(nullptr, 200, g_devs[1]))) w7 = "a source said beside another word, or beside the stats' guess";
                g_devs = keep; g_devs_known = k1; g_devs_removed = k2;
            }
            check(!w7, w7 ? (string("149: the node's forms of rounds 965 and 969: ") + w7).c_str() : "149: a PAY line of v9.8u, v9.8v and v9.8w told by its fields; removed, reserved, conf-rows and record; the dated amounts and the rest; the history's floor and its two refusals; earned and spent by name and by number, their other fields dropped, a day's entries added in millionths and never split between two answers; rec-by= and its absence; the PAKE line's again= and the DIR line's three fields");
        }
        const char* nw = crn_selftest_fail();
        check(!nw, nw ? (string("138.11: credits from the node: ") + nw).c_str() : "138.11: a PAY line read, no pay path told from a path with no reading; millionths to thousandths rounded down; what a draft may carry with a hold and with transfers on their way; the sends and a page of the history read; each refusal of a send and each number 1 to 14 gives the engine's own word");
        const char* dw = devs_words_selftest_fail();
        check(!dw, dw ? (string("P144: the words per computer: ") + dw).c_str() : "P144: which computers hold older recovery words: the node's two figures first, the stats' guess where the node says nothing, nothing said with nothing known");
    }
    {   // sections 132, 133, 135 (P142): the real node's forms (mt-node v9.8m to v9.8q), read by pure functions
        const char* pw = p142_selftest_fail();
        check(!pw, pw ? (string("P142: the real node's forms: ") + pw).c_str() : "P142: the node's refusals of a rename, a removal, a friend's code, a name, an ending, new words and a stop each give the engine's own word; a friend's run's failure words; recstat with due= and hear= is checking, without them (v9.8p) waiting; a stat's rec read");
    }
    {   // section 140 (P143): the keyed invite's words (mt-node v9.8r, directory-spec 3b.12), read by pure functions
        const char* iw = frs_inv_selftest_fail();
        check(!iw, iw ? (string("140: the keyed invite: ") + iw).c_str() : "140: an invite's failure words and the node's refusals of its lines each give the engine's own word; the answer of invite-new gives the text and its life, another form none; invite-status read, an older node's answer not");
    }
    {   // section 143 (P145): the round's pure pieces
        const char* cw = planned_card_selftest_fail();
        const char* w = cw;
        if (!w && (frs_inv_gap(0) != -1 || frs_inv_gap(1) != 2 || frs_inv_gap(2) != 5 || frs_inv_gap(3) != 10 || frs_inv_gap(4) != 20 || frs_inv_gap(5) != -1 || FRS_INV_ASKS != 5)) w = "the times of the five asks of invite-status";
        if (!w && (frs_said("full", "too many friends", "other") != "full_other" || frs_said("own", "old owner", "other") != "old_other" || frs_said("full", "too many friends", "") != "full"
                   || frs_said("clock", "clocks apart", "other") != "clock" || frs_said("own", "old owner", "me") != "own")) w = "a refusal the other side said";
        if (!w) {   // 144.1: the PAY line's key= (mt-node v9.8u), absent on an older node, a later word not known
            const string base = "PAY home=1 registered=1 address=- credits=5 confirming=0 held=0 debt=0 withheld=0 sendable=5 held-from-sending=0 hold=none epoch=1 proven-at=9 asked-at=9 path=direct sends-waiting=0";
            CrnPay p0, p1, p2, p3;
            if (crn_status(base + "\nok\n", p0) != 1 || !p0.key.empty() || crn_status(base + " key=replaced\nok\n", p1) != 1 || p1.key != "replaced"
                || crn_status(base + " key=moving later=7\nok\n", p2) != 1 || p2.key != "moving" || crn_status(base + " key=another\nok\n", p3) != 1 || !p3.key.empty()) w = "the PAY line's key word";
        }
        if (!w) {   // 144.3: an empty list is believed only while the node says the owner key was replaced
            const std::vector<Dev> keep = g_devs; const bool k1 = g_devs_known, k2 = g_devs_removed, k3 = g_devs_replaced;
            g_devs_known = false; g_devs_replaced = false;
            const bool not_believed = !devs_take("ok 0\n") && !g_devs_known;
            g_devs_replaced = true;
            const bool believed = devs_take("ok 0\n") && g_devs_known && g_devs.empty();
            g_devs = keep; g_devs_known = k1; g_devs_removed = k2; g_devs_replaced = k3;
            if (!not_believed || !believed) w = "an empty list of computers, believed only after a recovery";
        }
        if (!w && (string(rc_why_word("stop")) != "stop" || string(rc_why_word("removed")) != "removed" || string(rc_why_word("recovery")) != "recovery" || string(rc_why_word("owner")) != "owner"
                   || string(rc_why_word("stop-here")) != "" || string(rc_why_word("")) != "" || string(rc_why_word("later")) != "")) w = "why a change of recovery words was cancelled";
        if (!w) {
            J wj; string werr;
            if (!dn::parse("{\"invite\":\"kabcdefgh\",\"list\":[\"428913705\",{\"name\":\"x\"}],\"n\":5}", wj, &werr)) w = "a tree of JSON read";
            else {
                const J* iv = wj.get("invite");
                const bool read = iv && iv->s.size() == 9;
                wj.wipe();   // (that the bytes are cleared is not read back here: a cleared string's old bytes are not the program's to read)
                if (!wj.is_null() || !wj.o.empty() || !wj.a.empty() || !wj.s.empty() || !read) w = "a tree of JSON wiped";
            }
        }
        check(!w, w ? (string("143: the small items: ") + w).c_str() : "143: the card planned for is the one with the most memory of its own, the first of equals, an unknown one last; the five asks of invite-status at 0, 2, 5, 10 and 20 s; why a change of recovery words was cancelled gives its word, this computer's own stop none; a tree of JSON is wiped and emptied; the answer of dir pay check is in 138.11's line");
    }
    {   // section 102.5 (link-security-spec 9e.1, TPM-I2): the 'T' form's lengths before any TPM, on every system
        const string w = mtid::tpm_form_selftest();
        check(w.empty(), w.empty() ? "102: a 'T' key file's parts read; five damaged ones refused as damaged, no TPM asked; off Linux a whole one cannot be read here" : ("102: the 'T' form: " + w).c_str());
    }
    {   // section 92 (P83): the names shown to the owner, the percent form, the log's mask
        check(dnos::name_fit("Taha\x01's\x7f PC", 64, "Computer") == "Taha's PC", "a name: control bytes left out");
        string ar; for (int i = 0; i < 40; i++) ar += "\xd8\xb9";   // 40 Arabic letters, 80 bytes
        check(dnos::name_fit(ar, 64, "Computer") == ar.substr(0, 64), "a name: cut to 64 bytes at a letter's boundary");
        check(dnos::name_fit("a\xd8" "b\xc0\xaf" "c", 64, "Computer") == "abc", "a name: broken UTF-8 left out");
        check(dnos::name_fit("  \x02 ", 64, "Computer") == "Computer", "a name: empty becomes Computer");
        string cn = dnos::name_fit(dnos::computer_name(), 64, "Computer"), sn = dnos::name_fit(dnos::system_name(), 32, "Computer");
        check(!cn.empty() && cn.size() <= 64 && dnos::name_fit(cn, 64, "") == cn, "this computer's name: not empty, at most 64 bytes, valid UTF-8");
        check(!sn.empty() && sn.size() <= 32 && sn != "Computer", "this system's name: read, at most 32 bytes");
        check(pair_pct("Taha's PC \xd8\xb9") == "Taha%27s%20PC%20%D8%B9" && pair_unpct(pair_pct("Taha's PC \xd8\xb9")) == "Taha's PC \xd8\xb9", "the percent form, and back");
        check(pair_masked("err the code 428913705 is not pending, tries 4") == "err the code [digits] is not pending, tries 4", "a code in a node's words is masked for the log");
    }
    {   // section 97.3 step 3 (P89): the libraries a check moves aside by their names alone
        check(ck_library("ggml-extra.dll") && ck_library("GGML-base.DLL") && ck_library("llama.dll") && ck_library("cudart64_12.dll") && ck_library("cublasLt64_12.dll"),
              "97.3: ggml*, llama* and cu*64_* libraries are a backend's or llama's by their names");
        check(ck_library("libggml-cpu.so") && ck_library("libllama.dylib") && ck_library("libggml-base.so.1"), "97.3: libggml* and libllama* with .so or .dylib too");
        check(!ck_library("notes.txt") && !ck_library("nvcuda.dll") && !ck_library("mt-block") && !ck_library("ggml.txt") && !ck_library("libggml.a") && !ck_library("cudart.dll"),
              "97.3: any other file is never a stray library");
    }
    {   // section 81.5: the release's exam-share.txt rule
        string why, cal40;
        for (int i = 0; i < 40; i++) cal40 += (i ? ",1000" : "1000");
        string good = "150:50:50:5000:" + cal40;
        check(exam_share_clean(good, why) == good && why.empty(), "an exam share of 40 cells is kept as it is");
        check(exam_share_clean(" 150:50:50:5000:1500\r\n", why) == "150:50:50:5000:1500", "spaces and a line end around it are dropped");
        check(exam_share_clean("150:50:x:5000:1500", why) == "0" && !why.empty(), "a letter gives 0");
        check(exam_share_clean(" \n", why) == "0" && why == "empty", "an empty text gives 0");
        check(exam_share_clean(string(601, '1'), why) == "0" && exam_share_clean(string(600, '1'), why) == string(600, '1'), "601 characters give 0, 600 are kept");
    }
    {   // section 84: the offer's stop_why (SW-I1) and the open's tag key (TK-I2); the node's meter unread here (none)
        std::vector<std::pair<string, string>> w;
        check(dn::dump(stop_why_of(w)) == "[]", "stop_why: nothing holds, an empty list");
        w = {{"FULL_SCREEN", "places"}, {"OWNER", "stop_now"}, {"HOURS", "places"}};
        check(dn::dump(stop_why_of(w)) == "[\"pause\",\"schedule\",\"full_screen\"]", "stop_why: three conditions, in member-offer-spec 12's order");
        w = {{"BATTERY", "stop_now"}, {"BUSY", "places"}, {"MEMORY", "places"}, {"PLAN", "places"}, {"PRIVATE", "public"}};
        check(dn::dump(stop_why_of(w)) == "[\"battery\",\"idle\"]", "stop_why: battery and idle; memory, plan and private are no such words");
        unsigned char k1[32], tk[32]; memset(k1, 1, 32);
        crypto_blake2b_keyed(tk, 32, k1, 32, (const uint8_t*)"DNILE-EXTAG1", 12);
        check(hex(tk, 32) == "5c61ce7745c63413ad674cce43a4d974dd2a57dbd8c12299035a431d1f9c5bb2", "the tag key: BLAKE2b-256 keyed by 32 bytes of 0x01 over DNILE-EXTAG1 (Python's hashlib gives the same)");
    }
    {   // section 94.2 (P84): the history key's seal, against the suite's tools/engine/test/histseal_ref.py (its VECTOR)
        uint8_t hs[32], ns[32], e[32], key[32], hsk[32], nsk[32], hl[32], nl[32], blob[histseal::BLOB], back[32], low[histseal::BLOB];
        for (int i = 0; i < 32; i++) { hs[i] = (uint8_t)i; ns[i] = (uint8_t)(32 + i); e[i] = (uint8_t)(64 + i); key[i] = (uint8_t)(96 + i); }
        mtid::link_secret(hs, hsk); mtid::link_secret(ns, nsk);
        crypto_x25519_public_key(hl, hsk); crypto_x25519_public_key(nl, nsk);
        check(hex(hl, 32) == "9fec60b901a19b6582e1fc6a1205f37c5b8706eb0b00ce4d0aef5a1e33532a33" && hex(nl, 32) == "d4b877b2098f05c83e8f5d8ea8af97848a3de9acf902188bed25af4d49d17f31", "the seal: the link keys of seeds 0..31 and 32..63 (the suite's Python gives the same)");
        check(histseal::seal(blob, e, hsk, nl, key) && hex(blob, sizeof blob) == "444e484b3179a631eede1bf9c98f12032cdeadd0e7a079398fc786b88cc846ec89af85a51a103808068c570c84017959090790174a63272be04d34d59d024ca73aca78e6edd962e4d11295769940d24312050203ec", "the seal: fixed seeds and e give the suite's 85 bytes");
        check(histseal::open(back, blob, sizeof blob, nsk, hl) && memcmp(back, key, 32) == 0, "the seal: opened with N's link secret and H's link key, the history key back");
        bool all_refused = true;
        for (size_t i = 0; i < sizeof blob; i += 7) { blob[i] ^= 0x20; all_refused = all_refused && !histseal::open(back, blob, sizeof blob, nsk, hl) && histseal::zero32(back); blob[i] ^= 0x20; }
        check(all_refused, "the seal: any one byte changed (prefix, e_pk, ciphertext, tag) is refused, nothing given");
        check(!histseal::open(back, blob, sizeof blob - 1, nsk, hl), "the seal: another length is refused");
        check(!histseal::open(back, blob, sizeof blob, nsk, nl), "the seal: another H link key is refused");
        memcpy(low, blob, sizeof low); memset(low + 5, 0, 32);
        check(!histseal::open(back, low, sizeof low, nsk, hl), "the seal: a low-order e_pk (zero) is refused");
        uint8_t one[32] = {1};
        check(!histseal::seal(low, e, hsk, one, key), "the seal: no seal for a low-order N link key (u = 1)");
        crypto_wipe(hsk, 32); crypto_wipe(nsk, 32); crypto_wipe(back, 32);
    }
    auto words_of = [](unsigned char fillb) { unsigned char e[32]; memset(e, fillb, 32); string s; for (auto& w : bip39_words(e)) { if (!s.empty()) s += ' '; s += w; } return s; };
    string ab; for (int i = 0; i < 23; i++) ab += "abandon "; ab += "art";
    check(words_of(0x00) == ab, "BIP 39: 32 bytes of 0x00 give 'abandon' x23 'art'");
    string zz; for (int i = 0; i < 23; i++) zz += "zoo "; zz += "vote";
    check(words_of(0xff) == zz, "BIP 39: 32 bytes of 0xff give 'zoo' x23 'vote'");
    check(ck_stamp_time("20260101T000000Z") == 1767225600.0 && ck_stamp_time("20261204T235959Z") - ck_stamp_time("20261204T000000Z") == 86399.0 &&
          ck_stamp_time(ck_stamp()) <= unix_now() && ck_stamp_time(ck_stamp()) > unix_now() - 5 && ck_stamp_time("20261304T000000Z") < 0 && ck_stamp_time("notes") < 0,
          "the aside folders' stamps read back as their times (97.3 step 3, IC-I8)");
    check(words_of(0x7f) == "legal winner thank year wave sausage worth useful legal winner thank year wave sausage worth useful legal winner thank year wave sausage worth title", "BIP 39: 32 bytes of 0x7f give its vector");
    check(words_of(0x80) == "letter advice cage absurd amount doctor acoustic avoid letter advice cage absurd amount doctor acoustic avoid letter advice cage absurd amount doctor acoustic bless", "BIP 39: 32 bytes of 0x80 give its vector");
    return g_st_bad ? 1 : 0;
}

// ---------------------------------------------------------------- main

static string arg_after(const std::vector<string>& av, const char* name) {
    for (size_t i = 1; i + 1 < av.size(); i++) if (av[i] == name) return av[i + 1];
    return "";
}
static bool has_arg(const std::vector<string>& av, const char* name) {
    for (size_t i = 1; i < av.size(); i++) if (av[i] == name) return true;
    return false;
}

// section 52 and 97.3: the profile read (4.4) and the children of the network started, only after an install check that
// passed or with none (a lab build: off); g_mu held. At the start, and after a refresh that let the check pass (check.inc)
static void network_start() {
    static bool started = false;   // once a run: main's start and a refresh's passed check (an update.check meanwhile) never both
    if (started || check_blocks()) return;   // IC-I1: no child of the network from a {bin} not found equal to its signed targets
    started = true;
    profile_load();
    if (const J* n = g_profile.is_obj() ? profile_role("node") : nullptr) {
        if (n->str("state") != "ready") LOG.line("PROFILE", "mt-node not started: its role is " + n->str("state"));
        else if (!dnos::exists(keyp(DN_T("device.key")))) LOG.line("PROFILE", "mt-node not started: no device key (3.1)");
        else profile_child("node");
    }
    members_look();   // part 2: the members before the node's first start, so its open ports are theirs (MB-E4)
}

int main(int argc, char** argv) {
    // at every return, the clean stop's and each refusal's alike: the workers told to end before the process's static
    // objects go (glibc's condition variable waits for its waiters at its end; CC3 on Linux hung after F04: M5a)
    struct EndWorkers { ~EndWorkers() { g_stop = true; g_md_cv.notify_all(); g_up_cv.notify_all(); g_rep_cv.notify_all(); } } end_workers;
    dnos::console_utf8();
    const std::vector<string> av = dnos::args(argc, argv);   // UTF-8 on every system (os.h, 51 step 5b)
    if (has_arg(av, "--selftest")) return selftest();
    g_test = has_arg(av, "--test");
    dnos::test_on() = g_test;   // P158: the systems' own test switches (os_linux.inc's DN_TEST_X_LATE_MS) only with --test
    string ts = arg_after(av, "--time-scale"), lc = arg_after(av, "--log-cap-mb");
    g_fake_sensors = W(arg_after(av, "--fake-sensors"));
    if ((!ts.empty() || !lc.empty() || !g_fake_sensors.empty()) && !g_test) { fprintf(stderr, "test switches need --test\n"); return 1; }
    if (!ts.empty()) g_scale = std::max(0.001, atof(ts.c_str()));
    g_help_fake = W(arg_after(av, "--help-fake"));                     // section 44, HP-I4
    {   // section 52: the release's programs' folder and its profile; a test may name its own, and SC-2's children
        string pf = arg_after(av, "--profile"), bd = arg_after(av, "--bin"), cf = arg_after(av, "--children"), tr = arg_after(av, "--test-runs");
        if ((!pf.empty() || !bd.empty() || !cf.empty() || !tr.empty()) && !g_test) { fprintf(stderr, "--profile, --bin, --children and --test-runs are for --test only\n"); return 2; }
        g_test_runs = W(tr);
        g_profile_file = W(pf);
        g_bin = !bd.empty() ? dnos::full_path(W(bd)) : dnos::parent(dnos::self_path());
    }
    if (!g_help_fake.empty() && !g_test) { fprintf(stderr, "--help-fake is for --test only\n"); return 2; }
    {   // section 138.1: the credits' stand-in source, a file a test scripts; nothing an install can switch on
        string cs = arg_after(av, "--credits-source");
        if (!cs.empty() && !g_test) { fprintf(stderr, "--credits-source is for --test only\n"); return 2; }
        if (!cs.empty()) cr_start(W(cs));
    }
    {   // problems-spec 4 and PR-I8: only a test may send elsewhere, and only to this computer over plain HTTP
        string ru = arg_after(av, "--report-url"), ru2 = arg_after(av, "--report-url2");
        for (const string* u : {&ru, &ru2})
            if (!u->empty() && !(g_test && u->rfind("http://127.0.0.1:", 0) == 0)) { fprintf(stderr, "--report-url is for --test and http://127.0.0.1 only\n"); return 2; }
        if (g_test) { g_report_url = ru; g_report_url2 = ru2; }   // a test never reaches the real addresses: none given, none used
        // section 42.8: a test names its mirrors (this computer's loopback only), its first trust, and may lift the log
        string um = arg_after(av, "--update-mirror"), um2 = arg_after(av, "--update-mirror2"), ur = arg_after(av, "--update-root");
        bool nolog = has_arg(av, "--update-no-log");
        for (const string* x : {&um, &um2})
            if (!x->empty() && !(g_test && x->rfind("http://127.0.0.1:", 0) == 0)) { fprintf(stderr, "--update-mirror is for --test and http://127.0.0.1 only\n"); return 2; }
        if ((!ur.empty() || nolog) && !g_test) { fprintf(stderr, "--update-root and --update-no-log are for --test only\n"); return 2; }
        {   // 128.6: a test's record of the package's check (the package's own place otherwise)
            string sc = arg_after(av, "--sys-check-file");
            if (!sc.empty() && !g_test) { fprintf(stderr, "--sys-check-file is for --test only\n"); return 2; }
            g_sys_check_file = W(sc);
        }
        if (has_arg(av, "--update-fail-selftest")) { if (!g_test) { fprintf(stderr, "--update-fail-selftest is for --test only\n"); return 2; } g_up_fail_selftest = true; }
        if (g_test) {   // a test never reaches the real mirrors: none given, none used
            g_up_mirrors.clear();
            for (const string* x : {&um, &um2}) if (!x->empty()) { string m = *x; if (m.back() != '/') m += '/'; g_up_mirrors.push_back(m); }
            g_up_root_file = W(ur);
            if (nolog) g_up_require_log = false;
        }
    }
    if (!lc.empty()) g_log_cap = (uint64_t)std::max(0.01, atof(lc.c_str())) * (1ull << 20);
    if (!lc.empty() && atof(lc.c_str()) < 1) g_log_cap = (uint64_t)(atof(lc.c_str()) * (1 << 20));
    if (has_arg(av, "--verify-package")) return verify_package_main(av);   // 99.5: no data folder, no log file, no child
    if (has_arg(av, "--verify-index")) return verify_index_main(av);       // 128.3: the same, without the files

    // the data folder (3)
    Path data = W(arg_after(av, "--data"));
    if (data.empty()) {
        Path la = dnos::data_root();   // os.h (51, step 5)
        if (la.empty()) return 5;
        data = dnos::join(la, DN_T("DeepNile"));
    }
    P.data = dnos::full_path(data);   // os.h (51, step 5b)
    if (P.data.empty()) return 5;
    if (has_arg(av, "--remove-identity")) {   // section 90.5 (round P79): the removal's identity switch, a call of its own
        string said;
        bool ok = dnos::forget_sealed(dnos::join(P.data, DN_T("keys")), said);
        printf("%s\n", said.c_str());
        return ok ? 0 : 1;
    }
    P.run = dnos::join(P.data, DN_T("run")); P.logs = dnos::join(P.data, DN_T("logs"));
    for (auto& d : {P.data, P.run, P.logs}) {
        if (!dnos::make_dir(d)) return 5;
    }
    // one engine a user and data folder: the lock is held for the engine's life
    dnos::Lock lock;
    int held = lock.hold(dnos::join(P.run, DN_T("engine.lock")));
    if (held == 1) { LOG.line("REFUSED", "another engine holds this data folder's lock"); return 2; }
    if (held != 0) return 5;
    lock.write(std::to_string(dnos::pid()) + "\n");
    dnos::net_init();

    LOG.line("START", string("dn-engine ") + VERSION + " (round " + ROUND + "), pid " + std::to_string(dnos::pid()) + (g_test ? ", test switches on" : ""));
    {   // section 100 (LIB-I2): no libcrypto, no engine (no hash or signature could be checked, and the recovery phrase's
        // last word is a hash's: 30); no libcurl, no download (the engine works on as with no network)
        string crypto_missing, net_missing;
        dnos::sys_libs(crypto_missing, net_missing);
        if (!crypto_missing.empty()) { LOG.line("REFUSED", "this system's OpenSSL could not be opened (" + crypto_missing + "): no hash or signature can be checked"); return 5; }
        if (!net_missing.empty()) LOG.line("NOTE", "this system's libcurl could not be opened (" + net_missing + "): no download is tried");
    }
    rotate_logs();
    {   // the settings and the last stop
        string text; J s;
        if (read_file(dnos::join(P.data, DN_T("engine.json")), text) && dn::parse(text, s) && s.is_obj()) g_settings = s;
        J st;
        bool unclean = false;
        if (read_file(dnos::join(P.data, DN_T("state.json")), text) && dn::parse(text, st) && st.is_obj() && !st.flag("clean_stop")) {
            LOG.line("NOTE", "the last stop was not clean");
            unclean = true;
        }
        J of;                                   // the offer file's seq goes on from the file itself (section 25)
        if (read_file(keyp(DN_T("device.key.offer")), text) && dn::parse(text, of) && of.is_obj()) g_offer_seq = (uint64_t)of.num("seq", 0);
        if (st.is_obj()) if (const J* fr = st.get("first_run")) if (fr->is_obj()) g_first = *fr;
        reports_sync();                                         // the settings and the first run both read
        up_sync(); up_load();
        sys_start();                                           // 99.6: installed-by beside the engine, before up_start reads the state
        if (unclean) report_fault("engine.unclean", "engine", "start");
        up_start(unclean);                                     // 42.4b: APPLYING, TRYING, ROLLING_BACK read first
        models_start();                                        // 46: the catalogue kept, what is held, the jobs left open
        if (st.is_obj() && st.get("recovery") && st.get("recovery")->is_str()) g_rec_state = st.str("recovery");
        if (st.is_obj() && st.get("recnew") && st.get("recnew")->is_str() && st.str("recnew").size() == 282) rc_keep(st.str("recnew"));   // section 135
        if (st.is_obj()) { g_udp_port = (int)st.num("udp_port", 0); if (g_udp_port < 49152 || g_udp_port > 65535) g_udp_port = 0; }   // section 52
        if (st.is_obj()) if (const J* mp = st.get("member_ports")) if (mp->is_obj()) for (auto& kv : mp->o) if (kv.second.is_num() && kv.second.n > 1024 && kv.second.n < 65536) g_member_ports[kv.first] = (int)kv.second.n;   // part 2
        if (st.is_obj()) if (const J* sr = st.get("start_rates")) {   // section 68 (SR-E2): numbers from 20 to 2,000, at most three
            bool ok = sr->is_arr() && sr->a.size() <= 3;
            if (ok) for (auto& x : sr->a) if (!x.is_num() || !(x.n >= 20 && x.n <= 2000)) ok = false;
            if (ok) for (auto& x : sr->a) g_start_rates.push_back(x.n);
            else LOG.line("STATE", "start_rates is not a list of rates: read as none, 100 MB/s (section 68)");
        }
        if (st.is_obj()) if (const J* bi = st.get("block_ids")) if (bi->is_obj())   // section 70 (LK-E5)
            for (auto& kv : bi->o) if (kv.second.is_str() && kv.second.s.size() < 80) g_block_ids[kv.first] = kv.second.s;
        if (st.is_obj()) if (const J* wb = st.get("want_blocks")) if (wb->is_obj())   // section 72 (CS-E3)
            for (auto& kv : wb->o) if (kv.second.is_arr()) for (auto& b : kv.second.a) if (b.is_str() && b.s.size() < 60 && g_want_blocks[kv.first].size() < 16) g_want_blocks[kv.first].push_back(b.s);
        keys_unlock();          // E.9: a locked keyring opened once by the owner's program, before any child
        make_device_key();
        identity_at_start();
        history_at_start();
        // section 52's profile_load is read after the install check (97.3.6): network_start, once the channel answers
        heads_at_start();       // part 3 (E9): a head's files left in run/ by a crash
        save_state(false);
    }

    // the channel (4.1): this user alone, a name no other program holds
    string sid = user_sid();
    g_pipe = dnos::channel_name(sha256_hex(sid + "|" + U(P.data)).substr(0, 16));   // os.h (51, step 4)
    unsigned long perr = 0;
    int opened = g_listener.open(g_pipe, MAX_CLIENTS + 1, perr);
    if (opened == 1) { LOG.line("FAILED", "the channel's access list"); return 1; }
    if (opened != 0) {
        LOG.line("REFUSED", "the channel's name is held by another program (F04, error " + std::to_string(perr) + ")");
        return opened == 2 ? 4 : 1;
    }
    unsigned char tb[32];
    if (!random_bytes(tb, sizeof tb)) { LOG.line("FAILED", "no random bytes for the token"); return 1; }
    g_token = hex(tb, sizeof tb);
    // the channel's name first, the token last: a client that sees the token finds the channel's name already there
    // (the other order let a fast client read before it, PR6 and PR9 on GitHub's runner, 25 Nov)
    if (!write_atomic(dnos::join(P.run, DN_T("channel")), g_pipe) || !write_atomic(dnos::join(P.run, DN_T("token")), g_token)) { LOG.line("FAILED", "the token's file"); return 5; }

    dnos::on_session_end(end_stop, end_wait);   // os.h (51, step 5b): the console's and the system's end
    std::thread acc(acceptor);
    check_at_start();   // section 97.3: the first trust and the install check, before the profile and any child (STARTING)

    Path cf = W(arg_after(av, "--children"));
    if (!cf.empty()) {   // SC-2 (section 24): the children from a file until the child contract is final
        string err;
        std::lock_guard<std::mutex> g(g_mu);
        if (!load_children(cf, err)) { LOG.line("FAILED", "the children's file: " + err); g_children.clear(); set_state(ES::DEGRADED, "the children's file: " + err); report_fault("engine.degraded", "children", "file"); }
    }
    {   // section 52: the children from the profile (this round: mt-node); a refused profile starts none, nor a check
        std::lock_guard<std::mutex> g(g_mu);   // that did not pass (section 97: CHECK)
        network_start();
        if (!g_profile_why.empty()) set_state(ES::DEGRADED, "the profile: " + g_profile_why);
        if (check_blocks()) set_state(ES::DEGRADED, check_what());
    }
    {
        std::lock_guard<std::mutex> g(g_mu);
        if (g_state == ES::STARTING) set_state(ES::READY);
    }
    std::thread(report_sender).detach();   // problems-spec 4: a minute after READY, then once an hour
    std::thread(update_loop).detach();     // section 42.4: a minute after READY, then every 30 minutes

    uint64_t next_rotate = mono_ms() + 3600 * 1000;
    while (!g_stop) {
        {
            std::unique_lock<std::mutex> g(g_mu);
            supervise();
            share_look(false);
            members_look();   // part 2: one member a run held
            heads_look();     // part 3: a head's start time, its idle time, the quotes' age
            pair_look();      // section 92 (P83): a pairing's node gone, its backstop, confirm's status
            leave_look();     // section 96.4 (P86): a join instead's move, 150 ms of it a turn
            devs_look();      // section 132 (P134): the owner's computers, as the node knows them
            frs_look();       // section 133 (P135): his friends, and the friend's code
            rc_look();        // section 135 (P137): a change of recovery words the node holds
            cr_look();        // section 138 (P140): a draft past its life; the source's mark while a page watches
            serve_look();     // section 147 (P146): whether the store's door should be open
            g_cv.wait_for(g, std::chrono::milliseconds(100), [] { return g_stop.load(); });
        }
        devs_stat_look();  // section 132.1 (P134): what this computer holds, for its owner's other computers
        serve_act();       // section 147 (P146): the store's door opened or closed (never under g_mu)
        md_later_look();   // E.15 (e): a file its reader kept, removed once free (the models' lock, never under g_mu)
        net_look();        // section 160 (P149): the node's file of the models' states, read every 2 s (never under g_mu)
        if (mono_ms() >= next_rotate) { rotate_logs(); next_rotate = mono_ms() + 3600 * 1000; }
    }

    g_serve.stop();   // section 147 (SV-I3): the store's door closed, its answers ended
    // STOPPING (2, the end): every child asked; none past 10 s
    {
        std::lock_guard<std::mutex> g(g_mu);
        set_state(ES::STOPPING);
        heads_at_stop();   // section 56: a turn waiting for its members ends stopped
        for (auto& c : g_children) if (c->proc.running()) ask_stop(*c, false);
        children_changed();
    }
    uint64_t hard = mono_ms() + scaled(10) + 2000;
    while (true) {
        bool any = false;
        {
            std::lock_guard<std::mutex> g(g_mu);
            for (auto& c : g_children) {
                int code = 0;
                if (c->proc.ended(code)) on_exit(*c, code);
                if (c->proc.running()) {
                    any = true;
                    if (mono_ms() >= c->stop_deadline) { LOG.line("KILL", c->name + ": it did not stop within 10 s"); c->proc.kill(); c->stop_deadline = mono_ms() + 1000; }
                }
            }
        }
        if (!any || mono_ms() > hard) break;
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }
    {
        std::lock_guard<std::mutex> g(g_mu);
        for (auto& c : g_children) { c->proc.kill(); c->proc.close(); }
        for (auto& c : g_children) if (c->feed && c->feed->t.joinable()) c->feed->t.join();   // their outputs' ends (section 52)
        for (auto& c : g_clients) c->close();
    }
    acc.join();
    std::this_thread::sleep_for(std::chrono::milliseconds(150));   // the clients' last words
    save_state(true);
    dnos::remove(dnos::join(P.run, DN_T("token")));
    dnos::remove(ctl_token_path());   // section 52: mt-node's control token, removed at the stop
    LOG.line("STOPPED", "clean");
    LOG.close();
    lock.close();
    { std::lock_guard<std::mutex> g(g_stopped_mu); g_stopped = true; }
    g_stopped_cv.notify_all();
    return 0;
}
