#!/usr/bin/env python3
"""The page's QR encoder (tools/app/ui/main/qr.js; docs/program-spec.md 137.10) against a second one written apart, in
this file: QR1-QR4. Nothing of the program is started; QR3 and QR4 run node on qr.js alone.

The second encoder shares no code and no method with the page's: the field by tables of powers, the correction words
by long division, the modules by row and column from lists written out, the penalties over strings. It makes the one
symbol the page makes: version 3 (29 by 29), level M, byte mode.

    python tools/app/test/test_qr.py [QR1 ...]
"""
import itertools
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "engine", "test")))
from engtest import report, run  # noqa: E402

QRJS = os.path.abspath(os.path.join(HERE, "..", "ui", "main", "qr.js"))
N = 29           # version 3
NDATA, NECC = 44, 26   # level M: one block
# the fixed inputs: an invite link (27 bytes), another, and the most the symbol holds (42 bytes)
INPUTS = ["deepnile://friend/123456789", "deepnile://friend/907130256", "deepnile://friend/123456789?x=ABCDEFGHIJKL"]
# the standard's fifteen format bits for level M, masks 0 to 7, the first bit the highest
FORMAT_M = ["101010000010010", "101000100100101", "101111001111100", "101101101001011",
            "100010111111001", "100000011001110", "100111110010111", "100101010100000"]

# ---- the field: powers of 2 modulo x^8 + x^4 + x^3 + x^2 + 1
EXP, LOG = [0] * 510, [0] * 256
_v = 1
for _i in range(255):
    EXP[_i] = _v
    LOG[_v] = _i
    _v <<= 1
    if _v & 0x100:
        _v ^= 0x11D
for _i in range(255, 510):
    EXP[_i] = EXP[_i - 255]


def gmul(a, b):
    return 0 if a == 0 or b == 0 else EXP[LOG[a] + LOG[b]]


def gen_poly(deg):
    """(x - 2^0)(x - 2^1)...(x - 2^(deg-1)), the highest power first, the leading 1 included"""
    g = [1]
    for i in range(deg):
        nxt = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            nxt[j] ^= c
            nxt[j + 1] ^= gmul(c, EXP[i])
        g = nxt
    return g


def ecc_words(data, deg):
    """the remainder of data * x^deg divided by the generator, by long division"""
    g = gen_poly(deg)
    work = list(data) + [0] * deg
    for i in range(len(data)):
        f = work[i]
        if f:
            for j, c in enumerate(g):
                work[i + j] ^= gmul(c, f)
    return work[len(data):]


def poly_at(words, x):
    v = 0
    for w in words:
        v = gmul(v, x) ^ w
    return v


def codewords(text):
    raw = text.encode("ascii")
    assert 1 <= len(raw) <= 42
    bits = "0100" + format(len(raw), "08b") + "".join(format(b, "08b") for b in raw)
    bits += "0" * min(4, NDATA * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    pads = itertools.cycle([0xEC, 0x11])
    while len(words) < NDATA:
        words.append(next(pads))
    return words + ecc_words(words, NECC)


# ---- the modules, by (row, column); grid[r][c] is 1 for dark, fixed holds the places that are not data's
FINDER = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
ALIGN = ["11111", "10001", "10101", "10001", "11111"]
# where the fifteen format bits go, the highest bit first: beside the top-left finder, and split between the other two
FMT_A = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
FMT_B = [(N - 1, 8), (N - 2, 8), (N - 3, 8), (N - 4, 8), (N - 5, 8), (N - 6, 8), (N - 7, 8),
         (8, N - 8), (8, N - 7), (8, N - 6), (8, N - 5), (8, N - 4), (8, N - 3), (8, N - 2), (8, N - 1)]
MASKS = [lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
         lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
         lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0, lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0]


def format_bits(mask):
    """level M's two bits (00) and the mask's three, times x^10, the remainder by x^10+x^8+x^5+x^4+x^2+x+1 appended,
    the whole xored with 101010000010010"""
    data = mask   # 00 mmm
    rem = data << 10
    for shift in range(4, -1, -1):
        if rem & (1 << (shift + 10)):
            rem ^= 0b10100110111 << shift
    return format(((data << 10) | rem) ^ 0b101010000010010, "015b")


def frame():
    grid = [[0] * N for _ in range(N)]
    fixed = [[False] * N for _ in range(N)]

    def put(r, c, v):
        if 0 <= r < N and 0 <= c < N:
            grid[r][c] = v
            fixed[r][c] = True
    for r0, c0 in ((0, 0), (0, N - 7), (N - 7, 0)):   # the three finders, each with its light line
        for r in range(-1, 8):
            for c in range(-1, 8):
                inside = 0 <= r < 7 and 0 <= c < 7
                put(r0 + r, c0 + c, int(FINDER[r][c]) if inside else 0)
    for i in range(8, N - 8):                          # the timing lines, between the finders
        put(6, i, 1 - i % 2)
        put(i, 6, 1 - i % 2)
    for r in range(5):                                 # the one alignment pattern, its middle at row 22, column 22
        for c in range(5):
            put(20 + r, 20 + c, int(ALIGN[r][c]))
    for r, c in FMT_A + FMT_B:                         # the format's places
        put(r, c, 0)
    put(N - 8, 8, 1)                                   # the dark module
    return grid, fixed


def data_path(fixed):
    """the places data takes, in order: pairs of columns from the right, the first pair read upward, the next downward,
    the right module of a pair before the left; column 6 belongs to no pair"""
    cols = [c for c in range(N - 1, -1, -1) if c != 6]
    out, upward = [], True
    for k in range(0, len(cols), 2):
        pair = cols[k:k + 2]
        rows = range(N - 1, -1, -1) if upward else range(N)
        out += [(r, c) for r in rows for c in pair if not fixed[r][c]]
        upward = not upward
    return out


def score(grid):
    rows = ["".join(map(str, r)) for r in grid]
    lines = rows + ["".join(str(grid[r][c]) for r in range(N)) for c in range(N)]
    s = 0
    for ln in lines:
        for _, run_ in itertools.groupby(ln):
            n = len(list(run_))
            if n >= 5:
                s += n - 2
        for pat in ("10111010000", "00001011101"):
            s += 40 * sum(1 for i in range(N - 10) if ln.startswith(pat, i))
    for r in range(N - 1):
        for c in range(N - 1):
            if grid[r][c] == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                s += 3
    dark = sum(map(sum, grid))
    s += 10 * (abs(dark * 20 - N * N * 10) // (N * N))
    return s


def symbol(text):
    words = codewords(text)
    stream = "".join(format(w, "08b") for w in words)
    best = None
    for m in range(8):
        grid, fixed = frame()
        for (r, c), bit in zip(data_path(fixed), stream):   # the seven places past the stream stay light
            grid[r][c] = int(bit)
        for r in range(N):
            for c in range(N):
                if not fixed[r][c] and MASKS[m](r, c):
                    grid[r][c] ^= 1
        fb = format_bits(m)
        for (r, c), b in list(zip(FMT_A, fb)) + list(zip(FMT_B, fb)):
            grid[r][c] = int(b)
        sc = score(grid)
        if best is None or sc < best[0]:
            best = (sc, m, grid)
    return {"mask": best[1], "rows": ["".join(map(str, r)) for r in best[2]]}


def page(expr):
    """what node says qr.js gives: the file alone, by its module.exports"""
    node = shutil.which("node")
    if not node:
        return None
    src = "const q = require(process.argv[1]); process.stdout.write(JSON.stringify(" + expr + "));"
    out = subprocess.run([node, "-e", src, QRJS, json.dumps(INPUTS)], capture_output=True, text=True, timeout=60)
    return json.loads(out.stdout) if out.returncode == 0 and out.stdout else None


def qr1():
    """the second encoder's own parts hold what the standard gives"""
    fmt = [format_bits(m) for m in range(8)]
    cw = codewords(INPUTS[0])
    synd = [poly_at(cw, EXP[i]) for i in range(NECC)]
    grid, fixed = frame()
    free = sum(1 for r in range(N) for c in range(N) if not fixed[r][c])
    head = cw[:3] == [0x41, 0xB6, 0x46]   # 0100 00011011 01100100 ...: byte mode, 27, then "d" (0x64)
    ok = fmt == FORMAT_M and len(cw) == 70 and not any(synd) and free == 70 * 8 + 7 and head
    report("QR1", ok, f"the eight format words as the standard's table {fmt == FORMAT_M}; 70 codewords {len(cw) == 70}, their 26 syndromes all zero {not any(synd)}; "
           f"the places left for data {free} (567 = 70 codewords and 7 over); the first three codewords {[hex(x) for x in cw[:3]]} {head}")


def qr2():
    """the second encoder's symbol reads back: the format, and the text out of the modules"""
    out = []
    for text in INPUTS:
        s = symbol(text)
        grid = [[int(ch) for ch in row] for row in s["rows"]]
        f1 = "".join(str(grid[r][c]) for r, c in FMT_A)
        f2 = "".join(str(grid[r][c]) for r, c in FMT_B)
        _, fixed = frame()
        bits = "".join(str(grid[r][c] ^ (1 if MASKS[s["mask"]](r, c) else 0)) for r, c in data_path(fixed))
        n = int(bits[4:12], 2)
        back = bytes(int(bits[12 + 8 * i:20 + 8 * i], 2) for i in range(n)).decode("ascii", "replace")
        out.append(f1 == f2 == FORMAT_M[s["mask"]] and bits[:4] == "0100" and back == text and grid[N - 8][8] == 1)
    report("QR2", all(out), f"for each of {len(INPUTS)} texts: both copies of the format name the mask chosen, the mode is byte, and the text read out of the modules is the text given: {out}")


def qr3():
    """the page's codewords are the second encoder's"""
    got = page("JSON.parse(process.argv[2]).map(t => q.codewords(t))")
    if got is None:
        report("QR3", False, "node did not run qr.js (node missing, or the file failed)")
        return
    same = [g == codewords(t) for g, t in zip(got, INPUTS)]
    bad = page("[q.matrix(''), q.matrix('x'.repeat(43)), q.matrix('caf\\u00e9'), q.svg('', 'a')]")
    report("QR3", all(same) and len(got) == len(INPUTS) and bad == [None, None, None, ""],
           f"the 70 codewords the same for each text: {same}; nothing made for an empty text, one of 43 bytes, or one outside printable ASCII: {bad}")


def qr4():
    """the page's symbol is the second encoder's, module for module, and its picture draws exactly its dark modules"""
    got = page("JSON.parse(process.argv[2]).map(t => ({ m: q.matrix(t), s: q.svg(t, 'a <b> \"c\"') }))")
    if got is None:
        report("QR4", False, "node did not run qr.js (node missing, or the file failed)")
        return
    out = []
    for g, text in zip(got, INPUTS):
        mine = symbol(text)
        m, svg = g["m"], g["s"]
        diff = sum(1 for a, b in zip("".join(m["rows"]), "".join(mine["rows"])) if a != b) if len(m["rows"]) == N else -1
        dark = sum(row.count("1") for row in m["rows"])
        drawn = svg.count("h1v1h-1z")
        first = next((f"M{c + 4} {r + 4}h1v1h-1z" for r in range(N) for c in range(N) if m["rows"][r][c] == "1"), "")
        pic = (drawn == dark and first in svg and 'viewBox="0 0 37 37"' in svg and 'role="img"' in svg
               and 'aria-label="a &lt;b&gt; &quot;c&quot;"' in svg and "<b>" not in svg)
        out.append((m["size"] == N and m["mask"] == mine["mask"] and diff == 0, pic, m["mask"], mine["mask"], diff))
    ok = len(out) == len(INPUTS) and all(a and b for a, b, *_ in out)
    report("QR4", ok, "; ".join(f"text {i + 1}: the same 841 modules {a} (differing {d}; mask {pm} here, {mm} in the second encoder), the picture draws each dark module once inside four light ones, labelled and escaped {b}"
                                for i, (a, b, pm, mm, d) in enumerate(out)))


TESTS = {"QR1": qr1, "QR2": qr2, "QR3": qr3, "QR4": qr4}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
