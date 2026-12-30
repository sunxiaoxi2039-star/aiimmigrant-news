#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新网站的测试：在临时目录里拿一份拷贝真跑，不碰仓里的文件。python3 新站/单元测试.py（约二十秒）"""
import json, pathlib, re, shutil, subprocess, sys, tempfile
import xml.dom.minidom as dom

HIER = pathlib.Path(__file__).resolve().parent
REPO = HIER.parent
n = {"过": 0, "不过": 0}


def check(was, ok, mehr=""):
    n["过" if ok else "不过"] += 1
    if not ok:
        print(f"不过 | {was} {str(mehr)[:300]}")


def lauf(r, *a, stdin=None):
    x = subprocess.run([sys.executable, "-B", *map(str, a)], cwd=r, capture_output=True, text=True, input=stdin)
    return x.returncode, x.stdout + x.stderr


def summen(d):
    return {str(p.relative_to(d)): p.read_bytes() for p in d.rglob("*") if p.is_file()}


with tempfile.TemporaryDirectory() as t:
    t = pathlib.Path(t)
    r = t / "仓"
    shutil.copytree(REPO, r, ignore=shutil.ignore_patterns(".git", "__pycache__", "docs"))
    A, live = r / "新站/成品", json.loads((r / "新站/当天/daten.json").read_text(encoding="utf-8"))
    lead = live["heute"]["aufmacher"]["id"]

    def paket(name, aendern=lambda D: None):
        p = t / name
        p.mkdir()
        D = json.loads(json.dumps(live))
        aendern(D)
        (p / "daten.json").write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8")
        return p

    # 没有新的一包：照上一包重出，一个字不变
    vor = summen(A)
    rc, aus = lauf(r, "新站/出站.py")
    check("没有新消息：照上一包重出，不拦", rc == 0, aus)
    check("重出以后一字不差", summen(A) == vor, [k for k, v in summen(A).items() if vor.get(k) != v][:5])

    # 每页都读得到字，不靠脚本
    for s, o in (("de", ""), ("zh", "zh/"), ("en", "en/")):
        h = (A / o / "index.html").read_text(encoding="utf-8")
        nackt = re.sub(r"<script.*?</script>|<[^>]+>|[\s\u00ad\u200b\u2060]", "", h, flags=re.S)
        soll = re.sub(r"\s", "", live["heute"]["aufmacher"]["titel"][s]).replace("&", "&amp;")
        check(f"首页 {s}：头条标题直接写在网页里", soll in nackt)
        check(f"首页 {s}：语言、canonical、三种语言互指", f'<link rel="canonical" href="https://news.aiimmigrant.de/{o}">' in h and h.count('rel="alternate" hreflang=') == 4)
        check(f"首页 {s}：有记号，核对线上要用", '<meta name="stand"' in h)
        a = (A / o / "n" / lead / "index.html").read_text(encoding="utf-8")
        check(f"新闻页 {s}：标题、配图、分享图、结构化数据", soll in re.sub(r"<script.*?</script>|<[^>]+>|[\s\u00ad\u200b\u2060]", "", a, flags=re.S) and 'property="og:image" content="https://news.aiimmigrant.de/haus/og/' in a and '"NewsArticle"' in a)
        check(f"新闻页 {s}：一条新闻只有一个大标题", a.count("<h1") == 1)
        for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', a + h, re.S):
            json.loads(x)
    fremd = set()
    for p in list(A.glob("**/index.html")) + [A / "about.html", A / "404.html"]:
        h = p.read_text(encoding="utf-8")
        fremd |= {x for x in re.findall(r'<(?:script|img|link rel="(?:stylesheet|preload|icon)")[^>]+(?:src|href)="(https?:[^"]+)"', h)}
    check("没有一页从别的网站取脚本、图、字体", not fremd, list(fremd)[:3])
    kaputt = set()
    da = summen(A)
    for p in A.glob("**/index.html"):
        for x in set(re.findall(r'(?:href|src)="(/[^"#?]*)', p.read_text(encoding="utf-8"))):
            k = x[1:] + ("index.html" if x.endswith("/") else "")
            if k not in da and not (r / k).is_file():
                kaputt.add(x)
    check("站内链接全都有", not kaputt, sorted(kaputt)[:5])
    sm = dom.parse(str(A / "sitemap.xml"))
    locs = [x.firstChild.data for x in sm.getElementsByTagName("loc")]
    check("sitemap：没有重复，网页都真的有", len(locs) == len(set(locs)) and all((A / u.split("de/", 1)[1] / "index.html").is_file() for u in locs if "/n/" in u))
    check("sitemap：老站的页都还在", all(any(x in u for u in locs) for x in ("/archive/", "/review/", "/agents/", "/updates/", "/about.html")))
    def bloecke(p):
        k = re.search(r"<main[^>]*>(.*?)</main>", p.read_text(encoding="utf-8"), re.S)[1]
        return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m[2])).strip() for m in re.finditer(r"<(h2|p|li)\b[^>]*>(.*?)</\1>", k, re.S)]
    for f in ("about.html", "zh/about.html", "en/about.html"):
        neu = bloecke(A / f)
        check(f"关于页 {f}：站主信息、隐私一段不少", all(b in neu for b in bloecke(r / "about.html")), [b for b in bloecke(r / "about.html") if b not in neu][:2])

    # 缺图、缺译文
    def mangel(D):
        for l in (D["heute"]["aufmacher"], *D["europa"]["meldungen"], *(x["meldung"] for x in D["hitze"]["top10"])):
            if l["id"] == lead:
                l["titel"]["en"] = ""
                if l.get("foto"):
                    l["foto"]["图"]["文件"] = "bild/gibts-nicht.jpg"
    rc, aus = lauf(r, "新站/出站.py", "--包", paket("缺", mangel))
    en = (A / "en/n" / lead / "index.html").read_text(encoding="utf-8")
    check("没配到图、少一种译文：照样出，只提醒", rc == 0 and "没有照片" in aus and "少了译文" in aus, aus)
    check("少译文的标题用另一种语言顶上，不留空", re.search(r'<h1[^>]*class="titel">\s*\S', en) and "<title> ·" not in en)
    check("没图的那条不留坏图", "gibts-nicht" not in en + (A / "en/index.html").read_text(encoding="utf-8"))
    def teilkarten():
        return json.loads((r / "新站/当天/分享图.json").read_text(encoding="utf-8"))
    ohne_foto = teilkarten()
    alt_png = [f"{lead}-{s}.png" for s in ("de", "zh", "en")]
    check("没图时会给三种语言各画一张分享卡", all(k in ohne_foto and (A / "haus/og" / k).is_file() for k in alt_png))

    # 一条新闻都没有的一包
    vorher = (A / "zh/index.html").read_bytes()
    rc, aus = lauf(r, "新站/出站.py", "--包", paket("空", lambda D: D["heute"].update(aufmacher=None, wichtig=[], zeitleiste=[])))
    check("当天一条都没有：首页留着上一版，不拦", rc == 0 and (A / "zh/index.html").read_bytes() == vorher and "留着上一版" in aus, aus)

    # 只有头条
    rc, aus = lauf(r, "新站/出站.py", "--包", paket("少", lambda D: D["heute"].update(wichtig=[], zeitleiste=[], anzahl=1, reihenfolge=[lead])))
    check("当天只有一条：照样出", rc == 0, aus)
    if live["heute"]["aufmacher"].get("foto"):
        mit_foto = teilkarten()
        check("后来补了照片，旧分享卡的三个网址仍有图", all(k in mit_foto and (A / "haus/og" / k).read_bytes().startswith(b"\x89PNG") for k in alt_png))
        check("英文标题补齐后，旧地址下的分享卡重新绘制", mit_foto.get(alt_png[-1]) != ohne_foto.get(alt_png[-1]))
        check("补图后新分享使用照片", all(f'/haus/og/{lead}.jpg?v=' in (A / o / "n" / lead / "index.html").read_text(encoding="utf-8") for o in ("", "zh", "en")))

    # 第二天：昨天的新闻网页还在
    rest = [m["id"] for m in live["heute"]["zeitleiste"]]
    def morgen(D):
        weg = set(rest)
        D["heute"].update(zeitleiste=[], reihenfolge=[i for i in D["heute"]["reihenfolge"] if i not in weg])
        D["europa"]["meldungen"] = [m for m in D["europa"]["meldungen"] if m["id"] not in weg]
        D["hitze"]["top10"] = [x for x in D["hitze"]["top10"] if x["meldung"]["id"] not in weg]
    p = paket("明天", morgen)
    rc, aus = lauf(r, "新站/出站.py", "--包", p)
    check("今天的新闻明天下了首页，网页还打得开", rc == 0 and rest and all((A / "zh/n" / i / "index.html").is_file() for i in rest), aus)

    # 撤下
    rc, aus = lauf(r, "新站/出站.py", "--撤下", lead)
    check("还在首页上的不让直接撤", rc == 1 and (A / "n" / lead).is_dir(), aus)
    rc, aus = lauf(r, "新站/出站.py", "--撤下", rest[0])
    check("撤下一条：三种语言的网页、sitemap 都没了", rc == 0 and not any((A / o / "n" / rest[0]).exists() for o in ("", "zh", "en")) and rest[0] + "/" not in (A / "sitemap.xml").read_text(encoding="utf-8"), aus)
    rc, aus = lauf(r, "新站/出站.py", "--包", paket("又来"))
    check("撤下过的又混进来：拦住并说是哪条", rc == 1 and rest[0] in aus, aus)

    # 开关
    alt = {f: (r / f).read_bytes() for f in ("index.html", "404.html", "about.html", "sitemap.xml", "robots.txt")}
    (r / "新站/开关.txt").write_text("还没上\n", encoding="utf-8")
    rc, aus = lauf(r, "新站/部署.py", "试", t / "s0")
    check("还没上：和老站一字不差，一个文件不多", rc == 0 and not (t / "s0/haus").exists() and all((t / "s0" / f).read_bytes() == b for f, b in alt.items()), aus)
    s0 = summen(t / "s0")
    lauf(r, "新站/部署.py", "开关", "新")
    rc, aus = lauf(r, "新站/部署.py", "试", t / "s1")
    s1 = summen(t / "s1")
    check("新：首页是新的", rc == 0 and s1["index.html"] == (A / "index.html").read_bytes(), aus)
    ersetzt = {"index.html", "404.html", "about.html", "sitemap.xml", "robots.txt"}
    check("新：老站的文件一个不少，除了换掉的五个都一字不差", all(k in s1 and (k in ersetzt or s1[k] == v) for k, v in s0.items()), [k for k, v in s0.items() if s1.get(k) != v])
    lauf(r, "新站/部署.py", "开关", "旧")
    rc, aus = lauf(r, "新站/部署.py", "试", t / "s2")
    s2 = summen(t / "s2")
    check("旧：老站的每个文件一字不差地回来", rc == 0 and all(s2.get(k) == v for k, v in s0.items()), [k for k, v in s0.items() if s2.get(k) != v])
    check("旧：给出去的新闻网页留着，/zh/ 转回老首页", any(k.startswith("zh/n/") for k in s2) and "/?lang=zh" in s2["zh/index.html"].decode())
    (r / "新站/开关.txt").write_text("也许\n", encoding="utf-8")
    rc, aus = lauf(r, "新站/部署.py", "试", t / "s3")
    check("开关写了不认识的字：停", rc != 0 and "只认" in aus, aus)
    (r / "新站/开关.txt").write_text("新\n", encoding="utf-8")
    (A / "favicon.ico").unlink()
    rc, aus = lauf(r, "新站/部署.py", "试", t / "s4")
    check("名单上的文件少了：停", rc != 0 and "favicon.ico" in aus, aus)

print(f"新站：{n['过']} 过，{n['不过']} 不过")
sys.exit(1 if n["不过"] else 0)
