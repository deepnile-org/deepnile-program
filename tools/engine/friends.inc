// ---- section 133 (round P135): Friends, the engine's half. The node holds the friendships (directory-spec 3b.10: a
// FRIEND both owner keys signed, each friend's device list, the owner's own name for him); the engine keeps the node's
// last `dir friend list` in memory alone, runs the friend's code (the node's friend slot, apart from section 92's
// pairing) and writes the friends' device keys into the friends file. g_mu held throughout, but a line's talk to the
// node (pair_talk lets g_mu go while it waits).
// Section 137 (round P139): the invite's link, deepnile://friend/<the code>, made and read by link.h alone.
// FRD-I4: no owner key, device key, name or code of this section reaches the log, a report or the diagnostics file; a
// page gets a friend's id (his owner key's first 16 characters), never a whole key.
struct Fr {
    string key, name, state;             // the owner key (64 hex), the owner's name for him, mutual | unconfirmed | ended
    double made = 0, ndev = 0, up = 0, seen = -1;
    std::vector<string> devs;            // a mutual friend's device keys (FDEV lines)
};
static std::vector<Fr> g_frs;
static bool g_frs_known = false;         // the node answered in this run
static unsigned long g_frs_pid = 0;
static bool g_frs_said_bad = false;
static std::future<string> g_frs_ask;
static uint64_t g_frs_next = 0, g_frs_look_next = 0;

// the friend's run (133.1): this home shows a code, or enters a friend's
struct FrRun {
    string side;                         // "home" (showing) or "new" (entering)
    string state = "idle";               // idle | showing | joining | done | failed
    string why, code, name, local;       // failed's; the code while showing (FRD-I4); the typed name; NAME for the node
    double tries_left = -1, life_s = 86400;
    uint64_t shown_at = 0;
    unsigned long node_pid = 0;
    bool asking = false;
    // section 140 (P143): the keyed invite of directory-spec 3b.12, the same run's other way
    bool keyed = false;                  // an invite made lives beside the code (home), or an invite is being taken (new)
    string text;                         // the invite's 121 characters while this home shows it (LK-I12: wiped at the first state that is not showing)
    string step;                         // a keyed run's step for the page: "" | looking | signing
    double ends = 0;                     // when the invite ends, seconds since 1970 by this computer's clock
    bool recheck = false;                // the node went while a keyed invite showed: the node's own word is waited for (140.2)
    bool found = false;                  // an invite found at the engine's start: no link, no name (140.2)
    bool bound = false;                  // section 163 (P150): the invite was made for one owner key: it has no code (BI-I1)
};
static FrRun g_fr;
static std::future<string> g_inv_ask;    // 140.2: `dir friend invite-status`, asked at a node's start
static bool g_inv_want = false;
// 143.4 (P145, FRD-I12): a node that has not read its file yet answers "none", so the question is asked again: five
// times at most after one start of the node, 2, 5, 10 and 20 seconds after the answer before
static const int FRS_INV_ASKS = 5;
static int g_inv_asks = 0;
static uint64_t g_inv_next = 0;
static double frs_inv_gap(int asked) { static const double G[] = {2, 5, 10, 20}; return asked >= 1 && asked < FRS_INV_ASKS ? G[asked - 1] : -1; }
// 143.5 (P145, FRD-I13): every friend.invite.cancel counted; an op that let the lock go while the node answered and
// finds another count when it comes back was cancelled meanwhile, and its run must not stand
static uint64_t g_fr_cancels = 0;

static bool frs_hex64(const string& k) {
    if (k.size() != 64) return false;
    for (char ch : k) if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) return false;
    return true;
}
// P142: the real node's words (mt-node v9.8n to v9.8q), each as one word of the engine's; the node's own text reaches
// no page. A friend's run's failure (the `pake` event's `why`, "kind":"friend"):
static string frs_why(const string& w) {
    if (w == "expired" || w == "timeout") return "timeout";                       // the code's 24 hours passed
    if (w == "5 wrong tries" || w == "tries" || w == "too many tries") return "tries";
    if (w == "your own code" || w == "own" || w == "old owner") return "own";        // this owner's own key, or one a recovery of his replaced
    if (w == "clocks apart" || w == "clock") return "clock";
    if (w == "too many friends" || w == "full") return "full";
    if (w == "not found" || w == "not_found") return "not_found";                    // 143.7 (P145): no computer showed that code: a wrong one, the other computer off, or two homes with no direct path (140.8)
    if (w == "wrong code" || w == "code") return "code";                             // the entering side: its proof failed
    if (w == "no answer" || w == "no_answer" || w == "bad offer" || w == "no link pairing") return "no_answer";
    return "other";   // "not approved", "no random source", "peers file", a session name in use, a word of a later node
}
// 144.2 (P145; directory-spec 3b.10 rule 5, FRC-I11, mt-node v9.8u): a refusal the OTHER side said (`"said":"other"` in
// the event) is worded as the other person's: his list is full, not this owner's
static string frs_said(const string& word, const string& node_word, const string& said) {
    if (said != "other") return word;
    if (node_word == "too many friends") return "full_other";
    if (node_word == "old owner") return "old_other";
    return word;   // "clocks apart" reads the same from either side
}
// the node's answer to `pake show|enter ... friend sign` when it is not the code or `ok`
static const char* frs_refusal(const string& got) {
    auto has = [&](const char* w) { return got.find(w) != string::npos; };
    if (got.rfind("busy", 0) == 0) return "busy";                 // `busy friend`: one friend's code at a time
    if (has("needs --owner-key")) return "not_home";               // not the computer that approves
    if (has("the code is nine digits")) return "code";
    return "node";
}
// the node's answer to `dir friend name|end` when it is not `ok`
static const char* frs_line_refusal(const string& got) {
    auto has = [&](const char* w) { return got.find(w) != string::npos; };
    if (has("not the home")) return "not_home";
    if (has("no such friend")) return "gone";
    if (got.rfind("err NAME:", 0) == 0) return "name";
    return "node";
}
// ---- section 140 (P143): the keyed invite's words (mt-node v9.8r, directory-spec 3b.12), read by pure functions.
// An invite's run's failure (the `invite` event's `why`), as one word of the engine's; the node's text reaches no page (LK-I17)
static string frs_inv_why(const string& w) {
    if (w == "expired") return "expired";                                              // its 24 hours came with nothing paired (or no direct path: 140.8)
    if (w == "used") return "used";                                                    // the taking side: another key took it first
    if (w == "your own invite" || w == "old owner") return "own";
    if (w == "clocks apart") return "clock";
    if (w == "too many friends") return "full";
    if (w == "no answer" || w == "bad offer" || w == "no link pairing") return "no_answer";
    if (w == "not the invited owner") return "not_invited";                            // section 163 (P150; 3b.12a, mt-node v9.8y): a bound invite and another owner's key
    return "other";   // "peers file", "no random source", a word of a later node
}
// ---- section 163 (P150): the invite made for one owner key (directory-spec 3b.12a, mt-node v9.8y), pure pieces.
// The key as a person pasted it: the spaces around it dropped, capitals lowered; false: not 64 hex characters
static bool frs_bound_key(const string& typed, string& key) {
    size_t a = 0, b = typed.size();
    while (a < b && (typed[a] == ' ' || typed[a] == '\t' || typed[a] == '\r' || typed[a] == '\n')) a++;
    while (b > a && (typed[b - 1] == ' ' || typed[b - 1] == '\t' || typed[b - 1] == '\r' || typed[b - 1] == '\n')) b--;
    key = typed.substr(a, b - a);
    for (char& ch : key) if (ch >= 'A' && ch <= 'F') ch = (char)(ch - 'A' + 'a');
    return frs_hex64(key);
}
// the node's answer to `dir friend invite-new NAME for KEY` when it is not the invite: the two refusals of the key,
// a node before v9.8y (its usage line: it has no such form; BI-I2), else 140's words
static const char* frs_inv_refusal(const string& got);
static const char* frs_bound_refusal(const string& got) {
    if (got.find("the owner key:") != string::npos) return "key";
    if (got.find("your own owner key") != string::npos) return "ownkey";
    const char* r = frs_inv_refusal(got);
    return string(r) == "old" ? "old_bound" : r;
}
// `dir friend invite-status`: the made side's line carries the word `bound=1` (a bound invite alone says it)
static bool frs_inv_bound(const string& got) {
    size_t i = 0;
    while (i < got.size()) {
        size_t e = got.find('\n', i); if (e == string::npos) e = got.size();
        string l = got.substr(i, e - i); i = e + 1;
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.rfind("INVITE side=made ", 0) != 0) continue;
        l += ' ';
        return l.find(" bound=1 ") != string::npos;
    }
    return false;
}
// this owner's public key as 64 lowercase hex characters, from the owner's record the home holds; "" when it cannot be read
static string frs_own_key() {
    string hexs;
    if (!owner_exists() || !read_file(keyp(DN_T("owner.key.ownrec")), hexs, 4096) || hexs.size() < (5 + 32) * 2) return "";
    string k = hexs.substr(10, 64);
    for (char& ch : k) if (ch >= 'A' && ch <= 'F') ch = (char)(ch - 'A' + 'a');
    return frs_hex64(k) ? k : string();
}
// the node's answer to `dir friend invite-new|invite-take` when it is not the invite or `ok`; never the answer itself
static const char* frs_inv_refusal(const string& got) {
    auto has = [&](const char* w) { return got.find(w) != string::npos; };
    if (got.empty()) return "none";
    if (got.rfind("busy", 0) == 0) return "busy";                  // `busy invite`: one made and one taken at a time
    if (has("does not check")) return "invite";
    if (has("the invite is over")) return "over";
    if (has("your own invite")) return "own";
    if (has("needs --owner-key")) return "not_home";
    if (got == "err no answer") return "linked";                   // a lasting session already links the two computers
    if (got.rfind("err dir friend", 0) == 0 || got.rfind("bad:", 0) == 0) return "old";   // a node before v9.8r: its usage line
    return "node";
}
// `invite <121 characters> life <seconds>`: true with the text (lower case) and its life; the answer is the caller's to wipe
static bool frs_inv_answer(const string& got, string& text, double& life) {
    text.clear(); life = 0;
    const size_t at = 7 + dnlink::INVITE_CHARS;                    // strlen("invite ") and the text
    if (got.rfind("invite ", 0) != 0 || got.size() < at + 7 || got.compare(at, 6, " life ") != 0) return false;
    string n = got.substr(at + 6);
    if (n.empty() || n.size() > 6) return false;
    for (char ch : n) if (ch < '0' || ch > '9') return false;
    string t = got.substr(7, dnlink::INVITE_CHARS);
    bool ok = dnlink::invite_text(t, text);
    dnlink::wipe(t);
    life = atof(n.c_str());
    if (!ok || life < 1 || life > 86400) { dnlink::wipe(text); return false; }
    return true;
}
// `dir friend invite-status`: the made side's state and the seconds left; false when the answer has no such line
static bool frs_inv_made(const string& got, string& state, double& left) {
    state.clear(); left = 0;
    size_t i = 0;
    while (i < got.size()) {
        size_t e = got.find('\n', i); if (e == string::npos) e = got.size();
        string l = got.substr(i, e - i); i = e + 1;
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.rfind("INVITE side=made ", 0) != 0) continue;
        size_t s = l.find(" state="); if (s == string::npos) return false;
        size_t se = l.find(' ', s + 7); state = l.substr(s + 7, se == string::npos ? string::npos : se - (s + 7));
        size_t q = l.find(" left=");
        if (q != string::npos) { char* end = nullptr; double x = strtod(l.c_str() + q + 6, &end); if (end && (*end == ' ' || !*end) && x >= 0 && x <= 86400) left = x; }
        return !state.empty();
    }
    return false;
}
static const char* frs_inv_selftest_fail() {
    if (frs_inv_why("expired") != "expired" || frs_inv_why("used") != "used" || frs_inv_why("your own invite") != "own" || frs_inv_why("old owner") != "own" || frs_inv_why("clocks apart") != "clock"
        || frs_inv_why("too many friends") != "full" || frs_inv_why("no answer") != "no_answer" || frs_inv_why("bad offer") != "no_answer" || frs_inv_why("no link pairing") != "no_answer"
        || frs_inv_why("peers file") != "other" || frs_inv_why("something new") != "other") return "an invite's run's failure word";
    if (string(frs_inv_refusal("busy invite")) != "busy" || string(frs_inv_refusal("err the invite's text does not check")) != "invite" || string(frs_inv_refusal("err the invite is over")) != "over"
        || string(frs_inv_refusal("err your own invite")) != "own" || string(frs_inv_refusal("err invite needs --owner-key (the owner's home device)")) != "not_home"
        || string(frs_inv_refusal("err no answer")) != "linked" || string(frs_inv_refusal("err dir friend list | name KEYHEX NAME | end KEYHEX | look | status")) != "old"
        || string(frs_inv_refusal("bad: dir friend")) != "old" || string(frs_inv_refusal("err peers file")) != "node" || string(frs_inv_refusal("err invite needs --dir and --device-key")) != "node"
        || string(frs_inv_refusal("")) != "none") return "an invite's line's refusal";
    string T = "kafnfuws2";                                         // link.h's made-up text: no home ever made it
    for (int i = 0; i < 12; i++) T += "ljnfuws2";
    T += "pbldievf"; T += "uws2ljnf";
    string t; double life = 0;
    if (!frs_inv_answer("invite " + T + " life 86400", t, life) || t != T || life != 86400) return "the answer of invite-new is read";
    if (frs_inv_answer("invite " + T + " life 0", t, life) || frs_inv_answer("invite " + T + " life 86401", t, life) || frs_inv_answer("invite " + T + " life x", t, life)
        || frs_inv_answer("invite " + T.substr(1) + "a life 86400", t, life) || frs_inv_answer("invite " + T, t, life) || frs_inv_answer("code 517204963 life 86400", t, life)
        || frs_inv_answer("busy invite", t, life) || !t.empty()) return "an answer of invite-new of another form is not one";
    string st; double left = 0;
    if (!frs_inv_made("INVITE side=made state=waiting why=- left=80123 fstep=0 f_out=0 f_in=0 f_bad=0 f_early=0 q_in=0 used_out=0\nINVITE side=taken state=none\n", st, left) || st != "waiting" || left != 80123)
        return "invite-status: an invite that waits, and its time left";
    if (!frs_inv_made("INVITE side=made state=none\nINVITE side=taken state=looking why=- left=5 fstep=0 f_out=0 f_in=0 f_bad=0 f_early=0 q_out=1 beacons=0\n", st, left) || st != "none" || left != 0)
        return "invite-status: no invite made";
    if (frs_inv_made("err dir friend list | name KEYHEX NAME | end KEYHEX | look | status\n", st, left) || frs_inv_made("", st, left)) return "invite-status: an older node's answer is not one";
    dnlink::wipe(T); dnlink::wipe(t);
    return nullptr;
}
static const char* frs_bound_selftest_fail() {
    const string K(64, 'a'), KU = string(32, 'A') + string(32, '7');
    string k;
    if (!frs_bound_key("  " + K + " \n", k) || k != K || !frs_bound_key(KU, k) || k != string(32, 'a') + string(32, '7')) return "a key as pasted: the spaces around it, capitals";
    if (frs_bound_key(K.substr(1), k) || frs_bound_key(K + "a", k) || frs_bound_key(string(63, 'a') + "g", k) || frs_bound_key("", k) || frs_bound_key(string(32, 'a') + " " + string(32, 'a'), k)) return "a text that is not a key";
    if (string(frs_bound_refusal("err the owner key: 64 hex characters")) != "key" || string(frs_bound_refusal("err your own owner key")) != "ownkey"
        || string(frs_bound_refusal("err dir friend invite-new NAME | dir friend invite-take TEXT NAME | dir friend invite-cancel made|taken | dir friend invite-status")) != "old_bound"
        || string(frs_bound_refusal("err dir friend list | name KEYHEX NAME | end KEYHEX | look | status")) != "old_bound" || string(frs_bound_refusal("bad: dir friend")) != "old_bound"
        || string(frs_bound_refusal("busy invite")) != "busy" || string(frs_bound_refusal("err invite needs --owner-key (the owner's home device)")) != "not_home"
        || string(frs_bound_refusal("err peers file")) != "node" || string(frs_bound_refusal("")) != "none") return "the node's refusal of a bound invite's line";
    const string made = "INVITE side=made state=waiting why=- left=80123 fstep=0 f_out=0 f_in=0 f_bad=0 f_early=0 q_in=0 used_out=0";
    string st; double left = 0;
    if (!frs_inv_made(made + " bound=1\nINVITE side=taken state=none\n", st, left) || st != "waiting" || left != 80123) return "invite-status with the word bound=1: the state and the time left are read as before";
    if (!frs_inv_bound(made + " bound=1\nINVITE side=taken state=none\n") || !frs_inv_bound(made + " bound=1 later=x\n") || frs_inv_bound(made + "\nINVITE side=taken state=none\n")
        || frs_inv_bound(made + " bound=0\n") || frs_inv_bound(made + " bound=11\n") || frs_inv_bound("INVITE side=made state=none\nINVITE side=taken state=looking bound=1\n") || frs_inv_bound("")) return "invite-status: which invite is bound";
    if (frs_inv_why("not the invited owner") != "not_invited" || frs_said(frs_inv_why("not the invited owner"), "not the invited owner", "other") != "not_invited") return "the ending of a bound invite another key tried";
    return nullptr;
}
// pair_talk for a line that holds an invite's text: the bytes sent are wiped once they are gone (LK-I12)
static string frs_talk_wiped(std::unique_lock<std::mutex>& g, const string& line) {
    Child* n = node_child();
    if (!n) return "";
    string host = n->check_host; int port = n->check_port;
    string req = "auth " + n->ctl_token + "\n" + line + "\n";
    g.unlock();
    string got; dnos::tcp_talk(host, port, req, got, 2000);
    g.lock();
    pair_wipe(req);
    size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e);
    return got;
}
static bool frs_run_lives() { return g_fr.asking || g_fr.state == "showing" || g_fr.state == "joining"; }
static bool frs_watched() {
    std::vector<std::shared_ptr<Client>> cs = g_clients;
    for (auto& c : cs) { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "friends") return true; }
    return false;
}
// the friends file's part (profile.inc's friends_write): every mutual friend's device keys; false: not known yet
static bool frs_file_keys(std::vector<string>& out) {
    out.clear();
    if (!g_frs_known) return false;
    for (auto& f : g_frs) if (f.state == "mutual") for (auto& k : f.devs) if (out.size() < 512) out.push_back(k);
    return true;
}
static int frs_count() { int n = 0; for (auto& f : g_frs) if (f.state != "ended") n++; return n; }

static J frs_obj() {
    J r = J::obj(), a = J::arr();
    r.set("known", g_frs_known); r.set("home", owner_exists());
    std::vector<const Fr*> v;
    for (auto& f : g_frs) if (f.state != "ended") v.push_back(&f);
    std::stable_sort(v.begin(), v.end(), [](const Fr* x, const Fr* y) { return x->made > y->made; });
    for (const Fr* f : v) {
        J o = J::obj();
        o.set("id", f->key.substr(0, 16)); o.set("name", f->name);
        o.set("state", f->state == "mutual" ? "mutual" : "waiting");
        o.set("devices", f->ndev); o.set("on", f->up);
        o.set("since", f->made > 0 ? J(f->made) : J()); o.set("seen", f->seen >= 0 ? J(f->seen) : J());
        a.push(o);
    }
    r.set("friends", a);
    if (g_fr.state == "idle" || !owner_exists()) r.set("invite", J());
    else {
        J i = J::obj(); i.set("state", g_fr.state); i.set("name", g_fr.name);
        i.set("side", g_fr.side); i.set("keyed", g_fr.keyed);   // 140.4
        if (g_fr.bound) i.set("bound", true);                   // 163.1
        if (g_fr.keyed && g_fr.ends > 0 && (g_fr.state == "showing" || g_fr.state == "joining")) i.set("ends", std::floor(g_fr.ends));
        if (g_fr.keyed && g_fr.state == "joining") i.set("step", g_fr.step.empty() ? string("looking") : g_fr.step);
        if (g_fr.state == "showing") {
            double left = g_fr.life_s - (double)(mono_ms() - g_fr.shown_at) / 1000.0;
            // 137.2: the link is the code, written as an address; 140.4: or the invite's text, when the node gave one.
            // A keyed invite may show with no code (the node restarted) and with no link (found at the engine's start)
            i.set("code", g_fr.code.empty() ? J() : J(g_fr.code));
            string link = g_fr.keyed ? dnlink::invite_make(g_fr.text) : dnlink::friend_make(g_fr.code);
            i.set("link", link.empty() ? J() : J(link));
            dnlink::wipe(link);
            i.set("life_s", left > 0 ? std::floor(left) : 0.0);
            i.set("tries_left", g_fr.tries_left >= 0 ? J(g_fr.tries_left) : J());
            if (g_fr.found) i.set("found", true);
        }
        if (g_fr.state == "failed") i.set("why", g_fr.why);
        r.set("invite", i);
    }
    return r;
}
static string g_frs_last;   // the hash of the last object the pages were told, but for the code's time left
static void frs_notify(bool always = false) {
    J d = frs_obj();
    J cmp = d;
    if (const J* i = cmp.get("invite")) if (i->is_obj()) { J j = *i; j.set("life_s", J()); cmp.set("invite", j); }
    string text = dn::dump(cmp);
    string now = dnos::sha256_hex(text);   // 143.9: the list may hold an invite's text: its hash is kept, not the list
    if (!text.empty()) dnos::wipe(&text[0], text.size());
    cmp.wipe();
    if (!always && now == g_frs_last) { d.wipe(); return; }
    g_frs_last = now;
    std::vector<std::shared_ptr<Client>> cs = g_clients;
    for (auto& c : cs) {
        std::vector<double> subs;
        { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "friends") subs.push_back(s.first); }
        for (double s : subs) c->event(s, "friend.list", d, true);   // wiped in the writer's queue once written
    }
    d.wipe();
}
static void frs_run_set(const string& state, const string& why = "") {
    if (state != "showing") { pair_wipe(g_fr.code); pair_wipe(g_fr.text); g_fr.recheck = false; g_fr.found = false; }   // LK-I12: the invite's text with the code
    g_fr.state = state; g_fr.why = why; g_fr.asking = false;
    LOG.line("FRIENDS", string(g_fr.keyed ? "the invite: " : "the friend's code: ") + state + (why.empty() ? "" : " (" + why + ")"));
    frs_notify(true);
}
// 140.1: the run is one thing. The other way of a keyed invite this home made is ended at the node, not waited for
static void frs_end_code() { if (!g_fr.code.empty()) devs_fire("pake cancel friend"); pair_wipe(g_fr.code); }
static void frs_end_made() { devs_fire("dir friend invite-cancel made"); }

// the node's answer (3b.10's `dir friend list`): a FRIEND line a friend, an FDEV line a device, then `ok N`.
// false: another form (an older node's `bad:`, a cut answer): the last list stays (133.4)
static bool frs_take(const string& got) {
    std::vector<Fr> v; bool ended = false; long said = -1; int skipped = 0;
    size_t i = 0;
    while (i < got.size() && !ended) {
        size_t e = got.find('\n', i); if (e == string::npos) e = got.size();
        string l = got.substr(i, e - i); i = e + 1;
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.empty()) continue;
        if (l.rfind("ok ", 0) == 0) { said = atol(l.c_str() + 3); ended = true; continue; }
        bool fdev = l.rfind("FDEV ", 0) == 0;
        if (!fdev && l.rfind("FRIEND ", 0) != 0) return false;
        std::vector<string> w; size_t p = fdev ? 5 : 7;
        while (p < l.size()) { size_t q = l.find(' ', p); if (q == string::npos) q = l.size(); if (q > p) w.push_back(l.substr(p, q - p)); p = q + 1; }
        if (fdev) {   // a device of the friend named before it
            if (w.size() != 2 || !frs_hex64(w[0]) || !frs_hex64(w[1])) continue;
            for (auto& f : v) if (f.key == w[0] && f.state == "mutual" && f.devs.size() < 32) { f.devs.push_back(w[1]); break; }
            continue;
        }
        if (w.empty() || !frs_hex64(w[0])) { skipped++; continue; }
        Fr f; f.key = w[0]; std::map<string, string> kv;
        for (size_t k = 1; k < w.size(); k++) { size_t eq = w[k].find('='); if (eq != string::npos) kv[w[k].substr(0, eq)] = w[k].substr(eq + 1); }
        auto num = [&](const char* k, double dflt) { auto it = kv.find(k); if (it == kv.end() || it->second.empty()) return dflt; char* end = nullptr; double x = strtod(it->second.c_str(), &end); return end && !*end ? x : dflt; };
        f.state = kv.count("state") ? kv["state"] : "";
        if (f.state != "mutual" && f.state != "unconfirmed" && f.state != "ended") { skipped++; continue; }
        f.made = num("made", 0); f.ndev = std::max(0.0, std::min(32.0, num("ndev", 0))); f.up = std::max(0.0, std::min(f.ndev, num("up", 0))); f.seen = num("seen", -1);
        f.name = kv.count("name") && kv["name"] != "-" ? dnos::name_fit(pair_unpct(kv["name"]), 64, "") : "";
        if (v.size() < 256) v.push_back(std::move(f)); else skipped++;
    }
    if (!ended || said < 0 || (size_t)said != v.size() + (size_t)skipped) return false;
    if (skipped) LOG.line("FRIENDS", std::to_string(skipped) + " line(s) of the node's list skipped: another form, or past 256");
    g_frs = std::move(v); g_frs_known = true;
    return true;
}
static void frs_forget() {
    if (!g_frs_known && g_frs.empty()) return;
    g_frs.clear(); g_frs_known = false;
    frs_notify();
}

// the node's `pake` event of the friend's run ("kind":"friend"), from net_event (FRD-I6: section 92's run never sees it)
static void frs_event(const J& e) {
    string st = e.str("state");
    // 140.4: a keyed run with no code of its own (an invite being taken; an invite whose code the engine ended, or
    // lost with the node) holds no friend's code: such an event is of no run of ours
    bool no_code = g_fr.bound || (g_fr.keyed && (g_fr.side == "new" || (g_fr.code.empty() && !g_fr.asking)));   // 163 (BI-I6): a bound run has no code
    if (!frs_run_lives() || no_code) { if (st == "done") g_frs_want = true; LOG.line("FRIENDS", "a friend's pake event of no run of ours (" + st + "); left"); return; }
    if (st == "showing") {
        g_fr.tries_left = e.num("tries_left", g_fr.tries_left);
        if (g_fr.state == "showing") frs_notify(true);
    } else if (st == "looking" || st == "found" || st == "pairing" || st == "signing") {   // P142: `found` is the real node's (the code was confirmed); no approval is asked in a friend's run
        if (g_fr.side == "new" && g_fr.state != "joining") frs_run_set("joining");
        else if (g_fr.side == "home" && g_fr.keyed && g_fr.state == "showing" && (st == "pairing" || st == "signing")) {   // 140.1 (LK-I16): the code was typed: the link's way ends
            frs_end_made();
            g_fr.keyed = false; g_fr.step.clear();          // from here the run is the code's alone
            pair_wipe(g_fr.text);
            frs_notify(true);
        }
    } else if (st == "done") {
        string key = e.str("friend");
        if (frs_hex64(key) && !g_fr.name.empty()) devs_fire("dir friend name " + key + " " + pair_pct(g_fr.name));   // 133.1: the name the owner typed, once
        g_frs_want = true;
        if (g_fr.side == "home" && g_fr.keyed) { frs_end_made(); g_fr.keyed = false; }   // 140.1: one invite, one friend
        frs_run_set("done");
    } else if (st == "failed") {
        string w = e.str("why");
        // P142: a cancel is always this engine's own line, and the op that sent it has ended the run already; its event
        // may come after the next run began (the node writes it before its answer), so it ends nothing here
        if (w == "cancelled") { LOG.line("FRIENDS", "the friend's code: the node says cancelled"); return; }
        if (g_fr.side == "home" && g_fr.keyed) { frs_end_made(); g_fr.keyed = false; }   // 140.1: the code's failure ends the link with it
        frs_run_set("failed", frs_said(frs_why(w), w, e.str("said")));
    }
}

// 140.4: the node's `invite` event (directory-spec 3b.12), from net_event. It goes to the keyed run of its side and to
// nothing else; nothing of it is logged but its side and state (LK-I12: the event holds no text, and on `done` a key
// that never reaches the log)
static void frs_inv_event(const J& e) {
    string side = e.str("side"), st = e.str("state");
    bool made = side == "made";
    bool mine = frs_run_lives() && g_fr.keyed && ((made && g_fr.side == "home") || (side == "taken" && g_fr.side == "new"));
    if (!mine) {
        if (st == "done") g_frs_want = true;                // a friend all the same (an invite whose run this engine forgot): the list is asked
        LOG.line("FRIENDS", string("an invite event of no run of ours (") + (made ? "made" : side == "taken" ? "taken" : "?") + ", " + (st.size() < 12 ? st : string("?")) + "); left");
        return;
    }
    if (st == "waiting" || st == "looking") {
        if (!made && g_fr.step != "looking") { g_fr.step = "looking"; if (g_fr.state != "joining") frs_run_set("joining"); else frs_notify(true); }
    } else if (st == "signing") {
        if (made) frs_end_code();                           // 140.1 (LK-I16): the link was opened: the code's way ends
        g_fr.step = "signing";
        if (g_fr.state != "joining") frs_run_set("joining"); else frs_notify(true);
    } else if (st == "done") {
        string key = e.str("friend");
        if (frs_hex64(key) && !g_fr.name.empty()) devs_fire("dir friend name " + key + " " + pair_pct(g_fr.name));   // 133.1: the typed name, once
        g_frs_want = true;
        if (made) frs_end_code();
        frs_run_set("done");
    } else if (st == "failed") {
        string w = e.str("why");
        if (w == "cancelled") { LOG.line("FRIENDS", "the invite: the node says cancelled"); return; }   // the engine's own line (133.9's rule)
        if (made) frs_end_code();
        frs_run_set("failed", frs_said(frs_inv_why(w), w, e.str("said")));
    }
}

// each supervisor turn: a new node asked; the answer taken; the friends file after a change; the look while a page
// watches; a run whose node went, or whose code's life passed with no word from the node
static void frs_look() {
    Child* n = node_child();
    bool up = n && n->st == CS::UP && n->proc.running() && devs_paired();
    uint64_t now = mono_ms();
    if (frs_run_lives() && !g_fr.asking && (!n || !n->proc.running() || n->proc.pid() != g_fr.node_pid)) {
        if (g_fr.keyed && g_fr.side == "home" && g_fr.state == "showing") {
            // 140.2: the node keeps its living invite on disk and takes it up again; its code lived in memory alone.
            // The run stays, the code leaves the card, and the new node is asked what it holds (below)
            if (!g_fr.recheck) {
                g_fr.recheck = true; pair_wipe(g_fr.code); g_fr.tries_left = -1;
                LOG.line("FRIENDS", "the node went while an invite showed: the code is gone, the invite waits for the node's word");
                frs_notify(true);
            }
        } else frs_run_set("failed", "node_gone");
    }
    // the code's or the invite's life passed with no word from the node (P143: the five seconds were added as
    // milliseconds to a count of seconds, so the backstop came 83 minutes late; mended)
    if (g_fr.state == "showing" && (double)(now - g_fr.shown_at) / 1000.0 > g_fr.life_s + (double)scaled(5) / 1000.0) frs_run_set("failed", g_fr.keyed ? "expired" : "timeout");
    if (g_fr.state == "joining" && g_fr.keyed && g_fr.side == "new" && (double)(now - g_fr.shown_at) / 1000.0 > g_fr.life_s + (double)scaled(300) / 1000.0) frs_run_set("failed", "expired");   // the node ends it at the text's time and 90 s; this is the backstop
    if (!up) {
        if (g_frs_ask.valid() && g_frs_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) g_frs_ask.get();
        if (g_inv_ask.valid() && g_inv_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) g_inv_ask.get();
        g_frs_pid = 0; g_frs_said_bad = false;
        frs_forget();
        return;
    }
    if (n->proc.pid() != g_frs_pid) { g_frs_pid = n->proc.pid(); g_frs_want = true; g_frs_said_bad = false; g_frs_known = false; g_inv_want = owner_exists(); g_inv_asks = 0; g_inv_next = 0; }
    // 140.2: what the node holds of an invite this home made, asked once a node's start: an invite that showed when
    // the node went is kept or ended by the answer; one this engine knows nothing of (the engine itself restarted) is
    // shown with no link and no name. The answer holds states and counts alone (3b.12)
    if (g_inv_ask.valid() && g_inv_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_inv_ask.get(), st; double left = 0;
        bool read = frs_inv_made(got, st, left), lives = read && (st == "waiting" || st == "signing") && left > 0;
        const bool bound = read && frs_inv_bound(got);   // 163.1: the node's own word for the invite it holds
        // 143.4: "none", or no answer, may be a node that has not read its file yet: asked again while it could still
        // matter (an invite that showed when the node went; or no run at all). A line of another form is an older
        // node's: it has no invites and is not asked again
        const bool older = !read && !got.empty();
        const bool matters = (g_fr.recheck && g_fr.state == "showing") || (g_fr.state == "idle" && !g_fr.asking && owner_exists());
        const bool again = !lives && !older && matters && g_inv_asks < FRS_INV_ASKS;
        if (again) g_inv_next = now + scaled(frs_inv_gap(g_inv_asks));
        else if (!lives && g_inv_asks > 1) LOG.line("FRIENDS", "the node holds no invite of this home (asked " + std::to_string(g_inv_asks) + " times)");
        if (g_fr.recheck && g_fr.state == "showing") {
            if (again) { /* the run waits for the next answer */ }
            else if (lives) {
                g_fr.recheck = false; g_fr.node_pid = n->proc.pid(); g_fr.life_s = left; g_fr.shown_at = now; g_fr.ends = unix_now() + left;
                LOG.line("FRIENDS", "the invite: the node took it up again");
                frs_notify(true);
            } else frs_run_set("failed", "node_gone");
        } else if (lives && g_fr.state == "idle" && !g_fr.asking && owner_exists()) {
            g_fr = FrRun();
            g_fr.side = "home"; g_fr.state = "showing"; g_fr.keyed = true; g_fr.found = true; g_fr.bound = bound; g_fr.node_pid = n->proc.pid();
            g_fr.life_s = left; g_fr.shown_at = now; g_fr.ends = unix_now() + left;
            LOG.line("FRIENDS", "the invite: the node holds one this engine did not make in this run; shown with no link");
            frs_notify(true);
        }
    }
    // P157d: 143.4's asks stop when a run of the engine's own begins, so an ask already timed then is dropped, not asked
    // (P156, FD17's log: one `invite-status` reached the node after the run's `invite-new`). The answer's own test above
    // (`matters`): an invite that showed when the node went, or no run at all
    if (g_inv_next && !((g_fr.recheck && g_fr.state == "showing") || (g_fr.state == "idle" && !g_fr.asking && owner_exists()))) g_inv_next = 0;
    if ((g_inv_want || (g_inv_next && now >= g_inv_next)) && !g_inv_ask.valid()) {
        g_inv_want = false; g_inv_next = 0; g_inv_asks++;
        string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
        g_inv_ask = std::async(std::launch::async, [host, port, tok] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\ndir friend invite-status\n", got, 2000); return got; });
    }
    if (g_frs_ask.valid() && g_frs_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_frs_ask.get();
        // P142: the real node answers `ok 0` while it has no owner yet; the friends' list is believed once the node has
        // named this computer in its list of computers (devices.inc), so the file never loses a friend's key to it (FRD-I5)
        string bare = got;
        while (!bare.empty() && (bare.back() == '\n' || bare.back() == '\r' || bare.back() == ' ')) bare.pop_back();
        if (!g_devs_known && bare == "ok 0") { /* not believed yet: asked again when the computers' list comes (devices.inc) */ }
        else if (frs_take(got)) { friends_write(); frs_notify(); }
        else if (!g_frs_said_bad) { g_frs_said_bad = true; LOG.line("FRIENDS", "the node's list of friends was not read (an older node, or a cut answer): the last one stays"); }
        if (!got.empty()) dnos::wipe(&got[0], got.size());
    }
    bool watched = frs_watched();
    if (watched && now >= g_frs_look_next) { g_frs_look_next = now + scaled(100); devs_fire("dir friend look"); }
    if (!watched) g_frs_look_next = 0;
    if (!g_frs_ask.valid() && (g_frs_want || (watched && now >= g_frs_next))) {
        g_frs_want = false; g_frs_next = now + scaled(60);
        string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
        g_frs_ask = std::async(std::launch::async, [host, port, tok] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\ndir friend list\n", got, 2000); return got; });
    }
}

// 143.5 (P145): an op's run was cancelled while the node was asked. When the run is still that op's own (the cancel
// has not cleared it yet, or has, and nothing began since) it is cleared and what the node made for it is ended. When
// another run began meanwhile the node's one slot is that run's, and nothing is ended there. NAMED: between this
// function's look and its line to the node a new run could begin and lose its slot to the line; the node's cancel
// lines take no run's name, so the engine cannot close that alone.
static void frs_cancelled_meanwhile(std::unique_lock<std::mutex>& g, const string& local, const char* line1, const char* line2) {
    const bool ours = g_fr.local == local || (g_fr.state == "idle" && !g_fr.asking && g_fr.local.empty());
    LOG.line("FRIENDS", string("a cancel came while the node was being asked: ") + (ours ? "the run is ended at the node" : "another run began since, nothing ended at the node"));
    if (!ours) return;
    pair_wipe(g_fr.code); pair_wipe(g_fr.text);
    g_fr = FrRun();
    if (pair_node_up()) {
        if (line1) pair_talk(g, line1);
        if (line2) pair_talk(g, line2);
    }
    frs_notify(true);
}

// the ops (133.2); true when op was one of them (answered)
static bool frs_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a, std::unique_lock<std::mutex>& g) {
    if (op.rfind("friend.", 0) != 0) return false;
    auto refuse = [&](const char* code, const char* key, const char* why) { J d = J::obj(); if (why) d.set("why", why); c->error(id, code, key, d); };
    if (op != "friend.list" && op != "friend.invite" && op != "friend.invite.cancel" && op != "friend.accept" && op != "friend.link" && op != "friend.take" && op != "friend.rename" && op != "friend.remove" && op != "friend.key") return false;
    if (!devs_paired()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return true; }
    if (op == "friend.list") {
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "friends"; }
        g_frs_want = true;
        { J o = frs_obj(); c->reply_secret(id, o); o.wipe(); }   // 143.9: it may hold an invite's text
        return true;
    }
    if (!owner_exists()) { refuse("not_available", "err.not_available", "not_home"); return true; }   // FRD-I3
    if (op == "friend.invite.cancel") {
        g_fr_cancels++;                      // 143.5: an op still waiting for the node sees it when its answer comes
        const string cancelled = g_fr.local;
        if (frs_run_lives() && pair_node_up()) {
            // 140.4: whatever lives is ended: the code (a run that is not keyed, or a keyed one that still holds its
            // code), the invite this home made, the invite it is taking
            const bool keyed = g_fr.keyed, home = g_fr.side == "home", code = !keyed || (home && !g_fr.code.empty());
            if (code) {
                string got = pair_talk(g, "pake cancel friend");
                if (got != "ok" && got != "err no pairing runs") LOG.line("FRIENDS", "the node's answer to pake cancel friend: " + (got.empty() ? string("none") : pair_masked(got)));   // (`err no pairing runs`: the run had ended by itself)
            }
            if (keyed) {
                string got = pair_talk(g, home ? "dir friend invite-cancel made" : "dir friend invite-cancel taken");
                if (got != "ok" && got != "err no invite") LOG.line("FRIENDS", string("the node's answer to the invite's cancel: ") + frs_inv_refusal(got));   // (`err no invite`: it had ended by itself)
            }
        }
        if (g_fr.local == cancelled) {       // (a run begun while the node was asked is not this cancel's)
            pair_wipe(g_fr.code); pair_wipe(g_fr.text);
            g_fr = FrRun();
        }
        frs_notify(true);
        c->reply(id, J::obj());
        return true;
    }
    if (op == "friend.key") {   // 163.1 (BI-I4): this owner's own public key, for the person to hand to a friend; asked by a press alone
        string k = frs_own_key();
        if (k.empty()) { refuse("not_available", "err.not_available", "no_key"); return true; }
        J rr = J::obj(); rr.set("key", k);
        pair_wipe(k);
        c->reply_secret(id, rr);
        rr.wipe();
        return true;
    }
    if (op == "friend.link") {   // 137.2: a link held as text read by the one reader; the answer is its code, or why not. Nothing is asked of the node and nothing accepted (LK-I1); the link is in no log (LK-I5)
        const J* lj = a.get("link");
        string code, inv;
        const char* why = lj && lj->is_str() ? dnlink::friend_parse(lj->s, code, inv) : "form";
        if (why) { refuse("bad_request", "err.bad_request", why); return true; }
        J rr = J::obj();
        if (!code.empty()) rr.set("code", code);
        else {   // 140.4: a keyed link: its text, when it ends, and whether that time has passed by this clock (LK-I10: still nothing asked of the node)
            unsigned long long ends = 0; string t;
            dnlink::invite_text(inv, t, &ends);
            rr.set("invite", t); rr.set("ends", (double)ends); rr.set("over", (double)ends <= unix_now());
            pair_wipe(t);
        }
        pair_wipe(code); pair_wipe(inv);
        c->reply_secret(id, rr);             // 143.9: wiped in the writer's queue once written
        rr.wipe();
        return true;
    }
    if (op == "friend.take") {   // 140.4: an invite's text taken, with the name the person gives; sent by the press on Accept alone (LK-I10)
        const J* tj = a.get("invite");
        string text; unsigned long long ends = 0;
        if (!tj || !tj->is_str() || !dnlink::invite_text(tj->s, text, &ends)) { pair_wipe(text); refuse("bad_request", "err.bad_request", "invite"); return true; }
        const double left = (double)ends - unix_now();
        const J* nj = a.get("name");
        string name = nj && nj->is_str() ? dnos::name_fit(nj->s, 64, "") : "";
        while (!name.empty() && name.back() == ' ') name.pop_back();
        while (!name.empty() && name.front() == ' ') name.erase(name.begin());
        unsigned char r[4];
        const char* no = left <= 0 ? "over" : name.empty() ? "name" : nullptr;
        if (no) { pair_wipe(text); refuse("bad_request", "err.bad_request", no); return true; }
        if (!pair_node_up()) { pair_wipe(text); refuse("not_ready", "err.f01", nullptr); return true; }
        if (frs_run_lives()) { pair_wipe(text); refuse("busy", "err.busy", "inviting"); return true; }
        if (frs_count() >= 256) { pair_wipe(text); refuse("not_available", "err.not_available", "full"); return true; }
        if (!random_bytes(r, sizeof r)) { pair_wipe(text); refuse("not_available", "err.not_available", "no random source"); return true; }
        pair_wipe(g_fr.code); pair_wipe(g_fr.text);
        g_fr = FrRun();
        g_fr.side = "new"; g_fr.keyed = true; g_fr.name = name; g_fr.local = "fi-" + hex(r, sizeof r); g_fr.asking = true;
        g_fr.ends = (double)ends; g_fr.life_s = std::min(left, 86400.0 + 600.0); g_fr.shown_at = mono_ms(); g_fr.step = "looking";
        Child* n = node_child();
        g_fr.node_pid = n ? n->proc.pid() : 0;
        string line = "dir friend invite-take " + text + " " + g_fr.local;
        pair_wipe(text);
        const FrRun mine = g_fr;
        const uint64_t cancels = g_fr_cancels;
        string got = frs_talk_wiped(g, line);
        if (got.rfind("busy", 0) == 0 && cancels == g_fr_cancels) {   // `busy invite`: the node holds a take this engine has none of: ended, then the line once more (133.9's way)
            string cg = pair_talk(g, "dir friend invite-cancel taken");
            LOG.line("FRIENDS", string("the node held an invite being taken of no run of ours: cancelled (") + (cg == "ok" ? "ok" : "not taken") + "), the line sent once more");
            got = frs_talk_wiped(g, line);
        }
        pair_wipe(line);
        if (cancels != g_fr_cancels) {       // 143.5: cancelled while the node was asked
            pair_wipe(got);
            frs_cancelled_meanwhile(g, mine.local, "dir friend invite-cancel taken", nullptr);
            refuse("not_available", "err.not_available", "cancelled");
            return true;
        }
        if (g_fr.local != mine.local) g_fr = mine;   // (an event of another run changed it while the node was asked)
        g_fr.asking = false;
        if (got == "ok") {
            if (g_fr.state == "idle") frs_run_set("joining");
            c->reply(id, J::obj());
            return true;
        }
        const string kind = frs_inv_refusal(got);   // never the answer itself: a refusal is logged by its kind (LK-I12)
        pair_wipe(got);
        LOG.line("FRIENDS", "the node refused the invite's take (" + kind + ")");
        g_fr = FrRun();
        frs_notify(true);
        if (kind == "busy") refuse("busy", "err.busy", "inviting");
        else if (kind == "invite" || kind == "over" || kind == "own") refuse("bad_request", "err.bad_request", kind.c_str());
        else if (kind == "not_home" || kind == "linked" || kind == "old") refuse("not_available", "err.not_available", kind.c_str());
        else refuse("not_ready", "err.f01", "node");
        return true;
    }
    auto fit_name = [&](string& name) {
        const J* nj = a.get("name");
        name = nj && nj->is_str() ? dnos::name_fit(nj->s, 64, "") : "";
        while (!name.empty() && name.back() == ' ') name.pop_back();
        while (!name.empty() && name.front() == ' ') name.erase(name.begin());
        return !name.empty();
    };
    // section 163 (P150): an invite made for one owner key. No code is made (BI-I1); a node with no such form is
    // asked for nothing else in its place (BI-I2); the key is in no log line (BI-I3)
    if (op == "friend.invite" && a.get("for") && a.get("for")->is_str() && a.get("for")->s.find_first_not_of(" \t\r\n") != string::npos) {
        string key, name;
        if (!frs_bound_key(a.get("for")->s, key)) { pair_wipe(key); refuse("bad_request", "err.bad_request", "key"); return true; }
        { string own = frs_own_key(); const bool same = !own.empty() && own == key; pair_wipe(own); if (same) { pair_wipe(key); refuse("bad_request", "err.bad_request", "ownkey"); return true; } }
        if (!fit_name(name)) { pair_wipe(key); refuse("bad_request", "err.bad_request", "name"); return true; }
        if (!pair_node_up()) { pair_wipe(key); refuse("not_ready", "err.f01", nullptr); return true; }
        if (frs_run_lives()) { pair_wipe(key); refuse("busy", "err.busy", "inviting"); return true; }
        if (frs_count() >= 256) { pair_wipe(key); refuse("not_available", "err.not_available", "full"); return true; }
        unsigned char r[4];
        if (!random_bytes(r, sizeof r)) { pair_wipe(key); refuse("not_available", "err.not_available", "no random source"); return true; }
        pair_wipe(g_fr.code); pair_wipe(g_fr.text);
        g_fr = FrRun();
        g_fr.side = "home"; g_fr.keyed = true; g_fr.bound = true; g_fr.name = name; g_fr.local = "fb-" + hex(r, sizeof r); g_fr.asking = true;
        Child* n = node_child();
        g_fr.node_pid = n ? n->proc.pid() : 0;
        string line = "dir friend invite-new fi-" + g_fr.local.substr(3) + " for " + key;
        pair_wipe(key);
        const FrRun mine = g_fr;
        const uint64_t cancels = g_fr_cancels;
        string got = frs_talk_wiped(g, line);
        if (got.rfind("busy", 0) == 0 && cancels == g_fr_cancels) {   // `busy invite`: the node holds an invite of no run of ours: ended, then the line once more (140.4)
            string cg = pair_talk(g, "dir friend invite-cancel made");
            LOG.line("FRIENDS", string("the node held an invite of no run of ours: cancelled (") + (cg == "ok" ? "ok" : "not taken") + "), the line sent once more");
            got = frs_talk_wiped(g, line);
        }
        pair_wipe(line);
        string text; double life = 0;
        const bool made = frs_inv_answer(got, text, life);
        const string no = made ? string() : string(frs_bound_refusal(got));   // never the answer itself (LK-I12)
        pair_wipe(got);
        if (cancels != g_fr_cancels) {       // 143.5: cancelled while the node was asked
            pair_wipe(text);
            frs_cancelled_meanwhile(g, mine.local, made ? "dir friend invite-cancel made" : nullptr, nullptr);
            refuse("not_available", "err.not_available", "cancelled");
            return true;
        }
        if (g_fr.local != mine.local) g_fr = mine;   // (an event of another run changed it while the node was asked)
        g_fr.asking = false;
        if (made) {
            g_fr.text = text; pair_wipe(text);
            g_fr.life_s = life; g_fr.shown_at = mono_ms(); g_fr.ends = unix_now() + life;
            g_fr.state = "showing";
            LOG.line("FRIENDS", "the invite: showing, made for one owner key, with no code (163)");
            string link = dnlink::invite_make(g_fr.text);
            J rr = J::obj(); rr.set("code", J()); rr.set("life_s", g_fr.life_s); rr.set("link", link); rr.set("keyed", true); rr.set("bound", true); rr.set("ends", std::floor(g_fr.ends));
            dnlink::wipe(link);
            c->reply_secret(id, rr);
            rr.wipe();
            frs_notify(true);
            return true;
        }
        LOG.line("FRIENDS", "the node refused the invite made for one owner key (" + no + ")");
        g_fr = FrRun();
        frs_notify(true);
        if (no == "busy") refuse("busy", "err.busy", "inviting");
        else if (no == "key" || no == "ownkey") refuse("bad_request", "err.bad_request", no.c_str());
        else if (no == "not_home" || no == "old_bound") refuse("not_available", "err.not_available", no.c_str());
        else refuse("not_ready", "err.f01", "node");
        return true;
    }
    if (op == "friend.invite" || op == "friend.accept") {
        bool home = op == "friend.invite";
        string name, code;
        if (!home) {
            const J* cj = a.get("code");
            code = cj && cj->is_str() ? cj->s : "";
            bool nine = code.size() == 9;
            for (char ch : code) if (ch < '0' || ch > '9') nine = false;
            if (!nine) { pair_wipe(code); refuse("bad_request", "err.bad_request", "code"); return true; }
        }
        if (!fit_name(name)) { pair_wipe(code); refuse("bad_request", "err.bad_request", "name"); return true; }
        if (!pair_node_up()) { pair_wipe(code); refuse("not_ready", "err.f01", nullptr); return true; }
        if (frs_run_lives()) { pair_wipe(code); refuse("busy", "err.busy", "inviting"); return true; }
        if (frs_count() >= 256) { pair_wipe(code); refuse("not_available", "err.not_available", "full"); return true; }
        unsigned char r[4];
        if (!random_bytes(r, sizeof r)) { pair_wipe(code); refuse("not_available", "err.not_available", "no random source"); return true; }
        pair_wipe(g_fr.code);
        g_fr = FrRun();
        g_fr.side = home ? "home" : "new"; g_fr.name = name; g_fr.local = "fr-" + hex(r, sizeof r); g_fr.asking = true;
        Child* n = node_child();
        g_fr.node_pid = n ? n->proc.pid() : 0;
        string line = home ? "pake show " + g_fr.local + " friend sign" : "pake enter " + code + " - - " + g_fr.local + " friend sign";
        pair_wipe(code);
        const FrRun mine = g_fr;
        const uint64_t cancels = g_fr_cancels;
        string got = pair_talk(g, line);
        if (got.rfind("busy", 0) == 0 && cancels == g_fr_cancels) {   // P142, `busy friend`: the node's slot holds a run this engine has none of (a run whose end it missed): ended, then the line once more
            string cg = pair_talk(g, "pake cancel friend");
            LOG.line("FRIENDS", string("the node held a friend's code of no run of ours: cancelled (") + (cg == "ok" ? "ok" : "not taken") + "), the line sent once more");
            got = pair_talk(g, line);
        }
        pair_wipe(line);
        unsigned long long life = 0; char digits[16] = {0};
        const bool coded = home && got.size() < 64 && sscanf(got.c_str(), "code %9[0-9] life %llu", digits, &life) == 2 && strlen(digits) == 9;
        // 140.4: beside the code, the keyed invite of directory-spec 3b.12. An answer that is not an invite (an older
        // node's usage line, a refusal) leaves the code and its own link, as section 137 gave them
        string inv_text, inv_no; double inv_life = 0;
        if (coded && cancels == g_fr_cancels) {
            const string iline = "dir friend invite-new fi-" + mine.local.substr(3);
            string ig = pair_talk(g, iline);
            if (ig.rfind("busy", 0) == 0) {   // `busy invite`: the node holds an invite this engine has none of: ended, then the line once more
                string cg = pair_talk(g, "dir friend invite-cancel made");
                LOG.line("FRIENDS", string("the node held an invite of no run of ours: cancelled (") + (cg == "ok" ? "ok" : "not taken") + "), the line sent once more");
                ig = pair_talk(g, iline);
            }
            if (!frs_inv_answer(ig, inv_text, inv_life)) inv_no = frs_inv_refusal(ig);
            pair_wipe(ig);   // (it may hold the text: never logged, masked or not)
        }
        if (cancels != g_fr_cancels) {       // 143.5: cancelled while the node was asked: what the node made for it is ended, and no run stands
            pair_wipe(got); dnos::wipe(digits, sizeof digits);
            const bool had_invite = !inv_text.empty();
            pair_wipe(inv_text);
            frs_cancelled_meanwhile(g, mine.local, "pake cancel friend", home && had_invite ? "dir friend invite-cancel made" : nullptr);
            refuse("not_available", "err.not_available", "cancelled");
            return true;
        }
        if (g_fr.local != mine.local) g_fr = mine;   // (an event of another run changed it while the node was asked)
        g_fr.asking = false;
        if (home) {
            if (coded) {
                g_fr.code = digits; dnos::wipe(digits, sizeof digits);
                g_fr.life_s = life > 0 && life <= 86400 ? (double)life : 86400.0;
                if (!inv_text.empty()) { g_fr.keyed = true; g_fr.text = inv_text; g_fr.life_s = std::min(g_fr.life_s, inv_life); pair_wipe(inv_text); }
                g_fr.shown_at = mono_ms();
                g_fr.ends = unix_now() + g_fr.life_s;
                if (g_fr.tries_left < 0) g_fr.tries_left = 5;
                g_fr.state = "showing";
                LOG.line("FRIENDS", g_fr.keyed ? string("the invite: showing, with its code") : "the friend's code: showing (no invite from the node: " + inv_no + ")");
                string link = g_fr.keyed ? dnlink::invite_make(g_fr.text) : dnlink::friend_make(g_fr.code);   // 137.2, 140.4
                J rr = J::obj(); rr.set("code", g_fr.code); rr.set("life_s", g_fr.life_s); rr.set("link", link); rr.set("keyed", g_fr.keyed); rr.set("ends", std::floor(g_fr.ends));
                dnlink::wipe(link);
                c->reply_secret(id, rr);     // 143.9: the answer holds the code and the link: wiped once written
                rr.wipe();
                pair_wipe(got);
                frs_notify(true);
                return true;
            }
            dnos::wipe(digits, sizeof digits);
        } else if (got == "ok") {
            if (g_fr.state == "idle") frs_run_set("joining");
            c->reply(id, J::obj());
            return true;
        }
        LOG.line("FRIENDS", string("the node refused the friend's pake ") + (home ? "show" : "enter") + ": " + (got.empty() ? string("no answer") : pair_masked(got)));
        const string no = frs_refusal(got);   // P142: the real node's refusals
        pair_wipe(got);
        g_fr = FrRun();
        frs_notify(true);
        if (no == "busy") refuse("busy", "err.busy", "inviting");
        else if (no == "not_home") refuse("not_available", "err.not_available", "not_home");
        else if (no == "code") refuse("bad_request", "err.bad_request", "code");
        else refuse("not_ready", "err.f01", "node");
        return true;
    }
    // rename and remove
    const J* ij = a.get("id");
    string want = ij && ij->is_str() ? ij->s : "";
    if (want.size() != 16) { refuse("bad_request", "err.bad_request", "id"); return true; }
    string name;
    if (op == "friend.rename" && !fit_name(name)) { refuse("bad_request", "err.bad_request", "name"); return true; }
    string key;
    for (auto& f : g_frs) if (f.state != "ended" && f.key.compare(0, 16, want) == 0) { key = f.key; break; }
    if (key.empty()) { refuse("not_found", "err.not_found", nullptr); return true; }
    if (!pair_node_up()) { refuse("not_ready", "err.f01", nullptr); return true; }
    string got = pair_talk(g, op == "friend.rename" ? "dir friend name " + key + " " + pair_pct(name) : "dir friend end " + key);
    if (got != "ok") {
        const string no = got.empty() ? "node" : frs_line_refusal(got);   // P142: `err not the home`, `err no such friend`, `err NAME: ...`
        LOG.line("FRIENDS", string("the node refused ") + (op == "friend.rename" ? "the name" : "the ending") + " (" + (got.empty() ? "no answer" : no) + ")");
        g_frs_want = true;
        if (no == "not_home") refuse("not_available", "err.not_available", "not_home");
        else if (no == "gone") refuse("not_found", "err.not_found", nullptr);
        else if (no == "name") refuse("bad_request", "err.bad_request", "name");
        else refuse("not_ready", "err.f01", nullptr);
        return true;
    }
    for (auto& f : g_frs) if (f.key == key) {
        if (op == "friend.rename") f.name = name;
        else { f.state = "ended"; f.devs.clear(); }
    }
    if (op == "friend.remove") friends_write();   // FRD-I2: his keys out of the file before the answer
    g_frs_want = true;
    frs_notify();
    c->reply(id, J::obj());
    return true;
}
