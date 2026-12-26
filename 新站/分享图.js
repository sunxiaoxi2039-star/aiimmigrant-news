/* 画分享图。出站.py 给一张单子：{wurzel, aus, seiten:{文件名: 网页}}，六张一起画。jpg 直接存；png 压成 32 色以内，一张十几 KB。 */
'use strict';
const { chromium } = require('playwright'), fs = require('fs'), path = require('path'), zlib = require('zlib');
const J = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), ART = { '.css': 'text/css', '.woff2': 'font/woff2', '.jpg': 'image/jpeg' };
const crcT = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
const crc = b => { let c = ~0; for (const x of b) c = crcT[(c ^ x) & 255] ^ (c >>> 8); return ~c >>> 0; };
const teil = (n, d) => { const k = Buffer.concat([Buffer.from(n), d]), a = Buffer.alloc(4), z = Buffer.alloc(4); a.writeUInt32BE(d.length); z.writeUInt32BE(crc(k)); return Buffer.concat([a, k, z]); };
function klein(png) { /* 整张只有几种实色：量成一张小色表，再压一遍 */
  let p = 8, W, H, art, dat = []; while (p < png.length) { const n = png.readUInt32BE(p), t = png.toString('latin1', p + 4, p + 8), d = png.subarray(p + 8, p + 8 + n); if (t === 'IHDR') { W = d.readUInt32BE(0); H = d.readUInt32BE(4); art = d[9]; } if (t === 'IDAT') dat.push(d); p += n + 12; }
  const B = art === 6 ? 4 : 3, roh = zlib.inflateSync(Buffer.concat(dat)), Z = W * B, bild = Buffer.alloc(Z * H);
  for (let y = 0; y < H; y++) { const f = roh[y * (Z + 1)]; for (let x = 0; x < Z; x++) { const a = x >= B ? bild[y * Z + x - B] : 0, b = y ? bild[(y - 1) * Z + x] : 0, c = x >= B && y ? bild[(y - 1) * Z + x - B] : 0; let q = 0; if (f === 1) q = a; else if (f === 2) q = b; else if (f === 3) q = (a + b) >> 1; else if (f === 4) { const s = a + b - c, u = Math.abs(s - a), v = Math.abs(s - b), w = Math.abs(s - c); q = u <= v && u <= w ? a : v <= w ? b : c; } bild[y * Z + x] = roh[y * (Z + 1) + 1 + x] + q; } }
  const zahl = new Map(); for (let i = 0; i < bild.length; i += B) { const k = bild[i] << 16 | bild[i + 1] << 8 | bild[i + 2]; zahl.set(k, (zahl.get(k) || 0) + 1); }
  const farben = [], fern = (a, b) => Math.abs((a >> 16) - (b >> 16)) + Math.abs((a >> 8 & 255) - (b >> 8 & 255)) + Math.abs((a & 255) - (b & 255));
  for (const [k] of [...zahl].sort((a, b) => b[1] - a[1])) if (farben.length < 16 && farben.every(f => fern(f, k) > 40)) farben.push(k);
  const wo = new Map(), aus = Buffer.alloc((W / 2 + 1) * H); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const i = y * Z + x * B, k = bild[i] << 16 | bild[i + 1] << 8 | bild[i + 2]; let n = wo.get(k); if (n === undefined) { n = farben.reduce((m, f, j) => fern(f, k) < fern(farben[m], k) ? j : m, 0); wo.set(k, n); } aus[y * (W / 2 + 1) + 1 + (x >> 1)] |= x & 1 ? n : n << 4; }
  const kopf = Buffer.alloc(13); kopf.writeUInt32BE(W, 0); kopf.writeUInt32BE(H, 4); kopf[8] = 4; kopf[9] = 3;
  return Buffer.concat([png.subarray(0, 8), teil('IHDR', kopf), teil('PLTE', Buffer.from(farben.flatMap(f => [f >> 16, f >> 8 & 255, f & 255]))), teil('IDAT', zlib.deflateSync(aus, { level: 9 })), teil('IEND', Buffer.alloc(0))]);
}
(async () => {
  const bin = '/opt/pw-browsers/chromium'; let b; try { b = await chromium.launch(); } catch (e) { b = await chromium.launch(fs.existsSync(bin) ? { executablePath: bin } : { channel: 'chrome' }); }
  const c = await b.newContext({ viewport: { width: 1200, height: 630 } }), l = Object.entries(J.seiten); let n = 0;
  await c.route('**/*', r => { const u = decodeURIComponent(new URL(r.request().url()).pathname); if (u.startsWith('/-/')) return r.fulfill({ contentType: 'text/html; charset=utf-8', body: l[+u.slice(3)][1] }); const f = path.join(J.wurzel, path.normalize(u)); return fs.existsSync(f) ? r.fulfill({ contentType: ART[path.extname(f)] || 'application/octet-stream', body: fs.readFileSync(f) }) : r.abort(); });
  await Promise.all(Array.from({ length: Math.min(6, l.length) }, async () => { const g = await c.newPage(); while (n < l.length) { const i = n++, [name] = l[i]; try { await g.goto('http://bild.invalid/-/' + i, { waitUntil: 'load' }); await g.evaluate('document.fonts.ready'); const jpg = name.endsWith('.jpg'), x = await g.screenshot(jpg ? { type: 'jpeg', quality: 74 } : { type: 'png' }); fs.writeFileSync(path.join(J.aus, name), jpg ? x : klein(x)); } catch (e) { console.error(name + ' ' + String(e).split('\n')[0]); } } }));
  await b.close();
})().catch(e => { console.error(String(e).split('\n')[0]); process.exit(1); });
