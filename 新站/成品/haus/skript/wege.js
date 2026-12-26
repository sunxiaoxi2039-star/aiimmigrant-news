/* 书桌首页和其他几块之间的路：往期、主题、事件、省钱。haus.js 一行不用改，要排在 spiel.js 后面、haus.js 前面。
   放三处：「这一期有什么」那排文字链接后面、收尾的「去翻往期」、页脚。开着的新闻有事件页的，多一句「这件事的来龙去脉」。 */
(function () {
  'use strict';
  var S = window.SPIEL; if (!S) return; var archiv = window.DATEN.links.archiv, faden = null, WEGE = [
    ['tag/', { zh: '往期', de: 'Archiv', en: 'Archive' }], ['thema/', { zh: '主题', de: 'Themen', en: 'Topics' }], ['ereignis/', { zh: '事件', de: 'Dossiers', en: 'Stories' }], ['preise/', { zh: '省钱', de: 'Sparen', en: 'Save' }]
  ], F = { zh: '这件事的来龙去脉', de: 'Zum ganzen Verlauf', en: 'The full story so far' };
  var HEIM = (window.OPTIONEN || {}).heim || '';  /* 整站里首页有三个（/、/zh/、/en/），从根算起 */
  function ort(p) { return HEIM + (S.s() === 'de' ? '' : S.s() + '/') + p; }
  function links() { return WEGE.map(function (x) { return '<a class="weg" href="' + ort(x[0]) + '">' + S.T(x[1]) + '</a>'; }).join(''); }
  function runde() {
    var l = S.$('.inhalt-liste'), f = S.$('.fuss .links'), b = S.$('#haus .blatt[open] .blatt-text');
    if (l && !S.$('.weg', l)) l.insertAdjacentHTML('beforeend', links());
    if (f && !S.$('.weg', f)) { var a = S.$('a[href="' + archiv + '"]', f); if (a) a.outerHTML = links(); else f.insertAdjacentHTML('beforeend', links()); }
    S.$$('#haus a[href="' + archiv + '"]').forEach(function (x) { x.href = ort('tag/'); });
    if (b && faden && !S.$('.zum-faden', b)) {
      var m = S.offen(), z = m && (faden.nach_meldung[m.id] || faden.nach_id[m.id]), v = S.$('.quelle1', b) || S.$('.weiter', b);
      if (z) (v || b).insertAdjacentHTML(v ? 'beforebegin' : 'beforeend', '<p class="zum-faden"><a class="still" href="' + ort('ereignis/' + z + '/') + '">' + S.T(F) + '</a></p>');
    }
  }
  S.beim(runde);
  fetch(HEIM + 'ereignis/ereignisse.json').then(function (r) { return r.ok ? r.json() : null; }).then(function (d) { if (d) { faden = d; runde(); } }).catch(function () {});
})();
