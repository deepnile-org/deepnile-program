// ownercheck: checks the engine's owner files with the network's own functions (tools/mt-dir/mt-card.h and
// tools/mt-block/mt-id.h, read as they are), for the identity tests (docs/program-spec.md 30, ID9).
//   ownercheck ownrec FILE              "OK owner <hex> recovery <hex>" (the OWNREC's own signature checked)
//   ownercheck pairing FILE DEVKEYHEX   "OK owner <hex>" (field 13 by the owner over that device key, and its OWNREC)
//   ownercheck seed HEX                 the Ed25519 public key of a 32-byte seed
#include <cstdio>
#include <fstream>
#include <sstream>
#include <vector>
#include "../../mt-dir/mt-card.h"

static std::vector<std::string> lines_of(const char* file) {
    std::ifstream f(file, std::ios::binary); std::stringstream ss; ss << f.rdbuf();
    std::vector<std::string> v; std::string l;
    for (char ch : ss.str()) { if (ch == '\n' || ch == '\r') { if (!l.empty()) v.push_back(l); l.clear(); } else l.push_back(ch); }
    if (!l.empty()) v.push_back(l);
    return v;
}
static std::string unhexs(const std::string& h) { std::string o(h.size() / 2, 0); return mtid::unhex(h, (uint8_t*)&o[0], o.size()) ? o : std::string(); }

int main(int argc, char** argv) {
    if (argc < 3) { fprintf(stderr, "ownercheck ownrec FILE | pairing FILE DEVKEYHEX | seed HEX\n"); return 1; }
    std::string cmd = argv[1];
    if (cmd == "seed") {
        std::string s = unhexs(argv[2]); if (s.size() != 32) { fprintf(stderr, "a seed is 64 hex\n"); return 1; }
        mtid::DevKey k; mtid::ed25519_keypair((const uint8_t*)s.data(), k.sk, k.pk); printf("%s\n", k.name().c_str()); return 0;
    }
    auto v = lines_of(argv[2]);
    if (cmd == "ownrec") {
        if (v.empty()) { printf("REFUSED: empty\n"); return 2; }
        std::string ow, rec, e = mtcard::ownrec_check(unhexs(v[0]), ow, rec);
        if (!e.empty()) { printf("REFUSED: %s\n", e.c_str()); return 2; }
        printf("OK owner %s recovery %s\n", mtid::hex((const uint8_t*)ow.data(), 32).c_str(), mtid::hex((const uint8_t*)rec.data(), 32).c_str()); return 0;
    }
    if (cmd == "pairing" && argc == 4) {
        if (v.size() != 2) { printf("REFUSED: two lines expected\n"); return 2; }
        std::string ow, e = mtcard::owner_field_check(unhexs(v[0]), unhexs(argv[3]), ow);
        if (!e.empty()) { printf("REFUSED: %s\n", e.c_str()); return 2; }
        std::string o2, r2; e = mtcard::ownrec_check(unhexs(v[1]), o2, r2);
        if (!e.empty() || o2 != ow) { printf("REFUSED: %s\n", e.empty() ? "the OWNREC is another owner's" : e.c_str()); return 2; }
        printf("OK owner %s\n", mtid::hex((const uint8_t*)ow.data(), 32).c_str()); return 0;
    }
    fprintf(stderr, "unknown\n"); return 1;
}
