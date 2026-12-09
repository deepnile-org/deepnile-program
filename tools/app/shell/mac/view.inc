// The web view: one origin served from ui/, and every other address refused (docs/program-spec.md 77; P-I4, MC-I1).
// Included by dn_shell.mm after regions.inc. Three layers, each enough alone: the navigation policy, the content rules
// (compiled before any page is loaded) and the pages' own Content-Security-Policy.

static int g_menus_refused = 0, g_perms_refused = 0, g_panels_refused = 0;
static WKUserContentController* g_ucc = nil;
static WKContentRuleListStore* g_fstore = nil;
static WKContentRuleList* g_rules = nil;      // the compiled rules, kept: the flyout's view gets the same list (139.6; SI-I6)
static bool g_filter_retry = false;
static bool g_revealed = false, g_reveal_asked = false;   // the view shown once the first page has painted (MC-I5)

@implementation DNWebView
// AppKit never moves the window by a press on the page, not even in the title bar's strip: only the frame's regions do
- (BOOL)mouseDownCanMoveWindow { return NO; }
// no context menu of the browser's (27: the default menu is off); the page's own contextmenu handlers are untouched
- (void)willOpenMenu:(NSMenu*)menu withEvent:(NSEvent*)event {
    g_menus_refused++;
    [menu removeAllItems];
    [super willOpenMenu:menu withEvent:event];
}
@end

// ---------------------------------------------------------------- the scheme: deepnile://app/<a file inside ui/>

static bool read_whole(const string& p, size_t max, string& out) {
    int fd = open(p.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0) return false;
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode) || (size_t)st.st_size > max) { close(fd); return false; }
    out.assign((size_t)st.st_size, '\0');
    size_t got = 0;
    while (got < out.size()) { ssize_t n = read(fd, &out[got], out.size() - got); if (n <= 0) break; got += (size_t)n; }
    close(fd);
    out.resize(got);
    return got == (size_t)st.st_size;
}
static void answer(id<WKURLSchemeTask> task, NSInteger status, NSData* body, const char* type) {
    NSMutableDictionary* h = [NSMutableDictionary dictionary];
    h[@"Cache-Control"] = @"no-store";
    h[@"X-Content-Type-Options"] = @"nosniff";
    h[@"Content-Length"] = [NSString stringWithFormat:@"%lu", (unsigned long)(body ? body.length : 0)];
    if (type) h[@"Content-Type"] = ns_of(type);
    NSHTTPURLResponse* r = [[NSHTTPURLResponse alloc] initWithURL:task.request.URL statusCode:status HTTPVersion:@"HTTP/1.1" headerFields:h];
    [task didReceiveResponse:r];
    if (body.length) [task didReceiveData:body];
    [task didFinish];
}
@interface DNScheme : NSObject <WKURLSchemeHandler>
@end
@implementation DNScheme
// section 75's rules (shell_pure.h): one decoding, no empty, "." or ".." part, no backslash or NUL, the real path inside
// the real ui/, a regular file of at most 64 MiB; refused or missing: 404 with no body, and one log line
- (void)webView:(WKWebView*)webView startURLSchemeTask:(id<WKURLSchemeTask>)task {
    (void)webView;
    string url = str_of(task.request.URL.absoluteString), rel, real;
    bool outside = dnmac::ui_rel(url, BASE, rel) != dnmac::UI_OK, missing = false;
    if (!outside) {
        char b[PATH_MAX + 1];
        if (!realpath((g_ui_real + "/" + rel).c_str(), b)) missing = true;
        else {
            real = b;
            struct stat st;
            if (!dnmac::inside_root(real, g_ui_real) || stat(real.c_str(), &st) != 0 || !S_ISREG(st.st_mode) || st.st_size > (64 << 20)) outside = true;
        }
    }
    string data;
    if (!outside && !missing && !read_whole(real, 64u << 20, data)) missing = true;
    if (outside || missing) {
        if (outside) log_line("REFUSED", "a page file outside ui/");
        else log_line("MISSING", dnmac::printable(rel, 160));
        answer(task, 404, nil, nullptr);
        return;
    }
    answer(task, 200, [NSData dataWithBytes:data.data() length:data.size()], dnmac::type_of(real));
}
- (void)webView:(WKWebView*)webView stopURLSchemeTask:(id<WKURLSchemeTask>)task { (void)webView; (void)task; }   // each ends where it starts
@end

// ---------------------------------------------------------------- the first page seen only once it has painted

static void reveal_now(const char* why) {
    if (g_revealed || !g_view) return;
    g_revealed = true;
    g_view.alphaValue = 1.0;
    if (why) log_line("WEBVIEW", why);
}
// two animation frames in the page, asked by the frame's own call: a rendering update has happened (MC-I5); hidden, the
// page runs no frame until the window is shown, so the view stays transparent until then
static void reveal_view() {
    if (g_revealed || g_reveal_asked || !g_view) return;
    g_reveal_asked = true;
    [g_view callAsyncJavaScript:@"await new Promise(function (r) { requestAnimationFrame(function () { requestAnimationFrame(r); }); }); return 1;"
                      arguments:nil inFrame:nil inContentWorld:WKContentWorld.pageWorld
              completionHandler:^(id r, NSError* e) { (void)r; (void)e; reveal_now(nullptr); }];
}
// the safety: 500 ms after the window is visible with the first page loaded and the view still transparent
static void reveal_soon() {
    if (g_revealed) return;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 500 * (int64_t)NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
        if (!g_revealed && g_shown && g_win.visible && (g_win.occlusionState & NSWindowOcclusionStateVisible)) reveal_now("the page shown before its paint was seen");
    });
}

// ---------------------------------------------------------------- the refusals (P-I4), the loads, the page's process

static void load_page() {
    NSURL* u = [NSURL URLWithString:ns_of(BASE + g_page)];
    if (!u || !g_view) { log_line("FAILED", "the first page's address is not one: " + dnmac::printable(g_page, 120)); return; }
    [g_view loadRequest:[NSURLRequest requestWithURL:u]];
}
static void load_failed(NSError* e) {
    if (!e) return;
    if ([e.domain isEqualToString:NSURLErrorDomain] && e.code == NSURLErrorCancelled) return;   // a navigation that went on
    if ([e.domain isEqualToString:@"WebKitErrorDomain"] && e.code == 102) return;                // our own refusal (the policy)
    log_line("WEBVIEW", "the page could not be loaded: " + dnmac::printable(str_of(e.localizedDescription), 160));
}

@interface DNNav : NSObject <WKNavigationDelegate, WKUIDelegate>
@end
@implementation DNNav
- (void)webView:(WKWebView*)webView decidePolicyForNavigationAction:(WKNavigationAction*)action
                                                    decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    (void)webView;
    if (action.shouldPerformDownload) { log_line("REFUSED", "a download"); decide(WKNavigationActionPolicyCancel); return; }
    if (!action.targetFrame) { log_line("REFUSED", "a new window"); decide(WKNavigationActionPolicyCancel); return; }
    if (!dnmac::allowed_nav(str_of(action.request.URL.absoluteString), BASE)) {
        log_line("REFUSED", "a navigation away from the program's pages");
        decide(WKNavigationActionPolicyCancel);
        return;
    }
    decide(WKNavigationActionPolicyAllow);
}
- (void)webView:(WKWebView*)webView decidePolicyForNavigationResponse:(WKNavigationResponse*)response
                                                      decisionHandler:(void (^)(WKNavigationResponsePolicy))decide {
    (void)webView;
    if (!response.canShowMIMEType) { log_line("REFUSED", "a download"); decide(WKNavigationResponsePolicyCancel); return; }
    decide(WKNavigationResponsePolicyAllow);
}
- (void)webView:(WKWebView*)webView navigationAction:(WKNavigationAction*)action didBecomeDownload:(WKDownload*)download {
    (void)webView; (void)action;
    [download cancel:nil];
    log_line("REFUSED", "a download");
}
- (void)webView:(WKWebView*)webView navigationResponse:(WKNavigationResponse*)response didBecomeDownload:(WKDownload*)download {
    (void)webView; (void)response;
    [download cancel:nil];
    log_line("REFUSED", "a download");
}
- (void)webView:(WKWebView*)webView didStartProvisionalNavigation:(WKNavigation*)navigation {
    (void)navigation;
    regions_clear();                             // the next page says where its bar is
    if (webView == g_view) place_page(str_of(webView.URL.absoluteString));   // 141.6: the main page alone keeps the place (WP-I1)
}
- (void)webView:(WKWebView*)webView didFinishNavigation:(WKNavigation*)navigation {
    (void)webView; (void)navigation;
    if (!g_shown) {
        g_shown = true;
        if (g_hidden) log_line("READY", "the page loaded, hidden, " + std::to_string(mono_ms() - g_t0) + " ms after the start");
        else log_line("SHOWN", std::to_string(mono_ms() - g_t0) + " ms after the start");
    }
    reveal_view();
    if (g_win.visible) reveal_soon();
    tell_state();
    tell_window();
    tell_platform(true);
}
- (void)webView:(WKWebView*)webView didFailProvisionalNavigation:(WKNavigation*)navigation withError:(NSError*)error {
    (void)webView; (void)navigation;
    load_failed(error);
}
- (void)webView:(WKWebView*)webView didFailNavigation:(WKNavigation*)navigation withError:(NSError*)error {
    (void)webView; (void)navigation;
    load_failed(error);
}
// the page's process lost (crashed, or ended by the system for its memory): noted, the page loaded again
- (void)webViewWebContentProcessDidTerminate:(WKWebView*)webView {
    (void)webView;
    log_line("WEBVIEW", "the page's process ended (crashed, or ended by the system): the page loaded again");
    J n = J::obj(); n.set("kind", "frame.webview"); n.set("code", 1.0); frame_note(n);
    if (g_view.URL) [g_view reload]; else load_page();
}
// no new window, ever
- (WKWebView*)webView:(WKWebView*)webView createWebViewWithConfiguration:(WKWebViewConfiguration*)configuration
                                                  forNavigationAction:(WKNavigationAction*)action windowFeatures:(WKWindowFeatures*)features {
    (void)webView; (void)configuration; (void)action; (void)features;
    log_line("REFUSED", "a new window");
    return nil;
}
// the camera and the microphone: denied (Info.plist names no use of them either)
- (void)webView:(WKWebView*)webView requestMediaCapturePermissionForOrigin:(WKSecurityOrigin*)origin initiatedByFrame:(WKFrameInfo*)frame
                                                                     type:(WKMediaCaptureType)type decisionHandler:(void (^)(WKPermissionDecision))decide {
    (void)webView; (void)origin; (void)frame; (void)type;
    g_perms_refused++;
    log_line("REFUSED", "a permission: media");
    decide(WKPermissionDecisionDeny);
}
// a page's <input type=file> (the attachments, section 62): the Mac's own open panel, as WebView2 and WebKitGTK give
// theirs; a test shows none
- (void)webView:(WKWebView*)webView runOpenPanelWithParameters:(WKOpenPanelParameters*)parameters initiatedByFrame:(WKFrameInfo*)frame
                                             completionHandler:(void (^)(NSArray<NSURL*>*))done {
    (void)webView; (void)frame;
    if (g_test) { g_panels_refused++; log_line("TEST", "an open panel asked (a test: none shown)"); done(nil); return; }
    NSOpenPanel* panel = [NSOpenPanel openPanel];
    panel.canChooseFiles = YES;
    panel.canChooseDirectories = parameters.allowsDirectories;
    panel.allowsMultipleSelection = parameters.allowsMultipleSelection;
    [panel beginSheetModalForWindow:g_win completionHandler:^(NSModalResponse result) {
        done(result == NSModalResponseOK ? panel.URLs : nil);
    }];
}
@end

// ---------------------------------------------------------------- the page's messages to the frame

@interface DNMsg : NSObject <WKScriptMessageHandler>
@end
@implementation DNMsg
// only the program's own page speaks to the frame: this web view, its main frame, the origin deepnile://app, a string
- (void)userContentController:(WKUserContentController*)controller didReceiveScriptMessage:(WKScriptMessage*)message {
    (void)controller;
    if (message.webView != g_view || !message.frameInfo.isMainFrame) return;
    WKSecurityOrigin* o = message.frameInfo.securityOrigin;
    bool origin_ours = [o.protocol isEqualToString:@"deepnile"] && [o.host isEqualToString:@"app"];
    bool address_ours = dnmac::allowed_nav(str_of(message.frameInfo.request.URL.absoluteString), BASE)
                        && str_of(message.frameInfo.request.URL.absoluteString) != "about:blank";   // Windows' and Linux's test
    if (!origin_ours && !address_ours) return;
    if (![message.body isKindOfClass:[NSString class]]) return;
    NSData* d = [(NSString*)message.body dataUsingEncoding:NSUTF8StringEncoding];
    if (!d || !d.length) return;
    from_page(string((const char*)d.bytes, d.length));
}
@end

static DNScheme* g_scheme = nil;
static DNNav* g_nav = nil;
static DNMsg* g_msg = nil;

static bool make_view() {
    g_scheme = [[DNScheme alloc] init];
    g_nav = [[DNNav alloc] init];
    g_msg = [[DNMsg alloc] init];
    WKWebViewConfiguration* cfg = [[WKWebViewConfiguration alloc] init];
    // the pages keep nothing in the browser (every choice is the engine's): nothing of the web view's on disk (77)
    cfg.websiteDataStore = [WKWebsiteDataStore nonPersistentDataStore];
    g_ucc = [[WKUserContentController alloc] init];
    [g_ucc addScriptMessageHandler:g_msg name:@"dn"];          // bridge.js's WebKit branch: the same name as WebKitGTK's
    [g_ucc addUserScript:[[WKUserScript alloc] initWithSource:ns_of(dnmac::NO_WEBRTC) injectionTime:WKUserScriptInjectionTimeAtDocumentStart
                                              forMainFrameOnly:NO]];   // WebRTC out of the page: it would tell the addresses
    cfg.userContentController = g_ucc;
    [cfg setURLSchemeHandler:g_scheme forURLScheme:@"deepnile"];
    WKPreferences* p = [[WKPreferences alloc] init];
    p.javaScriptCanOpenWindowsAutomatically = NO;
    p.fraudulentWebsiteWarningEnabled = NO;                    // Safe Browsing: no address of ours sent to be checked
    p.tabFocusesLinks = YES;                                   // Tab reaches links, as on Windows and Linux
    p.elementFullscreenEnabled = NO;
    // 141.3: the recovery sheet is printed with its grounds and rules as drawn (WebKit leaves backgrounds out otherwise)
    if (@available(macOS 13.3, *)) p.shouldPrintBackgrounds = YES;
    cfg.preferences = p;
    cfg.mediaTypesRequiringUserActionForPlayback = WKAudiovisualMediaTypeAll;
#if defined(__MAC_15_0) && __MAC_OS_X_VERSION_MAX_ALLOWED >= __MAC_15_0
    // 77: another program's AI stays out. WebKit declares the property on macOS only for a lowest version of 15 or
    // later (ours is 13), so it is set by its name on a macOS that has it (P82, the SDK's WKWebViewConfiguration.h)
    if (@available(macOS 15.0, *)) {
        if ([cfg respondsToSelector:NSSelectorFromString(@"setWritingToolsBehavior:")])
            [cfg setValue:@(NSWritingToolsBehaviorNone) forKey:@"writingToolsBehavior"];
        else log_line("PHASE", "Writing Tools: this WebKit has no switch for them");
    }
#endif
    g_view = [[DNWebView alloc] initWithFrame:NSMakeRect(0, 0, 1120, 760) configuration:cfg];
    if (!g_view) return false;
    g_view.navigationDelegate = g_nav;
    g_view.UIDelegate = g_nav;
    g_view.allowsBackForwardNavigationGestures = NO;
    g_view.allowsMagnification = NO;
    g_view.allowsLinkPreview = NO;
    g_view.pageZoom = 1.0;                                     // a point is a CSS pixel: the regions and the lights agree
    if (@available(macOS 13.3, *)) g_view.inspectable = NO;
    g_view.alphaValue = 0.0;                                   // nothing seen before the page has painted (MC-I5)
    return true;
}

// ---------------------------------------------------------------- the content rules, then the page

static void filter_failed(const string& why);
static void filter_save(const string& dir) {
    g_fstore = [WKContentRuleListStore storeWithURL:[NSURL fileURLWithPath:ns_of(dir) isDirectory:YES]];
    if (!g_fstore) { filter_failed("no store in " + dnmac::printable(dir, 120)); return; }
    [g_fstore compileContentRuleListForIdentifier:@"deepnile-block" encodedContentRuleList:ns_of(dnmac::CONTENT_RULES)
                                completionHandler:^(WKContentRuleList* list, NSError* error) {
        string why = error ? str_of(error.localizedDescription) : "no list";
        dispatch_async(dispatch_get_main_queue(), ^{
            if (!list) { filter_failed(why); return; }
            [g_ucc addContentRuleList:list];
            g_rules = list;
            fly_rules_ready();                                 // a press on the icon that came before the rules
            log_line("PHASE", "the content filter " + std::to_string(mono_ms() - g_t0) + " ms after the start");
            load_page();                                       // no page is ever loaded without the rules
        });
    }];
}
static void filter_failed(const string& why) {
    if (!g_filter_retry) {                                     // compiled again in a fresh temporary folder
        g_filter_retry = true;
        string tmp = str_of(NSTemporaryDirectory()) + "deepnile-filter-XXXXXX";
        std::vector<char> b(tmp.begin(), tmp.end());
        b.push_back(0);
        if (mkdtemp(b.data())) {
            log_line("WEBVIEW", "the content filter could not be compiled in the data folder (" + dnmac::printable(why, 160) + "): again in a temporary one");
            filter_save(b.data());
            return;
        }
    }
    log_line("FAILED", "the content filter could not be made: no page without it (" + dnmac::printable(why, 160) + ")");
    g_exit = 3;
    quit_frame("the frame ended: no content filter");
}
static void filter_then_load() {
    string d = g_data + "/webview/filters";
    make_dirs(d, 0700);
    filter_save(d);
}
