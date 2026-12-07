// histseal.h: the history key sealed for a device's link key (docs/program-spec.md 94.2; round P84). Pure: Monocypher
// alone, no system call; the engine and its selftest include it, and the suite's tools/engine/test/histseal_ref.py makes
// and opens the same bytes.
//   blob = "DNHK1" | e_pk (32) | ct (32) | tag (16)                                         85 bytes
//   k    = BLAKE2b-256("DNILE-HISTSEAL1" | X25519(e, N_link) | X25519(H_link_sk, N_link) | e_pk | N_link | H_link)
//   ad   = "DNHK1" | e_pk | N_link | H_link;  ct, tag = XChaCha20-Poly1305(k, 24 zero bytes, ad, the 32-byte key)
// e is fresh for every seal (k is never used twice, so the zero nonce is safe); the static term proves the maker holds
// H's link secret, so a node that carries the bytes cannot give N a history key of its own (link-pake-spec 12.8's R4).
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include "../crypto/monocypher/monocypher.h"

namespace histseal {
static const size_t BLOB = 85;

inline bool zero32(const uint8_t* x) { uint8_t z = 0; for (int i = 0; i < 32; i++) z |= x[i]; return z == 0; }

inline void key_of(uint8_t k[32], const uint8_t s1[32], const uint8_t s2[32], const uint8_t e_pk[32], const uint8_t n_link[32],
                   const uint8_t h_link[32]) {
    crypto_blake2b_ctx c;
    crypto_blake2b_init(&c, 32);
    crypto_blake2b_update(&c, (const uint8_t*)"DNILE-HISTSEAL1", 15);
    crypto_blake2b_update(&c, s1, 32); crypto_blake2b_update(&c, s2, 32);
    crypto_blake2b_update(&c, e_pk, 32); crypto_blake2b_update(&c, n_link, 32); crypto_blake2b_update(&c, h_link, 32);
    crypto_blake2b_final(&c, k);
}
inline void ad_of(uint8_t ad[101], const uint8_t e_pk[32], const uint8_t n_link[32], const uint8_t h_link[32]) {
    memcpy(ad, "DNHK1", 5); memcpy(ad + 5, e_pk, 32); memcpy(ad + 37, n_link, 32); memcpy(ad + 69, h_link, 32);
}

// H: e (32 fresh random bytes), h_sk (H's link secret), n_link (N's link key from `pake key`), key (the history key)
// -> blob; false (nothing written) when n_link is a low-order point
inline bool seal(uint8_t blob[BLOB], const uint8_t e[32], const uint8_t h_sk[32], const uint8_t n_link[32], const uint8_t key[32]) {
    uint8_t e_pk[32], h_link[32], s1[32], s2[32], k[32], ad[101], nonce[24];
    memset(nonce, 0, sizeof nonce);
    crypto_x25519_public_key(e_pk, e);
    crypto_x25519_public_key(h_link, h_sk);
    crypto_x25519(s1, e, n_link);
    crypto_x25519(s2, h_sk, n_link);
    bool ok = !zero32(s1) && !zero32(s2);
    if (ok) {
        key_of(k, s1, s2, e_pk, n_link, h_link);
        ad_of(ad, e_pk, n_link, h_link);
        memcpy(blob, "DNHK1", 5); memcpy(blob + 5, e_pk, 32);
        crypto_aead_lock(blob + 37, blob + 69, k, nonce, ad, sizeof ad, key, 32);
    }
    crypto_wipe(s1, 32); crypto_wipe(s2, 32); crypto_wipe(k, 32);
    return ok;
}

// N: blob (n bytes, from `pake history`), n_sk (N's link secret), h_link (H's link key from `pake key`) -> key; false
// for another length or prefix, a low-order point, or a tag that does not check (key left zero)
inline bool open(uint8_t key[32], const uint8_t* blob, size_t n, const uint8_t n_sk[32], const uint8_t h_link[32]) {
    memset(key, 0, 32);
    if (n != BLOB || memcmp(blob, "DNHK1", 5) != 0) return false;
    const uint8_t* e_pk = blob + 5;
    uint8_t n_link[32], s1[32], s2[32], k[32], ad[101], nonce[24];
    memset(nonce, 0, sizeof nonce);
    crypto_x25519_public_key(n_link, n_sk);
    crypto_x25519(s1, n_sk, e_pk);
    crypto_x25519(s2, n_sk, h_link);
    bool ok = !zero32(s1) && !zero32(s2);
    if (ok) {
        key_of(k, s1, s2, e_pk, n_link, h_link);
        ad_of(ad, e_pk, n_link, h_link);
        ok = crypto_aead_unlock(key, blob + 69, k, nonce, ad, sizeof ad, blob + 37, 32) == 0;
        if (!ok) memset(key, 0, 32);
    }
    crypto_wipe(s1, 32); crypto_wipe(s2, 32); crypto_wipe(k, 32);
    return ok;
}
}  // namespace histseal
