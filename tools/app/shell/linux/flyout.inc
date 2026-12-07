// The icon's flyout (docs/program-spec.md 80.3 and 80.4; section 39; design spec 9e): a second window of the frame with
// its own web view in the same web context showing ui/tray/index.html; no system menu (F-I1). Its requests reach the
// engine through the frame's one channel, their ids (and an unwatch's sub) moved by FLY_ID; the answers come back to
// it (F-I2, LX-I9). Included by dn_shell.cpp after links.inc.

static const double FLY_ID = 1000000000.0;
static GtkWindow* g_fly = nullptr;
static WebKitWebView* g_fly_view = nullptr;
static WebKitUserContentManager* g_fly_ucm = nullptr;
static bool g_fly_made = false, g_fly_ready = false, g_fly_want = false, g_fly_was_active = false;
static double g_fly_h = 320;                 // the page's height in CSS pixels; it says when it changes
static int g_fly_px = 0, g_fly_py = 0;       // the point the icon's host gave (the icon's place), screen pixels
static int64_t g_fly_focus_closed = -100000; // when the focus last closed it: the click on the icon took the focus
static int g_fly_opens = 0, g_fly_closes = 0, g_fly_routed = 0, g_fly_x = 0, g_fly_y = 0;
static string g_fly_why;                     // why it last closed
static string g_act_token;                   // the icon's host's activation token, for the next window shown (80.2)
static bool fly_shown_since_place = false;   // a place asked since it was last mapped (a mapped window is placed again)
static void show_window(const string& token);

static void to_fly(const string& json) { if (g_fly_view) to_view(g_fly_view, json); }   // as to_page: the page's own __dnFrame takes it once bridge.js ran
static bool fly_shown() { return g_fly && gtk_widget_get_visible(GTK_WIDGET(g_fly)); }
static void fly_ground() {
    if (g_fly) {
        gtk_widget_remove_css_class(GTK_WIDGET(g_fly), g_sys_dark ? "dn-day" : "dn-night");
        gtk_widget_add_css_class(GTK_WIDGET(g_fly), g_sys_dark ? "dn-night" : "dn-day");
    }
    if (g_fly_view) { GdkRGBA c; gdk_rgba_parse(&c, g_sys_dark ? "#0E1116" : "#FFFFFF"); webkit_web_view_set_background_color(g_fly_view, &c); }
}

// X11 only, through the calls GDK and Xlib already hold (looked up: no X11 header here, as the hook's window id)
typedef void* (*XDisplayFn)(GdkDisplay*);
typedef int (*XMoveFn)(void*, unsigned long, int, int);
typedef int (*XFlushFn)(void*);
typedef void (*SkipFn)(GdkSurface*, gboolean);
typedef void (*WorkareaFn)(GdkMonitor*, GdkRectangle*);
static bool x11_surface(GdkSurface* s) { return s && strcmp(G_OBJECT_TYPE_NAME(s), "GdkX11Toplevel") == 0; }

// its end edge on the point, above it when the point is in the lower half of its screen and below it otherwise, 10 px
// from it, inside that screen's work area with 10 px to spare; (0, 0): the main screen's work area's bottom-right
// corner, 10 px in (section 113). Wayland: the compositor's (named)
static void fly_place() {
    if (!fly_shown()) return;
    GdkSurface* s = gtk_native_get_surface(GTK_NATIVE(g_fly));
    if (!x11_surface(s)) return;
    static XDisplayFn xdisplay = (XDisplayFn)dlsym(RTLD_DEFAULT, "gdk_x11_display_get_xdisplay");
    static XMoveFn xmove = (XMoveFn)dlsym(RTLD_DEFAULT, "XMoveWindow");
    static XFlushFn xflush = (XFlushFn)dlsym(RTLD_DEFAULT, "XFlush");
    static WorkareaFn workarea = (WorkareaFn)dlsym(RTLD_DEFAULT, "gdk_x11_monitor_get_workarea");
    static bool told_no_wa = false;
    unsigned long xid = x11_id_of(g_fly);
    GdkDisplay* dp = gdk_display_get_default();
    if (!xdisplay || !xmove || !xflush || !xid || !dp) return;
    int sc = std::max(1, gdk_surface_get_scale_factor(s));
    double tx = 0, ty = 0;
    gtk_native_get_surface_transform(GTK_NATIVE(g_fly), &tx, &ty);   // the shadow's width before the window
    // its size as it is now (placed again each time its surface's size changes: on_fly_layout)
    int w = gtk_widget_get_width(GTK_WIDGET(g_fly)), h = gtk_widget_get_height(GTK_WIDGET(g_fly));
    if (w <= 0) w = 340;
    if (h <= 0) h = (int)g_fly_h;
    w *= sc; h *= sc;
    const int gap = 10 * sc;
    GdkRectangle scr{0, 0, 0, 0}, wa{0, 0, 0, 0};   // the point's monitor and its work area (113.1)
    bool found = false, no_wa = false;
    GListModel* ms = gdk_display_get_monitors(dp);
    for (guint i = 0; ms && i < g_list_model_get_n_items(ms); i++) {
        GdkMonitor* mo = (GdkMonitor*)g_list_model_get_item(ms, i);
        GdkRectangle r; gdk_monitor_get_geometry(mo, &r);
        GdkRectangle a = r;
        bool here = (i == 0) || (!found && g_fly_px >= r.x * sc && g_fly_px < (r.x + r.width) * sc && g_fly_py >= r.y * sc && g_fly_py < (r.y + r.height) * sc);
        if (here) {
            if (workarea) workarea(mo, &a);
            if (!workarea || a.width <= 0 || a.height <= 0) { a = r; no_wa = true; } else no_wa = false;
        }
        g_object_unref(mo);
        r.x *= sc; r.y *= sc; r.width *= sc; r.height *= sc;
        a.x *= sc; a.y *= sc; a.width *= sc; a.height *= sc;
        if (i == 0) { scr = r; wa = a; }
        if (!found && g_fly_px >= r.x && g_fly_px < r.x + r.width && g_fly_py >= r.y && g_fly_py < r.y + r.height) { scr = r; wa = a; found = true; }
    }
    if (scr.width <= 0 || scr.height <= 0) return;
    if (no_wa && !told_no_wa) { told_no_wa = true; log_line("FLYOUT", "no work area: the screen's edges"); }
    int x, y;
    if (!g_fly_px && !g_fly_py) { x = wa.x + wa.width - w - gap; y = wa.y + wa.height - h - gap; }   // the corner
    else {
        x = g_fly_px - w;
        y = g_fly_py >= scr.y + scr.height / 2 ? g_fly_py - gap - h : g_fly_py + gap;
    }
    x = std::max(wa.x + gap, std::min(x, wa.x + wa.width - w - gap));
    y = std::max(wa.y + gap, std::min(y, wa.y + wa.height - h - gap));
    static int last[4] = {-1, -1, -1, -1};      // a place already asked for the same size is not asked again
    if (fly_shown_since_place && last[0] == x && last[1] == y && last[2] == w && last[3] == h) return;
    last[0] = x; last[1] = y; last[2] = w; last[3] = h;
    fly_shown_since_place = true;
    g_fly_x = x; g_fly_y = y;
    void* xd = xdisplay(dp);
    xmove(xd, xid, x - (int)(tx * sc), y - (int)(ty * sc));
    xflush(xd);
}
static void fly_size_set() {                 // 340 by the page's height: its view's least, and the window's own size
    if (!g_fly_view) return;
    gtk_widget_set_size_request(GTK_WIDGET(g_fly_view), 340, (int)g_fly_h);
    gtk_window_set_default_size(g_fly, 340, (int)g_fly_h);
}
static void on_fly_layout(GdkSurface*, int, int, gpointer) { fly_place(); }   // its real size known: placed again
static void fly_hide(const char* why) {
    if (!fly_shown()) return;
    gtk_widget_set_visible(GTK_WIDGET(g_fly), FALSE);
    g_fly_was_active = false;
    g_fly_closes++;
    g_fly_why = why;
    log_line("FLYOUT", string("closed (") + why + ")");
}
static void make_fly();
static void fly_show() {
    if (!g_fly_made) { g_fly_want = true; make_fly(); return; }
    if (!g_fly_ready) { g_fly_want = true; return; }
    fly_size_set();
    if (!g_act_token.empty()) { gtk_window_set_startup_id(g_fly, g_act_token.c_str()); g_act_token.clear(); }
    gtk_window_present(g_fly);
    // GTK may still call it active from before it was hidden (a hidden window gets no focus change): its next loss of
    // the focus must close it all the same (P67's first run)
    g_fly_was_active = gtk_window_is_active(g_fly);
    fly_shown_since_place = false;
    fly_place();
    J m = J::obj(); m.set("shell", "fly_open"); to_fly(dn::dump(m));
    g_fly_opens++;
    log_line("FLYOUT", "opened");
}
// the icon's click (Activate or ContextMenu): open at the point, or close when it is shown
static void fly_toggle(int x, int y) {
    if (fly_shown()) { fly_hide("a click on the icon"); return; }
    if (mono_ms() - g_fly_focus_closed < 300) return;   // the click that took the focus from it closed it just now
    g_fly_px = x; g_fly_py = y;
    fly_show();
}
static void on_fly_active(GObject*, GParamSpec*, gpointer) {
    if (!g_fly) return;
    if (gtk_window_is_active(g_fly)) { g_fly_was_active = true; return; }
    if (g_fly_was_active && fly_shown()) { g_fly_focus_closed = mono_ms(); fly_hide("the focus left it"); }   // it closes when it loses the focus
}
static void on_fly_map(GtkWidget*, gpointer) { fly_shown_since_place = false; fly_place(); }
static gboolean on_fly_close_request(GtkWindow*, gpointer) { fly_hide("its close"); return TRUE; }

static void refuse_fly(const J& id, const char* code, const char* key) {
    J m = J::obj(); m.set("v", 1); m.set("re", id); m.set("ok", false);
    J e = J::obj(); e.set("code", code); e.set("key", key); e.set("d", J::obj()); m.set("err", e);
    to_fly(dn::dump(m));
}
// "Quit DeepNile" (39): the engine asked to stop (sharing stops), then the frame ends and its icon goes
static void quit_all() {
    J q = J::obj(); q.set("v", 1); q.set("id", 999999999); q.set("op", "engine.quit");
    if (g_es == ES_UP) chan_write(dn::dump(q));
    log_line("QUIT", "DeepNile quit by its owner: the engine asked to stop, the frame ends");
    g_background = false;
    fly_hide("Quit DeepNile");
    quit_frame("DeepNile quit by its owner; the engine asked to stop");
}
// the flyout's word: its own size and actions; anything else is a request to the engine, its id moved by FLY_ID
static void from_fly(const string& text) {
    J m;
    if (!dn::parse(text, m) || !m.is_obj()) return;
    if (const J* sh = m.get("shell")) {
        string what = sh->is_str() ? sh->s : "";
        if (what == "fly_size") { g_fly_h = std::max(160.0, std::min(800.0, m.num("h", 320))); fly_size_set(); fly_place(); }
        else if (what == "fly_close") fly_hide("Escape");
        else if (what == "fly_open_main") {                  // "Open DeepNile", or its Settings button
            fly_hide(m.str("place") == "settings" ? "Settings" : "Open DeepNile");
            show_window("");
            if (m.str("place") == "settings") { J g = J::obj(); g.set("shell", "go"); g.set("place", "settings"); to_page(dn::dump(g)); }
        }
        else if (what == "fly_quit") quit_all();
        else if (what == "start_engine") { if (g_es == ES_DOWN) start_engine("started by the flyout's request"); }
        else if (what == "update_now") { fly_hide("Restart to update"); upd_now(); }   // 42.4c, 91.3
        else if (what == "hello_state") {
            to_fly(state_json());
            J v = J::obj(); v.set("shell", "fly_version"); v.set("version", VERSION); to_fly(dn::dump(v));
        }
        return;
    }
    J id = m.get("id") ? *m.get("id") : J();
    string op = m.str("op");
    if (!id.is_num() || id.n < 1 || id.n >= OWN_IDS || op.empty() || op == "hello") { refuse_fly(id, "bad_request", "err.bad_request"); return; }   // the frame's ids (95.5)
    if (g_es != ES_UP) { refuse_fly(id, "not_ready", "err.f01"); return; }
    J out = J::obj(); out.set("v", 1); out.set("id", id.n + FLY_ID); out.set("op", op);
    if (const J* a = m.get("a")) {
        J args = *a;
        // its unwatch names its own watch: moved as its id was (LX-I9; Windows the same since P72)
        if (op == "unwatch" && args.is_obj()) { const J* sub = args.get("sub"); if (sub && sub->is_num() && sub->n >= 1 && sub->n < FLY_ID) args.set("sub", sub->n + FLY_ID); }
        out.set("a", args);
    }
    if (!chan_write(dn::dump(out))) refuse_fly(id, "not_ready", "err.f01");
}
// an engine line: to the flyout when its id or its watch's id is the flyout's, else to the main window (F-I2, LX-I9)
static void route_line(const string& line) {
    J m;
    if (dn::parse(line, m) && m.is_obj()) {
        for (const char* k : {"re", "sub"}) {
            const J* v = m.get(k);
            if (v && v->is_num() && v->n >= FLY_ID) {
                m.set(k, v->n - FLY_ID);
                g_fly_routed++;
                to_fly(dn::dump(m));
                return;
            }
        }
    }
    to_page(line);
}

static void on_fly_message(WebKitUserContentManager*, JSCValue* v, gpointer) {
    const char* u = g_fly_view ? webkit_web_view_get_uri(g_fly_view) : nullptr;
    if (!u || string(u).compare(0, BASE.size(), BASE) != 0) return;     // only the program's own pages speak to the frame
    if (!jsc_value_is_string(v)) return;
    char* s = jsc_value_to_string(v);
    if (s) { from_fly(s); g_free(s); }
}
static void on_fly_load(WebKitWebView*, WebKitLoadEvent e, gpointer) {
    if (e != WEBKIT_LOAD_FINISHED) return;
    bool first = !g_fly_ready;
    g_fly_ready = true;
    to_fly(state_json());                    // its scripts have all run now: the state and the version again
    { J v = J::obj(); v.set("shell", "fly_version"); v.set("version", VERSION); to_fly(dn::dump(v)); }
    if (first) log_line("FLYOUT", "its page loaded");
    if (g_fly_want) { g_fly_want = false; fly_show(); }
}
static gboolean on_fly_load_failed(WebKitWebView*, WebKitLoadEvent, gchar*, GError* e, gpointer) {
    if (g_error_matches(e, WEBKIT_NETWORK_ERROR, WEBKIT_NETWORK_ERROR_CANCELLED)) return TRUE;
    log_line("FLYOUT", "its page did not load (" + printable(e ? e->message : "?", 120) + "): the click shows the main window");
    if (g_fly_want) { g_fly_want = false; show_window(""); }
    return TRUE;
}
static void on_fly_process(WebKitWebView*, WebKitWebProcessTerminationReason r, gpointer) {
    if (r == WEBKIT_WEB_PROCESS_TERMINATED_BY_API) return;
    int code = r == WEBKIT_WEB_PROCESS_CRASHED ? 1 : 2;
    log_line("WEBVIEW", "the flyout's page's process ended: its page loaded again");
    J n = J::obj(); n.set("kind", "frame.webview"); n.set("code", (double)code); frame_note(n);
    g_fly_ready = false;
    if (g_fly_view) webkit_web_view_load_uri(g_fly_view, (BASE + "tray/index.html").c_str());
}

// made at the first click, once the content filter is (P-I4: no page of the frame's without it)
static void make_fly() {
    if (g_fly_made || !g_filter) return;
    g_fly_ucm = webkit_user_content_manager_new();
    if (!webkit_user_content_manager_register_script_message_handler(g_fly_ucm, "dn", nullptr)) {
        log_line("FLYOUT", "no message handler: the click shows the main window"); g_fly_want = false; show_window(""); return;
    }
    g_signal_connect(g_fly_ucm, "script-message-received::dn", G_CALLBACK(on_fly_message), nullptr);
    webkit_user_content_manager_add_filter(g_fly_ucm, g_filter);
    g_fly_view = new_view(g_fly_ucm, VIEW_FLY);
    if (!g_fly_view) { log_line("FLYOUT", "no web view: the click shows the main window"); g_fly_want = false; show_window(""); return; }
    g_fly_made = true;
    g_fly = GTK_WINDOW(gtk_window_new());
    icon_window(g_fly);                                                           // 108.1
    gtk_window_set_title(g_fly, "DeepNile");
    gtk_window_set_titlebar(g_fly, no_titlebar());                                // GTK's shadow and corners, no bar (80.3)
    gtk_widget_add_css_class(GTK_WIDGET(g_fly), "popup");                          // the theme's popup look: four corners
    gtk_widget_set_overflow(GTK_WIDGET(g_fly), GTK_OVERFLOW_HIDDEN);
    gtk_window_set_resizable(g_fly, FALSE);
    gtk_widget_set_size_request(GTK_WIDGET(g_fly_view), 340, (int)g_fly_h);
    gtk_window_set_child(g_fly, GTK_WIDGET(g_fly_view));
    fly_ground();
    g_signal_connect(g_fly, "close-request", G_CALLBACK(on_fly_close_request), nullptr);
    g_signal_connect(g_fly, "notify::is-active", G_CALLBACK(on_fly_active), nullptr);
    g_signal_connect(g_fly, "map", G_CALLBACK(on_fly_map), nullptr);
    g_signal_connect(g_fly_view, "load-changed", G_CALLBACK(on_fly_load), nullptr);
    g_signal_connect(g_fly_view, "load-failed", G_CALLBACK(on_fly_load_failed), nullptr);
    g_signal_connect(g_fly_view, "web-process-terminated", G_CALLBACK(on_fly_process), nullptr);
    gtk_widget_realize(GTK_WIDGET(g_fly));
    GdkSurface* s = gtk_native_get_surface(GTK_NATIVE(g_fly));
    if (s) g_signal_connect_after(s, "layout", G_CALLBACK(on_fly_layout), nullptr);
    if (x11_surface(s)) {                    // out of the taskbar and the pager (X11's hints; GTK 4 has no other)
        static SkipFn task = (SkipFn)dlsym(RTLD_DEFAULT, "gdk_x11_surface_set_skip_taskbar_hint");
        static SkipFn pager = (SkipFn)dlsym(RTLD_DEFAULT, "gdk_x11_surface_set_skip_pager_hint");
        if (task) task(s, TRUE);
        if (pager) pager(s, TRUE);
    }
    log_line("FLYOUT", "made");
    webkit_web_view_load_uri(g_fly_view, (BASE + "tray/index.html").c_str());
}
static void fly_filter_ready() { if (g_fly_want && !g_fly_made) make_fly(); }
static void fly_destroy() {
    if (g_fly) gtk_window_destroy(g_fly);
    g_fly = nullptr; g_fly_view = nullptr;
}
