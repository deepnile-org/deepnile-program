// os_mac.inc: os.h's calls on macOS (docs/program-spec.md 74, plan 10b's M2). Objective-C++: built with
// clang++ -x objective-c++ -fobjc-arc and -DDN_KEYCHAIN (build-mac.sh). os_posix.inc holds what Linux shares; this file
// holds Apple's own: CommonCrypto, Security.framework (signatures, the Keychain), NSURLSession, IOKit, CoreGraphics,
// Metal, Network.framework, ServiceManagement. Written on 28 Nov while the Mac was away: built and tested on it later.
#ifndef DN_KEYCHAIN
#error "os_mac.inc is built with -DDN_KEYCHAIN (program-spec 74): mt-id.h must read the 'K' form it writes"
#endif
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <ServiceManagement/ServiceManagement.h>
#import <SystemConfiguration/SystemConfiguration.h>   // the Computer Name (92.2, P83)
#include <CommonCrypto/CommonDigest.h>
#include <CoreGraphics/CoreGraphics.h>
#include <IOKit/ps/IOPSKeys.h>
#include <IOKit/ps/IOPowerSources.h>
#include <Network/Network.h>
#include <Security/Security.h>
#include <mach/mach.h>
#include <mach-o/dyld.h>
#include <sys/sysctl.h>
#include <condition_variable>
#include "../mt-block/mt-id.h"   // the network's key forms and its 'K' reader (link-security-spec 9e; E.9)
#include "der.h"
#include "os_posix.inc"

namespace dnos {

namespace mac {
inline std::string sysctl_text(const char* name) {
    size_t n = 0;
    if (::sysctlbyname(name, nullptr, &n, nullptr, 0) != 0 || n == 0) return "";
    std::string s(n, '\0');
    if (::sysctlbyname(name, &s[0], &n, nullptr, 0) != 0) return "";
    while (!s.empty() && s.back() == '\0') s.pop_back();
    return s;
}
template <class T> inline bool sysctl_num(const char* name, T& v) { size_t n = sizeof v; return ::sysctlbyname(name, &v, &n, nullptr, 0) == 0 && n == sizeof v; }
inline std::string cf_text(CFStringRef s) {
    if (!s) return "";
    char b[1024];
    return CFStringGetCString(s, b, sizeof b, kCFStringEncodingUTF8) ? std::string(b) : std::string();
}
inline std::string hexs(const unsigned char* p, size_t n) {
    static const char* x = "0123456789abcdef"; std::string s;
    for (size_t i = 0; i < n; i++) { s += x[p[i] >> 4]; s += x[p[i] & 15]; }
    return s;
}
}   // namespace mac

// ---- hashes: CommonCrypto's SHA-256 (the context in h_; alg_ unused)
inline Hash::Hash() { CC_SHA256_CTX* c = new CC_SHA256_CTX; CC_SHA256_Init(c); h_ = c; }
inline Hash::~Hash() { delete (CC_SHA256_CTX*)h_; }
inline void Hash::add(const void* p, size_t n) {
    const unsigned char* b = (const unsigned char*)p;
    while (h_ && n) { CC_LONG k = (CC_LONG)std::min<size_t>(n, 1u << 30); CC_SHA256_Update((CC_SHA256_CTX*)h_, b, k); b += k; n -= k; }
}
inline std::string Hash::raw() {
    unsigned char o[32] = {};
    if (h_) { CC_SHA256_Final(o, (CC_SHA256_CTX*)h_); delete (CC_SHA256_CTX*)h_; h_ = nullptr; }
    return std::string((const char*)o, 32);
}
inline std::string Hash::hex() { std::string r = raw(); return mac::hexs((const unsigned char*)r.data(), r.size()); }

inline void sys_libs(std::string& crypto, std::string& net) { crypto.clear(); net.clear(); }   // os.h (100): linked, never missing
// ---- signatures (tuf.h): the PEM's key read by der.h, then Security.framework (74)
inline bool verify_pubkey(const std::string& keytype, const std::string& scheme, const std::string& pem, const std::string& msg, const std::string& sig) {
    const bool ecdsa = keytype == "ecdsa";
    SecKeyAlgorithm alg = nullptr; int bits = 0;
    if (ecdsa && scheme == "ecdsa-sha2-nistp256") { alg = kSecKeyAlgorithmECDSASignatureMessageX962SHA256; bits = 256; }
    else if (ecdsa && scheme == "ecdsa-sha2-nistp384") { alg = kSecKeyAlgorithmECDSASignatureMessageX962SHA384; bits = 384; }
    else if (keytype == "rsa" && scheme == "rsassa-pss-sha256") alg = kSecKeyAlgorithmRSASignatureMessagePSSSHA256;
    else if (keytype == "rsa" && scheme == "rsassa-pss-sha384") alg = kSecKeyAlgorithmRSASignatureMessagePSSSHA384;
    else if (keytype == "rsa" && scheme == "rsassa-pss-sha512") alg = kSecKeyAlgorithmRSASignatureMessagePSSSHA512;
    else return false;
    if (pem.size() > 8192) return false;
    std::string der; dnder::Spki k;
    if (!dnder::pem_body(pem, der) || !dnder::spki(der, k)) return false;
    if (ecdsa ? dnder::ec_bits(k) != bits : dnder::rsa_bits(k) < 2048) return false;   // the scheme's curve; RSA of 2048 bits or more
    CFDataRef kd = CFDataCreate(nullptr, (const UInt8*)k.key.data(), (CFIndex)k.key.size());
    const void* keys[] = {kSecAttrKeyType, kSecAttrKeyClass};
    const void* vals[] = {ecdsa ? kSecAttrKeyTypeECSECPrimeRandom : kSecAttrKeyTypeRSA, kSecAttrKeyClassPublic};
    CFDictionaryRef at = CFDictionaryCreate(nullptr, keys, vals, 2, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFErrorRef err = nullptr;
    SecKeyRef key = kd && at ? SecKeyCreateWithData(kd, at, &err) : nullptr;
    if (err) { CFRelease(err); err = nullptr; }
    bool good = false;
    if (key) {
        CFDataRef m = CFDataCreate(nullptr, (const UInt8*)msg.data(), (CFIndex)msg.size());
        CFDataRef s = CFDataCreate(nullptr, (const UInt8*)sig.data(), (CFIndex)sig.size());
        good = m && s && SecKeyVerifySignature(key, alg, m, s, &err);
        if (err) CFRelease(err);
        if (m) CFRelease(m);
        if (s) CFRelease(s);
        CFRelease(key);
    }
    if (at) CFRelease(at);
    if (kd) CFRelease(kd);
    return good;
}

// ---- keys at rest: the Keychain's 'K' (E.9's Mac half; link-security-spec 9e; 74). The item's access list names this
// engine and mt-node, mt-block and mt-card beside it; read back by mt-id.h's own reader before the bytes are given
namespace mac {
inline CFDictionaryRef item_query(CFStringRef account) {
    const void* keys[] = {kSecClass, kSecAttrService, kSecAttrAccount};
    const void* vals[] = {kSecClassGenericPassword, CFSTR("org.deepnile.key"), account};
    return CFDictionaryCreate(nullptr, keys, vals, 3, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
}
}   // namespace mac
inline Path self_path();
inline Seal seal_key(const unsigned char seed[32], const char* label, std::string& bytes, std::string* note) {
    bytes.clear(); if (note) note->clear();
    auto plain = [&] { bytes = mac::hexs(seed, 32) + "\n"; return Seal::PLAIN; };
    const char* tk = std::getenv("DN_TEST_KEYS");
    if (tk && !strcmp(tk, "file")) return plain();   // the suites' switch (as Linux's); no release sets it (P-I14)
    unsigned char r[16];
    if (!random(r, 16)) return Seal::REFUSED;
    const std::string id = mac::hexs(r, 16);
    CFMutableArrayRef apps = CFArrayCreateMutable(nullptr, 0, &kCFTypeArrayCallBacks);
    const Path self = self_path(), dir = parent(self);
    for (const char* n : {"", "mt-node", "mt-block", "mt-card"}) {
        Path p = *n ? join(dir, Path(n)) : self;
        if (!exists(p)) continue;
        SecTrustedApplicationRef a = nullptr;
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        if (SecTrustedApplicationCreateFromPath(p.c_str(), &a) == errSecSuccess && a) { CFArrayAppendValue(apps, a); CFRelease(a); }
#pragma clang diagnostic pop
    }
    CFStringRef lab = CFStringCreateWithCString(nullptr, label && *label ? label : "DeepNile key", kCFStringEncodingUTF8);
    SecAccessRef acc = nullptr;
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    OSStatus st = SecAccessCreate(lab, apps, &acc);
#pragma clang diagnostic pop
    CFRelease(apps);
    if (st != errSecSuccess || !acc) { CFRelease(lab); return Seal::REFUSED; }
    std::string h = mac::hexs(seed, 32);
    CFStringRef account = CFStringCreateWithCString(nullptr, id.c_str(), kCFStringEncodingUTF8);
    CFDataRef data = CFDataCreate(nullptr, (const UInt8*)h.data(), (CFIndex)h.size());
    wipe(&h[0], h.size());
    const void* keys[] = {kSecClass, kSecAttrService, kSecAttrAccount, kSecValueData, kSecAttrLabel, kSecAttrAccess};
    const void* vals[] = {kSecClassGenericPassword, CFSTR("org.deepnile.key"), account, data, lab, acc};
    CFDictionaryRef add = CFDictionaryCreate(nullptr, keys, vals, 6, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    st = SecItemAdd(add, nullptr);
    CFRelease(add); CFRelease(data); CFRelease(lab); CFRelease(acc);   // (CoreFoundation does not wipe the data's bytes: 9e)
    if (st == errSecNoSuchKeychain || st == errSecNotAvailable || st == errSecInteractionNotAllowed) { CFRelease(account); return plain(); }
    if (st != errSecSuccess) { CFRelease(account); return Seal::REFUSED; }   // the owner said no, or the keychain refused
    std::string t; int status = 0; uint8_t back[32] = {0};
    const int k = mtid::kc_find(id, t, status);
    const bool same = k == 0 && mtid::unhex(t, back, 32) && crypto_verify32(back, seed) == 0;   // SEC-I5
    if (!t.empty()) wipe(&t[0], t.size());
    wipe(back, sizeof back);
    if (!same) { CFDictionaryRef q = mac::item_query(account); SecItemDelete(q); CFRelease(q); CFRelease(account); return Seal::REFUSED; }
    CFRelease(account);
    bytes = "DNK1K" + id + "\n";
    return Seal::SEALED;
}

// ---- the system's readings (step 5)
inline Power power() {   // IOKit: the source the computer runs from, and a battery's percent
    Power p;
    CFTypeRef info = IOPSCopyPowerSourcesInfo();
    if (!info) return p;
    CFStringRef from = IOPSGetProvidingPowerSourceType(info);
    if (from) { p.known = true; p.on_battery = CFStringCompare(from, CFSTR(kIOPMBatteryPowerKey), 0) == kCFCompareEqualTo; }
    CFArrayRef list = IOPSCopyPowerSourcesList(info);
    for (CFIndex i = 0; list && i < CFArrayGetCount(list); i++) {
        CFDictionaryRef d = IOPSGetPowerSourceDescription(info, CFArrayGetValueAtIndex(list, i));
        if (!d) continue;
        CFStringRef type = (CFStringRef)CFDictionaryGetValue(d, CFSTR(kIOPSTypeKey));
        if (!type || CFStringCompare(type, CFSTR(kIOPSInternalBatteryType), 0) != kCFCompareEqualTo) continue;
        CFNumberRef cur = (CFNumberRef)CFDictionaryGetValue(d, CFSTR(kIOPSCurrentCapacityKey));
        CFNumberRef max = (CFNumberRef)CFDictionaryGetValue(d, CFSTR(kIOPSMaxCapacityKey));
        int c = 0, m = 0;
        if (cur && max && CFNumberGetValue(cur, kCFNumberIntType, &c) && CFNumberGetValue(max, kCFNumberIntType, &m) && m > 0) p.battery_pct = c * 100 / m;
    }
    if (list) CFRelease(list);
    CFRelease(info);
    return p;
}
inline bool idle_seconds(double& s) {   // the window server's last input; unknown with no window server (74)
    double v = CGEventSourceSecondsSinceLastEventType(kCGEventSourceStateCombinedSessionState, (CGEventType)~0u);
    if (!(v >= 0) || v > 1e9) return false;
    s = v; return true;
}
inline bool full_screen(bool& on) {   // another program's window at layer 0 covering a whole display; Focus is not readable
    CGDirectDisplayID ds[16]; uint32_t n = 0;
    if (CGGetActiveDisplayList(16, ds, &n) != kCGErrorSuccess || n == 0) return false;
    CFArrayRef ws = CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID);
    if (!ws) return false;
    on = false;
    const int self = (int)::getpid();
    for (CFIndex i = 0; i < CFArrayGetCount(ws) && !on; i++) {
        CFDictionaryRef w = (CFDictionaryRef)CFArrayGetValueAtIndex(ws, i);
        int layer = -1, owner = -1; CGRect b;
        CFNumberRef ln = (CFNumberRef)CFDictionaryGetValue(w, kCGWindowLayer), on_ = (CFNumberRef)CFDictionaryGetValue(w, kCGWindowOwnerPID);
        CFDictionaryRef bd = (CFDictionaryRef)CFDictionaryGetValue(w, kCGWindowBounds);
        if (!ln || !on_ || !bd || !CFNumberGetValue(ln, kCFNumberIntType, &layer) || !CFNumberGetValue(on_, kCFNumberIntType, &owner) ||
            !CGRectMakeWithDictionaryRepresentation(bd, &b) || layer != 0 || owner == self) continue;
        for (uint32_t k = 0; k < n && !on; k++) on = CGRectEqualToRect(b, CGDisplayBounds(ds[k]));
    }
    CFRelease(ws);
    return true;
}
inline Memory memory() {   // hw.memsize; the free as Activity Monitor's available: free, inactive, purgeable, speculative
    Memory m; uint64_t total = 0;
    if (mac::sysctl_num("hw.memsize", total)) m.total = total;
    vm_statistics64_data_t v; mach_msg_type_number_t c = HOST_VM_INFO64_COUNT; vm_size_t page = 0;
    if (host_statistics64(mach_host_self(), HOST_VM_INFO64, (host_info64_t)&v, &c) == KERN_SUCCESS && host_page_size(mach_host_self(), &page) == KERN_SUCCESS)
        m.free = ((uint64_t)v.free_count + v.inactive_count + v.purgeable_count + v.speculative_count) * (uint64_t)page;
    return m;
}
// section 66 (PW-E1): vm_statistics64's swapouts (the pages written to swap since the start) between two calls, a
// second; the first call says 0; -1 when the system gave none
inline double pages_out_per_s() {
    static uint64_t last = 0; static std::chrono::steady_clock::time_point at; static bool have = false;
    vm_statistics64_data_t v; mach_msg_type_number_t c = HOST_VM_INFO64_COUNT;
    if (host_statistics64(mach_host_self(), HOST_VM_INFO64, (host_info64_t)&v, &c) != KERN_SUCCESS) return -1;
    uint64_t n = v.swapouts;
    auto now = std::chrono::steady_clock::now();
    double r = 0;
    if (have) { double s = std::chrono::duration<double>(now - at).count(); if (s > 0 && n >= last) r = (double)(n - last) / s; }
    last = n; at = now; have = true;
    return r;
}
inline OsVersion os_version() {   // kern.osproductversion: "26.6" or "26.6.1"
    OsVersion o; std::string v = mac::sysctl_text("kern.osproductversion");
    sscanf(v.c_str(), "%u.%u.%u", &o.major, &o.minor, &o.build);
    return o;
}
inline std::string os_text() {    // "macOS 26.6 (25G72)"
    std::string v = mac::sysctl_text("kern.osproductversion"), b = mac::sysctl_text("kern.osversion");
    return "macOS " + (v.empty() ? std::string("(unknown)") : v) + (b.empty() ? std::string() : " (" + b + ")");
}
inline const char* system_id() { return "macos"; }
inline std::string os_report() { OsVersion v = os_version(); return "macos " + std::to_string(v.major) + "." + std::to_string(v.minor) + "." + std::to_string(v.build); }
inline std::string computer_name() {   // 92.2: System Settings' Sharing, its Computer Name
    CFStringRef s = SCDynamicStoreCopyComputerName(nullptr, nullptr);
    if (!s) return std::string();
    std::string o = mac::cf_text(s);
    CFRelease(s);
    return o;
}
inline std::string system_name() { OsVersion v = os_version(); return "macOS " + std::to_string(v.major) + (v.minor ? "." + std::to_string(v.minor) : std::string()); }
inline std::string arch() {       // Intel Macs are not served (decision 169): the build is arm64 alone (74)
    int tr = 0;
    if (mac::sysctl_num("sysctl.proc_translated", tr) && tr == 1) return "arm64";   // under Rosetta: still an Apple chip
    struct utsname u;
    return ::uname(&u) == 0 && strcmp(u.machine, "arm64") == 0 ? "arm64" : "x64";
}
inline std::string processor() { return mac::sysctl_text("machdep.cpu.brand_string"); }
inline unsigned logical_processors() { int n = 0; return mac::sysctl_num("hw.logicalcpu", n) && n > 0 ? (unsigned)n : 0; }
inline std::string internet() {   // Network.framework's path monitor: its first answer waited for at most a second
    static std::atomic<int> state{-1};
    static nw_path_monitor_t keep;    // kept for the engine's life
    static std::once_flag f;
    std::call_once(f, [] {
        keep = nw_path_monitor_create();
        nw_path_monitor_set_queue(keep, dispatch_queue_create("org.deepnile.engine.net", DISPATCH_QUEUE_SERIAL));
        nw_path_monitor_set_update_handler(keep, ^(nw_path_t p) {
            nw_path_status_t s = nw_path_get_status(p);
            state = s == nw_path_status_satisfied ? 1 : s == nw_path_status_unsatisfied ? 0 : 2;
        });
        nw_path_monitor_start(keep);
    });
    for (int i = 0; i < 20 && state.load() < 0; i++) std::this_thread::sleep_for(std::chrono::milliseconds(50));
    int s = state.load();
    return s == 1 ? "yes" : s == 0 ? "no" : "unknown";
}
// the cards: Metal's devices, the system's default first. own_bytes: the device's working-set budget; the free: that
// budget less what is allocated on it, and on a shared memory never more than the memory's free (74, MAC-I3)
inline std::vector<Card> cards() {
    std::vector<Card> out;
    @autoreleasepool {
        id<MTLDevice> first = MTLCreateSystemDefaultDevice();
        NSArray<id<MTLDevice>>* all = MTLCopyAllDevices();
        NSMutableArray<id<MTLDevice>>* order = [NSMutableArray array];
        if (first) [order addObject:first];
        for (id<MTLDevice> d in all) if (d.registryID != first.registryID) [order addObject:d];
        const std::string ver = mac::sysctl_text("kern.osproductversion");
        for (id<MTLDevice> d in order) {
            Card c;
            c.name = d.name ? std::string(d.name.UTF8String) : std::string("Apple GPU");
            c.driver = "Metal (macOS " + ver + ")";
            uint64_t budget = d.recommendedMaxWorkingSetSize, used = (uint64_t)d.currentAllocatedSize;
            c.own_bytes = budget;
            c.free_known = budget > 0;
            c.free_bytes = budget > used ? budget - used : 0;
            c.unified = d.hasUnifiedMemory;
            if (c.unified) c.free_bytes = std::min<uint64_t>(c.free_bytes, memory().free);
            out.push_back(c);
        }
    }
    return out;
}
inline bool cards_read() { return true; }
inline Path self_path() {
    uint32_t n = 0; _NSGetExecutablePath(nullptr, &n);
    std::string b(n, '\0');
    if (_NSGetExecutablePath(&b[0], &n) != 0) return Path();
    b.resize(strlen(b.c_str()));
    char r[PATH_MAX];
    return ::realpath(b.c_str(), r) ? Path(r) : Path(b);
}
inline Path frame_name() { return "DeepNile"; }   // DeepNile.app/Contents/MacOS/: the frame beside the engine (M3)
inline Path release_files(const Path& bin) {      // 74: Contents/MacOS holds programs only; the data is in Resources
    const std::string tail = "/Contents/MacOS";
    if (bin.size() > tail.size() && bin.compare(bin.size() - tail.size(), tail.size(), tail) == 0) return bin.substr(0, bin.size() - 6) + "/Resources";
    return bin;
}
inline Path data_root() { Path h = home(); return h.empty() ? Path() : h + "/Library/Application Support"; }

// ---- the start at sign-in: a launch agent; the system's own switch is Login Items' "Allow in the Background" (74)
namespace mac {
inline Path agent_plist(const std::string& entry) { return home() + "/Library/LaunchAgents/" + entry + ".plist"; }
inline std::string xml_untext(const std::string& s) {   // a plist's <string> read back (P82c): its five entities
    std::string o;
    for (size_t i = 0; i < s.size(); i++) {
        if (s[i] == '&') {
            static const char* const E[][2] = {{"&amp;", "&"}, {"&lt;", "<"}, {"&gt;", ">"}, {"&quot;", "\""}, {"&apos;", "'"}};
            bool hit = false;
            for (auto& e : E) if (s.compare(i, strlen(e[0]), e[0]) == 0) { o += e[1]; i += strlen(e[0]) - 1; hit = true; break; }
            if (hit) continue;
        }
        o += s[i];
    }
    return o;
}
inline Path resolved(const Path& p) {   // its folder through realpath (macOS's /var is /private/var), its name kept (P82d)
    const size_t k = p.rfind('/');
    if (p.empty() || p[0] != '/' || k == std::string::npos) return p;
    char r[PATH_MAX];
    const std::string dir = k == 0 ? "/" : p.substr(0, k);
    return ::realpath(dir.c_str(), r) ? std::string(r) + (std::string(r) == "/" ? "" : "/") + p.substr(k + 1) : p;
}
inline bool plist_names(const std::string& t, const Path& program) {   // a <string> of the plist is the program (74)
    const Path want = resolved(program);
    for (size_t k = t.find("<string>"); k != std::string::npos; k = t.find("<string>", k + 8)) {
        const size_t e = t.find("</string>", k + 8);
        if (e == std::string::npos) break;
        const std::string v = xml_untext(t.substr(k + 8, e - k - 8));
        if (v == program || (!v.empty() && v[0] == '/' && resolved(v) == want)) return true;
    }
    return false;
}
inline bool plist_disabled(const std::string& t) {
    size_t k = t.find("<key>Disabled</key>");
    if (k == std::string::npos) return false;
    size_t v = t.find_first_not_of(" \t\r\n", k + 19);
    return v != std::string::npos && t.compare(v, 7, "<true/>") == 0;
}
}   // namespace mac
inline std::vector<std::string> autostart_entries(const Path& program) {
    std::vector<std::string> out; std::string t;
    if (read_file(mac::agent_plist("org.deepnile.app"), t, 1 << 16) && mac::plist_names(t, program)) out.push_back("org.deepnile.app");
    return out;
}
inline bool autostart_on(const std::string& entry) {
    std::string t; const Path p = mac::agent_plist(entry);
    if (!read_file(p, t, 1 << 16)) return true;
    if (mac::plist_disabled(t)) return false;
    if (@available(macOS 13.0, *)) {   // the owner's own switch in System Settings: off is "requires approval"
        SMAppServiceStatus s = [SMAppService statusForLegacyURL:[NSURL fileURLWithPath:[NSString stringWithUTF8String:p.c_str()]]];
        return s != SMAppServiceStatusRequiresApproval;
    }
    return true;
}
inline bool autostart_set(const std::string& entry, bool on) {   // the plist's Disabled; the owner's switch stays his
    const Path p = mac::agent_plist(entry); std::string t;
    if (!read_file(p, t, 1 << 16)) return false;
    size_t k;
    while ((k = t.find("<key>Disabled</key>")) != std::string::npos) {   // the key and its value taken out
        size_t v = t.find_first_not_of(" \t\r\n", k + 19), e = t.find("/>", v);
        if (v == std::string::npos || e == std::string::npos) return false;
        size_t ls = t.rfind('\n', k); ls = ls == std::string::npos ? k : ls + 1;
        size_t le = t.find('\n', e); le = le == std::string::npos ? e + 2 : le + 1;
        t.erase(ls, le - ls);
    }
    if (!on) {
        size_t d = t.rfind("</dict>");
        if (d == std::string::npos) return false;
        t.insert(d, "\t<key>Disabled</key>\n\t<true/>\n");
    }
    return write_whole(p, t);
}
inline bool release_form(std::string& dir, std::string& ext) {   // program-spec 93.1 (P85): the disk image, Apple chips only
#if defined(__aarch64__) || defined(__arm64__)
    dir = "macos/"; ext = "-arm64.dmg"; return true;
#else
    dir.clear(); ext.clear(); return false;                      // Intel Macs are not served (decision 169)
#endif
}
// section 97 (P89): the install check's calls on the Mac (os.h)
inline const char* bin_form() {
#if defined(__aarch64__) || defined(__arm64__)
    return "macos-arm64";
#else
    return "";                                                   // Intel Macs are not served (decision 169)
#endif
}
inline bool file_stamp(const Path& p, uint64_t& size, std::string& time, std::string& id) {
    struct stat s;
    if (::stat(p.c_str(), &s) != 0 || !S_ISREG(s.st_mode)) return false;
    size = (uint64_t)s.st_size;
    char b[64];
    snprintf(b, sizeof b, "%lld.%09ld", (long long)s.st_mtimespec.tv_sec, (long)s.st_mtimespec.tv_nsec); time = b;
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
inline bool forget_sealed(const Path& keys_dir, std::string& said) {   // 90.5 (P82c): each DNK1K file's item deleted by its id, then asked for
    int cleared = 0, kept = 0;
    std::string why;
    for (auto& e : list_dir(keys_dir)) {
        std::string raw;
        if (e.dir || !read_file(keys_dir + "/" + e.name, raw, 4096) || raw.compare(0, 5, "DNK1K") != 0) continue;
        const std::string id = mtid::keyring_form_id(raw);
        if (id.empty()) { kept++; why = "a damaged Keychain file"; continue; }
        CFStringRef account = CFStringCreateWithCString(nullptr, id.c_str(), kCFStringEncodingUTF8);
        CFDictionaryRef q = mac::item_query(account);
        const OSStatus st = SecItemDelete(q);
        CFRelease(q); CFRelease(account);
        std::string t; int status = 0;
        const int k = mtid::kc_find(id, t, status);   // gone: errSecItemNotFound (4)
        if (!t.empty()) wipe(&t[0], t.size());
        if (k == 4) cleared++;
        else { kept++; why = "its item still answers (" + std::to_string(k) + ", the delete said " + std::to_string((int)st) + ")"; }
    }
    said = std::to_string(cleared) + " Keychain item" + (cleared == 1 ? "" : "s") + " cleared" + (kept ? "; " + std::to_string(kept) + " not (" + why + ")" : "");
    return kept == 0;
}
inline void os_selftest(void (*)(bool, const char*)) {}

// ---- http (step 2): NSURLSession, an ephemeral session a request, its delegate on a queue of its own (74)
namespace mac {
struct Xfer {
    std::mutex mu; std::condition_variable cv;
    std::string body;
    std::vector<std::pair<std::string, std::string>> headers;
    int status = 0;
    bool head = false, done = false, failed = false, suspended = false, follow = false, https = false;
    int redirects = 0;
    std::atomic<bool> stop{false};
    NSURLSession* session = nil;
    NSURLSessionDataTask* task = nil;
    static const size_t CAP = 4u << 20;
};
}   // namespace mac
}   // namespace dnos

@interface DNHttpDelegate : NSObject <NSURLSessionDataDelegate>
@property (nonatomic, assign) dnos::mac::Xfer* x;
@end
@implementation DNHttpDelegate
- (void)URLSession:(NSURLSession*)s dataTask:(NSURLSessionDataTask*)t didReceiveResponse:(NSURLResponse*)r completionHandler:(void (^)(NSURLSessionResponseDisposition))done {
    dnos::mac::Xfer* x = self.x;
    {
        std::lock_guard<std::mutex> g(x->mu);
        if ([r isKindOfClass:[NSHTTPURLResponse class]]) {
            NSHTTPURLResponse* h = (NSHTTPURLResponse*)r;
            x->status = (int)h.statusCode;
            x->headers.clear();
            [h.allHeaderFields enumerateKeysAndObjectsUsingBlock:^(id k, id v, BOOL*) {
                if ([k isKindOfClass:[NSString class]] && [v isKindOfClass:[NSString class]]) x->headers.emplace_back([(NSString*)k UTF8String], [(NSString*)v UTF8String]);
            }];
        }
        x->head = true;
    }
    x->cv.notify_all();
    done(NSURLSessionResponseAllow);
}
- (void)URLSession:(NSURLSession*)s dataTask:(NSURLSessionDataTask*)t didReceiveData:(NSData*)d {
    dnos::mac::Xfer* x = self.x;
    {
        std::lock_guard<std::mutex> g(x->mu);
        [d enumerateByteRangesUsingBlock:^(const void* b, NSRange r, BOOL*) { x->body.append((const char*)b, r.length); }];
        if (x->body.size() >= dnos::mac::Xfer::CAP && !x->suspended) { x->suspended = true; [t suspend]; }   // read() resumes it
    }
    x->cv.notify_all();
}
- (void)URLSession:(NSURLSession*)s task:(NSURLSessionTask*)t willPerformHTTPRedirection:(NSHTTPURLResponse*)r newRequest:(NSURLRequest*)next completionHandler:(void (^)(NSURLRequest*))done {
    dnos::mac::Xfer* x = self.x;
    if (!x->follow) { done(nil); return; }   // the redirect is the answer (the callers that follow by hand)
    bool down = x->https && ![[next.URL.scheme lowercaseString] isEqualToString:@"https"];
    if (down || ++x->redirects > 10) { [t cancel]; done(nil); return; }   // never from https to http; at most 10
    done(next);
}
- (void)URLSession:(NSURLSession*)s task:(NSURLSessionTask*)t didCompleteWithError:(NSError*)e {
    dnos::mac::Xfer* x = self.x;
    std::lock_guard<std::mutex> g(x->mu);   // woken under the lock: once close() holds it, this call touches x no more
    x->done = true; x->failed = e != nil;
    x->cv.notify_all();
}
@end

namespace dnos {
inline bool Http::send(const char* method, const std::string& url, const std::string& headers, const std::string& body,
                       const Limits& lim, bool follow, const char* agent) {
    close(); status_ = 0;
    UrlParts u;
    if (!url_parts(url, u)) return false;
    mac::Xfer* x = new mac::Xfer();
    c_ = x;
    x->follow = follow; x->https = u.https;
    @autoreleasepool {
        NSURL* nu = [NSURL URLWithString:[NSString stringWithUTF8String:url.c_str()]];
        if (!nu) return false;
        NSMutableURLRequest* rq = [NSMutableURLRequest requestWithURL:nu];
        rq.HTTPMethod = [NSString stringWithUTF8String:method];
        [rq setValue:[NSString stringWithUTF8String:agent] forHTTPHeaderField:@"User-Agent"];
        size_t a = 0;   // "Name: value\r\n" lines, as WinHTTP takes them
        while (a < headers.size()) {
            size_t z = headers.find("\r\n", a);
            std::string l = headers.substr(a, z == std::string::npos ? std::string::npos : z - a);
            size_t c = l.find(':');
            if (c != std::string::npos) {
                size_t v = l.find_first_not_of(" \t", c + 1);
                [rq setValue:[NSString stringWithUTF8String:(v == std::string::npos ? std::string() : l.substr(v)).c_str()]
                    forHTTPHeaderField:[NSString stringWithUTF8String:l.substr(0, c).c_str()]];
            }
            if (z == std::string::npos) break;
            a = z + 2;
        }
        if (!body.empty()) rq.HTTPBody = [NSData dataWithBytes:body.data() length:body.size()];
        NSURLSessionConfiguration* cf = [NSURLSessionConfiguration ephemeralSessionConfiguration];
        cf.timeoutIntervalForRequest = std::max(1, lim.io_ms) / 1000.0;   // the wait between two pieces (42.1's rule 1)
        cf.HTTPCookieStorage = nil; cf.HTTPShouldSetCookies = NO; cf.URLCache = nil; cf.URLCredentialStorage = nil;
        cf.requestCachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
        DNHttpDelegate* d = [DNHttpDelegate new]; d.x = x;
        NSOperationQueue* q = [NSOperationQueue new]; q.maxConcurrentOperationCount = 1;
        x->session = [NSURLSession sessionWithConfiguration:cf delegate:d delegateQueue:q];
        x->task = [x->session dataTaskWithRequest:rq];
        r_ = x;
        [x->task resume];
    }
    // the answer's head within the resolve, the connect and one wait (the three limits of 42.1's rule 1), or none
    std::unique_lock<std::mutex> g(x->mu);
    auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(lim.resolve_ms + lim.connect_ms + lim.io_ms);
    while (!x->head && !x->done && !x->stop.load())
        if (x->cv.wait_until(g, until) == std::cv_status::timeout) break;
    if (!x->head || x->stop.load()) { g.unlock(); [x->task cancel]; return false; }
    status_ = x->status;
    return status_ > 0;
}
inline std::string Http::header(const char* name) {
    mac::Xfer* x = (mac::Xfer*)c_;
    if (!x) return std::string();
    std::lock_guard<std::mutex> g(x->mu);
    for (auto& h : x->headers) if (strcasecmp(h.first.c_str(), name) == 0) return h.second;
    return std::string();
}
inline bool Http::date(int64_t& t) {   // IMF-fixdate: "Sun, 06 Nov 1994 08:49:37 GMT"
    std::string d = header("Date");
    struct tm tm{};
    const char* e = d.empty() ? nullptr : ::strptime(d.c_str(), "%a, %d %b %Y %H:%M:%S GMT", &tm);
    if (!e) return false;
    time_t v = ::timegm(&tm);
    if (v < 0) return false;
    t = (int64_t)v;
    return true;
}
inline bool Http::read(void* p, size_t n, size_t& got) {
    got = 0;
    mac::Xfer* x = (mac::Xfer*)c_;
    if (!x || !r_.load()) return false;
    std::unique_lock<std::mutex> g(x->mu);
    while (got < n) {
        if (x->body.empty()) {
            if (x->done) return !x->failed;
            if (x->suspended) { x->suspended = false; [x->task resume]; }
            x->cv.wait(g, [&] { return !x->body.empty() || x->done || x->stop.load(); });
            if (x->stop.load()) return false;
            continue;
        }
        size_t k = std::min(n - got, x->body.size());
        memcpy((char*)p + got, x->body.data(), k);
        x->body.erase(0, k);
        got += k;
        if (x->suspended && x->body.size() < mac::Xfer::CAP) { x->suspended = false; [x->task resume]; }
    }
    return true;
}
inline void Http::cancel() {   // from another thread: the task cancelled, every wait woken
    mac::Xfer* x = (mac::Xfer*)r_.exchange(nullptr);
    if (!x) return;
    x->stop = true;
    [x->task cancel];
    x->cv.notify_all();
}
inline void Http::close() {
    r_.exchange(nullptr);
    mac::Xfer* x = (mac::Xfer*)c_;
    if (x) {
        [x->session invalidateAndCancel];   // the session lets its delegate go (it held it strongly)
        {   // the delegate's last call may still run on its queue: wait for the task's end, at most a second
            std::unique_lock<std::mutex> g(x->mu);
            x->cv.wait_for(g, std::chrono::seconds(1), [&] { return x->done; });
        }
        x->task = nil; x->session = nil;
        delete x;
    }
    c_ = s_ = nullptr;
}

}   // namespace dnos
