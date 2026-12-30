/* 玩具架：看过一条新闻，那个话题的木头玩具就摆上你的架子。只存在这台设备上（tisch.regal），能清空。
   五层放十七个话题的本尊，每层三四件；同一个话题看多了，再从以前给新闻画的里头添一件，放最下面。
   不催、不数天数、不发提醒：没摆上的只留一个淡淡的影子。 */
(function () {
  'use strict';
  var S = window.SPIEL, Z = window.ZEUG, D = window.DATEN; if (!S || !Z) return; var t = S.t, T = S.T, esc = S.esc;
  var FACH = [
    { id: 'maschinen', name: { zh: '机器', de: 'Maschinen', en: 'Machines' }, th: ['modelle', 'agenten', 'chips', 'roboter'] },
    { id: 'regeln', name: { zh: '规矩', de: 'Regeln', en: 'Rules' }, th: ['recht', 'eu', 'sicherheit', 'china'] },
    { id: 'geld', name: { zh: '钱和活', de: 'Geld und Arbeit', en: 'Money and work' }, th: ['geld', 'arbeit', 'marketing'] },
    { id: 'werkstatt', name: { zh: '手艺', de: 'Werkstatt', en: 'Workshop' }, th: ['opensource', 'forschung', 'auto'] },
    { id: 'alltag', name: { zh: '日子', de: 'Alltag', en: 'Everyday life' }, th: ['medizin', 'bildung', 'medien'] }
  ];
  var X = {
    titel: { zh: '我的玩具架', de: 'Mein Spielzeugregal', en: 'My toy shelf' },
    leer: { zh: '看过一条新闻，那个话题的木头玩具就摆上来。', de: 'Lies eine Meldung, und das Holzspielzeug zu ihrem Thema stellt sich hierher.', en: 'Read a story and the wooden toy for its topic moves in here.' },
    lead: { zh: '你看过的话题，都在架子上。点一件，看它是哪条新闻带来的。', de: 'Hier steht, worüber du gelesen hast. Tipp ein Stück an, dann siehst du, welche Meldung es mitgebracht hat.', en: 'Everything you’ve read about stands here. Tap a toy to see which story brought it.' },
    fluechtig: { zh: '这个浏览器不让存东西，关掉网页，架子就空了。', de: 'Dieser Browser speichert nichts. Schließt du die Seite, ist das Regal wieder leer.', en: 'This browser doesn’t store anything. Close the page and the shelf is empty again.' },
    dazu: { zh: '看得多的话题，再添一件', de: 'Mehr zu Themen, die du oft liest', en: 'Extras for topics you read a lot' },
    neu: { zh: '「{name}」摆上你的架子了', de: '„{name}“ steht jetzt in deinem Regal', en: '“{name}” is on your shelf now' },
    noch: { zh: '「{name}」又添了一件', de: 'Noch ein Stück zu „{name}“', en: 'Another piece for “{name}”' },
    voll: { zh: '「{name}」这一层齐了', de: 'Das Fach „{name}“ ist voll', en: 'The “{name}” shelf is complete' },
    hin: { zh: '看我的架子', de: 'Zu meinem Regal', en: 'See my shelf' },
    fehlt: { zh: '{name}，还没有', de: '{name}, noch nicht da', en: '{name}, not here yet' },
    von: { zh: '{tag}，你看了', de: '{tag} gelesen', en: 'Read on {tag}' },
    leeren: { zh: '清空架子', de: 'Regal leeren', en: 'Clear the shelf' }, sicher: { zh: '架子上的都拿掉？', de: 'Alles vom Regal nehmen?', en: 'Take everything off the shelf?' }, ja: { zh: '清空', de: 'Leeren', en: 'Clear' }, geleert: { zh: '架子空了', de: 'Das Regal ist leer', en: 'The shelf is empty' }
  };
  var TH = {}; D.themen.forEach(function (x) { TH[x.id] = x; });
  var KURZ = { modelle: { zh: '模型', de: 'Modelle', en: 'Models' }, agenten: { zh: '智能体', de: 'Agenten', en: 'Agents' }, recht: { zh: '法院', de: 'Recht', en: 'Law' }, arbeit: { zh: '就业', de: 'Arbeit', en: 'Work' }, geld: { zh: '融资', de: 'Geld', en: 'Money' }, chips: { zh: '芯片', de: 'Chips', en: 'Chips' }, medien: { zh: '影音', de: 'Medien', en: 'Media' }, auto: { zh: '汽车', de: 'Auto', en: 'Cars' }, forschung: { zh: '论文', de: 'Forschung', en: 'Research' } };  /* 木板下面地方窄 */
  function basis(th) { return (Z.thema[th] || [])[0]; }
  function fachVon(th) { return FACH.filter(function (f) { return f.th.indexOf(th) >= 0; })[0]; }
  function lies() { /* 存的东西可能是旧的、坏的：认不出的一律不要 */
    var r = S.lies('regal', null), o = { da: [], voll: [] }; if (!r || !Array.isArray(r.da)) return o; var schon = {};
    o.da = r.da.filter(function (x) { return x && TH[x.th] && Z.da(x.n) && !schon[x.n] && (schon[x.n] = 1); }).slice(0, 120); o.voll = (Array.isArray(r.voll) ? r.voll : []).filter(function (x) { return FACH.some(function (f) { return f.id === x; }); }); return o;
  }
  function hat(r, n) { return r.da.some(function (x) { return x.n === n; }); }
  function istVoll(r, f) { return f.th.every(function (th) { return hat(r, basis(th)); }); }
  function waehle(r, m) { /* 先放这个话题的本尊；有了，就放这条新闻自己的画；再看它的第二个话题；最后从这个话题以前的画里添一件 */
    var l = [m.thema].concat(m.themen || []).filter(function (x, i, a) { return TH[x] && a.indexOf(x) === i; }), nimm = null; if (!l.length) return null;
    if (!hat(r, basis(l[0]))) return { n: basis(l[0]), th: l[0] }; if (Z.da(m.id) && !hat(r, m.id)) return { n: m.id, th: l[0] };
    l.slice(1).forEach(function (th) { if (!nimm && !hat(r, basis(th))) nimm = { n: basis(th), th: th }; }); if (nimm) return nimm;
    var n = (Z.thema[l[0]] || []).filter(function (x) { return Z.da(x) && !hat(r, x); })[0]; return n ? { n: n, th: l[0] } : null;
  }
  function heute() { return new Date().toISOString().slice(0, 10); }
  function stelle(m) { /* 看了一条：该添就添，返回添了什么 */
    var r = lies(); if (r.da.some(function (x) { return x.id === m.id; })) return null; var w = waehle(r, m); if (!w || !Z.da(w.n)) return null;
    var ti = m.titel; w.id = m.id; w.titel = typeof ti === 'string' ? ti : { zh: ti.zh, de: ti.de, en: ti.en }; w.tag = heute(); w.neu = 1; r.da.push(w); var f = fachVon(w.th); w.extra = w.n !== basis(w.th); w.voll = !w.extra && istVoll(r, f) && r.voll.indexOf(f.id) < 0; if (w.voll) r.voll.push(f.id);
    S.setz('regal', { da: r.da.map(function (x) { return { n: x.n, th: x.th, id: x.id, titel: x.titel, tag: x.tag, neu: x.neu ? 1 : 0 }; }), voll: r.voll }); return w;
  }

  /* ---------- 画一层 ---------- */
  function bild(n, klein) { return '<img class="zg" src="' + Z.pfad(n, S.nacht(), 1) + '" data-zeug="' + n + '" alt="" width="360" height="270" decoding="async">'; }
  function stueck(x, th, stumm) {
    var name = TH[th].name, kurz = KURZ[th] ? T(KURZ[th]) : esc(S.knapp(name)); if (!x) return '<li class="fehlt"><span class="platz" aria-hidden="true"></span><span class="wort" aria-hidden="true">' + kurz + '</span><span class="vorlesen">' + T(X.fehlt, { name: t(name) }) + '</span></li>';
    return '<li data-n="' + x.n + '"><button type="button" class="zeug" data-r="zeig" data-n="' + x.n + '" aria-label="' + esc(t(name) + (S.s() === 'zh' ? '：' : ': ') + t(x.titel)) + '">' + bild(x.n) + '</button><span class="wort" aria-hidden="true">' + (stumm === 2 ? '' : stumm ? '<span class="schmal">' + kurz + '</span>' : kurz) + '</span></li>';
  }
  function brett(f, r, nur) { return '<div class="fach' + (istVoll(r, f) ? ' voll' : '') + '" data-fach="' + f.id + '"><h3>' + T(f.name) + '</h3><ul class="brett n' + f.th.length + '">' + f.th.map(function (th) { return stueck(r.da.filter(function (x) { return x.n === basis(th); })[0], th); }).join('') + '</ul></div>'; }
  function regal(r) {
    var ex = r.da.filter(function (x) { return x.n !== basis(x.th); }).reverse(), ord = D.themen.map(function (x) { return x.id; }); ex.sort(function (a, b) { return ord.indexOf(a.th) - ord.indexOf(b.th); });  /* 同一个话题的站在一起 */
    return '<div class="regal">' + FACH.map(function (f) { return brett(f, r); }).join('') + (ex.length ? '<div class="fach dazu"><h3>' + T(X.dazu) + '</h3><ul class="brett viele">' + ex.map(function (x, i) { return stueck(x, x.th, i && ex[i - 1].th === x.th ? i % 8 ? i % 4 ? 2 : 1 : 0 : 0); }).join('') + Array(8 - (ex.length - 1) % 8).join('<li class="rand" aria-hidden="true"></li>') + '</ul></div>' : '') + '</div><p class="r-zettel" role="status"></p>';
  }

  /* ---------- 手感：落下、压扁一下、晃两晃；旁边的被挤开，再慢慢站回来 ---------- */
  function falle(li, warte) {
    var b = S.$('.zeug', li); if (!b || !b.animate || S.ruhig()) return Promise.resolve(); var i = S.$('.zg', b), alle = S.$$('li', li.parentNode), wo = alle.indexOf(li), h = Math.min(260, li.getBoundingClientRect().height * 1.6 + 60), w = warte || 0;
    var fall = b.animate([{ transform: 'translateY(' + -h + 'px) rotate(-7deg)', opacity: 0, easing: 'cubic-bezier(.45,0,.9,.55)' }, { opacity: 1, offset: .25, easing: 'cubic-bezier(.45,0,.9,.55)' }, { transform: 'none', opacity: 1 }], { duration: 430, delay: w, fill: 'backwards' });
    i.animate([{ transform: 'none' }, { transform: 'scale(1.09,.86)', offset: .12 }, { transform: 'scale(.97,1.05) rotate(4deg)', offset: .3 }, { transform: 'rotate(-3.4deg)', offset: .5 }, { transform: 'rotate(2deg)', offset: .68 }, { transform: 'rotate(-1deg)', offset: .84 }, { transform: 'none' }], { duration: 900, delay: w + 425, easing: 'ease-out' });
    alle.forEach(function (q, k) { var z = S.$('.zg', q); if (!z || k === wo) return; var a = Math.abs(k - wo), d = (k < wo ? -1 : 1) * 15 / a; z.animate([{ transform: 'none' }, { transform: 'translateX(' + d + 'px) rotate(' + d * .42 + 'deg)', offset: .16 }, { transform: 'translateX(' + d * .72 + 'px) rotate(' + -d * .24 + 'deg)', offset: .38 }, { transform: 'translateX(' + d * .4 + 'px) rotate(' + d * .1 + 'deg)', offset: .62 }, { transform: 'none' }], { duration: 1000, delay: w + 415 + a * 35, easing: 'ease-out' }); });
    return fall.finished.then(function () { try { if (navigator.vibrate && navigator.userActivation && navigator.userActivation.hasBeenActive) navigator.vibrate(9); } catch (e) {} }, function () {});
  }
  function jubel(fach) { /* 齐了一层：从左到右依次蹦一下，牌子翻个面 */
    if (!fach) return; fach.classList.add('voll'); if (S.ruhig() || !fach.animate) return;
    S.$$('.zg', fach).forEach(function (z, i) { z.animate([{ transform: 'none' }, { transform: 'scale(1.06,.9)', offset: .14 }, { transform: 'translateY(-26px) rotate(' + (i % 2 ? 7 : -7) + 'deg)', offset: .42, easing: 'cubic-bezier(.5,0,.9,.6)' }, { transform: 'scale(1.08,.88)', offset: .68 }, { transform: 'none' }], { duration: 720, delay: i * 120, easing: 'cubic-bezier(.2,.7,.4,1)' }); });
    var h = S.$('h3', fach); if (h) h.animate([{ transform: 'rotateX(0)' }, { transform: 'rotateX(360deg)' }], { duration: 800, delay: 260, easing: 'cubic-bezier(.3,.1,.2,1)' });
  }
  function hops(b) { if (S.ruhig() || !b.animate) return; S.$('.zg', b).animate([{ transform: 'none' }, { transform: 'scale(1.06,.9)', offset: .15 }, { transform: 'translateY(-14px) rotate(-5deg)', offset: .45 }, { transform: 'scale(1.05,.93)', offset: .75 }, { transform: 'none' }], { duration: 480, easing: 'ease-out' }); }

  /* ---------- 看完一条，纸的下边露出那一层架子 ---------- */
  var zuletzt = '', dazu = null;
  function imBlatt() {
    var m = S.offen(), b = S.$('#haus .blatt'); if (!m) { zuletzt = ''; return; } if (zuletzt !== m.id) { zuletzt = m.id; dazu = stelle(m); } if (!dazu || dazu.id !== m.id || S.$('.r-neu', b)) return;
    var r = lies(), f = fachVon(dazu.th), e = document.createElement('section'), ex = r.da.filter(function (x) { return x.n !== basis(x.th); }).reverse().slice(0, 4), text = t(dazu.extra ? X.noch : X.neu, { name: t(TH[dazu.th].name) }); e.className = 'r-neu'; e.setAttribute('aria-label', t(X.titel));
    e.innerHTML = '<div class="regal">' + (dazu.extra ? '<div class="fach"><ul class="brett n4">' + ex.map(function (x) { return stueck(x, x.th); }).join('') + Array(5 - ex.length).join('<li class="rand"></li>') + '</ul></div>' : brett(f, r)) + '</div><p class="r-satz">' + esc(text) + '</p><a class="still" href="#meins/regal">' + T(X.hin) + '</a>';
    S.$$('.zeug', e).forEach(function (x) { x.setAttribute('tabindex', '-1'); x.setAttribute('aria-hidden', 'true'); }); if (S.ruhig()) dazu.gezeigt = 1; if (dazu.voll) S.$('.fach', e).classList.remove('voll');
    var vor = S.$('.weiter', b), wort = S.$('.blatt-text', b); if (vor) vor.parentNode.insertBefore(e, vor); else wort.appendChild(e);
    var li = S.$('li[data-n="' + dazu.n + '"]', e), w = dazu; if (!li) return; var fertig = function () { if (w.voll) { S.$('.r-satz', e).textContent += (S.s() === 'zh' ? '，' : '. ') + t(X.voll, { name: t(f.name) }); jubel(S.$('.fach', e)); } };
    if (w.gezeigt) { fertig(); return; } li.classList.add('wartet'); var sz = S.$('.r-satz', e); sz.classList.add('still-noch'); var los = function () { if (w.gezeigt) return; w.gezeigt = 1; li.classList.remove('wartet'); var i = S.$('.zg', li), an = function () { falle(li, 60).then(function () { sz.classList.remove('still-noch'); setTimeout(fertig, w.voll ? 620 : 0); }); }; if (i.complete) an(); else { i.onload = i.onerror = an; } };
    if (!window.IntersectionObserver) return los(); var io = new IntersectionObserver(function (l) { if (l.some(function (x) { return x.isIntersecting; })) { io.disconnect(); setTimeout(los, 260); } }, { root: b, threshold: .75 }); io.observe(S.$('.regal', e));
  }

  /* ---------- 「我的」那一页 ---------- */
  var gesehen = {};
  function aufSeite() {
    var th = S.$('#inhalt #themen'); if (!th || document.getElementById('regal')) return; var r = lies(), e = document.createElement('section'); e.className = 'block regal-block'; e.id = 'regal'; e.dataset.stand = r.da.length;
    e.innerHTML = '<h2>' + T(X.titel) + '</h2><p class="lead">' + T(r.da.length ? X.lead : X.leer) + '</p>' + (S.geht ? '' : '<p class="r-fluechtig">' + T(X.fluechtig) + '</p>') + regal(r) + (r.da.length ? '<div class="r-leeren"><button type="button" class="still" data-r="leeren">' + T(X.leeren) + '</button><p class="sicher" hidden><span>' + T(X.sicher) + '</span><button type="button" class="knopf voll klein" data-r="ja">' + T(X.ja) + '</button><button type="button" class="knopf klein" data-r="nein">' + T(D.ui.meins.abbrechen) + '</button></p></div>' : '');
    S.halten(function () { th.parentNode.insertBefore(e, th); }); e.addEventListener('click', tu); var neu = r.da.filter(function (x) { return x.neu && !gesehen[x.n]; }); if (!neu.length) return;
    var l = neu.map(function (x) { return S.$('li[data-n="' + x.n + '"]', e); }).filter(Boolean), los = function () { neu.forEach(function (x) { gesehen[x.n] = 1; }); var q = lies(); S.setz('regal', { da: q.da.map(function (x) { x.neu = 0; return x; }), voll: q.voll }); l.slice(0, 8).forEach(function (li, i) { li.classList.remove('wartet'); falle(li, i * 260); }); l.forEach(function (li) { li.classList.remove('wartet'); }); };
    if (S.ruhig() || !window.IntersectionObserver) return los(); l.forEach(function (li) { li.classList.add('wartet'); }); var io = new IntersectionObserver(function (z) { if (z.some(function (x) { return x.isIntersecting; })) { io.disconnect(); if (e.isConnected) los(); } }, { threshold: .18 }); io.observe(S.$('.regal', e));
  }
  function tag(x) { var d = new Date(x + 'T12:00:00Z'); return isNaN(d) ? '' : new Intl.DateTimeFormat({ zh: 'zh-CN', de: 'de-DE', en: 'en-GB' }[S.s()], { day: 'numeric', month: 'long' }).format(d); }
  function tu(e) {
    var b = e.target.closest('[data-r]'); if (!b) return; var k = b.dataset.r, w = S.$('#regal'), s = S.$('.sicher', w);
    if (k === 'zeig') { var x = lies().da.filter(function (y) { return y.n === b.dataset.n; })[0], z = S.$('.r-zettel', w); if (!x) return; hops(b); S.$$('.zeug', w).forEach(function (y) { y.classList.toggle('an', y === b); }); z.innerHTML = '<b>' + T(TH[x.th].name) + '</b><span>' + T(X.von, { tag: tag(x.tag) }) + '</span><a href="#meins/' + esc(x.id) + '">' + T(x.titel) + '</a>'; b.closest('.fach').appendChild(z); z.classList.add('da'); }
    else if (k === 'leeren') { b.hidden = true; s.hidden = false; S.$('[data-r=nein]', s).focus(); } else if (k === 'nein') { s.hidden = true; b = S.$('[data-r=leeren]', w); b.hidden = false; b.focus(); }
    else if (k === 'ja') { S.weg('regal'); gesehen = {}; dazu = null; w.remove(); aufSeite(); S.hin('regal'); S.sag(t(X.geleert)); var h = S.$('#regal h2'); h.tabIndex = -1; h.focus({ preventScroll: true }); }
  }
  function licht() { S.$$('.zg').forEach(function (i) { i.src = Z.pfad(i.dataset.zeug, S.nacht(), 1); }); }
  new MutationObserver(licht).observe(document.documentElement, { attributes: true, attributeFilter: ['data-modus'] });
  S.beim(function () { imBlatt(); aufSeite(); }); S.ziel(/^regal$/, function () { hinZu(); });
  function hinZu() {
    /* 切页时弹窗会先关闭，连续翻新闻也可能没有新玩具。按架子里实际最后摆上的一件定位。 */
    var da = lies().da, neu = da[da.length - 1];
    var li = neu && S.$('#regal li[data-n="' + neu.n + '"]'), f = li && li.closest('.fach');
    if (f && S.$$('#regal .fach').indexOf(f) > 0) (S.$('.viele', f) ? li : f).scrollIntoView({ block: 'center' });
    else S.hin('regal');
  }
  /* 关上、打开那张纸不一定重画，所以地址一变也看一眼 */
  addEventListener('hashchange', function () { setTimeout(function () { imBlatt(); var w = document.getElementById('regal'); if (w && w.dataset.stand !== String(lies().da.length)) { S.halten(function () { w.remove(); aufSeite(); }); if (S.hash()[1] === 'regal') hinZu(); } }, 0); });  /* 在「我的」页里又看了几条，架子也跟上 */
  window.REGAL = { lies: lies, stelle: stelle, fach: FACH };
})();
