// The updates on macOS: the frame's part and its runner (docs/program-spec.md 93; round P85). Included by dn_shell.mm
// after the frame's other parts. The engine's part is 42's own, unchanged (the checks, the store, the states, the hour);
// what is the Mac's own lives here: the installed frame (93.2), the kept bundle (93.3), the calm moment and the plan
// handed on (93.4), and the runner (93.5), a copy of this program in a temporary folder of its own that never starts
// AppKit:
//   DeepNile --update-run --update-file F --update-to V --update-app A --data D [--update-rollback] [--update-show]
//            [--test [--engine-args W] [--update-calm-s N] [--test-ls]]
// Test switches (with --test only): --update-calm-s N and --engine-args W (93.4). With --test the runner does not tell
// LaunchServices of the bundle it put in place: a suite's bundles are not the owner's (93.8); --test-ls makes it tell
// for the case's own bundle, which the case takes out of LaunchServices after (119.1).

#include <dirent.h>
#include <libproc.h>
#include <sys/mount.h>
#include <sys/proc_info.h>
#include <CommonCrypto/CommonDigest.h>

static const char* const BUNDLE_ID = "org.deepnile.app";
static const char* const DMG_EXT = "-arm64.dmg";            // 93.1: the store's name for the Mac's file
static string g_upd_file, g_upd_to, g_upd_app;               // the runner's plan
static bool g_upd_rollback = false, g_upd_show = false;

// ---------------------------------------------------------------- files and programs

static string home_dir() {
    const char* h = getenv("HOME");
    if (h && *h == '/') return h;
    struct passwd* pw = getpwuid(getuid());
    return pw && pw->pw_dir ? string(pw->pw_dir) : string();
}
static string real_path(const string& p) { char b[PATH_MAX + 1]; return !p.empty() && realpath(p.c_str(), b) ? string(b) : string(); }
static string base_name(const string& p) { size_t k = p.rfind('/'); return k == string::npos ? p : p.substr(k + 1); }
static bool is_dir_nolink(const string& p) { struct stat st; return lstat(p.c_str(), &st) == 0 && S_ISDIR(st.st_mode); }
static bool exists_nolink(const string& p) { struct stat st; return lstat(p.c_str(), &st) == 0; }
static bool remove_tree(const string& p) {   // a link is removed as a link, never followed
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
static uint64_t tree_bytes(const string& p) {   // a folder's files' sizes, links not followed
    struct stat st;
    if (lstat(p.c_str(), &st) != 0) return 0;
    if (S_ISREG(st.st_mode)) return (uint64_t)st.st_size;
    if (!S_ISDIR(st.st_mode)) return 0;
    uint64_t n = 0;
    if (DIR* d = opendir(p.c_str())) {
        while (dirent* e = readdir(d)) if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) n += tree_bytes(p + "/" + e->d_name);
        closedir(d);
    }
    return n;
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
static bool copy_file(const string& from, const string& to, mode_t mode) {   // the bytes only: no extended attribute goes with them
    int in = open(from.c_str(), O_RDONLY | O_CLOEXEC);
    int out = open(to.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, mode);
    bool ok = in >= 0 && out >= 0;
    std::vector<char> b(1 << 16);
    while (ok) {
        ssize_t n = read(in, b.data(), b.size());
        if (n == 0) break;
        if (n < 0) { if (errno == EINTR) continue; ok = false; break; }
        for (ssize_t off = 0; off < n;) { ssize_t w = write(out, b.data() + off, (size_t)(n - off)); if (w <= 0) { if (w < 0 && errno == EINTR) continue; ok = false; break; } off += w; }
    }
    if (ok && (fchmod(out, mode) != 0 || fsync(out) != 0)) ok = false;
    if (in >= 0) close(in);
    if (out >= 0 && close(out) != 0) ok = false;
    if (!ok) unlink(to.c_str());
    return ok;
}
static string sha256_file(const string& p) {   // CommonCrypto's SHA-256, read in pieces (an image is tens of MB)
    int f = open(p.c_str(), O_RDONLY | O_CLOEXEC);
    if (f < 0) return "";
    CC_SHA256_CTX c;
    CC_SHA256_Init(&c);
    std::vector<unsigned char> b(1 << 16);
    bool ok = true;
    for (;;) {
        ssize_t n = read(f, b.data(), b.size());
        if (n == 0) break;
        if (n < 0) { if (errno == EINTR) continue; ok = false; break; }
        CC_SHA256_Update(&c, b.data(), (CC_LONG)n);
    }
    close(f);
    unsigned char d[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(d, &c);
    if (!ok) return "";
    static const char* hx = "0123456789abcdef";
    string s;
    for (unsigned char x : d) { s += hx[x >> 4]; s += hx[x & 15]; }
    return s;
}
static string self_exe() {                     // this program's own file, every link resolved
    uint32_t n = 0;
    _NSGetExecutablePath(nullptr, &n);
    std::vector<char> b(n + 1, 0);
    if (_NSGetExecutablePath(b.data(), &n) != 0) return "";
    return real_path(b.data());
}
// a program started on its own (93.4, 93.5 step 8): a session of its own, every file of ours closed in it, stdin, stdout
// and stderr on /dev/null, its own folder as its working folder, every signal at its default. Never waited for: it
// outlives us.
static bool spawn_own(const string& dir, const std::vector<string>& args) {
    posix_spawn_file_actions_t fa;
    posix_spawnattr_t at;
    if (posix_spawn_file_actions_init(&fa) != 0) return false;
    if (posix_spawnattr_init(&at) != 0) { posix_spawn_file_actions_destroy(&fa); return false; }
    int bad = 0;
    bad |= posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    bad |= posix_spawn_file_actions_addopen(&fa, 1, "/dev/null", O_WRONLY, 0);
    bad |= posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
    bad |= posix_spawn_file_actions_addchdir_np(&fa, dir.c_str());
    sigset_t def, none;
    sigemptyset(&def);
    for (int s : {SIGPIPE, SIGTERM, SIGINT, SIGHUP, SIGCHLD}) sigaddset(&def, s);
    sigemptyset(&none);
    bad |= posix_spawnattr_setsigdefault(&at, &def);
    bad |= posix_spawnattr_setsigmask(&at, &none);
    bad |= posix_spawnattr_setflags(&at, (short)(POSIX_SPAWN_SETSID | POSIX_SPAWN_CLOEXEC_DEFAULT | POSIX_SPAWN_SETSIGDEF | POSIX_SPAWN_SETSIGMASK));
    std::vector<string> a = args;
    std::vector<char*> av;
    for (auto& s : a) av.push_back(&s[0]);
    av.push_back(nullptr);
    pid_t pid = 0;
    int r = bad ? EINVAL : posix_spawn(&pid, a[0].c_str(), &fa, &at, av.data(), *_NSGetEnviron());
    posix_spawn_file_actions_destroy(&fa);
    posix_spawnattr_destroy(&at);
    return r == 0;
}
// one of the system's own tools run to its end within timeout_s, its standard output kept (out: at most 1 MiB); its exit
// code, or -1 when it did not start, was ended by a signal or was stopped at its time
static int run_tool(const std::vector<string>& args, string* out, int timeout_s) {
    int pfd[2];
    if (pipe(pfd) != 0) return -1;
    fcntl(pfd[0], F_SETFD, FD_CLOEXEC);
    posix_spawn_file_actions_t fa;
    posix_spawnattr_t at;
    posix_spawn_file_actions_init(&fa);
    posix_spawnattr_init(&at);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_adddup2(&fa, pfd[1], 1);
    posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
    sigset_t def, none;
    sigemptyset(&def);
    for (int s : {SIGPIPE, SIGTERM, SIGINT, SIGHUP, SIGCHLD}) sigaddset(&def, s);
    sigemptyset(&none);
    posix_spawnattr_setsigdefault(&at, &def);
    posix_spawnattr_setsigmask(&at, &none);
    posix_spawnattr_setflags(&at, (short)(POSIX_SPAWN_CLOEXEC_DEFAULT | POSIX_SPAWN_SETSIGDEF | POSIX_SPAWN_SETSIGMASK));
    std::vector<string> a = args;
    std::vector<char*> av;
    for (auto& s : a) av.push_back(&s[0]);
    av.push_back(nullptr);
    pid_t pid = 0;
    int r = posix_spawn(&pid, a[0].c_str(), &fa, &at, av.data(), *_NSGetEnviron());
    posix_spawn_file_actions_destroy(&fa);
    posix_spawnattr_destroy(&at);
    close(pfd[1]);
    if (r != 0) { close(pfd[0]); return -1; }
    int st = 0;
    bool ended = false;
    char b[8192];
    for (int64_t until = mono_ms() + (int64_t)timeout_s * 1000; mono_ms() < until;) {
        struct pollfd q{pfd[0], POLLIN, 0};
        if (poll(&q, 1, 100) > 0) {
            ssize_t n = read(pfd[0], b, sizeof b);
            if (n > 0 && out && out->size() < (1u << 20)) out->append(b, (size_t)n);
        }
        pid_t w = waitpid(pid, &st, WNOHANG);
        if (w == pid) { ended = true; break; }
    }
    if (!ended) { kill(pid, SIGKILL); waitpid(pid, &st, 0); }
    for (ssize_t n; (n = read(pfd[0], b, sizeof b)) > 0;) if (out && out->size() < (1u << 20)) out->append(b, (size_t)n);
    close(pfd[0]);
    return ended && WIFEXITED(st) ? WEXITSTATUS(st) : -1;
}
// this user's processes whose program lies under dir (a real path): the frame, the engine, the network's children
static std::vector<pid_t> running_from(const string& dir) {
    std::vector<pid_t> out;
    int n = proc_listallpids(nullptr, 0);
    if (n <= 0 || dir.empty()) return out;
    std::vector<pid_t> pids((size_t)n + 64);
    n = proc_listallpids(pids.data(), (int)(pids.size() * sizeof(pid_t)));
    const string pre = dir + "/";
    for (int i = 0; i < n && i < (int)pids.size(); i++) {
        pid_t p = pids[(size_t)i];
        if (p <= 0 || p == getpid()) continue;
        struct proc_bsdshortinfo si;
        if (proc_pidinfo(p, PROC_PIDT_SHORTBSDINFO, 0, &si, (int)sizeof si) != (int)sizeof si || si.pbsi_uid != getuid()) continue;
        char path[PROC_PIDPATHINFO_MAXSIZE];
        if (proc_pidpath(p, path, sizeof path) <= 0) continue;
        if (strncmp(path, pre.c_str(), pre.size()) == 0) out.push_back(p);
    }
    return out;
}
static string temp_base() {                    // this user's $TMPDIR, else /tmp (93.4)
    const char* t = getenv("TMPDIR");
    string b = t && *t == '/' ? string(t) : string();
    while (b.size() > 1 && b.back() == '/') b.pop_back();
    struct stat st;
    if (!b.empty() && stat(b.c_str(), &st) == 0 && S_ISDIR(st.st_mode) && st.st_uid == getuid() && access(b.c_str(), W_OK) == 0) return b;
    return "/tmp";
}

// ---------------------------------------------------------------- the installed bundle (93.2)

static string bundle_id_of(const string& app) {
    @autoreleasepool {
        NSDictionary* d = [NSDictionary dictionaryWithContentsOfURL:[NSURL fileURLWithPath:ns_of(app + "/Contents/Info.plist")] error:nil];
        id v = d ? d[@"CFBundleIdentifier"] : nil;
        return [v isKindOfClass:[NSString class]] ? str_of((NSString*)v) : string();
    }
}
static string bundle_version_of(const string& app) {   // the engine's own release.txt (problems-spec 3's "program")
    string v;
    return read_small(app + "/Contents/Resources/release.txt", v) && dnmac::version_ok(v) ? v : string();
}
// 93.2 (UM-I2): its real path /Applications/DeepNile.app or ~/Applications/DeepNile.app, its identifier
// org.deepnile.app, its folder writable by this user; why names the first rule it fails, in words with no path
static bool installed_bundle(const string& app, string& why) {
    string real = real_path(app);
    if (real.empty()) { why = "the bundle is not there"; return false; }
    if (!dnmac::installed_place(real, real_path(home_dir()))) { why = dnmac::place_word(real); return false; }
    if (bundle_id_of(real) != BUNDLE_ID) { why = "its identifier is not org.deepnile.app"; return false; }
    if (access(dnmac::parent_dir(real).c_str(), W_OK) != 0) { why = "this user cannot replace it (its folder is not writable)"; return false; }
    return true;
}
static string my_bundle() { return dnmac::bundle_of(self_dir()); }
// 124: the word Settings is given with remove_info (dnmac::update_word over 93.2's three facts of this copy)
static const char* update_word_here() {
    string app = my_bundle(), real = app.empty() ? string() : real_path(app);
    if (real.empty()) return "place";
    return dnmac::update_word(dnmac::installed_place(real, real_path(home_dir())), bundle_id_of(real) == BUNDLE_ID,
                              access(dnmac::parent_dir(real).c_str(), W_OK) == 0);
}
static bool installed_here(string* why_out = nullptr) {
    string why, app = my_bundle();
    bool ok = false;
    if (app.empty()) why = "this program is not a bundle's";
    else ok = installed_bundle(app, why);
    if (why_out) *why_out = why;
    return ok;
}

// ---------------------------------------------------------------- the kept bundle (93.3; UM-I1)

static string update_state(string* text = nullptr) {   // the engine's update state, from its state.json
    string t;
    J j;
    if (!read_small(g_data + "/updates/state.json", t)) return "";
    if (text) *text = t;
    return dn::parse(t, j) && j.is_obj() ? j.str("state") : string();
}
// the kept bundles nobody needs go: installed.json's is kept, and in a trial (42.4b) any the engine's state names. A
// state that is not a trial keeps no bundle by its old plan (its prev_msi stays in state.json after CURRENT)
static void sweep_kept() {
    string up = g_data + "/updates", store = up + "/store", t, stext;
    J ij;
    string keep = read_small(up + "/installed.json", t) && dn::parse(t, ij) && ij.is_obj() ? ij.str("msi") : string();
    bool trial = dnmac::trial_state(update_state(&stext));
    DIR* d = opendir(store.c_str());
    if (!d) return;
    std::vector<string> names;
    while (dirent* e = readdir(d)) { string n = e->d_name; if (dnmac::kept_name(n) || dnmac::kept_tmp_name(n)) names.push_back(n); }
    closedir(d);
    int gone = 0;
    for (auto& n : names) {
        string p = store + "/" + n;
        if (!is_dir_nolink(p) || p == keep || (trial && dnmac::kept_name(n) && stext.find(n) != string::npos)) continue;
        if (remove_tree(p)) gone++;
    }
    if (gone) log_line("UPDATE", std::to_string(gone) + (gone == 1 ? " kept bundle" : " kept bundles") + " no longer needed removed from the store");
}
// at the installed frame's start (on the channel's thread, before it connects: no update.apply can be asked first):
// the bundle itself copied whole into the engine's store with ditto, installed.json naming it, when installed.json is not
// there or names another version, and the engine is not in a trial (then installed.json names N on purpose)
static void keep_bundle() {
    if (!installed_here()) return;
    string app = real_path(my_bundle()), v = bundle_version_of(app);
    string up = g_data + "/updates", store = up + "/store", t;
    if (v.empty()) { log_line("UPDATE", "the bundle's release.txt is not a version: no copy kept for a rollback"); return; }
    if (dnmac::trial_state(update_state())) { sweep_kept(); return; }
    J ij;
    bool same = read_small(up + "/installed.json", t) && dn::parse(t, ij) && ij.is_obj() && ij.str("version") == v;
    if (!same) {
        if (!make_dirs(store, 0700)) { log_line("UPDATE", "the engine's store cannot be made: no copy kept for a rollback"); return; }
        string kept = store + "/DeepNile-" + v + ".app", tmp = kept + ".tmp-" + std::to_string((int)getpid());
        if (is_dir_nolink(kept) && bundle_version_of(kept) == v && bundle_id_of(kept) == BUNDLE_ID) log_line("UPDATE", "the installed bundle " + v + " is kept already");
        else {
            remove_tree(tmp);
            int code = run_tool({"/usr/bin/ditto", app, tmp}, nullptr, 600);
            if (code != 0 || bundle_version_of(tmp) != v) {
                remove_tree(tmp);
                log_line("UPDATE", "the installed bundle could not be kept (ditto's exit " + std::to_string(code) + "): no rollback to " + v + " is possible");
                return;
            }
            remove_tree(kept);
            if (rename(tmp.c_str(), kept.c_str()) != 0) { remove_tree(tmp); log_line("UPDATE", "the kept bundle could not be put in place: no rollback to " + v + " is possible"); return; }
            log_line("UPDATE", "the installed bundle " + v + " kept for a rollback");
        }
        J j = J::obj(); j.set("version", v); j.set("msi", kept);   // 42.4b's field: the release's file on every system
        if (!write_file(up + "/installed.json", dn::dump(j) + "\n", 0600)) { log_line("UPDATE", "installed.json could not be written"); return; }
    }
    sweep_kept();
}

// ---------------------------------------------------------------- the frame's part (93.4)

static const double UPD_GET = 999999995.0, UPD_APPLY = 999999996.0;
static string g_upd_state;                   // the engine's update state as last seen
static bool g_upd_waiting = false, g_upd_asked = false;
static int64_t g_upd_next = 0;               // after a refusal, nothing is asked before this (91.7)
static int64_t g_upd_last_poll = -1000000000;
static dispatch_source_t g_upd_timer = nil;

// a copy of this program in a folder of its own, started with the plan; the frame then ends (the caller's)
static bool update_relaunch(const J& plan) {
    string tpl = temp_base() + "/DeepNile-update-XXXXXX";
    std::vector<char> tb(tpl.begin(), tpl.end());
    tb.push_back(0);
    if (!mkdtemp(tb.data())) { log_line("UPDATE", "the runner's folder could not be made"); return false; }
    string dir = tb.data(), self = self_exe();
    chmod(dir.c_str(), 0700);
    if (self.empty() || !copy_file(self, dir + "/DeepNile", 0755)) { remove_tree(dir); log_line("UPDATE", "the runner could not be copied"); return false; }
    string app = real_path(my_bundle());
    std::vector<string> a = dnmac::runner_args(dir + "/DeepNile", plan.str("msi"), plan.str("to"), app, g_data, plan.flag("rollback"), g_upd_show,
                                               g_test, g_engine_args, g_update_calm_s);
    if (!spawn_own(dir, a)) { remove_tree(dir); log_line("UPDATE", "the runner could not be started"); return false; }
    log_line("UPDATE", string(plan.flag("rollback") ? "the rollback" : "the update") + " to " + dnmac::printable(plan.str("to"), 40) + " handed to the runner; the frame ends");
    return true;
}
static void upd_request(double id, const char* op) {   // the frame's own requests (their answers never reach a page)
    J q = J::obj(); q.set("v", 1); q.set("id", id); q.set("op", op);
    chan_write(dn::dump(q));
}
static void upd_seen(const J& u) {   // the engine's update object (update.get's answer or the watch's section)
    g_upd_state = u.str("state", "");
    g_upd_waiting = u.flag("waiting");
    if (g_upd_state != "STAGED" && g_upd_state != "ROLLING_BACK") g_upd_asked = false;
}
static bool upd_away() {   // 93.4: the window not in front: hidden, closed to the background, not the key window
    return g_hidden || !g_win || !g_win.visible || !g_win.keyWindow || !NSApp.active;
}
// every second, on the main queue: the state asked now and then; a rollback at once, an update at a calm moment; only
// the installed frame asks (UM-I2)
static void upd_tick() {
    int64_t now = mono_ms();
    if (g_es != ES_UP || g_upd_asked || g_quitting || now < g_upd_next) return;
    if (now - g_upd_last_poll >= (g_test ? 2000 : 30000)) { g_upd_last_poll = now; upd_request(UPD_GET, "update.get"); }
    bool go = g_upd_state == "ROLLING_BACK";
    if (!go && g_upd_state == "STAGED" && !g_upd_waiting) {
        double idle = CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateCombinedSessionState, kCGAnyInputEventType);
        go = dnmac::calm_now(upd_away(), idle, g_update_calm_s);
    }
    if (!go || !installed_here()) return;
    g_upd_asked = true;
    log_line("UPDATE", g_upd_state == "ROLLING_BACK" ? "update.apply asked (the engine is rolling back)" : "update.apply asked (a calm moment)");
    upd_request(UPD_APPLY, "update.apply");
}
static void upd_start() {
    g_upd_timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
    dispatch_source_set_timer(g_upd_timer, dispatch_time(DISPATCH_TIME_NOW, (int64_t)NSEC_PER_SEC), NSEC_PER_SEC, NSEC_PER_SEC / 10);
    dispatch_source_set_event_handler(g_upd_timer, ^{ upd_tick(); });
    dispatch_resume(g_upd_timer);
}
// "Restart to update" (42.4c), from the page: no calm moment is waited for; the new version opens its window
static void upd_now() {
    if (g_es != ES_UP) return;
    log_line("UPDATE", "the owner asked to restart to update");
    string why;
    if (!installed_here(&why)) { log_line("UPDATE", "this program is not installed (" + why + "): an update can't be applied by it"); return; }
    g_upd_show = true;
    g_upd_asked = true;
    log_line("UPDATE", "update.apply asked (the owner's restart)");
    upd_request(UPD_APPLY, "update.apply");
}
static void upd_quit() {   // the engine asked to stop, then the frame ends (Linux's quit_all)
    J q = J::obj(); q.set("v", 1); q.set("id", 999999999); q.set("op", "engine.quit");
    if (g_es == ES_UP) chan_write(dn::dump(q));
    quit_frame("the update was handed to its runner: the engine asked to stop, the frame ends");
}
// an engine line, on the main queue: the frame's own answers taken here (true); a state change's update section read
// and passed on to the page (false)
static bool upd_line(const string& line) {
    if (line.find("99999999") == string::npos && line.find("state.changed") == string::npos) return false;
    J m;
    if (!dn::parse(line, m) || !m.is_obj()) return false;
    const J* re = m.get("re");
    if (re && re->is_num() && (re->n == UPD_GET || re->n == UPD_APPLY)) {
        if (re->n == UPD_GET) { if (m.flag("ok") && m.get("r")) upd_seen(*m.get("r")); return true; }
        if (m.flag("ok") && m.get("r") && update_relaunch(*m.get("r"))) { upd_quit(); return true; }
        const J* er = m.get("err");
        const J* ed = er ? er->get("d") : nullptr;   // the code and the engine's why (apply_after, waiting, no_previous)
        string why = ed && ed->is_obj() ? ed->str("why") : string();
        log_line("UPDATE", "update.apply: " + (er ? dnmac::printable(er->str("code"), 60) : string("not started")) + (why.empty() ? string() : " (" + dnmac::printable(why, 40) + ")") + "; asked again later");
        g_upd_asked = false;
        g_upd_show = false;
        g_upd_next = mono_ms() + dnmac::retry_ms(g_update_calm_s, g_test);
        return true;
    }
    if (m.str("ev") == "state.changed") if (const J* d = m.get("d")) if (const J* u = d->get("update")) if (u->is_obj()) upd_seen(*u);
    return false;
}
// at a frame's start (UP26 on the Mac): the copies a runner left in this user's temporary folders (killed, a power cut),
// older than 10 minutes and from which nothing runs, go
static void sweep_old_copies() {
    int gone = 0, kept = 0;
    std::vector<string> bases = {temp_base()};
    if (real_path(bases[0]) != real_path("/tmp")) bases.push_back("/tmp");
    time_t now = time(nullptr);
    for (auto& b : bases) {
        DIR* d = opendir(b.c_str());
        if (!d) continue;
        std::vector<string> names;
        while (dirent* e = readdir(d)) { string n = e->d_name; if (n.compare(0, 16, "DeepNile-update-") == 0 && n.size() > 16) names.push_back(n); }
        closedir(d);
        for (auto& n : names) {
            string p = b + "/" + n;
            struct stat st;
            if (lstat(p.c_str(), &st) != 0 || !S_ISDIR(st.st_mode) || st.st_uid != getuid() || now - st.st_mtime < 600) continue;
            if (!running_from(real_path(p)).empty()) { kept++; continue; }
            if (remove_tree(p)) gone++; else kept++;
        }
    }
    if (gone || kept) log_line("START", "the temporary copies left before: " + std::to_string(gone) + " removed, " + std::to_string(kept) + " still in use");
}

// ---------------------------------------------------------------- the runner (93.5; UM-I3 to UM-I6)

// step 2: whatever runs from the bundle stops: TERM, KILL after 10 s; 3 when one still runs 5 s after that
static int stop_installed(const string& app) {
    string mac = app + "/Contents/MacOS";
    std::vector<pid_t> now = running_from(mac);
    if (now.empty()) return 0;
    log_line("UPDATE", "the installed program is running: asked to stop (" + std::to_string(now.size()) + (now.size() == 1 ? " process)" : " processes)"));
    for (pid_t p : now) kill(p, SIGTERM);
    for (int i = 0; i < 100; i++) { if (running_from(mac).empty()) return 0; usleep(100000); }
    for (pid_t p : running_from(mac)) kill(p, SIGKILL);
    log_line("UPDATE", "the installed program did not stop in 10 s: ended");
    for (int i = 0; i < 50; i++) { if (running_from(mac).empty()) return 0; usleep(100000); }
    log_line("UPDATE", "a program of the installed bundle outlived its end: nothing replaced");
    return 3;
}
static string mount_point_of(const string& out) {   // hdiutil attach -plist's answer: the first entity's mount point
    size_t k = out.find("<?xml");
    if (k == string::npos) return "";
    @autoreleasepool {
        NSData* d = [NSData dataWithBytes:out.data() + k length:out.size() - k];
        id pl = [NSPropertyListSerialization propertyListWithData:d options:NSPropertyListImmutable format:nil error:nil];
        id ents = [pl isKindOfClass:[NSDictionary class]] ? ((NSDictionary*)pl)[@"system-entities"] : nil;
        if (![ents isKindOfClass:[NSArray class]]) return "";
        for (id e in (NSArray*)ents) {
            if (![e isKindOfClass:[NSDictionary class]]) continue;
            id mp = ((NSDictionary*)e)[@"mount-point"];
            if ([mp isKindOfClass:[NSString class]]) return str_of((NSString*)mp);
        }
    }
    return "";
}
static void detach_image(const string& mount) {
    if (run_tool({"/usr/bin/hdiutil", "detach", "-quiet", mount}, nullptr, 60) == 0) return;
    if (run_tool({"/usr/bin/hdiutil", "detach", "-quiet", "-force", mount}, nullptr, 60) != 0) log_line("UPDATE", "the disk image could not be detached");
}
static string team_of(const string& app) {   // the Team ID the bundle is signed with, or "" (a lab build: ad hoc or unsigned)
    string t;
    SecStaticCodeRef code = nullptr;
    CFDictionaryRef info = nullptr;
    @autoreleasepool {
        NSURL* u = [NSURL fileURLWithPath:ns_of(app)];
        if (SecStaticCodeCreateWithPath((__bridge CFURLRef)u, kSecCSDefaultFlags, &code) == errSecSuccess
            && SecCodeCopySigningInformation(code, kSecCSSigningInformation, &info) == errSecSuccess && info) {
            CFTypeRef tid = CFDictionaryGetValue(info, kSecCodeInfoTeamIdentifier);
            if (tid && CFGetTypeID(tid) == CFStringGetTypeID()) t = str_of((__bridge NSString*)tid);
        }
    }
    if (info) CFRelease(info);
    if (code) CFRelease(code);
    return t;
}
static bool signed_by(const string& app, const string& team) {   // UM-I6: the new bundle signed by that Team ID, checked whole
    for (char ch : team) if (!isalnum((unsigned char)ch)) return false;   // Apple's Team IDs: letters and digits only
    bool ok = false;
    SecStaticCodeRef code = nullptr;
    SecRequirementRef req = nullptr;
    @autoreleasepool {
        NSURL* u = [NSURL fileURLWithPath:ns_of(app)];
        NSString* r = ns_of("anchor apple generic and certificate leaf[subject.OU] = \"" + team + "\"");
        if (SecStaticCodeCreateWithPath((__bridge CFURLRef)u, kSecCSDefaultFlags, &code) == errSecSuccess
            && SecRequirementCreateWithString((__bridge CFStringRef)r, kSecCSDefaultFlags, &req) == errSecSuccess)
            ok = SecStaticCodeCheckValidity(code, (SecCSFlags)(kSecCSCheckAllArchitectures | kSecCSCheckNestedCode | kSecCSStrictValidate), req) == errSecSuccess;
    }
    if (req) CFRelease(req);
    if (code) CFRelease(code);
    return ok;
}
// 93.6: what a runner cut by a power loss left beside DeepNile.app goes
static void sweep_beside(const string& parent) {
    DIR* d = opendir(parent.c_str());
    if (!d) return;
    std::vector<string> names;
    while (dirent* e = readdir(d)) { string n = e->d_name; if (dnmac::beside_name(n)) names.push_back(n); }
    closedir(d);
    for (auto& n : names) if (is_dir_nolink(parent + "/" + n) && remove_tree(parent + "/" + n)) log_line("UPDATE", "a folder an earlier runner left beside the program removed");
}
// steps 3 to 6: the new bundle beside the old one, checked, swapped in; 0 or 93.6's code
static int update_swap(const string& dir) {
    string parent = dnmac::parent_dir(g_upd_app), pid = std::to_string((int)getpid());
    string fresh = parent + "/.DeepNile-new-" + pid + ".app", old = parent + "/.DeepNile-old-" + pid + ".app";
    string img = dir + "/update.dmg", src, mount;
    sweep_beside(parent);
    auto done = [&](int code) {
        if (!mount.empty()) detach_image(mount);
        unlink(img.c_str());
        if (code != 0) remove_tree(fresh);
        return code;
    };
    if (is_dir_nolink(g_upd_file)) {           // a kept bundle: the rollback to the first-installed version
        if (!dnmac::kept_name(base_name(g_upd_file))) { log_line("UPDATE", "the file is not a kept bundle's folder: not used"); return 4; }
        src = g_upd_file;
    } else {                                   // a disk image from the engine's store
        string want = dnmac::store_sha(base_name(g_upd_file), DMG_EXT);
        if (want.empty()) { log_line("UPDATE", "the file's name is not a store's disk image: not used"); return 4; }
        if (!copy_file(g_upd_file, img, 0600)) { log_line("UPDATE", "the disk image could not be copied"); return done(4); }
        if (sha256_file(img) != want) { log_line("UPDATE", "the file's bytes are not its name's (SHA-256): not used"); return done(4); }
        string out;
        int rc = run_tool({"/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountrandom", dir, "-plist", img}, &out, 180);
        mount = rc == 0 ? mount_point_of(out) : string();
        if (mount.empty()) { log_line("UPDATE", "the disk image could not be attached (hdiutil's exit " + std::to_string(rc) + ")"); return done(4); }
        src = mount + "/DeepNile.app";
        if (!is_dir_nolink(src)) { log_line("UPDATE", "the disk image holds no DeepNile.app"); return done(4); }
    }
    struct statfs fs;
    uint64_t free_b = statfs(parent.c_str(), &fs) == 0 ? (uint64_t)fs.f_bavail * fs.f_bsize : 0, size = tree_bytes(src);
    if (!dnmac::room_ok(free_b, size)) {
        log_line("UPDATE", "not enough room on the disk (" + std::to_string((2 * size + (50ull << 20)) >> 20) + " MB needed, " + std::to_string(free_b >> 20) + " MB free): nothing replaced");
        return done(10);
    }
    int rc = run_tool({"/usr/bin/ditto", src, fresh}, nullptr, 600);
    if (rc != 0) { log_line("UPDATE", "the new bundle could not be copied (ditto's exit " + std::to_string(rc) + "): nothing replaced"); return done(5); }
    if (!mount.empty()) { detach_image(mount); mount.clear(); }
    // step 4 (UM-I6)
    string id = bundle_id_of(fresh), v = bundle_version_of(fresh), have = bundle_version_of(g_upd_app);
    if (id != BUNDLE_ID || v != g_upd_to) {
        log_line("UPDATE", "the new bundle is version " + (v.empty() ? string("(none)") : v) + (id == BUNDLE_ID ? "" : ", its identifier not org.deepnile.app") + ", the plan says " + g_upd_to + ": not installed");
        return done(4);
    }
    if (!g_upd_rollback && !have.empty() && dnmac::vcmp(v, have) < 0) { log_line("UPDATE", "an update older than the installed version (" + have + "): nothing changed"); return done(11); }
    string team = team_of(g_upd_app);
    if (team.empty()) log_line("UPDATE", "this frame has no Team ID (a lab build): the new bundle's signature is not checked");
    else if (!signed_by(fresh, team)) { log_line("UPDATE", "the new bundle is not signed by this frame's Team ID: not installed"); return done(7); }
    // step 5 (UM-I4): one swap; on a volume that cannot swap, two renames
    if (renamex_np(fresh.c_str(), g_upd_app.c_str(), RENAME_SWAP) == 0) remove_tree(fresh);   // fresh now holds the old one
    else if (errno == ENOTSUP) {
        if (rename(g_upd_app.c_str(), old.c_str()) != 0) { log_line("UPDATE", string("the old bundle could not be moved (") + strerror(errno) + ")"); return done(6); }
        if (rename(fresh.c_str(), g_upd_app.c_str()) != 0) {
            int err = errno;
            rename(old.c_str(), g_upd_app.c_str());
            log_line("UPDATE", string("the new bundle could not be put in place (") + strerror(err) + "): the old one put back");
            return done(6);
        }
        remove_tree(old);
    } else { log_line("UPDATE", string("the swap failed (") + strerror(errno) + "): the old bundle in place"); return done(6); }
    log_line("UPDATE", "installed " + v + (have.empty() ? string() : " over " + have) + (g_upd_rollback ? " (a rollback)" : ""));
    // step 6: the Finder and the Dock see the new version (not a test's, a suite's bundles not being the owner's, unless
    // the test asked with --test-ls for its own case's bundle: 119.1)
    if (!g_test || g_test_ls) {
        OSStatus ls;
        @autoreleasepool { ls = LSRegisterURL((__bridge CFURLRef)[NSURL fileURLWithPath:ns_of(g_upd_app)], true); }
        log_line("UPDATE", "LaunchServices told the bundle changed (status " + std::to_string((int)ls) + ")");
    }
    return done(0);
}
// step 8: the installed program started again, in the background unless the owner asked; only an installed bundle
static void update_start_again() {
    string why, exe = g_upd_app + "/Contents/MacOS/DeepNile";
    if (g_upd_app.empty() || !installed_bundle(g_upd_app, why) || access(exe.c_str(), X_OK) != 0) { log_line("UPDATE", "no installed program to start again"); return; }
    std::vector<string> a = {exe};
    if (!g_upd_show) a.push_back("--background");
    a.push_back("--data");
    a.push_back(g_data);
    dnmac::test_tail(a, g_test, g_engine_args, g_update_calm_s);
    if (spawn_own(dnmac::parent_dir(exe), a)) log_line("UPDATE", "the installed program started again");
    else log_line("UPDATE", "the installed program could not be started again");
}
// steps 7, 8 and 9, the end of every path (UM-I5)
static int update_end(int code) {
    J j = J::obj(); j.set("rollback", g_upd_rollback); j.set("code", (double)code); j.set("to", g_upd_to); j.set("at", iso_now());
    if (!make_dirs(g_data + "/updates", 0700) || !write_file(g_data + "/updates/runner.json", dn::dump(j) + "\n", 0600)) log_line("UPDATE", "runner.json could not be written");
    update_start_again();
    string dir = self_dir();
    if (dnmac::runner_folder(dir) && !remove_tree(dir)) log_line("UPDATE", "the runner's folder could not be removed (the sweep takes it later)");
    return code == 0 ? 0 : 1;
}
static int update_run() {
    log_line("UPDATE", string(g_upd_rollback ? "the rollback" : "the update") + " to " + dnmac::printable(g_upd_to, 40) + ": the runner starts (dn-shell " + VERSION + ", round " + ROUND + ")");
    string dir = self_dir(), unusable, why;
    if (!dnmac::runner_folder(dir)) unusable = "the runner is not a copy in a folder of its own";
    else if (g_upd_file.empty()) unusable = "no file";
    else if (!dnmac::version_ok(g_upd_to)) unusable = "no version";
    else if (g_upd_app.empty() || !installed_bundle(g_upd_app, why)) unusable = "no installed bundle" + (why.empty() ? string() : ": " + why);
    else if (!exists_nolink(g_upd_file)) unusable = "the file is not there";
    if (!unusable.empty()) {
        log_line("UPDATE", "the runner was given a plan it can't use (" + unusable + "): nothing installed");
        return update_end(1605);
    }
    g_upd_app = real_path(g_upd_app);
    int code = stop_installed(g_upd_app);
    if (code == 0) code = update_swap(dir);
    return update_end(code);
}
