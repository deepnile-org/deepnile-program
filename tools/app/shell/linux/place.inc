// The window's size kept (docs/program-spec.md 80.9; section 43 on Linux). GTK 4 places no window, on Wayland or on
// X11, so only the size and the maximized state are kept and given back; where the window opens is the desktop's.
// <data>/window.json: {"v":1,"w","h","max"}. Included by dn_shell.cpp after clip.inc.

static bool g_on_main = false;               // the page is the main one (set as each load starts): WP-I1
static string g_place_last;                  // the last text written: nothing is written when nothing changed (WP-I5)
static guint g_place_timer = 0;
static int g_normal_w = 0, g_normal_h = 0;   // the last size seen while neither maximized, full screen nor tiled
static int g_place_writes = 0;
static bool g_seen_mapped = false;           // the window was shown at least once: a window never shown changed nothing

static bool g_max_on_load = false;           // X11: the kept maximized state, given once the page has loaded (80.9)

static void place_page(const char* uri) { g_on_main = uri && string(uri).compare(0, BASE.size() + 5, BASE + "main/") == 0; }

static bool button_held() {                  // the first mouse button down: a drag or a resize is going on (WP-I5)
    GdkSurface* s = g_win ? gtk_native_get_surface(GTK_NATIVE(g_win)) : nullptr;
    GdkSeat* seat = gdk_display_get_default_seat(gdk_display_get_default());
    GdkDevice* p = seat ? gdk_seat_get_pointer(seat) : nullptr;
    if (!s || !p) return false;
    double x = 0, y = 0; GdkModifierType m = (GdkModifierType)0;
    gdk_surface_get_device_position(s, p, &x, &y, &m);
    return (m & GDK_BUTTON1_MASK) != 0;
}
// written whole (WP-I4), only from the main page (WP-I1), never while the button is held and never when nothing
// changed (WP-I5)
static void kept_write(const char* when) {
    if (!g_on_main || !g_win || !gtk_widget_get_realized(GTK_WIDGET(g_win))) return;
    if (gtk_widget_get_mapped(GTK_WIDGET(g_win))) g_seen_mapped = true;
    if (!g_seen_mapped) return;
    // GTK 4's own measure of the normal size (it follows a resize by the edges and stays while maximized; the widget's
    // allocation would count the solid frame's border and grow or shrink the window at each start)
    gtk_window_get_default_size(g_win, &g_normal_w, &g_normal_h);
    if (g_normal_w <= 0 || g_normal_h <= 0) return;
    J j = J::obj();
    j.set("v", 1); j.set("w", g_normal_w); j.set("h", g_normal_h); j.set("max", gtk_window_is_maximized(g_win) != FALSE);
    string s = dn::dump(j) + "\n";
    if (s == g_place_last) return;
    if (write_atomic(g_data + "/window.json", s)) { g_place_last = s; g_place_writes++; log_line("PLACE", string("kept (") + when + "): " + dn::dump(j)); }
    else log_line("PLACE", "the size could not be kept (the old file stays)");
}
static gboolean place_tick(gpointer) {
    g_place_timer = 0;
    if (button_held()) { g_place_timer = g_timeout_add(500, place_tick, nullptr); return G_SOURCE_REMOVE; }   // not during a drag
    kept_write("the size changed");
    return G_SOURCE_REMOVE;
}
// half a second after the size or the maximized state stops changing
static void place_changed() {
    if (!g_on_main || !g_win || !gtk_widget_get_mapped(GTK_WIDGET(g_win))) return;
    g_seen_mapped = true;
    if (g_place_timer) g_source_remove(g_place_timer);
    g_place_timer = g_timeout_add(500, place_tick, nullptr);
}
static void on_surface_layout(GdkSurface*, int, int, gpointer) { place_changed(); }
// On X11 a window maximized before its page had loaded (before or just after its map) froze: its page answered seconds
// late and a restore left it at the screen's size (P67's runs under the suite's fake_wm, GTK 4.14 and 4.24 alike; a
// maximize after the load, by the page's button, never did). So on X11 the kept maximized state is given when the
// main page's load finishes: a window shown at once shows at its kept size first, then maximized; one ready in the
// background is maximized before its first show. On Wayland GTK maximizes it before the map, as GTK means it to.
static void place_loaded() {
    if (!g_max_on_load || !g_win) return;
    g_max_on_load = false;
    if (g_on_main) gtk_window_maximize(g_win);    // the main page only (a page that went elsewhere keeps its size)
}
static void place_realized(GtkWidget* w, gpointer) {   // the surface's own size changes (a resize by its edges)
    GdkSurface* s = gtk_native_get_surface(GTK_NATIVE(w));
    if (s) g_signal_connect_after(s, "layout", G_CALLBACK(on_surface_layout), nullptr);
}

// the kept size, or why it cannot be used (WP-I3)
static bool kept_read(int& w, int& h, bool& max, string& why) {
    string p = g_data + "/window.json";
    if (access(p.c_str(), F_OK) != 0) { why = "no size kept yet"; return false; }
    string t; J m;
    if (!read_small(p, t) || !dn::parse(t, m) || !m.is_obj()) { why = "the kept size is not readable JSON"; return false; }
    if (!m.get("v") || !m.get("v")->is_num() || m.num("v") != 1) { why = "the kept size is of another version"; return false; }
    double n[2]; const char* k[2] = {"w", "h"};
    for (int i = 0; i < 2; i++) {
        const J* v = m.get(k[i]);
        if (!v || !v->is_num() || v->n != (double)(long long)v->n || v->n < 1 || v->n > 100000) { why = string("the kept size's ") + k[i] + " is missing or out of range"; return false; }
        n[i] = v->n;
    }
    const J* mx = m.get("max");
    if (!mx || !mx->is_bool()) { why = "the kept size does not say whether it was maximized"; return false; }
    w = (int)n[0]; h = (int)n[1]; max = mx->b;
    return true;
}
// once, before the window is first shown, on the main page: the size (at least the frame's least, at most the largest
// screen's) and the maximized state; where it opens is the desktop's
static void kept_restore() {
    if (g_page.compare(0, 5, "main/") != 0) return;
    int w = 0, h = 0; bool max = false; string why;
    if (!kept_read(w, h, max, why)) { log_line("PLACE", "opened as with no kept size: " + why); return; }
    { J j = J::obj(); j.set("v", 1); j.set("w", w); j.set("h", h); j.set("max", max); g_place_last = dn::dump(j) + "\n"; }   // as read: a cut size is written again
    int sw = 0, sh = 0;
    GListModel* ms = gdk_display_get_monitors(gdk_display_get_default());
    for (guint i = 0; ms && i < g_list_model_get_n_items(ms); i++) {
        GdkMonitor* mo = (GdkMonitor*)g_list_model_get_item(ms, i);
        GdkRectangle r; gdk_monitor_get_geometry(mo, &r);
        g_object_unref(mo);
        sw = std::max(sw, r.width); sh = std::max(sh, r.height);
    }
    if (sw > 0 && sh > 0) { w = std::min(w, sw); h = std::min(h, sh); }
    w = std::max(w, 760); h = std::max(h, 540);
    gtk_window_set_default_size(g_win, w, h);
    g_normal_w = w; g_normal_h = h;
    if (max) {                                   // before the first show (also in the background): X11 after the load
        if (strcmp(G_OBJECT_TYPE_NAME(gdk_display_get_default()), "GdkX11Display") == 0) g_max_on_load = true;
        else gtk_window_maximize(g_win);
    }
    log_line("PLACE", "opened at the kept size " + std::to_string(w) + " by " + std::to_string(h) + (max ? ", maximized" : ""));
}
