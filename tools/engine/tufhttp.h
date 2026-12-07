// tufhttp.h: one GET for the TUF client (docs/program-spec.md 42), on os.h's one HTTP client (51, M1 step 2): the
// system's TLS and certificate check, its proxy, 42.1's limits, at most max_bytes read (one more byte refuses the file:
// TUF's length limits). Returns the HTTP status, 0 when no answer came, -1 when the body was longer than allowed.
#pragma once
#include <algorithm>
#include <atomic>
#include <ctime>
#include <string>
#include "os.h"

namespace tufhttp {
// 42.1's rule 1 (round P34): short to reach, longer to talk. Some lines drop a mirror's addresses without a word, and a
// connect then hangs until its limit; once connected, a slow answer is still an answer.
static const int RESOLVE_MS = 5000, CONNECT_MS = 5000, IO_MS = 15000;
// program-spec 44: this computer's clock minus the Date of the newest answer (seconds), and when it came (0: never).
// Read from answers the update check gets anyway: nothing is sent to measure it (HP-I1).
inline std::atomic<long long> date_off_s{0};
inline std::atomic<long long> date_at{0};
inline void note_date(dnos::Http& h) {
    int64_t server = 0;
    if (!h.date(server)) return;
    long long here = (long long)time(nullptr);
    date_off_s = here - server; date_at = here;
}
inline int get(const std::string & url8, size_t max_bytes, std::string & body, int limit_ms = IO_MS) {
    body.clear();
    dnos::Http h;
    dnos::Limits lim; lim.resolve_ms = (std::min)(RESOLVE_MS, limit_ms); lim.connect_ms = (std::min)(CONNECT_MS, limit_ms); lim.io_ms = limit_ms;
    if (!h.send("GET", url8, std::string(), std::string(), lim, true)) return 0;   // the system's redirects, as before
    int status = h.status();
    note_date(h);
    if (status == 200) {
        char buf[16384];
        for (;;) {
            size_t got = 0;
            if (!h.read(buf, sizeof buf, got)) { status = 0; break; }
            if (!got) break;
            body.append(buf, got);
            if (body.size() > max_bytes) { status = -1; body.clear(); break; }
        }
    }
    return status;
}
}   // namespace tufhttp
