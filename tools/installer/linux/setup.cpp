// DeepNile-Setup-<version>-x86_64.run (docs/program-spec.md 90.1-90.2; round P79): the one file a Linux user downloads.
// An ELF program with its payload after it: it checks the payload's SHA-256, checks that the window can be drawn
// (GTK 4 and WebKitGTK 6.0) and that the engine's libcurl and OpenSSL are there (program-spec 100), writes the payload
// into a folder of its own (0700) and runs the frame from there as the
// installer (our window); when the frame has ended the folder goes. It has no window of its own and never runs a
// package manager or anything as root (IL-I1).
//   the file:    ELF | payload | SHA-256 of the payload (32 bytes) | payload length (u64, little end) | "DNPKLEND" (8)
//   the payload: "DNPKL1" | count (u32) | per file: path length (u16) | path (UTF-8, '/' between folders) |
//                mode (u32: 0644 or 0755) | size (u64) | zlib stream length (u64) | the file's bytes, zlib-compressed
//   its files: program/... (the program as it is installed, whose dn-shell and ui/ also run the setup) and setup.json
//   ({"version","size"}, written by the build)
// Test switches (with --test only, as the frame's): --setup-test-libs NAME,NAME|NAME (the libraries step 2 opens; '|'
// between names any one of which will do) and
// --setup-test-free-mb N (passed to the frame, as Windows' setup passes it) and --setup-test-sandbox apparmor|off
// (program-spec 105.1: passed to the frame as --test-sandbox X --test-sandbox-answer close).
// --setup-test-ways (step 2's ways taken under --test: dialog, else notification, program-spec 117.1) and
// --setup-test-text WORDS (added to a message's text: IL24's quoting).
// The exit code is the frame's when it ran: 5 is WebKit's sandbox refused here, its message shown by the frame (105.2).
// The update's mode (program-spec 91.4, round P80): F --unpack DIR checks the payload (step 1) and writes its files into
// DIR (step 3; DIR made here, 0700, and not there before), then ends with 0; no window's libraries are opened and no
// message is shown (standard error only): the frame's update runner installs what it finds there. Any failure: the
// steps' own exit (2 the file, 4 the folder), DIR removed.
// The frame is told this file's own path (--setup-file, the real path of /proc/self/exe): it keeps a copy for the first
// update's rollback (91.2).
//   g++ -std=c++17 -O2 -Wall -Wextra setup.cpp -lz -ldl -o dn-setup   (build.sh)
#include <dlfcn.h>
#include <fcntl.h>
#include <spawn.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include <zlib.h>
#include <algorithm>
#include <cerrno>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <string>
#include <vector>

extern char** environ;
using std::string;

#define SETUP_VERSION "5"   // 5: step 2's message by notification where no dialog is there, --setup-test-ways and --setup-test-text (program-spec 117, round P114); 4: step 4 waits for the frame's own processes (program-spec 116, round P113); 3: --setup-test-sandbox (program-spec 105.1, round P103d); 2: step 2 also opens libcurl
                            // and a libcrypto (program-spec 100, round P99b)

// ---- SHA-256 (FIPS 180-4), the payload's check; its own vector in --selftest
namespace sha {
static const uint32_t K[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
    0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
    0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08,
    0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
static inline uint32_t ror(uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }
static void block(uint32_t h[8], const unsigned char* p) {
    uint32_t w[64];
    for (int i = 0; i < 16; i++) w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = ror(w[i - 15], 7) ^ ror(w[i - 15], 18) ^ (w[i - 15] >> 3), s1 = ror(w[i - 2], 17) ^ ror(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], k = h[7];
    for (int i = 0; i < 64; i++) {
        uint32_t t1 = k + (ror(e, 6) ^ ror(e, 11) ^ ror(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i];
        uint32_t t2 = (ror(a, 2) ^ ror(a, 13) ^ ror(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        k = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += k;
}
static void digest(const unsigned char* p, size_t n, unsigned char out[32]) {
    uint32_t h[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    size_t i = 0;
    for (; i + 64 <= n; i += 64) block(h, p + i);
    unsigned char t[128] = {0};
    size_t r = n - i;
    memcpy(t, p + i, r);
    t[r] = 0x80;
    size_t len = r < 56 ? 64 : 128;
    uint64_t bits = (uint64_t)n * 8;
    for (int j = 0; j < 8; j++) t[len - 1 - j] = (unsigned char)(bits >> (8 * j));
    block(h, t);
    if (len == 128) block(h, t + 64);
    for (int j = 0; j < 8; j++) { out[4 * j] = h[j] >> 24; out[4 * j + 1] = h[j] >> 16; out[4 * j + 2] = h[j] >> 8; out[4 * j + 3] = h[j]; }
}
static string hex(const unsigned char* d) { static const char* x = "0123456789abcdef"; string s; for (int i = 0; i < 32; i++) { s += x[d[i] >> 4]; s += x[d[i] & 15]; } return s; }
}   // namespace sha

static string arg_after(int argc, char** argv, const char* n) { for (int i = 1; i + 1 < argc; i++) if (!strcmp(argv[i], n)) return argv[i + 1]; return ""; }
static bool has_arg(int argc, char** argv, const char* n) { for (int i = 1; i < argc; i++) if (!strcmp(argv[i], n)) return true; return false; }
static bool read_all(const string& p, string& out) {
    int f = open(p.c_str(), O_RDONLY | O_CLOEXEC);
    if (f < 0) return false;
    struct stat st;
    if (fstat(f, &st) != 0) { close(f); return false; }
    out.resize((size_t)st.st_size);
    size_t got = 0;
    while (got < out.size()) { ssize_t r = read(f, &out[got], out.size() - got); if (r <= 0) break; got += (size_t)r; }
    close(f);
    return got == out.size();
}
static bool write_all(const string& p, const string& d, mode_t mode) {
    int f = open(p.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, mode);
    if (f < 0) return false;
    size_t put = 0;
    while (put < d.size()) { ssize_t w = write(f, d.data() + put, d.size() - put); if (w <= 0) break; put += (size_t)w; }
    bool ok = put == d.size() && fchmod(f, mode) == 0;
    return close(f) == 0 && ok;
}
static void remove_tree(const string& p) {   // never follows a link: a link is removed as a link
    struct stat st;
    if (lstat(p.c_str(), &st) != 0) return;
    if (S_ISDIR(st.st_mode)) {
        if (DIR* d = opendir(p.c_str())) {
            while (dirent* e = readdir(d)) if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) remove_tree(p + "/" + e->d_name);
            closedir(d);
        }
        rmdir(p.c_str());
    } else unlink(p.c_str());
}
// 116.1: how many processes the frame left in this program's session still run. The kernel hands this program the
// frame's orphans (a subreaper), so they are its children; one that began a session of its own is not the frame's (the
// installed program the frame hands over to, 90.4). Zombies are reaped here and not counted
static int frame_children_left() {
    while (waitpid(-1, nullptr, WNOHANG) > 0) {}
    const long me = (long)getpid(), sid = (long)getsid(0);
    int n = 0;
    DIR* d = opendir("/proc");
    if (!d) return 0;
    while (dirent* e = readdir(d)) {
        if (e->d_name[0] < '1' || e->d_name[0] > '9') continue;
        char b[1024];                                              // /proc's files say size 0: read to the end
        int fd = open((string("/proc/") + e->d_name + "/stat").c_str(), O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;
        ssize_t got = read(fd, b, sizeof b - 1);
        close(fd);
        if (got <= 0) continue;
        b[got] = 0;
        const char* r = strrchr(b, ')');                           // the name may hold spaces and brackets
        char st = 0; long pp = 0, pg = 0, se = 0;
        if (!r || sscanf(r + 1, " %c %ld %ld %ld", &st, &pp, &pg, &se) != 4) continue;
        if (pp == me && se == sid && st != 'Z' && st != 'X') n++;
    }
    closedir(d);
    return n;
}

// the one plain message, when nothing of ours can be drawn (90.2 steps 1-2): the desktop's own dialog tool if there is
// one, else a notification, and always standard error
static bool on_path(const char* name) {
    const char* path = getenv("PATH");
    string s = path ? path : "/usr/bin:/bin";
    size_t i = 0;
    while (i <= s.size()) {
        size_t j = s.find(':', i); if (j == string::npos) j = s.size();
        string d = s.substr(i, j - i);
        if (!d.empty() && access((d + "/" + name).c_str(), X_OK) == 0) return true;
        i = j + 1;
    }
    return false;
}
// runs a program with its output thrown away; its exit code, or -1 when it could not run or did not exit
static int run_quiet(std::vector<string> a) {
    std::vector<char*> v; for (auto& s : a) v.push_back(&s[0]); v.push_back(nullptr);
    pid_t pid;
    int code = -1;
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addopen(&fa, 1, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
    if (posix_spawnp(&pid, v[0], &fa, nullptr, v.data(), environ) == 0) {
        int st;
        if (waitpid(pid, &st, 0) == pid && WIFEXITED(st)) code = WEXITSTATUS(st);
    }
    posix_spawn_file_actions_destroy(&fa);
    return code;
}
// GVariant's text for a string, as gdbus reads each argument: single quotes, a quote and a backslash escaped
static string gv_str(const string& s) {
    string o = "'";
    for (char c : s) { if (c == '\'' || c == '\\') o += '\\'; o += c; }
    return o + "'";
}
static bool g_ways = false;      // --setup-test-ways (with --test): the ways below taken under --test (117.4's IL24)
static string g_text_more;       // --setup-test-text WORDS (with --test): added to a message's text (IL24's quoting)
// the one message step 2 (and the setup's other failures) may show (program-spec 90.2, as amended by 117.1): always on
// standard error; where a display is there, the first dialog on PATH (zenity, else kdialog), whatever it exits with,
// else the first notification that is shown (notify-send, else systemd's busctl, else GLib's gdbus: COSMIC has none of
// the first three, P112), critical and never expiring, so a command to type stays until the person closes it. Every
// text begins with a word, never '-' (NM-I3: the tools would read it as an option)
static int message(const string& said, int code, bool quiet) {
    const string text = g_text_more.empty() ? said : said + " " + g_text_more;
    fprintf(stderr, "DeepNile: %s\n", text.c_str());
    if ((!quiet || g_ways) && (getenv("DISPLAY") || getenv("WAYLAND_DISPLAY"))) {   // quiet: a test's, the update's
        if (on_path("zenity")) run_quiet({"zenity", "--error", "--title=DeepNile", "--no-markup", "--text=" + text});
        else if (on_path("kdialog")) run_quiet({"kdialog", "--title", "DeepNile", "--error", text});
        else {
            const string bus = "org.freedesktop.Notifications", obj = "/org/freedesktop/Notifications";
            bool shown = on_path("notify-send") && run_quiet({"notify-send", "-u", "critical", "DeepNile", text}) == 0;
            if (!shown && on_path("busctl"))
                shown = run_quiet({"busctl", "--user", "--timeout=10", "call", bus, obj, bus, "Notify", "susssasa{sv}i",
                                   "DeepNile", "0", "", "DeepNile", text, "0", "1", "urgency", "y", "2", "0"}) == 0;
            if (!shown && on_path("gdbus"))
                run_quiet({"gdbus", "call", "--session", "--timeout", "10", "--dest", bus, "--object-path", obj, "--method",
                           bus + ".Notify", gv_str("DeepNile"), "0", gv_str(""), gv_str("DeepNile"), gv_str(text), "[]",
                           "{'urgency': <byte 2>}", "0"});
        }
    }
    return code;
}
// the package that holds WebKitGTK 6.0 on this system (os-release's ID and ID_LIKE)
static string webkit_package() {
    string t; read_all("/etc/os-release", t);
    auto field = [&](const char* k) { string key = string("\n") + k + "="; string s = "\n" + t; size_t i = s.find(key); if (i == string::npos) return string(); i += key.size(); size_t j = s.find('\n', i); string v = s.substr(i, j - i); if (!v.empty() && v[0] == '"') v = v.substr(1, v.size() - 2); return v; };
    string ids = " " + field("ID") + " " + field("ID_LIKE") + " ";
    if (ids.find(" fedora ") != string::npos || ids.find(" rhel ") != string::npos) return "sudo dnf install webkitgtk6.0";
    if (ids.find(" arch ") != string::npos) return "sudo pacman -S webkitgtk-6.0";
    if (ids.find(" debian ") != string::npos || ids.find(" ubuntu ") != string::npos) return "sudo apt install libwebkitgtk-6.0-4";
    return "the package of WebKitGTK 6.0 for your system";
}
// the package that brings libcurl and the OpenSSL it uses (program-spec 100): curl's, whose name is the same on every
// release of each family (libcurl's own package changed its name with Debian's 64-bit time)
static string curl_package() {
    string t; read_all("/etc/os-release", t);
    string s = "\n" + t, ids;
    for (const char* k : {"ID", "ID_LIKE"}) {
        string key = string("\n") + k + "="; size_t i = s.find(key);
        if (i == string::npos) continue;
        i += key.size(); string v = s.substr(i, s.find('\n', i) - i);
        if (!v.empty() && v[0] == '"') v = v.substr(1, v.size() - 2);
        ids += " " + v;
    }
    ids += " ";
    if (ids.find(" fedora ") != string::npos || ids.find(" rhel ") != string::npos) return "sudo dnf install curl";
    if (ids.find(" arch ") != string::npos) return "sudo pacman -S curl";
    if (ids.find(" debian ") != string::npos || ids.find(" ubuntu ") != string::npos) return "sudo apt install curl";
    return "the packages of libcurl and OpenSSL for your system";
}

static int selftest() {
    unsigned char d[32];
    sha::digest((const unsigned char*)"abc", 3, d);
    bool a = sha::hex(d) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
    string m(1000000, 'a');
    sha::digest((const unsigned char*)m.data(), m.size(), d);
    bool b = sha::hex(d) == "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0";
    sha::digest((const unsigned char*)"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq", 56, d);
    bool c = sha::hex(d) == "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1";
    printf("%s   setup's SHA-256 (FIPS 180-4's vectors: abc, a million a, the 56 bytes)\n", a && b && c ? "ok" : "FAIL");
    printf("dn-setup %s, zlib %s\n", SETUP_VERSION, zlibVersion());
    return a && b && c ? 0 : 1;
}

int main(int argc, char** argv) {
    if (has_arg(argc, argv, "--selftest")) return selftest();
    bool test = has_arg(argc, argv, "--test");
    string libs = arg_after(argc, argv, "--setup-test-libs"), free_mb = arg_after(argc, argv, "--setup-test-free-mb");
    string sandbox = arg_after(argc, argv, "--setup-test-sandbox");
    bool ways = has_arg(argc, argv, "--setup-test-ways");
    string more = arg_after(argc, argv, "--setup-test-text");
    if (!test && (!libs.empty() || !free_mb.empty() || !sandbox.empty() || ways || has_arg(argc, argv, "--setup-test-text")))
        return message("a test switch needs --test", 1, false);
    g_ways = ways;
    g_text_more = more;
    if (!sandbox.empty() && sandbox != "apparmor" && sandbox != "off") return message("--setup-test-sandbox is apparmor or off", 1, true);
    string unpack = arg_after(argc, argv, "--unpack");   // 91.4: the update runner's
    if (has_arg(argc, argv, "--unpack") && (unpack.empty() || unpack[0] != '/')) return message("--unpack needs a full path", 1, true);
    bool quiet = test || !unpack.empty();                // a message to standard error alone
    signal(SIGPIPE, SIG_IGN);

    // step 1: the payload, by its trailer, checked whole before anything is written
    const string broken = "This DeepNile setup file is incomplete or damaged. Download it again.";
    string self;
    if (!read_all("/proc/self/exe", self) || self.size() < 48) return message(broken, 2, quiet);
    const char* end = self.data() + self.size();
    if (memcmp(end - 8, "DNPKLEND", 8) != 0) return message(broken, 2, quiet);
    uint64_t plen; memcpy(&plen, end - 16, 8);
    if (plen + 48 > self.size()) return message(broken, 2, quiet);
    const unsigned char* want = (const unsigned char*)end - 48;
    const unsigned char* p = (const unsigned char*)end - 48 - plen;
    unsigned char got[32];
    sha::digest(p, (size_t)plen, got);
    if (memcmp(got, want, 32) != 0 || plen < 10 || memcmp(p, "DNPKL1", 6) != 0) return message(broken, 2, quiet);

    // step 2: the window's libraries (the frame's own: section 75), then libcurl and an OpenSSL's libcrypto, which the
    // engine opens when it runs (100); each entry one library, or a few separated by '|', any one of which will do. The
    // update's unpacking opens none
    std::vector<string> need = {"libgtk-4.so.1", "libwebkitgtk-6.0.so.4", "libcurl.so.4", "libcrypto.so.4|libcrypto.so.3"};
    if (!unpack.empty()) need.clear();
    if (!libs.empty()) { need.clear(); size_t i = 0; while (i <= libs.size()) { size_t j = libs.find(',', i); if (j == string::npos) j = libs.size(); if (j > i) need.push_back(libs.substr(i, j - i)); i = j + 1; } }
    for (auto& l : need) {
        bool found = false;
        string said;   // "A", "A or B", "A, B or C"
        size_t i = 0, n = 0, alts = (size_t)std::count(l.begin(), l.end(), '|') + 1;
        while (i <= l.size() && !found) {
            size_t j = l.find('|', i); if (j == string::npos) j = l.size();
            string one = l.substr(i, j - i);
            said += (n == 0 ? "" : n + 1 == alts ? " or " : ", ") + one; n++;
            if (!one.empty()) if (void* h = dlopen(one.c_str(), RTLD_LAZY | RTLD_LOCAL)) { dlclose(h); found = true; }
            i = j + 1;
        }
        if (found) continue;
        if (l.compare(0, 7, "libcurl") == 0 || l.compare(0, 9, "libcrypto") == 0 || l.compare(0, 6, "libssl") == 0)
            return message("DeepNile needs libcurl and OpenSSL, which this system does not have (" + said + "). Install them with: " + curl_package() + ". Then run this file again.", 3, quiet);
        return message("DeepNile needs GTK 4 and WebKitGTK 6.0, which this system does not have (" + said + "). Install them with: " + webkit_package() + ". Then run this file again.", 3, quiet);
    }

    // step 3: the files, into a folder of the setup's own (or the update runner's DIR, made here)
    string dir;
    if (!unpack.empty()) {
        if (mkdir(unpack.c_str(), 0700) != 0) return message("the folder to unpack into could not be made (" + string(strerror(errno)) + ")", 4, quiet);
        dir = unpack;
    } else {
        const char* rt = getenv("XDG_RUNTIME_DIR");
        struct stat rst;
        string base = (rt && *rt == '/' && stat(rt, &rst) == 0 && S_ISDIR(rst.st_mode) && rst.st_uid == getuid() && access(rt, W_OK) == 0) ? rt : "/tmp";
        string tpl = base + "/DeepNile-setup-XXXXXX";
        std::vector<char> tb(tpl.begin(), tpl.end()); tb.push_back(0);
        if (!mkdtemp(tb.data())) return message("DeepNile's setup could not make its temporary folder.", 4, quiet);
        dir = tb.data();
    }
    chmod(dir.c_str(), 0700);
    size_t at = 6, n = (size_t)plen;
    uint32_t count; memcpy(&count, p + at, 4); at += 4;
    string info;
    for (uint32_t i = 0; i < count; i++) {
        if (at + 2 > n) { remove_tree(dir); return message(broken, 2, quiet); }
        uint16_t ln; memcpy(&ln, p + at, 2); at += 2;
        if (at + ln + 20 > n) { remove_tree(dir); return message(broken, 2, quiet); }
        string rel((const char*)p + at, ln); at += ln;
        uint32_t mode; memcpy(&mode, p + at, 4); at += 4;
        uint64_t sz, zl; memcpy(&sz, p + at, 8); at += 8; memcpy(&zl, p + at, 8); at += 8;
        bool bad = rel.empty() || rel[0] == '/' || rel.size() > 255 * 4 || zl > n - at || sz > (1ull << 31) || (mode != 0644 && mode != 0755);
        for (size_t s = 0; !bad && s <= rel.size();) {   // each part: not empty, not "." or "..", at most 255 bytes
            size_t e = rel.find('/', s); if (e == string::npos) e = rel.size();
            string part = rel.substr(s, e - s);
            if (part.empty() || part == "." || part == ".." || part.size() > 255) bad = true;
            s = e + 1;
        }
        if (bad) { remove_tree(dir); return message(broken, 2, quiet); }
        string body((size_t)sz, '\0');
        uLongf out = (uLongf)sz;
        if (uncompress((Bytef*)&body[0], &out, p + at, (uLong)zl) != Z_OK || out != sz) { remove_tree(dir); return message(broken, 2, quiet); }
        at += (size_t)zl;
        if (rel == "setup.json") info = body;
        string path = dir + "/" + rel;
        for (size_t s = dir.size() + 1; s < path.size(); s++) if (path[s] == '/') mkdir(path.substr(0, s).c_str(), 0755);
        if (!write_all(path, body, mode)) { remove_tree(dir); return message("DeepNile's setup could not write to its temporary folder.", 4, quiet); }
    }
    auto field = [&](const char* k) -> string {   // setup.json, written by the build: read plainly
        string key = string("\"") + k + "\":";
        size_t i = info.find(key); if (i == string::npos) return "";
        i += key.size(); while (i < info.size() && info[i] == ' ') i++;
        if (i < info.size() && info[i] == '"') { size_t j = info.find('"', i + 1); return info.substr(i + 1, j - i - 1); }
        size_t j = i; while (j < info.size() && isdigit((unsigned char)info[j])) j++;
        return info.substr(i, j - i);
    };
    string version = field("version"), size = field("size");
    if (version.empty() || size.empty() || access((dir + "/program/dn-shell").c_str(), X_OK) != 0) { remove_tree(dir); return message(broken, 2, quiet); }
    if (!unpack.empty()) return 0;                       // 91.4: the runner takes it from here

    char me[4097]; ssize_t ml = readlink("/proc/self/exe", me, sizeof me - 1);   // 91.2: this file, for the frame to keep

    // step 4: the frame as the installer, from there; the folder goes when it has ended
    std::vector<string> a = {dir + "/program/dn-shell", "--setup", dir + "/program", "--setup-version", version, "--setup-size", size,
                             "--ui", dir + "/program/ui", "--data", dir + "/data"};
    if (test) a.push_back("--test");
    if (!free_mb.empty()) { a.push_back("--setup-test-free-mb"); a.push_back(free_mb); }
    if (!sandbox.empty()) for (const char* w : {"--test-sandbox", sandbox.c_str(), "--test-sandbox-answer", "close"}) a.push_back(w);
    if (ml > 0) { me[ml] = 0; a.push_back("--setup-file"); a.push_back(me); }
    std::vector<char*> v; for (auto& s : a) v.push_back(&s[0]); v.push_back(nullptr);
    // 116.1: the frame's orphans come to this program (a subreaper), so the folder goes after them, not before
    const bool reaper = prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) == 0;
    pid_t pid;
    if (posix_spawn(&pid, v[0], nullptr, nullptr, v.data(), environ) != 0) { remove_tree(dir); return message("DeepNile's setup could not start.", 4, quiet); }
    int st = 0;
    while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
    for (int t = 0; t < 100 && frame_children_left() > 0; t++) usleep(100000);   // at most 10 s (TF-I2)
    remove_tree(dir);
    const int passes = reaper ? 10 : 40, step = reaper ? 100000 : 250000;   // 1 s more; 10 s with no subreaper (116.2)
    for (int i = 0; i < passes; i++) { usleep(step); struct stat ds; if (lstat(dir.c_str(), &ds) == 0) remove_tree(dir); }
    return WIFEXITED(st) ? WEXITSTATUS(st) : 1;
}
