/* Review 版块的脚本（手写，不由生成器产出）：复制、下载、展开、深浅色、记住语言。不联网，不统计。 */
(function () {
  "use strict";
  var root = document.documentElement, live = document.getElementById("rv-live");
  function sset(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function textOf(id) { var n = document.getElementById(id); return n ? n.textContent : ""; }

  // 语言：点了就记住，回首页还是这种语言
  document.querySelectorAll("[data-setlang]").forEach(function (a) {
    a.addEventListener("click", function () { sset("lang", a.getAttribute("data-setlang")); });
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
    var t = document.createElement("textarea"), ok = false;
    t.value = s; t.setAttribute("readonly", ""); t.style.cssText = "position:fixed;top:0;left:0;opacity:0;font-size:16px";
    document.body.appendChild(t); t.select(); t.setSelectionRange(0, s.length);
    try { ok = document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(t);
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
      b.textContent = msg; b.classList.toggle("ok", ok); b.classList.toggle("bad", !ok);
      if (live) live.textContent = msg;
      document.getElementById(id).hidden = false;          // 空白版平时收着，复制后亮出来，让人看见自己拿到了什么
      if (!ok) { expand(id, true); select(id); }
      clearTimeout(timer);
      timer = setTimeout(function () { b.textContent = label; b.classList.remove("ok", "bad"); if (live) live.textContent = ""; }, 3200);
    }
    b.addEventListener("click", function () {
      var s = textOf(id);
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(s).then(function () { done(true); }, function () { done(oldCopy(s)); });
      else done(oldCopy(s));
    });
  });

  // 下载成文件：内容就是页面上那段字，不向服务器要
  document.querySelectorAll("[data-dl]").forEach(function (b) {
    b.addEventListener("click", function () {
      var a = document.createElement("a"), u = URL.createObjectURL(new Blob([textOf(b.getAttribute("data-dl")) + "\n"], { type: "text/markdown;charset=utf-8" }));
      a.href = u; a.download = b.getAttribute("data-name"); document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(u); }, 4000);
    });
  });

  // 长文本：默认收着，点了展开
  function expand(id, open) {
    var p = document.getElementById(id), b = document.querySelector('[data-more="' + id + '"]');
    if (!p || !b) return;
    p.classList.toggle("open", open);
    b.setAttribute("aria-expanded", String(open));
    b.textContent = b.getAttribute(open ? "data-less-t" : "data-more-t");
  }
  document.querySelectorAll("[data-more]").forEach(function (b) {
    b.addEventListener("click", function () { expand(b.getAttribute("data-more"), b.getAttribute("aria-expanded") !== "true"); });
  });
})();
