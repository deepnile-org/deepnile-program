// One window a user and data folder (docs/program-spec.md 75; SH8; LX-I2). Included by dn_shell.cpp.
// <data>/run/shell.lock (flock, held for the frame's life) decides who is first; the first listens on
// <data>/run/shell.sock and a second start asks it to show its window, then ends.

static int g_lock_fd = -1, g_run_fd = -1, g_one_fd = -1;
static guint g_one_src = 0;

// the socket's address: its path, or through the run folder's own descriptor when the path is too long for sun_path
static bool sock_addr(const string& name, int dirfd, struct sockaddr_un& a, socklen_t& len) {
    memset(&a, 0, sizeof a);
    a.sun_family = AF_UNIX;
    string p = g_run + "/" + name;
    if (p.size() >= sizeof a.sun_path) {
        if (dirfd < 0) return false;
        p = "/proc/self/fd/" + std::to_string(dirfd) + "/" + name;
        if (p.size() >= sizeof a.sun_path) return false;
    }
    memcpy(a.sun_path, p.c_str(), p.size() + 1);
    len = (socklen_t)(offsetof(struct sockaddr_un, sun_path) + p.size() + 1);
    return true;
}
static bool peer_is_me(int fd) {
    struct ucred uc{}; socklen_t ul = sizeof uc;
    return getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &uc, &ul) == 0 && uc.uid == getuid();
}

// 0: this frame is the first (the lock taken); 1: another frame holds it; 2: the lock cannot be used
static int single_take() {
    if (!make_dirs(g_run, 0700)) { log_line("FAILED", "the run folder cannot be made"); return 2; }
    g_run_fd = open(g_run.c_str(), O_PATH | O_DIRECTORY | O_CLOEXEC);
    g_lock_fd = open((g_run + "/shell.lock").c_str(), O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (g_lock_fd < 0) { log_line("FAILED", string("the frame's lock cannot be opened (") + strerror(errno) + ")"); return 2; }
    if (flock(g_lock_fd, LOCK_EX | LOCK_NB) == 0) return 0;
    if (errno == EWOULDBLOCK) return 1;
    log_line("FAILED", string("the frame's lock cannot be taken (") + strerror(errno) + ")");
    return 2;
}

// a second start: the first window brought forward with this start's activation token, then the end (it never makes a window)
static string activation_token() {
    for (const char* v : {"XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID"}) {
        const char* t = getenv(v);
        if (!t || !*t || strlen(t) > 256) continue;
        bool ok = true;
        for (const char* c = t; *c; c++) if (*c < 0x21 || *c > 0x7e) ok = false;
        if (ok) return t;
    }
    return "";
}
static int single_second() {
    if (g_background) { log_line("SECOND", "a second start in the background: the first goes on"); return 0; }
    // 137.4: a start that holds a friend's link hands the first frame its nine digits, or the fact of a link that is
    // not whole: never the address (LK-I4). 140.5: a keyed link's 121 characters go as `linkk <text> [token]`; the line
    // is one buffer that never grows, wiped below (140.6). 142: the Credits place's address link goes as
    // `linka <40 characters> [token]`, one that is not whole as `linkabad [token]`
    bool linked = g_link.on, credits = g_link.credits;
    string line; line.reserve(8 + dnlink::INVITE_CHARS + 1 + 256 + 2);
    if (!linked) line += "show";
    else if (g_link.bad) line += credits ? "linkabad" : "linkbad";
    else if (!g_link.to.empty()) { line += "linka "; line += g_link.to; }
    else if (!g_link.invite.empty()) { line += "linkk "; line += g_link.invite; }
    else { line += "link "; line += g_link.code; }
    link_wipe();
    string tok = activation_token();
    if (!tok.empty()) { line += ' '; line += tok; }
    line += '\n';
    int64_t until = mono_ms() + 5000;
    while (mono_ms() < until) {                 // the first may still be starting: tried again for up to 5 s
        struct sockaddr_un a; socklen_t al = 0;
        if (!sock_addr("shell.sock", g_run_fd, a, al)) break;
        int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (fd < 0) break;
        if (connect(fd, (struct sockaddr*)&a, al) == 0 && peer_is_me(fd)) {
            ssize_t put = send(fd, line.data(), line.size(), MSG_NOSIGNAL);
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
            dnlink::wipe(line);
            if (got == "ok\n") {
                log_line("SECOND", !linked ? "a second start brought the first window forward" :
                                   credits ? "a second start handed a credits link to the first window" : "a second start handed a friend's link to the first window");
                return 0;
            }
            break;
        }
        close(fd);
        usleep(100000);
    }
    dnlink::wipe(line);
    log_line("SECOND", "the first frame did not answer: nothing shown");
    return 1;
}

// the first frame's side: a request read on the main loop, at most 512 bytes within 2 s (the longest whole line is
// `linkk`, its 121 characters and a token of 256: 384 bytes). 140.6: a request may hold an invite's text, so what was
// read is wiped at every end: the connection's buffer (reserved once, so it never leaves a copy behind) and the
// read's own bytes
struct OneConn { int fd; string buf; guint io; guint timer; };
static void one_end(OneConn* c) {
    if (c->io) g_source_remove(c->io);
    if (c->timer) g_source_remove(c->timer);
    close(c->fd);
    dnlink::wipe(c->buf);
    delete c;
}
static gboolean one_timeout(gpointer p) { OneConn* c = (OneConn*)p; c->timer = 0; log_line("REFUSED", "a second start's request that never came whole"); one_end(c); return G_SOURCE_REMOVE; }
static gboolean one_read(gint, GIOCondition, gpointer p) {
    OneConn* c = (OneConn*)p;
    char b[600];
    ssize_t n = recv(c->fd, b, sizeof b, 0);
    if (n < 0 && (errno == EAGAIN || errno == EINTR)) return G_SOURCE_CONTINUE;
    if (n <= 0) { c->io = 0; one_end(c); return G_SOURCE_REMOVE; }
    c->buf.append(b, (size_t)n);
    { volatile char* vb = b; for (size_t i = 0; i < sizeof b; i++) vb[i] = 0; }   // 140.6
    size_t k = c->buf.find('\n');
    if (k == string::npos) {
        if (c->buf.size() > 512) { log_line("REFUSED", "a second start's request too long"); c->io = 0; one_end(c); return G_SOURCE_REMOVE; }
        return G_SOURCE_CONTINUE;
    }
    string line = c->buf.substr(0, k);
    string tok;
    bool ok = line == "show";
    // 137.4: "link NNNNNNNNN [token]" and "linkbad [token]" beside "show [token]": the word, then the token's rule
    // 140.5: "linkk <121 characters> [token]", a keyed link's invite, read again by the one reader before it is
    // believed (LK-I11); never logged, wiped below
    // 142: "linka <40 hexadecimal characters> [token]", the Credits place's address link, its characters checked
    // again by the one reader (address_text); "linkabad [token]", one that is not whole. An address is never logged
    int linked = 0;                              // 1 a friend's link, 2 one that is not whole, 3 a keyed one, 4 an address link, 5 one that is not whole
    string code, invite, to, rest;
    const size_t kend = 6 + dnlink::INVITE_CHARS;   // "linkk " and the text
    const size_t aend = 6 + dnlink::ADDRESS_CHARS;  // "linka " and the address
    if (line.compare(0, 5, "link ") == 0 && line.size() >= 14 && (line.size() == 14 || line[14] == ' ')) { code = line.substr(5, 9); linked = dnlink::nine_digits(code) ? 1 : 0; rest = line.size() > 15 ? line.substr(15) : string(); if (line.size() == 15) linked = 0; }
    else if (line.compare(0, 6, "linkk ") == 0 && line.size() >= kend && (line.size() == kend || line[kend] == ' ')) { invite = line.substr(6, dnlink::INVITE_CHARS); linked = dnlink::invite_ok(invite) ? 3 : 0; rest = line.size() > kend + 1 ? line.substr(kend + 1) : string(); if (line.size() == kend + 1) linked = 0; }
    else if (line == "linkbad") linked = 2;
    else if (line.compare(0, 8, "linkbad ") == 0 && line.size() > 8) { linked = 2; rest = line.substr(8); }
    else if (line.compare(0, 6, "linka ") == 0 && line.size() >= aend && (line.size() == aend || line[aend] == ' ')) { linked = dnlink::address_text(line.substr(6, dnlink::ADDRESS_CHARS), to) ? 4 : 0; rest = line.size() > aend + 1 ? line.substr(aend + 1) : string(); if (line.size() == aend + 1) linked = 0; }
    else if (line == "linkabad") linked = 5;
    else if (line.compare(0, 9, "linkabad ") == 0 && line.size() > 9) { linked = 5; rest = line.substr(9); }
    if (linked) {
        ok = rest.size() <= 256;
        for (char ch : rest) if (ch < 0x21 || ch > 0x7e) ok = false;
        tok = ok ? rest : string();
    }
    if (!ok && !linked && line.compare(0, 5, "show ") == 0) {
        tok = line.substr(5);
        ok = !tok.empty() && tok.size() <= 256;
        for (char ch : tok) if (ch < 0x21 || ch > 0x7e) ok = false;
    }
    if (ok && linked) {
        link_take(linked == 1 ? dnlink::FRIEND : linked == 2 ? dnlink::FRIEND_BAD : linked == 3 ? dnlink::INVITE : linked == 4 ? dnlink::CREDITS : dnlink::CREDITS_BAD, code, invite, to, tok);
        ssize_t put = send(c->fd, "ok\n", 3, MSG_NOSIGNAL | MSG_DONTWAIT);
        (void)put;
    } else if (ok) {
        show_window(tok);
        ssize_t put = send(c->fd, "ok\n", 3, MSG_NOSIGNAL | MSG_DONTWAIT);
        (void)put;
    } else log_line("REFUSED", "a second start's request the frame does not know");
    dnlink::wipe(code); dnlink::wipe(invite); dnlink::wipe(line); dnlink::wipe(c->buf);
    c->io = 0; one_end(c);
    return G_SOURCE_REMOVE;
}
static gboolean one_accept(gint fd, GIOCondition, gpointer) {
    int c = accept4(fd, nullptr, nullptr, SOCK_NONBLOCK | SOCK_CLOEXEC);
    if (c < 0) return G_SOURCE_CONTINUE;
    if (!peer_is_me(c)) { close(c); log_line("REFUSED", "a second start of another user"); return G_SOURCE_CONTINUE; }
    OneConn* oc = new OneConn{c, "", 0, 0};
    oc->buf.reserve(1200);                       // 512 with no end and one more read of 600: it never grows (140.6)
    oc->io = g_unix_fd_add(c, (GIOCondition)(G_IO_IN | G_IO_HUP | G_IO_ERR), one_read, oc);
    oc->timer = g_timeout_add(2000, one_timeout, oc);
    return G_SOURCE_CONTINUE;
}
// a listening socket in the run folder, 0600, this user's; one left by an earlier frame is removed first (the lock is ours)
static int listen_in_run(const char* name) {
    struct sockaddr_un a; socklen_t al = 0;
    if (!sock_addr(name, g_run_fd, a, al)) return -1;
    unlinkat(g_run_fd, name, 0);
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (fd < 0) return -1;
    mode_t old = umask(0177);
    int r = bind(fd, (struct sockaddr*)&a, al);
    umask(old);
    if (r != 0 || fchmodat(g_run_fd, name, 0600, 0) != 0 || listen(fd, 8) != 0) { close(fd); return -1; }
    return fd;
}
static void single_listen() {
    g_one_fd = listen_in_run("shell.sock");
    if (g_one_fd < 0) { log_line("FAILED", string("the frame's socket cannot be made (") + strerror(errno) + "): a second start cannot bring this window forward"); return; }
    g_one_src = g_unix_fd_add(g_one_fd, G_IO_IN, one_accept, nullptr);
}
static void single_close() {
    if (g_one_src) g_source_remove(g_one_src);
    if (g_one_fd >= 0) { close(g_one_fd); unlinkat(g_run_fd, "shell.sock", 0); }
    g_one_fd = -1; g_one_src = 0;
    if (g_lock_fd >= 0) close(g_lock_fd);       // the lock let go last
    g_lock_fd = -1;
}
