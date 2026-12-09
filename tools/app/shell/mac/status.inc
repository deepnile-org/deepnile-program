// The icon in the menu bar and its flyout (docs/program-spec.md 139; sections 39 and 122 as the Mac has them; round
// P141). Included by dn_shell.mm after the menu bar's own code: it uses menu_item() and the menus' language.
// - The item: an NSStatusItem, only in a frame started with --background (SI-I1), its image a template (SI-I2).
// - The primary press opens our own flyout under it: a borderless panel with the tray page (ui/tray/index.html) in a
//   second web view, made as the main one (the same scheme handler, content rules and refusals). Its requests reach
//   the engine through the frame's one channel, their ids moved by FLY_ID; the answers come back to it (F-I2).
// - The secondary press opens the short menu of 106 and 122, in the menu bar's language (137.8).
// - The frame's own watch of the share state (dnmac::ShareWatch) gives the menu its pause line and the item its look.
// The rules that need no window (the place, the press, the ids, the watch, the menu's layout) are shell_pure.h's.
// Written on 9 Dec 2026 with no Mac at hand: NEVER COMPILED. 139.16 lists what its first build and run must check.

#include "status_icons.h"                    // the two looks as PNG bytes (make_status_icons.py)

static const double FLY_RADIUS = 24.0;       // the kit's panel radius: the page's state box sits 16 px inside with 8

@interface DNStatus : NSObject
- (void)press:(id)sender;
- (void)openMain:(id)sender;
- (void)openSharing:(id)sender;
- (void)pauseHour:(id)sender;
- (void)shareAgain:(id)sender;
- (void)quitAll:(id)sender;
@end
// the flyout's window: borderless, and still able to hold the keys (a borderless window refuses them by default)
@interface DNFlyPanel : NSPanel
@end
@interface DNFlyDel : NSObject <NSWindowDelegate>
@end
@interface DNFlyNav : NSObject <WKNavigationDelegate, WKUIDelegate>
@end
@interface DNFlyMsg : NSObject <WKScriptMessageHandler>
@end

static NSStatusItem* g_item = nil;
static DNStatus* g_status = nil;
static NSImage* g_img_plain = nil;
static NSImage* g_img_paused = nil;
static int g_status_look = -1;               // -1 none set yet, 0 the plain mark, 1 the paused look (139.2)
static NSMenu* g_status_menu = nil;          // the short menu as last built (139.4)
static int g_status_presses = 0, g_status_menus = 0, g_status_stale = 0;
static bool g_press_known = false;           // the pointer's place at the press that opened the flyout or the menu
static NSPoint g_press_at = {0, 0};

static DNFlyPanel* g_fly = nil;
static DNWebView* g_fly_view = nil;
static WKUserContentController* g_fly_ucc = nil;
static DNFlyNav* g_fly_nav = nil;
static DNFlyMsg* g_fly_msg = nil;
static DNFlyDel* g_fly_del = nil;
static bool g_fly_made = false, g_fly_ready = false, g_fly_want = false, g_fly_failed = false;
static bool g_fly_up = false;                // shown (set before it is ordered in, cleared before it is ordered out)
static double g_fly_h = 320;                 // the page's height in points; it says when it changes
static int64_t g_fly_focus_closed = -100000; // when the focus last closed it: the press on the item may have taken it
static int g_fly_opens = 0, g_fly_closes = 0, g_fly_routed = 0;
static string g_fly_why;                     // why it last closed
static dnmac::FlyAt g_fly_at{0, 0, -1, dnmac::FLY_BY_CORNER};
static id g_fly_monitor = nil;               // the watch of presses outside the program, only while it is shown
static id g_fly_space_obs = nil;
static id g_fly_screens_obs = nil;

static void fly_hide(const char* why);
static void fly_show();
static void make_fly();
static void quit_all();
static void status_look_set();
static void status_menu_build();

static DNWebView* fly_page() { return g_fly_view; }

// ---------------------------------------------------------------- the flyout's page: messages both ways

static void to_fly(const string& json) {      // as to_page: the page's own __dnFrame takes it once bridge.js ran
    if (!g_fly_view) return;
    if (!dnmac::utf8_valid(json)) { log_line("REFUSED", "a line that is not UTF-8 was not given to the flyout's page"); return; }
    [g_fly_view evaluateJavaScript:ns_of(dnmac::to_page_script(json)) completionHandler:nil];
}
// the engine's state and the frame's version; `update` is 124's word for this copy (the tray page does not read it yet)
static void fly_hello() {
    J s = J::obj(); s.set("shell", "engine");
    int es = g_es;
    s.set("state", es == ES_UP ? "up" : es == ES_UPDATE ? "update" : "down");
    to_fly(dn::dump(s));
    J v = J::obj(); v.set("shell", "fly_version"); v.set("version", VERSION); v.set("update", update_word_here());
    to_fly(dn::dump(v));
}
// an engine line: to the flyout when its id or its watch's id is the flyout's, else to the main window as it came
// (F-I2, SI-I5). Parsed only once the flyout has a page: before that no line can be its own
static void route_line(const string& line) {
    if (g_fly_view) {
        J m;
        string out;
        if (dn::parse(line, m) && dnmac::fly_line(m, out)) { g_fly_routed++; to_fly(out); return; }
    }
    to_page(line);
}

// ---------------------------------------------------------------- the frame's own watch of the share state (139.5)

static void share_said() {                    // the watch's lines to the log; the item's look follows the state
    for (auto& s : g_sharew.say) log_line("SHARE", s);
    g_sharew.say.clear();
    status_look_set();
}
// an engine line, on the main queue: the frame's own (the watch's answer, its events, the pause's answer) taken here
static bool share_line(const string& line) {
    if (line.find("99999999") == string::npos) return false;
    J m;
    if (!dn::parse(line, m) || !m.is_obj()) return false;
    if (!g_sharew.take(m, g_es == ES_UP, mono_ms())) return false;
    share_said();
    return true;
}
static void share_down() { g_sharew.down(); share_said(); }   // the channel ended: not known

// ---------------------------------------------------------------- where the flyout opens (139.7)

static std::vector<dnmac::Scr> screens_now() {
    std::vector<dnmac::Scr> ss;
    double thick = [NSStatusBar systemStatusBar].thickness;
    for (NSScreen* s in NSScreen.screens) {
        NSRect f = s.frame, v = s.visibleFrame;
        // the menu bar's height: a notch makes it taller (the top safe inset), a hidden bar leaves no gap
        double bar = std::max(thick, (double)s.safeAreaInsets.top);
        bar = std::max(bar, (double)(NSMaxY(f) - NSMaxY(v)));
        ss.push_back(dnmac::Scr{dnmac::Rect{f.origin.x, f.origin.y, f.size.width, f.size.height},
                                dnmac::Rect{v.origin.x, v.origin.y, v.size.width, v.size.height}, bar});
    }
    return ss;
}
// the item's rectangle on the screen: its button's own window's frame; false when macOS gives none
static bool icon_rect(dnmac::Rect& out) {
    NSWindow* w = g_item ? g_item.button.window : nil;
    if (!w || !g_item.visible) return false;
    NSRect f = w.frame;
    if (f.size.width <= 0 || f.size.height <= 0) return false;
    out = dnmac::Rect{f.origin.x, f.origin.y, f.size.width, f.size.height};
    return true;
}
static void fly_place_now() {
    if (!g_fly) return;
    dnmac::Rect icon{0, 0, 0, 0};
    bool known = icon_rect(icon);
    bool rtl = NSApp.userInterfaceLayoutDirection == NSUserInterfaceLayoutDirectionRightToLeft;
    g_fly_at = dnmac::fly_place(screens_now(), known, icon, g_press_known, g_press_at.x, g_press_at.y, dnmac::FLY_W, g_fly_h, rtl);
    [g_fly setFrame:NSMakeRect(g_fly_at.x, g_fly_at.y, dnmac::FLY_W, g_fly_h) display:YES];
    [g_fly invalidateShadow];
}
static void fly_ground() {                    // the window's ground (77's set_ground): the panel's and its view's
    if (!g_fly) return;
    NSColor* c = ground_colour(g_ground_dark);
    g_fly.contentView.layer.backgroundColor = c.CGColor;
    if (g_fly_view) g_fly_view.underPageBackgroundColor = c;
}

// ---------------------------------------------------------------- shown and hidden (139.8)

static void fly_hide(const char* why) {
    if (!g_fly_up) return;
    g_fly_up = false;                         // first: ordering it out makes it give the keys back
    if (g_fly_monitor) { [NSEvent removeMonitor:g_fly_monitor]; g_fly_monitor = nil; }
    [g_fly orderOut:nil];
    if (g_item) [g_item.button highlight:NO];
    g_fly_closes++;
    g_fly_why = why;
    log_line("FLYOUT", string("closed (") + why + ")");
}
static void fly_load() {
    NSURL* u = [NSURL URLWithString:ns_of(BASE + "tray/index.html")];
    if (u && g_fly_view) [g_fly_view loadRequest:[NSURLRequest requestWithURL:u]];
}
static void fly_show() {
    if (g_quitting) return;
    if (!g_fly_made) { g_fly_want = true; make_fly(); return; }
    if (!g_fly_ready) {                       // its page is loading: shown when it has; one that failed is loaded again
        g_fly_want = true;
        if (g_fly_failed) { g_fly_failed = false; fly_load(); }
        return;
    }
    fly_place_now();
    g_fly_up = true;
    [g_fly makeKeyAndOrderFront:nil];         // a non-activating panel: the keys, and the program stays where it was
    [g_fly orderFrontRegardless];
    [g_fly makeFirstResponder:g_fly_view];
    if (!g_fly_monitor)                       // a mouse button down in another program, on the desktop or in the bar
        g_fly_monitor = [NSEvent addGlobalMonitorForEventsMatchingMask:(NSEventMaskLeftMouseDown | NSEventMaskRightMouseDown | NSEventMaskOtherMouseDown)
                                                               handler:^(NSEvent* e) { (void)e; fly_hide("a press outside it"); }];
    dispatch_async(dispatch_get_main_queue(), ^{ if (g_fly_up && g_item) [g_item.button highlight:YES]; });   // after the press's own
    to_fly("{\"shell\":\"fly_open\"}");
    g_fly_opens++;
    log_line("FLYOUT", "opened");
}

@implementation DNFlyPanel
- (BOOL)canBecomeKeyWindow { return YES; }
- (BOOL)canBecomeMainWindow { return NO; }
// Escape when the page does not hold the keys (the page's own listener sends fly_close when it does)
- (void)cancelOperation:(id)sender { (void)sender; fly_hide("Escape"); }
@end

@implementation DNFlyDel
// it closes when the keys leave it: another window of the program, or another program
- (void)windowDidResignKey:(NSNotification*)note {
    (void)note;
    if (!g_fly_up) return;
    g_fly_focus_closed = mono_ms();
    fly_hide("the focus left it");
}
@end

// ---------------------------------------------------------------- Quit DeepNile (139.9; section 39)

// the engine asked to stop (sharing stops), then the frame ends and its item goes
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
        if (what == "fly_size") { g_fly_h = dnmac::fly_height(m.num("h", 320)); fly_place_now(); }
        else if (what == "fly_close") fly_hide("Escape");
        else if (what == "fly_open_main") {      // "Open DeepNile", or its Settings button
            bool settings = m.str("place") == "settings";
            fly_hide(settings ? "Settings" : "Open DeepNile");
            show_window();
            if (settings) to_page("{\"shell\":\"go\",\"place\":\"settings\"}");
        }
        else if (what == "fly_quit") quit_all();
        else if (what == "start_engine") { if (g_es == ES_DOWN) start_engine("started by the flyout's request"); }
        else if (what == "update_now") { fly_hide("Restart to update"); upd_now(); }   // 42.4c, 93.4
        else if (what == "hello_state") fly_hello();
        return;
    }
    string out, code, key;
    J rid = m.get("id") ? *m.get("id") : J();
    if (!dnmac::fly_request(m, g_es, out, code, key)) { to_fly(dnmac::refusal(rid, code, key)); return; }
    if (!chan_write(out)) to_fly(dnmac::refusal(rid, "not_ready", "err.f01"));
}

// ---------------------------------------------------------------- the flyout's page: its loads and its refusals (P-I4)

static void fly_failed(const string& why) {   // 39: the press shows the main window instead
    g_fly_ready = false;
    g_fly_failed = true;
    log_line("FLYOUT", "its page did not load (" + dnmac::printable(why, 120) + "): the press shows the main window");
    if (g_fly_want) { g_fly_want = false; show_window(); }
}
static void fly_load_error(NSError* e) {
    if (!e) return;
    if ([e.domain isEqualToString:NSURLErrorDomain] && e.code == NSURLErrorCancelled) return;   // a navigation that went on
    if ([e.domain isEqualToString:@"WebKitErrorDomain"] && e.code == 102) return;                // our own refusal (the policy)
    fly_failed(str_of(e.localizedDescription));
}

@implementation DNFlyNav
- (void)webView:(WKWebView*)webView decidePolicyForNavigationAction:(WKNavigationAction*)action
                                                    decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    (void)webView;
    if (action.shouldPerformDownload) { log_line("REFUSED", "a download (the flyout)"); decide(WKNavigationActionPolicyCancel); return; }
    if (!action.targetFrame) { log_line("REFUSED", "a new window (the flyout)"); decide(WKNavigationActionPolicyCancel); return; }
    if (!dnmac::allowed_nav(str_of(action.request.URL.absoluteString), BASE)) {
        log_line("REFUSED", "a navigation away from the program's pages (the flyout)");
        decide(WKNavigationActionPolicyCancel);
        return;
    }
    decide(WKNavigationActionPolicyAllow);
}
- (void)webView:(WKWebView*)webView decidePolicyForNavigationResponse:(WKNavigationResponse*)response
                                                      decisionHandler:(void (^)(WKNavigationResponsePolicy))decide {
    (void)webView;
    if (!response.canShowMIMEType) { log_line("REFUSED", "a download (the flyout)"); decide(WKNavigationResponsePolicyCancel); return; }
    // the scheme's own 404 (the tray page missing from ui/) is a page that did not load, not an empty flyout
    if (response.forMainFrame && [response.response isKindOfClass:[NSHTTPURLResponse class]]
        && ((NSHTTPURLResponse*)response.response).statusCode != 200) {
        decide(WKNavigationResponsePolicyCancel);
        fly_failed("the tray page is not in the pages' folder");
        return;
    }
    decide(WKNavigationResponsePolicyAllow);
}
- (void)webView:(WKWebView*)webView navigationAction:(WKNavigationAction*)action didBecomeDownload:(WKDownload*)download {
    (void)webView; (void)action;
    [download cancel:nil];
    log_line("REFUSED", "a download (the flyout)");
}
- (void)webView:(WKWebView*)webView navigationResponse:(WKNavigationResponse*)response didBecomeDownload:(WKDownload*)download {
    (void)webView; (void)response;
    [download cancel:nil];
    log_line("REFUSED", "a download (the flyout)");
}
- (void)webView:(WKWebView*)webView didFinishNavigation:(WKNavigation*)navigation {
    (void)webView; (void)navigation;
    bool first = !g_fly_ready;
    g_fly_ready = true;
    g_fly_failed = false;
    fly_hello();                              // its scripts have all run now: the state and the version again
    if (first) log_line("FLYOUT", "its page loaded");
    if (g_fly_want) { g_fly_want = false; fly_show(); }
}
- (void)webView:(WKWebView*)webView didFailProvisionalNavigation:(WKNavigation*)navigation withError:(NSError*)error {
    (void)webView; (void)navigation;
    fly_load_error(error);
}
- (void)webView:(WKWebView*)webView didFailNavigation:(WKNavigation*)navigation withError:(NSError*)error {
    (void)webView; (void)navigation;
    fly_load_error(error);
}
// its page's process lost: closed, noted, loaded again; the next press shows it
- (void)webViewWebContentProcessDidTerminate:(WKWebView*)webView {
    (void)webView;
    log_line("WEBVIEW", "the flyout's page's process ended (crashed, or ended by the system): its page loaded again");
    J n = J::obj(); n.set("kind", "frame.webview"); n.set("code", 1.0); frame_note(n);
    fly_hide("its page's process ended");
    g_fly_ready = false;
    fly_load();
}
- (WKWebView*)webView:(WKWebView*)webView createWebViewWithConfiguration:(WKWebViewConfiguration*)configuration
                                                  forNavigationAction:(WKNavigationAction*)action windowFeatures:(WKWindowFeatures*)features {
    (void)webView; (void)configuration; (void)action; (void)features;
    log_line("REFUSED", "a new window (the flyout)");
    return nil;
}
- (void)webView:(WKWebView*)webView requestMediaCapturePermissionForOrigin:(WKSecurityOrigin*)origin initiatedByFrame:(WKFrameInfo*)frame
                                                                     type:(WKMediaCaptureType)type decisionHandler:(void (^)(WKPermissionDecision))decide {
    (void)webView; (void)origin; (void)frame; (void)type;
    g_perms_refused++;
    log_line("REFUSED", "a permission: media (the flyout)");
    decide(WKPermissionDecisionDeny);
}
// the tray page has no file field: no open panel, ever
- (void)webView:(WKWebView*)webView runOpenPanelWithParameters:(WKOpenPanelParameters*)parameters initiatedByFrame:(WKFrameInfo*)frame
                                             completionHandler:(void (^)(NSArray<NSURL*>*))done {
    (void)webView; (void)parameters; (void)frame;
    g_panels_refused++;
    log_line("REFUSED", "an open panel (the flyout)");
    done(nil);
}
@end

@implementation DNFlyMsg
// only the program's own page speaks to the frame: the flyout's view, its main frame, the origin deepnile://app, a string
- (void)userContentController:(WKUserContentController*)controller didReceiveScriptMessage:(WKScriptMessage*)message {
    (void)controller;
    if (message.webView != g_fly_view || !message.frameInfo.isMainFrame) return;
    WKSecurityOrigin* o = message.frameInfo.securityOrigin;
    bool origin_ours = [o.protocol isEqualToString:@"deepnile"] && [o.host isEqualToString:@"app"];
    bool address_ours = dnmac::allowed_nav(str_of(message.frameInfo.request.URL.absoluteString), BASE)
                        && str_of(message.frameInfo.request.URL.absoluteString) != "about:blank";
    if (!origin_ours && !address_ours) return;
    if (![message.body isKindOfClass:[NSString class]]) return;
    NSData* d = [(NSString*)message.body dataUsingEncoding:NSUTF8StringEncoding];
    if (!d || !d.length) return;
    from_fly(string((const char*)d.bytes, d.length));
}
@end

// made at the first press, once the content rules are compiled (SI-I6: no page of the frame's without them)
static void make_fly() {
    if (g_fly_made) return;
    if (!g_rules) return;                     // fly_rules_ready makes it when they are
    g_fly_nav = [[DNFlyNav alloc] init];
    g_fly_msg = [[DNFlyMsg alloc] init];
    g_fly_del = [[DNFlyDel alloc] init];
    WKWebViewConfiguration* cfg = [[WKWebViewConfiguration alloc] init];
    cfg.websiteDataStore = [WKWebsiteDataStore nonPersistentDataStore];   // nothing of the web view's on disk (77)
    g_fly_ucc = [[WKUserContentController alloc] init];
    [g_fly_ucc addScriptMessageHandler:g_fly_msg name:@"dn"];
    [g_fly_ucc addUserScript:[[WKUserScript alloc] initWithSource:ns_of(dnmac::NO_WEBRTC) injectionTime:WKUserScriptInjectionTimeAtDocumentStart
                                                  forMainFrameOnly:NO]];
    [g_fly_ucc addContentRuleList:g_rules];
    cfg.userContentController = g_fly_ucc;
    [cfg setURLSchemeHandler:g_scheme forURLScheme:@"deepnile"];   // the main view's own handler: it keeps no state
    WKPreferences* p = [[WKPreferences alloc] init];
    p.javaScriptCanOpenWindowsAutomatically = NO;
    p.fraudulentWebsiteWarningEnabled = NO;
    p.tabFocusesLinks = YES;
    p.elementFullscreenEnabled = NO;
    cfg.preferences = p;
    cfg.mediaTypesRequiringUserActionForPlayback = WKAudiovisualMediaTypeAll;
#if defined(__MAC_15_0) && __MAC_OS_X_VERSION_MAX_ALLOWED >= __MAC_15_0
    if (@available(macOS 15.0, *)) {          // as view.inc: another program's AI stays out
        if ([cfg respondsToSelector:NSSelectorFromString(@"setWritingToolsBehavior:")])
            [cfg setValue:@(NSWritingToolsBehaviorNone) forKey:@"writingToolsBehavior"];
    }
#endif
    NSRect r = NSMakeRect(0, 0, dnmac::FLY_W, g_fly_h);
    g_fly_view = [[DNWebView alloc] initWithFrame:r configuration:cfg];
    if (!g_fly_view) { log_line("FLYOUT", "no web view: the press shows the main window"); g_fly_want = false; show_window(); return; }
    g_fly_view.navigationDelegate = g_fly_nav;
    g_fly_view.UIDelegate = g_fly_nav;
    g_fly_view.allowsBackForwardNavigationGestures = NO;
    g_fly_view.allowsMagnification = NO;
    g_fly_view.allowsLinkPreview = NO;
    g_fly_view.pageZoom = 1.0;
    if (@available(macOS 13.3, *)) g_fly_view.inspectable = NO;
    g_fly = [[DNFlyPanel alloc] initWithContentRect:r styleMask:(NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel)
                                            backing:NSBackingStoreBuffered defer:NO];
    if (!g_fly) { g_fly_view = nil; log_line("FLYOUT", "no window: the press shows the main window"); g_fly_want = false; show_window(); return; }
    g_fly_made = true;
    g_fly.releasedWhenClosed = NO;
    g_fly.title = @"DeepNile";
    g_fly.floatingPanel = YES;
    g_fly.becomesKeyOnlyIfNeeded = NO;
    g_fly.hidesOnDeactivate = NO;             // the program is rarely the active one while its flyout is shown
    g_fly.level = NSPopUpMenuWindowLevel;
    g_fly.opaque = NO;                        // the round corners: nothing painted outside them
    g_fly.backgroundColor = NSColor.clearColor;
    g_fly.hasShadow = YES;
    g_fly.movable = NO;
    g_fly.restorable = NO;
    g_fly.excludedFromWindowsMenu = YES;
    g_fly.collectionBehavior = NSWindowCollectionBehaviorMoveToActiveSpace | NSWindowCollectionBehaviorTransient
                             | NSWindowCollectionBehaviorIgnoresCycle | NSWindowCollectionBehaviorFullScreenAuxiliary;
    g_fly.delegate = g_fly_del;
    NSView* box = [[NSView alloc] initWithFrame:r];
    box.wantsLayer = YES;
    box.layer.cornerRadius = FLY_RADIUS;
    box.layer.masksToBounds = YES;
    g_fly_view.frame = box.bounds;
    g_fly_view.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    [box addSubview:g_fly_view];
    g_fly.contentView = box;
    fly_ground();
    log_line("FLYOUT", "made");
    fly_load();
}
static void fly_rules_ready() { if (g_fly_want && !g_fly_made) make_fly(); }

// ---------------------------------------------------------------- the item, its looks, its presses (139.1 to 139.3)

// the two representations (18 and 36 pixels) of one image of 18 points, marked a template: macOS colours it (SI-I2)
static NSImage* status_image(const unsigned char* one, size_t n1, const unsigned char* two, size_t n2) {
    NSImage* img = [[NSImage alloc] initWithSize:NSMakeSize(18, 18)];
    const unsigned char* bytes[2] = {one, two};
    size_t lens[2] = {n1, n2};
    int reps = 0;
    for (int i = 0; i < 2; i++) {
        NSBitmapImageRep* rep = [NSBitmapImageRep imageRepWithData:[NSData dataWithBytes:bytes[i] length:lens[i]]];
        if (!rep) continue;
        rep.size = NSMakeSize(18, 18);        // points: the 36 pixel one is the Retina screen's
        [img addRepresentation:rep];
        reps++;
    }
    if (!reps) return nil;
    [img setTemplate:YES];                    // by its setter: the property's own name is a C++ keyword
    return img;
}
static void status_look_set() {
    if (!g_item) return;
    int look = dnmac::status_look(g_sharew.state);
    if (look == g_status_look) return;
    NSImage* img = look && g_img_paused ? g_img_paused : g_img_plain;
    if (img) g_item.button.image = img;
    bool first = g_status_look < 0;
    g_status_look = look;
    if (!first) log_line("STATUS", look ? "the icon's look: paused" : "the icon's look: the plain mark");
}
// 139.4: built again at each opening, in the menu bar's language (137.8); each item keeps its English title
static void status_menu_build() {
    NSMenu* m = [[NSMenu alloc] initWithTitle:@"DeepNile"];
    m.autoenablesItems = NO;
    m.userInterfaceLayoutDirection = g_menus_ar ? NSUserInterfaceLayoutDirectionRightToLeft : NSUserInterfaceLayoutDirectionLeftToRight;
    for (int n : dnmac::status_menu(g_sharew.state)) {
        if (n == 3) { [m addItem:[NSMenuItem separatorItem]]; continue; }
        SEL act = n == 1 ? @selector(openMain:) : n == 2 ? @selector(openSharing:) : n == 5 ? @selector(pauseHour:)
                : n == 6 ? @selector(shareAgain:) : @selector(quitAll:);
        NSMenuItem* it = menu_item(ns_of(dnmac::status_word(n, false)), ns_of(dnmac::status_word(n, true)), act, nil, 0);
        it.target = g_status;
        it.tag = n;
        [m addItem:it];
    }
    g_status_menu = m;
}
// second: the right button, or Control with the left. by_mouse: a real press (the hook's and VoiceOver's have no pointer)
static void status_press(bool second, bool by_mouse) {
    if (!g_item || g_quitting) return;
    g_status_presses++;
    g_press_known = by_mouse;
    if (by_mouse) g_press_at = NSEvent.mouseLocation;
    if (second) {
        fly_hide("the icon's menu");
        status_menu_build();
        g_status_menus++;
        if (!by_mouse) return;                // the hook's press: built and counted, never opened on the screen (139.11)
        g_item.menu = g_status_menu;          // macOS draws it and places it under the item
        [g_item.button performClick:nil];     // returns when the menu has closed
        g_item.menu = nil;                    // the next primary press is the frame's again
        return;
    }
    dnmac::FlyPress p = dnmac::fly_press(g_fly_up, mono_ms(), g_fly_focus_closed);
    if (p == dnmac::FP_CLOSE) fly_hide("a press on the icon");
    else if (p == dnmac::FP_OPEN) fly_show();
}
// a menu item's action, on the main queue after the menu has closed (Quit ends the frame)
static void status_act(int n) {
    if (g_quitting) return;
    if (n == 1) { log_line("STATUS", "the menu's Open DeepNile"); fly_hide("Open DeepNile"); show_window(); }
    else if (n == 2) { log_line("STATUS", "the menu's Sharing"); if (!g_fly_up) fly_show(); }
    else if (n == 4) { log_line("STATUS", "the menu's Quit DeepNile"); quit_all(); }
    else if (n == 5 || n == 6) {              // only when the click matches the state as it is now (SI-I4)
        const char* name = dnmac::status_word(n, false);
        string line = dnmac::status_click(n, g_sharew.state, g_es == ES_UP);
        if (line.empty()) {
            g_status_stale++;
            log_line("STATUS", string("the menu's ") + name + " came after the state changed: nothing done");
            return;
        }
        log_line("STATUS", string("the menu's ") + name);
        if (!chan_write(line)) log_line("SHARE", "the menu's request was not written: the channel ended");
    }
}

@implementation DNStatus
- (void)press:(id)sender {
    (void)sender;
    NSEvent* e = NSApp.currentEvent;
    NSEventType t = e ? e.type : NSEventTypeApplicationDefined;
    bool left = t == NSEventTypeLeftMouseUp || t == NSEventTypeLeftMouseDown;
    bool right = t == NSEventTypeRightMouseUp || t == NSEventTypeRightMouseDown;
    bool second = right || (left && (e.modifierFlags & NSEventModifierFlagControl) != 0);
    status_press(second, left || right);
}
- (void)openMain:(id)sender { (void)sender; dispatch_async(dispatch_get_main_queue(), ^{ status_act(1); }); }
- (void)openSharing:(id)sender { (void)sender; dispatch_async(dispatch_get_main_queue(), ^{ status_act(2); }); }
- (void)pauseHour:(id)sender { (void)sender; dispatch_async(dispatch_get_main_queue(), ^{ status_act(5); }); }
- (void)shareAgain:(id)sender { (void)sender; dispatch_async(dispatch_get_main_queue(), ^{ status_act(6); }); }
- (void)quitAll:(id)sender { (void)sender; dispatch_async(dispatch_get_main_queue(), ^{ status_act(4); }); }
@end

// once, in a frame started with --background, before the channel's thread (g_status_on is read there)
static void status_start() {
    NSStatusBar* bar = [NSStatusBar systemStatusBar];
    g_item = [bar statusItemWithLength:NSSquareStatusItemLength];
    NSStatusBarButton* b = g_item ? g_item.button : nil;
    if (!b) {
        if (g_item) [bar removeStatusItem:g_item];
        g_item = nil;
        log_line("STATUS", "no icon: the menu bar gave none");
        return;
    }
    g_status = [[DNStatus alloc] init];
    g_item.autosaveName = @"org.deepnile.status";   // macOS keeps where its owner dragged it, under this name
    g_img_plain = status_image(DN_STATUS_18, sizeof DN_STATUS_18, DN_STATUS_36, sizeof DN_STATUS_36);
    g_img_paused = status_image(DN_STATUS_PAUSED_18, sizeof DN_STATUS_PAUSED_18, DN_STATUS_PAUSED_36, sizeof DN_STATUS_PAUSED_36);
    if (!g_img_plain) {                       // never expected: the name instead of an empty item
        g_item.length = NSVariableStatusItemLength;
        b.title = @"DeepNile";
        log_line("STATUS", "the icon's image could not be made: the item shows the name");
    }
    b.toolTip = @"DeepNile";
    [b setAccessibilityLabel:@"DeepNile"];
    b.target = g_status;
    b.action = @selector(press:);
    [b sendActionOn:(NSEventMaskLeftMouseUp | NSEventMaskRightMouseUp)];   // no menu of the item's own: both come here
    status_look_set();
    g_status_on = true;
    g_fly_space_obs = [[NSWorkspace sharedWorkspace].notificationCenter addObserverForName:NSWorkspaceActiveSpaceDidChangeNotification object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification* note) { (void)note; fly_hide("the space changed"); }];
    g_fly_screens_obs = [[NSNotificationCenter defaultCenter] addObserverForName:NSApplicationDidChangeScreenParametersNotification object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification* note) { (void)note; fly_hide("the screens changed"); }];
    log_line("STATUS", g_test ? "the icon is in the menu bar (a test's, for its run)" : "the icon is in the menu bar");
}
// the frame's end: the flyout away, the item taken out of the bar
static void status_close() {
    if (g_fly_monitor) { [NSEvent removeMonitor:g_fly_monitor]; g_fly_monitor = nil; }
    g_fly_up = false;
    if (g_fly) [g_fly orderOut:nil];
    if (!g_item) return;
    [[NSStatusBar systemStatusBar] removeStatusItem:g_item];
    g_item = nil;
    log_line("STATUS", "the icon taken away (the frame ends)");
}

// ---------------------------------------------------------------- the test hook's readings (139.11; --test only)

static J rect_json(const dnmac::Rect& r) { J a = J::arr(); a.push(r.x); a.push(r.y); a.push(r.w); a.push(r.h); return a; }
static J status_json() {
    J r = J::obj();
    J it = J::obj();
    NSWindow* iw = g_item ? g_item.button.window : nil;
    NSImage* img = g_item ? g_item.button.image : nil;
    it.set("made", g_item != nil);
    it.set("visible", g_item ? (bool)g_item.visible : false);
    it.set("on_screen", iw ? (iw.occlusionState & NSWindowOcclusionStateVisible) != 0 : false);
    dnmac::Rect ic{0, 0, 0, 0};
    if (icon_rect(ic)) it.set("rect", rect_json(ic)); else it.set("rect", J());
    it.set("look", g_status_look);
    it.set("template", img ? (bool)[img isTemplate] : false);
    it.set("points", img ? (double)img.size.width : 0.0);
    J px = J::arr();
    for (NSImageRep* rep in img.representations) px.push((double)rep.pixelsWide);
    it.set("pixels", px);
    it.set("tip", g_item ? str_of(g_item.button.toolTip) : string());
    it.set("presses", g_status_presses);
    it.set("menus", g_status_menus);
    it.set("stale", g_status_stale);
    r.set("item", it);
    r.set("share", g_sharew.state == dnmac::SH_PAUSED ? "paused" : g_sharew.state == dnmac::SH_SHARING ? "sharing" : "unknown");
    J items = J::arr();                           // the menu as it would open now
    if (g_item) {
        status_menu_build();
        for (NSMenuItem* mi in g_status_menu.itemArray) {
            J i = J::obj();
            if (mi.separatorItem) i.set("separator", true);
            else {
                i.set("title", str_of(mi.title));
                i.set("en", [mi.representedObject isKindOfClass:[NSString class]] ? str_of((NSString*)mi.representedObject) : string());
                i.set("n", (int)mi.tag);
            }
            items.push(i);
        }
    }
    r.set("menu", items);
    r.set("menu_ar", g_menus_ar);
    r.set("menu_rtl", g_status_menu ? g_status_menu.userInterfaceLayoutDirection == NSUserInterfaceLayoutDirectionRightToLeft : false);
    J f = J::obj();
    f.set("made", g_fly_made);
    f.set("ready", g_fly_ready);
    f.set("shown", g_fly_up);
    f.set("visible", g_fly ? (bool)g_fly.visible : false);
    f.set("key", g_fly ? (bool)g_fly.keyWindow : false);
    if (g_fly) {
        NSRect fr = g_fly.frame;
        f.set("rect", rect_json(dnmac::Rect{fr.origin.x, fr.origin.y, fr.size.width, fr.size.height}));
        f.set("view_w", g_fly_view ? (double)g_fly_view.bounds.size.width : 0.0);
        f.set("view_h", g_fly_view ? (double)g_fly_view.bounds.size.height : 0.0);
        f.set("radius", (double)g_fly.contentView.layer.cornerRadius);
        f.set("uri", g_fly_view ? str_of(g_fly_view.URL.absoluteString) : string());
    } else f.set("rect", J());
    f.set("h", g_fly_h);
    f.set("by", g_fly_at.by == dnmac::FLY_BY_ICON ? "icon" : g_fly_at.by == dnmac::FLY_BY_POINT ? "point" : "corner");
    f.set("screen", g_fly_at.screen);
    f.set("opens", g_fly_opens);
    f.set("closes", g_fly_closes);
    f.set("why", g_fly_why);
    f.set("routed", g_fly_routed);
    r.set("fly", f);
    J ss = J::arr();
    for (auto& s : screens_now()) {
        J one = J::obj();
        one.set("frame", rect_json(s.frame)); one.set("visible", rect_json(s.visible)); one.set("bar", s.bar);
        ss.push(one);
    }
    r.set("screens", ss);
    r.set("rtl", NSApp.userInterfaceLayoutDirection == NSUserInterfaceLayoutDirectionRightToLeft);
    r.set("w", dnmac::FLY_W); r.set("gap", dnmac::FLY_GAP); r.set("edge", dnmac::FLY_EDGE);
    return r;
}
static int status_menu_send(const string& title) {   // 1 sent, 0 refused, -1 no such item (by either title)
    if (!g_item) return -1;
    status_menu_build();
    for (NSMenuItem* mi in g_status_menu.itemArray) {
        if (mi.separatorItem) continue;
        bool en = [mi.representedObject isKindOfClass:[NSString class]] && str_of((NSString*)mi.representedObject) == title;
        if (str_of(mi.title) == title || en) return mi.action && [NSApp sendAction:mi.action to:mi.target from:mi] ? 1 : 0;
    }
    return -1;
}
