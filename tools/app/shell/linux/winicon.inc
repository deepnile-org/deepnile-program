// The window's icon on X11 (docs/program-spec.md 108; round P103h). GTK 4 writes _NET_WM_ICON only from an icon name
// it finds in the display's icon theme: the theme's by name when the per-user install or the .deb put it there, else
// the icon built into the frame (icons.h, the tray's own pixmaps) on each window once GTK has realized it. Wayland's
// compositor finds the icon by the app id, as before (XI-3).
#include "icons.h"

static const char* const ICON_NAME = "org.deepnile.DeepNile";   // the app id: install.inc's APP_ID, g_set_prgname's
static bool g_icon_builtin = false;                              // 108.1: no icon of ours in the display's theme

static void on_icon_realize(GtkWidget* w, gpointer) {           // after GTK's own realize, which writes none unnamed
    if (!g_icon_builtin) return;
    GdkSurface* s = gtk_native_get_surface(GTK_NATIVE(w));
    if (!s || !GDK_IS_TOPLEVEL(s)) return;
    GList* list = nullptr;
    for (const DnIcon& ic : DN_ICONS) {
        GBytes* b = g_bytes_new_static(ic.data, ic.len);
        GdkTexture* t = gdk_texture_new_from_bytes(b, nullptr);   // 108.3: one that does not decode is left out
        g_bytes_unref(b);
        if (t) list = g_list_append(list, t);
    }
    if (list) gdk_toplevel_set_icon_list(GDK_TOPLEVEL(s), list);
    else log_line("ICON", "no built-in picture decoded: none set");
    g_list_free_full(list, g_object_unref);
}

static void icon_start() {                                       // once, after gtk_init_check, before any window
    GdkDisplay* d = gdk_display_get_default();
    if (d && gtk_icon_theme_has_icon(gtk_icon_theme_get_for_display(d), ICON_NAME)) {
        gtk_window_set_default_icon_name(ICON_NAME);             // every window, at the theme's sizes, following it
        log_line("ICON", "the theme's");
    } else {
        g_icon_builtin = true;
        log_line("ICON", "built in");
    }
}

static void icon_window(GtkWindow* w) {                          // each window of the frame, right after it is made
    g_signal_connect_after(w, "realize", G_CALLBACK(on_icon_realize), nullptr);
    if (gtk_widget_get_realized(GTK_WIDGET(w))) on_icon_realize(GTK_WIDGET(w), nullptr);
}
