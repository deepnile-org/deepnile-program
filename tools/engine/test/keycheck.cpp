// keycheck: reads a device key file with the network's own loader (tools/mt-block/mt-id.h's load_key, the one mt-node
// and mt-block use) and prints the device's public key, so the engine's test ID1 can check that the key the engine made
// is the key the device's other programs will read (KEY-I1). It never makes a file: a missing one is exit 2.
//   keycheck FILE
#include <cstdio>
#include <sys/stat.h>
#include "../../mt-block/mt-id.h"
using namespace mtid;

int main(int argc, char** argv) {
    if (argc != 2) { fprintf(stderr, "keycheck FILE\n"); return 1; }
#ifdef _WIN32
    struct _stat st; bool there = _stat(argv[1], &st) == 0;
#else
    struct stat st; bool there = stat(argv[1], &st) == 0;   // Linux (program-spec 51, M5a)
#endif
    if (!there) { fprintf(stderr, "no such file\n"); return 2; }
    DevKey k;
    std::string bad = load_key(argv[1], k);
    if (!bad.empty()) { fprintf(stderr, "%s\n", bad.c_str()); return 3; }
    printf("%s\n", k.name().c_str());
    return 0;
}
