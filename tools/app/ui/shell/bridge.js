/* The page's side of the frame's bridge (docs/program-spec.md 27). The page never holds the token: it sends
   {"id","op","a"} to the frame, which owns the one channel to the engine. Replies and events come back as the engine
   sent them; the frame's own word is {"shell":"engine","state":"up"|"down"|"update"}. */
(function () {
  "use strict";
  var wv = window.chrome && window.chrome.webview;
  /* Linux (docs/program-spec.md 75): WebKitGTK's frame takes JSON text on its handler "dn" and gives each of its
     lines to __dnFrame as text. The same object WebView2 gives is made from them, so every page goes on reading
     window.chrome.webview as it does on Windows; there chrome.webview exists and this is never taken. */
  var wk = !wv && window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.dn;
  if (wk) {
    var et = new EventTarget();
    wv = {
      postMessage: function (m) { wk.postMessage(JSON.stringify(m)); },
      addEventListener: et.addEventListener.bind(et),
      removeEventListener: et.removeEventListener.bind(et)
    };
    Object.defineProperty(window, "__dnFrame", { value: function (text) {
      var m;
      try { m = JSON.parse(text); } catch (x) { return; }          /* not JSON: dropped, as PostWebMessageAsJson's */
      et.dispatchEvent(new MessageEvent("message", { data: m }));
    } });
    window.chrome = window.chrome || {};
    window.chrome.webview = wv;
  }
  var next = 1, waits = {}, subs = {}, enginefns = [], state = "down", copywaits = [], wipefns = [], sheetwaits = [];
  var syslinks = [];   /* section 83: the system's own pages this frame can open (Windows: its Settings); none until it says */
  var sysos = "";      /* section 130: the frame's system ("windows", "linux", "macos"); "" until a frame says it */
  var linkfns = [], linkheld = null;   /* section 137: a friend's link the frame was handed; kept until this page's handler asks, in memory alone */
  function call(op, a) {
    return new Promise(function (resolve) {
      if (!wv) { resolve({ ok: false, err: { code: "not_ready", key: "err.f01" } }); return; }
      var id = next++;
      waits[id] = resolve;
      wv.postMessage({ id: id, op: op, a: a || {} });
    });
  }
  /* a watch: the request's id names its events (4.2's sub); a, its arguments (ask.send's question: section 53); the
     reply carries `sub`, the id an unwatch names */
  function watch(op, onEvent, a) {
    var id = next++;
    subs[id] = onEvent;
    return new Promise(function (resolve) {
      if (!wv) { delete subs[id]; resolve({ ok: false, err: { code: "not_ready", key: "err.f01" }, sub: id }); return; }
      waits[id] = function (m) { m.sub = id; if (!m.ok) delete subs[id]; resolve(m); };
      wv.postMessage({ id: id, op: op, a: a || {} });
    });
  }
  /* here: the request's own events end on this side only (an ask.send's, which the engine sends to its sender alone) */
  function unwatch(id, here) { if (!subs[id]) return; delete subs[id]; if (!here) call("unwatch", { sub: id }); }
  if (wv) wv.addEventListener("message", function (e) {
    var m = e.data;
    if (!m || typeof m !== "object") return;
    if (m.shell === "engine") {
      if (m.state !== state) { state = m.state; if (state !== "up") subs = {}; enginefns.forEach(function (f) { f(state); }); }
      return;
    }
    if (m.shell === "copied") {                  /* section 31: the frame's answer to a copy, or its wipe */
      if (m.wiped !== undefined) { wipefns.forEach(function (f) { f(m.wiped); }); return; }
      var cw = copywaits.shift(); if (cw) cw(m);
      return;
    }
    if (m.shell === "sheet") { var sw = sheetwaits.shift(); if (sw) sw(m); return; }   /* section 32 */
    if (m.shell === "links") { syslinks = Array.isArray(m.system) ? m.system.filter(function (x) { return typeof x === "string"; }) : []; return; }   /* section 83 */
    if (m.shell === "platform") { if (["windows", "linux", "macos"].indexOf(m.os) >= 0) sysos = m.os; return; }   /* section 130 (frame.js keeps its own handler) */
    if (m.shell === "link") {                    /* section 137.4: nine digits or the fact of a link that is not whole, never an address (LK-I4); answered, so the frame forgets it */
      /* section 159 (LK-I19): the answer names the number the frame gave this link, so that an answer for a link the
         frame has replaced meanwhile never makes it forget the newer one; a frame from before round P149 gives no
         number and gets the plain answer */
      wv.postMessage(typeof m.n === "number" ? { shell: "link_taken", n: m.n } : { shell: "link_taken" });
      if (m.kind === "credits") {                /* section 142.4 (AL-I3): forty lower-case hexadecimal characters, checked again here, or the fact of one that is not whole */
        var lc = { kind: "credits", to: m.bad !== true && typeof m.to === "string" && /^[0-9a-f]{40}$/.test(m.to) ? m.to : null };
        if (linkfns.length) linkfns.forEach(function (f) { f(lc); }); else linkheld = lc;
        return;
      }
      if (m.kind !== "friend") return;
      var l = { kind: "friend", code: typeof m.code === "string" && /^[0-9]{9}$/.test(m.code) ? m.code : null };
      /* section 140.5 (LK-I11): or an invite's 121 characters, checked again here; kept in memory alone and never drawn (LK-I12) */
      if (!l.code && typeof m.invite === "string" && /^k[a-z2-7]{120}$/.test(m.invite)) l.invite = m.invite;
      if (linkfns.length) linkfns.forEach(function (f) { f(l); }); else linkheld = l;
      return;
    }
    if (m.ev) { var f = subs[m.sub]; if (f) f(m.ev, m.d); return; }
    if (m.re !== undefined && waits[m.re]) { var w = waits[m.re]; delete waits[m.re]; w(m); }
  });
  window.DNE = {
    call: call,
    watch: watch,
    unwatch: unwatch,
    onEngine: function (f) { enginefns.push(f); f(state); },
    startEngine: function () { if (wv) wv.postMessage({ shell: "start_engine" }); },
    theme: function (dark) { if (wv) wv.postMessage({ shell: "theme", dark: !!dark }); },
    size: function (w, h) { if (wv) wv.postMessage({ shell: "size", w: w, h: h }); },
    /* a secret to the clipboard through the frame (section 31): marked out of the history and the cloud, wiped later */
    copySecret: function (text) {
      return new Promise(function (resolve) {
        if (!wv) { resolve({ ok: false }); return; }
        var done = false, fin = function (m) { if (!done) { done = true; resolve(m); } };
        copywaits.push(fin);
        wv.postMessage({ shell: "copy_secret", text: text });
        setTimeout(function () { var i = copywaits.indexOf(fin); if (i >= 0) copywaits.splice(i, 1); fin({ ok: false }); }, 2000);
      });
    },
    clearSecret: function () { if (wv) wv.postMessage({ shell: "clear_secret" }); },
    /* section 44: one of the frame's fixed links (never an address from the page), and the support address copied */
    open: function (what) { if (wv) wv.postMessage({ shell: "open", what: what, ar: document.documentElement.lang === "ar" }); },
    copyAddress: function () { if (wv) wv.postMessage({ shell: "copy_address" }); },
    /* section 83: true only when the frame said it can open that page of the system (a button that does nothing is never shown) */
    systemLink: function (what) { return syslinks.indexOf(what) >= 0; },
    /* section 130: the system the frame said, or "" (never guessed from the page) */
    os: function () { return sysos; },
    onWiped: function (f) { wipefns.push(f); },
    /* section 137: f({kind: "friend", code: "NNNNNNNNN" | null}) at each friend's link the frame was handed; one that came before f is given at once.
       section 142: or f({kind: "credits", to: "<40 characters>" | null}) for an owner's address link */
    onLink: function (f) { linkfns.push(f); if (linkheld) { var l = linkheld; linkheld = null; f(l); } },
    /* the recovery sheet (section 32): "sheet_print", "sheet_pdf", "sheet_pdf_anyway", "sheet_show"; the frame answers once */
    sheet: function (what, extra) {
      return new Promise(function (resolve) {
        if (!wv) { resolve({ ok: false }); return; }
        var m = { shell: what };
        Object.keys(extra || {}).forEach(function (k) { m[k] = extra[k]; });
        sheetwaits.push(resolve);
        wv.postMessage(m);
      });
    },
    get state() { return state; }
  };
  if (wv) wv.postMessage({ shell: "hello_state" });
})();
