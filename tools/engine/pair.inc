// ---- section 92 (round P83): adding a computer by its 9-digit code, the engine's half. The node runs CPace and the
// link pairing (link-pake-spec 12); the engine sends its control lines (12.2) and reads its `pake` events (12.3). All
// of it with g_mu held, but a line's talk to the node, which lets g_mu go while it waits (pair_talk).
// DP-I1: the code lives in g_pair.code (the home, while showing) and in new's and get's answers alone: never in a log,
// an event, a file or a report. DP-I2: the new device's name and system only in confirm's event and get.
struct Pairing {
    string side;                         // "home" or "new"; "" before the first pairing of this run
    string state = "idle";               // 92.4
    string why;                          // failed's
    string code;                         // the home's code while showing (DP-I1)
    string name, system;                 // the new device's, in confirm (DP-I2)
    string own_name, own_system;         // 95.2 (G1), the new side: this computer's own, as enter sent them
    string local;                        // NAME given to the node (92.3), never sent elsewhere
    double tries_left = -1;              // the home's, from the node's events
    bool dropped = false;                // the new device's: the home dropped its hellos ("the code may be wrong")
    double life_s = 300;                 // the code's life, the node's answer (300 when it gave none)
    uint64_t shown_at = 0, changed_at = 0;
    unsigned long node_pid = 0;          // the node that runs it: another one, or none, is node_gone (12.1 (e))
    bool asking = false;                 // a line on its way to the node
    bool want_status = false;            // confirm came: `pake status` asked for the name and system
    bool want_finish = false;            // 94.1: N's node said done; its history and its .owner read before the page hears it
    unsigned gen = 0;                    // which pairing of this run (pair_begin's count): a late answer meets only its own
    bool instead = false;                // 96 (P86): a home joining its owner's other computers
    string pend;                         // 96.3: the code, held only until the node without --owner-key is up (DP-I1)
    bool hist_none = false;              // 96.4: the node's `history none`
    bool want_moved = false;             // 96.3 step 5: joined; `done` once the move ends
    int moved = -1, kept = -1;           // done's `moved`, failed's `kept` (96.3)
};
static Pairing g_pair;
static unsigned g_pair_gens = 0;
static unsigned g_pair_finish_gen = 0;      // the pairing g_pair_finish was asked for
static std::future<string> g_pair_status;   // the confirm's `pake status`, asked on the supervisor's turn
static std::future<string> g_pair_finish;   // 94.1: N's `pake history` and `pake key`, asked on the supervisor's turn
static std::future<string> g_pair_enter;    // 96.3: a join instead's `pake enter`, once the node is up again
static unsigned g_pair_enter_gen = 0;

static bool pair_running() { return g_pair.asking || (g_pair.state != "idle" && g_pair.state != "done" && g_pair.state != "failed"); }
static bool pair_node_up() { Child* n = node_child(); return n && n->st == CS::UP && n->proc.running(); }

// a node's words for the log: any run of six or more digits masked (a code never reaches the log, DP-I1)
static string pair_masked(const string& s) {
    string o; size_t i = 0;
    while (i < s.size()) {
        size_t j = i;
        while (j < s.size() && s[j] >= '0' && s[j] <= '9') j++;
        if (j - i >= 6) { o += "[digits]"; i = j; }
        else if (j > i) { o += s.substr(i, j - i); i = j; }
        else o += s[i++];
    }
    return o.size() > 200 ? o.substr(0, 200) : o;
}
// 12.2's percent-encoded UTF-8 (every byte but the unreserved ones), and its reading back
static string pair_pct(const string& s) {
    static const char* H = "0123456789ABCDEF";
    string o;
    for (unsigned char ch : s) {
        if ((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '-' || ch == '.' || ch == '_' || ch == '~') o += (char)ch;
        else { o += '%'; o += H[ch >> 4]; o += H[ch & 15]; }
    }
    return o;
}
static string pair_unpct(const string& s) {
    auto v = [](char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; };
    string o;
    for (size_t i = 0; i < s.size(); i++) {
        if (s[i] == '%' && i + 2 < s.size() && v(s[i + 1]) >= 0 && v(s[i + 2]) >= 0) { o += (char)(v(s[i + 1]) * 16 + v(s[i + 2])); i += 2; }
        else o += s[i];
    }
    return dnos::name_fit(o, 64, "");   // what the owner is shown: no control byte, valid UTF-8, at most 64 bytes
}

// ---- section 149.6 (P147): two status lines of mt-node v9.8v and v9.8w, read by their fields' names; shown on no page.
// A whole number after ` KEY=` in a line of the node; -1: the line has no such field (an older node), or not digits
static long long node_line_num(const string& l, const char* key) {
    const string k = string(" ") + key + "=";
    size_t p = l.find(k);
    if (p == string::npos) return -1;
    p += k.size();
    long long v = 0; size_t n = 0;
    for (; p + n < l.size() && l[p + n] >= '0' && l[p + n] <= '9' && n < 18; n++) v = v * 10 + (l[p + n] - '0');
    if (n == 0 || (p + n < l.size() && l[p + n] != ' ' && l[p + n] != '\r' && l[p + n] != '\n')) return -1;
    return v;
}
// the PAKE line's again= (link-pake-spec 12.1 (b), round 965): the bursts begun after an address's first, in this run
static long long node_pake_again(const string& l) { return l.rfind("PAKE ", 0) == 0 ? node_line_num(l, "again") : -1; }
// the DIR line's suspends=, relay_dir= (round 965) and quiet= (round 969). NAMED: the engine asks no question that
// brings the DIR line, so this reader has no caller in a running program; the selftest checks it and nothing shows it
struct NodeDir { long long suspends = -1, relay_dir = -1, quiet = -1; };
static bool node_dir_read(const string& l, NodeDir& d) {
    d = NodeDir();
    if (l.rfind("DIR ", 0) != 0) return false;
    d.suspends = node_line_num(l, "suspends"); d.relay_dir = node_line_num(l, "relay_dir"); d.quiet = node_line_num(l, "quiet");
    if (d.quiet > 1) d.quiet = -1;
    return true;
}
static const char* node_lines_selftest_fail() {
    const string v = "PAKE side=home state=confirm why=- tries_left=3 wrong=0 dropped=0 runs=1 lan=on dht=on found=2 bad=0 tail=keys own=yes ostep=- o_out=0 o_in=0 o_bad=0 again=4";
    if (node_pake_again(v) != 4 || node_pake_again(v.substr(0, v.size() - 8)) != -1 || node_pake_again("PAKE side=none state=none again=x") != -1 || node_pake_again("DIR again=3") != -1
        || node_pake_again("PAKE side=home name=a%20again=7 system=b again=0") != 0) return "the PAKE line's again=";
    NodeDir d;
    if (!node_dir_read("DIR own=1 published=1 view=40 routes=3 relayed=0 wanted=0 hints=0 seq=9 clock_off=0 refused=0 reissued=2 suspends=1 relay_dir=12 quiet=1", d) || d.suspends != 1 || d.relay_dir != 12 || d.quiet != 1) return "the DIR line's three fields";
    if (!node_dir_read("DIR own=1 published=1 view=40 routes=3 relayed=0 wanted=0 hints=0 seq=9 clock_off=0 refused=0 reissued=2 suspends=0 relay_dir=0", d) || d.suspends != 0 || d.quiet != -1) return "a DIR line of v9.8v: no quiet=";
    if (!node_dir_read("DIR own=1 published=1 view=40 routes=3 relayed=0 wanted=0 hints=0 seq=9 clock_off=0 refused=0 reissued=2", d) || d.suspends != -1 || d.relay_dir != -1 || d.quiet != -1) return "an older DIR line";
    if (node_dir_read("PAKE suspends=1", d) || !node_dir_read("DIR quiet=7", d) || d.quiet != -1) return "another line, or a quiet of another value";
    return nullptr;
}

static J pair_obj(bool get) {   // 92.4; `get` adds the code and its time left (the home, showing) and is get's answer
    J o = J::obj();
    o.set("side", g_pair.side.empty() ? J() : J(g_pair.side));
    o.set("state", g_pair.state);
    if (g_pair.state == "failed") o.set("why", g_pair.why);
    if (g_pair.side == "home" && g_pair.state == "showing" && g_pair.tries_left >= 0) o.set("tries_left", g_pair.tries_left);
    if (g_pair.side == "new" && g_pair.state == "looking") o.set("dropped", g_pair.dropped);
    if (g_pair.side == "home" && g_pair.state == "confirm") { o.set("name", g_pair.name); o.set("system", g_pair.system); }
    if (get && g_pair.side == "new" && !g_pair.own_name.empty() && (g_pair.state == "looking" || g_pair.state == "found" || g_pair.state == "pairing" || g_pair.state == "done")) {
        o.set("name", g_pair.own_name); o.set("system", g_pair.own_system);   // 95.2: get's alone, never an event's
    }
    if (g_pair.instead && g_pair.state == "done" && g_pair.moved >= 0) o.set("moved", (double)g_pair.moved);   // 96.3
    if (g_pair.instead && g_pair.state == "failed" && g_pair.kept >= 0) o.set("kept", g_pair.kept == 1);
    if (get && g_pair.side == "home" && g_pair.state == "showing" && !g_pair.code.empty()) {
        double left = g_pair.life_s - (double)(mono_ms() - g_pair.shown_at) / 1000.0;
        o.set("code", g_pair.code); o.set("life_left_s", std::max(0.0, std::floor(left)));
    }
    return o;
}
static void pair_notify() {   // the `device.pair` event: to every sub of a new, enter or get on a client still here
    J d = pair_obj(false);
    std::vector<std::shared_ptr<Client>> cs = g_clients;
    for (auto& c : cs) {
        std::vector<double> subs;
        { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "pair") subs.push_back(s.first); }
        for (double s : subs) c->event(s, "device.pair", d);
    }
}
static void pair_wipe(string& s) { if (!s.empty()) dnos::wipe(&s[0], s.size()); s.clear(); }
static void pair_forget_code() { pair_wipe(g_pair.code); }
static void pair_set(const string& state, const string& why = "") {
    if (state == "failed" && g_pair.instead && leave_leaving()) g_pair.kept = leave_after_fail() ? 1 : 0;   // 96.3 steps 6, 7
    if (state == "failed" || state == "done") pair_wipe(g_pair.pend);
    bool same = state == g_pair.state && why == g_pair.why;
    g_pair.state = state; g_pair.why = why; g_pair.changed_at = mono_ms();
    if (state != "showing") pair_forget_code();   // DP-I1: forgotten at confirm and at the end
    if (state != "confirm") { g_pair.name.clear(); g_pair.system.clear(); }
    if (state == "done" || state == "failed") { g_pair.want_status = false; g_pair.want_finish = false; g_pair.want_moved = false; }
    if (!same) LOG.line("PAIR", g_pair.side + ": " + state + (why.empty() ? "" : " (" + why + ")"));
    pair_notify();
}

// one line to the node's control port, after `auth`; the answer's first line, "" when none. g_mu let go meanwhile.
static string pair_talk(std::unique_lock<std::mutex>& g, const string& line) {
    Child* n = node_child();
    if (!n) return "";
    string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
    g.unlock();
    string got; dnos::tcp_talk(host, port, "auth " + tok + "\n" + line + "\n", got, 2000);
    g.lock();
    size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e);
    return got;
}
static bool pair_draw_name(string& name) {   // 92.3: "own-" and 8 lowercase hexadecimal characters, each pairing its own
    unsigned char r[4];
    if (!random_bytes(r, sizeof r)) return false;
    name = "own-" + hex(r, sizeof r);
    return true;
}
static void pair_begin(const string& side, const string& local) {
    pair_forget_code();
    g_pair = Pairing();
    g_pair.side = side; g_pair.local = local; g_pair.asking = true; g_pair.gen = ++g_pair_gens;
    Child* n = node_child();
    g_pair.node_pid = n ? n->proc.pid() : 0;
    g_pair.changed_at = mono_ms();
}

// the node's `pake` event (12.3), from net_event; taken only while a pairing of that side runs
static void pair_event(const J& e) {
    string side = e.str("side"), st = e.str("state");
    if (!pair_running() || side != g_pair.side) { LOG.line("PAIR", "a pake event of no pairing of ours (" + side + " " + st + "); left"); return; }
    if (st == "showing" && side == "home") {
        g_pair.tries_left = e.num("tries_left", g_pair.tries_left);
        if (g_pair.state == "showing") { g_pair.changed_at = mono_ms(); pair_notify(); }
        else pair_set("showing");
    } else if (st == "looking" && side == "new") {
        g_pair.dropped = e.num("dropped", 0) > 0 || e.flag("dropped", false);
        if (g_pair.state == "looking") { g_pair.changed_at = mono_ms(); pair_notify(); }
        else pair_set("looking");
    } else if (st == "confirm" && side == "home") {
        pair_forget_code();   // DP-I1: the code is no longer needed once the new device is found
        g_pair.want_status = true; g_pair.changed_at = mono_ms();   // the page is told once the name and system are read
    } else if (st == "done" && side == "new") {   // 94.1 (DP-I9): the history key kept and the .owner checked first
        if (!g_pair.want_finish && g_pair.state != "done") { g_pair.want_finish = true; g_pair.changed_at = mono_ms(); }
    } else if (st == "found" || st == "pairing" || st == "done") {
        pair_set(st);
    } else if (st == "failed") {
        string why = e.str("why");
        pair_set("failed", why.empty() ? string("node") : why);
    } else LOG.line("PAIR", "a pake event of an unknown state (" + st + "); left");
}

static void pair_cancel_async() {   // `pake cancel`, not waited for
    Child* n = node_child();
    if (!n) return;
    string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
    std::thread([host, port, tok] { string x; dnos::tcp_talk(host, port, "auth " + tok + "\npake cancel\n", x, 2000); }).detach();
}
static bool pair_unhex(const string& s, std::vector<unsigned char>& out, size_t most) {   // lower-case hex, whole bytes
    out.clear();
    if (s.empty() || s.size() % 2 || s.size() / 2 > most) return false;
    out.resize(s.size() / 2);
    bool ok = mtid::unhex(s, out.data(), out.size());
    if (!ok) { dnos::wipe(out.data(), out.size()); out.clear(); }
    return ok;
}
// 94.1 on N, at its node's done: `pake history`'s and `pake key`'s answers (one exchange). The history key opened
// (94.2) and kept (94.3), the .owner checked (94.4); then done, else failed "history" or "owner file". Nothing of the
// answers is logged but what happened (DP-I11)
static void pair_finish(string& got) {
    string l1, l2;
    size_t a = got.find('\n');
    l1 = got.substr(0, a);
    if (a != string::npos) { size_t b = got.find('\n', a + 1); l2 = got.substr(a + 1, b == string::npos ? string::npos : b - a - 1); }
    while (!l1.empty() && l1.back() == '\r') l1.pop_back();
    while (!l2.empty() && l2.back() == '\r') l2.pop_back();
    string why;
    if (l1 == "history none") { LOG.line("PAIR", "new: no history key came with the pairing (its home has none to give)"); g_pair.hist_none = true; }
    else if (l1.rfind("history ", 0) == 0) {
        std::vector<unsigned char> blob, hl;
        unsigned char nsk[32], k[32];
        if (!pair_unhex(l1.substr(8), blob, 512) || l2.rfind("key ", 0) != 0 || !pair_unhex(l2.substr(4), hl, 32) || hl.size() != 32) {
            why = "history"; LOG.line("PAIR", "new: the node's history or key answer was of another form");
        } else if (!device_link_secret(nsk)) {
            why = "history"; LOG.line("PAIR", "new: this computer's device key could not be read to open the history key");
        } else {
            bool opened = histseal::open(k, blob.data(), blob.size(), nsk, hl.data());
            dnos::wipe(nsk, 32);
            if (!opened) { why = "history"; LOG.line("PAIR", "new: the history key did not open (section 94.2)"); }
            else {
                string w = hist_keep(k);
                if (w.empty()) LOG.line("PAIR", "new: the history key was kept, in the system's protected form");
                else { why = "history"; LOG.line("PAIR", "new: the history key was not kept: " + w); }
            }
            dnos::wipe(k, 32);
        }
        if (!blob.empty()) dnos::wipe(blob.data(), blob.size());
    } else {
        why = "history";
        LOG.line("PAIR", "new: the node's answer to pake history was " + (l1.empty() ? string("none") : "\"" + l1.substr(0, l1.find(' ')) + " ...\""));
    }
    pair_wipe(l1); pair_wipe(l2);
    if (why.empty()) { joined_refresh(); if (!g_joined) why = "owner file"; }
    if (why.empty() && g_pair.instead && leave_leaving()) {   // 96.3 step 5: done once the move of 96.4 ends (leave_look)
        leave_to_moving(g_pair.hist_none);
        g_pair.want_moved = true; g_pair.changed_at = mono_ms();
        return;
    }
    pair_set(why.empty() ? "done" : "failed", why);
    if (why.empty()) notify("first_run", first_obj());   // 94.4: joined, the first run's next step is measure
}

// each supervisor turn: confirm's status read; N's finish (94.1); the node gone (node_gone); the backstop (timeout, DP-I5)
static void pair_look() {
    if (g_pair_status.valid() && g_pair_status.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_pair_status.get();
        if (g_pair.want_status && g_pair.side == "home" && pair_running()) {
            g_pair.want_status = false;
            size_t a = got.find(" name="), b = got.find(" system=");
            if (got.rfind("PAKE", 0) == 0 && a != string::npos && b != string::npos && b > a) {
                string nm = pair_unpct(got.substr(a + 6, b - a - 6)), sy = pair_unpct(got.substr(b + 8, got.find(' ', b + 8) == string::npos ? string::npos : got.find(' ', b + 8) - b - 8));
                g_pair.name = nm.empty() ? "Computer" : nm; g_pair.system = sy;   // before the event: confirm's names it (DP-I2)
                { long long ag = node_pake_again(got); if (ag > 0) LOG.line("PAIR", "the node tried an address again " + std::to_string(ag) + " time(s) in this run before the two computers met (149.6)"); }   // a count, no address; shown on no page
                pair_set("confirm");
            } else {
                LOG.line("PAIR", "the node's status in confirm named no device (" + pair_masked(got.substr(0, 60)) + "); cancelled");
                Child* n = node_child();
                if (n) { string host = n->check_host, tok = n->ctl_token; int port = n->check_port; std::thread([host, port, tok] { string x; dnos::tcp_talk(host, port, "auth " + tok + "\npake cancel\n", x, 2000); }).detach(); }
                pair_set("failed", "node");
            }
        }
    }
    if (g_pair_finish.valid() && g_pair_finish.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_pair_finish.get();
        if (g_pair.want_finish && g_pair.side == "new" && pair_running() && g_pair_finish_gen == g_pair.gen) { g_pair.want_finish = false; pair_finish(got); }
        pair_wipe(got);
    }
    if (g_pair_enter.valid() && g_pair_enter.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_pair_enter.get();
        if (g_pair_enter_gen == g_pair.gen && g_pair.side == "new" && pair_running()) {
            if (got == "ok") { if (g_pair.state == "leaving") pair_set("looking"); }
            else {
                LOG.line("PAIR", "the node refused pake enter: " + (got.empty() ? string("no answer") : pair_masked(got)));
                pair_set("failed", "node");
            }
        }
        pair_wipe(got);
    }
    if (!pair_running() || g_pair.asking) return;
    if (g_pair.state == "leaving") {   // 96.3 step 4: the node again, without --owner-key; then the enter, once
        Child* n = node_child();
        if (!g_pair.pend.empty() && !g_pair_enter.valid() && n && n->st == CS::UP && n->proc.running()) {
            g_pair.node_pid = n->proc.pid();
            string line = "pake enter " + g_pair.pend + " " + pair_pct(g_pair.own_name) + " " + pair_pct(g_pair.own_system) + " " + g_pair.local + " own";
            pair_wipe(g_pair.pend);
            string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
            g_pair_enter_gen = g_pair.gen;
            g_pair_enter = std::async(std::launch::async, [host, port, tok, line]() mutable {
                string got; dnos::tcp_talk(host, port, "auth " + tok + "\n" + line + "\n", got, 2000);
                pair_wipe(line);
                size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e);
                return got;
            });
            pair_wipe(line);
        }
        if (mono_ms() - g_pair.changed_at > scaled(90)) {
            LOG.line("PAIR", "the node did not come up again without the owner key: the join is undone");
            if (g_pair_enter.valid()) pair_cancel_async();
            pair_set("failed", "node");
        }
        return;
    }
    if (g_pair.want_moved) return;   // joined: the move's, not the node's (96.4)
    if (g_pair.want_finish && !g_pair_finish.valid()) {
        Child* n = node_child();
        if (n) {
            string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
            g_pair_finish_gen = g_pair.gen;
            g_pair_finish = std::async(std::launch::async, [host, port, tok] {   // one command a connection (link-spec 11): two talks
                string got, key;
                dnos::tcp_talk(host, port, "auth " + tok + "\npake history\n", got, 2000);
                size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e);
                if (got.rfind("history ", 0) == 0 && got != "history none") {   // H's link key, for the seal's open (94.2)
                    dnos::tcp_talk(host, port, "auth " + tok + "\npake key\n", key, 2000);
                    e = key.find_first_of("\r\n"); if (e != string::npos) key.resize(e);
                    got += "\n" + key;
                    pair_wipe(key);
                }
                return got;
            });
        }
    }
    if (g_pair.want_status && !g_pair_status.valid()) {
        Child* n = node_child();
        if (n) {
            string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
            g_pair_status = std::async(std::launch::async, [host, port, tok] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\npake status\n", got, 2000); size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e); return got; });
        }
    }
    Child* n = node_child();
    if (!n || !n->proc.running() || n->proc.pid() != g_pair.node_pid) { pair_set("failed", "node_gone"); return; }
    if (mono_ms() - g_pair.changed_at > scaled(g_pair.life_s + 120)) {   // DP-I5: a node that hangs
        LOG.line("PAIR", "no word from the node for the code's life and 120 s: cancelled");
        string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
        std::thread([host, port, tok] { string x; dnos::tcp_talk(host, port, "auth " + tok + "\npake cancel\n", x, 2000); }).detach();
        pair_set("failed", "timeout");
    }
}

// the five ops (92.1); true when op was one of them (answered)
static bool pair_op(const std::shared_ptr<Client>& c, const J& id, const string& op, const J& a, std::unique_lock<std::mutex>& g) {
    if (op.rfind("device.pair.", 0) != 0) return false;
    auto refuse = [&](const char* code, const char* key, const char* why) { J d = J::obj(); if (why) d.set("why", why); c->error(id, code, key, d); };
    auto watch = [&] { std::lock_guard<std::mutex> cg(c->mu); c->subs[id.n] = "pair"; };
    if (op == "device.pair.get") { watch(); c->reply(id, pair_obj(true)); return true; }
    if (op == "device.pair.cancel") {
        if (g_pair.state == "leaving" && !g_pair.asking) {   // 96.3: before the node took the code, or while it answers
            if (g_pair_enter.valid()) pair_cancel_async();
            pair_set("failed", "cancelled");
            c->reply(id, J::obj());
            return true;
        }
        if (pair_running() && pair_node_up()) {
            string got = pair_talk(g, "pake cancel");
            if (got != "ok") LOG.line("PAIR", "the node's answer to pake cancel: " + (got.empty() ? string("none") : pair_masked(got)));
        }
        c->reply(id, J::obj());
        return true;
    }
    if (op == "device.pair.approve") {
        const J* y = a.get("yes");
        if (!y || !y->is_bool()) { refuse("bad_request", "err.bad_request", "yes"); return true; }
        if (g_pair.side != "home" || g_pair.state != "confirm" || g_pair.asking) { refuse("not_ready", "err.not_ready", "not_waiting"); return true; }
        if (!pair_node_up()) { refuse("not_ready", "err.f01", nullptr); return true; }
        g_pair.asking = true;
        if (y->b) {   // 94.1: N's link key, the history key sealed for it (94.2), given before the yes (DP-I7)
            auto give_up = [&](const string& said) {
                g_pair.asking = false;
                LOG.line("PAIR", "home: " + said + "; the pairing cancelled");
                pair_cancel_async();
                pair_set("failed", "node");
                refuse("not_available", "err.not_available", "node");
            };
            string kl = pair_talk(g, "pake key");
            std::vector<unsigned char> nl;
            bool kok = kl.rfind("key ", 0) == 0 && pair_unhex(kl.substr(4), nl, 32) && nl.size() == 32;
            if (g_pair.side != "home" || g_pair.state != "confirm") { g_pair.asking = false; refuse("not_ready", "err.not_ready", "not_waiting"); return true; }
            if (!kok) { give_up("the node gave no link key for the new computer (" + (kl.empty() ? string("no answer") : kl.substr(0, kl.find(' '))) + ")"); return true; }
            unsigned char hk[32];
            if (history_key(hk)) {
                unsigned char e[32], hsk[32], blob[histseal::BLOB];
                bool sok = random_bytes(e, 32) && device_link_secret(hsk) && histseal::seal(blob, e, hsk, nl.data(), hk);
                dnos::wipe(e, 32); dnos::wipe(hsk, 32); dnos::wipe(hk, 32);
                if (!sok) { dnos::wipe(blob, sizeof blob); give_up("the history key could not be sealed"); return true; }
                string line = "pake history " + hex(blob, sizeof blob);
                dnos::wipe(blob, sizeof blob);
                string hg = pair_talk(g, line);
                pair_wipe(line);
                if (g_pair.side != "home" || g_pair.state != "confirm") { g_pair.asking = false; refuse("not_ready", "err.not_ready", "not_waiting"); return true; }
                if (hg != "ok") { give_up("the node did not take the sealed history key (" + (hg.empty() ? string("no answer") : hg.substr(0, hg.find(' '))) + ")"); return true; }
                LOG.line("PAIR", "home: the history key given, sealed for the new computer (section 94.2)");
            } else LOG.line("PAIR", "home: no history key to give (this computer has none it can read)");
        }
        string got = pair_talk(g, string("pake approve ") + (y->b ? "yes" : "no"));
        g_pair.asking = false;
        if (got == "ok") { LOG.line("PAIR", string("home: the owner said ") + (y->b ? "yes" : "no")); c->reply(id, J::obj()); return true; }
        LOG.line("PAIR", "the node refused pake approve: " + (got.empty() ? string("no answer") : pair_masked(got)));
        if (got.find("not waiting") != string::npos) { refuse("not_ready", "err.not_ready", "not_waiting"); return true; }
        pair_set("failed", "node");
        refuse("not_available", "err.not_available", "node");
        return true;
    }
    bool home = op == "device.pair.new";
    if (!home && op != "device.pair.enter") { J d = J::obj(); d.set("op", op); c->error(id, "unknown_op", "err.unknown_op", d); return true; }
    string code;
    if (!home) {
        const J* cj = a.get("code");
        code = cj && cj->is_str() ? cj->s : "";
        bool nine = code.size() == 9;
        for (char ch : code) if (ch < '0' || ch > '9') nine = false;
        if (!nine) { pair_wipe(code); refuse("bad_request", "err.bad_request", "code"); return true; }
    }
    auto drop_code = [&] { pair_wipe(code); };
    bool instead = !home && a.flag("instead", false);   // section 96 (P86): a home joins its owner's other computers
    if (!pair_node_up()) { drop_code(); refuse("not_ready", "err.f01", nullptr); return true; }
    if (home && !owner_exists()) { refuse("not_available", "err.not_available", "not_home"); return true; }
    if (instead) {   // 96.1
        if (!owner_exists()) { drop_code(); refuse("not_available", "err.not_available", "not_home"); return true; }
        if (leave_pending()) { drop_code(); refuse("not_available", "err.not_available", "moving"); return true; }
        if (pair_running()) { drop_code(); refuse("busy", "err.busy", "pairing"); return true; }
        if (g_renew_held) { drop_code(); refuse("busy", "err.busy", "renewing"); return true; }
        if (ask_any_open()) { drop_code(); refuse("busy", "err.busy", "answering"); return true; }
        if (leave_has_computers()) { drop_code(); refuse("not_available", "err.not_available", "has_computers"); return true; }
    }
    if (!home && !instead && owner_exists()) { drop_code(); refuse("not_available", "err.not_available", "is_home"); return true; }
    if (pair_running()) { drop_code(); refuse("busy", "err.busy", "pairing"); return true; }
    string local;
    if (!pair_draw_name(local)) {
        drop_code();
        g_pair = Pairing(); g_pair.side = home ? "home" : "new";
        pair_set("failed", "no random source");
        refuse("not_available", "err.not_available", "no random source");
        return true;
    }
    pair_begin(home ? "home" : "new", local);
    watch();
    if (instead) {   // 96.3 step 4: the moves, the node again without --owner-key; the enter once it is up (pair_look)
        g_pair.own_name = dnos::name_fit(dnos::computer_name(), 64, "Computer"); g_pair.own_system = dnos::name_fit(dnos::system_name(), 32, "Computer");
        g_pair.instead = true; g_pair.pend = code; drop_code();
        string err = leave_begin();
        if (!err.empty()) {
            LOG.line("IDENTITY", "a file could not be set aside to join (" + err + "): nothing changed");
            pair_wipe(g_pair.pend);
            g_pair = Pairing(); pair_notify();
            refuse("internal", "err.settings_not_saved", nullptr);
            return true;
        }
        g_pair.asking = false;
        pair_set("leaving");
        J r = J::obj(); r.set("name", g_pair.own_name); r.set("system", g_pair.own_system);   // 95.2
        c->reply(id, r);
        return true;
    }
    string line;
    if (home) line = "pake show " + local + " own";   // 94.1: every pairing the program makes is an own pairing
    else {
        string dev = dnos::name_fit(dnos::computer_name(), 64, "Computer"), sys = dnos::name_fit(dnos::system_name(), 32, "Computer");
        line = "pake enter " + code + " " + pair_pct(dev) + " " + pair_pct(sys) + " " + local + " own";
        drop_code();
        g_pair.own_name = dev; g_pair.own_system = sys;
    }
    string got = pair_talk(g, line);
    pair_wipe(line);
    g_pair.asking = false;
    if (home) {
        unsigned long long life = 0; char digits[16] = {0};
        if (got.size() < 64 && sscanf(got.c_str(), "code %9[0-9] life %llu", digits, &life) == 2 && strlen(digits) == 9) {
            g_pair.code = digits; dnos::wipe(digits, sizeof digits);
            g_pair.life_s = life > 0 && life <= 86400 ? (double)life : 300.0;
            g_pair.shown_at = mono_ms();
            if (g_pair.state == "idle") pair_set("showing");   // the node's own showing event may have come first
            J r = J::obj(); r.set("code", g_pair.code); r.set("life_s", g_pair.life_s);
            c->reply(id, r);
            pair_wipe(got);
            return true;
        }
        dnos::wipe(digits, sizeof digits);
    } else if (got == "ok") {
        if (g_pair.state == "idle") pair_set("looking");
        J r = J::obj(); r.set("name", g_pair.own_name); r.set("system", g_pair.own_system);   // 95.2 (G1)
        c->reply(id, r);
        return true;
    }
    LOG.line("PAIR", string("the node refused pake ") + (home ? "show" : "enter") + ": " + (got.empty() ? string("no answer") : pair_masked(got)));
    if (got.rfind("err own needs", 0) == 0) {   // 94.1: its --owner-key (or --dir, --device-key) comes at its next start
        pair_wipe(got);
        g_pair = Pairing(); pair_notify();
        refuse("not_ready", "err.f01", "node");
        return true;
    }
    pair_wipe(got);
    pair_set("failed", "node");
    refuse("not_available", "err.not_available", "node");
    return true;
}
