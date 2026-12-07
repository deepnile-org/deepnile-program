#!/usr/bin/env python3
"""The program's icon for Windows (docs/program-spec.md 27): brand/deepnile-app-icon.svg, the approved drawing,
rendered (never redrawn) at the sizes Windows asks for, packed into one .ico with a PNG in each entry.

    python tools/app/shell/win/make_icon.py        writes tools/app/shell/win/deepnile.ico

It renders with Playwright's own Chromium (already on this PC; nothing downloaded), the graphics card off.
"""
import io
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
SVG = os.path.join(ROOT, "brand", "deepnile-app-icon.svg")
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def render():
    from playwright.sync_api import sync_playwright
    import base64
    svg = base64.b64encode(open(SVG, "rb").read()).decode()
    out = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--disable-gpu"])
        for s in SIZES:
            p = b.new_page(viewport={"width": s, "height": s}, device_scale_factor=1)
            p.set_content('<!doctype html><html><body style="margin:0;background:transparent">'
                          f'<img src="data:image/svg+xml;base64,{svg}" width="{s}" height="{s}" style="display:block"></body></html>')
            p.wait_for_function("document.images[0].complete && document.images[0].naturalWidth > 0")
            p.wait_for_timeout(50)
            out[s] = p.screenshot(omit_background=True, clip={"x": 0, "y": 0, "width": s, "height": s})
            p.close()
        b.close()
    return out


def pack(pngs):
    n = len(pngs)
    head = struct.pack("<HHH", 0, 1, n)
    entries, data, off = b"", b"", 6 + 16 * n
    for s in sorted(pngs):
        png = pngs[s]
        dim = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), off)
        data += png
        off += len(png)
    return head + entries + data


def main():
    ico = pack(render())
    path = os.path.join(HERE, "deepnile.ico")
    with open(path, "wb") as f:
        f.write(ico)
    print(f"{path}: {len(ico)} bytes, sizes {', '.join(map(str, SIZES))}")


if __name__ == "__main__":
    main()
