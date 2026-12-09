// The test hook, with --test only (docs/program-spec.md 77; MC-I4). Included by dn_shell.mm after view.inc.
// <data>/run/shell-test.sock (0600, its peer this user): one JSON line a request, one a reply, as Linux's hook.inc.
//   {"id":N,"js":"BODY"}                 BODY run as an async function's body in the page; its value answered as JSON
//   {"id":N,"do":"window"}               the window's state, and the counts of what the frame refused or asked
//   {"id":N,"do":"snapshot","path":P}    the web view's own snapshot as a PNG
//   {"id":N,"do":"ground"}               the window's ground and the view's
// and the Mac's own (no Xvfb here, and the system's event tap needs the Accessibility permission):
//   {"id":N,"do":"press","x":X,"y":Y,"clicks":1|2,"button":"left"|"right"}   a press at a point of the page, as real
//                                                             NSEvents through the application's queue, marked (no real drag)
//   {"id":N,"do":"fullscreen"}           into or out of full screen, as the green light does
//   {"id":N,"do":"key","code":C,"chars":"\t","mods":["shift"]} a key
//   {"id":N,"do":"focus"}                the window forward and given the keys (the system may refuse the activation)
//   {"id":N,"do":"menus"}                the menu bar: each menu's items and keys
//   {"id":N,"do":"menu","item":"Copy"}   one item's action sent, as its click would
// and the icon's (139.11; round P141):
//   {"id":N,"js":"BODY","view":"fly"}    BODY run in the flyout's page instead
//   {"id":N,"do":"snapshot","path":P,"view":"fly"}   the flyout's view's snapshot
//   {"id":N,"do":"status"}             the item, its menu as it would open now, the flyout and the screens
//   {"id":N,"do":"status_press","button":"left"|"right"}   the item's press, through the frame's own rule (the
//                                        menu is built and counted, never opened on the screen)
//   {"id":N,"do":"status_menu","item":"Quit DeepNile"}   one item of the icon's menu sent, by either title
// and the rest of M3b's (141.7; round P144):
//   {"id":N,"do":"clip"}               the words' copy: whether one waits, the counts, the pasteboard's kinds by name
//                                        (never its content)
//   {"id":N,"do":"place"}              the window's rectangle and the screens in the kept file's coordinates, the writes
//   {"id":N,"do":"move","x":X,"y":Y,"w":W,"h":H}   the window moved and sized, as a drag's end leaves it
//   {"id":N,"do":"zoom"}               the green light's zoom, on or off
//   {"id":N,"do":"panel"}              whether a save panel is open, its kind and its name; the counts of prints and PDFs
//   {"id":N,"do":"panel_end","ok":true|false}   the open save panel's Save or Cancel, as its press
// The page's CSP is not touched: this is the frame's own code, an embedder's, which a page's policy does not govern.

struct HookConn { int fd = -1; dispatch_queue_t q = nil; std::atomic<bool> dead{false}; };
static int g_hook_fd = -1;
static dispatch_source_t g_hook_src = nil;

static void hook_send(const std::shared_ptr<HookConn>& c, const string& line) {   // in order, on the connection's own queue
    if (c->dead) return;
    std::shared_ptr<HookConn> cc = c;
    string s = line + "\n";
    dispatch_async(c->q, ^{
        size_t off = 0;
        while (off < s.size() && !cc->dead) {
            ssize_t n = send(cc->fd, s.data() + off, s.size() - off, 0);
            if (n > 0) { off += (size_t)n; continue; }
            if (n < 0 && errno == EINTR) continue;
            cc->dead = true;
        }
    });
}
static string reply_ok(double rid, const string& raw_json) { return "{\"id\":" + dn::dump(J(rid)) + ",\"ok\":true,\"r\":" + raw_json + "}"; }
static string reply_err(double rid, const string& why) { J m = J::obj(); m.set("id", rid); m.set("ok", false); m.set("err", why); return dn::dump(m); }

static string hex_of(NSColor* c) {
    NSColor* s = c ? [c colorUsingColorSpace:NSColorSpace.sRGBColorSpace] : nil;
    if (!s) return "";
    char b[16];
    snprintf(b, sizeof b, "#%02X%02X%02X", (int)lround(s.redComponent * 255), (int)lround(s.greenComponent * 255), (int)lround(s.blueComponent * 255));
    return b;
}
static J window_state() {
    J r = J::obj();
    r.set("visible", (bool)g_win.visible);
    r.set("hidden", g_hidden);
    r.set("maximized", (bool)g_win.zoomed);
    r.set("minimized", (bool)g_win.miniaturized);
    r.set("active", (bool)g_win.keyWindow);
    r.set("app_active", (bool)NSApp.active);
    r.set("fullscreen", (g_win.styleMask & NSWindowStyleMaskFullScreen) != 0);
    NSRect cr = [g_win contentRectForFrameRect:g_win.frame];
    r.set("w", (double)cr.size.width);
    r.set("h", (double)cr.size.height);
    r.set("view_w", (double)g_view.bounds.size.width);
    r.set("view_h", (double)g_view.bounds.size.height);
    r.set("view_shown", g_revealed);
    J fr = J::obj();
    fr.set("titled", (g_win.styleMask & NSWindowStyleMaskTitled) != 0);
    fr.set("full_size", (g_win.styleMask & NSWindowStyleMaskFullSizeContentView) != 0);
    fr.set("transparent", (bool)g_win.titlebarAppearsTransparent);
    fr.set("title_hidden", g_win.titleVisibility == NSWindowTitleHidden);
    r.set("frame", fr);
    r.set("uri", str_of(g_view.URL.absoluteString));
    r.set("zoom", (double)g_view.pageZoom);
    r.set("magnification", (double)g_view.magnification);
    dnmac::Rect L{0, 0, 0, 0};
    if (lights_rect(L)) { J a = J::arr(); a.push(L.x); a.push(L.y); a.push(L.w); a.push(L.h); r.set("lights", a); }
    else r.set("lights", J());
    r.set("lights_side", g_win.windowTitlebarLayoutDirection == NSUserInterfaceLayoutDirectionRightToLeft ? "right" : "left");
    NSApplicationActivationPolicy ap = NSApp.activationPolicy;
    r.set("policy", ap == NSApplicationActivationPolicyRegular ? "regular" : ap == NSApplicationActivationPolicyAccessory ? "accessory" : "prohibited");
    r.set("appearance", appearance_dark(NSApp.effectiveAppearance) ? "dark" : "light");
    r.set("menus_refused", g_menus_refused); r.set("perms_refused", g_perms_refused); r.set("panels_refused", g_panels_refused);
    r.set("moves", g_moves); r.set("dbl_zoom", g_dbl_zoom); r.set("dbl_min", g_dbl_min); r.set("dbl_none", g_dbl_none);
    r.set("routed", g_routed);
    r.set("regions", g_regions_seen); r.set("drag", (int)g_drag.size()); r.set("nodrag", (int)g_nodrag.size());
    r.set("engine", g_es == ES_UP ? "up" : g_es == ES_UPDATE ? "update" : "down");
    r.set("pid", (int)getpid());
    r.set("window_number", (double)g_win.windowNumber);
    r.set("windows", (double)NSApp.windows.count);   // no window of the page's or the system's beside the frame's
    // P104: what the OPENED line waits for (the window on the screen, by its occlusion state) and whether a request
    // is waiting for it; the language macOS gave this run (the lights' side follows it, 77)
    r.set("on_screen", (g_win.occlusionState & NSWindowOcclusionStateVisible) != 0);
    r.set("open_asked", g_open_asked != 0);
    r.set("ui_rtl", NSApp.userInterfaceLayoutDirection == NSUserInterfaceLayoutDirectionRightToLeft);
    NSArray<NSString*>* pl = NSBundle.mainBundle.preferredLocalizations;
    r.set("localization", pl.count ? str_of(pl[0]) : string());
    NSArray<NSString*>* al = NSBundle.mainBundle.localizations;
    J locs = J::arr();
    for (NSString* s in al) locs.push(str_of(s));
    r.set("localizations", locs);
    NSArray<NSString*>* langs = NSLocale.preferredLanguages;
    r.set("language", langs.count ? str_of(langs[0]) : string());
    r.set("bundled", NSBundle.mainBundle.bundleIdentifier != nil);
    return r;
}
// a left press (or two) at a point of the page, posted as the system would deliver it; marked, so the frame counts a
// move in the bar but starts no real drag (the real mouse is up)
static void post_press(double x, double y, int clicks, bool right) {
    double h = g_view.bounds.size.height;
    NSPoint pw = [g_view convertPoint:NSMakePoint(x, g_view.isFlipped ? y : h - y) toView:nil];
    NSTimeInterval t = NSProcessInfo.processInfo.systemUptime;
    NSEventType down = right ? NSEventTypeRightMouseDown : NSEventTypeLeftMouseDown, up = right ? NSEventTypeRightMouseUp : NSEventTypeLeftMouseUp;
    for (int k = 1; k <= clicks; k++)
        for (NSEventType ty : {down, up}) {
            NSEvent* e = [NSEvent mouseEventWithType:ty location:pw modifierFlags:0 timestamp:t windowNumber:g_win.windowNumber context:nil
                                         eventNumber:HOOK_MARK clickCount:k pressure:(ty == down ? 1.0f : 0.0f)];
            if (e) [NSApp postEvent:e atStart:NO];
        }
}
static NSEventModifierFlags mods_of(const J* a) {
    NSEventModifierFlags f = 0;
    if (!a || !a->is_arr()) return f;
    for (auto& v : a->a) {
        if (!v.is_str()) continue;
        if (v.s == "shift") f |= NSEventModifierFlagShift;
        else if (v.s == "cmd") f |= NSEventModifierFlagCommand;
        else if (v.s == "alt") f |= NSEventModifierFlagOption;
        else if (v.s == "ctrl") f |= NSEventModifierFlagControl;
    }
    return f;
}
static void post_key(int code, const string& chars, NSEventModifierFlags mods) {
    NSString* ch = ns_of(chars);
    for (NSEventType ty : {NSEventTypeKeyDown, NSEventTypeKeyUp}) {
        NSEvent* e = [NSEvent keyEventWithType:ty location:NSZeroPoint modifierFlags:mods timestamp:NSProcessInfo.processInfo.systemUptime
                                  windowNumber:g_win.windowNumber context:nil characters:ch charactersIgnoringModifiers:ch isARepeat:NO
                                       keyCode:(unsigned short)code];
        if (e) [NSApp postEvent:e atStart:NO];
    }
}
static J menus_json() {
    J all = J::arr();
    for (NSMenuItem* top in NSApp.mainMenu.itemArray) {
        J menu = J::obj();
        menu.set("title", str_of(top.submenu.title));
        J items = J::arr();
        for (NSMenuItem* it in top.submenu.itemArray) {
            if (it.separatorItem) continue;
            J i = J::obj();
            i.set("title", str_of(it.title));
            i.set("key", str_of(it.keyEquivalent));
            J mods = J::arr();
            NSEventModifierFlags f = it.keyEquivalent.length ? it.keyEquivalentModifierMask : 0;
            if (f & NSEventModifierFlagCommand) mods.push("cmd");
            if (f & NSEventModifierFlagShift) mods.push("shift");
            if (f & NSEventModifierFlagOption) mods.push("alt");
            if (f & NSEventModifierFlagControl) mods.push("ctrl");
            i.set("mods", mods);
            i.set("action", it.action ? str_of(NSStringFromSelector(it.action)) : string());
            i.set("en", [it.representedObject isKindOfClass:[NSString class]] ? str_of((NSString*)it.representedObject) : string());   // 137.8
            items.push(i);
        }
        menu.set("items", items);
        all.push(menu);
    }
    return all;
}
static int menu_send(const string& title) {      // 1 sent, 0 refused by every responder, -1 no such item
    for (NSMenuItem* top in NSApp.mainMenu.itemArray)
        for (NSMenuItem* it in top.submenu.itemArray)
            if (!it.separatorItem && (str_of(it.title) == title || ([it.representedObject isKindOfClass:[NSString class]] && str_of((NSString*)it.representedObject) == title))) return it.action && [NSApp sendAction:it.action to:it.target from:it] ? 1 : 0;
    return -1;
}

static void hook_line(const std::shared_ptr<HookConn>& c, const string& line) {
    J m;
    if (!dn::parse(line, m) || !m.is_obj() || !m.get("id") || !m.get("id")->is_num()) { hook_send(c, reply_err(-1, "bad request")); return; }
    double rid = m.num("id");
    std::shared_ptr<HookConn> cc = c;
    DNWebView* hv = m.str("view") == "fly" ? fly_page() : g_view;   // 139.11: the flyout's page when asked
    if (const J* js = m.get("js")) {
        if (!js->is_str() || !hv) { hook_send(c, reply_err(rid, "no page")); return; }
        string body = "const __r = await (async () => {\n" + js->s + "\n})();\nreturn __r === undefined ? \"null\" : JSON.stringify(__r);";
        [hv callAsyncJavaScript:ns_of(body) arguments:nil inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id r, NSError* e) {
            if (e) {
                id why = e.userInfo[@"WKJavaScriptExceptionMessage"];
                hook_send(cc, reply_err(rid, [why isKindOfClass:[NSString class]] ? str_of((NSString*)why) : str_of(e.localizedDescription)));
                return;
            }
            string text = [r isKindOfClass:[NSString class]] ? str_of((NSString*)r) : "null";
            J chk;
            hook_send(cc, dn::parse(text, chk) ? reply_ok(rid, text) : reply_err(rid, "not JSON: " + dnmac::printable(text, 80)));
        }];
        return;
    }
    string what = m.str("do");
    if (what == "window") hook_send(c, reply_ok(rid, dn::dump(window_state())));
    else if (what == "snapshot") {
        string p = m.str("path");
        if (p.empty() || p[0] != '/' || !hv) { hook_send(c, reply_err(rid, "no path")); return; }
        [hv takeSnapshotWithConfiguration:[[WKSnapshotConfiguration alloc] init] completionHandler:^(NSImage* img, NSError* e) {
            if (!img) { hook_send(cc, reply_err(rid, e ? str_of(e.localizedDescription) : "no snapshot")); return; }
            CGImageRef cg = [img CGImageForProposedRect:nullptr context:nil hints:nil];
            NSBitmapImageRep* rep = cg ? [[NSBitmapImageRep alloc] initWithCGImage:cg] : nil;
            NSData* png = rep ? [rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}] : nil;
            bool saved = png && [png writeToFile:ns_of(p) atomically:YES];
            J r = J::obj();
            r.set("w", rep ? (double)rep.pixelsWide : 0.0);
            r.set("h", rep ? (double)rep.pixelsHigh : 0.0);
            r.set("saved", saved);
            hook_send(cc, reply_ok(rid, dn::dump(r)));
        }];
    }
    else if (what == "ground") {
        J r = J::obj();
        r.set("view", hex_of(g_view.underPageBackgroundColor));
        r.set("window", g_ground_dark ? "night" : "day");
        r.set("window_colour", hex_of(g_win.backgroundColor));
        r.set("system_dark", g_sys_dark);
        r.set("view_shown", g_revealed);
        hook_send(c, reply_ok(rid, dn::dump(r)));
    }
    else if (what == "press") {
        int clicks = (int)m.num("clicks", 1);
        if (!g_view || (clicks != 1 && clicks != 2)) { hook_send(c, reply_err(rid, "no press")); return; }
        post_press(m.num("x"), m.num("y"), clicks, m.str("button") == "right");
        dispatch_async(dispatch_get_main_queue(), ^{ hook_send(cc, reply_ok(rid, "{\"posted\":true}")); });   // after the events
    }
    else if (what == "key") {
        post_key((int)m.num("code"), m.str("chars"), mods_of(m.get("mods")));
        dispatch_async(dispatch_get_main_queue(), ^{ hook_send(cc, reply_ok(rid, "{\"posted\":true}")); });
    }
    else if (what == "focus") {
        bring_forward();
        dispatch_async(dispatch_get_main_queue(), ^{
            J r = J::obj(); r.set("key", (bool)g_win.keyWindow); r.set("app_active", (bool)NSApp.active);
            hook_send(cc, reply_ok(rid, dn::dump(r)));
        });
    }
    else if (what == "fullscreen") {             // into or out of full screen, as the green light does
        [g_win toggleFullScreen:nil];
        hook_send(c, reply_ok(rid, "{\"asked\":true}"));
    }
    else if (what == "menus") hook_send(c, reply_ok(rid, dn::dump(menus_json())));
    else if (what == "link") {                    // 137.4, 142: an address given as LaunchServices gives one
        // this copy of the address is wiped (140.6); the request's own line and its parsed form are a test's, with a
        // made-up invite, and are not (named: the hook is there with --test only)
        string a = m.str("address");
        link_from_outside(a);
        dnlink::wipe(a);
        hook_send(c, reply_ok(rid, "{\"given\":true}"));
    }
    else if (what == "menu") {
        int s = menu_send(m.str("item"));
        J r = J::obj(); r.set("found", s >= 0); r.set("sent", s == 1);
        hook_send(c, reply_ok(rid, dn::dump(r)));
    }
    else if (what == "status") hook_send(c, reply_ok(rid, dn::dump(status_json())));
    else if (what == "status_press") {            // the frame's own rule for a press, with no pointer (139.11)
        status_press(m.str("button") == "right", false);
        dispatch_async(dispatch_get_main_queue(), ^{ hook_send(cc, reply_ok(rid, "{\"pressed\":true}")); });
    }
    else if (what == "status_menu") {
        int s = status_menu_send(m.str("item"));
        J r = J::obj(); r.set("found", s >= 0); r.set("sent", s == 1);
        hook_send(c, reply_ok(rid, dn::dump(r)));
    }
    // 141.7 (round P144): the rest of M3b
    else if (what == "clip") hook_send(c, reply_ok(rid, dn::dump(clip_json())));
    else if (what == "place") hook_send(c, reply_ok(rid, dn::dump(place_json())));
    else if (what == "panel") hook_send(c, reply_ok(rid, dn::dump(panel_json())));
    else if (what == "move") {                    // the window moved and sized, as a drag's end leaves it
        if (!(m.num("w") > 0) || !(m.num("h") > 0)) { hook_send(c, reply_err(rid, "no size")); return; }
        place_move(m.num("x"), m.num("y"), m.num("w"), m.num("h"));
        dispatch_async(dispatch_get_main_queue(), ^{ hook_send(cc, reply_ok(rid, dn::dump(place_json()))); });
    }
    else if (what == "zoom") {                    // the green light's zoom, on or off
        place_zoom();
        dispatch_async(dispatch_get_main_queue(), ^{ hook_send(cc, reply_ok(rid, dn::dump(place_json()))); });
    }
    else if (what == "panel_end") {               // the open save panel's own button: "ok" true is Save, false is Cancel
        bool was = panel_end(m.flag("ok"));
        J r = J::obj(); r.set("was_open", was);
        dispatch_async(dispatch_get_main_queue(), ^{ hook_send(cc, reply_ok(rid, dn::dump(r))); });
    }
    else hook_send(c, reply_err(rid, "unknown"));
}

// each connection read on a thread of its own; each line handled on the main thread
static void hook_reader(std::shared_ptr<HookConn> c) {
    string in;
    std::vector<char> b(1 << 16);
    while (!c->dead) {
        ssize_t n = recv(c->fd, b.data(), b.size(), 0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        in.append(b.data(), (size_t)n);
        size_t s = 0, k;
        while ((k = in.find('\n', s)) != string::npos) {
            string line = in.substr(s, k - s);
            s = k + 1;
            dispatch_async(dispatch_get_main_queue(), ^{ hook_line(c, line); });
        }
        in.erase(0, s);
        if (in.size() > (8u << 20)) break;       // a line too long: closed
    }
    dispatch_async(c->q, ^{ c->dead = true; close(c->fd); });   // after every reply already queued
}
static void hook_accept() {
    while (true) {
        int cf = accept(g_hook_fd, nullptr, nullptr);
        if (cf < 0) return;
        fcntl(cf, F_SETFD, FD_CLOEXEC);
        fcntl(cf, F_SETFL, fcntl(cf, F_GETFL) & ~O_NONBLOCK);
        no_sigpipe(cf);
        if (!peer_is_me(cf)) { close(cf); continue; }
        auto c = std::make_shared<HookConn>();
        c->fd = cf;
        c->q = dispatch_queue_create("org.deepnile.shell.hook", DISPATCH_QUEUE_SERIAL);
        std::thread(hook_reader, c).detach();
    }
}
static void hook_listen() {
    g_hook_fd = listen_in_run("shell-test.sock");
    if (g_hook_fd < 0) { log_line("FAILED", "the test hook cannot listen"); return; }
    g_hook_src = listen_source(g_hook_fd, ^{ hook_accept(); });
    log_line("TEST", "the test hook listens (a test: --test)");
}
static void hook_close() {
    if (g_hook_src) { dispatch_source_cancel(g_hook_src); g_hook_src = nil; }
    if (g_hook_fd >= 0) { close(g_hook_fd); unlinkat(g_run_fd, "shell-test.sock", 0); }
    g_hook_fd = -1;
}
