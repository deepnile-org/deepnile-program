#!/usr/bin/env python3
"""The kit's suite: KT1 to KT14 (docs/program-kit-spec.md 6).

    python tools/app/test/test_kit.py            every test; exit 0 only when all pass
    python tools/app/test/test_kit.py KT1 KT6    only those

It needs Python and Playwright's own Chromium, both already on the lab's PC (nothing is downloaded). The browser
starts with the graphics card off, and the kit is served from 127.0.0.1 on a port the system picks.
"""
import base64
import functools
import hashlib
import http.server
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.abspath(os.path.join(HERE, "..", "ui", "kit"))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
BRAND = os.path.join(ROOT, "brand")
TOKENS = json.load(io.open(os.path.join(KIT, "tokens.json"), encoding="utf-8"))
WIDTHS = (360, 760, 1280)
NAMED = ("aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood "
         "cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray "
         "darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen "
         "darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue "
         "firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew "
         "hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan "
         "lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray "
         "lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue "
         "mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred "
         "midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid "
         "palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple "
         "rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue "
         "slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white "
         "whitesmoke yellow yellowgreen").split()

results = []
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def report(name, ok, detail):
    results.append((name, ok))
    print(f"{name} {'PASS' if ok else 'FAIL'}: {detail}")
    sys.stdout.flush()


# ---------------------------------------------------------------- colour arithmetic (WCAG 2.2)

def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lum(rgb):
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


FLOOR = {"text": 4.5, "large": 3.0, "shape": 3.0}


# ---------------------------------------------------------------- the browser

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=KIT))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/gallery.html"


class Browser:
    def __init__(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        self.b = self.pw.chromium.launch(args=["--disable-gpu"])
        self.srv, self.url = serve()

    def page(self, width=1280, reduced="no-preference", scheme="light"):
        ctx = self.b.new_context(viewport={"width": width, "height": 900}, reduced_motion=reduced, color_scheme=scheme)
        p = ctx.new_page()
        p.errors = []
        p.on("pageerror", lambda e: p.errors.append(str(e)))
        p.on("console", lambda m: p.errors.append(m.text) if m.type == "error" else None)
        p.goto(self.url)
        p.wait_for_function("window.DN && document.fonts && document.fonts.status === 'loaded'")
        p.evaluate("document.fonts.ready")
        p.wait_for_timeout(150)
        return p

    def setup(self, p, lang="en", theme="light"):
        p.evaluate(f"galleryLang('{lang}'); galleryTheme('{theme}')")
        p.evaluate("document.fonts.ready")
        # a change of theme fades colours for 200 ms: wait until every such transition has ended
        p.evaluate("Promise.all(document.getAnimations().filter(a => a instanceof CSSTransition).map(a => a.finished.catch(() => 0)))")
        p.wait_for_timeout(60)

    def close(self):
        self.b.close()
        self.pw.stop()
        self.srv.shutdown()


JS_COLOUR = r"""
var PAINT = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
function parseColour(s){
  /* any colour the browser computes (rgb, color(srgb), oklab, ...) through one pixel, so no format is skipped */
  PAINT.clearRect(0, 0, 1, 1); PAINT.fillStyle = "rgba(0,0,0,0)"; PAINT.fillStyle = s; PAINT.fillRect(0, 0, 1, 1);
  var d = PAINT.getImageData(0, 0, 1, 1).data;
  return [d[0], d[1], d[2], d[3] / 255];
}
function over(top, under){ var a = top[3]; return [top[0]*a + under[0]*(1-a), top[1]*a + under[1]*(1-a), top[2]*a + under[2]*(1-a), 1]; }
function groundOf(el){
  var stack = [];
  for (var e = el; e && e.nodeType === 1; e = e.parentElement) {
    var c = parseColour(getComputedStyle(e).backgroundColor); if (c && c[3] > 0) stack.push(c);
  }
  var g = parseColour(getComputedStyle(document.body).backgroundColor) || [255,255,255,1];
  for (var i = stack.length - 1; i >= 0; i--) g = over(stack[i], g);
  return g;
}
function faded(el){ for (var e = el; e && e.nodeType === 1; e = e.parentElement) { if (parseFloat(getComputedStyle(e).opacity) < 1) return true; } return false; }
"""


# ---------------------------------------------------------------- KT1: contrast

JS_KT1 = r"""(hint) => {""" + JS_COLOUR + r"""
  var out = [], n = 0;
  document.querySelectorAll("body *").forEach(function (el) {
    if (el.closest("svg") || !el.getClientRects().length) return;
    var own = Array.prototype.some.call(el.childNodes, function (x) { return x.nodeType === 3 && x.textContent.trim(); });
    var isInput = (el.tagName === "INPUT" && el.type !== "checkbox" && el.type !== "range" && el.value) || (el.tagName === "TEXTAREA" && el.value);
    if (!own && !isInput) return;
    var cs = getComputedStyle(el);
    if (cs.visibility === "hidden") return;
    if (el.closest("[disabled],[aria-disabled='true']") || faded(el)) return;
    var fg = parseColour(cs.color), bg = groundOf(el); if (!fg) return;
    fg = over(fg, bg);
    function L(c){ return c.slice(0,3).map(function(v){ v/=255; return v <= 0.04045 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); }).reduce(function(s,v,i){ return s + v*[0.2126,0.7152,0.0722][i]; }, 0); }
    var a = L(fg), b = L(bg), c = (Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);
    var size = parseFloat(cs.fontSize), w = parseInt(cs.fontWeight, 10);
    var large = size >= 24 || (size >= 18.66 && w >= 700);
    var isHint = Math.abs(fg[0]-hint[0]) < 1.5 && Math.abs(fg[1]-hint[1]) < 1.5 && Math.abs(fg[2]-hint[2]) < 1.5;
    n++;
    if (!isHint && c < (large ? 3 : 4.5)) out.push((el.className || el.tagName) + " '" + (el.value || el.textContent).trim().slice(0, 30) + "' " + c.toFixed(2));
  });
  return {n: n, bad: out};
}"""


def kt1(br):
    bad, n = [], 0
    hints = []
    for th in ("day", "night"):
        col = TOKENS["colour"][th]
        for pr in TOKENS["pairs"]:
            c = contrast(hex_rgb(col[pr["fg"]]), hex_rgb(col[pr["bg"]]))
            n += 1
            if pr["kind"] == "hint":
                hints.append(f"{pr['fg']} on {pr['bg']} {th} {c:.2f}")
                if not pr.get("why"):
                    bad.append(f"hint {pr['fg']}/{pr['bg']} has no reason")
                continue
            if c < FLOOR[pr["kind"]]:
                bad.append(f"{th} {pr['fg']} on {pr['bg']}: {c:.2f} < {FLOOR[pr['kind']]}")
    texts = 0
    for theme in ("light", "dark"):
        for lang in ("en", "ar"):
            p = br.page()
            br.setup(p, lang, theme)
            th = "day" if theme == "light" else "night"
            hint = list(hex_rgb(TOKENS["colour"][th]["text-3"]))
            out = p.evaluate(JS_KT1, hint)
            texts += out["n"]
            for b in out["bad"]:
                bad.append(f"{theme}/{lang}: {b}")
            p.context.close()
    p = br.page()
    br.setup(p, "en", "light")
    p.evaluate("""() => { var x = document.createElement('p'); x.textContent = 'planted'; x.style.color = 'var(--off)'; document.querySelector('.g-sec').appendChild(x); }""")
    ctl = p.evaluate(JS_KT1, list(hex_rgb(TOKENS["colour"]["day"]["text-3"])))
    p.context.close()
    if not any("planted" in x for x in ctl["bad"]):
        bad.append("control: a planted text in --off on the ground was not caught")
    detail = f"{n} token pairs, {texts} texts rendered (2 themes x 2 languages); hints named: {len(hints)}; a planted failure is caught"
    report("KT1", not bad, detail + ("" if not bad else "; " + " | ".join(bad[:12])))


# ---------------------------------------------------------------- KT2: overlap and overflow

JS_KT2 = r"""() => {
  var out = [];
  function name(e){ return e.tagName.toLowerCase() + (e.className && typeof e.className === "string" ? "." + e.className.trim().split(/\s+/).join(".") : "") + (e.id ? "#" + e.id : ""); }
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push("the page scrolls sideways: " + document.documentElement.scrollWidth + " > " + innerWidth);
  document.querySelectorAll(".g-sec").forEach(function (sec) {
    var sr = sec.getBoundingClientRect();
    [sec].concat(Array.prototype.slice.call(sec.querySelectorAll("*"))).forEach(function (el) {
      if (el.closest("svg") && el.tagName.toLowerCase() !== "svg") return;
      var cs = getComputedStyle(el); if (cs.display === "none" || !el.getClientRects().length) return;
      var r = el.getBoundingClientRect(); if (r.width === 0 && r.height === 0) return;
      if (r.left < sr.left - 3 || r.right > sr.right + 3) out.push(name(el) + " leaves its section (" + Math.round(r.left) + ".." + Math.round(r.right) + " in " + Math.round(sr.left) + ".." + Math.round(sr.right) + ")");
      var blocky = cs.display !== "inline" && cs.display !== "contents";
      var scrolls = /(auto|scroll|hidden|clip)/.test(cs.overflowX) || cs.textOverflow === "ellipsis";
      if (blocky && !scrolls && el.tagName.toLowerCase() !== "svg" && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1 && !(el.closest("dn-chain"))) out.push(name(el) + " overflows (" + el.scrollWidth + " > " + el.clientWidth + ")");
      var kids = Array.prototype.filter.call(el.children, function (k) {
        var ks = getComputedStyle(k);
        return ks.display !== "none" && ks.position !== "absolute" && ks.position !== "fixed" && k.getClientRects().length && !(k.closest("svg"));
      });
      for (var i = 0; i < kids.length; i++) for (var j = i + 1; j < kids.length; j++) {
        var A = kids[i].getClientRects(), B = kids[j].getClientRects();
        for (var a = 0; a < A.length; a++) for (var b = 0; b < B.length; b++) {
          var w = Math.min(A[a].right, B[b].right) - Math.max(A[a].left, B[b].left), h = Math.min(A[a].bottom, B[b].bottom) - Math.max(A[a].top, B[b].top);
          if (w > 1 && h > 1) { out.push(name(kids[i]) + " overlaps " + name(kids[j]) + " in " + name(el)); a = A.length; break; }
        }
      }
    });
  });
  return out.filter(function (x, i, s) { return s.indexOf(x) === i; });
}"""


def kt2(br):
    bad, runs = [], 0
    for w in WIDTHS:
        for lang in ("en", "ar"):
            p = br.page(width=w)
            br.setup(p, lang, "light")
            for x in p.evaluate(JS_KT2):
                bad.append(f"{w}/{lang}: {x}")
            runs += 1
            p.context.close()
    p = br.page(width=760)
    br.setup(p, "en", "light")
    p.evaluate("""() => { var s = document.querySelector('.g-sec'), a = document.createElement('div'), c = document.createElement('div'), o = document.createElement('div');
      a.textContent = 'one'; c.textContent = 'two'; c.style.marginTop = '-40px'; o.textContent = 'x'.repeat(400); o.style.whiteSpace = 'nowrap'; o.style.width = '100px';
      s.appendChild(a); s.appendChild(c); s.appendChild(o); }""")
    ctl = p.evaluate(JS_KT2)
    p.context.close()
    if not any("overlaps" in x for x in ctl) or not any("overflows" in x for x in ctl):
        bad.append("control: a planted overlap and overflow were not both caught: " + " | ".join(ctl[:4]))
    report("KT2", not bad, f"{runs} renders (widths {', '.join(map(str, WIDTHS))}; both directions); a planted overlap and overflow are caught" + ("" if not bad else "; " + " | ".join(bad[:14])))


# ---------------------------------------------------------------- KT3: tokens

def kt3(br):
    bad = []
    r = subprocess.run([sys.executable, os.path.join(KIT, "build.py"), "--check"], capture_output=True, text=True)
    if r.returncode != 0:
        bad.append("build.py --check: " + r.stdout.strip().replace("\n", "; "))
    names = list(TOKENS["colour"]["day"].keys())
    cases = [("light", None, "day"), ("light", "dark", "night"), ("dark", None, "night"), ("dark", "light", "day")]
    for scheme, forced, want in cases:
        p = br.page(scheme=scheme)
        if forced:
            p.evaluate(f"galleryTheme('{forced}')")
        got = p.evaluate("(ns) => ns.map(n => getComputedStyle(document.documentElement).getPropertyValue('--' + n).trim())", names)
        for n, g in zip(names, got):
            if g.upper() != TOKENS["colour"][want][n].upper():
                bad.append(f"system {scheme}, forced {forced}: --{n} is {g}, tokens.json says {TOKENS['colour'][want][n]}")
        p.context.close()
    report("KT3", not bad, f"build.py --check, and {len(names)} colours in 4 theme cases" + ("" if not bad else "; " + " | ".join(bad[:10])))


# ---------------------------------------------------------------- KT4: no colour outside the tokens

def strip_comments(text, kind):
    if kind == "css":
        return re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    if kind == "js":
        text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
        return re.sub(r"(^|[^:\\'\"])//[^\n]*", r"\1", text)
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)


def kt4(br):
    bad, scanned = [], 0
    hexre = re.compile(r"(?<![\w&#])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![\w-])")
    fnre = re.compile(r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(", re.I)
    propre = re.compile(r"(?:^|[\s;{\"'])(?:fill|stroke|color|background(?:-color)?|border(?:-[a-z-]+)?|outline(?:-color)?|box-shadow|stop-color|caret-color|accent-color|text-decoration-color)\s*[:=]\s*[\"']?([^;\"'}<>]+)", re.I)
    for fn, kind in (("kit.css", "css"), ("kit.js", "js"), ("gallery.html", "html")):
        text = strip_comments(io.open(os.path.join(KIT, fn), encoding="utf-8").read(), kind)
        for i, line in enumerate(text.splitlines(), 1):
            scanned += 1
            allowed = fn == "kit.js" and "var MASK_SHOW" in line
            for m in hexre.finditer(line):
                if not allowed:
                    bad.append(f"{fn}:{i} {m.group(0)}")
            for m in fnre.finditer(line):
                bad.append(f"{fn}:{i} {m.group(0)}")
            for m in propre.finditer(line):
                for word in re.findall(r"[a-zA-Z]+", m.group(1)):
                    if word.lower() in NAMED:
                        bad.append(f"{fn}:{i} named colour '{word}'")
    planted = ["a { color: red; }", "b { background: #12AB34; }", "c { fill: rgb(1 2 3); }"]
    caught = 0
    for line in planted:
        caught += bool(hexre.search(line) or fnre.search(line) or any(w.lower() in NAMED for m in propre.finditer(line) for w in re.findall(r"[a-zA-Z]+", m.group(1))))
    if caught != len(planted):
        bad.append(f"control: {caught} of {len(planted)} planted colours caught")
    report("KT4", not bad, f"{scanned} lines of kit.css, kit.js and gallery.html; the mask's two values named once in kit.js" + ("" if not bad else "; " + " | ".join(bad[:12])))


# ---------------------------------------------------------------- KT5: reduce motion

JS_STIR = r"""async () => {
  document.querySelectorAll("dn-chain").forEach(function (c) { c.setAttribute("running", ""); });
  document.querySelectorAll("dn-logo").forEach(function (l) { l.setAttribute("light", ""); });
  var b = document.querySelector(".dn-btn.dn-second:not([disabled]):not([aria-busy])"); b.click();
  var w = document.querySelector(".dn-btn.dn-quiet:not([disabled])"); w.setAttribute("aria-busy", "true");
  var ch = document.querySelectorAll("dn-choice")[2]; ch.querySelectorAll("button")[1].click();
  await new Promise(function (r) { setTimeout(r, 60); });
  var running = document.getAnimations().filter(function (a) { return a.playState === "running"; }).length;
  var trans = 0;
  document.querySelectorAll("*").forEach(function (e) {
    var d = getComputedStyle(e).transitionDuration.split(",").map(parseFloat);
    if (d.some(function (x) { return x > 0; })) trans++;
  });
  return {running: running, transitions: trans};
}"""


def kt5(br):
    bad = []
    p = br.page(reduced="reduce")
    r = p.evaluate(JS_STIR)
    if r["running"] or r["transitions"]:
        bad.append(f"with reduce motion: {r['running']} animations run, {r['transitions']} elements keep a transition")
    p.context.close()
    p = br.page(reduced="no-preference")
    c = p.evaluate(JS_STIR)
    if c["running"] < 10 or c["transitions"] < 10:
        bad.append(f"control: without reduce motion only {c['running']} animations and {c['transitions']} transitions (the test could not see motion)")
    p.emulate_media(reduced_motion="reduce")
    p.wait_for_timeout(120)
    live = p.evaluate("document.getAnimations().filter(a => a.playState === 'running').length")
    if live:
        bad.append(f"turned on while running: {live} animations still run")
    p.context.close()
    report("KT5", not bad, f"reduce: {r['running']} animations, {r['transitions']} transitions; without: {c['running']} animations, {c['transitions']} transitions; turned on live: {live}" + ("" if not bad else "; " + " | ".join(bad)))


# ---------------------------------------------------------------- KT6: the chain is the mark's

def brand_module():
    spec = importlib.util.spec_from_file_location("make_logos", os.path.join(BRAND, "make-logos.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def kt6(br):
    mk = brand_module()
    bad = []
    r0 = mk.LINKS["r"]
    want = {"stroke": mk.STROKE, "hole": mk.STROKE + 2 * mk.GAP, "cut": mk.STROKE * mk.CUT}
    # the mark's own drawing, at its own scale, brought back to r = 14
    m = mk.mark("#2340B0", "t")
    arc = float(re.search(r" A([0-9.]+) ", m).group(1))
    s = arc / r0
    mw = float(re.search(r'stroke="#2340B0" stroke-width="([0-9.]+)"', m).group(1)) / s
    mh = float(re.search(r'stroke-width="([0-9.]+)"/></g>', m).group(1)) / s
    mc = float(re.search(r'<circle [^>]*r="([0-9.]+)"', m).group(1)) / s
    for k, v in (("stroke", mw), ("hole", mh), ("cut", mc)):
        if abs(v - want[k]) > 0.05:
            bad.append(f"mark(): {k} {v:.3f} at r=14, its constants say {want[k]}")
    p = br.page()
    g = p.evaluate(r"""() => {
      var host = document.createElement("dn-chain"); host.setAttribute("links", "2"); host.setAttribute("r", "14");
      document.body.appendChild(host);
      var svg = host.querySelector("svg"), geo = DN.chainGeometry(2, 14);
      var links = Array.prototype.map.call(svg.querySelectorAll("path.dn-lk"), function (p) { return {d: p.getAttribute("d"), w: parseFloat(p.getAttribute("stroke-width"))}; });
      var masks = Array.prototype.map.call(svg.querySelectorAll("mask"), function (mm) {
        return Array.prototype.map.call(mm.querySelectorAll("g[clip-path]"), function (gg) {
          var id = gg.getAttribute("clip-path").slice(5, -1), c = svg.querySelector("[id='" + id + "'] circle"), pth = gg.querySelector("path");
          return {x: +c.getAttribute("cx"), y: +c.getAttribute("cy"), r: +c.getAttribute("r"), d: pth.getAttribute("d"), w: +pth.getAttribute("stroke-width")};
        });
      });
      return {links: links, masks: masks, cx0: geo.cx(0), cx1: geo.cx(1), cy: geo.cy, L: geo.L};
    }""")
    p.context.close()
    W = g["links"][0]["w"]
    if abs(W - want["stroke"]) > 0.05:
        bad.append(f"chain stroke {W} at r=14, the mark's is {want['stroke']}")
    holes = [h for mm in g["masks"] for h in mm]
    if len(holes) != 2:
        bad.append(f"two links make {len(holes)} cuts, not 2")
    for h in holes:
        if abs(h["w"] - want["hole"]) > 0.05:
            bad.append(f"cut stroke {h['w']}, the mark's is {want['hole']}")
        if abs(h["r"] - want["cut"]) > 0.05:
            bad.append(f"cut circle {h['r']}, the mark's is {want['cut']}")
    A = mk.stadium_pts(g["cx0"], g["cy"], g["L"], r0, 0.0)
    B = mk.stadium_pts(g["cx1"], g["cy"], g["L"], r0, 0.0)
    xs = mk.crossings(A, B)
    if len(xs) != 2:
        bad.append(f"make-logos finds {len(xs)} crossings, not 2")
    else:
        up, lo = sorted(xs, key=lambda q: q[1])
        m0, m1 = g["masks"]
        # link 1 (the later) is cut at the upper crossing by link 0's outline; link 0 at the lower by link 1's
        for label, mm, pt, top in (("upper", m1, up, 0), ("lower", m0, lo, 1)):
            if len(mm) != 1:
                bad.append(f"{label}: the link has {len(mm)} cuts")
                continue
            h = mm[0]
            dist = ((h["x"] - pt[0]) ** 2 + (h["y"] - pt[1]) ** 2) ** 0.5
            if dist > 0.5:
                bad.append(f"{label} cut at ({h['x']:.2f},{h['y']:.2f}), the links cross at ({pt[0]:.2f},{pt[1]:.2f}): {dist:.2f} px")
            if h["d"] != g["links"][top]["d"]:
                bad.append(f"{label}: the cut is not made by link {top}'s outline")
    report("KT6", not bad, f"r=14: stroke {W:g}, cut {round(holes[0]['r'], 3) if holes else '-'}, cut stroke {round(holes[0]['w'], 3) if holes else '-'}; both cuts within 0.5 px of make-logos' crossings; earlier link on top at the upper crossing" + ("" if not bad else "; " + " | ".join(bad)))


# ---------------------------------------------------------------- KT7: the fonts

def kt7(br):
    bad = []
    fdir = os.path.join(KIT, "fonts")
    src = io.open(os.path.join(fdir, "SOURCES.md"), encoding="utf-8").read()
    rows = re.findall(r"\| `([^`]+)` \| ([0-9,]+) \| `([0-9a-f]{64})` \|", src)
    for name, size, sha in rows:
        path = os.path.join(fdir, name)
        if not os.path.exists(path):
            bad.append(f"{name} missing")
            continue
        data = open(path, "rb").read()
        if hashlib.sha256(data).hexdigest() != sha or len(data) != int(size.replace(",", "")):
            bad.append(f"{name} is not the approved file")
    css = io.open(os.path.join(fdir, "fonts.css"), encoding="utf-8").read()
    for u in re.findall(r"url\(([^)]+)\)", css):
        if not os.path.exists(os.path.join(fdir, u.strip("'\""))):
            bad.append(f"fonts.css names {u}, which is not there")
    p = br.page()
    br.setup(p, "ar", "light")
    ok = p.evaluate("""async () => {
      await document.fonts.load('700 16px "Open Sans"'); await document.fonts.load('800 16px Cairo', 'ع'); await document.fonts.load('400 16px "JetBrains Mono"');
      return [document.fonts.check('700 16px "Open Sans"'), document.fonts.check('800 16px Cairo', 'عربي'), document.fonts.check('400 16px "JetBrains Mono"'),
              [...document.fonts].filter(f => f.status === 'loaded').length];
    }""")
    p.context.close()
    if not all(ok[:3]):
        bad.append(f"faces that did not load: {ok}")
    report("KT7", not bad and len(rows) == 10, f"{len(rows)} files against SOURCES.md's SHA-256; {ok[3]} faces loaded in the browser" + ("" if not bad else "; " + " | ".join(bad)))


# ---------------------------------------------------------------- KT8: the logo and its light

def kt8(br):
    bad = []
    mk = brand_module()
    text = io.open(os.path.join(KIT, "brand.js"), encoding="utf-8").read()
    data = json.loads(re.search(r"window\.DN_BRAND = (\{.*\});", text, re.S).group(1))
    for key, fn in (("logoDay", "deepnile-logo.svg"), ("logoNight", "deepnile-logo-dark.svg")):
        got = base64.b64decode(data[key].split(",", 1)[1])
        if got != open(os.path.join(BRAND, fn), "rb").read():
            bad.append(f"{key} is not brand/{fn} byte for byte")
    layer = data["light"]
    m = re.match(r'<svg class="dn-lpass" viewBox="([^"]+)" aria-hidden="true"><g transform="([^"]+)">(.*)</g></svg>$', layer, re.S)
    if not m:
        bad.append("the light layer's frame is not the expected one")
    else:
        logo = io.open(os.path.join(BRAND, "deepnile-logo.svg"), encoding="utf-8").read()
        if 'viewBox="%s"' % m.group(1) not in logo or '<g transform="%s">' % m.group(2) not in logo:
            bad.append("the light layer is not placed where the logo places its mark")
        inner = m.group(3)
        if inner.count(' class="dn-lnk" pathLength="100"') != 4:
            bad.append("the light layer does not mark exactly four links")
        plain = inner.replace(' class="dn-lnk" pathLength="100"', "").replace(data["uid"], "dn").replace("currentColor", mk.C["lapis"])
        approved = io.open(os.path.join(BRAND, "deepnile-mark.svg"), encoding="utf-8", newline="").read()
        if mk.svg("0 0 128 128", plain) != approved:
            bad.append("the light's drawing, its additions removed, is not brand/deepnile-mark.svg")
    p = br.page()
    rect = p.evaluate("""() => { var l = document.querySelector('#g-logo2'), a = l.querySelector('.dn-lpass').getBoundingClientRect(), b = l.querySelector('img.dn-day').getBoundingClientRect();
      return [a.left - b.left, a.top - b.top, a.width - b.width, a.height - b.height, document.querySelectorAll('dn-logo').length,
              new Set([...document.querySelectorAll('.dn-lpass mask')].map(m => m.id)).size, document.querySelectorAll('.dn-lpass mask').length]; }""")
    p.context.close()
    if any(abs(x) > 0.5 for x in rect[:4]):
        bad.append(f"the light does not lie on the logo: {rect[:4]}")
    if rect[5] != rect[6]:
        bad.append("two logos share a mask's id")
    report("KT8", not bad, f"both logos byte for byte; the light = brand/deepnile-mark.svg with two additions; lies on the logo within 0.5 px; {rect[4]} logos, ids unique" + ("" if not bad else "; " + " | ".join(bad)))


# ---------------------------------------------------------------- KT9: the icons

def kt9(br):
    bad = []
    p = br.page()
    out = p.evaluate("""() => {
      var res = [];
      DN.icons.forEach(function (n) {
        var d = document.createElement('div'); d.innerHTML = DN.icon(n); document.body.appendChild(d);
        var s = d.querySelector('svg'), x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, kids = s.querySelectorAll('path,circle,rect');
        kids.forEach(function (k) { var b = k.getBBox(); x0 = Math.min(x0, b.x); y0 = Math.min(y0, b.y); x1 = Math.max(x1, b.x + b.width); y1 = Math.max(y1, b.y + b.height); });
        res.push([n, kids.length, x0 - 0.95, y0 - 0.95, x1 + 0.95, y1 + 0.95]); d.remove();
      });
      var missing = [...document.querySelectorAll('dn-icon[data-missing]')].map(e => e.getAttribute('name'));
      var unnamed = [...document.querySelectorAll('dn-icon')].filter(e => e.hasAttribute('label') ? !(e.getAttribute('role') === 'img' && e.getAttribute('aria-label')) : e.getAttribute('aria-hidden') !== 'true').length;
      var alone = [...document.querySelectorAll('button')].filter(b => !b.textContent.trim() && !b.getAttribute('aria-label')).length;
      return {res: res, missing: missing, unnamed: unnamed, alone: alone};
    }""")
    p.context.close()
    for n, k, x0, y0, x1, y1 in out["res"]:
        if k == 0:
            bad.append(f"{n} draws nothing")
        if x0 < -0.01 or y0 < -0.01 or x1 > 20.01 or y1 > 20.01:
            bad.append(f"{n} leaves its grid: {x0:.2f},{y0:.2f} to {x1:.2f},{y1:.2f}")
    if out["missing"]:
        bad.append("names that do not exist: " + ", ".join(out["missing"]))
    if out["unnamed"]:
        bad.append(f"{out['unnamed']} icons neither named nor hidden")
    if out["alone"]:
        bad.append(f"{out['alone']} buttons with an icon alone and no words for a screen reader")
    report("KT9", not bad, f"{len(out['res'])} icons inside 0..20 with their stroke; every name exists; every icon named or hidden" + ("" if not bad else "; " + " | ".join(bad)))


# ---------------------------------------------------------------- KT10: keyboard and names

JS_FOCUS = r"""() => {
  var e = document.activeElement; if (!e || e === document.body) return null;
  function o(x){ var c = getComputedStyle(x); return {s: c.outlineStyle, w: c.outlineWidth, c: c.outlineColor}; }
  var shown = o(e);
  if (e.matches(".dn-switch input")) shown = o(e.nextElementSibling);
  if (e.matches(".dn-input-text")) shown = o(e.closest(".dn-input"));
  var name = e.getAttribute("aria-label") || (e.labels && e.labels[0] && e.labels[0].textContent.trim()) || e.textContent.trim() || e.title || "";
  return {id: e.tagName + "|" + (e.className || "") + "|" + name + "|" + Array.prototype.indexOf.call(document.querySelectorAll("*"), e), name: name, o: shown};
}"""


def kt10(br):
    bad = []
    for lang in ("en", "ar"):
        p = br.page()
        br.setup(p, lang, "light")
        brand = p.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--brand').trim()")
        want = p.evaluate(r"""() => [...document.querySelectorAll('button:not([disabled]), input:not([disabled]), textarea:not([disabled])')]
          .filter(e => e.getClientRects().length || e.matches('.dn-switch input')).length""")
        seen, steps = {}, 0
        while steps < want * 2 + 20:
            p.keyboard.press("Tab")
            steps += 1
            f = p.evaluate(JS_FOCUS)
            if not f:
                continue
            if f["id"] in seen:
                break
            seen[f["id"]] = f
        rgb = "rgb(%d, %d, %d)" % hex_rgb(brand)
        for f in seen.values():
            if not f["name"]:
                bad.append(f"{lang}: a control with no name ({f['id'][:40]})")
            if f["o"]["s"] == "none" or f["o"]["w"] != "2px" or f["o"]["c"] != rgb:
                bad.append(f"{lang}: no 2-px brand outline on {f['id'][:50]} ({f['o']})")
        if len(seen) < want:
            bad.append(f"{lang}: Tab reached {len(seen)} of {want} controls")
        p.context.close()
    report("KT10", not bad, f"Tab reached every control in both directions, each with a name and a 2-px outline in the brand colour" + ("" if not bad else "; " + " | ".join(bad[:10])))


# ---------------------------------------------------------------- KT11: the pass lies on the button's outline

JS_RING = r"""() => {
  var out = [];
  document.querySelectorAll(".dn-btn").forEach(function (b) {
    var s = b.querySelector(":scope > .dn-ring"); if (!s || !b.getClientRects().length) return;
    var r = s.firstChild, B = b.getBoundingClientRect(), R = r.getBoundingClientRect();
    var k = B.width / b.offsetWidth;                       /* a pressed button is drawn at 98% */
    var sw = parseFloat(r.getAttribute("stroke-width")), bw = b.clientLeft || 0, half = sw / 2 * k;
    var off = [R.left - (B.left + half), R.top - (B.top + half), (B.right - half) - R.right, (B.bottom - half) - R.bottom];
    var rad = Math.min(parseFloat(getComputedStyle(b).borderTopLeftRadius) || 0, b.offsetWidth / 2, b.offsetHeight / 2);
    var rx = parseFloat(r.getAttribute("rx"));
    if (off.some(function (x) { return Math.abs(x) > 0.5; })) out.push((b.className) + " '" + b.textContent.trim().slice(0, 20) + "': off its outline by " + off.map(function (x) { return x.toFixed(2); }).join(","));
    if (bw && Math.abs(sw - bw) > 0.01) out.push(b.className + ": the light is " + sw + " px wide, the outline " + bw);
    if (Math.abs(rx - (rad - sw / 2)) > 0.5) out.push(b.className + ": the light's corner " + rx + ", the outline's middle line " + (rad - sw / 2));
  });
  return out;
}"""


def kt11(br):
    bad, n = [], 0
    for lang in ("en", "ar"):
        p = br.page()
        br.setup(p, lang, "light")
        n = p.evaluate("""() => { var bs = [...document.querySelectorAll('.dn-btn:not([disabled])')].filter(b => b.getClientRects().length);
          bs.forEach(b => b.setAttribute('aria-busy', 'true')); return bs.length; }""")
        p.wait_for_timeout(80)
        for x in p.evaluate(JS_RING):
            bad.append(f"{lang}, waiting: {x}")
        # the words change while it waits: the light must follow the new size
        p.evaluate("""() => { document.querySelectorAll('.dn-btn[aria-busy="true"]').forEach(b => { var w = [...b.childNodes].find(x => x.nodeType === 3 && x.textContent.trim()); if (w) w.textContent += ' and more words'; }); }""")
        p.wait_for_timeout(120)
        for x in p.evaluate(JS_RING):
            bad.append(f"{lang}, after the words grew: {x}")
        p.context.close()
    p = br.page()
    p.evaluate("document.querySelector('.dn-btn.dn-second:not([disabled])').click()")
    p.wait_for_timeout(30)
    one = p.evaluate(JS_RING)
    p.context.close()
    bad += [f"one pass on a press: {x}" for x in one]
    # a control: the old way (a layer 4 px larger than the button, drawn into it) must be caught
    p = br.page()
    p.evaluate("""() => document.querySelector('.dn-btn.dn-second:not([disabled])').setAttribute('aria-busy', 'true')""")
    p.wait_for_timeout(50)
    p.evaluate("""() => { var b = document.querySelector('.dn-btn.dn-second[aria-busy="true"]'), s = b.querySelector('.dn-ring');
      s.setAttribute('viewBox', '0 0 ' + (b.offsetWidth + 4) + ' ' + (b.offsetHeight + 4)); }""")
    if not p.evaluate(JS_RING):
        bad.append("control: a ring drawn 4 px too large was not caught")
    p.context.close()
    report("KT11", not bad, f"{n} buttons waiting, both directions, before and after their words grew, and one press: the light's middle line on the outline's within 0.5 px; a ring drawn the old way is caught" + ("" if not bad else "; " + " | ".join(bad[:8])))


# ---------------------------------------------------------------- KT12: corners close inside a panel run parallel

JS_NEST = r"""() => {
  var out = [], n = 0;
  function rad(e) { var r = e.getBoundingClientRect(); return Math.min(parseFloat(getComputedStyle(e).borderTopLeftRadius) || 0, r.width / 2, r.height / 2); }
  document.querySelectorAll(".dn-menu-row, dn-choice > button, dn-choice .dn-marker").forEach(function (c) {
    if (!c.getClientRects().length) return;
    var p = c.parentElement, P = p.getBoundingClientRect(), C = c.getBoundingClientRect();
    if (C.width === 0) return;
    /* only a shape that sits in one of the panel's corners shares its curve there */
    var gx = Math.min(C.left - P.left, P.right - C.right), gy = Math.min(C.top - P.top, P.bottom - C.bottom);
    if (gx >= rad(p) || gy >= rad(p)) return;
    if (Math.abs(gx - gy) > 0.5) out.push((c.className || c.tagName) + ": a corner's gaps differ, " + gx.toFixed(1) + " at the side and " + gy.toFixed(1) + " above or below");
    var gap = gx, want = rad(p) - gap, got = rad(c); n++;
    if (Math.abs(got - want) > 0.5) out.push((c.className || c.tagName) + " '" + c.textContent.trim().slice(0, 18) + "': corner " + got.toFixed(1) + ", the panel's " + rad(p).toFixed(1) + " less the gap " + gap.toFixed(1) + " = " + want.toFixed(1));
    var cs = getComputedStyle(p);
    if (Math.abs(parseFloat(cs.paddingTop) - parseFloat(cs.paddingLeft)) > 0.01) out.push(p.className + ": the gap above differs from the gap at the side");
  });
  var t = document.querySelector(".dn-menu-title"), row = document.querySelector(".dn-menu-row:not(.dn-with-icon) b");
  if (t && row) { var range = document.createRange(); range.selectNodeContents(t); var a = range.getBoundingClientRect(); range.selectNodeContents(row); var b = range.getBoundingClientRect();
    var s1 = getComputedStyle(document.documentElement).direction === "rtl" ? a.right - b.right : a.left - b.left; if (Math.abs(s1) > 0.5) out.push("the menu's title is " + s1.toFixed(1) + " px off its rows' words"); }
  return {n: n, bad: out};
}"""


def kt12(br):
    bad, n = [], 0
    for w in (360, 1280):
        for lang in ("en", "ar"):
            p = br.page(width=w)
            br.setup(p, lang, "light")
            r = p.evaluate(JS_NEST)
            n += r["n"]
            bad += [f"{w}/{lang}: {x}" for x in r["bad"]]
            p.context.close()
    p = br.page()
    p.evaluate("""() => { document.querySelectorAll('.dn-menu-row').forEach(r => r.style.borderRadius = '999px'); }""")
    if not p.evaluate(JS_NEST)["bad"]:
        bad.append("control: menu rows drawn as full links in a 24-px panel were not caught")
    p.context.close()
    report("KT12", not bad, f"{n} shapes close inside a panel (menu rows, choices and their outline): each corner is the panel's less the gap; the menu's title on its rows' line; full-link rows in a panel are caught" + ("" if not bad else "; " + " | ".join(bad[:8])))


# ---------------------------------------------------------------- KT14: a text focused to be read draws no box (K-I13)

JS_READ_TEXTS = r"""(role) => {
  var host = document.createElement("section"); host.id = "kt14"; host.setAttribute("dir", document.documentElement.dir);
  host.innerHTML = '<span class="dn-label" tabindex="-1">Your code</span>' +
    '<div role="status"><p class="pr-say" tabindex="-1">Looking for your other computer…</p></div>' +
    '<h2 class="dn-h3" tabindex="-1">Is this your computer?</h2><button class="dn-btn dn-main">Yes, add it</button>';
  if (role) host.querySelector("p").setAttribute("role", role);
  document.body.prepend(host);
  return true;
}"""

JS_READ_FOCUS = r"""(sel) => {
  var e = document.querySelector(sel); e.focus();
  var c = getComputedStyle(e);
  return {focused: document.activeElement === e, s: c.outlineStyle, w: c.outlineWidth, c: c.outlineColor};
}"""


def kt14(br):
    bad, n = [], 0
    for lang in ("en", "ar"):
        for theme in ("light", "dark"):
            p = br.page()
            br.setup(p, lang, theme)
            brand = p.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--brand').trim()")
            rgb = "rgb(%d, %d, %d)" % hex_rgb(brand)
            p.evaluate(JS_READ_TEXTS, None)
            p.keyboard.press("Tab")                # the keyboard's way: :focus-visible holds for what the code focuses next
            for sel in ("#kt14 .dn-label", "#kt14 .pr-say", "#kt14 h2"):
                f = p.evaluate(JS_READ_FOCUS, sel)
                n += 1
                if not f["focused"]:
                    bad.append(f"{lang}/{theme}: {sel} took no focus")
                elif f["s"] != "none" and f["w"] != "0px":
                    bad.append(f"{lang}/{theme}: {sel} draws a box ({f['s']} {f['w']} {f['c']})")
            p.keyboard.press("Tab")                # from the heading on: the button, a control, keeps its outline
            b = p.evaluate("""() => { var e = document.activeElement, c = getComputedStyle(e);
              return {btn: e.matches('#kt14 .dn-btn'), s: c.outlineStyle, w: c.outlineWidth, c: c.outlineColor}; }""")
            if not b["btn"]:
                bad.append(f"{lang}/{theme}: Tab after the heading did not reach the button")
            elif b["s"] == "none" or b["w"] != "2px" or b["c"] != rgb:
                bad.append(f"{lang}/{theme}: the button lost its outline ({b})")
            p.context.close()
    # planted: the same text with a control's role is a control and keeps the outline; the check must see that box
    p = br.page()
    br.setup(p, "en", "light")
    p.evaluate(JS_READ_TEXTS, "button")
    p.keyboard.press("Tab")
    f = p.evaluate(JS_READ_FOCUS, "#kt14 .pr-say")
    if f["s"] == "none" or f["w"] == "0px":
        bad.append("control: a text with role=button drew no outline (the rule reaches controls, or the check cannot see a box)")
    p.context.close()
    report("KT14", not bad, f"{n} texts focused to be read (a label, a status line, a heading), both directions, day and night: no box; "
                            f"the button after them keeps its 2-px brand outline; a text with a control's role keeps it" + ("" if not bad else "; " + " | ".join(bad[:8])))


# ---------------------------------------------------------------- KT13: Windows' contrast themes (design spec 9h)

SYSTEM = {w.lower() for w in ("Canvas CanvasText LinkText VisitedText ActiveText ButtonFace ButtonText ButtonBorder Field FieldText "
                              "Highlight HighlightText SelectedItem SelectedItemText Mark MarkText GrayText AccentColor AccentColorText").split()}
JS_EDGES = JS_COLOUR + r"""
() => {
  var probe = document.createElement("i"); probe.style.color = "Canvas"; document.body.appendChild(probe);
  var canvas = parseColour(getComputedStyle(probe).color); probe.remove();
  function same(a, b) { return Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]) < 24; }
  function seen(s) { var c = parseColour(s); return c[3] > 0.2 && !same(c, canvas); }
  /* an edge: a border, an inset or outer shadow kept in system colours, or a fill other than the ground */
  function edge(e) {
    var cs = getComputedStyle(e), sides = ["Top", "Right", "Bottom", "Left"];
    for (var i = 0; i < 4; i++) if (parseFloat(cs["border" + sides[i] + "Width"]) > 0 && cs["border" + sides[i] + "Style"] !== "none" && seen(cs["border" + sides[i] + "Color"])) return "border";
    if (cs.boxShadow && cs.boxShadow !== "none") return "shadow";
    if (seen(cs.backgroundColor)) return "fill";
    return "";
  }
  /* what a state shows apart from its background */
  function look(e) {
    var cs = getComputedStyle(e), a = getComputedStyle(e, "::after");
    return [cs.borderTopColor, cs.borderTopWidth, cs.outlineStyle, cs.outlineColor, cs.outlineWidth, cs.boxShadow, a.transform, a.backgroundColor].join("|");
  }
  var out = [], n = 0;
  var EDGED = [".dn-btn", "button.dn-chip", ".dn-field", ".dn-track", "dn-choice", ".dn-menu", ".dn-keys kbd", ".dn-fill", ".dn-dial",
               "dn-parts i", ".dn-dot", ".dn-card", ".dn-tile", ".dn-notice", ".dn-warn", ".dn-input", ".dn-me", ".dn-line"];
  EDGED.forEach(function (sel) {
    var all = document.querySelectorAll(sel), shown = 0;
    all.forEach(function (e) { if (!e.getClientRects().length) return; shown++; n++; if (!edge(e)) out.push(sel + " '" + (e.textContent || "").trim().slice(0, 20) + "': no edge"); });
    if (!shown) out.push(sel + ": none shown in the gallery");
  });
  /* chosen against not chosen: more than a background */
  var PAIRS = [["button.dn-chip[aria-pressed='true']", "button.dn-chip[aria-pressed='false']"],
               [".dn-menu-row[aria-checked='true']", ".dn-menu-row[aria-checked='false']:not(.is-hover)"],
               [".dn-row[aria-current='true']", ".dn-row:not([aria-current]):not(.is-hover)"],
               [".dn-switch:not(.is-focus) input:checked:not(:disabled) + .dn-track", ".dn-switch:not(.is-focus) input:not(:checked):not(:disabled) + .dn-track"]];
  PAIRS.forEach(function (pr) {
    var a = document.querySelector(pr[0]), b = document.querySelector(pr[1]); n++;
    if (!a || !b) { out.push(pr[0] + ": no pair in the gallery"); return; }
    if (look(a) === look(b)) out.push(pr[0] + ": the chosen one looks the same as " + pr[1] + " but for its background");
  });
  document.querySelectorAll("dn-choice").forEach(function (c) {
    if (!c.getClientRects().length || !c.querySelector("[aria-pressed='true']")) return;
    var m = c.querySelector(".dn-marker"); n++;
    if (!m || !m.getClientRects().length || edge(m) !== "border") out.push("dn-choice: its chosen one has no edge");
  });
  return {n: n, bad: out};
}"""


def forced_blocks(text):
    """the bodies of every @media (forced-colors: active) block in a stylesheet"""
    out, i = [], 0
    while True:
        i = text.find("@media (forced-colors: active)", i)
        if i < 0:
            return out
        j = text.index("{", i) + 1
        depth, k = 1, j
        while depth:
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            k += 1
        out.append(text[j:k - 1])
        i = k


def kt13(br):
    bad, n = [], 0
    for scheme in ("dark", "light"):
        ctx = br.b.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme, forced_colors="active")
        p = ctx.new_page()
        p.goto(br.url)
        p.wait_for_function("window.DN && document.fonts && document.fonts.status === 'loaded'")
        p.wait_for_timeout(200)
        if not p.evaluate("matchMedia('(forced-colors: active)').matches"):
            bad.append(f"{scheme}: the page is not under forced colours")
        r = p.evaluate(JS_EDGES)
        n += r["n"]
        bad += [f"{scheme}: {x}" for x in r["bad"]]
        if scheme == "dark":   # the control: a switch whose edge is taken away is caught
            p.evaluate("document.querySelectorAll('.dn-track').forEach(t => { t.style.setProperty('box-shadow', 'none', 'important'); t.style.setProperty('background', 'none', 'important'); })")
            if not any("dn-track" in x for x in p.evaluate(JS_EDGES)["bad"]):
                bad.append("control: a switch with no edge was not caught")
        ctx.close()
    # every colour set under forced colours is a system colour (or none, or the dial's stop)
    words = 0
    for d in sorted(os.listdir(os.path.join(KIT, ".."))):
        dd = os.path.join(KIT, "..", d)
        for fn in sorted(os.listdir(dd)) if os.path.isdir(dd) else []:
            if not fn.endswith(".css"):
                continue
            for body in forced_blocks(strip_comments(io.open(os.path.join(dd, fn), encoding="utf-8").read(), "css")):
                for m in re.finditer(r"(?:^|[\s;{])((?:background|border|outline|box-shadow|color|fill|stroke)[a-z-]*)\s*:\s*([^;}]+)", body):
                    v = re.sub(r"var\(--(?:stop|size-[a-z-]+)\)", "", m.group(2))
                    if "var(" in v or "#" in v or re.search(r"\b(?:rgba?|hsla?|color-mix)\(", v):
                        bad.append(f"{d}/{fn}: {m.group(1)}: {m.group(2).strip()} is not a system colour")
                    for w in re.findall(r"[A-Za-z][A-Za-z-]*", v):
                        lw = w.lower()
                        if lw in NAMED or (w[0].isupper() and lw not in SYSTEM):
                            bad.append(f"{d}/{fn}: {m.group(1)}: '{w}' is not a system colour")
                        words += 1
    report("KT13", not bad, f"forced colours, dark and light: {n} edges and chosen states checked; {words} words of the program's forced-colours rules, "
                            "every colour a system colour; a switch with no edge caught" + ("" if not bad else "; " + " | ".join(bad[:12])))


# ---------------------------------------------------------------- the run

TESTS = {"KT1": kt1, "KT2": kt2, "KT3": kt3, "KT4": kt4, "KT5": kt5, "KT6": kt6, "KT7": kt7, "KT8": kt8, "KT9": kt9, "KT10": kt10, "KT11": kt11, "KT12": kt12, "KT13": kt13, "KT14": kt14}


def main():
    want = [a.upper() for a in sys.argv[1:]] or list(TESTS)
    br = Browser()
    errors = []
    try:
        for name in want:
            try:
                TESTS[name](br)
            except Exception as e:  # a test that breaks is a failure, never a skip
                report(name, False, f"the test broke: {type(e).__name__}: {e}")
        p = br.page()
        errors = p.errors
        p.context.close()
    finally:
        br.close()
    if errors:
        report("console", False, "; ".join(errors[:5]))
    failed = [n for n, ok in results if not ok]
    print(f"== {len(results) - len(failed)} of {len(results)} pass" + (f"; failed: {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
