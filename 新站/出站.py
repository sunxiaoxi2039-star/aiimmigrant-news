#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把当天的数据和配图装成整个网站，放进 新站/成品/。只写文件，不提交、不推送。先读同目录 说明.md。
    python3 新站/出站.py --包 文件夹        当天那一包：daten.json，还可以有 记账.json、fotos.json、bild/
    python3 新站/出站.py                    没有新的一包：照上一包重出，只把往期补上
    python3 新站/出站.py --设计 文件夹      换版面（书桌的 skript、stil、schrift、bilder、bild）
    python3 新站/出站.py --撤下 编号        拿掉一条新闻自己的网页，以后也不再出
没配到图、少一种译文、当天没有新消息，都照样出，只在最后提醒一句。画分享图要 Node 和 Playwright，没有就沿用旧的，同样不拦。
"""
import argparse, copy, hashlib, html, json, os, pathlib, re, shutil, subprocess, sys

HIER = pathlib.Path(__file__).resolve().parent
REPO = HIER.parent
AUS, TAG = HIER / "成品", HIER / "当天"
SITE = "https://news.aiimmigrant.de"
UEBER = {"de": "/about.html", "zh": "/zh/about.html", "en": "/en/about.html"}
SPR = ("de", "zh", "en")                                          # 德语在根目录
ORT = {"de": "/", "zh": "/zh/", "en": "/en/"}
HL = {"de": "de", "zh": "zh-CN", "en": "en"}
OGL = {"de": "de_DE", "zh": "zh_CN", "en": "en_GB"}
RSS = {"de": "/feed-de.xml", "zh": "/feed-zh.xml", "en": "/feed-en.xml"}
NEUES = {"de": "/updates/", "zh": "/updates/zh/", "en": "/updates/en/"}
# 部署时放行什么，和 引擎/发布链.py 的 NEW_FILES、NEW_DIRS，pages-deploy.yml 的 NEU 一段说的是同一件事
ENDUNGEN = {"daten/": (".js", ".json"), "haus/": (".js", ".css", ".woff2", ".avif", ".svg", ".jpg", ".png", ".json"),
            "n/": (".html",), "zh/": (".html",), "en/": (".html",), "teilen/": (".png", ".jpg"), "kalender/": (".ics",),
            "tag/": (".html", ".json"), "woche/": (".html",), "monat/": (".html",), "thema/": (".html", ".json"), "ereignis/": (".html", ".json"), "preise/": (".html",), "gratis/": (".html",)}
MEHR = ("tag", "woche", "monat", "thema", "ereignis", "preise", "gratis", "teilen", "kalender", "zh", "en")      # 翻期、事件、省钱、日历：包里 mehr/ 下面的
ORDNER = ("skript", "stil", "schrift", "bilder", "bild")
SKRIPTE = ("skript/bilder.js", "skript/worte.js", "skript/stift.js", "skript/suche.js", "skript/umzug.js", "skript/haus.js")
WARN = []
EIGEN = SKRIPTE + ("stil/haus.css", "stil/schrift.css", "stil/foto.css")
e = lambda x: html.escape(str(x or ""), quote=True)


class Stop(Exception):
    pass


def lies(p, sonst=None):
    p = pathlib.Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else sonst


def kurz(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode("utf-8")).hexdigest()[:10]


def norm(u):
    """和 suche.js 的 norm 同一个意思：同一篇报道只有一个写法。"""
    voll = str(u or "")
    u = re.sub(r"^https?://(www\.)?", "", voll).split("#")[0]
    if not re.search(r"mp\.weixin|ycombinator", voll):
        u = u.split("?")[0]
    return u.rstrip("/")


class Bau:
    """先全放在手里，都齐了才落盘；中途出错，仓里还是上一版。"""
    def __init__(self):
        self.neu = {}

    def __setitem__(self, name, inhalt):
        self.neu[name] = inhalt.encode("utf-8") if isinstance(inhalt, str) else inhalt

    def sichern(self, veraltet):
        n = 0
        for name, b in self.neu.items():
            p = AUS / name
            if p.is_file() and p.read_bytes() == b:
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b)
            n += 1
        for p in veraltet:
            if p.exists():
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        return n


# ---------- 数据 ----------
def meldungen(D):
    """这一包里所有写好的新闻，页面上的顺序。每小时并进来、只有原文标题的不算。"""
    h, da, l = D["heute"], set(), []
    for m in [h["aufmacher"], *h.get("wichtig", []), *h.get("zeitleiste", []), *D["europa"].get("meldungen", []), *(x["meldung"] for x in D["hitze"].get("top10", []))]:
        if m and m["id"] not in da and not m.get("nur_original"):
            da.add(m["id"])
            l.append(m)
    return l


def alle_dicts(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from alle_dicts(v)
    elif isinstance(o, list):
        for v in o:
            yield from alle_dicts(v)


def lies_text(p):
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def flicken(D, bilder):
    """缺图、缺译文：补到页面不出错，记一句提醒，不拦。"""
    fehlt, sprache = set(), set()
    for m in alle_dicts(D):
        if not (isinstance(m.get("titel"), dict) and "url" in m and "id" in m):
            continue
        f = m.get("foto")
        if f and ((f.get("图") or {}).get("文件") or "").removeprefix("bild/") not in bilder:
            m["foto"] = None
            fehlt.add(m["id"])
        t = m["titel"]
        leer = [s for s in SPR if not (t.get(s) or "").strip()]
        if leer:
            sonst = next((t[s] for s in ("en", "de", "zh") if (t.get(s) or "").strip()), m.get("originaltitel") or m["url"])
            t.update({s: sonst for s in leer})
            m["unuebersetzt"] = {**(m.get("unuebersetzt") or {}), **{s: True for s in leer}}
            sprache.add(m["id"])
        for k in ("satz", "warum", "kurz", "motiv"):
            if isinstance(m.get(k), dict) or k in ("satz", "warum"):
                m[k] = {s: (m.get(k) or {}).get(s) or "" for s in SPR}
    if fehlt:
        WARN.append(f"{len(fehlt)} 条的照片文件不在包里，先用标题卡：{'、'.join(sorted(fehlt)[:5])}")
    if sprache:
        WARN.append(f"{len(sprache)} 条少了译文，标题先用另一种语言的：{'、'.join(sorted(sprache)[:5])}")


def brauchbar(D):
    try:
        return bool(D["heute"]["aufmacher"]["id"] and D["jetzt"]["zeit_utc"] and D["ui"] and D["europa"] and D["hitze"])
    except (KeyError, TypeError):
        return False


def schlank(m):
    """存下来以后重出用的那份：去掉隔天就变的「几分钟前」。"""
    m = copy.deepcopy(m)
    for d in alle_dicts(m):
        for k in ("vor", "minuten_her"):
            d.pop(k, None)
    return m


def archiv(fotos):
    """往期，一条一条。照片按原文网址对上。"""
    a = lies(REPO / "api/v1/archive.json", {"days": []})
    bild = {norm(f["url"]): f["foto"] for f in fotos}
    return [{**i, "tag": d["date"], "_foto": bild.get(norm(i.get("url")))} for d in a["days"] for i in d["items"]]


def aus_archiv(D, arch, vertrag):
    """同一篇报道在往期接口里的编号（老站「读过」认它），和没写引句的那条能用的一句原话。"""
    nach = {norm(i.get("url")): i for i in vertrag}
    nach.update({norm(i.get("url")): i for i in arch})
    for m in alle_dicts(D):
        i = isinstance(m.get("titel"), dict) and "url" in m and "id" in m and not m.get("archiv") and nach.get(norm(m["url"]))
        if i:
            m["alt_id"] = i["id"]
            if not m.get("zitat") and i.get("quote_en"):
                m["zitat"] = {"text": i["quote_en"], "sprache": "zh" if re.search(r"[\u4e00-\u9fff]", i["quote_en"]) else m.get("sprache") or "en", "uebersetzung": None, "quelle": m.get("quelle") or "", "url": m["url"]}


def alles(vertrag, da):
    """抓到了、没入选的：只留标题、来源、日期、网址，给搜索用。老首页的「全部」就是它们。"""
    r = []
    for i in vertrag:
        if norm(i["url"]) in da or not re.match(r"https?://", i["url"]):
            continue
        z = {"i": i["id"], "d": (i.get("published_utc") or i.get("first_seen_utc") or "")[:10], "r": [i["category"]] if i.get("category") else [], "s": i.get("source_name") or "", "u": i["url"]}
        z |= {s: i["title_" + s] for s in SPR if i.get("title_" + s)}
        src = re.sub(r"^\[([^\]]*)\]\s*", "", i.get("title_src") or "")
        if any(s not in z for s in SPR) and src:
            z["o"] = src
        if z["d"]:
            r.append(z)
    return "[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in r) + "\n]\n"


# ---------- 印页 ----------
def optionen(s):
    return {"vorrat": False, "zitate": False, "archiv": [["/daten/suche.json"], ["/api/v1/search.json"], ["/api/v1/archive.json"]], "voll": ["/api/v1/archive.json"], "fotos": "/haus/fotos.json",
            "heim": "/", "alles": "/daten/alles.json", "basis": SITE + ORT[s], "wurzel": "/haus/", "seite": ORT[s] + "n/{id}/", "sprachen": ORT,
            "links": {"impressum": UEBER[s] + "#impressum", "datenschutz": UEBER[s] + "#datenschutz", 
                      "schnittstelle": "/agents/", "quellen": "/agents/", "rss": RSS[s], "neues": NEUES[s]}}


WEGE = [("tag/", {"zh": "往期", "de": "Archiv", "en": "Archive"}), ("thema/", {"zh": "主题", "de": "Themen", "en": "Topics"}), ("ereignis/", {"zh": "事件", "de": "Dossiers", "en": "Stories"}), ("preise/", {"zh": "省钱", "de": "Sparen", "en": "Save"})]
FADEN = {"zh": "这件事的来龙去脉", "de": "Zum ganzen Verlauf", "en": "The full story so far"}


def mehr_holen(paket):
    """翻期那几块进包里的 mehr/。样式、脚本、画归到 /haus/，网址都从根算起。返回 ({文件: 内容}, 网址表)；没有就是空的，成品里留着上一版。"""
    q = paket / "mehr" if paket else None
    if not q or not (q / "tag").is_dir():
        if paket:
            WARN.append("这一包里没有翻期、事件、省钱那几块，网站上留着上一版")
        return {}, None
    aus = {}
    for p in sorted(q.rglob("*")):
        if not p.is_file():
            continue
        n = p.relative_to(q).as_posix()
        if n in EIGEN:                                                     # 首页自己的文件只认首页那一份
            continue
        if n.startswith(("skript/", "stil/")):
            aus["haus/" + n] = p.read_bytes()
        elif n.split("/")[0] in MEHR:
            b = p.read_bytes()
            if n.endswith(".html"):
                t, s = b.decode("utf-8"), n[:2] if n[:3] in ("zh/", "en/") else "de"
                t = re.sub(r'(["\'(,\s])(?:\.\./)+(skript|stil|schrift|bilder|bild)/', r"\1/haus/\2/", t)
                t = re.sub(r'(["\'])(?:\.\./)+\?sprache=(\w\w)', lambda m: m[1] + ORT[m[2]], t)
                t = re.sub(r'(["\'])(?:\.\./)+', r"\1/", t)
                t = t.replace(f'href="{SITE}/about.html', f'href="{UEBER[s]}').replace(f'href="{SITE}/feed.xml"', f'href="{RSS[s]}"').replace(f'href="{SITE}/api/v1/sources.json"', 'href="/agents/"').replace(f'href="{SITE}/agents/"', 'href="/agents/"')
                b = t.encode("utf-8")
            aus[n] = b
    karten = [u for f in sorted(q.glob("karte-*.xml")) for u in re.findall(r"<url>.*?</url>", f.read_text(encoding="utf-8"), re.S)]
    return aus, karten


def vordruck(jobs):
    """三种语言一起印，各开一个 Node。"""
    ps = [subprocess.Popen(["node", str(HIER / "vordruck.js")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in jobs]
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(len(jobs)) as pool:
        r = list(pool.map(lambda pj: pj[0].communicate(json.dumps(pj[1], ensure_ascii=False).encode()), zip(ps, jobs)))
    for p, (aus, err) in zip(ps, r):
        if p.returncode:
            raise Stop("页面没印出来：" + err.decode("utf-8", "replace")[-700:])
    return [json.loads(aus) for aus, _ in r]


BOOT = """(function(d){function L(k){try{return JSON.parse(localStorage.getItem('tisch.'+k))}catch(e){return null}}function A(k){try{return localStorage.getItem(k)}catch(e){return null}}
var q=new URLSearchParams(location.search),h=location.hash,S='%s',alt=A('kin-theme'),m=q.get('modus')||(alt==='dark'?'nacht':alt==='light'?'tag':L('modus')||(matchMedia('(prefers-color-scheme: dark)').matches?'nacht':'tag'));
d.dataset.modus=m==='nacht'?'nacht':'tag';d.classList.add('js');if(m==='nacht')document.querySelector('meta[name=theme-color]').content='#14313a';%s})(document.documentElement)"""
# 只有三个首页要的：老链接 ?lang=、#marketing；第一次来，按存过的、浏览器的语言转一次，搜索引擎不转
UMWEG = """
var Z=%s,w=q.get('lang')||q.get('sprache'),fest=Z[w],bot=/bot|crawl|google-|inspection|spider|slurp|preview|externalhit|lighthouse/i.test(navigator.userAgent);
if(!Z[w]&&location.pathname==='/'&&!bot){w=A('lang')||L('sprache');if(!Z[w])w=(navigator.languages||[navigator.language||'']).map(function(x){return x.slice(0,2).toLowerCase()}).filter(function(x){return Z[x]})[0]||'de'}
if(fest)try{localStorage.setItem('lang',w);localStorage.setItem('tisch.sprache',JSON.stringify(w))}catch(e){}
if(h==='#marketing')return location.replace('/archive/?lang='+(Z[w]?w:S)+h);
var E={'#timeline':'#suche','#cats':'#heute/nach-thema','#heat':'#hitze','#multi':'#hitze','#wie':'#heute/wie','#front':'','#foot':'#heute/wie'};if(h in E){h=E[h];history.replaceState(null,'',location.pathname+location.search+h)}
if(Z[w]&&w!==S)return location.replace(Z[w]+h);if(q.get('lang'))history.replaceState(null,'',location.pathname+h);
if(h&&h!=='#heute')d.classList.add('gleich');setTimeout(function(){d.classList.remove('gleich')},4000);""" % json.dumps(ORT)


def kopfzeilen(s, titel, text, pfad, *, bild, andere, art="website", boot="", mehr="", v="", vorab=()):
    """<head>。andere：三种语言各自的网址。"""
    u = SITE + pfad
    x = [f'<!doctype html>\n<html lang="{HL[s]}" data-modus="tag" data-s="{s}">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">',
         f"<title>{e(titel)}</title>", f'<meta name="description" content="{e(text)}">', '<meta name="color-scheme" content="light dark">\n<meta name="theme-color" content="#e4ebeb">',
         "<script>" + BOOT % (s, boot) + "</script>", f'<link rel="canonical" href="{e(u)}">']
    x += [f'<link rel="alternate" hreflang="{HL[a]}" href="{e(SITE + andere[a])}">' for a in andere]
    if andere:
        x.append(f'<link rel="alternate" hreflang="x-default" href="{e(SITE + andere["de"])}">')
    og = {"og:type": art, "og:site_name": NAME[s], "og:title": titel, "og:description": text, "og:url": u, "og:locale": OGL[s], "og:image": SITE + bild[0], "og:image:type": bild[1], "og:image:width": "1200", "og:image:height": "630", "og:image:alt": titel}
    x += [f'<meta property="{k}" content="{e(w)}">' for k, w in og.items()] + ['<meta name="twitter:card" content="summary_large_image">', mehr]
    x += [f'<link rel="preload" as="font" type="font/woff2" crossorigin href="/haus/schrift/{f}.woff2">' for f in vorab]
    x += [f'<link rel="stylesheet" href="/haus/stil/{f}.css?v={v}">' for f in STILE]
    x += [f'<link rel="alternate" type="application/rss+xml" hreflang="{HL[a]}" title="{e(NAME[a])}" href="{RSS[a]}">' for a in SPR]
    x += ['<link rel="alternate" type="application/json" title="API v1" href="/api/v1/latest.json">', '<link rel="manifest" href="/manifest.webmanifest">\n<link rel="icon" href="/haus/bilder/zeichen.svg" type="image/svg+xml">\n<link rel="icon" type="image/png" sizes="192x192" href="/icons/icon-192.png">\n<link rel="apple-touch-icon" href="/icons/icon-192.png">',
          f'<meta name="mobile-web-app-capable" content="yes">\n<meta name="apple-mobile-web-app-capable" content="yes">\n<meta name="apple-mobile-web-app-title" content="{e(NAME[s])}">\n</head>']
    return "\n".join(z for z in x if z) + "\n"


NAME, GEZAEHLT = {}, []
SPIEL = []                                                       # 好玩的几样和去别处的路：有哪几个脚本，挂在 haus.js 前面
STILE = ["schrift", "haus", "foto"]
haus_da = lambda n: (AUS / "haus" / n).is_file()


def verlinken(t, s, sprachen):
    """外壳里的 #europa 这类链接，从别的页面点要先回首页；语言按钮换到同一条新闻的那种语言。"""
    t = re.sub(r'href="#(?!inhalt")', f'href="{ORT[s]}#', t)
    return re.sub(r'href="[^"]*" data-sprach="(\w+)"', lambda m: f'href="{sprachen[m[1]]}" data-sprach="{m[1]}"', t).replace(' aria-current="page"', "")


def ld(o):
    return '<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>"


ZURUECK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12H5M11.5 5.5 5 12l6.5 6.5"/></svg>'
TEIL = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V4M7.5 8 12 3.5 16.5 8M5 12.5V20h14v-7.5"/></svg>'


def artikel(s, id, x, druck, bild, U, v, haupt="", faden=""):
    """一条新闻自己的网页。haupt：同一篇报道已经有自己写的那一页时，告诉搜索引擎认那一页。"""
    m, pfade = x["m"], {a: f"{ORT[a]}n/{id}/" for a in SPR}
    titel, text = m["titel"][s], (m.get("satz") or {}).get(s) or (m.get("warum") or {}).get(s) or U["seite"]["beschreibung"][s]
    quelle = m.get("quelle") or ""
    news = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": titel[:110], "description": text, "datePublished": m["zeit_utc"], "inLanguage": HL[s], "url": SITE + pfade[s], "mainEntityOfPage": SITE + pfade[s],
            "image": [SITE + bild[0]], "author": {"@type": "Organization", "name": NAME[s], "url": SITE + ORT[s]}, "publisher": {"@type": "Organization", "name": NAME[s], "url": SITE, "logo": {"@type": "ImageObject", "url": SITE + "/icons/icon-512.png"}},
            "isBasedOn": {"@type": "CreativeWork", "url": m["url"], "name": m.get("originaltitel") or titel, "publisher": quelle}}
    k = kopfzeilen(s, f"{titel} · {NAME[s]}", text, pfade[s], bild=bild, andere=pfade, art="article", v=v, vorab=("besley",),
                   mehr=f'<meta property="article:published_time" content="{e(m["zeit_utc"])}">\n' + ld(news))
    if haupt:
        k = k.replace(f'<link rel="canonical" href="{SITE}{pfade[s]}">', f'<link rel="canonical" href="{SITE}{ORT[s]}n/{haupt}/">')
    inhalt = re.sub(r'<h2 id="blatt-titel" tabindex="-1" class="titel">(.*?)</h2>', r'<h1 id="blatt-titel" class="titel">\1</h1>', x["html"], count=1, flags=re.S)
    if faden:
        z = f'<p class="zum-faden"><a class="still" href="{ORT[s]}ereignis/{faden}/">{FADEN[s]}</a></p>'
        i = next((inhalt.index(k) for k in ('<p class="quelle1">', '<p class="klein">') if k in inhalt), len(inhalt))
        inhalt = inhalt[:i] + z + inhalt[i:]
    leiste = f'<div class="zu-leiste"><a class="zu" href="{ORT[s]}" data-tu="zurueck">{ZURUECK}<span>{e(U["kopf"]["zurueck"][s])}</span></a><button type="button" class="teilen" data-tu="teilen">{TEIL}<span>{e(U["meldung"]["teilen"][s])}</span></button></div>'
    daten = json.dumps({"m": schlank(m), "ki": x["anki"], "url": SITE + pfade[s]}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (k + '<body>\n<div id="licht" aria-hidden="true"></div>\n<div id="haus">' + verlinken(druck["kopf"], s, pfade) + f'<main id="inhalt" tabindex="-1" class="seite artikel">{leiste}{inhalt}</main>' + verlinken(druck["fuss"], s, pfade)
            + f'<div class="meldung" role="status" aria-live="polite"></div></div>\n<script type="application/json" id="meldung">{daten}</script>\n<script src="/daten/seite-{s}.js?v={v}"></script>\n<script src="/haus/seite.js?v={v}"></script>\n</body>\n</html>\n')


def startseite(D, s, druck, bild, v, vd):
    U = D["ui"]
    stand = f'{D["jetzt"]["zeit_utc"]} {vd}'
    k = kopfzeilen(s, f'{NAME[s]} · {U["seite"]["motto"][s]}', U["seite"]["beschreibung"][s], ORT[s], bild=bild, andere=ORT, boot=UMWEG, v=v, vorab=("besley", "titel-song") if s == "zh" else ("besley",),
                   mehr=f'<meta name="stand" content="{e(stand)}">\n' + ld({"@context": "https://schema.org", "@type": "WebSite", "name": NAME[s], "url": SITE + ORT[s], "inLanguage": HL[s], "description": U["seite"]["beschreibung"][s]}))
    skripte = [f"/daten/daten.js?v={vd}", f"/haus/review.js?v={v}"] + [f"/haus/{x}?v={v}" for x in SKRIPTE[:-1]] + [f"/haus/skript/{x}.js?v={v}" for x in SPIEL] + [f"/haus/{SKRIPTE[-1]}?v={v}"]
    o = json.dumps(optionen(s), ensure_ascii=False, separators=(",", ":"))
    return (k + f'<body>\n<div id="licht" aria-hidden="true"></div>\n<div id="haus">{druck["start"]}</div>\n<script>window.OPTIONEN={o}</script>\n' + "\n".join(f'<script src="{x}"></script>' for x in skripte) + "\n</body>\n</html>\n")


def eigene_zuerst(kern, s):
    """关于页一页里写着三种语言：一段不删，读者自己那种语言排在每一节的最前面。没标语言的是中文。"""
    kern = re.sub(r"</?section[^>]*>", "", kern)
    bl = [m[0] for m in re.finditer(r"<(h1|h2|p|ul|ol)\b[^>]*>.*?</\1>", kern, re.S)]
    rest = re.sub(r"\s+", "", re.sub(r"<(h1|h2|p|ul|ol)\b[^>]*>.*?</\1>", "", kern, flags=re.S))
    if rest:
        raise Stop("关于页里有认不出的一块，没敢动：" + rest[:80])
    spr = lambda b: next((x for x in ("de", "en") if re.match(rf'<\w+[^>]*\blang="{x}"', b)), "zh")
    abs_ = []
    for b in bl:
        if b.startswith("<h2") or not abs_:
            abs_.append([b])
        else:
            abs_[-1].append(b)
    wer = [a for a in abs_ if a[0].startswith("<h2") and re.search(r">(Für wen|给谁看|Who this is for)<", a[0])]
    andere = [a for a in abs_ if a not in wer]
    wer.sort(key=lambda a: spr(a[0]) != s)
    aus = wer + [a[:1] + sorted(a[1:], key=lambda b: spr(b) != s) for a in andere]
    kenn = '<a id="fuer-wen"></a>'
    return kenn + "\n".join(b if 'lang="' in b[:40] else re.sub(r"^<(\w+)", r'<\1 lang="zh-CN"', b) for a in aus for b in a)


def alte_seite(name, s, druck, v):
    """about.html、404.html：老页面的字一个不少，换上新外壳。"""
    alt = (REPO / name).read_text(encoding="utf-8")
    kopf, rest = alt.split("</head>", 1)
    kern = re.search(r"<main[^>]*>(.*?)</main>", rest, re.S)[1].replace('href="index.html"', 'href="/"').replace('href="about.html"', 'href="/about.html"').replace('href="agents/"', 'href="/agents/"')
    kern = re.sub(r' style="[^"]*"', "", kern)
    stueck = TAG / "einbau" / (s + ".html")
    if name == "about.html":
        film = re.sub(r"(?<![\w/])bilder/", "/haus/bilder/", stueck.read_text(encoding="utf-8")).replace("{{gelesen}}", str(GEZAEHLT[0])).replace("{{behalten}}", str(GEZAEHLT[1])) if stueck.is_file() and GEZAEHLT else ""
        kern = f'<h1>{dict(de="Über uns", zh="关于本站", en="About this site")[s]}</h1>' + film + eigene_zuerst(kern, s)
    kopf = re.sub(r"<link rel=\"stylesheet\"[^>]*>|<script>\(function\(\)\{var r=document.*?</script>|<meta name=\"theme-color\"[^>]*>|<!doctype html>\s*<html[^>]*>", "", kopf, flags=re.S)
    stile = "\n".join(f'<link rel="stylesheet" href="/haus/stil/{f}.css?v={v}">' for f in ("schrift", "haus", "foto")) + f'\n<link rel="stylesheet" href="/haus/seite.css?v={v}">' + (f'\n<link rel="stylesheet" href="/haus/stil/film.css?v={v}">' if name == "about.html" and (haus_da("stil/film.css")) else "")
    fang, wohin = "", UEBER if name == "about.html" else ORT
    if name == "404.html":                                           # 新闻页还没出、或者往期里才有：回首页，让书桌自己去找
        fang = """<script>(function(){var m=/^\\/(?:(zh|en)\\/)?n\\/([\\w-]+)\\/?(?:index\\.html)?$/.exec(location.pathname);if(m)location.replace((m[1]?'/'+m[1]:'')+'/#n-'+m[2])})()</script>\n"""
        kopf = kopf.replace("<head>", '<head>\n<base href="/">', 1) if "<base" not in kopf else kopf
    return ('<!doctype html>\n<html lang="' + HL[s] + f'" data-modus="tag" data-s="{s}">' + kopf + '<meta name="color-scheme" content="light dark">\n<meta name="theme-color" content="#e4ebeb">\n' + fang + "<script>" + BOOT % (s, "") + f"</script>\n{stile}\n</head>\n"
            f'<body>\n<div id="licht" aria-hidden="true"></div>\n<div id="haus">{verlinken(druck["kopf"], s, wohin)}<main id="inhalt" tabindex="-1" class="seite prosa">{kern}</main>{verlinken(druck["fuss"], s, wohin)}<div class="meldung" role="status" aria-live="polite"></div></div>\n'
            + (f'<script>window.OPTIONEN={{wurzel:"/haus/",heim:"/"}}</script>\n<script src="/haus/skript/film.js?v={v}"></script>\n' if name == "about.html" and haus_da("skript/film.js") else "") + f'<script src="/daten/seite-{s}.js?v={v}"></script>\n<script src="/haus/seite.js?v={v}"></script>\n</body>\n</html>\n')


def wege(t, s):
    """页脚里「往期」那一个链接，换成往期、主题、事件、省钱四个。首页开着脚本时 wege.js 做的是同一件事。"""
    vier = "".join(f'<a class="weg" href="{ORT[s]}{p}">{w[s]}</a>' for p, w in WEGE)
    alt = re.escape(SITE + "/archive/")
    t = re.sub(rf'<a href="{alt}">[^<]*</a>(?=(?:<a [^>]*>[^<]*</a>)*</p>)', lambda m: vier, t)
    return re.sub(rf'href="{alt}"', f'href="{ORT[s]}tag/"', t)


def sitemap(stand, eigene, alte, karten=()):
    alt = (REPO / "sitemap.xml").read_text(encoding="utf-8")
    rest = [x for x in re.findall(r"<url>.*?</url>", alt, re.S) if not re.search(r"<loc>" + re.escape(SITE) + r"/(\?lang=\w+)?</loc>", x)]
    def drei(pfad, tag):
        a = "".join(f'<xhtml:link rel="alternate" hreflang="{HL[s]}" href="{SITE}{ORT[s]}{pfad}"/>' for s in SPR) + f'<xhtml:link rel="alternate" hreflang="x-default" href="{SITE}/{pfad}"/>'
        return [f"<url><loc>{SITE}{ORT[s]}{pfad}</loc><lastmod>{tag}</lastmod>{a}</url>" for s in SPR]
    neu = drei("", stand) + [z for i, t in eigene + alte for z in drei(f"n/{i}/", t)]
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join([*neu, *karten, *rest]) + "\n</urlset>\n"


# ---------- 分享图 ----------
FARBEN = ("#c8452f", "#2f6f9f", "#e0a526", "#3f8558", "#d9772b", "#2c4650")
FORMEN = ('<circle cx="20" cy="20" r="17"/>', '<path d="M20 3 38 36H2z"/>', '<rect x="4" y="4" width="32" height="32" rx="3"/>', '<path d="M3 36V21a17 17 0 0 1 34 0v15H27V22a7 7 0 0 0-14 0v14z"/>', '<path d="M3 30a17 17 0 0 1 34 0z"/>', '<rect x="2" y="12" width="36" height="16" rx="8"/>')


def karte(titel, unten, s, thema_nr):
    """没有照片的：大字标题，旁边几块积木。只用六种实色，压出来很小。"""
    lang = sum(1 if c > "\u2e80" else .52 for c in titel)
    gr = 74 if lang < 26 else 62 if lang < 40 else 52 if lang < 58 else 44
    f = [FARBEN[(thema_nr + i) % 6] for i in range(4)]
    stein = lambda n, x, y, k: f'<g fill="{f[n]}" transform="translate({x} {y}) scale({k})">{FORMEN[(thema_nr + n) % 6]}</g>'
    return (f'<!doctype html><html lang="{HL[s]}"><meta charset="utf-8"><link rel="stylesheet" href="/stil/schrift.css"><style>*{{margin:0;box-sizing:border-box}}body{{width:1200px;height:630px;background:#e4ebeb;color:#17262d;position:relative;overflow:hidden;font-family:"Schibsted Grotesk","Text Hei",sans-serif}}'
            f'h1{{position:absolute;left:72px;top:64px;width:790px;font:700 {gr}px/1.2 Besley,"Titel Song",serif;text-wrap:balance;overflow-wrap:break-word}}p{{position:absolute;left:72px;bottom:54px;font-size:30px;font-weight:600;width:800px}}p b{{color:{f[0]}}}svg{{position:absolute;right:40px;bottom:0;width:290px;height:600px}}</style>'
            f'<h1>{e(titel)}</h1><p><b>{e(NAME[s])}</b> · {e(unten)}</p><svg viewBox="0 0 145 300">{stein(0, 15, 187, 3)}{stein(1, 48, 112, 2.05)}{stein(2, 4, 44, 1.8)}{stein(3, 84, 20, 1.45)}</svg>')


def fotokarte(foto):
    f = foto["图"]
    zeile = foto["出处小字"].get("en") or ""
    return (f'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/stil/schrift.css"><style>*{{margin:0}}body{{width:1200px;height:630px;overflow:hidden;position:relative;background:#e4ebeb}}img{{width:1200px;height:630px;object-fit:cover;object-position:50% 30%}}'
            f'p{{position:absolute;right:0;bottom:0;max-width:1100px;background:#17262dd9;color:#fff;font:500 18px/1.3 "Schibsted Grotesk","Text Hei",sans-serif;padding:7px 14px}}</style><img src="/{e(f["文件"])}"><p>{e(zeile)}</p>')


def teilbilder(auftraege, haus):
    """auftraege：{文件名: 画面}。内容没变的不重画。返回真有的那几张。"""
    buch = lies(TAG / "分享图.json", {})
    da = lambda n: (AUS / "haus/og" / n).is_file()
    offen = {n: h for n, h in auftraege.items() if not (da(n) and buch.get(n) == kurz(h))}
    neu = {}
    if offen:
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            (t / "auftrag.json").write_text(json.dumps({"wurzel": str(haus), "aus": str(t), "seiten": offen}, ensure_ascii=False), encoding="utf-8")
            wo = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip() if shutil.which("npm") else ""
            env = dict(os.environ, NODE_PATH=os.pathsep.join(x for x in (wo, os.environ.get("NODE_PATH")) if x))
            try:
                r = subprocess.run(["node", str(HIER / "分享图.js"), str(t / "auftrag.json")], capture_output=True, text=True, env=env, timeout=900)
                grund = r.stderr.strip().split("\n")[0][:160]
            except (OSError, subprocess.TimeoutExpired) as x:
                grund = str(x)[:160]
            neu = {n: (t / n).read_bytes() for n in offen if (t / n).is_file()}
            if len(neu) < len(offen):
                WARN.append(f"分享图有 {len(offen) - len(neu)} 张没画成，先用旧的或者整站那张：{grund}")
    buch = {n: kurz(h) if n in neu or n not in offen else buch.get(n, "") for n, h in auftraege.items() if n in neu or da(n)}
    return neu, buch


# ---------- 整站 ----------
def baue(o):
    paket = pathlib.Path(o.包) if o.包 else None
    haus = AUS / "haus"
    if o.设计:
        q = pathlib.Path(o.设计)
        if not (q / "skript/haus.js").is_file():
            raise Stop(f"{q} 不像一套版面：没有 skript/haus.js")
        for x in ORDNER:
            if x in ("schrift", "bilder"):                                   # skript、stil 里还有翻期、好玩那几块的，不清
                shutil.rmtree(haus / x, ignore_errors=True)
            if (q / x).is_dir():
                shutil.copytree(q / x, haus / x, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".*", "optionen.js"))
        shutil.copy(q / "review.js", haus / "review.js")
        (HIER / "用哪个设计.txt").write_text(q.name + "\n", encoding="utf-8")
    if not (haus / "skript/haus.js").is_file():
        raise Stop("还没有版面。先跑一次：python3 新站/出站.py --设计 书桌的文件夹")

    D = lies(paket / "daten.json") if paket else None
    if paket and not brauchbar(D):
        WARN.append(f"{paket} 里没有能用的 daten.json：首页留着上一版，往期照样补")
        D = paket = None
    neues_paket = D is not None
    D = D or lies(TAG / "daten.json")
    if not brauchbar(D):
        raise Stop("一次都没有装过数据。给一包：python3 新站/出站.py --包 文件夹")
    if paket and (paket / "bild").is_dir():
        shutil.copytree(paket / "bild", haus / "bild", dirs_exist_ok=True, ignore=shutil.ignore_patterns(".*"))
    fotos = lies(paket / "fotos.json") if paket else None
    fotos = fotos if fotos is not None else lies(haus / "fotos.json", [])
    bilder = {p.name for p in (haus / "bild").glob("*")} if (haus / "bild").is_dir() else set()
    mehr, karten = mehr_holen(paket)
    for n, b in mehr.items():
        if n.startswith("haus/"):                                          # 样式和脚本先到位，下面算记号、印页都要用
            (AUS / n).parent.mkdir(parents=True, exist_ok=True)
            (AUS / n).write_bytes(b)
    if paket and (paket / "mehr/einbau").is_dir():
        shutil.copytree(paket / "mehr/einbau", TAG / "einbau", dirs_exist_ok=True)
    SPIEL[:] = [x for x in re.findall(r"skript/(\w+)\.js", lies_text(TAG / "einbau/einbau-fuss.html")) + ["wege"] if haus_da(f"skript/{x}.js")]
    STILE[:] = ["schrift", "haus", "foto"] + [x for x in re.findall(r"stil/(\w+)\.css", lies_text(TAG / "einbau/einbau-kopf.html")) if haus_da(f"stil/{x}.css")]
    themen_id = {k: w for k, w in lies(TAG / "einbau/话题.json", {}).items() if isinstance(w, list)}
    g = D["heute"].get("gezaehlt") or {}
    GEZAEHLT[:] = [g["gelesen"], g["behalten"]] if g.get("gelesen") and g.get("behalten") else []
    arch0, vertrag = archiv([]), lies(REPO / "data/精选库.json", {"items": []})["items"]
    aus_archiv(D, arch0, vertrag)
    fotos = [f for f in fotos if f["foto"]["图"]["文件"].removeprefix("bild/") in bilder and f["foto"]["放心程度"] != "当引用用"]
    D["live"] = True
    flicken(D, bilder)
    U = D["ui"]
    NAME.update(U["seite"]["name"])

    weg = set(filter(None, (TAG / "撤下.txt").read_text(encoding="utf-8").split())) if (TAG / "撤下.txt").is_file() else set()
    heute = meldungen(D)
    if o.撤下:
        if any(m["id"] == o.撤下 for m in heute) and not neues_paket:
            raise Stop(f"{o.撤下} 还在今天的首页上。先从当天的数据里拿掉，再跑 出站.py --包 … --撤下 {o.撤下}")
        weg.add(o.撤下)
    im_weg = [m["id"] for m in heute if m["id"] in weg]
    if im_weg:
        raise Stop(f"这几条撤下过，当天的数据里又有：{'、'.join(im_weg)}。从数据里拿掉再来")

    # 有自己网页的：今天的，加上以前每天留下的
    danach = {a["id"]: b["id"] for a, b in zip(heute, heute[1:])}
    frueher = {p.parent.name: lies(p) for p in sorted((AUS / "n").glob("*/m.json"))} if (AUS / "n").is_dir() else {}
    eigene = {}
    for id, x in frueher.items():
        if id not in weg:
            eigene[id] = x
    for m in heute:
        eigene[m["id"]] = {"bild": m["id"] if m.get("foto") else "", "danach": danach.get(m["id"], ""), "m": schlank(m)}
    flicken([x["m"] for x in eigene.values()], bilder)
    bekannt = {t["id"] for t in D["themen"]}
    arch = [{**i, **({"themen": th} if (th := [x for x in themen_id.get(i["id"], []) if x in bekannt]) else {})} for i in archiv(fotos) if i.get("url")]
    aelter = [{**x["m"], "frueher": 1} for x in eigene.values()]

    v = kurz(b"".join(p.read_bytes() for x in ("skript", "stil") for p in sorted((haus / x).glob("*.*")))
             + (haus / "review.js").read_bytes() + (HIER / "外壳/seite.js").read_bytes() + (HIER / "外壳/seite.css").read_bytes())
    daten = "window.DATEN = " + json.dumps(D, ensure_ascii=False, separators=(",", ":")) + ";\n"
    vd = kurz(daten)
    skript = {n: (haus / ("" if n == "review.js" else "skript") / n).read_text(encoding="utf-8") for n in ("review.js", "bilder.js", "worte.js", "stift.js", "suche.js", "haus.js")}
    job = lambda s: {"sprache": s, "basis": SITE + ORT[s], "daten": D, "optionen": optionen(s), "skript": skript, "archiv": arch, "frueher": aelter, "danach": {i: x["danach"] for i, x in eigene.items() if x.get("danach")}, "welche": list(eigene), "start": 1}
    druck = dict(zip(SPR, vordruck([job(s) for s in SPR])))
    for s in SPR:
        druck[s]["fuss"], druck[s]["start"] = wege(druck[s]["fuss"], s), wege(druck[s]["start"], s)
    faden = lies(AUS / "ereignis/ereignisse.json", {})
    if "ereignis/ereignisse.json" in mehr:
        faden = json.loads(mehr["ereignis/ereignisse.json"])
    zum = lambda i: (faden.get("nach_meldung") or {}).get(i) or (faden.get("nach_id") or {}).get(i.removeprefix("a-"), "")
    seiten = {i: 1 for i in druck["de"]["seiten"] if i not in weg}

    # 新分享优先用照片。以前分享过的标题卡地址也保留，跟着本次标题更新。
    bisher = lies(TAG / "分享图.json", {})
    themen = [t["id"] for t in D["themen"]]
    auf, bild = {}, {}
    for i in seiten:
        for s in SPR:
            m = druck[s]["seiten"][i]["m"]
            f = m.get("foto")
            textbild = f"{i}-{s}.png"
            n = f"{i}.jpg" if f else textbild
            if f:
                auf[n] = fotokarte(f)
            if not f or textbild in bisher:
                tag = "" if not m["zeit_utc"] else m["zeit_utc"][8:10] + "." + m["zeit_utc"][5:7] + "."
                auf[textbild] = karte(m["titel"][s], f'{m.get("quelle") or ""}{" · " + tag if tag else ""}', s, themen.index(m["thema"]) if m.get("thema") in themen else 5)
            bild[i, s] = n
    neu, buch = teilbilder(auf, haus)
    ogs = lambda i, s: (f"/haus/og/{bild[i, s]}?v={buch[bild[i, s]]}", "image/jpeg" if bild[i, s].endswith("jpg") else "image/png") if bild[i, s] in buch else ("/og/home.png", "image/png")

    B = Bau()
    for n, b in neu.items():
        B["haus/og/" + n] = b
    for n, b in mehr.items():
        if not n.startswith("haus/"):
            B[n] = b
    kopfbild = D["heute"]["aufmacher"]["id"]
    for s in SPR:
        B[ORT[s][1:] + "index.html"] = startseite(D, s, druck[s], ("/og/home.png?v=" + kurz((REPO / "og/home.png").read_bytes()), "image/png"), v, vd)
        su = {k: U["meldung"][k][s] for k in ("merken", "gemerkt", "nicht_mehr_merken", "link_kopiert")}
        su |= {"kopiert": U["meins"]["kopiert"][s], "ging_nicht": U["meins"]["kopieren_ging_nicht"][s], "hell": U["kopf"]["zu_hell"][s], "dunkel": U["kopf"]["zu_dunkel"][s], "zu": U["kopf"]["schliessen"][s], "gross": U["foto"]["gross"][s], "ziehen": U["foto"]["ziehen"][s]}
        B[f"daten/seite-{s}.js"] = "window.SU = " + json.dumps(su, ensure_ascii=False) + ";\n"
    B["daten/daten.js"] = daten
    such = lies(REPO / "api/v1/search.json", {"items": []})
    for i in such["items"]:
        if themen_id.get(i["i"]):
            i["t"] = [x for x in themen_id[i["i"]] if x in bekannt]
    B["daten/suche.json"] = json.dumps(such, ensure_ascii=False, separators=(",", ":")) + "\n"
    B["daten/alles.json"] = alles(vertrag, {norm(i.get("url")) for i in arch0})
    B["haus/fotos.json"] = json.dumps(fotos, ensure_ascii=False, separators=(",", ":")) + "\n"
    for f in ("seite.js", "seite.css"):
        B["haus/" + f] = (HIER / "外壳" / f).read_bytes()
    per_url = {norm(x["m"]["url"]): i for i, x in eigene.items()}
    for i in seiten:
        for s in SPR:
            x = druck[s]["seiten"][i]
            haupt = "" if i in eigene else per_url.get(norm(x["m"]["url"]), "")
            B[f"{ORT[s][1:]}n/{i}/index.html"] = artikel(s, i, x, druck[s], ogs(i, s), U, v, haupt, zum(i))
    for i, x in eigene.items():
        B[f"n/{i}/m.json"] = json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n"
    B["404.html"] = alte_seite("404.html", "de", druck["de"], v)
    for s in SPR:
        B[UEBER[s][1:]] = alte_seite("about.html", s, druck[s], v)
    B["robots.txt"] = (REPO / "robots.txt").read_bytes()
    B["favicon.ico"] = favicon((REPO / "icons/icon-192.png").read_bytes())
    # 新增的新闻第一次按编辑顺序进来，重建时从目录读取。两次都按网址排，保留首页的编辑顺序。
    B["sitemap.xml"] = sitemap(D["jetzt"]["zeit_utc"], [(i, x["m"]["zeit_utc"]) for i, x in sorted(eigene.items())],
                               [(i, druck["de"]["seiten"][i]["m"]["zeit_utc"][:10]) for i in seiten if i not in eigene and norm(druck["de"]["seiten"][i]["m"]["url"]) not in per_url], karten if karten is not None else lies(TAG / "网址表.json", []))

    veraltet = [AUS / w / "n" / i for w in ("", "zh", "en") for i in weg]
    veraltet += [p for p in (AUS / "haus/og").glob("*") if p.name not in auf] if (AUS / "haus/og").is_dir() else []
    for w in ("", "zh", "en"):                                              # 往期里已经没有的 a- 页：老接口不删往期，只有编号变了才会这样
        veraltet += [p for p in (AUS / w / "n").glob("a-*") if p.name not in seiten]
    geaendert = B.sichern(veraltet)
    TAG.mkdir(exist_ok=True)
    (TAG / "daten.json").write_text(json.dumps(D, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if paket and (paket / "记账.json").is_file():
        shutil.copy(paket / "记账.json", TAG / "记账.json")
    (TAG / "分享图.json").write_text(json.dumps(buch, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    if karten is not None:
        (TAG / "网址表.json").write_text(json.dumps(karten, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    if weg:
        (TAG / "撤下.txt").write_text("\n".join(sorted(weg)) + "\n", encoding="utf-8")
    if not (HIER / "开关.txt").is_file():
        (HIER / "开关.txt").write_text("还没上\n# 第一行：还没上、新、旧。用 python3 新站/部署.py 开关 新 来改\n", encoding="utf-8")
    ohne = [i for i in (kopfbild, *(m["id"] for m in D["heute"].get("wichtig", []))) if not eigene[i]["bild"]]
    if ohne:
        WARN.append(f"头条和要闻里 {len(ohne)} 条没有照片，用大字标题卡：{'、'.join(ohne)}")
    print(f"整站出好了：今天 {D['heute'].get('anzahl')} 条（{D['jetzt']['datum']} {D['jetzt']['uhr']}），新闻页 {len(seiten)} 条 × 3 种语言，这次改了 {geaendert} 个文件，新画分享图 {len(neu)} 张。")
    for w in WARN:
        print("提醒：" + w)
    gross = sum(p.stat().st_size for p in AUS.rglob("*") if p.is_file()) / 1e6
    print(f"成品一共 {gross:.0f} MB。" + ("GitHub Pages 上限 1000 MB，快满了。" if gross > 850 else ""))


def favicon(png):
    """把 192 的 PNG 装进 .ico 的壳：有的浏览器和阅读器只认根目录这个名字。"""
    import struct
    return struct.pack("<HHHBBBBHHII", 0, 1, 1, 192, 192, 0, 0, 1, 32, len(png), 22) + png


def main():
    p = argparse.ArgumentParser(description="把当天的数据装成整个网站")
    for x, h in (("--包", "当天那一包在哪个文件夹"), ("--设计", "换版面"), ("--撤下", "拿掉哪一条"), ("--画", "旧参数，不用了：图跟着包里的 bild/ 走")):
        p.add_argument(x, help=h)
    try:
        baue(p.parse_args())
    except Stop as x:
        print(f"停：{x}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
