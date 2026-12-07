// Section 99 (round P99): DeepNile as a system package on Linux. The release keys' check of a new package
// (--verify-package, 99.5), the install's kind beside the engine (installed-by), and the program folder that the system's
// package manager changes under a running engine (99.6). Included by dn_engine.cpp after update.inc (it uses its
// client's setup: g_up_mirrors, g_up_root_file, g_up_require_log, up_shipped_dir, g_sys_kick) and before check.inc.
static string arg_after(const std::vector<string>& av, const char* name);   // main's (dn_engine.cpp)
static void request_stop(const string& why);                                // dn_engine.cpp

// ---- 99.6: the install's kind: "self" with no installed-by beside the engine (42's own path), "deb" or "rpm", and
// "system" for any other content or a file that cannot be read (nothing is applied by mistake)
static string g_sys_by = "self";
static string sys_by_read() {
    Path f = dnos::join(up_shipped_dir(), DN_T("installed-by"));
    if (!dnos::exists(f)) return "self";
    string t;
    if (!read_file(f, t, 64)) return "system";
    while (!t.empty() && (t.back() == '\n' || t.back() == '\r' || t.back() == ' ')) t.pop_back();
    return t == "deb" || t == "rpm" ? t : "system";
}
static bool sys_install() { return g_sys_by != "self"; }
// the program's form for the newest version's search (99.6): the package this computer has; "system" the .run's
static bool sys_form(string& dir, string& ext) {
#if defined(__aarch64__)
    const char* deb = "_arm64.deb"; const char* rpm = "-1.aarch64.rpm";
#else
    const char* deb = "_amd64.deb"; const char* rpm = "-1.x86_64.rpm";
#endif
    if (g_sys_by == "deb") { dir = "linux/deepnile_"; ext = deb; return true; }
    if (g_sys_by == "rpm") { dir = "linux/deepnile-"; ext = rpm; return true; }
    return dnos::release_form(dir, ext);
}

// ---- 99.6: the folder under a running engine. 0 same, 1 changing (.changing there, or the folder unreadable), 2 changed
// (release.txt's bytes other than at the start), 3 removed (release.txt gone). Read every 5 s and before a child's start.
static std::atomic<int> g_sys_folder{0};
static string g_sys_release0;               // release.txt's bytes at the start
static std::mutex g_sys_mu;                 // g_sys_to's (the supervisor writes it, update.get reads it); taken alone
static string g_sys_to;                     // changed: the new release.txt (trimmed)
static std::atomic<bool> g_sys_halted{false};   // the running version halted: no child of the network starts (99.6)
static Path g_sys_check_file;            // 128.6: main's --sys-check-file with --test; else the package's own place on Linux
static J g_sys_check;                    // 128.6: null or the record (update.get's sys_check); g_sys_mu
static void sys_check_read();            // 128.6, below
static uint64_t g_sys_next = 0;
static double g_sys_changing_at = 0;        // when .changing was first seen (unix time; its file's own time when older)
static std::atomic<bool> g_sys_stale_said{false};   // update.get's folder_stale (read under g_up_mu, written by the supervisor)
static bool g_sys_removed_done = false;
static const char* sys_folder_word(int f) { return f == 1 ? "changing" : f == 2 ? "changed" : f == 3 ? "removed" : "same"; }
static void sys_start() {
    g_sys_by = sys_by_read();
    if (!sys_install()) return;
#if defined(__linux__)
    if (g_sys_check_file.empty()) g_sys_check_file = DN_T("/var/lib/deepnile/pkgcheck/last");   // 128.5
#endif
    read_file(dnos::join(up_shipped_dir(), DN_T("release.txt")), g_sys_release0, 64);
    LOG.line("SYSTEM", "installed by the system's package manager (" + g_sys_by + "): its updates are the system's (program-spec 99.6)");
    // a halt the last refresh brought holds from the start (the kept root, verified when it was stored), not only from
    // the next refresh a minute after READY
    string rr; tuf::Meta root; tuf::Err e;
    if (read_file(dnos::join(up_meta(), DN_T("root.json")), rr, 1 << 19) && tuf::load(rr, "root", root, e) && tuf::halted(root).count(rep_release())) {
        g_sys_halted = true;
        LOG.line("UPDATE", "HALTED " + rep_release() + ", the running version (the kept root): the network's children are not started (99.6)");
    }
}
static int sys_folder_read(string& to) {
    Path dir = up_shipped_dir();
    Path rel = dnos::join(dir, DN_T("release.txt"));
    if (dnos::exists(dnos::join(dir, DN_T(".changing")))) return 1;
    if (!dnos::exists(dir)) return 3;
    string now;
    if (!dnos::exists(rel)) return 3;
    if (!read_file(rel, now, 64)) return 1;
    if (now == g_sys_release0) return 0;
    to = now;
    while (!to.empty() && (to.back() == '\n' || to.back() == '\r' || to.back() == ' ')) to.pop_back();
    return 2;
}
// with g_mu held (supervise's tick and child_may_start): false while a child may not start (SY-I4)
static bool sys_children_ok();
static void sys_tick(uint64_t now) {
    if (!sys_install() || now < g_sys_next) return;
    g_sys_next = now + std::max<uint64_t>(100, scaled(5));
    sys_check_read();   // 128.6
    string to; int f = sys_folder_read(to);
    if (f == 1) {
        if (g_sys_changing_at == 0) g_sys_changing_at = unix_now();
        if (!g_sys_stale_said && unix_now() - g_sys_changing_at > 1800.0 * g_scale) {
            g_sys_stale_said = true;
            LOG.line("SYSTEM", "the system began changing the program's folder more than 30 minutes ago and has not finished (.changing is still there)");
            g_sys_kick = true; g_up_cv.notify_all();
        }
    } else { g_sys_changing_at = 0; g_sys_stale_said = false; }
    int was = g_sys_folder.exchange(f);
    {
        std::lock_guard<std::mutex> g(g_sys_mu);
        if (was == f && (f != 2 || to == g_sys_to)) return;
        g_sys_to = f == 2 ? to : string();
    }
    LOG.line("SYSTEM", string("the program's folder: ") + sys_folder_word(f) + (f == 2 ? " (release " + to + ")" : "") +
             (f == 1 ? ": no child starts until the system has finished" :
              f == 2 ? ": the program starts again at a calm moment; a child that ends is not started again until then" :
              f == 3 ? ": the program was removed; its children stop and the engine ends" : ""));
    g_sys_kick = true; g_up_cv.notify_all();
    if (f == 3 && !g_sys_removed_done) {   // 99.6: the start at sign-in entry that names the vanished program, then the end
        g_sys_removed_done = true;
#if defined(__linux__)
        for (auto& n : start_entries()) {
            Path e = dnos::lx::autostart_dir() + "/" + n + ".desktop";
            LOG.line("SYSTEM", dnos::remove(e) ? "the start at sign-in entry removed: it named the removed program" : "the start at sign-in entry could not be removed");
        }
#endif
        request_stop("the program was removed by the system's package manager (program-spec 99.6)");
    }
}
static bool sys_children_ok() {   // read afresh: "before any child's start" (99.6), not the last tick's
    if (!sys_install()) return true;
    string to;
    return !g_sys_halted.load() && g_sys_folder.load() == 0 && sys_folder_read(to) == 0;
}
// update.get's fields (99.6): by, folder (and folder_to when changed), halted; g_up_mu held
static void sys_up_fields(J& r) {
    r.set("by", g_sys_by);
    int f = g_sys_folder.load();
    r.set("folder", sys_folder_word(f));
    string to; J chk; { std::lock_guard<std::mutex> g(g_sys_mu); to = g_sys_to; chk = g_sys_check; }
    if (f == 2) r.set("folder_to", to); else r.set("folder_to", J());
    r.set("halted", g_sys_halted.load());
    r.set("folder_stale", f == 1 && g_sys_stale_said.load());
    r.set("sys_check", sys_install() ? chk : J());   // 128.6
}
// the refresh's word on the running version (g_up_mu held): halted by the release keys, or no longer
static void sys_halted_seen(bool h) {
    if (!sys_install() || g_sys_halted.load() == h) return;
    g_sys_halted = h;
    LOG.line("UPDATE", h ? "HALTED " + rep_release() + ", the running version: the network's children are not started; the system's updates bring the next one (99.6)"
                         : rep_release() + " is no longer halted: the network's children may start");
}

// ---- 99.5: the release keys' check of a new package (dn-engine --verify-package FILE|- --kind deb|rpm --version V)
// No data folder, no log file, no child, no network but the mirrors. One line on stdout; 0 ok, 1 refused, 2 cannot ask.
static string sys_pkg_target(const string& kind, const string& v) {
#if defined(__aarch64__)
    return kind == "deb" ? "linux/deepnile_" + v + "_arm64.deb" : "linux/deepnile-" + v + "-1.aarch64.rpm";
#else
    return kind == "deb" ? "linux/deepnile_" + v + "_amd64.deb" : "linux/deepnile-" + v + "-1.x86_64.rpm";
#endif
}
static Path sys_temp_dir() {   // a folder of its own, 0700 (make_dir's mode), in the system's temporary place (os.h)
    Path base = dnos::temp_root();
    if (base.empty()) return Path();
    for (int i = 0; i < 20; i++) {
        unsigned char r[8]; if (!dnos::random(r, sizeof r)) return Path();
        Path d = dnos::join(base, W("dn-pkgcheck-" + tuf::hex(string((const char*)r, sizeof r))));
        if (!dnos::exists(d) && dnos::make_dir(d)) return d;
    }
    return Path();
}
// the package's bytes: "-" the standard input (opened by root's script), else a file. More than cap bytes are not read
// whole: got says how many there were (on the input, at least cap + 1). False when it could not be read
static bool sys_read_input(const string& file, size_t cap, string& out, int64_t& got) {
    if (file == "-") { if (!dnos::read_stdin(out, cap)) return false; got = (int64_t)out.size(); return true; }
    got = dnos::size(W(file));
    if (got < 0) return false;
    return got > (int64_t)cap || read_file(W(file), out, cap);
}
// one refresh for 99.5 and 128.3: a temporary metadata folder of its own, removed when the run ends
struct SysPkgRun {
    Path tmp;
    std::set<Path> wrote;
    tuf::Client c;
    ~SysPkgRun() { for (auto& n : wrote) dnos::remove(dnos::join(tmp, n)); if (!tmp.empty()) dnos::remove_dir(tmp); }
};
// the first trust (the release's shipped metadata beside the engine, 98.5; a test's --update-root for the root), then
// 42.2's refresh and the log. 0 when the targets may be read; else the line ("cannot_ask why: ..." 2, "refused why: ..." 1)
static int sys_pkg_refresh(SysPkgRun& R, string& line) {
    if (g_up_mirrors.empty()) { line = "cannot_ask no_answer: no mirror (a test names its own)"; return 2; }
    R.tmp = sys_temp_dir();
    if (R.tmp.empty()) { line = "cannot_ask no_root: no temporary folder"; return 2; }
    string r;
    Path src = g_up_root_file.empty() ? dnos::join(up_shipped_dir(), DN_T("root.json")) : g_up_root_file;
    if (!read_file(src, r, 1 << 19)) { line = "cannot_ask no_root: no trusted root beside the program"; return 2; }
    static const struct { const char* name; size_t cap; } SHIPPED[] = {{"timestamp.json", 16384}, {"snapshot.json", 2000000}, {"targets.json", 5000000}};
    for (auto& s : SHIPPED) { string b; if (read_file(dnos::join(up_shipped_dir(), W(s.name)), b, s.cap) && write_atomic(dnos::join(R.tmp, W(s.name)), b)) R.wrote.insert(W(s.name)); }
    if (!write_atomic(dnos::join(R.tmp, DN_T("root.json")), r)) { line = "cannot_ask no_root: the temporary folder"; return 2; }
    R.wrote.insert(DN_T("root.json"));
    tuf::Client& c = R.c;
    for (auto& m : g_up_mirrors) { c.mirrors.push_back(m + "metadata/"); c.target_bases.push_back(m + "targets/"); }
    c.now = (int64_t)time(nullptr);
    c.fetch = [](const string& url, size_t max, string& body) { return tufhttp::get(url, max, body); };
    c.store = [&R](const string& n, const string& b) { bool ok = write_atomic(dnos::join(R.tmp, W(n)), b); if (ok) R.wrote.insert(W(n)); return ok; };
    c.read = [&R](const string& n, string& b) { return read_file(dnos::join(R.tmp, W(n)), b, 8u << 20); };
    c.drop = [&R](const string& n) { dnos::remove(dnos::join(R.tmp, W(n))); };
    tuf::Err e;
    if (!c.refresh(e) || !c.log_check(g_up_require_log, string(), e)) {
        string why = e.why.empty() ? "no_answer" : e.why;
        if (why == "log_missing" || why == "log_stopped") { line = "refused " + why + ": " + e.msg; return 1; }
        line = "cannot_ask " + why + ": " + e.msg;
        return 2;
    }
    return 0;
}
// version v's target for this kind, signed as program v, not halted, with a signed length: "" when it is (info set),
// else the refusal's words after "refused "
static string sys_pkg_target_ok(tuf::Client& c, const string& kind, const string& v, const tuf::V*& info) {
    string name = sys_pkg_target(kind, v);
    info = c.target(name);
    if (!info) return "no_target: the release keys' targets name no " + name;
    const tuf::V* cu = info->get("custom");
    const tuf::V* ck = cu ? cu->get("kind") : nullptr; const tuf::V* cv = cu ? cu->get("version") : nullptr;
    if (!ck || !ck->is(tuf::V::STR) || ck->s != "program" || !cv || !cv->is(tuf::V::STR) || cv->s != v) return "bad_version: " + name + " is not signed as program " + v;
    if (tuf::halted(c.root).count(v)) return "halted: release " + v + " was stopped by the release keys";
    const tuf::V* l = info->get("length");
    if (!l || !l->is(tuf::V::INT) || l->i < 0) return "length: " + name + " has no signed length";
    return "";
}
static int verify_package_main(const std::vector<string>& av) {
    string file = arg_after(av, "--verify-package"), kind = arg_after(av, "--kind"), v = arg_after(av, "--version");
    auto say = [](const string& l, int code) { printf("%s\n", l.c_str()); fflush(stdout); return code; };
    if (file.empty() || (kind != "deb" && kind != "rpm")) return say("refused usage: --verify-package FILE|- --kind deb|rpm --version X.Y.Z", 1);
    if (!rep_version_ok(v)) return say("refused bad_version " + v, 1);
    string line;
    int code;
    {
        SysPkgRun R;   // its folder removed before the line is said (SY14 reads the line, then the folder)
        code = sys_pkg_refresh(R, line);
        if (code == 0) {
            const tuf::V* info = nullptr;
            string bad = sys_pkg_target_ok(R.c, kind, v, info);
            if (!bad.empty()) { line = "refused " + bad; code = 1; }
            else {
                string name = sys_pkg_target(kind, v);
                const tuf::V* l = info->get("length");
                string bytes; int64_t got = 0;
                tuf::Err he;
                if (!sys_read_input(file, (size_t)l->i, bytes, got)) { line = "refused not_found: the package could not be read"; code = 1; }
                else if (got != l->i || (int64_t)bytes.size() != l->i) {
                    line = "refused length: " + std::string(got > l->i && file == "-" ? "more than the signed " : std::to_string((long long)got) + " bytes, signed ") + std::to_string((long long)l->i);
                    code = 1;
                }
                else if (!tuf::length_hashes(bytes, info, name, he)) { line = "refused hash: " + he.msg; code = 1; }
                else line = "ok " + v + " " + tuf::hex(tuf::sha256(bytes)).substr(0, 12);
            }
        }
    }
    return say(line, code);
}

// ---- 128.3: the index check (dn-engine --verify-index V:SIZE:SHA256[,...] --kind deb|rpm): the pairs an index gives
// its files, against the release keys' targets, without the files. One line a pair in their order (ok V, refused V why:
// ..., cannot_ask V why: ...); 0 every line ok, 1 one refused, 2 could not ask. At most 16 pairs.
static int verify_index_main(const std::vector<string>& av) {
    string list = arg_after(av, "--verify-index"), kind = arg_after(av, "--kind");
    auto say = [](const string& l) { printf("%s\n", l.c_str()); };
    if (list.empty() || (kind != "deb" && kind != "rpm")) { say("refused usage: --verify-index V:SIZE:SHA256[,...] --kind deb|rpm"); fflush(stdout); return 1; }
    struct Pair { string v; int64_t size = -1; string sha; bool well = false; };
    std::vector<Pair> ps;
    for (size_t i = 0; i <= list.size() && ps.size() < 16;) {
        size_t j = list.find(',', i); if (j == string::npos) j = list.size();
        string item = list.substr(i, j - i);
        i = j + 1;
        Pair p;
        size_t a = item.find(':'), b = a == string::npos ? a : item.find(':', a + 1);
        p.v = item.substr(0, a == string::npos ? item.size() : a);
        if (b != string::npos) {
            string sz = item.substr(a + 1, b - a - 1), sh = item.substr(b + 1);
            bool digits = !sz.empty() && sz.size() <= 15 && sz.find_first_not_of("0123456789") == string::npos;
            bool hexok = sh.size() == 64 && sh.find_first_not_of("0123456789abcdef") == string::npos;
            if (digits && hexok && rep_version_ok(p.v)) { p.size = std::stoll(sz); p.sha = sh; p.well = true; }
        }
        string shown;   // a malformed version said as printable letters only, 32 at most
        for (char ch : p.v) if (shown.size() < 32 && ((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || ch == '.' || ch == '-' || ch == '+' || ch == '~')) shown += ch;
        p.v = shown.empty() ? "-" : shown;
        ps.push_back(p);
    }
    bool any_well = false;
    for (auto& p : ps) any_well = any_well || p.well;
    string why;
    int refreshed = 1, worst = 0;
    SysPkgRun R;
    if (any_well) refreshed = sys_pkg_refresh(R, why);
    for (auto& p : ps) {
        string out;
        if (!p.well) out = "refused " + p.v + " bad_version: not V:SIZE:SHA256 with V as X.Y.Z";
        else if (refreshed != 0) { size_t sp = why.find(' '); out = why.substr(0, sp) + " " + p.v + why.substr(sp); }
        else {
            const tuf::V* info = nullptr;
            string bad = sys_pkg_target_ok(R.c, kind, p.v, info);
            if (bad.empty()) {
                string name = sys_pkg_target(kind, p.v);
                const tuf::V* l = info->get("length");
                const tuf::V* hs = info->get("hashes");
                const tuf::V* h = hs && hs->is(tuf::V::OBJ) ? hs->get("sha256") : nullptr;
                string want = h && h->is(tuf::V::STR) ? h->s : string();
                for (auto& ch : want) if (ch >= 'A' && ch <= 'F') ch = (char)(ch - 'A' + 'a');
                if (l->i != p.size) bad = "length: " + name + " is signed as " + std::to_string((long long)l->i) + " bytes, the index says " + std::to_string((long long)p.size);
                else if (want.empty()) bad = "hash: " + name + " has no signed sha256";
                else if (want != p.sha) bad = "hash: " + name + "'s signed sha256 is not the index's";
            }
            out = bad.empty() ? "ok " + p.v : "refused " + p.v + " " + bad;
        }
        if (out.rfind("refused ", 0) == 0) worst = 1;
        else if (out.rfind("cannot_ask ", 0) == 0 && worst == 0) worst = 2;
        say(out);
    }
    fflush(stdout);
    return worst;
}

// ---- 128.6: the record the package's checks leave for the card (/var/lib/deepnile/pkgcheck/last; a test names another
// with --sys-check-file). Read with the folder, every 5 s: at most 512 bytes, five lines `key value`; anything else, or a
// version not newer than this release, is no record. Never fails anything
static string g_sys_check_raw = "\x01";  // the bytes last read (none read yet): a change is told once
static bool g_sys_check_bad_said = false;
static J sys_check_parse(const string& t, bool& bad) {
    bad = false;
    std::map<string, string> kv;
    for (size_t i = 0; i < t.size();) {
        size_t j = t.find('\n', i); if (j == string::npos) j = t.size();
        string l = t.substr(i, j - i);
        i = j + 1;
        if (!l.empty() && l.back() == '\r') l.pop_back();
        if (l.empty()) continue;
        size_t sp = l.find(' ');
        if (sp == string::npos || sp == 0 || kv.count(l.substr(0, sp))) { bad = true; return J(); }
        kv[l.substr(0, sp)] = l.substr(sp + 1);
    }
    auto word = [](const string& w) { if (w.empty() || w.size() > 32) return false; for (char ch : w) if (!((ch >= 'a' && ch <= 'z') || ch == '_')) return false; return true; };
    auto digits = [](const string& w) { return !w.empty() && w.size() <= 12 && w.find_first_not_of("0123456789") == string::npos; };
    if (kv.size() != 5 || !rep_version_ok(kv["version"]) || (kv["verdict"] != "refused" && kv["verdict"] != "cannot_ask") || !word(kv["why"]) ||
        (kv["where"] != "index" && kv["where"] != "install") || !digits(kv["at"])) { bad = true; return J(); }
    J r = J::obj();
    r.set("version", kv["version"]); r.set("verdict", kv["verdict"]); r.set("why", kv["why"]); r.set("where", kv["where"]);
    r.set("at", J((long long)std::stoll(kv["at"])));
    return r;
}
// the problem report (problems-spec 2: update.pkg_refused), once for each refused record's `at`, kept in the data
// folder's pkgcheck-reported; tried at every tick until the reports may be queued (the switch, the first run's end)
static string g_sys_check_reported;      // the `at` known reported (memory; the file across starts)
static void sys_check_report(const J& r) {
    if (!r.is_obj() || r.str("verdict") != "refused" || !g_rep_on) return;
    string at = std::to_string((long long)r.num("at"));
    if (at == g_sys_check_reported) return;
    Path f = dnos::join(P.data, DN_T("pkgcheck-reported"));
    string was;
    read_file(f, was, 64);
    while (!was.empty() && (was.back() == '\n' || was.back() == '\r')) was.pop_back();
    if (was != at) {
        static const std::set<string> WHYS = {"no_target", "length", "hash", "halted", "log_missing", "bad_version", "not_found"};
        string why = r.str("why");
        report_fault("update.pkg_refused", r.str("where"), WHYS.count(why) ? why : "other");
        if (!write_atomic(f, at + "\n")) LOG.line("SYSTEM", "pkgcheck-reported could not be written: the report may be made again at the next start");
    }
    g_sys_check_reported = at;
}
static void sys_check_read() {
    if (g_sys_check_file.empty()) return;
    string t;
    if (dnos::exists(g_sys_check_file) && !read_file(g_sys_check_file, t, 513)) t = "\x02";   // there, and not readable: as a bad file
    if (t == g_sys_check_raw) { J cur; { std::lock_guard<std::mutex> g(g_sys_mu); cur = g_sys_check; } sys_check_report(cur); return; }
    g_sys_check_raw = t;
    bool bad = false;
    J r = t.empty() ? J() : t.size() > 512 ? (bad = true, J()) : sys_check_parse(t, bad);
    if (bad && !g_sys_check_bad_said) { g_sys_check_bad_said = true; LOG.line("SYSTEM", "the package's check left a record this engine cannot read: no record shown (128.6)"); }
    if (r.is_obj() && !(tuf::vkey(rep_release()) < tuf::vkey(r.str("version")))) r = J();   // installed since by other means
    {
        std::lock_guard<std::mutex> g(g_sys_mu);
        if (dn::dump(r) == dn::dump(g_sys_check)) return;
        g_sys_check = r;
    }
    if (r.is_obj()) LOG.line("SYSTEM", "the system's package check: " + r.str("verdict") + " " + r.str("version") + " (" + r.str("why") + ") at the " + r.str("where") + " (128.6)");
    else LOG.line("SYSTEM", "the system's package check: no record");
    sys_check_report(r);
    g_sys_kick = true; g_up_cv.notify_all();
}
