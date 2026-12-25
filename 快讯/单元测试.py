#!/usr/bin/env python3
# 每小时快讯的单元测试。假网站、假 gh、本机起的假远端，不连外网，不碰真的数据分支。
# 跑法：python3 快讯/单元测试.py      一分钟左右
import base64, contextlib, importlib.util, io, json, os, pathlib, re, runpy, shutil, stat, subprocess, sys, tempfile, time, types
import xml.etree.ElementTree as ET
from collections import Counter, namedtuple
from datetime import timedelta

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = load(REPO / "雷达/单元测试.py", "雷达单元测试")              # 假网站、假订阅源、对错怎么记，都用它的
section, check, git, rss, atom = T.section, T.check, T.git, T.rss, T.atom
K = load(HERE / "快讯.py", "快讯")
NOW = T.NOW
H = lambda n: timedelta(hours=n)
SRC = K.BY_FEED["heise"]
at = lambda src: f"https://www.{src.hosts[0]}/news/ein-artikel-123.html"


def why(title, src=SRC, url=None, pub=NOW - H(1), **more):
    return K.why_not(src, title, url or at(src), pub, NOW, **more)


# ---------- 来源 ----------
def test_sources():
    section("来源清单")
    lanes = K.lanes()
    check("点名的每一路，雷达里都有网址", len(lanes) == len(K.SOURCES), [s.feed for s in K.SOURCES if s.feed not in K.FEED_URL])
    check("名字不重复，网址不重复", len({s.feed for s in K.SOURCES}) == len(K.SOURCES) and len({u for _, u in lanes}) == len(lanes))
    check("不走 Google News 检索桥：那里给的不是原文网址", not any("news.google" in u for _, u in lanes))
    check("真名、国家、语言都写了", all(s.name and re.fullmatch("[A-Z]{2}", s.country) and s.lang in ("de", "en", "fr", "es") for s in K.SOURCES))
    check("欧洲的打头", all(s.europa for s in K.SOURCES[:32]) and {"DE", "AT", "CH", "FR", "EU"} <= {s.country for s in K.SOURCES if s.europa})
    check("一家网站最多两路，轮着问", max(Counter(K.radar.site_of(u) for _, u in lanes).values()) == 2)
    check("Handelsblatt 的第二路是科技版，不是满是管理文章的企业版", K.FEED_URL["Handelsblatt-Unternehmen"].endswith("/technologie"), K.FEED_URL["Handelsblatt-Unternehmen"])


# ---------- 解析 ----------
def test_parse():
    section("时间：说不准的当没有")
    good = {"Thu, 24 Dec 2026 12:35:00 +0100": "2026-12-24T11:35:00", "Thu, 24 Dec 2026 12:35:00 GMT": "2026-12-24T12:35:00", "2026-12-24T12:35:00Z": "2026-12-24T12:35:00",
            "2026-12-24T12:35:00+01:00": "2026-12-24T11:35:00", "Fri, 24 Jul 2026 12:35:00 CEST": "2026-07-24T10:35:00", "Thu, 24 Dec 2026 12:35:00 MEZ": "2026-12-24T11:35:00",
            "2026-12-24T12:35:00.123Z": "2026-12-24T12:35:00", "Thu, 24 Dec 2026 12:35:00 +01:00": "2026-12-24T11:35:00", "24 Dec 2026 07:35 EST": "2026-12-24T12:35:00",
            "Thu, 24 Dec 2026 12:35:00 -0000": "2026-12-24T12:35:00"}
    for raw, want in good.items():
        check(raw, K.sure_date(raw).startswith(want) and K.sure_date(raw).endswith("+00:00"), K.sure_date(raw))
    for raw in ("", None, "2026-12-24", "2026-12-24T12:35:00", "Thu, 24 Dec 2026 00:00:00 GMT", "Thu, 24 Dec 2026", "Thu, 24 Dec 2026 12:35:00", "Thu, 24 Dec 2026 12:35:00 XYZ",
                "Thu, 24 Dec 2026 12:35:00 GMT+1", "24.12.2026 12:35", "vor 5 Minuten", "Thu, 99 Dec 2026 12:35:00 GMT", "0001-01-01T00:30:00+01:00"):
        check(f"说不准：{raw!r}", K.sure_date(raw) == "", K.sure_date(raw))

    section("标题：代码当文字，看不见的字符不要")
    for raw, want in {
        "KI &amp;amp; Recht": "KI & Recht", "<![CDATA[KI <b>im</b> Alltag]]>": "KI im Alltag", "Zeile eins<br/>Zeile zwei": "Zeile eins Zeile zwei",
        "KI <script>alert(1)</script> greift an": "KI <script>alert(1)</script> greift an", "KI &lt;img src=x onerror=alert(1)&gt;": "KI <img src=x onerror=alert(1)>",
        "Künst\u00adliche In\u200btelli\u200dgenz": "Künstliche Intelligenz", "KI \u202egnp.exe\u202c kommt": "KI gnp.exe kommt", "  KI\n\tund\u00a0 Schule ": "KI und Schule",
        "K" + "\u0336" * 9 + "I ist da": "K\u0336\u0336I ist da", "KI\x00\x08 im Kino": "KI im Kino", "Ku\u0308nstliche Intelligenz": "Künstliche Intelligenz",
    }.items():
        check(f"{want[:40]}", K.words(raw) == want, K.words(raw))

    section("网址：去掉跟踪参数，拼不出正经网址的不要")
    for raw, want in {
        "https://www.heise.de/news/x-1.html?wt_mc=rss.red&utm_source=rss#kommentare": "https://www.heise.de/news/x-1.html", "https://a.example/?id=5&amp;utm_medium=x": "https://a.example/?id=5",
        "HTTPS://WWW.Heise.de/News/X": "https://www.heise.de/News/X", "javascript:alert(1)": "", "data:text/html,x": "", "//heise.de/x": "", "https://user:pw" + "@heise.de/x": "",
        "https://heise.de:8080/x": "", 'https://heise.de/x"onmouseover=1': "", "https://heise.de/x y": "", "https://heise.de/ä": "", "ftp://heise.de/x": "", "": "",
    }.items():
        check(raw[:60] or "（空的）", K.clean_url(raw) == want, K.clean_url(raw))

    section("订阅源：两种格式、缺胳膊少腿的")
    rows = K.read_feed("heise", rss([("KI &amp; Recht", "https://www.heise.de/news/a-1.html?wt_mc=rss", 2, "Vorspann")]))
    check("RSS", rows[0]["title"] == "KI & Recht" and rows[0]["url"] == "https://www.heise.de/news/a-1.html" and rows[0]["pub"] == NOW - H(2) and "Vorspann" in rows[0]["lead"], rows)
    two = f"""<feed><entry><title>KI eins</title><link rel="self" href="https://www.heise.de/api/1"/><link rel="alternate" type="text/html" href="https://www.heise.de/news/b-2.html"/>
        <updated>{(NOW - H(1)).isoformat()}</updated><published>{(NOW - H(5)).isoformat()}</published><category term="Künstliche Intelligenz"/></entry></feed>"""
    row = K.read_feed("heise", two)[0]
    check("Atom：取指向文章的链接，认发布时间不认更新时间，看得出归在 AI 栏", row["url"].endswith("/b-2.html") and row["pub"] == NOW - H(5) and row["filed"], row)
    row = K.read_feed("TNW", rss([("AI x", "", 1)]).replace("<link></link>", "<guid>https://thenextweb.com/news/c-3</guid>"))[0]
    check("只在 guid 里写网址的", row["url"] == "https://thenextweb.com/news/c-3", row)
    row = K.read_feed("heise", rss([("KI ohne Zeit", at(SRC), None)]))[0]
    check("没写时间的：时间是空的，不拿现在顶", row["pub"] is None, row)
    paid = K.read_feed("Tech.eu", rss([("AI startup raises funds", "https://tech.eu/2026/12/24/x/", 1)]).replace("</item>", "<category><![CDATA[Sponsored]]></category></item>"))[0]
    check("这家自己标了是广告的，看得出来", paid["paid"] and not row["paid"])
    check("付费墙记号不算标题", K.read_feed("Golem", rss([("(g+) KI im Büro: Was sich ändert", at(K.BY_FEED["Golem"]), 1)]))[0]["title"] == "KI im Büro: Was sich ändert")
    full = rss([(f"KI Meldung {i}", f"https://www.heise.de/news/{i}.html", i) for i in range(5)])
    for name, text in {"半截": full[:len(full) // 2], "一条都没有": rss([]), "打开是网页": "<!doctype html><html><body>Bitte Cookies akzeptieren</body></html>", "空的": "", "是 JSON": '{"error": 1}'}.items():
        try:
            got = K.read_feed("heise", text)
        except ValueError as e:
            got = e
        check(f"{name}：这一家这一轮不算", isinstance(got, ValueError), got)


# ---------- 把关 ----------
YES = """KI-Assistenten dürfen keine Behördenanträge stellen
OpenAI cuts its valuation target as it nears a $30bn round
Österreich reguliert KI – mit vielen Behörden
Anthropic’s AI models could get better at evading oversight, safety researchers warn
Its next AI model is almost ready, says new lab chief
Google tests new ads in AI answers as fewer people click, WSJ reports
Bewerbungsgespräch mit KI: Satiriker antwortet nur Unsinn – und besteht trotzdem
Werbung in KI-Antworten: Google testet neue Formate
KI-Boom: Nvidia verdient so viel wie nie
AI layoffs could deprive the UK of enough tax to pay all the bills
Sprachmodelle im Test: Warum gute Noten wenig sagen
Fehlkonfiguration im Test: KI-Agent greift auf drei echte Firmen zu
Radlader fährt auf zwei Rädern: Wie KI einem Baufahrzeug Tricks beibringt
Stellenanzeigen verraten Apples Pläne für KI-Brillen
Weiterbildungslücke: KI überfordert Betriebe
Dax-Konzern: SAP will französischen KI-Spezialisten Pigment übernehmen
Anthropic ends discounts for heavy users
Google Flow: Was der KI-Agent jetzt für dich erledigen kann
KI-Experten warnen vor Kontrollverlust
KI-Expertin: KI ersetzt keine Ärzte"""
# 标题里没有 AI 两个字，说的却是 AI 圈的大事：一条都不许漏
BIG = """Wettbewerb: EU-Kommission prüft Nvidias Milliardenübernahme von Hugging Face
EU prüft Nvidias Übernahme von Hugging Face
Hugging Face gehackt: Millionen Zugangsdaten offen
Autonomes Fahren: Robotaxis rollen bald durch Berlin
Robotaxis: Autonome Testfahrten in Berlin ab Frühjahr geplant
Audi darf autonome Systeme auf Autobahn testen
Digitaler Omnibus: EU-Parlament stimmt für Aufschub
EU verschiebt Hochrisiko-Regeln um zwei Jahre
EU fördert fünf Gigafactories
Bundesregierung plant Kooperation mit US-Chiphersteller Nvidia
Nvidia-Chef Jensen Huang tritt ab
Rätsel um Jensen Huangs Nachfolge: Nvidia schweigt
ASML darf keine Maschinen mehr nach China liefern
Niederlande: Verkaufsverbot für Meta-Brillen, Verarbeitungsverbot für Bilddaten
Schwarz-Gruppe baut Rechenzentrum für elf Milliarden Euro in Lübbenau
Lovable verdreifacht Bewertung auf sechs Milliarden Dollar
Neura Robotics sammelt eine Milliarde Euro ein
Nscale takes its $1B loss to Wall Street
Yoshua Bengio warnt vor Kontrollverlust
Trainingsdaten: Verlage verklagen Meta
Muse speichert intime Details über Familie und Freunde seiner Nutzer
OpenCode 2.1: Ein Coding-Agent, viele Modelle
Oops, our agents hacked someone"""
NO = """广告|Anzeige: KI-Kurse für Einsteiger
广告|[Sponsored] AI for your warehouse, explained
广告|AI Summit brings adoption to Brussels [Sponsored]
广告|Advertorial – Wie KI den Vertrieb verändert
广告|Contenu partenaire : l’IA au service des PME
活动或课程|heise-Angebot: iX-Workshop: KI-Anwendungen angreifen und härten
活动或课程|Webinar: KI im Mittelstand richtig einsetzen
活动或课程|Jetzt anmelden: KI-Konferenz in München
活动或课程|Roundtables: Could AI really kill us all?
活动或课程|German Web Awards 2026: Welche Agenturen prägen das KI-Zeitalter
招聘|KI-Entwickler (m/w/d) in Berlin gesucht
招聘|OpenAI is hiring a head of preparedness
活动或课程|betterCode() Agentic AI Summit: Jetzt noch Vortrag für München einreichen
活动或课程|Minds Mastering Machines: Programm zur KI-Konferenz ist da
活动或课程|Google hosts AI hackathon in Zurich
活动或课程|Das sind die Gewinner beim Hamburg AI Creators Award
招聘|KI-Jobmesse: Stellenangebote für Entwickler
博彩|KI-Tipps für Sportwetten: So gewinnen Sie öfter
博彩|Online-Casino setzt auf KI-Croupiers
博彩|Polymarket bettors think AI bubble will burst
优惠|KI-Notebook zum Bestpreis: 300 Euro Rabatt bei Amazon
优惠|Best AI laptop deals this week
优惠|KI-Smartphone jetzt 40 Prozent günstiger
优惠|Black Friday: Diese KI-Gadgets sind im Angebot
荐股|KI-Aktien dieser drei Versicherer: Aktien dieser Firmen steigen
优惠|Perplexity offers big discounts on its AI plan
荐股|Wie Anleger vom KI-Boom profitieren
荐股|Aktien: KI-Werte geben zum Handelsstart nach
荐股|Nikkei und Kospi: KI-Sorgen drücken Asiens Börsen
汇总，不是一条新闻|KI-Update kompakt: Kill Switch, neue Modelle, Mobilfunk
汇总，不是一条新闻|KI-Podcast: Die Woche im Rückblick
汇总，不是一条新闻|Passkeys schlagen KI: Was Entwickler 2026 am liebsten gelesen haben
汇总，不是一条新闻|Dienstag: OpenAI beschränkt Zugang, AT&T zahlt Millionen
攻略或清单，不是新闻|5 Dinge, die du diese Woche wissen musst: KI und mehr
汇总，不是一条新闻|Business-Ticker: Trump will „KI-Zar“ ernennen
汇总，不是一条新闻|Neue KI-Werkzeuge im Dezember: Das ist wichtig
汇总，不是一条新闻|Die Lage am Morgen: KI, Krieg und Koalition
汇总，不是一条新闻|c’t 3003: Diese KI läuft auf dem Toaster
汇总，不是一条新闻|KI-Briefing: Was heute wichtig ist
汇总，不是一条新闻|All the latest news on Meta’s AI agent
汇总，不是一条新闻|The Download: AI that lies, and cheaper batteries
攻略或清单，不是新闻|So nutzen Sie KI im Büro richtig
攻略或清单，不是新闻|Coding, Quiz und Reiseplanung: Googles KI-Modus kann mehr als du glaubst
攻略或清单，不是新闻|Wie du mit KI jeden Tag eine Stunde sparst
攻略或清单，不是新闻|Wie solltest du deinen Kaffeebecher halten? Diese KI-Simulation zeigt es dir
攻略或清单，不是新闻|KI-Agenten bauen: Schritt für Schritt zum ersten Bot
攻略或清单，不是新闻|Fünf Gründe, warum KI-Projekte scheitern
攻略或清单，不是新闻|KI-Trends: Prognosen für 2027 aus der Branche
攻略或清单，不是新闻|10 AI startups to watch in 2027
攻略或清单，不是新闻|How to build an AI agent that lasts
攻略或清单，不是新闻|I tried the new AI browser for a week
攻略或清单，不是新闻|Comment utiliser l’IA pour ses devoirs
攻略或清单，不是新闻|Cómo usar la IA en casa sin gastar
攻略或清单，不是新闻|Vom Skill zum Plugin: KI mit Werkzeugen und Daten verbinden
攻略或清单，不是新闻|Persönlicher KI-Agent aus Europa: everPal im Test
攻略或清单，不是新闻|RTX Spark im Test: Nvidias erster Notebook-Chip für lokale KI
软文|Musterfirma GmbH: KI-Erfolg braucht klare Regeln
软文|Musterberatung: Regulierung fördert KI-Erfolg von Unternehmen / Studie: Zwei Drittel hängen fest
软文|70 % weniger Aufwand: Wie ein KI-Agent Reklamationen bändigt
没说 AI|KI-Expertin: Social Media ist wie eine Fliegenfalle
没说 AI|Firewalls for the AI age: vendor raises prices again
没说 AI|Microsoft: Copilot-Taste lässt sich künftig umbelegen
没说 AI|Nvidia-Aktie: Jetzt einsteigen, solange China kauft?
没说 AI|Nvidia GeForce Now startet in Europa mit 50 neuen Spielen
没说 AI|Jensen Huang trägt wieder Lederjacke
没说 AI|ASML sponsert Radrennen in Eindhoven
没说 AI|Robotaxi blockiert Kreuzung in San Francisco
没说 AI|Neues Rechenzentrum für 40 Millionen Euro: Frankfurt streitet
没说 AI|Muse kündigen Tour an: Rockband kommt nach Berlin
没说 AI|Stargate-Serie bei Amazon: Neuer Darsteller steht fest
没说 AI|Kimi Räikkönen kehrt in die Formel 1 zurück
没说 AI|Bundestag beschließt Rentenpaket
没说 AI|Spionage: Mutmaßliche russische Agenten in Leipzig festgenommen
没说 AI|Mähroboter: Städte verbieten nächtliches Mähen
没说 AI|Ai Weiwei verkauft sein Berliner Atelier
没说 AI|Chipkrise: China erwägt schärfere Exportkontrollen für seltene Erden
没说 AI|Neues Rechenzentrum: Frankfurt streitet über Abwärme
标题太短或太长|KI kommt
标题太短或太长|KI 2026 – 24.12.
标题的字坏了|KI-Gr\ufffdnder wehren sich gegen neue Regeln
标题的字坏了|KI-GrÃ¼nder wehren sich gegen neue Regeln"""


def test_gates():
    section("把关：该放的")
    for t in YES.splitlines():
        check(t, why(t) == "", why(t))
    section("把关：标题没写 AI 的大新闻，放得进来")
    for t in BIG.splitlines():
        check(t, why(t) == "", why(t))
    section("把关：不该放的，理由也要对")
    for line in NO.splitlines():
        reason, t = line.split("|")
        check(f"{reason}：{t}", why(t) == reason, why(t))

    section("把关：时间、网址、来源自己标的")
    ok = "KI-Assistenten dürfen keine Behördenanträge stellen"
    check("时间不明", why(ok, pub=None) == "时间不明")
    check("比现在晚，哪怕一秒", why(ok, pub=NOW + timedelta(seconds=1)) == "时间比现在晚" and why(ok, pub=NOW) == "")
    check("超过 72 小时", why(ok, pub=NOW - H(72)) == "" and why(ok, pub=NOW - H(72.01)) == "超过 72 小时")
    for url, want in {"https://www.heise.de/bestenlisten/x-1": "优惠", "https://shop.heise.de/ki-buch": "广告", "https://www.heise.de/podcast/x-1": "汇总，不是一条新闻", "https://evil.example/x-1": "网址不对",
                      "https://heise.de.evil.example/x-1": "网址不对", "https://www.heise.de/": "网址不对", "javascript:alert(1)": "网址不对", "https://www.heise.de/ho" + "me/ki-news.html": "不能往外写的字样"}.items():
        check(f"{url} → {want}", why(ok, url=url) == want, why(ok, url=url))
    en = "European startups turn to AI agents for paperwork"
    check("网址里写着是广告的", [why(en, K.BY_FEED[f], u) for f, u in (("Sifted", "https://sifted.eu/articles/ai-paperwork-brnd/"), ("OMR", "https://omr.com/de/daily/ki-im-marketing-sponsored/"),
          ("TheRegister", "https://www.theregister.com/2026/12/22/partner-content-ai-paperwork/5317244"), ("Golem", "https://www.golem.de/news/anzeige-ki-2612.html"))] == ["广告"] * 4)
    check("来源自己标了广告，或者导语里写着", why(ok, paid=True) == "广告" and why(ok, lead="Anzeige: Dieser Text") == "广告" and why(ok, lead="Werbung wird teurer, sagt die Studie") == "")
    check("欧盟的活动预告、招标", why("Apply AI Summit in Brussels opens", K.BY_FEED["EU数字战略"], "https://digital-strategy.ec.europa.eu/en/events/apply-ai-summit") == "活动或课程"
          and why("Study on AI and online markets announced", K.BY_FEED["EU数字战略"], "https://digital-strategy.ec.europa.eu/en/funding/study-ai") == "这家不要的栏目")
    skip = {"https://www.heise.de/blog/x-1.html": "heise", "https://www.handelsblatt.com/unternehmen/management/x/1.html": "Handelsblatt-Schlagzeilen", "https://www.faz.net/aktuell/finanzen/x-1.html": "FAZ财经", "https://onlinemarketing.de/cases/x": "onlinemarketing.de"}
    check("程序员博客、管理栏目、理财栏目、客户案例不要", {u: why(ok, K.BY_FEED[f], u) for u, f in skip.items()} == dict.fromkeys(skip, "这家不要的栏目"))
    check("测评、攻略、学院这类栏目不要", [why(ok, url="https://www.heise.de/" + x) for x in ("ratgeber/x-1.html", "tests/x-1.html", "tipps/x-1.html", "musterfirma-akademie/x-1.html")] == ["攻略或测评"] * 3 + ["活动或课程"])
    long = "https://www.heise.de/hintergrund/x-1.html"
    check("heise 的 hintergrund 栏：写给程序员的长文不要，讲欧洲的和大事照放", [why(t, url=long) for t in ("Agentische Systeme: KI-Muster für den Betrieb", "Die EU und ihre KI-Regeln", "Trainingsdaten: Verlage verklagen Meta")] == ["专业长文，不是新闻", "", ""])
    check("DER STANDARD 的读者来稿不要", why(ok, K.BY_FEED["DerStandard-Web"], lead="Mein Forum. Was ich mir wünsche") == "读者来稿，不是新闻")
    brand = base64.b64decode("YWlob3Q=").decode()
    check("产物闸拦的字样，这里先拦", why(f"KI-Portal {brand} startet in Berlin") == "不能往外写的字样" and why("KI liest " + "/Us" + "ers/max heimlich aus") == "不能往外写的字样")

    section("把关：AI 栏、大厂博客、软文")
    dec, tn, oa, ms, mit = (K.BY_FEED[f] for f in ("The Decoder", "t3n", "OpenAI", "微软AI", "MIT科技评论AI"))
    check("专讲 AI 的那几家，机器人、智能体也算；芯片单独出现还是不算", why("Coding agents can pause their own work", dec) == "" and why("Chip crunch expected to worsen in 2027", dec) == "没说 AI")
    check("这家自己归在 AI 栏的，放宽一点", why("300 Kilogramm pro Arm: Der stärkste humanoide Roboter der Welt", tn, filed=True) == "" and why("300 Kilogramm pro Arm: Der stärkste humanoide Roboter der Welt", tn) == "没说 AI")
    check("大厂的 AI 博客，标题没写 AI 也算", why("OpenAI opens an office in Munich", oa) == "")
    check("大厂博客里的客户故事不要", [why(t, oa) for t in ("How a law firm governs its work", "Playbox cut manual fixes 50% in its games", "Big Air Tour turned 3 days of work into 3 hours with Assistant",
          "10 things to try this winter")] == ["软文"] * 3 + ["攻略或清单，不是新闻"])
    check("说自家的要", [why(t, s) for t, s in (("OpenAI supports California’s youth safety bill", oa), ("OpenAI builds a new office with Arup", oa), ("Introducing our next assistant with Live Avatar", oa),
          ("Microsoft expands its AI infrastructure with AMD", ms))] == [""] * 4)
    check("动名词起头的软文：媒体里的拦", why("Modernizing enterprise infrastructure for AI", mit) == "软文")
    check("大厂博客里的口号不要：全句没有一样具体的东西", [why(t, oa) for t in ("A milestone in expanding access", "Expanding access to AI for governments", "The next chapter of AI for everyone", "Building the Future of Work Together",
          "Advancing science together", "Reimagining creativity with AI")] == ["软文"] * 6)
    check("有数字、有名字、有新闻字眼的不算口号", [why(t, oa) for t in ("Special Projects (2016)", "A new office in Munich", "Disrupting a coordinated campaign", "Strengthening safety with external testing", "Our approach to alignment research")] == [""] * 5)
    tnw = K.BY_FEED["TNW"]
    check("TNW 的投稿、管理鸡汤不要，有数字、有名字的照放", [why(t, tnw) for t in ("Why every AI strategy needs a kill switch", "AI agents are joining your workforce. Your workforce isn’t ready", "The AI race is becoming a test of strategy, not just software",
          "AI agents stole 600,000 credit cards for about $25 a target", "The AI race is becoming a test for Brussels")] == ["软文"] * 3 + [""] * 2)
    check("法语、西班牙语的照样认", why("En Corée du Sud, bientôt des droits d’auteur pour des chansons créées avec l’IA", K.BY_FEED["LeMonde-Pixels"]) == why("La inteligencia artificial llega a los bancos", K.BY_FEED["ElPais-Tecnologia"]) == "")
    check("法语里跟着姓的是人名，不是产品", why("La mort de " + "Clau" + "de Dupont, pionnier du web", K.BY_FEED["LeMonde-Pixels"]) == "没说 AI")

    section("题材、语言、欧洲")
    topics = {"EU einigt sich auf Regeln: KI-Verordnung gilt ab Januar": "recht", "KI-Agenten täuschen Entwickler häufiger als gedacht": "sicherheit", "Robots build solar farms with AI": "robotik",
              "Nvidia ausgebremst: Neue KI-Chips aus China": "infrastruktur", "KI-Studie: Forscher lassen Modelle Matheaufgaben lösen": "forschung", "AI companies are raising billions for products few want": "unternehmen",
              "KI im Alltag: Was Kinder wirklich lernen": "gesellschaft", "KI und Arbeit: Wer umlernen muss": "gesellschaft", "OpenAI: Mitarbeiter löste KI-Verhalten aus": "sonstiges", "KI und so weiter und so fort": "sonstiges"}
    check("「营销」不认错字眼：AI models、Bewerbung 都不是广告", [K.topic_of(t) for t in ("AI models crack old puzzles", "KI schreibt die Bewerbung um", "KI-Werbung wird teurer", "Google expands AI Mode ads")] == ["modelle", "sonstiges", "marketing", "marketing"],
          [K.topic_of(t) for t in ("AI models crack old puzzles", "KI schreibt die Bewerbung um", "KI-Werbung wird teurer", "Google expands AI Mode ads")])
    check("题材按标题归", {t: K.topic_of(t) for t in topics} == topics, {t: K.topic_of(t) for t in topics if K.topic_of(t) != topics[t]})
    check("每个题材都有三种语言的名字", all(len(v[:3]) == 3 and all(v[:3]) for v in (*K.TOPICS.values(), K.OTHER)))
    aw = K.BY_FEED["AlgorithmWatch"]
    check("网址里写着语言的按网址", K.lang_of(aw, "https://algorithmwatch.org/de/x/") == "de" and K.lang_of(aw, "https://algorithmwatch.org/en/x/") == "en" and K.lang_of(SRC, at(SRC)) == "de")
    check("点到欧洲的才算欧洲；英国不算", [bool(K.EUROPE.search(t)) for t in ("EU delays AI rules", "Mistral opens an office", "German court rules on AI", "UK judge suggests better prompts", "Eureka moment for AI")] == [True] * 3 + [False] * 2)


# ---------- 同一件事 ----------
def piles(*rows):
    """[(标题, 语言, 几小时前, 导语)]，后三样可以不写 → (同一种语言里算几件事, 不分语言算几件事)。"""
    rows = [(*r, *("", "de", 1, "")[len(r):]) if isinstance(r, tuple) else (r, "de", 1, "") for r in rows]
    return tuple(map(len, K.same.bundle([K.same.Head(t, lang, NOW - H(h), K.same.bag(lead, lang) if lead else ()) for t, lang, h, lead in rows])))


SAME = """de|Gericht verbietet Meta Verkauf von KI-Brillen in den Niederlanden|Niederlande: Verkaufsverbot für Meta-Brillen, Verarbeitungsverbot für Bilddaten
de|Robotaxis: Autonome Testfahrten in Berlin ab Frühjahr geplant|Fahrerlose Taxis: Autonome Testfahrten in Berlin ab Frühjahr geplant
de|Fahrerlose Taxis: Autonome Testfahrten in Berlin ab Frühjahr geplant|Autonomes Fahren: Robotaxis rollen bald durch Berlin
de|US-Parlament einstimmig: Exportverbot für KI-Chips wird verschärft|US-Kongress billigt verschärfte Chipexporte: Protest aus EU und China
de|Nach der Spionageaffäre plant Jensen Huang seine Nachfolge, aber nur für den Notfall|Jensen Huang und Nvidia: Nun gibt es eine Notfalllösung - statt fixer Nachfolgeregelung
de|Google Home: KI-Agenten wie Claude dürfen jetzt das Smart Home steuern|Smart Home: Externe KI-Agenten dürfen Google Home steuern und Daten auslesen
en|AI hallucination nearly triggers US military operation|U.S. military nearly boarded a Chinese ship over a hallucinated AI intelligence report
en|Amazon blocks Meta's AI agent Muse from online shopping|Amazon shows Meta's Muse AI shopping agent the door
en|The FAA’s plan to fix air traffic? $875M worth of AI|FAA tees up $875M AI tool to help manage air traffic congestion
en|Microsoft’s new Copilot app adds coding and an always-on Autopilot agent|Microsoft gives Copilot another makeover, adding an Autopilot agent and usage-based billing
en|An OpenAI safety employee has quit and is sounding the alarm|OpenAI safety employee resigns, claiming the company’s ‘culture is broken’
en|White House tells OpenAI and Anthropic to let U.S. review new models before sharing them with British testers|White House asks OpenAI and Anthropic to hold AI models from UK testers"""
CROSS = """en|SAP to buy agentic AI platform Pigment in reported $3bn deal|de|SAP und Pigment: SAP will französisches KI-Start-up Pigment übernehmen
en|Mozilla's new Smart Window assistant runs on Mistral's models|de|Mistral wird KI-Anbieter für Firefox Smart Window
en|U.S. military nearly boarded a Chinese ship over a hallucinated AI intelligence report|de|Zwischen USA und China: KI-Halluzination hätte beinahe militärischen Konflikt ausgelöst
de|US-Kongress billigt verschärfte Chipexporte: Protest aus EU und China|fr|Les Etats-Unis veulent restreindre les exportations de puces, l’Europe dénonce une atteinte majeure"""
APART = """KI-Agenten täuschen Entwickler|OpenAI eröffnet Büro in München
OpenAI eröffnet Büro in München|OpenAI streicht Stellen in München
OpenAI eröffnet Büro in München|Anthropic eröffnet Büro in München
Google stellt neues KI-Modell für Roboter vor|Meta stellt neues KI-Modell für Roboter vor
Österreich reguliert KI – mit vielen Behörden|OpenAI-Chef will US-Behörde zur KI-Regulierung
KI-Modell 5 kommt im Januar nach Europa|KI-Modell 6 kommt im Januar nach Europa
Mistral sammelt 2 Milliarden Euro ein|Mistral sammelt 3 Milliarden Euro ein
Zalando führt KI-Agenten im Kundenservice ein|Otto führt KI-Agenten im Kundenservice ein
Otto Group: KI-Agent übernimmt Retouren|Zalando: KI-Agent übernimmt Retouren
Siemens und Nvidia bauen KI-Fabrik in Erlangen|Siemens und Nvidia bauen KI-Fabrik in Amberg
Berlin will KI in Schulen einführen|Hamburg will KI in Schulen einführen
Lidl testet KI-Kassen in 40 Filialen|Lidl testet KI-Kassen in 50 Filialen
Frankreich verbietet KI-Spielzeug|Italien verbietet KI-Spielzeug
Mistral Large 4 ist da: offenes Modell aus Paris kostet weniger Geld|Offenes Modell aus Paris kostet weniger Geld: Mistral Large 3 ist da
Android 17: Google baut Gemini fest ins Betriebssystem ein|Google baut Gemini in Android 16 nachträglich fest ein"""
# 共有的只是「据某某报道、告诉、白宫、同一样产品、同一个国家」，说的是两件事
LOOSE = """Google, OpenAI and Anthropic plan AI safety body, The Information reports|Anthropic ends discounts once tokens run out, The Information reports
Trump tells Axios that Jay Clayton would make a good AI czar|Trump tells TIME the US might take stakes in OpenAI and Anthropic
Nvidia’s Huang questioned Amodei’s AI warnings at White House, WSJ reports|It’s not AI anymore, it’s ‘super intelligence’ (according to the White House)
Microsoft is killing off the ‘Copilot Plus PC’ brand|Microsoft thinks its new Copilot ‘super app’ will be as influential as Office
Silicon Valley’s AI wunderkind launches Underdog, the most private Instinct/Muse competitor yet|Meta’s Muse launches on iPad just a month after its mobile debut
Primax and Foxconn Technology plan a Taiwan-made restaurant robot for Japan|Renesas will develop humanoid robot chips with Japanese startup Atom"""


def test_same():
    section("同一件事：换个说法也认得，只差名字、数字的不并")
    for line in SAME.splitlines():
        lang, a, b = line.split("|")
        check(f"是：{a[:44]} ＝ {b[:44]}", piles((a, lang), (b, lang)) == (1, 1), piles((a, lang), (b, lang)))
    for line in CROSS.splitlines():
        la, a, lb, b = line.split("|")
        check(f"是，两种语言：{a[:40]} ＝ {b[:40]}", piles((a, la), (b, lb)) == (2, 1), piles((a, la), (b, lb)))
    for line in APART.splitlines():
        a, b = line.split("|")
        check(f"不是：{a[:44]} ≠ {b[:44]}", piles(a, b) == (2, 2), piles(a, b))
    for line in LOOSE.splitlines():
        a, b = line.split("|")
        check(f"不是：{a[:44]} ≠ {b[:44]}", piles((a, "en"), (b, "en")) == (2, 2), piles((a, "en"), (b, "en")))
    one, two = SAME.splitlines()[0].split("|")[1:]
    check("隔了两天多的不算同一件事", (piles((one, "de", 1), (one, "de", 48)), piles((one, "de", 1), (one, "de", 50))) == ((1, 1), (2, 2)))
    old, new = ("KI hilft bei alten Akten", "de", 1, "Ein Student aus Graz hat geschredderte Stasi-Dokumente mit einem Sprachmodell rekonstruiert."), ("Student setzt Zerrissenes wieder zusammen", "de", 2, "Der Student aus Graz fütterte ein Sprachmodell mit geschredderten Stasi-Dokumenten.")
    check("标题不像，导语说的是一回事：也认得", (piles(old[:3], new[:3]), piles(old, new)) == ((2, 2), (1, 1)), (piles(old[:3], new[:3]), piles(old, new)))

    margin, dot = K.same.margin, namedtuple("dot", "n lang")
    within = {(a, b) for g in (range(4), range(4, 8)) for a in g for b in g if a < b}

    def bunch(across):                                      # 两堆各四条，堆里两两都像；两堆之间只有 across 这几对像
        K.same.margin = lambda a, b: 1 if (a.n, b.n) in within else 0.01 if (a.n, b.n) in across else None
        try:
            return len(K.same.bundle([dot(n, "de") for n in range(8)])[0])
        finally:
            K.same.margin = margin
    check("一条擦边的，不把两件事串成一件；四分之一的配对都像，才并", (bunch({(3, 4)}), bunch({(0, 4), (1, 5), (2, 6), (3, 7)})) == (2, 1))
    fresh = K.same.count(json.loads((REPO / "data/精选库.json").read_text(encoding="utf-8"))["items"][:300])
    n, seen = K.same.load()
    check("词频表读得到，还能重新数：常见的词轻，少见的词重", n > 2000 and len(seen) > 3000 and fresh["n"] > 300 and K.same.rare("#openai") < 3 < 7 < K.same.rare("graz"), (n, len(seen), fresh["n"]))


# ---------- 去重、几家在报 ----------
def feed_round(rows, now=NOW, store=None, bad=()):
    """rows：{来源: [(标题, 网址, 几小时前, 导语)]}，导语可以不写 → 跑一轮 update。"""
    replies = [K.Reply(K.BY_FEED[f], K.FEED_URL[f], [dict(title=t, url=u, pub=now - H(h), lead="".join(lead), paid=False, filed=False) for t, u, h, *lead in r], None, None) for f, r in rows.items()]
    replies += [K.Reply(K.BY_FEED[f], K.FEED_URL[f], None, None, e) for f, e in bad]
    return K.update(store or K.EMPTY._replace(on=True), replies, now)


def test_dedupe():
    section("去重")
    h = "https://www.heise.de/news/"
    st, r = feed_round({"heise": [("Gericht stoppt KI-Brillen in den Niederlanden", h + "a-1.html", 1), ("Gericht stoppt KI-Brillen in den Niederlanden", h + "a-2.html", 2), ("Gericht stoppt KI-Brillen in Niederlanden", h + "a-3.html", 3)]})
    check("同一家同一篇换了网址：只留一条", len(st.items) == 1 and r.dropped["同一家重复"] == 2, r.dropped)
    st, r = feed_round({"heise": [("KI-Modell 5 kommt im Januar nach Europa", h + "b-1.html", 1), ("KI-Modell 6 kommt im Januar nach Europa", h + "b-2.html", 2)]})
    check("只差版本号：两件事", len(st.items) == 2, r.dropped)
    s = "https://sifted.eu/articles/"
    many = {"heise": [("OpenAI-Chef will US-Behörde zur KI-Regulierung", h + "c.html", 1)], "Handelsblatt-Schlagzeilen": [("Künstliche Intelligenz: OpenAI-Chef will US-Behörde zur KI-Regulierung", "https://www.handelsblatt.com/c", 3)],
            "FAZ财经": [("Sam Altman: Seine KI revolutionierte die Welt – nun will er eine Behörde zur Regulierung", "https://www.faz.net/c.html", 9)],
            "Tech.eu": [("Anthropic and Nvidia back Basecamp Research in $140M Series C", "https://tech.eu/c/", 2)], "Sifted": [("Anthropic and Nvidia back Basecamp Research in $140m round", s + "c", 1), ("Anthropic opens a biology lab in Berlin", s + "d", 1)]}
    st, r = feed_round(many)
    out = K.listed(st, NOW)
    check("几家报同一件事：并成一条，别家列在后面", [(e["source"]["name"], e["n_sources"], sorted(x["name"] for x in e["also_reported_by"])) for e in out if e["n_sources"] > 1]
          == [("Tech.eu", 2, ["Sifted"]), ("F.A.Z.", 3, ["Handelsblatt", "heise online"])], [(e["title"], e["n_sources"]) for e in out])
    check("别的事不并", len(out) == 3 and "Anthropic opens a biology lab in Berlin" in [e["title"] for e in out])
    now = NOW + H(1)
    st, _ = feed_round({"SZ-Digital": [("OpenAI-Chef fordert US-Behörde zur KI-Regulierung", "https://www.sueddeutsche.de/c", 0.1)]}, now, st)
    e = next(e for e in K.listed(st, now) if e["n_sources"] == 4)
    check("后来又有一家报：代表不换，网址和编号不变", e["source"]["name"] == "F.A.Z.", e)
    a, b = ("Airbus signs AI deal with Mistral to speed up aircraft design across its European plants", "Airbus signs AI deal with Helsing to speed up aircraft design across its European plants")
    st, r = feed_round({"Tech.eu": [(a, "https://tech.eu/a/", 1), (b, "https://tech.eu/b/", 2)]})
    check("同一家的两条长标题只差一家公司：两件事，都收", len(K.listed(st, NOW)) == 2, r.dropped)

    section("同一件事：谁当代表、几家算一家、几种语言")
    sap, fr = CROSS.splitlines()[0].split("|"), CROSS.splitlines()[3].split("|")
    st, _ = feed_round({"heise": [(sap[3], h + "sap.html", 5)], "Tech.eu": [(sap[1], "https://tech.eu/sap/", 2)], "ZEIT-Digital": [(fr[1], "https://www.zeit.de/a", 3)], "LeMonde-Pixels": [(fr[3], "https://www.lemonde.fr/a", 4)]})
    out = {e["source"]["name"]: e for e in K.listed(st, NOW)}
    check("两种语言各报一条：都留着，event 写成同一个；别的事另有一个", len(out) == 4 and out["heise online"]["event"] == out["Tech.eu"]["event"] and out["Le Monde"]["event"] == out["DIE ZEIT"]["event"] != out["Tech.eu"]["event"], [(e["title"], e["event"]) for e in out.values()])
    check("event 是先放上网的那条的编号；别的语言不算进「几家在报」", {e["event"] for e in out.values()} <= {e["id"] for e in out.values()} and all(e["n_sources"] == 1 for e in out.values()))
    st, _ = feed_round({"DeepMind": [("Lyria 4 turns music generation into a studio partner", "https://deepmind.google/blog/lyria-4/", 1)], "Google AI": [("Lyria 4: music generation turns into a studio partner with AI", "https://blog.google/lyria-4/", 2)]})
    out = K.listed(st, NOW)
    check("Google 和 Google DeepMind 是一家：并成一条，不写「2 家在报」", len(out) == 1 and out[0]["n_sources"] == 1 and out[0]["also_reported_by"] == [], out)
    robo, taxi = SAME.splitlines()[1].split("|")[1:]
    st, _ = feed_round({"heise": [(robo, h + "robo.html", 70)]})
    st, _ = feed_round({"FAZ财经": [(taxi, "https://www.faz.net/taxi.html", 30)]}, NOW + H(1), st)
    check("后来报的那家并在头一家名下", [(e["source"]["name"], e["n_sources"]) for e in K.listed(st, NOW + H(1))] == [("heise online", 2)])
    check("头一条过了 72 小时，这件事整个下去，后来那家不会顶上来又挂一次", K.listed(st, NOW + H(3)) == [] and len(st.items) == 2, K.listed(st, NOW + H(3)))
    lead = "Der Autobauer will im Frühjahr mit zwanzig Wagen starten. Dieser Artikel erschien zuerst bei uns."
    st, _ = feed_round({"heise": [(robo, h + "robo.html", 1, lead)]})
    words = st.items[0]["w"].split()
    check("导语不存原文：只留打散的词头，标题里有的不重复，也不往外写", words == sorted(words) and all(len(w) <= 5 or w[0] in "#@" for w in words) and "zwanz" in words and "ersch" not in words and not set(words) & K.same.bag(robo, "de")
          and '"w"' not in K.as_json(K.document(st, NOW)), words)

    section("一家占几条、旧文换时间、改标题")
    kinds = "Schule Klinik Museum Hafen Theater Kloster Zoo Brauerei Flughafen Rathaus Bibliothek Stadion Gärtnerei Mühle Sternwarte".split()
    st, _ = feed_round({"heise": [(f"KI hilft: {w} spart Papier", f"{h}{i}.html", i + 1) for i, w in enumerate(kinds)]})
    out = K.listed(st, NOW)
    check("一家最多 10 条，留最新的", len(out) == K.PER_SITE and out[0]["title"].startswith("KI hilft: Schule") and len(st.items) == 15, len(out))
    old = feed_round({"heise": [("KI hört zu: Wie Praxen protokollieren", h + "old.html", 60)]})[0]
    later, r = feed_round({"heise": [("KI hört zu: Wie Praxen protokollieren", h + "old.html", 1)]}, NOW + H(20), old)
    check("旧文换了个新时间：按头一次的时间算，过了 72 小时照样下去", not K.listed(later, NOW + H(20)) and r.dropped["超过 72 小时"] == 1, r.dropped)
    fixed, _ = feed_round({"heise": [("KI hört zu: Wie Arztpraxen protokollieren", h + "old.html", 61)]}, NOW + H(1), old)
    check("来源改了标题：跟着改", K.listed(fixed, NOW + H(1))[0]["title"] == "KI hört zu: Wie Arztpraxen protokollieren")
    gone, _ = feed_round({"heise": [("Anzeige: KI hört zu", h + "old.html", 61)]}, NOW + H(1), old)
    check("改完不合规矩了：撤掉", not gone.items)
    st = old._replace(items=[{**old.items[0], "title": "Webinar: KI hört zu in der Praxis"}])
    check("规则收紧以后，存着的旧条目也再过一遍", not K.listed(st, NOW))


# ---------- 对外的样子 ----------
FIELDS = ["id", "title", "lang", "url", "source", "published_utc", "topic", "europa", "about_europe", "n_sources", "also_reported_by", "event"]


def test_output():
    section("live.json 和 live.xml")
    nasty = ['KI <script>alert("x")</script> greift Browser an', "KI ]]> & <b>fett</b> &amp; 'Zitat' im Netz", 'KI "onmouseover="alert(1)" trickst Nutzer aus', "KI-Agenten ::error::täuschen ##[group] Entwickler", "KI–Übersicht: 100 % 🤖 Roboter"]
    st, _ = feed_round({"heise": [(t, f"https://www.heise.de/news/{i}.html", i + 1) for i, t in enumerate(nasty)], "The Decoder": [("OpenAI ships an AI pen", "https://the-decoder.com/pen/", 0.5), ("EU delays AI rules again", "https://the-decoder.com/eu/", 9)]})
    doc = K.document(st._replace(state={**st.state, "ok": K.iso(NOW)}), NOW)
    text, xml = K.as_json(doc), K.as_xml(doc)
    back = json.loads(text)
    check("JSON 读得回来，标题一个字不差", sorted(e["title"] for e in back["items"]) == sorted([*nasty, "OpenAI ships an AI pen", "EU delays AI rules again"]), [e["title"] for e in back["items"]])
    check("JSON 里没有裸的 <，嵌进网页也不会变成代码", "<" not in text)
    root = ET.fromstring(xml)
    check("XML 是好的，标题一个字不差", [i.findtext("title") for i in root.iter("item")] == [e["title"] for e in back["items"]])
    check("字段一个不多、一个不少", all(list(e) == FIELDS and set(e["source"]) == {"name", "domain", "country"} for e in back["items"]), back["items"][:1])
    times = [e["published_utc"] for e in back["items"]]
    check("新的在前，时间都是 UTC", times == sorted(times, reverse=True) and all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", t) for t in times))
    check("欧洲标记：德国媒体算，全球英文媒体看标题", [e["europa"] for e in back["items"] if e["source"]["name"] == "The Decoder"] == [False, True] and back["counts"] == {"items": 7, "europa": 6}, back["counts"])
    check("标题真讲欧洲的另有一个标记：德国媒体讲别处的事不算", [e["title"] for e in back["items"] if e["about_europe"]] == ["EU delays AI rules again"], [e["title"] for e in back["items"] if e["about_europe"]])
    paused = K.document(st._replace(on=False), NOW)
    check("停着：status 是 paused，一条都没有", paused["status"] == "paused" and paused["items"] == [] and paused["generated_at_utc"] is None)
    check("仓里放的那份空的，和程序写出来的一样", (REPO / "api/v1/live.json").read_text(encoding="utf-8") == K.as_json(K.document(K.EMPTY, NOW)) and (REPO / "api/v1/live.xml").read_text(encoding="utf-8") == K.as_xml(K.document(K.EMPTY, NOW)))
    buf = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(buf):
        os.environ["GITHUB_STEP_SUMMARY"] = os.path.join(tmp, "页")
        K.say(*(K.told(i) for i in st.items))
        page = pathlib.Path(os.environ.pop("GITHUB_STEP_SUMMARY")).read_text(encoding="utf-8")
    check("别家的标题写进日志，变不成 Actions 的命令", "::" not in buf.getvalue() and "##[" not in buf.getvalue())
    check("写到运行页上，变不成网页代码和 Markdown", not re.search(r"[<>]|(?<!\\)[*_`#\[\]|~]", page), page)


# ---------- 首页小块 ----------
def front(items, lang="de"):
    """页面上那个 pick() 现在会挑哪几条、什么次序。items：[{id, title, lang, name, h, europa, about, event}]，别的字段补上。"""
    js = (REPO / "assets/live.js").read_text(encoding="utf-8")
    body, nums = re.search(r"^  function pick\(doc\) \{\n.*?^  \}\n", js, re.S | re.M).group(0), re.search(r"^  var MAX = .*;$", js, re.M).group(0)
    rows = [{"id": i["id"], "title": i.get("title", "KI"), "lang": i.get("lang", "de"), "url": "https://a.example/" + i["id"], "source": {"name": i.get("name", i["id"])}, "europa": i.get("europa", True),
             "about_europe": i.get("about", False), "event": i.get("event", i["id"]), "published_utc": K.iso(K.utcnow() - H(i["h"]))} for i in sorted(items, key=lambda i: i["h"])]
    code = f'{nums}\nfunction lang() {{ return "{lang}"; }}\n{body}\nconsole.log(JSON.stringify(pick(JSON.parse(require("fs").readFileSync(0, "utf8"))).map(e => e.id)))'
    r = subprocess.run(["node", "-e", code], input=json.dumps({"status": "live", "items": rows}), capture_output=True, text=True, encoding="utf-8")
    return json.loads(r.stdout) if r.returncode == 0 else r.stderr[-300:]


def test_front():
    section("首页小块挑哪几条")
    js, css = ((REPO / "assets" / f).read_text(encoding="utf-8") for f in ("live.js", "style.css"))
    names = set(re.findall(r'"class": "([\w-]+)"', js))
    check("小块自己的类名，站里的样式表没用过：撞上了会穿上别人的样子", names and not [n for n in names if re.search(rf"\.{n}\b(?!-)", css)], names)
    if not shutil.which("node"):
        print("  （这台机器上没有 node，跳过）")
        return
    got = front([dict(id="us", h=1), dict(id="eu", h=9, about=True), dict(id="world", h=2, europa=False), dict(id="old", h=25, about=True), dict(id="us2", h=3)])
    check("先放标题真讲欧洲的，再拿欧洲媒体的别的消息补；全球媒体的、超过 24 小时的不放", got == ["eu", "us", "us2"], got)
    got = front([dict(id="de1", h=5, event="x"), dict(id="en1", h=1, event="x", lang="en"), dict(id="de2", h=2, event="x", name="b"), dict(id="y", h=7)])
    check("同一件事只放一条，挑读者那种语言的，同语言里挑先报的", got == ["de1", "y"], got)
    pair = [dict(id="de1", h=5, event="x"), dict(id="en1", h=6, event="x", lang="en", about=True)]
    check("换成英文页，挑英文那条", (front(pair), front(pair, "en")) == (["de1"], ["en1"]), (front(pair), front(pair, "en")))
    got = front([*(dict(id=f"a{n}", h=n + 1, name="a") for n in range(4)), *(dict(id=f"s{n}", h=n + 9) for n in range(9))])
    check("一家最多两条，一共最多八条", len(got) == 8 and got[:2] == ["a0", "a1"] and not {"a2", "a3"} & set(got), got)


# ---------- 对别人的网站客气 ----------
def test_polite(site):
    section("一家一小时最多问一次，带 ETag，被拒就歇")
    site.reset()
    clock = NOW
    lanes = {u: s for s, u in K.lanes()}
    body = {u: rss([(f"KI Meldung {i} von {s.name}", f"https://www.{s.hosts[0]}/news/{i}", 1)]) for i, (u, s) in enumerate(lanes.items())}
    site.pages = {u: T.tagged(t) for u, t in body.items()}
    st = K.EMPTY._replace(on=True)

    def go(hours):
        nonlocal clock, st
        clock += H(hours)
        site.hits.clear(), K.radar._told_off.clear()         # 每一轮都是新开的程序
        turn, wait, rest = K.due(st.state, clock)
        st, r = K.update(st, K.ask(turn, st.state), clock, len(rest))
        return r
    r = go(0)
    asked = [u for _, u, _ in site.hits]
    check("头一轮：37 家各问一路", len(asked) == 37 == len({K.radar.site_of(u) for u in asked}) and r.good == 37, (len(asked), r.bad))
    go(0.5)
    check("半小时后：一家都不问", not site.hits)
    go(0.5)
    second = {u for _, u, _ in site.hits}
    check("满一小时：两路的换另一路，一路的带着 ETag 问", len(second) == 37 and len(second - set(asked)) == 9 and all(h.get("If-None-Match") == '"v1"' for _, u, h in site.hits if u in asked)
          and not any("If-None-Match" in h for _, u, h in site.hits if u not in asked), len(second - set(asked)))
    r = go(1)
    check("对方说没变（304）：算答上来了，没有新的，旧的还在", r.good == 37 and not r.new and len(st.items) == 46, (r.good, len(r.new), len(st.items)))

    heise, t3n, tech, tnw, reg = (K.FEED_URL[f] for f in ("heise", "t3n", "Tech.eu", "TNW", "TheRegister"))
    site.pages.update({heise: (403, {}, ""), t3n: (429, {"Retry-After": "36000"}, ""), tech: (500, {}, ""), tnw: rss([])[:60], reg: (503, {"Retry-After": "Thu, 01 Jan 2099 00:00:00 GMT"}, "")})
    r = go(1)
    count = Counter(u for _, u, _ in site.hits)
    check("出错的也只问一次，不重试", all(count[u] == 1 for u in (heise, t3n, tech, tnw, reg)), count)
    check("没答上来的写得出是谁、为什么", len(r.bad) == 5 and any("heise online（HTTP 403）" == b for b in r.bad), r.bad)
    check("别家照常", r.good == 32 and len(st.items) == 46)
    left = lambda u: (K.when(st.state["sites"][K.radar.site_of(u)].get("until", "")) or clock) - clock
    check("403 歇 2 小时；429 听对方的，10 小时；503 说到 2099 年，最多信 7 天", (left(heise), left(t3n), left(reg)) == (H(2), H(10), H(24 * 7)), (left(heise), left(t3n), left(reg)))
    check("500 和半截的，下一轮照常再问", left(tech) == left(tnw) == H(0))
    go(1)
    check("歇着的不问", not {heise, t3n, reg} & {u for _, u, _ in site.hits} and {tech, tnw} <= {u for _, u, _ in site.hits})
    go(1)
    check("歇满了再问，还是 403：歇 4 小时", left(heise) == H(4))
    check("出错连着第三次：也歇 2 小时", left(tech) == H(2), left(tech))
    site.pages[heise] = T.tagged(body[heise])
    go(4)
    check("后来又给了：欠账清零", st.state["sites"]["heise.de"].get("n") is None and "until" not in st.state["sites"]["heise.de"], st.state["sites"]["heise.de"])
    hold = st._replace(state={**st.state, "rules": "旧的"})
    turn, _, _ = K.due(hold.state, clock + H(1))
    site.hits.clear()
    K.ask(turn, hold.state)
    check("规则改过：不带 ETag，整份重读一遍", site.hits and not any("If-None-Match" in h for _, _, h in site.hits))
    site.pages[heise] = rss([("KI-Chefin gibt Interview zu früh frei", "https://www.heise.de/news/morgen.html", -3 - (clock - NOW) / H(1))])
    st = st._replace(state={**st.state, "feeds": {}, "sites": {}})
    r = go(0)
    check("时间比现在晚的不放，也不记这一路的 ETag：到点了要能重新读到", r.dropped["时间比现在晚"] == 1 and "etag" not in st.state["feeds"][heise], r.dropped)

    section("抓残了不算数")
    site.reset()
    site.pages = {u: t for u, t in list(body.items())[:20]}
    st = K.EMPTY._replace(on=True)
    r = go(1)
    check("答上来的不到一半：一条都不收，也不算更新成了", r.trouble and not r.new and not st.items and "ok" not in st.state and r.good < 19, (r.good, r.trouble))
    check("但问过谁记着，不会马上再去问", len(st.state["sites"]) == 37)


# ---------- 从头跑到尾 ----------
class Clock:
    def __init__(self):
        self.now, self.naps = NOW, []

    def nap(self, seconds):
        self.naps.append(seconds)
        self.now += timedelta(seconds=seconds)


def word(n):
    """第 n 个生造的词。头五个字母个个不同：不然「同一件事」会把假标题都当成一回事。"""
    out = ""
    for letters in ("bdfgklmnprtw", "aeiou", "bdfgklmnprtw", "aeiou", "bdfgklmnprtw"):
        out, n = out + letters[n % len(letters)], n // len(letters)
    return out.capitalize() + "en"


class World:
    """一个假的 GitHub：裸仓当远端，clone 当工作目录，gh 是假的，网站就是上一次部署出来的那份。"""
    def __init__(self, tmp, site):
        self.tmp, self.site, self.clock, self.calls, self.deploys, self.broken = pathlib.Path(tmp), site, Clock(), [], [], ""
        self.far, self.root, self.up = self.tmp / "远端.git", self.tmp / "仓", self.tmp / "网站"
        git(tmp, "init", "-q", "--bare", str(self.far)), git(tmp, "init", "-q", "-b", "main", str(self.root))
        (self.root / "README.md").write_text("x", encoding="utf-8")
        git(self.root, "add", "-A"), git(self.root, "commit", "-qm", "起头"), git(self.root, "remote", "add", "origin", str(self.far)), git(self.root, "push", "-q", "origin", "main")
        K.REPO, K.utcnow, K.gh, K.time = str(self.root), lambda: self.clock.now, self.gh, types.SimpleNamespace(sleep=self.clock.nap, monotonic=time.monotonic, time=time.time)
        os.environ.update(LIVE_SITE="https://news.example", LIVE_GAP="0", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        site.reset()
        site.default = lambda url: (self.up / "api/v1/live.json").read_text(encoding="utf-8") if url.startswith("https://news.example/api/v1/live.json") and (self.up / "api").exists() else None
        self.serial = 0
        self.publish(3)

    def gh(self, *args):
        self.calls.append(" ".join(args))
        if self.broken:
            raise K.Lost(self.broken)
        if args[0] == "run":
            return K.iso(self.deploys[-1]) if self.deploys else ""
        if args[2] == "pages-deploy.yml":
            self.deploys.append(self.clock.now)
            self.quiet(K.splice, str(self.up))
        return ""

    def quiet(self, f, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            r = f(*args)
        self.said = out.getvalue()
        return r

    def publish(self, n, only=None):
        """每一路换一份新的订阅源，n 条说 AI 的，外加一条不相干的。"""
        for s, u in K.lanes():
            if only and s.feed not in only:
                continue
            rows = []
            for _ in range(n):
                self.serial += 1
                rows.append((f"KI Meldung: {word(self.serial)} trifft {word(20000 + self.serial * 7)}", f"https://www.{s.hosts[0]}/news/{self.serial}", 0.02 + (NOW - self.clock.now) / H(1)))
            if s.kind != "官":                               # 大厂自己的 AI 博客不看标题，别的都该把这条挡下
                rows.append(("Wetter bleibt am Wochenende freundlich", f"https://www.{s.hosts[0]}/news/wetter", 1))
            self.site.pages[u] = rss(rows)

    def later(self, hours=1.0):
        self.clock.now += H(hours)
        return self

    def go(self, name="跑一次", arg=""):
        """一条命令，返回退出码；self.asked 是这一次叫了几次部署。"""
        self.site.hits.clear(), K.radar._told_off.clear()    # 每一次都是新开的程序
        before = len(self.deploys)
        os.environ["GITHUB_ACTIONS"] = "true"
        page = self.tmp / "运行页"
        page.write_text("", encoding="utf-8")
        os.environ["GITHUB_STEP_SUMMARY"] = str(page)
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                code = K.main([name, arg])
        finally:
            os.environ.pop("GITHUB_ACTIONS"), os.environ.pop("GITHUB_STEP_SUMMARY")
        self.log, self.page, self.asked = out.getvalue(), page.read_text(encoding="utf-8").replace("\\", ""), len(self.deploys) - before
        self.visits = Counter(K.radar.site_of(u) for _, u, _ in self.site.hits if "news.example" not in u)
        return code

    def spoil(self, name, text):
        """往数据分支上塞一个只有这一个文件的提交，返回它的编号。"""
        blob = K.git("hash-object", "-w", "--stdin", data=text if isinstance(text, bytes) else text.encode()).strip()
        tree = K.git("mktree", "-z", data=f"100644 blob {blob}\t{name}\0".encode()).strip()
        new = git(self.root, "commit-tree", tree, "-p", git(self.far, "rev-parse", "live-data").strip(), "-m", "坏的").strip()
        git(self.root, "push", "-q", "origin", f"{new}:refs/heads/live-data")
        return new

    def store(self):
        return K.load()

    def shown(self):
        return json.loads((self.up / "api/v1/live.json").read_text(encoding="utf-8"))

    def heads(self):
        return git(self.far, "for-each-ref", "--format=%(refname:short)").split()


@contextlib.contextmanager
def world(site):
    keep = {k: getattr(K, k) for k in ("REPO", "utcnow", "gh", "time")}
    env = dict(os.environ)
    with tempfile.TemporaryDirectory() as tmp:
        try:
            yield World(tmp, site)
        finally:
            for k, v in keep.items():
                setattr(K, k, v)
            os.environ.clear(), os.environ.update(env)


def test_flow(site):
    section("第一次跑：默认是停，数据分支还不存在")
    with world(site) as w:
        code = w.go()
        check("什么都不做：不问别人，不建分支，不部署", code == 0 and not w.visits and w.heads() == ["main"] and w.asked == 0 and "开关是「停」" in w.log, w.log)
        w.quiet(K.splice, str(w.up))
        check("这时候部署：拼上空的那份", w.shown()["status"] == "paused" and not w.shown()["items"] and "停着" in w.said)
        check("停着的时候退回、撤下：说没有，不建分支", w.go("退回") == 1 and w.go("撤下", "https://www.heise.de/news/1") == 1 and w.heads() == ["main"])
        w.go("开")
        check("开：建数据分支，记下是谁开的，排一次马上跑", w.heads() == ["live-data", "main"] and w.store().on and "开" in w.store().note and w.calls[-1] == "workflow run live.yml -f action=跑一次", w.calls)
        main = git(w.far, "rev-parse", "main")
        code = w.go()
        check("开了以后头一轮：条目进数据分支，叫一次部署，网上就有了", code == 0 and w.asked == 1 and len(w.store().items) == 111 == len(w.shown()["items"]) and w.shown()["status"] == "live", (w.asked, w.log[:300]))
        check("一家只问了一次", len(w.visits) == 37 and set(w.visits.values()) == {1}, w.visits.most_common(3))
        check("main 一个提交都没多", git(w.far, "rev-parse", "main") == main)
        check("运行页上写着新的几条、没放的几条", "新 111 条" in w.page and "没说 AI 35" in w.page and "KI Meldung: " in w.page, w.page[:200])
        files = git(w.far, "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", "live-data").split()
        check("数据分支里就这四个文件", sorted(files) == sorted(["README.md", "开关.txt", "条目.json", "状态.json"]), files)

        before = git(w.far, "rev-parse", "live-data")
        check("看：列出该在网上的和开关，什么都不写", w.go("看") == 0 and w.log.count("KI Meldung: ") == 111 and "开关：开" in w.log and not w.visits and git(w.far, "rev-parse", "live-data") == before, w.log[-200:])

        section("之后每小时")
        code = w.go()
        check("没满一小时又跑：不问，不部署", code == 0 and not w.visits and w.asked == 0 and "还没满一小时" in w.log, w.log)
        w.clock.naps.clear()
        code = w.later(0.9).go()
        check("差六分钟：等满了再问", code == 0 and w.clock.naps and 355 <= w.clock.naps[0] <= 370 and len(w.visits) == 37, w.clock.naps)
        check("轮到另一路的有新的：再部署一次", w.asked == 1 and len(w.store().items) == 111 + 27, (w.asked, len(w.store().items)))
        w.later().go()
        check("没有新东西：不部署", w.asked == 0 and "没有新东西，不部署" in w.page and w.store().state["ok"] == K.iso(w.clock.now), w.log[:300])
        w.later(), w.publish(1, {"heise", "t3n"}), w.deploys.append(w.clock.now - H(0.4))
        w.go()
        check("别人（比如每天的正式稿）24 分钟前刚部署过：先攒着", w.asked == 0 and "一小时最多一次" in w.log and len(w.store().items) == 140 and len(w.shown()["items"]) == 138, w.log[:300])
        w.later().go()
        check("下一轮一起上", w.asked == 1 and len(w.shown()["items"]) == 140 and all(b - a >= timedelta(minutes=55) for a, b in zip(w.deploys, w.deploys[1:])), w.log[:300])

        section("退回、撤下、停")
        w.later(), w.publish(1, {"heise", "t3n", "Sifted"})
        w.go()
        newest = [i for i in w.store().items if i["at"] == max(i["at"] for i in w.store().items)]
        check("退回：最近一批撤下来，马上部署，开关不动", len(newest) == 3 and w.go("退回") == 0 and w.asked == 1 and len(w.shown()["items"]) == 140 and w.store().on and not {i["id"] for i in newest} & {e["id"] for e in w.shown()["items"]}, w.log)
        w.later().go()
        check("下一轮又抓到它们：不放", len(w.store().items) == 140 and "撤下过的 3" in w.log and w.asked == 0, w.log[:300])
        one = w.shown()["items"][0]
        check("撤下一条，给网址", w.go("撤下", one["url"] + "?utm_source=x") == 0 and one["id"] not in {e["id"] for e in w.shown()["items"]} and w.asked == 1)
        check("撤下一条，给编号", w.go("撤下", w.shown()["items"][0]["id"]) == 0 and len(w.shown()["items"]) == 138)
        check("撤下不存在的：说没找到，不部署", w.go("撤下", "https://www.heise.de/gibtsnicht") == 1 and w.asked == 0)
        w.go("停")
        check("停：网上马上清空，条目还留在数据分支里", w.asked == 1 and w.shown()["status"] == "paused" and not w.shown()["items"] and not w.store().on and len(w.store().items) == 138)
        w.later().go()
        check("停着的每小时：不问，不部署", not w.visits and w.asked == 0)
        w.go("开"), w.later().go()
        check("再开：旧的还在，一次部署", w.shown()["status"] == "live" and len(w.shown()["items"]) == 138 and w.asked == 1, (w.asked, w.log[:300]))

    section("看门：连着三小时没更新成就停")
    with world(site) as w:
        w.go("开"), w.go()
        pages, site.pages = site.pages, {}
        codes = [w.later().go() for _ in range(2)]
        check("头两次：记着，网上不动，运行页黄条", codes == [0, 0] and w.store().on and len(w.shown()["items"]) == 111 and "::warning::" in w.log and "连着第 2 次" in w.page, w.log[:300])
        code = w.later().go()
        check("第三次：停下来，运行变红，网上清空", code == 1 and not w.store().on and w.asked == 1 and not w.shown()["items"] and "::error::快讯停下来了" in w.log, w.log[:400])
        check("运行页上写明白：为什么停、每次什么原因、怎么再开", all(x in w.page for x in ("快讯停下来了", "连着 3 小时没更新成", "这一轮不算数", "选「开」", "action=开")), w.page[:400])
        check("数据分支的开关旁边也写着", "看门停的" in w.store().note)
        site.pages = pages
        w.later(9), w.publish(1)
        w.go("开"), w.go()
        check("人再开：从头数，照常更新", w.store().on and w.asked == 1 and not w.store().state["fails"] and w.shown()["items"], w.log[:300])

        site.pages = {}
        w.later().go(), w.later().go()
        site.pages = pages
        w.later(9).go()
        check("中间成了一次：前面两次勾销", w.store().on and not w.store().state["fails"], w.store().state["fails"])
        site.pages = {}
        w.later().go()
        check("定时晚到，两次隔了两个多小时：也是三小时没更新成，停", w.store().on and w.later(2.1).go() == 1 and not w.store().on and "连着 3 小时没更新成" in w.page, w.log[:300])
        site.pages = pages
        w.go("开"), w.later(25).go()

        section("看门：别的几种没更新成")
        ask, K.ask = K.ask, lambda *a: 1 / 0
        w.later().go()
        check("程序出错：记一笔，不变红", w.store().state["fails"][-1]["why"].startswith("程序出错 ZeroDivisionError") and len(w.store().state["fails"]) == 1 and w.asked == 0, w.store().state["fails"])

        def killed(*a):
            raise SystemExit                                 # 像被系统掐掉：什么都来不及写
        K.ask = killed
        for _ in range(2):
            with contextlib.suppress(SystemExit):
                w.later().go()
        check("跑到一半被掐掉：开跑时记的那一笔留着", [f["why"] for f in w.store().state["fails"]][1:] == [K.CUT] * 2, w.store().state["fails"])
        K.ask = ask
        code = w.later().go()
        check("满三次，下一轮一上来就停，不去问别人", code == 1 and not w.store().on and not w.visits and not w.shown()["items"], w.log[:300])

        w.go("开"), w.later(9), w.publish(1)
        splice, K.splice = K.splice, lambda d: 0              # 叫了部署，可网上没变
        w.go()
        code = [w.later().go() for _ in range(3)]
        check("叫了部署却没生效：也算，三次就停", code[-1] == 1 and not w.store().on and "没有生效" in w.page, w.log[:300])
        K.splice = splice

    section("看门：一次多出异常多")
    with world(site) as w:
        w.go("开"), w.go()
        w.later(), w.publish(3)
        code = w.go()
        ids = {e["id"] for e in w.shown()["items"]}
        check("一小时多出一百来条：一条不放，停下来，写明白是哪几家", code == 1 and not w.store().on and len(w.store().items) == 111 and not ids and "一次多出 111 条新的" in w.page and "最多该有 30 条" in w.page, w.page[:300])
        w.go("开"), w.later().go()
        check("人再开：那一批不会再进来，旧的回来", len(w.store().items) - 111 == 27 and w.store().on and "撤下过的" in w.log, (len(w.store().items), w.log[:300]))
        w.go("停"), w.later(12), w.publish(2), w.go("开")
        code = w.go()
        check("隔了半天才跑：允许多一点", code == 0 and w.store().on and len([i for i in w.store().items if i["at"] == K.iso(w.clock.now)]) == 74, w.log[:300])


def test_races(site):
    section("两个任务撞上")
    with world(site) as w:
        w.go("开")
        push, n = K.push, []

        def beaten(store, message):                         # 每次要推之前，别人先推了一个
            if len(n) < 3 and message.endswith("条"):
                n.append(1)
                other = K.load()
                push(other._replace(state={**other.state, "blocked": {**other.state.get("blocked", {}), f"{len(n):012x}": K.iso(w.clock.now)}}), "别人")
            return push(store, message)
        K.push = beaten
        w.go()
        K.push = push
        check("别人抢先推了三次：重读重算再推，两边的都在", len(n) == 3 and len(w.store().items) == 111 and len(w.store().state["blocked"]) == 3 and w.asked == 1, (len(n), len(w.store().items)))
        base = w.store()
        os.environ.update(GIT_AUTHOR_DATE="2026-12-24T12:00:00Z", GIT_COMMITTER_DATE="2026-12-24T12:00:00Z")
        check("同一秒写出一模一样的提交：只有一个算抢到", [K.push(base, "同一句话"), K.push(base, "同一句话")] == [True, False])
        del os.environ["GIT_AUTHOR_DATE"], os.environ["GIT_COMMITTER_DATE"]
        check("数据分支没有被强推：每个提交都接着上一个", len(git(w.far, "log", "--format=%P", "live-data").split()) == int(git(w.far, "rev-list", "--count", "live-data")) - 1)

        def beaten_to_it(store, message):                   # 条目刚推上去，每天的正式稿就开始部署了
            done = push(store, message)
            if message.endswith("条"):
                w.clock.now += timedelta(seconds=5)
                w.deploys.append(w.clock.now)
            return done
        w.later(), w.publish(1, {"heise"}), w.calls.clear()
        K.push = beaten_to_it
        w.go()
        K.push = push
        check("叫部署之前别人正好开始部署：跟着它一起上，不再叫一次", "跟着它一起上" in w.log and "workflow run pages-deploy.yml --ref main" not in w.calls, w.calls)

        ask = K.ask

        def stop_now(turn, state):                          # 抓到一半，人点了「停」
            K.command("停")
            return ask(turn, state)
        w.later(), w.publish(1, {"heise"})
        had, K.ask = len(w.store().items), stop_now
        code = w.go()
        K.ask = ask
        check("抓到一半有人点了停：这一轮不放，网上是空的", code == 0 and not w.store().on and len(w.store().items) == had and not w.shown()["items"] and "跑到一半开关被关了" in w.log, w.log[:300])

        def back_now(turn, state):                          # 抓到一半，人点了「退回」
            K.command("退回")
            return ask(turn, state)
        w.go("开"), w.later()
        K.ask = back_now
        w.go()
        K.ask = ask
        check("抓到一半有人点了退回：退掉的不会被这一轮带回来", not {i["id"] for i in w.store().items} & set(w.store().state["blocked"]) and "撤下过的" in w.log, len(w.store().items))

        section("数据分支读不到、坏了、GitHub 不理人")
        far = w.far.rename(w.tmp / "搬走了")
        code = w.quiet(K.splice, str(w.up))
        check("读不到数据分支：部署照常，快讯先空着", code == 0 and w.shown()["status"] == "paused" and "先空着" in w.said, w.said)
        code = w.go()
        check("每小时那条读不到：运行变红，说得出原因", code == 1 and "快讯没跑成" in w.page and "git ls-remote" in w.page, w.page[:300])
        far.rename(w.far)
        good = w.store()
        for name, text in {"条目.json": "[{", "状态.json": "[]", "开关.txt": b"\xff\xfe"}.items():
            tip = w.spoil(name, text)
            check(f"{name} 坏了：部署照常，快讯先空着", w.quiet(K.splice, str(w.up)) == 0 and w.shown()["status"] == "paused" and "坏了" in w.said, w.said)
        w.quiet(K.push, good._replace(tip=tip), "修好")
        w.later(9), w.publish(1)
        w.broken = "HTTP 403: Resource not accessible"
        w.go()
        check("部署叫不动：黄条，条目先存着", "::warning::部署没叫成" in w.log and w.store().on, w.log[-300:])
        w.broken = ""
        w.later().go()
        check("下一个整点再叫", w.asked == 1 and len(w.shown()["items"]) == len(K.listed(w.store(), w.clock.now)), w.log[:300])
        path, st = w.up / "api/v1/live.json", w.store()
        w.quiet(K.push, st._replace(items=[{**st.items[0], "title": "KI liest " + "/Us" + "ers/max heimlich aus"}]), "混进来的")
        w.quiet(K.splice, str(w.up))
        check("数据分支里混进了产物闸拦的字样：不会挡住整个网站", "/Us" + "ers/" not in path.read_text(encoding="utf-8") and w.shown()["status"] == "live")
        why_not, K.why_not = K.why_not, lambda *a, **k: ""
        w.quiet(K.splice, str(w.up))
        K.why_not = why_not
        check("把关也漏了：最后整份再查一遍，宁可这次空着", "/Us" + "ers/" not in path.read_text(encoding="utf-8") and w.shown()["status"] == "paused" and "不能往外写" in w.said, w.said)


def test_real_commands(site):
    """真的开两个进程同时跑，真的用一个叫 gh 的程序（假的），再照 pages-deploy.yml 里写的一步一步做一遍。"""
    section("两个进程同时跑")
    with world(site) as w:
        shutil.rmtree(w.root)
        keep = [".github", "快讯", "雷达", "引擎", "assets", "agents", "archive", "review", "api", "data", "index.html", "about.html", "404.html", "feed.xml", "llms.txt", "CNAME", ".nojekyll"]
        shutil.copytree(REPO, w.root, ignore=lambda d, names: [n for n in names if n == "__pycache__" or pathlib.Path(d) == REPO and n not in keep])
        git(w.root, "init", "-q", "-b", "main"), git(w.root, "add", "-A"), git(w.root, "commit", "-qm", "页面"), git(w.root, "remote", "add", "origin", str(w.far)), git(w.root, "push", "-qf", "origin", "main")
        bin_, log = w.tmp / "bin", w.tmp / "gh.log"
        bin_.mkdir()
        (bin_ / "gh").write_text(f'#!/bin/sh\necho "$*" >> "{log}"\n', encoding="utf-8")
        (bin_ / "gh").chmod((bin_ / "gh").stat().st_mode | stat.S_IXUSR)
        twin = w.tmp / "仓2"
        git(w.tmp, "clone", "-q", "-b", "main", str(w.far), str(twin))
        env = {**os.environ, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "GITHUB_ACTIONS": "true", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
        start = lambda root, *args: subprocess.Popen([sys.executable, "-B", __file__, "--假网站", str(site.port), str(root / "快讯/快讯.py"), *args], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        p = start(w.root, "开")
        out = p.communicate(timeout=60)[0]
        check("开", p.returncode == 0 and "快讯开了" in out, out[-400:])
        site.hits.clear()
        both = [start(w.root, "跑一次"), start(twin, "跑一次")]
        outs = [p.communicate(timeout=120)[0] for p in both]
        visits = Counter(K.radar.site_of(u) for _, u, _ in site.hits if "news.example" not in u)
        K.REPO = str(w.root)
        st = K.load()
        check("两个都正常收工", [p.returncode for p in both] == [0, 0], outs)
        check("加起来，同一家也只问了一次", len(visits) == 37 and set(visits.values()) == {1}, visits.most_common(3))
        check("条目不多不少", len(st.items) == 111 and st.on, (len(st.items), [o[:200] for o in outs]))
        calls = log.read_text(encoding="utf-8").splitlines()
        check("gh 的几条命令是对的", {"workflow run live.yml -f action=跑一次", "workflow run pages-deploy.yml --ref main", "run list --workflow pages-deploy.yml --limit 1 --json createdAt --jq .[0].createdAt"} == set(calls), calls)

        section("照 pages-deploy.yml 写的做一遍")
        yml = (REPO / ".github/workflows/pages-deploy.yml").read_text(encoding="utf-8")

        def step(name):
            m = re.search(rf"^      - name: {re.escape(name)}.*?\n(?:        (?!run:).*\n)*        run: \|\n((?:          .*\n|\n)+)", yml, re.M)
            return "\n".join(line[10:] for line in m.group(1).splitlines())
        site_dir = w.root / "_site"

        def deploy(break_it=False):
            shutil.rmtree(site_dir, ignore_errors=True)
            codes = []
            for name in ("只装白名单文件进 _site", "拼上每小时的快讯", "产物闸"):
                script = step(name)
                if name.startswith("拼上"):
                    script = script.replace("python3 快讯/快讯.py", "false" if break_it else f'"{sys.executable}" -B "{__file__}" --假网站 {site.port} 快讯/快讯.py')
                codes.append(subprocess.run(["bash", "-e", "-c", script], cwd=w.root, env=env, capture_output=True, text=True, encoding="utf-8"))
            return codes
        steps = deploy()
        check("三步都过，产物闸也过", [s.returncode for s in steps] == [0, 0, 0], [s.stdout[-200:] + s.stderr[-200:] for s in steps])
        files = {str(p.relative_to(site_dir)) for p in site_dir.rglob("*") if p.is_file()}
        listed = {x.strip() for x in re.search(r"<<'LIST'\n(.*?)LIST", yml, re.S).group(1).splitlines()} - {""}
        check("上线的就是白名单，加上两个 live", files == listed | {"api/v1/live.json", "api/v1/live.xml"}, files ^ listed)
        old = [f for f in listed if f != "assets/live.js"]
        check("别的文件和 main 上的一个字节不差", all((site_dir / f).read_bytes() == (REPO / f).read_bytes() for f in old))
        doc = json.loads((site_dir / "api/v1/live.json").read_text(encoding="utf-8"))
        check("快讯拼上了", doc["status"] == "live" and len(doc["items"]) == 111, doc["counts"])
        steps = deploy(break_it=True)
        doc = json.loads((site_dir / "api/v1/live.json").read_text(encoding="utf-8"))
        check("快讯那一步坏了：产物闸照过，网上是空的那份", steps[1].returncode and steps[2].returncode == 0 and doc["status"] == "paused" and "continue-on-error: true" in yml)
        chain = K.sys.modules["发布链"]
        check("每天的正式稿照旧认得白名单，里头没有会变的 live.json", "assets/live.js" in listed and not {"api/v1/live.json", "api/v1/live.xml"} & (listed | set(chain.LIVE_FILES)))


def test_repo():
    section("仓里的文件")
    files = ["快讯/" + f for f in ("快讯.py", "同一件事.py", "词频.json", "单元测试.py")] + ["assets/live.js", ".github/workflows/live.yml", "api/v1/live.json", "api/v1/live.xml"]
    r = subprocess.run(["git", "-C", str(REPO), "-c", "core.quotePath=false", "check-ignore", "--no-index", *files], capture_output=True, text=True, encoding="utf-8")
    check("程序用到的文件都在 .gitignore 的白名单里：不然提交不进去，线上一跑就缺文件", r.returncode in (1, 128) and all((REPO / f).exists() for f in files), r.stdout)


def test_workflow():
    section("live.yml")
    yml = (REPO / ".github/workflows/live.yml").read_text(encoding="utf-8")
    check("每小时一次，避开整点", re.search(r"cron: '(\d+) \* \* \* \*'", yml) and "'0 *" not in yml)
    check("能点的几样，程序都认得", re.search(r"options: \[(.*?)\]", yml).group(1).split(", ") == ["跑一次", "开", "停", "退回", "撤下"])
    check("只在 main 上跑，只要写仓和叫部署两样权限", "if: github.ref == 'refs/heads/main'" in yml and re.search(r"permissions:\n  contents: write.*\n  actions: write.*\n\n", yml))
    check("不用任何密钥", "secrets." not in yml and yml.count("github.token") == 1)
    check("人填的东西走环境变量，不直接拼进命令", not re.search(r"run:.*\$\{\{", yml))


def main():
    if sys.argv[1:2] == ["--假网站"]:                       # 给整份脚本套上假网站再跑
        port, script, *args = sys.argv[2:]
        T.use_fake(int(port))
        sys.argv = [script, *args]
        runpy.run_path(script, run_name="__main__")
        return 0
    site = T.Site()
    T.use_fake(site.port)
    test_sources(), test_parse(), test_gates(), test_same(), test_dedupe(), test_output(), test_front(), test_polite(site), test_flow(site), test_races(site), test_real_commands(site), test_repo(), test_workflow()
    print(f"\n{'全过' if not T.bad else f'{len(T.bad)} 条没过：' + '；'.join(T.bad)}")
    return 1 if T.bad else 0


if __name__ == "__main__":
    sys.exit(main())
