// os_win.inc: os.h's calls on Windows (docs/program-spec.md 51). The only file of the core that names a Windows
// header for what os.h covers; included by os.h. Step 1a: the hashes and the random bytes, by CNG (bcrypt), as the
// engine, tuf.h, fetch.h and history.h each did before.
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>   // before windows.h, which would bring the old winsock otherwise
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
#include <dxgi1_4.h>
#include <netlistmgr.h>
#include <pdh.h>
#include <sddl.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <wincrypt.h>
#include <winhttp.h>
#include <fcntl.h>     // 99.5: _O_BINARY
#include <io.h>        // 99.5: _setmode
#include <algorithm>
#include <cstring>
#include <mutex>
#include <thread>
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "crypt32.lib")
#pragma comment(lib, "dxgi.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "pdh.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "shlwapi.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "ws2_32.lib")

namespace dnos {

inline Path from_utf8(const std::string& s) {
    if (s.empty()) return Path();
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    Path w(n, L'\0'); MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), &w[0], n); return w;
}
inline std::string to_utf8(const Path& w) {
    if (w.empty()) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    std::string s(n, '\0'); WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), &s[0], n, nullptr, nullptr); return s;
}

// ---- files (the CreateFileW, MoveFileExW and their kin that fetch.h, part.h, history.h and the engine used, moved)
inline bool File::open_read(const Path& p) {
    close();
    HANDLE f = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr);
    h_ = f == INVALID_HANDLE_VALUE ? nullptr : f; return ok();
}
inline bool File::open_write(const Path& p) {
    close();
    HANDLE f = CreateFileW(p.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    h_ = f == INVALID_HANDLE_VALUE ? nullptr : f; return ok();
}
inline bool File::open_update(const Path& p) {
    close();
    HANDLE f = CreateFileW(p.c_str(), GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ, nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    h_ = f == INVALID_HANDLE_VALUE ? nullptr : f; return ok();
}
inline bool File::open_new(const Path& p) {
    close();
    HANDLE f = CreateFileW(p.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    h_ = f == INVALID_HANDLE_VALUE ? nullptr : f; return ok();
}
inline bool File::open_existing(const Path& p) {
    close();
    HANDLE f = CreateFileW(p.c_str(), GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    h_ = f == INVALID_HANDLE_VALUE ? nullptr : f; return ok();
}
inline int64_t File::length() { LARGE_INTEGER s; return h_ && GetFileSizeEx((HANDLE)h_, &s) ? (int64_t)s.QuadPart : -1; }
inline bool File::seek(uint64_t at) { LARGE_INTEGER a; a.QuadPart = (LONGLONG)at; return h_ && SetFilePointerEx((HANDLE)h_, a, nullptr, FILE_BEGIN); }
inline bool File::read(void* p, size_t n, size_t& got) {
    got = 0;
    while (h_ && got < n) {
        DWORD k = 0, want = (DWORD)((n - got) > 0x40000000 ? 0x40000000 : (n - got));
        if (!ReadFile((HANDLE)h_, (char*)p + got, want, &k, nullptr)) return false;
        if (!k) break;
        got += k;
    }
    return h_ != nullptr;
}
inline bool File::write(const void* p, size_t n) {
    size_t put = 0;
    while (h_ && put < n) {
        DWORD k = 0, want = (DWORD)((n - put) > 0x40000000 ? 0x40000000 : (n - put));
        if (!WriteFile((HANDLE)h_, (const char*)p + put, want, &k, nullptr) || k != want) return false;
        put += k;
    }
    return h_ != nullptr;
}
inline bool File::truncate(uint64_t n) { return seek(n) && SetEndOfFile((HANDLE)h_); }
inline bool File::flush() { return h_ && FlushFileBuffers((HANDLE)h_); }
inline void File::close() { if (h_) CloseHandle((HANDLE)h_); h_ = nullptr; }

inline bool read_file(const Path& p, std::string& out, size_t cap) {
    File f; out.clear();
    if (!f.open_read(p)) return false;
    size_t got = 0; char buf[1 << 16];
    for (;;) {
        if (!f.read(buf, sizeof buf, got)) return false;
        if (!got) break;
        out.append(buf, got);
        if (out.size() > cap) { out.clear(); return false; }
    }
    return true;
}
// program-spec 52, part 2d: a rename with POSIX semantics (FileRenameInfoEx, Windows 10 1607 and later): the name moves even
// while a reader that shares deletion holds the old file (it keeps reading the old bytes). The struct is FILE_RENAME_INFO's
// layout with its Flags member, written out so that no SDK's _WIN32_WINNT decides whether it compiles.
inline bool rename_posix(const Path& from, const Path& to) {
    struct RenameInfo { DWORD flags; HANDLE root; DWORD len; WCHAR name[1]; };
    HANDLE h = CreateFileW(from.c_str(), DELETE | SYNCHRONIZE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    std::vector<unsigned char> buf(offsetof(RenameInfo, name) + (to.size() + 1) * sizeof(WCHAR), 0);
    RenameInfo* ri = (RenameInfo*)buf.data();
    ri->flags = 0x1 | 0x2;   // FILE_RENAME_FLAG_REPLACE_IF_EXISTS | FILE_RENAME_FLAG_POSIX_SEMANTICS
    ri->root = nullptr;
    ri->len = (DWORD)(to.size() * sizeof(WCHAR));
    memcpy(ri->name, to.c_str(), ri->len);
    BOOL ok = SetFileInformationByHandle(h, (FILE_INFO_BY_HANDLE_CLASS)22 /* FileRenameInfoEx */, ri, (DWORD)buf.size());
    CloseHandle(h);
    return ok != 0;
}
inline bool write_whole(const Path& p, const std::string& d) {
    Path tmp = p + DN_T(".tmp");
    File f;
    if (!f.open_write(tmp)) return false;
    bool ok = f.write(d.data(), d.size()) && f.flush();
    f.close();
    if (ok && !rename_posix(tmp, p)) {   // part 2d: refused (a reader that does not share deletion, or no such file system): MoveFileExW, again for 1 s
        ok = false;
        for (int i = 0; i < 21 && !ok; i++) {
            if (i) Sleep(50);
            ok = MoveFileExW(tmp.c_str(), p.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0;
            if (!ok) { DWORD e = GetLastError(); if (e != ERROR_ACCESS_DENIED && e != ERROR_SHARING_VIOLATION) break; }
        }
    }
    if (!ok) DeleteFileW(tmp.c_str());   // the old file stays whole, and no temporary is left (F07)
    return ok;
}
inline bool rename_over(const Path& from, const Path& to) { return MoveFileExW(from.c_str(), to.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0; }
inline bool remove(const Path& p) { return DeleteFileW(p.c_str()) != 0; }
inline bool remove_dir(const Path& p) { return RemoveDirectoryW(p.c_str()) != 0; }
inline void mkdirs(const Path& d) {
    for (size_t i = 3; i <= d.size(); i++) if (i == d.size() || d[i] == L'\\' || d[i] == L'/') CreateDirectoryW(d.substr(0, i).c_str(), nullptr);
}
inline bool exists(const Path& p) { return GetFileAttributesW(p.c_str()) != INVALID_FILE_ATTRIBUTES; }
inline int64_t size(const Path& p) {
    WIN32_FILE_ATTRIBUTE_DATA d;
    if (!GetFileAttributesExW(p.c_str(), GetFileExInfoStandard, &d)) return -1;
    return ((int64_t)d.nFileSizeHigh << 32) | d.nFileSizeLow;
}
inline Path parent(const Path& p) { size_t k = p.find_last_of(L"\\/"); return k == Path::npos ? Path(L".") : p.substr(0, k); }
inline uint64_t disk_free(const Path& path) {
    Path p = path;
    while (!exists(p) && p.size() > 3) p = parent(p);
    ULARGE_INTEGER a{}; GetDiskFreeSpaceExW(p.c_str(), &a, nullptr, nullptr);
    return a.QuadPart;
}
inline bool hard_link(const Path& target, const Path& link) { return CreateHardLinkW(link.c_str(), target.c_str(), nullptr) != 0; }
inline bool copy_file(const Path& from, const Path& to) { return CopyFileW(from.c_str(), to.c_str(), FALSE) != 0; }

inline Hash::Hash() {
    BCRYPT_ALG_HANDLE a = nullptr; BCRYPT_HASH_HANDLE h = nullptr;
    if (BCryptOpenAlgorithmProvider(&a, BCRYPT_SHA256_ALGORITHM, nullptr, 0) == 0 && a) BCryptCreateHash(a, &h, nullptr, 0, nullptr, 0, 0);
    alg_ = a; h_ = h;
}
inline Hash::~Hash() {
    if (h_) BCryptDestroyHash((BCRYPT_HASH_HANDLE)h_);
    if (alg_) BCryptCloseAlgorithmProvider((BCRYPT_ALG_HANDLE)alg_, 0);
}
inline void Hash::add(const void* p, size_t n) {
    const unsigned char* q = (const unsigned char*)p;
    while (h_ && n) {   // ULONG pieces: a buffer past 4 GB is hashed whole all the same
        ULONG k = (ULONG)(n > 0x40000000 ? 0x40000000 : n);
        BCryptHashData((BCRYPT_HASH_HANDLE)h_, (PUCHAR)q, k, 0);
        q += k; n -= k;
    }
}
inline std::string Hash::raw() {
    unsigned char o[32] = {};
    if (h_) { BCryptFinishHash((BCRYPT_HASH_HANDLE)h_, o, 32, 0); BCryptDestroyHash((BCRYPT_HASH_HANDLE)h_); h_ = nullptr; }
    return std::string((const char*)o, 32);
}
inline std::string Hash::hex() {
    static const char* x = "0123456789abcdef";
    std::string r = raw(), s;
    for (unsigned char c : r) { s += x[c >> 4]; s += x[c & 15]; }
    return s;
}
inline bool random(unsigned char* p, size_t n) {
    while (n) {
        ULONG k = (ULONG)(n > 0x40000000 ? 0x40000000 : n);
        if (!BCRYPT_SUCCESS(BCryptGenRandom(nullptr, p, k, BCRYPT_USE_SYSTEM_PREFERRED_RNG))) return false;
        p += k; n -= k;
    }
    return true;
}

// ---- signatures and keys at rest (step 3): tuf.h's CNG check and the engine's DPAPI writer, moved
inline std::string cng_digest(LPCWSTR alg, ULONG len, const std::string& d) {   // SHA-256, -384, -512 by BCrypt
    BCRYPT_ALG_HANDLE a = nullptr; BCRYPT_HASH_HANDLE h = nullptr; unsigned char out[64] = {};
    if (BCryptOpenAlgorithmProvider(&a, alg, nullptr, 0) == 0) {
        if (BCryptCreateHash(a, &h, nullptr, 0, nullptr, 0, 0) == 0) {
            BCryptHashData(h, (PUCHAR)d.data(), (ULONG)d.size(), 0); BCryptFinishHash(h, out, len, 0); BCryptDestroyHash(h);
        }
        BCryptCloseAlgorithmProvider(a, 0);
    }
    return std::string((char*)out, len);
}
// a PEM "PUBLIC KEY" block -> its DER bytes (at most 4 KiB)
inline bool pem_der(const std::string& pem, std::string& der) {
    const std::string b = "-----BEGIN PUBLIC KEY-----", e = "-----END PUBLIC KEY-----";
    size_t a = pem.find(b), z = pem.find(e);
    if (a == std::string::npos || z == std::string::npos || z < a || z - a > 8192) return false;
    std::string body = pem.substr(a + b.size(), z - a - b.size());
    DWORD n = 0;
    if (!CryptStringToBinaryA(body.c_str(), (DWORD)body.size(), CRYPT_STRING_BASE64, nullptr, &n, nullptr, nullptr) || n == 0 || n > 4096) return false;
    der.assign(n, '\0');
    if (!CryptStringToBinaryA(body.c_str(), (DWORD)body.size(), CRYPT_STRING_BASE64, (BYTE*)&der[0], &n, nullptr, nullptr)) return false;
    der.resize(n);
    return true;
}
inline void sys_libs(std::string& crypto, std::string& net) { crypto.clear(); net.clear(); }   // os.h (100): linked, never missing
inline bool verify_pubkey(const std::string& keytype, const std::string& scheme, const std::string& pem, const std::string& msg, const std::string& sig) {
    const bool ecdsa = keytype == "ecdsa";
    LPCWSTR halg = nullptr; ULONG hlen = 0; DWORD need = 0;
    if (ecdsa && scheme == "ecdsa-sha2-nistp256") { halg = BCRYPT_SHA256_ALGORITHM; hlen = 32; need = 256; }
    else if (ecdsa && scheme == "ecdsa-sha2-nistp384") { halg = BCRYPT_SHA384_ALGORITHM; hlen = 48; need = 384; }
    else if (keytype == "rsa" && scheme == "rsassa-pss-sha256") { halg = BCRYPT_SHA256_ALGORITHM; hlen = 32; }
    else if (keytype == "rsa" && scheme == "rsassa-pss-sha384") { halg = BCRYPT_SHA384_ALGORITHM; hlen = 48; }
    else if (keytype == "rsa" && scheme == "rsassa-pss-sha512") { halg = BCRYPT_SHA512_ALGORITHM; hlen = 64; }
    else return false;
    std::string der;
    if (!pem_der(pem, der)) return false;
    CERT_PUBLIC_KEY_INFO* info = nullptr; DWORD isz = 0;
    if (!CryptDecodeObjectEx(X509_ASN_ENCODING, X509_PUBLIC_KEY_INFO, (const BYTE*)der.data(), (DWORD)der.size(), CRYPT_DECODE_ALLOC_FLAG, nullptr, &info, &isz)) return false;
    bool alg_ok = info->Algorithm.pszObjId && strcmp(info->Algorithm.pszObjId, ecdsa ? szOID_ECC_PUBLIC_KEY : szOID_RSA_RSA) == 0;
    BCRYPT_KEY_HANDLE key = nullptr;
    bool imported = alg_ok && CryptImportPublicKeyInfoEx2(X509_ASN_ENCODING, info, 0, nullptr, &key);
    LocalFree(info);
    if (!imported) return false;
    DWORD bits = 0; ULONG got = 0;
    BCryptGetProperty(key, BCRYPT_KEY_LENGTH, (PUCHAR)&bits, sizeof bits, &got, 0);
    std::string h = cng_digest(halg, hlen, msg);
    bool good = false;
    if (ecdsa) {
        CERT_ECC_SIGNATURE* es = nullptr; DWORD esz = 0;
        if (bits == need && CryptDecodeObjectEx(X509_ASN_ENCODING, X509_ECC_SIGNATURE, (const BYTE*)sig.data(), (DWORD)sig.size(), CRYPT_DECODE_ALLOC_FLAG, nullptr, &es, &esz)) {
            DWORD w = bits / 8;
            if (es->r.cbData <= w && es->s.cbData <= w) {   // r and s come little-endian: CNG wants r | s big-endian, each w bytes
                std::string raw(2 * w, '\0');
                for (DWORD i = 0; i < es->r.cbData; i++) raw[w - 1 - i] = (char)es->r.pbData[i];
                for (DWORD i = 0; i < es->s.cbData; i++) raw[2 * w - 1 - i] = (char)es->s.pbData[i];
                good = BCryptVerifySignature(key, nullptr, (PUCHAR)h.data(), (ULONG)h.size(), (PUCHAR)raw.data(), (ULONG)raw.size(), 0) == 0;
            }
            LocalFree(es);
        }
    } else if (bits >= 2048) {
        BCRYPT_PSS_PADDING_INFO pi = {halg, hlen};   // securesystemslib signs with a salt of the digest's length
        good = BCryptVerifySignature(key, &pi, (PUCHAR)h.data(), (ULONG)h.size(), (PUCHAR)sig.data(), (ULONG)sig.size(), BCRYPT_PAD_PSS) == 0;
    }
    BCryptDestroyKey(key);
    return good;
}
inline Seal seal_key(const unsigned char seed[32], const char* label, std::string& bytes, std::string* note) {   // "DNK1" 'D' + DPAPI (section 29)
    if (note) note->clear();
    bytes.clear();
    DATA_BLOB in{32, (BYTE*)seed}, out{0, nullptr};
    Path l = from_utf8(label);
    if (!CryptProtectData(&in, l.c_str(), nullptr, nullptr, nullptr, CRYPTPROTECT_UI_FORBIDDEN, &out)) return Seal::REFUSED;
    bytes.assign("DNK1D", 5);
    bytes.append((const char*)out.pbData, out.cbData);
    LocalFree(out.pbData);
    return Seal::SEALED;
}
inline void wipe(void* p, size_t n) { SecureZeroMemory(p, n); }

// ---- the children (step 4): the engine's start_child, tcp_probe and job handling, moved
namespace win {
inline std::wstring quote_arg(const std::wstring& a) {   // as CommandLineToArgvW reads it back
    if (!a.empty() && a.find_first_of(L" \t\n\v\"") == std::wstring::npos) return a;
    std::wstring o = L"\"";
    for (size_t i = 0;; i++) {
        size_t bs = 0;
        while (i < a.size() && a[i] == L'\\') { bs++; i++; }
        if (i == a.size()) { o.append(bs * 2, L'\\'); break; }
        if (a[i] == L'"') { o.append(bs * 2 + 1, L'\\'); o += L'"'; }
        else { o.append(bs, L'\\'); o += a[i]; }
    }
    return o + L"\"";
}
}   // namespace win
inline bool Pipe::read(char* p, size_t n, size_t& got) {
    got = 0; DWORD k = 0;
    if (!h_ || !ReadFile((HANDLE)h_, p, (DWORD)std::min<size_t>(n, 1 << 20), &k, nullptr)) return false;   // the child's end closed
    got = k; return k > 0;
}
inline bool Pipe::write(const char* p, size_t n) {
    while (n) {
        DWORD k = 0;
        if (!h_ || !WriteFile((HANDLE)h_, p, (DWORD)std::min<size_t>(n, 1 << 20), &k, nullptr)) return false;
        p += k; n -= k;
    }
    return true;
}
inline void Pipe::close() { if (h_) CloseHandle((HANDLE)h_); h_ = nullptr; }
inline bool Proc::start(const std::vector<std::string>& argv, const std::string& cwd8, const Path& lp, std::string& why, const ProcIo& io) {
    close();
    std::wstring cl;
    for (size_t i = 0; i < argv.size(); i++) { if (i) cl += L' '; cl += win::quote_arg(from_utf8(argv[i])); }
    // the child's output goes to its own log, or its standard output to a pipe (P35); only its own handles are inherited
    SECURITY_ATTRIBUTES sa{sizeof sa, nullptr, TRUE};
    HANDLE out = CreateFileW(lp.c_str(), FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, &sa, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    HANDLE nul = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, nullptr);
    HANDLE or_ = nullptr, ow = nullptr, ir = nullptr, iw = nullptr;   // the pipes: the engine keeps or_ and iw, not inherited
    if (io.out && (!CreatePipe(&or_, &ow, &sa, 1 << 16) || !SetHandleInformation(or_, HANDLE_FLAG_INHERIT, 0))) { why = "the system refused to start it (no pipe)"; }
    if (why.empty() && io.in && (!CreatePipe(&ir, &iw, &sa, 1 << 16) || !SetHandleInformation(iw, HANDLE_FLAG_INHERIT, 0))) { why = "the system refused to start it (no pipe)"; }
    auto drop = [&] { for (HANDLE h : {out, nul, or_, ow, ir, iw}) if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); };
    if (!why.empty()) { drop(); return false; }
    HANDLE hin = io.in ? ir : nul, hout = io.out ? ow : out;
    std::vector<wchar_t> envb;   // the environment block: UTF-16 "NAME=value" lines, sorted by name as Windows keeps its own
    if (io.env) {
        std::vector<std::wstring> ev;
        for (auto& v : *io.env) ev.push_back(from_utf8(v));
        std::sort(ev.begin(), ev.end(), [](const std::wstring& a, const std::wstring& b) {
            std::wstring na = a.substr(0, a.find(L'=')), nb = b.substr(0, b.find(L'='));
            return CompareStringOrdinal(na.c_str(), (int)na.size(), nb.c_str(), (int)nb.size(), TRUE) == CSTR_LESS_THAN;
        });
        for (auto& v : ev) { envb.insert(envb.end(), v.begin(), v.end()); envb.push_back(0); }
        if (envb.empty()) envb.push_back(0);
        envb.push_back(0);
    }
    SIZE_T asz = 0;
    InitializeProcThreadAttributeList(nullptr, 1, 0, &asz);
    std::vector<unsigned char> abuf(asz);
    auto attrs = (LPPROC_THREAD_ATTRIBUTE_LIST)abuf.data();
    InitializeProcThreadAttributeList(attrs, 1, 0, &asz);
    HANDLE inherit[3] = {out, hin, hout}; DWORD ninh = hout == out ? 2 : 3;   // each handle once in the list
    UpdateProcThreadAttribute(attrs, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, inherit, ninh * sizeof(HANDLE), nullptr, nullptr);
    STARTUPINFOEXW si{};
    si.StartupInfo.cb = sizeof si;
    si.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    si.StartupInfo.hStdInput = hin; si.StartupInfo.hStdOutput = hout; si.StartupInfo.hStdError = out;
    si.lpAttributeList = attrs;
    PROCESS_INFORMATION pi{};
    std::vector<wchar_t> buf(cl.begin(), cl.end()); buf.push_back(0);
    std::wstring cwd = from_utf8(cwd8);
    BOOL ok = CreateProcessW(nullptr, buf.data(), nullptr, nullptr, TRUE,
                             CREATE_SUSPENDED | CREATE_NEW_PROCESS_GROUP | EXTENDED_STARTUPINFO_PRESENT | CREATE_UNICODE_ENVIRONMENT,
                             io.env ? envb.data() : nullptr, cwd.empty() ? nullptr : cwd.c_str(), &si.StartupInfo, &pi);
    DWORD e = ok ? 0 : GetLastError();
    DeleteProcThreadAttributeList(attrs);
    CloseHandle(out); CloseHandle(nul);
    if (ow) CloseHandle(ow);
    if (ir) CloseHandle(ir);   // the child's ends: only the child holds them now
    if (!ok) { if (or_) CloseHandle(or_); if (iw) CloseHandle(iw); why = "the system refused to start it (error " + std::to_string(e) + ")"; return false; }
    if (io.out) { io.out->reset(new Pipe()); (*io.out)->h_ = or_; }
    if (io.in) { io.in->reset(new Pipe()); (*io.in)->h_ = iw; }
    // runner-spec 3: in a job that ends every process in it when the engine's last handle closes (P-I10)
    HANDLE job = CreateJobObjectW(nullptr, nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION li{};
    li.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    SetInformationJobObject(job, JobObjectExtendedLimitInformation, &li, sizeof li);
    if (!AssignProcessToJobObject(job, pi.hProcess)) {
        why = "it could not be tied to the engine (error " + std::to_string(GetLastError()) + "); not started";
        TerminateProcess(pi.hProcess, 1);
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess); CloseHandle(job);
        return false;
    }
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);
    h_ = pi.hProcess; job_ = job; pid_ = pi.dwProcessId;
    return true;
}
inline bool Proc::ended(int& code) {
    if (!h_ || WaitForSingleObject((HANDLE)h_, 0) != WAIT_OBJECT_0) return false;
    DWORD c = 0; GetExitCodeProcess((HANDLE)h_, &c);
    code = (int)c;
    close();   // the job's close ends what is left of its group, as the engine did on each exit
    return true;
}
inline bool Proc::ask_stop() { return h_ && GenerateConsoleCtrlEvent(CTRL_BREAK_EVENT, (DWORD)pid_) != 0; }
inline void Proc::kill() { if (job_) TerminateJobObject((HANDLE)job_, 1); }
inline void Proc::close() {
    if (h_) CloseHandle((HANDLE)h_);
    if (job_) CloseHandle((HANDLE)job_);
    h_ = job_ = nullptr;
}
inline void net_init() { static std::once_flag f; std::call_once(f, [] { WSADATA w; WSAStartup(MAKEWORD(2, 2), &w); }); }
inline bool tcp_probe(const std::string& host, int port, uint64_t timeout_ms) {
    net_init();
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return false;
    u_long nb = 1; ioctlsocket(s, FIONBIO, &nb);
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons((u_short)port);
    if (InetPtonA(AF_INET, host.c_str(), &a.sin_addr) != 1) { closesocket(s); return false; }
    connect(s, (sockaddr*)&a, sizeof a);
    fd_set w, e; FD_ZERO(&w); FD_ZERO(&e); FD_SET(s, &w); FD_SET(s, &e);
    timeval tv{(long)(timeout_ms / 1000), (long)((timeout_ms % 1000) * 1000)};
    int r = select(0, nullptr, &w, &e, &tv);
    bool ok = r > 0 && FD_ISSET(s, &w) && !FD_ISSET(s, &e);
    closesocket(s);
    return ok;
}
inline bool tcp_talk(const std::string& host, int port, const std::string& send_, std::string& got, uint64_t timeout_ms) {
    got.clear();
    net_init();
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return false;
    u_long nb = 1; ioctlsocket(s, FIONBIO, &nb);
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons((u_short)port);
    if (InetPtonA(AF_INET, host.c_str(), &a.sin_addr) != 1) { closesocket(s); return false; }
    uint64_t end = mono_ms() + timeout_ms;
    auto wait = [&](bool for_write) {   // the socket ready before the time runs out
        uint64_t n = mono_ms(); if (n >= end) return false;
        uint64_t t = end - n; fd_set f, e; FD_ZERO(&f); FD_ZERO(&e); FD_SET(s, &f); FD_SET(s, &e);
        timeval tv{(long)(t / 1000), (long)((t % 1000) * 1000)};
        return select(0, for_write ? nullptr : &f, for_write ? &f : nullptr, &e, &tv) > 0 && FD_ISSET(s, &f) && !FD_ISSET(s, &e);
    };
    connect(s, (sockaddr*)&a, sizeof a);
    bool ok = wait(true);
    size_t off = 0;
    while (ok && off < send_.size()) {
        int k = ::send(s, send_.data() + off, (int)(send_.size() - off), 0);
        if (k == SOCKET_ERROR && WSAGetLastError() == WSAEWOULDBLOCK) { if (!wait(true)) ok = false; continue; }
        if (k <= 0) { ok = false; break; }
        off += (size_t)k;
    }
    while (ok && wait(false)) {   // the answer until it closes or the time runs out
        char b[4096]; int k = recv(s, b, sizeof b, 0);
        if (k == SOCKET_ERROR && WSAGetLastError() == WSAEWOULDBLOCK) continue;
        if (k <= 0) break;
        got.append(b, (size_t)k);
    }
    closesocket(s);
    return ok;
}
inline int free_loopback_port() {
    net_init();
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return 0;
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = 0; a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    int n = sizeof a, port = 0;
    if (bind(s, (sockaddr*)&a, sizeof a) == 0 && getsockname(s, (sockaddr*)&a, &n) == 0) port = ntohs(a.sin_port);
    closesocket(s);
    return port;
}
// section 147 (P146): the loopback door
inline bool TcpDoor::open(int port) {
    net_init();
    close();
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return false;
    BOOL ex = TRUE; setsockopt(s, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (const char*)&ex, sizeof ex);   // no other program beside it on the port
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons((u_short)port); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    int n = sizeof a;
    if (bind(s, (sockaddr*)&a, sizeof a) != 0 || listen(s, 16) != 0 || getsockname(s, (sockaddr*)&a, &n) != 0) { closesocket(s); return false; }
    u_long nb = 1; ioctlsocket(s, FIONBIO, &nb);
    s_ = (intptr_t)s; port_ = ntohs(a.sin_port);
    return true;
}
inline intptr_t TcpDoor::accept(uint64_t timeout_ms) {
    if (s_ == -1) return -1;
    SOCKET s = (SOCKET)s_;
    fd_set r; FD_ZERO(&r); FD_SET(s, &r);
    timeval tv{(long)(timeout_ms / 1000), (long)((timeout_ms % 1000) * 1000)};
    if (select(0, &r, nullptr, nullptr, &tv) <= 0) return -1;
    SOCKET c = ::accept(s, nullptr, nullptr);
    if (c == INVALID_SOCKET) return -1;
    u_long nb = 1; ioctlsocket(c, FIONBIO, &nb);
    return (intptr_t)c;
}
inline void TcpDoor::close() {
    if (s_ != -1) closesocket((SOCKET)s_);
    s_ = -1; port_ = 0;
}
inline int tcp_read(intptr_t peer, char* p, size_t n, uint64_t timeout_ms) {
    if (peer == -1) return -1;
    SOCKET s = (SOCKET)peer;
    fd_set r; FD_ZERO(&r); FD_SET(s, &r);
    timeval tv{(long)(timeout_ms / 1000), (long)((timeout_ms % 1000) * 1000)};
    int q = select(0, &r, nullptr, nullptr, &tv);
    if (q <= 0) return q == 0 ? -2 : -1;
    int k = recv(s, p, (int)(n > (1u << 20) ? (1u << 20) : n), 0);
    if (k == SOCKET_ERROR) return WSAGetLastError() == WSAEWOULDBLOCK ? -2 : -1;
    return k;
}
inline int tcp_send(intptr_t peer, const char* p, size_t n, uint64_t timeout_ms) {
    if (peer == -1 || !n) return -1;
    SOCKET s = (SOCKET)peer;
    fd_set w, e; FD_ZERO(&w); FD_ZERO(&e); FD_SET(s, &w); FD_SET(s, &e);
    timeval tv{(long)(timeout_ms / 1000), (long)((timeout_ms % 1000) * 1000)};
    int q = select(0, nullptr, &w, &e, &tv);
    if (q <= 0) return q == 0 ? -2 : -1;
    if (FD_ISSET(s, &e)) return -1;
    int k = send(s, p, (int)(n > (1u << 20) ? (1u << 20) : n), 0);
    if (k == SOCKET_ERROR) return WSAGetLastError() == WSAEWOULDBLOCK ? -2 : -1;
    return k > 0 ? k : -1;
}
inline void tcp_close(intptr_t peer) {
    if (peer == -1) return;
    shutdown((SOCKET)peer, SD_SEND);
    closesocket((SOCKET)peer);
}

// ---- the channel (step 4): the engine's named pipe, its access list and its overlapped reads and writes, moved
inline std::string user_id() {
    HANDLE tok; if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &tok)) return "";
    DWORD n = 0; GetTokenInformation(tok, TokenUser, nullptr, 0, &n);
    std::vector<unsigned char> buf(n);
    std::string out;
    if (n && GetTokenInformation(tok, TokenUser, buf.data(), n, &n)) {
        LPWSTR s = nullptr;
        if (ConvertSidToStringSidW(((TOKEN_USER*)buf.data())->User.Sid, &s)) { out = to_utf8(s); LocalFree(s); }
    }
    CloseHandle(tok);
    return out;
}
inline std::string channel_name(const std::string& tag) { return "\\\\.\\pipe\\DeepNile-engine-" + tag; }
namespace win {
inline HANDLE make_pipe(const std::string& name, int instances, void* sd, bool first) {
    SECURITY_ATTRIBUTES sa{sizeof sa, sd, FALSE};
    return CreateNamedPipeW(from_utf8(name).c_str(),
                            PIPE_ACCESS_DUPLEX | FILE_FLAG_OVERLAPPED | (first ? FILE_FLAG_FIRST_PIPE_INSTANCE : 0),
                            PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT | PIPE_REJECT_REMOTE_CLIENTS,
                            (DWORD)instances, 1 << 16, 1 << 16, 0, &sa);
}
}   // namespace win
inline int Listener::open(const std::string& name, int instances, unsigned long& err) {
    close();
    err = 0; name_ = name; instances_ = instances;
    std::string sid = user_id();
    std::wstring sddl = L"D:P(A;;GA;;;" + from_utf8(sid) + L")";   // this user alone (4.1)
    PSECURITY_DESCRIPTOR sd = nullptr;
    if (sid.empty() || !ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl.c_str(), SDDL_REVISION_1, &sd, nullptr)) { err = GetLastError(); return 1; }
    sd_ = sd;
    HANDLE p = win::make_pipe(name_, instances_, sd_, true);
    if (p == INVALID_HANDLE_VALUE) {
        err = GetLastError();
        return err == ERROR_ACCESS_DENIED || err == ERROR_PIPE_BUSY ? 2 : 3;
    }
    first_ = p;
    return 0;
}
inline std::unique_ptr<Conn> Listener::accept(const std::atomic<bool>& stop) {
    HANDLE ev = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    std::unique_ptr<Conn> got;
    while (!stop.load() && !got) {
        HANDLE p = first_ ? (HANDLE)first_ : win::make_pipe(name_, instances_, sd_, false);
        first_ = nullptr;
        if (p == INVALID_HANDLE_VALUE) { Sleep(200); continue; }
        OVERLAPPED ov{}; ov.hEvent = ev;
        ResetEvent(ev);
        BOOL r = ConnectNamedPipe(p, &ov);
        DWORD e = r ? ERROR_PIPE_CONNECTED : GetLastError();
        if (e == ERROR_IO_PENDING) {
            while (!stop.load() && WaitForSingleObject(ev, 200) == WAIT_TIMEOUT) {}
            if (stop.load()) { CancelIoEx(p, &ov); DWORD n; GetOverlappedResult(p, &ov, &n, TRUE); CloseHandle(p); break; }
            DWORD n; e = GetOverlappedResult(p, &ov, &n, FALSE) ? ERROR_PIPE_CONNECTED : GetLastError();
        }
        if (e != ERROR_PIPE_CONNECTED) { CloseHandle(p); continue; }
        got.reset(new Conn());
        got->h_ = p;
    }
    CloseHandle(ev);
    return got;
}
inline void Listener::close() {
    if (first_) CloseHandle((HANDLE)first_);
    if (sd_) LocalFree(sd_);
    first_ = sd_ = nullptr;
}
namespace win {
inline bool io(HANDLE h, void*& evp, bool rd, char* p, DWORD n, DWORD& got) {
    if (!evp) evp = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    OVERLAPPED ov{}; ov.hEvent = (HANDLE)evp;
    ResetEvent(ov.hEvent);
    got = 0;
    BOOL r = rd ? ReadFile(h, p, n, &got, &ov) : WriteFile(h, p, n, &got, &ov);
    if (!r && GetLastError() != ERROR_IO_PENDING) return false;
    return GetOverlappedResult(h, &ov, &got, TRUE) != 0;
}
}   // namespace win
inline bool Conn::read(char* p, size_t n, size_t& got) {
    got = 0;
    if (!h_) return false;
    DWORD k = 0;
    if (!win::io((HANDLE)h_, rev_, true, p, (DWORD)(n > (1u << 30) ? (1u << 30) : n), k)) return false;
    got = k;
    return true;
}
inline bool Conn::write(const char* p, size_t n) {
    size_t off = 0;
    while (h_ && off < n) {
        DWORD k = 0;
        if (!win::io((HANDLE)h_, wev_, false, (char*)p + off, (DWORD)((n - off) > (1u << 16) ? (1u << 16) : (n - off)), k)) return false;
        off += k;
    }
    return h_ && off == n;
}
inline void Conn::cancel() { if (h_) CancelIoEx((HANDLE)h_, nullptr); }
inline void Conn::close() {
    if (h_) { FlushFileBuffers((HANDLE)h_); DisconnectNamedPipe((HANDLE)h_); CloseHandle((HANDLE)h_); }
    if (rev_) CloseHandle((HANDLE)rev_);
    if (wev_) CloseHandle((HANDLE)wev_);
    h_ = rev_ = wev_ = nullptr;
}

// ---- the system's readings and the start at sign-in (step 5): the engine's read_sensors, system_lines, measure_*,
// Help's card and internet, the planner's room and section 37's Run entries, moved
inline Power power() {
    Power p; SYSTEM_POWER_STATUS ps;
    if (GetSystemPowerStatus(&ps)) {
        p.known = ps.ACLineStatus != 255;
        p.on_battery = ps.ACLineStatus == 0;
        p.battery_pct = (ps.BatteryFlag & 128) || ps.BatteryLifePercent == 255 ? -1 : ps.BatteryLifePercent;
    }
    return p;
}
inline bool idle_seconds(double& s) {
    LASTINPUTINFO li{sizeof li};
    if (!GetLastInputInfo(&li)) return false;
    s = (GetTickCount() - li.dwTime) / 1000.0;
    return true;
}
inline bool full_screen(bool& on) {
    QUERY_USER_NOTIFICATION_STATE q;
    if (SHQueryUserNotificationState(&q) != S_OK) return false;
    on = q == QUNS_BUSY || q == QUNS_RUNNING_D3D_FULL_SCREEN || q == QUNS_PRESENTATION_MODE;
    return true;
}
inline int local_minutes() { SYSTEMTIME t; GetLocalTime(&t); return t.wHour * 60 + t.wMinute; }
inline std::string local_date() { SYSTEMTIME t; GetLocalTime(&t); char b[16]; snprintf(b, sizeof b, "%04u-%02u-%02u", t.wYear, t.wMonth, t.wDay); return b; }
inline std::vector<Card> cards() {   // names, drivers and memory only: nothing runs on a card
    std::vector<Card> out;
    IDXGIFactory1* fac = nullptr;
    if (FAILED(CreateDXGIFactory1(__uuidof(IDXGIFactory1), (void**)&fac))) return out;
    IDXGIAdapter1* ad = nullptr;
    for (UINT i = 0; fac->EnumAdapters1(i, &ad) != DXGI_ERROR_NOT_FOUND; i++) {
        DXGI_ADAPTER_DESC1 d; ad->GetDesc1(&d);
        if (!(d.Flags & DXGI_ADAPTER_FLAG_SOFTWARE)) {
            Card c; c.name = to_utf8(d.Description); c.own_bytes = d.DedicatedVideoMemory; c.driver = "unknown"; c.vendor = d.VendorId;   // 97.5a
            LARGE_INTEGER umd{};
            if (SUCCEEDED(ad->CheckInterfaceSupport(__uuidof(IDXGIDevice), &umd))) {
                char b[64]; snprintf(b, sizeof b, "%u.%u.%u.%u", (unsigned)HIWORD(umd.HighPart), (unsigned)LOWORD(umd.HighPart), (unsigned)HIWORD(umd.LowPart), (unsigned)LOWORD(umd.LowPart));
                c.driver = b;
            }
            IDXGIAdapter3* a3 = nullptr; DXGI_QUERY_VIDEO_MEMORY_INFO mi{};
            if (SUCCEEDED(ad->QueryInterface(__uuidof(IDXGIAdapter3), (void**)&a3)) && a3) {
                if (SUCCEEDED(a3->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &mi))) { c.free_known = true; c.free_bytes = mi.Budget > mi.CurrentUsage ? mi.Budget - mi.CurrentUsage : 0; }
                a3->Release();
            }
            out.push_back(c);
        }
        ad->Release();
    }
    fac->Release();
    return out;
}
inline Memory memory() { MEMORYSTATUSEX m{}; m.dwLength = sizeof m; GlobalMemoryStatusEx(&m); Memory r; r.total = m.ullTotalPhys; r.free = m.ullAvailPhys; return r; }
// section 66 (PW-E1): \Memory\Pages Output/sec by PDH (its English name, the system's language aside), as mt-block's own
// watch reads it (member-offer-spec 14b); a rate needs two collections, so the first call says 0
inline double pages_out_per_s() {
    static PDH_HQUERY q = nullptr; static PDH_HCOUNTER c = nullptr; static int st = 0;
    if (st == 0) {
        st = -1;
        if (PdhOpenQueryW(nullptr, 0, &q) == ERROR_SUCCESS && PdhAddEnglishCounterW(q, L"\\Memory\\Pages Output/sec", 0, &c) == ERROR_SUCCESS &&
            PdhCollectQueryData(q) == ERROR_SUCCESS) { st = 1; return 0; }
        return -1;
    }
    if (st < 0 || PdhCollectQueryData(q) != ERROR_SUCCESS) return -1;
    PDH_FMT_COUNTERVALUE v{};
    if (PdhGetFormattedCounterValue(c, PDH_FMT_DOUBLE, nullptr, &v) != ERROR_SUCCESS || v.CStatus != ERROR_SUCCESS) return -1;
    return v.doubleValue;
}
inline Disk disk(const Path& p) {
    ULARGE_INTEGER f{}, t{}, all{}; Disk d;
    if (GetDiskFreeSpaceExW(p.c_str(), &f, &t, &all)) { d.known = true; d.free = f.QuadPart; d.total = t.QuadPart; }
    return d;
}
inline OsVersion os_version() {
    typedef LONG(WINAPI * RtlGetVersionFn)(PRTL_OSVERSIONINFOW);
    RTL_OSVERSIONINFOW v{}; v.dwOSVersionInfoSize = sizeof v; OsVersion o;
    auto f = (RtlGetVersionFn)(void*)GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "RtlGetVersion");
    if (f && f(&v) == 0) { o.major = v.dwMajorVersion; o.minor = v.dwMinorVersion; o.build = v.dwBuildNumber; }
    return o;
}
inline std::string os_text() { OsVersion v = os_version(); return "Windows " + std::to_string(v.major) + "." + std::to_string(v.minor) + " build " + std::to_string(v.build); }
inline const char* system_id() { return "windows"; }
inline std::string os_report() { OsVersion v = os_version(); return "windows " + std::to_string(v.major) + "." + std::to_string(v.minor) + "." + std::to_string(v.build); }
inline std::string computer_name() {   // 92.2: Settings' "Device name"
    wchar_t b[256]; DWORD n = 256;
    if (!GetComputerNameExW(ComputerNamePhysicalDnsHostname, b, &n)) return std::string();
    return to_utf8(Path(b, n));
}
inline std::string system_name() {   // Windows 11 is 10.0 from build 22000
    OsVersion v = os_version();
    if (v.major == 10) return v.build >= 22000 ? "Windows 11" : "Windows 10";
    return "Windows " + std::to_string(v.major) + "." + std::to_string(v.minor);
}
inline bool cards_read() { return true; }
inline std::string arch() { SYSTEM_INFO s; GetNativeSystemInfo(&s); return s.wProcessorArchitecture == PROCESSOR_ARCHITECTURE_ARM64 ? "arm64" : "x64"; }
inline std::string processor() {
    wchar_t buf[512]; DWORD n = sizeof buf;
    if (RegGetValueW(HKEY_LOCAL_MACHINE, L"HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0", L"ProcessorNameString", RRF_RT_REG_SZ, nullptr, buf, &n) != ERROR_SUCCESS) return "";
    std::string s = to_utf8(buf);
    while (!s.empty() && (s.back() == ' ' || s.back() == '\t')) s.pop_back();
    while (!s.empty() && (s.front() == ' ' || s.front() == '\t')) s.erase(0, 1);
    return s;
}
inline unsigned logical_processors() { return (unsigned)GetActiveProcessorCount(ALL_PROCESSOR_GROUPS); }
inline std::string internet() {   // Windows' own Network List Manager
    HRESULT hi = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    std::string r = "unknown";
    INetworkListManager* m = nullptr;
    if (SUCCEEDED(CoCreateInstance(__uuidof(NetworkListManager), nullptr, CLSCTX_ALL, __uuidof(INetworkListManager), (void**)&m)) && m) {
        NLM_CONNECTIVITY c = NLM_CONNECTIVITY_DISCONNECTED;
        if (SUCCEEDED(m->GetConnectivity(&c))) r = (c & (NLM_CONNECTIVITY_IPV4_INTERNET | NLM_CONNECTIVITY_IPV6_INTERNET)) ? "yes" : "no";
        m->Release();
    }
    if (SUCCEEDED(hi)) CoUninitialize();
    return r;
}
inline Path self_path() { wchar_t p[MAX_PATH * 2]; DWORD n = GetModuleFileNameW(nullptr, p, MAX_PATH * 2); return n && n < MAX_PATH * 2 ? Path(p, n) : Path(); }
inline Path frame_name() { return L"dn-shell.exe"; }
inline Path release_files(const Path& bin) { return bin; }
inline Path data_root() {
    PWSTR la = nullptr; Path r;
    if (SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &la) == S_OK) r = la;
    if (la) CoTaskMemFree(la);
    return r;
}
inline Path home() { wchar_t p[MAX_PATH]; DWORD n = GetEnvironmentVariableW(L"USERPROFILE", p, MAX_PATH); return n && n < MAX_PATH ? Path(p, n) : Path(); }
namespace win {
static const wchar_t* RUN_KEY = L"Software\\Microsoft\\Windows\\CurrentVersion\\Run";
static const wchar_t* APPROVED_KEY = L"Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved\\Run";
}   // namespace win
// section 37: the Run values (HKCU) whose command starts program (AS-I1)
inline std::vector<std::string> autostart_entries(const Path& want) {
    std::vector<std::string> out;
    HKEY k;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, win::RUN_KEY, 0, KEY_READ, &k) != ERROR_SUCCESS) return out;
    for (DWORD i = 0;; i++) {
        wchar_t name[256]; DWORD nn = 256, type = 0, size = 0;
        if (RegEnumValueW(k, i, name, &nn, nullptr, &type, nullptr, &size) != ERROR_SUCCESS) break;
        if (type != REG_SZ && type != REG_EXPAND_SZ) continue;
        std::vector<wchar_t> data(size / sizeof(wchar_t) + 2, 0); DWORD ds = size;
        nn = 256;
        if (RegEnumValueW(k, i, name, &nn, nullptr, &type, (LPBYTE)data.data(), &ds) != ERROR_SUCCESS) continue;
        std::wstring cmd = data.data();
        if (!cmd.empty() && cmd[0] == L'"') cmd = cmd.substr(1, cmd.find(L'"', 1) - 1);
        else cmd = cmd.substr(0, cmd.find(L' '));
        if (_wcsicmp(cmd.c_str(), want.c_str()) == 0) out.push_back(to_utf8(name));
    }
    RegCloseKey(k);
    return out;
}
// Windows' own switch for a startup entry, as Task Manager writes it: 02 and zeros (on), or 03 00 00 + the time (off)
inline bool autostart_on(const std::string& entry) {
    BYTE b[12] = {0}; DWORD n = sizeof b;
    if (RegGetValueW(HKEY_CURRENT_USER, win::APPROVED_KEY, from_utf8(entry).c_str(), RRF_RT_REG_BINARY, nullptr, b, &n) != ERROR_SUCCESS) return true;
    return n == 0 || (b[0] & 1) == 0;   // an even first byte: on (02, 06); odd: off (03, 07)
}
inline bool autostart_set(const std::string& entry, bool on) {
    BYTE b[12] = {0};
    b[0] = on ? 0x02 : 0x03;
    if (!on) { FILETIME ft; GetSystemTimeAsFileTime(&ft); memcpy(b + 4, &ft, 8); }
    HKEY k;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, win::APPROVED_KEY, 0, nullptr, 0, KEY_SET_VALUE, nullptr, &k, nullptr) != ERROR_SUCCESS) return false;
    bool ok = RegSetValueExW(k, from_utf8(entry).c_str(), 0, REG_BINARY, b, sizeof b) == ERROR_SUCCESS;
    RegCloseKey(k);
    return ok;
}

// ---- the clocks, the folders, the lock, the process and its end (step 5b): the engine's own calls, moved
inline bool File::open_append(const Path& p) {   // the log's CreateFileW, as Log::open_today had it
    close();
    HANDLE f = CreateFileW(p.c_str(), FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    h_ = f == INVALID_HANDLE_VALUE ? nullptr : f; return ok();
}
inline uint64_t mono_ms() { return GetTickCount64(); }
inline double unix_now() { FILETIME f; GetSystemTimeAsFileTime(&f); uint64_t v = ((uint64_t)f.dwHighDateTime << 32) | f.dwLowDateTime; return (v - 116444736000000000ull) / 1e7; }
inline double next_local_midnight() {
    SYSTEMTIME lt; GetLocalTime(&lt);
    FILETIME f; SystemTimeToFileTime(&lt, &f);
    uint64_t v = ((uint64_t)f.dwHighDateTime << 32) | f.dwLowDateTime;
    v += 864000000000ull;                     // a day later, then back to that day's 00:00
    FILETIME g{(DWORD)v, (DWORD)(v >> 32)}; SYSTEMTIME nd; FileTimeToSystemTime(&g, &nd);
    nd.wHour = nd.wMinute = nd.wSecond = nd.wMilliseconds = 0;
    SYSTEMTIME u; TzSpecificLocalTimeToSystemTime(nullptr, &nd, &u);
    FILETIME uf; SystemTimeToFileTime(&u, &uf);
    uint64_t w = ((uint64_t)uf.dwHighDateTime << 32) | uf.dwLowDateTime;
    return (w - 116444736000000000ull) / 1e7;
}
inline std::vector<Entry> list_dir(const Path& dir) {   // the FindFirstFileW loops of the logs, the history and the updates
    std::vector<Entry> out;
    WIN32_FIND_DATAW fd;
    HANDLE f = FindFirstFileW(join(dir, L"*").c_str(), &fd);
    if (f == INVALID_HANDLE_VALUE) return out;
    do {
        if (wcscmp(fd.cFileName, L".") == 0 || wcscmp(fd.cFileName, L"..") == 0) continue;
        Entry e; e.name = fd.cFileName; e.dir = (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
        e.size = ((uint64_t)fd.nFileSizeHigh << 32) | fd.nFileSizeLow;
        uint64_t t = ((uint64_t)fd.ftLastWriteTime.dwHighDateTime << 32) | fd.ftLastWriteTime.dwLowDateTime;
        e.mtime = t > 116444736000000000ull ? (t - 116444736000000000ull) / 1e7 : 0;
        out.push_back(e);
    } while (FindNextFileW(f, &fd));
    FindClose(f);
    return out;
}
inline bool make_dir(const Path& d) { return CreateDirectoryW(d.c_str(), nullptr) || GetLastError() == ERROR_ALREADY_EXISTS; }
inline Path full_path(const Path& p) {
    wchar_t b[MAX_PATH * 4];
    DWORD n = GetFullPathNameW(p.c_str(), MAX_PATH * 4, b, nullptr);
    return n && n < MAX_PATH * 4 ? Path(b, n) : Path();
}
inline bool is_full(const Path& p) { return !PathIsRelativeW(p.c_str()); }   // diag.save's check, as it was
inline int Lock::hold(const Path& p) {   // no sharing at all: a second engine's open fails with a sharing violation
    close();
    HANDLE h = CreateFileW(p.c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return GetLastError() == ERROR_SHARING_VIOLATION ? 1 : 2;
    h_ = h; return 0;
}
inline bool Lock::write(const std::string& t) {
    if (!h_) return false;
    DWORD put = 0;
    return SetFilePointer(h_, 0, nullptr, FILE_BEGIN) != INVALID_SET_FILE_POINTER && SetEndOfFile(h_) &&
           WriteFile(h_, t.data(), (DWORD)t.size(), &put, nullptr) && put == t.size();
}
inline void Lock::close() { if (h_) CloseHandle(h_); h_ = nullptr; }
inline unsigned long pid() { return GetCurrentProcessId(); }
inline std::vector<std::string> args(int, char**) {   // the wide command line, as wmain had it
    std::vector<std::string> out; int n = 0;
    LPWSTR* a = CommandLineToArgvW(GetCommandLineW(), &n);
    if (!a) return out;
    for (int i = 0; i < n; i++) out.push_back(to_utf8(a[i]));
    LocalFree(a);
    return out;
}
inline void console_utf8() { SetConsoleOutputCP(CP_UTF8); }
namespace win {
inline void (*end_stop)(const char*) = nullptr;
inline void (*end_wait)(unsigned) = nullptr;
inline BOOL WINAPI on_console(DWORD ev) {
    const char* w = ev == CTRL_C_EVENT ? "Ctrl+C" : ev == CTRL_BREAK_EVENT ? "Ctrl+Break" : ev == CTRL_CLOSE_EVENT ? "the console closed" : ev == CTRL_LOGOFF_EVENT ? "sign-out" : "shutdown";
    end_stop(w);
    if (ev == CTRL_CLOSE_EVENT || ev == CTRL_LOGOFF_EVENT || ev == CTRL_SHUTDOWN_EVENT) end_wait(9000);
    return TRUE;
}
// a console program that loads user32 hears of sign-out and shutdown only through a window
inline LRESULT CALLBACK end_wnd(HWND h, UINT m, WPARAM wp, LPARAM lp) {
    if (m == WM_QUERYENDSESSION) return TRUE;
    if (m == WM_ENDSESSION && wp) { end_stop("the system's end of session"); end_wait(9000); return 0; }
    return DefWindowProcW(h, m, wp, lp);
}
inline void end_window() {
    WNDCLASSW wc{}; wc.lpfnWndProc = end_wnd; wc.hInstance = GetModuleHandleW(nullptr); wc.lpszClassName = L"DeepNileEngineEnd";
    RegisterClassW(&wc);
    HWND h = CreateWindowExW(0, wc.lpszClassName, L"", 0, 0, 0, 0, 0, nullptr, nullptr, wc.hInstance, nullptr);
    if (!h) return;
    MSG msg;
    while (GetMessageW(&msg, nullptr, 0, 0) > 0) { TranslateMessage(&msg); DispatchMessageW(&msg); }
}
}   // namespace win
inline void on_session_end(void (*stop)(const char*), void (*wait)(unsigned)) {
    win::end_stop = stop; win::end_wait = wait;
    SetConsoleCtrlHandler(win::on_console, TRUE);
    std::thread(win::end_window).detach();
}
inline bool parse_ipv6(const std::string& s, unsigned char out[16]) {
    IN6_ADDR x;
    if (InetPtonA(AF_INET6, s.c_str(), &x) != 1) return false;
    memcpy(out, x.u.Byte, 16); return true;
}
inline bool release_form(std::string& dir, std::string& ext) { dir = "windows/"; ext = ".msi"; return true; }   // 42.1
inline const char* bin_form() { return "windows"; }   // 97.1 (P89)
inline bool file_stamp(const Path& p, uint64_t& size, std::string& time, std::string& id) {   // 97.3 (P89)
    HANDLE h = CreateFileW(p.c_str(), FILE_READ_ATTRIBUTES, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    BY_HANDLE_FILE_INFORMATION i{};
    bool ok = GetFileInformationByHandle(h, &i) != 0;
    CloseHandle(h);
    if (!ok || (i.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) return false;
    size = ((uint64_t)i.nFileSizeHigh << 32) | i.nFileSizeLow;
    time = std::to_string(((uint64_t)i.ftLastWriteTime.dwHighDateTime << 32) | i.ftLastWriteTime.dwLowDateTime);   // 100 ns ticks, whole
    char b[48];
    snprintf(b, sizeof b, "%08lx-%08lx%08lx", (unsigned long)i.dwVolumeSerialNumber, (unsigned long)i.nFileIndexHigh, (unsigned long)i.nFileIndexLow);
    id = b;
    return true;
}
inline bool place_file(const Path& p, const std::string& bytes) { return write_whole(p, bytes); }   // 97.3 (P89): no mode to keep here
inline Path temp_root() {   // 99.5 (P99)
    wchar_t b[MAX_PATH + 2]; DWORD n = GetTempPathW(MAX_PATH + 1, b);
    if (!n || n > MAX_PATH + 1) return Path();
    Path p(b, n);
    while (p.size() > 3 && (p.back() == L'\\' || p.back() == L'/')) p.pop_back();
    return p;
}
inline bool read_stdin(std::string& out, size_t cap) {   // 99.5 (P99): binary, so a package's bytes come as they are
    if (_setmode(_fileno(stdin), _O_BINARY) == -1) return false;
    char b[65536]; size_t n;
    while ((n = fread(b, 1, sizeof b, stdin)) > 0) { out.append(b, n); if (out.size() > cap) return true; }
    return !ferror(stdin);
}
inline bool forget_sealed(const Path&, std::string& said) { said = "nothing to clear: DPAPI's sealed keys are in their files"; return true; }   // 90.5
inline void os_selftest(void (*check)(bool, const char*)) {
    check(win::quote_arg(L"a b\\\"c\\") == L"\"a b\\\\\\\"c\\\\\"", "arguments are quoted as the C runtime reads them");
}

// ---- http (step 2): WinHTTP, as tufhttp.h, reports.inc and fetch.h each used it, now once
inline bool url_parts(const std::string& url, UrlParts& u) {
    Path w = from_utf8(url); URL_COMPONENTS c = {}; c.dwStructSize = sizeof c;
    wchar_t host[256], path[4096], extra[2048];
    c.lpszHostName = host; c.dwHostNameLength = 256; c.lpszUrlPath = path; c.dwUrlPathLength = 4096;
    c.lpszExtraInfo = extra; c.dwExtraInfoLength = 2048;
    if (!WinHttpCrackUrl(w.c_str(), 0, 0, &c)) return false;
    if (c.nScheme != INTERNET_SCHEME_HTTPS && c.nScheme != INTERNET_SCHEME_HTTP) return false;
    u.https = c.nScheme == INTERNET_SCHEME_HTTPS; u.port = c.nPort;
    u.host = to_utf8(Path(host, c.dwHostNameLength));
    u.path = to_utf8(Path(path, c.dwUrlPathLength) + Path(extra, c.dwExtraInfoLength));
    if (u.path.empty()) u.path = "/";
    for (auto& ch : u.host) ch = (char)tolower((unsigned char)ch);
    return !u.host.empty();
}
inline bool Http::send(const char* method, const std::string& url, const std::string& headers, const std::string& body,
                       const Limits& lim, bool follow, const char* agent) {
    close(); status_ = 0;
    UrlParts u;
    if (!url_parts(url, u)) return false;
    Path ag = from_utf8(agent);
    HINTERNET s = WinHttpOpen(ag.c_str(), WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!s) s = WinHttpOpen(ag.c_str(), WINHTTP_ACCESS_TYPE_DEFAULT_PROXY, WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!s) return false;
    s_ = s;
    WinHttpSetTimeouts(s, lim.resolve_ms, lim.connect_ms, lim.io_ms, lim.io_ms);
    HINTERNET c = WinHttpConnect(s, from_utf8(u.host).c_str(), (INTERNET_PORT)u.port, 0);
    if (!c) return false;
    c_ = c;
    Path m = from_utf8(method), p = from_utf8(u.path);
    HINTERNET r = WinHttpOpenRequest(c, m.c_str(), p.c_str(), nullptr, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, u.https ? WINHTTP_FLAG_SECURE : 0);
    if (!r) return false;
    r_ = r;
    if (!follow) {   // a captive portal's or a source's redirect is the answer, followed by the caller or not at all
        DWORD never = WINHTTP_OPTION_REDIRECT_POLICY_NEVER;
        WinHttpSetOption(r, WINHTTP_OPTION_REDIRECT_POLICY, &never, sizeof never);
    }
    Path h = from_utf8(headers);
    if (!WinHttpSendRequest(r, h.empty() ? WINHTTP_NO_ADDITIONAL_HEADERS : h.c_str(), h.empty() ? 0 : (DWORD)-1L,
                            body.empty() ? WINHTTP_NO_REQUEST_DATA : (LPVOID)body.data(), (DWORD)body.size(), (DWORD)body.size(), 0)
        || !WinHttpReceiveResponse(r, nullptr)) return false;
    DWORD code = 0, sz = sizeof code;
    if (!WinHttpQueryHeaders(r, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX, &code, &sz, WINHTTP_NO_HEADER_INDEX)) return false;
    status_ = (int)code;
    return true;
}
inline std::string Http::header(const char* name) {
    HINTERNET r = (HINTERNET)r_.load();
    if (!r) return std::string();
    struct Known { const char* n; DWORD q; };
    static const Known known[] = {{"Location", WINHTTP_QUERY_LOCATION}, {"ETag", WINHTTP_QUERY_ETAG},
                                  {"Last-Modified", WINHTTP_QUERY_LAST_MODIFIED}, {"Date", WINHTTP_QUERY_DATE}};
    DWORD which = WINHTTP_QUERY_CUSTOM;
    for (auto& k : known) if (_stricmp(k.n, name) == 0) which = k.q;
    Path n = from_utf8(name);
    LPCWSTR nm = which == WINHTTP_QUERY_CUSTOM ? n.c_str() : WINHTTP_HEADER_NAME_BY_INDEX;
    DWORD sz = 0;
    WinHttpQueryHeaders(r, which, nm, WINHTTP_NO_OUTPUT_BUFFER, &sz, WINHTTP_NO_HEADER_INDEX);
    if (GetLastError() != ERROR_INSUFFICIENT_BUFFER || !sz) return std::string();
    Path b(sz / sizeof(wchar_t), L'\0');
    if (!WinHttpQueryHeaders(r, which, nm, &b[0], &sz, WINHTTP_NO_HEADER_INDEX)) return std::string();
    b.resize(sz / sizeof(wchar_t));
    return to_utf8(b);
}
inline bool Http::date(int64_t& t) {
    HINTERNET r = (HINTERNET)r_.load();
    SYSTEMTIME st; DWORD n = sizeof st; FILETIME ft;
    if (!r || !WinHttpQueryHeaders(r, WINHTTP_QUERY_DATE | WINHTTP_QUERY_FLAG_SYSTEMTIME, WINHTTP_HEADER_NAME_BY_INDEX, &st, &n, WINHTTP_NO_HEADER_INDEX)) return false;
    if (!SystemTimeToFileTime(&st, &ft)) return false;
    ULARGE_INTEGER u; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    t = (int64_t)(u.QuadPart / 10000000ULL) - 11644473600LL;
    return true;
}
inline bool Http::read(void* p, size_t n, size_t& got) {
    got = 0;
    HINTERNET r = (HINTERNET)r_.load();
    if (!r) return false;
    while (got < n) {
        DWORD k = 0, want = (DWORD)((n - got) > (1u << 20) ? (1u << 20) : (n - got));
        if (!WinHttpReadData(r, (char*)p + got, want, &k)) return false;
        if (!k) break;
        got += k;
    }
    return true;
}
inline void Http::cancel() { void* r = r_.exchange(nullptr); if (r) WinHttpCloseHandle((HINTERNET)r); }
inline void Http::close() {
    cancel();
    if (c_) WinHttpCloseHandle((HINTERNET)c_);
    if (s_) WinHttpCloseHandle((HINTERNET)s_);
    c_ = s_ = nullptr;
}

}   // namespace dnos
