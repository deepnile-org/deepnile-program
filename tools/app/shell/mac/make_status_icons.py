#!/usr/bin/env python3
"""The icon in the Mac's menu bar (docs/program-spec.md 139.2): the approved mark as two template images, written as PNG
bytes into status_icons.h, which the frame compiles in (status.inc makes an NSImage of them and marks it a template,
so macOS colours it for a light or a dark menu bar by itself).

    python tools/app/shell/mac/make_status_icons.py            writes tools/app/shell/mac/status_icons.h
    python tools/app/shell/mac/make_status_icons.py --check    makes them again and reads the header back: the same bytes

The mark is not redrawn: its approved rendering brand/png/deepnile-mark-512.png (the mark alone on a clear ground) is
read, its coverage (the alpha) taken, and averaged down by whole squares of pixels to 16 points inside an 18 point
canvas, at one and at two pixels a point. A template image is its alpha alone: every pixel here is black with that
alpha. The second look (sharing paused, design spec 9e: "dimmed with a small grey dot") is the same mark at 45% with a
full dot at its lower corner, a clear ring round the dot. Python's own modules only (zlib, struct): no browser, nothing
downloaded, and the same bytes on every computer.
"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
MARK = os.path.join(ROOT, "brand", "png", "deepnile-mark-512.png")
HEADER = os.path.join(HERE, "status_icons.h")
CANVAS, GLYPH = 18, 16            # points: the canvas a menu bar's item takes, and the mark inside it
SCALES = (1, 2)                   # pixels a point: a plain screen and a Retina one
DIM = 0.45                        # the paused look's mark
DOT = (13.5, 13.5, 3.0, 4.5)      # the paused look's dot, in points from the top-left: centre x, centre y, radius, clear ring
SIG = b"\x89PNG\r\n\x1a\n"


def png_read(path):
    """an 8-bit RGBA PNG, not interlaced: (width, height, rows of bytes)"""
    d = open(path, "rb").read()
    assert d[:8] == SIG, "not a PNG"
    at, idat, head = 8, b"", None
    while at < len(d):
        n, kind = struct.unpack(">I4s", d[at:at + 8])
        body = d[at + 8:at + 8 + n]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        at += 12 + n
    w, h, depth, colour, _, _, lace = head
    assert (depth, colour, lace) == (8, 6, 0), "8-bit RGBA, not interlaced, wanted"
    raw, bpp, stride = zlib.decompress(idat), 4, w * 4
    rows, prev, p = [], bytearray(stride), 0
    for _ in range(h):
        f = raw[p]
        row = bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        for i in range(stride):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                row[i] = (row[i] + a) & 255
            elif f == 2:
                row[i] = (row[i] + b) & 255
            elif f == 3:
                row[i] = (row[i] + ((a + b) >> 1)) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
            else:
                assert f == 0, "a PNG filter this reader does not know"
        rows.append(row)
        prev = row
    return w, h, rows


def png_write(w, h, alpha):
    """black with the given alpha (rows of floats 0..255), 8-bit RGBA, each row unfiltered"""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw += bytes((0, 0, 0, max(0, min(255, int(alpha[y][x] + 0.5)))))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    return SIG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


def png_size(data):
    return struct.unpack(">II", data[16:24]) if data[:8] == SIG and data[12:16] == b"IHDR" else None


def plain(k, src):
    """the mark's coverage on a CANVAS*k square: GLYPH*k pixels of it, each the average of a whole square of the source"""
    sw, sh, rows = src
    n, g = CANVAS * k, GLYPH * k
    assert sw == sh and sw % g == 0, "the source's side must be a whole multiple of the mark's pixels"
    f, off = sw // g, (n - g) // 2
    out = [[0.0] * n for _ in range(n)]
    for y in range(g):
        for x in range(g):
            t = 0
            for yy in range(y * f, y * f + f):
                r = rows[yy]
                for xx in range(x * f, x * f + f):
                    t += r[xx * 4 + 3]
            out[y + off][x + off] = t / (f * f)
    return out


def paused(k, a):
    """the mark dimmed, a clear ring cut, a full dot in it (each pixel's share of the circles by 8 by 8 points of it)"""
    n = CANVAS * k
    cx, cy, r, ring = (v * k for v in DOT)
    out = [[v * DIM for v in row] for row in a]
    for y in range(n):
        for x in range(n):
            if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 > (ring + 1.5) ** 2:
                continue
            in_ring = in_dot = 0
            for sy in range(8):
                for sx in range(8):
                    d2 = (x + (sx + 0.5) / 8 - cx) ** 2 + (y + (sy + 0.5) / 8 - cy) ** 2
                    in_ring += d2 <= ring * ring
                    in_dot += d2 <= r * r
            out[y][x] = out[y][x] * (1 - in_ring / 64) + 255 * in_dot / 64
    return out


def make():
    src = png_read(MARK)
    pngs = []
    for k in SCALES:
        a = plain(k, src)
        pngs.append((f"DN_STATUS_{CANVAS * k}", png_write(CANVAS * k, CANVAS * k, a)))
        pngs.append((f"DN_STATUS_PAUSED_{CANVAS * k}", png_write(CANVAS * k, CANVAS * k, paused(k, a))))
    return pngs


def header(pngs):
    lines = ["// The icon in the Mac's menu bar (docs/program-spec.md 139.2): the approved mark (brand/png/deepnile-mark-512.png,",
             "// averaged down, never redrawn) as template PNGs of 18 points, at one and at two pixels a point; and the paused",
             "// look, dimmed with a dot. Written by tools/app/shell/mac/make_status_icons.py. Do not edit.",
             "#pragma once", "#include <stddef.h>", ""]
    for name, data in pngs:
        lines.append(f"static const unsigned char {name}[{len(data)}] = {{")
        for i in range(0, len(data), 24):
            lines.append("    " + ", ".join(f"0x{c:02x}" for c in data[i:i + 24]) + ",")
        lines.append("};")
    return "\n".join(lines) + "\n"


def check():
    pngs = make()
    bad = []
    for name, data in pngs:
        want = int(name.rsplit("_", 1)[1])
        if png_size(data) != (want, want):
            bad.append(f"{name}: {png_size(data)}")
    if not os.path.exists(HEADER) or open(HEADER, encoding="utf-8").read() != header(pngs):
        bad.append("status_icons.h does not hold these bytes")
    print("status icons: " + ("good: " + ", ".join(f"{n} {len(d)} bytes" for n, d in pngs) if not bad else "; ".join(bad)))
    return 0 if not bad else 1


def main():
    if "--check" in sys.argv:
        return check()
    with open(HEADER, "w", encoding="utf-8", newline="\n") as f:
        f.write(header(make()))
    return check()


if __name__ == "__main__":
    sys.exit(main())
