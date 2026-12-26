/* 分享海报：在读者自己的手机里，用画布画一张 1080×1440 的竖图。两种版式：大字、大画；白天、晚上各一套光。
   画只用我们自己的木头玩具，不用带许可的真图。二维码在 qr.js。什么都不往外传。 */
(function () {
  'use strict';
  var S = window.SPIEL, Q = window.QR, Z = window.ZEUG, D = window.DATEN; if (!S || !Q || !Z || !window.Promise) return;
  var W = 1080, H = 1440, RAND = 64;
  var X = {
    knopf: { zh: '做成图', de: 'Als Bild', en: 'As image' },
    knopf_lang: { zh: '把这条新闻做成一张图', de: 'Aus dieser Meldung ein Bild machen', en: 'Turn this story into an image' },
    titel: { zh: '发给家人朋友', de: 'Bild zum Weiterschicken', en: 'An image to send' },
    art: { zh: '版式', de: 'Aufteilung', en: 'Layout' }, wort: { zh: '大字', de: 'Schrift', en: 'Big type' }, bild: { zh: '大画', de: 'Bild', en: 'Big picture' },
    licht: { zh: '光线', de: 'Licht', en: 'Light' }, tag: { zh: '白天', de: 'Tag', en: 'Day' }, nacht: { zh: '晚上', de: 'Abend', en: 'Evening' },
    teilen: { zh: '发出去', de: 'Verschicken', en: 'Send' }, laden: { zh: '保存图片', de: 'Bild speichern', en: 'Save image' },
    lang: { zh: '长按图片也能保存。图是在你的手机里画的，没有上传。', de: 'Du kannst auch lange auf das Bild drücken. Es entsteht auf deinem Gerät, nichts wird hochgeladen.', en: 'You can also press and hold the image. It’s made on your device, nothing is uploaded.' },
    klick: { zh: '图是在你的电脑里画的，没有上传。', de: 'Das Bild entsteht auf deinem Gerät, nichts wird hochgeladen.', en: 'The image is made on your device, nothing is uploaded.' },
    malt: { zh: '正在画', de: 'Wird gezeichnet', en: 'Drawing' }, geladen: { zh: '图片存好了', de: 'Bild gespeichert', en: 'Image saved' },
    fehler: { zh: '这个浏览器不让网页画图。可以分享链接。', de: 'Dieser Browser lässt keine Bilder zu. Du kannst den Link teilen.', en: 'This browser won’t let pages draw images. You can share the link instead.' },
    scan: { zh: '扫码看这条', de: 'Scannen und lesen', en: 'Scan to read' }, quelle: { zh: '来源：{q}', de: 'Quelle: {q}', en: 'Source: {q}' },
    alt: { zh: '海报：{titel}', de: 'Bild mit der Überschrift: {titel}', en: 'Image with the headline: {titel}' }
  };
  var t = S.t, T = S.T, TITEL = 'Besley,"Titel Song","Songti SC","Noto Serif CJK SC",serif', TEXT = '"Schibsted Grotesk","PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans CJK SC","Noto Sans SC","Text Hei",sans-serif';

  /* ---------- 画布能不能用：有的浏览器禁了，有的给的是假颜色 ---------- */
  var kann = (function () { try { var c = document.createElement('canvas'); c.width = c.height = 4; var x = c.getContext('2d'); x.fillStyle = '#b9331f'; x.fillRect(0, 0, 4, 4); var d = x.getImageData(1, 1, 1, 1).data; return d[0] === 185 && d[1] === 51 && d[2] === 31 && c.toDataURL('image/png').indexOf('data:image/png') === 0; } catch (e) { return false; } })();

  /* ---------- 排字 ---------- */
  var ZU = /^[，。：；、？！”’）》」』】〉…·%‰℃,.:;?!)\]}]/, AUF = /[“‘（《「『【〈(\[{]$/, KLEB = /^(的|了|着|过|们|里|上|下|中|后|前|时|地|得|吗|呢|吧|等|个|位|项|条|家|种|次|台|款|张|份|件|名|场|天|年|月|日|周|倍|元|亿|万|岁|器|端|师|员|者|性|率|化|型|权|费|商)$/;
  var teiler = null; try { teiler = new Intl.Segmenter('zh', { granularity: 'word' }); } catch (e) {}
  function han(x) { return /[\u4e00-\u9fff]/.test(x); }
  /* 切成小块：x 文字，l 后面有空格，k 在它后面换行的代价（9 不许换） */
  function bloecke(x) {
    x = x.replace(/[\u00a0\u202f]/g, ' ').replace(/\u2060/g, '').trim(); if (!han(x)) return latein(x);
    var r = [], fest = {}; ((window.WORTE || {}).zusammen || []).forEach(function (z) { for (var i = x.indexOf(z); i >= 0; i = x.indexOf(z, i + 1)) for (var k = 1; k < z.length; k++) fest[i + k] = 1; });
    (teiler ? Array.from(teiler.segment(x)) : Array.from(x.matchAll ? x.matchAll(/[A-Za-z0-9.%+\-]+|[\s\S]/g) : x).map(function (m) { return { segment: m[0], index: m.index }; })).forEach(function (g) {
      var v = r[r.length - 1], n = g.segment; if (/^\s+$/.test(n)) { if (v) v.l = 1; return; }
      if (v && (fest[g.index] && !v.l || ZU.test(n) && !v.l || AUF.test(v.x) || !v.l && (n === '-' || /-$/.test(v.x) && /^[A-Za-z\d]/.test(n)) || !v.l && KLEB.test(n) || /^[A-Za-z\d.%]+$/.test(n) && /[A-Za-z\d.]$/.test(v.x) && !v.l || /\d$/.test(v.x) && KLEB.test(n))) { v.x += (v.l ? ' ' : '') + n; v.l = 0; } else r.push({ x: n, l: 0, k: 0 });
    });
    x.replace(/《[^》]{1,9}》/g, function (z, i) { var o = 0, a = -1, b = -1; r.forEach(function (q, k) { if (o <= i) a = k; o += q.x.length + q.l; if (b < 0 && o >= i + z.length) b = k; }); if (b > a) { var m = r.slice(a, b + 1), u = { x: m.map(function (q, k) { return q.x + (q.l && k < m.length - 1 ? ' ' : ''); }).join(''), l: r[b].l, k: 0 }; if (r.map(function (q) { return q.x; }).join('').indexOf(u.x.replace(/ /g, '')) >= 0) r.splice(a, b - a + 1, u); } return z; });  /* 短的书名不拆开 */
    for (var e = r.length - 2; e >= 0; e--) if (/^[一不没也就都再又给把被让在向对从和与为用]$/.test(r[e].x) && !r[e].l && /^[\u4e00-\u9fff]/.test(r[e + 1].x)) { r[e + 1].x = r[e].x + r[e + 1].x; r.splice(e, 1); }  /* 「病人｜一抗议」：这些单个字跟着后面走 */
    r.forEach(function (q, i) { var n = r[i + 1]; q.k = /[，。：；？！]$/.test(q.x) ? -.35 : /[、”》）]$/.test(q.x) ? 0 : !n ? 0 : q.l && !han(q.x) ? (/^(AI|KI)$/.test(q.x) ? 2.2 : .35) : Array.from(q.x).length < 2 ? 1.3 : .15; });
    return r;
  }
  function latein(x) { var r = []; x.split(/\s+/).forEach(function (w) { var v = r[r.length - 1]; if (v && (/^[–—]$/.test(w) || /\d$/.test(v.x) && /^(%|€|Prozent|Uhr|Euro|Dollar|Millionen|Milliarden|percent|million|billion|von|of)\b|^%/.test(w))) { v.x += ' ' + w; return; } var t = w.split(/(?<=[A-Za-zÄÖÜäöüß\d]{2}-)(?=[A-Za-zÄÖÜäöü\d]{3})/); t.forEach(function (y, i) { r.push({ x: y, l: i === t.length - 1 ? 1 : 0, k: i < t.length - 1 ? .5 : /[,:;.!?–]$/.test(y) ? -.1 : /^(der|die|das|ein|eine|einen|the|a|an|in|im|of|to|und|and|für|for|mit|with|von|zu)$/i.test(y) ? .25 : 0 }); }); }); return r; }
  /* 德文长词一行放不下，按音节断：最后一个辅音归后面，ch、ck、ph、th、sch 不拆 */
  function silben(w) { var r = [], v = 0; for (var i = 3; i < w.length - 2; i++) if (i - v > 2 && /[aeiouyäöü][^aeiouyäöü]*$/i.test(w.slice(0, i)) && /^(sch|ch|ck|ph|th|qu|[bcdfghjklmnpqrstvwxzß])[aeiouyäöü]/i.test(w.slice(i)) && !/ch|ck|ph|th|qu/i.test(w[i - 1] + w[i]) && !(/s/i.test(w[i - 1]) && /^ch/i.test(w.slice(i)))) { r.push(w.slice(v, i)); v = i; } r.push(w.slice(v)); return r; }
  function zerlegt(c, bl, breit) {
    var r = []; bl.forEach(function (q) {
      if (c.measureText(q.x).width <= breit) return r.push(q); if (han(q.x)) return Array.from(q.x).forEach(function (z, i, l) { var v = r[r.length - 1]; if (i && (ZU.test(z) || AUF.test(l[i - 1]))) v.x += z; else r.push({ x: z, l: 0, k: .6 }); if (i === l.length - 1) { r[r.length - 1].l = q.l; r[r.length - 1].k = q.k; } });
      var s = silben(q.x), z = ''; s.forEach(function (y) { if (z && c.measureText(z + y + '-').width > breit) { r.push({ x: z + '-', l: 0, k: 1 }); z = ''; } z += y; while (c.measureText(z).width > breit) { var n = z.length; while (n > 2 && c.measureText(z.slice(0, n) + '-').width > breit) n--; r.push({ x: z.slice(0, n) + '-', l: 0, k: 1 }); z = z.slice(n); } }); r.push({ x: z, l: q.l, k: q.k });
    }); return r;
  }
  function zeilen(c, text, breit, klein) { /* 总代价最小的分行：行数少、长短匀、在标点后面断 */
    var b = zerlegt(c, bloecke(text), breit), n = b.length, K = [0], V = [0], j, i, leer = c.measureText(' ').width, w = b.map(function (q) { return c.measureText(q.x).width; }), r = [];
    for (j = 1; j <= n; j++) for (K[j] = 1e9, i = j - 1, V[j] = i; i >= 0; i--) { var g = 0; for (var k = i; k < j; k++) g += w[k] + (k < j - 1 && b[k].l ? leer : 0); if (g > breit && i < j - 1) break; var f = (breit - g) / breit, x = K[i] + (klein ? 4 : 1.6) + f * f * (j === n ? .7 : 1.5) + (i ? klein ? Math.max(0, b[i - 1].k) : b[i - 1].k : 0) + (j === n && i && g < breit * .3 ? .7 : 0); if (x < K[j]) { K[j] = x; V[j] = i; } }
    for (j = n; j > 0; j = V[j]) r.unshift(b.slice(V[j], j).map(function (q, i, l) { return q.x + (q.l && i < l.length - 1 ? ' ' : ''); }).join('')); return r;
  }
  function satz(c, text, o) { /* 从大到小试字号，直到放得下。o: breit hoch max min zeilen font luft */
    for (var g = o.max; ; g -= 4) { c.font = o.font(g); var bl = bloecke(text), dick = Math.max.apply(0, bl.map(function (q) { return c.measureText(q.x).width; })), z = zeilen(c, text, o.breit, o.klein); if (g <= o.min || dick <= o.breit && z.length <= o.zeilen && z.length * g * o.luft <= o.hoch) { var zuviel = Math.max(1, Math.floor(o.hoch / (g * o.luft))); if (z.length > zuviel && g <= o.min) { z = z.slice(0, zuviel); z[zuviel - 1] = z[zuviel - 1].replace(/[，。、,.\s]*.$/, '…'); } return { z: z, g: g, h: z.length * g * o.luft }; } }
  }
  function schreib(c, r, x, y, o, farbe) { c.font = o.font(r.g); c.fillStyle = farbe; c.textBaseline = 'alphabetic'; r.z.forEach(function (z, i) { var vor = /^[《（【「]/.test(z) ? c.measureText(z[0]).width * .46 : /^[“„"]/.test(z) ? c.measureText(z[0]).width * .7 : 0; c.fillText(z, x - vor, y + (i + .5) * r.g * o.luft + r.g * .36); }); return y + r.h; }

  /* ---------- 画 ---------- */
  var geholt = {};
  function hol(p) { if (geholt[p]) return geholt[p]; return geholt[p] = new Promise(function (f) { var i = new Image(); i.onload = function () { (i.decode ? i.decode() : Promise.resolve()).then(function () { f(i); }, function () { f(i); }); }; i.onerror = function () { delete geholt[p]; f(null); }; i.src = p; }); }
  function umriss(i) { /* 玩具本身在哪（影子不算），好让它站在边上 */
    if (i.umriss) return i.umriss; var k = document.createElement('canvas'), w = k.width = 150, h = k.height = Math.round(150 * i.naturalHeight / i.naturalWidth), c = k.getContext('2d', { willReadFrequently: true }); c.drawImage(i, 0, 0, w, h); var d = c.getImageData(0, 0, w, h).data, a = w, b = h, e = 0, f = 0;
    for (var y = 0; y < h; y++) for (var x = 0; x < w; x++) if (d[(y * w + x) * 4 + 3] > 215) { a = Math.min(a, x); e = Math.max(e, x); b = Math.min(b, y); f = Math.max(f, y); } if (e <= a) { a = b = 0; e = w; f = h; } return i.umriss = { x: a / w, y: b / h, b: (e - a + 1) / w, h: (f - b + 1) / h };
  }
  function stell(c, i, x, y, b, h, wo) { /* 玩具本身放进这个框，底边踩在 y+h 上 */ var u = umriss(i), k = Math.min(b / (u.b * i.naturalWidth), h / (u.h * i.naturalHeight)), w = i.naturalWidth * k, g = i.naturalHeight * k, l = x + (b - u.b * w) * (wo == null ? .5 : wo); c.imageSmoothingQuality = 'high'; c.drawImage(i, l - u.x * w, y + h - (u.y + u.h) * g, w, g); }
  function rund(c, x, y, b, h, r) { c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + b, y, x + b, y + h, r); c.arcTo(x + b, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + b, y, r); c.closePath(); }
  function tisch(c, nacht, lampe, fenster) { /* 桌面：早上窗格斜照，晚上台灯 */
    c.fillStyle = nacht ? '#14313a' : '#e0e8e8'; c.fillRect(0, 0, W, H);
    if (nacht) { var g = c.createRadialGradient(W - 150, 120, 20, W - 150, 120, 1150); [[0, '#8d7d4e'], [.12, '#56675a'], [.32, '#2c5257'], [.62, '#1c404a'], [1, '#14313a']].forEach(function (z) { g.addColorStop(z[0], z[1]); }); c.fillStyle = g; c.fillRect(0, 0, W, H); }
    else if (fenster) { c.drawImage(fenster, -330, -120, 2500, 1562.5); }
    if (lampe) stell(c, lampe, W - 176, 40, 116, 120);
  }
  function code(c, q, x, y, g) { /* 底板一样大，码在中间，格子取整数，扫得清楚 */ var p = Math.floor(g / (q.n + 6)), r = Math.round((g - p * q.n) / 2); c.fillStyle = '#fffdf7'; rund(c, x, y, g, g, 14); c.fill(); c.fillStyle = '#17262d'; for (var j = 0; j < q.n; j++) for (var i = 0; i < q.n; i++) if (q.an(i, j)) c.fillRect(x + r + i * p, y + r + j * p, p, p); }
  function datum(m) { var d = new Date(m.zeit_utc || D.jetzt.zeit_utc); if (isNaN(d)) return ''; var l = S.s(); return new Intl.DateTimeFormat({ zh: 'zh-CN', de: 'de-DE', en: 'en-GB' }[l], { timeZone: 'Europe/Berlin', year: 'numeric', month: 'long', day: 'numeric' }).format(d); }
  function schatten(c, an) { c.shadowColor = an ? 'rgba(8,22,28,.24)' : 'transparent'; c.shadowBlur = an ? 26 : 0; c.shadowOffsetY = an ? 10 : 0; }

  function male(m, o) { /* → Promise<canvas>。o: { art: 'wort'|'bild', nacht } */
    var ti = t(m.titel), sz = t(m.satz), bn = Z.bild(m), url = S.adresse(m), q = Q.mach(url), zeichen = ti + t(D.ui.seite.name);
    var f = document.fonts, warte = f && f.load ? Promise.all(['750 80px Besley', '750 80px "Titel Song"', '500 40px "Schibsted Grotesk"', '650 40px "Schibsted Grotesk"'].map(function (x) { return f.load(x, zeichen).catch(function () {}); })) : Promise.resolve();
    return Promise.all([bn ? hol(Z.pfad(bn, o.nacht)) : null, hol(((window.OPTIONEN || {}).wurzel || '') + 'bilder/' + (o.nacht ? 'nacht' : 'tag') + '/schalter.avif'), o.nacht ? null : hol(((window.OPTIONEN || {}).wurzel || '') + 'bilder/fensterlicht.svg'), Promise.race([warte, new Promise(function (g) { setTimeout(g, 2500); })])]).then(function (r) {
      var k = document.createElement('canvas'); k.width = W; k.height = H; var c = k.getContext('2d'); if (!c || !q) throw new Error('画不了'); var zh = han(ti);
      var FT = function (g) { return '750 ' + g + 'px ' + TITEL; }, FS = function (g) { return '450 ' + g + 'px ' + TEXT; }, FM = function (g) { return '650 ' + g + 'px ' + TEXT; };
      (o.art === 'wort' ? wort : bild)(c, r[0], r[1], r[2]);
      k.adresse = url; return k;

      function fuss(farbe, leise) { /* 最下面：谁报的、哪天、扫码 */
        var g = 256, x = W - RAND - g, y = H - RAND - 8, b = x - RAND - 30, zwei = t(X.quelle, { q: S.quelle(m) }); code(c, q, x, y - g + 8, g); c.textBaseline = 'alphabetic'; c.fillStyle = leise; c.font = FS(30); c.textAlign = 'center'; c.fillText(t(X.scan), x + g / 2, y - g - 8); c.textAlign = 'left';
        c.font = FS(33); while (zwei.length > 6 && c.measureText(zwei).width > b) zwei = zwei.slice(0, -2) + '…'; c.fillText('news.aiimmigrant.de', RAND, y); c.fillText(zwei, RAND, y - 46); c.fillStyle = farbe; c.font = FT(44); c.fillText(t(D.ui.seite.name), RAND, y - 104);
      }
      function tag(x, y, farbe) { c.textBaseline = 'alphabetic'; c.fillStyle = farbe; c.font = FM(36); c.fillText(datum(m), x, y); }

      function wort(c, i, lampe, fe) { /* 大字：一整块积木，标题占满，玩具站在积木前面 */
        var fa = Z.farben[Z.farbe(m.thema)], bx = 40, by = 40, bb = W - 80, ix = bx + 52, ib = bb - 104; tisch(c, o.nacht, null, fe); if (o.nacht && Z.farbe(m.thema) === 'tinte') fa = Z.farben.blau;
        var OT = { breit: ib, hoch: zh ? 560 : 510, max: zh ? 148 : 116, min: zh ? 76 : 66, zeilen: 5, font: FT, luft: zh ? 1.2 : 1.1 }, a = satz(c, ti, OT), OS = { breit: ib, hoch: 180, max: 42, min: 34, zeilen: 3, klein: 1, font: FS, luft: 1.42 }, z = sz ? satz(c, sz, OS) : null, th = 116 + a.h + (z ? 26 + z.h : 0) + 60, bh = Math.max(700, Math.min(1000, th + 40));
        schatten(c, 1); c.fillStyle = fa[0]; rund(c, bx, by, bb, bh, 20); c.fill(); schatten(c, 0);
        tag(ix, by + 78, fa[1]); var y = schreib(c, a, ix, by + 112, OT, fa[1]); if (z) schreib(c, z, ix, y + 26, OS, fa[1]);
        fuss(o.nacht ? '#fbf1de' : '#17262d', o.nacht ? '#b3c8c6' : '#48606a');
        if (i) { var unten = H - RAND - 190, oben = Math.max(by + th - 34, unten - 470); stell(c, i, RAND, oben, W - 2 * RAND - 256 - 20, unten - oben, .45); }
      }
      function bild(c, i, lampe, fe) { /* 大画：玩具摆在桌上，标题写在下面 */
        var tinte = o.nacht ? '#fbf1de' : '#17262d', leise = o.nacht ? '#b3c8c6' : '#48606a', ib = W - 2 * RAND; tisch(c, o.nacht, o.nacht ? lampe : null, fe);
        var OT = { breit: ib, hoch: 370, max: zh ? 112 : 94, min: zh ? 60 : 60, zeilen: ti.length > (zh ? 40 : 90) ? 5 : 4, font: FT, luft: zh ? 1.2 : 1.1 }, a = satz(c, ti, OT), OS = { breit: ib, hoch: 180, max: 40, min: 34, zeilen: 3, klein: 1, font: FS, luft: 1.42 }, z = sz ? satz(c, sz, OS) : null, th = a.h + (z ? 20 + z.h : 0), y = H - RAND - 268 - 84 - th;
        if (i) { var u = umriss(i), hh = y - 150, br = Math.min(W - 110, hh * u.b * i.naturalWidth / (u.h * i.naturalHeight)), ho = br * u.h * i.naturalHeight / (u.b * i.naturalWidth), eng = o.nacht && 110 + hh - ho < 185; stell(c, i, 60, 110, eng ? W - 270 : W - 110, hh, .62); }  /* 晚上别撞上右上角的台灯 */
        tag(RAND, 100, o.nacht ? '#ffb95e' : '#b9331f'); y = schreib(c, a, RAND, y, OT, tinte); if (z) schreib(c, z, RAND, y + 20, OS, tinte); fuss(tinte, leise);
      }
    });
  }

  /* ---------- 弹层 ---------- */
  function auf(m) {
    var d = S.blatt('plakat', 'plakat-titel'); if (!d) return; var fin = matchMedia('(pointer: coarse)').matches, st = S.lies('plakat', {}), o = { art: st.art === 'bild' ? 'bild' : 'wort', nacht: S.nacht() }, lauf = 0, datei = null;
    var wahl = function (n, l) { return '<div class="p-wahl" role="group" aria-label="' + T(X[n]) + '">' + l.map(function (x) { return '<button type="button" class="wahl" data-p="' + x + '">' + T(X[x]) + '</button>'; }).join('') + '</div>'; };
    d.innerHTML = '<div class="blatt-innen">' + S.zuKnopf() + '<h2 id="plakat-titel" class="titel" tabindex="-1">' + T(X.titel) + '</h2><div class="p-buehne" aria-busy="true"><img alt=""><span class="p-malt">' + T(X.malt) + '…</span></div><div class="p-regler">' + wahl('art', ['wort', 'bild']) + wahl('licht', ['tag', 'nacht']) + '</div><div class="p-tun"><button type="button" class="knopf voll" data-p="teilen" hidden>' + T(X.teilen) + '</button><button type="button" class="knopf voll" data-p="laden">' + T(X.laden) + '</button></div><p class="p-klein">' + T(fin ? X.lang : X.klick) + '</p><p class="p-stand vorlesen" role="status"></p></div>';
    var b = S.$('.p-buehne', d), im = S.$('img', b), kt = S.$('[data-p=teilen]', d), kl = S.$('[data-p=laden]', d);
    function stand() { S.$$('.p-wahl .wahl', d).forEach(function (x) { x.setAttribute('aria-pressed', x.dataset.p === o.art || x.dataset.p === (o.nacht ? 'nacht' : 'tag')); }); }
    function mal() {
      var n = ++lauf, von = performance.now(); b.setAttribute('aria-busy', 'true'); stand(); datei = null; kl.disabled = kt.disabled = true;
      return male(m, o).then(function (k) {
        if (n !== lauf) return; im.src = k.toDataURL('image/png'); im.alt = t(X.alt, { titel: t(m.titel) }); b.setAttribute('aria-busy', 'false'); d.dataset.ms = Math.round(performance.now() - von); d.dataset.url = k.adresse;  /* 用 data: 地址，微信里长按才认 */
        return new Promise(function (f) { k.toBlob(function (p) { if (n === lauf && p) { datei = new Blob([p], { type: 'image/png' }); datei.kurz = m.id.replace(/[^\w-]/g, '').slice(0, 60) + '.png'; kl.disabled = kt.disabled = false; var df; try { df = new File([p], datei.kurz, { type: 'image/png' }); datei.file = df; } catch (e) {} var geht = fin && df && navigator.canShare && navigator.canShare({ files: [df] }); kt.hidden = !geht; kl.classList.toggle('voll', !geht); d.dataset.fertig = (+d.dataset.fertig || 0) + 1; } f(); }, 'image/png'); });
      }).catch(function () { if (n !== lauf) return; b.setAttribute('aria-busy', 'false'); b.innerHTML = '<p class="p-fehler">' + T(X.fehler) + '</p>'; S.$('.p-regler', d).hidden = S.$('.p-tun', d).hidden = S.$('.p-klein', d).hidden = true; });
    }
    d.addEventListener('click', function (e) {
      var k = e.target.closest('[data-p]'); if (!k) return; var p = k.dataset.p;
      if (p === 'wort' || p === 'bild') { o.art = p; S.setz('plakat', { art: p }); mal(); } else if (p === 'tag' || p === 'nacht') { o.nacht = p === 'nacht'; mal(); }
      else if (p === 'laden' && datei) { var a = document.createElement('a'), u = URL.createObjectURL(datei); a.href = u; a.download = datei.kurz; d.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(u); }, 20000); S.sag(t(X.geladen)); }
      else if (p === 'teilen' && datei) navigator.share({ files: [datei.file] }).catch(function (e) { if (!e || e.name !== 'AbortError') { kt.hidden = true; kl.classList.add('voll'); } });
    });
    d.showModal(); S.$('#plakat-titel', d).focus({ preventScroll: true }); mal();
  }

  if (kann) S.beim(function () { /* 详情那张纸画好了，就在「分享」旁边放一个按钮 */
    var b = S.$('#haus .blatt'), l = b && S.$('.zu-leiste', b); if (!l || S.$('.als-bild', l) || !S.offen()) return; var k = document.createElement('button'), r = S.$('.teilen', l); k.type = 'button'; k.className = 'als-bild'; k.setAttribute('aria-label', t(X.knopf_lang));
    k.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8.5 7.5h7M8.5 11h4"/><path d="M13 14.5h3v3h-3z"/></svg><span>' + T(X.knopf) + '</span>'; k.addEventListener('click', function () { var m = S.offen(); if (m) auf(m); }); l.insertBefore(k, r);
  });
  window.PLAKAT = { kann: kann, male: male, auf: auf };
})();
