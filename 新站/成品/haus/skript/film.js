/* 关于页那段动画：一张桌子，信从各国飞来，最后只留几封压在台灯下。
   一封信就是一条新闻：飞来几封、留下几封，都从 heute.gezaehlt 来；国名从 quellen 来。读者要少动画，或者没有脚本，就是最后那张静止的图。
   放法：<div data-film></div>。页面上没有 daten.js 时，把数字写在 data-gelesen、data-behalten 上。 */
(function () {
  'use strict';
  var D = window.DATEN, html = document.documentElement, FARBE = ['#b9331f', '#2b57ad', '#f2b632', '#2a6852', '#e2813a', '#17262d'];
  var X = {
    titel: { zh: '这些新闻怎么挑出来的', de: 'Wie wir auswählen', en: 'How we pick the news' },
    satz: { zh: '最近一天扫了 {n} 条，留下 {m} 条。', de: 'In 24 Stunden {n} Meldungen gesichtet, {m} behalten.', en: '{n} stories scanned in 24 hours, {m} kept.' },
    text: { zh: '一封信就是一条新闻，各国媒体刚发的都收进来。放回去的有四种：跟 AI 没关系的、好几家报同一件事重复的、像广告的、公司自家没人跟着报的公告。留下的，几家都在报的排前面，欧洲的多留意一点。', de: 'Jeder Brief ist eine frische Meldung aus einem der Länder. Zurück legen wir vier Sorten: Meldungen ohne KI, Doppelte zum selben Ereignis, Werbung und Firmenmitteilungen, über die sonst niemand berichtet. Was viele Medien aufgreifen, steht vorn, und auf Europa achten wir besonders.', en: 'Every letter is a fresh story from one of these countries. Four kinds go back: stories that aren’t about AI, repeats of the same event, advertising, and company announcements nobody else covers. What many outlets pick up comes first, and we keep a close eye on Europe.' },
    gesichtet: { zh: '扫了', de: 'gesichtet', en: 'scanned' }, behalten: { zh: '留下', de: 'behalten', en: 'kept' }, weg: { zh: '放回去', de: 'zurückgelegt', en: 'put back' },
    nochmal: { zh: '再看一遍', de: 'Noch einmal', en: 'Play again' }, ueberspringen: { zh: '直接看结果', de: 'Zum Ergebnis', en: 'Skip to the end' },
    alt: { zh: '一张桌子。信从{l}飞来，{n} 封里留下 {m} 封，压在台灯下，其余放回旁边。', de: 'Ein Tisch. Briefe kommen aus {l}. Von {n} bleiben {m} unter der Lampe, der Rest liegt daneben.', en: 'A desk. Letters arrive from {l}. Of {n}, {m} stay under the lamp and the rest are set aside.' }
  };
  function s() { return html.dataset.s || (html.lang || 'de').slice(0, 2); }
  function t(o, w) { return (o[s()] || o.de).replace(/\{(\w+)\}/g, function (g, k) { return w && w[k] != null ? w[k] : g; }); }
  function esc(x) { return String(x).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function wuerfel(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; var q = Math.imul(a ^ a >>> 15, 1 | a); q = q + Math.imul(q ^ q >>> 7, 61 | q) ^ q; return ((q ^ q >>> 14) >>> 0) / 4294967296; }; }  /* 每次都一样，截图、重放不变样 */
  function zahlen(e) { var z = D && D.heute && D.heute.gezaehlt || {}, n = +(e.dataset.gelesen || z.gelesen || 0), m = +(e.dataset.behalten || z.behalten || 0); return n > 0 && m > 0 && m <= n ? { n: n, m: m } : null; }
  function laender(e) { if (e.dataset.laender) return e.dataset.laender.split('|'); var da = {}; (D && D.quellen || []).forEach(function (q) { var x = t(q.land_name); da[x] = (da[x] || 0) + (q.anzahl || 0) + .1; }); return Object.keys(da).sort(function (a, b) { return da[b] - da[a]; }).slice(0, 8); }

  /* 每封信最后停在哪（百分比）。留下的在右边台灯下叠成一摞，放回的在左边散着 */
  function plan(z, l) {
    var r = wuerfel(z.n * 7 + z.m), a = [], alt = z.n - z.m, i, kmax = Math.min(z.n, 400), kbe = Math.min(z.m, Math.round(kmax * z.m / z.n) || 1); if (z.n <= 400) kbe = z.m;
    for (i = 0; i < kmax; i++) a.push({ land: Math.floor(r() * l.length), f: Math.floor(r() * 6), z: r() }); var ord = a.map(function (_, j) { return j; }).sort(function (x, y) { return a[x].z - a[y].z; }), bleibt = {}; ord.slice(0, kbe).forEach(function (j) { bleibt[j] = 1; });
    var k = 0, w = 0; a.hoch = Math.min(.95, 18 / kbe) * (kbe - 1); a.forEach(function (q, j) { q.hx = 30 + (r() + r() - 1) * 24; q.hy = 73 + (r() + r() - 1) * 15; q.hd = (r() - .5) * 70; if (bleibt[j]) { q.b = 1; q.x = 78.5 + (r() - .5) * 1.8; q.y = 87 - k * Math.min(.95, 18 / kbe); q.d = -4 + (r() - .5) * 7; q.k = k++; } else { q.x = 26 + (r() + r() - 1) * 23; q.y = 79 + (r() + r() - 1) * 13; q.d = (r() - .5) * 60; q.k = w++; } }); return a;
  }
  function brief(q, i) { return '<i class="b' + (q.b ? ' bleibt' : '') + '" style="left:' + q.x.toFixed(1) + '%;top:' + q.y.toFixed(1) + '%;--d:' + q.d.toFixed(1) + 'deg;--f:' + FARBE[q.f] + ';z-index:' + (q.b ? 300 + q.k : q.k) + '"></i>'; }
  var FLUG = [[21, 33, -14, 2], [35, 22, 8, 1], [47, 37, -6, 4], [12, 47, 12, 3], [60, 27, 15, 0], [30, 47, -10, 5], [52, 51, 9, 1], [77, 33, -9, 2]];  /* 静止的那张图上，还在半路的几封 */
  function szene(z, l) {
    var h = Math.ceil(l.length / 2), orte = l.map(function (x, i) { var z = i < h ? 0 : 1, n = z ? l.length - h : h, k = z ? i - h : i; return [(k + .5) / n * 88 + 6 + (z ? 3 : -3), 5 + z * 9.5]; }), reihe = function (a) { return '<span class="f-reihe">' + a.map(function (x) { return '<span class="f-land">' + esc(x) + '</span>'; }).join('') + '</span>'; };
    var P = plan(z, l), lt = 'style="top:' + (36 - P.hoch).toFixed(1) + '%"';  /* 台灯站在那一摞信上，信多它就高 */
    return '<div class="f-buehne" role="img" aria-label="' + esc(t(X.alt, { l: l.join(s() === 'zh' ? '、' : ', '), n: z.n, m: z.m })) + '"><div class="f-tisch"></div><div class="f-licht"></div>' + reihe(l.slice(0, h)) + reihe(l.slice(h)) +
      '<svg class="f-bahn" viewBox="0 0 160 100" preserveAspectRatio="none" aria-hidden="true">' + FLUG.slice(0, l.length).map(function (f, i) { var o = orte[i]; return '<path d="M' + (o[0] * 1.6).toFixed(1) + ' ' + (o[1] + 6) + 'Q' + ((o[0] + f[0]) * .8 + 9).toFixed(1) + ' ' + ((o[1] + f[1]) / 2 - 3).toFixed(1) + ' ' + (f[0] * 1.6).toFixed(1) + ' ' + f[1] + '"/>'; }).join('') + '</svg>' + FLUG.slice(0, l.length).map(function (f) { return '<i class="b flug" style="left:' + f[0] + '%;top:' + f[1] + '%;--d:' + f[2] + 'deg;--f:' + FARBE[f[3]] + '"></i>'; }).join('') +
      '<div class="f-briefe">' + P.map(brief).join('') + '</div><img class="f-lampe lt" src="' + ((window.OPTIONEN || {}).wurzel || '') + 'bilder/tag/schalter.avif" alt="" width="320" height="320" ' + lt + '><img class="f-lampe ln" src="' + ((window.OPTIONEN || {}).wurzel || '') + 'bilder/nacht/schalter.avif" alt="" width="320" height="320" ' + lt + '></div>' +
      '<p class="f-zahlen" aria-hidden="true"><span class="f-n"><b>' + z.n + '</b> ' + esc(t(X.gesichtet)) + '</span><span class="f-m"><b>' + z.m + '</b> ' + esc(t(X.behalten)) + '</span></p>';
  }
  function inhalt(z, l, knopf) { return szene(z, l) + '<p class="f-satz">' + esc(t(X.satz, z)) + '</p><p class="f-text">' + esc(t(X.text)) + '</p>' + (knopf ? '<button type="button" class="knopf klein f-knopf">' + esc(t(X.nochmal)) + '</button>' : ''); }

  var ruhig = window.matchMedia ? matchMedia('(prefers-reduced-motion: reduce)') : { matches: true };
  function einbau(e) {
    var z = zahlen(e), l = laender(e), lauf = 0, an = []; if (!z || !l.length) { e.hidden = true; return; } var geht = !!e.animate && !ruhig.matches; e.classList.add('film'); e.innerHTML = inhalt(z, l, geht); if (!geht) return;
    var b = e.querySelector('.f-buehne'), kn = e.querySelector('.f-knopf'), nb = e.querySelector('.f-n b'), mb = e.querySelector('.f-m b'), mw = e.querySelector('.f-m'), P = plan(z, l), B = Array.prototype.slice.call(e.querySelectorAll('.f-briefe .b')), li = e.querySelector('.f-licht'), la = e.querySelectorAll('.f-lampe'), LA = e.querySelectorAll('.f-land');
    function ende() { lauf++; an.forEach(function (a) { a.cancel(); }); an = []; e.classList.remove('spielt'); nb.textContent = z.n; mb.textContent = z.m; mw.style.opacity = ''; kn.textContent = t(X.nochmal); }
    function los() {
      ende(); var n = ++lauf, W = b.clientWidth, H = b.clientHeight, r = wuerfel(5), px = function (x, y, d, s) { return 'translate(' + (x * W / 100).toFixed(1) + 'px,' + (y * H / 100).toFixed(1) + 'px) rotate(' + d.toFixed(1) + 'deg) scale(' + s + ')'; }, REIN = 3600, HALT = 4300, von = performance.now(); e.classList.add('spielt', 'gespielt'); kn.textContent = t(X.ueberspringen);
      var heb = 'translateY(' + (P.hoch * H / 100).toFixed(1) + 'px)', spaet = 0, ankunft = P.map(function (q, i) { /* 一开始三三两两，后来一阵一阵 */ var a = Math.pow(i / P.length, .72) * (REIN - 850) + r() * 160, fl = 700 + r() * 380, o = LA[q.land], or = o.getBoundingClientRect(), br = b.getBoundingClientRect(), ox = (or.left + or.width / 2 - br.left) / W * 100, oy = (or.bottom - br.top) / H * 100 - 3, D0 = HALT + (q.b ? 500 + q.k / 60 * 900 : r() * 700), DD = q.b ? 620 : 560, T = HALT + 2700, kl = q.b ? .56 : 1, dx = q.x, dy = q.y;
        var rel = function (x, y) { return [x - dx, y - dy]; }, s0 = rel(ox, oy), s1 = rel((ox + q.hx) / 2 + (r() - .5) * 12, Math.min(oy, q.hy) - 2 + r() * 14 + 12), s2 = rel(q.hx, q.hy), s3 = q.b ? rel((q.hx + q.x) / 2, q.y - 24) : null, k = function (p, d, s, z, ea, op) { return { transform: px(p[0], p[1], d - q.d, s) , offset: Math.min(1, z / T), easing: ea || 'linear', opacity: op == null ? 1 : op }; };
        var f = [k(s0, q.hd - 160, .3 * kl, 0, 'linear', 0), k(s0, q.hd - 160, .3 * kl, a, 'cubic-bezier(.2,.6,.5,1)', 0), k([s0[0] * .8 + s1[0] * .2, s0[1] * .8 + s1[1] * .2], q.hd - 130, .55 * kl, a + fl * .15, 'linear', 1), k(s1, q.hd - 70, 1.12 * kl, a + fl * .5, 'cubic-bezier(.4,0,.8,.5)'), k(s2, q.hd, kl, a + fl, 'linear'), k(s2, q.hd, kl, D0, 'cubic-bezier(.4,0,.5,1)')]; if (s3) f.push(k(s3, q.hd * .3, 1.12, D0 + DD * .5, 'cubic-bezier(.5,0,.8,.6)')); f.push(k([0, 0], q.d, 1, D0 + DD)); f.push({ transform: 'translate(0,0) rotate(0deg) scale(1)', offset: 1, opacity: 1 });
        spaet = Math.max(spaet, D0 + DD); var an1 = B[i].animate(f, { duration: T, fill: 'backwards' }); an.push(an1); return a + fl; }).sort(function (x, y) { return x - y; });
      [li].concat(Array.prototype.slice.call(la)).forEach(function (x, i) { an.push(x.animate(i ? [{ filter: 'brightness(.72) saturate(.8)' }, { filter: 'brightness(.72) saturate(.8)', offset: .88 }, { filter: 'none' }] : [{ opacity: 0 }, { opacity: 0, offset: .88 }, { opacity: .5, offset: .93 }, { opacity: .15, offset: .95 }, { opacity: 1 }], { duration: HALT + 100, fill: 'backwards' })); });
      la.forEach(function (x) { an.push(x.animate([{ transform: heb, offset: 0 }, { transform: heb, offset: .84, easing: 'cubic-bezier(.3,0,.3,1)' }, { transform: 'none', offset: 1 }], { duration: HALT + 1560, fill: 'backwards' })); });  /* 信一封封塞进来，台灯跟着抬高 */
      nb.textContent = 0; mw.style.opacity = 0; (function zaehl() { if (n !== lauf) return; if (!e.isConnected) return ende(); var q = performance.now() - von, c = 0; while (c < ankunft.length && ankunft[c] <= q) c++; nb.textContent = Math.round(c / ankunft.length * z.n); if (q > HALT + 400) { mw.style.opacity = 1; mb.textContent = Math.min(z.m, Math.max(0, Math.round((q - HALT - 700) / Math.max(1, spaet - HALT - 700) * z.m))); } if (q < spaet + 260) requestAnimationFrame(zaehl); else ende(); })();
    }
    kn.addEventListener('click', function () { if (e.classList.contains('spielt')) ende(); else los(); }); e.filmEnde = ende;
    if (window.IntersectionObserver) { nb.textContent = z.n; var io = new IntersectionObserver(function (q) { if (q.some(function (y) { return y.isIntersecting; })) { io.disconnect(); los(); } }, { threshold: .35 }); io.observe(b); } else los();
    ruhig.addEventListener && ruhig.addEventListener('change', function () { if (ruhig.matches) { ende(); kn.hidden = true; } });
  }
  function alle() { Array.prototype.slice.call(document.querySelectorAll('[data-film]')).forEach(function (e) { if (e.dataset.film !== 'da') { e.dataset.film = 'da'; einbau(e); } }); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', alle); else alle();
  window.FILM = { einbau: einbau, inhalt: inhalt, X: X };

  /* 书桌页面：页脚最前面放一个入口，点开是一张纸 */
  var S = window.SPIEL; if (!S || !zahlen(document.createElement('div'))) return;
  function auf() { var d = S.blatt('film-blatt', 'film-titel'); if (!d) return; d.innerHTML = '<div class="blatt-innen">' + S.zuKnopf() + '<h2 id="film-titel" class="titel" tabindex="-1">' + S.T(X.titel) + '</h2><div data-film="da"></div></div>'; d.showModal(); S.$('#film-titel', d).focus({ preventScroll: true }); einbau(S.$('[data-film]', d)); }
  S.beim(function () { var l = S.$('#haus .fuss .links'); if (!l || S.$('.film-auf', l)) return; var b = document.createElement('button'); b.type = 'button'; b.className = 'film-auf'; b.textContent = t(X.titel); b.addEventListener('click', auf); l.insertBefore(b, l.firstChild); });
})();
