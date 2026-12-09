// os_posix.inc: os.h's calls that Linux and macOS share (docs/program-spec.md 74, plan 10b's M2): the files, the folders,
// the lock, the clocks, the channel (a Unix socket), the children and their guard, the loopback TCP, the session's end.
// Included by os_linux.inc and os_mac.inc; each POSIX difference between the two is in one place here (lx::), named.
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <arpa/inet.h>
#include <dirent.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <strings.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/types.h>
#include <sys/utsname.h>
#include <chrono>
#include <ctime>
#include <fstream>
#include <unistd.h>
#include <algorithm>
#include <atomic>
#include <mutex>
#include <thread>
#include <vector>
#if defined(__APPLE__)
#include <sys/event.h>     // the guard's kqueue (74: no PR_SET_PDEATHSIG, no sigwaitinfo on macOS)
#include <sys/random.h>    // getentropy
#else
#include <sys/prctl.h>
#include <sys/random.h>
#include <sys/syscall.h>
#endif

namespace dnos {

inline Path from_utf8(const std::string& s) { return s; }   // a path is UTF-8 here
inline std::string to_utf8(const Path& p) { return p; }

// ---- the system's differences, each once (74)
namespace lx {
inline int fd(void* h) { return (int)(intptr_t)h - 1; }       // a descriptor kept as fd + 1 in h_ (0 is "closed")
inline void* hold(int fd) { return fd < 0 ? nullptr : (void*)(intptr_t)(fd + 1); }
inline int open_(const Path& p, int flags) { int f; do { f = ::open(p.c_str(), flags | O_CLOEXEC, 0600); } while (f < 0 && errno == EINTR); return f; }
inline void sync_dir(const Path& p) {   // the folder's own entry, so a rename survives a power cut
    size_t k = p.find_last_of('/');
    Path d = k == Path::npos ? Path(".") : (k == 0 ? Path("/") : p.substr(0, k));
    int f = open_(d, O_RDONLY | O_DIRECTORY);
    if (f >= 0) { ::fsync(f); ::close(f); }
}
inline bool cloexec(int f) { return ::fcntl(f, F_SETFD, FD_CLOEXEC) == 0; }
// a pipe both of whose ends close at an exec. macOS has no pipe2: the flag is set at once after; the children are
// started on the main thread only (section 51), so no other thread's exec can take the ends in between
inline int pipe_cx(int p[2]) {
#if defined(__APPLE__)
    if (::pipe(p) != 0) return -1;
    if (!cloexec(p[0]) || !cloexec(p[1])) { int e = errno; ::close(p[0]); ::close(p[1]); errno = e; return -1; }
    return 0;
#else
    return ::pipe2(p, O_CLOEXEC);
#endif
}
// a stream socket, close-on-exec, and on macOS one that never raises SIGPIPE (it has no MSG_NOSIGNAL)
inline int socket_cx(int domain, bool nonblock) {
#if defined(__APPLE__)
    int s = ::socket(domain, SOCK_STREAM, 0);
    if (s < 0) return -1;
    int one = 1;
    if (!cloexec(s) || ::setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one) != 0 ||
        (nonblock && ::fcntl(s, F_SETFL, ::fcntl(s, F_GETFL) | O_NONBLOCK) != 0)) { int e = errno; ::close(s); errno = e; return -1; }
    return s;
#else
    return ::socket(domain, SOCK_STREAM | SOCK_CLOEXEC | (nonblock ? SOCK_NONBLOCK : 0), 0);
#endif
}
inline int accept_cx(int l) {
#if defined(__APPLE__)
    int c = ::accept(l, nullptr, nullptr);
    if (c < 0) return -1;
    int one = 1;
    if (!cloexec(c) || ::setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one) != 0) { ::close(c); return -1; }
    return c;
#else
    return ::accept4(l, nullptr, nullptr, SOCK_CLOEXEC);
#endif
}
#if defined(__APPLE__)
static const int SEND_FLAGS = 0;              // SO_NOSIGPIPE is on the socket itself
#else
static const int SEND_FLAGS = MSG_NOSIGNAL;
#endif
// the peer's uid on a Unix socket: SO_PEERCRED on Linux, getpeereid on macOS
inline bool peer_uid(int c, uid_t& uid) {
#if defined(__APPLE__)
    gid_t g; return ::getpeereid(c, &uid, &g) == 0;
#else
    ucred who{}; socklen_t n = sizeof who;
    if (::getsockopt(c, SOL_SOCKET, SO_PEERCRED, &who, &n) != 0) return false;
    uid = who.uid; return true;
#endif
}
inline double mtime_of(const struct stat& s) {
#if defined(__APPLE__)
    return (double)s.st_mtimespec.tv_sec + s.st_mtimespec.tv_nsec / 1e9;
#else
    return (double)s.st_mtim.tv_sec + s.st_mtim.tv_nsec / 1e9;
#endif
}
}   // namespace lx

// ---- files
inline bool File::open_read(const Path& p) { close(); h_ = lx::hold(lx::open_(p, O_RDONLY)); return ok(); }
inline bool File::open_write(const Path& p) { close(); h_ = lx::hold(lx::open_(p, O_WRONLY | O_CREAT | O_TRUNC)); return ok(); }
inline bool File::open_update(const Path& p) { close(); h_ = lx::hold(lx::open_(p, O_RDWR | O_CREAT)); return ok(); }
inline bool File::open_new(const Path& p) { close(); h_ = lx::hold(lx::open_(p, O_WRONLY | O_CREAT | O_EXCL)); return ok(); }
inline bool File::open_existing(const Path& p) { close(); h_ = lx::hold(lx::open_(p, O_RDWR)); return ok(); }
inline bool File::open_append(const Path& p) { close(); h_ = lx::hold(lx::open_(p, O_WRONLY | O_CREAT | O_APPEND)); return ok(); }
inline int64_t File::length() { struct stat s; return h_ && ::fstat(lx::fd(h_), &s) == 0 ? (int64_t)s.st_size : -1; }
inline bool File::seek(uint64_t at) { return h_ && ::lseek(lx::fd(h_), (off_t)at, SEEK_SET) == (off_t)at; }
inline bool File::read(void* p, size_t n, size_t& got) {
    got = 0;
    while (h_ && got < n) {
        ssize_t k = ::read(lx::fd(h_), (char*)p + got, n - got);
        if (k < 0 && errno == EINTR) continue;
        if (k < 0) return false;
        if (k == 0) break;
        got += (size_t)k;
    }
    return h_ != nullptr;
}
inline bool File::write(const void* p, size_t n) {
    size_t put = 0;
    while (h_ && put < n) {
        ssize_t k = ::write(lx::fd(h_), (const char*)p + put, n - put);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) return false;
        put += (size_t)k;
    }
    return h_ != nullptr;
}
inline bool File::truncate(uint64_t n) { return h_ && ::ftruncate(lx::fd(h_), (off_t)n) == 0 && seek(n); }
inline bool File::flush() {
    if (!h_) return false;
#if defined(__APPLE__)
    if (::fcntl(lx::fd(h_), F_FULLFSYNC) == 0) return true;   // 74: macOS's fsync stops at the disk's own cache
#endif
    return ::fsync(lx::fd(h_)) == 0;
}
inline void File::close() { if (h_) ::close(lx::fd(h_)); h_ = nullptr; }

inline bool read_file(const Path& p, std::string& out, size_t cap) {
    File f; out.clear();
    if (!f.open_read(p)) return false;
    size_t got = 0; char buf[1 << 16];
    for (;;) {
        if (!f.read(buf, sizeof buf, got)) return false;
        if (!got) break;
        out.append(buf, got);
        if (out.size() > cap) { out.clear(); return false; }
    }
    return true;
}
inline bool write_whole(const Path& p, const std::string& d) {
    Path tmp = p + ".tmp";
    File f;
    if (!f.open_write(tmp)) return false;
    bool ok = f.write(d.data(), d.size()) && f.flush();
    f.close();
    if (ok) ok = ::rename(tmp.c_str(), p.c_str()) == 0;
    if (!ok) ::unlink(tmp.c_str());   // the old file stays whole, and no temporary is left (F07)
    else lx::sync_dir(p);
    return ok;
}
inline bool rename_over(const Path& from, const Path& to) { bool ok = ::rename(from.c_str(), to.c_str()) == 0; if (ok) lx::sync_dir(to); return ok; }
inline bool remove(const Path& p) { return ::unlink(p.c_str()) == 0; }
inline bool remove_dir(const Path& p) { return ::rmdir(p.c_str()) == 0; }
inline void mkdirs(const Path& d) {
    for (size_t i = 1; i <= d.size(); i++) if (i == d.size() || d[i] == '/') ::mkdir(d.substr(0, i).c_str(), 0700);
}
inline bool exists(const Path& p) { struct stat s; return ::stat(p.c_str(), &s) == 0; }
inline int64_t size(const Path& p) { struct stat s; return ::stat(p.c_str(), &s) == 0 ? (int64_t)s.st_size : -1; }
inline Path parent(const Path& p) { size_t k = p.find_last_of('/'); return k == Path::npos ? Path(".") : (k == 0 ? Path("/") : p.substr(0, k)); }
inline uint64_t disk_free(const Path& path) {
    Path p = path;
    while (!exists(p) && p.size() > 1) p = parent(p);
    struct statvfs v;
    return ::statvfs(p.c_str(), &v) == 0 ? (uint64_t)v.f_bavail * (uint64_t)v.f_frsize : 0;
}
inline bool hard_link(const Path& target, const Path& link) { return ::link(target.c_str(), link.c_str()) == 0; }
inline bool copy_file(const Path& from, const Path& to) {
    File a, b;
    if (!a.open_read(from) || !b.open_write(to)) return false;
    char buf[1 << 16]; size_t got = 0;
    for (;;) {
        if (!a.read(buf, sizeof buf, got)) return false;
        if (!got) break;
        if (!b.write(buf, got)) return false;
    }
    return b.flush();
}

// ---- random bytes (getrandom on Linux; getentropy, 256 bytes a call, on macOS) and the wipe
inline bool random(unsigned char* p, size_t n) {
#if defined(__APPLE__)
    while (n) {
        size_t k = std::min<size_t>(n, 256);
        if (::getentropy(p, k) != 0) return false;
        p += k; n -= k;
    }
    return true;
#else
    while (n) {
        ssize_t k = ::getrandom(p, n, 0);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) return false;
        p += k; n -= (size_t)k;
    }
    return true;
#endif
}
inline void wipe(void* p, size_t n) {
#if defined(__APPLE__)
    memset_s(p, n, 0, n);
#else
    explicit_bzero(p, n);
#endif
}

// ---- the children (step 4; E.12's guard, program-spec 51 and 74): each child runs under a guard of the engine's own code
// (a fork with no exec) that leads the child's process group and kills its whole group when the engine dies (P-I10,
// CT5), as Windows' job object does; it ends as the program ended, so the engine reads the program's code. Linux learns
// the engine's death by PR_SET_PDEATHSIG (SIGUSR2) and the program's end by sigwaitinfo; macOS has neither and watches
// both pids in a kqueue. Children are started by the supervisor on the main thread only (PDEATHSIG follows the thread
// that forked; macOS's close-on-exec is set after the call: section 74).
namespace lx {
struct Answer { int err; int pid; };   // the guard's answer on the engine's pipe: an errno, or the program's pid
// the guard ends as the program ended: its code, or the same signal raised on itself (the engine reads 128 + it)
[[noreturn]] inline void guard_end(int st) {
    if (WIFEXITED(st)) ::_exit(WEXITSTATUS(st));
    int sig = WIFSIGNALED(st) ? WTERMSIG(st) : 0;
    if (sig) {
        struct sigaction d{}; d.sa_handler = SIG_DFL; sigemptyset(&d.sa_mask); ::sigaction(sig, &d, nullptr);
        sigset_t one; sigemptyset(&one); sigaddset(&one, sig); ::sigprocmask(SIG_UNBLOCK, &one, nullptr);
        ::kill(::getpid(), sig);
    }
    ::_exit(sig ? 128 + sig : 127);
}
// the guard (async-signal-safe calls only, and the kqueue's two system calls on macOS: the engine has threads); never
// returns. It does not exec, so it lets go of every file the engine holds (its channel's sockets, its lock): a client
// the engine closes sees the end at once
[[noreturn]] inline void guard(pid_t engine, char* const* av, char* const* ep, const char* cwd, int in, int nul, int out, int std_out,
                               int answer, int maxfd) {   // in, std_out: the pipes' child ends, or -1 (P35)
    ::setpgid(0, 0);
    sigset_t set; sigemptyset(&set);
#if defined(__APPLE__)
    for (int s : {SIGTERM, SIGINT, SIGHUP}) sigaddset(&set, s);   // the group's: the program has them; the guard stays
    ::sigprocmask(SIG_BLOCK, &set, nullptr);
#else
    for (int s : {SIGTERM, SIGINT, SIGHUP, SIGCHLD, SIGUSR2}) sigaddset(&set, s);
    ::sigprocmask(SIG_BLOCK, &set, nullptr);
    ::prctl(PR_SET_PDEATHSIG, SIGUSR2);
    if (::getppid() != engine) ::_exit(127);   // the engine already gone: nothing started
#endif
    ::dup2(in >= 0 ? in : nul, 0); ::dup2(std_out >= 0 ? std_out : out, 1); ::dup2(out, 2);   // the program's input and output
    if (answer != 3) { ::dup2(answer, 3); answer = 3; }
    ::fcntl(answer, F_SETFD, FD_CLOEXEC);             // the program's exec closes it
#if defined(__APPLE__)
    // made after the dups, so none of them can close it; a kqueue is not inherited by the program's fork
    int kq = ::kqueue();
    struct kevent w;
    EV_SET(&w, (uintptr_t)engine, EVFILT_PROC, EV_ADD, NOTE_EXIT, 0, nullptr);
    if (kq < 0 || ::kevent(kq, &w, 1, nullptr, 0, nullptr) != 0) ::_exit(127);   // ESRCH: the engine already gone (74)
    if (::getppid() != engine) ::_exit(127);          // gone before the watch was set: nothing started
    for (int f = 4; f < maxfd; f++) if (f != kq) ::close(f);   // no close_range on macOS: one by one
#else
#ifdef SYS_close_range
    if (::syscall(SYS_close_range, 4u, ~0u, 0u) != 0)
#endif
        for (int f = 4; f < maxfd; f++) ::close(f);   // a kernel before 5.9: one by one
#endif
    Answer a{0, 0};
    int ip[2];
    if (pipe_cx(ip) != 0) { a.err = errno; ssize_t w = ::write(answer, &a, sizeof a); (void)w; ::_exit(127); }
    pid_t c = ::fork();
    if (c == 0) {   // the program: the signals as the engine's children always had them, then its exec
        sigset_t none; sigemptyset(&none); ::sigprocmask(SIG_SETMASK, &none, nullptr);
        struct sigaction d{}; d.sa_handler = SIG_DFL; sigemptyset(&d.sa_mask); ::sigaction(SIGPIPE, &d, nullptr);   // the engine ignores it
        int e = 0;
        if (cwd && ::chdir(cwd) != 0) e = errno;
        else { if (ep) ::execve(av[0], av, ep); else ::execvp(av[0], av); e = errno; }   // with an environment: its full path
        ssize_t w = ::write(ip[1], &e, sizeof e); (void)w;
        ::_exit(127);
    }
    if (c < 0) { a.err = errno; ssize_t w = ::write(answer, &a, sizeof a); (void)w; ::_exit(127); }
    ::close(ip[1]);
    int e = 0; ssize_t k;
    do { k = ::read(ip[0], &e, sizeof e); } while (k < 0 && errno == EINTR);   // 0 bytes: the exec closed it, it runs
    ::close(ip[0]);
    if (k == (ssize_t)sizeof e) { a.err = e; ssize_t w = ::write(answer, &a, sizeof a); (void)w; ::waitpid(c, nullptr, 0); ::_exit(127); }
    a.pid = (int)c;
    { ssize_t w = ::write(answer, &a, sizeof a); (void)w; }
    ::close(answer);
#if defined(__APPLE__)
    EV_SET(&w, (uintptr_t)c, EVFILT_PROC, EV_ADD, NOTE_EXIT, 0, nullptr);
    bool watched = ::kevent(kq, &w, 1, nullptr, 0, nullptr) == 0;   // ESRCH: the program ended already: read it below
    for (;;) {
        int st = 0;
        if (!watched) { pid_t r; do { r = ::waitpid(c, &st, 0); } while (r < 0 && errno == EINTR); guard_end(st); }
        struct kevent got;
        int n = ::kevent(kq, nullptr, 0, &got, 1, nullptr);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) continue;
        if ((pid_t)got.ident == engine) ::kill(0, SIGKILL);   // the engine died: the whole group, this guard with it
        if ((pid_t)got.ident != c) continue;
        pid_t r; do { r = ::waitpid(c, &st, 0); } while (r < 0 && errno == EINTR);
        if (r == c) guard_end(st);
    }
#else
    for (;;) {
        siginfo_t si;
        int s = ::sigwaitinfo(&set, &si);
        if (s == SIGUSR2) ::kill(0, SIGKILL);   // the engine died: the whole group, this guard with it
        if (s != SIGCHLD) continue;              // SIGTERM, SIGINT, SIGHUP: the program has them already (the group's)
        int st = 0;
        pid_t r = ::waitpid(c, &st, WNOHANG);
        if (r != c) continue;
        guard_end(st);
    }
#endif
}
}   // namespace lx
inline bool Pipe::read(char* p, size_t n, size_t& got) {
    got = 0; ssize_t k;
    do { k = ::read(fd_, p, n); } while (k < 0 && errno == EINTR);
    if (k <= 0) return false;
    got = (size_t)k; return true;
}
inline bool Pipe::write(const char* p, size_t n) {
    while (n) {
        ssize_t k = ::write(fd_, p, n);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) return false;   // EPIPE: SIGPIPE is ignored by the engine (Proc::start)
        p += k; n -= (size_t)k;
    }
    return true;
}
inline void Pipe::close() { if (fd_ >= 0) ::close(fd_); fd_ = -1; }
inline bool Proc::start(const std::vector<std::string>& argv, const std::string& cwd, const Path& out, std::string& why, const ProcIo& io) {
    close();
    if (argv.empty()) { why = "the system refused to start it (no command)"; return false; }
    std::vector<char*> av, ep;   // made before the fork: the guard and the program call nothing that allocates
    for (auto& a : argv) av.push_back((char*)a.c_str());
    av.push_back(nullptr);
    if (io.env) { for (auto& v : *io.env) ep.push_back((char*)v.c_str()); ep.push_back(nullptr); }
    if (io.in) { static std::once_flag f; std::call_once(f, [] { ::signal(SIGPIPE, SIG_IGN); }); }   // a closed input is an error, not the end
    int o = lx::open_(out, O_WRONLY | O_CREAT | O_APPEND), nul = lx::open_("/dev/null", O_RDONLY), fp[2];
    int op[2] = {-1, -1}, ip[2] = {-1, -1};   // the output's and the input's pipes (P35): [0] read, [1] write
    bool piped = (!io.out || lx::pipe_cx(op) == 0) && (!io.in || lx::pipe_cx(ip) == 0);
    if (o < 0 || nul < 0 || !piped || lx::pipe_cx(fp) != 0) {
        int e = errno; for (int f : {o, nul, op[0], op[1], ip[0], ip[1]}) if (f >= 0) ::close(f);
        why = "the system refused to start it (error " + std::to_string(e) + ")"; return false;
    }
    pid_t parent = ::getpid();
    struct rlimit rl{}; int maxfd = ::getrlimit(RLIMIT_NOFILE, &rl) == 0 && rl.rlim_cur != RLIM_INFINITY ? (int)std::min<rlim_t>(rl.rlim_cur, 1 << 16) : 1 << 16;
    pid_t p = ::fork();
    if (p == 0) lx::guard(parent, av.data(), io.env ? ep.data() : nullptr, cwd.empty() ? nullptr : cwd.c_str(), ip[0], nul, o, op[1], fp[1], maxfd);
    int fe = errno;
    ::close(fp[1]); ::close(o); ::close(nul);
    if (op[1] >= 0) ::close(op[1]);
    if (ip[0] >= 0) ::close(ip[0]);   // the child's ends: only the guard and the program hold them now
    if (p < 0) { ::close(fp[0]); if (op[0] >= 0) ::close(op[0]); if (ip[1] >= 0) ::close(ip[1]); why = "the system refused to start it (error " + std::to_string(fe) + ")"; return false; }
    if (io.out) { io.out->reset(new Pipe()); (*io.out)->fd_ = op[0]; }
    if (io.in) { io.in->reset(new Pipe()); (*io.in)->fd_ = ip[1]; }
    ::setpgid(p, p);   // from this side too, so the group exists before anything asks it to stop
    lx::Answer a{0, 0}; ssize_t k;
    do { k = ::read(fp[0], &a, sizeof a); } while (k < 0 && errno == EINTR);
    ::close(fp[0]);
    if (k != (ssize_t)sizeof a || a.err != 0 || a.pid <= 0) {   // the exec refused, or the guard ended before answering
        ::kill(-p, SIGKILL); ::waitpid(p, nullptr, 0);
        why = "the system refused to start it (error " + std::to_string(k == (ssize_t)sizeof a ? a.err : 0) + ")"; return false;
    }
    h_ = (void*)(intptr_t)p; pid_ = (unsigned long)a.pid;   // the group is the guard's; the pid the program's own
    return true;
}
inline bool Proc::ended(int& code) {
    if (!h_) return false;
    int st = 0; pid_t p = (pid_t)(intptr_t)h_;
    pid_t r; do { r = ::waitpid(p, &st, WNOHANG); } while (r < 0 && errno == EINTR);
    if (r != p) return false;
    code = WIFEXITED(st) ? WEXITSTATUS(st) : 128 + (WIFSIGNALED(st) ? WTERMSIG(st) : 0);
    ::kill(-p, SIGKILL);   // what is left of its group ends with it, as Windows' job does
    h_ = nullptr;
    return true;
}
inline bool Proc::ask_stop() { return h_ && ::kill(-(pid_t)(intptr_t)h_, SIGTERM) == 0; }
inline void Proc::kill() { if (h_) ::kill(-(pid_t)(intptr_t)h_, SIGKILL); }
inline void Proc::close() {
    if (!h_) return;
    pid_t p = (pid_t)(intptr_t)h_;
    ::kill(-p, SIGKILL);
    pid_t r; do { r = ::waitpid(p, nullptr, 0); } while (r < 0 && errno == EINTR);
    h_ = nullptr;
}

// ---- loopback TCP
inline void net_init() { static std::once_flag f; std::call_once(f, [] { ::signal(SIGPIPE, SIG_IGN); }); }   // a closed peer is an error, not a signal
inline bool tcp_probe(const std::string& host, int port, uint64_t timeout_ms) {
    int s = lx::socket_cx(AF_INET, true);
    if (s < 0) return false;
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons((uint16_t)port);
    if (::inet_pton(AF_INET, host.c_str(), &a.sin_addr) != 1) { ::close(s); return false; }
    bool ok = ::connect(s, (sockaddr*)&a, sizeof a) == 0;
    if (!ok && errno == EINPROGRESS) {
        pollfd q{s, POLLOUT, 0};
        if (::poll(&q, 1, (int)timeout_ms) == 1) { int err = 0; socklen_t n = sizeof err; ok = ::getsockopt(s, SOL_SOCKET, SO_ERROR, &err, &n) == 0 && err == 0; }
    }
    ::close(s);
    return ok;
}
inline bool tcp_talk(const std::string& host, int port, const std::string& send, std::string& got, uint64_t timeout_ms) {
    got.clear();
    int s = lx::socket_cx(AF_INET, true);
    if (s < 0) return false;
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons((uint16_t)port);
    if (::inet_pton(AF_INET, host.c_str(), &a.sin_addr) != 1) { ::close(s); return false; }
    uint64_t end = mono_ms() + timeout_ms;
    auto left = [&] { uint64_t n = mono_ms(); return n >= end ? 0 : (int)(end - n); };
    bool ok = ::connect(s, (sockaddr*)&a, sizeof a) == 0;
    if (!ok && errno == EINPROGRESS) {
        pollfd q{s, POLLOUT, 0};
        if (::poll(&q, 1, left()) == 1) { int err = 0; socklen_t n = sizeof err; ok = ::getsockopt(s, SOL_SOCKET, SO_ERROR, &err, &n) == 0 && err == 0; }
    }
    size_t off = 0;
    while (ok && off < send.size()) {
        pollfd q{s, POLLOUT, 0};
        if (::poll(&q, 1, left()) != 1) { ok = false; break; }
        ssize_t k = ::send(s, send.data() + off, send.size() - off, lx::SEND_FLAGS);
        if (k < 0 && (errno == EAGAIN || errno == EINTR)) continue;
        if (k <= 0) { ok = false; break; }
        off += (size_t)k;
    }
    while (ok) {   // the answer until it closes or the time runs out
        pollfd q{s, POLLIN, 0};
        int t = left();
        if (t <= 0 || ::poll(&q, 1, t) != 1) break;
        char b[4096]; ssize_t k = ::recv(s, b, sizeof b, 0);
        if (k < 0 && (errno == EAGAIN || errno == EINTR)) continue;
        if (k <= 0) break;
        got.append(b, (size_t)k);
    }
    ::close(s);
    return ok;
}
inline int free_loopback_port() {
    int s = lx::socket_cx(AF_INET, false);
    if (s < 0) return 0;
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = 0; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    socklen_t n = sizeof a; int port = 0;
    if (::bind(s, (sockaddr*)&a, sizeof a) == 0 && ::getsockname(s, (sockaddr*)&a, &n) == 0) port = ntohs(a.sin_port);
    ::close(s);
    return port;
}
// section 147 (P146): the loopback door (written as code; Windows' body is the one compiled in that round)
inline bool TcpDoor::open(int port) {
    net_init();
    close();
    int s = lx::socket_cx(AF_INET, true);
    if (s < 0) return false;
    int one = 1; ::setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);   // a port just left may be taken again at once
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons((uint16_t)port); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    socklen_t n = sizeof a;
    if (::bind(s, (sockaddr*)&a, sizeof a) != 0 || ::listen(s, 16) != 0 || ::getsockname(s, (sockaddr*)&a, &n) != 0) { ::close(s); return false; }
    s_ = s; port_ = ntohs(a.sin_port);
    return true;
}
inline intptr_t TcpDoor::accept(uint64_t timeout_ms) {
    if (s_ < 0) return -1;
    pollfd q{(int)s_, POLLIN, 0};
    if (::poll(&q, 1, (int)timeout_ms) != 1) return -1;
    int c = ::accept((int)s_, nullptr, nullptr);
    if (c < 0) return -1;
    int fl = ::fcntl(c, F_GETFL, 0);
    if (fl >= 0) ::fcntl(c, F_SETFL, fl | O_NONBLOCK);
    ::fcntl(c, F_SETFD, FD_CLOEXEC);   // no child holds a peer
    return c;
}
inline void TcpDoor::close() {
    if (s_ >= 0) ::close((int)s_);
    s_ = -1; port_ = 0;
}
inline int tcp_read(intptr_t peer, char* p, size_t n, uint64_t timeout_ms) {
    if (peer < 0) return -1;
    pollfd q{(int)peer, POLLIN, 0};
    int r = ::poll(&q, 1, (int)timeout_ms);
    if (r == 0 || (r < 0 && errno == EINTR)) return -2;
    if (r < 0) return -1;
    ssize_t k = ::recv((int)peer, p, n > (1u << 20) ? (1u << 20) : n, 0);
    if (k < 0) return errno == EAGAIN || errno == EINTR ? -2 : -1;
    return (int)k;
}
inline int tcp_send(intptr_t peer, const char* p, size_t n, uint64_t timeout_ms) {
    if (peer < 0 || !n) return -1;
    pollfd q{(int)peer, POLLOUT, 0};
    int r = ::poll(&q, 1, (int)timeout_ms);
    if (r == 0 || (r < 0 && errno == EINTR)) return -2;
    if (r < 0 || (q.revents & (POLLERR | POLLHUP | POLLNVAL))) return -1;
    ssize_t k = ::send((int)peer, p, n > (1u << 20) ? (1u << 20) : n, lx::SEND_FLAGS);
    if (k < 0) return errno == EAGAIN || errno == EINTR ? -2 : -1;
    return k > 0 ? (int)k : -1;
}
inline void tcp_close(intptr_t peer) {
    if (peer < 0) return;
    ::shutdown((int)peer, SHUT_WR);
    ::close((int)peer);
}

// ---- the channel (step 4): a Unix socket in a 0700 folder of this user's, the peer's uid checked on each connection
inline std::string user_id() { return std::to_string((unsigned long)::getuid()); }
inline std::string channel_name(const std::string& tag) {
    // Linux: $XDG_RUNTIME_DIR; macOS: the user's own temporary folder ($TMPDIR, /var/folders/.../T/). Either only when it
    // is a folder of this user's that no one else may enter; else /tmp/deepnile-<uid>, which Listener::open checks
#if defined(__APPLE__)
    const char* r = std::getenv("TMPDIR");
#else
    const char* r = std::getenv("XDG_RUNTIME_DIR");
#endif
    struct stat s;
    std::string d = (r && *r && ::stat(r, &s) == 0 && S_ISDIR(s.st_mode) && s.st_uid == ::getuid() && (s.st_mode & 077) == 0) ? std::string(r) : "/tmp/deepnile-" + user_id();
    while (d.size() > 1 && d.back() == '/') d.pop_back();
    return d + "/DeepNile-engine-" + tag + ".sock";
}
inline int Listener::open(const std::string& name, int instances, unsigned long& err) {
    close();
    err = 0; name_ = name; instances_ = instances;
    net_init();
    Path dir = parent(name_);
    ::mkdir(dir.c_str(), 0700);
    struct stat s;
    if (::lstat(dir.c_str(), &s) != 0 || !S_ISDIR(s.st_mode) || s.st_uid != ::getuid() || (s.st_mode & 077) != 0) { err = (unsigned long)errno; return 1; }   // this user alone
    sockaddr_un a{}; a.sun_family = AF_UNIX;
    if (name_.size() >= sizeof a.sun_path) { err = ENAMETOOLONG; return 3; }   // 104 bytes on macOS, 108 on Linux: never a shorter name
    memcpy(a.sun_path, name_.c_str(), name_.size() + 1);
    int f = lx::socket_cx(AF_UNIX, false);
    if (f < 0) { err = (unsigned long)errno; return 3; }
    if (::lstat(name_.c_str(), &s) == 0) {   // a name there: held when something answers on it, else left from a crash
        int c = lx::socket_cx(AF_UNIX, false);
        bool held = c >= 0 && ::connect(c, (sockaddr*)&a, sizeof a) == 0;
        if (c >= 0) ::close(c);
        if (held || !S_ISSOCK(s.st_mode)) { ::close(f); err = EADDRINUSE; return 2; }
        ::unlink(name_.c_str());
    }
    if (::bind(f, (sockaddr*)&a, sizeof a) != 0) { err = (unsigned long)errno; ::close(f); return errno == EADDRINUSE ? 2 : 3; }
    ::chmod(name_.c_str(), 0600);
    if (::listen(f, instances_) != 0) { err = (unsigned long)errno; ::close(f); ::unlink(name_.c_str()); return 3; }
    fd_ = f;
    return 0;
}
inline std::unique_ptr<Conn> Listener::accept(const std::atomic<bool>& stop) {
    while (fd_ >= 0 && !stop.load()) {
        pollfd q{fd_, POLLIN, 0};
        int r = ::poll(&q, 1, 200);
        if (r <= 0) continue;
        int c = lx::accept_cx(fd_);
        if (c < 0) continue;
        uid_t who = (uid_t)-1;
        if (!lx::peer_uid(c, who) || who != ::getuid()) { ::close(c); continue; }   // 4.1: this user alone
        std::unique_ptr<Conn> got(new Conn());
        got->fd_ = c; got->h_ = (void*)1;
        return got;
    }
    return nullptr;
}
inline void Listener::close() {
    if (fd_ >= 0) { ::close(fd_); ::unlink(name_.c_str()); }
    fd_ = -1;
}
inline bool Conn::read(char* p, size_t n, size_t& got) {
    got = 0;
    if (fd_ < 0) return false;
    ssize_t k;
    do { k = ::recv(fd_, p, n, 0); } while (k < 0 && errno == EINTR);
    if (k < 0) return false;
    got = (size_t)k;
    return true;
}
inline bool Conn::write(const char* p, size_t n) {
    size_t off = 0;
    while (fd_ >= 0 && off < n) {
        ssize_t k = ::send(fd_, p + off, n - off, lx::SEND_FLAGS);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) return false;
        off += (size_t)k;
    }
    return fd_ >= 0 && off == n;
}
inline void Conn::cancel() { if (fd_ >= 0) ::shutdown(fd_, SHUT_RDWR); }
inline void Conn::close() { if (fd_ >= 0) ::close(fd_); fd_ = -1; h_ = nullptr; }

// ---- the clocks, the folders, the lock, the process and its end (step 5b)
inline int local_minutes() { time_t t = time(nullptr); struct tm l{}; localtime_r(&t, &l); return l.tm_hour * 60 + l.tm_min; }
inline std::string local_date() { time_t t = time(nullptr); struct tm l{}; localtime_r(&t, &l); char b[16]; strftime(b, sizeof b, "%Y-%m-%d", &l); return b; }
inline Disk disk(const Path& p) {
    Disk d; struct statvfs v;
    if (::statvfs(p.c_str(), &v) == 0) { d.known = true; d.free = (uint64_t)v.f_bavail * v.f_frsize; d.total = (uint64_t)v.f_blocks * v.f_frsize; }
    return d;
}
inline Path home() { const char* h = std::getenv("HOME"); return h ? Path(h) : Path(); }
inline uint64_t mono_ms() { struct timespec t; ::clock_gettime(CLOCK_MONOTONIC, &t); return (uint64_t)t.tv_sec * 1000 + (uint64_t)t.tv_nsec / 1000000; }
inline double unix_now() { struct timespec t; ::clock_gettime(CLOCK_REALTIME, &t); return (double)t.tv_sec + t.tv_nsec / 1e9; }
inline double next_local_midnight() {   // tomorrow's 00:00 here; mktime finds that midnight's own daylight saving
    time_t now = time(nullptr); struct tm l{}; localtime_r(&now, &l);
    l.tm_mday += 1; l.tm_hour = l.tm_min = l.tm_sec = 0; l.tm_isdst = -1;
    return (double)mktime(&l);
}
inline std::vector<Entry> list_dir(const Path& dir) {
    std::vector<Entry> out;
    DIR* d = ::opendir(dir.c_str());
    if (!d) return out;
    while (struct dirent* e = ::readdir(d)) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        struct stat s; Entry x; x.name = e->d_name;
        if (::fstatat(dirfd(d), e->d_name, &s, 0) == 0) { x.dir = S_ISDIR(s.st_mode); x.size = (uint64_t)s.st_size; x.mtime = lx::mtime_of(s); }
        out.push_back(x);
    }
    ::closedir(d);
    return out;
}
inline bool make_dir(const Path& d) { return ::mkdir(d.c_str(), 0700) == 0 || errno == EEXIST; }
inline Path full_path(const Path& p) {   // as GetFullPathNameW: from the working folder, "." and ".." taken by the text
    if (p.empty()) return Path();
    Path a = p;
    if (a[0] != '/') { char b[4096]; if (!::getcwd(b, sizeof b)) return Path(); a = Path(b) + "/" + a; }
    std::vector<Path> parts;
    for (size_t s = 0; s <= a.size();) {
        size_t e = a.find('/', s); if (e == Path::npos) e = a.size();
        Path x = a.substr(s, e - s);
        if (x == "..") { if (!parts.empty()) parts.pop_back(); } else if (!x.empty() && x != ".") parts.push_back(x);
        s = e + 1;
    }
    Path out; for (auto& x : parts) out += "/" + x;
    return out.empty() ? Path("/") : out;
}
inline bool is_full(const Path& p) { return !p.empty() && p[0] == '/'; }
inline int Lock::hold(const Path& p) {   // flock: let go by the system when the holder ends, however it ends
    close();
    int f = lx::open_(p, O_RDWR | O_CREAT);
    if (f < 0) return 2;
    if (::flock(f, LOCK_EX | LOCK_NB) != 0) { int e = errno; ::close(f); return e == EWOULDBLOCK ? 1 : 2; }
    fd_ = f; return 0;
}
inline bool Lock::write(const std::string& t) { return fd_ >= 0 && ::ftruncate(fd_, 0) == 0 && ::pwrite(fd_, t.data(), t.size(), 0) == (ssize_t)t.size(); }
inline void Lock::close() { if (fd_ >= 0) ::close(fd_); fd_ = -1; }
inline unsigned long pid() { return (unsigned long)::getpid(); }
inline std::vector<std::string> args(int argc, char** argv) { return std::vector<std::string>(argv, argv + argc); }
inline void console_utf8() {}
namespace lx {   // a signal only writes a byte; a thread of ours reads it and calls the engine (nothing else is safe in a handler)
inline int end_pipe[2] = {-1, -1};
inline void on_signal(int sig) { unsigned char b = (unsigned char)sig; ssize_t r = ::write(end_pipe[1], &b, 1); (void)r; }
}   // namespace lx
// wait is not needed here: returning from a signal does not end the process, the engine's own stop does
inline void on_session_end(void (*stop)(const char*), void (*)(unsigned)) {
    if (lx::pipe_cx(lx::end_pipe) != 0) return;
    struct sigaction a{}; a.sa_handler = lx::on_signal; sigemptyset(&a.sa_mask); a.sa_flags = SA_RESTART;
    for (int s : {SIGTERM, SIGINT, SIGHUP}) ::sigaction(s, &a, nullptr);
    std::thread([stop] {
        unsigned char b = 0;
        while (::read(lx::end_pipe[0], &b, 1) == 1) stop(b == SIGINT ? "Ctrl+C" : b == SIGHUP ? "the terminal closed" : "the system's end of session");
    }).detach();
}
inline bool parse_ipv6(const std::string& s, unsigned char out[16]) { return ::inet_pton(AF_INET6, s.c_str(), out) == 1; }
inline bool url_parts(const std::string& url, UrlParts& u) {
    size_t s = url.find("://");
    if (s == std::string::npos) return false;
    std::string scheme = url.substr(0, s);
    for (auto& ch : scheme) ch = (char)tolower((unsigned char)ch);
    if (scheme != "http" && scheme != "https") return false;
    u.https = scheme == "https";
    size_t a = s + 3, e = url.find_first_of("/?#", a);
    std::string auth = url.substr(a, e == std::string::npos ? std::string::npos : e - a);
    if (auth.empty() || auth.find('@') != std::string::npos) return false;   // no user part in our addresses
    size_t c = auth.rfind(':');
    u.port = u.https ? 443 : 80;
    if (c != std::string::npos && auth.find(']') == std::string::npos) {
        std::string ps = auth.substr(c + 1);
        if (ps.empty() || ps.size() > 5 || ps.find_first_not_of("0123456789") != std::string::npos) return false;
        u.port = atoi(ps.c_str());
        if (u.port < 1 || u.port > 65535) return false;
        auth = auth.substr(0, c);
    }
    u.host = auth;
    for (auto& ch : u.host) ch = (char)tolower((unsigned char)ch);
    u.path = e == std::string::npos ? std::string("/") : url.substr(e);
    size_t h = u.path.find('#');
    if (h != std::string::npos) u.path.resize(h);
    if (u.path.empty() || u.path[0] != '/') u.path = "/" + u.path;
    return !u.host.empty();
}

// section 99.5 (round P99): the check of a package's temporary folder and its input (os.h)
inline Path temp_root() {
    const char* t = std::getenv("TMPDIR");
    Path p = t && *t == '/' ? Path(t) : Path("/tmp");
    while (p.size() > 1 && p.back() == '/') p.pop_back();
    return p;
}
inline bool read_stdin(std::string& out, size_t cap) {
    char b[65536];
    for (;;) {
        ssize_t n = ::read(0, b, sizeof b);
        if (n == 0) return true;
        if (n < 0) { if (errno == EINTR) continue; return false; }
        out.append(b, (size_t)n);
        if (out.size() > cap) return true;
    }
}

}   // namespace dnos
