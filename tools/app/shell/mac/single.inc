// One window a user and data folder (docs/program-spec.md 77; SH8; MC-I2). Included by dn_shell.mm.
// A second open through LaunchServices (the Finder, the Dock, Spotlight) never makes a second process: the running app
// is brought forward and its delegate's applicationShouldHandleReopen shows the window (dn_shell.mm). A second process
// started any other way follows section 75's lock and socket: <data>/run/shell.lock (flock, held for the frame's life)
// decides who is first; the first listens on <data>/run/shell.sock and a second start asks it to show its window, then
// ends, before AppKit starts (so it never shows a Dock icon).

static int g_lock_fd = -1, g_run_fd = -1, g_one_fd = -1;
static dispatch_source_t g_one_src = nil;

static bool peer_is_me(int fd) { uid_t u = (uid_t)-1; gid_t g = (gid_t)-1; return getpeereid(fd, &u, &g) == 0 && u == getuid(); }
static void no_sigpipe(int fd) { int on = 1; setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on); }

// a socket's address in the run folder: its whole path, or its name alone when the path does not fit sun_path's 104
// bytes (then used with the run folder as the working folder: in_run). Linux reaches it through /proc/self/fd/N/.
static bool sock_addr(const char* name, struct sockaddr_un& a, socklen_t& len, bool& relative) {
    memset(&a, 0, sizeof a);
    a.sun_family = AF_UNIX;
    string p = g_run + "/" + name;
    relative = false;
    if (!dnmac::sun_fits(p)) { if (g_run_fd < 0) return false; p = name; relative = true; }
    memcpy(a.sun_path, p.c_str(), p.size() + 1);
    len = (socklen_t)(offsetof(struct sockaddr_un, sun_path) + p.size() + 1);
    a.sun_len = (unsigned char)len;
    return true;
}
// one call with the run folder as the working folder, for a relative address only; called at the start, before any
// thread of the frame's runs, and by a second start (which has no other thread): no relative path of anyone else's moves
static int in_run(bool relative, int (^call)(void)) {
    if (!relative) return call();
    int here = open(".", O_RDONLY | O_CLOEXEC);
    if (here < 0) return -1;
    if (fchdir(g_run_fd) != 0) { int e = errno; close(here); errno = e; return -1; }
    int r = call();
    int e = errno;
    (void)fchdir(here);
    close(here);
    errno = e;
    return r;
}

// 0: this frame is the first (the lock taken); 1: another frame holds it; 2: the lock cannot be used
static int single_take() {
    if (!make_dirs(g_run, 0700)) { log_line("FAILED", "the run folder cannot be made"); return 2; }
    g_run_fd = open(g_run.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    g_lock_fd = open((g_run + "/shell.lock").c_str(), O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (g_lock_fd < 0) { log_line("FAILED", string("the frame's lock cannot be opened (") + strerror(errno) + ")"); return 2; }
    if (flock(g_lock_fd, LOCK_EX | LOCK_NB) == 0) return 0;
    if (errno == EWOULDBLOCK) return 1;
    log_line("FAILED", string("the frame's lock cannot be taken (") + strerror(errno) + ")");
    return 2;
}

// a second start: the first window brought forward, then the end (it never makes a window). macOS has no activation
// token for the line; the first frame asks the system for the focus itself.
static int single_second() {
    if (g_background) { log_line("SECOND", "a second start in the background: the first goes on"); return 0; }
    const string line = "show\n";
    int64_t until = mono_ms() + 5000;
    while (mono_ms() < until) {                  // the first may still be starting: tried again for up to 5 s
        struct sockaddr_un a; socklen_t al = 0; bool rel = false;
        if (!sock_addr("shell.sock", a, al, rel)) break;
        int fd = socket(AF_UNIX, SOCK_STREAM, 0);
        if (fd < 0) break;
        fcntl(fd, F_SETFD, FD_CLOEXEC);
        no_sigpipe(fd);
        int c = in_run(rel, ^int { return connect(fd, (const struct sockaddr*)&a, al); });
        if (c == 0 && peer_is_me(fd)) {
            ssize_t put = send(fd, line.data(), line.size(), 0);
            string got;
            while (put == (ssize_t)line.size() && got.find('\n') == string::npos && mono_ms() < until) {
                struct pollfd p{fd, POLLIN, 0};
                int r = poll(&p, 1, (int)std::max<int64_t>(1, until - mono_ms()));
                if (r <= 0) break;
                char b[64]; ssize_t n = recv(fd, b, sizeof b, 0);
                if (n <= 0) break;
                got.append(b, (size_t)n);
            }
            close(fd);
            if (got == "ok\n") { log_line("SECOND", "a second start brought the first window forward"); return 0; }
            break;
        }
        close(fd);
        usleep(100000);
    }
    log_line("SECOND", "the first frame did not answer: nothing shown");
    return 1;
}

// the first frame's side: each request served on a queue of its own, at most 512 bytes and one line within 2 s; the
// window shown on the main thread, then "ok"
static void one_serve(int c) {
    fcntl(c, F_SETFL, fcntl(c, F_GETFL) & ~O_NONBLOCK);   // BSD's accept gives the listener's O_NONBLOCK
    string buf;
    int64_t until = mono_ms() + 2000;
    bool whole = false;
    while (mono_ms() < until && buf.size() <= 512) {
        struct pollfd p{c, POLLIN, 0};
        int r = poll(&p, 1, (int)std::max<int64_t>(1, until - mono_ms()));
        if (r <= 0) break;
        char b[600]; ssize_t n = recv(c, b, sizeof b, 0);
        if (n <= 0) break;
        buf.append(b, (size_t)n);
        if (buf.find('\n') != string::npos) { whole = true; break; }
    }
    size_t k = buf.find('\n');
    string tok;
    if (whole && k <= 512 && dnmac::parse_show(buf.substr(0, k), tok)) {
        dispatch_sync(dispatch_get_main_queue(), ^{ show_window(); });
        ssize_t put = send(c, "ok\n", 3, 0);
        (void)put;
    }
    else if (!whole) log_line("REFUSED", buf.size() > 512 ? "a second start's request too long" : "a second start's request that never came whole");
    else log_line("REFUSED", "a second start's request the frame does not know");
    close(c);
}
static void one_accept() {
    while (true) {
        int c = accept(g_one_fd, nullptr, nullptr);
        if (c < 0) return;                       // EAGAIN: no more waiting (the listener does not block)
        fcntl(c, F_SETFD, FD_CLOEXEC);
        no_sigpipe(c);
        if (!peer_is_me(c)) { close(c); log_line("REFUSED", "a second start of another user"); continue; }
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ one_serve(c); });
    }
}
// a listening socket in the run folder, 0600, this user's; one left by an earlier frame is removed first (the lock is ours)
static int listen_in_run(const char* name) {
    struct sockaddr_un a; socklen_t al = 0; bool rel = false;
    if (!sock_addr(name, a, al, rel)) { errno = ENAMETOOLONG; return -1; }
    unlinkat(g_run_fd, name, 0);
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    fcntl(fd, F_SETFD, FD_CLOEXEC);
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    mode_t old = umask(0177);
    int r = in_run(rel, ^int { return bind(fd, (const struct sockaddr*)&a, al); });
    umask(old);
    if (r != 0 || fchmodat(g_run_fd, name, 0600, 0) != 0 || listen(fd, 8) != 0) { int e = errno; close(fd); errno = e; return -1; }
    return fd;
}
static dispatch_source_t listen_source(int fd, void (^on_ready)(void)) {   // accepts on the main queue
    dispatch_source_t s = dispatch_source_create(DISPATCH_SOURCE_TYPE_READ, (uintptr_t)fd, 0, dispatch_get_main_queue());
    dispatch_source_set_event_handler(s, on_ready);
    dispatch_resume(s);
    return s;
}
static void single_listen() {
    g_one_fd = listen_in_run("shell.sock");
    if (g_one_fd < 0) { log_line("FAILED", string("the frame's socket cannot be made (") + strerror(errno) + "): a second start cannot bring this window forward"); return; }
    g_one_src = listen_source(g_one_fd, ^{ one_accept(); });
}
static void single_close() {
    if (g_one_src) { dispatch_source_cancel(g_one_src); g_one_src = nil; }
    if (g_one_fd >= 0) { close(g_one_fd); unlinkat(g_run_fd, "shell.sock", 0); }
    g_one_fd = -1;
    if (g_lock_fd >= 0) close(g_lock_fd);       // the lock let go last
    g_lock_fd = -1;
}
