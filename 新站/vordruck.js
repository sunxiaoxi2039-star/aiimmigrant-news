/* 不开浏览器，把页面先印成 HTML：打开就有字有图，关掉脚本、搜索引擎也读得到。
   跑的就是书桌自己的 haus.js，不另抄一份版面。出站.py 一种语言叫它一次：
   标准输入 {sprache, daten, optionen, review, skript:{…}, archiv:[…], frueher:[…], danach:{…}, welche:[…]}，标准输出 {start, kopf, fuss, seiten:{id:{html, anki, m}}} */
'use strict';
const vm = require('vm'), J = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const nichts = () => {}, el = () => ({ dataset: {}, classList: { add: nichts, remove: nichts, toggle: nichts }, addEventListener: nichts, appendChild: nichts, querySelector: () => null, querySelectorAll: () => [], style: {}, setAttribute: nichts });
const html = el(); html.dataset = { s: J.sprache, modus: 'tag' }; const raus = { seiten: {} };
const w = {
  Intl, URL, URLSearchParams, TextEncoder, TextDecoder, console, setTimeout: nichts, clearTimeout: nichts, setInterval: nichts, requestAnimationFrame: nichts, cancelAnimationFrame: nichts, innerWidth: 1280, innerHeight: 900, scrollY: 0, addEventListener: nichts, isSecureContext: false,
  navigator: { languages: [J.sprache] }, localStorage: { getItem: () => null, setItem: nichts, removeItem: nichts }, location: { hash: '', search: '', href: J.basis, pathname: '/' }, history: {}, matchMedia: () => ({ matches: false, addEventListener: nichts }), fetch: () => Promise.reject(new Error('-')),
  document: { documentElement: html, getElementById: el, querySelector: () => null, querySelectorAll: () => [], addEventListener: nichts, createElement: el, body: el() }
};
w.window = w; w.self = w; w.DATEN = J.daten; w.OPTIONEN = J.optionen;
w.VORDRUCK = { meldungen: J.frueher || [], danach: J.danach || {}, fertig: H => {
  if (J.start) { raus.start = H.start(); raus.fuss = H.fuss(); }
  raus.kopf = H.kopf(); raus.fuss = H.fuss();
  let vor = null; for (const i of J.archiv || []) { const m = H.archivEintrag(i); if (m) { m.voll = 1; if (i._foto) m.foto = i._foto; H.M[m.id] = m; raus.seiten[m.id] = { m }; if (vor && !w.VORDRUCK.danach[vor]) w.VORDRUCK.danach[vor] = m.id; vor = m.id; } }
  for (const id of J.welche || []) if (H.M[id]) raus.seiten[id] = { m: H.M[id] };
  for (const id in raus.seiten) { const m = H.M[id], s = raus.seiten[id]; w.location.hash = ''; s.html = H.detail(m); s.anki = H.anKi(m); s.zeit = m.nur_tag ? '' : H.zeit(m.zeit_utc); }
} };
const c = vm.createContext(w); for (const n of ['review.js', 'bilder.js', 'worte.js', 'stift.js', 'suche.js', 'haus.js']) vm.runInContext(J.skript[n], c, { filename: n });
if (!raus.kopf) throw new Error('haus.js 没有印出页面'); process.stdout.write(JSON.stringify(raus));
