// dn-random.h: the system's own random source, one copy for every program of the network (round 984).
//
// Until round 984 the same function was written twice, statement for statement: tools\mt-link\mt-node.cpp (v7) and
// tools\mt-block\mt-id.h (round 285). It is moved here unchanged (the invariant CR-I3): on Windows BCryptGenRandom with
// the system's preferred generator, false when it does not return 0; on every other system getentropy, 256 bytes a call
// at most (its own bound), false at the first call refused. Never a generator of the program's own, never a fallback:
// a caller that gets false has no random bytes and says so (keys are made from nothing else).
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN   // (a program that includes this file first: windows.h without the old winsock)
#endif
#include <windows.h>
#include <bcrypt.h>
#pragma comment(lib, "bcrypt.lib")
#else
#include <sys/random.h>
#include <unistd.h>
#endif

namespace dncrypto {

#ifdef _WIN32
inline bool os_random(uint8_t * p, size_t n) { return BCryptGenRandom(nullptr, p, (ULONG) n, BCRYPT_USE_SYSTEM_PREFERRED_RNG) == 0; }
#else
inline bool os_random(uint8_t * p, size_t n) { while (n > 0) { const size_t k = n > 256 ? 256 : n; if (getentropy(p, k) != 0) return false; p += k; n -= k; } return true; }
#endif

// CR-I3's check of the source's form, pure (no file, no socket, no wait): a draw of 32 bytes and one of 600 (three calls
// of getentropy where that is the source) each answer true; no draw leaves its buffer as it was given (all zero, then
// all 0xa5); two draws of 32 bytes differ; a guard byte past each buffer's end is untouched. A chance failure needs 32
// equal bytes from the system: never. false: the source's form is not the one written above
inline bool os_random_selftest() {
    uint8_t a[33], b[33], big[601];
    memset(a, 0, sizeof a); memset(b, 0xa5, sizeof b); memset(big, 0, sizeof big); a[32] = 0x5c; b[32] = 0x5c; big[600] = 0x5c;
    if (!os_random(a, 32) || !os_random(b, 32) || !os_random(big, 600)) return false;
    if (a[32] != 0x5c || b[32] != 0x5c || big[600] != 0x5c) return false;
    bool a0 = true, b5 = true, tail0 = true; for (int i = 0; i < 32; i++) { if (a[i]) a0 = false; if (b[i] != 0xa5) b5 = false; }
    for (int i = 512; i < 600; i++) if (big[i]) tail0 = false;   // the third call's part of the long draw
    return !a0 && !b5 && !tail0 && memcmp(a, b, 32) != 0;
}

}   // namespace dncrypto
