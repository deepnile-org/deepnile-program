/* The place Friends (docs/program-spec.md 133; design spec 9b2, approved 25 Nov). main.js shows the place; this file
   fills it from friend.list and its watch: one sentence on what a friendship is, a row a friend, and on the computer
   that approves the card that invites one or takes a friend's code. The page never holds a friend's key (P-I28): a
   friend is named by his id. The code is on the screen only while this place shows (as section 95's).
   Section 137: the invite's link under its code, and a link the frame was handed: its code fills the field of "I have a
   code" and nothing is accepted by it (LK-I1); the person types the name and presses Accept.
   137.10 (P142): a link pasted into the code's field is read by the engine's friend.link (the one reader) and fills the
   same nine digits; and a QR picture of the invite's link, drawn by qr.js, behind QR_ON.
   Section 140 (P143): the keyed invite. The invite card shows one invite: the link first (the node's invite when it
   offers one), the code as the other way. A keyed link from outside or pasted opens the card that takes it: the page
   says that the sender is not known, asks for a name, and sends nothing before the press on Accept (LK-I10). An
   invite's text is drawn only in the card of the computer that made it (LK-I12). */
(function () {
  "use strict";
  function t(k) { return window.DNWords ? window.DNWords(k) : k; }
  function $(id) { return document.getElementById(id); }
  function ar() { return document.documentElement.lang === "ar"; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function bdi(s) { return "<bdi>" + esc(s) + "</bdi>"; }
  function name(s) { return '<bdi class="pr-name">' + esc(s) + "</bdi>"; }
  function fill(k, o) { var s = esc(t(k)); Object.keys(o || {}).forEach(function (n) { s = s.split("{" + n + "}").join(o[n]); }); return s; }
  function plain(k, o) { var s = t(k); Object.keys(o || {}).forEach(function (n) { s = s.split("{" + n + "}").join(o[n]); }); return s; }
  function day(unix) { return new Intl.DateTimeFormat(ar() ? "ar-EG-u-nu-latn" : "en-GB", { day: "numeric", month: "long", year: "numeric" }).format(new Date(unix * 1000)); }
  function grouped(d) { return d.replace(/(\d{3})(?=\d)/g, "$1 "); }
  /* 140.2: the time an invite ends, as a weekday and the hour and minute in the person's language */
  function when(unix) { return new Intl.DateTimeFormat(ar() ? "ar-EG-u-nu-latn" : "en-GB", { weekday: "long", hour: "2-digit", minute: "2-digit" }).format(new Date(unix * 1000)); }
  var KEYED = /^k[a-z2-7]{120}$/;   /* an invite's text (directory-spec 3b.12), as the engine's reader gives it */
  /* a code as typed: 0-9, the Arabic-Indic and the Persian digits; everything else dropped; nine at most */
  function digits(s) {
    var o = "";
    for (var i = 0; i < s.length && o.length < 9; i++) {
      var c = s.charCodeAt(i);
      if (c >= 48 && c <= 57) o += s.charAt(i);
      else if (c >= 0x660 && c <= 0x669) o += String(c - 0x660);
      else if (c >= 0x6F0 && c <= 0x6F9) o += String(c - 0x6F0);
    }
    return o;
  }
  /* list: friend.list's object; view: the card's own step while no run lives (menu, name, have); edit, ask: the row
     being renamed, the row whose ending is asked; typed: what the card's fields hold across a draw */
  /* link: a received link's code until the list says what this computer may do (137.3: ten minutes at most, in memory
     alone); linkSay: the words of a link that was not taken; fromLink: the code in the field came from a link;
     copied: which Copy was pressed ("code" or "link") */
  /* 140.3: take: a keyed invite the page holds for the card that takes it ({text, ends}); in memory alone, ten minutes
     at most, never drawn (LK-I12); reading: the engine's reader is being asked about a keyed link from outside */
  var S = { list: null, sub: null, asking: false, err: null, view: "menu", edit: null, ask: null, busy: false, fail: null, cardFail: null, copied: false, typed: { name: "", code: "", key: "" },
            link: null, linkSay: null, fromLink: false, focusTo: null, take: null, reading: false };
  var LINK_LIFE_MS = 600000;
  /* 137.10: the QR picture of the invite's link. OFF until its check has run (tools/app/test/test_qr.py: a second
     encoder must give the same modules) and a phone has read the picture at the end's trial: a picture that does not
     read is worse than none. The one constant to turn. */
  var QR_ON = !!(window.DNQR && DNQR.ON);   /* 142.3: the one constant is qr.js's */
  /* a pasted text that is not a code: anything but digits, spaces and the marks people put between groups */
  function notACode(s) { return /[^0-9\u0660-\u0669\u06F0-\u06F9\s.\-\u2013\u2014]/.test(s); }
  var host = null, headEl = null, rowsEl = null, cardEl = null, live = null, sayEl = null;

  function take(r) { S.list = r; S.err = null; draw(); }
  function load() {
    if (DNE.state !== "up" || S.sub !== null || S.asking) return;
    S.asking = true;
    DNE.watch("friend.list", function (ev, d) { if (ev === "friend.list" && d) take(d); }).then(function (m) {
      S.asking = false;
      if (m.ok) { S.sub = m.sub; take(m.r); if ($("place-friends").hidden) leave(); }
      else { S.err = (m.err && m.err.code) || "not_ready"; S.list = null; draw(); }
    });
  }
  function leave() {
    if (S.sub !== null) { DNE.unwatch(S.sub); S.sub = null; }
    S.edit = null; S.ask = null; S.fail = null; S.cardFail = null; S.copied = false;
    S.link = null; S.linkSay = null; S.fromLink = false; S.focusTo = null; S.typed = { name: "", code: "", key: "" };   /* 137.3: nothing of a link outlives the place (LK-I5) */
    S.take = null; if (takeTimer) { clearTimeout(takeTimer); takeTimer = null; }   /* 140.6: nor an invite's text (LK-I12) */
    if (cardEl) cardEl.innerHTML = "";
    if (sayEl) { sayEl.hidden = true; sayEl.textContent = ""; }
  }
  /* 137.3's table: what becomes of a received link once the page knows what this computer may do. agreed: the terms
     are agreed and an owner exists; L: friend.list's object, or null while it has not come (the code then waits) */
  function linkApply(agreed, L) {
    var l = S.link; if (!l) return;
    if (Date.now() - l.at > LINK_LIFE_MS) { S.link = null; return; }
    if (!agreed) { S.link = null; S.linkSay = "fr.link.setup"; return; }
    if (!L) return;
    S.link = null;
    if (!L.home) { S.linkSay = "fr.link.nothome"; return; }
    if (!l.code && !l.invite) { S.linkSay = "fr.link.bad"; return; }
    var inv = L.invite;
    if (inv && (inv.state === "showing" || inv.state === "joining")) { S.linkSay = "fr.f.busy"; return; }
    if (inv) { L.invite = null; DNE.call("friend.invite.cancel"); }   /* a finished run's last line: cleared as its OK clears it */
    S.cardFail = null; S.linkSay = null; S.edit = null; S.ask = null; S.take = null;
    if (l.invite) {   /* 140.3: a keyed link. The engine's one reader says when it ends; nothing is asked of the node and nothing accepted (LK-I10) */
      S.view = "menu"; S.typed = { name: "", code: "", key: "" }; S.fromLink = false; S.reading = true;
      DNE.call("friend.link", { link: "deepnile://friend/" + l.invite }).then(function (m) { S.reading = false; keyedRead(m, false); });
      return;
    }
    S.view = "have"; S.typed = { name: "", code: l.code }; S.fromLink = true;
    S.focusTo = { card: "iname" };
  }
  /* 140.3: the reader's answer for a keyed link (from outside, or pasted): the card that takes it, or the words why not */
  var takeTimer = null;
  function keyedRead(m, pasted) {
    if ($("place-friends").hidden) return;                     /* the place was left meanwhile: nothing kept */
    var r = m.ok && m.r, inv = S.list && S.list.invite;
    var say = function (k) { S.take = null; if (pasted) { S.fromLink = false; S.cardFail = k; draw({ card: "icode" }); } else { S.linkSay = k; draw(); } };
    if (inv && (inv.state === "showing" || inv.state === "joining")) { say("fr.f.busy"); return; }
    if (!r || typeof r.invite !== "string" || !KEYED.test(r.invite)) { say(m.ok || (m.err && m.err.code === "bad_request") ? "fr.k.bad" : m.err && m.err.d && m.err.d.why === "not_home" ? "fr.link.nothome" : "dv.fail"); return; }
    if (r.over) { say("fr.k.over"); return; }
    S.take = { text: r.invite, ends: typeof r.ends === "number" ? r.ends : 0 };
    if (takeTimer) clearTimeout(takeTimer);
    takeTimer = setTimeout(function () { takeTimer = null; if (S.take) { S.take = null; if (S.view === "take") { S.view = "menu"; draw(); } } }, LINK_LIFE_MS);   /* ten minutes at most */
    S.view = "take"; S.typed = { name: pasted ? S.typed.name : "", code: "" }; S.cardFail = null; S.linkSay = null; S.fromLink = false;
    draw({ card: "iname" });
  }
  function say(w) { if (live) { live.textContent = ""; setTimeout(function () { live.textContent = w; }, 30); } }
  function label(f) { return f.name || t("fr.noname"); }
  function find(id) { return ((S.list && S.list.friends) || []).filter(function (f) { return f.id === id; })[0]; }

  function onWords(f) {
    if (f.state === "waiting") return t("fr.waiting");
    if (f.devices <= 1) return t(f.on > 0 ? "fr.on1" : "fr.off1");
    return f.on > 0 ? plain(DNCountKey("fr.on", f.devices), { n: f.on, m: f.devices }) : t("fr.off");
  }
  function row(f, home) {
    var id = esc(f.id);
    if (S.ask === f.id) {
      return '<div class="dv-row dv-asks" data-id="' + id + '"><div class="dn-warn" role="group" aria-label="' + esc(plain("fr.endt", { name: label(f) })) + '"><p>' + fill("fr.endsure", { name: name(label(f)) }) + "</p>" +
        (S.fail === f.id ? '<p class="m-bad" role="alert">' + esc(t("dv.fail")) + "</p>" : "") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-act="keep" data-f="keep"' + (S.busy ? " disabled" : "") + ">" + esc(t("fr.endno")) +
        '</button><button type="button" class="dn-btn dn-removes dn-small" data-act="end" data-f="end"' + (S.busy ? " disabled" : "") + ">" + esc(t("fr.endyes")) + "</button></div></div></div>";
    }
    var since = f.since ? plain("fr.since", { d: day(f.since) }) : "";
    var words = [label(f), onWords(f)].concat(since && f.state === "mutual" ? [since] : []);
    var h = '<div class="dv-row' + (f.on > 0 ? "" : " is-off") + '" data-id="' + id + '" role="group" aria-label="' + esc(words.join(". ")) + '">';
    h += '<dn-icon name="friends"></dn-icon><div class="dv-body">';
    if (S.edit === f.id) {
      h += '<form class="dv-edit"><input class="dn-field" data-f="name" maxlength="64" spellcheck="false" autocomplete="off" aria-label="' + esc(t("fr.inv.name")) + '" value="' + esc(f.name || "") + '">' +
        '<button type="submit" class="dn-btn dn-main dn-small" data-act="save" data-f="save"' + (S.busy ? " disabled" : "") + ">" + esc(t("dv.save")) +
        '</button><button type="button" class="dn-btn dn-quiet dn-small" data-act="leave" data-f="leave">' + esc(t("dv.cancel")) + "</button></form>" +
        (S.fail === f.id ? '<p class="m-bad" role="alert">' + esc(t("dv.fail")) + "</p>" : "");
    } else {
      h += '<div class="dv-who"><b>' + name(label(f)) + "</b>" +
        (home ? '<button type="button" class="dn-btn dn-quiet dn-round dv-pen" data-act="edit" data-f="edit" aria-label="' + esc(f.name ? plain("dv.rename", { name: f.name }) : t("fr.nameit")) + '" title="' + esc(t(f.name ? "dv.renamet" : "fr.nameit")) + '"><dn-icon name="edit"></dn-icon></button>' : "") + "</div>";
    }
    h += '<div class="dv-state"><i class="dn-dot' + (f.on > 0 ? "" : f.state === "waiting" ? " dn-waits" : " dn-not") + '"></i><span>' +
      (f.state === "mutual" && f.devices > 1 && f.on > 0 ? fill(DNCountKey("fr.on", f.devices), { n: bdi(f.on), m: bdi(f.devices) }) : esc(onWords(f))) + "</span></div>";
    if (since && f.state === "mutual") h += '<small class="dv-holds">' + fill("fr.since", { d: bdi(day(f.since)) }) + "</small>";
    h += "</div>";
    if (home && S.edit !== f.id) h += '<span class="dn-ctl"><button type="button" class="dn-btn dn-quiet dn-small" data-act="ask" data-f="ask">' + esc(t("fr.end")) + "</button></span>";
    return h + "</div>";
  }
  function act(id, a, el) {
    var f = find(id); if (!f) return;
    if (a === "edit") { S.edit = id; S.ask = null; S.fail = null; draw({ id: id, f: "name", select: true }); }
    else if (a === "leave") { S.edit = null; S.fail = null; draw({ id: id, f: "edit" }); }
    else if (a === "save") {
      var inp = el.closest(".dv-row").querySelector("[data-f=name]"), v = inp ? inp.value.trim() : "";
      if (!v || v === f.name) { S.edit = null; S.fail = null; draw({ id: id, f: "edit" }); return; }
      S.busy = true; S.fail = null; draw();
      DNE.call("friend.rename", { id: id, name: v }).then(function (m) {
        S.busy = false;
        if (m.ok) { S.edit = null; f.name = v; say(plain("dv.sr.named", { name: v })); draw({ id: id, f: "edit" }); }
        else { S.fail = id; draw({ id: id, f: "name" }); }
      });
    }
    else if (a === "ask") { S.ask = id; S.edit = null; S.fail = null; draw({ id: id, f: "keep" }); }
    else if (a === "keep") { S.ask = null; S.fail = null; draw({ id: id, f: "ask" }); }
    else if (a === "end") {
      S.busy = true; S.fail = null; draw();
      var was = label(f);
      DNE.call("friend.remove", { id: id }).then(function (m) {
        S.busy = false;
        if (m.ok) { S.ask = null; S.list.friends = S.list.friends.filter(function (x) { return x.id !== id; }); say(plain("fr.sr.ended", { name: was })); draw({ card: true }); }
        else { S.fail = id; draw({ id: id, f: "keep" }); }
      });
    }
  }

  /* ---- the card that makes a friend (the home only): this home's code, or a friend's */
  function triesText(n) { return n === 2 ? t("pr.show.tries2") : n === 1 ? t("pr.show.tries1") : t("pr.show.triesn").replace("{n}", n); }
  function cardHTML(inv) {
    var h = '<h3 class="dn-h3" id="fr-card-t">' + esc(t("fr.inv.t")) + "</h3>";
    var st = inv ? inv.state : S.view, nm = inv && inv.name ? name(inv.name) : "";
    var bound = !!(inv && inv.bound);   /* section 163 (P150): an invite made for one person's key: it has no code */
    var keyed = !!(inv && inv.keyed), until = inv && typeof inv.ends === "number" && inv.ends > 0 ? bdi(when(inv.ends)) : "";
    if (st === "showing" && keyed) {
      /* 140.1, 140.2: one invite. The link first, with what it is and until when; the code as the other way; one cancel for both.
         An invite found at the engine's start has no link and no name to show (the text is given once) */
      var hasLink = typeof inv.link === "string" && inv.link, hasCode = typeof inv.code === "string" && inv.code;
      if (!hasLink) {
        h += '<p class="dn-lead" id="fr-found">' + fill("fr.k.found", { t: until }) + "</p>";
      } else {
        h += '<p class="dn-lead" id="fr-ksend">' + fill(bound ? "fr.b.send" : "fr.k.send", { name: nm }) + "</p>" +
          '<div class="pr-codeline fr-linkline"><bdi class="fr-link" id="fr-link" dir="ltr" data-f="link" tabindex="-1" aria-describedby="fr-ksend">' + esc(inv.link) + "</bdi>" +
          '<button type="button" class="dn-btn dn-second dn-small dn-with-icon" data-c="copylink" data-f="copylink"><dn-icon name="copy"></dn-icon><span>' + esc(t(S.copied === "link" ? "fr.inv.copied" : "fr.inv.copylink")) + "</span></button></div>" +
          (until ? '<p class="pr-hint" id="fr-until">' + fill("fr.k.until", { t: until }) + "</p>" : "") + qrHTML(inv.link);
        if (hasCode) {
          h += '<p class="pr-hint" id="fr-codeh2">' + esc(t("fr.k.codeh")) + "</p>" +
            '<div class="pr-codeline"><span class="dn-code" id="fr-code" data-f="code" tabindex="-1" aria-label="' + esc(inv.code.split("").join(" ")) + '">' + esc(grouped(inv.code)) + "</span>" +
            '<button type="button" class="dn-btn dn-second dn-small dn-with-icon" data-c="copy" data-f="copy"><dn-icon name="copy"></dn-icon><span>' + esc(t(S.copied === "code" ? "fr.inv.copied" : "fr.inv.copy")) + "</span></button></div>" +
            (typeof inv.tries_left === "number" && inv.tries_left < 5 ? '<p class="dn-state" role="status"><i class="dn-dot pr-warn"></i><span>' + esc(triesText(inv.tries_left)) + "</span></p>" : "");
        } else h += '<p class="pr-hint" id="fr-nocode">' + esc(t(bound ? "fr.b.nocode" : "fr.k.nocode")) + "</p>";
      }
      h += '<div class="dn-actions"><button type="button" class="dn-btn dn-quiet dn-small" data-c="cancel" data-f="cancel">' + esc(t("fr.k.cancel")) + "</button></div>";
    } else if (st === "joining" && keyed) {
      /* 140.2, 140.3: the link was opened (the home that made it); looking, then signing (the home that takes it) */
      var looking = inv.side === "new" && inv.step !== "signing";
      h += '<div class="pr-run"><dn-chain links="2" r="14" running aria-hidden="true"></dn-chain><p class="pr-say" role="status">' +
        esc(t(inv.side === "home" ? "fr.k.opened" : looking ? "fr.k.looking" : "fr.acc.joining")) + "</p></div>" +
        (looking && until ? '<p class="pr-hint" id="fr-lookh">' + fill("fr.k.lookh", { t: until }) + "</p>" : "") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-quiet dn-small" data-c="cancel" data-f="cancel">' + esc(t("dv.cancel")) + "</button></div>";
    } else if (st === "failed" && keyed) {
      /* 140.2, 140.3: every ending in words (LK-I17); "ran out" carries the line of 140.8 */
      var kw = { expired: inv.side === "home" ? "fr.k.f.expmade" : "fr.k.f.exptaken", used: "fr.k.f.used", own: "fr.k.f.own", clock: "fr.f.clock", full: "fr.f.full", no_answer: "fr.k.f.no_answer",
                 full_other: "fr.f.full_other", old_other: "fr.f.old_other",
                 not_invited: inv.side === "home" ? "fr.b.f.made" : "fr.b.f.taken" }[inv.why] ||   /* 163.2: another key tried a bound invite */   /* 144.2: said by the other side */
        (inv.side === "new" ? "fr.k.f.othertaken" : "fr.k.f.other");
      h += '<p class="m-bad" role="alert">' + esc(t(kw)) + "</p>" +
        (inv.why === "expired" ? '<p class="pr-hint" id="fr-gap">' + esc(t("fr.k.gap")) + "</p>" : "") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-c="ok" data-f="ok">' + esc(t("fr.again")) + "</button></div>";
    } else if (st === "showing") {
      h += '<p class="dn-lead">' + fill("fr.inv.send", { name: nm }) + "</p>" +
        '<div class="pr-codeline"><span class="dn-code" id="fr-code" data-f="code" tabindex="-1" aria-label="' + esc(inv.code.split("").join(" ")) + '">' + esc(grouped(inv.code)) + "</span>" +
        '<button type="button" class="dn-btn dn-second dn-small dn-with-icon" data-c="copy" data-f="copy"><dn-icon name="copy"></dn-icon><span>' + esc(t(S.copied === "code" ? "fr.inv.copied" : "fr.inv.copy")) + "</span></button></div>" +
        (typeof inv.link === "string" && inv.link ? '<p class="pr-hint" id="fr-linkh">' + esc(t("fr.inv.linkh")) + "</p>" +   /* 137.3: the same code, written as an address */
          '<div class="pr-codeline fr-linkline"><bdi class="fr-link" id="fr-link" dir="ltr" data-f="link" tabindex="-1" aria-describedby="fr-linkh">' + esc(inv.link) + "</bdi>" +
          '<button type="button" class="dn-btn dn-second dn-small dn-with-icon" data-c="copylink" data-f="copylink"><dn-icon name="copy"></dn-icon><span>' + esc(t(S.copied === "link" ? "fr.inv.copied" : "fr.inv.copylink")) + "</span></button></div>" +
          qrHTML(inv.link) : "") +
        (typeof inv.tries_left === "number" && inv.tries_left < 5 ? '<p class="dn-state" role="status"><i class="dn-dot pr-warn"></i><span>' + esc(triesText(inv.tries_left)) + "</span></p>" : "") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-quiet dn-small" data-c="cancel" data-f="cancel">' + esc(t("fr.inv.cancel")) + "</button></div>";
    } else if (st === "joining") {
      h += '<div class="pr-run"><dn-chain links="2" r="14" running aria-hidden="true"></dn-chain><p class="pr-say" role="status">' + esc(t("fr.acc.joining")) + "</p></div>" +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-quiet dn-small" data-c="cancel" data-f="cancel">' + esc(t("dv.cancel")) + "</button></div>";
    } else if (st === "done") {
      /* 140.2: a friend who came by a link this home sent: where the owner is told what "used" on the other side means; an
         invite found at the engine's start brings a friend with no name yet */
      h += '<p class="m-okline" role="status"><i class="m-dot"></i><span>' + (nm ? fill("fr.inv.done", { name: nm }) : esc(t("fr.k.done0"))) + "</span></p>" +
        (keyed && !bound && inv.side === "home" && nm ? '<p class="pr-hint" id="fr-doneh">' + fill("fr.k.doneh", { name: nm }) + "</p>" : "") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-c="ok" data-f="ok">' + esc(t("fr.inv.ok")) + "</button></div>";
    } else if (st === "failed") {
      var why = { timeout: 1, tries: 1, own: 1, clock: 1, code: 1, full: 1, no_answer: 1, not_found: 1, full_other: 1, old_other: 1 }[inv.why] ? inv.why : "other";   /* 143.7, 144.2 */
      h += '<p class="m-bad" role="alert">' + esc(t("fr.f." + why)) + "</p>" +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-c="ok" data-f="ok">' + esc(t("fr.again")) + "</button></div>";
    } else if (st === "name") {
      h += '<form class="pr-field" data-form="invite"><label class="dn-label" for="fr-name">' + esc(t("fr.inv.name")) + "</label>" +
        '<input class="dn-field" id="fr-name" data-f="iname" maxlength="64" spellcheck="false" autocomplete="off" value="' + esc(S.typed.name) + '"><p class="pr-hint">' + esc(t("fr.inv.nameh")) + "</p>" +
        /* 163.2: the invited person's key, optional; with it the invite works for that person alone */
        '<label class="dn-label" for="fr-for">' + esc(t("fr.b.for")) + "</label>" +
        '<input class="dn-field fr-keyin" id="fr-for" data-f="ikey" dir="ltr" maxlength="100" spellcheck="false" autocomplete="off" autocapitalize="off" aria-describedby="fr-forh" value="' + esc(S.typed.key || "") + '">' +
        '<p class="pr-hint" id="fr-forh">' + esc(t("fr.b.forh")) + "</p>" +
        (S.cardFail ? '<p class="m-bad" role="alert" id="fr-cardfail">' + esc(t(S.cardFail)) + "</p>" : "") +
        '<div class="dn-actions"><button type="submit" class="dn-btn dn-main dn-small" data-f="go"' + (S.busy || !S.typed.name.trim() ? " disabled" : "") + ">" + esc(t("fr.inv.get")) +
        '</button><button type="button" class="dn-btn dn-quiet dn-small" data-c="back" data-f="back">' + esc(t("fr.back")) + "</button></div></form>";
    } else if (st === "take" && S.take) {
      /* 140.3: the card that takes a keyed invite. The text is never drawn. The link carries no name, so the page
         says that the sender is not known before it asks for anything (LK-I18); nothing is sent before the press (LK-I10) */
      h += '<form class="pr-field" data-form="take"><p class="dn-state" role="status" id="fr-ready"><i class="dn-dot"></i><span>' +
        (S.take.ends ? fill("fr.k.ready", { t: bdi(when(S.take.ends)) }) : esc(t("fr.k.ready").split("{t}")[0])) + "</span></p>" +
        '<p class="dn-state" id="fr-who"><i class="dn-dot pr-warn"></i><span>' + esc(t("fr.k.who")) + "</span></p>" +
        '<label class="dn-label" for="fr-name">' + esc(t("fr.inv.name")) + "</label>" +
        '<input class="dn-field" id="fr-name" data-f="iname" maxlength="64" spellcheck="false" autocomplete="off" aria-describedby="fr-who" value="' + esc(S.typed.name) + '"><p class="pr-hint">' + esc(t("fr.inv.nameh")) + "</p>" +
        (S.cardFail ? '<p class="m-bad" role="alert">' + esc(t(S.cardFail)) + "</p>" : "") +
        '<div class="dn-actions"><button type="submit" class="dn-btn dn-main dn-small" data-f="go"' + (S.busy || !S.typed.name.trim() ? " disabled" : "") + ">" + esc(t("fr.acc.go")) +
        '</button><button type="button" class="dn-btn dn-quiet dn-small" data-c="back" data-f="back">' + esc(t("fr.back")) + "</button></div></form>";
    } else if (st === "have") {
      h += '<form class="pr-field" data-form="accept">' + (S.fromLink ? '<p class="dn-state" role="status" id="fr-linkgot"><i class="dn-dot"></i><span>' + esc(t("fr.link.got")) + "</span></p>" : "") +
        '<label class="dn-label" for="fr-codein">' + esc(t("pr.join.label")) + "</label>" +
        '<input class="dn-field dn-code-in" id="fr-codein" data-f="icode" inputmode="numeric" autocomplete="off" spellcheck="false" aria-describedby="fr-codeh" value="' + esc(grouped(S.typed.code)) + '">' +
        '<p class="pr-hint" id="fr-codeh">' + esc(t("fr.acc.hint")) + "</p>" +
        '<label class="dn-label" for="fr-name">' + esc(t("fr.inv.name")) + "</label>" +
        '<input class="dn-field" id="fr-name" data-f="iname" maxlength="64" spellcheck="false" autocomplete="off" value="' + esc(S.typed.name) + '"><p class="pr-hint">' + esc(t("fr.inv.nameh")) + "</p>" +
        (S.cardFail ? '<p class="m-bad" role="alert">' + esc(t(S.cardFail)) + "</p>" : "") +
        '<div class="dn-actions"><button type="submit" class="dn-btn dn-main dn-small" data-f="go"' + (S.busy || S.typed.code.length !== 9 || !S.typed.name.trim() ? " disabled" : "") + ">" + esc(t("fr.acc.go")) +
        '</button><button type="button" class="dn-btn dn-quiet dn-small" data-c="back" data-f="back">' + esc(t("fr.back")) + "</button></div></form>" +
        /* 163.2: this owner's own key, shown after a press and never before; it leaves with the card */
        '<div class="fr-mine" id="fr-mine"><p class="pr-hint" id="fr-mineh"><b>' + esc(t("fr.b.mine")) + "</b> " + esc(t("fr.b.mineh")) + "</p>" +
        (typeof S.mykey === "string" && S.mykey !== "fail"
          ? '<div class="pr-codeline"><bdi dir="ltr" class="fr-link" id="fr-mykey" data-f="mykey" tabindex="-1" aria-describedby="fr-mineh">' + esc((S.mykey.match(/.{1,4}/g) || []).join(" ")) + "</bdi>" +
            '<button type="button" class="dn-btn dn-second dn-small dn-with-icon" data-c="copykey" data-f="copykey"><dn-icon name="copy"></dn-icon><span>' + esc(t(S.copied === "key" ? "fr.inv.copied" : "fr.b.copykey")) + "</span></button></div>"
          : '<div class="dn-actions"><button type="button" class="dn-btn dn-quiet dn-small" data-c="showkey" data-f="showkey">' + esc(t("fr.b.show")) + "</button></div>" +
            (S.mykey === "fail" ? '<p class="m-bad" role="alert" id="fr-nokey">' + esc(t("fr.b.nokey")) + "</p>" : "")) +
        "</div>";
    } else {
      h += '<p class="dn-lead">' + esc(t("fr.inv.s")) + "</p>" +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-main dn-small" data-c="new" data-f="new">' + esc(t("fr.inv.new")) +
        '</button><button type="button" class="dn-btn dn-second dn-small" data-c="have" data-f="have">' + esc(t("fr.inv.have")) + "</button></div>";
    }
    return h;
  }
  /* 137.10: the link as a QR picture, with its words; the link itself stands above it as text (the picture's text
     alternative). Nothing when the picture is off, the encoder is not loaded, or the link is not one it draws */
  function qrHTML(link) {
    if (!QR_ON || !window.DNQR) return "";
    var pic = DNQR.svg(link, t("fr.inv.qralt"));
    return pic ? '<figure class="fr-qrbox" id="fr-qr">' + pic + '<figcaption class="pr-hint">' + esc(t("fr.inv.qrh")) + "</figcaption></figure>" : "";
  }
  /* 137.10: a link pasted into the code's field. The engine's reader says its nine digits or refuses it; the digits
     fill the field and nothing is accepted (LK-I1): the name and the press on Accept are the person's */
  function pasted(text) {
    var link = String(text || "").trim();
    S.linkSay = null; S.cardFail = null;
    if (!link || link.length > 200) { S.cardFail = "fr.link.paste"; draw({ card: "icode" }); return; }
    DNE.call("friend.link", { link: link }).then(function (m) {
      if (S.view !== "have" || (S.list && S.list.invite)) return;   /* the card moved on meanwhile */
      if (m.ok && m.r && typeof m.r.invite === "string") { keyedRead(m, true); return; }   /* 140.3: a keyed link: the card that takes it */
      if (m.ok && m.r && typeof m.r.code === "string" && /^[0-9]{9}$/.test(m.r.code)) {
        S.typed.code = m.r.code; S.fromLink = true; S.cardFail = null;
        draw({ card: S.typed.name.trim() ? "go" : "iname" });
      } else {
        S.fromLink = false;
        S.cardFail = m.err && m.err.code === "bad_request" ? "fr.link.paste" : "dv.fail";
        draw({ card: "icode" });
      }
    });
  }
  function failKey(m) {
    var e = m.err || {}, why = e.d && e.d.why;
    if (e.code === "busy") return "fr.f.busy";
    if (why === "cancelled") return null;   /* 143.5: this person's own Cancel came first: nothing to say */
    if (why === "full") return "fr.f.full";
    if (why === "not_home") return "fr.joined0";   /* P142: the node says this is not the computer that approves */
    if (e.code === "bad_request" && why === "code") return "fr.f.code";
    /* 163.2: what the engine or the node refuses of a bound invite, each in words */
    if (e.code === "bad_request" && why === "key") return "fr.b.badkey";
    if (e.code === "bad_request" && why === "ownkey") return "fr.b.ownkey";
    if (why === "old_bound") return "fr.b.old";
    /* 140.3: what the engine or the node refuses of an invite's text, each in words */
    if (e.code === "bad_request" && why === "invite") return "fr.k.bad";
    if (e.code === "bad_request" && why === "over") return "fr.k.over";
    if (e.code === "bad_request" && why === "own") return "fr.k.f.own";
    if (why === "linked") return "fr.k.linked";
    if (why === "old") return "fr.k.old";
    return "dv.fail";
  }
  function cardAct(a) {
    S.linkSay = null;   /* 137.3: a link's words leave at the next press in the card */
    if (a !== "copy" && a !== "copylink" && a !== "copykey" && a !== "showkey") S.fromLink = false;
    if (a === "showkey") {   /* 163.2 (BI-I4): this owner's own key, asked by this press alone */
      DNE.call("friend.key").then(function (m) {
        if (S.view !== "have") return;   /* the card moved on meanwhile */
        var got = m.ok && m.r && typeof m.r.key === "string" && /^[0-9a-f]{64}$/.test(m.r.key);
        S.mykey = got ? m.r.key : "fail";
        draw({ card: got ? "copykey" : "showkey" });
      });
      return;
    }
    if (a === "copykey") {
      var mk = typeof S.mykey === "string" && S.mykey !== "fail" ? S.mykey : "";
      if (mk && navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(mk).then(function () { S.copied = "key"; say(t("fr.inv.copied")); draw({ card: "copykey" }); }, function () { /* the key stays on the screen to be selected */ });
      return;
    }
    if (a === "back" || a === "new" || a === "cancel" || a === "ok") S.mykey = null;
    if (a === "new") { S.view = "name"; S.cardFail = null; draw({ card: "iname" }); }
    else if (a === "have") { S.view = "have"; S.cardFail = null; draw({ card: "icode" }); }
    else if (a === "back") { S.view = "menu"; S.cardFail = null; S.typed = { name: "", code: "", key: "" }; S.take = null; draw({ card: "new" }); }   /* (140.3: Back drops a held invite) */
    else if (a === "copy") {
      var code = S.list && S.list.invite && S.list.invite.code;
      if (code && navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(code).then(function () { S.copied = "code"; say(t("fr.inv.copied")); draw({ card: "copy" }); }, function () { /* the code stays on the screen to be read */ });
    }
    else if (a === "copylink") {
      var link = S.list && S.list.invite && S.list.invite.link;
      if (link && navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(link).then(function () { S.copied = "link"; say(t("fr.inv.copied")); draw({ card: "copylink" }); }, function () { /* the link stays on the screen to be selected */ });
    }
    else if (a === "cancel" || a === "ok") {
      S.copied = false;
      DNE.call("friend.invite.cancel").then(function () { S.view = "menu"; S.typed = { name: "", code: "", key: "" }; if (S.list) S.list.invite = null; draw({ card: "new" }); });
    }
  }
  function submit(kind) {
    if (S.busy) return;
    var nm = S.typed.name.trim();
    if (!nm || (kind === "accept" && S.typed.code.length !== 9)) return;
    if (kind === "take") {   /* 140.3: the person's press on Accept, with a name typed: the one thing that sends an invite's text on (LK-I10) */
      var tk = S.take; if (!tk) return;
      S.busy = true; S.cardFail = null; draw();
      DNE.call("friend.take", { invite: tk.text, name: nm }).then(function (m) {
        S.busy = false;
        var why = m.err && m.err.d && m.err.d.why;
        if (m.ok) {
          S.take = null; S.typed = { name: "", code: "", key: "" }; S.view = "menu";
          if (S.list) S.list.invite = { state: "joining", name: nm, keyed: true, side: "new", step: "looking", ends: tk.ends };
          draw({ card: "cancel" });
        } else if ({ invite: 1, over: 1, own: 1, linked: 1, old: 1 }[why]) {   /* the text is of no more use: dropped, its words in the field's place */
          S.take = null; S.view = "have"; S.typed = { name: "", code: "", key: "" }; S.cardFail = failKey(m); draw({ card: "icode" });
        } else { S.cardFail = failKey(m); draw({ card: "iname" }); }
      });
      return;
    }
    /* 163.2: the key as pasted, its spaces and dashes dropped; a text that is not one is refused here in the engine's own words */
    var fk = kind === "invite" ? String(S.typed.key || "").replace(/[\s\-]/g, "") : "";
    if (fk && !/^[0-9a-fA-F]{64}$/.test(fk)) { S.cardFail = "fr.b.badkey"; draw({ card: "ikey" }); return; }
    S.busy = true; S.cardFail = null; draw();
    (kind === "invite" ? DNE.call("friend.invite", fk ? { name: nm, "for": fk } : { name: nm }) : DNE.call("friend.accept", { code: S.typed.code, name: nm })).then(function (m) {
      S.busy = false;
      if (m.ok) {
        S.typed = { name: "", code: "", key: "" }; S.view = "menu"; S.fromLink = false;
        if (S.list) S.list.invite = kind === "invite" ? { state: "showing", side: "home", code: m.r.code, link: m.r.link || null, keyed: !!m.r.keyed, bound: !!m.r.bound, ends: m.r.ends, life_s: m.r.life_s, tries_left: 5, name: nm } : { state: "joining", name: nm };
        draw({ card: kind === "invite" ? (m.r.keyed ? "link" : "code") : "cancel" });   /* 140.1: the link is the first way when the node gave one */
      } else {
        S.cardFail = failKey(m);
        var atKey = S.cardFail === "fr.b.badkey" || S.cardFail === "fr.b.ownkey" || S.cardFail === "fr.b.old";
        draw({ card: kind === "invite" ? (atKey ? "ikey" : "iname") : "icode" });
      }
    });
  }

  function build() {
    host = $("fr-cards"); if (!host || headEl) return;
    headEl = document.createElement("section"); headEl.className = "dn-card fr-head"; headEl.id = "fr-head";
    rowsEl = document.createElement("section"); rowsEl.className = "dn-card dv-list"; rowsEl.id = "fr-list";
    cardEl = document.createElement("section"); cardEl.className = "dn-card pr-card fr-card"; cardEl.id = "fr-card"; cardEl.setAttribute("aria-labelledby", "fr-card-t");
    live = document.createElement("p"); live.className = "dn-vh"; live.setAttribute("role", "status"); live.setAttribute("aria-live", "polite");
    sayEl = document.createElement("p"); sayEl.className = "m-bad fr-linksay"; sayEl.id = "fr-linksay"; sayEl.setAttribute("role", "alert"); sayEl.hidden = true;   /* 137.3: a link that was not taken */
    host.appendChild(sayEl); host.appendChild(headEl); host.appendChild(rowsEl); host.appendChild(cardEl); host.appendChild(live);
    rowsEl.addEventListener("click", function (e) {
      var b = e.target.closest("[data-act]"); if (!b || b.disabled || b.type === "submit") return;
      act(b.closest("[data-id]").getAttribute("data-id"), b.getAttribute("data-act"), b);
    });
    rowsEl.addEventListener("submit", function (e) { e.preventDefault(); var r = e.target.closest("[data-id]"); act(r.getAttribute("data-id"), "save", e.target); });
    rowsEl.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      var r = e.target.closest("[data-id]"); if (!r) return;
      var id = r.getAttribute("data-id");
      if (S.edit === id) { e.preventDefault(); e.stopPropagation(); act(id, "leave"); }
      else if (S.ask === id && !S.busy) { e.preventDefault(); e.stopPropagation(); act(id, "keep"); }
    });
    cardEl.addEventListener("click", function (e) { var b = e.target.closest("[data-c]"); if (b && !b.disabled) cardAct(b.getAttribute("data-c")); });
    cardEl.addEventListener("submit", function (e) { e.preventDefault(); submit(e.target.getAttribute("data-form")); });
    cardEl.addEventListener("input", function (e) {
      var f = e.target.getAttribute("data-f");
      if (f === "iname") S.typed.name = e.target.value;
      else if (f === "ikey") { S.typed.key = e.target.value; if (S.cardFail && S.cardFail.indexOf("fr.b.") === 0) { S.cardFail = null; draw(); return; } }   /* 163.2: a refusal of the key leaves when the field changes */
      else if (f === "icode") { S.typed.code = digits(e.target.value); var g = grouped(S.typed.code); if (e.target.value !== g) e.target.value = g; }
      var go = cardEl.querySelector("[data-f=go]");
      if (go) go.disabled = S.busy || !S.typed.name.trim() || (S.view === "have" && S.typed.code.length !== 9);
    });
    cardEl.addEventListener("paste", function (e) {   /* 137.10: a pasted link, read by the engine; a pasted code goes on as typed */
      if (!e.target.getAttribute || e.target.getAttribute("data-f") !== "icode") return;
      var text = e.clipboardData && e.clipboardData.getData ? e.clipboardData.getData("text") : "";
      if (!text || !notACode(text)) return;
      e.preventDefault();
      pasted(text);
    });
    cardEl.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !(S.list && S.list.invite) && S.view !== "menu") { e.preventDefault(); e.stopPropagation(); cardAct("back"); }
    });
  }

  /* to: where the focus goes after this draw ({id, f} a row's control; {card: f} the card's); else it stays */
  function draw(to) {
    build(); if (!host) return;
    var agreed = window.DNMain && DNMain.state().agreed, note = $("fr-note");
    if (S.link && DNE.state === "up" && window.DNMain && DNMain.state().known) linkApply(!!agreed && !(!S.list && S.err === "not_ready"), S.list);   /* 137.3 */
    if (!to && S.focusTo) { to = S.focusTo; }
    S.focusTo = null;
    var sayNow = S.linkSay ? t(S.linkSay) : "";
    if (sayEl.textContent !== sayNow) sayEl.textContent = sayNow;
    sayEl.hidden = !sayNow;
    if (!agreed || (!S.list && S.err === "not_ready")) {
      headEl.hidden = rowsEl.hidden = cardEl.hidden = true; note.hidden = false;
      note.innerHTML = '<div class="dn-notice"><b>' + esc(t("fr.wait")) + "</b></div>";
      return;
    }
    note.hidden = true; note.innerHTML = "";
    headEl.hidden = false;
    headEl.innerHTML = '<p class="fr-what">' + esc(t("fr.lead")) + '</p><p class="dv-line fr-priv">' + esc(t("fr.priv")) + "</p>";
    var L = S.list;
    if (!L) { rowsEl.hidden = cardEl.hidden = true; return; }
    var act0 = document.activeElement, keep = null, typedName = null;
    if (!to && act0 && act0.getAttribute && act0.getAttribute("data-f")) {
      if (rowsEl.contains(act0)) { keep = { id: act0.closest("[data-id]").getAttribute("data-id"), f: act0.getAttribute("data-f") }; if (keep.f === "name") typedName = [act0.value, act0.selectionStart, act0.selectionEnd]; }
      else if (cardEl.contains(act0)) keep = { card: act0.getAttribute("data-f"), sel: act0.selectionStart !== undefined ? [act0.selectionStart, act0.selectionEnd] : null };
    }
    var home = !!L.home, fs = L.friends || [];
    rowsEl.hidden = false;
    rowsEl.innerHTML = (fs.length ? fs.map(function (f) { return row(f, home); }).join("") : L.known ? '<p class="dv-look fr-none">' + esc(t("fr.none")) + "</p>" : "") +
      (!home && L.known ? '<p class="dv-line">' + esc(t("fr.joined0")) + "</p>" : "");
    if (!fs.length && !L.known) rowsEl.hidden = true;
    cardEl.hidden = !home;
    if (home) cardEl.innerHTML = cardHTML(L.invite || null);
    var go = to || keep;
    if (go && go.card) {
      var cf = go.card === true ? cardEl.querySelector("[data-f]") : cardEl.querySelector('[data-f="' + go.card + '"]') || cardEl.querySelector("[data-f]");
      if (cf) { cf.focus(); if (keep && keep.sel && cf.setSelectionRange) { try { cf.setSelectionRange(keep.sel[0], keep.sel[1]); } catch (x) { /* not a text field */ } } }
    } else if (go && go.id) {
      var r = rowsEl.querySelector('[data-id="' + go.id + '"]'), f = r && (r.querySelector('[data-f="' + go.f + '"]') || r.querySelector("[data-f]"));
      if (f) {
        f.focus();
        if (typedName && f.getAttribute("data-f") === "name") { f.value = typedName[0]; try { f.setSelectionRange(typedName[1], typedName[2]); } catch (x) { /* not a text field */ } }
        else if (go.select && f.select) f.select();
      }
    }
  }

  window.DNFriends = {
    show: function () { S.view = "menu"; S.typed = { name: "", code: "", key: "" }; S.fromLink = false; S.take = null; draw(); load(); },
    /* section 137: a friend's link the frame was handed ({code: nine digits, or null for one that is not whole}); main.js
       has shown the place first. linkHeld: a link waits here (main.js tells the setup's page that one came, never its code) */
    link: function (l) {
      S.link = { code: l && typeof l.code === "string" && /^[0-9]{9}$/.test(l.code) ? l.code : null, invite: null, at: Date.now() };
      if (!S.link.code && l && typeof l.invite === "string" && KEYED.test(l.invite)) S.link.invite = l.invite;   /* 140.5 (LK-I11): or an invite's 121 characters, checked again */
      S.linkSay = null; draw();
    },
    linkHeld: function () { return !!S.link; },
    hide: leave,
    render: function () { draw(); },
    engine: function (s) { if (s !== "up") { S.sub = null; S.asking = false; S.list = null; S.busy = false; } else if (!$("place-friends").hidden) load(); }
  };
})();
