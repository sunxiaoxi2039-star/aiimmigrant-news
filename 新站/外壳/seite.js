/* 每条新闻自己的网页、关于页、404：字和图都已经印好了，这里只管按钮。存东西的名字和书桌（haus.js）一样，两边看见的是同一份收藏。 */
(function () {
  'use strict';
  var html = document.documentElement, s = html.dataset.s, S = window.SU || {}, k = document.getElementById('meldung'), D = k ? JSON.parse(k.textContent) : null, m = D && D.m;
  var $ = function (q, w) { return (w || document).querySelector(q); }, $$ = function (q) { return Array.from(document.querySelectorAll(q)); };
  function lies(n, sonst) { try { var x = JSON.parse(localStorage.getItem('tisch.' + n)); return x == null ? sonst : x; } catch (e) { return sonst; } }
  function setz(n, w) { try { localStorage.setItem('tisch.' + n, JSON.stringify(w)); } catch (e) {} }
  var uhr; function sag(x) { var e = $('.meldung'); e.textContent = x; e.classList.add('da'); clearTimeout(uhr); uhr = setTimeout(function () { e.classList.remove('da'); }, 2800); }
  function kopiere(x, ok) {
    var gut = function () { sag(ok || S.kopiert); }, alt = function () { var a = document.createElement('textarea'); a.value = x; a.style.cssText = 'position:fixed;top:0;opacity:0'; document.body.appendChild(a); a.select(); var g = false; try { g = document.execCommand('copy'); } catch (e) {} a.parentNode.removeChild(a); g ? gut() : sag(S.ging_nicht); };
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(x).then(gut, alt); else alt();
  }
  function licht(n) {
    html.dataset.modus = n; $('meta[name=theme-color]').content = n === 'nacht' ? '#14313a' : '#e4ebeb';
    $$('img[data-bild]').forEach(function (i) { i.src = i.src.replace(/\/bilder\/(tag|nacht)\//, '/bilder/' + n + '/'); });
    var b = $('.lampe'), w = n === 'nacht' ? S.hell : S.dunkel; if (b && w) { b.title = w; b.setAttribute('aria-label', w); }
  }
  function gemerkt() { return lies('gemerkt', []); }
  function zeigMerken() { var l = gemerkt(); $$('[data-tu=merken]').forEach(function (b) { var an = l.indexOf(b.dataset.id) >= 0; b.setAttribute('aria-pressed', an); if (b.dataset.wort) b.textContent = an ? S.gemerkt : S.merken; else b.setAttribute('aria-label', an ? S.nicht_mehr_merken : S.merken); }); }
  function fehlerText(f) { var a = $('[data-fehler]', f), x = decodeURIComponent(a.dataset.leer.split('&body=')[1] || ''), i = x.indexOf('\n'), was = $('textarea', f).value.trim(); return x.slice(0, i + 1) + was + x.slice(i + 1); }
  function fotoZu() { var g = $('.gross-blatt'); if (!g || !g.open) return; if (history.state && history.state.foto) history.back(); else g.close(); }
  var TU = {
    licht: function () { var n = html.dataset.modus === 'nacht' ? 'tag' : 'nacht'; setz('modus', n); try { localStorage.setItem('kin-theme', n === 'nacht' ? 'dark' : 'light'); } catch (e) {} licht(n); },
    sprung: function (b, e) { e.preventDefault(); $('#inhalt').focus(); },
    zurueck: function (b, e) { var r = ''; try { r = document.referrer && new URL(document.referrer).origin; } catch (x) {} if (r === location.origin && history.length > 1) { e.preventDefault(); history.back(); } },
    merken: function (b) { if (!m || b.dataset.id !== m.id) return; var l = gemerkt(), i = l.indexOf(m.id), M = lies('merk', {}); if (i < 0) { l.unshift(m.id); M[m.id] = m; } else { l = l.filter(function (x) { return x !== m.id; }); M[m.id] = undefined; } setz('gemerkt', l); setz('merk', M); zeigMerken(); sag(i < 0 ? S.gemerkt : S.nicht_mehr_merken); },
    teilen: function () { var kop = function () { kopiere(D.url, S.link_kopiert); }; if (navigator.share && matchMedia('(pointer: coarse)').matches) navigator.share({ title: m.titel[s], text: m.titel[s], url: D.url }).catch(function (e) { if (!e || e.name !== 'AbortError') kop(); }); else kop(); },
    link: function () { kopiere(D.url, S.link_kopiert); },
    'an-ki': function () { var p = $('.fuer-ki'); p.hidden = false; $('.prompt', p).textContent = D.ki; kopiere(D.ki); },
    'fehler-kopieren': function (b) { kopiere(fehlerText(b.closest('.fehler-form')), S.kopiert); },
    foto: function (b) {
      var fig = b.closest('figure'), i = $('img', fig), g = $('.gross-blatt');
      if (!g) { g = document.createElement('dialog'); g.className = 'gross-blatt'; g.setAttribute('aria-label', S.gross); document.body.appendChild(g); g.addEventListener('cancel', function (e) { e.preventDefault(); fotoZu(); }); g.addEventListener('click', function (e) { if (e.target === g || e.target.classList.contains('gross-innen')) fotoZu(); }); }
      g.innerHTML = '<div class="gross-innen"><button type="button" class="gross-zu" data-tu="foto-zu"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button><figure><div class="lupe-rahmen"></div><figcaption><p></p><p class="nachweis"></p><p class="ziehen"></p></figcaption></figure></div>';
      var n = new Image(), p = g.querySelectorAll('figcaption p'), w = $('.nachweis', fig); n.src = i.currentSrc || i.src; n.alt = i.alt; n.dataset.tu = 'foto-nah'; $('.lupe-rahmen', g).appendChild(n); $('.gross-zu', g).setAttribute('aria-label', S.zu); p[0].textContent = i.alt; if (w) p[1].innerHTML = w.innerHTML; p[2].textContent = S.ziehen;
      g.showModal(); $('.gross-zu', g).focus(); try { history.pushState({ foto: 1 }, ''); } catch (e) {}
    },
    'foto-zu': fotoZu,
    'foto-nah': function (b, e) { var w = b.parentNode, q = b.getBoundingClientRect(), x = (e.clientX - q.left) / q.width, y = (e.clientY - q.top) / q.height; if (b.classList.toggle('nah')) { w.scrollLeft = x * b.offsetWidth - w.clientWidth / 2; w.scrollTop = y * b.offsetHeight - w.clientHeight / 2; } }
  };
  var rollt = function () { html.classList.toggle('unten', window.scrollY > 60); }; addEventListener('scroll', rollt, { passive: true }); rollt();
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-tu]'); if (b && TU[b.dataset.tu]) return TU[b.dataset.tu](b, e);
    var a = e.target.closest('a[data-sprach]'); if (a) { setz('sprache', a.dataset.sprach); try { localStorage.setItem('lang', a.dataset.sprach); } catch (x) {} return; }
    a = e.target.closest('a[href]'); if (a && a.origin === location.origin && !/^#/.test(a.getAttribute('href'))) { setz('sprache', s); try { localStorage.setItem('lang', s); } catch (x) {} }  /* 后退回来的德语页，点导航还是德语 */
  });
  document.addEventListener('input', function (e) { var f = e.target.closest('.fehler-form'); if (!f) return; var a = $('[data-fehler]', f); a.href = a.dataset.leer.split('&body=')[0] + '&body=' + encodeURIComponent(fehlerText(f)); });
  document.addEventListener('keydown', function (e) { if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !/^(input|textarea|select)$/i.test(e.target.tagName) && !$('dialog[open]')) { var a = $('.such-knopf'); if (a) { e.preventDefault(); location.href = a.href; } } });
  addEventListener('popstate', function () { var g = $('.gross-blatt'); if (g && g.open) g.close(); });
  var y0 = null, dy = 0;
  document.addEventListener('touchstart', function (e) { var g = $('.gross-blatt'); y0 = g && g.open && !$('.nah', g) && e.touches.length === 1 ? e.touches[0].clientY : null; dy = 0; }, { passive: true });
  document.addEventListener('touchmove', function (e) { if (y0 == null) return; dy = Math.max(0, e.touches[0].clientY - y0); $('.gross-innen').style.transform = dy ? 'translateY(' + dy + 'px)' : ''; if (dy) e.preventDefault(); }, { passive: false });
  document.addEventListener('touchend', function () { if (y0 == null) return; y0 = null; if (dy > 90) fotoZu(); else $('.gross-innen').style.transform = ''; }, { passive: true });
  addEventListener('storage', zeigMerken); addEventListener('pageshow', zeigMerken);

  $$('[data-fehler]').forEach(function (a) { a.dataset.leer = a.href; });
  if (html.dataset.modus === 'nacht') licht('nacht');
  zeigMerken();
  if (m) { var g = lies('gelesen', []); if (g.indexOf(m.id) < 0) { g.push(m.id); setz('gelesen', g.slice(-500)); }
    var x = m.alt_id || (/^a-[0-9a-f]{12}$/.test(m.id) ? m.id.slice(2) : ''); if (x) try { var l = JSON.parse(localStorage.getItem('kin-read')) || []; if (l.indexOf(x) < 0) { l.push(x); localStorage.setItem('kin-read', JSON.stringify(l.slice(-500))); } } catch (e) {} }
})();
