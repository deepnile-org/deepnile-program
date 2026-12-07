/* Sharing's dial: the disk for model parts (docs/program-spec.md 50; design spec 9b's gauge, prototype 4, approved).
   Moving it asks offer.preview (nothing saved); letting it go saves offer.set {"disk_gb"}. Models' "Change how many"
   lands here. With no catalogue it says so and shows no dial. */
(function () {
  "use strict";
  function t(k) { return window.DNWords ? window.DNWords(k) : k; }
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function bdi(s) { return "<bdi>" + esc(s) + "</bdi>"; }
  function fill(k, o) { var s = esc(t(k)); Object.keys(o || {}).forEach(function (n) { s = s.split("{" + n + "}").join(o[n]); }); return s; }
  function size(mb) { return mb >= 1024 ? (Math.round(mb / 102.4) / 10) + " GB" : (Math.max(0.1, Math.round(mb * 10) / 10)) + " MB"; }
  var S = { list: null, m: null, p: 0, prev: null, timer: 0, built: false };

  function maxP(m) { return Math.min(m.parts, 8); }   /* a run is at most 8 units (R_MAX) */
  /* the disk for p parts: the common entry and the p largest units, so any run of p fits; kept exact (the owner sees parts) */
  function gbFor(m, p) {
    if (!p) return 0;
    var us = (m.units || []).map(function (u) { return u.bytes; }).sort(function (a, b) { return b - a; }).slice(0, p);
    var mb = ((m.common_bytes || 0) + us.reduce(function (a, b) { return a + b; }, 0)) / 1048576;   /* exact bytes, not the shown MB */
    return mb / 1024 + 1e-9;
  }
  function partsFor(m, gb) {   /* the most parts a ceiling holds */
    if (gb === null || gb === undefined) return null;
    var n = 0; for (var p = 1; p <= maxP(m); p++) if (gbFor(m, p) <= gb + 1e-9) n = p;
    return n;
  }

  function load() {
    if (DNE.state !== "up") return;
    DNE.call("model.list").then(function (r) {
      S.list = r.ok ? r.r.filter(function (x) { return x.listed !== false; }) : [];
      S.m = S.list[0] || null;
      if (!S.m) { draw(); return; }
      DNE.call("offer.get").then(function (o) {
        var gb = o.ok ? o.r.disk_gb : null, p = partsFor(S.m, gb);
        if (p === null) {   /* no ceiling yet: the planner's proposal (7.1: disk_gb is the planner's until the owner moves it) */
          DNE.call("model.plan", { model: S.m.id }).then(function (pl) { preview(pl.ok ? pl.r.parts.length : 0); });
        } else preview(p);
      });
    });
  }
  function preview(p) {
    S.p = p;
    DNE.call("offer.preview", { disk_gb: gbFor(S.m, p) }).then(function (r) {
      S.prev = r.ok ? (r.r.models || []).filter(function (x) { return x.id === S.m.id; })[0] || null : null;
      draw();
    });
  }
  function save() {
    DNE.call("offer.set", { disk_gb: gbFor(S.m, S.p) });
  }

  function draw() {
    var c = $("gauge-card"); if (!c) return;
    if (!S.list) { c.innerHTML = ""; return; }
    if (!S.m) { c.innerHTML = '<h3 class="dn-h3">' + esc(t("gv.dial")) + '</h3><p class="dn-lead">' + esc(t("gv.nomodel")) + "</p>"; return; }
    var m = S.m, pv = S.prev, n = pv ? pv.parts : 0, lit = [];
    if (pv && pv.layers) {
      var lh = pv.layers.split(":").map(Number);
      (m.units || []).forEach(function (u) { if (u.lo >= lh[0] && u.hi <= lh[1]) lit.push(u.k); });
    }
    var g = c.querySelector("dn-gauge");
    if (!g) {   /* built once, so the dial keeps the pointer while it moves */
      c.innerHTML = '<dn-gauge id="gauge" min="0" step="1" floor="1"></dn-gauge><dn-parts id="gauge-parts"></dn-parts><span class="mo-main" id="gauge-line" role="status"></span><span class="mo-line" id="gauge-sub"></span>';
      g = c.querySelector("dn-gauge");
      g.addEventListener("input", function (e) {
        var v = +e.target.value; if (isNaN(v)) return;
        clearTimeout(S.timer); S.timer = setTimeout(function () { preview(v); }, 120);
      });
      g.addEventListener("change", function (e) { var v = +e.target.value; if (isNaN(v)) return; clearTimeout(S.timer); S.p = v; preview(v); save(); });
    }
    g.setAttribute("label", t("gv.dial")); g.setAttribute("floor-label", t("gv.min"));
    g.setAttribute("max", maxP(m)); g.setAttribute("value", S.p);
    var parts = $("gauge-parts"); parts.setAttribute("count", m.parts); parts.setAttribute("on", lit.join(","));
    parts.setAttribute("label", t("mo.parts").replace("{n}", lit.length).replace("{p}", m.parts));
    var line = $("gauge-line"), sub = $("gauge-sub");
    if (!S.p) { line.innerHTML = esc(t("gv.under")); sub.innerHTML = ""; return; }
    var layers = 0; (m.units || []).forEach(function (u) { if (lit.indexOf(u.k) >= 0) layers += u.hi - u.lo; });
    var all = 0; (m.units || []).forEach(function (u) { all += u.hi - u.lo; });
    line.innerHTML = fill("gv.holds", { p: bdi(n), k: bdi(m.parts), m: bdi(m.name), l: bdi(layers), L: bdi(all), g: bdi(size(pv ? pv.disk_mb : 0)) });
    var subs = [];
    if (pv && pv.on) subs.push(fill(pv.on === "card" ? "gv.memcard" : "gv.memram", { x: bdi(size(pv.mem_mb)) }));
    if (pv && n < S.p) subs.push(fill("gv.fewer", { n: bdi(n) }));
    sub.innerHTML = subs.join(" ");
  }

  /* main.js shows "What this computer gives" and calls show(); render() on a change of language */
  window.DNGauge = {
    show: load,
    render: function () { if (S.m) { var g = document.querySelector("#gauge-card dn-gauge"); if (g) { g.setAttribute("label", t("gv.dial")); g.setAttribute("floor-label", t("gv.min")); } } draw(); },
    focus: function () { load(); setTimeout(function () { var i = document.querySelector("#gauge-card input"); if (i) i.focus(); }, 400); },
    engine: function (s) { if (s !== "up") { S.list = null; S.m = null; } }
  };
  /* the page may have shown the card before this script ran (the parser yields between scripts to the frame's first
     messages): read it now in that case */
  if ($("give") && !$("give").hidden) load();
})();
