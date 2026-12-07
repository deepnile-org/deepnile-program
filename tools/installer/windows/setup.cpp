// DeepNile-Setup.exe (docs/program-spec.md 36): the one file a user downloads. It carries the frame, the installer's
// page and the MSI as one resource; it opens them in a folder of its own in the temporary folder, runs the frame as
// the installer (our window, Windows Installer's own window off) and takes the folder away when the frame has ended.
// It has no window of its own.
//   the payload: "DNPK1" | count (u32) | per file: path length (u16) | path (UTF-8, '/' between folders) | size (u64) | bytes
#include <windows.h>
#include <bcrypt.h>
#include <shellapi.h>
#include <shlobj.h>
#include <cstdint>
#include <string>
#include <vector>
#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "user32.lib")

using std::string;
using std::wstring;

static wstring W(const string& s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    wstring w(n, 0); MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), &w[0], n); return w;
}
static bool make_dirs(const wstring& path) {
    for (size_t i = 3; i < path.size(); i++)
        if (path[i] == L'\\') { wstring p = path.substr(0, i); CreateDirectoryW(p.c_str(), nullptr); }
    return true;
}
static bool remove_tree(const wstring& p) {
    wstring from = p; from.push_back(0); from.push_back(0);
    SHFILEOPSTRUCTW op{}; op.wFunc = FO_DELETE; op.pFrom = from.c_str(); op.fFlags = FOF_NO_UI;
    return SHFileOperationW(&op) == 0;
}
static int message(const wchar_t* text) {          // only when nothing of ours can be drawn: the payload is broken
    MessageBoxW(nullptr, text, L"DeepNile", MB_ICONERROR);
    return 1;
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE, LPWSTR, int) {
    HRSRC rs = FindResourceW(inst, MAKEINTRESOURCEW(101), RT_RCDATA);
    HGLOBAL rg = rs ? LoadResource(inst, rs) : nullptr;
    const unsigned char* p = rg ? (const unsigned char*)LockResource(rg) : nullptr;
    DWORD n = rs ? SizeofResource(inst, rs) : 0;
    if (!p || n < 9 || memcmp(p, "DNPK1", 5) != 0) return message(L"This DeepNile setup file is damaged. Download it again.");

    wchar_t tmp[MAX_PATH]; GetTempPathW(MAX_PATH, tmp);
    unsigned char rb[4]; BCryptGenRandom(nullptr, rb, 4, BCRYPT_USE_SYSTEM_PREFERRED_RNG);
    wchar_t tag[16]; swprintf(tag, 16, L"%02x%02x%02x%02x", rb[0], rb[1], rb[2], rb[3]);
    wstring dir = wstring(tmp) + L"DeepNile-setup-" + tag;
    CreateDirectoryW(dir.c_str(), nullptr);

    size_t at = 5;
    uint32_t count; memcpy(&count, p + at, 4); at += 4;
    string info;
    for (uint32_t i = 0; i < count; i++) {
        if (at + 2 > n) return message(L"This DeepNile setup file is damaged. Download it again.");
        uint16_t ln; memcpy(&ln, p + at, 2); at += 2;
        if (at + ln + 8 > n) return message(L"This DeepNile setup file is damaged. Download it again.");
        string rel((const char*)p + at, ln); at += ln;
        uint64_t sz; memcpy(&sz, p + at, 8); at += 8;
        if (at + sz > n || rel.find("..") != string::npos) return message(L"This DeepNile setup file is damaged. Download it again.");
        if (rel == "setup.json") info.assign((const char*)p + at, (size_t)sz);
        wstring out = dir + L"\\" + W(rel);
        for (auto& c : out) if (c == L'/') c = L'\\';
        make_dirs(out);
        HANDLE h = CreateFileW(out.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h == INVALID_HANDLE_VALUE) { remove_tree(dir); return message(L"DeepNile's setup could not write to the temporary folder."); }
        DWORD put = 0;
        bool ok = WriteFile(h, p + at, (DWORD)sz, &put, nullptr) && put == sz;
        CloseHandle(h);
        if (!ok) { remove_tree(dir); return message(L"DeepNile's setup could not write to the temporary folder."); }
        at += (size_t)sz;
    }
    // setup.json: {"msi","upgrade","version","name","size"}, written by the build; read plainly (no general parser here)
    auto field = [&](const char* k) -> wstring {
        string key = string("\"") + k + "\":";
        size_t i = info.find(key); if (i == string::npos) return L"";
        i += key.size(); while (i < info.size() && info[i] == ' ') i++;
        if (i < info.size() && info[i] == '"') { size_t j = info.find('"', i + 1); return W(info.substr(i + 1, j - i - 1)); }
        size_t j = i; while (j < info.size() && isdigit((unsigned char)info[j])) j++;
        return W(info.substr(i, j - i));
    };
    wstring cmd = L"\"" + dir + L"\\dn-shell.exe\" --setup \"" + dir + L"\\" + field("msi") + L"\" --setup-upgrade " + field("upgrade") +
                  L" --setup-version " + field("version") + L" --setup-name \"" + field("name") + L"\" --setup-size " + field("size") +
                  L" --ui \"" + dir + L"\\ui\" --data \"" + dir + L"\\data\"";
    // the suite's switches pass through (the frame refuses them without --test)
    int argc = 0; wchar_t** argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    for (int i = 1; i < argc; i++) {
        wstring a = argv[i];
        if (a == L"--test") cmd += L" --test";
        else if ((a == L"--debug-port" || a == L"--setup-data" || a == L"--setup-test-free-mb") && i + 1 < argc) cmd += L" " + a + L" \"" + argv[++i] + L"\"";
    }
    std::vector<wchar_t> b(cmd.begin(), cmd.end()); b.push_back(0);
    STARTUPINFOW si{sizeof si}; PROCESS_INFORMATION pi{};
    if (!CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, 0, nullptr, dir.c_str(), &si, &pi)) {
        remove_tree(dir); return message(L"DeepNile's setup could not start.");
    }
    AllowSetForegroundWindow(pi.dwProcessId);
    CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 0; GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    // the web view's own processes end a moment after the frame: the folder goes when they have
    for (int i = 0; i < 40; i++) { if (remove_tree(dir) && GetFileAttributesW(dir.c_str()) == INVALID_FILE_ATTRIBUTES) break; Sleep(250); }
    return (int)code;
}
