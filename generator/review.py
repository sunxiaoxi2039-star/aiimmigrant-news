#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Review 版块生成器：把读过的好文章处理成「看得懂、能复制、有结果」的页面。

用法（纯标准库）：
    python3 generator/review.py                 # 生成 review/ 下全部页面，并核对白名单
    python3 generator/review.py 输出目录          # 生成到别处试看
    python3 generator/review.py 输出目录 --og     # 另外写出 1200×630 的分享图底稿 og-*.html，用浏览器截成 png

一篇 Review 的原料放在 generator/review/<slug>/：
    zh.html / de.html / en.html   正文，里面用 <!--copy …--> <!--run …--> <!--units …--> 三种指令
    copy/*                        给读者复制的原文。真跑时用的就是这份，一字不改
    runs/*                        真跑出来的输出原样。页面上的结果由程序从这里取，不手抄
首页的 Review 块由 build.py 调 home_block() 生成。加文章的步骤见 generator/README.md。
"""

import pathlib
import re
import subprocess
import sys
import zipfile
from html import escape

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from extras import APP_HEAD, UP_URL, UPDATES, share

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
SITE = "https://news.aiimmigrant.de"
LANGS = ("de", "en", "zh")                       # 德语是默认语言，网址不带后缀
HTML_LANG = {"de": "de", "en": "en", "zh": "zh-CN"}

# 新文章加在最前面；首页和列表页都按这个顺序
ARTICLES = [
    {
        "slug": "one-beat", "date": "2026-12-29", "minutes": 4,
        "takes": (("prompt", 1), ("skill", 1), ("workflow", 1)),
        "poster": "poster.jpg",
        "files": ("film.mp4", "poster.jpg", "og-{lang}.png"),
        # 备用首页和当前首页共用短导语，列表和文章页保留原摘要与出处。
        "home_one": {
            "zh": "挑夫和一笼包子。把两个镜头换个顺序，你看到了什么故事？",
            "de": "Ein Träger, ein Korb heißer Teigtaschen. Dreh die Reihenfolge der Bilder um.",
            "en": "A porter and a basket of hot buns. Reverse the shots and see what changes.",
        },
        "title": {
            "de": "Die Stadt steht. Ich warte, bis er drüben ist.",
            "en": "AI built a city. I’m still waiting for him to cross.",
            "zh": "AI 搭好了汴京，我还在等他过桥",
        },
        "one": {
            "de": "Zwei Bilder aus dem alten China, zwei Schnitte. Dann geht es ins Filmstudio und in den Alten Sommerpalast.",
            "en": "Try two cuts of a street in Song China. Then step onto a film set and into the Old Summer Palace in Blender.",
            "zh": "用卡兹克的《清明上河图》试剪两次，再去看真人拍摄的炼丹房和 Blender 里的圆明园。",
        },
    },
    {
        "slug": "70-ai-tips", "date": "2026-12-24", "minutes": 10,
        "takes": (("prompt", 2), ("skill", 1), ("workflow", 1)),
        "figure": {"de": ("14", "0"), "en": ("10", "0"), "zh": ("14", "0")},
        "files": ("meeting-{lang}.html", "og-{lang}.png", "delegate-to-ai-{lang}.zip"),
        "skill": "delegate-to-ai",                  # copy/skill.<语言>.md 打成能直接上传的 ZIP，文件夹名必须和 Skill 同名
        "title": {
            "de": "Dieselbe KI: Warum bekommen andere die fertige E-Mail und du einen Lückentext?",
            "en": "Same AI, so why do others get a finished email while you get blanks to fill in?",
            "zh": "同一个 AI，为什么别人拿到成品，你拿到填空题？",
        },
        "one": {
            "de": "Ein Satz brachte 14 Lücken, vier Zeilen brachten eine fertige E-Mail. Was in die vier Zeilen gehört, haben wir aus 70 Tipps von Google zusammengefasst und ausprobiert.",
            "en": "One sentence to the AI left 10 blanks; four lines brought back a finished email. We boiled Google’s 70 tips down to those four lines and tried them out.",
            "zh": "只说一句，它留 14 个空；说四行，一个空都没有。这四行是我们从 Google 的 70 条技巧里归纳出来的，也真试过了。",
        },
    },
]

UI = {
    "de": {"news": "Nachrichten", "archive": "Archiv", "sources": "Quellen", "imprint": "Impressum", "privacy": "Datenschutz",
           "mark": "KI-Nachrichten", "theme": "Dunkler Modus", "locale": "de_DE",
           "tag": "Gute Artikel, eingedampft auf das, was du gebrauchen kannst.",
           "lead": "Wir nehmen uns lesenswerte Artikel vor, probieren aus, was sich daraus machen lässt, und zeigen dir das Ergebnis. Fertige Texte für deine KI (Prompts, Skills und Workflows) kopierst du mit einem Klick.",
           "min": "{n} Min. Lesezeit", "read": "Lesen und kopieren", "all": "Alle Reviews", "every": "Das steckt in jedem Review",
           "four": ("Ein Bild, das man auf einen Blick versteht", "Prompts, Skills und Workflows zum Kopieren",
                    "Echte Ergebnisse, kein Wort geändert", "Der Link zum Original und das, was wir nicht geprüft haben"),
           "ask": "Welchen Artikel sollen wir uns als Nächstes vornehmen?", "askl": "Schreib uns",
           "copy": "Kopieren", "ok": "Kopiert. Jetzt in den KI-Chat einfügen", "ok2": "Kopiert", "no": "Text ist markiert. Drück Strg+C oder tippe auf Kopieren",
           "more": "Alles zeigen", "less": "Weniger zeigen", "back": "Alle Reviews",
           "lang": "Sprache", "note": "Mit KI-Unterstützung geschrieben. Quellen und Ungeprüftes stehen am Ende jedes Reviews."},
    "en": {"news": "News", "archive": "Archive", "sources": "Sources", "imprint": "Imprint", "privacy": "Privacy",
           "mark": "AI News", "theme": "Dark mode", "locale": "en_GB",
           "tag": "Good articles, taken apart and tested for you.",
           "lead": "We pick articles worth reading, try out what you can do with them and show you the results. One click copies any ready-made text for your AI: prompts, skills and workflows.",
           "min": "{n} min read", "read": "Read the review", "all": "All reviews", "every": "What’s in every review",
           "four": ("One picture that makes the point at a glance", "Prompts, skills and workflows with a copy button",
                    "Real results, not a word changed", "A link to the original, and what we didn’t check"),
           "ask": "Which article should we take apart next?", "askl": "Write to us",
           "copy": "Copy", "ok": "Copied. Now paste it into an AI chat", "ok2": "Copied", "no": "Text selected. Press Ctrl+C or tap Copy",
           "more": "Show all", "less": "Show less", "back": "All reviews",
           "lang": "Language", "note": "Written with AI assistance. Sources and unchecked points are listed at the end of each review."},
    "zh": {"news": "时间线", "archive": "往期", "sources": "信源", "imprint": "Impressum", "privacy": "隐私",
           "mark": "AI 资讯时间线", "theme": "深色模式", "locale": "zh_CN",
           "tag": "好文章，先读、先试，再拆给你。",
           "lead": "我们挑值得读的文章，把能用的做法真试一遍，再把结果摆给你看。能直接发给 AI 的话（提示词、Skill、工作流），点一下就复制走。",
           "min": "读 {n} 分钟", "read": "看全文，顺手复制", "all": "全部 Review", "every": "每篇都有这四样",
           "four": ("一张一眼看懂的图", "提示词、Skill、工作流，都带复制按钮",
                    "AI 的原话，一字不改", "原文链接，和我们没核实的地方"),
           "ask": "想让我们拆哪一篇？", "askl": "写信给我们",
           "copy": "复制", "ok": "已复制，去粘贴给你的 AI", "ok2": "已复制", "no": "已帮你选中，请手动复制",
           "more": "展开全部", "less": "收起", "back": "全部 Review",
           "lang": "语言", "note": "AI 辅助写成。来源和没核实的地方列在每篇文末。"},
}
KIND = {
    "prompt": {"de": ("Prompt", "Prompts"), "en": ("prompt", "prompts"), "zh": ("个提示词", "个提示词")},
    "skill": {"de": ("Skill", "Skills"), "en": ("skill", "skills"), "zh": ("个 Skill", "个 Skill")},
    "workflow": {"de": ("Workflow", "Workflows"), "en": ("workflow", "workflows"), "zh": ("个工作流", "个工作流")},
}
STEPS = {"de": ("Geben", "Begrenzen", "Bestellen", "Freigeben", "Speichern"),
         "en": ("Give", "Limit", "Order", "Release", "Save"),
         "zh": ("给", "划", "要", "放", "存")}
UNIT = {"de": "Lücken", "en": "blanks", "zh": "个空"}
GAP = re.compile(r"【[^】]+】|\[[^\]]+\]|_{3,}")   # AI 留给读者自己填的空


def url(slug, lang):
    return "/review/" + (slug + "/" if slug else "") + ("" if lang == "de" else lang + "/")


def rel(slug, lang):
    return url(slug, lang).lstrip("/") + "index.html"


def phrase(s, lang):
    """中文标题按标点成句换行，不让「拿到」这种词拆在两行。"""
    s = escape(s, quote=False)
    return s if lang != "zh" else "".join('<span class="nb">%s</span>' % x for x in re.findall(r"[^，。？！：；]+[，。？！：；]?", s))


def takes(art, lang):
    return " · ".join("%d %s" % (n, KIND[k][lang][0 if n == 1 else 1]) for k, n in art["takes"])


# ---------------------------------------------------------------------------
# 真跑输出 → HTML。只认输出里真的出现过的几种写法；页面上的结果都从这里来，不手抄
# ---------------------------------------------------------------------------
def _inline(s, gaps):
    s = escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return GAP.sub(lambda m: '<mark class="gap">%s</mark>' % m.group(0), s) if gaps else s


def md(text, gaps=False):
    out, lines, i = [], text.strip("\n").split("\n"), 0
    item = re.compile(r"^(?:[-*]|\d+\.)\s+")
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
        elif re.fullmatch(r"\s*-{3,}\s*", ln):          # AI 自己画的分隔线：信到这里为止，下面是它写给你的话
            out.append("<hr>")
            i += 1
        elif ln.startswith(">"):
            j = i
            while j < len(lines) and lines[j].startswith(">"):
                j += 1
            out.append("<blockquote>%s</blockquote>" % md("\n".join(re.sub(r"^> ?", "", x) for x in lines[i:j]), gaps))
            i = j
        elif ln.startswith("|"):
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            rows = [[c.strip() for c in x.strip().strip("|").split("|")] for x in lines[i:j]]
            body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % _inline(c, gaps) for c in r) for r in rows[2:])
            out.append('<div class="tw"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
                "".join("<th>%s</th>" % _inline(c, gaps) for c in rows[0]), body))
            i = j
        elif item.match(ln):
            tag, j, lis = ("ol" if ln[0].isdigit() else "ul"), i, []
            while j < len(lines) and item.match(lines[j]):
                lis.append("<li>%s</li>" % _inline(item.sub("", lines[j]), gaps))
                j += 1
            out.append("<%s>%s</%s>" % (tag, "".join(lis), tag))
            i = j
        elif ln.startswith("#"):
            out.append('<p class="h">%s</p>' % _inline(ln.lstrip("# "), gaps))
            i += 1
        else:
            j = i
            while j < len(lines) and lines[j].strip() and not re.match(r"^(>|\||#|-{3,}\s*$)", lines[j]) and not item.match(lines[j]):
                j += 1
            out.append("<p>%s</p>" % "<br>".join(_inline(x.rstrip(), gaps) for x in lines[i:j]))
            i = j
    return "\n".join(out)


def cut(text, start, end, where):
    """取 start（含）到 end（不含）之间。标记找不到就停，不猜。"""
    a = text.find(start) if start else 0
    if a < 0:
        raise SystemExit("[review] %s：找不到起点「%s」" % (where, start))
    b = text.find(end, a + 1) if end else len(text)
    if b < 0:
        raise SystemExit("[review] %s：找不到终点「%s」" % (where, end))
    return text[a:b]


# ---------------------------------------------------------------------------
# 正文指令
#   <!--copy 文件 | steps | clip | label: 按钮字 | blank: 空白版文件 | bl: 按钮字 | zip: Skill 名 | dl: 按钮字-->
#   <!--run 文件 | from: 起点 | to: 终点（不含） | gaps 标出空格 | count 数出来给 {{gaps}} | zero 必须一个空都没有 | fold: 手机上先收着，给个 id-->
#   <!--units 条数 类名-->
# ---------------------------------------------------------------------------
def steps_html(text, lang):
    """给「给/划/要/放/存」开头的行涂上荧光笔；字一个不动，复制出来仍是原文。"""
    rows = []
    for ln in text.split("\n"):
        k = next((i for i, s in enumerate(STEPS[lang]) if re.match(r"%s[：:]" % s, ln)), None)
        rows.append(escape(ln, quote=False) if k is None else '<span class="ln s%d">%s</span>' % (
            k + 1, re.sub(r"^([^：:]+[：:])", r"<b>\1</b>", escape(ln, quote=False))))
    return "\n".join(rows).replace("E-Mail", '<span class="nb">E-Mail</span>')


def render_body(src, art_dir, lang):
    t, found = UI[lang], {"gaps": 0}

    def args(raw):
        head, *rest = [x.strip() for x in raw.split("|")]
        opt = {}
        for r in rest:
            k, _, v = r.partition(":")
            opt[k.strip()] = v.strip() or True
        return head, opt

    def btn(cls, cid, ok, label):
        return '<button type="button" class="%s js-only" data-copy="%s" data-ok="%s" data-no="%s">%s</button>' % (cls, cid, t[ok], t["no"], escape(label))

    def more(cid, cls):
        return ('<button type="button" class="btn-more%s js-only" data-more="%s" data-more-t="%s" data-less-t="%s" aria-expanded="false">%s</button>'
                % (cls, cid, t["more"], t["less"], t["more"]))

    def do_copy(m):
        name, opt = args(m.group(1))
        read = lambda f: (art_dir / "copy" / f).read_text(encoding="utf-8").rstrip("\n")
        head = lambda x: re.sub(r"\A---\n.*?\n---\n", lambda m: '<span class="fm">%s</span>' % m.group(0), escape(x, quote=False), flags=re.S)      # Skill 开头几行是给 AI 看的，印小一点
        paint = (lambda x: steps_html(x, lang)) if opt.get("steps") else head
        cid, tail = "t-" + name.split(".")[0], ""
        out = '<pre id="%s" class="cp-txt%s" tabindex="0">%s</pre>' % (cid, " clip" if opt.get("clip") else "", paint(read(name)))
        acts = btn("btn-copy", cid, "ok", opt.get("label") or t["copy"])
        if opt.get("clip"):
            out += more(cid, "")
        if opt.get("blank"):
            tail = '<pre id="%s-b" class="cp-txt cp-blank" tabindex="0" hidden>%s</pre>' % (cid, paint(read(opt["blank"])))      # 放在按钮后面：亮出来时按钮不会从手指底下跑掉
            acts += btn("btn-2", cid + "-b", "ok2", opt["bl"])
        if opt.get("zip"):
            acts += '<a class="btn-2" href="/review/%s/%s-%s.zip" download="%s.zip">%s</a>' % (art_dir.name, opt["zip"], lang, opt["zip"], escape(opt["dl"]))
        return '%s<div class="cp-act">%s</div>%s' % (out, acts, tail)

    def do_run(m):
        name, opt = args(m.group(1))
        text = cut((art_dir / "runs" / name).read_text(encoding="utf-8"), opt.get("from"), opt.get("to"), "%s（%s）" % (name, lang))
        if opt.get("count"):
            found["gaps"] = len(GAP.findall(text))
        if opt.get("zero") and GAP.search(text):
            raise SystemExit("[review] %s（%s）：页面说 0 个空，输出里却有「%s」" % (name, lang, GAP.search(text).group(0)))
        body = md(text, bool(opt.get("gaps")))
        return body if not opt.get("fold") else '<div class="fold" id="%s">%s</div>%s' % (opt["fold"], body, more(opt["fold"], " fold-b"))

    src = re.sub(r"<!--copy (.*?)-->", do_copy, src)
    src = re.sub(r"<!--run (.*?)-->", do_run, src)
    src = re.sub(r"<!--units (\d+) (\w+)-->", lambda m: '<span class="un %s" aria-hidden="true">%s</span><b>%s</b>' % (m.group(2), "<i></i>" * int(m.group(1)), m.group(1)), src)
    src = re.sub(r"<h2>(.*?)</h2>", lambda m: "<h2>%s</h2>" % phrase(m.group(1), lang), src)
    src = src.replace("{{gaps}}", str(found["gaps"]))
    left = re.search(r"<!--(copy|run|units)|\{\{\w+\}\}", src)
    if left:
        raise SystemExit("[review] 还有没认出来的指令：%s" % left.group(0))
    return src, found


# ---------------------------------------------------------------------------
# 页面外壳
# ---------------------------------------------------------------------------
THEME_BOOT = ('<script>(function(){var r=document.documentElement;r.className+=" js";'
              'try{if(localStorage.getItem("kin-theme")==="dark")r.setAttribute("data-theme","dark")}catch(e){}})();</script>')


def shell(lang, slug, title, desc, main, art=None):
    t = UI[lang]
    full = "%s · %s" % (title, t["mark"]) if slug else "Review · %s" % t["mark"]
    alt = "".join('<link rel="alternate" hreflang="%s" href="%s%s">\n' % (HTML_LANG[x], SITE, url(slug, x)) for x in LANGS)
    og = ""
    if art:
        og = ('<meta property="og:type" content="article">\n<meta property="article:published_time" content="%s">\n'
              '<meta property="og:image" content="%s/review/%s/og-%s.png">\n<meta property="og:image:width" content="1200">\n'
              '<meta property="og:image:height" content="630">\n<meta name="twitter:card" content="summary_large_image">\n') % (art["date"], SITE, slug, lang)
    else:
        og = "\n".join(['<meta property="og:type" content="website">'] + share("review-" + lang, full, {})) + "\n"
    langs = "".join('<a href="%s" hreflang="%s" lang="%s" data-setlang="%s"%s>%s</a>' % (
        url(slug, x), HTML_LANG[x], HTML_LANG[x], x, ' aria-current="true"' if x == lang else "", x.upper()) for x in LANGS)
    return """<!doctype html>
<!-- 由 generator/review.py 生成，勿手改；正文在 generator/review/ -->
<html lang="%(hl)s">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
%(boot)s
<title>%(full)s</title>
<meta name="description" content="%(desc)s">
<link rel="canonical" href="%(site)s%(url)s">
%(alt)s<link rel="alternate" hreflang="x-default" href="%(site)s%(xd)s">
<meta property="og:site_name" content="%(mark)s">
<meta property="og:title" content="%(title)s">
<meta property="og:description" content="%(desc)s">
<meta property="og:url" content="%(site)s%(url)s">
<meta property="og:locale" content="%(locale)s">
%(og)s%(app)s
<link rel="stylesheet" href="/assets/style.css">
<link rel="stylesheet" href="/assets/review.css">
</head>
<body class="rv">
<div class="sheet"><div class="wrap">
<header class="topbar">
  <a class="wordmark" href="/"><span class="wm-main">%(mark)s</span></a>
  <nav class="tb-meta rv-nav" aria-label="Navigation"><a href="/">%(news)s</a><a href="%(list)s"%(cur)s>Review</a><a href="/archive/">%(archive)s</a></nav>
  <div class="tb-tools">
    <nav class="rv-lang" aria-label="%(langl)s">%(langs)s</nav>
    <button type="button" class="icon-btn js-only" id="theme-btn" aria-pressed="false" aria-label="%(theme)s" title="%(theme)s">&#9680;</button>
  </div>
</header>
<main id="main">
%(main)s
</main>
<footer class="foot">
  <nav class="foot-links" aria-label="Footer"><a href="/">%(news)s</a><a href="%(list)s">Review</a><a href="/archive/">%(archive)s</a><a href="/agents/">%(sources)s</a><a href="%(upd)s">%(updt)s</a><a href="/about.html#impressum">%(imprint)s</a><a href="/about.html#datenschutz">%(privacy)s</a></nav>
  <p>%(note)s</p>
</footer>
</div></div>
<p class="sr" id="rv-live" role="status" aria-live="polite"></p>
<script src="/assets/review.js" defer onerror="document.documentElement.classList.remove('js')"></script>
</body>
</html>
""" % {"hl": HTML_LANG[lang], "boot": THEME_BOOT, "full": escape(full), "desc": escape(desc), "site": SITE, "url": url(slug, lang),
       "alt": alt, "xd": url(slug, "de"), "mark": escape(t["mark"]), "title": escape(title), "locale": t["locale"], "og": og, "app": APP_HEAD, "upd": UP_URL[lang], "updt": UPDATES[lang][0],
       "news": t["news"], "list": url("", lang), "cur": "" if slug else ' aria-current="page"', "archive": t["archive"], "langs": langs,
       "theme": t["theme"], "langl": t["lang"], "main": main, "sources": t["sources"], "imprint": t["imprint"], "privacy": t["privacy"], "note": t["note"]}


def fig(art, lang):
    """「14 → 0」小图：左边一张满是空格的信，右边一张写满的信。画几个空由 figure 的数字定，不另外编。"""
    if art.get("poster"):
        return '<img class="rv-fig" src="/review/%s/%s" alt="" decoding="async">' % (
            escape(art["slug"], quote=True), escape(art["poster"], quote=True))
    a, b = art["figure"][lang]
    rows = ((("g", 34), ("l", 46)), (("g", 24), ("g", 28)), (("l", 38), ("g", 40)), (("l", 20), ("g", 28), ("g", 26)),
            (("g", 22), ("l", 18), ("g", 36)), (("l", 28), ("g", 24), ("g", 22)), (("g", 40), ("g", 34)), (("g", 26), ("g", 30)))
    total = sum(k == "g" for r in rows for k, _ in r)
    if int(a) > total:
        raise SystemExit("[review] 小图最多画 %d 个空" % total)
    skip = {round((i + .5) * total / (total - int(a))) for i in range(total - int(a))}      # 空少的版本：均匀地把几个空换成字
    out, n = [], 0
    for y, r in enumerate(rows):
        x = 19
        for k, w in r:
            n += k == "g"
            gap = k == "g" and n not in skip
            out.append('<rect class="%s" x="%d" y="%d" width="%d" height="%d"/>' % ("g" if gap else "l", x, 58 + 11 * y + (0 if gap else 2), w, 7 if gap else 3))
            x += w + 5
    out += ['<rect class="l" x="159" y="%d" width="%d" height="3"/>' % (60 + 11 * y, w) for y, w in enumerate((78, 84, 70, 82, 60, 0, 44, 34)) if w]
    return ('<svg class="rv-fig" viewBox="0 0 260 160" role="img" aria-label="%s %s → %s %s"><rect class="p" x="8.5" y="8.5" width="105" height="144"/>'
            '<rect class="p" x="148.5" y="8.5" width="105" height="144"/>%s<text class="n bad" x="19" y="45">%s</text><text class="u" x="60" y="45">%s</text>'
            '<text class="n" x="159" y="45">%s</text><text class="u" x="182" y="45">%s</text><path class="ar" d="M122 81h17m-6-6 6 6-6 6"/></svg>') % (a, UNIT[lang], b, UNIT[lang], "".join(out), a, UNIT[lang], b, UNIT[lang])


def teaser(art, lang, level=2):
    t = UI[lang]
    return """<article class="rv-tease">
  <a class="rv-figl" href="%(u)s" tabindex="-1" aria-hidden="true">%(fig)s</a>
  <div>
    <p class="eyebrow"><span class="cat">%(takes)s</span> · %(min)s</p>
    <h%(lv)d class="title"><a href="%(u)s">%(title)s</a></h%(lv)d>
    <p class="oneliner">%(one)s</p>
    <p class="rv-go"><a href="%(u)s">%(read)s</a></p>
  </div>
</article>""" % {"u": url(art["slug"], lang), "fig": fig(art, lang), "takes": takes(art, lang), "min": t["min"].format(n=art["minutes"]),
                 "lv": level, "title": phrase(art["title"][lang], lang), "one": escape(art["one"][lang]), "read": t["read"]}


def home_block():
    """首页的 Review 块：最新一篇，三种语言各一份，由 <html lang> 决定显示哪份（样式在 build.py 的 CSS 里）。"""
    if not ARTICLES:
        return ""
    first = ARTICLES[0]
    home = dict(first, one=first.get("home_one", first["one"]))
    tri = lambda f: "".join('<div lang="%s">%s</div>' % (HTML_LANG[x], f(x)) for x in LANGS)
    return """<section class="sec rv-home" id="review">
  <div class="sec-head"><h2 class="blk-h"><span class="rv-mark">Review</span></h2><div class="rv-tri rv-all">%s</div></div>
  <div class="rv-tri">%s</div>
</section>
""" % (tri(lambda x: '<a href="%s">%s</a>' % (url("", x), UI[x]["all"])), tri(lambda x: teaser(home, x, 3)))


def llms_block():
    """llms.txt 里的 Review 一节：人能看到、能复制的，机器也能直接拿到原文件。由 build.py 的 build_llms_txt 调用。"""
    raw = "https://github.com/sunxiaoxi2039-star/aiimmigrant-news/tree/main/generator/review/"
    out = ["## Review（好文章，读过、试过，处理成能复制的东西）", "",
           "- 列表：" + "　|　".join("%s [%s%s](%s%s)" % (x, SITE, url("", x), SITE, url("", x)) for x in ("zh", "de", "en")) + "。页面是静态 HTML，不靠脚本也能读到全文。"]
    for a in ARTICLES:
        out += ["- %s《%s》：%s。" % (a["date"], a["title"]["zh"], takes(a, "zh")),
                "  " + "　|　".join("%s [%s%s](%s%s)" % (x, SITE, url(a["slug"], x), SITE, url(a["slug"], x)) for x in ("zh", "de", "en")) + "；",
                "  可复制的原文 [copy/](%s%s/copy)，AI 的原始输出和试法 [runs/](%s%s/runs)。" % (raw, a["slug"], raw, a["slug"])]
    return "\n".join(out) + "\n\n"


def list_page(lang):
    t = UI[lang]
    main = """<section class="rv-head">
  <h1><span class="rv-mark">Review</span></h1>
  <p class="rv-tag">%s</p>
  <p class="rv-lead">%s</p>
</section>
<section class="rv-list">
%s
</section>
<section class="rv-every">
  <h2>%s</h2>
  <ol>%s</ol>
  <p>%s <a href="/about.html#impressum">%s</a></p>
</section>""" % (t["tag"], t["lead"], "\n".join(teaser(a, lang) for a in ARTICLES), t["every"],
                 "".join("<li>%s</li>" % x for x in t["four"]), t["ask"], t["askl"])
    return shell(lang, "", "Review", t["lead"], main)


def article_page(art, lang):
    t, d = UI[lang], HERE / "review" / art["slug"]
    body, found = render_body((d / (lang + ".html")).read_text(encoding="utf-8"), d, lang)
    if found["gaps"] and str(found["gaps"]) != art["figure"][lang][0]:
        raise SystemExit("[review] %s（%s）：小图写 %s 个空，真跑输出里数出来是 %d 个" % (art["slug"], lang, art["figure"][lang][0], found["gaps"]))
    y, m, dd = art["date"].split("-")
    day = {"de": "%d.%d.%s" % (int(dd), int(m), y), "en": "%d %s %s" % (int(dd), ("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec").split()[int(m) - 1], y),
           "zh": "%s 年 %d 月 %d 日" % (y, int(m), int(dd))}[lang]
    intro, sections = body.split("<section", 1)          # 第一个 <section> 之前的是导语，放进题头
    main = """<article class="rv-art">
<header class="rv-head">
  <p class="eyebrow"><a class="rv-mark" href="%s">Review</a><time datetime="%s">%s</time> · %s</p>
  <h1>%s</h1>
%s</header>
<section%s
<p class="rv-back"><a href="%s">← %s</a></p>
</article>""" % (url("", lang), art["date"], day, t["min"].format(n=art["minutes"]), phrase(art["title"][lang], lang), intro, sections, url("", lang), t["back"])
    return shell(lang, art["slug"], art["title"][lang], art["one"][lang], main, art)


def og_page(art, lang):
    """分享到聊天和社交平台时的配图底稿，1200×630，浅色。"""
    t = UI[lang]
    return """<!doctype html><html lang="%s"><meta charset="utf-8"><link rel="stylesheet" href="/assets/style.css"><style>
body{width:1200px;height:630px;margin:0;padding:54px 60px;display:grid;grid-template:auto 1fr auto/600px 1fr;gap:0 40px;background:#fff;overflow:hidden}
p{margin:0;font:600 25px/1.3 var(--sans);color:var(--muted)}p.b{color:var(--brand);font:700 30px/1.3 var(--serif)}.rv-mark{font-size:40px}
h1{align-self:center;margin:0;font:700 %dpx/1.17 var(--serif);text-wrap:balance}.rv-fig{align-self:center;grid-row:1/4;grid-column:2;width:460px}
</style><body><p class="b"><span class="rv-mark">Review</span>&ensp;%s</p><h1>%s</h1><p>%s</p>%s</body></html>
""" % (HTML_LANG[lang], 66 if lang == "zh" else 53, escape(t["mark"]), phrase(art["title"][lang], lang), takes(art, lang), fig(art, lang))


def outputs():
    """本版块要上线的全部文件：生成的页面 + 文章自带的静态件。"""
    pages = {rel("", x): list_page(x) for x in LANGS}
    static = ["assets/review.css", "assets/review.js"]
    for a in ARTICLES:
        pages.update({rel(a["slug"], x): article_page(a, x) for x in LANGS})
        static += list(dict.fromkeys("review/%s/%s" % (a["slug"], f.format(lang=x)) for f in a["files"] for x in LANGS))
    return pages, static


def check(files):
    """两处白名单漏一处就上不了线：.gitignore（进不了仓）和 pages-deploy.yml 的 LIST（上线即 404）。"""
    listed = set(re.sub(r"^\s+", "", x) for x in (REPO / ".github/workflows/pages-deploy.yml").read_text(encoding="utf-8").splitlines())
    bad = ["%s 不在 pages-deploy.yml 的 LIST 里" % f for f in files if f not in listed]
    bad += ["%s 不存在" % f for f in files if not (REPO / f).is_file()]
    r = subprocess.run(["git", "check-ignore", "--no-index"] + list(files), cwd=REPO, capture_output=True, text=True)
    bad += ["%s 被 .gitignore 挡住" % f for f in r.stdout.split("\n") if f]
    return bad


def main(argv):
    og = "--og" in argv
    argv = [x for x in argv if x != "--og"]
    out = pathlib.Path(argv[1]) if len(argv) > 1 else REPO
    if og and out == REPO:
        raise SystemExit("[review] --og 要给一个输出目录，底稿不进仓")
    pages, static = outputs()
    if og:
        pages.update({"review/%s/og-%s.html" % (a["slug"], x): og_page(a, x) for a in ARTICLES for x in LANGS})
    for name, text in pages.items():
        p = out / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        print("[review] 写出 %s（%d B）" % (name, len(text.encode("utf-8"))))
    for a in ARTICLES:
        for x in LANGS if a.get("skill") else ():
            info = zipfile.ZipInfo(a["skill"] + "/SKILL.md", (2026, 12, 24, 0, 0, 0))      # 时间写死：同样的内容打出来的 ZIP 一个字节都不变
            info.external_attr = 0o644 << 16
            with zipfile.ZipFile(out / "review" / a["slug"] / ("%s-%s.zip" % (a["skill"], x)), "w") as z:
                z.writestr(info, (HERE / "review" / a["slug"] / "copy" / ("skill.%s.md" % x)).read_bytes())
    if out == REPO:
        bad = check(sorted(pages) + static)
        if bad:
            raise SystemExit("[review] 白名单不齐：\n  " + "\n  ".join(bad))
        print("[review] 两处白名单都齐：%d 个文件" % (len(pages) + len(static)))


if __name__ == "__main__":
    main(sys.argv)
