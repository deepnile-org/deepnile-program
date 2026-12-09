// The macOS frame's rules that need no window (docs/program-spec.md 77): pure C++, no AppKit, so --selftest checks them
// on any computer that builds this file. Included by dn_shell.mm only. Section 75's rules, as the Linux frame has them,
// written once here as functions.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "../../../engine/json.h"
#include "../../../engine/link.h"          // the friend's invite link, its one reader (section 137)

namespace dnmac {

using std::string;

// ---------------------------------------------------------------- text from outside, for one log line

inline string printable(const string& s, size_t n = 200) {
    string o;
    for (unsigned char c : s) { if (o.size() >= n) break; o += (c < 0x20 || c == 0x7f) ? '?' : (char)c; }
    return o;
}

// ---------------------------------------------------------------- the pages' scheme (75's rules; MC-I1)

inline int hex_value(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
// percent-decoding, once; a bad or short escape, or an escaped NUL, is a refusal (as GLib's g_uri_unescape_string)
inline bool pct_decode_once(const string& in, string& out) {
    out.clear();
    for (size_t i = 0; i < in.size(); i++) {
        char c = in[i];
        if (c != '%') { out += c; continue; }
        if (i + 2 >= in.size()) return false;    // fewer than two characters after the %
        int a = hex_value(in[i + 1]), b = hex_value(in[i + 2]);
        if (a < 0 || b < 0) return false;
        char d = (char)(a * 16 + b);
        if (d == 0) return false;
        out += d;
        i += 2;
    }
    return true;
}
enum UiPath { UI_OK = 0, UI_OUTSIDE = 1 };
// the file a request names, relative to ui/: cut at ? or #, decoded once, no empty, "." or ".." part, no backslash, no NUL.
// The real path is checked after (inside_root), when every link is resolved.
inline UiPath ui_rel(const string& url, const string& base, string& rel) {
    rel.clear();
    if (url.compare(0, base.size(), base) != 0) return UI_OUTSIDE;
    string path = url.substr(base.size());
    size_t q = path.find_first_of("?#");
    if (q != string::npos) path.resize(q);
    if (!pct_decode_once(path, rel)) { rel.clear(); return UI_OUTSIDE; }
    if (rel.empty() || rel.find('\\') != string::npos || rel.find('\0') != string::npos) return UI_OUTSIDE;
    size_t s = 0;
    while (true) {
        size_t k = rel.find('/', s);
        string part = rel.substr(s, k == string::npos ? string::npos : k - s);
        if (part.empty() || part == "." || part == "..") return UI_OUTSIDE;
        if (k == string::npos) break;
        s = k + 1;
    }
    return UI_OK;
}
// a real path lies inside the real root (never the root itself)
inline bool inside_root(const string& real, const string& root) {
    return !root.empty() && real.size() > root.size() + 1 && real.compare(0, root.size() + 1, root + "/") == 0;
}
// the type by the file's ending (75's fixed list), else octet-stream
inline const char* type_of(const string& p) {
    static const struct { const char* end; const char* type; } T[] = {
        {".html", "text/html; charset=utf-8"}, {".js", "text/javascript; charset=utf-8"}, {".mjs", "text/javascript; charset=utf-8"},
        {".css", "text/css; charset=utf-8"}, {".json", "application/json"}, {".svg", "image/svg+xml"}, {".png", "image/png"},
        {".jpg", "image/jpeg"}, {".webp", "image/webp"}, {".gif", "image/gif"}, {".ico", "image/x-icon"}, {".woff2", "font/woff2"},
        {".woff", "font/woff"}, {".ttf", "font/ttf"}, {".otf", "font/otf"}, {".txt", "text/plain; charset=utf-8"}, {".wasm", "application/wasm"}};
    for (auto& t : T) { size_t n = strlen(t.end); if (p.size() > n && p.compare(p.size() - n, n, t.end) == 0) return t.type; }
    return "application/octet-stream";
}
// a navigation the policy lets through: the program's own pages, or about:blank
inline bool allowed_nav(const string& uri, const string& base) { return uri.compare(0, base.size(), base) == 0 || uri == "about:blank"; }

// ---------------------------------------------------------------- the frame's word to the page (75's escape)

// strict UTF-8: no overlong form, no surrogate, nothing above U+10FFFF, no stray or missing continuation byte
inline bool utf8_valid(const string& s) {
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x80) { i++; continue; }
        int k = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC2 ? 1 : -1;   // 0x80..0xC1: a stray continuation, or an overlong lead
        if (k < 0 || c > 0xF4 || i + (size_t)k >= n) return false;
        uint32_t cp = c & (0x3F >> k);
        for (int j = 1; j <= k; j++) {
            unsigned char d = (unsigned char)s[i + j];
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((k == 2 && cp < 0x800) || (k == 3 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += (size_t)k + 1;
    }
    return true;
}
// the line as a JavaScript string literal, never as code: backslash, quote, every control character and DEL as \u00XX,
// U+2028 and U+2029 (line ends to JavaScript); the result is a JSON string literal too
inline string js_string(const string& s) {
    string o = "\"";
    for (size_t i = 0; i < s.size(); i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == '\\') o += "\\\\";
        else if (c == '"') o += "\\\"";
        else if (c < 0x20 || c == 0x7f) { char b[16]; snprintf(b, sizeof b, "\\u%04x", c); o += b; }
        else if (c == 0xE2 && i + 2 < s.size() && (unsigned char)s[i + 1] == 0x80 && ((unsigned char)s[i + 2] == 0xA8 || (unsigned char)s[i + 2] == 0xA9)) {
            o += (unsigned char)s[i + 2] == 0xA8 ? "\\u2028" : "\\u2029";
            i += 2;
        } else o += (char)c;
    }
    return o + "\"";
}
inline string to_page_script(const string& json) { return "window.__dnFrame&&window.__dnFrame(" + js_string(json) + ")"; }

// ---------------------------------------------------------------- the bar: regions, the lights, the press's zone

struct Rect { double x, y, w, h; };
// a list of [x, y, w, h]: at most 32, every number finite and within -100000..100000; anything else is a refusal
inline bool rects_of(const dn::J* a, std::vector<Rect>& out) {
    out.clear();
    if (!a || !a->is_arr() || a->a.size() > 32) return false;
    for (auto& r : a->a) {
        if (!r.is_arr() || r.a.size() != 4) return false;
        double v[4];
        for (int i = 0; i < 4; i++) {
            if (!r.a[i].is_num() || !std::isfinite(r.a[i].n) || r.a[i].n < -100000 || r.a[i].n > 100000) return false;
            v[i] = r.a[i].n;
        }
        out.push_back({v[0], v[1], v[2], v[3]});
    }
    return true;
}
inline bool in_rect(const Rect& r, double x, double y) { return x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h; }
inline bool in_any(const std::vector<Rect>& v, double x, double y) { for (auto& r : v) if (in_rect(r, x, y)) return true; return false; }

const double LIGHTS_MARGIN = 4;              // around the three lights: the system's
const double EDGE_KEEP = 5;                  // from the window's top, left and right edges: the system's resize
enum Zone { Z_PAGE = 0, Z_DRAG = 1, Z_LIGHTS = 2, Z_EDGE = 3 };
// a left press's zone, in the page's CSS pixels (top-left origin) of a view w by h
inline Zone press_zone(double x, double y, double w, double h, bool have_lights, const Rect& lights,
                       const std::vector<Rect>& drag, const std::vector<Rect>& nodrag, bool fullscreen) {
    if (fullscreen) return Z_PAGE;
    if (have_lights) {
        Rect m{lights.x - LIGHTS_MARGIN, lights.y - LIGHTS_MARGIN, lights.w + 2 * LIGHTS_MARGIN, lights.h + 2 * LIGHTS_MARGIN};
        if (in_rect(m, x, y)) return Z_LIGHTS;
    }
    if (x < EDGE_KEEP || x >= w - EDGE_KEEP || y < EDGE_KEEP || y >= h - EDGE_KEEP) return Z_EDGE;
    return in_any(drag, x, y) && !in_any(nodrag, x, y) ? Z_DRAG : Z_PAGE;
}
// a rectangle in a view's points to the page's CSS pixels (top-left origin): a view that is not flipped counts from its bottom
inline Rect css_rect(double view_h, bool flipped, double x, double y, double w, double h) {
    return Rect{x, flipped ? y : view_h - (y + h), w, h};
}
// {"shell":"platform","os":"macos","lights":[x,y,w,h]} or "lights":null (full screen, or no lights)
inline string platform_msg(bool have, const Rect& r) {
    dn::J m = dn::J::obj();
    m.set("shell", "platform");
    m.set("os", "macos");
    if (have) {
        dn::J a = dn::J::arr();
        a.push(std::round(r.x)); a.push(std::round(r.y)); a.push(std::round(r.w)); a.push(std::round(r.h));
        m.set("lights", a);
    } else m.set("lights", dn::J());
    return dn::dump(m);
}

// the double click's setting (System Settings, Desktop & Dock): AppleActionOnDoubleClick, else the older
// AppleMiniaturizeOnDoubleClick (legacy: -1 not set, 0 false, 1 true)
enum Dbl { DCLICK_ZOOM = 0, DCLICK_MIN = 1, DCLICK_NONE = 2 };   // not DBL_*: <float.h>'s DBL_MIN is a macro (P82, the Mac's first build)
inline Dbl dbl_action(const char* value, int legacy) {
    if (value) {
        if (!strcmp(value, "Minimize")) return DCLICK_MIN;
        if (!strcmp(value, "None")) return DCLICK_NONE;
        return DCLICK_ZOOM;                         // "Maximize", "Fill" (macOS 15's tile: no public call) and anything new
    }
    return legacy == 1 ? DCLICK_MIN : DCLICK_ZOOM;
}

// ---------------------------------------------------------------- one window: a second start's line (75's)

// "show", or "show TOKEN" (printable ASCII, 1..256 bytes; accepted, unused on macOS)
inline bool parse_show(const string& line, string& tok) {
    tok.clear();
    if (line == "show") return true;
    if (line.compare(0, 5, "show ") != 0) return false;
    tok = line.substr(5);
    if (tok.empty() || tok.size() > 256) { tok.clear(); return false; }
    for (char ch : tok) if (ch < 0x21 || ch > 0x7e) { tok.clear(); return false; }
    return true;
}
// sun_path is 104 bytes on macOS: the path and its NUL must fit
const size_t SUN_PATH_MAC = 104;
inline bool sun_fits(const string& path) { return path.size() < SUN_PATH_MAC; }

// ---------------------------------------------------------------- the folders

// the pages' folder by default: Contents/Resources/ui when the program is a bundle's, else ui/ beside it
inline string default_ui(const string& exe_dir) {
    const string tail = "/Contents/MacOS";
    if (exe_dir.size() > tail.size() && exe_dir.compare(exe_dir.size() - tail.size(), tail.size(), tail) == 0)
        return exe_dir.substr(0, exe_dir.size() - tail.size()) + "/Contents/Resources/ui";
    return exe_dir + "/ui";
}
inline string parent_dir(const string& p) {
    size_t k = p.rfind('/');
    if (k == string::npos) return ".";
    if (k == 0) return "/";
    return p.substr(0, k);
}

// ---------------------------------------------------------------- the page's requests (27's from_page, SH1)

enum { ST_DOWN = 0, ST_UP = 1, ST_UPDATE = 2 };
// the frame's own ids (95.5): 999999990 and above are the frame's (its pairing watch 999999994, its update and report
// requests 999999995 to 999999999); a page's request with one is refused here and never reaches the engine, so no
// answer of the page's can be taken as the frame's
const double OWN_IDS = 999999990.0;
// a request of the page: forwarded to the engine (true, out = the line), or refused (false, code and key)
inline bool page_request(const dn::J& m, int state, string& out, string& code, string& key) {
    out.clear(); code.clear(); key.clear();
    dn::J id = m.get("id") ? *m.get("id") : dn::J();
    string op = m.str("op");
    if (!id.is_num() || id.n < 1 || id.n >= OWN_IDS || op.empty() || op == "hello") { code = "bad_request"; key = "err.bad_request"; return false; }
    if (state != ST_UP) { code = "not_ready"; key = state == ST_UPDATE ? "err.f05" : "err.f01"; return false; }
    dn::J q = dn::J::obj();
    q.set("v", 1); q.set("id", id); q.set("op", op);
    if (const dn::J* a = m.get("a")) q.set("a", *a);
    out = dn::dump(q);
    return true;
}
inline string refusal(const dn::J& id, const string& code, const string& key) {
    dn::J m = dn::J::obj(); m.set("v", 1); m.set("re", id); m.set("ok", false);
    dn::J e = dn::J::obj(); e.set("code", code); e.set("key", key); e.set("d", dn::J::obj()); m.set("err", e);
    return dn::dump(m);
}
// a page message of M3b or M4: its round, its words for the log, and the answer the page waits for (none: empty);
// nullptr when the message is not one of them
inline const char* later_of(const string& what, string& words, string& reply) {
    words.clear(); reply.clear();
    dn::J r = dn::J::obj();
    const char* rnd = nullptr;
    if (what == "copy_secret") { rnd = "M3b"; words = "the recovery words' copy (section 31)"; r.set("shell", "copied"); r.set("ok", false); }
    else if (what == "clear_secret") { rnd = "M3b"; words = "the recovery words' wipe (section 31)"; }
    else if (what.compare(0, 6, "sheet_") == 0) {
        rnd = "M3b"; words = "the recovery sheet (section 32)";
        r.set("shell", "sheet"); r.set("do", what == "sheet_print" ? "print" : what == "sheet_show" ? "show" : "pdf"); r.set("ok", false);
    }
    else if (what == "save_as") { rnd = "M3b"; words = "save as (section 38)"; r.set("shell", "save_as"); r.set("cancelled", false); }
    else if (what == "open" || what == "copy_address") { rnd = "M3b"; words = "Help's links (section 44)"; }
    else if (what == "remove_info") { rnd = "M4"; words = "the removal (section 36)"; r.set("shell", "remove_info"); r.set("installed", false); }
    else if (what.compare(0, 6, "setup_") == 0 || what.compare(0, 7, "remove_") == 0) { rnd = "M4"; words = "the installer and the removal (section 36)"; }
    if (rnd && !r.o.empty()) reply = dn::dump(r);
    return rnd;
}
// ---------------------------------------------------------------- the updates (93; round P85)

// a version "a.b.c": three parts of digits only, nothing else (a part of a store's folder name, and compared as numbers)
inline bool version_ok(const string& v) {
    int parts = 1; size_t run = 0;
    if (v.empty() || v.size() > 32) return false;
    for (char c : v) {
        if (c == '.') { if (!run) return false; parts++; run = 0; }
        else if (c >= '0' && c <= '9') run++;
        else return false;
    }
    return parts == 3 && run > 0;
}
inline int vcmp(const string& a, const string& b) {   // -1, 0 or 1, the parts as numbers
    int x[3] = {0, 0, 0}, y[3] = {0, 0, 0};
    sscanf(a.c_str(), "%d.%d.%d", &x[0], &x[1], &x[2]);
    sscanf(b.c_str(), "%d.%d.%d", &y[0], &y[1], &y[2]);
    for (int i = 0; i < 3; i++) if (x[i] != y[i]) return x[i] < y[i] ? -1 : 1;
    return 0;
}
// the bundle a program's folder belongs to: ".../X.app" for ".../X.app/Contents/MacOS", else ""
inline string bundle_of(const string& exe_dir) {
    const string tail = "/Contents/MacOS";
    if (exe_dir.size() <= tail.size() || exe_dir.compare(exe_dir.size() - tail.size(), tail.size(), tail) != 0) return "";
    string b = exe_dir.substr(0, exe_dir.size() - tail.size());
    return b.size() > 5 && b.compare(b.size() - 4, 4, ".app") == 0 ? b : "";
}
// 93.2: the installed place, by the bundle's real path and the home's: /Applications/DeepNile.app or
// <home>/Applications/DeepNile.app, never a disk image's (/Volumes), a translocated one or any other folder
inline bool installed_place(const string& real_app, const string& real_home) {
    if (real_app == "/Applications/DeepNile.app") return true;
    return real_home.size() > 1 && real_home[0] == '/' && real_home.back() != '/' && real_app == real_home + "/Applications/DeepNile.app";
}
// the log's word for a bundle that is not in the installed place (no path: it may hold the owner's name)
// 124: Settings' word for whether this copy updates itself: "self" when 93.2's three facts hold, "owner" when the bundle is
// ours in an installed place but this user may not replace it (an administrator's copy), "place" for every other case
inline const char* update_word(bool in_place, bool our_id, bool writable) {
    if (in_place && our_id) return writable ? "self" : "owner";
    return "place";
}
inline const char* place_word(const string& real_app) {
    if (real_app.compare(0, 9, "/Volumes/") == 0) return "it runs from a disk image";
    if (real_app.find("/AppTranslocation/") != string::npos) return "macOS runs it from a random place (App Translocation)";
    return "it is in another folder";
}
// 93.5 step 3: the SHA-256 a store's file carries in its name ("<64 lowercase hex><ext>"), or "" when it is no such name
inline string store_sha(const string& base, const char* ext) {
    size_t e = strlen(ext);
    if (base.size() != 64 + e || base.compare(64, e, ext) != 0) return "";
    for (size_t i = 0; i < 64; i++) if (!((base[i] >= '0' && base[i] <= '9') || (base[i] >= 'a' && base[i] <= 'f'))) return "";
    return base.substr(0, 64);
}
// 93.3: a kept bundle's name in the store, "DeepNile-<version>.app", and a half-made one's, "DeepNile-<version>.app.tmp-<pid>"
inline bool kept_name(const string& n) {
    return n.size() > 13 && n.compare(0, 9, "DeepNile-") == 0 && n.compare(n.size() - 4, 4, ".app") == 0 && version_ok(n.substr(9, n.size() - 13));
}
inline bool kept_tmp_name(const string& n) {
    size_t k = n.find(".app.tmp-");
    return k != string::npos && k + 9 < n.size() && kept_name(n.substr(0, k + 4));
}
// the update states during which installed.json names N on purpose and N's file may yet be needed (42.4b)
inline bool trial_state(const string& s) { return s == "APPLYING" || s == "TRYING" || s == "ROLLING_BACK"; }
// 93.5 step 1: only ever a runner's own folder: its last part "DeepNile-update-" and more
inline bool runner_folder(const string& dir) {
    size_t s = dir.rfind('/');
    return s != string::npos && dir.size() > s + 17 && dir.compare(s + 1, 16, "DeepNile-update-") == 0;
}
// 93.5 step 3 and 93.6: the names a runner makes beside DeepNile.app, which the next runner removes after a cut
inline bool beside_name(const string& n) {
    return n.size() > 18 && (n.compare(0, 14, ".DeepNile-new-") == 0 || n.compare(0, 14, ".DeepNile-old-") == 0) && n.compare(n.size() - 4, 4, ".app") == 0;
}
// 93.4: calm on the Mac: the window not in front, and no input for the calm time (0: at once)
inline bool calm_now(bool away, double idle_s, int calm_s) { return away && (calm_s <= 0 || idle_s >= (double)calm_s); }
// 91.7 on the Mac: after a refusal, nothing is asked before the calm time and at least 60 s (5 s in a test)
inline int64_t retry_ms(int calm_s, bool test) { return std::max<int64_t>((int64_t)calm_s * 1000, test ? 5000 : 60000); }
// 93.5 step 3: room for the new bundle beside the old one: twice its size and 50 MB more
inline bool room_ok(uint64_t free_b, uint64_t bundle_b) { return free_b / 2 >= bundle_b + (25ull << 20); }
// --engine-args' words: split at white space (a test's switch; its words hold no space)
inline std::vector<string> split_words(const string& s) {
    std::vector<string> out; string w;
    for (char c : s) { if (c == ' ' || c == '\t' || c == '\n') { if (!w.empty()) out.push_back(w); w.clear(); } else w += c; }
    if (!w.empty()) out.push_back(w);
    return out;
}
// what a test passes on to the next program (93.4): --test, its engine's words, its calm time when not the 5 minutes
inline void test_tail(std::vector<string>& a, bool test, const string& engine_args, int calm_s) {
    if (!test) return;
    a.push_back("--test");
    if (!engine_args.empty()) { a.push_back("--engine-args"); a.push_back(engine_args); }
    if (calm_s != 300) { a.push_back("--update-calm-s"); a.push_back(std::to_string(calm_s)); }
}
// the runner's command line (93.4)
inline std::vector<string> runner_args(const string& exe, const string& file, const string& to, const string& app, const string& data,
                                       bool rollback, bool show, bool test, const string& engine_args, int calm_s) {
    std::vector<string> a = {exe, "--update-run", "--update-file", file, "--update-to", to, "--update-app", app, "--data", data};
    if (rollback) a.push_back("--update-rollback");
    if (show) a.push_back("--update-show");
    test_tail(a, test, engine_args, calm_s);
    return a;
}

// the first run's size (section 29): 480..4000 by 360..3000 as Windows' bounds, never below the window's least 760 by 540
inline void size_clamp(double w, double h, double& ow, double& oh) {
    ow = std::max(760.0, std::max(480.0, std::min(4000.0, w)));
    oh = std::max(540.0, std::max(360.0, std::min(3000.0, h)));
}

// ---------------------------------------------------------------- the engine's channel: the frame's hello (27)

// the hello the frame alone says, ended by its newline; the caller wipes it after its one use
inline string hello_line(const string& token, const char* version) {
    string hl;
    hl.reserve(token.size() * 6 + 256);
    hl = "{\"v\":1,\"id\":0,\"op\":\"hello\",\"a\":{\"token\":";
    dn::dump_str(hl, token);
    hl += ",\"client\":\"shell\",\"client_version\":\"";
    hl += version;
    hl += "\",\"majors\":[1]}}\n";
    return hl;
}

// ---------------------------------------------------------------- the window at a computer's question (95.5; P84b)

// the frame's own device.pair.get (beside 999999995 to 999999999, the frame's other own ids): it subscribes the frame
// to the device.pair events (92.1); asked after each hello answered, so again on every new channel
const double PAIR_GET = 999999994.0;
inline string pair_get_line() { return "{\"v\":1,\"id\":999999994,\"op\":\"device.pair.get\"}"; }
enum PairTake { PT_PAGE = 0, PT_TAKEN = 1, PT_REFUSED = 2, PT_OPEN = 3 };
const int64_t PAIR_RETRY_MS = 30000;          // a refused get is asked again every 30 s until it is answered (95.5)
// One a frame. An engine line: the page's (PT_PAGE), or the frame's own (its get's answer, an event of its watch), taken
// and never the page's: refused (PT_REFUSED: nothing opens), or read (PT_TAKEN), or read and the window to be shown
// (PT_OPEN): {"side":"home","state":"confirm"} first seen while the window is away (closed to the background, hidden, or
// minimized). At most once a pairing: a confirm is marked when first seen, the window shown or not; any other state
// clears the mark. No other state and never the side "new" opens it (PU-I3).
// A refused get (added 3 Dec 11:50: before the terms are agreed the engine refuses it `not_ready`) is asked again every
// 30 s until it is answered (tick), and at once when the page's own legal.agree is answered ok (page_asked, agreed).
// Each refusal's code is logged once until the get is answered; the answer after a refusal is logged once too. `say`
// is the line take() leaves for the frame's log: never a name, a system or a code of a pairing (PU-I2).
struct PairWatch {
    bool seen = false;                        // the confirm now running was seen
    int64_t due = 0;                          // the refused get is asked again at this moment (monotonic ms); 0: none
    string said;                              // the refusal's code logged since the get was last answered
    string say;                               // the line for the frame's log, left by take(); empty: none
    std::vector<double> agree;                // the page's legal.agree requests sent and not yet answered (8 at most)
    PairTake take(const dn::J& m, bool away, int64_t now = 0) {
        say.clear();
        const dn::J* re = m.get("re");
        const dn::J* sub = m.get("sub");
        const dn::J* d = nullptr;
        if (re && re->is_num() && re->n == PAIR_GET) {
            if (!m.flag("ok")) {
                due = now + PAIR_RETRY_MS;
                const dn::J* er = m.get("err");
                string code = er && er->is_obj() ? printable(er->str("code"), 60) : string();
                if (code.empty()) code = "?";
                if (code != said) {
                    said = code;
                    say = "the frame's watch of a pairing was refused (" + code + "); asked again every 30 s, and at once when the terms are agreed";
                }
                return PT_REFUSED;
            }
            due = 0;
            if (!said.empty()) { said.clear(); say = "the frame's watch of a pairing set, after a refusal"; }
            d = m.get("r");
        } else if (sub && sub->is_num() && sub->n == PAIR_GET) {
            if (m.str("ev") != "device.pair") return PT_TAKEN;
            d = m.get("d");
        } else return PT_PAGE;
        bool confirm = d && d->is_obj() && d->str("side") == "home" && d->str("state") == "confirm";
        if (!confirm) { seen = false; return PT_TAKEN; }
        if (seen) return PT_TAKEN;
        seen = true;
        return away ? PT_OPEN : PT_TAKEN;
    }
    // a request of the page as the frame sends it to the engine: its legal.agree is followed to its answer
    void page_asked(const dn::J& id, const string& op) {
        if (op != "legal.agree" || !id.is_num()) return;
        if (agree.size() >= 8) agree.erase(agree.begin());
        agree.push_back(id.n);
    }
    // an engine line (the page's, passed on as it is): true when it answers one of the page's legal.agree, ok, while the
    // frame's get stands refused; the get is then asked at once
    bool agreed(const dn::J& m) {
        const dn::J* re = m.get("re");
        if (agree.empty() || !re || !re->is_num()) return false;
        auto it = std::find(agree.begin(), agree.end(), re->n);
        if (it == agree.end()) return false;
        agree.erase(it);
        if (!m.flag("ok") || !due) return false;
        due = 0;
        return true;
    }
    // every second, while the channel is up: true when the refused get's 30 s are over; it is then asked again
    bool tick(int64_t now) {
        if (!due || now < due) return false;
        due = 0;
        return true;
    }
};

// ---------------------------------------------------------------- the icon in the menu bar and its flyout (139; round P141)

// 139.6: one channel for two pages (39; F-I2). A request of the flyout's page goes to the engine with its id moved by
// FLY_ID, and its unwatch names its own watch the same way (LX-I9); refused as the main page's are, the frame's own ids
// too (95.5). Not up: F01 always (the tray page has one "isn't running" box)
const double FLY_ID = 1000000000.0;
inline bool fly_request(const dn::J& m, int state, string& out, string& code, string& key) {
    out.clear(); code.clear(); key.clear();
    dn::J id = m.get("id") ? *m.get("id") : dn::J();
    string op = m.str("op");
    if (!id.is_num() || id.n < 1 || id.n >= OWN_IDS || op.empty() || op == "hello") { code = "bad_request"; key = "err.bad_request"; return false; }
    if (state != ST_UP) { code = "not_ready"; key = "err.f01"; return false; }
    dn::J q = dn::J::obj();
    q.set("v", 1); q.set("id", id.n + FLY_ID); q.set("op", op);
    if (const dn::J* a = m.get("a")) {
        dn::J args = *a;
        if (op == "unwatch" && args.is_obj()) {
            const dn::J* sub = args.get("sub");
            if (sub && sub->is_num() && sub->n >= 1 && sub->n < FLY_ID) { double moved = sub->n + FLY_ID; args.set("sub", moved); }
        }
        q.set("a", args);
    }
    out = dn::dump(q);
    return true;
}
// an engine line: true when its re or its sub is the flyout's; out is the line with that id moved back (F-I2)
inline bool fly_line(const dn::J& m, string& out) {
    out.clear();
    if (!m.is_obj()) return false;
    for (const char* k : {"re", "sub"}) {
        const dn::J* v = m.get(k);
        if (v && v->is_num() && v->n >= FLY_ID) { double back = v->n - FLY_ID; dn::J c = m; c.set(k, back); out = dn::dump(c); return true; }
    }
    return false;
}
// the page's height for the flyout, held between 160 and 800 points (39); not a number: 320
inline double fly_height(double h) { return h == h ? std::max(160.0, std::min(800.0, h)) : 320.0; }

// 139.3: the primary press on the item. Shown: it closes. Closed within 300 ms because the focus left it: nothing (that
// press is the one that took the focus). Else it opens
enum FlyPress { FP_OPEN = 0, FP_CLOSE = 1, FP_NONE = 2 };
inline FlyPress fly_press(bool shown, int64_t now, int64_t focus_closed) {
    if (shown) return FP_CLOSE;
    return now - focus_closed < 300 ? FP_NONE : FP_OPEN;
}

// 139.7: where the flyout opens, in AppKit's screen points (the origin at the main screen's lower left, y upward).
// Scr: a screen's frame, its visible frame, and its menu bar's height. The anchor is the item's own rectangle, else the
// press's point in a screen's menu bar, else the main screen's corner under its bar. The top 6 points under the bar; the
// end edge on the anchor's end edge; the whole of it inside the screen's visible frame, 10 points to spare (SI-I7)
struct Scr { Rect frame, visible; double bar; };
enum { FLY_BY_ICON = 0, FLY_BY_POINT = 1, FLY_BY_CORNER = 2 };
struct FlyAt { double x, y; int screen, by; };
const double FLY_W = 340.0, FLY_GAP = 6.0, FLY_EDGE = 10.0;
inline int screen_of(const std::vector<Scr>& ss, double x, double y) {   // the top edge counts: the pointer's highest row
    for (size_t i = 0; i < ss.size(); i++) {
        const Rect& f = ss[i].frame;
        if (x >= f.x && x < f.x + f.w && y >= f.y && y <= f.y + f.h) return (int)i;
    }
    return -1;
}
inline FlyAt fly_place(const std::vector<Scr>& ss, bool icon_known, const Rect& icon, bool point_known, double px, double py,
                       double w, double h, bool rtl) {
    FlyAt at{0, 0, -1, FLY_BY_CORNER};
    if (ss.empty()) return at;
    int si = icon_known && icon.w > 0 && icon.h > 0 ? screen_of(ss, icon.x + icon.w / 2, icon.y + icon.h / 2) : -1;
    int sp = point_known ? screen_of(ss, px, py) : -1;
    bool in_bar = sp >= 0 && py >= ss[(size_t)sp].frame.y + ss[(size_t)sp].frame.h - ss[(size_t)sp].bar - 1;
    Rect a{0, 0, 0, 0};
    if (si >= 0 && (sp < 0 || sp == si || !in_bar)) { at.screen = si; at.by = FLY_BY_ICON; a = icon; }
    else if (sp >= 0 && in_bar) {
        const Rect& f = ss[(size_t)sp].frame;
        double iw = icon.w > 0 && icon.w <= 64 ? icon.w : 24, bar = ss[(size_t)sp].bar;
        at.screen = sp; at.by = FLY_BY_POINT;
        a = Rect{px - iw / 2, f.y + f.h - bar, iw, bar};
    }
    else at.screen = 0;
    const Scr& s = ss[(size_t)at.screen];
    double bar_bottom = s.frame.y + s.frame.h - s.bar;
    double left = s.visible.x + FLY_EDGE, right = s.visible.x + s.visible.w - FLY_EDGE;
    double x, top;
    if (at.by == FLY_BY_CORNER) { x = rtl ? left : right - w; top = bar_bottom - FLY_GAP; }
    else { x = rtl ? a.x : a.x + a.w - w; top = std::min(a.y, bar_bottom) - FLY_GAP; }
    x = std::max(left, std::min(x, right - w));
    double y = std::max(top - h, s.visible.y + FLY_EDGE);
    at.x = std::floor(x + 0.5); at.y = std::floor(y + 0.5);
    return at;
}

// 139.5: the frame's own watch of the share state (122.1's rule, as a pure one). Its ids are the frame's (95.5's range):
// SHARE_W its share.watch, SHARE_DO its pause and its resume; their lines reach no page (PM-I3). The state is
// share.now's reason: "OWNER" is the owner's pause, first of the reasons while it holds (7.4)
const double SHARE_W = 999999993.0, SHARE_DO = 999999992.0;
inline string share_watch_line() { return "{\"v\":1,\"id\":999999993,\"op\":\"share.watch\"}"; }
enum { SH_UNKNOWN = 0, SH_SHARING = 1, SH_PAUSED = 2 };
struct ShareWatch {
    int state = SH_UNKNOWN;
    int64_t due = 0;                          // the refused watch is asked again at this moment (monotonic ms); 0: none
    string said;                              // the refusal's code logged since the watch was last answered
    std::vector<string> say;                  // the lines for the frame's log (kind SHARE), left by take() and down()
    void set(int st) {
        if (st == state) return;
        state = st;
        say.push_back(st == SH_SHARING ? "the menu says: pause for an hour" : st == SH_PAUSED ? "the menu says: share again"
                                       : "the menu says nothing of sharing (the state is not known)");
    }
    static string code_of(const dn::J& m) {
        const dn::J* er = m.get("err");
        string code = er && er->is_obj() ? printable(er->str("code"), 60) : string();
        return code.empty() ? string("?") : code;
    }
    // an engine line: true when it is the frame's own (the watch's answer, its event, the pause's answer)
    bool take(const dn::J& m, bool up, int64_t now) {
        say.clear();
        const dn::J* re = m.get("re");
        const dn::J* sub = m.get("sub");
        if (re && re->is_num() && re->n == SHARE_W) {
            if (!m.flag("ok")) {
                due = now + PAIR_RETRY_MS;
                set(SH_UNKNOWN);
                string code = code_of(m);
                if (code != said) {
                    said = code;
                    say.push_back("the frame's watch of the share state was refused (" + code + "); asked again every 30 s, and at once when the terms are agreed");
                }
                return true;
            }
            due = 0;
            if (!said.empty()) { said.clear(); say.push_back("the frame's watch of the share state set, after a refusal"); }
            return true;
        }
        if (sub && sub->is_num() && sub->n == SHARE_W) {
            if (m.str("ev") != "share.now" || !up) return true;
            const dn::J* d = m.get("d");
            if (!d || !d->is_obj()) return true;
            set(d->str("reason") == "OWNER" ? SH_PAUSED : SH_SHARING);
            return true;
        }
        if (re && re->is_num() && re->n == SHARE_DO) {
            if (!m.flag("ok")) say.push_back("the menu's request was refused (" + code_of(m) + ")");
            return true;
        }
        return false;
    }
    void down() { say.clear(); due = 0; set(SH_UNKNOWN); }   // the channel ended: not known, and the next hello asks again
    bool tick(int64_t now) { if (!due || now < due) return false; due = 0; return true; }
    bool agreed() { if (!due) return false; due = 0; return true; }   // the terms agreed while the watch stood refused
};
// 139.4: the short menu (106's and 122's numbers): 1 Open DeepNile, 2 Sharing…, 3 the separator, 4 Quit DeepNile,
// 5 Pause sharing for an hour (while sharing), 6 Share again (while paused). No pause line while the state is not known
inline std::vector<int> status_menu(int share) {
    if (share == SH_SHARING) return {1, 2, 5, 3, 4};
    if (share == SH_PAUSED) return {1, 2, 6, 3, 4};
    return {1, 2, 3, 4};
}
inline const char* status_word(int id, bool ar) {   // the flyout's own words (ty.open, ty.again, ty.quit) and 122's
    if (id == 1) return ar ? "افتح DeepNile" : "Open DeepNile";
    if (id == 2) return ar ? "المشاركة…" : "Sharing…";
    if (id == 4) return ar ? "اخرج من DeepNile" : "Quit DeepNile";
    if (id == 5) return ar ? "أوقف المشاركة لمدة ساعة" : "Pause sharing for an hour";
    if (id == 6) return ar ? "شارك من جديد" : "Share again";
    return nullptr;
}
// the menu's 5 or 6 clicked: the request to write, or nothing when the click no longer matches the state (PM-I2)
inline string status_click(int id, int share, bool up) {
    if (!up) return "";
    if (id == 5 && share == SH_SHARING) return "{\"v\":1,\"id\":999999992,\"op\":\"share.pause\",\"a\":{\"for_s\":3600}}";
    if (id == 6 && share == SH_PAUSED) return "{\"v\":1,\"id\":999999992,\"op\":\"share.resume\",\"a\":{}}";
    return "";
}
// 139.2: the item's look: 1 the paused one, exactly while the owner has paused sharing; 0 the plain mark (SI-I3)
inline int status_look(int share) { return share == SH_PAUSED ? 1 : 0; }

// ---------------------------------------------------------------- the content rules (75's four; P-I4's second layer)

static const char* const CONTENT_RULES =
    "[{\"trigger\":{\"url-filter\":\"^https?:\"},\"action\":{\"type\":\"block\"}},"
    "{\"trigger\":{\"url-filter\":\"^wss?:\"},\"action\":{\"type\":\"block\"}},"
    "{\"trigger\":{\"url-filter\":\"^ftp:\"},\"action\":{\"type\":\"block\"}},"
    "{\"trigger\":{\"url-filter\":\"^file:\"},\"action\":{\"type\":\"block\"}}]";

// the frame's own script at each document's start: WebRTC out of the page (no public switch in WKWebView; P-I4)
static const char* const NO_WEBRTC =
    "(function(){var k=[\"RTCPeerConnection\",\"webkitRTCPeerConnection\",\"RTCDataChannel\",\"RTCSessionDescription\","
    "\"RTCIceCandidate\"];for(var i=0;i<k.length;i++){try{Object.defineProperty(window,k[i],{value:undefined,"
    "writable:false,configurable:false});}catch(e){}}})();";

// ---------------------------------------------------------------- the cases (--selftest)

inline bool same(const char* a, const char* b) { return a && b && !strcmp(a, b); }
struct Cases {
    int run = 0, bad = 0;
    string report;
    void is(bool ok, const string& what) { run++; if (!ok) { bad++; report += "FAILED " + what + "\n"; } }
};
inline int selftest(string& report) {
    Cases c;
    const string B = "deepnile://app/";
    string rel, s;
    // the path rules
    c.is(ui_rel(B + "main/index.html", B, rel) == UI_OK && rel == "main/index.html", "a page inside ui/");
    c.is(ui_rel(B + "main/index.html?x=1#top", B, rel) == UI_OK && rel == "main/index.html", "the query and the fragment cut");
    c.is(ui_rel(B + "kit/fonts/a%20b.woff2", B, rel) == UI_OK && rel == "kit/fonts/a b.woff2", "a space, percent-encoded");
    c.is(ui_rel(B + "a%2fb.js", B, rel) == UI_OK && rel == "a/b.js", "an encoded slash: one decoding, then its parts");
    c.is(ui_rel(B + "../x", B, rel) == UI_OUTSIDE, "a .. part");
    c.is(ui_rel(B + "main/../../x", B, rel) == UI_OUTSIDE, "a .. part inside");
    c.is(ui_rel(B + "%2e%2e/x", B, rel) == UI_OUTSIDE, "an encoded .. part");
    c.is(ui_rel(B + "%2E%2E%2Fx", B, rel) == UI_OUTSIDE, "an encoded ../ in capitals");
    c.is(ui_rel(B + "%252e%252e/x", B, rel) == UI_OK && rel == "%2e%2e/x", "decoded once only: %252e stays %2e");
    c.is(ui_rel(B + "./a", B, rel) == UI_OUTSIDE, "a . part");
    c.is(ui_rel(B + "a//b", B, rel) == UI_OUTSIDE, "an empty part");
    c.is(ui_rel(B + "a/", B, rel) == UI_OUTSIDE, "an empty last part (a folder)");
    c.is(ui_rel(B, B, rel) == UI_OUTSIDE, "nothing named");
    c.is(ui_rel(B + "a%5cb", B, rel) == UI_OUTSIDE, "an encoded backslash");
    c.is(ui_rel(B + "a\\b", B, rel) == UI_OUTSIDE, "a backslash");
    c.is(ui_rel(B + "a%00b", B, rel) == UI_OUTSIDE, "an encoded NUL");
    c.is(ui_rel(B + "a%zzb", B, rel) == UI_OUTSIDE, "a bad escape");
    c.is(ui_rel(B + "a%4", B, rel) == UI_OUTSIDE, "a short escape");
    c.is(ui_rel(B + "a%", B, rel) == UI_OUTSIDE, "a lone %");
    c.is(ui_rel("deepnile://evil/main/index.html", B, rel) == UI_OUTSIDE, "another host");
    c.is(ui_rel("deepnile://app", B, rel) == UI_OUTSIDE, "the origin with no path");
    c.is(ui_rel("https://app/main/index.html", B, rel) == UI_OUTSIDE, "another scheme");
    c.is(inside_root("/A/ui/main/a.js", "/A/ui"), "a real path inside the root");
    c.is(!inside_root("/A/ui", "/A/ui"), "the root itself is no file of it");
    c.is(!inside_root("/A/ui2/a.js", "/A/ui"), "a folder beside the root that starts the same");
    c.is(!inside_root("/A/a.js", "/A/ui"), "a path above the root");
    c.is(allowed_nav(B + "firstrun/index.html", B) && allowed_nav("about:blank", B), "the navigations let through");
    c.is(!allowed_nav("https://example.org/", B) && !allowed_nav("data:text/html,x", B) && !allowed_nav("blob:deepnile://app/1", B)
         && !allowed_nav("file:///etc/passwd", B), "the navigations refused (data: and blob: too)");
    // the types
    c.is(!strcmp(type_of("a/index.html"), "text/html; charset=utf-8") && !strcmp(type_of("k.js"), "text/javascript; charset=utf-8")
         && !strcmp(type_of("k.mjs"), "text/javascript; charset=utf-8") && !strcmp(type_of("k.css"), "text/css; charset=utf-8"), "the text types");
    c.is(!strcmp(type_of("f.woff2"), "font/woff2") && !strcmp(type_of("f.woff"), "font/woff") && !strcmp(type_of("i.svg"), "image/svg+xml")
         && !strcmp(type_of("w.wasm"), "application/wasm") && !strcmp(type_of("d.json"), "application/json"), "the other types");
    c.is(!strcmp(type_of("a.HTML"), "application/octet-stream") && !strcmp(type_of("noext"), "application/octet-stream")
         && !strcmp(type_of(".js"), "application/octet-stream"), "an unknown ending: octet-stream");
    // the escape: a JSON line from the engine, given to the page as a string literal
    {
        string tricky = "{\"t\":\"a\\\"b\\\\c\"}";
        tricky += '\n'; tricky += '\x01'; tricky += '\x7f'; tricky += "\xE2\x80\xA8"; tricky += "\xE2\x80\xA9"; tricky += "\xC3\xA9 \xD8\xB9";
        tricky += "</script>";
        string lit = js_string(tricky);
        dn::J back;
        c.is(dn::parse(lit, back) && back.is_str() && back.s == tricky, "the string literal reads back as JSON to the same text");
        c.is(lit.find('\n') == string::npos && lit.find('\x01') == string::npos && lit.find('\x7f') == string::npos
             && lit.find("\xE2\x80\xA8") == string::npos && lit.find("\xE2\x80\xA9") == string::npos, "no raw control character or line end");
        c.is(lit.find("\\u2028") != string::npos && lit.find("\\u2029") != string::npos && lit.find("\\u007f") != string::npos, "U+2028, U+2029 and DEL escaped");
        c.is(to_page_script("{}") == "window.__dnFrame&&window.__dnFrame(\"{}\")", "the call to the page");
        bool lone = false;   // every quote inside is escaped (an odd run of backslashes before it): the literal never ends early
        for (size_t k = 1; k + 1 < lit.size(); k++) {
            if (lit[k] != '"') continue;
            size_t b = 0;
            for (size_t j = k; j > 0 && lit[j - 1] == '\\'; j--) b++;
            if (b % 2 == 0) lone = true;
        }
        c.is(!lone, "no unescaped quote inside the literal");
    }
    // UTF-8
    c.is(utf8_valid("plain") && utf8_valid("\xC3\xA9") && utf8_valid("\xE2\x80\xA8") && utf8_valid("\xF0\x9F\x98\x80") && utf8_valid(""), "valid UTF-8");
    c.is(!utf8_valid("\xC0\xAF") && !utf8_valid("\xE0\x80\xAF") && !utf8_valid("\xF0\x80\x80\xAF"), "overlong forms refused");
    c.is(!utf8_valid("\xED\xA0\x80") && !utf8_valid("\xF4\x90\x80\x80") && !utf8_valid("\xF5\x80\x80\x80"), "surrogates and beyond U+10FFFF refused");
    c.is(!utf8_valid("\x80") && !utf8_valid("a\xC3") && !utf8_valid("\xE2\x80") && !utf8_valid("\xC3\x28"), "stray and missing continuation bytes refused");
    // the regions
    {
        dn::J m;
        std::vector<Rect> v;
        c.is(dn::parse("[[0,0,1120,44],[900,0,46,44]]", m) && rects_of(&m, v) && v.size() == 2 && v[1].x == 900, "two rectangles");
        c.is(dn::parse("[]", m) && rects_of(&m, v) && v.empty(), "no rectangle");
        string big = "["; for (int i = 0; i < 33; i++) big += (i ? "," : "") + string("[0,0,1,1]"); big += "]";
        c.is(dn::parse(big, m) && !rects_of(&m, v), "33 rectangles refused");
        c.is(dn::parse("[[0,0,1]]", m) && !rects_of(&m, v), "three numbers refused");
        c.is(dn::parse("[[0,0,1,\"1\"]]", m) && !rects_of(&m, v), "a string refused");
        c.is(dn::parse("[[0,0,100001,1]]", m) && !rects_of(&m, v), "a number past 100000 refused");
        c.is(dn::parse("{\"x\":1}", m) && !rects_of(&m, v) && !rects_of(nullptr, v), "not a list refused");
    }
    // the press's zone: a 1120 by 760 window, the bar 44 high, a no-drag button at its end, the lights at the left
    {
        std::vector<Rect> drag{{0, 0, 1120, 44}}, nodrag{{1060, 0, 46, 44}};
        Rect L{7, 6, 54, 16};
        c.is(press_zone(300, 20, 1120, 760, true, L, drag, nodrag, false) == Z_DRAG, "the bar's empty part: the frame's");
        c.is(press_zone(1080, 20, 1120, 760, true, L, drag, nodrag, false) == Z_PAGE, "a control in the bar: the page's");
        c.is(press_zone(300, 300, 1120, 760, true, L, drag, nodrag, false) == Z_PAGE, "below the bar: the page's");
        c.is(press_zone(30, 14, 1120, 760, true, L, drag, nodrag, false) == Z_LIGHTS, "on the lights: the system's");
        c.is(press_zone(64, 14, 1120, 760, true, L, drag, nodrag, false) == Z_LIGHTS, "within 4 px of the lights: the system's");
        c.is(press_zone(66, 14, 1120, 760, true, L, drag, nodrag, false) == Z_DRAG, "past the lights' margin: the frame's");
        c.is(press_zone(300, 2, 1120, 760, true, L, drag, nodrag, false) == Z_EDGE, "the top edge: the system's resize");
        c.is(press_zone(2, 30, 1120, 760, true, L, drag, nodrag, false) == Z_EDGE, "the left edge: the system's resize");
        c.is(press_zone(1117, 30, 1120, 760, true, L, drag, nodrag, false) == Z_EDGE, "the right edge: the system's resize");
        c.is(press_zone(300, 20, 1120, 760, true, L, drag, nodrag, true) == Z_PAGE, "in full screen every press is the page's");
        c.is(press_zone(300, 20, 1120, 760, false, L, {}, {}, false) == Z_PAGE, "no regions: every press is the page's");
        Rect R{1059, 6, 54, 16};   // the lights at the right (Arabic)
        c.is(press_zone(1080, 14, 1120, 760, true, R, drag, {}, false) == Z_LIGHTS && press_zone(30, 20, 1120, 760, true, R, drag, {}, false) == Z_DRAG,
             "the lights at the right in Arabic");
        Rect f = css_rect(760, false, 7, 738, 54, 16);
        c.is(f.y == 6 && f.x == 7 && css_rect(760, true, 7, 6, 54, 16).y == 6, "a view's points to CSS pixels, flipped or not");
        c.is(platform_msg(true, Rect{7, 6, 54, 16}) == "{\"shell\":\"platform\",\"os\":\"macos\",\"lights\":[7,6,54,16]}", "the platform message");
        c.is(platform_msg(false, Rect{0, 0, 0, 0}) == "{\"shell\":\"platform\",\"os\":\"macos\",\"lights\":null}", "the platform message in full screen");
    }
    // the double click's setting
    c.is(dbl_action("Maximize", -1) == DCLICK_ZOOM && dbl_action("Minimize", -1) == DCLICK_MIN && dbl_action("None", 1) == DCLICK_NONE, "the three settings");
    c.is(dbl_action("Fill", -1) == DCLICK_ZOOM && dbl_action("Something new", 1) == DCLICK_ZOOM, "Fill and an unknown value: zoom");
    c.is(dbl_action(nullptr, -1) == DCLICK_ZOOM && dbl_action(nullptr, 0) == DCLICK_ZOOM && dbl_action(nullptr, 1) == DCLICK_MIN, "not set: the older key, else zoom");
    // a second start's line
    {
        string tok;
        c.is(parse_show("show", tok) && tok.empty(), "show");
        c.is(parse_show("show abc-123_X", tok) && tok == "abc-123_X", "show with a token");
        c.is(!parse_show("show ", tok) && !parse_show("shows", tok) && !parse_show("show a b", tok) && !parse_show("", tok) && !parse_show("quit", tok),
             "lines refused");
        c.is(!parse_show("show " + string(257, 'a'), tok) && parse_show("show " + string(256, 'a'), tok), "the token's 256 bytes");
        c.is(sun_fits(string(103, 'a')) && !sun_fits(string(104, 'a')), "sun_path's 104 bytes");
    }
    // 137: the friend's invite link, the reader the engine and the other frames compile too
    { const char* lw = dnlink::selftest_fail(); c.is(!lw, string("137: the friend's link") + (lw ? string(": ") + lw : string())); }
    // the folders
    c.is(default_ui("/Applications/DeepNile.app/Contents/MacOS") == "/Applications/DeepNile.app/Contents/Resources/ui", "the bundle's pages");
    c.is(default_ui("/Users/x/out") == "/Users/x/out/ui" && default_ui("/MacOS") == "/MacOS/ui", "the pages beside the program");
    c.is(parent_dir("/a/b/dn-engine") == "/a/b" && parent_dir("/dn-engine") == "/" && parent_dir("dn-engine") == ".", "a program's folder");
    // the page's requests
    {
        dn::J m; string out, code, key;
        c.is(dn::parse("{\"id\":3,\"op\":\"hello\",\"a\":{\"token\":\"x\"}}", m) && !page_request(m, ST_UP, out, code, key) && code == "bad_request",
             "SH1: the page's own hello refused");
        c.is(dn::parse("{\"id\":0,\"op\":\"status\"}", m) && !page_request(m, ST_UP, out, code, key) && code == "bad_request", "an id of 0 refused");
        c.is(dn::parse("{\"op\":\"status\"}", m) && !page_request(m, ST_UP, out, code, key) && code == "bad_request", "no id refused");
        c.is(dn::parse("{\"id\":2}", m) && !page_request(m, ST_UP, out, code, key) && code == "bad_request", "no op refused");
        c.is(dn::parse("{\"id\":2,\"op\":\"status\"}", m) && !page_request(m, ST_DOWN, out, code, key) && code == "not_ready" && key == "err.f01",
             "not up: F01");
        c.is(!page_request(m, ST_UPDATE, out, code, key) && code == "not_ready" && key == "err.f05", "needs an update: F05");
        c.is(dn::parse("{\"id\":2,\"op\":\"status\",\"a\":{\"k\":1}}", m) && page_request(m, ST_UP, out, code, key)
             && out == "{\"v\":1,\"id\":2,\"op\":\"status\",\"a\":{\"k\":1}}", "up: forwarded with v 1");
        c.is(refusal(dn::J(2), "not_ready", "err.f01") == "{\"v\":1,\"re\":2,\"ok\":false,\"err\":{\"code\":\"not_ready\",\"key\":\"err.f01\",\"d\":{}}}",
             "the refusal's form");
    }
    // the answers of M3b and M4
    {
        string words, reply;
        c.is(same(later_of("copy_secret", words, reply), "M3b") && reply == "{\"shell\":\"copied\",\"ok\":false}", "the copy: not done");
        c.is(same(later_of("sheet_print", words, reply), "M3b") && reply == "{\"shell\":\"sheet\",\"do\":\"print\",\"ok\":false}", "the sheet's print");
        c.is(same(later_of("sheet_pdf_anyway", words, reply), "M3b") && reply == "{\"shell\":\"sheet\",\"do\":\"pdf\",\"ok\":false}", "the sheet's PDF");
        c.is(same(later_of("save_as", words, reply), "M3b") && reply == "{\"shell\":\"save_as\",\"cancelled\":false}", "save as");
        c.is(same(later_of("remove_info", words, reply), "M4") && reply == "{\"shell\":\"remove_info\",\"installed\":false}", "the removal's info");
        c.is(same(later_of("clear_secret", words, reply), "M3b") && reply.empty()
             && same(later_of("setup_start", words, reply), "M4") && same(later_of("open", words, reply), "M3b"), "the ones with no answer");
        c.is(later_of("theme", words, reply) == nullptr && later_of("regions", words, reply) == nullptr && later_of("update_now", words, reply) == nullptr,
             "the frame's own messages are not later's (update_now is the frame's since P85)");
        double w, h;
        size_clamp(100, 100, w, h); c.is(w == 760 && h == 540, "the size: never below the window's least");
        size_clamp(9000, 9000, w, h); c.is(w == 4000 && h == 3000, "the size: never past Windows' bounds");
    }
    // the updates (93; P85)
    {
        c.is(version_ok("0.1.0") && version_ok("12.34.567") && !version_ok("0.1") && !version_ok("0.1.0.1") && !version_ok("0..1") && !version_ok("0.1.")
             && !version_ok("a.1.0") && !version_ok("0.1.0/..") && !version_ok(""), "a version: three parts of digits only");
        c.is(vcmp("0.1.10", "0.1.9") == 1 && vcmp("0.2.0", "0.10.0") == -1 && vcmp("1.0.0", "1.0.0") == 0, "versions compared as numbers");
        c.is(bundle_of("/Applications/DeepNile.app/Contents/MacOS") == "/Applications/DeepNile.app" && bundle_of("/opt/x/bin").empty()
             && bundle_of("/Contents/MacOS").empty() && bundle_of("/a/Contents/MacOS").empty(), "the bundle of a program's folder");
        c.is(installed_place("/Applications/DeepNile.app", "/Users/o") && installed_place("/Users/o/Applications/DeepNile.app", "/Users/o")
             && !installed_place("/Volumes/DeepNile 0.1.0/DeepNile.app", "/Users/o") && !installed_place("/Users/o/Downloads/DeepNile.app", "/Users/o")
             && !installed_place("/Users/p/Applications/DeepNile.app", "/Users/o") && !installed_place("/Applications/Other.app", "/Users/o")
             && !installed_place("/Applications/DeepNile.app/", "/Users/o") && !installed_place("//Applications/DeepNile.app", "/"), "93.2: the installed place");
        {
            int good = 0;   // 124.3: the eight combinations of update_word's three facts
            for (int k = 0; k < 8; k++) {
                bool p = k & 1, o = k & 2, w = k & 4;
                const char* want = (p && o) ? (w ? "self" : "owner") : "place";
                good += !strcmp(update_word(p, o, w), want);
            }
            c.is(good == 8, "124: Settings' word for an update (self, owner, place) in all eight cases");
        }
        c.is(!strcmp(place_word("/Volumes/DeepNile/DeepNile.app"), "it runs from a disk image")
             && !strcmp(place_word("/private/var/folders/x/AppTranslocation/y/d/DeepNile.app"), "macOS runs it from a random place (App Translocation)"),
             "the log's word for where it runs, no path");
        string h(64, 'a');
        c.is(store_sha(h + "-arm64.dmg", "-arm64.dmg") == h && store_sha(h + ".dmg", "-arm64.dmg").empty() && store_sha("A" + h.substr(1) + "-arm64.dmg", "-arm64.dmg").empty()
             && store_sha(h.substr(1) + "-arm64.dmg", "-arm64.dmg").empty(), "93.5: the SHA-256 a store's name carries");
        c.is(kept_name("DeepNile-0.1.0.app") && !kept_name("DeepNile-0.1.app") && !kept_name("DeepNile-.app") && !kept_name("DeepNile-0.1.0.app.tmp-12")
             && kept_tmp_name("DeepNile-0.1.0.app.tmp-12") && !kept_tmp_name("DeepNile-x.app.tmp-12") && !kept_tmp_name("DeepNile-0.1.0.app.tmp-"), "93.3: the kept bundles' names");
        c.is(trial_state("APPLYING") && trial_state("TRYING") && trial_state("ROLLING_BACK") && !trial_state("STAGED") && !trial_state("CURRENT")
             && !trial_state("ROLLED_BACK"), "the trial's states");
        c.is(runner_folder("/private/tmp/DeepNile-update-aB3x9Q") && !runner_folder("/tmp/DeepNile-update-") && !runner_folder("/Applications/DeepNile.app/Contents/MacOS")
             && !runner_folder("/tmp/DeepNile-remove-aB3x9Q"), "93.5: only a runner's own folder");
        c.is(beside_name(".DeepNile-new-123.app") && beside_name(".DeepNile-old-9.app") && !beside_name("DeepNile.app") && !beside_name(".DeepNile-new-.app"),
             "93.6: the names beside DeepNile.app");
        c.is(calm_now(true, 0, 0) && !calm_now(false, 1e6, 0) && !calm_now(true, 299, 300) && calm_now(true, 300, 300), "93.4: calm");
        c.is(retry_ms(0, true) == 5000 && retry_ms(0, false) == 60000 && retry_ms(300, false) == 300000 && retry_ms(30, true) == 30000, "91.7: the wait after a refusal");
        c.is(room_ok(250ull << 20, 100ull << 20) && !room_ok((250ull << 20) - 2, 100ull << 20) && !room_ok(0, 0), "93.5: twice the bundle and 50 MB");
        std::vector<string> ws = split_words("  --test --time-scale 0.01\t--update-mirror http://127.0.0.1:1/ ");
        c.is(ws.size() == 5 && ws[0] == "--test" && ws[2] == "0.01" && ws[4] == "http://127.0.0.1:1/" && split_words("").empty(), "--engine-args' words");
        std::vector<string> ra = runner_args("/t/DeepNile-update-x/DeepNile", "/d/s/f-arm64.dmg", "0.1.1", "/Applications/DeepNile.app", "/d", true, true, true, "--test --x", 0);
        c.is(ra.size() == 17 && ra[1] == "--update-run" && ra[3] == "/d/s/f-arm64.dmg" && ra[5] == "0.1.1" && ra[7] == "/Applications/DeepNile.app" && ra[9] == "/d"
             && ra[10] == "--update-rollback" && ra[11] == "--update-show" && ra[12] == "--test" && ra[14] == "--test --x" && ra[15] == "--update-calm-s" && ra[16] == "0",
             "93.4: the runner's command line, the test's tail");
        std::vector<string> rb = runner_args("e", "f", "0.1.1", "a", "d", false, false, false, "--test", 0);
        c.is(rb.size() == 10, "no tail without --test");
    }
    // the window at a computer's question (95.5; P84b)
    {
        auto L = [](const string& s) { dn::J m; dn::parse(s, m); return m; };
        auto ev = [](const string& sub, const string& d) { return "{\"v\":1,\"ev\":\"device.pair\",\"sub\":" + sub + ",\"seq\":1,\"d\":" + d + "}"; };
        auto got = [](const string& d) { return "{\"v\":1,\"re\":999999994,\"ok\":true,\"r\":" + d + "}"; };
        const string F = "999999994";
        const string CONF = "{\"side\":\"home\",\"state\":\"confirm\",\"name\":\"Lab Mac\",\"system\":\"macOS 26.6\"}";
        dn::J g;
        c.is(dn::parse(pair_get_line(), g) && g.num("id", -1) == PAIR_GET && g.str("op") == "device.pair.get" && g.num("v", -1) == 1 && !g.get("a"),
             "95.5: the frame's own get");
        PairWatch w;
        c.is(w.take(L("{\"v\":1,\"re\":7,\"ok\":true,\"r\":" + CONF + "}"), true) == PT_PAGE && !w.seen, "a page's answer, even in confirm, is the page's");
        c.is(w.take(L(ev("7", CONF)), true) == PT_PAGE && !w.seen, "the page's own watch's confirm is the page's: the frame reads only its own (95.7)");
        c.is(w.take(L(ev("1000000007", CONF)), true) == PT_PAGE && w.take(L("{\"v\":1,\"re\":999999995,\"ok\":true,\"r\":{}}"), true) == PT_PAGE
             && w.take(L("{\"v\":1,\"ev\":\"lost\",\"sub\":null,\"seq\":0}"), true) == PT_PAGE, "the flyout's, the update's and a lost line are not the pairing's");
        c.is(w.take(L("{\"v\":1,\"re\":999999994,\"ok\":false,\"err\":{\"code\":\"not_ready\",\"key\":\"err.not_ready\",\"d\":{\"for\":\"legal.agree\"}}}"), true) == PT_REFUSED,
             "the get refused: taken, nothing opens");
        c.is(w.take(L(got("{\"side\":null,\"state\":\"idle\"}")), true) == PT_TAKEN, "idle: taken, nothing opens");
        bool none = true;
        for (const char* s : {"showing", "pairing", "done", "failed"})
            none = none && w.take(L(ev(F, string("{\"side\":\"home\",\"state\":\"") + s + "\"}")), true) == PT_TAKEN;
        c.is(none, "the home's other states (showing, pairing, done, failed) open nothing");
        none = true;
        for (const char* s : {"looking", "found", "pairing", "done", "failed", "confirm"})
            none = none && w.take(L(ev(F, string("{\"side\":\"new\",\"state\":\"") + s + "\"}")), true) == PT_TAKEN;
        c.is(none, "the new side's states open nothing, a confirm of its side too");
        c.is(w.take(L(ev(F, CONF)), true) == PT_OPEN && w.seen, "confirm on the home side, the window away: shown");
        c.is(w.take(L(ev(F, CONF)), true) == PT_TAKEN && w.take(L(got(CONF)), true) == PT_TAKEN, "the same pairing's confirm again, or a new channel's get in it: once only");
        c.is(w.take(L(ev(F, "{\"side\":\"home\",\"state\":\"failed\",\"why\":\"cancelled\"}")), true) == PT_TAKEN && !w.seen, "any other state clears the mark");
        c.is(w.take(L(got(CONF)), true) == PT_OPEN, "the next pairing's confirm, from the get's answer (a channel made in confirm): shown");
        PairWatch v;
        c.is(v.take(L(ev(F, CONF)), false) == PT_TAKEN && v.seen, "confirm with the window on the screen: left as it is (the page's box is there), marked");
        c.is(v.take(L(ev(F, CONF)), true) == PT_TAKEN, "then closed in the same confirm: not opened (once a pairing)");
        c.is(v.take(L("{\"v\":1,\"ev\":\"state.changed\",\"sub\":999999994,\"seq\":2,\"d\":{}}"), true) == PT_TAKEN && v.seen, "another event on the frame's watch: taken, the mark kept");
        PairWatch x;
        c.is(x.take(L(ev(F, "\"confirm\"")), true) == PT_TAKEN && x.take(L(ev(F, "{\"state\":\"confirm\"}")), true) == PT_TAKEN
             && x.take(L(got("null")), true) == PT_TAKEN && !x.seen, "a d not an object, or a confirm with no side: nothing opens");
    }
    // a refused get asked again, and the frame's own ids (95.5, added 3 Dec 11:50)
    {
        auto L = [](const string& s) { dn::J m; dn::parse(s, m); return m; };
        auto refused = [](const string& code) { return "{\"v\":1,\"re\":999999994,\"ok\":false,\"err\":{\"code\":\"" + code + "\",\"key\":\"err.not_ready\",\"d\":{\"for\":\"legal.agree\"}}}"; };
        const string IDLE = "{\"v\":1,\"re\":999999994,\"ok\":true,\"r\":{\"side\":null,\"state\":\"idle\"}}";
        const string SET = "the frame's watch of a pairing set, after a refusal";
        PairWatch w;
        c.is(w.take(L(refused("not_ready")), true, 1000) == PT_REFUSED && w.due == 31000
             && w.say == "the frame's watch of a pairing was refused (not_ready); asked again every 30 s, and at once when the terms are agreed",
             "a refused get: logged by its code alone, asked again in 30 s");
        c.is(!w.tick(30999) && w.tick(31000) && w.due == 0 && !w.tick(90000), "asked again at 30 s, once");
        c.is(w.take(L(refused("not_ready")), true, 31050) == PT_REFUSED && w.say.empty() && w.due == 61050, "refused again: not logged again, asked again 30 s later");
        c.is(w.take(L(refused("busy")), true, 31100) == PT_REFUSED && w.say.find("refused (busy)") != string::npos
             && w.take(L(refused("busy")), true, 31200) == PT_REFUSED && w.say.empty(), "another code: logged once too");
        w.page_asked(dn::J(7.0), "legal.get");
        w.page_asked(dn::J(8.0), "legal.agree");
        c.is(w.agree.size() == 1 && !w.agreed(L("{\"v\":1,\"re\":7,\"ok\":true,\"r\":{}}")) && w.due == 61200, "the page's other answers: nothing asked");
        c.is(w.agreed(L("{\"v\":1,\"re\":8,\"ok\":true,\"r\":{}}")) && w.due == 0 && w.agree.empty() && !w.tick(1000000),
             "the page's legal.agree answered ok while the get stands refused: asked at once, the 30 s dropped");
        c.is(!w.agreed(L("{\"v\":1,\"re\":8,\"ok\":true,\"r\":{}}")), "the same answer again: nothing more");
        c.is(w.take(L(IDLE), true, 2000000) == PT_TAKEN && w.say == SET && w.said.empty() && w.due == 0, "answered: the watch set, said once");
        c.is(w.take(L(IDLE), true) == PT_TAKEN && w.say.empty() && w.take(L(refused("not_ready")), true, 5) == PT_REFUSED && !w.say.empty(),
             "said once; a later refusal is logged again");
        PairWatch v;
        v.take(L(refused("not_ready")), true, 0);
        v.page_asked(dn::J(9.0), "legal.agree");
        c.is(!v.agreed(L("{\"v\":1,\"re\":9,\"ok\":false,\"err\":{\"code\":\"bad_request\",\"key\":\"err.legal_versions\"}}")) && v.due == 30000 && v.agree.empty(),
             "the page's legal.agree refused: nothing asked, the 30 s kept");
        PairWatch u;
        u.page_asked(dn::J(10.0), "legal.agree");
        c.is(!u.agreed(L("{\"v\":1,\"re\":10,\"ok\":true,\"r\":{}}")) && u.due == 0, "agreed while the get was never refused: nothing asked");
        PairWatch t;
        for (int i = 1; i <= 9; i++) t.page_asked(dn::J((double)i), "legal.agree");
        c.is(t.agree.size() == 8 && t.agree.front() == 2.0, "8 legal.agree followed at most, the oldest dropped");
        PairWatch s;
        s.take(L("{\"v\":1,\"re\":999999994,\"ok\":false,\"err\":{\"code\":\"a\\nb\"}}"), true, 0);
        PairWatch q;
        q.take(L("{\"v\":1,\"re\":999999994,\"ok\":false}"), true, 0);
        c.is(s.say.find('\n') == string::npos && s.say.find("(a?b)") != string::npos && q.say.find("refused (?)") != string::npos && q.due == 30000,
             "a code with a line break: one line; no err: (?)");
        dn::J m; string out, code, key;
        c.is(dn::parse("{\"id\":999999989,\"op\":\"prefs.get\"}", m) && page_request(m, ST_UP, out, code, key), "the page's id 999999989: forwarded");
        bool all = true;
        for (const char* id : {"999999990", "999999994", "999999995", "999999999", "1000000005", "1e300"})
            all = all && dn::parse(string("{\"id\":") + id + ",\"op\":\"prefs.set\",\"a\":{\"language\":\"ar\"}}", m)
                      && !page_request(m, ST_UP, out, code, key) && out.empty() && code == "bad_request" && key == "err.bad_request";
        c.is(all, "the page's ids 999999990 and above: refused bad_request by the frame, nothing for the engine");
        c.is(refusal(dn::J(999999994.0), "bad_request", "err.bad_request") == "{\"v\":1,\"re\":999999994,\"ok\":false,\"err\":{\"code\":\"bad_request\",\"key\":\"err.bad_request\",\"d\":{}}}",
             "the frame's refusal, in its own shape");
    }
    // 139 (round P141): the flyout's requests and the lines' way back
    {
        auto L = [](const string& s) { dn::J m; dn::parse(s, m); return m; };
        string out, code, key;
        dn::J q;
        c.is(fly_request(L("{\"id\":7,\"op\":\"offer.why\",\"a\":{}}"), ST_UP, out, code, key) && dn::parse(out, q) && q.num("id", -1) == 1000000007.0
             && q.str("op") == "offer.why" && q.num("v", -1) == 1 && q.get("a") && q.get("a")->is_obj(), "139: the flyout's request, its id moved by 1,000,000,000");
        c.is(fly_request(L("{\"id\":9,\"op\":\"unwatch\",\"a\":{\"sub\":4}}"), ST_UP, out, code, key) && dn::parse(out, q) && q.num("id", -1) == 1000000009.0
             && q.get("a") && q.get("a")->num("sub", -1) == 1000000004.0, "139: its unwatch names its own watch, moved the same way");
        c.is(fly_request(L("{\"id\":9,\"op\":\"unwatch\",\"a\":{\"sub\":\"x\"}}"), ST_UP, out, code, key) && dn::parse(out, q) && q.get("a")->str("sub") == "x"
             && fly_request(L("{\"id\":9,\"op\":\"share.resume\"}"), ST_UP, out, code, key) && dn::parse(out, q) && !q.get("a"), "139: a sub that is no number is left; no a, none sent");
        bool all = true;
        for (const char* r : {"{\"id\":0,\"op\":\"x\"}", "{\"id\":999999990,\"op\":\"x\"}", "{\"id\":999999993,\"op\":\"share.watch\"}", "{\"id\":1000000001,\"op\":\"x\"}",
                              "{\"id\":\"7\",\"op\":\"x\"}", "{\"op\":\"x\"}", "{\"id\":7}", "{\"id\":7,\"op\":\"hello\",\"a\":{\"token\":\"t\"}}"})
            all = all && !fly_request(L(r), ST_UP, out, code, key) && out.empty() && code == "bad_request" && key == "err.bad_request";
        c.is(all, "139: the flyout's bad requests, the frame's own ids and hello: refused, nothing for the engine");
        c.is(!fly_request(L("{\"id\":7,\"op\":\"offer.why\"}"), ST_DOWN, out, code, key) && code == "not_ready" && key == "err.f01"
             && !fly_request(L("{\"id\":7,\"op\":\"offer.why\"}"), ST_UPDATE, out, code, key) && key == "err.f01" && out.empty(), "139: the engine not up: F01 to the flyout");
        c.is(fly_line(L("{\"v\":1,\"re\":1000000007,\"ok\":true,\"r\":{\"reason\":\"OWNER\"}}"), out) && dn::parse(out, q) && q.num("re", -1) == 7 && q.flag("ok")
             && q.get("r") && q.get("r")->str("reason") == "OWNER", "139: the flyout's answer goes back to it, its id moved back");
        c.is(fly_line(L("{\"v\":1,\"ev\":\"share.now\",\"sub\":1000000003,\"seq\":4,\"d\":{\"working\":true}}"), out) && dn::parse(out, q) && q.num("sub", -1) == 3
             && q.str("ev") == "share.now" && q.num("seq", -1) == 4, "139: its watch's event too");
        all = true;
        for (const char* r : {"{\"v\":1,\"re\":7,\"ok\":true}", "{\"v\":1,\"ev\":\"share.now\",\"sub\":3,\"d\":{}}", "{\"v\":1,\"re\":999999993,\"ok\":true}",
                              "{\"v\":1,\"re\":999999999,\"ok\":true}", "{\"v\":1,\"ev\":\"lost\",\"sub\":null,\"seq\":0}", "[1000000007]", "{\"re\":\"1000000007\"}"})
            all = all && !fly_line(L(r), out) && out.empty();
        c.is(all, "139: the main page's lines, the frame's own and a line with no id are not the flyout's");
        c.is(fly_height(320) == 320 && fly_height(10) == 160 && fly_height(5000) == 800 && fly_height(std::nan("")) == 320, "139: the flyout's height held between 160 and 800");
        c.is(fly_press(true, 1000, 0) == FP_CLOSE && fly_press(true, 1000, 990) == FP_CLOSE, "139: a press while it is shown closes it");
        c.is(fly_press(false, 1000, 701) == FP_NONE && fly_press(false, 1000, 700) == FP_OPEN && fly_press(false, 1000, -100000) == FP_OPEN,
             "139: the press that took the focus opens nothing for 300 ms; any other opens");
    }
    // 139.7: where the flyout opens
    {
        auto inside = [](const FlyAt& a, const Scr& s, double w, double h) {
            return a.x >= s.visible.x + FLY_EDGE && a.x + w <= s.visible.x + s.visible.w - FLY_EDGE && a.y >= s.visible.y + FLY_EDGE
                   && a.y + h <= s.visible.y + s.visible.h;
        };
        const double W = FLY_W, H = 320;
        // one screen of 1440 by 900, a bar of 24, a Dock of 70 at the bottom
        std::vector<Scr> one = {Scr{Rect{0, 0, 1440, 900}, Rect{0, 70, 1440, 806}, 24}};
        Rect icon{1200, 876, 24, 24};
        FlyAt a = fly_place(one, true, icon, false, 0, 0, W, H, false);
        c.is(a.by == FLY_BY_ICON && a.screen == 0 && a.x == 1224 - W && a.y == 876 - FLY_GAP - H && inside(a, one[0], W, H),
             "139: under the item, 6 points below the bar, the right edges together");
        a = fly_place(one, true, icon, true, 1212, 890, W, H, false);
        c.is(a.by == FLY_BY_ICON && a.x == 1224 - W, "139: a press on the item's own screen: the item's rectangle, not the pointer's");
        a = fly_place(one, true, Rect{1420, 876, 24, 24}, false, 0, 0, W, H, false);
        c.is(a.x == 1440 - FLY_EDGE - W && inside(a, one[0], W, H), "139: an item at the screen's edge: held 10 points inside");
        a = fly_place(one, true, Rect{60, 876, 24, 24}, false, 0, 0, W, H, false);
        c.is(a.x == FLY_EDGE && inside(a, one[0], W, H), "139: an item near the left edge, left to right: held inside");
        a = fly_place(one, true, Rect{200, 876, 24, 24}, false, 0, 0, W, H, true);
        c.is(a.x == 200 && a.y == 876 - FLY_GAP - H && inside(a, one[0], W, H), "139: a right-to-left session: the left edges together");
        a = fly_place(one, true, Rect{1300, 876, 24, 24}, false, 0, 0, W, H, true);
        c.is(a.x == 1440 - FLY_EDGE - W && inside(a, one[0], W, H), "139: right to left with no room: held inside");
        a = fly_place(one, false, icon, false, 0, 0, W, H, false);
        FlyAt b = fly_place(one, false, icon, false, 0, 0, W, H, true);
        c.is(a.by == FLY_BY_CORNER && a.screen == 0 && a.x == 1440 - FLY_EDGE - W && a.y == 876 - FLY_GAP - H && b.by == FLY_BY_CORNER && b.x == FLY_EDGE,
             "139: no item and no press: the main screen's corner under the bar, at the end side");
        a = fly_place(one, true, Rect{5000, 5000, 24, 24}, false, 0, 0, W, H, false);
        b = fly_place(one, true, Rect{1200, 876, 0, 24}, false, 0, 0, W, H, false);
        c.is(a.by == FLY_BY_CORNER && b.by == FLY_BY_CORNER, "139: a rectangle off every screen, or an empty one: the corner");
        a = fly_place(one, false, icon, true, 700, 890, W, H, false);
        c.is(a.by == FLY_BY_POINT && a.x == 712 - W && a.y == 876 - FLY_GAP - H, "139: no rectangle but a press in the bar: round the pointer, an item's width of 24");
        a = fly_place(one, false, icon, true, 700, 400, W, H, false);
        c.is(a.by == FLY_BY_CORNER, "139: a press that is not in a bar anchors nothing");
        // a notch: the bar 37 points high, the item's window as high
        std::vector<Scr> notch = {Scr{Rect{0, 0, 1512, 982}, Rect{0, 0, 1512, 945}, 37}};
        a = fly_place(notch, true, Rect{1000, 945, 30, 37}, false, 0, 0, W, H, false);
        c.is(a.y == 945 - FLY_GAP - H && a.x == 1030 - W && inside(a, notch[0], W, H), "139: a notch's taller bar: under it");
        a = fly_place(notch, true, Rect{1000, 958, 30, 24}, false, 0, 0, W, H, false);
        c.is(a.y == 945 - FLY_GAP - H, "139: an item's rectangle shorter than the bar: still under the bar");
        // a hidden bar: the visible frame is the whole screen, the item slid in
        std::vector<Scr> hid = {Scr{Rect{0, 0, 1440, 900}, Rect{0, 0, 1440, 900}, 24}};
        a = fly_place(hid, true, icon, true, 1210, 899, W, H, false);
        c.is(a.by == FLY_BY_ICON && a.y == 876 - FLY_GAP - H && inside(a, hid[0], W, H), "139: a hidden menu bar slid in: under the item as it is then");
        // two displays side by side, each with a bar; the item's window on the first, pressed on the second
        std::vector<Scr> two = {Scr{Rect{0, 0, 1440, 900}, Rect{0, 0, 1440, 876}, 24}, Scr{Rect{1440, 0, 1920, 1080}, Rect{1440, 0, 1920, 1056}, 24}};
        a = fly_place(two, true, icon, true, 3000, 1070, W, H, false);
        c.is(a.by == FLY_BY_POINT && a.screen == 1 && a.x == 3012 - W && a.y == 1056 - FLY_GAP - H && inside(a, two[1], W, H),
             "139: two displays, the press in the second's bar: the flyout there, round the pointer");
        a = fly_place(two, true, icon, true, 3000, 500, W, H, false);
        c.is(a.by == FLY_BY_ICON && a.screen == 0, "139: the pointer on the other display but not in its bar (the menu's Sharing): the item's own");
        a = fly_place(two, true, Rect{3200, 1056, 24, 24}, true, 3210, 1075, W, H, false);
        c.is(a.by == FLY_BY_ICON && a.screen == 1 && a.x == 3224 - W, "139: the item's window on the second display: there");
        // a display to the left of the main one (negative coordinates), higher than it
        std::vector<Scr> left = {Scr{Rect{0, 0, 1440, 900}, Rect{0, 0, 1440, 876}, 24}, Scr{Rect{-1920, 100, 1920, 1080}, Rect{-1920, 100, 1920, 1056}, 24}};
        a = fly_place(left, true, icon, true, -5, 1170, W, H, false);
        c.is(a.by == FLY_BY_POINT && a.screen == 1 && a.x == -FLY_EDGE - W && a.y == 1156 - FLY_GAP - H && inside(a, left[1], W, H),
             "139: a display at negative coordinates: held inside it");
        // a flyout taller than the room under the bar: its bottom stays 10 points inside
        std::vector<Scr> low = {Scr{Rect{0, 0, 1024, 600}, Rect{0, 0, 1024, 576}, 24}};
        a = fly_place(low, true, Rect{900, 576, 24, 24}, false, 0, 0, W, 800, false);
        c.is(a.y == FLY_EDGE, "139: a screen too short for the page: its bottom 10 points inside");
        a = fly_place(std::vector<Scr>(), true, icon, true, 1, 1, W, H, false);
        c.is(a.screen == -1 && a.by == FLY_BY_CORNER, "139: no screen at all: no place, said");
        // SI-I7 over a sweep: every item's place along two bars, both directions, three heights
        bool in = true;
        for (int dir = 0; dir < 2; dir++)
            for (double hh : {160.0, 320.0, 560.0})
                for (double ix = 1440; ix < 3360 - 24; ix += 37) {
                    FlyAt f = fly_place(two, true, Rect{ix, 1056, 24, 24}, false, 0, 0, W, hh, dir == 1);
                    in = in && f.screen == 1 && inside(f, two[1], W, hh);
                }
        c.is(in, "139: SI-I7: wherever the item sits, the whole flyout is inside its screen's visible frame");
    }
    // 139.5 and 139.4: the frame's watch of the share state, the short menu
    {
        auto L = [](const string& s) { dn::J m; dn::parse(s, m); return m; };
        auto now_ev = [](const string& d) { return "{\"v\":1,\"ev\":\"share.now\",\"sub\":999999993,\"seq\":1,\"d\":" + d + "}"; };
        dn::J g;
        c.is(dn::parse(share_watch_line(), g) && g.num("id", -1) == SHARE_W && g.str("op") == "share.watch" && g.num("v", -1) == 1, "139: the frame's own share.watch");
        ShareWatch w;
        c.is(w.state == SH_UNKNOWN && status_look(w.state) == 0, "139: not known at the start: the plain mark");
        c.is(!w.take(L("{\"v\":1,\"re\":7,\"ok\":true,\"r\":{}}"), true, 0) && !w.take(L("{\"v\":1,\"ev\":\"share.now\",\"sub\":7,\"d\":{\"reason\":\"OWNER\"}}"), true, 0)
             && !w.take(L("{\"v\":1,\"ev\":\"share.now\",\"sub\":1000000003,\"d\":{\"reason\":\"OWNER\"}}"), true, 0)
             && !w.take(L("{\"v\":1,\"re\":999999994,\"ok\":true,\"r\":{}}"), true, 0) && w.state == SH_UNKNOWN,
             "139: the pages' lines and the pairing's are not the share watch's");
        c.is(w.take(L("{\"v\":1,\"re\":999999993,\"ok\":true,\"r\":{}}"), true, 0) && w.state == SH_UNKNOWN && w.say.empty(), "139: the watch answered: taken, the state waits for its event");
        c.is(w.take(L(now_ev("{\"working\":false,\"reason\":\"IDLE\"}")), true, 0) && w.state == SH_SHARING && w.say.size() == 1 && w.say[0] == "the menu says: pause for an hour",
             "139: a share.now with another reason: sharing, logged once");
        c.is(w.take(L(now_ev("{\"working\":true}")), true, 0) && w.state == SH_SHARING && w.say.empty(), "139: no reason: sharing still, nothing logged again");
        c.is(w.take(L(now_ev("{\"reason\":\"OWNER\",\"until\":\"2026-12-09T12:00:00Z\"}")), true, 0) && w.state == SH_PAUSED && status_look(w.state) == 1
             && w.say.size() == 1 && w.say[0] == "the menu says: share again", "139: the reason OWNER: paused, the paused look (SI-I3)");
        c.is(w.take(L(now_ev("{\"reason\":\"BATTERY\"}")), true, 0) && w.state == SH_SHARING && status_look(w.state) == 0, "139: another reason first: sharing again, the plain mark");
        c.is(w.take(L(now_ev("\"OWNER\"")), true, 0) && w.state == SH_SHARING && w.take(L("{\"v\":1,\"ev\":\"state.changed\",\"sub\":999999993,\"d\":{\"reason\":\"OWNER\"}}"), true, 0)
             && w.state == SH_SHARING, "139: a d that is no object, or another event on the watch: taken, nothing changes");
        c.is(w.take(L(now_ev("{\"reason\":\"OWNER\"}")), false, 0) && w.state == SH_SHARING, "139: an event read after the channel went down changes nothing");
        w.take(L(now_ev("{\"reason\":\"OWNER\"}")), true, 0);
        w.down();
        c.is(w.state == SH_UNKNOWN && w.due == 0 && w.say.size() == 1 && w.say[0] == "the menu says nothing of sharing (the state is not known)",
             "139: the channel ended: not known, logged once");
        w.down();
        c.is(w.say.empty(), "139: ended again: nothing more logged");
        ShareWatch r;
        r.take(L(now_ev("{\"reason\":\"IDLE\"}")), true, 0);
        c.is(r.take(L("{\"v\":1,\"re\":999999993,\"ok\":false,\"err\":{\"code\":\"not_ready\",\"key\":\"err.not_ready\"}}"), true, 1000) && r.state == SH_UNKNOWN && r.due == 31000
             && r.say.size() == 2 && r.say[1] == "the frame's watch of the share state was refused (not_ready); asked again every 30 s, and at once when the terms are agreed",
             "139: the watch refused: not known, logged by its code, asked again in 30 s");
        c.is(!r.tick(30999) && r.tick(31000) && !r.tick(99999), "139: asked again at 30 s, once");
        c.is(r.take(L("{\"v\":1,\"re\":999999993,\"ok\":false,\"err\":{\"code\":\"not_ready\"}}"), true, 31050) && r.say.empty() && r.due == 61050, "139: refused again: not logged again");
        c.is(r.agreed() && r.due == 0 && !r.agreed(), "139: the terms agreed while it stood refused: asked at once, once");
        c.is(r.take(L("{\"v\":1,\"re\":999999993,\"ok\":true,\"r\":{}}"), true, 40000) && r.say.size() == 1 && r.say[0] == "the frame's watch of the share state set, after a refusal"
             && r.said.empty(), "139: answered after a refusal: said once");
        ShareWatch q;
        c.is(q.take(L("{\"v\":1,\"re\":999999993,\"ok\":false,\"err\":{\"code\":\"a\\nb\"}}"), true, 0) && q.say.size() == 1 && q.say[0].find('\n') == string::npos
             && q.say[0].find("(a?b)") != string::npos, "139: a code with a line break: one line");
        c.is(q.take(L("{\"v\":1,\"re\":999999992,\"ok\":true,\"r\":{}}"), true, 0) && q.say.empty()
             && q.take(L("{\"v\":1,\"re\":999999992,\"ok\":false,\"err\":{\"code\":\"busy\"}}"), true, 0) && q.say.size() == 1 && q.say[0] == "the menu's request was refused (busy)",
             "139: the pause's answer is the frame's: ok says nothing, a refusal is logged");
        dn::J m; string out, code, key;
        bool all = true;
        for (const char* id : {"999999992", "999999993"})
            all = all && dn::parse(string("{\"id\":") + id + ",\"op\":\"share.pause\",\"a\":{}}", m) && !page_request(m, ST_UP, out, code, key) && !fly_request(m, ST_UP, out, code, key);
        c.is(all, "139: neither page may use the share watch's ids");
        c.is(status_menu(SH_UNKNOWN) == std::vector<int>({1, 2, 3, 4}) && status_menu(SH_SHARING) == std::vector<int>({1, 2, 5, 3, 4})
             && status_menu(SH_PAUSED) == std::vector<int>({1, 2, 6, 3, 4}) && status_menu(77) == std::vector<int>({1, 2, 3, 4}),
             "139: the menu's three layouts: no pause line while the state is not known (TM-I1)");
        all = true;
        for (int id : {1, 2, 4, 5, 6}) {
            const char* en = status_word(id, false);
            const char* ar = status_word(id, true);
            all = all && en && ar && *en && *ar && strcmp(en, ar) != 0 && utf8_valid(ar) && (unsigned char)ar[0] >= 0x80 && (unsigned char)en[0] < 0x80;
        }
        c.is(all && !status_word(3, false) && !status_word(0, true) && !status_word(7, false), "139: each item's words in both languages; the separator and an unknown number have none");
        c.is(same(status_word(1, false), "Open DeepNile") && same(status_word(4, false), "Quit DeepNile") && same(status_word(5, false), "Pause sharing for an hour")
             && same(status_word(6, false), "Share again") && string(status_word(4, true)).find("DeepNile") != string::npos
             && string(status_word(1, true)).find("DeepNile") != string::npos, "139: the English words are the flyout's and 122's; the name stays DeepNile in Arabic");
        c.is(dn::parse(status_click(5, SH_SHARING, true), g) && g.num("id", -1) == SHARE_DO && g.str("op") == "share.pause" && g.get("a") && g.get("a")->num("for_s", -1) == 3600
             && dn::parse(status_click(6, SH_PAUSED, true), g) && g.num("id", -1) == SHARE_DO && g.str("op") == "share.resume", "139: the pause for an hour and the share again, on the frame's id");
        c.is(status_click(5, SH_PAUSED, true).empty() && status_click(5, SH_UNKNOWN, true).empty() && status_click(6, SH_SHARING, true).empty()
             && status_click(6, SH_UNKNOWN, true).empty() && status_click(5, SH_SHARING, false).empty() && status_click(6, SH_PAUSED, false).empty()
             && status_click(1, SH_SHARING, true).empty(), "139: a click that no longer matches the state, or with the channel down: nothing sent (SI-I4)");
    }
    // the hello and the rules
    {
        string hl = hello_line("t\"ok", "0.1.0");
        dn::J m;
        c.is(!hl.empty() && hl.back() == '\n' && dn::parse(hl.substr(0, hl.size() - 1), m) && m.num("id", -1) == 0 && m.str("op") == "hello"
             && m.get("a") && m.get("a")->str("token") == "t\"ok" && m.get("a")->str("client") == "shell", "the frame's hello");
        c.is(dn::parse(CONTENT_RULES, m) && m.is_arr() && m.a.size() == 4, "the content rules are JSON, four rules");
        c.is(printable(string("a\nb\x7f")) == "a?b?", "a text made safe for the log");
    }
    char tail[96];
    snprintf(tail, sizeof tail, "%d of %d cases passed\n", c.run - c.bad, c.run);
    report = c.report + tail;
    return c.bad;
}

}  // namespace dnmac
