// The window remembers its place and size (docs/program-spec.md 141.6; section 43 on the Mac). <data>/window.json in
// Windows' own format, {"v":1,"x","y","w","h","dpi":96,"max"}: whole points, the origin at the main screen's top-left
// corner, y downward (AppKit's own origin is the main screen's bottom-left: dnmac::flip_rect turns one into the other).
// The reading and the placing are pure (dnmac::kept_parse, dnmac::place_on); macOS's own window restoration stays off
// (MB-I8). Included by dn_shell.mm after sheet.inc. Written in round P144 with no Mac at hand: never compiled (141.11).

static bool g_on_main = false;               // the page is the main one (said as each load starts): WP-I1
static string g_place_last;                  // the last text written or read: nothing is written when nothing changed (WP-I5)
static bool g_start_max = false;             // kept as zoomed and not shown yet: zoomed at the first show
static bool g_normal_set = false, g_max_last = false;
static dnmac::Rect g_normal{0, 0, 0, 0};     // the last rectangle seen while neither zoomed, full screen nor minimized
static bool g_seen_shown = false;            // the window was shown at least once: one never shown changed nothing
static int g_place_gen = 0;                  // the half second belongs to the last change
static int g_place_writes = 0;

static double main_screen_h() {              // the main screen is the first: AppKit's origin is its bottom-left corner
    NSArray<NSScreen*>* ss = NSScreen.screens;
    return ss.count ? (double)ss[0].frame.size.height : 0.0;
}
static dnmac::Rect tl_of(NSRect f) { return dnmac::flip_rect(main_screen_h(), dnmac::Rect{f.origin.x, f.origin.y, f.size.width, f.size.height}); }
static NSRect bl_of(const dnmac::Rect& r) { dnmac::Rect b = dnmac::flip_rect(main_screen_h(), r); return NSMakeRect(b.x, b.y, b.w, b.h); }
static dnmac::Rect whole(const dnmac::Rect& r) { return dnmac::Rect{std::floor(r.x + 0.5), std::floor(r.y + 0.5), std::floor(r.w + 0.5), std::floor(r.h + 0.5)}; }
// today's screens in the file's coordinates, the main one first; each one's work area is its visible frame (without
// the menu bar and the Dock)
static std::vector<dnmac::Mon> mons_now() {
    std::vector<dnmac::Mon> v;
    for (NSScreen* s in NSScreen.screens) v.push_back(dnmac::Mon{tl_of(s.frame), tl_of(s.visibleFrame)});
    return v;
}
static void place_page(const string& uri) { g_on_main = dnmac::main_page(uri, BASE); }

// the window's rectangle now, taken only while it is neither zoomed, full screen nor minimized
static void normal_take() {
    if (!g_win || g_win.miniaturized || (g_win.styleMask & NSWindowStyleMaskFullScreen) || g_win.zoomed) return;
    g_normal = whole(tl_of(g_win.frame));
    g_normal_set = true;
}
// written whole (WP-I4), only from the main page (WP-I1), never when nothing changed (WP-I5), never by a window that
// was never shown (MB-I7)
static void kept_write(const char* when) {
    if (!g_on_main || !g_win) return;
    if (g_win.visible) g_seen_shown = true;
    if (!g_seen_shown) return;
    bool mini = g_win.miniaturized, fs = (g_win.styleMask & NSWindowStyleMaskFullScreen) != 0;
    normal_take();
    if (!mini && !fs && !g_start_max) g_max_last = g_win.zoomed;   // minimized or full screen: the state before stays
    if (!g_normal_set) return;
    string s = dnmac::kept_text(g_normal, g_max_last);
    if (s == g_place_last) return;
    if (write_file(g_data + "/window.json", s, 0600)) {
        g_place_last = s;
        g_place_writes++;
        log_line("PLACE", string("kept (") + when + "): " + dn::dump(dnmac::kept_json(g_normal, g_max_last)));
    } else log_line("PLACE", "the place could not be kept");
}
static void place_tick(int gen) {
    if (gen != g_place_gen || g_quitting) return;
    if ([NSEvent pressedMouseButtons] & 1) {      // a drag or a resize is going on: looked at again (WP-I5)
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 500 * (int64_t)NSEC_PER_MSEC), dispatch_get_main_queue(), ^{ place_tick(gen); });
        return;
    }
    kept_write("the place or the size changed");
}
// half a second after the place, the size or the zoom stops changing
static void place_changed() {
    if (!g_on_main || !g_win || !g_win.visible) return;
    g_seen_shown = true;
    int gen = ++g_place_gen;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 500 * (int64_t)NSEC_PER_MSEC), dispatch_get_main_queue(), ^{ place_tick(gen); });
}
// a zoom or full screen is about to start: the rectangle before it, so no frame of AppKit's animation is ever kept
static void place_before_change() { if (g_on_main) normal_take(); }

// after the window is made, before it is first shown: the rectangle it has, so a window zoomed from its start has one
static void place_start() {
    if (!g_win) return;
    g_normal = whole(tl_of(g_win.frame));
    g_normal_set = true;
}
// once, before the window is first shown, on the main page: 43's steps on today's screens (WP-I2, MB-I6), or why the
// kept place cannot be used (WP-I3)
static void kept_restore() {
    if (g_page.compare(0, 5, "main/") != 0 || !g_win) return;
    string p = g_data + "/window.json", t, why;
    dnmac::Rect k{0, 0, 0, 0}, r{0, 0, 0, 0};
    bool max = false;
    if (access(p.c_str(), F_OK) != 0) { log_line("PLACE", "opened as with no kept place: no place kept yet"); return; }
    if (!read_small(p, t)) why = "the kept place is not readable JSON";
    else dnmac::kept_parse(t, k, max, why);
    if (!why.empty()) { log_line("PLACE", "opened as with no kept place: " + why); return; }
    if (!dnmac::place_on(k, mons_now(), r)) { log_line("PLACE", "opened as with no kept place: no screen found"); return; }
    [g_win setFrame:bl_of(r) display:NO];
    g_normal = r; g_normal_set = true;
    g_max_last = g_start_max = max;
    g_place_last = dnmac::kept_text(k, max);      // as read: a place that was cut or moved is written again
    char b[160];
    snprintf(b, sizeof b, "%.0f,%.0f %.0fx%.0f", r.x, r.y, r.w, r.h);
    log_line("PLACE", string("opened at the kept place: ") + b + (max ? ", maximized" : ""));
}
// the window has just been ordered front: a place kept as zoomed is zoomed now, so the green light restores to the
// placed rectangle (43's step 5)
static void place_shown() {
    if (!g_win) return;
    g_seen_shown = true;
    if (!g_start_max) return;
    g_start_max = false;
    if (!g_win.zoomed) [g_win zoom:nil];
}

// ---------------------------------------------------------------- the test hook's readings and its hand (141.7; --test only)

static J place_rect_json(const dnmac::Rect& r) { J a = J::arr(); a.push(r.x); a.push(r.y); a.push(r.w); a.push(r.h); return a; }
static J place_json() {
    J r = J::obj();
    r.set("on_main", g_on_main);
    r.set("writes", g_place_writes);
    r.set("start_max", g_start_max);
    r.set("seen_shown", g_seen_shown);
    r.set("zoomed", g_win ? (bool)g_win.zoomed : false);
    r.set("max_last", g_max_last);
    r.set("main_h", main_screen_h());
    if (g_win) r.set("window", place_rect_json(tl_of(g_win.frame)));
    if (g_normal_set) r.set("normal", place_rect_json(g_normal));
    J ss = J::arr();
    for (auto& m : mons_now()) { J s = J::obj(); s.set("rect", place_rect_json(m.rect)); s.set("work", place_rect_json(m.work)); ss.push(s); }
    r.set("screens", ss);
    r.set("restorable", g_win ? (bool)g_win.restorable : false);
    return r;
}
// the window moved and sized as a drag's end leaves it (no real drag is possible from a suite), in the file's coordinates
static void place_move(double x, double y, double w, double h) {
    if (!g_win || !(w > 0) || !(h > 0)) return;
    [g_win setFrame:bl_of(dnmac::Rect{x, y, w, h}) display:YES];
    place_changed();
}
static void place_zoom() {                    // the green light's zoom, on or off
    if (!g_win) return;
    [g_win zoom:nil];
    place_changed();
}
