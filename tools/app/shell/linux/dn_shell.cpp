// dn-shell: the DeepNile window's frame on Linux (rounds P60 and P67; docs/program-spec.md 75 and 80, after 27). A small
// GTK 4 window around the system's WebKitGTK 6.0. It serves the interface from its own folder as deepnile://app/,
// refuses every other address, and owns the one channel to the engine: the page never sees the token (P-I1). The
// founder's choice of 24 Nov: our own frame for each system, not Tauri.
//
//   dn-shell [--data DIR] [--ui DIR] [--engine PATH] [--page PATH] [--background] [--test [--test-scheme dark|light]
//            [--test-clip-ms N] [--test-pdf-dir DIR] [--test-save-dir DIR]] [--version]
//   dn-shell --setup DIR --setup-version X.Y.Z --setup-size BYTES [--setup-file F] | --remove | --remove-run   (section 90)
//   dn-shell --update-run --update-file F --update-to V --data DIR [--update-rollback] [--update-show]   (section 91)
//   test switches for updates (with --test only): --update-calm-s N, --engine-args A   (91.3)
//   dn-shell --sandbox-check   WebKit's sandbox can start here: exit 0, or 5 (section 105); test switches (with --test
//   only): --test-sandbox apparmor|off, --test-sandbox-answer get|close, --test-sandbox-user apparmor|off
//   --test-links gtk|own (with --test only): a test opens its links for real, by GtkUriLauncher or by 121's way
//   dn-shell --link ADDRESS   a friend's invite link handed over by the desktop (sections 137 and 140: nine digits, or
//                             a keyed invite's text; 139 bytes read at most), or the Credits place's address link
//                             (section 142: 40 hexadecimal characters): these two words and no other; a test
//                             names the data folder by the environment (DN_TEST_LINK_DATA)
//
// Exit codes: 0 the window closed (or a first frame was brought forward); 3 no web view; 5 WebKit's sandbox cannot
// start here (its message shown, 105.2); 1 anything else.
#include <gtk/gtk.h>
#include <webkit/webkit.h>
#include <gio/gdesktopappinfo.h>        // 121: a link's desktop entry started with a step in its child
#include <glib-unix.h>

#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#include <stddef.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <deque>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "../../../engine/json.h"
#include "../../../engine/link.h"          // the friend's invite link, its one reader (section 137)

using dn::J;
using std::string;

static const char* VERSION = "0.2.24";
static const char* ROUND = "P145";
static const char* SCHEME = "deepnile";
static const string BASE = "deepnile://app/";

// ---------------------------------------------------------------- helpers

static int64_t mono_ms() { return g_get_monotonic_time() / 1000; }
static string iso_now() {
    struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
    struct tm t; gmtime_r(&ts.tv_sec, &t);
    char b[96];
    snprintf(b, sizeof b, "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ", t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, (int)(ts.tv_nsec / 1000000));
    return b;
}
static string utc_day() {
    time_t now = time(nullptr); struct tm t; gmtime_r(&now, &t);
    char b[96]; snprintf(b, sizeof b, "%04d-%02d-%02d", t.tm_year + 1900, t.tm_mon + 1, t.tm_mday);
    return b;
}
static bool make_dirs(const string& p, mode_t mode) {   // every missing part made with mode; an existing folder is kept as it is
    if (p.empty()) return false;
    struct stat st;
    if (stat(p.c_str(), &st) == 0) return S_ISDIR(st.st_mode);
    size_t k = p.rfind('/');
    if (k != string::npos && k > 0 && !make_dirs(p.substr(0, k), mode)) return false;
    return mkdir(p.c_str(), mode) == 0 || errno == EEXIST;
}
static bool read_small(const string& p, string& out) {   // at most 1 MiB, the ending white space cut (Windows' read_file)
    int fd = open(p.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0) return false;
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || st.st_size > (1 << 20)) { close(fd); return false; }
    out.assign((size_t)st.st_size, 0);
    size_t got = 0;
    while (got < out.size()) { ssize_t n = read(fd, &out[got], out.size() - got); if (n <= 0) break; got += (size_t)n; }
    close(fd);
    out.resize(got);
    while (!out.empty() && (out.back() == '\n' || out.back() == '\r' || out.back() == ' ')) out.pop_back();
    return true;
}
// written whole or not at all: a temporary file beside it (0600), its bytes synced, then a rename (WP-I4)
static bool write_atomic(const string& p, const string& s) {
    string tmp = p + ".tmp-" + std::to_string((int)getpid());
    int fd = open(tmp.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0) return false;
    size_t off = 0;
    while (off < s.size()) { ssize_t n = write(fd, s.data() + off, s.size() - off); if (n <= 0) { if (n < 0 && errno == EINTR) continue; break; } off += (size_t)n; }
    bool ok = off == s.size() && fsync(fd) == 0;
    if (close(fd) != 0) ok = false;
    if (ok && rename(tmp.c_str(), p.c_str()) == 0) return true;
    unlink(tmp.c_str());
    return false;
}
static string self_dir() {
    char b[PATH_MAX + 1]; ssize_t n = readlink("/proc/self/exe", b, PATH_MAX);
    if (n <= 0) return ".";
    b[n] = 0; string s = b; size_t k = s.rfind('/');
    return k == string::npos ? "." : s.substr(0, k);
}
static string absolute(const string& p) {
    if (!p.empty() && p[0] == '/') return p;
    char b[PATH_MAX + 1]; if (!getcwd(b, PATH_MAX)) return p;
    return string(b) + "/" + p;
}
static string arg_after(int argc, char** argv, const char* n) { for (int i = 1; i + 1 < argc; i++) if (!strcmp(argv[i], n)) return argv[i + 1]; return ""; }
static bool has_arg(int argc, char** argv, const char* n) { for (int i = 1; i < argc; i++) if (!strcmp(argv[i], n)) return true; return false; }
static string printable(const string& s, size_t n = 200) {   // a text from outside, safe for one log line
    string o; for (unsigned char c : s) { if (o.size() >= n) break; o += (c < 0x20 || c == 0x7f) ? '?' : (char)c; }
    return o;
}

// ---------------------------------------------------------------- the frame's state

static string g_data, g_ui, g_ui_real, g_engine, g_page = "main/index.html", g_run;
static bool g_test = false;
static string g_engine_args;                 // --engine-args (tests only): the engine this frame starts gets these words too (91.3)
static int g_update_calm_s = 300;            // 91.3: the window away this long is a calm moment; a test's --update-calm-s
static bool g_background = false;            // section 35: started at sign-in, the window ready and hidden
static bool g_hidden = false;
static bool g_shown = false;                 // the first page's load finished
static int64_t g_t0 = 0;
static int g_clip_ms = 60000;                // the words' copy is wiped after a minute; --test-clip-ms makes it sooner (31)
static string g_test_scheme;                 // --test-scheme: stands in for the desktop's colour scheme
static string g_test_sandbox, g_test_sandbox_answer, g_test_sandbox_user;   // 105.1's test switches (with --test only)
static string g_test_pdf_dir, g_test_save_dir;   // --test-pdf-dir, --test-save-dir: stand in for the save window (32, 38)
static GtkWindow* g_win = nullptr;
static bool g_sys_dark = false;             // the desktop's colour scheme, as last read
static WebKitWebView* g_view = nullptr;
static GMainLoop* g_loop = nullptr;
static int g_exit = 0;
static bool g_quitting = false;
static string g_closed_why = "the window closed; the engine goes on";
static std::mutex g_log_mu;

static void log_line(const string& kind, const string& text) {
    std::lock_guard<std::mutex> g(g_log_mu);
    string dir = g_data + "/logs";
    make_dirs(dir, 0700);
    int fd = open((dir + "/shell-" + utc_day() + ".log").c_str(), O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0600);
    if (fd < 0) return;
    string s = iso_now() + " " + kind + " " + text + "\n";
    ssize_t put = write(fd, s.data(), s.size());
    (void)put;
    close(fd);
}

// the title bar GTK is given: an empty widget of no height, never shown, so GTK uses its client-side decorations (its
// shadow, corners and edges) and adds no bar of its own; the theme's own height for a title bar is taken off (80.1)
static GtkWidget* no_titlebar() {
    GtkWidget* b = gtk_box_new(GTK_ORIENTATION_HORIZONTAL, 0);
    gtk_widget_add_css_class(b, "dn-notitle");
    gtk_widget_set_visible(b, FALSE);
    return b;
}

// the session bus only when one is already there: never autolaunched, never a bus started for the frame (LX-I7); a
// bus that closes under the frame never ends it
static GDBusConnection* session_bus() {
    static bool tried = false;
    static GDBusConnection* c = nullptr;
    if (tried) return c;
    tried = true;
    const char* addr = getenv("DBUS_SESSION_BUS_ADDRESS");
    const char* rt = getenv("XDG_RUNTIME_DIR");
    bool there = (addr && *addr) || (rt && *rt && access((string(rt) + "/bus").c_str(), F_OK) == 0);
    if (!there) return nullptr;
    c = g_bus_get_sync(G_BUS_TYPE_SESSION, nullptr, nullptr);
    if (c) g_dbus_connection_set_exit_on_close(c, FALSE);
    return c;
}

// ---------------------------------------------------------------- the main thread's queue (lines and states, in order)

struct Item { int kind; string text; };       // 0 a line from the engine, 1 the engine's state changed
static std::mutex g_q_mu;
static std::deque<Item> g_q;
static bool g_q_due = false;
static gboolean q_pump(gpointer);
static void q_post(int kind, const string& text) {
    std::lock_guard<std::mutex> g(g_q_mu);
    g_q.push_back({kind, text});
    if (!g_q_due) { g_q_due = true; g_idle_add_full(G_PRIORITY_DEFAULT, q_pump, nullptr, nullptr); }
}

// ---------------------------------------------------------------- the parts

static void to_view(WebKitWebView* v, const string& json);
static void to_page(const string& json);
static void to_fly(const string& json);
static string state_json();
static void tell_state();
static void tell_window();
static void show_window(const string& token);
static void hide_window();
static void close_window();
static void quit_frame(const string& why);
static void set_ground(bool dark);
static void wipe_secret(const char* why, bool closing);
static void tray_tell();
static void place_loaded();
static unsigned long x11_id_of(GtkWindow* w);
static void upd_now();                       // install.inc: "Restart to update" (91.3)
// section 137 (round P139): a friend's invite link from outside. One link held, two minutes at most, until the page
// answers link_taken; nine digits or the fact of a link that is not whole, never an address (LK-I4); in no log (LK-I5)
// Section 140.5 (round P143): a keyed link is the third kind. Its 121 characters travel as the nine digits do and are
// a secret until used (140.6, LK-I12): in no log line, and every copy this frame makes of them is wiped. Not ours to
// wipe: the command line the desktop built, and WebKit's own copy of the page's message.
// Section 142 (round P145): the address link of the Credits place is the fourth kind, deepnile://credits/<40
// hexadecimal characters>: read by the same reader, held and handed over as a friend's link is. One link is held, the
// newest of any kind. An address is in no log line (CRD-I7); it is no secret, so it is not wiped as an invite's is.
// Round P145 too: a held link no page took is dropped when its two minutes are over (a timer of its own; until now
// only when the next page asked), and the log says, by its kind alone, when the page took a link and when one was
// dropped.
// Section 159 (round P149): every link held has a number of its own (1 for the frame's first, one more at each
// hold; a link that replaces a held one gets a new number). The page's message carries it as "n" and the page's
// link_taken names it back; the frame forgets its link only at an answer that names the held link's number, so an
// answer for a link that was replaced meanwhile never makes the frame forget the newer one (LK-I19). An answer with
// no number is a page from before this round: it forgets what is held, as it did.
struct LinkHeld { bool on = false, bad = false, credits = false, left = false; string code, invite, to; int64_t at = 0; uint32_t n = 0; };
static LinkHeld g_link;
static uint32_t g_link_n = 0;                // 159: the number of the last link held by this frame
static int64_t g_link_hold_ms = 120000;      // a test switch makes it shorter (DN_TEST_LINK_HOLD_MS, with --test only)
static guint g_link_src = 0;                 // the timer of a held link's two minutes
static void link_wipe() {
    dnlink::wipe(g_link.code); dnlink::wipe(g_link.invite); g_link.to.clear(); g_link = LinkHeld();
    if (g_link_src) { g_source_remove(g_link_src); g_link_src = 0; }
}
// the held link's kind in the log's words: never its digits, its text or its address
static const char* link_kind() {
    if (g_link.credits) return g_link.bad ? "a credits link that was not whole" : "a credits link";
    return g_link.bad ? "a friend's link that was not whole" : !g_link.invite.empty() ? "a keyed link" : "a code's link";
}
// the hold is over: the link is forgotten and the log says which kind it was. True when it was dropped here
static bool link_due() {
    if (!g_link.on || mono_ms() - g_link.at < g_link_hold_ms) return false;
    string kind = link_kind();
    link_wipe();
    log_line("LINK", g_link_hold_ms == 120000 ? "a link no page took was dropped after two minutes (" + kind + ")"
                                              : "a link no page took was dropped after a test's hold of " + std::to_string(g_link_hold_ms) + " ms (" + kind + ")");
    return true;
}
static void link_arm();
static gboolean link_timer(gpointer) {       // a timer that came early is set again for the rest
    g_link_src = 0;
    if (g_link.on && !link_due()) link_arm();
    return G_SOURCE_REMOVE;
}
static void link_arm() {                     // the timer for what is left of the hold; nothing before the window is made
    if (!g_win || !g_link.on) return;
    if (g_link_src) g_source_remove(g_link_src);
    int64_t gone = mono_ms() - g_link.at;
    g_link_src = g_timeout_add(gone >= g_link_hold_ms ? 10 : (guint)(g_link_hold_ms - gone) + 20, link_timer, nullptr);
}
// What is held is the one reader's own output and nothing else: nine digits, an invite's text as invite_text gives
// it (121 characters of a-z and 2-7), or an address as address_text gives it (40 characters of 0-9 and a-f), so the
// page's message needs no escaping. Anything else is held as a link that is not whole.
static void link_hold(dnlink::Outside kind, const string& code, const string& invite, const string& to) {
    link_wipe();
    g_link.on = true; g_link.at = mono_ms(); g_link.n = ++g_link_n;   // 159: a new number at every hold
    g_link.credits = kind == dnlink::CREDITS || kind == dnlink::CREDITS_BAD;
    if (kind == dnlink::FRIEND && dnlink::nine_digits(code)) g_link.code = code;
    else if (kind == dnlink::INVITE && dnlink::invite_text(invite, g_link.invite)) { }
    else if (kind == dnlink::CREDITS && dnlink::address_text(to, g_link.to)) { }
    else { dnlink::wipe(g_link.invite); g_link.to.clear(); g_link.bad = true; }
    link_arm();
}
// the page answered link_taken: the frame forgets what it held. Nothing held (a second answer, or one that came
// after the drop): no line.
// Section 159 (LK-I19): an answer that names a number forgets the held link only when the number is the held link's.
// Any other "n" (an older link's, or one that is no number) changes nothing: the link stays held and its two minutes
// run on. The log says so once for a held link, by the held link's kind alone. No "n" at all: a page from before
// round P149, which forgets what is held as it always did
static void link_taken(const J& m) {
    if (!g_link.on) return;
    if (const J* n = m.get("n")) {
        if (!n->is_num() || n->n != (double)g_link.n) {
            if (!g_link.left) { g_link.left = true; log_line("LINK", string("an answer for another link was left: the held one stays (") + link_kind() + ")"); }
            return;
        }
    }
    string kind = link_kind();
    link_wipe();
    log_line("LINK", "the page took the link (" + kind + "): the frame forgot it");
}
static void link_tell();                     // links.inc
static bool frame_mode();                    // install.inc: this window is the program's own, not the installer's or the removal's
static void link_take(dnlink::Outside kind, const string& code, const string& invite, const string& to, const string& token);

#include "engine.inc"                     // the channel to the engine and "Start it" (section 4; 75)
#include "single.inc"                     // one window a user and data folder (75; SH8)
#include "regions.inc"                    // the page's bar as the title bar, the edges (75; 80.1)
#include "view.inc"                       // the web views, their one origin and their refusals (75; P-I4)
#include "clip.inc"                       // the recovery words' copy and Help's address (80.5, 80.8; section 31)
#include "place.inc"                      // the window's size kept (80.9; section 43)
#include "sheet.inc"                      // the sheet's print and PDF, save-as (80.6, 80.7; sections 32, 38)
#include "links.inc"                      // Help's fixed links (80.8; section 44)
#include "winicon.inc"                    // the window's icon on X11 (108)
#include "flyout.inc"                     // the icon's flyout and Quit DeepNile (80.3, 80.4; section 39)
#include "tray.inc"                       // the icon beside the clock, a StatusNotifierItem (80.2)
#include "hook.inc"                       // the test hook, with --test only (75; LX-I4)
#include "install.inc"                    // the installer and the removal (90; plan 10b's M7a)
#include "sandbox.inc"                    // WebKit's sandbox: the frame's own check and the message (105)

// ---------------------------------------------------------------- the window at a computer's question (program-spec 95.5)
// A line of the frame's own watch (its get's answer, or an event of its subscription): taken here, true; any other line
// is the page's, false. At {"side":"home","state":"confirm"} with the window not on the screen (closed to the icon,
// hidden, or minimized) the window is shown as the flyout's "Open DeepNile" shows it (the desktop decides about the
// focus); a window on the screen is left as it is (the page's own watch draws the box). At most once a pairing: a
// confirm is marked when first seen, any other state clears the mark. Nothing else is ever done on a pairing (PU-I3),
// and the log never holds the other computer's name or system, nor the code (PU-I2).
static bool g_pair_seen = false;             // the confirm now running was seen (and the window opened if it was away)
static bool pair_away() {
    if (g_hidden || !g_win || !gtk_widget_get_visible(GTK_WIDGET(g_win))) return true;
    GdkSurface* s = gtk_native_get_surface(GTK_NATIVE(g_win));   // minimized: as the desktop says it (X11; Wayland tells no client)
    return s && GDK_IS_TOPLEVEL(s) && (gdk_toplevel_get_state(GDK_TOPLEVEL(s)) & GDK_TOPLEVEL_STATE_MINIMIZED);
}
// A refused get (95.7: the terms not yet agreed) is asked again every 30 s (pair_tick) and at once when the page's own
// legal.agree is answered ok (below, for the page's lines while one is followed); each refusal's code is logged once
// until the get is answered.
static bool pair_line(const string& line) {
    bool mine = line.find("999999994") != string::npos;
    if (!mine && g_agree_ids.empty()) return false;
    J m;
    if (!dn::parse(line, m) || !m.is_obj()) return false;
    const J* re = m.get("re");
    if (!g_agree_ids.empty() && re && re->is_num()) {   // the page's own line, passed on as it is
        auto it = std::find(g_agree_ids.begin(), g_agree_ids.end(), re->n);
        if (it != g_agree_ids.end()) {
            g_agree_ids.erase(it);
            if (m.flag("ok") && g_pair_due) { g_pair_due = 0; pair_ask(); }   // the page agreed while the get stood refused
            if (m.flag("ok") && g_share_due) { g_share_due = 0; share_ask(); }   // and the share watch with it (122.1)
        }
    }
    if (!mine) return false;
    const J* sub = m.get("sub");
    const J* d = nullptr;
    if (re && re->is_num() && re->n == PAIR_GET) {
        if (!m.flag("ok")) {                     // 95.7: nothing opens; asked again in 30 s, or at once after the agreement
            g_pair_due = mono_ms() + 30000;
            const J* er = m.get("err");
            string code = er && er->is_obj() ? printable(er->str("code"), 60) : string();
            if (code.empty()) code = "?";
            if (code != g_pair_said) {
                g_pair_said = code;
                log_line("PAIR", "the frame's watch of a pairing was refused (" + code + "); asked again every 30 s, and at once when the terms are agreed");
            }
            return true;
        }
        g_pair_due = 0;
        if (!g_pair_said.empty()) { g_pair_said.clear(); log_line("PAIR", "the frame's watch of a pairing set, after a refusal"); }
        d = m.get("r");
    } else if (sub && sub->is_num() && sub->n == PAIR_GET) {
        if (m.str("ev") != "device.pair") return true;
        d = m.get("d");
    } else return false;
    bool confirm = d && d->is_obj() && d->str("side") == "home" && d->str("state") == "confirm";
    if (!confirm) { g_pair_seen = false; return true; }
    if (g_pair_seen) return true;
    g_pair_seen = true;
    if (!pair_away()) return true;
    show_window("");
    log_line("PAIR", "the window opened for a computer's question");
    return true;
}
static gboolean pair_tick(gpointer) {        // every second, on the main loop: a refused get's 30 s (95.5), the watch's (122.1)
    if (g_pair_due && g_es == ES_UP && !g_quitting && mono_ms() >= g_pair_due) { g_pair_due = 0; pair_ask(); }
    if (g_share_due && g_es == ES_UP && !g_quitting && mono_ms() >= g_share_due) { g_share_due = 0; share_ask(); }
    return G_SOURCE_CONTINUE;
}
// 122.1: the frame's own watch of the share state (SHARE_W) and its pause (SHARE_DO); their lines stay here (PM-I3).
// The state is share.now's reason: "OWNER" is the owner's pause, first of the reasons while it holds (7.4).
static bool share_line(const string& line) {
    if (line.find("99999999") == string::npos) return false;
    J m;
    if (!dn::parse(line, m) || !m.is_obj()) return false;
    const J* re = m.get("re");
    const J* sub = m.get("sub");
    auto code_of = [&]() {
        const J* er = m.get("err");
        string code = er && er->is_obj() ? printable(er->str("code"), 60) : string();
        return code.empty() ? string("?") : code;
    };
    if (re && re->is_num() && re->n == SHARE_W) {
        if (!m.flag("ok")) {                     // asked again in 30 s, or at once after the agreement
            g_share_due = mono_ms() + 30000;
            share_state(SH_UNKNOWN);
            string code = code_of();
            if (code != g_share_said) {
                g_share_said = code;
                log_line("SHARE", "the frame's watch of the share state was refused (" + code + "); asked again every 30 s, and at once when the terms are agreed");
            }
            return true;
        }
        g_share_due = 0;
        if (!g_share_said.empty()) { g_share_said.clear(); log_line("SHARE", "the frame's watch of the share state set, after a refusal"); }
        return true;
    }
    if (sub && sub->is_num() && sub->n == SHARE_W) {
        if (m.str("ev") != "share.now" || g_es != ES_UP) return true;
        const J* d = m.get("d");
        if (!d || !d->is_obj()) return true;
        const J* r = d->get("reason");
        share_state(r && r->is_str() && r->s == "OWNER" ? SH_PAUSED : SH_SHARING);
        return true;
    }
    if (re && re->is_num() && re->n == SHARE_DO) {
        if (!m.flag("ok")) log_line("SHARE", "the menu's request was refused (" + code_of() + ")");
        return true;
    }
    return false;
}

static gboolean q_pump(gpointer) {
    std::deque<Item> items;
    { std::lock_guard<std::mutex> g(g_q_mu); items.swap(g_q); g_q_due = false; }
    for (auto& it : items) {
        if (it.kind == 1) { if (g_es != ES_UP) share_state(SH_UNKNOWN); tell_state(); }   // 122.1: not known off the channel
        else if (it.kind == 2) to_page(it.text);  // the installer's word to its page (90)
        else if (it.kind == 3) { log_line("SETUP", "handed over to the installed program"); quit_frame("the setup handed over"); }
        else if (!upd_line(it.text) && !pair_line(it.text) && !share_line(it.text)) route_line(it.text);   // the frame's own answers stay here (91.3, 95.5, 122.1)
    }
    return G_SOURCE_REMOVE;
}

// ---------------------------------------------------------------- the page: messages both ways

// the frame's word as a JavaScript string, never as code: the page parses it as JSON (bridge.js's __dnFrame)
static string js_string(const string& s) {
    string o = "\"";
    for (size_t i = 0; i < s.size(); i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == '\\') o += "\\\\";
        else if (c == '"') o += "\\\"";
        else if (c < 0x20 || c == 0x7f) { char b[16]; snprintf(b, sizeof b, "\\u%04x", c); o += b; }
        else if (c == 0xE2 && i + 2 < s.size() && (unsigned char)s[i + 1] == 0x80 && ((unsigned char)s[i + 2] == 0xA8 || (unsigned char)s[i + 2] == 0xA9)) {
            o += (unsigned char)s[i + 2] == 0xA8 ? "\\u2028" : "\\u2029"; i += 2;
        } else o += (char)c;
    }
    return o + "\"";
}
static void to_view(WebKitWebView* v, const string& json) {
    if (!v) return;
    if (!g_utf8_validate(json.data(), (gssize)json.size(), nullptr)) { log_line("REFUSED", "a line that is not UTF-8 was not given to the page"); return; }
    string script = "window.__dnFrame&&window.__dnFrame(" + js_string(json) + ")";
    webkit_web_view_evaluate_javascript(v, script.c_str(), (gssize)script.size(), nullptr, nullptr, nullptr, nullptr, nullptr);
}
static void to_page(const string& json) { to_view(g_view, json); }
static string state_json() {
    J m = J::obj(); m.set("shell", "engine");
    int s = g_es;
    m.set("state", s == ES_UP ? "up" : s == ES_UPDATE ? "update" : "down");
    return dn::dump(m);
}
static void tell_state() { string s = state_json(); to_page(s); to_fly(s); }   // the frame's own word goes to both pages (39)
static void tell_window() {
    if (!g_win) return;
    J m = J::obj(); m.set("shell", "window"); m.set("maximized", gtk_window_is_maximized(g_win) != FALSE); m.set("active", gtk_window_is_active(g_win) != FALSE);
    to_page(dn::dump(m));
}
static void refuse(const J& id, const char* code, const char* key) {
    J m = J::obj(); m.set("v", 1); m.set("re", id); m.set("ok", false);
    J e = J::obj(); e.set("code", code); e.set("key", key); e.set("d", J::obj()); m.set("err", e);
    to_page(dn::dump(m));
}

static void from_page(const string& text) {
    J m;
    if (!dn::parse(text, m) || !m.is_obj()) return;
    if (const J* sh = m.get("shell")) {
        string what = sh->is_str() ? sh->s : "";
        if (what == "start_engine") { if (g_es == ES_DOWN) start_engine("started by the page's request"); }
        else if (what == "theme") set_ground(m.flag("dark"));
        else if (what == "hello_state") { tell_state(); tray_tell(); links_tell(); link_tell(); }   // section 83; 137.4: a link that waits for a page
        else if (what == "link_taken") link_taken(m);   // 137.4, 140.5, 142: the page has the code, the invite or the address; the frame forgets it (LK-I5, LK-I12); 159: only the link the answer names (LK-I19)
        else if (what == "regions") regions_from_page(m);
        else if (what == "window") {
            string d = m.str("do");
            if (d == "minimize") gtk_window_minimize(g_win);
            else if (d == "maximize") gtk_window_maximize(g_win);
            else if (d == "restore") { if (gtk_window_is_maximized(g_win)) gtk_window_unmaximize(g_win); else gtk_window_present(g_win); }
            else if (d == "close") close_window();
        }
        else if (what == "size") {                // the first run's small window, or the main one (section 29)
            int w = (int)std::max(480.0, std::min(4000.0, m.num("w", 1120)));
            int h = (int)std::max(360.0, std::min(3000.0, m.num("h", 760)));
            if (gtk_window_is_maximized(g_win)) gtk_window_unmaximize(g_win);
            gtk_window_set_default_size(g_win, w, h);
        }
        else if (what == "bar" || what == "buttons") {}   // Windows' top strip and snap layouts (27, 33): no use here
        else if (what == "copy_secret") {         // section 31: the words to the clipboard, marked, wiped later
            bool ok = copy_secret(m.str("text"));
            J r = J::obj(); r.set("shell", "copied"); r.set("ok", ok);
            if (ok) r.set("wipe_s", (double)g_clip_ms / 1000.0);
            to_page(dn::dump(r));
        }
        else if (what == "clear_secret") wipe_secret("the words step ended", false);
        else if (what.compare(0, 6, "sheet_") == 0) sheet_from_page(what, m);
        else if (what == "save_as") save_as(m.str("name", "DeepNile.txt"), m.str("title"));   // section 38
        else if (what == "open") open_fixed(m.str("what"), m.flag("ar"));                    // section 44: a fixed list only
        else if (what == "copy_address") copy_address();
        else if (what.compare(0, 6, "setup_") == 0 || what.compare(0, 7, "remove_") == 0) install_from_page(what, m);   // 90
        else if (what == "update_now") upd_now();                                          // 42.4c, 91.3
        return;
    }
    J id = m.get("id") ? *m.get("id") : J();
    string op = m.str("op");
    if (!id.is_num() || id.n < 1 || id.n >= OWN_IDS || op.empty()) { refuse(id, "bad_request", "err.bad_request"); return; }   // the frame's own ids too (95.5)
    if (op == "hello") { refuse(id, "bad_request", "err.bad_request"); return; }          // the frame alone says hello (SH1)
    if (g_es != ES_UP) { refuse(id, "not_ready", g_es == ES_UPDATE ? "err.f05" : "err.f01"); return; }
    J out = J::obj(); out.set("v", 1); out.set("id", id); out.set("op", op);
    if (const J* a = m.get("a")) out.set("a", *a);
    if (!chan_write(dn::dump(out))) { refuse(id, "not_ready", "err.f01"); return; }
    if (op == "legal.agree") {                    // 95.5: followed to its answer (pair_line), a refused get then asked at once
        if (g_agree_ids.size() >= 8) g_agree_ids.erase(g_agree_ids.begin());
        g_agree_ids.push_back(id.n);
    }
}

// ---------------------------------------------------------------- the window: shown, hidden, closed

static int64_t g_open_asked = 0;             // a second start's request, until the window is mapped
static void on_map(GtkWidget*, gpointer) {
    if (g_open_asked) { log_line("OPENED", std::to_string(mono_ms() - g_open_asked) + " ms after it was asked for"); g_open_asked = 0; }
}
static void show_window(const string& token) {
    if (!g_win) return;
    bool was = g_hidden || !gtk_widget_get_visible(GTK_WIDGET(g_win));
    g_hidden = false;
    if (was) g_open_asked = mono_ms();
    string tok = token.empty() ? g_act_token : token;   // a second start's, or the icon's host's (80.2)
    g_act_token.clear();
    if (!tok.empty()) gtk_window_set_startup_id(g_win, tok.c_str());   // the desktop lets the window come forward
    gtk_window_present(g_win);
    tell_window();
}
static void hide_window() {
    wipe_secret("the window was hidden", false);
    kept_write("the window was hidden");
    gtk_widget_set_visible(GTK_WIDGET(g_win), FALSE);
    g_hidden = true;
    log_line("HIDDEN", "the window was hidden; the frame and the engine go on");
}
static void close_window() {                  // our close button, the desktop's close, Alt+F4 (W-I6)
    if (g_mode != Mode::FRAME && g_work) { log_line("NOTE", "not closed while the files are written (90)"); return; }
    if (g_background) { hide_window(); return; }   // in the background the frame ends with the session or Quit DeepNile
    quit_frame("the window closed; the engine goes on");
}
static gboolean on_close_request(GtkWindow*, gpointer) { close_window(); return TRUE; }
static void quit_frame(const string& why) {
    if (g_quitting) return;
    g_quitting = true;
    g_closed_why = why;
    dialogs_close();                          // a print dialog's own loop ends first (80.6)
    if (g_loop) g_main_loop_quit(g_loop);
}
static gboolean on_signal(gpointer name) {
    quit_frame(string("the frame ended (") + (const char*)name + "); the engine goes on");
    return G_SOURCE_CONTINUE;
}
static void on_window_state(GObject*, GParamSpec*, gpointer) { edges_follow(); tell_window(); place_changed(); }
static void on_css_classes(GObject*, GParamSpec*, gpointer) { edges_follow(); }   // GTK's csd or solid-csd (80.1)
static gboolean bg_engine_start(gpointer) {       // the start at sign-in: sharing starts (Windows' timer 35)
    if (g_es == ES_DOWN) start_engine("started at sign-in");
    return G_SOURCE_REMOVE;
}

// ---------------------------------------------------------------- the ground and the desktop's colour scheme

static GtkCssProvider* g_css = nullptr;
static void set_ground(bool dark) {          // the window's and the view's background: tokens.json's ground (W-I4)
    if (g_win) {
        gtk_widget_remove_css_class(GTK_WIDGET(g_win), dark ? "dn-day" : "dn-night");
        gtk_widget_add_css_class(GTK_WIDGET(g_win), dark ? "dn-night" : "dn-day");
    }
    if (g_view) {
        GdkRGBA c; gdk_rgba_parse(&c, dark ? "#0E1116" : "#FFFFFF");
        webkit_web_view_set_background_color(g_view, &c);
    }
}
static void set_scheme(bool dark, const char* from) {   // the desktop's preference, given to GTK and so to the page
    bool changed = dark != g_sys_dark;
    g_sys_dark = dark;
    g_object_set(gtk_settings_get_default(), "gtk-application-prefer-dark-theme", dark ? TRUE : FALSE, nullptr);
    if (changed || !g_view) set_ground(dark);
    if (changed) fly_ground();
    if (from) log_line("PHASE", string("the desktop's colour scheme: ") + (dark ? "dark" : "light") + " (" + from + ")");
}
static int scheme_of(GVariant* v) {          // the portal's answer, its variants unwrapped: 1 dark, 2 light, 0 none
    GVariant* x = g_variant_ref(v);
    while (x && g_variant_is_of_type(x, G_VARIANT_TYPE_VARIANT)) { GVariant* y = g_variant_get_variant(x); g_variant_unref(x); x = y; }
    int r = -1;
    if (x && g_variant_is_of_type(x, G_VARIANT_TYPE_UINT32)) r = (int)g_variant_get_uint32(x);
    if (x) g_variant_unref(x);
    return r;
}
static void portal_changed(GDBusConnection*, const gchar*, const gchar*, const gchar*, const gchar*, GVariant* p, gpointer) {
    const gchar* ns = nullptr; const gchar* key = nullptr; GVariant* v = nullptr;
    g_variant_get(p, "(&s&sv)", &ns, &key, &v);
    if (ns && key && !strcmp(ns, "org.freedesktop.appearance") && !strcmp(key, "color-scheme")) {
        int s = scheme_of(v);
        if (s >= 0) set_scheme(s == 1, "the portal, changed");
    }
    if (v) g_variant_unref(v);
}
static void scheme_at_start() {
    if (!g_test_scheme.empty()) { set_scheme(g_test_scheme == "dark", "--test-scheme"); return; }
    // the desktop portal (org.freedesktop.appearance color-scheme), at most 300 ms; never a bus or a portal started for it
    if (GDBusConnection* c = session_bus()) {
        GVariant* r = g_dbus_connection_call_sync(c, "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
            "org.freedesktop.portal.Settings", "Read", g_variant_new("(ss)", "org.freedesktop.appearance", "color-scheme"),
            G_VARIANT_TYPE("(v)"), G_DBUS_CALL_FLAGS_NO_AUTO_START, 300, nullptr, nullptr);
        g_dbus_connection_signal_subscribe(c, "org.freedesktop.portal.Desktop", "org.freedesktop.portal.Settings", "SettingChanged",
            "/org/freedesktop/portal/desktop", "org.freedesktop.appearance", G_DBUS_SIGNAL_FLAGS_NONE, portal_changed, nullptr, nullptr);
        if (r) {
            GVariant* v = g_variant_get_child_value(r, 0);
            int s = scheme_of(v);
            g_variant_unref(v); g_variant_unref(r);
            if (s == 1 || s == 2) { set_scheme(s == 1, "the portal"); return; }
        }
    }
    // GTK's own: the application's dark preference, or a theme whose name ends in -dark
    gboolean pref = FALSE; gchar* theme = nullptr;
    g_object_get(gtk_settings_get_default(), "gtk-application-prefer-dark-theme", &pref, "gtk-theme-name", &theme, nullptr);
    bool dark = pref || (theme && g_str_has_suffix(theme, "-dark"));
    g_free(theme);
    set_scheme(dark, "GTK's own setting");
}

// ---------------------------------------------------------------- the start

static string test_dir(int argc, char** argv, const char* name) {   // a test switch's folder, made absolute
    string d = arg_after(argc, argv, name);
    return d.empty() ? d : absolute(d);
}

int main(int argc, char** argv) {
    g_t0 = mono_ms();
    // 137.4 (LK-I7): a start that carries a link is exactly `dn-shell --link <address>` and takes no other word of its
    // command line (Windows' rule, kept the same here). From here on such a start has no arguments at all; its
    // address is read further down by the one reader.
    bool link_start = false; string link_addr;
    for (int i = 1; i < argc; i++) if (!strcmp(argv[i], "--link") || !strncasecmp(argv[i], "deepnile:", 9)) link_start = true;
    if (link_start) { if (argc == 3 && !strcmp(argv[1], "--link")) link_addr = argv[2]; argc = 1; }
    if (has_arg(argc, argv, "--version")) { printf("dn-shell %s (round %s, linux)\n", VERSION, ROUND); return 0; }
    if (has_arg(argc, argv, "--sandbox-check")) return sandbox_check_mode(argc, argv);   // 105.1: before anything else
    g_test = has_arg(argc, argv, "--test");
    g_background = g_hidden = has_arg(argc, argv, "--background");
    string cm = arg_after(argc, argv, "--test-clip-ms"), ts = arg_after(argc, argv, "--test-scheme");
    g_test_pdf_dir = test_dir(argc, argv, "--test-pdf-dir");
    g_test_save_dir = test_dir(argc, argv, "--test-save-dir");
    if ((!cm.empty() || !ts.empty() || !g_test_pdf_dir.empty() || !g_test_save_dir.empty()) && !g_test) return 1;   // a test switch needs --test (LX-I4)
    if (!cm.empty()) g_clip_ms = std::max(200, atoi(cm.c_str()));
    if (!ts.empty() && ts != "dark" && ts != "light") return 1;
    g_test_scheme = ts;
    g_test_sandbox = arg_after(argc, argv, "--test-sandbox"); g_test_sandbox_answer = arg_after(argc, argv, "--test-sandbox-answer");
    g_test_sandbox_user = arg_after(argc, argv, "--test-sandbox-user");
    if ((!g_test_sandbox.empty() || !g_test_sandbox_answer.empty() || !g_test_sandbox_user.empty()) && !g_test) return 1;   // LX-I4
    for (const string* s : {&g_test_sandbox, &g_test_sandbox_user}) if (!s->empty() && *s != "apparmor" && *s != "off") return 1;
    if (!g_test_sandbox_answer.empty() && g_test_sandbox_answer != "get" && g_test_sandbox_answer != "close") return 1;
    g_test_links = arg_after(argc, argv, "--test-links");                                           // 121.1
    if (!g_test_links.empty() && (!g_test || (g_test_links != "gtk" && g_test_links != "own"))) return 1;   // LX-I4
    signal(SIGPIPE, SIG_IGN);

    g_data = arg_after(argc, argv, "--data");
    if (link_start) {   // a test's link start: the folder whose frame gets the link, by the environment alone (an address cannot set it)
        const char* td = getenv("DN_TEST_LINK_DATA");
        if (td && *td == '/') { g_data = td; g_test = true; }
    }
    if (g_test) {   // a test switch, read with --test only: a held link's two minutes made shorter, so a test of its drop need not wait them
        const char* hm = getenv("DN_TEST_LINK_HOLD_MS");
        int ms = hm && strlen(hm) < 8 ? atoi(hm) : 0;
        if (ms >= 200 && ms <= 120000) g_link_hold_ms = ms;
    }
    if (g_data.empty()) {                    // the engine's own folder: $XDG_DATA_HOME or ~/.local/share, then DeepNile
        const char* x = getenv("XDG_DATA_HOME"); const char* home = getenv("HOME");
        if (x && *x == '/') g_data = string(x) + "/DeepNile";
        else if (home && *home) g_data = string(home) + "/.local/share/DeepNile";
        else { fprintf(stderr, "dn-shell: no data folder (no HOME)\n"); return 1; }
    }
    g_data = absolute(g_data);
    if (!make_dirs(g_data, 0700)) { fprintf(stderr, "dn-shell: the data folder cannot be made\n"); return 1; }
    { char b[PATH_MAX + 1]; if (realpath(g_data.c_str(), b)) g_data = b; }
    g_ui = arg_after(argc, argv, "--ui"); if (g_ui.empty()) g_ui = self_dir() + "/ui";
    g_ui = absolute(g_ui);
    g_engine = arg_after(argc, argv, "--engine"); if (g_engine.empty()) g_engine = self_dir() + "/dn-engine";
    g_engine = absolute(g_engine);
    string pg = arg_after(argc, argv, "--page"); if (!pg.empty()) g_page = pg;
    {   // sections 90 and 91 (plan 10b's M7): the installer, the removal and its copy, the update's runner
        string su = arg_after(argc, argv, "--setup"), fm = arg_after(argc, argv, "--setup-test-free-mb");
        string ea = arg_after(argc, argv, "--engine-args"), cs = arg_after(argc, argv, "--update-calm-s");
        if ((!fm.empty() || !ea.empty() || !cs.empty()) && !g_test) return 1;   // test switches (LX-I4)
        g_engine_args = ea;
        if (!cs.empty()) g_update_calm_s = std::max(0, atoi(cs.c_str()));
        if (has_arg(argc, argv, "--update-run")) {               // 91.4: before the lock and before GTK: no window
            g_upd_file = arg_after(argc, argv, "--update-file"); g_upd_to = arg_after(argc, argv, "--update-to");
            g_upd_rollback = has_arg(argc, argv, "--update-rollback"); g_upd_show = has_arg(argc, argv, "--update-show");
            return update_run();
        }
        if (!su.empty()) {
            g_mode = Mode::SETUP; g_setup_src = absolute(su);
            g_setup_file = arg_after(argc, argv, "--setup-file");
            g_setup_version = arg_after(argc, argv, "--setup-version");
            g_setup_size = strtoull(arg_after(argc, argv, "--setup-size").c_str(), nullptr, 10);
            if (!fm.empty()) g_test_free_mb = atoi(fm.c_str());
            if (g_setup_version.empty() || g_background) return 1;
            g_page = "install/index.html";
        } else if (has_arg(argc, argv, "--remove")) {
            return remove_relaunch();
        } else if (has_arg(argc, argv, "--remove-run")) {
            g_mode = Mode::REMOVE;
            if (g_background) return 1;
            g_page = "install/index.html";
            remove_watch_start();                               // its temporary copy goes after its end (90.5)
        }
        late_writer_start();                                    // 116.4: a test switch, with --test only
    }

    if (link_start) {   // 137.4: a friend's link, one that is not whole, or anything else (dropped, its content never logged: LK-I2)
        // 140.5: 139 bytes at most are read (LK-I13); a keyed link gives its invite's text, a secret (140.6): the
        // copies made here are wiped (argv itself stays: the starts further down hand it on, and it is the desktop's)
        // 142: the address link of the Credits place is read by the same reader; its address is in no log line (CRD-I7).
        // The dropped line keeps its words of section 137 for every address that is neither kind of link
        string code, invite, to; const char* why = "long"; dnlink::Outside kind = dnlink::DROP;
        if (link_addr.empty()) { log_line("REFUSED", "a start that names a link among other words: nothing of it taken"); return 1; }
        if (link_addr.size() <= dnlink::MAX_BYTES) kind = dnlink::outside(link_addr, code, invite, to, &why);
        dnlink::wipe(link_addr);
        if (kind == dnlink::DROP) { log_line("REFUSED", string("an address from outside that is not a friend's link (") + (why ? why : "") + "): dropped"); return 0; }
        link_hold(kind, code, invite, to);
        dnlink::wipe(code); dnlink::wipe(invite); to.clear();
    }
    if (g_mode == Mode::FRAME && sys_installed()) sys_frame_start(argv);   // 99.7: this user's own install wins; the entry
    {   // 105: WebKit's sandbox can start here, or no web view at all (SB-I1): before the lock and before GTK
        Sb sb = sandbox_check();
        if (sb == Sb::APPARMOR || sb == Sb::OFF) return sandbox_refused(sb, argv);
        if (sb == Sb::UNKNOWN) log_line("SANDBOX", "the check could not run (fork failed): the frame goes on");
    }
    // one window a user and data folder: the lock, then the first's socket or the second's request (SH8)
    g_run = g_data + "/run";
    int one = single_take();
    if (one == 1) return single_second();
    if (one != 0) return 1;
    log_line("START", string("dn-shell ") + VERSION + " (round " + ROUND + ", linux)" + (g_test ? ", test switches on" : ""));
    if (g_link.on) log_line("LINK", g_link.credits ? "a credits link started DeepNile: it waits for the page" : "a friend's link started DeepNile: it waits for the page");
    if (g_link_hold_ms != 120000) log_line("TEST", "a held link is dropped after " + std::to_string(g_link_hold_ms) + " ms (a test: DN_TEST_LINK_HOLD_MS)");
    if (g_mode == Mode::FRAME) sweep_old_copies();      // 91.3: what a runner, a removal or a setup left before
    {   // problems-spec 2: a marker while the frame runs; found at a start, the last run did not end cleanly
        string mk = g_data + "/frame.running";
        if (access(mk.c_str(), F_OK) == 0) { log_line("NOTE", "the last run of the frame did not end cleanly"); J n = J::obj(); n.set("kind", "frame.unclean"); frame_note(n); }
        int f = open(mk.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
        if (f >= 0) close(f);
    }
    { char b[PATH_MAX + 1]; if (!realpath(g_ui.c_str(), b)) { log_line("FAILED", "the pages' folder is not there: nothing to show"); unlink((g_data + "/frame.running").c_str()); return 1; } g_ui_real = b; }

    g_set_prgname("org.deepnile.DeepNile");   // Wayland's app id and X11's WM_CLASS: the desktop entry M7 installs
    g_set_application_name("DeepNile");
    if (!gtk_init_check()) { log_line("FAILED", "no display (neither Wayland nor X11)"); unlink((g_data + "/frame.running").c_str()); return 1; }
    icon_start();                                        // the windows' icon on X11 (108.1)
    single_listen();
    clip_attach();                                       // KDE's mark on X11 (80.5)

    g_css = gtk_css_provider_new();
    // the ground (W-I4); and the empty title bar of no height (80.1): the theme gives .titlebar a height of its own
    gtk_css_provider_load_from_string(g_css, "window.dn-day { background-color: #FFFFFF; } window.dn-night { background-color: #0E1116; } "
        ".dn-notitle { min-height: 0; min-width: 0; padding: 0; margin: 0; border: none; box-shadow: none; background: none; }");
    gtk_style_context_add_provider_for_display(gdk_display_get_default(), GTK_STYLE_PROVIDER(g_css), GTK_STYLE_PROVIDER_PRIORITY_APPLICATION);

    g_win = GTK_WINDOW(gtk_window_new());
    link_arm();                                          // 137.4: a link that started this frame is held two minutes from its reading
    icon_window(g_win);
    // 108.2: the setup's window stays until the installed frame's has shown (90.4), and KWin numbers equal titles
    gtk_window_set_title(g_win, g_mode != Mode::SETUP ? "DeepNile" : sys_lang_ar() ? "إعداد DeepNile" : "DeepNile Setup");
    // decorated, its title bar an empty widget of no height: GTK draws the theme's shadow, corners and resize edges
    // around the page, whose own bar is the title bar (80.1, decision 1)
    gtk_window_set_titlebar(g_win, no_titlebar());
    gtk_widget_set_overflow(GTK_WIDGET(g_win), GTK_OVERFLOW_HIDDEN);   // the page's corners follow the theme's
    gtk_window_set_default_size(g_win, 1120, 760);
    gtk_widget_set_size_request(GTK_WIDGET(g_win), 760, 540);
    kept_restore();                                      // the size kept on the main page (80.9), before the first show
    scheme_at_start();                                   // before anything paints: the ground (W-I4)
    g_signal_connect(g_win, "close-request", G_CALLBACK(on_close_request), nullptr);
    g_signal_connect(g_win, "notify::maximized", G_CALLBACK(on_window_state), nullptr);
    g_signal_connect(g_win, "notify::fullscreened", G_CALLBACK(on_window_state), nullptr);
    g_signal_connect(g_win, "notify::is-active", G_CALLBACK(on_window_state), nullptr);
    g_signal_connect(g_win, "notify::default-width", G_CALLBACK(on_window_state), nullptr);
    g_signal_connect(g_win, "notify::default-height", G_CALLBACK(on_window_state), nullptr);
    g_signal_connect(g_win, "notify::css-classes", G_CALLBACK(on_css_classes), nullptr);
    g_signal_connect(g_win, "map", G_CALLBACK(on_map), nullptr);
    g_signal_connect(g_win, "realize", G_CALLBACK(place_realized), nullptr);

    if (!make_view()) { log_line("FAILED", "no web view"); unlink((g_data + "/frame.running").c_str()); return 3; }
    set_ground(g_sys_dark);
    GtkWidget* overlay = gtk_overlay_new();
    gtk_overlay_set_child(GTK_OVERLAY(overlay), GTK_WIDGET(g_view));
    edges_make(GTK_OVERLAY(overlay));
    gtk_window_set_child(g_win, overlay);
    regions_attach(g_win);

    if (!g_background) gtk_window_present(g_win);
    else { gtk_widget_realize(GTK_WIDGET(g_win)); g_timeout_add(1500, bg_engine_start, nullptr); }
    edges_follow();
    log_line("PHASE", "the window " + std::to_string(mono_ms() - g_t0) + " ms after the start");
    filter_then_load();                                  // the content filter first, then the page (P-I4)
    std::thread ch(channel_loop);
    if (g_test) hook_listen();
    if (g_mode == Mode::FRAME) g_timeout_add(1000, upd_tick, nullptr);   // 91.3: an update at a calm moment, a rollback at once
    if (g_mode == Mode::FRAME) g_timeout_add(1000, pair_tick, nullptr);  // 95.5: a refused pairing watch asked again
    if (g_background) tray_start();                      // the icon beside the clock, in the background only (LX-I8)
    g_unix_signal_add(SIGTERM, on_signal, (gpointer)"SIGTERM");
    g_unix_signal_add(SIGINT, on_signal, (gpointer)"SIGINT");
    g_unix_signal_add(SIGHUP, on_signal, (gpointer)"SIGHUP");

    g_loop = g_main_loop_new(nullptr, FALSE);
    g_main_loop_run(g_loop);

    wipe_secret("the frame ended", true);                // while the frame still owns the clipboard (31)
    link_wipe();                                         // a link still held is not left in memory at the end (140.6)
    kept_write("the frame ended");
    tray_close();                                        // the item's name let go: the watcher drops the icon
    g_quit = true;
    chan_shutdown();
    ch.join();
    fly_destroy();
    if (g_win) gtk_window_destroy(g_win);               // the web view's processes end with it
    g_win = nullptr; g_view = nullptr;
    for (int i = 0; i < 500 && g_main_context_pending(nullptr); i++) g_main_context_iteration(nullptr, FALSE);
    hook_close();
    single_close();
    unlink((g_data + "/frame.running").c_str());        // a clean end
    log_line("CLOSED", g_closed_why);
    return g_exit;
}
