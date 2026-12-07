/* An answer's text read as Markdown (docs/program-spec.md 55): the program's own small reader, no library. Every piece
   is made of DOM elements and text nodes; no word of an answer ever reaches innerHTML (RA-I1). What it reads: paragraphs,
   headings, bold, italic, inline code, lists (nested by indent), quotes, rules, tables and code blocks; a link is drawn
   as its text and its address, never followed. Maths is drawn by KaTeX, the program's own copy (section 58). */
(function () {
  "use strict";
  /* each block reads in its own text's direction (dir="auto"): an English answer in the Arabic window, or the reverse, keeps
     its order and its punctuation (section 58, found with maths in an Arabic window) */
  var AUTO = { p: 1, li: 1, ul: 1, ol: 1, h3: 1, h4: 1, h5: 1, table: 1, blockquote: 1 };
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (AUTO[tag]) e.dir = "auto"; if (text !== undefined) e.textContent = text; return e; }
  var FENCE = /^\s{0,3}(`{3,}|~{3,})\s*([^\s`]*)[^`]*$/;
  var ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
  var RULE = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/;
  var HEAD = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/;
  var SEP = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;
  var MATHB = /^\s{0,3}(\$\$|\\\[)(.*)$/;   /* a display formula's first line: $$ or \[ (section 58) */

  /* maths (docs/program-spec.md 58): KaTeX, the program's own copy in ui/vendor/katex, asked for the first time an answer
     holds maths; meanwhile a formula shows its TeX. katex.render builds DOM nodes (never innerHTML: KX-I1); trust off, so
     no \href, \url, \includegraphics or \html* (an answer makes no link and no element of its choosing) */
  var KATEX = new URL("../vendor/katex/", document.currentScript ? document.currentScript.src : location.href).href;
  var kx = { state: "", waiting: [] };
  var KX_OPTS = { throwOnError: false, trust: false, strict: "ignore", maxSize: 20, maxExpand: 500, output: "htmlAndMathml" };
  function drawMath(e) {
    try { window.katex.render(e.getAttribute("data-tex"), e, Object.assign({ displayMode: e.classList.contains("md-math-block") }, KX_OPTS)); e.classList.add("md-math-drawn"); }
    catch (err) { e.textContent = e.getAttribute("data-tex"); e.classList.add("md-math-bad"); }   /* KX-I3: the rest stays */
  }
  function needKatex(e) {
    if (window.katex) { drawMath(e); return; }
    kx.waiting.push(e);
    if (kx.state) return;
    kx.state = "loading";
    var css = document.createElement("link"); css.rel = "stylesheet"; css.href = KATEX + "katex.min.css"; document.head.appendChild(css);
    var js = document.createElement("script"); js.src = KATEX + "katex.min.js";
    js.onload = function () { kx.state = "ready"; var w = kx.waiting; kx.waiting = []; w.forEach(function (x) { if (x.isConnected) drawMath(x); }); };
    js.onerror = function () { kx.state = "failed"; kx.waiting = []; };   /* the TeX stays, as typed */
    document.head.appendChild(js);
  }
  function mathEl(tex, block) {
    var e = el(block ? "div" : "span", block ? "md-math-block" : "md-math", tex);
    e.setAttribute("data-tex", tex);
    if (block) e.setAttribute("dir", "ltr");
    if (kx.state !== "failed") needKatex(e);
    return e;
  }

  /* inline: `code`, **bold**, __bold__, *italic*, _italic_, [text](address), and maths: \( \) and $ $ (section 58: an
     opening $ before a non-space, a closing $ after one and before no digit, both on one line, so "$5 and $10" stays text) */
  var INLINE = /(`+)([\s\S]*?[^`])\1(?!`)|\*\*(?=\S)([\s\S]*?\S)\*\*|__(?=\S)([\s\S]*?\S)__|\*(?=[^\s*])([^*]*?[^\s*])\*|(?:^|(?<=[\s(]))_(?=[^\s_])([^_]*?[^\s_])_(?![A-Za-z0-9])|\[([^\]\n]+)\]\(([^)\s]+)\)|\\\((.+?)\\\)|(?<![\\$\w])\$(?=[^\s$])([^$\n]*?[^\s$\\])\$(?![\d$])/g;
  function inline(host, text) {
    var re = new RegExp(INLINE.source, "g"), last = 0, m;
    while ((m = re.exec(text))) {
      if (m.index > last) host.appendChild(document.createTextNode(text.slice(last, m.index)));
      if (m[1]) host.appendChild(el("code", "md-ic", m[2].replace(/^ (.*) $/, "$1")));
      else if (m[3] !== undefined || m[4] !== undefined) { var b = el("strong"); inline(b, m[3] !== undefined ? m[3] : m[4]); host.appendChild(b); }
      else if (m[5] !== undefined || m[6] !== undefined) { var i = el("em"); inline(i, m[5] !== undefined ? m[5] : m[6]); host.appendChild(i); }
      else if (m[9] !== undefined || m[10] !== undefined) host.appendChild(mathEl(m[9] !== undefined ? m[9] : m[10], false));
      else { var a = el("span", "md-link"); inline(a, m[7]); host.appendChild(a); host.appendChild(el("span", "md-url", " (" + m[8] + ")")); }
      last = re.lastIndex;
    }
    if (last < text.length) host.appendChild(document.createTextNode(text.slice(last)));
  }

  function tableStart(lines, i) { return i + 1 < lines.length && lines[i].indexOf("|") >= 0 && SEP.test(lines[i + 1]) && lines[i + 1].indexOf("-") >= 0; }
  function blockStart(lines, i) {
    var l = lines[i];
    return FENCE.test(l) || HEAD.test(l) || RULE.test(l) || /^\s{0,3}>/.test(l) || ITEM.test(l) || tableStart(lines, i) || mathEnd(lines, i) >= 0;
  }
  /* a display formula from line i: the index of its closing line, or -1 (none yet: an answer still coming shows it as text) */
  function mathEnd(lines, i) {
    var m = lines[i].match(MATHB); if (!m) return -1;
    var close = m[1] === "$$" ? "$$" : "\\]", rest = m[2].trim();
    if (rest.length > close.length && rest.endsWith(close)) return i;   /* on one line: $$ x $$ */
    for (var k = i + 1; k < lines.length; k++) if (lines[k].trim().endsWith(close)) return k;
    return -1;
  }
  function mathText(lines, i, k) {
    var m = lines[i].match(MATHB), close = m[1] === "$$" ? "$$" : "\\]";
    var body = [m[2]].concat(lines.slice(i + 1, k + 1)).join("\n").trim();
    return body.slice(0, body.length - close.length).trim();
  }
  function cells(line) {
    var s = line.trim(); if (s[0] === "|") s = s.slice(1); if (s[s.length - 1] === "|" && s[s.length - 2] !== "\\") s = s.slice(0, -1);
    return s.split(/(?<!\\)\|/).map(function (c) { return c.trim().replace(/\\\|/g, "|"); });
  }

  function codeBlock(lang, code, opts) {
    var box = el("div", "md-code");
    var head = el("div", "md-code-head");
    head.appendChild(el("span", "md-lang", lang || ""));
    var copy = el("button", "md-copy"); copy.type = "button";
    copy.appendChild(document.createElement("dn-icon")).setAttribute("name", "copy");
    var w = el("span", "", opts && opts.copyWord || "Copy"); copy.appendChild(w);
    copy.addEventListener("click", function () { if (opts && opts.copy) opts.copy(code, copy); });
    head.appendChild(copy);
    box.appendChild(head);
    var pre = el("pre", "md-pre"); var c = el("code", "", code);
    if (lang) c.setAttribute("data-lang", lang);
    pre.appendChild(c); box.appendChild(pre);
    box.setAttribute("dir", "ltr");   /* code reads left to right in both directions */
    return box;
  }

  function list(host, lines, i) {
    var items = [];
    while (i < lines.length) {
      var m = lines[i].match(ITEM);
      if (m) { items.push({ ind: m[1].replace(/\t/g, "    ").length, ord: /\d/.test(m[2]), start: parseInt(m[2], 10) || 1, text: m[3] }); i++; continue; }
      if (/^\s*$/.test(lines[i])) { if (i + 1 < lines.length && ITEM.test(lines[i + 1])) { i++; continue; } break; }
      if (items.length && /^\s{2,}\S/.test(lines[i]) && !blockStart(lines, i)) { items[items.length - 1].text += "\n" + lines[i].trim(); i++; continue; }
      break;
    }
    var stack = [];
    items.forEach(function (it) {
      while (stack.length && stack[stack.length - 1].ind > it.ind) stack.pop();
      var top = stack[stack.length - 1];
      if (!top || it.ind > top.ind || top.ord !== it.ord) {
        if (top && it.ind === top.ind) stack.pop();
        var parent = stack.length ? stack[stack.length - 1].last : host;
        var ls = el(it.ord ? "ol" : "ul", "md-list");
        if (it.ord && it.start !== 1) ls.setAttribute("start", String(it.start));
        parent.appendChild(ls);
        top = { ind: it.ind, ord: it.ord, el: ls, last: null };
        stack.push(top);
      }
      var li = el("li");
      it.text.split("\n").forEach(function (x, k) { if (k) li.appendChild(document.createElement("br")); inline(li, x); });
      top.el.appendChild(li); top.last = li;
    });
    return i;
  }

  function render(host, text, opts) {
    while (host.firstChild) host.removeChild(host.firstChild);
    var lines = String(text || "").replace(/\r\n?/g, "\n").split("\n"), i = 0;
    while (i < lines.length) {
      var l = lines[i], m;
      if ((m = l.match(FENCE))) {
        var mark = m[1], lang = m[2], code = [];
        var close = new RegExp("^\\s{0,3}" + (mark[0] === "`" ? "`" : "~") + "{" + mark.length + ",}\\s*$");
        i++;
        while (i < lines.length && !close.test(lines[i])) { code.push(lines[i]); i++; }
        i++;   /* its closing line, or the end of what came so far */
        host.appendChild(codeBlock(lang, code.join("\n"), opts));
        continue;
      }
      if (/^\s*$/.test(l)) { i++; continue; }
      var mk = mathEnd(lines, i);
      if (mk >= 0) { host.appendChild(mathEl(mathText(lines, i, mk), true)); i = mk + 1; continue; }   /* section 58 */
      if ((m = l.match(HEAD))) { var n = m[1].length, h = el(n <= 2 ? "h3" : n <= 4 ? "h4" : "h5", "md-h"); inline(h, m[2]); host.appendChild(h); i++; continue; }
      if (RULE.test(l)) { host.appendChild(el("hr", "md-hr")); i++; continue; }
      if (/^\s{0,3}>/.test(l)) {
        var q = [];
        while (i < lines.length && /^\s{0,3}>/.test(lines[i])) { q.push(lines[i].replace(/^\s{0,3}>\s?/, "")); i++; }
        var bq = el("blockquote", "md-q"); render(bq, q.join("\n"), opts); host.appendChild(bq);
        continue;
      }
      if (tableStart(lines, i)) {
        var wrap = el("div", "md-table"), tb = el("table"), th = el("thead"), tr = el("tr");
        cells(lines[i]).forEach(function (c) { var x = el("th"); inline(x, c); tr.appendChild(x); });
        th.appendChild(tr); tb.appendChild(th);
        var body = el("tbody"); i += 2;
        while (i < lines.length && lines[i].indexOf("|") >= 0 && !/^\s*$/.test(lines[i])) {
          var r = el("tr"); cells(lines[i]).forEach(function (c) { var x = el("td"); inline(x, c); r.appendChild(x); }); body.appendChild(r); i++;
        }
        tb.appendChild(body); wrap.appendChild(tb); host.appendChild(wrap);
        continue;
      }
      if (ITEM.test(l)) { i = list(host, lines, i); continue; }
      var p = el("p"), first = true;
      while (i < lines.length && !/^\s*$/.test(lines[i]) && (first || !blockStart(lines, i))) {
        if (!first) p.appendChild(document.createElement("br"));
        inline(p, lines[i]); first = false; i++;
      }
      host.appendChild(p);
    }
  }
  window.DNMd = { render: render };
})();
