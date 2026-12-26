/* 翻期：没有这个文件，页面照样能读、能点。有了它才有：亮暗、昨天前天、日历翻月、左右滑、主题里筛选和一直往下翻。 */
(function () {
  'use strict';
  var h = document.documentElement, s = h.dataset.s, W = h.dataset.wurzel, $ = function (q, e) { return (e || document).querySelector(q); }, $$ = function (q, e) { return [].slice.call((e || document).querySelectorAll(q)); };
  function setz(k, v) { try { localStorage.setItem('tisch.' + k, JSON.stringify(v)); } catch (e) {} }

  function alt(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }  /* 老页面（/archive/、Review）认的名字，一起记 */
  /* 语言、亮暗：和首页记在同一个地方 */
  document.addEventListener('click', function (e) { var a = e.target.closest('[data-sprache]'); if (a) { setz('sprache', a.dataset.sprache); alt('lang', a.dataset.sprache); if (location.hash) a.href += location.hash; } });
  var L = $('.lampe');
  function lampe() { var t = h.dataset.modus === 'nacht' ? L.dataset.hell : L.dataset.dunkel; L.setAttribute('aria-label', t); L.title = t; }
  if (L) { lampe(); L.addEventListener('click', function () { var m = h.dataset.modus === 'nacht' ? 'tag' : 'nacht'; h.dataset.modus = m; $('meta[name=theme-color]').content = m === 'nacht' ? '#14313a' : '#e4ebeb'; setz('modus', m); alt('kin-theme', m === 'nacht' ? 'dark' : 'light'); lampe(); }); }
  var unten = function () { h.classList.toggle('unten', scrollY > 40); document.body.classList.toggle('unten', scrollY > 40); }; addEventListener('scroll', unten, { passive: true }); unten();

  /* 中文标题在词和词之间换行，标点不到行首 */
  var KLEBT = /^(的|了|着|过|们|里|上|下|中|后|前|时|地|得|吗|呢|吧|等|年|月|日|个|条|家|款|张|天|万|亿|元|倍|岁|次|位|名|起|种|项|周|％|%)/, VORN = /^[，。：；、？！”’）》…%,.:;?!)-]/, HINTEN = /[“‘（《(-]$/;
  var GANZ = /^(英伟达|超级集群|前工程师|工程师|评估方|智能眼镜|智能电视|智能手机|空军上校|美国国防部|国防部|开放权重|出口管制|个人助手|语音模型|三维重建|立体声音轨|声音轨|网络防御|应用商店|椭圆曲线|公益基金|人工智能|智能体|大模型|小模型|机器人|超集群|人形机器人|自动驾驶|数据中心|开源模型|付费墙|转化率|搜索引擎|客服电话|荷兰法院|谷歌搜索|品牌系统|密码学|悬案|初级岗位)/;
  function woerter(g, x) { var l = Array.from(g.segment(x)), o = [], i = 0; while (i < x.length) { var m = GANZ.exec(x.slice(i)); if (m) { o.push(m[0]); i += m[0].length; continue; } var q = l.filter(function (w) { return w.index <= i && w.index + w.segment.length > i; })[0], e = q.index + q.segment.length, y = x.slice(i, e); for (var k = 1; k < y.length; k++) if (GANZ.test(x.slice(i + k))) { y = y.slice(0, k); break; } o.push(y); i += y.length; } return o; }
  function worte(wo) {
    if (s !== 'zh' || !window.Intl || !Intl.Segmenter) return; var g = new Intl.Segmenter('zh', { granularity: 'word' }); h.classList.add('wort');
    $$('.titel a, a .titel, .auftritt h1', wo).forEach(function (a) {
      var n = a.lastChild; if (!n || n.nodeType !== 3 || !/[\u4e00-\u9fff]/.test(n.data)) return; var f = document.createDocumentFragment(), alt = '';
      woerter(g, n.data).forEach(function (x) { if (alt && !VORN.test(x) && !HINTEN.test(alt) && !KLEBT.test(x) && !/[\d.]$/.test(alt) && !(/[A-Za-z]$/.test(alt) && /^[A-Za-z\d]/.test(x)) && !/\s$/.test(alt) && !/^\s/.test(x) && !(alt.length === 1 && /[\u4e00-\u9fff]/.test(alt))) f.appendChild(document.createElement('wbr')); f.appendChild(document.createTextNode(x)); alt = x; });
      a.replaceChild(f, n);
    });
  }
  worte();

  /* 昨天、前天：照读者今天的日期（柏林）算，网页本身不变 */
  var heute = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Berlin', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date()), REL = { zh: ['今天', '昨天', '前天'], de: ['heute', 'gestern', 'vorgestern'], en: ['today', 'yesterday', 'two days ago'] }[s];
  function rel(wo) { $$('time[data-rel]', wo).forEach(function (t) { var n = Math.round((Date.parse(heute) - Date.parse(t.getAttribute('datetime'))) / 864e5); if (REL[n] && !$('i', t)) { var i = document.createElement('i'); i.textContent = REL[n]; t.appendChild(i); } }); }
  rel();
  $$('[data-woche]').forEach(function (b) { var n = Math.floor((Date.parse(heute) - Date.parse(b.dataset.woche)) / 6048e5), w = { zh: ['这周', '上周'], de: ['diese Woche', 'letzte Woche'], en: ['this week', 'last week'] }[s][n]; if (w) { var i = document.createElement('i'); i.textContent = w; b.setAttribute('data-rel', ''); b.appendChild(i); } });
  /* 上周整个没有报：在那条说明前面直说 */
  (function () { var b = $$('[data-woche]'), d = $('.heftliste .luecke'), v = new Date(Date.parse(heute) - ((new Date(heute).getUTCDay() + 6) % 7 + 7) * 864e5).toISOString().slice(0, 10); if (b.length && d && b[0].dataset.woche >= v && !b.some(function (x) { return x.dataset.woche === v; })) { var g = document.createElement('b'); g.textContent = { zh: '上周没有出报。', de: 'Letzte Woche gab es keine Ausgabe. ', en: 'There was no edition last week. ' }[s]; d.insertBefore(g, d.firstChild); } })();

  /* 日历：所有有报的日子在 tag/tage.json 里，能一个月一个月翻 */
  var tage = null, kopfT = new Intl.DateTimeFormat({ zh: 'zh-CN', de: 'de-DE', en: 'en-GB' }[s], { timeZone: 'UTC', month: 'long', year: 'numeric' }), tagT = new Intl.DateTimeFormat({ zh: 'zh-CN', de: 'de-DE', en: 'en-GB' }[s], { timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long' });
  function male(k, m) {
    var j = +m.slice(0, 4), n = +m.slice(5), z = new Date(Date.UTC(j, n, 0)).getUTCDate(), v = (new Date(Date.UTC(j, n - 1, 1)).getUTCDay() + 6) % 7, x = '', da = {}, M = tage.map(function (t) { return t.slice(0, 7); }).filter(function (t, i, l) { return l.indexOf(t) === i; }), p = M.indexOf(m); tage.forEach(function (t) { da[t] = 1; });
    for (var i = 0; i < Math.ceil((v + z) / 7) * 7; i++) { var d = i - v + 1, t = m + '-' + ('0' + d).slice(-2); x += (i % 7 ? '' : '<tr>') + (d < 1 || d > z ? '<td></td>' : da[t] ? '<td><a href="' + W + (s === 'de' ? '' : s + '/') + 'tag/' + t + '/" aria-label="' + tagT.format(new Date(t)) + '"' + (t === k.dataset.jetzt ? ' aria-current="page"' : '') + '>' + d + '</a></td>' : '<td><span>' + d + '</span></td>') + (i % 7 === 6 ? '</tr>' : ''); }
    $('tbody', k).innerHTML = x; $('.kal-kopf b', k).textContent = kopfT.format(new Date(m + '-01')); k.dataset.monat = m; var f = $('.kal-hilfe', k), vor = M[p - 1], n0 = vor ? (j - vor.slice(0, 4)) * 12 + n - vor.slice(5) - 1 : 0; f.dataset.t = f.dataset.t || f.textContent; f.textContent = f.dataset.t + (n0 > 0 ? ' ' + { zh: '再往前翻是', de: 'Davor kommt ', en: 'Before this comes ' }[s] + kopfT.format(new Date(vor + '-01')) + { zh: '，中间没有报。', de: ', dazwischen gab es keine.', en: ', with none in between.' }[s] : '');
    [['.kal-z', p - 1], ['.kal-v', p + 1]].forEach(function (q) { var b = $(q[0], k); b.hidden = false; b.disabled = !M[q[1]]; b.onclick = function () { male(k, M[q[1]]); }; });
  }
  function kalender() { $$('.kal').forEach(function (k) { male(k, k.dataset.monat); }); }
  if ($('.kal')) fetch(W + 'tag/tage.json').then(function (r) { return r.json(); }).then(function (d) { tage = d.tage; kalender(); }).catch(function () {});

  /* 手机：点底下的日期，日历从下面升上来 */
  var mitte = $('.pille .mitte'), blatt; if (mitte && $('.kal') && window.HTMLDialogElement) mitte.addEventListener('click', function (e) {
    if (mitte.getAttribute('href') !== '#kalender' || innerWidth > 760) return; e.preventDefault();
    if (!blatt) { blatt = document.createElement('dialog'); blatt.className = 'kal-blatt'; blatt.setAttribute('aria-label', { zh: '日历', de: 'Kalender', en: 'Calendar' }[s]); var k = $('.kal').cloneNode(true), b = document.createElement('button'); b.type = 'button'; b.className = 'zu-knopf'; b.textContent = { zh: '关上', de: 'Schließen', en: 'Close' }[s]; b.onclick = function () { blatt.close(); }; k.appendChild(b); blatt.appendChild(k); document.body.appendChild(blatt); blatt.addEventListener('click', function (q) { if (q.target === blatt) blatt.close(); }); if (tage) male(k, k.dataset.monat); }
    blatt.showModal();
  });

  /* 左右滑、左右键：前一期、后一期 */
  function geh(k) { var a = $('.pille a.' + k); if (a) { location.href = a.href; return true; } }
  var S = null, H = $('main'); if ($('.pille')) {
    addEventListener('touchstart', function (e) { var t = e.touches[0]; S = e.touches.length === 1 && t.clientX > 24 && t.clientX < innerWidth - 24 && !e.target.closest('dialog,input,.pille,.fussleiste') ? { x: t.clientX, y: t.clientY, z: Date.now() } : null; }, { passive: true });
    addEventListener('touchmove', function (e) { if (!S) return; var x = e.touches[0].clientX - S.x, y = e.touches[0].clientY - S.y; if (!S.q && Math.abs(y) > 12 && Math.abs(y) > Math.abs(x) * .7) { S = null; H.style.transform = ''; return; } if (Math.abs(x) > 14 && Math.abs(x) > Math.abs(y) * 1.6) S.q = 1; if (S.q) { h.classList.add('zieht'); H.style.transform = 'translateX(' + ($('.pille a.' + (x > 0 ? 'z' : 'v')) ? x * .5 : x * .12) + 'px)'; } }, { passive: true });
    addEventListener('touchend', function (e) { h.classList.remove('zieht'); if (!S || !S.q) { S = null; return; } var x = e.changedTouches[0].clientX - S.x; S = null; if (Math.abs(x) > 70 && geh(x > 0 ? 'z' : 'v')) { H.style.opacity = .35; return; } H.style.transform = ''; });
    addEventListener('touchcancel', function () { S = null; h.classList.remove('zieht'); H.style.transform = ''; });
    addEventListener('keydown', function (e) { if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || $('dialog[open]') || /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return; if (e.key === 'ArrowLeft') geh('z'); if (e.key === 'ArrowRight') geh('v'); });
    addEventListener('pageshow', function () { H.style.transform = H.style.opacity = ''; });
  }

  /* 链接指到收起来的那条：先把它打开 */
  function ziel() { var e = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1))), d = e && e.closest('details'); if (d && !d.open) { d.open = true; e.scrollIntoView(); } }
  addEventListener('hashchange', ziel); ziel();

  /* 主题：按版筛选；翻到底自动接上下一页 */
  var F = $('.filter'), wahl = ''; function filtern() { $$('.strecke .stunde').forEach(function (g) { var n = 0; $$('.stueck', g).forEach(function (m) { var a = !wahl || m.dataset.fach === wahl; m.hidden = !a; m.style.display = a ? '' : 'none'; n += a; }); g.style.display = n ? '' : 'none'; }); }
  if (F) { F.hidden = false; F.addEventListener('click', function (e) { var b = e.target.closest('button'); if (!b) return; wahl = b.dataset.f; $$('button', F).forEach(function (q) { q.setAttribute('aria-pressed', q === b); }); filtern(); }); }
  function weiter() {
    var a = $('.weiter-laden'); if (!a || !window.IntersectionObserver || !window.DOMParser) return;
    new IntersectionObserver(function (l, o) {
      if (!l[0].isIntersecting) return; o.disconnect(); fetch(a.href).then(function (r) { if (!r.ok) throw 0; return r.text(); }).then(function (t) {
        var d = new DOMParser().parseFromString(t, 'text/html'), z = $('.strecke'), basis = a.href, frei = document.createElement('div');
        $$('.strecke [href], .strecke [src], .weiter-laden', d).forEach(function (e) { ['href', 'src'].forEach(function (k) { if (e.getAttribute(k)) e.setAttribute(k, new URL(e.getAttribute(k), basis).href); }); });
        $$('.strecke .stunde', d).forEach(function (g) { frei.appendChild(document.importNode(g, true)); }); worte(frei); rel(frei); while (frei.firstChild) z.appendChild(frei.firstChild);
        var n = $('.weiter-laden', d), p = a.closest('p'); if (n) p.replaceChildren(document.importNode(n, true)); else p.remove(); filtern(); weiter();
      }).catch(function () {});
    }, { rootMargin: '900px' }).observe(a);
  }
  weiter();
})();
