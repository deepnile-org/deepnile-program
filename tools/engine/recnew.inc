// New recovery words with other computers, and the two days without the current ones (docs/program-spec.md 135, round
// P137; the network's directory-spec 3b.11: RECNEW, RECNO, `dir owner recnew|recno|recstat`, the `recnew` event).
// Included by dn_engine.cpp after friends.inc; every function is called with g_mu held. No word, seed, key or
// signature of this file is logged or written to the state (RW-I2): the kept OWNREC is public bytes.

struct RcState { bool known = false; string state = "none"; double left = 0, hear = 0; bool mine = false, due = false; uint64_t read_at = 0; string ownrec; };
static RcState g_rc;
static bool g_rc_want = false, g_rc_bad_said = false, g_rc_write_said = false, g_rc_checking_said = false;
static uint64_t g_rc_pid = 0, g_rc_next = 0;
static std::future<string> g_rc_ask;
// 143.6 (P145, RW-I8): each of this engine's own lines that change the node's state (its recno, its recnew) counts up;
// an answer to `dir owner recstat` asked under an older count is dropped and asked again, so that a look on its way at
// the engine's own stop never brings "waiting" back
static uint64_t g_rc_gen = 0, g_rc_ask_gen = 0;
static void rc_own_word() { g_rc_gen++; g_rc_want = true; }
// 143.10 (P145): why the node says a waiting change was cancelled (directory-spec 3b.11, mt-node v9.8u: the event's
// `why`), kept for the look that finds the change gone. One of the page's words, or "" (an older node says none;
// "stop-here" is this computer's own press and is told to no page)
static string g_rc_why; static uint64_t g_rc_why_at = 0;
static const char* rc_why_word(const string& w) {
    if (w == "stop") return "stop";             // another computer's RECNO
    if (w == "removed") return "removed";       // this computer holds a REVOKE of itself
    if (w == "recovery") return "recovery";     // a SUCCEED of this owner is held
    if (w == "owner") return "owner";           // this computer was paired to another owner
    return "";                                  // "stop-here", none, or a word of a later node
}
static void rc_event(const J& e) {
    if (e.str("what") == "cancelled") {
        g_rc_why = rc_why_word(e.str("why")); g_rc_why_at = mono_ms();
        if (g_rc_why == "recovery") devs_replaced_set(true, "a change cancelled by it");   // 144.3
    }
    rc_wanted();
}
static string g_rc_kept;                       // the home's new OWNREC while the node holds its change (hex; state.json's `recnew`)
static unsigned char g_renew_old[32];          // the old recovery seed, from the typed words, until the check or a cancel (RW-I3)
static bool g_renew_old_held = false, g_renew_lost = false;
static void renew_old_wipe() { dnos::wipe(g_renew_old, sizeof g_renew_old); g_renew_old_held = false; g_renew_lost = false; }
static void rc_wanted() { g_rc_want = true; }
static const string& rc_kept() { return g_rc_kept; }
static void rc_keep(const string& hex) { g_rc_kept = hex; }
static void rc_hold_old(const unsigned char seed[32]) { memcpy(g_renew_old, seed, 32); g_renew_old_held = true; }

// the seconds to the date, as last read and counted on from then (the node's `left` is the time to one fixed date since
// mt-node v9.8q, so the date a page shows is the same at every look)
static double rc_left_now() { double left = g_rc.left - (double)(mono_ms() - g_rc.read_at) / 1000.0; return left > 0 ? std::floor(left) : 0.0; }
// "checking" (P142; 3b.11's DUE): the date has come and this computer is hearing the owner's other computers before the
// new words work. The node says it (`due=1`); the engine says it too once its own count of `left` reaches 0, so that no
// page ever shows a change "in 0 minutes" between two looks.
static bool rc_checking() { return g_rc.known && g_rc.state == "waiting" && (g_rc.due || rc_left_now() <= 0); }
static J rc_change() {
    if (!g_rc.known || g_rc.state != "waiting") return J();
    J o = J::obj();
    if (rc_checking()) {
        double hear = g_rc.due ? g_rc.hear - (double)(mono_ms() - g_rc.read_at) / 1000.0 : -1;
        o.set("state", "checking"); o.set("left_s", 0.0); o.set("mine", g_rc.mine);
        o.set("hear_s", !g_rc.due ? J() : J(hear > 0 ? std::floor(hear) : 0.0));   // the most this computer still listens (an hour of running at most); null until the node said it
        return o;
    }
    o.set("state", "waiting"); o.set("left_s", rc_left_now()); o.set("mine", g_rc.mine);
    return o;
}
// the time of the OWNREC the node holds now (its `made`, unix seconds), 0 when not known: what this computer tells its
// owner's other computers in its stat, so each can say which has not taken new words yet (devices.inc, section 132)
static double rc_made() {
    std::vector<unsigned char> raw;
    if (!g_rc.known || g_rc.ownrec.size() != 282 || !pair_unhex(g_rc.ownrec, raw, 141) || raw.size() != 141) return 0;
    return (double)mtcard::ownrec_made(std::string((const char*)raw.data(), raw.size()));
}
static J rc_obj() { J r = J::obj(); r.set("change", rc_change()); return r; }
static void rc_notify() { notify("recovery", rc_obj()); }

// the home's two files with a new OWNREC: `owner.key.ownrec`, and `device.key.owner`'s second line (its field 13 stays)
static bool rc_write_files(const string& rec_hex) {
    string own;
    if (!read_file(keyp(DN_T("device.key.owner")), own, 8192)) return false;
    size_t e = own.find('\n');
    if (e == string::npos) return false;
    string f13 = own.substr(0, e);
    while (!f13.empty() && (f13.back() == '\r' || f13.back() == ' ')) f13.pop_back();
    return write_atomic(keyp(DN_T("owner.key.ownrec")), rec_hex + "\n") && write_atomic(keyp(DN_T("device.key.owner")), f13 + "\n" + rec_hex + "\n");
}

// the node's answer to `dir owner recstat` (3b.11): `REC state=none` | `REC state=waiting left=N mine=0|1 hash=...
// [due=0|1 hear=N]` (the last two since mt-node v9.8q; a line without them is v9.8o's or v9.8p's and reads as not due),
// then `OWNREC <282 hex>` (the one held now, on every computer that has an owner, waiting or not), then `ok`.
// false: another form (an older node's `bad:`, a cut answer)
static bool rc_take(const string& got) {
    RcState s; bool rec = false, ended = false;
    size_t i = 0;
    while (i < got.size() && !ended) {
        size_t e = got.find('\n', i); if (e == string::npos) e = got.size();
        string l = got.substr(i, e - i); i = e + 1;
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.empty()) continue;
        if (l == "ok") { ended = true; continue; }
        if (l.rfind("OWNREC ", 0) == 0) {
            s.ownrec = l.substr(7);
            if (s.ownrec.size() != 282) return false;
            for (char ch : s.ownrec) if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) return false;
            continue;
        }
        if (l.rfind("REC ", 0) != 0 || rec) return false;
        rec = true;
        std::map<string, string> kv;
        size_t p = 4;
        while (p < l.size()) {
            size_t q = l.find(' ', p); if (q == string::npos) q = l.size();
            string w = l.substr(p, q - p); p = q + 1;
            size_t eq = w.find('='); if (eq != string::npos) kv[w.substr(0, eq)] = w.substr(eq + 1);
        }
        s.state = kv["state"];
        if (s.state != "none" && s.state != "waiting") return false;
        if (s.state == "waiting") {
            char* end = nullptr; s.left = strtod(kv["left"].c_str(), &end);
            if (kv["left"].empty() || !end || *end || s.left < 0 || s.left > 400000) return false;
            s.mine = kv["mine"] == "1";
            s.due = kv["due"] == "1";
            if (s.due) { char* e2 = nullptr; s.hear = strtod(kv["hear"].c_str(), &e2); if (kv["hear"].empty() || !e2 || *e2 || s.hear < 0) s.hear = 0; if (s.hear > 7200) s.hear = 7200; }
        }
    }
    if (!ended || !rec) return false;
    s.known = true; s.read_at = mono_ms();
    g_rc = s;
    return true;
}

// the home, once the node no longer waits: the kept OWNREC is the node's now (applied: the two files written, RW-I1),
// or it is not (stopped: dropped)
static void rc_settle() {
    if (g_rc_kept.empty() || !owner_exists() || !g_rc.known || g_rc.state != "none" || g_rc.ownrec.empty()) return;
    if (g_rc.ownrec == g_rc_kept) {
        if (!rc_write_files(g_rc_kept)) {
            if (!g_rc_write_said) LOG.line("IDENTITY", "the owner's record could not be written with the new words' key (F07); tried again");
            g_rc_write_said = true;
            return;
        }
        g_rc_write_said = false;
        g_rc_kept.clear(); g_rec_state = "confirmed"; save_state(false);
        LOG.line("IDENTITY", "the new recovery words work now on this computer: the owner's record names their key (section 135)");
    } else {
        g_rc_kept.clear(); save_state(false);
        LOG.line("IDENTITY", "the change of recovery words was stopped: the current words stay (section 135)");
    }
}

// each supervisor turn: a new node asked; the answer taken; asked again every 60 s while a change waits or one is kept
static void rc_look() {
    Child* n = node_child();
    bool up = n && n->st == CS::UP && n->proc.running() && devs_paired();
    uint64_t now = mono_ms();
    if (!up) {
        if (g_rc_ask.valid() && g_rc_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) g_rc_ask.get();
        g_rc_pid = 0; g_rc_bad_said = false;
        return;   // the change stays what it was last known (135.1)
    }
    if (n->proc.pid() != g_rc_pid) { g_rc_pid = n->proc.pid(); g_rc_want = true; g_rc_bad_said = false; }
    if (g_rc_ask.valid() && g_rc_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_rc_ask.get();
        string was = g_rc.state; bool mine = g_rc.mine, known = g_rc.known;
        string made_was = g_rc.ownrec;
        if (g_rc_ask_gen != g_rc_gen) g_rc_want = true;   // 143.6: asked before this engine's own word to the node: not believed, asked again
        else if (rc_take(got)) {
            if (made_was != g_rc.ownrec) g_devs_stat_at = 0;   // the record changed: this computer's stat says so at once (132.1)
            rc_settle();
            // P142: a change that waited is over by the node's word, not by a press here (the stop's op sets `none` itself, so
            // it never comes this way): the pages are told once how it ended, by the record the node holds before and
            // after. `applied`: it holds another one now; `stopped`: the same one (a stop from another computer, a
            // removal of this one, a recovery). Not said when either record was not given.
            if (known && was == "waiting" && g_rc.state == "none" && !made_was.empty() && !g_rc.ownrec.empty()) {
                const bool applied = made_was != g_rc.ownrec;
                J r = rc_obj(); r.set("ended", applied ? "applied" : "stopped");
                // 143.10: the node's own word for why, when it said one in the last two minutes
                if (!applied && !g_rc_why.empty() && mono_ms() - g_rc_why_at <= (uint64_t)scaled(120)) r.set("why", g_rc_why);
                g_rc_why.clear();
                notify("recovery", r);
            }
            else if (!known || was != g_rc.state || mine != g_rc.mine || g_rc.state == "waiting") rc_notify();
        } else if (!g_rc_bad_said) {
            g_rc_bad_said = true;
            LOG.line("IDENTITY", string("the node's answer to dir owner recstat was of another form (") + (got.empty() ? "no answer" : got.rfind("bad", 0) == 0 ? "bad: an older node" : "cut") + "); no change of words is shown (section 135)");
        }
    }
    bool live = (g_rc.known && g_rc.state == "waiting") || !g_rc_kept.empty();
    bool checking = rc_checking();
    if (checking != g_rc_checking_said) {   // the date came between two looks: the pages are told, the node asked at once
        g_rc_checking_said = checking;
        if (checking) { g_rc_want = true; rc_notify(); }
    }
    if (!g_rc_ask.valid() && (g_rc_want || (live && now >= g_rc_next))) {
        g_rc_want = false; g_rc_next = now + scaled(checking ? 10 : 60); g_rc_ask_gen = g_rc_gen;   // while checking the node applies within seconds once the others were heard: looked at more often
        string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
        g_rc_ask = std::async(std::launch::async, [host, port, tok] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\ndir owner recstat\n", got, 2000); return got; });
    }
}

// the real node's refusals of `dir owner recnew` and `dir owner recno` (directory-spec 3b.11, "The control lines as
// built"), each as one word of the engine's that a page has words for. A line the engine does not know is "refused":
// the node's own text is never shown and never logged.
static string rc_refusal(const string& got) {
    auto has = [&](const char* w) { return got.find(w) != string::npos; };
    if (got.empty()) return "node";
    if (got.rfind("err recnew:", 0) == 0) {
        if (has("not the home")) return "not_home";
        if (has("one waits")) return "change";
        if (has("not newer than the record held")) return "clock";       // this computer's clock reads earlier than the record it holds
        if (has("this owner key was replaced")) return "replaced";      // the owner was recovered on another computer (a SUCCEED is held)
        return "refused";   // the record or the signature does not check, a form of another kind, `not taken`
    }
    if (got.rfind("err recno:", 0) == 0) {
        if (has("none waits")) return "none";
        if (has("this computer was removed")) return "removed";
        return "refused";   // `not made`
    }
    if (got.rfind("bad", 0) == 0) return "node";   // a node older than 3b.11
    return "refused";
}

// id.recovery.check's yes (135.1): the new OWNREC given to the node. "now": written; "later": the node waits; else
// why not, one of rc_refusal's words (or "node", "write")
static string rc_give(std::unique_lock<std::mutex>& g, const mtid::DevKey& owner, const unsigned char new_seed[32], double& left_s) {
    left_s = 0;
    mtid::DevKey nk; mtid::ed25519_keypair(new_seed, nk.sk, nk.pk); dnos::wipe(nk.sk, sizeof nk.sk);
    const std::string rec = mtcard::ownrec_make(owner, nk.pk, (uint64_t)time(nullptr));
    unsigned char oldpk[32];
    bool have_old = ownrec_recovery(oldpk);
    string sig = "-";
    if (g_renew_old_held && have_old) {
        mtid::DevKey ok; mtid::ed25519_keypair(g_renew_old, ok.sk, ok.pk);
        std::string body = "DNRN1" + rec; body.append((const char*)ok.pk, 32);
        sig = hexs(mtcard::own_sig(ok, "DNILE-RECNEW1", body));
        dnos::wipe(ok.sk, sizeof ok.sk);
    }
    string line = "dir owner recnew " + hexs(rec) + " " + (have_old ? hex(oldpk, 32) : string(64, '0')) + " " + sig;
    const bool is_signed = sig != "-";
    Child* n = node_child();
    bool up = n && n->st == CS::UP && n->proc.running();
    // P142 (3b.11's as-built: while one waits the node refuses a signed change too, `err recnew: one waits`): the owner
    // who has his current words stops the waiting change first, then gives the signed one. An unsigned change never
    // replaces one that waits.
    string got;
    if (up && is_signed && ((g_rc.known && g_rc.state == "waiting") || !g_rc_kept.empty())) {
        string no = pair_talk(g, "dir owner recno");
        if (no != "ok" && no != "err recno: none waits") {
            LOG.line("IDENTITY", string("the waiting change of recovery words could not be stopped before the new one (") + rc_refusal(no) + "); nothing changed (section 135)");
            dnos::wipe(&sig[0], sig.size()); dnos::wipe(&line[0], line.size());
            g_rc_want = true;
            return rc_refusal(no);
        }
        if (no == "ok") { LOG.line("IDENTITY", "the waiting change of recovery words was stopped: new words are being made with the current ones (section 135)"); g_rc.state = "none"; rc_own_word(); }   // this computer's own stop: no page is told another one did it
        if (!g_rc_kept.empty()) { g_rc_kept.clear(); save_state(false); }
    }
    got = up ? pair_talk(g, line) : "";
    if (got == "err recnew: one waits" && is_signed) {   // the node held a change this engine had not heard of yet
        string no = pair_talk(g, "dir owner recno");
        if (no == "ok" || no == "err recno: none waits") { if (no == "ok") { g_rc.state = "none"; rc_own_word(); } if (!g_rc_kept.empty()) { g_rc_kept.clear(); save_state(false); } got = pair_talk(g, line); }
    }
    if (is_signed) dnos::wipe(&sig[0], sig.size());
    dnos::wipe(&line[0], line.size());
    if (got == "ok applied") {
        rc_own_word();
        if (!rc_write_files(hexs(rec))) return "write";
        return "now";
    }
    if (got.rfind("ok waiting", 0) == 0) {
        left_s = got.size() > 11 ? atof(got.c_str() + 11) : 172800.0;
        if (left_s <= 0 || left_s > 400000) left_s = 172800.0;
        g_rc_kept = hexs(rec); rc_own_word(); save_state(false);
        return "later";
    }
    if (got.rfind("err", 0) == 0) {
        const string why = rc_refusal(got);
        LOG.line("IDENTITY", "the node refused the new recovery words (" + why + "); nothing changed (section 135)");   // the engine's own word: never the node's line
        g_rc_want = true;
        return why;
    }
    // no node, or one older than 3b.11: section 38's way, when this is the owner's only computer
    if (leave_has_computers()) return "node";
    if (!rc_write_files(hexs(rec))) return "write";
    return "now";
}

static bool rc_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J&, std::unique_lock<std::mutex>& g) {
    if (op != "id.recovery.stop") return false;
    auto none = [&](const char* why = "none") { J d = J::obj(); d.set("why", why); c->error(id, "not_available", "err.not_available", d); };
    if (!devs_paired() || !g_rc.known || g_rc.state != "waiting") { none(); return true; }
    Child* n = node_child();
    if (!n || n->st != CS::UP || !n->proc.running()) { none("node"); return true; }
    string got = pair_talk(g, "dir owner recno");
    if (got != "ok") {   // P142: the real node's refusals. `none waits`: it was applied or stopped a moment ago; `this computer was removed`; no answer
        const string why = rc_refusal(got);
        LOG.line("IDENTITY", "the node did not take the stop of the change of recovery words (" + why + ") (section 135)");
        g_rc_want = true;
        none(why == "removed" ? "removed" : why == "none" ? "none" : "node");
        return true;
    }
    LOG.line("IDENTITY", "the change of recovery words was stopped from this computer (section 135)");
    g_rc.state = "none"; g_rc.ownrec.clear();   // the node's own word follows (its event, and the look)
    rc_own_word();                              // 143.6: a look already on its way is not believed
    rc_notify();
    c->reply(id, J::obj());
    return true;
}
