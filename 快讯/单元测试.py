#!/usr/bin/env python3
# 快讯的单元测试。假网站、假 gh、本机起的假远端，不连外网，不碰真的数据分支。
# 跑法：python3 快讯/单元测试.py      三四分钟
import base64, contextlib, gzip, importlib.util, io, json, os, pathlib, re, runpy, shutil, signal, stat, subprocess, sys, tempfile, time, types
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
    check("搬过家的两路直接写新网址，不靠跳转", (K.FEED_URL["Google AI"], K.FEED_URL["Sifted"]) == ("https://blog.google/innovation-and-ai/technology/ai/rss/", "https://sifted.eu/feed"))
    check("都走 https", not [u for _, u in lanes if not u.startswith("https://")])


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
        "KI\uffff im \ufffeNetz &#xFFFF;&#xFFFE;\ufdd0\U0001fffeda": "KI im Netz da",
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
    mark = lambda x: K.read_feed("heise", rss([("KI im Büro", at(SRC), 1)]).replace("</item>", f"<category><![CDATA[{x}]]></category></item>"))[0]["paid"]
    check("栏目名整格写着 Anzeige 才算广告：德语里它也是「报案」", [mark(x) for x in ("Anzeige", "Anzeige: Partner", "Anzeige erstatten", "Strafanzeige", "Anzeigenblätter")] == [True] * 2 + [False] * 3)
    check("付费墙记号不算标题", K.read_feed("Golem", rss([("(g+) KI im Büro: Was sich ändert", at(K.BY_FEED["Golem"]), 1)]))[0]["title"] == "KI im Büro: Was sich ändert")
    full = rss([(f"KI Meldung {i}", f"https://www.heise.de/news/{i}.html", i) for i in range(5)])
    for name, text in {"半截": full[:len(full) // 2], "正好断在两条中间": full[:full.index("</item>") + 7], "一条都没有": rss([]), "打开是网页": "<!doctype html><html><body>Bitte Cookies akzeptieren</body></html>", "空的": "", "是 JSON": '{"error": 1}'}.items():
        try:
            got = K.read_feed("heise", text)
        except ValueError as e:
            got = e
        check(f"{name}：这一家这一轮不算", isinstance(got, ValueError), got)
    date = (NOW - H(1)).strftime("%a, %d %b %Y %H:%M:%S +0000")
    item = lambda x: f"<rss><channel><item><title>KI greift alle an</title><link>https://www.heise.de/news/a.html</link><pubDate>{date}</pubDate>{x}</item></channel></rss>"
    mess = {"条目只开不关": "<rss><channel>" + "<item>" * 20000 + "</channel></rss>", "条目套着条目": item("<item>"), "条目只关不开": item("</item>"), "注释只开不关": item("<!--" * 20000),
            **{f"{t} 只开不关": item(f"<{t}>" * 20000) for t in ("description", "title", "link", "pubDate", "dc:date", "guid")}, "半个标签开两万次": item("<category " * 20000)}
    blank = {f"{t} 里两万个空格": item(f"<{t}>" + " " * 20000 + f"x</{t}>") for t in ("category", "dc:date", "description")}
    began, bad = time.monotonic(), []
    for name, text in {**mess, **blank}.items():
        try:
            with K.at_most(3):                              # 真读不完的，三秒就打断，免得测试自己挂在这儿
                got = K.read_feed("heise", text)
        except (ValueError, TimeoutError) as e:
            got = e
        if type(got) is not (ValueError if name in mess else list):
            bad.append((name, got))
    took = time.monotonic() - began
    check("标签乱成一团的：当场不收；一大串空格的照读。十几份一共用不了两秒", not bad and took < 2, (round(took, 1), bad))
    many = item("".join(f"<category>Thema {n}</category><media:title>Bild {n}</media:title>" for n in range(90)) + "<description><![CDATA[" + "<p>Absatz <b>fett</b><br></p>" * 500 + "]]></description>")
    check("正常的长条目不误伤：九十个栏目、五百段正文", len(K.read_feed("heise", many)) == 1)
    check("注释里的条目不算", [r["title"] for r in K.read_feed("heise", rss([("KI eins im Land", "https://www.heise.de/news/1.html", 1)]).replace("<item>", "<!-- <item><title>KI null</title></item> --><item>", 1))] == ["KI eins im Land"])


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
KI-Expertin: KI ersetzt keine Ärzte
Anzeige gegen KI-Firma: Polizei ermittelt wegen gefälschter Videos
KI-Chatbot gab Jugendlichen gefährliche Tipps
Studie: KI-Assistenten geben schlechte Tipps bei Vergiftungen
Bank will Kundschaft mit KI-Tipps vom Berater weglocken
Börsenaufsicht prüft KI-Handel
Podcast-Firma ersetzt Sprecher durch KI
Welche KI-Regeln ab Januar gelten
Meta will mit Kampfpreisen OpenAI unterbieten
Kampfpreise für KI-Modelle: Mistral greift an"""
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
Oops, our agents hacked someone
Google bringt Nano Banana 4: schneller und günstiger
Erste Rechenzentren nehmen Nvidias Vera Rubin in Betrieb
Vera-Rubin-Plattform: Nvidia liefert die ersten Systeme aus
Hamburg testet autonome Shuttles im Linienverkehr
Fahrerlose Kleinbusse fahren jetzt durch München
Berlin schickt selbstfahrende Busse auf die Straße
Germany approves driverless shuttles for rural roads"""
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
优惠|KI-Notebook zum Kampfpreis bei Amazon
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
荐股|Börse: KI-Sorgen drücken Halbleiterwerte
荐股|Asiens Börsen geben nach, KI-Werte unter Druck
汇总，不是一条新闻|KI-Podcast »Künstlich klug«: Was Sprachmodelle nicht können
汇总，不是一条新闻|Aus Z+: Wie KI das Studium verändert
汇总，不是一条新闻|(HBm+) KI im Team richtig verteilen
汇总，不是一条新闻|Blick ins Heft: KI auf dem eigenen Rechner
汇总，不是一条新闻|c’t 26/2026: KI auf dem eigenen Rechner
活动或课程|heise security Tour 2027: KI als Angreifer
活动或课程|Last Call: KI-Konferenz in Köln
活动或课程|KI-Recht in fünf Online-Sessions
活动或课程|Focus Day KI: Programm steht
活动或课程|KI-Meetup in Hamburg: Wer spricht
活动或课程|Vorträge zu KI-Sicherheit für die Frühjahrskonferenz gesucht
活动或课程|Das bietet der KI-Kongress in Hannover
攻略或清单，不是新闻|The practical guide to AI agents at work
攻略或清单，不是新闻|So gelingt der Einstieg in KI-Agenten
攻略或清单，不是新闻|Prompts für bessere KI-Bilder
攻略或清单，不是新闻|Welche KI passt zu welchem Betrieb?
攻略或清单，不是新闻|KI im Büro: Praktische Tipps für den Alltag
攻略或清单，不是新闻|KI-Bilder erstellen: Fünf nützliche Tipps
攻略或清单，不是新闻|KI-Bilder: Tipps und Tricks für Einsteiger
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
没说 AI|Vera Rubin Observatory zeigt erste Bilder vom Südhimmel
没说 AI|Bananen werden teurer: Auch Nano-Folie hilft nicht
没说 AI|Autonome Shuttles fahren durch Dallas
没说 AI|Autonome Businesspläne: Was deutsche Gründer vorhaben
没说 AI|Autonome Bushaltestelle in Berlin eingeweiht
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
    told = "Anzeige gegen KI-Firma: Polizei ermittelt wegen gefälschter Videos"
    check("标题里真有 Anzeige 这个词的，网址里那个是照标题拼的，不算广告", [why(told, url="https://www.heise.de/news/Anzeige-gegen-KI-Firma-11123456.html"), why("KI-Firma bekommt Anzeige", K.BY_FEED["t3n"], "https://t3n.de/news/ki-firma-bekommt-anzeige-1734567/")] == ["", ""])
    check("来源自己标了广告，或者导语里写着", why(ok, paid=True) == "广告" and why(ok, lead="Anzeige: Dieser Text") == "广告" and why(ok, lead="Werbung wird teurer, sagt die Studie") == "")
    check("欧盟的活动预告、招标", why("Apply AI Summit in Brussels opens", K.BY_FEED["EU数字战略"], "https://digital-strategy.ec.europa.eu/en/events/apply-ai-summit") == "活动或课程"
          and why("Study on AI and online markets announced", K.BY_FEED["EU数字战略"], "https://digital-strategy.ec.europa.eu/en/funding/study-ai") == "这家不要的栏目")
    skip = {"https://www.heise.de/blog/x-1.html": "heise", "https://www.handelsblatt.com/unternehmen/management/x/1.html": "Handelsblatt-Schlagzeilen", "https://www.faz.net/aktuell/finanzen/x-1.html": "FAZ财经", "https://onlinemarketing.de/cases/x": "onlinemarketing.de"}
    check("程序员博客、管理栏目、理财栏目、客户案例不要", {u: why(ok, K.BY_FEED[f], u) for u, f in skip.items()} == dict.fromkeys(skip, "这家不要的栏目"))
    check("测评、攻略、学院这类栏目不要", [why(ok, url="https://www.heise.de/" + x) for x in ("ratgeber/x-1.html", "tests/x-1.html", "tipps/x-1.html", "musterfirma-akademie/x-1.html")] == ["攻略或测评"] * 3 + ["活动或课程"])
    rooms = {"https://www.heise.de/meinung/Kommentar-zur-KI-1.html": "heise", "https://www.handelsblatt.com/meinung/kommentare/ki/1.html": "Handelsblatt-Schlagzeilen", "https://www.lemonde.fr/idees/article/2026/12/24/l-ia_1_3232.html": "LeMonde-Pixels",
             "https://elpais.com/opinion/2026-12-24/la-ia.html": "ElPais-Tecnologia", "https://www.theregister.com/columnists/2026/12/24/ai/1": "TheRegister", "https://www.theverge.com/column/1/ai": "TheVerge-AI"}
    check("评论栏、专栏的不要", {u: why(ok, K.BY_FEED[f], u) for u, f in rooms.items()} == dict.fromkeys(rooms, "评论，不是新闻"), {u: why(ok, K.BY_FEED[f], u) for u, f in rooms.items()})
    near = {"https://www.heise.de/news/Umfrage-Meinung-zur-KI-kippt-1.html": ("heise", "Umfrage: Meinung zur KI kippt in Europa"), "https://www.heise.de/news/meinung-1.html": ("heise", "Meinungsforscher setzen auf KI"),
            "https://www.lemonde.fr/pixels/article/2026/12/24/les-idees-de-l-ia_1_4408996.html": ("LeMonde-Pixels", "Les idées de l’IA séduisent le Parlement"), "https://elpais.com/tecnologia/2026-12-24/la-opinion-publica-y-la-ia.html": ("ElPais-Tecnologia", "La opinión pública se aleja de la inteligencia artificial"),
            "https://www.theverge.com/news/1/public-opinion-on-ai": ("TheVerge-AI", "Public opinion on AI turns sour, poll finds")}
    check("标题和网址里只是带着这几个字的，不误伤", {u: why(t, K.BY_FEED[f], u) for u, (f, t) in near.items()} == dict.fromkeys(near, ""), {u: why(t, K.BY_FEED[f], u) for u, (f, t) in near.items()})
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
    check("自己发的安全、攻防、数学、任命要放；换个花样的口号照旧不要", [why(t, oa) for t in ("Detecting and reducing scheming", "Strengthening our cyber defenses", "Preparing for biodefense at scale", "New results in mathematics", "Toward a proof of a long-standing conjecture",
          "Appointing our first chief economist", "Better ways to work together", "New ways to create with voice")] == [""] * 6 + ["软文"] * 2)
    deals = ("SoftBank to buy chip designer Ampere in $6.5 billion deal", "Munich startup raises $225M to expand across Europe", "Boston Dynamics names new CEO", "MongoDB kauft Firebolt", "Kölner Softwarefirma übernimmt Pariser Konkurrenten", "Nordlicht sammelt 300 Millionen Euro in neuer Finanzierungsrunde ein")
    check("这家归在 AI 栏里的收购、上亿的融资、换 CEO：标题没写 AI 也放；没归的不放", [[why(t, tn, filed=f) for t in deals] for f in (True, False)] == [[""] * 6, ["没说 AI"] * 6], [[why(t, tn, filed=f) for t in deals] for f in (True, False)])
    check("小钱、泛泛的生意话，归在 AI 栏里也不放", [why(t, tn, filed=True) for t in ("Startup raises $4M for smart mugs", "Customer acquisition costs keep rising for online shops", "New office chairs for the winter")] == ["没说 AI"] * 3)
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
    check("Hugging Face 不算欧洲公司；标题自己讲到欧洲的照旧算", [bool(K.EUROPE.search(t)) for t in ("Hugging Face gehackt: Millionen Zugangsdaten offen", "EU prüft Nvidias Übernahme von Hugging Face", "Hugging Face opens a robotics lab in Paris")] == [False, True, True])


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

    three = ("OpenAI launches a live voice assistant for phone calls", "Google takes on OpenAI’s live voice assistant for phone calls with a cheaper live voice assistant of its own", "Google launches a cheaper live voice assistant for phone calls")
    check("两家公司的两件事，中间一条两家都点了：不牵成一件", piles(*((t, "en") for t in three)) == (2, 2), piles(*((t, "en") for t in three)))
    daily = load(REPO / "引擎/去重器.py", "去重器")
    chain = lambda *ts: [c["members"] for c in daily.cluster([dict(title=t, url=f"https://s{n}.example/a", src=f"s{n}", tier="T2", pub_utc=NOW - H(n)) for n, t in enumerate(ts)])]
    got = chain("腾讯发布新的人工智能大模型，面向企业客户", "腾讯和百度发布新的人工智能大模型，面向企业客户", "百度发布新的人工智能大模型，面向企业客户")
    check("每天备稿用的那个去重器也一样", sorted(map(len, got)) == [1, 2], got)
    got = chain("Gericht verbietet Meta KI-Brillen in den Niederlanden", "Gericht verbietet Meta Verkauf von KI-Brillen in den Niederlanden", "Datenschutz: Gericht verbietet Meta Verkauf von KI-Brillen in den Niederlanden wegen heimlicher Aufnahmen")
    check("同一件事，头尾两条不够像、中间一条都像：照旧串成一条", got == [[0, 1, 2]], got)

    margin, dot = K.same.margin, namedtuple("dot", "n lang firms", defaults=((),))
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
    section("认出同一篇：网址里的编号")
    same_ = {"t3n.de|1763999": ("https://t3n.de/news/ki-skandal-1763999/", "https://t3n.de/news/ganz-anders-1763999/", "https://www.t3n.de/news/x-1763999"), "heise.de|11123456": ("https://www.heise.de/news/KI-greift-an-11123456.html", "https://www.heise.de/-11123456", "https://www.heise.de/news/KI-schafft-250000-Jobs-11123456.html"),
             "heise.de|11123000": ("https://www.heise.de/news/KI-greift-an-11123000.html", "https://www.heise.de/-11123000"), "derstandard.at|3000000301000": ("https://www.derstandard.at/story/3000000301000/gericht-verbietet",),
             "golem.de|200001": ("https://www.golem.de/news/openai-neu-2612-200001.html",), "derstandard.at|3000000300001": ("https://www.derstandard.at/story/3000000300001/gericht-verbietet",),
             "zeit.de|0a1b2c3d-1111-2222-3333-444455556666": ("https://www.zeit.de/x/0a1b2c3d-1111-2222-3333-444455556666",)}
    check("t3n、heise、Golem、DER STANDARD、带 UUID 的：标题改了，编号还是那个", all(K.number(u) == want for want, urls in same_.items() for u in urls), {u: K.number(u) for urls in same_.values() for u in urls})
    none = ["https://www.heise.de/news/KI-greift-an.html", "https://techcrunch.com/2026/12/24/openai-raises/", "https://x.example/20261224/ki", "https://x.example/ki-261224-heute", "https://x.example/100000-stellen-weg", "https://x.example/ki-schafft-250000-jobs",
            "https://x.example/ki-12345.html", "https://x.example/abc1234567", "https://x.example/ki?id=1234567", ""]
    check("日期、整千的数、太短的、连着字母的、问号后面的：不当编号，免得把不相干的当成一篇", not [u for u in none if K.number(u)], [K.number(u) for u in none])
    a, b, c = (K.prints(*x) for x in (("https://t3n.de/news/eins-1763999/", "KI-Skandal: Chef soll weg"), ("https://t3n.de/news/zwei-1763999/", "Etwas ganz anderes mit KI"), ("https://www.heise.de/news/drei-1763999.html", "KI-Skandal – Chef soll weg!")))
    check("换了网址、标题，编号没变：对得上；别家同一个号码：对不上；别家一模一样的标题：对得上", len(set(a) & set(b)) == 1 and not set(b) & set(c) and len(set(a) & set(c)) == 1 and len(set(a) | set(b) | set(c)) == 7, (a, b, c))
    check("记的都是哈希，看不出原来的字", all(re.fullmatch(r"[0-9a-f]{12}|[0-9a-f]{16}", x) for x in (*a, *b, *c)))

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
    book = {str(d): K.iso(NOW - timedelta(days=d)) for d in (13, 15, 400)}
    met = {str(d): f"{K.iso(NOW - timedelta(days=400))} {K.iso(NOW - timedelta(days=d))[:10]}" for d in (29, 31)}
    st, _ = feed_round({"heise": []}, NOW, old._replace(state={**old.state, "seen": met, "blocked": book}, book=book))
    check("先前跳过的只记 14 天；见过的，三十天没再看见才忘；人撤下的一直记着", set(st.state["blocked"]) == {"13"} and set(st.state["seen"]) & set(met) == {"29"} and st.book == book, (st.state["blocked"], st.state["seen"], st.book))
    st = old._replace(items=[{**old.items[0], "title": "Webinar: KI hört zu in der Praxis"}])
    check("规则收紧以后，存着的旧条目也再过一遍", not K.listed(st, NOW))


def test_redated():
    section("来源把旧文章整批改成新日期：不许当新闻")
    h, s = "https://www.heise.de/news/", "https://sifted.eu/articles/"
    rows = [(f"KI: {word(i)} trifft {word(40000 + i * 7)}", f"{word(i)}-{word(900 + i)}".lower(), 12500001 + i, i + 1 if i < 3 else 90 + i * 9) for i in range(25)]      # 三条新的，22 条是四天到两周前的
    for name, feed, was, now_ in (
            ("只改了日期", "heise", lambda t, slug, n: (t, f"{h}{slug}-{n}.html"), lambda t, slug, n: (t, f"{h}{slug}-{n}.html")),
            ("同时改了标题", "heise", lambda t, slug, n: (t, f"{h}{slug}-{n}.html"), lambda t, slug, n: (t.replace("trifft", "verlässt"), f"{h}{slug}-{n}.html")),
            ("同时改了标题，网址跟着变，编号没变", "heise", lambda t, slug, n: (t, f"{h}{slug}-{n}.html"), lambda t, slug, n: (t.replace("trifft", "verlässt"), f"{h}neu-{slug[:5]}-{n}.html")),
            ("同时换了网址，网址里没有编号", "Sifted", lambda t, slug, n: (t, s + slug), lambda t, slug, n: (t, f"{s}{slug}-updated"))):
        st, first = feed_round({feed: [(*was(t, slug, n), age) for t, slug, n, age in rows]})
        check(f"{name}（头一次只收三条新的）", len(first.new) == 3 and first.dropped["超过 72 小时"] == 22, first.dropped)
        for hours, stay in ((1, 3), (24 * 15, 0)):           # 过一小时；十五天里一次都没再看见，又冒出来
            st2, r = feed_round({feed: [(*now_(t, slug, n), 0.1 + i / 100) for i, (t, slug, n, _) in enumerate(rows)]}, NOW + H(hours), st)
            out = K.listed(st2, NOW + H(hours))
            check(f"{name}，{'一小时以后' if hours == 1 else '十五天以后'}：一条都不当新的，还挂着的照头一次的时间算", not r.new and len(out) == stay and {e["published_utc"] for e in out} <= {i["pub"] for i in first.new}, (len(r.new), len(out), r.dropped))
    st, r = feed_round({"heise": [(f"KI: {word(i)} trifft {word(40000 + i)}", f"{h}{word(i).lower()}-{12600001 + i}.html", 1 + i * 2.5) for i in range(K.FLOOD + 3)]})
    names = lambda st: [i["title"] for i in st.items]
    top = [f"KI: {word(i)} trifft {word(40000 + i)}" for i in range(K.PER_SITE)]
    check("头一次收某一家，能放的 28 条：收最新的 10 条，不算刷屏", names(st) == top and r.first == ["heise online 28 条"] and not r.flood and r.dropped["头一次收，没要的"] == 18, (names(st), r.first, r.flood, r.dropped))
    again, r = feed_round({"heise": [(f"KI: {word(i)} trifft {word(40000 + i)}", f"{h}{word(i).lower()}-{12600001 + i}.html", 1 + i * 2.5) for i in range(K.FLOOD + 3)] + [("KI-Pflege in Jena startet", h + "KI-Pflege-12999991.html", 0.1)]}, NOW + H(1), st)
    check("没要的当看过了，下一轮不会回来；真有新的照收", names(again) == ["KI-Pflege in Jena startet", *top] and r.dropped["先前跳过的"] == 18, (names(again), r.dropped))
    st, r = feed_round({"heise": [(f"KI: {word(i)} trifft {word(40000 + i)}", f"{h}{word(i).lower()}-{12600001 + i}.html", 0.1 + i / 50) for i in range(K.FLOOD + 3)]})
    check("头一次收，28 条却挤在半小时里：多半是旧文章刚改了日期，照刷屏丢", not st.items and r.flood == ["heise online 28 条"] and not r.first, (names(st), r.first, r.flood))

    section("从没见过的旧文章整批换上今天的日期：挤在同一刻的那一堆不收")
    real = [(f"KI: {word(60000 + i)} hilft {word(70000 + i * 3)}", f"{h}{word(60000 + i).lower()}-{12700001 + i}.html", 2 + i * 3) for i in range(6)]      # 六条真新闻，隔三小时一条
    more, golem = ("KI-Pflege in Jena startet", h + "KI-Pflege-12999991.html", 1.5), ("KI-Strategie für Bremen beschlossen", "https://www.golem.de/news/ki-bremen-2612-1.html", 1)
    pile = lambda n, sec, k=0: [(f"KI: {word(80000 + k + i)} warnt {word(90000 + (k + i) * 7)}", f"{h}{word(80000 + k + i).lower()}-{12100001 + k + i}.html", 0.1 + i * sec / 3600) for i in range(n)]      # 一堆旧文章，隔 sec 秒一条
    before, _ = feed_round({"heise": real})
    got = lambda st, rows: len({t for t, *_ in rows} & {i["title"] for i in st.items})
    for n, sec, stay in ((8, 0, 0), (10, 7, 0), (20, 7, 0), (24, 0, 0), (24, 60, 0), (8, 85, 0), (8, 87, 8), (7, 0, 7), (14, 100, 14)):
        old = pile(n, sec)
        st, r = feed_round({"heise": [*real, more, *old], "Golem": [golem]}, NOW + H(1), before)
        st2, r2 = feed_round({"heise": [*real, more, *pile(n, sec)], "Golem": [golem]}, NOW + H(2), st)      # 下一轮，日期又换成刚才的
        check(f"{n} 条旧文章，隔 {sec} 秒一条：{'照收' if stay else '一条不收，下一轮也不收'}；这一家的七条真新闻、别家的都在",
              got(st, old) == got(st2, old) == stay and got(st, [*real, more, golem]) == got(st2, [*real, more, golem]) == 8 and r.flood == ([] if stay else [f"heise online {n} 条挤在同一刻"])
              and r.dropped["一家刷屏"] == n - stay and r2.dropped["先前跳过的"] == n - stay and not r2.flood, (got(st, old), got(st2, old), r.flood, r.dropped, r2.dropped))
    st, r = feed_round({"heise": pile(9, 5) + [(t, u, a + 1) for t, u, a in real]})
    check("头一次收，9 条挤在一起、6 条是平常的：只收平常的", got(st, pile(9, 5)) == 0 and got(st, real) == 6 and r.flood == ["heise online 9 条挤在同一刻"], (names(st), r.flood))
    slow = [(f"KI: {word(i)} trifft {word(40000 + i)}", f"{h}{word(i).lower()}-{12600001 + i}.html", 2 + i * 2.5) for i in range(20)]
    st, r = feed_round({"heise": pile(9, 5) + slow})
    check("头一次收、多过 25 条，最新的里头有一堆挤在一起：先去掉这一堆，再收最新的 10 条", names(st) == [t for t, *_ in slow[:10]] and r.flood == ["heise online 9 条挤在同一刻"] and r.first == ["heise online 29 条"] and r.dropped["头一次收，没要的"] == 10,
          (names(st), r.flood, r.first, r.dropped))
    sz = lambda host, age: [(f"KI: {word(50000 + i)} bremst {word(65000 + i * 7)}", f"https://www.{host}/wirtschaft/{word(50000 + i).lower()}-li.{3200001 + i}", age(i)) for i in range(9)]
    st, first = feed_round({"SZ-Digital": sz("sueddeutsche.de", lambda i: 90 + i)})
    st, r = feed_round({"SZ-Digital": sz("sz.de", lambda i: 0.1)}, NOW + H(1), st)
    check("见过的旧文章，来源换了域名又改了日期：认不出是见过的，可挤在一起，照样不收", first.dropped["超过 72 小时"] == 9 and not st.items and r.flood == ["Süddeutsche Zeitung 9 条挤在同一刻"], (names(st), r.flood))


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
    none = K.document(K.EMPTY, NOW)
    check("仓里放的那三份空的，和程序写出来的一样", [(REPO / f).read_text(encoding="utf-8") for f in ("api/v1/live.json", "api/v1/live.xml", "assets/live-data.js")] == [K.as_json(none), K.as_xml(none), K.as_script(none, NOW)])
    said = [K.UPDATE, K.LICENSE, xml, *((REPO / f).read_text(encoding="utf-8") for f in ("assets/live.js", "llms.txt", "agents/index.html", "about.html"))]
    big = [w for w in ("每小时自动", "每小时更新", "刚刚 · ", "Stündlich", "stündlich", "every hour", "hourly", "Gerade eben", "Just now ·") for text in said if w in text]
    check("给人看的地方不说大话：没有「每小时」「刚刚」", not big and "一天多次" in K.UPDATE and "Mehrmals täglich" in K.UPDATE and "several times a day" in K.UPDATE, big)
    part = said[6].split('<section id="live">')[1].split("</section>")[0]
    zh, de, en = re.split(r'<h2 lang="(?:de|en)" id="live-(?:de|en)">', part)
    check("报错、要求撤下找谁：接口里、小块上都指向关于页那一节里自己语言的那一段，三段都真的在", re.findall(r"/about\.html(#live[-\w]*)", K.LICENSE) == ["#live", "#live-de", "#live-en"]
          and '"about.html#live" + (k === "zh" ? "" : "-" + k)' in said[3] and part.index('lang="de" id="live-de"') < part.index('lang="en" id="live-en"')
          and "上网之前没有人过目" in zh and "Vor der Veröffentlichung prüft das niemand" in de and "Nobody reviews them" in en and "人工复核正在进行中" not in said[6])
    check("关于页说了它有时会停，三种语言都说了", "这一块有时会停" in zh and "Zeitweise ist die Sammlung ausgeschaltet" in de and "is switched off at times" in en)
    made = (REPO / "generator/build.py").read_text(encoding="utf-8").split('<section id="live">')[1].split("</section>")[0]
    check("关于页这一节和生成它的模板一个字不差：不然下次生成就改回去了", re.sub(r"\{\{ISSUES_URL\}\}", "https://github.com/sunxiaoxi2039-star/aiimmigrant-news/issues", made) == part)
    buf = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(buf):
        os.environ["GITHUB_STEP_SUMMARY"] = os.path.join(tmp, "页")
        K.say(*(i["title"] for i in st.items))
        page = pathlib.Path(os.environ.pop("GITHUB_STEP_SUMMARY")).read_text(encoding="utf-8")
    told = [(i, K.told(i)) for i in st.items]
    check("运行页上一条一条列的，只有编号、几点、哪家，没有标题", all(i["title"] not in t and i["id"] in t and ("heise online" if i["feed"] == "heise" else "The Decoder") in t for i, t in told), told[:2])
    check("别家的字写进日志，变不成 Actions 的命令", "::" not in buf.getvalue() and "##[" not in buf.getvalue())
    check("写到运行页上，变不成网页代码和 Markdown", not re.search(r"[<>]|(?<!\\)[*_`#\[\]|~]", page), page)

    code = K.as_script(doc, NOW)
    ours = [e["id"] for e in doc["items"] if e["europa"]]
    check("首页小块的底稿：只放欧洲的，没有裸的 <", "<" not in code and code.startswith("window.LIVE_NOW = {") and len(ours) == 6 and [k in code for k in ours] == [True] * 6 and "AI pen" not in code, code[:200])
    check("超过 24 小时的不放；一条都没有、停着，写 null", K.as_script(doc, NOW + H(22.5)).count('"id"') == 1 and K.as_script(doc, NOW + H(40)) == K.as_script(paused, NOW) == "window.LIVE_NOW = null;\n")
    if shutil.which("node"):
        odd = {**doc, "items": [{**doc["items"][0], "title": "Zeile\u2028zwei\u2029 </script><!-- KI", "europa": True}]}
        r = subprocess.run(["node", "-e", "globalThis.window = {}; eval(require('fs').readFileSync(0, 'utf8')); console.log(JSON.stringify(window.LIVE_NOW))"], input=K.as_script(odd, NOW), capture_output=True, text=True, encoding="utf-8")
        check("浏览器读得懂，标题一个字不差", r.returncode == 0 and json.loads(r.stdout)["items"][0]["title"] == "Zeile\u2028zwei\u2029 </script><!-- KI" and json.loads(r.stdout)["status"] == "live", r.stderr[-200:])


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
    page = (REPO / "index.html").read_text(encoding="utf-8")
    check("底稿和脚本排在 <main> 最前头，不写 async：头条排版之前就画好了", '<main id="main">\n<script src="assets/live-data.js"></script>\n<script src="assets/live.js"></script>\n<section class="front' in page)
    check("手机上三条；标题自己认左右方向", "PHONE = 3," in js and 'dir: "auto"' in js)
    text = dict(re.findall(r"^    (de|en|zh): (\{.*\}),?$", js, re.M))
    check("标题是原文：中文、英文用半句小字说一声，德文不用", "标题保留原文" in text["zh"] and "not translated" in text["en"] and not re.search("übersetz|Original", text["de"]), text)
    check("原文链接开新标签页，三种语言都让读屏念得到；写法和首页别的外链一样", js.count('"_blank"') == 1 == js.count('target: "_blank", rel: "noopener", "aria-describedby": "live-tab"') and 'id: "live-tab", hidden: ""' in js
          and all(re.search(r'\btab: "[^"]{6,}"', t) for t in text.values()) and 'a.target = "_blank"; a.rel = "noopener"' in (REPO / "assets/app.js").read_text(encoding="utf-8"), text)
    if not shutil.which("node"):
        print("  （这台机器上没有 node，跳过）")
        return
    got = front([dict(id="us", h=1), dict(id="eu", h=9, about=True), dict(id="world", h=2, europa=False), dict(id="old", h=25, about=True), dict(id="us2", h=3)])
    check("先放标题真讲欧洲的，再拿欧洲媒体的别的消息补；全球媒体的、超过 24 小时的不放", got == ["eu", "us", "us2"], got)
    got = front([dict(id="de1", h=5, event="x"), dict(id="en1", h=1, event="x", lang="en"), dict(id="de2", h=2, event="x", name="b"), dict(id="y", h=7)])
    check("同一件事只放一条，挑读者那种语言的，同语言里挑先报的", got == ["de1", "y"], got)
    pair = [dict(id="de1", h=5, event="x"), dict(id="en1", h=6, event="x", lang="en", about=True)]
    check("换成英文页，挑英文那条", (front(pair), front(pair, "en")) == (["de1"], ["en1"]), (front(pair), front(pair, "en")))
    got = front([dict(id="fr", h=1, lang="fr", about=True), dict(id="de", h=5, about=True), dict(id="es", h=2, lang="es"), dict(id="de2", h=6), dict(id="en", h=7, lang="en")])
    check("读者多半看不懂的法语、西班牙语：同一类里排在德语、英语后面", got == ["de", "fr", "de2", "en", "es"], got)
    pair = [dict(id="de1", h=5, event="x"), dict(id="fr1", h=1, event="x", lang="fr", about=True)]
    check("英文页、中文页上，同一件事只有德语和法语的：放德语那条", (front(pair, "en"), front(pair, "zh")) == (["de1"], ["de1"]), (front(pair, "en"), front(pair, "zh")))
    near = [*(dict(id=f"de{n}", h=n, about=True) for n in (1, 2, 3, 4)), dict(id="en9", h=9, lang="en", about=True)]
    far = [dict(id="en0", h=0.5, lang="en"), dict(id="de0", h=0.2)]
    check("英文页：都讲欧洲的，英语的先上；不讲欧洲的英语照旧排在后面", front(near + far, "en") == ["en9", "de1", "de2", "de3", "de4", "en0", "de0"], front(near + far, "en"))
    check("德文页：不分语言，讲欧洲的在前、新的在前", front(near + far) == ["de1", "de2", "de3", "de4", "en9", "de0", "en0"], front(near + far))
    check("中文页：手机上那三条全是德语，第三条换成讲欧洲的英语", front(near + far, "zh") == ["de1", "de2", "en9", "de3", "de4", "de0", "en0"], front(near + far, "zh"))
    check("中文页：讲欧洲的只有德语，就照旧，不拿不讲欧洲的来凑", front(near[:4] + far, "zh") == ["de1", "de2", "de3", "de4", "de0", "en0"], front(near[:4] + far, "zh"))
    flip = [*(dict(id=f"en{n}", h=n, lang="en", about=True) for n in (1, 2, 3)), dict(id="fr4", h=4, lang="fr", about=True), dict(id="de5", h=5, about=True)]
    check("中文页：三条全是英语的，换一条德语进来；读者多半看不懂的法语不算", (front(flip, "zh"), front(flip[:4], "zh")) == (["en1", "en2", "de5", "en3", "fr4"], ["en1", "en2", "en3", "fr4"]), (front(flip, "zh"), front(flip[:4], "zh")))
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
    small = K.FEED_URL["Sifted"]                             # 这一家回的是压缩过的
    site.pages[small] = (200, {"Content-Encoding": "gzip", "ETag": '"v1"'}, gzip.compress(body[small].encode()))
    r = go(0)
    asked = [u for _, u, _ in site.hits]
    check("头一轮：37 家各问一路", len(asked) == 37 == len({K.radar.site_of(u) for u in asked}) and r.good == 37, (len(asked), r.bad))
    check("报上本站网址，对方有事找得到人；要压缩过的，拆得开", all(f"+{K.SITE}/about.html" in h.get("User-Agent", "") and h.get("Accept-Encoding") == "gzip" for _, _, h in site.hits) and any(i["feed"] == "Sifted" for i in st.items), site.hits[0])
    site.pages[small] = T.tagged(body[small])
    took = {}
    with swapped(radar=types.SimpleNamespace(**{**vars(K.radar), "fetch_all": lambda urls, *more: took.update(zip(urls, [more[3].get(u) for u in urls])) or [ValueError("只看给了什么")] * len(urls)})):
        K.ask([(s, u) for s, u in K.lanes()], {})
    check("每一路都带着自己的几个域名去问：让转到别家去的不跟", len(took) == len(lanes) and all(own and K.radar.site_of(u) in own and set(lanes[u].hosts) <= set(own) for u, own in took.items()), {u: o for u, o in took.items() if not o})
    check("订阅源本来的网址，自己的规矩先过得去", not [u for u, own in took.items() if not K.radar.may_follow(u, own)], [u for u, own in took.items() if not K.radar.may_follow(u, own)])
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

    section("一家的内容让程序读不完")
    real, spun = K.read_feed, []

    def spin(feed, text):                                    # 真的让正则去绕半分钟：试试掐不掐得断
        if feed != "heise":
            return real(feed, text)
        spun.append(1)
        return re.search(r"(?:x+x+)+y", "x" * 30)
    st = K.EMPTY._replace(on=True)
    with swapped(read_feed=spin, PARSE_LIMIT=0.5):
        site.pages[heise] = T.tagged(body[heise])
        began, r = time.monotonic(), go(1)
    check("到点掐断，只丢这一家，别家照常", spun and time.monotonic() - began < 20 and [b for b in r.bad if b.startswith("heise online")] == ["heise online（读了 0.5 秒还没读完）"] and r.good >= 30 and len(st.items) >= 30, (r.bad, r.good, time.monotonic() - began))
    check("掐完闹钟关了，不会过一会儿又响", signal.getitimer(signal.ITIMER_REAL)[0] == 0 and signal.getsignal(signal.SIGALRM) == signal.SIG_DFL)

    section("来源一直说没变（304）：隔一周也整份读一遍，见过的不会忘")
    rows = [(f"KI: {word(i)} trifft {word(40000 + i)}", f"https://www.heise.de/news/{word(i).lower()}-{12700001 + i}.html", i + 1 if i < 3 else 90 + i * 9) for i in range(25)]
    st, site.pages[heise], whole = K.EMPTY._replace(on=True), T.tagged(rss([(t, u, a + (NOW - clock) / H(1)) for t, u, a in rows])), 0
    for n in range(33):
        r = go(24)
        whole += sum(u == heise and "If-None-Match" not in h for _, u, h in site.hits)
    check("一天问一次，三十三天里整份读了四次，别的都是 304", whole == 4 and not [b for b in r.bad if b.startswith("heise")], (whole, r.bad))
    site.pages[heise] = rss([(t, u, 0.1 + i / 100 + (NOW - clock) / H(1) - 24) for i, (t, u, _) in enumerate(rows)])
    r = go(24)
    check("之后整批改成今天的日期：一条都不收", not [i for i in st.items if i["feed"] == "heise"] and r.dropped["超过 72 小时"] >= 25 and not r.flood, (r.dropped, r.flood))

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
        self.serial, self.stuck = 0, False
        self.publish(3)

    def gh(self, *args):
        self.calls.append(" ".join(args))
        if self.broken:
            raise K.Lost(self.broken)
        if args[0] == "run":
            return K.iso(self.deploys[-1]) if self.deploys else ""
        if args[2] == "pages-deploy.yml":
            self.deploys.append(self.clock.now)
            if not self.stuck:                               # stuck：叫了部署，可网上一直没变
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
                rows.append((f"KI: {word(self.serial)} {word(20000 + self.serial * 7)}", f"https://www.{s.hosts[0]}/news/{self.serial}", self.fresh()))
            if s.kind != "官":                               # 大厂自己的 AI 博客不看标题，别的都该把这条挡下
                rows.append(("Wetter bleibt am Wochenende freundlich", f"https://www.{s.hosts[0]}/news/wetter", 1))
            self.site.pages[u] = rss(rows)

    def fresh(self, hours=0.02):
        """现在往前这么多小时，换成 rss() 认的写法。"""
        return hours + (NOW - self.clock.now) / H(1)

    def feed(self, name, *rows):
        """一家的几路都换成这几条：(标题, 网址, 几小时前)。"""
        for s, u in K.lanes():
            if s.feed == name or K.radar.site_of(u) == K.radar.site_of(K.FEED_URL[name]):
                self.site.pages[u] = rss([(t, url, self.fresh(h)) for t, url, h in rows])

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
        """数据分支上接一个提交，把这一个文件换成 text；None 是删掉它。返回新提交的编号。"""
        tip = self.tip()
        rows = {r.split("\t")[1]: r for r in K.git("ls-tree", "-z", tip).split("\0") if r}
        rows.pop(name, None)
        if text is not None:
            rows[name] = f"100644 blob {K.git('hash-object', '-w', '--stdin', data=text if isinstance(text, bytes) else text.encode()).strip()}\t{name}"
        new = git(self.root, "commit-tree", K.git("mktree", "-z", data="".join(r + "\0" for r in rows.values()).encode()).strip(), "-p", tip, "-m", "坏的").strip()
        git(self.root, "push", "-q", "origin", f"{new}:refs/heads/live-data")
        return new

    def tip(self):
        return git(self.far, "rev-parse", "live-data").strip()

    def store(self):
        return K.load()

    def shown(self):
        return json.loads((self.up / "api/v1/live.json").read_text(encoding="utf-8"))

    def titles(self):
        return {e["title"] for e in self.shown()["items"]}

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


@contextlib.contextmanager
def swapped(**new):
    """临时换掉程序里的几样东西。"""
    old = {k: getattr(K, k) for k in new}
    for k, v in new.items():
        setattr(K, k, v)
    try:
        yield old
    finally:
        for k, v in old.items():
            setattr(K, k, v)


def test_flow(site):
    section("第一次跑：默认是停，数据分支还不存在")
    with world(site) as w:
        code = w.go()
        check("什么都不做：不问别人，不建分支，不部署", code == 0 and not w.visits and w.heads() == ["main"] and w.asked == 0 and "开关是「停」" in w.log, w.log)
        w.quiet(K.splice, str(w.up))
        check("这时候部署：拼上空的那份", w.shown()["status"] == "paused" and not w.shown()["items"] and "停着" in w.said and (w.up / "assets/live-data.js").read_text(encoding="utf-8") == "window.LIVE_NOW = null;\n")
        check("停着的时候退回、清空、停、撤下认不得的：说没有，不建分支", [w.go("退回"), w.go("清空"), w.go("停"), w.go("撤下", "https://example.org/news/1")] == [1, 2, 0, 1] and w.heads() == ["main"], w.log)
        w.go("开")
        check("开：建数据分支，记下是谁开的，排一次马上跑，说清楚撤下的名单是空的", w.heads() == ["live-data", "main"] and w.store().on and "开" in w.store().note and w.calls[-1] == "workflow run live.yml -f action=跑一次" and "撤下的名单从空的开始" in w.page, w.calls)
        main = git(w.far, "rev-parse", "main")
        code = w.go()
        check("开了以后头一轮：条目进数据分支，叫一次部署，网上就有了", code == 0 and w.asked == 1 and len(w.store().items) == 111 == len(w.shown()["items"]) and w.shown()["status"] == "live", (w.asked, w.log[:300]))
        check("一家只问了一次", len(w.visits) == 37 and set(w.visits.values()) == {1}, w.visits.most_common(3))
        check("main 一个提交都没多", git(w.far, "rev-parse", "main") == main)
        check("运行页上写着新的几条、各是哪几家的、没放的几条，不写标题：运行页谁都看得到，撤下也够不着", "新 111 条" in w.page and "t3n 3" in w.page and "没说 AI 35" in w.page and "KI: " not in w.page + w.log, w.page[:200])
        files = git(w.far, "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", "live-data").split()
        check("数据分支里就这五个文件", sorted(files) == sorted(["README.md", "开关.txt", "撤下.json", "条目.json", "状态.json"]), files)
        who = set(git(w.far, "log", "--format=%an <%ae> %cn <%ce>", "live-data").strip().split("\n"))
        check("提交都署机器人的名字", who == {" ".join([f"{K.CI_BOT_NAME} <{K.CI_BOT_EMAIL}>"] * 2)}, who)

        before = w.tip()
        check("看：列出该在网上的和开关，什么都不写", w.go("看") == 0 and w.log.count("KI: ") == 111 and "开关：开" in w.log and not w.visits and w.tip() == before, w.log[-200:])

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
        check("下一轮一起上", w.asked == 1 and len(w.shown()["items"]) == 140 and all(b - a >= timedelta(minutes=55) for a, b in zip(w.deploys, w.deploys[1:]) if a > NOW), w.log[:300])

        seen, real = [], K.ask

        def look(turn, state):                              # 去问别人的那一刻，数据分支里该已经记着「这几家刚问过」
            book = K.load().state
            seen.append((K.iso(w.clock.now), [book["sites"].get(K.radar.site_of(u), {}).get("asked") for _, u in turn] + [book["feeds"].get(u, {}).get("asked") for _, u in turn], book["fails"][-1]["why"]))
            return real(turn, state)
        with swapped(ask=look):
            w.later().go()
        check("先记下要问谁、推上去了，才去问", len(seen) == 1 and len(seen[0][1]) == 74 and set(seen[0][1]) == {seen[0][0]} and seen[0][2] == K.CUT, str(seen)[:300])

        section("退回、撤下、停")
        w.later(), w.publish(1, {"heise", "t3n", "Sifted"})
        w.go()
        newest = [i for i in w.store().items if i["at"] == max(i["at"] for i in w.store().items)]
        check("退回：最近一批撤下来，马上部署，开关不动", len(newest) == 3 and w.go("退回") == 0 and w.asked == 1 and len(w.shown()["items"]) == 140 and w.store().on and not {i["id"] for i in newest} & {e["id"] for e in w.shown()["items"]} and "生效了" in w.page, w.log)
        w.later().go()
        check("下一轮又抓到它们：不放", len(w.store().items) == 140 and "撤下过的 3" in w.log and w.asked == 0, w.log[:300])
        one = w.shown()["items"][0]
        check("撤下一条，给网址", w.go("撤下", one["url"] + "?utm_source=x") == 0 and one["id"] not in {e["id"] for e in w.shown()["items"]} and w.asked == 1 and one["id"] in w.page and one["title"] not in w.page and one["url"] not in w.page + w.log, w.page)
        check("撤下一条，给编号", w.go("撤下", w.shown()["items"][0]["id"]) == 0 and len(w.shown()["items"]) == 138)
        tip = w.tip()
        check("撤下不存在的：说没找到，变红，不部署，一个字没写", w.go("撤下", "https://www.example.org/gibtsnicht") == 1 and w.asked == 0 and "没找到" in w.page and "::error::" in w.log and w.tip() == tip, w.log)
        check("我们收的那几家的，没找到也先记进名单", w.go("撤下", "https://www.heise.de/news/Kommt-noch-11999999.html") == 1 and "先记进撤下的名单" in w.page and w.asked == 0 and len(w.store().book) > 6, w.log)
        w.go("停")
        check("停：网上马上清空，条目还留在数据分支里", w.asked == 1 and w.shown()["status"] == "paused" and not w.shown()["items"] and not w.store().on and len(w.store().items) == 138 and "生效了" in w.page)
        w.later().go()
        check("停着的每小时：不问，不部署", not w.visits and w.asked == 0)
        w.go("开"), w.later().go()
        check("再开：旧的还在，一次部署", w.shown()["status"] == "live" and len(w.shown()["items"]) == 138 and w.asked == 1, (w.asked, w.log[:300]))
        last, had = w.shown()["items"][0], w.store()
        w.quiet(K.push, had._replace(items=[i for i in had.items if i["id"] != last["id"]]), "少了一条")
        check("数据里已经没有、网上还挂着的：照样撤得掉，标题的指纹也记下", w.go("撤下", last["url"]) == 0 and "撤下 1 条" in w.page and w.asked == 1 and last["id"] not in {e["id"] for e in w.shown()["items"]}
              and set(K.prints(last["url"], last["title"])) <= set(w.store().book), w.page)


def test_withdrawn(site):
    section("撤下的不会自己回来")
    with world(site) as w:
        w.go("开"), w.go()
        w.feed("t3n", ("KI-Agenten bei Zalando: Das steckt dahinter", "https://t3n.de/news/ki-agenten-zalando-1734567/", 0.1), ("OpenAI baut in Köln ein KI-Labor", "https://t3n.de/news/openai-koeln-1734999/", 0.1))
        w.later().go()
        check("（先有这两条）", {"KI-Agenten bei Zalando: Das steckt dahinter", "OpenAI baut in Köln ein KI-Labor"} <= w.titles(), w.log[:300])
        w.go("撤下", "https://t3n.de/news/ki-agenten-zalando-1734567/")
        w.feed("t3n", ("Zalando schickt KI-Agenten in den Kundendienst", "https://t3n.de/news/zalando-kundendienst-ki-1734567/", 0.1), ("OpenAI baut in Bonn ein KI-Labor", "https://t3n.de/news/openai-bonn-1734999/", 0.1))
        was = {e["id"]: e["title"] for e in w.shown()["items"]}
        w.later().go()
        now = {e["id"]: e for e in w.shown()["items"]}
        check("来源改了标题、网址跟着变、编号没变：撤下的照样不收", "Zalando schickt KI-Agenten in den Kundendienst" not in w.titles() and "撤下过的 1" in w.log, w.log[:300])
        moved = [k for k, t in was.items() if t == "OpenAI baut in Köln ein KI-Labor"][0]
        check("没撤的：还是原来那一条，标题和网址换成新的，网上也跟着换", moved in now and (now[moved]["title"], now[moved]["url"]) == ("OpenAI baut in Bonn ein KI-Labor", "https://t3n.de/news/openai-bonn-1734999/") and len(now) == len(was) and w.asked == 1, now.get(moved))
        for days in (15, 60, 400):
            w.later(24 * days - (w.clock.now - NOW) / H(1)), w.publish(1)
            w.feed("t3n", ("KI-Agenten bei Zalando: Das steckt dahinter", "https://t3n.de/news/ki-agenten-zalando-1734567/", 0.1))
            w.go()
        check("过了十五天、两个月、一年多，来源换个时间又挂出来：不收", w.titles() and not any("Zalando" in t for t in w.titles()) and "撤下过的 1" in w.log, w.log[:300])
        book = w.store().book
        check("名单里只有指纹和日期，没有标题和网址", len(book) == 3 and all(re.fullmatch(r"[0-9a-f]{12}|[0-9a-f]{16}", k) and K.when(v) for k, v in book.items()), book)

        section("撤下：几家在报的")
        same_ = "Bundestag beschließt neues KI-Gesetz mit scharfen Auflagen"
        w.feed("heise", (same_, "https://www.heise.de/news/KI-Gesetz-11200001.html", 0.3)), w.later().go()
        w.feed("Golem", (same_, "https://www.golem.de/news/ki-gesetz-2612-300001.html", 0.2)), w.feed("Handelsblatt-Schlagzeilen", ("Bundestag beschließt neues KI-Gesetz mit scharfen Auflagen für Konzerne", "https://www.handelsblatt.com/politik/ki-gesetz/100200301.html", 0.2))
        w.feed("The Decoder", ("Bundestag passes new AI law with strict requirements", "https://the-decoder.com/bundestag-ai-law/", 0.2)), w.later().go()
        rows = [e for e in w.shown()["items"] if "Bundestag" in e["title"]]
        head = next((e for e in rows if e["lang"] == "de"), {})
        check("（三家德文的并成一条，英文另一条）", len(rows) == 2 and head.get("n_sources") == 3 and head["source"]["name"] == "heise online" and rows[0]["event"] == rows[1]["event"], rows)
        w.go("撤下", "https://www.golem.de/news/ki-gesetz-2612-300001.html")
        rows = [e for e in w.shown()["items"] if "Bundestag" in e["title"]]
        check("撤的是「几家在报」里的一家：只少这一家，挂在外头的那条还在，标题一样也不连累", len(rows) == 2 and {e["n_sources"] for e in rows} == {1, 2} and "golem.de" not in json.dumps(rows), rows)
        code = w.go("撤下", head["url"])
        rows = [e for e in w.shown()["items"] if "Bundestag" in e["title"]]
        check("撤的是挂在外头的那一条：别家的不会顶上来；别的语言那条只提一句，不动它", code == 0 and [e["lang"] for e in rows] == ["en"] and "撤下 2 条" in w.page and rows[0]["id"] in w.page and "别的语言的 1 条" in w.page, (rows, w.page))
        w.feed("ZEIT-Digital", (same_, "https://www.zeit.de/digital/2026-12/ki-gesetz-bundestag", 0.1)), w.later().go()
        check("后来又有一家用一模一样的标题：也不收", "撤下过的" in w.log and same_ not in w.titles(), w.log[:300])

        section("撤下：贴进来的东西五花八门")
        for n, paste in enumerate(("http://www.sifted.eu/articles/{}", "sifted.eu/articles/{}/", "<https://sifted.eu/articles/{}>.", " https://sifted.eu/articles/{}?utm_source=x#top ", "„https://sifted.eu/articles/{}“", "ID", "[Helsing baut Drohnen](https://sifted.eu/articles/{})", "https://m.sifted.eu/articles/{}?amp=1")):
            slug = f"helsing-{word(n).lower()}"
            w.feed("Sifted", (f"Helsing hires {word(n)} to build AI drones in {word(900 + n * 31)}", f"https://sifted.eu/articles/{slug}", 0.1)), w.later().go()
            there = [e for e in w.shown()["items"] if word(n) in e["title"]]
            code = w.go("撤下", there[0]["id"].upper() if paste == "ID" else paste.format(slug)) if there else "没先收进来"
            check(f"认得：{paste.format('…')}", code == 0 and not [e for e in w.shown()["items"] if word(n) in e["title"]], (code, w.log[-300:]))
        check("从地址栏抄来、没转码的也认得", K.aim("https://www.heise.de/news/Künstliche-Intelligenz-für-alle-11123456.html")[0] & set(K.prints("https://www.heise.de/news/K%C3%BCnstliche-Intelligenz-f%C3%BCr-alle-11123456.html")) != set())
        tip = w.tip()
        aim = lambda x: K.aim(x)[0] & set(K.prints("https://www.heise.de/news/KI-greift-an-11123456.html")) != set()
        check("手机版、AMP、Markdown 的各种写法都认得", all(map(aim, ("https://m.heise.de/news/KI-greift-an-11123456.html", "https://www.heise.de/news/KI-greift-an-11123456.html?amp=1", "https://www.heise.de/news/KI-greift-an-11123456.html?wt_mc=x&amp", "https://mobil.heise.de/news/KI-greift-an-11123456.html/amp",
              "[KI greift an](https://www.heise.de/news/KI-greift-an-11123456.html)", '- [KI \\[neu\\] greift an](<https://www.heise.de/news/KI-greift-an-11123456.html> "heise").', "[https://www.heise.de/news/KI-greift-an-11123456.html](https://www.heise.de/news/KI-greift-an-11123456.html)"))))
        two = ("[a](https://sifted.eu/articles/eins) [b](https://sifted.eu/articles/zwei)", "[https://sifted.eu/articles/eins](https://sifted.eu/articles/zwei)")
        check("看不懂的、贴了两条的、写的和连的不是一条的：说清楚什么都没动，变红", [w.go("撤下", x) for x in ("die Meldung von gestern", "heise.de", "https://", "12345", *two)] == [2] * 6 and "什么都没动" in w.page and "::error::什么都没动" in w.log and w.asked == 0 and w.tip() == tip, w.log)

        section("清空：旧标题不留在数据分支的历史里")
        gone, st, tip = "KI-Agenten bei Zalando: Das steckt dahinter", w.store(), w.tip()
        old = lambda: any(gone in git(w.far, "cat-file", "blob", o) for o in {r.split()[2] for c in git(w.far, "rev-list", "live-data").split() for r in git(w.far, "ls-tree", c).splitlines()})
        check("（清空之前，历史里翻得到撤下的标题）", old())
        push, n = K.push, []

        def beaten(store, message, afresh=False):           # 正要换掉的时候，别人先推了一条撤下
            if afresh and not n:
                n.append(1)
                other = K.load()
                push(other._replace(book={**other.book, "0" * 12: K.iso(w.clock.now)}), "别人")
            return push(store, message, afresh)
        with swapped(push=beaten):
            code = w.go("清空")
        new = w.store()
        check("历史只剩一个提交，撤下的标题翻不到了；开关、名单照旧，别人刚推的也在", code == 0 and git(w.far, "rev-list", "--count", "live-data").strip() == "1" and not old() and new.on and new.note == st.note and {**new.book, **st.book} == new.book and set(new.book) - set(st.book) == {"0" * 12} and not new.items and w.tip() != tip,
              (code, len(new.book), len(st.book), w.log[-300:]))
        check("main 和别的分支没碰", w.heads() == ["live-data", "main"] and git(w.far, "rev-parse", "main") == git(w.root, "rev-parse", "main"))
        w.go()
        check("清空完马上又跑：一小时没满，不会再去问一遍", not w.visits, w.visits)
        w.feed("t3n", (gone, "https://t3n.de/news/ki-agenten-zalando-1734567/", 0.1)), w.publish(1, {"heise"}), w.later().go()
        check("下一轮重新收，撤下的还是不收", w.shown()["items"] and gone not in w.titles() and "撤下过的" in w.log and w.asked == 1, w.log[:300])


def test_brakes(site):
    section("点错了：什么都不动，变红")
    with world(site) as w:
        w.go("开"), w.go()
        url, tip = w.shown()["items"][0]["url"], w.tip()
        for name in ("跑一次", "开", "退回", "清空"):
            code = w.later().go(name, url)
            check(f"填了网址，动作是「{name}」", code == 2 and "::error::什么都没动" in w.log and "动作选「撤下」" in w.page and w.tip() == tip and w.asked == 0 and not w.visits, w.log)
        check("选了「撤下」，没填网址：说得出少了什么", w.go("撤下") == 2 == w.go("撤下", "  ") and "什么都没动" in w.page and "网址那一格却是空的" in w.page and w.tip() == tip, w.page)
        check("「停」带了网址：照样停", w.go("停", url) == 0 and not w.store().on and not w.shown()["items"] and "填的网址没用上" in w.page and url not in w.page)

    section("网上真变了才说成了")
    with world(site) as w:
        w.go("开"), w.go()
        w.later(), w.publish(1, {"heise", "t3n"}), w.deploys.append(w.clock.now - H(0.4)), w.go()
        waiting = [i for i in w.store().items if i["id"] not in {e["id"] for e in w.shown()["items"]}]
        w.stuck = True
        code = w.go("撤下", waiting[0]["url"])
        check("要撤的还没上网，部署又一直没动静：不能看一眼网上没有就说成了", waiting and code == 1 and "还没有生效" in w.page and "生效了" not in w.page, w.page)
        short = "还没有生效，只差部署：数据已经改好，网上还是旧的。点 Actions → pages-deploy → Run workflow，变绿就好；"
        red = [(w.go(*args), f"::error::{short}" in w.log and short in w.page and "开关.txt" not in w.log and w.asked == 2) for args in (("撤下", w.shown()["items"][0]["url"]), ("退回",), ("清空",), ("停",))]
        check("撤下、退回、清空、停：部署没生效就变红，先说只差部署，再说点哪里，不叫人去改开关文件；中间再叫一次部署", red == [(1, True)] * 4, (red, w.page[-300:]))
        code = w.later().go()
        check("停着，网上还挂着：每小时那条接着清，清不掉也变红", code == 1 and w.asked == 2 and short in w.page and w.shown()["items"], w.log[:300])
        w.quiet(K.splice, str(w.up))                         # 人照着那句话，自己去点了一次部署
        check("照那句话点一次部署，网上就清掉了", not w.shown()["items"] and w.go() == 0 and w.asked == 0)
        w.stuck = False
        w.go("开"), w.go()
        w.stuck = True
        w.go("停")
        w.stuck = False
        code = w.later().go()
        check("清掉了就变绿", code == 0 and not w.shown()["items"] and "生效了" in w.page and w.asked == 1, w.log[:300])

        w.go("开"), w.later().go()
        reads, real, there = [], K.online, len(w.shown()["items"])

        def slow(tries=3):                                  # 部署要一阵子才好：读到第五次才变
            reads.append(1)
            if len(reads) == 5:
                w.stuck = False
                w.quiet(K.splice, str(w.up))
            return real(tries)
        w.stuck = True
        with swapped(online=slow):
            code = w.go("停")
        check("要等一会儿才变：等到了才说成了", there > 100 and code == 0 and len(reads) == 5 and "生效了" in w.page and not w.shown()["items"], (code, len(reads), w.page))
        w.go("开"), w.later().go()
        calls, gh = [], K.gh

        def moody(*args):                                   # 头两次叫部署都没叫成
            calls.append(args)
            if args[0] == "workflow" and args[2] == "pages-deploy.yml" and sum(a[2] == "pages-deploy.yml" for a in calls if a[0] == "workflow") <= 2:
                raise K.Lost("gh workflow run：HTTP 502")
            return gh(*args)
        with swapped(gh=moody):
            code = w.go("停")
        check("叫部署一时叫不动：接着叫，叫成了、网上变了才算", code == 0 and w.asked == 1 and not w.shown()["items"], w.log)
        w.go("开"), w.later().go()
        w.broken = "HTTP 403: Resource not accessible"
        code = w.go("停")
        check("一直叫不动：变红，写明白是叫不动", code == 1 and "部署没叫成：HTTP 403" in w.page and short in w.page and not w.store().on, w.page)
        w.broken = ""
        real_git = K.git

        def hiccup(*args, **more):                          # 网络打了个嗝
            if args[0] == "ls-remote" and not calls[-1] == "嗝":
                calls.append("嗝")
                raise K.Lost("git ls-remote：Could not resolve host")
            return real_git(*args, **more)
        with swapped(git=hiccup):
            code = w.go("停")
        check("碰上网络打嗝：再试一次，照样停得下来", code == 0 and calls[-1] == "嗝" and not w.shown()["items"], w.log)

        w.go("开"), w.later().go()
        one = w.shown()["items"][0]
        w.stuck = True
        w.go("撤下", one["url"])
        code = w.later(0.1).go()
        check("撤下过的还挂在网上：每小时那条不等满一小时，马上再叫，没下来就变红", code == 1 and w.asked == 2 and "撤下过的" not in w.log.split("还没有生效")[0] and short in w.page
              and "刚部署过" not in w.page and w.store().state["deploy"]["at"] == K.iso(w.clock.now), w.log[:400])
        w.stuck = False
        code = w.later(0.1).go()
        check("下来了就变绿", code == 0 and w.asked == 1 and one["id"] not in {e["id"] for e in w.shown()["items"]} and "撤下过的 1 条还挂在网上，清掉了" in w.page, w.log[:400])

        body, ours = (w.up / "api/v1/live.json").read_bytes(), site.default

        def cut(door):                                      # 说好这么长，传一半就挂了
            door.send_response(200), door.send_header("Content-Length", str(len(body))), door.end_headers()
            door.wfile.write(body[:len(body) // 2])
            door.close_connection = True

        def junk(door):                                     # 第一行就是乱码
            door.wfile.write(b"\x00\x01\r\n\r\n")
            door.close_connection = True
        red = []
        for page in (cut, junk):
            site.default = lambda url: page if url.startswith("https://news.example/") else None
            one, had = w.store().items[0], len(w.store().items)
            red.append((w.go("撤下", one["url"]), len(w.store().items) < had, "不知道生效了没有：数据已经改好，网上这会儿读不到。点 Actions → pages-deploy → Run workflow，" in w.page and "还没有生效" not in w.page and "Traceback" not in w.log))
        site.default = ours
        check("网站的应答断在一半、是乱码：「撤下」不崩，数据里先撤掉，变红，照实说不知道生效了没有、点哪里", red == [(1, True, True)] * 2, (red, w.log[-300:]))
        check("恢复了就清得掉", w.later(0.1).go() == 0 and len(w.shown()["items"]) == len(K.listed(w.store(), w.clock.now)), w.log[:300])
        with swapped(save=lambda *a, **k: 1 / 0):
            code = w.go("停")
        check("随便出什么错，都写上备用办法，不是一堆看不懂的报错", code == 1 and w.page.startswith("「停」没办成。过几分钟再点一次「停」。") and "备用办法" in w.page and "原因：程序出错 ZeroDivisionError" in w.page and "Traceback" not in w.log, w.page[:300])

        git(w.root, "push", "-q", "origin", ":refs/heads/live-data")      # 有人手动删了数据分支
        check("分支没了，网上还挂着：看得见，清掉", w.shown()["items"] and w.go() == 0 and w.asked == 1 and not w.shown()["items"] and "清掉了" in w.page, w.log[:300])

    section("撤不下来的时候，话要说对：先说现在什么样，再说点哪里")
    with world(site) as w:
        w.go("开"), w.go()
        one, ours, real_git = w.shown()["items"][0], site.default, K.git
        w.quiet(K.push, w.store()._replace(items=[i for i in w.store().items if i["id"] != one["id"]]), "数据里已经没有了")
        site.default = lambda url: None                      # 网站这会儿读不到，其实那条还挂着
        code = w.go("撤下", one["url"])
        site.default = ours
        check("数据里没有、网上读不到：照实说不知道，叫人过几分钟再点，不说「网上也没有」", code == 1 and w.page.startswith("不知道网上还有没有这一条：数据里没有，网站这会儿读不到。过几分钟再点一次「撤下」。")
              and "网上也没有" not in w.log and "没东西可撤" not in w.log and "以后也不会收" in w.page and one["id"] in {e["id"] for e in w.shown()["items"]}, w.page)
        check("照那句话再点一次：撤掉了", w.go("撤下", one["url"]) == 0 and one["id"] not in {e["id"] for e in w.shown()["items"]} and "生效了" in w.page, w.page)
        site.default = lambda url: None
        check("读不到的时候填错了网站：说得出不是我们的来源", w.go("撤下", "https://www.example.org/ki-gibt-es-nicht") == 1 and w.page.startswith("不知道网上还有没有这一条") and "这个网站不是快讯的来源。看看是不是抄错了。" in w.page, w.page)
        site.default = ours

        def deaf(*args, **more):                             # GitHub 一直不让推
            if args[0] == "push":
                raise K.Lost("git push：The requested URL returned error: 500")
            return real_git(*args, **more)
        two, tip = w.shown()["items"][0], w.tip()
        with swapped(git=deaf):
            said = {name: (w.go(name, two["url"] if name == "撤下" else ""), w.page, w.log) for name in ("撤下", "退回", "停", "清空", "开")}
        check("推不上去：什么都没变，变红，头一句说没办成、网上没变、过几分钟再点", w.tip() == tip and w.asked == 0 and all(code == 1 and page.startswith(f"「{name}」没办成，网上没变。过几分钟再点一次「{name}」。") and f"::error::「{name}」没办成，网上没变。" in log
              and "原因：git push：The requested URL returned error: 500" in page and "Traceback" not in log for name, (code, page, log) in said.items()), said)
        check("等不及的，写上备用办法；「开」没开成的不叫人去停", [("备用办法" in page and "打开 live-data 分支的 开关.txt，把第一行改成「停」" in page and "点 Actions → pages-deploy → Run workflow" in page) for _, page, _ in said.values()] == [True] * 4 + [False], said)
        check("撤下、退回：还要写明以后先补点，再开；停、清空的不用", ["以后要再开，先补点一次「撤下」，再点「开」，不然这一条会回来。" in said["撤下"][1], "以后要再开，先补点一次「退回」，再点「开」，不然这一批会回来。" in said["退回"][1],
              *("会回来" in said[k][1] for k in ("停", "清空", "开"))] == [True, True, False, False, False], said)
        w.spoil("开关.txt", "停\n"), w.quiet(K.splice, str(w.up))      # 照备用办法，手工停了整块
        empty = not w.shown()["items"]
        w.go("撤下", two["url"]), w.go("开"), w.later().go()
        check("照这几句话做一遍：整块停了；先补撤，再开，那一条没有回来", empty and w.shown()["items"] and two["id"] not in {e["id"] for e in w.shown()["items"]}, w.page[:300])


def test_broken_data(site):
    section("数据分支里的文件坏了，「停」也停得下来")
    bad = {"条目.json": ("[{", "{}", '[{"id": 1}]', '[{"id": "a", "title": "KI", "url": "https://a.example", "feed": "heise", "pub": "gestern", "at": "2026-12-24T10:00:00Z"}]', b"\xff\xfe", None),
           "状态.json": ("", "[]", '{"sites": []}', '{"sites": {"heise.de": 3}}', '{"fails": [1]}', '{"seen": {"a": 5}}', '{"deploy": 7}', "[" * 200000, None),
           "撤下.json": ("{", "[]", '{"a": 1}', b"\x80", None), "开关.txt": (b"\xff\xfe",)}
    with world(site) as w:
        w.go("开"), w.go()
        first = w.shown()["items"][0]
        w.go("撤下", first["url"])
        good, on = w.store(), w.shown()
        for name, texts in bad.items():
            wrong = []
            for text in texts:
                w.quiet(K.push, good._replace(tip=w.tip()), "好的")
                w.quiet(K.splice, str(w.up))
                assert len(w.shown()["items"]) == len(on["items"])
                w.spoil(name, text)
                red = w.later().go()
                if not (red == 1 and "坏了" in w.page and "点一次「停」或者「开」" in w.page and not w.visits):
                    wrong.append(("每小时那条", str(text)[:40], red, w.log[:200]))
                if w.quiet(K.splice, str(w.up)) or w.shown()["items"] or "坏了" not in w.said:
                    wrong.append(("部署", str(text)[:40], w.said))
                (w.up / "api/v1/live.json").write_text(K.as_json(on), encoding="utf-8")      # 网上还是坏掉之前的样子
                code, now = w.go("停"), w.store()
                if code or now.on or w.shown()["items"] or w.asked != 1 or now.items != good.items or now.book != good.book or "修好了" not in w.page and name != "开关.txt":
                    wrong.append(("停", str(text)[:40], code, now.on, len(now.items), len(now.book), w.log[:300]))
            check(f"{name} 坏成 {len(texts)} 种样子：开着的变红、一条不放；点「停」都停得下来，条目和撤下的名单从历史里换回来", not wrong, wrong[:2])
        w.quiet(K.push, good._replace(tip=w.tip()), "好的")
        w.spoil("撤下.json", "{")
        second = [i for i in good.items if i["id"] != first["id"]][0]
        check("坏着的时候点「撤下」：照样撤，连名单一起修好", w.go("撤下", second["url"]) == 0 and set(good.book) < set(w.store().book) and second["id"] in w.store().book and "换回了历史里最后一份好的" in w.page, w.log[:300])
        w.spoil("条目.json", "[")
        check("点「开」也修得好", w.go("开") == 0 and len(w.store().items) == len(good.items) - 1 and w.later().go() == 0 and w.shown()["items"], w.log[:300])
        w.spoil("状态.json", "x")
        check("坏着的时候点「撤下」，那条却找不到：变红，坏的照样修好", w.go("撤下", "https://www.example.org/ki-gibt-es-nicht") == 1 and "没找到这一条" in w.page and "修好了" in w.page and w.later().go() == 0 and w.shown()["items"], w.log[:300])
        w.go("停"), w.spoil("状态.json", "x")
        check("停着的时候坏了：每小时那条安安静静，部署照常放空的", w.later().go() == 0 and "开关是「停」" in w.page and w.quiet(K.splice, str(w.up)) == 0 and not w.shown()["items"])
        w.go("清空")
        git(w.root, "push", "-q", "origin", ":refs/heads/live-data"), w.go("开")
        tree = K.git("mktree", "-z", data=f"100644 blob {K.git('hash-object', '-w', '--stdin', data='开'.encode()).strip()}\t开关.txt\0".encode()).strip()
        git(w.root, "push", "-qf", "origin", git(w.root, "commit-tree", tree, "-m", "从头就没有").strip() + ":refs/heads/live-data")
        check("历史里一份好的都没有：照样停得下来，说清楚撤下的名单没了", w.go("停") == 0 and not w.store().on and "以前撤下过的请再撤一次" in w.page and w.later().go() == 0, w.log[:300])


def test_watch(site):
    section("看门：连着三次没更新成就停")
    with world(site) as w:
        w.go("开"), w.go()
        pages, site.pages = site.pages, {}
        codes = [w.later().go() for _ in range(2)]
        check("头两次：记着，网上不动，运行页黄条", codes == [0, 0] and w.store().on and len(w.shown()["items"]) == 111 and "::warning::" in w.log and "连着第 2 次" in w.page, w.log[:300])
        code = w.later().go()
        check("第三次：停下来，运行变红，网上清空", code == 1 and not w.store().on and w.asked == 1 and not w.shown()["items"] and "::error::快讯停下来了" in w.log, w.log[:400])
        check("运行页上写明白：为什么停、每次什么原因、怎么再开", all(x in w.page for x in ("快讯停下来了", "连着 3 次没更新成", "这一轮不算数", "选「开」", "action=开")), w.page[:400])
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
        w.later(5).go()
        check("定时晚到，两次隔了五个小时：还是只算两次，不停", w.later(5).go() == 0 and w.store().on and "连着第 2 次" in w.page, w.log[:300])
        site.pages = pages
        w.later(12).go()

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
        w.stuck = True                                       # 叫了部署，可网上没变
        w.go()
        code = w.later().go()
        check("部署没生效：头一次不算没更新成，先重叫一次", code == 0 and w.asked == 1 and not w.store().state["fails"] and "没有生效" in w.page and "再叫一次" in w.page and "::warning::" not in w.log, w.log[:300])
        codes = [w.later().go() for _ in range(3)]
        check("重叫了还没好：才一次一次记，满三次就停", codes == [0, 0, 1] and not w.store().on and "没有生效" in w.page, (codes, w.log[:300]))
        w.go("开")
        w.stuck = False
        w.later().go()
        check("人再开：旧的部署账也勾销，不会一上来又记一笔", w.store().on and not w.store().state["fails"] and w.shown()["items"], (w.store().state["fails"], w.log[:300]))
        w.later(), w.publish(1, {"heise"})
        w.stuck = True
        w.go()
        w.stuck = False
        w.later().go()
        check("重叫一次就好了：什么都没记", w.asked == 1 and not w.store().state["fails"] and len(w.shown()["items"]) == len(K.listed(w.store(), w.clock.now)), w.log[:300])

    section("防刷屏：先按家看，只丢刷屏的那一家")
    with world(site) as w:
        w.go("开"), w.go(), w.later().go()                    # 两路的都问过一遍
        base = len(w.store().items)
        many = lambda k, n: [(f"KI: {word(5000 + k * 97 + i)} trifft {word(30000 + k * 89 + i * 7)}", f"https://www.heise.de/news/Meldung-{word(k + i).lower()}-{12000001 + k * 100 + i}.html", 0.1 + i / 5) for i in range(n)]
        w.later(), w.publish(1, {"t3n", "Golem", "Sifted"}), w.feed("heise", *many(0, K.FLOOD + 1))
        code, had = w.go(), {i["id"] for i in w.store().items}
        check("一家一次来 26 条：只丢这一家的，别家三条照收，不停，黄条", code == 0 and w.store().on and len(had) == base + 3 and "heise online 26 条" in w.page and "::warning::快讯有来源一次来得太多" in w.log and "新 3 条" in w.page, w.log[:400])
        renamed = [(t.replace("trifft", "besucht"), u.replace("Meldung-", "Neu-"), h) for t, u, h in many(0, 5)]
        w.feed("heise", *renamed, ("KI-Pflege in Jena startet", "https://www.heise.de/news/KI-Pflege-12999991.html", 0.1)), w.later().go()
        check("挡下的那一批以后也不收，改了标题也认得；这一家别的新消息照收", len(w.store().items) == base + 4 and "先前跳过的 5" in w.page and "KI-Pflege in Jena startet" in w.titles(), w.log[:400])
        w.feed("heise", *many(3, K.FLOOD)), w.later().go()
        check("一家来 25 条：不算刷屏", len(w.store().items) == base + 29 and w.store().on, (len(w.store().items), w.log[:300]))
        stay, old = w.titles(), [(t, u, 0.1) for t, u, _ in many(6, 10)]
        w.feed("heise", *many(3, K.FLOOD), *old), w.later(), w.publish(1, {"t3n"}), w.go()
        check("一家冒出 10 条同一刻的：这 10 条不上网，原来的一条没挤掉，别家照收，黄条写明白", len(w.store().items) == base + 30 and stay < w.titles() and not w.titles() & {t for t, *_ in old} and w.store().on
              and "新 1 条" in w.page and "或者 8 条以上挤在十分钟里），这一批没放，14 天内不收；别的照常：heise online 10 条挤在同一刻" in w.page and "::warning::快讯有来源一次来得太多，这家的这一批没放：heise online 10 条挤在同一刻" in w.log, w.log[:500])
        w.feed("heise", *many(3, K.FLOOD), *old), w.later().go()
        check("下一轮又换成刚才的日期：还是不收", len(w.store().items) == base + 30 and "先前跳过的 10" in w.page and not w.titles() & {t for t, *_ in old}, w.log[:400])

        w.later(), w.publish(3)
        code = w.go()
        check("各家都不超，合起来一小时多出一百来条：一条不放，停下来，写明白是哪几家", code == 1 and not w.store().on and len(w.store().items) == base + 30 and not w.shown()["items"] and "一次多出 111 条新的" in w.page and "最多该有 42 条" in w.page and "3 条" in w.page, w.page[:300])
        check("这一批没记进哪本名单", len(w.store().state["blocked"]) == 72 and not w.store().book, len(w.store().state["blocked"]))
        w.go("开"), w.later().go()
        check("人看过再开：那一批照收", w.store().on and len(w.store().items) == base + 30 + 111 and w.asked == 1, (len(w.store().items), w.log[:300]))
        w.go("停"), w.later(12), w.publish(2), w.go("开")
        code = w.go()
        check("隔了半天才跑：允许多一点", code == 0 and w.store().on and len([i for i in w.store().items if i["at"] == K.iso(w.clock.now)]) == 74, w.log[:300])
        w.later(4), w.publish(2)
        check("最忙的时候隔四小时来 74 条（30 + 12 × 4 = 78）：不停", w.go() == 0 and w.store().on, w.log[:300])

    section("头一次收某一家：攒了三天的，只要最新十条；旧文章改了日期也上不了首页")
    with world(site) as w:
        many = [(f"KI: {word(7000 + i)} trifft {word(33000 + i * 7)}", f"https://www.heise.de/news/Meldung-{word(i).lower()}-{12800001 + i}.html", 1 + i * 2.3) for i in range(60)]
        w.feed("heise", *many), w.go("开")
        code = w.go()
        mine = lambda: [i["title"] for i in w.store().items if i["feed"] == "heise"]
        check("能放的 31 条，收最新的 10 条；运行页写明白，不算刷屏", code == 0 and mine() == [t for t, _, _ in many[:10]] and "只收最新的 10 条，别的当看过了：heise online 31 条" in w.page and "来得太多" not in w.page, w.page[:500])
        w.feed("heise", ("KI-Pflege in Jena startet", "https://www.heise.de/news/KI-Pflege-12999991.html", 0.05), *((t, u, 0.1 + i / 100) for i, (t, u, _) in enumerate(many))), w.later().go()
        page = (w.up / "assets/live-data.js").read_text(encoding="utf-8")
        check("下一轮，60 条连同没收的旧文章全改成刚才发的：只有真新的那条上首页，别的一条都不来", mine() == ["KI-Pflege in Jena startet", *(t for t, _, _ in many[:10])] and "KI-Pflege in Jena" in page and not [t for t, _, _ in many[10:] if t in page] and "heise online 1。" in w.page, (mine(), w.page[:400]))
        check("原来那 10 条照头一次的时间算，不变成刚才发的", [e["published_utc"] for e in w.shown()["items"] if e["title"] == many[0][0]] == [K.iso(NOW - H(1))], w.log[:300])

    section("改了标题、不合规矩了的，网上也跟着变")
    with world(site) as w:
        w.go("开"), w.go()
        a, b = ("https://www.heise.de/news/Eins-12100001.html", "https://www.heise.de/news/Zwei-12100002.html")
        w.feed("heise", ("KI-Verodnung tritt in Kraft", a, 0.2), ("KI-Agenten für den Mittelstand kommen", b, 0.2)), w.later().go()
        w.feed("heise", ("KI-Verordnung tritt in Kraft", a, 1.2), ("KI-Agenten für den Mittelstand kommen", b, 1.2)), w.later().go()
        check("来源把错字改了：网上跟着改", w.asked == 1 and "KI-Verordnung tritt in Kraft" in w.titles() and "KI-Verodnung tritt in Kraft" not in w.titles(), w.log[:300])
        w.feed("heise", ("KI-Verordnung tritt in Kraft", a, 2.2), ("Anzeige: KI-Agenten für den Mittelstand kommen", b, 2.2)), w.later().go()
        check("改成了广告：网上拿掉", w.asked == 1 and not any("Mittelstand" in t for t in w.titles()), w.log[:300])
        w.later().go()
        check("都没变：不部署", w.asked == 0, w.log[:300])
        w.feed("heise", ("KI-Verordnung tritt in Kraft", a, 4.2), ("KI-Verordnung tritt heute in Kraft", a, 4.2)), w.later().go(), w.later().go()
        check("一份订阅源里同一篇列了两遍、标题两个样：听头一遍的，不来回变", w.asked == 0 and "KI-Verordnung tritt in Kraft" in w.titles(), w.log[:300])


def test_races(site):
    section("两个任务撞上")
    with world(site) as w:
        w.go("开")
        push, n = K.push, []

        def beaten(store, message, afresh=False):           # 每次要推之前，别人先推了一个
            if len(n) < 3 and message.endswith("条"):
                n.append(1)
                other = K.load()
                push(other._replace(book={**other.book, f"{len(n):012x}": K.iso(w.clock.now)}), "别人")
            return push(store, message, afresh)
        K.push = beaten
        w.go()
        K.push = push
        check("别人抢先推了三次：重读重算再推，两边的都在", len(n) == 3 and len(w.store().items) == 111 and len(w.store().book) == 3 and w.asked == 1, (len(n), len(w.store().items)))
        base = w.store()
        os.environ.update(GIT_AUTHOR_DATE="2026-12-24T12:00:00Z", GIT_COMMITTER_DATE="2026-12-24T12:00:00Z")
        check("同一秒写出一模一样的提交：只有一个算抢到", [K.push(base, "同一句话"), K.push(base, "同一句话")] == [True, False])
        check("清空也一样：分支已经不在它看见的地方，就不换", K.push(base, "清空", afresh=True) is False and git(w.far, "log", "-1", "--format=%s", "live-data").strip() == "同一句话")
        del os.environ["GIT_AUTHOR_DATE"], os.environ["GIT_COMMITTER_DATE"]
        check("数据分支没有被强推：每个提交都接着上一个", len(git(w.far, "log", "--format=%P", "live-data").split()) == int(git(w.far, "rev-list", "--count", "live-data")) - 1)
        git(w.root, "config", "user.name", "Wer Anders"), git(w.root, "config", "user.email", "wer" + "@example.org")
        w.quiet(K.command, "停")
        check("在自己电脑上下命令，也署机器人的名字：这个分支是公开的", "Wer" not in git(w.far, "log", "-1", "--format=%an%ae%cn%ce%B", "live-data") and "wer@" not in git(w.far, "log", "-1", "--format=%an%ae%cn%ce%B", "live-data"))
        w.quiet(K.command, "开")

        def beaten_to_it(store, message, afresh=False):     # 条目刚推上去，每天的正式稿就开始部署了
            done = push(store, message, afresh)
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

        w.go("开"), w.later().go()
        online, n = K.online, []

        def reopen(tries=3):                                # 点了「停」，等网上清空的时候，又有人点了「开」
            if not n:
                n.append(K.command("开", who="jemand"))
            return online(tries)
        w.stuck = True
        with swapped(online=reopen):
            code = w.go("停")
        w.stuck = False
        check("正等着网上清空，有人点了「开」：照实说没停住、谁开的，变红", code == 1 and n == [0] and w.store().on and "没停住" in w.page and "jemand 开" in w.page and "::error::没停住" in w.log and "生效了" not in w.page, w.page[:300])
        check("再点一次「停」就停住了", w.go("停") == 0 and not w.store().on and not w.shown()["items"])

        def back_now(turn, state):                          # 抓到一半，人点了「退回」
            K.command("退回")
            return ask(turn, state)
        w.go("开"), w.later()
        K.ask = back_now
        w.go()
        K.ask = ask
        check("抓到一半有人点了退回：退掉的不会被这一轮带回来", w.store().book and not {i["id"] for i in w.store().items} & set(w.store().book) and "撤下过的" in w.log, len(w.store().items))

        def wipe_now(turn, state):                          # 抓到一半，人点了「清空」
            K.command("清空")
            return ask(turn, state)
        w.later(), w.publish(1, {"heise"})
        book, K.ask = w.store().book, wipe_now
        code = w.go()
        K.ask = ask
        check("抓到一半有人点了清空：接着清空以后的那一份写，不会把旧历史带回来", code == 0 and w.store().book == book and int(git(w.far, "rev-list", "--count", "live-data")) == 2 and w.store().items, (code, w.log[:300]))

        section("数据分支读不到、混进了坏东西、GitHub 不理人")
        far = w.far.rename(w.tmp / "搬走了")
        code = w.quiet(K.splice, str(w.up))
        check("读不到数据分支：部署照常，快讯先空着", code == 0 and w.shown()["status"] == "paused" and "先空着" in w.said, w.said)
        code = w.go()
        check("每小时那条读不到：运行变红，说得出原因", code == 1 and "快讯没跑成" in w.page and "git ls-remote" in w.page, w.page[:300])
        code = w.go("停")
        check("「停」也读不到：变红，写上备用办法，不是一堆看不懂的报错", code == 1 and w.page.startswith("「停」没办成，网上没变。过几分钟再点一次「停」。") and "备用办法" in w.page and "Traceback" not in w.log, w.page[:300])
        far.rename(w.far)
        w.later(9), w.publish(1)
        w.broken = "HTTP 403: Resource not accessible"
        w.go()
        check("部署叫不动：黄条，条目先存着", "::warning::快讯的部署没叫成" in w.log and w.store().on, w.log[-300:])
        w.broken = ""
        w.later().go()
        check("下一轮再叫", w.asked == 1 and len(w.shown()["items"]) == len(K.listed(w.store(), w.clock.now)), w.log[:300])
        path, st = w.up / "api/v1/live.json", w.store()
        w.quiet(K.push, st._replace(items=[{**st.items[0], "title": "KI liest " + "/Us" + "ers/max heimlich aus"}]), "混进来的")
        w.quiet(K.splice, str(w.up))
        check("数据分支里混进了产物闸拦的字样：不会挡住整个网站", "/Us" + "ers/" not in path.read_text(encoding="utf-8") and w.shown()["status"] == "live")
        why_not, K.why_not = K.why_not, lambda *a, **k: ""
        w.quiet(K.splice, str(w.up))
        K.why_not = why_not
        check("把关也漏了：最后整份再查一遍，宁可这次空着", "/Us" + "ers/" not in path.read_text(encoding="utf-8") + (w.up / "assets/live-data.js").read_text(encoding="utf-8") and w.shown()["status"] == "paused" and "不能往外写" in w.said, w.said)
        w.quiet(K.push, w.store()._replace(state={**w.store().state, "ok": K.iso(w.clock.now - H(11))}), "旧的")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            os.environ["GITHUB_ACTIONS"] = "true"
            K.splice(str(w.up)), w.later(2), K.splice(str(w.up))
            del os.environ["GITHUB_ACTIONS"]
        check("开着，却十二个小时没更新过：部署的时候提醒，没到不提", out.getvalue().count("起就没更新过") == 1, out.getvalue())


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
        ours = {"api/v1/live.json", "api/v1/live.xml", "assets/live-data.js"}
        check("上线的就是白名单，加上快讯的三个", files == listed | ours, files ^ listed)
        check("白名单里的，和 main 上的一个字节不差：每天的正式稿发完要逐个比", all((site_dir / f).read_bytes() == (REPO / f).read_bytes() for f in listed), [f for f in listed if (site_dir / f).read_bytes() != (REPO / f).read_bytes()])
        doc = json.loads((site_dir / "api/v1/live.json").read_text(encoding="utf-8"))
        check("快讯拼上了，首页小块的底稿也拼上了", doc["status"] == "live" and len(doc["items"]) == 111 and (site_dir / "assets/live-data.js").read_text(encoding="utf-8").startswith("window.LIVE_NOW = {"), doc["counts"])
        steps = deploy(break_it=True)
        doc = json.loads((site_dir / "api/v1/live.json").read_text(encoding="utf-8"))
        check("快讯那一步坏了：产物闸照过，网上是空的那份", steps[1].returncode and steps[2].returncode == 0 and doc["status"] == "paused" and "continue-on-error: true" in yml and (site_dir / "assets/live-data.js").read_text(encoding="utf-8") == "window.LIVE_NOW = null;\n")
        chain = K.sys.modules["发布链"]
        check("每天的正式稿照旧认得白名单，里头没有会变的那三个", "assets/live.js" in listed and not ours & (listed | set(chain.LIVE_FILES)))

        section("照 live.yml 写的，把网址递进去")
        yml = (REPO / ".github/workflows/live.yml").read_text(encoding="utf-8")
        line = re.search(r"^        run: (python3 快讯/快讯\.py .*)$", yml, re.M).group(1).replace("python3 快讯/快讯.py", "printf '[%s]'")
        nasty = 'https://t3n.de/news/ki-"$(touch geknackt)"-`id`-1734567/ x'
        for event, want in (({"inputs": {"action": "撤下", "url": nasty}}, f"[撤下][{nasty}]"), ({"inputs": {"action": "停", "url": ""}}, "[停][]"), ({"schedule": "47 * * * *"}, "[跑一次][]")):
            (w.tmp / "event.json").write_text(json.dumps(event), encoding="utf-8")
            r = subprocess.run(["bash", "-e", "-c", line], cwd=w.tmp, capture_output=True, text=True, encoding="utf-8", env={**env, "GITHUB_EVENT_PATH": str(w.tmp / "event.json"), "ACTION": event.get("inputs", {}).get("action") or "跑一次"})
            check(f"{want[:8]}……：原样递进去，不会当命令执行", r.stdout == want and not (w.tmp / "geknackt").exists(), (r.stdout, r.stderr[-200:]))


def test_repo():
    section("仓里的文件")
    files = ["快讯/" + f for f in ("快讯.py", "同一件事.py", "词频.json", "单元测试.py")] + ["assets/live.js", "assets/live-data.js", ".github/workflows/live.yml", "api/v1/live.json", "api/v1/live.xml"]
    r = subprocess.run(["git", "-C", str(REPO), "-c", "core.quotePath=false", "check-ignore", "--no-index", *files], capture_output=True, text=True, encoding="utf-8")
    check("程序用到的文件都在 .gitignore 的白名单里：不然提交不进去，线上一跑就缺文件", r.returncode in (1, 128) and all((REPO / f).exists() for f in files), r.stdout)


def test_workflow():
    section("live.yml")
    yml, deploy = ((REPO / ".github/workflows" / f).read_text(encoding="utf-8") for f in ("live.yml", "pages-deploy.yml"))
    names = ["跑一次", "开", "停", "退回", "撤下", "清空"]
    check("定时跑，避开整点", re.search(r"cron: '(\d+) \* \* \* \*'", yml) and "'0 *" not in yml)
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    check("说明里「撤下」的网址两边都有引号：网址里有 & 的，不加引号命令就断在那儿", re.findall(r"-f url=(.)", readme + yml) == ["'"] * 2 and "撤下 '网址'" in (HERE / "快讯.py").read_text(encoding="utf-8"))
    check("能点的几样，程序都认得", re.search(r"options: \[(.*?)\]", yml).group(1).split(", ") == names)
    check("人下的命令都不排在定时那条后面", json.loads(re.search(r"fromJSON\('(\[.*?\])'\), inputs\.action", yml).group(1)) == names[1:])
    check("只在 main 上跑，只要写仓和叫部署两样权限", "if: github.ref == 'refs/heads/main'" in yml and re.search(r"permissions:\n  contents: write.*\n  actions: write.*\n\n", yml))
    check("不用任何密钥", "secrets." not in yml and yml.count("github.token") == 1)
    check("人填的网址不拼进命令，也不印在公开的运行记录里", not re.search(r"run:.*\$\{\{", yml) and "inputs.url }}" not in yml and "GITHUB_EVENT_PATH" in yml)
    check("守着网上看要十来分钟，加上等满一小时、抓、等部署，时限够长", int(re.search(r"timeout-minutes: (\d+)", yml).group(1)) * 60 >= K.WAIT_MAX + K.FETCH_LIMIT + 300 + K.SETTLE + 180)
    check("部署的只会是 main，不管人在哪个分支上点的", re.search(r"uses: actions/checkout@v4\n        with:\n          ref: main\b", deploy))


def main():
    if sys.argv[1:2] == ["--假网站"]:                       # 给整份脚本套上假网站再跑
        port, script, *args = sys.argv[2:]
        T.use_fake(int(port))
        sys.argv = [script, *args]
        runpy.run_path(script, run_name="__main__")
        return 0
    site = T.Site()
    T.use_fake(site.port)
    test_sources(), test_parse(), test_gates(), test_same(), test_dedupe(), test_redated(), test_output(), test_front(), test_polite(site), test_flow(site), test_withdrawn(site), test_brakes(site), test_broken_data(site), test_watch(site), test_races(site), test_real_commands(site), test_repo(), test_workflow()
    print(f"\n{'全过' if not T.bad else f'{len(T.bad)} 条没过：' + '；'.join(T.bad)}")
    return 1 if T.bad else 0


if __name__ == "__main__":
    sys.exit(main())
