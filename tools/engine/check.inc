// The install check (docs/program-spec.md 97.2-97.4 and 97.6-97.8, round P89; section 5.3, update-trust-spec 4f and
// UT-I10): at every start, before the profile is read and before any child of the network, the release's network files
// in {bin} against their signed `bin` targets (97.1) in the trusted metadata. A file found equal is kept in a record and
// not hashed again while its size, time and id stay (IC-I6); one that differs or is missing is fetched again online and
// put in place by a rename, never with unchecked bytes; a stray backend or llama library is moved aside, never deleted
// (IC-I3). Its reading is the engine's own: nothing in {bin} runs before it or by it (97.3.7).
// Round P90 adds the card's set (97.5 and 97.5a): the `cuda` targets wanted on a device with an NVIDIA card whose owner
// lets it be used, taken back from aside\cuda\ or from the updates' store, otherwise fetched by one job of the program's
// downloader (fetch.h) with the owner's yes where 97.5a asks for one; the aside folders' bounds (IC-I8).
// Included by dn_engine.cpp after update.inc (its metadata folder, its store, its mirrors and tuf.h's client) and before
// profile.inc (whose profile line says the check's result). Locks: g_up_mu while it runs (one check or refresh at a
// time), then g_mu only briefly, to publish its result and to start the children (update.inc's order). The card's job
// runs on its own thread with no lock held while bytes come; g_card_mu guards its few fields and is never held while
// g_up_mu or g_mu is taken.
#include "fetch.h"   // the program's downloader (section 45): the card's set is one of its jobs (97.5a)

static int64_t g_check_tg = 0;              // the targets version the last check read, 0 for none (g_up_mu)
static const double CK_WEEK = 7.0 * 86400;  // IC-I6: every file hashed in full at least once every 7 days
static const double CK_MONTH = 30.0 * 86400;   // IC-I8: a timestamped folder's life, and aside\cuda\'s with no NVIDIA card
static const uint64_t CK_ASIDE_MAX = 1ull << 30;   // IC-I8: the timestamped folders kept under 1 GB in all
static const unsigned CK_NVIDIA = 0x10de;   // 97.5a: the PCI vendor whose card takes the set

static string ck_lower(string s) { for (auto& ch : s) if (ch >= 'A' && ch <= 'Z') ch = (char)(ch - 'A' + 'a'); return s; }
static string ck_key(const string& n) { return string(dnos::system_id()) == "linux" ? n : ck_lower(n); }   // a name as the system compares it
// 97.3 step 3: a backend or llama library by its name's form: ggml*.dll, llama*.dll, cu*64_*.dll; libggml* and
// libllama* with .so or .dylib
static bool ck_library(const string& name) {
    string n = ck_lower(name);
    auto starts = [&n](const char* p) { return n.rfind(p, 0) == 0; };
    if (ends_with(n, ".dll")) return starts("ggml") || starts("llama") || (starts("cu") && n.find("64_") != string::npos);
    if (starts("libggml") || starts("libllama")) return ends_with(n, ".so") || ends_with(n, ".dylib") || n.find(".so.") != string::npos;
    return false;
}

// a file of {bin}, its target's path, its signed SHA-256 and length; for a `cuda` target also the name the mirrors give
// it (tuf.h's download names it so) and its signed chunks (97.5a: custom.chunk and custom.chunks; chunk 0 when absent or
// not whole, which the card's download refuses)
struct CkWant { string name, path, sha, tname; int64_t len = -1; uint64_t chunk = 0; std::vector<string> chunks; };
static string ck_prefix() { return string("bin/") + dnos::bin_form() + "/" + rep_release() + "/"; }
// 98.1 (MB-I1): a set file is code when its name has no '.' or ends in .dylib. Code lies in {bin} (a Mac bundle's
// Contents/MacOS), everything else in release_files({bin}) (its Contents/Resources); on Windows and Linux the two are one
static bool ck_code_name(const string& n) {
    return n.find('.') == string::npos || (n.size() > 6 && n.compare(n.size() - 6, 6, ".dylib") == 0);
}
static Path ck_place(const string& name) { return dnos::join(ck_code_name(name) ? g_bin : dnos::release_files(g_bin), W(name)); }
static string ck_cuda_form() { return string("cuda/") + dnos::bin_form() + "/"; }   // 97.1: cuda/<form>/<version>/<name>
static bool ck_hex64(const string& s) {
    if (s.size() != 64) return false;
    for (char ch : s) if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) return false;
    return true;
}
// one target of the kind and version asked (97.3 step 1): its name after the prefix, its length and SHA-256 when they can
// be checked (IC-I2: a target that cannot be checked is wanted all the same and never found equal)
static bool ck_want_of(const string& path, const string& name, const tuf::V& t, CkWant& w) {
    if (name.empty() || name.find('/') != string::npos) return false;   // a deeper path is no file of {bin} (its names have no folder)
    w = CkWant(); w.path = path; w.name = name; w.tname = path;
    bool plain = name.find('\\') == string::npos && name.find(':') == string::npos && name != "." && name != "..";
    const tuf::V* l = t.get("length");
    const tuf::V* hs = t.get("hashes");
    const tuf::V* h = hs ? hs->get("sha256") : nullptr;
    if (plain && l && l->is(tuf::V::INT) && l->i >= 0 && h && h->is(tuf::V::STR) && h->s.size() == 64) { w.len = l->i; w.sha = ck_lower(h->s); }
    return true;
}
// 97.3 step 1: every `bin` target of this form and this release (bin/<form>/<version>/<name>, custom.kind "bin",
// custom.version the release's)
static std::vector<CkWant> ck_wanted(const tuf::Meta& tg) {
    std::vector<CkWant> out;
    const tuf::V* ts = tg.sg ? tg.sg->get("targets") : nullptr;
    if (!ts || !ts->is(tuf::V::OBJ)) return out;
    const string pre = ck_prefix(), ver = rep_release();
    for (auto& kv : ts->o) {
        const string& path = kv.first;
        if (path.size() <= pre.size() || path.compare(0, pre.size(), pre) != 0) continue;
        const tuf::V* cu = kv.second.get("custom");
        const tuf::V* k = cu ? cu->get("kind") : nullptr;
        const tuf::V* v = cu ? cu->get("version") : nullptr;
        if (!k || !k->is(tuf::V::STR) || k->s != "bin" || !v || !v->is(tuf::V::STR) || v->s != ver) continue;
        CkWant w;
        if (ck_want_of(path, path.substr(pre.size()), kv.second, w)) out.push_back(w);
    }
    return out;
}
static bool ck_names_release(const tuf::Meta& tg) { return !ck_wanted(tg).empty(); }
// 97.5a: the `cuda` targets of this form (custom.kind "cuda"): of this release only (the set wanted), or of any release
// (the known files of 97.3 step 3). A wanted one carries its mirrors' name (consistent snapshots: <first hash>.<name>,
// as tuf.h's download) and its chunks, checked to tile its length (64 KiB to fetch.h's MAX_CHUNK each)
static std::vector<CkWant> ck_cuda_targets(const tuf::Meta& root, const tuf::Meta& tg, bool this_release) {
    std::vector<CkWant> out;
    const tuf::V* ts = tg.sg ? tg.sg->get("targets") : nullptr;
    if (!ts || !ts->is(tuf::V::OBJ) || !*dnos::bin_form()) return out;
    const string pre = ck_cuda_form(), ver = rep_release();
    const tuf::V* cs = root.sg ? root.sg->get("consistent_snapshot") : nullptr;
    const bool consistent = cs && cs->is(tuf::V::BOOL) && cs->b;
    for (auto& kv : ts->o) {
        const string& path = kv.first;
        if (path.size() <= pre.size() || path.compare(0, pre.size(), pre) != 0) continue;
        const tuf::V* cu = kv.second.get("custom");
        const tuf::V* k = cu ? cu->get("kind") : nullptr;
        const tuf::V* v = cu ? cu->get("version") : nullptr;
        if (!k || !k->is(tuf::V::STR) || k->s != "cuda" || !v || !v->is(tuf::V::STR)) continue;
        const string rest = path.substr(pre.size());
        const size_t sl = rest.find('/');
        if (sl == string::npos || rest.substr(0, sl) != v->s || (this_release && v->s != ver)) continue;
        CkWant w;
        if (!ck_want_of(path, rest.substr(sl + 1), kv.second, w)) continue;
        if (this_release) {
            const tuf::V* hs = kv.second.get("hashes");
            if (consistent && hs && hs->is(tuf::V::OBJ) && !hs->order.empty()) {
                const tuf::V* h0 = hs->get(hs->order.front());
                const size_t ps = path.rfind('/');
                w.tname = path.substr(0, ps + 1) + (h0 && h0->is(tuf::V::STR) ? h0->s : string()) + "." + path.substr(ps + 1);
            }
            const tuf::V* c = cu->get("chunk");
            const tuf::V* cl = cu->get("chunks");
            if (w.len >= 0 && c && c->is(tuf::V::INT) && c->i >= 65536 && (uint64_t)c->i <= dnfetch::MAX_CHUNK && cl && cl->is(tuf::V::ARR)) {
                const uint64_t n = ((uint64_t)w.len + (uint64_t)c->i - 1) / (uint64_t)c->i;
                bool ok = cl->a.size() == n;
                for (size_t i = 0; ok && i < cl->a.size(); i++) ok = cl->a[i].is(tuf::V::STR) && ck_hex64(cl->a[i].s);
                if (ok) { w.chunk = (uint64_t)c->i; for (auto& x : cl->a) w.chunks.push_back(x.s); }
            }
        }
        out.push_back(w);
    }
    return out;
}

// 97.2: the trusted root and the newest trusted targets.json of the metadata folder, verified at this use: the root by
// its own keys, the targets by a threshold of the root's targets keys (42.2's signature rules); the expiry is not
// checked (this is the install's integrity, not freshness: 4f), nor the public log (the refresh's). 1: no root.json (no
// check: a lab build); 2: a root or targets that cannot be trusted, or none; 0: both trusted
static int ck_trusted(tuf::Meta& root, tuf::Meta& tg) {
    string r, t; tuf::Err e;
    Path rp = dnos::join(up_meta(), DN_T("root.json"));
    if (!dnos::exists(rp)) return 1;
    if (!read_file(rp, r, 1 << 19) || !tuf::load(r, "root", root, e) || !tuf::root_shape(root, e) || !tuf::signed_by(*root.sg, "root", root, e, "its own")) return 2;
    if (!read_file(dnos::join(up_meta(), DN_T("targets.json")), t, 5000000) || !tuf::load(t, "targets", tg, e) ||
        !tuf::signed_by(*root.sg, "targets", tg, e, "the trusted root")) return 2;
    return 0;
}

// the record (97.3 step 2): <data>/releases/<version>/checked.json, each file last found equal: its size, time, id, the
// signed SHA-256 it was found equal to, and its last full hash's time
static Path ck_dir() { return dnos::join(P.data, DN_T("releases"), W(rep_release())); }
static Path ck_record() { return dnos::join(ck_dir(), DN_T("checked.json")); }
static Path ck_card_aside() { return dnos::join(P.data, DN_T("releases"), DN_T("aside"), DN_T("cuda")); }   // 97.3 step 3: one for every release
static Path ck_card_seen() { return dnos::join(P.data, DN_T("releases"), DN_T("aside"), DN_T("card-seen.txt")); }   // IC-I8: when an NVIDIA card was last seen
static Path ck_store_file(const string& sha) { return dnos::join(up_store(), W(sha.substr(0, 2)), W(sha)); }   // fetch.h's store_path
// E6 (exit 7, `repair`): the record cleared, so the next check hashes every file (IC-I6); g_mu held (on_exit's)
static void check_forget() {
    if (dnos::exists(ck_record())) write_atomic(ck_record(), "{\"files\":{}}\n");
}

// 97.3 step 2: the file's length and SHA-256 against the signed ones, reading at most the signed length and one byte more
static bool ck_equal(const Path& p, const CkWant& w) {
    if (w.len < 0) return false;
    dnos::File f;
    if (!f.open_read(p)) return false;
    dnos::Hash h;
    std::vector<char> buf(1 << 20);
    const uint64_t cap = (uint64_t)w.len + 1;
    uint64_t total = 0;
    while (total < cap) {
        size_t got = 0, want = (size_t)std::min<uint64_t>((uint64_t)buf.size(), cap - total);
        if (!f.read(buf.data(), want, got)) return false;
        if (got == 0) break;
        h.add(buf.data(), got); total += got;
    }
    return total == (uint64_t)w.len && h.hex() == w.sha;
}
// 97.3 step 3: a known file is the bytes of one of these targets (its name's, of any release): hashed only when its size
// is one of theirs, and once
static bool ck_known_bytes(const Path& p, const std::vector<CkWant>& ts) {
    const int64_t sz = dnos::size(p);
    const CkWant* first = nullptr;
    for (auto& t : ts) if (t.len == sz && sz >= 0) { first = &t; break; }
    if (!first) return false;
    dnos::File f;
    if (!f.open_read(p)) return false;
    dnos::Hash h; std::vector<char> buf(1 << 20); size_t got = 0; uint64_t total = 0;
    while (f.read(buf.data(), buf.size(), got) && got) { h.add(buf.data(), got); total += got; if (total > (uint64_t)sz) return false; }
    const string hex = h.hex();
    for (auto& t : ts) if (t.len == sz && t.sha == hex) return true;
    return false;
}
// 97.3 step 2, online: the target fetched again (42.2 step 6: its length and every hash checked, F1), kept in the store,
// then put in place through a temporary name and a rename (os.h's place_file); false when the fetch or the placing fails,
// the old file then as it was
static bool ck_repair(tuf::Client& c, const CkWant& w, const Path& p) {
    if (sys_install()) { LOG.line("CHECK", w.name + ": not installed again here: the system's package owns the folder; reinstall it (99.6)"); return false; }   // SY-I5
    string bytes; tuf::Err e;
    if (w.len < 0 || !c.download(w.path, bytes, e)) return false;
    dnos::make_dir(up_dir()); dnos::make_dir(up_store());
    if (!write_atomic(dnos::join(up_store(), W(w.sha)), bytes) || !dnos::place_file(p, bytes)) {
        LOG.line("CHECK", w.name + ": not put in place: the disk (F07)");
        return false;
    }
    LOG.line("CHECK", w.name + ": installed again");
    return true;
}
// 97.3 step 3: a stray moved into the check's aside folder, never deleted (IC-I3): renamed, or on another disk copied,
// its size checked, and only then let go from {bin}
static bool ck_aside(const Path& from, const Path& dir, const Path& name) {
    dnos::mkdirs(dir);
    Path to = dnos::join(dir, name);
    if (dnos::exists(to)) return false;
    if (dnos::rename_over(from, to)) return true;
    if (!dnos::copy_file(from, to) || dnos::size(to) != dnos::size(from)) return false;
    return dnos::remove(from);
}
// 97.3 step 3: a known `cuda` file to aside\cuda\<name>, replacing a file of its name there (one per name, IC-I8)
static bool ck_to_card_aside(const Path& from, const Path& name) {
    const Path dir = ck_card_aside();
    dnos::mkdirs(dir);
    const Path to = dnos::join(dir, name);
    if (dnos::rename_over(from, to)) return true;
    if (!dnos::copy_file(from, to) || dnos::size(to) != dnos::size(from)) { dnos::remove(to); return false; }
    return dnos::remove(from);
}
// 97.5a: a checked file (aside\cuda\'s, or the store's) into {bin}: renamed into a temporary name beside its place (or
// copied, on another disk), checked there, then renamed in (IC-I3: never unchecked bytes in {bin}). The source is let go
// only once its bytes are in place; a copy that is not the target's bytes is dropped, and so is a store file that gave it
static bool ck_move_in(const Path& from, const Path& p, const CkWant& w, bool from_store) {
    if (w.len < 0 || dnos::size(from) != w.len) return false;
    const Path tmp = p + DN_T(".dn-new");
    dnos::remove(tmp);
    bool moved = dnos::rename_over(from, tmp);
    if (!moved && !dnos::copy_file(from, tmp)) { dnos::remove(tmp); LOG.line("CHECK", w.name + ": not put in place: the disk (F07)"); return false; }
    if (!ck_equal(tmp, w)) {
        dnos::remove(tmp);
        if (!moved && from_store) dnos::remove(from);
        LOG.line("CHECK", w.name + string(from_store ? ": the store's copy is not the release's; it is fetched again" : ": the aside copy is not the release's"));
        return false;
    }
    if (!dnos::rename_over(tmp, p)) {
        if (moved) dnos::rename_over(tmp, from); else dnos::remove(tmp);
        LOG.line("CHECK", w.name + ": not put in place: the disk (F07)");
        return false;
    }
    if (!moved) dnos::remove(from);
    return true;
}
static string ck_stamp() {   // the aside folder's name: the UTC time, a file name on every system
    dnos::Utc t = dnos::utc_parts(unix_now());
    char b[96];
    snprintf(b, sizeof b, "%04d%02d%02dT%02d%02d%02dZ", t.year, t.month, t.day, t.hour, t.minute, t.second);
    return b;
}
// a stamp's time (UTC seconds), -1 for a name that is not one (the civil date's days, as utc_parts reversed)
static double ck_stamp_time(const string& s) {
    int y, mo, d, h, mi, se;
    if (s.size() != 16 || s[8] != 'T' || s[15] != 'Z' || sscanf(s.c_str(), "%4d%2d%2dT%2d%2d%2dZ", &y, &mo, &d, &h, &mi, &se) != 6) return -1;
    if (mo < 1 || mo > 12 || d < 1 || d > 31 || h > 23 || mi > 59 || se > 60) return -1;
    const int64_t yy = y - (mo <= 2), era = (yy >= 0 ? yy : yy - 399) / 400, yoe = yy - era * 400;
    const int64_t doy = (153 * (mo + (mo > 2 ? -3 : 9)) + 2) / 5 + d - 1, doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return (double)((era * 146097 + doe - 719468) * 86400 + h * 3600 + mi * 60 + se);
}
// IC-I8: a folder of the engine's own data removed with what it holds (the aside folders only)
static uint64_t ck_tree_bytes(const Path& dir) {
    uint64_t n = 0;
    for (auto& e : dnos::list_dir(dir)) n += e.dir ? ck_tree_bytes(dnos::join(dir, e.name)) : e.size;
    return n;
}
static void ck_remove_tree(const Path& dir) {
    for (auto& e : dnos::list_dir(dir)) { const Path p = dnos::join(dir, e.name); if (e.dir) ck_remove_tree(p); else dnos::remove(p); }
    dnos::remove_dir(dir);
}

// 97.4: state.get's `check`, the failed names at most 8
static J ck_obj(const char* state, const char* why, const std::vector<string>& files) {
    J o = J::obj();
    o.set("state", state);
    o.set("why", why ? J(why) : J());
    J f = J::arr();
    for (size_t i = 0; i < files.size() && i < 8; i++) f.push(files[i]);
    o.set("files", f);
    return o;
}

// ---------------------------------------------------------------- the card's set (97.5, 97.5a; round P90)
// the device takes the set when one of its cards is NVIDIA's and the owner lets the card be used (section 67). A test's
// --fake-sensors `card_vendor` (a number) stands for the cards' vendor under --test (a device with none counts as one)
static bool ck_nvidia() {
    if (g_test && !g_fake_sensors.empty()) {
        string text; J f;
        if (read_file(g_fake_sensors, text) && dn::parse(text, f) && f.is_obj() && f.get("card_vendor") && f.get("card_vendor")->is_num())
            return (unsigned)f.num("card_vendor", 0) == CK_NVIDIA;
    }
    for (auto& c : dnos::cards()) if (c.vendor == CK_NVIDIA) return true;
    return false;
}
// the card's part of the last check (g_up_mu): whether the set is taken, the wanted files still missing and their bytes,
// whether files were put in place, the set's licence texts (CR4), and the targets version it read
struct CkCard { bool takes = false, placed = false; std::vector<CkWant> missing, texts; uint64_t missing_bytes = 0; int64_t tg = 0; };
static CkCard g_ck_card;
static bool g_card_kept = false;   // 97.5b R2: the set kept aside for the rollback handed to the frame (memory only: until this
                                   // engine stops nothing takes it back or moves it; a new start decides anew) (g_up_mu)
static const char* CK_TEXTS[] = {"NVIDIA-LICENSE-cudart.txt", "NVIDIA-LICENSE-cublas.txt", "CCCL-LICENSE.txt"};   // cuda-redistribution.md 4

// 97.5a "At the check": the `cuda` files of {bin}. Taken: each wanted file found equal (or by its record) is kept; one
// whose bytes differ goes aside first (CS-I3: a known one to aside\cuda\, IC-I8, another to the timestamped folder). A
// file not in place is looked for in aside\cuda\ (its size and SHA-256) and in the store (its length; its bytes checked
// as it is moved in). The set goes in whole or not at all: only when every such file is found are they put in place;
// otherwise each stays where it is, and the ones found nowhere are left to the card's download (their bytes its figure).
// Not taken, and for files that are not wanted: a known `cuda` file goes to aside\cuda\ ("kept aside for the card").
// Missing files never fail the check (97.3 step 5); a file of wrong bytes that cannot be moved does (CS-I3)
static void ck_cuda_pass(const tuf::Meta& root, const tuf::Meta& tg, bool takes, const Path& bin, const J* old, J& files, std::set<string>& wanted,
                         const Path& aside, std::vector<string>& bad, int& hashed, int& changes, CkCard& out) {
    out = CkCard(); out.tg = tg.version;
    const std::vector<CkWant> want = takes ? ck_cuda_targets(root, tg, true) : std::vector<CkWant>();
    out.takes = takes && !want.empty();   // a form with no `cuda` target takes nothing, whatever its card (97.5a)
    if (g_card_kept) { for (auto& w : want) wanted.insert(ck_key(w.name)); return; }   // 97.5b R2: nothing moved until this engine stops
    std::map<string, std::vector<CkWant>> known;
    for (auto& t : ck_cuda_targets(root, tg, false)) known[ck_key(t.name)].push_back(t);
    const double now = unix_now();
    auto keep = [&](const CkWant& w, const Path& p) {   // the record's line of a file found equal or put in place
        uint64_t size = 0; string tm, id;
        if (!dnos::file_stamp(p, size, tm, id)) return;
        J ent = J::obj();
        ent.set("size", (double)size); ent.set("time", tm); ent.set("id", id); ent.set("sha256", w.sha); ent.set("hashed", now);
        files.set(w.name, ent);
    };
    std::vector<std::pair<CkWant, int>> absent;   // a wanted file not in place: 1 in aside\cuda\, 2 in the store, 0 nowhere
    for (auto& w : want) {
        wanted.insert(ck_key(w.name));
        for (auto* tn : CK_TEXTS) if (ck_key(w.name) == ck_key(tn)) out.texts.push_back(w);
        const Path p = dnos::join(bin, W(w.name));
        uint64_t size = 0; string tm, id;
        bool there = dnos::file_stamp(p, size, tm, id);
        const J* r = old ? old->get(w.name) : nullptr;
        const double at = r && r->is_obj() ? r->num("hashed", -1) : -1;
        if (there && r && r->is_obj() && w.len >= 0 && (int64_t)size == w.len && r->num("size", -1) == (double)size && r->str("time") == tm && r->str("id") == id &&
            r->str("sha256") == w.sha && at >= 0 && now - at < CK_WEEK && at <= now + 86400) {   // IC-I6: taken from its record
            files.set(w.name, *r);
            continue;
        }
        bool good = false;
        if (there) { hashed++; good = ck_equal(p, w); }
        if (good) { keep(w, p); continue; }
        const Path a = dnos::join(ck_card_aside(), W(w.name));
        const bool a_good = dnos::exists(a) && dnos::size(a) == w.len && ck_equal(a, w);   // the wanted bytes waiting in the card's aside folder (97.5b R3)
        if (there) {   // CS-I3: a file of other bytes never stays where a member loads it
            auto it = known.find(ck_key(w.name));
            const bool kn = it != known.end() && !a_good && ck_known_bytes(p, it->second);   // 97.5b R3: never over a wanted copy
            if (kn ? ck_to_card_aside(p, W(w.name)) : ck_aside(p, aside, W(w.name))) { LOG.line("CHECK", w.name + (kn ? ": kept aside for the card" : ": moved aside")); changes++; }
            else { bad.push_back(w.name); continue; }
        }
        int where = 0;
        if (a_good) where = 1;
        else if (!w.sha.empty() && w.len >= 0 && dnos::size(ck_store_file(w.sha)) == w.len) where = 2;
        absent.push_back({w, where});
    }
    bool whole = true;
    for (auto& x : absent) if (!x.second) whole = false;
    if (whole)   // a copy that turns out not the release's is fetched again (the others stay in place: their bytes are)
        for (auto& x : absent) {
            const CkWant& w = x.first;
            const Path p = dnos::join(bin, W(w.name));
            if (x.second == 1 ? ck_move_in(dnos::join(ck_card_aside(), W(w.name)), p, w, false) : ck_move_in(ck_store_file(w.sha), p, w, true)) {
                LOG.line("CHECK", w.name + (x.second == 1 ? ": taken back" : ": installed from the store"));
                changes++; out.placed = true; keep(w, p);
            } else x.second = 0;
        }
    for (auto& x : absent) if (!x.second) { out.missing.push_back(x.first); out.missing_bytes += x.first.len > 0 ? (uint64_t)x.first.len : 0; }
    for (auto& de : dnos::list_dir(bin)) {   // 97.3 step 3, IC-I8: a known `cuda` file not wanted never goes to a timestamped folder
        const string n = U(de.name);
        if (de.dir || wanted.count(ck_key(n))) continue;
        auto it = known.find(ck_key(n));
        if (it == known.end() || !ck_known_bytes(dnos::join(bin, de.name), it->second)) continue;
        if (ck_to_card_aside(dnos::join(bin, de.name), de.name)) { LOG.line("CHECK", n + ": kept aside for the card"); changes++; }
        else LOG.line("CHECK", n + ": could not be kept aside for the card; it stays, unused (the card's set is not taken)");
    }
}
// IC-I8, after the check's moves: aside\cuda\ holds only the wanted set's bytes while it is wanted, and leaves after 30
// days with no NVIDIA card; the timestamped folders leave after 30 days and are kept under 1 GB in all, the newest (this
// check's own) never counted out by size
// 97.5b R1: during an update's trial (TRYING, or ROLLING_BACK), the set of the release it would roll back to (42.4b's
// `from`), while the trusted targets list it; empty otherwise (g_up_mu held)
static std::vector<CkWant> ck_trial_set(const tuf::Meta& root, const tuf::Meta& tg) {
    std::vector<CkWant> out;
    const string st = g_up.str("state", ""), from = g_up.str("from", "");
    if ((st != "TRYING" && st != "ROLLING_BACK") || from.empty() || from == rep_release()) return out;
    const string pre = ck_cuda_form() + from + "/";
    for (auto& t : ck_cuda_targets(root, tg, false)) if (t.path.rfind(pre, 0) == 0) out.push_back(t);
    return out;
}
static void ck_bounds(bool nvidia, bool takes, const tuf::Meta& root, const tuf::Meta& tg) {
    const double now = unix_now();
    const Path ca = ck_card_aside();
    if (takes && dnos::exists(ca)) {
        std::map<string, CkWant> want;
        for (auto& w : ck_cuda_targets(root, tg, true)) want[ck_key(w.name)] = w;
        std::map<string, CkWant> trial;   // 97.5b R1
        for (auto& w : ck_trial_set(root, tg)) trial[ck_key(w.name)] = w;
        for (auto& e : dnos::list_dir(ca)) {
            const string n = U(e.name);
            const Path p = dnos::join(ca, e.name);
            auto it = want.find(ck_key(n));
            if (!e.dir && it != want.end() && (int64_t)e.size == it->second.len && ck_equal(p, it->second)) continue;
            auto tr = trial.find(ck_key(n));
            if (!e.dir && tr != trial.end() && (int64_t)e.size == tr->second.len && ck_equal(p, tr->second)) continue;   // kept for the rollback
            if (e.dir) ck_remove_tree(p); else dnos::remove(p);
            LOG.line("CHECK", n + ": removed from the card's aside folder (another release's bytes; IC-I8)");
        }
    }
    string seen;
    const double last = read_file(ck_card_seen(), seen, 64) ? atof(seen.c_str()) : -1;
    if (nvidia) { if (last < 0 || now - last > 86400 || last > now + 86400) { dnos::mkdirs(dnos::parent(ck_card_seen())); write_atomic(ck_card_seen(), std::to_string((long long)now) + "\n"); } }
    else if (dnos::exists(ca)) {
        if (last < 0) { dnos::mkdirs(dnos::parent(ck_card_seen())); write_atomic(ck_card_seen(), std::to_string((long long)now) + "\n"); }   // the 30 days start now
        else if (now - last > CK_MONTH) { ck_remove_tree(ca); dnos::remove(ck_card_seen()); LOG.line("CHECK", "the card's aside folder removed: no NVIDIA card for 30 days (IC-I8)"); }
    }
    struct Old { double t; Path dir; uint64_t bytes; string name; };
    std::vector<Old> olds;
    const Path rel = dnos::join(P.data, DN_T("releases"));
    for (auto& r : dnos::list_dir(rel)) {
        if (!r.dir) continue;
        const Path ad = dnos::join(rel, r.name, DN_T("aside"));
        for (auto& s : dnos::list_dir(ad)) {
            const double t = s.dir ? ck_stamp_time(U(s.name)) : -1;
            if (t < 0) continue;
            const Path d = dnos::join(ad, s.name);
            if (now - t > CK_MONTH) { ck_remove_tree(d); LOG.line("CHECK", "aside " + U(r.name) + "/" + U(s.name) + ": removed after 30 days (IC-I8)"); continue; }
            olds.push_back({t, d, ck_tree_bytes(d), U(r.name) + "/" + U(s.name)});
        }
    }
    std::sort(olds.begin(), olds.end(), [](const Old& a, const Old& b) { return a.t < b.t; });
    uint64_t total = 0;
    for (auto& o : olds) total += o.bytes;
    for (size_t i = 0; i + 1 < olds.size() && total > CK_ASIDE_MAX; i++) {
        ck_remove_tree(olds[i].dir); total -= olds[i].bytes;
        LOG.line("CHECK", "aside " + olds[i].name + ": removed, the aside folders over 1 GB (IC-I8)");
    }
}

// one check (97.3); g_up_mu held. online: a refresh's client, or null at the start, where one is made from the trusted
// metadata when a mirror is configured (none: offline). Its lines are 97.6's: names only, no hash, no path (IC-I5)
static J check_run(tuf::Client* online) {
    tuf::Meta root, tg;
    const int trust = ck_trusted(root, tg);
    g_ck_card = CkCard();
    if (trust == 1) { g_check_tg = 0; LOG.line("CHECK", "off: no trusted root (a lab build)"); return ck_obj("off", nullptr, {}); }
    g_check_tg = trust == 0 ? tg.version : 0;
    std::vector<CkWant> want;
    if (trust == 0) want = ck_wanted(tg);
    if (want.empty()) { LOG.line("CHECK", "waiting: no signed targets name this release"); return ck_obj("waiting", "no_targets", {}); }   // IC-I2
    tuf::Client own;
    tuf::Client* cl = online;
    if (!cl && up_mirrors_ok()) {   // the start's: the trusted targets and the mirrors, nothing refreshed
        for (auto& m : g_up_mirrors) { own.mirrors.push_back(m + "metadata/"); own.target_bases.push_back(m + "targets/"); }
        own.now = (int64_t)time(nullptr);
        own.first = g_up_first;
        own.fetch = [](const string& url, size_t max, string& body) { return tufhttp::get(url, max, body); };
        own.root = root; own.tg = tg; own.have_tg = true;
        cl = &own;
    }
    const Path bin = g_bin;   // 98.5: the code folder, where the strays and the card's set lie; each wanted file at ck_place
    dnos::make_dir(dnos::join(P.data, DN_T("releases"))); dnos::make_dir(ck_dir());
    string rt; J rec;
    const J* old = read_file(ck_record(), rt, 1 << 20) && dn::parse(rt, rec) && rec.is_obj() ? rec.get("files") : nullptr;
    if (old && !old->is_obj()) old = nullptr;
    J files = J::obj();
    std::set<string> wanted;
    std::vector<string> bad;
    int hashed = 0, changes = 0;
    const double now = unix_now();
    for (auto& w : want) {
        wanted.insert(ck_key(w.name));
        Path p = ck_place(w.name);
        uint64_t size = 0; string tm, id;
        bool there = dnos::file_stamp(p, size, tm, id);
        const J* r = old ? old->get(w.name) : nullptr;
        const double at = r && r->is_obj() ? r->num("hashed", -1) : -1;
        if (there && r && r->is_obj() && w.len >= 0 && (int64_t)size == w.len && r->num("size", -1) == (double)size && r->str("time") == tm && r->str("id") == id &&
            r->str("sha256") == w.sha && at >= 0 && now - at < CK_WEEK && at <= now + 86400) {   // IC-I6: taken from its record
            files.set(w.name, *r);
            continue;
        }
        bool good = false;
        if (there) { hashed++; good = ck_equal(p, w); }
        if (!good && cl && ck_repair(*cl, w, p)) { good = true; changes++; }
        if (!good) { bad.push_back(w.name); continue; }
        if (dnos::file_stamp(p, size, tm, id)) {
            J ent = J::obj();
            ent.set("size", (double)size); ent.set("time", tm); ent.set("id", id); ent.set("sha256", w.sha); ent.set("hashed", now);
            files.set(w.name, ent);
        }
    }
    const Path aside = dnos::join(ck_dir(), DN_T("aside"), W(ck_stamp()));
    const bool nvidia = ck_nvidia(), takes = nvidia && g_use_card.load() && !sys_install();   // 99.11: no card's set in a system's folder (named)
    const size_t bin_files = files.o.size();
    ck_cuda_pass(root, tg, takes, bin, old, files, wanted, aside, bad, hashed, changes, g_ck_card);   // 97.5a
    for (auto& de : dnos::list_dir(bin)) {
        const string n = U(de.name);
        if (de.dir || !ck_library(n) || wanted.count(ck_key(n))) continue;
        if (ck_aside(dnos::join(bin, de.name), aside, de.name)) { LOG.line("CHECK", n + ": moved aside"); changes++; }
        else bad.push_back(n);
    }
    ck_bounds(nvidia, takes, root, tg);   // IC-I8
    if (!old || dn::dump(*old) != dn::dump(files)) {
        J nrec = J::obj(); nrec.set("release", rep_release()); nrec.set("files", files);
        write_atomic(ck_record(), dn::dump(nrec) + "\n");
    }
    if (!bad.empty()) {
        string names;
        for (auto& b : bad) names += (names.empty() ? "" : ", ") + b;
        LOG.line("CHECK", "failed: " + names + " (files)");
        return ck_obj("failed", "files", bad);
    }
    if (changes) return ck_obj("repaired", nullptr, {});   // each change said on its own line
    const size_t cuda_files = files.o.size() - bin_files;
    LOG.line("CHECK", "ok (" + std::to_string(want.size()) + " files" + (cuda_files ? " and " + std::to_string(cuda_files) + " of the card's set" : string()) + "; " +
             std::to_string(hashed) + " hashed, the others by their record)");
    return ck_obj("ok", nullptr, {});
}

// g_mu held: the check let the children of the network start (ok, repaired), or holds them (IC-I1: failed, waiting)
static bool check_passed() { const string s = g_check.str("state"); return s == "ok" || s == "repaired"; }
static bool check_blocks() { const string s = g_check.str("state"); return s == "failed" || s == "waiting"; }
static string check_what() { return "CHECK (" + g_check.str("why") + ")"; }   // DEGRADED's what (97.3 step 5, 97.2)

// ---- the card's state and its job (97.5a "Its states" and "The card's download")
static J g_card;                            // state.get's check.card: null until the first check ends (g_mu)
static std::mutex g_card_mu;                // the job's fields below; never held while g_up_mu or g_mu is taken
static bool g_card_busy = false, g_card_again = false;   // a job runs; the decision to be taken again when it ends
static std::atomic<bool> g_card_stop{false};   // fetch.h's stop: checked at every chunk's edge (the card switch, the engine's stop)
static uint64_t g_card_yes = 0;             // the owner's yes: the figure it named, for g_card_yes_rel's set (memory only:
static string g_card_yes_rel;               // a new start asks again for what is left, the safe side for a metered line)
static uint64_t g_card_pub = 0;             // the last progress published (mono ms): at most every 2 s while fetching
static int64_t g_card_failed_tg = -1;       // the targets version a `failed` was decided on: a newer one tries again

static void ck_publish(const J& o) {   // 97.4's event, the card's state in it (g_mu taken here)
    std::lock_guard<std::mutex> g(g_mu);
    g_check = o;
    if (g_check.is_obj()) g_check.set("card", g_card);
    notify("check", g_check);
}
static J card_obj(const char* state, uint64_t mb, uint64_t done_mb, const char* why) {
    J o = J::obj();
    o.set("state", state); o.set("mb", (double)mb); o.set("done_mb", (double)done_mb); o.set("why", why ? J(why) : J());
    return o;
}
static void card_set(const J& c) {   // g_mu taken here: the state, and the event when it changed
    std::lock_guard<std::mutex> g(g_mu);
    if (dn::dump(g_card) == dn::dump(c)) return;
    g_card = c;
    if (g_check.is_obj()) { g_check.set("card", g_card); notify("check", g_check); }
}
static int card_restart_members();          // profile.inc: each running member started again once no answer of its model is written (CK-E3)
static void card_recheck();
static void card_job(std::vector<dnfetch::Entry> es, uint64_t total, uint64_t mb);

// after a check or a recheck (g_up_mu held): none, ok, asking, or the job started (fetching)
static void card_decide() {
    const CkCard& k = g_ck_card;
    if (!k.takes) {
        { std::lock_guard<std::mutex> j(g_card_mu); if (g_card_busy) { g_card_stop = true; } }
        card_set(card_obj("none", 0, 0, nullptr));
        return;
    }
    if (k.missing.empty()) {
        card_set(card_obj("ok", 0, 0, nullptr));
        if (k.placed) {
            int n;
            { std::lock_guard<std::mutex> g(g_mu); n = card_restart_members(); }
            LOG.line("CARD", "set in place: " + std::to_string(n) + " member(s) to start again");
        }
        return;
    }
    const uint64_t mb = (k.missing_bytes + (1u << 20) - 1) >> 20;
    if (!g_up_first_done) { card_set(card_obj("waiting", mb, 0, nullptr)); return; }   // 42.4: nothing fetched before the first run is finished
    if (g_up.str("state", "") == "ROLLING_BACK") { card_set(card_obj("waiting", mb, 0, nullptr)); return; }   // 97.5b R4: nothing for a release that is leaving
    {
        std::lock_guard<std::mutex> j(g_card_mu);
        if (g_card_busy) { if (g_card_stop) g_card_again = true; return; }   // a running job goes on; a stopping one decides again at its end
    }
    for (auto& w : k.missing) if (w.chunk == 0 || w.len < 0) {   // CS-I5: a target with no chunks is never fetched
        LOG.line("CARD", "set: failed (target): " + w.name + " has no signed chunks");
        g_card_failed_tg = k.tg;
        card_set(card_obj("failed", mb, 0, "target"));
        return;
    }
    bool ask;
    { std::lock_guard<std::mutex> g(g_mu); ask = up_mode() == "ask" || share_obj().flag("metered"); }
    const bool yes = g_card_yes_rel == rep_release() && g_card_yes >= mb;
    if (ask && !yes) {   // CS-I2: nothing fetched before a yes that names the figure shown
        J was; { std::lock_guard<std::mutex> g(g_mu); was = g_card; }
        if (was.str("state") != "asking" || was.num("mb", -1) != (double)mb) LOG.line("CARD", "set: asking " + std::to_string(mb) + " MB");
        card_set(card_obj("asking", mb, 0, nullptr));
        return;
    }
    std::vector<dnfetch::Entry> es;
    for (auto& w : k.missing) {
        dnfetch::Entry e; e.path = w.name; e.sha = w.sha; e.size = (uint64_t)w.len; e.chunk = w.chunk; e.chunks = w.chunks;
        const size_t n = g_up_mirrors.size();
        for (size_t i = 0; i < n; i++) {   // the mirrors' order, the one that answered last first (42.1's rule 2)
            dnfetch::Src s; s.url = g_up_mirrors[(g_up_first + i) % n] + "targets/" + w.tname;
            dnfetch::Url u;
            if (dnfetch::crack(s.url, u)) { s.allow.insert(u.host); e.sources.push_back(s); }
        }
        es.push_back(e);
    }
    if (es.empty() || es[0].sources.empty()) { card_set(card_obj("waiting", mb, 0, nullptr)); return; }   // no mirror: tried again at a refresh
    {
        std::lock_guard<std::mutex> j(g_card_mu);
        g_card_busy = true; g_card_again = false; g_card_stop = false;
    }
    LOG.line("CARD", "set: fetching " + std::to_string(mb) + " MB");
    card_set(card_obj("fetching", mb, 0, nullptr));
    std::thread(card_job, es, k.missing_bytes, mb).detach();
}

// the job's thread: each missing file into the store by fetch.h (F1, F3, F5), then the check's pass puts them in place
static void card_job(std::vector<dnfetch::Entry> es, uint64_t total, uint64_t mb) {
    uint64_t base = 0;
    bool stopped = false, broken = false;
    string fail;   // "", "disk", "target", "waiting"
    for (auto& e : es) {
        dnfetch::Opts o;
        o.store = U(up_store()); o.test = g_test; o.stop = &g_card_stop;
        o.say = [&broken](const string& s) { LOG.line("CARD", s); if (s.find("its hash is not the release's") != string::npos) broken = true; };
        o.progress = [&](uint64_t d, uint64_t, bool) {
            if (g_stop) g_card_stop = true;
            const uint64_t now = mono_ms();
            const bool last = base + d >= total;
            if (!last && now - g_card_pub < 2000) return;
            g_card_pub = now;
            card_set(card_obj("fetching", mb, (base + d) >> 20, nullptr));
        };
        try {
            dnos::mkdirs(up_store());
            uint64_t asked = 0;
            dnfetch::fetch_entry(e, o, asked, true);
        }
        catch (dnfetch::Stopped&) { stopped = true; }
        catch (dnfetch::NeedsYes&) { fail = "waiting"; }   // no holder is ever a source here; named for completeness
        catch (dnfetch::Refused& r) {
            if (r.why.rfind("needs ", 0) == 0 || r.why.find("cannot be written") != string::npos) fail = "disk";            // F3, F07
            else if (r.why.find("not every chunk") != string::npos) fail = broken ? "target" : "waiting";             // the tries spent
            else fail = "waiting";                                                                                     // the whole differs on disk: chunks again
            LOG.line("CARD", "refused: " + r.why);
        }
        if (stopped || !fail.empty()) break;
        base += e.size;
    }
    bool again;
    {
        std::lock_guard<std::mutex> j(g_card_mu);
        g_card_busy = false; again = g_card_again; g_card_again = false;
    }
    if (g_stop) return;
    if (stopped) {
        LOG.line("CARD", "set: stopped (the card switch)");
        if (again) { std::lock_guard<std::mutex> u(g_up_mu); card_recheck(); }
        return;
    }
    if (!fail.empty()) {
        if (fail == "waiting") card_set(card_obj("waiting", mb, base >> 20, nullptr));
        else {
            LOG.line("CARD", "set: failed (" + fail + ")");
            { std::lock_guard<std::mutex> u(g_up_mu); g_card_failed_tg = g_ck_card.tg; }
            card_set(card_obj("failed", mb, base >> 20, fail.c_str()));
        }
        if (again) { std::lock_guard<std::mutex> u(g_up_mu); card_recheck(); }
        return;
    }
    std::lock_guard<std::mutex> u(g_up_mu);   // whole in the store: the check's pass puts the files in place (97.5a)
    card_recheck();
}

// the card's part of the check again (g_up_mu held): the trusted targets, the record, the pass, the decision. The other
// files of {bin} are not looked at: their children may run (97.3.6)
static void card_recheck() {
    if (g_card_kept) return;   // 97.5b R2: the set waits aside for the rollback
    tuf::Meta root, tg;
    if (ck_trusted(root, tg) != 0) return;
    if (!ck_names_release(tg)) return;
    const Path bin = g_bin;   // the card's set lies in {bin} (98.5: no form with two folders has one)
    string rt; J rec;
    const J* old = read_file(ck_record(), rt, 1 << 20) && dn::parse(rt, rec) && rec.is_obj() ? rec.get("files") : nullptr;
    if (old && !old->is_obj()) old = nullptr;
    J files = old ? *old : J::obj();
    std::set<string> wanted;
    for (auto& w : ck_wanted(tg)) wanted.insert(ck_key(w.name));
    std::vector<string> bad;
    int hashed = 0, changes = 0;
    const bool nvidia = ck_nvidia(), takes = nvidia && g_use_card.load() && !sys_install();   // 99.11: no card's set in a system's folder (named)
    ck_cuda_pass(root, tg, takes, bin, old, files, wanted, dnos::join(ck_dir(), DN_T("aside"), W(ck_stamp())), bad, hashed, changes, g_ck_card);
    for (auto& b : bad) LOG.line("CHECK", b + ": its bytes are not the release's and it could not be moved aside");
    if (!old || dn::dump(*old) != dn::dump(files)) {
        dnos::make_dir(ck_dir());
        J nrec = J::obj(); nrec.set("release", rep_release()); nrec.set("files", files);
        write_atomic(ck_record(), dn::dump(nrec) + "\n");
    }
    card_decide();
}
// the set looked at again on a thread of its own (the decision takes g_up_mu, then g_mu): section 67's switch changed
// (g_mu held by the caller: the job stopped, or the set taken back or fetched), or the first run finished (42.4)
static void card_kick() {
    std::thread([] { std::lock_guard<std::mutex> u(g_up_mu); if (!g_stop) card_recheck(); }).detach();
}
static void card_switch(bool) { card_kick(); }
// after a refresh that passed (g_up_mu held): `waiting` tried again; `failed` tried again on newer targets (97.5a)
static void card_after_refresh(const tuf::Client& c) {
    if (g_card_kept) return;
    J st; { std::lock_guard<std::mutex> g(g_mu); st = g_card; }
    const string s = st.str("state");
    if (s == "waiting" || (s == "failed" && c.tg.version > g_card_failed_tg)) card_recheck();
}
// 97.5b R2, update.apply from ROLLING_BACK, before the plan is answered (g_up_mu held): each file of this release's set in
// {bin} renamed into aside\cuda\ when that folder holds no file of its name (one there is R1's, the rollback's release's
// bytes: the {bin} file is then left to the removal). Nothing is copied; a file that cannot be renamed is left and said
static void card_keep_for_rollback() {
    tuf::Meta root, tg;
    if (ck_trusted(root, tg) != 0) return;
    const Path bin = g_bin, ca = ck_card_aside();
    int moved = 0;
    for (auto& w : ck_cuda_targets(root, tg, true)) {
        const Path p = dnos::join(bin, W(w.name)), a = dnos::join(ca, W(w.name));
        if (!dnos::exists(p) || dnos::exists(a)) continue;
        dnos::mkdirs(ca);
        if (dnos::rename_over(p, a)) moved++;
        else LOG.line("CARD", w.name + ": could not be kept aside for the rollback; it leaves with the program");
    }
    g_card_kept = true;
    LOG.line("CARD", "set kept aside for the rollback (" + std::to_string(moved) + " files)");
}
// check.card_yes {mb}: the figure shown, once for this release's set (CS-I2); "" when taken, else the current figure's why
static string card_yes(uint64_t mb, J& d) {
    std::lock_guard<std::mutex> u(g_up_mu);
    J st; { std::lock_guard<std::mutex> g(g_mu); st = g_card; }
    if (st.str("state") != "asking" || st.num("mb", -1) != (double)mb) { d = J::obj(); d.set("mb", st.str("state") == "asking" ? J(st.num("mb", 0)) : J()); return "bad_request"; }
    g_card_yes = mb; g_card_yes_rel = rep_release();
    LOG.line("CARD", "the owner said yes to the card's set (" + std::to_string(mb) + " MB)");
    card_decide();
    return "";
}
// notices.get (CR4): the set's licence texts from {bin}, each only when it is its target's bytes and at most 1 MB, while
// the set is `ok`; otherwise an empty list
static J card_notices() {
    std::vector<CkWant> texts;
    { std::lock_guard<std::mutex> u(g_up_mu); texts = g_ck_card.texts; }
    J st; { std::lock_guard<std::mutex> g(g_mu); st = g_card; }
    J list = J::arr();
    if (st.str("state") == "ok") {
        const Path bin = g_bin;
        for (auto* tn : CK_TEXTS)
            for (auto& w : texts) {
                if (ck_key(w.name) != ck_key(tn) || w.len < 0 || w.len > (1 << 20)) continue;
                const Path p = dnos::join(bin, W(w.name));
                string body;
                if (!ck_equal(p, w) || !read_file(p, body, 1 << 20)) continue;
                J o = J::obj(); o.set("file", w.name); o.set("text", body); list.push(o);
            }
    }
    J r = J::obj(); r.set("cuda", list);
    return r;
}

// 97.2's root chain in the package (IC-I9), at the start; g_up_mu held. When the kept root's version k is below the
// shipped root.json's n, k+1.root.json ... n.root.json beside it are walked offline by 42.2's root rule (tuf.h's
// step_root): a threshold of the previous root's root keys and of its own, the version exactly one more, the expiry not
// checked (4f). Each root that passes is kept as a refresh keeps it (root.json; timestamp.json and snapshot.json dropped
// when their keys rotated, TUF 5.3.11); a missing link or a refused root stops the walk at the last that passed
static void ck_walk_chain() {
    const Path src = g_up_root_file.empty() ? dnos::join(up_shipped_dir(), DN_T("root.json")) : g_up_root_file;
    string sraw, kraw; tuf::Meta ship, kept; tuf::Err e;
    if (!read_file(src, sraw, 1 << 19) || !tuf::load(sraw, "root", ship, e)) return;   // no shipped root: no chain
    if (!read_file(dnos::join(up_meta(), DN_T("root.json")), kraw, 1 << 19) || !tuf::load(kraw, "root", kept, e) || !tuf::root_shape(kept, e)) return;
    const int64_t n = ship.version;
    if (kept.version >= n) return;
    const std::set<string> ts0 = tuf::keyids(kept, "timestamp"), sn0 = tuf::keyids(kept, "snapshot");
    const Path dir = dnos::parent(src);
    tuf::Meta cur = kept;
    for (int64_t v = kept.version + 1; v <= n; v++) {
        string body; tuf::Meta nr; tuf::Err ev;
        if (!read_file(dnos::join(dir, W(std::to_string(v) + ".root.json")), body, 512000) || !tuf::load(body, "root", nr, ev) || !tuf::root_shape(nr, ev) ||
            !tuf::signed_by(*cur.sg, "root", nr, ev, "the trusted root") || !tuf::signed_by(*nr.sg, "root", nr, ev, "its own") || nr.version != v) break;
        if (!write_atomic(dnos::join(up_meta(), DN_T("root.json")), body)) break;
        cur = nr;
    }
    if (cur.version != kept.version && (tuf::keyids(cur, "timestamp") != ts0 || tuf::keyids(cur, "snapshot") != sn0)) {
        dnos::remove(dnos::join(up_meta(), DN_T("timestamp.json"))); dnos::remove(dnos::join(up_meta(), DN_T("snapshot.json")));
    }
    if (cur.version == n) LOG.line("CHECK", "root: version " + std::to_string(n) + " from the shipped chain");
    else LOG.line("CHECK", "root: the shipped chain stops at version " + std::to_string(cur.version));
}

// 97.3.6: at the start, before the profile is read and before any child (g_mu not held: the channel answers meanwhile,
// STARTING): the first trust (97.2), the shipped root chain (IC-I9), IC-I7's shipped targets, then the check and the
// card's decision (97.5a)
static void check_at_start() {
    std::lock_guard<std::mutex> u(g_up_mu);
    if (up_first_trust()) { ck_walk_chain(); up_shipped_targets(); }
    ck_publish(check_run(nullptr));
    if (g_check_tg > 0) card_decide();
}
static void network_start();   // dn_engine.cpp: the profile read, mt-node and the members (g_mu held)
// 97.2 and 97.3.6, after a refresh (g_up_mu held): a check that waits for targets, or failed, runs again when the refresh
// brought a newer targets.json, and on a pass the profile is read and the children start. A check that passed is not
// run again here: its children may run, and a repair waits for their stop (97.3.6), so the next start reads the newer one.
// The card's set is looked at after either (97.5a)
static void check_after_refresh(tuf::Client& c) {
    bool blocked;
    { std::lock_guard<std::mutex> g(g_mu); blocked = check_blocks(); }
    if (!blocked || c.tg.version <= g_check_tg) { if (!blocked) card_after_refresh(c); return; }
    J o = check_run(&c);
    ck_publish(o);
    if (g_check_tg > 0) card_decide();
    std::lock_guard<std::mutex> g(g_mu);
    if (g_stop) return;
    if (check_blocks()) { set_state(ES::DEGRADED, check_what()); return; }
    if (g_state == ES::DEGRADED && g_what.rfind("CHECK", 0) == 0) set_state(ES::READY);
    network_start();
    if (!g_profile_why.empty()) set_state(ES::DEGRADED, "the profile: " + g_profile_why);
}
