#!/usr/bin/env python3
"""The program's icon for Linux (docs/program-spec.md 80.2; M7's desktop entry installs the same files): the approved
drawing brand/deepnile-app-icon.svg rendered (never redrawn) at hicolor's sizes, as Windows' make_icon.py and the Mac's
make_icns.py do.

    python tools/app/shell/linux/make_icons.py          writes tools/app/shell/linux/icons/deepnile-N.png and icons.h
    python tools/app/shell/linux/make_icons.py --check  reads them back: each PNG's size, and icons.h holds the same bytes

icons.h carries the PNGs of 16 to 64 px as bytes compiled into the frame: the StatusNotifierItem's pixmaps (tray.inc
decodes them with GDK and gives them as ARGB32). It renders with Playwright's own Chromium (already on this PC; nothing
downloaded), the graphics card off.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
SVG = os.path.join(ROOT, "brand", "deepnile-app-icon.svg")
DIR = os.path.join(HERE, "icons")
HEADER = os.path.join(HERE, "icons.h")
SIZES = (16, 22, 24, 32, 48, 64, 128, 256)     # hicolor's
TRAY = (16, 22, 24, 32, 48, 64)                # the item's pixmaps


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


def header(pngs):
    lines = ["// The approved app icon (brand/deepnile-app-icon.svg, rendered never redrawn) as PNG bytes, written by",
             "// tools/app/shell/linux/make_icons.py: the StatusNotifierItem's pixmaps (docs/program-spec.md 80.2). Do not edit.",
             "#pragma once", "#include <stddef.h>", ""]
    names = []
    for s in TRAY:
        data = pngs[s]
        name = f"DN_ICON_{s}"
        names.append((s, name, len(data)))
        lines.append(f"static const unsigned char {name}[{len(data)}] = {{")
        for i in range(0, len(data), 24):
            lines.append("    " + ", ".join(f"0x{c:02x}" for c in data[i:i + 24]) + ",")
        lines.append("};")
    lines.append("struct DnIcon { int size; const unsigned char* data; size_t len; };")
    lines.append("static const DnIcon DN_ICONS[] = {" + ", ".join(f"{{{s}, {n}, {ln}}}" for s, n, ln in names) + "};")
    return "\n".join(lines) + "\n"


def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def check():
    bad = []
    pngs = {}
    for s in SIZES:
        p = os.path.join(DIR, f"deepnile-{s}.png")
        data = open(p, "rb").read()
        pngs[s] = data
        if png_size(data) != (s, s):
            bad.append(f"{p}: {png_size(data)}")
    if open(HEADER, encoding="utf-8").read() != header(pngs):
        bad.append("icons.h does not hold the PNGs' bytes")
    print("icons: " + ("good: " + ", ".join(map(str, SIZES)) if not bad else "; ".join(bad)))
    return 0 if not bad else 1


def main():
    if "--check" in sys.argv:
        return check()
    pngs = render()
    os.makedirs(DIR, exist_ok=True)
    for s, data in pngs.items():
        with open(os.path.join(DIR, f"deepnile-{s}.png"), "wb") as f:
            f.write(data)
    with open(HEADER, "w", encoding="utf-8", newline="\n") as f:
        f.write(header(pngs))
    print(f"{DIR}: {', '.join(map(str, SIZES))}; {HEADER}: {', '.join(map(str, TRAY))}")
    return check()


if __name__ == "__main__":
    sys.exit(main())
