// Problem reports (docs/problems-spec.md, part A; round P17): a fault becomes one line of reports.jsonl, sent by
// itself once an hour to the project's address, while the owner's switch is on and after the first run's agreement.
// Included by dn_engine.cpp after its helpers (LOG, g_settings, read_file, write_atomic, unix_now, scaled, VERSION).
// Every field of a report is a version, a number, a day, a hash or a word of a closed list (PR-I3): nothing else can
// get in, since report_fault() takes only words it checks against those lists.

// section 3: two fixed addresses (PR-I8); the second only when the first gives no answer at all (a provider with no
// route to the first's addresses, found 25 Nov from the founder's own line)
static string g_report_url = "https://deepnile.net/r/v1";
static string g_report_url2 = "https://deepnile.com/r/v1";
static int g_rep_first = 0;   // program-spec 42.1's rule 2 (P34): 1 when the second address answered last (memory only)
static std::atomic<bool> g_rep_on{false};          // the switch, the agreement and the first run finished (PR-I1, PR-I2)
static std::mutex g_rep_mu;                         // the queue's files; never held while g_mu is taken
static std::condition_variable g_rep_cv;
static std::mutex g_rep_req_mu;          // guards g_rep_req only; taken after g_rep_mu, never before it
static dnos::Http* g_rep_req = nullptr;  // the request under way, cancelled when the switch goes off (os.h's client, 51)
static std::atomic<bool> g_rep_kick{false};

// each kind with its exact parts and its code's form (problems-spec 2): a word, or "#" for a decimal 0..4294967295
struct RepKind { const char* kind; std::set<string> parts; const char* code; };
static const std::set<string> REP_CHILDREN = {"member", "head", "link", "runner", "other"};
static const std::vector<RepKind> REP_TABLE = {
    {"engine.unclean", {"engine"}, "start"},
    {"child.crash_loop", REP_CHILDREN, "#"},
    {"child.hung", REP_CHILDREN, "check"},
    {"engine.degraded", {"children"}, "file"},
    {"engine.degraded", {"history"}, "key_lost"},
    {"history.damaged", {"history"}, "set_aside"},
    {"frame.webview", {"frame"}, "#"},
    {"frame.unclean", {"frame"}, "start"},
    {"update.rolled_back", {"program"}, "selftest"},
    {"update.rolled_back", {"program"}, "crashes"},
    {"page.unknown_why", {"pair"}, "home"},   // round P91 (E.20 (e)): a pairing screen's unknown why, by its side alone
    {"page.unknown_why", {"pair"}, "new"},
    {"update.pkg_refused", {"index", "install"}, "no_target"},   // program-spec 128.6 (P129): a system package the release keys did not vouch for
    {"update.pkg_refused", {"index", "install"}, "length"},
    {"update.pkg_refused", {"index", "install"}, "hash"},
    {"update.pkg_refused", {"index", "install"}, "halted"},
    {"update.pkg_refused", {"index", "install"}, "log_missing"},
    {"update.pkg_refused", {"index", "install"}, "bad_version"},
    {"update.pkg_refused", {"index", "install"}, "not_found"},
    {"update.pkg_refused", {"index", "install"}, "other"},
};

static string rep_part_of_child(const string& name) {   // section 2: a child's own name only if it is one of ours
    static const std::set<string> ours = {"member", "head", "link", "runner"};
    return ours.count(name) ? name : "other";
}
static bool rep_number(const string& c) {
    if (c.empty() || c.size() > 10 || (c.size() > 1 && c[0] == '0')) return false;   // a decimal 0..4294967295
    for (char ch : c) if (ch < '0' || ch > '9') return false;
    return std::stoull(c) <= 4294967295ull;
}
static string rep_today() { return dnos::local_date(); }   // os.h (51, step 5)
static string rep_os() { return dnos::os_report(); }   // os.h (M5a): "windows a.b.c" as it was; "linux a.b.c" on Linux
static string rep_arch() { return dnos::arch(); }
// x.y.z, each part 0 or 1 to 4 digits with no leading zero: the server's form (problems-spec 3); anything else is
// sent as 0.0.0, never as it is (PR-I3)
static bool rep_version_ok(const string& v) {
    size_t parts = 0, start = 0;
    for (size_t i = 0; i <= v.size(); i++) {
        if (i < v.size() && v[i] != '.') { if (v[i] < '0' || v[i] > '9') return false; continue; }
        size_t n = i - start;
        if (n == 0 || n > 4 || (n > 1 && v[start] == '0')) return false;
        parts++; start = i + 1;
    }
    return parts == 3;
}
static string rep_release() {   // the release this program was installed as: release.txt beside the engine (build.ps1)
    dnos::Path self = dnos::self_path();
    if (self.empty()) return "0.0.0";
    Path dir = dnos::release_files(dnos::parent(self));   // 74: a Mac bundle's Resources, else beside the engine
    string t;
    if (!read_file(dnos::join(dir, DN_T("release.txt")), t, 64)) return "0.0.0";
    if (t.size() >= 3 && (unsigned char)t[0] == 0xEF && (unsigned char)t[1] == 0xBB && (unsigned char)t[2] == 0xBF) t = t.substr(3);   // a BOM
    auto space = [](char ch) { return ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n'; };
    while (!t.empty() && space(t.back())) t.pop_back();
    size_t s = 0; while (s < t.size() && space(t[s])) s++;
    t = t.substr(s);
    return rep_version_ok(t) ? t : "0.0.0";
}
static string rep_lang() { const J* s = g_settings.get("prefs"); string l = s ? s->str("language", "en") : "en"; return l == "ar" ? "ar" : "en"; }
static string rep_sig(const string& kind, const string& part, const string& code) {
    string m = kind + "|" + part + "|" + code + "|" + VERSION;
    unsigned char h[32]; crypto_blake2b(h, 32, (const uint8_t*)m.data(), m.size());
    return hex(h, 8);
}
// called wherever g_settings changes (with g_mu held, or before the threads start)
static void reports_sync() {
    const J* p = g_settings.get("prefs");
    const J* ag = g_settings.get("legal");
    // the first run's last step shows the switch (problems-spec 4): nothing is queued or sent before it is finished
    bool on = (p ? p->flag("reports", true) : true) && ag && ag->is_obj() && g_first.flag("done");
    g_rep_on = on;
}
static Path rep_path() { return dnos::join(P.data, DN_T("reports.jsonl")); }
static Path rep_sent_path() { return dnos::join(P.data, DN_T("reports-sent.jsonl")); }
// the queue: one {"at":unix seconds,"r":{report}} a line; a cut or damaged line drops the file aside (section 7)
static std::vector<J> rep_read(const Path& path) {
    std::vector<J> out; string t;
    if (!read_file(path, t, 1u << 20)) return out;
    size_t s = 0; bool bad = false;
    for (size_t i = 0; i <= t.size(); i++) {
        if (i < t.size() && t[i] != '\n') continue;
        string ln = t.substr(s, i - s); s = i + 1;
        if (ln.empty()) continue;
        J j;
        if (dn::parse(ln, j) && j.is_obj() && j.get("r") && j.get("r")->is_obj()) out.push_back(j);
        else if (i < t.size()) bad = true;   // a whole line that does not read; a cut last line is only dropped
    }
    if (bad) {
        dnos::rename_over(path, path + DN_T(".bad"));
        LOG.line("REPORTS", "the queue's file did not read: set aside, a new one started");
        out.clear();
    }
    return out;
}
static bool rep_write(const Path& path, const std::vector<J>& lines) {
    string t; for (auto& j : lines) t += dn::dump(j) + "\n";
    return write_atomic(path, t);
}
// a fault (section 2); never stops the work: any failure is only logged (PR-I5)
static void report_fault(const string& kind, const string& part, const string& code) {
    if (!g_rep_on) return;                                                    // PR-I1, PR-I2
    bool known = false;
    for (auto& k : REP_TABLE)
        if (kind == k.kind && k.parts.count(part) && (string(k.code) == "#" ? rep_number(code) : code == k.code)) known = true;
    if (!known) { LOG.line("REPORTS", "a fault outside the table was not queued"); return; }
    std::lock_guard<std::mutex> g(g_rep_mu);
    std::vector<J> q = rep_read(rep_path());
    double now = unix_now();
    string day = rep_today(), sig = rep_sig(kind, part, code);
    q.erase(std::remove_if(q.begin(), q.end(), [&](const J& j) { return now - j.num("at") > 7 * 86400.0; }), q.end());
    for (auto& j : q) {
        J r = *j.get("r");
        if (r.str("sig") == sig && r.str("day") == day) {
            r.set("n", std::min(1000.0, r.num("n") + 1)); j.set("r", r);
            if (!rep_write(rep_path(), q)) LOG.line("REPORTS", "the queue could not be written");
            return;
        }
    }
    // PR-I4: one report per signature a day, so a signature already sent today is not queued again (reports a day are
    // devices a day on the server), and twenty signatures a day at most, sent or waiting
    std::set<string> todays, sent_today;
    for (auto& j : rep_read(rep_sent_path())) if (j.get("r")->str("day") == day) sent_today.insert(j.get("r")->str("sig"));
    if (sent_today.count(sig)) return;
    todays = sent_today;
    for (auto& j : q) if (j.get("r")->str("day") == day) todays.insert(j.get("r")->str("sig"));
    if (todays.size() >= 20) { LOG.line("REPORTS", "20 faults already today: this one only counted here"); return; }
    J r = J::obj();
    r.set("sig", sig); r.set("kind", kind); r.set("part", part); r.set("code", code); r.set("n", 1.0); r.set("day", day);
    r.set("program", rep_release()); r.set("engine", VERSION); r.set("os", rep_os()); r.set("arch", rep_arch()); r.set("lang", rep_lang());
    J line = J::obj(); line.set("at", now); line.set("r", r);
    q.push_back(line);
    while (q.size() > 100) q.erase(q.begin());
    if (!rep_write(rep_path(), q)) LOG.line("REPORTS", "the queue could not be written");
    else LOG.line("REPORTS", "queued: " + kind + " " + part + " " + code);
}
static void reports_clear() {   // the switch turned off: the queue goes at once (PR-I1) and a send under way stops
    std::lock_guard<std::mutex> g(g_rep_mu);
    dnos::remove(rep_path());
    bool h = false;
    { std::lock_guard<std::mutex> q(g_rep_req_mu); if (g_rep_req) { g_rep_req->cancel(); h = true; } }
    LOG.line("REPORTS", string("the switch is off: the queue emptied") + (h ? ", a send under way stopped" : ""));
}
// one POST; the HTTP status, 0 when no answer came (no network, TLS refused, a timeout, cancelled); a 429's
// Retry-After in seconds into retry_s (section 3)
static int rep_post(const string& url, const string& body, double& retry_s) {
    retry_s = 0;
    if (url.empty()) return 0;
    int lim = (int)std::max<uint64_t>(1000, std::min<uint64_t>(15000, scaled(15)));
    dnos::Limits l; l.resolve_ms = l.connect_ms = (std::min)(lim, 5000); l.io_ms = lim;   // 42.1's rule 1 (P34)
    dnos::Http h;
    { std::lock_guard<std::mutex> q(g_rep_req_mu); g_rep_req = &h; }
    // a captive portal's redirect is no answer (section 7): the client follows none
    int status = h.send("POST", url, "Content-Type: application/json\r\n", body, l, false) ? h.status() : 0;
    if (status == 429) {   // seconds only; a date form is ignored (our own backoff stands). Read as text (PR5)
        string ra = h.header("Retry-After");
        double v = 0; bool num = !ra.empty();
        for (char ch : ra) { if (ch < '0' || ch > '9') { num = false; break; } v = v * 10 + (ch - '0'); }
        if (num && v <= 7 * 86400) retry_s = v;
    }
    { std::lock_guard<std::mutex> q(g_rep_req_mu); g_rep_req = nullptr; }
    return status;
}
// the sender's thread: a minute after READY, then once an hour (+ up to 10 minutes), backing off 2, 4, 8 ... 24 hours
static void report_sender() {
    std::mt19937 rnd((unsigned)mono_ms());
    uint64_t next = mono_ms() + scaled(60);
    double back_h = 0;
    for (;;) {
        {
            std::unique_lock<std::mutex> g(g_rep_mu);
            while (!g_stop && !g_rep_kick && mono_ms() < next) g_rep_cv.wait_for(g, std::chrono::milliseconds(std::max<uint64_t>(1, std::min<uint64_t>(1000, next - mono_ms()))));
            g_rep_kick = false;
        }
        if (g_stop) return;
        std::vector<J> batch;
        if (g_rep_on) {
            std::lock_guard<std::mutex> g(g_rep_mu);
            std::vector<J> q = rep_read(rep_path());
            double now = unix_now();
            size_t before = q.size();
            q.erase(std::remove_if(q.begin(), q.end(), [&](const J& j) { return now - j.num("at") > 7 * 86400.0; }), q.end());
            if (q.size() != before) { rep_write(rep_path(), q); LOG.line("REPORTS", std::to_string(before - q.size()) + " older than seven days dropped"); }
            for (size_t i = 0; i < q.size() && batch.size() < 20; i++) batch.push_back(*q[i].get("r"));
        }
        uint64_t hour = scaled(3600) + (uint64_t)(rnd() % (uint32_t)std::max<uint64_t>(1, scaled(600)));
        if (batch.empty() || g_report_url.empty()) { next = mono_ms() + hour; continue; }   // a test without an address keeps them
        J body = J::obj(), arr = J::arr(); body.set("v", 1.0);
        for (auto& r : batch) arr.push(r);
        body.set("reports", arr);
        double retry_s = 0;
        string text = dn::dump(body);
        // the address that answered last first (P34); only no answer at all moves a try to the other, at once
        const string* urls[2] = {&g_report_url, &g_report_url2};
        int at = g_report_url2.empty() ? 0 : g_rep_first;
        int st = rep_post(*urls[at], text, retry_s);
        if (st == 0 && g_rep_on && !g_report_url2.empty()) {
            LOG.line("REPORTS", string("no answer from the ") + (at ? "second" : "first") + " address; the " + (at ? "first" : "second") + " tried");
            int st2 = rep_post(*urls[1 - at], text, retry_s);
            if (st2 != 0) { g_rep_first = 1 - at; LOG.line("REPORTS", string("the ") + (at ? "first" : "second") + " address answered: asked first from now on"); }
            st = st2;
        }
        if (!g_rep_on) { next = mono_ms() + hour; continue; }   // turned off while it was sent: nothing kept (PR-I1)
        std::lock_guard<std::mutex> g(g_rep_mu);
        if (st == 204 || st == 400) {
            std::vector<J> q = rep_read(rep_path()), sent = rep_read(rep_sent_path()), keep;
            for (auto& j : q) {   // what was sent goes, even if counted again while it was on its way (PR-I4: once a day)
                J r = *j.get("r"); bool gone = false;
                for (auto& b : batch) if (b.str("sig") == r.str("sig") && b.str("day") == r.str("day")) gone = true;
                if (!gone) keep.push_back(j);
            }
            rep_write(rep_path(), keep);
            if (st == 204) {
                for (auto& b : batch) { J s = J::obj(); s.set("at", unix_now()); s.set("r", b); sent.push_back(s); }
                while (sent.size() > 20) sent.erase(sent.begin());
                rep_write(rep_sent_path(), sent);
                LOG.line("REPORTS", "sent " + std::to_string(batch.size()));
            } else LOG.line("REPORTS", "refused by the server (400): " + std::to_string(batch.size()) + " dropped");
            back_h = 0;
            next = mono_ms() + hour;
        } else {
            back_h = back_h ? std::min(24.0, back_h * 2) : 2;
            if (retry_s > back_h * 3600) back_h = std::min(24.0, retry_s / 3600);   // a 429's Retry-After, never shorter than ours
            next = mono_ms() + scaled(back_h * 3600);
            LOG.line("REPORTS", (st ? "the server answered " + std::to_string(st) : string("no answer")) + "; tried again in " + std::to_string((int)back_h) + " h");
        }
    }
}
static J reports_get() {
    std::lock_guard<std::mutex> g(g_rep_mu);
    J r = J::obj(), q = J::arr(), s = J::arr();
    for (auto& j : rep_read(rep_path())) q.push(*j.get("r"));
    for (auto& j : rep_read(rep_sent_path())) { J o = *j.get("r"); s.push(o); }
    r.set("on", (bool)g_rep_on); r.set("queued", q); r.set("sent", s);
    return r;
}
