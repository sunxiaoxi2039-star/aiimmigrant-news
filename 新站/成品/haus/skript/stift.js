/* 铅笔：把算好的线画得像手画的。每一笔都从固定的随机数来，刷新也不会变样。 */
(function () {
  function zufall(s) { return function () { s |= 0; s = s + 0x6D2B79F5 | 0; var t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  function saat(t) { var h = 2166136261; for (var i = 0; i < t.length; i++) h = Math.imul(h ^ t.charCodeAt(i), 16777619); return h >>> 0; }
  var f = function (n) { return Math.round(n * 10) / 10; };
  /* 一条线：沿着点走，左右轻轻抖，叠两三遍 */
  function linie(pkt, o) {
    o = o || {}; var r = zufall(saat(o.saat || JSON.stringify(pkt))), wackel = o.wackel == null ? 1.1 : o.wackel, lagen = o.lagen || 3, dick = o.dick || 3, out = '';
    for (var l = 0; l < lagen; l++) {
      var P = [], ph = r() * 9, vx = (r() - .5) * dick * .55, vy = (r() - .5) * dick * .55;
      for (var i = 0; i < pkt.length - 1; i++) {
        var a = pkt[i], b = pkt[i + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(2, Math.round(L / 14));
        for (var k = i ? 1 : 0; k <= n; k++) { var t = k / n; P.push([a[0] + (b[0] - a[0]) * t + vx + Math.sin(ph + (i * 7 + k) * .8) * wackel * .5 + (r() - .5) * wackel, a[1] + (b[1] - a[1]) * t + vy + Math.cos(ph + (i * 5 + k) * .7) * wackel * .5 + (r() - .5) * wackel]); }
      }
      var d = 'M' + f(P[0][0]) + ' ' + f(P[0][1]);
      for (i = 1; i < P.length - 1; i++) d += 'Q' + f(P[i][0]) + ' ' + f(P[i][1]) + ' ' + f((P[i][0] + P[i + 1][0]) / 2) + ' ' + f((P[i][1] + P[i + 1][1]) / 2);
      d += 'L' + f(P[P.length - 1][0]) + ' ' + f(P[P.length - 1][1]);
      out += '<path d="' + d + '" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="' + f(dick * (l ? .45 + r() * .3 : .85)) + '" opacity="' + (l ? .45 : .85) + '"/>';
    }
    return out;
  }
  /* 一格排线：dichte 0～1，越热排得越密、压得越重 */
  function schraffur(x, y, b, h, dichte, s) {
    if (dichte <= 0) return ''; var r = zufall(saat(s)), n = Math.max(2, Math.round(2 + dichte * 11)), d = '', w = 1.1 + dichte * 1.6;
    for (var i = 0; i < n; i++) { var t = (i + .5) / n, sx = x + 3 + t * (b - 6), j = function (k) { return (r() - .5) * k; }; d += 'M' + f(sx - h * .16 + j(2)) + ' ' + f(y + h - 3 + j(3)) + 'L' + f(sx + h * .16 + j(2)) + ' ' + f(y + 3 + j(3)); }
    return '<path d="' + d + '" fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="' + f(w) + '" opacity="' + f(.45 + dichte * .55) + '"/>';
  }
  window.STIFT = { linie: linie, schraffur: schraffur, zufall: zufall, saat: saat };
})();
