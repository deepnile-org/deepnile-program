// The clipboard (docs/program-spec.md 80.5 and 80.8; sections 31 and 44): the recovery words' copy, marked for password
// managers and wiped after a minute only while it is still ours; Help's support address, plain. Included by
// dn_shell.cpp after view.inc.

static GdkContentProvider* g_clip_prov = nullptr;   // our offer of the words, while it may still be on the clipboard
static guint g_clip_timer = 0;
static int g_clip_copies = 0, g_clip_wipes = 0;

static GdkClipboard* clipboard() {
    GdkDisplay* d = gdk_display_get_default();
    return d ? gdk_display_get_clipboard(d) : nullptr;
}
static bool clip_ours() {                    // C-I3: still our offer, nothing copied over it
    GdkClipboard* cb = clipboard();
    return g_clip_prov && cb && gdk_clipboard_is_local(cb) && gdk_clipboard_get_content(cb) == g_clip_prov;
}
static void wiped_free(gpointer p) {          // the words' bytes wiped when the clipboard lets them go
    char* s = (char*)p;
    explicit_bzero(s, strlen(s));
    g_free(s);
}
static gboolean clip_due(gpointer) { g_clip_timer = 0; wipe_secret("a minute passed", false); return G_SOURCE_REMOVE; }

// the words as UTF-8 text with KDE's mark beside them (C-I2 here: x-kde-passwordManagerHint "secret", which Klipper
// and the managers that follow it keep no copy of); never the words without the mark
static bool copy_secret(const string& text) {
    glong chars = g_utf8_validate(text.data(), (gssize)text.size(), nullptr) ? g_utf8_strlen(text.data(), (gssize)text.size()) : -1;
    if (text.empty() || chars < 1 || chars > 1000 || text.find('\0') != string::npos) { log_line("CLIP", "not copied (empty, too long or not plain UTF-8 text)"); return false; }
    GdkClipboard* cb = clipboard();
    if (!cb) { log_line("CLIP", "not copied (no clipboard)"); return false; }
    char* own = g_strndup(text.data(), text.size());
    GBytes* words = g_bytes_new_with_free_func(own, text.size(), wiped_free, own);
    static const char HINT[] = "secret";
    GBytes* hint = g_bytes_new_static(HINT, sizeof HINT - 1);
    GdkContentProvider* parts[2] = {gdk_content_provider_new_for_bytes("text/plain;charset=utf-8", words),
                                    gdk_content_provider_new_for_bytes("x-kde-passwordManagerHint", hint)};
    g_bytes_unref(words);
    g_bytes_unref(hint);
    GdkContentProvider* offer = gdk_content_provider_new_union(parts, 2);
    if (!gdk_clipboard_set_content(cb, offer)) { g_object_unref(offer); log_line("CLIP", "not copied"); return false; }
    if (g_clip_prov) g_object_unref(g_clip_prov);
    g_clip_prov = offer;                     // our reference: the wipe knows its own offer by it
    if (g_clip_timer) g_source_remove(g_clip_timer);
    g_clip_timer = g_timeout_add((guint)g_clip_ms, clip_due, nullptr);
    g_clip_copies++;
    log_line("CLIP", "copied " + std::to_string((long)chars) + " characters");
    return true;
}
// empties the clipboard only while it still holds our copy (C-I3); anything copied after it is left
static void wipe_secret(const char* why, bool closing) {
    if (!g_clip_prov) return;
    if (g_clip_timer) { g_source_remove(g_clip_timer); g_clip_timer = 0; }
    bool ours = clip_ours();
    if (ours) gdk_clipboard_set_content(clipboard(), nullptr);
    g_object_unref(g_clip_prov);
    g_clip_prov = nullptr;
    g_clip_wipes++;
    log_line("CLIP", ours ? string("wiped (") + why + ")" : "left (replaced)");
    if (!closing) { J m = J::obj(); m.set("shell", "copied"); m.set("wiped", ours); to_page(dn::dump(m)); }
}

// KDE's mark on X11. GDK serves no clipboard target whose name has no '/' (gdk_intern_mime_type refuses it and
// lowercases the rest), so x-kde-passwordManagerHint, though listed in TARGETS, could not be read (P67's first run), and
// Klipper, which reads its value, would have kept the words. While our words are the clipboard's, the frame answers
// that one request itself. GDK's own clipboards take the display's "xevent" signal from the moment the display opens,
// so an emission hook (which GLib runs before every handler) answers it and then names no selection in the request, so
// no handler of GDK's answers it a second time with a refusal. Wayland has no such hook: named.
struct DnXSelReq { int type; unsigned long serial; int send_event; void* display; unsigned long owner, requestor, selection, target, property, time; };
struct DnXSelNotify { int type; unsigned long serial; int send_event; void* display; unsigned long requestor, selection, target, property, time; };
union DnXEvent { int type; DnXSelReq req; DnXSelNotify n; long pad[24]; };
typedef unsigned long (*XInternAtomFn)(void*, const char*, int);
typedef int (*XChangePropertyFn)(void*, unsigned long, unsigned long, unsigned long, int, int, const unsigned char*, int);
typedef int (*XSendEventFn)(void*, unsigned long, int, long, void*);
typedef int (*XFlushOneFn)(void*);
static int g_marks_answered = 0;
static GdkDisplay* g_x11_display = nullptr;
static gboolean on_xevent(GSignalInvocationHint*, guint n, const GValue* params, gpointer) {
    if (n < 2 || !G_VALUE_HOLDS_POINTER(&params[1]) || g_value_get_object(&params[0]) != (gpointer)g_x11_display) return TRUE;   // the hook stays
    DnXEvent* e = (DnXEvent*)g_value_get_pointer(&params[1]);
    if (!e || e->type != 30 || !g_clip_prov || !clip_ours()) return TRUE;    // SelectionRequest, while the words are ours
    static XInternAtomFn intern = (XInternAtomFn)dlsym(RTLD_DEFAULT, "XInternAtom");
    static XChangePropertyFn change = (XChangePropertyFn)dlsym(RTLD_DEFAULT, "XChangeProperty");
    static XSendEventFn send_ev = (XSendEventFn)dlsym(RTLD_DEFAULT, "XSendEvent");
    static XFlushOneFn flush = (XFlushOneFn)dlsym(RTLD_DEFAULT, "XFlush");
    if (!intern || !change || !send_ev || !flush) return TRUE;
    void* xd = e->req.display;
    static unsigned long clip = 0, mark = 0;
    if (!clip) { clip = intern(xd, "CLIPBOARD", 0); mark = intern(xd, "x-kde-passwordManagerHint", 0); }
    if (e->req.selection != clip || e->req.target != mark) return TRUE;
    unsigned long prop = e->req.property ? e->req.property : e->req.target;   // an old client names no property
    static const unsigned char SECRET[] = "secret";
    change(xd, e->req.requestor, prop, mark, 8, 0 /* PropModeReplace */, SECRET, 6);
    DnXEvent ans;
    memset(&ans, 0, sizeof ans);
    ans.n.type = 31;                          // SelectionNotify
    ans.n.send_event = 1;
    ans.n.display = xd;
    ans.n.requestor = e->req.requestor; ans.n.selection = e->req.selection; ans.n.target = e->req.target; ans.n.property = prop; ans.n.time = e->req.time;
    send_ev(xd, e->req.requestor, 0, 0, &ans);
    flush(xd);
    e->req.selection = 0;                     // answered: no handler of GDK's takes it (each knows its own selection only)
    if (!g_marks_answered++) log_line("CLIP", "KDE's mark answered by the frame (GDK serves no target without a '/')");
    return TRUE;
}
static void clip_attach() {                   // X11 only: the display's own signal (an unknown signal is never hooked)
    GdkDisplay* d = gdk_display_get_default();
    if (!d || strcmp(G_OBJECT_TYPE_NAME(d), "GdkX11Display") != 0) return;
    guint sig = g_signal_lookup("xevent", G_OBJECT_TYPE(d));
    GSignalQuery q;
    if (sig) g_signal_query(sig, &q);
    if (!sig || (q.signal_flags & G_SIGNAL_NO_HOOKS)) { log_line("CLIP", "no hook for X events: KDE's mark cannot be answered"); return; }
    g_x11_display = d;
    g_signal_add_emission_hook(sig, 0, on_xevent, nullptr, nullptr);
}

// Help's "Write to us": our support address, plain (it is not a secret: never marked or wiped); with --test logged
// only, so a suite never touches a clipboard with it (as Windows)
static void copy_address() {
    static const char A[] = "support@deepnile.com";
    if (g_test) { log_line("COPIED", "the support address (a test: the clipboard untouched)"); return; }
    GdkClipboard* cb = clipboard();
    bool ok = false;
    if (cb) {
        GBytes* b = g_bytes_new_static(A, sizeof A - 1);
        GdkContentProvider* p = gdk_content_provider_new_for_bytes("text/plain;charset=utf-8", b);
        g_bytes_unref(b);
        ok = gdk_clipboard_set_content(cb, p);
        g_object_unref(p);
    }
    log_line("COPIED", ok ? "the support address" : "the support address could not be copied");
}
