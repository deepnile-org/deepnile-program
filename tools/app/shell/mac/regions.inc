// The page's bar as the title bar, and the Mac's own three lights (docs/program-spec.md 77; MC-I3). Included by
// dn_shell.mm before view.inc.
// - The page says where its bar is ({"shell":"regions","drag":[...],"nodrag":[...]}, section 75's message).
// - A local event monitor sees each left press in the window before any view: on the lights or the window's edges it is
//   the system's; inside a drag rectangle and outside every no-drag one it is the frame's (a move by
//   performWindowDragWithEvent:, or the owner's double-click action); anything else is the page's, untouched.
// - The lights stay where AppKit puts them, at the side of the page's direction; the page is told their rectangle
//   ({"shell":"platform","os":"macos","lights":[x,y,w,h]}) so its bar keeps their room.

static std::vector<dnmac::Rect> g_drag, g_nodrag;
static int g_regions_seen = 0;               // the regions messages taken (the hook says it)
static int g_moves = 0, g_dbl_zoom = 0, g_dbl_min = 0, g_dbl_none = 0, g_routed = 0;   // what the presses asked
static id g_monitor = nil;
static bool g_swallow = false;               // the rest of a press the frame took: its drags and its release
static bool g_route = false;                 // the rest of a press the frame hands to the web view itself
static string g_last_platform;

// the three lights' union in the page's CSS pixels; false in full screen (they are not in the bar then) or when AppKit
// has not laid them out yet
static bool lights_rect(dnmac::Rect& out) {
    if (!g_win || !g_view || (g_win.styleMask & NSWindowStyleMaskFullScreen)) return false;
    NSRect u = NSZeroRect;
    bool any = false;
    for (NSWindowButton k : {NSWindowCloseButton, NSWindowMiniaturizeButton, NSWindowZoomButton}) {
        NSButton* b = [g_win standardWindowButton:k];
        if (!b || b.hidden || !b.superview) continue;
        NSRect r = [g_view convertRect:[b convertRect:b.bounds toView:nil] fromView:nil];   // the button's, in the view's points
        u = any ? NSUnionRect(u, r) : r;
        any = true;
    }
    if (!any || u.size.width <= 0 || u.size.height <= 0) return false;
    out = dnmac::css_rect(g_view.bounds.size.height, g_view.isFlipped, u.origin.x, u.origin.y, u.size.width, u.size.height);
    return true;
}
static bool is_light(NSView* v) {
    for (NSWindowButton k : {NSWindowCloseButton, NSWindowMiniaturizeButton, NSWindowZoomButton}) {
        NSButton* b = [g_win standardWindowButton:k];
        if (b && (v == b || [v isDescendantOf:b])) return true;
    }
    return false;
}
// the page told where the lights are: at each load and hello_state (always), else only when it changed
static void tell_platform(bool always) {
    dnmac::Rect L{0, 0, 0, 0};
    bool have = lights_rect(L);
    string msg = dnmac::platform_msg(have, L);
    if (!always && msg == g_last_platform) return;
    g_last_platform = msg;
    to_page(msg);
}

// the lights' side: where macOS puts them for this program (NSWindow's windowTitlebarLayoutDirection is read-only:
// P82, the SDK's NSWindow.h). The page's direction is read by the frame's own evaluation after each regions message
// (frame.js sends one at each change of dir or lang); a page whose direction differs from the lights' side is logged
// once a change, and the page is told the lights' real place, so its bar pads the right side
static string g_dir_logged;
// E.19 (a), decided 4 Dec (round P92, the founder's (b)): the program's own language kept as its AppleLanguages, the
// key System Settings' per-app language writes, in the program's own domain alone; its menus and the system's dialogs
// follow it at the next start. The lights do not: they follow the Mac's own language (found 5 Dec, round P104,
// program-spec 109.5). Never outside the bundle, never under --test (a suite does not change the Mac's defaults)
static void keep_language(NSString* lang) {
    NSString* want = [lang isKindOfClass:[NSString class]] && ([lang caseInsensitiveCompare:@"ar"] == NSOrderedSame ||
                     [[lang lowercaseString] hasPrefix:@"ar-"]) ? @"ar" : @"en";
    menus_follow([want isEqualToString:@"ar"]);   // 137.8: the menu bar follows the page's language at once
    NSString* bid = NSBundle.mainBundle.bundleIdentifier;
    if (!bid.length) return;
    NSUserDefaults* d = [NSUserDefaults standardUserDefaults];
    id now = [d persistentDomainForName:bid][@"AppleLanguages"];
    if ([now isKindOfClass:[NSArray class]] && [(NSArray*)now count] == 1 && [((NSArray*)now)[0] isEqual:want]) return;
    static NSString* said = nil;
    if (g_test) {
        if (![said isEqual:want]) log_line("PHASE", string("the program's language for macOS would be ") + want.UTF8String + " (--test: not written)");
        said = want;
        return;
    }
    [d setObject:@[want] forKey:@"AppleLanguages"];
    log_line("PHASE", string("the program's language for macOS is now ") + want.UTF8String +
             ": its menus and the system's dialogs follow at its next start; the lights stay on the side of the Mac's own language");
}
static void follow_direction() {
    if (!g_view) return;
    [g_view evaluateJavaScript:@"[document.documentElement.dir, document.documentElement.lang]" completionHandler:^(id v, NSError* e) {
        (void)e;
        NSArray* a = [v isKindOfClass:[NSArray class]] && [(NSArray*)v count] == 2 ? (NSArray*)v : nil;
        id r = a ? a[0] : nil;
        if (a) keep_language(a[1]);
        bool rtl = [r isKindOfClass:[NSString class]] && [(NSString*)r caseInsensitiveCompare:@"rtl"] == NSOrderedSame;
        bool lights_right = g_win && g_win.windowTitlebarLayoutDirection == NSUserInterfaceLayoutDirectionRightToLeft;
        string now = string(rtl ? "rtl" : "ltr") + (lights_right ? "/right" : "/left");
        if (now != g_dir_logged) {
            g_dir_logged = now;
            log_line("PHASE", string("the page is ") + (rtl ? "right to left" : "left to right") + "; the lights at the " +
                     (lights_right ? "right" : "left") + " (macOS's place for this program)");
        }
        tell_platform(false);
    }];
}
static void regions_from_page(const J& m) {
    std::vector<dnmac::Rect> d, n;
    if (!dnmac::rects_of(m.get("drag"), d) || !dnmac::rects_of(m.get("nodrag"), n)) return;   // anything else: ignored
    g_drag = d; g_nodrag = n;
    g_regions_seen++;
    follow_direction();
}
static void regions_clear() { g_drag.clear(); g_nodrag.clear(); }

// two clicks in the bar: what the owner set in System Settings (Desktop & Dock, "Double-click a window's title bar
// to"), read at each double click; the argument domain (-AppleActionOnDoubleClick Minimize) stands in for it in a test
static void double_click() {
    NSUserDefaults* d = [NSUserDefaults standardUserDefaults];
    NSString* v = [d stringForKey:@"AppleActionOnDoubleClick"];
    int legacy = [d objectForKey:@"AppleMiniaturizeOnDoubleClick"] ? ([d boolForKey:@"AppleMiniaturizeOnDoubleClick"] ? 1 : 0) : -1;
    string vs = str_of(v);
    dnmac::Dbl a = dnmac::dbl_action(v ? vs.c_str() : nullptr, legacy);
    if (a == dnmac::DCLICK_ZOOM) { g_dbl_zoom++; [g_win performZoom:nil]; }
    else if (a == dnmac::DCLICK_MIN) { g_dbl_min++; [g_win performMiniaturize:nil]; }
    else g_dbl_none++;
}

// each left press, its drags and its release, before any view (77; MC-I3)
static NSEvent* on_mouse(NSEvent* e) {
    if (!g_view || e.window != g_win) return e;
    NSEventType t = e.type;
    if (t == NSEventTypeLeftMouseDragged || t == NSEventTypeLeftMouseUp) {
        if (g_swallow) { if (t == NSEventTypeLeftMouseUp) g_swallow = false; return nil; }
        if (g_route) {
            if (t == NSEventTypeLeftMouseDragged) [g_view mouseDragged:e];
            else { [g_view mouseUp:e]; g_route = false; }
            return nil;
        }
        return e;
    }
    if (t != NSEventTypeLeftMouseDown) return e;
    g_swallow = g_route = false;                 // a new press: nothing of an earlier one is left
    NSPoint pv = [g_view convertPoint:e.locationInWindow fromView:nil];
    double w = g_view.bounds.size.width, h = g_view.bounds.size.height;
    double x = pv.x, y = g_view.isFlipped ? pv.y : h - pv.y;
    dnmac::Rect L{0, 0, 0, 0};
    bool have = lights_rect(L);
    bool fs = (g_win.styleMask & NSWindowStyleMaskFullScreen) != 0;
    dnmac::Zone z = dnmac::press_zone(x, y, w, h, have, L, g_drag, g_nodrag, fs);
    if (z == dnmac::Z_DRAG) {                    // the frame's: the page never sees it, nor its drags and release
        g_swallow = true;
        bool marked = g_test && e.eventNumber == HOOK_MARK;   // the hook's own press: counted, no real drag
        if (e.clickCount == 2) double_click();
        else if (e.clickCount == 1) {
            g_moves++;
            if (!marked) {
                if (!(e.modifierFlags & NSEventModifierFlagCommand)) bring_forward();   // a ⌘-drag moves it from behind
                [g_win performWindowDragWithEvent:e];
            }
        }
        return nil;
    }
    if (z == dnmac::Z_PAGE && g_win.keyWindow) {
        // AppKit's transparent title bar lies over the page's top 28 points: if it would take this press (the frame
        // view's hit is neither the page nor a light), the frame hands the press to the page itself (77's safety)
        NSView* frame_view = g_win.contentView.superview;
        NSView* hit = frame_view ? [frame_view hitTest:e.locationInWindow] : nil;
        if (hit && hit != g_view && ![hit isDescendantOf:g_view] && !is_light(hit)) {
            if (!g_routed++) log_line("ROUTED", "a press on the page under the title bar would have gone to AppKit's title bar: handed to the page by the frame");
            g_route = true;
            [g_win makeFirstResponder:g_view];
            [g_view mouseDown:e];
            return nil;
        }
    }
    return e;                                    // the page's (or the system's: the lights, the edges), untouched
}
static void regions_attach() {
    g_monitor = [NSEvent addLocalMonitorForEventsMatchingMask:(NSEventMaskLeftMouseDown | NSEventMaskLeftMouseDragged | NSEventMaskLeftMouseUp)
                                                       handler:^NSEvent*(NSEvent* e) { return on_mouse(e); }];
    if (!g_monitor) log_line("FAILED", "no event monitor: the page's bar cannot move the window");
}
