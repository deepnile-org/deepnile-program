// The page's bar as the title bar, and the window's edges (docs/program-spec.md 75 and 80.1; LX-I3). Included by
// dn_shell.cpp. WebKitGTK has no app-region: the page sends {"shell":"regions","drag":[[x,y,w,h]...],"nodrag":[...]}
// and the frame takes a press there in the capture phase, before the web view, as GTK's own window handle does: a move
// past the drag threshold, a double click, the window menu. The window's edges are GTK's own (its shadow's, or its
// solid frame's); the frame's own edge zone and strips serve only a window GTK draws without them.

struct Rect { double x, y, w, h; };
static std::vector<Rect> g_drag, g_nodrag;
static const int EDGE = 5, CORNER = 16;
static GtkWidget* g_edges[4] = {nullptr, nullptr, nullptr, nullptr};   // top, bottom, left, right
static int g_regions_seen = 0;               // the regions messages taken (the hook says it)

static bool rects_of(const J* a, std::vector<Rect>& out) {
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
static void regions_from_page(const J& m) {
    std::vector<Rect> d, n;
    if (!rects_of(m.get("drag"), d) || !rects_of(m.get("nodrag"), n)) return;   // anything else: ignored, the last kept
    g_drag = d; g_nodrag = n;
    g_regions_seen++;
}
static void regions_clear() { g_drag.clear(); g_nodrag.clear(); }
static bool inside(const std::vector<Rect>& v, double x, double y) {
    for (auto& r : v) if (x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h) return true;
    return false;
}

static bool can_resize() {
    if (!g_win || gtk_window_is_maximized(g_win) || gtk_window_is_fullscreen(g_win)) return false;
    return true;
}
// GTK draws the window's edges itself (80.1): its shadow's (csd) or its solid frame's (solid-csd); our zone and strips
// then go, so a press inside the page's edge is the page's
static bool gtk_edges() {
    return g_win && (gtk_widget_has_css_class(GTK_WIDGET(g_win), "csd") || gtk_widget_has_css_class(GTK_WIDGET(g_win), "solid-csd"));
}
// 108.4: on X11 the window manager keeps the button's release of the moves and resizes it carries out, so GTK's edge
// gesture and the frame's each waited for it after the other's, and the next press went to the page. There the frame
// takes the presses at GTK's edges itself: outside the page and less than GRIP px from it, a corner less than
// GRIP_CORNER px from the page's corner along that side (GTK's own sizes). Wayland: GTK's own edges (80.1).
static const int GRIP = 12, GRIP_CORNER = 24;
static bool on_x11() {
    GdkDisplay* d = gdk_display_get_default();
    return d && strcmp(G_OBJECT_TYPE_NAME(d), "GdkX11Display") == 0;
}
static int x11_edge_at(double x, double y) {
    if (!g_view || !can_resize() || !gtk_edges() || !on_x11()) return -1;
    graphene_rect_t b;
    if (!gtk_widget_compute_bounds(GTK_WIDGET(g_view), GTK_WIDGET(g_win), &b)) return -1;
    double l = b.origin.x, t = b.origin.y, r = l + b.size.width, bo = t + b.size.height;
    if (x < l - GRIP || x >= r + GRIP || y < t - GRIP || y >= bo + GRIP) return -1;   // farther out: nothing of ours
    bool W = x < l, E = x >= r, N = y < t, S = y >= bo;
    if (!W && !E && !N && !S) return -1;                                            // the page's
    bool wc = x < l + GRIP_CORNER, ec = x >= r - GRIP_CORNER, nc = y < t + GRIP_CORNER, sc = y >= bo - GRIP_CORNER;
    if ((N && wc) || (W && nc)) return GDK_SURFACE_EDGE_NORTH_WEST;
    if ((N && ec) || (E && nc)) return GDK_SURFACE_EDGE_NORTH_EAST;
    if ((S && wc) || (W && sc)) return GDK_SURFACE_EDGE_SOUTH_WEST;
    if ((S && ec) || (E && sc)) return GDK_SURFACE_EDGE_SOUTH_EAST;
    if (N) return GDK_SURFACE_EDGE_NORTH;
    if (S) return GDK_SURFACE_EDGE_SOUTH;
    if (W) return GDK_SURFACE_EDGE_WEST;
    return GDK_SURFACE_EDGE_EAST;
}

// the edge under a point of the window, or -1
static int edge_at(double x, double y) {
    int x11 = x11_edge_at(x, y);
    if (x11 >= 0) return x11;
    if (!can_resize() || gtk_edges()) return -1;
    double w = gtk_widget_get_width(GTK_WIDGET(g_win)), h = gtk_widget_get_height(GTK_WIDGET(g_win));
    bool l = x < EDGE, r = x >= w - EDGE, t = y < EDGE, b = y >= h - EDGE;
    bool lc = x < CORNER, rc = x >= w - CORNER, tc = y < CORNER, bc = y >= h - CORNER;
    if ((t && lc) || (l && tc)) return GDK_SURFACE_EDGE_NORTH_WEST;
    if ((t && rc) || (r && tc)) return GDK_SURFACE_EDGE_NORTH_EAST;
    if ((b && lc) || (l && bc)) return GDK_SURFACE_EDGE_SOUTH_WEST;
    if ((b && rc) || (r && bc)) return GDK_SURFACE_EDGE_SOUTH_EAST;
    if (t) return GDK_SURFACE_EDGE_NORTH;
    if (b) return GDK_SURFACE_EDGE_SOUTH;
    if (l) return GDK_SURFACE_EDGE_WEST;
    if (r) return GDK_SURFACE_EDGE_EAST;
    return -1;
}
enum { Z_NONE = 0, Z_EDGE = 1, Z_DRAG = 2 };
static int zone_at(double x, double y, int* edge) {
    int e = edge_at(x, y);
    if (e >= 0) { if (edge) *edge = e; return Z_EDGE; }
    // the page's rectangles are in the view's own pixels: GTK's solid frame puts the view inside the window
    double vx = x, vy = y;
    if (g_view) {
        graphene_point_t in = GRAPHENE_POINT_INIT((float)x, (float)y), out;
        if (gtk_widget_compute_point(GTK_WIDGET(g_win), GTK_WIDGET(g_view), &in, &out)) { vx = out.x; vy = out.y; }
    }
    if (inside(g_drag, vx, vy) && !inside(g_nodrag, vx, vy)) return Z_DRAG;
    return Z_NONE;
}

// the press's point in the surface's coordinates (the live event's, as gdk_toplevel's calls want)
static void surface_point(double x, double y, double& sx, double& sy) {
    double tx = 0, ty = 0;
    gtk_native_get_surface_transform(GTK_NATIVE(g_win), &tx, &ty);
    sx = x + tx; sy = y + ty;
}
static GdkToplevel* toplevel() {
    GdkSurface* s = gtk_native_get_surface(GTK_NATIVE(g_win));
    return s && GDK_IS_TOPLEVEL(s) ? GDK_TOPLEVEL(s) : nullptr;
}

static GtkGesture* g_click = nullptr;
static GtkGesture* g_dragg = nullptr;
static int g_press_zone = Z_NONE;            // the zone of the press being followed
static int g_moves = 0, g_resizes = 0, g_menus = 0, g_maxtoggles = 0;   // what the gestures asked (the hook says it)
static string g_presses;                     // the last presses the frame saw: zone, button, count (the hook says it)

static void on_press(GtkGestureClick* g, int n_press, double x, double y, gpointer) {
    int edge = -1;
    int z = zone_at(x, y, &edge);
    g_press_zone = z;
    if (g_test) { g_presses += std::to_string(z) + ":" + std::to_string(gtk_gesture_single_get_current_button(GTK_GESTURE_SINGLE(g))) + "x" + std::to_string(n_press) + " ";
                  if (g_presses.size() > 400) g_presses.erase(0, g_presses.size() - 400); }
    if (z == Z_NONE) { gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_DENIED); return; }   // the page's, untouched
    gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_CLAIMED);                                // never the page's (LX-I3)
    guint button = gtk_gesture_single_get_current_button(GTK_GESTURE_SINGLE(g));
    GtkEventController* ec = GTK_EVENT_CONTROLLER(g);
    GdkToplevel* top = toplevel();
    if (!top) return;
    if (z == Z_EDGE) {
        if (button == GDK_BUTTON_PRIMARY) {
            double sx, sy; surface_point(x, y, sx, sy);
            g_resizes++;
            gdk_toplevel_begin_resize(top, (GdkSurfaceEdge)edge, gtk_event_controller_get_current_event_device(ec), (int)button, sx, sy,
                                      gtk_event_controller_get_current_event_time(ec));
            gtk_event_controller_reset(GTK_EVENT_CONTROLLER(g_dragg));
            gtk_event_controller_reset(ec);
        }
        return;
    }
    if (button == GDK_BUTTON_PRIMARY && n_press == 2) {                 // a double click: maximize, or restore
        g_maxtoggles++;
        gtk_event_controller_reset(GTK_EVENT_CONTROLLER(g_dragg));
        if (gtk_window_is_maximized(g_win)) gtk_window_unmaximize(g_win); else gtk_window_maximize(g_win);
    } else if (button == GDK_BUTTON_SECONDARY) {                        // the desktop's own window menu
        g_menus++;
        GdkEvent* ev = gtk_event_controller_get_current_event(ec);
        if (ev) gdk_toplevel_show_window_menu(top, ev);
        gtk_event_controller_reset(GTK_EVENT_CONTROLLER(g_dragg));
        gtk_event_controller_reset(ec);
    }
}
static void on_drag_begin(GtkGestureDrag* g, double x, double y, gpointer) {
    if (zone_at(x, y, nullptr) == Z_NONE) gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_DENIED);
}
static void on_drag_update(GtkGestureDrag* g, double dx, double dy, gpointer) {
    if (g_press_zone != Z_DRAG) return;
    if (!gtk_drag_check_threshold(GTK_WIDGET(g_win), 0, 0, (int)dx, (int)dy)) return;   // a click stays a click
    double x0 = 0, y0 = 0;
    gtk_gesture_drag_get_start_point(g, &x0, &y0);
    GdkToplevel* top = toplevel();
    GtkEventController* ec = GTK_EVENT_CONTROLLER(g);
    if (top) {
        double sx, sy; surface_point(x0, y0, sx, sy);
        g_moves++;
        gdk_toplevel_begin_move(top, gtk_gesture_get_device(GTK_GESTURE(g)), (int)gtk_gesture_single_get_current_button(GTK_GESTURE_SINGLE(g)),
                                sx, sy, gtk_event_controller_get_current_event_time(ec));
    }
    g_press_zone = Z_NONE;
    gtk_event_controller_reset(ec);
    gtk_event_controller_reset(GTK_EVENT_CONTROLLER(g_click));
}
// the pinch (the zoom gesture) and the mouse's back and forward buttons: taken before the page (75)
static void on_pinch_begin(GtkGesture* g, GdkEventSequence*, gpointer) { gtk_gesture_set_state(g, GTK_EVENT_SEQUENCE_CLAIMED); }
static void on_side_button(GtkGestureClick* g, int, double, double, gpointer) { gtk_gesture_set_state(GTK_GESTURE(g), GTK_EVENT_SEQUENCE_CLAIMED); }

static void regions_attach(GtkWindow* w) {
    g_click = gtk_gesture_click_new();
    gtk_gesture_single_set_button(GTK_GESTURE_SINGLE(g_click), 0);   // any button
    gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(g_click), GTK_PHASE_CAPTURE);
    g_signal_connect(g_click, "pressed", G_CALLBACK(on_press), nullptr);
    g_dragg = gtk_gesture_drag_new();
    gtk_gesture_single_set_button(GTK_GESTURE_SINGLE(g_dragg), GDK_BUTTON_PRIMARY);
    gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(g_dragg), GTK_PHASE_CAPTURE);
    g_signal_connect(g_dragg, "drag-begin", G_CALLBACK(on_drag_begin), nullptr);
    g_signal_connect(g_dragg, "drag-update", G_CALLBACK(on_drag_update), nullptr);
    gtk_gesture_group(g_click, g_dragg);
    gtk_widget_add_controller(GTK_WIDGET(w), GTK_EVENT_CONTROLLER(g_dragg));
    gtk_widget_add_controller(GTK_WIDGET(w), GTK_EVENT_CONTROLLER(g_click));
    GtkGesture* pinch = gtk_gesture_zoom_new();
    gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(pinch), GTK_PHASE_CAPTURE);
    g_signal_connect(pinch, "begin", G_CALLBACK(on_pinch_begin), nullptr);
    gtk_widget_add_controller(GTK_WIDGET(w), GTK_EVENT_CONTROLLER(pinch));
    for (guint b : {8u, 9u}) {
        GtkGesture* side = gtk_gesture_click_new();
        gtk_gesture_single_set_button(GTK_GESTURE_SINGLE(side), b);
        gtk_event_controller_set_propagation_phase(GTK_EVENT_CONTROLLER(side), GTK_PHASE_CAPTURE);
        g_signal_connect(side, "pressed", G_CALLBACK(on_side_button), nullptr);
        gtk_widget_add_controller(GTK_WIDGET(w), GTK_EVENT_CONTROLLER(side));
    }
}

// four strips over the view's edges, each with the desktop's resize pointer (a corner's own near its ends)
static void edge_pointer(GtkEventControllerMotion* m, double x, double y, gpointer which) {
    GtkWidget* s = gtk_event_controller_get_widget(GTK_EVENT_CONTROLLER(m));
    double wx = x, wy = y;
    graphene_point_t in = GRAPHENE_POINT_INIT((float)x, (float)y), out;
    if (gtk_widget_compute_point(s, GTK_WIDGET(g_win), &in, &out)) { wx = out.x; wy = out.y; }
    int e = edge_at(wx, wy);
    static const char* names[] = {"nw-resize", "n-resize", "ne-resize", "w-resize", "e-resize", "sw-resize", "s-resize", "se-resize"};
    (void)which;
    gtk_widget_set_cursor_from_name(s, e >= 0 && e < 8 ? names[e] : "default");
}
static void edges_make(GtkOverlay* o) {
    for (int i = 0; i < 4; i++) {
        GtkWidget* s = gtk_drawing_area_new();
        bool horiz = i < 2;
        gtk_widget_set_halign(s, horiz ? GTK_ALIGN_FILL : (i == 2 ? GTK_ALIGN_START : GTK_ALIGN_END));
        gtk_widget_set_valign(s, horiz ? (i == 0 ? GTK_ALIGN_START : GTK_ALIGN_END) : GTK_ALIGN_FILL);
        gtk_widget_set_size_request(s, horiz ? -1 : EDGE, horiz ? EDGE : -1);
        static const char* plain[] = {"n-resize", "s-resize", "w-resize", "e-resize"};
        gtk_widget_set_cursor_from_name(s, plain[i]);
        GtkEventController* m = gtk_event_controller_motion_new();
        g_signal_connect(m, "enter", G_CALLBACK(edge_pointer), nullptr);
        g_signal_connect(m, "motion", G_CALLBACK(edge_pointer), nullptr);
        gtk_widget_add_controller(s, m);
        gtk_overlay_add_overlay(o, s);
        g_edges[i] = s;
    }
}
static void edges_follow() {                 // not while maximized or full screen, nor where GTK's own edges serve (80.1)
    bool on = can_resize() && !gtk_edges();
    for (auto* s : g_edges) if (s) gtk_widget_set_visible(s, on);
}
