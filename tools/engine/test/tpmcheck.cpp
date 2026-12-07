// tpmcheck: mt-id.h's one 'T' writer on its own (docs/program-spec.md 102, link-security-spec 9e.1's tests). It seals a
// test seed with this machine's TPM (or the test switch DN_TEST_TPM_SOCKET's swtpm) and writes the file, never over
// another; reads are keycheck's (load_key, the readers' one path).
//   tpmcheck seal OUT HEX     HEX: the test seed's 64 lower-case hex. Prints the seed's public key and exits 0;
//                             "no_tpm WHY" exit 4 (no TPM answers: no file); "refused WHY" exit 3; a file there: exit 2
#include <cstdio>
#include <sys/stat.h>
#include "../../mt-block/mt-id.h"
using namespace mtid;

int main(int argc, char** argv) {
    if (argc != 4 || std::string(argv[1]) != "seal") { fprintf(stderr, "tpmcheck seal OUT HEX\n"); return 1; }
    uint8_t seed[32];
    if (!unhex(argv[3], seed, 32)) { fprintf(stderr, "HEX: 64 lower-case hex characters\n"); return 1; }
    struct stat st;
    if (stat(argv[2], &st) == 0) { fprintf(stderr, "%s exists: a key is never written over\n", argv[2]); return 2; }
    std::string bytes; bool no_tpm = false;
    const std::string why = seal_seed_tpm(seed, bytes, &no_tpm);
    DevKey k; ed25519_keypair(seed, k.sk, k.pk); crypto_wipe(seed, 32);
    if (!why.empty()) { printf("%s %s\n", no_tpm ? "no_tpm" : "refused", why.c_str()); return no_tpm ? 4 : 3; }
    FILE* f = fopen(argv[2], "wb");
    if (!f) { fprintf(stderr, "cannot write %s\n", argv[2]); return 1; }
    const bool ok = fwrite(bytes.data(), 1, bytes.size(), f) == bytes.size();
    if (fclose(f) != 0 || !ok) { fprintf(stderr, "cannot write %s\n", argv[2]); return 1; }
    printf("%s\n", k.name().c_str());
    return 0;
}
