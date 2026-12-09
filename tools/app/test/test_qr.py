#!/usr/bin/env python3
"""The page's QR encoder (tools/app/ui/main/qr.js; docs/program-spec.md 137.10) against a second one written apart, in
this file: QR1-QR8. Nothing of the program is started; QR3, QR4, QR7 and QR8 run node on qr.js alone.

The second encoder shares no code and no method with the page's: the field by tables of powers, the correction words
by long division, the standard's tables written out as the standard prints them (the blocks as count, codewords and
data codewords; what each version holds; the bits left over; the version words), the modules by row and column from
lists written out, the penalties over strings. It makes the symbols the page makes: level M, byte mode, the smallest
of versions 1 to 10 that holds the text.

QR1-QR4 are the link of nine digits (27 bytes, version 3, 29 by 29). QR5-QR8 are the versions: the tables, the keyed
link (139 bytes, version 8, 49 by 49), a text on each side of every step that matters (26 and 27 bytes, 42 and 43,
122 and 123, 152 and 153, 213 and 214: nothing is made for 214), and the version words of versions 7 to 10.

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
# the fixed inputs: an invite link (27 bytes), another, and the most version 3 holds (42 bytes)
INPUTS = ["deepnile://friend/123456789", "deepnile://friend/907130256", "deepnile://friend/123456789?x=ABCDEFGHIJKL"]
# a keyed link, made up for this test: the letter k and 120 characters of a-z and 2-7 (139 bytes)
KEYED = "deepnile://friend/k" + ("765432zyxwvutsrqponmlkjihgfedcba" * 4)[:120]
# texts cut to a length: the last that a version holds and the first that needs the next one
FILL = "deepnile://friend/k" + "abcdefghijklmnopqrstuvwxyz234567" * 7
LENGTHS = [26, 27, 42, 43, 122, 123, 152, 153, 213, 214]
WANT = [2, 3, 3, 4, 7, 8, 8, 9, 10, None]   # the version each takes; none holds 214 bytes
STEPS = [FILL[:n] for n in LENGTHS]
# the standard's fifteen format bits for level M, masks 0 to 7, the first bit the highest
FORMAT_M = ["101010000010010", "101000100100101", "101111001111100", "101101101001011",
            "100010111111001", "100000011001110", "100111110010111", "100101010100000"]

# ---- the standard's tables for level M, versions 1 to 10
# the blocks: (how many, the codewords of one, the data codewords of one)
LEVEL_M = {1: [(1, 26, 16)], 2: [(1, 44, 28)], 3: [(1, 70, 44)], 4: [(2, 50, 32)], 5: [(2, 67, 43)],
           6: [(4, 43, 27)], 7: [(4, 49, 31)], 8: [(2, 60, 38), (2, 61, 39)], 9: [(3, 58, 36), (2, 59, 37)],
           10: [(4, 69, 43), (1, 70, 44)]}
TOTAL = {1: 26, 2: 44, 3: 70, 4: 100, 5: 134, 6: 172, 7: 196, 8: 242, 9: 292, 10: 346}   # all the codewords
HOLDS = {1: 14, 2: 26, 3: 42, 4: 62, 5: 84, 6: 106, 7: 122, 8: 152, 9: 180, 10: 213}     # bytes, in byte mode
LEFT_OVER = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0, 10: 0}                # modules past the codewords
ALIGN_AT = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42],
            9: [6, 26, 46], 10: [6, 28, 50]}
VERSION_WORDS = {7: 0x07C94, 8: 0x085BC, 9: 0x09A99, 10: 0x0A4D3}   # the eighteen bits, as the standard prints them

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


def side(ver):
    return 17 + 4 * ver


def version_for(nbytes):
    """the smallest version whose line in the standard's table holds that many bytes; None past version 10"""
    return next((v for v in range(1, 11) if 1 <= nbytes <= HOLDS[v]), None)


def block_sizes(ver):
    """for each block in its order: (its correction codewords, its data codewords)"""
    return [(whole - data, data) for count, whole, data in LEVEL_M[ver] for _ in range(count)]


def blocks_of(text):
    """the version, and each block as (its data codewords, its correction codewords); (None, []) for a text too long"""
    raw = text.encode("ascii")
    ver = version_for(len(raw))
    if ver is None:
        return None, []
    sizes = block_sizes(ver)
    ndata = sum(d for _, d in sizes)
    bits = "0100" + format(len(raw), "016b" if ver >= 10 else "08b") + "".join(format(b, "08b") for b in raw)
    bits += "0" * min(4, ndata * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    pads = itertools.cycle([0xEC, 0x11])
    while len(words) < ndata:
        words.append(next(pads))
    out, at = [], 0
    for necc, nd in sizes:
        part = words[at:at + nd]
        at += nd
        out.append((part, ecc_words(part, necc)))
    return ver, out


def codewords(text):
    """the codewords in the order the symbol carries them: the blocks' data woven one codeword from each in turn (a
    shorter block runs out first), then their correction codewords woven the same way; None for a text too long"""
    ver, blocks = blocks_of(text)
    if ver is None:
        return None
    woven = [w for column in itertools.zip_longest(*(d for d, _ in blocks)) for w in column if w is not None]
    woven += [w for column in zip(*(e for _, e in blocks)) for w in column]
    return woven


# ---- the modules, by (row, column); grid[r][c] is 1 for dark, fixed holds the places that are not data's
FINDER = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
ALIGN = ["11111", "10001", "10101", "10001", "11111"]
# where the fifteen format bits go, the highest bit first: beside the top-left finder, and split between the other two
FMT_A = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
MASKS = [lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
         lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
         lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0, lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0]


def fmt_b(n):
    """the format's second copy in a symbol of side n, the highest bit first"""
    return ([(n - 1, 8), (n - 2, 8), (n - 3, 8), (n - 4, 8), (n - 5, 8), (n - 6, 8), (n - 7, 8)] +
            [(8, n - 8), (8, n - 7), (8, n - 6), (8, n - 5), (8, n - 4), (8, n - 3), (8, n - 2), (8, n - 1)])


def format_bits(mask):
    """level M's two bits (00) and the mask's three, times x^10, the remainder by x^10+x^8+x^5+x^4+x^2+x+1 appended,
    the whole xored with 101010000010010"""
    data = mask   # 00 mmm
    rem = data << 10
    for shift in range(4, -1, -1):
        if rem & (1 << (shift + 10)):
            rem ^= 0b10100110111 << shift
    return format(((data << 10) | rem) ^ 0b101010000010010, "015b")


def version_bits(ver):
    """the version's six bits times x^12, the remainder by x^12+x^11+x^10+x^9+x^8+x^5+x^2+1 appended: eighteen bits"""
    rem = ver << 12
    for shift in range(5, -1, -1):
        if rem & (1 << (shift + 12)):
            rem ^= 0b1111100100101 << shift
    return (ver << 12) | rem


def version_places(n):
    """where the eighteen version bits go in a symbol of side n, the lowest bit first, both copies: the block of three
    rows and six columns above the lower left finder, filled column by column downward; and the block of six rows and
    three columns left of the upper right finder, filled row by row rightward"""
    low = [(n - 11 + k, col) for col in range(6) for k in range(3)]
    high = [(row, n - 11 + k) for row in range(6) for k in range(3)]
    return low, high


def frame(ver):
    n = side(ver)
    grid = [[0] * n for _ in range(n)]
    fixed = [[False] * n for _ in range(n)]

    def put(r, c, v):
        if 0 <= r < n and 0 <= c < n:
            grid[r][c] = v
            fixed[r][c] = True
    for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):   # the three finders, each with its light line
        for r in range(-1, 8):
            for c in range(-1, 8):
                inside = 0 <= r < 7 and 0 <= c < 7
                put(r0 + r, c0 + c, int(FINDER[r][c]) if inside else 0)
    for r0 in ALIGN_AT[ver]:                           # the alignment patterns, by their middles: every crossing of
        for c0 in ALIGN_AT[ver]:                       # the version's rows and columns that no finder stands on
            if fixed[r0][c0]:
                continue
            for r in range(5):
                for c in range(5):
                    put(r0 - 2 + r, c0 - 2 + c, int(ALIGN[r][c]))
    for i in range(8, n - 8):                          # the timing lines, between the finders
        put(6, i, 1 - i % 2)
        put(i, 6, 1 - i % 2)
    for r, c in FMT_A + fmt_b(n):                      # the format's places
        put(r, c, 0)
    put(n - 8, 8, 1)                                   # the dark module
    if ver >= 7:                                       # the version's places
        low, high = version_places(n)
        for r, c in low + high:
            put(r, c, 0)
    return grid, fixed


def data_path(fixed):
    """the places data takes, in order: pairs of columns from the right, the first pair read upward, the next downward,
    the right module of a pair before the left; column 6 belongs to no pair"""
    n = len(fixed)
    cols = [c for c in range(n - 1, -1, -1) if c != 6]
    out, upward = [], True
    for k in range(0, len(cols), 2):
        pair = cols[k:k + 2]
        rows = range(n - 1, -1, -1) if upward else range(n)
        out += [(r, c) for r in rows for c in pair if not fixed[r][c]]
        upward = not upward
    return out


def score(grid):
    n = len(grid)
    rows = ["".join(map(str, r)) for r in grid]
    lines = rows + ["".join(str(grid[r][c]) for r in range(n)) for c in range(n)]
    s = 0
    for ln in lines:
        for _, run_ in itertools.groupby(ln):
            k = len(list(run_))
            if k >= 5:
                s += k - 2
        for pat in ("10111010000", "00001011101"):
            s += 40 * sum(1 for i in range(n - 10) if ln.startswith(pat, i))
    for r in range(n - 1):
        for c in range(n - 1):
            if grid[r][c] == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                s += 3
    dark = sum(map(sum, grid))
    s += 10 * (abs(dark * 20 - n * n * 10) // (n * n))
    return s


def symbol(text):
    words = codewords(text)
    if words is None:
        return None
    ver = version_for(len(text))
    n = side(ver)
    stream = "".join(format(w, "08b") for w in words)
    low, high = version_places(n)
    vb = version_bits(ver)
    best = None
    for m in range(8):
        grid, fixed = frame(ver)
        for (r, c), bit in zip(data_path(fixed), stream):   # the places past the stream stay light
            grid[r][c] = int(bit)
        for r in range(n):
            for c in range(n):
                if not fixed[r][c] and MASKS[m](r, c):
                    grid[r][c] ^= 1
        fb = format_bits(m)
        for (r, c), b in list(zip(FMT_A, fb)) + list(zip(fmt_b(n), fb)):
            grid[r][c] = int(b)
        if ver >= 7:
            for i in range(18):
                for r, c in (low[i], high[i]):
                    grid[r][c] = (vb >> i) & 1
        sc = score(grid)
        if best is None or sc < best[0]:
            best = (sc, m, grid)
    return {"version": ver, "mask": best[1], "rows": ["".join(map(str, r)) for r in best[2]]}


def read_back(s):
    """a symbol read as a reader would, by its side alone: (the text, both copies of the format name the mask and the
    mode is byte and the dark module is dark, both copies of the version word are the standard's (true below version
    7), every block's syndromes are zero)"""
    grid = [[int(ch) for ch in row] for row in s["rows"]]
    n = len(grid)
    ver = (n - 17) // 4
    f1 = "".join(str(grid[r][c]) for r, c in FMT_A)
    f2 = "".join(str(grid[r][c]) for r, c in fmt_b(n))
    _, fixed = frame(ver)
    bits = "".join(str(grid[r][c] ^ (1 if MASKS[s["mask"]](r, c) else 0)) for r, c in data_path(fixed))
    stream = [int(bits[i:i + 8], 2) for i in range(0, TOTAL[ver] * 8, 8)]
    sizes = block_sizes(ver)
    parts, at = [[] for _ in sizes], 0
    for i in range(max(nd for _, nd in sizes)):        # the data codewords, dealt back to their blocks
        for k, (_, nd) in enumerate(sizes):
            if i < nd:
                parts[k].append(stream[at])
                at += 1
    for i in range(sizes[0][0]):                       # and the correction codewords
        for k in range(len(sizes)):
            parts[k].append(stream[at])
            at += 1
    clean = all(not any(poly_at(p, EXP[j]) for j in range(necc)) for p, (necc, _) in zip(parts, sizes))
    data = "".join(format(w, "08b") for p, (_, nd) in zip(parts, sizes) for w in p[:nd])
    nbits = 16 if ver >= 10 else 8
    count = int(data[4:4 + nbits], 2)
    start = 4 + nbits
    text = bytes(int(data[start + 8 * i:start + 8 * i + 8], 2) for i in range(count)).decode("ascii", "replace")
    fmt = f1 == f2 == FORMAT_M[s["mask"]] and data[:4] == "0100" and grid[n - 8][8] == 1
    vok = True
    if ver >= 7:
        low, high = version_places(n)
        vok = all(sum(grid[r][c] << i for i, (r, c) in enumerate(places)) == VERSION_WORDS[ver] for places in (low, high))
    return text, fmt, vok, clean


def page(expr, texts=None):
    """what node says qr.js gives: the file alone, by its module.exports"""
    node = shutil.which("node")
    if not node:
        return None
    src = "const q = require(process.argv[1]); process.stdout.write(JSON.stringify(" + expr + "));"
    out = subprocess.run([node, "-e", src, QRJS, json.dumps(INPUTS if texts is None else texts)], capture_output=True, text=True, timeout=60)
    return json.loads(out.stdout) if out.returncode == 0 and out.stdout else None


def qr1():
    """the second encoder's own parts hold what the standard gives"""
    fmt = [format_bits(m) for m in range(8)]
    cw = codewords(INPUTS[0])
    synd = [poly_at(cw, EXP[i]) for i in range(26)]
    grid, fixed = frame(3)
    free = sum(1 for r in range(29) for c in range(29) if not fixed[r][c])
    head = cw[:3] == [0x41, 0xB6, 0x46]   # 0100 00011011 01100100 ...: byte mode, 27, then "d" (0x64)
    ok = fmt == FORMAT_M and len(cw) == 70 and not any(synd) and free == 70 * 8 + 7 and head
    report("QR1", ok, f"the eight format words as the standard's table {fmt == FORMAT_M}; 70 codewords {len(cw) == 70}, their 26 syndromes all zero {not any(synd)}; "
           f"the places left for data {free} (567 = 70 codewords and 7 over); the first three codewords {[hex(x) for x in cw[:3]]} {head}")


def qr2():
    """the second encoder's symbol reads back: the format, and the text out of the modules"""
    out = []
    for text in INPUTS:
        s = symbol(text)
        back, fmt, _, clean = read_back(s)
        out.append(s["version"] == 3 and len(s["rows"]) == 29 and fmt and clean and back == text)
    report("QR2", all(out), f"for each of {len(INPUTS)} texts: version 3, both copies of the format name the mask chosen, the mode is byte, and the text read out of the modules is the text given: {out}")


def qr3():
    """the page's codewords are the second encoder's"""
    got = page("JSON.parse(process.argv[2]).map(t => q.codewords(t))")
    if got is None:
        report("QR3", False, "node did not run qr.js (node missing, or the file failed)")
        return
    same = [g == codewords(t) for g, t in zip(got, INPUTS)]
    bad = page("[q.matrix(''), q.matrix('x'.repeat(214)), q.matrix('caf\\u00e9'), q.svg('', 'a')]")
    report("QR3", all(same) and len(got) == len(INPUTS) and bad == [None, None, None, ""],
           f"the 70 codewords the same for each text: {same}; nothing made for an empty text, one of 214 bytes, or one outside printable ASCII: {bad}")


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
        diff = sum(1 for a, b in zip("".join(m["rows"]), "".join(mine["rows"])) if a != b) if len(m["rows"]) == 29 else -1
        dark = sum(row.count("1") for row in m["rows"])
        drawn = svg.count("h1v1h-1z")
        first = next((f"M{c + 4} {r + 4}h1v1h-1z" for r in range(29) for c in range(29) if m["rows"][r][c] == "1"), "")
        pic = (drawn == dark and first in svg and 'viewBox="0 0 37 37"' in svg and 'role="img"' in svg
               and 'aria-label="a &lt;b&gt; &quot;c&quot;"' in svg and "<b>" not in svg)
        out.append((m["size"] == 29 and m["mask"] == mine["mask"] and diff == 0, pic, m["mask"], mine["mask"], diff))
    ok = len(out) == len(INPUTS) and all(a and b for a, b, *_ in out)
    report("QR4", ok, "; ".join(f"text {i + 1}: the same 841 modules {a} (differing {d}; mask {pm} here, {mm} in the second encoder), the picture draws each dark module once inside four light ones, labelled and escaped {b}"
                                for i, (a, b, pm, mm, d) in enumerate(out)))


def qr5():
    """the second encoder's tables agree with one another, version by version, and its version words are the standard's"""
    out = []
    for ver in range(1, 11):
        sizes = block_sizes(ver)
        whole = sum(e + d for e, d in sizes) == TOTAL[ver]
        nbits = 16 if ver >= 10 else 8
        holds = (sum(d for _, d in sizes) * 8 - 4 - nbits) // 8 == HOLDS[ver]
        _, fixed = frame(ver)
        n = side(ver)
        free = sum(1 for r in range(n) for c in range(n) if not fixed[r][c])
        out.append((ver, whole, holds, free == TOTAL[ver] * 8 + LEFT_OVER[ver], free))
    words = {v: version_bits(v) for v in range(7, 11)}
    ok = all(a and b and c for _, a, b, c, _ in out) and words == VERSION_WORDS
    report("QR5", ok, "; ".join(f"version {v}: its blocks make its codewords {a}, the bytes it holds as the standard's line {b}, the places left for data {n} are its codewords and the bits over {c}"
                                for v, a, b, c, n in out) +
           f"; the version words of 7 to 10 {[hex(words[v]) for v in sorted(words)]} as the standard prints them {words == VERSION_WORDS}")


def qr6():
    """the second encoder takes the version the standard's table gives at each step, makes nothing past version 10,
    and its symbols read back: the keyed link and every step"""
    took = [version_for(len(t)) for t in STEPS]
    none = codewords(STEPS[-1]) is None and symbol(STEPS[-1]) is None
    out = []
    for text in [KEYED] + STEPS[:-1]:
        s = symbol(text)
        back, fmt, vok, clean = read_back(s)
        out.append((len(text), s["version"], len(s["rows"]) == side(s["version"]) and fmt and vok and clean and back == text))
    keyed = len(KEYED) == 139 and out[0][1] == 8 and len(codewords(KEYED)) == 242
    ok = took == WANT and none and keyed and all(c for _, _, c in out)
    report("QR6", ok, f"the versions taken for {LENGTHS} bytes: {took} (expected {WANT}); nothing made for 214 bytes {none}; the keyed link of {len(KEYED)} bytes is version {out[0][1]} with 242 codewords {keyed}; "
           "read back (the format, the version word in both places from version 7, every block's syndromes zero, the text): " +
           ", ".join(f"{n} bytes version {v} {c}" for n, v, c in out))


def qr7():
    """the page takes the same versions and makes the same codewords, and its version words are the standard's"""
    texts = [KEYED] + STEPS
    got = page("(T => ({ c: T.map(t => q.codewords(t)), v: T.map(t => { const m = q.matrix(t); return m ? [m.version, m.size] : null; }), "
               "s: q.svg(T[T.length - 1], 'a'), most: q.most, w: [7, 8, 9, 10].map(v => q.versionBits(v)) }))(JSON.parse(process.argv[2]))", texts)
    if got is None:
        report("QR7", False, "node did not run qr.js (node missing, or the file failed)")
        return
    want = [8] + WANT
    same = [g == codewords(t) for g, t in zip(got["c"], texts)]
    vers = [g == (None if w is None else [w, side(w)]) for g, w in zip(got["v"], want)]
    words = got["w"] == [VERSION_WORDS[v] for v in (7, 8, 9, 10)]
    ok = (len(got["c"]) == len(texts) and all(same) and len(got["v"]) == len(texts) and all(vers)
          and got["s"] == "" and got["most"] == 213 and words)
    report("QR7", ok, f"the keyed link and the texts of {LENGTHS} bytes: the same codewords {same}; the version and the side as expected {vers} (the page's: {got['v']}); "
           f"no picture for 214 bytes {got['s'] == ''}; the most it says it holds {got['most']} (213); its version words of 7 to 10 {[hex(x) for x in got['w']]} {words}")


def qr8():
    """the page's symbol is the second encoder's, module for module, in every version the steps take, and its picture
    is the symbol's size with four light modules around it"""
    texts = [KEYED] + STEPS[:-1]
    got = page("JSON.parse(process.argv[2]).map(t => ({ m: q.matrix(t), s: q.svg(t, 'a') }))", texts)
    if got is None:
        report("QR8", False, "node did not run qr.js (node missing, or the file failed)")
        return
    out = []
    for g, text in zip(got, texts):
        mine = symbol(text)
        m, svg = g["m"], g["s"]
        n = side(mine["version"])
        if m is None or len(m["rows"]) != n:
            out.append((len(text), mine["version"], False, False, -1, mine["mask"], -1))
            continue
        diff = sum(1 for a, b in zip("".join(m["rows"]), "".join(mine["rows"])) if a != b)
        dark = sum(row.count("1") for row in m["rows"])
        pic = svg.count("h1v1h-1z") == dark and f'viewBox="0 0 {n + 8} {n + 8}"' in svg and f'<rect width="{n + 8}" height="{n + 8}"' in svg
        out.append((len(text), mine["version"], m["size"] == n and m["version"] == mine["version"] and m["mask"] == mine["mask"] and diff == 0, pic, m["mask"], mine["mask"], diff))
    ok = len(out) == len(texts) and all(a and b for _, _, a, b, *_ in out)
    report("QR8", ok, "; ".join(f"{nb} bytes, version {v}: the same modules {a} (differing {d}; mask {pm} here, {mm} in the second encoder), the picture its size {b}"
                                for nb, v, a, b, pm, mm, d in out))


def qr9():
    """section 142 (round P145): an owner's address link, 59 bytes, is version 4 at level M in both encoders, module for
    module, and reads back; the picture stays off (DNQR.ON). Written, not run"""
    text = "deepnile://credits/" + "0123456789abcdef" * 2 + "01234567"
    got = page("JSON.parse(process.argv[2]).map(t => ({ m: q.matrix(t), on: q.ON }))", [text])
    if got is None:
        report("QR9", False, "node did not run qr.js (node missing, or the file failed)")
        return
    mine = symbol(text)
    m = got[0]["m"]
    same = m is not None and m["version"] == mine["version"] and m["mask"] == mine["mask"] and m["rows"] == mine["rows"]
    back, fmt, vok, clean = read_back(mine)
    ok = len(text) == 59 and mine["version"] == 4 and same and m["size"] == 33 and back == text and fmt and vok and clean and got[0]["on"] is False
    report("QR9", ok, f"{len(text)} bytes: version {mine['version']} (33 by 33: {m is not None and m['size'] == 33}); the page's symbol is the second encoder's {same}; read back whole {back == text}; "
           f"the picture's one constant is off {got[0]['on'] is False} (142.3)")


TESTS = {"QR1": qr1, "QR2": qr2, "QR3": qr3, "QR4": qr4, "QR5": qr5, "QR6": qr6, "QR7": qr7, "QR8": qr8, "QR9": qr9}

if __name__ == "__main__":
    sys.exit(run(TESTS, sys.argv))
