// 首页最上面那一小块「刚刚 · 欧洲」：读 api/v1/live.json，最多八条，手机上五条。
// 先放标题真讲欧洲的，不够再拿欧洲媒体的别的消息补；同一件事只放一条；一家最多两条；选好以后按时间排。
// 自成一体，不碰别的脚本和样式：index.html 里引它的那一行去掉，这一块就没了。
// 那一行放在 <main> 里最前头、写 async：页面还没收完它就先画好了，下面的内容不会被它顶得跳一下。
// 读不到、停着、没有新的，整块不出现。
(function () {
  "use strict";
  var MAX = 8, PHONE = 5, PER_SOURCE = 2, HOURS = 24, AGAIN = 10 * 60000;
  var TEXT = {
    de: { h: "Gerade eben · Europa", p: "Stündlich automatisch gesammelt, Überschriften im Original", now: "gerade eben", min: "vor # Min.", hr: "vor # Std.", more: "#\u00a0Quellen" },
    en: { h: "Just now · Europe", p: "Collected automatically every hour, headlines as published", now: "just now", min: "# min ago", hr: "# h ago", more: "#\u00a0sources" },
    zh: { h: "刚刚 · 欧洲", p: "每小时自动收集，标题是原文", now: "刚刚", min: "# 分钟前", hr: "# 小时前", more: "#\u00a0家在报" }
  };
  var CSS = [
    "#live{margin-top:20px}",
    "#live header{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:2px 14px;padding:6px 0 5px;border-top:2px solid var(--brand,#0b2a4a)}",
    "#live h2{margin:0;font:700 18px/1.2 var(--serif,Georgia,serif);color:var(--brand,#0b2a4a)}",
    "#live p,#live time,#live span{margin:0;font-size:12.5px;line-height:1.4;color:var(--faint,#69727d)}",
    "#live ol{margin:0;padding:0;list-style:none}",
    "#live li{position:relative;display:grid;grid-template-columns:auto 1fr;gap:3px;padding:9px 0 10px;border-bottom:1px solid var(--line,#e3e6ea);break-inside:avoid}",
    "#live a{grid-column:1/-1;color:var(--fg,#14181d);font-size:15px;font-weight:500;line-height:1.35;text-decoration:none;text-wrap:pretty;overflow-wrap:anywhere;-webkit-hyphens:auto;hyphens:auto;hyphenate-limit-chars:10 4 4}",
    "#live a::after{content:'';position:absolute;inset:0}",                       // 整行都能点
    "#live a:hover{text-decoration:underline;text-underline-offset:3px}",
    "#live time{color:var(--brand,#0b2a4a);font-weight:600;white-space:nowrap}",
    "#live span::before{content:'· '}",
    "@media(max-width:639px){#live .live-wide{display:none}}",                    // 手机上只放先挑出来的五条，别把头条挤下去
    "@media(min-width:640px){#live li{grid-template-columns:78px 1fr;column-gap:10px}#live a{grid-column:2}#live time{grid-area:1/1/3/2;padding-top:2px}#live span{grid-column:2}#live span::before{content:none}}",
    "@media(min-width:900px){#live ol{columns:2;column-gap:60px;column-rule:1px solid var(--line,#e3e6ea)}}",
    ".q-status:not([hidden])~main #live{display:none}"                            // 正在搜索：结果里没有它，先让开
  ].join("");
  var root = document.documentElement, main = document.getElementById("main"), box = null, data = null, items = [], asked = 0;
  if (!main || !window.fetch || !window.MutationObserver) return;

  function el(tag, text, attrs) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;                       // 一律当文字放进去，标题里的网页代码不会变成代码
    for (var k in attrs || {}) e.setAttribute(k, attrs[k]);
    return e;
  }

  function lang() { var k = (root.lang || "de").slice(0, 2); return TEXT[k] ? k : "de"; }

  function ago(iso, t) {
    var m = Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 60000));
    return m < 1 ? t.now : m < 60 ? t.min.replace("#", m) : t.hr.replace("#", Math.floor(m / 60));
  }

  // 挑哪几条，要紧的在前：头五条手机上也放，后三条只在宽屏上放
  function pick(doc) {
    var k = lang(), now = Date.now(), byId = Object.create(null), events = [], count = Object.create(null);
    if (doc.status !== "live") return [];
    doc.items.forEach(function (e) {
      var age = now - Date.parse(e.published_utc), id = e.event || e.id, v = byId[id], fit = (e.lang === k ? 2 : 0) + (e.about_europe ? 1 : 0);
      if (!e.europa || !e.title || !e.source.name || !/^https?:\/\//.test(e.url) || !(age > -3600000 && age < HOURS * 3600000)) return;
      if (!v) events.push(v = byId[id] = { fit: -1, near: 0 });
      if (e.about_europe) v.near = 1;
      if (fit >= v.fit) { v.fit = fit; v.e = e; }         // 同一件事有几条：先要读者这种语言的，再要标题讲欧洲的，再要早的（items 新的在前）
    });
    events.sort(function (a, b) { return b.near - a.near || Date.parse(b.e.published_utc) - Date.parse(a.e.published_utc); });
    return events.map(function (v) { return v.e; }).filter(function (e) {
      count[e.source.name] = (count[e.source.name] || 0) + 1;
      return count[e.source.name] <= PER_SOURCE;
    }).slice(0, MAX);
  }

  function ids() { return items.map(function (e) { return e.id; }).join(); }

  function draw() {
    var k = lang(), t = TEXT[k], names = null, list = el("ol"), head = el("header"), next;
    try { names = new Intl.DisplayNames([k], { type: "region" }); } catch (e) { /* 老浏览器：写国家代码 */ }
    items.map(function (e, n) { return { e: e, wide: n >= PHONE }; }).sort(function (a, b) {
      return Date.parse(b.e.published_utc) - Date.parse(a.e.published_utc);
    }).forEach(function (row) {
      var e = row.e, li = el("li", "", row.wide ? { "class": "live-wide" } : {}), from = [e.source.name];
      if (e.source.country) from.push(names ? names.of(e.source.country) : e.source.country);
      if (e.n_sources > 1) from.push(t.more.replace("#", e.n_sources));
      li.append(el("a", e.title, { href: e.url, lang: e.lang || "", target: "_blank", rel: "noopener" }),
        el("time", ago(e.published_utc, t), { datetime: e.published_utc, title: new Date(e.published_utc).toLocaleString(root.lang || k, { timeZone: "Europe/Berlin", dateStyle: "medium", timeStyle: "short" }) }),
        el("span", from.join(" · ")));
      list.append(li);
    });
    head.append(el("h2", t.h, { id: "live-h" }), el("p", t.p));
    next = el("section", "", { id: "live", "aria-labelledby": "live-h" });
    next.append(el("style", CSS), head, list);
    if (box) box.replaceWith(next); else main.prepend(next);
    box = next;
  }

  function safe(f) {                                      // 出什么错都一样：整块拿掉
    try { f(); } catch (e) { if (box) box.remove(); box = null; items = []; }
  }

  function load() {
    asked = Date.now();
    fetch("api/v1/live.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }).then(function (doc) {
      if (doc) { data = doc; show(); }                    // 读不到：头一次就不出现；已经有的先留着
    });
  }

  function show(again) {                                  // again：条目没变也重画（换了语言）
    safe(function () {
      var before = ids();
      items = pick(data);
      if (!items.length) { if (box) box.remove(); box = null; } else if (again || !box || ids() !== before) draw();
    });
  }

  function tick() {
    if (document.hidden) return;
    if (Date.now() - asked > AGAIN) load();
    if (box) safe(function () {
      box.querySelectorAll("time").forEach(function (e) { e.textContent = ago(e.getAttribute("datetime"), TEXT[lang()]); });
    });
  }

  load();
  setInterval(tick, 60000);
  document.addEventListener("visibilitychange", tick);
  new MutationObserver(function () { if (box) show(true); }).observe(root, { attributes: true, attributeFilter: ["lang"] });
})();
