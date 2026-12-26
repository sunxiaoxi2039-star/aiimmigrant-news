/* 日历订阅：在「我的」页末尾放一块。手机订一次，以后每天早上七点，日历里出现最新的头条。文件由 日历.py 生成，这里只给入口。 */
(function () {
  'use strict';
  var S = window.SPIEL; if (!S) return; var T = S.T, t = S.t, X = {
    titel: { zh: '每天早上，头条进你的日历', de: 'Morgens im Kalender', en: 'In your calendar every morning' },
    lead: { zh: '订一次就行。每天早上七点，日历里多一条最新的 AI 头条，点开有三句话。不会响铃，也不占你的时间。', de: 'Einmal abonnieren. Jeden Morgen um sieben steht die wichtigste KI-Meldung in deinem Kalender, dazu drei Sätze. Ohne Alarm, und der Termin blockiert nichts.', en: 'Subscribe once. Every morning at seven the top AI story appears in your calendar with three sentences. No alarm, and it won’t block your time.' },
    apple: { zh: '用手机日历订阅', de: 'Im Kalender abonnieren', en: 'Subscribe in Calendar' }, google: { zh: '加到 Google 日历', de: 'Zu Google Kalender', en: 'Add to Google Calendar' }, adresse: { zh: '复制订阅地址', de: 'Adresse kopieren', en: 'Copy the address' }, kopiert: { zh: '地址复制好了。在日历里选「从网址添加」，贴进去。', de: 'Adresse kopiert. Wähl im Kalender „Per URL hinzufügen“ und füg sie ein.', en: 'Address copied. In your calendar, choose “Add from URL” and paste it.' },
    klein: { zh: 'iPhone 和 Mac 点第一个，安卓点第二个。不想要了，在日历里删掉这个订阅。Google 有时晚几个小时才更新。', de: 'iPhone und Mac: der erste Knopf. Android: der zweite. Zum Abbestellen löschst du das Abo im Kalender. Google aktualisiert manchmal erst nach ein paar Stunden.', en: 'iPhone and Mac: first button. Android: second. To stop, delete the subscription in your calendar. Google can take a few hours to update.' }
  };
  function url() { var h = (window.OPTIONEN || {}).heim; if (h) return new URL(h + 'kalender/' + S.s() + '.ics', S.basis()).href; return S.basis().replace(/[^/]*$/, '') + 'kalender/' + S.s() + '.ics'; }
  S.beim(function () {
    var w = S.$('#inhalt .leeren'); if (!w || document.getElementById('kalender')) return; var u = url(), wc = u.replace(/^https?:/, 'webcal:'), e = document.createElement('section'), droid = /Android/i.test(navigator.userAgent); e.className = 'block kal'; e.id = 'kalender';
    var a = '<a class="knopf' + (droid ? '' : ' voll') + '" href="' + S.esc(wc) + '">' + T(X.apple) + '</a>', g = '<a class="knopf' + (droid ? ' voll' : '') + '" href="https://calendar.google.com/calendar/r?cid=' + encodeURIComponent(wc) + '" target="_blank" rel="noopener noreferrer">' + T(X.google) + '</a>';
    e.innerHTML = '<h2>' + T(X.titel) + '</h2><p class="lead">' + T(X.lead) + '</p><div class="tun">' + a + g + '<button type="button" class="knopf">' + T(X.adresse) + '</button></div><p class="kal-klein">' + T(X.klein) + '</p>'; S.$('button', e).addEventListener('click', function () { S.kopiere(u, t(X.kopiert)); }); S.halten(function () { w.parentNode.insertBefore(e, w); });
  });
  S.ziel(/^kalender$/, S.hin);
})();
