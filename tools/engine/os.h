// os.h: the engine's seam to its system (docs/program-spec.md 51; plan 10b's round M1). The core (dn_engine.cpp and
// its .inc files, tuf.h, fetch.h, part.h, history.h) asks its system only through these calls; each system has one
// body: os_win.inc on Windows (the code that was there, moved, not rewritten), os_linux.inc and os_mac.inc, which share
// os_posix.inc (section 74).
// Step 1a: the hashes and the random bytes; 1b the paths and the files; 2 the one HTTP client. The signatures, the
// channel, the children, the sensors and the start at sign-in follow in their steps (51's list).
#pragma once
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace dnos {

// ---- paths (step 1b): a path is the system's own string (UTF-16 on Windows, UTF-8 elsewhere); the core builds them with
// join() and DN_T("...") and never writes a separator or an L"" of its own
#ifdef _WIN32
using Path = std::wstring;
using Char = wchar_t;
#define DN_T(s) L##s
static const wchar_t SEP = L'\\';
#else
using Path = std::string;
using Char = char;
#define DN_T(s) s
static const char SEP = '/';
#endif
inline Path join(const Path& a, const Path& b) {
    if (a.empty()) return b;
    if (a.back() == SEP || a.back() == '/') return a + b;
    return a + SEP + b;
}
template <class... More> inline Path join(const Path& a, const Path& b, const More&... more) { return join(join(a, b), more...); }
Path from_utf8(const std::string& s);   // a path from UTF-8 (the protocol's and JSON's text)
std::string to_utf8(const Path& p);     // and back, for the logs and the pages

// ---- files (step 1b)
class File {   // one open file; closed when it goes
public:
    File() = default;
    ~File() { close(); }
    File(const File&) = delete;
    File& operator=(const File&) = delete;
    bool open_read(const Path& p);          // shared for reading by others
    bool open_write(const Path& p);         // created or emptied
    bool open_update(const Path& p);        // created when missing, kept when there
    bool open_new(const Path& p);           // created; refused when it is there already
    bool open_existing(const Path& p);      // read and written; refused when missing
    bool open_append(const Path& p);        // a log: created when missing, every write at its end, others may read it (5b)
    int64_t length();                      // the open file's size, -1 when unknown
    bool ok() const { return h_ != nullptr; }
    bool seek(uint64_t at);
    bool read(void* p, size_t n, size_t& got);   // fewer only at the end
    bool write(const void* p, size_t n);
    bool truncate(uint64_t n);              // the file's length n, the position there
    bool flush();                           // to the disk
    void close();
private:
    void* h_ = nullptr;
};
bool read_file(const Path& p, std::string& out, size_t cap = 64u << 20);   // false when missing, unreadable or past cap
bool write_whole(const Path& p, const std::string& data);   // a temporary beside it, flushed, then renamed: whole or not at all
bool rename_over(const Path& from, const Path& to);         // replaces to; on the same disk at once
bool remove(const Path& p);
bool remove_dir(const Path& p);                             // an empty folder (section 96, P86)
void mkdirs(const Path& dir);
bool exists(const Path& p);
int64_t size(const Path& p);                                // -1 when missing
uint64_t disk_free(const Path& p);                          // the free bytes of the disk that holds p (or its nearest parent)
bool hard_link(const Path& target, const Path& link);
bool copy_file(const Path& from, const Path& to);              // replaces to
Path parent(const Path& p);

// SHA-256 a piece at a time (the system's own implementation); raw() or hex() once, at the end
class Hash {
public:
    Hash();
    ~Hash();
    Hash(const Hash&) = delete;
    Hash& operator=(const Hash&) = delete;
    void add(const void* p, size_t n);
    std::string raw();   // the 32 bytes
    std::string hex();   // the same, 64 lowercase hex
private:
    // [[maybe_unused]]: Windows' handles, unused on macOS and Linux (clang's -Wunused-private-field: P82, the Mac's build)
    [[maybe_unused]] void* alg_ = nullptr;
    void* h_ = nullptr;
};
inline std::string sha256(const std::string& b) { Hash h; h.add(b.data(), b.size()); return h.raw(); }
inline std::string sha256_hex(const std::string& b) { Hash h; h.add(b.data(), b.size()); return h.hex(); }

// random bytes from the system's own generator; false when it gave none (the caller refuses, never goes on)
bool random(unsigned char* p, size_t n);

// ---- signatures and keys at rest (step 3)
// a TUF role's ECDSA P-256 / P-384 or RSA-PSS signature over msg, by the system; false for any other scheme, a key whose
// algorithm or size is not the scheme's, or a bad signature (Ed25519 is dn-sign.h's on every system)
bool verify_pubkey(const std::string& keytype, const std::string& scheme, const std::string& pem, const std::string& msg, const std::string& sig);
// program-spec 100: what of the system's libraries opened when the program runs could not be opened, "" when nothing:
// crypto for the hashes and the signatures (Linux's libcrypto), net for HTTP (Linux's libcurl); always "" on Windows
// and macOS, whose system libraries the program links
void sys_libs(std::string& crypto, std::string& net);
// a 32-byte seed as a key file's bytes, for File::open_new (section 29; E.9, link-security-spec 9e): SEALED in this
// system's protected form (Windows' 'D', Linux's 'S'), PLAIN where no keyring answers (Linux: 64 hex and a newline,
// decision 217, labelled by the engine), REFUSED when the system said no (nothing to write). The reading side is
// tools\mt-block\mt-id.h's load_key. The bytes of a PLAIN key are the secret: the caller wipes them. TPM (Linux, section
// 102, link-security-spec 9e.1): no keyring answers, and this computer's TPM sealed it ("DNK1" 'T'). note, when given,
// gets why a TPM that answered did not seal it (the key then PLAIN: 102.2), else nothing.
enum class Seal { SEALED, PLAIN, REFUSED, TPM };
Seal seal_key(const unsigned char seed[32], const char* label, std::string& bytes, std::string* note = nullptr);
void wipe(void* p, size_t n);   // cleared, and not dropped by the compiler

// ---- the children (step 4): each in a group that ends with the engine (runner-spec 3, P-I10)
class Pipe {   // the engine's end of a child's standard output or input (section 52, P35); closed when it goes
public:
    Pipe() = default;
    ~Pipe() { close(); }
    Pipe(const Pipe&) = delete;
    Pipe& operator=(const Pipe&) = delete;
    bool read(char* p, size_t n, size_t& got);   // some bytes, waiting for them; false (or got 0) at the end
    bool write(const char* p, size_t n);         // all of them; false once the child's end closed
    void close();
private:
    friend class Proc;
    [[maybe_unused]] void* h_ = nullptr;
    int fd_ = -1;
};
struct ProcIo {   // what a child gets beside its arguments (section 52, P35)
    const std::vector<std::string>* env = nullptr;   // its whole environment, "NAME=value" (UTF-8); nullptr: the engine's own
    std::unique_ptr<Pipe>* out = nullptr;   // given: its standard output to a pipe (here the engine's end); its errors to out
    std::unique_ptr<Pipe>* in = nullptr;    // given: its standard input from a pipe (here the engine's end); else the null device
};
class Proc {
public:
    Proc() = default;
    ~Proc() { close(); }
    Proc(const Proc&) = delete;
    Proc& operator=(const Proc&) = delete;
    // argv and cwd in UTF-8 (cwd empty: the engine's own), its output appended to out, its input empty; it runs only once
    // it is in its group. false, and why, when the system refused it or it could not be tied to the engine. With io's
    // env, argv[0] is the program's full path (no search) and the environment is exactly env's lines (RP-I1)
    bool start(const std::vector<std::string>& argv, const std::string& cwd, const Path& out, std::string& why, const ProcIo& io = ProcIo());
    bool running() const { return h_ != nullptr; }
    bool ended(int& code);     // true once, when it exited: its code read, its handles let go
    bool ask_stop();           // Ctrl+Break to its group (Windows); SIGTERM to its group (elsewhere)
    void kill();               // the whole group, at once
    unsigned long pid() const { return pid_; }
    void close();              // let go; what is left of the group ends with it
private:
    void* h_ = nullptr;
    [[maybe_unused]] void* job_ = nullptr;
    unsigned long pid_ = 0;
};
void net_init();                                                       // the sockets' start (Windows' WSAStartup), once
bool tcp_probe(const std::string& host, int port, uint64_t timeout_ms);   // a child's port answers
// section 52 (P35): one exchange with a child's loopback control port: connect, send, read until it closes or the
// time runs out; true when it connected and took the bytes (got: what came back). And a free loopback TCP port
bool tcp_talk(const std::string& host, int port, const std::string& send, std::string& got, uint64_t timeout_ms);
int free_loopback_port();                 // 0 when none could be had
// section 147 (P146): a loopback TCP door, for a holder's serve. 127.0.0.1 alone (SV-I2). A peer is the system's own
// number for one accepted connection, -1 none. One thread owns a door; each peer is read and written by one thread
class TcpDoor {
public:
    TcpDoor() = default;
    ~TcpDoor() { close(); }
    TcpDoor(const TcpDoor&) = delete;
    TcpDoor& operator=(const TcpDoor&) = delete;
    bool open(int port);                      // 127.0.0.1:port (0: any free one); false when it could not be had
    int port() const { return port_; }        // the port it listens on, 0 while closed
    intptr_t accept(uint64_t timeout_ms);     // the next peer; -1 when none came in that time
    void close();
private:
    intptr_t s_ = -1;
    int port_ = 0;
};
int tcp_read(intptr_t peer, char* p, size_t n, uint64_t timeout_ms);          // the bytes read; 0: it closed; -1: an error; -2: none in that time
int tcp_send(intptr_t peer, const char* p, size_t n, uint64_t timeout_ms);    // the bytes it took, one at least; -1: it ended; -2: none in that time
void tcp_close(intptr_t peer);                                                // what was written is sent, then let go

// ---- the channel (step 4): a name only this user may open; bytes here, the lines are the engine's
std::string user_id();                                   // the user's SID (Windows), uid (elsewhere); "" when unknown
std::string channel_name(const std::string& tag);        // \\.\pipe\DeepNile-engine-<tag>; a socket's path elsewhere
class Listener;
class Conn {
public:
    Conn() = default;
    ~Conn() { close(); }
    Conn(const Conn&) = delete;
    Conn& operator=(const Conn&) = delete;
    bool read(char* p, size_t n, size_t& got);   // some bytes, waiting for them; false or got 0 when it ended
    bool write(const char* p, size_t n);         // all of them; false when it ended
    void cancel();                               // from another thread: what is under way ends
    void close();                                // the last bytes flushed, then let go
private:
    friend class Listener;
    void* h_ = nullptr;
    [[maybe_unused]] void* rev_ = nullptr;                        // Windows' events, one a direction (the reader's and the writer's threads)
    [[maybe_unused]] void* wev_ = nullptr;
    int fd_ = -1;
};
class Listener {
public:
    Listener() = default;
    ~Listener() { close(); }
    Listener(const Listener&) = delete;
    Listener& operator=(const Listener&) = delete;
    // the name's first instance, this user alone; instances: how many may wait at once. 0 when done; 1 the access list
    // could not be made; 2 the name is held by another program; 3 another failure; err the system's code
    int open(const std::string& name, int instances, unsigned long& err);
    std::unique_ptr<Conn> accept(const std::atomic<bool>& stop);   // the next client; nullptr once stop is set
    void close();
private:
    std::string name_;
    int instances_ = 1;
    [[maybe_unused]] void* first_ = nullptr;
    [[maybe_unused]] void* sd_ = nullptr;
    int fd_ = -1;
};

// ---- the system's readings and the start at sign-in (step 5)
struct Power { bool known = false, on_battery = false; int battery_pct = -1; };
Power power();
bool idle_seconds(double& s);             // since the last keyboard or mouse input; false when unknown
bool full_screen(bool& on);               // a full-screen program, a presentation, "do not disturb"; false when unknown
int local_minutes();                      // the owner's clock: minutes since local midnight
std::string local_date();                 // YYYY-MM-DD, local
struct Card { std::string name, driver; uint64_t own_bytes = 0; bool free_known = false; uint64_t free_bytes = 0;
              bool unified = false;      // unified: the card's memory is the computer's (every Apple chip: section 74)
              unsigned vendor = 0; };    // the PCI vendor id, 0 unknown (program-spec 97.5a: 0x10de takes the card's set)
std::vector<Card> cards();                // the hardware adapters, in the system's order (no software one)
struct Memory { uint64_t total = 0, free = 0; };
Memory memory();
double pages_out_per_s();                 // section 66 (PW-E1): the pages the system writes out a second; -1 unknown (the first call 0)
struct Disk { bool known = false; uint64_t free = 0, total = 0; };
Disk disk(const Path& p);                 // the disk holding p: what this user may use, and its size
struct OsVersion { unsigned major = 0, minor = 0, build = 0; };
OsVersion os_version();
std::string os_text();                    // the diagnostics' [system] line: "Windows 10.0 build 26200" (M5a)
const char* system_id();                  // "windows", "linux", "macos": the release profile's names (P35)
std::string os_report();                  // the problem reports' `os` (problems-spec 3): "windows 10.0.26200" (M5a)
std::string computer_name();              // section 92.2 (P83): what the owner calls this computer, as the system has it
std::string system_name();                // section 92.1 (P83): the system as people say it: "Windows 11", "macOS 26.6", "Ubuntu 24.04"
// section 92.2 (P83): a name as the owner is shown it: control bytes and broken UTF-8 left out, spaces trimmed, at most
// cap bytes cut at a character's boundary; empty becomes `none`. The same on every system.
inline std::string name_fit(const std::string& in, size_t cap, const char* none) {
    std::string o;
    for (size_t i = 0; i < in.size();) {
        const unsigned char c = (unsigned char)in[i];
        const size_t n = c < 0x80 ? 1 : (c >> 5) == 6 ? 2 : (c >> 4) == 14 ? 3 : (c >> 3) == 30 ? 4 : 0;
        bool ok = n > 0 && i + n <= in.size();
        for (size_t k = 1; ok && k < n; k++) ok = ((unsigned char)in[i + k] >> 6) == 2;
        if (ok && n == 2 && c < 0xC2) ok = false;   // an overlong form
        if (ok && n == 3) { const unsigned char d = (unsigned char)in[i + 1]; if ((c == 0xE0 && d < 0xA0) || (c == 0xED && d >= 0xA0)) ok = false; }   // overlong; a surrogate
        if (ok && n == 4) { const unsigned char d = (unsigned char)in[i + 1]; if ((c == 0xF0 && d < 0x90) || c > 0xF4 || (c == 0xF4 && d >= 0x90)) ok = false; }
        if (!ok || (n == 1 && (c < 0x20 || c == 0x7f))) { i++; continue; }
        if (o.size() + n > cap) break;
        o.append(in, i, n); i += n;
    }
    const size_t a = o.find_first_not_of(' '), b = o.find_last_not_of(' ');
    o = a == std::string::npos ? std::string() : o.substr(a, b - a + 1);
    return o.empty() ? std::string(none) : o;
}
bool cards_read();                        // false where this system's cards are not read yet (Linux until M5's readings)
std::string arch();                       // "x64" or "arm64"
std::string processor();                  // its name ("" when unknown)
unsigned logical_processors();
std::string internet();                   // "yes", "no", "unknown": the system's own view, nothing sent
Path self_path();                         // the running program's own file
Path frame_name();                        // the frame's file name beside the engine (dn-shell.exe on Windows; M5a)
Path release_files(const Path& bin);      // the folder of the release's profile.json and release.txt: bin itself, or a
                                          // Mac bundle's Contents/Resources (codesign seals Contents/MacOS as code: 74)
Path data_root();                         // the user's folder for programs' data (the engine adds DeepNile)
Path home();                              // the user's home folder ("" when unknown)
std::vector<std::string> autostart_entries(const Path& program);   // this user's entries that start program
bool autostart_on(const std::string& entry);                       // the system's own switch for it
bool autostart_set(const std::string& entry, bool on);

// ---- the clocks, the folders, the lock, the process and its end (step 5b)
uint64_t mono_ms();                       // a clock that never goes back, in ms (its zero is the system's)
double unix_now();                        // UTC now, seconds since 1970, to the system's own precision
struct Utc { int year = 1970, month = 1, day = 1, hour = 0, minute = 0, second = 0, ms = 0; };
inline Utc utc_parts(double unix_s) {     // the UTC calendar of a time (arithmetic only: the same on every system)
    int64_t t = (int64_t)(unix_s * 1000.0); if (unix_s * 1000.0 < (double)t) t--;   // floor, also before 1970
    int64_t days = t / 86400000, rem = t % 86400000; if (rem < 0) { rem += 86400000; days--; }
    Utc u; u.ms = (int)(rem % 1000); rem /= 1000; u.second = (int)(rem % 60); rem /= 60; u.minute = (int)(rem % 60); u.hour = (int)(rem / 60);
    int64_t z = days + 719468, era = (z >= 0 ? z : z - 146096) / 146097, doe = z - era * 146097;   // days to a civil date
    int64_t yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365, doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    u.day = (int)(doy - (153 * mp + 2) / 5 + 1); u.month = (int)(mp < 10 ? mp + 3 : mp - 9); u.year = (int)(yoe + era * 400 + (u.month <= 2));
    return u;
}
double next_local_midnight();             // the owner's next local 00:00, as UTC seconds since 1970 (the system's time zone)
struct Entry { Path name; bool dir = false; uint64_t size = 0; double mtime = 0; };   // mtime: UTC seconds since 1970
std::vector<Entry> list_dir(const Path& dir);   // its entries but "." and ".."; empty when it is missing
bool make_dir(const Path& dir);           // made, or there already
Path full_path(const Path& p);            // absolute, "." and ".." resolved; "" when it cannot be
bool is_full(const Path& p);              // a full path (a drive or a share on Windows, from / elsewhere), not a relative one
class Lock {   // the data folder's lock (section 3): one holder at a time, let go when the holder ends however it ends
public:
    Lock() = default;
    ~Lock() { close(); }
    Lock(const Lock&) = delete;
    Lock& operator=(const Lock&) = delete;
    int hold(const Path& p);              // 0 held; 1 another program holds it; 2 it cannot be opened
    bool write(const std::string& text);  // the lock file's text replaced (the holder's pid)
    void close();
private:
    [[maybe_unused]] void* h_ = nullptr;
    int fd_ = -1;
};
unsigned long pid();                      // this process's id
std::vector<std::string> args(int argc, char** argv);   // the program's arguments in UTF-8, argv[0] first
void console_utf8();                      // the console shows UTF-8 (Windows' code page; elsewhere it already does)
// the system's end of the session: sign-out, shutdown, the console closed, Ctrl+C, Ctrl+Break (Windows); SIGTERM,
// SIGINT, SIGHUP (elsewhere). stop(why) is called on the system's thread, then wait(ms) holds that thread until the
// engine says it has stopped (at most ms) where the system would end the process on return
void on_session_end(void (*stop)(const char* why), void (*wait)(unsigned ms));
bool parse_ipv6(const std::string& text, unsigned char out[16]);   // the system's own reading of an IPv6 address
// section 90.5 (round P79): the removal's identity switch, before the frame removes the keys folder: the items a key
// file names outside the data folder (Linux's Secret Service items of 'S' files) cleared. True when none is left; said:
// one line of what was done
bool forget_sealed(const Path& keys_dir, std::string& said);
bool release_form(std::string& dir, std::string& ext);   // this system's program release in the update repository (42.1):
                                                         // "windows/", ".msi"; false where none is made yet
// section 97 (round P89), the install check's three calls. bin_form: this system's form in the release's `bin` targets
// (97.1: "windows", "macos-arm64", "linux-x86_64" or "linux-aarch64"; "" where none is made). file_stamp: a file's size,
// its last write's time and the file's own id (Windows: the volume's serial and the file's index; elsewhere st_dev and
// st_ino), the time and the id as text, compared whole; false when it is missing or not a file. place_file: a file of
// {bin} put in place through a temporary name and a rename, keeping the mode of the one it replaces (a program stays
// runnable; 0755 where none was); false, the old file whole and no temporary left, when anything fails (F07)
const char* bin_form();
bool file_stamp(const Path& p, uint64_t& size, std::string& time, std::string& id);
bool place_file(const Path& p, const std::string& bytes);
// section 99.5 (round P99), the check of a package: temp_root, the system's temporary folder ($TMPDIR, else /tmp; on
// Windows its own), no separator at its end; read_stdin, the standard input's bytes as they are (binary), until its end
// or past cap (cap + 1 bytes or more: the caller's refusal); false when it could not be read
Path temp_root();
bool read_stdin(std::string& out, size_t cap);
// this system's own selftest lines (the engine's --selftest adds them): check(ok, what) for each
void os_selftest(void (*check)(bool ok, const char* what));
// P158: the engine runs with --test (set once by main, before any thread); a system's test switches are read only then
inline bool& test_on() { static bool on = false; return on; }

// ---- http (step 2): one client; every request the engine makes goes through it (OS-I3). Each caller keeps its own
// rules above it: the hosts it may ask, its redirects, its two addresses. The limits' defaults are 42.1's rule 1 (P34).
struct Limits { int resolve_ms = 5000, connect_ms = 5000, io_ms = 15000; };
struct UrlParts { bool https = false; std::string host; int port = 0; std::string path; };   // path with its query
bool url_parts(const std::string& url, UrlParts& u);   // http and https only; the host in lower case
class Http {   // one request; the system's own TLS, certificate check and proxy
public:
    Http() = default;
    ~Http() { close(); }
    Http(const Http&) = delete;
    Http& operator=(const Http&) = delete;
    // false when no answer came at all (no network, no such name, no connect, TLS refused, a time limit, cancelled).
    // follow: the system follows redirects itself (the updates'); without it a redirect is the answer (the others')
    bool send(const char* method, const std::string& url, const std::string& headers, const std::string& body,
              const Limits& lim, bool follow, const char* agent = "DeepNile");
    int status() const { return status_; }
    std::string header(const char* name);       // one header of the answer, "" when it has none
    bool date(int64_t& unix_s);                 // the answer's Date, in seconds since 1970
    bool read(void* p, size_t n, size_t& got);  // the body: up to n bytes, fewer only at its end (got 0 there); false when dropped
    void cancel();                              // from another thread: the request under way ends as no answer
    void close();
private:
    void* s_ = nullptr;
    void* c_ = nullptr;
    std::atomic<void*> r_{nullptr};
    int status_ = 0;
};

}   // namespace dnos

#ifdef _WIN32
#include "os_win.inc"
#elif defined(__linux__)
#include "os_linux.inc"   // plan 10b's M5, begun early (51, "Linux's body")
#elif defined(__APPLE__)
#include "os_mac.inc"     // plan 10b's M2 (section 74): Objective-C++, build-mac.sh
#endif
