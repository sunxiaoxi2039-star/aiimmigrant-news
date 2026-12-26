/* 收藏备份和搬家：打包、解开。外面来的内容一律当陌生东西：只挑认得的字段，网址只收 http 和 https。
   备份文件是普通 JSON，带着每条新闻的标题和句子，过了很久再导入也看得到。搬家链接是同一份东西压小了，放在网址 # 后面，不经过任何服务器。 */
(function () {
  'use strict';
  var ART = 'schreibtisch-merkliste', SPR = ['zh', 'de', 'en'], MAX = 7600;
  function klein(m) { /* 一条收藏只留看得到、打得开要用的 */
    var o = { i: m.id, u: m.url, z: m.zeit_utc, q: m.quelle, t: SPR.map(function (s) { return m.titel[s] || ''; }), s: SPR.map(function (s) { return (m.satz || {})[s] || ''; }), h: (m.themen && m.themen.length ? m.themen : [m.thema]).filter(Boolean) };
    var w = SPR.map(function (s) { return (m.warum || {})[s] || ''; }); if (w.join('')) o.w = w; if (m.erste_hand) o.e = 1; if (m.archiv) o.a = 1; if (m.nur_tag) o.d = 1; return o;
  }
  function text(x, n) { return typeof x === 'string' ? x.slice(0, n) : ''; }
  function gross(o, themen) { /* 解开一条；认不出就不要 */
    if (!o || !/^[\w-]{1,120}$/.test(o.i) || !window.SUCHE.sicher(o.u) || !Array.isArray(o.t) || isNaN(new Date(o.z))) return null;
    var d = function (l, n) { l = Array.isArray(l) ? l : []; return { zh: text(l[0], n), de: text(l[1], n), en: text(l[2], n) }; }, q = text(o.q, 80), th = (Array.isArray(o.h) ? o.h : []).filter(function (x) { return themen[x]; }).slice(0, 5), ti = d(o.t, 300); if (!ti.zh && !ti.de && !ti.en) return null;
    var haus = window.DATEN.quellen.filter(function (x) { return x.quelle === q; })[0]; return { id: o.i, titel: window.SUCHE.drei(ti), satz: d(o.s, 800), warum: d(o.w, 800), quelle: q, quelle_name: haus ? haus.quelle_name : { zh: q, de: q, en: q }, sprache_name: null, url: o.u, originaltitel: '', zeit_utc: new Date(o.z).toISOString(), thema: th[0] || '', themen: th, haeuser: 1, haeuser_europa: 0,
      berichte: [], stuetzen: [], original: null, zitat: null, ort: null, grundlage: 'auszug', bezahlt: false, erste_hand: !!o.e, foto: null, frueher: 1, archiv: o.a ? 1 : 0, nur_tag: !!o.d };
  }
  function packe(stand) { return { art: ART, version: 1, gemerkt: stand.gemerkt.map(klein), themen: stand.themen }; }
  function lies(x, themen) { /* 返回 {gemerkt, themen}，不是我们的备份就是 null */
    try { var d = typeof x === 'string' ? JSON.parse(x) : x; } catch (e) { return null; }
    if (!d || d.art !== ART || !Array.isArray(d.gemerkt)) return null; var da = {};
    return { gemerkt: d.gemerkt.slice(0, 5000).map(function (o) { return gross(o, themen); }).filter(function (m) { return m && !da[m.id] && (da[m.id] = 1); }), themen: (Array.isArray(d.themen) ? d.themen : []).filter(function (y) { return typeof y === 'string' && themen[y]; }) };
  }
  function b64(b) { var s = ''; for (var i = 0; i < b.length; i += 8192) s += String.fromCharCode.apply(0, b.subarray(i, i + 8192)); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
  function b64weg(t) { return Uint8Array.from(atob(t.replace(/-/g, '+').replace(/_/g, '/')), function (c) { return c.charCodeAt(0); }); }
  function strom(b, S) { return new Response(new Blob([b]).stream().pipeThrough(S)).arrayBuffer().then(function (a) { return new Uint8Array(a); }); }
  function zuLink(stand) { /* → 'z…'（压过的）或 'r…'（老浏览器，没压） */
    var b = new TextEncoder().encode(JSON.stringify(packe(stand)));
    return (window.CompressionStream ? strom(b, new CompressionStream('deflate-raw')).then(function (k) { return 'z' + b64(k); }) : Promise.resolve('r' + b64(b))).then(function (t) { return t.length > MAX ? null : t; });
  }
  function ausLink(t, themen) {
    if (!/^[zr][\w-]+$/.test(t || '') || t.length > 200000) return Promise.resolve(null);
    return Promise.resolve().then(function () { var b = b64weg(t.slice(1)); return t[0] === 'r' ? b : strom(b, new DecompressionStream('deflate-raw')); }).then(function (b) { return lies(new TextDecoder().decode(b), themen); }).catch(function () { return null; });
  }
  window.UMZUG = { packe: packe, lies: lies, zuLink: zuLink, ausLink: ausLink };
})();
