/* The first run (docs/program-spec.md 29). Built: sharing and the agreement, the measures, ready. Owed (said, then
   taken up by a later release where this one stops): the identity, the model's parts, the fetch, the own test.
   Words: the storyboard's own where it had them (firstrun-v1); stage A's drafts are marked "stage A". */
(function () {
  "use strict";
  var W = {
    "w.min": ["Minimize", "تصغير"], "w.max": ["Maximize", "تكبير"], "w.restore": ["Restore", "استعادة"], "w.close": ["Close", "إغلاق"],
    "w.window": ["Window", "النافذة"], "r.steps": ["Steps", "الخطوات"],
    "f01.t": ["DeepNile isn't running in the background. Start it?", "DeepNile لا يعمل في الخلفية. هل تشغّله؟"],
    "f01.p": ["Your conversations and settings stay as they are.", "محادثاتك وإعداداتك تبقى كما هي."], "f01.go": ["Start it", "شغّله"],
    "q.t": ["Share this computer with the network?", "هل تشارك هذا الجهاز مع الشبكة؟"],
    /* stage A: no public network and no credits yet, so the three lines say what sharing means now */
    "q.1": ["It already works with your own computers and your friends'. Sharing lets other members use it too, once the network opens.", "هو يعمل أصلًا مع أجهزتك وأجهزة أصدقائك. والمشاركة تتيح لبقية الأعضاء أن يستخدموه حين تُفتح الشبكة."],
    "q.2": ["Until then nobody else uses it.", "وحتى ذلك الحين لا يستخدمه أحد غيرهم."],
    "q.3": ["Your own programs always come first, and one press pauses it.", "برامجك أنت لها الأولوية دائمًا، وضغطة واحدة توقفه مؤقتًا."],
    "q.yes": ["Share this computer", "شارك هذا الجهاز"], "q.yess": ["You can change this at any time.", "يمكنك تغيير هذا في أي وقت."],
    "q.no": ["Don't share", "لا تشارك"], "q.nos": ["It works only with your own computers and your friends'.", "يعمل مع أجهزتك وأجهزة أصدقائك فقط."],
    "q.legal": ["By starting you agree to the Terms of use, the Privacy notice and the Acceptable use policy.", "ببدئك توافق على شروط الاستخدام، وإشعار الخصوصية، وسياسة الاستخدام المقبول."],
    "q.go": ["Agree and start", "وافق وابدأ"],
    "q.rep": ["Send problem reports", "أرسل تقارير المشاكل"], "q.reps": ["It helps us fix what breaks. When something goes wrong, DeepNile sends us a short note: which part, the error's number, the version and your system. Never your words, your files or who you are.", "تساعدنا على إصلاح ما يتعطّل. حين يحدث خطأ يرسل لنا DeepNile ملاحظة قصيرة: أي جزء، ورقم الخطأ، والإصدار، ونسخة نظام التشغيل عندك. ولا يرسل أبدًا كلامك ولا ملفاتك ولا من أنت."],
    "q.ex": ["See an example", "اعرض مثالًا"], "q.exh": ["Hide the example", "أخفِ المثال"],
    "c.t": ["Is this your first computer with DeepNile?", "هل هذا أول جهاز لك مع DeepNile؟"],
    "c.yes": ["Yes, it's my first", "نعم، هذا أول جهاز"], "c.yess": ["We make your identity here. No account, no email, no phone.", "ننشئ هويتك هنا. بلا حساب، ولا بريد، ولا هاتف."],
    "c.no": ["No, add it to my others", "لا، أضفه إلى أجهزتي"],
    "c.later": ["Adding this computer to your others comes in a later version of DeepNile.", "إضافة هذا الجهاز إلى أجهزتك الأخرى تأتي في إصدار لاحق من DeepNile."],
    "c.go": ["Continue", "تابع"],
    "w.t": ["Your recovery words", "كلمات الاسترجاع"],
    "w.s": ["Write these 24 words on paper, in order. If this computer is lost, they are the only way back to your computers and your friends.", "اكتب هذه الكلمات الأربع والعشرين على ورقة بالترتيب. إذا فُقد هذا الجهاز، فهي الطريق الوحيد للعودة إلى أجهزتك وأصدقائك."],
    "w.go": ["I wrote them down", "كتبتها"], "w.skip": ["Skip", "تخطَّ"],
    "w.ask": ["Type word {a} and word {b}", "اكتب الكلمة {a} والكلمة {b}"], "w.check": ["Check", "تحقق"], "w.show": ["Show the words again", "اعرض الكلمات مرة أخرى"],
    "w.bad": ["Those don't match. Look at the paper again.", "غير مطابقتين. انظر إلى الورقة مرة أخرى."],
    "w.w1": ["Without these words, losing this computer means starting again. You'd add your computers and your friends once more.", "من دون هذه الكلمات، ستبدأ من جديد إذا فقدت هذا الجهاز، وتضيف أجهزتك وأصدقاءك مرة أخرى."],
    "w.w2": ["Are you sure? We can't recover them for you. Nobody can.", "هل أنت متأكد؟ لا نستطيع استعادتها لك، ولا يستطيع أحد."],
    "w.sure": ["Skip anyway", "تخطَّ على أي حال"], "w.back": ["Go back", "ارجع"],
    "w.copy": ["Copy the words", "انسخ الكلمات"],
    "w.sheet": ["Print or save as PDF", "اطبع أو احفظ PDF"],
    "p.s": ["A sheet with your 24 words. Keep it somewhere safe.", "ورقة فيها كلماتك الأربع والعشرون. احفظها في مكان آمن."],
    "p.print": ["Print", "اطبع"], "p.pdf": ["Save as PDF", "احفظ PDF"], "p.close": ["Close", "أغلق"],
    "p.title": ["Save the recovery sheet", "احفظ ورقة الاسترجاع"],
    "p.cloud": ["This folder is copied to OneDrive, so the words would leave this computer.", "هذا المجلد يُنسخ إلى OneDrive، فتخرج الكلمات من هذا الجهاز."],
    "p.other": ["Choose another place", "اختر مكانًا آخر"], "p.anyway": ["Save here anyway", "احفظ هنا على أي حال"],
    "p.saved": ["Saved: {name}. Move it to a USB drive you keep unplugged, then delete it here.", "حُفظت: {name}. انقلها إلى ذاكرة USB تبقى مفصولة، ثم احذفها من هنا."],
    "p.show": ["Show in folder", "اعرضها في المجلد"],
    "p.fail": ["Couldn't print or save. Write them by hand.", "تعذّرت الطباعة أو الحفظ. اكتبها بيدك."],
    "s.kind": ["Recovery sheet", "ورقة الاسترجاع"],
    "s.t": ["Your recovery words", "كلمات الاسترجاع"],
    "s.date": ["Made on {d}", "أُنشئت في {d}"],
    "s.safe": ["Keep it safe", "احفظها في أمان"],
    "s.l1": ["Keep this sheet somewhere safe: a drawer, a safe, a sealed envelope.", "احفظ هذه الورقة في مكان آمن: درج، أو خزنة، أو ظرف مغلق."],
    "s.l2": ["If you saved it as a PDF, move it to a USB drive you keep unplugged, and delete it from this computer.", "إذا حفظتها ملف PDF، فانقلها إلى ذاكرة USB تبقى مفصولة، واحذفها من هذا الجهاز."],
    "s.l3": ["Never photograph it, type it into a website or send it to anyone. DeepNile will never ask for these words.", "لا تصوّرها، ولا تكتبها في أي موقع، ولا ترسلها لأحد. لن يطلب منك DeepNile هذه الكلمات أبدًا."],
    "s.l4": ["Whoever has these words can take your identity, your computers and your friends.", "من يملك هذه الكلمات يستطيع أخذ هويتك وأجهزتك وأصدقائك."],
    "s.foot": ["This sheet was made on your computer. DeepNile has no copy of it.", "صُنعت هذه الورقة على جهازك. لا يملك DeepNile نسخة منها."],
    "w.copied": ["Copied. Paste them where you keep secrets: any program on this computer can read a copy. DeepNile wipes it in a minute.", "نُسخت. الصقها حيث تحفظ أسرارك: أي برنامج على هذا الجهاز يستطيع قراءة النسخة. يمسحها DeepNile بعد دقيقة."],
    "w.wiped": ["The copy is wiped.", "مُسحت النسخة."],
    "w.nocopy": ["Couldn't copy. Write them by hand.", "تعذّر النسخ. اكتبها بيدك."],
    "m.t": ["Getting to know this computer", "نتعرف على هذا الجهاز"], "m.s": ["Nothing leaves it. These measurements decide what it can hold.", "لا يغادره شيء. هذه القياسات تحدد ما يستطيع حمله."],
    "m.1": ["Graphics card", "كرت الشاشة"], "m.2": ["Memory", "الذاكرة"], "m.3": ["Disk", "القرص"], "m.4": ["Internet line", "خط الإنترنت"],
    "m.run": ["measuring", "يُقاس الآن"], "m.go": ["Continue", "تابع"],
    "m.card": ["{n}, {g} GB of graphics memory", "{n}، {g} جيجابايت من ذاكرة الكرت"], "m.nocard": ["None found. The processor does the work.", "لم نجد كرتًا. يعمل المعالج بدلًا منه."],
    "m.mem": ["{t} GB, {f} free now", "{t} جيجابايت، {f} منها حرة الآن"], "m.disk": ["{f} GB free", "{f} جيجابايت حرة"],
    "m.line": ["Measured once DeepNile joins the network", "يُقاس حين ينضم DeepNile إلى الشبكة"],
    "r.t": ["This computer is ready", "هذا الجهاز جاهز"],
    "r.s": ["Graphics card: {c}. Memory: {m} GB. Disk: {d} GB free.", "كرت الشاشة: {c}. الذاكرة: {m} جيجابايت. القرص: {d} جيجابايت متاحة."],
    "r.later": ["The next versions add the models.", "تضيف الإصدارات التالية النماذج."],
    "r.open": ["Open DeepNile", "افتح DeepNile"]
  };
  var root = document.documentElement, lang = "en", share = true, measures = {};
  /* the words of joining by a code (plan 10c, program-spec 95) are main's words.js, loaded before this file */
  function t(k) { var v = W[k] || (window.DN_WORDS && window.DN_WORDS[k]); return v ? v[lang === "ar" ? 1 : 0] : k; }
  window.DNWords = t;
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function num(n) { return "<bdi>" + Math.round(n).toLocaleString("en-GB") + "</bdi>"; }
  function name(s) { return "<bdi>" + esc(s) + "</bdi>"; }
  function fill(k, map) { var s = esc(t(k)); Object.keys(map).forEach(function (x) { s = s.replace(x, map[x]); }); return s; }
  function words() {
    document.querySelectorAll("[data-t]").forEach(function (e) { e.textContent = t(e.getAttribute("data-t")); });
    document.querySelectorAll("[data-ta]").forEach(function (e) { var w = t(e.getAttribute("data-ta")); e.setAttribute("aria-label", w); if (e.hasAttribute("title")) e.title = w; });
    shownMeasures();
  }
  function look() {
    root.lang = lang; root.dir = lang === "ar" ? "rtl" : "ltr";
    $("lang").value = lang;
    words();
    linkNote();
    if (window.DNFrame) { DNFrame.sync(); DNFrame.barColour(); }
  }
  /* section 137.3: an invite link came while DeepNile is not set up. The main page passes on only that one came (the
     address's "#link"); the bridge gives this page a link's arrival, and its code is dropped here unread (LK-I8). The
     words are the window's own (main/words.js, loaded by this page) */
  var linkCame = location.hash === "#link" || location.hash === "#linkc", linkCredits = location.hash === "#linkc";   /* 142.3: an address link has its own sentence */
  function linkNote() { var n = $("link-note"); if (!n) return; n.hidden = !linkCame; $("link-note-t").textContent = linkCame ? t(linkCredits ? "cr.l.setup" : "fr.link.setup") : ""; }
  DNE.onLink(function (l) { linkCame = true; linkCredits = !!l && l.kind === "credits"; linkNote(); });
  /* the five steps at the window's end: share, identity, measure, parts, ready; a link is drawn when its step is done */
  function steps(done) {
    var lk = document.querySelectorAll("#steps .dn-lk");
    lk.forEach(function (p, i) { p.style.opacity = done.indexOf(i) >= 0 ? 1 : 0.18; });
  }
  function show(id) {
    ["down", "s-share", "s-identity", "s-join", "s-words", "s-measure", "s-ready"].forEach(function (s) { $(s).hidden = s !== id; });
    if (window.DNPair) DNPair.firstShow(id === "s-join");
  }

  function shownMeasures() {
    var c = measures.card, m = measures.memory, d = measures.disk;
    $("m-card").innerHTML = c ? (c.length ? fill("m.card", { "{n}": name(c[0].name), "{g}": num(c[0].mb / 1024) }) : esc(t("m.nocard"))) : esc(t("m.run"));
    $("m-memory").innerHTML = m ? fill("m.mem", { "{t}": num(m.total_mb / 1024), "{f}": num(m.free_mb / 1024) }) : esc(t("m.run"));
    $("m-disk").innerHTML = d ? fill("m.disk", { "{f}": num(d.free_gb) }) : esc(t("m.run"));
    $("m-line").textContent = "line" in measures ? t("m.line") : t("m.run");
    var n = ["card", "memory", "disk", "line"].filter(function (k) { return k in measures; }).length;
    $("link-fill").style.strokeDasharray = (n * 25) + " 100";
    if (c && m && d) {
      $("ready-line").innerHTML = fill("r.s", { "{c}": c.length ? name(c[0].name) : esc(t("m.nocard")), "{m}": num(m.total_mb / 1024), "{d}": num(d.free_gb) });
    }
  }

  /* plan 10c 1: "No, add it to my others" is on when this build has the network's link (state.get names mt-node);
     a build without it keeps the option off with c.later (10c 9.5) */
  var hasNode = false, joining = false;
  function noOption() {
    var b = document.querySelector('#s-identity .r-opt[data-v="no"]'), small = b.querySelector("small");
    b.disabled = !hasNode;
    if (hasNode) b.removeAttribute("aria-disabled"); else { b.setAttribute("aria-disabled", "true"); if (b.getAttribute("aria-checked") === "true") document.querySelector('#s-identity .r-opt[data-v="yes"]').click(); }
    small.setAttribute("data-t", hasNode ? "c.nos" : "c.later"); small.textContent = t(hasNode ? "c.nos" : "c.later");
  }
  function fromState(m) {   /* state.get's answer: the link's presence, then the step */
    if (!m || !m.ok) return;
    hasNode = (m.r.children || []).some(function (c) { return c && c.name === "mt-node"; });
    noOption();
    goStep(m.r.first_run);
  }
  function goStep(fr) {
    if (fr.done) { DNE.size(1120, 760); location.href = "../main/index.html"; return; }
    if (fr.step === "legal") { show("s-share"); steps([]); return; }
    if (fr.step === "identity" && hasNode && (joining || (window.DNPair && DNPair.joining()))) { joining = true; show("s-join"); return; }   /* 10c B2 */
    if (fr.step === "identity") { show("s-identity"); steps([0]); return; }
    if (fr.step === "words") { show("s-words"); steps([0]); showWords(); return; }
    if (fr.step === "measure") { show("s-measure"); steps([0, 1]); measure(); return; }
    if (fr.measures) { measures = fr.measures; }
    shownMeasures();
    show("s-ready"); steps([0, 1, 2, 4]);
    DNE.call("prefs.get").then(function (m) { if (m.ok) $("rep-on").checked = m.r.reports !== false; });
  }
  function measure() {
    measures = {}; shownMeasures();
    DNE.watch("first.measure", function (ev, d) {
      if (ev !== "first.progress") return;
      measures[d.measure] = d.result;
      shownMeasures();
      if (Object.keys(measures).length === 4) $("measured").hidden = false;
    });
  }

  document.querySelectorAll(".r-opt").forEach(function (b) {
    b.addEventListener("click", function () {
      if (b.disabled) return;
      if (b.closest("#s-share")) share = b.getAttribute("data-v") === "yes";   /* each question its own group */
      b.parentNode.querySelectorAll(".r-opt").forEach(function (x) { x.setAttribute("aria-checked", x === b ? "true" : "false"); });
    });
  });
  /* problem reports (problems-spec 4), on the last step: the switch, and an example exactly as one is sent; nothing is
     sent before the first run is finished */
  $("rep-on").setAttribute("aria-label", t("q.rep"));
  $("rep-on").addEventListener("change", function () {
    var i = this, want = i.checked;
    DNE.call("prefs.set", { reports: want }).then(function (m) { i.checked = m.ok ? !!m.r.reports : !want; });
  });
  $("rep-ex").addEventListener("click", function () {
    var pre = $("rep-example"), open = pre.hidden;
    pre.textContent = JSON.stringify({"kind":"child.crash_loop","part":"member","code":"3221225477","n":3,"day":"2026-11-25","program":"0.1.0","engine":"0.1.9","os":"windows 10.0.26200","arch":"x64","lang":"en","sig":"3864f36946e45857"}, null, 1);
    pre.hidden = !open; this.setAttribute("aria-expanded", open ? "true" : "false");
    this.setAttribute("data-t", open ? "q.exh" : "q.ex"); this.textContent = t(open ? "q.exh" : "q.ex");   /* kept by a language change */
  });
  $("agree").addEventListener("click", function () {
    var btn = this; btn.setAttribute("aria-busy", "true");
    DNE.call("legal.get").then(function (m) {
      var v = {}; m.r.docs.forEach(function (d) { v[d.id] = d.version; });
      return DNE.call("legal.agree", { versions: v });
    }).then(function (m) {
      if (!m.ok) throw m;
      return DNE.call("offer.set", { on: share });   // after the agreement: before it the engine answers not_ready (4.5)
    }).then(function () {
      btn.removeAttribute("aria-busy");
      return DNE.call("state.get");
    }).then(fromState, function () { btn.removeAttribute("aria-busy"); });
  });
  /* ---- the recovery words (section 30): shown, two asked back; or skipped behind two warnings */
  var pos = [0, 0], warned = 0;
  function clearWords() { $("words").innerHTML = ""; $("sh-words").innerHTML = ""; $("sheet-thumb").innerHTML = ""; $("sheet-panel").hidden = true; $("words-actions").hidden = false; }
  /* ---- the recovery sheet (section 32): printed or kept as a PDF, never a text file; filled only with the words */
  function fillSheet(list) {
    var ol = $("sh-words"); ol.innerHTML = "";
    list.forEach(function (w, i) {
      var li = document.createElement("li"), n = document.createElement("span");
      n.textContent = i + 1; li.appendChild(n); li.appendChild(document.createTextNode(w)); ol.appendChild(li);
    });
  }
  function sheetPanel(on) {
    $("sheet-panel").hidden = !on; $("words").hidden = on; $("words-actions").hidden = on;
    $("sheet-note").hidden = true; $("sheet-cloud").hidden = true; $("sheet-saved").hidden = true; $("sheet-acts").hidden = false;
    if (on) $("copied").hidden = true;
    var th = $("sheet-thumb"); th.innerHTML = "";
    if (!on) return;
    $("sh-logo").src = (window.DN_BRAND || {}).logoDay || "";
    $("sh-date").textContent = t("s.date").replace("{d}", new Intl.DateTimeFormat(lang === "ar" ? "ar-EG-u-nu-latn" : "en-GB", { day: "numeric", month: "long", year: "numeric" }).format(new Date()));
    var c = $("sheet-page").cloneNode(true);
    c.removeAttribute("id"); c.querySelectorAll("[id]").forEach(function (e) { e.removeAttribute("id"); });
    th.appendChild(c);
  }
  function sheetDo(what, btn) {
    btn.setAttribute("aria-busy", "true");
    DNE.sheet(what, { title: t("p.title") }).then(function (m) {
      btn.removeAttribute("aria-busy");
      $("sheet-cloud").hidden = true; $("sheet-saved").hidden = true; $("sheet-acts").hidden = false; $("sheet-note").hidden = true;
      if (m.cancelled) return;
      var note = $("sheet-note");
      if (m.cloud) { note.textContent = t("p.cloud"); note.hidden = false; $("sheet-cloud").hidden = false; $("sheet-acts").hidden = true; return; }
      if (!m.ok) { note.textContent = t("p.fail"); note.hidden = false; return; }
      if (m["do"] === "pdf") { note.innerHTML = fill("p.saved", { "{name}": name(m.name || "") }); note.hidden = false; $("sheet-saved").hidden = false; $("sheet-acts").hidden = true; }
    });
  }
  function showWords() {
    $("ask").hidden = true; $("check").hidden = true; $("again").hidden = true; $("wrote").hidden = false; $("skip").hidden = false; $("copy").hidden = false;
    $("sheet").hidden = false; $("sheet-panel").hidden = true; $("words-actions").hidden = false;
    $("skip-warn").hidden = true; $("ask-bad").hidden = true; $("words").hidden = false; warned = 0;
    DNE.call("id.recovery.show").then(function (m) {
      if (!m.ok) { DNE.call("state.get").then(fromState); return; }
      var ol = $("words"); ol.innerHTML = "";
      m.r.words.forEach(function (w) { var li = document.createElement("li"); li.textContent = w; ol.appendChild(li); });
      fillSheet(m.r.words);
    });
  }
  function nextStep() { clearWords(); DNE.clearSecret(); $("copied").hidden = true; DNE.call("state.get").then(fromState); }
  /* section 31: the copy goes through the frame, marked out of Windows' clipboard history and cloud, wiped in a minute */
  $("copy").addEventListener("click", function () {
    var words = [].map.call(document.querySelectorAll("#words li"), function (li) { return li.textContent; });
    if (words.length !== 24) return;
    DNE.copySecret(words.join(" ")).then(function (m) {
      $("copied").textContent = t(m.ok ? "w.copied" : "w.nocopy"); $("copied").hidden = false;
    });
  });
  $("sheet").addEventListener("click", function () { sheetPanel(true); });
  $("sheet-close").addEventListener("click", function () { sheetPanel(false); });
  $("sheet-done").addEventListener("click", function () { sheetPanel(false); });
  $("sheet-print").addEventListener("click", function () { sheetDo("sheet_print", this); });
  $("sheet-pdf").addEventListener("click", function () { sheetDo("sheet_pdf", this); });
  $("sheet-other").addEventListener("click", function () { sheetDo("sheet_pdf", this); });
  $("sheet-anyway").addEventListener("click", function () { sheetDo("sheet_pdf_anyway", this); });
  $("sheet-show").addEventListener("click", function () { DNE.sheet("sheet_show"); });
  DNE.onWiped(function (wiped) { if (wiped && !$("copied").hidden) $("copied").textContent = t("w.wiped"); });
  $("identity-go").addEventListener("click", function () {
    var b = this;
    /* "No, add it to my others": the step that joins by a code (10c B2); the five links stay as they are */
    if (hasNode && document.querySelector('#s-identity .r-opt[data-v="no"]').getAttribute("aria-checked") === "true") { joining = true; show("s-join"); steps([0]); return; }
    b.setAttribute("aria-busy", "true");
    DNE.call("id.owner.new").then(function () { b.removeAttribute("aria-busy"); return DNE.call("state.get"); }).then(fromState);
  });
  $("wrote").addEventListener("click", function () {
    var a = 1 + Math.floor(Math.random() * 24), b;
    do { b = 1 + Math.floor(Math.random() * 24); } while (b === a);
    pos = a < b ? [a, b] : [b, a];
    clearWords(); $("words").hidden = true; $("copy").hidden = true; $("sheet").hidden = true;
    $("ask-line").innerHTML = t("w.ask").replace("{a}", "<bdi>" + pos[0] + "</bdi>").replace("{b}", "<bdi>" + pos[1] + "</bdi>");
    $("ask-a").value = ""; $("ask-b").value = ""; $("ask").hidden = false; $("ask-bad").hidden = true;
    $("wrote").hidden = true; $("check").hidden = false; $("again").hidden = true;
  });
  $("check").addEventListener("click", function () {
    DNE.call("id.recovery.check", { at: pos, words: [$("ask-a").value, $("ask-b").value] }).then(function (m) {
      if (m.ok && m.r.ok) { $("ask-a").value = ""; $("ask-b").value = ""; nextStep(); return; }
      $("ask-bad").hidden = false; $("again").hidden = false;
    });
  });
  $("again").addEventListener("click", showWords);
  $("skip").addEventListener("click", function () { warned = 1; $("skip-text").textContent = t("w.w1"); $("skip-warn").hidden = false; });
  $("skip-no").addEventListener("click", function () { warned = 0; $("skip-warn").hidden = true; });
  $("skip-yes").addEventListener("click", function () {
    if (warned < 2) { warned = 2; $("skip-text").textContent = t("w.w2"); return; }
    DNE.call("id.recovery.skip", { warned: 2 }).then(nextStep);
  });
  $("measured").addEventListener("click", function () { DNE.call("state.get").then(fromState); });
  $("open").addEventListener("click", function () {
    var btn = this; btn.setAttribute("aria-busy", "true");
    DNE.call("first.finish").then(function () { return DNE.call("state.get"); }).then(fromState);
  });
  $("start").addEventListener("click", function () { this.setAttribute("aria-busy", "true"); DNE.startEngine(); });
  $("lang").addEventListener("change", function (e) { lang = e.detail.value; look(); DNE.call("prefs.set", { language: lang }); });

  if (window.DNPair) DNPair.first($("pr-first"), {
    back: function () {   /* pr.back: "Is this your first computer with DeepNile?" again, "No" still chosen */
      joining = false; show("s-identity"); steps([0]);
      var no = document.querySelector('#s-identity .r-opt[data-v="no"]'); if (no) no.focus();
    },
    go: function (b) {   /* B5's Continue: the first run goes on by state.get (program-spec 95.3, G2) */
      b.setAttribute("aria-busy", "true");
      DNE.call("state.get").then(function (m) { b.removeAttribute("aria-busy"); joining = false; fromState(m); });
    },
    drawn: function (done, running) {
      if (!$("s-join").hidden) steps(done ? [0, 1] : [0]);
      if (running && !$("s-identity").hidden) { joining = true; show("s-join"); steps([0]); }   /* a first run opened again while joining */
    }
  });
  look();
  DNE.size(760, 540);
  DNE.onEngine(function (s) {
    if (s !== "up") { show("down"); return; }
    DNE.call("prefs.get").then(function (m) {
      if (m.ok) { lang = m.r.language; look(); var dark = m.r.theme === "dark" || (m.r.theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches); if (m.r.theme !== "system") root.setAttribute("data-theme", m.r.theme); DNE.theme(dark); }
      return DNE.call("state.get");
    }).then(fromState);
  });
})();
