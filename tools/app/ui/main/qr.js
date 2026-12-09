/* A QR picture of a friend invite's link, drawn by the page itself (docs/program-spec.md 137.10; the symbol is
   ISO/IEC 18004's). No library and nothing downloaded. Error correction level M, byte mode, and the smallest of
   versions 1 to 10 that holds the text (21 by 21 modules to 57 by 57): the link of nine digits is 27 bytes and takes
   version 3 (29 by 29; version 2 holds 26, one short), the keyed link is 139 bytes and takes version 8 (49 by 49).
   Version 10 holds 213 bytes; a longer text gives null and no picture.
   The text must be printable ASCII; anything else gives null and no picture.
   Its check is tools/app/test/test_qr.py: a second encoder, written apart in Python, must give the same modules.
   Until that check has run and a phone has read the picture, friends.js keeps it off (its QR_ON). */
(function () {
  "use strict";
  var QUIET = 4, LAST = 10;
  /* level M, by version: the correction codewords of a block, the blocks, the data codewords of one of them, and the
     blocks that follow them with one data codeword more */
  var BLOCKS = [null, [10, 1, 16, 0], [16, 1, 28, 0], [26, 1, 44, 0], [18, 2, 32, 0], [24, 2, 43, 0], [16, 4, 27, 0],
                [18, 4, 31, 0], [22, 2, 38, 2], [22, 3, 36, 2], [26, 4, 43, 1]];
  /* by version: the rows and the columns where alignment patterns have their middles */
  var CENTRES = [null, [], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
  function dataWords(v) { var b = BLOCKS[v]; return b[1] * b[2] + b[3] * (b[2] + 1); }
  function countBits(v) { return v < 10 ? 8 : 16; }   /* the count: 8 bits in versions 1 to 9, 16 from version 10 */
  function holds(v) { return Math.floor((dataWords(v) * 8 - 4 - countBits(v)) / 8); }
  function versionFor(len) {   /* the smallest version that holds len bytes; 0 when none of these does */
    for (var v = 1; v <= LAST; v++) if (len <= holds(v)) return v;
    return 0;
  }

  /* ---- Reed-Solomon over GF(256), the field's polynomial 0x11D */
  function mul(a, b) {
    var z = 0;
    for (var i = 7; i >= 0; i--) { z = (z << 1) ^ ((z >>> 7) * 0x11D); z ^= ((b >>> i) & 1) * a; }
    return z;
  }
  /* the generator's coefficients below its leading 1, highest power first: the product of (x - 2^i), i from 0 */
  function generator(deg) {
    var g = [], root = 1, i, j;
    for (i = 0; i < deg - 1; i++) g.push(0);
    g.push(1);
    for (i = 0; i < deg; i++) {
      for (j = 0; j < deg; j++) { g[j] = mul(g[j], root); if (j + 1 < deg) g[j] ^= g[j + 1]; }
      root = mul(root, 2);
    }
    return g;
  }
  function remainder(data, gen) {
    var r = gen.map(function () { return 0; });
    data.forEach(function (b) {
      var f = b ^ r.shift();
      r.push(0);
      gen.forEach(function (c, i) { r[i] ^= mul(c, f); });
    });
    return r;
  }

  /* ---- the codewords: those of data (the mode, the count, the bytes, the end, the padding) cut into the version's
     blocks, each block given its correction codewords; then the order the symbol carries them in: the first data
     codeword of every block, the second of every block and so on (a shorter block has ended one round early), and
     the correction codewords the same way. { v: the version, words } or null */
  function encode(text) {
    if (typeof text !== "string" || text.length < 1) return null;
    var v = versionFor(text.length);
    if (!v) return null;
    var b = BLOCKS[v], all = dataWords(v), bits = [], i, k;
    function put(val, n) { for (var s = n - 1; s >= 0; s--) bits.push((val >>> s) & 1); }
    put(4, 4);                 /* byte mode */
    put(text.length, countBits(v));
    for (i = 0; i < text.length; i++) {
      var c = text.charCodeAt(i);
      if (c < 0x20 || c > 0x7E) return null;
      put(c, 8);
    }
    put(0, Math.min(4, all * 8 - bits.length));
    while (bits.length % 8) bits.push(0);
    var out = [];
    for (i = 0; i < bits.length; i += 8) { var w = 0; for (k = 0; k < 8; k++) w = (w << 1) | bits[i + k]; out.push(w); }
    for (var pad = 0xEC; out.length < all; pad ^= 0xEC ^ 0x11) out.push(pad);
    var gen = generator(b[0]), data = [], ecc = [], at = 0, words = [];
    for (k = 0; k < b[1] + b[3]; k++) {
      var len = b[2] + (k < b[1] ? 0 : 1), part = out.slice(at, at + len);
      at += len;
      data.push(part); ecc.push(remainder(part, gen));
    }
    for (i = 0; i <= b[2]; i++) for (k = 0; k < data.length; k++) if (i < data[k].length) words.push(data[k][i]);
    for (i = 0; i < b[0]; i++) for (k = 0; k < ecc.length; k++) words.push(ecc[k][i]);
    return { v: v, words: words };
  }
  function codewords(text) { var e = encode(text); return e ? e.words : null; }

  /* ---- the modules. q.n is the side; q.m[y][x] is 1 for dark; q.f[y][x] says the module is a function pattern's,
     never data */
  function blank(n) {
    var m = [], f = [], x, y;
    for (y = 0; y < n; y++) { m.push([]); f.push([]); for (x = 0; x < n; x++) { m[y].push(0); f[y].push(false); } }
    return { n: n, m: m, f: f };
  }
  function fn(q, x, y, dark) { q.m[y][x] = dark ? 1 : 0; q.f[y][x] = true; }
  function finder(q, cx, cy) {   /* the 7 by 7 pattern and the light line around it */
    for (var dy = -4; dy <= 4; dy++) for (var dx = -4; dx <= 4; dx++) {
      var d = Math.max(Math.abs(dx), Math.abs(dy)), x = cx + dx, y = cy + dy;
      if (x >= 0 && x < q.n && y >= 0 && y < q.n) fn(q, x, y, d !== 2 && d !== 4);
    }
  }
  function alignment(q, cx, cy) {
    for (var dy = -2; dy <= 2; dy++) for (var dx = -2; dx <= 2; dx++) fn(q, cx + dx, cy + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
  }
  /* the 15 format bits: level M is 00, then the mask's three bits, ten check bits (generator 0x537), all xor 0x5412 */
  function formatBits(mask) {
    var rem = mask, i;
    for (i = 0; i < 10; i++) rem = (rem << 1) ^ ((rem >>> 9) * 0x537);
    return ((mask << 10) | rem) ^ 0x5412;
  }
  function format(q, mask) {
    var bits = formatBits(mask), n = q.n, i;
    function bit(k) { return ((bits >>> k) & 1) === 1; }
    for (i = 0; i <= 5; i++) fn(q, 8, i, bit(i));
    fn(q, 8, 7, bit(6)); fn(q, 8, 8, bit(7)); fn(q, 7, 8, bit(8));
    for (i = 9; i < 15; i++) fn(q, 14 - i, 8, bit(i));
    for (i = 0; i < 8; i++) fn(q, n - 1 - i, 8, bit(i));
    for (i = 8; i < 15; i++) fn(q, 8, n - 15 + i, bit(i));
    fn(q, 8, n - 8, true);   /* the module that is always dark */
  }
  /* the 18 version bits, from version 7: the version's six bits, then twelve check bits (generator 0x1F25) */
  function versionBits(v) {
    var rem = v, i;
    for (i = 0; i < 12; i++) rem = (rem << 1) ^ ((rem >>> 11) * 0x1F25);
    return (v << 12) | rem;
  }
  /* its two copies, the lowest bit first: six columns of three beside the lower left finder (above it), and six rows
     of three beside the upper right one (to its left) */
  function version(q, v) {
    if (v < 7) return;
    var bits = versionBits(v);
    for (var i = 0; i < 18; i++) {
      var dark = ((bits >>> i) & 1) === 1, a = q.n - 11 + i % 3, b = Math.floor(i / 3);
      fn(q, b, a, dark); fn(q, a, b, dark);
    }
  }
  function functions(q, v) {
    var n = q.n, c = CENTRES[v], last = c.length - 1, i, j;
    for (i = 0; i < n; i++) { fn(q, 6, i, i % 2 === 0); fn(q, i, 6, i % 2 === 0); }   /* the two timing lines */
    finder(q, 3, 3); finder(q, n - 4, 3); finder(q, 3, n - 4);
    for (i = 0; i <= last; i++) for (j = 0; j <= last; j++) {   /* every crossing but the three a finder stands on */
      if ((i === 0 && j === 0) || (i === 0 && j === last) || (i === last && j === 0)) continue;
      alignment(q, c[i], c[j]);
    }
    format(q, 0);                       /* its places kept; the real bits are drawn with the mask */
    version(q, v);
  }
  /* the codewords' bits in the two-module columns from the right, up then down, the column of the timing line skipped;
     the modules left over (seven in versions 2 to 6) stay light */
  function place(q, cw) {
    var n = q.n, k = 0, total = cw.length * 8;
    for (var right = n - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (var vert = 0; vert < n; vert++) for (var j = 0; j < 2; j++) {
        var x = right - j, up = ((right + 1) & 2) === 0, y = up ? n - 1 - vert : vert;
        if (!q.f[y][x] && k < total) { q.m[y][x] = (cw[k >>> 3] >>> (7 - (k & 7))) & 1; k++; }
      }
    }
  }
  function masked(mask, x, y) {
    switch (mask) {
      case 0: return (x + y) % 2 === 0;
      case 1: return y % 2 === 0;
      case 2: return x % 3 === 0;
      case 3: return (x + y) % 3 === 0;
      case 4: return (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0;
      case 5: return (x * y) % 2 + (x * y) % 3 === 0;
      case 6: return ((x * y) % 2 + (x * y) % 3) % 2 === 0;
      default: return ((x + y) % 2 + (x * y) % 3) % 2 === 0;
    }
  }
  function applyMask(q, mask) {
    for (var y = 0; y < q.n; y++) for (var x = 0; x < q.n; x++) if (!q.f[y][x] && masked(mask, x, y)) q.m[y][x] ^= 1;
  }
  /* the four penalties of the standard, as its text gives them:
     1: a run of five or more of one colour in a line, 3 and 1 more for each module past five;
     2: each 2 by 2 block of one colour, 3;
     3: each place where a line holds 1,0,1,1,1,0,1 with four light modules before or after it, 40;
     4: 10 for each whole 5 % the dark share is away from 50 % */
  function penalty(m) {
    var n = m.length, p = 0, x, y, k, run, line, dark = 0;
    var A = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0], B = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1];
    function lineOf(i, across) { var o = []; for (var j = 0; j < n; j++) o.push(across ? m[i][j] : m[j][i]); return o; }
    for (var dir = 0; dir < 2; dir++) for (var i = 0; i < n; i++) {
      line = lineOf(i, dir === 0);
      run = 1;
      for (k = 1; k <= n; k++) {
        if (k < n && line[k] === line[k - 1]) run++;
        else { if (run >= 5) p += 3 + (run - 5); run = 1; }
      }
      for (k = 0; k + 11 <= n; k++) {
        var a = true, b = true;
        for (var j = 0; j < 11; j++) { if (line[k + j] !== A[j]) a = false; if (line[k + j] !== B[j]) b = false; }
        if (a) p += 40;
        if (b) p += 40;
      }
    }
    for (y = 0; y + 1 < n; y++) for (x = 0; x + 1 < n; x++) {
      if (m[y][x] === m[y][x + 1] && m[y][x] === m[y + 1][x] && m[y][x] === m[y + 1][x + 1]) p += 3;
    }
    for (y = 0; y < n; y++) for (x = 0; x < n; x++) dark += m[y][x];
    p += Math.floor(Math.abs(dark * 20 - n * n * 10) / (n * n)) * 10;
    return p;
  }

  /* the symbol for a text: { size, version, mask, rows: size strings of "0" and "1", top row first }, or null */
  function matrix(text) {
    var e = encode(text);
    if (!e) return null;
    var n = 17 + 4 * e.v, best = null, bestP = 0, bestMask = 0;
    for (var mask = 0; mask < 8; mask++) {
      var q = blank(n);
      functions(q, e.v); place(q, e.words); applyMask(q, mask); format(q, mask);
      var p = penalty(q.m);
      if (best === null || p < bestP) { best = q; bestP = p; bestMask = mask; }   /* the first of the lowest */
    }
    return { size: n, version: e.v, mask: bestMask, rows: best.m.map(function (r) { return r.join(""); }) };
  }

  /* the picture: black on white in both looks (a reader needs the contrast), four light modules around it. label is
     the words a screen reader hears; it is escaped here */
  function svg(text, label) {
    var q = matrix(text);
    if (!q) return "";
    var d = "", w = q.size + 2 * QUIET;
    for (var y = 0; y < q.size; y++) for (var x = 0; x < q.size; x++) if (q.rows[y].charAt(x) === "1") d += "M" + (x + QUIET) + " " + (y + QUIET) + "h1v1h-1z";
    var lab = String(label || "").replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
    return '<svg xmlns="http://www.w3.org/2000/svg" class="fr-qr" viewBox="0 0 ' + w + " " + w + '" role="img" aria-label="' + lab + '" shape-rendering="crispEdges">' +
      '<rect width="' + w + '" height="' + w + '" fill="#fff"/><path fill="#000" d="' + d + '"/></svg>';
  }

  /* ON: the one constant that shows a QR picture anywhere in the program (137.10, 142.3). Off until test_qr.py and a
     phone's camera have proved the encoder; the invite's picture and the address link's read it. */
  var api = { matrix: matrix, svg: svg, codewords: codewords, versionBits: versionBits, most: holds(LAST), ON: false };
  if (typeof window !== "undefined") window.DNQR = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
