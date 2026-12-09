/* DeepNile program kit: the icons, the chain, the pass, the choice's marker, the gauge, the parts, the logo's light
   (docs/program-kit-spec.md 3 and 4; the design is docs/program-design-spec.md 5, 6, 7 and 9c). Plain JavaScript,
   no framework; custom elements without a shadow, so the tokens and kit.css reach them. Load after brand.js.
   No colour is written here (KT4): the two values of a mask below are where to show and where to cut, not colours
   anyone sees. */
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";
  var MASK_SHOW = "#fff", MASK_CUT = "#000"; /* the only literals of the kind (KT4 knows this line) */
  var root = document.documentElement;
  var mq = window.matchMedia("(prefers-reduced-motion: reduce)");
  var uidn = 0;
  function uid(p) { uidn += 1; return p + uidn; }
  function reduced() { return mq.matches; }
  function css(name) { return getComputedStyle(root).getPropertyValue(name).trim(); }
  function ms(name, dflt) { var v = parseFloat(css(name)); return isNaN(v) ? dflt : v; }
  function list(s, sep) { return s ? s.split(sep || ",").map(function (x) { return x.trim(); }) : []; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  /* every element that moves registers here, so that a change of "reduce motion" reaches it at once */
  var moving = new Set();
  function onMotionChange() {
    if (reduced()) document.querySelectorAll(".dn-ring").forEach(function (s) {
      if (s.firstChild && s.firstChild.getAnimations) s.firstChild.getAnimations().forEach(function (a) { a.cancel(); });
      s.remove();
    });
    moving.forEach(function (el) { if (el._motion) el._motion(); });
    busyAll();
  }
  if (mq.addEventListener) mq.addEventListener("change", onMotionChange); else mq.addListener(onMotionChange);

  /* ---- icons: one line set on a 20 grid, stroke 1.9, round ends (design spec 9c) */
  var ICONS = {
    menu: '<path d="M4 6h12M4 10h12M4 14h12"/>',
    panel: '<rect x="3" y="4" width="14" height="12" rx="3"/><path d="M8 4v12M13.5 8l-2 2 2 2"/>',
    panelr: '<rect x="3" y="4" width="14" height="12" rx="3"/><path d="M12 4v12M6.5 8l2 2-2 2"/>',
    plus: '<path d="M10 4.5v11M4.5 10h11"/>',
    search: '<circle cx="9" cy="9" r="5"/><path d="M13 13l3.5 3.5"/>',
    keys: '<rect x="3" y="5.5" width="14" height="9" rx="2"/><path d="M6.5 8.5h1M9.5 8.5h1M12.5 8.5h1M7 11.5h6"/>',
    computer: '<rect x="3" y="4" width="14" height="9.5" rx="2"/><path d="M7.5 16.5h5M10 13.5v3"/>',
    friends: '<circle cx="7.5" cy="7.5" r="2.5"/><path d="M3 16c0-2.5 2-4.5 4.5-4.5S12 13.5 12 16"/><circle cx="14" cy="8" r="2"/><path d="M14 11.5c1.9.2 3 1.9 3 4.2"/>',
    credits: '<path d="M4 7.5h11M12 4.5l3 3-3 3"/><path d="M16 12.5H5M8 9.5l-3 3 3 3"/>',   /* the place Credits (docs/program-spec.md 138): given and received; no coin is drawn */
    layers: '<path d="M10 3.5l7 3.5-7 3.5L3 7zM3 10.5l7 3.5 7-3.5M3 14l7 3.5 7-3.5"/>',
    links: '<rect x="2.5" y="6.5" width="9" height="7" rx="3.5"/><rect x="8.5" y="6.5" width="9" height="7" rx="3.5"/>',
    sliders: '<path d="M4 6.5h2M10 6.5h6M4 13.5h6M14 13.5h2"/><circle cx="8" cy="6.5" r="2"/><circle cx="12" cy="13.5" r="2"/>',
    help: '<circle cx="10" cy="10" r="7"/><path d="M8 8a2 2 0 1 1 3 1.7c-.7.4-1 .9-1 1.6M10 14v.01"/>',
    pause: '<path d="M7.5 5.5v9M12.5 5.5v9"/>',
    play: '<path d="M7 5l8 5-8 5z"/>',
    chev: '<path d="M6 8l4 4 4-4"/>',
    chevr: '<path d="M8 6l4 4-4 4"/>',
    close: '<path d="M5.5 5.5l9 9M14.5 5.5l-9 9"/>',
    speed: '<path d="M4 13.5a6 6 0 0 1 12 0M10 13.5l3-4"/>',
    /* a message's actions (docs/program-spec.md 55): copy, another answer, edit, and the branches' left arrow */
    copy: '<rect x="7" y="7" width="9.5" height="9.5" rx="2.5"/><path d="M13 7V5.5a2 2 0 0 0-2-2H5.5a2 2 0 0 0-2 2V11a2 2 0 0 0 2 2H7"/>',
    again: '<path d="M15.5 10a5.5 5.5 0 1 1-1.6-3.9"/><path d="M14.5 3.5v3h-3"/>',
    edit: '<path d="M4.5 15.5l.8-3.3 8.4-8.4a1.8 1.8 0 0 1 2.5 2.5l-8.4 8.4z"/><path d="M12.2 5.3l2.5 2.5"/>',
    chevl: '<path d="M12 6l-4 4 4 4"/>',
    check: '<path d="M4.5 10.5l3.5 3.5 7.5-8"/>',   /* a menu's chosen row (docs/program-spec.md 57) */
    more: '<circle cx="4.75" cy="10" r="1"/><circle cx="10" cy="10" r="1"/><circle cx="15.25" cy="10" r="1"/>',   /* a row's actions (61) */
    pin: '<path d="M7.5 3.5h5M8.5 3.5v4.5l-2.5 3h8l-2.5-3V3.5M10 11v5.5"/>',   /* a pinned conversation (61) */
    clip: '<path d="M14.5 9.5l-5 5a3 3 0 0 1-4.2-4.2l5.6-5.6a2 2 0 0 1 2.8 2.8l-5.5 5.5a1 1 0 0 1-1.4-1.4l4.7-4.7"/>',   /* attach a file (62) */
    eye: '<path d="M2.5 10s2.8-5 7.5-5 7.5 5 7.5 5-2.8 5-7.5 5-7.5-5-7.5-5z"/><circle cx="10" cy="10" r="2.2"/>',   /* what was sent (62) */
    folder: '<path d="M3 6.5a2 2 0 0 1 2-2h3l2 2h5a2 2 0 0 1 2 2V14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',   /* a project (65) */
    /* the window's own buttons (docs/program-spec.md 27): the same line set, at the frame's size */
    "win-min": '<path d="M5 10h10"/>',
    "win-max": '<rect x="5" y="5" width="10" height="10" rx="2.5"/>',
    "win-restore": '<rect x="4.5" y="7.5" width="8" height="8" rx="2"/><path d="M7.5 4.5h6a2 2 0 0 1 2 2v6"/>',
    "win-close": '<path d="M5.5 5.5l9 9M14.5 5.5l-9 9"/>'
  };
  function iconSvg(name) {
    return '<svg class="dn-ic" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICONS[name] || "") + "</svg>";
  }
  class DnIcon extends HTMLElement {
    static get observedAttributes() { return ["name", "label"]; }
    connectedCallback() { this._render(); }
    attributeChangedCallback() { if (this.isConnected) this._render(); }
    _render() {
      var name = this.getAttribute("name"), label = this.getAttribute("label");
      this.innerHTML = iconSvg(name);
      if (!ICONS[name]) this.setAttribute("data-missing", ""); else this.removeAttribute("data-missing");
      if (label) { this.setAttribute("role", "img"); this.setAttribute("aria-label", label); this.removeAttribute("aria-hidden"); }
      else { this.removeAttribute("role"); this.removeAttribute("aria-label"); this.setAttribute("aria-hidden", "true"); }
    }
  }

  /* ---- the pass: once round a button when pressed (340 ms); round and round while it waits (1.1 s a turn).
     The light runs ON the button's outline: the layer covers the button's border box exactly, the light is as wide as
     the outline (2 px) and its middle line is the outline's middle line, corners included (KT11). The layer follows
     the button when its size changes (its words change, the fonts arrive). */
  function fit(btn, s) {
    var w = btn.offsetWidth, h = btn.offsetHeight, bl = btn.clientLeft || 0, bt = btn.clientTop || 0;
    var sw = Math.max(bl, 2), o = sw / 2, cs = getComputedStyle(btn);
    var rad = Math.min(parseFloat(cs.borderTopLeftRadius) || 0, w / 2, h / 2), r = s.firstChild;
    s.style.left = -bl + "px"; s.style.top = -bt + "px"; s.style.width = w + "px"; s.style.height = h + "px";
    s.setAttribute("viewBox", "0 0 " + w + " " + h);
    r.setAttribute("x", o); r.setAttribute("y", o); r.setAttribute("width", Math.max(0, w - sw)); r.setAttribute("height", Math.max(0, h - sw));
    r.setAttribute("rx", Math.max(0, rad - o)); r.setAttribute("ry", Math.max(0, rad - o)); r.setAttribute("stroke-width", sw);
  }
  var ringFit = window.ResizeObserver ? new ResizeObserver(function (es) {
    es.forEach(function (e) { var s = e.target.querySelector(":scope > .dn-ring"); if (s) fit(e.target, s); else ringFit.unobserve(e.target); });
  }) : null;
  function ring(btn) {
    var old = btn.querySelector(":scope > .dn-ring"); if (old) old.remove();
    var s = document.createElementNS(NS, "svg");
    s.setAttribute("class", "dn-ring"); s.setAttribute("aria-hidden", "true");
    s.innerHTML = '<rect pathLength="100" stroke-dasharray="16 84"/>';
    btn.appendChild(s);
    fit(btn, s);
    if (ringFit) ringFit.observe(btn);
    return s;
  }
  function pass(btn) {
    if (reduced() || btn.getAttribute("aria-busy") === "true") return;
    var s = ring(btn);
    var a = s.firstChild.animate([{ strokeDashoffset: 0 }, { strokeDashoffset: -100 }], { duration: ms("--m-pass-once", 340), easing: "linear" });
    a.onfinish = function () { s.remove(); };
  }
  function busy(btn) {
    var on = btn.getAttribute("aria-busy") === "true" && !reduced();
    var cur = btn.querySelector(":scope > .dn-ring.dn-busy");
    if (on && !cur) {
      var s = ring(btn); s.classList.add("dn-busy");
      s.firstChild.animate([{ strokeDashoffset: 0 }, { strokeDashoffset: -100 }], { duration: ms("--m-wait-turn", 1100), easing: "linear", iterations: Infinity });
    } else if (!on && cur) cur.remove();
  }
  function busyAll() { document.querySelectorAll(".dn-btn[aria-busy]").forEach(busy); }
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest(".dn-btn");
    if (b && !b.disabled) pass(b);
  });
  new MutationObserver(function (recs) {
    recs.forEach(function (r) { if (r.target.classList && r.target.classList.contains("dn-btn")) busy(r.target); });
  }).observe(root, { subtree: true, attributes: true, attributeFilter: ["aria-busy"] });
  document.addEventListener("DOMContentLoaded", busyAll);

  /* ---- the chain, by the mark's own ratios (brand/make-logos.py: r 14, stroke 9, gap 3.5, cut 1.7 strokes) */
  function chainGeometry(n, r) {
    var L = 2 * r, W = 9 / 14 * r, G = 3.5 / 9 * W, cut = 1.7 * W, pad = W / 2 + 1, cy = r + pad, step = L + r;
    function cx(i) { return pad + r + L / 2 + i * step; }
    var w = n > 0 ? cx(n - 1) + L / 2 + r + pad : 0, h = 2 * r + 2 * pad, s60 = r * Math.sin(Math.PI / 3);
    return { L: L, W: W, G: G, cut: cut, cy: cy, cx: cx, w: w, h: h, s60: s60, r: r };
  }
  function chainSvg(n, r, inside) {
    var g = chainGeometry(n, r), id = uid("dnch"), defs = "", body = "";
    function d(i) {
      var a = g.cx(i) - g.L / 2, b = g.cx(i) + g.L / 2;
      return "M" + a + " " + (g.cy - r) + " L" + b + " " + (g.cy - r) + " A" + r + " " + r + " 0 0 1 " + b + " " + (g.cy + r) + " L" + a + " " + (g.cy + r) + " A" + r + " " + r + " 0 0 1 " + a + " " + (g.cy - r) + " Z";
    }
    function hole(cid, x, y, over) {
      defs += '<clipPath id="' + cid + '"><circle cx="' + x + '" cy="' + y + '" r="' + g.cut + '"/></clipPath>';
      return '<g clip-path="url(#' + cid + ')"><path d="' + d(over) + '" fill="none" stroke="' + MASK_CUT + '" stroke-width="' + (g.W + 2 * g.G) + '"/></g>';
    }
    for (var i = 0; i < n; i++) {
      var holes = "";
      /* at the upper crossing the earlier link is on top; at the lower crossing the later one */
      if (i > 0) holes += hole(id + "u" + i, g.cx(i - 1) + g.L / 2 + r / 2, g.cy - g.s60, i - 1);
      if (i < n - 1) holes += hole(id + "l" + i, g.cx(i) + g.L / 2 + r / 2, g.cy + g.s60, i + 1);
      defs += '<mask id="' + id + "m" + i + '" maskUnits="userSpaceOnUse" x="0" y="0" width="' + g.w + '" height="' + g.h + '"><rect width="' + g.w + '" height="' + g.h + '" fill="' + MASK_SHOW + '"/>' + holes + "</mask>";
      body += '<path class="dn-lk" d="' + d(i) + '" fill="none" stroke-width="' + g.W + '" mask="url(#' + id + "m" + i + ')"/>' +
        '<path class="dn-ps" d="' + d(i) + '" pathLength="100" fill="none" stroke-width="' + g.W + '" stroke-dasharray="16 84" mask="url(#' + id + "m" + i + ')"/>';
      if (inside && inside[i]) body += '<text x="' + g.cx(i) + '" y="' + g.cy + '" font-size="' + (r * 0.74) + '">' + esc(inside[i]) + "</text>";
    }
    return { svg: '<svg viewBox="0 0 ' + g.w + " " + g.h + '" width="' + g.w + '" height="' + g.h + '" aria-hidden="true"><defs>' + defs + "</defs>" + body + "</svg>", g: g };
  }
  class DnChain extends HTMLElement {
    static get observedAttributes() { return ["links", "r", "inside", "names", "focus", "running"]; }
    connectedCallback() { moving.add(this); this._render(); }
    disconnectedCallback() { moving.delete(this); this._stop(); }
    attributeChangedCallback(name) {
      if (!this.isConnected) return;
      if (name === "running") this._motion(); else this._render();
    }
    _render() {
      this._stop();
      var n = Math.max(0, parseInt(this.getAttribute("links") || "0", 10) || 0);
      var r = Math.max(2, parseFloat(this.getAttribute("r") || "18") || 18);
      var made = chainSvg(n, r, list(this.getAttribute("inside"))), g = made.g, html = made.svg;
      var names = list(this.getAttribute("names"), "|");
      if (names.length) {
        html += '<div class="dn-names">';
        for (var j = 0; j < n; j++) html += '<span style="inset-inline-start:' + (g.cx(j) / g.w * 100) + '%">' + esc(names[j] || "") + "</span>";
        html += "</div>";
      }
      this.style.width = n ? "min(100%, " + g.w + "px)" : "0px";
      this.innerHTML = html;
      var f = this.getAttribute("focus");
      if (f !== null && f !== "") {
        var k = parseInt(f, 10);
        this.querySelectorAll(".dn-lk, .dn-ps").forEach(function (p, i) { if (Math.floor(i / 2) !== k) p.classList.add("dn-faint"); });
      }
      this._motion();
    }
    _stop() { (this._anims || []).forEach(function (a) { a.cancel(); }); this._anims = []; }
    _motion() {
      var run = this.hasAttribute("running") && !reduced();
      if (!run) { this._stop(); return; }
      if (this._anims && this._anims.length) return;
      var ps = this.querySelectorAll(".dn-ps"), n = ps.length;
      var loop = ms("--m-chain-link", 520), ho = parseFloat(css("--m-chain-handover")) || 0.42;
      var hand = ho * loop, T = (n - 1) * hand + loop + ms("--m-chain-rest", 300), out = [];
      ps.forEach(function (p, k) {
        var a = (k * hand) / T, b = (k * hand + loop) / T;
        out.push(p.animate([
          { strokeDashoffset: 0, opacity: 0, offset: 0 }, { strokeDashoffset: 0, opacity: 0, offset: Math.max(a, 0.0001) },
          { strokeDashoffset: 0, opacity: 1, offset: a + 0.0005 }, { strokeDashoffset: -100, opacity: 1, offset: b },
          { strokeDashoffset: -100, opacity: 0, offset: Math.min(b + 0.0005, 1) }, { strokeDashoffset: -100, opacity: 0, offset: 1 }
        ], { duration: T, iterations: Infinity, easing: "linear" }));
      });
      this._anims = out;
    }
    /* a link drawn as its computer joins: links up to k at full, the rest faint */
    draw(k) { this.querySelectorAll(".dn-lk").forEach(function (p, i) { p.style.opacity = i <= k ? 1 : 0.18; }); }
    /* a link that left for a moment: it shows in the colour of "off", then comes back */
    flash(k) {
      var p = this.querySelectorAll(".dn-lk")[k]; if (!p) return;
      p.classList.add("dn-gone"); setTimeout(function () { p.classList.remove("dn-gone"); }, 700);
    }
  }

  /* ---- the choice of a few: the chosen one is a link's outline that slides to it */
  class DnChoice extends HTMLElement {
    connectedCallback() {
      if (this._ready) { this._place(); return; }
      this._ready = true;
      var self = this;
      this._marker = document.createElement("span");
      this._marker.className = "dn-marker"; this._marker.setAttribute("aria-hidden", "true");
      this.insertBefore(this._marker, this.firstChild);
      this.setAttribute("role", "group");
      this.addEventListener("click", function (e) {
        var b = e.target.closest("button"); if (!b || b.parentNode !== self) return;
        self.value = b.getAttribute("data-v");
        self.dispatchEvent(new CustomEvent("change", { bubbles: true, detail: { value: self.value } }));
      });
      this.addEventListener("keydown", function (e) {
        var bs = self._buttons(), i = bs.indexOf(document.activeElement); if (i < 0) return;
        var rtl = getComputedStyle(self).direction === "rtl", step = 0;
        if (e.key === "ArrowDown" || e.key === (rtl ? "ArrowLeft" : "ArrowRight")) step = 1;
        if (e.key === "ArrowUp" || e.key === (rtl ? "ArrowRight" : "ArrowLeft")) step = -1;
        if (!step) return;
        e.preventDefault();
        var b = bs[(i + step + bs.length) % bs.length]; b.focus(); b.click();
      });
      if (window.ResizeObserver) new ResizeObserver(function () { self._place(true); }).observe(this);
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { self._place(true); });
      moving.add(this);
      this._place(true);
    }
    _buttons() { return Array.prototype.filter.call(this.children, function (c) { return c.tagName === "BUTTON"; }); }
    get value() { var b = this._buttons().filter(function (x) { return x.getAttribute("aria-pressed") === "true"; })[0]; return b ? b.getAttribute("data-v") : null; }
    set value(v) {
      this._buttons().forEach(function (x) { x.setAttribute("aria-pressed", x.getAttribute("data-v") === String(v) ? "true" : "false"); });
      this._place();
    }
    _motion() { this._place(true); }
    _place(jump) {
      var m = this._marker; if (!m) return;
      var b = this._buttons().filter(function (x) { return x.getAttribute("aria-pressed") === "true"; })[0];
      if (!b) { m.style.opacity = "0"; return; }
      var pr = this.getBoundingClientRect(), br = b.getBoundingClientRect();
      var x = br.left - pr.left - this.clientLeft, y = br.top - pr.top - this.clientTop;
      if (jump || reduced()) m.style.transition = "none";
      m.style.opacity = "1"; m.style.width = br.width + "px"; m.style.height = br.height + "px";
      m.style.transform = "translate(" + x + "px," + y + "px)";
      if (jump || reduced()) { void m.offsetWidth; m.style.transition = ""; }
    }
  }

  /* ---- the gauge: a dial that fills, a tick and words at the least useful setting */
  class DnGauge extends HTMLElement {
    static get observedAttributes() { return ["min", "max", "value", "floor", "label", "floor-label", "step"]; }
    connectedCallback() { if (!this._input) this._build(); this._sync(); }
    attributeChangedCallback(name) {
      if (!this._input) return;
      if (name === "label" || name === "floor-label") this._words(); else this._sync();
    }
    _num(a, d) { var v = parseFloat(this.getAttribute(a)); return isNaN(v) ? d : v; }
    _build() {
      var self = this, id = uid("dngl");
      this.innerHTML = '<label class="dn-gauge-label" for="' + id + '"></label><div class="dn-slot"><input class="dn-dial" type="range" id="' + id + '"><span class="dn-floor" aria-hidden="true"><i></i><span></span></span></div>';
      this._input = this.querySelector("input");
      this._input.addEventListener("input", function () { self.setAttribute("value", self._input.value); });
      this._words();
    }
    _words() {
      this.querySelector(".dn-gauge-label").textContent = this.getAttribute("label") || "";
      var fl = this.getAttribute("floor-label") || "";
      this.querySelector(".dn-floor span").textContent = fl;
      if (fl) this._input.setAttribute("aria-description", fl); else this._input.removeAttribute("aria-description");
    }
    _sync() {
      var min = this._num("min", 0), max = this._num("max", 10), step = this._num("step", 1);
      if (max <= min) max = min + 1;
      var v = Math.min(max, Math.max(min, this._num("value", min))), fl = Math.min(max, Math.max(min, this._num("floor", min)));
      var i = this._input; i.min = min; i.max = max; i.step = step;
      if (String(i.value) !== String(v)) i.value = v;
      i.style.setProperty("--f", (v - min) / (max - min));
      this.querySelector(".dn-floor").style.setProperty("--fl", (fl - min) / (max - min));
      this.querySelector(".dn-floor").hidden = !this.hasAttribute("floor");
    }
    get value() { return parseFloat(this._input ? this._input.value : this.getAttribute("value")); }
    set value(v) { this.setAttribute("value", v); }
  }

  /* ---- a model's parts: lit where held */
  class DnParts extends HTMLElement {
    static get observedAttributes() { return ["count", "on", "half", "label"]; }
    connectedCallback() { this._render(); }
    attributeChangedCallback() { if (this.isConnected) this._render(); }
    _render() {
      var n = Math.max(0, parseInt(this.getAttribute("count") || "10", 10) || 0);
      var on = list(this.getAttribute("on")).map(Number), half = list(this.getAttribute("half")).map(Number), h = "";
      for (var i = 0; i < n; i++) h += '<i class="' + (on.indexOf(i) >= 0 ? "dn-on" : half.indexOf(i) >= 0 ? "dn-half" : "") + '"></i>';
      this.innerHTML = h;
      var label = this.getAttribute("label");
      if (label) { this.setAttribute("role", "img"); this.setAttribute("aria-label", label); } else this.setAttribute("aria-hidden", "true");
    }
  }

  /* ---- the logo: the approved files, and the light that runs round the mark while work passes */
  class DnLogo extends HTMLElement {
    static get observedAttributes() { return ["light"]; }
    connectedCallback() {
      if (!this._w) {
        var B = window.DN_BRAND || {};
        var w = document.createElement("span"); w.className = "dn-logo-w";
        w.innerHTML = '<img class="dn-day" alt="DeepNile" src="' + B.logoDay + '"><img class="dn-night" alt="DeepNile" src="' + B.logoNight + '">' +
          (B.light || "").split(B.uid).join(uid("dnlp"));
        this.appendChild(w); this._w = w;
      }
      moving.add(this); this._motion();
    }
    disconnectedCallback() { moving.delete(this); this._stop(); }
    attributeChangedCallback() { if (this._w) this._motion(); }
    _stop() { (this._anims || []).forEach(function (a) { a.cancel(); }); this._anims = []; }
    _motion() {
      if (!this.hasAttribute("light") || reduced()) { this._stop(); return; }
      if (this._anims && this._anims.length) return;
      var link = ms("--m-light-link", 420), T = 4 * link + ms("--m-light-rest", 900), out = [];
      this.querySelectorAll(".dn-lpass .dn-lnk").forEach(function (p, k) {
        var a = (k * link) / T, b = ((k + 1) * link) / T;
        out.push(p.animate([
          { strokeDashoffset: 0, opacity: 0, offset: 0 }, { strokeDashoffset: 0, opacity: 0, offset: Math.max(a, 0.0001) },
          { strokeDashoffset: 0, opacity: 1, offset: a + 0.0005 }, { strokeDashoffset: -100, opacity: 1, offset: b },
          { strokeDashoffset: -100, opacity: 0, offset: Math.min(b + 0.0005, 1) }, { strokeDashoffset: -100, opacity: 0, offset: 1 }
        ], { duration: T, iterations: Infinity, easing: "linear" }));
      });
      this._anims = out;
    }
  }

  /* ---- the send button's two drawings: send, and stop in the same place (DS-20) */
  var SEND = '<svg class="dn-arrow" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8h10M9 4l4 4-4 4"/></svg>';
  var STOP = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="4" y="4" width="8" height="8" rx="2" fill="currentColor"/></svg>';
  function send(btn, stop, words) {
    btn.innerHTML = stop ? STOP : SEND;
    btn.setAttribute("data-state", stop ? "stop" : "send");
    if (words) btn.setAttribute("aria-label", words);
  }

  customElements.define("dn-icon", DnIcon);
  customElements.define("dn-chain", DnChain);
  customElements.define("dn-choice", DnChoice);
  customElements.define("dn-gauge", DnGauge);
  customElements.define("dn-parts", DnParts);
  customElements.define("dn-logo", DnLogo);

  /* dn-mark: the mark alone. open(): its four links drawn in the chain's order (top, right, bottom, left), 420 ms
     each, 140 ms apart from 300 ms; at 1.3 s one pass runs round them, 180 ms a link (design spec 9d). The attribute
     light: the light's loop while work goes on, as dn-logo's. With "reduce motion" it is simply there. */
  class DnMark extends HTMLElement {
    static get observedAttributes() { return ["light"]; }
    connectedCallback() {
      if (!this._w) {
        var B = window.DN_BRAND || {}, id = uid("dnmk");
        this.innerHTML = '<svg class="dn-mark-base" viewBox="0 0 128 128" aria-hidden="true">' + (B.mark || "").split(B.uid).join(id + "b") + "</svg>" +
          '<svg class="dn-mark-pass" viewBox="0 0 128 128" aria-hidden="true">' + (B.mark || "").split(B.uid).join(id + "p") + "</svg>";
        this.setAttribute("role", "img"); this.setAttribute("aria-label", "DeepNile");
        this._w = true;
      }
      moving.add(this); this._light();
    }
    disconnectedCallback() { moving.delete(this); this._stopLight(); }
    attributeChangedCallback() { if (this._w) this._light(); }
    open() {
      var base = this.querySelectorAll(".dn-mark-base .dn-lnk"), pass = this.querySelectorAll(".dn-mark-pass .dn-lnk");
      if (reduced()) { base.forEach(function (p) { p.style.strokeDashoffset = 0; }); return; }
      base.forEach(function (p, k) {
        p.style.strokeDashoffset = 100;
        p.animate([{ strokeDashoffset: 100 }, { strokeDashoffset: 0 }], { duration: 420, delay: 300 + k * 140, easing: "cubic-bezier(.65,0,.35,1)", fill: "forwards" });
      });
      pass.forEach(function (p, k) {
        p.animate([{ strokeDashoffset: 0, opacity: 1 }, { strokeDashoffset: -100, opacity: 1 }], { duration: 180, delay: 1300 + k * 180, easing: "linear" });
      });
    }
    _stopLight() { (this._anims || []).forEach(function (a) { a.cancel(); }); this._anims = []; }
    _light() {
      if (!this.hasAttribute("light") || reduced()) { this._stopLight(); return; }
      if (this._anims && this._anims.length) return;
      var link = ms("--m-light-link", 420), T = 4 * link + ms("--m-light-rest", 900), out = [];
      this.querySelectorAll(".dn-mark-pass .dn-lnk").forEach(function (p, k) {
        var a = (k * link) / T, b = ((k + 1) * link) / T;
        out.push(p.animate([
          { strokeDashoffset: 0, opacity: 0, offset: 0 }, { strokeDashoffset: 0, opacity: 0, offset: Math.max(a, 0.0001) },
          { strokeDashoffset: 0, opacity: 1, offset: a + 0.0005 }, { strokeDashoffset: -100, opacity: 1, offset: b },
          { strokeDashoffset: -100, opacity: 0, offset: Math.min(b + 0.0005, 1) }, { strokeDashoffset: -100, opacity: 0, offset: 1 }
        ], { duration: T, iterations: Infinity, easing: "linear" }));
      });
      this._anims = out;
    }
    _motion() { this._light(); }
  }
  customElements.define("dn-mark", DnMark);


  /* ---- a menu of choices (docs/program-spec.md 57, the founder's (a) of 27 Nov): its title; each row its name, a
     "Recommended" tag on the one its owner recommends, its line; at its end the check on the chosen and its number.
     A digit picks that row as a click does (an unavailable row's does nothing), the arrows, Home and End move; Escape is
     its owner's. rows: [{name, line?, on?, off?, rec?, end?}]; opts: {rec: the tag's word, pick: function (row, i)} */
  function digitOf(e) {
    if (e.ctrlKey || e.altKey || e.metaKey) return 0;
    var m = /^(?:Digit|Numpad)([1-9])$/.exec(e.code || "");
    if (m) return +m[1];
    if (/^[1-9]$/.test(e.key || "")) return +e.key;
    var a = "\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669".indexOf(e.key || "-");
    return a >= 0 ? a + 1 : 0;
  }
  function menu(panel, title, rows, opts) {
    opts = opts || {};
    while (panel.firstChild) panel.removeChild(panel.firstChild);
    var head = document.createElement("div"); head.className = "dn-menu-title"; head.textContent = title; panel.appendChild(head);
    var made = [];
    rows.forEach(function (it, i) {
      var r = document.createElement("button"); r.type = "button"; r.className = "dn-menu-row dn-pick";
      r.setAttribute("role", "menuitemradio"); r.setAttribute("aria-checked", it.on ? "true" : "false");
      if (it.off) r.setAttribute("aria-disabled", "true");
      var top = document.createElement("span"); top.className = "dn-pick-top";
      var b = document.createElement("b"); b.textContent = it.name; top.appendChild(b);
      if (it.rec) { var g = document.createElement("span"); g.className = "dn-tag dn-rec"; g.textContent = opts.rec || "Recommended"; top.appendChild(g); }
      r.appendChild(top);
      if (it.line) { var s = document.createElement("small"); s.textContent = it.line; r.appendChild(s); }
      var end = document.createElement("span"); end.className = "dn-end dn-pick-end";
      if (it.end) { var x = document.createElement("span"); x.textContent = it.end; end.appendChild(x); }
      var ck = document.createElement("dn-icon"); ck.setAttribute("name", "check"); ck.className = "dn-check"; end.appendChild(ck);
      if (i < 9) { var k = document.createElement("kbd"); k.className = "dn-num"; k.textContent = String(i + 1); end.appendChild(k); r.setAttribute("aria-keyshortcuts", String(i + 1)); }
      r.appendChild(end);
      r.addEventListener("click", function () { if (!it.off && opts.pick) opts.pick(it, i); });
      panel.appendChild(r); made.push(r);
    });
    if (!panel._dnPick) {
      panel._dnPick = true;
      panel.addEventListener("keydown", function (e) {
        var list = [].slice.call(panel.querySelectorAll(".dn-pick"));
        if (!list.length) return;
        var d = digitOf(e);
        if (d) { e.preventDefault(); var row = list[d - 1]; if (row && row.getAttribute("aria-disabled") !== "true") row.click(); return; }
        var at = list.indexOf(document.activeElement), to = -1;
        if (e.key === "ArrowDown") to = (at + 1) % list.length;
        else if (e.key === "ArrowUp") to = at <= 0 ? list.length - 1 : at - 1;
        else if (e.key === "Home") to = 0;
        else if (e.key === "End") to = list.length - 1;
        if (to >= 0) { e.preventDefault(); list[to].focus(); }
      });
    }
    return made;
  }

  window.DN = {
    version: "kit-1",
    icons: Object.keys(ICONS),
    icon: iconSvg,
    pass: pass,
    send: send,
    reduced: reduced,
    chainGeometry: chainGeometry,
    menu: menu
  };
})();
