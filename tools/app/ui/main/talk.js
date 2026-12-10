/* The conversation in the main window (docs/program-spec.md 53; design spec 9b): the list's rows and "New
   conversation", the conversation, the input with its three menus, the column "This conversation". On the engine's
   ops of section 52's part 3: conv.*, ask.quote, ask.send, ask.stop, ask.watch. What an answer shows once it has ended
   is its record's text (CW-I1); counts only, never a member's name or address (CW-I2); every send carries a quote
   (CW-I3). */
(function () {
  "use strict";
  function t(k) { return window.DNWords ? window.DNWords(k) : k; }
  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  var ENDS = ["DONE", "STOPPED", "CUT", "FAILED"];
  var S = {
    engine: "down", shown: false, convs: [], noOwner: false, moving: false,
    cur: null, recs: [], title: "",
    live: null,          /* the answer coming now: {answer, turn, turnText, text, open, state, chain, wps, reason, code} */
    last: null,          /* the newest answer's state once ended (its line under it) */
    models: [], model: null, reach: "mine", why: null, used: 0, limit: 0, members: [],
    pending: null, watchSub: 0, liveSub: 0, sending: false, stand: true, poll: 0,
    choice: {},          /* section 55: at each fork (its parent: an answer's id, "" the root), the turn the path follows */
    editing: null, copied: null, atts: [], showSent: null,   /* section 62 */
    projects: [], openProject: null   /* section 65: the projects, and the one whose page shows (no conversation open) */
  };

  /* ---- what the engine holds: the members (their layers, for the chain) and the models one can ask */
  function loadMembers() {
    return DNE.call("state.get").then(function (m) {
      if (!m.ok) return;
      S.check = m.r.check || null;   /* 97.4: while the install check holds, asking is off with F12's or F42's words */
      S.members = (m.r.children || []).filter(function (c) { return c.member && c.member.model_id; }).map(function (c) { return c.member; });
    });
  }
  function loadModels() {
    return Promise.all([DNE.call("model.list"), loadMembers()]).then(function (r) {
      var list = [], seen = {};
      if (r[0].ok) (r[0].r || []).forEach(function (x) { if (!seen[x.id]) { seen[x.id] = 1; list.push({ id: x.id, name: x.name, advised: !!(x.advised && x.advised.length), ask_mb: x.ask_mb, can_ask: x.can_ask !== false, ask_gb: x.ask_gb, net: x.net || null, net_last: x.net_last || 0 }); } });   /* net: section 160 (P149) */
      S.members.forEach(function (x) { if (!seen[x.model_id]) { seen[x.model_id] = 1; list.push({ id: x.model_id, name: x.model }); } });
      S.models = list;
      if (!S.model || !seen[S.model]) {
        var held = S.members.length ? S.members[0].model_id : null;
        S.model = held || (list[0] && list[0].id) || null;
      }
    });
  }
  function modelName(id) { var m = S.models.filter(function (x) { return x.id === id; })[0]; return m ? m.name : id ? id.slice(0, 8) : t("tk.nomodel"); }
  function layersHere() {   /* the layers this computer's members of the model hold (the head's own are not counted) */
    var n = 0;
    S.members.forEach(function (x) { if (x.model_id === S.model) n += (x.last - x.first + 1); });
    return n;
  }

  /* ---- the list */
  function loadList() {
    return Promise.all([DNE.call("conv.list"), DNE.call("project.list")]).then(function (r) {
      var m = r[0];
      S.noOwner = !m.ok && m.err && m.err.code === "not_ready";
      S.moving = movingErr(m);
      if (S.moving) watchMoving();
      S.convs = m.ok ? m.r.convs : [];
      S.projects = r[1].ok ? r[1].r.projects : [];   /* section 65 */
      rows();
      if (S.openProject && !S.cur && S.shown) render();
    });
  }
  /* section 96 (P86): while a join instead moves this computer's conversations (keys\left), every conversation op
     answers not_ready "moving" (96.5); the place says pr.moving with its count, id.get's as the pairing reads it, and
     reads the list again when the move has ended (96.7) */
  function movingErr(m) { return !!(m && !m.ok && m.err && m.err.code === "not_ready" && m.err.d && m.err.d.why === "moving"); }
  function watchMoving() { if (window.DNPair && DNPair.moving) DNPair.moving(true); }   /* the count: id.get read again */
  function onMoving(mv) {
    var was = S.moving || S.why === "moving";
    if (mv) {
      if (!S.moving) {   /* the move began: the list and an open conversation are no longer readable until it ends */
        S.moving = true; S.convs = []; S.projects = [];
        if (S.cur && !(S.live && S.live.open)) { if (S.watchSub) { DNE.unwatch(S.watchSub); S.watchSub = 0; } S.cur = null; S.recs = []; S.title = ""; S.last = null; S.openProject = null; if (window.DNMain) DNMain.title(); }
        rows();
      }
      if (S.shown && !S.cur) render();
      return;
    }
    S.moving = false;
    if (S.why === "moving") S.why = null;
    if (was) { loadList(); if (S.shown) { render(); quote(); } }
  }
  function projectOf(id) { return S.projects.filter(function (x) { return x.id === id; })[0] || null; }
  function convProject(c) { return c && c.project && projectOf(c.project) ? c.project : ""; }
  function rows() {
    var host = document.querySelector(".m-rows");
    if (!host) return;
    if (host.querySelector(".t-rename")) { S.rowsLater = true; return; }   /* section 65: a name being written keeps its field; drawn at its end */
    S.rowsLater = false;
    host.innerHTML = "";
    var d = new Date(); d.setHours(0, 0, 0, 0);
    var day = d.getTime(), groups = [["tk.pinned", []], ["tk.today", []], ["tk.earlier", []]];   /* section 61: the pinned first */
    S.convs.forEach(function (c) { if (c.pinned) groups[0][1].push(c); else if (!convProject(c)) groups[c.time >= day ? 1 : 2][1].push(c); });   /* 65: a project's own live in it */
    var curPj = S.openProject || convProject(S.convs.filter(function (c) { return c.conv === S.cur; })[0]);
    var pjGroup = function () {   /* section 65: the projects, each one's conversations under it while it is the open one */
      var hg = el("div", "dn-group", t("tk.pj.all")); hg.setAttribute("data-g", "projects"); host.appendChild(hg);
      S.projects.forEach(function (pj) {
        var line = el("div", "t-row" + (pj.id === curPj ? " is-cur" : ""));
        var b = el("button", "dn-row"); b.type = "button";
        var ic = document.createElement("dn-icon"); ic.setAttribute("name", "folder"); ic.className = "t-pjicon"; b.appendChild(ic);
        b.appendChild(el("span", "", pj.name)).dir = "auto";
        if (pj.convs) b.appendChild(el("span", "t-count", String(pj.convs)));   /* an empty project shows no 0 */
        if (pj.id === S.openProject && !S.cur && S.shown) b.setAttribute("aria-current", "true");
        b.addEventListener("click", function () { openProject(pj.id); });
        var more = el("button", "t-more"); more.type = "button"; more.setAttribute("aria-haspopup", "menu"); more.setAttribute("aria-expanded", "false");
        more.setAttribute("aria-label", t("tk.more").replace("{t}", pj.name)); more.title = t("tk.moret");
        more.appendChild(document.createElement("dn-icon")).setAttribute("name", "more");
        more.addEventListener("click", function (e) { e.stopPropagation(); projectMenu(more, pj, line); });
        b.addEventListener("contextmenu", function (e) { e.preventDefault(); projectMenu(more, pj, line); });
        line.appendChild(b); line.appendChild(more); host.appendChild(line);
        if (pj.id === curPj) S.convs.filter(function (c) { return c.project === pj.id && !c.pinned; }).forEach(function (c) { host.appendChild(convRow(c, true)); });
      });
      var nb = el("button", "t-newpj"); nb.type = "button";
      nb.appendChild(document.createElement("dn-icon")).setAttribute("name", "plus"); nb.appendChild(el("span", "", t("tk.pj.new")));
      nb.addEventListener("click", newProject);
      host.appendChild(nb);
    };
    groups.forEach(function (g, gi) {
      if (gi === 1) pjGroup();
      if (!g[1].length) return;
      host.appendChild(el("div", "dn-group", t(g[0])));
      g[1].forEach(function (c) { host.appendChild(convRow(c, false)); });
    });
    if (!groups[1][1].length && !groups[2][1].length && !host.querySelector(".t-newpj")) pjGroup();
  }
  function convRow(c, sub) {   /* a conversation's line in the list (section 61), under its project when sub (65) */
    {
      {
        var line = el("div", "t-row");
        var b = el("button", "dn-row");
        b.type = "button";
        if (c.pinned) { var pi = document.createElement("dn-icon"); pi.setAttribute("name", "pin"); pi.className = "t-pinned"; b.appendChild(pi); }
        b.appendChild(el("span", "", c.title || t("tk.new")));
        if (c.conv === S.cur && S.shown) { b.setAttribute("aria-current", "true"); line.classList.add("is-cur"); }
        b.addEventListener("click", function () { open(c.conv); });
        b.addEventListener("contextmenu", function (e) { e.preventDefault(); convMenu(more, c, line); });
        b.addEventListener("keydown", function (e) { if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) { e.preventDefault(); convMenu(more, c, line); } });
        var more = el("button", "t-more");
        more.type = "button"; more.setAttribute("aria-haspopup", "menu"); more.setAttribute("aria-expanded", "false");
        more.setAttribute("aria-label", t("tk.more").replace("{t}", c.title || t("tk.new"))); more.title = t("tk.moret");
        more.appendChild(document.createElement("dn-icon")).setAttribute("name", "more");
        more.addEventListener("click", function (e) { e.stopPropagation(); convMenu(more, c, line); });
        line.appendChild(b); line.appendChild(more);
        if (sub) line.classList.add("t-sub");
        return line;
      }
    }
  }

  /* ---- a conversation's own actions (section 61): rename, pin, export, delete with an undo */
  function convMenu(more, c, line) {
    pop(more, c.title || t("tk.new"), [
      { name: t("tk.c.rename"), go: function () { renameRow(c, line); } },
      { name: t(c.pinned ? "tk.c.unpin" : "tk.c.pin"), go: function () { DNE.call("conv.pin", { conv: c.conv, on: !c.pinned }).then(loadList); } },
      { name: t("tk.c.md"), line: t("tk.c.mdl"), go: function () { exportConv(c, "md"); } },
      { name: t("tk.c.json"), line: t("tk.c.jsonl"), go: function () { exportConv(c, "json"); } },
      { name: t("tk.pj.move"), line: t("tk.pj.movel"), go: function () { moveMenu(more, c); } },
      { name: t("tk.c.del"), line: t("tk.c.dell"), go: function () { deleteConv(c); } }
    ], true);
  }
  /* ---- projects (section 65, PJ-E4) */
  function moveMenu(more, c) {
    var cur = convProject(c);
    pop(more, t("tk.pj.move"), [{ name: t("tk.pj.none"), on: !cur, go: function () { moveTo(c, ""); } }].concat(S.projects.map(function (pj) {
      return { name: pj.name, on: cur === pj.id, go: function () { moveTo(c, pj.id); } };
    })), true);
  }
  function moveTo(c, pid) { DNE.call("conv.move", { conv: c.conv, project: pid }).then(function () { loadList().then(side); }); }
  function projectMenu(more, pj, line) {
    pop(more, pj.name, [
      { name: t("tk.c.rename"), go: function () { renameProject(pj, line); } },
      { name: t("tk.pj.del"), line: t("tk.pj.dell"), go: function () {
        DNE.call("project.delete", { id: pj.id }).then(function () { if (S.openProject === pj.id) { S.openProject = null; fresh(); } loadList(); note(t("tk.pj.gone")); });
      } }
    ], true);
  }
  function renameProject(pj, line) {
    var b = line.querySelector(".dn-row");
    var f = el("input", "t-rename"); f.type = "text"; f.value = pj.name; f.maxLength = 80; f.setAttribute("aria-label", t("tk.c.rename"));
    line.replaceChild(f, b); f.focus(); f.select();
    var done = false;
    function end(save) {
      if (done) return; done = true;
      var v = f.value.trim();
      f.remove();
      if (save && v && v !== pj.name) DNE.call("project.set", { id: pj.id, name: v }).then(function () { loadList().then(function () { if (window.DNMain) DNMain.title(); render(); }); }); else rows();
    }
    f.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); end(true); } if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); end(false); } });
    f.addEventListener("blur", function () { end(true); });
  }
  function newProject() {
    DNE.call("project.new", { name: t("tk.pj.newname") }).then(function (m) {
      if (!m.ok) { note(t("tk.c.notdone")); return; }
      loadList().then(function () { return openProject(m.r.id); }).then(function () {
        var line = [].slice.call(document.querySelectorAll(".m-rows .t-row")).filter(function (l) { return l.querySelector(".t-pjicon") && l.classList.contains("is-cur"); })[0];
        var pj = projectOf(m.r.id);
        if (line && pj) renameProject(pj, line);
      });
    });
  }
  function openProject(id) {
    if (S.watchSub) { DNE.unwatch(S.watchSub); S.watchSub = 0; }
    S.cur = null; S.recs = []; S.title = ""; S.live = null; S.last = null; S.pending = null; S.choice = {}; S.editing = null; S.used = 0; S.limit = 0;
    S.openProject = id;
    if (window.DNMain) { DNMain.go("talk"); DNMain.title(); }
    render();
    return quote();
  }
  function projectView(col) {   /* its name, its instructions (saved on leaving the field), its conversations; the input starts one in it */
    var pj = projectOf(S.openProject); if (!pj) { emptyView(col); return; }
    var v = el("div", "t-pj");
    var h = el("h1", ""); var ic = document.createElement("dn-icon"); ic.setAttribute("name", "folder"); h.appendChild(ic); h.appendChild(el("span", "", pj.name)).dir = "auto"; v.appendChild(h);
    v.appendChild(el("label", "t-k", t("tk.pj.instr"))).setAttribute("for", "t-pjin");
    var ta = el("textarea", ""); ta.id = "t-pjin"; ta.dir = "auto"; ta.value = pj.instructions || ""; ta.placeholder = t("tk.pj.instrph"); ta.maxLength = 8192;
    var count = el("small", "");
    var size = function () { var n = new TextEncoder().encode(ta.value).length; count.textContent = t("tk.pj.bytes").replace("{n}", n.toLocaleString()); return n; };
    ta.addEventListener("input", size);
    ta.addEventListener("blur", function () {
      if (ta.value === (pj.instructions || "") || size() > 8192) return;
      DNE.call("project.set", { id: pj.id, instructions: ta.value }).then(function (m) { if (m.ok) { pj.instructions = ta.value; note(t("tk.pj.saved")); } else note(t("tk.c.notdone")); });
    });
    v.appendChild(ta); size(); v.appendChild(count);
    var convs = S.convs.filter(function (c) { return c.project === pj.id; });
    v.appendChild(el("div", "t-k", t("tk.pj.convs").replace("{n}", String(convs.length))));
    var list = el("div", "t-pjconvs");
    if (!convs.length) list.appendChild(el("small", "", t("tk.pj.empty")));
    convs.forEach(function (c) { list.appendChild(convRow(c, false)); });
    v.appendChild(list);
    col.appendChild(v);
  }
  function renameRow(c, line) {
    var b = line.querySelector(".dn-row"), old = c.title || "";
    var f = el("input", "t-rename"); f.type = "text"; f.value = old; f.maxLength = 120; f.setAttribute("aria-label", t("tk.c.rename"));
    line.replaceChild(f, b); f.focus(); f.select();
    var done = false;
    function end(save) {
      if (done) return; done = true;
      var v = f.value.trim();
      f.remove();   /* the field goes first, so the list can be drawn again */
      if (save && v && v !== old) {
        DNE.call("conv.rename", { conv: c.conv, title: v }).then(function () {
          if (S.cur === c.conv) { S.title = v; if (window.DNMain) DNMain.title(); }
          loadList();
        });
      } else rows();
    }
    f.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); end(true); }
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); end(false); }
    });
    f.addEventListener("blur", function () { end(true); });
  }
  function note(text, undo) {
    var n = $("t-note"); if (!n) return;
    clearTimeout(S.noteTimer);
    n.innerHTML = "";
    n.appendChild(el("span", "", text));
    if (undo) { var u = el("button", "dn-btn dn-second dn-small", t("tk.c.undo")); u.type = "button"; u.addEventListener("click", function () { n.hidden = true; undo(); }); n.appendChild(u); }
    n.hidden = false;
    S.noteTimer = setTimeout(function () { n.hidden = true; }, 10000);
  }
  function deleteConv(c) {
    var wasOpen = S.cur === c.conv;
    DNE.call("conv.delete", { conv: c.conv }).then(function (m) {
      if (!m.ok) { note(t("tk.c.notdone")); return; }
      if (wasOpen) fresh();
      loadList();
      note(t("tk.c.binned"), function () {
        DNE.call("conv.restore", { conv: c.conv }).then(function () { loadList().then(function () { if (wasOpen) open(c.conv); }); });
      });
    });
  }
  var saveWait = null;
  function askSave(name) {
    var wv = window.chrome && window.chrome.webview;
    return new Promise(function (resolve) { if (!wv) { resolve({}); return; } saveWait = resolve; wv.postMessage({ shell: "save_as", name: name, title: t("tk.c.savet") }); });
  }
  if (window.chrome && window.chrome.webview) window.chrome.webview.addEventListener("message", function (e) {
    var m = e.data; if (m && m.shell === "save_as" && saveWait) { var w = saveWait; saveWait = null; w(m); }
  });
  function fileName(title, ext) {   /* the characters Windows refuses in a name made "-"; never empty */
    var n = (title || t("tk.new")).replace(/[<>:"\\\/|?*\u0000-\u001f]/g, "-").replace(/[. ]+$/, "").slice(0, 80);
    return (n || "DeepNile") + "." + ext;
  }
  function exportConv(c, fmt) {
    askSave(fileName(c.title, fmt)).then(function (r) {
      if (!r || !r.path) return;   /* closed by the owner: nothing */
      DNE.call("conv.export", { conv: c.conv, format: fmt, path: r.path }).then(function (m) {
        if (m.ok) note(t("tk.c.saved"));
        else note(t(m.err && m.err.d && m.err.d.why === "exists" ? "tk.c.exists" : "tk.c.notsaved"));
      });
    });
  }

  /* ---- a conversation: 13's tree walked from the root, the chosen turn at each fork (section 55; the newest by default),
     each turn's newest answer, a replacing record's text in its place (AS-E4). LIVE at a fork: a question being asked
     there (the walk stops; the answer coming is drawn after it) */
  var LIVE = "\u0000live";
  function pathOf() {
    var kids = {}, ans = {}, repl = {};
    S.recs.forEach(function (r) {
      if (r.t === "answer" && r.replaces) { if (!repl[r.replaces] || r.time >= repl[r.replaces].time) repl[r.replaces] = r; return; }
      if (r.t === "turn") (kids[r.parent || ""] = kids[r.parent || ""] || []).push(r);
      else if (r.t === "answer") (ans[r.parent] = ans[r.parent] || []).push(r);
    });
    function byTime(a, b) { return a.time - b.time || (a.id < b.id ? -1 : 1); }
    var out = [], at = "", guard = 0;
    while (guard++ < 100000) {
      if (S.choice[at] === LIVE) break;
      var ks = (kids[at] || []).sort(byTime);
      if (!ks.length) break;
      var pick = ks.filter(function (k) { return k.id === S.choice[at]; })[0] || ks[ks.length - 1];
      var as = (ans[pick.id] || []).sort(byTime), a = as.length ? as[as.length - 1] : null;
      if (a && repl[a.id]) { var rp = repl[a.id]; a = Object.assign({}, a, { text: rp.text, reason: rp.reason || a.reason, code: rp.code, why: rp.why, words: rp.words, ms: rp.ms }); }   /* AS-E4; section 64's continuation */
      out.push({ turn: pick, answer: a, siblings: ks, index: ks.indexOf(pick), parent: at });
      if (!a) break;
      at = a.id;
    }
    return out;
  }
  function lastAnswer() { var p = pathOf(), l = p[p.length - 1]; return l && l.answer ? l.answer.id : ""; }
  function sentOf(turn) {   /* what was sent (AS-E5): its text, then its attachments */
    var s = turn.text || "";
    (turn.attachments || []).forEach(function (x) { s += "\n\n" + x.name + ":\n" + x.text; });
    return s;
  }
  function paras(node, text) {   /* section 55: the answer's text read as Markdown by md.js (DOM text only: RA-I1) */
    window.DNMd.render(node, text, { copyWord: t("tk.copy"), copy: function (code, b) { copyText(code, b); } });
  }
  function copyText(text, b) {   /* RA-I2: exactly the text given (an answer's record's, a code block's own) */
    S.copied = text;
    function done(ok) { if (!b) return; b.classList.add(ok ? "is-done" : "is-fail"); b.title = t(ok ? "tk.copied" : "tk.copyfail"); setTimeout(function () { b.classList.remove("is-done", "is-fail"); b.title = t("tk.copy"); }, 1600); }
    function fallback() {
      var ta = el("textarea"); ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0"; ta.style.insetBlockStart = "0";
      document.body.appendChild(ta); ta.select(); var ok = false; try { ok = document.execCommand("copy"); } catch (e) { ok = false; } ta.remove(); return ok;
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(fallback()); });
    else done(fallback());
  }
  function iconBtn(icon, word, cls, go) {
    var b = el("button", "t-act" + (cls ? " " + cls : "")); b.type = "button"; b.title = t(word); b.setAttribute("aria-label", t(word));
    var ic = document.createElement("dn-icon"); ic.setAttribute("name", icon); b.appendChild(ic);
    b.addEventListener("click", function (e) { e.stopPropagation(); go(b); });
    return b;
  }
  function questionBlock(col, p) {   /* the bubble, then its branches' arrows and Edit (section 55) */
    var w = el("div", "t-q");
    if (S.editing === p.turn.id) {
      var box = el("div", "dn-input t-edit");
      var ta = el("textarea", "dn-input-text"); ta.value = p.turn.text || ""; ta.rows = 2; ta.setAttribute("aria-label", t("tk.edit"));
      box.appendChild(ta);
      var bar = el("div", "t-edit-bar");
      var cancel = el("button", "dn-btn dn-quiet dn-small", t("tk.cancel")); cancel.type = "button";
      cancel.addEventListener("click", function () { S.editing = null; render(); });
      var go = el("button", "dn-btn dn-main dn-small", t("tk.send")); go.type = "button";
      go.addEventListener("click", function () { var v = ta.value.replace(/\s+$/, ""); if (!v.replace(/\s/g, "")) return; S.editing = null; send(v, p.parent, p.turn.attachments || []); });
      ta.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); go.click(); } if (e.key === "Escape") { e.stopPropagation(); cancel.click(); } });
      bar.appendChild(cancel); bar.appendChild(go); box.appendChild(bar);
      w.appendChild(box); col.appendChild(w);
      setTimeout(function () { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }, 0);
      return;
    }
    w.appendChild(el("div", "dn-me t-me", p.turn.text || ""));
    if ((p.turn.attachments || []).length) w.appendChild(attChips(p.turn.attachments, null));   /* section 62: names, not their text */
    var acts = el("div", "t-qacts");
    var busy = !!(S.live && S.live.open) || S.sending;
    if (p.siblings && p.siblings.length > 1) {
      var nav = el("span", "t-branch");
      var prev = iconBtn("chevl", "tk.prev", "", function () { S.choice[p.parent] = p.siblings[p.index - 1].id; S.last = null; render(); });
      var next = iconBtn("chevr", "tk.next", "", function () { S.choice[p.parent] = p.siblings[p.index + 1].id; S.last = null; render(); });
      prev.disabled = busy || p.index === 0; next.disabled = busy || p.index === p.siblings.length - 1;
      nav.appendChild(prev); nav.appendChild(el("bdi", "t-of", (p.index + 1) + " / " + p.siblings.length)); nav.appendChild(next);
      acts.appendChild(nav);
    }
    var ed = iconBtn("edit", "tk.edit", "", function () { S.editing = p.turn.id; render(); });
    ed.disabled = busy; acts.appendChild(ed);
    var seen = iconBtn("eye", "tk.sent", "", function () { S.showSent = S.showSent === p.turn.id ? null : p.turn.id; render(); });
    seen.setAttribute("aria-expanded", S.showSent === p.turn.id ? "true" : "false"); acts.appendChild(seen);
    w.appendChild(acts);
    if (S.showSent === p.turn.id) w.appendChild(sentPanel(p.turn));
    col.appendChild(w);
  }
  function answerActs(col, p) {   /* Copy and Another answer under an ended answer (section 55) */
    var acts = el("div", "t-acts");
    acts.appendChild(iconBtn("copy", "tk.copy", "", function (b) { copyText(p.answer.text, b); }));
    var again = iconBtn("again", "tk.again", "", function () { send(p.turn.text || "", p.parent, p.turn.attachments || []); });
    again.disabled = !!(S.live && S.live.open) || S.sending || !!S.why;
    acts.appendChild(again);
    if (p.answer.reason === "stopped" || p.answer.reason === "cut") {   /* section 62 (AT-E3): a turn "Continue." after it (AT-R1 to come) */
      var cont = el("button", "dn-btn dn-second dn-small t-cont", t("tk.cont")); cont.type = "button";
      cont.disabled = again.disabled;
      cont.addEventListener("click", function () { continueAnswer(p); });
      acts.appendChild(cont);
    }
    col.appendChild(acts);
  }
  function failWords(code, why) { return t(code === "start" && why === "system" ? "tk.f.system" : code === "load" ? (why === "memory" ? "tk.f.loadmem" : "tk.f.load") : code === "start" || code === "version" ? "tk.f.start" : code === "not_available" ? "tk.f.not_available" :
    code === "lost" || code === "no_chain" ? "tk.f.lost" : code === "too_long" ? "tk.f.too_long" : "tk.f.other"); }
  function rateOf(a) { return a && a.ms > 0 ? a.words * 1000 / a.ms : 0; }
  function num(v) { return String(Math.round(v)); }
  function kindsText() { return t("tk.kc.mine1"); }   /* this stage: the chain is this computer alone (E.16 (b)) */
  function chainEl(r, running) {
    var c = document.createElement("dn-chain");
    c.setAttribute("links", "1"); c.setAttribute("r", String(r));
    var n = layersHere(); if (n) c.setAttribute("inside", String(n));
    if (running) c.setAttribute("running", "");
    return c;
  }
  function lineOf(L) {
    if (L.open) return L.state === "LOADING" ? t("tk.loading") : !L.chain ? t("tk.find") : !L.text ? t("tk.up") : t("tk.done1").replace("{s}", num(L.wps || 0));   /* section 56: its parts load first */
    if (L.reason === "failed") return failWords(L.code, L.why);
    return t("tk.done1").replace("{s}", num(L.rate || L.wps || 0));
  }
  function stateCard(L) {
    var s = el("div", "dn-status t-status");
    s.appendChild(chainEl(15, L.open && !!L.chain));
    var tx = el("div", "dn-status-text");
    tx.appendChild(el("b", "", lineOf(L)));
    tx.appendChild(el("span", "", kindsText()));
    tx.appendChild(el("span", "t-cap", t("tk.layers")));
    s.appendChild(tx);
    if (L.reason === "stopped") s.appendChild(el("span", "dn-tag", t("tk.stopped")));
    return s;
  }
  function noteLines(col, L) {
    (L.notes || []).forEach(function (k) { col.appendChild(el("div", "dn-line", t(k === "replaced" ? "tk.replaced" : k === "cut" ? "tk.cut" : k === "summary" ? "tk.sum" : "tk.relay"))); });
  }

  /* ---- what shows */
  function render() {
    if (!S.shown) return;
    var col = $("t-col"); col.innerHTML = "";
    S.liveNode = S.cardNode = null;
    var path = S.cur ? pathOf() : [];
    if (!S.cur && S.openProject && !S.live) projectView(col);   /* section 65 */
    else if (!S.cur || (!path.length && !S.live)) emptyView(col);
    else {
      var liveShown = false;
      path.forEach(function (p, i) {
        questionBlock(col, p);
        var last = i === path.length - 1;
        if (p.answer && S.live && S.live.continuing && S.live.answer === p.answer.id) { liveBlock(col); liveShown = true; }   /* section 64: it grows in its place */
        else if (p.answer) {
          var a = el("div", "dn-answer t-answer"); paras(a, p.answer.text); col.appendChild(a);
          if (p.answer.text) answerActs(col, p);
          if (p.answer.reason === "failed" && !(last && !S.live)) col.appendChild(el("div", "dn-line", failWords(p.answer.code, p.answer.why)));
          if (last && !S.live) {
            var L = S.last || {};
            noteLines(col, L);
            col.appendChild(stateCard({ open: false, reason: p.answer.reason, code: p.answer.code, rate: rateOf(p.answer) || L.wps }));
          }
        } else if (S.live && (S.live.turn === p.turn.id)) { liveBlock(col); liveShown = true; }
      });
      if (S.live && !liveShown) { var q = el("div", "t-q"); q.appendChild(el("div", "dn-me t-me", S.live.turnText || "")); if ((S.live.turnAtts || []).length) q.appendChild(attChips(S.live.turnAtts, null)); col.appendChild(q); liveBlock(col); }
    }
    side(); input(); rows(); scrollEnd();
  }
  function liveBlock(col) {
    S.liveNode = el("div", "dn-answer t-answer"); paras(S.liveNode, S.live.text); col.appendChild(S.liveNode);
    S.noteHost = el("div", "t-notes"); noteLines(S.noteHost, S.live); col.appendChild(S.noteHost);
    S.cardNode = stateCard(S.live); col.appendChild(S.cardNode);
  }
  function renderLive() {   /* the words as they come: only the answer, its notes and its card change */
    if (!S.shown || !S.live) return;
    if (!S.liveNode) { render(); return; }
    var near = nearEnd();
    paras(S.liveNode, S.live.text);
    S.noteHost.innerHTML = ""; noteLines(S.noteHost, S.live);
    var card = stateCard(S.live); S.cardNode.replaceWith(card); S.cardNode = card;
    side();
    if (near) scrollEnd();
  }
  function emptyView(col) {
    var e = el("div", "t-empty");
    var mv = (S.moving || S.why === "moving") && window.DNPair && DNPair.moving ? DNPair.moving() : null;
    if (mv) {   /* 96.7: the move's words, the disk's when it is full */
      var mp = el("p", "t-why"), mw = t("pr.moving").split("{n}");   /* its count a figure, as the card's */
      mp.appendChild(document.createTextNode(mw[0])); mp.appendChild(el("bdi", "", String(mv.left)));
      if (mw.length > 1) mp.appendChild(document.createTextNode(mw.slice(1).join(String(mv.left))));
      e.appendChild(mp);
      if (mv.disk) e.appendChild(el("p", "", t("pr.f.n.disk")));
    } else if (S.moving || S.why === "moving") {
      /* the count not read yet: nothing but the place itself until it is (DNPair's call draws it) */
    } else if (!S.why) {
      e.appendChild(chainEl(34, false));
      e.appendChild(el("h1", "", t("tk.em")));
      e.appendChild(el("p", "", t("tk.em1")));
    } else {
      var held = (S.why === "profile" || S.why === "owner") && S.check && (S.check.state === "failed" || S.check.state === "waiting") ? (S.check.state === "failed" ? "hp.f12" : "hp.f42") : null;
      e.appendChild(el("p", "t-why", t(held || (S.why === "owner" ? "tk.why.profile" : "tk.why." + S.why))));
      var go = S.why === "model" || S.why === "head" || S.why === "units" ? ["models", "mo.t"] : S.why === "profile" || held ? ["help", "hp.t"] : null;
      if (go) {
        var b = el("button", "dn-btn dn-second dn-small", t(go[1])); b.type = "button";
        b.addEventListener("click", function () { if (window.DNMain) DNMain.go(go[0]); });
        e.appendChild(b);
      }
    }
    col.appendChild(e);
  }
  function nearEnd() { var f = $("t-flow"); return f.scrollHeight - f.scrollTop - f.clientHeight < 80; }
  function scrollEnd() { var f = $("t-flow"); if (f) f.scrollTop = f.scrollHeight; }
  function side() {
    var friends = S.reach === "friends";
    $("t-reach-t").textContent = t("tk.r." + S.reach);
    $("t-reach-i").setAttribute("name", friends ? "friends" : "computer");
    $("t-model-t").textContent = S.model ? modelName(S.model) : t("tk.nomodel.s");   /* P138: the row under the box says it short; the whole name is the hover's */
    $("t-model").title = modelName(S.model);
    $("t-speed-t").textContent = t("tk.spown.s"); $("t-speed").title = t("tk.spown");
    $("t-cost").textContent = t("tk.free");
    $("t-cost").hidden = true;   /* section 62: while a question is free the column's Cost says it; the bar keeps its room for Attach (stage B's price shows here) */
    $("sd-reach").textContent = t("tk.r." + S.reach);
    $("sd-reachn").textContent = t("tk.rn." + S.reach);
    var pjc = convProject(S.convs.filter(function (c) { return c.conv === S.cur; })[0]) || S.openProject || "";   /* section 65 */
    $("sd-proj-sec").hidden = !pjc; $("sd-proj").textContent = pjc && projectOf(pjc) ? projectOf(pjc).name : "";
    $("sd-speed").textContent = t("tk.spown");
    var host = $("sd-chain"); host.innerHTML = "";
    host.appendChild(chainEl(16, !!(S.live && S.live.open && S.live.chain)));
    $("sd-kinds").textContent = kindsText();
    var path = S.cur ? pathOf() : [], lastA = path.length && path[path.length - 1].answer;
    var tps = S.live && S.live.open ? S.live.wps : rateOf(lastA);
    $("sd-tps").textContent = tps ? num(tps) : "";
    $("sd-tps").parentNode.hidden = !tps;   /* nothing measured yet: no figure */
    var lim = S.limit || 0;
    $("sd-m").style.width = lim ? Math.min(100, S.used / lim * 100) + "%" : "0%";
    $("sd-of").textContent = lim ? t("tk.of").replace("{a}", num(S.used)).replace("{b}", num(lim)) : "";
    $("sd-cost").textContent = t(friends ? "tk.free2" : "tk.free1");
    $("place-talk").setAttribute("data-stand", S.stand ? "on" : "off");
    $("t-showstand").hidden = S.stand;
  }
  function input() {
    var open = !!(S.live && S.live.open);
    var box = $("t-in");
    box.placeholder = t(open ? "tk.phwork" : "tk.ph");
    box.setAttribute("aria-label", t("tk.ph"));
    var send = $("t-send");
    send.innerHTML = open ? '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="4" y="4" width="8" height="8" rx="2" fill="currentColor"/></svg>'
      : '<svg class="t-arrow" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 8h10M9 4l4 4-4 4"/></svg>';
    send.setAttribute("aria-label", t(open ? "tk.stop" : "tk.send")); send.title = t(open ? "tk.stop" : "tk.send");
    send.disabled = !open && (!!S.why || S.sending);
    var hint = $("t-hint");   /* section 56: the first question loads the model here */
    if (hint) { hint.hidden = !(S.loads && !open && !S.why); hint.textContent = t("tk.loadhint"); }
  }

  /* ---- attachments (section 62, AT-E1): read on this computer, text alone, within the 64 KiB a question carries */
  var MAXB = 65536;
  function utf8len(s) { return new TextEncoder().encode(s).length; }
  function sentBytes(text, atts) { var n = utf8len(text || ""); atts.forEach(function (x) { n += utf8len("\n\n" + x.name + ":\n" + x.text); }); return n; }
  function attChips(list, remove) {
    var host = el("div", "t-atts");
    list.forEach(function (x, i) {
      var c = el("span", "t-att"); c.appendChild(el("span", "", x.name));
      if (x.size !== undefined) c.appendChild(el("small", "", kb(x.size)));
      if (remove) {
        var b = el("button", ""); b.type = "button"; b.setAttribute("aria-label", t("tk.at.rm").replace("{n}", x.name)); b.title = t("tk.at.rm").replace("{n}", x.name);
        b.appendChild(document.createElement("dn-icon")).setAttribute("name", "close");
        b.addEventListener("click", function () { remove(i); });
        c.appendChild(b);
      }
      host.appendChild(c);
    });
    return host;
  }
  function kb(n) { return n < 1024 ? n + " B" : (Math.round(n / 102.4) / 10) + " KB"; }
  function atts_draw() {
    var h = $("t-atts"); if (!h) return;
    h.innerHTML = "";
    if (!S.atts.length) { h.hidden = true; return; }
    h.hidden = false;
    var row = attChips(S.atts, function (i) { S.atts.splice(i, 1); atts_draw(); attWhy(""); });
    while (row.firstChild) h.appendChild(row.firstChild);
  }
  function attWhy(text) { var w = $("t-attwhy"); if (!w) return; w.textContent = text; w.hidden = !text; }
  function addFiles(files) {
    var said = [];
    var next = function (k) {
      if (k >= files.length) { atts_draw(); attWhy(said.join(" ")); return; }
      var f = files[k], name = f.name.split(/[\\/]/).pop();
      if (f.size > MAXB) { said.push(t("tk.at.big").replace("{n}", name)); next(k + 1); return; }
      f.arrayBuffer().then(function (buf) {
        var u = new Uint8Array(buf), text = null;
        if (u.indexOf(0) < 0) { try { text = new TextDecoder("utf-8", { fatal: true }).decode(u); } catch (e) { text = null; } }
        if (text === null) said.push(t("tk.at.bin").replace("{n}", name));
        else if (sentBytes($("t-in").value, S.atts.concat([{ name: name, text: text }])) > MAXB) said.push(t("tk.at.all"));
        else S.atts.push({ name: name, text: text.replace(/^\ufeff/, ""), size: u.length });
        next(k + 1);
      }, function () { said.push(t("tk.at.bin").replace("{n}", name)); next(k + 1); });
    };
    next(0);
  }
  /* "What was sent" (section 62, AT-E2): the turn's text and attachments as AS-E5 joins them, as text */
  function sentPanel(turn) {
    var box = el("div", "t-sent"), head = el("div", "t-sent-h");
    head.appendChild(el("span", "", t("tk.sent")));
    var tools = el("span", "");
    tools.appendChild(iconBtn("copy", "tk.copy", "", function (b) { copyText(sentOf(turn), b); }));
    tools.appendChild(iconBtn("close", "tk.close", "", function () { S.showSent = null; render(); }));
    head.appendChild(tools); box.appendChild(head);
    var pre = el("pre", "", sentOf(turn)); pre.setAttribute("dir", "auto"); box.appendChild(pre);
    box.appendChild(el("small", "", t("tk.sent.l").replace("{m}", modelName(turn.model || S.model)).replace("{w}", t("tk.r." + (turn.reach || "mine")))));
    return box;
  }

  /* ---- asking */
  function quote() {
    if (S.engine !== "up") return Promise.resolve();
    var a = { conv: S.cur || "", text: "x", reach: S.reach };
    if (S.model) a.model = S.model;
    return DNE.call("ask.quote", a).then(function (q) {
      if (q.ok) {
        S.why = q.r.fits ? null : q.r.why || "profile";
        S.loads = !!(q.r.fits && q.r.loads);   /* section 56: this computer loads the model at the first question */
        if (q.r.positions) { S.used = q.r.positions.used || 0; S.limit = q.r.positions.limit || 0; }
      } else { S.why = q.err && q.err.code === "not_ready" ? "owner" : "profile"; S.loads = false; }
      clearTimeout(S.poll);
      /* what changes by itself: the members starting (and with them the models this computer serves), the memory, a head */
      if (S.shown && (["members", "memory", "busy", "model", "netoff"].indexOf(S.why) >= 0 || S.loads)) S.poll = setTimeout(function () { (S.loads && !S.why ? loadMembers() : loadModels()).then(function () { side(); quote(); }); }, 2000);
      if (S.shown && (!S.cur || !pathOf().length) && !S.live) render(); else { side(); input(); }
    });
  }
  function titleOf(text) { var l = text.split("\n").filter(function (x) { return x.trim(); })[0] || text; l = l.trim(); return Array.from(l).length > 60 ? Array.from(l).slice(0, 60).join("") : l; }
  function send(again, parentGiven, attsGiven) {   /* again: a turn's text sent once more, or edited (section 55); parentGiven: its fork; attsGiven: its attachments (62) */
    var box = $("t-in"), fromBox = typeof again !== "string", text = fromBox ? box.value.replace(/\s+$/, "") : again;
    var atts = fromBox ? S.atts.map(function (x) { return { name: x.name, text: x.text }; }) : (attsGiven || []);
    if (!text.replace(/\s/g, "")) return;
    if (S.live && S.live.open) { if (fromBox) S.pending = text; return; }   /* "It sends when the answer ends." */
    if (S.sending || S.why) return;
    var parent = parentGiven !== undefined ? parentGiven : (S.cur ? lastAnswer() : "");
    S.sending = true; input();
    var made = S.cur ? Promise.resolve(S.cur) : DNE.call("conv.new", { model: S.model, reach: S.reach, title: titleOf(text), project: S.openProject || "" }).then(function (m) {
      if (!m.ok) { if (movingErr(m)) S.moving = true; return null; }
      S.cur = m.r.conv; S.recs = []; S.title = titleOf(text); S.last = null;
      if (window.DNMain) DNMain.title();
      return m.r.conv;
    });
    made.then(function (cv) {
      if (!cv) { S.sending = false; S.why = S.moving ? "moving" : "owner"; if (S.moving) watchMoving(); render(); return; }
      return DNE.call("ask.quote", { conv: cv, text: text, attachments: atts }).then(function (q) {   /* CW-I3: a quote for this text and its attachments */
        if (!q.ok || !q.r.fits) { S.sending = false; S.why = q.ok ? q.r.why : "profile"; render(); return; }
        if (fromBox) { box.value = ""; grow(); S.atts = []; atts_draw(); }
        S.live = { answer: null, turn: null, turnText: text, turnAtts: atts, text: "", open: true, state: q.r.loads ? "LOADING" : "CHOOSING", chain: null, wps: 0, notes: [], parent: parent };
        S.last = null; S.choice[parent] = LIVE;
        render();
        loadList();
        return DNE.watch("ask.send", onEvent, { conv: cv, text: text, attachments: atts, quote: q.r.quote, parent: parent }).then(function (r) {
          S.sending = false;
          if (!r.ok) { delete S.choice[parent]; S.live.open = false; S.live.reason = "failed"; S.live.code = (r.err && r.err.d && r.err.d.why) || "start"; S.why = (r.err && r.err.d && r.err.d.why) || null; render(); return; }
          S.live.answer = r.r.answer; S.live.turn = r.r.turn; S.liveSub = r.sub;
          input();
        });
      });
    });
  }
  function stop() { if (S.live && S.live.open && S.live.answer) DNE.call("ask.stop", { answer: S.live.answer }); }
  /* section 64 (CT-E4): Continue goes on in the same answer; refused (its head gone), the turn "Continue." (section 62) */
  function continueAnswer(p) {
    if (S.sending || (S.live && S.live.open)) return;
    S.sending = true; input();
    var cv = S.cur;
    S.live = { answer: p.answer.id, turn: p.turn.id, turnText: p.turn.text || "", text: p.answer.text || "", open: true, state: "STREAMING", chain: { own: 1 }, wps: 0, notes: [], parent: p.parent, continuing: true };
    S.last = null;
    render();
    DNE.watch("ask.continue", onEvent, { answer: p.answer.id, conv: cv })   /* section 134: its head opened again when it is gone */.then(function (r) {
      S.sending = false;
      if (r.ok) { S.liveSub = r.sub; input(); return; }
      S.live = null;
      if (r.sub) DNE.unwatch(r.sub, true);
      if (S.cur === cv && r.err && r.err.code === "not_available") { render(); send(t("tk.cont.text"), p.answer.id, []); return; }
      render();
    });
  }
  function onEvent(ev, d) {
    var L = S.live;
    if (!d || d.conv !== S.cur || !L) return;
    if (ev === "ask.state") {
      L.state = d.state;
      if (ENDS.indexOf(d.state) >= 0) finish(); else renderLive();
      return;
    }
    if (ev === "ask.chain") { L.chain = d; if (d.wps) L.wps = d.wps; renderLive(); return; }
    if (ev === "ask.words") { if (!L.answer || d.answer === L.answer) L.text += d.text; L.wps = d.wps || L.wps; renderLive(); return; }
    if (ev === "ask.retract") {   /* characters, as the engine counts them (AS-E4); what reaches back shows at the end */
      var a = Array.from(L.text), k = Math.min(a.length, d.chars || 0);
      L.text = a.slice(0, a.length - k).join("");
      renderLive();
      return;
    }
    if (ev === "ask.note") { L.notes.push(d.kind); renderLive(); return; }
    if (ev === "ask.summary") { L.notes.push("summary"); renderLive(); return; }   /* section 175.2: one line; the summary's text shown nowhere */
    if (ev === "ask.end") {
      L.reason = d.reason; L.code = d.code || ""; L.why = d.why || "";
      if (d.positions) { S.used = d.positions.used || 0; if (d.positions.limit) S.limit = d.positions.limit; }
    }
  }
  function finish() {
    var L = S.live; L.open = false;
    if (S.watchSub) { DNE.unwatch(S.watchSub); S.watchSub = 0; }
    if (S.liveSub) { DNE.unwatch(S.liveSub, true); S.liveSub = 0; }
    var cv = S.cur;
    DNE.call("conv.get", { conv: cv }).then(function (m) {   /* CW-I1: what shows now is the record's */
      if (S.cur !== cv) return;
      if (m.ok) S.recs = m.r.records;
      if (L.parent !== undefined) { if (L.turn) S.choice[L.parent] = L.turn; else delete S.choice[L.parent]; }
      var recorded = m.ok && S.recs.some(function (r) { return r.t === "answer" && r.id === L.answer; });
      S.last = { wps: L.wps, notes: L.notes };
      S.live = recorded || !L.answer ? null : L;
      if (!recorded && !L.answer) S.live = null;
      render(); loadList(); quote();
      if (S.pending) { var p = S.pending; S.pending = null; $("t-in").value = p; grow(); send(); }
    });
  }

  /* ---- opening one */
  function open(id) {
    if (S.watchSub) { DNE.unwatch(S.watchSub); S.watchSub = 0; }
    if (S.live && S.live.open && S.cur !== id) { /* the answer goes on in its conversation; this window follows the new one */ }
    S.cur = id; S.live = null; S.last = null; S.why = null; S.pending = null; S.choice = {}; S.editing = null; S.openProject = null;
    if (window.DNMain) DNMain.go("talk");
    return DNE.call("conv.get", { conv: id }).then(function (m) {
      if (!m.ok || S.cur !== id) return;
      S.recs = m.r.records; S.title = m.r.meta.title || ""; if (m.r.meta.model) S.model = m.r.meta.model; S.reach = m.r.meta.reach || "mine";
      if (window.DNMain) DNMain.title();
      return DNE.watch("ask.watch", onEvent, { conv: id }).then(function (w) {
        if (S.cur !== id) { if (w.ok) DNE.unwatch(w.sub); return; }
        var sm = w.ok && w.r.streaming;
        if (sm) {
          var loading = sm.state === "LOADING";   /* section 56: its members still load */
          S.watchSub = w.sub; S.live = { answer: sm.answer, turn: sm.turn, turnText: "", text: sm.text, open: true, state: loading ? "LOADING" : "STREAMING", chain: loading ? null : { own: 1 }, wps: 0, notes: [] };
          var tr = S.recs.filter(function (r) { return r.id === sm.turn; })[0]; if (tr) { S.live.parent = tr.parent || ""; S.choice[S.live.parent] = sm.turn; }
        }
        else if (w.ok) DNE.unwatch(w.sub);
        var cut = !sm && pathOf().some(function (p) { return !p.answer; });   /* it ended between the two: read again */
        (cut ? DNE.call("conv.get", { conv: id }).then(function (m2) { if (m2.ok && S.cur === id) S.recs = m2.r.records; }) : Promise.resolve()).then(function () { render(); quote(); });
      });
    });
  }
  function fresh() {
    if (S.watchSub) { DNE.unwatch(S.watchSub); S.watchSub = 0; }
    S.cur = null; S.recs = []; S.title = ""; S.live = null; S.last = null; S.pending = null; S.used = 0; S.limit = 0; S.choice = {}; S.editing = null; S.openProject = null;
    if (window.DNMain) DNMain.go("talk");
    render(); quote();
    var box = $("t-in"); if (box) box.focus();
  }

  /* ---- the menus under the input: where it goes, the model, the speed */
  function closePop() { var p = $("t-pop"); if (!p.hidden) { p.hidden = true; document.querySelectorAll(".t-input [aria-expanded=true], .t-opts [aria-expanded=true], .t-stand [aria-expanded=true], .m-rows [aria-expanded=true]").forEach(function (b) { b.setAttribute("aria-expanded", "false"); }); } }
  function pop(button, title, items, below) {   /* below: under its button (the list's rows); else above it (the input's) */
    var p = $("t-pop"); closePop(); if (window.DNMain) DNMain.closeMenus();
    S.popBy = button;   /* section 57: Escape gives the focus back to it */
    DN.menu(p, title, items, { rec: t("kit.rec"), pick: function (it) { closePop(); button.focus(); it.go(); } });   /* section 57; the focus back first, so an action that moves it (61's rename) keeps its own */
    p.hidden = false; button.setAttribute("aria-expanded", "true");
    var br = button.getBoundingClientRect(), h = p.offsetHeight;
    p.style.insetBlockStart = (below ? Math.min(br.bottom + 6, window.innerHeight - h - 8) : Math.max(8, br.top - h - 8)) + "px";
    p.style.insetInlineEnd = "auto";
    var left = document.documentElement.dir === "rtl" ? Math.max(8, br.right - p.offsetWidth) : Math.min(br.left, window.innerWidth - p.offsetWidth - 8);
    p.style.left = left + "px"; p.style.right = "auto";
    (p.querySelector('[aria-checked="true"]') || p.querySelector(".dn-menu-row")).focus();
  }
  function reachMenu(b) {
    pop(b, t("tk.where"), ["mine", "friends", "network"].map(function (k) {
      return { name: t("tk.r." + k), line: k === "network" ? t("tk.rn.closed") : t("tk.rn." + k), on: S.reach === k, off: k === "network", rec: k === "mine",   /* 57: this stage's own */
        go: function () { S.reach = k; if (S.cur) S.cur = S.cur; quote(); side(); } };
    }));
  }
  function netLine(m) {   /* section 160 (P149): the node's word of this model on the network; nothing while it is available or not known */
    if (m.net === "slow") return t("mo.net.slow");
    if (m.net === "at_risk") return t("mo.net.risk");
    if (m.net === "unknown") return t("mo.net.unknown");
    if (m.net !== "not_available") return undefined;
    var s = t("mo.net.off");
    if (m.net_last) s += " " + t("mo.net.last").replace("{when}", new Intl.DateTimeFormat(document.documentElement.lang === "ar" ? "ar-EG-u-nu-latn" : "en-GB", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }).format(new Date(m.net_last * 1000)));
    return s;
  }
  function netWatch() {   /* section 160 (P149): a model's state on the network changed: the list read again, once for this engine */
    if (S.netsub || DNE.state !== "up") return;
    S.netsub = true;
    DNE.watch("model.watch", function (ev) { if (ev === "model.net" && S.shown) loadModels().then(function () { render(); quote(); }); }).then(function (r) { if (!r.ok) S.netsub = false; });
  }
  function modelMenu(b) {
    pop(b, t("tk.model"), S.models.map(function (m) {
      return { name: m.name, on: S.model === m.id, rec: !!m.advised, line: m.ask_mb && !m.can_ask ? t("mo.askneed").replace("{g}", m.ask_gb) : netLine(m), off: m.net === "not_available" && S.model !== m.id, go: function () {   /* section 78; 160.3: the network's state, a model that is not available greyed */ if (S.cur && S.model !== m.id) { S.model = m.id; fresh(); } else { S.model = m.id; quote(); side(); } } };
    }));
  }
  function speedMenu(b) {
    pop(b, t("tk.sp"), [{ name: t("tk.spown"), line: t("tk.spnote"), on: true, go: function () {} }].concat(["max", "fast", "medium", "slow"].map(function (k) {
      return { name: t("tk.tr." + k), off: true, go: function () {} };
    })));
  }

  /* ---- the input's field: several lines, Enter sends, Shift+Enter a new line */
  function grow() { var b = $("t-in"); b.style.height = "auto"; b.style.height = Math.min(b.scrollHeight, 8 * 26) + "px"; }
  function wire() {
    $("t-in").addEventListener("input", grow);
    $("t-in").addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
    });
    $("t-send").addEventListener("click", function () { if (S.live && S.live.open) stop(); else send(); });
    $("t-attach").addEventListener("click", function () { $("t-file").value = ""; $("t-file").click(); });
    $("t-file").addEventListener("change", function () { addFiles([].slice.call(this.files || [])); });
    $("t-reach").addEventListener("click", function (e) { e.stopPropagation(); reachMenu(this); });
    $("sd-rc").addEventListener("click", function (e) { e.stopPropagation(); reachMenu(this); });
    $("t-model").addEventListener("click", function (e) { e.stopPropagation(); modelMenu(this); });
    $("t-speed").addEventListener("click", function (e) { e.stopPropagation(); speedMenu(this); });
    $("t-new").addEventListener("click", fresh);
    $("t-hidestand").addEventListener("click", function () { S.stand = false; side(); });
    $("t-showstand").addEventListener("click", function () { S.stand = true; side(); });
    document.addEventListener("click", function (e) { if (e.target.isConnected && !e.target.closest("#t-pop")) closePop(); });   /* a row that opened another menu is gone by now (65's Move to project) */
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !$("t-pop").hidden) { closePop(); if (S.popBy) S.popBy.focus(); } });
  }

  window.DNTalk = {
    show: function () { var was = S.shown; S.shown = true; netWatch(); if (!was) loadModels().then(function () { render(); quote(); }); else render(); },
    hide: function () { S.shown = false; clearTimeout(S.poll); rows(); },
    render: function () { if (S.shown) { render(); grow(); } else rows(); },   /* grow: the input's height again in the new language's font */
    engine: function (s) {
      S.engine = s;
      if (s !== "up") S.netsub = false;   /* section 160: watched again on the next engine */
      if (s === "up") { loadList(); if (S.shown) netWatch(); if (S.shown) loadModels().then(function () { render(); quote(); }); }
      else { S.convs = []; S.live = null; S.watchSub = 0; S.liveSub = 0; S.sending = false; rows(); }
    },
    title: function () { return S.cur ? (S.title || t("tk.new")) : S.openProject && projectOf(S.openProject) ? projectOf(S.openProject).name : t("tk.new"); },
    check: function (c) { S.check = c; if (S.shown && S.engine === "up") loadModels().then(function () { render(); quote(); }); },   /* 97.4: main.js's state watch */
    fresh: fresh,
    open: open,
    state: function () { return { cur: S.cur, why: S.why, loads: !!S.loads, live: S.live ? { open: S.live.open, text: S.live.text, state: S.live.state } : null, model: S.model, reach: S.reach, used: S.used, limit: S.limit, copied: S.copied }; }
  };
  wire();
  if (window.DNPair && DNPair.onMoving) DNPair.onMoving(onMoving);
  /* the window may have met the engine, and shown this place, before this script ran: catch up */
  S.engine = DNE.state;
  if (S.engine === "up") loadList();
  if (!$("place-talk").hidden) window.DNTalk.show();
})();
