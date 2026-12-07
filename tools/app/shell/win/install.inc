// The frame as the installer and the removal (docs/program-spec.md 36; design spec 9d, 9f). Included by dn_shell.cpp
// after the frame's own helpers. Windows Installer works with its own window off; our page shows everything.
//   dn-shell --setup FILE.msi --setup-upgrade {GUID} --setup-version X.Y.Z --setup-name NAME --setup-size BYTES
//   dn-shell --remove ARPKEY            (Windows' list, or Settings): copies itself to the temporary folder and goes on
//   dn-shell --remove-run ARPKEY        from there, so that it can take the program's folder with its own file
// Test switches (need --test): --setup-test-free-mb N (a disk that small), and --data DIR passed to the installed frame.

#include <functional>
#include <msi.h>
#include <msiquery.h>
#include <tlhelp32.h>
#pragma comment(lib, "msi.lib")

enum class Mode { FRAME, SETUP, REMOVE, UPDATE_RUN };
static Mode g_mode = Mode::FRAME;
static wstring g_setup_msi, g_setup_upgrade, g_setup_version, g_setup_name, g_arpkey, g_target_data;
static uint64_t g_setup_size = 0;
static int g_test_free_mb = -1;
static std::atomic<bool> g_work{false};

static void setup_tell(J m) { m.set("shell", g_mode == Mode::SETUP ? "setup" : "remove"); post_line(dn::dump(m)); }
static string vstr(const wstring& w) { return U(w); }

// a version "a.b.c" compared as numbers
static int vcmp(const wstring& a, const wstring& b) {
    int x[3] = {0, 0, 0}, y[3] = {0, 0, 0};
    swscanf_s(a.c_str(), L"%d.%d.%d", &x[0], &x[1], &x[2]);
    swscanf_s(b.c_str(), L"%d.%d.%d", &y[0], &y[1], &y[2]);
    for (int i = 0; i < 3; i++) if (x[i] != y[i]) return x[i] < y[i] ? -1 : 1;
    return 0;
}
static wstring product_version(const wstring& code) {
    wchar_t b[64]; DWORD n = 64;
    return MsiGetProductInfoW(code.c_str(), INSTALLPROPERTY_VERSIONSTRING, b, &n) == ERROR_SUCCESS ? wstring(b) : L"";
}
static std::vector<wstring> related(const wstring& upgrade) {
    std::vector<wstring> out;
    wchar_t b[39];
    for (DWORD i = 0; MsiEnumRelatedProductsW(upgrade.c_str(), 0, i, b) == ERROR_SUCCESS; i++) out.push_back(b);
    return out;
}
static wstring reg_str(const wstring& key, const wchar_t* name) {
    wchar_t b[1024]; DWORD n = sizeof b;
    return RegGetValueW(HKEY_CURRENT_USER, key.c_str(), name, RRF_RT_REG_SZ, nullptr, b, &n) == ERROR_SUCCESS ? wstring(b) : L"";
}

// ---------------------------------------------------------------- stopping the installed program first
// the engine of a data folder, asked through its own channel to stop (the frame's own way of speaking to it)
static bool engine_quit(const wstring& data) {
    string name, token;
    if (!read_file(data + L"\\run\\channel", name) || !read_file(data + L"\\run\\token", token)) return false;
    HANDLE h = CreateFileW(W(name).c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, 0, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    J hello = J::obj(); hello.set("v", 1); hello.set("id", 1); hello.set("op", "hello");
    J a = J::obj(); a.set("token", token); a.set("client", "setup"); a.set("client_version", VERSION);
    J mj = J::arr(); mj.push(1); a.set("majors", mj); hello.set("a", a);
    J q = J::obj(); q.set("v", 1); q.set("id", 2); q.set("op", "engine.quit");
    string s = dn::dump(hello) + "\n" + dn::dump(q) + "\n";
    DWORD put = 0;
    bool ok = WriteFile(h, s.data(), (DWORD)s.size(), &put, nullptr) != 0;
    char buf[4096]; DWORD got = 0;
    ReadFile(h, buf, sizeof buf, &got, nullptr);                   // the hello's answer; the quit follows it
    CloseHandle(h);
    token.assign(token.size(), '0');
    return ok;
}
// every process running from the program's folder: frames asked to quit by their message, engines by their channel;
// still running after 10 s: ended
static void stop_installed(const wstring& dir, const wstring& data) {
    if (dir.empty()) return;
    wstring d = dir; if (d.back() != L'\\') d += L'\\';
    std::vector<DWORD> pids;
    auto scan = [&]() {
        pids.clear();
        HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        PROCESSENTRY32W pe{sizeof pe};
        for (BOOL ok = Process32FirstW(snap, &pe); ok; ok = Process32NextW(snap, &pe)) {
            HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pe.th32ProcessID);
            if (!p) continue;
            wchar_t img[MAX_PATH * 2]; DWORD n = MAX_PATH * 2;
            if (QueryFullProcessImageNameW(p, 0, img, &n) && _wcsnicmp(img, d.c_str(), d.size()) == 0 && pe.th32ProcessID != GetCurrentProcessId())
                pids.push_back(pe.th32ProcessID);
            CloseHandle(p);
        }
        CloseHandle(snap);
    };
    scan();
    if (pids.empty()) return;
    log_line("SETUP", "the installed program is running: asked to stop (" + std::to_string(pids.size()) + (pids.size() == 1 ? " process)" : " processes)"));
    static std::vector<DWORD>* want; want = &pids;
    EnumWindows([](HWND h, LPARAM) -> BOOL {
        DWORD pid = 0; GetWindowThreadProcessId(h, &pid);
        for (DWORD x : *want) if (x == pid) PostMessageW(h, WM_DN_QUIT, 0, 0);
        return TRUE;
    }, 0);
    engine_quit(data);
    for (int i = 0; i < 100; i++) { Sleep(100); scan(); if (pids.empty()) return; }
    for (DWORD x : pids) { HANDLE p = OpenProcess(PROCESS_TERMINATE, FALSE, x); if (p) { TerminateProcess(p, 1); CloseHandle(p); } }
    log_line("SETUP", "the installed program did not stop in 10 s: ended");
}

// ---------------------------------------------------------------- Windows Installer's progress, to our page
static int g_pr_total = 0, g_pr_done = 0, g_pr_dir = 1;
static bool g_pr_on = false;
static double g_pr_last = -1;
static string g_msi_error;
static INT CALLBACK msi_ui(LPVOID, UINT type, MSIHANDLE rec) {
    UINT kind = type & 0xFF000000;
    if (kind == INSTALLMESSAGE_ERROR || kind == INSTALLMESSAGE_FATALEXIT) {
        wchar_t b[1024]; DWORD n = 1024;
        if (MsiFormatRecordW(0, rec, b, &n) == ERROR_SUCCESS) g_msi_error = U(b);
        return IDOK;                                              // no dialog: the page says it (IN-I4)
    }
    if (kind != INSTALLMESSAGE_PROGRESS || !rec) return 0;
    int f1 = MsiRecordGetInteger(rec, 1), f2 = MsiRecordGetInteger(rec, 2), f3 = MsiRecordGetInteger(rec, 3);
    if (f1 == 0) { g_pr_total = f2; g_pr_dir = f3 == 0 ? 1 : -1; g_pr_done = g_pr_dir > 0 ? 0 : f2; g_pr_on = true; }
    else if (f1 == 2 && g_pr_on && g_pr_total > 0) {
        g_pr_done += g_pr_dir * f2;
        double x = std::max(0.0, std::min(1.0, (double)g_pr_done / g_pr_total));
        if (x - g_pr_last >= 0.02 || x >= 1.0) { g_pr_last = x; J m = J::obj(); m.set("progress", x); setup_tell(m); }
    } else if (f1 == 3 && g_pr_on) g_pr_total += f2;
    return IDOK;
}
static UINT msi_run(const std::function<UINT()>& f) {
    g_pr_total = g_pr_done = 0; g_pr_on = false; g_pr_last = -1; g_msi_error.clear();
    MsiSetInternalUI(INSTALLUILEVEL_NONE, nullptr);
    MsiSetExternalUIRecord(msi_ui, INSTALLLOGMODE_PROGRESS | INSTALLLOGMODE_ERROR | INSTALLLOGMODE_FATALEXIT, nullptr, nullptr);
    return f();
}

// ---------------------------------------------------------------- the install
static void keep_installed_msi(const wstring& data, const wstring& msi, const wstring& version);   // 42.4b, below
static wstring programs_dir(const wstring& name) {
    PWSTR la = nullptr; wstring d;
    if (SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &la) == S_OK) { d = wstring(la) + L"\\Programs\\" + name; CoTaskMemFree(la); }
    return d;
}
static wstring default_data() {
    PWSTR la = nullptr; wstring d;
    if (SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &la) == S_OK) { d = wstring(la) + L"\\DeepNile"; CoTaskMemFree(la); }
    return d;
}
static void setup_work() {
    J m = J::obj();
    // a newer one already here: nothing is changed (9f)
    wstring have;
    for (auto& c : related(g_setup_upgrade)) { wstring v = product_version(c); if (have.empty() || vcmp(v, have) > 0) have = v; }
    if (!have.empty() && vcmp(have, g_setup_version) > 0) {
        m.set("state", "newer"); m.set("have", vstr(have)); m.set("this", vstr(g_setup_version)); setup_tell(m);
        log_line("SETUP", "a newer version is installed (" + vstr(have) + "): nothing changed"); g_work = false; return;
    }
    // room on the disk
    ULARGE_INTEGER freeb{}; wstring dir = programs_dir(g_setup_name);
    PWSTR la = nullptr; wstring root = L"C:\\";
    if (SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &la) == S_OK) { root = la; CoTaskMemFree(la); }
    GetDiskFreeSpaceExW(root.c_str(), &freeb, nullptr, nullptr);
    uint64_t free_b = g_test_free_mb >= 0 ? (uint64_t)g_test_free_mb << 20 : freeb.QuadPart;
    uint64_t need = g_setup_size + (64ull << 20);                  // the files, and room for Windows Installer's own work
    if (free_b < need) {
        m.set("state", "problem"); m.set("why", "disk"); m.set("need_mb", (double)((need - free_b + (1 << 20) - 1) >> 20)); setup_tell(m);
        log_line("SETUP", "not enough room on the disk: nothing changed"); g_work = false; return;
    }
    if (!have.empty()) { m.set("state", "update"); m.set("have", vstr(have)); m.set("this", vstr(g_setup_version)); setup_tell(m); }
    else { m.set("state", "installing"); setup_tell(m); }
    stop_installed(dir, g_target_data.empty() ? default_data() : g_target_data);
    UINT r = msi_run([] { return MsiInstallProductW(g_setup_msi.c_str(), L"REBOOT=ReallySuppress"); });
    log_line("SETUP", "Windows Installer answered " + std::to_string(r));
    J e = J::obj();
    if (r == ERROR_SUCCESS || r == ERROR_SUCCESS_REBOOT_REQUIRED) {
        e.set("state", "installed"); e.set("dir", U(dir));
        keep_installed_msi(g_target_data.empty() ? default_data() : g_target_data, g_setup_msi, g_setup_version);
    }
    else { e.set("state", "problem"); e.set("why", r == ERROR_INSTALL_ALREADY_RUNNING ? "busy" : "failed"); e.set("code", (double)r); e.set("text", g_msi_error); }
    setup_tell(e);
    g_work = false;
}
// the installed frame takes over at the same place: started in the background, it opens at our window's corner;
// our window closes once its window is shown (the two look like one window, 9d)
static void handover(const wstring& dir) {
    RECT r; GetWindowRect(g_wnd, &r);
    wstring cmd = L"\"" + dir + L"\\dn-shell.exe\" --background --open-at " + std::to_wstring(r.left) + L"," + std::to_wstring(r.top);
    if (!g_target_data.empty()) cmd += L" --data \"" + g_target_data + L"\"";
    if (g_test) cmd += L" --test";
    std::vector<wchar_t> b(cmd.begin(), cmd.end()); b.push_back(0);
    STARTUPINFOW si{sizeof si}; PROCESS_INFORMATION pi{};
    // its working folder its own: the setup's temporary folder must not be held by it, or it could not be taken away
    if (!CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, CREATE_BREAKAWAY_FROM_JOB, nullptr, dir.c_str(), &si, &pi) &&
        !CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, 0, nullptr, dir.c_str(), &si, &pi)) {
        log_line("SETUP", "the installed program could not be started"); return;
    }
    CloseHandle(pi.hThread);
    DWORD pid = pi.dwProcessId;
    AllowSetForegroundWindow(pid);
    for (int i = 0; i < 300; i++) {                                // its window shown: ours goes (at most 30 s)
        static DWORD want; want = pid; static bool seen; seen = false;
        EnumWindows([](HWND h, LPARAM) -> BOOL {
            DWORD p = 0; GetWindowThreadProcessId(h, &p);
            if (p == want && IsWindowVisible(h)) { seen = true; return FALSE; }
            return TRUE;
        }, 0);
        if (seen) break;
        if (WaitForSingleObject(pi.hProcess, 100) == WAIT_OBJECT_0) break;
    }
    CloseHandle(pi.hProcess);
    log_line("SETUP", "handed over to the installed program");
    PostMessageW(g_wnd, WM_CLOSE, 0, 0);
}

// ---------------------------------------------------------------- the removal
static wstring arp_key() { return L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + g_arpkey; }
static bool remove_tree(const wstring& p) {
    if (GetFileAttributesW(p.c_str()) == INVALID_FILE_ATTRIBUTES) return true;
    wstring from = p; from.push_back(0); from.push_back(0);
    SHFILEOPSTRUCTW op{}; op.wFunc = FO_DELETE; op.pFrom = from.c_str();
    op.fFlags = FOF_NO_UI;                                        // the owner chose it in our window; no Windows dialog
    return SHFileOperationW(&op) == 0 && !op.fAnyOperationsAborted;
}
static void remove_work(bool identity, bool conversations) {
    wstring code = reg_str(arp_key(), L"ProductCode"), dir = reg_str(arp_key(), L"InstallLocation");
    wstring data = g_target_data.empty() ? default_data() : g_target_data;
    J m = J::obj(); m.set("state", "removing"); setup_tell(m);
    if (!dir.empty() && dir.back() == L'\\') dir.pop_back();
    stop_installed(dir, data);
    UINT r = code.empty() ? ERROR_UNKNOWN_PRODUCT :
        msi_run([&] { return MsiConfigureProductExW(code.c_str(), INSTALLLEVEL_DEFAULT, INSTALLSTATE_ABSENT, L"REBOOT=ReallySuppress"); });
    log_line("REMOVE", "Windows Installer answered " + std::to_string(r));
    J e = J::obj(), gone = J::arr();
    if (r != ERROR_SUCCESS && r != ERROR_SUCCESS_REBOOT_REQUIRED) {
        e.set("state", "problem"); e.set("code", (double)r); e.set("text", g_msi_error); setup_tell(e); g_work = false; return;
    }
    gone.push("program"); gone.push("shortcuts"); gone.push("sign-in");
    // only the owner's own switches touch the data folder (IN-I3, P-I34)
    if (identity && conversations) { if (remove_tree(data)) { gone.push("identity"); gone.push("conversations"); } }
    else {
        if (identity && remove_tree(data + L"\\keys")) gone.push("identity");
        if (conversations && remove_tree(data + L"\\history")) {
            DeleteFileW((data + L"\\keys\\history.key").c_str());
            gone.push("conversations");
        }
    }
    log_line("REMOVE", "removed: the program" + string(identity ? ", the identity" : "") + string(conversations ? ", the conversations" : ""));
    e.set("state", "removed"); e.set("gone", gone); e.set("kept_in", U(data)); setup_tell(e);
    g_work = false;
}
// --remove: the removal runs from a copy of this program in the temporary folder, so that it can take the program's
// own folder; the copy takes the pages it needs with it
static int remove_relaunch(int argc, wchar_t** argv) {
    wchar_t tmp[MAX_PATH]; GetTempPathW(MAX_PATH, tmp);
    unsigned char rb[6]; BCryptGenRandom(nullptr, rb, 6, BCRYPT_USE_SYSTEM_PREFERRED_RNG);
    wchar_t tag[16]; swprintf(tag, 16, L"%02x%02x%02x%02x", rb[0], rb[1], rb[2], rb[3]);
    wstring dir = wstring(tmp) + L"DeepNile-remove-" + tag;
    CreateDirectoryW(dir.c_str(), nullptr);
    wchar_t self[MAX_PATH * 2]; GetModuleFileNameW(nullptr, self, MAX_PATH * 2);
    if (!CopyFileW(self, (dir + L"\\dn-shell.exe").c_str(), FALSE)) return 1;
    wstring from = g_ui; from.push_back(0); from.push_back(0);
    wstring to = dir + L"\\ui"; to.push_back(0); to.push_back(0);
    SHFILEOPSTRUCTW op{}; op.wFunc = FO_COPY; op.pFrom = from.c_str(); op.pTo = to.c_str(); op.fFlags = FOF_NO_UI;
    if (SHFileOperationW(&op) != 0) return 1;
    wstring cmd = L"\"" + dir + L"\\dn-shell.exe\" --remove-run " + g_arpkey + L" --ui \"" + dir + L"\\ui\" --data \"" + dir + L"\\data\"";
    if (!g_target_data.empty()) cmd += L" --remove-data \"" + g_target_data + L"\"";
    for (int i = 1; i < argc; i++) if (!wcscmp(argv[i], L"--test")) cmd += L" --test";
    wstring dp = arg_after(argc, argv, L"--debug-port"); if (!dp.empty()) cmd += L" --debug-port " + dp;
    std::vector<wchar_t> b(cmd.begin(), cmd.end()); b.push_back(0);
    STARTUPINFOW si{sizeof si}; PROCESS_INFORMATION pi{};
    if (!CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi)) return 1;
    AllowSetForegroundWindow(pi.dwProcessId);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return 0;
}
// the copy in the temporary folder goes when its window has closed: a quiet helper waits, then takes the folder
static void remove_self_later() {
    wchar_t self[MAX_PATH * 2]; GetModuleFileNameW(nullptr, self, MAX_PATH * 2);
    wstring dir = self; dir = dir.substr(0, dir.find_last_of(L'\\'));
    if (dir.find(L"DeepNile-remove-") == wstring::npos && dir.find(L"DeepNile-update-") == wstring::npos) return;     // only ever its own temporary copy
    wstring cmd = L"cmd.exe /d /c ping -n 4 127.0.0.1 >nul & rmdir /s /q \"" + dir + L"\"";
    std::vector<wchar_t> b(cmd.begin(), cmd.end()); b.push_back(0);
    STARTUPINFOW si{sizeof si}; si.dwFlags = STARTF_USESHOWWINDOW; si.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION pi{};
    wchar_t tmp[MAX_PATH]; GetTempPathW(MAX_PATH, tmp);              // it runs outside the folder it takes
    if (CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr, tmp, &si, &pi)) {
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    }
}
// section 38: this program's own entry in Windows' list (the one whose folder is this program's), for Settings' removal
static wstring own_arp_key() {
    wstring dir = exe_dir();
    HKEY k;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall", 0, KEY_READ, &k) != ERROR_SUCCESS) return L"";
    wstring found;
    for (DWORD i = 0; found.empty(); i++) {
        wchar_t name[256]; DWORD n = 256;
        if (RegEnumKeyExW(k, i, name, &n, nullptr, nullptr, nullptr, nullptr) != ERROR_SUCCESS) break;
        wstring key = wstring(L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\") + name;
        wstring loc = reg_str(key, L"InstallLocation"), un = reg_str(key, L"UninstallString");
        while (!loc.empty() && loc.back() == L'\\') loc.pop_back();
        if (!loc.empty() && _wcsicmp(loc.c_str(), dir.c_str()) == 0 && un.find(L"dn-shell.exe") != wstring::npos) found = name;
    }
    RegCloseKey(k);
    return found;
}
// ---------------------------------------------------------------- signed updates: the frame's part (section 42.4b)
// The frame decides the moment (the engine's update state on the state watch, and the computer calm), asks update.apply,
// and hands the plan to a copy of itself in the temporary folder, which installs it with no window and starts the
// installed program again. The engine checks every byte before any of this (tuf.h); the frame only moves files.
static const double UPD_GET = 999999995.0, UPD_APPLY = 999999996.0;
static string g_upd_state;                 // the engine's update state as last seen
static bool g_upd_waiting = false, g_upd_asked = false;
static int g_update_calm_s = 300;          // 5 minutes without input; a test's --update-calm-s
static wstring g_engine_args;              // a test's extra arguments for the engine this frame starts (--engine-args)
static bool g_upd_rollback = false, g_upd_show = false;   // show: the owner asked; the new version opens its window
static ULONGLONG g_upd_next = 0;           // after a refusal, nothing is asked before this (program-spec 91.7; round P81)
static wstring g_upd_msi, g_upd_to, g_upd_dir;

static bool write_atomic(const wstring& p, const string& d) {   // whole or not at all
    wstring tmp = p + L".tmp";
    HANDLE h = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    DWORD put = 0; BOOL ok = WriteFile(h, d.data(), (DWORD)d.size(), &put, nullptr) && put == d.size();
    FlushFileBuffers(h); CloseHandle(h);
    return ok && MoveFileExW(tmp.c_str(), p.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
}
// a file's SHA-256, read in pieces as Linux's sha256_file (91.2): an MSI is many MB. read_file is for small text files
// (it refuses one over 1 MiB and trims its end), so through it every MSI past 1 MiB was "unreadable" here and the setup
// never wrote installed.json (IN15 failed from the MSI's growth past 1 MiB after P22 until P89)
static string sha256_file_hex(const wstring& path) {
    HANDLE f = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr);
    if (f == INVALID_HANDLE_VALUE) return "";
    BCRYPT_ALG_HANDLE a = nullptr; BCRYPT_HASH_HANDLE h = nullptr; unsigned char out[32] = {};
    bool ok = false;
    if (BCryptOpenAlgorithmProvider(&a, BCRYPT_SHA256_ALGORITHM, nullptr, 0) == 0) {
        if (BCryptCreateHash(a, &h, nullptr, 0, nullptr, 0, 0) == 0) {
            std::vector<unsigned char> buf(1 << 20);
            DWORD got = 0;
            ok = true;
            for (;;) {
                if (!ReadFile(f, buf.data(), (DWORD)buf.size(), &got, nullptr)) { ok = false; break; }   // a read error
                if (got == 0) break;                                                                       // the end
                if (BCryptHashData(h, buf.data(), got, 0) != 0) { ok = false; break; }
            }
            ok = BCryptFinishHash(h, out, 32, 0) == 0 && ok;
            BCryptDestroyHash(h);
        }
        BCryptCloseAlgorithmProvider(a, 0);
    }
    CloseHandle(f);
    if (!ok) return "";
    static const char* x = "0123456789abcdef"; string s;
    for (unsigned char c : out) { s += x[c >> 4]; s += x[c & 15]; }
    return s;
}
// 42.4b: the setup keeps the MSI it installed, so that the first update has an N to go back to
static void keep_installed_msi(const wstring& data, const wstring& msi, const wstring& version) {
    string sha = sha256_file_hex(msi);
    if (sha.empty()) { log_line("SETUP", "the MSI could not be read to keep a copy"); return; }
    wstring up = data + L"\\updates", store = up + L"\\store";
    CreateDirectoryW(data.c_str(), nullptr); CreateDirectoryW(up.c_str(), nullptr); CreateDirectoryW(store.c_str(), nullptr);
    wstring kept = store + L"\\" + W(sha) + L".msi";
    if (!CopyFileW(msi.c_str(), kept.c_str(), FALSE)) { log_line("SETUP", "the MSI could not be kept"); return; }
    J j = J::obj(); j.set("version", U(version)); j.set("msi", U(kept));
    write_atomic(up + L"\\installed.json", dn::dump(j) + "\n");
    log_line("SETUP", "the installed MSI kept for a rollback (" + sha.substr(0, 12) + ")");
}
static wstring qarg(const wstring& a) {   // CommandLineToArgvW's rules
    if (!a.empty() && a.find_first_of(L" \t\"") == wstring::npos) return a;
    wstring o = L"\"";
    for (size_t i = 0; i < a.size(); i++) {
        size_t bs = 0; while (i < a.size() && a[i] == L'\\') { bs++; i++; }
        if (i == a.size()) { o.append(bs * 2, L'\\'); break; }
        if (a[i] == L'"') { o.append(bs * 2 + 1, L'\\'); o += L'"'; } else { o.append(bs, L'\\'); o += a[i]; }
    }
    return o + L"\"";
}
static wstring test_tail() {   // what a test passes on to the next frame
    wstring t;
    if (g_test) t += L" --test";
    if (!g_engine_args.empty()) t += L" --engine-args " + qarg(g_engine_args);
    if (g_test && g_update_calm_s != 300) t += L" --update-calm-s " + std::to_wstring(g_update_calm_s);
    return t;
}
// the copy in the temporary folder, given the plan; true when it started
static bool update_relaunch(const J& plan) {
    wchar_t tmp[MAX_PATH]; GetTempPathW(MAX_PATH, tmp);
    unsigned char rb[6]; BCryptGenRandom(nullptr, rb, 6, BCRYPT_USE_SYSTEM_PREFERRED_RNG);
    wchar_t tag[16]; swprintf(tag, 16, L"%02x%02x%02x%02x", rb[0], rb[1], rb[2], rb[3]);
    wstring dir = wstring(tmp) + L"DeepNile-update-" + tag;
    CreateDirectoryW(dir.c_str(), nullptr);
    wchar_t self[MAX_PATH * 2]; GetModuleFileNameW(nullptr, self, MAX_PATH * 2);
    if (!CopyFileW(self, (dir + L"\\dn-shell.exe").c_str(), FALSE)) { log_line("UPDATE", "the runner could not be copied"); return false; }
    wstring key = own_arp_key();
    wstring cmd = L"\"" + dir + L"\\dn-shell.exe\" --update-run --update-msi " + qarg(W(plan.str("msi"))) + L" --update-to " + qarg(W(plan.str("to"))) +
                  L" --update-arpkey " + qarg(key) + L" --update-dir " + qarg(exe_dir()) + L" --data " + qarg(g_data) + (plan.flag("rollback") ? L" --update-rollback" : L"") +
                  (g_upd_show ? L" --update-show" : L"") + test_tail();
    std::vector<wchar_t> b(cmd.begin(), cmd.end()); b.push_back(0);
    STARTUPINFOW si{sizeof si}; PROCESS_INFORMATION pi{};
    // its own job: it must outlive this frame, which is about to end
    if (!CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW | CREATE_BREAKAWAY_FROM_JOB, nullptr, tmp, &si, &pi) &&
        !CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr, tmp, &si, &pi)) { log_line("UPDATE", "the runner could not be started"); return false; }
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    log_line("UPDATE", string(plan.flag("rollback") ? "the rollback" : "the update") + " to " + plan.str("to") + " handed to the runner; the frame ends");
    return true;
}
// the frame's own requests to the engine (their answers never reach a page)
static bool pipe_write(const string& line);
static void upd_request(double id, const char* op) {
    J q = J::obj(); q.set("v", 1); q.set("id", id); q.set("op", op);
    pipe_write(dn::dump(q));
}
static void upd_seen(const J& u) {   // the engine's update object (update.get's answer or the watch's section)
    g_upd_state = u.str("state", ""); g_upd_waiting = u.flag("waiting");
    if (g_upd_state != "STAGED" && g_upd_state != "ROLLING_BACK") g_upd_asked = false;
}
static bool upd_calm() {
    bool away = !IsWindowVisible(g_wnd) || GetForegroundWindow() != g_wnd;
    if (!away) return false;
    if (g_update_calm_s <= 0) return true;
    LASTINPUTINFO li{sizeof li}; GetLastInputInfo(&li);
    return (GetTickCount() - li.dwTime) >= (DWORD)g_update_calm_s * 1000;
}
// every second (timer 36): a rollback at once; an update when the computer is calm
static void upd_tick() {
    if (g_mode != Mode::FRAME || g_es != EngineState::UP || g_upd_asked || GetTickCount64() < g_upd_next) return;
    static ULONGLONG last_poll = 0;   // the state asked again now and then: a page that watches no state brings no change
    if (GetTickCount64() - last_poll >= (g_test ? 2000ull : 30000ull)) { last_poll = GetTickCount64(); upd_request(UPD_GET, "update.get"); }
    bool go = g_upd_state == "ROLLING_BACK" || (g_upd_state == "STAGED" && !g_upd_waiting && upd_calm());
    if (!go || own_arp_key().empty()) return;     // P59: only an installed frame hands over
    g_upd_asked = true;
    upd_request(UPD_APPLY, "update.apply");
}
// "Restart to update" (42.4c): the owner asked; no calm moment is waited for, and the new version opens its window
static void upd_now() {
    if (g_mode != Mode::FRAME || g_es != EngineState::UP) return;
    log_line("UPDATE", "the owner asked to restart to update");
    if (own_arp_key().empty()) { log_line("UPDATE", "this program is not installed (no entry in Windows' list): an update can't be applied by it"); return; }
    g_upd_show = true; g_upd_asked = true;
    upd_request(UPD_APPLY, "update.apply");
}
// P59: at a start, the copies this program left in the temporary folder (a runner or a removal that did not end its
// own way: killed, a power cut) go, when older than 10 minutes and their program can be removed (one that runs stays)
static void sweep_old_copies() {
    wchar_t tmp[MAX_PATH]; if (!GetTempPathW(MAX_PATH, tmp)) return;
    FILETIME nowf; GetSystemTimeAsFileTime(&nowf);
    ULONGLONG now = ((ULONGLONG)nowf.dwHighDateTime << 32) | nowf.dwLowDateTime;
    int gone = 0, kept = 0;
    for (const wchar_t* pre : {L"DeepNile-update-", L"DeepNile-remove-"}) {
        WIN32_FIND_DATAW fd; HANDLE h = FindFirstFileW((wstring(tmp) + pre + L"*").c_str(), &fd);
        if (h == INVALID_HANDLE_VALUE) continue;
        do {
            if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || (fd.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT)) continue;
            ULONGLONG made = ((ULONGLONG)fd.ftLastWriteTime.dwHighDateTime << 32) | fd.ftLastWriteTime.dwLowDateTime;
            if (now < made || now - made < 10ull * 60 * 10000000) continue;          // 100 ns units
            wstring dir = wstring(tmp) + fd.cFileName, exe = dir + L"\\dn-shell.exe";
            if (GetFileAttributesW(exe.c_str()) != INVALID_FILE_ATTRIBUTES && !DeleteFileW(exe.c_str())) { kept++; continue; }   // it runs
            wstring from = dir; from.push_back(0); from.push_back(0);
            SHFILEOPSTRUCTW op{}; op.wFunc = FO_DELETE; op.pFrom = from.c_str(); op.fFlags = FOF_NO_UI;
            if (SHFileOperationW(&op) == 0 && GetFileAttributesW(dir.c_str()) == INVALID_FILE_ATTRIBUTES) gone++; else kept++;
        } while (FindNextFileW(h, &fd));
        FindClose(h);
    }
    if (gone || kept) log_line("START", "the temporary copies left before: " + std::to_string(gone) + " removed, " + std::to_string(kept) + " still in use");
}
// a line from the engine: the frame's own answers taken here; the update watch read and passed on. True when taken.
static void quit_all();
static bool upd_line(const J& m) {
    const J* re = m.get("re");
    if (re && re->is_num() && (re->n == UPD_GET || re->n == UPD_APPLY)) {
        if (re->n == UPD_GET) { if (m.flag("ok") && m.get("r")) upd_seen(*m.get("r")); return true; }
        if (m.flag("ok") && m.get("r") && update_relaunch(*m.get("r"))) { quit_all(); return true; }
        const J* er = m.get("err"); const J* ed = er ? er->get("d") : nullptr;   // the code and the engine's why (apply_after, waiting, ...)
        log_line("UPDATE", "update.apply: " + (er ? er->str("code") : string("not started")) + (ed && ed->is_obj() && !ed->str("why").empty() ? " (" + ed->str("why") + ")" : string()) + "; asked again later");
        g_upd_asked = false; g_upd_show = false;   // a refusal (apply_after, waiting, no_previous) is not asked again at the next second
        g_upd_next = GetTickCount64() + (ULONGLONG)std::max<long long>((long long)g_update_calm_s * 1000, g_test ? 5000 : 60000);
        return true;
    }
    if (m.str("ev") == "state.changed") if (const J* d = m.get("d")) if (const J* u = d->get("update")) upd_seen(*u);
    return false;
}
// the installed program started again by the runner, in the background unless the owner asked
static void update_start_again(const wstring& dir, const wstring& data) {
    wstring cmd = L"\"" + dir + L"\\dn-shell.exe\"" + (g_upd_show ? L"" : L" --background") + L" --data " + qarg(data) + test_tail();
    std::vector<wchar_t> b(cmd.begin(), cmd.end()); b.push_back(0);
    STARTUPINFOW si{sizeof si}; PROCESS_INFORMATION pi{};
    if (CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, CREATE_BREAKAWAY_FROM_JOB, nullptr, dir.c_str(), &si, &pi) ||
        CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, 0, nullptr, dir.c_str(), &si, &pi)) {
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess); log_line("UPDATE", "the installed program started again");
    } else log_line("UPDATE", "the installed program could not be started again");
}
// --update-run: the copy in the temporary folder, no window: install, write what happened, start the program again
static int update_run() {
    wstring data = g_data, dir = g_upd_dir;
    log_line("UPDATE", string(g_upd_rollback ? "the rollback" : "the update") + " to " + U(g_upd_to) + ": the runner starts");
    stop_installed(dir, data);
    UINT r;
    if (g_upd_rollback) {
        wstring code = reg_str(arp_key(), L"ProductCode");
        r = code.empty() ? ERROR_UNKNOWN_PRODUCT : msi_run([&] { return MsiConfigureProductExW(code.c_str(), INSTALLLEVEL_DEFAULT, INSTALLSTATE_ABSENT, L"REBOOT=ReallySuppress"); });
        log_line("UPDATE", "the newer version removed: Windows Installer answered " + std::to_string(r));
        if (r == ERROR_SUCCESS || r == ERROR_SUCCESS_REBOOT_REQUIRED) r = msi_run([&] { return MsiInstallProductW(g_upd_msi.c_str(), L"REBOOT=ReallySuppress"); });
    } else r = msi_run([&] { return MsiInstallProductW(g_upd_msi.c_str(), L"REBOOT=ReallySuppress"); });
    log_line("UPDATE", "Windows Installer answered " + std::to_string(r) + (g_msi_error.empty() ? "" : " (" + g_msi_error + ")"));
    J j = J::obj(); j.set("rollback", g_upd_rollback); j.set("code", (double)r); j.set("to", U(g_upd_to)); j.set("at", iso_now());
    CreateDirectoryW((data + L"\\updates").c_str(), nullptr);
    write_atomic(data + L"\\updates\\runner.json", dn::dump(j) + "\n");
    update_start_again(dir, data);
    remove_self_later();
    return r == ERROR_SUCCESS || r == ERROR_SUCCESS_REBOOT_REQUIRED ? 0 : 1;
}
// P59: a plan the runner can't use ends as every other: said, runner.json (1605, Windows Installer's unknown product),
// the program started again, the copy's folder removed
static int update_unusable() {
    log_line("UPDATE", string("the runner was given a plan it can't use (") + (g_upd_msi.empty() ? "no MSI" : g_upd_dir.empty() ? "no program folder" : "no entry in Windows' list") + "): nothing installed");
    J j = J::obj(); j.set("rollback", g_upd_rollback); j.set("code", 1605.0); j.set("to", U(g_upd_to)); j.set("at", iso_now());
    CreateDirectoryW((g_data + L"\\updates").c_str(), nullptr);
    write_atomic(g_data + L"\\updates\\runner.json", dn::dump(j) + "\n");
    if (!g_upd_dir.empty()) update_start_again(g_upd_dir, g_data);
    remove_self_later();
    return 1;
}

// the page's word for the installer and the removal
static void install_from_page(const string& what, const J& m) {
    if (what == "remove_info") {
        J r = J::obj(); r.set("shell", "remove_info"); r.set("installed", !own_arp_key().empty());
        to_page(dn::dump(r));
        return;
    }
    if (what == "remove_open") {                                  // 36's removal window, from this program's own folder
        wstring key = own_arp_key();
        if (key.empty()) return;
        wstring cmd = L"\"" + exe_dir() + L"\\dn-shell.exe\" --remove " + key;
        if (g_test) cmd += L" --test";
        if (!g_target_data.empty()) cmd += L" --remove-data \"" + g_target_data + L"\"";
        std::vector<wchar_t> b(cmd.begin(), cmd.end()); b.push_back(0);
        STARTUPINFOW si{sizeof si}; PROCESS_INFORMATION pi{};
        if (CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, 0, nullptr, exe_dir().c_str(), &si, &pi)) {
            AllowSetForegroundWindow(pi.dwProcessId); CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
            log_line("REMOVE", "the removal opened from Settings");
        }
        return;
    }
    if (what == "setup_start" && g_mode == Mode::SETUP && !g_work) { g_work = true; std::thread(setup_work).detach(); }
    else if (what == "setup_open" && g_mode == Mode::SETUP) handover(programs_dir(g_setup_name));
    else if (what == "remove_start" && g_mode == Mode::REMOVE && !g_work) {
        g_work = true; bool id = m.flag("identity"), cv = m.flag("conversations");
        std::thread([id, cv] { remove_work(id, cv); }).detach();
    }
    else if (what == "setup_info") {
        J r = J::obj();
        r.set("mode", g_mode == Mode::SETUP ? "setup" : "remove");
        r.set("version", vstr(g_setup_version)); r.set("name", vstr(g_mode == Mode::SETUP ? g_setup_name : g_arpkey));
        r.set("data", U(g_target_data.empty() ? default_data() : g_target_data));
        r.set("shell", "setup_info");
        to_page(dn::dump(r));
    }
}
