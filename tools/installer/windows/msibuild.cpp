// msibuild: DeepNile's MSI, made with Windows' own msi.dll and cabinet.dll (docs/program-spec.md 36). No WiX: no
// download, no maintenance fee. A per-user package: nothing needs an administrator (IN-I1).
//   msibuild --stage DIR --out FILE.msi --name NAME --version X.Y.Z --upgrade {GUID} --icon FILE.ico
//            [--manufacturer NAME] [--programs-dir NAME] [--run-name NAME] [--arp-key NAME] [--url-scheme NAME]
// DIR holds the program as installed (dn-shell.exe, dn-engine.exe, ui\...). Every directory is one component whose
// key path is a value under HKCU (Windows Installer's rule for a per-user profile, ICE38), with a RemoveFile row
// for its folder (ICE64); the start at sign-in and our own entry in Windows' list are rows of the Registry table, so
// the removal takes them too (IN-I2). The files go in one cabinet carried inside the package. The card's set's seven
// names leave the install folder with the program, and never with an upgrade (program-spec 97.5; IN25; below).
#include <windows.h>
#include <msi.h>
#include <msiquery.h>
#include <msidefs.h>
#include <fci.h>
#include <bcrypt.h>
#include <fcntl.h>
#include <io.h>
#include <sys/stat.h>
#include <cstdio>
#include <map>
#include <string>
#include <vector>
#pragma comment(lib, "msi.lib")
#pragma comment(lib, "cabinet.lib")
#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "rpcrt4.lib")

using std::string;
using std::wstring;

static wstring arg(int argc, wchar_t** argv, const wchar_t* n, const wstring& d = L"") {
    for (int i = 1; i + 1 < argc; i++) if (!wcscmp(argv[i], n)) return argv[i + 1];
    return d;
}
static string U(const wstring& w) {
    if (w.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    string s(n, 0); WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), &s[0], n, nullptr, nullptr); return s;
}
static int fail(const char* what, UINT r = 0) { fprintf(stderr, "msibuild: %s (%u)\n", what, r); return 1; }

// a GUID in the registry's form, from bytes (random, or a hash for the components' stable ids)
static wstring guid_of(const unsigned char b[16]) {
    unsigned char g[16]; memcpy(g, b, 16);
    g[6] = (g[6] & 0x0F) | 0x50; g[8] = (g[8] & 0x3F) | 0x80;   // version 5, the RFC variant
    wchar_t s[40];
    swprintf(s, 40, L"{%02X%02X%02X%02X-%02X%02X-%02X%02X-%02X%02X-%02X%02X%02X%02X%02X%02X}",
             g[0], g[1], g[2], g[3], g[4], g[5], g[6], g[7], g[8], g[9], g[10], g[11], g[12], g[13], g[14], g[15]);
    return s;
}
static wstring new_guid() { unsigned char b[16]; BCryptGenRandom(nullptr, b, 16, BCRYPT_USE_SYSTEM_PREFERRED_RNG); return guid_of(b); }
// a component keeps its id from version to version (the component rules): SHA-256 of the upgrade code and its name
static wstring stable_guid(const wstring& upgrade, const wstring& name) {
    string m = U(upgrade) + "|" + U(name);
    unsigned char h[32];
    BCryptHash(BCRYPT_SHA256_ALG_HANDLE, nullptr, 0, (PUCHAR)m.data(), (ULONG)m.size(), h, 32);
    return guid_of(h);
}

// ---------------------------------------------------------------- the staged files
struct Dir { wstring key, parent, name, rel; };
struct File { wstring key, dir, name, path; LONGLONG size; };
static std::vector<Dir> g_dirs;
static std::vector<File> g_files;
static std::map<wstring, int> g_short_n;

static wstring keyish(const wstring& s) {          // an identifier: letters, digits, dots and underscores
    wstring k;
    for (wchar_t c : s) k += (iswalnum(c) && c < 128) || c == L'.' || c == L'_' ? c : L'_';
    if (k.empty() || iswdigit(k[0])) k = L"_" + k;
    return k;
}
// "short|long" as the File and Directory tables want it, the short name unique in its folder
static wstring short_long(const wstring& dirkey, const wstring& name, bool is_dir) {
    size_t dot = name.rfind(L'.');
    wstring ext = (!is_dir && dot != wstring::npos) ? name.substr(dot + 1, 3) : L"";
    int n = ++g_short_n[dirkey];
    wchar_t s[16];
    swprintf(s, 16, is_dir ? L"DD%06d" : ext.empty() ? L"DN%06d" : L"DN%06d.%s", n, ext.c_str());
    wstring sn = s;
    for (auto& c : sn) c = towupper(c);
    return sn + L"|" + name;
}
static void walk(const wstring& abs, const wstring& rel, const wstring& dirkey) {
    WIN32_FIND_DATAW f;
    HANDLE h = FindFirstFileW((abs + L"\\*").c_str(), &f);
    if (h == INVALID_HANDLE_VALUE) return;
    std::vector<WIN32_FIND_DATAW> items;
    do { if (wcscmp(f.cFileName, L".") && wcscmp(f.cFileName, L"..")) items.push_back(f); } while (FindNextFileW(h, &f));
    FindClose(h);
    for (auto& it : items) {
        wstring name = it.cFileName, r = rel.empty() ? name : rel + L"\\" + name;
        if (it.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
            wstring k = L"D_" + keyish(r);
            g_dirs.push_back({k, dirkey, name, r});
            walk(abs + L"\\" + name, r, k);
        } else {
            LARGE_INTEGER sz; sz.LowPart = it.nFileSizeLow; sz.HighPart = (LONG)it.nFileSizeHigh;
            g_files.push_back({L"F" + std::to_wstring(g_files.size() + 1) + L"_" + keyish(name).substr(0, 60), dirkey, name, abs + L"\\" + name, sz.QuadPart});
        }
    }
}

// ---------------------------------------------------------------- the cabinet (cabinet.dll's FCI)
static FNFCIALLOC(c_alloc) { return HeapAlloc(GetProcessHeap(), 0, cb); }
static FNFCIFREE(c_free) { HeapFree(GetProcessHeap(), 0, memory); }
static FNFCIOPEN(c_open) {
    int fd = -1; _sopen_s(&fd, pszFile, oflag | _O_BINARY, _SH_DENYNO, pmode);
    if (fd == -1) *err = errno;
    return fd;
}
static FNFCIREAD(c_read) { int r = _read((int)hf, memory, cb); if (r == -1) *err = errno; return (UINT)r; }
static FNFCIWRITE(c_write) { int r = _write((int)hf, memory, cb); if (r == -1) *err = errno; return (UINT)r; }
static FNFCICLOSE(c_close) { int r = _close((int)hf); if (r) *err = errno; return r; }
static FNFCISEEK(c_seek) { long r = _lseek((int)hf, dist, seektype); if (r == -1) *err = errno; return r; }
static FNFCIDELETE(c_delete) { int r = remove(pszFile); if (r) *err = errno; return r; }
static FNFCIFILEPLACED(c_placed) { return 0; }
static FNFCIGETTEMPFILE(c_temp) {
    char dir[MAX_PATH]; GetTempPathA(MAX_PATH, dir);
    char name[MAX_PATH];
    if (!GetTempFileNameA(dir, "dnc", 0, name)) return FALSE;
    DeleteFileA(name);
    if (strlen(name) >= (size_t)cbTempName) return FALSE;
    strcpy_s(pszTempName, cbTempName, name);
    return TRUE;
}
static FNFCIGETNEXTCABINET(c_next) { return FALSE; }
static FNFCISTATUS(c_status) { return 0; }
static FNFCIGETOPENINFO(c_openinfo) {
    // the file's own date and attributes are not carried: the cabinet is made the same way every time
    *pdate = 0x5B79; *ptime = 0; *pattribs = _A_NAME_IS_UTF;
    wstring w; int n = MultiByteToWideChar(CP_UTF8, 0, pszName, -1, nullptr, 0); w.resize(n);
    MultiByteToWideChar(CP_UTF8, 0, pszName, -1, &w[0], n);
    int fd = -1; _wsopen_s(&fd, w.c_str(), _O_RDONLY | _O_BINARY, _SH_DENYNO, 0);
    if (fd == -1) *err = errno;
    return fd;
}
static bool make_cab(const string& cabpath) {
    CCAB cc{};
    cc.cb = 0x7FFFFFFF; cc.cbFolderThresh = 0x7FFFFFFF; cc.iCab = 1; cc.iDisk = 1; cc.setID = 0x444E;
    size_t slash = cabpath.find_last_of('\\');
    strcpy_s(cc.szCabPath, cabpath.substr(0, slash + 1).c_str());
    strcpy_s(cc.szCab, cabpath.substr(slash + 1).c_str());
    ERF erf{};
    HFCI h = FCICreate(&erf, c_placed, c_alloc, c_free, c_open, c_read, c_write, c_close, c_seek, c_delete, c_temp, &cc, nullptr);
    if (!h) return false;
    bool ok = true;
    for (auto& f : g_files) {
        string src = U(f.path), key = U(f.key);
        if (!FCIAddFile(h, &src[0], &key[0], FALSE, c_next, c_status, c_openinfo, (TCOMP)(tcompTYPE_LZX | tcompLZX_WINDOW_HI))) { ok = false; break; }
    }
    ok = ok && FCIFlushCabinet(h, FALSE, c_next, c_status);
    FCIDestroy(h);
    return ok;
}

// ---------------------------------------------------------------- the database
static MSIHANDLE g_db = 0;
static UINT sql(const wstring& q) {
    MSIHANDLE v = 0;
    UINT r = MsiDatabaseOpenViewW(g_db, q.c_str(), &v);
    if (r == ERROR_SUCCESS) { r = MsiViewExecute(v, 0); MsiViewClose(v); MsiCloseHandle(v); }
    if (r != ERROR_SUCCESS) fwprintf(stderr, L"msibuild: the query failed (%u): %s\n", r, q.c_str());
    return r;
}
// "#" and digits only: an integer (a cabinet carried inside the package is "#data.cab", a string)
static bool is_num(const wstring& x) {
    if (x.size() < 2 || x[0] != L'#') return false;
    for (size_t i = 1; i < x.size(); i++) if (!iswdigit(x[i]) && !(i == 1 && x[i] == L'-')) return false;
    return true;
}
// one row; each value a string, an integer written as "#n", or a null as "~"
static UINT row(const wstring& table, const std::vector<wstring>& cols, const std::vector<wstring>& vals) {
    wstring q = L"INSERT INTO `" + table + L"` (", qs;
    for (size_t i = 0; i < cols.size(); i++) { q += (i ? L", `" : L"`") + cols[i] + L"`"; qs += i ? L", ?" : L"?"; }
    q += L") VALUES (" + qs + L")";
    MSIHANDLE v = 0, rec = MsiCreateRecord((UINT)vals.size());
    for (size_t i = 0; i < vals.size(); i++) {
        const wstring& x = vals[i];
        if (x == L"~") MsiRecordSetStringW(rec, (UINT)i + 1, L"");
        else if (is_num(x)) MsiRecordSetInteger(rec, (UINT)i + 1, _wtoi(x.c_str() + 1));
        else MsiRecordSetStringW(rec, (UINT)i + 1, x.c_str());
    }
    UINT r = MsiDatabaseOpenViewW(g_db, q.c_str(), &v);
    if (r == ERROR_SUCCESS) { r = MsiViewExecute(v, rec); MsiViewClose(v); MsiCloseHandle(v); }
    MsiCloseHandle(rec);
    if (r != ERROR_SUCCESS) fwprintf(stderr, L"msibuild: a row of %s failed (%u)\n", table.c_str(), r);
    return r;
}
// a Registry row: every column a string as given, so a DWORD's "#n" stays "#n" in the Value column
static UINT reg_row(const wstring& id, const wstring& key, const wstring& name, const wstring& value, const wstring& comp) {
    MSIHANDLE v = 0, rec = MsiCreateRecord(6);
    MsiRecordSetStringW(rec, 1, id.c_str()); MsiRecordSetInteger(rec, 2, 1);          // 1: HKEY_CURRENT_USER
    MsiRecordSetStringW(rec, 3, key.c_str()); MsiRecordSetStringW(rec, 4, name.c_str());
    MsiRecordSetStringW(rec, 5, value.c_str()); MsiRecordSetStringW(rec, 6, comp.c_str());
    UINT r = MsiDatabaseOpenViewW(g_db, L"INSERT INTO `Registry` (`Registry`, `Root`, `Key`, `Name`, `Value`, `Component_`) VALUES (?, ?, ?, ?, ?, ?)", &v);
    if (r == ERROR_SUCCESS) { r = MsiViewExecute(v, rec); MsiViewClose(v); MsiCloseHandle(v); }
    MsiCloseHandle(rec);
    if (r != ERROR_SUCCESS) fwprintf(stderr, L"msibuild: the registry row %s failed (%u)\n", id.c_str(), r);
    return r;
}
static UINT stream_row(const wstring& table, const wstring& keycol, const wstring& datacol, const wstring& key, const wstring& file) {
    wstring q = L"INSERT INTO `" + table + L"` (`" + keycol + L"`, `" + datacol + L"`) VALUES (?, ?)";
    MSIHANDLE v = 0, rec = MsiCreateRecord(2);
    MsiRecordSetStringW(rec, 1, key.c_str());
    UINT r = MsiRecordSetStreamW(rec, 2, file.c_str());
    if (r == ERROR_SUCCESS) r = MsiDatabaseOpenViewW(g_db, q.c_str(), &v);
    if (r == ERROR_SUCCESS) { r = MsiViewExecute(v, rec); MsiViewClose(v); MsiCloseHandle(v); }
    MsiCloseHandle(rec);
    return r;
}

static const wchar_t* SCHEMA[] = {
    L"CREATE TABLE `Property` (`Property` CHAR(72) NOT NULL, `Value` LONGCHAR NOT NULL LOCALIZABLE PRIMARY KEY `Property`)",
    L"CREATE TABLE `Directory` (`Directory` CHAR(72) NOT NULL, `Directory_Parent` CHAR(72), `DefaultDir` CHAR(255) NOT NULL LOCALIZABLE PRIMARY KEY `Directory`)",
    L"CREATE TABLE `Component` (`Component` CHAR(72) NOT NULL, `ComponentId` CHAR(38), `Directory_` CHAR(72) NOT NULL, `Attributes` SHORT NOT NULL, `Condition` CHAR(255), `KeyPath` CHAR(72) PRIMARY KEY `Component`)",
    L"CREATE TABLE `Feature` (`Feature` CHAR(38) NOT NULL, `Feature_Parent` CHAR(38), `Title` CHAR(64) LOCALIZABLE, `Description` CHAR(255) LOCALIZABLE, `Display` SHORT, `Level` SHORT NOT NULL, `Directory_` CHAR(72), `Attributes` SHORT NOT NULL PRIMARY KEY `Feature`)",
    L"CREATE TABLE `FeatureComponents` (`Feature_` CHAR(38) NOT NULL, `Component_` CHAR(72) NOT NULL PRIMARY KEY `Feature_`, `Component_`)",
    L"CREATE TABLE `File` (`File` CHAR(72) NOT NULL, `Component_` CHAR(72) NOT NULL, `FileName` CHAR(255) NOT NULL LOCALIZABLE, `FileSize` LONG NOT NULL, `Version` CHAR(72), `Language` CHAR(20), `Attributes` SHORT, `Sequence` LONG NOT NULL PRIMARY KEY `File`)",
    L"CREATE TABLE `Media` (`DiskId` SHORT NOT NULL, `LastSequence` LONG NOT NULL, `DiskPrompt` CHAR(64) LOCALIZABLE, `Cabinet` CHAR(255), `VolumeLabel` CHAR(32), `Source` CHAR(72) PRIMARY KEY `DiskId`)",
    L"CREATE TABLE `Registry` (`Registry` CHAR(72) NOT NULL, `Root` SHORT NOT NULL, `Key` CHAR(255) NOT NULL LOCALIZABLE, `Name` CHAR(255) LOCALIZABLE, `Value` LONGCHAR LOCALIZABLE, `Component_` CHAR(72) NOT NULL PRIMARY KEY `Registry`)",
    L"CREATE TABLE `RemoveFile` (`FileKey` CHAR(72) NOT NULL, `Component_` CHAR(72) NOT NULL, `FileName` CHAR(255) LOCALIZABLE, `DirProperty` CHAR(72) NOT NULL, `InstallMode` SHORT NOT NULL PRIMARY KEY `FileKey`)",
    L"CREATE TABLE `Shortcut` (`Shortcut` CHAR(72) NOT NULL, `Directory_` CHAR(72) NOT NULL, `Name` CHAR(128) NOT NULL LOCALIZABLE, `Component_` CHAR(72) NOT NULL, `Target` CHAR(72) NOT NULL, `Arguments` CHAR(255), `Description` CHAR(255) LOCALIZABLE, `Hotkey` SHORT, `Icon_` CHAR(72), `IconIndex` SHORT, `ShowCmd` SHORT, `WkDir` CHAR(72) PRIMARY KEY `Shortcut`)",
    L"CREATE TABLE `Icon` (`Name` CHAR(72) NOT NULL, `Data` OBJECT NOT NULL PRIMARY KEY `Name`)",
    L"CREATE TABLE `Upgrade` (`UpgradeCode` CHAR(38) NOT NULL, `VersionMin` CHAR(20), `VersionMax` CHAR(20), `Language` CHAR(255), `Attributes` LONG NOT NULL, `Remove` CHAR(255), `ActionProperty` CHAR(72) NOT NULL PRIMARY KEY `UpgradeCode`, `VersionMin`, `VersionMax`, `Language`, `Attributes`)",
    L"CREATE TABLE `LaunchCondition` (`Condition` CHAR(255) NOT NULL, `Description` CHAR(255) NOT NULL LOCALIZABLE PRIMARY KEY `Condition`)",
    L"CREATE TABLE `CustomAction` (`Action` CHAR(72) NOT NULL, `Type` SHORT NOT NULL, `Source` CHAR(72), `Target` CHAR(255) PRIMARY KEY `Action`)",
    L"CREATE TABLE `InstallExecuteSequence` (`Action` CHAR(72) NOT NULL, `Condition` CHAR(255), `Sequence` SHORT PRIMARY KEY `Action`)",
    L"CREATE TABLE `InstallUISequence` (`Action` CHAR(72) NOT NULL, `Condition` CHAR(255), `Sequence` SHORT PRIMARY KEY `Action`)",
};

int wmain(int argc, wchar_t** argv) {
    wstring stage = arg(argc, argv, L"--stage"), out = arg(argc, argv, L"--out"), name = arg(argc, argv, L"--name", L"DeepNile");
    wstring version = arg(argc, argv, L"--version"), upgrade = arg(argc, argv, L"--upgrade"), icon = arg(argc, argv, L"--icon");
    wstring maker = arg(argc, argv, L"--manufacturer", L"DeepNile"), progdir = arg(argc, argv, L"--programs-dir", name);
    wstring runname = arg(argc, argv, L"--run-name", name), arpkey = arg(argc, argv, L"--arp-key", name);
    // program-spec 137.4: the scheme of a friend's invite link, registered for this user alone. The suite's own product
    // is given a scheme of its own, so a test install never takes the real one of the computer it runs on.
    wstring scheme = arg(argc, argv, L"--url-scheme", L"deepnile");
    for (wchar_t ch : scheme) if (!((ch >= L'a' && ch <= L'z') || (ch >= L'0' && ch <= L'9') || ch == L'-')) scheme.clear();
    if (scheme.empty()) { fwprintf(stderr, L"msibuild: --url-scheme takes small letters, digits and '-' only\n"); return 2; }
    // the suite's product: its shortcuts go in folders of its own install, never the user's Start menu or desktop
    bool test_shortcuts = false;
    for (int i = 1; i < argc; i++) if (!wcscmp(argv[i], L"--test-shortcuts")) test_shortcuts = true;
    wstring menu = test_shortcuts ? L"TESTMENU" : L"ProgramMenuFolder", desk = test_shortcuts ? L"TESTDESK" : L"DesktopFolder";
    if (stage.empty() || out.empty() || version.empty() || upgrade.size() != 38 || icon.empty())
        return fail("usage: --stage DIR --out FILE.msi --version X.Y.Z --upgrade {GUID} --icon FILE.ico [--name NAME]");
    wchar_t full[MAX_PATH * 4];
    GetFullPathNameW(stage.c_str(), MAX_PATH * 4, full, nullptr); stage = full;
    GetFullPathNameW(out.c_str(), MAX_PATH * 4, full, nullptr); out = full;

    walk(stage, L"", L"INSTALLDIR");
    if (g_files.empty()) return fail("the stage holds no file");
    LONGLONG total = 0; for (auto& f : g_files) total += f.size;

    string cab = U(out) + ".cab";
    DeleteFileA(cab.c_str());
    if (!make_cab(cab)) return fail("the cabinet could not be made");
    DeleteFileW(out.c_str());
    UINT r = MsiOpenDatabaseW(out.c_str(), MSIDBOPEN_CREATE, &g_db);
    if (r != ERROR_SUCCESS) return fail("the package could not be made", r);
    for (auto q : SCHEMA) if ((r = sql(q)) != ERROR_SUCCESS) return fail("a table could not be made", r);

    // properties: a per-user package (ALLUSERS not set: Windows Installer's per-user context, nothing machine-wide; its
    // MSIINSTALLPERUSER applies only to dual-purpose packages, so it is not set), its own list entry instead of the MSI's
    wstring product = new_guid();
    std::vector<std::pair<wstring, wstring>> props = {
        {L"ProductCode", product}, {L"ProductName", name}, {L"ProductVersion", version}, {L"Manufacturer", maker},
        {L"ProductLanguage", L"1033"}, {L"UpgradeCode", upgrade},
        {L"ARPSYSTEMCOMPONENT", L"1"}, {L"ARPNOMODIFY", L"1"}, {L"ARPNOREPAIR", L"1"}, {L"ARPPRODUCTICON", L"dn.ico"},
        {L"DISABLEADVTSHORTCUTS", L"1"}, {L"SecureCustomProperties", L"OLDERFOUND;NEWERFOUND"}, {L"INSTALLLEVEL", L"1"},
    };
    for (auto& p : props) if (row(L"Property", {L"Property", L"Value"}, {p.first, p.second})) return fail("Property");

    // folders: %LOCALAPPDATA%\Programs\<name>, the Start menu, the desktop
    if (row(L"Directory", {L"Directory", L"Directory_Parent", L"DefaultDir"}, {L"TARGETDIR", L"~", L"SourceDir"}) ||
        row(L"Directory", {L"Directory", L"Directory_Parent", L"DefaultDir"}, {L"LocalAppDataFolder", L"TARGETDIR", L"."}) ||
        row(L"Directory", {L"Directory", L"Directory_Parent", L"DefaultDir"}, {L"ProgramsDir", L"LocalAppDataFolder", L"PROGRA~1|Programs"}) ||
        row(L"Directory", {L"Directory", L"Directory_Parent", L"DefaultDir"}, {L"INSTALLDIR", L"ProgramsDir", short_long(L"ProgramsDir", progdir, true)}) ||
        row(L"Directory", {L"Directory", L"Directory_Parent", L"DefaultDir"}, {L"ProgramMenuFolder", L"TARGETDIR", L"."}) ||
        row(L"Directory", {L"Directory", L"Directory_Parent", L"DefaultDir"}, {L"DesktopFolder", L"TARGETDIR", L"."}))
        return fail("Directory");
    for (auto& d : g_dirs) if (row(L"Directory", {L"Directory", L"Directory_Parent", L"DefaultDir"}, {d.key, d.parent, short_long(d.parent, d.name, true)})) return fail("Directory");
    if (test_shortcuts && (row(L"Directory", {L"Directory", L"Directory_Parent", L"DefaultDir"}, {L"TESTMENU", L"INSTALLDIR", L"_menu"}) ||
                           row(L"Directory", {L"Directory", L"Directory_Parent", L"DefaultDir"}, {L"TESTDESK", L"INSTALLDIR", L"_desktop"})))
        return fail("Directory");

    // a component a folder, its key path a value under HKCU (ICE38), its folder removed with it (ICE64)
    wstring regbase = L"Software\\" + name + L"\\Installed";
    std::vector<wstring> dirkeys = {L"INSTALLDIR"};
    for (auto& d : g_dirs) dirkeys.push_back(d.key);
    for (auto& dk : dirkeys) {
        wstring comp = L"C_" + dk.substr(0, 60);
        if (row(L"Component", {L"Component", L"ComponentId", L"Directory_", L"Attributes", L"Condition", L"KeyPath"},
                {comp, stable_guid(upgrade, comp), dk, L"#4", L"~", L"R_" + comp}) ||        // 4: the key path is a registry value
            reg_row(L"R_" + comp, regbase, comp, L"1", comp) ||
            row(L"RemoveFile", {L"FileKey", L"Component_", L"FileName", L"DirProperty", L"InstallMode"}, {L"RF_" + comp, comp, L"~", dk, L"#2"}) ||
            row(L"FeatureComponents", {L"Feature_", L"Component_"}, {L"Main", comp}))
            return fail("Component");
    }
    // the files the program itself writes beside its own (update-trust-spec 3d: release-keys.txt, written after each verified
    // update check for the network's programs; program-spec 42): not the MSI's files, so named here to leave with it
    if (row(L"RemoveFile", {L"FileKey", L"Component_", L"FileName", L"DirProperty", L"InstallMode"}, {L"RF_RELKEYS", L"C_INSTALLDIR", L"release-keys.txt", L"INSTALLDIR", L"#2"}) ||
        row(L"RemoveFile", {L"FileKey", L"Component_", L"FileName", L"DirProperty", L"InstallMode"}, {L"RF_RELKEYST", L"C_INSTALLDIR", L"release-keys.txt.tmp", L"INSTALLDIR", L"#2"}))
        return fail("RemoveFile");
    // the card's set (program-spec 97.5 "The uninstall"; its Windows names: cuda-redistribution.md 2 and 4, 97.5a's CR4):
    // the engine's check puts these in the install folder, never the MSI, so they are named here to leave with the
    // program. Only the install folder ({bin}): the check's own copy in aside\cuda\ is the data folder's (IN-I3), and a
    // file of any other name is the check's to judge (a stray, 97.3 step 3). A major upgrade keeps the seven, and the
    // next start's check decides. Why it is done this way:
    //  - RemoveExistingProducts runs at 1450, between InstallValidate and InstallInitialize (below): the older product
    //    is removed whole, in a session of its own, before the newer one is installed. Its components then have no other
    //    client (the newer product, whose ids are the same, has not registered yet), so each one is removed and its
    //    RemoveFile rows run: rows tied to a component alone would take the set away at every update.
    //  - RemoveExistingProducts after InstallFinalize would keep the shared components (another client holds them), but
    //    a component here is a whole folder: a file a release drops would stay in it, and an unversioned file (msibuild
    //    writes no Version) whose modified time is past its creation is not replaced by Windows Installer's default file
    //    rules. Updates would stop being clean, so the early place stays.
    //  - So the seven rows take their folder from DnCudaDir, a private property (no command line can set it), which a
    //    type 51 action (a property set from text: no code runs) gives [INSTALLDIR] only when the product is removed
    //    (REMOVE="ALL") and not by an upgrade: Windows Installer sets UPGRADINGPRODUCTCODE in the session of a product
    //    that RemoveExistingProducts removes. A row whose folder property is not set is passed over, so the upgrade's
    //    removal leaves the seven where they are, and a real removal takes them (IN25 checks both on a real install).
    //    A verbose log notes "2756 2: DnCudaDir" in every session (a folder property with no value when CostFinalize
    //    looks, before the action): expected, not a fault. The upgrade's removal writes no FileRemove for the seven, and
    //    the real removal writes the seven (P90's logs).
    //  - The program's own way back to an older version (42.4b) is a removal and then an install: the set goes with the
    //    removal and the next start's check puts it back from the updates' store (97.5a), with no download.
    static const wchar_t* CUDA_NAMES[] = {L"ggml-cuda.dll", L"cudart64_12.dll", L"cublas64_12.dll", L"cublasLt64_12.dll",
                                          L"NVIDIA-LICENSE-cudart.txt", L"NVIDIA-LICENSE-cublas.txt", L"CCCL-LICENSE.txt"};
    for (auto n : CUDA_NAMES)
        if (row(L"RemoveFile", {L"FileKey", L"Component_", L"FileName", L"DirProperty", L"InstallMode"}, {L"RF_CUDA_" + keyish(n), L"C_INSTALLDIR", n, L"DnCudaDir", L"#2"}))
            return fail("RemoveFile (the card's set)");
    if (row(L"CustomAction", {L"Action", L"Type", L"Source", L"Target"}, {L"DnCudaDirOnRemove", L"#51", L"DnCudaDir", L"[INSTALLDIR]"}))
        return fail("CustomAction");
    // the shortcuts, the start at sign-in (section 35) and our own entry in Windows' list (its Uninstall opens our window)
    wstring sc = L"C_Shortcuts", shell_key;
    for (auto& f : g_files) if (f.dir == L"INSTALLDIR" && f.name == L"dn-shell.exe") shell_key = f.key;
    if (shell_key.empty()) return fail("the stage has no dn-shell.exe");
    wstring arp = L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + arpkey;
    wstring url_key = L"Software\\Classes\\" + scheme;   // 137.4
    std::vector<std::vector<wstring>> regs = {
        {L"R_Run", L"#1", L"Software\\Microsoft\\Windows\\CurrentVersion\\Run", runname, L"\"[INSTALLDIR]dn-shell.exe\" --background"},
        {L"R_ArpName", L"#1", arp, L"DisplayName", name},
        {L"R_ArpIcon", L"#1", arp, L"DisplayIcon", L"[INSTALLDIR]dn-shell.exe,0"},
        {L"R_ArpVer", L"#1", arp, L"DisplayVersion", version},
        {L"R_ArpPub", L"#1", arp, L"Publisher", maker},
        {L"R_ArpUn", L"#1", arp, L"UninstallString", L"\"[INSTALLDIR]dn-shell.exe\" --remove " + arpkey},   // our removal window
        {L"R_ArpLoc", L"#1", arp, L"InstallLocation", L"[INSTALLDIR]"},
        {L"R_ArpNoMod", L"#1", arp, L"NoModify", L"#1"},
        {L"R_ArpNoRep", L"#1", arp, L"NoRepair", L"#1"},
        {L"R_ArpSize", L"#1", arp, L"EstimatedSize", L"#" + std::to_wstring((long long)(total / 1024))},
        {L"R_ArpProduct", L"#1", arp, L"ProductCode", L"[ProductCode]"},
        // program-spec 137.4: HKCU/Software/Classes/<scheme>, so that Windows starts the frame with a pressed invite link
        // as `dn-shell --link "<address>"` (the frame takes these two words and no other: LK-I7). A row with no name
        // is the key's default value; "URL Protocol" has no value (an empty text is what marks the key as a scheme).
        // Rows of this component: the removal takes them with it (IN-I2).
        {L"R_UrlName", L"#1", url_key, L"", L"URL:" + name},
        {L"R_UrlProto", L"#1", url_key, L"URL Protocol", L""},
        {L"R_UrlIcon", L"#1", url_key + L"\\DefaultIcon", L"", L"\"[INSTALLDIR]dn-shell.exe\",0"},
        {L"R_UrlCmd", L"#1", url_key + L"\\shell\\open\\command", L"", L"\"[INSTALLDIR]dn-shell.exe\" --link \"%1\""},
    };
    if (row(L"Component", {L"Component", L"ComponentId", L"Directory_", L"Attributes", L"Condition", L"KeyPath"},
            {sc, stable_guid(upgrade, sc), L"INSTALLDIR", L"#4", L"~", L"R_Shortcuts"}) ||
        reg_row(L"R_Shortcuts", regbase, sc, L"1", sc) ||
        (test_shortcuts && (row(L"RemoveFile", {L"FileKey", L"Component_", L"FileName", L"DirProperty", L"InstallMode"}, {L"RF_TESTMENU", sc, L"~", L"TESTMENU", L"#2"}) ||
                            row(L"RemoveFile", {L"FileKey", L"Component_", L"FileName", L"DirProperty", L"InstallMode"}, {L"RF_TESTDESK", sc, L"~", L"TESTDESK", L"#2"}))) ||
        row(L"FeatureComponents", {L"Feature_", L"Component_"}, {L"Main", sc}))
        return fail("the shortcuts' component");
    for (auto& g : regs) if (reg_row(g[0], g[2], g[3], g[4], sc)) return fail("Registry");
    wstring scname = short_long(L"ProgramMenuFolder", name, false);
    for (auto& s : std::vector<std::vector<wstring>>{{L"S_Menu", menu}, {L"S_Desktop", desk}})
        if (row(L"Shortcut", {L"Shortcut", L"Directory_", L"Name", L"Component_", L"Target", L"Arguments", L"Description", L"Hotkey", L"Icon_", L"IconIndex", L"ShowCmd", L"WkDir"},
                {s[0], s[1], scname, sc, L"[#" + shell_key + L"]", L"~", name, L"~", L"dn.ico", L"#0", L"~", L"INSTALLDIR"})) return fail("Shortcut");
    if (row(L"Feature", {L"Feature", L"Feature_Parent", L"Title", L"Description", L"Display", L"Level", L"Directory_", L"Attributes"},
            {L"Main", L"~", name, name, L"#0", L"#1", L"INSTALLDIR", L"#0"})) return fail("Feature");

    // the files, in the cabinet's order
    int seq = 0;
    for (auto& f : g_files) {
        wstring comp = L"C_" + f.dir.substr(0, 60);
        if (row(L"File", {L"File", L"Component_", L"FileName", L"FileSize", L"Version", L"Language", L"Attributes", L"Sequence"},
                {f.key, comp, short_long(f.dir + L"/f", f.name, false), L"#" + std::to_wstring((long long)f.size), L"~", L"~", L"#16384", L"#" + std::to_wstring(++seq)}))
            return fail("File");
    }
    if (row(L"Media", {L"DiskId", L"LastSequence", L"DiskPrompt", L"Cabinet", L"VolumeLabel", L"Source"}, {L"#1", L"#" + std::to_wstring(seq), L"~", L"#data.cab", L"~", L"~"}))
        return fail("Media");
    if (stream_row(L"_Streams", L"Name", L"Data", L"data.cab", std::wstring(cab.begin(), cab.end())) != ERROR_SUCCESS) return fail("the cabinet's stream");
    if (stream_row(L"Icon", L"Name", L"Data", L"dn.ico", icon) != ERROR_SUCCESS) return fail("the icon");

    // upgrades: an older or the same version is removed first; a newer one stops the install
    if (row(L"Upgrade", {L"UpgradeCode", L"VersionMin", L"VersionMax", L"Language", L"Attributes", L"Remove", L"ActionProperty"},
            {upgrade, L"0.0.0", version, L"~", L"#768", L"~", L"OLDERFOUND"}) ||          // min and max inclusive
        row(L"Upgrade", {L"UpgradeCode", L"VersionMin", L"VersionMax", L"Language", L"Attributes", L"Remove", L"ActionProperty"},
            {upgrade, version, L"~", L"~", L"#2", L"~", L"NEWERFOUND"}) ||                  // only detect
        row(L"LaunchCondition", {L"Condition", L"Description"}, {L"NOT NEWERFOUND", L"A newer " + name + L" is already installed on this computer."}))
        return fail("Upgrade");

    struct A { const wchar_t* a; const wchar_t* c; int s; };
    const A exec[] = {
        // FindRelatedProducts before LaunchConditions: "NOT NEWERFOUND" needs its answer
        {L"FindRelatedProducts", nullptr, 25}, {L"LaunchConditions", nullptr, 100}, {L"CostInitialize", nullptr, 800},
        {L"FileCost", nullptr, 900}, {L"CostFinalize", nullptr, 1000},
        // the card's set's folder, once CostFinalize has resolved INSTALLDIR: only a real removal, never an upgrade's (above)
        {L"DnCudaDirOnRemove", L"REMOVE~=\"ALL\" AND NOT UPGRADINGPRODUCTCODE", 1010}, {L"MigrateFeatureStates", nullptr, 1200},
        {L"InstallValidate", nullptr, 1400}, {L"RemoveExistingProducts", nullptr, 1450}, {L"InstallInitialize", nullptr, 1500},
        {L"ProcessComponents", nullptr, 1600}, {L"UnpublishFeatures", nullptr, 1800}, {L"RemoveRegistryValues", nullptr, 2600},
        {L"RemoveShortcuts", nullptr, 3200}, {L"RemoveFiles", nullptr, 3500}, {L"RemoveFolders", nullptr, 3600},
        {L"CreateFolders", nullptr, 3700}, {L"InstallFiles", nullptr, 4000}, {L"CreateShortcuts", nullptr, 4500},
        {L"WriteRegistryValues", nullptr, 5000}, {L"RegisterUser", nullptr, 6000}, {L"RegisterProduct", nullptr, 6100},
        {L"PublishFeatures", nullptr, 6300}, {L"PublishProduct", nullptr, 6400}, {L"InstallFinalize", nullptr, 6600},
    };
    for (auto& x : exec) if (row(L"InstallExecuteSequence", {L"Action", L"Condition", L"Sequence"}, {x.a, x.c ? x.c : L"~", L"#" + std::to_wstring(x.s)})) return fail("InstallExecuteSequence");
    const A ui[] = {{L"FindRelatedProducts", nullptr, 25}, {L"LaunchConditions", nullptr, 100}, {L"CostInitialize", nullptr, 800},
                    {L"FileCost", nullptr, 900}, {L"CostFinalize", nullptr, 1000}, {L"MigrateFeatureStates", nullptr, 1200}, {L"ExecuteAction", nullptr, 1300}};
    for (auto& x : ui) if (row(L"InstallUISequence", {L"Action", L"Condition", L"Sequence"}, {x.a, L"~", L"#" + std::to_wstring(x.s)})) return fail("InstallUISequence");

    // the summary: an x64 package, compressed, long names, its own package code
    MSIHANDLE si = 0;
    if ((r = MsiGetSummaryInformationW(g_db, nullptr, 20, &si)) != ERROR_SUCCESS) return fail("the summary", r);
    FILETIME ft{};
    MsiSummaryInfoSetPropertyW(si, PID_CODEPAGE, VT_I2, 1252, &ft, nullptr);
    MsiSummaryInfoSetPropertyW(si, PID_TITLE, VT_LPSTR, 0, &ft, L"Installation Database");
    MsiSummaryInfoSetPropertyW(si, PID_SUBJECT, VT_LPSTR, 0, &ft, name.c_str());
    MsiSummaryInfoSetPropertyW(si, PID_AUTHOR, VT_LPSTR, 0, &ft, maker.c_str());
    MsiSummaryInfoSetPropertyW(si, PID_TEMPLATE, VT_LPSTR, 0, &ft, L"x64;1033");
    MsiSummaryInfoSetPropertyW(si, PID_REVNUMBER, VT_LPSTR, 0, &ft, new_guid().c_str());
    MsiSummaryInfoSetPropertyW(si, PID_PAGECOUNT, VT_I4, 500, &ft, nullptr);
    MsiSummaryInfoSetPropertyW(si, PID_WORDCOUNT, VT_I4, 2, &ft, nullptr);
    MsiSummaryInfoSetPropertyW(si, PID_SECURITY, VT_I4, 2, &ft, nullptr);
    MsiSummaryInfoSetPropertyW(si, PID_APPNAME, VT_LPSTR, 0, &ft, L"msibuild (DeepNile)");
    r = MsiSummaryInfoPersist(si);
    MsiCloseHandle(si);
    if (r != ERROR_SUCCESS) return fail("the summary could not be written", r);
    if ((r = MsiDatabaseCommit(g_db)) != ERROR_SUCCESS) return fail("the package could not be written", r);
    MsiCloseHandle(g_db);
    DeleteFileA(cab.c_str());
    printf("built %s: %zu files in %zu folders, %lld bytes, product %s\n", U(out).c_str(), g_files.size(), g_dirs.size() + 1, total, U(product).c_str());
    return 0;
}
