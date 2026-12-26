/* 事件页：没有这个文件，页面照样能读，进展按从头读排。有了它才有：换顺序、手指滑线、中文标题按词换行。 */
(function () {
  'use strict';
  var $ = function (q, e) { return (e || document).querySelector(q); }, $$ = function (q, e) { return [].slice.call((e || document).querySelectorAll(q)); };

  /* 从头读、最新在前 */
  var O = $('.ordnung'), F = $('.faden');
  if (O && F) {
    O.hidden = false;
    O.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b || b.getAttribute('aria-pressed') === 'true') return;
      $$('button', O).forEach(function (x) { x.setAttribute('aria-pressed', x === b); });
      $$('.schritt', F).reverse().forEach(function (x) { F.appendChild(x); });
    });
  }

  /* 48 小时的线：手指、鼠标、方向键都能一个钟点一个钟点看 */
  $$('.waerme').forEach(function (w) {
    var S = JSON.parse(w.dataset.stunden), B = JSON.parse(w.dataset.bis), feld = $('.kurvenfeld', w), zeiger = $('.zeiger', w), punkt = $('.punkt', w), ab = $('.ablesen', w), max = S[48][1], jetzt = 48;
    var trenn = { zh: '：', de: ': ', en: ': ' }[document.documentElement.dataset.s];
    function zeig(k) {
      jetzt = Math.max(0, Math.min(48, k)); var s = S[jetzt], t = s[1] < 2 ? B[s[1]] : B[2].replace('#', s[1]), x = jetzt / 48 * 100;
      zeiger.hidden = false; zeiger.style.left = punkt.style.left = x + '%'; punkt.style.top = (150 - 24 - s[1] / max * 100) / 150 * 100 + '%';
      $('b', ab).textContent = s[0]; $('span', ab).textContent = t + (s[2].length ? '　' + '+ ' + s[2].join(document.documentElement.dataset.s === 'zh' ? '、' : ', ') : '');
      feld.setAttribute('aria-valuenow', jetzt); feld.setAttribute('aria-valuetext', s[0] + trenn + t);
    }
    feld.tabIndex = 0; feld.setAttribute('role', 'slider'); feld.setAttribute('aria-label', $('figcaption', w).textContent); feld.setAttribute('aria-valuemin', 0); feld.setAttribute('aria-valuemax', 48); feld.setAttribute('aria-valuenow', 48);
    $('.wisch', w).hidden = false;
    function hin(e) { var r = feld.getBoundingClientRect(); zeig(Math.round((e.clientX - r.left) / r.width * 48)); }
    feld.addEventListener('pointerdown', function (e) { if (feld.setPointerCapture) feld.setPointerCapture(e.pointerId); hin(e); });
    feld.addEventListener('pointermove', function (e) { if (e.pointerType === 'mouse' || e.buttons) hin(e); });
    feld.addEventListener('keydown', function (e) { var d = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageDown: -6, PageUp: 6, Home: -99, End: 99 }[e.key]; if (d) { e.preventDefault(); e.stopPropagation(); zeig(jetzt + d); } });
  });

  /* 中文大标题：只在词和词之间换行，标点不到行首 */
  if (document.documentElement.dataset.s === 'zh' && window.Intl && Intl.Segmenter) {
    var g = new Intl.Segmenter('zh', { granularity: 'word' }), KLEBT = /^(的|了|着|过|们|里|上|下|中|后|前|时|地|得|吗|呢|吧|年|月|日|个|条|家|款|项|万|亿|公斤|[，。：；、？！”’）》…%,.:;?!)-])/, GANZ = /智能眼镜|智能电视|无人出租车|出租车|应急团队|人形机器人|机器人|数学家|数学题|医疗建议|恶意软件|密码学|旧案|浏览器|实验模型|空军上校|五角大楼|出口限制|找漏洞|踩刹车/g;
    $$('h1.titel').forEach(function (h) {
      var t = h.textContent, fest = [], m; while ((m = GANZ.exec(t))) fest.push([m.index, m.index + m[0].length]);
      var f = document.createDocumentFragment(), alt = '';
      Array.from(g.segment(t)).forEach(function (w) {
        var x = w.segment, i = w.index;
        if (alt && alt !== '个' && !/^[\u4e00-\u9fff]$/.test(alt) && !KLEBT.test(x) && !/^\s/.test(x) && !/[\s\d“‘（《]$/.test(alt) && !(/[A-Za-z.\-]$/.test(alt) && /^[A-Za-z\d.]/.test(x)) && !fest.some(function (q) { return i > q[0] && i < q[1]; })) f.appendChild(document.createElement('wbr'));
        f.appendChild(document.createTextNode(x)); alt = x;
      });
      h.replaceChildren(f);
    });
  }
})();
