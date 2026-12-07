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
