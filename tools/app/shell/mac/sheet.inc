// The recovery sheet's print and PDF, and save-as (docs/program-spec.md 141.3 and 141.4; sections 32 and 38). Windows'
// and Linux's messages and answers exactly: {"shell":"sheet","do":"print"|"pdf"|"show","ok",["cancelled"],["cloud"],
// ["name"]} and {"shell":"save_as","path"} or {"shell":"save_as","cancelled"}. The page printed is the main view's
// own, in print media (only the sheet shows): the print is WebKit's print operation with macOS's panel; the PDF is the
// same operation with no panel, its job saved at the place the owner's save panel gave (S-I3). The words are in no
// log line and in no file but that one (MB-I3). Included by dn_shell.mm after links.inc. Written in round P144 with
// no Mac at hand: never compiled (141.11).

static bool g_sheet_busy = false;            // a save panel, the print panel or a PDF on the way: one at a time (MB-I4)
static bool g_save_busy = false;             // section 38's save panel is open
static string g_sheet_cloud;                 // a place inside a cloud folder, waiting for "Save here anyway" (a path)
static string g_sheet_last;                  // the last PDF written, for "Show in folder" (a path)
static string g_test_pdf_dir;                // --test-pdf-dir: stands in for the PDF's save panel in the suite only
static string g_test_save_dir;               // --test-save-dir: the same for section 38's save-as
static string g_test_cloud;                  // --test-cloud: a folder that counts as a cloud one in the suite only
static int g_prints = 0, g_pdfs = 0;
static NSSavePanel* g_panel = nil;           // the open save panel (the hook presses its buttons, 141.7)
static const char* g_panel_kind = "";        // "pdf" or "save" while one is open
static NSPrintOperation* g_print_op = nil;   // the operation on the way, kept until its end
static string g_print_what, g_print_path;    // "print" or "pdf", and the PDF's place

@interface DNSheetEnd : NSObject
- (void)printOperationDidRun:(NSPrintOperation*)op success:(BOOL)success contextInfo:(void*)info;
@end
static DNSheetEnd* g_sheet_end = nil;

static void sheet_reply(const char* what, bool ok, bool cancelled = false, bool cloud = false, const string& name = "") {
    to_page(dnmac::sheet_msg(what, ok, cancelled, cloud, name));
}
static NSURL* downloads_url() {              // the Downloads folder, else the home folder
    NSFileManager* fm = [NSFileManager defaultManager];
    NSArray<NSURL*>* u = [fm URLsForDirectory:NSDownloadsDirectory inDomains:NSUserDomainMask];
    BOOL dir = NO;
    if (u.count && u[0].path && [fm fileExistsAtPath:u[0].path isDirectory:&dir] && dir) return u[0];
    return [NSURL fileURLWithPath:NSHomeDirectory() isDirectory:YES];
}
static string real_of(const string& p) { char b[PATH_MAX + 1]; return realpath(p.c_str(), b) ? string(b) : p; }
// 32's OneDrive check as the Mac has it: the place's folder, every link resolved, inside iCloud Drive or a provider's
// folder (dnmac::cloud_place), or a folder macOS itself says is iCloud's (a Desktop or Documents kept there)
static bool in_cloud(const string& path) {
    string dir = dnmac::parent_dir(path);
    string real = real_of(dir) + "/" + dnmac::base_name(path);
    std::vector<string> roots = dnmac::cloud_roots(real_of(str_of(NSHomeDirectory())));
    if (g_test && !g_test_cloud.empty()) roots.push_back(real_of(g_test_cloud));
    if (dnmac::cloud_place(real, roots)) return true;
    NSNumber* ubiq = nil;
    NSURL* d = [NSURL fileURLWithPath:ns_of(dir) isDirectory:YES];
    return [d getResourceValue:&ubiq forKey:NSURLIsUbiquitousItemKey error:nil] && ubiq.boolValue;
}

// ---------------------------------------------------------------- the print operation: the panel's, or the PDF's

// one A4 page upright, no margins, scale 1, no header or footer of the system's (32)
static void sheet_page(NSPrintInfo* pi) {
    pi.paperSize = NSMakeSize(dnmac::A4_W, dnmac::A4_H);
    pi.orientation = NSPaperOrientationPortrait;
    pi.topMargin = 0; pi.bottomMargin = 0; pi.leftMargin = 0; pi.rightMargin = 0;
    pi.horizontallyCentered = NO;
    pi.verticallyCentered = NO;
    pi.scalingFactor = 1.0;
    [pi.dictionary setObject:@NO forKey:NSPrintHeaderAndFooter];
}
// what: "print" (the owner's printer and macOS's panel) or "pdf" (no panel: the job saved at path). False when no
// operation can be made; else its end answers the page (DNSheetEnd)
static bool run_print(const string& what, const string& path) {
    if (!g_view || !g_win) return false;
    bool pdf = what == "pdf";
    NSPrintInfo* pi = pdf ? [[NSPrintInfo alloc] initWithDictionary:@{}] : [[NSPrintInfo sharedPrintInfo] copy];
    if (!pi) return false;
    sheet_page(pi);
    if (pdf) {
        pi.jobDisposition = NSPrintSaveJob;
        [pi.dictionary setObject:[NSURL fileURLWithPath:ns_of(path) isDirectory:NO] forKey:NSPrintJobSavingURL];
    }
    NSPrintOperation* op = [g_view printOperationWithPrintInfo:pi];
    if (!op) return false;
    op.showsPrintPanel = !pdf;
    op.showsProgressPanel = !pdf;
    op.jobTitle = @"DeepNile recovery sheet";
    op.view.frame = g_view.bounds;           // a WKWebView's print operation prints nothing without its view's size
    g_print_op = op; g_print_what = what; g_print_path = path;
    g_sheet_busy = true;
    // as a sheet of the window, never -runOperation (WebKit draws its pages from its own process and needs the run loop)
    [op runOperationModalForWindow:g_win delegate:g_sheet_end didRunSelector:@selector(printOperationDidRun:success:contextInfo:) contextInfo:nullptr];
    return true;
}
@implementation DNSheetEnd
- (void)printOperationDidRun:(NSPrintOperation*)op success:(BOOL)success contextInfo:(void*)info {
    (void)op; (void)info;
    string what = g_print_what, path = g_print_path;
    g_print_op = nil; g_print_what.clear(); g_print_path.clear();
    g_sheet_busy = false;
    if (what == "print") {
        // AppKit says done or not, never why: not done is the owner's Cancel far more often than a failed job, and
        // macOS shows its own alert for a job it cannot make (141's decision; named)
        if (success) { g_prints++; log_line("SHEET", "printed (sent to the printer)"); sheet_reply("print", true); }
        else { log_line("SHEET", "print cancelled, or not printed"); sheet_reply("print", false, true); }
        return;
    }
    if (what != "pdf") return;
    struct stat st;
    bool good = success && stat(path.c_str(), &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 0;
    if (good) { g_pdfs++; g_sheet_last = path; log_line("SHEET", "saved as PDF"); sheet_reply("pdf", true, false, false, dnmac::base_name(path)); }
    else { log_line("SHEET", "not saved (no file written)"); sheet_reply("pdf", false); }
}
@end

// ---------------------------------------------------------------- PDF: the save panel, the cloud, the writing

static void write_pdf(const string& path) {
    if (!run_print("pdf", path)) { log_line("SHEET", "not saved (no print operation)"); sheet_reply("pdf", false); }
}
static void pdf_place(const string& path) {   // the owner's place: the cloud named first, else written
    if (in_cloud(path)) {
        g_sheet_cloud = path;
        log_line("SHEET", "the place chosen is inside a folder a cloud service copies: asked first");
        sheet_reply("pdf", false, false, true);
        return;
    }
    write_pdf(path);
}
static void ask_pdf_place(const string& title) {
    if (g_test && !g_test_pdf_dir.empty()) { pdf_place(g_test_pdf_dir + "/DeepNile recovery sheet.pdf"); return; }   // the suite's stand-in
    NSSavePanel* p = [NSSavePanel savePanel];
    p.nameFieldStringValue = @"DeepNile recovery sheet.pdf";
    p.allowedContentTypes = @[UTTypePDF];     // the panel adds the ending itself and asks before replacing a file
    p.allowsOtherFileTypes = NO;
    p.extensionHidden = NO;
    p.canCreateDirectories = YES;
    p.directoryURL = downloads_url();
    if (!title.empty()) p.message = ns_of(dnmac::printable(title, 200));
    g_sheet_busy = true;
    g_panel = p; g_panel_kind = "pdf";
    [p beginSheetModalForWindow:g_win completionHandler:^(NSModalResponse result) {
        NSURL* u = result == NSModalResponseOK ? p.URL : nil;
        g_panel = nil; g_panel_kind = "";
        if (result != NSModalResponseOK) { g_sheet_busy = false; log_line("SHEET", "cancelled"); sheet_reply("pdf", false, true); return; }
        if (!u || !u.isFileURL || !u.path.length) { g_sheet_busy = false; log_line("SHEET", "not saved (the place is not a local file)"); sheet_reply("pdf", false); return; }
        string path = str_of(u.path);
        [p orderOut:nil];
        // once the panel's own sheet has ended: the print operation is run for the same window
        dispatch_async(dispatch_get_main_queue(), ^{ g_sheet_busy = false; pdf_place(path); });
    }];
}

static void sheet_from_page(const string& what, const J& m) {
    if (g_sheet_busy || g_save_busy) return;  // one at a time (32): ignored, as the other frames
    if (!g_win || !g_win.visible) {           // no panel is ever attached to a window that is not shown
        if (what == "sheet_print" || what == "sheet_pdf" || what == "sheet_pdf_anyway") {
            log_line("SHEET", "asked while the window is not shown: not done");
            sheet_reply(what == "sheet_print" ? "print" : "pdf", false);
            return;
        }
    }
    if (what == "sheet_print") {
        if (g_test) { log_line("SHEET", "print asked (a test: no print window)"); sheet_reply("print", true); return; }   // as Windows
        if (!run_print("print", "")) { log_line("SHEET", "not printed (no print operation)"); sheet_reply("print", false); }
    } else if (what == "sheet_pdf") ask_pdf_place(m.str("title"));
    else if (what == "sheet_pdf_anyway") {
        if (g_sheet_cloud.empty()) { sheet_reply("pdf", false); return; }
        string path = g_sheet_cloud;
        g_sheet_cloud.clear();
        log_line("SHEET", "inside a cloud folder, the owner's choice");
        write_pdf(path);
    } else if (what == "sheet_show") {
        bool ok = !g_sheet_last.empty();
        if (ok && !g_test) [[NSWorkspace sharedWorkspace] activateFileViewerSelectingURLs:@[[NSURL fileURLWithPath:ns_of(g_sheet_last) isDirectory:NO]]];
        if (ok && g_test) log_line("SHEET", "show in folder asked (a test: nothing opened)");
        sheet_reply("show", ok);
    }
}

// ---------------------------------------------------------------- save as (section 38): the owner chooses where

// the page's name made a file's name (dnmac::save_name: never a path); the frame writes nothing here, the engine does
static void save_as(const string& name0, const string& title) {
    string name = dnmac::save_name(name0);
    if (g_save_busy || g_sheet_busy) { log_line("SAVE", "a second save window while one is open: answered cancelled"); to_page(dnmac::save_msg("", true)); return; }
    if (g_test && !g_test_save_dir.empty()) { to_page(dnmac::save_msg(g_test_save_dir + "/" + name, false)); return; }   // the suite's stand-in
    if (!g_win || !g_win.visible) { log_line("SAVE", "asked while the window is not shown: no save window"); to_page(dnmac::save_msg("", false)); return; }
    NSSavePanel* p = [NSSavePanel savePanel];
    p.nameFieldStringValue = ns_of(name);
    p.extensionHidden = NO;
    p.canCreateDirectories = YES;
    p.directoryURL = downloads_url();
    if (!title.empty()) p.message = ns_of(dnmac::printable(title, 200));
    g_save_busy = true;
    g_panel = p; g_panel_kind = "save";
    [p beginSheetModalForWindow:g_win completionHandler:^(NSModalResponse result) {
        NSURL* u = result == NSModalResponseOK ? p.URL : nil;
        g_panel = nil; g_panel_kind = "";
        g_save_busy = false;
        if (result != NSModalResponseOK) { log_line("SAVE", "the save window was closed"); to_page(dnmac::save_msg("", true)); return; }
        if (!u || !u.isFileURL || !u.path.length) { log_line("SAVE", "the place chosen is not a local file"); to_page(dnmac::save_msg("", false)); return; }
        log_line("SAVE", "a place chosen");
        to_page(dnmac::save_msg(str_of(u.path), false));
    }];
}

// ---------------------------------------------------------------- the test hook's readings (141.7; --test only)

static J panel_json() {
    J r = J::obj();
    r.set("open", g_panel != nil);
    r.set("kind", g_panel_kind);
    r.set("name", g_panel ? str_of(g_panel.nameFieldStringValue) : string());
    r.set("sheet_busy", g_sheet_busy);
    r.set("save_busy", g_save_busy);
    r.set("cloud_waits", !g_sheet_cloud.empty());
    r.set("prints", g_prints);
    r.set("pdfs", g_pdfs);
    r.set("links", g_links_opened);
    return r;
}
static bool panel_end(bool ok) {             // the open save panel's own button, as its press
    if (!g_panel) return false;
    if (ok) [g_panel ok:nil]; else [g_panel cancel:nil];
    return true;
}
