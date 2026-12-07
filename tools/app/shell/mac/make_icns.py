#!/usr/bin/env python3
"""The program's icon for macOS (plan 10b's M3 and M4; program-spec 74's bundle): brand/deepnile-app-icon.svg, the approved
drawing, rendered (never redrawn) at the sizes an app bundle's .icns holds, packed with a PNG in each entry (the
format iconutil writes: "icns", the file's length, then each entry's four-letter type, its length and its PNG).

    python tools/app/shell/mac/make_icns.py            writes tools/app/shell/mac/DeepNile.icns
    python tools/app/shell/mac/make_icns.py --check    reads it back: every type, size and PNG checked

It renders with Playwright's own Chromium (already on this PC; nothing downloaded), the graphics card off, as the
Windows icon's make_icon.py does. Written on 28 Nov while the Mac was away; iconutil on the Mac reads the same file.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
SVG = os.path.join(ROOT, "brand", "deepnile-app-icon.svg")
OUT = os.path.join(HERE, "DeepNile.icns")
# Apple's types for PNG entries: the point size and its pixels (1x, then 2x)
TYPES = [("icp4", 16), ("icp5", 32), ("icp6", 64), ("ic07", 128), ("ic08", 256), ("ic09", 512), ("ic10", 1024),
         ("ic11", 32), ("ic12", 64), ("ic13", 256), ("ic14", 512)]


GRID = 824 / 1024   # Apple's app icon grid: the shape 824 of 1024 points, centred, so it sits with the Dock's others


def render(sizes):
    from playwright.sync_api import sync_playwright
    import base64
    svg = base64.b64encode(open(SVG, "rb").read()).decode()
    out = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--disable-gpu"])
        for s in sorted(set(sizes)):
            p = b.new_page(viewport={"width": s, "height": s}, device_scale_factor=1)
            w = s * GRID; m = (s - w) / 2   # the drawing scaled whole (never redrawn), a transparent margin round it
            p.set_content('<!doctype html><html><body style="margin:0;background:transparent">'
                          f'<img src="data:image/svg+xml;base64,{svg}" width="{w}" height="{w}" style="display:block;position:absolute;left:{m}px;top:{m}px"></body></html>')
            p.wait_for_function("document.images[0].complete && document.images[0].naturalWidth > 0")
            p.wait_for_timeout(50)
            out[s] = p.screenshot(omit_background=True, clip={"x": 0, "y": 0, "width": s, "height": s})
            p.close()
        b.close()
    return out


def pack(pngs):
    body = b""
    for t, s in TYPES:
        png = pngs[s]
        body += t.encode("ascii") + struct.pack(">I", 8 + len(png)) + png
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


def check(path):
    d = open(path, "rb").read()
    assert d[:4] == b"icns" and struct.unpack(">I", d[4:8])[0] == len(d), "not an icns of its own length"
    at, seen = 8, []
    while at < len(d):
        t = d[at:at + 4].decode("ascii"); n = struct.unpack(">I", d[at + 4:at + 8])[0]
        png = d[at + 8:at + n]
        assert png[:8] == b"\x89PNG\r\n\x1a\n", f"{t}: not a PNG"
        w, h = struct.unpack(">II", png[16:24])   # the IHDR's width and height
        want = dict(TYPES)[t]
        assert (w, h) == (want, want), f"{t}: {w}x{h}, {want} wanted"
        seen.append(t); at += n
    assert seen == [t for t, _ in TYPES], f"types {seen}"
    print(f"{path}: {len(d)} bytes, {len(seen)} entries, each a PNG of its type's size")


def main():
    if "--check" in sys.argv:
        check(OUT); return
    data = pack(render([s for _, s in TYPES]))
    with open(OUT, "wb") as f:
        f.write(data)
    check(OUT)


if __name__ == "__main__":
    main()
