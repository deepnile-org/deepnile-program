// dn-shell: the DeepNile window's frame on macOS (round P64; docs/program-spec.md 77, after 27 and 75). A small AppKit
// window around the system's WKWebView. It serves the interface from its own folder as deepnile://app/, refuses every
// other address, and owns the one channel to the engine: the page never sees the token (P-I1). The founder's choice of
// 24 Nov: our own frame for each system, not Tauri. Written blind on 28 Nov while the Mac was away: its first build and
// run on the Mac are owed (section 77's list of what to check first).
//
//   DeepNile [--data DIR] [--ui DIR] [--engine PATH] [--page PATH] [--background] [--test [--test-scheme dark|light]
//            [--test-clip-ms N] [--test-pdf-dir DIR] [--test-save-dir DIR] [--test-cloud DIR] [--update-calm-s N]
//            [--engine-args WORDS]] [--version] [--selftest]
//   A friend's invite link (deepnile://friend/<nine digits>, section 137; or a keyed invite's 121 characters there,
//   section 140) and the Credits place's address link (deepnile://credits/<40 hexadecimal characters>, section 142)
//   come from LaunchServices, never the command line.
//   DeepNile --update-run ...   the update's runner, a copy in a temporary folder with no window (93.5; install.inc;
//                               a test's --test-ls, 119.1)
//
// Exit codes: 0 the window closed (or a first frame was brought forward); 3 no web view; 1 anything else. The runner:
// 0 installed, 1 not (its code in <data>/updates/runner.json).
#import <AppKit/AppKit.h>
#import <WebKit/WebKit.h>
#import <CoreGraphics/CoreGraphics.h>
#import <QuartzCore/QuartzCore.h>            // the flyout's round corners: its box's layer (139.6)
#import <CoreServices/CoreServices.h>       // LaunchServices: the runner's LSRegisterURL (93.5 step 6)
#import <Security/Security.h>                // the runner's check of the new bundle's signature (UM-I6)
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>   // the save panel's PDF type (141.3)

#include <crt_externs.h>
#include <dispatch/dispatch.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <poll.h>
#include <pwd.h>
#include <signal.h>
#include <spawn.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include <atomic>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "shell_pure.h"                      // the rules that need no window; includes the engine's json.h

#ifndef POSIX_SPAWN_SETSID
#error "this SDK's spawn.h has no POSIX_SPAWN_SETSID: section 77's start of the engine needs it (a session of its own)"
#endif

using dn::J;
using std::string;

static const char* VERSION = "0.1.13";
static const char* ROUND = "P145";
static const string BASE = "deepnile://app/";
static const NSInteger HOOK_MARK = 0x444E;   // the test hook's own events carry this number (--test only)

// the web view: a WKWebView that never moves the window by itself and shows no menu of the browser's (view.inc)
@interface DNWebView : WKWebView
@end

// ---------------------------------------------------------------- helpers

static int64_t mono_ms() { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000; }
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
static string self_dir() {                    // the program's own folder, every link resolved
    uint32_t n = 0;
    _NSGetExecutablePath(nullptr, &n);
    std::vector<char> b(n + 1, 0);
    if (_NSGetExecutablePath(b.data(), &n) != 0) return ".";
    char r[PATH_MAX + 1];
    string p = realpath(b.data(), r) ? string(r) : string(b.data());
    return dnmac::parent_dir(p);
}
static string absolute(const string& p) {
    if (!p.empty() && p[0] == '/') return p;
    char b[PATH_MAX + 1]; if (!getcwd(b, PATH_MAX)) return p;
    return string(b) + "/" + p;
}
static string arg_after(int argc, char** argv, const char* n) { for (int i = 1; i + 1 < argc; i++) if (!strcmp(argv[i], n)) return argv[i + 1]; return ""; }
static bool has_arg(int argc, char** argv, const char* n) { for (int i = 1; i < argc; i++) if (!strcmp(argv[i], n)) return true; return false; }
static NSString* ns_of(const string& s) {        // never nil: a text that is not UTF-8 becomes empty
    NSString* r = [[NSString alloc] initWithBytes:s.data() length:s.size() encoding:NSUTF8StringEncoding];
    return r ? r : @"";
}
static string str_of(NSString* s) {
    if (!s) return "";
    NSData* d = [s dataUsingEncoding:NSUTF8StringEncoding];
    return d && d.length ? string((const char*)d.bytes, d.length) : string();
}

// ---------------------------------------------------------------- the frame's state

static string g_data, g_ui, g_ui_real, g_engine, g_page = "main/index.html", g_run;
static bool g_test = false;
static bool g_test_ls = false;                // P116 (119.1): a test's runner tells LaunchServices too (--test-ls)
static bool g_background = false;            // section 35: started at sign-in, the window ready and hidden
static bool g_hidden = false;
static bool g_shown = false;                 // the first page's load finished
static int64_t g_t0 = 0;
static int g_clip_ms = 60000;                // the words' copy is wiped after it (31; 141.2); --test-clip-ms makes it sooner
static string g_test_scheme;                 // --test-scheme: stands in for the system's appearance
static NSWindow* g_win = nil;
static DNWebView* g_view = nil;
static int g_exit = 0;
static bool g_quitting = false, g_finished = false, g_power_off = false;
static string g_closed_why = "the window closed; the engine goes on";
static std::mutex g_log_mu;
static int64_t g_open_asked = 0;             // a second start's or a reopen's request, until the window is visible
static bool g_sys_dark = false;              // the system's appearance
static bool g_ground_dark = false;           // the ground worn now (the system's, or the page's chosen look)
static string g_engine_args;                 // --engine-args (tests only): the engine this frame starts gets these words too (93.4)
static int g_update_calm_s = 300;            // --update-calm-s (tests only): the calm time, 5 minutes (93.4)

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

// ---------------------------------------------------------------- the parts

static void to_page(const string& json);
static void tell_state();
static void tell_window();
static void tell_platform(bool always);
static void show_window();
static void hide_window();
static void close_window();
static void quit_frame(const string& why);
static void set_ground(bool dark);
static void from_page(const string& text);
static void bring_forward();
static void activate_app();
static void reveal_view();
static void reveal_soon();
static void regions_clear();
static bool appearance_dark(NSAppearance* a);
static bool upd_line(const string& line);
static bool pair_line(const string& line);
static dnmac::PairWatch g_pair;                   // the frame's own watch of the pairing (95.5): from_page and pair_line
static void menus_follow(bool ar);                // the menu bar in the page's language (137.8)
static void link_from_outside(const string& address);   // 137.4: an address the system handed over; the hook's word too
// 139 (round P141): the icon in the menu bar and its flyout (status.inc, included after the menu bar's own code)
static std::atomic<bool> g_status_on{false};      // the item is in the bar: the channel's thread asks the share watch
static dnmac::ShareWatch g_sharew;                // the frame's own watch of the share state (139.5); the main queue's
static void to_fly(const string& json);
static void fly_hello();
static void fly_hide(const char* why);
static void fly_ground();
static void fly_rules_ready();
static bool share_line(const string& line);
static void share_down();
static void share_said();
static void route_line(const string& line);
static void status_press(bool second, bool by_mouse);
static int status_menu_send(const string& title);
static J status_json();
static DNWebView* fly_page();
static void status_close();
// 141 (round P144): the rest of M3b (clip.inc, links.inc, sheet.inc, place.inc, included after install.inc); what
// view.inc and the test hook use of them
static void place_page(const string& uri);
static J clip_json();
static J panel_json();
static bool panel_end(bool ok);
static J place_json();
static void place_move(double x, double y, double w, double h);
static void place_zoom();

#include "engine.inc"                     // the channel to the engine and "Start it" (sections 4, 74; 77)
#include "single.inc"                     // one window a user and data folder (77; SH8)
#include "regions.inc"                    // the page's bar as the title bar, the Mac's own lights (77)
#include "view.inc"                       // the web view, its one origin and its refusals (77; P-I4)
#include "hook.inc"                       // the test hook, with --test only (77; MC-I4)
#include "install.inc"                    // the updates: the kept bundle, the calm moment, the runner (93; P85)
#include "clip.inc"                       // the recovery words' copy and its wipe, the support address (141.2; 31)
#include "links.inc"                      // Help's fixed links (141.5; 44)
#include "sheet.inc"                      // the recovery sheet's print and PDF, save-as (141.3, 141.4; 32, 38)
#include "place.inc"                      // the window remembers its place and size (141.6; 43)

// ---------------------------------------------------------------- the page: messages both ways

// the frame's word as a JavaScript string, never as code: the page parses it as JSON (bridge.js's __dnFrame)
static void to_page(const string& json) {
    if (!g_view) return;
    if (!dnmac::utf8_valid(json)) { log_line("REFUSED", "a line that is not UTF-8 was not given to the page"); return; }
    [g_view evaluateJavaScript:ns_of(dnmac::to_page_script(json)) completionHandler:nil];
}
static void tell_state() {
    J m = J::obj(); m.set("shell", "engine");
    int s = g_es;
    m.set("state", s == ES_UP ? "up" : s == ES_UPDATE ? "update" : "down");
    to_page(dn::dump(m));
    to_fly(dn::dump(m));                          // 139: the flyout's page too
    if (s != ES_UP) share_down();                 // 139.5: the channel ended, the share state is not known
}
static bool g_last_zoomed = false;
static void tell_window() {
    if (!g_win) return;
    g_last_zoomed = g_win.zoomed;
    J m = J::obj(); m.set("shell", "window"); m.set("maximized", (bool)g_win.zoomed); m.set("active", (bool)g_win.keyWindow);
    to_page(dn::dump(m));
}
static void window_do(const string& d) {          // the page's own three buttons' messages (27), hidden on the Mac
    if (!g_win) return;
    if (d == "minimize") [g_win performMiniaturize:nil];
    else if (d == "maximize") { if (!g_win.zoomed) [g_win zoom:nil]; }
    else if (d == "restore") { if (g_win.miniaturized) [g_win deminiaturize:nil]; else if (g_win.zoomed) [g_win zoom:nil]; }
    else if (d == "close") [g_win performClose:nil];
}

// ---------------------------------------------------------------- section 137 (round P139): a friend's invite link from outside
// LaunchServices hands the address to this program (the bundle's CFBundleURLTypes names the scheme deepnile):
// application:openURLs: below. It is read as text by the one reader (tools/engine/link.h) and never given to the web
// view (LK-I3: the pages' own deepnile://app/ is the view's own handler and is not reachable from here). A friend's
// link: the window is shown and the page gets nine digits; one that is not whole: the page is told; anything else:
// dropped, logged by the reader's word alone (LK-I2). One link is held, two minutes at most, until the page answers
// link_taken (a page still loading gets it at its hello_state). The code is in no log (LK-I5).
// Section 140.5 (round P143): a keyed link is the third kind: 139 bytes of an address are read at most (LK-I13) and
// its invite's 121 characters go to the page as "invite". They are a secret until used (140.6, LK-I12): in no log
// line, and every std::string this frame makes of them is wiped (the held one, the page's message, the script that
// carries it; each built in one buffer that never grows). Not ours to wipe: the NSURL and the NSString the system
// made of the address, the NSString the script is given to the web view as, and WebKit's own copy of it.
// Section 142 (round P145): the address link of the Credits place is the fourth kind, deepnile://credits/<40
// hexadecimal characters>: read by the same reader, held as a friend's link is, given to the page as
// {"shell":"link","kind":"credits","to":"..."} (one that is not whole: {"kind":"credits","bad":true}). One link is
// held, the newest of any kind. An address is in no log line (CRD-I7); it is no secret, so it is not wiped as an
// invite's text is. Round P145 too: a held link no page took is dropped when its two minutes are over (until now
// only when the next page asked), and the log says, by its kind alone, when the page took a link and when one was
// dropped. The messages and the log's words are shell_pure.h's (dnmac::link_msg and its neighbours), so the cases
// that need no window check them. Written with no Mac at hand: never compiled.
// Section 159 (round P149; never compiled): every link held has a number of its own (1 for the frame's first, one
// more at each hold; a link that replaces a held one gets a new number). The page's message carries it as "n" and the
// page's link_taken names it back; the frame forgets its link only at an answer that names the held link's number
// (LK-I19; the rule is dnmac::link_answer). g_link_serial below is another count, the timer's own.
struct LinkHeld { bool on = false, bad = false, credits = false, left = false; string code, invite, to; int64_t at = 0; uint32_t n = 0; };
static LinkHeld g_link;
static uint32_t g_link_n = 0;                 // 159: the number of the last link held by this frame
static int64_t g_link_hold_ms = dnmac::LINK_HOLD_MS;   // a test switch makes it shorter (DN_TEST_LINK_HOLD_MS, with --test only)
static uint64_t g_link_serial = 0;            // counts every hold and every forgetting: a timer's block knows its own link by it
static void link_wipe() { dnlink::wipe(g_link.code); dnlink::wipe(g_link.invite); g_link.to.clear(); g_link = LinkHeld(); g_link_serial++; }
static const char* link_kind() { return dnmac::link_kind(g_link.credits, g_link.bad, !g_link.invite.empty()); }
// the hold is over: the link is forgotten and the log says which kind it was. True when it was dropped here
static bool link_due() {
    if (!g_link.on || mono_ms() - g_link.at < g_link_hold_ms) return false;
    string kind = link_kind();
    link_wipe();
    log_line("LINK", dnmac::link_dropped_words(g_link_hold_ms, kind.c_str()));
    return true;
}
static void link_arm() {                          // on the main queue: the block for what is left of the hold
    if (!g_link.on) return;
    uint64_t serial = g_link_serial;
    int64_t gone = mono_ms() - g_link.at;
    int64_t wait = gone >= g_link_hold_ms ? 10 : g_link_hold_ms - gone + 20;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, wait * (int64_t)NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
        if (!g_link.on || g_link_serial != serial) return;   // taken, replaced or dropped since
        if (!link_due()) link_arm();              // a block that came early (the two clocks differ over a sleep): again for the rest
    });
}
static void link_tell() {
    if (!g_link.on || link_due()) return;
    string m;
    dnmac::link_msg(m, g_link.n, g_link.credits, g_link.bad, g_link.code, g_link.invite, g_link.to);   // 159: with the held link's number
    if (g_view) {                                 // as to_page's script (dnmac::to_page_script), built in one buffer so that it can be wiped
        string script;
        dnmac::link_script(script, m);
        // the NSString made of the script and WebKit's own copy of it are the system's: not ours to wipe
        [g_view evaluateJavaScript:ns_of(script) completionHandler:nil];
        dnlink::wipe(script);
    }
    dnlink::wipe(m);
}
// the page answered link_taken: the frame forgets what it held. Nothing held (a second answer, or one that came
// after the drop): no line.
// Section 159 (LK-I19; never compiled): an answer that names a number forgets the held link only when the number is
// the held link's. Any other "n" changes nothing: the link stays held and its two minutes run on; the log says so
// once for a held link, by the held link's kind alone. No "n" at all: a page from before round P149, which forgets
// what is held as it always did
static void link_taken(const J& m) {
    const J* n = m.get("n");
    dnmac::LinkAnswer a = dnmac::link_answer(g_link.on, g_link.n, n != nullptr, n && n->is_num(), n && n->is_num() ? n->n : 0);
    if (a == dnmac::LINK_NONE) return;
    if (a == dnmac::LINK_LEFT) {
        if (!g_link.left) { g_link.left = true; log_line("LINK", dnmac::link_left_words(link_kind())); }
        return;
    }
    string kind = link_kind();
    link_wipe();
    log_line("LINK", dnmac::link_taken_words(kind.c_str()));
}
static void link_from_outside(const string& address) {   // on the main thread
    string code, invite, to; const char* why = "long"; dnlink::Outside kind = dnlink::DROP;
    if (address.size() <= dnlink::MAX_BYTES) kind = dnlink::outside(address, code, invite, to, &why);
    // the dropped line keeps its words of section 137 for every address that is neither kind of link
    if (kind == dnlink::DROP) { log_line("REFUSED", string("an address from outside that is not a friend's link (") + (why ? why : "") + "): dropped"); return; }
    link_wipe();
    g_link.on = true; g_link.at = mono_ms(); g_link.n = ++g_link_n;   // 159: a new number at every hold
    g_link.credits = kind == dnlink::CREDITS || kind == dnlink::CREDITS_BAD;
    // held: the reader's own output and nothing else (digits, an invite's text or an address, each read once more)
    if (kind == dnlink::FRIEND && dnlink::nine_digits(code)) g_link.code = code;
    else if (kind == dnlink::INVITE && dnlink::invite_text(invite, g_link.invite)) { }
    else if (kind == dnlink::CREDITS && dnlink::address_text(to, g_link.to)) { }
    else { dnlink::wipe(g_link.invite); g_link.to.clear(); g_link.bad = true; }
    dnlink::wipe(code); dnlink::wipe(invite); to.clear();
    log_line("LINK", dnmac::link_came_words(g_link.credits, g_link.bad, !g_link.invite.empty()));
    link_arm();
    show_window();
    link_tell();
}

static void from_page(const string& text) {
    J m;
    if (!dn::parse(text, m) || !m.is_obj()) return;
    if (const J* sh = m.get("shell")) {
        string what = sh->is_str() ? sh->s : "";
        if (what == "start_engine") { if (g_es == ES_DOWN) start_engine("started by the page's request"); }
        else if (what == "theme") set_ground(m.flag("dark"));
        else if (what == "hello_state") { tell_state(); tell_window(); tell_platform(true); links_tell(); link_tell(); }   // 83: its system links (none); 137.4: a link that waits for a page
        else if (what == "link_taken") link_taken(m);   // 137.4, 140.5, 142: the page has the code, the invite or the address; the frame forgets it (LK-I5, LK-I12); 159: only the link the answer names (LK-I19)
        else if (what == "regions") regions_from_page(m);
        else if (what == "window") window_do(m.str("do"));
        else if (what == "size") {                // the first run's small window, or the main one (section 29), centred
            double w = 1120, h = 760;
            dnmac::size_clamp(m.num("w", 1120), m.num("h", 760), w, h);
            if (g_win.zoomed) [g_win zoom:nil];
            [g_win setContentSize:NSMakeSize(w, h)];
            [g_win center];
        }
        else if (what == "bar" || what == "buttons") {}   // Windows' top strip and snap layouts (27, 33): no use here
        else if (what == "update_now") upd_now();        // Settings' "Restart to update" (42.4c; 93.4)
        else if (what == "copy_secret") {         // 141.2 (31): the recovery words to the pasteboard, marked, wiped later
            J* t = const_cast<J*>(m.get("text")); // m is this function's own: its copy of the words is wiped once given
            bool ok = t && t->is_str() && copy_secret(t->s);
            if (t && t->is_str()) dnlink::wipe(t->s);
            to_page(dnmac::copied_msg(ok, g_clip_ms));
        }
        else if (what == "clear_secret") wipe_secret("the words step ended", false);
        else if (what.compare(0, 6, "sheet_") == 0) sheet_from_page(what, m);   // 141.3 (32)
        else if (what == "save_as") save_as(m.str("name"), m.str("title"));     // 141.4 (38): the owner chooses where
        else if (what == "open") open_fixed(m.str("what"), m.flag("ar"));       // 141.5 (44): a fixed list only
        else if (what == "copy_address") copy_address();
        else if (what == "remove_info") {         // the removal is M4's (said, nothing installed to remove); 124's update word
            string words, reply;
            dnmac::later_of(what, words, reply);
            log_line("LATER", words + ": M4's, not in this frame yet");
            J r = J::obj(); r.set("shell", "remove_info"); r.set("installed", false); r.set("update", update_word_here());
            to_page(dn::dump(r));
        }
        else {                                    // a page message of M4: said, never waited for
            string words, reply;
            if (const char* its_round = dnmac::later_of(what, words, reply)) {
                log_line("LATER", words + ": " + its_round + "'s, not in this frame yet");
                if (!reply.empty()) to_page(reply);
            }
        }
        return;
    }
    string out, code, key;                        // a request: hello refused (SH1), F01 or F05 while not up, else on
    J rid = m.get("id") ? *m.get("id") : J();
    if (!dnmac::page_request(m, g_es, out, code, key)) { to_page(dnmac::refusal(rid, code, key)); return; }   // the frame's own ids too (95.5)
    if (!chan_write(out)) { to_page(dnmac::refusal(rid, "not_ready", "err.f01")); return; }
    g_pair.page_asked(rid, m.str("op"));          // 95.5: the page's legal.agree followed to its answer
}

// ---------------------------------------------------------------- the window: shown, hidden, closed

static void activate_app() {
    if (@available(macOS 14.0, *)) [NSApp activate];   // cooperative: the system may refuse it (77)
    else [NSApp activateIgnoringOtherApps:YES];
}
static void bring_forward() {                     // as a Mac title bar's press: the window comes forward
    if (!NSApp.active) activate_app();
    [g_win makeKeyAndOrderFront:nil];
}
static void first_show() {                        // a start by hand: shown and given the focus; a test's takes no focus
    if (g_test) { [g_win orderFrontRegardless]; place_shown(); return; }
    activate_app();
    [g_win makeKeyAndOrderFront:nil];
    place_shown();                                // 141.6: a place kept as zoomed is zoomed at the first show
}
static void show_window() {                       // a second start, a reopen, or the hook
    if (!g_win) return;
    bool was = g_hidden || !g_win.visible;
    g_hidden = false;
    if (was && !g_open_asked) g_open_asked = mono_ms();
    if (!g_test) [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];   // the Dock icon, while shown
    [NSApp unhide:nil];
    if (g_win.miniaturized) [g_win deminiaturize:nil];
    if (g_test) [g_win orderFrontRegardless];
    else {
        activate_app();
        [g_win makeKeyAndOrderFront:nil];
        [g_win orderFrontRegardless];             // macOS 14 may refuse the activation: the window still comes front
        dispatch_async(dispatch_get_main_queue(), ^{ if (!NSApp.active) activate_app(); });   // once the policy took
    }
    place_shown();                                // 141.6: started in the background and kept as zoomed: zoomed now
    tell_window();
    reveal_soon();
}
static bool g_hide_after_fs = false;              // out of full screen first, then hidden
static void hide_window() {
    if (!g_win) return;
    if (g_win.styleMask & NSWindowStyleMaskFullScreen) { g_hide_after_fs = true; [g_win toggleFullScreen:nil]; return; }
    wipe_secret("the window was hidden", false);  // 141.2: a copy of the words that still waits (31)
    kept_write("the window was hidden");          // 141.6: the place, while the window is still shown (43)
    [g_win orderOut:nil];
    g_hidden = true;
    if (!g_test) [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];   // no Dock icon while hidden
    log_line("HIDDEN", "the window was hidden; the frame and the engine go on");
}
static void close_window() {                      // the red light, the page's close (W-I6)
    if (g_background) { hide_window(); return; }  // in the background the frame ends only by ⌘Q or the session's end
    quit_frame("the window closed; the engine goes on");
}
// program-spec 95.5: an engine line, on the main queue. The frame's own watch of the pairing (its get's answer, its
// subscription's events) is taken here (true), never the page's. At the home side's confirm, first seen while the window
// is away (closed to the background, hidden, the app hidden, or minimized), the window is shown as a second start or a
// reopen shows it (the system decides about the focus); at most once a pairing (dnmac::PairWatch). The log never holds
// the other computer's name or system, nor the code (PU-I2).
// A refused get (the terms not yet agreed, 95.7) is asked again every 30 s (pair_tick) and at once when the page's own
// legal.agree is answered ok; each refusal's code is logged once. (g_pair: beside the declarations above)
static bool pair_line(const string& line) {
    bool mine = line.find("999999994") != string::npos;
    if (!mine && g_pair.agree.empty()) return false;
    J m;
    if (!dn::parse(line, m) || !m.is_obj()) return false;
    if (g_pair.agreed(m)) {                       // the page agreed while the get stood refused: asked at once
        chan_write(dnmac::pair_get_line());
        if (g_status_on && g_sharew.agreed()) chan_write(dnmac::share_watch_line());   // 139.5: the share watch too
    }
    if (!mine) return false;
    bool away = g_hidden || !g_win || !g_win.visible || g_win.miniaturized || NSApp.hidden;
    dnmac::PairTake t = g_pair.take(m, away, mono_ms());
    if (t == dnmac::PT_PAGE) return false;
    if (!g_pair.say.empty()) log_line("PAIR", g_pair.say);
    if (t == dnmac::PT_OPEN) {
        show_window();
        log_line("PAIR", "the window opened for a computer's question");
    }
    return true;
}
static dispatch_source_t g_pair_timer = nil;
static void pair_start() {                        // every second, on the main queue: a refused get's 30 s (95.5)
    g_pair_timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, dispatch_get_main_queue());
    dispatch_source_set_timer(g_pair_timer, dispatch_time(DISPATCH_TIME_NOW, (int64_t)NSEC_PER_SEC), NSEC_PER_SEC, NSEC_PER_SEC / 10);
    dispatch_source_set_event_handler(g_pair_timer, ^{
        if (g_es != ES_UP || g_quitting) return;
        if (g_pair.tick(mono_ms())) chan_write(dnmac::pair_get_line());
        if (g_status_on && g_sharew.tick(mono_ms())) chan_write(dnmac::share_watch_line());   // 139.5: a refused share watch, every 30 s
    });
    dispatch_resume(g_pair_timer);
}
// the engine asked to stop: every Quit DeepNile of the Mac says it (139.9; the owner's decision of 9 Dec 2026)
static void ask_engine_quit() {
    J q = J::obj(); q.set("v", 1); q.set("id", 999999999); q.set("op", "engine.quit");
    if (g_es == ES_UP) chan_write(dn::dump(q));
}
static void quit_frame(const string& why) {
    if (g_quitting) return;
    g_quitting = true;
    g_closed_why = why;
    [NSApp terminate:nil];
}
// the frame's end, once: the channel closed, the sockets and the lock let go, the marker removed, the CLOSED line
static void finish() {
    if (g_finished) return;
    g_finished = true;
    g_quit = true;
    kept_write("the frame ended");                // 141.6: the window's place (43)
    wipe_secret("the frame ended", true);         // 141.2: the words' copy, while it is still the frame's own (31)
    link_wipe();                                  // a link still held is not left in memory at the end (140.6)
    status_close();                              // 139.9: the item out of the bar, the flyout away
    chan_shutdown();
    if (g_chan.joinable()) g_chan.join();
    hook_close();
    single_close();
    unlink((g_data + "/frame.running").c_str());   // a clean end
    log_line("CLOSED", g_closed_why);
}

// ---------------------------------------------------------------- the ground and the system's appearance

static NSColor* ground_colour(bool dark) {        // tokens.json's ground
    return dark ? [NSColor colorWithSRGBRed:0x0E / 255.0 green:0x11 / 255.0 blue:0x16 / 255.0 alpha:1.0]
                : [NSColor colorWithSRGBRed:1.0 green:1.0 blue:1.0 alpha:1.0];
}
static void set_ground(bool dark) {               // the window's and the view's ground (W-I4); never the appearance (77)
    g_ground_dark = dark;
    NSColor* c = ground_colour(dark);
    if (g_win) g_win.backgroundColor = c;
    if (g_view) g_view.underPageBackgroundColor = c;
    fly_ground();                                 // 139.6: the flyout's ground with it
}
static bool appearance_dark(NSAppearance* a) {
    if (!a) return false;
    NSAppearanceName n = [a bestMatchFromAppearancesWithNames:@[NSAppearanceNameAqua, NSAppearanceNameDarkAqua]];
    return n && [n isEqualToString:NSAppearanceNameDarkAqua];
}
static void look_changed() {                      // followed live: the ground follows the system's look (the page's
    bool dark = appearance_dark(NSApp.effectiveAppearance);   // own choice comes back by its theme message)
    if (dark == g_sys_dark) return;
    g_sys_dark = dark;
    set_ground(dark);
    log_line("PHASE", string("the system's appearance: ") + (dark ? "dark" : "light") + " (changed)");
}

@interface DNLook : NSObject
@end
@implementation DNLook
- (void)observeValueForKeyPath:(NSString*)path ofObject:(id)object change:(NSDictionary<NSKeyValueChangeKey, id>*)change context:(void*)context {
    (void)path; (void)object; (void)change; (void)context;
    dispatch_async(dispatch_get_main_queue(), ^{ look_changed(); });
}
@end

// ---------------------------------------------------------------- the application and the window's delegate

@interface DNApp : NSObject <NSApplicationDelegate, NSWindowDelegate>
@end
@implementation DNApp
- (void)applicationDidFinishLaunching:(NSNotification*)note {
    (void)note;
    if (!g_background) first_show();
}
// a second open through LaunchServices (the Finder, the Dock, Launchpad, Spotlight): no second copy, this window forward
- (BOOL)applicationShouldHandleReopen:(NSApplication*)app hasVisibleWindows:(BOOL)visible {
    (void)app; (void)visible;
    show_window();
    return NO;
}
// 137.4: an address LaunchServices hands this program, running or just started (the window is made before the run
// loop, so it is there). Four at once at most; each read as text, 139 bytes at most (LK-I13, 140.5: a longer one is
// never turned into bytes and is dropped as `long`). The bytes made here are wiped (140.6); the system's own NSURL
// and NSString are not ours to wipe. Round P145: the bytes are taken straight into a buffer of this function's own
// (getCString), not through an NSData the frame could not wipe (str_of's way). 142: the Credits place's address
// link comes the same way
- (void)application:(NSApplication*)app openURLs:(NSArray<NSURL*>*)urls {
    (void)app;
    NSUInteger n = 0;
    for (NSURL* u in urls) {
        if (n++ >= 4) { log_line("REFUSED", "more than four addresses handed over at once: the rest dropped"); break; }
        NSString* s = u.absoluteString;
        char buf[4 * dnlink::MAX_BYTES + 1];      // 139 UTF-16 units are 417 bytes of UTF-8 at most
        string a;
        if (s.length <= dnlink::MAX_BYTES && [s getCString:buf maxLength:sizeof buf encoding:NSUTF8StringEncoding]) a = buf;
        else a.assign(dnlink::MAX_BYTES + 1, 'x');   // too long, or not text: dropped as `long`, nothing of it read
        { volatile char* vb = buf; for (size_t i = 0; i < sizeof buf; i++) vb[i] = 0; }
        link_from_outside(a);
        dnlink::wipe(a);
    }
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication*)app { (void)app; return NO; }
- (BOOL)applicationSupportsSecureRestorableState:(NSApplication*)app { (void)app; return YES; }
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication*)app {
    (void)app;
    if (!g_quitting) {                            // ⌘Q, or the system's own quit at the session's end
        g_quitting = true;
        if (!g_power_off) {                       // the app menu's Quit and ⌘Q stop the engine too, as the item's Quit
            ask_engine_quit();
            log_line("QUIT", "DeepNile quit by its owner (the menu bar's Quit): the engine asked to stop, the frame ends");
        }
        g_closed_why = g_power_off ? "the frame ended (the session ends); the engine goes on" : "DeepNile quit by its owner; the engine asked to stop";
    }
    return NSTerminateNow;
}
- (void)applicationWillTerminate:(NSNotification*)note {
    (void)note;
    finish();
    _exit(g_exit);                                // the log is written; no static destructor races a thread still waiting
}
- (BOOL)windowShouldClose:(NSWindow*)window { (void)window; close_window(); return NO; }
- (void)windowDidResize:(NSNotification*)note {
    (void)note;
    if ((bool)g_win.zoomed != g_last_zoomed) tell_window();
    place_changed();                              // 141.6: kept half a second after it stops changing (43)
    dispatch_async(dispatch_get_main_queue(), ^{ [g_win layoutIfNeeded]; tell_platform(false); });   // after AppKit's layout
}
// 141.6 (43): the window's place. A move, a resize's end; the rectangle before a zoom and before full screen is taken
// as each is asked, so no frame of AppKit's own animation is kept
- (void)windowDidMove:(NSNotification*)note { (void)note; place_changed(); }
- (void)windowDidEndLiveResize:(NSNotification*)note { (void)note; place_changed(); }
- (BOOL)windowShouldZoom:(NSWindow*)window toFrame:(NSRect)frame { (void)window; (void)frame; place_before_change(); return YES; }
- (void)windowWillEnterFullScreen:(NSNotification*)note { (void)note; place_before_change(); }
- (void)windowDidBecomeKey:(NSNotification*)note { (void)note; tell_window(); }
- (void)windowDidResignKey:(NSNotification*)note { (void)note; tell_window(); }
- (void)windowDidMiniaturize:(NSNotification*)note { (void)note; tell_window(); }
- (void)windowDidDeminiaturize:(NSNotification*)note { (void)note; tell_window(); place_changed(); }
- (void)windowDidEnterFullScreen:(NSNotification*)note { (void)note; tell_window(); tell_platform(false); }
- (void)windowDidExitFullScreen:(NSNotification*)note {
    (void)note;
    tell_window();
    tell_platform(false);
    place_changed();
    if (g_hide_after_fs) { g_hide_after_fs = false; hide_window(); }
}
- (void)windowDidChangeOcclusionState:(NSNotification*)note {
    (void)note;
    if (!(g_win.occlusionState & NSWindowOcclusionStateVisible)) return;
    if (g_open_asked) { log_line("OPENED", std::to_string(mono_ms() - g_open_asked) + " ms after it was asked for"); g_open_asked = 0; }
    tell_platform(false);
    reveal_soon();
}
@end

// ---------------------------------------------------------------- macOS's own menu bar (77)

// Both languages (137.8, round P139). Until now the items were English alone, though the program's language has been kept
// for macOS since P92. The system's own items say what a Mac's own programs say in Arabic; Quit says the tray's and
// Linux's menu's words (136.6 point 3: one name for one thing). Each item keeps its English title as its represented
// object, so the test hook finds an item by either. The menus are built again when the page's language changes
// (menus_follow, from regions.inc's keep_language), as Linux's menu reads the language at each opening.
static bool g_menus_ar = false, g_menus_made = false;
static NSMenuItem* menu_item(NSString* en, NSString* ar, SEL action, NSString* key, NSEventModifierFlags mods) {
    NSMenuItem* i = [[NSMenuItem alloc] initWithTitle:(g_menus_ar ? ar : en) action:action keyEquivalent:key ? key : @""];
    if (key.length) i.keyEquivalentModifierMask = mods;
    i.representedObject = en;
    return i;
}
static void make_menus(bool ar) {
    g_menus_ar = ar; g_menus_made = true;
    const NSEventModifierFlags CMD = NSEventModifierFlagCommand;
    NSMenu* bar = [[NSMenu alloc] init];
    // the app menu (its title is the program's name, set by the system)
    NSMenuItem* appTop = [[NSMenuItem alloc] init];
    NSMenu* app = [[NSMenu alloc] initWithTitle:@"DeepNile"];
    [app addItem:menu_item(@"About DeepNile", @"حول DeepNile", @selector(orderFrontStandardAboutPanel:), nil, 0)];
    [app addItem:[NSMenuItem separatorItem]];
    [app addItem:menu_item(@"Hide DeepNile", @"إخفاء DeepNile", @selector(hide:), @"h", CMD)];
    [app addItem:menu_item(@"Hide Others", @"إخفاء الآخرين", @selector(hideOtherApplications:), @"h", CMD | NSEventModifierFlagOption)];
    [app addItem:menu_item(@"Show All", @"إظهار الكل", @selector(unhideAllApplications:), nil, 0)];
    [app addItem:[NSMenuItem separatorItem]];
    [app addItem:menu_item(@"Quit DeepNile", @"اخرج من DeepNile", @selector(terminate:), @"q", CMD)];
    appTop.submenu = app;
    [bar addItem:appTop];
    // Edit: the web view's own actions (without them ⌘C and ⌘V do nothing in a WKWebView)
    NSMenuItem* editTop = [[NSMenuItem alloc] init];
    NSMenu* edit = [[NSMenu alloc] initWithTitle:ar ? @"تحرير" : @"Edit"];
    [edit addItem:menu_item(@"Undo", @"تراجع", NSSelectorFromString(@"undo:"), @"z", CMD)];
    [edit addItem:menu_item(@"Redo", @"إعادة", NSSelectorFromString(@"redo:"), @"z", CMD | NSEventModifierFlagShift)];
    [edit addItem:[NSMenuItem separatorItem]];
    [edit addItem:menu_item(@"Cut", @"قص", NSSelectorFromString(@"cut:"), @"x", CMD)];
    [edit addItem:menu_item(@"Copy", @"نسخ", NSSelectorFromString(@"copy:"), @"c", CMD)];
    [edit addItem:menu_item(@"Paste", @"لصق", NSSelectorFromString(@"paste:"), @"v", CMD)];
    [edit addItem:menu_item(@"Select All", @"تحديد الكل", NSSelectorFromString(@"selectAll:"), @"a", CMD)];
    editTop.submenu = edit;
    editTop.representedObject = @"Edit";
    [bar addItem:editTop];
    // Window: the system lists the window here and adds its own items
    NSMenuItem* winTop = [[NSMenuItem alloc] init];
    NSMenu* win = [[NSMenu alloc] initWithTitle:ar ? @"نافذة" : @"Window"];
    [win addItem:menu_item(@"Minimize", @"تصغير", @selector(performMiniaturize:), @"m", CMD)];
    [win addItem:menu_item(@"Zoom", @"تكبير/تصغير", @selector(performZoom:), nil, 0)];
    [win addItem:[NSMenuItem separatorItem]];
    [win addItem:menu_item(@"Bring All to Front", @"إحضار الكل إلى الأمام", @selector(arrangeInFront:), nil, 0)];
    winTop.submenu = win;
    winTop.representedObject = @"Window";
    [bar addItem:winTop];
    NSApp.mainMenu = bar;
    NSApp.windowsMenu = win;
}
// the page said its language (regions.inc): the menus follow it while the program runs
static void menus_follow(bool ar) {
    if (!g_menus_made || ar == g_menus_ar) return;
    make_menus(ar);
    log_line("PHASE", string("the menus are in ") + (ar ? "Arabic" : "English") + " now: the page's language changed");
}
// the language macOS gives this program at its start: its own kept one (P92), else the Mac's
static bool start_lang_ar() {
    NSString* l = NSLocale.preferredLanguages.firstObject;
    return [l isKindOfClass:[NSString class]] && ([l isEqualToString:@"ar"] || [l hasPrefix:@"ar-"] || [l hasPrefix:@"ar_"]);
}

#include "status.inc"                     // the icon in the menu bar, its short menu and its flyout (139; P141)

// ---------------------------------------------------------------- the start

static DNApp* g_app = nil;
static DNLook* g_look = nil;
static id g_power_obs = nil;
static NSMutableArray* g_signals = nil;

static void make_window() {
    [NSWindow setAllowsAutomaticWindowTabbing:NO];       // no tab items of the system's
    NSWindowStyleMask sm = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable
                         | NSWindowStyleMaskResizable | NSWindowStyleMaskFullSizeContentView;
    g_win = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 1120, 760) styleMask:sm backing:NSBackingStoreBuffered defer:NO];
    g_win.releasedWhenClosed = NO;
    g_win.title = @"DeepNile";                            // the Window menu's and Mission Control's
    g_win.titleVisibility = NSWindowTitleHidden;          // the page's bar is the title bar, under the lights
    g_win.titlebarAppearsTransparent = YES;
    g_win.titlebarSeparatorStyle = NSTitlebarSeparatorStyleNone;
    g_win.contentMinSize = NSMakeSize(760, 540);
    g_win.tabbingMode = NSWindowTabbingModeDisallowed;
    g_win.restorable = NO;                                // the window's place is section 43's (place.inc; MB-I8), not the system's
    g_win.movableByWindowBackground = NO;
    g_win.collectionBehavior = g_win.collectionBehavior | NSWindowCollectionBehaviorFullScreenPrimary;
    g_win.delegate = g_app;
    [g_win center];
}
static void on_signal(int sig, const char* name) {      // the session's end and a Terminal's Ctrl+C: a clean end
    signal(sig, SIG_IGN);                                 // a dispatch source needs the default action off
    dispatch_source_t s = dispatch_source_create(DISPATCH_SOURCE_TYPE_SIGNAL, (uintptr_t)sig, 0, dispatch_get_main_queue());
    dispatch_source_set_event_handler(s, ^{ quit_frame(string("the frame ended (") + name + "); the engine goes on"); });
    dispatch_resume(s);
    [g_signals addObject:s];
}

int main(int argc, char** argv) {
    @autoreleasepool {
        g_t0 = mono_ms();
        if (has_arg(argc, argv, "--version")) { printf("dn-shell %s (round %s, macos)\n", VERSION, ROUND); return 0; }
        if (has_arg(argc, argv, "--selftest")) {          // the pure cases: no window, no window server
            string rep;
            int bad = dnmac::selftest(rep);
            fputs(rep.c_str(), stdout);
            printf("selftest: %s (dn-shell %s, round %s, macos)\n", bad ? "FAILED" : "passed", VERSION, ROUND);
            return bad ? 1 : 0;
        }
        g_test = has_arg(argc, argv, "--test");
        g_background = g_hidden = has_arg(argc, argv, "--background");
        string cm = arg_after(argc, argv, "--test-clip-ms"), ts = arg_after(argc, argv, "--test-scheme");
        bool upd_test = has_arg(argc, argv, "--engine-args") || has_arg(argc, argv, "--update-calm-s") || has_arg(argc, argv, "--test-ls");
        // 141.1: the suite's stand-ins for the two save panels, and its own cloud folder
        bool m3b_test = has_arg(argc, argv, "--test-pdf-dir") || has_arg(argc, argv, "--test-save-dir") || has_arg(argc, argv, "--test-cloud");
        if ((!cm.empty() || !ts.empty() || upd_test || m3b_test) && !g_test) return 1;   // a test switch needs --test (MC-I4)
        {
            string pd = arg_after(argc, argv, "--test-pdf-dir"), sd = arg_after(argc, argv, "--test-save-dir"), cd = arg_after(argc, argv, "--test-cloud");
            if (!pd.empty()) g_test_pdf_dir = absolute(pd);
            if (!sd.empty()) g_test_save_dir = absolute(sd);
            if (!cd.empty()) g_test_cloud = absolute(cd);
        }
        g_engine_args = arg_after(argc, argv, "--engine-args");
        g_test_ls = g_test && has_arg(argc, argv, "--test-ls");
        { string uc = arg_after(argc, argv, "--update-calm-s"); if (!uc.empty()) g_update_calm_s = std::max(0, atoi(uc.c_str())); }
        bool runner = has_arg(argc, argv, "--update-run");
        if (runner) {                                     // 93.5: the plan
            g_upd_file = arg_after(argc, argv, "--update-file"); g_upd_to = arg_after(argc, argv, "--update-to");
            g_upd_app = arg_after(argc, argv, "--update-app");
            g_upd_rollback = has_arg(argc, argv, "--update-rollback"); g_upd_show = has_arg(argc, argv, "--update-show");
        }
        if (!cm.empty()) g_clip_ms = std::max(200, atoi(cm.c_str()));
        if (!ts.empty() && ts != "dark" && ts != "light") return 1;
        g_test_scheme = ts;
        // a test switch, read with --test only: a held link's two minutes made shorter, so a test of its drop need not wait them
        if (g_test) g_link_hold_ms = dnmac::link_hold_of(getenv("DN_TEST_LINK_HOLD_MS"));
        signal(SIGPIPE, SIG_IGN);                         // and SO_NOSIGPIPE on every socket

        g_data = arg_after(argc, argv, "--data");
        if (g_data.empty()) {                             // the engine's own folder: ~/Library/Application Support/DeepNile
            const char* home = getenv("HOME");
            string h = home && *home == '/' ? home : "";
            if (h.empty()) { struct passwd* pw = getpwuid(getuid()); if (pw && pw->pw_dir) h = pw->pw_dir; }
            if (h.empty()) { fprintf(stderr, "dn-shell: no data folder (no home folder)\n"); return 1; }
            g_data = h + "/Library/Application Support/DeepNile";
        }
        g_data = absolute(g_data);
        if (!make_dirs(g_data, 0700)) { fprintf(stderr, "dn-shell: the data folder cannot be made\n"); return 1; }
        { char b[PATH_MAX + 1]; if (realpath(g_data.c_str(), b)) g_data = b; }
        if (runner) return update_run();                  // no window, no lock, AppKit never started (93.5)
        string exe = self_dir();
        g_ui = arg_after(argc, argv, "--ui"); if (g_ui.empty()) g_ui = dnmac::default_ui(exe);
        g_ui = absolute(g_ui);
        g_engine = arg_after(argc, argv, "--engine"); if (g_engine.empty()) g_engine = exe + "/dn-engine";
        g_engine = absolute(g_engine);
        string pg = arg_after(argc, argv, "--page"); if (!pg.empty()) g_page = pg;

        // one window a user and data folder: the lock, then the first's socket or the second's request (SH8), before
        // AppKit starts, so a second start never shows a Dock icon (MC-I2)
        g_run = g_data + "/run";
        int one = single_take();
        if (one == 1) return single_second();
        if (one != 0) return 1;
        log_line("START", string("dn-shell ") + VERSION + " (round " + ROUND + ", macos)" + (g_test ? ", test switches on" : ""));
        if (g_link_hold_ms != dnmac::LINK_HOLD_MS) log_line("TEST", "a held link is dropped after " + std::to_string((long long)g_link_hold_ms) + " ms (a test: DN_TEST_LINK_HOLD_MS)");
        string mk = g_data + "/frame.running";
        {   // problems-spec 2: a marker while the frame runs; found at a start, the last run did not end cleanly
            if (access(mk.c_str(), F_OK) == 0) { log_line("NOTE", "the last run of the frame did not end cleanly"); J n = J::obj(); n.set("kind", "frame.unclean"); frame_note(n); }
            int f = open(mk.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
            if (f >= 0) close(f);
        }
        sweep_old_copies();                               // a runner's copies left behind (93.4)
        { char b[PATH_MAX + 1]; if (!realpath(g_ui.c_str(), b)) { log_line("FAILED", "the pages' folder is not there: nothing to show"); unlink(mk.c_str()); single_close(); return 1; } g_ui_real = b; }
        {   // a desktop session (Linux's display): none over ssh, outside the owner's session
            CFDictionaryRef s = CGSessionCopyCurrentDictionary();
            if (!s) { log_line("FAILED", "no window server (not in a desktop session)"); unlink(mk.c_str()); single_close(); return 1; }
            CFRelease(s);
        }
        single_listen();                                  // the sockets at the start, before any thread of ours (77)
        if (g_test) hook_listen();

        [NSApplication sharedApplication];
        // in the background no Dock icon until shown; a test's frame never has one (77)
        [NSApp setActivationPolicy:(g_background || g_test) ? NSApplicationActivationPolicyAccessory : NSApplicationActivationPolicyRegular];
        g_app = [[DNApp alloc] init];
        NSApp.delegate = g_app;
        make_menus(start_lang_ar());
        if (!g_test_scheme.empty()) NSApp.appearance = [NSAppearance appearanceNamed:g_test_scheme == "dark" ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua];
        g_sys_dark = appearance_dark(NSApp.effectiveAppearance);
        log_line("PHASE", string("the system's appearance: ") + (g_sys_dark ? "dark" : "light") + (g_test_scheme.empty() ? " (the system's)" : " (--test-scheme)"));
        g_look = [[DNLook alloc] init];
        [NSApp addObserver:g_look forKeyPath:@"effectiveAppearance" options:0 context:nullptr];
        g_power_obs = [[NSWorkspace sharedWorkspace].notificationCenter addObserverForName:NSWorkspaceWillPowerOffNotification object:nil
            queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification* note) { (void)note; g_power_off = true; }];
        g_signals = [NSMutableArray array];
        on_signal(SIGTERM, "SIGTERM");
        on_signal(SIGINT, "SIGINT");
        on_signal(SIGHUP, "SIGHUP");

        make_window();
        g_sheet_end = [[DNSheetEnd alloc] init];          // a print operation's end (141.3)
        place_start();
        kept_restore();                                   // 141.6 (43): where its owner left it, before it is first shown
        set_ground(g_sys_dark);                           // before anything paints: the ground (W-I4)
        if (!make_view()) { log_line("FAILED", "no web view"); g_closed_why = "the frame ended: no web view"; finish(); return 3; }
        g_win.contentView = g_view;                       // the whole window, under the lights
        set_ground(g_sys_dark);
        regions_attach();
        log_line("PHASE", "the window " + std::to_string(mono_ms() - g_t0) + " ms after the start");
        filter_then_load();                               // the content rules first, then the page (P-I4)
        if (g_background) status_start();                 // 139.1: the icon only where closing the window hides it (SI-I1)
        g_chan = std::thread([] { keep_bundle(); channel_loop(); });   // N kept before any update.apply can be asked (93.3)
        upd_start();                                      // the update's tick, every second (93.4)
        pair_start();                                     // a refused pairing watch asked again (95.5)
        if (g_background)                                 // the start at sign-in: sharing starts (Windows' timer 35)
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 1500 * (int64_t)NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
                if (g_es == ES_DOWN) start_engine("started at sign-in");
            });
        [NSApp run];                                      // never returns: the end is applicationWillTerminate's
    }
    return g_exit;
}
