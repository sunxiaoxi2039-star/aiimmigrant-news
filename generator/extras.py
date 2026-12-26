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
# 每一页 <head> 里给搜索引擎和聊天软件看的部分。build.py 的模板里写 {{HEAD}}
#   首页和往期页三种语言共用一份 HTML，靠 ?lang= 切换。搜索引擎认三个网址，所以规范网址由脚本按
#   当前网址写；静态 HTML 里先写死一个，?lang=zh 就会被当成德语页的重复页丢掉。
# ---------------------------------------------------------------------------
PAGES = {
    "home": {"path": "/", "langs": True, "lang": "de", "title": "KI-Nachrichten · Was heute in der KI zählt",
             "desc": "Jeden Tag die wichtigsten KI-Meldungen aus deutschen, englischen und chinesischen Quellen: kurz zusammengefasst, immer mit Link zum Original. Auf Deutsch, Englisch und Chinesisch."},
    "archive": {"path": "/archive/", "langs": True, "lang": "de", "title": "Archiv · KI-Nachrichten",
                "desc": "Alle bisher ausgewählten KI-Meldungen und alle Meldungen zu Marketing und Commerce, nach Tag geordnet, mit Link zum Original."},
    "about": {"path": "/about.html", "lang": "de", "title": "Über uns, Impressum, Datenschutz · KI-Nachrichten",
              "desc": "Für wen diese Seite ist, wie sie entsteht, Impressum und Datenschutz. / 给谁看、怎么做的、版权和隐私。"},
    "agents": {"path": "/agents/", "lang": "zh", "title": "Agents / API · AI 资讯时间线",
               "desc": "给 AI 和 RSS 阅读器的入口：纯文字答案、Skill、RSS、JSON 接口，不要钥匙。/ Für KI-Assistenten und RSS-Reader: Textdateien, Skill, RSS und JSON, ohne Schlüssel."},
    "404": {"lang": "de", "title": "Seite nicht gefunden · KI-Nachrichten", "desc": ""},
}
LOCALE = {"de": "de_DE", "en": "en_GB", "zh": "zh_CN"}
MARK = {"de": "KI-Nachrichten", "en": "AI News", "zh": "AI 资讯时间线"}
_CANON = ('<script>(function(){var m=/[?&]lang=(de|en|zh)(?:&|$)/.exec(location.search),l=document.createElement("link");'
          'l.rel="canonical";l.href="%s"+(m?"?lang="+m[1]:"");document.head.appendChild(l)})();</script>')


def alternates(path):
    """→ [(hreflang, 网址)]：首页、往期页的三种语言。"""
    return [(HTML_LANG[x], SITE + path + "?lang=" + x) for x in LANGS] + [("x-default", SITE + path)]


def head(name):
    p = PAGES[name]
    q = lambda s: escape(s, quote=True)
    out = ["<title>%s</title>" % q(p["title"])]
    if "path" not in p:                              # 404 页：不让收录，也没有自己的网址
        return "\n".join(out + ['<meta name="robots" content="noindex">'])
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
    body = "".join("<url><loc>%s</loc>%s%s</url>\n" % (
        escape(SITE + path), "<lastmod>%s</lastmod>" % escape(day) if day else "",
        "".join('<xhtml:link rel="alternate" hreflang="%s" href="%s"/>' % (h, escape(u)) for h, u in alt)) for path, day, alt in rows)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n%s</urlset>\n' % body)


ROBOTS = "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % SITE


# ---------------------------------------------------------------------------
# 汇总：build.py 调这里
# ---------------------------------------------------------------------------
def outputs(b, seed, items, archive, out_dir):
    """→ {站内路径: str 或 bytes}。哪一件写坏了只少那一件（线上留着上一版），不拖累当天的新闻。"""
    parts = [lambda: search_files(b, seed, archive),
             lambda: {"sitemap.xml": sitemap(seed), "robots.txt": ROBOTS}]
    out = {}
    for f in parts:
        try:
            out.update(f())
        except Exception as e:
            sys.stderr.write("[extras] 警告：有一件没生成（%s: %s），先用上一版\n" % (type(e).__name__, e))
    return out


# ---------------------------------------------------------------------------
# 单独运行：整站重新生成 + 核对三处放行名单
# ---------------------------------------------------------------------------
def live_files():
    """发布链的 LIVE_FILES。只读那份文件的文字，不执行它。"""
    import ast
    for node in ast.parse((REPO / "引擎" / "发布链.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "LIVE_FILES":
            return list(ast.literal_eval(node.value))
    raise SystemExit("[extras] 在 发布链.py 里没找到 LIVE_FILES")


def check():
    """三处名单对不对得上：发布链换不换、Actions 装不装、git 收不收。"""
    live = live_files()
    listed = {x.strip() for x in (REPO / ".github/workflows/pages-deploy.yml").read_text(encoding="utf-8").splitlines()}
    bad = ["%s 不在 pages-deploy.yml 的 LIST 里" % f for f in live if f not in listed]
    bad += ["%s 不存在" % f for f in live if not (REPO / f).is_file()]
    r = subprocess.run(["git", "-c", "core.quotePath=false", "check-ignore", "--no-index"] + live, cwd=REPO, capture_output=True, text=True)
    bad += ["%s 被 .gitignore 挡住" % f for f in r.stdout.split("\n") if f]
    if bad:
        raise SystemExit("[extras] 名单不齐：\n  " + "\n  ".join(bad))
    print("[extras] 三处名单都齐：%d 个文件" % len(live))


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
