// dn-shell: the DeepNile window's frame on Windows (round P5; docs/program-spec.md 27). A small native window around
// the system's WebView2. It serves the interface from its own folder as https://app.deepnile/, refuses every other
// address, and owns the one channel to the engine: the page never sees the token (P-I1). The founder's choice of
// 24 Nov: our own frame for each system, not Tauri.
//
//   dn-shell [--data DIR] [--ui DIR] [--engine PATH] [--page PATH] [--test --debug-port N]
//   dn-shell --link ADDRESS   a friend's invite link handed over by Windows (sections 137 and 140: nine digits, or a
//                             keyed invite's text; 139 bytes read at most), or the Credits place's address link
//                             (section 142: 40 hexadecimal characters): these two words and no other. A test names
//                             the data folder, and the port its page is read through, by the environment alone
//                             (DN_TEST_LINK_DATA, DN_TEST_LINK_PORT)
//
// Exit codes: 0 the window closed (or a first window was brought forward); 3 no WebView2 runtime; 1 anything else.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <bcrypt.h>
#include <dwmapi.h>
#include <sddl.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <shlwapi.h>
#include <shellapi.h>
#include <wrl.h>

#include <algorithm>
#include <atomic>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "WebView2.h"
#include "WebView2EnvironmentOptions.h"
#include "../../../engine/json.h"
#include "../../../engine/link.h"          // the links from outside, their one reader (sections 137, 140, 142)

#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "dwmapi.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "shlwapi.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "oleaut32.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "version.lib")
#pragma comment(lib, "gdi32.lib")

using Microsoft::WRL::Callback;
using Microsoft::WRL::ComPtr;
using dn::J;
using std::string;
using std::wstring;

static const char* VERSION = "0.1.26";
static const char* ROUND = "P145";
static const wchar_t* HOST = L"app.deepnile";
static const UINT WM_APP_LINE = WM_APP + 1, WM_APP_STATE = WM_APP + 2, WM_APP_TRAY = WM_APP + 3;
static UINT WM_DN_SHOW = 0, WM_DN_QUIT = 0, WM_TASKBAR = 0;   // registered: a second start, the removal, Explorer's restart

// ---------------------------------------------------------------- helpers

static wstring W(const string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    wstring w(n, 0); MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), &w[0], n); return w;
}
static string U(const wstring& w) {
    if (w.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    string s(n, 0); WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), &s[0], n, nullptr, nullptr); return s;
}
static string iso_now() {
    SYSTEMTIME t; GetSystemTime(&t); char b[40];
    snprintf(b, sizeof b, "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
    return b;
}
static string sha16(const string& d) {
    unsigned char o[32];
    if (!BCRYPT_SUCCESS(BCryptHash(BCRYPT_SHA256_ALG_HANDLE, nullptr, 0, (PUCHAR)d.data(), (ULONG)d.size(), o, 32))) return "0000000000000000";
    static const char* h = "0123456789abcdef"; string s;
    for (int i = 0; i < 8; i++) { s += h[o[i] >> 4]; s += h[o[i] & 15]; }
    return s;
}
static bool read_file(const wstring& p, string& out) {
    HANDLE h = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, 0, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER sz; GetFileSizeEx(h, &sz);
    if (sz.QuadPart > (1 << 20)) { CloseHandle(h); return false; }
    out.resize((size_t)sz.QuadPart); DWORD got = 0;
    bool ok = out.empty() || (ReadFile(h, &out[0], (DWORD)out.size(), &got, nullptr) && got == out.size());
    CloseHandle(h);
    while (!out.empty() && (out.back() == '\n' || out.back() == '\r' || out.back() == ' ')) out.pop_back();
    return ok;
}
static wstring arg_after(int argc, wchar_t** argv, const wchar_t* n) { for (int i = 1; i + 1 < argc; i++) if (!wcscmp(argv[i], n)) return argv[i + 1]; return L""; }
static bool has_arg(int argc, wchar_t** argv, const wchar_t* n) { for (int i = 1; i < argc; i++) if (!wcscmp(argv[i], n)) return true; return false; }
static wstring exe_dir() { wchar_t b[MAX_PATH * 2]; GetModuleFileNameW(nullptr, b, MAX_PATH * 2); PathRemoveFileSpecW(b); return b; }

// ---------------------------------------------------------------- the frame's state

static wstring g_data, g_ui, g_engine_exe, g_page = L"main/index.html";
static bool g_test = false;
static bool g_background = false;            // section 35: started at sign-in, the window ready and hidden
static bool g_hidden = false;
static bool g_open_at = false;               // section 36: the installer hands over; the window opens where its was
static POINT g_open_pt{0, 0};
static void view_rest();
static void show_window();
static int g_debug_port = 0;
static HWND g_wnd = nullptr;
static ComPtr<ICoreWebView2Environment> g_env;
static ComPtr<ICoreWebView2Controller> g_ctl;
static ComPtr<ICoreWebView2> g_view;
static uint64_t g_t0 = 0;
static bool g_shown = false;
static bool g_sys_dark = false;
static COLORREF g_bar = RGB(0xF4, 0xF6, 0xFB);   // the page's bar colour (it says which); tokens.json's ground-2 until then
static bool g_active = true;
static std::mutex g_log_mu;

static void log_line(const string& kind, const string& text) {
    std::lock_guard<std::mutex> g(g_log_mu);
    SYSTEMTIME t; GetSystemTime(&t); char day[16]; snprintf(day, sizeof day, "%04d-%02d-%02d", t.wYear, t.wMonth, t.wDay);
    wstring p = g_data + L"\\logs\\shell-" + W(day) + L".log";
    CreateDirectoryW((g_data + L"\\logs").c_str(), nullptr);
    HANDLE h = CreateFileW(p.c_str(), FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    string s = iso_now() + " " + kind + " " + text + "\n"; DWORD put;
    WriteFile(h, s.data(), (DWORD)s.size(), &put, nullptr);
    CloseHandle(h);
}

// ---------------------------------------------------------------- the channel to the engine (section 4; the frame's side)

enum class EngineState { DOWN, CONNECTING, UP, UPDATE };
static std::atomic<EngineState> g_es{EngineState::DOWN};
static HANDLE g_pipe = INVALID_HANDLE_VALUE;
static std::mutex g_pipe_mu;
static std::atomic<bool> g_quit{false};

static void post_state() { PostMessageW(g_wnd, WM_APP_STATE, 0, 0); }
static void post_line(const string& line) { PostMessageW(g_wnd, WM_APP_LINE, 0, (LPARAM) new string(line)); }

static bool pipe_write(const string& line) {
    std::lock_guard<std::mutex> g(g_pipe_mu);
    if (g_pipe == INVALID_HANDLE_VALUE) return false;
    OVERLAPPED ov{}; ov.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    string s = line + "\n"; size_t off = 0; bool ok = true;
    while (off < s.size()) {
        DWORD n = 0; ResetEvent(ov.hEvent);
        BOOL r = WriteFile(g_pipe, s.data() + off, (DWORD)std::min<size_t>(s.size() - off, 1 << 16), &n, &ov);
        if (!r && GetLastError() != ERROR_IO_PENDING) { ok = false; break; }
        if (!GetOverlappedResult(g_pipe, &ov, &n, TRUE)) { ok = false; break; }
        off += n;
    }
    CloseHandle(ov.hEvent);
    return ok;
}

// problem reports (docs/problems-spec.md 2): the frame's two faults go to the engine as report.note, held until it is
// up (ten at most); the engine queues them only while the owner's switch is on
static std::mutex g_note_mu;
static std::vector<string> g_notes;
static void frame_note(const J& a) {
    J q = J::obj(); q.set("v", 1); q.set("id", 999999998); q.set("op", "report.note"); q.set("a", a);
    std::lock_guard<std::mutex> g(g_note_mu);
    if (g_es == EngineState::UP && pipe_write(dn::dump(q))) return;
    if (g_notes.size() < 10) g_notes.push_back(dn::dump(q));
}
static void notes_flush() {
    std::lock_guard<std::mutex> g(g_note_mu);
    for (auto& s : g_notes) pipe_write(s);
    g_notes.clear();
}

// program-spec 95.5: the frame watches the pairing on its own. Its device.pair.get (its own id, beside 999999995 to
// 999999999) subscribes it to the device.pair events (92.1); asked after each hello answered, so again on every new
// channel. Its answer and its watch's events are the frame's (pair_line), never the page's.
static const double PAIR_GET = 999999994.0;
static void pair_ask() {
    J q = J::obj(); q.set("v", 1); q.set("id", PAIR_GET); q.set("op", "device.pair.get");
    pipe_write(dn::dump(q));
}
// 95.5: the frame's own ids are its own: a page's request with an id of 999999990 or more is refused bad_request by the
// frame and never reaches the engine, so no answer of the page's can be taken as the frame's
static const double OWN_IDS = 999999990.0;
// 95.5 (added 3 Dec 11:50): a refused get (the terms not yet agreed) is asked again every 30 s until it is answered, and
// at once when the page's own legal.agree is answered ok. Kept on the window's thread (pair_line, from_page, timer 36).
static ULONGLONG g_pair_due = 0;             // the refused get is asked again at this moment; 0: none
static string g_pair_said;                   // the refusal's code logged since the get was last answered (once each)
static std::vector<double> g_agree_ids;      // the page's legal.agree requests sent and not yet answered (8 at most)

// the reader: says hello itself, keeps the hello's reply, passes every other line to the page as it came
static void upd_request(double id, const char* op);   // signed updates (42.4b; install.inc)
static void channel_loop() {
    while (!g_quit) {
        string name, token;
        if (!read_file(g_data + L"\\run\\channel", name) || !read_file(g_data + L"\\run\\token", token)) {
            if (g_es != EngineState::DOWN) { g_es = EngineState::DOWN; post_state(); }
            Sleep(500); continue;
        }
        HANDLE h = CreateFileW(W(name).c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, nullptr);
        if (h == INVALID_HANDLE_VALUE) {
            if (g_es != EngineState::DOWN) { g_es = EngineState::DOWN; post_state(); }
            Sleep(500); continue;
        }
        { std::lock_guard<std::mutex> g(g_pipe_mu); g_pipe = h; }
        J hello = J::obj(); hello.set("v", 1); hello.set("id", 0); hello.set("op", "hello");
        J a = J::obj(); a.set("token", token); a.set("client", "shell"); a.set("client_version", VERSION);
        J mj = J::arr(); mj.push(1); a.set("majors", mj); hello.set("a", a);
        pipe_write(dn::dump(hello));
        token.assign(token.size(), '0');     // the token is not kept past its one use
        OVERLAPPED ov{}; ov.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        std::vector<char> buf(1 << 16); string acc; bool said_hello = false;
        while (!g_quit) {
            DWORD n = 0; ResetEvent(ov.hEvent);
            BOOL r = ReadFile(h, buf.data(), (DWORD)buf.size(), &n, &ov);
            if (!r && GetLastError() != ERROR_IO_PENDING) break;
            while (!g_quit && WaitForSingleObject(ov.hEvent, 200) == WAIT_TIMEOUT) {}
            if (g_quit) { CancelIoEx(h, &ov); break; }
            if (!GetOverlappedResult(h, &ov, &n, FALSE) || n == 0) break;
            acc.append(buf.data(), n);
            size_t s = 0, k;
            while ((k = acc.find('\n', s)) != string::npos) {
                string line = acc.substr(s, k - s); s = k + 1;
                if (!said_hello) {
                    J m;
                    if (dn::parse(line, m) && m.is_obj() && m.get("re") && m.get("re")->is_num() && m.num("re", -1) == 0) {
                        said_hello = true;
                        if (m.flag("ok")) { g_es = EngineState::UP; log_line("ENGINE", "up"); notes_flush(); upd_request(999999995.0, "update.get"); pair_ask(); }
                        else { const J* e = m.get("err"); g_es = (e && e->str("code") == "needs_update") ? EngineState::UPDATE : EngineState::DOWN; log_line("ENGINE", "hello refused: " + (e ? e->str("code") : string("?"))); }
                        post_state();
                        continue;
                    }
                }
                post_line(line);
            }
            acc.erase(0, s);
        }
        CloseHandle(ov.hEvent);
        { std::lock_guard<std::mutex> g(g_pipe_mu); CloseHandle(g_pipe); g_pipe = INVALID_HANDLE_VALUE; }
        if (!g_quit && g_es != EngineState::DOWN) { g_es = EngineState::DOWN; log_line("ENGINE", "the channel ended"); post_state(); }
        Sleep(300);
    }
}

// F01: the page asked to start the engine; it outlives the window (section 2: closing a window ends nothing)
static wstring g_engine_args_early;   // --engine-args (tests only): appended to the engine's command line
static bool start_engine() {
    wstring cmd = L"\"" + g_engine_exe + L"\" --data \"" + g_data + L"\"" + (g_engine_args_early.empty() ? L"" : L" " + g_engine_args_early);
    std::vector<wchar_t> b(cmd.begin(), cmd.end()); b.push_back(0);
    STARTUPINFOW si{sizeof si}; PROCESS_INFORMATION pi{};
    BOOL ok = CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB, nullptr, nullptr, &si, &pi);
    if (!ok) ok = CreateProcessW(nullptr, b.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, nullptr, nullptr, &si, &pi);
    if (!ok) { log_line("ENGINE", "could not be started (error " + std::to_string(GetLastError()) + ")"); return false; }
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    log_line("ENGINE", "started by the page's request, pid " + std::to_string(pi.dwProcessId));
    return true;
}

// ---------------------------------------------------------------- the page: messages both ways

static void to_page(const string& json) { if (g_view) g_view->PostWebMessageAsJson(W(json).c_str()); }
static void to_fly(const string& json);
static void tell_state() {                         // the frame's own word goes to both pages (section 39)
    J m = J::obj(); m.set("shell", "engine");
    EngineState s = g_es;
    m.set("state", s == EngineState::UP ? "up" : s == EngineState::UPDATE ? "update" : "down");
    to_page(dn::dump(m));
    to_fly(dn::dump(m));
}
static void tell_window() {
    J m = J::obj(); m.set("shell", "window"); m.set("maximized", IsZoomed(g_wnd) != 0); m.set("active", g_active);
    to_page(dn::dump(m));
}
static void refuse(const J& id, const char* code, const char* key) {
    J m = J::obj(); m.set("v", 1); m.set("re", id); m.set("ok", false);
    J e = J::obj(); e.set("code", code); e.set("key", key); e.set("d", J::obj()); m.set("err", e);
    to_page(dn::dump(m));
}
static void set_title_theme(bool dark) {
    BOOL d = dark ? TRUE : FALSE;
    DwmSetWindowAttribute(g_wnd, 20 /* DWMWA_USE_IMMERSIVE_DARK_MODE */, &d, sizeof d);
    ComPtr<ICoreWebView2Controller2> c2;
    if (g_ctl && SUCCEEDED(g_ctl.As(&c2))) {
        COREWEBVIEW2_COLOR c = dark ? COREWEBVIEW2_COLOR{255, 0x0E, 0x11, 0x16} : COREWEBVIEW2_COLOR{255, 0xFF, 0xFF, 0xFF};   // tokens.json's ground
        c2->put_DefaultBackgroundColor(c);
    }
}
// ---------------------------------------------------------------- copying the recovery words (section 31)

static const UINT_PTR TIMER_CLIP = 31;
static DWORD g_clip_seq = 0;                 // the clipboard's sequence number right after our copy; 0: none of ours
static UINT g_clip_ms = 60000;               // the wipe; --test-clip-ms makes it sooner in a test

static bool clip_open() {                    // another program may hold it open a moment: five tries, 20 ms apart
    for (int i = 0; i < 5; i++) { if (OpenClipboard(g_wnd)) return true; Sleep(20); }
    return false;
}
static bool clip_mark(const wchar_t* name, DWORD v) {
    UINT f = RegisterClipboardFormatW(name);
    HGLOBAL g = f ? GlobalAlloc(GMEM_MOVEABLE, sizeof v) : nullptr;
    if (!g) return false;
    *(DWORD*)GlobalLock(g) = v; GlobalUnlock(g);
    if (!SetClipboardData(f, g)) { GlobalFree(g); return false; }
    return true;
}
// the words as Unicode text with Windows' three marks: out of the clipboard history, out of the cloud clipboard,
// skipped by monitors that honour it (C-I2). Never the words without the marks.
static bool copy_secret(const string& text) {
    wstring w = W(text);
    if (w.empty() || w.size() > 1000) return false;
    if (!clip_open()) return false;
    bool ok = EmptyClipboard() != 0;
    if (ok) {
        size_t n = (w.size() + 1) * sizeof(wchar_t);
        HGLOBAL g = GlobalAlloc(GMEM_MOVEABLE, n);
        ok = g != nullptr;
        if (ok) { memcpy(GlobalLock(g), w.c_str(), n); GlobalUnlock(g); if (!SetClipboardData(CF_UNICODETEXT, g)) { GlobalFree(g); ok = false; } }
    }
    ok = ok && clip_mark(L"ExcludeClipboardContentFromMonitorProcessing", 0) && clip_mark(L"CanIncludeInClipboardHistory", 0)
            && clip_mark(L"CanUploadToCloudClipboard", 0);
    if (!ok) EmptyClipboard();
    CloseClipboard();
    SecureZeroMemory(&w[0], w.size() * sizeof(wchar_t));
    if (!ok) { log_line("CLIP", "not copied"); return false; }
    g_clip_seq = GetClipboardSequenceNumber();
    SetTimer(g_wnd, TIMER_CLIP, g_clip_ms, nullptr);
    log_line("CLIP", "copied " + std::to_string(text.size()) + " characters");
    return true;
}
// empties the clipboard only while it still holds our copy (C-I3); anything copied after it is left
static void wipe_secret(const char* why, bool closing) {
    if (!g_clip_seq) return;
    KillTimer(g_wnd, TIMER_CLIP);
    if (!clip_open()) {
        if (!closing && GetClipboardSequenceNumber() == g_clip_seq) { SetTimer(g_wnd, TIMER_CLIP, 250, nullptr); return; }   // held a moment: again soon
        log_line("CLIP", closing ? "left (the clipboard was held at the close)" : "left (replaced)");
        g_clip_seq = 0; return;
    }
    // a window being destroyed has already lost the clipboard's ownership (Windows disowns it before WM_DESTROY), so
    // at the close no owner counts as ours while the sequence number is still the copy's
    HWND owner = GetClipboardOwner();
    bool ours = GetClipboardSequenceNumber() == g_clip_seq && (owner == g_wnd || (closing && owner == nullptr));
    if (ours) EmptyClipboard();
    CloseClipboard();
    g_clip_seq = 0;
    log_line("CLIP", ours ? string("wiped (") + why + ")" : "left (replaced)");
    if (!closing) { J m = J::obj(); m.set("shell", "copied"); m.set("wiped", ours); to_page(dn::dump(m)); }
}

// ---------------------------------------------------------------- the recovery sheet (section 32)

static bool g_sheet_busy = false;            // the save window is open, or a PDF is being written: one at a time
static wstring g_sheet_cloud;                // a place inside OneDrive the save window gave, waiting for "Save here anyway"
static wstring g_sheet_last;                 // the last PDF written, for "Show in folder"
static wstring g_test_pdf_dir;               // --test-pdf-dir: stands in for the save window in the suite only
static wstring g_test_save_dir;              // --test-save-dir: the same for section 38's "save as"

static void sheet_reply(const char* what, bool ok, bool cancelled = false, bool cloud = false, const wstring& file = L"") {
    J m = J::obj(); m.set("shell", "sheet"); m.set("do", what); m.set("ok", ok);
    if (cancelled) m.set("cancelled", true);
    if (cloud) m.set("cloud", true);
    if (!file.empty()) m.set("name", U(PathFindFileNameW(file.c_str())));
    to_page(dn::dump(m));
}
// inside a folder OneDrive copies (the user's environment names them)
static bool in_cloud(const wstring& path) {
    for (const wchar_t* v : {L"OneDrive", L"OneDriveConsumer", L"OneDriveCommercial"}) {
        wchar_t b[MAX_PATH * 4], full[MAX_PATH * 4];
        DWORD n = GetEnvironmentVariableW(v, b, MAX_PATH * 4);
        if (!n || n >= MAX_PATH * 4 || !GetFullPathNameW(b, MAX_PATH * 4, full, nullptr)) continue;
        wstring root = full;
        if (root.empty()) continue;
        if (root.back() != L'\\') root += L'\\';
        if (path.size() > root.size() && _wcsnicmp(path.c_str(), root.c_str(), root.size()) == 0) return true;
    }
    return false;
}
enum class Place { OK, CANCELLED, FAILED };
// Windows' own save window: Downloads first, our file's name, PDF only, asks before replacing a file (S-I3: the
// frame writes only where this returns)
static Place ask_place(const string& title, wstring& out) {
    if (g_test && !g_test_pdf_dir.empty()) { out = g_test_pdf_dir + L"\\DeepNile recovery sheet.pdf"; return Place::OK; }
    ComPtr<IFileSaveDialog> d;
    if (FAILED(CoCreateInstance(CLSID_FileSaveDialog, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&d)))) return Place::FAILED;
    COMDLG_FILTERSPEC types[] = {{L"PDF", L"*.pdf"}};
    d->SetFileTypes(1, types);
    d->SetDefaultExtension(L"pdf");
    d->SetFileName(L"DeepNile recovery sheet.pdf");
    if (!title.empty()) d->SetTitle(W(title).c_str());
    FILEOPENDIALOGOPTIONS o = 0;
    d->GetOptions(&o);
    d->SetOptions(o | FOS_OVERWRITEPROMPT | FOS_FORCEFILESYSTEM | FOS_NOREADONLYRETURN | FOS_STRICTFILETYPES);
    ComPtr<IShellItem> dl;
    if (SUCCEEDED(SHGetKnownFolderItem(FOLDERID_Downloads, KF_FLAG_DEFAULT, nullptr, IID_PPV_ARGS(&dl)))) d->SetFolder(dl.Get());
    HRESULT hr = d->Show(g_wnd);
    if (hr == HRESULT_FROM_WIN32(ERROR_CANCELLED)) return Place::CANCELLED;
    ComPtr<IShellItem> it;
    PWSTR p = nullptr;
    if (FAILED(hr) || FAILED(d->GetResult(&it)) || FAILED(it->GetDisplayName(SIGDN_FILESYSPATH, &p))) return Place::FAILED;
    out = p;
    CoTaskMemFree(p);
    return Place::OK;
}
// section 38: Windows' own save window for a file the page asks to save (the diagnostics file), never over a file
// (the engine writes it as a new file); the page never names a path, the frame gives the one the owner chose
static Place ask_save(const string& name, const string& title, wstring& out) {
    if (g_test && !g_test_save_dir.empty()) { out = g_test_save_dir + L"\\" + W(name); return Place::OK; }
    ComPtr<IFileSaveDialog> d;
    if (FAILED(CoCreateInstance(CLSID_FileSaveDialog, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&d)))) return Place::FAILED;
    COMDLG_FILTERSPEC types[] = {{L"Text", L"*.txt"}};
    d->SetFileTypes(1, types);
    d->SetDefaultExtension(L"txt");
    d->SetFileName(W(name).c_str());
    if (!title.empty()) d->SetTitle(W(title).c_str());
    FILEOPENDIALOGOPTIONS o = 0;
    d->GetOptions(&o);
    d->SetOptions((o & ~FOS_OVERWRITEPROMPT) | FOS_FORCEFILESYSTEM | FOS_NOREADONLYRETURN);
    ComPtr<IShellItem> dl;
    if (SUCCEEDED(SHGetKnownFolderItem(FOLDERID_Downloads, KF_FLAG_DEFAULT, nullptr, IID_PPV_ARGS(&dl)))) d->SetFolder(dl.Get());
    HRESULT hr = d->Show(g_wnd);
    if (hr == HRESULT_FROM_WIN32(ERROR_CANCELLED)) return Place::CANCELLED;
    ComPtr<IShellItem> it;
    PWSTR p = nullptr;
    if (FAILED(hr) || FAILED(d->GetResult(&it)) || FAILED(it->GetDisplayName(SIGDN_FILESYSPATH, &p))) return Place::FAILED;
    out = p;
    CoTaskMemFree(p);
    return Place::OK;
}

// the page in print media (only the sheet shows) as one A4 page, no margins, so no header or footer of the browser
static void write_pdf(const wstring& path) {
    ComPtr<ICoreWebView2_7> v7;
    ComPtr<ICoreWebView2Environment6> e6;
    ComPtr<ICoreWebView2PrintSettings> s;
    if (!g_view || FAILED(g_view.As(&v7)) || !g_env || FAILED(g_env.As(&e6)) || FAILED(e6->CreatePrintSettings(&s))) {
        log_line("SHEET", "not saved (this WebView2 cannot print to PDF)"); sheet_reply("pdf", false); return;
    }
    s->put_Orientation(COREWEBVIEW2_PRINT_ORIENTATION_PORTRAIT);
    s->put_PageWidth(210.0 / 25.4); s->put_PageHeight(297.0 / 25.4);
    s->put_MarginTop(0); s->put_MarginBottom(0); s->put_MarginLeft(0); s->put_MarginRight(0);
    s->put_ScaleFactor(1.0);
    s->put_ShouldPrintBackgrounds(TRUE);
    s->put_ShouldPrintHeaderAndFooter(FALSE);
    s->put_ShouldPrintSelectionOnly(FALSE);
    g_sheet_busy = true;
    HRESULT hr = v7->PrintToPdf(path.c_str(), s.Get(), Callback<ICoreWebView2PrintToPdfCompletedHandler>([path](HRESULT r, BOOL ok) -> HRESULT {
        g_sheet_busy = false;
        bool good = SUCCEEDED(r) && ok;
        log_line("SHEET", good ? "saved as PDF" : "not saved");
        if (good) g_sheet_last = path;
        sheet_reply("pdf", good, false, false, good ? path : L"");
        return S_OK;
    }).Get());
    if (FAILED(hr)) { g_sheet_busy = false; log_line("SHEET", "not saved"); sheet_reply("pdf", false); }
}
static void sheet_from_page(const string& what, const J& m) {
    if (g_sheet_busy) return;
    if (what == "sheet_print") {
        ComPtr<ICoreWebView2_16> v16;
        bool ok = g_view && SUCCEEDED(g_view.As(&v16));
        if (ok && !g_test) ok = SUCCEEDED(v16->ShowPrintUI(COREWEBVIEW2_PRINT_DIALOG_KIND_SYSTEM));   // a test never opens a window on the screen
        log_line("SHEET", !ok ? "not printed" : g_test ? "print asked (a test: no print window)" : "printed (the print window opened)");
        sheet_reply("print", ok);
    } else if (what == "sheet_pdf") {
        wstring path;
        g_sheet_busy = true;
        Place pl = ask_place(m.str("title"), path);
        g_sheet_busy = false;
        if (pl == Place::CANCELLED) { log_line("SHEET", "cancelled"); sheet_reply("pdf", false, true); return; }
        if (pl == Place::FAILED) { log_line("SHEET", "not saved (no save window)"); sheet_reply("pdf", false); return; }
        if (in_cloud(path)) { g_sheet_cloud = path; log_line("SHEET", "the place chosen is inside OneDrive: asked first"); sheet_reply("pdf", false, false, true); return; }
        write_pdf(path);
    } else if (what == "sheet_pdf_anyway") {
        if (g_sheet_cloud.empty()) { sheet_reply("pdf", false); return; }
        wstring path = g_sheet_cloud;
        g_sheet_cloud.clear();
        log_line("SHEET", "inside OneDrive, the owner's choice");
        write_pdf(path);
    } else if (what == "sheet_show") {
        bool ok = !g_sheet_last.empty();
        if (ok && !g_test) ShellExecuteW(g_wnd, L"open", L"explorer.exe", (L"/select,\"" + g_sheet_last + L"\"").c_str(), nullptr, SW_SHOWNORMAL);
        sheet_reply("show", ok);
    }
}

// ---------------------------------------------------------------- the maximize button's sink (section 33): its state

static HWND g_sink = nullptr;
static bool g_sink_on = false;               // the page gave a rectangle
static double g_maxr[4] = {0, 0, 0, 0};      // the page's maximize button, in the page's CSS pixels
static bool g_sink_hover = false, g_sink_press = false;
static void place_sink();

#include "install.inc"                    // the frame as the installer and the removal (section 36)
#include "place.inc"                      // the window remembers its place and size (section 43)
#include "links.inc"                      // Help's fixed links and the support address (section 44)

static void from_page(const string& text) {
    J m;
    if (!dn::parse(text, m) || !m.is_obj()) return;
    if (const J* sh = m.get("shell")) {
        string what = sh->is_str() ? sh->s : "";
        if (what == "start_engine") { if (g_es == EngineState::DOWN) start_engine(); }
        else if (what == "theme") set_title_theme(m.flag("dark"));
        else if (what == "bar") {                 // the page's bar colour, "rgb(r, g, b)": the top resize strip wears it
            int r = 0, g = 0, b = 0;
            if (sscanf(m.str("color").c_str(), "rgb(%d, %d, %d)", &r, &g, &b) == 3) { g_bar = RGB(r, g, b); InvalidateRect(g_wnd, nullptr, TRUE); }
        }
        else if (what == "size") {                // the first run's small window, or the main one (section 29), centred
            UINT dpi = GetDpiForWindow(g_wnd);
            int w = MulDiv((int)std::max(480.0, std::min(4000.0, m.num("w", 1120))), dpi, 96);
            int h = MulDiv((int)std::max(360.0, std::min(3000.0, m.num("h", 760))), dpi, 96);
            if (IsZoomed(g_wnd)) ShowWindow(g_wnd, SW_RESTORE);
            RECT r; GetWindowRect(g_wnd, &r);
            int x = r.left, y = r.top;
            if (!g_test) {
                MONITORINFO mi{sizeof mi}; GetMonitorInfoW(MonitorFromWindow(g_wnd, MONITOR_DEFAULTTONEAREST), &mi);
                x = mi.rcWork.left + (mi.rcWork.right - mi.rcWork.left - w) / 2;
                y = mi.rcWork.top + (mi.rcWork.bottom - mi.rcWork.top - h) / 2;
            }
            SetWindowPos(g_wnd, nullptr, x, y, w, h, SWP_NOZORDER | SWP_NOACTIVATE);
        }
        else if (what == "window") {
            string d = m.str("do");
            if (d == "minimize") ShowWindow(g_wnd, SW_MINIMIZE);
            else if (d == "maximize") ShowWindow(g_wnd, SW_MAXIMIZE);
            else if (d == "restore") ShowWindow(g_wnd, SW_RESTORE);
            else if (d == "close") PostMessageW(g_wnd, WM_CLOSE, 0, 0);
        }
        else if (what == "hello_state") { tell_state(); links_tell(); link_tell(); }   // section 83: its system links; 137.4: a link that waits for a page
        else if (what == "link_taken") link_taken(m);   // 137.4, 140.5, 142: the page has the code, the invite or the address; the frame forgets it (LK-I5, LK-I12); 159: only the link the answer names (LK-I19)
        else if (what == "copy_secret") {
            bool ok = copy_secret(m.str("text"));
            J r = J::obj(); r.set("shell", "copied"); r.set("ok", ok);
            if (ok) r.set("wipe_s", (double)g_clip_ms / 1000.0);
            to_page(dn::dump(r));
        }
        else if (what == "clear_secret") wipe_secret("the words step ended", false);
        else if (what.compare(0, 6, "sheet_") == 0) sheet_from_page(what, m);
        else if (what.compare(0, 6, "setup_") == 0 || what.compare(0, 7, "remove_") == 0) install_from_page(what, m);
        else if (what == "update_now") upd_now();   // 42.4c: Settings' "Restart to update"
        else if (what == "open") open_fixed(m.str("what"), m.flag("ar"));   // section 44: a fixed list only
        else if (what == "copy_address") copy_address();
        else if (what == "save_as") {             // section 38: the owner chooses where; the page gets the path
            wstring path;
            Place pl = ask_save(m.str("name", "DeepNile.txt"), m.str("title"), path);
            J r = J::obj(); r.set("shell", "save_as");
            if (pl == Place::OK) r.set("path", U(path)); else r.set("cancelled", pl == Place::CANCELLED);
            to_page(dn::dump(r));
        }
        else if (what == "buttons") {             // where the page's maximize button is (33), or null
            const J* mx = m.get("max");
            g_sink_on = mx && mx->is_arr() && mx->a.size() == 4;
            for (int i = 0; i < 4; i++) g_maxr[i] = g_sink_on && mx->a[i].is_num() ? mx->a[i].n : 0;
            place_sink();
        }
        return;
    }
    J id = m.get("id") ? *m.get("id") : J();
    string op = m.str("op");
    if (!id.is_num() || id.n < 1 || id.n >= OWN_IDS || op.empty()) { refuse(id, "bad_request", "err.bad_request"); return; }   // the frame's own ids too (95.5)
    if (op == "hello") { refuse(id, "bad_request", "err.bad_request"); return; }          // the frame alone says hello (SH1)
    if (g_es != EngineState::UP) { refuse(id, "not_ready", g_es == EngineState::UPDATE ? "err.f05" : "err.f01"); return; }
    J out = J::obj(); out.set("v", 1); out.set("id", id); out.set("op", op);
    if (const J* a = m.get("a")) out.set("a", *a);
    if (!pipe_write(dn::dump(out))) { refuse(id, "not_ready", "err.f01"); return; }
    if (op == "legal.agree") {                    // 95.5: followed to its answer (pair_line), a refused get then asked at once
        if (g_agree_ids.size() >= 8) g_agree_ids.erase(g_agree_ids.begin());
        g_agree_ids.push_back(id.n);
    }
}

// ---------------------------------------------------------------- the web view (section 27)

static bool allowed(const wstring& uri) {
    wstring base = wstring(L"https://") + HOST + L"/";
    return uri.compare(0, base.size(), base) == 0 || uri.compare(0, 5, L"data:") == 0 || uri.compare(0, 5, L"blob:") == 0 || uri == L"about:blank";
}

static void place_view();
static void make_view() {
    auto opts = Microsoft::WRL::Make<CoreWebView2EnvironmentOptions>();
    // our pages are our own files: no SmartScreen check of their addresses (it adds a round trip and tells Microsoft
    // which page opened), no background networking of the browser (section 35)
    wstring args = L"--disable-features=msSmartScreenProtection --disable-background-networking";
    if (g_test && g_debug_port) args += L" --remote-debugging-port=" + std::to_wstring(g_debug_port) + L" --remote-debugging-address=127.0.0.1";
    opts->put_AdditionalBrowserArguments(args.c_str());
    wstring udf = g_data + L"\\webview";
    HRESULT hr = CreateCoreWebView2EnvironmentWithOptions(nullptr, udf.c_str(), opts.Get(),
        Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>([](HRESULT r, ICoreWebView2Environment* env) -> HRESULT {
            if (FAILED(r) || !env) { log_line("FAILED", "no web view environment"); PostQuitMessage(3); return S_OK; }
            g_env = env;
            log_line("PHASE", "the web view's environment " + std::to_string(GetTickCount64() - g_t0) + " ms after the start");
            env->CreateCoreWebView2Controller(g_wnd, Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>([](HRESULT r2, ICoreWebView2Controller* ctl) -> HRESULT {
                if (FAILED(r2) || !ctl) { log_line("FAILED", "no web view"); PostQuitMessage(3); return S_OK; }
                g_ctl = ctl; ctl->get_CoreWebView2(&g_view);
                log_line("PHASE", "the web view " + std::to_string(GetTickCount64() - g_t0) + " ms after the start");
                place_view();
                set_title_theme(g_sys_dark);
                ComPtr<ICoreWebView2Settings> s; g_view->get_Settings(&s);
                s->put_AreDevToolsEnabled(g_test);
                s->put_AreDefaultContextMenusEnabled(FALSE);
                s->put_IsStatusBarEnabled(FALSE);
                s->put_IsZoomControlEnabled(FALSE);
                s->put_IsWebMessageEnabled(TRUE);
                s->put_AreHostObjectsAllowed(FALSE);
                ComPtr<ICoreWebView2Settings3> s3; if (SUCCEEDED(s.As(&s3))) s3->put_AreBrowserAcceleratorKeysEnabled(FALSE);
                ComPtr<ICoreWebView2Settings4> s4; if (SUCCEEDED(s.As(&s4))) { s4->put_IsPasswordAutosaveEnabled(FALSE); s4->put_IsGeneralAutofillEnabled(FALSE); }
                ComPtr<ICoreWebView2Settings8> s8; if (SUCCEEDED(s.As(&s8))) s8->put_IsReputationCheckingRequired(FALSE);
                ComPtr<ICoreWebView2Settings9> s9; if (SUCCEEDED(s.As(&s9))) s9->put_IsNonClientRegionSupportEnabled(TRUE);   // app-region: drag
                ComPtr<ICoreWebView2_3> v3;
                if (SUCCEEDED(g_view.As(&v3))) v3->SetVirtualHostNameToFolderMapping(HOST, g_ui.c_str(), COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_DENY_CORS);
                // nothing but the program's own pages; no new window; no request to any other address (P-I4, SH7)
                EventRegistrationToken t;
                g_view->add_NavigationStarting(Callback<ICoreWebView2NavigationStartingEventHandler>([](ICoreWebView2*, ICoreWebView2NavigationStartingEventArgs* a) -> HRESULT {
                    LPWSTR u = nullptr; a->get_Uri(&u); wstring uri = u ? u : L""; CoTaskMemFree(u);
                    if (!allowed(uri)) { a->put_Cancel(TRUE); log_line("REFUSED", "a navigation away from the program's pages"); return S_OK; }
                    g_sink_on = false; place_sink();      // the next page says where its button is
                    g_on_main = uri.find(L"/main/") != wstring::npos;   // section 43: only the main page's place is kept
                    return S_OK;
                }).Get(), &t);
                g_view->add_NewWindowRequested(Callback<ICoreWebView2NewWindowRequestedEventHandler>([](ICoreWebView2*, ICoreWebView2NewWindowRequestedEventArgs* a) -> HRESULT {
                    a->put_Handled(TRUE); log_line("REFUSED", "a new window"); return S_OK;
                }).Get(), &t);
                g_view->AddWebResourceRequestedFilter(L"*", COREWEBVIEW2_WEB_RESOURCE_CONTEXT_ALL);
                g_view->add_WebResourceRequested(Callback<ICoreWebView2WebResourceRequestedEventHandler>([](ICoreWebView2*, ICoreWebView2WebResourceRequestedEventArgs* a) -> HRESULT {
                    ComPtr<ICoreWebView2WebResourceRequest> rq; a->get_Request(&rq);
                    LPWSTR u = nullptr; rq->get_Uri(&u); wstring uri = u ? u : L""; CoTaskMemFree(u);
                    if (!allowed(uri)) {
                        ComPtr<ICoreWebView2WebResourceResponse> resp;
                        g_env->CreateWebResourceResponse(nullptr, 403, L"Refused", L"", &resp);
                        a->put_Response(resp.Get());
                        log_line("REFUSED", "a request to another address");
                    }
                    return S_OK;
                }).Get(), &t);
                g_view->add_ProcessFailed(Callback<ICoreWebView2ProcessFailedEventHandler>([](ICoreWebView2*, ICoreWebView2ProcessFailedEventArgs* a) -> HRESULT {
                    COREWEBVIEW2_PROCESS_FAILED_KIND k = COREWEBVIEW2_PROCESS_FAILED_KIND_UNKNOWN_PROCESS_EXITED;
                    a->get_ProcessFailedKind(&k);
                    log_line("WEBVIEW", "a process of the web view failed, kind " + std::to_string((int)k));
                    J n = J::obj(); n.set("kind", "frame.webview"); n.set("code", (double)(int)k); frame_note(n);
                    if ((k == COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED || k == COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_UNRESPONSIVE) && g_view)
                        g_view->Reload();                       // the page's own process: the page is loaded again
                    return S_OK;
                }).Get(), &t);
                g_view->add_WebMessageReceived(Callback<ICoreWebView2WebMessageReceivedEventHandler>([](ICoreWebView2*, ICoreWebView2WebMessageReceivedEventArgs* a) -> HRESULT {
                    LPWSTR src = nullptr; a->get_Source(&src); wstring from = src ? src : L""; CoTaskMemFree(src);
                    if (!allowed(from)) return S_OK;          // only the program's own pages speak to the frame
                    LPWSTR js = nullptr; a->get_WebMessageAsJson(&js); string text = U(js ? js : L""); CoTaskMemFree(js);
                    from_page(text);
                    return S_OK;
                }).Get(), &t);
                g_view->add_NavigationCompleted(Callback<ICoreWebView2NavigationCompletedEventHandler>([](ICoreWebView2*, ICoreWebView2NavigationCompletedEventArgs*) -> HRESULT {
                    if (!g_shown) {
                        g_shown = true;
                        if (g_hidden && g_open_at) {     // the installer's hand-over: shown where its window was (36)
                            g_open_at = false;
                            SetWindowPos(g_wnd, nullptr, g_open_pt.x, g_open_pt.y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE);
                            show_window();
                            log_line("SHOWN", std::to_string(GetTickCount64() - g_t0) + " ms after the start (handed over by the installer)");
                        }
                        else if (g_hidden) { log_line("READY", "the page loaded, hidden, " + std::to_string(GetTickCount64() - g_t0) + " ms after the start"); view_rest(); }
                        else log_line("SHOWN", std::to_string(GetTickCount64() - g_t0) + " ms after the start");
                    }
                    tell_state();
                    tell_window();
                    return S_OK;
                }).Get(), &t);
                g_view->Navigate((wstring(L"https://") + HOST + L"/" + g_page).c_str());
                return S_OK;
            }).Get());
            return S_OK;
        }).Get());
    if (FAILED(hr)) { log_line("FAILED", "the WebView2 runtime is missing"); MessageBoxW(nullptr, L"DeepNile needs the Microsoft Edge WebView2 runtime, which is part of Windows.", L"DeepNile", MB_ICONERROR); PostQuitMessage(3); }
}

// ---------------------------------------------------------------- the window at a computer's question (program-spec 95.5)
// A line of the frame's own watch (its get's answer, or an event of its subscription): taken here, true; any other line
// is the page's, false. At {"side":"home","state":"confirm"} with the window not on the screen (closed to the icon,
// hidden, or minimized) the window is shown as the flyout's "Open DeepNile" shows it (the system decides about the
// focus); a window on the screen is left as it is (the page's own watch draws the box). At most once a pairing: a
// confirm is marked when first seen, any other state clears the mark. Nothing else is ever done on a pairing (PU-I3),
// and the log never holds the other computer's name or system, nor the code (PU-I2).
// A refused get (95.7: the terms not yet agreed) is asked again every 30 s (pair_tick) and at once when the page's own
// legal.agree is answered ok (below, for every line); each refusal's code is logged once until the get is answered.
static bool g_pair_seen = false;             // the confirm now running was seen (and the window opened if it was away)
static bool pair_line(const J& m) {
    const J* re = m.get("re");
    if (!g_agree_ids.empty() && re && re->is_num()) {   // the page's own line, passed on as it is
        auto it = std::find(g_agree_ids.begin(), g_agree_ids.end(), re->n);
        if (it != g_agree_ids.end()) {
            g_agree_ids.erase(it);
            if (m.flag("ok") && g_pair_due) { g_pair_due = 0; pair_ask(); }   // the page agreed while the get stood refused
        }
    }
    const J* sub = m.get("sub");
    const J* d = nullptr;
    if (re && re->is_num() && re->n == PAIR_GET) {
        if (!m.flag("ok")) {                     // 95.7: nothing opens; asked again in 30 s, or at once after the agreement
            g_pair_due = GetTickCount64() + 30000;
            const J* er = m.get("err");
            string code;                         // the code alone, one line (a log line is never forged)
            for (unsigned char ch : (er && er->is_obj() ? er->str("code") : string())) if (code.size() < 60) code += (ch < 0x20 || ch == 0x7f) ? '?' : (char)ch;
            if (code.empty()) code = "?";
            if (code != g_pair_said) {
                g_pair_said = code;
                log_line("PAIR", "the frame's watch of a pairing was refused (" + code + "); asked again every 30 s, and at once when the terms are agreed");
            }
            return true;
        }
        g_pair_due = 0;
        if (!g_pair_said.empty()) { g_pair_said.clear(); log_line("PAIR", "the frame's watch of a pairing set, after a refusal"); }
        d = m.get("r");
    } else if (sub && sub->is_num() && sub->n == PAIR_GET) {
        if (m.str("ev") != "device.pair") return true;
        d = m.get("d");
    } else return false;
    bool confirm = d && d->is_obj() && d->str("side") == "home" && d->str("state") == "confirm";
    if (!confirm) { g_pair_seen = false; return true; }
    if (g_pair_seen) return true;
    g_pair_seen = true;
    if (!g_hidden && IsWindowVisible(g_wnd) && !IsIconic(g_wnd)) return true;
    show_window();
    log_line("PAIR", "the window opened for a computer's question");
    return true;
}
static void pair_tick() {                    // timer 36, every second: a refused get's 30 s (95.5)
    if (g_pair_due && g_es == EngineState::UP && GetTickCount64() >= g_pair_due) { g_pair_due = 0; pair_ask(); }
}

#include "flyout.inc"                     // the icon's flyout (section 39)

// "Quit DeepNile" (39): the engine asked to stop (sharing stops), then the frame ends and its icon goes
static void quit_all() {
    J q = J::obj(); q.set("v", 1); q.set("id", 999999999); q.set("op", "engine.quit");
    if (g_es == EngineState::UP) pipe_write(dn::dump(q));
    log_line("QUIT", "DeepNile quit by its owner: the engine asked to stop, the frame ends");
    g_background = false;
    if (g_fly) DestroyWindow(g_fly);
    DestroyWindow(g_wnd);
}

// the system's resize edge at this window's DPI: the sides and the bottom keep it outside the visible window; at
// the top it is a strip of our own inside, painted in the bar's colour (section 27)
static int edge_px() {
    UINT dpi = GetDpiForWindow(g_wnd);
    return GetSystemMetricsForDpi(SM_CYFRAME, dpi) + GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi);
}
static int top_strip() { return IsZoomed(g_wnd) ? 0 : std::max(1, edge_px() / 2); }

// ---------------------------------------------------------------- the maximize button's sink (section 33)
// A child window that draws nothing, laid over the page's maximize button and above the web view: its hit test says
// HTMAXBUTTON, so Windows 11 shows its snap layouts there, as over any program's own button.
static void sink_tell() {
    J m = J::obj(); m.set("shell", "maxbtn"); m.set("hover", g_sink_hover); m.set("press", g_sink_press);
    to_page(dn::dump(m));
}
static void place_sink() {
    if (!g_sink) return;
    if (!g_sink_on || g_maxr[2] <= 0 || g_maxr[3] <= 0) {
        ShowWindow(g_sink, SW_HIDE);
        if (g_sink_hover || g_sink_press) { g_sink_hover = g_sink_press = false; sink_tell(); }
        return;
    }
    double s = GetDpiForWindow(g_wnd) / 96.0;
    int x = (int)lround(g_maxr[0] * s), y = (int)lround(g_maxr[1] * s) + top_strip();
    int r = (int)lround((g_maxr[0] + g_maxr[2]) * s), b = (int)lround((g_maxr[1] + g_maxr[3]) * s) + top_strip();
    SetWindowPos(g_sink, HWND_TOP, x, y, r - x, b - y, SWP_NOACTIVATE | SWP_SHOWWINDOW);
}
static LRESULT CALLBACK sink_proc(HWND h, UINT m, WPARAM wp, LPARAM lp) {
    switch (m) {
        case WM_NCHITTEST: return HTMAXBUTTON;
        case WM_NCMOUSEMOVE:
            if (!g_sink_hover) {
                g_sink_hover = true;
                if (!g_test) { TRACKMOUSEEVENT t{sizeof t}; t.dwFlags = TME_LEAVE | TME_NONCLIENT; t.hwndTrack = h; TrackMouseEvent(&t); }
                sink_tell();
            }
            return 0;
        case WM_NCMOUSELEAVE:
            if (g_sink_hover || g_sink_press) { g_sink_hover = g_sink_press = false; sink_tell(); }
            return 0;
        case WM_NCLBUTTONDOWN: case WM_NCLBUTTONDBLCLK:
            g_sink_press = true; sink_tell();
            return 0;
        case WM_NCLBUTTONUP:                         // only a press that ends here (W-I3)
            if (g_sink_press) { g_sink_press = false; sink_tell(); ShowWindow(g_wnd, IsZoomed(g_wnd) ? SW_RESTORE : SW_MAXIMIZE); }
            return 0;
        case WM_NCRBUTTONDOWN: case WM_NCRBUTTONUP: case WM_NCMBUTTONDOWN: case WM_NCMBUTTONUP:
            return 0;
    }
    return DefWindowProcW(h, m, wp, lp);
}

// ---------------------------------------------------------------- ready in the background (section 35)

// hidden: the page told to use little memory, then suspended (W-I5); shown again, resumed first
static void view_rest() {
    if (!g_ctl || !g_view) return;
    g_ctl->put_IsVisible(FALSE);
    ComPtr<ICoreWebView2_19> v19;
    if (SUCCEEDED(g_view.As(&v19))) v19->put_MemoryUsageTargetLevel(COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_LOW);
    ComPtr<ICoreWebView2_3> v3;
    if (SUCCEEDED(g_view.As(&v3)))
        v3->TrySuspend(Callback<ICoreWebView2TrySuspendCompletedHandler>([](HRESULT, BOOL ok) -> HRESULT {
            log_line("HIDDEN", ok ? "the window is ready and hidden; its page suspended" : "the window is ready and hidden; its page not suspended");
            return S_OK;
        }).Get());
}
static void tell_window();
static void show_window() {
    uint64_t t = GetTickCount64();
    if (g_ctl && g_view) {
        ComPtr<ICoreWebView2_3> v3;
        if (SUCCEEDED(g_view.As(&v3))) v3->Resume();
        ComPtr<ICoreWebView2_19> v19;
        if (SUCCEEDED(g_view.As(&v19))) v19->put_MemoryUsageTargetLevel(COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_NORMAL);
        g_ctl->put_IsVisible(TRUE);
    }
    bool was = g_hidden;
    g_hidden = false;
    int sc = g_test ? SW_SHOWNOACTIVATE : (IsIconic(g_wnd) ? SW_RESTORE : SW_SHOW);
    if (g_start_max && !IsIconic(g_wnd)) sc = kept_show(sc);   // kept as maximized: so on its first show (43)
    if (sc >= 0) ShowWindow(g_wnd, sc);
    if (!g_test) SetForegroundWindow(g_wnd);
    if (was) log_line("OPENED", std::to_string(GetTickCount64() - t) + " ms after it was asked for");
    if (g_view) tell_window();
}
static void wipe_secret(const char* why, bool closing);
static void hide_window() {
    wipe_secret("the window was hidden", false);
    kept_write("the window was hidden");
    ShowWindow(g_wnd, SW_HIDE);
    g_hidden = true;
    view_rest();
}
// the icon beside the clock (design spec 9e): our mark; a click shows the window. Its flyout waits for the founder's
// look at 9e; until then a right-click shows the window too. A test adds it hidden: nothing on the user's screen.
static NOTIFYICONDATAW g_nid{};
static void tray_add() {
    g_nid.cbSize = sizeof g_nid; g_nid.hWnd = g_wnd; g_nid.uID = 1;
    g_nid.uFlags = NIF_ICON | NIF_TIP | NIF_MESSAGE | NIF_STATE | NIF_SHOWTIP;
    g_nid.uCallbackMessage = WM_APP_TRAY;
    g_nid.hIcon = (HICON)LoadImageW(GetModuleHandleW(nullptr), MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), LR_DEFAULTCOLOR);
    wcscpy_s(g_nid.szTip, L"DeepNile");
    g_nid.dwStateMask = NIS_HIDDEN; g_nid.dwState = g_test ? NIS_HIDDEN : 0;
    bool ok = Shell_NotifyIconW(NIM_ADD, &g_nid) != 0;
    g_nid.uVersion = NOTIFYICON_VERSION_4;
    Shell_NotifyIconW(NIM_SETVERSION, &g_nid);
    log_line("TRAY", !ok ? "the icon could not be added" : g_test ? "the icon added, hidden (a test)" : "the icon added beside the clock");
}

static void place_view() {
    if (!g_ctl) return;
    RECT rc; GetClientRect(g_wnd, &rc); rc.top += top_strip();
    g_ctl->put_Bounds(rc);
    place_sink();
}
static LRESULT CALLBACK wnd_proc(HWND h, UINT m, WPARAM wp, LPARAM lp) {
    if (m && m == WM_DN_SHOW) { show_window(); return 0; }                 // a second start, or the icon (35)
    if (m && m == WM_DN_QUIT) { g_background = false; DestroyWindow(h); return 0; }   // "Quit DeepNile", the removal
    if (m && m == WM_TASKBAR) { if (g_background) tray_add(); return 0; }  // Explorer started again
    switch (m) {
        case WM_NCCALCSIZE:
            if (wp) {                               // the caption goes; the side and bottom edges stay (resize, shadow)
                auto p = (NCCALCSIZE_PARAMS*)lp;
                int e = edge_px();
                p->rgrc[0].left += e; p->rgrc[0].right -= e; p->rgrc[0].bottom -= e;
                if (IsZoomed(h)) p->rgrc[0].top += e;   // maximized, the window passes the screen by its edge
                return 0;
            }
            break;
        case WM_NCHITTEST: {
            LRESULT r = DefWindowProcW(h, m, wp, lp);
            if (r != HTCLIENT || IsZoomed(h)) return r;
            POINT pt{(short)LOWORD(lp), (short)HIWORD(lp)}; ScreenToClient(h, &pt);
            RECT rc; GetClientRect(h, &rc);
            if (pt.y < top_strip()) return pt.x < edge_px() * 2 ? HTTOPLEFT : pt.x > rc.right - edge_px() * 2 ? HTTOPRIGHT : HTTOP;
            return HTCLIENT;
        }
        case WM_PAINT: {
            PAINTSTRUCT ps; HDC dc = BeginPaint(h, &ps);
            HBRUSH b = CreateSolidBrush(g_bar); FillRect(dc, &ps.rcPaint, b); DeleteObject(b);
            EndPaint(h, &ps);
            return 0;
        }
        case WM_ERASEBKGND: return 1;
        case WM_ACTIVATE: g_active = LOWORD(wp) != WA_INACTIVE; if (g_view) tell_window(); break;
        case WM_SIZE:
            place_view(); if (g_view) tell_window(); InvalidateRect(h, nullptr, FALSE);
            if (!g_in_move && wp != SIZE_MINIMIZED) kept_write("the window's size changed");   // maximized, restored, snapped (43)
            return 0;
        case WM_MOVE: if (!g_in_move && !IsIconic(h)) kept_write("the window moved"); break;
        case WM_ENTERSIZEMOVE: g_in_move = true; break;
        case WM_EXITSIZEMOVE: g_in_move = false; kept_write("a move or a resize ended"); break;
        case WM_DPICHANGED:                     // another screen's scale: the size Windows suggests, as the owner sees it (43)
            if (!g_placing) { auto s = (const RECT*)lp; SetWindowPos(h, nullptr, s->left, s->top, s->right - s->left, s->bottom - s->top, SWP_NOZORDER | SWP_NOACTIVATE); }
            return 0;
        case WM_GETMINMAXINFO: {
            auto mm = (MINMAXINFO*)lp; mm->ptMinTrackSize = {760, 540};
            if (g_test) { mm->ptMaxPosition = {-24000, -24000}; mm->ptMaxSize = {1600, 1000}; mm->ptMaxTrackSize = {8000, 6000}; }   // a test maximizes off every screen too; its test screens may pass the real ones
            return 0;
        }
        case WM_APP_LINE: { std::unique_ptr<string> s((string*)lp); route_line(*s); return 0; }
        case WM_APP_STATE: tell_state(); return 0;
        case WM_COPYDATA: return link_copydata((const COPYDATASTRUCT*)lp);   // 137.4, 140.5, 142: a second start's link: nine digits, an invite's text or an address
        case WM_TIMER:
            if (wp == TIMER_CLIP) { wipe_secret("a minute passed", false); return 0; }
            if (wp == TIMER_LINK) { link_timer(); return 0; }          // 137.4: a held link's two minutes are over
            if (wp == 35) { KillTimer(h, 35); if (g_es == EngineState::DOWN) start_engine(); return 0; }   // sign-in: sharing starts
            if (wp == 36) { upd_tick(); pair_tick(); return 0; }       // 42.4b: an update at a calm moment, a rollback at once; 95.5
            break;
        case WM_APP_TRAY:
            switch (LOWORD(lp)) { case NIN_SELECT: case NIN_KEYSELECT: case WM_CONTEXTMENU: fly_toggle(); }   // our flyout, never a system menu (F-I1)
            return 0;
        case WM_CLOSE:
            if (g_background) { hide_window(); return 0; }                     // W-I6: the close hides; sharing goes on
            wipe_secret("the window closed", true);                            // while the window still owns it
            break;
        case WM_ENDSESSION: if (wp) { kept_write("Windows is ending the session"); wipe_secret("Windows is ending the session", true); DeleteFileW((g_data + L"\\frame.running").c_str()); } return 0;
        case WM_DESTROY:
            link_wipe();                           // a link still held is not left in memory at the end (140.6)
            kept_write("the frame ended");
            if (g_mode == Mode::REMOVE) remove_self_later();
            if (g_nid.cbSize) Shell_NotifyIconW(NIM_DELETE, &g_nid);
            wipe_secret("the window closed", true);
            if (g_ctl) g_ctl->Close();             // the web view's own processes end with the window, not seconds later
            PostQuitMessage(0);
            return 0;
    }
    return DefWindowProcW(h, m, wp, lp);
}

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE, LPWSTR, int show) {
    g_t0 = GetTickCount64();
    int argc = 0; wchar_t** argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    // 137.4 (LK-I7): a start that carries a link is exactly `dn-shell --link <address>`, and takes no other word of
    // its command line: Windows builds that line by putting the address into it, so an address may bring words of its
    // own. From here on such a start has no arguments at all; its address is read further down by the one reader.
    bool link_start = false; wstring link_addr;
    for (int i = 1; i < argc; i++) if (!wcscmp(argv[i], L"--link") || !_wcsnicmp(argv[i], L"deepnile:", 9)) link_start = true;
    if (link_start) { if (argc == 3 && !wcscmp(argv[1], L"--link")) link_addr = argv[2]; argc = 1; }
    if (has_arg(argc, argv, L"--version")) { MessageBoxA(nullptr, (string("dn-shell ") + VERSION + " (round " + ROUND + ")").c_str(), "DeepNile", MB_OK); return 0; }
    g_test = has_arg(argc, argv, L"--test");
    g_background = g_hidden = has_arg(argc, argv, L"--background");
    WM_DN_SHOW = RegisterWindowMessageW(L"DeepNile-show");
    WM_DN_QUIT = RegisterWindowMessageW(L"DeepNile-quit");
    WM_TASKBAR = RegisterWindowMessageW(L"TaskbarCreated");
    wstring dp = arg_after(argc, argv, L"--debug-port");
    if (!dp.empty() && !g_test) return 1;                          // a test switch needs --test
    g_debug_port = dp.empty() ? 0 : _wtoi(dp.c_str());
    wstring cm = arg_after(argc, argv, L"--test-clip-ms");
    if (!cm.empty() && !g_test) return 1;
    if (!cm.empty()) g_clip_ms = (UINT)std::max(200, _wtoi(cm.c_str()));
    wstring sd = arg_after(argc, argv, L"--test-save-dir");
    wstring tm = arg_after(argc, argv, L"--test-monitors");
    if (!tm.empty() && !g_test) return 1;
    if (!tm.empty()) { wchar_t fp[MAX_PATH * 4]; GetFullPathNameW(tm.c_str(), MAX_PATH * 4, fp, nullptr); g_test_monitors = fp; }
    if (!sd.empty() && !g_test) return 1;
    if (!sd.empty()) { wchar_t fp[MAX_PATH * 4]; GetFullPathNameW(sd.c_str(), MAX_PATH * 4, fp, nullptr); g_test_save_dir = fp; }
    wstring pd = arg_after(argc, argv, L"--test-pdf-dir");
    if (!pd.empty() && !g_test) return 1;
    if (!pd.empty()) { wchar_t fp[MAX_PATH * 4]; GetFullPathNameW(pd.c_str(), MAX_PATH * 4, fp, nullptr); g_test_pdf_dir = fp; }
    g_data = arg_after(argc, argv, L"--data");
    if (link_start) {   // a test's link start: the folder whose frame gets the link, by the environment alone (an address cannot set it)
        wchar_t tb[MAX_PATH * 2]; DWORD tn = GetEnvironmentVariableW(L"DN_TEST_LINK_DATA", tb, MAX_PATH * 2);
        if (tn > 0 && tn < MAX_PATH * 2) {
            g_data = tb; g_test = true;
            // A test switch (137.10, round P145): the port a suite reads this start's page through. A link start takes
            // no word of its command line (LK-I7), so --debug-port cannot name it; the environment can, and only
            // beside DN_TEST_LINK_DATA, which is what turns --test on for this start. Until now a suite passed the
            // port through WebView2's own variable and could not tell when it was not taken
            wchar_t pb[16]; DWORD pn = GetEnvironmentVariableW(L"DN_TEST_LINK_PORT", pb, 16);
            int port = pn > 0 && pn < 16 ? _wtoi(pb) : 0;
            if (port >= 1024 && port <= 65535) g_debug_port = port;
        }
    }
    if (g_test) {   // a test switch, read with --test only: a held link's two minutes made shorter, so a test of its drop need not wait them
        wchar_t hb[16]; DWORD hn = GetEnvironmentVariableW(L"DN_TEST_LINK_HOLD_MS", hb, 16);
        int ms = hn > 0 && hn < 16 ? _wtoi(hb) : 0;
        if (ms >= 200 && ms <= 120000) g_link_hold_ms = (UINT)ms;
    }
    if (g_data.empty()) { PWSTR la = nullptr; if (SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &la) != S_OK) return 1; g_data = wstring(la) + L"\\DeepNile"; CoTaskMemFree(la); }
    wchar_t full[MAX_PATH * 4]; GetFullPathNameW(g_data.c_str(), MAX_PATH * 4, full, nullptr); g_data = full;
    CreateDirectoryW(g_data.c_str(), nullptr);
    g_ui = arg_after(argc, argv, L"--ui"); if (g_ui.empty()) g_ui = exe_dir() + L"\\ui";
    GetFullPathNameW(g_ui.c_str(), MAX_PATH * 4, full, nullptr); g_ui = full;
    g_engine_exe = arg_after(argc, argv, L"--engine"); if (g_engine_exe.empty()) g_engine_exe = exe_dir() + L"\\dn-engine.exe";
    {   // 42.4b's test switches, and the update runner (the frame's copy in the temporary folder)
        wstring ea = arg_after(argc, argv, L"--engine-args"), cs = arg_after(argc, argv, L"--update-calm-s");
        if ((!ea.empty() || !cs.empty()) && !g_test) return 1;
        g_engine_args = g_engine_args_early = ea;
        if (!cs.empty()) g_update_calm_s = _wtoi(cs.c_str());
        if (has_arg(argc, argv, L"--update-run")) {
            g_mode = Mode::UPDATE_RUN;
            g_upd_msi = arg_after(argc, argv, L"--update-msi"); g_upd_to = arg_after(argc, argv, L"--update-to");
            g_arpkey = arg_after(argc, argv, L"--update-arpkey"); g_upd_dir = arg_after(argc, argv, L"--update-dir");
            g_upd_rollback = has_arg(argc, argv, L"--update-rollback");
            g_upd_show = has_arg(argc, argv, L"--update-show");
            if (g_upd_msi.empty() || g_upd_dir.empty() || g_arpkey.empty()) return update_unusable();   // P59
            return update_run();
        }
    }
    wstring pg = arg_after(argc, argv, L"--page"); if (!pg.empty()) g_page = pg;
    wstring oa = arg_after(argc, argv, L"--open-at");
    if (!oa.empty() && swscanf_s(oa.c_str(), L"%ld,%ld", &g_open_pt.x, &g_open_pt.y) == 2) g_open_at = true;
    // the installer and the removal (section 36): this same frame with its own page; a folder of data other than the
    // owner's own is a test switch
    if (has_arg(argc, argv, L"--setup")) {
        g_mode = Mode::SETUP; g_page = L"install/index.html";
        g_setup_msi = arg_after(argc, argv, L"--setup"); g_setup_upgrade = arg_after(argc, argv, L"--setup-upgrade");
        g_setup_version = arg_after(argc, argv, L"--setup-version"); g_setup_name = arg_after(argc, argv, L"--setup-name");
        if (g_setup_name.empty()) g_setup_name = L"DeepNile";
        g_setup_size = _wcstoui64(arg_after(argc, argv, L"--setup-size").c_str(), nullptr, 10);
        g_target_data = arg_after(argc, argv, L"--setup-data");
        wstring fm = arg_after(argc, argv, L"--setup-test-free-mb");
        if ((!fm.empty() || !g_target_data.empty()) && !g_test) return 1;
        if (!fm.empty()) g_test_free_mb = _wtoi(fm.c_str());
        GetFullPathNameW(g_setup_msi.c_str(), MAX_PATH * 4, full, nullptr); g_setup_msi = full;
    } else if (has_arg(argc, argv, L"--remove-run")) {
        g_mode = Mode::REMOVE; g_page = L"install/index.html";
        g_arpkey = arg_after(argc, argv, L"--remove-run"); g_target_data = arg_after(argc, argv, L"--remove-data");
        if (!g_target_data.empty() && !g_test) return 1;
    } else if (has_arg(argc, argv, L"--remove")) {
        g_arpkey = arg_after(argc, argv, L"--remove"); g_target_data = arg_after(argc, argv, L"--remove-data");
        if (!g_target_data.empty() && !g_test) return 1;
        return remove_relaunch(argc, argv);
    }

    if (link_start) {   // 137.4: a friend's link, one that is not whole, or anything else (dropped, its content never logged: LK-I2)
        // 140.5: 139 bytes at most are read (LK-I13); a keyed link gives its invite's text, a secret (140.6): the
        // copies made here are wiped (the command line itself is Windows' and is not ours to wipe)
        // 142: the address link of the Credits place is read by the same reader; its address is in no log line (CRD-I7).
        // The dropped line keeps its words of section 137 for every address that is neither kind of link
        string code, invite, to; const char* why = "long"; dnlink::Outside kind = dnlink::DROP;
        if (link_addr.empty()) { log_line("REFUSED", "a start that names a link among other words: nothing of it taken"); return 1; }
        if (link_addr.size() <= dnlink::MAX_BYTES) { string a = U(link_addr); kind = dnlink::outside(a, code, invite, to, &why); dnlink::wipe(a); }
        SecureZeroMemory(&link_addr[0], link_addr.size() * sizeof(wchar_t)); link_addr.clear();
        if (kind == dnlink::DROP) { log_line("REFUSED", string("an address from outside that is not a friend's link (") + (why ? why : "") + "): dropped"); return 0; }
        link_hold(kind, code, invite, to);
        dnlink::wipe(code); dnlink::wipe(invite); to.clear();
    }
    // one window a user and data folder: a second start brings the first forward (SH8)
    string tag = sha16(U(g_data));
    wstring cls = L"DeepNileShell-" + W(tag);
    HANDLE one = CreateMutexW(nullptr, TRUE, (L"Local\\DeepNile-shell-" + W(tag)).c_str());
    if (GetLastError() == ERROR_ALREADY_EXISTS) {
        HWND first = FindWindowW(cls.c_str(), nullptr);
        if (g_link.on) {   // 137.4, 140.5: the digits or the invite's text handed to the first window (it may still be starting: looked for up to 5 s), then the end
            for (int i = 0; i < 50 && !first; i++) { Sleep(100); first = FindWindowW(cls.c_str(), nullptr); }
            bool handed = false, credits = g_link.credits;
            if (first) { DWORD fp = 0; GetWindowThreadProcessId(first, &fp); AllowSetForegroundWindow(fp); handed = link_send(first); }
            link_wipe();
            if (credits) log_line("SECOND", handed ? "a second start handed a credits link to the first window" : "a second start's credits link was not taken by the first window");
            else log_line("SECOND", handed ? "a second start handed a friend's link to the first window" : "a second start's friend's link was not taken by the first window");
            return handed ? 0 : 1;
        }
        if (has_arg(argc, argv, L"--background")) { log_line("SECOND", "a second start in the background: the first goes on"); return 0; }
        if (first) {
            DWORD pid = 0; GetWindowThreadProcessId(first, &pid);
            AllowSetForegroundWindow(pid);
            PostMessageW(first, RegisterWindowMessageW(L"DeepNile-show"), 0, 0);
        }
        log_line("SECOND", "a second start brought the first window forward");
        return 0;
    }
    log_line("START", string("dn-shell ") + VERSION + " (round " + ROUND + ")" + (g_test ? ", test switches on" : ""));
    if (g_link.on) log_line("LINK", g_link.credits ? "a credits link started DeepNile: it waits for the page" : "a friend's link started DeepNile: it waits for the page");
    if (link_start && g_debug_port) log_line("TEST", "this link start's page can be read by a suite (a test: DN_TEST_LINK_PORT)");
    if (g_link_hold_ms != 120000) log_line("TEST", "a held link is dropped after " + std::to_string(g_link_hold_ms) + " ms (a test: DN_TEST_LINK_HOLD_MS)");
    if (g_mode == Mode::FRAME) sweep_old_copies();                 // P59: what a runner or a removal left before
    {   // problems-spec 2: a marker while the frame runs; found at a start, the last run did not end cleanly
        wstring mk = g_data + L"\\frame.running";
        if (GetFileAttributesW(mk.c_str()) != INVALID_FILE_ATTRIBUTES) { log_line("NOTE", "the last run of the frame did not end cleanly"); J n = J::obj(); n.set("kind", "frame.unclean"); frame_note(n); }
        CreateDirectoryW(g_data.c_str(), nullptr);
        HANDLE f = CreateFileW(mk.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (f != INVALID_HANDLE_VALUE) CloseHandle(f);
    }

    CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    WNDCLASSEXW wc{sizeof wc}; wc.lpfnWndProc = wnd_proc; wc.hInstance = inst; wc.lpszClassName = cls.c_str();
    // before the page paints, the window is the theme's ground (tokens.json), so nothing flashes
    DWORD light = 1, sz = sizeof light;
    RegGetValueW(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize", L"AppsUseLightTheme", RRF_RT_REG_DWORD, nullptr, &light, &sz);
    g_sys_dark = light == 0;
    if (g_sys_dark) g_bar = RGB(0x18, 0x1D, 0x28);               // tokens.json's ground-2 at night
    wc.hCursor = LoadCursorW(nullptr, IDC_ARROW); wc.hbrBackground = nullptr;
    wc.hIcon = (HICON)LoadImageW(inst, MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXICON), GetSystemMetrics(SM_CYICON), LR_DEFAULTCOLOR);
    wc.hIconSm = (HICON)LoadImageW(inst, MAKEINTRESOURCEW(1), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON), LR_DEFAULTCOLOR);
    RegisterClassExW(&wc);
    // with --test the window opens far off every screen, takes no focus and has no taskbar button (section 27)
    g_wnd = g_test ? CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, cls.c_str(), L"DeepNile", WS_OVERLAPPEDWINDOW, -24000, -24000, 1120, 760, nullptr, nullptr, inst, nullptr)
                   : CreateWindowExW(0, cls.c_str(), L"DeepNile", WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT, 1120, 760, nullptr, nullptr, inst, nullptr);
    if (!g_wnd) return 1;
    link_arm();                                                   // 137.4: a link that started this frame is held two minutes from its reading
    WNDCLASSEXW sc{sizeof sc}; sc.lpfnWndProc = sink_proc; sc.hInstance = inst; sc.lpszClassName = L"DeepNileSink";
    sc.hCursor = LoadCursorW(nullptr, IDC_ARROW);
    RegisterClassExW(&sc);
    g_sink = CreateWindowExW(WS_EX_LAYERED | WS_EX_NOREDIRECTIONBITMAP, L"DeepNileSink", L"", WS_CHILD, 0, 0, 0, 0, g_wnd, nullptr, inst, nullptr);
    // a layered window whose opacity was never set is not there for the mouse; with no redirection bitmap it still
    // draws nothing (W-I2), so full opacity makes it the window under the mouse and nothing more
    if (g_sink) SetLayeredWindowAttributes(g_sink, 0, 255, LWA_ALPHA);
    else log_line("FAILED", "no window over the maximize button: no snap layouts");
    BOOL dk = g_sys_dark; DwmSetWindowAttribute(g_wnd, 20, &dk, sizeof dk);
    int round = 2;                                                // DWMWCP_ROUND: Windows 11's round corners
    DwmSetWindowAttribute(g_wnd, 33 /* DWMWA_WINDOW_CORNER_PREFERENCE */, &round, sizeof round);
    SetWindowPos(g_wnd, nullptr, 0, 0, 0, 0, SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE);
    kept_restore();                                               // section 43: where its owner left it
    if (!g_background) { int sw = kept_show(g_test ? SW_SHOWNOACTIVATE : (show == SW_HIDE ? SW_SHOWNORMAL : show)); if (sw >= 0) ShowWindow(g_wnd, sw); UpdateWindow(g_wnd); }
    else { ChangeWindowMessageFilterEx(g_wnd, WM_DN_SHOW, MSGFLT_ALLOW, nullptr); tray_add(); SetTimer(g_wnd, 35, 1500, nullptr); }
    if (g_mode == Mode::FRAME) SetTimer(g_wnd, 36, 1000, nullptr);   // 42.4b: the update's moment, checked every second
    log_line("PHASE", "the window " + std::to_string(GetTickCount64() - g_t0) + " ms after the start");
    make_view();
    std::thread ch(channel_loop);

    MSG msg;
    while (GetMessageW(&msg, nullptr, 0, 0) > 0) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    int code = (int)msg.wParam;
    g_quit = true;
    { std::lock_guard<std::mutex> g(g_pipe_mu); if (g_pipe != INVALID_HANDLE_VALUE) CancelIoEx(g_pipe, nullptr); }
    ch.join();
    g_view.Reset(); g_ctl.Reset(); g_env.Reset();
    DeleteFileW((g_data + L"\\frame.running").c_str());   // a clean end
    log_line("CLOSED", g_nid.cbSize ? "the frame ended; the engine goes on" : "the window closed; the engine goes on");
    CoUninitialize();
    ReleaseMutex(one); CloseHandle(one);
    return code;
}
