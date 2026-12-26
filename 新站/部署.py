#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""部署时把新网站盖到 _site 上。盖不盖看 新站/开关.txt 的第一行。
    python3 新站/部署.py 开关              看现在是哪个
    python3 新站/部署.py 开关 新|旧        换过去（只改那一个文件；提交、推送以后才生效）
    python3 新站/部署.py 铺 _site <名单    pages-deploy.yml 用：名单就是那里 NEU 一段，从标准输入读
    python3 新站/部署.py 试 目录           在本机照 pages-deploy.yml 的步骤装一遍，和推上去以后网上的一样
还没上：什么都不铺，网站和以前逐字节一样。
新：    新网站盖上去；老网址（往期、接口、订阅、Review 等）原样都在。
旧：    首页、404、sitemap 用老的。给出去的新闻网页、图留着；/zh/、/en/ 转回老首页的那种语言。
"""
import pathlib, re, shutil, sys

HIER = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))
WERTE = ("还没上", "新", "旧")
UMLEITEN = '<!doctype html><html lang="{h}"><meta charset="utf-8"><title>AI</title><link rel="canonical" href="https://news.aiimmigrant.de/?lang={s}"><meta http-equiv="refresh" content="0;url=/?lang={s}"><a href="/?lang={s}">news.aiimmigrant.de</a></html>\n'


def halt(x):
    print("::error::" + x, file=sys.stderr)
    sys.exit(1)


def stand():
    p = HIER / "开关.txt"
    w = p.read_text(encoding="utf-8").lstrip("\ufeff").split("\n")[0].strip() if p.is_file() else "还没上"
    if w not in WERTE:
        halt(f"新站/开关.txt 第一行是「{w}」，只认：{'、'.join(WERTE)}")
    return w


def liste(text, marke):
    m = re.search(rf"<<'{marke}'\n(.*?)\n *{marke}\n", text, re.S)
    return [x for x in map(str.strip, m[1].split("\n")) if x and not x.startswith("#")] if m else []


def lege(ziel, namen):
    """名单上的才铺。名单上有、成品里没有，就停：网上留着上一版。"""
    import importlib
    E = importlib.import_module("出站").ENDUNGEN
    w, q = stand(), HIER / "成品"
    print(f"开关：{w}")
    if w == "还没上":
        return 0
    paare = []
    for n in namen:
        if n.endswith("/"):
            if n not in E:
                halt(f"名单里的 {n} 没写在 出站.py 的 ENDUNGEN 里")
            l = [p for p in sorted((q / n).rglob("*")) if p.is_file() and p.suffix in E[n] and not p.name.startswith(".")]
            if not l:
                halt(f"新站/成品/{n} 是空的")
            paare += [(p, p.relative_to(q)) for p in l]
        elif (q / n).is_file():
            paare.append((q / n, pathlib.Path(n)))
        else:
            halt(f"新站/成品/{n} 不存在")
    if w == "旧":
        bleibt = {"about.html", "404.html", "index.html", "sitemap.xml", "robots.txt", "zh/index.html", "en/index.html", "zh/about.html", "en/about.html"}
        paare = [(p, n) for p, n in paare if str(n) not in bleibt]
    for p, n in paare:
        (ziel / n).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(p, ziel / n)
    if w == "旧":
        for s, h in (("zh", "zh-CN"), ("en", "en")):
            (ziel / s).mkdir(exist_ok=True)
            (ziel / s / "index.html").write_text(UMLEITEN.format(s=s, h=h), encoding="utf-8")
            (ziel / s / "about.html").write_text(UMLEITEN.format(s=s, h=h).replace(f"/?lang={s}", "/about.html"), encoding="utf-8")
    print(f"铺上 {len(paare)} 个文件")
    return len(paare)


def versuch(ziel):
    repo = HIER.parent
    yml = (repo / ".github/workflows/pages-deploy.yml").read_text(encoding="utf-8")
    if ziel.exists() and any(ziel.iterdir()):
        halt(f"{ziel} 不是空的，换一个目录")
    for f in liste(yml, "LIST") or halt("pages-deploy.yml 里没找到 LIST"):
        if not (repo / f).is_file():
            halt(f"白名单文件不存在: {f}")
        (ziel / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(repo / f, ziel / f)
    lege(ziel, liste(yml, "NEU") or halt("pages-deploy.yml 里没找到 NEU"))
    # 产物闸，和工作流里那一步一样
    for d in ("引擎", "雷达", "generator", "新站", "data/引擎产物", "data/雷达", ".github", ".git"):
        if (ziel / d).exists():
            halt(f"越界目录进了站点: {d}")
    import base64
    boese, marke = re.compile(rb"/(?:Users/[A-Za-z0-9_-]+|Volumes/|home/[a-z])"), base64.b64decode("YWlob3Q=")
    for p in ziel.rglob("*"):
        if p.is_file():
            b = p.read_bytes()
            if b"\0" not in b[:8000] and (boese.search(b) or marke in b.lower()):
                halt(f"产物闸：{p.relative_to(ziel)} 里有不该上网的字")
    print(f"装好了：{sum(p.is_file() for p in ziel.rglob('*'))} 个文件")


def main(a):
    if a[:1] == ["开关"]:
        if len(a) > 1:
            if a[1] not in ("新", "旧"):
                halt("开关只有 新、旧")
            if a[1] == "新" and not (HIER / "成品/index.html").is_file():
                halt("还没有成品，先跑 出站.py")
            p = HIER / "开关.txt"
            rest = p.read_text(encoding="utf-8").split("\n", 1)[1] if p.is_file() else ""
            p.write_text(a[1] + "\n" + rest, encoding="utf-8")
        print("开关：" + stand())
    elif a[:1] == ["铺"] and len(a) == 2:
        lege(pathlib.Path(a[1]), [x for x in map(str.strip, sys.stdin.read().split("\n")) if x and not x.startswith("#")])
    elif a[:1] == ["试"] and len(a) == 2:
        versuch(pathlib.Path(a[1]))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
