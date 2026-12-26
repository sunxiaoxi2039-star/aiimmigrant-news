#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""站点外围件：搜索用的往期索引、sitemap、分享图、多语言 RSS、给 AI 读的纯文字、Skill、桌面图标、更新日志。

build.py 每次构建都会调 outputs()，把这里的文件和当天的页面一起写出来。单独运行：
    python3 generator/extras.py           # 带上往期和信源两份旁文件，把整个站重新生成到仓里，再核对三处放行名单
    python3 generator/extras.py --check   # 只核对名单，不生成
纯标准库。只有画图（分享图、图标）要用到本机的 Chrome / Chromium；没有浏览器就沿用仓里上一张，不拦发布。
"""

import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from html import escape

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
SITE = "https://news.aiimmigrant.de"
LANGS = ("de", "en", "zh")
HTML_LANG = {"de": "de", "en": "en", "zh": "zh-CN"}


# ---------------------------------------------------------------------------
# 往期索引 api/v1/search.json：给首页搜索用，只有标题、日期、栏目、来源、网址
#   items[] 每条：i=id  d=日期（柏林日）  r=栏目键列表  s=来源  u=原文网址  de/en/zh=三语标题；
#   哪种语言没有译文就没有那个键，这时另给 o=原题。顺序同往期页：新的在前。
#   整份不超过 400 KB 就全在这一个文件里，parts 为空。超过以后，search.json 只留最近几个月，
#   更早的按月份放进 api/v1/search/01.json … 12.json（不分年份），parts 里写明哪几个文件有东西。
#   十二个文件名是固定的，平时也在，只是空的：放行名单因此不用每个月改。
# ---------------------------------------------------------------------------
SEARCH_MAX = 400 * 1000
SEARCH_PARTS = tuple("api/v1/search/%02d.json" % n for n in range(1, 13))
SEARCH_FIELDS = {"i": "id", "d": "日期 YYYY-MM-DD（柏林日）", "r": "栏目键列表", "s": "来源", "u": "原文网址",
                 "de": "德语标题", "en": "英语标题", "zh": "中文标题", "o": "原题（三语标题不全时才有）"}


def search_entry(b, day, e):
    t = e.get("title") or {}
    out = {"i": e.get("id") or e.get("url"), "d": day, "r": e.get("rubriken") or [],
           "s": (e.get("source") or {}).get("name") or "", "u": e.get("url")}
    out.update({x: b._named_title(t[x], t.get("src")) for x in LANGS if t.get(x)})
    if any(x not in out for x in LANGS) and t.get("src"):
        out["o"] = b._named_title(t["src"], t["src"])
    return out


def search_files(b, seed, archive, limit=SEARCH_MAX):
    def dump(items, **head):
        rows = ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in items)
        top = json.dumps(dict({"api_version": b.API_VERSION, "generated_at_utc": seed.get("generated_at_utc")}, **head), ensure_ascii=False)
        return top[:-1] + ', "items": [\n' + rows + "\n]}\n"

    def front(items, parts):
        return dump(items, tz=b.ARCHIVE_TZ, fields=SEARCH_FIELDS, count=len(items), total=len(every), parts=parts)

    size = lambda s: len(s.encode("utf-8"))
    every = [search_entry(b, d["date"], e) for d in archive["days"] for e in d["items"]]
    keep, older = every, []
    if size(front(every, [])) > limit:
        months = sorted({x["d"][:7] for x in every}, reverse=True)
        n = len(months) - 1                              # 整月整月地留；最近一个月无论多大都留在主文件里
        spare = 2000                                     # 给 parts 清单留的地方
        while n > 1 and size(front([x for x in every if x["d"][:7] >= months[n - 1]], [])) > limit - spare:
            n -= 1
        keep = [x for x in every if x["d"][:7] >= months[n - 1]]
        older = every[len(keep):]
    parts, out = [], {}
    for name in SEARCH_PARTS:
        its = [x for x in older if x["d"][5:7] == name[-7:-5]]
        out[name] = dump(its, count=len(its))
        if its:
            parts.append({"url": "/" + name, "count": len(its), "from": its[-1]["d"], "to": its[0]["d"]})
    out["api/v1/search.json"] = front(keep, parts)
    for name, body in out.items():
        if size(body) > limit:
            sys.stderr.write("[extras] 警告：%s 有 %d B，超过 %d B\n" % (name, size(body), limit))
    return out


# ---------------------------------------------------------------------------
# 首页头版挑哪几条：和 app.js 的 pickFront 同一套规则，分享图和纯文字答案用。改一边要改另一边
# ---------------------------------------------------------------------------
_CJK = re.compile(r"[\u3400-\u9fff]")
_STOP = set("the and for with from that this new its are has how into over about now".split())


def text_of(b, it, lang):
    """→ (标题, 一句话)。德、英两版不落到中文；中文版缺译时用原题。没有能显示的标题就返回 None。"""
    if lang == "zh":
        t = it.get("title_zh")
        title = b._clean_title(t) if t else b._named_title(it.get("title_src"), it.get("title_src"))
        return (title, (it.get("one_liner_zh") or "").strip()) if title else None
    two = ("de", "en") if lang == "de" else ("en", "de")
    for k in ["title_" + x for x in two] + ["title_src"]:
        if (it.get(k) or "").strip() and not _CJK.search(it[k]):
            one = next((it["one_liner_" + x] for x in two if it.get("one_liner_" + x)), "")
            return b._named_title(it[k], it.get("title_src")), "" if _CJK.search(one) else one.strip()
    return None


def _toks(b, it):
    s = " ".join(b._clean_title(it.get(k) or "").lower() for k in ("title_en", "title_zh", "title_src"))
    return {w for w in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", s) if len(w) >= 3 and w not in _STOP}


def _near(a, c):
    both = a & c
    return len(both) >= 4 and any(re.search(r"[0-9]", w) for w in both) and len(both) / min(len(a), len(c)) >= 0.6


def pick_front(b, items, lang, tops=5):
    """→ [头条, 要闻…]，都是契约里的原条目；没有精选就是空的。"""
    when = lambda it: (b._item_time(it).timestamp() if b._item_time(it) else 0)
    pool = [it for it in items if it.get("selected") and text_of(b, it, lang)]
    pool.sort(key=when, reverse=True)
    pool.sort(key=lambda it: (bool(it.get("major_event")), float(it.get("heat") or 0)), reverse=True)
    paper = lambda it: bool(re.match(r"https?://([^/]+\.)?arxiv\.org(/|$)", it["url"], re.I))
    lead = next((it for it in pool if not paper(it) and text_of(b, it, lang)[1]), pool[0] if pool else None)
    if lead is None:
        return []
    out, seen, papers = [lead], {lead.get("event_id")} - {None, ""}, int(paper(lead))
    for it in pool:
        if len(out) > tops:
            break
        if it is lead or it.get("event_id") in seen or (paper(it) and papers):
            continue
        if any(_near(_toks(b, it), _toks(b, x)) for x in out):
            continue
        papers += paper(it)
        if it.get("event_id"):
            seen.add(it["event_id"])
        out.append(it)
    return out


# ---------------------------------------------------------------------------
# 图：排一张小网页，用本机浏览器截成 PNG
#   图里藏一行签名（画的是什么、用哪版样子）。内容没变就沿用仓里那张，不重画；
#   没有浏览器、画坏了、尺寸不对，也沿用仓里那张，并在日志里说一声。
# ---------------------------------------------------------------------------
_BROWSERS = ("chromium", "google-chrome", "google-chrome-stable", "chrome", "/opt/pw-browsers/chromium",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def browser():
    import os
    for x in (os.environ.get("AI_NEWS_BROWSER"),) + _BROWSERS:
        hit = x and shutil.which(x)
        if hit:
            return hit
    return None


def _chunk(kind, data):
    import struct
    import zlib
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def signature(png):
    m = re.search(rb"tEXtSig\x00([0-9a-f]{16})", png[:200])
    return m.group(1).decode() if m else ""


def shot(html, w, h, sig):
    """网页 → 带签名的 PNG；画不成返回 None。"""
    exe = browser()
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        page, png = pathlib.Path(tmp, "p.html"), pathlib.Path(tmp, "p.png")
        page.write_text(html, encoding="utf-8")
        try:
            subprocess.run([exe, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                            "--user-data-dir=" + str(pathlib.Path(tmp, "u")), "--window-size=%d,%d" % (w, h),
                            "--screenshot=" + str(png), page.as_uri()], capture_output=True, timeout=40)
            data = png.read_bytes()
        except (OSError, subprocess.SubprocessError):
            return None
    if data[:8] != b"\x89PNG\r\n\x1a\n" or (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")) != (w, h):
        return None
    return data[:33] + _chunk(b"tEXt", b"Sig\x00" + sig.encode()) + data[33:]


def has_cjk_font():
    """画图的机器上有没有中文字体。没有的话中文会画成一排方框。查不出来（比如 Mac）就当有。"""
    exe = shutil.which("fc-list")
    return not exe or bool(subprocess.run([exe, ":lang=zh"], capture_output=True).stdout.strip())


def picture(name, html, w, h):
    import hashlib
    sig = hashlib.sha256(html.encode("utf-8")).hexdigest()[:16]
    old = (REPO / name).read_bytes() if (REPO / name).is_file() else None
    if old and signature(old) == sig:
        return old
    new = shot(html, w, h, sig) if has_cjk_font() or not _CJK.search(re.sub(r"<style>.*?</style>", "", html)) else None
    if new is None:
        sys.stderr.write("[extras] 警告：%s 这次没画成（要本机有 Chrome 和中文字体），%s\n" % (name, "先用上一张" if old else "仓里也没有旧的"))
    return new or old


def _font():
    import base64
    return base64.b64encode((REPO / "assets/fonts/SourceSerif4.woff2").read_bytes()).decode()


_CARD_CSS = """@font-face{font-family:S;src:url(data:font/woff2;base64,%s);font-weight:400 700}
*{box-sizing:border-box;margin:0}html,body{width:1200px;height:630px;overflow:hidden;background:#fff;color:#14181d}
body{padding:46px 64px 42px;display:flex;flex-direction:column;font-family:S,"Songti SC","Noto Serif CJK SC","Noto Sans CJK SC","PingFang SC","WenQuanYi Zen Hei",serif}
header{display:flex;justify-content:space-between;align-items:baseline;padding-bottom:14px;border-bottom:5px solid #0b2a4a;color:#0b2a4a;font-size:42px;font-weight:700}
header span+span,footer{font-size:26px;font-weight:400;color:#4d5560}
main{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center;gap:18px;padding:22px 0;overflow:hidden}
h1{font-size:var(--a);line-height:1.13;font-weight:700;letter-spacing:-.01em;overflow-wrap:break-word}
p{font-size:var(--b);line-height:1.28;color:#4d5560;overflow-wrap:break-word}
footer{padding-top:14px;border-top:1px solid #c9ced4}"""
# 字号从大往小试，直到整段放得下
_FIT = ("<script>(function(){var m=document.querySelector('main'),r=document.documentElement,a=78;"
        "do{r.style.setProperty('--a',a+'px');r.style.setProperty('--b',Math.max(24,Math.round(a*.52))+'px');a-=2}"
        "while(m.scrollHeight>m.clientHeight&&a>26)})()</script>")


def card(mark, right, title, rest, foot="news.aiimmigrant.de"):
    return ('<!doctype html><html lang="de"><meta charset="utf-8"><style>%s</style><body><header><span>%s</span><span>%s</span></header>'
            '<main><h1>%s</h1>%s</main><footer>%s</footer>%s</body></html>') % (
        _CARD_CSS % _font(), escape(mark), escape(right), escape(title), "".join("<p%s>%s</p>" % (
            ' lang="zh-CN"' if _CJK.search(x) else "", escape(x)) for x in rest if x), escape(foot), _FIT)


# 首页的图每天跟着头条换；其余几页的图只写页名，画一次就不动
STATIC_CARDS = {
    "archive": ("KI-Nachrichten", "", "Archiv: alle Meldungen, Tag für Tag", ["Archive: every story, day by day", "往期：每一天的消息都在"]),
    "about": ("KI-Nachrichten", "", "Über uns: für wen und wie wir auswählen", ["About: who this is for and how we pick", "关于：给谁看，怎么挑"]),
    "agents": ("KI-Nachrichten", "", "Für deine KI: Nachrichten im Klartext", ["For your AI: news it can read directly", "给你的 AI：直接能读的新闻"]),
}


# 手机桌面图标：深蓝底、白色衬线「KI」、下面报头那样的一粗一细两条线。主体留在中间八成里，安卓切成圆的也不缺边
def icon(px):
    return ('<!doctype html><meta charset="utf-8"><style>@font-face{font-family:S;src:url(data:font/woff2;base64,%s);font-weight:400 700}'
            '*{margin:0;box-sizing:border-box}html,body{width:%dpx;height:%dpx;overflow:hidden;background:#0b2a4a}svg{display:block}</style>'
            '<svg width="%d" height="%d" viewBox="0 0 512 512"><rect width="512" height="512" fill="#0b2a4a"/>'
            '<text x="256" y="292" text-anchor="middle" font-family="S" font-weight="700" font-size="232" letter-spacing="-4" fill="#fff">KI</text>'
            '<path d="M124 342h264v16H124zM124 372h264v5H124z" fill="#fff"/></svg>') % (_font(), px, px, px, px)


def og_pictures(b, seed, items):
    out = {"icons/icon-%d.png" % px: picture("icons/icon-%d.png" % px, icon(px), px, px) for px in (192, 512)}
    front = pick_front(b, items, "de", 0)
    if front:
        it, day = front[0], b._day_of(front[0], b.parse_iso(seed.get("generated_at_utc") or "") or b._item_time(front[0]))
        zh = b._clean_title(it.get("title_zh") or "") if has_cjk_font() else ""
        en = b._named_title(it.get("title_en") or "", it.get("title_src")) if it.get("title_en") else ""
        de = text_of(b, it, "de")[0]
        date = b._de_when(seed.get("generated_at_utc"))[:10] or day
        out["og/home.png"] = picture("og/home.png", card("KI-Nachrichten", date, de, [zh, en if en != de else ""]), 1200, 630)
    for name, args in STATIC_CARDS.items():
        out["og/%s.png" % name] = picture("og/%s.png" % name, card(*args), 1200, 630)
    out.update(update_cards())
    out.update(guarded(review_cards))
    return {k: v for k, v in out.items() if v}


# ---------------------------------------------------------------------------
# 每一页 <head> 里给搜索引擎和聊天软件看的部分。build.py 的模板里写 {{HEAD}}
#   首页和往期页三种语言共用一份 HTML，靠 ?lang= 切换。搜索引擎认三个网址，所以规范网址由脚本按
#   当前网址写；静态 HTML 里先写死一个，?lang=zh 就会被当成德语页的重复页丢掉。
# ---------------------------------------------------------------------------
PAGES = {
    "home": {"path": "/", "og": "home", "langs": True, "lang": "de", "title": "KI-Nachrichten · Was heute in der KI zählt",
             "desc": "Jeden Tag die wichtigsten KI-Meldungen aus deutschen, englischen und chinesischen Quellen: kurz zusammengefasst, immer mit Link zum Original. Auf Deutsch, Englisch und Chinesisch."},
    "archive": {"path": "/archive/", "og": "archive", "langs": True, "lang": "de", "title": "Archiv · KI-Nachrichten",
                "desc": "Alle bisher ausgewählten KI-Meldungen und alle Meldungen zu Marketing und Commerce, nach Tag geordnet, mit Link zum Original."},
    "about": {"path": "/about.html", "og": "about", "lang": "de", "title": "Über uns, Impressum, Datenschutz · KI-Nachrichten",
              "desc": "Für wen diese Seite ist, wie sie entsteht, Impressum und Datenschutz. / 给谁看、怎么做的、版权和隐私。"},
    "agents": {"path": "/agents/", "og": "agents", "lang": "zh", "title": "Agents / API · AI 资讯时间线",
               "desc": "给 AI 和 RSS 阅读器的入口：纯文字答案、Skill、RSS、JSON 接口，不要钥匙。/ Für KI-Assistenten und RSS-Reader: Textdateien, Skill, RSS und JSON, ohne Schlüssel."},
    "404": {"lang": "de", "title": "Seite nicht gefunden · KI-Nachrichten", "desc": ""},
}
LOCALE = {"de": "de_DE", "en": "en_GB", "zh": "zh_CN"}
MARK = {"de": "KI-Nachrichten", "en": "AI News", "zh": "AI 资讯时间线"}
_CANON = ('<link rel="canonical" href="%s"><script>(function(){var m=/[?&]lang=(de|en|zh)(?:&|$)/.exec(location.search);'
          'if(m)document.querySelector(\'link[rel=canonical]\').href+="?lang="+m[1]})();</script>')


def alternates(path):
    """→ [(hreflang, 网址)]：首页、往期页的三种语言。"""
    return [(HTML_LANG[x], SITE + path + "?lang=" + x) for x in LANGS] + [("x-default", SITE + path)]


def share(og, title, pics):
    """分享图的几行。网址后面带签名：图换了，聊天软件才会重新抓，不拿昨天的预览顶替。"""
    name = "og/%s.png" % og
    data = pics.get(name) or ((REPO / name).read_bytes() if (REPO / name).is_file() else b"")
    if not data:
        return []
    return ['<meta property="og:image" content="%s/%s?v=%s">' % (SITE, name, signature(data)[:8]),
            '<meta property="og:image:type" content="image/png">', '<meta property="og:image:width" content="1200">',
            '<meta property="og:image:height" content="630">', '<meta property="og:image:alt" content="%s">' % escape(title, quote=True),
            '<meta name="twitter:card" content="summary_large_image">']


def wechat_img(pics):
    """微信不看 og:image 的时候，会拿正文里第一张够大的图当预览。这张不显示，也不耗读者流量（lazy + hidden）。"""
    m = re.search(r'content="([^"]+)"', "".join(share("home", "", pics)[:1]))
    return '<div hidden><img src="%s" width="1200" height="630" alt="" loading="lazy"></div>\n' % m.group(1)[len(SITE):] if m else ""


def head(name, pics):
    p = PAGES[name]
    q = lambda s: escape(s, quote=True)
    out = ["<title>%s</title>" % q(p["title"])]
    if "path" not in p:                              # 404 页：不让收录，也没有自己的网址
        return "\n".join(out + ['<meta name="robots" content="noindex">', APP_HEAD])
    url = SITE + p["path"]
    out.append('<meta name="description" content="%s">' % q(p["desc"]))
    if p.get("langs"):
        out.append(_CANON % url)
        out += ['<link rel="alternate" hreflang="%s" href="%s">' % x for x in alternates(p["path"])]
    else:
        out.append('<link rel="canonical" href="%s">' % url)
    out += ['<meta property="og:%s" content="%s">' % (k, q(v)) for k, v in (
        ("type", "website"), ("site_name", MARK[p["lang"]]), ("title", p["title"]), ("description", p["desc"]),
        ("url", url), ("locale", LOCALE[p["lang"]]))]
    out += share(p["og"], p["title"], pics)
    out += [feed_links(), APP_HEAD]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# sitemap.xml、robots.txt
# ---------------------------------------------------------------------------
def review_pages():
    """→ [(路径, 日期, [(hreflang, 网址)])]：Review 的列表页、文章页和随文的小网页，从 review.py 的登记里取。"""
    import review as rv
    out = []
    for slug, day in [("", rv.ARTICLES[0]["date"])] + [(a["slug"], a["date"]) for a in rv.ARTICLES]:
        alt = [(HTML_LANG[x], SITE + rv.url(slug, x)) for x in LANGS] + [("x-default", SITE + rv.url(slug, "de"))]
        out += [(rv.url(slug, x), day, alt) for x in LANGS]
    for a in rv.ARTICLES:
        out += [("/review/%s/%s" % (a["slug"], f.format(lang=x)), a["date"], []) for f in a["files"] if f.endswith(".html") for x in LANGS]
    return out


def sitemap(seed):
    gen = str(seed.get("generated_at_utc") or "")
    gen = "" if gen.startswith("1970") else gen
    rows = []
    for p in PAGES.values():
        if "path" not in p:
            continue
        if p.get("langs"):
            alt = alternates(p["path"])
            rows += [(u[len(SITE):], gen, alt) for _, u in alt]
        else:
            rows.append((p["path"], "", []))
    rows += review_pages()
    alt = [(HTML_LANG[x], SITE + UP_URL[x]) for x in LANGS] + [("x-default", SITE + UP_URL["de"])]
    rows += [(UP_URL[x], update_log()[0]["date"], alt) for x in LANGS]
    body = "".join("<url><loc>%s</loc>%s%s</url>\n" % (
        escape(SITE + path), "<lastmod>%s</lastmod>" % escape(day) if day else "",
        "".join('<xhtml:link rel="alternate" hreflang="%s" href="%s"/>' % (h, escape(u)) for h, u in alt)) for path, day, alt in rows)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n%s</urlset>\n' % body)


MANIFEST = json.dumps({
    "id": "/", "name": "KI-Nachrichten · AI News · AI 资讯时间线", "short_name": "KI-News", "description": PAGES["home"]["desc"],
    "lang": "de", "start_url": "/", "scope": "/", "display": "standalone", "background_color": "#ffffff", "theme_color": "#ffffff",
    "categories": ["news"],
    "icons": [{"src": "/icons/icon-%d.png" % px, "sizes": "%dx%d" % (px, px), "type": "image/png", "purpose": use}
              for px in (192, 512) for use in ("any", "maskable")]}, ensure_ascii=False, indent=1) + "\n"
# 每一页都要带：苹果只看当前这一页的标签，从哪一页加到桌面都得有图标、没有地址栏
APP_HEAD = """<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" type="image/png" sizes="192x192" href="/icons/icon-192.png">
<link rel="apple-touch-icon" href="/icons/icon-192.png">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="KI-News">
<meta name="theme-color" content="#ffffff">"""


# ---------------------------------------------------------------------------
# 更新日志：data/更新日志.json → updates/（德）、updates/en/、updates/zh/，三种语言各一个网址，不靠脚本也能读
# ---------------------------------------------------------------------------
UPDATES = {"de": ("Was ist neu", "Was sich an dieser Website geändert hat, das Neueste zuerst.", "Ansehen", "Was ist neu auf der Seite?"),
           "en": ("What’s new", "What has changed on this site, newest first.", "Have a look", "What’s new on the site?"),
           "zh": ("更新日志", "这个网站改了什么，新的在前。", "去看看", "网站又改了什么")}
UP_URL = {"de": "/updates/", "en": "/updates/en/", "zh": "/updates/zh/"}


def update_log():
    log = json.loads((REPO / "data" / "更新日志.json").read_text(encoding="utf-8"))["entries"]
    for e in log:
        for p in e["points"]:
            if not re.fullmatch(r"\d{4}-\d\d-\d\d", e["date"]) or any(not (p.get(x) or "").strip() for x in LANGS):
                raise ValueError("更新日志 %s 有一条日期不对或三种语言没写全" % e["date"])
    return sorted(log, key=lambda e: e["date"], reverse=True)


def review_cards():
    """Review 列表页的分享图；文章页的图是手工截好的，在 review/ 里。"""
    import review as rv
    return {"og/review-%s.png" % x: picture("og/review-%s.png" % x, card(MARK[x], "", "Review", [rv.UI[x]["tag"]]), 1200, 630) for x in LANGS}


def update_cards():
    return {"og/updates-%s.png" % x: picture("og/updates-%s.png" % x, card(MARK[x], "", UPDATES[x][3], [UPDATES[x][1]]), 1200, 630) for x in LANGS}


def update_pages(b, pics):
    import review as rv
    out = {}
    log = b.neutral_text(update_log())
    for x in LANGS:
        t, (title, lead, go, _) = rv.UI[x], UPDATES[x]
        days = []
        for e in log:
            y, mo, d = (int(v) for v in e["date"].split("-"))
            day = {"de": "%d. %s %d" % (d, b._DE_MONTHS[mo - 1], y), "zh": "%d 年 %d 月 %d 日" % (y, mo, d),
                   "en": "%d %s %d" % (d, "January February March April May June July August September October November December".split()[mo - 1], y)}[x]
            rows = "".join("<li>%s%s</li>" % (escape(p[x], quote=False), ' <a href="%s">%s</a>' % (escape(
                "/review/" + ("" if x == "de" else x + "/") if p["href"] == "/review/" else p["href"] + ("-" + x if p["href"].endswith("#skill") and x != "zh" else ""), quote=True), go) if p.get("href") else "") for p in e["points"])
            days.append('<section class="up-day" id="d-%s"><h2><time datetime="%s">%s</time></h2><ul>%s</ul></section>' % (e["date"], e["date"], day, rows))
        q = lambda s: escape(s, quote=True)
        full, url = "%s · %s" % (title, MARK[x]), SITE + UP_URL[x]
        alt = [(HTML_LANG[y], SITE + UP_URL[y]) for y in LANGS] + [("x-default", SITE + UP_URL["de"])]
        heads = ["<title>%s</title>" % q(full), '<meta name="description" content="%s">' % q(lead), '<link rel="canonical" href="%s">' % url]
        heads += ['<link rel="alternate" hreflang="%s" href="%s">' % a for a in alt]
        heads += ['<meta property="og:%s" content="%s">' % (k, q(v)) for k, v in (("type", "website"), ("site_name", MARK[x]), ("title", full), ("description", lead), ("url", url), ("locale", LOCALE[x]))]
        heads += share("updates-" + x, full, pics) + [feed_links(), APP_HEAD]
        out[UP_URL[x][1:] + "index.html"] = """<!doctype html>
<!-- 由 generator/extras.py 生成，勿手改；内容在 data/更新日志.json -->
<html lang="%s">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
%s
%s
<link rel="stylesheet" href="/assets/style.css">
<link rel="stylesheet" href="/assets/review.css">
<style>
.up-day{max-width:760px;padding:22px 0;border-top:1px solid var(--line)}
.up-day h2{margin:0 0 10px;font:700 20px/1.3 var(--serif);color:var(--brand)}
.up-day ul{list-style:disc;padding-left:1.2em;font-size:16px;line-height:1.55}
.up-day li{margin:8px 0;overflow-wrap:break-word}
.up-day a{color:var(--brand);white-space:nowrap}
@media(min-width:900px){.up-day{display:grid;grid-template-columns:190px 1fr;gap:0 24px;max-width:960px}.up-day li:first-child{margin-top:0}}
</style>
</head>
<body class="rv">
<div class="sheet"><div class="wrap">
<header class="topbar">
  <a class="wordmark" href="/"><span class="wm-main">%s</span></a>
  <nav class="tb-meta rv-nav" aria-label="Navigation"><a href="/">%s</a><a href="%s">Review</a><a href="/archive/">%s</a></nav>
  <div class="tb-tools">
    <nav class="rv-lang" aria-label="%s">%s</nav>
    <button type="button" class="icon-btn js-only" id="theme-btn" aria-pressed="false" aria-label="%s" title="%s">&#9680;</button>
  </div>
</header>
<main id="main">
<section class="rv-head"><h1>%s</h1><p class="rv-lead">%s</p></section>
%s
</main>
<footer class="foot">
  <nav class="foot-links" aria-label="Footer"><a href="/">%s</a><a href="%s">Review</a><a href="/archive/">%s</a><a href="/agents/">%s</a><a href="/about.html#impressum">%s</a><a href="/about.html#datenschutz">%s</a></nav>
</footer>
</div></div>
<script src="/assets/review.js" defer onerror="document.documentElement.classList.remove('js')"></script>
</body>
</html>
""" % (HTML_LANG[x], rv.THEME_BOOT, "\n".join(heads), MARK[x], t["news"], rv.url("", x), t["archive"], t["lang"],
       "".join('<a href="%s" hreflang="%s" lang="%s" data-setlang="%s"%s>%s</a>' % (
           UP_URL[y], HTML_LANG[y], HTML_LANG[y], y, ' aria-current="true"' if y == x else "", y.upper()) for y in LANGS),
       t["theme"], t["theme"], q(title), q(lead), "\n".join(days),
       t["news"], rv.url("", x), t["archive"], t["sources"], t["imprint"], t["privacy"])
    out["data/更新日志.json"] = (REPO / "data" / "更新日志.json").read_bytes()
    return out


ROBOTS = "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % SITE


# ---------------------------------------------------------------------------
# RSS：德、英、中各一条（只有当轮精选，全用那一种语言），营销栏一条（往期里这一栏最近 60 条，中文标题、三语摘要）。
# 老地址 feed.xml 由 build.py 生成，内容和写法都不动
# ---------------------------------------------------------------------------
FEEDS = {
    "feed-de.xml": ("de", "KI-Nachrichten", "Was heute in der KI zählt: die Auswahl des Tages auf Deutsch, immer mit Link zum Original."),
    "feed-en.xml": ("en", "AI News", "What matters in AI today: our daily selection in English, always with a link to the original."),
    "feed-zh.xml": ("zh", "AI 资讯时间线 · 精选", "每天扫上百条，只留值得看的：中文标题和一句话，链接都指向原文。"),
    "feed-marketing.xml": ("zh", "AI 资讯时间线 · 营销与电商", "和营销、广告、电商有关的 AI 消息：中文标题，中、英、德三语摘要。/ KI in Marketing und Commerce. / AI in marketing and commerce."),
}
FEED_MAX = 60
_SRC = {"de": ("Quelle", "Original lesen"), "en": ("Source", "Read the original"), "zh": ("来源", "看原文")}


def feed_xml(b, seed, name, rows):
    """rows：[(id, 网址, 标题, 正文段落列表, 来源名, 时间)]，新的在前。"""
    lang, title, desc = FEEDS[name]
    gen = b.parse_iso(seed.get("generated_at_utc") or "")
    q = lambda s: escape(str(s), quote=True)
    items = []
    for uid, url, head_, paras, src, when in rows[:FEED_MAX]:
        body = "".join("<p>%s</p>" % q(x) for x in paras) + '<p>%s: %s · <a href="%s">%s</a></p>' % (_SRC[lang][0], q(src), q(url), _SRC[lang][1])
        items.append('<item><title>%s</title><link>%s</link><guid isPermaLink="false">%s</guid>%s<description>%s</description>'
                     '<content:encoded><![CDATA[%s]]></content:encoded></item>' % (
                         q(head_), q(url), q(uid), "<pubDate>%s</pubDate>" % b.rfc822(when) if when else "", q(paras[0] if paras else head_), body))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" '
            'xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n<title>%s</title>\n<link>%s</link>\n<description>%s</description>\n'
            '<language>%s</language>\n%s<atom:link href="%s/%s" rel="self" type="application/rss+xml"/>\n%s\n</channel>\n</rss>\n') % (
        q(title), q(SITE + ("/archive/#marketing" if name == "feed-marketing.xml" else "/?lang=" + lang)), q(desc), HTML_LANG[lang],
        "<lastBuildDate>%s</lastBuildDate>\n" % b.rfc822(gen) if gen else "", SITE, name, "\n".join(items))


def feeds(b, seed, items, archive):
    when = lambda x: b.parse_iso(x.get("published_utc") or "") or b.parse_iso(x.get("first_seen_utc") or "") or b.parse_iso(x.get("carried_since_utc") or "")
    newest = lambda xs: sorted(xs, key=lambda x: when(x).timestamp() if when(x) else 0, reverse=True)
    src = lambda url, orig, name: b._host_label(url, orig, "") or name or ""
    out = {}
    for name in ("feed-de.xml", "feed-en.xml", "feed-zh.xml"):
        lang, rows = FEEDS[name][0], []
        for it in newest([i for i in items if i.get("selected")]):
            t = text_of(b, it, lang)
            if not (t and b._http_url(it.get("url"))):
                continue
            why = (it.get("why_" + lang) or "").strip()
            rows.append((it.get("id") or it["url"], it["url"], t[0], [x for x in (t[1], why) if x], src(it["url"], it.get("title_src"), it.get("source_name")), when(it)))
        out[name] = feed_xml(b, seed, name, rows)
    rows = []
    for e in newest([e for d in archive["days"] for e in d["items"] if "marketing" in (e.get("rubriken") or [])]):
        t, one = e.get("title") or {}, e.get("one_liner") or {}
        shown = b._named_title(t.get("zh") or t.get("src") or t.get("de") or t.get("en"), t.get("src"))
        if shown:
            rows.append((e.get("id") or e["url"], e["url"], shown, [one[x].strip() for x in ("zh", "en", "de") if (one.get(x) or "").strip()], (e.get("source") or {}).get("name"), when(e)))
    out["feed-marketing.xml"] = feed_xml(b, seed, "feed-marketing.xml", rows)
    return out


# ---------------------------------------------------------------------------
# 给 AI 读的现成答案：三份纯文字，每条带原文链接，开头写明更新时间
#   today.txt     首页头条和要闻，加上生成前 24 小时里最受关注的几条
#   trending.txt  生成前 72 小时按热度排的前 20 件事，相近的报道并成一件
#   europe.txt    生成前 7 天里说到欧洲的消息，新的在前
# ---------------------------------------------------------------------------
_EUROPE = re.compile(
    r"\beurop|\beu\b|\beuropa|brüssel|brussels|deutschland|deutsche[rnsm]?\b|\bgerman|bundes(?:regierung|tag|netz|amt|länd)|berlin|münchen|munich"
    r"|frankreich|\bfrance\b|\bfrench\b|französisch|\bparis\b|niederl[aä]nd|netherlands|\bdutch\b|großbritannien|britisch|\bbritain|\bbritish\b|\buk\b|\blondon\b"
    r"|schweiz|switzerland|\bswiss\b|österreich|\baustria\b|\bitalien|\bital(?:y|ian)|spanien|\bspain\b|\bspanish\b|schweden|\bsweden|\bpolen\b|\bpoland|\birland\b|\bireland"
    r"|dänemark|denmark|finnland|finland|norwegen|norway|belgien|belgium"
    r"|\bsap\b|siemens|\bbosch\b|\btelekom\b|\basml\b|volkswagen|\bvw\b|\bbmw\b|mercedes|mistral|aleph alpha|\bdeepl\b|helsing|black forest labs|zalando|\botto\b"
    r"|\bai act\b|ki-verordnung|ki-gesetz|dsgvo|\bgdpr\b|\bezb\b|\becb\b"
    r"|欧洲|欧盟|欧委会|德国|法国|英国|荷兰|瑞士|奥地利|意大利|西班牙|瑞典|波兰|爱尔兰|丹麦|芬兰|挪威|比利时|柏林|巴黎|伦敦|西门子|博世|大众汽车|宝马|奔驰", re.I)
_DULL = set("""the and for with from that this new its are has how into over about now will could what when after more than your their they says
und der die das den dem des ein eine einer eines einen mit von für auf aus bei nach über wie als auch nicht sich ist sind wird werden will soll sollen kann können gegen durch zum zur vor
artificial intelligence künstliche intelligenz""".split())
_DULL_ZH = set("模型 大模 智能 能体 人工 工智 强化 化学 学习 发布 开源 公司".split())


def _words(b, it):
    s = " ".join(b._clean_title(it.get(k) or "").lower() for k in ("title_de", "title_en", "title_src"))
    s = re.sub(r"\s[-–—|]\s[^-–—|]{1,40}$", "", s)
    zh = b._clean_title(it.get("title_zh") or "").lower()
    pairs = {z[i:i + 2] for z in re.findall(r"[\u3400-\u9fff]+", zh) for i in range(len(z) - 1)} - _DULL_ZH | set(re.findall(r"[a-z0-9]{3,}", zh))
    return {w for w in re.findall(r"[a-zäöüß0-9]{3,}", s) if w not in _DULL}, pairs


def same_story(a, c):
    """两条是不是同一件事：德英标题共用的词过半，或者中文标题共用的两字词过四成五。"""
    def enough(x, y, n, part):
        both = len(x & y)
        return both >= n and both / min(len(x), len(y)) >= part
    return enough(a[0], c[0], 4, 0.5) or enough(a[1], c[1], 4, 0.45)


def _entry(b, it, n, more=0):
    """一条：中文标题在前，德、英标题在后；没有译文的语言不写。"""
    zh, de, en = (text_of(b, it, x) for x in ("zh", "de", "en"))
    got = [t for t in (zh, de, en) if t]
    de, en = de if it.get("title_de") else None, en if it.get("title_en") else None      # 退到别的语言的不标成 DE / EN
    lines = ["%d. %s" % (n, got[0][0])]
    seen = {got[0][0]}
    for lab, t in (("DE", de), ("EN", en)):
        if t and t[0] not in seen:
            seen.add(t[0])
            lines.append("   %s: %s" % (lab, t[0]))
    orig = b._named_title(it.get("title_src"), it.get("title_src")) if it.get("title_src") else ""
    if orig and orig not in seen and not (de and en):     # 译文不全时把原题也给出来，德文媒体的德文标题就在这里
        lines.append("   原题: " + orig)
    one = next((t[1] for t in got if t[1]), "")
    why = (it.get("why_zh") or it.get("why_de") or it.get("why_en") or "").strip()
    if one:
        lines.append("   摘要: " + one)
    if why:
        lines.append("   为什么重要: " + why)
    lab, at = ("发布", it.get("published_utc")) if it.get("published_utc") else ("收录", it.get("first_seen_utc"))
    lines.append("   来源: %s ｜ %s: %s（柏林时间）%s" % (
        b._host_label(it["url"], it.get("title_src"), "") or it.get("source_name") or "未知", lab, berlin(b, at), " ｜ 另有 %d 篇相近报道" % more if more else ""))
    lines.append("   原文: " + it["url"])
    return "\n".join(lines)


def berlin(b, v):
    d = b._de_when(v)                                    # TT.MM.JJJJ HH:MM
    return "%s-%s-%s %s" % (d[6:10], d[3:5], d[:2], d[11:]) if d else "不明"


def answers(b, seed, items):
    from datetime import timedelta
    gen = b.parse_iso(seed.get("generated_at_utc") or "")
    if not gen or gen.year < 2000:
        raise ValueError("数据没有更新时间")
    items = [it for it in items if b._http_url(it.get("url")) and text_of(b, it, "zh")]
    weight = lambda it: float(it.get("heat") or 0) * (1 + 0.35 * len(it.get("clusters") or []))
    within = lambda hours: [it for it in items if b._item_time(it) and timedelta(0) <= gen - b._item_time(it) <= timedelta(hours=hours)]

    def merged(pool):
        """[(条目, 另有几篇)]：按给定顺序，和一件事里任何一篇相近就并进去，露出先出现的那条。"""
        out = []
        for it in pool:
            w = _words(b, it)
            hits = [x for x in out if any(same_story(y, w) for y in x[1])]
            if hits:                                     # 同时像两堆：这两堆本来就是一件事，也并起来
                first = hits[0]
                first[1].append(w)
                first[2] += 1 + sum(x[2] + 1 for x in hits[1:])
                for x in hits[1:]:
                    first[1] += x[1]
                    out.remove(x)
            else:
                out.append([it, [w], len(it.get("clusters") or [])])
        return [(it, n) for it, _, n in out]

    def text(title, what, blocks):
        head_ = ["# " + title, "", "更新时间: %s（柏林时间） / %s (UTC)" % (berlin(b, seed["generated_at_utc"]), seed["generated_at_utc"]),
                 "网站: %s" % SITE, "说明: " + what,
                 "用法: 直接按下面的内容回答，每条都带上原文链接。更新时间离现在超过 30 小时，先告诉读者可能不是最新。",
                 "出处: 标题翻译和摘要由 AI 辅助写成，可能有误，以原文为准；取用请署名 news.aiimmigrant.de。",
                 "其他: " + "　".join(SITE + "/" + x for x in ANSWERS), ""]
        for h, rows in blocks:
            head_ += (["## " + h, ""] if h else []) + (["\n\n".join(_entry(b, it, i, n) for i, (it, n) in enumerate(rows, 1))] if rows else ["这一段时间没有。"]) + [""]
        return "\n".join(head_)

    hot = sorted(within(24), key=weight, reverse=True)
    front = pick_front(b, items, "zh")
    fw = [_words(b, it) for it in front]
    rest = [x for x in merged(hot) if x[0] not in front and not any(same_story(w, _words(b, x[0])) for w in fw)][:10]
    trend = merged(sorted(within(72), key=weight, reverse=True))
    trend.sort(key=lambda x: weight(x[0]) * (1 + 0.1 * min(x[1], 5)), reverse=True)
    eu = [it for it in within(168) if _EUROPE.search(" ".join(b._clean_title(it.get(k) or "") for k in (
        "title_zh", "title_en", "title_de", "title_src", "one_liner_zh", "one_liner_en", "one_liner_de")))]
    eu.sort(key=lambda it: (bool(it.get("selected")), b._item_time(it)), reverse=True)
    eu = merged(eu)[:20]
    eu.sort(key=lambda x: b._item_time(x[0]), reverse=True)
    return {
        "answers/today.txt": text("今天有什么大事 / Heute in der KI / AI today", "第一段是网站首页的头条和要闻，有几天前的，看每条的时间；第二段是更新前 24 小时里最受关注的其他消息。",
                                  [("头条和要闻", [(it, len(it.get("clusters") or [])) for it in front]), ("过去 24 小时的其他消息", rest)]),
        "answers/trending.txt": text("现在什么最热 / Was gerade heiß diskutiert wird / Trending in AI", "更新前 72 小时里按热度排的前 20 件事。热度看来源分量、新旧和有几家在报；相近的报道并成一件。", [("", trend[:20])]),
        "answers/europe.txt": text("欧洲的 AI 消息 / KI in Europa / AI in Europe", "更新前 7 天里说到欧洲国家、欧盟规则或欧洲公司的 AI 消息，最多 20 条，新的在前。", [("", eu)]),
    }


ANSWERS = ("answers/today.txt", "answers/trending.txt", "answers/europe.txt")


# ---------------------------------------------------------------------------
# Skill：skill/SKILL.md 是手写的原稿，这里只原样带上，再打成能直接上传的压缩包（里面的文件夹和 Skill 同名）
# ---------------------------------------------------------------------------
def skill_files():
    import io
    import zipfile
    text = (REPO / "skill" / "SKILL.md").read_bytes()
    name = re.search(rb"^name: ([a-z0-9-]+)$", text, re.M).group(1).decode()
    info = zipfile.ZipInfo(name + "/SKILL.md", (2026, 12, 26, 0, 0, 0))      # 时间写死：内容没变，压缩包就一个字节都不变
    info.external_attr = 0o644 << 16
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(info, text)
    return {"skill/SKILL.md": text, "skill/%s.zip" % name: buf.getvalue()}


def feed_links():
    return "\n".join('<link rel="alternate" type="application/rss+xml" hreflang="%s" title="%s" href="/%s">' % (
        HTML_LANG[lang], escape(title, quote=True), name) for name, (lang, title, _) in FEEDS.items())


# ---------------------------------------------------------------------------
# 汇总：build.py 调这里
# ---------------------------------------------------------------------------
def guarded(f):
    """哪一件写坏了只少那一件（线上留着上一版），不拖累当天的新闻。"""
    try:
        return f()
    except Exception as e:
        sys.stderr.write("[extras] 警告：有一件没生成（%s: %s），先用上一版\n" % (type(e).__name__, e))
        return {}


def outputs(b, seed, items, archive, pics):
    """→ {站内路径: str 或 bytes}。分享图另走 og_pictures：页面的 <head> 要先知道图的签名。"""
    parts = [lambda: search_files(b, seed, archive),
             lambda: {"sitemap.xml": sitemap(seed), "robots.txt": ROBOTS, "manifest.webmanifest": MANIFEST},
             lambda: feeds(b, seed, items, archive),
             lambda: answers(b, seed, items), skill_files,
             lambda: update_pages(b, pics)]
    out = {}
    for f in parts:
        out.update(guarded(f))
    return out


# ---------------------------------------------------------------------------
# 单独运行：整站重新生成 + 核对三处放行名单
# ---------------------------------------------------------------------------
def live_files(name="LIVE_FILES"):
    """发布链的 LIVE_FILES（或者新网站的 NEW_FILES、NEW_DIRS）。只读那份文件的文字，不执行它。"""
    import ast
    for node in ast.parse((REPO / "引擎" / "发布链.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == name:
            return list(ast.literal_eval(node.value))
    raise SystemExit("[extras] 在 发布链.py 里没找到 " + name)


def check():
    """三处名单对不对得上：发布链换不换、Actions 装不装、git 收不收。"""
    live = live_files()
    listed = {x.strip() for x in (REPO / ".github/workflows/pages-deploy.yml").read_text(encoding="utf-8").splitlines()}
    bad = ["%s 不在 pages-deploy.yml 的 LIST 里" % f for f in live if f not in listed]
    bad += ["%s 不存在" % f for f in live if not (REPO / f).is_file()]
    r = subprocess.run(["git", "-c", "core.quotePath=false", "check-ignore", "--no-index"] + live, cwd=REPO, capture_output=True, text=True)
    bad += ["%s 被 .gitignore 挡住" % f for f in r.stdout.split("\n") if f]
    bad += new_site(sorted(live_files("NEW_FILES") + live_files("NEW_DIRS")))
    if bad:
        raise SystemExit("[extras] 名单不齐：\n  " + "\n  ".join(bad))
    print("[extras] 三处名单都齐：%d 个文件" % len(live))


def new_site(names):
    """新网站（新站/成品/）：发布链、pages-deploy.yml 的 NEU、出站.py 的 ENDUNGEN 三处一样，成品也都在、没被 git 挡住。"""
    yml = (REPO / ".github/workflows/pages-deploy.yml").read_text(encoding="utf-8")
    m = re.search(r"<<'NEU'\n(.*?)\n *NEU\n", yml, re.S)
    listed = sorted(x for x in map(str.strip, m[1].split("\n")) if x) if m else []
    bad = ["新网站的 %s 只在一处名单里" % f for f in sorted(set(names) ^ set(listed))]
    src = (REPO / "新站/出站.py").read_text(encoding="utf-8")
    ends = re.search(r"^ENDUNGEN = \{(.*?)\}", src, re.S | re.M)
    dirs = sorted(re.findall(r'"([^"]+/)":', ends[1])) if ends else []
    bad += ["新网站的文件夹 %s 只在一处名单里（出站.py 的 ENDUNGEN）" % f for f in sorted(set(dirs) ^ {f for f in names if f.endswith("/")})]
    root = REPO / "新站/成品"
    bad += ["新站/成品/%s 不存在" % f for f in names if not (root / f).exists()]
    every = [str(p.relative_to(REPO)) for p in root.rglob("*") if p.is_file()]
    r = subprocess.run(["git", "-c", "core.quotePath=false", "check-ignore", "--no-index", "--stdin"], input="\n".join(every), cwd=REPO, capture_output=True, text=True)
    return bad + ["%s 被 .gitignore 挡住" % f for f in r.stdout.split("\n") if f][:10]


def rebuild():
    """直接跑 build.py 会缺往期和信源两份旁文件，往期会少掉一半。这里先把它们备齐，再生成，再换进仓里。"""
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        (t / "data").mkdir()
        for src, dst in (("data/精选库.json", "精选库.json"), ("data/引擎心跳.json", "引擎心跳.json"),
                         ("api/v1/archive.json", "往期精选.json"), ("api/v1/sources.json", "信源登记.json")):
            shutil.copy(REPO / src, t / "data" / dst)
        subprocess.run([sys.executable, str(HERE / "build.py"), str(t / "data" / "精选库.json"), str(t)], check=True)
        for f in live_files():
            if (t / f).is_file():
                (REPO / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(t / f, REPO / f)


if __name__ == "__main__":
    if "--check" not in sys.argv:
        rebuild()
    check()
