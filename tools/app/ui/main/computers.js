/* The place My computers (docs/program-spec.md 132; design spec 9b2, approved 25 Nov). main.js shows the place; this
   file fills it from device.list and its watch: the owner's chain and the parts his computers hold, a row a computer,
   a rename and a removal on the computer that approves, and section 95's card for adding one (pair.js draws it). The
   page never holds a whole device key (DV-I4): a computer is named by its id, the key's first 16 characters. */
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
  function when(ms) {
    return new Intl.DateTimeFormat(ar() ? "ar-EG-u-nu-latn" : "en-GB", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }).format(new Date(ms));
  }
  /* list: device.list's object; at: when it came (a row's "seen" counts back from it); sub: the watch; err: its refusal's
     code; models: the names of model.list; edit, ask: the row being renamed, the row whose removal is asked; busy: an op
     runs; fail: the row whose op did not work; since: when the place opened (the first ten seconds say "looking") */
  var S = { list: null, at: 0, sub: null, asking: false, err: null, models: {}, edit: null, ask: null, busy: false, fail: null, since: 0, lookT: 0 };
  var host = null, top = null, rowsEl = null, pairEl = null, live = null;

  function take(r) { S.list = r; S.at = Date.now(); S.err = null; if (r && r.known) { clearTimeout(S.lookT); S.lookT = 0; } draw(); }
  function load() {
    if (DNE.state !== "up" || S.sub !== null || S.asking) return;
    S.asking = true;
    DNE.watch("device.list", function (ev, d) { if (ev === "device.list" && d) take(d); }).then(function (m) {
      S.asking = false;
      if (m.ok) { S.sub = m.sub; take(m.r); if ($("place-computers").hidden) leave(); }
      else { S.err = (m.err && m.err.code) || "not_ready"; S.list = null; draw(); }
    });
    DNE.call("model.list").then(function (m) { if (m.ok) { (m.r || []).forEach(function (x) { S.models[x.id] = x.name; }); draw(); } });
  }
  function leave() { if (S.sub !== null) { DNE.unwatch(S.sub); S.sub = null; } S.edit = null; S.ask = null; S.fail = null; clearTimeout(S.lookT); S.lookT = 0; }

  function label(d) { return d.name || t("dv.noname"); }
  function on(d) { return d.state === "here" || d.state === "online"; }
  function modelName(id) { return S.models[id] || id; }

  /* ---- the head: the chain of the computers that are on, and the parts they hold of the model most of them hold */
  function head(devs) {
    var up = devs.filter(on), by = {}, best = null;
    up.forEach(function (d) {
      (d.parts || []).forEach(function (p) {
        if (!p.held) return;
        var m = by[p.model] = by[p.model] || { id: p.model, of: p.of, who: 0, lit: {}, held: {} };
        m.who++; m.held[d.id] = p.held;
        (p.at || []).forEach(function (k) { if (k < m.of) m.lit[k] = true; });
      });
    });
    Object.keys(by).forEach(function (k) {
      var m = by[k]; m.n = Object.keys(m.lit).length;
      if (!best || m.who > best.who || (m.who === best.who && m.n > best.n)) best = m;
    });
    /* no names under the links: two long names run into each other at this size, and the rows below name each computer */
    var h = '<dn-chain links="' + up.length + '" r="16" aria-hidden="true"' +
      (best ? ' inside="' + up.map(function (d) { return best.held[d.id] || ""; }).join(",") + '"' : "") + "></dn-chain>";
    if (best) {
      var lit = Object.keys(best.lit).map(Number).sort(function (a, b) { return a - b; });
      var say = best.n >= best.of ? plain("dv.all", { m: modelName(best.id) }) : plain("dv.some", { n: best.n, p: best.of, m: modelName(best.id) });
      h += '<dn-parts count="' + best.of + '" on="' + lit.join(",") + '" label="' + esc(say) + '"></dn-parts>' +
        '<p class="dv-say">' + (best.n >= best.of ? fill("dv.all", { m: bdi(modelName(best.id)) }) : fill("dv.some", { n: bdi(best.n), p: bdi(best.of), m: bdi(modelName(best.id)) })) + "</p>";
    }
    return h;
  }

  /* ---- a computer's row */
  function stateWords(d) {
    if (d.state === "here") return t("dv.here");
    if (d.state === "online") return t("dv.on");
    if (d.state === "removed") return t("dv.removed");
    return typeof d.seen === "number" ? plain("dv.offs", { d: when(S.at - d.seen * 1000) }) : t("dv.off");
  }
  function partsWords(d) {
    return (d.parts || []).filter(function (p) { return p.held; }).map(function (p) { return plain("dv.holds", { n: p.held, p: p.of, m: modelName(p.model) }); });
  }
  /* P142 (132.9): which computers are not on the newest recovery words, by what each one's own program last said
     (the engine's `words`: old, new, same, or nothing when that computer did not say). On another computer's row:
     it is behind this one. On this computer's row: another one is ahead of it. */
  function wordsLine(d) {
    if (d.state === "removed") return "";
    if (d.state === "here") return ((S.list && S.list.devices) || []).some(function (x) { return x.words === "new" && x.state !== "removed"; }) ? t("dv.w.here") : "";
    if (d.words !== "old") return "";
    /* section 152 (P147, RB-I1): a record kept from before the node's restart, or told by another of the owner's
       computers, is said with the moment it was said, never as "now". The two are not told apart: a person can act on
       how fresh the fact is, not on who said it */
    if ((d.words_by === "kept" || d.words_by === "told") && typeof d.words_age === "number" && d.words_age >= 0) return plain("dv.w.oldk", { d: when(S.at - d.words_age * 1000) });
    return t("dv.w.old");
  }
  function row(d, home) {
    var id = esc(d.id), gone = d.state === "removed";
    if (S.ask === d.id && !gone) {
      return '<div class="dv-row dv-asks" data-id="' + id + '"><div class="dn-warn" role="group" aria-label="' + esc(plain("dv.rmt", { name: label(d) })) + '"><p>' + fill("dv.rmsure", { name: name(label(d)) }) + "</p>" +
        (S.fail === d.id ? '<p class="m-bad" role="alert">' + esc(t(S.failKey || "dv.fail")) + "</p>" : "") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-act="keep" data-f="keep"' + (S.busy ? " disabled" : "") + ">" + esc(t("dv.rmno")) +
        '</button><button type="button" class="dn-btn dn-removes dn-small" data-act="remove" data-f="remove"' + (S.busy ? " disabled" : "") + ">" + esc(t("dv.rmyes")) + "</button></div></div></div>";
    }
    var wl = wordsLine(d);
    var chk = !gone && d.check === "held" ? t("dv.chk") : "";   /* section 148.3 (P146): a second look at this computer's work is open; no amount here */
    /* section 155.2 (P148): kept out until a day: that line in the other's place, never both (PV-I8); a day that passed says nothing */
    if (!gone && typeof d.out_until === "number" && d.out_until * 1000 > Date.now())
      chk = plain("dv.out", { day: new Intl.DateTimeFormat(ar() ? "ar-EG-u-nu-latn" : "en-GB", { day: "numeric", month: "long", year: "numeric" }).format(new Date(d.out_until * 1000)) });
    var words = [label(d), stateWords(d)].concat(d.home ? [t("dv.home")] : [], d.system ? [d.system] : [], gone ? [] : partsWords(d), wl ? [wl] : [], chk ? [chk] : []);
    var h = '<div class="dv-row' + (on(d) ? "" : " is-off") + (gone ? " is-gone" : "") + '" data-id="' + id + '" role="group" aria-label="' + esc(words.join(". ")) + '">';
    h += '<dn-icon name="computer"></dn-icon><div class="dv-body">';
    if (S.edit === d.id) {
      h += '<form class="dv-edit"><input class="dn-field" data-f="name" maxlength="64" spellcheck="false" autocomplete="off" aria-label="' + esc(t("dv.name")) + '" value="' + esc(d.name || "") + '">' +
        '<button type="submit" class="dn-btn dn-main dn-small" data-act="save" data-f="save"' + (S.busy ? " disabled" : "") + ">" + esc(t("dv.save")) +
        '</button><button type="button" class="dn-btn dn-quiet dn-small" data-act="leave" data-f="leave">' + esc(t("dv.cancel")) + "</button></form>" +
        (S.fail === d.id ? '<p class="m-bad" role="alert">' + esc(t(S.failKey || "dv.fail")) + "</p>" : "");
    } else {
      h += '<div class="dv-who"><b>' + name(label(d)) + "</b>" +
        (home && !gone ? '<button type="button" class="dn-btn dn-quiet dn-round dv-pen" data-act="edit" data-f="edit" aria-label="' + esc(plain("dv.rename", { name: label(d) })) + '" title="' + esc(t("dv.renamet")) + '"><dn-icon name="edit"></dn-icon></button>' : "") +
        (d.home ? '<span class="dn-tag">' + esc(t("dv.home")) + "</span>" : "") + "</div>";
    }
    h += '<div class="dv-state"><i class="dn-dot' + (on(d) ? "" : " dn-not") + '"></i><span>' + esc(stateWords(d)) + "</span>" + (d.system && !gone ? '<span class="dv-sys">' + bdi(d.system) + "</span>" : "") + "</div>";
    if (!gone) partsWords(d).forEach(function (w, i) { var p = d.parts.filter(function (x) { return x.held; })[i]; h += '<small class="dv-holds">' + fill("dv.holds", { n: bdi(p.held), p: bdi(p.of), m: bdi(modelName(p.model)) }) + "</small>"; });
    if (wl) h += '<small class="dv-holds dv-words">' + esc(wl) + "</small>";
    if (chk) h += '<small class="dv-holds dv-chk">' + esc(chk) + "</small>";
    h += "</div>";
    if (home && d.state !== "here" && !gone && S.edit !== d.id) h += '<span class="dn-ctl"><button type="button" class="dn-btn dn-quiet dn-small" data-act="ask" data-f="ask">' + esc(t("dv.rm")) + "</button></span>";
    return h + "</div>";
  }

  function say(w) { if (live) { live.textContent = ""; setTimeout(function () { live.textContent = w; }, 30); } }
  /* P142: the node no longer holds that computer (the engine's not_found): said as that, not as a fault */
  function failKey(m) { return m && m.err && m.err.code === "not_found" ? "dv.f.gone" : "dv.fail"; }
  function find(id) { return ((S.list && S.list.devices) || []).filter(function (d) { return d.id === id; })[0]; }
  function act(id, a, el) {
    var d = find(id); if (!d) return;
    if (a === "edit") { S.edit = id; S.ask = null; S.fail = null; draw({ id: id, f: "name", select: true }); }
    else if (a === "leave") { S.edit = null; S.fail = null; draw({ id: id, f: "edit" }); }
    else if (a === "save") {
      var inp = el.closest(".dv-row").querySelector("[data-f=name]"), v = inp ? inp.value.trim() : "";
      if (!v || v === d.name) { S.edit = null; S.fail = null; draw({ id: id, f: "edit" }); return; }
      S.busy = true; S.fail = null; draw();
      DNE.call("device.rename", { id: id, name: v }).then(function (m) {
        S.busy = false;
        if (m.ok) { S.edit = null; d.name = v; say(plain("dv.sr.named", { name: v })); draw({ id: id, f: "edit" }); }
        else { S.fail = id; S.failKey = failKey(m); draw({ id: id, f: "name" }); }
      });
    }
    else if (a === "ask") { S.ask = id; S.edit = null; S.fail = null; draw({ id: id, f: "keep" }); }   /* "Keep it" has the focus: the safe one (F39's order) */
    else if (a === "keep") { S.ask = null; S.fail = null; draw({ id: id, f: "ask" }); }
    else if (a === "remove") {
      S.busy = true; S.fail = null; draw();
      DNE.call("device.remove", { id: id }).then(function (m) {
        S.busy = false;
        if (m.ok) { S.ask = null; d.state = "removed"; d.told = false; say(plain("dv.sr.removed", { name: label(d) })); draw({ top: true }); }
        else { S.fail = id; S.failKey = failKey(m); draw({ id: id, f: "keep" }); }
      });
    }
  }

  function build() {
    host = $("dv-cards"); if (!host || top) return;
    top = document.createElement("section"); top.className = "dn-card dv-top"; top.id = "dv-top";
    rowsEl = document.createElement("section"); rowsEl.className = "dn-card dv-list"; rowsEl.id = "dv-list";
    pairEl = document.createElement("section"); pairEl.id = "set-pair";   /* its id as Settings named it: section 95's card, moved here (132.3) */
    live = document.createElement("p"); live.className = "dn-vh"; live.setAttribute("role", "status"); live.setAttribute("aria-live", "polite");
    host.appendChild(top); host.appendChild(rowsEl); host.appendChild(pairEl); host.appendChild(live);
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
  }

  /* to: where the focus goes after this draw ({id, f}); without it the focus stays on the control that had it */
  function draw(to) {
    build(); if (!host) return;
    var agreed = window.DNMain && DNMain.state().agreed;
    var note = $("dv-note");
    if (!agreed) { top.hidden = rowsEl.hidden = pairEl.hidden = true; note.hidden = false; note.innerHTML = '<div class="dn-notice"><b>' + esc(t("dv.wait")) + "</b></div>"; return; }
    var L = S.list, devs = (L && L.devices) || [];
    var act0 = document.activeElement, keep = null, typed = null;
    if (!to && act0 && rowsEl.contains(act0) && act0.getAttribute("data-f")) {
      keep = { id: act0.closest("[data-id]").getAttribute("data-id"), f: act0.getAttribute("data-f") };
      if (keep.f === "name") typed = [act0.value, act0.selectionStart, act0.selectionEnd];
    }
    if (L && L.removed) {   /* this computer was removed (132.3): that alone */
      top.hidden = rowsEl.hidden = pairEl.hidden = true; note.hidden = false;
      note.innerHTML = '<div class="dn-warn" id="dv-gone"><p><b>' + esc(t("dv.gone.t")) + "</b></p><p>" + esc(t("dv.gone.s")) + "</p></div>";
      return;
    }
    if (L && L.replaced) {   /* 144.3: a recovery on another computer replaced this owner key: that alone, until this computer is added again */
      top.hidden = rowsEl.hidden = true; note.hidden = false;
      note.innerHTML = '<div class="dn-warn" id="dv-repl"><p><b>' + esc(t("dv.repl.t")) + "</b></p><p>" + esc(t("dv.repl.s")) + "</p></div>";
      return;
    }
    if (!L) {   /* no owner yet (not_ready): section 95's card alone, where this computer joins; or the engine's refusal */
      top.hidden = rowsEl.hidden = true; note.hidden = true; note.innerHTML = "";
    } else {
      var shown = devs.filter(function (d) { return !(d.state === "removed" && d.told); });   /* a removed one that was told leaves the list */
      top.hidden = false; top.innerHTML = head(shown);
      rowsEl.hidden = false;
      var home = !!L.home, looking = !L.known && S.since && Date.now() - S.since < 10000;
      var homeDev = shown.filter(function (d) { return d.home; })[0];
      rowsEl.innerHTML = shown.map(function (d) { return row(d, home); }).join("") +
        (looking ? '<p class="dv-look" role="status">' + esc(t("dv.look")) + "</p>" : "") +
        (!home && L.known ? '<p class="dv-line">' + (homeDev && homeDev.name ? fill("dv.joined", { name: name(homeDev.name) }) : esc(t("dv.joined0"))) + "</p>" : "");
      note.hidden = true; note.innerHTML = "";
      if (looking && !S.lookT) S.lookT = setTimeout(function () { S.lookT = 0; draw(); }, 10100 - (Date.now() - S.since));
    }
    pairEl.hidden = false;
    if (window.DNPair) DNPair.card(pairEl, null); else pairEl.hidden = true;
    var go = to || keep;
    if (go && go.top) { var first = rowsEl.querySelector("[data-f]"); if (first) first.focus(); }
    else if (go && go.id) {
      var r = rowsEl.querySelector('[data-id="' + go.id + '"]'), f = r && (r.querySelector('[data-f="' + go.f + '"]') || r.querySelector("[data-f]"));
      if (f) {
        f.focus();
        if (typed && f.getAttribute("data-f") === "name") { f.value = typed[0]; try { f.setSelectionRange(typed[1], typed[2]); } catch (x) { /* not a text field */ } }
        else if (go.select && f.select) f.select();
      }
    }
  }

  window.DNComputers = {
    show: function () { S.since = Date.now(); draw(); load(); },
    hide: leave,
    render: function () { draw(); },
    engine: function (s) { if (s !== "up") { S.sub = null; S.asking = false; S.list = null; S.busy = false; } else if (!$("place-computers").hidden) { S.since = Date.now(); load(); } }
  };
})();
