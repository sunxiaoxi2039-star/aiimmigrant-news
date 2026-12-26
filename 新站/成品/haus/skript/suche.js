/* 往期：取来、理成和当天新闻一样的样子、搜。页面怎么画在 haus.js，这里不碰页面。
   往期索引的样子不挑：{days:[{items:[…]}]}、{items:[…]}、{selected:[…],fresh_24h:[…]}，或者直接一个数组，都认。
   每条要有网址和标题；标题可以写成 title 或 titel，三种语言各一份。themen、erste_hand 有就用，没有就从栏目和网址推。 */
(function () {
  'use strict';
  var SPR = ['zh', 'de', 'en'], RUBRIK = { '模型': 'modelle', '研究': 'forschung', modelle: 'modelle', forschung: 'forschung', marketing: 'marketing', china: 'china', robotik: 'roboter' };
  /* 一个字对一个字地变小写、去掉重音，长度不变，标黄的位置才对得上 */
  function glatt(x) { return Array.from(String(x || '')).map(function (c) { var k = c.normalize('NFD').charAt(0).toLowerCase(); return k.length === c.length ? k : c; }).join(''); }
  function norm(u) { return String(u || '').replace(/^https?:\/\/(www\.)?/, '').split('#')[0].replace(/\?.*$/, function (q) { return /mp\.weixin|ycombinator/.test(u) ? q : ''; }).replace(/\/+$/, ''); }
  function host(u) { return norm(u).split('/')[0]; }
  function drei(o, sonst) {
    o = typeof o === 'string' ? { zh: o, de: o, en: o } : o || {}; var r = {}, da = o.en || o.de || o.zh || sonst || '';
    SPR.forEach(function (s) { r[s] = String(o[s] || da); }); return r;
  }
  function ehrlich(o) { o = o && typeof o === 'object' ? o : {}; return { zh: String(o.zh || ''), de: String(o.de || ''), en: String(o.en || '') }; }  /* 没译的句子就空着，不拿别的语言顶 */
  function sicher(u) { return /^https?:\/\/[^\s"'<>]+$/i.test(u || '') ? u : ''; }
  function amtlich(u, liste) { var h = host(u); return liste.some(function (a) { return h === a || h.slice(-a.length - 1) === '.' + a; }); }

  /* 往期里的一条 → 页面认得的一条新闻 */
  function eintrag(i, D) {
    if (i.u) i = { id: i.i, url: i.u, tag: i.d, rubriken: i.r, source: { name: i.s }, title: { zh: i.zh, de: i.de, en: i.en, src: i.o || i.en || i.de || i.zh }, themen: i.t, foto: i.foto };  /* 往期索引 search.json 的短字段 */
    var url = sicher(i.url), zeit = i.zeit_utc || i.published_utc || i.first_seen_utc, nurTag = !zeit; if (nurTag && /^\d{4}-\d\d-\d\d$/.test(i.tag || '')) zeit = i.tag + 'T11:00:00Z'; if (!url || !zeit || isNaN(new Date(zeit))) return null;
    var ti = i.titel || i.title || {}, src = String(ti.src || i.originaltitel || '').replace(/^\[[^\]]*\]\s*/, ''), titel = drei(ti, src); if (!titel.zh) return null;
    var id = String(i.id || '').replace(/[^\w-]/g, ''), q = i.quelle || i.source || {}, h = host(url), haus = D.quellen.filter(function (x) { return host(x.startseite) === h; })[0], name = haus ? haus.quelle : String(typeof q === 'string' ? q : q.name || h).replace(/^www\./, '');
    var th = i.themen || (i.rubriken || []).concat(i.category || []).map(function (x) { return RUBRIK[x]; }).filter(function (x, n, l) { return x && l.indexOf(x) === n; });
    return { id: /^[a-z]/i.test(id) && !/^[0-9a-f]{12}$/.test(id) ? id : 'a-' + (id || window.STIFT.saat(norm(url)).toString(36)), titel: titel, satz: ehrlich(i.satz || i.one_liner), warum: ehrlich(i.warum || i.why_it_matters), unuebersetzt: typeof ti === 'string' ? {} : { zh: !ti.zh || !/[\u4e00-\u9fff]/.test(ti.zh) && ti.zh === (ti.en || src), de: !ti.de || /[\u4e00-\u9fff]/.test(ti.de), en: !ti.en || /[\u4e00-\u9fff]/.test(ti.en) }, quelle: name, quelle_name: haus ? haus.quelle_name : drei(name),
      sprache_name: null, url: url, originaltitel: src, zeit_utc: new Date(zeit).toISOString(), thema: th[0] || '', themen: th, haeuser: 1, haeuser_europa: 0, berichte: [], stuetzen: [], original: null, zitat: i.quote_en ? { text: String(i.quote_en), sprache: /[\u4e00-\u9fff]/.test(i.quote_en) ? 'zh' : 'en', uebersetzung: null, quelle: name, url: url } : null, ort: null, grundlage: 'auszug', bezahlt: false,
      erste_hand: i.erste_hand != null ? !!i.erste_hand : amtlich(url, D.erste_hand_adressen || []), foto: foto(i.foto), frueher: 1, archiv: 1, nur_tag: nurTag };
  }
  function foto(f) { /* 和 新站/配图.json 一样的样子，缺出处的不要 */ return f && f['图'] && f['许可'] && f['出处小字'] && sicher(f['图']['图的页面']) ? f : null; }
  function flach(d) { if (Array.isArray(d)) return d; var l = []; (d.days || d.tage || []).forEach(function (t) { l = l.concat((t.items || t.meldungen || []).map(function (i) { return Object.assign({ tag: t.date || t.datum }, i); })); }); ['items', 'meldungen', 'selected', 'fresh_24h'].forEach(function (k) { if (Array.isArray(d[k])) l = l.concat(d[k]); }); return l; }

  function teile(d) { /* 往期多了以后，早的条目拆在 parts 里，搜全部时一起读 */ return Promise.all((d.parts || []).map(function (p) { return p && p.url ? fetch(p.url).then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; }) : {}; })).then(function (l) { return [d].concat(l); }); }
  /* 往期索引只有标题。打开一条的时候，再去整份往期里把一句话、为什么、几点补上 */
  var voll = null; function ergaenze(m, urls, D) {
    if (!m.archiv || m.voll || !urls || !urls.length) return Promise.resolve(false);
    voll = voll || urls.reduce(function (v, u) { return v.catch(function () { return fetch(u).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }); }); }, Promise.reject(new Error('-'))).then(function (d) { var k = {}; flach(d).forEach(function (i) { var x = eintrag(i, D); if (x) k[norm(x.url)] = x; }); return k; });
    return voll.then(function (k) { var x = k[norm(m.url)]; m.voll = 1; if (!x) return false; ['satz', 'warum', 'zeit_utc', 'nur_tag', 'zitat'].forEach(function (f) { m[f] = x[f]; }); return true; }, function () { voll = null; return false; });
  }
  var holt = null;
  function hole(gruppen, D, fotos) { /* 挨组试，第一组全拿到、里面真有东西，就用它 */
    if (holt) return holt;
    holt = (gruppen || []).reduce(function (vorher, g) {
      return vorher.catch(function () { return Promise.all(g.map(function (u) { return fetch(u).then(function (r) { if (!r.ok) throw new Error(u + ' ' + r.status); return r.json().then(teile); }); })).then(function (ds) {
        var da = {}, l = [], bild = {}; (fotos || []).forEach(function (f) { bild[norm(f.url)] = f.foto; }); [].concat.apply([], ds).forEach(function (d) { flach(d).forEach(function (i) { var m = eintrag(i, D), k = m && norm(m.url); if (m && !da[k]) { if (!m.foto) m.foto = foto(bild[k]); da[k] = 1; l.push(m); } }); }); if (!l.length) throw new Error('leer'); return l; }); });
    }, Promise.reject(new Error('kein Archiv')));
    holt.catch(function () { holt = null; }); return holt;
  }

  function heu(m, D) { /* 一条新闻里能搜的全部文字：三种语言的标题、句子、来源、题材，再加原文标题 */
    if (!m._heu) Object.defineProperty(m, '_heu', { value: glatt([m.titel, m.satz, m.warum, m.quelle_name].map(function (o) { return o ? SPR.map(function (s) { return o[s]; }).join('\n') : ''; }).concat(m.originaltitel, m.quelle, (m.themen || []).map(function (t) { var x = D.themen.filter(function (y) { return y.id === t; })[0]; return x ? SPR.map(function (s) { return x.name[s]; }).join('\n') : ''; }), (m.berichte || []).map(function (b) { return b.originaltitel + ' ' + b.quelle; })).join('\n')), enumerable: false });
    return m._heu;
  }
  function woerter(q) { return glatt(q).split(/[\s,，、]+/).filter(Boolean); }
  function passt(m, w, D) { var h = heu(m, D); return w.every(function (x) { return h.indexOf(x) >= 0; }); }
  function gelb(text, w, esc) { /* 搜到的词标黄 */
    var g = glatt(text), an = []; w.forEach(function (x) { for (var i = g.indexOf(x); i >= 0; i = g.indexOf(x, i + x.length)) for (var k = 0; k < x.length; k++) an[i + k] = 1; });
    var o = '', auf = 0; for (var i = 0; i < text.length; i++) { if (!!an[i] !== !!auf) { o += auf ? '</mark>' : '<mark>'; auf = !auf; } o += esc(text.charAt(i)); } return o + (auf ? '</mark>' : '');
  }
  window.SUCHE = { hole: hole, ergaenze: ergaenze, eintrag: eintrag, norm: norm, sicher: sicher, foto: foto, drei: drei, woerter: woerter, passt: passt, gelb: gelb };
})();
