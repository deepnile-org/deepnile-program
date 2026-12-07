// tufclient.exe: the program's own TUF client (tools\engine\tuf.h) on the command line, for the update suite
// (test_update.py) and the TUF project's conformance suite (docs/program-spec.md 42.8, UP17). The same code the engine runs.
//   tufclient update --metadata-dir D --mirror URL [--mirror URL2] --targets-url URL [--targets-url URL2] --store S
//                    [--device-pub HEX] [--installed VERSION] [--require-log] [--heads-heard FILE] [--now UNIX]
//       as tools\fetch\dn_update.py: refresh, the log (4d), then each target: HALTED, REFUSED (older), WAIT (cohort) or
//       TARGET verified into S; exit 0 updated, 2 refused (one line "REFUSED <why>: <what>")
//   tufclient --metadata-dir D init ROOT.json        the first trust (the conformance suite's CLI: tuf-conformance's
//   tufclient --metadata-dir D --metadata-url URL refresh                     CLIENT-CLI.md; the command may come after the
//   tufclient ... --target-name NAME [--target-name NAME ...] --target-base-url URL --target-dir DIR download   options)
//   tufclient get URL                                 one GET, its status and how long it took (UP25, by hand: P34's limits)
//   exit 0 done, 1 refused or failed (the suite's contract; "update" keeps 2 for a refusal, as dn_update.py). The time is
//   the system's unless DN_TUF_NOW (seconds since 1970, UTC) says otherwise: the suite's faketime.exe sets it.
#include "../tuf.h"
#include "../tufhttp.h"
#include <chrono>
#include <cstdio>
#include <fcntl.h>
#ifdef _WIN32
#include <io.h>
#endif
#include <fstream>
#include <sstream>

using std::string;
static string slurp(const string & p, bool & ok) { std::ifstream f(p, std::ios::binary); std::stringstream s; s << f.rdbuf(); ok = (bool) f; return s.str(); }
static bool put(const string & p, const string & b) {
    string tmp = p + ".tmp";
    { std::ofstream f(tmp, std::ios::binary | std::ios::trunc); if (!f) return false; f.write(b.data(), (std::streamsize) b.size()); if (!f) return false; }
    return dnos::rename_over(dnos::from_utf8(tmp), dnos::from_utf8(p));   // os.h (M5b): Windows' MoveFileEx, Linux's rename
}
// a file in a folder, by the system's separator (os.h's join; M5b)
static string at(const string & d, const string & n) { return dnos::to_utf8(dnos::join(dnos::from_utf8(d), dnos::from_utf8(n))); }
static string slash(string u) { if (!u.empty() && u.back() != '/') u += '/'; return u; }

// the reader's refusals and RFC 9162's proofs (UP13): every case must come out as written here
static int selftest() {
    int bad = 0;
    auto expect = [&](const char * name, const string & text, bool ok) {
        tuf::V v; string err; bool got = tuf::parse(text, v, err);
        if (got != ok) { printf("FAIL %s: %s\n", name, got ? "taken" : err.c_str()); bad++; }
    };
    expect("a float", "{\"a\":1.5}", false);
    expect("an exponent", "{\"a\":1e3}", false);
    expect("a duplicate key", "{\"a\":1,\"a\":2}", false);
    expect("a lone surrogate", "\"\\ud800\"", false);
    expect("a surrogate pair", "\"\\ud83d\\ude00\"", true);
    expect("a raw control character", "\"a\x01b\"", false);
    expect("an integer past 2^53", "9007199254740992", false);
    expect("a leading zero", "01", false);
    expect("bytes after the value", "{} x", false);
    expect("invalid UTF-8", "\"\xc3\x28\"", false);
    expect("an overlong UTF-8", "\"\xc0\xaf\"", false);
    string deep; for (int k = 0; k < 40; k++) deep += "["; for (int k = 0; k < 40; k++) deep += "]";
    expect("nested 40 deep", deep, false);
    expect("a plain object", "{\"b\":[1,true,null,\"x\"],\"a\":{}}", true);
    tuf::V v; string err; tuf::parse("{\"b\":\"q\\\"\\\\\",\"a\":[1,-2]}", v, err);
    if (tuf::canon(v) != "{\"a\":[1,-2],\"b\":\"q\\\"\\\\\"}") { printf("FAIL the canonical form: %s\n", tuf::canon(v).c_str()); bad++; }
    tuf::Client c; tuf::Meta tg;
    tuf::parse("{\"signed\":{\"targets\":{\"a/b\":{},\"../x\":{},\"a/../x\":{},\"/x\":{},\"c\\\\d\":{},\"C:x\":{}}},\"signatures\":[]}", tg.env, err);
    c.tg = tg; c.tg.sg = c.tg.env.get("signed"); c.have_tg = true;
    if (!c.target("a/b") || c.target("../x") || c.target("a/../x") || c.target("/x") || c.target("c\\d") || c.target("C:x")) { printf("FAIL the target paths\n"); bad++; }
    // RFC 9162: every m <= n <= 33, as merkle.py --selfcheck, against trees built here
    std::vector<string> leaves; for (int k = 0; k < 33; k++) leaves.push_back(tuf::leaf_hash("release " + std::to_string(k)));
    std::function<string(size_t, size_t)> mth = [&](size_t a, size_t n) -> string {
        if (n == 1) return leaves[a];
        size_t k = 1; while (k * 2 < n) k *= 2;
        return tuf::node_hash(mth(a, k), mth(a + k, n - k));
    };
    std::function<std::vector<string>(size_t, size_t, size_t, bool)> sub = [&](size_t m, size_t a, size_t n, bool b) -> std::vector<string> {
        if (m == n) return b ? std::vector<string>{} : std::vector<string>{mth(a, n)};
        size_t k = 1; while (k * 2 < n) k *= 2;
        std::vector<string> o;
        if (m <= k) { o = sub(m, a, k, b); o.push_back(mth(a + k, n - k)); }
        else { o = sub(m - k, a + k, n - k, false); o.push_back(mth(a, k)); }
        return o;
    };
    std::function<std::vector<string>(size_t, size_t, size_t)> inc = [&](size_t i, size_t a, size_t n) -> std::vector<string> {
        if (n == 1) return {};
        size_t k = 1; while (k * 2 < n) k *= 2;
        std::vector<string> o;
        if (i < k) { o = inc(i, a, k); o.push_back(mth(a + k, n - k)); } else { o = inc(i - k, a + k, n - k); o.push_back(mth(a, k)); }
        return o;
    };
    for (size_t n = 1; n <= 33; n++) {
        string hn = mth(0, n);
        for (size_t m = 1; m <= n; m++) {
            auto p = sub(m, 0, n, true);
            if (!tuf::verify_consistency(m, n, mth(0, m), hn, p)) { printf("FAIL consistency %zu -> %zu refused\n", m, n); bad++; }
            if (m < n && tuf::verify_consistency(m, n, mth(0, m), tuf::sha256("another root"), p)) { printf("FAIL a wrong root taken %zu -> %zu\n", m, n); bad++; }
        }
        for (size_t i = 0; i < n; i++) if (!tuf::verify_inclusion(i, n, leaves[i], hn, inc(i, 0, n))) { printf("FAIL inclusion %zu of %zu\n", i, n); bad++; }
    }
    printf("limits: resolve %d ms, connect %d ms, send and read %d ms\n", tufhttp::RESOLVE_MS, tufhttp::CONNECT_MS, tufhttp::IO_MS);   // UP25
    if (tufhttp::RESOLVE_MS != 5000 || tufhttp::CONNECT_MS != 5000 || tufhttp::IO_MS != 15000) { printf("FAIL the limits are not 42.1's\n"); bad++; }
    {   // 42.1's rule 2 (UP24's core): the mirror that answered is asked first for the next files, the silent one not again
        tuf::Client m; m.mirrors = {"a/", "b/"}; std::vector<string> asked;
        m.fetch = [&](const string & url, size_t, string & body) { asked.push_back(url.substr(0, 1)); body = "x"; return url[0] == 'a' ? 0 : 200; };
        string b; int s1 = m.get(m.mirrors, "one", 10, b), s2 = m.get(m.mirrors, "two", 10, b), s3 = m.get(m.mirrors, "three", 10, b);
        string seq; for (auto & x : asked) seq += x;
        if (s1 != 200 || s2 != 200 || s3 != 200 || seq != "abbb" || m.first != 1) { printf("FAIL the mirror order: %s, first %zu\n", seq.c_str(), m.first); bad++; }
        tuf::Client q; q.mirrors = {"a/", "b/"}; q.first = 1; asked.clear();   // the other way: b silent now, a answers
        q.fetch = [&](const string & url, size_t, string & body) { asked.push_back(url.substr(0, 1)); body = "x"; return url[0] == 'b' ? 0 : 200; };
        q.get(q.mirrors, "one", 10, b); q.get(q.mirrors, "two", 10, b); seq.clear(); for (auto & x : asked) seq += x;
        if (seq != "baa" || q.first != 0) { printf("FAIL the mirror order back: %s, first %zu\n", seq.c_str(), q.first); bad++; }
        tuf::Client z; z.mirrors = {"a/", "b/"}; asked.clear();   // both silent: each asked once a file, 0 returned
        z.fetch = [&](const string & url, size_t, string &) { asked.push_back(url.substr(0, 1)); return 0; };
        int sz = z.get(z.mirrors, "one", 10, b);
        if (sz != 0 || asked.size() != 2 || z.first != 0) { printf("FAIL both silent: %d, %zu asked\n", sz, asked.size()); bad++; }
    }
    printf(bad ? "== selftest: %d failed\n" : "== selftest: all pass%.0d\n", bad);
    return bad ? 1 : 0;
}

int main(int argc, char ** argv) {
    if (argc < 2) { fprintf(stderr, "tufclient update|init|refresh|download|canon|selftest ...\n"); return 2; }
    if (string(argv[1]) == "selftest") return selftest();
    if (string(argv[1]) == "get" && argc == 3) {   // UP25: one GET with the client's own limits
        string body; auto t0 = std::chrono::steady_clock::now();
        int st = tufhttp::get(argv[2], 1 << 20, body);
        printf("GET status %d after %.1f s (%zu bytes)\n", st, std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count(), body.size());
        return 0;
    }
    if (string(argv[1]) == "canon" && argc == 3) {   // the canonical form of a file's JSON, to compare with securesystemslib's
        bool ok; string b = slurp(argv[2], ok); tuf::V v; string err;
        if (!ok || !tuf::parse(b, v, err)) { printf("REFUSED format: %s\n", err.c_str()); return 2; }
        string c = tuf::canon(v);
#ifdef _WIN32
        _setmode(_fileno(stdout), _O_BINARY);   // Linux's stdout is binary already (M5b)
#endif
        fwrite(c.data(), 1, c.size(), stdout); return 0;   // bytes as they are
    }
    string cmd, dir, store, device, installed, heads, target_dir, root_file;
    std::vector<string> mirrors, bases, targets; bool require = false; int64_t now = (int64_t) time(nullptr);
    if (const char * fake = getenv("DN_TUF_NOW")) now = strtoll(fake, nullptr, 10);
    static const std::set<string> CMDS = {"update", "init", "refresh", "download"};
    for (int k = 1; k < argc; k++) {
        string a = argv[k]; auto nx = [&]() { return k + 1 < argc ? string(argv[++k]) : string(); };
        if (a == "--metadata-dir") dir = nx();
        else if (a == "--mirror" || a == "--metadata-url") mirrors.push_back(slash(nx()));
        else if (a == "--targets-url" || a == "--target-base-url") bases.push_back(slash(nx()));
        else if (a == "--store" || a == "--target-dir") store = target_dir = nx();
        else if (a == "--device-pub") device = nx();
        else if (a == "--installed") installed = nx();
        else if (a == "--heads-heard") heads = nx();
        else if (a == "--target-name") targets.push_back(nx());
        else if (a == "--require-log") require = true;
        else if (a == "--now") now = strtoll(nx().c_str(), nullptr, 10);
        else if (a.compare(0, 2, "--") != 0) { if (cmd.empty() && CMDS.count(a)) cmd = a; else root_file = a; }
        else { fprintf(stderr, "unknown %s\n", a.c_str()); return 2; }
    }
    const int FAIL = cmd == "update" ? 2 : 1;
    if (cmd.empty()) { fprintf(stderr, "no command (update, init, refresh, download)\n"); return FAIL; }
    if (dir.empty()) { fprintf(stderr, "--metadata-dir is needed\n"); return FAIL; }
    dnos::make_dir(dnos::from_utf8(dir));   // os.h (M5b)
    if (cmd == "init") {
        bool ok; string b = slurp(root_file, ok);
        if (!ok || !put(at(dir, "root.json"), b)) { printf("REFUSED format: the root could not be kept\n"); return FAIL; }
        printf("INIT root.json kept\n"); return 0;
    }
    tuf::Client c;
    c.mirrors = mirrors; c.target_bases = bases; c.now = now;
    c.fetch = [](const string & url, size_t max, string & body) { return tufhttp::get(url, max, body); };
    c.store = [&](const string & n, const string & b) { return put(at(dir, n), b); };
    c.read = [&](const string & n, string & b) { bool ok; b = slurp(at(dir, n), ok); return ok; };
    c.drop = [&](const string & n) { dnos::remove(dnos::from_utf8(at(dir, n))); };   // os.h (M5b)
    tuf::Err e;
    bool ok = c.refresh(e);
    for (auto & l : c.log) printf("%s\n", l.c_str());
    if (!ok) { printf("REFUSED %s: %s\n", e.why.c_str(), e.msg.c_str()); return FAIL; }
    if (cmd == "refresh") { printf("REFRESHED\n"); return 0; }
    if (cmd == "download") {   // in order, one client; stop at the first that fails; one already here with its signed hashes is kept
        dnos::make_dir(dnos::from_utf8(target_dir));   // os.h (M5b)
        for (auto & target : targets) {
            string name = target; for (auto & ch : name) if (ch == '/') ch = '_';
            string have; bool here; have = slurp(at(target_dir, name), here);
            tuf::Err ce;
            if (here && c.target(target) && tuf::length_hashes(have, c.target(target), target, ce)) { printf("CACHED %s\n", target.c_str()); continue; }
            string bytes;
            if (!c.download(target, bytes, e)) { printf("REFUSED %s: %s\n", e.why.c_str(), e.msg.c_str()); return FAIL; }
            if (!put(at(target_dir, name), bytes)) { printf("REFUSED format: not kept\n"); return FAIL; }
            printf("DOWNLOADED %s\n", target.c_str());
        }
        return 0;
    }
    if (cmd != "update") { fprintf(stderr, "unknown command %s\n", cmd.c_str()); return 2; }
    // as dn_update.py: the log, then each target
    string hh; if (!heads.empty()) { bool hok; hh = slurp(heads, hok); }
    size_t shown = c.log.size();   // the refresh's lines were printed above; the log check's own come now
    bool logged = c.log_check(require, hh, e);
    for (size_t k = shown; k < c.log.size(); k++) printf("%s\n", c.log[k].c_str());
    if (!logged) { printf("REFUSED %s: %s\n", e.why.c_str(), e.msg.c_str()); return 2; }
    std::set<string> halted = tuf::halted(c.root);
    double u = 0;
    if (!device.empty()) { string pk; if (!tuf::unhex(device, pk, 32)) { printf("REFUSED format: --device-pub is not 64 hex\n"); return 2; } u = tuf::cohort(pk); }
    int done = 0;
    dnos::make_dir(dnos::from_utf8(store));   // os.h (M5b)
    for (auto & kv : c.tg.sg->get("targets")->o) {
        const string & path = kv.first;
        const tuf::V * cu = kv.second.get("custom");
        string ver = cu && cu->get("version") && cu->get("version")->is(tuf::V::STR) ? cu->get("version")->s : "";
        string stage = cu && cu->get("stage") && cu->get("stage")->is(tuf::V::STR) ? cu->get("stage")->s : "1.0";
        if (halted.count(ver)) { printf("HALTED %s: version %s is halted; not installed\n", path.c_str(), ver.c_str()); continue; }
        if (!installed.empty() && tuf::vkey(ver) < tuf::vkey(installed)) { printf("REFUSED %s: version %s is older than the installed %s (UT-I2): not installed\n", path.c_str(), ver.c_str(), installed.c_str()); continue; }
        if (u >= atof(stage.c_str())) { printf("WAIT %s: this device's cohort %.4f is outside stage %s\n", path.c_str(), u, stage.c_str()); continue; }
        string bytes; tuf::Err te;
        if (!c.download(path, bytes, te)) { printf("REFUSED %s: %s: %s\n", path.c_str(), te.why.c_str(), te.msg.c_str()); return 2; }
        string name = path; for (auto & ch : name) if (ch == '/') ch = '_';
        if (!put(at(store, name), bytes)) { printf("REFUSED %s: not kept\n", path.c_str()); return 2; }
        done++; printf("TARGET %s: verified (version %s)\n", path.c_str(), ver.c_str());
    }
    printf("UPDATED: %d targets of release metadata v%lld\n", done, (long long) c.tg.version);
    return 0;
}
