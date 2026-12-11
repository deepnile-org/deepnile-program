/* The place Models (docs/program-spec.md 49; design spec 9e, prototype 5, approved 25 Nov). main.js shows the place;
   this file fills it from model.list, model.plan and model.watch. A download starts only from the owner's press (AV-I6). */
(function () {
  "use strict";
  function t(k) { return window.DNWords ? window.DNWords(k) : k; }
  function $(id) { return document.getElementById(id); }
  function ar() { return document.documentElement.lang === "ar"; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function bdi(s) { return "<bdi>" + esc(s) + "</bdi>"; }
  function fill(k, o) { var s = esc(t(k)); Object.keys(o || {}).forEach(function (n) { s = s.split("{" + n + "}").join(o[n]); }); return s; }
  function size(mb) { return mb >= 1024 ? (Math.round(mb / 102.4) / 10) + " GB" : (Math.max(0.1, Math.round(mb * 10) / 10)) + " MB"; }
  function when(iso) {
    var d = new Date(iso); if (isNaN(d)) return "";
    return new Intl.DateTimeFormat(ar() ? "ar-EG-u-nu-latn" : "en-GB", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }).format(d);
  }
  function netLine(m) {   /* section 160 (P149): the node's word of this model on the network; nothing while it is available or not known */
    if (m.net === "slow") return t("mo.net.slow");
    if (m.net === "at_risk") return t("mo.net.risk");
    if (m.net === "unknown") return t("mo.net.unknown");
    if (m.net !== "not_available") return "";
    return t("mo.net.off") + (m.net_last ? " " + t("mo.net.last").replace("{when}", when(m.net_last * 1000)) : "");
  }
  var S = { list: null, plans: {}, ask: null, sub: false, err: null };

  function load() {
    if (DNE.state !== "up") return;
    DNE.call("model.list").then(function (m) {
      S.err = m.ok ? null : (m.err && m.err.code); S.list = m.ok ? m.r : [];
      var waits = (S.list || []).filter(function (x) { return !x.held.length && !x.job; }).map(function (x) {
        return DNE.call("model.plan", { model: x.id }).then(function (p) { if (p.ok) S.plans[x.id] = p.r; });
      });
      Promise.all(waits).then(draw);
      draw();
    });
    if (!S.sub && DNE.state === "up") {   /* the jobs' progress, once for this engine */
      S.sub = true;
      DNE.watch("model.watch", function (ev, d) {
        if (ev === "model.net") { load(); return; }   /* section 160 (P149): a model's state on the network changed */
        if (ev !== "model.progress" || !S.list) return;
        S.list.forEach(function (x) {
          if (x.id !== d.model) return;
          x.job = { id: d.job, state: d.state, parts: (x.job && x.job.parts) || [], done_mb: d.done_mb, total_mb: d.total_mb, mb: d.mb, why: d.why, part: d.part };
        });
        if (d.state === "DONE" || d.state === "FAILED") load(); else draw();
      });
    }
  }

  function card(m) {
    var K = m.parts, held = m.held || [], j = m.job, h = "";
    var halfK = j && typeof j.part === "number" ? j.part : null;
    h += '<div class="mo-head"><dn-icon name="layers"></dn-icon><b>' + bdi(m.name) + "</b></div>";
    h += '<dn-parts count="' + K + '" on="' + held.join(",") + '"' + (halfK !== null ? ' half="' + halfK + '"' : "") + ' label="' + esc(fill("mo.parts", { n: held.length, p: K }).replace(/<\/?bdi>/g, "")) + '"></dn-parts>';
    if (m.ask_mb) h += '<span class="mo-line mo-ask">' + esc(m.can_ask ? t("mo.askok") : t("mo.askneed").replace("{g}", m.ask_gb)) + "</span>";   /* section 78 (AK) */
    if (netLine(m)) h += '<span class="mo-line mo-net">' + esc(netLine(m)) + "</span>";   /* section 160 (P149) */
    var unitMb = (m.units || []).reduce(function (a, u) { return Math.max(a, u.mb); }, 0);
    if (j && j.state !== "DONE") {
      var x = bdi(size(j.done_mb || 0)), y = bdi(size(j.total_mb || 0));
      if (j.state === "FETCHING") {
        var partNo = typeof j.part === "number" ? j.part + 1 : (j.parts && j.parts.length ? j.parts[0] + 1 : 1);
        h += '<span class="mo-main" role="status">' + fill("mo.dl", { a: bdi(partNo), x: x, y: y }) + '</span><div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-act="pause">' + esc(t("mo.stop")) + "</button></div>";
      } else if (j.state === "PAUSED") {
        h += '<span class="mo-main">' + fill("mo.stopped", { x: x, y: y }) + '</span><div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-act="resume">' + esc(t("mo.go")) + "</button></div>";
      } else if (j.state === "NEEDS_PEER_YES") {
        h += '<div class="dn-warn"><p>' + fill("mo.peer", { mb: bdi(j.mb || 0) }) + '</p><div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-act="peer">' + esc(t("mo.peeryes")) + "</button></div></div>";
      } else if (j.state === "FAILED") {
        h += '<span class="mo-line">' + fill("mo.failed", { why: esc(j.why || "") }) + '</span><div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-act="retry">' + esc(t("mo.retry")) + "</button></div>";
      }
      return h;
    }
    if (held.length) {
      var sorted = held.slice().sort(function (a, b) { return a - b; }), run = sorted[sorted.length - 1] - sorted[0] + 1 === sorted.length;
      var layers = 0, mb = m.common_mb || 0;
      (m.units || []).forEach(function (u) { if (held.indexOf(u.k) >= 0) { layers += u.hi - u.lo; mb += u.mb; } });
      h += '<span class="mo-main">' + (run ? fill("mo.holds", { a: bdi(sorted[0] + 1), b: bdi(sorted[sorted.length - 1] + 1), l: bdi(layers), g: bdi(size(mb)) })
                                         : fill("mo.holdsn", { n: bdi(held.length), p: bdi(K), l: bdi(layers), g: bdi(size(mb)) })) + "</span>";
      var w = m.want || [], wl = w.length ? w[0][1] - w[0][0] : 0;   /* section 70 (LK-E4): the plan's first run loaded, the others on disk */
      if (w.length > 1 && held.length > wl) h += '<span class="mo-line">' + fill(DNCountKey("mo.disk", held.length - wl), { l: bdi(wl), d: bdi(held.length - wl) }) + "</span>";   /* P157b: one part waiting takes mo.disk1 (P156's MD30: "The other 1 wait") */
      if (held.length < K) h += '<span class="mo-line">' + esc(t("mo.rest")) + "</span>";
      if (m.checked) h += '<span class="mo-ok"><i class="dn-dot"></i><span>' + fill("mo.ok", { d: bdi(when(m.checked)) }) + "</span></span>";
      if (S.ask === m.id) {
        h += '<div class="dn-warn"><p>' + fill("mo.rmsure", { m: bdi(m.name) }) + '</p><div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-act="keep">' + esc(t("mo.no")) +
          '</button><button type="button" class="dn-btn dn-removes dn-small" data-act="remove">' + esc(t("mo.rmyes")) + "</button></div></div>";
      } else {
        h += '<div class="dn-actions"><button type="button" class="dn-btn dn-second dn-small" data-act="change">' + esc(t("mo.change")) + '</button><button type="button" class="dn-btn dn-quiet dn-small" data-act="check">' + esc(t("mo.again")) + '</button><button type="button" class="dn-btn dn-quiet dn-small" data-act="ask">' + esc(t("mo.rm")) + "</button></div>";
      }
      return h;
    }
    var p = S.plans[m.id], n = p ? p.parts.length : 0;
    if (!p) return h;
    if (n) {
      h += '<span class="mo-main">' + fill(DNCountKey("mo.big", K), { p: bdi(K), g: bdi(size(unitMb)), n: bdi(n) }) + "</span>";
      var pl = p.run ? p.run[1] - p.run[0] : 0;   /* section 70 (LK-E4) */
      if (p.disk_runs && p.disk_runs.length) h += '<span class="mo-line">' + fill(DNCountKey("mo.disk", n - pl), { l: bdi(pl), d: bdi(n - pl) }) + "</span>";   /* P157b: as above */
      h += '<div class="dn-actions"><button type="button" class="dn-btn dn-main dn-small" data-act="hold">' + (n === 1 ? esc(t("mo.hold1")) : fill(DNCountKey("mo.holdn", n), { n: bdi(n) })) + '</button><button type="button" class="dn-btn dn-quiet dn-small" data-act="change">' + esc(t("mo.change")) + "</button></div>";
    } else {
      h += '<span class="mo-main">' + fill(DNCountKey("mo.big", K), { p: bdi(K), g: bdi(size(unitMb)), n: bdi(0) }) + '</span><span class="mo-line">' +
        fill("mo.cant", { why: esc(t("mo.why." + (p.limit === "disk" ? "disk" : "memory"))) }) + "</span>";
    }
    return h;
  }

  function runsOf(p) { return (p && p.run ? [p.run] : []).concat((p && p.disk_runs) || []); }   /* section 71: the plan's runs, made once held */
  function act(m, a, btn) {
    var j = m.job;
    if (btn) btn.disabled = true;
    var done = function () { load(); };
    if (a === "hold") DNE.call("model.fetch", { model: m.id, parts: S.plans[m.id].parts, runs: runsOf(S.plans[m.id]) }).then(done);   /* section 71 */
    else if (a === "pause") DNE.call("model.pause", { job: j.id }).then(done);
    else if (a === "resume") DNE.call("model.resume", { job: j.id }).then(done);
    else if (a === "peer") DNE.call("model.peer_yes", { job: j.id, mb: j.mb }).then(done);
    else if (a === "retry") DNE.call("model.fetch", { model: m.id, parts: j.parts && j.parts.length ? j.parts : (S.plans[m.id] || { parts: [] }).parts }).then(done);
    else if (a === "check") DNE.call("model.check", { model: m.id }).then(done);
    else if (a === "ask") { S.ask = m.id; draw(); }
    else if (a === "change") { if (window.DNMain) DNMain.go("share", "give"); if (window.DNGauge) DNGauge.focus(); }   /* section 50: the dial */
    else if (a === "keep") { S.ask = null; draw(); }
    else if (a === "remove") { S.ask = null; DNE.call("model.remove", { model: m.id, parts: m.held }).then(done); }
  }

  function draw() {
    var host = $("mo-cards"); if (!host) return;
    var agreed = window.DNMain && DNMain.state().agreed;
    if (!agreed || S.err === "not_ready") { host.innerHTML = '<div class="dn-fits"><div class="dn-notice"><b>' + esc(t("mo.wait")) + "</b></div></div>"; return; }
    if (!S.list) { host.innerHTML = ""; return; }
    if (!S.list.length) { host.innerHTML = '<div class="dn-fits"><div class="dn-notice"><b>' + esc(t("mo.empty")) + "</b></div></div>"; return; }
    var focus = document.activeElement && document.activeElement.getAttribute && document.activeElement.getAttribute("data-act");
    host.innerHTML = S.list.map(function (m) { return '<section class="dn-card" data-model="' + esc(m.id) + '">' + card(m) + "</section>"; }).join("");
    host.querySelectorAll("[data-act]").forEach(function (b) {
      var id = b.closest("[data-model]").getAttribute("data-model");
      var m = S.list.filter(function (x) { return x.id === id; })[0];
      b.onclick = function () { act(m, b.getAttribute("data-act"), b); };
    });
    if (focus) { var f = host.querySelector('[data-act="' + focus + '"]'); if (f) f.focus(); }
  }

  window.DNModels = {
    show: function () { draw(); load(); },
    render: draw,
    engine: function (s) { if (s !== "up") { S.sub = false; S.list = null; } else if (!$("place-models").hidden) load(); }
  };
})();
