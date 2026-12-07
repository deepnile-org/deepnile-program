// The suite's history writer (docs/program-spec.md 34): the engine's own store code (history.h) with the network's key
// loader (mt-id.h, through mt-card.h), so the suite can put turns and answers in a conversation before asking exists.
//   histcheck write DATA CONV JSONL    each line one record ("t", "text", "parent"?, "time"? in ms): appended whole
//   histcheck wrongkey DATA CONV       opens the file with a random key: "REFUSED" when it does not open (HI3)
//   histcheck cut DATA CONV N          cuts N bytes off the file's end: a record cut short (HI8)
// Its files through os.h (program-spec 51, M5a), so it builds on Windows (MSVC) and Linux (g++) alike.
#include "../history.h"
#include "../../mt-dir/mt-card.h"
#include <cstdio>
#include <cstdlib>

int main(int argc, char** argv) {
    const std::vector<std::string> av = dnos::args(argc, argv);   // UTF-8 on every system
    if (av.size() < 4) { fprintf(stderr, "histcheck write|wrongkey|cut DATA CONV ...\n"); return 2; }
    const std::string what = av[1], conv = av[3];
    const dnos::Path data = dnos::from_utf8(av[2]), dir = dnos::join(data, DN_T("history"));
    unsigned char id[16];
    if (!dnh::unhex(conv, id, 16)) { fprintf(stderr, "a conversation is 32 hex\n"); return 2; }
    dnos::Path path = dnh::path_of(dir, conv);
    if (what == "cut" && av.size() >= 5) {
        dnos::File f;
        bool ok = f.open_existing(path);
        int64_t n = ok ? f.length() : -1, left = n - atoi(av[4].c_str());
        ok = ok && n >= 0 && left >= 0 && f.truncate((uint64_t)left);   // more than the file: FAILED, as before
        f.close();
        printf(ok ? "CUT\n" : "FAILED\n");
        return ok ? 0 : 1;
    }
    if (what == "wrongkey") {
        unsigned char k[32]; dnh::rnd(k, 32);
        std::vector<dn::J> recs; uint64_t whole = 0;
        dnh::Open o = dnh::read_conv(path, k, id, recs, whole);
        printf(o == dnh::Open::OK ? "OPENED\n" : o == dnh::Open::MISSING ? "MISSING\n" : "REFUSED\n");
        return 0;
    }
    if (what != "write" || av.size() < 5) { fprintf(stderr, "histcheck write DATA CONV JSONL\n"); return 2; }
    std::string raw, lines;
    if (!dnos::read_file(dnos::join(dnos::join(data, DN_T("keys")), DN_T("history.key")), raw)) { printf("NO KEY\n"); return 1; }
    uint8_t hk[32];
    std::string bad = mtid::seed_from_bytes(raw, hk, "key");
    if (!bad.empty()) { printf("NO KEY\n"); return 1; }
    if (!dnos::read_file(dnos::from_utf8(av[4]), lines)) { printf("NO RECORDS\n"); return 1; }
    int n = 0;
    size_t s = 0;
    while (s < lines.size()) {
        size_t e = lines.find('\n', s);
        if (e == std::string::npos) e = lines.size();
        std::string line = lines.substr(s, e - s);
        s = e + 1;
        if (line.empty() || line == "\r") continue;
        dn::J r;
        if (!dn::parse(line, r) || !r.is_obj()) { printf("BAD LINE\n"); return 1; }
        if (!r.get("id")) r.set("id", dnh::rec_id());
        if (!r.get("parent")) r.set("parent", "");
        if (!r.get("time")) r.set("time", (double)(uint64_t)(dnos::unix_now() * 1000.0));   // ms since 1970, as before
        if (!dnh::append(path, hk, id, r, false)) { printf("NOT WRITTEN\n"); crypto_wipe(hk, 32); return 1; }
        n++;
    }
    crypto_wipe(hk, 32);
    printf("WROTE %d\n", n);
    return 0;
}
