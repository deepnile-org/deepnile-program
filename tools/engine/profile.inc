// The children from the release profile (docs/program-spec.md 52, round P35; docs\release-profile-spec.md, the network's
// round 381): the profile read and checked at every start (4.4), each child's command line and environment built from
// it alone (3.1, RP-I1), mt-node's control token and its check (link-spec 11), its EV1 events (link-spec 12).
// Included by dn_engine.cpp after the models and the planner; called with g_mu held unless a function says otherwise.

static J g_net = J::obj();                // what mt-node's events said: partners up, the relay, the meter, the owner's last

static const char* const RP_PLACES[] = {   // release-profile-spec 4.2: the closed list ({env:NAME} apart)
    "data", "bin", "logs", "udp_port", "ctl", "ctl_token_file", "owner_key", "portmap", "month_mb", "relay_offer", "open",
    "open_ports", "port", "part_file", "first", "last", "end", "part_layers", "ngl", "model", "split", "n_gen", "out_file",
    "ports", "layout", "cuts", "tail", "prompt_file", "status_file", "log_file", "friends_file", "card_out",   // card_out: section 56's LA-R1
    "head_ngl", "cpu_only", "modelhex",
    "exam_share", "local_cards", "files",
    "own_keys_file",
    "inlog_dir",   // section 162.2 (P149): head-serve's MT_BLOCK_INLOG_DIR, the folder of its sealed spill file (chain-spec 27.10 (2)); the profile has no row for it yet
    "key_ages_file", "proven_file"};   // section 157 (P148): the member's MT_BLOCK_KEY_AGES (the node's own ages file) and head-serve's MT_BLOCK_PROVEN_FILE (its own file in the data folder)   // own_keys_file: section 146 (P146), the member's MT_BLOCK_OWN_KEYS (block-layer-spec 8s)   // files: section 98.2 (P98), the release's data files' folder (a Mac bundle's Resources)   // section 81 (P69; the network's G.36 (c)): head-serve's exam share, the local cards' folder   // modelhex: section 72 (UT-E2, the network's E.17 (a))   // decision 232 (the network's rounds 407 and 409, a29f55f): filled empty until the owner's switch (E.16 (d))
static const char* const RP_ACTIONS[] = {"again", "refused", "repair", "stop", "end", "end-failed", "end-unavailable"};
static const char* const RP_ONESHOT[] = {"--selftest", "--make-keys", "--protect-keys", "--show-keys", "--router-kind",
                                          "--make-invite", "--advice", "--check-head"};   // 4.4.4

static const char* const RP_ONESHOT_SUB[] = {"block-id", "selftest", "layout", "choose"};   // mt-block's one-shot subcommands (section 70; block-layer-spec 8k)
#include "rp_refuse.h"   // section 174.6 (P153): release-profile-spec 4.4 step 4's compiled list, made from the spec's sections 6 and 10
// 174.6, pure: why a name an option or a variable carries is never in a profile; nullptr: it may be (RF-I1)
static const char* rp_refused(const string& n) {
    if (n.find("_TEST") != string::npos) return "a test switch";
    for (auto x : RP_LAB) if (n == x) return "a lab or test switch";
    for (auto x : RP_UNTRIED) if (n == x) return "a name never tried";
    return nullptr;
}
static const char* rp_refused_selftest_fail() {
    auto is = [](const char* n, const char* w) { const char* r = rp_refused(n); return w ? (r && string(r) == w) : !r; };
    if (!is("MT_BLOCK_TEST_X", "a test switch") || !is("MTL_TEST_FR_CUT", "a test switch") || !is("DN_TEST_TPM_SOCKET", "a test switch")) return "a name that holds _TEST";
    if (!is("--status-tcp", "a lab or test switch") || !is("--pay-intake-direct", "a lab or test switch") || !is("MT_BLOCK_RESUME", "a lab or test switch") || !is("LLAMA_MT_DUMP", "a lab or test switch")
        || !is("MT_BLOCK_WRITER", "a lab or test switch") || !is("LLAMA_MT_SPLIT", "a lab or test switch") || !is("--make-keys", "a lab or test switch")) return "section 6's T, I and X rows";
    if (!is("--dir-look", "a name never tried") || !is("--pay-kinds", "a name never tried") || !is("--suspend-notice", "a name never tried") || !is("MT_BLOCK_INLOG_DIR", "a name never tried")
        || !is("MT_BLOCK_NEWCOMERS", "a lab or test switch")) return "section 10's untried names";
    if (!is("--peers", nullptr) || !is("--dir", nullptr) || !is("MT_BLOCK_RS", nullptr) || !is("MT_BLOCK_OWN_KEYS", nullptr) || !is("MT_BLOCK_KEY_AGES", nullptr) || !is("PATH", nullptr)
        || !is("--status-tcp2", nullptr) || !is("--dir-look ", nullptr) || !is("", nullptr)) return "a name of the profile's own, a name a letter longer, none";
    size_t nl = 0, nu = 0;
    for (auto x : RP_LAB) if (x && *x) nl++;
    for (auto x : RP_UNTRIED) if (x && *x) nu++;
    if (!is("MT_BLOCK_SUMMARY", "a name never tried") || !is("--dir-two-halves", "a name never tried") || !is("--no-suspend-notice", "a name never tried")) return "section 10's names of plan 12 (P153b)";
    if (!is("--sealed-only", "a name never tried") || !is("MT_BLOCK_EXAM_RESUME", "a name never tried") || !is("MT_BLOCK_RELOAD_FAULTS", "a name never tried")) return "section 10's names of plan 12's final binaries (P155)";
    if (nl < 180 || nu != 51) return "the compiled lists' sizes (187 and 51 when made again in P155)";
    return nullptr;
}
static const char* rp_system() { return dnos::system_id(); }   // os.h: "windows", "linux", "macos"

// every {name} in a value: in the closed list ({env:NAME} only where env_ok); false and why otherwise
static bool rp_places_ok(const string& v, bool env_ok, string& why) {
    size_t i = 0;
    while ((i = v.find('{', i)) != string::npos) {
        size_t e = v.find('}', i);
        if (e == string::npos) { why = "an open brace in \"" + v + "\""; return false; }
        string n = v.substr(i + 1, e - i - 1);
        bool ok = env_ok && n.rfind("env:", 0) == 0 && n.size() > 4;
        for (auto p : RP_PLACES) if (n == p) ok = true;
        if (!ok) { why = "an unknown placeholder {" + n + "}"; return false; }
        i = e + 1;
    }
    return true;
}
static bool rp_str_list(const J* a) { if (!a || !a->is_arr()) return false; for (auto& x : a->a) if (!x.is_str()) return false; return true; }

// release-profile-spec 4.4's steps 3 to 5 (step 2, the signed target, is the install check's line for profile.json: program-spec 97.3.6)
static bool profile_check(const J& p, string& why) {
    if (!p.is_obj() || p.str("form") != "deepnile-release-profile") { why = "not a release profile"; return false; }
    if (p.num("form_version", 0) != 1) { why = "form_version is not 1"; return false; }
    if (p.str("release") != rep_release()) { why = "its release " + p.str("release") + " is not this engine's (" + rep_release() + ")"; return false; }
    double gm = p.num("guard_margin_mb", -1);
    if (gm < 1024 || gm > 65536 || gm != (double)(long long)gm) { why = "guard_margin_mb out of 1024-65536"; return false; }
    const J* be = p.get("base_env"); const J* mine = be ? be->get(rp_system()) : nullptr;
    if (!mine || !mine->is_obj() || !rp_str_list(mine->get("pass"))) { why = string("no base_env for ") + rp_system(); return false; }
    if (const J* set = mine->get("set")) {
        if (!set->is_obj()) { why = "base_env.set is not an object"; return false; }
        for (auto& kv : set->o) if (!kv.second.is_str() || !rp_places_ok(kv.second.s, true, why)) { if (why.empty()) why = "base_env.set." + kv.first; return false; }
        for (auto& kv : set->o) if (const char* r = rp_refused(kv.first)) { why = string("base_env: ") + r + " " + kv.first; return false; }   // 174.6 (P153)
    }
    for (auto& x : mine->get("pass")->a) if (const char* r = rp_refused(x.s)) { why = string("base_env: ") + r + " " + x.s; return false; }   // 174.6 (P153)
    const J* ch = p.get("children");
    if (!ch || !ch->is_arr() || ch->a.empty()) { why = "no children"; return false; }
    std::set<string> roles;
    for (auto& c : ch->a) {
        string n = c.str("name");
        auto bad = [&](const string& w) { why = (n.empty() ? string("a child") : n) + ": " + w; return false; };
        if (!c.is_obj() || n.empty()) return bad("no name");
        string role = c.str("role");
        if (role != "node" && role != "member" && role != "head" && role != "head-serve") return bad("an unknown role");
        if (!roles.insert(role).second) return bad("a role twice");
        const J* bin = c.get("binary");
        if (!bin || !bin->get(rp_system()) || !bin->get(rp_system())->is_str() || bin->str(rp_system()).empty()) return bad(string("no binary for ") + rp_system());
        string b = bin->str(rp_system());
        if (b.find('/') != string::npos || b.find('\\') != string::npos || b == "." || b == "..") return bad("a binary that is not a file's name");
        if (!dnos::exists(dnos::join(g_bin, W(b)))) return bad("its binary " + b + " is not in the release's folder");
        if (c.str("version").empty()) return bad("no version");
        string st = c.str("state"), kind = c.str("kind"), out = c.str("out");
        if (st != "ready" && st != "in_progress") return bad("an unknown state");
        if (kind != "server" && kind != "once" && kind != "conversation") return bad("an unknown kind");
        if (out != "EV1" && out != "lines" && out != "outfile" && out != "json-events") return bad("an unknown out");
        if (!rp_str_list(c.get("argv"))) return bad("argv is not a list of words");
        for (auto& a : c.get("argv")->a) if (!rp_places_ok(a.s, false, why)) return bad(why);
        if (!c.get("argv")->a.empty()) for (auto o : RP_ONESHOT_SUB) if (c.get("argv")->a[0].s == o) return bad(string("a one-shot subcommand ") + o);
        const J* args = c.get("args");
        if (!args || !args->is_arr()) return bad("args is not a list");
        for (auto& a : args->a) {
            string opt = a.str("opt");
            if (opt.rfind("--", 0) != 0) return bad("an option that is not --name");
            for (auto o : RP_ONESHOT) if (opt == o) return bad("a one-shot option " + opt);
            if (const char* r = rp_refused(opt)) return bad(string(r) + " " + opt);   // 174.6 (P153)
            const J* v = a.get("value"); const J* f = a.get("flag");
            if ((v == nullptr) == (f == nullptr) || (v && !v->is_str()) || (f && !f->is_str())) return bad(opt + ": a value or a flag");
            if (!rp_places_ok(v ? v->s : f->s, false, why)) return bad(opt + ": " + why);
        }
        const J* env = c.get("env");
        if (!env || !env->is_obj()) return bad("env is not an object");
        for (auto& kv : env->o) {
            if (const char* r = rp_refused(kv.first)) return bad(string(r) + " " + kv.first);   // 4.4 step 4: `_TEST`, and since P153 the compiled list (174.6)
            const J* v = kv.second.get("value");
            if (!v || !v->is_str() || !rp_places_ok(v->s, false, why)) return bad(kv.first + ": " + (why.empty() ? string("no value") : why));
        }
        string chk = c.str("check");
        if (chk != "none" && chk.rfind("tcp ", 0) != 0 && chk.rfind("ctl-status ", 0) != 0) return bad("an unknown check");
        if (!rp_places_ok(chk, false, why)) return bad(why);
        if (c.num("start_s", 0) <= 0) return bad("no start_s");
        const J* stop = c.get("stop");
        if (!stop || (stop->str("signal") != "break" && stop->str("signal") != "none") || stop->num("wait_s", 0) <= 0) return bad("a bad stop");
        if (const J* ops = stop->get("ops")) if (!rp_str_list(ops)) return bad("stop.ops is not a list of words");
        const J* ex = c.get("exits");
        if (!ex || !ex->is_obj() || !ex->get("other")) return bad("no exits map with other");
        for (auto& kv : ex->o) {
            bool ok = false;
            for (auto a : RP_ACTIONS) if (kv.second.is_str() && kv.second.s == a) ok = true;
            if (!ok) return bad("an unknown action for exit " + kv.first);
        }
    }
    return true;
}

// at every start, after the install check (program-spec 97.3.6) and before any child (4.4): none in a test without --profile
// (the suites' children come by --children)
static void profile_load() {
    g_profile = J(); g_profile_why.clear();
    Path f = g_profile_file.empty() ? dnos::join(dnos::release_files(g_bin), DN_T("profile.json")) : g_profile_file;   // 74: a Mac bundle's Resources
    if (g_test && g_profile_file.empty()) { LOG.line("PROFILE", "none: a test without --profile"); return; }
    string text, err; J p;
    if (!dnos::exists(f) && g_profile_file.empty() && rep_release() == "0.0.0") {   // a lab build (no release.txt): MW19's engine
        LOG.line("PROFILE", "none: a lab build without the release's files; no child of the network starts");
        return;
    }
    if (!read_file(f, text, 256 * 1024)) g_profile_why = "no profile.json in the release's folder";
    else if (!dn::parse(text, p, &err)) g_profile_why = "it is not one JSON object (" + err + ")";
    else profile_check(p, g_profile_why);
    if (!g_profile_why.empty()) { LOG.line("PROFILE", "refused: " + g_profile_why + "; no child starts"); return; }
    g_profile = p;
    bool checked = g_profile_file.empty() || dnos::full_path(g_profile_file) == dnos::full_path(dnos::join(dnos::release_files(g_bin), DN_T("profile.json")));   // a test's --profile: {bin}'s own
    if (check_passed() && checked) LOG.line("PROFILE", "signed: release " + p.str("release"));   // section 97.6: its file found equal to its signed target (4.4 step 2)
    else LOG.line("PROFILE", "unsigned: a lab build (its signed target is not built yet: release-profile-spec 4.3); release " + p.str("release"));   // 97: the check off
}
static const J* profile_role(const string& role) {
    const J* ch = g_profile.get("children");
    if (ch) for (auto& c : ch->a) if (c.str("role") == role) return &c;
    return nullptr;
}

// a value with its placeholders filled; {env:NAME} from the engine's own environment
static string rp_fill(const string& v, const std::map<string, string>& vals) {
    string out; size_t i = 0;
    while (i < v.size()) {
        size_t b = v.find('{', i);
        if (b == string::npos) { out += v.substr(i); break; }
        size_t e = v.find('}', b);
        out += v.substr(i, b - i);
        string n = v.substr(b + 1, e - b - 1);
        if (n.rfind("env:", 0) == 0) { const char* x = getenv(n.substr(4).c_str()); out += x ? x : ""; }
        else { auto it = vals.find(n); if (it != vals.end()) out += it->second; }
        i = e + 1;
    }
    return out;
}

// the child's whole environment (3.1, RP-I1): base_env's passed names when set, its set, then the role's env
static std::vector<string> rp_env(const J& role, const std::map<string, string>& vals) {
    std::vector<string> env;
    const J* mine = g_profile.get("base_env")->get(rp_system());
    for (auto& n : mine->get("pass")->a) { const char* x = getenv(n.s.c_str()); if (x) env.push_back(n.s + "=" + x); }
    if (const J* set = mine->get("set")) for (auto& kv : set->o) env.push_back(kv.first + "=" + rp_fill(kv.second.s, vals));
    for (auto& kv : role.get("env")->o) {
        string v = rp_fill(kv.second.str("value"), vals);
        if (!v.empty()) env.push_back(kv.first + "=" + v);   // filled to nothing: left out (3.1)
    }
    return env;
}
// the command line: {bin}/<binary>, argv, then args (a value filled to nothing: left out with its option)
static std::vector<string> rp_cmd(const J& role, const std::map<string, string>& vals) {
    std::vector<string> cmd = {U(dnos::join(g_bin, W(role.get("binary")->str(rp_system()))))};
    for (auto& a : role.get("argv")->a) cmd.push_back(rp_fill(a.s, vals));
    for (auto& a : role.get("args")->a) {
        if (const J* f = a.get("flag")) { if (rp_fill(f->s, vals) == "true") cmd.push_back(a.str("opt")); continue; }
        string v = rp_fill(a.str("value"), vals);
        if (!v.empty()) { cmd.push_back(a.str("opt")); cmd.push_back(v); }
    }
    return cmd;
}

// ---- the friends file (part 1c): the user's own devices' keys and his friends' (member-offer-spec 18's form), this
// device's first. Since P134 (section 132.1): then the owner's other computers that are not removed, as the node's
// list names them; before the node's first answer of a run the file's other keys stay (DV-I5). friend.list (10.7) is
// not built (FR-E1..E3)
static Path friends_path() { return keyp(DN_T("friends.txt")); }
static int g_friends_others = 0;   // part 2b: the keys the file holds besides this device's own ({open}'s wider rule)

// ---- section 146 (P146): the member's file of its owner's keys (block-layer-spec 8s, decision 236): the owner's other
// computers that are not removed, a key a line; never this computer's own key (the member serves it without the file),
// never a friend's (OK-I1). The text from a list, pure (the selftest's line 146)
static string own_keys_text(const std::vector<string>& keys, const string& own) {
    string out; std::set<string> seen; size_t n = 0;
    for (auto& k : keys) {
        bool hex64 = k.size() == 64; for (char ch : k) if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) hex64 = false;
        if (!hex64 || k == own || n >= 600 || !seen.insert(k).second) continue;
        out += k + "\n"; n++;
    }
    return out;
}
static const char* own_keys_selftest_fail() {
    const string a(64, 'a'), b(64, 'b'), own(64, 'c');
    if (own_keys_text({b, a}, own) != b + "\n" + a + "\n") return "two keys, their order kept";
    if (own_keys_text({a, own, a, b}, own) != a + "\n" + b + "\n") return "this computer's own key, or a key twice";
    if (own_keys_text({a.substr(0, 63), string(64, 'A'), string(64, 'g'), a + "0", "", b}, own) != b + "\n") return "a line that is not 64 lowercase hex";
    if (!own_keys_text({}, own).empty() || !own_keys_text({own}, own).empty()) return "no other computer: an empty file";
    std::vector<string> many;
    for (int i = 0; i < 700; i++) { char t[8]; snprintf(t, sizeof t, "%04x", i); many.push_back(string(60, '0') + t); }
    if (own_keys_text(many, own).size() != 600 * 65) return "the bound of 600 keys";
    return nullptr;
}
static Path own_keys_path() { return keyp(DN_T("own-keys.txt")); }
// {own_keys_file}: the file's path on a computer that has an owner and was not removed; else nothing, and the profile's
// rule leaves the variable out (OK-I3)
static string own_keys_value() { return (owner_exists() || g_joined) && !devs_removed_now() ? U(own_keys_path()) : string(); }
static void own_keys_write() {
    string had;
    const bool read = dnos::read_file(own_keys_path(), had);
    string want;
    if (!own_keys_value().empty()) {
        std::vector<string> others;
        if (!devs_file_keys(others)) return;   // OK-I2: the node's list not known yet in this run: the file stays as it is
        string own;
        if (dnos::exists(keyp(DN_T("device.key")))) {
            mtid::DevKey dev;
            if (read_protected_key(keyp(DN_T("device.key")), dev)) own = dev.name();
            dnos::wipe(dev.sk, sizeof dev.sk);
        }
        want = own_keys_text(others, own);
    } else if (!read) return;   // no owner and no file: none is made
    if (read && had == want) return;
    if (!write_atomic(own_keys_path(), want)) { LOG.line("FRIENDS", "the file of the owner's keys could not be written (section 146)"); return; }
    LOG.line("FRIENDS", "the file of the owner's keys written: " + std::to_string(want.size() / 65) + " other computer(s) of this owner (section 146)");
}

static void friends_write() {
    own_keys_write();   // section 146: wherever the friends file is written (before a child's start, at the list's change, in device.remove)
    string want;
    if (dnos::exists(keyp(DN_T("device.key")))) {
        mtid::DevKey dev;
        if (read_protected_key(keyp(DN_T("device.key")), dev)) want = dev.name() + "\n";
        dnos::wipe(dev.sk, sizeof dev.sk);
    }
    string had, own = want;
    bool read = dnos::read_file(friends_path(), had);
    std::vector<string> others, fk;
    bool dkn = devs_file_keys(others), fkn = frs_file_keys(fk);   // section 133.1 (P135): then every mutual friend's devices
    auto has = [&](const string& k) { for (auto& x : others) if (x == k) return true; return false; };
    if (own.empty() || devs_removed_now()) others.clear();   // a removed computer trusts its own key alone
    else for (auto& k : fk) if (!has(k) && k + "\n" != own && others.size() < 600) others.push_back(k);
    if (!own.empty() && !devs_removed_now() && !(dkn && fkn) && read) {   // a list not known yet: the keys the file holds stay (DV-I5, FRD-I5)
        size_t i = 0;
        while (i < had.size()) {
            size_t e = had.find('\n', i); if (e == string::npos) e = had.size();
            string k = had.substr(i, e - i); i = e + 1;
            while (!k.empty() && (k.back() == '\r' || k.back() == ' ')) k.pop_back();
            bool hex64 = k.size() == 64; for (char ch : k) if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) hex64 = false;
            // the computers unknown: every key stays; the friends alone unknown: a key that is no computer of the owner's may be a friend's
            if (hex64 && k + "\n" != own && !has(k) && (!dkn || !devs_any_key(k)) && others.size() < 600) others.push_back(k);
        }
    }
    for (auto& k : others) want += k + "\n";
    g_friends_others = (int)others.size();   // part 2b: {open}'s wider rule
    if (read && had == want) return;
    if (!write_atomic(friends_path(), want)) { LOG.line("FRIENDS", "the friends file could not be written"); return; }
    LOG.line("FRIENDS", "the friends file written: " + std::to_string(want.size() / 65) + " key(s), this device's" + (want.empty() ? " (none: no device key)" : g_friends_others ? " first, then its owner's other computers' and his friends' computers'" : ""));
}

// ---- mt-node (role node): its values at each start (4.2)
static Path ctl_token_path() { return dnos::join(P.run, DN_T("ctl-token")); }

// ---- section 52, part 2: the members, one a run held whole (release-profile-spec 3.3; E7; block-layer-spec 8i, 8j)
static string g_node_ports;                    // the open ports mt-node was last started with (MB-E4)
static int g_node_ctl = 0;                     // part 2c (CTL-E1): the node's control port for the engine's run
static std::future<string> g_ports_ask;       // part 2d: an open-ports asked of mt-node (link-spec 15), its answer
static string g_ports_asked;                  // the list that ask carries
static bool g_ports_said = false;             // a 17th door left out, said once
static string g_test_runs_bytes;
static std::vector<HeldRun> g_test_runs_v;
static Child* node_child() { for (auto& c : g_children) if (c->role_name == "node") return c.get(); return nullptr; }
static bool member_port_kept(int p) { for (auto& kv : g_member_ports) if (kv.second == p) return true; return false; }
static int member_port(const string& key) {    // a run's door: drawn once, kept in state.json; never another run's
    auto it = g_member_ports.find(key);
    if (it != g_member_ports.end()) return it->second;
    int p = dnos::free_loopback_port();
    for (int i = 0; i < 20 && p && (member_port_kept(p) || p == g_node_ctl || p == g_store_port.load()); i++) p = dnos::free_loopback_port();   // PORTS-E3; 156.2: never the store's door
    if (!p || member_port_kept(p) || p == g_node_ctl || p == g_store_port.load()) return 0;
    g_member_ports[key] = p;
    save_state(false);
    return p;
}
static string members_open_ports() {           // MB-E4: the doors of the members the engine keeps, in the runs' order
    string s; int n = 0;                       // PORTS-E2: a member being stopped keeps its door until it has exited
    for (auto& c : g_children) if (c->role_name == "member" && (!c->retire || c->proc.running())) {
        if (c->for_ask && g_offer_public) continue;   // section 56 (LA-E2, LA-I3): for this computer's asking alone
        int p = member_port(c->run.key);
        if (!p) continue;
        if (++n > 16) {   // PORTS-E3: link-spec 15's at most 16
            if (!g_ports_said) LOG.line("MEMBER", "more than 16 members: the doors past the 16th are not given to mt-node (link-spec 15)");
            g_ports_said = true;
            break;
        }
        s += (s.empty() ? "" : ",") + std::to_string(p);
    }
    return s;
}
// section 81 (P69): {local_cards} and the folders a member or a head-serve writes in, made before it starts (81.1)
static string local_cards_value() {
    Path d = dnos::join(P.data, DN_T("D"));
    static bool said = false;
    bool ok = dnos::make_dir(d);
    ok = dnos::make_dir(dnos::join(d, DN_T("local"))) && ok;
    ok = dnos::make_dir(dnos::join(d, DN_T("wit"))) && ok;
    if (!ok && !said) LOG.line("PROFILE", "the folders D/local and D/wit could not all be made (section 81)");
    said = said || !ok;
    return U(d) + "/local";
}
// section 81 (81.2): {exam_share} from the release's exam-share.txt in {bin}: its text when 1 to 600 characters of digits,
// ':' and ',' (ASCII spaces, tabs and line ends at both ends dropped); "0" otherwise (no exams). mt-block checks the grammar
static string exam_share_clean(const string& raw, string& why) {
    size_t a = 0, b = raw.size();
    auto sp = [](char ch) { return ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n'; };
    while (a < b && sp(raw[a])) a++;
    while (b > a && sp(raw[b - 1])) b--;
    string t = raw.substr(a, b - a);
    if (t.empty()) { why = "empty"; return "0"; }
    if (t.size() > 600) { why = "longer than 600 characters"; return "0"; }
    for (char ch : t) if (!((ch >= '0' && ch <= '9') || ch == ':' || ch == ',')) { why = "a character other than digits, ':' and ','"; return "0"; }
    why.clear();
    return t;
}
static string exam_share_value() {
    Path f = dnos::join(dnos::release_files(g_bin), DN_T("exam-share.txt"));   // 98.2: {files}
    static string said;
    if (!dnos::exists(f)) return "0";
    string raw, why, v;
    if (!dnos::read_file(f, raw, 1025) || raw.size() > 1024) { why = "unreadable or larger than 1,024 bytes"; v = "0"; }
    else v = exam_share_clean(raw, why);
    if (!why.empty() && said != why) LOG.line("PROFILE", "exam-share.txt refused: " + why + " (section 81: no exams)");
    said = why;
    return v;
}

static std::map<string, string> member_values(Child& c) {   // 4.2's values for a member's start
    std::map<string, string> v;
    v["data"] = U(P.data); v["bin"] = U(g_bin); v["files"] = U(dnos::release_files(g_bin)); v["logs"] = U(P.logs); v["friends_file"] = U(friends_path());
    v["local_cards"] = local_cards_value();   // section 81.1
    Child* n = node_child();
    bool up = n && n->st == CS::UP && n->proc.running();   // MB-E3: its node's port and token of this moment
    v["ctl"] = up ? n->check_host + ":" + std::to_string(n->check_port) : "";
    v["ctl_token_file"] = up ? U(ctl_token_path()) : "";
    v["port"] = std::to_string(member_port(c.run.key));
    v["part_file"] = U(c.run.file);
    v["first"] = std::to_string(c.run.first); v["end"] = std::to_string(c.run.end); v["last"] = std::to_string(c.run.end - 1);
    v["part_layers"] = v["first"] + ":" + v["end"];   // a run's file holds only its layers
    v["ngl"] = std::to_string(c.ngl);
    v["own_keys_file"] = own_keys_value(); c.own_keys = !v["own_keys_file"].empty();   // section 146 (OK-I3): none without an owner
    v["key_ages_file"] = v["data"] + "/D/ages";   // section 157 (P148): the file this computer's node writes beside its weights (directory-spec 10.16); read only
    v["cpu_only"] = g_use_card.load() ? "" : "1";   // section 67 (CK-E2): decision 232's, "1" while the owner keeps his card, else left out
    { string mh = c.run.model.substr(0, 32); for (auto& ch : mh) ch = (char)tolower((unsigned char)ch); v["modelhex"] = mh; }   // section 72 (UT-E2)
    // section 56 (LA-R1, release-profile-spec 4.2 since round 389): its hand-over card, none for a member for asking whose
    // offer says public true; a card a kept member of the same layers left is removed then, so mt-node stops publishing it
    string card = v["first"] + "-" + v["last"] + ".card";
    if (c.for_ask && g_offer_public) {
        v["card_out"] = "";
        Path old = dnos::join(dnos::join(P.data, DN_T("D")), DN_T("own"), W(card));
        if (dnos::exists(old) && dnos::remove(old)) LOG.line("MEMBER", c.name + ": a kept member's card of these layers removed (for asking alone: section 56, LA-R1)");
    } else v["card_out"] = v["data"] + "/D/own/" + card;
    return v;
}
static std::vector<HeldRun> members_runs() {   // the runs held whole, or a test's (--test-runs, read again when its bytes change)
    if (!g_test_runs.empty()) {
        string t;
        if (!read_file(g_test_runs, t)) t.clear();
        if (t != g_test_runs_bytes) {
            g_test_runs_bytes = t; g_test_runs_v.clear();
            J j;
            if (dn::parse(t, j) && j.is_arr()) for (auto& x : j.a) {
                const J* r = x.get("run");
                if (!x.is_obj() || !r || !r->is_arr() || r->a.size() != 2) continue;
                HeldRun h; h.model = x.str("model"); h.name = x.str("name", h.model);
                h.a = (int)r->a[0].n; h.b = (int)r->a[1].n; h.first = (int)x.num("first", 0); h.end = (int)x.num("end", 0);
                h.file = W(x.str("file")); h.mb = x.num("mb", 0) + x.num("common_mb", 0); h.mem_mb = h.mb * 1.10;
                h.k = (int)x.num("K", 0); h.s0 = (int)x.num("s0", 0); h.last = (int)x.num("last", 0); h.positions = x.num("positions", 0);   // part 3
                h.u = (int)x.num("U", 0);   // section 72: a test's template
                h.key = h.model + "-" + std::to_string(h.a) + "-" + std::to_string(h.b);
                if (h.model.size() >= 8 && h.a < h.b && h.first < h.end) g_test_runs_v.push_back(h);
            }
        }
        return g_test_runs_v;
    }
    std::lock_guard<std::mutex> l(g_runs_mu);
    return g_runs;
}
static bool members_can() {                    // section 56: a member may run here at all (for asking at least)
    if (!g_profile.is_obj() || !legal_agreed()) return false;
    const J* r = profile_role("member");
    return r && r->str("state") == "ready";
}
static bool members_wanted() {                 // the agreement, `block` in the owner's roles, the member role ready
    if (!members_can()) return false;
    string roles = "," + share_obj().str("roles", "block,relay,verifier") + ",";
    return roles.find(",block,") != string::npos;
}
static bool members_kept() { return members_wanted() && share_obj().flag("on", true); }   // section 56 (LA-E1): sharing on, too
static std::map<string, string> node_values(Child& c) {
    std::map<string, string> v;
    v["data"] = U(P.data); v["bin"] = U(g_bin); v["files"] = U(dnos::release_files(g_bin)); v["logs"] = U(P.logs);
    if (!g_udp_port) {
        unsigned char r[2]; random_bytes(r, 2);
        g_udp_port = 49152 + ((r[0] << 8 | r[1]) % (65536 - 49152));
        save_state(false);
    }
    v["udp_port"] = std::to_string(g_udp_port);
    v["ctl"] = c.check_host + ":" + std::to_string(c.check_port);
    v["ctl_token_file"] = U(ctl_token_path());
    v["friends_file"] = U(friends_path());
    v["owner_key"] = owner_exists() ? U(keyp(DN_T("owner.key"))) : "";
    J sh = share_obj();
    v["portmap"] = sh.flag("portmap") ? "on" : "off";
    v["month_mb"] = sh.num("month_mb", 0) > 0 ? std::to_string((long long)sh.num("month_mb", 0)) : "off";
    string roles = "," + sh.str("roles", "block,relay,verifier") + ",";
    double up = sh.num("up_kbit", 0);
    v["relay_offer"] = roles.find(",relay,") == string::npos ? "off" : up >= 64 ? std::to_string((long long)up) : "";
    g_node_open_given = sh.flag("on") || g_friends_others > 0;
    v["open"] = g_node_open_given ? "true" : "false";   // 4.2; since v9.6m also a friend's or another own device's key (part 2b)
    v["open_ports"] = members_open_ports();   // part 2: the doors of the members the engine keeps (MB-E4)
    g_node_ports = v["open_ports"];
    return v;
}

// a profile child's command line and environment, made at each of its starts (start_child calls it)
static bool child_prepare(Child& c, string& why) {
    friends_write();   // part 1c: before the child that may read it (FR-E2)
    c.cwd = dnos::to_utf8(g_bin);   // section 78 (D-K4, WD-I1): ggml looks for backends in the working folder too
    if (c.role_name == "node") {
        c.check_host = "127.0.0.1";
        if (!g_node_ctl) {   // part 2c (CTL-E1): drawn once a run, never on a member's kept door; again only after a held control port
            g_node_ctl = dnos::free_loopback_port();
            for (int i = 0; i < 20 && g_node_ctl && member_port_kept(g_node_ctl); i++) g_node_ctl = dnos::free_loopback_port();
        }
        c.check_port = g_node_ctl;
        c.stop_why.clear(); c.stop_which.clear();   // section 69: this start's own
        if (!c.check_port) { why = "no free loopback port for its control"; return false; }
        unsigned char t[32];
        if (!random_bytes(t, sizeof t)) { why = "no random bytes for its control token"; return false; }
        c.ctl_token = hex(t, sizeof t);
        dnos::wipe(t, sizeof t);
        if (!write_atomic(ctl_token_path(), c.ctl_token + "\n")) { why = "its control token could not be written"; return false; }
        std::map<string, string> v = node_values(c);
        c.cmd = rp_cmd(*c.role, v); c.env = rp_env(*c.role, v);
        return true;
    }
    if (c.role_name == "member") {   // part 2
        int port = member_port(c.run.key);
        if (!port) { why = "no free loopback port for its door"; return false; }
        c.check_host = "127.0.0.1"; c.check_port = port;
        std::map<string, string> v = member_values(c);
        c.cmd = rp_cmd(*c.role, v); c.env = rp_env(*c.role, v);
        c.mev = J::obj();
        c.place_mb = 0; c.place_said = false; c.target = 1; c.cut = 0; c.leaving = false;   // section 66: one place until its measure
        c.start_s = std::max(c.role->num("start_s", 60), 30.0 + 2.0 * c.run.mb / start_rate());   // section 68 (SR-E3): at each start
        share_look(true);   // section 66 (PL-E1, P52's third addendum): its entry 1 in the offer file before it starts and reads it
        return true;
    }
    if (c.role_name == "head-serve") {   // part 3: its conversation's values (ask.inc)
        std::map<string, string> v;
        if (!head_values(c, v, why)) return false;
        c.cmd = rp_cmd(*c.role, v); c.env = rp_env(*c.role, v);
        return true;
    }
    why = "the role " + c.role_name + " is not started by this engine (SC-1's head: the head-serve client replaces it)";
    return false;
}

// a child of the profile, made once at the start (its command line comes at each start)
static Child* profile_child(const string& role_name) {
    const J* r = profile_role(role_name);
    if (!r) return nullptr;
    auto c = std::make_unique<Child>();
    c->name = r->str("name"); c->role = r; c->role_name = role_name;
    c->kind = r->str("kind"); c->version = r->str("version"); c->out = r->str("out");
    string chk = r->str("check");
    c->check_kind = chk.rfind("ctl-status ", 0) == 0 ? "ctl-status" : chk.rfind("tcp ", 0) == 0 ? "tcp" : "none";
    c->start_s = r->num("start_s", 60);
    const J* st = r->get("stop");
    c->stop_how = st->str("signal") == "none" ? "kill" : "ctrl-break";
    c->stop_wait_s = st->num("wait_s", 10);
    if (const J* ops = st->get("ops")) for (auto& o : ops->a) c->stop_ops.push_back(o.s);
    for (auto& kv : r->get("exits")->o) c->exits[kv.first] = kv.second.s;
    g_children.push_back(std::move(c));
    return g_children.back().get();
}
static string exit_action(const Child& c, int code) {
    auto it = c.exits.find(std::to_string(code));
    if (it != c.exits.end()) return it->second;
    it = c.exits.find("other");
    return it != c.exits.end() ? it->second : "again";
}

// ---- mt-node's events (link-spec 12): kept as counts and states (EV-I2: nothing in them names an address)
static J net_obj() {
    J n = J::obj();
    int up = 0; if (const J* ps = g_net.get("partners")) for (auto& kv : ps->o) if (kv.second.str("state") == "up") up++;
    n.set("partners_up", (double)up);
    n.set("relay", g_net.str("relay", "unknown"));
    if (const J* m = g_net.get("meter")) n.set("meter", *m); else n.set("meter", J());
    n.set("owner", g_net.str("owner", ""));
    n.set("fallback", g_net.str("fallback", "unknown"));   // v9.6k: the public STUN server asked (used) or not
    return n;
}
// a child's `start` (link-spec 12; block-layer-spec 8j): RP-I5, a child whose version line differs does not run
static void ev_version(Child& c, const J& e) {
    string v = e.str("version");
    c.version_seen = true;
    if (v.rfind(c.version, 0) != 0) {
        c.degraded = c.name + " is " + v + ", not the profile's " + c.version;
        LOG.line("VERSION", c.degraded + "; stopped");
        ask_stop(c, false);
    }
}
static void pair_event(const J& e);   // pair.inc (section 92, P83)
static void net_event(Child& c, const string& line) {
    J e; string err;
    if (!dn::parse(line.substr(4), e, &err) || !e.is_obj()) { LOG.line("NET", c.name + ": an EV1 line that is not one JSON object; skipped"); return; }
    string ev = e.str("ev");
    J before = net_obj();
    if (ev == "start") { ev_version(c, e); return; }
    if (ev == "stop") { c.stop_why = e.str("why"); c.stop_which = e.str("which"); return; }   // section 69 (NS-E1): v9.6s, before its exit 4
    if (ev == "pake") { if (e.str("kind") == "friend") frs_event(e); else pair_event(e); return; }   // section 92 (P83): link-pake-spec 12.3; the friend's run apart (133.1, FRD-I6)
    if (ev == "invite") { frs_inv_event(e); return; }    // section 140 (P143): directory-spec 3b.12's event, to the keyed run alone
    if (ev == "friend") { g_frs_want = true; return; }   // section 133.1 (P135): directory-spec 3b.10's event
    if (ev == "recnew") { rc_event(e); return; }     // section 135 (P137): directory-spec 3b.11's event
    if (ev == "pay") { crn_event(e); return; }       // 138.11 (P144): economy-protocol-spec 15.6's event: what changed, never a figure
    if (ev == "partner") {
        J ps = g_net.get("partners") ? *g_net.get("partners") : J::obj();
        J p = J::obj(); p.set("state", e.str("state")); p.set("via", e.str("via"));
        ps.set(e.str("name"), p); g_net.set("partners", ps);
    } else if (ev == "path") {
        if (const J* ps = g_net.get("partners")) { J q = *ps; if (const J* p = q.get(e.str("name"))) { J x = *p; x.set("via", e.str("via")); q.set(e.str("name"), x); g_net.set("partners", q); } }
    } else if (ev == "relay") {
        g_net.set("relay", e.str("state"));
    } else if (ev == "meter") {
        J m = J::obj(); m.set("state", e.str("state")); m.set("used_mb", e.num("used_mb", 0)); m.set("ceiling_mb", e.num("ceiling_mb", 0));
        g_net.set("meter", m);
    } else if (ev == "owner") {
        g_net.set("owner", e.str("what"));
        if (e.str("what") == "paired") devs_replaced_set(false, "paired again");   // 144.3
        g_devs_want = true;   // section 132.1 (P134): its list asked again
    } else if (ev == "fallback") {
        string st = e.str("state");
        if (st == "used" || st == "unused") g_net.set("fallback", st);
    }
    J after = net_obj();
    if (dn::dump(after) != dn::dump(before)) notify("net", after);
}
// section 84.3: the node's meter line says "full" (the month's ceiling of member-offer-spec 16 reached): the offer's stop_why `meter`
static bool node_meter_full() { const J* m = g_net.get("meter"); return m && m->str("state") == "full"; }
// a member's events (block-layer-spec 8j), kept as counts and states (MB-E5; EVM-I1 to EVM-I5: no address, key or word)
static void member_event(Child& c, const string& line) {
    J e; string err;
    if (!dn::parse(line.substr(4), e, &err) || !e.is_obj()) { LOG.line("EVENT", c.name + ": an EV1 line that is not one JSON object; skipped"); return; }
    string ev = e.str("ev");
    if (ev == "start") { ev_version(c, e); return; }
    string before = dn::dump(c.mev);
    J& m = c.mev;
    if (ev == "ready") {
        if (c.started && c.run.mb > 0) {   // section 68 (SR-E1): its start's rate, from its process's start to this ready
            double secs = std::max(0.5, (double)(mono_ms() - c.started) / 1000.0);
            double r = std::max(20.0, std::min(2000.0, c.run.mb / secs));
            g_start_rates.push_back(r);
            while (g_start_rates.size() > 3) g_start_rates.erase(g_start_rates.begin());
            save_state(false);
            LOG.line("MEMBER", c.name + ": ready " + std::to_string((long long)std::llround(secs * 10) / 10) + "." + std::to_string((long long)std::llround(secs * 10) % 10) +
                     " s after its start, " + std::to_string((long long)std::llround(r)) + " MB/s kept (section 68)");
        }
        c.next_check = mono_ms();   // section 68 (SR-E4): its check at once, not when its whole start time has passed
        m.set("ready", true); m.set("ready_unix", unix_now());
        m.set("places", e.num("places", 0)); m.set("state", "committed"); m.set("public", e.flag("public", true));
        m.set("keep_warm", e.str("keep_warm")); m.set("paging", "ok"); m.set("give_way", "off"); m.set("stop_now", false);
        m.set("sessions", 0.0); m.set("used", 0.0);
    } else if (ev == "places") { m.set("places", e.num("offered", 0)); m.set("state", e.str("state")); }
    else if (ev == "session") { m.set("sessions", e.num("sessions", 0)); m.set("used", e.num("used", 0)); if (e.num("sessions", 0) > 0) c.last_session_at = mono_ms(); }
    else if (ev == "paging") { m.set("paging", e.str("state")); m.set("cap", e.get("cap") ? J(e.num("cap", 0)) : J()); }
    else if (ev == "give_way") m.set("give_way", e.str("state"));
    else if (ev == "keep_warm") m.set("keep_warm", e.str("state"));
    else if (ev == "public") m.set("public", e.flag("public", false));
    else if (ev == "stop_now") m.set("stop_now", e.flag("on", false));
    else if (ev == "stop") m.set("ready", false);
    if (dn::dump(c.mev) != before) children_changed();
}

// ---- section 66 (E.15 (a), (c), (d)): each member's places (PL-E1, PL-E2), the device's paging (PW-E1), a removal by
// notice (RM-E1, RM-E2); all with g_mu held
// section 70 (LK-E3): with the owner's load_on_ask on, a member whose room is not there while another member is loaded is kept
// on disk (the owner's choice), not waiting for memory; with none loaded it is waiting, as 7.3 says
static bool member_on_disk(const Child& c) {
    if (c.role_name != "member" || c.retire || !c.guard_said || share_obj().num("load_on_ask", 0) < 1) return false;
    for (auto& cp : g_children) if (cp.get() != &c && cp->role_name == "member" && !cp->retire && cp->proc.running()) return true;
    return false;
}
static string member_key(const Child& c) { return std::to_string(c.run.first) + "-" + std::to_string(c.run.end - 1); }   // its card's name (4.2)
static int member_entry(const Child& c) { return c.leaving ? 0 : std::max(0, std::min(8, c.target - c.cut)); }
static bool member_live(const Child& c) { return c.role_name == "member" && !c.retire && c.st == CS::UP && c.proc.running() && c.mev.flag("ready", false); }
// its PLACES line at its start (block-layer-spec 8; member-offer-spec 12): "PLACES <n>: <p> positions a place, <m> MB a place (...)"
static void member_places_line(Child& c, const string& l) {
    static const string K = " positions a place, ";
    double m = 0;
    size_t i = l.find(K);
    if (i != string::npos) {
        const char* s = l.c_str() + i + K.size(); char* e = nullptr;
        double v = strtod(s, &e);
        if (e != s && strncmp(e, " MB a place", 11) == 0) m = v;
    }
    if (m > 0) {
        c.place_mb = m; c.place_said = false;
        LOG.line("PLACES", c.name + ": " + std::to_string((long long)std::llround(m)) + " MB a place, its own measure (section 66)");
        return;
    }
    c.place_mb = 0;
    if (!c.place_said) LOG.line("PLACES", c.name + ": no MB a place in its line: 1 place (section 66)");
    c.place_said = true;
}
static void places_look();
static void paging_look();
static void blockid_look();
static void units_look();
static void wants_look();
static void disk_look();
static void advice_look();
static bool ask_model_answering(const string& model);   // ask.inc (section 67)
static int ask_card_changed();

// the feed's machine lines, taken on the supervisor's turn (the feed's thread never takes g_mu)
static void feed_drain(Child& c) {
    if (!c.feed) return;
    std::deque<string> ls;
    { std::lock_guard<std::mutex> g(c.feed->mu); ls.swap(c.feed->lines); }
    for (auto& l : ls) {
        if (c.out == "EV1") {
            if (c.role_name != "member") net_event(c, l);
            else if (l.compare(0, 7, "PLACES ") == 0) member_places_line(c, l);   // section 66 (PL-E1)
            else member_event(c, l);
        }
        else if (c.out == "json-events") head_event(c, l);   // part 3: head-serve's events (7z)
    }
}

// part 1b (release-profile-spec 4.2, 4.5; link-spec 13): mt-node exited 4, a port the engine named cannot be had. Its
// error stream goes to its log: the lines written since this start say which port. `bind udp N failed` with N the port
// given: a new one drawn (never the same) and kept before the next start (PORT-E1, PORT-E2); `control `: the control
// port is new at every start anyway. Called from on_exit with g_mu held.
static void node_port_held(Child& c) {
    // section 69 (NS-E1): its EV1 stop says which port (on_exit joined its output's thread and drained it before this)
    if (c.stop_why == "port_held" && (c.stop_which == "udp" || c.stop_which == "control")) {
        if (c.stop_which == "udp") {
            int old = g_udp_port, n = old;
            while (n == old) { unsigned char r[2]; if (!random_bytes(r, 2)) break; n = 49152 + ((r[0] << 8 | r[1]) % (65536 - 49152)); }
            if (n == old) { LOG.line("PORT", c.name + ": its UDP port held (exit 4, its event); no random bytes for a new one"); return; }
            g_udp_port = n;
            save_state(false);
            LOG.line("PORT", c.name + ": UDP port " + std::to_string(old) + " held by another program (exit 4, its event); " + std::to_string(n) + " drawn, kept");
        } else {
            g_node_ctl = 0;
            int n = 0;
            for (auto& m : g_children) if (m->role_name == "member" && !m->retire && m->proc.running() && m->st != CS::STOPPING) { ask_stop(*m, true); n++; }
            LOG.line("PORT", c.name + ": its control port held by another program (exit 4, its event); a new one at its next start" +
                     (n ? "; " + std::to_string(n) + " member(s) started again with it once the node is up (rare)" : string()));
        }
        return;
    }
    static bool odd_said = false;
    if (!c.stop_why.empty() && !odd_said) { LOG.line("PORT", c.name + ": a stop event this engine does not know (" + c.stop_why.substr(0, 40) + "); its log read instead"); odd_said = true; }
    string all;
    if (c.log_path.empty() || !dnos::read_file(c.log_path, all)) { LOG.line("PORT", c.name + ": exit 4 and its log unreadable; no port drawn again"); return; }
    string tail = c.log_off <= all.size() ? all.substr(c.log_off) : all;
    string mine = "bind udp " + std::to_string(g_udp_port) + " failed";
    bool udp = false, ctl = false;
    size_t i = 0;
    while (i < tail.size()) {
        size_t j = tail.find('\n', i); if (j == string::npos) j = tail.size();
        string l = tail.substr(i, j - i); i = j + 1;
        if (!l.empty() && l.back() == '\r') l.pop_back();
        if (l.compare(0, mine.size(), mine) == 0) udp = true;
        else if (l.compare(0, 8, "control ") == 0 && l.find(" failed") != string::npos) ctl = true;
    }
    if (udp) {
        int old = g_udp_port, n = old;
        while (n == old) { unsigned char r[2]; if (!random_bytes(r, 2)) break; n = 49152 + ((r[0] << 8 | r[1]) % (65536 - 49152)); }
        if (n == old) { LOG.line("PORT", c.name + ": its UDP port held (exit 4); no random bytes for a new one"); return; }
        g_udp_port = n;
        save_state(false);
        LOG.line("PORT", c.name + ": UDP port " + std::to_string(old) + " held by another program (exit 4); " + std::to_string(n) + " drawn, kept");
    } else if (ctl) {   // part 2c: a new {ctl}; the members hold it in their environment, so each running one starts again (rare)
        g_node_ctl = 0;
        int n = 0;
        for (auto& m : g_children) if (m->role_name == "member" && !m->retire && m->proc.running() && m->st != CS::STOPPING) { ask_stop(*m, true); n++; }
        LOG.line("PORT", c.name + ": its control port held by another program (exit 4); a new one at its next start" +
                 (n ? "; " + std::to_string(n) + " member(s) started again with it once the node is up (rare)" : string()));
    } else {
        LOG.line("PORT", c.name + ": exit 4 with no line that names a port; no port drawn again");
    }
}

// mt-node's check (ctl-status: auth, status, an answer within 2 s) and its stop (quit after auth) are the supervisor's
// own (dn_engine.cpp: supervise, ask_stop), on threads of their own so it never waits on the node

// ---- section 52, part 2: the members' look, their guard, their door, what they say
// with the offer's look (g_mu held): a member a run held whole; a run gone, its member stopped and dropped (MB-E1, MB-E2)
static void members_look() {
    if (g_stop || !g_profile.is_obj()) return;
    std::vector<HeldRun> runs;
    bool kept = members_kept();   // section 56 (LA-E1): else members for asking alone, on the asking model's runs
    if (kept) runs = members_runs();
    else if (members_can()) {
        string am = ask_members_model();
        if (!am.empty()) for (auto& r : members_runs()) if (r.model == am) runs.push_back(r);
    }
    bool changed = false;
    std::set<string> bad;   // section 66 (RM-E2): runs model.check dropped for a bad file
    { std::lock_guard<std::mutex> l(g_runs_mu); bad = g_runs_bad; }
    uint64_t now = mono_ms();
    for (auto& cp : g_children) {
        Child& c = *cp;
        if (c.role_name != "member" || c.retire) continue;
        bool there = false;
        for (auto& r : runs) if (r.key == c.run.key) there = true;
        if (there) {
            if (c.leaving) { c.leaving = false; changed = true; LOG.line("MEMBER", c.name + ": its run is to be served again: its leaving ended, its places back (section 66)"); }
            if (c.for_ask == kept) {   // sharing turned on or off while it runs: kept, or for asking, without a restart
                c.for_ask = !kept;
                LOG.line("MEMBER", c.name + (kept ? ": kept now (sharing on)" : ": for this computer's asking now (section 56)"));
            }
            continue;
        }
        bool urgent = c.hold || bad.count(c.run.key) > 0;   // RM-E2: model.remove, a bad file: at once
        bool open = c.proc.running() && c.st != CS::STOPPING && c.mev.flag("ready", false) && c.mev.num("sessions", 0) > 0;   // RM-E1: ready with sessions, whatever the door's check says yet
        string why = c.for_ask ? ": not asked for 600 s (section 56)" : ": its run is not to be served now";
        if (!urgent && open && !c.leaving) {   // RM-E1: its places 0 by notice, stopped at its sessions' end or the notice's + 1 s
            c.leaving = true; c.leave_end = now + scaled(121); changed = true;
            LOG.line("MEMBER", c.name + why + ": its places 0 by notice; stopped once its sessions end, 121 s at most (section 66)");
            continue;
        }
        if (!urgent && open && now < c.leave_end) continue;   // RM-I1
        if (c.leaving) why = urgent ? ": stopped at once (its file bad or removed: section 66, RM-E2)" : !c.proc.running() ? ": it ended while leaving" : now >= c.leave_end ? ": the notice ended" : ": its sessions ended";
        c.retire = true; changed = true;
        LOG.line("MEMBER", c.name + why + "; stopped");
        if (c.proc.running() && c.st != CS::STOPPING) ask_stop(c, false);
    }
    if (!bad.empty()) {   // a bad run's key is kept until no member of it is left
        std::lock_guard<std::mutex> l(g_runs_mu);
        for (auto& k : bad) {
            bool left = false;
            for (auto& cp : g_children) if (cp->role_name == "member" && !cp->retire && cp->run.key == k) left = true;
            if (!left) g_runs_bad.erase(k);
        }
    }
    {   // section 146.2: a member started before this computer had an owner has no MT_BLOCK_OWN_KEYS, and mt-block reads
        // the variable once: started again by CK-E3's way when the owner comes
        const bool owned = !own_keys_value().empty();
        for (auto& cp : g_children) {
            Child& c = *cp;
            if (c.role_name != "member" || c.retire || c.card_restart || c.own_keys || !owned) continue;
            if (!c.proc.running() || c.st == CS::STOPPING) continue;   // its next start takes it anyway
            c.card_restart = true; c.card_why = "its owner's keys file (section 146)";
        }
    }
    for (auto& cp : g_children) {   // section 67 (CK-E3): started again with the switch's values, once no answer of its model is written
        Child& c = *cp;
        if (c.role_name != "member" || !c.card_restart || c.retire) continue;
        if (!c.proc.running() || c.st == CS::STOPPING) { c.card_restart = false; continue; }   // its next start takes them anyway
        if (ask_model_answering(c.run.model)) continue;
        c.card_restart = false;
        LOG.line("MEMBER", c.name + ": started again for " + c.card_why + " (section 67)");
        c.card_why = "the owner's graphics card switch";
        ask_stop(c, true);
    }
    places_look();    // section 66 (PL-E2)
    paging_look();    // PW-E1
    units_look();     // section 72 (UT-E1)
    wants_look();     // CS-E2, CS-E3
    blockid_look();   // section 70 (LK-E5)
    disk_look();      // LK-E6
    advice_look();    // LK-E7
    for (auto& r : runs) {
        bool have = false;
        for (auto& cp : g_children) if (cp->role_name == "member" && !cp->retire && cp->run.key == r.key) have = true;
        if (have) continue;
        Child* c = profile_child("member");
        if (!c) break;
        c->run = r;
        c->for_ask = !kept;
        c->name = "member-" + r.model.substr(0, 8) + "-" + std::to_string(r.a) + "-" + std::to_string(r.b);
        c->start_s = std::max(c->start_s, 30.0 + 2.0 * r.mb / start_rate());   // section 68 (SR-E3): this computer's own starts, else 100 MB/s
        changed = true;
        LOG.line("MEMBER", c->name + ": a run held, layers " + std::to_string(r.first) + " to " + std::to_string(r.end - 1) + ", " +
                 std::to_string((long long)r.mb) + " MB; its check waits " + std::to_string((int)c->start_s) + " s (" + start_rate_said() + ")" +
                 (kept ? "" : "; for this computer's asking (section 56)"));
    }
    if (changed) children_changed();
    Child* n = node_child();   // MB-E4, part 2d: the doors given by `open-ports` on its control port (link-spec 15)
    if (g_ports_ask.valid() && g_ports_ask.wait_for(std::chrono::seconds(0)) == std::future_status::ready) {
        string got = g_ports_ask.get();
        size_t e = got.find_first_of("\r\n"); if (e != string::npos) got.resize(e);
        if (got.rfind("ok ", 0) == 0) {
            g_node_ports = g_ports_asked;
            LOG.line("MEMBER", "mt-node took the members' doors (" + (g_ports_asked.empty() ? string("none") : g_ports_asked) + "): " + got);
        } else if (n && n->proc.running() && (n->st == CS::UP || n->st == CS::STARTING)) {
            LOG.line("MEMBER", "mt-node did not take the members' doors (" + (got.empty() ? string("no answer") : got) + "); started again with them");
            ask_stop(*n, true);
        }
    }
    string ports = members_open_ports();
    if (!g_ports_ask.valid() && n && n->st == CS::UP && n->proc.running() && ports != g_node_ports) {
        g_ports_asked = ports;
        string host = n->check_host, tok = n->ctl_token, line = "open-ports " + (ports.empty() ? string("-") : ports);
        int port = n->check_port;
        g_ports_ask = std::async(std::launch::async, [host, port, tok, line] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\n" + line + "\n", got, 2000); return got; });
    }
}
// before each start: after its node (MB-E3), then the guard (7.3, MB-E1)
static bool member_may_start(Child& c) {
    uint64_t now = mono_ms();
    if (now < c.guard_next) return false;
    if (!dnos::exists(c.run.file)) {
        if (!c.file_said) LOG.line("MEMBER", c.name + ": its run's file is not there; not started");
        c.file_said = true; c.guard_next = now + scaled(30); c.st = CS::WAITING;
        return false;
    }
    c.file_said = false;
    Child* n = node_child();
    if (n && (n->st == CS::WAITING || n->st == CS::STARTING || n->st == CS::BACKOFF || n->st == CS::REFUSED || n->st == CS::STOPPING)) return false;
    if (!c.asked_at)   // section 70 (LK-E7): a member asked of by another computer goes first; none takes its room meanwhile
        for (auto& cp : g_children) if (cp.get() != &c && cp->role_name == "member" && !cp->retire && cp->asked_at && !cp->proc.running() && now - cp->asked_at < scaled(120)) { c.st = CS::WAITING; c.guard_next = now + scaled(5); return false; }
    PlanRoom room = plan_room();
    double margin = g_profile.num("guard_margin_mb", 1024);
    bool card = room.card_free_mb >= 0 && room.card_free_mb - 1024.0 >= c.run.mem_mb;
    bool ram = room.ram_free_mb - margin >= c.run.mem_mb;
    if (!card && !ram) {
        if (!c.guard_said)
            LOG.line("GUARD", c.name + ": needs about " + std::to_string((long long)c.run.mem_mb) + " MB; the card has " +
                     (room.card_free_mb < 0 ? string("none") : std::to_string((long long)room.card_free_mb) + " MB free less 1024") + ", the memory " +
                     std::to_string((long long)room.ram_free_mb) + " MB free less " + std::to_string((long long)margin) + ": not started now");
        c.guard_said = true; c.guard_next = now + scaled(30); c.st = CS::WAITING;
        return false;
    }
    if (c.guard_said) LOG.line("GUARD", c.name + ": the room is there now");
    c.guard_said = false; c.guard_next = 0;
    if (c.asked_at) {   // section 70 (LK-E7): loaded on another computer's ask
        LOG.line("ASKED", "layers " + std::to_string(c.run.first) + "-" + std::to_string(c.run.end - 1) + " loaded for another computer's ask (member-offer-spec 17)");
        c.asked_at = 0; c.ask_loaded_at = now; c.ask_wait_said = false;
    }
    c.ngl = card ? 99 : 0;   // F40: the card when the planner's rule puts the run there
    return true;
}
// its exit 4 (block-layer-spec 8i): the door is the only port the engine names; a new one, kept; the node gets it at its look
static void member_door_held(Child& c) {
    int old = g_member_ports.count(c.run.key) ? g_member_ports[c.run.key] : 0, n = 0;
    for (int i = 0; i < 20 && (!n || n == old || member_port_kept(n) || n == g_store_port.load()); i++) n = dnos::free_loopback_port();
    if (!n || n == old || member_port_kept(n) || n == g_store_port.load()) { LOG.line("PORT", c.name + ": its door held (exit 4); no other free port now"); return; }
    g_member_ports[c.run.key] = n;
    save_state(false);
    LOG.line("PORT", c.name + ": its door " + std::to_string(old) + " held by another program (exit 4); " + std::to_string(n) + " drawn, kept");
}
static J member_obj(const Child& c) {          // state.get's children entry of a member (MB-E5): counts and states only
    J o = J::obj();
    o.set("model", c.run.name); o.set("model_id", c.run.model);   // section 53: the window's model menu and its chain
    o.set("for_ask", c.for_ask);                                  // section 56: for this computer's asking, not kept
    J r = J::arr(); r.push((double)c.run.a); r.push((double)c.run.b); o.set("run", r);
    o.set("first", (double)c.run.first); o.set("last", (double)(c.run.end - 1));
    o.set("ready", c.mev.flag("ready", false));
    o.set("places", c.mev.num("places", 0)); o.set("state", c.mev.get("state") ? *c.mev.get("state") : J());
    o.set("sessions", c.mev.num("sessions", 0)); o.set("used", c.mev.num("used", 0));
    for (auto k : {"paging", "give_way", "keep_warm", "public"}) o.set(k, c.mev.get(k) ? *c.mev.get(k) : J());
    o.set("stop_now", c.mev.flag("stop_now", false));
    o.set("waits_for_room", c.guard_said);
    o.set("place_mb", c.place_mb > 0 ? J(c.place_mb) : J());   // section 66: its own measure (null until said)
    o.set("on_disk", member_on_disk(c));   // section 70 (LK-E3): kept on disk by the owner's choice, not waiting for memory
    o.set("target", (double)member_entry(c)); o.set("leaving", c.leaving);
    return o;
}
static void members_share(J& n) {              // 7.5: working, since, role and sessions, from what the members say
    double since = 0; string role; std::vector<std::pair<string, double>> by;
    bool working = false;
    for (auto& cp : g_children) {
        const Child& c = *cp;
        if (c.role_name != "member" || c.retire || c.for_ask || c.st != CS::UP || !c.mev.flag("ready", false)) continue;   // section 56: the kept ones
        if (!c.mev.flag("stop_now", false)) working = true;
        double at = c.mev.num("ready_unix", 0);
        if (since == 0 || at < since) since = at;
        if (role.empty()) { role = c.mev.str("state", "committed"); for (auto& ch : role) ch = (char)toupper((unsigned char)ch); }
        double k = c.mev.num("sessions", 0);
        if (k <= 0) continue;
        bool put = false;
        for (auto& b : by) if (b.first == c.run.name) { b.second += k; put = true; }
        if (!put) by.push_back({c.run.name, k});
    }
    n.set("working", working);
    n.set("since", since > 0 ? J(std::floor(since)) : J());
    n.set("role", role.empty() ? J() : J(role));
    J ss = J::arr();
    for (auto& b : by) { J x = J::obj(); x.set("model", b.first); x.set("n", b.second); ss.push(x); }
    n.set("sessions", ss);
}
static bool members_any() { for (auto& c : g_children) if (c->role_name == "member" && !c->retire) return true; return false; }
static bool members_guarded() { for (auto& c : g_children) if (c->role_name == "member" && !c->retire && c->guard_said && !member_on_disk(*c)) return true; return false; }

// ---- section 66, the rest: the reckoning (PL-E1, PL-E2), the paging watch (PW-E1), the offer's entries; g_mu held
static string mb_text(double v) { return std::to_string((long long)std::llround(v)); }
// each memory's room shared equally by its measured members: R = free less the margin, their places' MB added back, capped by
// the owner's ceiling less their weights; n = min(8, floor(R / k / m)). raises_only: the 10-minute look (PL-I2)
static void places_reckon(bool raises_only) {
    PlanRoom room = plan_room();
    J sh = share_obj();
    double margin = g_profile.num("guard_margin_mb", 1024);
    for (int card = 0; card < 2; card++) {
        std::vector<Child*> ms; double held = 0, weights = 0;
        for (auto& cp : g_children) {
            Child& c = *cp;
            if (!member_live(c) || c.leaving || (c.ngl == 99) != (card == 1)) continue;
            weights += c.run.mem_mb;
            if (c.place_mb > 0) { ms.push_back(&c); held += c.mev.num("places", 0) * c.place_mb; }
        }
        if (ms.empty()) continue;
        double free_ = card ? std::max(0.0, room.card_free_mb) : room.ram_free_mb;
        double R = free_ - (card ? 1024.0 : margin) + held;
        double ceil_ = sh.num(card ? "card_mb" : "ram_mb", 0);
        if (ceil_ > 0) R = std::min(R, ceil_ - weights);
        double share = R / (double)ms.size();
        for (Child* c : ms) {
            int n = share <= 0 ? 0 : (int)std::min(8.0, std::floor(share / c->place_mb));
            if (n == c->target || (raises_only && n < c->target)) continue;
            LOG.line("PLACES", c->name + ": " + std::to_string(c->target) + " -> " + std::to_string(n) + " places (its share of " + mb_text(R) + " MB " +
                     (card ? "on the card" : "in memory") + " among " + std::to_string(ms.size()) + ", " + mb_text(c->place_mb) + " MB a place" +
                     (raises_only ? "; the 10-minute look" : "") + "; section 66)");
            c->target = n;
        }
    }
}
// PL-E2: at once at a change of the measured members, their memories or the owner's ceilings; raises only every 10 minutes
static string g_pl_sig;
static uint64_t g_pl_next = 0;
static void places_look() {
    uint64_t now = mono_ms();
    J sh = share_obj();
    string sig = mb_text(sh.num("card_mb", 0)) + "/" + mb_text(sh.num("ram_mb", 0));
    for (auto& cp : g_children) if (member_live(*cp) && !cp->leaving) sig += "|" + cp->run.key + ":" + std::to_string(cp->ngl) + ":" + mb_text(cp->place_mb * 1000);
    if (sig != g_pl_sig) { g_pl_sig = sig; places_reckon(false); g_pl_next = now + scaled(600); }
    else if (now >= g_pl_next) { places_reckon(true); g_pl_next = now + scaled(600); }
}
// PW-E1: the pages the system writes out a second, every 2 s; PAGING at 100 or more twice in a row: the member whose places hold
// the most MB gives one back, once every 10 s at most (PW-I1); 10 quiet minutes forget the cuts (the targets reckoned again)
static uint64_t g_pw_next = 0, g_pw_cut_next = 0, g_pw_quiet = 0;
static int g_pw_high = 0;
static bool g_pw_on = false, g_pw_said = false;
static string g_pw_fake; static size_t g_pw_fake_n = 0;
static double pages_reading() {
    double r = dnos::pages_out_per_s();
    if (g_test && !g_fake_sensors.empty()) {   // a test's readings (--fake-sensors): `pages_out_s` a number, null (unreadable), or a
        string t; J f;                         // list read one item a reading from the file's change on, its last kept
        if (read_file(g_fake_sensors, t) && dn::parse(t, f) && f.is_obj()) if (const J* p = f.get("pages_out_s")) {
            if (t != g_pw_fake) { g_pw_fake = t; g_pw_fake_n = 0; }
            if (p->is_num()) r = p->n;
            else if (p->is_null()) r = -1;
            else if (p->is_arr() && !p->a.empty()) { const J& x = p->a[std::min(g_pw_fake_n, p->a.size() - 1)]; r = x.is_num() ? x.n : -1; g_pw_fake_n++; }
        }
    }
    return r;
}
static bool paging_cuts() { for (auto& c : g_children) if (c->role_name == "member" && !c->retire && c->cut > 0) return true; return false; }
static void paging_look() {
    uint64_t now = mono_ms();
    if (now < g_pw_next) return;
    g_pw_next = now + scaled(2);
    bool any = false;
    for (auto& cp : g_children) if (member_live(*cp)) any = true;
    if (!any) { g_pw_high = 0; g_pw_on = false; return; }   // no member: nothing to give back
    double r = pages_reading();
    if (r < 0) {
        if (!g_pw_said) LOG.line("PAGING", "the system's count of pages written out cannot be read: the members' own watches alone (section 66)");
        g_pw_said = true; g_pw_high = 0; g_pw_on = false;
        return;
    }
    g_pw_said = false;
    g_pw_high = r >= 100 ? g_pw_high + 1 : 0;
    if (g_pw_high >= 2) {
        g_pw_quiet = 0;
        if (!g_pw_on) LOG.line("PAGING", "the system writes " + mb_text(r) + " pages a second out: places given back one at a time (section 66, PW-E1)");
        g_pw_on = true;
        if (now < g_pw_cut_next) return;
        Child* pick = nullptr; double best = -1; bool best_m = false;
        for (auto& cp : g_children) {
            Child& c = *cp;
            if (!member_live(c) || c.leaving || member_entry(c) <= 0) continue;
            bool has_m = c.place_mb > 0;
            double v = has_m ? member_entry(c) * c.place_mb : member_entry(c);
            if (!pick || (has_m && !best_m) || (has_m == best_m && v > best)) { pick = &c; best = v; best_m = has_m; }
        }
        if (!pick) return;
        pick->cut++; g_pw_cut_next = now + scaled(10);
        LOG.line("PAGING", pick->name + ": one place given back (" + std::to_string(member_entry(*pick) + 1) + " -> " + std::to_string(member_entry(*pick)) + "; section 66, PW-E1)");
        return;
    }
    if (g_pw_on) { g_pw_on = false; g_pw_quiet = now; LOG.line("PAGING", "the system no longer pages; the places come back after 10 quiet minutes (section 66)"); }
    if (g_pw_quiet && now - g_pw_quiet >= scaled(600)) {
        g_pw_quiet = 0;
        bool cut = false;
        for (auto& cp : g_children) if (cp->role_name == "member" && cp->cut > 0) { cp->cut = 0; cut = true; }
        if (cut) { LOG.line("PAGING", "ten quiet minutes: the places given back are offered again (section 66)"); g_pl_sig.clear(); }   // PL-E2: reckoned again
    }
}
// PL-E1: one entry a member the engine runs, keyed by its card's name; the smaller of two with one key; a member being stopped 0
static J places_runs_now(bool zero, int& least) {
    J pr = J::obj();
    least = -1;
    for (auto& cp : g_children) {
        const Child& c = *cp;
        if (c.role_name != "member" || (c.retire && !c.proc.running())) continue;
        int n = zero || c.retire ? 0 : member_entry(c);
        string k = member_key(c);
        if (const J* o = pr.get(k)) n = std::min(n, (int)o->n);
        pr.set(k, (double)n);
    }
    for (auto& kv : pr.o) least = least < 0 ? (int)kv.second.n : std::min(least, (int)kv.second.n);
    return pr;
}

// section 67 (CK-E3): the owner's card switch changed: each running member started again once no answer of its model is written,
// the heads that wait closed and the others when they wait, the known needs forgotten (CK-E5, CK-I4)
static void card_switch_changed(bool on) {
    int n = 0;
    for (auto& cp : g_children) {
        Child& c = *cp;
        if (c.role_name == "member" && !c.retire && c.proc.running() && c.st != CS::STOPPING) { c.card_restart = true; n++; }
    }
    int m = ask_card_changed();
    LOG.line("CARD", string("the owner's graphics card ") + (on ? "used" : "off") + ": " + std::to_string(n) + " member(s) started again, " +
             std::to_string(m) + " head(s) closed (section 67)");
    card_switch(on);   // 97.5a: the card's set stopped, or looked at again (check.inc)
}
// 97.5a: the card's set put in place: each running member started again once no answer of its model is written (the
// CK-E3 path above; CS-I4: never mid-answer); g_mu held. The members started again
static int card_restart_members() {
    int n = 0;
    for (auto& cp : g_children) {
        Child& c = *cp;
        if (c.role_name == "member" && !c.retire && c.proc.running() && c.st != CS::STOPPING) { c.card_restart = true; c.card_why = "the card's set in place (97.5a)"; n++; }
    }
    return n;
}

// ---- section 70, round P56: a run's identity (LK-E5), D/disk.txt (LK-E6), the load on another computer's ask (LK-E7); g_mu held
// LK-E5: mt-block's one-shot `block-id FILE FIRST END` (the network's BI-R1, block-layer-spec 8k) with the member role's
// environment, run once a held run, one at a time, off g_mu; its line `BLOCKID <32 hex> <first> <last> <width>` kept by the run's
// key. Without it (an older mt-block, or a refusal) the card its member wrote when it last ran gives field 6. Unknown: never listed
static std::future<std::pair<string, string>> g_bid_job;   // (run key, the id or "!" and why)
static std::set<string> g_bid_failed;                      // said once a run; its card read instead
static std::pair<string, string> blockid_run(string key, std::vector<string> cmd, std::vector<string> env, Path log) {
    dnos::Proc p; std::unique_ptr<dnos::Pipe> out; dnos::ProcIo io; io.env = &env; io.out = &out; string why;
    if (!p.start(cmd, dnos::to_utf8(g_bin), log, why, io)) return {key, "!its start was refused: " + why};   // section 78 (D-K4)
    string got; char b[512]; size_t k = 0;
    while (out && out->read(b, sizeof b, k) && k) { got.append(b, k); if (got.size() > 65536) break; }
    int code = -1;
    for (int i = 0; i < 600 && !p.ended(code); i++) std::this_thread::sleep_for(std::chrono::milliseconds(100));
    if (p.running()) { p.kill(); return {key, "!no end in 60 s"}; }
    size_t i = got.find("BLOCKID ");
    if (code != 0 || i == string::npos) return {key, "!exit " + std::to_string(code)};
    string l = got.substr(i + 8); size_t e = l.find_first_of("\r\n"); if (e != string::npos) l.resize(e);
    char hx[40] = {0}; int f = -1, la = -1; unsigned long w = 0;
    if (sscanf(l.c_str(), "%32s %d %d %lu", hx, &f, &la, &w) != 4 || strlen(hx) != 32) return {key, "!its line is not BLOCKID's form"};
    for (char ch : string(hx)) if (!isxdigit((unsigned char)ch)) return {key, "!its line is not BLOCKID's form"};
    return {key, string(hx) + " " + std::to_string(f) + " " + std::to_string(la) + " " + std::to_string(w)};
}
static string card_block_id(const HeldRun& r) {   // the card a member of this run wrote when it last ran: its field 6, or ""
    string w;
    Path f = dnos::join(dnos::join(dnos::join(P.data, DN_T("D")), DN_T("own")), W(std::to_string(r.first) + "-" + std::to_string(r.end - 1) + ".card"));
    if (!dnos::read_file(f, w)) return "";
    mtcard::Card c;
    if (!mtcard::parse(w, c).empty() || !c.f.count(mtcard::F_BLOCK) || c.f[mtcard::F_BLOCK].size() != 24) return "";
    const string& b = c.f[mtcard::F_BLOCK];
    return hex((const unsigned char*)b.data(), 16) + " " + std::to_string((int)mtcard::get(b, 16, 2)) + " " + std::to_string((int)mtcard::get(b, 18, 2)) + " " +
           std::to_string((unsigned long)mtcard::get(b, 20, 4));
}
static void blockid_look() {
    if (!g_profile.is_obj()) return;
    std::vector<HeldRun> runs = members_runs();
    bool gone = false;   // a run no longer held: its identity forgotten
    for (auto it = g_block_ids.begin(); it != g_block_ids.end();) {
        bool held = false; for (auto& r : runs) if (r.key == it->first) held = true;
        if (held) ++it; else { it = g_block_ids.erase(it); gone = true; }
    }
    if (gone) save_state(false);
    if (g_bid_job.valid()) {
        if (g_bid_job.wait_for(std::chrono::seconds(0)) != std::future_status::ready) return;
        std::pair<string, string> r = g_bid_job.get();
        if (!r.second.empty() && r.second[0] != '!') { g_block_ids[r.first] = r.second; save_state(false); LOG.line("BLOCKID", "a run's identity read by mt-block (section 70)"); }
        else {
            g_bid_failed.insert(r.first);
            LOG.line("BLOCKID", "a run's identity not read by mt-block (" + r.second.substr(1, 80) + "): its member's card is read instead (section 70)");
        }
    }
    const J* role = profile_role("member");
    if (!role) return;
    for (auto& r : runs) {
        if (g_block_ids.count(r.key)) continue;
        if (g_bid_failed.count(r.key)) {   // the card's field 6, once a member of it has run
            string id = card_block_id(r);
            if (!id.empty()) { g_block_ids[r.key] = id; save_state(false); LOG.line("BLOCKID", "a run's identity read from its member's card (section 70)"); }
            continue;
        }
        if (!dnos::exists(r.file)) continue;
        std::map<string, string> v;   // the member role's values for this run, its door none (a one-shot opens no port)
        v["data"] = U(P.data); v["bin"] = U(g_bin); v["files"] = U(dnos::release_files(g_bin)); v["logs"] = U(P.logs); v["friends_file"] = U(friends_path());
        v["ctl"] = ""; v["ctl_token_file"] = ""; v["port"] = "0"; v["part_file"] = U(r.file);
        v["first"] = std::to_string(r.first); v["end"] = std::to_string(r.end); v["last"] = std::to_string(r.end - 1);
        v["part_layers"] = v["first"] + ":" + v["end"]; v["ngl"] = "0"; v["card_out"] = ""; v["cpu_only"] = g_use_card.load() ? "" : "1";
        v["local_cards"] = "";   // section 81.1: a one-shot writes no card
        std::vector<string> cmd = rp_cmd(*role, v), env = rp_env(*role, v);
        size_t at = 1; while (at < cmd.size() && cmd[at] != "member") at++;   // the role's argv up to its subcommand (a test's script before it)
        if (at >= cmd.size()) { g_bid_failed.insert(r.key); continue; }
        cmd.resize(at);
        cmd.push_back("block-id"); cmd.push_back(v["part_file"]); cmd.push_back(v["first"]); cmd.push_back(v["end"]);
        g_bid_job = std::async(std::launch::async, blockid_run, r.key, cmd, env, dnos::join(P.logs, W("block-id-" + day_now() + ".log")));
        return;   // one at a time
    }
}
// LK-E6: D/disk.txt, the program's list of its runs on disk (directory-spec 15.1): `MODELHEX FIRST LAST WIDTH LOAD_S`, at most 8
static string g_disk_written = "?";
static void disk_look() {
    if (!g_profile.is_obj()) return;
    string body;
    if (share_obj().num("load_on_ask", 0) >= 1) {
        int n = 0;
        for (auto& cp : g_children) {
            const Child& c = *cp;
            if (n >= 8 || !member_on_disk(c)) continue;
            auto it = g_block_ids.find(c.run.key);
            if (it == g_block_ids.end()) continue;   // DSK-I3: only what mt-block identified
            double s = g_start_rates.empty() ? 65535 : std::min(65534.0, std::ceil(c.run.mb / start_rate()));
            body += it->second + " " + std::to_string((long long)s) + "\n"; n++;
        }
    }
    if (body == g_disk_written) return;
    Path d = dnos::join(P.data, DN_T("D"));
    dnos::make_dir(d);
    if (write_atomic(dnos::join(d, DN_T("disk.txt")), body)) {
        g_disk_written = body;
        LOG.line("DISK", std::to_string(std::count(body.begin(), body.end(), '\n')) + " run(s) on disk listed for another computer's ask (section 70)");
    }
}
// LK-E7: mt-node's D/advice.json's `asked` list (directory-spec 15.3), read every 2 s; an entry acted on only when its own
// load_on_ask and the owner's are 1, its `until` has not passed and its part is a run on disk here. With room, the member starts
// (member_may_start: it goes first); without, a loaded member with no session gives its room (stopped, then waiting on disk), never
// one serving, nor this computer's asking's, nor one loaded on an ask in the last 10 minutes (LK-I2, LK-I4)
static uint64_t g_adv_next = 0;
static bool g_adv_said = false;
static bool member_room(const Child& c) {
    PlanRoom room = plan_room();
    double margin = g_profile.num("guard_margin_mb", 1024);
    return (room.card_free_mb >= 0 && room.card_free_mb - 1024.0 >= c.run.mem_mb) || room.ram_free_mb - margin >= c.run.mem_mb;
}
static void advice_look() {
    uint64_t now = mono_ms();
    if (now < g_adv_next) return;
    g_adv_next = now + scaled(2);
    if (!g_profile.is_obj()) return;
    bool lk = share_obj().num("load_on_ask", 0) >= 1;
    for (auto& cp : g_children) {   // its end: a run loaded on an ask that served no one for 10 minutes gives its room back
        Child& c = *cp;
        if (!c.ask_loaded_at || !member_live(c) || c.mev.num("sessions", 0) > 0) continue;
        uint64_t last = std::max(c.ask_loaded_at, c.last_session_at);
        bool waits = false; for (auto& o : g_children) if (o.get() != &c && member_on_disk(*o)) waits = true;
        if (now - last >= scaled(600) && waits) {
            LOG.line("ASKED", "layers " + std::to_string(c.run.first) + "-" + std::to_string(c.run.end - 1) + " served no one for 10 minutes: back on disk (section 70)");
            c.ask_loaded_at = 0;
            ask_stop(c, true);
        }
    }
    if (!lk) return;   // LK-I1
    string t; J a;
    if (!read_file(dnos::join(dnos::join(P.data, DN_T("D")), DN_T("advice.json")), t)) return;
    if (!dn::parse(t, a) || !a.is_obj()) { if (!g_adv_said) LOG.line("ASKED", "advice.json is not JSON: no ask acted on (section 70)"); g_adv_said = true; return; }
    g_adv_said = false;
    const J* asked = a.get("asked");
    if (!asked || !asked->is_arr()) return;
    double nowu = unix_now();
    for (auto& x : asked->a) {
        if (!x.is_obj() || x.num("load_on_ask", 0) < 1 || x.num("until", 0) < nowu) continue;
        string id = x.str("model") + " " + std::to_string((long long)x.num("first", -1)) + " " + std::to_string((long long)x.num("last", -1)) + " " +
                    std::to_string((long long)x.num("width", -1));
        for (auto& cp : g_children) {
            Child& c = *cp;
            if (!member_on_disk(c) || c.proc.running()) continue;
            auto it = g_block_ids.find(c.run.key);
            if (it == g_block_ids.end() || it->second != id) continue;
            if (!c.asked_at) LOG.line("ASKED", "layers " + std::to_string(c.run.first) + "-" + std::to_string(c.run.end - 1) + " asked by another computer: to be loaded (section 70)");
            c.asked_at = now; c.guard_next = 0;
            if (member_room(c)) continue;   // its guard passes at its next look
            if (c.gave_at && now - c.gave_at < scaled(30)) continue;   // a room asked already: its giver is going
            Child* give = nullptr;
            for (auto& gp : g_children) {
                Child& g = *gp;
                if (&g == &c || !member_live(g) || g.for_ask || g.leaving || g.mev.num("sessions", 0) > 0) continue;
                if (g.ask_loaded_at && now - g.ask_loaded_at < scaled(600)) continue;   // LK-I4
                if (!give || g.started < give->started) give = &g;
            }
            if (give) {
                LOG.line("ASKED", give->name + ": no session, loaded longest: it gives its room for layers " + std::to_string(c.run.first) + "-" +
                         std::to_string(c.run.end - 1) + " (section 70)");
                c.gave_at = now; give->ask_loaded_at = 0;
                ask_stop(*give, true);
            } else if (!c.ask_wait_said) {
                LOG.line("ASKED", "layers " + std::to_string(c.run.first) + "-" + std::to_string(c.run.end - 1) + ": no member can give way; the ask waits (section 70)");
                c.ask_wait_said = true;
            }
        }
    }
}

// ---- section 72 (UT-E1): D/units.txt, one line a model held here whose units are a template's: `MODELHEX U S0 L`
static string g_units_written = "?";
static std::set<string> g_units_said;
static void units_look() {
    if (!g_profile.is_obj()) return;
    std::map<string, string> lines;
    for (auto& r : members_runs()) {
        if (lines.count(r.model)) continue;
        if (r.u <= 0 || r.k <= 0 || r.s0 >= r.last) {
            if (!g_units_said.count(r.model)) LOG.line("UNITS", "a model's units are not a template's form: no line in units.txt (section 72)");
            g_units_said.insert(r.model);
            continue;
        }
        string mh = r.model.substr(0, 32); for (auto& ch : mh) ch = (char)tolower((unsigned char)ch);
        lines[r.model] = mh + " " + std::to_string(r.u) + " " + std::to_string(r.s0) + " " + std::to_string(r.last) + "\n";
    }
    // section 79 (CC): a model this computer holds no run of, its head's file here: its line from the catalogue's template, so the
    // head's own slices (cuts choose) and the node's wants of its units have the template (block-layer-spec 7z; directory-spec 14.1)
    std::map<string, RunTmpl> tm;
    { std::lock_guard<std::mutex> l(g_runs_mu); tm = g_tmpls; }
    for (auto& kv : tm) {
        const RunTmpl& t = kv.second;
        if (lines.count(kv.first) || g_units_said.count(kv.first) || kv.first.size() < 32 || !dnos::exists(md_head_file(kv.first))) continue;
        if (t.u <= 0 || t.k <= 0 || t.s0 >= t.last) {
            LOG.line("UNITS", "a model's units are not a template's form: no line in units.txt (section 72)");
            g_units_said.insert(kv.first);
            continue;
        }
        string mh = kv.first.substr(0, 32); for (auto& ch : mh) ch = (char)tolower((unsigned char)ch);
        lines[kv.first] = mh + " " + std::to_string(t.u) + " " + std::to_string(t.s0) + " " + std::to_string(t.last) + "\n";
    }
    string body; for (auto& kv : lines) body += kv.second;
    if (body == g_units_written) return;
    Path d = dnos::join(P.data, DN_T("D")); dnos::make_dir(d);
    if (write_atomic(dnos::join(d, DN_T("units.txt")), body)) { g_units_written = body; LOG.line("UNITS", std::to_string(lines.size()) + " model(s) in units.txt (section 72)"); }
}

// ---- section 72 (CS-E2, CS-E3): the node's wants, the engine their one writer. The wanted set: the blocks kept by model for the
// asking model and for a model quoted in the last 600 s; each sent as `dir want`, dropped by `dir drop` when it leaves the set; sent
// again after a node's start; at most 16. One control exchange at a time, off the lock
static std::set<string> g_wants_sent;          // "HEX FIRST LAST" the node took
static std::map<string, uint64_t> g_want_quoted;   // a model quoted, until when its blocks are wanted
static std::set<string> g_wants_said;
static uint64_t g_wants_node_started = 0;
static std::future<std::pair<string, string>> g_wants_ask;   // (the line sent, the answer)
static void wants_look() {
    Child* n = node_child();
    if (!n || n->st != CS::UP || !n->proc.running()) return;
    if (n->started != g_wants_node_started) { g_wants_node_started = n->started; g_wants_sent.clear(); }   // a new node holds none
    if (g_wants_ask.valid()) {
        if (g_wants_ask.wait_for(std::chrono::seconds(0)) != std::future_status::ready) return;
        std::pair<string, string> r = g_wants_ask.get();
        string ans = r.second; size_t e = ans.find_first_of("\r\n"); if (e != string::npos) ans.resize(e);
        bool want = r.first.rfind("dir want ", 0) == 0;
        string b = r.first.substr(9);   // "dir want " and "dir drop " alike
        if (ans.rfind("ok", 0) == 0) { if (want) g_wants_sent.insert(b); else g_wants_sent.erase(b); }
        else {
            if (!g_wants_said.count(r.first)) LOG.line("WANT", string(want ? "dir want" : "dir drop") + " of a block answered " + (ans.empty() ? string("nothing") : ans.substr(0, 60)) + " (section 72)");
            g_wants_said.insert(r.first);
            if (want) g_wants_sent.insert(b);   // not asked again in a loop: its block counts as sent (said once)
            else g_wants_sent.erase(b);
        }
        return;
    }
    uint64_t now = mono_ms();
    std::set<string> models;
    string am = ask_members_model(); if (!am.empty()) models.insert(am);
    for (auto it = g_want_quoted.begin(); it != g_want_quoted.end();) { if (now < it->second) { models.insert(it->first); ++it; } else it = g_want_quoted.erase(it); }
    std::vector<string> want;
    for (auto& m : models) for (auto& b : g_want_blocks[m]) if (std::find(want.begin(), want.end(), b) == want.end()) want.push_back(b);
    if (want.size() > 32) { if (!g_wants_said.count("32")) LOG.line("WANT", "more than 32 blocks to want: the rest left out (section 72, CS-I3; 32 the node's bound, section 79)"); g_wants_said.insert("32"); want.resize(32); }
    string line;
    for (auto& b : want) if (!g_wants_sent.count(b)) { line = "dir want " + b; break; }
    if (line.empty()) for (auto& b : g_wants_sent) if (std::find(want.begin(), want.end(), b) == want.end()) { line = "dir drop " + b; break; }
    if (line.empty()) return;
    string host = n->check_host, tok = n->ctl_token; int port = n->check_port;
    g_wants_ask = std::async(std::launch::async, [host, port, tok, line] { string got; dnos::tcp_talk(host, port, "auth " + tok + "\n" + line + "\n", got, 2000); return std::make_pair(line, got); });
}
