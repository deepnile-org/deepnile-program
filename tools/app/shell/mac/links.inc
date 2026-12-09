// Help's links (docs/program-spec.md 141.5; section 44): a fixed list only, never an address from the page (HP-I2,
// MB-I5; the list is dnmac::link_of), opened by the system: the owner's browser. Included by dn_shell.mm after
// clip.inc. Written in round P144 with no Mac at hand: never compiled (141.11).

static int g_links_opened = 0;

// section 83: the system's own pages this frame opens: none on the Mac, so Help shows no such button (as Linux)
static void links_tell() { to_page(dnmac::links_msg()); }

static void open_fixed(const string& what, bool ar) {
    if (dnmac::link_other_system(what)) {         // Windows' Settings pages (ms-settings:): no documented address here
        log_line("REFUSED", "a link this system has no address for: " + what);
        return;
    }
    string u = dnmac::link_of(what, ar);
    if (u.empty()) { log_line("REFUSED", "a link the frame does not know: " + dnmac::printable(what, 60)); return; }
    g_links_opened++;
    if (g_test) { log_line("OPENED", what + " " + u + " (a test: nothing opened)"); return; }
    NSURL* url = [NSURL URLWithString:ns_of(u)];
    bool ok = url && [url.scheme isEqualToString:@"https"] && [[NSWorkspace sharedWorkspace] openURL:url];
    log_line("OPENED", what + (ok ? "" : " (macOS could not open it)"));
}
