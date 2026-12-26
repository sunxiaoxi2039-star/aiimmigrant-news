/* 二维码，自己算，不联网。只做字节模式、纠错 M 档（坏掉约七分之一还读得出），版本 1 到 40 自动挑最小的。
   QR.mach('网址') → { n: 边长, an: function (x, y) → 是不是黑格 }；太长返回 null。照 ISO/IEC 18004 写。 */
(function () {
  'use strict';
  var EC = [0, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28];  /* 每块几个纠错字节 */
  var BL = [0, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49];  /* 分几块 */
  function mal(a, b) { var z = 0; for (var i = 7; i >= 0; i--) { z = z << 1 ^ (z >>> 7) * 0x11d; z ^= (b >>> i & 1) * a; } return z; }
  function roh(v) { var r = (16 * v + 128) * v + 64; if (v > 1) { var a = Math.floor(v / 7) + 2; r -= (25 * a - 10) * a - 55; if (v > 6) r -= 36; } return r; }
  function teiler(g) { var r = [], w = 1; for (var i = 0; i < g - 1; i++) r.push(0); r.push(1); for (i = 0; i < g; i++) { for (var j = 0; j < g; j++) { r[j] = mal(r[j], w); if (j + 1 < g) r[j] ^= r[j + 1]; } w = mal(w, 2); } return r; }
  function rest(d, t) { var r = t.map(function () { return 0; }); d.forEach(function (b) { var f = b ^ r.shift(); r.push(0); t.forEach(function (c, i) { r[i] ^= mal(c, f); }); }); return r; }
  function mach(text) {
    var d = Array.from(new TextEncoder().encode(text)), v = 1, kap; for (; v <= 40; v++) { kap = Math.floor(roh(v) / 8) - EC[v] * BL[v]; if (4 + (v < 10 ? 8 : 16) + d.length * 8 <= kap * 8) break; } if (v > 40) return null;
    var bits = [], dazu = function (w, l) { for (var i = l - 1; i >= 0; i--) bits.push(w >>> i & 1); };
    dazu(4, 4); dazu(d.length, v < 10 ? 8 : 16); d.forEach(function (b) { dazu(b, 8); }); dazu(0, Math.min(4, kap * 8 - bits.length)); dazu(0, (8 - bits.length % 8) % 8); for (var p = 0xec; bits.length < kap * 8; p ^= 0xec ^ 0x11) dazu(p, 8);
    var w = []; bits.forEach(function (b, i) { w[i >> 3] = w[i >> 3] << 1 | b; });
    /* 分块、算纠错、交错着排 */
    var nb = BL[v], ne = EC[v], ges = Math.floor(roh(v) / 8), kurz = nb - ges % nb, lk = Math.floor(ges / nb), bl = [], t = teiler(ne), k = 0, aus = [];
    for (var i = 0; i < nb; i++) { var q = w.slice(k, k + lk - ne + (i < kurz ? 0 : 1)); k += q.length; var e = rest(q, t); if (i < kurz) q.push(null); bl.push(q.concat(e)); }
    for (i = 0; i < bl[0].length; i++) bl.forEach(function (b) { if (b[i] !== null) aus.push(b[i]); });
    /* 画格子。F 记着哪些是定位用的，不参加遮罩 */
    var n = v * 4 + 17, A = [], F = []; for (i = 0; i < n; i++) { A.push(new Uint8Array(n)); F.push(new Uint8Array(n)); }
    var fest = function (x, y, an) { A[y][x] = an ? 1 : 0; F[y][x] = 1; }, bit = function (z, j) { return z >>> j & 1; };
    for (i = 0; i < n; i++) { fest(6, i, i % 2 === 0); fest(i, 6, i % 2 === 0); }
    [[3, 3], [n - 4, 3], [3, n - 4]].forEach(function (c) { for (var y = -4; y <= 4; y++) for (var x = -4; x <= 4; x++) { var m = Math.max(Math.abs(x), Math.abs(y)), X = c[0] + x, Y = c[1] + y; if (X >= 0 && X < n && Y >= 0 && Y < n) fest(X, Y, m !== 2 && m !== 4); } });
    var pos = []; if (v > 1) { var na = Math.floor(v / 7) + 2, st = Math.floor((v * 8 + na * 3 + 5) / (na * 4 - 4)) * 2; for (i = 0, k = n - 7; i < na - 1; i++, k -= st) pos.unshift(k); pos.unshift(6); }
    pos.forEach(function (y, a) { pos.forEach(function (x, b) { var z = pos.length - 1; if (!a && !b || !a && b === z || a === z && !b) return; for (var j = -2; j <= 2; j++) for (var l = -2; l <= 2; l++) fest(x + l, y + j, Math.max(Math.abs(l), Math.abs(j)) !== 1); }); });
    var format = function (m) { var z = m, r = z; for (var j = 0; j < 10; j++) r = r << 1 ^ (r >>> 9) * 0x537; var f = (z << 10 | r) ^ 0x5412; for (j = 0; j < 6; j++) fest(8, j, bit(f, j)); fest(8, 7, bit(f, 6)); fest(8, 8, bit(f, 7)); fest(7, 8, bit(f, 8)); for (j = 9; j < 15; j++) fest(14 - j, 8, bit(f, j)); for (j = 0; j < 8; j++) fest(n - 1 - j, 8, bit(f, j)); for (j = 8; j < 15; j++) fest(8, n - 15 + j, bit(f, j)); fest(8, n - 8, 1); };  /* M 档的两位是 00，所以只剩遮罩号 */
    format(0);
    if (v > 6) { var r = v; for (i = 0; i < 12; i++) r = r << 1 ^ (r >>> 11) * 0x1f25; var vb = v << 12 | r; for (i = 0; i < 18; i++) { var a = n - 11 + i % 3, b = Math.floor(i / 3); fest(a, b, bit(vb, i)); fest(b, a, bit(vb, i)); } }
    i = 0; for (var re = n - 1; re >= 1; re -= 2) { if (re === 6) re = 5; for (var se = 0; se < n; se++) for (var j = 0; j < 2; j++) { var x = re - j, y = (re + 1 & 2) === 0 ? n - 1 - se : se; if (!F[y][x] && i < aus.length * 8) { A[y][x] = bit(aus[i >> 3], 7 - (i & 7)); i++; } } }
    /* 八种遮罩都试一遍，挑最不花的 */
    var MA = [function (x, y) { return (x + y) % 2; }, function (x, y) { return y % 2; }, function (x) { return x % 3; }, function (x, y) { return (x + y) % 3; }, function (x, y) { return (Math.floor(x / 3) + Math.floor(y / 2)) % 2; }, function (x, y) { return x * y % 2 + x * y % 3; }, function (x, y) { return (x * y % 2 + x * y % 3) % 2; }, function (x, y) { return ((x + y) % 2 + x * y % 3) % 2; }];
    var maske = function (m) { for (var y = 0; y < n; y++) for (var x = 0; x < n; x++) if (!F[y][x] && MA[m](x, y) === 0) A[y][x] ^= 1; }, best = 0, wert = 1e9;
    for (var m = 0; m < 8; m++) { maske(m); format(m); var s = strafe(A, n); if (s < wert) { wert = s; best = m; } maske(m); } maske(best); format(best);
    return { n: n, version: v, an: function (x, y) { return A[y][x] === 1; } };
  }
  function strafe(A, n) {
    var s = 0, dunkel = 0, reihe = function (hol) { for (var i = 0; i < n; i++) { var lauf = 0, vor = -1, z = ''; for (var j = 0; j < n; j++) { var c = hol(i, j); z += c; if (c === vor) { lauf++; if (lauf === 5) s += 3; else if (lauf > 5) s++; } else { vor = c; lauf = 1; } } for (var p = -1; (p = z.indexOf('1011101', p + 1)) >= 0;) if (/^0000$|^0{0,3}$/.test(z.slice(Math.max(0, p - 4), p)) || /^0{0,4}$/.test(z.slice(p + 7, p + 11))) s += 40; } };
    reihe(function (i, j) { return A[i][j]; }); reihe(function (i, j) { return A[j][i]; });
    for (var y = 0; y < n; y++) for (var x = 0; x < n; x++) { dunkel += A[y][x]; if (x && y && A[y][x] === A[y - 1][x] && A[y][x] === A[y][x - 1] && A[y][x] === A[y - 1][x - 1]) s += 3; }
    return s + Math.floor(Math.abs(dunkel * 20 - n * n * 10) / (n * n)) * 10;
  }
  window.QR = { mach: mach };
})();
