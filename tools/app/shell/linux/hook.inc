// The test hook, with --test only (docs/program-spec.md 75 and 80; LX-I4). Included by dn_shell.cpp after tray.inc.
// <data>/run/shell-test.sock (0600, its peer this user): one JSON line a request, one a reply.
//   {"id":N,"js":"BODY"[,"view":"fly"]} BODY run as an async function's body in the page (or the flyout's); its value as JSON
//   {"id":N,"do":"window"}             the window's state
//   {"id":N,"do":"fly"}                the flyout's state and the icon's (80.2, 80.3)
//   {"id":N,"do":"toplevels"}          every window of the frame (the save window and the print dialog among them)
//   {"id":N,"do":"snapshot","path":P}  the web view's own snapshot as a PNG
//   {"id":N,"do":"ground"}             the view's background colour
// The page's CSP is not touched: this is the frame's own code, an embedder's, which a page's policy does not govern.

struct HookConn { int fd; string in, out; guint io_in = 0, io_out = 0; bool dead = false; };
static int g_hook_fd = -1;
static guint g_hook_src = 0;

static void hook_drop(const std::shared_ptr<HookConn>& c) {
    if (c->dead) return;
    c->dead = true;
    if (c->io_in) g_source_remove(c->io_in);
    if (c->io_out) g_source_remove(c->io_out);
    c->io_in = c->io_out = 0;
    close(c->fd);
}
static gboolean hook_writable(gint, GIOCondition, gpointer p);
static void hook_unref(gpointer p) { delete (std::shared_ptr<HookConn>*)p; }   // each source holds the connection once
static guint hook_watch(const std::shared_ptr<HookConn>& c, GIOCondition cond, GUnixFDSourceFunc fn) {
    return g_unix_fd_add_full(G_PRIORITY_DEFAULT, c->fd, cond, fn, new std::shared_ptr<HookConn>(c), hook_unref);
}
static void hook_send(const std::shared_ptr<HookConn>& c, const string& line) {
    if (c->dead) return;
    c->out += line + "\n";
    if (!c->io_out) c->io_out = hook_watch(c, G_IO_OUT, hook_writable);
}
static gboolean hook_writable(gint, GIOCondition, gpointer p) {
    auto c = *(std::shared_ptr<HookConn>*)p;
    while (!c->out.empty()) {
        ssize_t n = send(c->fd, c->out.data(), c->out.size(), MSG_NOSIGNAL | MSG_DONTWAIT);
        if (n > 0) { c->out.erase(0, (size_t)n); continue; }
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) return G_SOURCE_CONTINUE;
        c->io_out = 0; hook_drop(c); return G_SOURCE_REMOVE;
    }
    c->io_out = 0;
    return G_SOURCE_REMOVE;
}
static string reply_ok(double id, const string& raw_json) { return "{\"id\":" + dn::dump(J(id)) + ",\"ok\":true,\"r\":" + raw_json + "}"; }
static string reply_err(double id, const string& why) { J m = J::obj(); m.set("id", id); m.set("ok", false); m.set("err", why); return dn::dump(m); }

struct HookCall { std::shared_ptr<HookConn> c; double id; string path; };
static void hook_js_done(GObject* src, GAsyncResult* res, gpointer p) {
    std::unique_ptr<HookCall> k((HookCall*)p);
    GError* e = nullptr;
    JSCValue* v = webkit_web_view_call_async_javascript_function_finish(WEBKIT_WEB_VIEW(src), res, &e);
    if (!v) { hook_send(k->c, reply_err(k->id, e ? e->message : "no value")); if (e) g_error_free(e); return; }
    char* s = jsc_value_is_string(v) ? jsc_value_to_string(v) : nullptr;
    string text = s ? s : "null";
    g_free(s);
    g_object_unref(v);
    J chk;
    hook_send(k->c, dn::parse(text, chk) ? reply_ok(k->id, text) : reply_err(k->id, "not JSON: " + printable(text, 80)));
}
static void hook_snap_done(GObject* src, GAsyncResult* res, gpointer p) {
    std::unique_ptr<HookCall> k((HookCall*)p);
    GError* e = nullptr;
    GdkTexture* t = webkit_web_view_get_snapshot_finish(WEBKIT_WEB_VIEW(src), res, &e);
    if (!t) { hook_send(k->c, reply_err(k->id, e ? e->message : "no snapshot")); if (e) g_error_free(e); return; }
    bool ok = gdk_texture_save_to_png(t, k->path.c_str());
    J r = J::obj(); r.set("w", gdk_texture_get_width(t)); r.set("h", gdk_texture_get_height(t)); r.set("saved", ok);
    g_object_unref(t);
    hook_send(k->c, reply_ok(k->id, dn::dump(r)));
}
static unsigned long x11_id_of(GtkWindow* w) {   // a window's X11 id under X11, else 0 (looked up: no X11 header here)
    typedef unsigned long (*XidFn)(GdkSurface*);
    static XidFn fn = (XidFn)dlsym(RTLD_DEFAULT, "gdk_x11_surface_get_xid");
    GdkSurface* s = w ? gtk_native_get_surface(GTK_NATIVE(w)) : nullptr;
    if (!fn || !s || strcmp(G_OBJECT_TYPE_NAME(s), "GdkX11Toplevel") != 0) return 0;
    return fn(s);
}
static J window_of(GtkWindow* w, WebKitWebView* v) {   // a window's state as the suite reads it
    J r = J::obj();
    GdkSurface* s = w ? gtk_native_get_surface(GTK_NATIVE(w)) : nullptr;
    r.set("visible", w && gtk_widget_get_visible(GTK_WIDGET(w)));
    r.set("mapped", w && gtk_widget_get_mapped(GTK_WIDGET(w)));
    r.set("active", w && gtk_window_is_active(w));
    r.set("w", w ? gtk_widget_get_width(GTK_WIDGET(w)) : 0);
    r.set("h", w ? gtk_widget_get_height(GTK_WIDGET(w)) : 0);
    r.set("surface_w", s ? gdk_surface_get_width(s) : 0);
    r.set("surface_h", s ? gdk_surface_get_height(s) : 0);
    double tx = 0, ty = 0;
    if (s) gtk_native_get_surface_transform(GTK_NATIVE(w), &tx, &ty);
    J sh = J::arr(); sh.a.push_back(J(tx)); sh.a.push_back(J(ty)); r.set("shadow", sh);
    r.set("csd", w && gtk_widget_has_css_class(GTK_WIDGET(w), "csd"));
    r.set("solid_csd", w && gtk_widget_has_css_class(GTK_WIDGET(w), "solid-csd"));
    GtkWidget* tb = w ? gtk_window_get_titlebar(w) : nullptr;
    r.set("titlebar_h", tb ? gtk_widget_get_height(tb) : -1);
    r.set("view_w", v ? gtk_widget_get_width(GTK_WIDGET(v)) : 0);
    r.set("view_h", v ? gtk_widget_get_height(GTK_WIDGET(v)) : 0);
    r.set("xid", (double)x11_id_of(w));
    const char* u = v ? webkit_web_view_get_uri(v) : nullptr;
    r.set("uri", u ? u : "");
    return r;
}
static void hook_line(const std::shared_ptr<HookConn>& c, const string& line) {
    J m;
    if (!dn::parse(line, m) || !m.is_obj() || !m.get("id") || !m.get("id")->is_num()) { hook_send(c, reply_err(-1, "bad request")); return; }
    double id = m.num("id");
    if (const J* js = m.get("js")) {
        WebKitWebView* v = m.str("view") == "fly" ? g_fly_view : g_view;   // the flyout's page, or the main one
        if (!js->is_str() || !v) { hook_send(c, reply_err(id, "no page")); return; }
        string body = "const __r = await (async () => {\n" + js->s + "\n})();\nreturn __r === undefined ? \"null\" : JSON.stringify(__r);";
        webkit_web_view_call_async_javascript_function(v, body.c_str(), (gssize)body.size(), nullptr, nullptr, nullptr, nullptr, hook_js_done, new HookCall{c, id, ""});
        return;
    }
    string what = m.str("do");
    if (what == "fly") {                      // the flyout and the icon (80.2, 80.3)
        J r = window_of(g_fly, g_fly_view);
        r.set("made", g_fly_made); r.set("ready", g_fly_ready); r.set("opens", g_fly_opens); r.set("closes", g_fly_closes);
        r.set("why", g_fly_why); r.set("routed", g_fly_routed); r.set("x", g_fly_x); r.set("y", g_fly_y);
        r.set("popup", g_fly && gtk_widget_has_css_class(GTK_WIDGET(g_fly), "popup"));
        J t = J::obj();
        t.set("name", g_sni_name); t.set("owned", g_sni_owned); t.set("watcher", g_sni_watcher); t.set("registered", g_sni_registered);
        t.set("host", g_sni_host); t.set("icon", g_tray_icon); t.set("why", g_tray_why); t.set("activates", g_sni_activates);
        t.set("menus", g_sni_menus); t.set("tokens", g_sni_tokens); t.set("bus", g_tray_bus != nullptr);
        r.set("tray", t);
        hook_send(c, reply_ok(id, dn::dump(r)));
        return;
    }
    if (what == "toplevels") {                // every window of the frame: the save window and the print dialog appear here
        J arr = J::arr();
        GList* all = gtk_window_list_toplevels();
        for (GList* l = all; l; l = l->next) {
            GtkWindow* w = GTK_WINDOW(l->data);
            J t = J::obj();
            const char* title = gtk_window_get_title(w);
            t.set("title", title ? title : ""); t.set("type", G_OBJECT_TYPE_NAME(w));
            t.set("visible", gtk_widget_get_visible(GTK_WIDGET(w)) != FALSE); t.set("mapped", gtk_widget_get_mapped(GTK_WIDGET(w)) != FALSE);
            t.set("active", gtk_window_is_active(w) != FALSE); t.set("xid", (double)x11_id_of(w));
            t.set("role", w == g_win ? "main" : w == g_fly ? "fly" : "other");
            arr.a.push_back(t);
        }
        g_list_free(all);
        J r = J::obj(); r.set("windows", arr);
        hook_send(c, reply_ok(id, dn::dump(r)));
        return;
    }
    if (what == "window") {
        J r = window_of(g_win, g_view);
        GdkSurface* s = g_win ? gtk_native_get_surface(GTK_NATIVE(g_win)) : nullptr;
        GdkToplevelState st = s && GDK_IS_TOPLEVEL(s) ? gdk_toplevel_get_state(GDK_TOPLEVEL(s)) : (GdkToplevelState)0;
        r.set("hidden", g_hidden);
        r.set("maximized", g_win && gtk_window_is_maximized(g_win));
        r.set("minimized", (st & GDK_TOPLEVEL_STATE_MINIMIZED) != 0);
        r.set("decorated", g_win && gtk_window_get_decorated(g_win));
        r.set("edges", g_edges[0] && gtk_widget_get_visible(g_edges[0]));
        r.set("gtk_edges", gtk_edges());
        r.set("clip_ours", clip_ours()); r.set("clip_copies", g_clip_copies); r.set("clip_wipes", g_clip_wipes); r.set("marks_answered", g_marks_answered);
        r.set("place_writes", g_place_writes); r.set("on_main", g_on_main);
        r.set("sheet_busy", g_sheet_busy); r.set("save_busy", g_save_busy); r.set("prints", g_prints); r.set("pdfs", g_pdfs);
        r.set("links", g_links_opened);
        r.set("zoom", g_view ? webkit_web_view_get_zoom_level(g_view) : 0.0);
        r.set("menus_refused", g_menus_refused); r.set("prints_refused", g_prints_refused); r.set("perms_refused", g_perms_refused);
        r.set("moves", g_moves); r.set("resizes", g_resizes); r.set("window_menus", g_menus); r.set("max_toggles", g_maxtoggles);
        r.set("presses", g_presses);
        r.set("regions", g_regions_seen); r.set("drag", (int)g_drag.size()); r.set("nodrag", (int)g_nodrag.size());
        r.set("engine", g_es == ES_UP ? "up" : g_es == ES_UPDATE ? "update" : "down");
        r.set("pid", (int)getpid());
        hook_send(c, reply_ok(id, dn::dump(r)));
    } else if (what == "snapshot") {
        string p = m.str("path");
        if (p.empty() || p[0] != '/' || !g_view) { hook_send(c, reply_err(id, "no path")); return; }
        webkit_web_view_get_snapshot(g_view, WEBKIT_SNAPSHOT_REGION_VISIBLE, WEBKIT_SNAPSHOT_OPTIONS_NONE, nullptr, hook_snap_done, new HookCall{c, id, p});
    } else if (what == "ground") {
        GdkRGBA g{}; if (g_view) webkit_web_view_get_background_color(g_view, &g);
        char b[32]; snprintf(b, sizeof b, "#%02X%02X%02X", (int)(g.red * 255 + .5), (int)(g.green * 255 + .5), (int)(g.blue * 255 + .5));
        J r = J::obj(); r.set("view", b);
        r.set("window", g_win && gtk_widget_has_css_class(GTK_WIDGET(g_win), "dn-night") ? "night" : "day");
        r.set("system_dark", g_sys_dark);
        hook_send(c, reply_ok(id, dn::dump(r)));
    } else hook_send(c, reply_err(id, "unknown"));
}
static gboolean hook_readable(gint, GIOCondition, gpointer p) {
    auto c = *(std::shared_ptr<HookConn>*)p;
    char b[1 << 16];
    ssize_t n = recv(c->fd, b, sizeof b, 0);
    if (n < 0 && (errno == EAGAIN || errno == EINTR)) return G_SOURCE_CONTINUE;
    if (n <= 0) { c->io_in = 0; hook_drop(c); return G_SOURCE_REMOVE; }
    c->in.append(b, (size_t)n);
    size_t s = 0, k;
    while ((k = c->in.find('\n', s)) != string::npos) { hook_line(c, c->in.substr(s, k - s)); s = k + 1; }
    c->in.erase(0, s);
    if (c->in.size() > (8u << 20)) { c->io_in = 0; hook_drop(c); return G_SOURCE_REMOVE; }
    return G_SOURCE_CONTINUE;
}
static gboolean hook_accept(gint fd, GIOCondition, gpointer) {
    int cf = accept4(fd, nullptr, nullptr, SOCK_NONBLOCK | SOCK_CLOEXEC);
    if (cf < 0) return G_SOURCE_CONTINUE;
    if (!peer_is_me(cf)) { close(cf); return G_SOURCE_CONTINUE; }
    auto c = std::make_shared<HookConn>();
    c->fd = cf;
    c->io_in = hook_watch(c, (GIOCondition)(G_IO_IN | G_IO_HUP | G_IO_ERR), hook_readable);
    return G_SOURCE_CONTINUE;
}
static void hook_listen() {
    g_hook_fd = listen_in_run("shell-test.sock");
    if (g_hook_fd < 0) { log_line("FAILED", "the test hook cannot listen"); return; }
    g_hook_src = g_unix_fd_add(g_hook_fd, G_IO_IN, hook_accept, nullptr);
    log_line("TEST", "the test hook listens (a test: --test)");
}
static void hook_close() {
    if (g_hook_src) g_source_remove(g_hook_src);
    if (g_hook_fd >= 0) { close(g_hook_fd); unlinkat(g_run_fd, "shell-test.sock", 0); }
    g_hook_fd = -1; g_hook_src = 0;
}
