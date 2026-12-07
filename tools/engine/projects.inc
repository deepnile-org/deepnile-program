// Projects (docs/program-spec.md 65, round P49): a named group of conversations with its instructions, given to the
// model as head-serve's open `system` (block-layer-spec 7z, HS-I19). One file, {history}/projects.dnh, in the history's
// own sealed form (13, 34; H-I1: no index on disk); a conversation's project is a meta record of its own. Included by
// dn_engine.cpp after the conversations' writers and before conv_op; every function is called with g_mu held.

static const unsigned char PJ_ID[16] = {'D', 'N', '-', 'p', 'r', 'o', 'j', 'e', 'c', 't', 's', '-', 'v', '1', '-', '-'};
static Path pj_path() { return dnos::join(hist_dir(), DN_T("projects.dnh")); }
static Got pj_read(std::vector<J>& recs) {   // every record, oldest first; no file: none
    unsigned char hk[32];
    if (!history_key(hk)) return Got::NO_KEY;
    unsigned char id[16]; memcpy(id, PJ_ID, 16);
    uint64_t whole = 0;
    dnh::Open o = dnh::read_conv(pj_path(), hk, id, recs, whole);
    dnos::wipe(hk, 32);
    if (o == dnh::Open::MISSING) { recs.clear(); return Got::OK; }
    if (o == dnh::Open::DAMAGED) {   // set aside as a damaged conversation is (13): never read again, never deleted
        Path bad = dnos::join(hist_dir(), DN_T("projects.dnh.bad"));
        if (!dnos::exists(bad)) dnos::rename_over(pj_path(), bad);
        LOG.line("HISTORY", "the projects' file could not be read: set aside");
        recs.clear();
        return Got::SET_ASIDE;
    }
    std::sort(recs.begin(), recs.end(), rec_before);
    return Got::OK;
}
static std::map<string, J> pj_map(const std::vector<J>& recs) {   // the projects as the newest records say
    std::map<string, J> m;
    for (auto& r : recs) {
        string k = r.str("t"), id = r.str("id");
        if (k == "project") m[id] = r;
        else if (k == "project_gone") m.erase(id);
    }
    return m;
}
static int pj_write(J rec) {   // 0 written; 1 no key; 3 not written
    std::vector<J> recs;
    Got g = pj_read(recs);
    if (g == Got::NO_KEY) return 1;
    double newest = 0;
    for (auto& x : recs) newest = std::max(newest, x.num("time"));
    rec.set("time", std::max((double)now_ms(), newest + 1));   // H-I5's order, as conv_write
    unsigned char hk[32];
    if (!history_key(hk)) return 1;
    unsigned char id[16]; memcpy(id, PJ_ID, 16);
    dnos::make_dir(hist_dir());
    bool ok = dnh::append(pj_path(), hk, id, rec, !dnos::exists(pj_path()));
    dnos::wipe(hk, 32);
    return ok ? 0 : 3;
}
static size_t pj_chars(const string& s) { size_t n = 0; for (unsigned char ch : s) if ((ch & 0xC0) != 0x80) n++; return n; }
static string pj_trim(const string& s) {
    size_t a = s.find_first_not_of(" \t\r\n"), b = s.find_last_not_of(" \t\r\n");
    return a == string::npos ? string() : s.substr(a, b - a + 1);
}
// the instructions a conversation's project gives its head now, or "" (PJ-E3, PJ-I1)
static string pj_system_of(const string& project) {
    if (project.empty()) return "";
    std::vector<J> recs;
    if (pj_read(recs) != Got::OK) return "";
    auto m = pj_map(recs);
    auto it = m.find(project);
    return it == m.end() ? "" : it->second.str("instructions");
}
static void ask_conv_changed(const string& conv);   // ask.inc: a head of that conversation that waits is closed
static void ask_project_changed(const string& project);

static void project_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a) {
    if (leave_pending()) { J d = J::obj(); d.set("why", "moving"); c->error(id, "not_ready", "err.not_ready", d); return; }   // 96.5 (IJ-I2): before any file is opened
    if (!has_identity()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return; }   // 94.4: home or joined
    if (!ensure_history_key()) { c->error(id, "not_available", "err.history_key"); return; }
    std::vector<J> recs;
    Got g = pj_read(recs);
    if (g == Got::NO_KEY) { c->error(id, "not_available", "err.history_key"); return; }
    auto m = pj_map(recs);
    auto bad = [&](const char* why) { J d = J::obj(); d.set("why", why); c->error(id, "bad_request", "err.bad_request", d); };
    auto wrote = [&](int e) { if (e == 1) c->error(id, "not_available", "err.history_key"); else c->error(id, "internal", "err.history_write"); };
    if (op == "project.list") {
        std::map<string, int> n;
        J l = conv_list(false);
        for (auto& cv : l.get("convs")->a) if (!cv.str("project").empty()) n[cv.str("project")]++;
        J arr = J::arr();
        for (auto& kv : m) {
            J o = J::obj();
            o.set("id", kv.first); o.set("name", kv.second.str("name")); o.set("instructions", kv.second.str("instructions"));
            o.set("time", kv.second.num("time")); o.set("convs", (double)n[kv.first]);
            arr.push(o);
        }
        std::sort(arr.a.begin(), arr.a.end(), [](const J& x, const J& y) { return x.str("name") < y.str("name"); });
        J r = J::obj(); r.set("projects", arr);
        c->reply(id, r);
        return;
    }
    if (op == "project.new" || op == "project.set") {
        J rec = J::obj();
        string pid;
        if (op == "project.set") {
            pid = a.str("id");
            auto it = m.find(pid);
            if (pid.empty() || it == m.end()) { bad("project"); return; }
            rec = it->second;
        } else {
            pid = dnh::rec_id();
            rec.set("name", ""); rec.set("instructions", "");
        }
        if (a.get("name") || op == "project.new") {
            string nm = pj_trim(a.str("name"));
            if (nm.empty() || pj_chars(nm) > 80) { bad("name"); return; }
            rec.set("name", nm);
        }
        bool instr = false;
        if (const J* x = a.get("instructions")) {
            if (!x->is_str() || x->s.size() > 8192) { bad("instructions"); return; }
            instr = x->s != rec.str("instructions");
            rec.set("instructions", x->s);
        }
        rec.set("t", "project"); rec.set("id", pid);
        int e = pj_write(rec);
        if (e) { wrote(e); return; }
        LOG.line("PROJECT", string(op == "project.new" ? "a project made" : "a project changed") + " (" +
                 std::to_string((long long)rec.str("instructions").size()) + " bytes of instructions)");   // counts only (PJ-I2)
        if (instr && op == "project.set") ask_project_changed(pid);   // PJ-E3: its waiting heads closed
        J r = J::obj(); if (op == "project.new") r.set("id", pid);
        c->reply(id, r);
        return;
    }
    if (op == "project.delete") {
        string pid = a.str("id");
        if (pid.empty() || !m.count(pid)) { bad("project"); return; }
        J rec = J::obj(); rec.set("t", "project_gone"); rec.set("id", pid);
        int e = pj_write(rec);
        if (e) { wrote(e); return; }
        LOG.line("PROJECT", "a project removed; its conversations kept (PJ-I3)");
        ask_project_changed(pid);
        c->reply(id, J::obj());
        return;
    }
    c->error(id, "bad_request", "err.bad_request");
}
