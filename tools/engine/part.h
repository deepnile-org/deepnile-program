// part.h: a run's part file from the units in the store (docs/program-spec.md 47), header only, beside fetch.h.
// fetch-spec 6d and units-spec 8c read as they are: tools\fetch\dn_share.py's `assemble --run A:B` in C++, with its
// refusals; the file is byte for byte the reference's (UN-I5). PA-I1: only from store files of the manifest's sizes and a
// key section whose hash is the release's; PA-I2: nothing written but the one file (its temporary beside it meanwhile).
#pragma once
#include <memory>
#include "fetch.h"

namespace dnpart {
using dn::J;
using std::string;
using dnos::Path;

static const int R_MAX = 8;                      // units-spec 3: a run is at most 8 units
struct Bad { string why; };
struct Tensor { string name; uint64_t type = 0; std::vector<uint64_t> dims; uint64_t size = 0; };
struct Ent { size_t index = 0; string sha; uint64_t size = 0; std::vector<Tensor> ts; std::vector<uint64_t> order; Path file; };

inline uint64_t pad(uint64_t n, uint64_t a) { return (n + a - 1) / a * a; }
inline string field(const J* part, const char* k) { const J* v = part ? part->get(k) : nullptr; return v ? dn::dump(*v) : "null"; }

inline Ent entry_of(const J& f, size_t index, const dnfetch::Entry& e, const string& store) {
    Ent x; x.index = index; x.sha = e.sha; x.size = e.size;
    const J* part = f.get("part");
    const J* ts = part->get("tensors"); const J* od = part->get("order");
    if (!ts || !ts->is_arr() || !od || !od->is_arr() || od->a.size() != ts->a.size()) throw Bad{e.path + ": its tensors and its bytes disagree"};
    uint64_t sum = 0;
    for (size_t i = 0; i < ts->a.size(); i++) {
        const J& t = ts->a[i]; Tensor u;
        if (!t.is_arr() || t.a.size() != 4 || !t.a[0].is_str() || !t.a[2].is_arr() || !dnfetch::u64(&t.a[1], u.type) || !dnfetch::u64(&t.a[3], u.size) || t.a[2].a.size() > 8)
            throw Bad{e.path + ": a tensor that is not [name, type, dims, size]"};
        u.name = t.a[0].s;
        for (auto& d : t.a[2].a) { uint64_t v; if (!dnfetch::u64(&d, v)) throw Bad{e.path + ": a tensor's dims"}; u.dims.push_back(v); }
        uint64_t o; if (!dnfetch::u64(&od->a[i], o)) throw Bad{e.path + ": a tensor's order"};
        sum += u.size; x.ts.push_back(u); x.order.push_back(o);
    }
    if (sum != e.size) throw Bad{e.path + ": its tensors and its bytes disagree"};
    x.file = dnos::join(dnos::from_utf8(store), dnos::from_utf8(e.sha.substr(0, 2)), dnos::from_utf8(e.sha));
    if (dnos::size(x.file) != (int64_t)e.size) throw Bad{e.path + ": its bytes are not in the store: fetch first"};
    return x;
}

inline string write_ents(const dnfetch::Manifest& m, int com, const J* cp, std::vector<Ent>& ents, bool by_name, const Path& out, const dnfetch::Opts& o);

// the run A:B of a units manifest into out; the SHA-256 of what was written. Bad when refused (nothing written).
inline string assemble_run(const string& manifest_text, int A, int B, const Path& out, const dnfetch::Opts& o) {
    if (A < 0 || A >= B || B - A > R_MAX) throw Bad{dnfetch::fmt("the run %d:%d is not 1 to %d units (units-spec 3: R_MAX)", A, B, R_MAX)};
    dnfetch::Manifest m; string why;
    if (!dnfetch::load_manifest(manifest_text, o, m, why)) throw Bad{why};
    J j; dn::parse(manifest_text, j);
    const J* fs = j.get("files");
    // the common entry and the units A..B-1, each of the common entry's release (dn_share.py's run_entries)
    int com = -1, ncom = 0;
    for (size_t i = 0; i < fs->a.size(); i++) { const J* p = fs->a[i].get("part"); if (p && p->is_obj() && p->num("common", 0) == 1) { com = (int)i; ncom++; } }
    if (ncom != 1) throw Bad{dnfetch::fmt("the manifest holds %d common parts (one is read): not a manifest of units", ncom)};
    const J* cp = fs->a[com].get("part"); const J* tpl = cp->get("template");
    if (!tpl || !tpl->is_obj() || B > (int)tpl->num("K", 0)) throw Bad{dnfetch::fmt("the run %d:%d is not inside the template's units", A, B)};
    std::vector<Ent> ents;
    ents.push_back(entry_of(fs->a[com], (size_t)com, m.files[com], o.store));
    for (int k = A; k < B; k++) {
        int hit = -1, n = 0;
        for (size_t i = 0; i < fs->a.size(); i++) {
            const J* p = fs->a[i].get("part");
            if (p && p->is_obj() && p->num("common", 0) != 1 && p->get("unit") && p->get("unit")->is_num() && (int)p->num("unit") == k) { hit = (int)i; n++; }
        }
        if (n != 1) throw Bad{dnfetch::fmt("unit %d: %d entries in the manifest (one is read)", k, n)};
        const J* up = fs->a[hit].get("part");
        for (const char* f : {"keys_sha256", "kv", "n_kv", "alignment", "source_size", "template"})
            if (field(up, f) != field(cp, f)) throw Bad{dnfetch::fmt("unit %d is not of the common part's release (its template, key section or alignment)", k)};
        ents.push_back(entry_of(fs->a[hit], (size_t)hit, m.files[hit], o.store));
    }
    return write_ents(m, com, cp, ents, false, out, o);
}

// units-spec 8c's head entry (the program's AS-R1, program-spec 54): the head's file from the common and the head entries,
// byte for byte dn_share.py's `assemble --head` and gguf_part.py's `0 <s0> [--also <a>:<Lf>] --head` (UN-I7); layout: its text
inline string assemble_head(const string& manifest_text, const Path& out, const dnfetch::Opts& o, string* layout = nullptr) {
    dnfetch::Manifest m; string why;
    if (!dnfetch::load_manifest(manifest_text, o, m, why)) throw Bad{why};
    J j; dn::parse(manifest_text, j);
    const J* fs = j.get("files");
    int com = -1, ncom = 0, hd = -1, nhd = 0;
    for (size_t i = 0; i < fs->a.size(); i++) {
        const J* p = fs->a[i].get("part");
        if (!p || !p->is_obj()) continue;
        if (p->num("common", 0) == 1) { com = (int)i; ncom++; }
        else if (p->num("head", 0) == 1) { hd = (int)i; nhd++; }
    }
    if (ncom != 1) throw Bad{dnfetch::fmt("the manifest holds %d common parts (one is read): not a manifest of units", ncom)};
    if (nhd != 1) throw Bad{dnfetch::fmt("the manifest holds %d head entries (one is read: units-spec 8c)", nhd)};
    const J* cp = fs->a[com].get("part"); const J* hp = fs->a[hd].get("part");
    for (const char* f : {"keys_sha256", "kv", "n_kv", "alignment", "source_size", "template"})
        if (field(hp, f) != field(cp, f)) throw Bad{"the head entry is not of the common part's release (its template, key section or alignment)"};
    if (layout) *layout = hp->str("layout");
    std::vector<Ent> ents;
    ents.push_back(entry_of(fs->a[com], (size_t)com, m.files[com], o.store));
    ents.push_back(entry_of(fs->a[hd], (size_t)hd, m.files[hd], o.store));
    return write_ents(m, com, cp, ents, true, out, o);
}

// the key section by one range request, then the tensors, then the file (dn_share.py's write_part); by_name: the head's
// order (token_embd, output_norm and output first, then the rest, each by its index in the source), else the entries'
inline string write_ents(const dnfetch::Manifest& m, int com, const J* cp, std::vector<Ent>& ents, bool by_name, const Path& out, const dnfetch::Opts& o) {
    // the key section, by one Range request to the common entry's first source (F4), its hash the release's
    const J* kv = cp->get("kv");
    uint64_t koff = 0, klen = 0, nkv = 0, align = 0;
    if (!kv || !kv->is_arr() || kv->a.size() != 2 || !dnfetch::u64(&kv->a[0], koff) || !dnfetch::u64(&kv->a[1], klen) || klen == 0 || klen > (256ull << 20)) throw Bad{"the common part's key section is not [offset, length]"};
    if (!dnfetch::u64(cp->get("n_kv"), nkv) || !dnfetch::u64(cp->get("alignment"), align) || align == 0 || align > 4096) throw Bad{"the common part's key count or alignment"};
    string keys;
    try {
        dnfetch::Src src = m.files[com].sources[0]; dnfetch::Req q; dnfetch::Range r{koff, klen};
        int st = dnfetch::get(src, src.url, &r, q, o);
        if (st != 206) throw Bad{dnfetch::fmt("the source gives no range for the key section (status %d)", st)};
        keys.resize((size_t)klen);
        if (q.read(&keys[0], keys.size()) != klen) throw Bad{"the key section came short"};
    } catch (dnfetch::Refused& x) { throw Bad{x.why}; } catch (dnfetch::IOErr& x) { throw Bad{x.why}; } catch (dnfetch::GiveUp& x) { throw Bad{x.why}; }
    if (dnfetch::sha_hex(keys) != cp->str("keys_sha256")) throw Bad{"the source's file is not this release's (its key section differs)"};
    // the tensors: the common part's first, then the units', each by its index in the source
    struct Item { int group; uint64_t order; const Tensor* t; size_t ent; uint64_t start; };
    std::vector<Item> items; std::set<uint64_t> seen;
    for (size_t fi = 0; fi < ents.size(); fi++) {
        uint64_t st = 0;
        for (size_t i = 0; i < ents[fi].ts.size(); i++) {
            const string& nm = ents[fi].ts[i].name;
            int g = by_name ? ((nm == "token_embd.weight" || nm == "output_norm.weight" || nm == "output.weight") ? 0 : 1) : (fi == 0 ? 0 : 1);
            items.push_back({g, ents[fi].order[i], &ents[fi].ts[i], fi, st}); st += ents[fi].ts[i].size;
        }
    }
    std::stable_sort(items.begin(), items.end(), [](const Item& a, const Item& b) { return a.group != b.group ? a.group < b.group : a.order < b.order; });
    for (auto& it : items) if (!seen.insert(it.order).second) throw Bad{"a tensor in two entries"};
    // the GGUF v3 file (dn_share.py's write_part)
    string head = "GGUF";
    auto u32 = [](string& s, uint32_t v) { s.append((const char*)&v, 4); };
    auto u64 = [](string& s, uint64_t v) { s.append((const char*)&v, 8); };
    u32(head, 3); u64(head, items.size()); u64(head, nkv);
    string ti; uint64_t off = 0;
    for (auto& it : items) {
        u64(ti, it.t->name.size()); ti += it.t->name; u32(ti, (uint32_t)it.t->dims.size());
        for (uint64_t d : it.t->dims) u64(ti, d);
        u32(ti, (uint32_t)it.t->type); u64(ti, off); off += pad(it.t->size, align);
    }
    Path tmp = out + DN_T(".tmp");   // the file layer of os.h (program-spec 51): the same steps as before
    dnos::mkdirs(dnos::parent(out));
    dnos::File f;
    if (!f.open_write(tmp)) throw Bad{"the part file cannot be written"};
    dnfetch::Sha sha; bool ok = true;
    auto put = [&](const char* p, size_t n) { if (n && !f.write(p, n)) ok = false; sha.add(p, n); };
    string zeros(4096, '\0');
    put(head.data(), head.size()); put(keys.data(), keys.size()); put(ti.data(), ti.size());
    uint64_t p = head.size() + keys.size() + ti.size();
    put(zeros.data(), (size_t)(pad(p, align) - p));
    std::vector<std::unique_ptr<dnos::File>> hs;
    for (auto& e : ents) { hs.emplace_back(new dnos::File()); hs.back()->open_read(e.file); }
    string buf;
    for (auto& it : items) {
        dnos::File& h = *hs[it.ent];
        uint64_t left = it.t->size;
        if (!h.ok() || !h.seek(it.start)) { ok = false; break; }
        while (left > 0 && ok) {
            buf.resize((size_t)(std::min)(left, (uint64_t)(4u << 20))); size_t got = 0;
            if (!h.read(&buf[0], buf.size(), got) || got != buf.size()) { ok = false; break; }
            put(buf.data(), buf.size()); left -= got;
        }
        put(zeros.data(), (size_t)(pad(it.t->size, align) - it.t->size));
    }
    hs.clear();
    f.flush(); f.close();
    if (!ok) { dnos::remove(tmp); throw Bad{"a tensor's bytes could not be read from the store, or the file written"}; }
    if (!dnos::rename_over(tmp, out)) { dnos::remove(tmp); throw Bad{"the part file cannot be written"}; }
    return sha.hex();
}
}   // namespace dnpart
