// os_linux.inc: os.h's calls on Linux (docs/program-spec.md 51, "Linux's body"; plan 10b's M5). What Linux shares with
// macOS (the files, the folders, the lock, the clocks, the channel, the children and their guard, loopback TCP, the
// session's end) is os_posix.inc's (74); this file keeps Linux's own: OpenSSL's libcrypto for the hashes and the
// signatures, the Secret Service through the network's writer, /proc and /sys, the XDG folders, libcurl for HTTP.
// Included by os.h. libcurl and libcrypto are opened when first needed (program-spec 100): the build takes their
// headers only, for the types and the numbers (pkg-config --cflags libcurl openssl), links neither, and links -ldl.
#include "../mt-block/mt-id.h"   // the network's key forms and its one keyring writer (link-security-spec 9e; E.9)
#include <curl/curl.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/rsa.h>
#include <dlfcn.h>
#include <cstring>
#include <map>
#include <condition_variable>
#include <memory>
#include "os_posix.inc"

namespace dnos {

// ---- libcurl and OpenSSL's libcrypto, opened the first time they are needed (program-spec 100). One OpenSSL in the
// process: the one the system's libcurl brought, else the first of .so.4, .so.3 found (LIB-I1). Each call by its name,
// the library's default version: no distribution's version tag is asked of another (LIB-I3). A library or a function
// missing leaves its table empty (h null, why naming it), and every call through an empty table fails closed (LIB-I2).
// The calls' own pointer types: ENGINE* (gone from OpenSSL 4's use; nullptr always passed) is a void* here.
namespace lx {
struct Crypto {
    void* h = nullptr; std::string name, why;   // the libcrypto opened; what is missing when h is null
    EVP_MD_CTX* (*md_new)() = nullptr;
    void (*md_free)(EVP_MD_CTX*) = nullptr;
    int (*digest_init)(EVP_MD_CTX*, const EVP_MD*, void*) = nullptr;
    int (*digest_update)(EVP_MD_CTX*, const void*, size_t) = nullptr;
    int (*digest_final)(EVP_MD_CTX*, unsigned char*, unsigned int*) = nullptr;
    const EVP_MD* (*sha256)() = nullptr;
    const EVP_MD* (*sha384)() = nullptr;
    const EVP_MD* (*sha512)() = nullptr;
    BIO* (*bio_mem)(const void*, int) = nullptr;
    int (*bio_free)(BIO*) = nullptr;
    EVP_PKEY* (*pem_pubkey)(BIO*, EVP_PKEY**, pem_password_cb*, void*) = nullptr;
    int (*key_type)(const EVP_PKEY*) = nullptr;
    int (*key_bits)(const EVP_PKEY*) = nullptr;
    void (*key_free)(EVP_PKEY*) = nullptr;
    int (*verify_init)(EVP_MD_CTX*, EVP_PKEY_CTX**, const EVP_MD*, void*, EVP_PKEY*) = nullptr;
    int (*verify)(EVP_MD_CTX*, const unsigned char*, size_t, const unsigned char*, size_t) = nullptr;
    int (*rsa_padding)(EVP_PKEY_CTX*, int) = nullptr;
    int (*pss_saltlen)(EVP_PKEY_CTX*, int) = nullptr;
};
struct Curl {
    void* h = nullptr; std::string name, why;   // the libcurl opened; what is missing when h is null
    CURLcode (*global_init)(long) = nullptr;
    CURL* (*easy_init)() = nullptr;
    CURLcode (*setopt)(CURL*, CURLoption, ...) = nullptr;
    CURLcode (*getinfo)(CURL*, CURLINFO, ...) = nullptr;
    CURLcode (*pause)(CURL*, int) = nullptr;
    void (*easy_cleanup)(CURL*) = nullptr;
    CURLM* (*multi_init)() = nullptr;
    CURLMcode (*multi_add)(CURLM*, CURL*) = nullptr;
    CURLMcode (*multi_remove)(CURLM*, CURL*) = nullptr;
    CURLMcode (*multi_perform)(CURLM*, int*) = nullptr;
    CURLMsg* (*multi_info)(CURLM*, int*) = nullptr;
    CURLMcode (*multi_poll)(CURLM*, struct curl_waitfd*, unsigned int, int, int*) = nullptr;
    CURLMcode (*multi_wakeup)(CURLM*) = nullptr;
    CURLMcode (*multi_cleanup)(CURLM*) = nullptr;
    curl_slist* (*slist_append)(curl_slist*, const char*) = nullptr;
    void (*slist_free)(curl_slist*) = nullptr;
    time_t (*getdate)(const char*, const time_t*) = nullptr;
};
template <class F> inline void sym(void* h, const char* n, F& f, std::string& miss) {
    f = (F)::dlsym(h, n);
    if (!f) miss += (miss.empty() ? "" : ", ") + std::string(n);
}
// the first of names that opens (extra: RTLD_NOLOAD, only one already in the process)
inline void* open_first(const char* const* names, size_t n, int extra, std::string& name) {
    for (size_t i = 0; i < n; i++) if (void* h = ::dlopen(names[i], RTLD_NOW | RTLD_LOCAL | extra)) { name = names[i]; return h; }
    return nullptr;
}
inline std::string names_of(const char* const* names, size_t n) {
    std::string s; for (size_t i = 0; i < n; i++) s += (i ? (i + 1 == n ? " or " : ", ") : "") + std::string(names[i]);
    return s;
}
// a table from the first of names that opens (one already in the process first: LIB-I1); false, empty and why said, when
// none opens or one of its functions is missing
inline bool crypto_load(Crypto& c, const char* const* names, size_t n) {
    c = Crypto();
    std::string name, miss;
    void* h = open_first(names, n, RTLD_NOLOAD, name);
    if (!h) h = open_first(names, n, 0, name);
    if (!h) { c.why = names_of(names, n) + " could not be opened"; return false; }
    Crypto t; t.h = h; t.name = name;
    sym(h, "EVP_MD_CTX_new", t.md_new, miss); sym(h, "EVP_MD_CTX_free", t.md_free, miss);
    sym(h, "EVP_DigestInit_ex", t.digest_init, miss); sym(h, "EVP_DigestUpdate", t.digest_update, miss);
    sym(h, "EVP_DigestFinal_ex", t.digest_final, miss); sym(h, "EVP_sha256", t.sha256, miss);
    sym(h, "EVP_sha384", t.sha384, miss); sym(h, "EVP_sha512", t.sha512, miss);
    sym(h, "BIO_new_mem_buf", t.bio_mem, miss); sym(h, "BIO_free", t.bio_free, miss);
    sym(h, "PEM_read_bio_PUBKEY", t.pem_pubkey, miss); sym(h, "EVP_PKEY_get_base_id", t.key_type, miss);
    sym(h, "EVP_PKEY_get_bits", t.key_bits, miss); sym(h, "EVP_PKEY_free", t.key_free, miss);
    sym(h, "EVP_DigestVerifyInit", t.verify_init, miss); sym(h, "EVP_DigestVerify", t.verify, miss);
    sym(h, "EVP_PKEY_CTX_set_rsa_padding", t.rsa_padding, miss); sym(h, "EVP_PKEY_CTX_set_rsa_pss_saltlen", t.pss_saltlen, miss);
    if (!miss.empty()) { c.why = name + " has no " + miss; return false; }
    c = t;
    return true;
}
inline bool curl_load(Curl& c, const char* const* names, size_t n) {
    c = Curl();
    std::string name, miss;
    void* h = open_first(names, n, 0, name);
    if (!h) { c.why = names_of(names, n) + " could not be opened"; return false; }
    Curl t; t.h = h; t.name = name;
    sym(h, "curl_global_init", t.global_init, miss); sym(h, "curl_easy_init", t.easy_init, miss);
    sym(h, "curl_easy_setopt", t.setopt, miss); sym(h, "curl_easy_getinfo", t.getinfo, miss);
    sym(h, "curl_easy_pause", t.pause, miss); sym(h, "curl_easy_cleanup", t.easy_cleanup, miss);
    sym(h, "curl_multi_init", t.multi_init, miss); sym(h, "curl_multi_add_handle", t.multi_add, miss);
    sym(h, "curl_multi_remove_handle", t.multi_remove, miss); sym(h, "curl_multi_perform", t.multi_perform, miss);
    sym(h, "curl_multi_info_read", t.multi_info, miss); sym(h, "curl_multi_poll", t.multi_poll, miss);
    sym(h, "curl_multi_wakeup", t.multi_wakeup, miss); sym(h, "curl_multi_cleanup", t.multi_cleanup, miss);
    sym(h, "curl_slist_append", t.slist_append, miss); sym(h, "curl_slist_free_all", t.slist_free, miss);
    sym(h, "curl_getdate", t.getdate, miss);
    if (!miss.empty()) { c.why = name + " has no " + miss; return false; }
    if (t.global_init(CURL_GLOBAL_DEFAULT) != CURLE_OK) { c.why = name + ": curl_global_init failed"; return false; }
    c = t;
    return true;
}
// the selftest's empty tables, while it checks LIB-I2 (its own thread, before anything else runs); null otherwise
inline Crypto*& crypto_test() { static Crypto* t = nullptr; return t; }
inline Curl*& curl_test() { static Curl* t = nullptr; return t; }
inline const Curl& curl() {
    static Curl c; static std::once_flag f;
    std::call_once(f, [] { static const char* const n[] = {"libcurl.so.4"}; curl_load(c, n, 1); });
    return curl_test() ? *curl_test() : c;
}
inline const Crypto& crypto() {
    static Crypto c; static std::once_flag f;
    std::call_once(f, [] {
        curl();   // libcurl first: the libcrypto it brought is the one taken (LIB-I1)
        static const char* const n[] = {"libcrypto.so.4", "libcrypto.so.3"};
        crypto_load(c, n, 2);
    });
    return crypto_test() ? *crypto_test() : c;
}
}   // namespace lx
inline void sys_libs(std::string& crypto, std::string& net) {   // os.h (program-spec 100)
    const lx::Crypto& k = lx::crypto(); const lx::Curl& u = lx::curl();
    crypto = k.h ? std::string() : (k.why.empty() ? "libcrypto" : k.why);
    net = u.h ? std::string() : (u.why.empty() ? "libcurl" : u.why);
}

// ---- hashes: OpenSSL's EVP (the context in h_, the table it came from in alg_); random bytes and the wipe are
// os_posix.inc's. No libcrypto: the zero value, 32 zero bytes, which matches no file's hash (LIB-I2)
inline Hash::Hash() {
    const lx::Crypto& k = lx::crypto();
    alg_ = const_cast<lx::Crypto*>(&k);
    EVP_MD_CTX* c = k.h ? k.md_new() : nullptr;
    if (c && k.digest_init(c, k.sha256(), nullptr) != 1) { k.md_free(c); c = nullptr; }
    h_ = c;
}
inline Hash::~Hash() { if (h_) ((lx::Crypto*)alg_)->md_free((EVP_MD_CTX*)h_); }
inline void Hash::add(const void* p, size_t n) { if (h_ && n) ((lx::Crypto*)alg_)->digest_update((EVP_MD_CTX*)h_, p, n); }
inline std::string Hash::raw() {
    unsigned char o[32] = {}; unsigned int n = 0;
    if (h_) {
        const lx::Crypto* k = (lx::Crypto*)alg_;
        if (k->digest_final((EVP_MD_CTX*)h_, o, &n) != 1 || n != 32) memset(o, 0, sizeof o);
        k->md_free((EVP_MD_CTX*)h_); h_ = nullptr;
    }
    return std::string((const char*)o, 32);
}
inline std::string Hash::hex() {
    static const char* x = "0123456789abcdef";
    std::string r = raw(), s;
    for (unsigned char c : r) { s += x[c >> 4]; s += x[c & 15]; }
    return s;
}

// ---- signatures and keys at rest (step 3)
inline bool verify_pubkey(const std::string& keytype, const std::string& scheme, const std::string& pem, const std::string& msg, const std::string& sig) {
    const bool ecdsa = keytype == "ecdsa";
    int digest = 0, curve = 0; bool pss = false;   // digest: SHA-2's width
    if (ecdsa && scheme == "ecdsa-sha2-nistp256") { digest = 256; curve = 256; }
    else if (ecdsa && scheme == "ecdsa-sha2-nistp384") { digest = 384; curve = 384; }
    else if (keytype == "rsa" && scheme == "rsassa-pss-sha256") { digest = 256; pss = true; }
    else if (keytype == "rsa" && scheme == "rsassa-pss-sha384") { digest = 384; pss = true; }
    else if (keytype == "rsa" && scheme == "rsassa-pss-sha512") { digest = 512; pss = true; }
    else return false;
    if (pem.size() > 8192) return false;
    const lx::Crypto& k = lx::crypto();
    if (!k.h) return false;   // LIB-I2: no libcrypto, no signature accepted
    const EVP_MD* md = digest == 256 ? k.sha256() : digest == 384 ? k.sha384() : k.sha512();
    BIO* bio = k.bio_mem(pem.data(), (int)pem.size());
    EVP_PKEY* key = bio ? k.pem_pubkey(bio, nullptr, nullptr, nullptr) : nullptr;
    if (bio) k.bio_free(bio);
    if (!key || !md) { if (key) k.key_free(key); return false; }
    int type = k.key_type(key), bits = k.key_bits(key);
    bool shape = ecdsa ? (type == EVP_PKEY_EC && bits == curve) : (type == EVP_PKEY_RSA && bits >= 2048);
    bool good = false;
    EVP_MD_CTX* c = shape ? k.md_new() : nullptr;
    EVP_PKEY_CTX* pc = nullptr;
    if (c && k.verify_init(c, &pc, md, nullptr, key) == 1) {
        bool set = true;
        if (pss) set = k.rsa_padding(pc, RSA_PKCS1_PSS_PADDING) > 0 && k.pss_saltlen(pc, RSA_PSS_SALTLEN_DIGEST) > 0;
        good = set && k.verify(c, (const unsigned char*)sig.data(), sig.size(), (const unsigned char*)msg.data(), msg.size()) == 1;
    }
    if (c) k.md_free(c);
    k.key_free(key);
    return good;
}
// network-open-items E.9: mt-id.h reads no Linux form yet, so no key file is written in a form it cannot open
// E.9 (link-security-spec 9e, decision 217): the network's one writer seals it in the Secret Service (form 'S', read
// back before the bytes are given); where no keyring answers, this computer's TPM (form 'T', section 102, 9e.1: read
// back too); where neither does, the plain form, 64 hex and a newline (the file layer makes it 0600 in the 0700 keys
// folder); a keyring that said no: refused. A TPM that answered and failed: plain, its why in note (102.2)
inline Seal seal_key(const unsigned char seed[32], const char* label, std::string& bytes, std::string* note) {
    if (note) note->clear();
    bool none = false;
    std::string why = mtid::seal_seed_keyring(seed, label, bytes, &none);
    if (why.empty()) return Seal::SEALED;
    bytes.clear();
    if (!none) return Seal::REFUSED;
    bool no_tpm = false;
    why = mtid::seal_seed_tpm(seed, bytes, &no_tpm);
    if (why.empty()) return Seal::TPM;
    bytes.clear();
    if (!no_tpm && note) *note = why;
    static const char hx[] = "0123456789abcdef";
    for (int i = 0; i < 32; i++) { bytes += hx[seed[i] >> 4]; bytes += hx[seed[i] & 15]; }
    bytes += '\n';
    return Seal::PLAIN;
}

// ---- the system's readings and the start at sign-in (step 5). Idle, full screen and internet come from the desktop's
// own services over D-Bus (section 87, round P76); the cards are sysfs's and NVML's (section 86, round P75); the power
// and the rest are the kernel's own.
namespace lx {
inline std::string first_line(const char* p) { std::ifstream f(p); std::string s; std::getline(f, s); return s; }
}   // namespace lx
inline Power power() {   // /sys/class/power_supply: a mains supply online, a battery's capacity
    Power p; bool mains = false, any = false;
    for (const char* n : {"AC", "AC0", "ACAD", "ADP0", "ADP1"}) {
        std::string v = lx::first_line(("/sys/class/power_supply/" + std::string(n) + "/online").c_str());
        if (!v.empty()) { any = true; if (v == "1") mains = true; }
    }
    for (const char* n : {"BAT0", "BAT1"}) {
        std::string c = lx::first_line(("/sys/class/power_supply/" + std::string(n) + "/capacity").c_str());
        if (!c.empty()) p.battery_pct = atoi(c.c_str());
    }
    p.known = any;
    p.on_battery = any && !mains;
    return p;
}
// ---- idle, full screen and internet from the desktop's services (section 87, round P76): GDBus from libgio-2.0 opened
// at run time, the buses' own addresses only, NO_AUTO_START, 300 ms a call; only reads (RD-I1)
namespace lx {
struct Gio {   // GLib's calls used here (GDBusConnection, GVariant, GError as pointers)
    void* (*conn_new)(const char*, int, void*, void*, void**) = nullptr;
    void* (*call)(void*, const char*, const char*, const char*, const char*, void*, void*, int, int, void*, void**) = nullptr;
    int (*closed)(void*) = nullptr;
    void (*unref_obj)(void*) = nullptr;
    void* (*vnew)(const char*, ...) = nullptr;
    void (*vget)(void*, const char*, ...) = nullptr;
    const char* (*vtype)(void*) = nullptr;
    void (*vunref)(void*) = nullptr;
    void (*efree)(void*) = nullptr;
};
inline const Gio* gio() {   // 87.1: opened once; nullptr without GLib
    static Gio g; static int st = 0; static std::mutex m;
    std::lock_guard<std::mutex> l(m);
    if (st) return st > 0 ? &g : nullptr;
    st = -1;
    void* h = ::dlopen("libgio-2.0.so.0", RTLD_NOW | RTLD_LOCAL);
    if (!h) return nullptr;
    g.conn_new = (void* (*)(const char*, int, void*, void*, void**))::dlsym(h, "g_dbus_connection_new_for_address_sync");
    g.call = (void* (*)(void*, const char*, const char*, const char*, const char*, void*, void*, int, int, void*, void**))::dlsym(h, "g_dbus_connection_call_sync");
    g.closed = (int (*)(void*))::dlsym(h, "g_dbus_connection_is_closed");
    g.unref_obj = (void (*)(void*))::dlsym(h, "g_object_unref");
    g.vnew = (void* (*)(const char*, ...))::dlsym(h, "g_variant_new");
    g.vget = (void (*)(void*, const char*, ...))::dlsym(h, "g_variant_get");
    g.vtype = (const char* (*)(void*))::dlsym(h, "g_variant_get_type_string");
    g.vunref = (void (*)(void*))::dlsym(h, "g_variant_unref");
    g.efree = (void (*)(void*))::dlsym(h, "g_error_free");
    if (!g.conn_new || !g.call || !g.closed || !g.unref_obj || !g.vnew || !g.vget || !g.vtype || !g.vunref || !g.efree) return nullptr;
    st = 1;
    return &g;
}
inline std::mutex& bus_mu() { static std::mutex m; return m; }
inline std::string bus_address(bool system) {   // 87.1: the session's own addresses, never GLib's fallback (dbus-launch)
    const char* e = std::getenv(system ? "DBUS_SYSTEM_BUS_ADDRESS" : "DBUS_SESSION_BUS_ADDRESS");
    if (e && *e) return e;
    std::string sock;
    if (system) sock = "/run/dbus/system_bus_socket";
    else {
        const char* r = std::getenv("XDG_RUNTIME_DIR");
        if (!r || *r != '/') return "";
        sock = std::string(r) + "/bus";
    }
    struct stat s;
    if (::stat(sock.c_str(), &s) != 0 || !S_ISSOCK(s.st_mode)) return "";
    return "unix:path=" + sock;
}
inline void* bus(const Gio& g, bool system) {   // the connection, made again once closed; a missing bus asked again every 10 s. Under bus_mu
    static void* conn[2] = {nullptr, nullptr}; static uint64_t next_ms[2] = {0, 0};
    if (!g.conn_new) return nullptr;   // no GLib: the X server alone (88)
    const int i = system ? 1 : 0;
    if (conn[i] && g.closed(conn[i])) { g.unref_obj(conn[i]); conn[i] = nullptr; }
    if (conn[i]) return conn[i];
    const uint64_t now = mono_ms();
    if (next_ms[i] && now < next_ms[i]) return nullptr;
    next_ms[i] = now + 10000;
    const std::string a = bus_address(system);
    if (a.empty()) return nullptr;
    void* err = nullptr;
    conn[i] = g.conn_new(a.c_str(), 1 | 8, nullptr, nullptr, &err);   // AUTHENTICATION_CLIENT | MESSAGE_BUS_CONNECTION
    if (err) g.efree(err);
    return conn[i];
}
// one call (NO_AUTO_START, 300 ms): its reply when the reply's type is `type`, else nullptr; the caller unrefs it.
// args: 0 none, 1 "(ss)" a and b, 2 "(u)" u
inline void* call(const Gio& g, bool system, const char* name, const char* path, const char* iface, const char* method,
                  int args, const char* a, const char* b, unsigned u, const char* type) {
    void* c = bus(g, system);
    if (!c) return nullptr;
    void* params = args == 1 ? g.vnew("(ss)", a, b) : args == 2 ? g.vnew("(u)", u) : nullptr;
    void* err = nullptr;
    void* r = g.call(c, name, path, iface, method, params, nullptr, 1, 300, nullptr, &err);
    if (err) g.efree(err);
    if (!r) return nullptr;
    const char* ty = g.vtype(r);
    if (!ty || strcmp(ty, type) != 0) { g.vunref(r); return nullptr; }
    return r;
}
inline void* prop(const Gio& g, bool system, const char* name, const char* path, const char* iface, const char* p, const char* type) {
    void* r = call(g, system, name, path, "org.freedesktop.DBus.Properties", "Get", 1, iface, p, 0, "(v)");
    if (!r) return nullptr;
    void* v = nullptr;
    g.vget(r, "(v)", &v);
    g.vunref(r);
    if (!v) return nullptr;
    const char* ty = g.vtype(v);
    if (!ty || strcmp(ty, type) != 0) { g.vunref(v); return nullptr; }
    return v;
}
// the pure parts (87.8's selftest)
inline std::string nm_text(uint32_t conn, bool state_known, uint32_t state) {   // 87.4
    if (conn == 4) return "yes";
    if (conn >= 1 && conn <= 3) return "no";
    if (!state_known) return "unknown";
    if (state == 70) return "yes";
    if (state == 10 || state == 20) return "no";
    return "unknown";
}
inline std::string networkd_text(const std::string& s) { return s == "online" || s == "partial" ? "yes" : s == "offline" ? "no" : "unknown"; }
inline const double kMaxIdleS = 400.0 * 86400;   // a longer time is nonsense (87.6)
inline double logind_idle_s(bool hint, uint64_t since_us, uint64_t now_us) {   // 87.2 (3): -1 no answer
    if (!hint) return 0;
    if (since_us == 0) return -1;
    double s = since_us >= now_us ? 0.0 : (double)(now_us - since_us) / 1e6;
    return s > kMaxIdleS ? -1 : s;
}
inline bool has_word(const std::string& list, const char* w) {   // logind's "sleep:idle:handle-lid-switch"
    size_t s = 0;
    while (s <= list.size()) { size_t e = list.find(':', s); if (e == std::string::npos) e = list.size(); if (list.compare(s, e - s, w) == 0 && strlen(w) == e - s) return true; s = e + 1; }
    return false;
}
inline uint64_t real_us() { struct timespec t; ::clock_gettime(CLOCK_REALTIME, &t); return (uint64_t)t.tv_sec * 1000000 + (uint64_t)t.tv_nsec / 1000; }
// 87.2's sources
inline bool idle_mutter(const Gio& g, double& s) {
    void* r = call(g, false, "org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor", "GetIdletime", 0, nullptr, nullptr, 0, "(t)");
    if (!r) return false;
    unsigned long long ms = 0; g.vget(r, "(t)", &ms); g.vunref(r);
    if ((double)ms / 1000.0 > kMaxIdleS) return false;
    s = (double)ms / 1000.0;
    return true;
}
inline bool idle_screensaver(const Gio& g, double& s) {   // read as milliseconds: NOT VERIFIED, the safe side (87.2 (2))
    void* r = call(g, false, "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver", "GetSessionIdleTime", 0, nullptr, nullptr, 0, "(u)");
    if (!r) return false;
    unsigned ms = 0; g.vget(r, "(u)", &ms); g.vunref(r);
    s = ms / 1000.0;
    return true;
}
inline std::string logind_display(const Gio& g) {   // the user's graphical session's object path, "" when none
    void* d = prop(g, true, "org.freedesktop.login1", "/org/freedesktop/login1/user/self", "org.freedesktop.login1.User", "Display", "(so)");
    if (!d) return "";
    const char* id = nullptr; const char* path = nullptr;
    g.vget(d, "(&s&o)", &id, &path);
    std::string sp = path && strcmp(path, "/") != 0 ? path : "";
    g.vunref(d);
    return sp;
}
inline bool idle_logind(const Gio& g, double& s) {
    const std::string sp = logind_display(g);
    if (sp.empty()) return false;
    void* h = prop(g, true, "org.freedesktop.login1", sp.c_str(), "org.freedesktop.login1.Session", "IdleHint", "b");
    if (!h) return false;
    int hint = 0; g.vget(h, "b", &hint); g.vunref(h);
    unsigned long long since = 0;
    if (hint) {
        void* t = prop(g, true, "org.freedesktop.login1", sp.c_str(), "org.freedesktop.login1.Session", "IdleSinceHint", "t");
        if (!t) return false;
        g.vget(t, "t", &since); g.vunref(t);
    }
    double v = logind_idle_s(hint != 0, since, real_us());
    if (v < 0) return false;
    s = v;
    return true;
}
// 87.3's sources
inline bool fs_gnome(const Gio& g, bool& on) {
    void* r = call(g, false, "org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager", "IsInhibited", 2, nullptr, nullptr, 8, "(b)");
    if (!r) return false;
    int b = 0; g.vget(r, "(b)", &b); g.vunref(r);
    on = b != 0;
    return true;
}
inline bool fs_pm(const Gio& g, bool& on) {
    void* r = call(g, false, "org.freedesktop.PowerManagement.Inhibit", "/org/freedesktop/PowerManagement/Inhibit", "org.freedesktop.PowerManagement.Inhibit", "HasInhibit", 0, nullptr, nullptr, 0, "(b)");
    if (!r) return false;
    int b = 0; g.vget(r, "(b)", &b); g.vunref(r);
    on = b != 0;
    return true;
}
inline bool fs_logind(const Gio& g, bool& on) {
    void* v = prop(g, true, "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "BlockInhibited", "s");
    if (!v) return false;
    const char* s = nullptr; g.vget(v, "&s", &s);
    on = s && has_word(s, "idle");
    g.vunref(v);
    return true;
}
// ---- the X server's own answers in an X11 session (section 88, round P77): libX11 and libXext opened at run time, one
// connection used by a thread of its own; nothing is written to the X server (XR-I3)
inline bool x11_session(const char* display, const char* wayland, const char* type) {   // 88.1 (XR-I1)
    return display && *display && !(wayland && *wayland) && !(type && strcmp(type, "wayland") == 0);
}
inline int fs_join(int svc, int x) { return svc < 0 && x < 0 ? -1 : (svc == 1 || x == 1) ? 1 : 0; }   // 88.3: -1 unknown
struct SyncCounter { char* name; unsigned long counter; int hi; unsigned lo; };   // XSyncSystemCounter
struct Xl {   // Xlib's calls used here (Display*, windows and atoms as their C types)
    void* (*open)(const char*) = nullptr;
    unsigned long (*root)(void*) = nullptr;
    unsigned long (*atom)(void*, const char*, int) = nullptr;
    int (*getprop)(void*, unsigned long, unsigned long, long, long, int, unsigned long, unsigned long*, int*, unsigned long*, unsigned long*, unsigned char**) = nullptr;
    int (*xfree)(void*) = nullptr;
    void* (*on_err)(int (*)(void*, void*)) = nullptr;
    void* (*on_io)(int (*)(void*)) = nullptr;
    void (*on_io_exit)(void*, void (*)(void*, void*), void*) = nullptr;   // libX11 1.7 (88.1, XR-I2)
    int (*sq)(void*, int*, int*) = nullptr;
    int (*si)(void*, int*, int*) = nullptr;
    SyncCounter* (*sl)(void*, int*) = nullptr;
    void (*sf)(SyncCounter*) = nullptr;
    int (*sqc)(void*, unsigned long, int*) = nullptr;   // XSyncValue: {int hi; unsigned lo}
};
inline std::atomic<bool>& x_lost() { static std::atomic<bool> b{false}; return b; }
inline std::atomic<bool>& x_err() { static std::atomic<bool> b{false}; return b; }
inline int x_on_err(void*, void*) { x_err() = true; return 0; }   // a window gone between two reads: no answer (88.1)
inline int x_on_io(void*) { x_lost() = true; return 0; }
inline void x_on_io_exit(void*, void*) { x_lost() = true; }   // it returns: libX11 then leaves the program alone (XR-I2)
inline const Xl* xl() {   // 88.1: opened once; nullptr without libX11, libXext or XSetIOErrorExitHandler
    static Xl x; static int st = 0; static std::mutex m;
    std::lock_guard<std::mutex> l(m);
    if (st) return st > 0 ? &x : nullptr;
    st = -1;
    void* h = ::dlopen("libX11.so.6", RTLD_NOW | RTLD_LOCAL);
    void* e = h ? ::dlopen("libXext.so.6", RTLD_NOW | RTLD_LOCAL) : nullptr;
    if (!h || !e) return nullptr;
    x.open = (void* (*)(const char*))::dlsym(h, "XOpenDisplay");
    x.root = (unsigned long (*)(void*))::dlsym(h, "XDefaultRootWindow");
    x.atom = (unsigned long (*)(void*, const char*, int))::dlsym(h, "XInternAtom");
    x.getprop = (int (*)(void*, unsigned long, unsigned long, long, long, int, unsigned long, unsigned long*, int*, unsigned long*, unsigned long*, unsigned char**))::dlsym(h, "XGetWindowProperty");
    x.xfree = (int (*)(void*))::dlsym(h, "XFree");
    x.on_err = (void* (*)(int (*)(void*, void*)))::dlsym(h, "XSetErrorHandler");
    x.on_io = (void* (*)(int (*)(void*)))::dlsym(h, "XSetIOErrorHandler");
    x.on_io_exit = (void (*)(void*, void (*)(void*, void*), void*))::dlsym(h, "XSetIOErrorExitHandler");
    x.sq = (int (*)(void*, int*, int*))::dlsym(e, "XSyncQueryExtension");
    x.si = (int (*)(void*, int*, int*))::dlsym(e, "XSyncInitialize");
    x.sl = (SyncCounter* (*)(void*, int*))::dlsym(e, "XSyncListSystemCounters");
    x.sf = (void (*)(SyncCounter*))::dlsym(e, "XSyncFreeSystemCounterList");
    x.sqc = (int (*)(void*, unsigned long, int*))::dlsym(e, "XSyncQueryCounter");
    if (!x.open || !x.root || !x.atom || !x.getprop || !x.xfree || !x.on_err || !x.on_io || !x.on_io_exit || !x.sq || !x.si || !x.sl || !x.sf || !x.sqc) return nullptr;
    x.on_err(x_on_err);   // the engine has no window and no other Xlib user: these two are its own
    x.on_io(x_on_io);
    st = 1;
    return &x;
}
// a format-32 property: 1 read (into out), 0 the window has none, -1 an error, a lost server or another type or format
inline int x_prop(const Xl& x, void* d, unsigned long w, unsigned long a, unsigned long type, long max, std::vector<unsigned long>& out) {
    unsigned long at = 0, n = 0, after = 0; int fmt = 0; unsigned char* data = nullptr;
    x_err() = false;
    const int r = x.getprop(d, w, a, 0, max, 0, type, &at, &fmt, &n, &after, &data);
    int res = -1;
    if (r == 0 && !x_err() && !x_lost()) {
        if (at == 0) res = 0;   // None: no such property
        else if (at == type && fmt == 32 && data) { const unsigned long* v = (const unsigned long*)data; out.assign(v, v + n); res = 1; }   // Xlib gives format 32 as C longs
    }
    if (data) x.xfree(data);
    return res;
}
struct XSeen { std::atomic<long long> idle_ms{-1}; std::atomic<int> fs{-1}; std::atomic<uint64_t> at{0}; };   // the X thread's last turn
inline XSeen& xseen() { static XSeen s; return s; }
struct XConn { void* d = nullptr; unsigned long idle = 0; uint64_t next_open = 0; };
inline void x_turn(const Xl& x, XConn& c) {   // one turn of the X thread
    XSeen& s = xseen();
    if (c.d && x_lost()) { c.d = nullptr; c.idle = 0; }   // left as it is: Xlib allows nothing after its I/O error (88.1)
    if (!c.d) {
        const uint64_t now = mono_ms();
        if (c.next_open && now < c.next_open) { s.idle_ms = -1; s.fs = -1; s.at = now; return; }
        c.next_open = now + 60000;
        x_lost() = false;
        c.d = x.open(nullptr);
        if (!c.d) { s.idle_ms = -1; s.fs = -1; s.at = now; return; }
        x.on_io_exit(c.d, x_on_io_exit, nullptr);
        int eb = 0, erb = 0, ma = 0, mi = 0, n = 0;
        if (x.sq(c.d, &eb, &erb) && x.si(c.d, &ma, &mi))
            if (SyncCounter* l = x.sl(c.d, &n)) {
                for (int i = 0; i < n; i++) if (l[i].name && strcmp(l[i].name, "IDLETIME") == 0) c.idle = l[i].counter;
                x.sf(l);
            }
    }
    long long idle = -1;
    if (c.idle && !x_lost()) {   // 88.2
        int v[2] = {0, 0};
        x_err() = false;
        if (x.sqc(c.d, c.idle, v) && !x_err() && !x_lost()) {
            const unsigned long long ms = ((unsigned long long)(unsigned)v[0] << 32) | (unsigned)v[1];
            if ((double)ms / 1000.0 <= kMaxIdleS) idle = (long long)ms;
        }
    }
    int fs = -1;
    if (!x_lost()) {   // 88.3: the root's _NET_ACTIVE_WINDOW, its _NET_WM_STATE; atoms only looked up, never made (XR-I3)
        const unsigned long a_act = x.atom(c.d, "_NET_ACTIVE_WINDOW", 1);
        std::vector<unsigned long> w, st;
        if (a_act && !x_lost() && x_prop(x, c.d, x.root(c.d), a_act, 33 /* XA_WINDOW */, 1, w) == 1 && w.size() == 1 && w[0]) {
            const unsigned long a_st = x.atom(c.d, "_NET_WM_STATE", 1), a_full = x.atom(c.d, "_NET_WM_STATE_FULLSCREEN", 1);
            const int r = a_st ? x_prop(x, c.d, w[0], a_st, 4 /* XA_ATOM */, 64, st) : 0;
            if (r >= 0 && !x_lost()) fs = r == 1 && a_full && std::find(st.begin(), st.end(), a_full) != st.end() ? 1 : 0;
        }
    }
    if (x_lost()) { idle = -1; fs = -1; }
    s.idle_ms = idle; s.fs = fs; s.at = mono_ms();
}
inline void x_start() {   // 88.1: in an X11 session only (XR-I1), the X server's thread, every 2 s
    static std::once_flag f;
    std::call_once(f, [] {
        if (!x11_session(std::getenv("DISPLAY"), std::getenv("WAYLAND_DISPLAY"), std::getenv("XDG_SESSION_TYPE"))) return;
        const Xl* x = xl();
        if (!x) return;
        // P158's test switch (only with --test): DN_TEST_X_LATE_MS, the X thread's first turn that many ms late (1-60000),
        // so 87's first turn finds no X answer yet and keeps logind (DK14)
        long late = 0;
        if (test_on()) if (const char* v = std::getenv("DN_TEST_X_LATE_MS")) { late = atol(v); if (late < 1 || late > 60000) late = 0; }
        std::thread([x, late] {
            if (late) std::this_thread::sleep_for(std::chrono::milliseconds(late));
            XConn c; for (;;) { x_turn(*x, c); std::this_thread::sleep_for(std::chrono::seconds(2)); }
        }).detach();
    });
}
inline const uint64_t kXFreshMs = 6000;   // the X thread's answer counts for 87's turn while younger than this
inline bool idle_x(const Gio&, double& s) {   // 88.2: third in 87.2's list
    const long long v = xseen().idle_ms.load();
    if (v < 0 || mono_ms() - xseen().at.load() > kXFreshMs) return false;
    s = v / 1000.0;
    return true;
}
inline int fs_x() {
    const int v = xseen().fs.load();
    return v < 0 || mono_ms() - xseen().at.load() > kXFreshMs ? -1 : v;
}
struct Seen {   // the kept answers (87.5): -1 unknown; each with the time it was read (87.10: too old after 10 s)
    std::atomic<long long> idle_ms{-1}; std::atomic<int> fs{-1}; std::atomic<uint64_t> idle_at{0}, fs_at{0};
};
inline const uint64_t kTooOldMs = 10000;
inline Seen& seen() { static Seen s; return s; }
// one turn (87.2's rule): the kept source first; on its failure, or with none kept, the list from the top at most once a minute
template <class T, size_t N> inline bool ask_kept(const Gio& g, bool (*const (&src)[N])(const Gio&, T&), int& kept, uint64_t& next_scan, T& out) {
    if (kept >= 0 && src[kept](g, out)) return true;
    const uint64_t now = mono_ms();
    if (kept >= 0) { kept = -1; next_scan = 0; }
    if (next_scan && now < next_scan) return false;
    next_scan = now + 60000;
    for (size_t i = 0; i < N; i++) if (src[i](g, out)) { kept = (int)i; return true; }
    return false;
}
inline void sample(const Gio& g) {   // under bus_mu
    static bool (*const idles[4])(const Gio&, double&) = {idle_mutter, idle_screensaver, idle_x, idle_logind};   // 88.2's order
    static bool (*const fss[3])(const Gio&, bool&) = {fs_gnome, fs_pm, fs_logind};
    static int ik = -1, fk = -1; static uint64_t iscan = 0, fscan = 0;
    double s = 0; bool on = false;
    bool got = false;
    // P158 (88.2; DK10's one failure in P157's Linux list): a source below the X server kept (logind, 3) gives way to the
    // X server's answer as soon as it comes. The X thread's first reading can come after 87's first turn, which then
    // kept logind; a kept source that answers was never left, so the X server was never read again (never idle)
    if (ik > 2 && idle_x(g, s)) { ik = 2; got = true; }
    if (!got) got = ask_kept(g, idles, ik, iscan, s);
    if (!got && ik < 0 && idle_x(g, s)) { ik = 2; got = true; }   // 88.2: the X thread's answer is local: taken at once, the minute rule aside
    seen().idle_ms = got ? (long long)(s * 1000) : -1;
    seen().idle_at = mono_ms();
    seen().fs = fs_join(ask_kept(g, fss, fk, fscan, on) ? (on ? 1 : 0) : -1, fs_x());   // 88.3: the services' and the X server's
    seen().fs_at = mono_ms();
}
inline void sampler_start() {   // 87.5: one thread, every 2 s, for the engine's life; 88: the X server's own beside it
    x_start();
    static std::once_flag f;
    std::call_once(f, [] {
        std::thread([] {
            for (;;) {
                static const Gio none;   // no GLib: every service call fails at once, the X server still read (88)
                const Gio* g = gio();
                { std::lock_guard<std::mutex> l(bus_mu()); sample(g ? *g : none); }
                std::this_thread::sleep_for(std::chrono::seconds(2));
            }
        }).detach();
    });
}
}   // namespace lx
inline bool idle_seconds(double& s) {   // RD-I2: the kept answer, never a wait on a bus
    lx::sampler_start();
    long long v = lx::seen().idle_ms.load();
    if (v < 0 || mono_ms() - lx::seen().idle_at.load() > lx::kTooOldMs) return false;   // 87.10: a thread that waits says nothing
    s = v / 1000.0;
    return true;
}
inline bool full_screen(bool& on) {
    lx::sampler_start();
    int v = lx::seen().fs.load();
    if (v < 0 || mono_ms() - lx::seen().fs_at.load() > lx::kTooOldMs) return false;
    on = v == 1;
    return true;
}
// ---- the cards (section 86, round P75): /sys/class/drm's cards whose device is a PCI display controller, NVIDIA's
// names and memory by NVML, AMD's memory by amdgpu's files, the names by the system's PCI list. Nothing runs on a card
namespace lx {
struct NvMem { unsigned long long total, free, used; };   // nvmlMemory_t (v1)
struct Nvml {   // NVML's stable C API, the calls read here (an nvmlDevice_t is a pointer), or the selftest's
    int (*init)() = nullptr;
    int (*count)(unsigned*) = nullptr;
    int (*by_index)(unsigned, void**) = nullptr;
    int (*by_bus)(const char*, void**) = nullptr;
    int (*name)(void*, char*, unsigned) = nullptr;
    int (*mem)(void*, NvMem*) = nullptr;
    int (*version)(char*, unsigned) = nullptr;
};
inline std::mutex& cards_mu() { static std::mutex m; return m; }   // 86.4: the planner, the offer and Help read at once
// 86.4: libnvidia-ml.so.1 by name, else WSL's own path; started once, a failed start tried again at most every 10
// minutes; kept for the engine's life. Under cards_mu
inline const Nvml* nvml_real() {
    static Nvml n; static void* h = nullptr; static bool up = false; static uint64_t next_ms = 0;
    if (up) return &n;
    uint64_t now = mono_ms();
    if (next_ms && now < next_ms) return nullptr;
    next_ms = now + 600000;
    if (!h) {
        h = ::dlopen("libnvidia-ml.so.1", RTLD_NOW | RTLD_LOCAL);
        if (!h) h = ::dlopen("/usr/lib/wsl/lib/libnvidia-ml.so.1", RTLD_NOW | RTLD_LOCAL);
        if (!h) return nullptr;
        n.init = (int (*)())::dlsym(h, "nvmlInit_v2");
        n.count = (int (*)(unsigned*))::dlsym(h, "nvmlDeviceGetCount_v2");
        n.by_index = (int (*)(unsigned, void**))::dlsym(h, "nvmlDeviceGetHandleByIndex_v2");
        n.by_bus = (int (*)(const char*, void**))::dlsym(h, "nvmlDeviceGetHandleByPciBusId_v2");
        n.name = (int (*)(void*, char*, unsigned))::dlsym(h, "nvmlDeviceGetName");
        n.mem = (int (*)(void*, NvMem*))::dlsym(h, "nvmlDeviceGetMemoryInfo");
        n.version = (int (*)(char*, unsigned))::dlsym(h, "nvmlSystemGetDriverVersion");
    }
    if (!n.init || !n.count || !n.by_index || !n.by_bus || !n.name || !n.mem || n.init() != 0) return nullptr;
    up = true;
    return &n;
}
inline std::string sys_line(const std::string& p) {
    std::string s = first_line(p.c_str());
    while (!s.empty() && (s.back() == '\r' || s.back() == ' ' || s.back() == '\t')) s.pop_back();
    return s;
}
inline std::string link_base(const std::string& p) {   // the last part of a link's target: "" when it is no link
    char b[4096]; ssize_t n = ::readlink(p.c_str(), b, sizeof b - 1);
    if (n <= 0) return "";
    std::string s(b, (size_t)n); size_t k = s.rfind('/');
    return k == std::string::npos ? s : s.substr(k + 1);
}
inline bool hex_id(const std::string& s, unsigned& v) {   // sysfs's "0x1002"
    if (s.size() < 3 || s.size() > 10 || s[0] != '0' || (s[1] != 'x' && s[1] != 'X')) return false;
    unsigned long x = 0;
    for (size_t i = 2; i < s.size(); i++) { char c = s[i]; int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; if (d < 0) return false; x = x * 16 + (unsigned long)d; }
    v = (unsigned)x;
    return true;
}
inline bool dec_bytes(const std::string& s, uint64_t& v) {
    if (s.empty() || s.size() > 19) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    v = strtoull(s.c_str(), nullptr, 10);
    return true;
}
inline std::string bracket_or(const std::string& s) {   // the last [..] of a PCI list name, else the name
    size_t a = s.rfind('['), b = s.rfind(']');
    return a != std::string::npos && b != std::string::npos && b > a + 1 ? s.substr(a + 1, b - a - 1) : s;
}
inline std::string short_vendor(unsigned v, const std::string& listed) {
    if (v == 0x1002 || v == 0x1022) return "AMD";
    if (v == 0x10de) return "NVIDIA";
    if (v == 0x8086) return "Intel";
    return listed.empty() ? "PCI" : bracket_or(listed);
}
// the PCI list (86.3): the vendor's line ("1002  name"), then its devices' (a tab, "744c  name"); opened: the file read
inline void pci_lookup(const std::string& file, unsigned v, unsigned d, std::string& vname, std::string& dname, bool& opened) {
    std::ifstream f(file);
    if (!f) return;
    opened = true;
    char vk[8], dk[8]; snprintf(vk, sizeof vk, "%04x", v & 0xffff); snprintf(dk, sizeof dk, "%04x", d & 0xffff);
    std::string l; bool in = false;
    while (std::getline(f, l)) {
        while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back();
        if (l.empty() || l[0] == '#') continue;
        if (l[0] != '\t') {
            if (in) return;
            if (l.size() > 6 && l.compare(0, 4, vk) == 0 && l[4] == ' ' && l[5] == ' ') { in = true; vname = l.substr(6); }
            continue;
        }
        if (in && l.size() > 7 && l[1] != '\t' && l.compare(1, 4, dk) == 0 && l[5] == ' ' && l[6] == ' ') { dname = l.substr(7); return; }
    }
}
inline std::string card_name(unsigned v, unsigned d, const std::vector<std::string>& files) {   // kept: the list is read once a card
    static std::map<std::string, std::string> kept;
    char id[16]; snprintf(id, sizeof id, "%04x:%04x", v & 0xffff, d & 0xffff);
    std::string key = id;
    for (auto& f : files) key += "|" + f;
    auto it = kept.find(key);
    if (it != kept.end()) return it->second;
    std::string vn, dn;
    for (auto& f : files) { bool o = false; pci_lookup(f, v, d, vn, dn, o); if (o) break; }
    std::string sv = short_vendor(v, vn);
    std::string name = !dn.empty() ? sv + " " + bracket_or(dn) : sv + " card " + id;
    kept[key] = name;
    return name;
}
inline void nv_fill(const Nvml& nv, void* h, Card& c) {
    char b[128] = {};
    c.name = nv.name(h, b, 96) == 0 && b[0] ? std::string(b) : std::string("NVIDIA card");
    char vb[96] = {};
    c.driver = nv.version && nv.version(vb, 80) == 0 && vb[0] ? std::string("nvidia ") + vb : std::string("nvidia");
    NvMem m{};
    if (nv.mem(h, &m) == 0 && m.total > 0) { c.own_bytes = m.total; c.free_known = true; c.free_bytes = m.free < m.total ? m.free : m.total; }   // LC-I3
}
struct CardsIn { std::string root; std::vector<std::string> pci_files; std::string kernel; const Nvml* nv = nullptr; };
inline std::vector<Card> cards_of(const CardsIn& in) {   // 86.1-86.3 (LC-I1, LC-I2, LC-I3); root "" is the system's own
    struct Row { bool boot; unsigned n; Card c; };
    std::vector<Row> rows; std::vector<std::string> seen; std::vector<void*> used;
    const std::string drm = in.root + "/sys/class/drm";
    for (auto& e : list_dir(drm)) {
        const std::string nm = e.name;
        if (nm.size() < 5 || nm.size() > 9 || nm.compare(0, 4, "card") != 0) continue;
        bool digits = true;
        for (size_t i = 4; i < nm.size(); i++) if (nm[i] < '0' || nm[i] > '9') digits = false;
        if (!digits) continue;                                                       // a connector (card0-HDMI-A-1)
        const std::string dev = drm + "/" + nm + "/device";
        if (link_base(dev + "/subsystem") != "pci" || sys_line(dev + "/class").compare(0, 4, "0x03") != 0) continue;   // LC-I1
        const std::string addr = link_base(dev);
        if (addr.empty() || std::find(seen.begin(), seen.end(), addr) != seen.end()) continue;                        // LC-I2
        seen.push_back(addr);
        unsigned v = 0, d = 0;
        hex_id(sys_line(dev + "/vendor"), v); hex_id(sys_line(dev + "/device"), d);
        Card c;
        const std::string drv = link_base(dev + "/driver");
        const std::string mv = drv.empty() ? std::string() : sys_line(in.root + "/sys/module/" + drv + "/version");
        c.driver = drv.empty() ? std::string("unknown") : !mv.empty() ? drv + " " + mv : drv + " (Linux " + in.kernel + ")";
        void* h = nullptr;
        if (v == 0x10de && in.nv && in.nv->by_bus(addr.c_str(), &h) == 0 && h) { nv_fill(*in.nv, h, c); used.push_back(h); }
        else {
            h = nullptr;
            c.name = card_name(v, d, in.pci_files);
            uint64_t tot = 0, use = 0;   // amdgpu's own files (86.3)
            if (dec_bytes(sys_line(dev + "/mem_info_vram_total"), tot) && tot > 0) {
                c.own_bytes = tot;
                if (dec_bytes(sys_line(dev + "/mem_info_vram_used"), use)) { c.free_known = true; c.free_bytes = use < tot ? tot - use : 0; }
            }
        }
        c.vendor = v;   // 97.5a: the PCI device's own vendor file
        rows.push_back({sys_line(dev + "/boot_vga") == "1", (unsigned)atoi(nm.c_str() + 4), c});
    }
    std::stable_sort(rows.begin(), rows.end(), [](const Row& a, const Row& b) { return a.boot != b.boot ? a.boot : a.n < b.n; });
    std::vector<Card> out;
    for (auto& r : rows) out.push_back(r.c);
    unsigned k = 0;
    if (in.nv && in.nv->count(&k) == 0)
        for (unsigned i = 0; i < k && i < 64; i++) {   // NVML's own: WSL's card, a driver without its DRM part (86.1)
            void* h = nullptr;
            if (in.nv->by_index(i, &h) != 0 || !h || std::find(used.begin(), used.end(), h) != used.end()) continue;
            Card c; nv_fill(*in.nv, h, c); c.vendor = 0x10de; out.push_back(c);   // 97.5a: NVML's cards are NVIDIA's
        }
    return out;
}
}   // namespace lx
inline std::vector<Card> cards() {
    std::lock_guard<std::mutex> g(lx::cards_mu());
    lx::CardsIn in;
    in.pci_files = {"/usr/share/hwdata/pci.ids", "/usr/share/misc/pci.ids"};
    OsVersion v = os_version();
    in.kernel = std::to_string(v.major) + "." + std::to_string(v.minor) + "." + std::to_string(v.build);
    in.nv = lx::nvml_real();
    return lx::cards_of(in);
}
inline Memory memory() {   // /proc/meminfo: MemTotal, MemAvailable (kB)
    Memory m; std::ifstream f("/proc/meminfo"); std::string k; uint64_t v = 0; std::string unit;
    while (f >> k >> v >> unit) { if (k == "MemTotal:") m.total = v << 10; else if (k == "MemAvailable:") m.free = v << 10; }
    return m;
}
// section 66 (PW-E1): /proc/vmstat's pswpout (the pages written to swap since the start) between two calls, a second;
// the first call says 0; -1 when the file or the line is not there
inline double pages_out_per_s() {
    static uint64_t last = 0; static std::chrono::steady_clock::time_point at; static bool have = false;
    std::ifstream f("/proc/vmstat"); std::string k; uint64_t v = 0, n = 0; bool got = false;
    while (f >> k >> v) if (k == "pswpout") { n = v; got = true; break; }
    if (!got) return -1;
    auto now = std::chrono::steady_clock::now();
    double r = 0;
    if (have) { double s = std::chrono::duration<double>(now - at).count(); if (s > 0 && n >= last) r = (double)(n - last) / s; }
    last = n; at = now; have = true;
    return r;
}
inline OsVersion os_version() { struct utsname u; OsVersion o; if (::uname(&u) == 0) sscanf(u.release, "%u.%u.%u", &o.major, &o.minor, &o.build); return o; }
// /etc/os-release's PRETTY_NAME and the kernel's a.b.c: "Ubuntu 24.04.5 LTS, Linux 6.18.58". Not the whole release:
// WSL's "6.18.58.1-microsoft-standard-WSL2" reads as a public IPv4 to the diagnostics' masking (LG2, M5a)
inline std::string os_text() {
    std::ifstream f("/etc/os-release"); std::string l, pretty;
    while (std::getline(f, l)) if (l.compare(0, 12, "PRETTY_NAME=") == 0) { pretty = l.substr(12); if (pretty.size() >= 2 && pretty.front() == '"' && pretty.back() == '"') pretty = pretty.substr(1, pretty.size() - 2); }
    OsVersion v = os_version();
    return (pretty.empty() ? std::string() : pretty + ", ") + "Linux " + std::to_string(v.major) + "." + std::to_string(v.minor) + "." + std::to_string(v.build);
}
inline const char* system_id() { return "linux"; }
inline std::string os_report() { OsVersion v = os_version(); return "linux " + std::to_string(v.major) + "." + std::to_string(v.minor) + "." + std::to_string(v.build); }
namespace lx {
inline std::string unquoted(std::string v) {   // os-release's and machine-info's values: one pair of quotes taken off
    if (v.size() >= 2 && (v.front() == '"' || v.front() == '\'') && v.back() == v.front()) v = v.substr(1, v.size() - 2);
    return v;
}
}   // namespace lx
inline std::string computer_name() {   // 92.2: systemd's pretty host name (/etc/machine-info), else /etc/hostname
    std::string l;
    { std::ifstream f("/etc/machine-info"); while (std::getline(f, l)) if (l.compare(0, 16, "PRETTY_HOSTNAME=") == 0) { std::string v = lx::unquoted(l.substr(16)); if (!v.empty()) return v; } }
    { std::ifstream h("/etc/hostname"); if (std::getline(h, l) && !l.empty()) return l; }
    char b[256] = {0};
    return ::gethostname(b, sizeof b - 1) == 0 ? std::string(b) : std::string();
}
inline std::string system_name() {   // /etc/os-release's NAME and VERSION_ID: "Ubuntu 24.04", "Fedora Linux 41"
    std::ifstream f("/etc/os-release"); std::string l, name, ver;
    while (std::getline(f, l)) {
        if (l.compare(0, 5, "NAME=") == 0) name = lx::unquoted(l.substr(5));
        else if (l.compare(0, 11, "VERSION_ID=") == 0) ver = lx::unquoted(l.substr(11));
    }
    if (name.empty()) name = "Linux";
    return ver.empty() ? name : name + " " + ver;
}
inline bool cards_read() { return true; }   // section 86 (P75): sysfs's DRM cards and NVML
inline std::string arch() { struct utsname u; return ::uname(&u) == 0 && (strcmp(u.machine, "aarch64") == 0 || strcmp(u.machine, "arm64") == 0) ? "arm64" : "x64"; }
inline std::string processor() {
    std::ifstream f("/proc/cpuinfo"); std::string l;
    while (std::getline(f, l)) if (l.compare(0, 10, "model name") == 0) { size_t c = l.find(':'); if (c != std::string::npos) { size_t s = l.find_first_not_of(" \t", c + 1); return s == std::string::npos ? "" : l.substr(s); } }
    return "";
}
inline unsigned logical_processors() { long n = ::sysconf(_SC_NPROCESSORS_ONLN); return n > 0 ? (unsigned)n : 0; }
namespace lx {
inline std::string internet_now(const Gio& g0) {   // 87.4: NetworkManager, else systemd-networkd, else unknown; under bus_mu,
    const Gio* g = &g0;                            // it may wait on a bus's connection (87.10)
    std::lock_guard<std::mutex> l(bus_mu());
    if (void* c = lx::prop(*g, true, "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager", "Connectivity", "u")) {
        unsigned conn = 0; g->vget(c, "u", &conn); g->vunref(c);
        unsigned st = 0; bool known = false;
        if (conn == 0 || conn > 4)
            if (void* s = lx::prop(*g, true, "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager", "State", "u")) { g->vget(s, "u", &st); g->vunref(s); known = true; }
        return lx::nm_text(conn, known, st);
    }
    if (void* o = lx::prop(*g, true, "org.freedesktop.network1", "/org/freedesktop/network1", "org.freedesktop.network1.Manager", "OnlineState", "s")) {
        const char* s = nullptr; g->vget(o, "&s", &s);
        std::string w = s ? s : "";
        g->vunref(o);
        return lx::networkd_text(w);
    }
    return "unknown";
}
}   // namespace lx
inline std::string internet() {   // section 87.4, asked at Help's check; 87.10: on a thread of its own, waited for 1.5 s at most (RD-I5)
    const lx::Gio* g = lx::gio();
    if (!g) return "unknown";
    struct Ask { std::mutex m; std::condition_variable cv; bool done = false; std::string v; };
    static std::atomic<bool> busy{false};
    if (busy.exchange(true)) return "unknown";   // an earlier ask still waits on its bus: no second one
    auto a = std::make_shared<Ask>();
    std::thread([a, g] {
        std::string v = lx::internet_now(*g);
        { std::lock_guard<std::mutex> l(a->m); a->v = v; a->done = true; }
        a->cv.notify_all();
        busy = false;
    }).detach();
    std::unique_lock<std::mutex> l(a->m);
    return a->cv.wait_for(l, std::chrono::milliseconds(1500), [&] { return a->done; }) ? a->v : std::string("unknown");
}
inline Path self_path() { char b[4096]; ssize_t n = ::readlink("/proc/self/exe", b, sizeof b - 1); return n > 0 ? Path(b, (size_t)n) : Path(); }
inline Path frame_name() { return "dn-shell"; }
inline Path release_files(const Path& bin) { return bin; }
inline Path data_root() {
    const char* x = std::getenv("XDG_DATA_HOME");
    if (x && *x == '/') return x;
    Path h = home();
    return h.empty() ? Path() : h + "/.local/share";
}
namespace lx {   // the XDG autostart: ~/.config/autostart/<entry>.desktop, its Hidden key the switch
inline Path autostart_dir() { const char* x = std::getenv("XDG_CONFIG_HOME"); return (x && *x == '/' ? Path(x) : home() + "/.config") + "/autostart"; }
}   // namespace lx
// the program an entry's Exec line starts: its first argument by the desktop entry's rules (the string's escapes, then a
// quoted argument's own), so that a home folder with a space, quoted as the installer writes it (90.3), is found, and a
// program whose path only begins with ours is not
inline std::string exec_program(const std::string& entry) {
    std::string line;
    bool found = false;
    for (size_t s = 0; s <= entry.size() && !found;) {
        size_t e = entry.find('\n', s); if (e == std::string::npos) e = entry.size();
        if (entry.compare(s, 5, "Exec=") == 0) { line = entry.substr(s + 5, e - s - 5); found = true; }
        s = e + 1;
    }
    std::string u;
    for (size_t i = 0; i < line.size(); i++) {
        if (line[i] == '\\' && i + 1 < line.size()) { char c = line[++i]; u += c == 's' ? ' ' : c == 'n' ? '\n' : c == 't' ? '\t' : c == 'r' ? '\r' : c; }
        else u += line[i];
    }
    if (u.empty() || u[0] != '"') return u.substr(0, u.find_first_of(" \t"));
    std::string out;
    for (size_t i = 1; i < u.size(); i++) {
        if (u[i] == '\\' && i + 1 < u.size() && std::strchr("\"`$\\", u[i + 1])) out += u[++i];
        else if (u[i] == '"') return (i + 1 == u.size() || u[i + 1] == ' ' || u[i + 1] == '\t') ? out : std::string();
        else out += u[i];
    }
    return std::string();   // no closing quote: not ours
}
inline std::vector<std::string> autostart_entries(const Path& program) {
    std::vector<std::string> out;
    std::string t;
    if (read_file(lx::autostart_dir() + "/deepnile.desktop", t, 1 << 16) && exec_program(t) == program) out.push_back("deepnile");
    return out;
}
inline bool autostart_on(const std::string& entry) {
    std::string t;
    if (!read_file(lx::autostart_dir() + "/" + entry + ".desktop", t, 1 << 16)) return true;
    return t.find("\nHidden=true") == std::string::npos;
}
inline bool autostart_set(const std::string& entry, bool on) {
    Path p = lx::autostart_dir() + "/" + entry + ".desktop";
    std::string t;
    if (!read_file(p, t, 1 << 16)) return false;
    std::string out; size_t s = 0;
    while (s < t.size()) { size_t e = t.find('\n', s); std::string l = t.substr(s, e == std::string::npos ? std::string::npos : e - s); if (l.compare(0, 7, "Hidden=") != 0) out += l + "\n"; if (e == std::string::npos) break; s = e + 1; }
    if (!on) out += "Hidden=true\n";
    return write_whole(p, out);
}

// 91.1 (round P80): Linux's one file of section 90, by this build's machine; another machine has no release yet
inline bool release_form(std::string& dir, std::string& ext) {
#if defined(__x86_64__)
    dir = "linux/"; ext = "-x86_64.run"; return true;
#elif defined(__aarch64__)
    dir = "linux/"; ext = "-aarch64.run"; return true;
#else
    dir.clear(); ext.clear(); return false;
#endif
}
// section 97 (P89): the install check's calls on Linux (os.h)
inline const char* bin_form() {
#if defined(__x86_64__)
    return "linux-x86_64";
#elif defined(__aarch64__)
    return "linux-aarch64";
#else
    return "";
#endif
}
inline bool file_stamp(const Path& p, uint64_t& size, std::string& time, std::string& id) {
    struct stat s;
    if (::stat(p.c_str(), &s) != 0 || !S_ISREG(s.st_mode)) return false;
    size = (uint64_t)s.st_size;
    char b[64];
    snprintf(b, sizeof b, "%lld.%09ld", (long long)s.st_mtim.tv_sec, (long)s.st_mtim.tv_nsec); time = b;
    snprintf(b, sizeof b, "%llx-%llx", (unsigned long long)s.st_dev, (unsigned long long)s.st_ino); id = b;
    return true;
}
inline bool place_file(const Path& p, const std::string& d) {   // as write_whole, the replaced file's mode kept
    struct stat s;
    mode_t mode = ::stat(p.c_str(), &s) == 0 ? (mode_t)(s.st_mode & 07777) : (mode_t)0755;
    Path tmp = p + ".tmp";
    File f;
    if (!f.open_write(tmp)) return false;
    bool ok = f.write(d.data(), d.size()) && f.flush();
    f.close();
    if (ok) ok = ::chmod(tmp.c_str(), mode) == 0;
    if (ok) ok = ::rename(tmp.c_str(), p.c_str()) == 0;
    if (!ok) ::unlink(tmp.c_str());
    else lx::sync_dir(p);
    return ok;
}
// 90.5: each 'S' file's item cleared by its id, then asked for again (4: no such item); a damaged file, no libsecret or an
// item that still answers keeps the keys folder (the frame removes it only on true)
inline bool forget_sealed(const Path& keys_dir, std::string& said) {
    int cleared = 0, kept = 0;
    std::string why;
    for (auto& e : list_dir(keys_dir)) {
        std::string raw;
        if (e.dir || !read_file(keys_dir + "/" + e.name, raw, 4096) || raw.compare(0, 5, "DNK1S") != 0) continue;
        const std::string id = mtid::keyring_form_id(raw);
        mtid::ss::Lib& l = mtid::ss::lib();
        if (id.empty()) { kept++; why = "a damaged keyring file"; continue; }
        if (!l.h || l.old) { kept++; why = "no libsecret 0.19 or newer to clear its item"; continue; }
        mtid::ss::Error* err = nullptr;
        l.clear(mtid::ss::schema(), nullptr, &err, "id", id.c_str(), (const char*)nullptr);
        if (err) { kept++; why = mtid::ss::take_error(err); continue; }
        std::string t, w;
        const int k = mtid::ss::find(id, t, w);
        if (!t.empty()) crypto_wipe(&t[0], t.size());
        if (k == 4) cleared++;
        else { kept++; why = "its item still answers (" + std::to_string(k) + (w.empty() ? "" : ": " + w) + ")"; }
    }
    said = std::to_string(cleared) + " keyring item" + (cleared == 1 ? "" : "s") + " cleared" + (kept ? "; " + std::to_string(kept) + " not (" + why + ")" : "");
    return kept == 0;
}
namespace lx {   // section 86.8: the cards' reader on a sysfs tree made in a temporary folder, with a fake NVML
inline char* fk_devs() { static char d[2]; return d; }
inline int fk_init() { return 0; }
inline int fk_count(unsigned* n) { *n = 2; return 0; }
inline int fk_by_index(unsigned i, void** h) { if (i > 1) return 2; *h = &fk_devs()[i]; return 0; }
inline int fk_by_bus(const char* a, void** h) { if (strcmp(a, "0000:0a:00.0") != 0) return 6; *h = &fk_devs()[0]; return 0; }
inline int fk_name(void* h, char* b, unsigned n) { snprintf(b, n, "%s", h == &fk_devs()[0] ? "NVIDIA Test Card 24" : "NVIDIA WSL Card"); return 0; }
inline int fk_mem(void* h, NvMem* m) {
    if (h == &fk_devs()[0]) { m->total = 24ull << 30; m->free = 20ull << 30; } else { m->total = 8ull << 30; m->free = 9ull << 30; }   // the second's free above its own (LC-I3)
    m->used = 0; return 0;
}
inline int fk_version(char* b, unsigned n) { snprintf(b, n, "550.54.14"); return 0; }
inline void st_put(const std::string& p, const std::string& s) { std::ofstream f(p, std::ios::binary); f << s; }
inline void st_md(const std::string& p) { for (size_t i = 1; i <= p.size(); i++) if (i == p.size() || p[i] == '/') ::mkdir(p.substr(0, i).c_str(), 0700); }
inline void st_rm(const std::string& p) {   // the selftest's own temporary tree, links not followed
    struct stat s;
    if (::lstat(p.c_str(), &s) != 0) return;
    if (S_ISDIR(s.st_mode)) {
        if (DIR* d = ::opendir(p.c_str())) {
            std::vector<std::string> names;
            while (struct dirent* e = ::readdir(d)) if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) names.push_back(e->d_name);
            ::closedir(d);
            for (auto& n : names) st_rm(p + "/" + n);
        }
        ::rmdir(p.c_str());
    } else ::unlink(p.c_str());
}
}   // namespace lx
inline void os_selftest(void (*check)(bool, const char*)) {
    char tmpl[] = "/tmp/dn-cards-XXXXXX";
    if (!::mkdtemp(tmpl)) { check(false, "cards: a temporary folder for the sysfs tree (section 86.8)"); return; }
    const std::string R = tmpl;
    bool linked = true;   // every link of the tree made (a failed one fails the first line)
    auto card = [&](const char* n, const char* bus, const char* addr, const char* vendor, const char* device, const char* cls, const char* drv, const char* boot) {
        const std::string dev = R + "/sys/devices/" + (strcmp(bus, "pci") == 0 ? "pci0000:00/" : "faux/") + addr;
        lx::st_md(dev); lx::st_md(R + "/sys/bus/" + bus + "/drivers/" + drv); lx::st_md(R + "/sys/class/drm/" + n);
        linked = ::symlink((R + "/sys/bus/" + bus).c_str(), (dev + "/subsystem").c_str()) == 0 && linked;
        linked = ::symlink((R + "/sys/bus/" + bus + "/drivers/" + drv).c_str(), (dev + "/driver").c_str()) == 0 && linked;
        linked = ::symlink(dev.c_str(), (R + "/sys/class/drm/" + n + "/device").c_str()) == 0 && linked;
        if (vendor) { lx::st_put(dev + "/vendor", std::string(vendor) + "\n"); lx::st_put(dev + "/device", std::string(device) + "\n"); lx::st_put(dev + "/class", std::string(cls) + "\n"); }
        if (boot) lx::st_put(dev + "/boot_vga", std::string(boot) + "\n");
        return dev;
    };
    card("card0", "faux", "vgem", nullptr, nullptr, nullptr, "faux_driver", nullptr);                                   // software: out
    card("card1", "pci", "0000:00:02.0", "0x8086", "0x46a6", "0x030000", "i915", "0");
    std::string amd = card("card2", "pci", "0000:03:00.0", "0x1002", "0x744c", "0x030000", "amdgpu", "1");
    lx::st_put(amd + "/mem_info_vram_total", "17179869184\n"); lx::st_put(amd + "/mem_info_vram_used", "1073741824\n");
    card("card3", "pci", "0000:0a:00.0", "0x10de", "0x2684", "0x030200", "nvidia", "0");
    card("card4", "pci", "0000:0b:00.1", "0x10de", "0x22ba", "0x040300", "snd_hda_intel", nullptr);                   // audio: out
    card("card6", "pci", "0000:0c:00.0", "0x1234", "0x1111", "0x030000", "bochs-drm", "0");
    lx::st_md(R + "/sys/class/drm/card2-DP-1");                                                                          // a connector: out
    lx::st_md(R + "/sys/class/drm/card5");
    linked = ::symlink(amd.c_str(), (R + "/sys/class/drm/card5/device").c_str()) == 0 && linked;                                               // card2's device again: once
    lx::st_md(R + "/sys/module/nvidia"); lx::st_put(R + "/sys/module/nvidia/version", "550.54.14\n");
    const std::string ids = R + "/pci.ids";
    lx::st_put(ids, "# a test list\n1002  Advanced Micro Devices, Inc. [AMD/ATI]\n\t744c  Navi 31 [Radeon RX 7900 XT/7900 XTX/7900 GRE/7900M]\n"
                    "\t\t1002 0e3b  Radeon RX 7900 GRE\n8086  Intel Corporation\n\t46a6  Alder Lake-P GT2 [Iris Xe Graphics]\n"
                    "10de  NVIDIA Corporation\n\t2684  AD102 [GeForce RTX 4090]\nC 03  Display controller\n");
    lx::Nvml fake; fake.init = lx::fk_init; fake.count = lx::fk_count; fake.by_index = lx::fk_by_index; fake.by_bus = lx::fk_by_bus;
    fake.name = lx::fk_name; fake.mem = lx::fk_mem; fake.version = lx::fk_version;
    lx::CardsIn in; in.root = R; in.pci_files = {R + "/no-such-list", ids}; in.kernel = "6.8.0"; in.nv = &fake;
    std::vector<Card> a = lx::cards_of(in);
    auto is = [&](const std::vector<Card>& v, size_t i, const char* name, const char* drv, uint64_t own, bool fk, uint64_t fr) {
        return i < v.size() && v[i].name == name && v[i].driver == drv && v[i].own_bytes == own && v[i].free_known == fk && (!fk || v[i].free_bytes == fr) && !v[i].unified;
    };
    check(linked && a.size() == 5 && is(a, 0, "AMD Radeon RX 7900 XT/7900 XTX/7900 GRE/7900M", "amdgpu (Linux 6.8.0)", 16ull << 30, true, 15ull << 30) &&
          is(a, 1, "Intel Iris Xe Graphics", "i915 (Linux 6.8.0)", 0, false, 0) && is(a, 2, "NVIDIA Test Card 24", "nvidia 550.54.14", 24ull << 30, true, 20ull << 30) &&
          is(a, 3, "PCI card 1234:1111", "bochs-drm (Linux 6.8.0)", 0, false, 0) && is(a, 4, "NVIDIA WSL Card", "nvidia 550.54.14", 8ull << 30, true, 8ull << 30),
          "cards (86.8): vgem, a connector, an audio device and a second link out; boot_vga first, then N, then NVML's own; names, drivers, memory; free never above own (LC-I1 to LC-I3)");
    in.pci_files = {R + "/no-such-list"};
    std::vector<Card> b = lx::cards_of(in);
    check(b.size() == 5 && b[0].name == "AMD card 1002:744c" && b[1].name == "Intel card 8086:46a6" && b[2].name == "NVIDIA Test Card 24",
          "cards (86.3): with no PCI list, the vendor's short name and the ids");
    check(a.size() == 5 && a[0].vendor == 0x1002 && a[1].vendor == 0x8086 && a[2].vendor == 0x10de && a[3].vendor == 0x1234 && a[4].vendor == 0x10de,
          "cards (97.5a): each card's PCI vendor, and NVML's own card NVIDIA's");
    in.pci_files = {ids}; in.nv = nullptr;
    std::vector<Card> c = lx::cards_of(in);
    check(c.size() == 4 && is(c, 1, "Intel Iris Xe Graphics", "i915 (Linux 6.8.0)", 0, false, 0) && is(c, 2, "NVIDIA GeForce RTX 4090", "nvidia 550.54.14", 0, false, 0),
          "cards (86.4): with no NVML, NVIDIA's card from the PCI list and its module's version, its memory unknown");
    in.root = R + "/none";
    check(lx::cards_of(in).empty(), "cards (86.5): no /sys/class/drm and no NVML, no card");
    lx::st_rm(R);
    check(!exists(Path(R)), "cards (86.8): the temporary tree removed");
    // section 87.8: the readings' pure parts
    check(lx::nm_text(4, false, 0) == "yes" && lx::nm_text(1, false, 0) == "no" && lx::nm_text(2, false, 0) == "no" && lx::nm_text(3, false, 0) == "no" &&
          lx::nm_text(0, true, 70) == "yes" && lx::nm_text(0, true, 20) == "no" && lx::nm_text(0, true, 10) == "no" && lx::nm_text(0, true, 50) == "unknown" &&
          lx::nm_text(0, false, 0) == "unknown" && lx::nm_text(9, true, 70) == "yes",
          "internet (87.4): NetworkManager's connectivity, then its state when the check is off");
    check(lx::networkd_text("online") == "yes" && lx::networkd_text("partial") == "yes" && lx::networkd_text("offline") == "no" && lx::networkd_text("") == "unknown" &&
          lx::networkd_text("degraded") == "unknown", "internet (87.4): systemd-networkd's OnlineState");
    check(lx::logind_idle_s(false, 5, 9000000) == 0 && lx::logind_idle_s(true, 3000000, 9000000) == 6 && lx::logind_idle_s(true, 9500000, 9000000) == 0 &&
          lx::logind_idle_s(true, 0, 9000000) == -1 && lx::logind_idle_s(true, 1, 500ull * 86400 * 1000000) == -1,
          "idle (87.2 (3)): logind's hint: in use 0, idle since, a hint ahead 0, no time or one too long no answer");
    check(lx::has_word("sleep:idle:handle-lid-switch", "idle") && lx::has_word("idle", "idle") && !lx::has_word("sleep:idle-not", "idle") && !lx::has_word("", "idle"),
          "full screen (87.3 (3)): logind's BlockInhibited holds the word idle");
    // section 88.6: the X server's pure parts
    check(lx::x11_session(":0", nullptr, nullptr) && lx::x11_session(":0", "", "x11") && lx::x11_session(":0", nullptr, "tty") &&
          !lx::x11_session(nullptr, nullptr, "x11") && !lx::x11_session("", nullptr, nullptr) && !lx::x11_session(":0", "wayland-0", "x11") &&
          !lx::x11_session(":0", nullptr, "wayland"), "X server (88.1): an X11 session only: DISPLAY, no WAYLAND_DISPLAY, a session type other than wayland");
    check(lx::fs_join(-1, -1) == -1 && lx::fs_join(0, -1) == 0 && lx::fs_join(-1, 0) == 0 && lx::fs_join(1, -1) == 1 && lx::fs_join(-1, 1) == 1 &&
          lx::fs_join(0, 1) == 1 && lx::fs_join(1, 0) == 1 && lx::fs_join(0, 0) == 0, "full screen (88.3): the services' answer and the X server's joined");
    // section 100: libcurl and libcrypto opened when the engine runs (LIB-I1 to LIB-I3), and closed when either is missing
    {
        std::string cm, nm;
        sys_libs(cm, nm);
        const std::string libs = "libraries (100): " + (nm.empty() ? lx::curl().name : nm) + "; " + (cm.empty() ? lx::crypto().name : cm) +
                                 (cm.empty() && nm.empty() ? ": opened, every call found" : "");
        check(cm.empty() && nm.empty(), libs.c_str());
        // a fixed vector: a P-256 key made for this line alone (its private half removed when made), one signature
        const std::string pub = "-----BEGIN PUBLIC KEY-----\nMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAET4ZLQatMKcG0xQmXFqFa9nelt80Q\n"
                                "7gs2RCYgrzUv7cljNfZ2zn6JMF0VchPSn03KfrVDrYoTVtFVJQ4SIj6Ydg==\n-----END PUBLIC KEY-----\n";
        const std::string msg = "DeepNile program-spec 100";
        const char* sx = "304402203c3f20bbdfbcb9f4aeeec62918f41dfa82a623e53994cf046a28ffdc56bafaf7022041d182c6abf97b30d0770ec1794dc0d0f2cb3fad6aaf29b54bd5271513558aab";
        std::string sig;
        for (size_t i = 0; sx[i] && sx[i + 1]; i += 2) sig += (char)std::stoi(std::string(sx + i, 2), nullptr, 16);
        auto abc = [] { Hash h; h.add("abc", 3); return h.hex(); };
        const std::string abc_good = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
        check(abc() == abc_good && verify_pubkey("ecdsa", "ecdsa-sha2-nistp256", pub, msg, sig) &&
              !verify_pubkey("ecdsa", "ecdsa-sha2-nistp256", pub, msg + ".", sig) && !verify_pubkey("ecdsa", "ecdsa-sha2-nistp384", pub, msg, sig),
              "libraries (100): SHA-256 of abc; a P-256 signature accepted, over another message or as P-384 refused");
        lx::Crypto nc; lx::Curl nu;
        static const char* const none_c[] = {"libdn-none-crypto.so.4", "libdn-none-crypto.so.3"};
        static const char* const none_u[] = {"libdn-none-curl.so.4"};
        const bool c_false = !lx::crypto_load(nc, none_c, 2), u_false = !lx::curl_load(nu, none_u, 1);
        check(c_false && u_false && !nc.h && !nu.h && nc.why == "libdn-none-crypto.so.4 or libdn-none-crypto.so.3 could not be opened" &&
              nu.why == "libdn-none-curl.so.4 could not be opened",
              "libraries (100): names that are not there: no table, the names said");
        lx::crypto_test() = &nc; lx::curl_test() = &nu;   // LIB-I2 with the empty tables, then the real ones again
        std::string cm2, nm2; sys_libs(cm2, nm2);
        Http hx; Limits lim;
        const bool fetched = hx.send("GET", "http://127.0.0.1:9/", "", "", lim, false);
        const bool closed = abc() == std::string(64, '0') && !verify_pubkey("ecdsa", "ecdsa-sha2-nistp256", pub, msg, sig) && !fetched &&
                            cm2 == nc.why && nm2 == nu.why;
        lx::crypto_test() = nullptr; lx::curl_test() = nullptr;
        check(closed && abc() == abc_good, "libraries (100): with neither, closed: the zero hash, no signature accepted, no fetch, each named (LIB-I2)");
    }
}

// ---- http (step 2): libcurl, one easy handle in a multi handle so the body is pulled as on Windows; libcurl's calls
// through the table the transfer began with (program-spec 100)
namespace lx {
struct Xfer {   // what one transfer shares with curl's callbacks
    const Curl* k = nullptr;
    CURL* e = nullptr; CURLM* m = nullptr; curl_slist* hs = nullptr;
    std::string body, sent;
    std::vector<std::pair<std::string, std::string>> headers;   // the latest answer's (a redirect's are dropped)
    bool begun = false, done = false, paused = false; CURLcode result = CURLE_OK;
    std::atomic<bool> stop{false};
    static const size_t CAP = 4u << 20;
};
inline size_t on_body(char* p, size_t sz, size_t n, void* u) {
    Xfer* x = (Xfer*)u;
    x->begun = true;
    if (x->body.size() >= Xfer::CAP) { x->paused = true; return CURL_WRITEFUNC_PAUSE; }
    x->body.append(p, sz * n);
    return sz * n;
}
inline size_t on_header(char* p, size_t sz, size_t n, void* u) {
    Xfer* x = (Xfer*)u; std::string l(p, sz * n);
    while (!l.empty() && (l.back() == '\r' || l.back() == '\n')) l.pop_back();
    if (l.compare(0, 5, "HTTP/") == 0) x->headers.clear();   // a new answer (after a redirect or a 100)
    else { size_t c = l.find(':'); if (c != std::string::npos) { size_t v = l.find_first_not_of(" \t", c + 1); x->headers.emplace_back(l.substr(0, c), v == std::string::npos ? std::string() : l.substr(v)); } }
    return sz * n;
}
inline int on_progress(void* u, curl_off_t, curl_off_t, curl_off_t, curl_off_t) { return ((Xfer*)u)->stop.load() ? 1 : 0; }
// curl's work until `until` holds or the transfer ended; false when it ended with no answer
inline void pump(Xfer* x, bool (*until)(Xfer*)) {
    while (!x->done && !until(x)) {
        if (x->stop.load()) { x->done = true; x->result = CURLE_ABORTED_BY_CALLBACK; break; }
        int running = 0;
        x->k->multi_perform(x->m, &running);
        int q = 0;
        while (CURLMsg* g = x->k->multi_info(x->m, &q)) if (g->msg == CURLMSG_DONE) { x->done = true; x->result = g->data.result; }
        if (x->done || until(x)) break;
        x->k->multi_poll(x->m, nullptr, 0, 200, nullptr);
    }
}
}   // namespace lx

inline bool Http::send(const char* method, const std::string& url, const std::string& headers, const std::string& body,
                       const Limits& lim, bool follow, const char* agent) {
    close(); status_ = 0;
    UrlParts u;
    if (!url_parts(url, u)) return false;
    const lx::Curl& k = lx::curl();
    if (!k.h) return false;   // LIB-I2: no libcurl, no answer
    lx::Xfer* x = new lx::Xfer();
    c_ = x;
    x->k = &k;
    x->e = k.easy_init(); x->m = k.multi_init();
    if (!x->e || !x->m) return false;
    CURL* e = x->e;
    k.setopt(e, CURLOPT_URL, url.c_str());
    k.setopt(e, CURLOPT_USERAGENT, agent);
    k.setopt(e, CURLOPT_PROTOCOLS_STR, "http,https");
    k.setopt(e, CURLOPT_FOLLOWLOCATION, follow ? 1L : 0L);
    k.setopt(e, CURLOPT_MAXREDIRS, 10L);
    k.setopt(e, CURLOPT_REDIR_PROTOCOLS_STR, u.https ? "https" : "http,https");   // never from https to http
    k.setopt(e, CURLOPT_CONNECTTIMEOUT_MS, (long)(lim.resolve_ms + lim.connect_ms));   // 42.1's rule 1
    k.setopt(e, CURLOPT_LOW_SPEED_LIMIT, 1L);
    k.setopt(e, CURLOPT_LOW_SPEED_TIME, (long)std::max(1, lim.io_ms / 1000));
    k.setopt(e, CURLOPT_NOSIGNAL, 1L);
    k.setopt(e, CURLOPT_WRITEFUNCTION, lx::on_body); k.setopt(e, CURLOPT_WRITEDATA, x);
    k.setopt(e, CURLOPT_HEADERFUNCTION, lx::on_header); k.setopt(e, CURLOPT_HEADERDATA, x);
    k.setopt(e, CURLOPT_NOPROGRESS, 0L);
    k.setopt(e, CURLOPT_XFERINFOFUNCTION, lx::on_progress); k.setopt(e, CURLOPT_XFERINFODATA, x);
    std::string m = method;
    if (m == "POST") { x->sent = body; k.setopt(e, CURLOPT_POSTFIELDS, x->sent.data()); k.setopt(e, CURLOPT_POSTFIELDSIZE_LARGE, (curl_off_t)x->sent.size()); }
    else if (m != "GET") { k.setopt(e, CURLOPT_CUSTOMREQUEST, method); if (!body.empty()) { x->sent = body; k.setopt(e, CURLOPT_POSTFIELDS, x->sent.data()); k.setopt(e, CURLOPT_POSTFIELDSIZE_LARGE, (curl_off_t)x->sent.size()); } }
    size_t a = 0;   // "Name: value\r\n" lines, as WinHTTP takes them
    while (a < headers.size()) {
        size_t z = headers.find("\r\n", a);
        std::string l = headers.substr(a, z == std::string::npos ? std::string::npos : z - a);
        if (!l.empty()) x->hs = k.slist_append(x->hs, l.c_str());
        if (z == std::string::npos) break;
        a = z + 2;
    }
    if (x->hs) k.setopt(e, CURLOPT_HTTPHEADER, x->hs);
    k.multi_add(x->m, e);
    r_ = x;
    lx::pump(x, [](lx::Xfer* t) { return t->begun; });   // the answer's head is in once its body begins or it ended
    if (x->done && x->result != CURLE_OK) return false;
    long code = 0;
    if (k.getinfo(e, CURLINFO_RESPONSE_CODE, &code) != CURLE_OK || code <= 0) return false;
    status_ = (int)code;
    return true;
}
inline std::string Http::header(const char* name) {
    lx::Xfer* x = (lx::Xfer*)c_;
    if (!x) return std::string();
    for (auto& h : x->headers) if (strcasecmp(h.first.c_str(), name) == 0) return h.second;
    return std::string();
}
inline bool Http::date(int64_t& t) {
    std::string d = header("Date");
    if (d.empty()) return false;
    const lx::Curl& k = lx::curl();
    if (!k.h) return false;
    time_t v = k.getdate(d.c_str(), nullptr);
    if (v < 0) return false;
    t = (int64_t)v;
    return true;
}
inline bool Http::read(void* p, size_t n, size_t& got) {
    got = 0;
    lx::Xfer* x = (lx::Xfer*)c_;
    if (!x || !r_.load()) return false;
    while (got < n) {
        if (x->body.empty()) {
            if (x->done) return x->result == CURLE_OK;
            if (x->paused) { x->paused = false; x->k->pause(x->e, CURLPAUSE_CONT); }
            lx::pump(x, [](lx::Xfer* t) { return !t->body.empty(); });
            if (x->body.empty() && x->done) return x->result == CURLE_OK;
            continue;
        }
        size_t k = std::min(n - got, x->body.size());
        memcpy((char*)p + got, x->body.data(), k);
        x->body.erase(0, k);
        got += k;
    }
    return true;
}
inline void Http::cancel() {   // from another thread: the transfer's progress call sees the flag, the wait is woken
    lx::Xfer* x = (lx::Xfer*)r_.exchange(nullptr);
    if (x) { x->stop = true; if (x->m) x->k->multi_wakeup(x->m); }
}
inline void Http::close() {
    r_.exchange(nullptr);
    lx::Xfer* x = (lx::Xfer*)c_;
    if (x) {
        if (x->m && x->e) x->k->multi_remove(x->m, x->e);
        if (x->e) x->k->easy_cleanup(x->e);
        if (x->m) x->k->multi_cleanup(x->m);
        if (x->hs) x->k->slist_free(x->hs);
        delete x;
    }
    c_ = s_ = nullptr;
}

}   // namespace dnos
