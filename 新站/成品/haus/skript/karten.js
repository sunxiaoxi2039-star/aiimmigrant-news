/* 提示词能改、能分享。八张现成的：点「改」就地改，存成自己的，随时恢复原样。
   自己的那份存在这台设备上（tisch.eigene）。分享出去的网址把整段话压小了放在 # 后面：不经过服务器，对方打开就是你改过的那份。 */
(function () {
  'use strict';
  var S = window.SPIEL, D = window.DATEN; if (!S || !D.meins) return; var t = S.t, T = S.T, esc = S.esc, U = D.ui.meins, MAX = 6000, GRENZE = 7600;
  var X = {
    aendern: { zh: '改', de: 'Ändern', en: 'Edit' }, teilen: { zh: '分享', de: 'Teilen', en: 'Share' }, abbrechen: { zh: '不改了', de: 'Abbrechen', en: 'Cancel' },
    sichern: { zh: '存成我的', de: 'Für mich speichern', en: 'Save as mine' }, gesichert: { zh: '存好了，只在这台设备上', de: 'Gespeichert, nur auf diesem Gerät', en: 'Saved, on this device only' }, nichtgesichert: { zh: '这个浏览器不让存。先复制走吧。', de: 'Dieser Browser speichert nichts. Kopier den Text lieber.', en: 'This browser doesn’t store anything. Copy the text instead.' },
    zurueck: { zh: '恢复原样', de: 'Original zurückholen', en: 'Restore the original' }, zurueckda: { zh: '恢复原样了', de: 'Das Original ist wieder da', en: 'The original is back' },
    meiner: { zh: '你改过的', de: 'Von dir geändert', en: 'Edited by you' }, feld: { zh: '改这段提示词', de: 'Prompt ändern', en: 'Edit the prompt' }, leer: { zh: '还空着，写点什么再存。', de: 'Noch leer. Schreib erst etwas hinein.', en: 'It’s empty. Write something first.' },
    link: { zh: '链接复制好了，发给谁都能打开', de: 'Link kopiert. Wer ihn öffnet, sieht genau diesen Text.', en: 'Link copied. Anyone who opens it sees this text.' }, lang: { zh: '太长了，链接装不下。复制文字发过去吧。', de: 'Zu lang für einen Link. Schick lieber den Text.', en: 'Too long for a link. Send the text instead.' },
    vorweg: { zh: '一张能直接用的 AI 提示词：{name}', de: 'Ein fertiger KI-Prompt: {name}', en: 'A ready-made AI prompt: {name}' },
    fremd: { zh: '别人分享给你的提示词', de: 'Ein Prompt, den dir jemand schickt', en: 'A prompt someone shared with you' }, fremdklein: { zh: '这段话是对方写的，不是我们。先读一遍，再交给你的 AI。', de: 'Den Text hat jemand anderes geschrieben, nicht wir. Lies ihn, bevor du ihn deiner KI gibst.', en: 'Someone else wrote this, not us. Read it before you hand it to your AI.' }, kaputt: { zh: '这个链接不完整，提示词读不出来。', de: 'Der Link ist unvollständig, der Prompt lässt sich nicht lesen.', en: 'This link is incomplete, so the prompt can’t be read.' },
    ohne: { zh: '我的提示词', de: 'Mein Prompt', en: 'My prompt' }, kopie: { zh: '{name}（改过）', de: '{name} (geändert)', en: '{name} (edited)' }, name: { zh: '名字', de: 'Name', en: 'Name' }, unsicher: { zh: '改过的还没存。真的关上？', de: 'Noch nicht gespeichert. Trotzdem schließen?', en: 'Not saved yet. Close anyway?' }, geloescht: { zh: '删掉了', de: 'Gelöscht', en: 'Deleted' }, oeffnen: { zh: '打开', de: 'Öffnen', en: 'Open' }
  };
  var TEIL = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V4M7.5 8 12 3.5 16.5 8M5 12.5V20h14v-7.5"/></svg>';
  function txt(x, n) { return typeof x === 'string' ? x.replace(/\r/g, '').slice(0, n) : ''; }
  function karte(id) { return D.meins.karten.filter(function (k) { return k.id === id; })[0] || null; }
  function eigene() { var l = S.lies('eigene', []); return (Array.isArray(l) ? l : []).filter(function (e) { return e && /^[\w-]{1,40}$/.test(e.id) && typeof e.text === 'string' && typeof e.name === 'string'; }).slice(0, 200); }
  function setz(l) { return S.setz('eigene', l); }
  function zuKarte(id) { return eigene().filter(function (e) { return e.karte === id && e.s === S.s(); })[0] || null; }
  function neueId() { return 'e' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }

  /* ---------- 网址：p1 没压，p2 压过 ---------- */
  function b64(b) { var s = ''; for (var i = 0; i < b.length; i += 8192) s += String.fromCharCode.apply(0, b.subarray(i, i + 8192)); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
  function b64weg(x) { return Uint8Array.from(atob(x.replace(/-/g, '+').replace(/_/g, '/')), function (c) { return c.charCodeAt(0); }); }
  function strom(b, st) { return new Response(new Blob([b]).stream().pipeThrough(st)).arrayBuffer().then(function (a) { return new Uint8Array(a); }); }
  function packe(e) { var b = new TextEncoder().encode(JSON.stringify([e.name, e.text, e.s, e.karte || ''])); return (window.CompressionStream ? strom(b, new CompressionStream('deflate-raw')).then(function (k) { return 'p2' + b64(k); }) : Promise.resolve('p1' + b64(b))).then(function (x) { return x.length > GRENZE ? null : x; }); }
  function ausLink(x) { /* 外面来的，当陌生东西：只收文字，超长的截断，太大的不解 */
    if (!/^p[12][\w-]+$/.test(x) || x.length > GRENZE + 400) return Promise.resolve(null);
    return Promise.resolve().then(function () { var b = b64weg(x.slice(2)); return x[1] === '1' ? b : strom(b, new DecompressionStream('deflate-raw')); }).then(function (b) { if (b.length > 80000) return null; var l = JSON.parse(new TextDecoder().decode(b)); if (!Array.isArray(l) || !txt(l[1], MAX).trim()) return null; return { name: txt(l[0], 60) || t(X.ohne), text: txt(l[1], MAX), s: /^(zh|de|en)$/.test(l[2]) ? l[2] : '', karte: karte(l[3]) ? l[3] : '' }; }).catch(function () { return null; });
  }
  function url(teil) { return S.basis() + '?sprache=' + S.s() + '#meins/' + teil; }
  function teile(name, teil) { /* 链接前面带上名字：光秃秃一长串，家人会当成诈骗 */ S.teile({ title: name, text: t(X.vorweg, { name: name }), url: url(teil) }, t(X.link)); }
  function teileEigen(e) { return packe(e).then(function (x) { if (x) teile(e.name, x); else S.sag(t(X.lang)); }); }

  /* ---------- 现成的卡：在详情那张纸上直接改 ---------- */
  function kartenBlatt() {
    var b = S.$('#haus .blatt'), h = S.hash()[1] || '', k = h.indexOf('karte-') === 0 ? karte(h.slice(6)) : null, p = b && S.$('#kprompt', b); if (!k || !p || p.dataset.spiel) return; p.dataset.spiel = 1;
    var tun = S.$('.tun', b), orig = t(k.prompt), kop = S.$('[data-tu=kopiere-karte]', tun), ueb = p.parentNode.querySelector('h3'), mein, ti = S.$('#blatt-titel', b), tiAlt = ti.innerHTML, nl = document.createElement('label'); nl.className = 'k-name k-kname'; nl.innerHTML = T(X.name) + '<input maxlength="60" autocomplete="off">'; p.parentNode.insertBefore(nl, p.parentNode.firstChild); p.classList.add('kp'); tun.classList.add('k-tun');
    kop.removeAttribute('data-tu'); kop.addEventListener('click', function () { var f = S.$('textarea', b); S.kopiere(f ? f.value : mein ? mein.text : orig); });  /* 复制的是眼前这一份，不是原来那一份 */
    var knopf = function (kl, x, f) { var n = document.createElement('button'); n.type = 'button'; n.className = kl; n.innerHTML = x; n.addEventListener('click', f); return n; };
    var an = knopf('knopf', T(X.aendern), function () { schreiben(); }), te = knopf('knopf k-teil', TEIL + '<span>' + T(X.teilen) + '</span>', function () { if (mein) teileEigen(mein); else teile(t(k.titel), 'karte-' + k.id); }), zu = knopf('still k-zurueck', T(X.zurueck), function () { var alt = eigene(), weg = mein; setz(alt.filter(function (e) { return e.id !== weg.id; })); ruhe(); liste(1); an.focus(); S.sag(t(X.zurueckda), function () { setz(alt); ruhe(); liste(1); }); });
    var gut = knopf('knopf voll', T(X.sichern), function () { var f = S.$('textarea', b), x = txt(f.value, MAX).trim(), nm = txt(S.$('.k-kname input', b).value, 60).trim() || t(k.titel); if (!x) { S.sag(t(X.leer)); f.focus(); return; } var l = eigene(), da = l.filter(function (e) { return e.karte === k.id && e.s === S.s(); })[0], ok = true; if (x === orig && nm === t(k.titel)) l = l.filter(function (e) { return e !== da; }); else if (da) { da.text = x; da.name = nm; } else l.unshift({ id: neueId(), name: nm, text: x, s: S.s(), karte: k.id }); ok = setz(l); ruhe(); liste(1); an.focus(); S.sag(t(x === orig && nm === t(k.titel) ? X.zurueckda : ok ? X.gesichert : X.nichtgesichert)); }), nein = knopf('knopf', T(X.abbrechen), function () { ruhe(); an.focus(); });
    tun.appendChild(an); tun.appendChild(te); tun.parentNode.insertBefore(zu, tun.nextSibling); tun.appendChild(gut); tun.appendChild(nein);
    function ruhe() { mein = zuKarte(k.id); p.textContent = mein ? mein.text : orig; nl.hidden = true; if (mein && mein.name !== t(k.titel)) ti.textContent = mein.name; else ti.innerHTML = tiAlt; if (ueb) ueb.innerHTML = T(U.karte_prompt) + (mein ? ' <small class="k-marke">' + T(X.meiner) + '</small>' : ''); zu.hidden = !mein; an.hidden = te.hidden = kop.hidden = false; gut.hidden = nein.hidden = true; }
    function schreiben() { p.innerHTML = ''; var f = document.createElement('textarea'); f.className = 'k-feld'; f.maxLength = MAX; f.value = mein ? mein.text : orig; f.setAttribute('aria-label', t(X.feld)); p.appendChild(f); wachse(f); nl.hidden = false; nl.lastChild.value = mein ? mein.name : t(k.titel); kop.hidden = an.hidden = te.hidden = true; zu.hidden = true; gut.hidden = nein.hidden = false; f.focus(); f.setSelectionRange(0, 0); f.scrollIntoView({ block: 'nearest' }); }
    ruhe();
  }
  function wachse(f) { var m = function () { f.style.height = 'auto'; f.style.height = f.scrollHeight + 4 + 'px'; }; f.addEventListener('input', m); requestAnimationFrame(m); m(); }

  /* ---------- 自己存的：接在「我的提示词」下面 ---------- */
  function vorschau(x) { x = x.replace(/https?:\/\/\S+/g, '').replace(/\s+/g, ' ').trim(); return x.length > 70 ? x.slice(0, 68) + '…' : x; }
  function liste(neu) {
    var w = S.$('#inhalt #meine-prompts'); if (!w) return; var alt = S.$('.eigene', w); if (alt && !neu) return; if (alt) alt.remove(); var l = eigene(), leer = S.$('.nichts', w), dort = S.lies('prompts', []);
    if (leer) { leer.hidden = !!l.length; w.classList.toggle('leer', !l.length); }
    S.$$('.gespeichert:not(.eigene) li', w).forEach(function (li, i) { /* 上面拼出来、存下的那些，也给「改」和「分享」 */
      if (S.$('.k-mehr', li)) return; var p = dort[i]; if (!p || typeof p.text !== 'string') return; var m = document.createElement('span'); m.className = 'k-mehr'; m.innerHTML = '<button type="button" class="still" data-k="alt-aendern" data-i="' + i + '">' + T(X.aendern) + '</button><button type="button" class="still" data-k="alt-teilen" data-i="' + i + '">' + T(X.teilen) + '</button>'; li.appendChild(m); });
    if (!l.length) return; var u = document.createElement('ul'); u.className = 'gespeichert eigene';
    u.innerHTML = l.map(function (e) { return '<li data-id="' + e.id + '"><b>' + esc(e.name) + (e.karte ? ' <small class="k-marke">' + T(X.meiner) + '</small>' : '') + '</b><span>' + esc(vorschau(e.text)) + '</span><button type="button" class="knopf klein" data-k="kopieren">' + T(U.kopieren) + '</button><button type="button" class="still" data-k="auf">' + T(X.aendern) + '</button><button type="button" class="still" data-k="teilen">' + T(X.teilen) + '</button><button type="button" class="still" data-k="weg">' + T(U.loeschen) + '</button></li>'; }).join(''); w.appendChild(u);
  }
  document.addEventListener('click', function (ev) {
    var b = ev.target.closest('#meine-prompts [data-k]'); if (!b) return; var k = b.dataset.k, l = eigene(), li = b.closest('li'), e = l.filter(function (x) { return x.id === li.dataset.id; })[0], p = S.lies('prompts', [])[b.dataset.i];
    if (k === 'alt-teilen' && p) teileEigen({ name: p.name, text: p.text, s: p.s || S.s() }); else if (k === 'alt-aendern' && p) zettel({ name: t(X.kopie, { name: p.name }), text: p.text, s: p.s || S.s() }, 1); if (!e) return;
    if (k === 'kopieren') S.kopiere(e.text); else if (k === 'teilen') teileEigen(e); else if (k === 'auf') zettel(e, 1); else if (k === 'weg') { setz(l.filter(function (x) { return x !== e; })); liste(1); S.sag(t(X.geloescht), function () { setz(l); liste(1); }); var h = S.$('#meine-prompts h2'); h.tabIndex = -1; h.focus({ preventScroll: true }); }
  });

  /* ---------- 一张纸：看自己的、改自己的，或者看别人发来的 ---------- */
  function zettel(e, schreib, fremd) {
    var d = S.blatt('k-blatt', 'k-titel'); if (!d) return; var orig = e.karte && karte(e.karte), anfang = '';
    d.innerHTML = '<div class="blatt-innen">' + S.zuKnopf() + (fremd ? '<p class="k-von">' + T(X.fremd) + '</p>' : '') + '<h2 id="k-titel" class="titel" tabindex="-1">' + esc(e.name) + '</h2>' + (fremd ? '<p class="satz">' + T(X.fremdklein) + '</p>' : '<label class="k-name">' + T(X.name) + '<input maxlength="60" autocomplete="off"></label>') + '<div class="papier"><h3>' + T(U.karte_prompt) + '</h3>' + (fremd ? '<div class="prompt kp"></div>' : '<textarea class="k-feld" maxlength="' + MAX + '" aria-label="' + T(X.feld) + '"></textarea>') + '</div><div class="tun">' + (fremd ? '<button type="button" class="knopf voll" data-z="kopieren">' + T(U.kopieren) + '</button><button type="button" class="knopf" data-z="nehmen">' + T(X.sichern) + '</button>' : '<button type="button" class="knopf voll" data-z="sichern">' + T(X.sichern) + '</button><button type="button" class="knopf" data-z="kopieren">' + T(U.kopieren) + '</button><button type="button" class="knopf k-teil" data-z="teilen">' + TEIL + '<span>' + T(X.teilen) + '</span></button>') + '</div>' + (orig && !fremd && orig.prompt[e.s] ? '<button type="button" class="still" data-z="zurueck">' + T(X.zurueck) + '</button>' : '') + '</div>';
    var f = S.$('textarea', d), n = S.$('input', d); if (f) { f.value = e.text; n.value = e.name; } else S.$('.prompt', d).textContent = e.text; if (f) anfang = f.value + '\n' + n.value;
    var jetzt = function () { return { id: e.id || neueId(), name: n ? txt(n.value, 60).trim() || t(X.ohne) : e.name, text: f ? txt(f.value, MAX).trim() : e.text, s: e.s || S.s(), karte: e.karte || '' }; };
    var sichern = function (q) { if (!q.text) { S.sag(t(X.leer)); if (f) f.focus(); return; } var l = eigene(), i = l.map(function (x) { return x.id; }).indexOf(q.id); if (i < 0) l.unshift(q); else l[i] = q; var ok = setz(l); anfang = null; d.close(); liste(1); S.sag(t(ok ? X.gesichert : X.nichtgesichert)); };
    d.addEventListener('click', function (ev) { var b = ev.target.closest('[data-z]'), z = b && b.dataset.z; if (!z) return; if (z === 'kopieren') S.kopiere(jetzt().text); else if (z === 'teilen') teileEigen(jetzt()); else if (z === 'sichern') sichern(jetzt()); else if (z === 'nehmen') { var q = jetzt(); q.karte = ''; sichern(q); } else if (z === 'zurueck') { var war = f.value; f.value = orig.prompt[e.s]; f.dispatchEvent(new Event('input')); S.sag(t(X.zurueckda), function () { f.value = war; f.dispatchEvent(new Event('input')); }); } });
    /* 改了没存就关：先问一声 */
    var gefragt = 0, frage = function (ev) { if (!f || anfang === null || f.value + '\n' + n.value === anfang || gefragt) return; ev.preventDefault(); ev.stopImmediatePropagation(); gefragt = 1; setTimeout(function () { gefragt = 0; }, 4000); S.sag(t(X.unsicher)); };
    d.addEventListener('cancel', frage); d.addEventListener('click', function (ev) { if (ev.target === d || ev.target.closest('[data-spiel=zu]')) frage(ev); }, true);
    d.showModal(); if (f) wachse(f); S.$('#k-titel', d).focus({ preventScroll: true });
  }

  S.beim(function () { kartenBlatt(); liste(); });
  S.ziel(/^p[12][\w-]{4,}$/, function (x) { ausLink(x).then(function (e) { if (e) zettel(e, 0, 1); else S.sag(t(X.kaputt)); }); });
  window.KARTEN = { packe: packe, aus: ausLink, eigene: eigene };
})();
