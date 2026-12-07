// dn-sign.h: DeepNile's signatures, one copy for the three programs (mt-node, mt-block, mt-card; plan 08.3, round 308).
//
// Ed25519 (RFC 8032) on Monocypher 4's EdDSA building blocks, as its optional monocypher-ed25519.c does, with SHA-512
// (FIPS 180-4) written here (that optional file is not vendored; SHA-512's constants made by exact integer roots, round
// 246). Until round 308 the same code was written twice: tools\mt-link\mt-node.cpp (v8.6: BEP 44's items) and
// tools\mt-block\mt-id.h (round 285: block-layer-spec I23). It is moved here unchanged, so every key, signature and hash
// any program makes is byte for byte what it made before (the invariant CR-I1; dncrypto::selftest() and the block
// suite's K12 check it). Monocypher 4.0.3 is in monocypher\ beside this file: vendored, never modified, BSD-2-Clause
// OR CC0-1.0 (its LICENCE.md). No program's own random source here: keys come from the system's (each program's
// os_random).
#pragma once
#include <cstdint>
#include <cstring>
#include <string>
#include "monocypher/monocypher.h"

namespace dncrypto {

inline void sha512(const uint8_t * m, size_t n, uint8_t out[64]) {
    static const uint64_t K[80] = { 0x428a2f98d728ae22ull, 0x7137449123ef65cdull, 0xb5c0fbcfec4d3b2full, 0xe9b5dba58189dbbcull, 0x3956c25bf348b538ull, 0x59f111f1b605d019ull, 0x923f82a4af194f9bull, 0xab1c5ed5da6d8118ull,
        0xd807aa98a3030242ull, 0x12835b0145706fbeull, 0x243185be4ee4b28cull, 0x550c7dc3d5ffb4e2ull, 0x72be5d74f27b896full, 0x80deb1fe3b1696b1ull, 0x9bdc06a725c71235ull, 0xc19bf174cf692694ull,
        0xe49b69c19ef14ad2ull, 0xefbe4786384f25e3ull, 0x0fc19dc68b8cd5b5ull, 0x240ca1cc77ac9c65ull, 0x2de92c6f592b0275ull, 0x4a7484aa6ea6e483ull, 0x5cb0a9dcbd41fbd4ull, 0x76f988da831153b5ull,
        0x983e5152ee66dfabull, 0xa831c66d2db43210ull, 0xb00327c898fb213full, 0xbf597fc7beef0ee4ull, 0xc6e00bf33da88fc2ull, 0xd5a79147930aa725ull, 0x06ca6351e003826full, 0x142929670a0e6e70ull,
        0x27b70a8546d22ffcull, 0x2e1b21385c26c926ull, 0x4d2c6dfc5ac42aedull, 0x53380d139d95b3dfull, 0x650a73548baf63deull, 0x766a0abb3c77b2a8ull, 0x81c2c92e47edaee6ull, 0x92722c851482353bull,
        0xa2bfe8a14cf10364ull, 0xa81a664bbc423001ull, 0xc24b8b70d0f89791ull, 0xc76c51a30654be30ull, 0xd192e819d6ef5218ull, 0xd69906245565a910ull, 0xf40e35855771202aull, 0x106aa07032bbd1b8ull,
        0x19a4c116b8d2d0c8ull, 0x1e376c085141ab53ull, 0x2748774cdf8eeb99ull, 0x34b0bcb5e19b48a8ull, 0x391c0cb3c5c95a63ull, 0x4ed8aa4ae3418acbull, 0x5b9cca4f7763e373ull, 0x682e6ff3d6b2b8a3ull,
        0x748f82ee5defb2fcull, 0x78a5636f43172f60ull, 0x84c87814a1f0ab72ull, 0x8cc702081a6439ecull, 0x90befffa23631e28ull, 0xa4506cebde82bde9ull, 0xbef9a3f7b2c67915ull, 0xc67178f2e372532bull,
        0xca273eceea26619cull, 0xd186b8c721c0c207ull, 0xeada7dd6cde0eb1eull, 0xf57d4f7fee6ed178ull, 0x06f067aa72176fbaull, 0x0a637dc5a2c898a6ull, 0x113f9804bef90daeull, 0x1b710b35131c471bull,
        0x28db77f523047d84ull, 0x32caab7b40c72493ull, 0x3c9ebe0a15c9bebcull, 0x431d67c49c100d4cull, 0x4cc5d4becb3e42b6ull, 0x597f299cfc657e2aull, 0x5fcb6fab3ad6faecull, 0x6c44198c4a475817ull };
    uint64_t h[8] = { 0x6a09e667f3bcc908ull, 0xbb67ae8584caa73bull, 0x3c6ef372fe94f82bull, 0xa54ff53a5f1d36f1ull, 0x510e527fade682d1ull, 0x9b05688c2b3e6c1full, 0x1f83d9abfb41bd6bull, 0x5be0cd19137e2179ull };
    std::string d((const char *) m, n); const uint64_t bits = (uint64_t) n * 8; d.push_back((char) 0x80);
    while (d.size() % 128 != 112) d.push_back('\0');
    for (int i = 0; i < 8; i++) d.push_back('\0');   // (the length's upper 64 bits)
    for (int i = 7; i >= 0; i--) d.push_back((char) (bits >> (8 * i)));
    auto ror = [](uint64_t x, int r) { return (x >> r) | (x << (64 - r)); };
    for (size_t o = 0; o < d.size(); o += 128) {
        uint64_t w[80];
        for (int i = 0; i < 16; i++) { uint64_t v = 0; for (int j = 0; j < 8; j++) v = v << 8 | (uint8_t) d[o + 8 * i + j]; w[i] = v; }
        for (int i = 16; i < 80; i++) { const uint64_t s0 = ror(w[i - 15], 1) ^ ror(w[i - 15], 8) ^ (w[i - 15] >> 7), s1 = ror(w[i - 2], 19) ^ ror(w[i - 2], 61) ^ (w[i - 2] >> 6); w[i] = w[i - 16] + s0 + w[i - 7] + s1; }
        uint64_t a = h[0], b = h[1], c = h[2], dd = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
        for (int i = 0; i < 80; i++) {
            const uint64_t S1 = ror(e, 14) ^ ror(e, 18) ^ ror(e, 41), ch = (e & f) ^ (~e & g), t1 = hh + S1 + ch + K[i] + w[i];
            const uint64_t S0 = ror(a, 28) ^ ror(a, 34) ^ ror(a, 39), mj = (a & b) ^ (a & c) ^ (b & c), t2 = S0 + mj;
            hh = g; g = f; f = e; e = dd + t1; dd = c; c = b; b = a; a = t1 + t2;
        }
        h[0] += a; h[1] += b; h[2] += c; h[3] += dd; h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
    }
    for (int i = 0; i < 8; i++) for (int j = 0; j < 8; j++) out[8 * i + j] = (uint8_t) (h[i] >> (56 - 8 * j));
}
inline void ed25519_keypair(const uint8_t seed[32], uint8_t sk[64], uint8_t pk[32]) {   // sk: the scalar a (32) | the prefix (32)
    uint8_t h[64]; sha512(seed, 32, h); crypto_eddsa_trim_scalar(sk, h); memcpy(sk + 32, h + 32, 32); crypto_eddsa_scalarbase(pk, sk); crypto_wipe(h, 64);
}
inline void ed25519_hash_reduce(uint8_t out[32], const std::string & m) { uint8_t h[64]; sha512((const uint8_t *) m.data(), m.size(), h); crypto_eddsa_reduce(out, h); }
inline void ed25519_sign(uint8_t sig[64], const uint8_t sk[64], const uint8_t pk[32], const std::string & m) {
    uint8_t r[32], R[32], k[32]; ed25519_hash_reduce(r, std::string((const char *) sk + 32, 32) + m); crypto_eddsa_scalarbase(R, r);
    ed25519_hash_reduce(k, std::string((const char *) R, 32) + std::string((const char *) pk, 32) + m);
    memcpy(sig, R, 32); crypto_eddsa_mul_add(sig + 32, k, sk, r); crypto_wipe(r, 32);   // S = k a + r (mod L)
}
inline bool ed25519_verify(const uint8_t sig[64], const uint8_t pk[32], const std::string & m) {
    uint8_t k[32]; ed25519_hash_reduce(k, std::string((const char *) sig, 32) + std::string((const char *) pk, 32) + m); return crypto_eddsa_check_equation(sig, pk, k) == 0;
}

// FIPS 180-4's two SHA-512 examples ("abc", the 896-bit message); RFC 8032's test vectors 1, 2 and 3 (section 7.1): the
// key and the signature exactly, the signature verified, a changed message and a changed signature refused
inline bool selftest() {
    auto hx = [](const uint8_t * p, size_t n) { static const char * dg = "0123456789abcdef"; std::string o; for (size_t i = 0; i < n; i++) { o += dg[p[i] >> 4]; o += dg[p[i] & 15]; } return o; };
    auto raw = [](const char * x) { auto nib = [](char c) { return c <= '9' ? c - '0' : c - 'a' + 10; }; std::string o; for (size_t i = 0; x[i] && x[i + 1]; i += 2) o.push_back((char) (nib(x[i]) << 4 | nib(x[i + 1]))); return o; };
    bool ok = true; uint8_t h[64];
    sha512((const uint8_t *) "abc", 3, h);
    ok = ok && hx(h, 64) == "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f";
    const std::string m896 = "abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmnhijklmnoijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu";
    sha512((const uint8_t *) m896.data(), m896.size(), h);
    ok = ok && hx(h, 64) == "8e959b75dae313da8cf4f72814fc143f8f7779c6eb9f7fa17299aeadb6889018501d289e4900f7e4331b99dec4b5433ac7d329eeb6dd26545e96e55b874be909";
    static const char * const v[3][4] = {   // seed, message, public key, signature
        { "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60", "", "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
          "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b" },
        { "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb", "72", "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
          "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00" },
        { "c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7", "af82", "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
          "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a" } };
    for (auto & e : v) {
        const std::string seed = raw(e[0]), m = raw(e[1]); uint8_t sk[64], pk[32], sig[64];
        ed25519_keypair((const uint8_t *) seed.data(), sk, pk); ed25519_sign(sig, sk, pk, m); crypto_wipe(sk, 64);
        ok = ok && hx(pk, 32) == e[2] && hx(sig, 64) == e[3] && ed25519_verify(sig, pk, m) && !ed25519_verify(sig, pk, m + "x");
        sig[63] ^= 1; ok = ok && !ed25519_verify(sig, pk, m);
    }
    return ok;
}

}   // namespace dncrypto
