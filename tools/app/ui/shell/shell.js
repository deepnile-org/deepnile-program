/* The frame's own page (SC-4): the engine's state, sharing with pause, the language and the look, F01 and F05.
   Words: F01 and F05 are docs/program-spec.md 18's; the rest are drafts of this stand-in page. */
(function () {
  "use strict";
  var S = {
    "f01.t": ["DeepNile isn't running in the background. Start it?", "DeepNile لا يعمل في الخلفية. هل تشغّله؟"],
    "f01.p": ["Your conversations and settings stay as they are.", "محادثاتك وإعداداتك تبقى كما هي."],
    "f01.go": ["Start it", "شغّله"],
    "f05.t": ["This window is from an older version.", "هذه النافذة من إصدار أقدم."],
    "f05.p": ["Close it and open DeepNile again.", "أغلقها وافتح DeepNile من جديد."],
    "pc.t": ["This computer", "هذا الجهاز"], "pc.engine": ["DeepNile in the background", "DeepNile في الخلفية"],
    "pc.children": ["Programs it runs", "البرامج التي يشغّلها"], "pc.none": ["None yet", "لا شيء بعد"],
    "pc.since": ["Since {t}", "منذ {t}"],
    "sh.t": ["Sharing", "المشاركة"], "sh.pause": ["Pause", "أوقف مؤقتًا"], "sh.resume": ["Share again", "شارك من جديد"],
    "sh.wait": ["Sharing waits for the first run's agreement.", "المشاركة تنتظر الموافقة في أول تشغيل."],
    "w.OWNER": ["Paused by you.", "أوقفتها أنت مؤقتًا."], "w.BATTERY": ["Paused: this computer is on battery.", "متوقفة: الجهاز يعمل على البطارية."],
    "w.PRIVATE": ["Only your computers and your friends' use this one.", "لا يستخدم هذا الجهاز إلا أجهزتك وأجهزة أصدقائك."],
    "w.HOURS": ["Outside the hours you chose.", "خارج الساعات التي اخترتها."], "w.BUSY": ["Waiting: you're using this computer.", "تنتظر: أنت تستخدم هذا الجهاز."],
    "w.FULL_SCREEN": ["Waiting: a full-screen program is in front.", "تنتظر: برنامج يملأ الشاشة في المقدمة."],
    "w.PLAN": ["No model parts are planned for this computer yet.", "لم تُخطَّط أجزاء نماذج لهذا الجهاز بعد."],
    "bat": ["Battery {p}%", "البطارية {p}%"],
    "st.READY": ["Ready", "جاهز"], "st.STARTING": ["Starting", "يبدأ"], "st.DEGRADED": ["Something is wrong", "هناك مشكلة"], "st.STOPPING": ["Stopping", "يتوقف"],
    "chip.up": ["Running", "يعمل"], "chip.down": ["Not running", "لا يعمل"], "chip.update": ["An older window", "نافذة أقدم"],
    "pf.t": ["Language and look", "اللغة والمظهر"], "pf.sys": ["System", "النظام"], "pf.day": ["Day", "نهاري"], "pf.night": ["Night", "ليلي"],
    "w.min": ["Minimize", "تصغير"], "w.max": ["Maximize", "تكبير"], "w.restore": ["Restore", "استعادة"], "w.close": ["Close", "إغلاق"]
  };
  var root = document.documentElement, lang = "en", theme = "system", agreed = false;
  var last = { eng: null, children: null, state: "down", why: null, battery: null };
  function t(k) { var v = S[k]; return v ? v[lang === "ar" ? 1 : 0] : k; }
  function $(id) { return document.getElementById(id); }
  function words() {
    document.querySelectorAll("[data-t]").forEach(function (e) { e.textContent = t(e.getAttribute("data-t")); });
    document.querySelectorAll("[data-ta]").forEach(function (e) { var w = t(e.getAttribute("data-ta")); e.setAttribute("aria-label", w); if (e.hasAttribute("title")) e.title = w; });
  }
  window.DNWords = t;
  var dark = window.matchMedia("(prefers-color-scheme: dark)");
  function applyLook() {
    root.lang = lang; root.dir = lang === "ar" ? "rtl" : "ltr";
    if (theme === "system") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", theme);
    DNE.theme(theme === "dark" || (theme === "system" && dark.matches));
    $("lang").value = lang; $("theme").value = theme;
    words();
    refresh();
    if (window.DNFrame) { DNFrame.sync(); DNFrame.barColour(); }
  }
  dark.addEventListener("change", applyLook);

  function refresh() {                    // every word the engine's figures fill, in the language now
    $("eng-word").textContent = t("chip." + last.state);
    if (last.eng) engineState(last.eng);
    if (last.children) children(last.children);
    if (last.why) $("share-why").textContent = t("w." + last.why);
    else if (!agreed) $("share-why").textContent = t("sh.wait");
    $("battery").textContent = last.battery === null ? "" : t("bat").replace("{p}", last.battery);
  }
  function showEngine(s) {
    last.state = s;
    $("down").hidden = s !== "down"; $("update").hidden = s !== "update"; $("up").hidden = s !== "up";
    var chip = $("eng-chip").querySelector(".dn-dot");
    chip.className = "dn-dot" + (s === "up" ? "" : " dn-not");
    $("eng-word").textContent = t("chip." + s);
    $("start").removeAttribute("aria-busy");
    if (s === "up") load();
  }
  function engineState(e) {
    last.eng = e;
    $("eng-state").textContent = t("st." + e.state);
    $("eng-since").textContent = t("pc.since").replace("{t}", new Date(e.since).toLocaleString("en-GB"));
  }
  function children(list) { last.children = list; $("children").textContent = list && list.length ? list.map(function (c) { return c.name + ": " + c.state; }).join(", ") : t("pc.none"); }
  function why() {
    if (!agreed) { $("share-why").textContent = t("sh.wait"); $("pause").disabled = $("resume").disabled = true; return; }
    DNE.call("offer.why").then(function (m) {
      if (!m.ok) return;
      last.why = m.r.reason;
      $("share-why").textContent = t("w." + m.r.reason);
      $("pause").disabled = m.r.reason === "OWNER"; $("resume").disabled = m.r.reason !== "OWNER";
    });
  }
  function load() {
    DNE.call("prefs.get").then(function (m) { if (m.ok) { lang = m.r.language; theme = m.r.theme; applyLook(); } });
    DNE.call("state.get").then(function (m) { if (m.ok) { engineState(m.r.engine); children(m.r.children); } });
    DNE.watch("state.watch", function (ev, d) { if (d.engine) engineState(d.engine); if (d.children) children(d.children); if (d.first_run) { agreed = d.first_run.step !== "legal"; why(); } });
    DNE.call("legal.get").then(function (m) {
      agreed = !!(m.ok && m.r.agreed);
      why();
      if (agreed) DNE.watch("share.watch", function (ev, d) {
        var p = d.uses && d.uses.battery_pct;
        last.battery = p === null || p === undefined ? null : p;
        $("battery").textContent = last.battery === null ? "" : t("bat").replace("{p}", p);
        why();
      });
    });
  }
  $("start").addEventListener("click", function () { this.setAttribute("aria-busy", "true"); DNE.startEngine(); });
  $("pause").addEventListener("click", function () { DNE.call("share.pause", {}).then(why); });
  $("resume").addEventListener("click", function () { DNE.call("share.resume").then(why); });
  $("lang").addEventListener("change", function (e) { lang = e.detail.value; applyLook(); DNE.call("prefs.set", { language: lang }); });
  $("theme").addEventListener("change", function (e) { theme = e.detail.value; applyLook(); DNE.call("prefs.set", { theme: theme }); });
  words();
  DNE.onEngine(showEngine);
})();
