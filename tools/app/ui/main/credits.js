/* The place Credits (docs/program-spec.md 138, round P140). main.js shows the place; this file fills it from
   credits.get, credits.history and credits.watch: what the owner has, sending some to another person (on the computer
   that approves new computers alone: a draft is shown first and Send is pressed after it), and the history.
   The engine answers these ops from the node when the node has a path to the ledger of credits (138.11, P144), or
   from a test's stand-in file (138.1); with neither this place does not exist. The page learns it by asking
   credits.get at each start of the engine, and again when the engine's state says `credits: true` (the node comes up
   after the engine): any answer but unknown_op means the place is there.
   Against the node (138.11): the id is an address the node checks; `hold` takes the form away; `can_send` is the most a
   draft may carry; a send is "on its way" until the ledger's own entry shows it; the history may be `pending`.
   Every figure is a whole number of thousandths of a credit and the engine gave it: this page turns a typed amount
   into thousandths and a figure into text, and does no other arithmetic (CRD-I9). Nothing here names money (CRD-I1). */
(function () {
  "use strict";
  function t(k) { return window.DNWords ? window.DNWords(k) : k; }
  function $(id) { return document.getElementById(id); }
  function ar() { return document.documentElement.lang === "ar"; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function bdi(s) { return "<bdi>" + esc(s) + "</bdi>"; }
  function fill(k, o) { var s = esc(t(k)); Object.keys(o || {}).forEach(function (n) { s = s.split("{" + n + "}").join(o[n]); }); return s; }
  function plain(k, o) { var s = t(k); Object.keys(o || {}).forEach(function (n) { s = s.split("{" + n + "}").join(o[n]); }); return s; }
  function loc() { return ar() ? "ar-EG-u-nu-latn" : "en-GB"; }
  function nf(d) { return new Intl.NumberFormat(loc(), { minimumFractionDigits: d, maximumFractionDigits: d }); }
  function isFig(m) { return typeof m === "number" && m >= 0 && Math.floor(m) === m; }
  /* the most a draft may carry: the engine's can_send (138.11: never a transfer on its way, nothing while held); the
     stand-in gives none, and then it is the confirmed figure */
  function can(b) { return b && isFig(b.can_send) ? b.can_send : b ? b.confirmed : null; }
  function held(b) { return !!b && (b.hold === "held" || b.hold === "move"); }
  /* 144.1: the node's word for this owner key (mt-node v9.8u): replaced by a recovery, or the recovery still on its way */
  function keyOff(b) { return !!b && (b.key === "replaced" || b.key === "moving"); }
  function fours(a) { return (String(a).match(/.{1,4}/g) || []).join(" "); }

  /* ---- a figure as text (138.2) */
  /* every thousandth it has: an amount a person signs, a sent or received row */
  function exact(m) { var f = m % 1000, d = f === 0 ? 0 : f % 100 === 0 ? 1 : f % 10 === 0 ? 2 : 3; return nf(d).format(m / 1000); }
  /* whole credits; under 10, one decimal; rounded down, never up; a figure under a tenth shows its thousandths */
  function shown(m) {
    if (m === 0 || m >= 10000) return nf(0).format(Math.floor(m / 1000));
    if (m < 100) return exact(m);
    return nf(1).format(Math.floor(m / 100) / 10);
  }
  /* a counted text's key: one more form, for exactly one credit (138.5) */
  function ck(key, m) { return window.DNCountKey ? DNCountKey(key, m === 1000 ? 1 : 0) : key; }
  function day(unix, utc) {
    var o = { day: "numeric", month: "long", year: "numeric" };
    if (utc) o.timeZone = "UTC";   /* an earned or spent row's day is the ledger's */
    return new Intl.DateTimeFormat(loc(), o).format(new Date(unix * 1000));
  }
  function ago(s) {
    if (!(s >= 60)) return t("cr.ago.now");
    var f = new Intl.RelativeTimeFormat(ar() ? "ar-u-nu-latn" : "en", { numeric: "always" });
    if (s < 3600) return f.format(-Math.floor(s / 60), "minute");
    if (s < 86400) return f.format(-Math.floor(s / 3600), "hour");
    return f.format(-Math.floor(s / 86400), "day");
  }
  /* ---- what a person typed */
  function latin(s) {   /* the Arabic-Indic and the Persian digits, and Arabic's decimal mark */
    var o = "";
    for (var i = 0; i < s.length; i++) {
      var c = s.charCodeAt(i);
      if (c >= 0x660 && c <= 0x669) o += String(c - 0x660);
      else if (c >= 0x6F0 && c <= 0x6F9) o += String(c - 0x6F0);
      else if (c === 0x66B) o += ".";
      else o += s.charAt(i);
    }
    return o;
  }
  /* an id as typed: spaces and dashes dropped, capitals lowered; what is left goes to the engine, which checks it */
  function idOf(s) { return latin(String(s)).toLowerCase().replace(/[\s\-‐-―‎‏]/g, "").slice(0, 64); }
  /* an amount as typed, in thousandths; null: not digits with at most one point and three decimals, or zero */
  function amount(s) {
    var v = latin(String(s)).replace(/\s/g, "");
    if (!/^[0-9]{0,12}(\.[0-9]{0,3})?$/.test(v) || !/[0-9]/.test(v)) return null;
    var p = v.split("."), m = parseInt(p[0] || "0", 10) * 1000 + parseInt(((p[1] || "") + "000").slice(0, 3), 10);
    return m >= 1 ? m : null;
  }
  /* an id for the eye: groups of four, the first and the last large, the middle small (section 11) */
  function idHTML(id, attrs) {
    var g = String(id).match(/.{1,4}/g) || [String(id)];
    return '<bdi dir="ltr" class="cr-id"' + (attrs || "") + ' aria-label="' + esc(g.join(" ")) + '"><b>' + esc(g[0]) + "</b>" +
      (g.length > 2 ? "<span>" + esc(g.slice(1, -1).join(" ")) + "</span>" : "") + (g.length > 1 ? "<b>" + esc(g[g.length - 1]) + "</b>" : "") + "</bdi>";
  }
  function idShort(id) { return '<bdi dir="ltr" class="cr-peer">' + esc(id.slice(0, 4) + "…" + id.slice(-4)) + "</bdi>"; }

  /* on: the engine answers credits.get (the place exists); bal: credits.get's object; err: why it is not there;
     hist: the rows shown, whether more are older and the engine's mark to ask on from;
     view: the send card's state (fields | draft); typed: what the two fields hold across a draw; fail: a refusal and
     the field it stands under ({at: "to" | "amt" | "both", key, o}); draft: the engine's draft while it shows */
  var S = { on: false, bal: null, err: null, sub: null, asking: false, getting: false,
            hist: { items: [], more: false, next: null, busy: false, fail: false, loaded: false, pend: null, floor: false },   /* floor: the answer held the oldest entry the network still keeps (150.4); pend: "top" | "more": the engine is still reading that page (138.11) */
            view: "fields", typed: { to: "", amt: "" }, fail: null, draft: null, deadline: 0, left: 0, timer: 0, busy: false, sent: false, going: false, copied: false,
            link: null, note: null };   /* 142.3: an address link that waits for the engine ({to | null, at}); the words a link left under the field */
  var host = null, balEl = null, sendEl = null, histEl = null, live = null;

  function say(w) { if (live) { live.textContent = ""; setTimeout(function () { live.textContent = w; }, 30); } }
  function shownNow() { var p = $("place-credits"); return !!p && !p.hidden; }

  /* ---- the engine */
  function probe() {   /* once at each start of the engine: is there a source at all (138.5) */
    DNE.call("credits.get").then(function (m) {
      var on = !!m.ok || !!(m.err && m.err.code && m.err.code !== "unknown_op" && m.err.key !== "err.f01");
      S.on = on;
      if (m.ok) { S.bal = m.r; S.err = null; }
      if (window.DNMain && DNMain.credits) DNMain.credits(on);
      if (on && shownNow()) { draw(); load(); }
      linkUse();
    });
  }
  function getNow() {
    if (S.getting) return;
    S.getting = true;
    DNE.call("credits.get").then(function (m) {
      S.getting = false;
      if (m.ok) { S.bal = m.r; S.err = null; } else { S.err = (m.err && m.err.code) || "not_ready"; if (S.err === "not_ready") S.bal = null; }
      draw();
      linkUse();
    });
  }
  /* the history from its top: as many rows as are shown now (20 at least, 50 at most in one ask) */
  function histTop() {
    if (S.hist.busy) return;
    S.hist.busy = true;
    DNE.call("credits.history", { limit: Math.min(50, Math.max(20, S.hist.items.length)) }).then(function (m) {
      S.hist.busy = false;
      if (m.ok && m.r && Array.isArray(m.r.items)) {
        var wait = !!m.r.pending;
        if (!(wait && !m.r.items.length && S.hist.items.length)) { S.hist.items = m.r.items; S.hist.more = !!m.r.more; S.hist.next = m.r.next; S.hist.floor = !!m.r.floor; }   /* the rows shown stay while the page is read again */
        S.hist.fail = false; S.hist.loaded = !wait || S.hist.loaded; S.hist.pend = wait ? "top" : null;
      } else { S.hist.fail = true; S.hist.pend = null; }
      draw();
    });
  }
  function histMore() {
    if (S.hist.busy || !S.hist.more || typeof S.hist.next !== "number") return;
    S.hist.busy = true; draw();
    var was = S.hist.items.length;
    DNE.call("credits.history", { before: S.hist.next, limit: 20 }).then(function (m) {
      S.hist.busy = false;
      if (m.ok && m.r && Array.isArray(m.r.items)) { S.hist.items = S.hist.items.concat(m.r.items); S.hist.more = !!m.r.more; S.hist.next = m.r.next; S.hist.floor = !!m.r.floor; S.hist.fail = false; S.hist.pend = m.r.pending ? "more" : null; }
      else { S.hist.fail = true; S.hist.pend = null; }
      draw(S.hist.pend ? undefined : S.hist.more && !S.hist.fail ? { f: "more" } : { row: was });
    });
  }
  /* a page the engine was still reading is asked again where it stopped; else the history from its top */
  function refresh() { getNow(); if (S.hist.pend === "more") histMore(); else histTop(); }
  /* P157a (138.4): the watch first, then the asks. Asked first, a change between the engine's answer and the watch's
     start was said to nobody, and the place kept figures that were no longer so until the next change (MW49 in P156) */
  function load() {
    if (DNE.state !== "up" || !S.on) return;
    if (S.sub !== null) { refresh(); return; }
    if (S.asking) return;
    S.asking = true;
    DNE.watch("credits.watch", function (ev, d) { if (ev === "credits" && d && d.what === "changed" && shownNow()) refresh(); }).then(function (m) {   /* CRD-I12: the event carries no figure; the page asks again */
      S.asking = false;
      if (m.ok) { S.sub = m.sub; if (!shownNow()) { leave(); return; } }
      refresh();
    });
  }
  /* nothing typed and no draft outlives the place (CRD-I6) */
  function leave() {
    if (S.sub !== null) { DNE.unwatch(S.sub); S.sub = null; }
    tickOff();
    S.view = "fields"; S.typed = { to: "", amt: "" }; S.fail = null; S.draft = null; S.busy = false; S.sent = false; S.going = false; S.copied = false; S.note = null;
    if (sendEl) sendEl.innerHTML = "";
  }

  /* ---- section 142.3: an owner's address link. It fills "Their address" and nothing more (AL-I1): no op is sent
     because a link came; the amount, Review and Send stay the person's. Held while the engine is not up or has not
     answered credits.get, ten minutes at most, then dropped without a word */
  var LINK_HOLD_MS = 600000;
  function linkUse() {
    var L = S.link; if (!L) return;
    if (Date.now() - L.at > LINK_HOLD_MS) { S.link = null; return; }
    if (!S.on || !S.bal) return;
    S.link = null;
    if (!shownNow() && window.DNMain) DNMain.go("credits");   /* (the place's show() empties the fields; no draft lives outside the place) */
    var b = S.bal;
    if (!L.to) { S.note = "cr.l.bad"; draw({ f: "to" }); say(t(S.note)); return; }
    if (S.view === "draft" && S.draft) { S.note = "cr.l.draft"; draw(); say(t(S.note)); return; }   /* the draft stays as it is */
    if (b.removed === true || !b.home || held(b) || keyOff(b)) { draw(); return; }   /* no form: the card's own line says why */
    S.typed.to = fours(L.to); S.fail = null; S.sent = false; S.note = "cr.l.got";
    draw({ f: "amt" }); say(t(S.note));
  }
  function linkPasted(text) {   /* a paste that holds "://": the engine's one reader says its forty characters or refuses it */
    var tx = String(text || "").trim();
    if (!tx || tx.length > 200) { S.note = "cr.l.not"; draw({ f: "to" }); say(t(S.note)); return; }
    DNE.call("credits.link", { link: tx }).then(function (m) {
      if (m.ok && m.r && typeof m.r.to === "string" && /^[0-9a-f]{40}$/.test(m.r.to)) { S.typed.to = fours(m.r.to); S.fail = null; S.sent = false; S.note = "cr.l.got"; draw({ f: "amt" }); }
      else { S.note = "cr.l.not"; draw({ f: "to" }); }
      say(t(S.note));
    });
  }
  function noteP() { return S.note ? '<p class="' + (S.note === "cr.l.got" ? "pr-hint" : "m-bad") + '" role="status" id="cr-linknote">' + esc(t(S.note)) + "</p>" : ""; }
  /* the address link as a QR picture (built, and off behind qr.js's one constant: 137.10) */
  function qrHTML(link) {
    if (!window.DNQR || !DNQR.ON) return "";
    var pic = DNQR.svg(link, t("cr.id.qralt"));
    return pic ? '<figure class="fr-qrbox" id="cr-qr">' + pic + '<figcaption class="pr-hint">' + esc(t("fr.inv.qrh")) + "</figcaption></figure>" : "";
  }

  /* ---- the draft's life, counted by the page from the answer's life_s; at its end the fields come back (138.5) */
  function mmss(s) { return Math.floor(s / 60) + ":" + ("0" + (s % 60)).slice(-2); }
  function tickOn(life) {
    var n = +life; if (!(n >= 0)) n = 0;
    S.deadline = Date.now() + n * 1000; S.left = Math.ceil(n);
    if (!S.timer) S.timer = setInterval(tick, 250);
  }
  function tickOff() { if (S.timer) { clearInterval(S.timer); S.timer = 0; } }
  function tick() {
    if (S.view !== "draft") { tickOff(); return; }
    var left = Math.max(0, Math.ceil((S.deadline - Date.now()) / 1000));
    if (left === S.left) return;
    S.left = left;
    var el = sendEl && sendEl.querySelector("[data-crtime]");
    if (el) el.textContent = mmss(left);
    if (left <= 0 && !S.busy) dead();
  }
  function dead() {
    tickOff();
    S.draft = null; S.view = "fields"; S.busy = false; S.fail = { at: "both", key: "cr.d.dead" };
    draw({ f: "review" });
  }

  /* ---- sending: the fields, then the draft shown, then a press on Send (CRD-I4) */
  function failOf(m) {
    var e = m.err || {}, d = e.d || {}, why = d.why;
    if (why === "id") return { at: "to", key: "cr.f.id" };
    if (why === "own") return { at: "to", key: "cr.f.own" };
    if (why === "to") return { at: "to", key: "cr.f.to" };
    if (why === "amount") return { at: "amt", key: "cr.f.amt" };
    if (e.code === "no_credits") return isFig(d.confirmed) && d.confirmed > 0 ? { at: "amt", key: ck("cr.f.over", d.confirmed), o: { n: bdi(exact(d.confirmed)) } } : { at: "amt", key: "cr.f.zero" };
    if (why === "ledger") return { at: "both", key: "cr.f.net" };
    if (why === "not_home") return { at: "both", key: "cr.s.nothome" };
    if (why === "held" || why === "move") return { at: "both", key: "cr.s." + why };   /* 138.11: a held balance cannot send */
    if (why === "replaced" || why === "moving") return { at: "both", key: "cr.s." + why };   /* 144.1 */
    if (why === "removed") return { at: "both", key: "cr.x.t" };   /* section 151 */
    if (why === "waiting") return { at: "both", key: "cr.f.eight" };
    if (why === "draft") return { at: "both", key: "cr.d.dead" };
    return { at: "both", key: "dv.fail" };
  }
  function canReview() {
    var b = S.bal;
    return !S.busy && !!b && !b.stale && !held(b) && !keyOff(b) && isFig(can(b)) && can(b) > 0 && !!S.typed.to.trim() && !!S.typed.amt.trim();
  }
  function review() {
    if (!canReview()) return;
    var to = idOf(S.typed.to), m = amount(S.typed.amt);
    S.sent = false; S.note = null;   /* 142.3: a link's words leave at Review */
    if (m === null) { S.fail = { at: "amt", key: "cr.f.amt" }; draw({ f: "amt" }); return; }   /* refused here in the engine's own words; the engine is asked nothing */
    S.busy = true; S.fail = null; draw();
    DNE.call("credits.send", { to: to, credits: m }).then(function (r) {
      S.busy = false;
      if (r.ok && r.r && typeof r.r.draft === "string" && isFig(r.r.credits) && isFig(r.r.left) && typeof r.r.to === "string") {
        S.draft = r.r; S.view = "draft"; tickOn(r.r.life_s);
        draw({ f: "say" });   /* the focus lands on the draft's text, never on a button (138.5) */
      } else { S.fail = failOf(r); draw({ f: S.fail.at === "amt" ? "amt" : S.fail.at === "to" ? "to" : "review" }); }
    });
  }
  function cancel() {   /* the engine's draft is left to die by its own life: without its name nothing can send it */
    tickOff();
    S.draft = null; S.view = "fields"; S.fail = null; S.busy = false;
    draw({ f: "review" });
  }
  function send() {
    if (S.busy || !S.draft || S.view !== "draft") return;
    S.busy = true; draw();
    DNE.call("credits.send", { draft: S.draft.draft }).then(function (r) {
      S.busy = false; tickOff();
      S.draft = null; S.view = "fields";
      if (r.ok && r.r && r.r.sent) {
        S.typed = { to: "", amt: "" }; S.fail = null; S.sent = true;
        S.going = r.r.state === "waiting";   /* 138.11 (CRD-I17): the node has it; "Sent" is the ledger's own entry's word */
        say(t(S.going ? "cr.s.going" : "cr.s.sent"));
        draw({ f: "sent" });
      } else { S.fail = failOf(r); draw({ f: "review" }); }
      refresh();
    });
  }
  function copyId() {
    var id = S.bal && S.bal.id;
    if (id && navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(id).then(function () { S.copied = "id"; say(t("hp.copied")); draw({ f: "copy" }); }, function () { /* the id stays on the screen to be read */ });
  }
  function copyLink() {   /* 142.3 */
    var l = S.bal && S.bal.link;
    if (typeof l === "string" && l && navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(l).then(function () { S.copied = "link"; say(t("hp.copied")); draw({ f: "copylink" }); }, function () { /* the link stays on the screen to be picked */ });
  }

  /* ---- the three cards */
  function figure(m) { return "<b>" + bdi(shown(m)) + "</b>"; }
  function balHTML(b) {
    var h = '<h3 class="dn-h3" id="cr-bal-t">' + esc(t("cr.b.t")) + "</h3>";
    if (b && b.removed === true) {   /* section 151 (P147): the node says this computer was removed by its owner: that alone, no figure (RM-I1) */
      return h + '<div class="dn-warn" id="cr-removed" role="status"><p><b>' + esc(t("cr.x.t")) + "</b></p><p>" + esc(t("cr.x.s")) + "</p><p>" + esc(t("cr.x.keep")) + "</p></div>";
    }
    if (!b || !isFig(b.confirmed)) return h + '<p class="cr-off" role="status"><i class="dn-dot pr-warn"></i>' + esc(t("cr.b.none")) + "</p>";
    if (b.registered === false) return h + '<p class="dn-lead">' + esc(t("cr.b.lead")) + '</p><p class="cr-off" id="cr-reg" role="status"><i class="dn-dot pr-warn"></i>' + esc(t(b.key === "replaced" ? "cr.s.replaced" : b.key === "moving" ? "cr.s.moving" : "cr.b.reg")) + "</p>";   /* 144.1: "not listed yet" told from a key a recovery replaced or is moving */   /* 138.11: the ledger has not listed this owner yet */
    h += '<div class="dn-figure cr-fig" id="cr-fig">' + figure(b.confirmed) + "<small>" + esc(t(ck("cr.unit", b.confirmed))) + "</small>" +
      (b.proven ? "" : '<span class="dn-tag" id="cr-unproven">' + esc(t("cr.b.unproven")) + "</span>") + "</div>";   /* P-I30: proven, or marked */
    h += '<p class="dn-lead">' + esc(t("cr.b.lead")) + '</p><p class="cr-never">' + esc(t("cr.b.never")) + "</p>";
    var rows = "", c = Array.isArray(b.confirming) ? b.confirming : [], first = c[0];
    if (isFig(b.confirming_total) && b.confirming_total > 0 && first && isFig(first.credits) && first.until > 0) {
      rows += '<p id="cr-ing">' + (c.length > 1
        ? fill(ck("cr.b.ings", b.confirming_total), { n: figure(b.confirming_total), m: figure(first.credits), day: bdi(day(first.until)) })
        : fill(ck("cr.b.ing", b.confirming_total), { n: figure(b.confirming_total), day: bdi(day(first.until)) })) + "</p>";
      /* section 150.3 (P147): the last date beside the first; an undated rest said as undated. Each figure and each
         date is the engine's (the node's CONF lines): nothing is added together here (CRD-I9, CRD-I25) */
      var lastC = c[c.length - 1];
      if (c.length > 1 && lastC && lastC.until > first.until) rows += '<p id="cr-ing-last">' + fill("cr.b.last", { day: bdi(day(lastC.until)) }) + "</p>";
      if (isFig(b.confirming_undated) && b.confirming_undated > 0) rows += '<p id="cr-ing-rest">' + fill("cr.b.rest", { n: figure(b.confirming_undated) }) + "</p>";
    } else if (isFig(b.confirming_total) && b.confirming_total > 0) {   /* 138.11: the node gives the sum and no day */
      rows += '<p id="cr-ing">' + fill(ck("cr.b.ing0", b.confirming_total), { n: figure(b.confirming_total) }) + "</p>";
    }
    if (isFig(b.sending) && b.sending > 0) rows += '<p id="cr-sending">' + fill(ck("cr.b.sending", b.sending), { n: "<b>" + bdi(exact(b.sending)) + "</b>" }) + "</p>";
    if (isFig(b.staked) && b.staked > 0) rows += '<p id="cr-held">' + fill("cr.b.held", { n: figure(b.staked) }) + "</p>";
    if (isFig(b.reserved) && b.reserved > 0) rows += '<p id="cr-kept">' + fill("cr.b.kept", { n: figure(b.reserved) }) + "</p>";
    /* section 165.1 (P150): the balance below zero, as the node's PAY line says it; the second line only when the node
       says questions of this owner were turned down. The figure is the engine's (CRD-I9) */
    if (isFig(b.debt) && b.debt > 0) rows += '<p id="cr-debt">' + fill("cr.b.debt", { n: figure(b.debt) }) + (isFig(b.denied) && b.denied > 0 ? ' <span id="cr-denied">' + esc(t("cr.b.denied")) + "</span>" : "") + "</p>";   /* section 150.2 (P147): kept for the owner's own questions; not sendable while kept */
    rows += downHTML(b);  /* section 171 (P151) */
    rows += penHTML(b);   /* section 148 */
    if (b.stale) rows += '<p class="cr-off" id="cr-stale" role="status"><i class="dn-dot pr-warn"></i>' + fill("cr.b.stale", { ago: bdi(ago(typeof b.as_of === "number" ? Date.now() / 1000 - b.as_of : 0)) }) + "</p>";
    else if (b.proven && typeof b.proof_age_s === "number") rows += '<p id="cr-proof">' + fill("cr.b.proof", { ago: bdi(ago(b.proof_age_s)) }) + "</p>";
    return h + (rows ? '<div class="cr-rows">' + rows + "</div>" : "");
  }
  /* section 171 (P151): credits this computer had kept for the owner's questions that the network stopped accepting, as
     the node names them: a line a reason, with the day of the newest. The engine gives a reason and a time and nothing
     else (DO-I1); a reason this page has no words for gets the line that names none */
  var DOWN = { debt: 1, removed: 1, other: 1 };
  function downHTML(b) {
    var a = b && Array.isArray(b.denied_own) ? b.denied_own : [], h = "", seen = {}, n = 0;
    for (var i = 0; i < a.length && n < 3; i++) {
      var d = a[i];
      if (!d || typeof d.t !== "number" || !(d.t > 0)) continue;
      var why = DOWN[d.why] === 1 ? d.why : "other";
      if (seen[why]) continue;
      seen[why] = 1; n++;
      h += '<p class="cr-down" id="cr-down-' + why + '" data-why="' + why + '">' + fill("cr.b.dn." + why, { day: bdi(day(d.t)) }) + "</p>";
    }
    return h;
  }
  /* section 148 (P146): the owner's view of a second look at his computer's work, under the balance. What its source
     said and nothing else (PV-I1): against the node the sum set aside and the hold (148.2); a row of the full view when
     a source gives rows (148.3: the stand-in today). No word accuses, and none is the protocol's. */
  function penRows(b) {
    var a = Array.isArray(b.penalties) ? b.penalties : [], out = [];
    for (var i = 0; i < a.length && out.length < 16; i++) {
      var p = a[i];
      if (!p || (p.kind !== "amount" && p.kind !== "out") || (p.state !== "held" && p.state !== "returned" && p.state !== "released")) continue;
      if (typeof p.until !== "number" || !(p.until > 0) || (p.kind === "amount" && !(isFig(p.credits) && p.credits > 0))) continue;
      out.push(p);
    }
    return out;
  }
  function penHTML(b) {
    var rows = penRows(b), h = "", open = false, sum = 0;
    rows.forEach(function (p, i) {
      var key = "cr.p." + (p.kind === "amount" ? "a" : "o") + (p.state === "held" ? "h" : p.state === "released" ? "l" : "r");
      /* section 155.1 (P148): a record still open after its day says no day (the ledger keeps it open while it cannot
         close it); an ended row's day is the day it ended, when its source says it */
      if (p.state === "held" && p.until * 1000 <= Date.now()) key += "p";
      var when = p.state !== "held" && typeof p.ended === "number" && p.ended > 0 ? p.ended : p.until;
      var who = typeof p.name === "string" && p.name ? '<bdi class="pr-name">' + esc(p.name) + "</bdi>" : esc(t("cr.p.one"));
      if (p.state === "held") { open = true; if (p.kind === "amount") sum += p.credits; }
      h += '<p class="cr-pen" id="cr-pen-' + i + '" data-state="' + p.state + '">' + fill(key, { name: who, n: p.kind === "amount" ? figure(p.credits) : "", day: bdi(day(when)) }) + "</p>";
    });
    var w = isFig(b.withheld) ? b.withheld : 0, heldNow = b.hold === "held";
    /* 148.2's own line: with no row, or when more is set aside than the open rows say */
    if (w > sum) h = '<p class="cr-pen" id="cr-pen">' + fill("cr.p.amt", { n: figure(w) }) + "</p>" + h;
    else if (heldNow && !open && w === 0) h = '<p class="cr-pen" id="cr-pen">' + esc(t("cr.p.none")) + "</p>" + h;
    if (!h) return "";
    if (open || heldNow || w > 0) h += '<p class="cr-pen-say" id="cr-pen-self">' + esc(t("cr.p.self")) + '</p><p class="cr-pen-say" id="cr-pen-do">' + esc(t("cr.p.do")) + "</p>";
    return '<div class="cr-pens" id="cr-pens">' + h + "</div>";
  }
  function failP(at, id) { return S.fail && S.fail.at === at ? '<p class="m-bad" role="alert" id="' + id + '">' + (S.fail.o ? fill(S.fail.key, S.fail.o) : esc(t(S.fail.key))) + "</p>" : ""; }
  function sendHTML(b) {
    var h = '<h3 class="dn-h3" id="cr-send-t">' + esc(t("cr.s.t")) + "</h3>";
    if (b && b.home && S.view === "draft" && S.draft) {
      var d = S.draft;
      h += '<div class="dn-warn cr-draft" id="cr-draft" role="group" aria-label="' + esc(t("cr.d.t")) + '">' +
        '<div class="cr-say" id="cr-say" data-f="say" tabindex="-1"><p>' + fill(ck("cr.d.send", d.credits), { n: "<b>" + bdi(exact(d.credits)) + "</b>" }) + "</p>" + idHTML(d.to, ' id="cr-draft-to"') + "</div>" +
        '<p id="cr-left">' + fill(ck("cr.d.left", d.left), { n: "<b>" + bdi(exact(d.left)) + "</b>" }) + "</p>" +
        '<p class="cr-final">' + esc(t("cr.d.final")) + "</p>" +
        '<p class="dn-lead">' + fill("cr.d.time", { t: '<bdi dir="ltr" class="pr-time" data-crtime>' + esc(mmss(S.left)) + "</bdi>" }) + "</p>" +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-c="cancel" data-f="cancel"' + (S.busy ? " disabled" : "") + ">" + esc(t("dv.cancel")) +
        '</button><button type="button" class="dn-btn dn-main dn-small" data-c="send" data-f="send"' + (S.busy ? " disabled" : "") + ">" + esc(t("cr.d.go")) + "</button></div></div>" + noteP();
    } else if (b && b.home && keyOff(b)) {   /* 144.1: said in words before any draft, and no form */
      h += '<p class="cr-off" id="cr-keyoff" role="status"><i class="dn-dot pr-warn"></i>' + esc(t("cr.s." + b.key)) + "</p>";
    } else if (b && b.home && held(b)) {   /* 138.11 (CRD-I15): said in words before any draft, and no form */
      h += '<p class="cr-off" id="cr-hold" role="status"><i class="dn-dot pr-warn"></i>' + esc(t("cr.s." + b.hold)) + "</p>";
    } else if (b && b.home) {
      var most = can(b), none = !isFig(most) || most === 0;
      h += '<p class="dn-lead">' + esc(t("cr.s.lead")) + "</p>" +
        '<form class="pr-field" data-form="review" novalidate>' +
        '<label class="dn-label" for="cr-to">' + esc(t("cr.s.to")) + "</label>" +
        '<input class="dn-field cr-idin" id="cr-to" data-f="to" dir="ltr" maxlength="80" spellcheck="false" autocomplete="off" autocapitalize="off" aria-describedby="cr-toh" value="' + esc(S.typed.to) + '">' +
        '<p class="pr-hint" id="cr-toh">' + esc(t("cr.s.toh")) + "</p>" + failP("to", "cr-tof") + noteP() +
        '<label class="dn-label" for="cr-amt">' + esc(t("cr.s.amt")) + "</label>" +
        '<input class="dn-field cr-amtin" id="cr-amt" data-f="amt" inputmode="decimal" maxlength="24" spellcheck="false" autocomplete="off" aria-describedby="cr-amth" value="' + esc(S.typed.amt) + '">' +
        '<p class="pr-hint" id="cr-amth">' + (none ? esc(t(b.stale && !isFig(b.confirmed) ? "cr.b.none" : "cr.f.zero")) : fill("cr.s.amth", { n: bdi(exact(most)) })) + "</p>" + failP("amt", "cr-amtf") + failP("both", "cr-bothf") +
        (S.sent ? '<p class="m-okline" role="status" id="cr-sent" data-f="sent" tabindex="-1"><i class="m-dot"></i><span>' + esc(t(S.going ? "cr.s.going" : "cr.s.sent")) + "</span></p>" : "") +
        '<div class="dn-actions"><button type="submit" class="dn-btn dn-main dn-small" data-f="review"' + (canReview() ? "" : " disabled") + ">" + esc(t("cr.s.review")) + "</button></div></form>";
    } else {
      h += '<p class="cr-line" id="cr-nothome">' + esc(t("cr.s.nothome")) + "</p>";
    }
    if (b && typeof b.id === "string" && b.id) {
      h += '<div class="cr-mine"><span class="dn-label" id="cr-mine-t">' + esc(t("cr.id.t")) + "</span>" +
        '<div class="pr-codeline">' + idHTML(b.id, ' id="cr-myid" data-f="myid" tabindex="-1"') +
        '<button type="button" class="dn-btn dn-second dn-small dn-with-icon" data-c="copy" data-f="copy"><dn-icon name="copy"></dn-icon><span>' + esc(t(S.copied === "id" || S.copied === true ? "hp.copied" : "hp.copy")) + "</span></button></div>" +
        '<p class="pr-hint">' + esc(t("cr.id.h")) + "</p>" +
        (typeof b.link === "string" && b.link   /* 142.3: the same address as a link, on one line, picked as one piece */
          ? '<div class="pr-codeline"><bdi dir="ltr" class="fr-link" id="cr-mylink" data-f="mylink" tabindex="-1">' + esc(b.link) + "</bdi>" +
            '<button type="button" class="dn-btn dn-second dn-small dn-with-icon" data-c="copylink" data-f="copylink"><dn-icon name="copy"></dn-icon><span>' + esc(t(S.copied === "link" ? "hp.copied" : "cr.id.copylink")) + "</span></button></div>" +
            '<p class="pr-hint" id="cr-linkh">' + esc(t("cr.id.linkh")) + "</p>" + qrHTML(b.link)
          : "") + "</div>";
    }
    return h;
  }
  /* section 155.1 (P148): a second look's four rows. aside and back carry no sign: nothing moved; `held` and `returned`
     here are the guarantee's (138.4), not these */
  var SIGN = { earned: "+", received: "+", welcome: "+", returned: "+", test: "+", spent: "−", sent: "−", held: "−", aside: "", back: "", gone: "−", part: "+",
               refund: "+", helped: "+", madeup: "−" };   /* section 165.2 (P150): given back by the network, earned for the other kinds of work, gone to fill a balance below zero */
  var LOOK = { aside: 1, back: 1, gone: 1, part: 1, madeup: 1 };
  var DAYROW = { earned: 1, spent: 1, refund: 1, helped: 1 };   /* a day's total (150.1, 165.2): the ledger's day, a rounded figure */
  var OFW = { passing: 1, files: 1, finding: 1 };   /* section 170 (P151): the one kind of work a day's total was for, when the node said it */
  /* 138.11: a transfer the ledger has not shown yet: on its way, with the network, or not sent and why */
  var WHY = { dropped: 1, dead: 1, form: 1, id: 1, key: 1, clock: 1, late: 1, replaced: 1, repeat: 1, to: 1, own: 1, over: 1, full: 1, held: 1, move: 1, other: 1 };
  function fate(r) {
    if (r.state === "waiting") return t("cr.h.way");
    if (r.state === "registered") return t("cr.h.reg");
    if (r.state === "failed") return t("cr.w." + (WHY[r.why] ? (r.why === "move" ? "held" : r.why) : "other"));
    return "";
  }
  function rowHTML(r, i) {
    if (!r || typeof r.kind !== "string" || !Object.prototype.hasOwnProperty.call(SIGN, r.kind) || !isFig(r.credits)) return "";
    var dayRow = DAYROW[r.kind] === 1, peer = typeof r.peer === "string" && /^[0-9a-f]{40}$/.test(r.peer) ? r.peer : "";
    var whatH = r.kind === "sent" || r.kind === "received" ? (peer ? fill("cr.h." + r.kind, { id: idShort(peer) }) : esc(t("cr.h." + r.kind + "0"))) : esc(t("cr.h." + r.kind));
    var whatT = r.kind === "sent" || r.kind === "received" ? (peer ? plain("cr.h." + r.kind, { id: peer.slice(0, 4) + " " + peer.slice(-4) }) : t("cr.h." + r.kind + "0")) : t("cr.h." + r.kind);
    var d = day(r.t, dayRow), ing = r.state === "confirming" && r.until > 0;
    var f8 = fate(r), failed = r.state === "failed";
    var fig = (failed ? "" : SIGN[r.kind]) + (dayRow ? shown(r.credits) : exact(r.credits));   /* a transfer that was not sent moved nothing: no sign */
    /* section 170 (P151): a day's total for one kind of work says which; a repayment says what was still below zero
       after it, when the node said it. The figure is the engine's (CRD-I9) */
    var forK = r.kind === "helped" && typeof r.of === "string" && OFW[r.of] === 1 ? "cr.h.of." + r.of : "cr.h." + r.kind + "for";
    var leftT = "", leftH = "";
    if (r.kind === "madeup" && isFig(r.left)) {
      leftT = r.left > 0 ? plain("cr.h.madeupleft", { n: shown(r.left) }) : t("cr.h.madeupzero");
      leftH = r.left > 0 ? fill("cr.h.madeupleft", { n: bdi(shown(r.left)) }) : esc(t("cr.h.madeupzero"));
    }
    var forW = dayRow || LOOK[r.kind] ? t(forK) : "";   /* section 150.1 (P147): what a day's total was for, in a person's words; a row names no piece of work. 155.1 (P148): a second look's rows say what happened the same way */
    var label = [whatT, d, fig + " " + t(ck("cr.unit", r.credits))].concat(ing ? [plain("cr.h.ing", { day: day(r.until) })] : []).concat(f8 ? [f8] : []).concat(r.peak ? [t("cr.h.peak")] : []).concat(forW ? [forW.replace(/\.$/, "")] : []).concat(leftT ? [leftT.replace(/\.$/, "")] : []);
    /* the line of what it was for comes after the day's line, and last in the label: the row's first small element stays its day */
    return '<div class="cr-item" role="listitem" data-row="' + i + '" data-kind="' + esc(r.kind) + '" data-state="' + esc(String(r.state || "")) + '" tabindex="-1" aria-label="' + esc(label.join(". ")) + '"><div class="cr-what"><b>' + whatH + "</b>" +
      (r.peak && r.kind === "earned" ? '<span class="dn-tag">' + esc(t("cr.h.peak")) + "</span>" : "") +
      "<small>" + bdi(d) + (ing ? '<span class="cr-ing">' + fill("cr.h.ing", { day: bdi(day(r.until)) }) + "</span>" : "") + (f8 ? '<span class="cr-ing cr-fate">' + esc(f8) + "</span>" : "") + "</small>" +
      (forW ? '<small class="cr-for">' + esc(forW) + (leftH ? ' <span class="cr-left">' + leftH + "</span>" : "") + "</small>" : "") + "</div>" +
      '<span class="cr-amt"><bdi dir="ltr">' + esc(fig) + "</bdi></span></div>";
  }
  /* section 164.3 (P150): the node's own count of this computer's work that is not in the history yet: a line a day,
     a count of jobs and never a figure of credits (WK-I4). Absent when the engine gives no row */
  var WST = { open: 1, way: 1, done: 1, late: 1 };
  function count(n) { return "<b>" + bdi(nf(0).format(n)) + "</b>"; }
  function workHTML(b) {
    var a = b && Array.isArray(b.work) ? b.work : [], h = "", shown5 = 0;
    for (var i = 0; i < a.length && shown5 < 5; i++) {
      var w = a[i];
      if (!w || WST[w.state] !== 1 || !isFig(w.pieces) || w.pieces < 1 || typeof w.t !== "number" || !(w.t > 0)) continue;
      var line = w.state === "done" && isFig(w.accepted)
        ? fill("cr.w.done", { n: count(w.accepted) }) + (isFig(w.refused) && w.refused > 0 ? " " + fill("cr.w.left", { n: count(w.refused) }) : "")
        : fill("cr.w." + w.state, { n: count(w.pieces) });
      var k = w.kinds, kl = k && isFig(k.answers) && isFig(k.passing) && isFig(k.files) && isFig(k.finding)
        ? fill("cr.w.kinds", { a: bdi(nf(0).format(k.answers)), p: bdi(nf(0).format(k.passing)), f: bdi(nf(0).format(k.files)), d: bdi(nf(0).format(k.finding)) }) : "";
      h += '<div class="cr-wrow" role="listitem" data-work="' + shown5 + '" data-state="' + w.state + '"><div class="cr-what"><b>' + bdi(day(w.t, true)) + "</b>" +
        "<small>" + line + "</small>" + (kl ? '<small class="cr-wkinds">' + kl + "</small>" : "") + "</div></div>";
      shown5++;
    }
    if (!h) return "";
    return '<div class="cr-work" id="cr-work"><p class="dn-label" id="cr-work-t">' + esc(t("cr.w.t")) + '</p><div class="cr-wlist" role="list" aria-labelledby="cr-work-t">' + h +
      '</div><p class="pr-hint" id="cr-work-h">' + esc(t("cr.w.h")) + "</p></div>";
  }
  function histHTML(b) {
    var h = '<h3 class="dn-h3" id="cr-hist-t">' + esc(t("cr.h.t")) + "</h3>" + workHTML(b), H = S.hist;
    var rows = H.items.map(rowHTML).join("");
    var nothing = !!b && b.confirmed === 0 && b.confirming_total === 0 && b.staked === 0 && H.loaded && !H.items.length && !H.pend;   /* plan 10.9's NP5 */
    if (nothing) {
      return h + '<p class="cr-none" id="cr-none"><b>' + esc(t("cr.h.none")) + '</b></p><p class="dn-lead">' + esc(t("cr.h.nones")) + "</p>" +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-c="share" data-f="share">' + esc(t("cr.h.share")) + "</button></div>";
    }
    if (rows) h += '<div class="cr-list" role="list" aria-labelledby="cr-hist-t">' + rows + "</div>";
    else if (H.loaded && !H.fail && !H.pend) h += '<p class="cr-line" id="cr-norows">' + esc(t("cr.h.none")) + "</p>";
    if (H.pend && !H.fail) h += '<p class="cr-line" id="cr-histwait" role="status">' + esc(t("cr.h.wait")) + "</p>";   /* 138.11: the engine is reading that page from the network */
    if (H.fail) h += '<p class="m-bad" role="alert" id="cr-histfail">' + esc(t("cr.h.fail")) + "</p>";
    if (H.more && rows && !H.pend) h += '<div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-c="more" data-f="more"' + (H.busy ? " disabled" : "") + ">" + esc(t("cr.h.more")) + "</button></div>";
    else if (H.floor && !H.more && !H.pend && !H.fail) h += '<p class="cr-line cr-floor" id="cr-floor">' + esc(t("cr.h.floor")) + "</p>";   /* section 150.4 (P147): the network keeps nothing older; said once, at the end */
    return h;
  }

  function build() {
    host = $("cr-cards"); if (!host || balEl) return;
    balEl = document.createElement("section"); balEl.className = "dn-card cr-bal"; balEl.id = "cr-bal"; balEl.setAttribute("aria-labelledby", "cr-bal-t");
    sendEl = document.createElement("section"); sendEl.className = "dn-card cr-send"; sendEl.id = "cr-send"; sendEl.setAttribute("aria-labelledby", "cr-send-t");
    histEl = document.createElement("section"); histEl.className = "dn-card cr-hist"; histEl.id = "cr-hist"; histEl.setAttribute("aria-labelledby", "cr-hist-t");
    live = document.createElement("p"); live.className = "dn-vh"; live.setAttribute("role", "status"); live.setAttribute("aria-live", "polite");
    host.appendChild(balEl); host.appendChild(sendEl); host.appendChild(histEl); host.appendChild(live);
    sendEl.addEventListener("click", function (e) {
      var b = e.target.closest("[data-c]"); if (!b || b.disabled) return;
      var a = b.getAttribute("data-c");
      if (a === "cancel") cancel(); else if (a === "send") send(); else if (a === "copy") copyId(); else if (a === "copylink") copyLink();
    });
    sendEl.addEventListener("paste", function (e) {   /* 142.3: a link pasted into "Their address"; an address itself is the field's own */
      if (!e.target.getAttribute || e.target.getAttribute("data-f") !== "to") return;
      var tx = (e.clipboardData && e.clipboardData.getData("text")) || "";
      if (tx.indexOf("://") < 0) return;
      e.preventDefault();
      linkPasted(tx);
    });
    sendEl.addEventListener("submit", function (e) { e.preventDefault(); review(); });
    sendEl.addEventListener("input", function (e) {
      var f = e.target.getAttribute("data-f");
      if (f !== "to" && f !== "amt") return;
      S.typed[f] = e.target.value;
      var gone = false;
      if (S.fail && (S.fail.at === f || S.fail.at === "both")) { S.fail = null; gone = true; }   /* a refusal leaves when its field changes */
      if (S.sent) { S.sent = false; gone = true; }
      if (S.note && f === "to") { S.note = null; gone = true; }   /* 142.3: a link's words leave at the next key in the field */
      if (gone) { draw(); return; }
      var go = sendEl.querySelector("[data-f=review]"); if (go) go.disabled = !canReview();
    });
    sendEl.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && S.view === "draft" && !S.busy) { e.preventDefault(); e.stopPropagation(); cancel(); }
    });
    histEl.addEventListener("click", function (e) {
      var b = e.target.closest("[data-c]"); if (!b || b.disabled) return;
      if (b.getAttribute("data-c") === "more") histMore();
      else if (b.getAttribute("data-c") === "share" && window.DNMain) DNMain.go("share", "give");
    });
  }

  /* to: where the focus goes after this draw ({f} a control of the send or the history card; {row} a history row);
     else it stays where it was, with a field's caret */
  function draw(to) {
    build(); if (!host) return;
    var agreed = window.DNMain && DNMain.state().agreed, note = $("cr-note");
    if (!agreed || (!S.bal && S.err === "not_ready")) {
      balEl.hidden = sendEl.hidden = histEl.hidden = true; note.hidden = false;
      note.innerHTML = '<div class="dn-notice"><b>' + esc(t("cr.wait")) + "</b></div>";
      return;
    }
    note.hidden = true; note.innerHTML = "";
    var b = S.bal;
    if (!b) { balEl.hidden = sendEl.hidden = histEl.hidden = true; return; }
    var act0 = document.activeElement, keep = null;
    if (!to && act0 && act0.getAttribute && act0.getAttribute("data-f") && (sendEl.contains(act0) || histEl.contains(act0)))
      keep = { f: act0.getAttribute("data-f"), sel: act0.selectionStart !== undefined && act0.selectionStart !== null ? [act0.selectionStart, act0.selectionEnd] : null };
    balEl.hidden = sendEl.hidden = histEl.hidden = false;
    if (b.removed === true) {   /* section 151 (P147): a computer its owner removed shows the one card: no form, no address, no history */
      tickOff(); S.draft = null; S.view = "fields";
      balEl.innerHTML = balHTML(b); sendEl.hidden = histEl.hidden = true; sendEl.innerHTML = ""; histEl.innerHTML = "";
      return;
    }
    balEl.innerHTML = balHTML(b);
    sendEl.innerHTML = sendHTML(b);
    histEl.innerHTML = histHTML(b);
    var go = to || keep;
    if (go && go.row !== undefined) { var r = histEl.querySelector('[data-row="' + go.row + '"]') || histEl.querySelector("[data-row]"); if (r) r.focus(); }
    else if (go && go.f) {
      var el = sendEl.querySelector('[data-f="' + go.f + '"]') || histEl.querySelector('[data-f="' + go.f + '"]');
      if (!el && to) el = sendEl.querySelector("[data-f=to]") || sendEl.querySelector("[data-f]");
      if (el && !el.disabled) { el.focus(); if (keep && keep.sel && el.setSelectionRange) { try { el.setSelectionRange(keep.sel[0], keep.sel[1]); } catch (x) { /* not a text field */ } } }
      else if (el && to) { var alt = sendEl.querySelector("[data-f=to]"); if (alt) alt.focus(); }
    }
  }

  window.DNCredits = {
    on: function () { return S.on; },
    show: function () { S.view = "fields"; S.typed = { to: "", amt: "" }; S.fail = null; S.draft = null; S.sent = false; S.going = false; S.copied = false; S.note = null; draw(); load(); },
    /* 142.3: an address link the frame was handed ({to: forty characters | null}); a second one replaces the first */
    link: function (l) {
      S.link = { to: l && typeof l.to === "string" && /^[0-9a-f]{40}$/.test(l.to) ? l.to : null, at: Date.now() };
      linkUse();
    },
    linkHeld: function () { return !!S.link && Date.now() - S.link.at <= LINK_HOLD_MS; },
    /* 138.11: the engine's state says whether a source exists now (the node comes up after the engine, or loses its path) */
    source: function (on) {
      if (on && !S.on) { if (window.DNE && DNE.state === "up") probe(); }
      else if (!on && S.on) { leave(); S.on = false; S.bal = null; if (window.DNMain && DNMain.credits) DNMain.credits(false); }
    },
    hide: leave,
    render: function () { draw(); },
    engine: function (s) {
      if (s !== "up") {
        tickOff();
        S.on = false; S.sub = null; S.asking = false; S.getting = false; S.bal = null; S.err = null; S.busy = false; S.draft = null; S.view = "fields";
        S.hist = { items: [], more: false, next: null, busy: false, fail: false, loaded: false, pend: null, floor: false };
        if (window.DNMain && DNMain.credits) DNMain.credits(false);
      } else probe();
    }
  };
  if (window.DNE && DNE.state === "up") probe();   /* the engine was up before this file loaded */
})();
