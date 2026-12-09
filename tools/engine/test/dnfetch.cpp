// dnfetch.exe: the program's own downloader (tools\engine\fetch.h, docs/program-spec.md 45) with the reference's command
// line (tools\fetch\dn_fetch.py), for test_fetch_cpp.py. The same code the engine runs.
//   dnfetch fetch MANIFEST [--store DIR] [--install DIR] [--max-mbps N] [--yes-mb N] [--test] [--peer-host HOST:PORT [--peer-dialed HOST]]
//   dnfetch check MANIFEST --install DIR [--store DIR] [--test]
//   dnfetch assemble MANIFEST --run A:B --out FILE [--store DIR] [--test]    (part.h, program-spec 47: dn_share.py's assemble --run)
//   dnfetch serve [--store DIR] [--port N] [--max-kbit N]    (serve.h, program-spec 147: the reference's serve; N 0: a free port)
// --test lets a publisher be http://127.0.0.1 (the suite's own server); exit 0 done, 2 refused (one line "REFUSED: why").
#include <cstdarg>
#include <algorithm>
#include "../json.h"
#include "../fetch.h"
#include "../part.h"
#include "../serve.h"
#include <fstream>
#include <sstream>

// On os.h (program-spec 51, M5b): the arguments in UTF-8 and the store under the system's data folder, on Windows and
// Linux alike (Windows: %LOCALAPPDATA%\DeepNile\store, as before)
int main(int argc0, char** argv0) {
    using namespace dnfetch;
    dnos::console_utf8();
    const std::vector<string> argv = dnos::args(argc0, argv0);
    const int argc = (int)argv.size();
    Opts o;
    dnos::Path la = dnos::data_root();
    o.store = !la.empty() ? U(dnos::join(dnos::join(la, DN_T("DeepNile")), DN_T("store"))) : "store";
    string cmd, man, run, out, peer_host, peer_dialed;
    int port = 0; uint64_t kbit = 0;
    for (int i = 1; i < argc; i++) {
        string a = argv[i];
        auto next = [&]() { return i + 1 < argc ? argv[++i] : string(); };
        if (a == "--store") o.store = next();
        else if (a == "--install") o.install = next();
        else if (a == "--max-mbps") o.max_mbps = atof(next().c_str());
        else if (a == "--yes-mb") o.yes_mb = strtoull(next().c_str(), nullptr, 10);
        else if (a == "--test") o.test = true;
        else if (a == "--peer-host") peer_host = next();       // program-spec 161 (DF19): a holder as the engine's dial would give it, HOST:PORT
        else if (a == "--peer-dialed") peer_dialed = next();   // ... and the address the dial returned, when the case makes it differ from the source's
        else if (a == "--run") run = next();
        else if (a == "--out") out = next();
        else if (a == "--port") port = atoi(next().c_str());
        else if (a == "--max-kbit") kbit = strtoull(next().c_str(), nullptr, 10);
        else if (cmd.empty()) cmd = a;
        else if (man.empty()) man = a;
        else { o.say("REFUSED: an argument this program does not know: " + a); return 2; }
    }
    if (!peer_host.empty()) {   // program-spec 161: one holder, offered after the manifest's sources were left (the engine's own path through fetch.h)
        const string hp = peer_host, dialed = peer_dialed.empty() ? peer_host.substr(0, peer_host.rfind(':')) : peer_dialed;
        o.holders = [hp, dialed](const string& sha) {
            Src s; s.url = "http://" + hp + "/" + sha; s.peer = true; s.dial_host = dialed; s.allow.insert(hp.substr(0, hp.rfind(':')));
            return std::vector<Src>{s};
        };
        o.piece = [&o](const Src&, uint64_t bytes) { o.say("PIECE " + std::to_string((unsigned long long)bytes)); };   // program-spec 169 (DF20): what the engine would tell its node, a line a chunk that passed
    }
    if (cmd == "serve") {   // program-spec 147.3: until it is stopped
        if (!man.empty() || port < 0 || port > 65535) { o.say("REFUSED: serve takes --store, --port and --max-kbit"); return 2; }
        dnserve::Server srv;
        srv.limit(kbit);
        if (!srv.start(W(o.store), port)) { o.say("REFUSED: the port could not be had"); return 2; }
        o.say("SERVE " + o.store + " on 127.0.0.1:" + std::to_string(srv.port()));
        for (;;) std::this_thread::sleep_for(std::chrono::seconds(3600));
    }
    if (cmd != "fetch" && cmd != "check" && cmd != "assemble") { o.say("REFUSED: fetch, check, assemble or serve"); return 2; }
    if (man.empty()) { o.say("REFUSED: a manifest is needed"); return 2; }
    if (cmd == "check" && o.install.empty()) { o.say("REFUSED: check needs --install"); return 2; }
    std::ifstream f(W(man), std::ios::binary);
    if (!f) { o.say("REFUSED: the manifest cannot be read"); return 2; }
    std::stringstream s; s << f.rdbuf();
    if (cmd == "assemble") {
        int A = -1, B = -1;
        if (out.empty() || sscanf(run.c_str(), "%d:%d", &A, &B) != 2) { o.say("REFUSED: assemble needs --run A:B and --out"); return 2; }
        try {
            string h = dnpart::assemble_run(s.str(), A, B, W(out), o);
            o.say("ASSEMBLED run " + run + ": " + out + " sha256 " + h); return 0;
        } catch (dnpart::Bad& b) { o.say("REFUSED: " + b.why); return 2; }
    }
    return dnfetch::run(cmd, s.str(), o);
}
