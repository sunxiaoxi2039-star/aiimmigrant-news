/* 好玩的几样共用的底子：认页面、存东西、弹层、一句提示。要排在 haus.js 前面。
   haus.js 一行不用改：它每画完一次，这里就看一眼，该挂按钮的地方挂上。 */
(function () {
  'use strict';
  var html = document.documentElement, D = window.DATEN, haus = document.getElementById('haus'); if (!D || !haus || !window.MutationObserver) return;
  var $ = function (q, e) { return (e || document).querySelector(q); }, $$ = function (q, e) { return Array.prototype.slice.call((e || document).querySelectorAll(q)); };
  function s() { return html.dataset.s || 'en'; }
  function nacht() { return html.dataset.modus === 'nacht'; }
  function esc(x) { return String(x == null ? '' : x).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function t(o, w) { var x = o ? typeof o === 'string' ? o : o[s()] || '' : ''; return w ? x.replace(/\{(\w+)\}/g, function (g, k) { return w[k] != null ? w[k] : g; }) : x; }
  function T(o, w) { return esc(t(o, w)); }

  /* ---------- 存在这台设备上。钥匙都用 tisch. 开头，「清空这台设备上的记录」会一起清掉 ---------- */
  var geht = false, kopf = {}; try { localStorage.setItem('tisch.probe', '1'); geht = localStorage.getItem('tisch.probe') === '1'; localStorage.removeItem('tisch.probe'); } catch (e) {}
  function lies(k, sonst) { if (!geht) return k in kopf ? JSON.parse(kopf[k]) : sonst; try { var v = JSON.parse(localStorage.getItem('tisch.' + k)); return v == null ? sonst : v; } catch (e) { return sonst; } }
  function setz(k, v) { var x = JSON.stringify(v); if (!geht) { kopf[k] = x; return false; } try { localStorage.setItem('tisch.' + k, x); return true; } catch (e) { return false; } }
  function weg(k) { delete kopf[k]; try { localStorage.removeItem('tisch.' + k); } catch (e) {} }

  /* ---------- 新闻 ---------- */
  var M = {}; [D.heute.aufmacher].concat(D.heute.wichtig, D.heute.zeitleiste, D.europa.meldungen, D.hitze.top10.map(function (x) { return x.meldung; })).forEach(function (m) { if (m) M[m.id] = m; });
  function hash() { var h = ''; try { h = decodeURIComponent(location.hash.slice(1)); } catch (e) {} var n = /^n-(.+)$/.exec(h); return n ? ['heute', n[1]] : h.replace(/[?&].*$/, '').split('/'); }  /* #n-编号 是分享出去的写法，#heute/编号 是站里点开的写法 */
  function offen() { /* 现在开着的那条新闻。往期里找出来的不在今天的数据里，就从页面上读 */
    var b = $('#haus .blatt'), id = hash()[1]; if (!b || !b.open || !id || id.indexOf('karte-') === 0 || !$('.blatt-text', b)) return null; if (Object.prototype.hasOwnProperty.call(M, id)) return M[id];
    var gemerkt = lies('merk', {})[id]; if (gemerkt && gemerkt.titel) return gemerkt;
    var x = function (q) { var e = $(q, b); return e ? e.textContent.replace(/[\u00a0\u2060]/g, function (c) { return c === '\u00a0' ? ' ' : ''; }).trim() : ''; }, ti = x('#blatt-titel'), z = $('.meta time', b); if (!ti) return null;
    return { id: id, titel: ti, satz: x('.blatt-text>.satz'), quelle: x('.meta b'), zeit_utc: z ? z.getAttribute('datetime') : '', thema: '', themen: [], fremd: 1 };
  }
  function quelle(m) { return m.quelle && !/[\u4e00-\u9fff]/.test(m.quelle) ? m.quelle : t(m.quelle_name) || m.quelle || ''; }
  function basis() { var o = window.OPTIONEN && window.OPTIONEN.basis; if (o) return o; return /^https?:$/.test(location.protocol) && !/^(localhost|127\.|\[::1)/.test(location.hostname) ? location.href.split(/[?#]/)[0] : 'https://news.aiimmigrant.de/'; }
  function adresse(m) { /* 和 haus.js 里「分享」用的网址同一个写法 */
    var o = window.OPTIONEN || {}, l = s(); if (/^\//.test(o.seite || '')) return new URL(o.seite.replace('{id}', encodeURIComponent(m.id)), basis()).href; if (o.seite) return basis().replace(/\/$/, '') + (l === 'de' ? '' : '/' + l) + o.seite.replace('{id}', encodeURIComponent(m.id)); return basis() + '?sprache=' + l + (window.OPTIONEN ? '#n-' : '#heute/') + m.id;  /* 多带一个语言：中文海报扫开就是中文 */
  }
  function knapp(o) { return t(o).split(/ & | und | and |与|和/)[0]; }

  /* ---------- 弹层：和详情那张纸同一副样子，但放在 #haus 外面，换语言、换亮暗都不会被冲掉 ---------- */
  function blatt(k, titelId) {
    var d = document.createElement('dialog'), vorher = document.activeElement; if (!d.showModal) return null; d.className = 'blatt spielblatt ' + k; d.setAttribute('aria-labelledby', titelId);
    ['touchstart', 'touchend'].forEach(function (x) { d.addEventListener(x, function (e) { e.stopPropagation(); }, { passive: true }); });  /* 底下那张纸认「往右划就关」，别连它一起关了 */
    d.addEventListener('click', function (e) { if (e.target === d || e.target.closest('[data-spiel=zu]')) d.close(); });
    d.addEventListener('close', function () { d.remove(); if (vorher && vorher.isConnected) vorher.focus({ preventScroll: true }); });
    document.body.appendChild(d); return d;
  }
  function zuKnopf() { return '<div class="zu-leiste"><button type="button" class="zu" data-spiel="zu" aria-label="' + T(D.ui.kopf.schliessen) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg><span>' + T(D.ui.kopf.zurueck) + '</span></button></div>'; }

  /* ---------- 一句提示。浮在最上面那张弹层里，不然会被盖住 ---------- */
  var uhr; function sag(x, rueck) {
    var l = $$('dialog[open]'), wo = l[l.length - 1] || document.body, e = $('.spielwort', wo); if (!e) { $$('.spielwort').forEach(function (y) { y.remove(); }); e = document.createElement('div'); e.className = 'meldung spielwort'; e.setAttribute('role', 'status'); wo.appendChild(e); void e.offsetWidth; }
    e.innerHTML = '<span>' + esc(x) + '</span>'; if (rueck) { var b = document.createElement('button'); b.type = 'button'; b.textContent = t(D.ui.meins.rueckgaengig); b.addEventListener('click', function () { e.classList.remove('da'); rueck(); }); e.appendChild(b); }
    e.classList.add('da'); clearTimeout(uhr); uhr = setTimeout(function () { e.classList.remove('da'); }, rueck ? 7000 : 3200);
  }
  function kopiere(x, gut) {
    var ok = function () { sag(gut || t(D.ui.meins.kopiert)); }, alt = function () { var l = $$('dialog[open]'), a = document.createElement('textarea'), g = false; a.value = x; a.style.cssText = 'position:fixed;top:0;left:0;opacity:0'; (l[l.length - 1] || document.body).appendChild(a); a.select(); try { g = document.execCommand('copy'); } catch (e) {} a.remove(); if (g) ok(); else sag(t(D.ui.meins.kopieren_ging_nicht)); };
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(x).then(ok, alt); else alt();
  }
  function teile(d, sonst) { /* 手机弹出系统的分享，电脑复制名字加链接 */ var alles = (d.text ? d.text + '\n' : '') + d.url;
    if (navigator.share && matchMedia('(pointer: coarse)').matches) navigator.share(d).catch(function (e) { if (!e || e.name !== 'AbortError') kopiere(alles, sonst); }); else kopiere(alles, sonst);
  }

  /* ---------- 页面每画完一次，就叫一遍大家 ---------- */
  var leute = [], wach;
  function runde() { wach.disconnect(); leute.forEach(function (f) { try { f(); } catch (e) { if (window.console) console.error(e); } }); wach.observe(haus, { childList: true, subtree: true }); }
  wach = new MutationObserver(runde); wach.observe(haus, { childList: true, subtree: true });
  function beim(f) { leute.push(f); }
  /* 往页面中间塞一段，会把下面的东西顶下去。记住读者眼前那一块，塞完挪回来 */
  function halten(f) { var o = document.elementFromPoint(innerWidth / 2, 140), a = o && o.closest('section,article'), z = document.getElementById(hash()[1] || ''), e = z && Math.abs(z.getBoundingClientRect().top) < 140 ? z : a, v = e && e.getBoundingClientRect().top; f(); if (e && e.isConnected && window.scrollY > 0) { var n = e.getBoundingClientRect().top - v; if (Math.abs(n) > 1) scrollBy({ top: n, behavior: 'instant' }); } }

  /* ---------- 自己的地址：#meins/regal、#meins/kalender、#meins/p…。haus.js 不认得，先接过来，等页面画好再走过去 ---------- */
  var ziele = [], wartet = null;
  function abfangen() { var h = hash(), z = h[1] || ''; if (h[0] !== 'meins' || !z) return; ziele.forEach(function (q) { if (!wartet && q.passt.test(z) && !document.getElementById(z)) { wartet = { f: q.f, z: z }; history.replaceState(history.state, '', location.href.split('#')[0] + '#meins'); } }); if (wartet) setTimeout(function () { var w = wartet; wartet = null; if (w) w.f(w.z); }, 60); }
  addEventListener('hashchange', abfangen);  /* 这个脚本排在 haus.js 前面，所以先轮到它 */
  function ziel(passt, f) { ziele.push({ passt: passt, f: f }); abfangen(); }
  function hin(id) { var e = document.getElementById(id); if (e) e.scrollIntoView(); }

  var ruhig = matchMedia('(prefers-reduced-motion: reduce)');
  window.SPIEL = { $: $, $$: $$, s: s, t: t, T: T, esc: esc, nacht: nacht, geht: geht, lies: lies, setz: setz, weg: weg, M: M, offen: offen, quelle: quelle, basis: basis, adresse: adresse, knapp: knapp, blatt: blatt, zuKnopf: zuKnopf, sag: sag, kopiere: kopiere, teile: teile, beim: beim, halten: halten, ziel: ziel, hin: hin, hash: hash, ruhig: function () { return ruhig.matches; } };
})();
