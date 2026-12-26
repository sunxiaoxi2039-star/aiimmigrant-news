/* 省钱：没有这个文件，两张表照样能读全。有了它才有：搜、筛、排序、手机上一行一家点开、盖章。盖章只存在读者自己的设备上。 */
(function () {
  'use strict';
  var $ = function (q, e) { return (e || document).querySelector(q); }, $$ = function (q, e) { return [].slice.call((e || document).querySelectorAll(q)); }, W = JSON.parse($('#worte').textContent), H = document.documentElement;
  function lies() { try { return JSON.parse(localStorage.getItem('tisch.geholt')) || {}; } catch (e) { return {}; } }
  function merk(v) { try { localStorage.setItem('tisch.geholt', JSON.stringify(v)); } catch (e) {} }
  var da = lies(), norm = function (x) { return x.toLowerCase().normalize('NFKC').trim(); };

  /* 搜和筛 */
  var L = {}; $$('.leiste').forEach(function (l) {
    var ziel = document.getElementById(l.dataset.fuer), I = $('input', l), an = [], hilfe = $('.hilfe', l), leer = ziel.parentNode.querySelector('.nichts'), Z = $$('[data-s]', ziel); l.hidden = false;
    function passt(z, w, G) { var k = (z.dataset.f || '').split(' '); return G.every(function (g) { return g === 'rest' ? !da[z.id] : k.indexOf(g) >= 0; }) && w.every(function (x) { return z.dataset.s.indexOf(x) >= 0; }); }
    /* 几个筛选能一起开；只能选其一的（哪国的、日常还是写程序）互相替换 */
    var EINS = [['eu', 'cn', 'us'], ['alltag', 'code']]; function schalte(f) {
      if (!f) an = []; else if (an.indexOf(f) >= 0) an = an.filter(function (x) { return x !== f; }); else { var g = EINS.filter(function (x) { return x.indexOf(f) >= 0; })[0] || []; an = an.filter(function (x) { return g.indexOf(x) < 0; }).concat(f); }
      $$('.wahl', l).forEach(function (q) { q.setAttribute('aria-pressed', q.dataset.f ? an.indexOf(q.dataset.f) >= 0 : !an.length); });
    }
    function los() {
      var w = norm(I.value).split(/\s+/).filter(Boolean), n = 0; Z.forEach(function (z) { var a = passt(z, w, an); z.hidden = !a; n += a; }); leer.hidden = !!n;
      $$('.gruppe', ziel).forEach(function (g) { g.hidden = !$('.gabe:not([hidden])', g); }); hilfe.textContent = '';
      if (an.indexOf('ohne') >= 0) { var s = Z.filter(function (z) { return !z.hidden; }), k = s.filter(function (z) { return / klar/.test(z.dataset.f); }).length; hilfe.textContent = W.karte_h.replace('{a}', k).replace('{b}', s.length - k); }
      if (L['t-api'] && l.dataset.fuer === 't-abos' && w.length) { var m = L['t-api'].zaehl(w); if (m) { var a = document.createElement('a'); a.href = '#api'; a.textContent = W.auch_api.replace('{n}', m); a.onclick = function () { L['t-api'].setz(I.value); }; hilfe.appendChild(a); } }
    }
    I.addEventListener('input', los); I.addEventListener('keydown', function (e) { if (e.key === 'Enter') I.blur(); if (e.key === 'Escape') { I.value = ''; los(); } });
    l.addEventListener('click', function (e) { var b = e.target.closest('.wahl'); if (!b) return; schalte(b.dataset.f); los(); });
    L[l.dataset.fuer] = { los: los, setz: function (x) { I.value = x; schalte(''); los(); }, zaehl: function (w) { return Z.filter(function (z) { return passt(z, w, []); }).length; } };
  });

  /* 点表头排序：再点一下反过来；没有数字的排在后面 */
  $$('.tabelle table').forEach(function (t) {
    var B = $('tbody', t); $$('.sort', t).forEach(function (b) { b.disabled = false; b.addEventListener('click', function () {
      var th = b.closest('th'), auf = th.getAttribute('aria-sort') !== 'ascending', k = b.dataset.k, r = auf ? 1 : -1; $$('th', t).forEach(function (h) { h.removeAttribute('aria-sort'); }); th.setAttribute('aria-sort', auf ? 'ascending' : 'descending');
      $$('tr', B).sort(function (x, y) { x = x.dataset[k]; y = y.dataset[k]; if (k === 'name') return r * x.localeCompare(y, H.lang); if (x === '' || y === '') return (x === '') - (y === ''); return r * (x - y); }).forEach(function (z) { B.appendChild(z); });
    }); });
  });

  /* 手机：一行一家，点开看 */
  function auf(z, an) { z.classList.toggle('offen-zeile', an); $('.auf', z).setAttribute('aria-expanded', an); }
  $$('.auf').forEach(function (b) { var z = b.closest('tr,.gabe'); b.hidden = false; b.addEventListener('click', function () { auf(z, !z.classList.contains('offen-zeile')); }); });
  function hoehe() { if (innerWidth <= 760) $$('.tabelle tbody tr,.gabe').forEach(function (z) { var k = $('.wer,h3', z); if (!z.hidden) $('.auf', z).style.setProperty('--zu', k.offsetTop + k.offsetHeight + 12 + 'px'); }); }
  hoehe(); addEventListener('resize', hoehe); if (document.fonts) document.fonts.ready.then(hoehe);
  function ziel() { var z = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1))); if (z && $('.auf', z)) { if (z.hidden) $$('.leiste').forEach(function (l) { L[l.dataset.fuer].setz(''); }); auf(z, true); z.scrollIntoView(); } }
  addEventListener('hashchange', ziel); document.addEventListener('click', function (e) { var a = e.target.closest('a[href^="#"]'); if (a && a.hash === location.hash) ziel(); }); ziel();

  /* 盖章 */
  var hilfe = $('.stempelhilfe'); function zahl() { var n = $$('.gabe.da').length; $('b', hilfe).textContent = n ? W.g_zahl.replace('{n}', n) : ''; }
  function zeig() { $$('.gabe').forEach(function (g) { var an = !!da[g.id]; g.classList.toggle('da', an); var b = $('.stempeln', g); b.dataset.leer = b.dataset.leer || b.textContent; b.textContent = an ? b.dataset.da : b.dataset.leer; b.setAttribute('aria-pressed', an); }); zahl(); }
  if (hilfe) {
    hilfe.hidden = false; $$('.stempeln').forEach(function (b) { b.hidden = false; b.addEventListener('click', function () { var g = b.closest('.gabe'); da = lies(); if (da[g.id]) delete da[g.id]; else { da[g.id] = 1; b.classList.add('frisch'); setTimeout(function () { b.classList.remove('frisch'); }, 400); } merk(da); zeig(); }); });
    zeig(); addEventListener('storage', function (e) { if (e.key === 'tisch.geholt') { da = lies(); zeig(); } });
  }
})();
