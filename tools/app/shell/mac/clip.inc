// The pasteboard (docs/program-spec.md 141.2 and 141.5; sections 31 and 44): the recovery words' copy, marked for the
// programs that keep a history and kept on this computer, wiped after a minute only while it is still the frame's own;
// Help's support address, plain. Included by dn_shell.mm after install.inc. Written in round P144 with no Mac at
// hand: never compiled (141.11).

static bool g_clip_on = false;               // a copy of the frame's waits for its wipe
static NSInteger g_clip_count = 0;           // the pasteboard's change count right after the frame's own write (MB-I2)
static int g_clip_gen = 0;                   // the timed wipe belongs to one copy: a newer copy, or a wipe, outdates it
static int g_clip_copies = 0, g_clip_wipes = 0;
// nspasteboard.org's two marks: a program that keeps a history keeps no copy of what carries them
static NSString* const CLIP_CONCEALED = @"org.nspasteboard.ConcealedType";
static NSString* const CLIP_TRANSIENT = @"org.nspasteboard.TransientType";

static void wipe_secret(const char* why, bool closing);

// the words as text with the two marks, in one item and one write (never the words without the marks: C-I2, MB-I1),
// after the option that keeps what follows on this computer (no Universal Clipboard)
static bool copy_secret(const string& text) {
    int chars = dnmac::secret_chars(text);
    if (chars < 0) { log_line("CLIP", "not copied (empty, too long or not plain UTF-8 text)"); return false; }
    NSPasteboard* pb = [NSPasteboard generalPasteboard];
    NSString* words = [[NSString alloc] initWithBytes:text.data() length:text.size() encoding:NSUTF8StringEncoding];
    if (!pb || !words) { log_line("CLIP", "not copied (no pasteboard)"); return false; }
    [pb prepareForNewContentsWithOptions:NSPasteboardContentsCurrentHostOnly];   // emptied: an older copy of ours is gone too
    g_clip_on = false;
    g_clip_gen++;
    NSPasteboardItem* item = [[NSPasteboardItem alloc] init];
    bool ok = [item setString:@"1" forType:CLIP_CONCEALED] && [item setString:@"1" forType:CLIP_TRANSIENT]
              && [item setString:words forType:NSPasteboardTypeString];
    ok = ok && [pb writeObjects:@[item]];
    if (!ok) { [pb clearContents]; log_line("CLIP", "not copied"); return false; }
    g_clip_count = pb.changeCount;           // the number of the frame's own write: the wipe knows its copy by it
    g_clip_on = true;
    g_clip_copies++;
    int gen = g_clip_gen;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)g_clip_ms * (int64_t)NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
        if (gen == g_clip_gen && g_clip_on) wipe_secret("a minute passed", false);
    });
    log_line("CLIP", "copied " + std::to_string(chars) + " characters");
    return true;
}
// empties the pasteboard only while it still holds the frame's own copy (C-I3, MB-I2: dnmac::clip_wipe); anything
// copied after it is left. The page is told, except at the frame's end
static void wipe_secret(const char* why, bool closing) {
    if (!g_clip_on) return;
    NSPasteboard* pb = [NSPasteboard generalPasteboard];
    dnmac::ClipWipe w = dnmac::clip_wipe(true, (long long)g_clip_count, pb ? (long long)pb.changeCount : -1);
    g_clip_on = false;
    g_clip_gen++;
    if (w == dnmac::CW_WIPE) [pb clearContents];
    g_clip_wipes++;
    log_line("CLIP", w == dnmac::CW_WIPE ? string("wiped (") + why + ")" : string("left (replaced)"));
    if (!closing) to_page(dnmac::wiped_msg(w == dnmac::CW_WIPE));
}

// Help's "Write to us": our support address, plain (it is not a secret: never marked or wiped); with --test logged
// only, so a suite never touches a pasteboard with it (as Windows and Linux)
static void copy_address() {
    if (g_test) { log_line("COPIED", "the support address (a test: the clipboard untouched)"); return; }
    NSPasteboard* pb = [NSPasteboard generalPasteboard];
    bool ok = false;
    if (pb) {
        [pb clearContents];
        ok = [pb setString:@"support@deepnile.com" forType:NSPasteboardTypeString];
    }
    log_line("COPIED", ok ? "the support address" : "the support address could not be copied");
}

// the test hook's reading (141.7): the counts and the pasteboard's kinds by name, never its content
static J clip_json() {
    NSPasteboard* pb = [NSPasteboard generalPasteboard];
    J r = J::obj();
    r.set("waiting", g_clip_on);
    r.set("kept", (double)g_clip_count);
    r.set("now", pb ? (double)pb.changeCount : -1.0);
    r.set("copies", g_clip_copies);
    r.set("wipes", g_clip_wipes);
    r.set("ms", g_clip_ms);
    J kinds = J::arr();
    for (NSPasteboardType t in pb.types) kinds.push(str_of(t));
    r.set("kinds", kinds);
    return r;
}
