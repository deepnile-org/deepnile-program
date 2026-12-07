// Signed updates in the engine (docs/program-spec.md 42; round P21: the check, the store, the states and the ops; P22
// adds the apply and the rollback). The client is tuf.h, the same code tufclient.exe runs in test_update.py.
// Included by dn_engine.cpp after reports.inc (it uses rep_release, read_file, write_atomic, LOG, g_first, scaled).
#include "tuf.h"
#include "tufhttp.h"
static void models_from_release(tuf::Client& c);   // models.inc (section 46): the catalogue from this refresh

// 42.1: the mirrors are fixed in the build; a test may name its own on this computer's loopback only (PR-I8's rule)
static std::vector<string> g_up_mirrors = {"https://deepnile.net/updates/", "https://deepnile.com/updates/"};
static Path g_up_root_file;              // a test's first trust (--update-root); a real build reads the shipped root.json (98.5: up_shipped_dir)
static size_t g_up_first = 0;            // 42.1's rule 2 (P34): the mirror that answered last, asked first next time (memory only)
static bool g_up_require_log = true;     // 4d: a real build refuses a release with no public log; --update-no-log, tests only
// locks: g_up_mu (one check at a time; g_up below), then g_mu only briefly to notify; a thread holding g_mu never takes
// g_up_mu (the ops let g_mu go first). The update thread reads the owner's choice and the first run's end from two flags,
// never from g_settings or g_first, which g_mu guards.
static std::mutex g_up_mu;
static std::condition_variable g_up_cv;
static std::atomic<bool> g_up_kick{false}, g_up_ask{false}, g_up_first_done{false};
static std::atomic<bool> g_sys_kick{false};   // 99.6 (syspkg.inc): the program folder's state changed; the frame is told
// syspkg.inc (section 99, P99): a system install's own rules, read here
static bool sys_install();
static bool sys_form(string& dir, string& ext);
static void sys_up_fields(J& r);
static void sys_halted_seen(bool h);
static J g_up = J::obj();                // the state file's content (42.4)
static bool g_up_fail_selftest = false;  // --update-fail-selftest, tests only (42.4b)
static int selftest();                   // dn_engine.cpp's, the one --selftest runs

static Path up_dir() { return dnos::join(P.data, DN_T("updates")); }
static Path up_meta() { return dnos::join(up_dir(), DN_T("metadata")); }
static Path up_store() { return dnos::join(up_dir(), DN_T("store")); }
static Path exe_dir() { return dnos::parent(dnos::self_path()); }   // os.h (51, step 5)
// 98.5: the shipped metadata's folder: beside the engine on Windows and Linux, a Mac bundle's Contents/Resources (74)
static Path up_shipped_dir() { return dnos::release_files(exe_dir()); }
static string up_mode() { return g_up_ask ? "ask" : "auto"; }
// with g_mu held (or before the threads): the flags from the settings and the first run
static void up_sync() { const J* s = g_settings.get("prefs"); g_up_ask = s && s->str("updates", "auto") == "ask"; g_up_first_done = g_first.flag("done"); }
static void up_save() { write_atomic(dnos::join(up_dir(), DN_T("state.json")), dn::dump(g_up) + "\n"); }
static void up_load() {
    string t; J s;
    if (read_file(dnos::join(up_dir(), DN_T("state.json")), t) && dn::parse(t, s) && s.is_obj()) g_up = s;
    if (!g_up.get("state")) g_up.set("state", "CURRENT");
}
static bool up_waiting();                // below: worked out from the mode each time (UT-I9)
// the object update.get answers and the state watch carries (42.5)
static J up_obj() {
    J r = J::obj();
    r.set("state", g_up.str("state", "CURRENT"));
    r.set("current", rep_release());
    const J* a = g_up.get("available");
    r.set("available", a && a->is_obj() ? *a : J());
    const J* c = g_up.get("checked");
    r.set("checked", c && c->is_str() ? *c : J());
    const J* w = g_up.get("why");
    r.set("why", w && w->is_str() ? *w : J());
    r.set("mode", up_mode());
    r.set("waiting", up_waiting());
    r.set("to", g_up.str("to", ""));                         // 42.4c: the version being installed or tried
    r.set("rolled_back_from", g_up.str("rolled_back_from", ""));
    sys_up_fields(r);                                          // 99.6: by, folder, folder_to, halted
    return r;
}
// UT-I9: waiting for the owner is worked out each time from the mode now, never stored: an update staged under "auto"
// and the switch then turned off waits for a yes like any other (UP20 found the stored flag kept it from taking one)
static bool up_waiting() {
    const J* av = g_up.get("available");
    return g_up.str("state", "") == "STAGED" && up_mode() == "ask" && av && av->is_obj() && g_up.str("yes", "") != av->str("version");
}
static void up_changed() { up_save(); J o = up_obj(); std::lock_guard<std::mutex> g(g_mu); notify("update", o); }
static void up_set(const char* state, const char* why) {
    g_up.set("state", state);
    if (why) g_up.set("why", why); else g_up.set("why", J());
}
static bool up_mirrors_ok() { return !g_up_mirrors.empty(); }

// 97.2 (P89): the first trust. With no root.json in the metadata folder, the four files the release ships beside the
// engine (a test's --update-root for the root alone, as before) are copied into it, as root.json was (42.1); the root
// last, so that a copy cut short is made again whole at the next start. False when there is no root to trust.
static bool up_first_trust() {
    dnos::make_dir(up_dir()); dnos::make_dir(up_meta());
    if (dnos::exists(dnos::join(up_meta(), DN_T("root.json")))) return true;
    string r;
    Path src = g_up_root_file.empty() ? dnos::join(up_shipped_dir(), DN_T("root.json")) : g_up_root_file;
    if (!read_file(src, r, 1 << 19)) return false;
    static const struct { const char* name; size_t cap; } SHIPPED[] = {{"timestamp.json", 16384}, {"snapshot.json", 2000000}, {"targets.json", 5000000}};   // the client's limits
    for (auto& s : SHIPPED) { string b; if (read_file(dnos::join(up_shipped_dir(), W(s.name)), b, s.cap)) write_atomic(dnos::join(up_meta(), W(s.name)), b); }
    return write_atomic(dnos::join(up_meta(), DN_T("root.json")), r);
}
// 97.2 and IC-I7, at the start only: kept metadata whose targets name no `bin` target of this release (an install of a
// newer release over kept data) takes the shipped targets.json when it names some and verifies against the kept root;
// targets that name this release are never replaced
static bool ck_names_release(const tuf::Meta& tg);   // check.inc
static void up_shipped_targets() {
    string root_raw, ship_raw, kept_raw; tuf::Meta root, kept, ship; tuf::Err e;
    if (!read_file(dnos::join(up_shipped_dir(), DN_T("targets.json")), ship_raw, 5000000)) return;
    if (!read_file(dnos::join(up_meta(), DN_T("root.json")), root_raw, 1 << 19) || !tuf::load(root_raw, "root", root, e) || !tuf::root_shape(root, e)) return;
    bool kept_names = read_file(dnos::join(up_meta(), DN_T("targets.json")), kept_raw, 5000000) && tuf::load(kept_raw, "targets", kept, e) &&
                      tuf::signed_by(*root.sg, "targets", kept, e, "the trusted root") && ck_names_release(kept);
    if (kept_names || ship_raw == kept_raw) return;
    tuf::Err e2;
    if (!tuf::load(ship_raw, "targets", ship, e2) || !tuf::signed_by(*root.sg, "targets", ship, e2, "the trusted root") || !ck_names_release(ship)) return;
    if (write_atomic(dnos::join(up_meta(), DN_T("targets.json")), ship_raw)) LOG.line("UPDATE", "the shipped targets.json taken: the kept one names no file of release " + rep_release());
}
static void check_after_refresh(tuf::Client& c);   // check.inc (97.3.6): the check again after a refresh that brought newer targets

// one check: refresh, the log, then the newest program release for this computer (42.2, 42.3); g_up_mu held
static void up_check_locked() {
    dnos::make_dir(up_dir()); dnos::make_dir(up_meta()); dnos::make_dir(up_store());
    g_up.set("checked", iso_now());
    // the first trust: the root beside the engine (a test's file instead), copied once into the metadata folder, with
    // the release's shipped metadata (97.2: up_first_trust, done at the start too)
    if (!up_first_trust()) {
        up_set("OFF", "no_root"); LOG.line("UPDATE", "no trusted root: updates are off in this build"); up_changed(); return;
    }
    if (!up_mirrors_ok()) { up_set("OFF", "no_root"); up_changed(); return; }
    tuf::Client c;
    for (auto& m : g_up_mirrors) { c.mirrors.push_back(m + "metadata/"); c.target_bases.push_back(m + "targets/"); }
    c.now = (int64_t)time(nullptr);
    c.first = g_up_first;
    c.fetch = [](const string& url, size_t max, string& body) { return tufhttp::get(url, max, body); };
    c.store = [](const string& n, const string& b) { return write_atomic(dnos::join(up_meta(), W(n)), b); };
    c.read = [](const string& n, string& b) { return read_file(dnos::join(up_meta(), W(n)), b, 8u << 20); };
    c.drop = [](const string& n) { dnos::remove(dnos::join(up_meta(), W(n))); };
    tuf::Err e;
    string heard; read_file(dnos::join(up_meta(), DN_T("heads-heard.txt")), heard, 1 << 16);
    bool ok = c.refresh(e) && c.log_check(g_up_require_log, heard, e);
    g_up_first = c.first;    // kept for the next refresh, whatever this one's end (it is only which one answered)
    for (auto& l : c.log) LOG.line("UPDATE", l);
    if (!ok) {
        LOG.line("UPDATE", "refused (" + e.why + "): " + e.msg);
        g_up.set("why", e.why);      // the state stays as it was: a staged release is not dropped for a failed check
        up_changed(); return;
    }
    check_after_refresh(c);   // 97.2, 97.3.6: a check that waits for targets, or failed, runs again on newer ones
    {   // 3d: the targets keys of the current root, for the members' minimum-version statements; 98.5 (MB-I4): in the data
        // folder on every system, never beside the program (the profile names it to mt-block and mt-node, 98.6)
        string keys; const tuf::V* ks = c.root.sg->get("keys"); const tuf::V* rl = c.root.sg->get("roles");
        if (ks && rl && rl->get("targets") && rl->get("targets")->get("keyids"))
            for (auto& k : rl->get("targets")->get("keyids")->a) if (const tuf::V* key = ks->get(k.s)) if (const tuf::V* kv = key->get("keyval")) if (const tuf::V* pb = kv->get("public")) keys += pb->s + "\n";
        if (!keys.empty() && !write_atomic(dnos::join(up_dir(), DN_T("release-keys.txt")), keys)) LOG.line("UPDATE", "release-keys.txt could not be written in the updates folder");
    }
    models_from_release(c);   // 46: every model-manifest target, verified by this same client (MD-I1)
    // the newest release of the program for this system, this computer's cohort inside its stage, not halted, newer
    std::set<string> halted = tuf::halted(c.root);
    string installed = rep_release(), best, best_ver; double u = 0; const tuf::V* best_info = nullptr;
    sys_halted_seen(halted.count(installed) > 0);   // 99.6: a system install has no N-1; its children wait instead
    mtid::DevKey dev;
    if (read_protected_key(keyp(DN_T("device.key")), dev)) { u = tuf::cohort(string((const char*)dev.pk, 32)); dnos::wipe(dev.sk, sizeof dev.sk); }
    string waiting_why, rdir, rext;
    bool has_form = sys_form(rdir, rext);   // os.h's release_form (51, step 5b: "windows/" and ".msi" here, 42.1); 99.6: a package's own
    if (!has_form) LOG.line("UPDATE", "no program release is made for this system yet");
    for (auto& kv : c.tg.sg->get("targets")->o) {
        const string& path = kv.first;
        if (!has_form || path.compare(0, rdir.size(), rdir) != 0 || path.size() < rdir.size() + rext.size() || path.compare(path.size() - rext.size(), rext.size(), rext) != 0) continue;
        const tuf::V* cu = kv.second.get("custom");
        auto cs = [&](const char* k, const char* d) -> string { const tuf::V* x = cu ? cu->get(k) : nullptr; return x && x->is(tuf::V::STR) ? x->s : d; };
        if (cs("kind", "") != "program") continue;
        string ver = cs("version", "");
        if (!rep_version_ok(ver)) continue;
        if (halted.count(ver)) { LOG.line("UPDATE", "HALTED " + ver); continue; }
        if (ver == g_up.str("rolled_back_from", "")) { LOG.line("UPDATE", "NOT AGAIN " + ver + ": this computer took it back"); continue; }   // 42.4b: no loop
        if (!(tuf::vkey(installed) < tuf::vkey(ver))) continue;   // UT-I2: never the installed one or an older one
        if (u >= atof(cs("stage", "1.0").c_str())) { waiting_why = "wait_cohort"; LOG.line("UPDATE", "WAIT " + ver + ": this computer's cohort is outside stage " + cs("stage", "1.0")); continue; }
        if (best.empty() || tuf::vkey(best_ver) < tuf::vkey(ver)) { best = path; best_ver = ver; best_info = &kv.second; }
    }
    if (best.empty() || !best_info) {   // both set together; the second said for g++, which sees none set where no release form is
        string was = g_up.str("state", "CURRENT");   // P33: ROLLED_BACK stays until a newer release is staged (42.4b)
        if (was != "STAGED" && was != "ROLLED_BACK") { up_set("CURRENT", waiting_why.empty() ? nullptr : waiting_why.c_str()); g_up.set("available", J()); }
        LOG.line("UPDATE", "no newer release for this computer");
        up_changed(); return;
    }
    const J* av = g_up.get("available");
    if (sys_install()) {   // 99.6 (SY-I5): said, never fetched; the state stays CURRENT and the system's updates bring it
        bool known = av && av->is_obj() && av->str("version") == best_ver;
        J a = J::obj(); a.set("version", best_ver); a.set("path", best);
        const tuf::V* cu = best_info->get("custom"); const tuf::V* st = cu ? cu->get("stage") : nullptr;
        a.set("stage", st && st->is(tuf::V::STR) ? st->s : string("1.0"));
        g_up.set("available", a); up_set("CURRENT", nullptr);
        if (!known) LOG.line("UPDATE", "OUT " + best_ver + ": the system's updates bring it (99.6)");
        up_changed(); return;
    }
    if (g_up.str("state", "") == "STAGED" && av && av->str("version") == best_ver) { g_up.set("why", J()); up_changed(); return; }   // already here
    string bytes;
    if (!c.download(best, bytes, e)) { LOG.line("UPDATE", "refused (" + e.why + "): " + e.msg); g_up.set("why", e.why); up_changed(); return; }
    string sha = tuf::hex(tuf::sha256(bytes));
    Path file = dnos::join(up_store(), W(sha + rext));
    if (!write_atomic(file, bytes)) { LOG.line("UPDATE", "the release could not be stored (the disk)"); g_up.set("why", "hash"); up_changed(); return; }
    J a = J::obj(); a.set("version", best_ver); a.set("path", best); a.set("sha256", sha);
    const tuf::V* cu = best_info->get("custom"); const tuf::V* st = cu ? cu->get("stage") : nullptr;
    a.set("stage", st && st->is(tuf::V::STR) ? st->s : string("1.0"));
    g_up.set("available", a); g_up.set("msi", U(file));
    up_set("STAGED", nullptr);
    g_up.set("yes", J());
    LOG.line("UPDATE", "STAGED " + best_ver + " (" + sha.substr(0, 12) + "): " + (up_mode() == "ask" ? "waiting for the owner's yes" : "to be applied at a calm moment"));
    up_changed();
}
// ---- 42.4b: the apply, the trial, the rollback
static double up_now() { return unix_now(); }
static double up_s(double seconds) { return seconds * g_scale; }   // the test's time scale, for times kept across starts
static J up_installed() { string t; J j; if (read_file(dnos::join(up_dir(), DN_T("installed.json")), t) && dn::parse(t, j) && j.is_obj()) return j; return J::obj(); }
// the plan for the frame's update runner (update.apply); g_up_mu held. Empty with why when there is none.
static J up_apply(string& why) {
    if (sys_install()) { why = "system"; return J(); }   // 99.6 (SY-I5): the system's package manager is its one updater
    string st = g_up.str("state", "CURRENT");
    J plan = J::obj();
    if (st == "ROLLING_BACK") {
        string prev = g_up.str("prev_msi", "");
        if (prev.empty() || !dnos::exists(W(prev))) { why = "no_previous"; return J(); }
        card_keep_for_rollback();   // 97.5b R2: the card's set waits in the data folder, which the removal keeps
        plan.set("msi", prev); plan.set("to", g_up.str("from", "")); plan.set("from", rep_release()); plan.set("rollback", true);
        LOG.line("UPDATE", "the rollback to " + g_up.str("from", "") + " handed to the frame");
        return plan;
    }
    const J* av = g_up.get("available");
    if (st != "STAGED" || !av || !av->is_obj()) { why = "nothing_staged"; return J(); }
    string to = av->str("version");
    if (up_waiting()) { why = "waiting"; return J(); }   // UT-I9: with "ask" nothing is installed without the owner's yes
    if (g_up.num("apply_after", 0) > up_now()) { why = "apply_after"; return J(); }
    J inst = up_installed();
    g_up.set("state", "APPLYING"); g_up.set("from", rep_release()); g_up.set("to", to);
    g_up.set("prev_msi", inst.str("msi", "")); g_up.set("why", J());
    up_save();                                    // saved before the answer: a power cut finds APPLYING (42.6)
    plan.set("msi", g_up.str("msi", "")); plan.set("to", to); plan.set("from", rep_release()); plan.set("rollback", false);
    LOG.line("UPDATE", "APPLYING " + rep_release() + " -> " + to + ": handed to the frame's runner");
    return plan;
}
static void up_rollback(const char* why) {      // g_up_mu held
    g_up.set("state", "ROLLING_BACK"); g_up.set("why", why);
    LOG.line("UPDATE", string("ROLLING_BACK to ") + g_up.str("from", "") + " (" + why + ")");
}
// at the engine's start, before the threads: the state read first (42.4b)
static void up_start(bool unclean) {
    std::lock_guard<std::mutex> g(g_up_mu);
    string st = g_up.str("state", "CURRENT"), cur = rep_release();
    if (sys_install()) {   // 99.6: a data folder a per-user install left (STAGED, TRYING...) holds nothing to apply here
        if (st != "CURRENT") {
            LOG.line("UPDATE", "state " + st + " left by a per-user install: CURRENT in a system install (99.6)");
            g_up.set("state", "CURRENT"); g_up.set("available", J()); g_up.set("why", J()); g_up.set("to", ""); g_up.set("yes", J());
        }
        up_save(); return;
    }
    if (st == "APPLYING") {
        if (cur == g_up.str("to", "")) {
            g_up.set("state", "TRYING"); g_up.set("tried_at", up_now()); g_up.set("crashes", J::arr());
            bool ok = !g_up_fail_selftest && selftest() == 0 && dncrypto::selftest();
            LOG.line("UPDATE", "TRYING " + cur + ": its selftest " + (ok ? "passed" : "failed"));
            if (!ok) up_rollback("selftest");
        } else {
            g_up.set("state", "STAGED"); g_up.set("why", "apply_failed"); g_up.set("apply_after", up_now() + up_s(86400));
            LOG.line("UPDATE", "the update to " + g_up.str("to", "") + " did not take (still " + cur + "): tried again in a day");
        }
    } else if (st == "TRYING" && unclean) {
        J cr = J::arr(); double now = up_now();
        if (const J* old = g_up.get("crashes")) if (old->is_arr()) for (auto& x : old->a) if (x.is_num() && now - x.n < up_s(600)) cr.push(x);
        cr.push(now); g_up.set("crashes", cr);
        LOG.line("UPDATE", "TRYING " + cur + ": a stop that was not clean (" + std::to_string(cr.a.size()) + " in 10 minutes)");
        if (cr.a.size() >= 3) up_rollback("crashes");
    } else if (st == "ROLLING_BACK" && cur == g_up.str("from", "")) {
        string why = g_up.str("why", "selftest");
        g_up.set("state", "ROLLED_BACK"); g_up.set("why", "rolled_back"); g_up.set("rolled_back_from", g_up.str("to", ""));
        LOG.line("UPDATE", "ROLLED_BACK to " + cur + " (" + why + ")");
        report_fault("update.rolled_back", "program", why == "crashes" ? "crashes" : "selftest");
    }
    up_save();
}
// in the checker's thread: a TRYING version that lasted its hour is CURRENT (g_up_mu held)
static void up_trial_check() {
    if (g_up.str("state", "") != "TRYING" || up_now() - g_up.num("tried_at", up_now()) < up_s(3600)) return;
    J inst = J::obj(); inst.set("version", rep_release()); inst.set("msi", g_up.str("msi", ""));
    write_atomic(dnos::join(up_dir(), DN_T("installed.json")), dn::dump(inst) + "\n");
    string rdir, rext;   // the older releases leave the store (os.h, 51 step 5b)
    if (dnos::release_form(rdir, rext)) {
        auto lower = [](string s) { for (auto& ch : s) if (ch >= 'A' && ch <= 'Z') ch = (char)(ch - 'A' + 'a'); return s; };
        string keep = lower(g_up.str("msi", ""));
        for (auto& e : dnos::list_dir(up_store())) {
            Path p = dnos::join(up_store(), e.name);
            if (!e.dir && lower(U(e.name)).size() > rext.size() && ends_with(lower(U(e.name)), lower(rext)) && lower(U(p)) != keep) dnos::remove(p);
        }
    }
    g_up.set("state", "CURRENT"); g_up.set("available", J()); g_up.set("why", J());
    LOG.line("UPDATE", "CURRENT " + rep_release() + ": an hour without three crashes");
    up_changed();
}
// the checker's thread: a minute after READY, then every 30 minutes +/- 5 (4c), and at once on update.check
static void update_loop() {
    std::mt19937 rnd((unsigned)mono_ms() ^ 0x5eed);
    uint64_t next = mono_ms() + scaled(60);
    for (;;) {
        {
            std::unique_lock<std::mutex> g(g_up_mu);
            while (!g_stop && !g_up_kick && !g_sys_kick && mono_ms() < next) g_up_cv.wait_for(g, std::chrono::milliseconds(std::max<uint64_t>(1, std::min<uint64_t>(1000, next - mono_ms()))));
            if (g_stop) return;
            if (g_sys_kick.exchange(false)) { up_changed(); if (!g_up_kick && mono_ms() < next) continue; }   // 99.6: the folder's state, told
            g_up_kick = false;
            up_trial_check();
            string st = g_up.str("state", "CURRENT");
            if (g_up_first_done && st != "APPLYING" && st != "TRYING" && st != "ROLLING_BACK") up_check_locked();   // nothing before the first run is finished
        }
        next = mono_ms() + scaled(1500) + (uint64_t)(rnd() % (uint32_t)std::max<uint64_t>(1, scaled(600)));
        if (g_up.str("state", "") == "TRYING") next = std::min(next, mono_ms() + std::max<uint64_t>(1000, scaled(300)));   // the trial's hour checked often
    }
}
