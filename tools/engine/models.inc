// Models in the engine (docs/program-spec.md 46; section 8; plan 10a part D): the catalogue from signed model-manifest
// targets, the parts this computer holds in the store, and the jobs that fetch them through fetch.h (P27's downloader).
// Included by dn_engine.cpp after update.inc. Locks: g_md_mu alone, or after g_up_mu (the refresh); g_mu only briefly
// inside it, never the other way (handle() lets g_mu go first).
#include <cmath>
#include "fetch.h"
#include "part.h"      // a run's part file (section 47)

static std::mutex g_md_mu;
static std::condition_variable g_md_cv;
// section 160 (P149): the network's state of a model as this computer's node measures it, "" while it has no fresh line (dn_engine.cpp)
static string net_state_of(const string& model_id, double& last);
static bool net_refuses(bool needs_network, const string& state);   // 160.2 (MS-I3)
// section 161 (P149): the holders of a model's file a dial reached, as `peer` sources (dn_engine.cpp); lo..hi the unit's layers, any: the common or the head's part
static std::vector<dnfetch::Src> store_holders(const string& model_id, int lo, int hi, bool any, const string& sha, const std::atomic<bool>* stop);
// section 169 (P151): a chunk from a dialed holder that passed its hash, told to this computer's node off the download's thread (dn_engine.cpp)
static string net_hash_of(const string& model_id);
static void seed_tell(const string& dev, const string& model, int unit, uint64_t bytes);
static void seed_no_unit();
struct MdUnit { int k = 0, lo = 0, hi = 0; size_t entry = 0; };
struct MdModel {
    string id, name, license_url, target, manifest;   // manifest: the sha256 of its bytes (its file's name)
    double positions = 0;
    bool listed = true;                       // false: held here, no longer in the release
    dnfetch::Manifest man;
    int common = -1;                          // the common entry's index
    int head = -1;                            // section 54: the head's entry (units-spec 8c), -1 none
    double ask_mb = 0;                        // section 78 (AK): the head entry's ask_mb, 0 when absent or not 1..4194304
    string layout;                            // its layout's text
    std::vector<MdUnit> units;                // by k
};
struct MdJob {
    string id, model, state = "FETCHING", why, part, source = "publisher";
    std::vector<int> parts;
    uint64_t done = 0, total = 0, mb = 0, yes_mb = 0;
    double rate = 0;
    std::atomic<bool> stop{false};
    bool pausing = false;
};
static std::map<string, MdModel> g_md_cat;   // by id
static J g_md_held;                           // held.json
static std::vector<std::shared_ptr<MdJob>> g_md_jobs;
static bool g_md_started = false;
static std::set<string> g_md_assembling;   // models whose run is being written (a fetch or a remove waits: busy)

static Path md_dir() { return dnos::join(P.data, DN_T("models")); }
static string md_store() { return U(dnos::join(P.data, DN_T("store"))); }
static Path md_store_file(const string& sha) { return dnos::join(W(md_store()), W(sha.substr(0, 2)), W(sha)); }
static Path md_manifest_file(const string& sha) { return dnos::join(md_dir(), DN_T("manifests"), W(sha + ".json")); }
static Path md_head_file(const string& id) { return dnos::join(P.data, DN_T("parts"), W(id + "-head.gguf")); }   // section 54
static Path md_layout_file(const string& id) { return dnos::join(P.data, DN_T("parts"), W(id + ".layout")); }
// a layout's last line is the first 32 hex of the SHA-256 over the lines before (chain-spec 20.3); its parts are mt-block's
static bool md_layout_ok(const string& text) {
    if (text.empty() || text.size() > 64 * 1024) return false;
    std::vector<string> ls; size_t i = 0;
    while (i < text.size()) { size_t e = text.find('\n', i); if (e == string::npos) e = text.size(); string l = text.substr(i, e - i); if (!l.empty() && l.back() == '\r') l.pop_back(); ls.push_back(l); i = e + 1; }
    if (ls.size() < 3 || ls.size() > 600) return false;
    string body; for (size_t k = 0; k + 1 < ls.size(); k++) body += ls[k] + "\n";
    return ls.back() == "layout " + sha256_hex(body).substr(0, 32);
}
static Path md_run_file(const string& id, int A, int B) {   // section 47: a run's own file
    return dnos::join(P.data, DN_T("parts"), W(id + "-" + std::to_string(A) + "-" + std::to_string(B) + ".gguf"));
}

// ---- a manifest: P27's checks, then the template's own (units-spec 8c)
static bool md_parse(const string& text, MdModel& m, string& why) {
    dnfetch::Opts o; o.test = g_test;
    if (!dnfetch::load_manifest(text, o, m.man, why)) return false;
    J j; dn::parse(text, j);
    const J* fs = j.get("files");
    const J* tmpl0 = nullptr;
    std::map<int, MdUnit> by;
    for (size_t i = 0; i < fs->a.size(); i++) {
        const J* part = fs->a[i].get("part");
        if (!part || !part->is_obj()) { why = "an entry without its part"; return false; }
        const J* tp = part->get("template");
        if (!tp || !tp->is_obj()) { why = "an entry without its template"; return false; }
        if (!tmpl0) tmpl0 = tp; else if (dn::dump(*tp) != dn::dump(*tmpl0)) { why = "entries of different templates"; return false; }
        if (part->num("common", 0) == 1) { if (m.common >= 0) { why = "two common entries"; return false; } m.common = (int)i; continue; }
        if (part->num("head", 0) == 1) {   // section 54: the head's entry, its layout checked (units-spec 8c)
            if (m.head >= 0) { why = "two head entries"; return false; }
            m.head = (int)i; m.layout = part->str("layout");
            { const J* am = part->get("ask_mb");   // section 78: an integer from 1 to 4,194,304, else none
              m.ask_mb = am && am->is_num() && am->n >= 1 && am->n <= 4194304 && am->n == std::floor(am->n) ? am->n : 0; }
            if (!md_layout_ok(m.layout)) { why = "the head entry's layout is not whole"; return false; }
            continue;
        }
        const J* k = part->get("unit");
        if (!k || !k->is_num() || k->n < 0 || k->n > 511 || k->n != (int)k->n) { why = "an entry that is neither common nor a unit"; return false; }
        MdUnit u; u.k = (int)k->n; u.lo = (int)part->num("lo", -1); u.hi = (int)part->num("hi", -1); u.entry = i;
        if (by.count(u.k)) { why = "a unit twice"; return false; }
        by[u.k] = u;
    }
    if (m.common < 0 || !tmpl0) { why = "no common entry"; return false; }
    int K = (int)tmpl0->num("K", -1), s0 = (int)tmpl0->num("s0", -1), L = (int)tmpl0->num("last", -1);
    m.id = tmpl0->str("model");
    if (!dnfetch::hex64(m.id)) { why = "the template's model is not a SHA-256"; return false; }
    if (K < 1 || K > 512 || (int)by.size() != K) { why = "the units are not the template's K"; return false; }
    int at = s0;
    for (int k = 0; k < K; k++) {
        auto it = by.find(k);
        if (it == by.end() || it->second.lo != at || it->second.hi <= it->second.lo) { why = "the units do not tile the template"; return false; }
        at = it->second.hi; m.units.push_back(it->second);
    }
    if (at != L) { why = "the units do not end at the template's last layer"; return false; }
    const J* md = j.get("model");
    m.name = md && md->is_obj() ? md->str("name") : "";
    m.license_url = md && md->is_obj() ? md->str("license_url") : "";
    m.positions = md && md->is_obj() ? md->num("positions", 0) : 0;
    if (m.name.empty()) m.name = m.target.empty() ? m.id.substr(0, 12) : m.target;
    return true;
}
static bool md_load_manifest(const string& sha, MdModel& m, string& why) {
    string t;
    if (!read_file(md_manifest_file(sha), t, 64u << 20)) { why = "its manifest is not on this computer"; return false; }
    if (sha256_hex(t) != sha) { why = "its manifest changed on disk"; return false; }
    m.manifest = sha;
    return md_parse(t, m, why);
}
static void md_write_catalogue() {   // g_md_mu held
    J a = J::arr();
    for (auto& kv : g_md_cat) { J o = J::obj(); o.set("id", kv.first); o.set("target", kv.second.target); o.set("manifest", kv.second.manifest); o.set("listed", kv.second.listed); a.push(o); }
    J c = J::obj(); c.set("v", 1); c.set("models", a);
    write_atomic(dnos::join(md_dir(), DN_T("catalogue.json")), dn::dump(c) + "\n");
}
static J& md_held_of(const string& id) {   // g_md_mu held
    J* ms = const_cast<J*>(g_md_held.get("models"));
    if (!ms->get(id)) { J h = J::obj(); h.set("manifest", ""); h.set("common", false); h.set("units", J::arr()); ms->set(id, h); }
    return *const_cast<J*>(ms->get(id));
}
static bool md_holds(const string& id, int k) {
    const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(id) : nullptr; const J* us = h ? h->get("units") : nullptr;
    if (us) for (auto& x : us->a) if ((int)x.n == k) return true;
    return false;
}
// section 72 (UT-E1): a template's units are all U layers wide from S0, the last one up to L: U, else 0
static int md_units_u(const MdModel& m) {
    if (m.units.empty()) return 0;
    int s0 = m.units[0].lo, L = m.units.back().hi, U = m.units[0].hi - m.units[0].lo;
    if (U <= 0) return 0;
    for (size_t q = 0; q < m.units.size(); q++) if (m.units[q].lo != s0 + (int)q * U || m.units[q].hi != std::min(s0 + (int)(q + 1) * U, L)) return 0;
    return U;
}
// section 79 (CC): every catalogue model's template with a head entry, beside the runs (g_md_mu held; g_runs_mu inside it)
static void md_publish_tmpls() {
    std::map<string, RunTmpl> tm;
    for (auto& kv : g_md_cat) {
        const MdModel& m = kv.second;
        if (m.head < 0 || m.common < 0 || m.units.empty()) continue;
        RunTmpl t; t.k = (int)m.units.size(); t.s0 = m.units[0].lo; t.last = m.units.back().hi; t.u = md_units_u(m); t.positions = m.positions;
        tm[m.id] = t;
    }
    std::lock_guard<std::mutex> l(g_runs_mu);
    g_tmpls.swap(tm);
}
// section 52, part 2: the runs held whole, for the members; g_runs_mu is taken inside g_md_mu, never the other way
static void md_publish_runs() {   // g_md_mu held
    std::vector<HeldRun> out;
    const double MB = 1048576.0;
    if (const J* ms = g_md_held.get("models")) for (auto& kv : ms->o) {
        auto it = g_md_cat.find(kv.first);
        if (it == g_md_cat.end() || kv.second.str("manifest") != it->second.manifest || it->second.common < 0) continue;
        const MdModel& m = it->second;
        if (const J* rs = kv.second.get("runs")) for (auto& r : rs->a) {
            if (!r.is_arr() || r.a.size() < 2) continue;
            int A = (int)r.a[0].n, B = (int)r.a[1].n;
            if (A < 0 || A >= B || B > (int)m.units.size()) continue;
            HeldRun h; h.model = m.id; h.name = m.name; h.a = A; h.b = B;
            h.first = m.units[A].lo; h.end = m.units[B - 1].hi;
            h.file = md_run_file(m.id, A, B);
            h.k = (int)m.units.size(); h.s0 = m.units[0].lo; h.last = m.units.back().hi; h.positions = m.positions;   // part 3
            h.u = md_units_u(m);   // section 72 (UT-E1)
            double mb = m.man.files[m.common].size / MB;
            for (int k = A; k < B; k++) mb += m.man.files[m.units[k].entry].size / MB;
            h.mb = mb; h.mem_mb = mb * 1.10;   // section 48's estimate: a tenth for the member's own buffers (named)
            h.key = h.model + "-" + std::to_string(A) + "-" + std::to_string(B);
            out.push_back(h);
        }
    }
    { std::lock_guard<std::mutex> l(g_runs_mu); g_runs.swap(out); }
    md_publish_tmpls();   // section 79 (CC)
}
static void md_write_held() { write_atomic(dnos::join(md_dir(), DN_T("held.json")), dn::dump(g_md_held) + "\n"); md_publish_runs(); }
static void md_write_jobs() {
    J a = J::arr();
    for (auto& j : g_md_jobs) {
        if (j->state == "DONE" || j->state == "FAILED") continue;
        J o = J::obj(); o.set("id", j->id); o.set("model", j->model); J p = J::arr(); for (int k : j->parts) p.push((double)k); o.set("parts", p);
        o.set("state", j->state == "PAUSED" ? "PAUSED" : j->state == "NEEDS_PEER_YES" ? "NEEDS_PEER_YES" : "FETCHING");
        o.set("yes_mb", (double)j->yes_mb); o.set("mb", (double)j->mb); a.push(o);
    }
    J jj = J::obj(); jj.set("v", 1); jj.set("jobs", a);
    write_atomic(dnos::join(md_dir(), DN_T("jobs.json")), dn::dump(jj) + "\n");
}

// ---- from a refresh of the updates' repository (update.inc, g_up_mu held): every model-manifest target (MD-I1)
static void models_from_release(tuf::Client& c) {
    std::lock_guard<std::mutex> g(g_md_mu);
    dnos::make_dir(md_dir()); dnos::make_dir(dnos::join(md_dir(), DN_T("manifests")));
    std::map<string, MdModel> cat;
    for (auto& kv : c.tg.sg->get("targets")->o) {
        const tuf::V* cu = kv.second.get("custom"); const tuf::V* kind = cu ? cu->get("kind") : nullptr;
        if (!kind || !kind->is(tuf::V::STR) || kind->s != "model-manifest") continue;
        const tuf::V* hs = kv.second.get("hashes"); const tuf::V* h = hs ? hs->get("sha256") : nullptr;
        if (!h || !h->is(tuf::V::STR) || !dnfetch::hex64(h->s)) { LOG.line("MODEL", "a model's target has no sha256: " + kv.first); continue; }
        MdModel m; m.target = kv.first; string why;
        Path file = md_manifest_file(h->s);
        if (!dnos::exists(file)) {
            string bytes; tuf::Err e;
            if (!c.download(kv.first, bytes, e)) { LOG.line("MODEL", "refused (" + e.why + "): " + e.msg); continue; }   // its length and hashes: F1
            if (!write_atomic(file, bytes)) { LOG.line("MODEL", "a manifest could not be kept (the disk)"); continue; }
        }
        if (!md_load_manifest(h->s, m, why)) { LOG.line("MODEL", kv.first + " left out: " + why); continue; }
        LOG.line("MODEL", "in the catalogue: " + m.name + " (" + m.id.substr(0, 12) + "), " + std::to_string(m.units.size()) + " units");
        cat[m.id] = std::move(m);
    }
    for (auto& kv : g_md_cat)   // a model withdrawn by the release stays listed while this computer holds some of it
        if (!cat.count(kv.first) && g_md_held.get("models") && g_md_held.get("models")->get(kv.first)) { MdModel m = kv.second; m.listed = false; cat[kv.first] = std::move(m); }
    g_md_cat = std::move(cat);
    md_write_catalogue();
    md_publish_tmpls();   // section 79 (CC): the templates follow the catalogue (the runs, held.json's writes)
}

// ---- events
static void md_notify(const MdJob& j) {   // g_md_mu held
    J d = J::obj();
    d.set("job", j.id); d.set("model", j.model); d.set("part", j.part.empty() ? J() : (j.part == "common" ? J("common") : J((double)atoi(j.part.c_str()))));
    d.set("state", j.state); d.set("done_mb", (double)(j.done >> 20)); d.set("total_mb", (double)((j.total + (1 << 20) - 1) >> 20));
    d.set("rate_kbit", std::round(j.rate)); d.set("source", j.source);
    if (j.state == "NEEDS_PEER_YES") d.set("mb", (double)j.mb);
    if (!j.why.empty()) d.set("why", j.why);
    std::vector<std::shared_ptr<Client>> cs;
    { std::lock_guard<std::mutex> g(g_mu); cs = g_clients; }
    for (auto& c : cs) {
        std::vector<double> subs;
        { std::lock_guard<std::mutex> g(c->mu); for (auto& s : c->subs) if (s.second == "model") subs.push_back(s.first); }
        for (double s : subs) c->event(s, "model.progress", d);
    }
}

// ---- the worker: one job at a time, never on the work's thread
// section 71 (AR-E2, AR-E3): a model's wanted runs made whose units are held, one at a time, the model busy meanwhile; a run made
// that left the want goes (its member by notice: section 66; its file once free: section 63). l holds g_md_mu, let go to write
static void md_remove_later(const Path& f);
static void md_make_wanted(const string& id, std::unique_lock<std::mutex>& l) {
    auto it = g_md_cat.find(id);
    if (it == g_md_cat.end()) return;
    const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(id) : nullptr;
    if (!h || !h->get("want") || h->str("manifest") != it->second.manifest || !h->flag("common")) return;
    const string name = it->second.name, manifest = it->second.manifest;   // copied: the lock is let go while a run is written
    J want = *h->get("want");
    auto in_want = [&](int A, int B) { for (auto& w : want.a) if ((int)w.a[0].n == A && (int)w.a[1].n == B) return true; return false; };
    if (const J* rs = h->get("runs")) {   // AR-E3
        J left = J::arr(); bool gone = false;
        for (auto& r : rs->a) {
            int A = (int)r.a[0].n, B = (int)r.a[1].n;
            if (in_want(A, B)) { left.push(r); continue; }
            gone = true;
            LOG.line("MODEL", "the run " + std::to_string(A) + ":" + std::to_string(B) + " of " + name + " left its plan: it goes (section 71)");
            md_remove_later(md_run_file(id, A, B));
        }
        if (gone) { md_held_of(id).set("runs", left); md_write_held(); }
    }
    for (auto& w : want.a) {
        int A = (int)w.a[0].n, B = (int)w.a[1].n;
        bool all = true; for (int k = A; k < B; k++) if (!md_holds(id, k)) all = false;
        if (!all) continue;
        bool made = false;
        if (const J* rs = md_held_of(id).get("runs")) for (auto& r : rs->a) if ((int)r.a[0].n == A && (int)r.a[1].n == B) made = true;
        if (made && dnos::exists(md_run_file(id, A, B))) continue;
        string text;
        if (!read_file(md_manifest_file(manifest), text, 64u << 20)) { LOG.line("MODEL", "the run " + std::to_string(A) + ":" + std::to_string(B) + " not made: its manifest is not here (section 71)"); continue; }
        g_md_assembling.insert(id);
        l.unlock();
        Path file = md_run_file(id, A, B);
        dnfetch::Opts o; o.store = md_store(); o.test = g_test; o.say = [](const string& s) { LOG.line("MODEL", s); };
        string sha, why;
        try { sha = dnpart::assemble_run(text, A, B, file, o); }
        catch (dnpart::Bad& b) { why = b.why; }
        l.lock();
        g_md_assembling.erase(id);
        if (!why.empty()) { LOG.line("MODEL", "the run " + std::to_string(A) + ":" + std::to_string(B) + " not made: " + why + " (section 71; tried again at the next start)"); continue; }
        J& hh = md_held_of(id);
        J runs = J::arr();
        if (const J* rs = hh.get("runs")) for (auto& r : rs->a) if (!((int)r.a[0].n == A && (int)r.a[1].n == B)) runs.push(r);
        J nr = J::arr(); nr.push((double)A); nr.push((double)B); nr.push(sha); runs.push(nr);
        hh.set("runs", runs);
        md_write_held();
        LOG.line("MODEL", "made the run " + std::to_string(A) + ":" + std::to_string(B) + " of " + name + " (" + sha.substr(0, 12) + "; section 71)");
    }
}
static void md_run(const std::shared_ptr<MdJob>& j) {
    std::unique_lock<std::mutex> l(g_md_mu);
    auto it = g_md_cat.find(j->model);
    if (it == g_md_cat.end()) { j->state = "FAILED"; j->why = "the model is not in the catalogue"; md_notify(*j); md_write_jobs(); return; }
    MdModel m = it->second;   // a copy: the catalogue may change while bytes come
    std::vector<std::pair<string, size_t>> todo;   // part name, entry
    const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(m.id) : nullptr;
    if (!(h && h->flag("common") && h->str("manifest") == m.manifest)) todo.push_back({"common", (size_t)m.common});
    if (m.head >= 0 && !(h && h->flag("head") && h->str("manifest") == m.manifest)) todo.push_back({"head", (size_t)m.head});   // section 54
    for (int k : j->parts) if (!md_holds(m.id, k)) todo.push_back({std::to_string(k), m.units[k].entry});
    j->total = 0; for (auto& t : todo) j->total += m.man.files[t.second].size;
    j->done = 0; j->stop = false; j->pausing = false; j->why.clear();
    md_notify(*j);
    uint64_t base = 0, t0 = mono_ms(), last = 0, start_done = 0;
    bool first_tick = true;
    for (auto& t : todo) {
        const dnfetch::Entry& e = m.man.files[t.second];
        j->part = t.first;
        dnfetch::Opts o;
        o.store = md_store(); o.test = g_test; o.yes_mb = j->yes_mb; o.stop = &j->stop;
        o.say = [](const string& s) { LOG.line("MODEL", s); };
        {   // section 161 (P149): after the manifest's sources were left, the holders a dial reaches (PS-I1), within the owner's yes (SH-I3)
            const bool any = t.first == "common" || t.first == "head";
            const int k = any ? -1 : atoi(t.first.c_str());
            const int lo = any || k < 0 || k >= (int)m.units.size() ? 0 : m.units[k].lo, hi = any || k < 0 || k >= (int)m.units.size() ? 0 : m.units[k].hi;
            const string mid = m.id;
            std::atomic<bool>* sp = &j->stop;   // section 174.4 (P153): the look's wait ends at the person's pause
            o.holders = [mid, lo, hi, any, sp](const string& sha) { return store_holders(mid, lo, hi, any, sha, sp); };
            // section 169 (P151): each chunk of a unit's file that came from a dialed holder and passed its hash (SD-I1); the
            // common part and the head's part have no unit's number (169.3). A push to a queue: nothing waits here (SD-I2)
            const string mh = net_hash_of(mid);
            const bool unit = !any && k >= 0 && k < (int)m.units.size() && k <= 65535;
            o.piece = [mh, k, unit](const dnfetch::Src& from, uint64_t bytes) { if (unit) seed_tell(from.device, mh, k, bytes); else seed_no_unit(); };
        }
        o.progress = [&](uint64_t d, uint64_t, bool peer) {
            std::lock_guard<std::mutex> g(g_md_mu);
            j->done = base + d; j->source = peer ? "peer" : "publisher";
            if (first_tick) { start_done = j->done; t0 = mono_ms(); first_tick = false; }
            uint64_t now = mono_ms();
            if (now > t0) j->rate = (double)(j->done - start_done) * 8.0 / 1000.0 / ((now - t0) / 1000.0);
            if (now - last >= 1000) { last = now; md_notify(*j); }
        };
        l.unlock();
        string fail; bool stopped = false, needs = false; uint64_t need_mb = 0;
        try { uint64_t asked = 0; dnfetch::fetch_entry(e, o, asked); }
        catch (dnfetch::Stopped&) { stopped = true; }
        catch (dnfetch::NeedsYes& y) { needs = true; need_mb = y.mb; fail = y.why; }
        catch (dnfetch::Refused& r) { fail = r.why; }
        l.lock();
        if (stopped) {
            if (j->pausing) { j->state = "PAUSED"; LOG.line("MODEL", "paused: " + j->id); }
            md_notify(*j); md_write_jobs(); return;
        }
        if (needs) { j->state = "NEEDS_PEER_YES"; j->mb = need_mb; j->why = fail; LOG.line("MODEL", "waits for the owner's yes: " + fail); md_notify(*j); md_write_jobs(); return; }
        if (!fail.empty()) { j->state = "FAILED"; j->why = fail; LOG.line("MODEL", "failed: " + fail); md_notify(*j); md_write_jobs(); return; }
        J& held = md_held_of(m.id);   // MD-I3: whole and verified (fetch.h checked the file's hash before its rename)
        held.set("manifest", m.manifest);
        if (t.first == "common") held.set("common", true);
        else if (t.first == "head") held.set("head", true);   // section 54
        else { J* us = const_cast<J*>(held.get("units")); us->push((double)atoi(t.first.c_str())); std::sort(us->a.begin(), us->a.end(), [](const J& a, const J& b) { return a.n < b.n; }); }
        md_write_held();
        base += e.size; j->done = base;
    }
    md_held_of(m.id).set("checked", iso_now()); md_write_held();   // section 49: verified now
    if (m.head >= 0 && md_held_of(m.id).flag("head") && md_held_of(m.id).flag("common")) {   // section 54: the head's file and its layout
        bool fresh = dnos::exists(md_head_file(m.id)) && dnos::exists(md_layout_file(m.id)) && md_held_of(m.id).str("head_manifest") == m.manifest;
        if (!fresh) {
            string text, why, sha, layout;
            g_md_assembling.insert(m.id);
            l.unlock();
            if (!read_file(md_manifest_file(m.manifest), text, 64u << 20)) why = "its manifest is not on this computer";
            else {
                dnfetch::Opts o; o.store = md_store(); o.test = g_test; o.say = [](const string& s2) { LOG.line("MODEL", s2); };
                try { sha = dnpart::assemble_head(text, md_head_file(m.id), o, &layout); } catch (dnpart::Bad& b) { why = b.why; }
                if (why.empty() && !write_atomic(md_layout_file(m.id), layout)) why = "its layout could not be written";
            }
            l.lock();
            g_md_assembling.erase(m.id);
            if (why.empty()) { md_held_of(m.id).set("head_manifest", m.manifest); md_held_of(m.id).set("head_sha", sha); md_write_held(); LOG.line("MODEL", "the head's file and its layout made (" + sha.substr(0, 12) + ")"); }
            else { dnos::remove(md_head_file(m.id)); dnos::remove(md_layout_file(m.id)); LOG.line("MODEL", "the head's file not made: " + why); }
        }
    }
    md_make_wanted(m.id, l);   // section 71 (AR-E2): the runs of its want whose units are held
    j->state = "DONE"; j->part.clear(); LOG.line("MODEL", "done: " + j->id);
    md_notify(*j);
    g_md_jobs.erase(std::remove(g_md_jobs.begin(), g_md_jobs.end(), j), g_md_jobs.end());
    md_write_jobs();
}
// it ends at the engine's stop: glibc's condition variable, ended at the process's end, waits for every thread still
// waiting on it (Windows' does not), so a worker that waited for ever kept the engine from ending (51, step 5b's OS17)
static void md_worker() {
    {   // section 71 (AR-E2): a want's runs not made (a stop in the middle), before any job
        std::unique_lock<std::mutex> l(g_md_mu);
        std::vector<string> ids; for (auto& kv : g_md_cat) ids.push_back(kv.first);
        for (auto& id : ids) if (!g_stop) md_make_wanted(id, l);
    }
    for (;;) {
        std::shared_ptr<MdJob> j;
        {
            std::unique_lock<std::mutex> l(g_md_mu);
            while (!g_stop && !j) {
                for (auto& x : g_md_jobs) if (x->state == "FETCHING") { j = x; break; }
                if (!j) g_md_cv.wait_for(l, std::chrono::milliseconds(1000));
            }
        }
        if (!j) return;   // the stop
        md_run(j);
    }
}

// ---- at the start: the catalogue kept, what is held, the jobs left open (one open when the engine stopped goes on)
static void models_start() {
    std::lock_guard<std::mutex> g(g_md_mu);
    if (g_md_started) return;
    g_md_started = true;
    dnos::make_dir(md_dir()); dnos::make_dir(dnos::join(md_dir(), DN_T("manifests")));
    string t; J j;
    g_md_held = J::obj(); g_md_held.set("v", 1); g_md_held.set("models", J::obj());
    if (read_file(dnos::join(md_dir(), DN_T("held.json")), t) && dn::parse(t, j) && j.is_obj() && j.get("models") && j.get("models")->is_obj()) g_md_held = j;
    if (read_file(dnos::join(md_dir(), DN_T("catalogue.json")), t) && dn::parse(t, j) && j.get("models") && j.get("models")->is_arr())
        for (auto& x : j.get("models")->a) {
            MdModel m; m.target = x.str("target"); m.listed = x.flag("listed", true); string why;
            if (md_load_manifest(x.str("manifest"), m, why)) g_md_cat[m.id] = std::move(m);
            else LOG.line("MODEL", "a kept catalogue entry left out: " + why);
        }
    // MD-I3 at the start: a unit whose store file is gone or of another size is no longer held
    for (auto& kv : g_md_cat) {
        const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(kv.first) : nullptr;
        if (!h || h->str("manifest") != kv.second.manifest) continue;
        J& hh = md_held_of(kv.first); J* us = const_cast<J*>(hh.get("units")); J keep = J::arr();
        for (auto& x : us->a) {
            int k = (int)x.n;
            if (k < 0 || k >= (int)kv.second.units.size()) continue;
            const dnfetch::Entry& e = kv.second.man.files[kv.second.units[k].entry];
            if (dnfetch::fsize(md_store_file(e.sha)) == (int64_t)e.size) keep.push(x); else LOG.line("MODEL", "unit " + std::to_string(k) + " of " + kv.second.name + " is no longer whole in the store");
        }
        *us = keep;
        if (hh.flag("common")) { const dnfetch::Entry& c = kv.second.man.files[kv.second.common]; if (dnfetch::fsize(md_store_file(c.sha)) != (int64_t)c.size) hh.set("common", false); }
        if (hh.flag("head") && kv.second.head >= 0) { const dnfetch::Entry& c = kv.second.man.files[kv.second.head]; if (dnfetch::fsize(md_store_file(c.sha)) != (int64_t)c.size) hh.set("head", false); }   // section 54
    }
    md_write_held();
    if (read_file(dnos::join(md_dir(), DN_T("jobs.json")), t) && dn::parse(t, j) && j.get("jobs") && j.get("jobs")->is_arr())
        for (auto& x : j.get("jobs")->a) {
            auto jb = std::make_shared<MdJob>();
            jb->id = x.str("id"); jb->model = x.str("model"); jb->state = x.str("state", "FETCHING");
            jb->yes_mb = (uint64_t)x.num("yes_mb", 0); jb->mb = (uint64_t)x.num("mb", 0);
            if (const J* ps = x.get("parts")) for (auto& p : ps->a) jb->parts.push_back((int)p.n);
            if (!jb->id.empty()) { g_md_jobs.push_back(jb); LOG.line("MODEL", "a job left open goes on: " + jb->id + " (" + jb->state + ")"); }
        }
    std::thread(md_worker).detach();
    g_md_cv.notify_all();
}

// ---- the ops (handle() lets g_mu go before each)
static J md_job_obj(const MdJob& j) {
    J o = J::obj(); o.set("id", j.id); o.set("state", j.state);
    J p = J::arr(); for (int k : j.parts) p.push((double)k); o.set("parts", p);
    o.set("done_mb", (double)(j.done >> 20)); o.set("total_mb", (double)((j.total + (1 << 20) - 1) >> 20));
    if (j.state == "NEEDS_PEER_YES") o.set("mb", (double)j.mb);
    if (!j.why.empty()) o.set("why", j.why);
    return o;
}
static bool can_ask_mb(double n);   // plan.inc (section 78): the room the planner reads holds n
static std::set<string> g_ask_said;  // section 78: "no ask_mb" said once a model
static J model_list() {
    std::lock_guard<std::mutex> g(g_md_mu);
    J a = J::arr();
    for (auto& kv : g_md_cat) {
        const MdModel& m = kv.second;
        J o = J::obj();
        o.set("id", m.id); o.set("name", m.name); o.set("license_url", m.license_url); o.set("positions", m.positions);
        o.set("parts", (double)m.units.size()); o.set("listed", m.listed);
        o.set("common_mb", std::round(m.man.files[m.common].size / 104857.6) / 10.0);
        o.set("common_bytes", (double)m.man.files[m.common].size);   // section 50: the dial counts exactly
        J us = J::arr(), held = J::arr();
        for (auto& u : m.units) {
            J x = J::obj(); x.set("k", (double)u.k); x.set("lo", (double)u.lo); x.set("hi", (double)u.hi); x.set("mb", std::round(m.man.files[u.entry].size / 104857.6) / 10.0); x.set("bytes", (double)m.man.files[u.entry].size); us.push(x);
            if (md_holds(m.id, u.k)) held.push((double)u.k);
        }
        o.set("units", us); o.set("held", held);
        J runs = J::arr();   // section 47: the runs assembled here
        { const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(m.id) : nullptr; const J* rs = h ? h->get("runs") : nullptr;
          if (rs && rs->is_arr()) for (auto& r : rs->a) { J x = J::arr(); x.push(r.a[0]); x.push(r.a[1]); runs.push(x); } }
        o.set("runs", runs);
        { const J* ms2 = g_md_held.get("models"); const J* h2 = ms2 ? ms2->get(m.id) : nullptr; const J* w = h2 ? h2->get("want") : nullptr;
          o.set("want", w && w->is_arr() ? *w : J::arr()); }   // section 70 (LK-E4): the plan's runs, the first the loaded one
        { const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(m.id) : nullptr; o.set("checked", h && h->get("checked") ? *h->get("checked") : J()); }
        J job;
        for (auto& j : g_md_jobs) if (j->model == m.id && j->state != "DONE" && j->state != "FAILED") job = md_job_obj(*j);
        o.set("job", job);
        o.set("advised", J::arr());
        bool head_ok = false;   // section 54: the head's entry held and its file and layout made
        { const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(m.id) : nullptr;
          head_ok = m.head >= 0 && h && h->flag("head") && h->str("head_manifest") == m.manifest && dnos::exists(md_head_file(m.id)) && dnos::exists(md_layout_file(m.id)); }
        o.set("head", m.head < 0 ? J() : J(head_ok));
        if (m.head >= 0) o.set("head_mb", std::round(m.man.files[m.head].size / 104857.6) / 10.0);
        J ask = J::obj(); ask.set("mine", held.a.size() == m.units.size() && head_ok); ask.set("friends", false); ask.set("network", false); o.set("askable", ask);
        if (m.head >= 0 && m.ask_mb <= 0 && g_ask_said.insert(m.id).second)
            LOG.line("MODEL", m.name + ": no ask_mb in the release: treated as askable (units-spec 8c)");   // section 78 (AK)
        o.set("ask_mb", m.ask_mb > 0 ? J(m.ask_mb) : J());
        o.set("ask_gb", m.ask_mb > 0 ? J(std::ceil(m.ask_mb / 1024.0)) : J());
        o.set("can_ask", m.ask_mb <= 0 || can_ask_mb(m.ask_mb));   // AK-I1, AK-I2: said, never refused
        { double last = 0; const string ns = net_state_of(m.id, last);   // section 160 (P149, MS-I1): the node's word, or none
          o.set("net", ns.empty() ? J() : J(ns)); o.set("net_last", last > 0 ? J(last) : J()); }
        a.push(o);
    }
    return a;
}
static uint64_t md_held_bytes() {   // g_md_mu held: every held unit's and common's bytes, over every model
    uint64_t b = 0;
    for (auto& kv : g_md_cat) {
        const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(kv.first) : nullptr;
        if (!h) continue;
        if (h->flag("common")) b += kv.second.man.files[kv.second.common].size;
        if (h->flag("head") && kv.second.head >= 0) b += kv.second.man.files[kv.second.head].size;   // section 54
        for (auto& u : kv.second.units) if (md_holds(kv.first, u.k)) b += kv.second.man.files[u.entry].size;
    }
    return b;
}
// model.fetch: err set (code, key, d) when refused
static J model_fetch(const J& a, double disk_gb, string& code, J& d) {
    std::lock_guard<std::mutex> g(g_md_mu);
    string id = a.str("model");
    auto it = g_md_cat.find(id);
    if (it == g_md_cat.end() || !it->second.listed) { code = "not_found"; return J(); }
    const MdModel& m = it->second;
    const J* ps = a.get("parts");
    if (!ps || !ps->is_arr() || ps->a.empty() || ps->a.size() > m.units.size()) { code = "bad_request"; return J(); }
    std::set<int> seen; std::vector<int> parts;
    for (auto& p : ps->a) {
        if (!p.is_num() || p.n != (int)p.n || p.n < 0 || p.n >= (double)m.units.size() || seen.count((int)p.n)) { code = "bad_request"; return J(); }
        seen.insert((int)p.n); parts.push_back((int)p.n);
    }
    for (auto& j : g_md_jobs) if (j->model == id && j->state != "DONE" && j->state != "FAILED") { code = "busy"; return J(); }
    if (g_md_assembling.count(id)) { code = "busy"; return J(); }
    J want = J::arr();   // section 71 (AR-E1): the runs to make once their units are held
    if (const J* rs = a.get("runs")) {
        bool ok = rs->is_arr();
        if (ok) for (auto& r : rs->a) {
            if (!r.is_arr() || r.a.size() != 2 || !r.a[0].is_num() || !r.a[1].is_num()) { ok = false; break; }
            int A = (int)r.a[0].n, B = (int)r.a[1].n;
            if (r.a[0].n != A || r.a[1].n != B || A < 0 || A >= B || B - A > dnpart::R_MAX || B > (int)m.units.size()) { ok = false; break; }
            for (int k = A; k < B; k++) if (!seen.count(k) && !md_holds(id, k)) ok = false;
            J x = J::arr(); x.push((double)A); x.push((double)B); want.push(x);
        }
        if (!ok) { code = "bad_request"; d = J::obj(); d.set("why", "runs"); return J(); }
    } else {   // an older caller: the fetch's parts' contiguous spans, each cut at R_MAX units
        std::vector<int> ks(seen.begin(), seen.end());
        for (size_t i = 0; i < ks.size();) {
            size_t j2 = i; while (j2 + 1 < ks.size() && ks[j2 + 1] == ks[j2] + 1 && (int)(j2 + 1 - i) < dnpart::R_MAX) j2++;
            J x = J::arr(); x.push((double)ks[i]); x.push((double)(ks[j2] + 1)); want.push(x);
            i = j2 + 1;
        }
    }
    uint64_t add = 0;
    const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(id) : nullptr;
    if (!(h && h->flag("common") && h->str("manifest") == m.manifest)) add += m.man.files[m.common].size;
    if (m.head >= 0 && !(h && h->flag("head") && h->str("manifest") == m.manifest)) add += m.man.files[m.head].size;   // section 54
    for (int k : parts) if (!md_holds(id, k)) add += m.man.files[m.units[k].entry].size;
    if (disk_gb >= 0 && (double)(md_held_bytes() + add) > disk_gb * 1073741824.0) {   // MD-I2: the owner's ceiling (decision 182)
        code = "over_ceiling"; d = J::obj();
        d.set("need_gb", std::ceil((md_held_bytes() + add) / 107374182.4) / 10.0); d.set("ceiling_gb", disk_gb);
        return J();
    }
    auto j = std::make_shared<MdJob>();
    unsigned char r[6]; random_bytes(r, 6);
    j->id = "job-" + hex(r, 6); j->model = id; j->parts = parts;
    md_held_of(id).set("want", want); md_write_held();   // section 71: the latest plan's runs
    g_md_jobs.push_back(j);
    md_write_jobs();
    LOG.line("MODEL", "fetch " + j->id + ": " + m.name + ", " + std::to_string(parts.size()) + " units");
    g_md_cv.notify_all();
    J o = J::obj(); o.set("job", j->id); return o;
}
static string model_job_op(const string& op, const J& a) {   // pause, resume, peer_yes: "" or the error's code
    std::lock_guard<std::mutex> g(g_md_mu);
    std::shared_ptr<MdJob> j;
    for (auto& x : g_md_jobs) if (x->id == a.str("job")) j = x;
    if (!j || j->state == "DONE" || j->state == "FAILED") return "not_found";
    if (op == "model.pause") {
        if (j->state == "FETCHING") { j->pausing = true; j->stop = true; if (j->part.empty()) j->state = "PAUSED"; }   // a waiting job: at once
        md_write_jobs(); md_notify(*j); return "";
    }
    if (op == "model.resume") {
        if (j->state != "PAUSED") return "bad_request";
        j->state = "FETCHING"; j->stop = false; j->pausing = false; md_write_jobs(); md_notify(*j); g_md_cv.notify_all(); return "";
    }
    double mb = a.num("mb", -1);   // model.peer_yes: the owner's yes for that much from a holder (SH-I3)
    if (j->state != "NEEDS_PEER_YES" || mb < (double)j->mb) return "bad_request";
    j->yes_mb = (uint64_t)mb; j->state = "FETCHING"; j->why.clear(); md_write_jobs(); md_notify(*j); g_md_cv.notify_all();
    return "";
}
static string model_remove(const J& a) {
    std::lock_guard<std::mutex> g(g_md_mu);
    string id = a.str("model");
    auto it = g_md_cat.find(id);
    if (it == g_md_cat.end()) return "not_found";
    for (auto& j : g_md_jobs) if (j->model == id && j->state != "DONE" && j->state != "FAILED") return "busy";
    if (g_md_assembling.count(id)) return "busy";
    const J* ps = a.get("parts");
    if (!ps || !ps->is_arr() || ps->a.empty()) return "bad_request";
    const MdModel& m = it->second;
    J& h = md_held_of(id); J* us = const_cast<J*>(h.get("units"));
    for (auto& p : ps->a) if (!p.is_num() || p.n < 0 || p.n >= (double)m.units.size()) return "bad_request";
    for (auto& p : ps->a) {
        int k = (int)p.n;
        const dnfetch::Entry& e = m.man.files[m.units[k].entry];
        for (const dnos::Char* ext : {DN_T(""), DN_T(".part"), DN_T(".state")}) dnos::remove((md_store_file(e.sha) + ext));
        J keep = J::arr(); for (auto& x : us->a) if ((int)x.n != k) keep.push(x); *us = keep;
        if (const J* rs = h.get("runs")) {   // section 47: every run that holds the unit goes, with its file
            J left = J::arr();
            for (auto& r : rs->a) {
                int A = (int)r.a[0].n, B = (int)r.a[1].n;
                if (k >= A && k < B) { dnos::remove(md_run_file(id, A, B)); LOG.line("MODEL", "the run " + std::to_string(A) + ":" + std::to_string(B) + " went with its unit"); }
                else left.push(r);
            }
            h.set("runs", left);
        }
        if (const J* ws = h.get("want")) {   // section 71: the want's runs that hold the unit go too
            J left = J::arr();
            for (auto& r : ws->a) if (!(k >= (int)r.a[0].n && k < (int)r.a[1].n)) left.push(r);
            h.set("want", left);
        }
        LOG.line("MODEL", "removed unit " + std::to_string(k) + " of " + m.name);
    }
    if (us->a.empty()) {   // the last unit: the common entry goes too (the manifest stays while the catalogue names it)
        const dnfetch::Entry& c = m.man.files[m.common];
        for (const dnos::Char* ext : {DN_T(""), DN_T(".part"), DN_T(".state")}) dnos::remove((md_store_file(c.sha) + ext));
        if (m.head >= 0) {   // section 54: the head's entry, its file and its layout go with the last unit
            const dnfetch::Entry& hd = m.man.files[m.head];
            for (const dnos::Char* ext : {DN_T(""), DN_T(".part"), DN_T(".state")}) dnos::remove((md_store_file(hd.sha) + ext));
            dnos::remove(md_head_file(id)); dnos::remove(md_layout_file(id));
            LOG.line("MODEL", "the head's file of " + m.name + " went with its last unit");
        }
        const_cast<J*>(g_md_held.get("models"))->erase(id);
        if (!m.listed) g_md_cat.erase(id);
        md_write_catalogue();
    }
    md_write_held();
    return "";
}

// ---- section 47: a run's part file from the units held (part.h); g_mu let go, the models' lock only around the checks
static J model_assemble(const J& a, string& code, string& why) {
    string id = a.str("model"), text; int A = -1, B = -1;
    {
        std::lock_guard<std::mutex> g(g_md_mu);
        auto it = g_md_cat.find(id);
        if (it == g_md_cat.end()) { code = "not_found"; return J(); }
        const MdModel& m = it->second;
        const J* r = a.get("run");
        if (!r || !r->is_arr() || r->a.size() != 2 || !r->a[0].is_num() || !r->a[1].is_num()) { code = "bad_request"; return J(); }
        A = (int)r->a[0].n; B = (int)r->a[1].n;
        if (A < 0 || A >= B || B - A > dnpart::R_MAX || B > (int)m.units.size() || r->a[0].n != A || r->a[1].n != B) { code = "bad_request"; return J(); }
        for (auto& j : g_md_jobs) if (j->model == id && j->state != "DONE" && j->state != "FAILED") { code = "busy"; return J(); }
        if (g_md_assembling.count(id)) { code = "busy"; return J(); }
        const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(id) : nullptr;
        if (!h || !h->flag("common") || h->str("manifest") != m.manifest) { code = "not_held"; return J(); }
        for (int k = A; k < B; k++) if (!md_holds(id, k)) { code = "not_held"; return J(); }
        if (!read_file(md_manifest_file(m.manifest), text, 64u << 20)) { code = "not_held"; return J(); }
        g_md_assembling.insert(id);
    }
    Path file = md_run_file(id, A, B);
    dnfetch::Opts o; o.store = md_store(); o.test = g_test; o.say = [](const string& s) { LOG.line("MODEL", s); };
    string sha;
    try { sha = dnpart::assemble_run(text, A, B, file, o); }
    catch (dnpart::Bad& b) { why = b.why; }
    std::lock_guard<std::mutex> g(g_md_mu);
    g_md_assembling.erase(id);
    if (!why.empty()) { code = "failed"; LOG.line("MODEL", "the run " + std::to_string(A) + ":" + std::to_string(B) + " not assembled: " + why); return J(); }
    J& h = md_held_of(id);
    J runs = J::arr();
    if (const J* rs = h.get("runs")) for (auto& r : rs->a) if (!((int)r.a[0].n == A && (int)r.a[1].n == B)) runs.push(r);
    J nr = J::arr(); nr.push((double)A); nr.push((double)B); nr.push(sha); runs.push(nr);
    h.set("runs", runs);
    md_write_held();
    LOG.line("MODEL", "assembled the run " + std::to_string(A) + ":" + std::to_string(B) + " (" + sha.substr(0, 12) + ")");
    J out = J::obj(); out.set("file", U(file)); out.set("sha256", sha); out.set("bytes", (double)dnfetch::fsize(file));
    return out;
}

// ---- section 49: every held file hashed again against the manifest (MD-I3); a changed or missing one is no longer held
// E.15 (e): a file that is to go while a program still reads it (Windows keeps a file a process has open: a member's run,
// a head's file) is removed at a later look, once its reader has let it go; called with g_md_mu held
static std::vector<Path> g_md_later;
static void md_remove_later(const Path& f) {
    if (!dnos::exists(f) || dnos::remove(f)) return;
    if (std::find(g_md_later.begin(), g_md_later.end(), f) == g_md_later.end()) g_md_later.push_back(f);
    LOG.line("MODEL", "a file still read by a program: removed once it is free (E.15 (e))");
}
// section 76 (PT): D/parts.txt for mt-node's adviser, one line a unit of each verified model (directory-spec 14.6:
// "MODELHEX LO HI-1 SIZE_MB MANIFEST"), written only when its bytes change (g_md_mu held)
static string g_parts_body;
static bool g_parts_said = false;
static void md_write_parts() {
    string t = string("# DeepNile ") + VERSION + ": the parts this computer's catalogue knows (program-spec 76)\n";
    const double MB = 1048576.0;
    for (auto& kv : g_md_cat) {
        const MdModel& m = kv.second;
        string mh = m.id.substr(0, 32); for (auto& ch : mh) ch = (char)tolower((unsigned char)ch);
        if (mh.size() != 32 || mh.find_first_not_of("0123456789abcdef") != string::npos || m.manifest.empty()) continue;   // mt-node's hex32
        for (auto& u : m.units) {
            char b[64]; snprintf(b, sizeof b, " %d %d %.1f ", u.lo, u.hi - 1, std::ceil(m.man.files[u.entry].size / MB * 10.0) / 10.0);   // a tenth up: never 0, which mt-advice.h refuses
            t += mh + b + m.manifest + "\n";
        }
    }
    if (t == g_parts_body) return;
    Path dd = dnos::join(P.data, DN_T("D"));
    dnos::make_dir(dd);
    if (!write_atomic(dnos::join(dd, DN_T("parts.txt")), t)) { if (!g_parts_said) LOG.line("MODEL", "parts.txt could not be written: tried again at the next change (section 76)"); g_parts_said = true; return; }
    g_parts_said = false; g_parts_body = t;
    LOG.line("MODEL", "parts.txt written for the adviser (section 76)");
}
// section 76 (AD): the adviser's takes, read from mt-node's D/advice.json's entries when the page asks
struct AdvTake { string model; int first = 0, last = 0; string need; };
static Path md_declined_file() { return dnos::join(md_dir(), DN_T("advice-declined.json")); }
static int need_rank(const string& n) { return n == "NOT_AVAILABLE" ? 0 : n == "AT_RISK" ? 1 : 2; }
static std::vector<AdvTake> advice_takes() {   // the entries marked take 1 (directory-spec 12b.6); none when the file is missing or not JSON
    std::vector<AdvTake> tk; string t; J a;
    if (!read_file(dnos::join(dnos::join(P.data, DN_T("D")), DN_T("advice.json")), t) || !dn::parse(t, a) || !a.is_obj()) return tk;
    if (const J* es = a.get("entries")) if (es->is_arr()) for (auto& e : es->a) {
        if (!e.is_obj() || e.num("take", 0) < 1 || e.str("model").size() != 32) continue;
        AdvTake x; x.model = e.str("model"); x.first = (int)e.num("first", -1); x.last = (int)e.num("last", -1); x.need = e.str("state", "THIN");
        if (x.first >= 0 && x.last >= x.first) tk.push_back(x);
    }
    return tk;
}
// the takes grouped by model, each a unit of a catalogue model not held here and not being fetched; none while the owner
// does not share, or while declined (7 days, or until a unit not declined comes)
static J advice_get(bool sharing) {
    std::vector<AdvTake> takes = advice_takes();
    J out = J::obj(); J ms = J::arr();
    std::lock_guard<std::mutex> g(g_md_mu);
    std::map<string, J> by; std::set<string> units_now;
    if (sharing) for (auto& t : takes) {
        for (auto& kv : g_md_cat) {
            const MdModel& m = kv.second;
            string mh = m.id.substr(0, 32); for (auto& ch : mh) ch = (char)tolower((unsigned char)ch);
            if (mh != t.model || !m.listed) continue;
            for (auto& u : m.units) {
                if (u.lo != t.first || u.hi - 1 != t.last || md_holds(m.id, u.k)) continue;
                bool fetching = false;
                for (auto& j : g_md_jobs) if (j->model == m.id && j->state != "DONE" && j->state != "FAILED" && std::find(j->parts.begin(), j->parts.end(), u.k) != j->parts.end()) fetching = true;
                if (fetching) continue;
                J& e = by[m.id];
                if (!e.is_obj()) { e = J::obj(); e.set("model", m.id); e.set("name", m.name); e.set("parts", J::arr()); e.set("mb", 0.0); e.set("need", t.need); }
                const_cast<J*>(e.get("parts"))->push((double)u.k);
                e.set("mb", std::round((e.num("mb", 0) + m.man.files[u.entry].size / 1048576.0) * 10.0) / 10.0);
                if (need_rank(t.need) < need_rank(e.str("need"))) e.set("need", t.need);
                units_now.insert(m.id + " " + std::to_string(u.k));
            }
        }
    }
    string dt; J d; double until = 0; bool all_declined = !units_now.empty();
    if (read_file(md_declined_file(), dt) && dn::parse(dt, d) && d.is_obj()) {
        until = d.num("until", 0);
        std::set<string> was; if (const J* us = d.get("units")) for (auto& x : us->a) if (x.is_str()) was.insert(x.s);
        for (auto& u : units_now) if (!was.count(u)) all_declined = false;
    } else all_declined = false;
    bool declined = all_declined && until > unix_now();   // AD-I2
    if (!declined) for (auto& kv : by) ms.push(kv.second);
    out.set("models", ms);
    out.set("declined_until", declined ? J(iso_of(until)) : J());
    return out;
}
static void advice_decline() {   // "Not now": the units shown now, hidden 7 days (the test's time scale), unless a new one comes
    J now_units = J::arr();
    J cur = advice_get(true);
    if (const J* ms = cur.get("models")) for (auto& m : ms->a) if (const J* ps = m.get("parts")) for (auto& p : ps->a) now_units.push(m.str("model") + " " + std::to_string((int)p.n));
    J d = J::obj(); d.set("until", unix_now() + up_s(7 * 86400.0)); d.set("units", now_units);
    std::lock_guard<std::mutex> g(g_md_mu);
    write_atomic(md_declined_file(), dn::dump(d) + "\n");
    LOG.line("MODEL", "the advice declined for 7 days: " + std::to_string(now_units.a.size()) + " part(s) (section 76)");
}
static void md_later_look() {   // the main loop's, outside g_mu (the models' lock is never taken under the engine's); every 2 s
    static uint64_t next = 0;
    uint64_t now = mono_ms();
    if (now < next) return;
    next = now + 2000;
    std::lock_guard<std::mutex> g(g_md_mu);
    if (g_md_started) { md_write_parts(); g_share_held_mb = (double)md_held_bytes() / 1048576.0; }   // section 76 (PT, SH)
    for (size_t i = 0; i < g_md_later.size();) {
        if (!dnos::exists(g_md_later[i]) || dnos::remove(g_md_later[i])) { LOG.line("MODEL", "a file its reader kept removed now (E.15 (e))"); g_md_later.erase(g_md_later.begin() + (long)i); }
        else i++;
    }
}
static J model_check(const J& a, string& code) {
    string id = a.str("model");
    MdModel m; J held;
    {
        std::lock_guard<std::mutex> g(g_md_mu);
        auto it = g_md_cat.find(id);
        if (it == g_md_cat.end()) { code = "not_found"; return J(); }
        for (auto& j : g_md_jobs) if (j->model == id && j->state != "DONE" && j->state != "FAILED") { code = "busy"; return J(); }
        if (g_md_assembling.count(id)) { code = "busy"; return J(); }
        m = it->second;
        const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(id) : nullptr;
        if (!h || h->str("manifest") != m.manifest) { code = "not_held"; return J(); }
        held = *h;
        g_md_assembling.insert(id);   // no fetch or remove while the files are read
    }
    std::vector<int> bad; bool common_ok = true, head_ok = true;
    auto good = [&](const dnfetch::Entry& e) { string s; return dnfetch::file_sha(md_store_file(e.sha), s) && s == e.sha; };
    if (held.flag("common")) common_ok = good(m.man.files[m.common]);
    if (held.flag("head") && m.head >= 0) head_ok = good(m.man.files[m.head]);   // E.16 (a): the head's entry hashed again too
    if (const J* us = held.get("units")) for (auto& x : us->a) { int k = (int)x.n; if (k >= 0 && k < (int)m.units.size() && !good(m.man.files[m.units[k].entry])) bad.push_back(k); }
    std::lock_guard<std::mutex> g(g_md_mu);
    g_md_assembling.erase(id);
    J& h = md_held_of(id);
    J* us = const_cast<J*>(h.get("units")); J keep = J::arr(), dropped = J::arr();
    for (auto& x : us->a) {
        int k = (int)x.n; bool b = std::find(bad.begin(), bad.end(), k) != bad.end();
        if (b) dropped.push(x); else keep.push(x);
    }
    *us = keep;
    if (!common_ok) h.set("common", false);
    if (const J* rs = h.get("runs")) {   // a run that holds a dropped unit goes, with its file
        J left = J::arr();
        for (auto& r : rs->a) {
            int A = (int)r.a[0].n, B = (int)r.a[1].n; bool hit = !common_ok;
            for (int k : bad) if (k >= A && k < B) hit = true;
            if (hit) {   // E.15 (e): a file its member still reads goes after the member's stop; section 66 (RM-E2): that stop at once
                { std::lock_guard<std::mutex> l(g_runs_mu); g_runs_bad.insert(id + "-" + std::to_string(A) + "-" + std::to_string(B)); }
                md_remove_later(md_run_file(id, A, B));
            } else left.push(r);
        }
        h.set("runs", left);
    }
    if (!head_ok || !common_ok) {   // E.16 (a): the head's file is made of the common entry and the head's own: either bad, it goes
        if (h.flag("head") || dnos::exists(md_head_file(id))) LOG.line("MODEL", "the head's file of " + m.name + " no longer matches its manifest: not held");
        if (!head_ok) h.set("head", false);
        h.set("head_manifest", ""); h.set("head_sha", "");
        md_remove_later(md_head_file(id)); md_remove_later(md_layout_file(id));
    }
    string now = iso_now(); h.set("checked", now); md_write_held();
    for (auto& x : dropped.a) LOG.line("MODEL", "unit " + std::to_string((int)x.n) + " of " + m.name + " no longer matches its manifest: not held");
    LOG.line("MODEL", "checked " + m.name + ": " + std::to_string(keep.a.size()) + " units good");
    J out = J::obj(); out.set("checked", now); out.set("dropped", dropped); out.set("common", common_ok);
    if (m.head >= 0) out.set("head", head_ok && common_ok);   // E.16 (a)
    return out;
}
