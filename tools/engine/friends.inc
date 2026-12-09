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
};
static FrRun g_fr;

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
    if (w == "wrong code" || w == "not found" || w == "code") return "code";         // the entering side: no computer showed that code, or its proof failed
    if (w == "no answer" || w == "no_answer" || w == "bad offer" || w == "no link pairing") return "no_answer";
    return "other";   // "not approved", "no random source", "peers file", a session name in use, a word of a later node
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
        if (g_fr.state == "showing") {
            double left = g_fr.life_s - (double)(mono_ms() - g_fr.shown_at) / 1000.0;
            i.set("code", g_fr.code); i.set("link", dnlink::friend_make(g_fr.code)); i.set("life_s", left > 0 ? std::floor(left) : 0.0);   // 137.2: the link is the code, written as an address
            i.set("tries_left", g_fr.tries_left >= 0 ? J(g_fr.tries_left) : J());
        }
        if (g_fr.state == "failed") i.set("why", g_fr.why);
        r.set("invite", i);
    }
    return r;
}
static string g_frs_last;   // the last object the pages were told, but for the code's time left
static void frs_notify(bool always = false) {
    J d = frs_obj();
    J cmp = d;
    if (const J* i = cmp.get("invite")) if (i->is_obj()) { J j = *i; j.set("life_s", J()); cmp.set("invite", j); }
    string now = dn::dump(cmp);
    if (!always && now == g_frs_last) { dnos::wipe(&now[0], now.size()); return; }
    if (!g_frs_last.empty()) dnos::wipe(&g_frs_last[0], g_frs_last.size());
    g_frs_last = now;
    std::vector<std::shared_ptr<Client>> cs = g_clients;
    for (auto& c : cs) {
        std::vector<double> subs;
        { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "friends") subs.push_back(s.first); }
        for (double s : subs) c->event(s, "friend.list", d);
    }
}
static void frs_run_set(const string& state, const string& why = "") {
    if (state != "showing") pair_wipe(g_fr.code);
    g_fr.state = state; g_fr.why = why; g_fr.asking = false;
    LOG.line("FRIENDS", "the friend's code: " + state + (why.empty() ? "" : " (" + why + ")"));
    frs_notify(true);
}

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
    if (!frs_run_lives()) { LOG.line("FRIENDS", "a friend's pake event of no run of ours (" + st + "); left"); return; }
    if (st == "showing") {
        g_fr.tries_left = e.num("tries_left", g_fr.tries_left);
        if (g_fr.state == "showing") frs_notify(true);
    } else if (st == "looking" || st == "found" || st == "pairing" || st == "signing") {   // P142: `found` is the real node's (the code was confirmed); no approval is asked in a friend's run
        if (g_fr.side == "new" && g_fr.state != "joining") frs_run_set("joining");
    } else if (st == "done") {
        string key = e.str("friend");
        if (frs_hex64(key) && !g_fr.name.empty()) devs_fire("dir friend name " + key + " " + pair_pct(g_fr.name));   // 133.1: the name the owner typed, once
        g_frs_want = true;
        frs_run_set("done");
    } else if (st == "failed") {
        string w = e.str("why");
        // P142: a cancel is always this engine's own line, and the op that sent it has ended the run already; its event
        // may come after the next run began (the node writes it before its answer), so it ends nothing here
        if (w == "cancelled") { LOG.line("FRIENDS", "the friend's code: the node says cancelled"); return; }
        frs_run_set("failed", frs_why(w));
    }
}

// each supervisor turn: a new node asked; the answer taken; the friends file after a change; the look while a page
// watches; a run whose node went, or whose code's life passed with no word from the node
static void frs_look() {
    Child* n = node_child();
    bool up = n && n->st == CS::UP && n->proc.running() && devs_paired();
    uint64_t now = mono_ms();
    if (frs_run_lives() && !g_fr.asking && (!n || !n->proc.running() || n->proc.pid() != g_fr.node_pid)) frs_run_set("failed", "node_gone");
    if (g_fr.state == "showing" && (double)(now - g_fr.shown_at) / 1000.0 > g_fr.life_s + scaled(5)) frs_run_set("failed", "timeout");
    if (!up) {
        if (g_frs_ask.valid() && g_frs_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) g_frs_ask.get();
        g_frs_pid = 0; g_frs_said_bad = false;
        frs_forget();
        return;
    }
    if (n->proc.pid() != g_frs_pid) { g_frs_pid = n->proc.pid(); g_frs_want = true; g_frs_said_bad = false; g_frs_known = false; }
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

// the ops (133.2); true when op was one of them (answered)
static bool frs_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a, std::unique_lock<std::mutex>& g) {
    if (op.rfind("friend.", 0) != 0) return false;
    auto refuse = [&](const char* code, const char* key, const char* why) { J d = J::obj(); if (why) d.set("why", why); c->error(id, code, key, d); };
    if (op != "friend.list" && op != "friend.invite" && op != "friend.invite.cancel" && op != "friend.accept" && op != "friend.link" && op != "friend.rename" && op != "friend.remove") return false;
    if (!devs_paired()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return true; }
    if (op == "friend.list") {
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "friends"; }
        g_frs_want = true;
        c->reply(id, frs_obj());
        return true;
    }
    if (!owner_exists()) { refuse("not_available", "err.not_available", "not_home"); return true; }   // FRD-I3
    if (op == "friend.invite.cancel") {
        if (frs_run_lives() && pair_node_up()) {
            string got = pair_talk(g, "pake cancel friend");
            if (got != "ok" && got != "err no pairing runs") LOG.line("FRIENDS", "the node's answer to pake cancel friend: " + (got.empty() ? string("none") : pair_masked(got)));   // (`err no pairing runs`: the run had ended by itself)
        }
        pair_wipe(g_fr.code);
        g_fr = FrRun();
        frs_notify(true);
        c->reply(id, J::obj());
        return true;
    }
    if (op == "friend.link") {   // 137.2: a link held as text read by the one reader; the answer is its code, or why not. Nothing is asked of the node and nothing accepted (LK-I1); the link is in no log (LK-I5)
        const J* lj = a.get("link");
        string code;
        const char* why = lj && lj->is_str() ? dnlink::friend_parse(lj->s, code) : "form";
        if (why) { refuse("bad_request", "err.bad_request", why); return true; }
        J rr = J::obj(); rr.set("code", code);
        pair_wipe(code);
        c->reply(id, rr);
        return true;
    }
    auto fit_name = [&](string& name) {
        const J* nj = a.get("name");
        name = nj && nj->is_str() ? dnos::name_fit(nj->s, 64, "") : "";
        while (!name.empty() && name.back() == ' ') name.pop_back();
        while (!name.empty() && name.front() == ' ') name.erase(name.begin());
        return !name.empty();
    };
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
        string got = pair_talk(g, line);
        if (got.rfind("busy", 0) == 0) {   // P142, `busy friend`: the node's slot holds a run this engine has none of (a run whose end it missed): ended, then the line once more
            string cg = pair_talk(g, "pake cancel friend");
            LOG.line("FRIENDS", string("the node held a friend's code of no run of ours: cancelled (") + (cg == "ok" ? "ok" : "not taken") + "), the line sent once more");
            got = pair_talk(g, line);
        }
        pair_wipe(line);
        if (g_fr.local != mine.local) g_fr = mine;   // (an event of another run changed it while the node was asked)
        g_fr.asking = false;
        if (home) {
            unsigned long long life = 0; char digits[16] = {0};
            if (got.size() < 64 && sscanf(got.c_str(), "code %9[0-9] life %llu", digits, &life) == 2 && strlen(digits) == 9) {
                g_fr.code = digits; dnos::wipe(digits, sizeof digits);
                g_fr.life_s = life > 0 && life <= 86400 ? (double)life : 86400.0;
                g_fr.shown_at = mono_ms();
                if (g_fr.tries_left < 0) g_fr.tries_left = 5;
                g_fr.state = "showing";
                LOG.line("FRIENDS", "the friend's code: showing");
                J rr = J::obj(); rr.set("code", g_fr.code); rr.set("life_s", g_fr.life_s); rr.set("link", dnlink::friend_make(g_fr.code));   // 137.2
                c->reply(id, rr);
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
