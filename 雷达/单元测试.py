#!/usr/bin/env python3
# 雷达、摘要抓取器，和后面几步跟来源有关的地方的单元测试。全用本机起的假网站，不连外网，不碰真台账。
# 跑法：python3 雷达/单元测试.py      不到一分钟
import ast, gzip, html, http.server, importlib.util, json, os, pathlib, runpy, shutil, subprocess, sys, tempfile, threading, time
import urllib.error, urllib.parse, urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
NOW = datetime.now(timezone.utc).replace(microsecond=0)
bad = []


def section(title):
    print(f"\n== {title}")


def check(name, ok, detail=""):
    print(("  过  " if ok else "  没过 ") + name + ("" if ok or detail == "" else f"：{detail}"))
    if not ok:
        bad.append(name)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------- 假网站 ----------
class Site:
    """本机起的假网站。pages：{真网址: 应答}。应答是文字、字节、(状态码, 头, 内容)，或者一个自己往外写的函数。"""
    def __init__(self):
        self.pages, self.hits, self.busy, self.most = {}, [], Counter(), Counter()
        self.lock, self.default = threading.Lock(), lambda url: None
        site = self

        class Door(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                url = urllib.parse.unquote(self.path[1:])
                home = ".".join(urllib.parse.urlsplit(url).hostname.split(".")[-2:])
                with site.lock:
                    site.hits.append((time.monotonic(), url, dict(self.headers)))
                    site.busy[home] += 1
                    site.busy["全部"] += 1
                    for k in (home, "全部"):
                        site.most[k] = max(site.most[k], site.busy[k])
                try:
                    page = site.pages[url] if url in site.pages else site.default(url)
                    page = (404, {}, "") if page is None else page
                    if callable(page):
                        return page(self)
                    code, head, body = page if isinstance(page, tuple) else (200, {}, page)
                    body = body.encode() if isinstance(body, str) else body
                    self.send_response(code)
                    for k, v in {"Content-Length": len(body), **head}.items():
                        self.send_header(k, str(v))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass                                   # 对方等不及，先挂了
                finally:
                    with site.lock:
                        site.busy[home] -= 1
                        site.busy["全部"] -= 1

            def log_message(self, *a):
                pass

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads, block_on_close, request_queue_size = True, False, 64

        self.server = Server(("127.0.0.1", 0), Door)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reset(self):
        self.pages, self.default = {}, lambda url: None
        self.hits.clear(), self.most.clear()

    def asked(self, url):
        return sum(u == url for _, u, _ in self.hits)


def silent(door):                                          # 接了电话不说话
    time.sleep(8)


def drip(door):                                            # 说得很慢，隔一会儿一个字节，说三秒
    door.send_response(200)
    door.end_headers()
    door.close_connection = True
    for _ in range(30):
        door.wfile.write(b"x")
        door.wfile.flush()
        time.sleep(0.1)


def cut(door):                                             # 说好 1000 个字节，给了 11 个就挂
    door.send_response(200)
    door.send_header("Content-Length", "1000")
    door.end_headers()
    door.wfile.write(b"<rss><item>")
    door.close_connection = True


def tagged(text):                                          # 带 ETag 的：带着同一个来问，就说没变
    def page(door):
        same, body = door.headers.get("If-None-Match") == '"v1"', text.encode()
        door.send_response(304 if same else 200)
        door.send_header("ETag", '"v1"')
        if not same:
            door.send_header("Content-Length", str(len(body)))
        door.end_headers()
        door.wfile.write(b"" if same else body)
    return page


def flaky():                                               # 第一次出错，第二次好
    n = []

    def page(door):
        n.append(1)
        body = b"ok"
        door.send_response(503 if len(n) == 1 else 200)
        door.send_header("Content-Length", str(len(body)))
        door.end_headers()
        door.wfile.write(body)
    return page


OPEN = urllib.request.OpenerDirector.open


def use_fake(port, patience=None):
    """换掉 urllib 出门的那一道：雷达照旧去要真网址，请求全落到本机假网站。只在测试里这样，正式清单一个字不改。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def open_(self, req, data=None, timeout=None):
        req = urllib.request.Request(req) if isinstance(req, str) else req
        timeout = timeout if isinstance(timeout, (int, float)) else 25
        to = urllib.request.Request(f"http://127.0.0.1:{port}/" + urllib.parse.quote(req.full_url, safe=""), headers=dict(req.header_items()))
        return OPEN(opener, to, timeout=min(timeout, patience or timeout))
    urllib.request.OpenerDirector.open = open_


# ---------- 假订阅源 ----------
def rss(rows, head='<?xml version="1.0" encoding="UTF-8"?>', date="pubDate"):
    """rows：[(标题, 网址, 几小时前, 导语, 全文)]，后面的可以不写。"""
    out = [head, "<rss><channel><title>Channel</title><link>https://example.org/</link>"]
    for title, url, *rest in rows:
        hours, desc, full = (list(rest) + [1, "", ""][len(rest):])
        out.append(f"<item><title>{html.escape(title, quote=False)}</title><link>{url}</link>"
                   + (f"<{date}>{format_datetime(NOW - timedelta(hours=hours)) if date == 'pubDate' else (NOW - timedelta(hours=hours)).isoformat()}</{date}>" if hours is not None else "")
                   + (f"<description><![CDATA[{desc}]]></description>" if desc else "")
                   + (f"<content:encoded><![CDATA[{full}]]></content:encoded>" if full else "") + "</item>")
    return "".join(out) + "</channel></rss>"


def atom(rows, attrs=""):
    return ('<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Feed</title>' + "".join(
        f'<entry{attrs}><title type="html"><![CDATA[{t}]]></title><link rel="alternate" href="{u}"/>'
        f"<published>{(NOW - timedelta(hours=h)).isoformat()}</published><summary>{s}</summary><content>{s} {'Volltext. ' * 80}</content></entry>"
        for t, u, h, s in rows) + "</feed>")


# ---------- 标题闸：真实感的标题，收和丢各一组 ----------
RETAIL, INDUSTRY, FINANCE, PANEU = "欧洲巨头-零售(gnews桥)", "欧洲巨头-工业(gnews桥)", "欧洲巨头-科技金融(gnews桥)", "欧洲巨头-泛欧(gnews桥)"
AGENTS, MARKETING, GEO = "欧洲营销智能体(gnews桥)", "欧洲营销-德语(gnews桥)", "GEO搜索营销(gnews桥)"
GATES = {
    "tagesschau": ([
        "Künstliche Intelligenz: SAP baut neues Rechenzentrum in Walldorf", "KI-Start-up Aleph Alpha sammelt 300 Millionen Euro ein",
        "EU einigt sich auf Regeln für ChatGPT und andere Sprachmodelle", "Warum Nvidia trotz Rekordgewinn an der Börse fällt",
        "Roboter in der Pflege: Was heute schon möglich ist",
        "OpenAI cuts its valuation target as it nears a $30bn round", "Anthropic previews an AI agent that works in the background",
        "Europe’s data centre boom strains the grid", "Salesforce rolls out Agentforce for retail", "Mistral opens an office in Munich",
        "Elon Musk: xAI sammelt 20 Milliarden Dollar ein", "Übersetzungsdienst: DeepL bereitet Börsengang in New York vor",
        "Apple verschiebt die neue Siri erneut", "Warum LLMs halluzinieren und was dagegen hilft", "Wenn zwei KIs miteinander verhandeln",
        "Deepfakes: Justizministerin will Strafen verschärfen", "Los centros de datos disparan el consumo de agua en Aragón",
        "Künst\u00adliche Intel\u00adligenz im Kreißsaal",
        "Der lange Weg zu einem neuen Tarifvertrag im öffentlichen Dienst: Was die Einigung bedeutet und was KI damit zu tun hat",
        "OpenAI 在慕尼黑开设德国办公室", "DeepSeek 发布新一代推理模型", "ChatGPT 开始在德国显示广告", "Nvidia 对华出口再生变数", "Anthropic 与德国电信合作",
        "La inteligencia artificial llega a los bancos",
    ], [
        "Bundestag beschließt Rentenpaket", "DAX schließt kurz vor Weihnachten im Plus", "Agentur für Arbeit meldet weniger Arbeitslose",
        "Bahn streicht Verbindungen zwischen Köln und Frankfurt", "Klinikum Kaiserslautern bekommt neuen Chef",
        "Central bank leaves interest rates unchanged", "Airline cancels hundreds of flights after storm", "British retailer plans 40 new stores",
        "Streaming service raises prices again", "Carmaker recalls 100,000 vehicles over brake fault",
        "Spionage: Mutmaßliche russische Agenten in Leipzig festgenommen", "Mähroboter: Städte verbieten nächtliches Mähen zum Schutz der Igel",
        "Jean-Claude Juncker: „Europa muss sich selbst verteidigen können“", "Ban Ki Moon warnt vor Scheitern des Klimaabkommens",
        "Ai Weiwei verkauft sein Berliner Atelier",
        "德国联邦议院通过养老金改革", "欧洲央行维持利率不变", "大众汽车宣布裁员计划", "柏林地铁周末停运", "圣诞市场今年涨价",
    ]),
    "IT之家": ([
        "苹果发布 AI 新功能，中文用户明年可用", "英伟达下一代显卡曝光", "国产大模型集体降价", "阶跃星辰开源语音智能体", "DeepSeek 更新推理模型",
        "Apple Intelligence comes to more languages", "OpenAI and Apple expand partnership", "ChatGPT arrives on Apple Watch",
        "NVIDIA unveils new graphics cards", "Claude can now use your calendar",
        "Apple Intelligence startet in Deutschland", "Siri lernt Schweizerdeutsch", "Gemini zieht in den Browser ein", "Anthropic eröffnet Büro in München", "Grok bekommt eine Stimme",
    ], [
        "小米汽车十二月交付创新高", "比亚迪发布新款混动轿车", "国铁集团增开春运列车", "折叠屏手机跌破三千元", "京东方柔性屏出货增长",
        "Apple opens new store in Berlin", "New Apple Watch bands for spring", "Apple Arcade adds five games", "Final Cut Pro gets faster export", "Sony cuts console prices",
        "Apple eröffnet neuen Store in Berlin", "Neue Armbänder für die Apple Watch", "Fünf neue Spiele zum Fest", "Sony senkt den Preis der Konsole", "Opel stellt neuen Kleinwagen vor",
        "某" * 45 + "AI",
    ]),
    "heise": (["Grok nicht gehypet: Musk lässt Klage gegen Apple fallen", "Kaliforniens Gouverneur lässt Kill Switch für KIs prüfen"],
              ["Balkonkraftwerk: Das ändert sich 2027", "Linux 7.1 ist da", "Saugroboter im Test: Dieses Modell reinigt am besten"]),
    "36氪快讯": (["百度智能云上线新一代大模型", "具身智能公司完成新一轮融资"], ["央行开展 3000 亿元逆回购操作", "国际油价小幅下跌"]),
    RETAIL: ([
        "Lidl setzt KI-Agenten im Kundenservice ein - Handelsblatt", "KI im E-Commerce: Otto öffnet sein Sortiment für ChatGPT - e-commerce magazin",
        "Schwarz Gruppe baut Rechenzentrum für KI in Lübbenau - heise online", "Zalando rolls out AI stylist across Europe - Reuters",
        "Kaufland tests AI cameras at self-checkout - Retail Gazette", "Zalando 用 AI 生成商品图 - 36氪",
        "MediaMarktSaturn führt KI-Berater in allen Filialen ein - Location Insider",
    ], [
        "Nvidia will Europa zum KI-Schwergewicht machen - techbook", "Hochtief plant Bewerbung für KI-Gigafactory-Förderung - IT Journal",
        "Zalando Aktie: KI-Fantasie treibt den Kurs - Börse Express", "Otto Group meldet Umsatzplus im Weihnachtsgeschäft - Spiegel",
        "UK supermarkets turn to AI pricing - BBC", "亚马逊用 AI 重做推荐 - 新浪",
        "Aldi verkauft Balkonkraftwerk für 199 Euro - CHIP", "Lidl setzt KI gegen Lebensmittelverschwendung ein - Vietnam.vn", "Otto setzt auf KI-Beratung - openPR.de",
    ]),
    INDUSTRY: ([
        "Bosch und Microsoft: KI-Agent spart Schichtführern acht Stunden pro Woche - AD HOC NEWS", "BMW lässt humanoide Roboter in Leipzig arbeiten - MDR",
        "Siemens baut Künstliche Intelligenz für Fabriken aus - VDI nachrichten", "Airbus uses AI to cut inspection time - Flight Global",
        "Mercedes-Benz brings ChatGPT into more cars - The Verge", "BASF 用 AI 找新材料 - 财联社",
        "Conti streicht 3000 Stellen in der Entwicklung und setzt auf KI - NDR", "Sie\u00admens setzt auf künst\u00adli\u00adche In\u00adtel\u00adli\u00adgenz - Die Rheinpfalz",
    ], [
        "Siemens Energy Aktie: Zweifel an KI-Preismacht belasten Kurs - Börse Global", "BMW ruft 100.000 Autos zurück - ADAC",
        "Siemens eröffnet neues Umspannwerk in Hessen - DataCenter-Insider",
        "Mittelstand hinkt bei KI hinterher - WirtschaftsWoche", "Ford tests AI on the assembly line - Reuters",
        "Carmakers race to add AI assistants - CNBC", "特斯拉用 AI 质检 - 新浪",
    ]),
    FINANCE: ([
        "SAP stellt KI-Agenten für die Buchhaltung vor - Computerwoche", "Deutsche Telekom und Nvidia eröffnen KI-Fabrik in München - heise online",
        "Deutsche-Bank-Chef warnt vor KI-Blase - Bloomberg.com", "Allianz replaces call centre staff with AI agents - Financial Times",
        "Spotify tests AI DJ in Germany - The Verge", "ASML 预计 AI 需求继续拉动订单 - 财联社",
        "T-Systems baut KI-Cloud mit Nvidia-Chips - CRN",
    ], [
        "SAP Aktie: KI-Rollenspiele für Zertifizierungen angekündigt - Börse Express", "Allianz erhöht die Dividende - Handelsblatt",
        "Commerzbank baut mit KI Stellen ab - FAZ", "Revolut launches AI assistant - TechCrunch", "Banks spend billions on AI - The Economist",
        "招商银行上线 AI 客服 - 新浪", "SAP-Aktie bricht ein: Angst vor KI - finanzen.net", "Ericsson verkauft Sparte an Finanzinvestor - Unite.AI",
    ]),
    PANEU: ([
        "How patients feel about AI in healthcare - Philips", "Unilever rolls out agentic AI across marketing - Reuters",
        "L’Oréal uses AI to design fragrances - Vogue Business", "IKEA trains 3,000 workers on AI - BBC",
        "Nestlé baut KI in die Produktentwicklung ein - Lebensmittel Zeitung", "Renault 用 AI 预测零件故障 - 盖世汽车",
    ], [
        "Europe needs a strategy to close the artificial intelligence compute gap - Bruegel", "Adidas raises outlook after strong summer - Reuters",
        "Heineken Aktie: KI soll Kosten senken - Börse Express", "Walmart gives every manager an AI assistant - CNBC",
        "Handel in Europa: KI-Budgets steigen - iBusiness.de", "沃尔玛给店长配 AI 助手 - 新浪",
    ]),
    AGENTS: ([
        "OTC-Marketing mit KI-Agenten: Erst prüfen, dann drucken - Business Punk", "„@Otto“: Der Versandhändler zieht bei ChatGPT ein - etailment",
        "KI-Agenten übernehmen den Kundenservice - t3n", "AI agents now buy ads on their own - Adweek",
        "Agentic checkout: every shop needs an AI plan - Retail Week", "Salesforce 把 AI agent 放进 CRM - 36氪",
        "Agentic Commerce: Visa öffnet sein Zahlungsnetz für KI-Agenten - Payment & Banking", "Google bringt Shopping-Agenten nach Deutschland - Location Insider",
    ], [
        "Zoom öffnet seine Plattform für KI-Agenten - Telecom Handel", "Zoom öffnet seine Plattform für KI-Agenten - OnlineMarketing.de",
        "Warum Unternehmen ihre Wettbewerber mit KI beobachten - iBusiness.de", "Oracle Aktie: KI-Agenten für den Vertrieb - Börse Express",
        "KI-Agenten im Marketing: Webinar für Einsteiger - t3n", "AI agents pass the bar exam - The Guardian", "AI 智能体通过司法考试 - 新华网",
    ]),
    MARKETING: ([
        "Otto öffnet seinen Onlineshop für ChatGPT und testet KI-Werbung - iBusiness.de", "Zalando testet KI-Agenten im Kundenservice - Handelsblatt",
        "KI-Kampagne der Bahn sorgt für Spott - Horizont", "Einzelhandel setzt bei Preisen auf KI - Lebensmittel Zeitung",
        "How AI is changing retail media - Digiday", "Meta 用 AI 自动生成 Ads 素材 - 36氪",
        "Anthropic verspricht: Claude bleibt werbefrei - heise online", "OpenAI geht in ChatGPT gegen Werbeblocker vor - Golem.de",
        "KI im Handel: Edeka testet dynamische Preise - Lebensmittel Zeitung", "ChatGPT zeigt künftig Anzeigen: Was Nutzer wissen müssen - Spiegel",
    ], [
        "KI prüft jetzt jede Bewerbung in Sekunden - Spiegel", "KI-Marketing-Werkstatt im Landratsamt: Unternehmen lernen ChatGPT - Schwäbische",
        "KI im Marketing: Der Online-Kurs für Einsteiger – dasauge", "Nutzer befreit Smart-TV mit KI von Werbung im Menü - Golem",
        "Online-Handel wächst im Dezember kräftig - tagesschau.de", "AI model predicts storms days ahead - BBC", "AI 模型预测台风路径 - 新华网",
        "Abwerbung: Meta lockt Apples KI-Chef mit 200 Millionen - Gründerszene", "KI-Tools sollen Smart-TVs von Werbung und Tracking befreien - CHIP",
        "Online Marketing Manager (m/w/d) mit KI-Erfahrung - StepStone", "Google öffnet Gmail für personalisierte KI-Werbung - joinmares.com",
    ]),
    GEO: ([
        "Warum Unternehmen ihre Wettbewerber jetzt auch in KI-Antworten beobachten müssen - iBusiness.de",
        "Google AI Mode: Was Händler jetzt für ihre Sichtbarkeit tun müssen - OnlineMarketing.de", "SEO im Wandel: Wie ChatGPT Quellen auswählt - t3n",
        "AI Overviews cut clicks by a third - Search Engine Land", "Generative Engine Optimization: what ChatGPT cites - Semrush",
        "GEO 和 SEO 的区别：AI 搜索怎么挑来源 - 36氪",
        "Google startet KI-Modus in Deutschland - tagesschau.de", "KI-Übersichten: Verlage verlieren ein Drittel der Klicks - Meedia",
    ], [
        "SEO-Webinar: So wird Ihre Marke in ChatGPT sichtbar - t3n", "KI-Gigafactory: Brüssel nennt fünf Standorte - Euractiv",
        "GEO zeigt die schönsten Fotos des Jahres - Stern", "Semrush Aktie: KI-Suche drückt auf den Kurs - Börse Express",
        "OpenAI hires a new finance chief - Reuters", "OpenAI 任命新财务主管 - 路透中文网", "Geo-Engineering: KI soll Folgen für das Klima berechnen - Spektrum",
    ]),
}


def test_lists(R):
    section("来源清单")
    names = [n for n, _, _ in R.RSS_FEEDS]
    check(f"{len(names)} 路订阅源，名字不重，网址都是 https", len(names) == len(set(names)) and all(u.startswith("https://") for _, u, _ in R.RSS_FEEDS))
    for label, some in (("停用名单", R.DISABLED_SOURCES), ("综合大报名单", R.GENERAL_NEWS_SOURCES), ("科技媒体名单", R.TECH_NEWS_SOURCES),
                        ("宽域源名单", R.WIDE_SOURCES), ("只看前几条的", R.FIRST_ONLY), ("桥闸", R.GNEWS_TITLE_GATES), ("桥噪声", R.GNEWS_NOISE)):
        check(f"{label}里的名字都在清单里", not set(some) - set(names), set(some) - set(names))
    check("每座德国、欧洲检索桥都配了标题闸", {n for n in R.GENERAL_NEWS_SOURCES if "gnews" in n} == set(R.GNEWS_TITLE_GATES))
    check("X 轮播名单不重，核心账号不在里面", len(R.X_ROTATION) == len(set(R.X_ROTATION)) and not set(R.X_ROTATION) & set(R.X_CORE))
    lists, plain = ("RSS_FEEDS", "DISABLED_SOURCES", "HTML_CHANNELS", "X_CORE", "X_ROTATION"), {}
    for node in ast.parse((HERE / "抢跑雷达.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in lists:
            plain[node.targets[0].id] = ast.literal_eval(node.value)
    check("清单是纯字面量（信源对账、网站生成器按这个读）", plain == {k: getattr(R, k) for k in lists})
    more = next(ast.literal_eval(n.value) for n in ast.parse((HERE.parent / "引擎/摘要抓取器.py").read_text(encoding="utf-8")).body if isinstance(n, ast.Assign) and n.targets[0].id == "FEEDS")
    extra = {u for _, u in more} - {u for _, u, _ in R.RSS_FEEDS}
    check("摘要抓取器要的每一路，网址和雷达的一字不差：直接用雷达刚抓的，不多问一次", len(more) > 20 and not extra, extra)


def test_gates(R):
    section("标题闸")
    for name, (keep, drop) in GATES.items():
        check(f"{name}：该收的 {len(keep)} 条都收", all(R.rss_title_ok(name, t) for t in keep), [t for t in keep if not R.rss_title_ok(name, t)])
        check(f"{name}：该丢的 {len(drop)} 条都丢", not any(R.rss_title_ok(name, t) for t in drop), [t for t in drop if R.rss_title_ok(name, t)])
    check("别的来源不设闸", R.rss_title_ok("OpenAI", "Neujahrsgruß") and R.rss_title_ok("MIT News AI", "Lab notes"))
    check("先还原 HTML 实体再判", R.rss_title_ok("SZ-Digital", "K&#73;-Gesetz: Was sich ändert") and not R.rss_title_ok("SZ-Digital", None))
    lead = "Der Konzern setzt bei der Planung auf Künstliche Intelligenz."
    check("标题没写 AI，导语写了也收", R.rss_title_ok("tagesschau", "Bahn baut ihren Fahrplan um", lead) and R.rss_title_ok("Golem", "Bahn baut ihren Fahrplan um", lead)
          and R.rss_title_ok("36氪快讯", "美的集团公布新业务", "公司称将发布家用机器人") and not R.rss_title_ok("36氪快讯", "台积电公布月度营收", "Taiwan Semiconductor"))


def test_parse(R):
    section("认订阅源")
    u = "https://example.org/a"
    got = R.parse_feed("OpenAI", rss([("Hello & <b>welcome</b>", u, 3)]))
    check("RSS：标题、网址、时间", got == [("Hello &amp; &lt;b&gt;welcome&lt;/b&gt;", u, NOW - timedelta(hours=3), "")], got)
    got = R.parse_feed("SakanaAI", atom([("Größe zählt", u, 5, "x")], ' xmlns="http://www.w3.org/2005/Atom" xml:lang="de"'))
    check("Atom：<entry> 带属性也认", got == [("Größe zählt", u, NOW - timedelta(hours=5), "x")], got)
    got = R.parse_feed("x", rss([("T", u, 1, "<p>Der <b>Vorspann</b>\n &amp; mehr</p> " + "Text " * 200, "Der ganze Artikel")] * 120))
    check("导语去掉标签、只留开头；最多看 100 条", got[0][3].startswith("Der Vorspann & mehr Text") and len(got[0][3]) <= 300 and len(got) == 100, (got[0][3][:40], len(got)))
    got = R.parse_feed("x", rss([("T", u, 2)], date="dc:date").replace("<item>", '<item rdf:about="1">'))
    check("RSS：没有 pubDate 就看 dc:date，<item> 带属性也认", got == [("T", u, NOW - timedelta(hours=2), "")], got)
    check("没写时间的，时间是空的", R.parse_feed("x", rss([("T", u, None)]))[0][2] is None)
    whole = rss([("Erstens", u, 1), ("Zweitens", u + "2", 1)])
    check("断在半路的 XML：完整的那条照收", [e[0] for e in R.parse_feed("x", whole[:whole.index("Zweitens") + 4])] == ["Erstens"])
    check("空白、网页、乱码：一条都没有，也不报错", [R.parse_feed("x", t) for t in ("", "<html><body><h1>Zugriff verweigert</h1></body></html>", "\x00<item><entry>")] == [[], [], []])
    raw = rss([("Prüfung für Künstliche Intelligenz – „groß“", u)], '<?xml version="1.0" encoding="ISO-8859-1"?>').encode("cp1252")
    check("ISO-8859-1：ä ö ü ß 和德文引号都在", R.parse_feed("x", R.decode_feed(raw))[0][0] == "Prüfung für Künstliche Intelligenz – „groß“")
    s = format_datetime(NOW).replace("+0000", "GMT")
    check("InfoQ 把北京时间标成 GMT：减 8 小时", R.feed_date("InfoQ中国", s) == NOW - timedelta(hours=8) and R.feed_date("OpenAI", s) == NOW)
    check("0001 年这种占位的时间：当没写", R.feed_date("InfoQ中国", "0001-01-01T00:00:00Z") is None)
    check("半个表情换成问号，写得进文件", R.decode_feed(b'<?xml version="1.0" encoding="raw_unicode_escape"?>\\ud83d \xff').endswith("?>? \xff") and R.clean("Agent \ud83d") == "Agent ?")
    check("InfoQ 哪天改标 +0800：不减", R.feed_date("InfoQ中国", format_datetime(NOW.astimezone(timezone(timedelta(hours=8))))) == NOW)


def test_fetch(R, site):
    section("抓网页")
    site.reset()
    R.SITE_GAP, R.RETRY_GAP = 0.2, 0.05
    urls = [f"https://{h}.example.com/{i}" for i, h in enumerate(("news", "www", "news", "feeds"))] + [f"https://site{i}.org/" for i in range(6)]

    def slow(door):
        time.sleep(0.15)
        door.send_response(200)
        door.send_header("Content-Length", "2")
        door.end_headers()
        door.wfile.write(b"ok")
    site.pages = {u: slow for u in urls}
    out = R.fetch_all(urls, 20)
    check("一批都抓到，顺序不乱", [type(p).__name__ for p in out] == ["Page"] * 10 and [p.text for p in out] == ["ok"] * 10, out)
    check("同一家网站（不同子域）一次只有一个请求", site.most["example.com"] == 1, site.most)
    check("不同网站一起抓", 2 <= site.most["全部"] <= R.WORKERS, site.most["全部"])
    at = sorted(t for t, u, _ in site.hits if "example.com" in u)
    check("同一家两次之间歇一下", all(b - a >= 0.25 for a, b in zip(at, at[1:])), [round(b - a, 2) for a, b in zip(at, at[1:])])

    site.reset()
    page = {k: f"https://{k}.net/feed" for k in ("empty", "forbidden", "gone", "busy", "flaky", "down", "silent", "drip", "cut", "big", "same", "good")}
    site.pages = {page["empty"]: "", page["forbidden"]: (403, {}, "Zugriff verweigert"), page["gone"]: (410, {}, ""), page["busy"]: (429, {}, ""), page["flaky"]: flaky(),
                  page["down"]: (500, {}, ""), page["silent"]: silent, page["drip"]: drip, page["cut"]: cut, page["big"]: "x" * 300_000,
                  page["same"]: (304, {}, ""), page["good"]: (200, {"ETag": '"v2"'}, "gut")}
    R.MAX_BYTES, keep = 200_000, R.MAX_BYTES
    start = time.monotonic()
    got = dict(zip(page, R.fetch_all(list(page.values()), 20, timeout=1, headers={page["same"]: {"If-None-Match": '"v1"'}})))
    took = time.monotonic() - start
    R.MAX_BYTES = keep
    check("空内容：算抓到，内容是空的", isinstance(got["empty"], R.Page) and got["empty"].text == "", got["empty"])
    for k, code in (("forbidden", 403), ("gone", 410), ("busy", 429)):
        check(f"{code}：只敲一次门", getattr(got[k], "code", 0) == code and site.asked(page[k]) == 1, (got[k], site.asked(page[k])))
    check("503 一次以后好了：再试一次就拿到", getattr(got["flaky"], "text", "") == "ok" and site.asked(page["flaky"]) == 2, got["flaky"])
    check("一直 500：试两次就算了", getattr(got["down"], "code", 0) == 500 and site.asked(page["down"]) == 2)
    check("接了不说话的、一个字节一个字节吐的：到时间就断", all(isinstance(got[k], TimeoutError) for k in ("silent", "drip")) and took < 7, (got["silent"], got["drip"], round(took, 1)))
    check("没收完就断的、太大的：不收", all(isinstance(got[k], Exception) for k in ("cut", "big")), (got["cut"], str(got["big"])[:40]))
    check("304：带着 ETag 去问，回来是没变", got["same"].status == 304 and any(h.get("If-None-Match") == '"v1"' for _, u, h in site.hits if u == page["same"]), got["same"])
    check("卡住的不拖累别人，ETag 也记下来", got["good"].text == "gut" and got["good"].etag == '"v2"')

    site.reset()
    R._told_off.clear()
    ask = [f"https://{h}.busy.net/{i}" for i, h in enumerate(("a", "b", "a"))] + ["https://later.net/1", "https://later.net/2", "https://fine.net/"]
    site.pages = {**{u: (429, {}, "") for u in ask[:3]}, **{u: (503, {"Retry-After": "3600"}, "") for u in ask[3:5]}, ask[5]: "ok"}
    got = R.fetch_all(ask, 20)
    check("对方说太勤了（429、503 带 Retry-After）：这家只敲一次，剩下的不抓了", Counter(R.site_of(u) for _, u, _ in site.hits) == {"busy.net": 1, "later.net": 1, "fine.net": 1}
          and "不再找它" in str(got[1]) and got[5].text == "ok", site.hits)
    try:
        R.http(ask[1])
        again = True
    except ConnectionError:
        again = len(site.hits) > 3
    R._told_off.clear()
    check("别的路也不去找它", not again)

    site.reset()
    dead, live = [f"https://dead{i}.net/" for i in range(R.WORKERS + 4)], [f"https://live{i}.net/" for i in range(4)]
    site.pages = {**{u: silent for u in dead}, **{u: "ok" for u in live}}
    start = time.monotonic()
    out = R.fetch_all(live + dead, 2, timeout=25)
    took = time.monotonic() - start
    check("一批的总时限：到点就带着抓到的回来", 1.8 < took < 6 and [getattr(p, "text", None) for p in out[:4]] == ["ok"] * 4, round(took, 2))
    check("没轮到的、还卡着的，都记成没抓到", all(isinstance(p, TimeoutError) for p in out[4:]), out[4:6])
    R._route_end = time.monotonic() - 1
    site.reset()
    try:
        R.http("https://late.net/")
        late = False
    except TimeoutError:
        late = True
    R._route_end = None
    check("这一路的时间用完了：不再发请求", late and not site.hits)

    section("压缩过的")
    site.reset()
    R.MAX_BYTES, keep = 200_000, R.MAX_BYTES
    zip_ = lambda text: gzip.compress(text.encode())
    page = {k: f"https://{k}.org/feed" for k in ("fine", "half", "bomb", "fake", "plain")}
    site.pages = {page[k]: (200, {"Content-Encoding": "gzip"}, body) for k, body in (("fine", zip_("Künstliche Intelligenz")), ("half", zip_("KI " * 5000)[:-20]), ("bomb", zip_("x" * 2_000_000)), ("fake", b"gar nicht gepackt"))}
    site.pages[page["plain"]] = "KI ohne alles"
    got = dict(zip(page, R.fetch_all(list(page.values()), 20, headers={u: {"Accept-Encoding": "gzip"} for u in page.values()})))
    R.MAX_BYTES = keep
    check("压缩过的拆得开，没压缩的照旧", (got["fine"].text, got["plain"].text) == ("Künstliche Intelligenz", "KI ohne alles"), got)
    check("只有半截的、拆开以后太大的、不是压缩包的：不收", [type(got[k]).__name__ for k in ("half", "bomb", "fake")] == ["ConnectionError", "ValueError", "ValueError"], got)
    check("没让它压缩的，不提这件事", "Accept-Encoding" not in R.UA)


def test_follow(R):
    section("对方让转去别的网址：跟不跟（只看地址，一个请求都不发）")
    own = ("sifted.eu", "derstandard.at")
    yes = ["https://sifted.eu/feed", "http://sifted.eu/feed", "https://www.sifted.eu/feed", "https://SIFTED.eu:443/feed?x=1", "https://rss.derstandard.at/web", "https://sifted.eu./feed"]
    check("自己家的：跟", not [u for u in yes if not R.may_follow(u, own)], [u for u in yes if not R.may_follow(u, own)])
    other = ["https://example.com/feed", "https://sifted.eu.evil.com/feed", "https://notsifted.eu/feed", "https://evil.com/sifted.eu", "https://evil.com#sifted.eu", "https://evil.com?sifted.eu", "https://eu/feed"]
    check("别人家的、装成自己家的：不跟", not [u for u in other if R.may_follow(u, own)], [u for u in other if R.may_follow(u, own)])
    inside = ["http://127.0.0.1/", "http://127.1/", "http://2130706433/", "http://0x7f000001/", "http://0177.0.0.1/", "http://10.0.0.5/feed", "http://172.16.0.1/", "http://192.168.1.1/", "http://169.254.169.254/", "http://100.64.0.1/", "http://8.8.8.8/",
              "http://[::1]/", "http://[fd00::1]/", "http://[::ffff:127.0.0.1]/", "http://localhost/", "http://localhost./", "http://intranet/", "http://router.lan/", "http://printer.local/", "http://db.internal/", "http://a.localhost/", "http://x.home.arpa/"]
    check("写成 IP 的、本机和内网的名字：不跟，不管给没给自己的域名", not [u for u in inside for o in (None, own) if R.may_follow(u, o)], [u for u in inside if R.may_follow(u)])
    odd = ["ftp://sifted.eu/feed", "file:///etc/passwd", "javascript:alert(1)", "https://user:pw" + "@sifted.eu/", "https://sifted.eu" + "@evil.com/", "https://sifted.eu:8080/", "https://sifted.eu:99999/", "https:///feed", "//sifted.eu/feed", "/feed", "", "https://[bad/", "https://sif ted.eu/"]
    check("别的协议、怪端口、带用户名的、写坏的：不跟", not [u for u in odd for o in (None, own) if R.may_follow(u, o)], [u for u in odd if R.may_follow(u, own)])
    check("没给自己的域名（雷达别的来源）：公网上的都跟", all(map(R.may_follow, ("https://feeds.feedburner.com/x", "https://www.heise.de/rss", "https://xn--mnchen-3ya.de/feed"))) and not R.may_follow("https://feeds.example/x"))
    check("雷达出门用的就是会看地址的那一个", any(type(h) is R._Follow for h in R._opener.handlers) and not any(type(h) is urllib.request.HTTPRedirectHandler for h in R._opener.handlers))


def test_rss(R, site):
    section("订阅源进来以后")
    site.reset()
    R.SITE_GAP, R.RETRY_GAP = 0.01, 0.01
    by = {n: u for n, u, _ in R.RSS_FEEDS}
    site.pages = {
        by["OpenAI"]: rss([(f"Update {i}", f"https://openai.com/{i}") for i in range(20)]
                          + [("GPT ganz unten", "https://openai.com/gpt"), ("Alte Meldung zu GPT", "https://openai.com/alt", 90)]),
        by["Golem"]: rss([("Prüfung für KI", "https://golem.de/1")], '<?xml version="1.0" encoding="ISO-8859-1"?>').encode("cp1252"),
        by["tagesschau"]: rss([(f"Wetter am {i}. Tag", f"https://tagesschau.de/w{i}") for i in range(39)]
                              + [("KI-Verordnung: Was ab Januar gilt", "https://tagesschau.de/ki", 5, "Der Text gehört der Redaktion.", "Und das hier erst recht.")]
                              + [("Noch eine Meldung zu ChatGPT", "https://tagesschau.de/alt", 90)]
                              + [("KI ganz unten im Feed", f"https://tagesschau.de/u{i}") for i in range(20)]
                              + [("Noch eine KI-Meldung", f"https://tagesschau.de/z{i}") for i in range(60)]),
        by[RETAIL]: rss([(t, f"https://news.google.com/rss/articles/{i}") for i, t in enumerate(GATES[RETAIL][1] * 5 + GATES[RETAIL][0])]),
        by["机器之心(gnews桥)"]: rss([(f"大模型 {i} - 机器之心", f"https://news.google.com/rss/articles/j{i}") for i in range(20)]),
        by["InfoQ中国"]: rss([("大模型推理提速", "https://infoq.cn/1", 0)]).replace(format_datetime(NOW), "0001-01-01T00:00:00Z"),
        by["Tech.eu"]: (403, {}, ""), by["Sifted"]: "", by["MarkTechPost"]: "<html>Bitte warten</html>",
        by["METR"]: rss([("Relative link", "/blog/x"), ("Fine", "https://metr.org/blog/y")]),
        by["Bosch新闻室"]: rss([("Sollte niemand holen", "https://bosch-presse.de/1")]),
    }
    log = []
    R.print = lambda *a, **k: log.append(" ".join(map(str, a)))
    got = R.from_rss()
    del R.print
    of = lambda n: [s for s in got if s["title"].startswith(f"[{n}] ")]
    check("前 15 条都收；再往后的，只收两天内、和 AI 有关的", [s["title"][9:] for s in of("OpenAI")] == [f"Update {i}" for i in range(15)] + ["GPT ganz unten"], [s["title"] for s in of("OpenAI")[14:]])
    check("综合大报只留有 AI 字眼的，看到第 100 条", of("tagesschau")[0]["title"] == "[tagesschau] KI-Verordnung: Was ab Januar gilt" and len(of("tagesschau")) == 60, len(of("tagesschau")))
    check("检索桥只留点到公司的，排在后面的也看得到", len(GATES[RETAIL][1]) * 5 >= 40 and [s["title"][len(RETAIL) + 3:] for s in of(RETAIL)] == GATES[RETAIL][0], len(of(RETAIL)))
    check("按媒体名搜的桥只看前 15 条", len(of("机器之心(gnews桥)")) == 15)
    check("时间是占位的那条照收，时间留空", [s["pub"] for s in of("InfoQ中国")] == [None])
    check("德文字母没丢", of("Golem")[0]["title"] == "[Golem] Prüfung für KI")
    check("综合大报和检索桥不写「官方」，一般来源照写", {s["note"] for s in of("tagesschau") + of(RETAIL)} == {""} and of("OpenAI")[0]["note"] == "OpenAI官方")
    check("网址不是 http 开头的不要", [s["url"] for s in of("METR")] == ["https://metr.org/blog/y"])
    check("停用的一个都不去抓", not any(u == by[n] for n in R.DISABLED_SOURCES for _, u, _ in site.hits))
    check("在用的每路都去过", {by[n] for n in by if n not in R.DISABLED_SOURCES} <= {u for _, u, _ in site.hits})
    check("抓不到的、打开了没有条目的，日志里都有名字", all(any(n in x and why in x for x in log) for n, why in (("Tech.eu", "403"), ("Sifted", "没有条目"), ("MarkTechPost", "没有条目"))), log[:3])
    said, R.print = [], lambda *a, **k: said.append(" ".join(map(str, a)))
    good = R.feed_report()
    del R.print
    check("汇总那句话数得对，没拿到的带着原因", good == 7 and said[0].startswith(f"订阅源 {len(R.feed_state)} 路，7 路有条目；{len(R.feed_state) - 7} 路没拿到：") and all(x in said[0] for x in ("Tech.eu（403）", "Sifted（没有条目）")), said)
    parse, R.parse_feed = R.parse_feed, lambda name, xml: 1 / 0 if name == "Golem" else parse(name, xml)
    R.print = lambda *a, **k: None
    rest = R.from_rss()
    del R.print
    R.parse_feed = parse
    check("一家的内容让程序出错：只丢这一家", {s["url"] for s in got} - {s["url"] for s in rest} == {"https://golem.de/1"} and R.feed_state["Golem"] == "解析出错")
    key = lambda t, gnews=True: R.story_key(t, "https://news.google.com/rss/articles/x" if gnews else "https://example.org/x")
    check("同一篇稿子认得出来：来源名、媒体名、标点都不算", key(f"[{RETAIL}] Lidl setzt KI-Agenten ein - Handelsblatt") == key(f"[{MARKETING}] Lidl setzt KI‑Agenten ein! - WiWo") == key("[Handelsblatt] Lidl setzt KI-Agenten ein", False)
          and key("Lidl setzt KI-Agenten ein - Handelsblatt", False) != key("Lidl setzt KI-Agenten ein", False) and key("KI hilft - NZZ") == "")

    section("台账")
    ledger = {"seen": {}, "items": {}}
    check("同一个网址只记一次", [R.mark(ledger, s) for s in got].count(True) == len({s["url"] for s in got}) and not R.mark(ledger, got[0]))
    row = ledger["items"][R.ledger_key("https://tagesschau.de/ki")]
    check("一行只有这几样", set(row) == {"url", "title", "src", "sector", "pub", "note", "fresh", "when"} and row["pub"] == (NOW - timedelta(hours=5)).isoformat(), row)
    check("报社写的导语和正文没进台账", "Redaktion" not in json.dumps(ledger, ensure_ascii=False) and "erst recht" not in json.dumps(ledger, ensure_ascii=False))
    R.LEDGER_MAX, cap = 5, R.LEDGER_MAX
    book = {k: {"when": f"2026-01-0{d}T08:00:00"} for k, d in zip("abcdefghi", (1, 2, 3, 9, 4, 5, 6, 7, 8))}
    check("封顶：从最早记的删，要留的不删，顺序不变", list(R.trim(book, {"a", "c"})) == list("acdhi"), list(R.trim(book, {"a", "c"})))
    check("没到上限不动；要留的比上限还多，就都留", R.trim(book, set(book)) == book and list(R.trim({k: book[k] for k in "abc"}, set())) == list("abc"))
    R.LEDGER_MAX = cap


# ---------- 照云端的跑法，整份脚本从头跑到尾 ----------
TWICE = "Künstliche Intelligenz: SAP baut neues Rechenzentrum in Walldorf"      # 大报自己发了一篇，检索桥又给了一条跳转链接


def fake_world(R, nr=1):
    """给清单里每一路都配上应答：好的、坏的、卡住的都有。清单以外的网址一律 404。nr：第几轮，Google 每轮给的网址都不一样。"""
    by = {n: u for n, u, _ in R.RSS_FEEDS}
    pages = {}
    for n, u in by.items():
        if n in R.GNEWS_TITLE_GATES:
            rows = [(t, f"https://news.google.com/rss/articles/{R.ledger_key(n + t + str(nr))}?oc=5", 6,
                     '<a href="https://news.google.com/x">' + t + '</a>&nbsp;&nbsp;<font color="#6f6f6f">Verlag</font>') for t in [TWICE + " - Handelsblatt"] + GATES[n][0] + GATES[n][1]]
        elif n in R.GENERAL_NEWS_SOURCES:
            rows = [(t, f"https://{R.site_of(u)}/{R.ledger_key(n + t)}.html", 4 + 30 * i, "Der Vorspann der Redaktion zu dieser Meldung. " * 9, "Der ganze Artikel. " * 200)
                    for i, t in enumerate(GATES["tagesschau"][0][:5] + GATES["tagesschau"][1][:5])]
        elif n in R.WIDE_SOURCES:
            rows = [(t, f"https://{R.site_of(u)}/{R.ledger_key(n + t)}", 3) for t in GATES["IT之家"][0][:5] + GATES["IT之家"][1][:5]]
        else:
            rows = [(f"{n} LLM update {i}", f"https://{R.site_of(u)}/{R.ledger_key(n)}/{i}", 2 + 40 * i, "A short teaser written by the authors of this blog. " * 40) for i in range(4)]
        pages[u] = rss(rows)
    pages[by["heise"]] = atom([("Größter KI-Rechner Europas läuft", "https://heise.de/1", 2, "Der Vorspann der Redaktion zu dieser Meldung ist lang genug.")], ' xml:lang="de"')
    pages[by["Golem"]] = rss([("Prüfung für KI-Modelle beginnt", "https://golem.de/1", 2, "Behörden dürfen künftig genauer hinsehen, was die Modelle können.")], '<?xml version="1.0" encoding="ISO-8859-1"?>').encode("cp1252")
    pages[by["InfoQ中国"]] = rss([("大模型推理提速三倍", "https://infoq.cn/1", 0)]).replace("+0000", "GMT")
    pages[by["The Decoder"]] = pages[by["The Decoder"]][:-150]                       # 断在半路
    pages[by["OpenAI"]] = tagged(pages[by["OpenAI"]])
    pages.update({by["Tech.eu"]: (403, {}, ""), by["Sifted"]: "", by["MarkTechPost"]: "<html>Bitte warten</html>", by["TechCrunch-AI"]: (502, {}, ""),
                  by["LatentSpace"]: silent, by["404Media"]: drip, by["Newcomer"]: cut})
    sample = {"DeepMind": "https://blog.google/technology/google-deepmind/robots/", "Meta AI": "https://ai.meta.com/blog/new-model/"}
    for n, u, pat in R.HTML_CHANNELS:
        pages[u] = f'<a href="{sample.get(n) or ("/news/" if "/news/" in pat else "/blog/") + "hello-world"}">x</a>'
    pages[R.HTML_CHANNELS[-1][1]] = (403, {}, "")

    def other(url):
        if "/api/daily_papers" in url:
            return json.dumps([{"paper": {"id": "2612.00001", "title": "Reasoning in small models", "upvotes": 12, "publishedAt": NOW.isoformat(), "authors": [{"name": "A. Muster"}], "summary": "We study."}}])
        if "huggingface.co/api/models" in url:
            who = url.partition("author=")[2].partition("&")[0]
            return json.dumps([{"modelId": f"{who}/model-1", "downloads": 10}] if who else [{"modelId": "someone/agent-llm", "downloads": 900, "likes": 9, "tags": []}])
        if "export.arxiv.org" in url:
            return '<feed><entry xmlns="x"><id>http://arxiv.org/abs/2612.00002</id><title>Agents that plan</title><summary>LLM agents.</summary></entry></feed>'
        if "api.github.com/search" in url:
            return json.dumps({"items": [{"name": "agent-kit", "full_name": "someone/agent-kit", "html_url": "https://github.com/someone/agent-kit", "stargazers_count": 120, "description": "LLM agent toolkit"}]})
        if "hn.algolia.com" in url:
            return json.dumps({"hits": [{"title": "Show HN: an LLM agent \ud83d", "url": "https://example.org/hn", "points": 90, "num_comments": 5}]})
    return pages, other


def test_after(R):
    section("后面几步认得这些来源")
    sys.path.insert(0, str(REPO / "引擎"))
    B = load(REPO / "generator" / "build.py", "build")
    tiers = json.loads((REPO / "引擎" / "scoring.zh.json").read_text(encoding="utf-8"))["source_tiers"]
    item = lambda n, title: {"source_name": n, "title_src": f"[{n}] {title}", "url": "https://www.example.org/1", "source_tier": tiers.get(n, "T2")}
    check("综合大报、检索桥都登记了权威分", not [n for n in R.GENERAL_NEWS_SOURCES if n not in tiers], [n for n in R.GENERAL_NEWS_SOURCES if n not in tiers])
    check("它们在页面上都是媒体，不标官方", {B.kind_of(item(n, "KI"))["k"] for n in R.GENERAL_NEWS_SOURCES} == {"medien"})
    shops = {n: B.rubriken_of(item(n, "The big story")) for n in ("HubSpot-Marketing", "AdExchanger", AGENTS, MARKETING, GEO)}
    check("营销来源进营销栏，标题里没有营销词也进", all("marketing" in got for got in shops.values()), shops)
    check("综合大报不会因为名字进营销栏", not any("marketing" in B.rubriken_of(item(n, "KI-Gesetz tritt in Kraft")) for n in R.GENERAL_NEWS_SOURCES if n not in (AGENTS, MARKETING, GEO)))

    import 去重器 as D
    G = "https://news.google.com/rss/articles/"
    story = lambda title, url, hours=1: {"title": title, "url": url, "src": "官方RSS", "tier": "T1.5", "pub_utc": NOW - timedelta(hours=hours)}
    both = [story(f"[{RETAIL}] KI-Agent berät jetzt Kunden bei Lidl - Handelsblatt", G + "1", 0), story(f"[{MARKETING}] KI-Agent berät jetzt Kunden bei Lidl - WirtschaftsWoche", G + "2", 0),
            story("[Handelsblatt-Unternehmen] KI-Agent berät jetzt Kunden bei Lidl", "https://www.handelsblatt.com/1", 5), story(f"[{RETAIL}] Zalando testet KI-Beratung in Berlin - Handelsblatt", G + "3")]
    got = [(c["members"], c["rep"]) for c in D.cluster(both)]
    check("检索桥之间、和大报之间，同一篇并成一条，留直达原文的", got == [([0, 1, 2], 2), ([3], 3)], got)
    check("只有两条 Google 链接，同一篇也并", len(D.cluster(both[:2])) == 1 and len(D.cluster(both[1::2])) == 2)
    check("两家的同一个版本号不是一件事", len(D.cluster([story("[Kappa Release] v2.1", "https://a.example/1"), story("[Omega Updates] v2.1", "https://b.example/1")])) == 2)
    two = lambda a, b, ha="https://www.wiwo.de/a", hb="https://www.handelsblatt.com/b", h=1: len(D.cluster([story(a, ha), story(b, hb, h)]))
    swaps = [("Zalando führt KI-Agenten im Kundenservice ein", "Otto führt KI-Agenten im Kundenservice ein"), ("Otto Group: KI-Agent übernimmt Retouren", "Zalando: KI-Agent übernimmt Retouren"),
             ("Lidl testet KI-Kassen in 40 Filialen", "Lidl testet KI-Kassen in 50 Filialen"), ("Airbus signs AI deal with Mistral to speed up aircraft design across its European plants", "Airbus signs AI deal with Helsing to speed up aircraft design across its European plants"),
             ("腾讯发布新一代大模型，参数规模达到一万亿，推理成本下降七成", "百度发布新一代大模型，参数规模达到一万亿，推理成本下降七成")]
    check("只换了公司名、数字：两件事，标题长短都一样，检索桥上也一样", not [a for n, (a, b) in enumerate(swaps) if (two(a, b), two(a + " - Horizont", b + " - iBusiness", f"{G}a{n}", f"{G}b{n}")) != (2, 2)])
    same = [("Künstliche Intelligenz: OpenAI-Chef will US-Behörde zur KI-Regulierung", "OpenAI-Chef will US-Behörde zur KI-Regulierung"), ("Anthropic and Nvidia back Basecamp Research in $140M Series C", "Anthropic and Nvidia back Basecamp Research in $140m round"),
            ("Datenschutz: Gericht verbietet Meta Verkauf von KI-Brillen in den Niederlanden", "Smartglasses: Gericht verbietet Meta Verkauf von KI-Brillen in den Niederlanden"),
            ("Amazon blocks Meta's AI agent Muse from online shopping", "Amazon blocks Meta’s new Muse AI agent from shopping on amazon.com"), ("打脸！Anthropic也开始「蒸馏」别家公司了", "打脸！Anthropic也开始“蒸馏”别家公司了")]
    check("一条多几个词、挪了位置、只是冒号前的栏目词不同、换的不是名字：照旧并", not [a for a, b in same if two(a, b) != 1], [a for a, b in same if two(a, b) != 1])
    hb, at = same[0][0], ("https://www.handelsblatt.com/technik/ki/75.html", "https://www.handelsblatt.com/technik/it-internet/76.html")
    check("同一家网站、标题一字不差、48 小时内：一篇挂了两个网址，并；隔得更久、差一个字、标题太短：不并",
          [two(hb, hb, *at), two(hb, hb, *at, 50), two(hb, hb + "?", *at), two("KI im Handel", "KI im Handel", *at)] == [1, 2, 2, 2])

    raw = {"id": "g1", "url": G + "1", "title_src": f"[{MARKETING}] KI-Agent berät jetzt Kunden - werbewoche", "source_name": "官方RSS", "source_tier": "T2", "selected": True,
           "published_utc": NOW.isoformat(), "clusters": [{"source_name": "官方RSS", "url": "https://www.spiegel.de/1"}, {"source_name": "官方RSS", "url": G + "2"}]}
    out = B.public_item(raw)
    check("接口里写真的来源：媒体名、域名、账号，不露内部名", (out["source"], out["title"]["src"], [c["name"] for c in out["also_reported_by"]]) == (
          {"name": "werbewoche", "tier": "T2"}, "[werbewoche] KI-Agent berät jetzt Kunden - werbewoche", ["spiegel.de", "Google News"])
          and B.public_item({"url": "https://x.com/OpenAI/status/1", "source_name": "X官方哨"})["source"]["name"] == "@OpenAI", out)
    old = dict(out, source={"name": "官方RSS", "tier": "T2"}, title=dict(out["title"], src=raw["title_src"]), rubriken=["marketing"])
    seed = {"generated_at_utc": NOW.isoformat()}
    once = B.build_archive_json(seed, [], {"days": [{"date": "2026-01-02", "items": [old]}]})
    check("往期旧条目一起改过来，再过一遍不变", once["days"][0]["items"][0] == dict(out, rubriken=["marketing"]) and B.build_archive_json(seed, [], once) == once, once["days"])
    feed = B.build_feed_xml(seed, [raw])
    check("RSS 同样", "<title>KI-Agent berät jetzt Kunden - werbewoche</title>" in feed and "来源：werbewoche" in feed and "gnews" not in feed and "官方RSS" not in feed, feed[-900:])
    check("往期页的卡片写着哪家、经谁找到的", '<span class="src">werbewoche · via Google News</span>' in B._archive_card(old))
    check("名字以 X 开头的媒体不会当成 X 账号", B.kind_of({"url": "https://www.example.org/1", "source_name": "Xpert.Digital", "source_tier": "T2"})["k"] == "medien" and B.kind_of({"url": "https://x.com/a/status/1"}) == {"k": "x", "h": "a"})
    book = B.build_sources_json({"sources": [{"name": "a"}], "counts": {"total": 1}, "our_inventory": {"rss": ["OpenAI", "MarTech", RETAIL], "other": []}})
    check("信源登记：检索桥写清楚是什么，停用的标出来，再过一遍不变", book["our_inventory"] == {"rss": ["OpenAI", "MarTech", "欧洲巨头-零售（Google News 检索）"], "other": [], "rss_disabled": ["MarTech"]}
          and B.build_sources_json(book) == book, book["our_inventory"])

    F = load(REPO / "引擎" / "发布链.py", "发布链")
    lookalike, real = "Open secret" + ": AI-generated ads are everywhere", "sk-" + "Ab3dEf6hIj9kLm2nOp5q"      # 假的，拼出来的
    with tempfile.TemporaryDirectory() as tmp:
        F.PUB, was = tmp, F.PUB
        led, summ = pathlib.Path(tmp, "data/雷达/抢跑台账.json"), pathlib.Path(tmp, "data/引擎产物/摘要缓存.json")
        led.parent.mkdir(parents=True), summ.parent.mkdir(parents=True)
        rows = {k: {"url": f"https://example.org/{k}", "title": t} for k, t in (("gut", "KI im Handel"), ("scheint", lookalike), ("echt", real))}
        led.write_text(json.dumps({"seen": rows, "items": rows}, indent=1), encoding="utf-8")
        summ.write_text(json.dumps({"generated_at": "x", "urls": {"https://example.org/1": lookalike, "https://example.org/2": "Vorspann"}}), encoding="utf-8")
        before = bool(F.scan_state_secrets())
        F.print, log = lambda *a: log.append(" ".join(a)), []
        n = F.drop_lookalikes()
        after = [set(json.loads(led.read_text(encoding="utf-8"))["items"]), set(json.loads(led.read_text(encoding="utf-8"))["seen"]), set(json.loads(summ.read_text(encoding="utf-8"))["urls"])]
        check("长得像钥匙的只扔那一条，别的照旧，扔完闸就过了", before and n == 3 and after == [{"gut"}, {"gut"}, {"https://example.org/2"}] and not F.scan_state_secrets(), (n, after))
        check("日志说得出是哪家的，不抄那串字", len(log) == 3 and all("example.org" in x and "secret" not in x and real not in x for x in log), log)
        led.write_text(json.dumps({"seen": {}, "items": {}, "note": real}), encoding="utf-8")
        check("钥匙不在条目里：照样拦", F.drop_lookalikes() == 0 and F.scan_state_secrets())
        F.PUB = was


def git(where, *args):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **{f"GIT_{who}_{k}": v for who in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "t"), ("EMAIL", "t@localhost"))}}
    return subprocess.run(["git", "-C", str(where), *args], check=True, capture_output=True, text=True, encoding="utf-8", env=env).stdout


def test_cloud(R, site):
    section("照云端的跑法，从头跑到尾")
    site.reset()
    site.pages, site.default = fake_world(R)
    with tempfile.TemporaryDirectory() as tmp:
        root, far, hand, note = pathlib.Path(tmp, "仓"), pathlib.Path(tmp, "远端.git"), pathlib.Path(tmp, "仓/data/雷达") / R.HANDOVER, pathlib.Path(tmp, "运行页")
        for f in ("雷达/抢跑雷达.py", "引擎/摘要抓取器.py", "引擎/共用.py"):
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / f, root / f)
        (root / "雷达" / "面板生成器.py").write_text("open(__file__ + '.跑过', 'w')", encoding="utf-8")       # 云端不许跑它
        used = [f"https://alt.example/{i}" for i in range(300)]                       # 页面上还在用的
        row = lambda url, title="[OpenAI] alt", when="2026-01-01T00:00:00": {"url": url, "title": title, "src": "官方RSS", "sector": "AI", "pub": None, "note": "", "fresh": False, "when": when}
        old = {R.ledger_key(u): row(u) for u in used + [f"https://weg.example/{i}" for i in range(R.LEDGER_MAX)]}

        def write(at, files):
            for f, d in files.items():
                (at / f).parent.mkdir(parents=True, exist_ok=True)
                (at / f).write_text(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        LED, SUM = "data/雷达/抢跑台账.json", "data/引擎产物/摘要缓存.json"
        write(root, {"data/精选库.json": {"items": [{"url": u, "clusters": []} for u in used[:150]] + [{"url": "https://x.example/", "clusters": [{"url": used[150]}]}]},
                     "api/v1/archive.json": {"days": [{"items": [{"url": u} for u in used[151:]]}]},
                     LED: {"seen": old, "items": old}, SUM: {"generated_at": None, "feeds": {}, "failures": [], "urls": {}, "url_times": {}}})
        git(tmp, "init", "-q", "--bare", str(far)), git(root, "init", "-q", "-b", "main"), git(root, "remote", "add", "origin", str(far))
        git(root, "add", "-A"), git(root, "commit", "-qm", "起头"), git(root, "push", "-q", "origin", "main")

        def shadow(name, files):                                       # 推一条影子分支上去，像上一轮留下的
            other = pathlib.Path(tmp, name.replace("/", "-"))
            git(tmp, "clone", "-q", str(far), str(other))
            write(other, files)
            git(other, "add", "-A"), git(other, "commit", "-qm", name), git(other, "push", "-q", "origin", f"HEAD:refs/heads/{name}")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AI_NEWS", "AI_RADAR", "GIT_")) and k != "DEEPSEEK_API_KEY"}
        env.update(AI_NEWS_CI="1", AI_NEWS_DATA=str(root / "data/引擎产物/契约"), AI_NEWS_WORK=str(root / "data/引擎产物"), AI_NEWS_RADAR_DATA=str(root / "data/雷达"),
                   GITHUB_STEP_SUMMARY=str(note), TZ="UTC", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")

        def run(script, **more):
            start = time.monotonic()
            r = subprocess.run([sys.executable, "-B", __file__, "--假网站", str(site.port), str(root / script)], env={**env, **more}, capture_output=True, text=True, encoding="utf-8", timeout=120)
            return r, time.monotonic() - start
        read = lambda f: json.loads((root / f).read_text(encoding="utf-8"))
        cloud = dict(AI_RADAR_CI="1", AI_RADAR_DATA=env["AI_NEWS_RADAR_DATA"])
        shadow("ci/shadow-20260101-000000", {"雷达/抢跑雷达.py": "# 旧的", LED: {"seen": {}, "items": {"x": row("https://falsch.example/")}}})
        first, took = run("雷达/抢跑雷达.py", **cloud)
        check("雷达正常收工", first.returncode == 0, first.stderr[-600:])
        ledger = read(LED)
        items = ledger["items"]
        titles = [v["title"] for v in items.values()]
        count = Counter(t[1:].split("] ")[0] for t in titles if t.startswith("["))
        check("新旧来源都有条目", all(count[n] for n in ("OpenAI", "Handelsblatt-Schlagzeilen", "Spiegel-Netzwelt", "NZZ-Wirtschaft", "SakanaAI", "Claude.dev", "heise", RETAIL, GEO)), count.most_common(5))
        check("别的几路也都有", {"官方博客", "中国实验室", "arXiv论文", "GitHub代码", "HFPapers", "HN热议", "HuggingFace模型"} <= {v["src"] for v in items.values()})
        check("403、502、空的、网页、卡住的、半截的：只丢自己那一路", not any(count[n] for n in ("Tech.eu", "Sifted", "MarkTechPost", "TechCrunch-AI", "LatentSpace", "404Media", "Newcomer")) and count["The Decoder"] == 3, count["The Decoder"])
        check("日志里说得出哪几路没抓到、哪几路是空的", all(f"  {n}RSS 失手:" in first.stdout for n in ("Tech.eu", "TechCrunch-AI", "LatentSpace", "Newcomer"))
              and all(f"  {n}RSS 打开了，没有条目" in first.stdout for n in ("Sifted", "MarkTechPost", "404Media")), first.stdout[:500])
        check("那句汇总也写到了运行页上", "路有条目" in note.read_text(encoding="utf-8") and "Tech.eu（403）" in note.read_text(encoding="utf-8"))
        check("标题里有半个表情：照样收工，换成问号", "Show HN: an LLM agent ?" in titles)
        check("大报自己发了的，检索桥的跳转链接不再记一条", any(t.endswith("] " + TWICE) for t in titles) and not any(TWICE + " - " in t for t in titles))
        check("修好以前的影子不接", "ci/shadow-20260101-000000 是修好时间和编码之前抓的，不接" in first.stdout and "x" not in items, first.stdout[-400:])
        check(f"台账封在 {R.LEDGER_MAX} 条，页面上还在用的一条没丢", len(items) == len(ledger["seen"]) == R.LEDGER_MAX and all(R.ledger_key(u) in items for u in used), (len(items), len(ledger["seen"])))
        check("先写临时文件再换名，没留下半截的", not list(root.rglob("*.tmp")))
        check("输出落在数据目录，没有刷新本机面板", (root / "data/雷达/雷达输出").is_dir() and not list((root / "雷达").glob("*.跑过")) and "CI 模式" in first.stdout)

        now, before = datetime.now().isoformat(timespec="seconds"), "https://gestern.example/1"
        more = {R.ledger_key(before): row(before, "[Databricks] KI von gestern", now), R.ledger_key(used[0]): row(used[0], "aus dem Schatten", now)}
        shadow("ci/shadow-20260102-000000", {"雷达/抢跑雷达.py": "BEIJING_AS_GMT = ()", LED: {"seen": more, "items": more}, SUM: {
            "generated_at": now, "feeds": {}, "failures": [], "urls": {before: "Vorspann von gestern", used[1]: "alt"}, "url_times": {before: now, used[1]: "2026-01-01T00:00:00"}}})
        site.pages, site.default = fake_world(R, 2)
        second, _ = run("雷达/抢跑雷达.py", **cloud)
        again = read(LED)["items"]
        check("接上一轮：它多出来的条目接过来，两边都有的以手上这份为准", "接上一轮 ci/shadow-20260102-000000" in second.stdout and set(again) - set(items) == {R.ledger_key(before)}
              and again[R.ledger_key(used[0])]["title"] == "[OpenAI] alt" and len(again) == R.LEDGER_MAX, [again[k] for k in set(again) - set(items)])
        check("马上再跑一遍：没有新条目；Google 换了网址也认得出", "去重后新信号 0 条；另有" in second.stdout, second.stdout[-300:])

        site.hits.clear()
        r, took2 = run("引擎/摘要抓取器.py")
        check("摘要正常收工", r.returncode == 0, r.stderr[-600:])
        check("雷达刚抓过的不再下载第二遍，交接的文件用完就删", not site.hits and not hand.exists(), site.hits[:3])
        cache = read(SUM)
        text = lambda n: [cache["urls"].get(v["url"]) for v in items.values() if v["title"].startswith(f"[{n}] ") and not v["title"].endswith(" alt")]
        check("综合大报：只留三天内的导语，每条最多 200 个字符，不带全文",
              [bool(t) for t in text("Handelsblatt-Schlagzeilen")] == [True, True, True, False, False] and all(len(t) <= 200 and t.startswith("Der Vorspann") for t in text("Handelsblatt-Schlagzeilen") if t), text("Handelsblatt-Schlagzeilen"))
        check("新接的博客同样 200 封顶，原来那些还是 1500，都只留三天内的", {len(t) <= 200 for t in text("Databricks") if t} == {True} and [len(t or "") for t in text("OpenAI")] == [1500, 1500, 0, 0], [len(t or "") for t in text("OpenAI")])
        check("没过标题闸的、检索桥的，都不留摘要", set(cache["urls"]) <= {i["url"] for i in again.values()} and not any(text(RETAIL)))
        check("停用的来源不去抓", not any(n in r.stdout for n in ("通义Qwen博客", "OpenAI Skills动态", "Bosch新闻室")))
        check("上一轮的导语接过来，过期的清掉，没抓到的记在 failures 里", cache["urls"].get(before) == "Vorspann von gestern" and used[1] not in cache["urls"] and any("Tech.eu" in x for x in cache["failures"]), cache["failures"])
        print(f"  （雷达 {took:.0f} 秒，摘要 {took2:.0f} 秒）")
        r, _ = run("引擎/摘要抓取器.py")
        check("单独再跑一遍：自己去抓，没变的那路沿用旧摘要，条数不变", site.hits and "OpenAI: 304" in r.stdout and read(SUM)["urls"] == cache["urls"], r.stdout[:200])

        few = [u for n, u, _ in R.RSS_FEEDS if n not in R.DISABLED_SOURCES and n not in ("Tech.eu", "Sifted", "MarkTechPost", "TechCrunch-AI", "LatentSpace", "404Media", "Newcomer")][:30]
        site.pages = {u: site.pages[u] for u in few}
        before = (root / LED).read_bytes()
        r, _ = run("雷达/抢跑雷达.py", **cloud)
        check("订阅源大半没抓到：报错收场，台账不动，也不留交接文件", r.returncode == 1 and "只有 30 路有条目，不到三分之一" in r.stderr and (root / LED).read_bytes() == before and not hand.exists(), (r.returncode, r.stderr[-200:]))

        site.pages, site.default = fake_world(R)
        (root / "data/精选库.json").write_text("坏的", encoding="utf-8")
        write(root, {LED: {"seen": old, "items": old}})
        git(root, "remote", "set-url", "origin", str(far) + "-没有")
        third, _ = run("雷达/抢跑雷达.py", **cloud)
        ledger = read(LED)
        check("上一轮取不下来：照常从手上这份起头", third.returncode == 0 and "上一轮接不上，从 main 的台账起头" in third.stdout, third.stdout[-300:] + third.stderr[-300:])
        check("页面数据读不出来：照常收工，这一轮一条不删", "这一轮台账不删旧的" in third.stdout and set(old) < set(ledger["items"]) and set(old) < set(ledger["seen"]), third.stdout[-300:])
        (root / LED).write_text("坏的", encoding="utf-8")
        r, _ = run("引擎/摘要抓取器.py")
        check("台账读不出来：摘要那一步照常收工，只是不留新导语", r.returncode == 0 and "这一轮不留导语" in r.stdout and any(len(t) == 1500 for t in read(SUM)["urls"].values()), r.stdout[-300:] + r.stderr[-300:])


def main():
    if sys.argv[1:2] == ["--假网站"]:                       # 给整份脚本套上假网站再跑，只有 test_cloud 用
        port, script = sys.argv[2:4]
        use_fake(int(port), patience=1)
        nap = time.sleep
        time.sleep = lambda s: nap(min(s, 0.05))
        sys.argv = [script]
        sys.path.insert(0, os.path.dirname(script))
        return runpy.run_path(script, run_name="__main__") and 0
    R, site = load(HERE / "抢跑雷达.py", "抢跑雷达"), Site()
    use_fake(site.port)
    test_lists(R), test_gates(R), test_parse(R), test_fetch(R, site), test_follow(R), test_rss(R, site), test_after(R), test_cloud(R, site)
    print(f"\n{'全过' if not bad else f'{len(bad)} 条没过：' + '；'.join(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
