/* The place Settings as designed (docs/program-spec.md 38; design spec 9e). Each card only when its ops exist: your
   identity and its recovery words, the start at sign-in, the version, problem reports and what was agreed to (the
   diagnostics file moved to Help, section 44),
   and the removal (when the program was installed). main.js shows the place; this file fills it. */
(function () {
  "use strict";
  var wv = window.chrome && window.chrome.webview;
  function t(k) { return window.DNWords ? window.DNWords(k) : k; }
  function lang() { return document.documentElement.lang === "ar" ? "ar" : "en"; }
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function bdi(s) { return "<bdi>" + esc(s) + "</bdi>"; }
  var host = null, cards = {};
  var S = { update: null, checking: false, reports: null, owner: null, prefs: null, legal: null, version: "", installed: false, flow: null, words: [], pos: [0, 0], bad: false, done: false, copied: false, diag: null, saved: "", saveBad: "", tray: null, ucopy: null, selfup: null, uclater: false };

  /* the cards' places, whichever is drawn first: the frame's answer (the removal's) can come before the engine's */
  var ORDER = ["id", "comp", "start", "about", "privacy", "remove", "ucopy"];
  function card(id) {
    if (!cards[id]) {
      cards[id] = document.createElement("section"); cards[id].className = "dn-card"; cards[id].id = "set-" + id;
      var at = null;
      for (var i = ORDER.indexOf(id) + 1; i > 0 && i < ORDER.length && !at; i++) at = cards[ORDER[i]] || null;
      host.insertBefore(cards[id], at);
    }
    return cards[id];
  }
  function row(title, sub, ctl, na) {
    return '<div class="dn-setting' + (na ? " is-na" : "") + '"><b>' + esc(t(title)) + "</b><small>" + sub + '</small><span class="dn-ctl">' + ctl + "</span></div>";
  }
  function btn(id, key, cls) { return '<button type="button" class="dn-btn ' + (cls || "dn-quiet") + ' dn-small" id="' + id + '">' + esc(t(key)) + "</button>"; }

  /* ---- your identity and its recovery words (38) */
  function identity() {
    var c = card("id"), o = S.owner;
    if (!o || o.state !== "home") { c.hidden = true; return; }
    c.hidden = false;
    var h = '<h3 class="dn-h3">' + esc(t("se.id")) + '</h3><p class="dn-lead">' + esc(t("se.ids")) + "</p>";
    if (!S.flow) {
      var ok = o.recovery === "confirmed";
      var state = ok ? '<span class="m-state"><i class="m-dot"></i><span>' + esc(t("se.wok")) + "</span></span>" : '<span class="m-state is-bad"><i class="m-dot"></i><span>' + esc(t("se.wskip")) + "</span></span>";
      var ch = o.change && (o.change.state === "waiting" || o.change.state === "checking") ? o.change : null;   /* section 135: new words that wait their two days; P142: or whose two days have passed while the other computers are heard */
      h += row("se.words", state, ch ? "" : ok ? btn("w-new", "se.wnew") : btn("w-now", "se.wnow", "dn-main"));
      if (ch) h += '<div class="dn-warn" id="w-wait"><p>' + (ch.state === "checking" ? esc(t("rn.check")) : esc(t(ch.mine ? "se.wait" : "se.waito")).replace("{when}", bdi(changeDay(ch)))) + "</p>" +
        (ok ? '<p class="dn-hint" id="w-foundh">' + esc(t("se.wfounds")) + "</p>" : "") + '<div class="dn-actions">' + btn("w-stop", "rn.stop", "dn-second") + (ok ? btn("w-found", "se.wfound") : "") + "</div></div>";   /* P142: with the current words, new ones at once; the waiting change is stopped first */
      if (S.later) h += '<p class="m-okline"><i class="m-dot"></i>' + esc(t("se.laterok")) + "</p>";
      if (S.fail) h += '<p class="m-bad" role="alert">' + esc(t(S.fail)) + "</p>";
      if (S.done) h += '<p class="m-okline"><i class="m-dot"></i>' + esc(t("se.done")) + "</p>";
      c.innerHTML = h;
      var e;
      if ((e = $("w-new"))) e.onclick = function () { S.done = false; S.fail = null; S.flow = "type"; S.bad = false; identity(); var f = $("w-in"); if (f) f.focus(); };
      if ((e = $("w-now"))) e.onclick = function () { S.done = false; renew(null); };
      if ((e = $("w-found"))) e.onclick = function () { S.done = false; S.fail = null; S.later = false; S.flow = "type"; S.bad = false; identity(); var f = $("w-in"); if (f) f.focus(); };
      var sb = $("w-stop");
      if (sb) sb.onclick = function () { sb.disabled = true; DNE.call("id.recovery.stop").then(function () { S.later = false; endWords(); }); };
      return;
    }
    if (S.flow === "type") {
      h += '<h4 class="dn-h3">' + esc(t("se.nt")) + '</h4><p class="dn-lead">' + esc(t("se.ns")) + "</p>" +
        '<input class="dn-field" id="w-in" dir="ltr" spellcheck="false" autocomplete="off" autocapitalize="off" placeholder="' + esc(t("se.nph")) + '">' +
        '<p class="dn-hint" id="w-count"></p>' + (S.bad ? '<p class="dn-lead m-bad">' + esc(t("se.nbad")) + "</p>" : "") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-main" id="w-go" disabled>' + esc(t("se.ngo")) + "</button>" + btn("w-cancel", "se.ncancel") + (o.change ? "" : btn("w-lost", "se.nlost")) + "</div>";   /* P142: while a change waits, only the current words make another */
      c.innerHTML = h;
      var inp = $("w-in"), count = function () { var n = inp.value.trim().split(/\s+/).filter(Boolean).length; $("w-count").innerHTML = esc(t("se.ncount")).replace("{n}", bdi(n)); $("w-go").disabled = n !== 24; };
      count(); inp.oninput = count;
      $("w-go").onclick = function () { var v = inp.value; inp.value = ""; renew(v); };
      $("w-cancel").onclick = function () { S.flow = null; identity(); };
      if ($("w-lost")) $("w-lost").onclick = function () { S.flow = "lost"; identity(); };
      return;
    }
    if (S.flow === "lost") {
      h += '<h4 class="dn-h3">' + esc(t("se.lt")) + '</h4><div class="dn-warn"><p>' + esc(t(o.alone ? "se.lsolo" : "se.ls")) + "</p>" +
        (S.lostFail ? '<p class="m-bad" role="alert">' + esc(t(S.lostFail)) + "</p>" : "") +
        '<div class="dn-actions">' + btn("w-lostgo", o.alone ? "se.lgo1" : "se.lgo", "dn-main") + btn("w-back", "se.ncancel") + "</div></div>";
      c.innerHTML = h;
      $("w-back").onclick = function () { S.flow = "type"; S.lostFail = null; identity(); };
      $("w-lostgo").onclick = function () { S.lostFail = null; renew(null, true); };
      return;
    }
    if (S.flow === "words") {
      h += '<h4 class="dn-h3">' + esc(t("se.nt")) + "</h4>" + (o.recovery === "skipped" ? '<p class="dn-lead">' + esc(t("se.skipnote")) + "</p>" : '<p class="dn-lead">' + esc(t("se.keep")) + "</p>") +
        '<p class="dn-lead">' + esc(t("wd.s")) + '</p><div id="w-body"><ol class="m-words" id="w-list">' + S.words.map(function (w) { return "<li>" + esc(w) + "</li>"; }).join("") + "</ol>" +
        (S.copied ? '<p class="dn-lead" role="status">' + esc(t("wd.copied")) + "</p>" : "") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-main" id="w-wrote">' + esc(t("wd.go")) + "</button>" + btn("w-copy", "wd.copy") + btn("w-sheet", "wd.sheet") + btn("w-drop", "se.ncancel") + "</div></div>";
      c.innerHTML = h;
      $("w-wrote").onclick = function () { var a = 1 + Math.floor(Math.random() * 24), b; do { b = 1 + Math.floor(Math.random() * 24); } while (b === a); S.pos = a < b ? [a, b] : [b, a]; S.flow = "ask"; S.bad = false; identity(); };
      $("w-copy").onclick = function () { DNE.copySecret(S.words.join(" ")).then(function (m) { S.copied = !!m.ok; identity(); }); };
      $("w-sheet").onclick = function () { DNSheet.panel($("w-body"), t, function () { identity(); }); };
      $("w-drop").onclick = function () { DNE.call("id.recovery.cancel").then(endWords); };
      return;
    }
    if (S.flow === "ask") {
      h += '<h4 class="dn-h3">' + esc(t("se.nt")) + '</h4><p class="dn-label">' + esc(t("wd.ask")).replace("{a}", bdi(S.pos[0])).replace("{b}", bdi(S.pos[1])) + "</p>" +
        '<div class="m-ask-row"><input class="dn-field" id="w-a" dir="ltr" spellcheck="false" autocomplete="off"><input class="dn-field" id="w-b" dir="ltr" spellcheck="false" autocomplete="off"></div>' +
        (S.bad ? '<p class="dn-lead m-bad">' + esc(t("wd.bad")) + "</p>" : "") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-main" id="w-check">' + esc(t("wd.check")) + "</button>" + btn("w-again", "wd.show") + "</div>";
      c.innerHTML = h;
      $("w-check").onclick = function () {
        DNE.call("id.recovery.check", { at: S.pos, words: [$("w-a").value, $("w-b").value] }).then(function (m) {
          if (m.ok && m.r.ok) { S.done = m.r.when !== "later"; S.later = m.r.when === "later"; endWords(); return; }
          if (!m.ok && m.err && (m.err.code === "not_available" || m.err.code === "busy")) {   /* 135.4: its node is older, or refused; P142: the real node's reasons, each with its words */
            var why = m.err.code === "busy" ? "busy" : m.err.d && m.err.d.why;
            S.fail = { node: "se.lnode", clock: "se.lclock", replaced: "se.lreplaced", busy: "se.lbusy" }[why] || "se.lfail";
            DNE.call("id.recovery.cancel").then(endWords); return;
          }
          S.bad = true; identity();
        });
      };
      $("w-again").onclick = function () { S.flow = "words"; identity(); };
    }
  }
  function changeDay(ch) {
    return new Intl.DateTimeFormat(lang() === "ar" ? "ar-EG-u-nu-latn" : "en-GB", { weekday: "long", day: "numeric", month: "long", hour: "numeric", minute: "2-digit" }).format(new Date(window.DNRecEnd || (S.changeAt || Date.now()) + ch.left_s * 1000));   /* the notice's minute, when it has one */
  }
  function renew(words, lost) {
    var a = lost ? { lost: true } : words === null ? {} : { words: words };
    S.later = false;
    DNE.call("id.recovery.renew", a).then(function (m) {
      if (lost && (!m.ok || !m.r.ok)) { S.flow = "lost"; S.lostFail = "se.lfail"; identity(); return; }
      if (!m.ok || !m.r.ok) { S.flow = "type"; S.bad = true; identity(); return; }
      return DNE.call("id.recovery.show").then(function (w) {
        S.words = w.ok ? w.r.words : []; S.flow = "words"; S.copied = false; S.bad = false;
        DNSheet.fill(S.words, t, lang());
        identity();
      });
    });
  }
  function endWords() {
    S.flow = null; S.words = []; S.copied = false;
    DNE.clearSecret(); DNSheet.clear();
    DNE.call("id.get").then(function (m) { if (m.ok) { S.owner = m.r.owner; S.changeAt = Date.now(); } identity(); });
  }

  /* ---- the start at sign-in (37), sharing before sign-in (a later version) */
  function start() {
    var c = card("start"), p = S.prefs;
    if (!p) { c.hidden = true; return; }
    c.hidden = false;
    c.innerHTML = '<h3 class="dn-h3">' + esc(t("se.start")) + "</h3>" +
      row("se.s1", esc(t("se.s1s")), '<label class="dn-switch"><input type="checkbox" role="switch" id="as-on"' + (p.autostart ? " checked" : "") + '><span class="dn-track"></span></label>') +
      row("se.s2", esc(t("se.s2s")), '<label class="dn-switch"><input type="checkbox" role="switch" disabled><span class="dn-track"></span></label>', true) +
      (S.tray === false ? '<p class="dn-lead" id="se-notray">' + esc(t(DNE.os && DNE.os() === "macos" ? "se.notray.mac" : "se.notray")) + "</p>" : "");   /* 143.8: the Mac's own words */   /* Linux: a desktop with no place for icons (program-spec 80.2); Windows never says it */
    $("as-on").setAttribute("aria-label", t("se.s1"));
    $("as-on").onchange = function () {
      var i = this, want = i.checked;
      DNE.call("prefs.set", { autostart: want }).then(function (m) { if (m.ok) S.prefs = m.r; i.checked = m.ok ? !!m.r.autostart : !want; });
    };
  }
  /* ---- the version */
  /* ---- the updates (program-spec 42.4c): the program's version, the update's state, Check now or Restart to update */
  function when(iso) {
    var d = new Date(iso); if (isNaN(d.getTime())) return "";
    var loc = lang() === "ar" ? "ar-EG-u-nu-latn" : "en-GB", now = new Date();
    if (d.toDateString() === now.toDateString()) return t("up.today").replace("{t}", new Intl.DateTimeFormat(loc, { hour: "2-digit", minute: "2-digit" }).format(d));
    return new Intl.DateTimeFormat(loc, { day: "numeric", month: "long" }).format(d);
  }
  function fill(s, map) { var h = esc(s); Object.keys(map).forEach(function (k) { h = h.replace("{" + k + "}", bdi(map[k])); }); return h; }
  function about() {
    var c = card("about"), u = S.update;
    var v = u && u.current && u.current !== "0.0.0" ? u.current : S.version;
    var st = u ? u.state : "", n = u && u.available ? u.available.version : (u ? u.to : ""), ask = u && u.mode === "ask";
    var sys = !!(u && u.by && u.by !== "self");   /* 99.6: the system's package manager installs the updates */
    var sc = sys && u.sys_check && typeof u.sys_check.version === "string" && (u.sys_check.verdict === "refused" || u.sys_check.verdict === "cannot_ask") ? u.sys_check : null;
    var line = "", ctl = "";
    var check = S.checking ? '<button type="button" class="dn-btn dn-quiet dn-small" id="up-check" disabled>' + esc(t("up.checking")) + "</button>" : btn("up-check", "up.check");
    if (!u) line = esc(t("up.never"));
    else if (sys) {
      if (u.halted) line = esc(t("up.halted"));
      else if (u.folder === "changing" && u.folder_stale) line = esc(t("up.stale"));
      else if (u.folder === "changed") { line = fill(t("up.sysready"), { n: u.folder_to || "" }); ctl = btn("up-go", "up.restart", "dn-main"); }
      else if (sc) {   /* 128.6: the system's package check kept a version out, or stopped it at the install */
        /* 131.5: dnf keeps the version out from the next run too, so the .rpm's lines are the .deb's */
        var k = sc.where === "install" ? (sc.verdict === "refused" ? "up.sysstopped" : "up.sysnocheck")
                                       : (sc.verdict === "refused" ? "up.sysrefused" : "up.syswait");
        line = fill(t(k), { n: sc.version }); ctl = check;
      }
      else { line = n && u.available ? fill(t("up.out"), { n: n }) : esc(t("up.system")); ctl = check; }
    }
    else if (st === "OFF") line = esc(t("up.off"));
    else if (st === "STAGED" && (S.selfup === "place" || S.selfup === "owner")) line = fill(t("up." + S.selfup), { n: n });   /* 124: no button (UW-I2) */
    else if (st === "STAGED") { line = fill(t(ask ? "up.readyask" : "up.ready"), { n: n }); ctl = btn("up-go", ask ? "up.install" : "up.restart", "dn-main"); }
    else if (st === "APPLYING") line = fill(t("up.applying"), { n: u.to || n });
    else if (st === "TRYING") line = fill(t("up.trying"), { v: v });
    else if (st === "ROLLED_BACK") { line = fill(t("up.back"), { n: u.rolled_back_from || "", v: v }); ctl = check; }
    else {
      if (u.why === "no_answer") line = esc(t("up.noanswer"));
      else if (u.why && u.why !== "wait_cohort") line = esc(t("up.refused"));
      else if (!u.checked) line = esc(t("up.never"));
      else line = fill(t(u.why === "wait_cohort" ? "up.turn" : "up.current"), {}).replace("{when}", esc(when(u.checked)));
      ctl = check;
    }
    var auto = !u || u.mode !== "ask";
    c.innerHTML = '<h3 class="dn-h3">' + esc(t("up.t")) + "</h3>" + row("se.u1", line, ctl).replace("DeepNile {v}", '<bdi dir="ltr">DeepNile ' + esc(v) + "</bdi>") +
      (st === "OFF" || sys ? "" : row("up.auto", esc(t("up.autos")), '<label class="dn-switch"><input type="checkbox" role="switch" id="up-auto"' + (auto ? " checked" : "") + '><span class="dn-track"></span></label>'));
    var e;
    if ((e = $("up-check")) && !S.checking) e.onclick = function () {
      S.checking = true; about();
      DNE.call("update.check").then(function (m) { S.checking = false; if (m.ok) S.update = m.r; about(); });
    };
    if ((e = $("up-go"))) e.onclick = function () {
      var b = this; b.setAttribute("aria-busy", "true");
      var go = function () { if (wv) wv.postMessage({ shell: "update_now" }); };
      if (ask && !sys) DNE.call("update.yes", { version: n }).then(function (m) { if (m.ok) { S.update = m.r; go(); } else b.removeAttribute("aria-busy"); });
      else go();
    };
    if ((e = $("up-auto"))) {
      e.setAttribute("aria-label", t("up.auto"));
      e.onchange = function () {
        var i = this, want = i.checked;
        DNE.call("prefs.set", { updates: want ? "auto" : "ask" }).then(function (m) {
          if (m.ok) S.prefs = m.r; i.checked = m.ok ? m.r.updates === "auto" : !want;
          DNE.call("update.get").then(function (g) { if (g.ok) { S.update = g.r; about(); } });
        });
      };
    }
  }
  /* ---- privacy: problem reports and what was agreed to (the diagnostics file is in Help since section 44) */
  function help() {
    var c = card("privacy");
    var agreed = S.legal && S.legal.agreed && S.legal.agreed.at ? new Intl.DateTimeFormat(lang() === "ar" ? "ar-EG-u-nu-latn" : "en-GB", { day: "numeric", month: "long", year: "numeric" }).format(new Date(S.legal.agreed.at)) : "";
    var h = '<h3 class="dn-h3">' + esc(t("se.help")) + "</h3>";
    if (S.prefs) {   /* problem reports (problems-spec 4): the switch, and exactly what was or will be sent */
      h += row("se.r1", esc(t("se.r1s")), '<label class="dn-switch"><input type="checkbox" role="switch" id="rp-on"' + (S.prefs.reports ? " checked" : "") + '><span class="dn-track"></span></label>');
      h += '<div class="dn-actions">' + btn("rp-see", S.reports ? "se.r1h" : "se.r1b") + "</div>";
      if (S.reports) {
        var q = S.reports.queued || [], d = S.reports.sent || [];
        if (!q.length && !d.length) h += '<p class="dn-lead">' + esc(t("se.r1none")) + "</p>";
        if (q.length) h += '<p class="dn-lead">' + esc(t("se.r1q")) + '</p><pre class="m-diag" id="rp-q" tabindex="0"></pre>';
        if (d.length) h += '<p class="dn-lead">' + esc(t("se.r1d")) + '</p><pre class="m-diag" id="rp-d" tabindex="0"></pre>';
      }
    }
    if (agreed) h += row("se.h2", esc(t("se.h2s")).replace("{d}", bdi(agreed)), btn("se-read", "hp.read"));   /* P138: the three texts can be read from here too */
    c.innerHTML = h;
    var e;
    if ((e = $("se-read"))) e.onclick = function () { DNE.open("legal"); };   /* as Help's Read (P138) */
    function lines(a) { return a.map(function (r) { return JSON.stringify(r, null, 1); }).join("\n\n"); }   /* exactly what is sent, a field a line */
    if ((e = $("rp-q"))) e.textContent = lines(S.reports.queued);
    if ((e = $("rp-d"))) e.textContent = lines(S.reports.sent);
    if ((e = $("rp-on"))) {
      e.setAttribute("aria-label", t("se.r1"));
      e.onchange = function () {
        var i = this, want = i.checked;
        DNE.call("prefs.set", { reports: want }).then(function (m) { if (m.ok) S.prefs = m.r; i.checked = m.ok ? !!m.r.reports : !want; if (S.reports) see(); });
      };
    }
    function see() { DNE.call("reports.get").then(function (m) { if (m.ok) { S.reports = m.r; help(); } }); }
    if ((e = $("rp-see"))) e.onclick = function () { if (S.reports) { S.reports = null; help(); } else see(); };
  }
  /* ---- the removal (36), only for a program that was installed */
  function remove() {
    var c = card("remove");
    if (!S.installed || (S.update && S.update.by && S.update.by !== "self")) { c.hidden = true; return; }   /* 99.7: the system's software center removes it */
    c.hidden = false;
    c.innerHTML = row("se.rm", esc(t("se.rms")), btn("rm-open", "se.rmb"));
    $("rm-open").onclick = function () { if (wv) wv.postMessage({ shell: "remove_open" }); };
  }
  /* ---- a copy installed for this user alone that cannot open here, removed by the system's program (120, Linux) */
  function ucopy() {
    var c = card("ucopy");
    if (!S.ucopy) { c.hidden = true; return; }
    c.hidden = false;
    if (S.ucopy === "done") { c.innerHTML = row("se.uc", esc(t("se.ucdone")) + (S.uclater ? " " + esc(t("se.uclater")) : ""), ""); return; }   /* 125 */
    c.innerHTML = row("se.uc", esc(t(S.ucopy === "bad" ? "se.ucbad" : "se.ucs")), btn("uc-remove", "se.ucb"));
    var b = $("uc-remove");
    b.disabled = S.ucopy === "wait";
    b.onclick = function () { if (!wv || S.ucopy === "wait") return; S.ucopy = "wait"; ucopy(); wv.postMessage({ shell: "remove_user_copy" }); };
  }

  /* the frame's answers: where to save, and whether this program was installed */
  var saveWait = null;
  function askSave(name, title) {
    return new Promise(function (resolve) { saveWait = resolve; if (wv) wv.postMessage({ shell: "save_as", name: name, title: title }); else resolve({}); });
  }
  if (wv) wv.addEventListener("message", function (e) {
    var m = e.data;
    if (!m || typeof m !== "object") return;
    if (m.shell === "save_as" && saveWait) { var w = saveWait; saveWait = null; w(m); }
    if (m.shell === "remove_info") {
      S.installed = !!m.installed; S.ucopy = m.user_copy ? "offer" : null;
      S.selfup = m.update === "place" || m.update === "owner" ? m.update : null;   /* 124: the Mac frame's word; an unknown one is none (UW-I1) */
      if (host) { remove(); ucopy(); about(); }
    }
    if (m.shell === "remove_user_copy") { S.ucopy = m.ok ? "done" : "bad"; S.uclater = !!(m.ok && m.search_later); if (host) ucopy(); }
    if (m.shell === "tray") { S.tray = !!m.icon; if (host) start(); }   /* the icon beside the clock, on Linux (80.2) */
  });

  /* ---- your computers (95; plan 10c), right after your identity: pair.js draws it */
  function pair() {   /* since section 132 (P134) the card itself is in My computers; one row here leads to it */
    var c = card("comp");
    c.innerHTML = row("pr.t", esc(t("se.comps")), btn("se-comp", "se.compgo", "dn-second"));
    $("se-comp").onclick = function () { if (window.DNMain) DNMain.go("computers"); };
  }

  function render() { if (!host) return; identity(); pair(); start(); about(); help(); remove(); ucopy(); }
  function show() {
    host = host || document.querySelector("#place-settings .m-cards");
    Promise.all([DNE.call("id.get"), DNE.call("prefs.get"), DNE.call("legal.get"), DNE.call("state.get"), DNE.call("update.get")]).then(function (r) {
      if (r[4] && r[4].ok) S.update = r[4].r;
      if (r[0].ok) { S.owner = r[0].r.owner; S.changeAt = Date.now(); }
      if (r[1].ok) S.prefs = r[1].r;
      if (r[2].ok) S.legal = r[2].r;
      if (r[3].ok && r[3].r.engine) S.version = r[3].r.engine.version || "";
      if (S.owner && S.owner.renewing && !S.flow) {
        DNE.call("id.recovery.show").then(function (w) { if (w.ok) { S.words = w.r.words; S.flow = "words"; DNSheet.fill(S.words, t, lang()); } render(); });
      } else render();
    });
    if (wv) wv.postMessage({ shell: "remove_info" });
  }
  window.DNSettings = { show: show, render: render, update: function (u) { S.update = u; if (host) about(); },
    change: function (ch) { if (!S.owner) return; S.owner.change = ch; S.changeAt = Date.now(); if (!ch) S.later = false; if (host && !S.flow) identity(); } };   /* section 135: the main window's word of the change */
})();
