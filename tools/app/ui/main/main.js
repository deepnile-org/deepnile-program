/* The main window (docs/program-spec.md 28): the places, the sharing card and the Sharing place wired to the engine.
   Only what the engine answers is shown; each control writes the engine at once and shows what it took. */
(function () {
  "use strict";
  var W = window.DN_WORDS, root = document.documentElement;
  var lang = "en", theme = "system";
  var st = { engine: "down", agreed: false, offer: null, unavailable: [], why: null, now: null, place: "talk", tab: "give", built: false, known: false, credits: false };   /* credits: the engine answers credits.get (section 138: never on an install yet) */   /* known: state.get answered in this run of the engine (137.3: a link waits for it) */   /* section 53: the conversation first */
  /* the limits' steps: the prototype's (LIM in window-v4): 0 first, then "at most" */
  var LIM = {
    card_mb: { label: "gv.l1", zero: "gv.free", steps: [[4096, "4 GB"], [6144, "6 GB"]] },
    ram_mb: { label: "gv.l2", zero: "gv.free", steps: [[8192, "8 GB"], [16384, "16 GB"]] },
    up_kbit: { label: "gv.l3", zero: "gv.nolimit", steps: [[1000, "1 Mbit"], [4000, "4 Mbit"]] },
    month_mb: { label: "gv.l4", zero: "gv.nolimit", steps: [[51200, "50 GB"], [204800, "200 GB"]] }
  };
  function t(k) { var v = W[k]; return v ? v[lang === "ar" ? 1 : 0] : k; }
  window.DNWords = t;
  /* a counted text's key by its number (P138): key1 for one, key2 for two, the key itself for the plural (Arabic: 3 to 10), keym for Arabic's 11 and more */
  window.DNCountKey = function (key, n) { if (n === 1 && W[key + "1"]) return key + "1"; if (n === 2 && W[key + "2"]) return key + "2"; var r = n % 100; return lang === "ar" && (r > 10 || r < 3) && W[key + "m"] ? key + "m" : key; };
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html !== undefined) e.innerHTML = html; return e; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  function words() {
    document.querySelectorAll("[data-t]").forEach(function (e) { e.textContent = t(e.getAttribute("data-t")); });
    document.querySelectorAll("[data-ta]").forEach(function (e) { var w = t(e.getAttribute("data-ta")); e.setAttribute("aria-label", w); if (e.hasAttribute("title")) e.title = w; });
    document.querySelectorAll("[data-ph]").forEach(function (e) { var w = t(e.getAttribute("data-ph")); e.placeholder = w; e.setAttribute("aria-label", w); });
  }
  var dark = window.matchMedia("(prefers-color-scheme: dark)");
  function applyLook() {
    root.lang = lang; root.dir = lang === "ar" ? "rtl" : "ltr";
    if (theme === "system") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", theme);
    DNE.theme(theme === "dark" || (theme === "system" && dark.matches));
    $("lang").value = lang; $("theme").value = theme;
    words();
    if (st.built) build();
    render();
    if (window.DNSettings && !$("place-settings").hidden) DNSettings.render();
    if (window.DNHelp && !$("place-help").hidden) DNHelp.render();
    if (window.DNModels && !$("place-models").hidden) DNModels.render();
    if (window.DNComputers && !$("place-computers").hidden) DNComputers.render();   /* section 132 */
    if (window.DNFriends && !$("place-friends").hidden) DNFriends.render();   /* section 133 */
    if (window.DNCredits && !$("place-credits").hidden) DNCredits.render();   /* section 138 */
    if (window.DNGauge && !$("give").hidden) DNGauge.render();
    if (window.DNTalk) DNTalk.render();   /* section 53 */
    if (window.DNFrame) { DNFrame.sync(); DNFrame.barColour(); }
  }
  dark.addEventListener("change", applyLook);

  /* ---- a switch row (dn-setting with dn-switch) */
  function switchRow(id, title, sub, onToggle) {
    var r = el("div", "dn-setting");
    r.innerHTML = "<b>" + esc(t(title)) + "</b><small>" + esc(t(sub)) + '</small><span class="dn-ctl"><label class="dn-switch"><input type="checkbox" role="switch" id="' + id + '"><span class="dn-track"></span></label></span>';
    var input = r.querySelector("input");
    input.setAttribute("aria-label", t(title));
    input.addEventListener("change", function () { onToggle(input.checked, input); });
    return r;
  }
  function limitRow(key) {
    var o = LIM[key], r = el("div", "dn-setting");
    r.innerHTML = "<b>" + esc(t(o.label)) + '</b><span class="dn-ctl"><button type="button" class="dn-chip" aria-haspopup="menu" id="lim-' + key + '"><span></span><dn-icon name="chev"></dn-icon></button></span>';
    r.querySelector("button").addEventListener("click", function () { pick(this, key); });
    return r;
  }
  function limitText(key, v) {
    var o = LIM[key];
    if (!v) return t(o.zero);
    for (var i = 0; i < o.steps.length; i++) if (o.steps[i][0] === v) return t("gv.atmost").replace("{v}", o.steps[i][1]);
    return t("gv.atmost").replace("{v}", String(v));
  }

  /* ---- the Sharing place's cards, built once and again when the language changes */
  function build() {
    var when = $("when"); when.innerHTML = "";
    when.appendChild(switchRow("s-idle", "gv.w1", "gv.w1s", function (on) { setOffer({ idle_only: on }); }));
    when.appendChild(switchRow("s-mains", "gv.w2", "gv.w2s", function (on) { setOffer({ mains_only: on }); }));
    when.appendChild(switchRow("s-low", "gv.w3", "gv.w3s", function (on) { setOffer({ battery_floor_pct: on ? 20 : 0 }); }));
    when.appendChild(switchRow("s-full", "gv.w4", "gv.w4s", function (on) { setOffer({ pause_full_screen: on }); }));
    when.appendChild(switchRow("s-heat", "gv.w5", "gv.w5s", function () {}));
    var lim = $("limits"); lim.innerHTML = "";
    lim.appendChild(switchRow("l-card", "gv.uc", "gv.ucs", function (on) { setOffer({ use_card: on }); }));   /* section 67 (CK-E1) */
    Object.keys(LIM).forEach(function (k) { lim.appendChild(limitRow(k)); });
    var roles = $("roles"); roles.innerHTML = "";
    [["block", "gv.r1", "gv.r1s"], ["relay", "gv.r2", "gv.r2s"], ["verifier", "gv.r3", "gv.r3s"]].forEach(function (x) {
      roles.appendChild(switchRow("r-" + x[0], x[1], x[2], function (on) {
        var have = (st.offer.roles || "").split(",").filter(Boolean).filter(function (r) { return r !== x[0]; });
        if (on) have.push(x[0]);
        var order = ["block", "relay", "verifier"];
        setOffer({ roles: order.filter(function (r) { return have.indexOf(r) >= 0; }).join(",") });
      }));
    });
    var care = $("care"); care.innerHTML = "";
    care.appendChild(switchRow("c-disk", "gv.c1", "gv.c1s", function (on, input) {
      if (on) { input.checked = false; showF39(true); } else { showF39(false); setOffer({ disk_as_memory: false }); }
    }));
    care.appendChild(switchRow("c-ask", "gv.c4", "gv.c4s", function (on) { setOffer({ load_on_ask: on }); }));   /* section 70 (LK-E1) */
    care.appendChild(switchRow("c-peers", "gv.c2", "gv.c2s", function (on) { setOffer({ peers_may_fetch: on }); }));
    care.appendChild(switchRow("c-port", "gv.c3", "gv.c3s", function (on) { setOffer({ portmap: on }); }));
    st.built = true;
  }
  function showF39(on) {
    var box = $("f39");
    if (!on) { box.hidden = true; box.innerHTML = ""; return; }
    box.innerHTML = '<div class="dn-warn"><p>' + esc(t("gv.f39")) + '</p><div class="dn-actions"><button type="button" class="dn-btn dn-main dn-small" id="f39-on">' + esc(t("gv.on")) +
      '</button><button type="button" class="dn-btn dn-quiet dn-small" id="f39-no">' + esc(t("gv.no")) + "</button></div></div>";
    box.hidden = false;
    $("f39-on").addEventListener("click", function () { showF39(false); setOffer({ disk_as_memory: true, f39_shown: true }); });
    $("f39-no").addEventListener("click", function () { showF39(false); render(); });
    $("f39-on").focus();
  }

  /* ---- the engine: one key at a time; what shows is what the engine took */
  function setOffer(change) {
    return DNE.call("offer.set", change).then(function (m) {
      if (m.ok) { st.offer = m.r; st.unavailable = (m.r.unavailable || []).map(function (u) { return u.field; }); }
      else note(t("err.save"));
      return DNE.call("offer.why").then(function (w) { if (w.ok) st.why = w.r; render(); });
    });
  }
  var noteTimer = 0;
  function note(text) {
    var n = $("when-lead"); n.textContent = text;
    clearTimeout(noteTimer); noteTimer = setTimeout(render, 4000);
  }
  function loadShare() {
    if (!st.built) build();
    DNE.call("offer.get").then(function (m) {
      if (!m.ok) return;
      st.offer = m.r; st.unavailable = (m.r.unavailable || []).map(function (u) { return u.field; });
      render();
    });
    DNE.call("offer.why").then(function (m) { if (m.ok) { st.why = m.r; render(); } });
    DNE.watch("share.watch", function (ev, d) {
      st.now = d;
      DNE.call("offer.why").then(function (m) { if (m.ok) st.why = m.r; render(); });
    });
  }
  function load() {
    DNE.call("prefs.get").then(function (m) { if (m.ok) { lang = m.r.language; theme = m.r.theme; applyLook(); } });
    DNE.call("state.get").then(function (m) {
      if (!m.ok) return;
      if (m.r.first_run && !m.r.first_run.done) { location.href = "../firstrun/index.html" + (window.DNFriends && DNFriends.linkHeld() ? "#link" : window.DNCredits && DNCredits.linkHeld() ? "#linkc" : ""); return; }   // section 29; 137.3: only the fact that a link came goes on to the setup, never its code
      st.agreed = m.r.first_run && m.r.first_run.step !== "legal"; if (st.agreed) loadShare();
      st.known = true;
      if (m.r.recovery) recTake(m.r.recovery.change);
      if (typeof m.r.credits === "boolean" && window.DNCredits && DNCredits.source) DNCredits.source(m.r.credits);   /* 138.11: the node as the source of credits */
      render();
      if (window.DNFriends && !$("place-friends").hidden) DNFriends.render();   /* 137.3: a link that waited for this answer */
    });
    DNE.watch("state.watch", function (ev, d) {
      if (d.update && window.DNSettings) DNSettings.update(d.update);   /* 42.4c: the updates card follows the engine */
      if (typeof d.credits === "boolean" && window.DNCredits && DNCredits.source) DNCredits.source(d.credits);   /* 138.11: the place comes with the node's path to the ledger, and goes with it */
      if (d.recovery) recTake(d.recovery.change, d.recovery.ended, d.recovery.why);   /* section 135: a change of recovery words that waits; P142: how one ended */
      if (d.check && window.DNTalk && DNTalk.check) DNTalk.check(d.check);   /* 97.4: the install check's change reaches the asking page */
      if (d.first_run) { var was = st.agreed; st.agreed = d.first_run.step !== "legal"; if (st.agreed && !was) loadShare(); render(); }
    });
  }

  /* ---- section 135: new recovery words that wait their two days; said on every computer of the owner, stopped by one press */
  var rec = { change: null, end: 0, stopped: false, busy: false, said: null, saidT: 0 };
  /* P142: "checking" is the change whose two days have passed while this computer hears the others (3b.11's return
     rule): it has no time to show, and is never said as "in 0 minutes" */
  function recLive(c) { return c && (c.state === "waiting" || c.state === "checking") ? c : null; }
  function recHead(c) { return c.state === "checking" ? t("rn.check") : t(c.mine ? "rn.mine" : "rn.other").replace("{when}", recWhen(c)); }
  function recBody(c) { return c.state === "checking" ? t(c.mine ? "rn.checkp" : "rn.otherp") : t(c.mine ? "rn.minep" : "rn.otherp"); }
  function recWhen(c) {
    var d = new Date(rec.end), ar = lang === "ar";
    return new Intl.DateTimeFormat(ar ? "ar-EG-u-nu-latn" : "en-GB", { weekday: "long", day: "numeric", month: "long", hour: "numeric", minute: "2-digit" }).format(d);
  }
  var REC_WHY = { stop: "rn.stopped.stop", removed: "rn.stopped.removed", recovery: "rn.stopped.recovery" };   /* 143.10: the node's why, in words; none, or `owner`: the plain sentence */
  function recTake(c, ended, why) {
    var was = rec.change;
    rec.change = recLive(c);
    var end = rec.change ? Date.now() + rec.change.left_s * 1000 : 0;
    if (!rec.change && was && !rec.stopped && (ended === "applied" || ended === "stopped")) {   /* P142: it ended by another computer's word, or its time came */
      rec.said = ended === "applied" ? "rn.applied" : (typeof why === "string" && REC_WHY.hasOwnProperty(why) ? REC_WHY[why] : "rn.stopped");
      var sl = $("recnote-live"); if (sl) sl.textContent = t(rec.said);
      clearTimeout(rec.saidT); rec.saidT = setTimeout(function () { rec.said = null; recDraw(); }, 30000);
    }
    if (rec.change) rec.said = null;
    if (!rec.change || !was || Math.abs(end - rec.end) > 120000) rec.end = end;   /* the same minute said at every look */
    window.DNRecEnd = rec.end;
    if (rec.change) rec.stopped = false;
    if (rec.change && (!was || was.state !== rec.change.state)) { var l = $("recnote-live"); if (l) { l.textContent = ""; setTimeout(function () { if (rec.change) l.textContent = recHead(rec.change); }, 30); } }
    recDraw();
    if (window.DNSettings && DNSettings.change) DNSettings.change(rec.change);
  }
  function recDraw() {
    var n = $("recnote"); if (!n) return;
    var c = rec.change;
    n.hidden = !(c || rec.stopped || rec.said) || st.engine !== "up";
    if (n.hidden) return;
    $("recnote-stop").hidden = !c; $("recnote-stop").disabled = rec.busy;
    if (!c) { $("recnote-t").textContent = t(rec.stopped ? "rn.stopped" : rec.said); $("recnote-p").textContent = ""; $("recnote-p").hidden = true; return; }
    $("recnote-p").hidden = false;
    $("recnote-t").textContent = recHead(c);
    $("recnote-p").textContent = recBody(c);
  }
  function recStop() {
    if (rec.busy || !rec.change) return;
    rec.busy = true; recDraw();
    DNE.call("id.recovery.stop").then(function (m) {
      rec.busy = false;
      if (m.ok) { rec.change = null; rec.end = 0; window.DNRecEnd = 0; rec.stopped = true; rec.said = null; var l = $("recnote-live"); if (l) l.textContent = t("rn.stopped"); setTimeout(function () { rec.stopped = false; recDraw(); }, 12000);   /* said, then gone */ if (window.DNSettings && DNSettings.change) DNSettings.change(null); }
      recDraw();
    });
  }
  /* ---- what shows */
  function setChecked(id, on, disabled) { var i = $(id); if (!i) return; i.checked = !!on; i.disabled = !!disabled; }
  function render() {
    var up = st.engine === "up";
    if (st.place === "credits" && !st.credits) st.place = "talk";   /* section 138: no source, no place (CRD-I8) */
    $("down").hidden = st.engine !== "down" || st.place === "help";   /* in Help its first row says it, with the same button (44) */ $("update").hidden = st.engine !== "update";
    $("eng-chip").querySelector(".dn-dot").className = "dn-dot" + (up ? "" : " dn-not");
    $("eng-word").textContent = t("chip." + st.engine);
    $("start").removeAttribute("aria-busy");
    recDraw();   /* section 135 */
    document.querySelectorAll("#menu [data-place]").forEach(function (b) { if (b.getAttribute("data-place") === st.place) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });   /* P138 */
    $("place-share").hidden = !up || st.place !== "share";
    var talkWas = $("place-talk").hidden;   /* section 53 */
    $("place-talk").hidden = !up || st.place !== "talk";
    $("main").classList.toggle("is-talk", !$("place-talk").hidden);
    if (window.DNTalk) { if (!$("place-talk").hidden) { if (talkWas) DNTalk.show(); } else if (!talkWas) DNTalk.hide(); }
    var wasHidden = $("place-settings").hidden;
    $("place-settings").hidden = !up || st.place !== "settings";
    var frWas = $("place-friends").hidden;   /* section 133: its watch lives while the place shows */
    $("place-friends").hidden = !up || st.place !== "friends";
    if (window.DNFriends) { if (frWas && !$("place-friends").hidden) DNFriends.show(); else if (!frWas && $("place-friends").hidden) DNFriends.hide(); }
    var crWas = $("place-credits").hidden;   /* section 138: its watch lives while the place shows */
    $("place-credits").hidden = !up || st.place !== "credits";
    if (window.DNCredits) { if (crWas && !$("place-credits").hidden) DNCredits.show(); else if (!crWas && $("place-credits").hidden) DNCredits.hide(); }
    var modelsWas = $("place-models").hidden;   /* section 49 */
    $("place-models").hidden = !up || st.place !== "models";
    if (modelsWas && !$("place-models").hidden && window.DNModels) DNModels.show();
    var compWas = $("place-computers").hidden;   /* section 132: its watch lives while the place shows */
    $("place-computers").hidden = !up || st.place !== "computers";
    if (window.DNComputers) { if (compWas && !$("place-computers").hidden) DNComputers.show(); else if (!compWas && $("place-computers").hidden) DNComputers.hide(); }
    if (wasHidden && !$("place-settings").hidden && st.agreed && window.DNSettings) DNSettings.show();   /* section 38 */
    /* Help (44) opens while the engine is down too (HP-I3): the menu then holds Help alone */
    var helpWas = $("place-help").hidden;
    $("place-help").hidden = st.place !== "help";
    if (helpWas && !$("place-help").hidden && window.DNHelp) DNHelp.show();
    $("menu").querySelectorAll("[data-place]").forEach(function (b) { var pl = b.getAttribute("data-place"); b.hidden = (!up && pl !== "help") || (pl === "credits" && !st.credits); });
    $("share-card").hidden = !up;
    $("title").textContent = st.place === "help" ? t("hp.t") : !up ? "" : st.place === "talk" ? (window.DNTalk ? DNTalk.title() : "") :
      t(st.place === "share" ? "mn.sharing" : st.place === "models" ? "mo.t" : st.place === "computers" ? "dv.t" : st.place === "friends" ? "fr.t" : st.place === "credits" ? "cr.t" : "mn.settings");
    var reason = st.why && st.why.reason, paused = reason === "OWNER", working = !!(st.now && st.now.working);
    /* the sharing card at the list's foot */
    var dot = $("sc-dot"), btn = $("sc-toggle");
    dot.className = "dn-dot" + (working ? "" : " dn-not");
    $("sc-state").textContent = !st.agreed ? t("s.wait") : paused ? t("s.paused") : working ? t("s.work") : t("s.none");
    btn.hidden = !st.agreed;
    btn.textContent = paused ? t("s.again") : t("s.pause");
    $("sc-line").textContent = working && st.now.sessions ? st.now.sessions.reduce(function (a, s) { return a + s.n; }, 0) + "" : "";
    $("sc-open").hidden = !st.agreed;
    $("mn-share-line").textContent = $("sc-state").textContent;
    var logo = $("logo"); if (working) logo.setAttribute("light", ""); else logo.removeAttribute("light");
    /* the Sharing place */
    $("wait-legal").hidden = st.agreed;
    $("tab-give").hidden = $("tab-now").hidden = !st.agreed;
    $("tab-give").setAttribute("aria-pressed", st.tab === "give" ? "true" : "false");
    $("tab-now").setAttribute("aria-pressed", st.tab === "now" ? "true" : "false");
    var giveWas = $("give").hidden;
    $("give").hidden = !st.agreed || st.tab !== "give" || !st.offer;
    if (giveWas && !$("give").hidden && window.DNGauge) DNGauge.show();   /* section 50: the dial, read when shown */
    if (giveWas && !$("give").hidden) loadAdvice();   /* section 76: the adviser's parts, read when shown */
    adviceRender();
    $("now").hidden = !st.agreed || st.tab !== "now";
    if (st.offer) {
      var o = st.offer, na = st.unavailable;
      clearTimeout(noteTimer);
      $("when-lead").textContent = t("gv.w0") + ". " + t("gv.w0s");
      setChecked("s-idle", o.idle_only, na.indexOf("idle_only") >= 0 && !o.idle_only);
      setChecked("s-mains", o.mains_only); setChecked("s-low", o.battery_floor_pct > 0);
      setChecked("s-full", o.pause_full_screen, na.indexOf("pause_full_screen") >= 0 && !o.pause_full_screen);
      setChecked("s-heat", o.heat_c !== null, na.indexOf("heat_c") >= 0);
      unavailableLine("s-idle", na.indexOf("idle_only") >= 0, "na.idle", "gv.w1s");
      unavailableLine("s-full", na.indexOf("pause_full_screen") >= 0, "na.fs", "gv.w4s");
      Object.keys(LIM).forEach(function (k) { var b = $("lim-" + k); if (b) b.querySelector("span").textContent = limitText(k, o[k]); });
      var noCard = na.indexOf("use_card") >= 0, lc = $("l-card"), cl = $("lim-card_mb");   /* section 67: shown with a card; its limit hidden while off */
      if (lc) { lc.closest(".dn-setting").hidden = noCard; setChecked("l-card", o.use_card !== false); }
      if (cl) cl.closest(".dn-setting").hidden = !noCard && o.use_card === false;
      var roles = (o.roles || "").split(",");
      ["block", "relay", "verifier"].forEach(function (r) { setChecked("r-" + r, roles.indexOf(r) >= 0); });
      setChecked("c-disk", o.disk_as_memory); setChecked("c-peers", o.peers_may_fetch); setChecked("c-port", o.portmap);
      setChecked("c-ask", o.load_on_ask >= 1);
    }
    /* Now */
    var n = st.now;
    $("now-dot").className = "dn-dot" + (working ? "" : " dn-not");
    $("now-state").textContent = paused ? t("s.paused") : working ? t("s.work") : t("s.none");
    $("now-why").textContent = paused ? t("sv.paused") : working ? "" : t("sv.idle") + (reason && reason !== "OWNER" ? " " + t("w." + reason) : "");
    var figs = $("now-figs"); figs.innerHTML = "";
    if (n && n.uses) {
      if (n.uses.battery_pct !== null && n.uses.battery_pct !== undefined) {
        figs.appendChild(el("div", "dn-tile", '<span class="dn-label">' + esc(t("fig.battery")) + '</span><div class="dn-figure dn-compact"><b>' + n.uses.battery_pct + '</b><small>%</small></div><span class="dn-hint">' + esc(t(n.uses.on_battery ? "fig.onbat" : "fig.mains")) + '</span><span class="dn-tag" style="justify-self:start">' + esc(t("x.now")) + "</span>"));
      }
    }
  }
  /* ---- section 76 (AD): the parts the network is short of that this computer could hold; nothing downloads before
     the owner's "Hold them" (AD-I1), and "Not now" hides them for 7 days or until a new part is asked */
  function adviceSize(mb) { return mb >= 1024 ? (Math.round(mb / 102.4) / 10) + " GB" : Math.max(1, Math.round(mb)) + " MB"; }
  function adviceRuns(parts) {   /* section 71: one run a consecutive stretch, [first, last + 1] */
    var ps = parts.slice().sort(function (a, b) { return a - b; }), runs = [];
    ps.forEach(function (k) { var r = runs[runs.length - 1]; if (r && r[1] === k) r[1] = k + 1; else runs.push([k, k + 1]); });
    return runs;
  }
  function loadAdvice() { DNE.call("advice.get").then(function (m) { if (m.ok) { st.advice = m.r; adviceRender(); } }); }
  function adviceRender() {
    var ms = (st.advice && st.advice.models) || [], card = $("advice-card");
    card.hidden = !ms.length || $("give").hidden;
    var rows = $("advice-rows"); rows.innerHTML = "";
    ms.forEach(function (m) {
      var n = m.parts.length, key = n === 1 ? "ad.row1" : n === 2 ? "ad.row2" : n <= 10 ? "ad.row" : "ad.rowm";
      rows.appendChild(el("div", "dn-setting", "<b><bdi>" + esc(m.name) + "</bdi></b><small>" + esc(t(key).replace("{n}", n).replace("{s}", adviceSize(m.mb))) + "</small>"));
    });
  }
  $("advice-hold").addEventListener("click", function () {
    var ms = (st.advice && st.advice.models) || [], b = this;
    b.disabled = true;
    Promise.all(ms.map(function (m) { return DNE.call("model.fetch", { model: m.model, parts: m.parts, runs: adviceRuns(m.parts) }); }))
      .then(function () { b.disabled = false; loadAdvice(); });
  });
  $("advice-not").addEventListener("click", function () { DNE.call("advice.decline").then(loadAdvice); });
  setInterval(function () { if (!$("give").hidden) loadAdvice(); }, 60000);

  function unavailableLine(id, na, why, normal) {
    var i = $(id); if (!i) return;
    var row = i.closest(".dn-setting");
    row.classList.toggle("dn-na", na);
    row.querySelector("small").textContent = t(na ? why : normal);
  }

  /* ---- the menus: the places, and a limit's steps */
  var pickBy = null;
  function closeMenus() {
    $("menu").hidden = true; $("pick").hidden = true;
    $("menu-btn").setAttribute("aria-expanded", "false");
    document.querySelectorAll('[aria-haspopup="menu"][aria-expanded="true"]').forEach(function (b) { b.setAttribute("aria-expanded", "false"); });
  }
  $("menu-btn").addEventListener("click", function (e) {
    e.stopPropagation();
    var open = $("menu").hidden; closeMenus();
    if (open) { $("menu").hidden = false; this.setAttribute("aria-expanded", "true"); $("menu").querySelector(".dn-menu-row:not([hidden])").focus(); }
  });
  $("menu").querySelectorAll("[data-place]").forEach(function (b) {
    b.addEventListener("click", function () { st.place = b.getAttribute("data-place"); closeMenus(); render(); $("main").scrollTop = 0; });
  });
  function pick(button, key) {
    var p = $("pick"), o = LIM[key], cur = st.offer ? st.offer[key] : 0;
    closeMenus();
    pickBy = button;   /* section 57: Escape gives the focus back to it */
    var steps = [[0, t(o.zero)]].concat(o.steps.map(function (s) { return [s[0], t("gv.atmost").replace("{v}", s[1])]; }));
    DN.menu(p, t(o.label), steps.map(function (s) { return { name: s[1], on: s[0] === cur, rec: s[0] === 0 && o.zero === "gv.free", v: s[0] }; }), {   /* section 57: "what is free" is Auto's; "no limit" is not a recommendation */
      rec: t("kit.rec"), pick: function (it) { closeMenus(); var c = {}; c[key] = it.v; setOffer(c).then(function () { button.focus(); }); } });
    var br = button.getBoundingClientRect();
    p.style.insetBlockStart = Math.min(br.bottom + 6, window.innerHeight - 240) + "px";
    p.hidden = false; button.setAttribute("aria-expanded", "true");
    p.querySelector('[aria-checked="true"]') ? p.querySelector('[aria-checked="true"]').focus() : p.querySelector(".dn-menu-row").focus();
  }
  document.addEventListener("click", function (e) { if (!e.target.closest(".m-pop") && !e.target.closest('[aria-haspopup="menu"]')) closeMenus(); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { var by = !$("pick").hidden ? pickBy : null; closeMenus(); if (by) by.focus(); }
    /* F1 opens Help, as in every Windows program (44) */
    if (e.key === "F1" && !e.ctrlKey && !e.altKey && !e.metaKey) { e.preventDefault(); if (window.DNCommand) DNCommand.close(); st.place = "help"; closeMenus(); render(); $("main").scrollTop = 0; }
  });

  /* ---- the rest of the controls */
  $("tab-give").addEventListener("click", function () { st.tab = "give"; render(); });
  $("tab-now").addEventListener("click", function () { st.tab = "now"; render(); });
  $("sc-open").addEventListener("click", function () { st.place = "share"; st.tab = "now"; render(); });
  $("sc-toggle").addEventListener("click", function () {
    var paused = st.why && st.why.reason === "OWNER";
    DNE.call(paused ? "share.resume" : "share.pause", {}).then(function () { return DNE.call("offer.why"); }).then(function (m) { if (m.ok) st.why = m.r; render(); });
  });
  $("start").addEventListener("click", function () { this.setAttribute("aria-busy", "true"); DNE.startEngine(); });
  $("recnote-stop").addEventListener("click", recStop);   /* section 135 */
  /* the flyout's Settings button (section 39) opens this window on Settings */
  if (window.chrome && window.chrome.webview) window.chrome.webview.addEventListener("message", function (e) {
    var m = e.data;
    if (m && m.shell === "go" && m.place) { st.place = m.place; render(); $("main").scrollTop = 0; }
  });
  /* section 137: a friend's link the frame was handed: Friends opens and its card takes the code (LK-I1: nothing is accepted) */
  document.addEventListener("DOMContentLoaded", function () {   /* once friends.js is in: a link that came while the page loaded is given then */
    DNE.onLink(function (l) {
      if (l && l.kind === "credits") {   /* section 142.3: an owner's address link: Credits takes it (and opens itself once the engine has answered) */
        if (!window.DNCredits) return;
        if (window.DNCommand) DNCommand.close();
        closeMenus();
        DNCredits.link(l);
        return;
      }
      if (!window.DNFriends) return;
      if (window.DNCommand) DNCommand.close();
      st.place = "friends"; closeMenus(); render(); $("main").scrollTop = 0;
      DNFriends.link(l);
    });
  });
  $("lang").addEventListener("change", function (e) { lang = e.detail.value; applyLook(); DNE.call("prefs.set", { language: lang }); });
  $("theme").addEventListener("change", function (e) { theme = e.detail.value; applyLook(); DNE.call("prefs.set", { theme: theme }); });

  /* what the command menu (command.js, section 41) may use: the places, the looks, the pause; nothing else */
  window.DNMain = {
    up: function () { return st.engine === "up"; },
    state: function () {
      var paused = !!(st.why && st.why.reason === "OWNER");
      return { agreed: st.agreed, known: st.known, credits: st.credits, paused: paused, sharing: !!(st.offer && st.offer.on) && !paused, place: st.place, tab: st.tab, lang: lang, theme: theme };
    },
    go: function (place, tab) { st.place = place; if (tab) st.tab = tab; closeMenus(); render(); $("main").scrollTop = 0; },
    pause: function (s) { return DNE.call("share.pause", { for_s: s }).then(function () { return DNE.call("offer.why"); }).then(function (m) { if (m.ok) st.why = m.r; render(); }); },
    resume: function () { return DNE.call("share.resume", {}).then(function () { return DNE.call("offer.why"); }).then(function (m) { if (m.ok) st.why = m.r; render(); }); },
    toggleList: function () { var a = document.querySelector(".m-app"); a.setAttribute("data-list", a.getAttribute("data-list") === "off" ? "on" : "off"); },
    look: function (l, th) {
      if (l) { lang = l; DNE.call("prefs.set", { language: l }); }
      if (th) { theme = th; DNE.call("prefs.set", { theme: th }); }
      applyLook();
    },
    closeMenus: function () { closeMenus(); },
    credits: function (on) { on = !!on; if (st.credits === on) return; st.credits = on; render(); },   /* section 138: credits.js asked the engine */
    title: function () { if (st.place === "talk") render(); }   /* section 53: the conversation's title in the bar */
  };
  words();
  render();
  DNE.onEngine(function (s) {
    st.engine = s;
    if (s === "up") load(); else { st.now = null; st.why = null; st.known = false; }
    render();
    if (window.DNHelp) DNHelp.engine();   /* Help open: checked again when the engine comes or goes */
    if (window.DNModels) DNModels.engine(s);
    if (window.DNComputers) DNComputers.engine(s);
    if (window.DNFriends) DNFriends.engine(s);
    if (window.DNCredits) DNCredits.engine(s);   /* section 138 */
    if (window.DNGauge) DNGauge.engine(s);
    if (window.DNTalk) DNTalk.engine(s);   /* section 53 */
  });
})();
