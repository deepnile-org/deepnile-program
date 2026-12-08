// The icon beside the clock (docs/program-spec.md 80.2; section 39): a StatusNotifierItem over GDBus, registered with
// org.kde.StatusNotifierWatcher, only while the frame runs in the background (LX-I8) and only on a session bus that was
// already there (LX-I7: never autolaunched, nothing activated). Its icon is the approved one as ARGB pixmaps (icons.h,
// never redrawn); Activate and ContextMenu open our own flyout. Its Menu is a short DBusMenu of three of the flyout's
// actions, for the panels that show an item only with one (106: Ubuntu's AppIndicator extension; F-I1 as amended),
// and the icon counts only while the watcher keeps the item (TM-I2). Its fourth line, the pause or the share again,
// follows the share state the frame watches on its own (122; TM-I1, PM-I1). Included by dn_shell.cpp after flyout.inc.
#include "icons.h"

static const char* SNI_XML =
    "<node><interface name='org.kde.StatusNotifierItem'>"
    "<property name='Category' type='s' access='read'/><property name='Id' type='s' access='read'/>"
    "<property name='Title' type='s' access='read'/><property name='Status' type='s' access='read'/>"
    "<property name='WindowId' type='i' access='read'/><property name='IconName' type='s' access='read'/>"
    "<property name='IconPixmap' type='a(iiay)' access='read'/><property name='OverlayIconName' type='s' access='read'/>"
    "<property name='OverlayIconPixmap' type='a(iiay)' access='read'/><property name='AttentionIconName' type='s' access='read'/>"
    "<property name='AttentionIconPixmap' type='a(iiay)' access='read'/><property name='AttentionMovieName' type='s' access='read'/>"
    "<property name='ToolTip' type='(sa(iiay)ss)' access='read'/><property name='ItemIsMenu' type='b' access='read'/>"
    "<property name='Menu' type='o' access='read'/>"
    "<method name='ContextMenu'><arg name='x' type='i' direction='in'/><arg name='y' type='i' direction='in'/></method>"
    "<method name='Activate'><arg name='x' type='i' direction='in'/><arg name='y' type='i' direction='in'/></method>"
    "<method name='SecondaryActivate'><arg name='x' type='i' direction='in'/><arg name='y' type='i' direction='in'/></method>"
    "<method name='Scroll'><arg name='delta' type='i' direction='in'/><arg name='orientation' type='s' direction='in'/></method>"
    "<method name='ProvideXdgActivationToken'><arg name='token' type='s' direction='in'/></method>"
    "<signal name='NewTitle'/><signal name='NewIcon'/><signal name='NewAttentionIcon'/><signal name='NewOverlayIcon'/>"
    "<signal name='NewToolTip'/><signal name='NewStatus'><arg name='status' type='s'/></signal>"
    "</interface></node>";
static const char* WATCHER = "org.kde.StatusNotifierWatcher";
static const char* WATCHER_PATH = "/StatusNotifierWatcher";

static GDBusConnection* g_tray_bus = nullptr;
static GDBusNodeInfo* g_sni_info = nullptr;
static GCancellable* g_sni_cancel = nullptr;
static guint g_sni_obj = 0, g_sni_own = 0, g_sni_watch = 0, g_sni_sub_on = 0, g_sni_sub_off = 0;
static string g_sni_name;
static bool g_sni_owned = false, g_sni_watcher = false, g_sni_registered = false, g_sni_host = false, g_sni_seen = false;
static int g_tray_icon = -1;                 // -1 not said yet, 0 no icon, 1 the icon beside the clock
static string g_tray_why;
static GVariant* g_pixmaps = nullptr;
static int g_sni_activates = 0, g_sni_menus = 0, g_sni_others = 0, g_sni_tokens = 0;

static void tray_tell() {                    // the page told, in the background only (a frame started by hand says nothing)
    if (!g_background || g_tray_icon < 0) return;
    J m = J::obj(); m.set("shell", "tray"); m.set("icon", g_tray_icon == 1);
    to_page(dn::dump(m));
}
static void tray_set(bool icon, const string& why) {
    if ((icon ? 1 : 0) == g_tray_icon && why == g_tray_why) return;
    g_tray_icon = icon ? 1 : 0;
    g_tray_why = why;
    log_line("TRAY", why);
    tray_tell();
}
static void tray_update() {
    if (!g_sni_watcher) tray_set(false, "no icon: no watcher (a desktop with no place for icons)");
    else if (!g_sni_registered) return;      // the registration's own answer says
    else if (!g_sni_host) tray_set(false, "no icon: the watcher has no host");
    else tray_set(true, "the icon is beside the clock (the watcher took it; a host is there)");
}

// the approved icon at 16 to 64 px: PNGs decoded by GDK, read as ARGB32 in network byte order, not premultiplied
static GVariant* pixmaps() {
    if (!g_pixmaps) {
        GVariantBuilder b;
        g_variant_builder_init(&b, G_VARIANT_TYPE("a(iiay)"));
        for (const DnIcon& ic : DN_ICONS) {
            GBytes* png = g_bytes_new_static(ic.data, ic.len);
            GdkTexture* t = gdk_texture_new_from_bytes(png, nullptr);
            g_bytes_unref(png);
            if (!t) continue;
            int w = gdk_texture_get_width(t), h = gdk_texture_get_height(t);
            GdkTextureDownloader* d = gdk_texture_downloader_new(t);
            gdk_texture_downloader_set_format(d, GDK_MEMORY_A8R8G8B8);
            gsize stride = 0;
            GBytes* px = gdk_texture_downloader_download_bytes(d, &stride);
            gdk_texture_downloader_free(d);
            g_object_unref(t);
            const guint8* src = (const guint8*)g_bytes_get_data(px, nullptr);
            std::vector<guint8> rows((size_t)w * h * 4);
            for (int y = 0; y < h; y++) memcpy(&rows[(size_t)y * w * 4], src + (size_t)y * stride, (size_t)w * 4);
            g_bytes_unref(px);
            g_variant_builder_add(&b, "(ii@ay)", w, h, g_variant_new_fixed_array(G_VARIANT_TYPE_BYTE, rows.data(), rows.size(), 1));
        }
        g_pixmaps = g_variant_ref_sink(g_variant_builder_end(&b));
    }
    return g_variant_ref(g_pixmaps);
}
static GVariant* no_pixmaps() { return g_variant_new_array(G_VARIANT_TYPE("(iiay)"), nullptr, 0); }

static GVariant* sni_get(GDBusConnection*, const gchar*, const gchar*, const gchar*, const gchar* p, GError**, gpointer) {
    if (!strcmp(p, "Category")) return g_variant_new_string("ApplicationStatus");
    if (!strcmp(p, "Id")) return g_variant_new_string("deepnile");
    if (!strcmp(p, "Title")) return g_variant_new_string("DeepNile");
    if (!strcmp(p, "Status")) return g_variant_new_string("Active");
    if (!strcmp(p, "WindowId")) return g_variant_new_int32(0);
    if (!strcmp(p, "IconPixmap")) return pixmaps();
    if (!strcmp(p, "OverlayIconPixmap") || !strcmp(p, "AttentionIconPixmap")) return no_pixmaps();
    if (!strcmp(p, "IconName") || !strcmp(p, "OverlayIconName") || !strcmp(p, "AttentionIconName") || !strcmp(p, "AttentionMovieName")) return g_variant_new_string("");
    if (!strcmp(p, "ToolTip")) return g_variant_new("(s@a(iiay)ss)", "", no_pixmaps(), "DeepNile", "");
    if (!strcmp(p, "ItemIsMenu")) return g_variant_new_boolean(FALSE);
    if (!strcmp(p, "Menu")) return g_variant_new_object_path("/MenuBar");   // 106: the panels that need a menu
    return nullptr;
}
static void sni_call(GDBusConnection*, const gchar*, const gchar*, const gchar*, const gchar* method, GVariant* p, GDBusMethodInvocation* inv, gpointer) {
    if (!strcmp(method, "Activate") || !strcmp(method, "ContextMenu")) {   // our flyout, never a system menu (F-I1)
        gint x = 0, y = 0;
        g_variant_get(p, "(ii)", &x, &y);
        if (method[0] == 'A') g_sni_activates++; else g_sni_menus++;
        fly_toggle(x, y);
    } else if (!strcmp(method, "ProvideXdgActivationToken")) {
        const gchar* t = nullptr;
        g_variant_get(p, "(&s)", &t);
        bool ok = t && *t && strlen(t) <= 256;
        for (const char* c = t; ok && *c; c++) if (*c < 0x21 || *c > 0x7e) ok = false;
        if (ok) { g_act_token = t; g_sni_tokens++; }
    } else {                                 // SecondaryActivate, Scroll: nothing (39 has no such gesture)
        if (!g_sni_others++) log_line("TRAY", string("the icon's ") + method + ": nothing (logged once)");
    }
    g_dbus_method_invocation_return_value(inv, nullptr);
}
static const GDBusInterfaceVTable SNI_VTABLE = {sni_call, sni_get, nullptr, {nullptr}};

static void on_host_read(GObject* src, GAsyncResult* res, gpointer) {
    GVariant* r = g_dbus_connection_call_finish(G_DBUS_CONNECTION(src), res, nullptr);
    bool host = false;
    if (r) {
        GVariant* v = nullptr;
        g_variant_get(r, "(v)", &v);
        if (v && g_variant_is_of_type(v, G_VARIANT_TYPE_BOOLEAN)) host = g_variant_get_boolean(v);
        if (v) g_variant_unref(v);
        g_variant_unref(r);
    }
    g_sni_host = host;
    tray_update();
}
static void host_read() {
    if (!g_tray_bus) return;
    g_dbus_connection_call(g_tray_bus, WATCHER, WATCHER_PATH, "org.freedesktop.DBus.Properties", "Get",
                           g_variant_new("(ss)", WATCHER, "IsStatusNotifierHostRegistered"), G_VARIANT_TYPE("(v)"),
                           G_DBUS_CALL_FLAGS_NO_AUTO_START, 3000, g_sni_cancel, on_host_read, nullptr);
}
static void on_host_signal(GDBusConnection*, const gchar*, const gchar*, const gchar*, const gchar* sig, GVariant*, gpointer) {
    if (!strcmp(sig, "StatusNotifierHostRegistered")) { g_sni_host = true; tray_update(); }
    else host_read();                         // a host went: another may be there still
}
// ---------------------------------------------------------------- the icon's menu for panels that need one (106)
// Ubuntu's AppIndicator extension shows an item only with an Id and a DBusMenu path, opens that menu on a left click and
// calls Activate on a double click (P103c's third run). Three of the flyout's own actions, and (122) a pause line that
// follows the share state read from the engine on the current channel: none while it is not known (TM-I1, PM-I1).
static const char* MENU_XML =
    "<node><interface name='com.canonical.dbusmenu'>"
    "<property name='Version' type='u' access='read'/><property name='TextDirection' type='s' access='read'/>"
    "<property name='Status' type='s' access='read'/><property name='IconThemePath' type='as' access='read'/>"
    "<method name='GetLayout'><arg type='i' name='parentId' direction='in'/><arg type='i' name='recursionDepth' direction='in'/>"
    "<arg type='as' name='propertyNames' direction='in'/><arg type='u' name='revision' direction='out'/>"
    "<arg type='(ia{sv}av)' name='layout' direction='out'/></method>"
    "<method name='GetGroupProperties'><arg type='ai' name='ids' direction='in'/><arg type='as' name='propertyNames' direction='in'/>"
    "<arg type='a(ia{sv})' name='properties' direction='out'/></method>"
    "<method name='GetProperty'><arg type='i' name='id' direction='in'/><arg type='s' name='name' direction='in'/>"
    "<arg type='v' name='value' direction='out'/></method>"
    "<method name='Event'><arg type='i' name='id' direction='in'/><arg type='s' name='eventId' direction='in'/>"
    "<arg type='v' name='data' direction='in'/><arg type='u' name='timestamp' direction='in'/></method>"
    "<method name='EventGroup'><arg type='a(isvu)' name='events' direction='in'/><arg type='ai' name='idErrors' direction='out'/></method>"
    "<method name='AboutToShow'><arg type='i' name='id' direction='in'/><arg type='b' name='needUpdate' direction='out'/></method>"
    "<method name='AboutToShowGroup'><arg type='ai' name='ids' direction='in'/><arg type='ai' name='updatesNeeded' direction='out'/>"
    "<arg type='ai' name='idErrors' direction='out'/></method>"
    "<signal name='ItemsPropertiesUpdated'><arg type='a(ia{sv})' name='updatedProps'/><arg type='a(ias)' name='removedProps'/></signal>"
    "<signal name='LayoutUpdated'><arg type='u' name='revision'/><arg type='i' name='parent'/></signal>"
    "<signal name='ItemActivationRequested'><arg type='i' name='id'/><arg type='u' name='timestamp'/></signal>"
    "</interface></node>";
static const char* MENU_PATH = "/MenuBar";
static GDBusNodeInfo* g_menu_info = nullptr;
static guint g_menu_obj = 0;
static int g_menu_events = 0;
static bool sys_lang_ar();                   // sandbox.inc (105.4)
// the program's own language (prefs.language in the engine's settings), else the system's (106.1)
static bool menu_ar() {
    string text;
    J s;
    if (read_small(g_data + "/engine.json", text) && dn::parse(text, s) && s.is_obj())
        if (const J* p = s.get("prefs"))
            if (p->is_obj()) { string l = p->str("language"); if (l == "ar") return true; if (l == "en") return false; }
    return sys_lang_ar();
}
// 122.1: the share state as the frame's own watch read it; unknown at the start, when the channel ends, while refused
enum { SH_UNKNOWN = 0, SH_SHARING = 1, SH_PAUSED = 2 };
static int g_share = SH_UNKNOWN;
static guint32 g_menu_rev = 1;               // 122.2: one more at each change of the state, told by LayoutUpdated
static int g_menu_stale = 0;                 // clicks that came after the state changed (PM-I2)
static bool menu_known(int id) { return id >= 0 && id <= 6; }   // an id of an earlier layout stays known (122.2)
static const char* menu_label(int id, bool ar) {   // the flyout's own words (ty.open, ty.again, ty.quit)
    if (id == 1) return ar ? "افتح DeepNile" : "Open DeepNile";
    if (id == 2) return ar ? "المشاركة…" : "Sharing…";
    if (id == 4) return ar ? "اخرج من DeepNile" : "Quit DeepNile";
    if (id == 5) return ar ? "أوقف المشاركة لمدة ساعة" : "Pause sharing for an hour";
    if (id == 6) return ar ? "شارك من جديد" : "Share again";
    return nullptr;
}
static std::vector<int> menu_kids() {        // the root's children by the state (122.2)
    if (g_share == SH_SHARING) return {1, 2, 5, 3, 4};
    if (g_share == SH_PAUSED) return {1, 2, 6, 3, 4};
    return {1, 2, 3, 4};
}
static void share_state(int st) {            // the main loop only: the watch's word, or the channel's end
    if (st == g_share) return;
    g_share = st;
    g_menu_rev++;
    log_line("SHARE", st == SH_SHARING ? "the menu says: pause for an hour" : st == SH_PAUSED ? "the menu says: share again"
                                       : "the menu says nothing of sharing (the state is not known)");
    if (g_tray_bus && g_menu_obj)            // the protocol's rule: a host that keeps the layout asks again
        g_dbus_connection_emit_signal(g_tray_bus, nullptr, MENU_PATH, "com.canonical.dbusmenu", "LayoutUpdated",
                                      g_variant_new("(ui)", g_menu_rev, 0), nullptr);
}
static bool menu_wants(GVariant* names, const char* n) {   // an empty list of names: all of them
    if (!names || g_variant_n_children(names) == 0) return true;
    for (gsize i = 0; i < g_variant_n_children(names); i++) {
        const gchar* s = nullptr;
        g_variant_get_child(names, i, "&s", &s);
        if (s && !strcmp(s, n)) return true;
    }
    return false;
}
static GVariant* menu_props(int id, GVariant* names, bool ar) {
    GVariantBuilder b;
    g_variant_builder_init(&b, G_VARIANT_TYPE("a{sv}"));
    if (id == 0) {
        if (menu_wants(names, "children-display")) g_variant_builder_add(&b, "{sv}", "children-display", g_variant_new_string("submenu"));
    } else {
        if (id == 3) { if (menu_wants(names, "type")) g_variant_builder_add(&b, "{sv}", "type", g_variant_new_string("separator")); }
        else if (menu_wants(names, "label")) g_variant_builder_add(&b, "{sv}", "label", g_variant_new_string(menu_label(id, ar)));
        if (menu_wants(names, "enabled")) g_variant_builder_add(&b, "{sv}", "enabled", g_variant_new_boolean(TRUE));
        if (menu_wants(names, "visible")) g_variant_builder_add(&b, "{sv}", "visible", g_variant_new_boolean(TRUE));
    }
    return g_variant_builder_end(&b);
}
static GVariant* menu_node(int id, int depth, GVariant* names, bool ar) {   // depth -1: all; 0: the item alone
    GVariantBuilder kids;
    g_variant_builder_init(&kids, G_VARIANT_TYPE("av"));
    if (id == 0 && depth != 0)
        for (int k : menu_kids()) g_variant_builder_add(&kids, "v", menu_node(k, depth < 0 ? -1 : depth - 1, names, ar));
    return g_variant_new("(i@a{sv}@av)", id, menu_props(id, names, ar), g_variant_builder_end(&kids));
}
// 106.2: the flyout's own code, after the host has its answer (Quit ends the frame)
static gboolean menu_act(gpointer p) {
    int id = GPOINTER_TO_INT(p);
    if (id == 1) { log_line("TRAY", "the menu's Open DeepNile"); fly_hide("Open DeepNile"); show_window(""); }
    else if (id == 2) { log_line("TRAY", "the menu's Sharing"); if (!fly_shown()) { g_fly_px = 0; g_fly_py = 0; fly_show(); } }
    else if (id == 4) { log_line("TRAY", "the menu's Quit DeepNile"); quit_all(); }
    else if (id == 5 || id == 6) {           // 122.3: only when the click matches the state as it is now (PM-I2)
        const char* name = id == 5 ? "Pause sharing for an hour" : "Share again";
        if (g_share != (id == 5 ? SH_SHARING : SH_PAUSED) || g_es != ES_UP) {
            g_menu_stale++;
            log_line("TRAY", string("the menu's ") + name + " came after the state changed: nothing done");
            return G_SOURCE_REMOVE;
        }
        J q = J::obj(); q.set("v", 1); q.set("id", SHARE_DO); q.set("op", id == 5 ? "share.pause" : "share.resume");
        J a = J::obj(); if (id == 5) a.set("for_s", 3600);
        q.set("a", a);
        log_line("TRAY", string("the menu's ") + name);
        if (!chan_write(dn::dump(q))) log_line("SHARE", "the menu's request was not written: the channel ended");
    }
    return G_SOURCE_REMOVE;
}
static void menu_event(int id, const char* ev) {
    g_menu_events++;
    if (!strcmp(ev, "clicked") && id >= 1 && id <= 6 && id != 3) g_idle_add(menu_act, GINT_TO_POINTER(id));
}
static void menu_bad_id(GDBusMethodInvocation* inv, int id) {
    g_dbus_method_invocation_return_error(inv, G_DBUS_ERROR, G_DBUS_ERROR_INVALID_ARGS, "no menu item %d", id);
}
static void menu_call(GDBusConnection*, const gchar*, const gchar*, const gchar*, const gchar* method, GVariant* p, GDBusMethodInvocation* inv, gpointer) {
    bool ar = menu_ar();
    if (!strcmp(method, "GetLayout")) {
        gint parent = 0, depth = -1;
        GVariant* names = nullptr;
        g_variant_get(p, "(ii@as)", &parent, &depth, &names);
        if (!menu_known(parent)) { g_variant_unref(names); return menu_bad_id(inv, parent); }
        GVariant* node = menu_node(parent, depth, names, ar);
        g_variant_unref(names);
        return g_dbus_method_invocation_return_value(inv, g_variant_new("(u@(ia{sv}av))", g_menu_rev, node));
    }
    if (!strcmp(method, "GetGroupProperties")) {
        GVariant *ids = nullptr, *names = nullptr;
        g_variant_get(p, "(@ai@as)", &ids, &names);
        GVariantBuilder b;
        g_variant_builder_init(&b, G_VARIANT_TYPE("a(ia{sv})"));
        gsize n = g_variant_n_children(ids);
        std::vector<int> all = menu_kids();   // an empty list: the root and the items of the layout as it is now
        all.insert(all.begin(), 0);
        for (gsize i = 0; i < (n ? n : all.size()); i++) {
            gint id = n ? 0 : all[i];
            if (n) g_variant_get_child(ids, i, "i", &id);
            if (menu_known(id)) g_variant_builder_add(&b, "(i@a{sv})", id, menu_props(id, names, ar));
        }
        g_variant_unref(ids); g_variant_unref(names);
        return g_dbus_method_invocation_return_value(inv, g_variant_new("(@a(ia{sv}))", g_variant_builder_end(&b)));
    }
    if (!strcmp(method, "GetProperty")) {
        gint id = 0; const gchar* name = nullptr;
        g_variant_get(p, "(i&s)", &id, &name);
        if (!menu_known(id)) return menu_bad_id(inv, id);
        GVariant* all = g_variant_ref_sink(menu_props(id, nullptr, ar));
        GVariant* v = g_variant_lookup_value(all, name, nullptr);
        g_variant_unref(all);
        if (!v) return g_dbus_method_invocation_return_error(inv, G_DBUS_ERROR, G_DBUS_ERROR_INVALID_ARGS, "no property %s", name);
        return g_dbus_method_invocation_return_value(inv, g_variant_new("(@v)", g_variant_new_variant(v)));
    }
    if (!strcmp(method, "Event")) {
        gint id = 0; const gchar* ev = nullptr; GVariant* data = nullptr; guint32 ts = 0;
        g_variant_get(p, "(i&s@vu)", &id, &ev, &data, &ts);
        g_variant_unref(data);
        if (!menu_known(id)) return menu_bad_id(inv, id);
        menu_event(id, ev);
        return g_dbus_method_invocation_return_value(inv, nullptr);
    }
    if (!strcmp(method, "EventGroup")) {
        GVariant* evs = g_variant_get_child_value(p, 0);
        GVariantBuilder bad;
        g_variant_builder_init(&bad, G_VARIANT_TYPE("ai"));
        for (gsize i = 0; i < g_variant_n_children(evs); i++) {
            gint id = 0; const gchar* ev = nullptr; GVariant* data = nullptr; guint32 ts = 0;
            g_variant_get_child(evs, i, "(i&s@vu)", &id, &ev, &data, &ts);
            g_variant_unref(data);
            if (menu_known(id)) menu_event(id, ev); else g_variant_builder_add(&bad, "i", id);
        }
        g_variant_unref(evs);
        return g_dbus_method_invocation_return_value(inv, g_variant_new("(@ai)", g_variant_builder_end(&bad)));
    }
    if (!strcmp(method, "AboutToShow")) return g_dbus_method_invocation_return_value(inv, g_variant_new("(b)", FALSE));
    if (!strcmp(method, "AboutToShowGroup")) {
        GVariant* ids = g_variant_get_child_value(p, 0);
        GVariantBuilder none, bad;
        g_variant_builder_init(&none, G_VARIANT_TYPE("ai"));
        g_variant_builder_init(&bad, G_VARIANT_TYPE("ai"));
        for (gsize i = 0; i < g_variant_n_children(ids); i++) {
            gint id = 0;
            g_variant_get_child(ids, i, "i", &id);
            if (!menu_known(id)) g_variant_builder_add(&bad, "i", id);
        }
        g_variant_unref(ids);
        return g_dbus_method_invocation_return_value(inv, g_variant_new("(@ai@ai)", g_variant_builder_end(&none), g_variant_builder_end(&bad)));
    }
    g_dbus_method_invocation_return_error(inv, G_DBUS_ERROR, G_DBUS_ERROR_UNKNOWN_METHOD, "no method %s", method);
}
static GVariant* menu_get(GDBusConnection*, const gchar*, const gchar*, const gchar*, const gchar* p, GError**, gpointer) {
    if (!strcmp(p, "Version")) return g_variant_new_uint32(3);
    if (!strcmp(p, "TextDirection")) return g_variant_new_string(menu_ar() ? "rtl" : "ltr");
    if (!strcmp(p, "Status")) return g_variant_new_string("normal");
    if (!strcmp(p, "IconThemePath")) return g_variant_new_strv(nullptr, 0);
    return nullptr;
}
static const GDBusInterfaceVTable MENU_VTABLE = {menu_call, menu_get, nullptr, {nullptr}};

// 106.3: the icon counts only while the watcher keeps our item. An id names it when it is our well-known or unique
// name, alone or followed by '@' (Ubuntu's watcher) or '/' (KDE's) and a path.
static bool sni_names_us(const string& id) {
    const char* u = g_tray_bus ? g_dbus_connection_get_unique_name(g_tray_bus) : nullptr;
    for (const string& n : {g_sni_name, string(u ? u : "")}) {
        if (n.empty()) continue;
        if (id == n) return true;
        if (id.size() > n.size() && id.compare(0, n.size(), n) == 0 && (id[n.size()] == '@' || id[n.size()] == '/')) return true;
    }
    return false;
}
static bool g_sni_dropped = false;
static void on_item_signal(GDBusConnection*, const gchar*, const gchar*, const gchar*, const gchar* sig, GVariant* p, gpointer) {
    if (!g_variant_is_of_type(p, G_VARIANT_TYPE("(s)"))) return;
    const gchar* id = nullptr;
    g_variant_get(p, "(&s)", &id);
    if (!id || !sni_names_us(id)) return;
    if (!strcmp(sig, "StatusNotifierItemUnregistered")) {
        if (!g_sni_registered) return;
        g_sni_registered = false;
        g_sni_dropped = true;                 // not registered again until the watcher goes and comes back: no loop
        tray_set(false, "no icon: the watcher dropped it");
    } else if (g_sni_dropped) {               // a watcher that took it late
        g_sni_dropped = false;
        g_sni_registered = true;
        host_read();
    }
}
static guint g_sni_sub_unreg = 0, g_sni_sub_reg = 0;

static void on_registered(GObject* src, GAsyncResult* res, gpointer) {
    GError* e = nullptr;
    GVariant* r = g_dbus_connection_call_finish(G_DBUS_CONNECTION(src), res, &e);
    if (!r) {
        if (e && g_error_matches(e, G_IO_ERROR, G_IO_ERROR_CANCELLED)) { g_error_free(e); return; }
        g_sni_registered = false;
        tray_set(false, "no icon: the watcher refused it (" + printable(e ? e->message : "?", 120) + ")");
        if (e) g_error_free(e);
        return;
    }
    g_variant_unref(r);
    g_sni_registered = true;
    host_read();
}
static void on_watcher(GDBusConnection*, const gchar*, const gchar*, gpointer) {
    if (g_sni_seen) log_line("TRAY", "the watcher came back: registered again");
    g_sni_seen = true;
    g_sni_watcher = true;
    g_sni_registered = false;
    g_sni_dropped = false;
    g_dbus_connection_call(g_tray_bus, WATCHER, WATCHER_PATH, WATCHER, "RegisterStatusNotifierItem",
                           g_variant_new("(s)", g_sni_name.c_str()), nullptr, G_DBUS_CALL_FLAGS_NO_AUTO_START, 3000,
                           g_sni_cancel, on_registered, nullptr);
}
static void on_watcher_gone(GDBusConnection*, const gchar*, gpointer) {
    g_sni_watcher = g_sni_registered = g_sni_host = false;
    tray_update();
}
static void on_name(GDBusConnection* c, const gchar*, gpointer) {
    g_sni_owned = true;
    if (g_sni_watch) return;
    // the watcher followed, never started for it (no G_BUS_NAME_WATCHER_FLAGS_AUTO_START)
    g_sni_watch = g_bus_watch_name_on_connection(c, WATCHER, G_BUS_NAME_WATCHER_FLAGS_NONE, on_watcher, on_watcher_gone, nullptr, nullptr);
}
static void on_name_lost(GDBusConnection*, const gchar*, gpointer) {
    g_sni_owned = false;
    tray_set(false, "no icon: the item's name could not be held on the bus");
}

static void tray_start() {
    g_tray_bus = session_bus();
    if (!g_tray_bus || g_dbus_connection_is_closed(g_tray_bus)) { g_tray_bus = nullptr; tray_set(false, "no icon: no session bus"); return; }
    g_object_ref(g_tray_bus);
    g_sni_cancel = g_cancellable_new();
    g_sni_info = g_dbus_node_info_new_for_xml(SNI_XML, nullptr);
    GError* e = nullptr;
    g_sni_obj = g_sni_info ? g_dbus_connection_register_object(g_tray_bus, "/StatusNotifierItem", g_sni_info->interfaces[0], &SNI_VTABLE, nullptr, nullptr, &e) : 0;
    if (!g_sni_obj) { tray_set(false, "no icon: the item could not be made (" + printable(e ? e->message : "?", 120) + ")"); if (e) g_error_free(e); return; }
    g_menu_info = g_dbus_node_info_new_for_xml(MENU_XML, nullptr);   // 106: its menu, on the same connection
    g_menu_obj = g_menu_info ? g_dbus_connection_register_object(g_tray_bus, MENU_PATH, g_menu_info->interfaces[0], &MENU_VTABLE, nullptr, nullptr, &e) : 0;
    if (!g_menu_obj) { log_line("TRAY", "the icon's menu could not be made (" + printable(e ? e->message : "?", 120) + ")"); if (e) { g_error_free(e); e = nullptr; } }
    g_sni_sub_on = g_dbus_connection_signal_subscribe(g_tray_bus, WATCHER, WATCHER, "StatusNotifierHostRegistered", WATCHER_PATH, nullptr,
                                                      G_DBUS_SIGNAL_FLAGS_NONE, on_host_signal, nullptr, nullptr);
    g_sni_sub_off = g_dbus_connection_signal_subscribe(g_tray_bus, WATCHER, WATCHER, "StatusNotifierHostUnregistered", WATCHER_PATH, nullptr,
                                                       G_DBUS_SIGNAL_FLAGS_NONE, on_host_signal, nullptr, nullptr);
    g_sni_sub_unreg = g_dbus_connection_signal_subscribe(g_tray_bus, WATCHER, WATCHER, "StatusNotifierItemUnregistered", WATCHER_PATH, nullptr,
                                                         G_DBUS_SIGNAL_FLAGS_NONE, on_item_signal, nullptr, nullptr);
    g_sni_sub_reg = g_dbus_connection_signal_subscribe(g_tray_bus, WATCHER, WATCHER, "StatusNotifierItemRegistered", WATCHER_PATH, nullptr,
                                                       G_DBUS_SIGNAL_FLAGS_NONE, on_item_signal, nullptr, nullptr);
    g_sni_name = "org.kde.StatusNotifierItem-" + std::to_string((int)getpid()) + "-1";
    g_sni_own = g_bus_own_name_on_connection(g_tray_bus, g_sni_name.c_str(), G_BUS_NAME_OWNER_FLAGS_DO_NOT_QUEUE, on_name, on_name_lost, nullptr, nullptr);
    log_line("TRAY", "the item made: " + g_sni_name);
}
// the name let go first, so the watcher drops the icon at once; then the object and the follows
static void tray_close() {
    if (!g_tray_bus) return;
    if (g_sni_cancel) g_cancellable_cancel(g_sni_cancel);
    if (g_sni_watch) g_bus_unwatch_name(g_sni_watch);
    if (g_sni_own) g_bus_unown_name(g_sni_own);
    if (g_sni_sub_on) g_dbus_connection_signal_unsubscribe(g_tray_bus, g_sni_sub_on);
    if (g_sni_sub_off) g_dbus_connection_signal_unsubscribe(g_tray_bus, g_sni_sub_off);
    if (g_sni_sub_unreg) g_dbus_connection_signal_unsubscribe(g_tray_bus, g_sni_sub_unreg);
    if (g_sni_sub_reg) g_dbus_connection_signal_unsubscribe(g_tray_bus, g_sni_sub_reg);
    if (g_sni_obj) g_dbus_connection_unregister_object(g_tray_bus, g_sni_obj);
    if (g_menu_obj) g_dbus_connection_unregister_object(g_tray_bus, g_menu_obj);
    g_sni_watch = g_sni_own = g_sni_sub_on = g_sni_sub_off = g_sni_sub_unreg = g_sni_sub_reg = g_sni_obj = g_menu_obj = 0;
    g_dbus_connection_flush_sync(g_tray_bus, nullptr, nullptr);
    g_object_unref(g_tray_bus);
    g_tray_bus = nullptr;
    if (g_tray_icon == 1) log_line("TRAY", "the icon taken away (the frame ends)");
}
