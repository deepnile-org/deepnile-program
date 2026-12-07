// der.h: the few DER and PEM readings a public key needs where the system takes the key itself, not its PEM
// (docs/program-spec.md 74: macOS's SecKeyCreateWithData takes the X9.63 point or PKCS#1, not a SubjectPublicKeyInfo).
// Pure functions, no system: the engine's --selftest checks them on every system (dnder::selftest).
#pragma once
#include <cstdint>
#include <cstring>
#include <string>

namespace dnder {

// the PEM's base64 between "-----BEGIN PUBLIC KEY-----" and its END line, decoded; false when it is not exactly so
inline bool pem_body(const std::string& pem, std::string& der) {
    static const char* B = "-----BEGIN PUBLIC KEY-----", * E = "-----END PUBLIC KEY-----";
    size_t b = pem.find(B), e = pem.find(E);
    if (b == std::string::npos || e == std::string::npos || e < b) return false;
    der.clear();
    unsigned acc = 0; int bits = 0, pad = 0;
    for (size_t i = b + strlen(B); i < e; i++) {
        char c = pem[i];
        if (c == '\r' || c == '\n' || c == ' ' || c == '\t') continue;
        int v;
        if (c >= 'A' && c <= 'Z') v = c - 'A';
        else if (c >= 'a' && c <= 'z') v = c - 'a' + 26;
        else if (c >= '0' && c <= '9') v = c - '0' + 52;
        else if (c == '+') v = 62;
        else if (c == '/') v = 63;
        else if (c == '=') { pad++; continue; }
        else return false;
        if (pad) return false;   // nothing after the padding
        acc = (acc << 6) | (unsigned)v; bits += 6;
        if (bits >= 8) { bits -= 8; der.push_back((char)((acc >> bits) & 0xFF)); }
    }
    return pad <= 2 && !der.empty();
}

// one TLV at s[at]: its tag, its content's start and length; false when the length is damaged or runs past the end
inline bool tlv(const std::string& s, size_t at, unsigned char& tag, size_t& start, size_t& len) {
    if (at + 2 > s.size()) return false;
    tag = (unsigned char)s[at];
    unsigned char l = (unsigned char)s[at + 1];
    size_t p = at + 2;
    if (l < 0x80) len = l;
    else {
        int n = l & 0x7F;
        if (n < 1 || n > 3 || p + (size_t)n > s.size()) return false;   // at most 16 MiB: a key is a few hundred bytes
        len = 0;
        for (int i = 0; i < n; i++) len = (len << 8) | (unsigned char)s[p++];
        if (len < 0x80 || (n > 1 && (len >> (8 * (n - 1))) == 0)) return false;   // DER: the shortest form only
    }
    if (p + len > s.size()) return false;
    start = p;
    return true;
}

struct Spki { std::string alg, param, key; bool param_null = false; };   // the OIDs' contents; key: the BIT STRING's bytes
// SEQUENCE { SEQUENCE { OID, OID or NULL }, BIT STRING (no unused bits) }, spanning the whole input
inline bool spki(const std::string& der, Spki& k) {
    unsigned char t; size_t s0, l0, s1, l1, s2, l2;
    if (!tlv(der, 0, t, s0, l0) || t != 0x30 || s0 + l0 != der.size()) return false;
    if (!tlv(der, s0, t, s1, l1) || t != 0x30) return false;
    size_t end1 = s1 + l1;
    if (!tlv(der, s1, t, s2, l2) || t != 0x06 || s2 + l2 > end1) return false;
    k.alg = der.substr(s2, l2);
    size_t at = s2 + l2;
    k.param.clear(); k.param_null = false;
    if (at < end1) {
        size_t s3, l3;
        if (!tlv(der, at, t, s3, l3) || s3 + l3 != end1) return false;
        if (t == 0x06) k.param = der.substr(s3, l3);
        else if (t == 0x05 && l3 == 0) k.param_null = true;
        else return false;
    }
    size_t s4, l4;
    if (!tlv(der, end1, t, s4, l4) || t != 0x03 || s4 + l4 != s0 + l0 || l4 < 2 || der[s4] != 0) return false;
    k.key = der.substr(s4 + 1, l4 - 1);
    return true;
}

// lower-case names: macOS's Security headers define OID_RSA (and others of that form) as macros (P82, the Mac's first build)
static const char der_oid_ec[] = "\x2A\x86\x48\xCE\x3D\x02\x01";           // 1.2.840.10045.2.1 id-ecPublicKey
static const char der_oid_p256[] = "\x2A\x86\x48\xCE\x3D\x03\x01\x07";     // 1.2.840.10045.3.1.7 prime256v1
static const char der_oid_p384[] = "\x2B\x81\x04\x00\x22";                 // 1.3.132.0.34 secp384r1
static const char der_oid_rsa[] = "\x2A\x86\x48\x86\xF7\x0D\x01\x01\x01";  // 1.2.840.113549.1.1.1 rsaEncryption
inline bool is(const std::string& got, const char* oid, size_t n) { return got.size() == n && memcmp(got.data(), oid, n) == 0; }

// the EC curve's bits (256, 384) when the key is that curve's uncompressed point, else 0
inline int ec_bits(const Spki& k) {
    if (!is(k.alg, der_oid_ec, sizeof der_oid_ec - 1) || k.key.empty() || (unsigned char)k.key[0] != 0x04) return 0;
    if (is(k.param, der_oid_p256, sizeof der_oid_p256 - 1) && k.key.size() == 65) return 256;
    if (is(k.param, der_oid_p384, sizeof der_oid_p384 - 1) && k.key.size() == 97) return 384;
    return 0;
}
// the RSA modulus's bits when the key is a PKCS#1 RSAPublicKey (SEQUENCE { INTEGER n, INTEGER e }) under rsaEncryption
// with its NULL parameters, else 0
inline int rsa_bits(const Spki& k) {
    if (!is(k.alg, der_oid_rsa, sizeof der_oid_rsa - 1) || !k.param_null) return 0;
    const std::string& s = k.key;
    unsigned char t; size_t s0, l0, s1, l1, s2, l2;
    if (!tlv(s, 0, t, s0, l0) || t != 0x30 || s0 + l0 != s.size()) return 0;
    if (!tlv(s, s0, t, s1, l1) || t != 0x02 || l1 < 1) return 0;
    if (!tlv(s, s1 + l1, t, s2, l2) || t != 0x02 || s2 + l2 != s.size() || l2 < 1) return 0;
    if ((unsigned char)s[s1] & 0x80) return 0;   // a negative modulus
    size_t i = s1, n = l1;
    while (n > 1 && s[i] == 0) { i++; n--; }      // the sign's zero
    int bits = (int)n * 8;
    for (unsigned char top = (unsigned char)s[i]; bits > 0 && !(top & 0x80); top <<= 1) bits--;
    return bits;
}

// --selftest's cases (program-spec 74): keys built here, byte by byte, so no file is needed
namespace test {
inline std::string len(size_t n) {
    if (n < 0x80) return std::string(1, (char)n);
    if (n < 0x100) return std::string("\x81") + (char)n;
    return std::string("\x82") + (char)(n >> 8) + (char)(n & 0xFF);
}
inline std::string t(char tag, const std::string& v) { return std::string(1, tag) + len(v.size()) + v; }
inline std::string ec(const char* curve, size_t cn, size_t point) {
    std::string p(point, '\x11'); p[0] = '\x04';
    return t(0x30, t(0x30, t(0x06, std::string(der_oid_ec, sizeof der_oid_ec - 1)) + t(0x06, std::string(curve, cn))) + t(0x03, std::string(1, '\0') + p));
}
inline std::string rsa(size_t mod_bytes) {
    std::string n(mod_bytes, '\x5A'); n[0] = '\xC3';
    std::string body = t(0x30, t(0x02, std::string(1, '\0') + n) + t(0x02, std::string("\x01\x00\x01", 3)));
    return t(0x30, t(0x30, t(0x06, std::string(der_oid_rsa, sizeof der_oid_rsa - 1)) + t(0x05, "")) + t(0x03, std::string(1, '\0') + body));
}
}   // namespace test
// check(ok, what) for each case
inline void selftest(void (*check)(bool ok, const char* what)) {
    Spki k;
    check(spki(test::ec(der_oid_p256, sizeof der_oid_p256 - 1, 65), k) && ec_bits(k) == 256, "der: a P-256 key is read as P-256");
    check(spki(test::ec(der_oid_p384, sizeof der_oid_p384 - 1, 97), k) && ec_bits(k) == 384, "der: a P-384 key is read as P-384");
    check(spki(test::ec(der_oid_p256, sizeof der_oid_p256 - 1, 97), k) && ec_bits(k) == 0, "der: a point of the wrong size for its curve is refused");
    check(spki(test::rsa(256), k) && rsa_bits(k) == 2048, "der: an RSA-2048 key is read as 2048 bits");
    check(spki(test::rsa(128), k) && rsa_bits(k) == 1024, "der: an RSA-1024 key is read as 1024 bits (the caller refuses it)");
    std::string bad = test::rsa(256); bad[2] = '\xFF';
    check(!spki(bad, k), "der: a damaged length is refused");
    std::string trail = test::ec(der_oid_p256, sizeof der_oid_p256 - 1, 65) + "x";
    check(!spki(trail, k), "der: bytes after the key are refused");
    std::string der;
    check(pem_body("-----BEGIN PUBLIC KEY-----\nAAEC\n-----END PUBLIC KEY-----\n", der) && der == std::string("\0\1\2", 3), "der: a PEM's body is decoded");
    check(!pem_body("-----BEGIN PUBLIC KEY-----\nAA=B\n-----END PUBLIC KEY-----\n", der), "der: a PEM with bytes after its padding is refused");
}

}   // namespace dnder
