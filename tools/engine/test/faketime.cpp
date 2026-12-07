// faketime.exe: the conformance suite's "faketime <time> <command...>" on Windows, for our tufclient only (docs/program-spec.md
// 42.8, UP17). The suite runs libfaketime on Linux to move a client's clock; here the time goes to tufclient through
// DN_TUF_NOW (seconds since 1970, UTC), and the rest of the line runs as it is. The time is Python's str(datetime):
// "YYYY-MM-DD HH:MM:SS[.ffffff][+00:00]" (or with a 'T'); any other form ends with exit 1 and nothing run.
#include <windows.h>
#include <cstdio>
#include <string>

static long long when(const char * s) {
    int y, mo, d, h, mi, se;
    if (sscanf(s, "%4d-%2d-%2d%*c%2d:%2d:%2d", &y, &mo, &d, &h, &mi, &se) != 6) return -1;
    static const int cum[] = {0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334};
    if (mo < 1 || mo > 12) return -1;
    long long days = (long long) (y - 1970) * 365 + (y - 1969) / 4 - (y - 1901) / 100 + (y - 1601) / 400 + cum[mo - 1] + d - 1;
    if (mo > 2 && ((y % 4 == 0 && y % 100 != 0) || y % 400 == 0)) days++;
    long long t = days * 86400 + h * 3600 + mi * 60 + se;
    const char * z = strpbrk(s + 19, "+-");   // an offset after the time: +HH:MM or -HH:MM
    if (z) { int oh = 0, om = 0; if (sscanf(z + 1, "%2d:%2d", &oh, &om) >= 1) t -= (z[0] == '+' ? 1 : -1) * (oh * 3600LL + om * 60LL); }
    return t;
}
static std::wstring quote(const std::wstring & a) {   // CommandLineToArgvW's rules
    if (!a.empty() && a.find_first_of(L" \t\"") == std::wstring::npos) return a;
    std::wstring o = L"\"";
    for (size_t i = 0; i < a.size(); i++) {
        size_t bs = 0; while (i < a.size() && a[i] == L'\\') { bs++; i++; }
        if (i == a.size()) { o.append(bs * 2, L'\\'); break; }
        if (a[i] == L'"') { o.append(bs * 2 + 1, L'\\'); o += L'"'; } else { o.append(bs, L'\\'); o += a[i]; }
    }
    return o + L"\"";
}
int wmain(int argc, wchar_t ** argv) {
    if (argc < 3) { fwprintf(stderr, L"faketime <time> <command...>\n"); return 1; }
    char t8[128] = {}; WideCharToMultiByte(CP_UTF8, 0, argv[1], -1, t8, sizeof t8 - 1, nullptr, nullptr);
    long long t = when(t8);
    if (t < 0) { fwprintf(stderr, L"faketime: a time it does not read: %s\n", argv[1]); return 1; }
    SetEnvironmentVariableW(L"DN_TUF_NOW", std::to_wstring(t).c_str());
    std::wstring cmd;
    for (int k = 2; k < argc; k++) { if (k > 2) cmd += L' '; cmd += quote(argv[k]); }
    STARTUPINFOW si = {}; si.cb = sizeof si; PROCESS_INFORMATION pi = {};
    if (!CreateProcessW(nullptr, &cmd[0], nullptr, nullptr, TRUE, 0, nullptr, nullptr, &si, &pi)) { fwprintf(stderr, L"faketime: could not start %s\n", argv[2]); return 1; }
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 1; GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return (int) code;
}
