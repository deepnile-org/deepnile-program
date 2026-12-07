// The channel to the engine, the frame's side (docs/program-spec.md 4 and 75), and "Start it" (F01). Included by
// dn_shell.cpp. One thread reads; the main thread writes the page's requests under one lock.

enum { ES_DOWN = 0, ES_UP = 1, ES_UPDATE = 2 };
static std::atomic<int> g_es{ES_DOWN};
static std::atomic<bool> g_quit{false};
static int g_sock = -1;                      // the connection, or -1; closed only by the reader
static std::mutex g_sock_mu;                 // writes, and the swap of g_sock
static const size_t MAX_LINE = 4u << 20;     // the engine's own limit for a line (section 4)

static void set_state(int s, const char* why) {
    if (g_es == s) return;
    g_es = s;
    if (why) log_line("ENGINE", why);
    q_post(1, "");
}

// the whole line or nothing, within 10 s; a line not written closes the connection (the reader then says DOWN)
static bool write_all_locked(const string& s) {
    if (g_sock < 0) return false;
    size_t off = 0;
    int64_t until = mono_ms() + 10000;
    while (off < s.size()) {
        ssize_t n = send(g_sock, s.data() + off, s.size() - off, MSG_NOSIGNAL | MSG_DONTWAIT);
        if (n > 0) { off += (size_t)n; continue; }
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            int64_t left = until - mono_ms();
            struct pollfd p{g_sock, POLLOUT, 0};
            if (left > 0 && poll(&p, 1, (int)std::min<int64_t>(left, 1000)) >= 0) continue;
        }
        shutdown(g_sock, SHUT_RDWR);
        return false;
    }
    return true;
}
static bool chan_write(const string& line) {
    std::lock_guard<std::mutex> g(g_sock_mu);
    return write_all_locked(line + "\n");
}
static bool chan_write_raw(const string& whole) {   // a line already ended by its newline (the hello: no copy of it made)
    std::lock_guard<std::mutex> g(g_sock_mu);
    return write_all_locked(whole);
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

// program-spec 95.5: the frame watches the pairing on its own. Its device.pair.get (its own id, beside 999999995 to
// 999999999) subscribes it to the device.pair events (92.1); asked after each hello answered, so again on every new
// channel. Its answer and its watch's events are the frame's (pair_line, dn_shell.cpp), never the page's.
static const double PAIR_GET = 999999994.0;
static void pair_ask() {
    J q = J::obj(); q.set("v", 1); q.set("id", PAIR_GET); q.set("op", "device.pair.get");
    chan_write(dn::dump(q));
}
// program-spec 122.1: the frame's own watch of the share state, for the icon's menu (its pause line), asked with the
// pairing's get and asked again at the same moments; SHARE_DO is its pause and its resume. Their answers and events are
// the frame's (share_line, dn_shell.cpp), never a page's.
static const double SHARE_W = 999999993.0, SHARE_DO = 999999992.0;
static void share_ask() {
    J q = J::obj(); q.set("v", 1); q.set("id", SHARE_W); q.set("op", "share.watch");
    chan_write(dn::dump(q));
}
static int64_t g_share_due = 0;              // the refused watch is asked again at this moment (mono_ms); 0: none
static string g_share_said;                  // the refusal's code logged since the watch was last answered (once each)
// 95.5: the frame's own ids are its own: a page's request with an id of 999999990 or more is refused bad_request by the
// frame and never reaches the engine, so no answer of the page's can be taken as the frame's
static const double OWN_IDS = 999999990.0;
// 95.5 (added 3 Dec 11:50): a refused get (the terms not yet agreed) is asked again every 30 s until it is answered, and
// at once when the page's own legal.agree is answered ok. Kept on the main loop (pair_line, from_page, pair_tick).
static int64_t g_pair_due = 0;               // the refused get is asked again at this moment (mono_ms); 0: none
static string g_pair_said;                   // the refusal's code logged since the get was last answered (once each)
static std::vector<double> g_agree_ids;      // the page's legal.agree requests sent and not yet answered (8 at most)

// one connection: connect, this user's listener, hello, the lines; returns when it ends
static string g_said;                        // the last cause logged, so each new cause is logged once
static void say_once(const string& why) { if (why != g_said) { g_said = why; log_line("ENGINE", why); } }
static bool channel_once(const string& path, string& token) {   // true when it was connected
    struct sockaddr_un a{};
    a.sun_family = AF_UNIX;
    if (path.empty() || path[0] != '/' || path.size() >= sizeof a.sun_path) { say_once("the channel's name is not a socket's path this frame can use"); return false; }
    memcpy(a.sun_path, path.c_str(), path.size() + 1);
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0) return false;
    if (connect(fd, (struct sockaddr*)&a, sizeof a) != 0) { close(fd); return false; }
    struct ucred uc{}; socklen_t ul = sizeof uc;
    if (getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &uc, &ul) != 0 || uc.uid != getuid()) {   // P-I1: the token to no one else
        close(fd); say_once("the channel's listener is another user's: not used"); return false;
    }
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    { std::lock_guard<std::mutex> g(g_sock_mu); g_sock = fd; }
    {   // the hello, said by the frame alone (SH1); the token is not kept past its one use
        string hl;
        hl.reserve(token.size() * 6 + 256);
        hl = "{\"v\":1,\"id\":0,\"op\":\"hello\",\"a\":{\"token\":";
        dn::dump_str(hl, token);
        hl += ",\"client\":\"shell\",\"client_version\":\"";
        hl += VERSION;
        hl += "\",\"majors\":[1]}}\n";
        chan_write_raw(hl);
        explicit_bzero(&hl[0], hl.size());
        explicit_bzero(&token[0], token.size());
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
                    if (m.flag("ok")) { set_state(ES_UP, "up"); notes_flush(); pair_ask(); share_ask(); }
                    else {
                        const J* e = m.get("err"); string code = e ? e->str("code") : "?";
                        set_state(code == "needs_update" ? ES_UPDATE : ES_DOWN, nullptr);
                        log_line("ENGINE", "hello refused: " + printable(code, 60));
                    }
                    continue;
                }
            }
            q_post(0, line);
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
        string name, token;
        bool connected = false;
        if (read_small(g_run + "/channel", name) && read_small(g_run + "/token", token) && !token.empty()) connected = channel_once(name, token);
        if (!token.empty()) explicit_bzero(&token[0], token.size());
        if (g_es != ES_DOWN) set_state(ES_DOWN, nullptr);
        for (int i = 0; i < (connected ? 3 : 5) && !g_quit; i++) usleep(100000);   // after an end 300 ms, else 500 (as Windows)
    }
}

// ---------------------------------------------------------------- "Start it" (F01): the engine with no terminal

static int64_t g_last_start = -100000;
static void engine_child_setup(gpointer) { setsid(); }   // a session of its own: no terminal, not the frame's group (LX-I6)
static void engine_ended(GPid pid, gint status, gpointer) {
    GError* e = nullptr;
    bool ok = g_spawn_check_wait_status(status, &e);
    log_line("ENGINE", "the engine the frame started (pid " + std::to_string((int)pid) + ") ended" + (ok ? ", code 0" : ": " + printable(e ? e->message : "?", 120)));
    if (e) g_error_free(e);
    g_spawn_close_pid(pid);
}
static bool start_engine(const char* why) {
    if (mono_ms() - g_last_start < 3000) return false;   // a second request within 3 s is not a second start
    g_last_start = mono_ms();
    string dir = g_engine.substr(0, g_engine.rfind('/') == string::npos ? 0 : g_engine.rfind('/'));
    if (dir.empty()) dir = "/";
    std::vector<string> a = {g_engine, "--data", g_data};
    if (!g_engine_args.empty()) {             // a test's own words for the engine (--engine-args, with --test only: 91.3)
        gchar** w = nullptr; gint n = 0;
        if (g_shell_parse_argv(g_engine_args.c_str(), &n, &w, nullptr)) { for (gint i = 0; i < n; i++) a.push_back(w[i]); g_strfreev(w); }
    }
    std::vector<gchar*> av; for (auto& s : a) av.push_back((gchar*)s.c_str()); av.push_back(nullptr);
    GPid pid = 0; GError* e = nullptr;
    // GLib closes every descriptor above 2 in the child: the frame's lock and sockets never pass to the engine
    gboolean ok = g_spawn_async(dir.c_str(), av.data(), nullptr,
        (GSpawnFlags)(G_SPAWN_DO_NOT_REAP_CHILD | G_SPAWN_STDIN_FROM_DEV_NULL | G_SPAWN_STDOUT_TO_DEV_NULL | G_SPAWN_STDERR_TO_DEV_NULL),
        engine_child_setup, nullptr, &pid, &e);
    if (!ok) { log_line("ENGINE", string("could not be started (") + printable(e ? e->message : "?", 160) + ")"); if (e) g_error_free(e); return false; }
    g_child_watch_add(pid, engine_ended, nullptr);
    log_line("ENGINE", string(why) + ", pid " + std::to_string((int)pid));
    return true;
}
