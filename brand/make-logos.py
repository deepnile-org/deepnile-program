#!/usr/bin/env python3
"""DeepNile brand marks, generated from one source.

    python brand/make-logos.py          writes every SVG and preview.html beside this script
    python brand/make-logos.py --png    also renders the PNG exports into brand/png/ (needs Microsoft Edge)

Approved by the founder on 17 Nov 2026. Do not change the mark's drawing: it is kept exactly as approved,
including the light cuts where one link passes under another (they read as shine on metal).

The mark: a closed chain of four links. Every link holds its two neighbours and the chain only holds while all
four are there: devices passing the work from one to the next.
The name: drawn as outlines (no font, so no licence and no missing font), weight 10, flat ends; the dot of the
i carries the brand colour.
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

C = {
    "lapis": "#2340B0",        # the brand colour: the mark, the i's dot, the app icon
    "lapis_light": "#7F96FF",  # the brand colour on dark grounds
    "ink": "#15181D",          # the name on light grounds
    "night": "#0E1116",        # the dark ground
    "white": "#FFFFFF",
}

# ---------------------------------------------------------------- the mark (approved drawing, do not change)

LINKS = dict(n=4, Rc=26, L=28, r=14)  # four links on a circle, each along the tangent
STROKE, GAP = 9, 3.5                  # link stroke and the gap around a link passing over another
CUT = 1.7                             # each cut is clipped to a circle of CUT x stroke around its crossing
SAMPLES = 240                         # points per link outline used to find the crossings


def stadium_pts(cx, cy, L, r, ang, n=SAMPLES):
    """Points around a link (a stadium): semicircle centres L apart along angle ang, radius r."""
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -uy, ux
    a = (cx - ux * L / 2, cy - uy * L / 2)
    b = (cx + ux * L / 2, cy + uy * L / 2)
    per = 2 * L + 2 * math.pi * r
    pts = []
    for i in range(n):
        s = per * i / n
        if s < L:
            pts.append((a[0] + ux * s + vx * r, a[1] + uy * s + vy * r))
        elif s < L + math.pi * r:
            t = (s - L) / r
            ca = ang + math.pi / 2 - t
            pts.append((b[0] + r * math.cos(ca), b[1] + r * math.sin(ca)))
        elif s < 2 * L + math.pi * r:
            s2 = s - L - math.pi * r
            pts.append((b[0] - ux * s2 - vx * r, b[1] - uy * s2 - vy * r))
        else:
            t = (s - 2 * L - math.pi * r) / r
            ca = ang - math.pi / 2 - t
            pts.append((a[0] + r * math.cos(ca), a[1] + r * math.sin(ca)))
    return pts


def stadium_path(cx, cy, L, r, ang):
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -uy, ux
    a = (cx - ux * L / 2, cy - uy * L / 2)
    b = (cx + ux * L / 2, cy + uy * L / 2)
    p1 = (a[0] + vx * r, a[1] + vy * r)
    p2 = (b[0] + vx * r, b[1] + vy * r)
    p3 = (b[0] - vx * r, b[1] - vy * r)
    p4 = (a[0] - vx * r, a[1] - vy * r)
    f = lambda p: f"{p[0]:.3f} {p[1]:.3f}"
    return f"M{f(p1)} L{f(p2)} A{r:.3f} {r:.3f} 0 0 0 {f(p3)} L{f(p4)} A{r:.3f} {r:.3f} 0 0 0 {f(p1)} Z"


def seg_x(p, q, r_, s):
    d1 = (q[0] - p[0], q[1] - p[1])
    d2 = (s[0] - r_[0], s[1] - r_[1])
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-12:
        return None
    t = ((r_[0] - p[0]) * d2[1] - (r_[1] - p[1]) * d2[0]) / den
    u = ((r_[0] - p[0]) * d1[1] - (r_[1] - p[1]) * d1[0]) / den
    if 0 <= t <= 1 and 0 <= u <= 1:
        return (p[0] + t * d1[0], p[1] + t * d1[1])
    return None


def crossings(A, B):
    out = []
    for i in range(len(A)):
        p, q = A[i], A[(i + 1) % len(A)]
        for j in range(len(B)):
            x = seg_x(p, q, B[j], B[(j + 1) % len(B)])
            if x and all(math.dist(x, o) > 2 for o in out):
                out.append(x)
    return out


def chain_links():
    n, Rc, L, r = LINKS["n"], LINKS["Rc"], LINKS["L"], LINKS["r"]
    out = []
    for k in range(n):
        a = math.radians(-90 + 360 * k / n)
        out.append((Rc * math.cos(a), Rc * math.sin(a), L, r, a + math.pi / 2))
    return out


def mark(c, uid, box=128, pad=6):
    """The mark in a box x box square (its bounds fill box - 2*pad), colour c. uid keeps mask ids unique."""
    links = chain_links()
    W, G = STROKE, GAP
    allp = [p for lk in links for p in stadium_pts(*lk)]
    x0, x1 = min(p[0] for p in allp) - W / 2, max(p[0] for p in allp) + W / 2
    y0, y1 = min(p[1] for p in allp) - W / 2, max(p[1] for p in allp) + W / 2
    s = (box - 2 * pad) / max(x1 - x0, y1 - y0)
    ox, oy = box / 2 - (x0 + x1) / 2 * s, box / 2 - (y0 + y1) / 2 * s
    m = [(cx * s + ox, cy * s + oy, L * s, r * s, a) for cx, cy, L, r, a in links]
    pts_m = [stadium_pts(*lk) for lk in m]
    ds = sorted(math.dist(x, (box / 2, box / 2)) for x in crossings(pts_m[0], pts_m[1]))
    ref = (ds[0] + ds[-1]) / 2 if ds else 0
    n = len(m)

    def over(i, j, x):  # at each pair of neighbours the clockwise-first link is on top on the inner side
        first, second = (i, j) if (j - i) % n == 1 else (j, i)
        return first if math.dist(x, (box / 2, box / 2)) < ref else second

    W, G = W * s, G * s
    cuts = {i: [] for i in range(n)}
    for i in range(n):
        for j in range(i + 1, n):
            for x in crossings(pts_m[i], pts_m[j]):
                top = over(i, j, x)
                cuts[j if top == i else i].append((top, x))
    defs, body = [], []
    for i, lk in enumerate(m):
        holes = []
        for k, (top, x) in enumerate(cuts[i]):
            cid = f"{uid}-c{i}-{k}"
            defs.append(f'<clipPath id="{cid}"><circle cx="{x[0]:.3f}" cy="{x[1]:.3f}" r="{W * CUT:.3f}"/></clipPath>')
            holes.append(f'<g clip-path="url(#{cid})"><path d="{stadium_path(*m[top])}" fill="none" stroke="#000000" stroke-width="{W + 2 * G:.3f}"/></g>')
        defs.append(f'<mask id="{uid}-m{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="{box}" height="{box}">'
                    f'<rect width="{box}" height="{box}" fill="#FFFFFF"/>{"".join(holes)}</mask>')
        body.append(f'<path d="{stadium_path(*lk)}" fill="none" stroke="{c}" stroke-width="{W:.3f}" mask="url(#{uid}-m{i})"/>')
    return "<defs>" + "".join(defs) + "</defs>" + "".join(body)


# ---------------------------------------------------------------- the name

def stroke(d, c, w, cap="butt", join="miter"):
    return f'<path d="{d}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linecap="{cap}" stroke-linejoin="{join}"/>'


def n_shape(c, s, wdt, top=40, bot=100):
    t = s * 1.2
    for _ in range(20):  # the diagonal's thickness across the stroke equals s
        t = s * math.hypot(wdt - t, bot - top) / (bot - top)
    return (f'<rect x="0" y="{top}" width="{s}" height="{bot - top}" fill="{c}"/>'
            f'<rect x="{wdt - s}" y="{top}" width="{s}" height="{bot - top}" fill="{c}"/>'
            f'<path d="M0 {top} L{t:.2f} {top} L{wdt} {bot} L{wdt - t:.2f} {bot} Z" fill="{c}"/>')


def glyphs(c, dot, s=10):
    """Cap height 40..100, x-height 60, descender 120. Returns {char: (svg, width, left side, right side)}."""
    h = s / 2
    r = 20.5 - h
    cx, cy = 20.5, 80
    ex, ey = cx + r * math.cos(math.radians(40)), cy + r * math.sin(math.radians(40))
    rd = 30 - h
    circle = f"M{cx - r:.2f} {cy} A{r:.2f} {r:.2f} 0 1 1 {cx + r:.2f} {cy} A{r:.2f} {r:.2f} 0 1 1 {cx - r:.2f} {cy}"
    return {
        "D": (stroke(f"M{h} 40 V100", c, s) + stroke(f"M{h} {40 + h} H18 A{rd} {rd} 0 0 1 18 {100 - h} H{h}", c, s), 18 + rd + h, "S", "R"),
        "e": (stroke(f"M{cx - r:.2f} {cy} H{cx + r:.2f} A{r:.2f} {r:.2f} 0 1 0 {ex:.2f} {ey:.2f}", c, s), 41, "R", "R"),
        "p": (stroke(f"M{h} 60 V120", c, s) + stroke(circle, c, s, join="round"), 41, "S", "R"),
        "N": (n_shape(c, s, 44), 44, "S", "S"),
        "i": (stroke(f"M{h} 60 V100", c, s) + f'<circle cx="{h}" cy="46.5" r="{max(4.5, s * 0.62):.2f}" fill="{dot}"/>', s, "S", "S"),
        "l": (stroke(f"M{h} 40 V100", c, s), s, "S", "S"),
    }


def suffix_glyphs(c, s=10):
    """The letters of the sites' suffixes, drawn on the same grid and weight as the name."""
    h = s / 2
    r = 20.5 - h
    cx, cy = 20.5, 80
    a40 = math.radians(40)
    cxa, cya, cyb = cx + r * math.cos(a40), cy - r * math.sin(a40), cy + r * math.sin(a40)
    circle = f"M{cx - r:.2f} {cy} A{r:.2f} {r:.2f} 0 1 1 {cx + r:.2f} {cy} A{r:.2f} {r:.2f} 0 1 1 {cx - r:.2f} {cy}"
    ra = 12
    ya = 64.5 + ra  # arch tops line up with the bowls' tops
    dot = 6.2
    return {
        ".": (f'<circle cx="{dot}" cy="{100 - dot}" r="{dot}" fill="{c}"/>', 2 * dot, "D", "D"),
        "c": (stroke(f"M{cxa:.2f} {cya:.2f} A{r:.2f} {r:.2f} 0 1 0 {cxa:.2f} {cyb:.2f}", c, s), 36, "R", "O"),
        "o": (stroke(circle, c, s, join="round"), 41, "R", "R"),
        "m": (stroke(f"M{h} 60 V100", c, s) + stroke(f"M{h} {ya} A{ra} {ra} 0 0 1 {h + 2 * ra} {ya} V100", c, s)
              + stroke(f"M{h + 2 * ra} {ya} A{ra} {ra} 0 0 1 {h + 4 * ra} {ya} V100", c, s), 4 * ra + s, "S", "S"),
        "n": (stroke(f"M{h} 60 V100", c, s) + stroke(f"M{h} {cy} A{r:.2f} {r:.2f} 0 0 1 {cx + r:.2f} {cy} V100", c, s), 41, "S", "S"),
        "r": (stroke(f"M{h} 60 V100", c, s) + stroke(f"M{h} {cy} A{r:.2f} {r:.2f} 0 0 1 {cx:.2f} {cy - r:.2f} H24", c, s), 24, "S", "O"),
        "g": (stroke(circle, c, s, join="round") + stroke(f"M{cx + r:.2f} 60 V103 A12 12 0 0 1 {cx + r - 12:.2f} 115 H12", c, s), 41, "R", "S"),
        "t": (stroke("M11 46 V100", c, s) + stroke("M0 65 H26", c, s), 26, "O", "O"),
    }


def gap(a, b, ch):
    if "D" in (a, b):
        return 6
    if "O" in (a, b):
        return 7
    g = {("R", "R"): 6.5, ("R", "S"): 9, ("S", "R"): 9, ("S", "S"): 11}[(a, b)]
    return g + (3 if ch == "N" else 0)


def name(c, dot, left=0.0, suffix="", suffix_c=None):
    """The name, and optionally a site's suffix (".com") in suffix_c right after it."""
    gl = glyphs(c, dot)
    sc = suffix_c or c
    sg = {**glyphs(sc, sc), **suffix_glyphs(sc)}  # the suffix's letters all take the suffix colour
    out, x, prev = [], left, None
    for k, ch in enumerate("DeepNile" + suffix):
        body, w, ls, rs = (gl if k < len("DeepNile") else sg)[ch]
        if prev is not None:
            x += gap(prev, ls, ch)
        out.append(f'<g transform="translate({x:.2f} 0)">{body}</g>')
        x += w
        prev = rs
    return "".join(out), x


# ---------------------------------------------------------------- compositions

def svg(view, body, title="DeepNile"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" role="img" aria-label="{title}">'
            f'<title>{title}</title>{body}</svg>\n')


def logo(mark_c, name_c, dot_c, uid, suffix="", suffix_c=None):
    """Mark beside the name (and a site's suffix). The mark runs from 8 units above the caps to 8 below the baseline."""
    mk, cy = 0.66, 70
    mh = 128 * mk
    g = f'<g transform="translate({-6 * mk:.2f} {cy - mh / 2:.2f}) scale({mk})">{mark(mark_c, uid)}</g>'
    text, right = name(name_c, dot_c, mh - 12 * mk + 24, suffix, suffix_c)
    top = cy - mh / 2 + 6 * mk - 1
    return svg(f"-1 {top:.1f} {right + 2:.1f} {124 - top:.1f}", g + text)


def stacked(mark_c, name_c, dot_c, uid):
    """Mark above the name, centred."""
    text, width = name(name_c, dot_c, 0)
    ms = 90 / 116
    top = 40 - 24 - 90
    g = f'<g transform="translate({width / 2 - 64 * ms:.2f} {top - 6 * ms:.2f}) scale({ms:.4f})">{mark(mark_c, uid)}</g>'
    return svg(f"-1 {top - 1:.1f} {width + 2:.1f} {124 - top + 1:.1f}", g + text)


def tile(size, radius, ground, mark_c, uid, share):
    """A square tile with the mark centred, the mark's bounds `share` of the tile."""
    s = share * size / 116
    g = f'<g transform="translate({size / 2 - 64 * s:.3f} {size / 2 - 64 * s:.3f}) scale({s:.5f})">{mark(mark_c, uid)}</g>'
    return svg(f"0 0 {size} {size}", f'<rect width="{size}" height="{size}" rx="{radius}" fill="{ground}"/>' + g)


FILES = {
    "deepnile-mark.svg": lambda: svg("0 0 128 128", mark(C["lapis"], "dn")),
    "deepnile-mark-light.svg": lambda: svg("0 0 128 128", mark(C["lapis_light"], "dn")),
    "deepnile-mark-white.svg": lambda: svg("0 0 128 128", mark(C["white"], "dn")),
    "deepnile-mark-black.svg": lambda: svg("0 0 128 128", mark(C["ink"], "dn")),
    "deepnile-logo.svg": lambda: logo(C["lapis"], C["ink"], C["lapis"], "dn"),
    "deepnile-logo-dark.svg": lambda: logo(C["lapis_light"], C["white"], C["lapis_light"], "dn"),
    "deepnile-logo-white.svg": lambda: logo(C["white"], C["white"], C["white"], "dn"),
    "deepnile-logo-black.svg": lambda: logo(C["ink"], C["ink"], C["ink"], "dn"),
    "deepnile-logo-stacked.svg": lambda: stacked(C["lapis"], C["ink"], C["lapis"], "dn"),
    "deepnile-logo-stacked-dark.svg": lambda: stacked(C["lapis_light"], C["white"], C["lapis_light"], "dn"),
    "deepnile-app-icon.svg": lambda: tile(1024, 230, C["lapis"], C["white"], "dn", 0.62),
    "deepnile-app-icon-dark.svg": lambda: tile(1024, 230, C["night"], C["lapis_light"], "dn", 0.62),
    # the same tile with no corner radius (the founder, 26 Nov): for places that round or mask the corners themselves
    "deepnile-app-icon-square.svg": lambda: tile(1024, 0, C["lapis"], C["white"], "dn", 0.62),
    "favicon.svg": lambda: tile(64, 14, C["lapis"], C["white"], "dn", 0.74),
}
# The three sites: the same logo; only the suffix, in the brand colour, tells them apart.
for _site in ("com", "org", "net"):
    FILES[f"deepnile-{_site}.svg"] = (lambda s=_site: logo(C["lapis"], C["ink"], C["lapis"], "dn", "." + s, C["lapis"]))
    FILES[f"deepnile-{_site}-dark.svg"] = (lambda s=_site: logo(C["lapis_light"], C["white"], C["lapis_light"], "dn", "." + s, C["lapis_light"]))

# PNG exports: (file, source svg, width, height)
PNGS = [
    ("app-icon-square-2048.png", "deepnile-app-icon-square.svg", 2048, 2048),
    ("app-icon-1024.png", "deepnile-app-icon.svg", 1024, 1024),
    ("app-icon-512.png", "deepnile-app-icon.svg", 512, 512),
    ("app-icon-192.png", "deepnile-app-icon.svg", 192, 192),
    ("apple-touch-icon-180.png", "deepnile-app-icon.svg", 180, 180),
    ("favicon-48.png", "favicon.svg", 48, 48),
    ("favicon-32.png", "favicon.svg", 32, 32),
    ("favicon-16.png", "favicon.svg", 16, 16),
    ("deepnile-logo-1200.png", "deepnile-logo.svg", 1200, 0),
    ("deepnile-logo-dark-1200.png", "deepnile-logo-dark.svg", 1200, 0),
    ("deepnile-mark-512.png", "deepnile-mark.svg", 512, 512),
] + [(f"deepnile-{s}{d}-1200.png", f"deepnile-{s}{d}.svg", 1200, 0) for s in ("com", "org", "net") for d in ("", "-dark")]


def edge():
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", shutil.which("msedge") or ""):
        if p and os.path.exists(p):
            return p
    raise SystemExit("Microsoft Edge not found: PNG export needs it")


def viewbox(path):
    with open(path, encoding="utf-8") as f:
        t = f.read()
    v = t.split('viewBox="', 1)[1].split('"', 1)[0].split()
    return float(v[2]), float(v[3])


def render_pngs():
    out = os.path.join(HERE, "png")
    os.makedirs(out, exist_ok=True)
    exe = edge()
    tmp = tempfile.mkdtemp(prefix="dn-png-")
    try:
        for name_, src, w, h in PNGS:
            if not h:
                vw, vh = viewbox(os.path.join(HERE, src))
                h = round(w * vh / vw)
            page = os.path.join(tmp, "p.html")
            uri = "file:///" + os.path.join(HERE, src).replace("\\", "/")
            with open(page, "w", encoding="utf-8") as f:
                f.write(f'<!doctype html><html><body style="margin:0;background:transparent">'
                        f'<img src="{uri}" width="{w}" height="{h}" style="display:block"></body></html>')
            dest = os.path.join(out, name_)
            subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--default-background-color=00000000",
                            f"--screenshot={dest}", f"--window-size={w},{h}", "file:///" + page.replace("\\", "/")],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            print("png", name_)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    for name_, make in FILES.items():
        text = make()
        with open(os.path.join(HERE, name_), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(name_, len(text), "bytes")
    if "--png" in sys.argv:
        render_pngs()


if __name__ == "__main__":
    main()
