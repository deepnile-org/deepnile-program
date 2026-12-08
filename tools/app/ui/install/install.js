/* The installer and the removal (docs/program-spec.md 36; design spec 9d, 9f). The frame does the work (Windows
   Installer with its own window off) and says each step: {"shell":"setup"|"remove","state",...} and progress. */
(function () {
  "use strict";
  var W = {
    "w.window": ["Window", "النافذة"], "w.min": ["Minimize", "تصغير"], "w.max": ["Maximize", "تكبير"], "w.close": ["Close", "إغلاق"],
    "i.line": ["Installing DeepNile for you only. Nothing needs an administrator.", "يُثبَّت DeepNile لك وحدك. لا يحتاج شيء إلى مدير الجهاز."],
    "setup.system_too": ["DeepNile is also installed for every user of this computer. This install is yours alone, and it is the one that opens for you.", "DeepNile مثبَّت أيضًا لكل مستخدمي هذا الجهاز. هذا التثبيت لك وحدك، وهو الذي يُفتح لك."],
    "u.line": ["Updating DeepNile {a} to {b}. Your identity, your conversations and your settings stay as they are.", "يُحدَّث DeepNile من {a} إلى {b}. تبقى هويتك ومحادثاتك وإعداداتك كما هي."],
    "n.t": ["A newer DeepNile is already on this computer", "يوجد على هذا الجهاز إصدار أحدث من DeepNile"],
    "n.s": ["This file installs {b}, and this computer has {a}. Nothing was changed.", "هذا الملف يثبّت {b}، وعلى هذا الجهاز {a}. لم يتغيّر شيء."],
    "n.open": ["Open DeepNile", "افتح DeepNile"], "x.close": ["Close", "أغلق"],
    "e.t": ["DeepNile couldn't be installed", "تعذّر تثبيت DeepNile"],
    "e.disk": ["There isn't enough room on this disk: DeepNile needs {m} MB more.", "لا توجد مساحة كافية على هذا القرص: يحتاج DeepNile إلى {m} ميجابايت إضافية."],
    "e.busy": ["Another program is being installed or removed. Wait for it to end, then try again.", "يجري تثبيت برنامج آخر أو إزالته. انتظر حتى ينتهي، ثم حاول مرة أخرى."],
    "e.failed": ["Windows Installer stopped (error {c}).", "توقف مُثبِّت Windows (الخطأ {c})."],
    "e.failed.l": ["DeepNile's installer stopped (error {c}).", "توقف مُثبِّت DeepNile (الخطأ {c})."],
    "rm.failed.l": ["The removal stopped (error {c}).", "توقفت الإزالة (الخطأ {c})."],
    "e.nothing": ["Nothing was changed on this computer.", "لم يتغيّر شيء على هذا الجهاز."],
    "e.go": ["Try again", "حاول مرة أخرى"],
    "rm.t": ["Remove DeepNile from this computer?", "هل تزيل DeepNile من هذا الجهاز؟"],
    "rm.goes": ["What goes", "ما يُزال"], "rm.goes1": ["The program, its shortcuts and starting when you sign in. Sharing stops now.", "البرنامج، واختصاراته، وتشغيله عند تسجيل دخولك. وتتوقف المشاركة الآن."],
    "rm.stays": ["What stays", "ما يبقى"], "rm.stays1": ["Your identity and your conversations, in your own folder. If you install DeepNile again, it finds them there.", "هويتك ومحادثاتك، في مجلدك. وإذا ثبّتَّ DeepNile مرة أخرى وجدها هناك."],
    "rm.o1": ["Also remove my identity from this computer", "أزل هويتي أيضًا من هذا الجهاز"], "rm.o1s": ["Without your recovery words it cannot come back.", "من دون كلمات الاسترجاع تضيع نهائيًا."],
    "rm.o2": ["Also remove my conversations", "أزل محادثاتي أيضًا"], "rm.o2s": ["Those on your other computers stay there.", "تبقى المحادثات الموجودة على أجهزتك الأخرى هناك."],
    "rm.go": ["Remove DeepNile", "أزل DeepNile"], "rm.keep": ["Keep it", "أبقِه"],
    "rm.ing": ["Removing DeepNile from this computer", "يُزال DeepNile من هذا الجهاز"],
    "rm.done": ["DeepNile was removed", "أُزيل DeepNile"],
    "rm.program": ["The program", "البرنامج"], "rm.shortcuts": ["Its shortcuts", "اختصاراته"], "rm.sign-in": ["Starting when you sign in", "تشغيله عند تسجيل دخولك"],
    "rm.identity": ["Your identity on this computer", "هويتك على هذا الجهاز"], "rm.conversations": ["Your conversations", "محادثاتك"],
    "rm.kept": ["Your identity and your conversations stay in", "تبقى هويتك ومحادثاتك في"], "rm.kept1": ["Your identity stays in", "تبقى هويتك في"], "rm.kept2": ["Your conversations stay in", "تبقى محادثاتك في"],
    "rm.fail": ["DeepNile couldn't be removed", "تعذّرت إزالة DeepNile"]
  };
  var root = document.documentElement, lang = /^ar/i.test(navigator.language || "") ? "ar" : "en";
  var wv = window.chrome && window.chrome.webview, mode = "", info = {}, removing = {};
  function t(k) { var v = W[k]; return v ? v[lang === "ar" ? 1 : 0] : k; }
  window.DNWords = t;
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function bdi(s) { return "<bdi>" + esc(s) + "</bdi>"; }
  function fill(k, map) { var s = esc(t(k)); Object.keys(map || {}).forEach(function (x) { s = s.split(x).join(map[x]); }); return s; }
  function tell(m) { if (wv) wv.postMessage(m); }
  function look() {
    root.lang = lang; root.dir = lang === "ar" ? "rtl" : "ltr";
    document.querySelectorAll("[data-ta]").forEach(function (e) { var w = t(e.getAttribute("data-ta")); e.setAttribute("aria-label", w); if (e.hasAttribute("title")) e.title = w; });
    if (window.DNFrame) { DNFrame.sync(); DNFrame.barColour(); }
  }
  /* the opening (9d): the mark drawn large in the middle, the link filling under it; or a page in the window */
  function working(line) {
    $("main").classList.add("opening"); $("work").hidden = false; $("stage").innerHTML = "";
    $("line").innerHTML = line; $("mark").setAttribute("light", "");
  }
  function page(html) {
    $("mark").removeAttribute("light"); $("main").classList.remove("opening"); $("work").hidden = true;
    $("stage").innerHTML = html;
  }
  function progress(x) { $("bar-fill").style.transform = "scaleX(" + Math.max(0, Math.min(1, x)) + ")"; }
  function buttons(main, mainKey, quietKey, cls) {
    return '<div class="dn-actions"><button type="button" class="dn-btn ' + (cls || "dn-main") + '" id="' + main + '">' + esc(t(mainKey)) + '</button><button type="button" class="dn-btn dn-quiet" id="quit">' + esc(t(quietKey)) + "</button></div>";
  }
  function wireQuit() { var q = $("quit"); if (q) q.onclick = function () { tell({ shell: "window", do: "close" }); }; }

  function setupState(m) {
    if (m.progress !== undefined) { progress(m.progress); return; }
    if (m.state === "installing") { working(esc(t("i.line")) + (m.system_too ? "<br>" + esc(t("setup.system_too")) : "")); return; }   /* 99.7 */
    if (m.state === "update") { working(fill("u.line", { "{a}": bdi(m.have), "{b}": bdi(m["this"]) })); return; }
    if (m.state === "installed") { progress(1); tell({ shell: "setup_open" }); return; }
    if (m.state === "newer") {
      page('<h1 class="dn-h2">' + esc(t("n.t")) + '</h1><p class="dn-lead">' + fill("n.s", { "{a}": bdi(m.have), "{b}": bdi(m["this"]) }) + "</p>" + buttons("open", "n.open", "x.close"));
      $("open").onclick = function () { this.setAttribute("aria-busy", "true"); tell({ shell: "setup_open" }); }; wireQuit(); return;
    }
    if (m.state === "problem") {
      var why = m.why === "disk" ? fill("e.disk", { "{m}": bdi(Math.round(m.need_mb)) }) : m.why === "busy" ? esc(t("e.busy")) : fill(info.os === "linux" ? "e.failed.l" : "e.failed", { "{c}": bdi(m.code) });
      page('<h1 class="dn-h2">' + esc(t("e.t")) + '</h1><p class="dn-lead">' + why + '</p><p class="i-small">' + esc(t("e.nothing")) + "</p>" + buttons("again", "e.go", "x.close"));
      $("again").onclick = function () { progress(0); working(esc(t("i.line"))); tell({ shell: "setup_start" }); }; wireQuit();
    }
  }
  function sw(id, title, sub) {
    return '<div class="dn-setting"><b>' + esc(t(title)) + "</b><small>" + esc(t(sub)) + '</small><span class="dn-ctl"><label class="dn-switch"><input type="checkbox" role="switch" id="' + id + '"><span class="dn-track"></span></label></span></div>';
  }
  function removeAsk() {
    page('<h1 class="dn-h2">' + esc(t("rm.t")) + '</h1><div class="i-two"><div><b>' + esc(t("rm.goes")) + "</b><span>" + esc(t("rm.goes1")) + "</span></div><div><b>" + esc(t("rm.stays")) + "</b><span>" + esc(t("rm.stays1")) + "</span></div></div>" +
      '<section class="dn-card">' + sw("o1", "rm.o1", "rm.o1s") + sw("o2", "rm.o2", "rm.o2s") + "</section>" + buttons("remove", "rm.go", "rm.keep", "i-bad"));
    $("remove").onclick = function () {
      removing = { identity: $("o1").checked, conversations: $("o2").checked };
      progress(0); working(esc(t("rm.ing")));
      tell({ shell: "remove_start", identity: removing.identity, conversations: removing.conversations });
    };
    wireQuit();
  }
  function removeState(m) {
    if (m.progress !== undefined) { progress(m.progress); return; }
    if (m.state === "removing") return;
    if (m.state === "removed") {
      var gone = m.gone || [], keptKey = gone.indexOf("identity") >= 0 ? "rm.kept2" : gone.indexOf("conversations") >= 0 ? "rm.kept1" : "rm.kept";
      var all = gone.indexOf("identity") >= 0 && gone.indexOf("conversations") >= 0;
      page('<h1 class="dn-h2">' + esc(t("rm.done")) + '</h1><ul class="i-list">' + gone.map(function (g) { return "<li>" + esc(t("rm." + g)) + "</li>"; }).join("") + "</ul>" +
        (all ? "" : '<p class="i-small">' + esc(t(keptKey)) + ' <span class="i-path">' + esc(m.kept_in) + "</span></p>") +
        '<div class="dn-actions"><button type="button" class="dn-btn dn-main" id="quit">' + esc(t("x.close")) + "</button></div>");
      wireQuit(); return;
    }
    if (m.state === "problem") {
      page('<h1 class="dn-h2">' + esc(t("rm.fail")) + '</h1><p class="dn-lead">' + fill(info.os === "linux" ? "rm.failed.l" : "e.failed", { "{c}": bdi(m.code) }) + "</p>" + buttons("again", "e.go", "x.close"));
      $("again").onclick = removeAsk; wireQuit();
    }
  }
  if (wv) wv.addEventListener("message", function (e) {
    var m = e.data;
    if (!m || typeof m !== "object") return;
    if (m.shell === "setup_info") {
      info = m; mode = m.mode;
      if (mode === "setup") { working(esc(t("i.line"))); $("mark").open(); setTimeout(function () { tell({ shell: "setup_start" }); }, 1400); }
      else { $("main").classList.remove("opening"); removeAsk(); }
      return;
    }
    if (m.shell === "setup") setupState(m);
    else if (m.shell === "remove") removeState(m);
  });
  look();
  if (window.DNE) { DNE.size(760, 540); DNE.theme(matchMedia("(prefers-color-scheme: dark)").matches); }
  tell({ shell: "setup_info" });
})();
