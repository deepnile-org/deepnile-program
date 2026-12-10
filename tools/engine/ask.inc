// Asking (docs/program-spec.md 9, and 52's part 3): the engine's client of mt-block head-serve (6.3; block-layer-spec
// 7z; release-profile-spec 3.5) on one computer. One head a computer (AS-I2); its input written on a thread of its own
// and its output read on the feed's (AS-I4); no word of a turn or an answer in a log line (AS-I3): only kinds and counts.
// Included by dn_engine.cpp after the conversations (13); every function is called with g_mu held.

struct AskAnswer {
    string id, turn, model, text, reason, code, why;   // why: a failure's reason within its code (section 56's `load`)
    double words = 0, ms = 0, seen = 0;      // seen: the words its `words` events counted (an answer that fails says them)
    J positions;
    bool closed = false, dirty = false;      // dirty: changed after its record was written (a retract reaching back)
    bool continued = false;                  // section 64 (CT-E2): opened again by `continue`: its end writes a replacing record
    bool reopened = false;                   // section 134 (CR-E1): continued in a head opened again for it
    string base_text;                        // and its text as the history held it (CR-I2: no new word, no record)
    double base = 0;                         // and its words then
    string written;                          // section 59 (AF-E1): its text as the last part left it on the disk
    J rec;                                   // section 73 (RC-E2): the head's record of its steps (v2.173's `rec`), kept sealed with it
    J summary;                               // section 175.2 (P153b): the head's summary before this answer, {text, upto?}, kept sealed with it
    uint64_t part_at = 0;                    // and when
};
struct AskHead {
    Child* c = nullptr;
    int n = 0;
    string conv, model, reach, last, tail;   // last: the answer the next turn follows
    string st = "LOADING";                   // MEMBERS (section 56: no head yet), LOADING, READY, STREAMING, WAITING, CLOSING
    J resume;                                // section 56: the open's resume, made at the send, while its members load
    uint64_t load_by = 0;                    // section 56: the members' wait ends here (LA-I5)
    bool loading = false;                    // section 60: in that stage for its members (LOADING), not only for another head's end
    string project, system;                  // section 65: its conversation's project and the instructions its open gave (PJ-I1)
    J card;                                  // section 67 (CK-E4): head-serve's `card` (ngl, card_mb, ram_mb), null before it
    bool stale = false;                      // CK-E3: started before the card switch's change: closed when it waits
    bool idle_close = false;                 // section 162.1 (P149): its close is the engine's own after 600 s without a turn: the op says so
    int turns = 0;                           // the turns this head took (7z's turn j)
    std::map<int, string> by_turn;           // j -> the answer
    std::map<string, AskAnswer> ans;
    std::vector<std::pair<string, size_t>> told;   // (answer, characters) in the order told (AS-E4)
    string open, pending;                    // the answer streaming; the turn's line sent at `ready`
    std::weak_ptr<Client> who;               // the client that sent the turn, and its request's id
    double sub = 0;
    bool streaming_said = false;
    uint64_t started = 0, idle_since = 0, turn_at = 0;
    double used = 0, limit = 0;
    std::deque<std::pair<uint64_t, double>> pace;   // (ms, words) of the last 2 s
    Path status;
};
static std::vector<std::unique_ptr<AskHead>> g_heads;
struct HeadNeed { double card_mb = 0, ram_mb = 0; };
static std::map<string, HeadNeed> g_head_need;   // section 67 (CK-E5): a model's head's last `card`, while the engine runs
static bool g_more_bad_said = false;               // section 84.2: a bad more_mb said once
// section 84.1: the open's tag key, BLAKE2b-256 keyed by the history key over "DNILE-EXTAG1", 64 lower-case hex; "" with no
// history key (the open's tagkey then null). Never logged, never written to a file (TK-I1)
static string open_tagkey() {
    static bool none_said = false;
    unsigned char hk[32], tk[32];
    if (!history_key(hk)) { if (!none_said) LOG.line("ASK", "no history key: the open's tagkey is null (section 84.1)"); none_said = true; return ""; }
    crypto_blake2b_keyed(tk, 32, hk, 32, (const uint8_t*)"DNILE-EXTAG1", 12);
    string s = hex(tk, 32);
    dnos::wipe(hk, 32); dnos::wipe(tk, 32);
    return s;
}
static bool g_card_bad_said = false;
static int g_head_n = 0;
struct AskQuote { string conv, hash; uint64_t at = 0; };
static std::map<string, AskQuote> g_quotes;
static string g_ask_model;                   // section 56 (LA-E1): the last model asked here, and until when its members stay
static uint64_t g_ask_until = 0;

static string ask_members_model() {          // the model whose members run for asking: the head's, else the last asked for 600 s
    for (auto& h : g_heads) if (h->st != "CLOSING") return h->model;
    if (!g_ask_model.empty() && mono_ms() < g_ask_until) return g_ask_model;
    return "";
}
static void ask_used(const string& model) {   // a turn sent, or an answer ended: its members stay 600 s more (one model at a time)
    g_ask_model = model; g_ask_until = mono_ms() + scaled(600);
}

static AskHead* head_of(const Child& c) { for (auto& h : g_heads) if (h->c == &c) return h.get(); return nullptr; }
static size_t u8_chars(const string& s) { size_t n = 0; for (unsigned char ch : s) if ((ch & 0xC0) != 0x80) n++; return n; }
static size_t u8_drop(string& s, size_t chars) {   // the last characters taken off the end; how many were
    size_t done = 0;
    while (done < chars && !s.empty()) {
        size_t i = s.size() - 1;
        while (i > 0 && ((unsigned char)s[i] & 0xC0) == 0x80) i--;
        s.resize(i); done++;
    }
    return done;
}
static string ev_kind(const string& ev) {   // an event's kind as the log may say it: letters and '_' only, short
    string k;
    for (char ch : ev.substr(0, 24)) k += (isalpha((unsigned char)ch) || ch == '_') ? ch : '?';
    return k.empty() ? "?" : k;
}

// ---- 9.3's events, each with its conversation and its answer: to the client that sent, and to every ask.watch
static void ask_emit(AskHead& h, const char* ev, const string& answer, J d) {
    d.set("conv", h.conv); d.set("answer", answer);
    if (auto w = h.who.lock()) w->event(h.sub, ev, d);
    for (auto& c : g_clients) {
        std::vector<double> subs;
        { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "ask:" || s.second == "ask:" + h.conv) subs.push_back(s.first); }
        for (double s : subs) c->event(s, ev, d);
    }
}
static void ask_state(AskHead& h, const string& answer, const char* st) { J d = J::obj(); d.set("state", st); ask_emit(h, "ask.state", answer, d); }
static J ask_positions(double used, double limit) {
    J p = J::obj(); p.set("used", used); p.set("limit", limit > 0 ? J(limit) : J());
    return p;
}

// ---- an answer's record (P-I17, AS-E4): its words with every retraction applied; an earlier answer a retract reached
// into gets a record of its own that replaces it
static J answer_rec(const AskAnswer& a) {
    J r = J::obj();
    r.set("t", "answer"); r.set("parent", a.turn); r.set("text", a.text); r.set("reason", a.reason);
    if (!a.code.empty()) r.set("code", a.code);
    if (!a.why.empty()) r.set("why", a.why);
    r.set("words", a.words); r.set("ms", a.ms); r.set("positions", a.positions); r.set("model", a.model);
    if (a.rec.is_obj()) r.set("rec", a.rec);   // section 73 (RC-E2)
    if (a.summary.is_obj()) r.set("summary", a.summary);   // section 175.2 (P153b)
    return r;
}
// section 73 (RC-E1, RC-I3): the profile's head-serve takes `record` from mt-block v2.173 on
static bool head_at_least(int want_minor) {   // the profile's head-serve is mt-block v2.<want_minor> or later
    const J* hr = g_profile.is_obj() ? profile_role("head-serve") : nullptr;
    if (!hr) return false;
    string v = hr->str("version"); size_t i = v.find(" v");
    if (i == string::npos) return false;
    int major = 0, minor = 0;
    if (sscanf(v.c_str() + i + 2, "%d.%d", &major, &minor) != 2) return false;
    return major > 2 || (major == 2 && minor >= want_minor);
}
static bool head_records() { return head_at_least(173); }        // section 73: v2.173's records
static bool head_cuts_choose() { return head_at_least(179); }   // section 79 (CC): v2.179's "cuts":"choose" (an older head refuses it)
static void ask_replacements(AskHead& h) {
    for (auto& kv : h.ans) {
        AskAnswer& a = kv.second;
        if (!a.closed || !a.dirty) continue;
        J r = answer_rec(a); r.set("replaces", a.id);
        int e = conv_write(h.conv, r, false);
        if (e) LOG.line("ASK", "an earlier answer's new record could not be written (" + std::to_string(e) + ")");
        else LOG.line("ASK", "an earlier answer changed by a retraction: its new record written (" + std::to_string((long long)u8_chars(a.text)) + " characters)");
        a.dirty = false;
    }
}
static void ask_close(AskHead& h, const string& aid, const string& reason, const string& code, double words, double ms, const J& positions, const J* more = nullptr) {
    auto it = h.ans.find(aid);
    if (it == h.ans.end() || it->second.closed) return;
    AskAnswer& a = it->second;
    if (a.reopened && a.text == a.base_text && reason != "done" && reason != "cut") {   // section 134 (CR-E3, CR-I2): no word came: stopped as it was, no record
        a.closed = true; a.reason = "stopped"; a.code.clear(); a.words = a.base;
        J d = J::obj(); d.set("reason", "stopped"); if (!code.empty()) d.set("code", code);
        d.set("words", a.base); d.set("ms", 0.0); d.set("positions", a.positions.is_obj() ? a.positions : positions);
        if (more) for (auto& kv : more->o) d.set(kv.first, kv.second);
        ask_emit(h, "ask.end", aid, d);
        ask_state(h, aid, "STOPPED");
        LOG.line("ASK", string("a continuation told no word (") + (code.empty() ? reason : ev_kind(code)) + "): its answer stays stopped, nothing written (section 134)");
        if (h.open == aid) h.open.clear();
        return;
    }
    a.closed = true; a.reason = reason; a.code = code; a.words = words; a.ms = ms; a.positions = positions;
    if (more && more->get("why") && more->get("why")->is_str()) a.why = more->str("why");
    ask_used(h.model);   // section 56: its members stay 600 s after the last answer
    J r = answer_rec(a);
    int e;
    if (a.continued) { r.set("replaces", aid); e = conv_write(h.conv, r, false); }   // section 64 (CT-E2, CT-I1): one answer id, its text replaced whole
    else { r.set("id", aid); e = conv_write(h.conv, r, true); }
    if (e) LOG.line("ASK", "an answer's record could not be written (" + std::to_string(e) + ")");
    ask_replacements(h);
    J d = J::obj(); d.set("reason", reason); if (!code.empty()) d.set("code", code);
    d.set("words", words); d.set("ms", ms); d.set("positions", positions);
    if (more) for (auto& kv : more->o) d.set(kv.first, kv.second);
    ask_emit(h, "ask.end", aid, d);
    ask_state(h, aid, reason == "done" ? "DONE" : reason == "stopped" ? "STOPPED" : reason == "cut" ? "CUT" : "FAILED");
    LOG.line("ASK", h.c ? h.c->name + ": an answer ended, " + reason + (code.empty() ? "" : " (" + code + ")") + ", " +
             std::to_string((long long)words) + " words in " + std::to_string((long long)ms) + " ms" : "an answer ended, " + reason);   // counts only (AS-I3)
    if (h.open == aid) h.open.clear();
}
// section 59 (AF-E1): a part of a streaming answer, the change since the last one, at most one every 2 s (scaled)
static void ask_part(AskHead& h, AskAnswer& a) {
    uint64_t now = mono_ms();
    if (a.closed || a.text == a.written || (a.part_at && now - a.part_at < scaled(2))) return;
    size_t k = 0, m = std::min(a.text.size(), a.written.size());
    while (k < m && a.text[k] == a.written[k]) k++;
    while (k > 0 && k < a.text.size() && ((unsigned char)a.text[k] & 0xC0) == 0x80) k--;   // a character's start
    J r = J::obj();
    r.set("t", "part"); r.set("answer", a.id); r.set("turn", a.turn);
    r.set("at", (double)u8_chars(a.text.substr(0, k))); r.set("text", a.text.substr(k)); r.set("n", a.seen);
    int e = conv_write(h.conv, r, false);
    if (e) { LOG.line("ASK", "an answer's part could not be written (" + std::to_string(e) + ")"); return; }
    a.written = a.text; a.part_at = now;
}
static bool ask_open_answer(const string& aid) {   // section 59 (AF-E2): an answer a head of this engine is writing
    for (auto& h : g_heads) { auto it = h->ans.find(aid); if (it != h->ans.end() && !it->second.closed) return true; }
    return false;
}
static bool ask_any_open() {   // section 96.1 (P86): any answer a head of this engine is writing
    for (auto& h : g_heads) for (auto& kv : h->ans) if (!kv.second.closed) return true;
    return false;
}
static void ask_fail(AskHead& h, const string& aid, const string& code, const J* more = nullptr) {   // the words told so far counted
    double w = h.ans.count(aid) ? h.ans[aid].seen + h.ans[aid].base : 0;
    ask_close(h, aid, "failed", code, w, h.turn_at ? (double)(mono_ms() - h.turn_at) : 0, ask_positions(h.used, h.limit), more);
}

// ---- AS-E1: what a model needs to be asked here, and the open's fields from it
struct AskPlan { string why, tail; Path head, layout; int split = 0; J cuts, members; double head_mb = 0, positions = 0;
                 int loads = 0; double load_s = 0;      // section 56: the runs whose members must start first, and their longest start time
                 bool choose = false; };                // section 79 (CC): the head's own slices (`"cuts":"choose"`), this computer's runs not tiling
// section 79 (RB): the bound of an answer's record the history keeps (the open's rec_max), and of a resume's records in all
static const size_t ASK_REC_MAX = 262144, ASK_REC_KEEP = ASK_REC_MAX + 65536, ASK_RESUME_RECS_MAX = 786432;   // KEEP: the steps' rec_max and the record's own fields
// section 79 (CC): the model's template from a run held here, else from the catalogue's (published beside the runs); false: none known
static bool ask_template(const string& model, const std::vector<HeldRun>& runs, RunTmpl& t) {
    if (!runs.empty()) { t.k = runs[0].k; t.s0 = runs[0].s0; t.last = runs[0].last; t.u = runs[0].u; t.positions = runs[0].positions; return true; }
    std::lock_guard<std::mutex> l(g_runs_mu);
    auto it = g_tmpls.find(model);
    if (it == g_tmpls.end()) return false;
    t = it->second;
    return true;
}
static Path ask_head_file(const string& model) { return dnos::join(P.data, DN_T("parts"), W(model + "-head.gguf")); }
static Path ask_layout_file(const string& model) { return dnos::join(P.data, DN_T("parts"), W(model + ".layout")); }
static string layout_tail(const Path& f, int last) {   // the template's last when the layout holds a part that begins there
    string t;
    if (!read_file(f, t, 64 * 1024)) return "";
    size_t i = 0;
    while (i < t.size()) {
        size_t j = t.find('\n', i); if (j == string::npos) j = t.size();
        string l = t.substr(i, j - i); i = j + 1;
        int a = -1, b = -1;
        if (sscanf(l.c_str(), "%d %d", &a, &b) == 2 && a == last && b >= a) return std::to_string(last);
    }
    return "none";
}
static bool ask_plan(const string& model, const string& reach, AskPlan& p) {
    auto no = [&](const char* w) { p.why = w; return false; };
    const J* role = g_profile.is_obj() ? profile_role("head-serve") : nullptr;
    if (!role || role->str("state") != "ready") return no("profile");
    for (auto& cp : g_children) if (cp->role_name == "head-serve" && cp->st == CS::REFUSED_STOPPED) return no("profile");
    if (reach != "mine" && reach != "friends") return no("reach");
    if (model.empty()) return no("model");
    p.head = ask_head_file(model); p.layout = ask_layout_file(model);
    if (!dnos::exists(p.head) || !dnos::exists(p.layout)) return no("head");
    std::vector<HeldRun> runs;
    for (auto& r : members_runs()) if (r.model == model) runs.push_back(r);
    std::sort(runs.begin(), runs.end(), [](const HeldRun& x, const HeldRun& y) { return x.a < y.a; });
    bool tiles = !runs.empty() && runs.size() <= 8 && runs[0].a == 0 && runs.back().b == runs[0].k && runs[0].k >= 1;
    for (size_t i = 1; tiles && i < runs.size(); i++) if (runs[i].a != runs[i - 1].b || runs[i].first != runs[i - 1].end) tiles = false;
    RunTmpl tm;
    if (!tiles) {   // section 79 (CC): the head cuts its own slices over the cards within the reach, when the profile names both and
                    // the model's units template is known (a run held here, or the catalogue's); else today's refusal
        const J* henv = role->get("env");
        bool cards = henv && henv->get("MT_BLOCK_CARDS"), units = henv && henv->get("MT_BLOCK_UNITS_FILE");
        if (!cards || !units || !head_cuts_choose() || !ask_template(model, runs, tm) || tm.u <= 0 || tm.k < 1 || tm.s0 >= tm.last) return no("units");   // v2.179 or later
        p.choose = true;
    }
    J blocks = J::arr(), cuts = J::arr();
    PlanRoom room = plan_room();
    double margin = g_profile.num("guard_margin_mb", 1024);
    double card_left = room.card_free_mb >= 0 ? room.card_free_mb - 1024.0 : -1, ram_more = 0;
    bool can = members_can(), waits_room = false;
    const J* mrole = profile_role("member");
    double role_s = mrole ? mrole->num("start_s", 120) : 120;
    for (size_t i = 0; i < runs.size(); i++) {
        Child* m = nullptr;
        for (auto& cp : g_children) if (cp->role_name == "member" && !cp->retire && cp->run.key == runs[i].key) m = cp.get();
        if (!m || m->st != CS::UP || !m->mev.flag("ready", false) || !m->check_port) {   // section 56: to load, when a member may run here
            if (!can) return no("members");
            p.loads++;
            p.load_s = std::max(p.load_s, std::max(role_s, 30.0 + 2.0 * runs[i].mb / start_rate()));   // section 68 (SR-E3)
            if (!m) { if (card_left >= runs[i].mem_mb) card_left -= runs[i].mem_mb; else ram_more += runs[i].mem_mb; }   // a starting one counts nothing
            else if (m->guard_said) waits_room = true;   // its guard waits for room (7.3): `memory`, not a wait that cannot end well
            if (i) cuts.push((double)runs[i].first);
            continue;
        }
        if (p.choose) continue;   // CC: a running member publishes its card, and the head finds it by it: none given
        J e = J::obj(); e.set("addr", "127.0.0.1:" + std::to_string(m->check_port));   // AS-I5: this computer's doors only
        e.set("own", true); e.set("friend", false); e.set("relay", false);
        J b = J::arr(); b.push(e); blocks.push(b);
        if (i) cuts.push((double)runs[i].first);
    }
    if (p.choose) {   // CC (CC-I1): split the template's first layer, tail from the layout; cuts "choose", no member given
        p.split = tm.s0;
        p.cuts = J("choose");
        p.members = J();
        p.tail = layout_tail(p.layout, tm.last);
        p.positions = tm.positions;
    } else {
        p.split = runs[0].first;
        p.cuts = runs.size() > 1 ? cuts : J();
        p.members = p.loads ? J() : runs.size() > 1 ? blocks : blocks.a[0];   // the open's members once every one is ready
        p.tail = layout_tail(p.layout, runs[0].last);
        p.positions = runs[0].positions;
    }
    if (p.tail.empty()) return no("head");
    int64_t sz = dnos::size(p.head);
    p.head_mb = sz > 0 ? (double)sz / 1048576.0 : 0;
    double head_ram = p.head_mb * 1.10, head_card = 0;   // section 67 (CK-E5): a known need of this model's head, else the file x 1.1
    auto kn = g_head_need.find(model);
    if (kn != g_head_need.end()) { head_ram = kn->second.ram_mb; head_card = g_use_card.load() ? kn->second.card_mb : 0; }
    bool card_short = head_card > 0 && (card_left < 0 || card_left < head_card);
    if (card_short) head_ram += head_card;   // CK-E5 (round P87b): it takes NGL 0 by itself (block-layer-spec 8c): counted in memory, ram_mb + card_mb
    if (waits_room || room.ram_free_mb - margin < head_ram + ram_more) return no("memory");   // section 56: and the runs to load
    return true;
}

// ---- what is sent of a turn (AS-E5): its text, then each attachment as "\n\n<name>:\n<its text>"
static bool ask_sent(const J& a, string& sent) {
    sent = a.str("text");
    if (const J* at = a.get("attachments")) {
        if (!at->is_arr()) return false;
        for (auto& x : at->a) {
            if (!x.is_obj() || !x.get("name") || !x.get("name")->is_str() || !x.get("text") || !x.get("text")->is_str()) return false;
            sent += "\n\n" + x.str("name") + ":\n" + x.str("text");
        }
    }
    return !a.str("text").empty() && sent.size() <= 65536;
}
// the conversation's answers: the newest text of each (a replacing record's), and the newest answer itself
static void conv_answers(const std::vector<J>& recs, std::map<string, const J*>& by, std::map<string, string>& text_of, string& newest) {
    double t = -1;
    for (auto& r : recs) {   // recs in the order of time (conv_meta sorted them)
        if (r.str("t") == "answer" && r.get("replaces")) { text_of[r.str("replaces")] = r.str("text"); continue; }
        by[r.str("id")] = &r;
        if (r.str("t") == "answer") { text_of[r.str("id")] = r.str("text"); if (r.num("time") >= t) { t = r.num("time"); newest = r.str("id"); } }
    }
}
// section 175.2 (P153b; chain-spec 27.11 stage 4), pure: the head's `summary` event read: its turn j, the dropped turns b..e
// (b <= e < j, whole numbers from 1), its text of 1 to 8,192 bytes; false: another shape
static bool summary_event_read(const J& e, int& j, int& b, int& last, string& text) {
    auto whole = [](const J* x) { return x && x->is_num() && x->n >= 1 && x->n <= 1e9 && x->n == std::floor(x->n); };
    const J* tj = e.get("turn"); const J* dr = e.get("dropped"); const J* tx = e.get("text");
    if (!whole(tj) || !dr || !dr->is_arr() || dr->a.size() != 2 || !whole(&dr->a[0]) || !whole(&dr->a[1])) return false;
    if (dr->a[0].n > dr->a[1].n || dr->a[1].n >= tj->n) return false;
    if (!tx || !tx->is_str() || tx->s.empty() || tx->s.size() > 8192) return false;
    j = (int)tj->n; b = (int)dr->a[0].n; last = (int)dr->a[1].n; text = tx->s;
    return true;
}
// section 175.3, pure: of the path's answers (oldest first), the newest that carries a summary with `upto`; true when its
// upto is an answer of the path after the first and before it: k its index, u upto's (the entries 1..u are left out)
static bool resume_summary_at(const std::vector<string>& ids, const std::map<string, string>& upto_of, size_t& k, size_t& u) {
    for (size_t i = ids.size(); i-- > 1;) {
        auto it = upto_of.find(ids[i]);
        if (it == upto_of.end()) continue;
        for (size_t x = 1; x < i; x++) if (ids[x] == it->second) { k = i; u = x; return true; }
        return false;   // the newest names no answer between the first and itself: none given (SM-I3)
    }
    return false;
}
static bool head_summary_on() {   // section 175.3: the profile gives head-serve MT_BLOCK_SUMMARY = 1 (today refused: RP_UNTRIED)
    const J* hr = g_profile.is_obj() ? profile_role("head-serve") : nullptr;
    const J* env = hr ? hr->get("env") : nullptr;
    const J* v = env && env->is_obj() ? env->get("MT_BLOCK_SUMMARY") : nullptr;
    return v && v->is_obj() && v->str("value") == "1";
}
// `resume`: the turns from the root to the parent, oldest first, at most 64 (the first and the last 63)
// stopped_last (section 134, CR-I4): the last entry, the parent's own, marked `"stopped": true`; last_ok: it is there
// sum (section 175.3): -1 the profile's head_summary_on, 0 off, 1 on (the selftest's)
static J ask_resume(const std::vector<J>& recs, const string& parent, bool stopped_last = false, bool* last_ok = nullptr, int sum = -1) {
    std::map<string, const J*> by; std::map<string, string> text_of; string newest;
    conv_answers(recs, by, text_of, newest);
    std::vector<std::pair<string, string>> pairs;
    std::vector<string> ids;   // section 175.3: each pair's answer
    std::vector<J> recs_of;   // section 73 (RC-E3): each pair's answer's newest rec (a replacing record's wins), or null
    std::map<string, J> rec_by;
    for (auto& r : recs) if (r.str("t") == "answer") { const J* x = r.get("rec"); string k = r.get("replaces") ? r.str("replaces") : r.str("id"); if (x && x->is_obj()) rec_by[k] = *x; else if (r.get("replaces")) rec_by.erase(k); }
    string at = parent;
    for (int guard = 0; !at.empty() && guard < 100000; guard++) {
        auto ai = by.find(at);
        if (ai == by.end() || ai->second->str("t") != "answer") break;
        auto ti = by.find(ai->second->str("parent"));
        if (ti == by.end() || ti->second->str("t") != "turn") break;
        string user, answer = text_of[at];
        if (ask_sent(*ti->second, user) && !answer.empty()) { pairs.push_back({user, answer}); recs_of.push_back(rec_by.count(at) ? rec_by[at] : J()); ids.push_back(at); if (at == parent && last_ok) *last_ok = true; }
        at = ti->second->str("parent");
    }
    std::reverse(pairs.begin(), pairs.end()); std::reverse(recs_of.begin(), recs_of.end()); std::reverse(ids.begin(), ids.end());
    string sum_text;   // section 175.3 (P153b): the newest summary's text, its dropped entries left out
    if (sum > 0 || (sum < 0 && head_summary_on())) {
        std::map<string, string> upto_of, sum_of;
        for (auto& r : recs) if (r.str("t") == "answer") {
            const J* s = r.get("summary");
            if (s && s->is_obj() && !s->str("text").empty() && !s->str("upto").empty()) { string k = r.get("replaces") ? r.str("replaces") : r.str("id"); upto_of[k] = s->str("upto"); sum_of[k] = s->str("text"); }
        }
        size_t k = 0, u = 0;
        if (resume_summary_at(ids, upto_of, k, u)) {
            sum_text = sum_of[ids[k]];
            pairs.erase(pairs.begin() + 1, pairs.begin() + u + 1); recs_of.erase(recs_of.begin() + 1, recs_of.begin() + u + 1);
        }
    }
    if (pairs.size() > 64) { pairs.erase(pairs.begin() + 1, pairs.end() - 63); recs_of.erase(recs_of.begin() + 1, recs_of.end() - 63); }
    bool give = head_records() && sum_text.empty();   // 175.3 (3): a resume with a summary entry gives no record
    size_t from = 0, total = 0;
    if (give) {   // RC-E3, RC-I2: from the newest record that starts with a cut, to the end; none past 768 KiB (section 79, RB-I1)
        for (size_t i = 0; i < recs_of.size(); i++) {
            const J* st = recs_of[i].is_obj() ? recs_of[i].get("steps") : nullptr;
            if (st && st->is_arr() && !st->a.empty() && st->a[0].is_obj() && st->a[0].get("cut")) from = i;
        }
        for (size_t i = from; i < recs_of.size(); i++) if (recs_of[i].is_obj()) total += dn::dump(recs_of[i]).size();
        static bool big_said = false;
        if (total > ASK_RESUME_RECS_MAX) { give = false; if (!big_said) LOG.line("ASK", "a resume's records of " + std::to_string((long long)total) + " bytes, over 768 KiB: given as text (sections 73 and 79)"); big_said = true; }
    }
    J r = J::arr();
    for (size_t i = 0; i < pairs.size(); i++) {
        J o = J::obj(); o.set("user", pairs[i].first); o.set("answer", pairs[i].second);
        if (give && i >= from && recs_of[i].is_obj()) o.set("rec", recs_of[i]);   // section 73: none is no field (7z: rec is optional)
        if (stopped_last && i + 1 == pairs.size()) o.set("stopped", true);
        r.push(o);
        if (i == 0 && !sum_text.empty()) { J s = J::obj(); s.set("summary", sum_text); r.push(s); }   // 175.3: right after the first (SM-I4)
    }
    return r;
}
static const char* summary_selftest_fail() {   // section 175 (P153b), pure
    auto ev = [](const char* s) { J j; return dn::parse(s, j) ? j : J(); };
    int j = 0, b = 0, e = 0; string tx;
    if (!summary_event_read(ev("{\"ev\":\"summary\",\"turn\":3,\"dropped\":[1,2],\"text\":\"a \\\"b\\\"\"}"), j, b, e, tx) || j != 3 || b != 1 || e != 2 || tx != "a \"b\"") return "a good event";
    const char* bad[] = {"{\"turn\":3,\"dropped\":[1,3],\"text\":\"a\"}", "{\"turn\":3,\"dropped\":[2,1],\"text\":\"a\"}", "{\"turn\":3,\"dropped\":[1,2],\"text\":\"\"}",
                         "{\"turn\":0,\"dropped\":[1,2],\"text\":\"a\"}", "{\"turn\":2.5,\"dropped\":[1,1],\"text\":\"a\"}", "{\"turn\":3,\"dropped\":[1],\"text\":\"a\"}",
                         "{\"turn\":3,\"dropped\":[0,1],\"text\":\"a\"}", "{\"turn\":3,\"dropped\":[1,2],\"text\":7}"};
    for (auto s : bad) if (summary_event_read(ev(s), j, b, e, tx)) return "an event of another shape taken";
    { J big = ev("{\"turn\":3,\"dropped\":[1,2]}"); big.set("text", string(8193, 'x')); if (summary_event_read(big, j, b, e, tx)) return "a text of 8,193 bytes taken"; big.set("text", string(8192, 'x')); if (!summary_event_read(big, j, b, e, tx)) return "a text of 8,192 bytes refused"; }
    // a path of four turns: t1 a1 t2 a2 t3 a3 t4 a4
    auto path = [](const char* upto3, const char* upto4) {
        std::vector<J> recs; string par;
        for (int i = 1; i <= 4; i++) {
            J t = J::obj(); t.set("t", "turn"); t.set("id", "t" + std::to_string(i)); t.set("parent", par); t.set("text", "u" + std::to_string(i)); t.set("time", (double)(2 * i)); recs.push_back(t);
            J a = J::obj(); a.set("t", "answer"); a.set("id", "a" + std::to_string(i)); a.set("parent", "t" + std::to_string(i)); a.set("text", "w" + std::to_string(i)); a.set("time", (double)(2 * i + 1));
            const char* up = i == 3 ? upto3 : i == 4 ? upto4 : nullptr;
            if (up) { J s = J::obj(); s.set("text", string("S") + std::to_string(i)); if (*up) s.set("upto", up); a.set("summary", s); }
            recs.push_back(a); par = "a" + std::to_string(i);
        }
        return recs;
    };
    auto users = [](const J& r) { string s; for (auto& x : r.a) s += (x.get("summary") ? "[" + x.str("summary") + "]" : x.str("user")) + (x.get("rec") ? "r" : "") + " "; return s; };
    if (users(ask_resume(path("a2", nullptr), "a4", false, nullptr, 1)) != "u1 [S3] u3 u4 ") return "the summary entry second, the dropped entries out";
    if (users(ask_resume(path("a2", nullptr), "a4", false, nullptr, 0)) != "u1 u2 u3 u4 ") return "the switch off: the resume as before";
    if (users(ask_resume(path("a1", nullptr), "a4", false, nullptr, 1)) != "u1 u2 u3 u4 ") return "a summary that drops nothing";
    if (users(ask_resume(path("zz", nullptr), "a4", false, nullptr, 1)) != "u1 u2 u3 u4 ") return "an upto off the path";
    if (users(ask_resume(path("", nullptr), "a4", false, nullptr, 1)) != "u1 u2 u3 u4 ") return "a summary without upto (SM-I3)";
    if (users(ask_resume(path("a2", "a3"), "a4", false, nullptr, 1)) != "u1 [S4] u4 ") return "two summaries: the newer";
    if (users(ask_resume(path("a2", nullptr), "a2", false, nullptr, 1)) != "u1 u2 ") return "a summary past the parent";
    { J st = ask_resume(path("a2", nullptr), "a4", true, nullptr, 1); if (st.a.size() != 4 || !st.a[3].flag("stopped", false) || st.a[1].get("stopped")) return "the stopped mark on the last"; }
    return nullptr;
}

// ---- the head's child: its values (4.2), its input's ops, its end
static bool head_values(Child& c, std::map<string, string>& v, string& why) {
    AskHead* h = head_of(c);
    if (!h) { why = "no conversation for it"; return false; }
    v["data"] = U(P.data); v["bin"] = U(g_bin); v["logs"] = U(P.logs);
    Child* n = node_child();
    bool up = n && n->st == CS::UP && n->proc.running();   // its node's port and token of this moment, as a member's
    v["ctl"] = up ? n->check_host + ":" + std::to_string(n->check_port) : "";
    v["ctl_token_file"] = up ? U(ctl_token_path()) : "";
    v["status_file"] = U(h->status);
    v["log_file"] = U(dnos::join(P.logs, W("head-serve-" + std::to_string(h->n) + "-" + day_now() + ".log")));
    v["tail"] = h->tail;   // the fallback, the same as the open's (7z: the open's wins)
    v["friends_file"] = U(friends_path());   // section 70 (the network's 706907a): MT_BLOCK_FRIENDS for its choose (child_prepare wrote it)
    bool keep = !g_use_card.load();   // section 67 (CK-E2): decision 232's, while the owner keeps his card; else left out
    v["head_ngl"] = keep ? "0" : ""; v["cpu_only"] = keep ? "1" : "";
    v["local_cards"] = local_cards_value();   // section 81.1: the local cards it reads (decision 260)
    v["exam_share"] = exam_share_value();     // section 81.2: the release's exam share, "0" without it
    v["proven_file"] = v["data"] + "/D/proven-head.txt";   // section 157 (P148): the head's own file of the keys whose proofs it checked; never the node's own D/proven
    v["inlog_dir"] = v["data"] + "/tmp/inlog";             // section 162.2 (P149): the folder of the head's sealed spill file; no row of the profile uses it yet
    {   // the folder is made only for a profile that names it
        const J* hr = g_profile.is_obj() ? profile_role("head-serve") : nullptr; const J* he = hr ? hr->get("env") : nullptr;
        if (he && dn::dump(*he).find("{inlog_dir}") != string::npos) { dnos::make_dir(dnos::join(P.data, DN_T("tmp"))); dnos::make_dir(dnos::join(dnos::join(P.data, DN_T("tmp")), DN_T("inlog"))); }
    }
    return true;
}
static void head_put(AskHead& h, const J& op) { if (h.c && h.c->in) h.c->in->put(dn::dump(op) + "\n"); }
// section 162.1 (P149; the network's G.36 (s)), pure: the close op. The engine's own close of a waiting head (600 s without
// a turn, AS-E2) says why; every other close is the op alone. A head reads the op's name alone, so an older one ignores the key
static J close_op(bool idle) { J cl = J::obj(); cl.set("op", "close"); if (idle) cl.set("why", "idle"); return cl; }
static const char* close_word_selftest_fail() {
    if (dn::dump(close_op(false)) != "{\"op\":\"close\"}") return "a close that is not the idle one says the op alone";
    J c = close_op(true);
    if (c.str("op") != "close" || c.str("why") != "idle") return "the idle close's word";
    bool has = false; for (const char* n : RP_PLACES) if (string(n) == "inlog_dir") has = true;
    if (!has) return "the head's folder for its kept input is not in the profile's names";
    return nullptr;
}
static void head_stop_ops(Child& c) {   // stop.ops: `stop` while an answer streams, then `close`, then its input's end
    AskHead* h = head_of(c);
    if (h) {
        if (!h->open.empty()) { J s = J::obj(); s.set("op", "stop"); head_put(*h, s); }
        head_put(*h, close_op(h->idle_close));   // 162.1
        h->st = "CLOSING";
    }
    if (c.in) c.in->end();
}
static void head_close(AskHead& h, const string& why) {
    if (!h.c || h.st == "CLOSING") return;
    LOG.line("ASK", h.c->name + ": closed (" + why + ")");
    if (h.c->proc.running()) ask_stop(*h.c, false); else h.st = "CLOSING";
}
// its process ended (on_exit, its feed drained first): an answer still open fails (6: not_available); its files go (E9)
// section 67 (CK-E6, round P87): a head that ends while loading after its own `card` (not marked by a switch's change), its
// figures above the guard's own measure (ask_plan's): its answer fails `load`, why `memory` (CK-I5), said once in the log
static bool head_short_at_end(const AskHead& h, const string& name) {
    if (h.st != "LOADING" || h.stale || !h.card.is_obj()) return false;
    double ram = h.card.num("ram_mb", 0) + h.card.num("more_mb", 0), card = g_use_card.load() ? h.card.num("card_mb", 0) : 0;
    PlanRoom room = plan_room();
    double margin = g_profile.num("guard_margin_mb", 1024);
    bool short_ = room.ram_free_mb - margin < ram || (card > 0 && (room.card_free_mb < 0 || room.card_free_mb - 1024.0 < card));
    if (short_) LOG.line("ASK", name + ": refused while loading, its need (" + std::to_string((long long)ram) + " MB in memory, " +
                         std::to_string((long long)card) + " MB on the card) above the room: the answer failed load (memory) (section 67, CK-E6)");
    return short_;
}
static void head_exited(Child& c, int code) {
    AskHead* h = head_of(c);
    if (!h) return;
    if (!h->open.empty()) {
        string fc = !c.degraded.empty() ? "version" : code == 6 ? "not_available" : h->st == "LOADING" ? "start" : "internal";
        if (fc == "start" && head_short_at_end(*h, c.name)) { J more = J::obj(); more.set("why", "memory"); ask_fail(*h, h->open, "load", &more); }   // CK-E6: an exit with no `end`
        else ask_fail(*h, h->open, fc);
    }
    ask_replacements(*h);
    if (!h->status.empty()) dnos::remove(h->status);   // AS-I6
    h->c = nullptr;
    for (size_t i = 0; i < g_heads.size(); i++) if (g_heads[i].get() == h) { g_heads.erase(g_heads.begin() + (long)i); break; }
}
static void head_drop(AskHead* h) {   // a head that never ran (its start refused, or its members' wait ended): its child and its entry go
    if (h->c) { h->c->st = CS::STOPPED; h->c->retire = true; }
    for (size_t i = 0; i < g_heads.size(); i++) if (g_heads[i].get() == h) { g_heads.erase(g_heads.begin() + (long)i); break; }
    children_changed();
}
// its start, once every run's member is up and ready (LA-I4): the open from the plan, the turn after its `ready`
static bool head_start(AskHead& h, const AskPlan& p) {
    h.started = mono_ms(); h.st = "LOADING";
    if (!h.c || !start_child(*h.c)) {
        LOG.line("ASK", "a head could not be started");
        ask_fail(h, h.open, "start");
        head_drop(&h);
        return false;
    }
    J o = J::obj();
    o.set("op", "open"); o.set("model", U(p.head)); o.set("split", (double)p.split); o.set("layout", U(p.layout)); o.set("cuts", p.cuts);
    if (p.tail == "none") o.set("tail", "none"); else o.set("tail", (double)atoi(p.tail.c_str()));
    const J* hr = profile_role("head-serve"); const J* henv = hr ? hr->get("env") : nullptr;   // section 72 (CS-E0): keyed on the profile
    bool cards = henv && henv->get("MT_BLOCK_CARDS"), units = henv && henv->get("MT_BLOCK_UNITS_FILE");
    o.set("reach", h.reach); o.set("tier", J()); o.set("members", p.members); o.set("choose", cards && (h.reach == "mine" || h.reach == "friends"));
    if (units) { string mh = h.model.substr(0, 32); for (auto& ch : mh) ch = (char)tolower((unsigned char)ch); o.set("modelhex", mh); }   // UT-E3
    o.set("resume", h.resume.is_arr() && !h.resume.a.empty() ? h.resume : J());
    o.set("system", h.system.empty() ? J() : J(h.system));   // section 65 (PJ-E3): the project's instructions, or none
    if (head_records()) { o.set("record", true); o.set("rec_max", (double)ASK_REC_MAX); }   // section 73 (RC-E1); section 79 (RB): what the history keeps
    string tk = open_tagkey();   // section 84.1 (TK-I1): in the open alone, never logged or written
    o.set("tagkey", tk.empty() ? J() : J(tk));
    head_put(h, o);
    if (!tk.empty()) dnos::wipe(&tk[0], tk.size());
    LOG.line("ASK", h.c->name + ": started for a conversation (" + std::to_string(h.resume.is_arr() ? (long long)h.resume.a.size() : 0LL) + " earlier turns resumed, " +
             std::to_string((long long)p.head_mb) + " MB head, " + (p.choose ? string("its own slices: cuts choose, section 79") : (p.cuts.is_arr() ? std::to_string((long long)p.cuts.a.size() + 1) : string("1")) + " blocks") + ")");
    children_changed();
    return true;
}
static void head_send_turn(AskHead& h) {
    if (h.pending.empty()) return;
    if (h.c && h.c->in) h.c->in->put(h.pending);
    h.pending.clear();
    h.st = "STREAMING";
    h.turn_at = mono_ms();
}

// ---- its events (7z), on the supervisor's turn
static void head_event(Child& c, const string& line) {
    AskHead* h = head_of(c);
    if (!h) return;
    J e; string err;
    if (!dn::parse(line, e, &err) || !e.is_obj()) { LOG.line("ASK", c.name + ": a line that is not one JSON object; skipped"); return; }
    string ev = e.str("ev");
    uint64_t now = mono_ms();
    auto wps = [&](double n) {
        if (n > 0) h->pace.push_back({now, n});
        while (!h->pace.empty() && now - h->pace.front().first > 2000) h->pace.pop_front();
        double s = 0; for (auto& p : h->pace) s += p.second;
        return s / 2.0;
    };
    if (ev == "ready") {
        ev_version(c, e);   // RP-I5
        if (!c.degraded.empty()) return;   // stopped: the answer fails `version` at its end
        if (const J* p = e.get("positions")) { h->used = p->num("used", 0); h->limit = p->num("limit", 0); }
        h->st = "READY";
        LOG.line("UP", c.name + ": ready");
        head_send_turn(*h);
        if (!h->open.empty() && h->ans.count(h->open) && h->ans[h->open].reopened && !h->streaming_said) { ask_state(*h, h->open, "STREAMING"); h->streaming_said = true; }   // section 134: its continue was just sent
        return;
    }
    if (ev == "want") {   // section 72 (CS-E2): the blocks its choose needs, wanted by the engine (7z: the head never wants); under
                          // section 79's cuts choose every unit from split to the end, each a block here (CC-I2: dropped as any want)
        static bool bad_said = false;
        const J* bs = e.get("blocks");
        std::vector<string> got;
        bool ok = bs && bs->is_arr() && !bs->a.empty();
        if (ok) for (auto& b : bs->a) {
            string m = b.str("model"); const J* f = b.get("first"); const J* l = b.get("last");
            bool hexok = m.size() == 32; for (char ch : m) if (!isxdigit((unsigned char)ch) || isupper((unsigned char)ch)) hexok = false;
            if (!hexok || !f || !l || !f->is_num() || !l->is_num() || f->n < 0 || l->n < f->n || l->n > 65535) { ok = false; break; }
            got.push_back(m + " " + std::to_string((long long)f->n) + " " + std::to_string((long long)l->n));
        }
        if (!ok) { if (!bad_said) LOG.line("ASK", c.name + ": a want event of another shape; skipped (section 72)"); bad_said = true; return; }
        g_want_blocks[h->model] = got;
        save_state(false);
        LOG.line("ASK", c.name + ": wants " + std::to_string(got.size()) + " block(s) from the node (section 72)");
        return;
    }
    if (ev == "card") {   // section 67 (CK-E4, HG-R1): where this head put itself, before `ready`
        const J* ng = e.get("ngl"); const J* cm = e.get("card_mb"); const J* rm = e.get("ram_mb");
        if (!ng || !cm || !rm || !ng->is_num() || !cm->is_num() || !rm->is_num() || ng->n < 0 || cm->n < 0 || rm->n < 0) {
            if (!g_card_bad_said) LOG.line("ASK", c.name + ": a card event whose figures are not numbers; skipped (section 67)");
            g_card_bad_said = true;
            return;
        }
        double more = 0;   // section 84.2 (MM-I1): the memory it takes beyond ram_mb (HS3.3e), counted in its need
        if (const J* mm = e.get("more_mb")) {
            if (mm->is_num() && mm->n >= 0 && mm->n == std::floor(mm->n) && mm->n < 1e9) more = mm->n;
            else { if (!g_more_bad_said) LOG.line("ASK", c.name + ": a card event whose more_mb is not a whole number of 0 or more; counted as 0 (section 84.2)"); g_more_bad_said = true; }
        }
        J k = J::obj(); k.set("ngl", std::floor(ng->n)); k.set("card_mb", std::floor(cm->n)); k.set("ram_mb", std::floor(rm->n)); k.set("more_mb", more);
        h->card = k;
        if (!h->stale) { HeadNeed nd; nd.card_mb = cm->n; nd.ram_mb = rm->n + more; g_head_need[h->model] = nd; }
        LOG.line("HEAD", c.name + ": its layers " + (ng->n > 0 ? "on the card (ngl " + std::to_string((int)ng->n) + ")" : string("in memory (ngl 0)")) + ": " +
                 std::to_string((long long)cm->n) + " MB on the card, " + std::to_string((long long)rm->n) + " MB in memory" +
                 (more > 0 ? " and " + std::to_string((long long)more) + " MB more (its need " + std::to_string((long long)(rm->n + more)) + " MB)" : string()));
        children_changed();
        return;
    }
    if (ev == "summary") {   // section 175.2 (P153b; chain-spec 27.11 stage 4): kept on its turn's answer, told without its text
        static bool bad_said = false;
        int j = 0, b = 0, last = 0; string text;
        auto bt = h->by_turn.end();
        if (summary_event_read(e, j, b, last, text)) bt = h->by_turn.find(j);
        if (bt == h->by_turn.end() || !h->ans.count(bt->second) || h->ans[bt->second].closed) {
            if (!bad_said) LOG.line("ASK", c.name + ": a summary event of another shape or turn; skipped (section 175)");
            bad_said = true;
            return;
        }
        AskAnswer& a = h->ans[bt->second];
        J s = J::obj(); s.set("text", text);
        bool unsure = b == 1 && last == 1 && h->resume.is_arr() && !h->resume.a.empty();   // the head's numbers clamped at 1 (SM-I3)
        auto up = h->by_turn.find(last);
        bool given = !unsure && up != h->by_turn.end();
        if (given) s.set("upto", up->second);
        a.summary = s;
        LOG.line("ASK", c.name + ": a summary before turn " + std::to_string(j) + " of turns " + std::to_string(b) + " to " + std::to_string(last) + ", " +
                 std::to_string((long long)text.size()) + " bytes" + (given ? "" : "; a later resume will not give it (its turns not known here)") + " (section 175)");   // counts only (SM-I2)
        ask_emit(*h, "ask.summary", a.id, J::obj());
        return;
    }
    if (ev == "chain") {
        if (h->open.empty()) return;
        if (!h->streaming_said) { ask_state(*h, h->open, "STREAMING"); h->streaming_said = true; }
        J d = J::obj();
        for (auto k : {"own", "friends", "members"}) d.set(k, e.num(k, 0));
        d.set("tier", e.get("tier") ? *e.get("tier") : J()); d.set("relay", e.flag("relay", false)); d.set("wps", wps(0));
        ask_emit(*h, "ask.chain", h->open, d);
        return;
    }
    if (ev == "words") {
        auto bt = h->by_turn.find((int)e.num("turn", 0));
        if (bt == h->by_turn.end()) { LOG.line("ASK", c.name + ": words of a turn it was not given; skipped"); return; }
        AskAnswer& a = h->ans[bt->second];
        string text = e.str("text");
        a.text += text; a.seen += e.num("n", 0);
        if (a.closed) a.dirty = true;
        size_t n = u8_chars(text);
        if (!h->told.empty() && h->told.back().first == a.id) h->told.back().second += n; else h->told.push_back({a.id, n});
        J d = J::obj(); d.set("text", text); d.set("n", e.num("n", 0)); d.set("wps", wps(e.num("n", 0)));
        ask_emit(*h, "ask.words", a.id, d);
        ask_part(*h, a);   // section 59
        return;
    }
    if (ev == "retract") {   // the last `chars` characters told taken back, across answers when it reaches back (AS-E4)
        size_t left = (size_t)std::max(0.0, e.num("chars", 0));
        string at = h->open.empty() && !h->told.empty() ? h->told.back().first : h->open;
        while (left && !h->told.empty()) {
            auto& t = h->told.back();
            AskAnswer& a = h->ans[t.first];
            size_t k = std::min(left, t.second);
            u8_drop(a.text, k);
            if (a.closed) a.dirty = true;
            t.second -= k; left -= k;
            if (!t.second) h->told.pop_back();
        }
        J d = J::obj(); d.set("n", e.num("n", 0)); d.set("chars", e.num("chars", 0));
        ask_emit(*h, "ask.retract", at, d);
        if (!h->open.empty() && h->ans.count(h->open)) ask_part(*h, h->ans[h->open]);   // section 59: a lower `at`
        return;
    }
    if (ev == "note") {
        if (h->open.empty()) return;
        J d = J::obj(); d.set("kind", e.str("kind")); ask_emit(*h, "ask.note", h->open, d);
        return;
    }
    if (ev == "end") {
        auto bt = h->by_turn.find((int)e.num("turn", 0));
        string aid = bt != h->by_turn.end() ? bt->second : h->open;
        J pos = e.get("positions") && e.get("positions")->is_obj() ? *e.get("positions") : ask_positions(h->used, h->limit);
        h->used = pos.num("used", h->used); if (pos.num("limit", 0) > 0) h->limit = pos.num("limit", 0);
        string code = e.str("code");
        if (!aid.empty() && code.empty() && e.get("rec") && e.get("rec")->is_obj() && h->ans.count(aid)) {   // section 73 (RC-E2)
            static bool big_said = false;
            size_t n = dn::dump(*e.get("rec")).size();
            if (n <= ASK_REC_KEEP) h->ans[aid].rec = *e.get("rec");   // section 79 (RB-I1): the steps up to rec_max, with the record's fields
            else { if (!big_said) LOG.line("ASK", c.name + ": an answer's record of " + std::to_string((long long)n) + " bytes, over 320 KiB (rec_max's 256 KiB of steps and the record's own fields): not kept (sections 73 and 79)"); big_said = true; }
        }
        if (!aid.empty()) {
            J more = J::obj(); string fc = code;
            if (code == "start" && head_short_at_end(*h, c.name)) { fc = "load"; more.set("why", "memory"); }   // section 67 (CK-E6): its need above the room, measured
            else if (code == "start" && h->st == "LOADING" && !h->system.empty()) more.set("why", "system");   // section 65: likely its instructions too long (7z)
            ask_close(*h, aid, e.str("reason", "failed"), fc, e.num("words", 0), e.num("ms", 0), ask_positions(h->used, h->limit), more.o.empty() ? nullptr : &more);
            if (e.str("reason") != "failed") h->last = aid;
        }
        if (!code.empty()) h->st = "CLOSING";   // 7z: an end with a code is the head's last; it ends after it
        else { h->st = "WAITING"; h->idle_since = now; }
        return;
    }
    if (ev == "refused") {
        string op = e.str("op"), code = e.str("code");
        LOG.line("ASK", c.name + ": its " + ev_kind(op.empty() ? "line" : op) + " refused (" + ev_kind(code) + ")");
        if (op == "turn" && !h->open.empty()) {   // the op did nothing (HS-I11): the head stays, its turn count too
            J more = J::obj(); if (const J* p = e.get("positions")) more.set("need", p->num("need", 0));
            if (e.get("field")) more.set("field", e.str("field"));
            h->by_turn.erase(h->turns); h->turns--;
            ask_fail(*h, h->open, code, &more);
            h->st = "WAITING"; h->idle_since = now;
        } else if (op == "continue" && !h->open.empty() && h->ans.count(h->open)) {   // section 64: stopped again, as it was; no record
            AskAnswer& a = h->ans[h->open];
            string aid = h->open;
            a.closed = true; a.reason = "stopped"; a.code.clear();
            J d = J::obj(); d.set("reason", "stopped"); d.set("code", code); d.set("words", a.words); d.set("ms", 0.0); d.set("positions", ask_positions(h->used, h->limit));
            ask_emit(*h, "ask.end", aid, d);
            ask_state(*h, aid, "STOPPED");
            h->open.clear(); h->st = "WAITING"; h->idle_since = now;
        } else if (op == "open") {
            if (!h->open.empty()) ask_fail(*h, h->open, "open");
            head_close(*h, "its open refused");
        }
        return;
    }
    LOG.line("ASK", c.name + ": an event of another kind (" + ev_kind(ev) + "); skipped");
}

// ---- the main loop's look: a head that never said `ready`, a head idle past its time, the quotes' age
static void heads_look() {
    uint64_t now = mono_ms();
    for (size_t i = 0; i < g_heads.size(); i++) {
        AskHead& h = *g_heads[i];
        if (h.st == "MEMBERS") {   // section 56 (LA-E4): its members load; the plan made again at each look
            AskPlan p;
            bool ok = ask_plan(h.model, h.reach, p);
            bool other = false;   // section 60 (HO-I1): another head's process still running
            for (auto& x : g_heads) if (x.get() != &h && x->c && x->c->proc.running()) other = true;
            if (ok && p.loads == 0 && !other) {
                LOG.line("ASK", "head-" + std::to_string(h.n) + ": its start may come after " + std::to_string((long long)(now - h.turn_at)) + " ms (the members ready, no other head)");
                if (h.loading) ask_state(h, h.open, "CHOOSING");   // said at the send when it waited for another head alone
                if (!head_start(h, p)) i--;
                continue;
            }
            string code, why;
            if (!ok && !(p.why == "memory" && p.loads > 0)) { code = "not_available"; why = p.why; }
            else if (now >= h.load_by) {
                if (ok && p.loads == 0) { code = "start"; why = "head"; }   // another head did not end in its time
                else {
                    code = "load"; why = "members";
                    for (auto& cp : g_children) if (cp->role_name == "member" && !cp->retire && cp->run.model == h.model && cp->guard_said) why = "memory";
                }
            }
            if (code.empty()) continue;
            LOG.line("ASK", "head-" + std::to_string(h.n) + ": its members' wait ended, " + code + " (" + why + ")");
            J more = J::obj(); more.set("why", why);
            ask_fail(h, h.open, code, &more);
            head_drop(&h); i--;
            continue;
        }
        if (!h.c) continue;
        if (h.st == "LOADING" && now - h.started > scaled(h.c->start_s)) {
            LOG.line("ASK", h.c->name + ": no ready within " + std::to_string((int)h.c->start_s) + " s; stopped");
            if (!h.open.empty()) ask_fail(h, h.open, "start");
            head_close(h, "no ready");
        } else if (h.st == "WAITING" && now - h.idle_since >= scaled(600)) {   // MT_BLOCK_PARK_RAM_S: the places are gone after it
            h.idle_close = true;   // section 162.1 (P149): the head is told this close is the engine's own
            head_close(h, "600 s without a turn");
        } else if (h.st == "WAITING" && h.stale) {   // section 67 (CK-E3)
            head_close(h, "the owner's graphics card switch changed (section 67)");
        }
    }
    for (auto it = g_quotes.begin(); it != g_quotes.end();) { if (now - it->second.at > 600000) it = g_quotes.erase(it); else ++it; }
}
static void heads_at_stop() {    // section 56: at the engine's stop, a turn waiting for its members ends stopped, with no word
    for (size_t i = 0; i < g_heads.size(); i++) {
        AskHead& h = *g_heads[i];
        if (h.st != "MEMBERS") continue;
        ask_close(h, h.open, "stopped", "", 0, (double)(mono_ms() - h.turn_at), ask_positions(h.used, h.limit));
        head_drop(&h); i--;
    }
}
static void heads_at_start() {   // E9: a head's status file a crash left
    for (auto& e : dnos::list_dir(P.run)) {
        string n = U(e.name);
        if (n.rfind("head-", 0) == 0 && ends_with(n, ".status")) { dnos::remove(dnos::join(P.run, e.name)); LOG.line("ASK", "a head's status file left by an earlier run removed"); }
    }
}

// section 65 (PJ-E3): a conversation moved, or its project's instructions changed: its head that waits is closed, so the
// next turn opens one with the new system text and its resume
static void ask_conv_changed(const string& conv) {
    for (auto& h : g_heads) if (h->conv == conv && h->st == "WAITING") head_close(*h, "its conversation's project changed");
}
static void ask_project_changed(const string& project) {
    for (auto& h : g_heads) if (h->project == project && h->st == "WAITING") head_close(*h, "its project's instructions changed");
}
// section 67 (CK-E3, CK-E5): the card switch changed: the known needs forgotten; a head that waits closed, the others marked
static int ask_card_changed() {
    g_head_need.clear();
    int n = 0;
    for (auto& h : g_heads) {
        if (h->st == "CLOSING") continue;
        n++;
        if (h->st == "WAITING") head_close(*h, "the owner's graphics card switch changed (section 67)"); else h->stale = true;
    }
    return n;
}
static bool ask_model_answering(const string& model) {   // an answer of this model being written (its members stay till its end)
    for (auto& h : g_heads) if (h->model == model && h->st != "CLOSING" && (!h->open.empty() || !h->pending.empty())) return true;
    return false;
}
static J head_card_of(const Child& c) { AskHead* h = head_of(c); return h ? h->card : J(); }
// the answer a conversation's head is writing now (9.4; section 53): its text so far, or null
static J ask_streaming(const string& conv) {
    for (auto& h : g_heads) if (h->conv == conv && !h->open.empty()) {
        auto it = h->ans.find(h->open);
        if (it == h->ans.end()) continue;
        J s = J::obj(); s.set("answer", h->open); s.set("turn", it->second.turn); s.set("text", it->second.text);
        s.set("state", h->st == "MEMBERS" ? (h->loading ? "LOADING" : "CHOOSING") : "STREAMING");   // sections 56 and 60
        return s;
    }
    return J();
}

// ---- the ops (9; section 3's table)
static void ask_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a) {
    if (op == "ask.watch") {   // its reply carries the answer in flight; the events after it are queued behind it (g_mu)
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "ask:" + a.str("conv"); }
        J r = J::obj(); r.set("streaming", a.str("conv").empty() ? J() : ask_streaming(a.str("conv")));
        c->reply(id, r);
        return;
    }
    if (op == "ask.stop") {
        string ans = a.str("answer");
        for (auto& h : g_heads) if (!ans.empty() && h->open == ans && h->st == "STREAMING") {
            J s = J::obj(); s.set("op", "stop"); head_put(*h, s);
            LOG.line("ASK", h->c->name + ": its answer asked to stop");
            c->reply(id, J::obj());
            return;
        }
        for (auto& h : g_heads) if (!ans.empty() && h->open == ans && h->st == "MEMBERS") {   // section 56: stopped while its members load
            AskHead* hp = h.get();
            ask_close(*hp, ans, "stopped", "", 0, (double)(mono_ms() - hp->turn_at), ask_positions(hp->used, hp->limit));
            LOG.line("ASK", "head-" + std::to_string(hp->n) + ": its answer stopped while its members loaded");
            head_drop(hp);
            c->reply(id, J::obj());
            return;
        }
        c->error(id, "not_found", "err.not_found");
        return;
    }
    if (op == "ask.continue") {   // section 64 (CT-E1): the stopped answer goes on in its head, in the same answer
        string ans = a.str("answer");
        double mw = 1024;
        if (const J* x = a.get("max_words")) { if (!x->is_num() || x->n < 1 || x->n > 65535 || x->n != std::floor(x->n)) { c->error(id, "bad_request", "err.bad_request"); return; } mw = x->n; }
        AskHead* hp = nullptr; bool known = false, busy = false;
        for (auto& h : g_heads) {
            if (!h->open.empty() || !h->pending.empty()) busy = true;
            auto it = h->ans.find(ans);
            if (it == h->ans.end()) continue;
            known = true;
            if (it->second.closed && it->second.reason == "stopped" && h->last == ans && h->st == "WAITING" && h->c && h->c->proc.running()) hp = h.get();
        }
        if (busy) { c->error(id, "busy", "err.busy"); return; }
        if (!hp && a.get("conv") && a.get("conv")->is_str() && !a.str("conv").empty() && head_at_least(233)) {   // section 134 (CR-E1): its head opened again
            if (leave_pending()) { J d = J::obj(); d.set("why", "moving"); c->error(id, "not_ready", "err.not_ready", d); return; }
            if (!has_identity()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return; }
            if (!ensure_history_key()) { c->error(id, "not_available", "err.history_key"); return; }
            auto no = [&]() { J d = J::obj(); d.set("why", "continue"); c->error(id, "not_available", "err.not_available", d); };
            string conv = a.str("conv");
            unsigned char cid[16];
            std::vector<J> recs;
            if (open_conv(conv, cid, recs) != Got::OK) { no(); return; }
            conv_settle(conv, recs);
            J meta = conv_meta(recs);   // sorts the records
            std::map<string, const J*> by; std::map<string, string> text_of; string newest;
            conv_answers(recs, by, text_of, newest);
            const J* nr = nullptr; bool followed = false;   // the answer's newest record (a replacing one wins); a turn after it
            for (auto& r : recs) {
                if (r.str("t") == "answer" && (r.get("replaces") ? r.str("replaces") : r.str("id")) == ans) nr = &r;
                if (r.str("t") == "turn" && r.str("parent") == ans) followed = true;
            }
            if (!by.count(ans) || by[ans]->str("t") != "answer" || !nr || nr->str("reason") != "stopped" || text_of[ans].empty() || followed) { no(); return; }   // CR-I4
            auto ti = by.find(by[ans]->str("parent"));
            if (ti == by.end() || ti->second->str("t") != "turn") { no(); return; }
            string model = !by[ans]->str("model").empty() ? by[ans]->str("model") : meta.str("model");
            string reach = !ti->second->str("reach").empty() ? ti->second->str("reach") : meta.str("reach", "mine");
            if (reach.empty()) reach = "mine";
            AskPlan p;
            if (!ask_plan(model, reach, p)) { no(); return; }
            bool last_ok = false;
            J resume = ask_resume(recs, ans, true, &last_ok);
            if (!last_ok) { no(); return; }
            ask_used(model);
            for (auto& h : g_heads) if (h->st == "WAITING") head_close(*h, "a continuation opens its conversation's head again");   // AS-I2
            J r = J::obj(); r.set("answer", ans); r.set("turn", ti->second->str("id"));
            c->reply(id, r);
            Child* ch = profile_child("head-serve");
            auto nh = std::make_unique<AskHead>();
            nh->n = ++g_head_n; nh->conv = conv; nh->model = model; nh->reach = reach; nh->tail = p.tail;
            nh->project = meta.str("project"); nh->system = pj_system_of(nh->project);
            nh->limit = p.positions;
            nh->status = dnos::join(P.run, W("head-" + std::to_string(nh->n) + ".status"));
            AskHead* h = nh.get();
            g_heads.push_back(std::move(nh));
            if (ch) { ch->name = "head-" + std::to_string(h->n); h->c = ch; }
            h->who = c; h->sub = id.n; h->streaming_said = false;
            h->turns = 1; h->by_turn[1] = ans; h->open = ans; h->turn_at = mono_ms();   // 7z (HS-O5): the continued answer is this head's turn 1
            AskAnswer an; an.id = ans; an.turn = ti->second->str("id"); an.model = model;
            an.text = text_of[ans]; an.written = an.text; an.base_text = an.text; an.base = nr->num("words", 0); an.words = an.base;
            if (const J* pp = nr->get("positions")) an.positions = *pp;
            an.continued = true; an.reopened = true;
            h->ans[ans] = an;
            J o = J::obj(); o.set("op", "continue"); o.set("max_words", mw);
            h->pending = dn::dump(o) + "\n";   // sent at the head's `ready`
            h->resume = resume;
            LOG.line("ASK", "head-" + std::to_string(h->n) + ": opened again for a stopped answer's continuation (at most " + std::to_string((long long)mw) + " words; section 134)");
            bool other = false;
            for (auto& x : g_heads) if (x.get() != h && x->c && x->c->proc.running()) other = true;
            if (p.loads > 0 || other) {
                h->st = "MEMBERS";
                h->loading = p.loads > 0;
                double wait_s = std::max(p.loads > 0 ? p.load_s + 60 : 0.0, (h->c ? h->c->stop_wait_s : 10.0) + 30);
                h->load_by = mono_ms() + scaled(wait_s);
                ask_state(*h, ans, h->loading ? "LOADING" : "CHOOSING");
                return;
            }
            ask_state(*h, ans, "CHOOSING");
            head_start(*h, p);
            return;
        }
        if (!hp) { J d = J::obj(); d.set("why", "continue"); c->error(id, known ? "not_available" : "not_available", "err.not_available", d); return; }   // CT-I2
        AskAnswer& an = hp->ans[ans];
        an.closed = false; an.continued = true; an.reason.clear(); an.code.clear();
        hp->who = c; hp->sub = id.n; hp->open = ans; hp->st = "STREAMING"; hp->turn_at = mono_ms(); hp->streaming_said = true;
        ask_used(hp->model);
        J r = J::obj(); r.set("answer", ans); r.set("turn", an.turn);
        c->reply(id, r);
        ask_state(*hp, ans, "STREAMING");
        J o = J::obj(); o.set("op", "continue"); o.set("max_words", mw);
        head_put(*hp, o);
        LOG.line("ASK", hp->c->name + ": its stopped answer continued (at most " + std::to_string((long long)mw) + " words)");
        return;
    }
    if (leave_pending()) { J d = J::obj(); d.set("why", "moving"); c->error(id, "not_ready", "err.not_ready", d); return; }   // 96.5 (IJ-I2): before any file is opened
    if (!has_identity()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return; }   // 94.4
    if (!ensure_history_key()) { c->error(id, "not_available", "err.history_key"); return; }
    string conv = a.str("conv");
    unsigned char cid[16];
    std::vector<J> recs;
    J meta = J::obj();
    if (!(op == "ask.quote" && conv.empty())) {   // section 53: a quote with no conversation yet (a new one's view)
        Got g = open_conv(conv, cid, recs);
        if (g == Got::NO_KEY) { c->error(id, "not_available", "err.history_key"); return; }
        if (g != Got::OK) { c->error(id, "not_found", "err.no_conv"); return; }
        conv_settle(conv, recs);   // section 59 (AF-E2): an answer a stop cut, closed before the next turn follows it
        meta = conv_meta(recs);   // sorts the records
    }
    string model = a.get("model") && a.get("model")->is_str() ? a.str("model") : meta.str("model");
    if (op == "ask.quote" && !model.empty()) g_want_quoted[model] = mono_ms() + scaled(600);   // section 72 (CS-E3): its blocks wanted now
    string reach = a.get("reach") && a.get("reach")->is_str() ? a.str("reach") : meta.str("reach", "mine");
    if (reach.empty()) reach = "mine";
    std::map<string, const J*> by; std::map<string, string> text_of; string newest;
    conv_answers(recs, by, text_of, newest);
    string parent = a.get("parent") && a.get("parent")->is_str() ? a.str("parent") : newest;
    string eff = parent;   // the answer the head's conversation ends at: one that failed with no word told adds nothing
    for (int guard = 0; !eff.empty() && guard < 100000 && by.count(eff) && by[eff]->str("t") == "answer" && text_of[eff].empty(); guard++) {
        string tp = by[eff]->str("parent");
        eff = by.count(tp) ? by[tp]->str("parent") : "";
    }
    string sent;
    bool text_ok = ask_sent(a, sent);
    AskPlan p;
    bool ok = ask_plan(model, reach, p);
    if (ok) { double nl = 0; if (net_refuses(p.choose, net_state_of(model, nl))) { ok = false; p.why = "netoff"; } }   // section 160 (P149; MS-I2, MS-I3): refused at once, before a record or a head
    AskHead* mine = nullptr; bool busy_here = false, busy_other = false;
    for (auto& h : g_heads) {
        bool busy = !h->open.empty() || !h->pending.empty();
        if (h->conv == conv && h->st != "CLOSING") { mine = h.get(); busy_here = busy; }
        else if (busy && h->st != "CLOSING") busy_other = true;
    }
    double used = 0, limit = p.positions;
    if (!eff.empty() && by.count(eff)) { const J* pp = by[eff]->get("positions"); if (pp && pp->is_obj()) { used = pp->num("used", 0); if (pp->num("limit", 0) > 0) limit = pp->num("limit", 0); } }
    if (mine && mine->last == eff && mine->limit > 0) { used = mine->used; limit = mine->limit; }
    if (op == "ask.quote") {
        if (!text_ok) { c->error(id, "bad_request", "err.bad_request"); return; }
        string why = !ok ? p.why : (busy_here || busy_other) ? "busy" : (limit > 0 && used >= limit) ? "positions" : "";
        unsigned char q[16];
        if (!random_bytes(q, sizeof q)) { c->error(id, "internal", "err.internal"); return; }
        string qid = hex(q, sizeof q);
        AskQuote aq; aq.conv = conv; aq.hash = sha256_hex(sent); aq.at = mono_ms(); g_quotes[qid] = aq;
        J r = J::obj();
        r.set("quote", qid); r.set("free", true); r.set("credits", 0); r.set("cap", 0); r.set("fits", why.empty());
        r.set("positions", ask_positions(used, limit));
        r.set("loads", ok && p.loads > 0);   // section 56: this computer's members start first
        if (!why.empty()) r.set("why", why);
        c->reply(id, r);
        return;
    }
    if (op != "ask.send") { c->error(id, "bad_request", "err.bad_request"); return; }
    J bad = J::obj();
    auto qi = g_quotes.find(a.str("quote"));
    if (!text_ok) bad.set("why", "text");
    else if (!parent.empty() && (!by.count(parent) || by[parent]->str("t") != "answer")) bad.set("why", "parent");
    else if (qi == g_quotes.end() || qi->second.conv != conv || qi->second.hash != sha256_hex(sent) || mono_ms() - qi->second.at > 600000) bad.set("why", "quote");
    if (bad.get("why")) { c->error(id, "bad_request", "err.bad_request", bad); return; }
    g_quotes.erase(qi);   // used once
    if (busy_here || busy_other) { c->error(id, "busy", "err.busy"); return; }
    if (!ok) { J d = J::obj(); d.set("why", p.why); c->error(id, "not_available", "err.not_available", d); return; }
    // the turn's record first; then its head
    J tr = J::obj(); tr.set("t", "turn"); tr.set("parent", parent); tr.set("text", a.str("text"));
    tr.set("attachments", a.get("attachments") ? *a.get("attachments") : J::arr()); tr.set("model", model); tr.set("reach", reach);
    int we = conv_write(conv, tr, false);
    if (we) { c->error(id, we == 1 ? "not_available" : "internal", we == 1 ? "err.history_key" : "err.history_write"); return; }
    string aid = dnh::rec_id();
    ask_used(model);   // section 56: the asking model now; its members stay 600 s after this turn at least
    for (auto& h : g_heads) if (h.get() != mine && h->st == "WAITING") head_close(*h, "a turn in another conversation");   // AS-I2
    bool reuse = mine && mine->st == "WAITING" && mine->model == model && mine->last == eff && mine->c && mine->c->proc.running() && p.loads == 0;
    if (mine && !reuse) { head_close(*mine, "its turn follows another answer"); mine = nullptr; }
    J r = J::obj(); r.set("answer", aid); r.set("turn", tr.str("id"));
    c->reply(id, r);
    AskHead* h = mine;
    if (!h) {
        Child* ch = profile_child("head-serve");
        auto nh = std::make_unique<AskHead>();
        nh->n = ++g_head_n; nh->conv = conv; nh->model = model; nh->reach = reach; nh->tail = p.tail;
        nh->project = meta.str("project"); nh->system = pj_system_of(nh->project);   // section 65 (PJ-I1): as stored now
        nh->limit = p.positions;   // the catalogue's until the head's `ready` says its own (9.5: never assumed)
        nh->status = dnos::join(P.run, W("head-" + std::to_string(nh->n) + ".status"));
        h = nh.get();
        g_heads.push_back(std::move(nh));
        if (ch) { ch->name = "head-" + std::to_string(h->n); h->c = ch; }
    }
    h->who = c; h->sub = id.n; h->streaming_said = false;
    h->turns++; h->by_turn[h->turns] = aid; h->open = aid; h->turn_at = mono_ms();
    AskAnswer an; an.id = aid; an.turn = tr.str("id"); an.model = model; h->ans[aid] = an;
    J turn = J::obj(); turn.set("op", "turn"); turn.set("text", sent);
    h->pending = dn::dump(turn) + "\n";   // sent at the head's `ready` (or now, to a head that waits)
    if (reuse) {
        ask_state(*h, aid, "CHOOSING");
        head_send_turn(*h);
        LOG.line("ASK", h->c->name + ": a turn (" + std::to_string((long long)sent.size()) + " bytes) to the conversation's head");
        return;
    }
    h->resume = eff.empty() ? J() : ask_resume(recs, eff);
    bool other = false;   // section 60 (HO-E1): another head still ending (closed, its process not yet gone)
    for (auto& x : g_heads) if (x.get() != h && x->c && x->c->proc.running()) other = true;
    if (p.loads > 0 || other) {   // section 56 (LA-E4) and 60: heads_look starts the head once its members are ready and no other head runs
        h->st = "MEMBERS";
        h->loading = p.loads > 0;
        double wait_s = std::max(p.loads > 0 ? p.load_s + 60 : 0.0, (h->c ? h->c->stop_wait_s : 10.0) + 30);
        h->load_by = mono_ms() + scaled(wait_s);
        ask_state(*h, aid, h->loading ? "LOADING" : "CHOOSING");
        LOG.line("ASK", "head-" + std::to_string(h->n) + ": waits for " + (p.loads > 0 ? std::to_string(p.loads) + " of this computer's members to load" : string("")) +
                 (p.loads > 0 && other ? " and " : "") + (other ? string("another head's end") : string("")) + " (at most " + std::to_string((long long)wait_s) + " s; sections 56 and 60)");
        return;
    }
    ask_state(*h, aid, "CHOOSING");
    head_start(*h, p);
}
