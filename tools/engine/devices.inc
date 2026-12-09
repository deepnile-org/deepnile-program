// ---- section 132 (round P134): My computers. The list's one source is the node's `dir owner devices` (directory-spec
// 3b.9): one signed record a computer, the time each was last seen. The engine keeps the last answer in memory alone,
// writes the friends file from it (section 52 part 1c), and sends the node the owner's rename and remove. All of it with
// g_mu held, but a line's talk to the node (pair_talk lets g_mu go while it waits) and the stat's making (devs_stat_look).
// DV-I4: no device key and no computer's name in a log line of this file; a page gets a key's first 8 bytes alone.
struct Dev {
    string key, name, system, stat;      // key: 64 hex; stat: the hex of 3b.9's OWN_STAT, "" none
    bool home = false, self = false, gone = false, up = false;
    double since = 0, revoked = 0, seen = -1;
    string rec_by;                       // section 149.5 (P147; 3b.11 REC-I8, mt-node v9.8v): own | kept | told; "" not known. A line with rec= and no rec-by= is an older node's, which only showed a computer's own word of this run: own
    double rec = 0, rec_heard = -1;      // P144 (directory-spec 3b.11, round 961, mt-node v9.8t): the made time of the owner's record that computer said it holds, 0 not known; the seconds since it said so
};
static std::vector<Dev> g_devs;
static bool g_devs_known = false;        // the node answered in this run of it
static bool g_devs_removed = false;      // the node's `REVOKED`: this computer was removed
// 144.3 (P145; directory-spec ODV-I12, FRC-I12, mt-node v9.8u): this computer holds a recovery that replaced its owner
// key. The node then holds no record of any computer and no friend, and its two lists are truly empty until the new
// home pairs this computer again. The engine knows it by the node's own words alone: `key=replaced` of the PAY line
// (credits.inc) or a waiting change cancelled with why `recovery` (recnew.inc). NAMED: a node with no pay path and no
// change waiting says neither, and its empty lists are then still not believed (P142's rule), the last lists staying.
static bool g_devs_replaced = false;
static void devs_replaced_set(bool on, const char* by) {
    if (on == g_devs_replaced) return;
    g_devs_replaced = on;
    LOG.line("DEVICES", on ? string("the node says this owner key was replaced by a recovery (") + by + "): its empty lists are believed until this computer is paired again"
                           : string("the node no longer says this owner key was replaced (") + by + ")");
    g_devs_want = true; g_frs_want = true;
}
static unsigned long g_devs_pid = 0;     // the node the answer is of
static std::future<string> g_devs_ask;
static uint64_t g_devs_next = 0, g_devs_look_next = 0, g_devs_watch_since = 0;
static bool g_devs_said_bad = false;     // an answer of another form, said once a node
static bool g_devs_named = false;        // the home's own name given once a node start (132.1)
static string g_devs_selfkey;            // this device's key, 64 hex ("" none yet)
static std::atomic<uint64_t> g_devs_stat_at{0};   // when this computer's stat is made again (devs_stat_look); 0: at once

static const string& devs_self_key() {
    if (g_devs_selfkey.empty() && dnos::exists(keyp(DN_T("device.key")))) {
        mtid::DevKey dev;
        if (read_protected_key(keyp(DN_T("device.key")), dev)) g_devs_selfkey = dev.name();
        dnos::wipe(dev.sk, sizeof dev.sk);
    }
    return g_devs_selfkey;
}
static bool devs_hex64(const string& s) {
    if (s.size() != 64) return false;
    for (char ch : s) if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) return false;
    return true;
}
static bool devs_watched() {
    for (auto& c : g_clients) { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "devices") return true; }
    return false;
}
static bool devs_removed_now() { return g_devs_known && g_devs_removed; }
static string devs_self_name() { if (g_devs_known) for (auto& d : g_devs) if (d.self) return d.name; return ""; }

// the friends file's other keys (section 52 part 1c): every computer of the list that is not removed, this one aside.
// false: the node has not answered in this run, so the file's other keys stay as they are (DV-I5)
static bool devs_file_keys(std::vector<string>& out) {
    out.clear();
    if (!g_devs_known) return false;
    if (g_devs_removed) return true;     // a removed computer trusts its own key alone
    for (auto& d : g_devs) if (!d.self && d.revoked <= 0) out.push_back(d.key);
    return true;
}

static bool devs_any_key(const string& k) { for (auto& d : g_devs) if (d.key == k) return true; return false; }

// a stat's parts (132.1): {"v":1,"parts":[{"model","held","of"}]}, at most 8 models and 512 bytes; anything else: null
static string g_devs_stat, g_devs_stat_sent;   // this computer's own stat (JSON), and the one the node has
static J devs_parts(const string& hexs) {
    std::vector<unsigned char> raw;
    if (hexs.empty() || hexs == "-" || !pair_unhex(hexs, raw, 512)) return J();
    J j; string text((const char*)raw.data(), raw.size());
    if (!dn::parse(text, j) || !j.is_obj() || j.num("v", 0) != 1) return J();
    const J* ps = j.get("parts");
    if (!ps || !ps->is_arr() || ps->a.size() > 8) return J();
    J out = J::arr();
    for (auto& p : ps->a) {
        if (!p.is_obj()) return J();
        string m = p.str("model"); double held = p.num("held", -1), of = p.num("of", -1);
        if (m.empty() || m.size() > 64 || dnos::name_fit(m, 64, "") != m || held < 0 || of < 1 || held > of || of > 4096 || held != std::floor(held) || of != std::floor(of)) return J();
        J o = J::obj(); o.set("model", m); o.set("held", held); o.set("of", of);
        const J* at = p.get("at");   // which parts, when the sender says (132.1): as many as held, each once, below of; else left out
        if (at && at->is_arr() && (double)at->a.size() == held) {
            bool good = true; std::vector<int> seen;
            for (auto& x : at->a) {
                if (!x.is_num() || x.n < 0 || x.n >= of || x.n != std::floor(x.n)) { good = false; break; }
                for (int y : seen) if (y == (int)x.n) good = false;
                seen.push_back((int)x.n);
            }
            if (good) o.set("at", *at);
        }
        out.push(o);
    }
    return out;
}
// P142, section 132 "which computers have not taken the new words": the node says nothing of it per computer (its
// `dir owner devices` line has no such field, `recstat` is this computer's own), so each engine says in its own stat
// the time of the OWNREC its node holds (`rec`, the record's `made`), and the others compare it with their own. -1: that
// computer's program did not say (an engine before 0.1.98, or no stat came)
static double devs_stat_rec(const string& hexs) {
    std::vector<unsigned char> raw;
    if (hexs.empty() || hexs == "-" || !pair_unhex(hexs, raw, 512)) return -1;
    J j; string text((const char*)raw.data(), raw.size());
    if (!dn::parse(text, j) || !j.is_obj() || j.num("v", 0) != 1) return -1;
    const J* r = j.get("rec");
    return r && r->is_num() && r->n > 0 && r->n < 1e11 && r->n == std::floor(r->n) ? r->n : -1;
}
// the real node's refusals of `dir owner name` and `dir owner revoke` (mt-node v9.8m: they begin `bad:`), each as one
// word of the engine's. A line the engine does not know is "node": the node's own text is never shown
static const char* devs_refusal(const string& got) {
    auto has = [&](const char* w) { return got.find(w) != string::npos; };
    if (has("without --owner-key")) return "not_home";
    if (has("cannot remove itself")) return "self";
    if (has("not one of this owner's computers") || has("a removed computer is not renamed")) return "gone";
    if (has("NAME (64 bytes")) return "name";
    return "node";
}
// P144 (135.4): which words a computer holds against this one's: "old", "new", "same", or nullptr (say nothing).
// node_mine, node_his: the node's `rec=` of this computer's own line and of the other's (0 not known); stat_mine,
// stat_his: P142's guess (this node's record, the other program's own stat; 0 or less: not known). The node's two
// figures are used together or not at all: one of the node's is never compared with one of the stat's
static const char* devs_words(double node_mine, double node_his, double stat_mine, double stat_his) {
    double mine = node_mine > 0 && node_his > 0 ? node_mine : stat_mine, his = node_mine > 0 && node_his > 0 ? node_his : stat_his;
    if (!(mine > 0 && his > 0)) return nullptr;
    return his < mine ? "old" : his > mine ? "new" : "same";
}
// section 152: "kept" or "told" when the word `old` was made from the node's own two figures and that computer's figure
// is not its own word of this run, with an age the node gave; else nullptr (own, the stats' guess, another word)
static const char* devs_words_by(const char* w, double self_rec, const Dev& d) {
    if (!w || strcmp(w, "old") || !(self_rec > 0 && d.rec > 0) || d.rec_heard < 0) return nullptr;
    return d.rec_by == "kept" ? "kept" : d.rec_by == "told" ? "told" : nullptr;
}
static const char* devs_words_selftest_fail() {
    auto is = [](const char* a, const char* b) { return (!a && !b) || (a && b && !strcmp(a, b)); };
    if (!is(devs_words(200, 100, 0, 0), "old") || !is(devs_words(200, 200, 0, 0), "same") || !is(devs_words(200, 300, 0, 0), "new")) return "the node's two figures";
    if (!is(devs_words(200, 100, 200, 300), "old")) return "the node's word did not come before the stat's";
    if (!is(devs_words(200, 0, 200, 100), "old") || !is(devs_words(0, 100, 200, 200), "same")) return "the stat's guess where the node says nothing";
    if (!is(devs_words(200, 0, 0, 100), nullptr) || !is(devs_words(0, 0, 0, 0), nullptr) || !is(devs_words(200, 0, 200, -1), nullptr)) return "something said with nothing known";
    return nullptr;
}
static const char* devs_state(const Dev& d) {
    if (d.self) return "here";
    if (d.revoked > 0) return "removed";
    double line = g_devs_watch_since && mono_ms() - g_devs_watch_since > scaled(120) ? 90.0 : 660.0;   // 132.2: 90 s once the looking has had its two meetings
    return d.up || (d.seen >= 0 && d.seen <= line) ? "online" : "offline";
}
static J devs_obj() {
    J r = J::obj(), a = J::arr();
    r.set("known", g_devs_known); r.set("home", owner_exists());
    r.set("removed", (g_devs_known && g_devs_removed) || crn_removed_now());   // section 151 (P147): the node's REVOKED line, or its PAY line's removed=1. What the page shows alone: the engine's own acts for a removed computer follow the node's list (devs_removed_now)
    r.set("replaced", g_devs_replaced);   // 144.3
    if (!g_devs_known || (g_devs_replaced && g_devs.empty())) {     // this computer alone, from what the engine itself knows
        J o = J::obj();
        o.set("id", devs_self_key().substr(0, 16)); o.set("name", dnos::name_fit(dnos::computer_name(), 64, "")); o.set("system", dnos::name_fit(dnos::system_name(), 32, ""));
        o.set("state", "here"); o.set("home", owner_exists()); o.set("since", J()); o.set("parts", J());
        a.push(o);
    } else {
        std::vector<const Dev*> v;
        for (auto& d : g_devs) v.push_back(&d);
        std::stable_sort(v.begin(), v.end(), [](const Dev* x, const Dev* y) {
            int kx = x->self ? 0 : x->revoked > 0 ? 2 : 1, ky = y->self ? 0 : y->revoked > 0 ? 2 : 1;
            return kx != ky ? kx < ky : x->since < y->since;
        });
        double self_rec = 0;
        for (auto& d : g_devs) if (d.self) self_rec = d.rec;
        for (const Dev* d : v) {
            J o = J::obj();
            o.set("id", d->key.substr(0, 16)); o.set("name", d->name); o.set("system", d->system);
            o.set("state", devs_state(*d)); o.set("home", d->home); o.set("since", d->since > 0 ? J(d->since) : J());
            if (d->revoked > 0) o.set("told", d->gone);
            if (d->revoked <= 0 && cr_pen_held(d->key.substr(0, 16))) o.set("check", "held");   // section 148.3 (P146): no amount here
            if (d->revoked <= 0) { const double ou = cr_pen_out_until(d->key.substr(0, 16), d->self); if (ou > 0) o.set("out_until", ou); }   // section 154.4 (P148): kept out until a day; the page says dv.out (155.2)
            if (!d->self && d->revoked <= 0 && !d->up && d->seen >= 0) o.set("seen", d->seen);   // seconds since it was last seen, while the node remembers
            if (!d->self && d->revoked <= 0) {
                // P144 (135.4): the node's own word first (mt-node v9.8t: `rec=` of that computer's line against `rec=` of
                // this computer's own line); P142's guess from each program's stat only where the node says nothing (an
                // older node, or `rec=0`: that computer has not been heard since this node started)
                const char* w = devs_words(self_rec, d->rec, rc_made(), devs_stat_rec(d->stat));
                if (w) o.set("words", w);
                // section 152 (P147, RB-I1): a record that is not that computer's own word of this run is never shown
                // as "now": the page gets how it is known and its age, and says the fact with its time
                const char* by = devs_words_by(w, self_rec, *d);
                if (by) { o.set("words_by", by); o.set("words_age", d->rec_heard); }
            }
            // this computer's own parts are the engine's own stat (the node need not echo it)
            o.set("parts", !d->self ? devs_parts(d->stat) : g_devs_stat.empty() ? J() : devs_parts(hex((const unsigned char*)g_devs_stat.data(), g_devs_stat.size())));
            a.push(o);
        }
    }
    r.set("devices", a);
    return r;
}
static string g_devs_last;   // the last object the pages were told
static void devs_notify(bool always = false) {
    J d = devs_obj(); string now = dn::dump(d);
    if (!always && now == g_devs_last) return;
    g_devs_last = now;
    std::vector<std::shared_ptr<Client>> cs = g_clients;
    for (auto& c : cs) {
        std::vector<double> subs;
        { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "devices") subs.push_back(s.first); }
        for (double s : subs) c->event(s, "device.list", d);
    }
}

// the node's answer (3b.9's `dir owner devices`): [REVOKED from=T] then one DEVICE line a record, then `ok N`.
// false: another form (an older node's `bad:`, a cut answer): the last list stays (132.4)
static bool devs_take(const string& got) {
    std::vector<Dev> v; bool removed = false, ended = false; long said = -1; int skipped = 0;
    size_t i = 0;
    while (i < got.size() && !ended) {
        size_t e = got.find('\n', i); if (e == string::npos) e = got.size();
        string l = got.substr(i, e - i); i = e + 1;
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.empty()) continue;
        if (l.rfind("REVOKED", 0) == 0) { removed = true; continue; }
        if (l.rfind("ok ", 0) == 0) { said = atol(l.c_str() + 3); ended = true; continue; }
        if (l.rfind("DEVICE ", 0) != 0) return false;
        Dev d; std::map<string, string> kv; bool first = true;
        size_t p = 7;
        while (p < l.size()) {
            size_t q = l.find(' ', p); if (q == string::npos) q = l.size();
            string w = l.substr(p, q - p); p = q + 1;
            if (first) { d.key = w; first = false; continue; }
            size_t eq = w.find('='); if (eq != string::npos) kv[w.substr(0, eq)] = w.substr(eq + 1);
        }
        if (!devs_hex64(d.key)) { skipped++; continue; }
        auto num = [&](const char* k, double dflt) { auto it = kv.find(k); if (it == kv.end() || it->second.empty()) return dflt; char* end = nullptr; double x = strtod(it->second.c_str(), &end); return end && *end == 0 ? x : dflt; };
        d.since = num("since", 0); d.revoked = num("revoked", 0); d.seen = num("seen", -1);
        d.home = num("home", 0) == 1; d.self = num("self", 0) == 1; d.gone = num("gone", 0) == 1; d.up = num("up", 0) == 1;
        d.name = kv.count("name") && kv["name"] != "-" ? pair_unpct(kv["name"]) : "";
        d.system = kv.count("system") && kv["system"] != "-" ? dnos::name_fit(pair_unpct(kv["system"]), 32, "") : "";
        d.stat = kv.count("stat") && kv["stat"] != "-" && kv["stat"].size() <= 1024 ? kv["stat"] : "";
        d.rec = num("rec", 0); d.rec_heard = num("rec-heard", -1);   // v9.8t's two fields; a line without them (an older node) reads as not known
        if (!(d.rec > 0 && d.rec < 1e11 && d.rec == std::floor(d.rec))) { d.rec = 0; d.rec_heard = -1; }
        if (d.rec > 0) { const string by = kv.count("rec-by") ? kv["rec-by"] : string("own"); d.rec_by = (by == "own" || by == "kept" || by == "told") ? by : string(); }   // 149.5: a later word reads as not known
        if (d.rec > 0 && d.rec_by.empty()) { d.rec = 0; d.rec_heard = -1; }   // not known how: the node's figure is not used (the engine's own guess stays, 135.4)
        if (v.size() < 64) v.push_back(std::move(d));
    }
    if (!ended || said < 0 || (size_t)said != v.size() + (size_t)skipped) return false;
    // P142: the real node answers `ok 0` while it has no owner yet, and a joined computer's node may hold the others'
    // records a moment before its own. A list that names no computer as this one (and no removal of it) is not the list
    // yet: the last one stays, the friends file keeps its keys (DV-I5), the node's next `devices` event asks again
    bool self_named = removed;
    for (auto& d : v) if (d.self) self_named = true;
    if (!self_named && g_devs_replaced && v.empty() && !skipped) {   // 144.3: a true empty list
        g_devs.clear(); g_devs_removed = false; g_devs_known = true;
        return true;
    }
    if (!self_named) return false;
    if (skipped) LOG.line("DEVICES", std::to_string(skipped) + " line(s) of the node's list skipped: a key of another form");
    g_devs = std::move(v); g_devs_removed = removed; g_devs_known = true;
    return true;
}

static void devs_fire(const string& line) {   // one line to the node, not waited for
    Child* n = node_child();
    if (!n) return;
    string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
    std::thread([host, port, tok, line] { string x; dnos::tcp_talk(host, port, "auth " + tok + "\n" + line + "\n", x, 2000); }).detach();
}
static bool devs_paired() { return owner_exists() || g_joined; }
static void devs_forget() {
    if (!g_devs_known && g_devs.empty()) return;
    g_devs.clear(); g_devs_known = false; g_devs_removed = false;
    devs_notify();
}

// each supervisor turn: a new node asked; the answer taken; the friends file and {open} after a change; the home's own
// name; the look while a page watches; this computer's stat given
static void devs_look() {
    Child* n = node_child();
    bool up = n && n->st == CS::UP && n->proc.running() && devs_paired();
    uint64_t now = mono_ms();
    if (!up) {
        if (g_devs_ask.valid() && g_devs_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) g_devs_ask.get();
        g_devs_pid = 0; g_devs_named = false; g_devs_said_bad = false; g_devs_stat_sent.clear();
        devs_forget();
        return;
    }
    if (n->proc.pid() != g_devs_pid) {       // another node: its list asked at once
        g_devs_pid = n->proc.pid(); g_devs_want = true; g_devs_named = false; g_devs_said_bad = false; g_devs_stat_sent.clear();
        g_devs_known = false;
    }
    if (g_devs_ask.valid() && g_devs_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_devs_ask.get();
        int before = g_friends_others;
        const bool knew = g_devs_known;
        if (devs_take(got)) {
            if (!knew) g_frs_want = true;   // P142: the friends' list is taken once this one is (friends.inc)
            friends_write();
            bool open_now = share_obj().flag("on") || g_friends_others > 0;   // part 2b; only when the other computers came or went: a change of sharing alone starts nothing again here
            if ((before > 0) != (g_friends_others > 0) && open_now != g_node_open_given && !pair_running() && !ask_any_open() && n->st != CS::STOPPING) {
                LOG.line("DEVICES", n->name + " started again: its --open follows the owner's other computers (section 132.1)");   // part 2b
                ask_stop(*n, true);
            }
            if (!g_devs_named && owner_exists()) for (auto& d : g_devs) if (d.self && d.name.empty() && d.revoked <= 0) {
                g_devs_named = true;       // once a node start, whatever it answers
                devs_fire("dir owner name " + d.key + " " + pair_pct(dnos::name_fit(dnos::computer_name(), 64, "Computer")) + " " + pair_pct(dnos::name_fit(dnos::system_name(), 32, "Computer")));
                g_devs_want = true;
            }
            devs_notify();
        } else if (!g_devs_said_bad) {
            g_devs_said_bad = true;
            LOG.line("DEVICES", "the node's answer to dir owner devices was of another form (" + (got.empty() ? string("no answer") : got.rfind("bad", 0) == 0 ? string("bad: an older node") : got.rfind("ok ", 0) == 0 || got.find("\nok ") != string::npos ? string("it names no computer as this one yet") : string("cut")) + "); the list stays as it was");
        }
    }
    bool watched = devs_watched();
    if (!watched) g_devs_watch_since = 0;
    else if (!g_devs_watch_since) { g_devs_watch_since = now; g_devs_look_next = 0; }
    if (watched && now >= g_devs_look_next) { g_devs_look_next = now + scaled(300); devs_fire("dir owner look"); }
    if (!g_devs_ask.valid() && (g_devs_want || (watched && now >= g_devs_next))) {
        g_devs_want = false; g_devs_next = now + scaled(watched && g_devs_watch_since && now - g_devs_watch_since < scaled(120) ? 10 : 60);
        string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
        g_devs_ask = std::async(std::launch::async, [host, port, tok] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\ndir owner devices\n", got, 2000); return got; });
    }
    if (watched) devs_notify();   // a state that crossed its line with no word from the node
    if (g_devs_known && !g_devs_removed && !g_devs_stat.empty() && g_devs_stat != g_devs_stat_sent) {
        g_devs_stat_sent = g_devs_stat;
        devs_fire("dir owner stat " + hex((const unsigned char*)g_devs_stat.data(), g_devs_stat.size()));
    }
}

// what this computer holds, for its owner's other computers (132.1); never under g_mu (the models' lock first)
static void devs_stat_look() {
    uint64_t now = mono_ms();
    if (now < g_devs_stat_at.load()) return;
    g_devs_stat_at = now + scaled(5);
    J ml = model_list(), parts = J::arr();
    if (ml.is_arr()) for (auto& m : ml.a) {
        const J* held = m.get("held");
        if (!held || !held->is_arr() || held->a.empty() || parts.a.size() >= 8) continue;
        J o = J::obj(); o.set("model", m.str("id")); o.set("held", (double)held->a.size()); o.set("of", m.num("parts", 0)); o.set("at", *held); parts.push(o);
    }
    double made = 0;   // P142: the time of the OWNREC this computer's node holds, for the others' "has not taken the new words yet"
    { std::lock_guard<std::mutex> g(g_mu); made = rc_made(); }
    string s;
    for (;;) {
        J j = J::obj(); j.set("v", 1); j.set("parts", parts); if (made > 0) j.set("rec", made);
        s = dn::dump(j);
        if (s.size() <= 512 || parts.a.empty()) break;
        parts.a.pop_back();
    }
    std::lock_guard<std::mutex> g(g_mu);
    g_devs_stat = s;
}

// P142: the op's answer for a line the real node refused, by devs_refusal's word; the list is asked again, so a row the
// node no longer holds leaves the page
static void devs_refused(const std::shared_ptr<Client>& c, const J& id, const string& got) {
    const string why = devs_refusal(got);
    g_devs_want = true;
    J d = J::obj();
    if (why == "not_home" || why == "self") { d.set("why", why); c->error(id, "not_available", "err.not_available", d); }
    else if (why == "gone") c->error(id, "not_found", "err.not_found");
    else if (why == "name") { d.set("why", "name"); c->error(id, "bad_request", "err.bad_request", d); }
    else c->error(id, "not_ready", "err.f01", d);
}
// the three ops (132.2); true when op was one of them (answered)
static bool devs_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a, std::unique_lock<std::mutex>& g) {
    if (op != "device.list" && op != "device.rename" && op != "device.remove") return false;
    auto refuse = [&](const char* code, const char* key, const char* why) { J d = J::obj(); if (why) d.set("why", why); c->error(id, code, key, d); };
    if (!devs_paired()) { J d = J::obj(); d.set("for", "id.owner.new"); c->error(id, "not_ready", "err.not_ready", d); return true; }
    if (op == "device.list") {
        { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "devices"; }
        g_devs_want = true;
        J d = devs_obj(); g_devs_last = dn::dump(d);
        c->reply(id, d);
        return true;
    }
    if (!owner_exists()) { refuse("not_available", "err.not_available", "not_home"); return true; }   // DV-I3
    const J* ij = a.get("id");
    string want = ij && ij->is_str() ? ij->s : "";
    if (want.size() != 16) { refuse("bad_request", "err.bad_request", "id"); return true; }
    string name;
    if (op == "device.rename") {
        const J* nj = a.get("name");
        name = nj && nj->is_str() ? dnos::name_fit(nj->s, 64, "") : "";
        while (!name.empty() && name.back() == ' ') name.pop_back();
        while (!name.empty() && name.front() == ' ') name.erase(name.begin());
        if (name.empty()) { refuse("bad_request", "err.bad_request", "name"); return true; }
    }
    Child* n = node_child();
    if (!g_devs_known || !n || n->st != CS::UP || !n->proc.running()) { refuse("not_ready", "err.f01", nullptr); return true; }
    const Dev* d = nullptr;
    for (auto& x : g_devs) if (x.key.compare(0, 16, want) == 0) { d = &x; break; }
    if (!d) { c->error(id, "not_found", "err.not_found"); return true; }
    string key = d->key;
    if (op == "device.rename") {
        if (d->revoked > 0) { c->error(id, "not_found", "err.not_found"); return true; }
        string line = "dir owner name " + key + " " + pair_pct(name) + " " + (d->system.empty() ? string("-") : pair_pct(d->system));
        string got = pair_talk(g, line);
        if (got != "ok") { LOG.line("DEVICES", string("the node did not take a computer's new name (") + (got.empty() ? "no answer" : devs_refusal(got)) + ")"); devs_refused(c, id, got); return true; }
        for (auto& x : g_devs) if (x.key == key) x.name = name;
        LOG.line("DEVICES", "the owner renamed one of his computers");
        g_devs_want = true;
        c->reply(id, J::obj());
        devs_notify();
        return true;
    }
    if (d->self) { refuse("not_available", "err.not_available", "self"); return true; }
    if (d->revoked > 0) { c->reply(id, J::obj()); return true; }
    string got = pair_talk(g, "dir owner revoke " + key);
    if (got != "ok") { LOG.line("DEVICES", string("the node did not take a computer's removal (") + (got.empty() ? "no answer" : devs_refusal(got)) + ")"); devs_refused(c, id, got); return true; }
    for (auto& x : g_devs) if (x.key == key && x.revoked <= 0) { x.revoked = (double)time(nullptr); x.gone = false; x.up = false; }
    friends_write();     // DV-I2: out of the file before the answer
    LOG.line("DEVICES", "the owner removed one of his computers; its key is out of the friends file");
    g_devs_want = true;
    c->reply(id, J::obj());
    devs_notify();
    return true;
}
