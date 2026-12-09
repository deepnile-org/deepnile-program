// Help's links (docs/program-spec.md 80.8; section 44): a fixed list only, never an address from the page (HP-I2, W-I1),
// opened by the desktop's own handler: its desktop entry started by GIO without our AppArmor profile (121, round P118),
// else through GtkUriLauncher. Included by dn_shell.cpp after sheet.inc.

static int g_links_opened = 0;

// ---------------------------------------------------------------- 137.4 (round P139): a friend's invite link from outside
// The start the desktop gave the address reads it (dnlink::outside in main) and hands the first frame nine digits over
// the frame's socket (single.inc). Here the first frame shows its window and gives the page {"shell":"link"}; a page
// still loading gets it at its hello_state. Never while the window is the installer's or the removal's.
// 140.5 (round P143): a keyed link's 121 characters go the same way, as "invite". They are a secret (140.6, LK-I12):
// the message and the script that carries it are each built in one buffer that never grows, given to the view here
// (not through to_page, whose copies are not wiped) and wiped. What is held is the reader's own output (digits, or
// a-z and 2-7), so the message is plain ASCII with no byte to escape but its own quotes.
// 142 (round P145): the address link of the Credits place goes the same way, as {"shell":"link","kind":"credits",
// "to":"<40 characters>"}, or {"kind":"credits","bad":true} for one that is not whole. Its address is in no log line
// (CRD-I7). What the frame cannot wipe of a keyed link's message: the copy WebKit makes of the script it is given,
// and the page's own.
static void link_tell() {
    if (!g_link.on || link_due()) return;
    string m; m.reserve(96 + dnlink::INVITE_CHARS);
    m += g_link.credits ? "{\"shell\":\"link\",\"kind\":\"credits\"," : "{\"shell\":\"link\",\"kind\":\"friend\",";
    { char nb[24]; snprintf(nb, sizeof nb, "\"n\":%u,", (unsigned)g_link.n); m += nb; }   // 159: the held link's number, ten digits at most
    if (g_link.bad) m += "\"bad\":true}";
    else if (!g_link.to.empty()) { m += "\"to\":\""; m += g_link.to; m += "\"}"; }
    else if (!g_link.invite.empty()) { m += "\"invite\":\""; m += g_link.invite; m += "\"}"; }
    else { m += "\"code\":\""; m += g_link.code; m += "\"}"; }
    if (g_view) {
        string script; script.reserve(2 * m.size() + 48);   // as to_view's: the frame's word as a JavaScript string
        script += "window.__dnFrame&&window.__dnFrame(\"";
        for (char ch : m) { if (ch == '"' || ch == '\\') script += '\\'; script += ch; }
        script += "\")";
        webkit_web_view_evaluate_javascript(g_view, script.c_str(), (gssize)script.size(), nullptr, nullptr, nullptr, nullptr, nullptr);
        dnlink::wipe(script);
    }
    dnlink::wipe(m);
}
static void link_take(dnlink::Outside kind, const string& code, const string& invite, const string& to, const string& token) {
    bool credits = kind == dnlink::CREDITS || kind == dnlink::CREDITS_BAD;
    if (!frame_mode()) { log_line("REFUSED", string(credits ? "a credits link" : "a friend's link") + " while this window is the installer's or the removal's: dropped"); return; }
    link_hold(kind, code, invite, to);
    log_line("LINK", g_link.credits ? (g_link.bad ? "a credits link that is not whole: the page is told" : "a credits link: its address goes to the page") :
                     g_link.bad ? "a friend's link that is not whole: the page is told" :
                     !g_link.invite.empty() ? "a friend's link (keyed): its invite goes to the page" : "a friend's link: its code goes to the page's field");
    show_window(token);
    link_tell();
}

// ---------------------------------------------------------------- 121 (round P118): a link's program without our profile
static string g_test_links;                 // --test-links gtk|own (with --test only): a test opens its links for real
static string aa_current(const char* p) {   // a /proc attribute's text (its size reads as 0, so read() until its end)
    int fd = open(p, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return "";
    char b[512]; ssize_t n = read(fd, b, sizeof b - 1);
    close(fd);
    string t = n > 0 ? string(b, (size_t)n) : string();
    while (!t.empty() && (t.back() == '\n' || t.back() == '\0' || t.back() == ' ')) t.pop_back();
    return t;
}
// the file the child writes when this frame runs under an AppArmor profile, else "": AppArmor's own attribute folder,
// or on a kernel without it the shared one, but only when its text is AppArmor's ("name (mode)"; SELinux's is not)
static const string& aa_exec_file() {
    static string f = [] {
        string c = aa_current("/proc/self/attr/apparmor/current");
        if (!c.empty()) return c == "unconfined" ? string() : string("/proc/self/attr/apparmor/exec");
        c = aa_current("/proc/self/attr/current");
        bool aa = c.size() > 3 && c.back() == ')' && (c.find(" (enforce)") != string::npos || c.find(" (complain)") != string::npos ||
                                                       c.find(" (unconfined)") != string::npos || c.find(" (kill)") != string::npos);
        return aa ? string("/proc/self/attr/exec") : string();
    }();
    return f;
}
// in the child, after its fork and before its exec (async-signal-safe calls only): its exec runs unconfined
static void drop_profile_on_exec(gpointer file) {
    static const char word[] = "exec unconfined";
    int fd = open((const char*)file, O_WRONLY | O_CLOEXEC);
    if (fd >= 0) { ssize_t r = write(fd, word, sizeof word - 1); (void)r; close(fd); }
}
// the desktop's handler of the address's scheme, when it is a desktop entry, started by GIO with the window's launch
// context; false when there is none (the caller then uses GtkUriLauncher). SAID: the log's words after the link's name
static bool open_own(const string& uri, GtkWindow* parent, string& said) {
    char* scheme = g_uri_parse_scheme(uri.c_str());
    GAppInfo* app = scheme ? g_app_info_get_default_for_uri_scheme(scheme) : nullptr;
    g_free(scheme);
    if (!app || !G_IS_DESKTOP_APP_INFO(app)) { if (app) g_object_unref(app); return false; }
    GdkDisplay* d = parent ? gtk_widget_get_display(GTK_WIDGET(parent)) : gdk_display_get_default();
    GdkAppLaunchContext* ctx = d ? gdk_display_get_app_launch_context(d) : nullptr;
    GList* uris = g_list_append(nullptr, (gpointer)uri.c_str());
    const string& f = aa_exec_file();
    GError* e = nullptr;
    gboolean ok = g_desktop_app_info_launch_uris_as_manager(G_DESKTOP_APP_INFO(app), uris, ctx ? G_APP_LAUNCH_CONTEXT(ctx) : nullptr, G_SPAWN_SEARCH_PATH,
                                                            f.empty() ? nullptr : drop_profile_on_exec, (gpointer)f.c_str(), nullptr, nullptr, &e);
    const char* id = g_app_info_get_id(app);
    said = string("by ") + printable(id ? id : "?", 80) +
           (ok ? (f.empty() ? string() : string(" (its program starts without our profile)")) : " (the desktop could not open it: " + printable(e ? e->message : "?", 120) + ")");
    if (e) g_error_free(e);
    g_list_free(uris);
    if (ctx) g_object_unref(ctx);
    g_object_unref(app);
    return true;
}
static string link_of(const string& what, bool ar) {
    string a = ar ? "ar/" : "";
    if (what == "community") return "https://community.deepnile.org/";
    if (what == "status") return "https://deepnile.net/status/";
    if (what == "guide") return "https://docs.deepnile.org/" + a + "guide/";
    if (what == "guide-sharing") return "https://docs.deepnile.org/" + a + "guide/sharing/";
    if (what == "guide-privacy") return "https://docs.deepnile.org/" + a + "guide/privacy/";
    if (what == "guide-wrong") return "https://docs.deepnile.org/" + a + "guide/when-something-goes-wrong/";
    if (what == "legal") return "https://deepnile.com/" + a + "legal/";
    return "";
}
static void on_launched(GObject* src, GAsyncResult* res, gpointer what) {
    GError* e = nullptr;
    bool ok = gtk_uri_launcher_launch_finish(GTK_URI_LAUNCHER(src), res, &e);
    log_line("OPENED", string((const char*)what) + (ok ? "" : " (the desktop could not open it: " + printable(e ? e->message : "?", 120) + ")"));
    if (e) g_error_free(e);
    g_free(what);
}
// section 83: the system's own pages this frame opens: none on Linux, so Help shows no such button (E.18 (d))
// section 130: and the system itself, as the Mac's frame says it (Help's parts list follows it)
static void links_tell() { to_page("{\"shell\":\"links\",\"system\":[]}"); to_page("{\"shell\":\"platform\",\"os\":\"linux\"}"); }
static void open_fixed(const string& what, bool ar) {
    if (what == "datetime" || what == "driver") {   // Windows' Settings pages (ms-settings:): no address on Linux (named)
        log_line("REFUSED", "a link this system has no address for: " + what);
        return;
    }
    string u = link_of(what, ar);
    if (u.empty()) { log_line("REFUSED", "a link the frame does not know: " + printable(what, 60)); return; }
    g_links_opened++;
    if (g_test && g_test_links.empty()) { log_line("OPENED", what + " " + u + " (a test: nothing opened)"); return; }
    string said;
    if (g_test_links != "gtk") {
        if (open_own(u, g_win, said)) { log_line("OPENED", what + " " + said); return; }
        log_line("OPENED", what + ": no desktop entry for its scheme: the desktop's own way (GtkUriLauncher)");
    }
    GtkUriLauncher* l = gtk_uri_launcher_new(u.c_str());
    gtk_uri_launcher_launch(l, g_win, nullptr, on_launched, g_strdup(what.c_str()));
    g_object_unref(l);
}
