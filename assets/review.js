/* Review 版块的脚本（手写，不由生成器产出）：复制、展开、深浅色、记住语言。不联网，不统计。 */
(function () {
  "use strict";
  var root = document.documentElement, live = document.getElementById("rv-live");
  function sset(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function textOf(id) { var n = document.getElementById(id); return n ? n.textContent : ""; }

  // 语言：点了就记住，回首页还是这种语言；从别人发的链接直接进来的，去首页、往期时也跟着这一页的语言
  document.querySelectorAll('[data-setlang], a[href="/"], a[href="/archive/"]').forEach(function (a) {
    a.addEventListener("click", function () { sset("lang", a.getAttribute("data-setlang") || root.lang.slice(0, 2)); });
  });

  // 深浅色：和首页同一个开关
  var tb = document.getElementById("theme-btn");
  function dark() { return root.getAttribute("data-theme") === "dark"; }
  if (tb) {
    tb.setAttribute("aria-pressed", String(dark()));
    tb.addEventListener("click", function () {
      if (dark()) root.removeAttribute("data-theme"); else root.setAttribute("data-theme", "dark");
      sset("kin-theme", dark() ? "dark" : "light");
      tb.setAttribute("aria-pressed", String(dark()));
    });
  }

  // 复制：先用新接口；微信这类内置浏览器常常不给用，退回老办法；都不行就替读者选中文字
  function oldCopy(s) {
    var t = document.createElement("textarea"), ok = false, f = document.activeElement;
    t.value = s; t.setAttribute("readonly", ""); t.style.cssText = "position:fixed;top:0;left:0;opacity:0;font-size:16px";
    document.body.appendChild(t); t.select(); t.setSelectionRange(0, s.length);
    try { ok = document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(t);
    if (f && f.focus) f.focus({ preventScroll: true });
    return ok;
  }
  function select(id) {
    var r = document.createRange(), s = window.getSelection();
    r.selectNodeContents(document.getElementById(id)); s.removeAllRanges(); s.addRange(r);
  }
  document.querySelectorAll("[data-copy]").forEach(function (b) {
    var label = b.textContent, id = b.getAttribute("data-copy"), timer;
    function done(ok) {
      var msg = b.getAttribute(ok ? "data-ok" : "data-no");
      b.style.minWidth = Math.floor(b.getBoundingClientRect().width) + "px";      // 提示字比按钮字短时按钮不缩；往下取整，免得多出零点几像素把旁边的按钮挤到下一行
      b.textContent = msg; b.classList.toggle("ok", ok); b.classList.toggle("bad", !ok);
      if (live) live.textContent = msg;
      document.getElementById(id).hidden = false;          // 空白版平时收着，复制后亮出来，让人看见自己拿到了什么
      if (!ok) { expand(id, true); select(id); }
      clearTimeout(timer);
      timer = setTimeout(function () { b.textContent = label; b.style.minWidth = ""; b.classList.remove("ok", "bad"); if (live) live.textContent = ""; }, 3200);
    }
    b.addEventListener("click", function () {
      var s = textOf(id);
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(s).then(function () { done(true); }, function () { done(oldCopy(s)); });
      else done(oldCopy(s));
    });
  });

  // 长文本：默认收着，点了展开；收起来时如果按钮跑到屏幕外，就回到这段的开头
  function expand(id, open) {
    var p = document.getElementById(id), b = document.querySelector('[data-more="' + id + '"]');
    if (!p || !b) return;
    p.classList.toggle("open", open);
    b.setAttribute("aria-expanded", String(open));
    b.textContent = b.getAttribute(open ? "data-less-t" : "data-more-t");
  }
  document.querySelectorAll("[data-more]").forEach(function (b) {
    b.addEventListener("click", function () {
      var id = b.getAttribute("data-more"), open = b.getAttribute("aria-expanded") !== "true";
      expand(id, open);
      if (!open && b.getBoundingClientRect().top < 100) document.getElementById(id).scrollIntoView();
    });
  });
})();
