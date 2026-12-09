/* A QR picture of the friend's invite link, drawn by the page itself (docs/program-spec.md 137.10; the symbol is
   ISO/IEC 18004's). No library and nothing downloaded. One symbol alone is made: version 3 (29 by 29 modules), error
   correction level M, byte mode. It holds 42 bytes; the link is 27 (version 2 at level M holds 26, one short).
   The text must be printable ASCII; anything else gives null and no picture.
   Its check is tools/app/test/test_qr.py: a second encoder, written apart in Python, must give the same modules.
   Until that check has run and a phone has read the picture, friends.js keeps it off (its QR_ON). */
(function () {
  "use strict";
  var SIZE = 29, DATA = 44, ECC = 26, MOST = 42, QUIET = 4;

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

  /* ---- the 70 codewords: 44 of data (the mode, the count, the bytes, the end, the padding), then 26 of correction */
  function codewords(text) {
    if (typeof text !== "string" || text.length < 1 || text.length > MOST) return null;
    var bits = [], i, k;
    function put(v, n) { for (var b = n - 1; b >= 0; b--) bits.push((v >>> b) & 1); }
    put(4, 4);                 /* byte mode */
    put(text.length, 8);       /* the count: 8 bits in versions 1 to 9 */
    for (i = 0; i < text.length; i++) {
      var c = text.charCodeAt(i);
      if (c < 0x20 || c > 0x7E) return null;
      put(c, 8);
    }
    put(0, Math.min(4, DATA * 8 - bits.length));
    while (bits.length % 8) bits.push(0);
    var out = [];
    for (i = 0; i < bits.length; i += 8) { var v = 0; for (k = 0; k < 8; k++) v = (v << 1) | bits[i + k]; out.push(v); }
    for (var pad = 0xEC; out.length < DATA; pad ^= 0xEC ^ 0x11) out.push(pad);
    return out.concat(remainder(out, generator(ECC)));
  }

  /* ---- the modules. q.m[y][x] is 1 for dark; q.f[y][x] says the module is a function pattern's, never data */
  function blank() {
    var m = [], f = [], x, y;
    for (y = 0; y < SIZE; y++) { m.push([]); f.push([]); for (x = 0; x < SIZE; x++) { m[y].push(0); f[y].push(false); } }
    return { m: m, f: f };
  }
  function fn(q, x, y, dark) { q.m[y][x] = dark ? 1 : 0; q.f[y][x] = true; }
  function finder(q, cx, cy) {   /* the 7 by 7 pattern and the light line around it */
    for (var dy = -4; dy <= 4; dy++) for (var dx = -4; dx <= 4; dx++) {
      var d = Math.max(Math.abs(dx), Math.abs(dy)), x = cx + dx, y = cy + dy;
      if (x >= 0 && x < SIZE && y >= 0 && y < SIZE) fn(q, x, y, d !== 2 && d !== 4);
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
    var bits = formatBits(mask), i;
    function bit(n) { return ((bits >>> n) & 1) === 1; }
    for (i = 0; i <= 5; i++) fn(q, 8, i, bit(i));
    fn(q, 8, 7, bit(6)); fn(q, 8, 8, bit(7)); fn(q, 7, 8, bit(8));
    for (i = 9; i < 15; i++) fn(q, 14 - i, 8, bit(i));
    for (i = 0; i < 8; i++) fn(q, SIZE - 1 - i, 8, bit(i));
    for (i = 8; i < 15; i++) fn(q, 8, SIZE - 15 + i, bit(i));
    fn(q, 8, SIZE - 8, true);   /* the module that is always dark */
  }
  function functions(q) {
    for (var i = 0; i < SIZE; i++) { fn(q, 6, i, i % 2 === 0); fn(q, i, 6, i % 2 === 0); }   /* the two timing lines */
    finder(q, 3, 3); finder(q, SIZE - 4, 3); finder(q, 3, SIZE - 4);
    alignment(q, SIZE - 7, SIZE - 7);   /* version 3 has one, centred at 22, 22 */
    format(q, 0);                       /* its places kept; the real bits are drawn with the mask */
  }
  /* the codewords' bits in the two-module columns from the right, up then down, the column of the timing line skipped;
     the seven modules left over stay light */
  function place(q, cw) {
    var n = 0, total = cw.length * 8;
    for (var right = SIZE - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5;
      for (var vert = 0; vert < SIZE; vert++) for (var j = 0; j < 2; j++) {
        var x = right - j, up = ((right + 1) & 2) === 0, y = up ? SIZE - 1 - vert : vert;
        if (!q.f[y][x] && n < total) { q.m[y][x] = (cw[n >>> 3] >>> (7 - (n & 7))) & 1; n++; }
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
    for (var y = 0; y < SIZE; y++) for (var x = 0; x < SIZE; x++) if (!q.f[y][x] && masked(mask, x, y)) q.m[y][x] ^= 1;
  }
  /* the four penalties of the standard, as its text gives them:
     1: a run of five or more of one colour in a line, 3 and 1 more for each module past five;
     2: each 2 by 2 block of one colour, 3;
     3: each place where a line holds 1,0,1,1,1,0,1 with four light modules before or after it, 40;
     4: 10 for each whole 5 % the dark share is away from 50 %, counted from the nearer multiple of 5 */
  function penalty(m) {
    var p = 0, x, y, k, run, line, dark = 0;
    var A = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0], B = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1];
    function lineOf(i, across) { var o = []; for (var j = 0; j < SIZE; j++) o.push(across ? m[i][j] : m[j][i]); return o; }
    for (var dir = 0; dir < 2; dir++) for (var i = 0; i < SIZE; i++) {
      line = lineOf(i, dir === 0);
      run = 1;
      for (k = 1; k <= SIZE; k++) {
        if (k < SIZE && line[k] === line[k - 1]) run++;
        else { if (run >= 5) p += 3 + (run - 5); run = 1; }
      }
      for (k = 0; k + 11 <= SIZE; k++) {
        var a = true, b = true;
        for (var j = 0; j < 11; j++) { if (line[k + j] !== A[j]) a = false; if (line[k + j] !== B[j]) b = false; }
        if (a) p += 40;
        if (b) p += 40;
      }
    }
    for (y = 0; y + 1 < SIZE; y++) for (x = 0; x + 1 < SIZE; x++) {
      if (m[y][x] === m[y][x + 1] && m[y][x] === m[y + 1][x] && m[y][x] === m[y + 1][x + 1]) p += 3;
    }
    for (y = 0; y < SIZE; y++) for (x = 0; x < SIZE; x++) dark += m[y][x];
    var prev = Math.floor(dark * 20 / (SIZE * SIZE)) * 5, next = prev + 5;
    p += Math.min(Math.abs(prev - 50), Math.abs(next - 50)) / 5 * 10;
    return p;
  }

  /* the symbol for a text: { size, mask, rows: 29 strings of "0" and "1", top row first }, or null */
  function matrix(text) {
    var cw = codewords(text);
    if (!cw) return null;
    var best = null, bestP = 0, bestMask = 0;
    for (var mask = 0; mask < 8; mask++) {
      var q = blank();
      functions(q); place(q, cw); applyMask(q, mask); format(q, mask);
      var p = penalty(q.m);
      if (best === null || p < bestP) { best = q; bestP = p; bestMask = mask; }   /* the first of the lowest */
    }
    return { size: SIZE, mask: bestMask, rows: best.m.map(function (r) { return r.join(""); }) };
  }

  /* the picture: black on white in both looks (a reader needs the contrast), four light modules around it. label is
     the words a screen reader hears; it is escaped here */
  function svg(text, label) {
    var q = matrix(text);
    if (!q) return "";
    var d = "", w = SIZE + 2 * QUIET;
    for (var y = 0; y < SIZE; y++) for (var x = 0; x < SIZE; x++) if (q.rows[y].charAt(x) === "1") d += "M" + (x + QUIET) + " " + (y + QUIET) + "h1v1h-1z";
    var lab = String(label || "").replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
    return '<svg xmlns="http://www.w3.org/2000/svg" class="fr-qr" viewBox="0 0 ' + w + " " + w + '" role="img" aria-label="' + lab + '" shape-rendering="crispEdges">' +
      '<rect width="' + w + '" height="' + w + '" fill="#fff"/><path fill="#000" d="' + d + '"/></svg>';
  }

  var api = { matrix: matrix, svg: svg, codewords: codewords, most: MOST };
  if (typeof window !== "undefined") window.DNQR = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
