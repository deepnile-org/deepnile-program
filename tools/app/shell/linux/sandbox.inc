// WebKit's sandbox on this system (docs/program-spec.md 105; round P103d, found by P103c's RD1 on Ubuntu 24.04): the
// frame's own check before it makes its view, the hand-over to the system's program, and the plain message. WebKit's
// sandbox is never turned off (SB-I1): a frame whose check is refused makes no web view. Included by dn_shell.cpp after
// install.inc.
//   dn-shell --sandbox-check [--test --test-sandbox apparmor|off]   the check alone: exit 0 passes, 5 refused (105.1)
#include <sched.h>

enum class Sb { OK, APPARMOR, OFF, UNKNOWN };

static bool write_small(const char* p, const string& s) {
    int fd = open(p, O_WRONLY | O_CLOEXEC);
    if (fd < 0) return false;
    bool ok = write(fd, s.data(), s.size()) == (ssize_t)s.size();
    int e = errno;
    close(fd);
    errno = e;
    return ok;
}
// Ubuntu's AppArmor restriction on unprivileged user namespaces is on (the sysctl reads 1)
static bool restriction_on() {
    int fd = open("/proc/sys/kernel/apparmor_restrict_unprivileged_userns", O_RDONLY | O_CLOEXEC);
    char c = 0;
    if (fd >= 0) { if (read(fd, &c, 1) != 1) c = 0; close(fd); }
    return c == '1';
}
// a refusal's cause: Ubuntu's AppArmor restriction on user namespaces, or namespaces off in another way (105.1)
static Sb sandbox_cause() { return restriction_on() ? Sb::APPARMOR : Sb::OFF; }
// 105.1: a child does what bwrap does first (a user namespace, setgroups denied, its own uid as the map), within 2 s.
// Run before GTK and before any thread of the frame, so the fork copies one thread. AppArmor chooses a profile by the
// program's path, so the answer is this very program's.
static Sb sandbox_check() {
    if (!g_test_sandbox.empty()) return g_test_sandbox == "apparmor" ? Sb::APPARMOR : Sb::OFF;
    struct stat bw;   // a setuid bwrap (Arch's bubblewrap-suid) needs no namespace of the user's
    if (stat("/usr/bin/bwrap", &bw) == 0 && S_ISREG(bw.st_mode) && (bw.st_mode & S_ISUID) && bw.st_uid == 0) return Sb::OK;
    uid_t u = getuid();
    string map = std::to_string(u) + " " + std::to_string(u) + " 1";
    pid_t pid = fork();
    if (pid < 0) return Sb::UNKNOWN;
    if (pid == 0) {
        alarm(2);
        if (unshare(CLONE_NEWUSER) != 0) _exit(1);
        if (!write_small("/proc/self/setgroups", "deny") && errno != ENOENT) _exit(2);
        _exit(write_small("/proc/self/uid_map", map) ? 0 : 3);
    }
    int st = 0;
    while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
    if (WIFEXITED(st) && WEXITSTATUS(st) == 0) return Sb::OK;
    return sandbox_cause();
}
// `dn-shell --sandbox-check`: the first thing main does when asked; no data folder, no GTK, no log
static int sandbox_check_mode(int argc, char** argv) {
    string ts = arg_after(argc, argv, "--test-sandbox");
    if (!ts.empty()) {
        if (!has_arg(argc, argv, "--test") || (ts != "apparmor" && ts != "off")) return 1;   // LX-I4
        g_test_sandbox = ts;
    }
    Sb s = sandbox_check();
    return s == Sb::APPARMOR || s == Sb::OFF ? 5 : 0;   // an unknown never stops the program (105.1)
}
// another frame's --sandbox-check (99.7's hand-over and 105.2's): passes on its exit 0 within 5 s; a hang, a crash or a
// spawn that fails counts as refused. TEST_CAUSE (a test's --test-sandbox-user) is passed as its test switch.
static bool other_check_passes(const string& exe, const string& test_cause) {
    std::vector<string> a = {exe, "--sandbox-check"};
    if (!test_cause.empty()) { a.push_back("--test"); a.push_back("--test-sandbox"); a.push_back(test_cause); }
    std::vector<char*> v;
    for (auto& s : a) v.push_back(&s[0]);
    v.push_back(nullptr);
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 1, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
    pid_t pid;
    int r = posix_spawn(&pid, exe.c_str(), &fa, nullptr, v.data(), environ);
    posix_spawn_file_actions_destroy(&fa);
    if (r != 0) return false;
    int64_t until = mono_ms() + 5000;
    int st = 0;
    for (;;) {
        pid_t w = waitpid(pid, &st, WNOHANG);
        if (w == pid) return WIFEXITED(st) && WEXITSTATUS(st) == 0;
        if (w < 0 && errno != EINTR) return false;
        if (mono_ms() >= until) { kill(pid, SIGKILL); while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {} return false; }
        usleep(20000);
    }
}

// 105.3: may the system's frame hand over to this user's own dn-shell? Never while the restriction is on: this frame
// runs under our profile, and a child keeps its label, so the user's file would get the namespaces the restriction
// withholds (P103d's RS4; SB-I7); then it is not started at all, not even for its check. Otherwise its check. A test's
// --test-sandbox-user apparmor acts as the restriction; off runs the check with that cause. A real restriction counts
// in a test too. RESTRICTED says which refused.
static bool user_frame_can_run(const string& mine, bool& restricted) {
    restricted = restriction_on() || (g_test && g_test_sandbox_user == "apparmor");
    if (restricted) return false;
    return other_check_passes(mine, g_test ? g_test_sandbox_user : "");
}

static const char* const SYS_DIR = "/opt/deepnile";   // the system's package (99.1)
static bool sys_runnable() {   // the system's package is here, and its dn-shell a regular runnable file, not a link
    string sys = string(SYS_DIR) + "/dn-shell";
    struct stat st;
    return exists_nolink(string(SYS_DIR) + "/installed-by") && lstat(sys.c_str(), &st) == 0 && S_ISREG(st.st_mode) && access(sys.c_str(), X_OK) == 0;
}
// 105.2 step 1: a frame of a user's own install hands over to the system's program when that one's check passes (its
// own 99.7 step then finds this install refused: no loop, SB-I4). Returns when it cannot.
static void sandbox_to_system(char** argv) {
    if (g_mode != Mode::FRAME || sys_installed() || !sys_runnable()) return;
    string sys = string(SYS_DIR) + "/dn-shell";
    if (!other_check_passes(sys, "")) { log_line("HANDOVER", "the system's program cannot start WebKit's sandbox here either: the message instead (105)"); return; }
    std::vector<char*> v;                        // this frame's words, without its own test switches (105.1)
    v.push_back((char*)sys.c_str());
    for (int i = 1; argv[i]; i++) {
        if ((!strcmp(argv[i], "--test-sandbox") || !strcmp(argv[i], "--test-sandbox-answer")) && argv[i + 1]) { i++; continue; }
        v.push_back(argv[i]);
    }
    v.push_back(nullptr);
    log_line("HANDOVER", "this user's own install cannot start WebKit's sandbox here; the system's program opens (105)");
    execv(sys.c_str(), v.data());
    log_line("HANDOVER", string("the exec failed (") + strerror(errno) + "): the message instead");
}

// ---------------------------------------------------------------- the message (105.4)
struct SbWords { string title, body, get, close, link; };
static bool sys_lang_ar() {   // the system's language: the first of LC_ALL, LC_MESSAGES and LANG that is set
    for (const char* v : {"LC_ALL", "LC_MESSAGES", "LANG"}) {
        const char* s = getenv(v);
        if (s && *s) return s[0] == 'a' && s[1] == 'r';
    }
    return false;
}
// A: the AppArmor restriction, no system package; S (A'): the setup, the system's program here and able to run; B: off
static SbWords sandbox_words(char which, bool ar) {
    SbWords w;
    w.close = ar ? "إغلاق" : "Close";
    if (which == 'S') {
        w.title = ar ? "DeepNile مثبّت بالفعل" : "DeepNile is already installed";
        w.body = ar ? "DeepNile مثبّت لكل مستخدمي هذا الجهاز. افتحه من قائمة تطبيقاتك."
                    : "DeepNile is installed for every user of this computer. Open it from your apps.";
        return w;
    }
    w.title = ar ? "تعذّر على DeepNile فتح نافذته هنا" : "DeepNile can't open its window here";
    if (which == 'A') {
        w.body = ar ? "لا يسمح Ubuntu باستخدام العزل الذي يفصل نافذة DeepNile عن بقية جهازك إلا للبرامج التي يعرفها، والنسخة المثبّتة لك "
                      "وحدك لا يمكن أن تكون منها. ثبّت حزمة DeepNile الخاصة بـ Ubuntu بدلًا منها: تطلب كلمة مرورك مرة واحدة، ثم تفتح كالمعتاد."
                    : "Ubuntu lets only the programs it knows use the sandbox that keeps DeepNile's window apart from the rest of your "
                      "computer, and a copy installed for you alone can't be one of them. Install DeepNile's Ubuntu package instead: it "
                      "asks for your password once, then opens as usual.";
        w.get = ar ? "احصل على حزمة Ubuntu" : "Get the Ubuntu package";
        w.link = ar ? "https://deepnile.com/ar/download/" : "https://deepnile.com/download/";
        return w;
    }
    w.body = ar ? "إعدادات هذا الجهاز توقف العزل الذي يفصل نافذة DeepNile عن بقية جهازك (user namespaces)، وDeepNile لا يفتح نافذته أبدًا بدونه."
                : "This computer's settings turn off the sandbox that keeps DeepNile's window apart from the rest of your computer "
                  "(user namespaces), and DeepNile never opens its window without it.";
    return w;
}

static int g_sb_answer = -2, g_sb_test_answer = -2;   // the button's index; -1 closed by the desktop; a test's preset
static GCancellable* g_sb_cancel = nullptr;
static void on_sb_answer(GObject* src, GAsyncResult* res, gpointer) {
    GError* e = nullptr;
    int i = gtk_alert_dialog_choose_finish(GTK_ALERT_DIALOG(src), res, &e);
    g_sb_answer = g_sb_test_answer != -2 ? g_sb_test_answer : e ? -1 : i;
    if (e) g_error_free(e);
    g_main_loop_quit(g_loop);
}
static gboolean sb_test_answer(gpointer p) {   // --test-sandbox-answer: as if the person pressed it, 500 ms after the show
    g_sb_test_answer = GPOINTER_TO_INT(p);
    g_cancellable_cancel(g_sb_cancel);
    return G_SOURCE_REMOVE;
}
static void on_sb_launched(GObject* src, GAsyncResult* res, gpointer link) {
    GError* e = nullptr;
    bool ok = gtk_uri_launcher_launch_finish(GTK_URI_LAUNCHER(src), res, &e);
    log_line("OPENED", string("download ") + (const char*)link + (ok ? "" : " (the desktop could not open it: " + printable(e ? e->message : "?", 120) + ")"));
    if (e) g_error_free(e);
    g_main_loop_quit(g_loop);
}
static guint g_sb_late = 0;
static gboolean sb_launch_late(gpointer) { g_sb_late = 0; log_line("OPENED", "download: the desktop did not answer within 10 s"); g_main_loop_quit(g_loop); return G_SOURCE_REMOVE; }

// 108.2: one message a user, whatever the data folder: the setup's and the removal's copies have folders of their own,
// so SH8's lock alone let each start show one more (P103g's run 3: three, one over the other). A private
// XDG_RUNTIME_DIR holds the lock for the message's life; without one, the data folder's lock alone, as before.
static int g_msg_lock_fd = -1;
static bool message_lock() {
    const char* rt = getenv("XDG_RUNTIME_DIR");
    struct stat st;
    if (!rt || *rt != '/' || lstat(rt, &st) != 0 || !S_ISDIR(st.st_mode) || st.st_uid != getuid() || (st.st_mode & 077))
        return true;
    g_msg_lock_fd = open((string(rt) + "/deepnile-message.lock").c_str(), O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (g_msg_lock_fd < 0) return true;
    return flock(g_msg_lock_fd, LOCK_EX | LOCK_NB) == 0 || errno != EWOULDBLOCK;
}

// 108.1, 108.2: a window GTK makes for the message gets the icon and a title as it is made, before it is shown (GTK's
// message has no title; KWin's title bar showed nothing, or only its "<3>")
static void message_window(GtkWindow* tw) {
    icon_window(tw);
    gtk_window_set_title(tw, "DeepNile");
}
static void on_message_toplevels(GListModel* tl, guint pos, guint, guint added, gpointer) {
    for (guint i = pos; i < pos + added; i++) {
        GtkWindow* tw = GTK_WINDOW(g_list_model_get_item(tl, i));
        if (tw) { message_window(tw); g_object_unref(tw); }
    }
}

// 105.2: a refusal. Never a web view; the lock (one message a user), START and SANDBOX, the message, exit 5 (SB-I3).
static int sandbox_refused(Sb why, char** argv) {
    sandbox_to_system(argv);                         // step 1: returns when it cannot hand over
    g_run = g_data + "/run";
    if (single_take() != 0) return 5;                // a second refused start while the first shows its message
    if (!message_lock()) return 5;                   // ... or another folder's start shows one for this user (108.2)
    log_line("START", string("dn-shell ") + VERSION + " (round " + ROUND + ", linux)" + (g_test ? ", test switches on" : ""));
    log_line("SANDBOX", why == Sb::APPARMOR ? "refused (AppArmor's restriction on user namespaces)" : "refused (user namespaces are off)");
    char which = why == Sb::APPARMOR ? 'A' : 'B';
    if (g_mode == Mode::SETUP && sys_runnable() && other_check_passes(string(SYS_DIR) + "/dn-shell", "")) which = 'S';
    g_set_prgname(APP_ID);
    g_set_application_name("DeepNile");
    if (!gtk_init_check()) { log_line("FAILED", "no display (neither Wayland nor X11)"); return 5; }
    icon_start();                                    // the message's icon on X11 (108.1)
    bool ar = sys_lang_ar();
    SbWords w = sandbox_words(which, ar);
    std::vector<const char*> buttons;
    if (!w.get.empty()) buttons.push_back(w.get.c_str());
    buttons.push_back(w.close.c_str());
    buttons.push_back(nullptr);
    int close_i = (int)buttons.size() - 2;
    GtkAlertDialog* d = gtk_alert_dialog_new("%s", w.title.c_str());
    gtk_alert_dialog_set_detail(d, w.body.c_str());
    gtk_alert_dialog_set_buttons(d, buttons.data());
    gtk_alert_dialog_set_cancel_button(d, close_i);
    gtk_alert_dialog_set_default_button(d, 0);
    gtk_alert_dialog_set_modal(d, TRUE);
    g_loop = g_main_loop_new(nullptr, FALSE);
    g_sb_cancel = g_cancellable_new();
    GListModel* tl = gtk_window_get_toplevels();
    gulong told = g_signal_connect(tl, "items-changed", G_CALLBACK(on_message_toplevels), nullptr);
    gtk_alert_dialog_choose(d, nullptr, g_sb_cancel, on_sb_answer, nullptr);
    g_signal_handler_disconnect(tl, told);
    for (guint i = 0; i < g_list_model_get_n_items(tl); i++) {   // again once the call returns, in case GTK set its own
        GtkWindow* tw = GTK_WINDOW(g_list_model_get_item(tl, i));
        if (tw) { gtk_window_set_title(tw, "DeepNile"); g_object_unref(tw); }
    }
    log_line("SANDBOX", string("the message ") + (which == 'S' ? "A'" : string(1, which)) + " shown" + (ar ? " (Arabic)" : ""));
    if (!g_test_sandbox_answer.empty())
        g_timeout_add(500, sb_test_answer, GINT_TO_POINTER(g_test_sandbox_answer == "get" && !w.get.empty() ? 0 : close_i));
    g_main_loop_run(g_loop);
    bool get = !w.get.empty() && g_sb_answer == 0;
    log_line("SANDBOX", string("answered: ") + (get ? "get" : g_sb_answer == -1 ? "closed by the desktop" : "close"));
    if (get) {
        string said;
        if (g_test && g_test_links.empty()) log_line("OPENED", "download " + w.link + " (a test: nothing opened)");
        else if (g_test_links != "gtk" && open_own(w.link, nullptr, said)) log_line("OPENED", "download " + said);   // 121
        else {
            if (g_test_links != "gtk") log_line("OPENED", "download: no desktop entry for its scheme: the desktop's own way (GtkUriLauncher)");
            GtkUriLauncher* l = gtk_uri_launcher_new(w.link.c_str());
            gtk_uri_launcher_launch(l, nullptr, nullptr, on_sb_launched, (gpointer)w.link.c_str());
            g_sb_late = g_timeout_add(10000, sb_launch_late, nullptr);
            g_main_loop_run(g_loop);
            if (g_sb_late) g_source_remove(g_sb_late);
            g_object_unref(l);
        }
    }
    g_object_unref(d);
    return 5;
}
