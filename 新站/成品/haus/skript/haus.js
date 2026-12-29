/* 整站的骨架：四个入口、详情、收藏、关注、提示词。文字全部来自 daten.js，这里不写新闻也不写界面文字。 */
(function () {
  'use strict';
  var html = document.documentElement, haus = document.getElementById('haus'), D = window.DATEN;
  if (!D) { haus.innerHTML = '<p class="ohne">daten.js?</p>'; return; }
  var U = D.ui, W = window.WORTE, R = window.REVIEW, O = window.OPTIONEN || {}, V = window.VORDRUCK, WU = O.wurzel || '', SEITEN = ['heute', 'europa', 'hitze', 'meins', 'suche'], s = html.dataset.s;
  var $ = function (q, e) { return (e || document).querySelector(q); }, $$ = function (q, e) { return Array.prototype.slice.call((e || document).querySelectorAll(q)); };

  /* ---------- 小工具 ---------- */
  function esc(x) { return String(x == null ? '' : x).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function t(o, w) { var x = o ? (typeof o === 'string' ? o : o[s]) || '' : ''; return w ? x.replace(/\{(\w+)\}/g, function (g, k) { return w[k] != null ? w[k] : g; }) : x; }
  function T(o, w) { return esc(t(o, w)); }
  /* 中文标题按意思换行：整句先切成词，每两个词之间记一个代价（-1 标点后面，一定分；0 随便分；越大越不该分；9 不许分），再让每个小句分成 4 到 8 个字一组，总代价最小。德语长词交给浏览器按音节断 */
  var teiler = null, HAN = /^[\u4e00-\u9fff]+$/, KLEBT = /^(的|了|着|过|们|里|上|下|中|后|前|时|地|得|吗|呢|吧|等)$/, STUECK = /^[一二两三四五六七八九十几半多这那每各某百千\d]+(个|位|项|只|条|家|种|次|台|款|张|份|件|名|场|天|年|月|周|倍|元|亿|万|分钟|小时)$/,
    TUT = /^([在要想把被将会能为让说和是又也就都不没可用给越跑找卖买]|发布|推出|宣布|攻破|筛掉|拒答|起诉|收购|计划|开始|停止|更新|质疑|调查|融资|裁员)/;
  try { teiler = new Intl.Segmenter('zh', { granularity: 'word' }); } catch (e) {}
  function einheiten(x, max) {
    var w = [], fest = {}, aus = [], von = 0, breit = function (q) { return Array.from(q).reduce(function (n, c) { return n + (c > '\u2e80' ? 1 : c === ' ' || c === '\u00a0' ? .3 : .56); }, 0); };
    (W.zusammen || []).forEach(function (z) { for (var i = x.indexOf(z); i >= 0; i = x.indexOf(z, i + 1)) for (var k = 1; k < z.length; k++) fest[i + k] = 1; });
    Array.from(teiler.segment(x)).forEach(function (g) { var v = w[w.length - 1]; if (/^\s+$/.test(g.segment)) { if (v) v.leer = 1; } else if (v && !v.leer && fest[g.index]) v.x += g.segment; else w.push({ x: g.segment, h: 0, leer: 0 }); });
    w.forEach(function (q, i) {
      var n = q.x, v = w[i - 1], zahl = i > 1 && /\d$/.test(w[i - 2].x), han = HAN.test(n), h = 0;
      if (!v || /^[，。：；、？！”’）》…%]/.test(n) || /[“‘（《]$/.test(v.x) || !v.leer && (n === '-' || v.x === '-') || /[一二两三四五六七八九十百千几\d]$/.test(v.x) && /^[十百千万亿]/.test(n) || /[十百千万亿]$/.test(v.x) && /^[词字页句人个家条年天]$/.test(n)) h = 9;  /* 标点、连字符、「六十万词」 */
      else if (/[，。：；？！]$/.test(v.x)) h = -1; else if (/、$/.test(v.x)) h = .5; else if (KLEBT.test(n) || STUECK.test(v.x) && (han || /^[“‘《]/.test(n))) h = 9; else if (/[”’）》]$/.test(v.x) || zahl && /^[年月日天倍元]$/.test(v.x)) h = 1;
      else if (/\d%?$/.test(v.x) || zahl && /^[个位项只条家种次台款张份件名场]$/.test(v.x)) h = 4; else if (v.x === '的') h = 2; else if (/^[了着过们吗呢吧是里上中内下]$/.test(v.x)) h = 1; else if (HAN.test(v.x)) h = v.x.length < 2 || /^(不能|不会|不用|不要|可以|没有|应该|必须|还没|还不|已经|正在|可能|才能|就能|也能|都能|想要|开始)$/.test(v.x) ? 4 : han && n.length < 2 ? 1 : 0;
      else if (!han) h = 7; else if (v.x === 'AI' || !TUT.test(n)) h = 2;  /* 「公司名＋模型」尽量不拆，「公司名＋起诉」可以 */
      q.h = h;
    });
    w.forEach(function (q, i) { if (q.x !== '在') return; for (var j = i + 1; j < w.length && j < i + 8 && w[j].h !== -1; j++) if (/^(里|上|中|内|下|之间|之下)$/.test(w[j].x)) { for (var k = i + 1; k < j; k++) w[k].h = Math.max(w[k].h, 4); return; } });  /* 「在……里」中间不拆 */
    var text = function (u) { return u.map(function (q, i) { return q.x + (q.leer && i < u.length - 1 ? '\u00a0' : ''); }).join(''); };
    w.concat({ h: -1 }).forEach(function (q, e) {
      if (q.h !== -1) return; var u = w.slice(von, e), n = u.length, K = [0], V = [0], r = [], i, j; von = e;
      for (j = 1; j <= n; j++) for (K[j] = 1e9, i = 0; i < j; i++) { if (i && u[i].h > 8) continue; var b = breit(text(u.slice(i, j))), k = K[i] + (i ? u[i].h * 1.2 + .6 : 0) + (b > max ? 40 + b : b > 8 ? (b - 8) * .4 : b < 4 ? (4 - b) * (4 - b) * .9 : 0); if (k < K[j]) { K[j] = k; V[j] = i; } }
      for (j = n; j > 0; j = V[j]) r.unshift(u.slice(V[j], j)); aus = aus.concat(r);
    });
    return aus.map(function (u, i) { return [text(u), u[u.length - 1].leer, aus[i + 1] ? aus[i + 1][0].h : 0]; });  /* 词组、后面有没有空格、在它后面换行的代价 */
  }
  function fest(x) { /* 德语、英语：「US-」「The」「35」不单独留在行尾，「12 von 20」不拆开 */
    return x.replace(/(^|[\s„“(])([A-Z]{2,3}-)(?=[A-Za-zÄÖÜ\d])(?![A-Za-zÄÖÜäöüß]{15})/g, '$1$2\u2060').replace(/\b(The|Le) (?=[A-Z])/g, '$1\u00a0').replace(/(\d) (von|of) (?=\d)/g, '$1\u00a0$2\u00a0')
      .replace(/(\d) (?=(Prozent|Uhr|Euro|Dollar|Millionen|Milliarden|Stunden|Minuten|percent|million|billion|hours|minutes)\b)/g, '$1\u00a0');
  }
  function Ts(o, max) { /* 正文里的一句话。中文：数字和量词不分家；大字的那几句给了 max，就只在词组之间换行 */
    var x = t(o); if (s !== 'zh') return esc(fest(x)); if (!max || !teiler) return esc(x.replace(/(\d) (?=[\u4e00-\u9fff])/g, '$1\u00a0'));
    return einheiten(x, max).map(function (q, i, l) { return esc(q[0]) + (i < l.length - 1 ? (q[1] ? ' ' : '<wbr>') : ''); }).join('');
  }
  function stuecke(x, max) { return einheiten(x, max).map(function (q, i, l) { return '<span class="st" data-k="' + q[2] + '">' + esc(q[0]).replace(/([A-Za-z]-)(?=[A-Za-z\d])/g, '$1\u2060') + '</span>' + (i < l.length - 1 ? (q[1] ? ' ' : '<wbr>') : ''); }).join(''); }
  function Tt(o) { return s === 'zh' && teiler && /[\u4e00-\u9fff]/.test(t(o)) ? stuecke(t(o), 9) : Ts(o); }  /* 标题 */
  /* 中文标题排行：浏览器只管几行一样长；这里先挑在逗号、冒号后面换，再看长短。行数不会变多；栏太窄、一个词组放不下，就把它再分小一点 */
  function umbruch(wo) {
    if (s !== 'zh' || !teiler || !wo) return;
    var l = $$('.titel, .lead.stark, .auftakt h1', wo).map(function (e) { var q = $('.st', e); return q && { e: e, p: q.parentNode, max: 9 }; }).filter(Boolean), neu = function (x) { x.p.innerHTML = stuecke(x.p.textContent.replace(/\u00a0/g, ' ').replace(/\u2060/g, ''), x.max); };
    l.forEach(function (x) { x.e.classList.remove('gesetzt'); if (x.p.dataset.eng) { neu(x); x.p.removeAttribute('data-eng'); } $$('.umbr', x.e).forEach(function (q) { q.classList.remove('umbr'); }); });
    for (var runde = 0; runde < 4 && l.length; runde++) {
      l.forEach(function (x) { var c = getComputedStyle(x.e); x.st = $$('.st', x.e); x.luft = parseFloat(c.fontSize) * .27; x.zeilen = Math.max(1, Math.round(x.e.offsetHeight / parseFloat(c.lineHeight))); x.W = x.e.clientWidth - 2; });
      l.forEach(function (x) { x.e.classList.add('messen'); });
      l.forEach(function (x) { x.w = x.st.map(function (q) { return q.getBoundingClientRect().width; }); x.leer = x.st.map(function (q) { return q.nextSibling && q.nextSibling.nodeType === 3 ? x.luft : 0; }); });
      l = l.filter(function (x) {
        var n = x.st.length, best = -1, wert = 1e9, dick = Math.max.apply(0, x.w); x.e.classList.remove('messen'); if (x.W < 60) return false;
        if (dick > x.W) { x.max = Math.max(3, x.max * x.W / dick - .3); neu(x); x.p.setAttribute('data-eng', 1); return true; }
        for (var m = 0; n < 13 && m < 1 << (n - 1); m++) { /* 每一位：这个词组后面换不换行 */
          var z = [x.w[0]], k = 0; for (var i = 1; i < n; i++) if (m >> (i - 1) & 1) { z.push(x.w[i]); var d = +x.st[i - 1].dataset.k; k += d < 0 ? 0 : .25 + d * .08; } else { z[z.length - 1] += x.w[i] + x.leer[i - 1]; if (m && x.st[i - 1].dataset.k < 0) k += .12; }
          var g = Math.max.apply(0, z); if (g > x.W || z.length > x.zeilen) continue;
          k += z.length + z.reduce(function (a, b) { return a + Math.pow((g - b) / g, 2); }, 0); if (k < wert) { wert = k; best = m; }
        }
        if (n > 12) best = lang12(x); if (best >= 0) { x.e.classList.add('gesetzt'); x.st.forEach(function (q, i) { q.classList.toggle('umbr', i < n - 1 && !!(best >> i & 1)); }); } return false;
      });
    }
  }
  function lang12(x) { /* 词组太多（标题特别长的那天）：从头一段段推，每行尽量排满，少在不该断的地方断 */
    var n = x.st.length, K = [0], V = [0], bits = 0; for (var j = 1; j <= n; j++) for (K[j] = 1e9, V[j] = j - 1, i = j - 1, b = 0; i >= 0; i--) { var i, b, d, k; b += x.w[i] + (i < j - 1 ? x.leer[i] : 0); if (b > x.W && i < j - 1) break; d = i ? +x.st[i - 1].dataset.k : 0; k = K[i] + 1 + (i ? (d < 0 ? 0 : .25 + d * .08) : 0) + Math.pow((x.W - b) / x.W, 2) * (j === n ? .3 : 1); if (k < K[j]) { K[j] = k; V[j] = i; } }
    for (j = n; j > 0; j = V[j]) if (V[j]) bits |= 1 << (V[j] - 1); return n < 31 ? bits : -1;
  }
  function umbruchAlles() { umbruch($('#inhalt')); raum(); if (blatt && blatt.open) umbruch(blatt); }
  var leiste = {}; function raum() { /* 手机：头图让出刚好够的地方，第一条小新闻连标题完整露在底栏上面。哪天标题长、题材多，图就小一点；实在放不下，就不动 */
    var b = $('.aufmacher :is(.bild,.foto)'), e = $('.drei li:last-child') || $('.vier .stueck'), l = $('.fussleiste'); if (!b || !e || !l) return; b.style.width = ''; if (getComputedStyle(l).display === 'none') return;
    var z = $('.rahmen', b); if (z) { z.style.height = ''; z.style.aspectRatio = ''; }
    var q = (z || b).getBoundingClientRect(), r = leiste[innerWidth] = window.scrollY > 4 && leiste[innerWidth] || l.getBoundingClientRect().top, h = q.height + r - 10 - e.getBoundingClientRect().bottom - window.scrollY; if (z) { z.style.aspectRatio = 'auto'; z.style.height = Math.max(190, Math.min(h, innerWidth * .72)).toFixed(0) + 'px'; $('img', z).style.objectFit = 'cover'; return; }  /* 真照片：宽度铺满，高度让 */
    if (h >= 120) b.style.width = Math.min(innerWidth, Math.min(h, 300) * q.width / q.height).toFixed(1) + 'px';
  }
  var L = {
    lies: function (k, sonst) { try { var v = JSON.parse(localStorage.getItem('tisch.' + k)); return v == null ? sonst : v; } catch (e) { return sonst; } },
    setz: function (k, v) { try { localStorage.setItem('tisch.' + k, JSON.stringify(v)); } catch (e) {} },
    leer: function () { try { Object.keys(localStorage).filter(function (k) { return k.indexOf('tisch.') === 0 && k !== 'tisch.sprache' && k !== 'tisch.modus'; }).forEach(function (k) { localStorage.removeItem(k); }); } catch (e) {} }
  };
  var Z = { themen: L.lies('themen', []), gemerkt: L.lies('gemerkt', []), gelesen: L.lies('gelesen', []), gesehen: L.lies('gesehen', ''), prompts: L.lies('prompts', []), wahl: L.lies('wahl', null), nurNeu: false, land: '', mehr: {}, mitMeldungen: L.lies('mit', false) };
  function wahl0() { var v = D.meins.vorauswahl; return { rolle: v.rolle, themen: v.themen.slice(), anzahl: v.anzahl, ton: v.ton, sprache: v.sprache[s] }; }
  var M = {}; [D.heute.aufmacher].concat(D.heute.wichtig, D.heute.zeitleiste, D.europa.meldungen, D.hitze.top10.map(function (x) { return x.meldung; })).forEach(function (m) { M[m.id] = m; });
  var TH = {}; D.themen.forEach(function (x) { TH[x.id] = x; });
  /* 收藏的新闻在这台设备上留一份：第二天它不在当天的数据里了，也还看得到、打得开 */
  var MERK = L.lies('merk', {}); Z.gemerkt = Z.gemerkt.filter(function (id) { if (M[id]) MERK[id] = M[id]; else if (MERK[id]) { M[id] = MERK[id]; M[id].frueher = 1; } return M[id]; }); Z.gelesen = Z.gelesen.slice(-500);
  /* 老首页、往期页把读过的记在 kin-read（往期的编号，不带 a-）：接过来，新读的也写回去，两边一起变灰 */
  function altGelesen() { try { var l = JSON.parse(localStorage.getItem('kin-read')); return Array.isArray(l) ? l.map(String) : []; } catch (e) { return []; } }
  if (O.seite && !V) (function () { var alt = {}; altGelesen().forEach(function (x) { alt[x] = 1; if (/^[0-9a-f]{12}$/.test(x) && Z.gelesen.indexOf('a-' + x) < 0) Z.gelesen.unshift('a-' + x); }); Object.keys(M).forEach(function (id) { if (alt[M[id].alt_id] && Z.gelesen.indexOf(id) < 0) Z.gelesen.push(id); }); })();
  function merkeGelesen(m) { var x = m.alt_id || (/^a-[0-9a-f]{12}$/.test(m.id) ? m.id.slice(2) : ''), l; if (!O.seite || !x) return; l = altGelesen(); if (l.indexOf(x) < 0) { l.push(x); try { localStorage.setItem('kin-read', JSON.stringify(l.slice(-500))); } catch (e) {} } }
  function heil(w) { /* 上次选的题材、口气，今天的数据里要是没有了，就换回默认的 */
    var v = wahl0(), da = function (l, id) { return D.meins[l].some(function (x) { return x.id === id; }); }; if (!w) return v;
    return { rolle: da('rollen', w.rolle) ? w.rolle : v.rolle, themen: (w.themen || []).filter(function (x) { return TH[x]; }), anzahl: w.anzahl || v.anzahl, ton: da('toene', w.ton) ? w.ton : v.ton, sprache: da('sprachen', w.sprache) ? w.sprache : v.sprache };
  }
  Z.wahl = heil(Z.wahl); Z.themen = Z.themen.filter(function (x) { return TH[x]; }); Z.prompts.forEach(function (p) { p.wahl = heil(p.wahl); });

  /* ---------- 时间：daten.js 里写着 live 就按现在现算（36 小时以后写日期），没写就用数据里写好的那一句 ---------- */
  var LIVE = D.live === true || D.jetzt.live === true;
  function jetztMs() { return LIVE ? Date.now() : +new Date(D.jetzt.zeit_utc); }
  function berlin(d) { var o = {}; new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Berlin', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(d).forEach(function (p) { o[p.type] = p.value; }); return { tag: o.year + '-' + o.month + '-' + o.day, uhr: o.hour + ':' + o.minute }; }
  function fest0(iso) { return new Intl.DateTimeFormat({ zh: 'zh-CN', de: 'de-DE', en: 'en-GB' }[s], { timeZone: 'Europe/Berlin', day: 'numeric', month: s === 'zh' ? 'long' : 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date(iso)); }
  function vorIso(iso) {
    if (V) return fest0(iso);
    var d = new Date(iso), n = Math.max(0, Math.floor((jetztMs() - d) / 6e4)), h = Math.floor(n / 60), z = U.zeit, b = berlin(d);
    if (n < 2) return t(z.gerade_eben); if (n < 60) return t(z.vor_minuten, { n: n }); if (h < 12) return t(h < 2 ? z.vor_stunden_eins : z.vor_stunden, { n: h });
    if (n > 2160) return new Intl.DateTimeFormat({ zh: 'zh-CN', de: 'de-DE', en: 'en-GB' }[s], { timeZone: 'Europe/Berlin', day: 'numeric', month: s === 'zh' ? 'long' : 'short' }).format(d);
    return t([z.heute_um, z.gestern_um, z.vorgestern_um][Math.min(2, Math.round((new Date(berlin(new Date(jetztMs())).tag) - new Date(b.tag)) / 864e5))], { uhr: b.uhr });
  }
  function vor(m) { return m.nur_tag ? tagName(m.zeit_utc.slice(0, 10)) : V || LIVE || m.frueher || !m.vor ? vorIso(m.zeit_utc) : t(m.vor); }
  function zeit(m) { return m.nur_tag ? '<span>' + esc(vor(m)) + '</span>' : '<time' + (!V && jetztMs() - new Date(m.zeit_utc) < 36e5 ? ' class="jung"' : '') + ' datetime="' + m.zeit_utc + '">' + esc(vor(m)) + '</time>'; }  /* 一小时内的用朱红（晚上灯黄） */
  if (LIVE && !V) setInterval(function () { $$('time[datetime]').forEach(function (e) { e.textContent = vorIso(e.getAttribute('datetime')); e.classList.toggle('jung', Date.now() - new Date(e.getAttribute('datetime')) < 36e5); }); }, 6e4);

  /* ---------- 画 ---------- */
  var B = window.BILDER, DA = {}, WAHL = {}; B.da.forEach(function (x) { DA[x] = 1; });
  function vorrat(l) { var o = []; l.forEach(function (x) { (B.thema[x] || []).forEach(function (n) { if (DA[n] && o.indexOf(n) < 0) o.push(n); }); }); return o; }
  (function () { /* 先把有专属画的配好；没有的按题材轮着取：本题材用完了，用这条新闻的第二个题材，再不够才重复。头条只挑有大图的 */
    var mal = {}, tag = window.STIFT.saat(D.jetzt.datum || ''), l = [D.heute.aufmacher].concat(D.heute.wichtig, D.heute.zeitleiste, D.europa.meldungen, D.hitze.top10.map(function (x) { return x.meldung; }));
    l.forEach(function (m) { if (DA[m.id]) { WAHL[m.id] = m.id; mal[m.id] = 1; } });
    l.forEach(function (m, i) {
      if (WAHL[m.id]) return; var o = vorrat([m.thema].concat(m.themen || [])); if (!i) { var g = o.filter(function (n) { return B.gross[n]; }); if (g.length) o = g; } if (!o.length) o = B.frei && B.frei.length ? B.frei : vorrat(Object.keys(B.thema));
      var eigen = (B.thema[m.thema] || []).length || 1, best = null, wert = 1e9; o.forEach(function (n, k) { var w = (mal[n] || 0) * 1e4 + (k < eigen ? (k + tag) % eigen : 100 + k); if (w < wert) { wert = w; best = n; } }); WAHL[m.id] = best; mal[best] = (mal[best] || 0) + 1;
    });
  })();
  function bildname(id, thema) { return WAHL[id] || (DA[id] ? id : B.typ && B.typ[thema] || vorrat([thema])[0] || ''); }
  function pfad(n, st) { return WU + 'bilder/' + html.dataset.modus + '/' + (st === 'k' && B.klein && B.klein.indexOf(n) >= 0 ? 'klein/' + n : n + (st === 'g' && B.gross && B.gross[n] ? '-gross' : '')) + '.avif'; }  /* 三档：头条和大图用 gross，四条要闻和详情用中图，清单里的小图用 klein */
  function bild(id, thema, o) {
    o = o || {}; var n = bildname(id, thema); if (!n) return '<span class="bild leer"></span>'; var v = (B.mass && B.mass[n]) || [4, 3], st = o.gross ? 'g' : o.klein ? 'k' : '';
    return '<span class="bild ' + (o.k || '') + '"><img data-bild="' + n + '"' + ' data-stufe="' + st + '" src="' + pfad(n, st) + '" width="' + v[0] * 120 + '" height="' + v[1] * 120 + '" alt="' + esc(o.alt || '') + '"' + (o.gleich ? ' decoding="sync" fetchpriority="high"' : ' decoding="async" loading="lazy"') + '></span>';
  }

  /* ---------- 新闻配图：有真照片就放照片；没有就是大字标题卡。原来画的那些收着当备用，optionen.js 里打开 vorrat 才用 ---------- */
  /* foto 的样子和 新站/配图.json 一样。「当引用用」的（截图、别人的图表）先不放，用标题卡顶着；optionen.js 里 zitate:true 就放。引用的永远不当头条大图 */
  function fotoVon(m, haupt) { var f = m && m.foto, z = f && f['放心程度'] === '当引用用'; return f && f['图'] && /^bild\/[\w.-]+$/.test(f['图']['文件']) && !(z && (haupt || !O.zitate)) ? f : null; }
  function fotoText(f) { return f['图'][s === 'zh' ? '图注' : '图注_' + s] || ''; }
  function aussenLink(u, x) { return /^https:\/\//.test(u || '') ? '<a href="' + esc(u) + '" target="_blank" rel="noopener">' + esc(x) + '</a>' : esc(x); }
  function nachweis(f) { /* 出处小字：整句链到图的页面，里面写着许可的那几个字链到许可 */
    var x = t(f['出处小字']), z = f['许可'], w = z['网址'] && [z['许可'], '公有领域', 'gemeinfrei', 'public domain'].filter(function (y) { return y && x.indexOf(y) > 0; })[0], i = w ? x.indexOf(w) : -1;
    return i < 0 ? aussenLink(f['图']['图的页面'], x) : aussenLink(f['图']['图的页面'], x.slice(0, i).replace(/[，,]\s*$/, '')) + (s === 'zh' ? '，' : ', ') + aussenLink(z['网址'], w) + esc(x.slice(i + w.length));
  }
  function abzug(m, f, o) { /* 有许可的是白边相片；引用的不裁、不加白边，顶上写着哪个网站 */
    var g = f['图'], zi = f['放心程度'] === '当引用用', q = g['尺寸'] || [4, 3], v = q[0] / q[1], hell = /图表|论文|界面/.test(g['图种']), dreh = o.detail ? 0 : window.STIFT.zufall(window.STIFT.saat(m.id))() * 2.4 - 1.2, form = o.reihe && !zi ? 1.42 : zi || hell || o.detail ? v : Math.max(1.15, Math.min(1.7, v));
    var innen = '<span class="rahmen"><img src="' + esc(WU + g['文件']) + '" width="' + q[0] + '" height="' + q[1] + '" alt="' + esc(fotoText(f)) + '"' + (o.gleich ? ' decoding="sync" fetchpriority="high"' : ' decoding="async" loading="lazy"') + (form === v ? '' : o.reihe && hell ? '' : ' style="object-fit:cover;object-position:50% 22%"') + '></span>', von = zi ? ' data-von="' + esc(g['图的页面'].replace(/^https:\/\/(www\.)?/, '').split('/')[0]) + '"' : '';
    return '<figure class="foto ' + (zi ? 'zitat' : 'abzug') + (hell ? ' hell-grund' : '') + (o.detail ? ' detail-foto' : '') + '" style="--form:' + form.toFixed(3) + ';--dreh:' + dreh.toFixed(2) + 'deg">' + (o.detail ? '<button type="button" class="blatt-foto" data-tu="foto" data-id="' + m.id + '" aria-label="' + T(U.foto.gross) + '"' + von + '>' + innen + '<span class="lupe-wort" aria-hidden="true">' + T(U.foto.gross) + '</span></button>' : '<span class="blatt-foto"' + von + '>' + innen + '</span>') + '<figcaption>' + (o.bu ? '<span class="bu">' + esc(fotoText(f)) + '</span>' : '') + '<span class="nachweis">' + nachweis(f) + '</span></figcaption></figure>';
  }
  function meldungsbild(m, o) { o = o || {}; var f = fotoVon(m, o.haupt); return f ? abzug(m, f, { reihe: o.reihe, gleich: o.gleich, bu: o.haupt }) : O.vorrat ? bild(m.id, m.thema, o) : ''; }
  function belege() { /* 页尾：图片出处一览，收着，点开才看 */
    var l = heuteAlle().map(function (m) { return [m, fotoVon(m)]; }).filter(function (x) { return x[1]; }); if (!l.length) return '';
    return '<details class="belege"><summary>' + T(U.foto.nachweise) + ' <small>' + T(U.foto.nachweise_n, { n: l.length }) + '</small></summary><ol>' + l.map(function (x) { var f = x[1], g = f['图']; return '<li><b>' + T(x[0].titel) + '</b><br>' + T(f['出处小字']) + (g['日期'] ? ' · ' + esc(g['日期'].replace(/（.*$/, '')) : '') + (s === 'zh' && g['改动'] && t(f['出处小字']).indexOf(g['改动']) < 0 ? ' · ' + esc(g['改动']) : '') + '<br>' + aussenLink(g['图的页面'], t(U.foto.seite)) + (f['许可']['网址'] ? aussenLink(f['许可']['网址'], t(U.foto.lizenz)) : '') + '</li>'; }).join('') + '</ol></details>';
  }
  /* 积木：每个题材一种颜色、一种形状。标题卡的底色，清单里标题前面那一小块，都从这里来 */
  var FARBEN = ['rot', 'blau', 'gelb', 'gruen', 'orange', 'tinte'], FORMEN = ['<circle cx="20" cy="20" r="17"/>', '<path d="M20 3 38 36H2z"/>', '<rect x="4" y="4" width="32" height="32" rx="3"/>', '<path d="M3 36V21a17 17 0 0 1 34 0v15H27V22a7 7 0 0 0-14 0v14z"/>', '<path d="M3 30a17 17 0 0 1 34 0z"/>', '<rect x="2" y="12" width="36" height="16" rx="8"/>'];
  function farbNr(thema) { var i = D.themen.map(function (x) { return x.id; }).indexOf(thema); return i < 0 ? 5 : i; }
  function farbe(thema) { return FARBEN[farbNr(thema) % 6]; }
  function form(thema) { var i = farbNr(thema); return FORMEN[(i + Math.floor(i / 6)) % 6]; }
  function stein(thema) { return '<svg class="stein f-' + farbe(thema) + '" viewBox="0 0 40 40" aria-hidden="true">' + form(thema) + '</svg>'; }
  function bunt(l) { /* 一排标题卡，相邻的不撞色 */ var da = {}; return l.map(function (m) { var n = farbNr(m.thema) % 6, k = 0; while (da[FARBEN[(n + k) % 6]] && k < 5) k++; var f = FARBEN[(n + k) % 6]; da[f] = 1; return f; }); }
  function turm(m) { /* 头条没有照片：卡片右边搭几块积木，搭法由这条新闻的名字定，刷新不变 */
    var z = window.STIFT.zufall(window.STIFT.saat(m.id)), f = FARBEN.filter(function (x) { return x !== farbe(m.thema) && x !== 'tinte'; }).sort(function () { return z() - .5; }), g = function (n, x, y, k) { return '<g class="f-' + f[n % f.length] + '" transform="translate(' + x + ' ' + y + ') scale(' + k + ')">' + FORMEN[[3, 2, 0, 1, 4][n]] + '</g>'; };
    return '<svg class="turm" viewBox="0 0 312 252" aria-hidden="true">' + g(0, 10, 142, 3) + g(1, 140, 156, 2.6) + g(2, 148, 85, 2.2) + g(3, 11, 48, 2.95) + g(4, 238, 193, 1.9) + '</svg>';
  }

  /* ---------- 一条新闻 ---------- */
  /* 整站模式（O.seite 写着 /n/{id}/）：链接是那条新闻自己的网页，搜索引擎和新标签页都走得通；平常点一下，还是在书桌上推开详情 */
  function link(id) { var m = M[id]; return O.seite && m ? (m.nur_original ? esc(m.url) : O.seite.replace('{id}', id)) : tischlink(id); }
  function vonSeite(h) { var t = (O.seite || '').split('{id}'); return t[0] && h && h.indexOf(t[0]) === 0 && h.slice(-t[1].length) === t[1] ? h.slice(t[0].length, -t[1].length) : ''; }
  function tischlink(id) { var o = ort(); return '#' + o.basis + '/' + id + anhang(o.q, o.t).replace(/&/g, '&amp;'); }
  function quelle(m) { return m.quelle && !/[\u4e00-\u9fff]/.test(m.quelle) ? m.quelle : t(m.quelle_name); }  /* 同一家报纸只有一个名字：三种语言都写它自己的原名；原名是汉字的，德语、英语页用它自己的拉丁写法 */
  function meta(m, o) { o = o || {}; return '<p class="meta"><b>' + esc(quelle(m)) + '</b>' + (o.zeit === false ? '' : zeit(m)) + (o.haeuser && m.haeuser > 1 ? '<span>' + T(U.hitze.medien, { n: m.haeuser }).replace(/ berichten$/, '<span class="rest">$&</span>') + '</span>' : '') + (o.sprache ? '<span>' + T(m.sprache_name) + '</span>' : '') + (o.grund ? '<span class="grund-hier">' + T(o.grund) + '</span>' : '') + '</p>'; }
  function lang(o) { var n = Array.from(t(o)).reduce(function (a, c) { return a + (c > '\u2e80' ? 1 : .5); }, 0); return n > 56 ? ' sehr-lang' : n > 36 ? ' lang' : ''; }  /* 标题特别长的那天，字号自动降一档、两档 */
  function merkKnopf(m) { var an = Z.gemerkt.indexOf(m.id) >= 0; return '<button class="merk" type="button" data-tu="merken" data-id="' + m.id + '" aria-pressed="' + an + '" aria-label="' + T(an ? U.meldung.nicht_mehr_merken : U.meldung.merken) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 3.8h11v16.4L12 16.1l-5.5 4.1z"/></svg></button>'; }
  function karte(m, o) {
    o = o || {}; var h = o.h || 'h3';
    var b = meldungsbild(m, { reihe: o.farbe && !o.gross, haupt: o.gross, gross: o.gross, klein: o.klein, gleich: o.gleich, alt: t(m.motiv) });
    return '<article class="stueck ' + (o.k || '') + (b ? fotoVon(m, o.gross) ? ' mit-foto' : '' : o.farbe ? ' klotz f-' + o.farbe : ' ohne-bild') + (Z.gelesen.indexOf(m.id) >= 0 ? ' gelesen' : '') + '" data-stueck="' + m.id + '">' + (o.vorn || '') + (b || (o.farbe ? (o.gross ? turm(m) : '') : stein(m.thema))) +
      '<div class="wort">' + (o.davor || '') + (o.meta === false ? '' : meta(m, o)) + '<' + h + ' class="titel' + lang(m.titel) + '"><a href="' + link(m.id) + '">' + Tt(m.titel) + '</a></' + h + '>' + (o.satz ? '<p class="satz">' + (o.gross ? Ts(m.satz, 7) : Ts(t(m.kurz) ? m.kurz : m.satz)) + '</p>' : '') + (o.nach || '') + '</div>' + merkKnopf(m) + '</article>';
  }
  function passt(m) { return Z.themen.length && (m.themen || [m.thema]).some(function (x) { return Z.themen.indexOf(x) >= 0; }); }
  function mehrKnopf(k, n, ohne) { var b = '<button type="button" class="knopf' + (ohne ? ' voll' : '') + '" data-tu="mehr" data-k="' + k + '" aria-expanded="' + !!Z.mehr[k] + '">' + (Z.mehr[k] ? T(U.heute.weniger_zeigen) : T(U.heute.mehr_zeigen, { n: n })) + '</button>'; return ohne ? b : '<p class="mehr">' + b + '</p>'; }
  function folgeZeile(h) { /* h：下面真有相关的新闻，就当那一组的标题用，不再说第二遍 */
    var a = '<a href="#meins/themen">' + T(U.meins.meine_themen) + '</a>', n = '<span>' + (Z.themen.length ? Z.themen.map(function (x) { return T(TH[x].name); }).join(s === 'zh' ? '、' : ', ') : T(U.leer.themen)) + '</span>';
    return h ? '<div class="folge"><' + h + '>' + a + '</' + h + '>' + n + '</div>' : '<p class="folge">' + a + n + '</p>';
  }
  function neuSchalter() { return '<button type="button" class="schalter" data-tu="nurneu" aria-pressed="' + Z.nurNeu + '"><i></i>' + T(U.meins.nur_ungelesene) + '</button>'; }

  /* ---------- 今天 ---------- */
  function prozent(n) { return n + (s === 'de' ? '\u202f%' : '%'); }
  function knapp(q) { return t(q.name).split(/ & | und | and |与|和/)[0]; }  /* 「安全与隐私」→「安全」：大标题里、地方窄的时候用 */
  function themaName(q) { var k = knapp(q), r = t(q.name).slice(k.length); return esc(k) + (r ? '<span class="rest">' + esc(r) + '</span>' : ''); }
  function nennbar(l) { return l.filter(function (q) { return q.wert > 0; }); }  /* 今天一条都没有的题材不单独拿出来说 */
  function lage() { /* 首屏那一条，两行：欧洲最新的一条；三个正在变热的题材和数字。为什么热，写在热度页 */
    var H = D.heute, oben = [H.aufmacher].concat(H.wichtig).map(function (m) { return m.id; }), e = D.europa.meldungen.filter(function (m) { return oben.indexOf(m.id) < 0; })[0], x = '';
    var auf = nennbar(D.hitze.rauf).length > 0, th = nennbar(auf ? D.hitze.rauf : D.hitze.runter).slice(0, 3);  /* 「什么在变热」后面只放在升的；哪天一个都没升，就改放降得最快的，标题跟着换 */
    if (e) x += '<div class="l-eu stueck"><h2><a href="#europa">' + T(U.europa.titel) + '</a></h2><p class="titel"><a href="' + link(e.id) + '">' + Tt(e.titel) + '</a></p>' + zeit(e) + '</div>';
    if (th.length) x += '<div class="l-hi"><h2><a href="#hitze">' + T(auf ? U.hitze.titel : U.hitze.kuehlt_ab) + '</a></h2><ul>' + th.map(function (q) { return '<li class="' + (auf ? 'warm' : 'kalt') + '">' + pfeil(auf) + '<b>' + themaName(q) + '</b>\u00a0<strong>' + prozent(q.wert) + '</strong> <small>' + T(W.gestern, { n: q.wert_gestern }) + '</small></li>'; }).join('') + '</ul></div>';
    return x ? '<section class="lage">' + x + '</section>' : '';
  }
  function zahl(n) { return new Intl.NumberFormat({ zh: 'zh-CN', de: 'de-DE', en: 'en-GB' }[s]).format(n); }
  function gezaehlt() { /* 扫了几条，留了几条：数在出数据那一步从当天的台账和记账里数，这里只照着写 */
    var z = D.heute.gezaehlt; if (!z || !z.gelesen) return ''; var null0 = berlin(new Date(z.von_utc)).uhr === '00:00';
    return '<p class="gezaehlt">' + T(null0 ? U.heute.gezaehlt_seit_null : U.heute.gezaehlt, { n: '\u0001', m: '\u0002' }).replace('\u0001', '<b>' + zahl(z.gelesen) + '</b>').replace('\u0002', '<b>' + zahl(z.behalten) + '</b>') + '</p>';
  }
  function dreiSaetze() { /* 今日看点：三句话看懂今天，每句点进去就是那条；下面是这一期的目录 */
    var H = D.heute, l = H.saetze || []; if (!l.length) return '';
    var inh = [['brennpunkte', U.heute.brennpunkte, 0], ['wichtig', U.heute.wichtig, 0], ['kategorien', U.kategorien.titel, 0], R && R.titel ? ['review', R.etikett, 0] : null, ['verlauf', U.heute.zeitleiste, 0], ['suche', U.heute.alle_meldungen, 0]].filter(Boolean);
    return '<section class="drei papier"><h2>' + T(U.heute.drei_saetze) + '</h2>' + gezaehlt() + '<ol>' + l.map(function (x) { var y = esc(s === 'zh' ? t(x) : fest(t(x))); return '<li>' + (M[x.meldung] ? '<a href="' + link(x.meldung) + '">' + y + '</a>' : '<span>' + y + '</span>') + '</li>'; }).join('') + '</ol>' +
      '<nav class="inhalt-liste" aria-label="' + T(U.heute.inhalt) + '"><b>' + T(U.heute.inhalt) + '</b>' + inh.map(function (x) { return x[0] === 'suche' ? '<a href="#suche">' + T(x[1]) + '</a>' : '<button type="button" data-tu="springe" data-ziel="' + x[0] + '">' + T(x[1]) + (x[2] ? ' <i>' + x[2] + '</i>' : '') + '</button>'; }).join('') + '</nav></section>';
  }
  function brennpunkte() { /* 当前热点前五：热度页「十件事」的前五。点进去就是那条新闻。手机只放三件（样式里收） */
    var l = D.hitze.top10.slice(0, 5); return !l.length ? '' : '<section class="brennpunkte" id="brennpunkte"><h2>' + T(U.heute.brennpunkte) + '</h2><ol>' + l.map(function (x) { var m = x.meldung; return '<li class="stueck' + (Z.gelesen.indexOf(m.id) >= 0 ? ' gelesen' : '') + '" data-stueck="' + m.id + '"><b class="rang">' + x.rang + '</b><div><h3 class="titel"><a href="' + link(m.id) + '">' + Tt(m.titel) + '</a></h3><p class="meta"><span>' + T(U.hitze.medien, { n: x.haeuser }) + '</span>' + rang(x) + '</p></div></li>'; }).join('') + '</ol><a class="still" href="#hitze/zehn">' + T(U.heute.alle_zehn) + '</a></section>';
  }
  function reviewLink() { return O.links ? t(R.link).replace(/^https:\/\/news\.aiimmigrant\.de/, '') : t(R.link); }
  function review() { /* 一张纸：和直接摆在桌上的新闻一眼分得开。没有 review.js 就什么都不画 */
    if (!R || !R.titel) return ''; var l = esc(reviewLink()), n = DA[R.bild] ? R.bild : 'review';
    var cover = R.poster ? '<span class="bild"><img src="' + esc(R.poster) + '" alt="" decoding="async" loading="lazy"></span>' : (DA[n] ? bild(n, '', { gross: 1 }) : '');
    return '<section class="review" id="review"><div class="bogen">' + cover + '<div class="wort"><p class="etikett">' + T(R.etikett) + '</p><h2 class="titel"><a href="' + l + '">' + Tt(R.titel) + '</a></h2><p class="satz">' + Ts(R.satz, 6) + '</p><p class="los"><a class="knopf voll" href="' + l + '">' + T(R.knopf) + '</a><span>' + T(R.klein) + '</span></p></div></div></section>';
  }
  function seiteHeute() {
    if (ort().thema) return seiteThema(ort().thema);
    var H = D.heute, a = H.aufmacher, zl = H.zeitleiste.filter(function (m) { return !Z.nurNeu || Z.gelesen.indexOf(m.id) < 0; }), meine = zl.filter(passt), rest = zl.filter(function (m) { return !passt(m); }), vier = H.wichtig.slice(0, 4), bunte = bunt([a].concat(vier)).slice(1), alle = 1 + H.wichtig.length + H.zeitleiste.length;
    var x = '<h1 class="vorlesen">' + T(U.heute.titel) + ', ' + T(D.jetzt.datum_lang) + '</h1><section class="aufmacher">' + karte(a, { h: 'h2', k: 'gross', farbe: farbe(a.thema), gross: 1, gleich: 1, satz: 1, haeuser: 1, grund: W.gewaehlt, davor: '<p class="datum"><b>' + T(D.jetzt.datum_lang) + '</b><span>' + T(U.heute.stand, { uhr: D.jetzt.uhr }) + (!V && LIVE && jetztMs() - new Date(D.jetzt.zeit_utc) > 108e6 ? ' · <b class="alt">' + T(U.heute.veraltet) + '</b>' : '') + '</span><span>' + T(U.heute.umfang, { n: H.anzahl, m: H.lesezeit_minuten }) + '</span></p>' }) + '</section>';
    x += '<div class="ueberblick">' + dreiSaetze() + brennpunkte() + '</div>' + lage() + (vier.length ? '<section class="wichtig" id="wichtig"><h2 class="vorlesen">' + T(U.heute.wichtig) + '</h2><div class="vier n' + vier.length + '">' + vier.map(function (m, i) { return karte(m, { gleich: 1, farbe: bunte[i] }); }).join('') + '</div></section>' : '') + '<section class="nach-thema"><h2 id="nach-thema">' + T(U.kategorien.titel) + '</h2>' + kategorien(heuteNur(), '') + '</section>' + review();
    x += '<section class="verlauf" id="verlauf"><header class="zwischen"><h2>' + T(U.heute.zeitleiste) + '</h2>' + neuSchalter() + '</header>' + (meine.length ? '' : folgeZeile());
    if (meine.length) x += '<div class="stunde meine">' + folgeZeile('h3') + '<div class="liste">' + meine.map(function (m) { return karte(m, { h: 'h4', satz: 1, klein: 1 }); }).join('') + '</div></div>';
    var gr = [], n0 = 10; while (n0 < rest.length && rest[n0].uhr.slice(0, 2) === rest[n0 - 1].uhr.slice(0, 2)) n0++; if (rest.length - n0 < 5) n0 = rest.length;  /* 剩不到五条就不收了，直接摆完 */
    var zu = Z.mehr.heute || V ? 0 : rest.length - n0; rest.slice(0, zu ? n0 : rest.length).forEach(function (m) { var u = m.datum + m.uhr.slice(0, 2); if (!gr.length || gr[gr.length - 1].u !== u) gr.push({ u: u, l: [] }); gr[gr.length - 1].l.push(m); });
    x += gr.map(function (g) { return '<div class="stunde"><h3><time>' + g.u.slice(10) + '<small>:00</small></time></h3><div class="liste">' + g.l.map(function (m) { return karte(m, { h: 'h4', satz: 1, klein: 1 }); }).join('') + '</div></div>'; }).join('');
    if (!zl.length) x += '<p class="nichts">' + T(U.leer.ungelesen) + '</p>';
    if (Z.mehr.heute && rest.length > n0) x += mehrKnopf('heute');
    var satz = function (y) { return '<h2>' + esc(y).replace(/([.。!！])\s*(?=\S)/g, '$1</span><span>').replace(/^([\s\S]*)$/, '<span>$1</span>') + '</h2>'; }, ki = '<a class="' + (zu ? 'still' : 'knopf') + '" href="#meins">' + T(U.meins.ki_titel) + '</a>';
    /* 没展开：说清楚摆出来几条、收着几条，按钮就在下面。全展开了，才说「都在这儿了」 */
    return x + '</section><section class="ende">' + bild(/-(12-|01-0[1-6])/.test(D.jetzt.datum) || !DA['ende-alltag'] ? 'ende' : 'ende-alltag', '', { k: 'schluss' }) + (zu ? (Z.nurNeu ? '' : satz(t(W.bishier, { n: alle - zu, m: zu }))) + '<p>' + mehrKnopf('heute', zu, 1) + ki + '</p>'
      : '<p class="schluss-wort">' + esc(t(W.ende)) + '</p>' + satz(t(H.abschluss)) + '<p>' + ki + '<a class="still" href="' + ((O.links || {}).archiv || D.links.archiv) + '">' + T(U.heute.ende_weiter) + '</a></p>') + '</section>' + belege() + (U.wie ? '<details class="haeuser wie" id="wie"><summary><b>' + T(U.wie.titel) + '</b></summary><ol>' + ['sammeln', 'waehlen', 'original'].map(function (k) { return '<li>' + T(U.wie[k]) + '</li>'; }).join('') + '</ol></details>' : '');
  }
  /* ---------- 分类：点一个，网址跟着变（#thema-chips），别人打开还是这一类。今天没有的是灰的 ---------- */
  function heuteAlle() { var da = {}, l = []; [D.heute.aufmacher].concat(D.heute.wichtig, D.heute.zeitleiste, D.europa.meldungen, D.hitze.top10.map(function (x) { return x.meldung; })).forEach(function (m) { if (!da[m.id]) { da[m.id] = 1; l.push(m); } }); return neueste(l); }
  function heuteNur() { return neueste([D.heute.aufmacher].concat(D.heute.wichtig, D.heute.zeitleiste)); }  /* 今天这一期，和「留了几条」是同一个数 */
  function neueste(l) { return l.sort(function (a, b) { return a.zeit_utc < b.zeit_utc ? 1 : a.zeit_utc > b.zeit_utc ? -1 : 0; }); }
  function inThema(m, th) { return th === 'erste-hand' ? !!m.erste_hand : (m.themen && m.themen.length ? m.themen : [m.thema]).indexOf(th) >= 0; }
  function themenname(th) { return th === 'erste-hand' ? t(U.kategorien.erste_hand) : t(TH[th].name); }
  function zaehle(l) { var n = {}; ['erste-hand'].concat(D.themen.map(function (x) { return x.id; })).forEach(function (th) { n[th] = l.filter(function (m) { return inThema(m, th); }).length; }); return n; }
  function kategorien(l, an, suche) { /* suche：在搜索页里，点了只换筛选，不离开 */
    var n = zaehle(l), th = Object.keys(n), da = th.filter(function (x) { return n[x]; }).sort(function (a, b) { return (b === 'erste-hand') - (a === 'erste-hand') || n[b] - n[a]; }), leer = suche ? th.filter(function (x) { return !n[x] && x === an; }) : th.filter(function (x) { return !n[x]; });
    var ziel = function (x) { return suche ? '#suche/' + anhang(ort().q, x).replace(/&/g, '&amp;') : x ? '#thema-' + x : '#heute'; };
    return '<nav class="kategorien" id="kategorien" aria-label="' + T(U.kategorien.titel) + '"><a class="wahl" href="' + ziel('') + '" data-kat=""' + (suche || an ? '' : ' data-tu="springe" data-ziel="verlauf"') + (an ? '' : ' aria-current="true"') + '>' + T(U.kategorien.alle) + ' <b>' + l.length + '</b></a>' +
      da.concat(leer).map(function (x) { return n[x] || x === an ? '<a class="wahl" href="' + ziel(x) + '" data-kat="' + x + '"' + (x === an ? ' aria-current="true"' : '') + '>' + (x === 'erste-hand' ? '' : stein(x)) + esc(themenname(x)) + ' <b>' + n[x] + '</b></a>' : '<span class="wahl leer">' + esc(themenname(x)) + '<span class="vorlesen">, ' + T(U.kategorien.heute_keine) + '</span></span>'; }).join('') + '</nav>';
  }
  function seiteThema(th) {
    var alle = heuteNur(), l = alle.filter(function (m) { return inThema(m, th); }), K = U.kategorien;
    return '<header class="auftakt thema-kopf"><div><p class="etikett">' + T(l.length === 1 ? K.heute_eins : K.heute, { n: l.length }) + '</p><h1>' + esc(themenname(th)) + '</h1>' + (th === 'erste-hand' ? '<p class="lead">' + T(K.erste_hand_hilfe) + '</p>' : '') + '</div></header>' + kategorien(alle, th) +
      (l.length ? '<div class="liste thema-liste">' + l.map(function (m) { return karte(m, { h: 'h2', satz: 1, klein: 1 }); }).join('') + '</div>' : '<p class="nichts">' + T(U.leer.thema_ohne_meldung) + '</p>') +
      '<p class="mehr"><a class="knopf voll" href="#suche/' + anhang('', th) + '">' + T(K.im_archiv) + '</a> <a class="still" href="#heute">' + T(K.zurueck) + '</a></p>';
  }
  /* ---------- 搜索，也是全部列表：不输字，就按时间把今天和往期全列出来 ---------- */
  var archiv = null, archivFehlt = false, zeigen = 40;
  function archivHolen() {
    if (archiv) return Promise.resolve(archiv); if (!window.SUCHE) return Promise.resolve([]); archivFehlt = false;
    return (O.fotos ? fetch(O.fotos).then(function (r) { return r.ok ? r.json() : []; }).catch(function () { return []; }) : Promise.resolve([])).then(function (f) { return window.SUCHE.hole(O.archiv, D, f); }).then(function (l) { archiv = l; l.forEach(function (m) { if (!M[m.id]) M[m.id] = m; }); return l; }, function () { archivFehlt = true; return []; });
  }
  var rest = null; function restHolen() { /* 抓到了、没入选的几千条：只有标题，搜的时候才取，点了直接去原文 */
    if (rest || !O.alles || !window.SUCHE) return; rest = []; fetch(O.alles).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (l) { rest = l.map(function (i) { var m = window.SUCHE.eintrag(i, D); if (m) m.nur_original = m.rest = 1; return m; }).filter(Boolean); ergebnisNeu(); }, function () { rest = null; });
  }
  function alleMeldungen(q) { /* 同一条新闻今天有、往期也有，只留今天那条 */
    var l = heuteAlle(), da = {}; l.forEach(function (m) { [m].concat(m.berichte || []).forEach(function (b) { da[window.SUCHE.norm(b.url)] = 1; }); }); return neueste(l.concat((archiv || []).concat(q || Z.auchRest ? rest || [] : []).filter(function (m) { return !da[window.SUCHE.norm(m.url)]; })));
  }
  function tagName(tag) { return new Intl.DateTimeFormat({ zh: 'zh-CN', de: 'de-DE', en: 'en-GB' }[s], { timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long', year: tag.slice(0, 4) === D.jetzt.datum.slice(0, 4) ? undefined : 'numeric' }).format(new Date(tag + 'T12:00:00Z')); }
  function treffer(o) { var w = window.SUCHE.woerter(o.q); return { w: w, l: alleMeldungen(w.length).filter(function (m) { return !w.length || window.SUCHE.passt(m, w, D); }) }; }
  function ergebnis() {
    if (ort().q) restHolen(); var o = ort(), u = U.suche, r = treffer(o), l = r.l.filter(function (m) { return !o.t || inThema(m, o.t); }), x = kategorien(r.l, o.t, 1), tag = '', g = function (y) { return r.w.length ? window.SUCHE.gelb(y, r.w, esc) : esc(y); };
    if (o.t === 'erste-hand') x += '<p class="hinweis">' + T(U.kategorien.erste_hand_hilfe) + '</p>';
    x += '<p class="zahl-zeile" role="status">' + (l.length || !archiv ? T(o.q || o.t ? l.length === 1 ? u.treffer_eins : u.treffer : u.alle, { n: l.length }) : T(u.keine)) + (archiv ? '' : archivFehlt ? ' <span class="warnt">' + T(u.fehler) + '</span> <button type="button" class="still" data-tu="archiv-nochmal">' + T(u.nochmal) + '</button>' : ' <span>' + T(u.laedt) + '</span>') + '</p>';
    l.slice(0, zeigen).forEach(function (m) {
      var b = berlin(new Date(m.zeit_utc)); if (b.tag !== tag) { x += (tag ? '</ol>' : '') + '<h2 class="tag">' + esc(tagName(b.tag)) + '</h2><ol class="zeilen">'; tag = b.tag; }
      x += '<li class="stueck' + (Z.gelesen.indexOf(m.id) >= 0 ? ' gelesen' : '') + '" data-stueck="' + m.id + '">' + stein(m.thema) + '<div class="wort"><h3 class="titel"><a href="' + (m.rest ? esc(m.url) + '" target="_blank" rel="noopener' : link(m.id)) + '">' + g(t(m.titel)) + '</a></h3>' + (t(m.satz) ? '<p class="satz">' + g(t(m.satz)) + '</p>' : '') + '<p class="meta"><b>' + g(quelle(m)) + '</b>' + (m.nur_tag ? '' : '<span>' + b.uhr + '</span>') + (m.erste_hand ? '<span class="grund-hier">' + T(U.kategorien.erste_hand) + '</span>' : '') + (m.unuebersetzt && m.unuebersetzt[s] ? '<span>' + T(u.unuebersetzt) + '</span>' : '') + (m.rest ? '<span>' + T(u.rest) + '</span>' : '') + '</p></div></li>';
    });
    return x + (tag ? '</ol>' : '') + (l.length > zeigen ? '<p class="mehr"><button type="button" class="knopf" data-tu="mehr-treffer">' + T(u.mehr, { n: Math.min(40, l.length - zeigen) }) + '</button></p>' : '') + (O.alles && !o.q && !Z.auchRest ? '<p class="mehr"><button type="button" class="still" data-tu="auch-rest">' + T(u.auch_rest) + '</button></p>' : '');
  }
  function katHer() { /* 手机上分类是一条横着滑的，选中的那个滑到看得见的地方 */ var k = $('.kategorien'), a = k && $('[aria-current]', k); if (a && k.scrollWidth > k.clientWidth) k.scrollLeft = a.offsetLeft - 60; }
  function ergebnisNeu() { var e = $('#ergebnis'); if (!e) return; var k = $('.kategorien', e), x = k ? k.scrollLeft : 0; e.innerHTML = ergebnis(); if ((k = $('.kategorien', e))) k.scrollLeft = x; if (ort().t) katHer(); }
  function seiteSuche() {
    var u = U.suche, o = ort(); if (!archiv && !archivFehlt) archivHolen().then(function () { if (ort().seite === 'suche') ergebnisNeu(); });
    return '<header class="auftakt such-kopf"><h1>' + T(u.titel) + '</h1><form class="suchform" role="search"><label for="suchfeld">' + T(u.feld) + '</label><div class="feld"><svg viewBox="0 0 24 24" aria-hidden="true">' + LUPE + '</svg><input id="suchfeld" type="search" name="q" maxlength="80" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search" placeholder="' + T(u.platzhalter) + '" value="' + esc(o.q) + '"><button type="button" class="still" data-tu="feld-leeren">' + T(u.leeren) + '</button></div></form></header><div id="ergebnis">' + ergebnis() + '</div>';
  }
  var LUPE = '<circle cx="10.5" cy="10.5" r="6.3" fill="none" stroke="currentColor" stroke-width="2.6"/><path d="m15.4 15.4 5 5" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>';
  /* ---------- 欧洲：左边从第一屏上半截就开始排新闻，时间打头；右上是地图，也是筛选 ---------- */
  function zeitraum(h) { var d = h / 24, z = t(W.zahlen).split(' ')[d - 1]; return d === 1 || !z ? t(W.stunden, { n: h }) : t(W.tage, { n: z }); }  /* 48 → 「两天」：从数据里的 fenster_stunden 来 */
  function seiteEuropa() {
    var E = D.europa, l = E.meldungen.filter(function (m) { return (!Z.land || m.land === Z.land) && (!Z.nurNeu || Z.gelesen.indexOf(m.id) < 0); }), meine = l.filter(passt), rest = l.filter(function (m) { return !passt(m); }), n = 14, offen = Z.mehr.europa ? rest : rest.slice(0, n), da = E.laender.filter(function (q) { return q.anzahl > 0; });
    var zeile = function (m, i) { return karte(m, { h: 'h2', satz: 1, sprache: 1, vorn: '<p class="wann">' + zeit(m) + '</p>', gleich: i < 4, klein: i, k: 'von-' + m.land + (i ? '' : ' erste') }); };
    var x = '<header class="auftakt eu"><h1>' + Tt(U.europa.titel) + '</h1><p class="umfang">' + (E.fenster_stunden ? T(W.umfang, { zeit: zeitraum(E.fenster_stunden), n: E.anzahl }) : T(U.europa.umfang, { n: E.anzahl })) + '</p></header><aside class="seitlich"><div class="landkarte">' + bild('europa', '', { k: 'karte', gross: 1, gleich: 1 }) + da.map(function (q) { var o = B.orte && B.orte[q.land]; return o ? '<button type="button" class="auf-land land-' + q.land + '" style="left:' + o[0] + '%;top:' + o[1] + '%" data-tu="land" data-land="' + q.land + '" aria-pressed="' + (Z.land === q.land) + '" aria-label="' + T(q.name) + ', ' + q.anzahl + '"><span>' + T(q.name) + '</span> <b>' + q.anzahl + '</b></button><i class="zahl land-' + q.land + '" style="left:' + o[0] + '%;top:' + o[1] + '%" aria-hidden="true">' + q.anzahl + '</i>' : ''; }).join('') + '</div>' +
      '<div class="laender" role="group" aria-label="' + T(U.europa.nach_land) + '"><button type="button" class="wahl" data-tu="land" data-land="" aria-pressed="' + !Z.land + '">' + T(U.europa.alle_laender) + ' <b>' + E.anzahl + '</b></button>' + E.laender.map(function (q) { return '<button type="button" class="wahl von-' + q.land + (q.anzahl && B.orte && B.orte[q.land] ? ' auf-karte' : '') + '" data-tu="land" data-land="' + q.land + '" aria-pressed="' + (Z.land === q.land) + '"' + (q.anzahl ? '' : ' disabled') + '>' + T(q.name) + ' <b>' + q.anzahl + '</b></button>'; }).join('') + '</div>' + neuSchalter() + '</aside><div class="strom">';
    if (meine.length) x += folgeZeile('h2') + meine.map(zeile).join('') + (rest.length ? '<hr>' : '');
    x += offen.map(function (m, i) { return zeile(m, i + meine.length); }).join('');
    if (!l.length) x += '<p class="nichts">' + T(Z.nurNeu ? U.leer.ungelesen : U.leer.land_ohne_meldung) + '</p>';
    if (rest.length > n) x += mehrKnopf('europa', rest.length - n);
    return x + '</div>';
  }
  /* ---------- 热度 ---------- */
  function spur() { /* 每个话题一行：昨天的位置 → 今天的位置，手画一支箭。往右是涨，往左是跌。行尾是最近七天 */
    var X = nennbar(D.hitze.rauf).map(function (q) { return [q, 1]; }).concat(nennbar(D.hitze.runter).map(function (q) { return [q, 0]; })), max = Math.max.apply(0, X.map(function (p) { return Math.max(p[0].wert, p[0].wert_gestern); }).concat(20)), S = window.STIFT;
    if (!X.length) return ''; return '<ol class="spur' + (X.length < 5 ? ' wenig' : '') + '">' + X.map(function (p, i) {
      var q = p[0], a = q.wert_gestern / max * 100, b = q.wert / max * 100, l = Math.min(a, b), w = Math.abs(b - a), k = p[1] ? 'warm' : 'kalt', um = function (y) { return p[1] ? [[2, y], [98, 10]] : [[98, y], [2, 10]]; };
      return '<li class="' + k + (i && p[1] !== X[i - 1][1] ? ' wende' : '') + '"><a href="#hitze/grund-' + q.thema + '"><b class="name">' + themaName(q) + '</b><span class="vorlesen">: ' + T(W.vonbis, { a: q.wert_gestern, b: q.wert }) + '</span><span class="bahn" aria-hidden="true" style="--l:' + l.toFixed(1) + '%;--r:' + (l + w).toFixed(1) + '%"><i class="von" style="left:' + a.toFixed(1) + '%"><small>' + q.wert_gestern + '</small></i><svg class="strich" style="left:' + l.toFixed(1) + '%;width:' + w.toFixed(1) + '%" viewBox="0 0 100 20" preserveAspectRatio="none">' + S.linie(um(12), { dick: 5, wackel: 1.5, saat: q.thema }) + '</svg><i class="bis" style="left:' + b.toFixed(1) + '%"><svg viewBox="0 0 28 30">' + S.linie(p[1] ? [[7, 4], [22, 15], [7, 26]] : [[21, 4], [6, 15], [21, 26]], { dick: 5, wackel: .8, saat: q.thema + 's' }) + '</svg><strong>' + prozent(q.wert) + '</strong></i></span>' + wochenlinie(q.thema, max) + '</a></li>';
    }).join('') + '</ol>';
  }
  function wochenlinie(id, max) { /* 最近七天的小折线，和左边同一把尺子。来源太少的那几天不算数，用虚线跨过去 */
    var h = D.hitze, z = h.themen.filter(function (q) { return q.thema === id; })[0]; if (!z || z.tage.length < 3) return '';
    var w = 116, H = 34, n = z.tage.length, g = [], v = -9, luecke = '';
    z.tage.forEach(function (d, i) { if (h.tage[i] && h.tage[i].duenn) return; var q = [5 + i * (w - 10) / (n - 1), H - 5 - Math.min(1, d.wert / max) * (H - 10)].map(function (y) { return +y.toFixed(1); }); if (i - v > 1) { var e = g.length && letzte(g[g.length - 1]); if (e) luecke += 'M' + e.join(' ') + 'L' + q.join(' '); g.push([]); } g[g.length - 1].push(q); v = i; });
    if (!g.length) return ''; var e = letzte(letzte(g));
    return '<svg class="woche7" viewBox="0 0 ' + w + ' ' + H + '" aria-hidden="true">' + (luecke ? '<path class="luecke" d="' + luecke + '"/>' : '') + g.map(function (l, i) { return l.length > 1 ? window.STIFT.linie(l, { dick: 2.6, lagen: 2, wackel: .5, saat: id + 'w' + i }) : '<circle cx="' + l[0][0] + '" cy="' + l[0][1] + '" r="2"/>'; }).join('') + '<circle class="heute" cx="' + e[0] + '" cy="' + e[1] + '" r="3.6"/></svg>';
  }
  function funke(v, id) { var m = Math.max.apply(0, v) || 1, w = 120, h = 38, p = v.map(function (y, i) { return [4 + i * (w - 8) / (v.length - 1), h - 4 - y / m * (h - 9)]; }); return '<svg class="funke" viewBox="0 0 ' + w + ' ' + h + '" aria-hidden="true">' + window.STIFT.linie(p, { dick: 2.2, lagen: 2, wackel: .6, saat: id }) + '<circle cx="' + p[p.length - 1][0] + '" cy="' + p[p.length - 1][1] + '" r="3.2"/></svg>'; }
  function rang(x) { var c = x.rang_gestern == null ? ['neu', T(U.hitze.neu_dabei)] : x.veraenderung > 0 ? ['auf', T(U.hitze.rauf, { n: x.veraenderung })] : x.veraenderung < 0 ? ['ab', T(U.hitze.runter, { n: -x.veraenderung })] : ['gleich', T(U.hitze.gleich)]; return '<span class="trend ' + c[0] + '">' + c[1] + '</span>'; }
  function pfeil(auf) { var S = window.STIFT; return '<svg class="pfeil" viewBox="0 0 64 56" aria-hidden="true">' + (auf ? S.linie([[7, 47], [24, 36], [36, 26], [55, 9]], { dick: 5, saat: 'pa' }) + S.linie([[37, 9], [56, 8], [55, 27]], { dick: 5, saat: 'pb' }) : S.linie([[7, 9], [24, 19], [36, 29], [55, 47]], { dick: 5, saat: 'pc' }) + S.linie([[56, 28], [56, 48], [37, 47]], { dick: 5, saat: 'pd' })) + '</svg>'; }
  function warum(l, k, schon) {
    return !l.length ? '' : '<div class="grund ' + k + '"><h2>' + pfeil(k === 'warm') + T(k === 'warm' ? U.hitze.wird_heisser : U.hitze.kuehlt_ab) + '</h2>' + l.map(function (q) {
      var m = (q.belege || []).map(function (x) { return x.id; }).filter(function (id) { return M[id] && !schon[id]; })[0] || ''; schon[m] = 1;
      return '<article class="stueck" id="grund-' + q.thema + '">' + (O.vorrat ? bild(m || 'thema-' + q.thema, q.thema, { klein: 1, alt: m ? t(M[m].motiv) : '' }) : stein(q.thema)) + '<div class="wort"><h3 class="titel">' + (m ? '<a href="' + link(m) + '">' + T(q.name) + '</a>' : T(q.name)) + '</h3><p class="satz">' + Ts(q.grund, 9) + '</p></div></article>';
    }).join('') + '</div>';
  }
  function letzte(l) { return l && l[l.length - 1] || {}; }
  function nachHeute(a, b) { return letzte(b.tage).wert - letzte(a.tage).wert; }
  function wochenbild() {
    var h = D.hitze, tg = h.tage, th = h.themen.slice().sort(nachHeute), S = window.STIFT;
    var probe = [0, .2, .55, 1].map(function (d, i) { return '<svg viewBox="0 0 64 34" aria-hidden="true">' + (d ? S.schraffur(0, 0, 64, 34, d, 'probe' + i) : '<rect x="3" y="3" width="58" height="28" rx="4" fill="none" stroke="currentColor" stroke-width="1.4" stroke-dasharray="3 5" opacity=".6"/>') + '</svg>'; }).join('');  /* 第一格空着：没人写，表里就什么都不画 */
    return '<p class="legende"><span>' + T(W.leer) + '</span>' + probe + '<span>' + T(U.hitze.heiss) + '</span></p><div class="woche"><table><thead><tr><td></td>' + tg.map(function (d) { return '<th scope="col"' + (d.duenn ? ' class="duenn"' : '') + '>' + T(d.wochentag) + '</th>'; }).join('') + '</tr></thead><tbody>' + th.map(function (z) { return '<tr><th scope="row">' + T(z.name) + '</th>' + z.tage.map(function (d, i) { return '<td class="' + (tg[i].duenn ? 'duenn' : '') + '"><svg viewBox="0 0 64 34" aria-hidden="true">' + S.schraffur(0, 0, 64, 34, Math.min(1, d.wert / 60), z.thema + i) + '</svg><span>' + d.wert + '</span></td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div><p class="fussnote"><svg class="duenn" viewBox="0 0 64 34" aria-hidden="true">' + S.schraffur(0, 0, 64, 34, .6, 'duenn') + '</svg><span>' + T(U.hitze.wenig_daten) + '</span></p>';
  }
  function spitze() { return D.hitze.themen.slice().sort(nachHeute)[0]; }
  function fazit() { /* 大标题：最热的是谁，凉下来的是谁。题材名只当名词摆着，不带动词，单数复数都通。哪天没有降的，就只说前半句 */
    var a = spitze(), b = nennbar(D.hitze.runter).filter(function (q) { return !a || q.thema !== a.thema; })[0]; if (!a || !letzte(a.tage).wert) return T(U.hitze.titel);
    var x = t(b ? W.fazit : W.fazit1, { a: knapp(a), b: b ? knapp(b) : '' }); return s === 'zh' ? Tt(x) : '<span>' + esc(fest(x)).replace(/\. (?=\S)/, '.</span> <span>') + '</span>';
  }
  function seiteHitze() {
    var h = D.hitze, schon = {}, rauf = nennbar(h.rauf), runter = nennbar(h.runter), eins = h.top10[0];
    var stumm = h.themen.filter(function (q) { return !letzte(q.tage).wert; }).map(function (q) { return [t(q.name), knapp(q)]; }).reduce(function (a, b) { return a.concat(b); }, []);  /* 今天一条都没有的题材 */
    var z = h.zusammenfassung.filter(function (q) { var x = ' ' + t(q) + ' '; return !(/一家也没有|keine[rs]? (mehr )?über|\bnone\b/.test(x) && stumm.some(function (n) { return x.indexOf(n) >= 0; })); });
    var vorab = function (q) { /* 冒号（或第一句）前面加粗：只扫粗的，也知道说什么 */
      var x = s === 'zh' ? t(q) : fest(t(q)), i = x.search(/[：。]|[:.](?=\s)/); return '<p>' + (i > 0 && i < x.length - 8 ? '<b>' + Ts(x.slice(0, i + 1), 9) + '</b>' + esc(x.slice(i + 1)) : esc(x)) + '</p>'; };
    /* 图下面的注脚：最热的那个题材，几家里几家在写，昨天又是多少。数字从七天那张表里来；缺了就不写 */
    var q = spitze(), a = q && letzte(q.tage).haeuser, b = q && letzte(q.tage.slice(0, -1)).haeuser, n = letzte(h.tage).haeuser_mit_ki, v = letzte(h.tage.slice(0, -1)).haeuser_mit_ki;
    var note = a && b != null && n && v ? '<span>' + esc(fest(t(W.spitze, { thema: '\u0001', n: n, a: a, m: v, b: b }))).replace('\u0001', themaName(q)) + '</span>' : '', duenn = h.tage.some(function (d) { return d.duenn; }) ? '<span class="woche7-note">' + T(W.duenn) + '</span>' : '', k = [rauf.length ? 'warm' : '', runter.length ? 'kalt' : ''].filter(Boolean);
    return '<div class="erste-seite"><section class="auftakt hitzig"><h1>' + fazit() + '</h1>' + (eins ? '<p class="erster"><span>' + T(W.erster) + '</span><a href="' + link(eins.meldung.id) + '">' + Ts(eins.meldung.titel) + '</a><small>' + T(U.hitze.medien, { n: eins.haeuser }) + '</small></p>' : '') + bild('hitze', '', { k: 'karte', gross: 1, gleich: 1 }) +
      '<figure class="kurve"><figcaption><span>' + T(W.achse) + '</span><span class="woche7-titel">' + T(W.siebentage) + '</span></figcaption>' + spur() + (note || duenn ? '<p class="kurven-note">' + note + duenn + '</p>' : '') + '</figure></section>' +
      '<section class="gruende n' + k.length + '">' + warum(rauf, 'warm', schon) + warum(runter, 'kalt', schon) + '</section></div>' +
      (z.length ? '<section class="kurzgesagt"><h2>' + T(U.hitze.zusammenfassung) + '</h2><div class="text' + (z.length > 4 ? ' viel' : '') + '">' + z.map(vorab).join('') + '</div></section>' : '') +
      '<section class="zehn" id="zehn"><header class="zwischen"><h2>' + T(U.hitze.top10) + ' <small>' + T(U.hitze.top10_zusatz) + '</small></h2></header><ol>' + h.top10.map(function (x) { return '<li>' + karte(x.meldung, { klein: 1, meta: false, vorn: '<b class="rang">' + x.rang + '</b>', nach: '<p class="meta"><span>' + T(U.hitze.medien, { n: x.haeuser }) + '</span>' + rang(x) + '</p>' }).replace('</article>', funke(x.verlauf, x.meldung.id) + '</article>') + '</li>'; }).join('') + '</ol></section>' +
      '<section class="siebentage"><h2>' + T(W.woche) + '</h2>' + wochenbild() +
      '<details class="rechnung"><summary>' + T(U.hitze.wie_gerechnet) + '</summary><p>' + Ts(h.erklaerung.satz) + '</p>' + h.erklaerung.details.map(function (d) { return '<p>' + Ts(d) + '</p>'; }).join('') + '</details></section>';
  }

  /* ---------- 我的 ---------- */
  function promptTeile(w, mitM, nur) { /* 返回一段段 [键, 文字]，好标出刚变的那一段 */
    var X = D.meins, V = X.vorlage, satz = function (l, id) { return t(X[l].filter(function (x) { return x.id === id; })[0].im_satz); }, url = function (id) { return X.adressen.filter(function (a) { return a.id === id; })[0].url; };
    var W = { json: url('json'), rss: url('rss'), llms: url('llms'), anzahl: w.anzahl, rolle: satz('rollen', w.rolle), ton: satz('toene', w.ton), sprache: satz('sprachen', w.sprache), themen: w.themen.map(function (id) { return t(TH[id].name); }).join(V.themen_trenner[s]) }, n = w.themen.length, th = n === 0 ? 'themen_egal' : n === 1 ? 'themen_eins' : 'themen';
    var keys = nur ? V.reihenfolge.filter(function (k) { return k !== 'auswahl' && k !== 'themen'; }) : V.reihenfolge;
    var r = keys.map(function (k) { var q = (mitM || nur) && V.saetze_mit_meldungen[k] ? V.saetze_mit_meldungen[k] : V.saetze[k === 'themen' ? th : k]; return [k, t(q, W)]; });
    if (mitM || nur) { var l = nur ? [nur] : [D.heute.aufmacher].concat(D.heute.wichtig, D.heute.zeitleiste); r.push(['meldungen', l.map(function (m) { return t(V.saetze_mit_meldungen.meldung, { titel: t(m.titel), satz: t(m.satz), quelle: quelle(m), url: m.url }); }).join('\n')]); }
    return r;
  }
  function promptText(w, mitM, nur) { return promptTeile(w, mitM, nur).map(function (x) { return x[1]; }).join(D.meins.vorlage.trenner[s]); }
  function zettel(neu) {
    var p = promptTeile(Z.wahl, Z.mitMeldungen); return p.map(function (x) { var y = esc(x[1]).replace(/(https?:\/\/[^\s<]+)/g, '<span class="url">$1</span>'); return '<span class="teil' + (neu === x[0] ? ' frisch-teil' : '') + (/oeffnen|regeln|meldungen/.test(x[0]) ? ' fest' : '') + '">' + y + '</span>'; }).join('');
  }
  function streifenText(k) { /* 手机上：纸条从底栏后面露出一截，说刚变的那一句；点开就是全文 */
    var p = promptTeile(Z.wahl, false).filter(function (x) { return x[0] === (k === 'anzahl' ? 'auswahl' : k); })[0]; return '<b>' + T(U.meins.dein_prompt) + '<i>' + T(W.ganz) + '</i></b><span class="teil frisch-teil">' + esc(p ? p[1] : '') + '</span>';
  }
  function streifenAn() { /* 整张纸还在屏幕下面，才露出这一截；滚到了或滚过了就收起来 */
    var e = $('.streifen'), q = $('.zettel'); if (!e || !q) return; var an = q.getBoundingClientRect().top > window.innerHeight - 150; e.classList.toggle('da', an); if (!an) streifenAuf(false);
  }
  function streifenAuf(an) { var e = $('.streifen'); if (!e) return; e.classList.toggle('auf', an); $('.streifen-text', e).setAttribute('aria-expanded', an); $('.streifen-text i', e).textContent = t(an ? U.heute.weniger_zeigen : W.ganz); $('.streifen-ganz', e).hidden = !an; if (an) $('.streifen-ganz', e).innerHTML = '<div class="prompt">' + zettel() + '</div>'; }
  function wahlen(gr, l, an, mehrere) { return '<div class="optionen" role="group" aria-label="' + T(U.meins['frage_' + gr]) + '">' + l.map(function (x) { return '<button type="button" class="wahl" data-tu="waehle" data-gr="' + gr + '" data-id="' + x.id + '" aria-pressed="' + (mehrere ? an.indexOf(x.id) >= 0 : String(an) === String(x.id)) + '">' + (x.name ? T(x.name) : x.id) + '</button>'; }).join('') + '</div>'; }
  function meineprompts() {
    if (!Z.prompts.length) return '<p class="nichts">' + T(U.leer.prompts) + '</p>';
    return '<ul class="gespeichert">' + Z.prompts.map(function (p, i) { return '<li><b>' + esc(p.name) + '</b><span>' + esc(promptTeile(p.wahl).filter(function (z) { return z[0] === 'rolle' || z[0] === 'themen'; }).map(function (z) { return z[1]; }).join(s === 'zh' ? '' : ' ')) + '</span><button type="button" class="knopf klein" data-tu="kopiere-prompt" data-i="' + i + '">' + T(U.meins.kopieren) + '</button><button type="button" class="still" data-tu="lade-prompt" data-i="' + i + '">' + T(U.meins.laden) + '</button><button type="button" class="still" data-tu="loesche-prompt" data-i="' + i + '">' + T(U.meins.loeschen) + '</button></li>'; }).join('') + '</ul>';
  }
  function kleinliste(l, k, leer, n) { if (!l.length) return '<p class="nichts">' + T(leer) + '</p>'; var o = Z.mehr[k] ? l : l.slice(0, n); return '<div class="liste">' + o.map(function (m) { return karte(m, { klein: 1 }); }).join('') + '</div>' + (l.length > n ? mehrKnopf(k, l.length - n) : ''); }
  function seiteMeins() {
    var X = D.meins, w = Z.wahl, u = U.meins, un = D.heute.reihenfolge.map(function (id) { return M[id]; }).filter(function (m) { return m && Z.gelesen.indexOf(m.id) < 0; }), ge = Z.gemerkt.map(function (id) { return M[id]; }).filter(Boolean);
    return '<header class="auftakt mein"><div><h1>' + Tt(u.ki_titel) + '</h1><p class="lead">' + T(u.ki_vorspann) + '</p></div>' + bild('meins', '', { k: 'karte', gross: 1, gleich: 1 }) + '</header>' + '<nav class="inhalt-liste mein-liste">' + [['gemerkt', u.gemerkte, ge.length], ['themen', u.meine_themen, Z.themen.length], ['ungelesen', u.ungelesen, un.length]].map(function (x) { return '<button type="button" data-tu="springe" data-ziel="' + x[0] + '">' + T(x[1]) + ' <i>' + x[2] + '</i></button>'; }).join('') + '</nav>' +
      '<section class="bauen"><div class="fragen">' +
      '<div class="frage"><h2>' + T(u.frage_rolle) + '</h2>' + wahlen('rolle', X.rollen, w.rolle) + '</div>' +
      '<div class="frage"><h2>' + T(u.frage_themen) + ' <small>' + T(u.mehrere_moeglich) + '</small></h2>' + wahlen('themen', X.themen, w.themen, 1) + '</div>' +
      '<div class="frage kurz"><h2>' + T(u.frage_anzahl) + '</h2>' + wahlen('anzahl', X.anzahl.map(function (n) { return { id: n }; }), w.anzahl) + '</div>' +
      '<div class="frage kurz"><h2>' + T(u.frage_sprache) + '</h2>' + wahlen('sprache', X.sprachen, w.sprache) + '</div>' +
      '<div class="frage"><h2>' + T(u.frage_ton) + '</h2>' + wahlen('ton', X.toene, w.ton) + '</div></div>' +
      '<div class="zettel"><div class="papier"><h2>' + T(u.dein_prompt) + '</h2><div class="prompt' + (Z.mitMeldungen ? ' lang' : '') + '" id="prompt" tabindex="0">' + zettel() + '</div></div>' +
      '<div class="tun"><button type="button" class="knopf voll" data-tu="kopieren">' + T(u.kopieren) + '</button><button type="button" class="knopf" data-tu="speichern">' + T(u.speichern) + '</button></div>' +
      '<form class="benennen" hidden><label>' + T(u.prompt_name) + '<input name="name" maxlength="40" autocomplete="off" placeholder="' + T(u.prompt_name_vorschlag) + '"></label><button class="knopf voll">' + T(u.speichern) + '</button></form>' +
      '<button type="button" class="schalter" data-tu="mit" aria-pressed="' + Z.mitMeldungen + '"><i></i><span>' + T(u.mit_meldungen) + '<small>' + T(u.mit_meldungen_hilfe) + '</small></span></button></div><div class="streifen"><button type="button" class="streifen-text" data-tu="streifen" aria-expanded="false">' + streifenText('rolle') + '</button><button type="button" class="knopf voll klein" data-tu="kopieren">' + T(u.kopieren) + '</button><div class="streifen-ganz" hidden></div></div></section>' +
      '<section class="block' + (Z.prompts.length ? '' : ' leer') + '" id="meine-prompts"><h2>' + T(u.meine_prompts) + '</h2>' + meineprompts() + '</section>' +
      '<section class="block"><h2>' + T(u.karten_titel) + '</h2><p class="lead">' + Ts(u.karten_vorspann) + '</p><div class="karten">' + X.karten.map(function (k) { return '<article class="stueck rezept">' + bild('karte-' + k.id, '', { alt: t(k.motiv) }) + '<div class="wort"><h3 class="titel"><a href="#meins/karte-' + k.id + '">' + Tt(k.titel) + '</a></h3><p class="satz">' + Ts(k.wann) + '</p></div></article>'; }).join('') + '</div></section>' +
      '<section class="block" id="themen"><h2>' + T(u.meine_themen) + '</h2>' + (Z.themen.length ? '' : '<p class="nichts">' + T(U.leer.themen) + '</p>') + '<div class="themen">' + D.themen.map(function (x) { return '<button type="button" class="thema" data-tu="folgen" data-id="' + x.id + '" aria-pressed="' + (Z.themen.indexOf(x.id) >= 0) + '">' + bild('thema-' + x.id, x.id, { klein: 1 }) + '<span>' + T(x.name) + '</span></button>'; }).join('') + '</div></section>' +
      '<section class="block' + (ge.length ? '' : ' leer') + '" id="gemerkt"><h2>' + T(u.gemerkte) + (ge.length ? ' <small>' + ge.length + '</small>' : '') + '</h2>' + kleinliste(ge, 'gemerkt', U.leer.gemerkte, 8) + umzug(ge) + '</section>' +
      '<section class="block" id="ungelesen"><h2>' + T(u.ungelesen) + (un.length ? ' <small>' + un.length + '</small>' : '') + '</h2>' + kleinliste(un, 'ungelesen', U.leer.ungelesen, 6) + '</section>' +
      '<section class="block leeren"><button type="button" class="still" data-tu="leeren">' + T(u.alles_zuruecksetzen) + '</button><p class="sicher" hidden><span>' + T(u.wirklich_loeschen) + '</span><button type="button" class="knopf voll" data-tu="wirklich">' + T(u.ja_loeschen) + '</button><button type="button" class="knopf" data-tu="doch-nicht">' + T(u.abbrechen) + '</button></p></section>';
  }

  /* ---------- 备份和搬家：导出、导入、搬家链接 ---------- */
  function stand() { return { gemerkt: Z.gemerkt.map(function (id) { return M[id]; }).filter(Boolean), themen: Z.themen }; }
  function umzug(ge) {
    var u = U.umzug; if (!window.UMZUG) return '';
    return '<div class="umzug papier"><h3>' + T(u.titel) + '</h3><p>' + T(u.hilfe) + '</p><div class="tun">' + (ge.length ? '<button type="button" class="knopf voll" data-tu="umzug-link">' + T(u.link) + '</button><button type="button" class="knopf" data-tu="umzug-datei">' + T(u.datei) + '</button><button type="button" class="knopf" data-tu="umzug-text">' + T(u.text) + '</button>' : '<p class="nix">' + T(u.nichts) + '</p>') + '</div>' +
      '<details><summary>' + T(u.oeffnen) + '</summary><div class="holen"><label class="knopf datei">' + T(u.waehlen) + '<input type="file" id="umzug-datei" accept=".json,application/json,text/plain"></label><label class="feld-text">' + T(u.einfuegen) + '<textarea id="umzug-text" rows="3" spellcheck="false"></textarea></label><button type="button" class="knopf voll" data-tu="umzug-holen">' + T(u.holen) + '</button></div></details></div>';
  }
  function uebernehmen(d) { /* 并进来，不覆盖；说清楚备份里几条、新添几条，能撤销 */
    if (!d) return sag(t(U.umzug.kaputt), null, 6000); var alt = { g: Z.gemerkt.slice(), t: Z.themen.slice(), m: Object.assign({}, MERK) };
    var neu = d.gemerkt.filter(function (m) { return Z.gemerkt.indexOf(m.id) < 0; }); d.gemerkt.forEach(function (m) { if (!Object.prototype.hasOwnProperty.call(M, m.id)) M[m.id] = m; MERK[m.id] = M[m.id]; });
    Z.gemerkt = Z.gemerkt.concat(neu.map(function (m) { return m.id; })); d.themen.forEach(function (x) { if (Z.themen.indexOf(x) < 0) Z.themen.push(x); });
    var sichern = function () { L.setz('gemerkt', Z.gemerkt); L.setz('themen', Z.themen); L.setz('merk', MERK); }; sichern(); zeichne(true); var e = $('#gemerkt'); if (e) e.scrollIntoView();
    sag(t(U.umzug.fertig, { n: d.gemerkt.length, m: neu.length }), neu.length ? function () { Z.gemerkt = alt.g; Z.themen = alt.t; MERK = alt.m; sichern(); zeichne(true); } : null, 8000);
  }
  /* ---------- 详情 ---------- */
  function zitat(z, m) { if (!z) return ''; var gl = z.sprache === s || !t(z.uebersetzung), q = '<q lang="' + z.sprache + '">' + esc(z.text) + '</q>'; return '<blockquote>' + (gl ? q : '<p class="ueb">' + Ts(z.uebersetzung, 7) + '</p><details><summary>' + T(U.meldung.zitat_original) + '</summary>' + q + '</details>') + '<footer><a href="' + esc(z.url) + '" target="_blank" rel="noopener">' + esc(z.quelle) + '</a></footer></blockquote>'; }
  function aussen(url, text, k) { return '<a class="' + (k || '') + '" href="' + esc(url) + '" target="_blank" rel="noopener">' + text + '<span class="vorlesen"> (' + T(U.meldung.neues_fenster) + ')</span></a>'; }
  function naechste(id) { if (V) return M[V.danach[id]] || null; /* 看完这条接着看哪条：这一页上排在它后面的那条；没有就给一条还没读过的 */
    var l = $$('#inhalt [data-stueck]').map(function (e) { return e.dataset.stueck; }), i = l.indexOf(id), n = i >= 0 ? l.slice(i + 1).filter(function (x) { return x !== id; })[0] : null;
    return M[n || D.heute.reihenfolge.filter(function (x) { return x !== id && Z.gelesen.indexOf(x) < 0; })[0]] || null;
  }
  function detail(m) {
    var u = U.meldung, n = m.haeuser - 1, an = Z.gemerkt.indexOf(m.id) >= 0, o = m.ort ? T(m.ort_art === 'geschehen' ? U.europa.geschehen_in : U.europa.redaktion_in, { ort: t(m.ort) }) : '';
    var f0 = fotoVon(m), x = (f0 ? '<div class="blatt-text nur-text">' + abzug(m, f0, { detail: 1, gleich: 1, bu: 1 }) + '</div>' : O.vorrat ? '<div class="blatt-bild">' + bild(m.id, m.thema, { alt: t(m.motiv), gross: 1, gleich: 1 }) + '</div>' : '') + '<div class="blatt-text' + (f0 || O.vorrat ? '' : ' nur-text') + '">' + meta(m) + '<h2 id="blatt-titel" tabindex="-1" class="titel">' + Tt(m.titel) + '</h2><p class="satz">' + Ts(m.satz, 7) + '</p>';
    if (!t(m.satz)) x = x.replace(/<p class="satz"><\/p>$/, '');
    if (t(m.warum)) x += '<section class="warum"><h3>' + T(u.warum) + '</h3><p>' + Ts(m.warum, 6) + '</p>' + ((m.stuetzen || []).length ? '<p class="stuetzen">' + m.stuetzen.map(function (z) { return aussen(z.url, esc(quelle(z))); }).join('') + '</p>' : '') + '</section>';
    x += zitat(m.zitat, m);
    x += '<div class="tun">' + aussen(m.url, T(u.original), 'knopf voll') + '<button type="button" class="knopf" data-tu="merken" data-id="' + m.id + '" data-wort="1" aria-pressed="' + an + '">' + T(an ? u.gemerkt : u.merken) + '</button><button type="button" class="knopf" data-tu="an-ki" data-id="' + m.id + '">' + T(u.an_ki) + '</button></div>';
    x += '<div class="papier fuer-ki" hidden><div class="prompt"></div></div>';
    if (n > 0) x += '<details class="haeuser"><summary><b>' + T(n === 1 ? u.auch_eins : u.auch, { n: n }) + '</b>' + (m.haeuser_europa ? '<span>' + T(u.davon_europa, { n: m.haeuser_europa }) + '</span>' : '') + '</summary><ul>' + (m.berichte || []).map(function (b) { return '<li' + (b.europa ? ' class="eu"' : '') + '>' + aussen(b.url, '<b>' + esc(quelle(b)) + '</b><span lang="' + b.sprache + '">' + esc(b.originaltitel) + '</span>') + '<small>' + esc(vor(b)) + (b.europa ? ' · ' + T(u.aus_europa) : '') + (b.umleitung ? ' · ' + T(u.umleitung) : '') + '</small></li>'; }).join('') + '</ul></details>';
    if (m.original) x += '<p class="quelle1"><b>' + T(u.erstquelle) + '</b> ' + aussen(m.original.url, esc(m.original.quelle)) + '</p>';
    var f = [m.unuebersetzt && m.unuebersetzt[s] ? T(U.suche.unuebersetzt) : '', t(m.sprache_name) ? T(u.original_sprache, { sprache: t(m.sprache_name) }) : '', o, m.bezahlt ? T(u.bezahlt) : '', m.grundlage === 'titel' ? T(u.nur_titel) : '', !f0 && O.vorrat ? T(u.bild_ki) : ''].filter(Boolean);
    return x + '<p class="klein">' + f.map(function (z) { return '<span>' + z + '</span>'; }).join('') + '<button type="button" class="still" data-tu="link" data-id="' + m.id + '">' + T(u.link_kopieren) + '</button></p>' + fehlerForm(m) + (naechste(m.id) ? '<nav class="weiter" aria-label="' + T(W.naechste) + '"><p>' + T(W.naechste) + '</p>' + karte(naechste(m.id), { meta: false }) + '</nav>' : '') + '</div>';
  }
  /* ---------- 写错了？告诉我们：标题和网址替读者填好，用邮件发，或者复制走。不用账号 ---------- */
  function hier() { return O.basis || location.href.split('#')[0].split('?')[0]; }
  function teilUrl(m) { /* 分享和报错用的网址 */
    if (O.seite) return new URL(O.seite.replace('{id}', m.id), location.href).href; return hier() + '#n-' + m.id;
  }
  function fehlerText(m, was) { var f = U.fehler; return t(f.feld) + '\n' + was + '\n\n' + (m ? t(f.titel) + ': ' + t(m.titel) + '\n' + t(f.seite) + ': ' + teilUrl(m) + '\n' + t(f.original) + ': ' + m.url : t(f.seite) + ': ' + hier()); }
  function fehlerMail(m, was) { return 'mailto:' + encodeURIComponent(D.links.fehler_post).replace('%40', '@') + '?subject=' + encodeURIComponent(t(U.fehler.betreff, { titel: m ? t(m.titel) : t(U.fehler.allgemein) })) + '&body=' + encodeURIComponent(fehlerText(m, was)); }
  function fehlerForm(m) {
    var f = U.fehler, id = m ? m.id : ''; return '<details class="fehler" id="fehler' + (m ? '' : '-alle') + '"><summary>' + T(f.frage) + '</summary><div class="fehler-form" data-id="' + id + '"><p>' + T(f.hilfe) + '</p><label>' + T(f.feld) + '<textarea rows="3" maxlength="1200"></textarea></label>' +
      '<dl>' + (m ? '<dt>' + T(f.titel) + '</dt><dd>' + T(m.titel) + '</dd>' : '') + '<dt>' + T(f.seite) + '</dt><dd class="adresse">' + esc(m ? teilUrl(m) : hier()) + '</dd></dl><div class="tun"><a class="knopf voll" data-fehler="mail" href="' + esc(fehlerMail(m, '')) + '">' + T(f.senden) + '</a><button type="button" class="knopf" data-tu="fehler-kopieren">' + T(f.kopieren) + '</button></div>' + (f.github && D.links.fehler_melden ? '<p class="an"><a href="' + esc(D.links.fehler_melden + '/new?title=' + encodeURIComponent(t(f.betreff, { titel: m ? t(m.titel) : t(f.allgemein) })) + (m ? '&body=' + encodeURIComponent(t(f.seite) + ': ' + teilUrl(m) + '\n' + t(f.original) + ': ' + m.url + '\n\n') : '')) + '" target="_blank" rel="noopener">' + T(f.github) + '</a></p>' : '') + '<p class="an">' + T(f.adresse, { adresse: D.links.fehler_post }) + '</p></div></details>';
  }
  function detailKarte(k) {
    var u = U.meins; return '<div class="blatt-bild">' + bild('karte-' + k.id, '', { alt: t(k.motiv), gross: 1 }) + '</div><div class="blatt-text"><h2 id="blatt-titel" tabindex="-1" class="titel">' + Tt(k.titel) + '</h2><p class="satz">' + Ts(k.wann) + '</p><div class="papier"><h3>' + T(u.karte_prompt) + '</h3><div class="prompt" id="kprompt">' + esc(t(k.prompt)) + '</div></div><div class="tun"><button type="button" class="knopf voll" data-tu="kopiere-karte" data-id="' + k.id + '">' + T(u.kopieren) + '</button></div><section class="beispiel"><h3>' + T(u.karte_beispiel) + '</h3><div>' + esc(t(k.beispiel)) + '</div></section></div>';
  }

  /* ---------- 外壳 ---------- */
  var ZEICHEN = { heute: '<circle cx="12" cy="12" r="6.2"/>', europa: Array.apply(0, Array(8)).map(function (_, i) { var a = i * Math.PI / 4; return '<circle cx="' + (12 + 7.6 * Math.sin(a)).toFixed(2) + '" cy="' + (12 - 7.6 * Math.cos(a)).toFixed(2) + '" r="1.9"/>'; }).join(''), hitze: '<path d="M12 3.6 19.6 19H4.4z"/>', suche: LUPE, meins: '<circle cx="12" cy="8" r="3.9"/><path d="M4.6 20a7.4 6.6 0 0 1 14.8 0z"/>' };
  function nav(k) { var o = ort().seite; return '<nav class="' + k + '" aria-label="' + T(U.kopf.hauptmenue) + '">' + SEITEN.filter(function (p) { return k !== 'oben' || p !== 'suche'; }).map(function (p) { return '<a href="#' + p + '"' + (p === o ? ' aria-current="page"' : '') + '>' + (k === 'fussleiste' ? '<svg viewBox="0 0 24 24" aria-hidden="true">' + ZEICHEN[p] + (p === 'europa' && ungesehen() ? '<circle class="punkt" cx="18.4" cy="5.6" r="4"/>' : '') + '</svg>' : '') + '<span>' + T(U.nav[p]) + (k === 'oben' && p === 'europa' && ungesehen() ? '<i class="punkt"></i>' : '') + '</span>' + (p === 'europa' && ungesehen() ? '<span class="vorlesen">, ' + esc(vor(neuestes())) + '</span>' : '') + '</a>'; }).join('') + '</nav>'; }
  function neuestes() { return M[D.europa.neueste] || D.europa.meldungen[0]; }
  function ungesehen() { var m = neuestes(); return !!m && !V && jetztMs() - new Date(m.zeit_utc) < 36e5 && Z.gesehen !== m.id; }  /* 「欧洲」旁边的小红点：一小时内有新的，还没点进去看过 */
  function kopf() {
    var d = html.dataset.modus === 'nacht'; return '<a class="sprung" href="#inhalt" data-tu="sprung">' + T(U.kopf.zum_inhalt) + '</a><header class="kopf"><a class="marke" href="#heute" aria-label="' + T(U.seite.name) + ', ' + T(U.kopf.zur_startseite) + '"><b>' + T(U.seite.name) + '</b><span>' + T(U.seite.motto) + '</span></a>' + nav('oben') +
      '<div class="rechts"><a class="such-knopf" href="#suche" data-tu="suche-auf"' + (ort().seite === 'suche' ? ' aria-current="page"' : '') + '><svg viewBox="0 0 24 24" aria-hidden="true">' + LUPE + '</svg><span>' + T(U.nav.suche) + '</span><kbd aria-hidden="true">/</kbd></a><div class="sprachen" role="group" aria-label="' + T(U.kopf.sprache) + '">' + [['zh', '中'], ['de', 'DE'], ['en', 'EN']].map(function (x) { if (O.sprachen) return '<a href="' + O.sprachen[x[0]] + '" data-sprach="' + x[0] + '" lang="' + x[0] + '" hreflang="' + (x[0] === 'zh' ? 'zh-CN' : x[0]) + '" aria-label="' + T(U.kopf['sprache_' + x[0]]) + '"' + (x[0] === s ? ' aria-current="true"' : '') + '>' + x[1] + '</a>'; return '<button type="button" data-tu="sprache" data-s="' + x[0] + '" lang="' + x[0] + '" aria-label="' + T(U.kopf['sprache_' + x[0]]) + '" aria-pressed="' + (x[0] === s) + '">' + x[1] + '</button>'; }).join('') + '</div><button type="button" class="lampe" data-tu="licht" aria-label="' + T(d ? U.kopf.zu_hell : U.kopf.zu_dunkel) + '" title="' + T(d ? U.kopf.zu_hell : U.kopf.zu_dunkel) + '"><img data-bild="schalter" src="' + pfad('schalter') + '" width="96" height="96" alt=""></button></div></header>';
  }
  function fuss() { var l = Object.assign({}, D.links, O.links || {}), u = U.fuss; return '<footer class="fuss"><p>' + [u.ki_hinweis, u.bild_hinweis, u.privat].map(function (x) { return T(x); }).join(s === 'zh' ? '' : ' ') + '</p><p class="links">' + (R && R.link ? '<a href="' + esc(reviewLink()) + '">' + T(R.etikett) + '</a>' : '') + [['impressum', u.impressum], ['datenschutz', u.datenschutz], ['quellen', u.quellen], ['archiv', u.archiv], ['schnittstelle', u.schnittstelle], ['rss', u.rss], ['neues', u.neues]].filter(function (x) { return l[x[0]]; }).map(function (x) { return '<a href="' + esc(l[x[0]]) + '">' + T(x[1]) + '</a>'; }).join('') + '</p>' + fehlerForm(null) + '</footer>'; }

  /* ---------- 路由：地址 # 后面写着在哪一页、开着哪一条 ---------- */
  /* #heute、#heute/新闻、#n-新闻（分享用的短写法，今天的往期的都行）、#thema-chips、#thema-chips/新闻、#suche/?q=眼镜&t=chips、#suche/新闻?q=眼镜 */
  function ort() {
    var roh = location.hash.slice(1), i = roh.indexOf('?'), w = new URLSearchParams(i < 0 ? '' : roh.slice(i + 1)), h = ''; try { h = decodeURIComponent(i < 0 ? roh : roh.slice(0, i)); } catch (e) {}
    if (/^n-[\w-]+$/.test(h)) h = 'heute/' + h.slice(2); var p = h.split('/'), th = /^thema-(.+)$/.exec(p[0]), gut = function (x) { return x && (TH[x] || x === 'erste-hand') ? x : ''; }, s0 = SEITEN.indexOf(p[0]) >= 0 ? p[0] : 'heute', thema = th ? gut(th[1]) : '';
    var o = { seite: s0, thema: thema, basis: thema ? 'thema-' + thema : s0, id: p[1] || '', q: '', t: '' }; if (s0 === 'suche') { o.q = (w.get('q') || '').slice(0, 80); o.t = gut(w.get('t')); } o.blick = o.basis + '|' + o.t; return o;
  }
  function anhang(q, th) { var w = []; if (q) w.push('q=' + encodeURIComponent(q)); if (th) w.push('t=' + th); return w.length ? '?' + w.join('&') : ''; }
  var jetzt = null, scrollt = {}, vorher = null, blatt;
  var BAU = { suche: seiteSuche, heute: seiteHeute, europa: seiteEuropa, hitze: seiteHitze, meins: seiteMeins };
  function zeichne(halten) {
    var o = ort(), y = window.scrollY; jetzt = o.blick; html.dataset.seite = o.seite; document.title = (o.thema ? themenname(o.thema) : t(U.nav[o.seite])) + ' · ' + t(U.seite.name); if (o.seite === 'europa' && ungesehen()) { Z.gesehen = neuestes().id; L.setz('gesehen', Z.gesehen); }
    var da = {}; $$('img[data-bild], .foto img').forEach(function (i) { if (i.complete && i.naturalWidth) { var q = i.getAttribute('src'); (da[q] = da[q] || []).push(i); } });  /* 已经画出来的图留着用，换语言、筛选时不闪 */
    haus.innerHTML = kopf() + '<main id="inhalt" tabindex="-1" class="seite ' + o.seite + (halten ? '' : ' neu') + '">' + BAU[o.seite]() + '</main>' + fuss() + nav('fussleiste') + '<button type="button" class="hoch" data-tu="hoch" aria-label="' + T(U.kopf.nach_oben) + '" title="' + T(U.kopf.nach_oben) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20V5M5.5 11.5 12 5l6.5 6.5"/></svg></button><div class="meldung" role="status" aria-live="polite"></div><dialog class="blatt" aria-labelledby="blatt-titel"></dialog><dialog class="gross-blatt" aria-label="' + T(U.foto.gross) + '"></dialog>';
    $$('img[data-bild], .foto img').forEach(function (i) { var l = da[i.getAttribute('src')], a = l && l.shift(); if (a) { a.alt = i.alt; if (i.getAttribute('style')) a.setAttribute('style', i.getAttribute('style')); else a.removeAttribute('style'); i.replaceWith(a); } });
    var gb = $('.gross-blatt'); gb.addEventListener('cancel', function (e) { e.preventDefault(); fotoZu(); }); gb.addEventListener('click', function (e) { if (e.target === gb || e.target.classList.contains('gross-innen')) fotoZu(); }); blatt = $('.blatt'); blatt.addEventListener('cancel', function (e) { e.preventDefault(); zu(); }); blatt.addEventListener('click', function (e) { if (e.target === blatt) zu(); });
    katHer(); umbruch($('#inhalt')); raum(); if (halten) window.scrollTo(0, y); sofort(); streifenAn(); if (document.readyState === 'complete') nachholen(); else addEventListener('load', nachholen, { once: true });
  }
  function sofort() { /* 这一屏看得见的画，不管屏幕多高，都马上取、和字一起出来 */
    var l = $$('#inhalt img[loading=lazy]').filter(function (i) { var r = i.getBoundingClientRect(); return r.bottom > 0 && r.top < window.innerHeight; }); l.forEach(function (i) { i.decoding = 'sync'; i.loading = 'eager'; });
  }
  var holt; function nachholen() { /* 首屏的画到齐了、手头空了，再把下面的画取来，往下滚不用等。开了省流量或网很慢就不取 */
    var c = navigator.connection; clearTimeout(holt); if (c && (c.saveData || /2g/.test(c.effectiveType))) return;
    holt = setTimeout(function () { $$('#inhalt img[loading=lazy]').forEach(function (i) { i.loading = 'eager'; }); }, 500);
  }
  function lauf() {
    var o = ort(); if (o.blick !== jetzt) { if (jetzt) { scrollt[jetzt] = vorher; } if (o.seite === 'suche') zeigen = 40; zeichne(); window.scrollTo(0, scrollt[o.blick] && zurueck ? scrollt[o.blick] : 0); if (!erst) $('#inhalt').focus({ preventScroll: true }); }
    zurueck = false; var k = o.id.indexOf('karte-') === 0 ? D.meins.karten.filter(function (x) { return 'karte-' + x.id === o.id; })[0] : null, m = Object.prototype.hasOwnProperty.call(M, o.id) ? M[o.id] : null, feld = $('#suchfeld');
    if (feld && feld.value !== o.q) { feld.value = o.q; ergebnisNeu(); }
    if (m || k) { auf(m ? detail(m) : detailKarte(k), m); if (m && m.archiv && !m.voll && window.SUCHE) window.SUCHE.ergaenze(m, O.voll, D).then(function (neu) { if (neu && ort().id === m.id && blatt.open) { var y = blatt.scrollTop; auf(detail(m), m); blatt.scrollTop = y; } }); } else { if (blatt.open) blatt.close(); var da = o.id && document.getElementById(o.id); if (da) { if (da.tagName === 'DETAILS') da.open = true; da.scrollIntoView(); } else if (o.id) spaeter(o.id); }
    erst = false;
  }
  function spaeter(id) { /* 今天没有这条：先去往期里找，找到了照样打开；真没有才说一声 */
    if (archiv || !window.SUCHE) return sag(t(W.weg), null, 7000); sag(t(U.suche.laedt)); archivHolen().then(function () { if (ort().id !== id) return; if (M[id]) lauf(); else sag(t(W.weg), null, 7000); });
  }
  var erst = true, zurueck = false, inn = 0;
  function auf(inhalt, m) {
    var teil = m ? '<button type="button" class="teilen" data-tu="teilen" data-id="' + m.id + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V4M7.5 8 12 3.5 16.5 8M5 12.5V20h14v-7.5"/></svg><span>' + T(U.meldung.teilen) + '</span></button>' : '';
    blatt.innerHTML = '<div class="blatt-innen"><div class="zu-leiste"><button type="button" class="zu" data-tu="zu" aria-label="' + T(U.kopf.schliessen) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg><span>' + T(U.kopf.zurueck) + '</span></button>' + teil + '</div>' + inhalt + '</div>'; if (!blatt.open) blatt.showModal(); umbruch(blatt); blatt.scrollTop = 0; $('#blatt-titel', blatt).focus({ preventScroll: true });
    if (m && Z.gelesen.indexOf(m.id) < 0) { Z.gelesen.push(m.id); L.setz('gelesen', Z.gelesen); merkeGelesen(m); $$('[data-stueck="' + m.id + '"]').forEach(function (e) { e.classList.add('gelesen'); }); }
  }
  function zu() { if (inn > 0) history.back(); else { var o = ort(); location.hash = o.basis + (o.q || o.t ? '/' + anhang(o.q, o.t) : ''); } }
  /* ---------- 看大图：图下面写着出处，出处能点；往下一拉就关 ---------- */
  function fotoAuf(m) {
    var f = fotoVon(m), g = $('.gross-blatt'); if (!f || !g) return;
    g.innerHTML = '<div class="gross-innen"><button type="button" class="gross-zu" data-tu="foto-zu" aria-label="' + T(U.kopf.schliessen) + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button><figure><div class="lupe-rahmen"><img src="' + esc(WU + f['图']['文件']) + '" alt="' + esc(fotoText(f)) + '" data-tu="foto-nah"></div><figcaption><p>' + esc(fotoText(f)) + '</p><p class="nachweis">' + nachweis(f) + '</p><p class="ziehen">' + T(U.foto.ziehen) + '</p></figcaption></figure></div>';
    g.showModal(); $('.gross-zu', g).focus(); try { history.pushState({ foto: 1 }, ''); } catch (e) {}  /* 手机上习惯用后退关图：后退只关图，新闻还开着 */
  }
  function fotoZu() { var g = $('.gross-blatt'); if (!g || !g.open) return; if (history.state && history.state.foto) history.back(); else g.close(); }
  (function () {
    var y0 = null, x0 = 0, dy = 0, innen = function () { return $('.gross-innen'); };
    document.addEventListener('touchstart', function (e) { var g = $('.gross-blatt'); y0 = g && g.open && !$('.nah', g) && e.touches.length === 1 ? e.touches[0].clientY : null; x0 = e.touches[0].clientX; dy = 0; }, { passive: true });
    document.addEventListener('touchmove', function (e) { if (y0 == null) return; if (e.touches.length > 1) { y0 = null; innen().style.transform = ''; return; } dy = Math.max(0, e.touches[0].clientY - y0); if (Math.abs(e.touches[0].clientX - x0) > dy) dy = 0; innen().style.transform = dy ? 'translateY(' + dy + 'px)' : ''; if (dy) e.preventDefault(); }, { passive: false });
    var ende = function () { if (y0 == null) return; y0 = null; if (dy > 90) fotoZu(); else if (innen()) innen().style.transform = ''; }; document.addEventListener('touchend', ende, { passive: true }); document.addEventListener('touchcancel', function () { dy = 0; ende(); }, { passive: true });
  })();
  var wisch = null;  /* 手机上往右一划就关上；从屏幕最边上起划的留给系统自己的返回 */
  document.addEventListener('touchstart', function (e) { var q = e.touches[0]; wisch = blatt && blatt.open && !$('.gross-blatt[open]') && e.touches.length === 1 && q.clientX > 32 ? [q.clientX, q.clientY] : null; }, { passive: true });
  document.addEventListener('touchend', function (e) { if (!wisch || !blatt.open) return; var q = e.changedTouches[0], x = q.clientX - wisch[0], y = Math.abs(q.clientY - wisch[1]); wisch = null; if (x > 90 && y < 60) zu(); }, { passive: true });
  addEventListener('scroll', function () { if (!blatt || !blatt.open) vorher = window.scrollY; html.classList.toggle('unten', window.scrollY > 60); html.classList.toggle('weit-unten', window.scrollY > innerHeight); streifenAn(); }, { passive: true }); var neuGross = 0; addEventListener('resize', function () { cancelAnimationFrame(neuGross); neuGross = requestAnimationFrame(function () { streifenAn(); umbruchAlles(); }); });
  addEventListener('hashchange', function () { lauf(); einzug(); }); addEventListener('popstate', function () { var g = $('.gross-blatt'); if (g && g.open) return g.close(); zurueck = true; });

  /* ---------- 一句提示 ---------- */
  var uhr; function sag(x, rueck, dauer) { var e = blatt && blatt.open ? (function () { var y = $('.meldung', blatt); if (!y) { y = document.createElement('div'); y.className = 'meldung'; y.setAttribute('role', 'status'); blatt.appendChild(y); } return y; })() : $('#haus > .meldung'); e.innerHTML = '<span>' + esc(x) + '</span>' + (rueck ? '<button type="button" data-tu="rueck">' + T(U.meins.rueckgaengig) + '</button>' : ''); e.classList.add('da'); rueckT = rueck; clearTimeout(uhr); uhr = setTimeout(function () { e.classList.remove('da'); }, dauer || (rueck ? 6000 : 2800)); }
  var rueckT = null;
  function kopiere(x, ok) {
    var gut = function () { sag(ok || t(U.meins.kopiert)); }, alt = function () { var a = document.createElement('textarea'); a.value = x; a.style.cssText = 'position:fixed;top:0;left:0;opacity:0'; (blatt && blatt.open ? blatt : document.body).appendChild(a); a.select(); var g = false; try { g = document.execCommand('copy'); } catch (e) {} a.remove(); g ? gut() : sag(t(U.meins.kopieren_ging_nicht)); };
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(x).then(gut, alt); else alt();
  }

  /* ---------- 亮暗：灯一开，光从灯那里漫开 ---------- */
  function licht(m) {
    var setz = function () { html.dataset.modus = m; $('meta[name=theme-color]').content = m === 'nacht' ? '#14313a' : '#e4ebeb'; $$('img[data-bild]').forEach(function (i) { i.src = pfad(i.dataset.bild, i.dataset.stufe); }); var b = $('.lampe'), d = m === 'nacht'; if (b) { b.setAttribute('aria-label', t(d ? U.kopf.zu_hell : U.kopf.zu_dunkel)); b.title = t(d ? U.kopf.zu_hell : U.kopf.zu_dunkel); } };
    if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return setz();
    Promise.race([vorladen(m), new Promise(function (f) { setTimeout(f, 900); })]).then(function () {
      var r = $('.lampe').getBoundingClientRect(), x = r.left + r.width * .42, y = r.top + r.height * .36, R = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
      document.startViewTransition(setz).ready.then(function () { html.animate({ clipPath: ['circle(0 at ' + x + 'px ' + y + 'px)', 'circle(' + R + 'px at ' + x + 'px ' + y + 'px)'] }, { duration: 680, easing: 'cubic-bezier(.3,.1,.2,1)', pseudoElement: '::view-transition-new(root)' }); }).catch(function () {});
    });
  }
  function vorladen(m) { /* 先把屏幕上这几张画的另一套光拿好，换的时候才不会闪 */
    var alt = 'bilder/' + html.dataset.modus + '/', l = $$('img[data-bild]').filter(function (i) { var r = i.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight && r.width; });
    return Promise.all(l.map(function (i) { var n = new Image(); n.src = pfad(i.dataset.bild, i.dataset.stufe).replace(alt, 'bilder/' + m + '/'); return n.decode ? n.decode().catch(function () {}) : 0; }));
  }

  /* ---------- 点了什么 ---------- */
  function umschalten(l, id) { var i = l.indexOf(id); if (i < 0) l.unshift(id); else l.splice(i, 1); return i < 0; }
  var TU = {
    licht: function () { var m = html.dataset.modus === 'nacht' ? 'tag' : 'nacht'; L.setz('modus', m); try { localStorage.setItem('kin-theme', m === 'nacht' ? 'dark' : 'light'); } catch (e) {} licht(m); },
    sprache: function (b) { var alt = s; s = b.dataset.s; html.dataset.s = s; html.lang = s === 'zh' ? 'zh-CN' : s; L.setz('sprache', s); if (/[?&]sprache=/.test(location.search)) try { history.replaceState(history.state, '', location.href.replace(/([?&])sprache=[a-z]*&?/, '$1').replace(/[?&](?=#|$)/, '')); } catch (e) {} if (Z.wahl.sprache === alt) { Z.wahl.sprache = s; L.setz('wahl', Z.wahl); } zeichne(true); lauf(); $('[data-tu=sprache][data-s=' + s + ']').focus({ preventScroll: true }); },
    sprung: function (b, e) { e.preventDefault(); $('#inhalt').focus(); },
    merken: function (b) { var id = b.dataset.id, an = umschalten(Z.gemerkt, id); L.setz('gemerkt', Z.gemerkt); if (an) MERK[id] = M[id]; else delete MERK[id]; L.setz('merk', MERK); $$('[data-tu=merken][data-id="' + id + '"]').forEach(function (k) { k.setAttribute('aria-pressed', an); if (k.dataset.wort) k.textContent = t(an ? U.meldung.gemerkt : U.meldung.merken); else k.setAttribute('aria-label', t(an ? U.meldung.nicht_mehr_merken : U.meldung.merken)); }); sag(t(an ? U.meldung.gemerkt : U.meldung.nicht_mehr_merken)); },
    mehr: function (b) { var k = b.dataset.k; Z.mehr[k] = !Z.mehr[k]; zeichne(true); var n = $('[data-tu=mehr][data-k=' + k + ']'); if (n) n.focus({ preventScroll: true }); },
    nurneu: function () { Z.nurNeu = !Z.nurNeu; zeichne(true); $('[data-tu=nurneu]').focus({ preventScroll: true }); },
    land: function (b) { var k = b.classList.contains('auf-land') ? '.auf-land' : '.wahl', l = b.dataset.land; Z.land = k === '.auf-land' && Z.land === l ? '' : l; zeichne(true); $(k + '[data-land="' + l + '"]').focus({ preventScroll: true }); },
    folgen: function (b) { var an = umschalten(Z.themen, b.dataset.id); L.setz('themen', Z.themen); b.setAttribute('aria-pressed', an); },
    waehle: function (b) { var g = b.dataset.gr, id = b.dataset.id, w = Z.wahl; if (g === 'themen') { var i = w.themen.indexOf(id); if (i < 0) w.themen.push(id); else w.themen.splice(i, 1); b.setAttribute('aria-pressed', i < 0); } else { w[g] = g === 'anzahl' ? +id : id; $$('[data-gr=' + g + ']').forEach(function (k) { k.setAttribute('aria-pressed', k === b); }); } L.setz('wahl', w); $('#prompt').innerHTML = zettel(g === 'anzahl' ? 'auswahl' : g); $('.streifen-text').innerHTML = streifenText(g); streifenAuf(false); },
    streifen: function (b) { streifenAuf(b.getAttribute('aria-expanded') !== 'true'); },
    mit: function (b) { Z.mitMeldungen = !Z.mitMeldungen; L.setz('mit', Z.mitMeldungen); b.setAttribute('aria-pressed', Z.mitMeldungen); $('#prompt').classList.toggle('lang', Z.mitMeldungen); $('#prompt').innerHTML = zettel('oeffnen'); },
    kopieren: function () { kopiere(promptText(Z.wahl, Z.mitMeldungen)); },
    speichern: function () { var f = $('.benennen'); f.hidden = !f.hidden; if (!f.hidden) f.name.focus(); },
    'kopiere-prompt': function (b) { kopiere(Z.prompts[b.dataset.i].text); },
    'lade-prompt': function (b) { var p = Z.prompts[b.dataset.i]; Z.wahl = JSON.parse(JSON.stringify(p.wahl)); Z.mitMeldungen = !!p.mit; L.setz('wahl', Z.wahl); zeichne(); $('.bauen').scrollIntoView(); },
    'loesche-prompt': function (b) { var i = +b.dataset.i, p = Z.prompts.splice(i, 1)[0]; L.setz('prompts', Z.prompts); zeichne(true); sag(t(U.meins.geloescht), function () { Z.prompts.splice(i, 0, p); L.setz('prompts', Z.prompts); zeichne(true); }); },
    rueck: function () { var f = rueckT; rueckT = null; if (f) f(); },
    'kopiere-karte': function (b) { kopiere(t(D.meins.karten.filter(function (k) { return k.id === b.dataset.id; })[0].prompt)); },
    'an-ki': function (b) { var x = promptText(Z.wahl, true, M[b.dataset.id]), p = $('.fuer-ki', blatt); p.hidden = false; $('.prompt', p).textContent = x; kopiere(x); },
    link: function (b) { kopiere(teilUrl(M[b.dataset.id]), t(U.meldung.link_kopiert)); },
    teilen: function (b) { /* 手机、平板弹出系统自己的分享；电脑，或者系统不给分享，就复制链接 */
      var m = M[b.dataset.id], u = teilUrl(m), kop = function () { kopiere(u, t(U.meldung.link_kopiert)); };
      if (navigator.share && matchMedia('(pointer: coarse)').matches) navigator.share({ title: t(m.titel), text: t(m.titel), url: u }).catch(function (e) { if (!e || e.name !== 'AbortError') kop(); }); else kop();
    },
    leeren: function (b) { b.hidden = true; $('.sicher').hidden = false; $('[data-tu=doch-nicht]').focus(); }, 'doch-nicht': function () { $('.sicher').hidden = true; $('[data-tu=leeren]').hidden = false; $('[data-tu=leeren]').focus(); },
    wirklich: function () { L.leer(); MERK = {}; Z = { themen: [], gemerkt: [], gelesen: [], prompts: [], wahl: wahl0(), nurNeu: false, land: '', mehr: {}, mitMeldungen: false }; zeichne(true); },
    'suche-auf': function (b, e) { e.preventDefault(); sucheAuf(); },
    'feld-leeren': function () { var f = $('#suchfeld'); f.value = ''; tippe(); f.focus(); },
    'mehr-treffer': function () { var n = zeigen; zeigen += 40; ergebnisNeu(); var a = $$('.zeilen .titel a')[n]; if (a) a.focus({ preventScroll: true }); },
    'auch-rest': function () { Z.auchRest = true; restHolen(); ergebnisNeu(); },
    'archiv-nochmal': function () { archivFehlt = false; ergebnisNeu(); archivHolen().then(ergebnisNeu); },
    'fehler-kopieren': function (b) { var f = b.closest('.fehler-form'); kopiere(fehlerText(M[f.dataset.id], $('textarea', f).value.trim()), t(U.meins.kopiert)); },
    springe: function (b, ev) { ev.preventDefault(); var e = document.getElementById(b.dataset.ziel); if (!e) return; e.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); e.setAttribute('tabindex', '-1'); e.focus({ preventScroll: true }); },
    foto: function (b) { fotoAuf(M[b.dataset.id]); }, 'foto-zu': fotoZu, 'foto-nah': function (b, e) { /* 点一下放大到点的那一处，再点一下还原 */ var w = b.parentNode, q = b.getBoundingClientRect(), x = (e.clientX - q.left) / q.width, y = (e.clientY - q.top) / q.height, an = b.classList.toggle('nah'); if (an) { w.scrollLeft = x * b.offsetWidth - w.clientWidth / 2; w.scrollTop = y * b.offsetHeight - w.clientHeight / 2; } },
    'umzug-text': function () { var st = stand(); kopiere(JSON.stringify(window.UMZUG.packe(st)), t(U.umzug.text_kopiert, { n: st.gemerkt.length })); },
    'umzug-datei': function () { var a = document.createElement('a'), u = URL.createObjectURL(new Blob([JSON.stringify(window.UMZUG.packe(stand()), null, 1)], { type: 'application/json' })); a.href = u; a.download = 'merkliste-' + berlin(new Date()).tag + '.json'; document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(u); }, 4000); },
    'umzug-link': function () { var st = stand(); window.UMZUG.zuLink(st).then(function (x) { if (!x) return sag(t(U.umzug.link_lang), null, 6000); kopiere(hier() + '#meins?umzug=' + x, t(U.umzug.link_kopiert, { n: st.gemerkt.length })); }); },
    'umzug-holen': function () { uebernehmen(window.UMZUG.lies($('#umzug-text').value.trim(), TH)); },
    hoch: function () { window.scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); $('#inhalt').focus({ preventScroll: true }); },
    zu: zu
  };
  document.addEventListener('change', function (e) { var f = e.target; if (f.id !== 'umzug-datei' || !f.files[0]) return; if (f.files[0].size > 2e7) return uebernehmen(null); f.files[0].text().then(function (x) { uebernehmen(window.UMZUG.lies(x, TH)); }, function () { uebernehmen(null); }); });
  function einzug() { /* 点开了搬家链接：收进来，再把那一长串从网址里拿掉 */
    var x = /^#meins\?umzug=([\w-]+)$/.exec(location.hash); if (!x || !window.UMZUG) return; try { history.replaceState(null, '', '#meins'); } catch (e) {} window.UMZUG.ausLink(x[1], TH).then(uebernehmen);
  }
  document.addEventListener('input', function (e) { var f = e.target.closest && e.target.closest('.fehler-form'); if (f) $('[data-fehler]', f).href = fehlerMail(M[f.dataset.id], e.target.value.trim()); });
  function sucheAuf() { var f = $('#suchfeld'); if (!f) { location.hash = 'suche'; lauf(); f = $('#suchfeld'); } f.focus(); f.select(); }
  function tippe() { var f = $('#suchfeld'), o = ort(), q = f.value.trim(); zeigen = 40; try { history.replaceState(null, '', '#suche' + (q || o.t ? '/' + anhang(q, o.t) : '')); } catch (e) {} ergebnisNeu(); }
  var tippt; document.addEventListener('input', function (e) { if (e.target.id !== 'suchfeld') return; clearTimeout(tippt); tippt = setTimeout(tippe, 120); });
  document.addEventListener('keydown', function (e) { if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || /^(input|textarea|select)$/i.test(e.target.tagName) || e.target.isContentEditable || $('dialog[open]')) return; e.preventDefault(); sucheAuf(); });
  document.addEventListener('click', function (e) { var b = e.target.closest('[data-tu]'); if (b && TU[b.dataset.tu]) { TU[b.dataset.tu](b, e); return; } var sp = e.target.closest('a[data-sprach]'); if (sp && !V) { var alt = s, neu = sp.dataset.sprach; L.setz('sprache', neu); try { localStorage.setItem('lang', neu); } catch (x) {} if (Z.wahl.sprache === alt) { Z.wahl.sprache = neu; L.setz('wahl', Z.wahl); } e.preventDefault(); location.href = sp.getAttribute('href') + location.hash; return; }
    if (O.seite && !e.defaultPrevented && !e.button && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) { var n = e.target.closest('a[href]'), id = n && !n.target && vonSeite(n.getAttribute('href')); if (id && M[id]) { e.preventDefault(); var ziel = tischlink(id).replace(/&amp;/g, '&'); if (n.closest('.weiter')) location.replace(ziel); else { if (ziel !== location.hash) inn++; location.hash = ziel; } return; } }
    var a = e.target.closest('a[href^="#"]'); if (a && a.closest('.weiter')) { e.preventDefault(); location.replace(a.getAttribute('href')); return; } if (a && a.getAttribute('href') !== location.hash) inn++; });
  document.addEventListener('submit', function (e) { var f = e.target; if (f.classList.contains('suchform')) { e.preventDefault(); clearTimeout(tippt); tippe(); f.q.blur(); return; } if (!f.classList.contains('benennen')) return; e.preventDefault(); var n = f.name.value.trim() || t(D.meins.rollen.filter(function (r) { return r.id === Z.wahl.rolle; })[0].name) + ' · ' + t(D.meins.toene.filter(function (r) { return r.id === Z.wahl.ton; })[0].name); Z.prompts.unshift({ name: n, text: promptText(Z.wahl, Z.mitMeldungen), wahl: JSON.parse(JSON.stringify(Z.wahl)), mit: Z.mitMeldungen, s: s }); L.setz('prompts', Z.prompts); zeichne(true); sag(t(U.meins.gespeichert)); });
  document.addEventListener('pointerover', function (e) { var b = e.target.closest && e.target.closest('.lampe'); if (b && !b.dataset.warm) { b.dataset.warm = 1; vorladen(html.dataset.modus === 'nacht' ? 'tag' : 'nacht'); } });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) { if (L.lies('modus', null) == null) licht(e.matches ? 'nacht' : 'tag'); });

  if (V) { /* 不开浏览器，把页面先印好。V.eintraege：往期和以前的新闻，一条一条加进来 */
    (V.meldungen || []).forEach(function (m) { if (!M[m.id]) M[m.id] = m; });
    V.fertig({ M: M, start: function () { return kopf() + '<main id="inhalt" tabindex="-1" class="seite heute">' + seiteHeute() + '</main>' + fuss() + nav('fussleiste'); }, kopf: kopf, fuss: function () { return fuss() + nav('fussleiste'); }, detail: function (m) { return detail(m); },
      anKi: function (m) { return promptText(wahl0(), true, m); }, archivEintrag: function (i) { return window.SUCHE.eintrag(i, D); }, zeit: fest0, U: U, t: t }); return;
  }
  zeichne(!!haus.firstElementChild); lauf(); einzug(); if (document.fonts) { document.fonts.ready.then(umbruchAlles); document.fonts.addEventListener('loadingdone', umbruchAlles); }  /* 字体到齐，宽度才准，再排一次 */
})();
