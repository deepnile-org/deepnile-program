// mt-id.h: a device's key and what it signs in the block layer (docs\block-layer-spec.md I23, I24; round 285).
//
// Ed25519 (RFC 8032) and SHA-512 are tools\crypto\dn-sign.h's (round 308, plan 08.3): the one copy mt-node, mt-block and
// mt-card all use, with Monocypher beside it. This file keeps the block layer's own: the key file, the session after the
// greeting, what a member signs. Keys only from the system's own random source, never the program's.
#pragma once
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <fcntl.h>
#include <sys/stat.h>
#if __has_include("../crypto/dn-sign.h")
#include "../crypto/dn-sign.h"   // round 308 (plan 08.3): Ed25519, SHA-512 and Monocypher, one folder for the three programs
#include "../crypto/dn-random.h"   // round 984 (link-security-spec's CR-I3): the system's random source, the one copy
#else
#include "dn-sign.h"   // (the Mac's flat package of mt-node: dn-sign.h and monocypher\ beside mt-node.cpp; v9.3i)
#include "dn-random.h"   // (round 984: the flat package carries it beside dn-sign.h)
#endif
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN   // (a program that includes this file first: windows.h without the old winsock)
#endif
#include <windows.h>
#include <bcrypt.h>
#include <io.h>
#pragma comment(lib, "bcrypt.lib")
#include <wincrypt.h>   // plan 06.4 (link-security-spec 9d): a key file protected by DPAPI ("DNK1" 'D'), read by load_key
#pragma comment(lib, "crypt32.lib")
#else
#include <sys/random.h>
#include <unistd.h>
#endif
#include <cstdlib>
#if defined(__linux__)
#include <dlfcn.h>   // E.9 (link-security-spec 9e): libsecret, loaded at run time (no program links it)
#include <chrono>    // E.9 (e) (9e "a keyring that never answers", round P93): each libsecret call on a thread of its own
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#ifndef MT_ID_KEYRING_WAIT_MS
#define MT_ID_KEYRING_WAIT_MS 5000   // the wait for a call with no dialog (SEC-I8); only a test build sets it at its compile
#endif
#include <poll.h>         // E.9 (d) (link-security-spec 9e.1, round P101): the TPM's own commands to /dev/tpmrm0, no library
#include <sys/socket.h>   // (and to the test switch's Unix socket: swtpm's raw command channel)
#include <sys/un.h>
#endif
#if defined(__APPLE__) && defined(DN_KEYCHAIN)
#include <Security/Security.h>   // E.9 (9e): the Keychain; built with -framework Security -framework CoreFoundation (plan 10b's M2)
#include <mutex>   // round 984 (9e, SEC-I10): the Keychain reader's calls one at a time
#endif

namespace mtid {

// round 984 (link-security-spec's CR-I3): os_random is tools\crypto\dn-random.h's, the one copy mt-node uses too (the same
// calls: BCryptGenRandom on Windows, getentropy elsewhere); mtid::os_random stays its name here. The text written here
// until then is kept in tools\mt-block\old\r984-mt-id-os_random.inc
using dncrypto::os_random;

// round 308 (plan 08.3): SHA-512 and Ed25519 are tools\crypto\dn-sign.h's; the block layer calls them by these names
using dncrypto::sha512; using dncrypto::ed25519_keypair; using dncrypto::ed25519_hash_reduce; using dncrypto::ed25519_sign; using dncrypto::ed25519_verify;

inline std::string hex(const uint8_t * p, size_t n) { static const char * d = "0123456789abcdef"; std::string o; for (size_t i = 0; i < n; i++) { o += d[p[i] >> 4]; o += d[p[i] & 15]; } return o; }
inline bool unhex(const std::string & s, uint8_t * out, size_t n) {   // exactly n bytes of lower-case hex (one spelling of a key: it is a name)
    if (s.size() != 2 * n) return false;
    for (size_t i = 0; i < 2 * n; i++) { const char c = s[i]; const int v = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1; if (v < 0) return false; if (i % 2 == 0) out[i / 2] = (uint8_t) (v << 4); else out[i / 2] |= (uint8_t) v; }
    return true;
}

struct DevKey { uint8_t sk[64] = { 0 }, pk[32] = { 0 }; bool kept = false; std::string name() const { return hex(pk, 32); } };

// The device's key: read from its file, or made (the system's random source) and written there, a file only its owner
// reads (0600; on Windows the folder's rights: the installed program's store is the user's own). No file given: a key
// for this run only. Returns "" or why not (the member then does not start: it never runs under another name silently).
// plan 06.4 (block-layer-spec I23 "One device, one key"; link-security-spec 9d): the link's static X25519 secret from the
// device's seed S: BLAKE2b-256 keyed with S over the 19 bytes "DNILE-LINK-X25519-1" (domain separation, as WireGuard and
// Noise derive keys with BLAKE2): neither key reveals the other or S (KEY-I1: one device, one secret seed)
inline void link_secret(const uint8_t seed[32], uint8_t x_sk[32]) { crypto_blake2b_keyed(x_sk, 32, seed, 32, (const uint8_t *) "DNILE-LINK-X25519-1", 19); }
// ---- E.9 (link-security-spec 9e, round 377): Linux's "DNK1" 'S' and macOS's "DNK1" 'K'. The file names an item by its
// id (32 lower-case hex: 16 random bytes when sealed, then a newline or nothing) and the system holds the seed's 64 hex.
// keyring_form_id: the id of such a file's bytes, "" when it is damaged
inline std::string keyring_form_id(const std::string & raw) {
    if (raw.size() < 5) return "";
    std::string s = raw.substr(5);
    if (s.size() >= 2 && s.compare(s.size() - 2, 2, "\r\n") == 0) s.resize(s.size() - 2); else if (!s.empty() && s.back() == '\n') s.pop_back();
    if (s.size() != 32) return "";
    for (const char ch : s) if (!((ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f'))) return "";
    return s;
}
#if defined(__linux__)
namespace ss {   // the few parts of libsecret 0.19+ that 9e uses, declared as its headers declare them (test_keyring.sh's KR9 compares)
struct SchemaAttr { const char * name; int type; };   // SecretSchemaAttribute (SECRET_SCHEMA_ATTRIBUTE_STRING = 0)
struct Schema { const char * name; int flags; SchemaAttr attributes[32]; int reserved; void * reserved1, * reserved2, * reserved3, * reserved4, * reserved5, * reserved6, * reserved7; };   // SecretSchema
struct Error { uint32_t domain; int code; char * message; };   // GError
struct List { void * data; List * next; List * prev; };   // GList
enum { SEARCH_UNLOCK = 1 << 2, SEARCH_LOAD_SECRETS = 1 << 3 };   // SECRET_SEARCH_UNLOCK: keyring_unlock's alone (SEC-I4); SECRET_SEARCH_LOAD_SECRETS
struct Lib {
    void * h = nullptr; bool old = false;
    List * (*search)(const Schema *, int, void *, Error **, ...) = nullptr;
    int (*store)(const Schema *, const char *, const char *, const char *, void *, Error **, ...) = nullptr;
    int (*clear)(const Schema *, void *, Error **, ...) = nullptr;
    void * (*retrieve)(void *, void *, Error **) = nullptr;
    const char * (*text)(void *) = nullptr; void (*value_unref)(void *) = nullptr; int (*locked)(void *) = nullptr;
    void (*list_free)(List *) = nullptr; void (*unref)(void *) = nullptr; void (*error_free)(Error *) = nullptr;
};
inline Lib & lib() {   // loaded once, at the first 'S' file (a function's static: one load across threads)
    static Lib L = [] {
        Lib l; const char * t = getenv("DN_TEST_SECRET_LIB");   // the test switch (KR6); no release sets it (P-I14)
        l.h = dlopen(t && *t ? t : "libsecret-1.so.0", RTLD_NOW | RTLD_LOCAL); if (!l.h) return l;
        auto f = [&](const char * n) { return dlsym(l.h, n); };   // (glib's three come through libsecret's own dependencies)
        l.search = (decltype(l.search)) f("secret_password_search_sync"); l.store = (decltype(l.store)) f("secret_password_store_sync");
        l.clear = (decltype(l.clear)) f("secret_password_clear_sync"); l.retrieve = (decltype(l.retrieve)) f("secret_retrievable_retrieve_secret_sync");
        l.text = (decltype(l.text)) f("secret_value_get_text"); l.value_unref = (decltype(l.value_unref)) f("secret_value_unref");
        l.locked = (decltype(l.locked)) f("secret_item_get_locked");
        l.list_free = (decltype(l.list_free)) f("g_list_free"); l.unref = (decltype(l.unref)) f("g_object_unref"); l.error_free = (decltype(l.error_free)) f("g_error_free");
        l.old = !(l.search && l.store && l.clear && l.retrieve && l.text && l.value_unref && l.list_free && l.unref && l.error_free);
        return l; }();
    return L;
}
inline const Schema * schema() {   // "org.deepnile.Key1", one string attribute "id"; libsecret adds and matches xdg:schema
    static const Schema s = { "org.deepnile.Key1", 0, { { "id", 0 }, { nullptr, 0 } }, 0, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr };
    return &s;
}
inline std::string take_error(Error * e) { std::string m = e && e->message ? e->message : "no reason given"; if (e) lib().error_free(e); return m; }
inline void free_list(List * li) { Lib & l = lib(); for (List * p = li; p; p = p->next) if (p->data) l.unref(p->data); if (li) l.list_free(li); }
// the 64 hex an item holds, found by its id with no unlock (SEC-I4): 0 found (text), 1 no libsecret, 2 older than 0.19,
// 3 no keyring answers (why), 4 no such item, 5 the item locked, 6 not read (why). unlock: keyring_unlock's alone.
// The call itself, with no limit: find() below is what callers use (P93)
inline int find_now(const std::string & id, std::string & text, std::string & why, bool unlock) {
    Lib & l = lib(); if (!l.h) return 1; if (l.old) return 2;
    Error * e = nullptr;
    List * li = l.search(schema(), SEARCH_LOAD_SECRETS | (unlock ? SEARCH_UNLOCK : 0), nullptr, &e, "id", id.c_str(), (const char *) nullptr);
    if (e) { why = take_error(e); free_list(li); return 3; }
    if (!li) return 4;
    int kind = 0; Error * e2 = nullptr; void * v = l.retrieve(li->data, nullptr, &e2);
    if (!v) { const bool lk = l.locked && l.locked(li->data); why = take_error(e2); kind = lk ? 5 : 6; }
    else { if (e2) l.error_free(e2); const char * t = l.text(v); text = t ? t : ""; l.value_unref(v); }
    free_list(li);
    return kind;
}
// E.9 (e) (link-security-spec 9e, round P93; SEC-I8, SEC-I9): a libsecret call on a thread of its own. Its caller waits
// for it at most MT_ID_KEYRING_WAIT_MS when it cannot show a dialog; a call that may show one (dialog) is waited for as
// long as the service still answers a search with no dialog, asked every MT_ID_KEYRING_WAIT_MS. A call that answers after
// its caller stopped waiting wipes what it holds, runs its late step (a store's: its own item cleared) and ends by itself.
// The thread holds only its own copies and the shared box: nothing of its caller's.
// SEC-I9 (the network session's condition, 4 Dec): at most one call of the keyring's runs in a process, besides the one
// liveness search of a call with a dialog, so at most two threads. While a call still runs after its caller stopped
// waiting, every new call answers 3 at once (busy()) and starts nothing; a call that finds another running waits for it at
// most MT_ID_KEYRING_WAIT_MS, then answers the same
struct Box { std::mutex m; std::condition_variable cv; bool done = false, gone = false; int kind = 3; std::string text, why; };
struct Gate { std::mutex m; std::condition_variable cv; int running = 0, stuck = 0; };
inline Gate & gate() { static Gate * g = new Gate; return *g; }   // never destroyed: a stuck thread may still use it at the exit
using Call = std::function<int(std::string &, std::string &)>;
inline std::string no_answer() {
    const int ms = MT_ID_KEYRING_WAIT_MS;
    return "no answer in " + (ms % 1000 ? std::to_string(ms) + " ms" : std::to_string(ms / 1000) + " s");
}
inline std::string busy() { return "an earlier call to it has no answer yet"; }
inline bool alive();
// true with b's answer; false when no answer came in time or another call held the way (b->why: no_answer() or busy()).
// probe: the liveness search of a call with a dialog, the one call admitted beside it
inline bool waited(Call call, std::shared_ptr<Box> & b, bool dialog, std::function<void(int)> late = nullptr, bool probe = false) {
    b = std::make_shared<Box>();
    Gate & q = gate();
    {
        std::unique_lock<std::mutex> l(q.m);
        if (!probe && q.stuck == 0 && q.running > 0)
            q.cv.wait_for(l, std::chrono::milliseconds(MT_ID_KEYRING_WAIT_MS), [&] { return q.running == 0 || q.stuck > 0; });
        if (q.stuck > 0 || q.running > (probe ? 1 : 0)) { b->why = busy(); return false; }
        ++q.running;
    }
    std::shared_ptr<Box> s = b;
    try {
        std::thread([s, call = std::move(call), late = std::move(late)]() mutable {
            std::string t, w; const int k = call(t, w);
            bool gone;
            { std::lock_guard<std::mutex> g(s->m); gone = s->gone; if (!gone) { s->kind = k; s->text.swap(t); s->why.swap(w); s->done = true; s->cv.notify_all(); } }
            if (gone) { if (!t.empty()) crypto_wipe(&t[0], t.size()); if (late) late(k); }
            Gate & q = gate();
            { std::lock_guard<std::mutex> g(q.m); --q.running; if (gone) --q.stuck; }   // its late step done too: one call
            q.cv.notify_all();
        }).detach();
    } catch (...) {   // (the call's copies are gone with it: nothing asked)
        { std::lock_guard<std::mutex> l(q.m); --q.running; }
        q.cv.notify_all(); b->why = "no thread could be started"; return true;
    }
    std::unique_lock<std::mutex> g(b->m);
    for (;;) {
        if (b->cv.wait_for(g, std::chrono::milliseconds(MT_ID_KEYRING_WAIT_MS), [&] { return b->done; })) return true;
        if (dialog) {
            g.unlock();
            const bool up = alive();   // the service asked a search with no dialog, itself bounded
            g.lock();
            if (b->done) return true;
            if (up) continue;
        }
        // stopped waiting, under b->m: the thread sees gone only after the stuck count holds it (one lock order: b->m, then q.m)
        { std::lock_guard<std::mutex> l(q.m); b->gone = true; ++q.stuck; }
        b->why = no_answer(); return false;
    }
}
// find_now's codes, the call waited for as above: 3 with no_answer() (and "while its dialog was open" for keyring_unlock's
// unlocking search) or busy() when no answer came
inline int ask(const std::string & id, std::string & text, std::string & why, bool unlock, bool probe) {
    std::shared_ptr<Box> b;
    const std::string i = id;
    if (!waited([i, unlock](std::string & t, std::string & w) { return find_now(i, t, w, unlock); }, b, unlock, nullptr, probe)) {
        why = b->why + (unlock && b->why == no_answer() ? " while its dialog was open" : ""); return 3;
    }
    text.swap(b->text); why = b->why; return b->kind;
}
// what callers use
inline int find(const std::string & id, std::string & text, std::string & why, bool unlock = false) { return ask(id, text, why, unlock, false); }
inline bool alive() {   // a search for an id no key has (32 zeros), with no dialog: did the service answer in time?
    std::string t, w; const int k = ask(std::string(32, '0'), t, w, false, true);
    if (!t.empty()) crypto_wipe(&t[0], t.size());
    return !(k == 3 && (w == no_answer() || w == busy()));
}
// a refused item's clear, waited for at most MT_ID_KEYRING_WAIT_MS (a late one is still made by its thread)
inline void clear_id(const std::string & id) {
    std::shared_ptr<Box> b;
    const std::string i = id;
    waited([i](std::string &, std::string &) { Lib & l = lib(); Error * e = nullptr; l.clear(schema(), nullptr, &e, "id", i.c_str(), (const char *) nullptr); if (e) l.error_free(e); return 0; }, b, false);
}
// the writer's store into the default collection (it may show the owner a dialog): 1 stored, 0 not (why); the seed's
// hex is moved into the call and wiped there. Stored after its caller stopped waiting: its own item cleared (SEC-I5)
inline int store(const std::string & id, const std::string & label, std::string & seed_hex, std::string & why) {
    std::shared_ptr<Box> b;
    const std::string i = id, lb = label;
    std::string h; h.swap(seed_hex);
    Call c = [i, lb, h = std::move(h)](std::string &, std::string & w) mutable {
        Lib & l = lib(); Error * e = nullptr;
        const int ok = l.store(schema(), "default", lb.c_str(), h.c_str(), nullptr, &e, "id", i.c_str(), (const char *) nullptr);
        if (!h.empty()) crypto_wipe(&h[0], h.size());
        if (ok && !e) return 1;
        w = take_error(e); return 0;
    };
    auto late = [i](int k) { if (k == 1) { Lib & l = lib(); Error * e = nullptr; l.clear(schema(), nullptr, &e, "id", i.c_str(), (const char *) nullptr); if (e) l.error_free(e); } };
    if (!waited(std::move(c), b, true, late)) { why = b->why + (b->why == no_answer() ? " while its dialog was open" : ""); return 0; }
    why = b->why; return b->kind;
}
}   // namespace ss
#endif
#if defined(__APPLE__) && defined(DN_KEYCHAIN)
// the 64 hex a 'K' item holds (service "org.deepnile.key", account the id), with no interface: 0 found, 4 absent,
// 7 not allowed (this program is not on its access list, or the keychain would ask), 6 another status (status)
// round 984 (link-security-spec 9e "The keychain's own interaction off", SEC-I10; open item E.19 (c), ID16K's step 3):
// the query's kSecUseAuthenticationUIFail does not reach the access list of a login keychain item (the legacy form the
// writer's SecAccessCreate makes), so a reader the list does not name was asked about on the owner's screen. The
// keychain's own user interaction is therefore turned off for this one call and set back to what it was after it,
// whatever the call answered; the state is the process's, so the calls go one at a time (kc_gate). When it cannot be
// turned off the item is not asked for at all: 6 with that status. The two calls are the legacy keychain's and marked
// deprecated with the rest of it; the notice is silenced at those lines alone. WRITTEN on a PC, never compiled there
inline std::mutex & kc_gate() { static std::mutex * m = new std::mutex; return *m; }   // never destroyed (a thread may hold it at the exit)
inline int kc_find(const std::string & id, std::string & text, int & status) {
    CFStringRef acc = CFStringCreateWithCString(nullptr, id.c_str(), kCFStringEncodingUTF8);
    const void * keys[] = { kSecClass, kSecAttrService, kSecAttrAccount, kSecReturnData, kSecMatchLimit, kSecUseAuthenticationUI };
    const void * vals[] = { kSecClassGenericPassword, CFSTR("org.deepnile.key"), acc, kCFBooleanTrue, kSecMatchLimitOne, kSecUseAuthenticationUIFail };
    CFDictionaryRef q = CFDictionaryCreate(nullptr, keys, vals, 6, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFTypeRef out = nullptr; OSStatus st = errSecSuccess; bool asked = false;
    {   std::lock_guard<std::mutex> one_call(kc_gate());
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        Boolean was = true; const bool had = SecKeychainGetUserInteractionAllowed(&was) == errSecSuccess;   // (not read: the system's own default, allowed)
        st = SecKeychainSetUserInteractionAllowed(false);
        if (st == errSecSuccess) { asked = true; st = SecItemCopyMatching(q, &out); SecKeychainSetUserInteractionAllowed(had ? was : (Boolean) true); }
#pragma clang diagnostic pop
    }
    CFRelease(q); CFRelease(acc); status = (int) st;
    if (!asked) return 6;   // the interaction could not be turned off: the item not asked for (SEC-I10)
    if (st == errSecSuccess && out && CFGetTypeID(out) == CFDataGetTypeID()) text.assign((const char *) CFDataGetBytePtr((CFDataRef) out), (size_t) CFDataGetLength((CFDataRef) out));
    if (out) CFRelease(out);   // (CoreFoundation does not wipe the data's bytes when it frees them: named in 9e's Mac round)
    return st == errSecSuccess ? 0 : st == errSecItemNotFound ? 4 : (st == errSecInteractionNotAllowed || st == errSecAuthFailed) ? 7 : 6;
}
#endif
// ---- E.9 (d) (link-security-spec 9e.1, round P101): "DNK1" 'T', a seed sealed by this machine's TPM 2.0. The file:
// "DNK1T", a u16 LE length and the TPM2B_PUBLIC, a u16 LE length and the TPM2B_PRIVATE (each with its own big-endian
// size first), 1,024 bytes at most. Its lengths checked with no TPM asked (TPM-I2): true when whole
inline bool tpm_form_parts(const std::string & raw, std::string & pub, std::string & priv) {
    if (raw.size() < 9 || raw.size() > 1024 || raw.compare(0, 5, "DNK1T") != 0) return false;
    size_t at = 5;
    auto part = [&](std::string & out) {
        if (raw.size() - at < 2) return false;
        const size_t n = (size_t) (uint8_t) raw[at] | (size_t) (uint8_t) raw[at + 1] << 8; at += 2;
        if (n < 2 || raw.size() - at < n) return false;
        out = raw.substr(at, n); at += n;
        return ((size_t) (uint8_t) out[0] << 8 | (uint8_t) out[1]) == n - 2;   // the TPM2B's own size: what follows it
    };
    return part(pub) && part(priv) && at == raw.size();
}
#if defined(__linux__)
namespace tpm {   // the TPM 2.0 Library's commands (Part 3), big-endian, to the kernel's resource manager: no library
inline void u16(std::string & s, uint16_t v) { s += (char) (v >> 8); s += (char) v; }
inline void u32(std::string & s, uint32_t v) { for (int i = 3; i >= 0; i--) s += (char) (v >> (8 * i)); }
inline uint32_t be32(const std::string & s, size_t at) { uint32_t v = 0; for (int i = 0; i < 4; i++) v = v << 8 | (uint8_t) s[at + i]; return v; }
inline uint16_t be16(const std::string & s, size_t at) { return (uint16_t) ((uint8_t) s[at] << 8 | (uint8_t) s[at + 1]); }
inline void wipe(std::string & s) { if (!s.empty()) crypto_wipe(&s[0], s.size()); s.clear(); }
constexpr uint32_t RH_OWNER = 0x40000001, RS_PW = 0x40000009;
constexpr uint32_t CC_CREATE_PRIMARY = 0x131, CC_CREATE = 0x153, CC_LOAD = 0x157, CC_UNSEAL = 0x15E, CC_FLUSH = 0x165;
// the device: /dev/tpmrm0, or the test switch's Unix socket (9e.1's tests; no release sets it, P-I14). 0 open; 1 not
// there; 2 refused; 3 another failure; why and the path's name given
struct Dev {
    int fd = -1; std::string name;
    ~Dev() { if (fd >= 0) close(fd); }
};
inline int open_dev(Dev & d, std::string & why) {
    const char * t = getenv("DN_TEST_TPM_SOCKET");
    auto kind = [](int e) { return e == ENOENT || e == ENOTDIR || e == ENODEV || e == ENXIO || e == ECONNREFUSED ? 1 : e == EACCES || e == EPERM ? 2 : 3; };
    if (t && *t) {
        d.name = t;
        sockaddr_un a; memset(&a, 0, sizeof a); a.sun_family = AF_UNIX;
        if (strlen(t) >= sizeof a.sun_path) { why = "the socket's path is too long"; return 3; }
        memcpy(a.sun_path, t, strlen(t));
        const int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (fd < 0) { why = strerror(errno); return 3; }
        if (connect(fd, (sockaddr *) &a, sizeof a) != 0) { const int e = errno; close(fd); why = strerror(e); return kind(e); }
        d.fd = fd; return 0;
    }
    d.name = "/dev/tpmrm0";
    const int fd = open("/dev/tpmrm0", O_RDWR | O_CLOEXEC);
    if (fd < 0) { const int e = errno; why = strerror(e); return kind(e); }
    d.fd = fd; return 0;
}
// one command, its whole answer: true and the TPM's code in rc, or false and why (the answer's lengths checked: an
// answer shorter than its header says, or over 4,096 bytes, is not understood)
inline bool send(Dev & d, const std::string & cmd, std::string & ans, uint32_t & rc, std::string & why) {
    for (size_t off = 0; off < cmd.size();) {
        const ssize_t n = write(d.fd, cmd.data() + off, cmd.size() - off);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) { why = "the command was not sent whole"; return false; }
        off += (size_t) n;
    }
    wipe(ans); ans.assign(4096, '\0');
    size_t got = 0, want = 10;
    while (got < want) {
        pollfd p; p.fd = d.fd; p.events = POLLIN; p.revents = 0;
        const int pr = poll(&p, 1, 60000);   // the device's write waits for the chip itself (the kernel's driver bounds it)
        if (pr < 0 && errno == EINTR) continue;
        if (pr == 0) { why = "no answer in 60 s"; return false; }
        const ssize_t n = read(d.fd, &ans[got], ans.size() - got);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) { why = "its answer ended after " + std::to_string(got) + " bytes"; return false; }
        got += (size_t) n;
        if (got >= 10) {
            want = be32(ans, 2);
            if (want < 10 || want > 4096) { why = "an answer of " + std::to_string(want) + " bytes by its header"; return false; }
            if (got > want) { why = "an answer longer than its header says"; return false; }
        }
    }
    ans.resize(want); rc = be32(ans, 6); return true;
}
// a command on one handle with the password session (an empty password: 9e.1)
inline std::string with_pw(uint32_t code, uint32_t handle, const std::string & params) {
    std::string c; u16(c, 0x8002); u32(c, 0); u32(c, code); u32(c, handle);
    u32(c, 9); u32(c, RS_PW); u16(c, 0); c += (char) 0; u16(c, 0);   // the session: its handle, no nonce, no attribute, no hmac
    c += params;
    for (int i = 0; i < 4; i++) c[2 + i] = (char) (c.size() >> (8 * (3 - i)));
    return c;
}
// a call's commands, TPM_RC_RETRY, _YIELDED and _TESTING sent again after 250 ms, 3 more times at most (about 1 s):
// 0 done, 1 the TPM's code in rc (not 0), 2 not understood (why)
inline int run(Dev & d, const std::string & cmd, std::string & ans, uint32_t & rc, std::string & why) {
    for (int turn = 0;; turn++) {
        if (!send(d, cmd, ans, rc, why)) return 2;
        if ((rc == 0x922 || rc == 0x908 || rc == 0x90A) && turn < 3) { std::this_thread::sleep_for(std::chrono::milliseconds(250)); continue; }
        return rc == 0 ? 0 : 1;
    }
}
inline void flush(Dev & d, uint32_t h) {   // SEC-I7: every transient handle a call makes, before it returns
    std::string c, a, why; uint32_t rc = 0;
    u16(c, 0x8001); u32(c, 14); u32(c, CC_FLUSH); u32(c, h);
    send(d, c, a, rc, why);   // (a refusal here leaves nothing to do: the resource manager flushes it at the close too)
}
// the storage key (9e.1's template, the shape of the TCG Provisioning Guidance's ECC P-256 SRK): made again each time
inline std::string srk_public() {
    std::string t; u16(t, 0x0023); u16(t, 0x000B); u32(t, 0x00030472); u16(t, 0);   // ECC, SHA-256, its attributes, no policy
    u16(t, 0x0006); u16(t, 128); u16(t, 0x0043);   // AES-128, CFB
    u16(t, 0x0010); u16(t, 0x0003); u16(t, 0x0010);   // scheme NULL, NIST P-256, kdf NULL
    u16(t, 0); u16(t, 0);   // unique: x and y empty
    std::string p; u16(p, (uint16_t) t.size()); return p + t;
}
inline std::string sealed_public() {   // KEYEDHASH, SHA-256, fixedTPM fixedParent userWithAuth noDA, no policy (no PCR), NULL
    std::string t; u16(t, 0x0008); u16(t, 0x000B); u32(t, 0x00000452); u16(t, 0); u16(t, 0x0010); u16(t, 0);
    std::string p; u16(p, (uint16_t) t.size()); return p + t;
}
// a call's state: the device, its handles (flushed by the destructor: every path), its last code
struct Call {
    Dev d; uint32_t primary = 0, object = 0;
    ~Call() { if (d.fd >= 0) { if (object) flush(d, object); if (primary) flush(d, primary); } }
};
// the storage key under the owner hierarchy: 0 made, 1 the TPM's code, 2 not understood
inline int make_primary(Call & c, uint32_t & rc, std::string & why) {
    std::string p; u16(p, 4); u16(p, 0); u16(p, 0);   // inSensitive: no auth value, no data
    p += srk_public(); u16(p, 0); u32(p, 0);   // outsideInfo empty, no PCR selection
    std::string a; const int r = run(c.d, with_pw(CC_CREATE_PRIMARY, RH_OWNER, p), a, rc, why);
    if (r) return r;
    if (a.size() < 14) { why = "CreatePrimary's answer has no handle"; return 2; }
    c.primary = be32(a, 10); return 0;
}
}   // namespace tpm
#endif
// E.9 (d) (9e.1): a 'T' file's bytes -> its seed: "" or why not (9e.1's messages); every clear copy wiped
inline std::string seed_from_tpm(const std::string & raw, uint8_t seed[32], const std::string & fn) {
    std::string pub, priv;
    if (!tpm_form_parts(raw, pub, priv)) return "its key file " + fn + " is damaged (DNK1T)";   // TPM-I2: before the TPM
#if defined(__linux__)
    const std::string pre = "its key file " + fn + " is sealed by this machine's TPM (DNK1T), ";
    tpm::Call c; std::string why; uint32_t rc = 0;
    const int o = tpm::open_dev(c.d, why);
    if (o == 1) return pre + "and this system shows no TPM (" + c.d.name + ")";
    if (o == 2) return pre + "and this account cannot open it (" + c.d.name + "): its owner's setup gives that access";
    if (o) return pre + "and its device could not be opened (" + c.d.name + ": " + why + ")";
    auto code = [&](uint32_t v) { char b[16]; snprintf(b, sizeof b, "0x%X", (unsigned) v); return std::string(b); };
    auto busy = [&](uint32_t v) { return v == 0x922 || v == 0x908 || v == 0x90A; };
    int r = tpm::make_primary(c, rc, why);
    if (r == 2) return pre + "whose answer was not understood (" + why + ")";
    if (r == 1) return pre + (busy(rc) ? "which stayed busy (TPM code " + code(rc) + ")" : "which refused to make its storage key (TPM code " + code(rc) + ")");
    std::string p = priv + pub, a;
    r = tpm::run(c.d, tpm::with_pw(tpm::CC_LOAD, c.primary, p), a, rc, why);
    if (r == 2) return pre + "whose answer was not understood (" + why + ")";
    if (r == 1) return busy(rc) ? pre + "which stayed busy (TPM code " + code(rc) + ")" : "its key file " + fn + " was sealed by another TPM, or this TPM was cleared: the key cannot be opened here (TPM code " + code(rc) + ")";
    if (a.size() < 14) return pre + "whose answer was not understood (Load's answer has no handle)";
    c.object = tpm::be32(a, 10);
    r = tpm::run(c.d, tpm::with_pw(tpm::CC_UNSEAL, c.object, std::string()), a, rc, why);
    if (r == 2) { tpm::wipe(a); return pre + "whose answer was not understood (" + why + ")"; }
    if (r == 1) return busy(rc) ? pre + "which stayed busy (TPM code " + code(rc) + ")" : "its key file " + fn + " was sealed by another TPM, or this TPM was cleared: the key cannot be opened here (TPM code " + code(rc) + ")";
    const bool whole = a.size() >= 16 && tpm::be32(a, 10) + 14 <= a.size() && tpm::be16(a, 14) == 32 && a.size() >= 16 + 32;
    if (whole) memcpy(seed, &a[16], 32);
    tpm::wipe(a);
    return whole ? "" : "its key file " + fn + " was sealed by another TPM, or this TPM was cleared: the key cannot be opened here (not 32 bytes)";
#else
    (void) seed;
    return "its key file " + fn + " is sealed by a Linux machine's TPM (DNK1T): it cannot be read here";
#endif
}
// E.9 (d) (9e.1), the one 'T' writer: the seed sealed under this TPM's storage key, then the file's bytes read back by
// the reader's own path to the same seed (SEC-I5) before they are given. "" or why not; *no_tpm when no TPM answers here
// (no device, or the device refused): nothing made, the caller's plain form follows
inline std::string seal_seed_tpm(const uint8_t seed[32], std::string & bytes, bool * no_tpm) {
    bytes.clear(); if (no_tpm) *no_tpm = false;
#if defined(__linux__)
    std::string why, pub, priv; uint32_t rc = 0;
    {
        tpm::Call c;
        const int o = tpm::open_dev(c.d, why);
        if (o) { if (no_tpm) *no_tpm = true; return (o == 1 ? "no TPM here (" : o == 2 ? "this account cannot open the TPM (" : "the TPM's device could not be opened (") + c.d.name + (o == 1 ? ")" : ": " + why + ")"); }
        auto code = [&](uint32_t v) { char b[16]; snprintf(b, sizeof b, "0x%X", (unsigned) v); return std::string(b); };
        auto busy = [&](uint32_t v) { return v == 0x922 || v == 0x908 || v == 0x90A; };
        int r = tpm::make_primary(c, rc, why);
        if (r == 2) return "the TPM's answer was not understood (" + why + ")";
        if (r == 1) return busy(rc) ? "the TPM stayed busy (TPM code " + code(rc) + ")" : "the TPM refused to make its storage key (TPM code " + code(rc) + ")";
        std::string p, a; tpm::u16(p, 36); tpm::u16(p, 0); tpm::u16(p, 32); p.append((const char *) seed, 32);   // inSensitive: the seed
        p += tpm::sealed_public(); tpm::u16(p, 0); tpm::u32(p, 0);
        std::string cmd = tpm::with_pw(tpm::CC_CREATE, c.primary, p); tpm::wipe(p);
        r = tpm::run(c.d, cmd, a, rc, why); tpm::wipe(cmd);
        if (r == 2) return "the TPM's answer was not understood (" + why + ")";
        if (r == 1) return busy(rc) ? "the TPM stayed busy (TPM code " + code(rc) + ")" : "the TPM refused to seal it (TPM code " + code(rc) + ")";
        // outPrivate then outPublic, after the parameters' size (each TPM2B with its own size)
        size_t at = 14;
        auto take = [&](std::string & out) { if (a.size() < at + 2) return false; const size_t n = 2 + tpm::be16(a, at); if (a.size() < at + n) return false; out = a.substr(at, n); at += n; return true; };
        if (a.size() < 14 || !take(priv) || !take(pub) || 14 + tpm::be32(a, 10) > a.size()) return "the TPM's answer was not understood (Create's parts)";
    }   // (its handles flushed here)
    std::string b = "DNK1T"; b += (char) pub.size(); b += (char) (pub.size() >> 8); b += pub; b += (char) priv.size(); b += (char) (priv.size() >> 8); b += priv;
    std::string pp, pv;
    if (!tpm_form_parts(b, pp, pv)) return "the TPM's sealed key does not fit the form (over 1,024 bytes)";
    uint8_t back[32];
    const std::string w = seed_from_tpm(b, back, "(sealed now)");
    const bool same = w.empty() && crypto_verify32(back, seed) == 0; crypto_wipe(back, 32);
    if (!same) return w.empty() ? "the TPM's sealed key did not read back to the same seed" : "the TPM's sealed key did not read back (" + w + ")";
    bytes = b; return "";
#else
    (void) seed; if (no_tpm) *no_tpm = true;
    return "mt-id.h writes no TPM form on this system (Linux's 'T' only)";
#endif
}
// E.9 (d) (9e.1, TPM-I2): a whole 'T' form's parts read back; five damaged ones (cut after 'T', a length past the end,
// over 1,024 bytes, bytes left over, a TPM2B's own size wrong) refused as damaged with no TPM asked; off Linux a whole
// one named "cannot be read here". "" or what was wrong (the engine's selftest and mt-block's)
inline std::string tpm_form_selftest() {
    auto le = [](size_t n) { std::string s; s += (char) n; s += (char) (n >> 8); return s; };
    const std::string pub("\x00\x02\xab\xcd", 4), priv("\x00\x03\x01\x02\x03", 5), big = std::string("\x04\x00", 2) + std::string(1024, 'p');
    const std::string good = "DNK1T" + le(pub.size()) + pub + le(priv.size()) + priv;
    std::string p, q; uint8_t got[32];
    if (!tpm_form_parts(good, p, q) || p != pub || q != priv) return "a whole form's parts not read back";
    const std::string bad[5] = { "DNK1T", "DNK1T" + le(200) + pub, "DNK1T" + le(pub.size()) + pub + le(big.size()) + big, good + "x",
                                 "DNK1T" + le(4) + std::string("\x00\x05\xab\xcd", 4) + le(priv.size()) + priv };
    for (int i = 0; i < 5; i++)
        if (seed_from_tpm(bad[i], got, "t").find("damaged (DNK1T)") == std::string::npos) return "damaged form " + std::to_string(i + 1) + " not refused as damaged";
#if !defined(__linux__)
    if (seed_from_tpm(good, got, "t").find("sealed by a Linux machine's TPM (DNK1T): it cannot be read here") == std::string::npos) return "a whole form not named off Linux";
#endif
    return "";
}
// E.9 (9e): a 'S' or 'K' file's bytes -> its seed: "" or why not (the table of 9e's messages); every clear copy wiped
inline std::string seed_from_keyring(const std::string & raw, uint8_t seed[32], const std::string & fn) {
    const char f = raw[4]; const std::string id = keyring_form_id(raw);
    if (id.empty()) return "its key file " + fn + " is damaged (DNK1" + std::string(1, f) + ": an item's id expected)";
    const std::string pre = "its key file " + fn + " names a key ";
    std::string t; bool ok = false;
    if (f == 'S') {
#if defined(__linux__)
        std::string why; const int k = ss::find(id, t, why);
        if (k == 1) return pre + "in the system's keyring (DNK1S), and libsecret is not on this system";
        if (k == 2) return pre + "in the system's keyring (DNK1S), and this system's libsecret is older than 0.19";
        if (k == 3) return pre + "in the system's keyring (DNK1S), which does not answer here (" + why + ")";
        if (k == 4) return pre + "the keyring does not hold (DNK1S: removed, or another user's)";
        if (k == 5) return pre + "in a locked keyring (DNK1S): the owner's program unlocks it, never this one";
        if (k == 6) return pre + "in the system's keyring (DNK1S) that could not be read (" + why + ")";
#else
        return "its key file " + fn + " is protected for Linux (DNK1S): it cannot be read here";
#endif
    } else {
#if defined(__APPLE__) && defined(DN_KEYCHAIN)
        int st = 0; const int k = kc_find(id, t, st);
        if (k == 4) return pre + "the Keychain does not hold (DNK1K: removed, or another user's)";
        if (k == 7) return pre + "in the Keychain that this program may not read (DNK1K)";
        if (k == 6) return pre + "in the Keychain, which said " + std::to_string(st) + " (DNK1K)";
#elif defined(__APPLE__)
        return "its key file " + fn + " is kept in the macOS Keychain (DNK1K): this build cannot read it";
#else
        return "its key file " + fn + " is protected for macOS (DNK1K): it cannot be read here";
#endif
    }
    ok = unhex(t, seed, 32); if (!t.empty()) crypto_wipe(&t[0], t.size());
    return ok ? "" : pre + (f == 'S' ? "in the system's keyring that holds no key (DNK1S)" : "in the Keychain that holds no key (DNK1K)");
}
// E.9 (9e): the owner's program, once at its start and before any child (never a child, never a reader: SEC-I4): the
// item a 'S' file's bytes name unlocked, so the children's reads find it open. libsecret may show the system's own
// unlock dialog to the owner. "" (unlocked, or not locked) or why not, in load_key's words; nothing is read into memory
// that is kept: the secret it loads is wiped at once. Off Linux: "" (Windows and macOS have no such step)
inline std::string keyring_unlock(const std::string & raw, const char * file) {
    const std::string fn = file && *file ? file : "(given)";
    if (raw.size() < 5 || raw.compare(0, 5, "DNK1S") != 0) return "";
#if defined(__linux__)
    const std::string id = keyring_form_id(raw);
    if (id.empty()) return "its key file " + fn + " is damaged (DNK1S: an item's id expected)";
    std::string t, why; int k = ss::find(id, t, why); if (!t.empty()) crypto_wipe(&t[0], t.size());   // with no dialog first (P93)
    if (k == 5) { t.clear(); why.clear(); k = ss::find(id, t, why, true); if (!t.empty()) crypto_wipe(&t[0], t.size()); }   // locked: the owner asked
    const std::string pre = "its key file " + fn + " names a key ";
    if (k == 0) return "";
    if (k == 1) return pre + "in the system's keyring (DNK1S), and libsecret is not on this system";
    if (k == 2) return pre + "in the system's keyring (DNK1S), and this system's libsecret is older than 0.19";
    if (k == 3) return pre + "in the system's keyring (DNK1S), which does not answer here (" + why + ")";
    if (k == 4) return pre + "the keyring does not hold (DNK1S: removed, or another user's)";
    if (k == 5) return pre + "in a keyring the owner did not unlock (DNK1S)";
    return pre + "in the system's keyring (DNK1S) that could not be read (" + why + ")";
#else
    return "";
#endif
}
// E.9 (9e), the one Linux writer: the seed sealed in the Secret Service's default collection, then read back by the
// reader's own path to the same seed (SEC-I5), and the file's bytes given ("DNK1S", the id, "\n"). "" or why not;
// *no_keyring when no keyring answers here (no libsecret or too old, or its search not answered): nothing stored, the
// writer keeps the plain 0600 form and says so (9e). It may ask the owner to unlock or make the keyring: never a child's call
inline std::string seal_seed_keyring(const uint8_t seed[32], const char * label, std::string & bytes, bool * no_keyring) {
    bytes.clear(); if (no_keyring) *no_keyring = false;
#if defined(__linux__)
    ss::Lib & l = ss::lib();
    auto none = [&](const std::string & w) { if (no_keyring) *no_keyring = true; return w; };
    if (!l.h) return none("libsecret is not on this system");
    if (l.old) return none("this system's libsecret is older than 0.19");
    uint8_t r[16]; if (!os_random(r, 16)) return "the system gave no random bytes";
    const std::string id = hex(r, 16);
    { std::string t, w; const int k = ss::find(id, t, w); if (!t.empty()) crypto_wipe(&t[0], t.size());
      if (k == 3) return none("no keyring answers (" + w + ")");
      if (k != 4) return "the keyring holds an item of a new id already (" + std::to_string(k) + ")"; }
    std::string h = hex(seed, 32), sw;
    const int stored = ss::store(id, label && *label ? label : "DeepNile key", h, sw);   // waited while the service answers (P93)
    if (!h.empty()) crypto_wipe(&h[0], h.size());
    if (stored != 1) return "the keyring did not store the key (" + sw + ")";
    std::string t, w; uint8_t back[32] = { 0 }; const int k = ss::find(id, t, w);
    const bool same = k == 0 && unhex(t, back, 32) && crypto_verify32(back, seed) == 0;
    if (!t.empty()) { crypto_wipe(&t[0], t.size()); }
    crypto_wipe(back, 32);
    if (!same) {
        ss::clear_id(id);   // waited for at most 5 s (P93)
        return "the keyring did not give the key back as stored (" + (k == 0 ? std::string("another secret") : w.empty() ? std::to_string(k) : w) + "): its item cleared";
    }
    bytes = "DNK1S" + id + "\n"; return "";
#else
    (void) seed; (void) label; if (no_keyring) *no_keyring = true;
    return "mt-id.h writes no keyring form on this system (Linux's 'S' only; macOS's 'K' is the program's)";
#endif
}
// plan 06.4: a key file's bytes -> its 32-byte seed. Two forms: 64 lower-case hex characters (a newline, CR LF or spaces
// after them ignored: today's form, so every member keeps its name), or (Windows) "DNK1" 'D' then a DPAPI blob
// (CryptProtectData, the user's scope: plan 02.10 writes it) whose clear text is the seed's 32 bytes or its 64 hex
// characters. "" or why not; every clear copy wiped
inline std::string seed_from_bytes(const std::string & raw, uint8_t seed[32], const char * file) {
    const std::string fn = file && *file ? file : "(given)";
    std::string s;
    if (raw.size() >= 5 && (raw.compare(0, 5, "DNK1S") == 0 || raw.compare(0, 5, "DNK1K") == 0)) return seed_from_keyring(raw, seed, fn);   // E.9 (9e)
    if (raw.size() >= 5 && raw.compare(0, 5, "DNK1T") == 0) return seed_from_tpm(raw, seed, fn);   // E.9 (d) (9e.1)
    if (raw.size() >= 5 && raw.compare(0, 5, "DNK1D") == 0) {
#ifdef _WIN32
        DATA_BLOB in, out; in.pbData = (BYTE *) raw.data() + 5; in.cbData = (DWORD) (raw.size() - 5); out.pbData = nullptr; out.cbData = 0;
        if (!CryptUnprotectData(&in, nullptr, nullptr, nullptr, nullptr, CRYPTPROTECT_UI_FORBIDDEN, &out)) return "its key file " + fn + " cannot be unprotected here (DNK1: made for another user or device)";
        if (out.cbData == 32) { memcpy(seed, out.pbData, 32); crypto_wipe(out.pbData, 32); LocalFree(out.pbData); return ""; }
        s.assign((const char *) out.pbData, out.cbData); crypto_wipe(out.pbData, out.cbData); LocalFree(out.pbData);
#else
        return "its key file " + fn + " is protected for Windows (DNK1): it cannot be read here";
#endif
    } else s = raw;
    while (!s.empty() && (s.back() == '\n' || s.back() == '\r' || s.back() == ' ')) s.pop_back();
    const bool ok = unhex(s, seed, 32); if (!s.empty()) crypto_wipe(&s[0], s.size());
    return ok ? "" : "its key file " + fn + " is damaged (64 hex characters expected)";
}
// plan 06.4: link_sk, when given, gets link_secret(S) before S is wiped (mt-node's --device-key: one loader, one file)
inline std::string load_key(const char * file, DevKey & k, uint8_t * link_sk = nullptr) {
    uint8_t seed[32];
    auto take = [&](bool kept) { ed25519_keypair(seed, k.sk, k.pk); if (link_sk) link_secret(seed, link_sk); crypto_wipe(seed, 32); k.kept = kept; };
    if (!file || !*file) { if (!os_random(seed, 32)) return "the system gave no random bytes"; take(false); return ""; }
    for (int turn = 0; turn < 2; turn++) {
        if (FILE * f = fopen(file, "rb")) {
            std::string raw; raw.reserve(20480); char b[1024]; size_t n;   // (reserved: no copy of it is left behind by a growth)
            while (raw.size() <= 16384 && (n = fread(b, 1, sizeof b, f)) > 0) raw.append(b, n);
            fclose(f); crypto_wipe(b, sizeof b);
            const std::string bad = raw.size() > 16384 ? std::string("its key file ") + file + " is damaged (too long for a key)" : seed_from_bytes(raw, seed, file);
            if (!raw.empty()) crypto_wipe(&raw[0], raw.size());
            if (!bad.empty()) { crypto_wipe(seed, 32); return bad; }
            take(true); return "";
        }
        if (!os_random(seed, 32)) return "the system gave no random bytes";
        std::string h = hex(seed, 32) + "\n"; crypto_wipe(seed, 32);
#ifdef _WIN32
        const int fd = _open(file, _O_WRONLY | _O_CREAT | _O_EXCL | _O_BINARY, _S_IREAD | _S_IWRITE);
        const bool wrote = fd >= 0 && _write(fd, h.data(), (unsigned) h.size()) == (int) h.size(); if (fd >= 0) _close(fd);
#else
        const int fd = open(file, O_WRONLY | O_CREAT | O_EXCL, 0600);
        const bool wrote = fd >= 0 && write(fd, h.data(), h.size()) == (ssize_t) h.size(); if (fd >= 0) close(fd);
#endif
        crypto_wipe(&h[0], h.size());
        if (fd < 0 && errno != EEXIST) return std::string("its key file ") + file + " cannot be made";
        if (fd >= 0 && !wrote) return std::string("its key file ") + file + " could not be written";
    }   // (made here, or by another start at the same moment: read again)
    return std::string("its key file ") + file + " cannot be read";
}

// Round 285b (I23): the session after the greeting. One-time X25519 keys (the two "eph"), two keys a session (one a
// direction), a 16-byte tag after every message: BLAKE2b keyed over a counter, the header and the payload.
struct SessKeys { bool on = false; uint8_t k_hm[32] = { 0 }, k_mh[32] = { 0 }; };   // head -> member, member -> head
inline bool eph_make(uint8_t sk[32], uint8_t pk[32]) { if (!os_random(sk, 32)) return false; crypto_x25519_public_key(pk, sk); return true; }
// plan 06.4 (I23, KEY-I2): hkey, a named head's key (its HELLO said idv 3): the keys of "MTB2-TAG2", hkey last in their
// input, so a HELLO played again by another device gives a session whose tags it cannot make; nullptr: "MTB2-TAG1"
inline bool session_keys(SessKeys & k, uint8_t my_sk[32], const uint8_t their_pk[32], const uint8_t head_eph[32], const uint8_t mem_eph[32], const uint8_t mem_key[32], const uint8_t * hkey = nullptr) {
    uint8_t sh[32], z = 0; crypto_x25519(sh, my_sk, their_pk); crypto_wipe(my_sk, 32);
    for (int i = 0; i < 32; i++) z |= sh[i];
    if (z == 0) return false;   // a point of small order: no secret
    std::string m = hkey ? "MTB2-TAG2 h>m" : "MTB2-TAG1 h>m"; m.append((const char *) head_eph, 32); m.append((const char *) mem_eph, 32); m.append((const char *) mem_key, 32);
    if (hkey) m.append((const char *) hkey, 32);
    crypto_blake2b_keyed(k.k_hm, 32, sh, 32, (const uint8_t *) m.data(), m.size());
    m[10] = 'm'; m[12] = 'h';   // "MTB2-TAG1 m>h" ("MTB2-TAG2 m>h")
    crypto_blake2b_keyed(k.k_mh, 32, sh, 32, (const uint8_t *) m.data(), m.size());
    crypto_wipe(sh, 32); k.on = true; return true;
}
inline void tag16(uint8_t out[16], const uint8_t key[32], uint64_t ctr, const void * hdr24, const void * a = nullptr, size_t an = 0, const void * b = nullptr, size_t bn = 0) {
    uint8_t c[8]; for (int i = 0; i < 8; i++) c[i] = (uint8_t) (ctr >> (8 * i));
    crypto_blake2b_ctx x; crypto_blake2b_keyed_init(&x, 16, key, 32); crypto_blake2b_update(&x, c, 8); crypto_blake2b_update(&x, (const uint8_t *) hdr24, 24);
    if (an) crypto_blake2b_update(&x, (const uint8_t *) a, an);
    if (bn) crypto_blake2b_update(&x, (const uint8_t *) b, bn);
    crypto_blake2b_final(&x, out);
}
inline bool tag_ok(const void * got16, const uint8_t key[32], uint64_t ctr, const void * hdr24, const void * a = nullptr, size_t an = 0) {
    uint8_t t[16]; tag16(t, key, ctr, hdr24, a, an); return crypto_verify16(t, (const uint8_t *) got16) == 0;
}

// What a member signs in its HELLO_OK (I23): "MTB2-ID2", then each field with its length before it (u32, little-endian).
inline void lp(std::string & t, const std::string & f) { const uint32_t n = (uint32_t) f.size(); for (int i = 0; i < 4; i++) t.push_back((char) (n >> (8 * i))); t += f; }
inline std::string greeting(const uint8_t head_eph[32], const uint8_t mem_eph[32], const uint8_t key[32], const std::string & model, int split, int last, int n_embd,
                            const std::string & kind, const std::string & mem_inst, const std::string & head_inst, const std::string & intent, uint32_t pv,
                            const uint8_t * hkey = nullptr) {   // pv: the member's protocol version (round 288); hkey (plan 06.4): a named head's key: "MTB2-ID3", the same fields then hkey
    std::string t = hkey ? "MTB2-ID3" : "MTB2-ID2";
    lp(t, std::string((const char *) head_eph, 32)); lp(t, std::string((const char *) mem_eph, 32)); lp(t, std::string((const char *) key, 32));
    lp(t, model); lp(t, std::to_string(split)); lp(t, std::to_string(last)); lp(t, std::to_string(n_embd)); lp(t, kind); lp(t, mem_inst); lp(t, head_inst); lp(t, intent); lp(t, std::to_string(pv));
    if (hkey) lp(t, std::string((const char *) hkey, 32));
    return t;
}
// The instance id a head shows one member (I24): BLAKE2b keyed with the head's secret over that member's address, 16 hex.
inline std::string shown_id(const uint8_t secret[32], const std::string & address) {
    uint8_t h[8]; crypto_blake2b_keyed(h, 8, secret, 32, (const uint8_t *) address.data(), address.size()); return hex(h, 8);
}
// plan 06.4 (I23, "the head's name"): what a head signs in its HELLO (idv 3): "MTB2-HD1", then each with its u32 LE length
// before it: its eph (32), hkey (32), the model hash (the HELLO's "model" text, as MTB2-ID2 signs it), split, last and
// width (each a u32 LE), the instance id it shows this member, the intent
inline std::string u32le(uint32_t v) { std::string s(4, '\0'); for (int i = 0; i < 4; i++) s[i] = (char) (v >> (8 * i)); return s; }
inline std::string head_greeting(const uint8_t head_eph[32], const uint8_t hkey[32], const std::string & model, int split, int last, int n_embd, const std::string & inst_shown, const std::string & intent) {
    std::string t = "MTB2-HD1";
    lp(t, std::string((const char *) head_eph, 32)); lp(t, std::string((const char *) hkey, 32)); lp(t, model);
    lp(t, u32le((uint32_t) split)); lp(t, u32le((uint32_t) last)); lp(t, u32le((uint32_t) n_embd)); lp(t, inst_shown); lp(t, intent);
    return t;
}
// round 416 (block-layer-spec "The join's fields signed", KEY-I5; open item G.8 (e)): what a head of v2.160 on signs beside MTB2-HD1 for
// a join that names its conversation: "MTB2-HD2", then each with its u32 LE length: MTB2-HD1's whole text, conv (as sent), vs and notice
// (u32 LE), est_kb and open_n (their decimal text as sent, "0" when absent), pv (u32 LE)
// round 517 (chain-spec 27.3): ctx, the join's "ctx" as sent (its decimal text) when it carries one: "ctx" and it after open_n; absent
// (empty): the same bytes as before (a head of 2,048 and an older member verify each other)
inline std::string head_join_fields(const std::string & hd1, const std::string & conv, uint32_t vs, uint32_t notice, const std::string & est_kb, const std::string & open_n, uint32_t pv, const std::string & ctx = std::string()) {
    std::string t = "MTB2-HD2";
    lp(t, hd1); lp(t, conv); lp(t, u32le(vs)); lp(t, u32le(notice)); lp(t, est_kb); lp(t, open_n); if (!ctx.empty()) { lp(t, "ctx"); lp(t, ctx); } lp(t, u32le(pv));
    return t;
}
// plan 06.4 (KEY-I3): how a member's log names a head: 8 hex of BLAKE2b keyed with a secret of this member run over hkey
// (the same head, the same name in one run; never the key itself, never the same name at two members)
inline std::string head_name(const uint8_t secret[32], const uint8_t hkey[32]) { uint8_t h[4]; crypto_blake2b_keyed(h, 4, secret, 32, hkey, 32); return hex(h, 4); }
// dncrypto's own (tools\crypto\dn-sign.h: FIPS 180-4's SHA-512; RFC 8032's vectors 1-3, section 7.1, a changed message or
// signature refused; round 308 moved RFC 8032's 1 and 2 there with the code), then the session's
inline bool selftest() {
    bool ok = dncrypto::selftest();
    // round 285b: both sides of a greeting get the same two keys; a tag fails on another counter, header, payload or direction
    uint8_t hs[32], hp[32], ms[32], mp[32], key[32] = { 7 }, zero[32] = { 0 }, t[16]; SessKeys a, b, z; char hdr[24] = { 'M', 'T', 'B', '2' }; const char body[] = "rows";
    ok = ok && eph_make(hs, hp) && eph_make(ms, mp) && session_keys(a, hs, mp, hp, mp, key) && session_keys(b, ms, hp, hp, mp, key);
    ok = ok && memcmp(a.k_hm, b.k_hm, 32) == 0 && memcmp(a.k_mh, b.k_mh, 32) == 0 && memcmp(a.k_hm, a.k_mh, 32) != 0;
    tag16(t, a.k_hm, 5, hdr, body, 4);
    ok = ok && tag_ok(t, b.k_hm, 5, hdr, body, 4) && !tag_ok(t, b.k_hm, 6, hdr, body, 4) && !tag_ok(t, b.k_mh, 5, hdr, body, 4) && !tag_ok(t, b.k_hm, 5, hdr, "rowz", 4);
    hdr[8] = 1; ok = ok && !tag_ok(t, b.k_hm, 5, hdr, body, 4);
    uint8_t s2[32]; ok = ok && os_random(s2, 32) && !session_keys(z, s2, zero, hp, mp, key);   // a point of small order: refused
    ok = ok && dncrypto::os_random_selftest();   // round 984 (CR-I3): the one copy of the system's random source, its form
    return ok;
}
// plan 06.4: the keys' own checks (mt-block's selftest line). BLAKE2b-512 of "abc" (RFC 7693, appendix A); link_secret on
// the fixed public test seed 0, 1, ..., 31 (the value Python's hashlib.blake2b(b"DNILE-LINK-X25519-1", key=seed,
// digest_size=32) gives); the key file's forms (hex, CR LF; damaged: short, capitals, not a key; DNK1 elsewhere); TAG2:
// both sides agree, unlike TAG1's or another head's; (E.9) the 'S' and 'K' forms' ids and other systems' words; MTB2-HD1's layout; MTB2-ID3 = MTB2-ID2's fields then hkey; the
// head's name. dpapi (Windows): 1 a blob made here read back to the seed, without the seed in it, and a changed byte
// refused; 0 DPAPI not available here; -1 WRONG
inline bool selftest_keys(int * dpapi = nullptr) {
    uint8_t h[64]; crypto_blake2b(h, 64, (const uint8_t *) "abc", 3);
    bool ok = hex(h, 64) == "ba80a53f981c4d0d6a2797b69f12f6e94c212f14685ac4b74b12bb6fdbffa2d17d87c5392aab792dc252d5de4533cc9518d38aa8dbf1925ab92386edd4009923";
    uint8_t s[32], x[32], got[32]; for (int i = 0; i < 32; i++) s[i] = (uint8_t) i;
    link_secret(s, x); ok = ok && hex(x, 32) == "34a9600344ac5e8e93784bcfaf01a2db98be949ebccd8981f880cf693a02bfb6";
    const std::string hs = hex(s, 32); std::string up = hs; for (auto & c : up) if (c >= 'a' && c <= 'f') c = (char) (c - 'a' + 'A');
    ok = ok && seed_from_bytes(hs + "\n", got, "t").empty() && memcmp(got, s, 32) == 0 && seed_from_bytes(hs + "\r\n", got, "t").empty() && memcmp(got, s, 32) == 0;
    ok = ok && !seed_from_bytes(hs.substr(1) + "\n", got, "t").empty() && !seed_from_bytes(up, got, "t").empty() && !seed_from_bytes("not a key\n", got, "t").empty();
#ifndef _WIN32
    ok = ok && !seed_from_bytes(std::string("DNK1D") + std::string(200, 'x'), got, "t").empty();
#endif
    {   // E.9 (9e): the 'S' and 'K' forms' ids; a damaged one refused as damaged; another system's form named (no keyring asked)
        const std::string id = hs.substr(0, 32);
        ok = ok && keyring_form_id("DNK1S" + id + "\n") == id && keyring_form_id("DNK1K" + id) == id && keyring_form_id("DNK1S" + id + "\r\n") == id;
        ok = ok && keyring_form_id("DNK1S" + id.substr(1) + "\n").empty() && keyring_form_id("DNK1S" + up.substr(0, 32)).empty() && keyring_form_id("DNK1S" + id + "x").empty() && keyring_form_id("DNK1S" + id + "\n\n").empty();
        ok = ok && seed_from_bytes("DNK1S" + id.substr(2) + "\n", got, "t").find("damaged (DNK1S") != std::string::npos && seed_from_bytes("DNK1K" + up.substr(0, 32), got, "t").find("damaged (DNK1K") != std::string::npos;
#if !defined(__linux__)
        ok = ok && seed_from_bytes("DNK1S" + id + "\n", got, "t").find("protected for Linux (DNK1S)") != std::string::npos;
#endif
        ok = ok && tpm_form_selftest().empty() && seed_from_bytes("DNK1T" + id, got, "t").find("damaged (DNK1T)") != std::string::npos;   // E.9 (d) (9e.1)
#if !defined(__APPLE__)
        ok = ok && seed_from_bytes("DNK1K" + id + "\n", got, "t").find("protected for macOS (DNK1K)") != std::string::npos;
#elif !defined(DN_KEYCHAIN)
        ok = ok && seed_from_bytes("DNK1K" + id + "\n", got, "t").find("this build cannot read it") != std::string::npos;
#endif
    }
    uint8_t hsk[32], hp[32], msk[32], mp[32], hsk1[32], hsk2[32], key[32] = { 9 }, hk1[32] = { 1 }, hk2[32] = { 2 }; SessKeys a, b, c1, c2;
    ok = ok && eph_make(hsk, hp) && eph_make(msk, mp);
    memcpy(hsk1, hsk, 32); memcpy(hsk2, hsk, 32);
    ok = ok && session_keys(a, hsk, mp, hp, mp, key, hk1) && session_keys(b, msk, hp, hp, mp, key, hk1) && memcmp(a.k_hm, b.k_hm, 32) == 0 && memcmp(a.k_mh, b.k_mh, 32) == 0;
    ok = ok && session_keys(c1, hsk1, mp, hp, mp, key) && memcmp(c1.k_hm, a.k_hm, 32) != 0 && session_keys(c2, hsk2, mp, hp, mp, key, hk2) && memcmp(c2.k_hm, a.k_hm, 32) != 0;
    const std::string g = head_greeting(hp, hk1, "abc", 25, 39, 2048, "id", "join");   // 8 + (4+32) + (4+32) + (4+3) + 3 x (4+4) + (4+2) + (4+4)
    ok = ok && g.size() == 125 && g.compare(0, 8, "MTB2-HD1") == 0 && (uint8_t) g[8] == 32 && g.compare(48, 32, std::string((const char *) hk1, 32)) == 0 && (uint8_t) g[87] == 4 && (uint8_t) g[91] == 25 && (uint8_t) g[92] == 0 && (uint8_t) g[99] == 39 && (uint8_t) g[107] == 0 && (uint8_t) g[108] == 8 && g.compare(121, 4, "join") == 0;
    {   // round 416: MTB2-HD2's layout: 8 + (4 + MTB2-HD1's 125) + (4 + 16) + 2 x (4 + 4) + (4 + 3) + (4 + 1) + (4 + 4)
        const std::string j = head_join_fields(g, "0123456789abcdef", 1, 1, "512", "0", 1);
        ok = ok && j.size() == 8 + 129 + 20 + 16 + 7 + 5 + 8 && j.compare(0, 8, "MTB2-HD2") == 0 && (uint8_t) j[8] == 125 && j.compare(12, 125, g) == 0 && (uint8_t) j[137] == 16
                && j.compare(141, 16, "0123456789abcdef") == 0 && (uint8_t) j[161] == 1 && j.compare(177, 3, "512") == 0 && j.compare(184, 1, "0") == 0 && (uint8_t) j[189] == 1
                && head_join_fields(g, "0123456789abcdef", 1, 1, "513", "0", 1) != j && head_join_fields(g, "0123456789abcdee", 1, 1, "512", "0", 1) != j;
    }
    const std::string g2 = greeting(hp, mp, key, "abc", 25, 39, 2048, "k", "mi", "hi", "join", 1), g3 = greeting(hp, mp, key, "abc", 25, 39, 2048, "k", "mi", "hi", "join", 1, hk1);
    ok = ok && g2.compare(0, 8, "MTB2-ID2") == 0 && g3.compare(0, 8, "MTB2-ID3") == 0 && g3.size() == g2.size() + 36 && g3.compare(8, g2.size() - 8, g2, 8, g2.size() - 8) == 0 && g3.compare(g2.size() + 4, 32, std::string((const char *) hk1, 32)) == 0;
    const uint8_t r1[32] = { 3 }, r2[32] = { 4 };
    ok = ok && head_name(r1, hk1).size() == 8 && head_name(r1, hk1) == head_name(r1, hk1) && head_name(r1, hk1) != head_name(r2, hk1) && head_name(r1, hk1) != head_name(r1, hk2);
    int dp = 0;
#ifdef _WIN32
    DATA_BLOB in, out; in.pbData = s; in.cbData = 32; out.pbData = nullptr; out.cbData = 0;
    if (CryptProtectData(&in, L"DeepNile selftest", nullptr, nullptr, nullptr, CRYPTPROTECT_UI_FORBIDDEN, &out)) {
        std::string blob = std::string("DNK1D") + std::string((const char *) out.pbData, out.cbData); LocalFree(out.pbData);
        uint8_t back[32] = { 0 };
        bool good = seed_from_bytes(blob, back, "t").empty() && memcmp(back, s, 32) == 0 && blob.find(std::string((const char *) s, 32)) == std::string::npos && blob.find(hs) == std::string::npos;   // SEC-I3
        blob[5 + (blob.size() - 5) / 2] ^= 1; good = good && !seed_from_bytes(blob, back, "t").empty();   // a changed byte: not unprotected
        dp = good ? 1 : -1;
    }
#endif
    if (dpapi) *dpapi = dp;
    return ok && dp >= 0;
}

}   // namespace mtid
