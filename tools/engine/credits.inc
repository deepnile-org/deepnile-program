// ---- section 138 (round P140): Credits, the engine's half: credits.get, credits.history, credits.send (a draft, then
// the draft sent) and credits.watch, against a ledger SOURCE (CrLedger: the few questions the ops ask of a ledger).
//
// A NAMED STAND-IN (138.1): the network's ledger of credits (docs/economy-protocol-spec.md; open item G.30) is not
// built. The source has one implementation, CrFile: a JSON file a test scripts, named by --credits-source (refused
// without --test). On an install there is no source: g_cr stays empty, hello lists no credits op, each answers
// unknown_op. This file is not the design of the ledger's client; that client replaces CrFile behind CrLedger.
//
// Every figure is a whole number of thousandths of a credit (138.2). Included by dn_engine.cpp after recnew.inc; every
// function is called with g_mu held. CRD-I7: no id and no amount of this file reaches the log, a report or the
// diagnostics file; a log line here says what happened and why in fixed words alone.

struct CrRow { double t = 0, credits = 0, until = 0; string kind, state, peer; bool peak = false; };
struct CrBal {
    double confirmed = 0, staked = 0, proof_age_s = 0;
    bool proven = false;
    std::vector<std::pair<double, double>> confirming;   // (the time it can be sent, the credits)
};

// what the ops ask of a ledger, and all they ask (138.3)
struct CrLedger {
    virtual ~CrLedger() {}
    virtual bool balance(CrBal& b) = 0;                                                                    // false: not reachable now
    virtual bool history(double before, int limit, std::vector<CrRow>& rows, bool& more, double& next) = 0;   // newest first; false: not reachable
    virtual int knows(const string& id) = 0;                                                               // 1 yes, 0 no, -1 not reachable
    virtual const char* send(const string& to, double credits, CrRow& made) = 0;                           // nullptr: taken; else "ledger" | "over" | "to"
    virtual string mark() = 0;                                                                             // changes when anything of this owner's changed
};

// ---- the owner's public id (138.2): 18 bytes of a hash of the owner's public key, then 2 check bytes; 40 hex. The
// only code that knows the form. Chosen in round P140; the ledger's design (G.30) fixes the real one.
static bool cr_hex(const string& s, size_t n) {
    if (s.size() != n) return false;
    for (char ch : s) if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) return false;
    return true;
}
static string cr_id_check(const unsigned char body[18]) {
    string b = "DeepNile owner id check"; b.append((const char*)body, 18);
    string k = dnos::sha256(b);
    return hex((const unsigned char*)k.data(), 2);
}
static string cr_id_make(const unsigned char pub[32]) {
    string a = "DeepNile owner id 1"; a.append((const char*)pub, 32);
    string h = dnos::sha256(a);
    return hex((const unsigned char*)h.data(), 18) + cr_id_check((const unsigned char*)h.data());
}
static bool cr_id_ok(const string& id) {
    if (!cr_hex(id, 40)) return false;
    unsigned char body[18];
    for (int i = 0; i < 18; i++) {
        auto v = [](char ch) { return ch <= '9' ? ch - '0' : ch - 'a' + 10; };
        body[i] = (unsigned char)(v(id[(size_t)i * 2]) * 16 + v(id[(size_t)i * 2 + 1]));
    }
    return id.compare(36, 4, cr_id_check(body)) == 0;
}
// a figure a person may send: a whole number of thousandths, one at least
static bool cr_whole(double n) { return n >= 1 && n <= 9e15 && n == std::floor(n); }
static bool cr_kind(const string& k) {
    return k == "earned" || k == "spent" || k == "sent" || k == "received" || k == "welcome" || k == "held" || k == "returned";
}
// the engine's --selftest line (138.8); nullptr: every case holds
static const char* cr_selftest_fail() {
    unsigned char pub[32], other[32];
    for (int i = 0; i < 32; i++) { pub[i] = (unsigned char)i; other[i] = (unsigned char)(i + 1); }
    string id = cr_id_make(pub);
    if (id.size() != 40 || !cr_id_ok(id)) return "an id made from a key does not check";
    if (cr_id_make(other) == id) return "two keys gave one id";
    string bad = id; bad[5] = bad[5] == '0' ? '1' : '0';
    if (cr_id_ok(bad)) return "a changed character still checks";
    string swapped = id; std::swap(swapped[10], swapped[11]);
    if (swapped != id && cr_id_ok(swapped)) return "two swapped characters still check";
    string cap = id; for (auto& ch : cap) if (ch >= 'a' && ch <= 'f') { ch = (char)(ch - 32); break; }
    if (cap != id && cr_id_ok(cap)) return "a capital is taken";
    if (cr_id_ok(id.substr(0, 39)) || cr_id_ok(id + "0") || cr_id_ok("")) return "an id of another length is taken";
    if (!cr_whole(1) || !cr_whole(54000) || cr_whole(0) || cr_whole(-1000) || cr_whole(0.5) || cr_whole(1000.25) || cr_whole(1e16)) return "an amount's rule";
    if (!cr_kind("earned") || !cr_kind("returned") || cr_kind("exam") || cr_kind("")) return "a row's kinds";
    return nullptr;
}

// ---- the test's source (138.3): the file is read whole at each question; a send it takes is kept for the run and
// written as one line to FILE.sent (the stand-in ledger's own record of what it was asked)
struct CrFile : CrLedger {
    Path file;
    std::vector<CrRow> sent;     // this run's sends, the oldest first
    double out = 0;              // their sum

    bool read(J& j) {
        string text;
        if (!read_file(file, text, 1u << 20) || !dn::parse(text, j) || !j.is_obj()) return false;
        return j.flag("reachable", true);
    }
    static bool fig(double n) { return n >= 0 && n <= 9e15 && n == std::floor(n); }
    bool balance(CrBal& b) override {
        J j;
        if (!read(j)) return false;
        b = CrBal();
        b.confirmed = j.num("confirmed", -1); b.staked = j.num("staked", 0);
        if (!fig(b.confirmed) || !fig(b.staked)) return false;
        b.confirmed = std::max(0.0, b.confirmed - out);
        b.proven = j.flag("proven", false); b.proof_age_s = std::max(0.0, j.num("proof_age_s", 0));
        if (const J* cj = j.get("confirming")) if (cj->is_arr())
            for (auto& x : cj->a) if (x.is_obj() && cr_whole(x.num("credits", 0)) && x.num("until", 0) > 0) b.confirming.push_back({x.num("until", 0), x.num("credits", 0)});
        return true;
    }
    bool history(double before, int limit, std::vector<CrRow>& rows, bool& more, double& next) override {
        J j;
        if (!read(j)) return false;
        std::vector<CrRow> all(sent.rbegin(), sent.rend());
        if (const J* hj = j.get("history")) if (hj->is_arr())
            for (auto& x : hj->a) {
                CrRow r;
                if (x.is_obj()) {   // the seven names and no other: whatever else the row holds stays here
                    r.t = x.num("t", 0); r.kind = x.str("kind"); r.credits = x.num("credits", 0); r.state = x.str("state", "confirmed");
                    r.until = x.num("until", 0); r.peer = x.str("peer"); r.peak = x.flag("peak", false);
                }
                all.push_back(r);
            }
        // a row's rank counts from the oldest (0), so a row that arrives between two asks moves no mark
        double total = (double)all.size();
        size_t i = before < 0 || before >= total ? 0 : (size_t)(total - before);
        rows.clear(); next = total - (double)i;
        for (; i < all.size() && (int)rows.size() < limit; i++) { rows.push_back(all[i]); next = total - 1 - (double)i; }
        more = next > 0 && !rows.empty();
        return true;
    }
    int knows(const string& id) override {
        J j;
        if (!read(j)) return -1;
        if (const J* uj = j.get("unknown")) if (uj->is_arr()) for (auto& x : uj->a) if (x.is_str() && x.s == id) return 0;
        return 1;
    }
    const char* send(const string& to, double credits, CrRow& made) override {
        J j;
        if (!read(j)) return "ledger";
        string forced = j.str("send", "ok");
        if (forced == "ledger") return "ledger";
        if (forced == "over") return "over";
        if (const J* uj = j.get("unknown")) if (uj->is_arr()) for (auto& x : uj->a) if (x.is_str() && x.s == to) return "to";
        double have = j.num("confirmed", -1);
        if (!fig(have) || credits > have - out) return "over";
        made = CrRow(); made.t = std::floor(unix_now()); made.kind = "sent"; made.credits = credits; made.state = "confirmed"; made.peer = to;
        sent.push_back(made); out += credits;
        Path rec = W(U(file) + ".sent");
        string was; read_file(rec, was, 1u << 20);
        J l = J::obj(); l.set("to", to); l.set("credits", credits);
        write_atomic(rec, was + dn::dump(l) + "\n");
        return nullptr;
    }
    string mark() override {
        string text;
        if (!read_file(file, text, 1u << 20)) return "-";
        return dnos::sha256_hex(text) + ":" + std::to_string(sent.size());
    }
};

static std::unique_ptr<CrLedger> g_cr;       // the source; empty on every install (138.1, CRD-I8)
static const char* CR_OPS[] = {"credits.get", "credits.history", "credits.send", "credits.watch"};
static bool cr_on() { return (bool)g_cr; }
static bool cr_is_op(const string& op) { for (auto o : CR_OPS) if (op == o) return true; return false; }
// --credits-source FILE (a test only: main refuses it without --test)
static void cr_start(const Path& file) { auto f = std::make_unique<CrFile>(); f->file = file; g_cr = std::move(f); }

// the draft (138.4): one use, dies after its life, only the last one lives (CRD-I10)
// a draft's life (138.4): 300 s since P142 (60 before): a person compares forty characters with what he was sent, and a
// screen reader reads them out, before the press
static const int CR_DRAFT_LIFE_S = 300;
struct CrDraft { string name, to; double credits = 0; uint64_t until = 0; bool live = false; };
static CrDraft g_cr_draft;
static CrBal g_cr_last;                      // the last reading of this run, for a source that cannot be reached
static bool g_cr_have = false;
static double g_cr_as_of = 0;
static string g_cr_mark;
static bool g_cr_mark_known = false, g_cr_said_rows = false;
static uint64_t g_cr_next = 0;

static void cr_draft_end() {
    if (!g_cr_draft.to.empty()) dnos::wipe(&g_cr_draft.to[0], g_cr_draft.to.size());
    g_cr_draft = CrDraft();
}
// this owner's public key, from the OWNREC this computer holds (the home's own, or a joined computer's second line)
static string cr_own_id() {
    string hexs;
    if (owner_exists()) { if (!read_file(keyp(DN_T("owner.key.ownrec")), hexs, 4096)) return ""; }
    else if (g_joined) {
        string raw;
        if (!read_file(keyp(DN_T("device.key.owner")), raw, 8192)) return "";
        size_t nl = raw.find('\n');
        if (nl == string::npos) return "";
        hexs = raw.substr(nl + 1);
    } else return "";
    if (hexs.size() < (5 + 32) * 2) return "";
    unsigned char pub[32];
    for (int i = 0; i < 32; i++) {
        int v[2];
        for (int k = 0; k < 2; k++) {
            char ch = hexs[(size_t)(5 + i) * 2 + (size_t)k];
            v[k] = ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 : -1;
            if (v[k] < 0) return "";
        }
        pub[i] = (unsigned char)(v[0] * 16 + v[1]);
    }
    return cr_id_make(pub);
}
static bool cr_watched() {
    std::vector<std::shared_ptr<Client>> cs = g_clients;
    for (auto& c : cs) { std::lock_guard<std::mutex> cg(c->mu); for (auto& s : c->subs) if (s.second == "credits") return true; }
    return false;
}
// CRD-I12: the event says that something changed and nothing else; the page asks again
static void cr_notify() {
    J d = J::obj(); d.set("what", "changed");
    std::vector<std::shared_ptr<Client>> cs = g_clients;
    for (auto& c : cs) {
        std::vector<double> subs;
        { std::lock_guard<std::mutex> cg(c->mu); for (auto& s : c->subs) if (s.second == "credits") subs.push_back(s.first); }
        for (double s : subs) c->event(s, "credits", d);
    }
}
// each supervisor turn: a draft past its life ends; while a page watches, the source's mark is looked at once a second
static void cr_look() {
    if (!g_cr) return;
    uint64_t now = mono_ms();
    if (g_cr_draft.live && now >= g_cr_draft.until) { cr_draft_end(); LOG.line("CREDITS", "a draft ran out unsent"); }
    if (!cr_watched()) { g_cr_mark_known = false; return; }
    if (now < g_cr_next) return;
    g_cr_next = now + scaled(1);
    string m = g_cr->mark();
    if (g_cr_mark_known && m != g_cr_mark) cr_notify();
    g_cr_mark = m; g_cr_mark_known = true;
}

static J cr_row_obj(const CrRow& r) {
    J o = J::obj();
    o.set("t", r.t); o.set("kind", r.kind); o.set("credits", r.credits); o.set("state", r.state);
    if (r.state == "confirming") o.set("until", r.until);
    if (!r.peer.empty()) o.set("peer", r.peer);
    if (r.peak) o.set("peak", true);
    return o;
}
static J cr_get_obj() {
    J r = J::obj();
    CrBal b;
    bool fresh = g_cr->balance(b);
    if (fresh) { g_cr_last = b; g_cr_have = true; g_cr_as_of = unix_now(); }
    else if (g_cr_have) b = g_cr_last;
    bool have = fresh || g_cr_have;
    std::stable_sort(b.confirming.begin(), b.confirming.end());   // the earliest first
    double total = 0;
    J list = J::arr();
    for (size_t i = 0; i < b.confirming.size(); i++) {
        total += b.confirming[i].second;
        if (i < 64) { J o = J::obj(); o.set("credits", b.confirming[i].second); o.set("until", b.confirming[i].first); list.push(o); }
    }
    r.set("confirmed", have ? J(b.confirmed) : J());
    r.set("confirming", list);
    r.set("confirming_total", have ? J(total) : J());
    r.set("staked", have ? J(b.staked) : J());
    r.set("proven", have && b.proven);
    r.set("proof_age_s", have && b.proven ? J(std::floor(b.proof_age_s + (fresh ? 0.0 : std::max(0.0, unix_now() - g_cr_as_of)))) : J());   // P-I30
    string id = cr_own_id();
    r.set("id", id.empty() ? J() : J(id));
    r.set("home", owner_exists());
    r.set("as_of", have ? J(std::floor(g_cr_as_of)) : J());
    r.set("stale", !fresh);
    return r;
}

// the ops (138.4); true when op was one of them (answered)
static bool cr_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a) {
    if (!g_cr || !cr_is_op(op)) return false;
    auto refuse = [&](const char* code, const char* why, const J* more = nullptr) {
        J d = more ? *more : J::obj();
        if (why) d.set("why", why);
        c->error(id, code, string("err.") + code, d);
    };
    if (!devs_paired()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return true; }
    if (op == "credits.watch") {
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "credits"; }
        c->reply(id, J::obj());
        return true;
    }
    if (op == "credits.get") { c->reply(id, cr_get_obj()); return true; }
    if (op == "credits.history") {
        double limit = 20, before = -1;
        if (const J* lj = a.get("limit")) {
            if (!lj->is_num() || lj->n < 1 || lj->n != std::floor(lj->n)) { refuse("bad_request", "limit"); return true; }
            limit = std::min(50.0, lj->n);
        }
        if (const J* bj = a.get("before")) if (!bj->is_null()) {
            if (!bj->is_num() || bj->n < 0 || bj->n > 1e12 || bj->n != std::floor(bj->n)) { refuse("bad_request", "before"); return true; }
            before = bj->n;
        }
        std::vector<CrRow> rows; bool more = false; double next = 0;
        if (!g_cr->history(before, (int)limit, rows, more, next)) { refuse("not_available", "ledger"); return true; }
        // each row built again from its seven names; an earned or spent row is its day's total (P-I31, CRD-I3)
        std::vector<CrRow> clean; int skipped = 0;
        for (auto& got : rows) {
            CrRow r = got;
            bool ing = r.state == "confirming";
            if (!cr_kind(r.kind) || !cr_whole(r.credits) || r.t <= 0 || (!ing && r.state != "confirmed") || (ing && r.until <= 0)) { skipped++; continue; }
            bool day = r.kind == "earned" || r.kind == "spent";
            r.t = day ? std::floor(r.t / 86400.0) * 86400.0 : std::floor(r.t);
            if (!ing) r.until = 0; else r.until = std::floor(r.until);
            if ((r.kind != "sent" && r.kind != "received") || !cr_id_ok(r.peer)) r.peer.clear();
            if (r.kind != "earned") r.peak = false;
            if (day && !clean.empty()) {
                CrRow& p = clean.back();
                if (p.kind == r.kind && p.t == r.t && p.state == r.state) { p.credits += r.credits; p.peak = p.peak || r.peak; p.until = std::max(p.until, r.until); continue; }
            }
            clean.push_back(r);
        }
        if (skipped && !g_cr_said_rows) { g_cr_said_rows = true; LOG.line("CREDITS", std::to_string(skipped) + " row(s) of the history skipped: another form"); }
        J items = J::arr();
        for (auto& r : clean) items.push(cr_row_obj(r));
        J rr = J::obj(); rr.set("items", items); rr.set("more", more); rr.set("next", more ? J(next) : J());
        c->reply(id, rr);
        return true;
    }
    // credits.send: the home alone drafts and sends (CRD-I5): only the computer that holds the owner key can sign
    if (!owner_exists()) { refuse("not_available", "not_home"); return true; }
    auto over = [&]() { CrBal b; J more = J::obj(); if (g_cr->balance(b)) more.set("confirmed", b.confirmed); refuse("no_credits", "over", &more); };
    if (const J* dj = a.get("draft")) {   // the second step: the draft shown is sent, once (CRD-I4, CRD-I10)
        if (!dj->is_str() || !g_cr_draft.live || dj->s != g_cr_draft.name || mono_ms() >= g_cr_draft.until) {
            LOG.line("CREDITS", "a send was refused: the draft is spent, replaced or past its life");
            refuse("not_found", "draft");
            return true;
        }
        string to = g_cr_draft.to; double n = g_cr_draft.credits;
        cr_draft_end();
        CrRow made;
        const char* why = g_cr->send(to, n, made);
        if (!to.empty()) dnos::wipe(&to[0], to.size());
        if (why) {
            LOG.line("CREDITS", string("the source refused a send: ") + why);
            if (!strcmp(why, "over")) over();
            else if (!strcmp(why, "to")) refuse("not_found", "to");
            else refuse("not_available", "ledger");
            return true;
        }
        LOG.line("CREDITS", "a draft was sent");
        g_cr_mark = g_cr->mark();   // the look does not say this change a second time
        cr_notify();
        J rr = J::obj(); rr.set("sent", true); rr.set("item", cr_row_obj(made));
        c->reply(id, rr);
        return true;
    }
    // the first step: a draft; nothing is sent
    const J* tj = a.get("to"); const J* nj = a.get("credits");
    if (!tj || !tj->is_str() || !cr_id_ok(tj->s)) { LOG.line("CREDITS", "a send was refused: the id does not check"); refuse("bad_request", "id"); return true; }
    if (tj->s == cr_own_id()) { LOG.line("CREDITS", "a send was refused: the owner's own id"); refuse("bad_request", "own"); return true; }
    if (!nj || !nj->is_num() || !cr_whole(nj->n)) { LOG.line("CREDITS", "a send was refused: the amount's form"); refuse("bad_request", "amount"); return true; }
    CrBal b;
    if (!g_cr->balance(b)) { LOG.line("CREDITS", "a send was refused: the source cannot be reached"); refuse("not_available", "ledger"); return true; }
    if (nj->n > b.confirmed) {   // CRD-I11: credits being confirmed are never counted
        LOG.line("CREDITS", "a send was refused: more than the confirmed credits");
        J more = J::obj(); more.set("confirmed", b.confirmed);
        refuse("no_credits", "over", &more);
        return true;
    }
    int known = g_cr->knows(tj->s);
    if (known < 0) { LOG.line("CREDITS", "a send was refused: the source cannot be reached"); refuse("not_available", "ledger"); return true; }
    if (known == 0) { LOG.line("CREDITS", "a send was refused: the source does not know the id"); refuse("not_found", "to"); return true; }
    unsigned char rnd[8];
    if (!random_bytes(rnd, sizeof rnd)) { refuse("not_available", "no random source"); return true; }
    cr_draft_end();   // only the last draft lives
    g_cr_draft.name = hex(rnd, sizeof rnd); g_cr_draft.to = tj->s; g_cr_draft.credits = nj->n;
    g_cr_draft.until = mono_ms() + scaled(CR_DRAFT_LIFE_S); g_cr_draft.live = true;
    LOG.line("CREDITS", "a draft was made");
    J rr = J::obj();
    rr.set("draft", g_cr_draft.name); rr.set("to", g_cr_draft.to); rr.set("credits", g_cr_draft.credits);
    rr.set("left", b.confirmed - nj->n); rr.set("life_s", (double)scaled(CR_DRAFT_LIFE_S) / 1000.0);
    c->reply(id, rr);
    return true;
}
