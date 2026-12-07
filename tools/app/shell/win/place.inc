// The window remembers its place and size (docs/program-spec.md 43, round P24). Included by dn_shell.cpp after
// install.inc (it uses write_atomic, read_file, log_line and the frame's mode).
#include <shellscalingapi.h>
#pragma comment(lib, "shcore.lib")

struct Screen { RECT rect, work; UINT dpi; };
static wstring g_test_monitors;          // --test-monitors: a test's screens, far off every real one (43, tests)
static bool g_on_main = false;           // the page is the main one (set as each navigation starts)
static bool g_in_move = false;           // between WM_ENTERSIZEMOVE and WM_EXITSIZEMOVE: nothing written (WP-I5)
static bool g_placing = false;           // the frame places the window itself: WM_DPICHANGED's suggestion not taken
static bool g_start_max = false;         // kept as maximized and not shown yet: maximized on the first show
static bool g_normal_set = false, g_max_last = false;
static RECT g_normal{};                  // the last normal rectangle seen (screen pixels)
static string g_place_last;              // the last text written: nothing is written when nothing changed (WP-I5)

static bool place_here() { return g_mode == Mode::FRAME && g_on_main; }   // WP-I1
static long rw(const RECT& r) { return r.right - r.left; }
static long rh(const RECT& r) { return r.bottom - r.top; }
static long long overlap(const RECT& a, const RECT& b) {
    RECT x; return IntersectRect(&x, &a, &b) ? (long long)rw(x) * rh(x) : 0;
}

// today's screens, the main one first; a test's from --test-monitors, else one where the test windows open
static BOOL CALLBACK screen_each(HMONITOR m, HDC, LPRECT, LPARAM lp) {
    MONITORINFO mi{sizeof mi};
    if (!GetMonitorInfoW(m, &mi)) return TRUE;
    UINT dx = 96, dy = 96;
    if (FAILED(GetDpiForMonitor(m, MDT_EFFECTIVE_DPI, &dx, &dy)) || dx < 48) dx = 96;
    auto v = (std::vector<Screen>*)lp;
    Screen s{mi.rcMonitor, mi.rcWork, dx};
    if (mi.dwFlags & MONITORINFOF_PRIMARY) v->insert(v->begin(), s); else v->push_back(s);
    return TRUE;
}
static bool rect_of(const J* a, RECT& r) {
    if (!a || !a->is_arr() || a->a.size() != 4) return false;
    for (auto& x : a->a) if (!x.is_num()) return false;
    r = {(LONG)a->a[0].n, (LONG)a->a[1].n, (LONG)a->a[2].n, (LONG)a->a[3].n};
    return rw(r) > 0 && rh(r) > 0;
}
static std::vector<Screen> screens() {
    std::vector<Screen> v;
    if (!g_test) { EnumDisplayMonitors(nullptr, nullptr, screen_each, (LPARAM)&v); return v; }
    string t; J m;
    if (!g_test_monitors.empty() && read_file(g_test_monitors, t) && dn::parse(t, m) && m.is_arr())
        for (auto& e : m.a) {
            Screen s{}; s.dpi = (UINT)e.num("dpi", 96);
            if (e.is_obj() && rect_of(e.get("rect"), s.rect) && rect_of(e.get("work"), s.work)) v.push_back(s);
        }
    if (v.empty()) v.push_back({{-24000, -24000, -22080, -22920}, {-24000, -24000, -22080, -22960}, GetDpiForWindow(g_wnd)});
    return v;
}
// the DPI of the screen a rectangle is on: the window's own, or in a test the test screen it overlaps most
static UINT dpi_of(const RECT& r) {
    if (!g_test) return GetDpiForWindow(g_wnd);
    auto ss = screens(); long long best = 0; UINT d = GetDpiForWindow(g_wnd);
    for (auto& s : ss) { long long a = overlap(r, s.rect); if (a > best) { best = a; d = s.dpi; } }
    return d;
}

// steps 1 to 4 of 43: the kept rectangle (screen pixels at sdpi) on today's screens (WP-I2)
static RECT place_on(const RECT& kept, UINT sdpi, const std::vector<Screen>& ss) {
    int best = -1; long long area = 0;
    for (size_t i = 0; i < ss.size(); i++) { long long a = overlap(kept, ss[i].rect); if (a > area) { area = a; best = (int)i; } }
    const Screen& s = ss[best < 0 ? 0 : best];                 // 1. the screen it overlaps most, else the main one
    long w = rw(kept), h = rh(kept);
    if (sdpi && s.dpi != sdpi) { w = MulDiv(w, s.dpi, sdpi); h = MulDiv(h, s.dpi, sdpi); }   // 2. the scale changed
    w = std::min(std::max(w, 760L), rw(s.work));               // 3. within the work area, and the frame's least
    h = std::min(std::max(h, 540L), rh(s.work));
    long x = kept.left, y = kept.top;
    if (best < 0) { x = s.work.left + (rw(s.work) - w) / 2; y = s.work.top + (rh(s.work) - h) / 2; }
    else {                                                     // 4. the top strip within reach
        RECT strip{x, y, x + w, y + MulDiv(32, s.dpi, 96)}, in{};
        long iw = 0, ih = 0;
        if (IntersectRect(&in, &strip, &s.work)) { iw = rw(in); ih = rh(in); }
        if (iw < MulDiv(120, s.dpi, 96) || ih < MulDiv(16, s.dpi, 96)) {
            x = std::min(std::max(x, s.work.left), s.work.right - w);
            y = std::min(std::max(y, s.work.top), s.work.bottom - h);
        }
    }
    return {x, y, x + w, y + h};
}

// the kept place, or why it cannot be used (WP-I3)
static bool kept_read(RECT& r, UINT& dpi, bool& max, string& why) {
    wstring p = g_data + L"\\window.json";
    if (GetFileAttributesW(p.c_str()) == INVALID_FILE_ATTRIBUTES) { why = "no place kept yet"; return false; }
    string t; J m;
    if (!read_file(p, t) || !dn::parse(t, m) || !m.is_obj()) { why = "the kept place is not readable JSON"; return false; }
    if (!m.get("v") || !m.get("v")->is_num() || m.num("v") != 1) { why = "the kept place is of another version"; return false; }
    double n[5]; const char* k[5] = {"x", "y", "w", "h", "dpi"};
    for (int i = 0; i < 5; i++) {
        const J* v = m.get(k[i]);
        if (!v || !v->is_num() || v->n != (double)(long long)v->n || v->n < -100000 || v->n > 100000) { why = string("the kept place's ") + k[i] + " is missing or out of range"; return false; }
        n[i] = v->n;
    }
    if (n[2] <= 0 || n[3] <= 0) { why = "the kept place has no size"; return false; }
    if (n[4] < 48 || n[4] > 960) { why = "the kept place's dpi is out of range"; return false; }
    const J* mx = m.get("max");
    if (!mx || !mx->is_bool()) { why = "the kept place does not say whether it was maximized"; return false; }
    r = {(LONG)n[0], (LONG)n[1], (LONG)(n[0] + n[2]), (LONG)(n[1] + n[3])}; dpi = (UINT)n[4]; max = mx->b;
    return true;
}

// written whole (WP-I4), only from the main page in the frame's own mode (WP-I1), never during a drag and never
// when nothing changed (WP-I5)
static void kept_write(const char* when) {
    if (!place_here() || g_in_move || g_placing || !g_wnd) return;
    bool iconic = IsIconic(g_wnd) != 0, zoomed = IsZoomed(g_wnd) != 0;
    if (!iconic && !zoomed) { GetWindowRect(g_wnd, &g_normal); g_normal_set = true; }
    if (!iconic && !g_start_max) g_max_last = zoomed;          // minimized, or not shown yet: the state before stays
    if (!g_normal_set) {                                       // maximized from the start: its restore rectangle
        WINDOWPLACEMENT wp{sizeof wp};
        if (!GetWindowPlacement(g_wnd, &wp)) return;
        g_normal = wp.rcNormalPosition; g_normal_set = true;
    }
    J j = J::obj();
    j.set("v", 1); j.set("x", (double)g_normal.left); j.set("y", (double)g_normal.top);
    j.set("w", (double)rw(g_normal)); j.set("h", (double)rh(g_normal)); j.set("dpi", (double)dpi_of(g_normal)); j.set("max", g_max_last);
    string s = dn::dump(j) + "\n";
    if (s == g_place_last) return;
    if (write_atomic(g_data + L"\\window.json", s)) { g_place_last = s; log_line("PLACE", string("kept (") + when + "): " + dn::dump(j)); }
    else log_line("PLACE", "the place could not be kept");
}

// once, before the window is first shown: the frame's own mode, the main page, no hand-over from the installer
static void kept_restore() {
    if (g_mode != Mode::FRAME || g_open_at || g_page.compare(0, 5, L"main/") != 0) return;
    RECT k; UINT dpi = 96; bool max = false; string why;
    if (!kept_read(k, dpi, max, why)) { log_line("PLACE", "opened as with no kept place: " + why); return; }
    auto ss = screens();
    if (ss.empty()) { log_line("PLACE", "opened as with no kept place: no screen found"); return; }
    RECT r = place_on(k, dpi, ss);
    g_placing = true;
    SetWindowPos(g_wnd, nullptr, r.left, r.top, rw(r), rh(r), SWP_NOZORDER | SWP_NOACTIVATE);
    g_placing = false;
    GetWindowRect(g_wnd, &g_normal); g_normal_set = true;
    g_max_last = g_start_max = max;
    log_line("PLACE", "opened at the kept place: " + std::to_string(r.left) + "," + std::to_string(r.top) + " " + std::to_string(rw(r)) + "x" +
                      std::to_string(rh(r)) + (max ? ", maximized" : ""));
}
// how the first show goes: maximized when kept so (a start minimized by its shortcut stays minimized, restoring to it)
static int kept_show(int sc) {
    if (!g_start_max) return sc;
    if (sc == SW_SHOWMINIMIZED || sc == SW_MINIMIZE || sc == SW_SHOWMINNOACTIVE || sc == SW_FORCEMINIMIZE) {
        ShowWindow(g_wnd, sc);
        WINDOWPLACEMENT wp{sizeof wp};
        if (GetWindowPlacement(g_wnd, &wp)) { wp.flags |= WPF_RESTORETOMAXIMIZED; SetWindowPlacement(g_wnd, &wp); }
        g_start_max = false;
        return -1;
    }
    g_start_max = false;
    return SW_SHOWMAXIMIZED;
}
