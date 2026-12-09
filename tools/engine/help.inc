// Help's check (docs/program-spec.md 44): what is read on this computer for the place Help. Nothing is sent to read it
// (HP-I1): the clock comes from the Date of answers the update check gets anyway (tufhttp.h), the card from DXGI as the
// diagnostics file reads it, the disk from Windows, the internet from Windows' own Network List Manager.

static Path g_help_fake;                 // --help-fake <file>: a test's stand-ins for any of the fields (HP-I4)

// section 97.4: a --help-fake file's `check` stands for state.get's (test_main MW24 draws F12 and F42 with it); --test only
// (HP-I4), and only state.get's answer: the install check itself, its event and IC-I1 are untouched
static bool help_fake_check(J& c) {
    if (!g_test || g_help_fake.empty()) return false;
    string t; J f;
    if (!read_file(g_help_fake, t) || !dn::parse(t, f) || !f.is_obj()) return false;
    const J* x = f.get("check");
    if (!x) return false;
    c = *x;
    return true;
}
static string help_internet() { return dnos::internet(); }   // os.h (51, step 5)
static J help_card() {
    J out;                                // null: no adapter but Windows' software one
    std::vector<dnos::Card> cs = dnos::cards();
    const int pc = planned_card(cs);     // 143.12: the card the planner reads, so Help names the same one
    if (pc < 0) return out;
    const dnos::Card& k = cs[(size_t)pc];
    out = J::obj(); out.set("name", k.name); out.set("driver", k.driver);
    out.set("mem_gb", (double)(long long)(k.own_bytes / 107374182.4 + 0.5) / 10.0);
    return out;
}
static string iso_of(long long t) {   // os.h's UTC calendar (51, step 5b)
    dnos::Utc g = dnos::utc_parts((double)t);
    char b[96]; snprintf(b, sizeof b, "%04d-%02d-%02dT%02d:%02d:%02dZ", g.year, g.month, g.day, g.hour, g.minute, g.second);
    return b;
}
static J help_check() {
    J r = J::obj();
    long long at = tufhttp::date_at.load(), off = tufhttp::date_off_s.load();
    if (at > 0) { J c = J::obj(); c.set("off_s", (double)off); c.set("at", iso_of(at)); r.set("clock", c); } else r.set("clock", J());
    r.set("card", help_card());
    dnos::Disk d = dnos::disk(P.data);
    J dk = J::obj(); dk.set("free_mb", d.known ? (double)(d.free >> 20) : 0.0);
    r.set("disk", dk);
    r.set("internet", help_internet());
    if (g_test && !g_help_fake.empty()) {   // a test's stand-ins, field by field
        string t; J f;
        if (read_file(g_help_fake, t) && dn::parse(t, f) && f.is_obj())
            for (auto& kv : f.o) if (kv.first == "clock" || kv.first == "card" || kv.first == "disk" || kv.first == "internet") r.set(kv.first, kv.second);
    }
    return r;
}
