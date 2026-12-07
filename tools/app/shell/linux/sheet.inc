// The recovery sheet's print and PDF, and save-as (docs/program-spec.md 80.6 and 80.7; sections 32 and 38). Windows'
// messages and answers exactly: {"shell":"sheet","do":"print"|"pdf"|"show","ok",["cancelled"],["cloud"],["name"]} and
// {"shell":"save_as","path"} or {"shell":"save_as","cancelled"}. The print is WebKit's own print operation and the
// system's dialog; the PDF goes through GTK's file printer to the place the owner's save window gave (S-I3). Included
// by dn_shell.cpp after place.inc.

static bool g_sheet_busy = false;            // a save window, a print dialog or a PDF going on: one at a time
static string g_sheet_cloud;                 // a cloud place the save window gave, waiting for "Save here anyway" (an address)
static string g_sheet_last;                  // the last PDF written, for "Show in folder" (an address)
static bool g_save_busy = false;             // section 38's save window open
static GCancellable* g_dialog_cancel = nullptr;   // the open save window's: the frame's end closes it
static WebKitPrintOperation* g_print_dialog_op = nullptr;   // a print whose dialog is open (its own loop runs)
static int g_prints = 0, g_pdfs = 0;

static void sheet_reply(const char* what, bool ok, bool cancelled = false, bool cloud = false, const string& name = "") {
    J m = J::obj(); m.set("shell", "sheet"); m.set("do", what); m.set("ok", ok);
    if (cancelled) m.set("cancelled", true);
    if (cloud) m.set("cloud", true);
    if (!name.empty()) m.set("name", name);
    to_page(dn::dump(m));
}
static GtkPageSetup* a4_no_margins() {        // one A4 page, no margins: no header or footer of the browser's (32)
    GtkPageSetup* ps = gtk_page_setup_new();
    GtkPaperSize* a4 = gtk_paper_size_new(GTK_PAPER_NAME_A4);
    gtk_page_setup_set_paper_size(ps, a4);
    gtk_paper_size_free(a4);
    gtk_page_setup_set_orientation(ps, GTK_PAGE_ORIENTATION_PORTRAIT);
    gtk_page_setup_set_top_margin(ps, 0, GTK_UNIT_MM); gtk_page_setup_set_bottom_margin(ps, 0, GTK_UNIT_MM);
    gtk_page_setup_set_left_margin(ps, 0, GTK_UNIT_MM); gtk_page_setup_set_right_margin(ps, 0, GTK_UNIT_MM);
    return ps;
}
static GFile* downloads() {                   // the Downloads folder, else the home folder
    const char* d = g_get_user_special_dir(G_USER_DIRECTORY_DOWNLOAD);
    struct stat st;
    if (d && *d && stat(d, &st) == 0 && S_ISDIR(st.st_mode)) return g_file_new_for_path(d);
    return g_file_new_for_path(g_get_home_dir());
}
// inside GNOME's online accounts' drives (a GVFS mount of Google Drive or OneDrive): 32's OneDrive check as Linux has it
static bool in_cloud(GFile* f) {
    gchar* scheme = g_file_get_uri_scheme(f);
    bool c = scheme && (!strcmp(scheme, "google-drive") || !strcmp(scheme, "onedrive"));
    g_free(scheme);
    if (c) return true;
    gchar* p = g_file_get_path(f);
    if (!p) return false;
    string path = p;
    g_free(p);
    std::vector<string> roots;
    if (const char* rt = getenv("XDG_RUNTIME_DIR")) if (*rt) roots.push_back(string(rt) + "/gvfs/");
    roots.push_back("/run/user/" + std::to_string((unsigned)getuid()) + "/gvfs/");
    for (auto& r : roots) {
        if (path.compare(0, r.size(), r) != 0) continue;
        string m = path.substr(r.size());
        if (m.compare(0, 13, "google-drive:") == 0 || m.compare(0, 9, "onedrive:") == 0) return true;
    }
    return false;
}
static string display_name(const string& uri) {
    GFile* f = g_file_new_for_uri(uri.c_str());
    gchar* b = g_file_get_basename(f);
    string s = b ? b : "";
    g_free(b); g_object_unref(f);
    return s;
}

// ---------------------------------------------------------------- a print operation's end

struct PrintJob { string what, uri, err; bool failed = false, replied = false; };
static void print_job_free(gpointer p) { delete (PrintJob*)p; }
static gboolean unref_later(gpointer op) { g_object_unref(op); return G_SOURCE_REMOVE; }
static void on_print_failed(WebKitPrintOperation* op, GError* e, gpointer) {
    PrintJob* j = (PrintJob*)g_object_get_data(G_OBJECT(op), "dn-job");
    if (j) { j->failed = true; j->err = printable(e ? e->message : "?", 160); }
}
static void on_print_finished(WebKitPrintOperation* op, gpointer) {
    PrintJob* j = (PrintJob*)g_object_get_data(G_OBJECT(op), "dn-job");
    if (!j || j->replied) return;
    j->replied = true;
    g_sheet_busy = false;
    if (j->what == "print") {
        if (j->failed) log_line("SHEET", "not printed (" + j->err + ")");
        else { g_prints++; log_line("SHEET", "printed (sent to the printer)"); }
        sheet_reply("print", !j->failed);
    } else {
        GFile* f = g_file_new_for_uri(j->uri.c_str());
        GFileInfo* fi = j->failed ? nullptr : g_file_query_info(f, G_FILE_ATTRIBUTE_STANDARD_SIZE, G_FILE_QUERY_INFO_NONE, nullptr, nullptr);
        bool good = fi && g_file_info_get_size(fi) > 0;
        if (fi) g_object_unref(fi);
        g_object_unref(f);
        if (good) { g_pdfs++; g_sheet_last = j->uri; log_line("SHEET", "saved as PDF"); sheet_reply("pdf", true, false, false, display_name(j->uri)); }
        else { log_line("SHEET", "not saved" + (j->failed ? " (" + j->err + ")" : string(" (no file written)"))); sheet_reply("pdf", false); }
    }
    g_idle_add(unref_later, op);
}
static WebKitPrintOperation* new_print(const string& what, const string& uri) {
    WebKitPrintOperation* op = webkit_print_operation_new(g_view);
    GtkPageSetup* ps = a4_no_margins();
    webkit_print_operation_set_page_setup(op, ps);
    g_object_unref(ps);
    PrintJob* j = new PrintJob; j->what = what; j->uri = uri;
    g_object_set_data_full(G_OBJECT(op), "dn-job", j, print_job_free);
    g_signal_connect(op, "failed", G_CALLBACK(on_print_failed), nullptr);
    g_signal_connect(op, "finished", G_CALLBACK(on_print_finished), nullptr);
    return op;
}

// ---------------------------------------------------------------- print: the system's dialog

static void sheet_print() {
    if (!g_view) { sheet_reply("print", false); return; }
    g_sheet_busy = true;
    WebKitPrintOperation* op = new_print("print", "");
    g_print_dialog_op = op;
    // the system's dialog (GTK's: its printers and "Print to File"); it returns when the owner closes it, its own loop
    // running meanwhile (the frame's sources go on)
    WebKitPrintOperationResponse r = webkit_print_operation_run_dialog(op, g_win);
    g_print_dialog_op = nullptr;
    PrintJob* j = (PrintJob*)g_object_get_data(G_OBJECT(op), "dn-job");
    if (r == WEBKIT_PRINT_OPERATION_RESPONSE_CANCEL) {
        if (j && !j->replied) {
            j->replied = true;
            g_sheet_busy = false;
            log_line("SHEET", "print cancelled");
            sheet_reply("print", false, true);
            g_idle_add(unref_later, op);
        }
        return;
    }
    log_line("SHEET", "print asked (the print dialog's Print)");   // the answer waits for the operation's end
}

// ---------------------------------------------------------------- PDF: the save window, the cloud, GTK's file printer

static void write_pdf(const string& uri) {
    // GTK's file printer by the name its backend gives it in this locale; the output as PDF at the place chosen
    const char* printer = g_dgettext("gtk40", "Print to File");
    GtkPrintSettings* s = gtk_print_settings_new();
    gtk_print_settings_set_printer(s, printer);
    gtk_print_settings_set(s, GTK_PRINT_SETTINGS_OUTPUT_FILE_FORMAT, "pdf");
    gtk_print_settings_set(s, GTK_PRINT_SETTINGS_OUTPUT_URI, uri.c_str());
    GtkPaperSize* a4 = gtk_paper_size_new(GTK_PAPER_NAME_A4);
    gtk_print_settings_set_paper_size(s, a4);
    gtk_paper_size_free(a4);
    WebKitPrintOperation* op = new_print("pdf", uri);
    webkit_print_operation_set_print_settings(op, s);
    g_object_unref(s);
    g_sheet_busy = true;
    webkit_print_operation_print(op);         // finished or failed answer the page
}
static void pdf_place(GFile* f) {             // the owner's place: the cloud named first, else written
    gchar* u = g_file_get_uri(f);
    string uri = u ? u : "";
    g_free(u);
    if (uri.empty()) { log_line("SHEET", "not saved (the place has no address)"); sheet_reply("pdf", false); return; }
    if (in_cloud(f)) { g_sheet_cloud = uri; log_line("SHEET", "the place chosen is inside an online account's drive: asked first"); sheet_reply("pdf", false, false, true); return; }
    write_pdf(uri);
}
static void on_pdf_dialog(GObject* src, GAsyncResult* res, gpointer) {
    GError* e = nullptr;
    GFile* f = gtk_file_dialog_save_finish(GTK_FILE_DIALOG(src), res, &e);
    if (g_dialog_cancel) { g_object_unref(g_dialog_cancel); g_dialog_cancel = nullptr; }
    g_sheet_busy = false;
    if (!f) {
        bool closed = e && (g_error_matches(e, GTK_DIALOG_ERROR, GTK_DIALOG_ERROR_DISMISSED) || g_error_matches(e, GTK_DIALOG_ERROR, GTK_DIALOG_ERROR_CANCELLED));
        log_line("SHEET", closed ? "cancelled" : "not saved (no save window: " + printable(e ? e->message : "?", 120) + ")");
        if (e) g_error_free(e);
        sheet_reply("pdf", false, closed);
        return;
    }
    pdf_place(f);
    g_object_unref(f);
}
static void ask_pdf_place(const string& title) {
    if (g_test && !g_test_pdf_dir.empty()) {  // the suite's stand-in for the save window (LX-I4)
        GFile* f = g_file_new_for_path((g_test_pdf_dir + "/DeepNile recovery sheet.pdf").c_str());
        pdf_place(f);
        g_object_unref(f);
        return;
    }
    GtkFileDialog* d = gtk_file_dialog_new();
    gtk_file_dialog_set_title(d, title.empty() ? "Save as PDF" : title.c_str());
    gtk_file_dialog_set_initial_name(d, "DeepNile recovery sheet.pdf");
    GFile* dl = downloads();
    gtk_file_dialog_set_initial_folder(d, dl);
    g_object_unref(dl);
    GtkFileFilter* pdf = gtk_file_filter_new();
    gtk_file_filter_set_name(pdf, "PDF");
    gtk_file_filter_add_mime_type(pdf, "application/pdf");
    gtk_file_filter_add_suffix(pdf, "pdf");
    GListStore* fs = g_list_store_new(GTK_TYPE_FILE_FILTER);
    g_list_store_append(fs, pdf);
    gtk_file_dialog_set_filters(d, G_LIST_MODEL(fs));
    gtk_file_dialog_set_default_filter(d, pdf);
    g_object_unref(fs); g_object_unref(pdf);
    gtk_file_dialog_set_modal(d, TRUE);
    g_sheet_busy = true;
    g_dialog_cancel = g_cancellable_new();
    gtk_file_dialog_save(d, g_win, g_dialog_cancel, on_pdf_dialog, nullptr);
    g_object_unref(d);                        // the operation holds its own reference
}

static void on_folder_shown(GObject* src, GAsyncResult* res, gpointer) {
    GError* e = nullptr;
    if (!gtk_file_launcher_open_containing_folder_finish(GTK_FILE_LAUNCHER(src), res, &e)) {
        log_line("SHEET", "the folder could not be shown (" + printable(e ? e->message : "?", 120) + ")");
        if (e) g_error_free(e);
    }
}
static void sheet_from_page(const string& what, const J& m) {
    if (g_sheet_busy) return;                 // one at a time (32)
    if (what == "sheet_print") sheet_print();
    else if (what == "sheet_pdf") ask_pdf_place(m.str("title"));
    else if (what == "sheet_pdf_anyway") {
        if (g_sheet_cloud.empty()) { sheet_reply("pdf", false); return; }
        string uri = g_sheet_cloud;
        g_sheet_cloud.clear();
        log_line("SHEET", "inside an online account's drive, the owner's choice");
        write_pdf(uri);
    } else if (what == "sheet_show") {
        bool ok = !g_sheet_last.empty();
        if (ok && !g_test) {
            GFile* f = g_file_new_for_uri(g_sheet_last.c_str());
            GtkFileLauncher* l = gtk_file_launcher_new(f);
            gtk_file_launcher_open_containing_folder(l, g_win, nullptr, on_folder_shown, nullptr);
            g_object_unref(l); g_object_unref(f);
        }
        if (ok && g_test) log_line("SHEET", "show in folder asked (a test: nothing opened)");
        sheet_reply("show", ok);
    }
}

// ---------------------------------------------------------------- save as (section 38): the owner chooses where

static void save_reply(const string& path, bool cancelled) {
    J r = J::obj(); r.set("shell", "save_as");
    if (!path.empty()) r.set("path", path); else r.set("cancelled", cancelled);
    to_page(dn::dump(r));
}
static void on_save_dialog(GObject* src, GAsyncResult* res, gpointer) {
    GError* e = nullptr;
    GFile* f = gtk_file_dialog_save_finish(GTK_FILE_DIALOG(src), res, &e);
    if (g_dialog_cancel) { g_object_unref(g_dialog_cancel); g_dialog_cancel = nullptr; }
    g_save_busy = false;
    if (!f) {
        bool closed = e && (g_error_matches(e, GTK_DIALOG_ERROR, GTK_DIALOG_ERROR_DISMISSED) || g_error_matches(e, GTK_DIALOG_ERROR, GTK_DIALOG_ERROR_CANCELLED));
        log_line("SAVE", closed ? "the save window was closed" : "no save window (" + printable(e ? e->message : "?", 120) + ")");
        if (e) g_error_free(e);
        save_reply("", closed);
        return;
    }
    gchar* p = g_file_get_path(f);            // the engine writes there: a local file only
    g_object_unref(f);
    if (!p) { log_line("SAVE", "the place chosen is not a local file"); save_reply("", false); return; }
    string path = p;
    g_free(p);
    log_line("SAVE", "a place chosen");
    save_reply(path, false);
}
static void save_as(const string& name0, const string& title) {
    string name = name0.empty() ? "DeepNile.txt" : name0;
    for (char& c : name) if (c == '/') c = '-';    // a name, never a path from the page
    if (g_save_busy || g_sheet_busy) { log_line("SAVE", "a second save window while one is open: answered cancelled"); save_reply("", true); return; }
    if (g_test && !g_test_save_dir.empty()) { save_reply(g_test_save_dir + "/" + name, false); return; }   // the suite's stand-in (LX-I4)
    GtkFileDialog* d = gtk_file_dialog_new();
    if (!title.empty()) gtk_file_dialog_set_title(d, title.c_str());
    gtk_file_dialog_set_initial_name(d, name.c_str());
    GFile* dl = downloads();
    gtk_file_dialog_set_initial_folder(d, dl);
    g_object_unref(dl);
    gtk_file_dialog_set_modal(d, TRUE);
    g_save_busy = true;
    g_dialog_cancel = g_cancellable_new();
    gtk_file_dialog_save(d, g_win, g_dialog_cancel, on_save_dialog, nullptr);
    g_object_unref(d);
}

// the frame's end with a dialog open: the print dialog closed by its window (its own loop then ends), a save window
// by its cancellable
static void dialogs_close() {
    if (g_dialog_cancel) g_cancellable_cancel(g_dialog_cancel);
    if (!g_print_dialog_op) return;
    GList* all = gtk_window_list_toplevels();
    for (GList* l = all; l; l = l->next) {
        GtkWindow* w = GTK_WINDOW(l->data);
        if (w != g_win && strstr(G_OBJECT_TYPE_NAME(w), "Print")) { log_line("SHEET", "the print dialog closed: the frame ends"); gtk_window_close(w); }
    }
    g_list_free(all);
}
