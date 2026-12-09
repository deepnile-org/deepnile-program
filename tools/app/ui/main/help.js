/* The place Help (docs/program-spec.md 44; design spec 9i, the founder's «Approved, build it» of 25 Nov). main.js shows
   the place; this file fills it: the check of this computer (read here, nothing sent: HP-I1), the questions, the ways
   to ask (the diagnostics file moved here from Settings), and About. It works while the engine is down (HP-I3). */
(function () {
  "use strict";
  var wv = window.chrome && window.chrome.webview;
  function t(k) { return window.DNWords ? window.DNWords(k) : k; }
  function $(id) { return document.getElementById(id); }
  function ar() { return document.documentElement.lang === "ar"; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function bdi(s) { return "<bdi>" + esc(s) + "</bdi>"; }
  function fill(k, o) { var s = esc(t(k)); Object.keys(o || {}).forEach(function (n) { s = s.split("{" + n + "}").join(o[n]); }); return s; }
  function hm(d) { return new Intl.DateTimeFormat(ar() ? "ar-EG-u-nu-latn" : "en-GB", { hour: "2-digit", minute: "2-digit" }).format(d); }

  /* a link that leaves the program: the arrow out of its box, on the kit's 20 grid (it points the way the line reads) */
  var OUT = '<svg class="hp-out" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11.5 3.5h5v5"/><path d="M16.5 3.5 9 11"/><path d="M14.5 12v3.5a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1H8"/></svg>';
  var QS = [["hp.g.share", ["q1", "q2", "q3"], "guide-sharing"], ["hp.g.priv", ["q4", "q5"], "guide-privacy"], ["hp.g.wrong", ["q6", "q7", "q8"], "guide-wrong"]];
  var S = { busy: false, at: null, eng: null, hc: null, up: null, rep: null, q: "", open: {}, diag: null, saved: "", saveBad: "", copied: false, parts: false, ran: false,
    notes: [], notesOpen: false, yes: false };

  /* ---- the check: state.get, help.check, update.get, reports.get and notices.get at once; at least a moment of "checking" */
  function noted(m) { S.notes = m.ok && m.r && Array.isArray(m.r.cuda) ? m.r.cuda : []; if (!S.notes.length) S.notesOpen = false; }   /* 97.5a CR4: empty unless the card's set is ok */
  function check() {
    if (S.busy) return;
    S.busy = true; draw();
    var t0 = Date.now();
    function done() { setTimeout(function () { S.busy = false; S.at = new Date(); S.ran = true; draw(); }, Math.max(0, 600 - (Date.now() - t0))); }
    if (DNE.state !== "up") { S.eng = S.hc = S.up = S.rep = null; noted({}); done(); return; }
    Promise.all([DNE.call("state.get"), DNE.call("help.check"), DNE.call("update.get"), DNE.call("reports.get"), DNE.call("notices.get")]).then(function (r) {
      S.eng = r[0].ok ? r[0].r : null; S.hc = r[1].ok ? r[1].r : null; S.up = r[2].ok ? r[2].r : null; S.rep = r[3].ok ? r[3].r : null; noted(r[4]);
      done();
    });
  }
  /* 97.5a: the yes names the figure shown; a figure the engine no longer holds is refused (bad_request), and the check
     that follows either answer shows the engine's own state and figure */
  function cardYes(mb) {
    if (S.yes) return;
    S.yes = true;
    DNE.call("check.card_yes", { mb: mb }).then(function () { S.yes = false; S.busy = false; check(); });
  }
  function cardOf(ck) { return ck && ck.card ? ck.card : null; }
  function getting(cs) { return fill("hp.v.cardget", { done: bdi(Math.floor(cs.done_mb || 0)), mb: bdi(cs.mb) }); }
  function gb(mb) { return mb >= 1024 ? (mb >= 10240 ? Math.round(mb / 1024) : Math.round(mb / 102.4) / 10) + " GB" : Math.round(mb) + " MB"; }
  function since(iso) {
    var d = new Date(iso); if (isNaN(d)) return "";
    var today = new Date().toDateString() === d.toDateString();
    return today ? hm(d) : new Intl.DateTimeFormat(ar() ? "ar-EG-u-nu-latn" : "en-GB", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }).format(d);
  }
  /* each row: its name, what was found, and when it needs the owner its words and at most one button */
  function rows() {
    var up = DNE.state === "up", R = [];
    var later = { dot: "grey", v: esc(t("hp.later")) };
    function add(k, o) { o.k = k; R.push(o); }
    var ck = up && S.eng && S.eng.engine ? S.eng.check || null : undefined;   /* 97.4: state.get's check, null while it runs */
    var holds = !!ck && (ck.state === "failed" || ck.state === "waiting");
    if (!up) add("engine", { dot: "warn", v: esc(t("hp.v.down")), fix: "hp.f01", btn: ["hp.b.start", function () { DNE.startEngine(); }] });
    else if (!S.eng || !S.eng.engine) add("engine", { dot: "grey", v: esc(t("hp.checking")) });   /* up, not read yet */
    else if (S.eng.engine.state === "DEGRADED" && !holds) add("engine", { dot: "warn", v: esc(t("hp.v.degraded")), fix: "hp.f08", part: S.eng.engine.what || "DeepNile" });
    else add("engine", { dot: "ok", v: fill("hp.v.engine", { t: bdi(since(S.eng.engine.since)) }) });   /* DEGRADED's CHECK is the files' row */
    if (ck === undefined) add("files", { dot: later.dot, v: later.v });
    else if (ck === null) add("files", { dot: "grey", v: esc(t("hp.checking")) });
    else if (ck.state === "failed") add("files", { dot: "warn", v: esc(t("hp.v.files.failed")), fix: "hp.f12" });
    else if (ck.state === "waiting") add("files", { dot: "warn", v: esc(t("hp.v.files.waiting")), fix: "hp.f42" });
    else if (ck.state === "off") add("files", { dot: "grey", v: esc(t("hp.v.files.off")) });
    else add("files", { dot: "ok", v: esc(t(ck.state === "repaired" ? "hp.v.files.repaired" : "hp.v.files.ok")) });
    var hc = S.hc;
    if (!up || !hc) { ["net", "link", "clock", "card", "disk", "up", "rep"].forEach(function (k) { add(k, { dot: later.dot, v: later.v }); }); return R; }
    if (hc.internet === "yes") add("net", { dot: "ok", v: esc(t("hp.v.yes")) });
    else if (hc.internet === "no") add("net", { dot: "warn", v: esc(t("hp.v.no")), fix: "hp.f02" });
    else add("net", { dot: "grey", v: esc(t("hp.v.unknown")) });
    var link = (S.eng && S.eng.children || []).filter(function (c) { return c.name === "link"; })[0];
    if (!link) add("link", { dot: "grey", v: esc(t("hp.v.nolink")) });
    else if (link.state === "UP") add("link", { dot: "ok", v: esc(t("hp.v.linkup")) });
    else if (link.state === "STARTING") add("link", { dot: "grey", v: esc(t("hp.v.linkstart")) });
    else add("link", { dot: "warn", v: esc(t("hp.v.linkdown")), fix: "hp.f08", part: t("hp.part.link") });
    if (!hc.clock) add("clock", { dot: "grey", v: esc(t("hp.v.unmeasured")) });
    else if (Math.abs(hc.clock.off_s) < 300) add("clock", { dot: "ok", v: esc(t("hp.v.right")) });
    else {
      var m = Math.round(Math.abs(hc.clock.off_s) / 60);
      add("clock", { dot: "warn", v: fill(DNCountKey(hc.clock.off_s > 0 ? "hp.v.ahead" : "hp.v.behind", m), { m: bdi(m) }), fix: "hp.f06", m: m, btn: DNE.systemLink("datetime") ? ["hp.b.datetime", function () { DNE.open("datetime"); }, true] : null });   /* section 83 */
    }
    /* 97.5a: the card's set (state.get's check.card) carries the row while it is neither none nor ok */
    var cs = cardOf(ck), named = hc.card ? fill("hp.v.card", { name: bdi(hc.card.name), d: bdi(hc.card.driver) }) : "";
    var st = cs ? cs.state : "none";
    if (st === "asking") { var mb = cs.mb; add("card", { dot: "warn", v: named, fix: "hp.f43", mb: mb, btn: ["hp.b.cardget", function () { cardYes(mb); }] }); }
    else if (st === "fetching") add("card", { dot: "grey", v: getting(cs) });
    else if (st === "waiting") add("card", { dot: "grey", v: esc(t("hp.v.cardwait")) });
    else if (st === "failed") add("card", { dot: "warn", v: named, fix: cs.why === "disk" ? "hp.f44" : "hp.f45" });
    else if (hc.card) add("card", { dot: "ok", v: named });
    else add("card", { dot: "warn", v: esc(t("hp.v.nocard")), fix: "hp.f40", btn: DNE.systemLink("driver") ? ["hp.b.driver", function () { DNE.open("driver"); }, true] : null });
    var free = hc.disk ? hc.disk.free_mb : 0;
    if (free >= 1024) add("disk", { dot: "ok", v: fill("hp.v.disk", { n: bdi(gb(free)) }) });
    else add("disk", { dot: "warn", v: fill("hp.v.disk", { n: bdi(gb(free)) }), fix: "hp.f41", n: gb(free) });
    var u = S.up;
    if (!u || u.state === "OFF") add("up", { dot: "grey", v: esc(t("hp.v.upoff")) });
    else if (u.state === "ROLLED_BACK") add("up", { dot: "warn", v: esc(t("hp.v.current")) + " " + bdi(u.current || ""), fixText: fill("up.back", { n: bdi(u.rolled_back_from || ""), v: bdi(u.current || "") }) });
    else if (u.why === "no_answer" || u.why === "refused") add("up", { dot: "warn", v: esc(t("hp.v.noanswer")), fixText: esc(t(u.why === "refused" ? "up.refused" : "up.noanswer")),
      btn: ["up.check", function () { DNE.call("update.check").then(function () { S.busy = false; check(); }); }] });
    else if (u.state === "STAGED" && u.available) add("up", { dot: "ok", v: fill("hp.v.staged", { n: bdi(u.available.version) }) });
    else add("up", { dot: "ok", v: esc(t("hp.v.current")) + " " + bdi(u.current || "") });
    var r = S.rep;
    if (!r || !r.on) add("rep", { dot: "grey", v: esc(t("hp.v.repoff")) });
    else {
      var week = new Date(Date.now() - 6 * 86400000).toISOString().slice(0, 10);
      var n = (r.sent || []).filter(function (x) { return x.day >= week; }).length;
      add("rep", { dot: "ok", v: n ? fill("hp.v.repon", { n: bdi(n) }) : esc(t("hp.v.repon0")) });
    }
    return R;
  }
  var acts = [];
  function drawCheck() {
    var c = $("hp-check"), R = rows(), bad = R.filter(function (x) { return x.dot === "warn"; }).length;
    var title = S.busy ? t("hp.busy") : !bad ? t("hp.ok") : bad === 1 ? t("hp.bad1") : t(DNCountKey("hp.badn", bad)).replace("{n}", bad);
    var dot = S.busy ? " hp-busy" : bad ? " hp-warn" : "";
    acts = [];
    var h = '<h3 class="dn-h3">' + esc(t("hp.c1")) + '</h3><div class="hp-sum" role="status"><div class="hp-sum-t"><b><i class="dn-dot hp-big' + dot + '" id="hp-sumdot"></i><span id="hp-sum">' + esc(title) +
      "</span></b><small>" + (S.busy ? esc(t("hp.busys")) : S.at ? fill("hp.when", { t: bdi(hm(S.at)) }) : "") + "</small></div>" +
      '<button type="button" class="dn-btn dn-second dn-small" id="hp-again"' + (S.busy ? " disabled" : "") + ">" + esc(t("hp.again")) + '</button></div><div class="hp-checks" id="hp-rows">';
    R.forEach(function (x) {
      var busy = S.busy && x.k !== "engine";
      h += '<div class="dn-item' + (x.dot === "warn" && !busy ? " hp-bad" : "") + '" data-k="' + x.k + '"><i class="dn-dot' + (busy ? " hp-busy" : x.dot === "warn" ? " hp-warn" : x.dot === "grey" ? " dn-not" : "") +
        '"></i><b>' + esc(t(x.k === "link" ? "hp.k.link" : "hp.k." + x.k)) + "</b><small>" + (busy ? esc(t("hp.checking")) : x.v) + "</small>";
      if (!busy && x.dot === "warn" && (x.fix || x.fixText)) {
        var words = x.fixText || fill(x.fix, { part: esc(x.part || ""), m: bdi(x.m || ""), n: bdi(x.n || ""), mb: bdi(x.mb != null ? x.mb : "") });
        h += '<div class="hp-fix"><p>' + words + "</p>";
        if (x.btn) { acts.push(x.btn[1]); h += '<button type="button" class="dn-btn dn-second dn-small" data-act="' + (acts.length - 1) + '"><span>' + esc(t(x.btn[0])) + "</span>" + (x.btn[2] ? OUT : "") + "</button>"; }
        h += "</div>";
      }
      h += "</div>";
    });
    c.innerHTML = h + "</div>";
    $("hp-again").onclick = check;
    c.querySelectorAll("[data-act]").forEach(function (b) { b.onclick = function () { acts[+b.getAttribute("data-act")](); }; });
  }
  /* drawn again on the engine's word, the focus kept where it was ("Check again", or a row's button) */
  function redrawCheck() {
    var a = document.activeElement, again = !!a && a.id === "hp-again", row = a && a.closest ? a.closest("#hp-rows [data-k]") : null, k = row ? row.getAttribute("data-k") : null;
    drawCheck();
    var f = again ? $("hp-again") : k ? document.querySelector('#hp-rows [data-k="' + k + '"] [data-act]') : null;
    if (f) f.focus();
  }

  /* ---- the questions: search in the page only (HP-I1) */
  function fold(s) { return String(s).toLowerCase().replace(/[ً-ٰٟـ]/g, "").replace(/[آأإٱ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي"); }
  function mark(text, q) {
    if (!q) return esc(text);
    var f = fold(text), i = f.indexOf(fold(q));
    return i < 0 ? esc(text) : esc(text.slice(0, i)) + "<mark>" + esc(text.slice(i, i + q.length)) + "</mark>" + esc(text.slice(i + q.length));
  }
  function drawQs() {
    var q = S.q.trim(), h = '<h3 class="dn-h3">' + esc(t("hp.c2")) + "</h3>", n = 0;
    if (q) $("place-help").setAttribute("data-searching", ""); else $("place-help").removeAttribute("data-searching");
    QS.forEach(function (g) {
      var hits = g[1].filter(function (k) { return !q || fold(t("hp." + k) + " " + t("hp.a" + k.slice(1))).indexOf(fold(q)) >= 0; });
      if (!hits.length) return;
      h += '<p class="hp-group">' + esc(t(g[0])) + "</p>";
      hits.forEach(function (k) {
        n++;
        h += '<details class="hp-q" data-q="' + k + '"' + (q || S.open[k] ? " open" : "") + "><summary><span>" + mark(t("hp." + k), q) + '</span><dn-icon name="chev"></dn-icon></summary><div class="hp-a"><p>' +
          mark(t("hp.a" + k.slice(1)), q) + '</p><button type="button" class="dn-btn dn-quiet dn-small" data-open="' + g[2] + '"><span>' + esc(t("hp.more")) + "</span>" + OUT + "</button></div></details>";
      });
    });
    if (!n) h += '<p class="hp-none" id="hp-none">' + esc(t("hp.none")).replace("{q}", bdi(q)) + "</p>";
    var c = $("hp-qs");
    c.innerHTML = h;
    c.querySelectorAll("details").forEach(function (d) { d.addEventListener("toggle", function () { if (!S.q.trim()) S.open[d.getAttribute("data-q")] = d.open; }); });
    c.querySelectorAll("[data-open]").forEach(function (b) { b.onclick = function () { DNE.open(b.getAttribute("data-open")); }; });
  }

  /* ---- Didn't find it? The diagnostics file (section 26, moved here from Settings), and the ways to ask */
  function row(title, sub, ctl) { return '<div class="dn-setting"><b>' + title + "</b><small>" + sub + '</small><span class="dn-ctl">' + ctl + "</span></div>"; }
  function btn(id, key, cls, out) { return '<button type="button" class="dn-btn ' + (cls || "dn-second") + ' dn-small" id="' + id + '"><span>' + esc(t(key)) + "</span>" + (out ? OUT : "") + "</button>"; }
  var saveWait = null;
  function askSave(name, title) {
    return new Promise(function (resolve) { saveWait = resolve; if (wv) wv.postMessage({ shell: "save_as", name: name, title: title }); else resolve({}); });
  }
  if (wv) wv.addEventListener("message", function (e) { var m = e.data; if (m && m.shell === "save_as" && saveWait) { var w = saveWait; saveWait = null; w(m); } });
  function drawAsk() {
    var up = DNE.state === "up";
    var h = '<h3 class="dn-h3">' + esc(t("hp.c3")) + "</h3>" + row(esc(t("hp.diag")), esc(t("hp.diags")), S.diag || !up ? "" : btn("dg-make", "se.h1b"));
    if (S.diag) {
      h += '<pre class="m-diag" id="dg-text" tabindex="0"></pre>' + (S.saved ? '<p class="dn-lead" role="status">' + esc(t("se.saved")).replace("{name}", bdi(S.saved)) + "</p>" : "") +
        (S.saveBad ? '<p class="dn-lead m-bad">' + esc(t(S.saveBad)) + "</p>" : "") +
        '<div class="dn-actions">' + btn("dg-save", "se.h1save", "dn-main") + btn("dg-close", "p.close", "dn-quiet") + "</div>";
    }
    h += row(esc(t("hp.comm")), esc(t("hp.comms")), btn("hp-comm", "hp.open", "", true)) +
      row(esc(t("hp.mail")), esc(t("hp.mails")), S.copied ? '<button type="button" class="dn-btn dn-second dn-small hp-copied" id="hp-copy">' + esc(t("hp.copied")) + "</button>" : btn("hp-copy", "hp.copy")) +
      row(esc(t("hp.known")), esc(t("hp.knowns")), btn("hp-status", "hp.open", "", true)) +
      row(esc(t("hp.guide")), esc(t("hp.guides")), btn("hp-guide", "hp.open", "", true));
    var c = $("hp-ask");
    c.innerHTML = h;
    var e;
    if ((e = $("dg-text"))) e.textContent = S.diag.text;
    if ((e = $("dg-make"))) e.onclick = function () { DNE.call("diag.make").then(function (m) { if (m.ok) { S.diag = m.r; S.saved = ""; S.saveBad = ""; drawAsk(); } }); };
    if ((e = $("dg-close"))) e.onclick = function () { DNE.call("diag.drop", { id: S.diag.id }); S.diag = null; S.saved = ""; S.saveBad = ""; drawAsk(); };
    if ((e = $("dg-save"))) e.onclick = function () {
      var day = new Date().toISOString().slice(0, 10);
      askSave("DeepNile diagnostics " + day + ".txt", t("se.h1title")).then(function (r) {
        if (!r.path) return;
        DNE.call("diag.save", { id: S.diag.id, path: r.path }).then(function (m) {
          if (m.ok) { S.saved = r.path.split("\\").pop(); S.saveBad = ""; }
          else S.saveBad = m.err && m.err.d && m.err.d.why === "exists" ? "se.exists" : "p.fail";
          drawAsk();
        });
      });
    };
    $("hp-comm").onclick = function () { DNE.open("community"); };
    $("hp-status").onclick = function () { DNE.open("status"); };
    $("hp-guide").onclick = function () { DNE.open("guide"); };
    $("hp-copy").onclick = function () {
      DNE.copyAddress(); S.copied = true; drawAsk(); $("hp-copy").focus();
      setTimeout(function () { S.copied = false; if (!$("place-help").hidden) { var f = document.activeElement && document.activeElement.id === "hp-copy"; drawAsk(); if (f) $("hp-copy").focus(); } }, 1600);
    };
  }

  /* ---- About DeepNile */
  function drawAbout() {
    var v = S.eng && S.eng.engine ? S.eng.engine.version : "";
    var h = '<h3 class="dn-h3">' + esc(t("hp.c4")) + "</h3>" +
      row('<bdi dir="ltr">DeepNile <span class="hp-ver">' + esc(v) + "</span></bdi>", esc(t("hp.vers")), "") +
      row(esc(t("hp.keys")), '<span class="dn-keys"><kbd>Ctrl</kbd><kbd>/</kbd></span>', btn("hp-keys", "hp.show")) +
      row(esc(t("hp.terms")), esc(t("hp.termss")), btn("hp-legal", "hp.read", "", true)) +
      row(esc(t("hp.parts")), esc(t("hp.partss")), btn("hp-parts", S.parts ? "hp.hide" : "hp.show"));
    if (S.parts) {
      /* section 130: what DeepNile carries on this system; WebView2's SDK is Windows' frame's alone (an unknown system: left out) */
      var parts = [["hp.p.mono", "hp.l.mono"], ["hp.p.bip", "hp.l.mit"], ["hp.p.fonts", "hp.l.ofl"], ["hp.p.katex", "hp.l.mit"],
                   ["hp.p.llama", "hp.l.mit"], ["hp.p.blst", "hp.l.apache"], ["hp.p.zstd", "hp.l.bsd3"], ["hp.p.lz4", "hp.l.bsd2"]];   /* 145.2 (E.14 (m)): the network's programs' parts; each text is in the program's licenses folder */
      if (DNE.os && DNE.os() === "windows") parts.push(["hp.p.wv", "hp.l.wv"]);
      h += '<ul class="hp-parts" id="hp-list">' + parts.map(function (p) {
        return "<li><span>" + esc(t(p[0])) + "</span><small>" + esc(t(p[1])) + "</small></li>";
      }).join("");
      /* 97.5a CR4: the card's set, only while notices.get gives its texts (the set ok); "Read" unfolds them, each
         under its file's name, in a scrolled box below the line */
      if (S.notes.length) {
        h += '<li class="hp-has"><span>' + esc(t("hp.p.cuda")) + "</span><small>" + esc(t("hp.l.cuda")) + "</small>" + btn("hp-notes-b", S.notesOpen ? "hp.hide" : "hp.read");
        if (S.notesOpen) h += '<div class="m-diag hp-notes" id="hp-notes" tabindex="0" role="region" aria-label="' + esc(t("hp.p.cuda")) + '">' +
          S.notes.map(function (n) { return "<div><b>" + esc(n.file) + "</b>" + esc(n.text) + "</div>"; }).join("") + "</div>";
        h += "</li>";
      }
      h += "</ul>";
    }
    $("hp-about").innerHTML = h;
    $("hp-keys").onclick = function () { if (window.DNCommand) DNCommand.keys(); };
    $("hp-legal").onclick = function () { DNE.open("legal"); };
    $("hp-parts").onclick = function () { S.parts = !S.parts; if (!S.parts) S.notesOpen = false; drawAbout(); $("hp-parts").focus(); };
    var nb = $("hp-notes-b");
    if (nb) {
      nb.setAttribute("aria-expanded", S.notesOpen ? "true" : "false");
      if (S.notesOpen) nb.setAttribute("aria-controls", "hp-notes");
      nb.onclick = function () { S.notesOpen = !S.notesOpen; drawAbout(); $("hp-notes-b").focus(); };
    }
  }

  /* 97.5a: state.changed {check} (at each change, and at most every 2 s while the card's set is fetched) is followed while
     Help shows; the fetching figure alone is written in its place, so nothing else is drawn again under the owner */
  DNE.onEngine(function (s) {
    if (s !== "up") return;
    DNE.watch("state.watch", function (ev, d) {
      if (!d || !("check" in d) || !S.eng || !S.eng.engine) return;
      var was = cardOf(S.eng.check), now = cardOf(d.check);
      S.eng.check = d.check;
      if ($("place-help").hidden || S.busy) return;
      var v = document.querySelector('#hp-rows [data-k="card"] small');
      if (was && now && was.state === "fetching" && now.state === "fetching" && v) v.innerHTML = getting(now);
      else redrawCheck();
      if ((was && was.state === "ok") !== (now && now.state === "ok"))
        DNE.call("notices.get").then(function (m) { noted(m); if (!$("place-help").hidden) drawAbout(); });
    });
  });

  function draw() { if (!$("hp-check")) return; drawCheck(); drawQs(); drawAsk(); drawAbout(); }
  $("hp-q").addEventListener("input", function () { S.q = this.value; drawQs(); });
  window.DNHelp = {
    show: function () { draw(); check(); },          /* opened: drawn, then checked once (never in the background) */
    render: draw,
    check: check,
    question: function (k) { S.q = ""; $("hp-q").value = ""; S.open[k] = true; drawQs(); var d = document.querySelector('.hp-q[data-q="' + k + '"]'); if (d) { d.scrollIntoView({ block: "center" }); d.querySelector("summary").focus(); } },
    engine: function () { if (!$("place-help").hidden) { S.busy = false; check(); } }
  };
})();
