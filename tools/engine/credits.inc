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

//
// ---- 138.11 (round P144): THE NODE IS THE SOURCE when it has a path to the ledger (economy-protocol-spec 14 and 15;
// mt-node v9.8s: `dir pay status | ask | address | send | sends | history` and the event `pay`). CrFile stays for a
// test's scripted ledger, behind --test --credits-source alone; when it is given the node is not asked. The node's
// half is the crn_ functions below: they do not go through CrLedger (a question to the node is never waited for under
// the engine's lock; the ops answer from the last reading). The engine signs nothing and computes no address check:
// the owner key and the ledger's domain texts stay in the node (CRD-I13, CRD-I19).

struct CrRow { double t = 0, credits = 0, until = 0; string kind, state, peer, why; bool peak = false;
               string of;          // section 170 (P151): a `helped` day's one kind of work (passing | files | finding), "" when not said or mixed
               double left = -1; };   // section 170: a `madeup` entry: thousandths still below zero after it; -1 not said
// section 148 (P146): a row of the owner's view of a check of his computer's work (economy-protocol-spec 9.11's record,
// in the page's words: kind "out" is its level 3, "amount" its level 4; state held | returned | released)
struct CrPen { string device, kind, state; double credits = 0, until = 0, ended = 0; };   // ended (155.1, P148): the day a row that is not held ended, 0 when its source does not say
struct CrBal {
    double confirmed = 0, staked = 0, proof_age_s = 0;
    bool proven = false;
    std::vector<std::pair<double, double>> confirming;   // (the time it can be sent, the credits)
    double withheld = 0;             // 148.2: thousandths set aside
    string hold = "none";            // none | held | move (138.11's)
    std::vector<CrPen> pens;         // 148.3: the stand-in's rows; the node has no line for them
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
    return k == "earned" || k == "spent" || k == "sent" || k == "received" || k == "welcome" || k == "held" || k == "returned"
        || k == "aside" || k == "back" || k == "gone" || k == "part"    // 154.5 (P148): a second look's four rows; `held` and `returned` are the guarantee's
        || k == "refund" || k == "helped" || k == "madeup";             // 165.2 (P150): given back by the network, earned for the other kinds of work, a repayment
}
// 148.3: a row built again from its closed fields; false: another form (left out, PV-I1)
static bool cr_pen_clean(const J& x, CrPen& p) {
    if (!x.is_obj()) return false;
    p = CrPen();
    p.kind = x.str("kind"); p.state = x.str("state");
    if (p.kind != "out" && p.kind != "amount") return false;
    if (p.state != "held" && p.state != "returned" && p.state != "released") return false;
    const J* dj = x.get("device");
    if (dj && !dj->is_null()) { if (!dj->is_str() || !cr_hex(dj->s, 16)) return false; p.device = dj->s; }
    p.until = std::floor(x.num("until", 0));
    if (p.until <= 0 || p.until > 4102444800.0) return false;
    p.credits = x.num("credits", 0);
    if (p.kind == "out") { if (p.credits != 0) return false; }
    else if (!cr_whole(p.credits)) return false;
    { const double en = std::floor(x.num("ended", 0)); if (en > 0 && en <= 4102444800.0 && p.state != "held") p.ended = en; }   // 155.1: an ended row's own day, when said
    return true;
}
static J cr_pen_obj(const CrPen& p, const string& name) {
    J o = J::obj();
    o.set("device", p.device.empty() ? J() : J(p.device)); o.set("name", name.empty() ? J() : J(name));
    o.set("kind", p.kind); o.set("state", p.state); o.set("credits", p.credits); o.set("until", p.until);
    if (p.ended > 0) o.set("ended", p.ended);   // 155.1
    return o;
}
// the hold a source's reading means when it names none: held while an amount is set aside or a row is open
static string cr_hold_of(const string& said, double withheld, const std::vector<CrPen>& pens) {
    if (said == "held" || said == "move") return said;
    if (withheld > 0) return "held";
    for (auto& p : pens) if (p.state == "held") return "held";
    return "none";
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
        // section 148 (P146): the amount set aside and the rows of a check, as a test scripts them
        b.withheld = j.num("withheld", 0);
        if (!fig(b.withheld)) b.withheld = 0;
        if (const J* pj = j.get("penalties")) if (pj->is_arr())
            for (auto& x : pj->a) { CrPen p; if (b.pens.size() < 16 && cr_pen_clean(x, p)) b.pens.push_back(p); }
        b.hold = cr_hold_of(j.str("hold"), b.withheld, b.pens);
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
                    r.of = x.str("of"); r.left = x.num("left", -1);   // section 170 (P151): two more names, for a page's case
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
static const char* CR_OPS[] = {"credits.get", "credits.history", "credits.send", "credits.watch", "credits.link"};   // credits.link: section 142 (P145)
static bool g_crn_on = false;                // 138.11: the node answered `dir pay status` as a node with a pay path
static bool cr_on() { return (bool)g_cr || g_crn_on; }
static void crn_look();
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
    uint64_t now = mono_ms();
    if (g_cr_draft.live && now >= g_cr_draft.until) { cr_draft_end(); LOG.line("CREDITS", "a draft ran out unsent"); }
    if (!g_cr) { crn_look(); return; }   // 138.11: the node's reading, its events' follow-up, the history's pages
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
    if (!r.why.empty()) o.set("why", r.why);   // 138.11: a transfer that was not sent, by one word of the engine's
    if (r.peak) o.set("peak", true);
    if (r.kind == "helped" && (r.of == "passing" || r.of == "files" || r.of == "finding")) o.set("of", r.of);   // 170.2 (HK-I2)
    if (r.kind == "madeup" && r.left >= 0 && std::floor(r.left) == r.left) o.set("left", r.left);                // 170.2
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
    { string l = dnlink::credits_make(id); r.set("link", l.empty() ? J() : J(l)); }   // 142.2: the address written as a link
    r.set("home", owner_exists());
    r.set("as_of", have ? J(std::floor(g_cr_as_of)) : J());
    r.set("stale", !fresh);
    // section 148 (P146): what is set aside, the hold, and the rows of a check with each computer's name in My computers
    r.set("withheld", have ? J(b.withheld) : J());
    r.set("hold", have ? b.hold : string("none"));
    J pens = J::arr();
    if (have) for (auto& p : b.pens) {
        string name;
        if (!p.device.empty()) for (auto& d : g_devs) if (d.key.compare(0, 16, p.device) == 0) name = d.name;
        pens.push(cr_pen_obj(p, name));
    }
    r.set("penalties", pens);
    return r;
}
// 148.3, 154.4: My computers' row says a check is open for that computer (device.list's "check"), and until when it is
// kept out ("out_until"). The rows are the test's file's, or the node's of the last reading (crn_pens_of, below)
static bool crn_pens_of(std::vector<CrPen>& out, double& kept_out_until);
static bool cr_pens_now(std::vector<CrPen>& out, double& kept_out_until) {
    kept_out_until = 0;
    if (!g_cr) return crn_pens_of(out, kept_out_until);
    CrBal b;
    if (!g_cr->balance(b)) { if (!g_cr_have) return false; b = g_cr_last; }
    out = b.pens;
    return true;
}
static bool cr_pen_held(const string& id) {
    if (id.empty()) return false;
    std::vector<CrPen> v; double ko = 0;
    if (!cr_pens_now(v, ko)) return false;
    for (auto& p : v) if (p.state == "held" && p.device == id) return true;
    return false;
}
// 154.4 (pure): the day until which a computer is kept out, 0 none: its `out` rows that are held, and for this computer
// the node's own word (kept-out), each only while ahead of `now`
static double cr_out_until_of(const std::vector<CrPen>& v, const string& id, bool self, double kept_out_until, double now) {
    double u = self && kept_out_until > now ? kept_out_until : 0;
    if (!id.empty()) for (auto& p : v) if (p.kind == "out" && p.state == "held" && p.device == id && p.until > now) u = std::max(u, p.until);
    return u;
}
static double cr_pen_out_until(const string& id, bool self) {
    std::vector<CrPen> v; double ko = 0;
    if (!cr_pens_now(v, ko)) return 0;
    return cr_out_until_of(v, id, self, ko, unix_now());
}

// ================================================================ 138.11 (P144): the node as the source
// Every figure of the node is millionths of a credit, kept whole (64 bits); the channel's are thousandths, rounded
// down (CRD-I16). CRD-I7: no address and no amount in a log line.
struct CrnPay {
    bool home = false, registered = false;
    string address, hold = "none", path = "none";
    string key;   // 144.1 (P145; 15.6, mt-node v9.8u): ok | none | moving | replaced; empty: a node before it, not known
    uint64_t credits = 0, confirming = 0, held = 0, debt = 0, withheld = 0, sendable = 0, epoch = 0, proven_at = 0, asked_at = 0;
    // section 149.2 (P147; mt-node v9.8w, round 969): the line's four last words. w: the node says them at all (a node
    // before v9.8w says none: reserved and the dated amounts are then not known). record is read and used nowhere
    bool w = false, removed = false;
    uint64_t reserved = 0, conf_rows = 0;
    string record;   // current | birth | none; empty: not known
    // section 154.2 (P148; mt-node v9.8x, round 971): kept-out= and penalties=. x: the node says them at all (an older
    // node says neither: the rows of a check are then not known). kept_out: a day's number, 0 none
    bool x = false;
    uint64_t kept_out = 0, pens = 0;
};
struct CrnSend { string id, to, state; uint64_t amount = 0, time = 0; int code = 0; };
// an entry of the history. until_day (149.4): an earned entry's day of confirmation, 0 none said. CRD-I21: an earned or
// spent entry's other fields (wepoch, channel, ticket, wu, tier, m) are dropped at the reader and kept nowhere
struct CrnE { uint64_t n = 0, time = 0, amount = 0, until_day = 0; string kind, other, id;
              string of; bool has_left = false; uint64_t left = 0; };   // section 170 (P151): pool-work's of= as the page's word; repaid's debt= (millionths)
// 149.3: `dir pay confirming`: the dated amounts (unix seconds, millionths), the earliest first, and the undated rest
struct CrnConf { std::vector<std::pair<uint64_t, uint64_t>> rows; uint64_t rest = 0; };

static bool crn_u64(const string& s, uint64_t& v) {
    if (s.empty() || s.size() > 20) return false;
    v = 0;
    for (char ch : s) {
        if (ch < '0' || ch > '9') return false;
        uint64_t d = (uint64_t)(ch - '0');
        if (v > (UINT64_MAX - d) / 10) return false;
        v = v * 10 + d;
    }
    return true;
}
static std::map<string, string> crn_kv(const string& l, size_t p) {
    std::map<string, string> kv;
    while (p < l.size()) {
        size_t q = l.find(' ', p); if (q == string::npos) q = l.size();
        string w = l.substr(p, q - p); p = q + 1;
        size_t eq = w.find('='); if (eq != string::npos) kv[w.substr(0, eq)] = w.substr(eq + 1);
    }
    return kv;
}
// an answer's lines, without their ends; `ended`: the line `ok` closed it
static std::vector<string> crn_lines(const string& got, bool& ended) {
    std::vector<string> out; ended = false;
    size_t i = 0;
    while (i < got.size() && !ended) {
        size_t e = got.find('\n', i); if (e == string::npos) e = got.size();
        string l = got.substr(i, e - i); i = e + 1;
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.empty()) continue;
        if (l == "ok") { ended = true; continue; }
        out.push_back(l);
    }
    return out;
}
static double crn_th(uint64_t micro) { return (double)(micro / 1000); }   // millionths to thousandths, down
// `dir pay status`. 1: a PAY line read; 0: this node has no pay path (`not on`, `not in this build`, or a node that
// knows no `dir pay`); 2: a path, and no reading in this answer (`this computer has no owner`, a PAY line of another
// form); -1: no answer, or a cut one (nothing is concluded)
static int crn_status(const string& got, CrnPay& p) {
    if (got.empty()) return -1;
    bool ended = false;
    std::vector<string> ls = crn_lines(got, ended);
    if (ls.empty()) return -1;
    const string& l = ls[0];
    if (l.rfind("err pay: not on", 0) == 0 || l.rfind("err pay: not in this build", 0) == 0) return 0;
    if (l.rfind("err pay", 0) == 0) return 2;
    if (l.rfind("PAY ", 0) != 0) return 0;
    if (!ended) return -1;
    std::map<string, string> kv = crn_kv(l, 4);
    CrnPay x;
    if ((kv["home"] != "0" && kv["home"] != "1") || (kv["registered"] != "0" && kv["registered"] != "1")) return 2;
    x.home = kv["home"] == "1"; x.registered = kv["registered"] == "1";
    if (!crn_u64(kv["credits"], x.credits) || !crn_u64(kv["confirming"], x.confirming) || !crn_u64(kv["held"], x.held) || !crn_u64(kv["debt"], x.debt)
        || !crn_u64(kv["withheld"], x.withheld) || !crn_u64(kv["sendable"], x.sendable) || !crn_u64(kv["proven-at"], x.proven_at)) return 2;
    crn_u64(kv["epoch"], x.epoch); crn_u64(kv["asked-at"], x.asked_at);
    x.hold = kv["hold"];
    if (x.hold != "none" && x.hold != "held" && x.hold != "move") x.hold = kv["held-from-sending"] == "1" ? "held" : "none";   // a hold of a later kind still stops a send
    x.path = kv["path"] == "forwarder" || kv["path"] == "direct" ? kv["path"] : string("none");
    x.address = cr_hex(kv["address"], 40) ? kv["address"] : string();
    { const string& k = kv["key"]; x.key = (k == "ok" || k == "none" || k == "moving" || k == "replaced") ? k : string(); }   // a word of a later node reads as not known
    if (kv.count("removed")) {   // 149.1, 149.2: told by the fields the line carries, never by the version's text
        if ((kv["removed"] != "0" && kv["removed"] != "1") || !crn_u64(kv["reserved"], x.reserved) || !crn_u64(kv["conf-rows"], x.conf_rows)) return 2;
        x.w = true; x.removed = kv["removed"] == "1";
        const string& r = kv["record"]; x.record = (r == "current" || r == "birth" || r == "none") ? r : string();
    }
    if (kv.count("penalties")) {   // 154.1, 154.2: v9.8x, told by the field
        if (!crn_u64(kv["penalties"], x.pens)) return 2;
        if (kv.count("kept-out") && (!crn_u64(kv["kept-out"], x.kept_out) || x.kept_out > 47482)) return 2;   // a day's number, the year 2100 at most
        x.x = true;
    }
    p = x;
    return 1;
}
// section 154.3 (P148): the answer of `dir pay penalties`, a PEN line a record. false: not known for this reading (a cut
// answer, a line of another form, a figure that is not digits, `not read yet`, a usage line): PV-I1, PV-I6. A row of a
// later level or state is left out alone; so is an amount under a thousandth of a credit (`tiny` counts those). The
// newest change first, 16 at most. Of a line the engine keeps the computer's id (its key's first 16 hex), the kind, the
// state, the amount, `until` and, for a row that is not held, the day it changed
static bool crn_pens(const string& got, std::vector<CrPen>& out, int* tiny = nullptr) {
    bool ended = false;
    std::vector<string> ls = crn_lines(got, ended);
    if (!ended) return false;
    struct Row { CrPen p; uint64_t changed, applied; };
    std::vector<Row> v;
    int sm = 0;
    for (auto& l : ls) {
        if (l.rfind("PEN ", 0) != 0) return false;
        std::map<string, string> kv = crn_kv(l, 4);
        uint64_t withheld = 0, until = 0, applied = 0, changed = 0;
        if (!crn_u64(kv["withheld"], withheld) || !crn_u64(kv["until"], until) || !crn_u64(kv["applied"], applied) || !crn_u64(kv["changed"], changed)) return false;
        if (until == 0 || until > 4102444800ull) return false;
        const string& dv = kv["device"];
        if (dv != "-" && !cr_hex(dv, 64)) return false;
        const string& lv = kv["level"]; const string& st = kv["state"];
        if (lv.empty() || st.empty()) return false;
        if ((lv != "3" && lv != "4") || (st != "held" && st != "returned" && st != "released")) continue;   // a later node's word: that row alone
        Row r; r.changed = changed; r.applied = applied;
        r.p.device = dv == "-" ? string() : dv.substr(0, 16);
        r.p.kind = lv == "3" ? "out" : "amount"; r.p.state = st;
        r.p.credits = r.p.kind == "out" ? 0.0 : crn_th(withheld);
        r.p.until = (double)until;
        if (st != "held" && changed > 0 && changed <= 47482) r.p.ended = (double)changed * 86400.0;
        if (r.p.kind == "amount" && !cr_whole(r.p.credits)) { sm++; continue; }   // no figure to show: 148.2's own line says what the PAY line says
        v.push_back(r);
    }
    std::stable_sort(v.begin(), v.end(), [](const Row& a, const Row& b) { return a.changed != b.changed ? a.changed > b.changed : a.applied > b.applied; });
    out.clear();
    for (auto& r : v) if (out.size() < 16) out.push_back(r.p);
    if (tiny) *tiny = sm;
    return true;
}
static bool crn_wants_pens(const string& status) { CrnPay p; return crn_status(status, p) == 1 && p.x && !p.removed && p.pens > 0; }
// 149.3: the answer of `dir pay confirming`. false: a cut answer, a line of another form, or a node that does not know
// the question (its usage line): the dated amounts are then not known for this reading (CRD-I23)
static bool crn_conf(const string& got, CrnConf& out) {
    bool ended = false;
    std::vector<string> ls = crn_lines(got, ended);
    if (!ended) return false;
    CrnConf c; bool rest = false;
    for (auto& l : ls) {
        if (l.rfind("CONF ", 0) != 0 || rest) return false;   // the undated line is the last one
        std::map<string, string> kv = crn_kv(l, 5);
        uint64_t until = 0, amount = 0, dayn = 0;
        if (!crn_u64(kv["amount"], amount)) return false;
        if (kv["day"] == "-" && kv["until"] == "-") { c.rest = amount; rest = true; continue; }
        if (!crn_u64(kv["day"], dayn) || !crn_u64(kv["until"], until) || until == 0 || until > 4102444800ull) return false;
        if (c.rows.size() < 64) c.rows.push_back({until, amount});
    }
    std::stable_sort(c.rows.begin(), c.rows.end());
    out = std::move(c);
    return true;
}
// what the PAY line just read asks for next (pure; called off the engine's lock)
static bool crn_wants_conf(const string& status) { CrnPay p; return crn_status(status, p) == 1 && p.w && !p.removed && p.conf_rows > 0; }
static bool crn_says_removed(const string& status) { CrnPay p; return crn_status(status, p) == 1 && p.removed; }
// `dir pay sends`: a line a transfer, the newest last. false: another form or a cut answer
static bool crn_sends(const string& got, std::vector<CrnSend>& out) {
    bool ended = false;
    std::vector<string> ls = crn_lines(got, ended);
    if (!ended) return false;
    std::vector<CrnSend> v;
    for (auto& l : ls) {
        if (l.rfind("SEND ", 0) != 0) return false;
        std::map<string, string> kv = crn_kv(l, 5);
        CrnSend s; uint64_t code = 0;
        s.id = kv["id"]; s.to = kv["to"]; s.state = kv["state"];
        if (!cr_hex(s.id, 64) || !cr_hex(s.to, 40) || !crn_u64(kv["amount"], s.amount) || !crn_u64(kv["time"], s.time)) continue;
        if (s.state != "waiting" && s.state != "registered" && s.state != "applied" && s.state != "dropped" && s.state != "refused" && s.state != "dead") continue;
        if (crn_u64(kv["code"], code) && code < 256) s.code = (int)code;
        if (v.size() < 64) v.push_back(s);
    }
    out = std::move(v);
    return true;
}
// `dir pay history BEFORE LIMIT`. 1: a page (its entries from the newest down, `next` the BEFORE of the page below, 0
// none); 2: `ok asked` (the node asks the ledger: the event says when); 3: one is on its way; 4: `ask the page above
// it first` (the node lost its marks); 0: anything else. 149.4 (P147; mt-node v9.8w): 5: `older activity is no longer
// kept` (every entry below is gone: the history ends here); 6: `removed` (this computer was removed by its owner).
// `floor`: the HIST line's floor= (the first entry the ledger still keeps; 0 when the line says none: an older node)
static int crn_hist(const string& got, std::vector<CrnE>& es, uint64_t& next, uint64_t& epoch, uint64_t* floor = nullptr) {
    bool ended = false;
    std::vector<string> ls = crn_lines(got, ended);
    if (ls.empty()) return 0;
    const string& l = ls[0];
    if (l.rfind("ok asked", 0) == 0) return 2;
    if (l.rfind("err pay history: one is on its way", 0) == 0) return 3;
    if (l.rfind("err pay history: ask the page above it first", 0) == 0) return 4;
    if (l.rfind("err pay history: older activity is no longer kept", 0) == 0) return 5;
    if (l.rfind("err pay history: removed", 0) == 0) return 6;
    if (l.rfind("HIST ", 0) != 0 || !ended) return 0;
    std::map<string, string> hk = crn_kv(l, 5);
    uint64_t count = 0, fl = 0;
    if (!crn_u64(hk["count"], count) || !crn_u64(hk["next"], next) || !crn_u64(hk["epoch"], epoch) || count != ls.size() - 1 || count > 64) return 0;
    if (hk.count("floor") && !crn_u64(hk["floor"], fl)) return 0;
    if (floor) *floor = fl;
    es.clear();
    uint64_t last = 0;
    for (size_t i = 1; i < ls.size(); i++) {
        if (ls[i].rfind("E ", 0) != 0) return 0;
        std::map<string, string> kv = crn_kv(ls[i], 2);
        CrnE e;
        if (!crn_u64(kv["n"], e.n) || !crn_u64(kv["time"], e.time) || !crn_u64(kv["amount"], e.amount) || e.n == 0) return 0;
        if (i > 1 && e.n >= last) return 0;   // from the newest down, each number once
        last = e.n;
        e.kind = kv["kind"]; e.other = cr_hex(kv["other"], 40) ? kv["other"] : string(); e.id = cr_hex(kv["id"], 64) ? kv["id"] : string();
        // 149.4: earned and spent by name (v9.8w) or by 14.6's number (v9.8v). Of their fields the day of confirmation
        // alone is taken; the count's epoch, the channel, the ticket, the work figure, the tier and m stay in this
        // line's text, which is not kept (CRD-I21)
        if (e.kind == "3") e.kind = "earned"; else if (e.kind == "4") e.kind = "spent";
        // 154.5 (P148; mt-node v9.8x): a second look's four kinds by the node's words, each as the page's own kind. The
        // node's `held` is NOT the page's `held` (the guarantee's, 138.4). Their tails (pen, device, level, until,
        // share) stay in this line's text, which is not kept (PV-I7). v9.8w's numbers 6 to 9 stay unknown kinds
        else if (e.kind == "held") e.kind = "aside"; else if (e.kind == "given-back") e.kind = "back";
        else if (e.kind == "split") e.kind = "gone"; else if (e.kind == "share") e.kind = "part";
        // 165.2 (P150): the ledger's five newer kinds by words (the node says them as numbers today, which stay unknown
        // kinds). The network's own account's two have no row and are not counted as skipped
        else if (e.kind == "pool-back") e.kind = "refund"; else if (e.kind == "pool-work") e.kind = "helped"; else if (e.kind == "repaid") e.kind = "madeup";
        else if (e.kind == "pool-out" || e.kind == "pool-in") e.kind = "pool";
        else if (e.kind == "aside" || e.kind == "back" || e.kind == "gone" || e.kind == "part"
                 || e.kind == "refund" || e.kind == "helped" || e.kind == "madeup" || e.kind == "pool") e.kind = "-";   // the page's own words are no word of a node
        if ((e.kind == "earned" || e.kind == "helped") && kv.count("until") && (!crn_u64(kv["until"], e.until_day) || e.until_day > 47482)) e.until_day = 0;   // a day's number, the year 2100 at most
        // section 170 (P151; directory-spec 3b.13d (A), mt-node v9.8zc): of the fields after id= two more are taken:
        // pool-work's of= as the page's word, repaid's debt=. pool-back's exam=, m=, and every kind's wepoch=, channel=
        // and worth= stay in this line's text, which is not kept (HK-I1; 170.3: decision 97)
        if (e.kind == "helped" && kv.count("of")) { const string& w = kv["of"]; e.of = w == "relay" ? "passing" : w == "seeding" ? "files" : w == "directory" ? "finding" : ""; }
        if (e.kind == "madeup" && kv.count("debt")) e.has_left = crn_u64(kv["debt"], e.left);
        es.push_back(e);
    }
    return 1;
}
// the node's refusal of `dir pay send` (15.6), as one word of the engine's; "" when the line is `ok ID`
static string crn_send_word(const string& got) {
    auto has = [&](const char* w) { return got.find(w) != string::npos; };
    if (got.rfind("ok ", 0) == 0 && cr_hex(got.substr(3), 64)) return "";
    if (got.rfind("err pay send:", 0) != 0) return "node";   // no answer, `err pay: not on`, a line of a later node
    if (has("not the home")) return "not_home";
    if (has("the address does not check")) return "id";
    if (has("your own address")) return "own";
    if (has("the amount is millionths")) return "amount";
    if (has("a move is pending")) return "move";
    if (has(": held")) return "held";
    if (has("8 are waiting")) return "waiting";
    return "node";   // `not signed`, the usage line
}
// the node's answer to `dir pay check ADDRESS` (15.6, mt-node v9.8u; program-spec 143.1), as one word: "" the address
// checks; "id" it does not; "own" this owner's own; "old" the node does not know the line (its usage line, which
// begins `err dir pay `: v9.8s and v9.8t) and the probe of 138.11 is used; "node" no answer, or another line
static string crn_check_word(const string& got) {
    if (got == "ok") return "";
    if (got.rfind("err pay check:", 0) == 0) {
        if (got.find("the address does not check") != string::npos) return "id";
        if (got.find("your own address") != string::npos) return "own";
        return "node";   // its own usage line (another count of words): never from this engine's line
    }
    if (got.rfind("err dir pay ", 0) == 0) return "old";
    return "node";
}
// economy-protocol-spec 14.5's number of a refused transfer, as one word the page has words for
static const char* crn_code_word(int code) {
    switch (code) {
        case 1: case 2: return "form";
        case 3: return "id";
        case 4: return "key";
        case 5: return "clock";
        case 6: return "late";
        case 7: return "replaced";
        case 8: return "repeat";
        case 9: return "to";
        case 10: return "own";
        case 11: return "over";
        case 12: return "full";
        case 13: return "move";
        case 14: return "held";
        default: return "other";
    }
}
// 14.3's rule, made here so that a hold does not read as "no credits": credits less confirming, debt and withheld
static uint64_t crn_confirmed(const CrnPay& p) {
    uint64_t off = p.confirming;
    off = off > UINT64_MAX - p.debt ? UINT64_MAX : off + p.debt;
    off = off > UINT64_MAX - p.withheld ? UINT64_MAX : off + p.withheld;
    return p.credits > off ? p.credits - off : 0;
}
// the transfers still on their way (waiting or registered), in millionths
static uint64_t crn_out(const std::vector<CrnSend>& v) {
    uint64_t s = 0;
    for (auto& x : v) if (x.state == "waiting" || x.state == "registered") s = s > UINT64_MAX - x.amount ? UINT64_MAX : s + x.amount;
    return s;
}
// the most a draft may carry, in thousandths: nothing while held, stale or not registered; never a transfer on its way
static double crn_can(const CrnPay& p, const std::vector<CrnSend>& v, bool stale) {
    if (stale || !p.registered || p.hold != "none") return 0;
    uint64_t out = crn_out(v);
    return p.sendable > out ? crn_th(p.sendable - out) : 0.0;
}
// a transfer of `sends` as a row of the history's top; false: it has no row of the engine's (applied: the ledger's own
// entry shows it; a failed one older than 7 days; an amount under a thousandth)
static bool crn_send_row(const CrnSend& s, double now, CrRow& r) {
    if (s.state == "applied") return false;
    bool failed = s.state == "dropped" || s.state == "refused" || s.state == "dead";
    if (failed && now - (double)s.time > 7 * 86400.0) return false;
    r = CrRow();
    r.t = (double)s.time; r.kind = "sent"; r.credits = crn_th(s.amount); r.peer = s.to;
    r.state = failed ? "failed" : s.state;
    if (failed) r.why = s.state == "refused" ? crn_code_word(s.code) : s.state;
    return cr_whole(r.credits);
}
// an entry of the ledger's history as a row; false: a kind the engine does not know, or an amount under a thousandth
static bool crn_e_row(const CrnE& e, CrRow& r) {
    r = CrRow();
    r.kind = e.kind == "sent" || e.kind == "received" ? e.kind : e.kind == "lab" ? string("test")   // `lab`: 14.9's named shortcut, shown as "Test credits"
           : e.kind == "aside" || e.kind == "back" || e.kind == "gone" || e.kind == "part" ? e.kind   // 154.5
           : e.kind == "madeup" ? e.kind : string();   // 165.2 (P150)
    if (r.kind.empty()) return false;
    r.t = (double)e.time; r.credits = crn_th(e.amount); r.state = "confirmed";
    if (r.kind == "sent" || r.kind == "received") r.peer = e.other;
    // 170.1 (P151): what was still below zero after a repayment: thousandths, down; nothing left is 0; under a thousandth is not said
    if (r.kind == "madeup" && e.has_left) r.left = e.left == 0 ? 0.0 : e.left >= 1000 ? crn_th(e.left) : -1.0;
    return cr_whole(r.credits) && r.t > 0;
}
// section 150.1 (P147): the rows of one answer of credits.history, from the entries held (newest first). An earned or a
// spent entry never becomes a row by itself: the entries of one day (the ledger's, UTC) and one kind are added in
// millionths and the day's sum is rounded down, so a page gets a day's total and no count (CRD-I3). A day is never
// split between two answers: when the answer is full, the entries of its last row's day are still added to it.
// before: an entry's number, below 0 from the top. last: the number of the last entry used (the next answer's `before`).
// left: entries held are still below it. skipped: entries or days with no row (another kind, under a thousandth)
static void crn_rows(const std::vector<CrnE>& h, double before, int limit, double now, std::vector<CrRow>& out, double& last, bool& left, int& skipped) {
    out.clear(); last = before; left = false; skipped = 0;
    bool open = false; string akind, aof; uint64_t aday = 0, amicro = 0, auntil = 0;   // aof (170.2, P151): the day's one kind of work while every entry agrees
    auto flush = [&]() {
        if (!open) return;
        open = false;
        CrRow r; r.kind = akind; r.t = (double)aday * 86400.0; r.credits = crn_th(amicro);
        if (akind == "helped") r.of = aof;
        const double u = (double)auntil * 86400.0;
        if ((akind == "earned" || akind == "helped") && u > now) { r.state = "confirming"; r.until = u; } else r.state = "confirmed";
        if (cr_whole(r.credits) && aday > 0) out.push_back(r); else skipped++;
    };
    size_t i = 0;
    for (; i < h.size(); i++) {
        const CrnE& e = h[i];
        if (before >= 0 && (double)e.n >= before) continue;
        if (e.kind == "pool") { if (!open) last = (double)e.n; continue; }   // 165.2: the network's own account's entry: no row, no count
        if (e.kind == "earned" || e.kind == "spent" || e.kind == "refund" || e.kind == "helped") {   // 165.2: the two newer day totals
            const uint64_t d = e.time / 86400;
            if (open && akind == e.kind && aday == d) {
                amicro = amicro > UINT64_MAX - e.amount ? UINT64_MAX : amicro + e.amount;
                auntil = std::max(auntil, e.until_day); last = (double)e.n;
                if (e.of != aof) aof.clear();   // HK-I2: two kinds of work in a day: the general line
                continue;
            }
            flush();
            if ((int)out.size() >= limit) break;
            open = true; akind = e.kind; aday = d; amicro = e.amount; auntil = e.until_day; last = (double)e.n; aof = e.of;
            continue;
        }
        flush();
        if ((int)out.size() >= limit) break;
        last = (double)e.n;
        CrRow r;
        if (!crn_e_row(e, r)) { skipped++; continue; }
        out.push_back(r);
    }
    flush();
    left = i < h.size();
}
// ---- section 164 (P150): the node's own count of the work this computer did (directory-spec 3b.13, 3b.13a; mt-node
// v9.8y), pure readers. A day's row: the pieces counted and their fate; `state` is the engine's word (open | way | done |
// late; "" a word of a later node: the row is left out). kinds: the day's list was read whole, and k[] holds the pieces
// of each kind (answering, passing data, keeping model files, helping computers find each other)
struct CrnCount { uint64_t epoch = 0, pieces = 0, accepted = 0, refused = 0, waiting = 0, from = 0; string state; bool kinds = false; uint64_t k[4] = {0, 0, 0, 0}; };
// `dir pay counts`. 1: read (the newest day first); 0: work is not on at this node, or the node has no such line (it
// is not asked again: WK-I2); -1: not known for this reading (no answer, a cut one, a line of another form)
static int crn_counts(const string& got, std::vector<CrnCount>& out) {
    out.clear();
    if (got.empty()) return -1;
    bool ended = false;
    std::vector<string> ls = crn_lines(got, ended);
    if (ls.empty()) return ended ? 1 : -1;
    if (ls[0].rfind("err pay work: not on", 0) == 0 || ls[0].rfind("err dir pay", 0) == 0 || ls[0].rfind("err pay: not", 0) == 0 || ls[0].rfind("bad:", 0) == 0) return 0;
    if (!ended || ls.size() > 4096) return -1;
    for (auto& l : ls) {
        if (l.rfind("COUNTS ", 0) != 0) { out.clear(); return -1; }
        std::map<string, string> kv = crn_kv(l, 7);
        CrnCount c;
        if (!crn_u64(kv["epoch"], c.epoch) || !crn_u64(kv["channels"], c.pieces) || !crn_u64(kv["accepted"], c.accepted) || !crn_u64(kv["refused"], c.refused)
            || !crn_u64(kv["waiting"], c.waiting) || !crn_u64(kv["from"], c.from) || c.epoch > 0xffffffffull) { out.clear(); return -1; }
        const string& w = kv["state"];
        c.state = w == "open" ? "open" : (w == "waiting" || w == "sending" || w == "no-intake") ? "way" : w == "done" ? "done" : w == "late" ? "late" : "";
        out.push_back(c);
    }
    std::stable_sort(out.begin(), out.end(), [](const CrnCount& x, const CrnCount& y) { return x.epoch > y.epoch; });
    return 1;
}
// `dir pay counts EPOCH`: a CH line a piece, then `ok N` or `ok N more=M`. Of a line the kind and the state alone are
// read (WK-I1: the channel, the seq, the amount and the work figure stay in the line's text, which is not kept).
// false: the kinds are not known for that day (a cut answer, another form, another day's line, a kind of a later
// node, `more=`: the list is not whole, `no such epoch`)
static bool crn_counts_ch(const string& got, uint64_t epoch, uint64_t k[4]) {
    k[0] = k[1] = k[2] = k[3] = 0;
    uint64_t n = 0, said = 0; bool ended = false;
    size_t i = 0;
    while (i < got.size() && !ended) {
        size_t e = got.find('\n', i); if (e == string::npos) e = got.size();
        string l = got.substr(i, e - i); i = e + 1;
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.empty()) continue;
        if (l.rfind("ok ", 0) == 0) {
            if (l.find(" more=") != string::npos) return false;
            if (!crn_u64(l.substr(3), said)) return false;
            ended = true; continue;
        }
        if (l.rfind("CH ", 0) != 0) return false;
        std::map<string, string> kv = crn_kv(l, 3);
        uint64_t ep = 0, kind = 0;
        if (!crn_u64(kv["epoch"], ep) || ep != epoch || !crn_u64(kv["kind"], kind) || kind < 1 || kind > 4) return false;
        const string& st = kv["state"];
        if (st != "accepted" && st != "refused" && st != "waiting") return false;
        k[kind - 1]++; n++;
    }
    return ended && said == n;
}
// 165.1 (P150): `dir pay work`'s WORK line: its denied-own= (the node's later form says it); -1: the line does not say
static double crn_denied_own(const string& got) {
    bool ended = false;
    std::vector<string> ls = crn_lines(got, ended);
    if (ls.empty() || ls[0].rfind("WORK ", 0) != 0) return -1;
    std::map<string, string> kv = crn_kv(ls[0], 5);
    uint64_t v = 0;
    if (!kv.count("denied-own") || !crn_u64(kv["denied-own"], v)) return -1;
    return (double)std::min<uint64_t>(v, 1000000000ull);
}
// ---- section 174.5 (P153; directory-spec 3b.13c to 3b.13e, mt-node v9.8zb and v9.8zd): `dir pay kinds` in its three
// forms, the node's own sums of seeding, relay and directory work, counted and not settled. KN-I1: of a row the sums
// alone are kept; a KEY8, an ID8 or a pair's ids never pass the reader. Every figure a count or bytes, 64 bits
struct CrnKinds {
    bool seed = false, relay = false, dir = false;   // each form read in this reading
    uint64_t s[10] = {0};                            // seed-signed, -sent, -answered, -refused, -retired, -channels, -in, -kept, -dropped, -receivers
    uint64_t r_in = 0, r_in_n = 0, r_out = 0, r_out_n = 0, r_relayed = 0, r_relayed_n = 0, r_rows = 0;
    uint64_t d[9] = {0};                             // neighbours, asked-in, ans-out, ans-out-n, pushed-out, asked-out, ans-in, ans-in-n, pushed-in
};
static const char* const CRN_SEED_W[10] = {"seed-signed", "seed-sent", "seed-answered", "seed-refused", "seed-retired", "seed-channels", "seed-in", "seed-kept", "seed-dropped", "seed-receivers"};
static const char* const CRN_DIR_W[9] = {"neighbours", "asked-in", "ans-out", "ans-out-n", "pushed-out", "asked-out", "ans-in", "ans-in-n", "pushed-in"};
static uint64_t crn_add(uint64_t a, uint64_t b) { return a > UINT64_MAX - b ? UINT64_MAX : a + b; }
// 174.5, pure. form: 0 `dir pay kinds`, 1 `... relay`, 2 `... directory`. 1: read into k; 0: this node does not say
// that form (not on, a node with no such form): not asked again in its run (KN-I2); -1: not known for this reading
static int crn_kinds_read(const string& got, int form, CrnKinds& k) {
    string f = got.substr(0, got.find_first_of("\r\n"));
    while (!f.empty() && f.back() == ' ') f.pop_back();
    if (f.rfind("err pay kinds: not on", 0) == 0 || f.rfind("err dir pay", 0) == 0 || f.rfind("err pay: not on", 0) == 0 || f.rfind("err pay: not in this build", 0) == 0
        || f.rfind("bad:", 0) == 0 || f == "?") return 0;
    bool ended = false;
    const std::vector<string> ls = crn_lines(got, ended);
    if (!ended) return -1;
    auto num = [](std::map<string, string>& kv, const char* w, uint64_t& v) { return kv.count(w) && crn_u64(kv[w], v); };
    if (form == 0) {
        if (ls.size() != 1 || ls[0].rfind("KINDS ", 0) != 0) return -1;
        std::map<string, string> kv = crn_kv(ls[0], 6);
        uint64_t v[10];
        for (int i = 0; i < 10; i++) if (!num(kv, CRN_SEED_W[i], v[i])) return -1;
        for (int i = 0; i < 10; i++) k.s[i] = v[i];
        k.seed = true; return 1;
    }
    if (form == 1) {
        CrnKinds t;
        for (auto& l : ls) {
            if (l.rfind("KRELAY ", 0) != 0) return -1;
            std::map<string, string> kv = crn_kv(l, 7);
            uint64_t a = 0, an = 0, b = 0, bn = 0;
            if (kv["side"] == "endpoint") {
                if (!num(kv, "in", a) || !num(kv, "in-n", an) || !num(kv, "out", b) || !num(kv, "out-n", bn)) return -1;
                t.r_in = crn_add(t.r_in, a); t.r_in_n = crn_add(t.r_in_n, an); t.r_out = crn_add(t.r_out, b); t.r_out_n = crn_add(t.r_out_n, bn);
            } else if (kv["side"] == "relay") {
                if (!num(kv, "to-second", a) || !num(kv, "to-second-n", an) || !num(kv, "to-first", b) || !num(kv, "to-first-n", bn)) return -1;
                t.r_relayed = crn_add(t.r_relayed, crn_add(a, b)); t.r_relayed_n = crn_add(t.r_relayed_n, crn_add(an, bn));
            } else continue;   // a side of a later node: that row alone is passed over
            t.r_rows++;
        }
        k.r_in = t.r_in; k.r_in_n = t.r_in_n; k.r_out = t.r_out; k.r_out_n = t.r_out_n; k.r_relayed = t.r_relayed; k.r_relayed_n = t.r_relayed_n; k.r_rows = t.r_rows;
        k.relay = true; return 1;
    }
    if (ls.empty() || ls[0].rfind("KDIRSUM ", 0) != 0) return -1;
    std::map<string, string> kv = crn_kv(ls[0], 8);
    uint64_t v[9];
    for (int i = 0; i < 9; i++) if (!num(kv, CRN_DIR_W[i], v[i])) return -1;
    for (size_t i = 1; i < ls.size(); i++) if (ls[i].rfind("KDIR ", 0) != 0) return -1;   // a neighbour's row: its key is never kept
    for (int i = 0; i < 9; i++) k.d[i] = v[i];
    k.dir = true; return 1;
}
// credits.get's `kinds_local` (174.5): null when no form was read; else each form's sums or null. No page shows it
static J crn_kinds_obj(const CrnKinds& k) {
    if (!k.seed && !k.relay && !k.dir) return J();
    J o = J::obj();
    if (k.seed) { J s = J::obj(); for (int i = 0; i < 10; i++) s.set(CRN_SEED_W[i] + 5, (double)k.s[i]); o.set("seed", s); } else o.set("seed", J());
    if (k.relay) { J r = J::obj(); r.set("in", (double)k.r_in); r.set("in_n", (double)k.r_in_n); r.set("out", (double)k.r_out); r.set("out_n", (double)k.r_out_n);
                   r.set("relayed", (double)k.r_relayed); r.set("relayed_n", (double)k.r_relayed_n); r.set("rows", (double)k.r_rows); o.set("relay", r); } else o.set("relay", J());
    if (k.dir) { J d = J::obj(); for (int i = 0; i < 9; i++) { string w = CRN_DIR_W[i]; for (auto& c : w) if (c == '-') c = '_'; d.set(w, (double)k.d[i]); } o.set("directory", d); } else o.set("directory", J());
    return o;
}
static const char* crn_kinds_selftest_fail() {
    CrnKinds k;
    const string seed = "KINDS seed-signed=4 seed-sent=5 seed-answered=3 seed-refused=1 seed-retired=0 seed-channels=2 seed-in=7 seed-kept=6 seed-dropped=1 seed-receivers=2";
    if (crn_kinds_read(seed + "\nok\n", 0, k) != 1 || !k.seed || k.s[0] != 4 || k.s[6] != 7 || k.s[9] != 2) return "the KINDS line read by its names";
    if (crn_kinds_read(seed + " later=1\nok\n", 0, k) != 1) return "a later word after the KINDS line's ten";
    CrnKinds k2;
    if (crn_kinds_read("KINDS seed-signed=4\nok\n", 0, k2) != -1 || k2.seed || crn_kinds_read(seed + "\n", 0, k2) != -1 || crn_kinds_read(seed + "\nKINDS seed-signed=1\nok\n", 0, k2) != -1
        || crn_kinds_read("KINDS seed-signed=x" + seed.substr(18) + "\nok\n", 0, k2) != -1 || crn_kinds_read("", 0, k2) != -1) return "a KINDS line short of a word, cut, twice, or of another form is not known";
    const string ep = "KRELAY side=endpoint relay=0a0b0c0d in=1000 in-n=3 out=500 out-n=2\n", ep2 = "KRELAY side=endpoint relay=- in=24 in-n=1 out=0 out-n=0\n";
    const string rl = "KRELAY side=relay pair=01020304-05060708 to-second=300 to-second-n=2 to-first=200 to-first-n=1\n";
    if (crn_kinds_read(ep + ep2 + rl + "KRELAY side=later x=1\nok\n", 1, k) != 1 || !k.relay || k.r_in != 1024 || k.r_in_n != 4 || k.r_out != 500 || k.r_relayed != 500 || k.r_relayed_n != 3 || k.r_rows != 3) return "the KRELAY rows summed by side, a later side passed over";
    if (crn_kinds_read("ok\n", 1, k2) != 1 || !k2.relay || k2.r_rows != 0) return "no relay row";
    if (crn_kinds_read("KRELAY side=endpoint in=1\nok\n", 1, k2) != -1 || crn_kinds_read(ep + "DIR own=1\nok\n", 1, k2) != -1 || crn_kinds_read(ep, 1, k2) != -1) return "a KRELAY row short of a word, a line of another form, a cut answer";
    const string ds = "KDIRSUM neighbours=2 asked-in=10 ans-out=4096 ans-out-n=9 pushed-out=512 asked-out=8 ans-in=2048 ans-in-n=7 pushed-in=256\n";
    if (crn_kinds_read(ds + "KDIR key=0a0b0c0d neighbours=1 asked-in=5\nKDIR key=11223344\nok\n", 2, k) != 1 || !k.dir || k.d[0] != 2 || k.d[2] != 4096 || k.d[8] != 256) return "the KDIRSUM line by its names, the neighbours' rows passed over";
    if (crn_kinds_read("KDIRSUM neighbours=2\nok\n", 2, k2) != -1 || crn_kinds_read("KDIR key=0a0b0c0d\nok\n", 2, k2) != -1 || crn_kinds_read(ds + "KRELAY side=relay\nok\n", 2, k2) != -1) return "a KDIRSUM short of a word, none, a line of another form";
    if (crn_kinds_read("err pay kinds: not on\n", 0, k2) != 0 || crn_kinds_read("err pay kinds: not on\n", 2, k2) != 0 || crn_kinds_read("err dir pay status | ask | address | send ADDRESS AMOUNT | sends | history BEFORE LIMIT\n", 1, k2) != 0
        || crn_kinds_read("err pay: not in this build\n", 0, k2) != 0 || crn_kinds_read("?\n", 0, k2) != 0) return "a node that does not say that form";
    const string js = dn::dump(crn_kinds_obj(k));
    if (js.find("0a0b0c0d") != string::npos || js.find("01020304") != string::npos || js.find("11223344") != string::npos || js.find("\"relayed\":500") == string::npos
        || js.find("\"ans_out\":4096") == string::npos || js.find("\"signed\":4") == string::npos) return "the sums alone reach credits.get, no key or id (KN-I1)";
    if (!crn_kinds_obj(CrnKinds()).is_null()) return "nothing read: null";
    return nullptr;
}
// the rows of credits.get's `work` (164.2): the newest day first, five at most, days with a piece and a state known
static J crn_work_obj(const std::vector<CrnCount>& v) {
    J a = J::arr(); int n = 0;
    for (auto& x : v) {
        if (!x.pieces || x.state.empty()) continue;
        if (n++ >= 5) break;
        J o = J::obj();
        o.set("t", (double)x.from); o.set("state", x.state); o.set("pieces", (double)x.pieces);
        o.set("accepted", (double)x.accepted); o.set("refused", (double)x.refused); o.set("waiting", (double)x.waiting);
        if (x.kinds) { J k = J::obj(); k.set("answers", (double)x.k[0]); k.set("passing", (double)x.k[1]); k.set("files", (double)x.k[2]); k.set("finding", (double)x.k[3]); o.set("kinds", k); }
        else o.set("kinds", J());
        a.push(o);
    }
    return a;
}
static const char* crn_work_selftest_fail() {
    std::vector<CrnCount> cs;
    const string two = "COUNTS epoch=20430 channels=7 wu=9000 accepted=6 refused=1 waiting=0 from=1765152000 state=done\n"
                       "COUNTS epoch=20431 channels=3 wu=5000 accepted=0 refused=0 waiting=3 from=1765238400 state=open\nok\n";
    if (crn_counts(two, cs) != 1 || cs.size() != 2 || cs[0].epoch != 20431 || cs[0].state != "open" || cs[0].pieces != 3 || cs[0].waiting != 3 || cs[0].from != 1765238400ull
        || cs[1].state != "done" || cs[1].pieces != 7 || cs[1].accepted != 6 || cs[1].refused != 1) return "the COUNTS lines, the newest day first";
    auto st = [&](const char* w) { std::vector<CrnCount> v; return crn_counts(string("COUNTS epoch=5 channels=1 wu=1 accepted=0 refused=0 waiting=1 from=432000 state=") + w + "\nok\n", v) == 1 && v.size() == 1 ? v[0].state : string("?"); };
    if (st("waiting") != "way" || st("sending") != "way" || st("no-intake") != "way" || st("late") != "late" || st("done") != "done" || st("later") != "") return "a day's state as the engine's word";
    if (crn_counts("err pay work: not on\n", cs) != 0 || crn_counts("err dir pay status | ask | send ADDRESS AMOUNT\n", cs) != 0 || crn_counts("bad: dir pay\n", cs) != 0) return "a node with work not on, or with no such line";
    if (crn_counts("", cs) != -1 || crn_counts(two.substr(0, two.size() - 3), cs) != -1 || !cs.empty() || crn_counts("COUNTS epoch=x channels=1\nok\n", cs) != -1
        || crn_counts("PAY home=1\nok\n", cs) != -1 || crn_counts("ok\n", cs) != 1 || !cs.empty()) return "an answer that is cut, or of another form, or empty";
    const string ch = "CH epoch=20430 channel=" + string(32, '1') + " kind=", tl = " seq=7 amount=900 wu=123456 state=";
    uint64_t k[4];
    if (!crn_counts_ch(ch + "1" + tl + "accepted\n" + ch + "2" + tl + "refused\n" + ch + "4" + tl + "waiting\n" + ch + "1" + tl + "accepted\nok 4\n", 20430, k)
        || k[0] != 2 || k[1] != 1 || k[2] != 0 || k[3] != 1) return "a day's pieces by their kind";
    if (crn_counts_ch(ch + "1" + tl + "accepted\nok 1 more=5\n", 20430, k) || crn_counts_ch(ch + "1" + tl + "accepted\n", 20430, k) || crn_counts_ch(ch + "1" + tl + "accepted\nok 2\n", 20430, k)
        || crn_counts_ch(ch + "1" + tl + "accepted\nok 1\n", 20431, k) || crn_counts_ch(ch + "9" + tl + "accepted\nok 1\n", 20430, k) || crn_counts_ch(ch + "1" + tl + "later\nok 1\n", 20430, k)
        || crn_counts_ch("err pay counts: no such epoch\n", 20430, k) || crn_counts_ch("", 20430, k)) return "a day's list that is not whole, or not that day's, gives no kinds";
    if (!crn_counts_ch("ok 0\n", 20430, k)) return "a day with no piece";
    cs.clear(); crn_counts(two, cs);
    cs[1].kinds = crn_counts_ch(ch + "3" + tl + "accepted\nok 1\n", 20430, cs[1].k);
    CrnCount none; none.epoch = 20429; none.state = "done"; cs.push_back(none);
    CrnCount later; later.epoch = 20428; later.pieces = 2; cs.push_back(later);
    J w = crn_work_obj(cs);
    if (!w.is_arr() || w.a.size() != 2 || w.a[0].str("state") != "open" || w.a[0].num("pieces", -1) != 3 || !w.a[0].get("kinds") || !w.a[0].get("kinds")->is_null()
        || w.a[1].num("t", 0) != 1765152000.0 || !w.a[1].get("kinds") || w.a[1].get("kinds")->num("files", -1) != 1) return "the rows a page is given";
    for (auto& o : w.a) for (auto& kv : o.o) if (kv.first != "t" && kv.first != "state" && kv.first != "pieces" && kv.first != "accepted" && kv.first != "refused" && kv.first != "waiting" && kv.first != "kinds") return "a field of a piece reached a row";
    for (int i = 0; i < 9; i++) { CrnCount x; x.epoch = 100 + (uint64_t)i; x.pieces = 1; x.state = "way"; cs.push_back(x); }
    if (crn_work_obj(cs).a.size() != 5) return "five rows at most";
    return nullptr;
}
// ---- section 171 (P151; directory-spec 3b.13d (B), mt-node v9.8zc): `dir pay denied own`, the tickets of this
// computer's own stock that a checked list of the ledger denied. Of a row the reason and the time alone are kept
// (DO-I1: the ticket's id, its limit and the two days stay in the line's text, which is not kept)
struct CrnDen { string why; uint64_t time = 0; };   // why: debt | removed | other (a reason of a later node)
// 1: read (`ok` alone: no row); 0: this node has no such rows (not on, a node with no such line): not asked again in its
// run (DO-I2); -1: not known (no answer, a cut one, a line of another form, a time that is no number)
static int crn_denied_rows(const string& got, std::vector<CrnDen>& out) {
    out.clear();
    if (got.empty()) return -1;
    bool ended = false;
    std::vector<string> ls = crn_lines(got, ended);
    if (ls.empty()) return ended ? 1 : -1;
    const string& f = ls[0];
    if (f.rfind("err pay denied own: not on", 0) == 0 || f.rfind("err dir pay", 0) == 0 || f.rfind("err pay: not on", 0) == 0 || f.rfind("err pay: not in this build", 0) == 0 || f.rfind("bad:", 0) == 0) return 0;
    if (!ended || ls.size() > 256) return -1;
    for (auto& l : ls) {
        if (l.rfind("DENIEDOWN ", 0) != 0) { out.clear(); return -1; }
        std::map<string, string> kv = crn_kv(l, 10);
        CrnDen d;
        const string& w = kv["why"];
        if (!crn_u64(kv["time"], d.time) || w.empty()) { out.clear(); return -1; }
        d.why = w == "debt" ? "debt" : w == "removed" ? "removed" : "other";
        out.push_back(d);
    }
    return 1;
}
// 171.1, pure: whether the line is asked in this reading. off: the node said it has none; event: the node's `denied`
// came since the last asking; said: the WORK line's denied-own= of this reading (-1: the line does not say it: never
// asked); held: the rows the last answer of this node's run gave (-1: none read yet)
static bool crn_denied_ask(bool off, bool event, double said, long long held) {
    if (off || said < 0) return false;
    if (event) return true;
    return std::min(said, 64.0) > (double)held;   // the node keeps 64 rows at most
}
// 171.3: credits.get's `denied_own`: a reason once, with its newest time; a row older than 7 days has none (DO-I3);
// the newest first, three at most
static J crn_denied_obj(const std::vector<CrnDen>& v, double now) {
    std::vector<CrnDen> rs;
    for (auto& d : v) {
        if (d.time == 0 || now - (double)d.time > 7 * 86400.0) continue;
        bool found = false;
        for (auto& r : rs) if (r.why == d.why) { r.time = std::max(r.time, d.time); found = true; }
        if (!found) rs.push_back(d);
    }
    std::stable_sort(rs.begin(), rs.end(), [](const CrnDen& a, const CrnDen& b) { return a.time > b.time; });
    J a = J::arr();
    for (auto& r : rs) { if (a.a.size() >= 3) break; J o = J::obj(); o.set("why", r.why); o.set("t", (double)r.time); a.push(o); }
    return a;
}
static const char* crn_down_selftest_fail() {
    const string id(32, 'e');   // a test id, no ticket's
    auto row = [&](const char* why, const char* time) { return "DENIEDOWN id=" + id + " why=" + why + " list=20431 ticket=20430 limit=5000000 time=" + time + "\n"; };
    std::vector<CrnDen> v;
    if (crn_denied_rows(row("debt", "1765300000") + row("removed", "1765300100") + row("7", "1765300200") + row("debt", "1765300300") + "ok\n", v) != 1 || v.size() != 4
        || v[0].why != "debt" || v[0].time != 1765300000ull || v[1].why != "removed" || v[2].why != "other" || v[3].time != 1765300300ull) return "the rows into a reason and a time";
    if (crn_denied_rows("DENIEDOWN later=1 time=1765300000 why=debt id=" + id + "\nok\n", v) != 1 || v.size() != 1 || v[0].why != "debt") return "the words by their names, in any order";
    if (crn_denied_rows("ok\n", v) != 1 || !v.empty()) return "no row";
    if (crn_denied_rows("err pay denied own: not on\n", v) != 0 || crn_denied_rows("err dir pay status | ask | address | send ADDRESS AMOUNT | sends | history BEFORE LIMIT | confirming | penalties | work | counts\n", v) != 0
        || crn_denied_rows("err pay: not on\n", v) != 0 || crn_denied_rows("err pay: not in this build\n", v) != 0 || crn_denied_rows("bad: dir want|drop\n", v) != 0) return "a node with no such rows";
    if (crn_denied_rows("", v) != -1 || crn_denied_rows(row("debt", "1765300000"), v) != -1 || !v.empty() || crn_denied_rows(row("debt", "x") + "ok\n", v) != -1
        || crn_denied_rows("DENIEDOWN id=" + id + " time=5\nok\n", v) != -1 || crn_denied_rows("PAY home=1\nok\n", v) != -1 || crn_denied_rows("err pay: this computer has no owner\n", v) != -1) return "an answer that is cut or of another form is not known";
    if (crn_denied_ask(true, true, 3, -1) || crn_denied_ask(false, true, -1, -1) || crn_denied_ask(false, false, -1, -1)) return "never asked of a node that has none, or whose WORK line does not count";
    if (!crn_denied_ask(false, false, 0, -1) || crn_denied_ask(false, false, 0, 0) || !crn_denied_ask(false, true, 0, 0) || !crn_denied_ask(false, false, 3, 2) || crn_denied_ask(false, false, 3, 3)
        || crn_denied_ask(false, false, 900, 64) || !crn_denied_ask(false, false, 900, 63)) return "asked once after a start, at the event, and when the count is above the rows held";
    const double now = 1765400000.0;
    crn_denied_rows(row("debt", "1765300000") + row("removed", "1765300100") + row("7", "1764000000") + row("debt", "1765300300") + row("removed", "1764700000") + "ok\n", v);
    J a = crn_denied_obj(v, now);
    if (!a.is_arr() || a.a.size() != 2 || a.a[0].str("why") != "debt" || a.a[0].num("t", 0) != 1765300300.0 || a.a[1].str("why") != "removed" || a.a[1].num("t", 0) != 1765300100.0) return "a reason once with its newest time, the newest first; a row older than 7 days has none";
    for (auto& o : a.a) for (auto& kv : o.o) if (kv.first != "why" && kv.first != "t") return "a field of a ticket reached the page's rows";
    if (dn::dump(a).find(id) != string::npos || dn::dump(a).find("5000000") != string::npos || dn::dump(a).find("2043") != string::npos) return "a ticket's id, limit or day reached the page's rows";
    if (!crn_denied_obj({}, now).a.empty() || crn_denied_obj(v, now + 30 * 86400.0).a.size() != 0 || crn_denied_obj(v, 1763000000.0).a.size() != 3) return "none; all old; a clock behind the rows' times";
    return nullptr;
}
// section 165 (P150): the PAY line's debt, the WORK line's denied-own, the history's newer kinds by words
static bool cr_kind(const string& k);
static J cr_row_obj(const CrRow& r);
static const char* crn_l10_selftest_fail() {
    const string addr(40, 'a');
    CrnPay p;
    if (crn_status("PAY home=1 registered=1 credits=0 confirming=0 held=0 debt=2500999 withheld=0 sendable=0 proven-at=1765000000 epoch=7 asked-at=0 hold=none path=direct address=" + addr + " key=ok\nok\n", p) != 1
        || p.debt != 2500999 || crn_th(p.debt) != 2500 || crn_confirmed(p) != 0) return "the PAY line's debt";
    if (crn_denied_own("WORK folder=ok rules=1 tkeys=2 tkey-today=1 intake=1 not-home=0 moved=0 old-kept=0 answers9=1 root2=0 params=20431 denied=0 denied-own=2\n") != 2
        || crn_denied_own("WORK folder=ok rules=1 not-home=0 moved=0 old-kept=0\n") != -1 || crn_denied_own("err pay work: not on\n") != -1 || crn_denied_own("") != -1
        || crn_denied_own("WORK folder=ok denied-own=x\n") != -1 || crn_denied_own("WORK folder=ok denied=unknown denied-own=0\n") != 0) return "the WORK line's denied-own, and a line that does not say it";
    const string page = "HIST first=1 count=9 total=9 epoch=7 next=0 floor=1\n"
        "E n=9 kind=pool-back time=864000900 amount=1500600 after=9 other=- id=-\n"
        "E n=8 kind=pool-back time=864000800 amount=1500600 after=9 other=- id=-\n"
        "E n=7 kind=pool-out time=864000700 amount=9000000 after=9 other=- id=-\n"
        "E n=6 kind=pool-work time=864000600 amount=4000000 after=8 other=- id=- wepoch=9999 until=10002\n"
        "E n=5 kind=repaid time=864000500 amount=2000000 after=7 other=- id=-\n"
        "E n=4 kind=pool-in time=864000400 amount=9000000 after=7 other=- id=-\n"
        "E n=3 kind=11 time=864000300 amount=5000 after=7 other=- id=-\n"
        "E n=2 kind=refund time=864000200 amount=5000 after=7 other=- id=-\n"
        "E n=1 kind=helped time=864000100 amount=5000 after=7 other=- id=-\nok\n";
    std::vector<CrnE> es; uint64_t next = 9, epoch = 0, floor = 0;
    if (crn_hist(page, es, next, epoch, &floor) != 1 || es.size() != 9 || es[0].kind != "refund" || es[2].kind != "pool" || es[3].kind != "helped" || es[3].until_day != 10002
        || es[4].kind != "madeup" || es[5].kind != "pool" || es[6].kind != "11" || es[7].kind != "-" || es[8].kind != "-") return "the five kinds by the node's words; a number and the page's own words are none";
    std::vector<CrRow> rows; double last = -1; bool left = true; int skipped = 0;
    crn_rows(es, -1, 20, 864001000.0, rows, last, left, skipped);
    if (rows.size() != 3 || skipped != 3 || left || rows[0].kind != "refund" || rows[0].credits != 3001 || rows[0].t != 864000000.0 || rows[0].state != "confirmed"
        || rows[1].kind != "helped" || rows[1].credits != 4000 || rows[1].state != "confirming" || rows[1].until != 10002 * 86400.0
        || rows[2].kind != "madeup" || rows[2].credits != 2000 || rows[2].t != 864000500.0) return "a day's total given back, a day's total for the other work, a repayment; the network's own account's entries no row";
    for (auto& r : rows) { J o = cr_row_obj(r); for (auto& kv : o.o) if (kv.first != "t" && kv.first != "kind" && kv.first != "credits" && kv.first != "state" && kv.first != "until") return "a field of a newer kind's entry reached a row"; }
    crn_rows(es, -1, 1, 864001000.0, rows, last, left, skipped);
    if (rows.size() != 1 || rows[0].credits != 3001 || last != 8 || !left) return "a day's total is never split between two answers";
    if (!cr_kind("refund") || !cr_kind("helped") || !cr_kind("madeup") || cr_kind("pool-back") || cr_kind("pool")) return "the stand-in's kinds";
    return nullptr;
}
// section 170 (P151): the fields after id= of the history's newer kinds, as mt-node v9.8zc says them
static const char* crn_hk_selftest_fail() {
    const string ch(32, 'c');   // a test channel id, no channel's
    const string page = "HIST first=1 count=10 total=10 epoch=7 next=0 floor=1\n"
        "E n=10 kind=pool-work time=864000900 amount=1000000 after=9 other=- id=- until=0 wepoch=9999 channel=" + ch + " worth=1200000 of=seeding\n"
        "E n=9 kind=pool-work time=864000800 amount=2000000 after=9 other=- id=- until=0 wepoch=9999 channel=" + ch + " worth=2200000 of=seeding\n"
        "E n=8 kind=pool-back time=864000700 amount=3000000 after=9 other=- id=- wepoch=9999 channel=" + ch + " m=3 exam=decoy\n"
        "E n=7 kind=repaid time=864000600 amount=4000000 after=9 other=- id=- debt=2500999\n"
        "E n=6 kind=repaid time=864000500 amount=1000000 after=9 other=- id=- debt=0\n"
        "E n=5 kind=repaid time=864000400 amount=1000000 after=9 other=- id=- debt=999\n"
        "E n=4 kind=repaid time=864000300 amount=1000000 after=9 other=- id=- debt=x\n"
        "E n=3 kind=pool-work time=863900200 amount=1000000 after=9 other=- id=- until=0 wepoch=9998 channel=" + ch + " worth=1 of=relay\n"
        "E n=2 kind=pool-work time=863900100 amount=1000000 after=9 other=- id=- until=0 wepoch=9998 channel=" + ch + " worth=1 of=directory\n"
        "E n=1 kind=pool-work time=863800000 amount=1000000 after=9 other=- id=- until=0 wepoch=9997 channel=" + ch + " worth=1 of=9\nok\n";
    std::vector<CrnE> es; uint64_t next = 9, epoch = 0, floor = 0;
    if (crn_hist(page, es, next, epoch, &floor) != 1 || es.size() != 10) return "the page";
    if (es[0].of != "files" || es[7].of != "passing" || es[8].of != "finding" || !es[9].of.empty() || !es[2].of.empty() || es[2].kind != "refund") return "of= as the page's three words; a number none";
    if (!es[3].has_left || es[3].left != 2500999 || !es[4].has_left || es[4].left != 0 || !es[5].has_left || es[5].left != 999 || es[6].has_left || es[0].has_left) return "debt= of a repayment, and one that is no number";
    std::vector<CrRow> rows; double last = -1; bool left = true; int skipped = 0;
    crn_rows(es, -1, 20, 864001000.0, rows, last, left, skipped);
    if (rows.size() != 8 || rows[0].kind != "helped" || rows[0].credits != 3000 || rows[0].of != "files" || rows[1].kind != "refund" || !rows[1].of.empty()) return "a day of one kind of work says it";
    if (rows[6].kind != "helped" || rows[6].credits != 2000 || !rows[6].of.empty() || rows[7].kind != "helped" || !rows[7].of.empty()) return "a day of two kinds, or of a kind with no word, says the general line";
    if (rows[2].kind != "madeup" || rows[2].left != 2500 || rows[3].left != 0 || rows[4].left != -1 || rows[5].left != -1 || rows[0].left != -1) return "what is left in thousandths, nothing left, under a thousandth not said, not a number not said";
    string all;
    for (auto& r : rows) {
        J o = cr_row_obj(r); all += dn::dump(o);
        for (auto& kv : o.o) if (kv.first != "t" && kv.first != "kind" && kv.first != "credits" && kv.first != "state" && kv.first != "until" && kv.first != "of" && kv.first != "left") return "another field of an entry reached a row";
        if ((o.get("of") != nullptr) != (r.kind == "helped" && !r.of.empty()) || (o.get("left") != nullptr) != (r.kind == "madeup" && r.left >= 0)) return "of on a helped row alone, left on a repayment alone";
    }
    if (all.find("decoy") != string::npos || all.find("exam") != string::npos || all.find(ch) != string::npos || all.find("9999") != string::npos || all.find("1200000") != string::npos || all.find("seeding") != string::npos) return "exam=, a channel, a day of work or a worth reached a row (HK-I1; 170.3)";
    CrRow bad; bad.kind = "helped"; bad.of = "seeding"; bad.left = 5; bad.t = 86400; bad.credits = 1; bad.state = "confirmed";
    if (cr_row_obj(bad).get("of") || cr_row_obj(bad).get("left")) return "a row says one of the page's three words or none";
    return nullptr;
}
static const char* crn_selftest_fail() {
    CrnPay p;
    const string line = "PAY home=1 registered=1 address=" + string(40, 'a') + " credits=54321999 confirming=7000000 held=5000000 debt=1000 withheld=0 sendable=47320999 held-from-sending=0 hold=none epoch=20431 proven-at=1765300000 asked-at=1765300100 path=forwarder sends-waiting=0\nok\n";
    if (crn_status(line, p) != 1 || !p.home || !p.registered || p.address != string(40, 'a') || p.credits != 54321999 || p.confirming != 7000000 || p.held != 5000000 || p.debt != 1000
        || p.sendable != 47320999 || p.hold != "none" || p.epoch != 20431 || p.proven_at != 1765300000 || p.asked_at != 1765300100 || p.path != "forwarder") return "a PAY line's fields";
    if (crn_confirmed(p) != 47320999 || crn_th(crn_confirmed(p)) != 47320 || crn_th(999) != 0 || crn_th(1000) != 1) return "millionths to thousandths, down";
    CrnPay big;
    if (crn_status("PAY home=0 registered=1 address=- credits=18446744073709551615 confirming=0 held=0 debt=0 withheld=0 sendable=18446744073709551615 held-from-sending=0 hold=none epoch=1 proven-at=5 asked-at=0 path=none sends-waiting=0\nok\n", big) != 1
        || big.credits != UINT64_MAX || !big.address.empty() || big.home || big.path != "none") return "a figure of 64 bits, or `-` for the address";
    CrnPay keep = p;
    if (crn_status("err pay: not on\n", p) != 0 || crn_status("err pay: not in this build\n", p) != 0 || crn_status("bad: dir want|drop\n", p) != 0) return "a node with no pay path";
    if (crn_status("err pay: this computer has no owner\n", p) != 2 || crn_status("PAY home=1 registered=1\nok\n", p) != 2) return "a path with no reading";
    if (crn_status("", p) != -1 || crn_status(line.substr(0, line.size() - 3), p) != -1 || p.credits != keep.credits) return "no answer, or a cut one";
    CrnPay h;
    if (crn_status("PAY home=1 registered=1 address=- credits=9000 confirming=0 held=0 debt=0 withheld=4000 sendable=0 held-from-sending=1 hold=held epoch=2 proven-at=9 asked-at=0 path=direct sends-waiting=0\nok\n", h) != 1
        || h.hold != "held" || crn_confirmed(h) != 5000) return "a hold read";
    if (crn_status("PAY home=1 registered=1 address=- credits=9000 confirming=0 held=0 debt=0 withheld=0 sendable=0 held-from-sending=1 hold=frozen epoch=2 proven-at=9 asked-at=0 path=direct sends-waiting=0\nok\n", h) != 1 || h.hold != "held") return "a hold of a later kind";
    std::vector<CrnSend> sv;
    const string id1(64, '1'), id2(64, '2'), id3(64, '3'), to(40, 'b');
    if (!crn_sends("SEND id=" + id1 + " to=" + to + " amount=2500000 time=1765300000 state=waiting code=0\nSEND id=" + id2 + " to=" + to + " amount=1000000 time=1765200000 state=refused code=9\nSEND id=" + id3 + " to=" + to + " amount=500 time=1765300001 state=registered code=0\nok\n", sv)
        || sv.size() != 3 || sv[0].amount != 2500000 || sv[1].code != 9 || sv[2].state != "registered") return "the sends' lines";
    std::vector<CrnSend> none;
    if (!crn_sends("ok\n", none) || !none.empty() || crn_sends("SEND id=" + id1 + "\n", none) || crn_sends("", none)) return "no sends, or a cut answer";
    if (crn_out(sv) != 2500500 || crn_can(p, sv, false) != 44820 || crn_can(p, sv, true) != 0 || crn_can(h, none, false) != 0) return "what a draft may carry";
    CrnPay unreg = p; unreg.registered = false;
    if (crn_can(unreg, none, false) != 0) return "a draft before the ledger lists the owner";
    CrRow r;
    if (!crn_send_row(sv[0], 1765300500, r) || r.state != "waiting" || r.credits != 2500 || r.peer != to || !r.why.empty()) return "a waiting transfer's row";
    if (!crn_send_row(sv[1], 1765300500, r) || r.state != "failed" || r.why != "to") return "a refused transfer's row";
    if (crn_send_row(sv[1], 1765200000 + 8 * 86400.0, r) || crn_send_row(sv[2], 1765300500, r)) return "a failed row past its 7 days, or an amount under a thousandth";
    CrnSend ap = sv[0]; ap.state = "applied";
    if (crn_send_row(ap, 1765300500, r)) return "an applied transfer is the ledger's row alone";
    std::vector<CrnE> es; uint64_t next = 9, epoch = 0;
    const string page = "HIST first=3 count=3 total=5 epoch=20431 next=3\nE n=5 kind=sent time=1765300000 amount=2500000 after=100 other=" + to + " id=" + id1 + "\nE n=4 kind=lab time=1765200000 amount=9000000 after=2600100 other=- id=-\nE n=3 kind=7 time=1765100000 amount=1 after=5 other=- id=-\nok\n";
    if (crn_hist(page, es, next, epoch) != 1 || es.size() != 3 || next != 3 || epoch != 20431 || es[0].n != 5 || es[0].other != to || es[0].id != id1 || es[1].kind != "lab" || !es[1].other.empty()) return "a page of the history";
    if (!crn_e_row(es[0], r) || r.kind != "sent" || r.credits != 2500 || r.peer != to || !crn_e_row(es[1], r) || r.kind != "test" || !r.peer.empty() || crn_e_row(es[2], r)) return "an entry's row";
    if (crn_hist("ok asked\n", es, next, epoch) != 2 || crn_hist("err pay history: one is on its way\n", es, next, epoch) != 3 || crn_hist("err pay history: ask the page above it first\n", es, next, epoch) != 4
        || crn_hist("err pay history: BEFORE LIMIT, LIMIT 1 to 64\n", es, next, epoch) != 0 || crn_hist(page.substr(0, page.size() - 3), es, next, epoch) != 0 || crn_hist("", es, next, epoch) != 0) return "the history's other answers";
    if (crn_hist("HIST first=1 count=2 total=2 epoch=1 next=0\nE n=1 kind=sent time=5 amount=1000 after=0 other=- id=-\nE n=2 kind=sent time=6 amount=1000 after=0 other=- id=-\nok\n", es, next, epoch) != 0) return "a page out of its order is taken";
    if (crn_send_word("ok " + id1) != "" || crn_send_word("err pay send: not the home") != "not_home" || crn_send_word("err pay send: the address does not check") != "id"
        || crn_send_word("err pay send: your own address") != "own" || crn_send_word("err pay send: the amount is millionths, 1 or more") != "amount" || crn_send_word("err pay send: held") != "held"
        || crn_send_word("err pay send: a move is pending") != "move" || crn_send_word("err pay send: 8 are waiting") != "waiting" || crn_send_word("err pay send: not signed") != "node"
        || crn_send_word("") != "node" || crn_send_word("err pay: not on") != "node" || crn_send_word("ok short") != "node") return "a send's refusal";
    if (crn_check_word("ok") != "" || crn_check_word("err pay check: the address does not check") != "id" || crn_check_word("err pay check: your own address") != "own"
        || crn_check_word("err dir pay status | ask | address | send ADDRESS AMOUNT | sends | history BEFORE LIMIT") != "old" || crn_check_word("err pay check: dir pay check ADDRESS") != "node"
        || crn_check_word("") != "node" || crn_check_word("err pay: not on") != "node" || crn_check_word("ok asked") != "node" || crn_check_word("ok " + id1) != "node") return "the answer of dir pay check";
    static const char* W[] = {"other", "form", "form", "id", "key", "clock", "late", "replaced", "repeat", "to", "own", "over", "full", "move", "held", "other"};
    for (int i = 0; i < 16; i++) if (strcmp(crn_code_word(i), W[i])) return "a refusal's number";
    uint64_t v = 0;
    if (crn_u64("", v) || crn_u64("-1", v) || crn_u64("1.5", v) || crn_u64("18446744073709551616", v) || !crn_u64("0", v)) return "a figure's form";
    return nullptr;
}

// section 148 (P146): the selftest's line: the PAY line's withheld and hold into what credits.get says; a row's closed fields
static const char* cr_pen_selftest_fail() {
    CrnPay h;
    const string pre = "PAY home=1 registered=1 address=- credits=9000999 confirming=0 held=0 debt=0 ", post = " epoch=2 proven-at=9 asked-at=0 path=direct sends-waiting=0\nok\n";
    if (crn_status(pre + "withheld=4000999 sendable=0 held-from-sending=1 hold=held" + post, h) != 1 || h.hold != "held" || crn_th(h.withheld) != 4000 || crn_th(crn_confirmed(h)) != 5000) return "an amount set aside, in thousandths, down";
    if (crn_status(pre + "withheld=0 sendable=0 held-from-sending=1 hold=held" + post, h) != 1 || h.hold != "held" || crn_th(h.withheld) != 0 || crn_th(crn_confirmed(h)) != 9000) return "a hold with nothing set aside";
    if (crn_status(pre + "withheld=999 sendable=9000000 held-from-sending=0 hold=none" + post, h) != 1 || h.hold != "none" || crn_th(h.withheld) != 0) return "under a thousandth: no amount said";
    if (crn_status(pre + "sendable=0 held-from-sending=1 hold=held" + post, h) != 2) return "a PAY line with no withheld is no reading";
    J x; CrPen p;
    const string dev(16, 'a');
    if (!dn::parse("{\"device\":\"" + dev + "\",\"kind\":\"amount\",\"state\":\"held\",\"credits\":4000,\"until\":1766000000.7,\"evidence\":\"x\"}", x) || !cr_pen_clean(x, p)
        || p.device != dev || p.kind != "amount" || p.state != "held" || p.credits != 4000 || p.until != 1766000000) return "a row of an amount";
    J o = cr_pen_obj(p, "Study PC");
    if (o.o.size() != 6 || o.str("name") != "Study PC" || o.get("evidence")) return "a row's six names and no other";
    if (!dn::parse("{\"kind\":\"out\",\"state\":\"returned\",\"until\":1766000000}", x) || !cr_pen_clean(x, p) || !p.device.empty() || p.credits != 0) return "a row that names no computer";
    static const char* BAD[] = {
        "{\"kind\":\"fine\",\"state\":\"held\",\"credits\":1,\"until\":5}", "{\"kind\":\"amount\",\"state\":\"open\",\"credits\":1,\"until\":5}",
        "{\"kind\":\"amount\",\"state\":\"held\",\"credits\":0,\"until\":5}", "{\"kind\":\"amount\",\"state\":\"held\",\"credits\":1.5,\"until\":5}",
        "{\"kind\":\"out\",\"state\":\"held\",\"credits\":7,\"until\":5}", "{\"kind\":\"amount\",\"state\":\"held\",\"credits\":1}",
        "{\"kind\":\"amount\",\"state\":\"held\",\"credits\":1,\"until\":5,\"device\":\"ABCDEF0123456789\"}", "{\"kind\":\"amount\",\"state\":\"held\",\"credits\":1,\"until\":5,\"device\":7}", "[]"};
    for (auto b : BAD) if (!dn::parse(b, x) || cr_pen_clean(x, p)) return "a row of another form is left out";
    std::vector<CrPen> none, open(1), done(1);
    open[0].state = "held"; done[0].state = "released";
    if (cr_hold_of("", 0, none) != "none" || cr_hold_of("", 1, none) != "held" || cr_hold_of("", 0, open) != "held" || cr_hold_of("", 0, done) != "none"
        || cr_hold_of("move", 0, none) != "move" || cr_hold_of("frozen", 0, none) != "none") return "the hold a reading means";
    return nullptr;
}

// sections 149 and 150 (P147): the selftest's line: the forms of mt-node v9.8v and v9.8w, read by pure functions
static const char* crn_p147_selftest_fail() {
    const string base = "PAY home=0 registered=1 address=" + string(40, 'a') + " credits=90000000 confirming=30000000 held=0 debt=0 withheld=0 sendable=48000000 held-from-sending=0 hold=none epoch=7 proven-at=9 asked-at=9 path=direct sends-waiting=0 key=ok";
    CrnPay u, w, r, bad;
    if (crn_status(base + "\nok\n", u) != 1 || u.w || u.removed || u.reserved != 0 || !u.record.empty() || crn_wants_conf(base + "\nok\n")) return "a PAY line of v9.8u or v9.8v: none of the four words";
    const string wl = base + " removed=0 reserved=12000999 conf-rows=2 record=current\nok\n";
    if (crn_status(wl, w) != 1 || !w.w || w.removed || w.reserved != 12000999 || w.conf_rows != 2 || w.record != "current" || !crn_wants_conf(wl) || crn_says_removed(wl)) return "a PAY line of v9.8w";
    if (crn_th(w.reserved) != 12000 || crn_th(crn_confirmed(w)) != 60000 || crn_can(w, std::vector<CrnSend>(), false) != 48000) return "the reservation: what can be sent is the node's sendable, the large figure not lowered by it";
    const string rl = "PAY home=0 registered=0 address=- credits=0 confirming=0 held=0 debt=0 withheld=0 sendable=0 held-from-sending=0 hold=none epoch=0 proven-at=0 asked-at=0 path=direct sends-waiting=0 key=none removed=1 reserved=0 conf-rows=0 record=none\nok\n";
    if (crn_status(rl, r) != 1 || !r.removed || !crn_says_removed(rl) || crn_wants_conf(rl)) return "a removed computer's PAY line";
    if (crn_status(base + " removed=2 reserved=0 conf-rows=0 record=none\nok\n", bad) != 2 || crn_status(base + " removed=0 reserved=x conf-rows=0 record=none\nok\n", bad) != 2
        || crn_status(base + " removed=0 reserved=0 conf-rows=0 record=later\nok\n", bad) != 1 || !bad.record.empty()) return "a word of the four in another form";
    CrnConf c;
    if (!crn_conf("CONF day=41 until=3542400 amount=50000000\nCONF day=40 until=3456000 amount=30000999\nCONF day=- until=- amount=20000000\nok\n", c) || c.rows.size() != 2
        || c.rows[0].first != 3456000 || c.rows[0].second != 30000999 || c.rows[1].first != 3542400 || c.rest != 20000000) return "the dated amounts, the earliest first, and the rest";
    if (!crn_conf("ok\n", c) || !c.rows.empty() || c.rest != 0) return "no amount being confirmed";
    if (crn_conf("CONF day=40 until=3456000 amount=30\n", c) || crn_conf("", c) || crn_conf("CONF day=40 until=x amount=30\nok\n", c) || crn_conf("CONF day=- until=- amount=5\nCONF day=40 until=3456000 amount=30\nok\n", c)
        || crn_conf("err dir pay status | ask | address | send ADDRESS AMOUNT | sends | history BEFORE LIMIT\n", c) || crn_conf("SEND id=1\nok\n", c)) return "a cut answer, another form, or a node that does not know the question";
    // the history: floor=, earned and spent in v9.8w's form and v9.8v's, the fields dropped at the reader
    const string ch(32, 'c'), tk(32, 'd'), to(40, 'b'), id1(64, '1');
    const string page = "HIST first=4 count=6 total=9 epoch=7 next=0 floor=4\n"
        "E n=9 kind=earned time=864000100 amount=600 after=9 other=- id=- until=10030 wepoch=10000 channel=" + ch + " wu=7000 tier=2 m=3\n"
        "E n=8 kind=earned time=864000050 amount=700 after=8 other=- id=- until=10031 wepoch=10000 channel=" + ch + " wu=9000 tier=1 m=3\n"
        "E n=7 kind=spent time=864000040 amount=2500 after=7 other=- id=- wepoch=10000 ticket=" + tk + " channel=" + ch + " wu=5\n"
        "E n=6 kind=sent time=863990000 amount=2000000 after=6 other=" + to + " id=" + id1 + "\n"
        "E n=5 kind=3 time=863920000 amount=5000 after=5 other=- id=-\n"
        "E n=4 kind=8 time=863900000 amount=5000 after=4 other=- id=-\nok\n";
    std::vector<CrnE> es; uint64_t next = 9, epoch = 0, floor = 0;
    if (crn_hist(page, es, next, epoch, &floor) != 1 || es.size() != 6 || next != 0 || floor != 4) return "a page with its floor";
    if (es[0].kind != "earned" || es[0].until_day != 10030 || es[2].kind != "spent" || es[2].until_day != 0 || es[4].kind != "earned" || es[4].until_day != 0 || es[5].kind != "8") return "earned and spent by name and by number";
    if (!es[0].other.empty() || !es[0].id.empty() || !es[2].id.empty()) return "an earned or spent entry names no other side";
    uint64_t f2 = 9;
    if (crn_hist("HIST first=1 count=0 total=0 epoch=7 next=0\nok\n", es, next, epoch, &f2) != 1 || f2 != 0 || crn_hist("HIST first=1 count=0 total=0 epoch=7 next=0 floor=x\nok\n", es, next, epoch, &f2) != 0) return "a page with no floor=, or one that is not digits";
    if (crn_hist("err pay history: older activity is no longer kept\n", es, next, epoch) != 5 || crn_hist("err pay history: removed\n", es, next, epoch) != 6
        || crn_hist("err pay history: ask the page above it first\n", es, next, epoch) != 4 || crn_hist("err pay history: another word\n", es, next, epoch) != 0) return "the history's new refusals";
    crn_hist(page, es, next, epoch, &floor);
    std::vector<CrRow> rows; double last = -1; bool left = true; int skipped = 0;
    const double now = 10030.0 * 86400.0;   // the first earned entry's day has come, the second's has not
    crn_rows(es, -1, 20, now, rows, last, left, skipped);
    // a day's two earned entries: 600 + 700 millionths = 1 thousandth (each alone is under one); the spent one 2 thousandths
    if (rows.size() != 4 || left || last != 4 || skipped != 1) return "a page's rows and what was skipped";
    if (rows[0].kind != "earned" || rows[0].credits != 1 || rows[0].t != 10000.0 * 86400.0 || rows[0].state != "confirming" || rows[0].until != 10031.0 * 86400.0) return "a day's earned entries added before rounding, the later day of confirmation";
    if (rows[1].kind != "spent" || rows[1].credits != 2 || rows[1].state != "confirmed" || rows[1].until != 0 || rows[2].kind != "sent" || rows[2].peer != to) return "a spent day and a transfer beside it";
    if (rows[3].kind != "earned" || rows[3].credits != 5 || rows[3].state != "confirmed" || rows[3].t != 9999.0 * 86400.0) return "an earned entry of v9.8v: no day of confirmation";
    { J o = cr_row_obj(rows[0]);   // CRD-I21: a row's names are the page's own and no other
      for (auto& kv : o.o) if (kv.first != "t" && kv.first != "kind" && kv.first != "credits" && kv.first != "state" && kv.first != "until") return "a field of an entry reached a row"; }
    // a full answer still takes the rest of its last row's day, and stops before the next row
    crn_rows(es, -1, 1, now, rows, last, left, skipped);
    if (rows.size() != 1 || rows[0].credits != 1 || last != 8 || !left) return "a day split between two answers";
    crn_rows(es, 8, 2, now, rows, last, left, skipped);
    if (rows.size() != 2 || rows[0].kind != "spent" || rows[1].kind != "sent" || last != 6 || !left) return "the answer below it";
    crn_rows(es, 5, 20, now, rows, last, left, skipped);
    if (!rows.empty() || left || skipped != 1 || last != 4) return "the last entries, of a kind with no row";
    return nullptr;
}

// section 154 (P148): the selftest's line: the forms of mt-node v9.8x, read by pure functions
static const char* crn_p148_selftest_fail() {
    const string base = "PAY home=1 registered=1 address=" + string(40, 'a') + " credits=90000000 confirming=0 held=0 debt=0 withheld=4000999 sendable=0 held-from-sending=1 hold=held epoch=7 proven-at=9 asked-at=9 path=direct sends-waiting=0 key=ok removed=0 reserved=0 conf-rows=0 record=current";
    CrnPay w, x, bad;
    if (crn_status(base + "\nok\n", w) != 1 || !w.w || w.x || w.pens != 0 || w.kept_out != 0 || crn_wants_pens(base + "\nok\n")) return "a PAY line of v9.8w: neither word, the line never asked";
    const string xl = base + " kept-out=20450 penalties=2\nok\n";
    if (crn_status(xl, x) != 1 || !x.x || x.pens != 2 || x.kept_out != 20450 || !crn_wants_pens(xl) || crn_wants_pens(base + " kept-out=0 penalties=0\nok\n")) return "a PAY line of v9.8x";
    if (crn_status(base + " kept-out=0 penalties=x\nok\n", bad) != 2 || crn_status(base + " kept-out=soon penalties=1\nok\n", bad) != 2 || crn_status(base + " kept-out=47483 penalties=1\nok\n", bad) != 2) return "a word of the two that is not digits, or a day past 2100";
    const string k1(64, '1'), k2(64, '2');
    const string l1 = "PEN device=" + k1 + " level=3 state=held withheld=0 until=1766966400 applied=20440 changed=20441\n";
    const string l2 = "PEN device=- level=4 state=returned withheld=4000999 until=1766880000 applied=20430 changed=20449\n";
    const string l3 = "PEN device=" + k2 + " level=4 state=released withheld=2500000 until=1766880000 applied=20431 changed=20449\n";
    const string l4 = "PEN device=" + k2 + " level=4 state=held withheld=1000000 until=1767052800 applied=20445 changed=20445 later=word\n";
    std::vector<CrPen> v; int tiny = 9;
    if (!crn_pens(l1 + l2 + l3 + l4 + "ok\n", v, &tiny) || v.size() != 4 || tiny != 0) return "four records read";
    // the newest change first: l3 (20449, applied 20431) before l2 (20449, applied 20430), then l4, then l1
    if (v[0].device != string(16, '2') || v[0].kind != "amount" || v[0].state != "released" || v[0].credits != 2500 || v[0].ended != 20449.0 * 86400.0) return "a released amount, the day it changed";
    if (!v[1].device.empty() || v[1].state != "returned" || v[1].credits != 4000 || v[1].until != 1766880000.0 || v[1].ended != 20449.0 * 86400.0) return "a record of no known computer, its amount in thousandths, down";
    if (v[2].state != "held" || v[2].credits != 1000 || v[2].ended != 0 || v[3].kind != "out" || v[3].device != string(16, '1') || v[3].credits != 0 || v[3].until != 1766966400.0 || v[3].ended != 0) return "a held row has no day of its end; a row kept out has no amount";
    { J o = cr_pen_obj(v[2], ""); if (o.o.size() != 6 || o.get("ended")) return "a held row's six names"; J o2 = cr_pen_obj(v[0], "PC"); if (o2.o.size() != 7 || o2.num("ended", 0) != 20449.0 * 86400.0) return "an ended row's seventh name"; }
    if (!crn_pens("ok\n", v) || !v.empty()) return "no record";
    if (!crn_pens("PEN device=- level=5 state=held withheld=0 until=9 applied=1 changed=1\nPEN device=- level=4 state=frozen withheld=5000 until=9 applied=1 changed=1\n" + l1 + "ok\n", v) || v.size() != 1 || v[0].kind != "out") return "a later level or state: that row alone left out";
    if (!crn_pens("PEN device=- level=4 state=held withheld=999 until=9 applied=1 changed=1\nPEN device=- level=4 state=held withheld=0 until=9 applied=1 changed=1\nok\n", v, &tiny) || !v.empty() || tiny != 2) return "an amount under a thousandth has no row";
    if (crn_pens(l1, v) || crn_pens("", v) || crn_pens("err pay penalties: not read yet\n", v) || crn_pens("SEND id=1\nok\n", v) || crn_pens("PEN device=zz level=3 state=held withheld=0 until=9 applied=1 changed=1\nok\n", v)
        || crn_pens("PEN device=- level=3 state=held withheld=x until=9 applied=1 changed=1\nok\n", v) || crn_pens("PEN device=- level=3 state=held withheld=0 until=0 applied=1 changed=1\nok\n", v)
        || crn_pens("PEN device=- state=held withheld=0 until=9 applied=1 changed=1\nok\n", v)
        || crn_pens("err dir pay status | ask | address | send ADDRESS AMOUNT | sends | history BEFORE LIMIT | confirming | penalties | work | counts\n", v)) return "a cut answer, another form, not read yet, or the usage line: not known";
    { string many; for (int i = 0; i < 20; i++) many += "PEN device=- level=3 state=held withheld=0 until=9 applied=1 changed=" + std::to_string(i + 1) + "\n";
      if (!crn_pens(many + "ok\n", v) || v.size() != 16) return "16 rows at most"; }
    // a computer kept out (154.4): by its own row while the day is ahead; this computer by the node's word too
    crn_pens(l1 + l4 + "ok\n", v);
    const double now = 1766900000.0, ko = 20452.0 * 86400.0;
    if (cr_out_until_of(v, string(16, '1'), false, 0, now) != 1766966400.0 || cr_out_until_of(v, string(16, '2'), false, 0, now) != 0 || cr_out_until_of(v, string(16, '1'), false, 0, 1766966400.0) != 0
        || cr_out_until_of(v, string(16, '3'), true, ko, now) != ko || cr_out_until_of(v, string(16, '3'), false, ko, now) != 0
        || cr_out_until_of(v, string(16, '3'), true, ko, ko) != 0 || cr_out_until_of(v, "", false, 0, now) != 0) return "a computer kept out until a day, and no longer after it";
    // the history's four kinds by the node's words; their tails dropped; v9.8w's numbers still unknown kinds
    const string pen(32, 'e');
    const string page = "HIST first=1 count=6 total=6 epoch=7 next=0 floor=1\n"
        "E n=6 kind=share time=864000500 amount=3000 after=9 other=- id=- share=finders pen=" + pen + "\n"
        "E n=5 kind=split time=864000400 amount=4000999 after=8 other=- id=- pen=" + pen + " device=" + k1 + " level=4 until=1766880000\n"
        "E n=4 kind=given-back time=864000300 amount=2000 after=7 other=- id=- pen=" + pen + " device=- level=4 until=1766880000\n"
        "E n=3 kind=held time=864000200 amount=5000 after=7 other=- id=- pen=" + pen + " device=" + k1 + " level=4 until=1766880000\n"
        "E n=2 kind=6 time=864000100 amount=5000 after=7 other=- id=-\n"
        "E n=1 kind=aside time=864000000 amount=5000 after=7 other=- id=-\nok\n";
    std::vector<CrnE> es; uint64_t next = 9, epoch = 0, floor = 0;
    if (crn_hist(page, es, next, epoch, &floor) != 1 || es.size() != 6 || es[0].kind != "part" || es[1].kind != "gone" || es[2].kind != "back" || es[3].kind != "aside" || es[4].kind != "6" || es[5].kind != "-") return "the four kinds by the node's words";
    for (auto& en : es) if (!en.other.empty() || !en.id.empty() || en.until_day != 0) return "a tail of the four kinds was kept";
    std::vector<CrRow> rows; double last = -1; bool left = true; int skipped = 0;
    crn_rows(es, -1, 20, 864001000.0, rows, last, left, skipped);
    if (rows.size() != 4 || skipped != 2 || rows[0].kind != "part" || rows[0].credits != 3 || rows[0].t != 864000500.0 || rows[1].kind != "gone" || rows[1].credits != 4000 || rows[2].kind != "back" || rows[3].kind != "aside" || rows[3].credits != 5) return "the four rows, an entry each";
    for (auto& r : rows) { J o = cr_row_obj(r); for (auto& kv : o.o) if (kv.first != "t" && kv.first != "kind" && kv.first != "credits" && kv.first != "state") return "a field of a second look's entry reached a row"; }
    if (!cr_kind("aside") || !cr_kind("part") || cr_kind("given-back") || cr_kind("split")) return "the stand-in's kinds";
    return nullptr;
}

static CrnPay g_crn;                          // the last PAY line of this run
static bool g_crn_have = false;               // one was read
static bool g_crn_answered = false;           // this node answered `dir pay status` at all
static bool g_crn_stale_ev = false;           // the node's last word was `stale` (an answer refused), and no proof came after
static std::vector<CrnSend> g_crn_sends;
static unsigned long g_crn_pid = 0;
static std::future<string> g_crn_ask, g_crn_hask;
static bool g_crn_want = false, g_crn_stale_said = false, g_crn_watch_was = false, g_crn_rows_said = false, g_crn_probe_said = false;
static uint64_t g_crn_next = 0, g_crn_ask_next = 0;
static string g_crn_sig;                      // what the pages were last told of (the two answers, whole)
// the history read so far, newest first (15.5: pages from the newest down, each proven by the one above)
static std::vector<CrnE> g_crn_h;
static bool g_crn_h_loaded = false, g_crn_h_fail = false;
static uint64_t g_crn_h_next = 0, g_crn_h_epoch = 0;   // next: the BEFORE of the page below what is held; 0: none
static double g_crn_h_want = -1;              // a page being read: its BEFORE; -1 none
static uint64_t g_crn_h_since = 0, g_crn_h_retry = 0;
static const int CRN_PAGE = 50;
// sections 149 to 151 (P147)
static uint64_t g_crn_h_floor = 0;           // 149.4: the first entry the ledger still keeps, as the node said it; 0 or 1: nothing dropped
static CrnConf g_crn_conf;                    // 149.3: the dated amounts of the last reading
static bool g_crn_conf_have = false;          // ... and whether that reading had them (CRD-I23)
static bool g_crn_w_said = false;
static bool crn_removed_now() { return !g_cr && g_crn_on && g_crn_have && g_crn.removed; }   // section 151: the node's own word, checked there (PAYR-I1)
// section 154 (P148)
static std::vector<CrPen> g_crn_pens;         // 154.3: the rows of the last reading
static bool g_crn_pens_have = false;          // ... and whether that reading had them (PV-I6)
static bool g_crn_x_said = false, g_crn_small_said = false;
static string g_crn_pens_sig;                 // what My computers' watchers were last told of
// sections 164, 165 (P150)
static std::vector<CrnCount> g_crn_work;      // 164.1: the days of the last reading
static bool g_crn_work_have = false;          // ... and whether that reading had them (WK-I3)
static bool g_crn_work_off = false;           // this node said work is not on, or has no such line: not asked again (WK-I2)
static bool g_crn_work_said = false;
static double g_crn_denied = -1;              // 165.1: the WORK line's denied-own of the last reading; -1: not said
// section 171 (P151)
static std::vector<CrnDen> g_crn_down;        // the rows of this node's run's last answer to `dir pay denied own`
static bool g_crn_down_have = false;          // ... and whether one was read in this run
static long long g_crn_down_n = -1;           // how many rows it gave; -1: none read yet (171.1)
static bool g_crn_down_off = false;           // this node said it has no such rows: not asked again (DO-I2)
static bool g_crn_down_want = false;          // the node's event `denied` came since the last asking
static bool g_crn_down_said = false;
static void crn_down_drop() { g_crn_down.clear(); g_crn_down_have = false; g_crn_down_n = -1; }
// section 174.5 (P153)
static CrnKinds g_crn_kinds;                  // the sums of the last reading that asked for them
static int g_crn_kinds_off = 0;               // the forms this node said it does not have: 1 seeding, 2 relay, 4 directory (KN-I2)
static uint64_t g_crn_kinds_next = 0;         // the next reading that asks (600 s apart, KN-I3)
static bool g_crn_kinds_said = false;
// the node's rows for My computers (154.4); false: no reading to speak from
static bool crn_pens_of(std::vector<CrPen>& out, double& kept_out_until) {
    if (!g_crn_on || !g_crn_have || g_crn.removed) return false;
    out = g_crn_pens;
    kept_out_until = g_crn.x ? (double)g_crn.kept_out * 86400.0 : 0.0;
    return true;
}

static bool crn_node_up() { Child* n = node_child(); return n && n->st == CS::UP && n->proc.running(); }
static bool crn_stale() {
    if (!crn_node_up() || g_crn.path == "none" || g_crn_stale_ev) return true;
    return g_crn.asked_at > g_crn.proven_at && unix_now() - (double)g_crn.asked_at > 60;   // a question out for a minute with no proof after it
}
static void crn_h_drop() { g_crn_h.clear(); g_crn_h_loaded = false; g_crn_h_fail = false; g_crn_h_next = 0; g_crn_h_want = -1; g_crn_h_floor = 0; }
static void crn_h_start(double before) {
    if (g_crn_h_want >= 0) return;
    g_crn_h_want = before; g_crn_h_since = mono_ms(); g_crn_h_retry = 0;
}
// the node's `pay` event (15.6): what "balance", "history", "stale", or "send" with its state. No figure rides it
static void crn_event(const J& e) {
    if (g_cr) return;
    const string what = e.str("what");
    if (what == "stale") g_crn_stale_ev = true;
    else if (what == "history" || what == "floor") { g_crn_h_retry = 0; return; }   // 149.4: `floor`: the question brought the floor and no page; asked again, the node says so in words
    else if (what == "removed") { crn_h_drop(); cr_draft_end(); }                   // section 151: the PAY line is read again below
    else if (what == "tickets" || what == "work" || what == "denied") { if (what == "denied") g_crn_down_want = true; /* 171.1 (P151) */ if (g_crn_work_off) return; }   // 164.1 (P150): the count of work is read again below; a node with work not on is asked nothing
    else if (what == "params" || what == "evidence") return;                        // 165.1 (P150): read past: nothing follows here
    // what "penalty" (154.6; mt-node v9.8x): a record appeared, changed or left: the PAY line and the rows are read again below
    else if (what == "send" && e.str("state") == "applied") crn_h_drop();   // the ledger's own entry replaces the engine's row
    g_crn_want = true;
}
static J crn_get_obj() {
    J r = J::obj();
    const CrnPay& p = g_crn;
    if (g_crn_have && p.removed) {   // section 151 (RM-I1): this computer was removed by its owner: no figure, no address, nothing else
        r.set("confirmed", J()); r.set("confirming", J::arr()); r.set("confirming_total", J()); r.set("confirming_undated", J()); r.set("staked", J());
        r.set("proven", false); r.set("proof_age_s", J()); r.set("id", J()); r.set("link", J()); r.set("home", false); r.set("as_of", J());
        r.set("stale", false); r.set("registered", false); r.set("hold", "none"); r.set("withheld", J()); r.set("penalties", J::arr()); r.set("key", J());
        r.set("can_send", J()); r.set("sending", J()); r.set("reserved", J()); r.set("removed", true);
        r.set("debt", J()); r.set("denied", J()); r.set("work", J());   // 164.2, 165.1
        r.set("denied_own", J());                                       // 171.3 (P151)
        r.set("kinds_local", J());                                      // 174.5 (P153)
        return r;
    }
    const bool have = g_crn_have, stale = crn_stale();
    r.set("confirmed", have ? J(crn_th(crn_confirmed(p))) : J());
    {   // section 150.3 (P147): the dated amounts of the node's CONF lines, the earliest first, and the undated rest.
        // With no CONF answer of this reading the list is empty and the rest is not known (CRD-I23); a node that says
        // conf-rows=0 has no dated amount and all of `confirming` is undated
        J list = J::arr(); J rest;
        if (have && g_crn_conf_have) {
            for (auto& x : g_crn_conf.rows) if (crn_th(x.second) >= 1) { J o = J::obj(); o.set("credits", crn_th(x.second)); o.set("until", (double)x.first); list.push(o); }
            rest = J(crn_th(g_crn_conf.rest));
        } else if (have && p.w && p.conf_rows == 0) rest = J(crn_th(p.confirming));
        r.set("confirming", list); r.set("confirming_undated", rest);
    }
    r.set("confirming_total", have ? J(crn_th(p.confirming)) : J());
    r.set("reserved", have && p.w ? J(crn_th(p.reserved)) : J());   // section 150.2: kept for the owner's own questions; null: the node does not say
    r.set("removed", false);
    r.set("staked", have ? J(crn_th(p.held)) : J());
    const bool proven = have && p.registered && p.proven_at > 0;
    r.set("proven", proven);
    r.set("proof_age_s", proven ? J(std::max(0.0, std::floor(unix_now() - (double)p.proven_at))) : J());
    r.set("id", have && !p.address.empty() ? J(p.address) : J());
    { string l = have ? dnlink::credits_make(p.address) : string(); r.set("link", l.empty() ? J() : J(l)); }   // 142.2
    r.set("home", owner_exists() && (!have || p.home));
    r.set("as_of", have && p.proven_at > 0 ? J((double)p.proven_at) : J());
    r.set("stale", !have || stale);
    r.set("registered", have && p.registered);
    r.set("hold", have ? p.hold : string("none"));
    r.set("withheld", have ? J(crn_th(p.withheld)) : J());   // section 148.2 (P146): thousandths set aside; the node names no computer, date or state
    {   // section 154.4 (P148): the rows of the node's PEN lines of this reading, or none (PV-I6); each computer's name from My computers
        J pens = J::arr();
        if (have && g_crn_pens_have) for (auto& pn : g_crn_pens) {
            string name;
            if (!pn.device.empty()) for (auto& d : g_devs) if (d.key.compare(0, 16, pn.device) == 0) name = d.name;
            pens.push(cr_pen_obj(pn, name));
        }
        r.set("penalties", pens);
    }
    r.set("key", have && !p.key.empty() ? J(p.key) : J());   // 144.1
    r.set("can_send", have ? J(crn_can(p, g_crn_sends, stale)) : J());
    r.set("sending", have ? J(crn_th(crn_out(g_crn_sends))) : J());
    r.set("debt", have ? J(crn_th(p.debt)) : J());                          // 165.1 (P150): how far below zero the balance is
    r.set("denied", have && g_crn_denied >= 0 ? J(g_crn_denied) : J());     // 165.1: null: the node does not say
    r.set("work", have && g_crn_work_have ? crn_work_obj(g_crn_work) : J());   // 164.2: this reading's or none (WK-I3)
    r.set("denied_own", have && g_crn_down_have ? crn_denied_obj(g_crn_down, unix_now()) : J());   // 171.3 (P151): a line a reason, within 7 days; null: never read in this node's run
    r.set("kinds_local", have && g_crn_work_have ? crn_kinds_obj(g_crn_kinds) : J());   // 174.5 (P153): the node's own sums of the other kinds of work; no page shows them
    return r;
}
// each supervisor turn (from cr_look, no test's file given)
static void crn_look() {
    Child* n = node_child();
    const bool up = n && n->st == CS::UP && n->proc.running() && devs_paired();
    const uint64_t now = mono_ms();
    const bool on_was = g_crn_on;
    if (!up) {
        if (g_crn_ask.valid() && g_crn_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) g_crn_ask.get();
        if (g_crn_hask.valid() && g_crn_hask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) g_crn_hask.get();
        if (g_crn_pid) { g_crn_pid = 0; g_crn_answered = false; crn_h_drop(); if (g_crn_on && cr_watched()) cr_notify(); }   // the last reading stays, stale
        return;
    }
    if (n->proc.pid() != g_crn_pid) { g_crn_pid = n->proc.pid(); g_crn_want = true; g_crn_answered = false; g_crn_stale_ev = false; g_crn_ask_next = 0; crn_h_drop();
                                      g_crn_work_off = false; g_crn_work.clear(); g_crn_work_have = false; g_crn_denied = -1;
                                      g_crn_down_off = false; g_crn_down_want = false; crn_down_drop();
                                      g_crn_kinds = CrnKinds(); g_crn_kinds_off = 0; g_crn_kinds_next = 0; }   // 174.5 (KN-I2): a new node is asked once more   // 164 (WK-I2), 171 (DO-I2): a new node is asked once more
    const bool watched = g_crn_on && cr_watched();
    if (g_crn_ask.valid() && g_crn_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_crn_ask.get();
        size_t cut = got.find('\x01');
        string st = got.substr(0, cut), sends = cut == string::npos ? string() : got.substr(cut + 1), conf, pens;
        { size_t c2 = sends.find('\x01'); if (c2 != string::npos) { conf = sends.substr(c2 + 1); sends.resize(c2); } }   // 149.3: the CONF lines of the same reading
        { size_t c3 = conf.find('\x01'); if (c3 != string::npos) { pens = conf.substr(c3 + 1); conf.resize(c3); } }      // 154.3 (P148): the PEN lines of the same reading
        string wq, wch, wl;   // 164.1 (P150): the count of work, each day's list, the WORK line, of the same reading
        { size_t c4 = pens.find('\x01'); if (c4 != string::npos) { wq = pens.substr(c4 + 1); pens.resize(c4); } }
        { size_t c5 = wq.find('\x01'); if (c5 != string::npos) { wch = wq.substr(c5 + 1); wq.resize(c5); } }
        { size_t c6 = wch.find('\x01'); if (c6 != string::npos) { wl = wch.substr(c6 + 1); wch.resize(c6); } }
        string dq;            // section 171 (P151): "1" and the answer of `dir pay denied own` when this reading asked it, else "0"
        { size_t c7 = wl.find('\x01'); if (c7 != string::npos) { dq = wl.substr(c7 + 1); wl.resize(c7); } }
        string kq;            // section 174.5 (P153): "1" and the three forms' answers, \x02 between, when this reading asked them
        { size_t c8 = dq.find('\x01'); if (c8 != string::npos) { kq = dq.substr(c8 + 1); dq.resize(c8); } }
        string wsig;
        CrnPay p;
        int k = crn_status(st, p);
        if (k == 0) {
            g_crn_answered = true;
            if (g_crn_on) LOG.line("CREDITS", "the node has no path to the ledger of credits: the place is away (138.11)");
            g_crn_on = false; g_crn_have = false; g_crn_sends.clear(); crn_h_drop(); cr_draft_end();
            g_crn_pens.clear(); g_crn_pens_have = false;
            g_crn_work.clear(); g_crn_work_have = false; g_crn_denied = -1;
            crn_down_drop();
        } else if (k == 1 || k == 2) {
            g_crn_answered = true;
            if (!g_crn_on) LOG.line("CREDITS", "the node has a path to the ledger of credits: the four ops are answered from it (138.11)");
            g_crn_on = true;
            if (k == 1) {
                if (g_crn_have && p.proven_at > g_crn.proven_at) g_crn_stale_ev = false;   // a proof after the refused answer
                if (g_crn_h_loaded && p.epoch != g_crn_h_epoch) crn_h_drop();              // another root: its history is read again
                const bool removed_was = g_crn_have && g_crn.removed;
                g_crn = p; g_crn_have = true;
                if (!p.key.empty()) devs_replaced_set(p.key == "replaced", "the PAY line");   // 144.3
                std::vector<CrnSend> sv;
                if (crn_sends(sends, sv)) g_crn_sends = std::move(sv);
                // sections 149.2, 149.3 (P147): the dated amounts are this reading's or none (CRD-I23)
                CrnConf cf;
                g_crn_conf_have = p.w && p.conf_rows > 0 && crn_conf(conf, cf);
                g_crn_conf = g_crn_conf_have ? std::move(cf) : CrnConf();
                if (p.w && !g_crn_w_said) { g_crn_w_said = true; LOG.line("CREDITS", "the node says what is kept for questions, the dated amounts and a removal (149.1): read"); }
                // sections 154.2, 154.3 (P148): the rows of a check are this reading's or none (PV-I6). PV-I4: the log
                // says that rows were read and how many had no figure, never an amount, a day or a computer
                {
                    std::vector<CrPen> pv; int tiny = 0;
                    const bool asked = p.x && !p.removed && p.pens > 0;
                    g_crn_pens_have = p.x && !p.removed && (p.pens == 0 || crn_pens(pens, pv, &tiny));
                    g_crn_pens = g_crn_pens_have ? std::move(pv) : std::vector<CrPen>();
                    if (p.x && !g_crn_x_said) { g_crn_x_said = true; LOG.line("CREDITS", "the node says the records of a second look at this owner's computers' work (154.1): read"); }
                    {   // said once while it lasts, not at every reading
                        static bool fail_said = false;
                        if (asked && !g_crn_pens_have && !fail_said) LOG.line("CREDITS", "the node's records of a second look were not read in this reading (another form, cut, or not read there yet): the page says what the PAY line says (154.3)");
                        fail_said = asked && !g_crn_pens_have;
                    }
                    if (tiny && !g_crn_small_said) { g_crn_small_said = true; LOG.line("CREDITS", std::to_string(tiny) + " record(s) of a second look left out: no amount of a thousandth or more to show (154.3)"); }
                    char ko[32]; snprintf(ko, sizeof ko, "|%d|%llu", p.x ? 1 : 0, (unsigned long long)p.kept_out);
                    const string psig = pens + ko;
                    if (psig != g_crn_pens_sig) { g_crn_pens_sig = psig; devs_notify(); }   // 154.4: My computers' rows follow at the change (148.6's named gap)
                }
                {   // sections 164.1, 165.1 (P150): the count of work is this reading's or none (WK-I3). WK-I1: of a
                    // day's list the kinds alone are kept; the log says that a count was read, never a figure
                    std::vector<CrnCount> cs;
                    const int wk = p.removed || wq.empty() ? -1 : crn_counts(wq, cs);
                    if (wk == 0) {
                        if (!g_crn_work_off) LOG.line("CREDITS", "the node counts no work here (not on, or a node with no such line): not asked again until it starts again (164.1)");
                        g_crn_work_off = true;
                    }
                    if (wk == 1) {
                        size_t at = 0;
                        while (at < wch.size()) {
                            size_t e2 = wch.find('\x02', at); if (e2 == string::npos) e2 = wch.size();
                            const string one = wch.substr(at, e2 - at); at = e2 + 1;
                            const size_t nl = one.find('\n');
                            uint64_t ep = 0;
                            if (nl == string::npos || !crn_u64(one.substr(0, nl), ep)) continue;
                            for (auto& c2 : cs) if (c2.epoch == ep) c2.kinds = crn_counts_ch(one.substr(nl + 1), ep, c2.k);
                        }
                        if (!g_crn_work_said) { g_crn_work_said = true; LOG.line("CREDITS", "the node says its count of this computer's work (164.1): read"); }
                    }
                    g_crn_work_have = wk == 1;
                    g_crn_work = g_crn_work_have ? std::move(cs) : std::vector<CrnCount>();
                    if (!g_crn_work_have) g_crn_kinds = CrnKinds();
                    else if (!kq.empty() && kq[0] == '1') {   // section 174.5 (P153): KN-I1: the log says which forms were read, never a figure
                        CrnKinds kk; size_t at = 1; int form = 0, read = 0;
                        while (form < 3) {
                            size_t e3 = kq.find('\x02', at); if (e3 == string::npos) e3 = kq.size();
                            const string one = at <= kq.size() ? kq.substr(at, e3 - at) : string();
                            at = e3 + 1;
                            if (!(g_crn_kinds_off & (1 << form))) {
                                const int kr = one.empty() ? -1 : crn_kinds_read(one, form, kk);
                                if (kr == 0) { g_crn_kinds_off |= 1 << form; if (form == 0) g_crn_kinds_off = 7; LOG.line("CREDITS", string("the node does not say its sums of ") + (form == 0 ? "the seeding work (and so none)" : form == 1 ? "the relay work" : "the directory work") + " (not on, or a node with no such form): not asked again until it starts again (174.5)"); }
                                if (kr == 1) read |= 1 << form;
                            }
                            form++;
                        }
                        g_crn_kinds = kk;
                        if (read && !g_crn_kinds_said) { g_crn_kinds_said = true; LOG.line("CREDITS", "the node says its own sums of the seeding, relay or directory work (174.5): read; no page shows them"); }
                    }
                    g_crn_denied = wk == 1 ? crn_denied_own(wl) : -1;
                    wsig = g_crn_work_have ? dn::dump(crn_work_obj(g_crn_work)) : string("-");
                    char dn_[32]; snprintf(dn_, sizeof dn_, "|%.0f", g_crn_denied); wsig += dn_;
                }
                {   // section 171 (P151): this computer's own denied tickets, when this reading asked for them. DO-I1: the
                    // log says that rows were read, never an id, a figure or a day
                    if (p.removed) crn_down_drop();
                    else if (!dq.empty() && dq[0] == '1') {
                        std::vector<CrnDen> dv;
                        const int dk = crn_denied_rows(dq.substr(1), dv);
                        if (dk == 0) {
                            if (!g_crn_down_off) LOG.line("CREDITS", "the node names no credits kept here that the network stopped accepting (not on, or a node with no such line): not asked again until it starts again (171.2)");
                            g_crn_down_off = true; crn_down_drop();
                        } else if (dk == 1) {
                            g_crn_down_n = (long long)dv.size(); g_crn_down = std::move(dv); g_crn_down_have = true;
                            if (!g_crn_down_said) { g_crn_down_said = true; LOG.line("CREDITS", "the node says which credits kept on this computer the network stopped accepting, and why (171.2): read"); }
                        } else g_crn_down_want = true;   // not known: asked again at the next reading
                    }
                    if (g_crn_down_have) wsig += "|" + dn::dump(crn_denied_obj(g_crn_down, unix_now()));
                }
                if (p.removed != removed_was) {   // section 151: said once each way; the figures, the history and a draft go with it (RM-I1)
                    LOG.line("CREDITS", p.removed ? "the node says this computer was removed by its owner: nothing more is asked of it about credits (151)" : "the node no longer says this computer was removed");
                    if (p.removed) { crn_h_drop(); cr_draft_end(); g_crn_sends.clear(); g_crn_pens.clear(); g_crn_pens_have = false; }
                    devs_notify();   // My computers' page of a removed computer follows this word too
                }
            }
            string sig = st + sends + conf + pens + wsig;   // (164: the rows a page would get, never a day's list itself)
            if (sig != g_crn_sig) { g_crn_sig = sig; if (watched) cr_notify(); }
        }
    }
    if (g_crn_on != on_was) notify("credits", J(cr_on()));   // a fact, no figure: the page asks credits.get (138.11)
    // a page of the history: asked, waited for (the event, or 5 s), 30 s at most
    if (g_crn_hask.valid() && g_crn_hask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_crn_hask.get();
        std::vector<CrnE> es; uint64_t next = 0, epoch = 0, floor = 0;
        int k = g_crn_h_want < 0 ? -1 : crn_hist(got, es, next, epoch, &floor);
        if (k == 1) {
            uint64_t low = g_crn_h.empty() ? UINT64_MAX : g_crn_h.back().n;
            if (g_crn_h_want == 0) { g_crn_h.clear(); low = UINT64_MAX; }
            for (auto& e : es) if (e.n < low && g_crn_h.size() < 4096) { g_crn_h.push_back(e); low = e.n; }
            g_crn_h_loaded = true; g_crn_h_fail = false; g_crn_h_next = next; g_crn_h_epoch = epoch; g_crn_h_want = -1;
            g_crn_h_floor = floor;   // 149.4
            cr_notify();
        } else if (k == 5) {   // 149.4: every entry below is gone: the history ends where it is held; nothing below is asked again
            if (g_crn_h_floor < 2) g_crn_h_floor = 2;   // the node refuses only below a floor above 1; its number is not in the refusal
            g_crn_h_loaded = true; g_crn_h_fail = false; g_crn_h_next = 0; g_crn_h_want = -1;
            cr_notify();
        } else if (k == 6) {   // section 151: removed: no history; the PAY line says it at the next reading
            crn_h_drop(); g_crn_h_loaded = true; g_crn_want = true;
            cr_notify();
        } else if (k == 4) {   // the node lost its marks: from the top again
            crn_h_drop(); cr_notify();
        } else if (k == 0) {
            g_crn_h_want = -1; g_crn_h_fail = true;
            LOG.line("CREDITS", "a page of the history was not given by the node");
            cr_notify();
        }
    }
    if (g_crn_h_want >= 0 && now - g_crn_h_since > scaled(30)) {
        g_crn_h_want = -1; g_crn_h_fail = true;
        LOG.line("CREDITS", "a page of the history did not come in time");
        cr_notify();
    }
    string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
    const bool gone = g_crn_have && g_crn.removed;   // section 151 (CRD-I22): a removed computer asks the node nothing but the PAY line
    if (gone) g_crn_h_want = -1;
    if (g_crn_h_want >= 0 && !g_crn_hask.valid() && now >= g_crn_h_retry) {
        g_crn_h_retry = now + scaled(5);
        char line[96]; snprintf(line, sizeof line, "dir pay history %.0f %d", g_crn_h_want, CRN_PAGE);
        string l = line;
        g_crn_hask = std::async(std::launch::async, [host, port, tok, l] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\n" + l + "\n", got, 2000); return got; });
    }
    // the node is asked to ask the ledger when a page begins to watch, and every 600 s while one watches
    if (watched && !gone && (!g_crn_watch_was || now >= g_crn_ask_next)) { g_crn_ask_next = now + scaled(600); devs_fire("dir pay ask"); g_crn_want = true; }
    g_crn_watch_was = watched;
    if (watched && g_crn_have) { bool s = crn_stale(); if (s != g_crn_stale_said) { g_crn_stale_said = s; cr_notify(); } }   // stale by the clock alone
    if (!g_crn_ask.valid() && (g_crn_want || (!g_crn_answered && now >= g_crn_next) || (watched && now >= g_crn_next))) {
        g_crn_want = false; g_crn_next = now + scaled(g_crn_answered ? 30 : 5);
        const bool work = !g_crn_work_off;   // 164.1 (WK-I2)
        const bool down_off = g_crn_down_off, down_ev = g_crn_down_want; const long long down_held = g_crn_down_n;   // 171.1 (P151)
        g_crn_down_want = false;
        const int kinds_off = g_crn_kinds_off; const bool kinds = work && kinds_off != 7 && now >= g_crn_kinds_next;   // 174.5 (P153): KN-I3
        if (kinds) g_crn_kinds_next = now + scaled(600);
        g_crn_ask = std::async(std::launch::async, [host, port, tok, work, down_off, down_ev, down_held, kinds, kinds_off] {
            string a, b, c;
            dnos::tcp_talk(host, port, "auth " + tok + "\ndir pay status\n", a, 2000);
            if (a.rfind("PAY ", 0) == 0 && !crn_says_removed(a)) dnos::tcp_talk(host, port, "auth " + tok + "\ndir pay sends\n", b, 2000);   // (CRD-I22)
            // 149.2, 149.3 (P147): the dated amounts, asked only of a node whose PAY line says it has some (v9.8w's
            // conf-rows= above 0): an older node is never sent the question
            if (a.rfind("PAY ", 0) == 0 && crn_wants_conf(a)) dnos::tcp_talk(host, port, "auth " + tok + "\ndir pay confirming\n", c, 2000);
            // 154.2, 154.3 (P148): the records of a second look, asked only of a node whose PAY line counts some
            // (v9.8x's penalties= above 0): an older node is never sent the question
            string d;
            if (a.rfind("PAY ", 0) == 0 && crn_wants_pens(a)) dnos::tcp_talk(host, port, "auth " + tok + "\ndir pay penalties\n", d, 2000);
            // 164.1 (P150): the node's count of this computer's work; of a node that counts, the three newest days'
            // lists and the WORK line. A node that says work is not on is not asked again (the flag above)
            string e, f, h, dq = "0", kq;
            if (work && a.rfind("PAY ", 0) == 0 && !crn_says_removed(a)) {
                dnos::tcp_talk(host, port, "auth " + tok + "\ndir pay counts\n", e, 2000);
                std::vector<CrnCount> cs;
                if (crn_counts(e, cs) == 1) {
                    int asked = 0;
                    for (auto& x : cs) {
                        if (asked >= 3) break;
                        if (!x.pieces) continue;
                        string one;
                        dnos::tcp_talk(host, port, "auth " + tok + "\ndir pay counts " + std::to_string((unsigned long long)x.epoch) + "\n", one, 2000);
                        f += std::to_string((unsigned long long)x.epoch) + "\n" + one + string(1, '\x02');
                        asked++;
                    }
                    dnos::tcp_talk(host, port, "auth " + tok + "\ndir pay work\n", h, 2000);
                    // 171.1 (P151): this computer's own denied tickets, only of a node whose WORK line counts them, and
                    // only at the event, once after its start, or when the count is above the rows held
                    if (crn_denied_ask(down_off, down_ev, crn_denied_own(h), down_held)) { string dd; dnos::tcp_talk(host, port, "auth " + tok + "\ndir pay denied own\n", dd, 2000); dq = "1" + dd; }
                    // 174.5 (P153): the node's own sums of the other kinds of work, of a node that counts work, 600 s apart; a
                    // form this node said it lacks is not sent again (KN-I2)
                    if (kinds) {
                        static const char* const FORMS[3] = {"dir pay kinds", "dir pay kinds relay", "dir pay kinds directory"};
                        kq = "1";
                        for (int i = 0; i < 3; i++) {
                            string one;
                            if (!(kinds_off & (1 << i))) dnos::tcp_talk(host, port, "auth " + tok + "\n" + FORMS[i] + "\n", one, 2000);
                            if (i) kq += '\x02';
                            kq += one;
                        }
                    }
                }
            }
            return a + string(1, '\x01') + b + string(1, '\x01') + c + string(1, '\x01') + d + string(1, '\x01') + e + string(1, '\x01') + f + string(1, '\x01') + h + string(1, '\x01') + dq + string(1, '\x01') + kq;
        });
    }
}
// the four ops against the node (138.11). CRD-I18: credits.get and credits.history answer from what is held
static bool crn_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a, std::unique_lock<std::mutex>& g) {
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
    if (op == "credits.get") { c->reply(id, crn_get_obj()); return true; }
    if (op == "credits.history") {
        double limit = 20, before = -1;
        if (const J* lj = a.get("limit")) {
            if (!lj->is_num() || lj->n < 1 || lj->n != std::floor(lj->n)) { refuse("bad_request", "limit"); return true; }
            limit = std::min(50.0, lj->n);
        }
        if (const J* bj = a.get("before")) if (!bj->is_null()) {
            if (!bj->is_num() || bj->n < 0 || bj->n > 4294967295.0 || bj->n != std::floor(bj->n)) { refuse("bad_request", "before"); return true; }
            before = bj->n;
        }
        if (g_crn_have && g_crn.removed) {   // section 151: a removed computer has no history to show, and the node is not asked
            J rr = J::obj(); rr.set("items", J::arr()); rr.set("more", false); rr.set("next", J()); rr.set("removed", true);
            c->reply(id, rr);
            return true;
        }
        if (!g_crn_have || g_crn_h_fail) { g_crn_h_fail = false; refuse("not_available", "ledger"); return true; }   // the next ask tries again
        J items = J::arr();
        int given = 0, skipped = 0;
        if (before < 0) {   // the first page's top: this home's transfers the ledger has not shown yet, the newest first
            const double now = unix_now();
            for (size_t i = g_crn_sends.size(); i-- > 0;) { CrRow r; if (crn_send_row(g_crn_sends[i], now, r)) items.push(cr_row_obj(r)); }
        }
        bool pending = false, more = false, floor = false; J next;
        if (g_crn.registered && !g_crn_h_loaded) { crn_h_start(0); pending = true; }
        else if (g_crn.registered) {
            // section 150.1 (P147): an earned or spent row is its day's total, made here from the entries held
            std::vector<CrRow> rows; double last = before; bool left = false;
            crn_rows(g_crn_h, before, (int)limit, unix_now(), rows, last, left, skipped);
            for (auto& r : rows) { items.push(cr_row_obj(r)); given++; }
            if (!left && g_crn_h_next > 0) crn_h_start((double)g_crn_h_next);   // the page below is read while the person reads this one
            more = left || g_crn_h_next > 0;
            pending = !left && g_crn_h_next > 0 && given == 0;
            next = more && last >= 0 ? J(last) : J();
            floor = !more && g_crn_h_floor > 1;   // section 150.4: this answer holds the oldest entry the ledger still keeps
        }
        if (skipped && !g_crn_rows_said) { g_crn_rows_said = true; LOG.line("CREDITS", std::to_string(skipped) + " entr(ies) of the history skipped: another kind, or under a thousandth"); }
        J rr = J::obj(); rr.set("items", items); rr.set("more", more); rr.set("next", next);
        if (pending) rr.set("pending", true);
        if (floor) rr.set("floor", true);
        c->reply(id, rr);
        return true;
    }
    if (g_crn_have && g_crn.removed) { cr_draft_end(); refuse("not_available", "removed"); return true; }   // section 151: before anything else, the node not asked
    // credits.send: the home alone (CRD-I5); the node signs (CRD-I13)
    if (!owner_exists() || (g_crn_have && !g_crn.home)) { refuse("not_available", "not_home"); return true; }
    if (g_crn_have && (g_crn.key == "replaced" || g_crn.key == "moving")) {   // 144.1 (CRD-I20): the ledger would refuse it (refusal 7) or does not know the new key yet: no draft, the node not asked
        LOG.line("CREDITS", g_crn.key == "replaced" ? "a send was refused: this owner key was replaced by a recovery" : "a send was refused: the recovery is still on its way to the ledger");
        cr_draft_end();
        refuse("not_available", g_crn.key == "replaced" ? "replaced" : "moving");
        return true;
    }
    if (g_crn_have && g_crn.hold != "none") {   // CRD-I15 (the owner's decision of 9 Dec 2026): no draft while held
        LOG.line("CREDITS", "a send was refused: sending is paused for this owner");
        cr_draft_end();
        refuse("not_available", g_crn.hold == "move" ? "move" : "held");
        return true;
    }
    auto node_refusal = [&](const string& w) {
        if (w == "id") refuse("bad_request", "id");
        else if (w == "own") refuse("bad_request", "own");
        else if (w == "amount") refuse("bad_request", "amount");
        else if (w == "not_home") refuse("not_available", "not_home");
        else if (w == "held" || w == "move") refuse("not_available", w.c_str());
        else if (w == "waiting") refuse("busy", "waiting");
        else refuse("not_available", "ledger");
    };
    if (const J* dj = a.get("draft")) {   // the second step: the draft shown is given to the node, once (CRD-I4, CRD-I10)
        if (!dj->is_str() || !g_cr_draft.live || dj->s != g_cr_draft.name || mono_ms() >= g_cr_draft.until) {
            LOG.line("CREDITS", "a send was refused: the draft is spent, replaced or past its life");
            refuse("not_found", "draft");
            return true;
        }
        string to = g_cr_draft.to; double n = g_cr_draft.credits;
        cr_draft_end();
        if (!crn_node_up()) { LOG.line("CREDITS", "a send was refused: the node is not running"); refuse("not_available", "ledger"); return true; }
        char amt[32]; snprintf(amt, sizeof amt, "%llu", (unsigned long long)((uint64_t)n * 1000ull));   // thousandths to millionths, exact
        string line = "dir pay send " + to + " " + amt;
        string got = pair_talk(g, line);
        dnos::wipe(&line[0], line.size());
        const string w = crn_send_word(got);
        if (!w.empty()) {
            if (!to.empty()) dnos::wipe(&to[0], to.size());
            LOG.line("CREDITS", "the node did not take a send (" + w + ")");
            g_crn_want = true;
            node_refusal(w);
            return true;
        }
        LOG.line("CREDITS", "a draft was given to the node: signed there, on its way");
        CrRow made; made.t = std::floor(unix_now()); made.kind = "sent"; made.credits = n; made.state = "waiting"; made.peer = to;
        if (!to.empty()) dnos::wipe(&to[0], to.size());
        g_crn_want = true;
        cr_notify();
        J rr = J::obj(); rr.set("sent", true); rr.set("state", "waiting"); rr.set("item", cr_row_obj(made));
        c->reply(id, rr);
        return true;
    }
    // the first step: a draft; nothing is signed, nothing is sent
    const J* tj = a.get("to"); const J* nj = a.get("credits");
    if (!tj || !tj->is_str() || !cr_hex(tj->s, 40)) { LOG.line("CREDITS", "a send was refused: the address's form"); refuse("bad_request", "id"); return true; }
    if (g_crn_have && tj->s == g_crn.address) { LOG.line("CREDITS", "a send was refused: the owner's own address"); refuse("bad_request", "own"); return true; }
    if (!nj || !nj->is_num() || !cr_whole(nj->n)) { LOG.line("CREDITS", "a send was refused: the amount's form"); refuse("bad_request", "amount"); return true; }
    if (!g_crn_have || !g_crn.registered || crn_stale()) { LOG.line("CREDITS", "a send was refused: the ledger cannot be reached"); refuse("not_available", "ledger"); return true; }
    const double can = crn_can(g_crn, g_crn_sends, false);
    if (nj->n > can) {   // CRD-I11, CRD-I16: never credits being confirmed, never a transfer on its way
        LOG.line("CREDITS", "a send was refused: more than can be sent");
        J more = J::obj(); more.set("confirmed", can);
        refuse("no_credits", "over", &more);
        return true;
    }
    // CRD-I14: the node checks the address before the person reads a draft, by its own line `dir pay check ADDRESS`
    // (143.1; mt-node v9.8u). A node that does not know the line (v9.8s, v9.8t: its usage line) is asked 138.11's way:
    // the send line with an amount of 0, since the node judges the address first and can never sign 0. THAT WAY IS A
    // NAMED SHORTCUT (it leans on the order of the node's refusals), kept for those two nodes alone.
    string to = tj->s; const double amount = nj->n;
    string check = "dir pay check " + to;
    string got = pair_talk(g, check);
    dnos::wipe(&check[0], check.size());
    string w = crn_check_word(got);
    if (w == "old") {
        string probe = "dir pay send " + to + " 0";
        got = pair_talk(g, probe);
        dnos::wipe(&probe[0], probe.size());
        w = crn_send_word(got);
        w = w == "amount" ? string() : w.empty() ? string("node") : w;   // `ok ID` for an amount of 0 is no answer of a node this engine knows
        if (!g_crn_probe_said) { g_crn_probe_said = true; LOG.line("CREDITS", "this node has no line that only checks an address: the older way is used (143.1)"); }
    }
    if (!w.empty()) {
        dnos::wipe(&to[0], to.size());
        LOG.line("CREDITS", "a send was refused before its draft (" + w + ")");
        node_refusal(w);
        return true;
    }
    unsigned char rnd[8];
    if (!random_bytes(rnd, sizeof rnd)) { dnos::wipe(&to[0], to.size()); refuse("not_available", "no random source"); return true; }
    cr_draft_end();   // only the last draft lives
    g_cr_draft.name = hex(rnd, sizeof rnd); g_cr_draft.to = to; g_cr_draft.credits = amount;
    g_cr_draft.until = mono_ms() + scaled(CR_DRAFT_LIFE_S); g_cr_draft.live = true;
    dnos::wipe(&to[0], to.size());
    LOG.line("CREDITS", "a draft was made");
    J rr = J::obj();
    rr.set("draft", g_cr_draft.name); rr.set("to", g_cr_draft.to); rr.set("credits", g_cr_draft.credits);
    rr.set("left", std::max(0.0, can - amount)); rr.set("life_s", (double)scaled(CR_DRAFT_LIFE_S) / 1000.0);
    c->reply(id, rr);
    return true;
}

// the ops (138.4); true when op was one of them (answered)
static bool cr_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a, std::unique_lock<std::mutex>& g) {
    if (!cr_on() || !cr_is_op(op)) return false;
    if (op == "credits.link") {   // 142.2: a link held as text read by the one reader. It asks the node nothing, drafts nothing and needs no home (AL-I1); the address is in no log (CRD-I7)
        if (!devs_paired()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return true; }
        const J* lj = a.get("link");
        string to;
        const char* why = lj && lj->is_str() ? dnlink::credits_parse(lj->s, to) : "form";
        if (why) { LOG.line("CREDITS", string("an address link was not read (") + why + ")"); J d = J::obj(); d.set("why", why); c->error(id, "bad_request", "err.bad_request", d); return true; }
        LOG.line("CREDITS", "an address link was read");
        J rr = J::obj(); rr.set("to", to);
        c->reply(id, rr);
        return true;
    }
    if (!g_cr) return crn_op(c, id, op, a, g);   // 138.11: no test's file: the node is the source
    auto refuse = [&](const char* code, const char* why, const J* more = nullptr) {
        J d = more ? *more : J::obj();
        if (why) d.set("why", why);
        c->error(id, code, string("err.") + code, d);
    };
    if (!devs_paired()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return true; }
    if (op == "credits.watch") {
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "credits"; }
        // P157a (138.4: "at each change of the source's mark"): the first watch takes the mark at once. Taken at the
        // supervisor's next turn instead (up to 100 ms on), a change made in between became the first mark and was
        // never said: the page kept its figures and no stale line came (MW49 in P156, one run in two)
        if (!g_cr_mark_known) { g_cr_mark = g_cr->mark(); g_cr_mark_known = true; g_cr_next = mono_ms() + scaled(1); }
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
            if (r.kind != "helped") r.of.clear();                                              // section 170 (P151)
            if (r.kind != "madeup" || r.left < 0 || std::floor(r.left) != r.left) r.left = -1;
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
    { CrBal hb;   // section 148 (PV-I5; CRD-I15): no draft while held, as against the node
      if (g_cr->balance(hb) && hb.hold != "none") { LOG.line("CREDITS", "a send was refused: sending is paused for this owner"); cr_draft_end(); refuse("not_available", hb.hold == "move" ? "move" : "held"); return true; } }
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
