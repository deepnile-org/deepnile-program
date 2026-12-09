/* The command menu and the list of shortcuts (docs/program-spec.md 41; design spec 9g, the founder's «موافق، ابنيه»).
   Every row runs an op the engine answers today or moves between places (CM-I1); the keys are read by their place
   (KeyboardEvent.code), so an Arabic keyboard gives the same shortcuts (CM-I2). main.js lends its places and looks
   through window.DNMain. */
(function () {
  "use strict";
  var M = window.DNMain, root = document.documentElement;
  function t(k) { return window.DNWords(k); }
  function both(k) { var v = window.DN_WORDS[k]; return v ? v[0] + " " + v[1] : k; }
  function other(k) { var v = window.DN_WORDS[k]; return v ? v[root.lang === "ar" ? 0 : 1] : ""; }
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  /* the search forgives case, Arabic's marks and its letters' common variants, and reads Arabic digits */
  function fold(s) {
    return String(s).toLowerCase().replace(/[ً-ٰٟـ]/g, "").replace(/[آأإٱ]/g, "ا")
      .replace(/ة/g, "ه").replace(/ى/g, "ي").replace(/ؤ/g, "و").replace(/ئ/g, "ي")
      .replace(/[٠-٩]/g, function (d) { return String(d.charCodeAt(0) - 0x660); }).replace(/\s+/g, " ").trim();
  }
  /* 6, 5, 4: the shown name starts with it, a word of it does, it is inside; 3, 2: the same in the other language */
  function score(name, also, q) {
    if (!q) return 1;
    var a = fold(name), b = fold(also || "");
    if (a.indexOf(q) === 0) return 6;
    if ((" " + a).indexOf(" " + q) >= 0) return 5;
    if (a.indexOf(q) >= 0) return 4;
    if (b.indexOf(q) === 0 || (" " + b).indexOf(" " + q) >= 0) return 3;
    if (b.indexOf(q) >= 0) return 2;
    return 0;
  }
  function mark(name, q) {   /* what was typed, marked on the original letters */
    if (!q) return esc(name);
    var f = "", map = [];
    for (var i = 0; i < name.length; i++) { var c = fold(name[i]); for (var j = 0; j < c.length; j++) { f += c[j]; map.push(i); } }
    var at = f.indexOf(q);
    if (at < 0) return esc(name);
    var s = map[at], e = map[at + q.length - 1] + 1;
    return esc(name.slice(0, s)) + "<mark>" + esc(name.slice(s, e)) + "</mark>" + esc(name.slice(e));
  }
  function keys(a) { return a ? '<span class="dn-keys">' + a.map(function (k) { return "<kbd>" + esc(k) + "</kbd>"; }).join("") + "</span>" : ""; }

  /* the rows: only what works now (CM-I1) */
  function rows() {
    var L = [], s = M.state();
    if (s.agreed && s.paused) L.push({ g: "cm.do", icon: "play", k: "cm.again", run: function () { M.resume(); } });
    else if (s.agreed && s.sharing) L.push({ g: "cm.do", icon: "pause", k: "cm.pause", run: function () { M.pause(3600); } });
    L.push({ g: "cm.do", icon: "panel", k: "cm.list", keys: ["Ctrl", "B"], run: function () { M.toggleList(); } });
    L.push({ g: "cm.do", icon: "keys", k: "cm.keys", keys: ["Ctrl", "/"], run: function () { openKeys(); } });
    L.push({ g: "cm.do", icon: "help", k: "cm.help", run: function () { M.go("help"); if (window.DNHelp) DNHelp.check(); } });
    var pr = window.DNPair && DNPair.row();   /* section 95, plan 10c 1: on its own computer only; opens Settings at the card */
    if (pr) L.push({ g: "cm.do", icon: "computer", k: pr, run: function () { DNPair.open(); } });
    L.push({ g: "cm.go", icon: "computer", k: "dv.t", on: s.place === "computers", run: function () { M.go("computers"); } });   /* section 132 */
    L.push({ g: "cm.go", icon: "friends", k: "fr.t", on: s.place === "friends", run: function () { M.go("friends"); } });   /* section 133 */
    if (s.credits) L.push({ g: "cm.go", icon: "credits", k: "cr.t", on: s.place === "credits", run: function () { M.go("credits"); } });   /* section 138: only while the engine answers it */
    L.push({ g: "cm.go", icon: "links", k: "mn.sharing", on: s.place === "share" && s.tab === "give", run: function () { M.go("share", "give"); } });
    if (s.agreed) L.push({ g: "cm.go", icon: "speed", k: "sv.open", on: s.place === "share" && s.tab === "now", run: function () { M.go("share", "now"); } });
    L.push({ g: "cm.go", icon: "layers", k: "mo.t", on: s.place === "models", run: function () { M.go("models"); } });
    L.push({ g: "cm.go", icon: "sliders", k: "mn.settings", keys: ["Ctrl", ","], on: s.place === "settings", run: function () { M.go("settings"); } });
    L.push({ g: "cm.go", icon: "help", k: "hp.t", keys: ["F1"], on: s.place === "help", run: function () { M.go("help"); } });
    /* Help's questions, found by their words once something is typed (44) */
    ["q1", "q2", "q3", "q4", "q5", "q6", "q7", "q8"].forEach(function (q) {
      L.push({ g: "cm.helpq", icon: "help", k: "hp." + q, line: "cm.helpq", run: function () { M.go("help"); if (window.DNHelp) DNHelp.question(q); } });
    });
    [["light", "cm.day"], ["dark", "cm.night"], ["system", "cm.sys"]].forEach(function (x) {
      if (x[0] !== s.theme) L.push({ g: "cm.look", k: x[1], run: function () { M.look(null, x[0]); } });
    });
    L.push({ g: "cm.look", k: "cm.lang", line: "cm.langs", ar: s.lang === "en", run: function () { M.look(s.lang === "ar" ? "en" : "ar", null); } });
    return L;
  }

  var Q = "", SEL = 0, ITEMS = [], BACK = null;
  function list() {
    var q = fold(Q), host = $("cm-list"), out = [];
    rows().forEach(function (c, i) { var name = t(c.k), s = score(name, both(c.k), q); if (s) out.push({ c: c, s: s, i: i, name: name }); });
    if (q) out.sort(function (a, b) { return b.s - a.s || a.i - b.i; });
    else out = out.filter(function (o) { return o.c.g !== "cm.look" && o.c.g !== "cm.helpq"; });   /* the looks and the questions wait for a word */
    ITEMS = out.map(function (o) { return o.c; });
    var h = "";
    if (!out.length) h = '<div class="cm-none"><b>' + esc(t("cm.none")) + "</b></div>";
    (q ? [null] : ["cm.do", "cm.go"]).forEach(function (g) {
      var these = out.filter(function (o) { return !g || o.c.g === g; });
      if (!these.length) return;
      if (g) h += "<h4>" + esc(t(g)) + "</h4>";
      these.forEach(function (o) {
        var c = o.c, idx = ITEMS.indexOf(c);
        var line = c.line ? t(c.line) : (q && o.s < 4 ? other(c.k) : "");   /* found by the other language's name: it shows under */
        h += '<button type="button" class="cm-row" role="option" id="cm-' + idx + '" data-i="' + idx + '">' +
          (c.icon ? '<dn-icon name="' + c.icon + '"></dn-icon>' : '<span class="cm-blank"></span>') +
          "<b" + (c.ar ? ' lang="ar"' : "") + ">" + mark(o.name, o.s >= 4 ? q : "") + "</b>" + (line ? "<small>" + esc(line) + "</small>" : "") +
          (c.on ? '<span class="cm-side">' + esc(t("cm.now")) + "</span>" : keys(c.keys)) + "</button>";
      });
    });
    host.innerHTML = h;
    host.querySelectorAll(".cm-row").forEach(function (b) {
      var i = +b.getAttribute("data-i");
      b.addEventListener("mousemove", function () { if (SEL !== i) { SEL = i; marked(); } });
      b.addEventListener("click", function () { run(i); });
    });
    host.scrollTop = 0; SEL = 0; marked();
  }
  function marked() {
    document.querySelectorAll("#cm-list .cm-row").forEach(function (b) { b.setAttribute("aria-selected", b.id === "cm-" + SEL ? "true" : "false"); });
    var s = $("cm-" + SEL);
    $("cm-q").setAttribute("aria-activedescendant", s ? s.id : "");
    if (s) s.scrollIntoView({ block: "nearest" });
  }
  function move(d) { var n = ITEMS.length; if (!n) return; SEL = (SEL + d + n) % n; marked(); }
  function run(i) { var c = ITEMS[i]; if (!c) return; close(true); c.run(); }
  function open() {
    if (!M.up()) return;
    closeKeys(true);
    var v = $("cm-veil");
    if (!v.hidden) { close(); return; }
    M.closeMenus();
    BACK = document.activeElement;
    Q = ""; var q = $("cm-q"); q.value = ""; q.placeholder = t("cm.ph");
    $("cm-foot").innerHTML = "<span>" + keys(["↑", "↓"]) + esc(t("cm.move")) + "</span><span>" + keys(["Enter"]) + esc(t("cm.run")) + "</span><span>" +
      keys(["Esc"]) + esc(t("cm.close")) + '</span><span class="cm-fill"></span><button type="button" id="cm-all">' + esc(t("cm.all")) + "</button>" + keys(["Ctrl", "/"]);
    $("cm-all").addEventListener("click", function () { close(true); openKeys(); });
    v.hidden = false;
    list();
    q.focus();
  }
  function close(keep) {
    var v = $("cm-veil");
    if (v.hidden) return;
    v.hidden = true;
    if (!keep && BACK && BACK.focus && BACK.id !== "find") BACK.focus();   /* CM-I3 */
  }
  function row(k, a) { return '<div class="cm-krow"><span>' + esc(t(k)) + "</span>" + keys(a) + "</div>"; }
  function openKeys() {
    close(true); M.closeMenus();
    var v = $("ks-veil");
    if (!BACK || $("cm-veil").contains(BACK)) BACK = document.activeElement;
    $("ks").innerHTML = '<div class="cm-khead"><h2 class="dn-h3" id="ks-t">' + esc(t("ks.t")) + '</h2><button type="button" class="cm-x" id="ks-x" aria-label="' + esc(t("cm.close")) + '" title="' + esc(t("cm.close")) + '"><dn-icon name="close"></dn-icon></button></div>' +
      '<div class="cm-kcols"><div><h3>' + esc(t("ks.any")) + "</h3>" + row("ks.cmd", ["Ctrl", "K"]) + row("tk.new", ["Ctrl", "N"]) + row("mn.settings", ["Ctrl", ","]) + row("hp.t", ["F1"]) + row("cm.list", ["Ctrl", "B"]) + row("ks.this", ["Ctrl", "/"]) + "</div>" +
      "<div><h3>" + esc(t("ks.lists")) + "</h3>" + row("ks.mv", ["↑", "↓"]) + row("ks.ch", ["Enter"]) + row("ks.cl", ["Esc"]) + "</div></div>" +
      '<p class="dn-hint">' + esc(t("ks.n1")) + " " + esc(t("ks.n2")) + "</p>";
    $("ks-x").addEventListener("click", function () { closeKeys(); });
    v.hidden = false;
    $("ks-x").focus();
  }
  function closeKeys(keep) {
    var v = $("ks-veil");
    if (v.hidden) return;
    v.hidden = true;
    if (!keep && BACK && BACK.focus && BACK.id !== "find") BACK.focus();
    BACK = null;
  }

  $("cm-q").addEventListener("input", function () { Q = this.value; list(); });
  $("cm-q").addEventListener("keydown", function (e) {
    if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
    else if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); run(SEL); }
    else if (e.key === "Tab") e.preventDefault();
  });
  $("cm-veil").addEventListener("mousedown", function (e) { if (e.target === this) close(); });
  $("ks-veil").addEventListener("mousedown", function (e) { if (e.target === this) closeKeys(); });
  /* the list's field opens the menu on a click, Enter, Space, the down arrow or the first letter typed (which goes into
     the menu's field); never on the focus alone, so a walk with Tab passes over it (MW8) */
  $("find").addEventListener("mousedown", function (e) { e.preventDefault(); open(); });
  $("find").addEventListener("keydown", function (e) {
    if (e.key === "Enter" || e.key === " " || e.key === "ArrowDown") { e.preventDefault(); open(); }
    else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); open(); Q = e.key; $("cm-q").value = e.key; list(); }
  });
  document.addEventListener("keydown", function (e) {   /* by the key's place (CM-I2) */
    if (e.key === "Escape") {
      if (!$("cm-veil").hidden) { e.preventDefault(); e.stopPropagation(); close(); return; }
      if (!$("ks-veil").hidden) { e.preventDefault(); e.stopPropagation(); closeKeys(); return; }
    }
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || !M.up()) return;
    if (e.code === "KeyK") { e.preventDefault(); open(); }
    else if (e.code === "Slash") { e.preventDefault(); if ($("ks-veil").hidden) openKeys(); else closeKeys(); }
    else if (e.code === "Comma") { e.preventDefault(); close(true); closeKeys(true); M.go("settings"); }
    else if (e.code === "KeyB") { e.preventDefault(); close(true); M.toggleList(); }
    else if (e.code === "KeyN") { e.preventDefault(); close(true); closeKeys(true); if (window.DNTalk) DNTalk.fresh(); }   /* section 53 */
  }, true);
  window.DNCommand = { open: open, keys: openKeys, close: function () { close(true); closeKeys(true); } };
})();
