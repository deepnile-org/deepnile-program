// The icon's flyout (docs/program-spec.md 39; design spec 9e): a second borderless window of the frame, with its own
// web view in the same environment showing ui\tray\index.html. Included by dn_shell.cpp after the frame's helpers.
// Its requests reach the engine through the frame's one channel, their ids moved by FLY_ID; the answers come back to it.

static const double FLY_ID = 1000000000.0;
static HWND g_fly = nullptr;
static ComPtr<ICoreWebView2Controller> g_fly_ctl;
static ComPtr<ICoreWebView2> g_fly_view;
static bool g_fly_made = false, g_fly_ready = false, g_fly_want = false;
static double g_fly_h = 320;                     // the page's height in CSS pixels; it says when it changes

static void to_fly(const string& json) { if (g_fly_view) g_fly_view->PostWebMessageAsJson(W(json).c_str()); }

// above the icon, its end edge on the icon's end edge, inside the work area; a test's flyout is off every screen
static void fly_place() {
    if (!g_fly) return;
    UINT dpi = GetDpiForWindow(g_fly);
    int w = MulDiv(340, dpi, 96), h = MulDiv((int)g_fly_h, dpi, 96), gap = MulDiv(10, dpi, 96);
    NOTIFYICONIDENTIFIER ni{sizeof ni}; ni.hWnd = g_wnd; ni.uID = 1;
    RECT ir{};
    bool known = SUCCEEDED(Shell_NotifyIconGetRect(&ni, &ir)) && ir.right > ir.left;
    POINT probe = known ? POINT{ir.left, ir.top} : POINT{0, 0};
    MONITORINFO mi{sizeof mi};
    GetMonitorInfoW(MonitorFromPoint(probe, MONITOR_DEFAULTTOPRIMARY), &mi);
    RECT wa = mi.rcWork;
    int x, y;
    if (known) {
        x = ir.right - w; y = ir.top - h - gap;
        if (y < wa.top) y = ir.bottom + gap;                         // a taskbar at the top
    } else { x = wa.right - w - gap; y = wa.bottom - h - gap; }      // the icon's place not known: the clock's corner
    x = std::max((int)wa.left + gap, std::min(x, (int)wa.right - w - gap));
    y = std::max((int)wa.top + gap, std::min(y, (int)wa.bottom - h - gap));
    if (g_test) { x = -24000; y = -23000; }
    SetWindowPos(g_fly, HWND_TOPMOST, x, y, w, h, SWP_NOACTIVATE);
    if (g_fly_ctl) { RECT rc{0, 0, w, h}; g_fly_ctl->put_Bounds(rc); }
}
static void fly_hide() {
    if (!g_fly || !IsWindowVisible(g_fly)) return;
    ShowWindow(g_fly, SW_HIDE);
    log_line("FLYOUT", "closed");
}
static void make_fly();
static void fly_show() {
    if (!g_fly_ready) { g_fly_want = true; make_fly(); return; }
    fly_place();
    ShowWindow(g_fly, g_test ? SW_SHOWNOACTIVATE : SW_SHOW);
    if (!g_test) SetForegroundWindow(g_fly);
    J m = J::obj(); m.set("shell", "fly_open"); to_fly(dn::dump(m));
    log_line("FLYOUT", "opened");
}
static void fly_toggle() { if (g_fly && IsWindowVisible(g_fly)) fly_hide(); else fly_show(); }

static LRESULT CALLBACK fly_proc(HWND h, UINT m, WPARAM wp, LPARAM lp) {
    switch (m) {
        case WM_ACTIVATE: if (LOWORD(wp) == WA_INACTIVE) fly_hide(); return 0;   // it closes when it loses the focus
        case WM_CLOSE: fly_hide(); return 0;
        case WM_SIZE: if (g_fly_ctl) { RECT rc; GetClientRect(h, &rc); g_fly_ctl->put_Bounds(rc); } return 0;
        case WM_ERASEBKGND: return 1;
    }
    return DefWindowProcW(h, m, wp, lp);
}

static void refuse_fly(const J& id, const char* code, const char* key) {
    J m = J::obj(); m.set("v", 1); m.set("re", id); m.set("ok", false);
    J e = J::obj(); e.set("code", code); e.set("key", key); e.set("d", J::obj()); m.set("err", e);
    to_fly(dn::dump(m));
}
static void quit_all();
// the flyout's word: its own size and actions; anything else is a request to the engine, its id moved by FLY_ID
static void from_fly(const string& text) {
    J m;
    if (!dn::parse(text, m) || !m.is_obj()) return;
    if (const J* sh = m.get("shell")) {
        string what = sh->is_str() ? sh->s : "";
        if (what == "fly_size") { g_fly_h = std::max(160.0, std::min(800.0, m.num("h", 320))); fly_place(); }
        else if (what == "fly_close") fly_hide();
        else if (what == "fly_open_main") {                      // "Open DeepNile", or its Settings button
            fly_hide(); show_window();
            if (m.str("place") == "settings") { J g = J::obj(); g.set("shell", "go"); g.set("place", "settings"); to_page(dn::dump(g)); }
        }
        else if (what == "fly_quit") { fly_hide(); quit_all(); }
        else if (what == "start_engine") { if (g_es == EngineState::DOWN) start_engine(); }
        else if (what == "update_now") { fly_hide(); upd_now(); }   // 42.4c: the flyout's "Restart to update"
        else if (what == "hello_state") {
            J s = J::obj(); s.set("shell", "engine");
            EngineState es = g_es; s.set("state", es == EngineState::UP ? "up" : es == EngineState::UPDATE ? "update" : "down");
            to_fly(dn::dump(s));
            J v = J::obj(); v.set("shell", "fly_version"); v.set("version", VERSION); to_fly(dn::dump(v));
        }
        return;
    }
    J id = m.get("id") ? *m.get("id") : J();
    string op = m.str("op");
    if (!id.is_num() || id.n < 1 || id.n >= OWN_IDS || op.empty() || op == "hello") { refuse_fly(id, "bad_request", "err.bad_request"); return; }   // the frame's ids (95.5)
    if (g_es != EngineState::UP) { refuse_fly(id, "not_ready", "err.f01"); return; }
    J out = J::obj(); out.set("v", 1); out.set("id", id.n + FLY_ID); out.set("op", op);
    if (const J* a = m.get("a")) {
        J args = *a;
        // its unwatch names its own watch: moved as its id was (F-I2; as Linux's LX-I9, program-spec 80)
        if (op == "unwatch" && args.is_obj()) { const J* sub = args.get("sub"); if (sub && sub->is_num() && sub->n >= 1 && sub->n < FLY_ID) args.set("sub", sub->n + FLY_ID); }
        out.set("a", args);
    }
    if (!pipe_write(dn::dump(out))) refuse_fly(id, "not_ready", "err.f01");
}
// an engine line: to the flyout when its id or its watch's id is the flyout's, else to the main window (F-I2)
static void route_line(const string& line) {
    J m;
    bool parsed = dn::parse(line, m) && m.is_obj();
    if (parsed && upd_line(m)) return;               // the frame's own update answers (42.4b), never a page's
    if (parsed && pair_line(m)) return;              // the frame's own watch of the pairing (95.5), never a page's
    if (g_fly_view && parsed) {
        for (const char* k : {"re", "sub"}) {
            const J* v = m.get(k);
            if (v && v->is_num() && v->n >= FLY_ID) { m.set(k, v->n - FLY_ID); to_fly(dn::dump(m)); return; }
        }
    }
    to_page(line);
}

static void make_fly() {
    if (g_fly_made || !g_env) return;
    g_fly_made = true;
    WNDCLASSEXW wc{sizeof wc}; wc.lpfnWndProc = fly_proc; wc.hInstance = GetModuleHandleW(nullptr); wc.lpszClassName = L"DeepNileFlyout";
    wc.hCursor = LoadCursorW(nullptr, IDC_ARROW);
    RegisterClassExW(&wc);
    g_fly = CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_TOPMOST | (g_test ? WS_EX_NOACTIVATE : 0), L"DeepNileFlyout", L"DeepNile", WS_POPUP,
                            -24000, -23000, 340, 320, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
    if (!g_fly) { log_line("FLYOUT", "no window: the click shows the main window"); show_window(); return; }
    int round = 2; DwmSetWindowAttribute(g_fly, 33 /* DWMWA_WINDOW_CORNER_PREFERENCE */, &round, sizeof round);
    BOOL dk = g_sys_dark; DwmSetWindowAttribute(g_fly, 20, &dk, sizeof dk);
    g_env->CreateCoreWebView2Controller(g_fly, Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>([](HRESULT r, ICoreWebView2Controller* ctl) -> HRESULT {
        if (FAILED(r) || !ctl) { log_line("FLYOUT", "no web view: the click shows the main window"); show_window(); return S_OK; }
        g_fly_ctl = ctl; ctl->get_CoreWebView2(&g_fly_view);
        ComPtr<ICoreWebView2Controller2> c2;
        if (SUCCEEDED(g_fly_ctl.As(&c2))) { COREWEBVIEW2_COLOR c = g_sys_dark ? COREWEBVIEW2_COLOR{255, 0x0E, 0x11, 0x16} : COREWEBVIEW2_COLOR{255, 0xFF, 0xFF, 0xFF}; c2->put_DefaultBackgroundColor(c); }
        ComPtr<ICoreWebView2Settings> s; g_fly_view->get_Settings(&s);
        s->put_AreDevToolsEnabled(g_test);
        s->put_AreDefaultContextMenusEnabled(FALSE);
        s->put_IsStatusBarEnabled(FALSE);
        s->put_IsZoomControlEnabled(FALSE);
        s->put_IsWebMessageEnabled(TRUE);
        s->put_AreHostObjectsAllowed(FALSE);
        ComPtr<ICoreWebView2Settings3> s3; if (SUCCEEDED(s.As(&s3))) s3->put_AreBrowserAcceleratorKeysEnabled(FALSE);
        ComPtr<ICoreWebView2Settings8> s8; if (SUCCEEDED(s.As(&s8))) s8->put_IsReputationCheckingRequired(FALSE);
        ComPtr<ICoreWebView2_3> v3;
        if (SUCCEEDED(g_fly_view.As(&v3))) v3->SetVirtualHostNameToFolderMapping(HOST, g_ui.c_str(), COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_DENY_CORS);
        EventRegistrationToken t;
        g_fly_view->add_NavigationStarting(Callback<ICoreWebView2NavigationStartingEventHandler>([](ICoreWebView2*, ICoreWebView2NavigationStartingEventArgs* a) -> HRESULT {
            LPWSTR u = nullptr; a->get_Uri(&u); wstring uri = u ? u : L""; CoTaskMemFree(u);
            if (!allowed(uri)) { a->put_Cancel(TRUE); log_line("REFUSED", "a navigation away from the program's pages (the flyout)"); }
            return S_OK;
        }).Get(), &t);
        g_fly_view->add_NewWindowRequested(Callback<ICoreWebView2NewWindowRequestedEventHandler>([](ICoreWebView2*, ICoreWebView2NewWindowRequestedEventArgs* a) -> HRESULT {
            a->put_Handled(TRUE); return S_OK;
        }).Get(), &t);
        g_fly_view->AddWebResourceRequestedFilter(L"*", COREWEBVIEW2_WEB_RESOURCE_CONTEXT_ALL);
        g_fly_view->add_WebResourceRequested(Callback<ICoreWebView2WebResourceRequestedEventHandler>([](ICoreWebView2*, ICoreWebView2WebResourceRequestedEventArgs* a) -> HRESULT {
            ComPtr<ICoreWebView2WebResourceRequest> rq; a->get_Request(&rq);
            LPWSTR u = nullptr; rq->get_Uri(&u); wstring uri = u ? u : L""; CoTaskMemFree(u);
            if (!allowed(uri)) {
                ComPtr<ICoreWebView2WebResourceResponse> resp;
                g_env->CreateWebResourceResponse(nullptr, 403, L"Refused", L"", &resp);
                a->put_Response(resp.Get());
            }
            return S_OK;
        }).Get(), &t);
        g_fly_view->add_ProcessFailed(Callback<ICoreWebView2ProcessFailedEventHandler>([](ICoreWebView2*, ICoreWebView2ProcessFailedEventArgs* a) -> HRESULT {
            COREWEBVIEW2_PROCESS_FAILED_KIND k = COREWEBVIEW2_PROCESS_FAILED_KIND_UNKNOWN_PROCESS_EXITED;
            a->get_ProcessFailedKind(&k);
            log_line("WEBVIEW", "a process of the flyout's web view failed, kind " + std::to_string((int)k));
            J n = J::obj(); n.set("kind", "frame.webview"); n.set("code", (double)(int)k); frame_note(n);
            if ((k == COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED || k == COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_UNRESPONSIVE) && g_fly_view)
                g_fly_view->Reload();
            return S_OK;
        }).Get(), &t);
        g_fly_view->add_WebMessageReceived(Callback<ICoreWebView2WebMessageReceivedEventHandler>([](ICoreWebView2*, ICoreWebView2WebMessageReceivedEventArgs* a) -> HRESULT {
            LPWSTR src = nullptr; a->get_Source(&src); wstring from = src ? src : L""; CoTaskMemFree(src);
            if (!allowed(from)) return S_OK;
            LPWSTR js = nullptr; a->get_WebMessageAsJson(&js); string text = U(js ? js : L""); CoTaskMemFree(js);
            from_fly(text);
            return S_OK;
        }).Get(), &t);
        g_fly_view->add_NavigationCompleted(Callback<ICoreWebView2NavigationCompletedEventHandler>([](ICoreWebView2*, ICoreWebView2NavigationCompletedEventArgs* a) -> HRESULT {
            BOOL ok = FALSE; a->get_IsSuccess(&ok);
            if (!ok) { log_line("FLYOUT", "its page did not load: the click shows the main window"); g_fly_want = false; show_window(); return S_OK; }
            if (!g_fly_ready) { g_fly_ready = true; if (g_fly_want) { g_fly_want = false; fly_show(); } }
            return S_OK;
        }).Get(), &t);
        g_fly_view->Navigate((wstring(L"https://") + HOST + L"/tray/index.html").c_str());
        return S_OK;
    }).Get());
}
