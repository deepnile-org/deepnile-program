// ---- section 96 (round P86): "Join my other computers instead" (decision 267 (1)). A home made by mistake leaves its
// own identity and takes the code of its owner's other computers. Its owner key, the key's .ownrec, its own
// device.key.owner, its history key and the node's D/owner are moved into keys/left (a rename on one disk) before the
// pairing; a failure before a .owner checks puts every one back (IJ-I4); after the join the conversations are sealed
// again under the owner's key, one file at a time (96.4), and only then are the old keys wiped and erased (IJ-I3).
// keys/left/state says where it stands, so a start in the middle goes on or undoes it (96.5). Included after the
// projects (PJ_ID); every function is called with g_mu held.

struct Leave {
    string state;                      // "" none, "leaving" (the pairing runs), "moving" (joined, the files sealed again)
    string rec;                        // the home's recovery word, given back by a restore (96.2)
    std::vector<string> todo;          // the files still to move (96.4), read once a moving
    bool todo_read = false;
    int moved = 0;                     // files sealed again in this moving
    bool disk = false;                 // the last try stopped on a file not written (96.7)
    uint64_t retry_at = 0;             // then the next try, 60 s later (mono_ms)
    bool wait_said = false, owner_said = false;
};
static Leave g_leave;

static Path leave_dir() { return keyp(DN_T("left")); }
static Path leave_in(const dnos::Char* n) { return dnos::join(leave_dir(), n); }
static Path leave_downer() { return dnos::join(dnos::join(P.data, DN_T("D")), DN_T("owner")); }
// what moves, and where it goes (96.3 step 4), in this order; back in the reverse one
static const dnos::Char* LEAVE_KEYS[] = {DN_T("owner.key"), DN_T("owner.key.ownrec"), DN_T("device.key.owner"), DN_T("history.key")};

static bool leave_pending() { return !g_leave.state.empty(); }
static bool leave_leaving() { return g_leave.state == "leaving"; }

static bool leave_has_computers() {   // 96.1: the node's D/owner names a device key but this one's, or holds a REVOKE
    string mine;
    mtid::DevKey d;
    if (read_protected_key(keyp(DN_T("device.key")), d)) { mine = hex(d.pk, 32); dnos::wipe(d.sk, sizeof d.sk); }
    string raw;
    if (read_file(dnos::join(leave_downer(), DN_T("devices")), raw, 1 << 20)) {
        size_t i = 0;
        while (i < raw.size()) {
            size_t e = raw.find('\n', i);
            string l = raw.substr(i, e == string::npos ? string::npos : e - i);
            i = e == string::npos ? raw.size() : e + 1;
            while (!l.empty() && (l.back() == '\r' || l.back() == ' ' || l.back() == '\t')) l.pop_back();
            for (auto& ch : l) if (ch >= 'A' && ch <= 'F') ch = (char)(ch + 32);
            if (!l.empty() && l != mine) return true;   // an unreadable own key: every line is another's (not offered)
        }
    }
    raw.clear();
    if (read_file(dnos::join(leave_downer(), DN_T("revokes")), raw, 1 << 20) && raw.find_first_not_of(" \t\r\n") != string::npos) return true;
    return false;
}
static bool leave_offered() {   // 96.1, id.get's `instead`
    return owner_exists() && !leave_pending() && !pair_running() && !g_renew_held && !ask_any_open() && !leave_has_computers();
}
static int leave_count() {   // the files a move would seal again (id.get's `moving.left` before the move has read them)
    int n = 0;
    for (auto& e : dnos::list_dir(hist_dir())) { string m = U(e.name); if (!e.dir && ((m.size() == 36 && ends_with(m, ".dnh")) || m == "projects.dnh")) n++; }
    return n;
}
static J leave_moving_obj() {   // id.get's `moving` while keys/left exists (96.5)
    J m = J::obj();
    m.set("left", (double)(g_leave.state == "moving" && g_leave.todo_read ? (int)g_leave.todo.size() : leave_count()));
    if (g_leave.disk) m.set("disk", true);
    if (g_leave.state == "moving" && !dnos::exists(keyp(DN_T("history.key")))) m.set("needs_key", true);   // 96.4's last case
    return m;
}

static bool leave_write_state(const string& line) {
    dnos::make_dir(leave_dir());
    return write_atomic(leave_in(DN_T("state")), line + "\n");
}
static void leave_rm_tree(const Path& dir) {   // a folder of the node's (D/owner): its files and folders, then itself
    for (auto& e : dnos::list_dir(dir)) {
        Path p = dnos::join(dir, e.name);
        if (e.dir) leave_rm_tree(p); else dnos::remove(p);
    }
    dnos::remove_dir(dir);
}
static void leave_erase(const Path& p) {   // a key's file: its bytes overwritten, then erased (96.4)
    dnos::File f;
    if (f.open_existing(p)) {
        int64_t n = f.length();
        if (n > 0 && n < (1 << 20)) { string z((size_t)n, '\0'); f.seek(0); f.write(z.data(), z.size()); f.flush(); }
        f.close();
    }
    dnos::remove(p);
}

// 96.3 step 4: the moves, each after the last succeeded; "" when done, else what failed (and every move undone)
static string leave_begin() {
    if (!leave_write_state("leaving " + std::to_string((unsigned long long)time(nullptr)) + " " + g_rec_state)) return "the state file";
    std::vector<std::pair<Path, Path>> done;
    auto undo = [&] {
        for (size_t i = done.size(); i-- > 0;) dnos::rename_over(done[i].second, done[i].first);
        dnos::remove(leave_in(DN_T("state")));
        dnos::remove_dir(leave_dir());
    };
    for (auto* n : LEAVE_KEYS) {
        Path from = keyp(n), to = leave_in(n);
        if (!dnos::exists(from)) continue;
        if (!dnos::rename_over(from, to)) { undo(); return U(n); }
        done.push_back({from, to});
    }
    if (dnos::exists(leave_downer())) {
        Path to = leave_in(DN_T("D-owner"));
        if (!dnos::rename_over(leave_downer(), to)) { undo(); return "D/owner"; }
        done.push_back({leave_downer(), to});
    }
    g_leave = Leave();
    g_leave.state = "leaving"; g_leave.rec = g_rec_state;
    joined_refresh();
    LOG.line("IDENTITY", "this computer's own first identity set aside, to join its owner's computers (section 96)");
    if (Child* n = node_child()) if (n->proc.running() && n->st != CS::STOPPING) {   // without --owner-key at its next start
        LOG.line("IDENTITY", n->name + " started again, without the owner key (section 96.3)");
        ask_stop(*n, true);
    }
    return "";
}

// 96.5's restore: each moved file back where it was (only those not back yet); true when every one is back
static bool leave_restore(bool restart_node) {
    bool all = true;
    for (size_t i = sizeof LEAVE_KEYS / sizeof LEAVE_KEYS[0]; i-- > 0;) {
        Path from = keyp(LEAVE_KEYS[i]), to = leave_in(LEAVE_KEYS[i]);
        if (dnos::exists(to) && !dnos::rename_over(to, from)) { all = false; LOG.line("IDENTITY", "a file set aside to join could not be put back: " + U(LEAVE_KEYS[i])); }
    }
    Path dz = leave_in(DN_T("D-owner"));
    if (dnos::exists(dz)) {
        if (dnos::exists(leave_downer())) leave_rm_tree(leave_downer());   // the node's, made while it had no owner key
        if (!dnos::rename_over(dz, leave_downer())) { all = false; LOG.line("IDENTITY", "the node's D/owner could not be put back"); }
    }
    if (!all) return false;   // keys/left stays: the next start tries again (96.5)
    if (!g_leave.rec.empty()) g_rec_state = g_leave.rec;
    dnos::remove(leave_in(DN_T("state")));
    dnos::remove_dir(leave_dir());
    g_leave = Leave();
    joined_refresh();
    save_state(false);
    if (restart_node) if (Child* n = node_child()) if (n->proc.running() && n->st != CS::STOPPING) {
        LOG.line("IDENTITY", n->name + " started again, with the owner key (section 96.3)");
        ask_stop(*n, true);
    }
    return true;
}
// a joined computer: `moving` written, the recovery word `none` (96.3 step 5); `adopt`: no history key came (96.4)
static void leave_to_moving(bool adopt) {
    if (adopt && !dnos::exists(keyp(DN_T("history.key"))) && dnos::exists(leave_in(DN_T("history.key")))) {
        if (dnos::rename_over(leave_in(DN_T("history.key")), keyp(DN_T("history.key"))))
            LOG.line("HISTORY", "no history key came with the join: this computer's own stays its history key (section 96.4)");
    }
    leave_write_state("moving " + std::to_string((unsigned long long)time(nullptr)));
    g_leave.state = "moving"; g_leave.todo.clear(); g_leave.todo_read = false; g_leave.moved = 0;
    g_rec_state = "none";
    save_state(false);
    LOG.line("IDENTITY", "this computer joined its owner's computers; its conversations are sealed again under the owner's key (section 96.4)");
}
// pair_set's hook at a failure of a join instead: true when this computer is its own first again (`kept`)
static bool leave_after_fail() {
    joined_refresh();
    if (g_joined) { leave_to_moving(false); return false; }   // 96.3 step 7: the owner's now; it cannot go back
    bool back = leave_restore(true);
    LOG.line("IDENTITY", back ? "the join did not finish: this computer is its own first again (section 96.3)" : "the join did not finish, and not every file could be put back yet");
    return back;
}

// 96.5: at the engine's start, before the node starts
static void leave_startup() {
    if (!dnos::exists(leave_dir())) return;
    string raw, st, rec;
    if (read_file(leave_in(DN_T("state")), raw, 4096)) {
        char a[16] = {0}, r[32] = {0}; unsigned long long t = 0;
        int got = sscanf(raw.c_str(), "%15s %llu %31s", a, &t, r);
        if (got >= 2) { st = a; if (got >= 3) rec = r; }
    }
    g_leave = Leave(); g_leave.rec = rec;
    joined_refresh();
    if (st == "moving" || ((st == "leaving" || st.empty()) && g_joined) || (st.empty() && !dnos::exists(leave_in(DN_T("owner.key"))))) {
        if (st != "moving") leave_to_moving(false);
        else { g_leave.state = "moving"; g_rec_state = "none"; }
        LOG.line("IDENTITY", "a join's move goes on (section 96.5)");
        return;
    }
    g_leave.state = "leaving";
    if (leave_restore(false)) LOG.line("IDENTITY", "a join that did not finish was undone: this computer is its own first again (section 96.5)");
}

// 96.4: one file. 0 sealed again, 1 set aside (damaged under both keys), 2 not written, 3 gone, 4 the owner's already
static int leave_move_one(const string& name, const unsigned char nk[32], const unsigned char ok_[32]) {
    Path p = dnos::join(hist_dir(), dnos::from_utf8(name));
    unsigned char id[16];
    bool pj = name == "projects.dnh";
    if (pj) memcpy(id, PJ_ID, 16);
    else if (!dnh::unhex(name.substr(0, 32), id, 16)) return 3;
    std::vector<J> recs; uint64_t whole = 0;
    dnh::Open o = dnh::read_conv(p, nk, id, recs, whole);
    if (o == dnh::Open::MISSING) return 3;
    if (o == dnh::Open::OK) return 4;
    recs.clear(); whole = 0;
    if (dnh::read_conv(p, ok_, id, recs, whole) != dnh::Open::OK) {
        if (pj) { Path bad = dnos::join(hist_dir(), DN_T("projects.dnh.bad")); if (!dnos::exists(bad)) dnos::rename_over(p, bad); LOG.line("HISTORY", "the projects' file opened under neither key: set aside"); }
        else set_aside_file(name.substr(0, 32));
        return 1;
    }
    unsigned char head[20]; dnh::head_of(id, head);
    string all((const char*)head, 20);
    for (auto& r : recs) {
        string plain = dn::dump(r);
        if (plain.size() > dnh::REC_MAX) { dnos::wipe(&plain[0], plain.size()); return 2; }
        all += dnh::seal(nk, id, plain);
        dnos::wipe(&plain[0], plain.size());
    }
    Path tmp = p + DN_T(".new");
    dnos::remove(tmp);
    bool w;
    { dnos::File h; w = h.open_new(tmp) && h.write(all.data(), all.size()) && h.flush(); h.close(); }
    std::vector<J> back; whole = 0;
    if (w) w = dnh::read_conv(tmp, nk, id, back, whole) == dnh::Open::OK && back.size() == recs.size();   // IJ-I2: read back whole
    if (w) w = dnos::rename_over(tmp, p);
    if (!w) { dnos::remove(tmp); return 2; }
    return 0;
}
static void leave_finish() {   // IJ-I3: every file moved or set aside, the .owner checked: the old keys go
    for (auto* n : LEAVE_KEYS) if (dnos::exists(leave_in(n))) leave_erase(leave_in(n));
    if (dnos::exists(leave_in(DN_T("D-owner")))) leave_rm_tree(leave_in(DN_T("D-owner")));
    dnos::remove(leave_in(DN_T("state")));
    dnos::remove_dir(leave_dir());
    int n = g_leave.moved;
    g_leave = Leave();
    LOG.line("IDENTITY", "this computer's own first identity ended; it is one of its owner's computers, " + std::to_string(n) + " conversation file(s) moved (section 96.4)");
    if (g_pair.instead && g_pair.want_moved) {
        g_pair.want_moved = false; g_pair.moved = n;
        pair_set("done");
        notify("first_run", first_obj());
    }
}
// each supervisor turn: the move, at most 150 ms of it
static void leave_look() {
    if (g_leave.state != "moving") return;
    if (g_leave.disk && mono_ms() < g_leave.retry_at) return;
    unsigned char nk[32], ok_[32];
    if (!history_key(nk)) {
        if (!g_leave.wait_said) { LOG.line("HISTORY", "the move waits for the owner's history key (section 96.4): a new code from the computer that approves gives it"); g_leave.wait_said = true; }
        return;
    }
    bool have_old = false;
    { string raw; if (read_file(leave_in(DN_T("history.key")), raw, 1 << 14)) { have_old = mtid::seed_from_bytes(raw, ok_, "key").empty(); if (!raw.empty()) dnos::wipe(&raw[0], raw.size()); } }
    if (!have_old) memcpy(ok_, nk, 32);   // nothing to open under another key: each file is the owner's already or set aside
    if (!g_leave.todo_read) {
        g_leave.todo.clear();
        for (auto& e : dnos::list_dir(hist_dir())) { string m = U(e.name); if (!e.dir && ((m.size() == 36 && ends_with(m, ".dnh")) || m == "projects.dnh")) g_leave.todo.push_back(m); }
        std::sort(g_leave.todo.begin(), g_leave.todo.end());
        g_leave.todo_read = true;
    }
    uint64_t t0 = mono_ms();
    g_leave.disk = false;
    while (!g_leave.todo.empty() && mono_ms() - t0 < 150) {
        int r = leave_move_one(g_leave.todo.back(), nk, ok_);
        if (r == 2) {
            g_leave.disk = true; g_leave.retry_at = mono_ms() + 60000;
            LOG.line("HISTORY", "a conversation's file could not be sealed again (the disk?): the move tries again in 60 s (section 96.7)");
            break;
        }
        if (r == 0) g_leave.moved++;
        g_leave.todo.pop_back();
    }
    dnos::wipe(nk, 32); dnos::wipe(ok_, 32);
    if (!g_leave.todo.empty() || g_leave.disk) return;
    joined_refresh();
    if (!g_joined) {   // IJ-I3: never erased while the .owner does not check
        if (!g_leave.owner_said) { LOG.line("IDENTITY", "the move is done, but this computer's .owner does not check: the old keys are kept"); g_leave.owner_said = true; }
        return;
    }
    leave_finish();
}
