// Help's two page messages (docs/program-spec.md 44): fixed lists only, never an address from the page (HP-I2, W-I1).
// Included by dn_shell.cpp after place.inc.

// "open": the owner's browser, or Windows' own Settings, at one of these
static wstring link_of(const string& what, bool ar) {
    const wchar_t* a = ar ? L"ar/" : L"";
    if (what == "community") return L"https://community.deepnile.org/";
    if (what == "status") return L"https://deepnile.net/status/";
    if (what == "guide") return wstring(L"https://docs.deepnile.org/") + a + L"guide/";
    if (what == "guide-sharing") return wstring(L"https://docs.deepnile.org/") + a + L"guide/sharing/";
    if (what == "guide-privacy") return wstring(L"https://docs.deepnile.org/") + a + L"guide/privacy/";
    if (what == "guide-wrong") return wstring(L"https://docs.deepnile.org/") + a + L"guide/when-something-goes-wrong/";
    if (what == "legal") return wstring(L"https://deepnile.com/") + a + L"legal/";
    if (what == "datetime") return L"ms-settings:dateandtime";
    if (what == "driver") return L"ms-settings:windowsupdate";
    return L"";
}
static void open_fixed(const string& what, bool ar) {
    wstring u = link_of(what, ar);
    if (u.empty()) { log_line("REFUSED", "a link the frame does not know: " + what); return; }
    if (g_test) { log_line("OPENED", what + " " + U(u) + " (a test: nothing opened)"); return; }
    HINSTANCE r = ShellExecuteW(nullptr, L"open", u.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
    log_line("OPENED", what + ((INT_PTR)r > 32 ? "" : " (Windows could not open it)"));
}
// section 83: the system's own pages this frame opens, told to the main page at its hello; Help shows only those buttons
// section 130: and the system itself, as the Mac's frame says it (Help's parts list follows it)
static void links_tell() { to_page("{\"shell\":\"links\",\"system\":[\"datetime\",\"driver\"]}"); to_page("{\"shell\":\"platform\",\"os\":\"windows\"}"); }
// ---------------------------------------------------------------- section 137 (round P139): a friend's invite link from outside
// The start that Windows gave the address reads it (dnlink::outside, the one reader) and hands the first window nine
// digits (or, 140.5, an invite's text), or the word "bad" for a friend's link that is not whole: never an address (LK-I4). The first frame checks
// them again, shows its window and gives the page {"shell":"link"}; it holds one link, two minutes at most, until the
// page answers link_taken (a page still loading gets it at its hello_state). The code is in no log (LK-I5).
// Section 140.5 (round P143): a keyed link is the third kind. Its 121 characters travel as the nine digits do (to the
// page as "invite", between two starts in the same WM_COPYDATA) and are a secret until used (140.6, LK-I12): in no log
// line, and every copy this frame makes of them is wiped (the held one, the page's message, its wide copy, the
// message between two starts). Not ours to wipe: the command line Windows built, and WebView2's own copy of the message.
static const ULONG_PTR LINK_MARK = 0x444E4C4B;   // "DNLK": a second start's WM_COPYDATA
struct LinkHeld { bool on = false, bad = false; string code, invite; uint64_t at = 0; };
static LinkHeld g_link;
static void link_wipe() { dnlink::wipe(g_link.code); dnlink::wipe(g_link.invite); g_link = LinkHeld(); }
// What is held is the one reader's own output and nothing else: nine digits, or an invite's text as invite_text
// gives it (121 characters of a-z and 2-7), so the page's message below needs no escaping. Anything else is held as
// a link that is not whole.
static void link_hold(bool bad, const string& code, const string& invite) {
    link_wipe();
    g_link.on = true; g_link.at = GetTickCount64();
    if (!bad && dnlink::nine_digits(code)) g_link.code = code;
    else if (!bad && dnlink::invite_text(invite, g_link.invite)) { }
    else { dnlink::wipe(g_link.invite); g_link.bad = true; }
}
static void link_tell() {
    if (!g_link.on) return;
    if (GetTickCount64() - g_link.at > 120000) { link_wipe(); log_line("LINK", "a friend's link no page took was dropped after two minutes"); return; }
    string m; m.reserve(64 + dnlink::INVITE_CHARS);   // one buffer, never grown: no copy of it is left behind unwiped
    m += "{\"shell\":\"link\",\"kind\":\"friend\",";
    if (g_link.bad) m += "\"bad\":true}";
    else if (!g_link.invite.empty()) { m += "\"invite\":\""; m += g_link.invite; m += "\"}"; }   // 140.5
    else { m += "\"code\":\""; m += g_link.code; m += "\"}"; }
    wstring w = W(m);
    if (g_view) g_view->PostWebMessageAsJson(w.c_str());
    if (!w.empty()) SecureZeroMemory(&w[0], w.size() * sizeof(wchar_t));
    dnlink::wipe(m);
}
static void link_take(bool bad, const string& code, const string& invite) {   // the first frame, on its window's thread
    if (g_mode != Mode::FRAME) { log_line("REFUSED", "a friend's link while this window is the installer's or the removal's: dropped"); return; }
    link_hold(bad, code, invite);
    log_line("LINK", g_link.bad ? "a friend's link that is not whole: the page is told" :
                     !g_link.invite.empty() ? "a friend's link (keyed): its invite goes to the page" : "a friend's link: its code goes to the page's field");
    show_window();
    link_tell();
}
// a second start's message: the word "bad", nine digits, or an invite's 121 characters, each checked again here
// (LK-I11); 121 bytes at most are read of it
static LRESULT link_copydata(const COPYDATASTRUCT* cd) {
    if (!cd || cd->dwData != LINK_MARK) return FALSE;
    string d = cd->lpData && cd->cbData <= dnlink::INVITE_CHARS ? string((const char*)cd->lpData, cd->cbData) : string();
    bool known = true;
    if (d == "bad") link_take(true, "", "");
    else if (dnlink::nine_digits(d)) link_take(false, d, "");
    else if (dnlink::invite_ok(d)) link_take(false, "", d);
    else { known = false; log_line("REFUSED", "a link message of another form: dropped"); }
    dnlink::wipe(d);
    return known ? TRUE : FALSE;
}
static bool link_send(HWND first) {             // a second start: what it holds, to the first window
    string d = g_link.bad ? string("bad") : !g_link.invite.empty() ? g_link.invite : g_link.code;
    COPYDATASTRUCT cd{}; cd.dwData = LINK_MARK; cd.cbData = (DWORD)d.size(); cd.lpData = (PVOID)d.data();
    DWORD_PTR res = 0;
    bool ok = SendMessageTimeoutW(first, WM_COPYDATA, 0, (LPARAM)&cd, SMTO_ABORTIFHUNG, 5000, &res) != 0 && res == TRUE;
    dnlink::wipe(d);
    return ok;
}
// "copy_address": our support address, plain (it is not a secret: never marked or wiped)
static void copy_address() {
    static const wchar_t A[] = L"support@deepnile.com";
    if (g_test) { log_line("COPIED", "the support address (a test: the clipboard untouched)"); return; }
    bool ok = false;
    if (OpenClipboard(g_wnd)) {
        EmptyClipboard();
        HGLOBAL h = GlobalAlloc(GMEM_MOVEABLE, sizeof A);
        if (h) {
            void* p = GlobalLock(h);
            if (p) { memcpy(p, A, sizeof A); GlobalUnlock(h); ok = SetClipboardData(CF_UNICODETEXT, h) != nullptr; }
            if (!ok) GlobalFree(h);
        }
        CloseClipboard();
    }
    log_line("COPIED", ok ? "the support address" : "the support address could not be copied");
}
