// The history on this computer (docs/program-spec.md 13 and 34): one sealed file a conversation, records appended
// whole. Shared by the engine and the suite's histcheck.exe, so both write and read with the same code.
//   history\<id>.dnh = "DNH1" | id (16) | records; a record = plain length (u32 LE) | nonce (24) | sealed | tag (16)
//   sealing: XChaCha20-Poly1305 (Monocypher), the file's first 20 bytes as associated data, under the conversation's
//   key = BLAKE2b-256 keyed by the history key over "DNILE-HIST-CONV1" | id.
#pragma once
#include "os.h"
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include "json.h"
#include "../crypto/monocypher/monocypher.h"

namespace dnh {

static const size_t REC_MAX = 1u << 20;          // a record is at most 1 MiB plain (34)
static const size_t FILE_MAX = 256u << 20;

inline bool rnd(unsigned char* p, size_t n) { return dnos::random(p, n); }   // the system's generator (os.h, program-spec 51)
inline std::string hex(const unsigned char* p, size_t n) {
    static const char* d = "0123456789abcdef";
    std::string s(n * 2, '0');
    for (size_t i = 0; i < n; i++) { s[2 * i] = d[p[i] >> 4]; s[2 * i + 1] = d[p[i] & 15]; }
    return s;
}
inline bool unhex(const std::string& h, unsigned char* out, size_t n) {
    if (h.size() != n * 2) return false;
    for (size_t i = 0; i < n; i++) {
        int v = 0;
        for (int k = 0; k < 2; k++) {
            char c = h[2 * i + k];
            int x = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
            if (x < 0) return false;
            v = v * 16 + x;
        }
        out[i] = (unsigned char)v;
    }
    return true;
}
inline dnos::Path path_of(const dnos::Path& dir, const std::string& idhex) { return dnos::join(dir, dnos::from_utf8(idhex) + DN_T(".dnh")); }

inline void conv_key(const unsigned char hk[32], const unsigned char id[16], unsigned char out[32]) {
    unsigned char m[32];
    memcpy(m, "DNILE-HIST-CONV1", 16);
    memcpy(m + 16, id, 16);
    crypto_blake2b_keyed(out, 32, hk, 32, m, sizeof m);
}
inline void head_of(const unsigned char id[16], unsigned char head[20]) { memcpy(head, "DNH1", 4); memcpy(head + 4, id, 16); }

enum class Open { OK, MISSING, DAMAGED };

// every whole record of a file; a last record cut short is dropped, and `whole` says where the whole ones end
inline Open read_conv(const dnos::Path& path, const unsigned char hk[32], const unsigned char id[16], std::vector<dn::J>& out, uint64_t& whole) {
    out.clear(); whole = 0;
    dnos::File h;   // os.h's file layer (program-spec 51)
    if (!h.open_read(path)) return Open::MISSING;
    int64_t sz = h.length();
    if (sz < 0 || (uint64_t)sz > FILE_MAX) return Open::DAMAGED;
    std::string b((size_t)sz, '\0');
    size_t got = 0;
    bool rd = b.empty() || (h.read(&b[0], b.size(), got) && got == b.size());
    h.close();
    if (!rd) return Open::DAMAGED;
    unsigned char head[20]; head_of(id, head);
    if (b.size() < 20 || memcmp(b.data(), head, 20) != 0) return Open::DAMAGED;
    unsigned char k[32]; conv_key(hk, id, k);
    size_t pos = 20;
    Open r = Open::OK;
    std::string plain;
    while (pos < b.size()) {
        if (b.size() - pos < 4) break;                                 // cut short: dropped (34)
        uint32_t len; memcpy(&len, b.data() + pos, 4);
        if (len > REC_MAX) { r = Open::DAMAGED; break; }
        size_t need = 4 + 24 + (size_t)len + 16;
        if (b.size() - pos < need) break;
        plain.assign(len, '\0');
        const uint8_t* nonce = (const uint8_t*)b.data() + pos + 4;
        const uint8_t* ct = nonce + 24;
        if (crypto_aead_unlock(len ? (uint8_t*)&plain[0] : nullptr, ct + len, k, nonce, head, 20, ct, len) != 0) { r = Open::DAMAGED; break; }
        dn::J j;
        if (!dn::parse(plain, j) || !j.is_obj()) { r = Open::DAMAGED; break; }
        out.push_back(j);
        pos += need;
    }
    if (!plain.empty()) crypto_wipe(&plain[0], plain.size());
    crypto_wipe(k, 32);
    if (r != Open::OK) { out.clear(); return r; }
    whole = pos > b.size() ? b.size() : pos;
    return Open::OK;
}

inline std::string seal(const unsigned char hk[32], const unsigned char id[16], const std::string& plain) {
    unsigned char k[32]; conv_key(hk, id, k);
    unsigned char head[20]; head_of(id, head);
    std::string r(4 + 24 + plain.size() + 16, '\0');
    uint32_t len = (uint32_t)plain.size(); memcpy(&r[0], &len, 4);
    uint8_t* nonce = (uint8_t*)&r[4];
    rnd(nonce, 24);
    uint8_t* ct = nonce + 24;
    crypto_aead_lock(ct, ct + plain.size(), k, nonce, head, 20, (const uint8_t*)plain.data(), plain.size());
    crypto_wipe(k, 32);
    return r;
}

// one record appended whole (H-I2): a new file is its head and first record in one write; an old one is cut back to
// its last whole record first, and cut back again if the write fails
inline bool append(const dnos::Path& path, const unsigned char hk[32], const unsigned char id[16], const dn::J& rec, bool create) {
    std::string plain = dn::dump(rec);
    if (plain.size() > REC_MAX) return false;
    std::string r = seal(hk, id, plain);
    crypto_wipe(&plain[0], plain.size());
    if (create) {
        unsigned char head[20]; head_of(id, head);
        std::string all((const char*)head, 20); all += r;
        dnos::File h;
        if (!h.open_new(path)) return false;
        bool ok = h.write(all.data(), all.size()) && h.flush();
        h.close();
        if (!ok) dnos::remove(path);
        return ok;
    }
    std::vector<dn::J> old; uint64_t whole = 0;
    if (read_conv(path, hk, id, old, whole) != Open::OK) return false;
    dnos::File h;
    if (!h.open_existing(path)) return false;
    bool ok = h.truncate(whole);   // the end of the last whole record: a cut one is dropped (H-I5's order kept)
    ok = ok && h.write(r.data(), r.size()) && h.flush();
    if (!ok) h.truncate(whole);
    h.close();
    return ok;
}

inline std::string rec_id() { unsigned char b[8]; rnd(b, 8); return hex(b, 8); }

}  // namespace dnh
