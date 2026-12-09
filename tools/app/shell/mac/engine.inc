// The channel to the engine, the frame's side (docs/program-spec.md 4, 74 and 77), and "Start it" (F01). Included by
// dn_shell.mm. One thread reads; the main thread writes the page's requests under one lock. As Linux's engine.inc, with
// macOS's calls: getpeereid for the listener's uid, SO_NOSIGPIPE, memset_s, posix_spawn.

enum { ES_DOWN = dnmac::ST_DOWN, ES_UP = dnmac::ST_UP, ES_UPDATE = dnmac::ST_UPDATE };
static std::atomic<int> g_es{ES_DOWN};
static std::atomic<bool> g_quit{false};
static int g_sock = -1;                      // the connection, or -1; closed only by the reader
static std::mutex g_sock_mu;                 // writes, and the swap of g_sock
static const size_t MAX_LINE = 4u << 20;     // the engine's own limit for a line (section 4)
static std::thread g_chan;

static void wipe(void* p, size_t n) { if (p && n) memset_s(p, n, 0, n); }   // not optimized away (C11's Annex K)

static void set_state(int s, const char* why) {
    if (g_es == s) return;
    g_es = s;
    if (why) log_line("ENGINE", why);
    dispatch_async(dispatch_get_main_queue(), ^{ tell_state(); });   // in order with the lines (one serial main queue)
}

// the whole line or nothing, within 10 s; a line not written closes the connection (the reader then says DOWN)
static bool write_all_locked(const char* p, size_t n) {
    if (g_sock < 0) return false;
    size_t off = 0;
    int64_t until = mono_ms() + 10000;
    while (off < n) {
        ssize_t k = send(g_sock, p + off, n - off, MSG_DONTWAIT);
        if (k > 0) { off += (size_t)k; continue; }
        if (k < 0 && errno == EINTR) continue;
        if (k < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            int64_t left = until - mono_ms();
            struct pollfd q{g_sock, POLLOUT, 0};
            if (left > 0 && poll(&q, 1, (int)std::min<int64_t>(left, 1000)) >= 0) continue;
        }
        shutdown(g_sock, SHUT_RDWR);
        return false;
    }
    return true;
}
static bool chan_write(const string& line) {
    string s = line + "\n";
    std::lock_guard<std::mutex> g(g_sock_mu);
    return write_all_locked(s.data(), s.size());
}
static bool chan_write_raw(const string& whole) {   // a line already ended by its newline (the hello)
    std::lock_guard<std::mutex> g(g_sock_mu);
    return write_all_locked(whole.data(), whole.size());
}
static void chan_shutdown() {
    std::lock_guard<std::mutex> g(g_sock_mu);
    if (g_sock >= 0) shutdown(g_sock, SHUT_RDWR);
}

// problems-spec 2: the frame's two faults go to the engine as report.note, held until it is up (ten at most)
static std::mutex g_note_mu;
static std::vector<string> g_notes;
static void frame_note(const J& a) {
    J q = J::obj(); q.set("v", 1); q.set("id", 999999998); q.set("op", "report.note"); q.set("a", a);
    std::lock_guard<std::mutex> g(g_note_mu);
    if (g_es == ES_UP && chan_write(dn::dump(q))) return;
    if (g_notes.size() < 10) g_notes.push_back(dn::dump(q));
}
static void notes_flush() {
    std::lock_guard<std::mutex> g(g_note_mu);
    for (auto& s : g_notes) chan_write(s);
    g_notes.clear();
}

// one connection: connect, this user's listener, hello, the lines; returns when it ends
static string g_said;                        // the last cause logged, so each new cause is logged once
static void say_once(const string& why) { if (why != g_said) { g_said = why; log_line("ENGINE", why); } }
static bool channel_once(const string& path, string& token) {   // true when it was connected
    // section 74: a Unix socket under the user's own $TMPDIR; sun_path holds 104 bytes here, and never a shorter name
    if (path.empty() || path[0] != '/' || !dnmac::sun_fits(path)) { say_once("the channel's name is not a socket's path this frame can use"); return false; }
    struct sockaddr_un a;
    memset(&a, 0, sizeof a);
    a.sun_family = AF_UNIX;
    memcpy(a.sun_path, path.c_str(), path.size() + 1);
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return false;
    fcntl(fd, F_SETFD, FD_CLOEXEC);          // macOS has no SOCK_CLOEXEC; the engine's start closes every file anyway
    int on = 1;
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
    if (connect(fd, (const struct sockaddr*)&a, (socklen_t)sizeof a) != 0) { close(fd); return false; }
    uid_t uid = (uid_t)-1; gid_t gid = (gid_t)-1;
    if (getpeereid(fd, &uid, &gid) != 0 || uid != getuid()) {   // P-I1: the token to no one else
        close(fd); say_once("the channel's listener is another user's: not used"); return false;
    }
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    { std::lock_guard<std::mutex> g(g_sock_mu); g_sock = fd; }
    {   // the hello, said by the frame alone (SH1); the token is not kept past its one use
        string hl = dnmac::hello_line(token, VERSION);
        chan_write_raw(hl);
        wipe(&hl[0], hl.size());
        wipe(&token[0], token.size());
    }
    g_said.clear();
    std::vector<char> buf(1 << 16);
    string acc; bool said_hello = false, ended = false;
    while (!g_quit && !ended) {
        struct pollfd p{fd, POLLIN, 0};
        int r = poll(&p, 1, 200);
        if (r < 0 && errno != EINTR) break;
        if (r <= 0) continue;
        ssize_t n = recv(fd, buf.data(), buf.size(), 0);
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) continue;
        if (n <= 0) break;
        acc.append(buf.data(), (size_t)n);
        size_t s = 0, k;
        while ((k = acc.find('\n', s)) != string::npos) {
            string line = acc.substr(s, k - s); s = k + 1;
            if (!said_hello) {
                J m;
                if (dn::parse(line, m) && m.is_obj() && m.get("re") && m.get("re")->is_num() && m.num("re", -1) == 0) {
                    said_hello = true;
                    if (m.flag("ok")) {
                        set_state(ES_UP, "up"); notes_flush();
                        chan_write(dnmac::pair_get_line());   // 95.5: the frame's own watch of the pairing, on every new channel
                        if (g_status_on) chan_write(dnmac::share_watch_line());   // 139.5: and of the share state, when the icon is there
                    }
                    else {
                        const J* e = m.get("err"); string code = e ? e->str("code") : "?";
                        set_state(code == "needs_update" ? ES_UPDATE : ES_DOWN, nullptr);
                        log_line("ENGINE", "hello refused: " + dnmac::printable(code, 60));
                    }
                    continue;
                }
            }
            dispatch_async(dispatch_get_main_queue(), ^{ if (!upd_line(line) && !pair_line(line) && !share_line(line)) route_line(line); });   // as it came, in order; the frame's own answers kept (93.4, 95.5, 139.5), the flyout's to it (139.6)
        }
        acc.erase(0, s);
        if (acc.size() > MAX_LINE) { log_line("ENGINE", "a line longer than 4 MiB: the connection closed"); ended = true; }
    }
    { std::lock_guard<std::mutex> g(g_sock_mu); close(g_sock); g_sock = -1; }
    if (!g_quit && g_es != ES_DOWN) set_state(ES_DOWN, "the channel ended");
    return true;
}
static void channel_loop() {
    while (!g_quit) {
        @autoreleasepool {
            string name, token;
            bool connected = false;
            if (read_small(g_run + "/channel", name) && read_small(g_run + "/token", token) && !token.empty()) connected = channel_once(name, token);
            if (!token.empty()) wipe(&token[0], token.size());
            if (g_es != ES_DOWN) set_state(ES_DOWN, nullptr);
            for (int i = 0; i < (connected ? 3 : 5) && !g_quit; i++) usleep(100000);   // after an end 300 ms, else 500 (as Windows)
        }
    }
}

// ---------------------------------------------------------------- "Start it" (F01): the engine with no terminal

static int64_t g_last_start = -100000;
// posix_spawn (77; MC-I6): a session of its own (no terminal, not the frame's group), every file of the frame's closed in
// it, stdin, stdout and stderr on /dev/null, its own folder, every signal at its default (the frame ignores some for its
// own handling, and "ignored" would pass to the child), none blocked
static bool start_engine(const char* why) {
    if (mono_ms() - g_last_start < 3000) return false;   // a second request within 3 s is not a second start
    g_last_start = mono_ms();
    string dir = dnmac::parent_dir(g_engine);
    posix_spawn_file_actions_t fa;
    posix_spawnattr_t at;
    if (posix_spawn_file_actions_init(&fa) != 0) { log_line("ENGINE", "could not be started (no spawn actions)"); return false; }
    if (posix_spawnattr_init(&at) != 0) { posix_spawn_file_actions_destroy(&fa); log_line("ENGINE", "could not be started (no spawn attributes)"); return false; }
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
    pid_t pid = 0;
    int r = bad ? EINVAL : 0;
    if (!r) {
        std::vector<string> words = {g_engine, "--data", g_data};
        for (auto& w : dnmac::split_words(g_engine_args)) words.push_back(w);   // a test's own words (--engine-args: 93.4)
        std::vector<char*> av;
        for (auto& w : words) av.push_back(&w[0]);
        av.push_back(nullptr);
        r = posix_spawn(&pid, g_engine.c_str(), &fa, &at, av.data(), *_NSGetEnviron());   // the frame's environment: its TMPDIR too
    }
    posix_spawn_file_actions_destroy(&fa);
    posix_spawnattr_destroy(&at);
    if (r != 0) { log_line("ENGINE", string("could not be started (") + strerror(r) + ")"); return false; }
    log_line("ENGINE", string(why) + ", pid " + std::to_string((int)pid));
    std::thread([pid] {                       // reaped, its end logged
        int st = 0;
        pid_t w;
        do { w = waitpid(pid, &st, 0); } while (w < 0 && errno == EINTR);
        string how = w < 0 ? string(": not waited for (") + strerror(errno) + ")"
                   : WIFEXITED(st) ? ", code " + std::to_string(WEXITSTATUS(st))
                   : WIFSIGNALED(st) ? ", by signal " + std::to_string(WTERMSIG(st)) : ", its end not known";
        log_line("ENGINE", "the engine the frame started (pid " + std::to_string((int)pid) + ") ended" + how);
    }).detach();
    return true;
}
