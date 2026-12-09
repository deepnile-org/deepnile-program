/* The recovery sheet for a page that has none in its own markup (docs/program-spec.md 32 and 38): the A4 article made
   once at the body's end (print media shows it alone), filled only while the words are on the screen, and the panel
   that shows it small with Print, Save as PDF and Close. The frame does the printing and the PDF (sheet_*). */
(function () {
  "use strict";
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function article(t) {
    var a = document.getElementById("sheet-page");
    if (!a) {
      a = document.createElement("article");
      a.className = "r-sheet dn-always-day"; a.id = "sheet-page"; a.setAttribute("aria-hidden", "true");
      document.body.appendChild(a);
    }
    a.innerHTML = '<header class="s-head"><img class="s-logo" alt="DeepNile" src="' + ((window.DN_BRAND || {}).logoDay || "") + '"><span class="s-kind">' + esc(t("s.kind")) + "</span></header>" +
      '<h1 class="s-title">' + esc(t("s.t")) + '</h1><p class="s-date"></p><ol class="s-words"></ol>' +
      '<section class="s-safe"><h2>' + esc(t("s.safe")) + '</h2><ul class="s-lines">' + ["s.l1", "s.l2", "s.l3", "s.l4"].map(function (k) { return "<li>" + esc(t(k)) + "</li>"; }).join("") + "</ul></section>" +
      '<p class="s-foot">' + esc(t("s.foot")) + "</p>";
    return a;
  }
  /* fill(words, t, lang): the sheet holds the words; clear(): it holds none */
  function fill(words, t, lang) {
    var a = article(t);
    a.querySelector(".s-date").textContent = t("s.date").replace("{d}", new Intl.DateTimeFormat(lang === "ar" ? "ar-EG-u-nu-latn" : "en-GB", { day: "numeric", month: "long", year: "numeric" }).format(new Date()));
    var ol = a.querySelector(".s-words"); ol.innerHTML = "";
    words.forEach(function (w, i) {
      var li = document.createElement("li"), n = document.createElement("span");
      n.textContent = i + 1; li.appendChild(n); li.appendChild(document.createTextNode(w)); ol.appendChild(li);
    });
  }
  function clear() { var a = document.getElementById("sheet-page"); if (a) a.remove(); }
  /* panel(host, t, onClose): the sheet in small and its actions, in host (a card's part) */
  function panel(host, t, onClose) {
    var a = document.getElementById("sheet-page");
    host.innerHTML = '<div class="r-sheet-panel"><div class="r-sheet-thumb" aria-hidden="true"></div><div class="r-sheet-side">' +
      '<p class="dn-lead">' + esc(t("p.s")) + '</p><p class="dn-lead r-sheet-note" hidden></p>' +
      '<div class="dn-actions" data-g="acts"><button type="button" class="dn-btn dn-main" data-do="sheet_print">' + esc(t("p.print")) + '</button><button type="button" class="dn-btn dn-quiet" data-do="sheet_pdf">' + esc(t("p.pdf")) + '</button><button type="button" class="dn-btn dn-quiet" data-do="close">' + esc(t("p.close")) + "</button></div>" +
      '<div class="dn-actions" data-g="cloud" hidden><button type="button" class="dn-btn dn-main" data-do="sheet_pdf">' + esc(t("p.other")) + '</button><button type="button" class="dn-btn dn-quiet" data-do="sheet_pdf_anyway">' + esc(t("p.anyway")) + "</button></div>" +
      '<div class="dn-actions" data-g="saved" hidden><button type="button" class="dn-btn dn-quiet" data-do="sheet_show">' + esc(t("p.show")) + '</button><button type="button" class="dn-btn dn-quiet" data-do="close">' + esc(t("p.close")) + "</button></div>" +
      "</div></div>";
    if (a) { var c = a.cloneNode(true); c.removeAttribute("id"); host.querySelector(".r-sheet-thumb").appendChild(c); }
    var note = host.querySelector(".r-sheet-note");
    function show(g) { host.querySelectorAll("[data-g]").forEach(function (x) { x.hidden = x.getAttribute("data-g") !== g; }); }
    host.querySelectorAll("[data-do]").forEach(function (b) {
      b.addEventListener("click", function () {
        var what = b.getAttribute("data-do");
        if (what === "close") { onClose(); return; }
        if (what === "sheet_show") { DNE.sheet("sheet_show"); return; }
        b.setAttribute("aria-busy", "true");
        DNE.sheet(what, { title: t("p.title") }).then(function (m) {
          b.removeAttribute("aria-busy"); note.hidden = true; show("acts");
          if (m.cancelled) return;
          if (m.cloud) { var os = window.DNE && DNE.os ? DNE.os() : ""; note.textContent = t(os === "macos" ? "p.cloud.mac" : os === "linux" ? "p.cloud.linux" : "p.cloud"); note.hidden = false; show("cloud"); return; }   /* 143.8: the service named by the system */
          if (!m.ok) { note.textContent = t("p.fail"); note.hidden = false; return; }
          if (m["do"] === "pdf") { note.innerHTML = esc(t("p.saved")).replace("{name}", "<bdi>" + esc(m.name || "") + "</bdi>"); note.hidden = false; show("saved"); }
        });
      });
    });
  }
  window.DNSheet = { fill: fill, clear: clear, panel: panel };
})();
