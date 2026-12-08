// New recovery words with other computers, and the two days without the current ones (docs/program-spec.md 135, round
// P137; the network's directory-spec 3b.11: RECNEW, RECNO, `dir owner recnew|recno|recstat`, the `recnew` event).
// Included by dn_engine.cpp after friends.inc; every function is called with g_mu held. No word, seed, key or
// signature of this file is logged or written to the state (RW-I2): the kept OWNREC is public bytes.

struct RcState { bool known = false; string state = "none"; double left = 0; bool mine = false; uint64_t read_at = 0; string ownrec; };
static RcState g_rc;
static bool g_rc_want = false, g_rc_bad_said = false, g_rc_write_said = false;
static uint64_t g_rc_pid = 0, g_rc_next = 0;
static std::future<string> g_rc_ask;
static string g_rc_kept;                       // the home's new OWNREC while the node holds its change (hex; state.json's `recnew`)
static unsigned char g_renew_old[32];          // the old recovery seed, from the typed words, until the check or a cancel (RW-I3)
static bool g_renew_old_held = false, g_renew_lost = false;
static void renew_old_wipe() { dnos::wipe(g_renew_old, sizeof g_renew_old); g_renew_old_held = false; g_renew_lost = false; }
static void rc_wanted() { g_rc_want = true; }
static const string& rc_kept() { return g_rc_kept; }
static void rc_keep(const string& hex) { g_rc_kept = hex; }
static void rc_hold_old(const unsigned char seed[32]) { memcpy(g_renew_old, seed, 32); g_renew_old_held = true; }

static J rc_change() {
    if (!g_rc.known || g_rc.state != "waiting") return J();
    J o = J::obj();
    double left = g_rc.left - (double)(mono_ms() - g_rc.read_at) / 1000.0;
    o.set("state", "waiting"); o.set("left_s", left > 0 ? std::floor(left) : 0.0); o.set("mine", g_rc.mine);
    return o;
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

// the node's answer to `dir owner recstat` (3b.11): `REC state=none` | `REC state=waiting left=N mine=0|1 hash=...`,
// then `OWNREC <282 hex>`, then `ok`. false: another form (an older node's `bad:`, a cut answer)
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
        if (rc_take(got)) {
            rc_settle();
            if (!known || was != g_rc.state || mine != g_rc.mine || g_rc.state == "waiting") rc_notify();
        } else if (!g_rc_bad_said) {
            g_rc_bad_said = true;
            LOG.line("IDENTITY", string("the node's answer to dir owner recstat was of another form (") + (got.empty() ? "no answer" : got.rfind("bad", 0) == 0 ? "bad: an older node" : "cut") + "); no change of words is shown (section 135)");
        }
    }
    bool live = (g_rc.known && g_rc.state == "waiting") || !g_rc_kept.empty();
    if (!g_rc_ask.valid() && (g_rc_want || (live && now >= g_rc_next))) {
        g_rc_want = false; g_rc_next = now + scaled(60);
        string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
        g_rc_ask = std::async(std::launch::async, [host, port, tok] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\ndir owner recstat\n", got, 2000); return got; });
    }
}

// id.recovery.check's yes (135.1): the new OWNREC given to the node. "now": written; "later": the node waits; else why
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
    Child* n = node_child();
    bool up = n && n->st == CS::UP && n->proc.running();
    string got = up ? pair_talk(g, line) : "";
    if (sig != "-") dnos::wipe(&sig[0], sig.size());
    dnos::wipe(&line[0], line.size());
    if (got == "ok applied") {
        if (!rc_write_files(hexs(rec))) return "write";
        g_rc_want = true;
        return "now";
    }
    if (got.rfind("ok waiting ", 0) == 0) {
        left_s = atof(got.c_str() + 11);
        g_rc_kept = hexs(rec); g_rc_want = true; save_state(false);
        return "later";
    }
    if (got.rfind("err", 0) == 0) return "refused";
    // no node, or one older than 3b.11: section 38's way, when this is the owner's only computer
    if (leave_has_computers()) return "node";
    if (!rc_write_files(hexs(rec))) return "write";
    return "now";
}

static bool rc_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J&, std::unique_lock<std::mutex>& g) {
    if (op != "id.recovery.stop") return false;
    auto none = [&]() { J d = J::obj(); d.set("why", "none"); c->error(id, "not_available", "err.not_available", d); };
    if (!devs_paired() || !g_rc.known || g_rc.state != "waiting") { none(); return true; }
    Child* n = node_child();
    if (!n || n->st != CS::UP || !n->proc.running()) { none(); return true; }
    string got = pair_talk(g, "dir owner recno");
    if (got != "ok") { none(); return true; }
    LOG.line("IDENTITY", "the change of recovery words was stopped from this computer (section 135)");
    g_rc.state = "none"; g_rc.ownrec.clear();   // the node's own word follows (its event, and the look)
    g_rc_want = true;
    rc_notify();
    c->reply(id, J::obj());
    return true;
}
