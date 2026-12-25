// 首页最上面那一小块「最新 · 欧洲」：最多八条，手机上三条。
// 先放标题真讲欧洲的，不够再拿欧洲媒体的别的消息补；法语、西班牙语的让德语、英语的先上；同一件事只放一条；一家最多两条；选好以后按时间排。
// 英文页：分量一样的，英语的先上。中文页：手机上那三条，有得挑就不全是同一种外语。
// 自成一体，不碰别的脚本和样式：index.html 里引它和 live-data.js 的那两行去掉，这一块就没了。
// 那两行放在 <main> 里最前头、不写 async：部署时写好的底稿 live-data.js 先到，这一块当场画好，再轮到下面的头条排版，
// 头条一出来就在该在的地方，不会被顶得跳一下。画好以后再读一次 api/v1/live.json，真有不一样的才重画。
// 停着、没有新的、读不到，整块不出现。
(function () {
  "use strict";
  var MAX = 8, PHONE = 3, PER_SOURCE = 2, HOURS = 24, AGAIN = 10 * 60000;
  var TEXT = {
    de: { h: "Neueste Meldungen · Europa", p: ["", "Mehrmals täglich ", "automatisch gesammelt, ungeprüft"], bad: "Fehler melden", tab: "öffnet in neuem Tab", now: "gerade eben", min: "vor # Min.", hr: "vor # Std.", more: "#\u00a0Quellen" },
    en: { h: "Latest · Europe", p: ["Auto-collected", " several times a day", ", unchecked, not translated"], bad: "Report an error", tab: "opens in a new tab", now: "just now", min: "# min ago", hr: "# h ago", more: "#\u00a0sources" },
    zh: { h: "最新 · 欧洲", p: ["", "一天多次", "自动收集，没有人工过目，标题保留原文"], bad: "报错", tab: "在新标签页打开", now: "刚刚", min: "# 分钟前", hr: "# 小时前", more: "#\u00a0家在报" }
  };
  var CSS = [
    "#live{margin-top:14px;font-size:12.5px;line-height:1.4;color:var(--faint,#69727d)}",
    "#live header{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:0 14px;padding:6px 0 4px;border-top:2px solid var(--brand,#0b2a4a)}",
    "#live h2{margin:0;font:700 17px/1.25 var(--serif,Georgia,serif);color:var(--brand,#0b2a4a)}",
    "#live p{margin:0}",
    "#live p::first-letter{text-transform:uppercase}",
    "#live p a{position:relative;z-index:1;color:inherit;text-decoration:underline;text-underline-offset:2px;white-space:nowrap}",
    "#live p a::after{content:'';position:absolute;inset:-12px -8px}",            // 字小，手指头点得到
    "#live ol{margin:0;padding:0;list-style:none}",
    "#live li{position:relative;padding:7px 0 8px;border-bottom:1px solid var(--line,#e3e6ea);break-inside:avoid}",
    "#live li a{color:var(--fg,#14181d);font-size:15px;font-weight:500;line-height:1.32;text-decoration:none;overflow-wrap:anywhere;-webkit-hyphens:auto;hyphens:auto;hyphenate-limit-chars:10 4 4}",
    "#live li a::after{content:'';position:absolute;inset:0}",                    // 整行都能点
    "#live li a:hover{text-decoration:underline;text-underline-offset:3px}",
    "#live time{color:var(--brand,#0b2a4a);font-weight:600;white-space:nowrap}",
    "#live small{font-size:inherit}",
    "#live small span::before{content:'· '}",
    "@media(max-width:639px){#live .live-wide{display:none}#live li a{padding-right:.45em}#live li>span{display:inline-block}}",      // 手机上只放先挑出来的三条；时间和来源跟在标题后面，放不下就整个挪到下一行
    "@media(max-width:359px){#live p{font-size:11.7px}}",                          // 320 宽的手机上，这一句刚好放得进一行
    "@media(min-width:640px){#live{margin-top:20px}#live h2{font-size:18px}#live li{display:grid;grid-template-columns:78px 1fr;gap:3px 10px;padding:9px 0 10px}#live li a{grid-column:2;line-height:1.35;text-wrap:pretty}#live li>span{display:contents}#live time{grid-area:1/1/3/2;padding-top:2px}#live small{grid-column:2}#live small span:first-child::before{content:none}}",
    "@media(min-width:900px){#live ol{columns:2;column-gap:60px;column-rule:1px solid var(--line,#e3e6ea)}}",
    ".q-status:not([hidden])~main #live{display:none}"                            // 正在搜索：结果里没有它，先让开
  ].join("");
  var root = document.documentElement, main = document.getElementById("main"), box = null, data = null, items = [], drawn = "", said = "", asked = 0;
  if (!main || !window.fetch || !window.MutationObserver) return;

  function el(tag, text, attrs) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;                       // 一律当文字放进去，标题里的网页代码不会变成代码
    for (var k in attrs || {}) e.setAttribute(k, attrs[k]);
    return e;
  }

  // 读者看哪种语言。app.js 说过了就听它的；它排在页面最后，这一块画的时候还没跑，先照它的规矩自己认，免得它一到又要重画
  function lang() {
    var q = "", s = "";
    try { q = new URLSearchParams(location.search).get("lang"); } catch (e) { /* 老浏览器 */ }
    try { s = localStorage.getItem("lang"); } catch (e) { /* 不让存 */ }
    return [said, q, s, ((navigator.languages && navigator.languages[0]) || navigator.language || "").slice(0, 2).toLowerCase(), "de"]
      .filter(function (k) { return k && Object.prototype.hasOwnProperty.call(TEXT, k); })[0];
  }

  function ago(iso, t) {
    var m = Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 60000));
    return m < 1 ? t.now : m < 60 ? t.min.replace("#", m) : t.hr.replace("#", Math.floor(m / 60));
  }

  // 挑哪几条，要紧的在前：头三条手机上也放，后五条只在宽屏上放
  function pick(doc) {
    var k = lang(), now = Date.now(), byId = Object.create(null), events = [], count = Object.create(null);
    if (doc.status !== "live") return [];
    doc.items.forEach(function (e) {
      var age = now - Date.parse(e.published_utc), id = e.event || e.id, v = byId[id], known = e.lang === "de" || e.lang === "en",
        fit = (e.lang === k ? 4 : known ? 2 : 0) + (e.about_europe ? 1 : 0);
      if (!e.europa || !e.title || !e.source.name || !/^https?:\/\//.test(e.url) || !(age > -3600000 && age < HOURS * 3600000)) return;
      if (!v) events.push(v = byId[id] = { fit: -1, near: 0 });
      if (e.about_europe) v.near = 1;
      if (fit >= v.fit) { v.fit = fit; v.e = e; v.known = known + (k === "en" && e.lang === "en"); }      // 同一件事有几条：先要读者这种语言的，再要德语英语的，再要标题讲欧洲的，再要早的（items 新的在前）
    });
    // 讲欧洲的在前；再是读者看得懂的（known：德语、英语 1，英文页上的英语 2，别的 0）；再是新的
    events.sort(function (a, b) { return b.near - a.near || b.known - a.known || Date.parse(b.e.published_utc) - Date.parse(a.e.published_utc); });
    events = events.filter(function (v) {
      count[v.e.source.name] = (count[v.e.source.name] || 0) + 1;
      return count[v.e.source.name] <= PER_SOURCE;
    });
    // 中文页：手机上那三条全是同一种外语的，第三条换一条分量一样的，德语换英语、英语换德语；没有就照旧
    var last = events[PHONE - 1], other = k === "zh" && last && events.slice(0, PHONE).every(function (v) { return v.e.lang === last.e.lang; }) &&
      events.filter(function (v) { return v.near === last.near && v.known && v.e.lang !== last.e.lang; })[0];
    if (other) events.splice(PHONE - 1, 0, events.splice(events.indexOf(other), 1)[0]);
    return events.slice(0, MAX).map(function (v) { return v.e; });
  }

  // 现在该画成什么样；和画着的一个样，就不动它
  function look() { return lang() + "\n" + items.map(function (e) { return [e.id, e.title, e.url, e.published_utc, e.n_sources].join(" "); }).join("\n"); }

  function draw() {
    var k = lang(), t = TEXT[k], names = null, list = el("ol"), head = el("header"), note = el("p", t.p[0]), next;
    try { names = new Intl.DisplayNames([k], { type: "region" }); } catch (e) { /* 老浏览器：写国家代码 */ }
    items.map(function (e, n) { return { e: e, wide: n >= PHONE }; }).sort(function (a, b) {
      return Date.parse(b.e.published_utc) - Date.parse(a.e.published_utc);
    }).forEach(function (row) {
      var e = row.e, li = el("li", "", row.wide ? { "class": "live-wide" } : {}), meta = el("span"), from = el("small"), when = new Date(e.published_utc);
      from.append(el("span", e.source.name));
      if (e.source.country) from.append(" ", el("span", names ? names.of(e.source.country) : e.source.country, { "class": "live-wide" }));
      if (e.n_sources > 1) from.append(" ", el("span", t.more.replace("#", e.n_sources)));
      meta.append(el("time", ago(e.published_utc, t), { datetime: e.published_utc, title: when.toLocaleString(k, { timeZone: "Europe/Berlin", dateStyle: "medium", timeStyle: "short" }) }), " ", from);
      li.append(el("a", e.title, { href: e.url, lang: e.lang || "", dir: "auto", target: "_blank", rel: "noopener", "aria-describedby": "live-tab" }), " ", meta);
      list.append(li);
    });
    note.append(el("span", t.p[1], { "class": "live-wide" }), t.p[2] + " · ", el("a", t.bad, { href: "about.html#live" + (k === "zh" ? "" : "-" + k) }));
    head.append(el("h2", t.h, { id: "live-h" }), note);
    next = el("section", "", { id: "live", "aria-labelledby": "live-h", lang: k });
    next.append(el("style", CSS), el("span", t.tab, { id: "live-tab", hidden: "" }), head, list);      // 看不见的那几个字，读屏念完标题接着念
    if (box) box.replaceWith(next); else main.prepend(next);
    box = next;
    drawn = look();
  }

  function safe(f) {                                      // 出什么错都一样：整块拿掉
    try { f(); } catch (e) { if (box) box.remove(); box = null; items = []; }
  }

  function show(doc) {
    safe(function () {
      if (doc) data = doc;
      items = data ? pick(data) : [];
      if (!items.length) { if (box) box.remove(); box = null; } else if (!box || look() !== drawn) draw();
    });
  }

  function load() {
    asked = Date.now();
    fetch("api/v1/live.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }).then(function (doc) {
      if (doc) show(doc);                                 // 读不到：已经画好的先留着
    });
  }

  function tick() {
    if (document.hidden) return;
    if (Date.now() - asked > AGAIN) load();
    if (box) safe(function () {
      box.querySelectorAll("time").forEach(function (e) { e.textContent = ago(e.getAttribute("datetime"), TEXT[lang()]); });
    });
  }

  // 底稿三种：有东西；null，部署的时候就没有可放的，不必马上再问；根本没有（那个文件没收到），直接去读 live.json
  if (window.LIVE_NOW) show(window.LIVE_NOW);
  if (window.LIVE_NOW === null) asked = Date.now(); else load();
  setInterval(tick, 60000);
  document.addEventListener("visibilitychange", tick);
  new MutationObserver(function () { said = (root.lang || "").slice(0, 2); if (box) show(); }).observe(root, { attributes: true, attributeFilter: ["lang"] });
})();
