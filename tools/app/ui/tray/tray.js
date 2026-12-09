/* The icon's flyout (docs/program-spec.md 39; design spec 9e): the state as the sharing card's (share.watch,
   offer.why), the pause's three choices, Open DeepNile, Settings, Quit. Its requests go through the frame's one
   channel; the frame brings their answers back here. */
(function () {
  "use strict";
  var W = window.DN_WORDS || {}, root = document.documentElement, wv = window.chrome && window.chrome.webview;
  var own = {
    "ty.set": ["Settings", "الإعدادات"], "ty.open": ["Open DeepNile", "افتح DeepNile"], "ty.quit": ["Quit DeepNile", "اخرج من DeepNile"], "ty.quits": ["Sharing stops until you open DeepNile again.", "تتوقف المشاركة حتى تفتح DeepNile من جديد."],
    "ty.work": ["Working for others", "يعمل لغيرك"], "ty.idle": ["Ready", "جاهز"], "ty.idles": ["Nobody needs it right now.", "لا أحد يحتاجه الآن."],
    "ty.paused": ["Sharing is paused", "المشاركة متوقفة مؤقتًا"], "ty.until": ["Until {h}. Your own conversations still work.", "حتى {h}. ومحادثاتك أنت ما زالت تعمل."],
    "ty.untilyou": ["Until you share again. Your own conversations still work.", "حتى تشارك من جديد. ومحادثاتك أنت ما زالت تعمل."],
    "ty.serving": ["{n} conversations", "{n} محادثات"], "ty.serving1": ["1 conversation", "محادثة واحدة"], "ty.serving2": ["2 conversations", "محادثتان"], "ty.servingm": ["{n} conversations", "{n} محادثة"],
    "ty.pause": ["Pause", "أوقف مؤقتًا"], "ty.again": ["Share again", "شارك من جديد"],
    "ty.p1": ["For an hour", "لمدة ساعة"], "ty.p2": ["Until tomorrow", "حتى الغد"], "ty.p3": ["Until I share again", "حتى أشارك من جديد"]
  };
  Object.keys(own).forEach(function (k) { if (!W[k]) W[k] = own[k]; });
  var lang = "en", why = null, now = null, up = false, upd = null, updWord = "";   /* updWord: 143.8, the frame's word for who can replace this copy */
  function t(k) { var v = W[k]; return v ? v[lang === "ar" ? 1 : 0] : k; }
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function tell(m) { if (wv) wv.postMessage(m); }
  function words() {
    root.lang = lang; root.dir = lang === "ar" ? "rtl" : "ltr";
    document.querySelectorAll("[data-t]").forEach(function (e) { e.textContent = t(e.getAttribute("data-t")); });
    document.querySelectorAll("[data-ta]").forEach(function (e) { var w = t(e.getAttribute("data-ta")); e.setAttribute("aria-label", w); e.title = w; });
  }
  /* offer.why's until is a time as text (ISO 8601) */
  function clock(when) {
    var d = new Date(typeof when === "number" ? when * 1000 : when);
    return isNaN(d.getTime()) ? "" : new Intl.DateTimeFormat(lang === "ar" ? "ar-EG-u-nu-latn" : "en-GB", { hour: "2-digit", minute: "2-digit" }).format(d);
  }
  function render() {
    $("t-down").hidden = up; $("t-box").hidden = !up; $("t-acts").hidden = !up || !$("t-pick").hidden;
    if (!up) { size(); return; }
    var paused = !!(why && why.reason === "OWNER"), working = !!(now && now.working) && !paused;
    var dot = $("t-dot");
    dot.className = "t-dot" + (paused ? " is-off" : working ? "" : " is-ready");
    $("t-state").textContent = paused ? t("ty.paused") : working ? t("ty.work") : t("ty.idle");
    var line = "";
    if (paused) line = why.until ? esc(t("ty.until")).replace("{h}", "<bdi>" + esc(clock(why.until)) + "</bdi>") : esc(t("ty.untilyou"));
    else if (working) { var n = (now.sessions || []).reduce(function (a, s) { return a + (s.n || 0); }, 0); line = n ? esc(t(n === 1 ? "ty.serving1" : n === 2 ? "ty.serving2" : document.documentElement.lang === "ar" && (n % 100 > 10 || n % 100 < 3) ? "ty.servingm" : "ty.serving")).replace("{n}", "<bdi>" + n + "</bdi>") : "";   /* P138: the count's own form */ }
    else line = esc(t("ty.idles"));
    $("t-line").innerHTML = line;
    var ready = !!(upd && upd.state === "STAGED" && upd.available);   /* 42.4c: an update that is ready, and its button */
    $("t-upd").hidden = !ready;
    if (ready) {
      /* 143.8: the frame's word for who can replace this copy (124): `place` and `owner` have their own sentence and no button */
      var cant = updWord === "place" || updWord === "owner";
      $("t-updline").innerHTML = esc(t(cant ? "up." + updWord : "up.fly")).replace("{n}", "<bdi>" + esc(upd.available.version) + "</bdi>");
      $("t-updgo").hidden = cant;
      $("t-updgo").textContent = t(upd.mode === "ask" ? "up.install" : "up.restart");
    }
    var c = $("t-chain"); if (working) c.setAttribute("running", ""); else c.removeAttribute("running");
    var pb = $("t-pause");
    pb.querySelector("dn-icon").setAttribute("name", paused ? "play" : "pause");
    pb.querySelector("span").textContent = t(paused ? "ty.again" : "ty.pause");
    pb.dataset.paused = paused ? "1" : "";
    size();
  }
  function size() { requestAnimationFrame(function () { tell({ shell: "fly_size", h: Math.ceil($("fly").getBoundingClientRect().height) }); }); }
  function refresh() {
    if (!up) { render(); return; }
    DNE.call("offer.why").then(function (m) { if (m.ok) why = m.r; render(); });
    DNE.call("update.get").then(function (m) { if (m.ok) { upd = m.r; render(); } });
  }
  function start() {
    DNE.call("prefs.get").then(function (m) {
      if (m.ok) { lang = m.r.language; if (m.r.theme !== "system") root.setAttribute("data-theme", m.r.theme); else root.removeAttribute("data-theme"); words(); }
      refresh();
    });
    DNE.watch("share.watch", function (ev, d) { now = d; refresh(); });
  }

  $("t-pause").addEventListener("click", function () {
    if (this.dataset.paused) { DNE.call("share.resume").then(refresh); return; }
    $("t-pick").hidden = false; render();
  });
  document.querySelectorAll("[data-p]").forEach(function (b) {
    b.addEventListener("click", function () {
      var p = b.getAttribute("data-p"), a = p === "hour" ? { for_s: 3600 } : p === "tomorrow" ? { until: "tomorrow" } : {};
      $("t-pick").hidden = true;
      DNE.call("share.pause", a).then(refresh);
    });
  });
  $("t-open").addEventListener("click", function () { tell({ shell: "fly_open_main" }); });
  $("t-updgo").addEventListener("click", function () {
    var b = this; b.setAttribute("aria-busy", "true");
    var go = function () { tell({ shell: "update_now" }); };
    if (upd && upd.mode === "ask") DNE.call("update.yes", { version: upd.available.version }).then(function (m) { if (m.ok) go(); else b.removeAttribute("aria-busy"); });
    else go();
  });
  $("t-set").addEventListener("click", function () { tell({ shell: "fly_open_main", place: "settings" }); });
  $("t-quit").addEventListener("click", function () { tell({ shell: "fly_quit" }); });
  $("t-start").addEventListener("click", function () { this.setAttribute("aria-busy", "true"); tell({ shell: "start_engine" }); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") tell({ shell: "fly_close" }); });
  if (wv) wv.addEventListener("message", function (e) {
    var m = e.data;
    if (!m || typeof m !== "object") return;
    if (m.shell === "fly_version") { $("t-ver").textContent = m.version; var uw = m.update === "place" || m.update === "owner" || m.update === "self" ? m.update : ""; if (uw !== updWord) { updWord = uw; render(); } }
    if (m.shell === "fly_open") { $("t-pick").hidden = true; refresh(); }
  });
  DNE.onEngine(function (s) { var was = up; up = s === "up"; if (up && !was) start(); else render(); });
  words();
  if (window.ResizeObserver) new ResizeObserver(size).observe($("fly"));
})();
