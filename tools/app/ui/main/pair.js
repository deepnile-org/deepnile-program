/* Adding a computer by its 9-digit code (docs/program-spec.md 95; plan 10c; decision 267: the founder approved the
   prototype downloads\program\pair-v1.html, whose states, words, sizes and motion these are). One pairing state for
   the window, from the engine's device.pair (92): Settings' card "Your computers" (A, B1 and G6's joined form), the box
   C over the main window whatever place is open, and the first run's step B2 (firstrun.js mounts it).
   10c 7's rules: the code lives in one variable while A1 shows and only on the screen; nothing typed leaves the page but
   the nine digits, by device.pair.enter; every new and enter is a person's press; the page never cancels, retries or
   decides an end by itself. Nothing here writes to the console but an unknown why's word, alone (10c 5.3). */
(function () {
  "use strict";
  var root = document.documentElement;
  function t(k) { return window.DNWords ? window.DNWords(k) : k; }
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function reduced() { return !!(window.DN && DN.reduced && DN.reduced()); }

  /* 10c 5.3 and 95.4: each why on its side; "history" and "owner file" come on the new side only (95.4) */
  var HOME = { "wrong code": "pr.f.h.tries", "5 wrong tries": "pr.f.h.tries", "not found": "pr.f.h.expired", "not approved": "pr.f.h.notapproved",
    "expired": "pr.f.h.expired", "cancelled": "pr.c.home", "no link pairing": "pr.f.h.nolink", "peers file": "pr.f.disk", "no random source": "pr.f.random",
    "node": "pr.f.node", "node_gone": "pr.f.gone", "timeout": "pr.f.timeout", "no owner step": "pr.f.h.noown", "another owner": "pr.f.h.other",
    "owner refused": "pr.f.h.refused", "owner unanswered": "pr.f.h.unanswered", "history": "pr.f.other", "owner file": "pr.f.other" };
  var NEW = { "wrong code": "pr.f.n.wrong", "5 wrong tries": "pr.f.n.wrong", "not found": "pr.f.n.notfound", "not approved": "pr.f.n.notapproved",
    "expired": "pr.f.n.expired", "cancelled": "pr.c.new", "no link pairing": "pr.f.n.nolink", "peers file": "pr.f.disk", "no random source": "pr.f.random",
    "node": "pr.f.node", "node_gone": "pr.f.gone", "timeout": "pr.f.timeout", "no owner step": "pr.f.n.noown", "another owner": "pr.f.n.other",
    "owner refused": "pr.f.n.refused", "owner unanswered": "pr.f.n.unanswered", "history": "pr.f.n.history", "owner file": "pr.f.n.ownerfile" };
  function lineKey(side, why) { var k = (side === "home" ? HOME : NEW)[why]; return k || "pr.f.other"; }
  function unknown(side, why) {   /* 95.7: the word alone to the console; to the engine only that it happened, and the side (P91) */
    if ((side === "home" ? HOME : NEW)[why]) return;
    var w = typeof why === "string" && /^[a-z _]{1,40}$/i.test(why) ? why : "(not a word)";
    if (window.console && console.warn) console.warn("device.pair: a why this page does not know: " + w);
    if (side === "home" || side === "new") DNE.call("report.note", { kind: "page.unknown_why", part: "pair", code: side });   /* problems-spec 2: never the word (PR-I3) */
  }

  /* ---- the state: the engine's, and what this window keeps of it */
  var S = {
    up: false, sub: 0, owner: null, node: null,
    side: null, st: "idle", tries: null, dropped: 0,
    code: "", deadline: 0, left: 0, timer: 0,
    other: null, own: null,
    res: null, cleared: false, ref: "", wait: false, form: false, retype: false,
    box: false, boxAdd: false, boxSeen: false, boxBack: null, busy: {}, lost: null, focus: "", scroll: false, sayTries: false, inflight: 0,
    /* section 96 (P86), "Join my other computers instead": id.get's instead, recovery and moving; the box I; B1 on a
       home (iform); the move waiting for the owner's history key (keyWait, 96.4's last case) */
    instead: false, rec: "", moving: null, ownerT: 0, ibox: false, hist: false, iform: false, keyWait: false
  };
  var M = { card: null, cardIn: null, live: null, cardOn: false, ready: false, first: null, firstOn: false, cb: null, veil: $("pr-veil"), onMoving: [] };
  /* "leaving" (96.3 step 4): a home setting its own identity aside to join; drawn as B2's looking */
  function running(st) { return st === "showing" || st === "confirm" || st === "leaving" || st === "looking" || st === "found" || st === "pairing"; }

  /* ---- words as markup: one template, its slots filled through bdi (10c 6); "DeepNile" isolated, never mirrored */
  function h(k, map) {
    var s = esc(t(k)).replace(/DeepNile/g, '<bdi dir="ltr">DeepNile</bdi>');
    if (map) Object.keys(map).forEach(function (m) { s = s.split("{" + m + "}").join(map[m]); });
    return s;
  }
  function nameH(n) { return '<bdi class="pr-name">' + esc(n) + "</bdi>"; }   /* 10c 9.12: Open Sans, then Cairo */
  function sysH(s) { return '<bdi dir="ltr">' + esc(s) + "</bdi>"; }
  function groups(c) { return c.slice(0, 3) + " " + c.slice(3, 6) + " " + c.slice(6); }
  function mmss(s) { return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2); }
  function ticks(s) { return s.split("").map(function (c) { return '<span class="pr-tick">' + c + "</span>"; }).join(""); }
  function btn(act, k, cls, f) { return '<button type="button" class="dn-btn ' + cls + '" data-pr="' + act + '" data-f="' + (f || act) + '">' + esc(t(k)) + "</button>"; }
  function chain(focus, run) {
    return '<dn-chain links="2" r="18"' + (focus === null ? "" : ' focus="' + focus + '"') + (run ? " running" : "") + ' aria-hidden="true"></dn-chain>';
  }
  function lineP(k, role) { return '<p class="pr-line"' + (role ? ' role="' + role + '"' : "") + ">" + h(k) + "</p>"; }

  /* ---- 10c 3: screen A, the computer that approves */
  function row(b, s, act, bk, na) {
    return '<div class="dn-setting' + (na ? " dn-na" : "") + '"><b>' + esc(t(b)) + "</b><small>" + h(s) + '</small><span class="dn-ctl">' +
      '<button type="button" class="dn-btn dn-quiet dn-small" data-pr="' + act + '" data-f="row"' + (na ? " disabled" : "") + ">" + esc(t(bk)) + "</button></span></div>";
  }
  function nodeLines(where) {   /* 10c 5.4: the node starting (after a refusal) or stopped; in Settings Help's button */
    if (S.node === "starting" && S.wait) return lineP("pr.wait");
    if (S.node === "stopped") return lineP("pr.down") + (where === "set" ? '<div class="dn-actions">' + btn("help", "pr.help", "dn-quiet dn-small") + "</div>" : "");
    return "";
  }
  function result(side) {   /* a result not cleared on this side: its line's key and role, or null */
    var r = S.res;
    if (!r || r.side !== side || r.done) return null;
    if (r.why === "cancelled" && !r.live) return null;   /* A6: an old cancel is not news */
    return { key: r.key || lineKey(side, r.why), role: r.why === "cancelled" ? "status" : "alert", killed: r.why !== "cancelled" };
  }
  function idleHome() {
    var na = S.node === "none", r = result("home");
    var line = S.ref ? lineP(S.ref, "alert") : r ? lineP(r.key, r.role) : "";
    return '<p class="dn-lead">' + h("pr.lead.home") + "</p>" + line + row("pr.add", na ? "pr.na" : "pr.adds", "new", r && r.killed && !S.ref ? "pr.newcode" : "pr.getcode", na) +
      insteadRow(na) + nodeLines("set");
  }
  /* 96.3 step 1: under row A, only where id.get says instead (96.1); not where this build has no link (the enter needs it) */
  function insteadRow(na) {
    if (!S.instead || na) return "";
    return '<div class="dn-setting pr-instead"><small>' + h("pr.instead.q") + '</small><span class="dn-ctl">' +
      '<button type="button" class="dn-btn dn-quiet dn-small" data-pr="instead" data-f="instead">' + esc(t("pr.instead")) + "</button></span></div>";
  }
  /* 96.3 step 5 and 96.4: the move's own lines, from id.get's moving (pr.f.n.disk while the disk is full) */
  function movingLines() {
    var mv = S.moving;
    if (!mv) return "";
    return '<p class="dn-lead">' + h("pr.moving", { n: "<bdi>" + mv.left + "</bdi>" }) + "</p>" + (mv.disk ? lineP("pr.f.n.disk", "alert") : "");
  }
  function tries() {
    var n = S.tries;
    if (n === null) return "";   /* 92.4: the first event may come without tries_left: no line */
    if (n >= 5) return '<p class="dn-lead">' + h("pr.show.tries5") + "</p>";
    var k = n === 2 ? "pr.show.tries2" : n === 1 ? "pr.show.tries1" : "pr.show.triesn";
    return '<span class="dn-state"><i class="dn-dot pr-warn"></i><span>' + h(k, { n: "<bdi>" + n + "</bdi>" }) + '</span></span><p class="dn-lead">' + h("pr.show.notyou") + "</p>";
  }
  function triesText() { var n = S.tries; if (n === null) return ""; return n >= 5 ? t("pr.show.tries5") : n === 2 ? t("pr.show.tries2") : n === 1 ? t("pr.show.tries1") : t("pr.show.triesn").replace("{n}", n); }
  function showing() {
    var c = S.code, g = [c.slice(0, 3), c.slice(3, 6), c.slice(6)].map(function (x) { return x.split("").join(" "); });
    return '<div class="pr-pair"><span class="dn-label" tabindex="-1" data-f="label">' + esc(t("pr.show.t")) + "</span>" +
      '<div class="pr-codeline"><bdi dir="ltr" class="dn-code" aria-hidden="true">' + esc(groups(c)) + "</bdi></div>" +
      '<span class="dn-vh">' + h("pr.code.sr", { a: g[0], b: g[1], c: g[2] }) + "</span></div>" +
      chain(0, false) +
      "<p>" + h("pr.show.how") + "</p>" +
      '<div class="pr-meta"><p class="dn-lead">' + h("pr.show.time", { t: '<bdi dir="ltr" class="pr-time" data-time>' + ticks(mmss(S.left)) + "</bdi>" }) + "</p>" + tries() + "</div>" +
      '<div class="dn-actions">' + btn("cancel", "se.ncancel", "dn-quiet dn-small") + "</div>";
  }
  function question() { return h("pr.cf.t", { name: nameH(S.other[0]), system: sysH(S.other[1]) }); }
  function confirmCard() {
    return chain(0, false) + '<h4 class="dn-h3" tabindex="-1" data-f="qcard" id="pr-cq">' + question() + "</h4>" +
      '<p class="dn-lead">' + h("pr.cf.s") + "</p>" +
      '<div class="dn-actions">' + btn("yes", "pr.cf.yes", "dn-main dn-small") + btn("no", "pr.cf.no", "dn-quiet dn-small") + "</div>";
  }
  /* the box: A2's question; after "Add" pressed in it (95.9) A3, then A4 or the failure's line, as the card has them */
  function boxHTML() {
    var o = '<div class="cm-box cm-ks pr-box" role="dialog" aria-modal="true" aria-labelledby="pr-bq"';
    if (S.st === "pairing") return o + '><div class="pr-run" role="status">' + chain(null, true) + '<p class="pr-say" tabindex="-1" data-f="say" id="pr-bq">' +
      (S.other ? h("pr.pair.h", { name: nameH(S.other[0]) }) : h("pr.pair.h0")) + "</p></div></div>";
    if (S.st === "done") return o + ">" + chain(null, false) + '<p class="pr-say" id="pr-bq">' + (S.other ? h("pr.done.h", { name: nameH(S.other[0]) }) : h("pr.done.h0")) + "</p>" +
      '<div class="dn-actions">' + btn("ok-box", "pr.ok", "dn-main", "ok") + btn("another", "pr.another", "dn-quiet") + "</div></div>";
    if (S.st === "failed") { var r = result("home"); return o + '><p class="pr-line" role="' + (r ? r.role : "alert") + '" id="pr-bq">' + h(r ? r.key : "pr.f.other") + "</p>" +
      '<div class="dn-actions">' + btn("ok-box", "pr.ok", "dn-main", "ok") + "</div></div>"; }
    return o + ' aria-describedby="pr-bs">' +
      chain(0, false) + '<h2 class="dn-h3" tabindex="-1" data-f="qbox" id="pr-bq">' + question() + "</h2>" +
      '<p class="dn-lead" id="pr-bs">' + h("pr.cf.s") + "</p>" +
      '<div class="dn-actions">' + btn("yes", "pr.cf.yes", "dn-main") + btn("no", "pr.cf.no", "dn-quiet") + "</div></div>";
  }
  /* 96.3 step 2: the box I, the kit's cm-box as A2's; s2 when this computer holds a conversation or a project, s3 when
     its recovery words were shown (confirmed or unconfirmed); no button focused; Escape is its cancel */
  function iboxHTML() {
    var s = ["pr.instead.s1"].concat(S.hist ? ["pr.instead.s2"] : [], S.rec === "confirmed" || S.rec === "unconfirmed" ? ["pr.instead.s3"] : []);
    return '<div class="cm-box cm-ks pr-box" role="dialog" aria-modal="true" aria-labelledby="pr-it" aria-describedby="' + s.map(function (k, i) { return "pr-is" + i; }).join(" ") + '">' +
      chain(0, false) + '<h2 class="dn-h3" tabindex="-1" data-f="ibox" id="pr-it">' + h("pr.instead.t") + "</h2>" +
      s.map(function (k, i) { return '<p class="dn-lead" id="pr-is' + i + '">' + h(k) + "</p>"; }).join("") +
      '<div class="dn-actions">' + btn("instead-go", "pr.instead.go", "dn-main") + btn("instead-no", "se.ncancel", "dn-quiet") + "</div></div>";
  }
  function homeBody() {
    var st = S.side === "home" ? S.st : "idle";
    if (st === "showing" && S.code) return showing();
    if (st === "confirm" && S.other) return confirmCard();
    if (st === "pairing") return '<div class="pr-run" role="status">' + chain(null, true) + '<p class="pr-say" tabindex="-1" data-f="say">' + (S.other ? h("pr.pair.h", { name: nameH(S.other[0]) }) : h("pr.pair.h0")) + "</p></div>";
    if (st === "done" && S.res && S.res.done) return chain(null, false) + '<p class="pr-say">' + (S.other ? h("pr.done.h", { name: nameH(S.other[0]) }) : h("pr.done.h0")) + "</p>" +
      '<div class="dn-actions">' + btn("ok-home", "pr.ok", "dn-main dn-small", "ok") + btn("another", "pr.another", "dn-quiet dn-small") + "</div>";
    return idleHome();
  }

  /* ---- 10c 4: screen B, the new computer (Settings, and the first run's step) */
  function idleNew() {
    var na = S.node === "none";
    return '<p class="dn-lead">' + h("pr.lead.new") + "</p>" + (S.ref ? lineP(S.ref, "alert") : "") + row("pr.join", na ? "pr.na" : "pr.joins", "have", "pr.have", na) + nodeLines("set");
  }
  /* B1. In Settings on a home after pr.instead.go (iform): pr.instead.b1 under the field, and a failure that gave
     everything back says so after its own words (kept, 96.3 step 6). On a joined computer whose move waits for the
     owner's history key (keyWait): pr.f.n.history, the field, no cancel: a plain enter is the way on (96.4) */
  function form(where) {
    var first = where === "first", sm = first ? "" : " dn-small", r = result("new"), inst = !first && S.iform, wait = !first && !inst && S.keyWait;
    var line = r ? '<p class="pr-line" role="' + r.role + '">' + h(r.key) + (inst && S.res.kept === true ? " " + h("pr.instead.kept") : "") + "</p>" : wait ? lineP("pr.f.n.history", "alert") : "";
    return "<p>" + h("pr.join.how") + "</p>" + line +
      '<div class="pr-field"><label class="dn-label" for="pr-code">' + esc(t("pr.join.label")) + "</label>" +
      '<input class="dn-field dn-code-in" id="pr-code" type="text" inputmode="numeric" dir="ltr" autocomplete="off" spellcheck="false" aria-describedby="pr-hint' + (inst ? " pr-ib1" : "") + '" data-f="field">' +
      '<p class="pr-hint" id="pr-hint">' + h("pr.join.hint") + "</p></div>" + (inst ? '<p class="dn-lead" id="pr-ib1">' + h("pr.instead.b1") + "</p>" : "") + nodeLines(where) +
      '<div class="dn-actions"><button type="button" class="dn-btn dn-main' + sm + '" data-pr="join" data-f="join" disabled>' + esc(t("pr.join.go")) + "</button>" +
      (first ? btn("back", "pr.back", "dn-quiet") : wait ? "" : btn("formcancel", "se.ncancel", "dn-quiet dn-small")) + "</div>";
  }
  function newBody(where) {
    var sm = where === "first" ? "" : " dn-small", st = S.side === "new" ? S.st : "idle";
    if (st === "looking" || st === "leaving") return '<div class="pr-run" role="status">' + chain(1, true) + '<p class="pr-say" tabindex="-1" data-f="say">' + h("pr.look") + "</p></div>" +
      '<p class="dn-lead">' + h(S.dropped > 0 ? "pr.look.wrong" : "pr.look.s") + "</p>" +
      '<div class="dn-actions">' + (S.dropped > 0 ? btn("retype", "pr.retype", "dn-main" + sm) : "") + btn("cancel", "se.ncancel", "dn-quiet" + sm) + "</div>";
    if (st === "found") return chain(1, false) + '<p class="pr-say" tabindex="-1" data-f="say">' + h("pr.found") + "</p>" +
      '<p class="dn-lead">' + (S.own ? h("pr.found.name", { name: nameH(S.own[0]), system: sysH(S.own[1]) }) : h("pr.found.s")) + "</p>" +
      '<div class="dn-actions">' + btn("cancel", "se.ncancel", "dn-quiet" + sm) + "</div>";
    /* a join instead: once the node is done and this computer is its owner's, the move runs before done (96.3 step 5) */
    if (st === "pairing") return '<div class="pr-run" role="status">' + chain(null, true) + '<p class="pr-say" tabindex="-1" data-f="say">' + h("pr.pair.n") + "</p></div>" +
      (S.owner === "joined" ? movingLines() : "");
    if (st === "done" && S.res && S.res.done) return chain(null, false) + '<p class="pr-say">' + h("pr.done.n") + "</p>" +
      '<div class="dn-actions">' + (where === "first" ? btn("go", "c.go", "dn-main", "ok") : btn("ok-new", "pr.ok", "dn-main dn-small", "ok")) + "</div>";
    return null;
  }
  function newCard() {
    var b = newBody("set");
    if (b !== null) return b;
    return S.form || S.keyWait ? form("set") : idleNew();
  }
  /* which form the card has: A on the computer that approves, B on a new one, G (95.3's G6) on one that joined; a
     pairing that runs, or a result not cleared, keeps its own side's form */
  function view() {
    if (S.side && (running(S.st) || (S.res && S.res.side === S.side))) return S.side === "home" ? "A" : "B";
    if (S.res) return S.res.side === "home" ? "A" : "B";
    if (S.owner === "home" && S.iform && S.form) return "B";   /* 96.3 step 3: B1 on a home, to join instead */
    if (S.owner === "joined" && S.keyWait && S.moving) return "B";   /* 96.4's last case */
    return S.owner === "home" ? "A" : S.owner === "none" ? "B" : S.owner === "joined" ? "G" : "";
  }
  function cardHTML() {
    var v = view(), o = '<h3 class="dn-h3" id="pr-t">' + esc(t("pr.t")) + "</h3>";
    if (v === "A") return o + homeBody();
    if (v === "B") return o + newCard();
    if (v === "G") return o + '<p class="dn-lead">' + h("pr.lead.joined") + "</p>" + movingLines() + (S.ref ? lineP(S.ref, "alert") : "") + '<p class="pr-line">' + h("pr.joined.s") + "</p>";
    return "";
  }
  function firstHTML() { var b = newBody("first"); return b !== null ? b : form("first"); }

  /* ---- drawing: a mount is drawn again only when its markup changes; the field's digits are carried across */
  function paint(host, html) {
    if (!host || host._html === html) return false;
    var f = host.querySelector(".dn-code-in"), carry = f ? { v: f.value, at: f.selectionStart, focused: document.activeElement === f } : null;
    host.innerHTML = html; host._html = html;
    var g = host.querySelector(".dn-code-in");
    if (g && carry) { var d = parseCode(carry.v) || ""; setField(g, d, digitsBefore(carry.v, carry.at || 0)); if (carry.focused) g.focus(); }
    else if (g) setField(g, "", 0);
    return true;
  }
  function ours(el) {
    return !el || el === document.body || el === root || (M.card && M.card.contains(el)) || (M.first && M.first.contains(el)) || (M.veil && M.veil.contains(el));
  }
  function seen(el) { return el && el.getClientRects().length > 0; }
  function draw() {
    var ae = document.activeElement, mine = ours(ae), keep = mine && ae && ae.getAttribute ? ae.getAttribute("data-f") : null;
    var where = M.veil && M.veil.contains(ae) ? "box" : null;
    if (M.card) {
      var v = M.cardOn && M.ready ? view() : "";
      M.card.hidden = !v;
      paint(M.cardIn, v ? cardHTML() : "");
    }
    if (M.first) paint(M.first, M.firstOn && S.up ? firstHTML() : "");
    paintBox();
    Object.keys(S.busy).forEach(function (a) { document.querySelectorAll('[data-pr="' + a + '"]').forEach(function (b) { if (b.getAttribute("aria-busy") !== "true") b.setAttribute("aria-busy", "true"); }); });
    if (M.cb && M.cb.drawn) M.cb.drawn(S.side === "new" && S.st === "done" && !!(S.res && S.res.done), S.side === "new" && running(S.st));
    var target = S.focus, force = S.force; S.focus = ""; S.force = false;
    if (S.boxFocus && M.veil && !M.veil.hidden) { S.boxFocus = false; var q = M.veil.querySelector('[data-f="qbox"], [data-f="ibox"]'); if (q) q.focus(); }
    else if (mine || where || force) {
      var el = null;
      if (target) el = find(target);
      if (!el && keep && !(where && M.veil.hidden)) el = find(keep);
      if (!el && where && M.veil.hidden) { el = find("say") || find("qcard") || find("ok") || find("row") || find("field"); if (!el && S.boxBack && document.contains(S.boxBack)) el = S.boxBack; }
      if (el && document.activeElement !== el) el.focus();
      /* Settings opening (from the box's "Add another"): the card is drawn once get has answered; its focus waits for it */
      if (target && !el && M.cardOn && !M.ready) { S.focus = target; S.force = force; }
    }
    if (S.sayTries) { S.sayTries = false; say(triesText()); }
    if (S.scroll && M.card && !M.card.hidden && M.cardOn) { S.scroll = false; M.card.scrollIntoView({ block: "nearest", behavior: reduced() ? "auto" : "smooth" }); }
    tickOn();
  }
  function find(f) {   /* an element by its data-f in what is shown: the box first, then the card, then the first run */
    var hosts = [M.veil && !M.veil.hidden ? M.veil : null, M.card && !M.card.hidden && M.cardOn ? M.cardIn : null, M.first && M.firstOn ? M.first : null];
    for (var i = 0; i < hosts.length; i++) { var el = hosts[i] && hosts[i].querySelector('[data-f="' + f + '"]'); if (el && seen(el)) return el; }
    return null;
  }
  function boxOn() {
    if (!S.up || !S.box || S.side !== "home") return false;
    if (S.st === "confirm") return !!S.other;
    if (!S.boxAdd) return false;   /* 95.9: only a box whose own "Add" was pressed stays for the end */
    if (S.st === "pairing") return true;
    if (S.st === "done") return !!(S.res && S.res.done);
    return S.st === "failed" && !!result("home");
  }
  function iboxOn() { return S.up && S.ibox && !S.box && S.owner === "home" && S.instead && !running(S.st); }
  function paintBox() {
    if (!M.veil) return;
    var on = boxOn(), ion = !on && iboxOn();
    if (!on) { S.box = false; S.boxAdd = false; }
    if (!ion) S.ibox = false;
    if (!on && !ion) { if (!M.veil.hidden || M.veil._html) { M.veil.hidden = true; M.veil.innerHTML = ""; M.veil._html = ""; } return; }
    paint(M.veil, on ? boxHTML() : iboxHTML());
    M.veil.hidden = false;
  }
  function say(s) {
    var el = M.live;
    if (!el || !s || !M.cardOn) return;
    el.textContent = "";
    setTimeout(function () { el.textContent = s; }, 60);
  }
  function setBusy(act, on) {
    if (on) S.busy[act] = true; else delete S.busy[act];
    document.querySelectorAll('[data-pr="' + act + '"]').forEach(function (b) { if (on) b.setAttribute("aria-busy", "true"); else b.removeAttribute("aria-busy"); });
  }

  /* ---- the time: counted by the page from the answer's life_s or get's life_left_s; only the digits that changed
     move; at 0:00 the page waits for the engine's word (10c 3 A1, rule 6) */
  function setLife(s) { var n = +s; if (!(n >= 0)) n = 0; S.deadline = Date.now() + n * 1000; S.left = Math.floor(n); }
  function tickOn() {
    var on = S.side === "home" && S.st === "showing" && !!S.code;
    if (on && !S.timer) S.timer = setInterval(tick, 250);
    if (!on && S.timer) { clearInterval(S.timer); S.timer = 0; }
  }
  function tick() {
    var left = Math.max(0, Math.ceil((S.deadline - Date.now()) / 1000));
    if (left === S.left) return;
    var was = S.left; S.left = left;
    updateTime();
    [240, 180, 120, 60, 30].forEach(function (th) {
      if (was > th && left <= th) say(th >= 180 ? t("pr.sr.min").replace("{n}", th / 60) : th === 120 ? t("pr.sr.min2") : th === 60 ? t("pr.sr.min1") : t("pr.sr.sec"));
    });
  }
  function updateTime() {
    var s = mmss(S.left);
    document.querySelectorAll("[data-time]").forEach(function (el) {
      var sp = el.querySelectorAll(".pr-tick");
      if (sp.length !== s.length) { el.innerHTML = ticks(s); return; }
      for (var i = 0; i < s.length; i++) if (sp[i].textContent !== s.charAt(i)) {
        sp[i].textContent = s.charAt(i);
        if (!reduced()) { sp[i].classList.remove("is-new"); void sp[i].offsetWidth; sp[i].classList.add("is-new"); }
      }
    });
    if (M.cardIn) M.cardIn._html = null;   /* the markup no longer matches the last drawn: the next draw writes it whole */
  }

  /* ---- the engine's word: device.pair (92.4), from an event or get's answer */
  function apply(o, from) {
    if (!o || typeof o !== "object") return;
    var side = o.side === "home" || o.side === "new" ? o.side : null, st = typeof o.state === "string" ? o.state : "idle";
    S.side = side; S.st = st;
    if (side === "home" && st === "showing") {
      if (typeof o.tries_left === "number") { if (from === "ev" && S.tries !== null && S.tries !== o.tries_left) S.sayTries = true; S.tries = o.tries_left; }
      /* the code is held only while the card shows it (rule 1): taken from get with Settings open, never kept behind it */
      if (from === "get" && M.cardOn && typeof o.code === "string" && /^[0-9]{9}$/.test(o.code)) { S.code = o.code; setLife(o.life_left_s); }
      if (!S.code && from === "ev" && !S.inflight && M.cardOn) refresh();   /* another window made it: get gives the code and its time */
    } else {
      S.code = ""; S.tries = null;   /* rule 1: dropped at confirm and at every end */
    }
    if (side === "home" && st === "confirm" && typeof o.name === "string") S.other = [o.name, typeof o.system === "string" ? o.system : ""];
    if (side === "new" && (st === "looking" || st === "leaving")) S.dropped = +o.dropped || 0;
    if (side === "new" && from === "get" && typeof o.name === "string") S.own = [o.name, typeof o.system === "string" ? o.system : ""];
    if (side === "home" && st === "confirm" && S.other) {
      if (!S.boxSeen) { S.boxSeen = true; openBox(); }
    } else {   /* the box shuts at any other state, but A3, A4 and a failure after its own "Add" (95.9) */
      S.boxSeen = false;
      if (S.box && !(S.boxAdd && side === "home" && (st === "pairing" || st === "done" || st === "failed"))) shut(false);
    }
    if (running(st)) { S.res = null; S.cleared = false; S.ref = ""; S.lost = null; if (st !== "showing" || S.code) S.wait = false; }
    if (st === "leaving" || st === "looking" || st === "found" || st === "pairing" || st === "done") S.form = false;
    if (st === "pairing" && side === "new") pollOwner();   /* a join instead's move shows in B4 (96.3 step 5) */
    if (st === "done") {
      if (!S.cleared) S.res = { side: side, done: true, live: from === "ev" };
      if (typeof o.moved === "number") S.iform = false;   /* a join instead ended: this computer is its owner's */
      if (side === "new") S.keyWait = false;   /* the owner's history key came: the move no longer waits for it */
      S.lost = null; readOwner();   /* 10c 1: id.get again after every done */
      if (from === "ev") S.focus = "ok";
    } else if (st === "failed") {   /* A5, A6, B1 after a failure: back to idle, the other computer's name dropped (rule 7) */
      S.lost = null; S.other = null; S.own = null;
      var why = typeof o.why === "string" ? o.why : "", retyped = S.retype && side === "new" && why === "cancelled";
      S.retype = false;
      /* 96.3 steps 6 and 7: kept, everything given back (B1 to join instead again); not kept, "history": the move waits */
      if (side === "new" && o.kept === true && (retyped || !S.cleared)) S.iform = true;
      if (side === "new" && o.kept === false) { S.iform = false; if (why === "history") S.keyWait = true; }
      if (side === "new") readOwner();
      if (retyped) { S.res = null; S.form = true; S.focus = "field"; }   /* pr.retype: B1 with no line, the field focused */
      else if (!S.cleared) {
        if (from === "ev" || !(S.res && S.res.side === side && S.res.why === why)) S.res = { side: side, why: why, live: from === "ev", kept: typeof o.kept === "boolean" ? o.kept : null };
        if (from === "ev") unknown(side, why);
        if (side === "new" && !(why === "cancelled" && from !== "ev")) S.form = true;
        if (from === "ev") S.focus = side === "home" ? (S.box ? "ok" : "row") : "field";
      }
    } else if (st === "idle") {
      S.other = null; S.own = null;
    }
    if (from === "ev") {
      if (st === "showing" && S.code && S.focusShow) { S.focusShow = false; S.focus = "label"; }
      if (st === "confirm" && !S.box) S.focus = "qcard";
      if (st === "leaving" || st === "looking" || st === "found" || st === "pairing") S.focus = "say";
    }
  }
  function onEvent(ev, d) { if (ev === "device.pair") { apply(d, "ev"); draw(); } }
  function refresh() {
    if (!S.up) return Promise.resolve();
    return DNE.watch("device.pair.get", onEvent).then(function (m) {
      if (!m.ok) return;
      var old = S.sub; S.sub = m.sub;
      if (old && old !== m.sub) DNE.unwatch(old);
      if (S.lost && !running(m.r.state) && m.r.state !== "done" && m.r.state !== "failed") {   /* 95.7: the engine restarted in the middle */
        var side = S.lost; S.lost = null;
        apply({ side: side, state: "failed", why: "node_gone" }, "ev");
      } else apply(m.r, "get");
      M.ready = true;
      draw();
    });
  }
  function readOwner() {
    if (!S.up) return Promise.resolve();
    return DNE.call("id.get").then(function (m) {
      if (m.ok && m.r.owner) {
        S.owner = m.r.owner.state; S.rec = m.r.owner.recovery || ""; S.instead = m.r.instead === true;
        var mv = m.r.moving && typeof m.r.moving === "object" ? { left: Math.max(0, Math.floor(+m.r.moving.left || 0)), disk: m.r.moving.disk === true, key: m.r.moving.needs_key === true } : null;
        var was = S.moving ? S.moving.left + "/" + S.moving.disk : "";
        S.moving = mv;
        S.keyWait = !!(mv && mv.key && S.owner === "joined");   /* 96.4's last case, from the engine: after a restart too (96.5) */
        if (was !== (mv ? mv.left + "/" + mv.disk : "")) M.onMoving.forEach(function (f) { try { f(mv); } catch (x) { /* a place's own */ } });
        draw();
      }
      pollOwner();
    });
  }
  /* id.get again each second while a move is pending (96.5: no event says its count; a full disk's retry is after an
     id.get, 96.7) or a new side's pairing runs (a join instead's move starts in it) */
  function pollOwner() {
    clearTimeout(S.ownerT); S.ownerT = 0;
    if (S.up && (S.moving || (S.side === "new" && S.st === "pairing"))) S.ownerT = setTimeout(readOwner, 1000);
  }
  function nodeOf(children) {   /* 10c 5.4: no link in this build, starting (or waiting its turn), up, or stopped */
    var c = (children || []).filter(function (x) { return x && x.name === "mt-node"; })[0];
    if (!c) return "none";
    return c.state === "up" ? "up" : c.state === "starting" || c.state === "waiting" ? "starting" : "stopped";
  }
  function readNode() {
    if (!S.up) return Promise.resolve();
    return DNE.call("state.get").then(function (m) { if (m.ok) { S.node = nodeOf(m.r.children); if (S.node === "up") S.wait = false; draw(); } });
  }

  /* ---- the presses */
  function refused(m, op) {   /* 10c 5.4's refusals */
    var e = m.err || {}, why = e.d && e.d.why;
    if (e.code === "not_ready") { S.wait = true; S.focus = op === "enter" || op === "instead" ? "field" : "row"; readNode(); }
    /* a join instead no longer offered (96.1: not_home, moving, has_computers; busy renewing, answering): no words, the
       link is simply not drawn; the card as id.get now says */
    else if (op === "instead" && ((e.code === "not_available" && /^(not_home|moving|has_computers)$/.test(why || "")) || (e.code === "busy" && /^(renewing|answering)$/.test(why || "")))) {
      S.iform = false; S.form = false; S.focus = "row"; readOwner();
    }
    else if (e.code === "not_available" && why === "not_home") { S.ref = "pr.r.nothome"; S.focus = "row"; readOwner(); }
    else if (e.code === "not_available" && why === "is_home") { S.ref = "pr.r.ishome"; S.form = false; S.focus = "row"; readOwner(); }
    else if (e.code === "busy") refresh();   /* another window started one first: draw that pairing */
    else if (e.code === "bad_request") { S.res = { side: "new", why: "", key: "pr.f.other", live: true }; S.form = true; S.focus = "field"; }
    /* 96.7: a file held open, everything put back: nothing changed (the code itself was never sent) */
    else if (op === "instead" && e.code === "internal") { S.res = { side: "new", why: "", key: "pr.f.other", live: true, kept: true }; S.form = true; S.focus = "field"; }
    /* not_available "node", "no random source": the failed event's words show */
    draw();
  }
  /* a press's own watch carries its events until its answer; from then get's watch carries them (one stream, no event
     twice). With no get watch yet (the first run before the agreement had none), get's is made first, and the press's
     is kept while that fails */
  function track(p, a) {
    S.inflight++; setBusy(a, true);
    return p.then(function (m) {
      S.inflight--; setBusy(a, false);
      if (m.ok && m.sub) { var own = m.sub; if (S.sub) DNE.unwatch(own); else refresh().then(function () { if (S.sub && S.sub !== own) DNE.unwatch(own); }); }
      return m;
    });
  }
  function doNew(a) {
    if (S.node === "none" || running(S.st) || S.busy["new"] || S.busy["another"]) return;   /* never while a pairing runs (10c 6) */
    S.res = null; S.cleared = true; S.ref = ""; S.other = null; S.focusShow = true;
    track(DNE.watch("device.pair.new", onEvent), a).then(function (m) {
      if (!m.ok) { S.focusShow = false; refused(m, "new"); return; }
      if (typeof m.r.code === "string" && /^[0-9]{9}$/.test(m.r.code)) { S.code = m.r.code; setLife(m.r.life_s); }
      S.wait = false;
      if (S.side !== "home" || S.st === "idle") { S.side = "home"; S.st = "showing"; }
      if (S.st === "showing" && S.focusShow) { S.focusShow = false; S.focus = "label"; }
      draw();
    });
  }
  function doJoin(host) {
    var el = host && host.querySelector(".dn-code-in");
    if (!el || running(S.st) || S.busy.join) return;
    var d = parseCode(el.value);
    if (!d || d.length !== 9) return;
    setField(el, "", 0);   /* rule 2: emptied in the same step, before the answer comes */
    S.res = null; S.cleared = true; S.ref = "";
    var inst = S.iform && host === M.cardIn, a = inst ? { code: d, instead: true } : { code: d }; d = "";   /* 96.3 step 4 */
    track(DNE.watch("device.pair.enter", onEvent, a), "join").then(function (m) {
      if (!m.ok) { refused(m, inst ? "instead" : "enter"); return; }
      if (m.r && typeof m.r.name === "string") S.own = [m.r.name, typeof m.r.system === "string" ? m.r.system : ""];   /* 95.2 (G1) */
      S.wait = false;
      draw();
    });
    a.code = "";
  }
  function doApprove(yes) {
    if (S.side !== "home" || S.st !== "confirm" || S.busy.yes || S.busy.no) return;
    var a = yes ? "yes" : "no";
    setBusy(a, true);
    DNE.call("device.pair.approve", { yes: yes }).then(function (m) {
      setBusy(a, false);
      if (!m.ok && m.err && m.err.code === "not_ready" && !(m.err.d && m.err.d.why)) readNode();
      /* not_waiting, node: the failed event's words show (10c 5.4) */
    });
  }
  function act(a, b) {
    switch (a) {
      case "new": doNew(a); return;
      case "another":   /* from the box: the new code shows in Settings' card, the only place a code is on the screen */
        if (inBox(b)) { shut(false); S.scroll = true; if (window.DNMain) DNMain.go("computers"); }
        doNew(a); return;
      case "cancel": DNE.call("device.pair.cancel", {}); return;
      case "retype": S.retype = true; DNE.call("device.pair.cancel", {}); return;
      case "yes": if (inBox(b)) S.boxAdd = true; doApprove(true); return;   /* 95.9: the box stays for A3 and A4 */
      case "no": doApprove(false); if (inBox(b)) { shut(false); draw(); } return;   /* nothing more to see: closed at once */
      case "ok-box": boxAway(); return;
      case "ok-home": S.res = null; S.cleared = true; S.other = null; S.focus = "row"; draw(); return;
      case "ok-new": S.res = null; S.cleared = true; S.own = null; S.form = false; S.focus = "row"; readOwner(); draw(); return;
      case "have": S.ref = ""; S.res = null; S.cleared = true; S.form = true; S.focus = "field"; draw(); return;
      case "formcancel": S.focus = S.iform ? "instead" : "row"; S.form = false; S.iform = false; S.res = null; S.cleared = true; S.wait = false; readOwner(); draw(); return;
      case "instead": openIbox(); return;
      case "instead-go": S.ibox = false; S.iform = true; S.form = true; S.res = null; S.cleared = true; S.ref = ""; S.focus = "field"; draw(); return;   /* 96.3 step 3: nothing has changed yet */
      case "instead-no": iboxAway(); return;
      case "join": doJoin(b.closest(".pr-in, .pr-step")); return;
      case "go": if (M.cb && M.cb.go) M.cb.go(b); return;
      case "back": S.wait = false; S.res = null; S.cleared = true; if (M.cb && M.cb.back) M.cb.back(); return;
      case "help": if (window.DNMain) DNMain.go("help"); return;
      default: return;
    }
  }

  /* ---- the box C: over the main window whatever place is open; no button has the focus when it opens; Tab stays
     inside; Escape or a click outside closes it and answers nothing (10c 3 A2) */
  function openBox() {
    if (!M.veil) return;
    var ae = document.activeElement;
    S.boxBack = ae && !M.veil.contains(ae) ? ae : null;
    if (window.DNCommand) DNCommand.close();
    if (window.DNMain) DNMain.closeMenus();
    S.box = true; S.boxAdd = false; S.ibox = false; S.boxFocus = true;
  }
  function shut(byPerson) {
    S.box = false; S.boxAdd = false;
    if (byPerson) S.focus = "qcard";
  }
  function inBox(b) { return !!(b && M.veil && M.veil.contains(b)); }
  /* Escape, a click outside, or the box's own pr.ok: A2 answers nothing (the card keeps the question); A4 is as Done
     (the result cleared, 95.9); A3 and a failure only close (the card under it has the same state). The focus goes
     to the card if Settings shows it, else back where it was when the box opened */
  function boxAway() {
    var st = S.st;
    if (S.boxAdd && st === "done" && S.res && S.res.done) { S.res = null; S.cleared = true; S.other = null; }
    shut(false);
    S.focus = st === "confirm" ? "qcard" : st === "pairing" ? "say" : "row";
    draw();
    var ae = document.activeElement;
    if ((!ae || ae === document.body || ae === root) && S.boxBack && document.contains(S.boxBack)) S.boxBack.focus();
  }
  /* the box I (96.3 step 2): what this computer holds is read first, for s2 (conv.list, project.list) and s3 (id.get) */
  function openIbox() {
    if (!M.veil || S.box || S.ibox || running(S.st) || S.busy.instead) return;
    var ae = document.activeElement;
    S.boxBack = ae && !M.veil.contains(ae) ? ae : null;
    setBusy("instead", true);
    Promise.all([DNE.call("conv.list"), DNE.call("project.list"), readOwner()]).then(function (r) {
      setBusy("instead", false);
      var c = r[0], p = r[1];
      S.hist = !!((c.ok && c.r.convs && c.r.convs.length) || (p.ok && p.r.projects && p.r.projects.length));
      if (!S.instead || S.owner !== "home" || running(S.st) || S.box) { draw(); return; }   /* no longer offered: the link is gone */
      if (window.DNCommand) DNCommand.close();
      if (window.DNMain) DNMain.closeMenus();
      S.ibox = true; S.boxFocus = true;
      draw();
    });
  }
  function iboxAway() {   /* its cancel, Escape or a click outside: nothing changed; the focus back on the link */
    S.ibox = false; S.focus = "instead";
    draw();
    var ae = document.activeElement;
    if ((!ae || ae === document.body || ae === root) && S.boxBack && document.contains(S.boxBack)) S.boxBack.focus();
  }
  function away() { if (S.ibox && !S.box) iboxAway(); else boxAway(); }
  if (M.veil) {
    M.veil.addEventListener("mousedown", function (e) { if (e.target === M.veil) { e.preventDefault(); away(); } });
    M.veil.addEventListener("keydown", function (e) {
      if (e.key === "Tab") {   /* Tab stays among the box's own buttons (A3 has none: it stays where it is) */
        var f = Array.prototype.slice.call(M.veil.querySelectorAll("button")).filter(function (x) { return !x.disabled; }), n = f.length, i = f.indexOf(document.activeElement);
        e.preventDefault();
        if (n) f[i < 0 ? (e.shiftKey ? n - 1 : 0) : (i + (e.shiftKey ? n - 1 : 1)) % n].focus();
      } else if (e.key === "Escape") {
        e.preventDefault(); e.stopPropagation();
        away();
      }
    });
    M.veil.addEventListener("click", click);
    /* while the box asks, the window's own shortcuts wait: a dialog keeps the keyboard (aria-modal) */
    window.addEventListener("keydown", function (e) {
      if (M.veil.hidden) return;
      var mod = (e.ctrlKey || e.metaKey) && /^(KeyK|Slash|Comma|KeyB|KeyN)$/.test(e.code);
      if (mod || e.key === "F1") { e.preventDefault(); e.stopImmediatePropagation(); }
    }, true);
  }
  function click(e) {
    var b = e.target.closest && e.target.closest("[data-pr]");
    if (!b || b.disabled || b.getAttribute("aria-busy") === "true") return;
    act(b.getAttribute("data-pr"), b);
  }

  /* ---- the code's field (program-spec 10.4; 10c 4 B1): groups as typed, takes 0-9, ٠-٩ and ۰-۹, spaces and hyphens
     taken and ignored, anything else refused with no sound, a tenth digit too; a paste goes in whole or not at all;
     Backspace removes a digit, never leaves a lone space. Nothing typed is kept outside the field itself. */
  function digitOf(ch) {
    if (ch >= "0" && ch <= "9") return ch;
    var c = ch.charCodeAt(0);
    if (c >= 0x660 && c <= 0x669) return String(c - 0x660);
    if (c >= 0x6F0 && c <= 0x6F9) return String(c - 0x6F0);
    return null;
  }
  function parseCode(raw) {
    var d = "";
    for (var i = 0; i < raw.length; i++) { var ch = raw.charAt(i), n = digitOf(ch); if (n !== null) d += n; else if (ch !== " " && ch !== "-") return null; }
    return d;
  }
  function grouped(d) { return d.replace(/(\d{3})(?=\d)/g, "$1 "); }
  function caretAt(k) { return k === 0 ? 0 : k + Math.floor((k - 1) / 3); }
  function digitsBefore(raw, pos) { var n = 0; for (var i = 0; i < pos && i < raw.length; i++) if (digitOf(raw.charAt(i)) !== null) n++; return n; }
  function setField(el, d, k) {
    el.value = grouped(d);
    var p = caretAt(Math.min(k, d.length));
    if (document.activeElement === el) { try { el.setSelectionRange(p, p); } catch (x) { /* not a text field now */ } }
    el._good = el.value;
    var host = el.closest(".pr-in, .pr-step"), b = host && host.querySelector('[data-pr="join"]');
    if (b) b.disabled = d.length !== 9;
  }
  function beforeinput(e) {
    var el = e.target;
    if (!el.classList || !el.classList.contains("dn-code-in")) return;
    el._sel = [el.selectionStart, el.selectionEnd];
    if (e.inputType !== "deleteContentBackward" && e.inputType !== "deleteContentForward") return;
    e.preventDefault();
    var v = el.value, d = parseCode(v) || "", a = digitsBefore(v, el.selectionStart), b = digitsBefore(v, el.selectionEnd);
    if (a === b) { if (e.inputType === "deleteContentBackward") { if (!a) return; a -= 1; } else { if (b >= d.length) return; b += 1; } }
    setField(el, d.slice(0, a) + d.slice(b), a);
  }
  function input(e) {
    var el = e.target;
    if (!el.classList || !el.classList.contains("dn-code-in")) return;
    var raw = el.value, d = parseCode(raw);
    if (d === null || d.length > 9) {   /* refused: the field simply does not change */
      el.value = el._good || "";
      var s = el._sel || [el.value.length, el.value.length];
      try { el.setSelectionRange(s[0], s[1]); } catch (x) { /* nothing */ }
      return;
    }
    setField(el, d, digitsBefore(raw, el.selectionStart));
  }
  function keydown(e, where) {
    var host = e.currentTarget;
    if (e.key === "Enter" && e.target.classList && e.target.classList.contains("dn-code-in") && !e.isComposing) { e.preventDefault(); doJoin(host); return; }
    if (e.key !== "Escape") return;
    var done = S.res && S.res.done && S.side === S.res.side && S.st === "done";
    if (where === "set" && done) { e.preventDefault(); act(S.side === "home" ? "ok-home" : "ok-new"); return; }   /* A4, B5: as Done */
    if (done || running(S.st)) return;   /* A1, A3, B2-B4: nothing; a stray key never ends a code */
    var f = host.querySelector(".dn-code-in");
    if (!f) return;
    e.preventDefault();
    if (parseCode(f.value)) { setField(f, "", 0); f.focus(); }
    else if (where === "set") act("formcancel");   /* the first run: nothing */
  }
  function bind(host, where) {
    host.addEventListener("click", click);
    host.addEventListener("beforeinput", beforeinput);
    host.addEventListener("input", input);
    host.addEventListener("keydown", function (e) { keydown(e, where); });
  }

  /* ---- the places that show it */
  var place = $("place-computers");   /* section 132.3: the card lives in My computers since P134 */
  if (place) new MutationObserver(function () {
    var on = !place.hidden;
    if (on === M.cardOn) return;
    M.cardOn = on;
    if (!on) { M.ready = false; S.code = ""; tickOn(); if (M.cardIn) paint(M.cardIn, ""); }   /* rule 1: the code dropped when the place is left */
  }).observe(place, { attributes: true, attributeFilter: ["hidden"] });
  new MutationObserver(function () { draw(); }).observe(root, { attributes: true, attributeFilter: ["lang"] });

  DNE.onEngine(function (s) {
    var up = s === "up";
    if (up === S.up) return;
    S.up = up;
    if (!up) {
      if (running(S.st)) S.lost = S.side;   /* told after the engine comes back, if the pairing is gone (95.7) */
      S.code = ""; S.sub = 0; S.box = false; S.boxAdd = false; S.ibox = false; S.busy = {}; S.inflight = 0; M.ready = false;
      clearTimeout(S.ownerT); S.ownerT = 0;
      draw();
      return;
    }
    DNE.watch("state.watch", function (ev, d) { if (d && d.children) { var n = nodeOf(d.children); if (n !== S.node) { S.node = n; if (n === "up") S.wait = false; draw(); } } });
    Promise.all([readOwner(), readNode()]).then(function () { return refresh(); });
  });

  window.DNPair = {
    /* Settings' card (settings.js, right after "Your identity"); owner: id.get's owner, as Settings read it */
    card: function (c, owner) {
      if (!M.card || M.card !== c) {
        M.card = c;
        c.className = "dn-card pr-card";
        c.setAttribute("aria-labelledby", "pr-t");
        c.innerHTML = '<div class="pr-in"></div><p class="dn-vh" role="status" aria-live="polite"></p>';
        M.cardIn = c.firstChild; M.live = c.lastChild;
        bind(M.cardIn, "set");
      }
      /* Settings' own reading of id.get only until this page's: Settings draws again on a language or a look change
         with what it read when it opened, which a done since then has made old (G6). id.get again at every draw */
      if (owner && owner.state && S.owner === null) S.owner = owner.state;
      M.cardOn = !place || !place.hidden;
      readOwner();
      if (!M.ready) { M.card.hidden = true; refresh(); } else draw();
    },
    /* the first run's step (firstrun.js): cb.back(), cb.go(button), cb.drawn(done, running) */
    first: function (host, cb) { M.first = host; M.cb = cb; bind(host, "first"); draw(); },
    firstShow: function (on) {
      M.firstOn = !!on;
      if (on) { S.ref = ""; S.focus = running(S.st) && S.side === "new" ? "say" : S.side === "new" && S.st === "done" && S.res ? "ok" : "field"; S.force = true; }
      draw();
      /* the first run opened before the agreement, when the engine answers get, id.get and the node's state with
         not_ready: read them now that the step shows */
      if (on && S.up && !S.sub) Promise.all([readOwner(), readNode()]).then(function () { return refresh(); });
    },
    /* the first run reopened while this computer is joining: its step comes back */
    joining: function () { return S.side === "new" && running(S.st); },
    /* a join instead's move (96.5, 96.7): id.get's moving ({left, disk}) or null (read: id.get asked again), and a place's
       call when it changes (the conversations' place: its ops answer not_ready "moving" until the move ends) */
    moving: function (read) { if (read && S.up) readOwner(); return S.moving; },
    onMoving: function (f) { M.onMoving.push(f); },
    /* the command menu's row (10c 1): its word on its own computer, or null */
    row: function () { return S.owner === "home" ? "pr.add" : S.owner === "none" ? "pr.join" : null; },
    open: function () {
      S.scroll = true;
      if (window.DNMain) DNMain.go("computers");
      if (M.card && M.cardOn && M.ready) draw();
    }
  };
})();
