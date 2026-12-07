/* The window's own buttons and bar on Windows (docs/program-spec.md 27): the page asks the frame to minimize,
   maximize, restore or close; the frame says when the window is maximized or not active. */
(function () {
  "use strict";
  var wv = window.chrome && window.chrome.webview;
  var root = document.documentElement, max = false;
  function tell(m) { if (wv) wv.postMessage(m); }
  function sync() {
    var b = document.getElementById("w-max"), icon = b.querySelector("dn-icon");
    icon.setAttribute("name", max ? "win-restore" : "win-max");
    var key = max ? "w.restore" : "w.max";
    b.setAttribute("data-ta", key);
    if (window.DNWords) { b.setAttribute("aria-label", DNWords(key)); b.title = DNWords(key); }
  }
  /* the top strip the frame keeps for resizing wears the bar's colour */
  function barColour() { tell({ shell: "bar", color: getComputedStyle(document.getElementById("bar")).backgroundColor }); }
  document.getElementById("w-min").addEventListener("click", function () { tell({ shell: "window", do: "minimize" }); });
  document.getElementById("w-max").addEventListener("click", function () { tell({ shell: "window", do: max ? "restore" : "maximize" }); });
  document.getElementById("w-close").addEventListener("click", function () { tell({ shell: "window", do: "close" }); });
  /* section 33: where our maximize button is, so the frame lays Windows' own maximize there (snap layouts) */
  var maxb = document.getElementById("w-max"), lastR = "";
  function buttons() {
    var r = maxb.getBoundingClientRect(), shown = !maxb.hidden && r.width > 0 && r.height > 0;
    var v = shown ? [r.left, r.top, r.width, r.height] : null, k = JSON.stringify(v);
    if (k === lastR) return;
    lastR = k;
    tell({ shell: "buttons", max: v });
  }
  if (window.ResizeObserver) new ResizeObserver(buttons).observe(document.getElementById("bar"));
  new MutationObserver(buttons).observe(root, { attributes: true, attributeFilter: ["dir", "lang"] });
  new MutationObserver(buttons).observe(maxb, { attributes: true, attributeFilter: ["hidden"] });
  window.addEventListener("resize", buttons);
  /* section 75: WebKitGTK has no app-region, so the frame on Linux is told where the bar is and what in it is not
     for dragging; Windows' frame ignores this message. NODRAG is the CSS's own no-drag list (frame.css .f-win,
     main.css .m-menu-btn, firstrun.css dn-chain: the Linux suite checks the two agree) and the bar's controls. */
  var bar = document.getElementById("bar"), lastRg = "", rgDue = false, seen = [];
  var NODRAG = ".f-win, .m-menu-btn, dn-chain, button, a[href], input, select, textarea, [tabindex], [role=button], [contenteditable]";
  function box(r) { return [r.left, r.top, r.width, r.height]; }
  function regions() {
    rgDue = false;
    var drag = [], nodrag = [], r = bar.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) {
      drag.push(box(r));
      bar.querySelectorAll(NODRAG).forEach(function (el) {
        var up = el.parentElement && el.parentElement.closest(NODRAG);
        if (up && bar.contains(up)) return;                  /* only the outermost: its rectangle holds the rest */
        var q = el.getBoundingClientRect();
        if (q.width > 0 && q.height > 0 && nodrag.length < 32) nodrag.push(box(q));
        if (window.ResizeObserver && seen.indexOf(el) < 0) { seen.push(el); rgSize.observe(el); }
      });
    }
    var k = JSON.stringify([drag, nodrag]);
    if (k === lastRg) return;
    lastRg = k;
    tell({ shell: "regions", drag: drag, nodrag: nodrag });
  }
  function regionsSoon() { if (!rgDue) { rgDue = true; requestAnimationFrame(regions); } }
  /* section 77: on the Mac the system's own three lights stay in the bar (at the right in Arabic); the page's own three
     buttons are hidden and the bar keeps the lights' room. lights: [x, y, w, h] in CSS pixels, or null in full screen. */
  var padEl = null, padSide = "";
  function platform(m) {
    var mac = m.os === "macos", L = mac && Array.isArray(m.lights) && m.lights.length === 4 ? m.lights : null;
    root.classList.toggle("f-mac", mac);
    var nav = bar.querySelector(".f-win");
    if (nav) nav.hidden = mac;
    if (padEl) { padEl.style[padSide] = ""; padEl = null; }
    if (L) {
      var left = L[0] + L[2] / 2 < innerWidth / 2;                    /* the lights' side, as the frame put them */
      var edge = Math.ceil(left ? L[0] + L[2] : innerWidth - L[0]);  /* their far edge from that side */
      var start = (root.dir === "rtl") === !left;                    /* that side is the bar's start */
      padEl = (start && bar.querySelector(".m-brand")) || bar;       /* the main page: the room is inside the list's column */
      padSide = left ? "paddingLeft" : "paddingRight";
      padEl.style[padSide] = "calc(" + edge + "px + var(--sp-3))";
    }
    buttons();
    regionsSoon();
  }
  var rgSize = window.ResizeObserver ? new ResizeObserver(regionsSoon) : null;
  if (rgSize) rgSize.observe(bar);
  new MutationObserver(regionsSoon).observe(root, { attributes: true, attributeFilter: ["dir", "lang"] });
  new MutationObserver(regionsSoon).observe(bar, { attributes: true, childList: true, subtree: true, attributeFilter: ["hidden", "class", "style"] });
  window.addEventListener("resize", regionsSoon);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(regionsSoon);
  if (wv) wv.addEventListener("message", function (e) {
    var m = e.data;
    if (m && m.shell === "maxbtn") { maxb.classList.toggle("is-hover", !!m.hover); maxb.classList.toggle("is-press", !!m.press); return; }
    if (m && m.shell === "platform") { platform(m); return; }   /* section 77: the Mac's lights (Windows' and Linux's carry only their os, section 130: nothing changes) */
    if (!m || m.shell !== "window") return;
    max = !!m.maximized;
    root.classList.toggle("f-max", max);
    root.classList.toggle("f-inactive", !m.active);
    sync();
  });
  new MutationObserver(barColour).observe(root, { attributes: true, attributeFilter: ["data-theme"] });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", barColour);
  window.matchMedia("(forced-colors: active)").addEventListener("change", barColour);   /* a contrast theme turned on or off (9h) */
  window.DNFrame = { sync: sync, barColour: barColour, regions: regions };
  barColour();
  buttons();
  regions();
})();
