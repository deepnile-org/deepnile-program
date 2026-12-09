// The planner for one computer (docs/program-spec.md 48; 7.3, 7.6; member-offer-spec 15): what this computer could hold
// of each model in the catalogue (models.inc). It proposes; it never fetches (decision 84 Q4, AV-I6, PL-I1).
// Included by dn_engine.cpp after models.inc. Takes g_md_mu only (g_mu let go before by handle()).

struct PlanRoom { double card_free_mb = -1, ram_free_mb = 0, disk_free_mb = 0; bool unified = false; };   // card -1: no card

static PlanRoom plan_room() {
    PlanRoom r;   // os.h (51, step 5): the planned card (143.12: the most memory of its own), its budget less its use, else its own size
    std::vector<dnos::Card> cs = dnos::cards();
    const int pc = planned_card(cs);
    if (pc >= 0) { const dnos::Card& k = cs[(size_t)pc]; r.card_free_mb = k.free_known ? (double)(k.free_bytes >> 20) : (double)(k.own_bytes >> 20); r.unified = k.unified; }
    r.ram_free_mb = (double)(dnos::memory().free >> 20);
    dnos::Disk d = dnos::disk(P.data);
    if (d.known) r.disk_free_mb = (double)(d.free >> 20);
    if (g_test && !g_fake_sensors.empty()) {   // a test's room (--fake-sensors): a key it holds replaces the reading
        string text; J f;
        if (read_file(g_fake_sensors, text) && dn::parse(text, f) && f.is_obj()) {
            if (f.get("card_free_mb")) r.card_free_mb = f.num("card_free_mb", -1);
            if (f.get("ram_free_mb")) r.ram_free_mb = f.num("ram_free_mb");
            if (f.get("disk_free_mb")) r.disk_free_mb = f.num("disk_free_mb");
            if (f.get("card_unified")) r.unified = f.flag("card_unified");
        }
    }
    if (r.unified && r.card_free_mb >= 0) {   // section 74 (MAC-I3): a block on a shared memory's card uses the RAM
        double ram_margin = std::max(2816.0, g_profile.is_obj() ? g_profile.num("guard_margin_mb", 0) : 0.0);   // section 69's
        r.card_free_mb = std::max(0.0, std::min(r.card_free_mb, r.ram_free_mb - ram_margin + 1024.0));
    }
    if (!g_use_card.load()) r.card_free_mb = -1;   // section 67 (CK-E2): the owner keeps his card: the planner sees none
    return r;
}

// section 78 (AK): askable when the RAM's free less section 69's margin, or the card's free less its own 1024, holds n
static bool can_ask_mb(double n) {
    PlanRoom r = plan_room();
    double ram_margin = std::max(2816.0, g_profile.is_obj() ? g_profile.num("guard_margin_mb", 0) : 0.0);
    return r.ram_free_mb - ram_margin >= n || (r.card_free_mb >= 0 && r.card_free_mb - 1024.0 >= n);
}
// one model's plan; share: the owner's settings with any stand-ins; held_other: bytes held for the other models
static J plan_model(const MdModel& m, const J& share, const PlanRoom& room, double held_other) {
    const double MB = 1048576.0, MARGIN = 1024.0, BUF = 1.10;   // member-offer-spec 15's 1 GB; a tenth for the member's buffers (named)
    auto lim = [](double free_, double set) { return set > 0 && set < free_ ? set : free_; };
    double card_b = room.card_free_mb < 0 ? -1 : lim(room.card_free_mb, share.num("card_mb", 0)) - MARGIN;
    double ram_margin = std::max(2816.0, g_profile.is_obj() ? g_profile.num("guard_margin_mb", 0) : 0.0);   // section 69 (PM-E1): a member's own check needs its share + 2.7 GB
    double ram_b = lim(room.ram_free_mb, share.num("ram_mb", 0)) - ram_margin;
    const J* dg = share.get("disk_gb");
    double disk_cap = dg && dg->is_num() ? dg->n * 1024.0 - held_other / MB : room.disk_free_mb - 2048.0;   // MB this model may hold
    const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(m.id) : nullptr;
    bool same = h && h->str("manifest") == m.manifest;
    double common = m.man.files[m.common].size / MB;
    int K = (int)m.units.size(), best_n = 0, best_a = -1, best_held = -1;
    string on, why = "none", stop;
    double best_mem = 0, best_disk = 0, best_fetch = 0;
    for (int n = (std::min)(K, dnpart::R_MAX); n >= 1 && best_n == 0; n--) {
        for (int A = 0; A + n <= K; A++) {
            double u = 0, fetch = (same && h->flag("common")) ? 0 : common; int held = 0;
            for (int k = A; k < A + n; k++) {
                double b = m.man.files[m.units[k].entry].size / MB; u += b;
                if (same && md_holds(m.id, k)) held++; else fetch += b;
            }
            double mem = (common + u) * BUF, disk = common + u;
            bool card_ok = card_b >= 0 && mem <= card_b, ram_ok = mem <= ram_b, disk_ok = disk <= disk_cap;
            if (!(card_ok || ram_ok)) { if (stop.empty()) stop = "memory"; continue; }
            if (!disk_ok) { if (stop.empty() || stop == "memory") stop = "disk"; continue; }
            if (held > best_held) { best_held = held; best_a = A; best_n = n; best_mem = mem; best_disk = disk; best_fetch = fetch; on = card_ok ? "card" : "memory"; }
        }
    }
    J p = J::obj(); p.set("model", m.id);
    J parts = J::arr();
    if (best_n) for (int k = best_a; k < best_a + best_n; k++) parts.push((double)k);
    p.set("parts", parts);
    if (best_n) { J r = J::arr(); r.push((double)best_a); r.push((double)(best_a + best_n)); p.set("run", r); } else p.set("run", J());
    p.set("on", best_n ? J(on) : J());
    auto mb1 = [](double v) { return std::round(v * 10.0) / 10.0; };
    p.set("fetch_mb", mb1(best_fetch));
    p.set("card_mb", best_n && on == "card" ? mb1(best_mem) : 0.0);
    p.set("ram_mb", best_n && on == "memory" ? mb1(best_mem) : 0.0);
    p.set("disk_mb", mb1(best_disk));
    p.set("eta_s", J());   // waits for the line's measure (section 29)
    if (!best_n) why = "none";
    else if (best_n == K) why = "all";
    else if (best_n == dnpart::R_MAX) why = "run_max";
    else {   // what stopped one more unit: the first run of n + 1 that failed, by the same tests
        why = "memory";
        for (int A = 0; A + best_n + 1 <= K; A++) {
            double u = 0; for (int k = A; k < A + best_n + 1; k++) u += m.man.files[m.units[k].entry].size / MB;
            double mem = (common + u) * BUF, disk = common + u;
            bool mem_ok = (card_b >= 0 && mem <= card_b) || mem <= ram_b;
            if (mem_ok && disk > disk_cap) { why = "disk"; break; }
        }
    }
    p.set("why", why);
    if (!best_n) p.set("limit", stop.empty() ? "memory" : stop);   // what stopped even one unit
    // section 70 (LK-E2): with the owner's load_on_ask, more runs kept on disk: the units outside the loaded run, cut into runs
    // of at most R_MAX each loadable alone (the memory or the card), in the units' order, while the disk holds them all
    J druns = J::arr();
    if (best_n && share.num("load_on_ask", 0) >= 1) {
        double disk_all = best_disk, fetch_all = best_fetch; bool mem_short = false, disk_short = false;
        int k = 0;
        while (k < K) {
            if (k >= best_a && k < best_a + best_n) { k = best_a + best_n; continue; }
            int edge = k < best_a ? best_a : K, n = 0; double u = 0, f = 0;
            while (k + n < edge && n < dnpart::R_MAX) {
                double b = m.man.files[m.units[k + n].entry].size / MB;
                double mem = (common + u + b) * BUF;
                if (!((card_b >= 0 && mem <= card_b) || mem <= ram_b)) break;
                u += b; if (!(same && md_holds(m.id, k + n))) f += b; n++;
            }
            if (n == 0) { mem_short = true; k++; continue; }   // a unit too big to load alone: never kept on disk
            if (disk_all + u > disk_cap) { disk_short = true; break; }
            disk_all += u; fetch_all += f;
            J r = J::arr(); r.push((double)k); r.push((double)(k + n)); druns.push(r);
            for (int x = k; x < k + n; x++) parts.push((double)x);
            k += n;
        }
        if (druns.a.size()) {
            std::sort(parts.a.begin(), parts.a.end(), [](const J& x, const J& y) { return x.n < y.n; });
            p.set("parts", parts);
            p.set("disk_mb", mb1(disk_all)); p.set("fetch_mb", mb1(fetch_all));
            p.set("why", (int)parts.a.size() == K ? "all" : disk_short ? "disk" : mem_short ? "memory" : why);
        }
    }
    p.set("disk_runs", druns);
    return p;
}

static double plan_held_other(const string& id) {   // g_md_mu held: bytes held for every other model
    double b = 0;
    for (auto& kv : g_md_cat) {
        if (kv.first == id) continue;
        const J* ms = g_md_held.get("models"); const J* h = ms ? ms->get(kv.first) : nullptr;
        if (!h) continue;
        if (h->flag("common")) b += (double)kv.second.man.files[kv.second.common].size;
        for (auto& u : kv.second.units) if (md_holds(kv.first, u.k)) b += (double)kv.second.man.files[u.entry].size;
    }
    return b;
}
static J plan_share(J share, const J& a) {   // the owner's settings, with the asked ones standing in for this answer only
    for (const char* k : {"disk_gb", "card_mb", "ram_mb"}) if (const J* v = a.get(k)) if (v->is_num() || v->is_null()) share.set(k, *v);
    return share;
}
static J model_plan(const J& a, const J& share, string& code) {
    PlanRoom room = plan_room();
    std::lock_guard<std::mutex> g(g_md_mu);
    auto it = g_md_cat.find(a.str("model"));
    if (it == g_md_cat.end() || !it->second.listed) { code = "not_found"; return J(); }
    return plan_model(it->second, plan_share(share, a), room, plan_held_other(it->first));
}
static J offer_preview(const J& a, const J& share) {   // 7.6's lines 1 and 2: what this setting holds, and the least that holds one unit
    PlanRoom room = plan_room();
    std::lock_guard<std::mutex> g(g_md_mu);
    J s = plan_share(share, a), models = J::arr(), minimum;
    double min_disk = -1, min_mem = -1;
    for (auto& kv : g_md_cat) {
        const MdModel& m = kv.second;
        if (!m.listed) continue;
        J p = plan_model(m, s, room, plan_held_other(kv.first));
        J o = J::obj(); o.set("id", m.id); o.set("name", m.name);
        const J* run = p.get("run");
        int n = run && run->is_arr() ? (int)(run->a[1].n - run->a[0].n) : 0;
        o.set("parts", (double)n); o.set("of", (double)m.units.size());
        if (n) o.set("layers", std::to_string(m.units[(int)run->a[0].n].lo) + ":" + std::to_string(m.units[(int)run->a[1].n - 1].hi)); else o.set("layers", J());
        o.set("on", *p.get("on")); o.set("disk_mb", p.num("disk_mb")); o.set("mem_mb", p.num("card_mb") + p.num("ram_mb"));
        models.push(o);
        double common = m.man.files[m.common].size / 1048576.0;
        for (auto& u : m.units) {   // the least useful setting: the common entry and the smallest unit
            double d = common + m.man.files[u.entry].size / 1048576.0;
            if (min_disk < 0 || d < min_disk) { min_disk = d; min_mem = d * 1.10; }
        }
    }
    if (min_disk >= 0) { minimum = J::obj(); minimum.set("disk_mb", std::round(min_disk * 10) / 10.0); minimum.set("mem_mb", std::round(min_mem * 10) / 10.0); }
    J out = J::obj(); out.set("models", models); out.set("minimum", minimum);
    return out;
}
