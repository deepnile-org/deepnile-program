#!/usr/bin/env python3
"""Makes DeepNile-Setup-<version>-x86_64.run (docs/program-spec.md 90.2; round P79): the setup program, then its
payload, then the payload's SHA-256, its length and the end mark, the layout setup.cpp reads.

    python3 tools/installer/linux/pack.py SETUP STAGE VERSION OUT

STAGE holds program/ (the program as it is installed). Every file in a fixed order (sorted paths), each zlib-compressed
at level 9, so the same stage and setup make the same bytes. The programs are 0755, every other file 0644 (never the
stage's own modes). A link in the stage stops it: the setup writes files and folders only.
"""
import hashlib
import json
import os
import re
import struct
import sys
import zlib

PROGRAMS = {"program/dn-shell", "program/dn-engine", "program/mt-node", "program/mt-block"}


def main():
    if len(sys.argv) != 5:
        sys.exit("pack.py SETUP STAGE VERSION OUT")
    setup, stage, version, out = sys.argv[1:5]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit("VERSION is X.Y.Z")
    files = []
    for d, dirs, fs in os.walk(stage):
        dirs.sort()
        for f in fs:
            full = os.path.join(d, f)
            rel = os.path.relpath(full, stage).replace(os.sep, "/")
            if os.path.islink(full) or any(os.path.islink(os.path.join(stage, *rel.split("/")[:i])) for i in range(1, rel.count("/") + 1)):
                sys.exit(f"a link in the stage: {rel}")
            if not rel.startswith("program/"):
                sys.exit(f"a file outside program/: {rel}")
            files.append(rel)
    files.sort()
    if "program/dn-shell" not in files or "program/dn-engine" not in files:
        sys.exit("the stage has no program/dn-shell or program/dn-engine")
    size = sum(os.path.getsize(os.path.join(stage, r)) for r in files)
    entries = [(r, open(os.path.join(stage, r), "rb").read(), 0o755 if r in PROGRAMS else 0o644) for r in files]
    entries.append(("setup.json", json.dumps({"version": version, "size": size}, separators=(",", ":")).encode(), 0o644))
    body = [b"DNPKL1", struct.pack("<I", len(entries))]
    for name, data, mode in entries:
        n = name.encode("utf-8")
        z = zlib.compress(data, 9)
        body += [struct.pack("<H", len(n)), n, struct.pack("<IQQ", mode, len(data), len(z)), z]
    payload = b"".join(body)
    stub = open(setup, "rb").read()
    if stub[:4] != b"\x7fELF":
        sys.exit("SETUP is not an ELF program")
    tmp = out + ".part"
    with open(tmp, "wb") as f:
        f.write(stub + payload + hashlib.sha256(payload).digest() + struct.pack("<Q", len(payload)) + b"DNPKLEND")
    os.chmod(tmp, 0o755)
    os.replace(tmp, out)
    whole = open(out, "rb").read()
    print(f"made {os.path.basename(out)}: {len(entries)} files, {size} bytes installed, {len(whole)} bytes, SHA-256 {hashlib.sha256(whole).hexdigest()}")


if __name__ == "__main__":
    main()
