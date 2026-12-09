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
// Section 142 (round P145): the address link of the Credits place is the fourth kind, deepnile://credits/<40
// hexadecimal characters>. It is read by the same reader, held and handed over as a friend's link is, and goes to the
// page as {"shell":"link","kind":"credits","to":"..."}; one that is not whole as {"kind":"credits","bad":true}. One
// link is held, the newest of any kind. An address is in no log line (CRD-I7); it is no secret, so it is not wiped
// as an invite's text is.
// Round P145 too: a held link no page took is dropped when its two minutes are over (a timer of its own; until now
// only when the next page asked), and the log says, by its kind alone, when the page took a link and when one was
// dropped.
// Section 159 (round P149): every link held has a number of its own (1 for the frame's first, one more at each
// hold; a link that replaces a held one gets a new number). The page's message carries it as "n" and the page's
// link_taken names it back; the frame forgets its link only at an answer that names the held link's number, so an
// answer for a link that was replaced meanwhile never makes the frame forget the newer one (LK-I19). An answer with
// no number is a page from before this round: it forgets what is held, as it did.
static const ULONG_PTR LINK_MARK = 0x444E4C4B;   // "DNLK": a second start's WM_COPYDATA
static const UINT_PTR TIMER_LINK = 37;           // a held link's two minutes
static UINT g_link_hold_ms = 120000;             // a test switch makes it shorter (DN_TEST_LINK_HOLD_MS, with --test only)
struct LinkHeld { bool on = false, bad = false, credits = false, left = false; string code, invite, to; uint64_t at = 0; uint32_t n = 0; };
static LinkHeld g_link;
static uint32_t g_link_n = 0;                    // 159: the number of the last link held by this frame
static void link_wipe() {
    dnlink::wipe(g_link.code); dnlink::wipe(g_link.invite); g_link.to.clear(); g_link = LinkHeld();
    if (g_wnd) KillTimer(g_wnd, TIMER_LINK);
}
// the held link's kind in the log's words: never its digits, its text or its address
static const char* link_kind() {
    if (g_link.credits) return g_link.bad ? "a credits link that was not whole" : "a credits link";
    return g_link.bad ? "a friend's link that was not whole" : !g_link.invite.empty() ? "a keyed link" : "a code's link";
}
static void link_arm() {                         // the timer for what is left of the hold; nothing without a window yet
    if (!g_wnd || !g_link.on) return;
    uint64_t gone = GetTickCount64() - g_link.at;
    SetTimer(g_wnd, TIMER_LINK, gone >= g_link_hold_ms ? 10 : (UINT)(g_link_hold_ms - gone) + 20, nullptr);
}
// the hold is over: the link is forgotten and the log says which kind it was. True when it was dropped here
static bool link_due() {
    if (!g_link.on || GetTickCount64() - g_link.at < g_link_hold_ms) return false;
    string kind = link_kind();
    link_wipe();
    log_line("LINK", g_link_hold_ms == 120000 ? "a link no page took was dropped after two minutes (" + kind + ")"
                                              : "a link no page took was dropped after a test's hold of " + std::to_string(g_link_hold_ms) + " ms (" + kind + ")");
    return true;
}
static void link_timer() {                       // WM_TIMER: a timer that came early is set again for the rest
    KillTimer(g_wnd, TIMER_LINK);
    if (g_link.on && !link_due()) link_arm();
}
// What is held is the one reader's own output and nothing else: nine digits, an invite's text as invite_text gives
// it (121 characters of a-z and 2-7), or an address as address_text gives it (40 characters of 0-9 and a-f), so the
// page's message below needs no escaping. Anything else is held as a link that is not whole.
static void link_hold(dnlink::Outside kind, const string& code, const string& invite, const string& to) {
    link_wipe();
    g_link.on = true; g_link.at = GetTickCount64(); g_link.n = ++g_link_n;   // 159: a new number at every hold
    g_link.credits = kind == dnlink::CREDITS || kind == dnlink::CREDITS_BAD;
    if (kind == dnlink::FRIEND && dnlink::nine_digits(code)) g_link.code = code;
    else if (kind == dnlink::INVITE && dnlink::invite_text(invite, g_link.invite)) { }
    else if (kind == dnlink::CREDITS && dnlink::address_text(to, g_link.to)) { }
    else { dnlink::wipe(g_link.invite); g_link.to.clear(); g_link.bad = true; }
    link_arm();
}
static void link_tell() {
    if (!g_link.on || link_due()) return;
    string m; m.reserve(96 + dnlink::INVITE_CHARS);   // one buffer, never grown: no copy of it is left behind unwiped
    m += g_link.credits ? "{\"shell\":\"link\",\"kind\":\"credits\"," : "{\"shell\":\"link\",\"kind\":\"friend\",";
    { char nb[24]; snprintf(nb, sizeof nb, "\"n\":%u,", (unsigned)g_link.n); m += nb; }   // 159: the held link's number, ten digits at most
    if (g_link.bad) m += "\"bad\":true}";
    else if (!g_link.to.empty()) { m += "\"to\":\""; m += g_link.to; m += "\"}"; }               // 142
    else if (!g_link.invite.empty()) { m += "\"invite\":\""; m += g_link.invite; m += "\"}"; }   // 140.5
    else { m += "\"code\":\""; m += g_link.code; m += "\"}"; }
    wstring w = W(m);
    if (g_view) g_view->PostWebMessageAsJson(w.c_str());   // WebView2 keeps a copy of its own: not ours to wipe
    if (!w.empty()) SecureZeroMemory(&w[0], w.size() * sizeof(wchar_t));
    dnlink::wipe(m);
}
// the page answered link_taken: the frame forgets what it held. Nothing held (a second answer, or one that came
// after the drop): no line.
// Section 159 (LK-I19): an answer that names a number forgets the held link only when the number is the held link's.
// Any other "n" (an older link's, or one that is no number) changes nothing: the link stays held and its two minutes
// run on. The log says so once for a held link, by the held link's kind alone. No "n" at all: a page from before
// round P149, which forgets what is held as it always did
static void link_taken(const J& m) {
    if (!g_link.on) return;
    if (const J* n = m.get("n")) {
        if (!n->is_num() || n->n != (double)g_link.n) {
            if (!g_link.left) { g_link.left = true; log_line("LINK", string("an answer for another link was left: the held one stays (") + link_kind() + ")"); }
            return;
        }
    }
    string kind = link_kind();
    link_wipe();
    log_line("LINK", "the page took the link (" + kind + "): the frame forgot it");
}
static void link_take(dnlink::Outside kind, const string& code, const string& invite, const string& to) {   // the first frame, on its window's thread
    bool credits = kind == dnlink::CREDITS || kind == dnlink::CREDITS_BAD;
    if (g_mode != Mode::FRAME) { log_line("REFUSED", string(credits ? "a credits link" : "a friend's link") + " while this window is the installer's or the removal's: dropped"); return; }
    link_hold(kind, code, invite, to);
    log_line("LINK", g_link.credits ? (g_link.bad ? "a credits link that is not whole: the page is told" : "a credits link: its address goes to the page") :
                     g_link.bad ? "a friend's link that is not whole: the page is told" :
                     !g_link.invite.empty() ? "a friend's link (keyed): its invite goes to the page" : "a friend's link: its code goes to the page's field");
    show_window();
    link_tell();
}
// a second start's message: the word "bad", nine digits, an invite's 121 characters, an address's 40 characters or
// the word "badaddress" (142), each checked again here (LK-I11); 121 bytes at most are read of it. The five can
// never be read as each other: their lengths differ (3, 9, 121, 40, 10)
static LRESULT link_copydata(const COPYDATASTRUCT* cd) {
    if (!cd || cd->dwData != LINK_MARK) return FALSE;
    string d = cd->lpData && cd->cbData <= dnlink::INVITE_CHARS ? string((const char*)cd->lpData, cd->cbData) : string();
    string to;
    bool known = true;
    if (d == "bad") link_take(dnlink::FRIEND_BAD, "", "", "");
    else if (d == "badaddress") link_take(dnlink::CREDITS_BAD, "", "", "");
    else if (dnlink::nine_digits(d)) link_take(dnlink::FRIEND, d, "", "");
    else if (dnlink::invite_ok(d)) link_take(dnlink::INVITE, "", d, "");
    else if (dnlink::address_text(d, to)) link_take(dnlink::CREDITS, "", "", to);
    else { known = false; log_line("REFUSED", "a link message of another form: dropped"); }
    dnlink::wipe(d);
    return known ? TRUE : FALSE;
}
static bool link_send(HWND first) {             // a second start: what it holds, to the first window
    string d = g_link.bad ? string(g_link.credits ? "badaddress" : "bad") : !g_link.to.empty() ? g_link.to : !g_link.invite.empty() ? g_link.invite : g_link.code;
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
