// The web views: one origin served from ui/, and every other address refused (docs/program-spec.md 75 and 80.3; P-I4,
// LX-I1). The main window's view and the flyout's are made the same way, in one web context and network session.
// Included by dn_shell.cpp after regions.inc.

static WebKitWebContext* g_ctx = nullptr;
static WebKitNetworkSession* g_net = nullptr;
static WebKitUserContentManager* g_ucm = nullptr;
static WebKitUserContentFilter* g_filter = nullptr;   // compiled once, kept for the flyout's view (80.3)
static int g_menus_refused = 0, g_prints_refused = 0, g_perms_refused = 0;
static void from_page(const string& text);
static void set_ground(bool dark);
enum { VIEW_MAIN = 0, VIEW_FLY = 1 };
static const char* whose(gpointer role) { return GPOINTER_TO_INT(role) == VIEW_FLY ? " (the flyout)" : ""; }

// ---------------------------------------------------------------- the scheme: deepnile://app/<a file inside ui/>

static const char* type_of(const string& p) {   // a MIME type alone: WebKit takes no parameter here
    static const struct { const char* end; const char* type; } T[] = {
        {".html", "text/html"}, {".js", "text/javascript"}, {".mjs", "text/javascript"},
        {".css", "text/css"}, {".json", "application/json"}, {".svg", "image/svg+xml"}, {".png", "image/png"},
        {".jpg", "image/jpeg"}, {".webp", "image/webp"}, {".gif", "image/gif"}, {".ico", "image/x-icon"}, {".woff2", "font/woff2"},
        {".woff", "font/woff"}, {".ttf", "font/ttf"}, {".otf", "font/otf"}, {".txt", "text/plain"}, {".wasm", "application/wasm"}};
    for (auto& t : T) { size_t n = strlen(t.end); if (p.size() > n && p.compare(p.size() - n, n, t.end) == 0) return t.type; }
    return "application/octet-stream";
}
static void answer(WebKitURISchemeRequest* rq, int status, GBytes* body, const char* type) {
    GInputStream* in = body ? g_memory_input_stream_new_from_bytes(body) : g_memory_input_stream_new();
    WebKitURISchemeResponse* r = webkit_uri_scheme_response_new(in, body ? (gint64)g_bytes_get_size(body) : 0);
    webkit_uri_scheme_response_set_status(r, (guint)status, status == 200 ? "OK" : "Not Found");
    if (type) webkit_uri_scheme_response_set_content_type(r, type);
    SoupMessageHeaders* h = soup_message_headers_new(SOUP_MESSAGE_HEADERS_RESPONSE);
    if (type) soup_message_headers_append(h, "Content-Type", type);   // with headers given, WebKit reads the type from them
    soup_message_headers_append(h, "Cache-Control", "no-store");
    soup_message_headers_append(h, "X-Content-Type-Options", "nosniff");
    webkit_uri_scheme_response_set_http_headers(r, h);          // the response takes the headers
    webkit_uri_scheme_request_finish_with_response(rq, r);
    g_object_unref(r);
    g_object_unref(in);
}
// the file inside ui/ a request names, or "" (LX-I1): one decoding, no empty, "." or ".." part, no backslash or NUL,
// its real path inside the real ui/, a regular file of at most 64 MiB
static string ui_file(const string& uri, string& rel, bool& outside) {
    outside = false;
    if (uri.compare(0, BASE.size(), BASE) != 0) { outside = true; return ""; }
    string path = uri.substr(BASE.size());
    size_t q = path.find_first_of("?#");
    if (q != string::npos) path.resize(q);
    char* dec = g_uri_unescape_string(path.c_str(), nullptr);   // NULL for an escaped NUL
    if (!dec) { outside = true; return ""; }
    rel = dec; g_free(dec);
    if (rel.empty() || rel.find('\\') != string::npos || rel.find('\0') != string::npos) { outside = true; return ""; }
    size_t s = 0;
    while (true) {
        size_t k = rel.find('/', s);
        string part = rel.substr(s, k == string::npos ? string::npos : k - s);
        if (part.empty() || part == "." || part == "..") { outside = true; return ""; }
        if (k == string::npos) break;
        s = k + 1;
    }
    string full = g_ui_real + "/" + rel;
    char b[PATH_MAX + 1];
    if (!realpath(full.c_str(), b)) return "";              // missing
    string real = b;
    if (real.compare(0, g_ui_real.size() + 1, g_ui_real + "/") != 0) { outside = true; return ""; }
    struct stat st;
    if (stat(real.c_str(), &st) != 0 || !S_ISREG(st.st_mode) || st.st_size > (64 << 20)) { outside = true; return ""; }
    return real;
}
static void on_scheme(WebKitURISchemeRequest* rq, gpointer) {
    const char* u = webkit_uri_scheme_request_get_uri(rq);
    string rel; bool outside = false;
    string f = ui_file(u ? u : "", rel, outside);
    if (f.empty()) {
        if (outside) log_line("REFUSED", "a page file outside ui/");
        else log_line("MISSING", printable(rel, 160));
        answer(rq, 404, nullptr, nullptr);
        return;
    }
    gchar* data = nullptr; gsize n = 0;
    if (!g_file_get_contents(f.c_str(), &data, &n, nullptr)) { log_line("MISSING", printable(rel, 160)); answer(rq, 404, nullptr, nullptr); return; }
    GBytes* body = g_bytes_new_take(data, n);
    answer(rq, 200, body, type_of(f));
    g_bytes_unref(body);
}

// ---------------------------------------------------------------- the refusals (P-I4)

static bool allowed_nav(const string& uri) { return uri.compare(0, BASE.size(), BASE) == 0 || uri == "about:blank"; }
static gboolean on_decide(WebKitWebView*, WebKitPolicyDecision* d, WebKitPolicyDecisionType t, gpointer role) {
    if (t == WEBKIT_POLICY_DECISION_TYPE_NEW_WINDOW_ACTION) { webkit_policy_decision_ignore(d); log_line("REFUSED", string("a new window") + whose(role)); return TRUE; }
    if (t == WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION) {
        WebKitNavigationAction* a = webkit_navigation_policy_decision_get_navigation_action(WEBKIT_NAVIGATION_POLICY_DECISION(d));
        WebKitURIRequest* r = webkit_navigation_action_get_request(a);
        const char* u = r ? webkit_uri_request_get_uri(r) : nullptr;
        if (!allowed_nav(u ? u : "")) { webkit_policy_decision_ignore(d); log_line("REFUSED", string("a navigation away from the program's pages") + whose(role)); return TRUE; }
        return FALSE;
    }
    if (t == WEBKIT_POLICY_DECISION_TYPE_RESPONSE) {
        WebKitResponsePolicyDecision* rd = WEBKIT_RESPONSE_POLICY_DECISION(d);
        if (!webkit_response_policy_decision_is_mime_type_supported(rd)) { webkit_policy_decision_ignore(d); log_line("REFUSED", string("a download") + whose(role)); return TRUE; }
    }
    return FALSE;
}
static GtkWidget* on_create(WebKitWebView*, WebKitNavigationAction*, gpointer role) { log_line("REFUSED", string("a new window") + whose(role)); return nullptr; }
static void on_download(WebKitNetworkSession*, WebKitDownload* dl, gpointer) { webkit_download_cancel(dl); log_line("REFUSED", "a download"); }
static gboolean on_permission(WebKitWebView*, WebKitPermissionRequest* r, gpointer role) {
    g_perms_refused++;
    webkit_permission_request_deny(r);
    log_line("REFUSED", string("a permission: ") + G_OBJECT_TYPE_NAME(r) + whose(role));
    return TRUE;
}
static gboolean on_context_menu(WebKitWebView*, WebKitContextMenu*, WebKitHitTestResult*, gpointer) { g_menus_refused++; return TRUE; }
static gboolean on_print(WebKitWebView*, WebKitPrintOperation*, gpointer role) {   // window.print(): the sheet's print is the frame's (80.6)
    g_prints_refused++;
    log_line("REFUSED", string("a print the page asked (window.print): the recovery sheet's print is the frame's") + whose(role));
    return TRUE;
}
static gboolean on_auth(WebKitWebView*, WebKitAuthenticationRequest* r, gpointer) { webkit_authentication_request_cancel(r); return TRUE; }
static void on_zoom(GObject* v, GParamSpec*, gpointer) {
    WebKitWebView* w = WEBKIT_WEB_VIEW(v);
    if (webkit_web_view_get_zoom_level(w) != 1.0) webkit_web_view_set_zoom_level(w, 1.0);
}

// ---------------------------------------------------------------- the main page's messages, its loads, its process

static void on_message(WebKitUserContentManager*, JSCValue* v, gpointer) {
    const char* u = g_view ? webkit_web_view_get_uri(g_view) : nullptr;
    if (!u || string(u).compare(0, BASE.size(), BASE) != 0) return;     // only the program's own pages speak to the frame
    if (!jsc_value_is_string(v)) return;
    char* s = jsc_value_to_string(v);
    if (s) { from_page(s); g_free(s); }
}
static gboolean on_load_failed(WebKitWebView*, WebKitLoadEvent, gchar* uri, GError* e, gpointer) {
    if (!g_error_matches(e, WEBKIT_NETWORK_ERROR, WEBKIT_NETWORK_ERROR_CANCELLED) && !g_error_matches(e, WEBKIT_POLICY_ERROR, WEBKIT_POLICY_ERROR_FRAME_LOAD_INTERRUPTED_BY_POLICY_CHANGE))
        log_line("WEBVIEW", "the page could not be loaded: " + printable(e ? e->message : "?", 160) + (uri && allowed_nav(uri) ? "" : " (not the program's)"));
    return TRUE;                               // no error page of the browser's
}
static void tray_tell();
static void place_page(const char* uri);
static void on_load(WebKitWebView*, WebKitLoadEvent e, gpointer) {
    // the next page says where its bar is; it is the main one only once its load is committed (at the start WebKit
    // still names the page being left: the first run's own size was kept as the main window's in P67's first run)
    if (e == WEBKIT_LOAD_STARTED) { regions_clear(); place_page(nullptr); return; }
    if (e == WEBKIT_LOAD_COMMITTED) { place_page(g_view ? webkit_web_view_get_uri(g_view) : nullptr); return; }
    if (e != WEBKIT_LOAD_FINISHED) return;
    place_loaded();                           // the kept maximized state on X11 (80.9)
    if (!g_shown) {
        g_shown = true;
        if (g_hidden) log_line("READY", "the page loaded, hidden, " + std::to_string(mono_ms() - g_t0) + " ms after the start");
        else log_line("SHOWN", std::to_string(mono_ms() - g_t0) + " ms after the start");
    }
    tell_state();
    tell_window();
    tray_tell();
}
static void load_page();
static void on_web_process(WebKitWebView*, WebKitWebProcessTerminationReason r, gpointer) {
    if (r == WEBKIT_WEB_PROCESS_TERMINATED_BY_API) return;          // the frame's own close
    int code = r == WEBKIT_WEB_PROCESS_CRASHED ? 1 : 2;
    log_line("WEBVIEW", string("the page's process ended (") + (code == 1 ? "crashed" : "over its memory") + "): the page loaded again");
    J n = J::obj(); n.set("kind", "frame.webview"); n.set("code", (double)code); frame_note(n);
    load_page();
}

// a setting by its name, when this WebKitGTK has it (an unknown name would stop g_object_set's whole list)
static void setting(WebKitSettings* s, const char* name, gboolean v) {
    if (g_object_class_find_property(G_OBJECT_GET_CLASS(s), name)) g_object_set(s, name, v, nullptr);
}
// one view with every refusal of 75, in the frame's one web context; its loads, its messages and its process are the
// caller's (the main window's here, the flyout's in flyout.inc)
static WebKitWebView* new_view(WebKitUserContentManager* ucm, int role) {
    WebKitSettings* s = webkit_settings_new();
    setting(s, "enable-developer-extras", FALSE);              // always: the suite uses its hook, not the inspector
    setting(s, "javascript-can-open-windows-automatically", TRUE);   // so every window asked reaches the policy, refused and logged
    setting(s, "javascript-can-access-clipboard", FALSE);
    setting(s, "enable-webrtc", FALSE);                        // it would tell the computer's addresses
    setting(s, "enable-media-stream", FALSE);
    setting(s, "enable-webgl", FALSE);
    setting(s, "enable-media", FALSE);
    setting(s, "enable-mediasource", FALSE);
    setting(s, "enable-encrypted-media", FALSE);
    setting(s, "enable-back-forward-navigation-gestures", FALSE);
    setting(s, "enable-site-specific-quirks", FALSE);
    setting(s, "enable-page-cache", FALSE);
    setting(s, "enable-spatial-navigation", FALSE);
    setting(s, "enable-caret-browsing", FALSE);
    setting(s, "allow-file-access-from-file-urls", FALSE);
    setting(s, "allow-universal-access-from-file-urls", FALSE);
    setting(s, "allow-top-navigation-to-data-urls", FALSE);
    setting(s, "enable-html5-local-storage", TRUE);
    setting(s, "print-backgrounds", TRUE);                     // the sheet's boxes and its day colours (32)
    setting(s, "enable-write-console-messages-to-stdout", g_test ? TRUE : FALSE);
    WebKitWebView* v = WEBKIT_WEB_VIEW(g_object_new(WEBKIT_TYPE_WEB_VIEW, "web-context", g_ctx, "network-session", g_net,
                                                    "user-content-manager", ucm, "settings", s, nullptr));
    g_object_unref(s);
    if (!v) return nullptr;
    gpointer r = GINT_TO_POINTER(role);
    gtk_widget_set_hexpand(GTK_WIDGET(v), TRUE);
    gtk_widget_set_vexpand(GTK_WIDGET(v), TRUE);
    g_signal_connect(v, "decide-policy", G_CALLBACK(on_decide), r);
    g_signal_connect(v, "create", G_CALLBACK(on_create), r);
    g_signal_connect(v, "permission-request", G_CALLBACK(on_permission), r);
    g_signal_connect(v, "context-menu", G_CALLBACK(on_context_menu), r);
    g_signal_connect(v, "print", G_CALLBACK(on_print), r);
    g_signal_connect(v, "authenticate", G_CALLBACK(on_auth), r);
    g_signal_connect(v, "notify::zoom-level", G_CALLBACK(on_zoom), r);
    return v;
}
static bool make_view() {
    g_ctx = webkit_web_context_new();
    webkit_web_context_set_cache_model(g_ctx, WEBKIT_CACHE_MODEL_DOCUMENT_VIEWER);
    webkit_web_context_register_uri_scheme(g_ctx, SCHEME, on_scheme, nullptr, nullptr);
    webkit_security_manager_register_uri_scheme_as_secure(webkit_web_context_get_security_manager(g_ctx), SCHEME);
    string wv = g_data + "/webview";
    make_dirs(wv + "/data", 0700); make_dirs(wv + "/cache", 0700);
    g_net = webkit_network_session_new((wv + "/data").c_str(), (wv + "/cache").c_str());
    g_signal_connect(g_net, "download-started", G_CALLBACK(on_download), nullptr);
    g_ucm = webkit_user_content_manager_new();
    if (!webkit_user_content_manager_register_script_message_handler(g_ucm, "dn", nullptr)) return false;
    g_signal_connect(g_ucm, "script-message-received::dn", G_CALLBACK(on_message), nullptr);
    // the recovery sheet as WebKitGTK prints it (80.6): a printed page is whole CSS pixels (A4: 1122) and the sheet is
    // 297 mm (1122.5), so its last half pixel made a blank second page; and Cairo's PDF gives a ligature's glyph no text
    // ("offline" read back "o ine"). Printed a pixel short, without the common ligatures where the text is Latin (the
    // words always; Arabic's shaping untouched). The frame's sheet only: the shared page is as Windows prints it.
    WebKitUserStyleSheet* ps = webkit_user_style_sheet_new(
        "@media print { #sheet-page { height: calc(297mm - 1px) !important; } "
        ":root:not([lang=\"ar\"]) #sheet-page, #sheet-page .s-words { font-variant-ligatures: no-common-ligatures !important; } }",
        WEBKIT_USER_CONTENT_INJECT_TOP_FRAME, WEBKIT_USER_STYLE_LEVEL_AUTHOR, nullptr, nullptr);
    webkit_user_content_manager_add_style_sheet(g_ucm, ps);
    webkit_user_style_sheet_unref(ps);
    g_view = new_view(g_ucm, VIEW_MAIN);
    if (!g_view) return false;
    g_signal_connect(g_view, "load-failed", G_CALLBACK(on_load_failed), nullptr);
    g_signal_connect(g_view, "load-changed", G_CALLBACK(on_load), nullptr);
    g_signal_connect(g_view, "web-process-terminated", G_CALLBACK(on_web_process), nullptr);
    return true;
}

// ---------------------------------------------------------------- the content filter, then the page

// every load whose address starts so is blocked, of every kind (the second of P-I4's three layers)
static const char* FILTER_RULES =
    "[{\"trigger\":{\"url-filter\":\"^https?:\"},\"action\":{\"type\":\"block\"}},"
    "{\"trigger\":{\"url-filter\":\"^wss?:\"},\"action\":{\"type\":\"block\"}},"
    "{\"trigger\":{\"url-filter\":\"^ftp:\"},\"action\":{\"type\":\"block\"}},"
    "{\"trigger\":{\"url-filter\":\"^file:\"},\"action\":{\"type\":\"block\"}}]";
static WebKitUserContentFilterStore* g_fstore = nullptr;
static bool g_filter_retry = false;
static void fly_filter_ready();
static void load_page() { if (g_view) webkit_web_view_load_uri(g_view, (BASE + g_page).c_str()); }
static void filter_save(const string& dir);
static void on_filter(GObject* src, GAsyncResult* res, gpointer) {
    GError* e = nullptr;
    WebKitUserContentFilter* f = webkit_user_content_filter_store_save_finish(WEBKIT_USER_CONTENT_FILTER_STORE(src), res, &e);
    if (!f) {
        string why = printable(e ? e->message : "?", 160);
        if (e) g_error_free(e);
        if (!g_filter_retry) {                 // compiled again in a fresh temporary folder
            g_filter_retry = true;
            gchar* tmp = g_dir_make_tmp("deepnile-filter-XXXXXX", nullptr);
            if (tmp) { log_line("WEBVIEW", "the content filter could not be compiled in the data folder (" + why + "): again in a temporary one"); filter_save(tmp); g_free(tmp); return; }
        }
        log_line("FAILED", "the content filter could not be made: no page without it (" + why + ")");
        g_exit = 3; quit_frame("the frame ended: no content filter");
        return;
    }
    webkit_user_content_manager_add_filter(g_ucm, f);
    g_filter = f;                              // kept: the flyout's view gets the same one
    log_line("PHASE", "the content filter " + std::to_string(mono_ms() - g_t0) + " ms after the start");
    load_page();
    fly_filter_ready();
}
static void filter_save(const string& dir) {
    if (g_fstore) g_object_unref(g_fstore);
    g_fstore = webkit_user_content_filter_store_new(dir.c_str());
    GBytes* b = g_bytes_new_static(FILTER_RULES, strlen(FILTER_RULES));
    webkit_user_content_filter_store_save(g_fstore, "deepnile-block", b, nullptr, on_filter, nullptr);
    g_bytes_unref(b);
}
static void filter_then_load() {
    string d = g_data + "/webview/filters";
    make_dirs(d, 0700);
    filter_save(d);
}
