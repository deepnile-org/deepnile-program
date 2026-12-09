// The frame as the installer, the removal and the update's runner on Linux (docs/program-spec.md 90 and 91; rounds P79
// and P80). Included by dn_shell.cpp after the frame's own helpers. Everything is written under the user's home;
// nothing runs as root (IL-I1).
//   dn-shell --setup DIR --setup-version X.Y.Z --setup-size BYTES [--setup-file F]   (from the setup program: DIR is its
//            program/, F the setup file itself, kept for the first update's rollback: 91.2)
//   dn-shell --remove        (Settings): copies itself and its pages into a temporary folder, starts the copy, ends
//   dn-shell --remove-run    the copy, which can take the program's folder
//   dn-shell --update-run --update-file F --update-to V --data DIR [--update-rollback] [--update-show]   (91.4: a copy
//            of the installed frame in a temporary folder, no window)
// Test switches (with --test only): --setup-test-free-mb N (a disk that small); --update-calm-s N and --engine-args A
// (91.3). The suite gives each case a home of its own (HOME), so every place below is the case's own.

#include <dirent.h>
#include <spawn.h>
#include <sys/prctl.h>
#include <sys/statvfs.h>
#include <sys/wait.h>
#include "../../../installer/linux/mimeapps.h"   // 137.4: the user's mimeapps.list, its one key as text in and text out
extern char** environ;

enum class Mode { FRAME, SETUP, REMOVE, UPDATE };
static Mode g_mode = Mode::FRAME;
static bool frame_mode() { return g_mode == Mode::FRAME; }   // 137.4: a friend's link is taken by the program's own window alone
static string g_setup_src, g_setup_version, g_setup_file;
static bool g_allow_older = false;               // the update runner's rollback (91.4 step 3)
static uint64_t g_setup_size = 0;
static int g_test_free_mb = -1;
static std::atomic<bool> g_work{false};
static const char* const APP_ID = "org.deepnile.DeepNile";
static const int ICON_SIZES[] = {16, 22, 24, 32, 48, 64, 128, 256};

static void setup_tell(J m) {                    // the installer's or the removal's page; the update's runner has none
    if (g_mode != Mode::SETUP && g_mode != Mode::REMOVE) return;
    m.set("shell", g_mode == Mode::SETUP ? "setup" : "remove"); q_post(2, dn::dump(m));
}
static const char* inst_kind() { return g_mode == Mode::UPDATE ? "UPDATE" : "SETUP"; }   // the log's word for the steps
static bool read_whole(const string& p, string& out, size_t cap = 64u << 20) {   // a file's bytes as they are (a PNG, a log)
    int fd = open(p.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0) return false;
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || (uint64_t)st.st_size > cap) { close(fd); return false; }
    out.assign((size_t)st.st_size, 0);
    size_t got = 0;
    while (got < out.size()) { ssize_t n = read(fd, &out[got], out.size() - got); if (n < 0 && errno == EINTR) continue; if (n <= 0) break; got += (size_t)n; }
    close(fd);
    out.resize(got);
    return true;
}

// ---------------------------------------------------------------- the places (90.3)
static string home_dir() { const char* h = getenv("HOME"); return h && *h == '/' ? string(h) : string(); }
static string data_home() { const char* x = getenv("XDG_DATA_HOME"); return x && *x == '/' ? string(x) : home_dir() + "/.local/share"; }
static string config_home() { const char* x = getenv("XDG_CONFIG_HOME"); return x && *x == '/' ? string(x) : home_dir() + "/.config"; }
static string opt_dir() { return home_dir() + "/.local/opt"; }
static string prog_dir() { return opt_dir() + "/deepnile"; }
static string entry_path() { return data_home() + "/applications/" + APP_ID + ".desktop"; }
static string link_entry_path() { return data_home() + "/applications/" + APP_ID + ".link.desktop"; }   // 137.4: the scheme's own entry
static string icon_path(int n) { return data_home() + "/icons/hicolor/" + std::to_string(n) + "x" + std::to_string(n) + "/apps/" + APP_ID + ".png"; }
static string autostart_path() { return config_home() + "/autostart/deepnile.desktop"; }   // the engine's entry (37 on Linux)
static string default_data() { return data_home() + "/DeepNile"; }   // the engine's own (os_linux.inc's data_root)

// a version "a.b.c" compared as numbers
static int vcmp(const string& a, const string& b) {
    int x[3] = {0, 0, 0}, y[3] = {0, 0, 0};
    sscanf(a.c_str(), "%d.%d.%d", &x[0], &x[1], &x[2]);
    sscanf(b.c_str(), "%d.%d.%d", &y[0], &y[1], &y[2]);
    for (int i = 0; i < 3; i++) if (x[i] != y[i]) return x[i] < y[i] ? -1 : 1;
    return 0;
}
static bool is_dir_nolink(const string& p) { struct stat st; return lstat(p.c_str(), &st) == 0 && S_ISDIR(st.st_mode); }
static bool exists_nolink(const string& p) { struct stat st; return lstat(p.c_str(), &st) == 0; }
static bool remove_tree(const string& p) {   // a link is removed as a link, never followed (IL-I5)
    struct stat st;
    if (lstat(p.c_str(), &st) != 0) return errno == ENOENT;
    if (S_ISDIR(st.st_mode)) {
        if (DIR* d = opendir(p.c_str())) {
            while (dirent* e = readdir(d)) if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) remove_tree(p + "/" + e->d_name);
            closedir(d);
        }
        return rmdir(p.c_str()) == 0;
    }
    return unlink(p.c_str()) == 0;
}
static bool write_file(const string& p, const string& s, mode_t mode) {   // whole or not at all (a temporary file, a rename)
    string tmp = p + ".tmp-" + std::to_string((int)getpid());
    int fd = open(tmp.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, mode);
    if (fd < 0) return false;
    size_t off = 0;
    while (off < s.size()) { ssize_t n = write(fd, s.data() + off, s.size() - off); if (n <= 0) { if (n < 0 && errno == EINTR) continue; break; } off += (size_t)n; }
    bool ok = off == s.size() && fchmod(fd, mode) == 0 && fsync(fd) == 0;
    if (close(fd) != 0) ok = false;
    if (ok && rename(tmp.c_str(), p.c_str()) == 0) return true;
    unlink(tmp.c_str());
    return false;
}
// files and folders only, each file 0755 when it was executable and 0644 otherwise, folders 0755; a link stops it
static bool copy_tree(const string& from, const string& to, string& why) {
    struct stat st;
    if (lstat(from.c_str(), &st) != 0) { why = "cannot read " + from; return false; }
    if (S_ISLNK(st.st_mode)) { why = "a link in the program: " + from; return false; }
    if (S_ISDIR(st.st_mode)) {
        if (mkdir(to.c_str(), 0755) != 0) { why = string("cannot make a folder (") + strerror(errno) + ")"; return false; }
        DIR* d = opendir(from.c_str());
        if (!d) { why = "cannot read " + from; return false; }
        bool ok = true;
        while (dirent* e = readdir(d)) {
            if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
            if (!copy_tree(from + "/" + e->d_name, to + "/" + e->d_name, why)) { ok = false; break; }
        }
        closedir(d);
        return ok;
    }
    if (!S_ISREG(st.st_mode)) { why = "not a file: " + from; return false; }
    mode_t mode = (st.st_mode & 0111) ? 0755 : 0644;
    int in = open(from.c_str(), O_RDONLY | O_CLOEXEC);
    int out = open(to.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, mode);
    bool ok = in >= 0 && out >= 0;
    char buf[1 << 16];
    while (ok) {
        ssize_t n = read(in, buf, sizeof buf);
        if (n == 0) break;
        if (n < 0) { if (errno == EINTR) continue; ok = false; break; }
        for (ssize_t off = 0; off < n;) { ssize_t w = write(out, buf + off, (size_t)(n - off)); if (w <= 0) { if (w < 0 && errno == EINTR) continue; ok = false; break; } off += w; }
    }
    if (ok && (fchmod(out, mode) != 0 || fsync(out) != 0)) ok = false;
    if (in >= 0) close(in);
    if (out >= 0 && close(out) != 0) ok = false;
    if (!ok) why = string("cannot write a file (") + strerror(errno) + ")";
    return ok;
}

// ---------------------------------------------------------------- stopping the installed program first
// the engine of a data folder, asked through its own channel to stop (the frame's own hello, then engine.quit)
static bool engine_quit_at(const string& data) {
    string name, token;
    if (!read_small(data + "/run/channel", name) || !read_small(data + "/run/token", token) || token.empty()) return false;
    struct sockaddr_un a{}; a.sun_family = AF_UNIX;
    if (name.empty() || name[0] != '/' || name.size() >= sizeof a.sun_path) { explicit_bzero(&token[0], token.size()); return false; }
    memcpy(a.sun_path, name.c_str(), name.size() + 1);
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    bool ok = fd >= 0 && connect(fd, (struct sockaddr*)&a, sizeof a) == 0;
    struct ucred uc{}; socklen_t ul = sizeof uc;
    if (ok) ok = getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &uc, &ul) == 0 && uc.uid == getuid();   // the token to no one else
    if (ok) {
        string s = "{\"v\":1,\"id\":1,\"op\":\"hello\",\"a\":{\"token\":";
        dn::dump_str(s, token);
        s += ",\"client\":\"setup\",\"client_version\":\"" + string(VERSION) + "\",\"majors\":[1]}}\n{\"v\":1,\"id\":2,\"op\":\"engine.quit\"}\n";
        ok = send(fd, s.data(), s.size(), MSG_NOSIGNAL) == (ssize_t)s.size();
        explicit_bzero(&s[0], s.size());
        char b[4096];
        struct pollfd p{fd, POLLIN, 0};
        for (int i = 0; ok && i < 20 && poll(&p, 1, 250) > 0; i++) if (recv(fd, b, sizeof b, 0) <= 0) break;   // its answers, or its end
    }
    explicit_bzero(&token[0], token.size());
    if (fd >= 0) close(fd);
    return ok;
}
// this user's processes whose program is in the folder (the frame, the engine, the network's children)
static std::vector<pid_t> running_from(const string& dir, bool frames_only = false) {
    std::vector<pid_t> out;
    DIR* d = opendir("/proc");
    if (!d) return out;
    while (dirent* e = readdir(d)) {
        char* end = nullptr; long pid = strtol(e->d_name, &end, 10);
        if (!end || *end || pid <= 0 || pid == getpid()) continue;
        struct stat st;
        if (stat((string("/proc/") + e->d_name).c_str(), &st) != 0 || st.st_uid != getuid()) continue;
        char b[PATH_MAX + 1]; ssize_t n = readlink((string("/proc/") + e->d_name + "/exe").c_str(), b, PATH_MAX);
        if (n <= 0) continue;
        b[n] = 0;
        if (strncmp(b, (dir + "/").c_str(), dir.size() + 1) == 0 && (!frames_only || strcmp(b + dir.size() + 1, "dn-shell") == 0)) out.push_back((pid_t)pid);
    }
    closedir(d);
    return out;
}
// 90.4, as Windows does it: the frames asked to close by their own clean end (SIGTERM, the session's end: LX-I6), the
// engine by its channel (its children end with it); whatever still runs from the folder after 10 s is ended. false:
// something of the folder outlived even that (a fault named in the log, nothing replaced)
static bool stop_installed(const string& dir, const string& data) {
    std::vector<pid_t> now = running_from(dir);
    if (now.empty()) return true;
    log_line(inst_kind(), "the installed program is running: asked to stop (" + std::to_string(now.size()) + (now.size() == 1 ? " process)" : " processes)"));
    for (pid_t p : running_from(dir, true)) kill(p, SIGTERM);
    engine_quit_at(data);
    for (int i = 0; i < 100; i++) { if (running_from(dir).empty()) return true; usleep(100000); }
    for (pid_t p : running_from(dir)) kill(p, SIGKILL);
    log_line(inst_kind(), "the installed program did not stop in 10 s: ended");
    for (int i = 0; i < 30; i++) { if (running_from(dir).empty()) return true; usleep(100000); }
    log_line(inst_kind(), "a program of the installed folder outlived its end");
    return false;
}

// ---------------------------------------------------------------- the entries (90.3)
// a desktop entry's string escapes: a backslash, a newline, a tab and a carriage return (so a value is always one line;
// the engine's exec_program reads them back). Until P114 only the backslash was escaped, and a home path holding a
// newline cut the entry's line in two (program-spec 117.1)
static string entry_str(const string& s) {
    string out;
    for (char c : s) { if (c == '\\') out += "\\\\"; else if (c == '\n') out += "\\n"; else if (c == '\t') out += "\\t"; else if (c == '\r') out += "\\r"; else out += c; }
    return out;
}
// a desktop entry's Exec argument: quoted by the entry's rules when it must be, then the string's own escapes
static string exec_arg(const string& p) {
    bool plain = true;
    for (char c : p) if (strchr(" \t\n\r\"'\\><~|&;$*?#()`", c)) plain = false;
    string q = p;
    if (!plain) { q = "\""; for (char c : p) { if (c == '"' || c == '`' || c == '$' || c == '\\') q += '\\'; q += c; } q += "\""; }
    return entry_str(q);
}
// Icon= is the 256 icon's full path (program-spec 117.1, round P114): COSMIC finds no icon by its name in the user's
// own hicolor folder (P112: a plain gear in its dock), and every desktop reads a path; the eight icons stay in the theme
// for the window's own icon (108.1) and for whatever asks the theme by name
static string entry_text(const string& dir) {
    return "[Desktop Entry]\nType=Application\nVersion=1.5\nName=DeepNile\nExec=" + exec_arg(dir + "/dn-shell") +
           "\nIcon=" + entry_str(icon_path(256)) + "\nStartupWMClass=" + APP_ID + "\nStartupNotify=true\nTerminal=false\nCategories=Network;\n"
           "X-DeepNile-Version=" + g_setup_version + "\n";
}
// 137.4: the entry that names DeepNile as the program of deepnile: addresses, hidden from the menus. The program's
// own entry is not touched: its Exec line is how an installed frame knows itself (installed_here)
static string link_entry_text(const string& dir) {
    return "[Desktop Entry]\nType=Application\nVersion=1.5\nName=DeepNile\nExec=" + exec_arg(dir + "/dn-shell") + " --link %u\nIcon=" +
           entry_str(icon_path(256)) + "\nTerminal=false\nNoDisplay=true\nMimeType=x-scheme-handler/deepnile;\n";
}
// GLib finds a scheme's program through the folder's mimeinfo.cache, which update-desktop-database writes: run on the
// user's own applications folder after the entry comes or goes, when the tool is there (no shell, 10 s at most, its
// words dropped). Without the tool the desktop learns the scheme from the user's mimeapps.list alone (below).
static void desktop_db_update() {
    const char* tool = nullptr;
    for (const char* t : {"/usr/bin/update-desktop-database", "/bin/update-desktop-database", "/usr/local/bin/update-desktop-database"}) if (access(t, X_OK) == 0) { tool = t; break; }
    if (!tool) { log_line(inst_kind(), "no update-desktop-database here: deepnile: addresses are learned from the user's mimeapps.list alone"); return; }
    string dir = data_home() + "/applications";
    std::vector<string> a = {tool, "-q", dir};
    std::vector<char*> av; for (auto& s : a) av.push_back(&s[0]); av.push_back(nullptr);
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 1, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
    pid_t pid = 0;
    bool started = posix_spawn(&pid, tool, &fa, nullptr, av.data(), environ) == 0;
    posix_spawn_file_actions_destroy(&fa);
    if (!started) { log_line(inst_kind(), "update-desktop-database could not be started"); return; }
    int st = 0; bool ended = false;
    for (int i = 0; i < 100 && !ended; i++) { if (waitpid(pid, &st, WNOHANG) == pid) ended = true; else usleep(100000); }
    if (!ended) { kill(pid, SIGKILL); waitpid(pid, &st, 0); }
    log_line(inst_kind(), ended && WIFEXITED(st) && WEXITSTATUS(st) == 0 ? "the desktop's list of programs by address was written again" : "update-desktop-database did not finish well: the desktop may not know deepnile: addresses");
}
// ---------------------------------------------------------------- the user's mimeapps.list (137.4; round P145)
// The way that needs no tool: $XDG_CONFIG_HOME/mimeapps.list (the XDG "MIME applications associations" file), which
// GLib, KDE and xdg-open read with no cache. The install keeps one key there, x-scheme-handler/deepnile in [Default
// Applications], naming the link entry; what it may change and what it keeps is mimeapps.h's (text in, text out). Here
// are the file's own rules. It is the user's file, shared with every program, so anything unexpected leaves it as it
// is, with one log line (no part of the file is ever logged), and the install or the removal goes on:
//   - a link is never followed and never replaced (a rename would turn the user's link into a plain file, and writing
//     through it writes where nobody told the install to: IL-I5); the same for anything that is not a plain file, a
//     file of another owner, one with a second name (a hard link, which a rename would part) and one past 1 MiB;
//   - the new text goes into a temporary file in the same folder, with the old file's mode, and is renamed over it;
//     the old file is looked at again just before the rename, and one that another program wrote meanwhile is read
//     again (three tries, then left as it is). Between that look and the rename a write can still slip in: named.
// The desktop's own $desktop-mimeapps.list (gnome-mimeapps.list and its like) is not written: it is the desktop's and
// the administrator's place, it would serve one desktop alone, and what a user put there wins over ours on purpose.
static string mimeapps_path() { return config_home() + "/mimeapps.list"; }
static bool mimeapps_same(const struct stat& a, const struct stat& b) {
    return a.st_dev == b.st_dev && a.st_ino == b.st_ino && a.st_size == b.st_size && a.st_mtim.tv_sec == b.st_mtim.tv_sec && a.st_mtim.tv_nsec == b.st_mtim.tv_nsec;
}
// the file read whole: 0 read (its text and what it was), 1 not there, -1 not ours to touch (why)
static int mimeapps_read(const string& p, string& text, struct stat& st, string& why) {
    text.clear();
    int fd = open(p.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);   // O_NONBLOCK: a pipe by that name never holds the install
    if (fd < 0) {
        if (errno == ENOENT) return 1;
        why = errno == ELOOP ? string("it is a link") : string("it cannot be opened: ") + strerror(errno);
        return -1;
    }
    if (fstat(fd, &st) != 0) why = string("it cannot be read: ") + strerror(errno);
    else if (!S_ISREG(st.st_mode)) why = "it is not a plain file";
    else if (st.st_uid != getuid()) why = "it is not this user's own";
    else if (st.st_nlink > 1) why = "it has a second name";
    else if ((uint64_t)st.st_size > dnmime::MAX_BYTES) why = "it is larger than 1 MiB";
    if (!why.empty()) { close(fd); return -1; }
    char b[1 << 14];
    for (;;) {
        ssize_t n = read(fd, b, sizeof b);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { why = string("it cannot be read: ") + strerror(errno); break; }
        if (n == 0) break;
        text.append(b, (size_t)n);
        if (text.size() > dnmime::MAX_BYTES) { why = "it is larger than 1 MiB"; break; }
    }
    close(fd);
    return why.empty() ? 0 : -1;
}
// the new text in the file's place: 0 written, 1 the file changed since it was read (nothing written), -1 failed (why)
static int mimeapps_put(const string& p, const string& text, bool had, const struct stat& was, string& why) {
    string tmp = p + ".tmp-" + std::to_string((int)getpid());
    unlink(tmp.c_str());                                           // an earlier run's, by our own name (a link there goes as a link)
    int fd = open(tmp.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) { why = strerror(errno); return -1; }
    mode_t mode = had ? (was.st_mode & 0777) : 0644;
    size_t off = 0;
    while (off < text.size()) { ssize_t n = write(fd, text.data() + off, text.size() - off); if (n <= 0) { if (n < 0 && errno == EINTR) continue; break; } off += (size_t)n; }
    bool ok = off == text.size() && fchmod(fd, mode) == 0 && fsync(fd) == 0;
    int err = errno;
    if (close(fd) != 0 && ok) { ok = false; err = errno; }
    if (!ok) { why = strerror(err); unlink(tmp.c_str()); return -1; }
    struct stat now;
    bool there = lstat(p.c_str(), &now) == 0;
    if (had ? !(there && S_ISREG(now.st_mode) && mimeapps_same(now, was)) : (there || errno != ENOENT)) { unlink(tmp.c_str()); return 1; }
    if (rename(tmp.c_str(), p.c_str()) != 0) { why = strerror(errno); unlink(tmp.c_str()); return -1; }
    return 0;
}
static string mimeapps_bad(int line) {
    return line > 0 ? "its line " + std::to_string(line) + " is not a line of such a file" : string("it is not UTF-8 text");
}
// after the link entry is written: DeepNile named for deepnile: addresses, unless the user chose otherwise
static void mimeapps_learn(const char* kind) {
    const string p = mimeapps_path();
    for (int round = 0; round < 3; round++) {
        string text, out, why; struct stat st{}; int bad = 0;
        int r = mimeapps_read(p, text, st, why);
        if (r < 0) { log_line(kind, "the user's mimeapps.list is left as it is (" + why + "): it does not name DeepNile for deepnile: addresses"); return; }
        switch (dnmime::add(text, out, bad)) {
        case dnmime::Add::ALREADY: log_line(kind, "the user's mimeapps.list names DeepNile for deepnile: addresses already"); return;
        case dnmime::Add::OTHER: log_line(kind, "the user's mimeapps.list names another program for deepnile: addresses: kept as it is"); return;
        case dnmime::Add::REMOVED: log_line(kind, "the user's mimeapps.list takes DeepNile off deepnile: addresses: kept as it is"); return;
        case dnmime::Add::BAD: log_line(kind, "the user's mimeapps.list is left as it is (" + mimeapps_bad(bad) + "): it does not name DeepNile for deepnile: addresses"); return;
        case dnmime::Add::CHANGED: break;
        }
        if (r == 1 && !make_dirs(config_home(), 0700)) { log_line(kind, string("the user's mimeapps.list could not be made (its folder: ") + strerror(errno) + ")"); return; }
        int w = mimeapps_put(p, out, r == 0, st, why);
        if (w == 0) { log_line(kind, r == 1 ? "deepnile: addresses named in the user's mimeapps.list (a new file)" : "deepnile: addresses named in the user's mimeapps.list"); return; }
        if (w < 0) { log_line(kind, "the user's mimeapps.list could not be written (" + why + "): it does not name DeepNile for deepnile: addresses"); return; }
    }
    log_line(kind, "the user's mimeapps.list is left as it is (it kept changing while it was read): it does not name DeepNile for deepnile: addresses");
}
// before the link entry goes: only what the install wrote is taken away. DeepNile leaves the key; a key left with no
// program goes with its line; a file left with nothing but the header of the install's own fresh file was the
// install's, and goes whole; any other file stays, its other lines byte for byte (a group's header too: it may be the
// user's by now, and an empty group is a valid one)
static void mimeapps_forget(const char* kind) {
    const string p = mimeapps_path();
    for (int round = 0; round < 3; round++) {
        string text, out, why; struct stat st{}; int bad = 0;
        int r = mimeapps_read(p, text, st, why);
        if (r == 1) return;                                        // no file: nothing of ours
        if (r < 0) { log_line(kind, "the user's mimeapps.list is left as it is (" + why + ")"); return; }
        dnmime::Drop d = dnmime::drop(text, out, bad);
        if (d == dnmime::Drop::NOT_THERE) { log_line(kind, "the user's mimeapps.list does not name DeepNile for deepnile: addresses: left as it is"); return; }
        if (d == dnmime::Drop::BAD) { log_line(kind, "the user's mimeapps.list is left as it is (" + mimeapps_bad(bad) + ")"); return; }
        if (d == dnmime::Drop::OURS_ALONE) {
            struct stat now;
            if (lstat(p.c_str(), &now) != 0 || !S_ISREG(now.st_mode) || !mimeapps_same(now, st)) continue;   // written meanwhile: read again
            if (unlink(p.c_str()) == 0) log_line(kind, "the user's mimeapps.list held DeepNile's line alone: the file the install made is removed");
            else log_line(kind, string("the user's mimeapps.list could not be removed (") + strerror(errno) + ")");
            return;
        }
        int w = mimeapps_put(p, out, true, st, why);
        if (w == 0) { log_line(kind, "DeepNile taken out of the user's mimeapps.list; its other lines are as they were"); return; }
        if (w < 0) { log_line(kind, "the user's mimeapps.list could not be written (" + why + "): DeepNile's line stays in it"); return; }
    }
    log_line(kind, "the user's mimeapps.list is left as it is (it kept changing while it was read): DeepNile's line stays in it");
}
static string autostart_text(const string& dir, bool hidden) {
    return "[Desktop Entry]\nType=Application\nName=DeepNile\nExec=" + exec_arg(dir + "/dn-shell") + " --background\nIcon=" +
           APP_ID + "\nTerminal=false\nNoDisplay=true\n" + (hidden ? "Hidden=true\n" : "");
}
// the icon theme's own folder gets the time now. GTK, and GNOME Shell with it, reads a theme again only when one of
// its own folders' times changes, so an icon put into size folders that are there already is never seen (P103c's RD1
// on dn-gnome, 5 Dec: a grey cog in the grid and the dock until the next sign-in; 90.3). xdg-icon-resource does the
// same. A folder that is not there changes nothing.
static void icons_touched() { utimensat(AT_FDCWD, (data_home() + "/icons/hicolor").c_str(), nullptr, 0); }
// the icons before the entry that names them, and the entry away before them (117.1's order, NM-I5; round P114):
// COSMIC's dock reads a new entry the moment it comes and keeps what it found for the window that follows; with the
// entry first, the setup's own first window had the plain gear (P114's probes 7 and 13)
static bool write_entries(const string& dir, string& why) {
    for (int n : ICON_SIZES) {
        string png, at = icon_path(n);
        if (!read_whole(dir + "/icons/deepnile-" + std::to_string(n) + ".png", png) || !make_dirs(at.substr(0, at.rfind('/')), 0755) || !write_file(at, png, 0644)) { why = "the icon"; return false; }
    }
    icons_touched();
    if (!make_dirs(data_home() + "/applications", 0755) || !write_file(entry_path(), entry_text(dir), 0644)) { why = "the desktop entry"; return false; }
    const bool linked = write_file(link_entry_path(), link_entry_text(dir), 0644);
    if (linked) desktop_db_update();   // 137.4; its failure never fails the install: the code can be typed
    else log_line(inst_kind(), "the entry for deepnile: addresses could not be written: an invite link will not open DeepNile");
    string old; bool hidden = read_small(autostart_path(), old) && ("\n" + old + "\n").find("\nHidden=true\n") != string::npos;   // the owner's switch kept
    if (!make_dirs(config_home() + "/autostart", 0755) || !write_file(autostart_path(), autostart_text(dir, hidden), 0644)) { why = "the start at sign-in"; return false; }
    // 137.4 (P145): the way with no tool, last (the config folder is there by now, made as the line above makes it), and
    // only when the entry it names was written; like the cache's, its failure never fails the install
    if (linked) mimeapps_learn(inst_kind());
    return true;
}
// installed: this frame runs from the program folder and the desktop entry names its own path (42.4b's rule on Linux)
static bool installed_here() {
    string e;
    if (self_dir() != prog_dir() || !read_small(entry_path(), e)) return false;
    return ("\n" + e + "\n").find("\nExec=" + exec_arg(prog_dir() + "/dn-shell") + "\n") != string::npos;
}

// ---------------------------------------------------------------- a system install's frame (99.7; round P99)
// Before SH8's lock, a frame from a folder with installed-by (the system's package, /opt/deepnile). This user's own
// install wins (SY-I6): its record there and its dn-shell a regular program, not a link, exec'd with this frame's own
// words (HANDOVER); a missing or linked dn-shell, or an exec that fails, leaves the system's frame running (logged).
// Otherwise, at this user's first run (no engine.json in the data folder yet) with no start at sign-in entry, 90.3's
// entry is written for the system's program (the owner's switch then acts on it, 37); never again after that run.
static bool sys_installed() { struct stat st; return lstat((self_dir() + "/installed-by").c_str(), &st) == 0; }
static bool user_frame_can_run(const string& mine, bool& restricted);   // sandbox.inc (105.3)
static void sys_frame_start(char** argv) {
    if (self_dir() != prog_dir() && exists_nolink(prog_dir() + "/install.json")) {
        string mine = prog_dir() + "/dn-shell";
        struct stat st;
        bool restricted = false;
        if (lstat(mine.c_str(), &st) == 0 && S_ISREG(st.st_mode) && access(mine.c_str(), X_OK) == 0 && !user_frame_can_run(mine, restricted)) {
            log_line("HANDOVER", restricted ? "no hand-over: AppArmor's restriction on user namespaces is on, so this user's own install is not started (105.3); the system's frame runs"
                                         : "no hand-over: this user's own install cannot start WebKit's sandbox here (105); the system's frame runs");
        } else if (lstat(mine.c_str(), &st) == 0 && S_ISREG(st.st_mode) && access(mine.c_str(), X_OK) == 0) {
            log_line("HANDOVER", "this user's own install opens instead of the system's (99.7)");
            argv[0] = (char*)mine.c_str();
            execv(mine.c_str(), argv);
            log_line("HANDOVER", string("the exec failed (") + strerror(errno) + "): the system's frame runs");
        } else {
            log_line("HANDOVER", "no hand-over: this user's install has no dn-shell of its own (missing, a link or not runnable); the system's frame runs");
        }
    }
    if (!exists_nolink(autostart_path()) && !exists_nolink(g_data + "/engine.json")) {
        if (make_dirs(config_home() + "/autostart", 0755) && write_file(autostart_path(), autostart_text(self_dir(), false), 0644))
            log_line("SYSTEM", "the start at sign-in entry written for the system's program (this user's first run, 99.7)");
        else log_line("SYSTEM", "the start at sign-in entry could not be written");
    }
}

// ---------------------------------------------------------------- the install (90.3, 90.4)
// 90.6: a setup that ended between its renames is mended by the next one
static void sweep_opt() {
    DIR* d = opendir(opt_dir().c_str());
    if (!d) return;
    std::vector<string> news, olds;
    while (dirent* e = readdir(d)) {
        string n = e->d_name;
        if (n.compare(0, 13, "deepnile.new-") == 0) news.push_back(n);
        else if (n.compare(0, 13, "deepnile.old-") == 0) olds.push_back(n);
    }
    closedir(d);
    for (auto& n : news) { remove_tree(opt_dir() + "/" + n); log_line(inst_kind(), "a half-written folder of an earlier setup removed"); }
    for (auto& n : olds) {
        string p = opt_dir() + "/" + n;
        if (!exists_nolink(prog_dir()) && is_dir_nolink(p) && rename(p.c_str(), prog_dir().c_str()) == 0) log_line(inst_kind(), "the program folder put back from an earlier setup's");
        else { remove_tree(p); log_line(inst_kind(), "an earlier setup's old folder removed"); }
    }
}
static string installed_version() {
    string t;
    if (!read_small(prog_dir() + "/install.json", t)) return "";
    J j; return dn::parse(t, j) && j.is_obj() ? j.str("version") : string();
}
static int setup_problem(const string& why, int code, const string& text) {
    J e = J::obj(); e.set("state", "problem"); e.set("why", why); e.set("code", (double)code); e.set("text", text); setup_tell(e);
    log_line(inst_kind(), "stopped: " + why + " (" + text + "): nothing replaced");
    return code;
}
static void keep_installed_run();
// 90.4's steps, the installer's and the update runner's (91.4 step 3): 0 when installed, else 90.6's code (10 the disk,
// 11 a newer version there: 91.7)
static int install_steps() {
    J m = J::obj();
    if (home_dir().empty()) return setup_problem("failed", 1, "no home folder");
    // nothing that is a link or a file where our folders go (IL-I5)
    for (const string& p : {home_dir() + "/.local", opt_dir(), prog_dir()}) {
        struct stat st;
        if (lstat(p.c_str(), &st) == 0 && !S_ISDIR(st.st_mode)) return setup_problem("failed", 2, p.substr(home_dir().size() + 1) + " is not a folder");
    }
    sweep_opt();                                                  // nothing when ~/.local/opt is not there
    string have = installed_version();
    if (!have.empty() && vcmp(have, g_setup_version) > 0 && !g_allow_older) {   // a newer one already here: nothing is changed (9f)
        m.set("state", "newer"); m.set("have", have); m.set("this", g_setup_version); setup_tell(m);
        log_line(inst_kind(), "a newer version is installed (" + have + "): nothing changed"); return 11;
    }
    struct statvfs fs{};
    uint64_t free_b = statvfs((is_dir_nolink(opt_dir()) ? opt_dir() : home_dir()).c_str(), &fs) == 0 ? (uint64_t)fs.f_bavail * fs.f_frsize : 0;
    if (g_test_free_mb >= 0) free_b = (uint64_t)g_test_free_mb << 20;
    uint64_t need = g_setup_size + (50ull << 20);                 // the files, and room for the old beside the new
    if (free_b < need) {
        m.set("state", "problem"); m.set("why", "disk"); m.set("need_mb", (double)((need - free_b + (1 << 20) - 1) >> 20)); setup_tell(m);
        log_line(inst_kind(), "not enough room on the disk: nothing changed"); return 10;
    }
    if (!make_dirs(opt_dir(), 0755)) return setup_problem("failed", 3, string("~/.local/opt cannot be made (") + strerror(errno) + ")");
    if (!have.empty()) { m.set("state", "update"); m.set("have", have); m.set("this", g_setup_version); }
    else m.set("state", "installing");
    m.set("system_too", exists_nolink("/opt/deepnile/installed-by"));   // 99.7: the system's package is here too (setup.system_too)
    setup_tell(m);
    string tag = std::to_string((int)getpid()), fresh = prog_dir() + ".new-" + tag, old = prog_dir() + ".old-" + tag, why;
    if (!copy_tree(g_setup_src, fresh, why)) { remove_tree(fresh); return setup_problem("failed", 4, why); }
    J rec = J::obj(); rec.set("version", g_setup_version); rec.set("entry", entry_path()); rec.set("at", (double)time(nullptr));
    if (!write_file(fresh + "/install.json", dn::dump(rec) + "\n", 0644)) { remove_tree(fresh); return setup_problem("failed", 5, "the record"); }
    { J p = J::obj(); p.set("progress", 0.7); setup_tell(p); }
    if (is_dir_nolink(prog_dir())) {
        if (!stop_installed(prog_dir(), default_data())) { remove_tree(fresh); return setup_problem("failed", 9, "a program of the installed folder did not stop"); }
        if (rename(prog_dir().c_str(), old.c_str()) != 0) { remove_tree(fresh); return setup_problem("failed", 6, string("the old folder could not be moved (") + strerror(errno) + ")"); }
    }
    if (rename(fresh.c_str(), prog_dir().c_str()) != 0) {         // IL-I4: the old one back, whole
        int err = errno;
        if (exists_nolink(old)) rename(old.c_str(), prog_dir().c_str());
        remove_tree(fresh); return setup_problem("failed", 7, string("the new folder could not be put in place (") + strerror(err) + ")");
    }
    remove_tree(old);
    if (!write_entries(prog_dir(), why)) return setup_problem("failed", 8, why + " could not be written");
    log_line(inst_kind(), "installed " + g_setup_version + (have.empty() ? "" : " over " + have));
    if (g_mode == Mode::SETUP) keep_installed_run();             // 91.2: the rollback's N
    J e = J::obj(); e.set("state", "installed"); e.set("dir", prog_dir()); setup_tell(e);
    return 0;
}
static void setup_work() {
    struct Done { ~Done() { g_work = false; } } done;
    install_steps();
}
// the installed frame takes over: started on its own (a session of its own, its own folder as its working folder);
// our window closes once its window is shown (its log says SHOWN) or after 30 s. A desktop gives no window position
// on Wayland: the installed window opens where the desktop puts it (90.1, named)
static void handover_child(gpointer) { setsid(); }
static void handover() {
    string dir = prog_dir(), data = default_data(), log = data + "/logs/shell-" + utc_day() + ".log";
    struct stat st; off_t from = stat(log.c_str(), &st) == 0 ? st.st_size : 0;
    std::vector<string> a = {dir + "/dn-shell"};
    if (g_test) a.push_back("--test");
    std::vector<gchar*> av; for (auto& s : a) av.push_back((gchar*)s.c_str()); av.push_back(nullptr);
    GError* e = nullptr; GPid pid = 0;
    if (!g_spawn_async(dir.c_str(), av.data(), nullptr, (GSpawnFlags)(G_SPAWN_STDIN_FROM_DEV_NULL | G_SPAWN_STDOUT_TO_DEV_NULL | G_SPAWN_STDERR_TO_DEV_NULL),
                       handover_child, nullptr, &pid, &e)) {
        log_line(inst_kind(), string("the installed program could not be started (") + (e ? e->message : "?") + ")"); if (e) g_error_free(e); return;
    }
    log_line(inst_kind(), "the installed program started, pid " + std::to_string((int)pid));
    std::thread([log, from] {
        for (int i = 0; i < 300; i++) {
            string t;
            if (read_whole(log, t) && (off_t)t.size() > from && (t.find(" SHOWN ", (size_t)from) != string::npos || t.find(" SECOND ", (size_t)from) != string::npos)) break;
            usleep(100000);
        }
        q_post(3, "handed_over");
    }).detach();
}

// ---------------------------------------------------------------- the removal (90.5)
static void remove_work(bool identity, bool conversations) {
    struct Done { ~Done() { g_work = false; } } done;
    string dir = prog_dir(), data = default_data();
    J m = J::obj(); m.set("state", "removing"); setup_tell(m);
    if (is_dir_nolink(dir) && !stop_installed(dir, data)) { J e = J::obj(); e.set("state", "problem"); e.set("code", 1.0); e.set("text", "busy"); setup_tell(e); return; }
    // the identity's keyring items first, by the installed engine itself (section 30's forms), while it is there
    bool keys_cleared = true;
    if (identity && is_dir_nolink(data + "/keys")) {
        // the installed engine of the same release, 30 s at most; its one line kept in the log
        string eng = dir + "/dn-engine", said;
        keys_cleared = false;
        int pfd[2];
        if (access(eng.c_str(), X_OK) == 0 && pipe2(pfd, O_CLOEXEC) == 0) {
            std::vector<string> a = {eng, "--data", data, "--remove-identity"};
            std::vector<char*> av; for (auto& s : a) av.push_back(&s[0]); av.push_back(nullptr);
            posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
            posix_spawn_file_actions_adddup2(&fa, pfd[1], 1);
            posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
            posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
            pid_t pid = 0;
            bool started = posix_spawn(&pid, eng.c_str(), &fa, nullptr, av.data(), environ) == 0;
            posix_spawn_file_actions_destroy(&fa);
            close(pfd[1]);
            int64_t until = mono_ms() + 30000;
            int st = 0; bool ended = false;
            while (started && mono_ms() < until) {
                struct pollfd q{pfd[0], POLLIN, 0};
                if (poll(&q, 1, 200) > 0) { char b[512]; ssize_t n = read(pfd[0], b, sizeof b); if (n > 0 && said.size() < 2000) said.append(b, (size_t)n); }
                pid_t w = waitpid(pid, &st, WNOHANG);
                if (w == pid) { ended = true; break; }
            }
            while (!said.empty() && (said.back() == '\n' || said.back() == '\r' || said.back() == ' ')) said.pop_back();   // its one line
            if (started && !ended) { kill(pid, SIGKILL); waitpid(pid, &st, 0); said += " (stopped after 30 s)"; }
            close(pfd[0]);
            keys_cleared = ended && WIFEXITED(st) && WEXITSTATUS(st) == 0;
        }
        log_line("REMOVE", "the engine's identity removal: " + printable(said.empty() ? string("no answer") : said, 200));
    }
    bool ok = remove_tree(dir);
    unlink(entry_path().c_str());                        // the entries before the icons they name (NM-I5)
    mimeapps_forget("REMOVE");                           // 137.4 (P145): the key before the entry it names
    if (unlink(link_entry_path().c_str()) == 0) desktop_db_update();   // 137.4
    unlink(autostart_path().c_str());
    for (int n : ICON_SIZES) unlink(icon_path(n).c_str());
    icons_touched();                                     // the desktop forgets the icon too (90.3)
    J e = J::obj(), gone = J::arr();
    if (!ok) { e.set("state", "problem"); e.set("code", 2.0); e.set("text", "the program folder"); setup_tell(e); return; }
    gone.push("program"); gone.push("shortcuts"); gone.push("sign-in");
    // only the owner's own switches touch the data folder (IL-I3); a keyring item not cleared keeps its keys file
    if (identity && conversations && keys_cleared) { if (remove_tree(data)) { gone.push("identity"); gone.push("conversations"); } }
    else {
        if (identity && keys_cleared && remove_tree(data + "/keys")) gone.push("identity");
        if (conversations && remove_tree(data + "/history")) { unlink((data + "/keys/history.key").c_str()); gone.push("conversations"); }
    }
    log_line("REMOVE", "removed: the program" + string(identity ? (keys_cleared ? ", the identity" : ", not the identity (its keyring items not cleared)") : "") + string(conversations ? ", the conversations" : ""));
    e.set("state", "removed"); e.set("gone", gone); e.set("kept_in", data); setup_tell(e);
}
// ---------------------------------------------------------------- a dead install of one user, removed by the system's frame (120; round P117)
// The system's frame runs while this user's own install is there only when no hand-over took place (99.7, 105.3), so
// that install does not open here; Settings offers its removal (remove_info's user_copy). 120.1's steps, in their order:
// nothing while a program runs from that folder (UC-I2: no program ended, the data folder untouched), the entry before
// the icons (NM-I5), the start at sign-in written again for the system's program with the owner's switch kept (UC-I4),
// the folder with its install.json last (UC-I3: while anything of it is left, the card shows again)
static std::atomic<bool> g_uc_work{false};
static bool user_copy_here() {
    return sys_installed() && self_dir() != prog_dir() && is_dir_nolink(prog_dir()) && exists_nolink(prog_dir() + "/install.json");
}
// 125: GNOME's search keeps the system's entry out until GNOME Shell starts again (GLib's index of a folder leaves out
// the names a folder before it held when it was built; a change resets the changed folder alone): XDG_CURRENT_DESKTOP
// holding GNOME as one of its names, any case
static bool gnome_desktop() {
    const char* d = getenv("XDG_CURRENT_DESKTOP");
    if (!d) return false;
    string all = d, one;
    for (size_t i = 0; i <= all.size(); i++) {
        if (i == all.size() || all[i] == ':') { if (strcasecmp(one.c_str(), "GNOME") == 0) return true; one.clear(); }
        else one += all[i];
    }
    return false;
}
static void uc_answer(bool ok, const char* why) {
    J r = J::obj(); r.set("shell", "remove_user_copy"); r.set("ok", ok);
    if (why) r.set("why", why);
    if (ok && gnome_desktop()) r.set("search_later", true);   // SL-I1
    q_post(2, dn::dump(r));
}
static void remove_user_copy() {
    struct Done { ~Done() { g_uc_work = false; } } done;
    string dir = prog_dir();
    if (!user_copy_here()) { log_line("REMOVE", "the copy for this user alone is already gone"); uc_answer(true, nullptr); return; }
    if (!running_from(dir).empty()) { log_line("REMOVE", "the copy for this user alone is running: not removed"); uc_answer(false, "busy"); return; }
    unlink(entry_path().c_str());                        // the system's own entry no longer hidden (on GNOME its search finds it after the next sign-in, 125)
    mimeapps_forget("REMOVE");                           // 137.4 (P145): what this user's install wrote in mimeapps.list goes with it
    if (unlink(link_entry_path().c_str()) == 0) desktop_db_update();   // 137.4: the system's own link entry serves from here on
    bool named = false;
    string a;
    if (read_small(autostart_path(), a) && ("\n" + a).find("\nExec=" + exec_arg(dir + "/dn-shell") + " --background\n") != string::npos) {
        bool hidden = ("\n" + a + "\n").find("\nHidden=true\n") != string::npos;   // the owner's switch (37)
        if (write_file(autostart_path(), autostart_text(self_dir(), hidden), 0644)) named = true;
        else log_line("REMOVE", "the start at sign-in entry could not be written again: left as it was");
    }
    for (int n : ICON_SIZES) unlink(icon_path(n).c_str());   // after the entry that names them (NM-I5)
    icons_touched();
    bool ok = true;
    string bad;
    if (DIR* d = opendir(dir.c_str())) {
        std::vector<string> names;
        while (dirent* e = readdir(d)) { string n = e->d_name; if (n != "." && n != ".." && n != "install.json") names.push_back(n); }
        closedir(d);
        for (auto& n : names) if (!remove_tree(dir + "/" + n) && ok) { ok = false; bad = n + ": " + strerror(errno); }
    } else { ok = false; bad = string("the folder: ") + strerror(errno); }
    if (ok && unlink((dir + "/install.json").c_str()) != 0) { ok = false; bad = string("install.json: ") + strerror(errno); }
    if (ok && rmdir(dir.c_str()) != 0) { ok = false; bad = string("the folder: ") + strerror(errno); }
    if (!ok) {
        log_line("REMOVE", "the copy for this user alone was not removed whole (" + printable(bad, 160) + ")" + (exists_nolink(dir + "/install.json") ? ": its install.json kept" : ""));
        uc_answer(false, "folder");
        return;
    }
    log_line("REMOVE", string("the copy for this user alone removed (its entries, its icons and its folder); the start at sign-in ") +
                           (named ? "names the system's program now" : "left as it was"));
    uc_answer(true, nullptr);
}
// --remove: the removal runs from a copy of this program and its pages in a temporary folder, so that it can take the
// program's own folder
static string temp_base() {
    const char* rt = getenv("XDG_RUNTIME_DIR");
    struct stat st;
    return rt && *rt == '/' && stat(rt, &st) == 0 && S_ISDIR(st.st_mode) && st.st_uid == getuid() && access(rt, W_OK) == 0 ? string(rt) : string("/tmp");
}
static int remove_relaunch() {
    string tpl = temp_base() + "/DeepNile-remove-XXXXXX";
    std::vector<char> tb(tpl.begin(), tpl.end()); tb.push_back(0);
    if (!mkdtemp(tb.data())) return 1;
    string dir = tb.data(), why;
    chmod(dir.c_str(), 0700);
    char self[PATH_MAX + 1]; ssize_t n = readlink("/proc/self/exe", self, PATH_MAX);
    if (n <= 0) return 1;
    self[n] = 0;
    if (!copy_tree(self, dir + "/dn-shell", why) || !copy_tree(g_ui, dir + "/ui", why)) { remove_tree(dir); return 1; }
    std::vector<string> a = {dir + "/dn-shell", "--remove-run", "--ui", dir + "/ui", "--data", dir + "/data"};
    if (g_test) a.push_back("--test");
    std::vector<gchar*> av; for (auto& s : a) av.push_back((gchar*)s.c_str()); av.push_back(nullptr);
    GError* e = nullptr;
    bool ok = g_spawn_async(dir.c_str(), av.data(), nullptr, (GSpawnFlags)(G_SPAWN_STDIN_FROM_DEV_NULL | G_SPAWN_STDOUT_TO_DEV_NULL | G_SPAWN_STDERR_TO_DEV_NULL),
                            handover_child, nullptr, nullptr, &e);
    if (e) g_error_free(e);
    if (!ok) { remove_tree(dir); return 1; }
    return 0;
}
// 116.1: how many processes the frame left in this waiter's session are still running: the kernel hands the waiter the
// frame's orphans (a subreaper), so they are its children; one that began a session of its own is not the frame's (the
// installed program a setup hands over to). Zombies are reaped here and not counted
static int frame_children_left() {
    while (waitpid(-1, nullptr, WNOHANG) > 0) {}
    const long me = (long)getpid(), sid = (long)getsid(0);
    int n = 0;
    DIR* d = opendir("/proc");
    if (!d) return 0;
    while (dirent* e = readdir(d)) {
        if (e->d_name[0] < '1' || e->d_name[0] > '9') continue;
        char b[1024];                                              // /proc's files say size 0: read to the end, not by stat
        int fd = open((string("/proc/") + e->d_name + "/stat").c_str(), O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;
        ssize_t got = read(fd, b, sizeof b - 1);
        close(fd);
        if (got <= 0) continue;
        b[got] = 0;
        string t = b;
        size_t r = t.rfind(')');                                   // the name may hold spaces and brackets
        char st = 0; long pp = 0, pg = 0, se = 0;
        if (r == string::npos || sscanf(t.c_str() + r + 1, " %c %ld %ld %ld", &st, &pp, &pg, &se) != 4) continue;
        if (pp == me && se == sid && st != 'Z' && st != 'X') n++;
    }
    closedir(d);
    return n;
}
// 116.1: after the frame's end, its processes waited for (every 100 ms, at most 10 s: TF-I2), then the folder taken and
// looked at 1 s more; where the kernel gave no subreaper nothing is seen to wait for, so the folder is taken again
// whenever it is back for the whole 10 s (116.2). Only DIR itself is taken, no link followed (TF-I3)
static void take_after_frame(const string& dir, bool reaper) {
    for (int t = 0; t < 100 && frame_children_left() > 0; t++) usleep(100000);
    remove_tree(dir);
    const int passes = reaper ? 10 : 40, step = reaper ? 100000 : 250000;
    for (int i = 0; i < passes; i++) { usleep(step); if (exists_nolink(dir)) remove_tree(dir); }
}
// 90.5 and 116.1: the copy in the temporary folder goes when it and the processes it left have ended (only ever its own
// temporary copy). Before anything else starts (one thread) the copy forks: its first process stays as the waiter, the
// frame runs in the child. The installed frame started the copy with setsid, so the waiter leads the session the frame,
// its web view's processes and the engine's --remove-identity run in. Neither keeps a log after: the copy's log is in
// the folder the waiter takes
static void remove_watch_start() {
    string dir = self_dir();
    if (dir.find("/DeepNile-remove-") == string::npos) return;
    const bool reaper = prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) == 0;
    pid_t pid = fork();
    if (pid < 0) {                                                 // 116.2: no waiter; the sweep, or the session's end
        if (reaper) prctl(PR_SET_CHILD_SUBREAPER, 0, 0, 0, 0);
        log_line("REMOVE", "no waiter for the copy's folder (fork failed): it stays until a later frame's sweep");
        return;
    }
    if (pid == 0) return;                                          // the child goes on as the frame (a subreaper's mark is not inherited)
    for (int fd = 3; fd < 1024; fd++) close(fd);                   // the waiter holds nothing of the frame's
    int st = 0;
    while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
    take_after_frame(dir, reaper);
    _exit(WIFEXITED(st) ? WEXITSTATUS(st) : 1);
}
// 116.4: the web view's late write as a suite can hold it (DN_TEST_LATE_WRITER=MS, with --test only; the setup's and the
// removal's frames): a process of this frame's session that waits for the frame's end (its pipe closes; exec'd children
// inherit no end of it), sleeps MS, makes <data>/webview/late/origin as WebKit's storage makes its origin file, writes
// one line into the file DN_TEST_LATE_MARK names, and ends. It stands in for WebKit's own timing (P111's run 5)
static void late_writer_start() {
    const char* ms = getenv("DN_TEST_LATE_WRITER");
    if (!ms || !*ms || (g_mode != Mode::SETUP && g_mode != Mode::REMOVE)) return;
    if (!g_test) { log_line("TEST", "DN_TEST_LATE_WRITER without --test: refused (LX-I4)"); return; }
    int p[2];
    if (pipe2(p, O_CLOEXEC) != 0) return;
    string d = g_data + "/webview/late", mark = getenv("DN_TEST_LATE_MARK") ? getenv("DN_TEST_LATE_MARK") : "";
    int wait_ms = std::max(0, atoi(ms));
    pid_t pid = fork();
    if (pid < 0) { close(p[0]); close(p[1]); return; }
    if (pid == 0) {
        for (int fd = 3; fd < 1024; fd++) if (fd != p[0]) close(fd);
        char b; ssize_t n;
        do n = read(p[0], &b, 1); while (n < 0 && errno == EINTR);
        usleep((useconds_t)wait_ms * 1000);
        make_dirs(d, 0700);
        int f = open((d + "/origin").c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
        if (f >= 0) { ssize_t w = write(f, "late\n", 5); (void)w; close(f); }
        if (!mark.empty()) {
            int m = open(mark.c_str(), O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
            if (m >= 0) { string l = "late writer wrote " + d + "/origin at " + iso_now() + "\n"; ssize_t w = write(m, l.data(), l.size()); (void)w; close(m); }
        }
        _exit(0);
    }
    close(p[0]);
    log_line("TEST", "the late writer started (116.4): " + std::to_string(wait_ms) + " ms after this frame's end");
}

// ---------------------------------------------------------------- updates (91): the kept file, the frame's part, the runner
#if defined(__aarch64__)
static const char* const RUN_EXT = "-aarch64.run";   // 91.1: the store's name for this machine's file
#else
static const char* const RUN_EXT = "-x86_64.run";
#endif
static string sha256_file(const string& p) {         // GLib's SHA-256, read in pieces (the file is tens of MB)
    int f = open(p.c_str(), O_RDONLY | O_CLOEXEC);
    if (f < 0) return "";
    GChecksum* c = g_checksum_new(G_CHECKSUM_SHA256);
    std::vector<char> b(1 << 16);
    bool ok = true;
    for (;;) {
        ssize_t n = read(f, b.data(), b.size());
        if (n == 0) break;
        if (n < 0) { if (errno == EINTR) continue; ok = false; break; }
        g_checksum_update(c, (const guchar*)b.data(), (gssize)n);
    }
    close(f);
    string s = ok ? g_checksum_get_string(c) : "";
    g_checksum_free(c);
    return s;
}
// 91.2: the setup file this install came from, kept in the engine's store with installed.json naming it (UL-I1); the
// one an earlier install kept goes, unless the engine's state names it. A failure is a line in the log, never a failed
// install.
static void keep_installed_run() {
    if (g_setup_file.empty()) { log_line("SETUP", "no setup file was named (--setup-file): no copy kept for a rollback"); return; }
    string sha = sha256_file(g_setup_file);
    if (sha.size() != 64) { log_line("SETUP", "the setup file could not be read to keep a copy"); return; }
    string data = default_data();
    if (!make_dirs(data, 0700) || !make_dirs(data + "/updates", 0700) || !make_dirs(data + "/updates/store", 0700)) { log_line("SETUP", "the data folder cannot be made: no copy kept"); return; }
    { char b[PATH_MAX + 1]; if (realpath(data.c_str(), b)) data = b; }
    string store = data + "/updates/store", kept = store + "/" + sha + RUN_EXT, why;
    if (sha256_file(kept) == sha) log_line("SETUP", "the setup file is kept already (" + sha.substr(0, 12) + ")");
    else {
        string tmp = kept + ".tmp-" + std::to_string((int)getpid());
        unlink(tmp.c_str());
        if (!copy_tree(g_setup_file, tmp, why) || chmod(tmp.c_str(), 0600) != 0 || rename(tmp.c_str(), kept.c_str()) != 0) {
            unlink(tmp.c_str()); log_line("SETUP", "the setup file could not be kept (" + printable(why, 120) + ")"); return;
        }
        log_line("SETUP", "the setup file kept for a rollback (" + sha.substr(0, 12) + ")");
    }
    string t, st; J old;
    string before = read_small(data + "/updates/installed.json", t) && dn::parse(t, old) && old.is_obj() ? old.str("msi") : string();
    J j = J::obj(); j.set("version", g_setup_version); j.set("msi", kept);   // 42.4b's field name, the release's file on every system
    if (!write_file(data + "/updates/installed.json", dn::dump(j) + "\n", 0600)) { log_line("SETUP", "installed.json could not be written"); return; }
    read_small(data + "/updates/state.json", st);
    if (!before.empty() && before != kept && before.compare(0, store.size() + 1, store + "/") == 0 && before.find('/', store.size() + 1) == string::npos &&
        st.find(before.substr(store.size() + 1)) == string::npos && unlink(before.c_str()) == 0) log_line("SETUP", "the copy an earlier install kept was removed");
}

// the frame's part (91.3): the moment, update.apply, the plan handed to a copy of this program
static const double UPD_GET = 999999995.0, UPD_APPLY = 999999996.0;
static string g_upd_state;                 // the engine's update state as last seen
static string g_upd_by = "self";            // 99.6: who installs this program's updates (update.get's by): self, deb, rpm, system
static string g_upd_folder = "same";        // 99.6: the program folder as the engine last read it
static bool g_sys_restarting = false;       // 99.6: the new program's start handed on; this frame ends
static bool g_upd_waiting = false, g_upd_asked = false, g_upd_rollback = false, g_upd_show = false;
static int64_t g_upd_next = 0;             // after a refusal, nothing is asked before this (91.7)
static int64_t g_away_since = 0;           // the window away (hidden, or not the active one) since, or 0
static string g_upd_file, g_upd_to;        // the runner's plan

static void test_tail(std::vector<string>& a) {   // what a test passes on to the next frame (91.3)
    if (!g_test) return;
    a.push_back("--test");
    if (!g_engine_args.empty()) { a.push_back("--engine-args"); a.push_back(g_engine_args); }
    if (g_update_calm_s != 300) { a.push_back("--update-calm-s"); a.push_back(std::to_string(g_update_calm_s)); }
}
static bool spawn_own(const string& dir, const std::vector<string>& a) {   // in a session of its own, its folder as its working folder
    std::vector<gchar*> av; for (auto& s : a) av.push_back((gchar*)s.c_str()); av.push_back(nullptr);
    GError* e = nullptr;
    bool ok = g_spawn_async(dir.c_str(), av.data(), nullptr, (GSpawnFlags)(G_SPAWN_STDIN_FROM_DEV_NULL | G_SPAWN_STDOUT_TO_DEV_NULL | G_SPAWN_STDERR_TO_DEV_NULL),
                            handover_child, nullptr, nullptr, &e);
    if (e) g_error_free(e);
    return ok;
}
static bool update_relaunch(const J& plan) {
    string tpl = temp_base() + "/DeepNile-update-XXXXXX";
    std::vector<char> tb(tpl.begin(), tpl.end()); tb.push_back(0);
    if (!mkdtemp(tb.data())) { log_line("UPDATE", "the runner's folder could not be made"); return false; }
    string dir = tb.data(), why;
    chmod(dir.c_str(), 0700);
    char self[PATH_MAX + 1]; ssize_t n = readlink("/proc/self/exe", self, PATH_MAX);
    if (n > 0) self[n] = 0;
    if (n <= 0 || !copy_tree(self, dir + "/dn-shell", why)) { remove_tree(dir); log_line("UPDATE", "the runner could not be copied"); return false; }
    std::vector<string> a = {dir + "/dn-shell", "--update-run", "--update-file", plan.str("msi"), "--update-to", plan.str("to"), "--data", g_data};
    if (plan.flag("rollback")) a.push_back("--update-rollback");
    if (g_upd_show) a.push_back("--update-show");
    test_tail(a);
    if (!spawn_own(dir, a)) { remove_tree(dir); log_line("UPDATE", "the runner could not be started"); return false; }
    log_line("UPDATE", string(plan.flag("rollback") ? "the rollback" : "the update") + " to " + printable(plan.str("to"), 40) + " handed to the runner; the frame ends");
    return true;
}
static void upd_request(double id, const char* op) {   // the frame's own requests (their answers never reach a page)
    J q = J::obj(); q.set("v", 1); q.set("id", id); q.set("op", op);
    chan_write(dn::dump(q));
}
static void upd_seen(const J& u) {   // the engine's update object (update.get's answer or the watch's section)
    g_upd_state = u.str("state", ""); g_upd_waiting = u.flag("waiting");
    if (g_upd_state != "STAGED" && g_upd_state != "ROLLING_BACK") g_upd_asked = false;
    string by = u.str("by", "self"), folder = u.str("folder", "same");
    if (folder != g_upd_folder && by != "self") log_line("SYSTEM", "the program's folder: " + printable(folder, 20) + " (the system's package manager, 99.6)");
    g_upd_by = by; g_upd_folder = folder;
    if (by != "self" && folder == "removed" && g_mode == Mode::FRAME && !g_quitting) {   // 99.6: the engine ends; its frame ends with it
        g_background = false;
        quit_frame("the program was removed by the system's package manager; the engine ends, and so does the frame");
    }
}
// 99.6: the system changed the program's folder; the new program starts once this frame and its engine have ended
// (the frame's pid gone, then the engine's lock free, 60 s at most), in a session of its own, shown when its window was
static void sys_restart(const char* why) {
    if (g_sys_restarting) return;
    g_sys_restarting = true;
    const string wait = "f=$1; l=$2; shift 2; while kill -0 \"$f\" 2>/dev/null; do sleep 0.2; done; i=0; "
                        "while ! flock -n \"$l\" true 2>/dev/null && [ $i -lt 300 ]; do sleep 0.2; i=$((i+1)); done; exec \"$@\"";
    std::vector<string> a = {"/bin/sh", "-c", wait, "dn-restart", std::to_string((long)getpid()), g_data + "/run/engine.lock",
                             self_dir() + "/dn-shell", "--data", g_data};
    if (g_hidden) a.push_back("--background");
    test_tail(a);
    if (!spawn_own(self_dir(), a)) { g_sys_restarting = false; log_line("UPDATE", "the new program could not be started: this one keeps running"); return; }
    log_line("UPDATE", string("the system changed the program's folder: DeepNile starts again (") + why + "); the engine asked to stop, the frame ends");
    J q = J::obj(); q.set("v", 1); q.set("id", 999999999); q.set("op", "engine.quit");
    if (g_es == ES_UP) chan_write(dn::dump(q));
    g_background = false;
    quit_frame("the system changed the program's folder: the new program starts");
}
static bool upd_away() {
    return g_hidden || !g_win || !gtk_widget_get_visible(GTK_WIDGET(g_win)) || !gtk_window_is_active(g_win);
}
// every second: the state asked now and then (a page that watches no state brings no change); a rollback at once, an
// update when the window has been away for the calm time; only the installed frame asks (UL-I2)
static gboolean upd_tick(gpointer) {
    int64_t now = mono_ms();
    if (upd_away()) { if (!g_away_since) g_away_since = now; }
    else g_away_since = 0;
    if (g_mode != Mode::FRAME || g_es != ES_UP || g_upd_asked || g_quitting || now < g_upd_next) return G_SOURCE_CONTINUE;
    static int64_t last_poll = -1000000000;
    if (now - last_poll >= (g_test ? 2000 : 30000)) { last_poll = now; upd_request(UPD_GET, "update.get"); }
    bool calm = g_away_since && (g_update_calm_s <= 0 || now - g_away_since >= (int64_t)g_update_calm_s * 1000);
    if (g_upd_by != "self") {   // 99.6: the system's package manager is the one updater; the frame starts the new program
        if (g_upd_folder == "changed" && calm) sys_restart("a calm moment");
        return G_SOURCE_CONTINUE;
    }
    bool go = g_upd_state == "ROLLING_BACK" || (g_upd_state == "STAGED" && !g_upd_waiting && calm);
    if (!go || !installed_here()) return G_SOURCE_CONTINUE;
    g_upd_asked = true;
    log_line("UPDATE", g_upd_state == "ROLLING_BACK" ? "update.apply asked (the engine is rolling back)" : "update.apply asked (a calm moment)");
    upd_request(UPD_APPLY, "update.apply");
    return G_SOURCE_CONTINUE;
}
// "Restart to update" (42.4c), from the page or the flyout: no calm moment is waited for; the new version opens its window
static void upd_now() {
    if (g_mode != Mode::FRAME || g_es != ES_UP) return;
    log_line("UPDATE", "the owner asked to restart to update");
    if (g_upd_by != "self") {   // 99.6
        if (g_upd_folder == "changed") sys_restart("the owner's restart");
        else log_line("UPDATE", "nothing to restart for: the system's updates bring the next version");
        return;
    }
    if (!installed_here()) { log_line("UPDATE", "this program is not installed (it does not run from ~/.local/opt/deepnile, or the desktop entry does not name it): an update can't be applied by it"); return; }
    g_upd_show = true; g_upd_asked = true;
    log_line("UPDATE", "update.apply asked (the owner's restart)");
    upd_request(UPD_APPLY, "update.apply");
}
// an engine line: the frame's own answers taken here (true); the update section of a state change read and passed on
static bool upd_line(const string& line) {
    if (line.find("99999999") == string::npos && line.find("state.changed") == string::npos) return false;
    J m;
    if (!dn::parse(line, m) || !m.is_obj()) return false;
    const J* re = m.get("re");
    if (re && re->is_num() && (re->n == UPD_GET || re->n == UPD_APPLY)) {
        if (re->n == UPD_GET) { if (m.flag("ok") && m.get("r")) upd_seen(*m.get("r")); return true; }
        if (m.flag("ok") && m.get("r") && update_relaunch(*m.get("r"))) { quit_all(); return true; }
        const J* er = m.get("err");
        const J* ed = er ? er->get("d") : nullptr;   // the code and the engine's why (apply_after, waiting, no_previous)
        string why = ed && ed->is_obj() ? ed->str("why") : string();
        log_line("UPDATE", "update.apply: " + (er ? printable(er->str("code"), 60) : string("not started")) + (why.empty() ? string() : " (" + printable(why, 40) + ")") + "; asked again later");
        g_upd_asked = false; g_upd_show = false;
        g_upd_next = mono_ms() + std::max<int64_t>((int64_t)g_update_calm_s * 1000, g_test ? 5000 : 60000);
        return true;
    }
    if (m.str("ev") == "state.changed") if (const J* d = m.get("d")) if (const J* u = d->get("update")) if (u->is_obj()) upd_seen(*u);
    return false;
}
// at a frame's start: the copies a runner, a removal or a setup left in this user's temporary folders (killed, a power
// cut), older than 10 minutes and from which nothing runs, go (91.3, UP26 on Linux)
static void sweep_old_copies() {
    int gone = 0, kept = 0;
    std::vector<string> bases = {temp_base()};
    if (bases[0] != "/tmp") bases.push_back("/tmp");
    time_t now = time(nullptr);
    for (auto& b : bases) {
        DIR* d = opendir(b.c_str());
        if (!d) continue;
        std::vector<string> names;
        while (dirent* e = readdir(d)) {
            string n = e->d_name;
            if (n.compare(0, 16, "DeepNile-update-") == 0 || n.compare(0, 16, "DeepNile-remove-") == 0 || n.compare(0, 15, "DeepNile-setup-") == 0) names.push_back(n);
        }
        closedir(d);
        for (auto& n : names) {
            string p = b + "/" + n;
            struct stat st;
            if (lstat(p.c_str(), &st) != 0 || !S_ISDIR(st.st_mode) || st.st_uid != getuid() || now - st.st_mtime < 600) continue;
            if (!running_from(p).empty()) { kept++; continue; }
            if (remove_tree(p)) gone++; else kept++;
        }
    }
    if (gone || kept) log_line("START", "the temporary copies left before: " + std::to_string(gone) + " removed, " + std::to_string(kept) + " still in use");
}

// --update-run (91.4): the copy in a temporary folder, no window: unpack, install, say what happened, start the
// program again, go. Every path ends with update_end (UL-I5).
static void update_start_again() {
    string exe = prog_dir() + "/dn-shell";
    std::vector<string> a = {exe};
    if (!g_upd_show) a.push_back("--background");
    a.push_back("--data"); a.push_back(g_data);
    test_tail(a);
    if (access(exe.c_str(), X_OK) == 0 && spawn_own(prog_dir(), a)) log_line("UPDATE", "the installed program started again");
    else log_line("UPDATE", "the installed program could not be started again");
}
static bool own_runner_folder(const string& dir) {   // only ever a folder of a runner's own is removed
    size_t s = dir.rfind('/');
    return s != string::npos && dir.compare(s + 1, 16, "DeepNile-update-") == 0;
}
static int update_end(int code) {
    J j = J::obj(); j.set("rollback", g_upd_rollback); j.set("code", (double)code); j.set("to", g_upd_to); j.set("at", iso_now());
    if (!make_dirs(g_data + "/updates", 0700) || !write_file(g_data + "/updates/runner.json", dn::dump(j) + "\n", 0600)) log_line("UPDATE", "runner.json could not be written");
    update_start_again();
    string dir = self_dir();
    if (own_runner_folder(dir)) remove_tree(dir);                // no web view ran here: at once
    return code == 0 ? 0 : 1;
}
static int update_run() {
    g_mode = Mode::UPDATE;
    string what = g_upd_rollback ? "the rollback" : "the update";
    log_line("UPDATE", what + " to " + printable(g_upd_to, 40) + ": the runner starts");
    string dir = self_dir(), unusable;
    if (!own_runner_folder(dir)) unusable = "the runner is not a copy in a folder of its own";
    else if (g_upd_file.empty()) unusable = "no file";
    else if (g_upd_to.empty()) unusable = "no version";
    else if (home_dir().empty()) unusable = "no home folder";
    else if (!is_dir_nolink(prog_dir())) unusable = "no program folder";
    else if (access(g_upd_file.c_str(), R_OK) != 0) unusable = "the file is not there";
    if (!unusable.empty()) {
        log_line("UPDATE", "the runner was given a plan it can't use (" + unusable + "): nothing installed");
        return update_end(1605);
    }
    if (!stop_installed(prog_dir(), g_data)) return update_end(9);   // 91.4 step 1
    // step 2: the store's file copied into the runner's folder (never run where the engine keeps it), its bytes checked
    // against its name (the SHA-256 the engine checked), then unpacked by its own setup program
    string run = dir + "/setup.run", pkg = dir + "/pkg", why;
    string base = g_upd_file.substr(g_upd_file.rfind('/') + 1), want = base.substr(0, 64);
    if (!copy_tree(g_upd_file, run, why) || chmod(run.c_str(), 0700) != 0) { log_line("UPDATE", "the file could not be copied (" + printable(why, 120) + ")"); return update_end(4); }
    if (base.size() < 64 + strlen(RUN_EXT) || sha256_file(run) != want) { log_line("UPDATE", "the file's bytes are not its name's (SHA-256): not used"); remove_tree(run); return update_end(4); }
    std::vector<string> a = {run, "--unpack", pkg};
    if (g_test) a.push_back("--test");
    std::vector<char*> av; for (auto& s : a) av.push_back(&s[0]); av.push_back(nullptr);
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 1, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
    pid_t pid = 0; int st = 0; bool ended = false;
    bool started = posix_spawn(&pid, run.c_str(), &fa, nullptr, av.data(), environ) == 0;
    posix_spawn_file_actions_destroy(&fa);
    for (int64_t until = mono_ms() + 120000; started && mono_ms() < until;) {
        pid_t w = waitpid(pid, &st, WNOHANG);
        if (w == pid) { ended = true; break; }
        usleep(100000);
    }
    if (started && !ended) { kill(pid, SIGKILL); waitpid(pid, &st, 0); }
    remove_tree(run);
    int ucode = ended && WIFEXITED(st) ? WEXITSTATUS(st) : -1;
    string info, version, size;
    J sj;
    if (ucode == 0 && read_small(pkg + "/setup.json", info) && dn::parse(info, sj) && sj.is_obj()) {
        version = sj.str("version");
        const J* sz = sj.get("size");
        if (sz && sz->is_num() && sz->n > 0) size = std::to_string((uint64_t)sz->n);
        else size = sj.str("size");
    }
    if (ucode != 0 || version.empty() || size.empty()) {
        log_line("UPDATE", "the file could not be unpacked (its setup program's exit " + std::to_string(ucode) + ")");
        remove_tree(pkg); return update_end(4);
    }
    if (version != g_upd_to) { log_line("UPDATE", "the file is version " + printable(version, 40) + ", the plan says " + printable(g_upd_to, 40) + ": not installed"); remove_tree(pkg); return update_end(4); }
    // step 3: the install's own steps; an older version only for a rollback
    g_setup_src = pkg + "/program"; g_setup_version = version; g_setup_size = strtoull(size.c_str(), nullptr, 10); g_allow_older = g_upd_rollback;
    int code = install_steps();
    remove_tree(pkg);
    return update_end(code);
}

static void install_from_page(const string& what, const J& m) {
    if (what == "remove_info") {
        J r = J::obj(); r.set("shell", "remove_info"); r.set("installed", installed_here());
        if (g_mode == Mode::FRAME && user_copy_here()) r.set("user_copy", true);   // 120.1: a dead install of this user's
        to_page(dn::dump(r));
        return;
    }
    if (what == "remove_user_copy") {                             // 120.1's steps, by the system's frame only
        if (g_mode != Mode::FRAME || !sys_installed()) { log_line("REMOVE", "remove_user_copy refused: not the system's frame"); uc_answer(false, "not here"); return; }
        if (g_uc_work.exchange(true)) return;                     // one at a time; a second word while they run is ignored
        std::thread(remove_user_copy).detach();
        return;
    }
    if (what == "remove_open") {                                  // 90.5's removal, from the program's own folder
        if (!installed_here()) return;
        std::vector<string> a = {prog_dir() + "/dn-shell", "--remove"};
        if (g_test) a.push_back("--test");
        std::vector<gchar*> av; for (auto& s : a) av.push_back((gchar*)s.c_str()); av.push_back(nullptr);
        GError* e = nullptr;
        if (g_spawn_async(prog_dir().c_str(), av.data(), nullptr, (GSpawnFlags)(G_SPAWN_STDIN_FROM_DEV_NULL | G_SPAWN_STDOUT_TO_DEV_NULL | G_SPAWN_STDERR_TO_DEV_NULL),
                          handover_child, nullptr, nullptr, &e)) log_line("REMOVE", "the removal opened from Settings");
        if (e) g_error_free(e);
        return;
    }
    if (what == "setup_start" && g_mode == Mode::SETUP && !g_work) { g_work = true; std::thread(setup_work).detach(); }
    else if (what == "setup_open" && g_mode == Mode::SETUP) handover();
    else if (what == "remove_start" && g_mode == Mode::REMOVE && !g_work) {
        g_work = true; bool id = m.flag("identity"), cv = m.flag("conversations");
        std::thread([id, cv] { remove_work(id, cv); }).detach();
    }
    else if (what == "setup_info") {
        J r = J::obj();
        r.set("mode", g_mode == Mode::SETUP ? "setup" : "remove");
        r.set("version", g_setup_version); r.set("name", "DeepNile");
        r.set("data", default_data());
        r.set("os", "linux");                                     // the page's words for this system's failures
        r.set("shell", "setup_info");
        to_page(dn::dump(r));
    }
}
